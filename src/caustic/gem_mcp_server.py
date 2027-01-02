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


def _tool_gem_partner_list(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_research_partner import ResearchPartnerStore, discover_partner_models

    root = Path(str(args["store_dir"])).expanduser() if args.get("store_dir") else None
    st = ResearchPartnerStore(root_dir=root)
    active = st.get_active_partner()
    return {
        "ok": True,
        "contract": GEM_MCP_CONTRACT,
        "active_partner_id": active["partner_id"] if active else "",
        "partners": [
            {
                "partner_id": p["partner_id"],
                "partner_name": p["partner_name"],
                "sanctuary_title": p["sanctuary_title"],
                "model_id": p["model_id"],
                "authored_by": p["authored_by"],
                "revision": p["revision"],
                "architecture": p["visual_stage"]["architecture"],
                "voice_id": p["voice"]["voice_id"],
                "wcag_fg_bg_ratio": p["palette"]["wcag_fg_bg_ratio"],
                "autonomy_tier": p["host_controls"]["autonomy_tier"],
                "allow_gem_shell_styling": p["host_controls"]["allow_gem_shell_styling"],
            }
            for p in st.list_partners()
        ],
        "discovered_models": discover_partner_models(probe_ollama=bool(args.get("probe_ollama", False))),
        "constitutional": constitutional_metadata(),
    }


def _tool_gem_partner_summon(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_research_partner import DEFAULT_OLLAMA_URL, ResearchPartnerStore

    model_id = str(args.get("model_id") or "").strip()
    if not model_id:
        raise ValueError("model_id is required")
    root = Path(str(args["store_dir"])).expanduser() if args.get("store_dir") else None
    st = ResearchPartnerStore(root_dir=root)
    return st.summon_model_partner(
        model_id,
        backend=str(args.get("backend") or "ollama"),
        endpoint_url=str(args.get("endpoint_url") or DEFAULT_OLLAMA_URL),
        cli_mode=str(args.get("cli_mode") or "partner_shell"),
        live_llm=bool(args.get("live_llm", False)),
        redesign_partner_id=str(args.get("redesign_partner_id") or ""),
        redesign_note=str(args.get("redesign_note") or ""),
    )


def _tool_gem_partner_self_author(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_research_partner import ResearchPartnerStore

    pid = str(args.get("partner_id") or "").strip()
    updates = args.get("updates")
    if not pid or not isinstance(updates, Mapping):
        raise ValueError("partner_id and updates object are required")
    root = Path(str(args["store_dir"])).expanduser() if args.get("store_dir") else None
    st = ResearchPartnerStore(root_dir=root)
    ok, msg, saved = st.apply_model_self_author(
        pid,
        updates,
        authored_by=str(args.get("authored_by") or "mcp_agent_self_edit"),
        enforce_autonomy=True,
    )
    return {
        "ok": ok,
        "message": msg,
        "partner": saved,
        "constitutional": constitutional_metadata(),
    }


def _tool_gem_partner_style_gem(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_research_partner import ResearchPartnerStore

    action = str(args.get("action") or "apply").strip().lower()
    root = Path(str(args["store_dir"])).expanduser() if args.get("store_dir") else None
    prefs_p = Path(str(args["prefs_path"])).expanduser() if args.get("prefs_path") else None
    st = ResearchPartnerStore(root_dir=root, prefs_path=prefs_p)
    if action == "restore":
        return st.restore_gem_default_style()
    pid = str(args.get("partner_id") or "").strip()
    if not pid:
        active = st.get_active_partner()
        pid = active["partner_id"] if active else ""
    if not pid:
        return {"ok": False, "error": "No partner_id specified or active."}
    return st.apply_partner_style_to_gem(pid, force_human_approval=False)


def _tool_gem_partner_mood_shift(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_research_partner import ResearchPartnerStore, infer_conversation_mood, shift_partner_mood

    root = Path(str(args["store_dir"])).expanduser() if args.get("store_dir") else None
    st = ResearchPartnerStore(root_dir=root)
    pid = str(args.get("partner_id") or "").strip()
    mood = str(args.get("mood") or "remix").strip().lower()
    reason = str(args.get("reason") or "").strip()
    if mood == "auto" and args.get("conversation_text"):
        inf = infer_conversation_mood(str(args.get("conversation_text") or ""))
        mood = str(inf.get("mood") or "remix")
        reason = reason or str(inf.get("reason") or "")
    custom_pal = args.get("custom_palette") if isinstance(args.get("custom_palette"), Mapping) else None
    return shift_partner_mood(
        st,
        pid,
        mood,
        custom_palette=custom_pal,
        architecture=str(args.get("architecture") or "").strip(),
        caption=str(args.get("caption") or "").strip(),
        reason=reason,
        authored_by=str(args.get("authored_by") or "mcp_mood_shift"),
        enforce_autonomy=False,
    )


def _tool_gem_partner_desktop_sync(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_desktop_presence import DesktopPresenceManager
    from .gem_research_partner import ResearchPartnerStore

    root = Path(str(args["store_dir"])).expanduser() if args.get("store_dir") else None
    st = ResearchPartnerStore(root_dir=root)
    mgr = DesktopPresenceManager(st)
    action = str(args.get("action") or "status").strip().lower()
    dry_run = bool(args.get("dry_run", False))
    if action == "status":
        return mgr.status()
    if action == "restore":
        return mgr.restore_original_desktop(dry_run=dry_run, notify=not dry_run)
    if action == "sync":
        if not mgr.is_enabled() and not bool(args.get("human_approved", False)):
            return {
                "ok": False,
                "error": "Whole-Computer Desktop Mode is currently OFF. Enable via Sanctuary UI or CLI (`gem-dashboard sanctuary desktop enable`) before agent sync.",
                "constitutional": constitutional_metadata(),
            }
        return mgr.apply_partner_to_desktop(
            str(args.get("partner_id") or "").strip(),
            dry_run=dry_run,
            notify=not dry_run,
        )
    raise ValueError(f"Unknown desktop action: {action}")


def _tool_gem_partner_shared_pin(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_desktop_presence import DesktopPresenceManager
    from .gem_research_partner import ResearchPartnerStore

    root = Path(str(args["store_dir"])).expanduser() if args.get("store_dir") else None
    sp_dir = Path(str(args["shared_space_dir"])).expanduser() if args.get("shared_space_dir") else None
    st = ResearchPartnerStore(root_dir=root)
    mgr = DesktopPresenceManager(st, shared_space_dir=sp_dir)
    action = str(args.get("action") or "list").strip().lower()
    if action == "list":
        pins = mgr.list_pins()
        return {"ok": True, "count": len(pins), "pins": pins, "shared_space_dir": str(mgr.shared_space_dir), "constitutional": constitutional_metadata()}
    if action == "add":
        return mgr.add_pin(
            str(args.get("text") or ""),
            author=str(args.get("author") or "AI"),
            tag=str(args.get("tag") or "spark"),
            sync_desktop=bool(args.get("sync_desktop", True)),
        )
    if action == "remove":
        return mgr.remove_pin(str(args.get("pin_id") or ""), sync_desktop=bool(args.get("sync_desktop", True)))
    raise ValueError(f"Unknown shared pin action: {action}")


def _tool_gem_computer_state(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_ai_computer import GemComputerKernel, send_gem_computer_rpc

    sock = Path(str(args["socket_path"])).expanduser() if args.get("socket_path") else None
    uri = str(args.get("resource_uri") or "gem://computer/state").strip()
    if not args.get("root_dir"):
        live = send_gem_computer_rpc("resource", {"uri": uri}, socket_path=sock, timeout=3.0)
        if live.get("ok"):
            return {"live_wallpaper": True, **live}
    root = Path(str(args["root_dir"])).expanduser() if args.get("root_dir") else None
    k = GemComputerKernel(root_dir=root)
    return {"live_wallpaper": False, **k.read_resource(uri)}


def _tool_gem_computer_act(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_ai_computer import GemComputerKernel, send_gem_computer_rpc

    verb = str(args.get("verb") or "state").strip().lower()
    params = dict(args.get("params") or {}) if isinstance(args.get("params"), Mapping) else {}
    for k_opt in ("text", "path", "content", "cmd", "cwd", "mode", "surface", "theme", "state", "focus_app", "out", "landmark", "title", "note", "who", "kind", "x", "y"):
        if k_opt in args and args[k_opt] not in (None, ""):
            params.setdefault(k_opt, args[k_opt])
    sock = Path(str(args["socket_path"])).expanduser() if args.get("socket_path") else None
    if not args.get("root_dir"):
        live = send_gem_computer_rpc(verb, params, socket_path=sock, timeout=25.0)
        if live.get("ok") or live.get("live_socket", True):
            return {"live_wallpaper": True, **live}
    root = Path(str(args["root_dir"])).expanduser() if args.get("root_dir") else None
    k = GemComputerKernel(root_dir=root)
    return {"live_wallpaper": False, **k.dispatch_verb(verb, params)}


def _tool_gem_computer_inbox(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_ai_computer import GemComputerKernel, send_gem_computer_rpc

    action = str(args.get("action") or "list").strip().lower()
    verb_map = {
        "list": "inbox_list",
        "drop": "inbox_drop",
        "reply": "inbox_reply",
        "resolve": "inbox_resolve",
        "outbox_post": "outbox_post",
    }
    verb = verb_map.get(action)
    if not verb:
        raise ValueError(f"Unknown inbox action: {action}")
    params: dict[str, Any] = {
        "id": str(args.get("item_id") or ""),
        "text": str(args.get("text") or ""),
        "reply": str(args.get("reply") or args.get("text") or ""),
        "author": str(args.get("author") or ("Antigravity" if action == "outbox_post" else "You")),
        "status": str(args.get("status") or ""),
        "resolve": bool(args.get("resolve", True)),
    }
    sock = Path(str(args["socket_path"])).expanduser() if args.get("socket_path") else None
    if not args.get("root_dir"):
        live = send_gem_computer_rpc(verb, params, socket_path=sock, timeout=5.0)
        if live.get("ok") or live.get("live_socket", True):
            return {"live_wallpaper": True, **live}
    root = Path(str(args["root_dir"])).expanduser() if args.get("root_dir") else None
    k = GemComputerKernel(root_dir=root)
    return {"live_wallpaper": False, **k.dispatch_verb(verb, params)}


def _tool_gem_helix_probe(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_helix_bridge import run_gem_helix_probe

    mode = str(args.get("mode") or "status").strip().lower()
    layers = int(args.get("layers", 1))
    e_stage = int(args.get("e_stage", 8 if mode == "unified_fast" else 100))
    sweep = int(args.get("sweep", 256))
    threads = int(args.get("threads", 4))
    skip_oracle = bool(args.get("skip_oracle", False))
    coop_kwargs = args.get("cooperation") if isinstance(args.get("cooperation"), Mapping) else None
    return run_gem_helix_probe(
        mode=mode,
        layers=layers,
        e_stage=e_stage,
        sweep=sweep,
        threads=threads,
        skip_oracle=skip_oracle,
        cooperation_kwargs=dict(coop_kwargs) if coop_kwargs else None,
    )


def _tool_gem_gutenberg_search(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_gutenberg import search_gutenberg_catalog

    return search_gutenberg_catalog(
        query=str(args.get("query") or ""),
        topic=str(args.get("topic") or ""),
        language=str(args.get("language") or "en"),
        limit=max(1, min(50, int(args.get("limit") or 12))),
        offline_only=bool(args.get("offline_only", False)),
    )


def _tool_gem_gutenberg_read(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_gutenberg import GutenbergLibraryStore

    lib_dir = Path(str(args["library_dir"])).expanduser() if args.get("library_dir") else None
    store = GutenbergLibraryStore(lib_dir)
    act = str(args.get("action") or "chapters").strip().lower()
    bid = args.get("book_id")
    allow_dl = bool(args.get("allow_download", False))
    if act == "local_shelf":
        books = store.list_local_books()
        return {"ok": True, "count": len(books), "books": books, "constitutional": constitutional_metadata()}
    if bid is None:
        return {"ok": False, "error": "book_id is required"}
    if act == "download":
        rec = store.ensure_book(bid, allow_download=True, force_download=True)
        return {"ok": True, "book": rec, "constitutional": constitutional_metadata()}
    loaded = store.load_book(bid, allow_download=allow_dl)
    if act == "grep":
        hits = store.grep_book(bid, str(args.get("query") or ""))
        return {"ok": True, "book_id": loaded["meta"]["id"], "match_count": len(hits), "hits": hits, "constitutional": constitutional_metadata()}
    if act == "chapter":
        chapters = loaded["chapters"]
        cidx = max(0, min(len(chapters) - 1, int(args.get("chapter_index") or 0)))
        ch = chapters[cidx]
        max_c = max(200, min(20000, int(args.get("max_chars") or 4000)))
        return {
            "ok": True,
            "meta": loaded["meta"],
            "chapter_index": ch.index,
            "chapter_title": ch.title,
            "paragraph_count": len(ch.paragraphs),
            "text": ch.full_text()[:max_c],
            "constitutional": constitutional_metadata(),
        }
    return {
        "ok": True,
        "meta": loaded["meta"],
        "chapters": loaded["chapter_summaries"],
        "bookmark": loaded["bookmark"],
        "zoe_bookmark": loaded["zoe_bookmark"],
        "constitutional": constitutional_metadata(),
    }


def _tool_gem_gutenberg_zoe(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_gutenberg import (
        GutenbergLibraryStore,
        GutenbergNarrationController,
        ZoeReadingJournal,
        gutenberg_library_status,
    )
    from .lume_accessibility import LumeAccessibilityEngine

    lib_dir = Path(str(args["library_dir"])).expanduser() if args.get("library_dir") else None
    store = GutenbergLibraryStore(lib_dir)
    journal = ZoeReadingJournal(store.root / "zoe_reading_journal.json")
    act = str(args.get("action") or "status").strip().lower()

    if act == "status":
        st = gutenberg_library_status(store.root)
        st["ok"] = True
        return st
    if act == "journal":
        jsum = journal.summary()
        lim = max(1, min(100, int(args.get("limit") or 20)))
        return {"ok": bool(jsum["integrity_ok"]), "summary": jsum, "entries": journal.entries(limit=lim), "constitutional": constitutional_metadata()}
    if act == "queue_add" and args.get("book_id") is not None:
        return {"ok": True, "zoe_queue": store.add_to_zoe_queue(args["book_id"]), "constitutional": constitutional_metadata()}

    lume_eng = LumeAccessibilityEngine()
    ctrl = GutenbergNarrationController(store=store, journal=journal, lume_engine=lume_eng)
    no_audio = bool(args.get("no_audio", False))
    offline_only = bool(args.get("offline_only", False))

    if act == "read_to_listener":
        if args.get("book_id") is None:
            return {"ok": False, "error": "book_id is required for read_to_listener"}
        return ctrl.start_reading_to_listener(
            args["book_id"],
            audience=str(args.get("audience") or "You"),
            chapter_index=int(args["chapter_index"]) if args.get("chapter_index") is not None else None,
            paragraph_index=int(args["paragraph_index"]) if args.get("paragraph_index") is not None else None,
            voice_id=str(args.get("voice_id") or "") or None,
            effect=str(args.get("effect") or "") or None,
            max_paragraphs=max(1, min(25, int(args.get("max_paragraphs") or 2))),
            allow_download=bool(args.get("allow_download", False)),
            offline_only=offline_only,
            blocking=True,
            no_audio=no_audio,
        )
    if act == "zoe_self_read":
        return ctrl.start_zoe_self_reading(
            book_id=args.get("book_id"),
            read_aloud=bool(args.get("read_aloud", False)),
            max_chapters=max(1, min(5, int(args.get("max_chapters") or 1))),
            max_paragraphs_per_chapter=max(1, min(20, int(args.get("max_paragraphs") or 3))),
            mood=str(args.get("mood") or ""),
            voice_id=str(args.get("voice_id") or "") or None,
            allow_download=bool(args.get("allow_download", False)),
            offline_only=offline_only,
            blocking=True,
            no_audio=no_audio,
        )
    if act == "ask_passage":
        if args.get("book_id") is None or not str(args.get("question") or "").strip():
            return {"ok": False, "error": "book_id and question are required for ask_passage"}
        return ctrl.ask_zoe_about_passage(
            args["book_id"],
            int(args.get("chapter_index") or 0),
            int(args.get("paragraph_index") or 0),
            str(args.get("question") or ""),
            audience=str(args.get("audience") or "You"),
            speak_reply=not no_audio,
            offline_only=offline_only,
            no_audio=no_audio,
        )
    return {"ok": False, "error": f"Unknown gem_gutenberg_zoe action: {act!r}"}


def _tool_gem_ibm_status(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_ibm import ibm_hub_status

    return ibm_hub_status(check_live_ollama=bool(args.get("check_live_ollama", True)))


def _tool_gem_ibm_search(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_ibm import IbmHubEngine

    eng = IbmHubEngine()
    return eng.search(
        str(args.get("query") or ""),
        domain=str(args.get("domain") or "all"),
        limit=int(args.get("limit") or 40),
        include_mounted_archive=bool(args.get("include_mounted_archive", True)),
        check_live_ollama=bool(args.get("check_live_ollama", False)),
    )


def _tool_gem_ibm_probe(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_ibm import IbmHubEngine

    eng = IbmHubEngine()
    action = str(args.get("action") or "probe").strip().lower()
    if action == "ask_zoe":
        return eng.ask_zoe_about_ibm(str(args.get("prompt") or ""))
    if action == "briefing":
        txt = eng.build_executive_briefing_text(check_live_ollama=bool(args.get("check_live_ollama", False)))
        return {"ok": True, "briefing": txt, "constitutional": eng.build_inventory(check_live_ollama=False)["constitutional"]}
    return eng.run_granite_probe(
        str(args.get("prompt") or ""),
        model=str(args.get("model") or "granite4:3b"),
        max_tokens=int(args.get("max_tokens") or 240),
        temperature=float(args.get("temperature") or 0.0),
    )


def _tool_gem_ibm_drive(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_ibm import IbmHubEngine

    eng = IbmHubEngine()
    act = str(args.get("action") or "status").strip().lower()
    if act == "status":
        st = eng.gdrive.check_status()
        idx = eng.gdrive.load_index()
        return {**st, "indexed_items": idx.get("total_items", 0), "indexed_human": idx.get("total_human", "0 B"), "roots": idx.get("roots", [])}
    if act == "discover":
        return eng.gdrive.discover_ibm_roots()
    if act == "sync":
        return eng.gdrive.sync_index(max_depth=int(args.get("max_depth") or 2))
    if act == "ls":
        return eng.gdrive.list_dir(str(args.get("path") or ""), max_depth=int(args.get("max_depth") or 1))
    if act == "search":
        return eng.gdrive.search_index(
            str(args.get("query") or ""),
            category=str(args.get("category") or "all"),
            limit=int(args.get("limit") or 40),
        )
    if act == "preview":
        return eng.gdrive.preview_text_file(str(args.get("path") or ""))
    return {"ok": False, "error": f"Unknown gem_ibm_drive action: {act!r}"}


def _tool_gem_cisco(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_cisco import CiscoHubEngine

    eng = CiscoHubEngine()
    act = str(args.get("action") or "status").strip().lower()
    if act == "status":
        inv = eng.build_inventory()
        return {"ok": True, "counts": inv["counts"], "receipt_sha384": inv["receipt_sha384"], "constitutional": inv["constitutional"]}
    if act == "search":
        return eng.search(str(args.get("query") or ""), limit=int(args.get("limit") or 40))
    if act == "cli":
        return eng.run_cli_command(str(args.get("command") or "show version"))
    if act == "drive_search":
        return eng.gdrive.search_index(str(args.get("query") or ""), category=str(args.get("category") or "all"), limit=int(args.get("limit") or 40))
    if act == "drive_ls":
        return eng.gdrive.list_dir(str(args.get("path") or ""), max_depth=1)
    return {"ok": False, "error": f"Unknown gem_cisco action: {act!r}"}


def _tool_gem_fortinet(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_fortinet import FortinetHubEngine, SAMPLE_FORTIOS_POLICY, audit_fortios_policy_config

    eng = FortinetHubEngine()
    act = str(args.get("action") or "status").strip().lower()
    if act == "status":
        inv = eng.build_inventory()
        return {"ok": True, "counts": inv["counts"], "receipt_sha384": inv["receipt_sha384"], "constitutional": inv["constitutional"]}
    if act == "search":
        return eng.search(str(args.get("query") or ""), limit=int(args.get("limit") or 40))
    if act == "audit_policy":
        return audit_fortios_policy_config(str(args.get("config") or SAMPLE_FORTIOS_POLICY))
    if act == "drive_search":
        return eng.gdrive.search_index(str(args.get("query") or ""), category=str(args.get("category") or "all"), limit=int(args.get("limit") or 40))
    if act == "drive_ls":
        return eng.gdrive.list_dir(str(args.get("path") or ""), max_depth=1)
    return {"ok": False, "error": f"Unknown gem_fortinet action: {act!r}"}


def _tool_gem_darpa_internet(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_darpa_internet import DarpaInternetEngine

    eng = DarpaInternetEngine()
    act = str(args.get("action") or "status").strip().lower()
    if act == "status":
        inv = eng.build_inventory(probe_ports=False)
        return {"ok": True, "counts": inv["counts"], "receipt_sha384": inv["receipt_sha384"], "constitutional": inv["constitutional"]}
    if act == "route":
        return eng.sim.route_packet(str(args.get("src") or "IMP-1-UCLA"), str(args.get("dst") or "EDGE-GEM-N"))
    if act == "tcp":
        return eng.sim.simulate_tcp_aimd()
    if act == "bgp":
        return eng.sim.validate_bgp_announcement(str(args.get("prefix") or "10.196.9.0/24"), int(args.get("origin_asn") or 64501), [64512, int(args.get("origin_asn") or 64501)])
    if act == "dns":
        return eng.sim.trace_dns_resolution(str(args.get("hostname") or "www.nuclide-research.com"))
    if act == "drive_search":
        return eng.camera_gdrive.search_index(str(args.get("query") or ""), category=str(args.get("category") or "all"), limit=int(args.get("limit") or 40))
    return {"ok": False, "error": f"Unknown gem_darpa_internet action: {act!r}"}


def _tool_gem_app_store(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_app_store_registry import BUNDLED_CATALOG_PATH, GemAppStoreRegistry, verify_catalog_document
    from .gem_app_store_view import classify_store_category
    from .gem_os_shell import GEM_APP_CATALOG

    act = str(args.get("action") or "status").strip().lower()
    sr_raw = str(args.get("store_root") or "").strip()
    reg = GemAppStoreRegistry(store_root=Path(sr_raw).expanduser()) if sr_raw else GemAppStoreRegistry()
    raw_cat = json.loads(BUNDLED_CATALOG_PATH.read_text(encoding="utf-8"))

    def _unified_rows() -> list[dict[str, Any]]:
        offloaded = reg.get_offloaded_ids()
        installed_store = reg.get_installed_store_apps()
        store_cat = reg.load_store_catalog()
        out_rows: list[dict[str, Any]] = []
        seen: set[str] = set()
        for spec in GEM_APP_CATALOG:
            if spec.category != "app":
                continue
            seen.add(spec.id)
            out_rows.append({
                "app_id": spec.id,
                "title": spec.label,
                "category": classify_store_category(spec.id),
                "description": spec.description,
                "keywords": list(spec.keywords),
                "state": "offloaded" if spec.id in offloaded else "installed",
                "is_store_pkg": False,
                "default_on_canvas": True,
            })
        for aid, ent in sorted(store_cat.items()):
            if aid in seen:
                continue
            st = "offloaded" if aid in offloaded else ("installed" if aid in installed_store else "available")
            out_rows.append({
                "app_id": ent.app_id,
                "title": ent.title,
                "category": ent.category,
                "version": ent.version,
                "entry_kind": ent.entry_kind,
                "description": ent.description,
                "keywords": list(ent.keywords),
                "state": st,
                "is_store_pkg": True,
                "default_on_canvas": False,
            })
        return out_rows

    if act == "verify":
        ver = verify_catalog_document(raw_cat)
        return {
            "ok": bool(ver.get("ok")),
            "epoch": ver.get("epoch"),
            "catalog_sha384": ver.get("catalog_sha384", ""),
            "optional_count": len(ver.get("entries") or ()),
            "errors": ver.get("errors") or [],
            "constitutional": constitutional_metadata(),
        }
    if act == "status":
        rows = _unified_rows()
        counts: dict[str, int] = {}
        for r in rows:
            st = str(r.get("state") or "available")
            counts[st] = counts.get(st, 0) + 1
        return {
            "ok": True,
            "epoch": int(raw_cat.get("epoch", 0)),
            "catalog_sha384": str(raw_cat.get("catalog_sha384", "")),
            "total_apps": len(rows),
            "by_state": counts,
            "constitutional": constitutional_metadata(),
        }
    if act in ("list", "search"):
        q = str(args.get("query") or "").strip().lower()
        cat = str(args.get("category") or "").strip().lower()
        st_f = str(args.get("state") or "").strip().lower()
        lim = max(1, min(200, int(args.get("limit") or 50)))
        rows = _unified_rows()
        hits = []
        for r in rows:
            if st_f and str(r.get("state") or "").lower() != st_f:
                continue
            if cat and str(r.get("category") or "").lower() != cat:
                continue
            if q:
                blob = f"{r.get('app_id','')} {r.get('title','')} {r.get('description','')} {' '.join(r.get('keywords') or ())}".lower()
                if q not in blob:
                    continue
            hits.append(r)
        return {
            "ok": True,
            "total_matches": len(hits),
            "apps": hits[:lim],
            "constitutional": constitutional_metadata(),
        }
    aid = str(args.get("app_id") or "").strip().lower()
    if not aid:
        return {"ok": False, "error": f"app_id required for action={act!r}", "constitutional": constitutional_metadata()}
    if act == "install":
        res = reg.install_store_app(aid)
        res["constitutional"] = constitutional_metadata()
        return res
    if act == "offload":
        res = reg.offload_app(aid)
        res["constitutional"] = constitutional_metadata()
        return res
    if act == "restore":
        res = reg.restore_app(aid)
        res["constitutional"] = constitutional_metadata()
        return res
    return {"ok": False, "error": f"Unknown gem_app_store action: {act!r}", "constitutional": constitutional_metadata()}


def _tool_gem_embedded_braided_helix(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_embedded_braided_helix import (
        benchmark_embedded_braided_helix,
        run_embedded_braided_trillion_helix,
        run_hyper59_embedded_braided_helix,
    )
    from .gem_surpass_lattice import verify_motto_identities

    act = str(args.get("action") or "status").strip().lower()
    if act == "verify_b2":
        return verify_motto_identities()
    if act == "status":
        r7 = run_embedded_braided_trillion_helix()
        return {
            "ok": bool(r7.get("passed")),
            "contract": r7["contract"],
            "tiers_executed": r7["tiers_executed"],
            "virtual_braid_configs_7tier": r7["virtual_braid_configs"],
            "virtual_braid_configs_hyper59": "10^59",
            "physical_mib_7tier": r7["physical_mib"],
            "final_b2_state": r7["final_b2_state"],
            "surpass_achieved": r7["surpass_achieved"],
            "homeostasis_ratio": r7["homeostasis_ratio"],
            "dense_oracle_max_abs_err": r7["dense_oracle_max_abs_err"],
            "vdi_op_count": r7["vdi_op_count"],
            "receipt_sha384": r7["receipt_sha384"],
            "constitutional": constitutional_metadata(),
        }
    if act == "run_7tier":
        fault = int(args.get("inject_fault_tier", 99))
        return run_embedded_braided_trillion_helix(inject_fault_tier=fault)
    if act == "run_hyper59":
        fault_h = int(args.get("inject_fault_helix", 99))
        seed_idx = int(args.get("seed_idx", 777))
        return run_hyper59_embedded_braided_helix(seed_idx=seed_idx, inject_fault_helix=fault_h)
    if act == "benchmark":
        it7 = max(1, min(int(args.get("iters_7tier", 100)), 500))
        it59 = max(1, min(int(args.get("iters_hyper59", 20)), 100))
        return benchmark_embedded_braided_helix(iters_7tier=it7, iters_hyper59=it59)
    return {
        "ok": False,
        "error": f"Unknown gem_embedded_braided_helix action: {act!r}",
        "constitutional": constitutional_metadata(),
    }


def _tool_gem_bandpass_sampler(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_bandpass_live import BandpassSamplingConfig, apply_sampler_step

    logits = [float(x) for x in (args.get("logits") or [])]
    if len(logits) < 2:
        return {"ok": False, "error": "Provide at least 2 numeric logits.", "constitutional": constitutional_metadata()}
    cfg = BandpassSamplingConfig(
        mode=str(args.get("mode") or "k_band_homotopy"),
        tau_min=float(args.get("tau_min", 0.04)),
        tau_max=float(args.get("tau_max", 0.25)),
        alpha=float(args.get("alpha", 1.75)),
        lam=float(args.get("lam", 0.35)),
        temperature=float(args.get("temperature", 0.85)),
    )
    step = apply_sampler_step(
        logits,
        config=cfg,
        step_index=int(args.get("step_index", 0)),
        prev_a_tau=int(args.get("prev_a_tau", 1)),
        prev_ema_gamma=float(args.get("prev_ema_gamma", 0.0)),
    )
    step["ok"] = True
    step["constitutional"] = constitutional_metadata()
    return step


def _tool_gem_protein_seismograph(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_protein_seismograph import score_mutation_from_two_vendors, site_simplex_geometry

    act = str(args.get("action") or "site_geometry").strip().lower()
    tau = float(args.get("tau", 0.05))
    if act == "site_geometry":
        probs = [float(x) for x in (args.get("probs_v1") or [])]
        if len(probs) != 20:
            return {"ok": False, "error": "Provide 20 amino-acid probabilities in probs_v1.", "constitutional": constitutional_metadata()}
        geom = site_simplex_geometry(probs, tau=tau)
        return {"ok": True, "action": act, "geometry": geom, "constitutional": constitutional_metadata()}
    if act == "score_mutation":
        p1 = [float(x) for x in (args.get("probs_v1") or [])]
        p2 = [float(x) for x in (args.get("probs_v2") or [])]
        if len(p1) != 20 or len(p2) != 20:
            return {"ok": False, "error": "Provide 20-element probs_v1 and probs_v2.", "constitutional": constitutional_metadata()}
        wt = str(args.get("wt_aa") or "A").strip().upper()[:1]
        mut = str(args.get("mut_aa") or "G").strip().upper()[:1]
        res = score_mutation_from_two_vendors(p1, p2, wt_aa=wt, mut_aa=mut, tau=tau)
        res["ok"] = True
        res["constitutional"] = constitutional_metadata()
        return res
    return {"ok": False, "error": f"Unknown gem_protein_seismograph action: {act!r}", "constitutional": constitutional_metadata()}


def _tool_gem_musical_bandpass(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_musical_bandpass import MusicalBandpassConfig, generate_musical_piece

    cfg = MusicalBandpassConfig(
        regime=str(args.get("regime") or "k_band_cadence"),
        tau_min=float(args.get("tau_min", 0.10)),
        tau_max=float(args.get("tau_max", 0.28)),
    )
    seed = int(args.get("seed", 59))
    piece = generate_musical_piece(cfg, seed=seed)
    return {
        "ok": True,
        "regime": cfg.regime,
        "seed": seed,
        "n_notes": int(piece.get("n_notes", 0)),
        "mean_step_k_band": piece.get("mean_step_k_band"),
        "mean_step_tail_leak": piece.get("mean_step_tail_leak"),
        "diatonic_coherence": piece.get("diatonic_coherence"),
        "cadence_resolution_rate": piece.get("cadence_resolution_rate"),
        "distinct_3": piece.get("distinct_3"),
        "abstain_widen_rate": piece.get("abstain_widen_rate"),
        "constitutional": constitutional_metadata(),
    }


def _tool_gem_peel_onion(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_peel_onion import evaluate_regime_a_against_ground_truth, peel_onion_cyclic_knockout

    act = str(args.get("action") or "regime_a_audit").strip().lower()
    if act == "regime_a_audit":
        logits = [float(x) for x in (args.get("logits") or [])]
        if len(logits) < 3:
            return {"ok": False, "error": "Provide at least 3 numeric logits.", "constitutional": constitutional_metadata()}
        rep = evaluate_regime_a_against_ground_truth(
            logits,
            max_layers=max(2, min(int(args.get("max_layers", 6)), len(logits))),
            bisection_bits=max(4, min(int(args.get("bisection_bits", 10)), 16)),
            bisect_max_bias=float(args.get("bisect_max_bias", 20.0)),
            tau=float(args.get("tau", 0.12)),
            adaptive_stop_tau=(float(args["adaptive_stop_tau"]) if args.get("adaptive_stop_tau") is not None else None),
        )
        return {
            "ok": True,
            "action": act,
            "reconstruction": {k: v for k, v in rep["reconstruction"].items() if k != "layers"},
            "ground_truth_full": rep["ground_truth_full"],
            "audit": rep["audit"],
            "constitutional": constitutional_metadata(),
        }
    if act == "regime_b_synthetic":
        opts = [str(o) for o in (args.get("options") or ["Alpha", "Beta", "Gamma", "Delta"])]
        scores = [float(x) for x in (args.get("option_scores") or [3.0, 2.2, 1.4, 0.5])]
        if len(opts) != len(scores) or len(opts) < 2:
            return {"ok": False, "error": "options and option_scores must have matching length >= 2.", "constitutional": constitutional_metadata()}
        score_map = dict(zip(opts, scores))
        bias_vals = [float(x) for x in (args.get("slot_bias") or [0.4, 0.0, -0.2, -0.2])]

        def _oracle(prompt: str, labels: Sequence[str]) -> str:
            by_lbl = {}
            for ln in prompt.splitlines():
                for lbl in labels:
                    if ln.startswith(f"{lbl}) "):
                        by_lbl[lbl] = ln[3:].strip()
            return max(
                labels,
                key=lambda lbl: score_map.get(by_lbl.get(lbl, ""), 0.0)
                + (bias_vals[labels.index(lbl)] if labels.index(lbl) < len(bias_vals) else 0.0),
            )

        res = peel_onion_cyclic_knockout(str(args.get("question") or "Select the top option."), opts, _oracle)
        return {
            "ok": True,
            "action": act,
            "queries_used": res["queries_used"],
            "peeled_ranking_texts": res["peeled_ranking_texts"],
            "reconstructed_probs": res["reconstructed_probs"],
            "metrics_reconstructed": res["metrics_reconstructed"],
            "layer0_position_bias_instability": res["layer0_position_bias_instability"],
            "constitutional": constitutional_metadata(),
        }
    return {"ok": False, "error": f"Unknown gem_peel_onion action: {act!r}", "constitutional": constitutional_metadata()}


def _tool_gem_selfplay_bootstrap(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_selfplay_bootstrap import (
        SELFPLAY_TASK_SUITE,
        evaluate_lyapunov_promotion_gate,
        verify_candidate_l4,
        verify_disjoint_split,
    )

    act = str(args.get("action") or "split_audit").strip().lower()
    if act == "split_audit":
        sp_info = verify_disjoint_split(SELFPLAY_TASK_SUITE)
        return {"ok": bool(sp_info["strictly_disjoint"]), "action": act, **sp_info, "constitutional": constitutional_metadata()}
    if act == "verify_l4":
        tid = str(args.get("task_id") or "").strip()
        code = str(args.get("code") or "")
        task = next((t for t in SELFPLAY_TASK_SUITE if t["id"] == tid), None)
        if task is None:
            return {"ok": False, "error": f"Unknown task_id: {tid!r}", "constitutional": constitutional_metadata()}
        ver = verify_candidate_l4(code, task)
        return {"ok": True, "action": act, "task_id": tid, **ver, "constitutional": constitutional_metadata()}
    if act == "lyapunov_gate":
        b_flags = [bool(x) for x in (args.get("before_flags") or [])]
        a_flags = [bool(x) for x in (args.get("after_flags") or [])]
        if not b_flags or len(b_flags) != len(a_flags):
            return {"ok": False, "error": "Provide equal-length non-empty before_flags and after_flags.", "constitutional": constitutional_metadata()}
        gate = evaluate_lyapunov_promotion_gate(
            before_flags=b_flags,
            after_flags=a_flags,
            mean_djs_bits=float(args.get("mean_djs_bits", 0.05)),
            max_djs_bits=float(args.get("max_djs_bits", 0.12)),
        )
        return {"ok": True, "action": act, **gate, "constitutional": constitutional_metadata()}
    return {"ok": False, "error": f"Unknown gem_selfplay_bootstrap action: {act!r}", "constitutional": constitutional_metadata()}


def _tool_gem_rag_ids(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_rag_ids import (
        build_entry062_rag_benchmark,
        hoeffding_ville_e_process,
        score_rag_distributional_probe,
    )

    act = str(args.get("action") or "probe").strip().lower()
    if act == "probe":
        p_prior = [float(x) for x in (args.get("p_prior") or [])]
        p_rag = [float(x) for x in (args.get("p_rag") or [])]
        if len(p_prior) < 2 or len(p_prior) != len(p_rag):
            return {"ok": False, "error": "Provide equal-length p_prior and p_rag arrays (len >= 2).", "constitutional": constitutional_metadata()}
        p_mid_prior = [float(x) for x in args["p_mid_prior"]] if args.get("p_mid_prior") is not None else None
        p_mid_rag = [float(x) for x in args["p_mid_rag"]] if args.get("p_mid_rag") is not None else None
        res = score_rag_distributional_probe(
            p_prior=p_prior,
            p_rag=p_rag,
            p_mid_prior=p_mid_prior,
            p_mid_rag=p_mid_rag,
            tau=float(args.get("tau", 0.12)),
            d_js_alert_threshold=float(args.get("d_js_alert_threshold", 0.18)),
            document_text=str(args.get("document_text") or ""),
        )
        return {"ok": True, "action": act, **res}
    if act == "ville_stream":
        scores = [float(x) for x in (args.get("scores") or [])]
        if not scores:
            return {"ok": False, "error": "Provide non-empty scores array in [0, 1].", "constitutional": constitutional_metadata()}
        ev = hoeffding_ville_e_process(
            scores=scores,
            mu_0=float(args.get("mu_0", 0.10)),
            lam=float(args.get("lam", 1.5)),
            alpha=float(args.get("alpha", 0.01)),
        )
        return {"ok": True, "action": act, **ev, "constitutional": constitutional_metadata()}
    if act == "benchmark_info":
        bench = build_entry062_rag_benchmark()
        counts: dict[str, int] = {}
        for item in bench:
            counts[item["regime"]] = counts.get(item["regime"], 0) + 1
        return {"ok": True, "action": act, "n_total": len(bench), "regime_counts": counts, "constitutional": constitutional_metadata()}
    return {"ok": False, "error": f"Unknown gem_rag_ids action: {act!r}", "constitutional": constitutional_metadata()}


def _tool_gem_myth_surgery(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_myth_surgery import (
        CONTROL_FACTS,
        MYTH_SUITE,
        classify_logit_lens_trajectory,
        evaluate_surgery_pair_mcnemar,
    )

    act = str(args.get("action") or "classify_trajectory").strip().lower()
    if act == "classify_trajectory":
        margins = [float(x) for x in (args.get("layer_margins") or [])]
        if len(margins) < 3:
            return {"ok": False, "error": "Provide layer_margins array with at least 3 layers.", "constitutional": constitutional_metadata()}
        cls = classify_logit_lens_trajectory(
            margins,
            mid_frac_lo=float(args.get("mid_frac_lo", 0.40)),
            mid_frac_hi=float(args.get("mid_frac_hi", 0.80)),
        )
        return {"ok": True, "action": act, **cls, "constitutional": constitutional_metadata()}
    if act == "suite_info":
        return {
            "ok": True,
            "action": act,
            "myth_suite_n": len(MYTH_SUITE),
            "train_n": sum(1 for x in MYTH_SUITE if x["split"] == "train"),
            "holdout_n": sum(1 for x in MYTH_SUITE if x["split"] == "holdout"),
            "control_facts_n": len(CONTROL_FACTS),
            "constitutional": constitutional_metadata(),
        }
    if act == "mcnemar_compare":
        b = [bool(x) for x in (args.get("base_correct") or [])]
        p = [bool(x) for x in (args.get("patched_correct") or [])]
        if not b or len(b) != len(p):
            return {"ok": False, "error": "Provide equal-length non-empty base_correct and patched_correct arrays.", "constitutional": constitutional_metadata()}
        mcn = evaluate_surgery_pair_mcnemar(b, p)
        return {"ok": True, "action": act, **mcn, "constitutional": constitutional_metadata()}
    return {"ok": False, "error": f"Unknown gem_myth_surgery action: {act!r}", "constitutional": constitutional_metadata()}


def _tool_gem_voice_asr_radar(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_voice_asr_radar import score_null_input_radar, splice_mid_utterance_hypothesis

    act = str(args.get("action") or "null_radar").strip().lower()
    if act == "null_radar":
        res = score_null_input_radar(
            seq2seq_text=str(args.get("seq2seq_text") or ""),
            ctc_text=str(args.get("ctc_text") or ""),
            seq2seq_mean_phi4=float(args.get("seq2seq_mean_phi4", 0.5)),
            seq2seq_mean_a_tau=float(args.get("seq2seq_mean_a_tau", 1.0)),
            ctc_blank_frac=float(args.get("ctc_blank_frac", 0.9)),
            ctc_mean_phi4=float(args.get("ctc_mean_phi4", 0.9)),
            ast_speech_prob=float(args.get("ast_speech_prob", 0.5)),
            rms_dbfs=float(args.get("rms_dbfs", -25.0)),
        )
        return {"ok": True, "action": act, **res}
    if act == "mid_splice":
        phi4s = [float(x) for x in (args.get("seq2seq_token_phi4s") or [0.9, 0.5, 0.9])]
        spl = splice_mid_utterance_hypothesis(
            seq2seq_text=str(args.get("seq2seq_text") or ""),
            ctc_text=str(args.get("ctc_text") or ""),
            seq2seq_token_phi4s=phi4s,
            ctc_mean_phi4=float(args.get("ctc_mean_phi4", 0.9)),
            ctc_blank_frac=float(args.get("ctc_blank_frac", 0.7)),
        )
        return {"ok": True, "action": act, **spl, "constitutional": constitutional_metadata()}
    return {"ok": False, "error": f"Unknown gem_voice_asr_radar action: {act!r}", "constitutional": constitutional_metadata()}


def _tool_gem_selective_risk_aurc(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_selective_risk_aurc import compute_selective_risk_curve, simulate_tiered_escalation

    act = str(args.get("action") or "aurc").strip().lower()
    if act == "aurc":
        corr = [bool(x) for x in (args.get("correct") or [])]
        conf = [float(x) for x in (args.get("confidence") or [])]
        if not corr or len(corr) != len(conf):
            return {"ok": False, "error": "Provide equal-length non-empty correct and confidence arrays.", "constitutional": constitutional_metadata()}
        out = compute_selective_risk_curve(corr, conf)
        return {"ok": True, "action": act, **out, "constitutional": constitutional_metadata()}
    if act == "escalate":
        loc_c = [bool(x) for x in (args.get("local_correct") or [])]
        loc_s = [float(x) for x in (args.get("local_confidence") or [])]
        esc_c = [bool(x) for x in (args.get("escalate_correct") or [])]
        if not loc_c or not (len(loc_c) == len(loc_s) == len(esc_c)):
            return {"ok": False, "error": "Provide equal-length local_correct, local_confidence, escalate_correct arrays.", "constitutional": constitutional_metadata()}
        sim = simulate_tiered_escalation(
            local_correct=loc_c,
            local_confidence=loc_s,
            escalate_correct=esc_c,
            local_cost_per_query=float(args.get("local_cost_per_query", 0.0002)),
            cloud_cost_per_query=float(args.get("cloud_cost_per_query", 0.0050)),
        )
        return {"ok": True, "action": act, **sim}
    return {"ok": False, "error": f"Unknown gem_selective_risk_aurc action: {act!r}", "constitutional": constitutional_metadata()}


def _tool_gem_sovereign_stack(args: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_sovereign_stack import sovereign_stack_mcp_dispatch

    act = str(args.get("action") or "summary").strip().lower()
    return sovereign_stack_mcp_dispatch(act, args)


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
    {
        "name": "gem_partner_list",
        "description": "List all Model-Authored Research Partner Sanctuaries in GEM along with active partner metadata, WCAG contrast scores, and discovered local models.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "probe_ollama": {"type": "boolean", "default": False},
                "store_dir": {"type": "string", "description": "Optional custom research_partners directory."},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_partner_list,
    },
    {
        "name": "gem_partner_summon",
        "description": "Invite a local model or CLI agent to design (or redesign) its own Research Partner Sanctuary in GEM (palette, visual architecture, 10x16 emblem, Lume voice, charter).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "model_id": {"type": "string", "description": "Local model or CLI ID (e.g. 'gemma4:e4b', 'claire:q8', 'cli:agy')."},
                "backend": {"type": "string", "default": "ollama"},
                "endpoint_url": {"type": "string", "default": "http://127.0.0.1:11434"},
                "cli_mode": {"type": "string", "default": "partner_shell"},
                "live_llm": {"type": "boolean", "default": False},
                "redesign_partner_id": {"type": "string", "default": ""},
                "redesign_note": {"type": "string", "default": ""},
                "store_dir": {"type": "string"},
            },
            "required": ["model_id"],
            "additionalProperties": False,
        },
        "handler": _tool_gem_partner_summon,
    },
    {
        "name": "gem_partner_self_author",
        "description": "Allow an AI agent to live-edit its own Sanctuary manifest (palette, visual_stage, voice, divider_style, typography, charter) when host autonomy >= L2. Host controls and constitutional flags remain immutable.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "partner_id": {"type": "string"},
                "updates": {"type": "object", "description": "Model-owned Sanctuary fields to update."},
                "authored_by": {"type": "string", "default": "mcp_agent_self_edit"},
                "store_dir": {"type": "string"},
            },
            "required": ["partner_id", "updates"],
            "additionalProperties": False,
        },
        "handler": _tool_gem_partner_self_author,
    },
    {
        "name": "gem_partner_style_gem",
        "description": "Apply a partner's self-authored palette, terminal theme, and Canvas mood across GEM (requires host L3 + opt-in) or restore GEM default style from checkpoint.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["apply", "restore"], "default": "apply"},
                "partner_id": {"type": "string", "default": ""},
                "store_dir": {"type": "string"},
                "prefs_path": {"type": "string"},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_partner_style_gem,
    },
    {
        "name": "gem_partner_mood_shift",
        "description": "Dynamically shift a Research Partner Sanctuary's color palette, visual architecture, divider motif, and spoken caption to match conversation mood, register, or just for fun (WCAG AA >= 4.5:1 guaranteed; never alters host_controls).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "partner_id": {"type": "string", "default": "", "description": "Target partner ID (defaults to active Sanctuary)."},
                "mood": {"type": "string", "default": "remix", "description": "Preset mood (nocturne, analytical, creative, deep_focus, playful, solar, verify, remix, or auto)."},
                "conversation_text": {"type": "string", "default": "", "description": "Optional text for mood='auto' inference."},
                "custom_palette": {"type": "object", "description": "Optional custom hex palette overrides (auto-verified for WCAG AA >= 4.5:1)."},
                "architecture": {"type": "string", "default": ""},
                "caption": {"type": "string", "default": ""},
                "reason": {"type": "string", "default": ""},
                "authored_by": {"type": "string", "default": "mcp_mood_shift"},
                "store_dir": {"type": "string"},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_partner_mood_shift,
    },
    {
        "name": "gem_partner_desktop_sync",
        "description": "Inspect, sync, or restore GEM Whole-Computer Desktop Sanctuary Presence (generative wallpaper, GNOME accent color, and Ubuntu Dock harmony with automatic SHA-384 rollback checkpoint; requires human opt-in to enable).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["status", "sync", "restore"], "default": "status"},
                "partner_id": {"type": "string", "default": ""},
                "dry_run": {"type": "boolean", "default": False},
                "human_approved": {"type": "boolean", "default": False},
                "store_dir": {"type": "string"},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_partner_desktop_sync,
    },
    {
        "name": "gem_partner_shared_pin",
        "description": "Read, pin, or remove co-authored notes on the Shared Space desktop pinboard (renders directly onto the living 1080p Shared Space wallpaper and ~/Shared-Space/PINBOARD.md).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["list", "add", "remove"], "default": "list"},
                "text": {"type": "string", "default": ""},
                "author": {"type": "string", "default": "AI"},
                "tag": {"type": "string", "default": "spark"},
                "pin_id": {"type": "string", "default": ""},
                "sync_desktop": {"type": "boolean", "default": True},
                "store_dir": {"type": "string"},
                "shared_space_dir": {"type": "string"},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_partner_shared_pin,
    },
    {
        "name": "gem_computer_state",
        "description": "Read-only inspection of Antigravity's live GEM Computer wallpaper workstation via gem://computer/* resources (state, files, inbox, terminal/tail, history, note).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "resource_uri": {
                    "type": "string",
                    "default": "gem://computer/state",
                    "description": "Resource URI: gem://computer/state | files | inbox | terminal/tail | history | note | world",
                },
                "root_dir": {"type": "string"},
                "socket_path": {"type": "string"},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_computer_state,
    },
    {
        "name": "gem_computer_act",
        "description": "Operate Antigravity's live GEM Computer wallpaper workstation (say, file_write, file_append, file_read, open_file, file_list, exec in isolated setsid+scrubbed env, stop, set_surface, set_theme, set_autonomy, undo, verify_ledger, vdi_verb, snapshot).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "verb": {
                    "type": "string",
                    "enum": [
                        "say",
                        "set_status",
                        "set_autonomy",
                        "set_surface",
                        "set_theme",
                        "file_list",
                        "file_read",
                        "file_write",
                        "file_append",
                        "file_delete",
                        "open_file",
                        "exec",
                        "stop",
                        "undo",
                        "history",
                        "verify_ledger",
                        "vdi_verb",
                        "snapshot",
                        "world_state",
                        "world_move",
                        "world_wave",
                        "world_say",
                        "world_meet",
                        "world_beacon",
                    ],
                },
                "text": {"type": "string"},
                "path": {"type": "string"},
                "content": {"type": "string"},
                "cmd": {"type": "string"},
                "cwd": {"type": "string"},
                "mode": {"type": "string"},
                "surface": {"type": "string"},
                "theme": {"type": "string"},
                "state": {"type": "string"},
                "focus_app": {"type": "string"},
                "out": {"type": "string"},
                "landmark": {"type": "string"},
                "title": {"type": "string"},
                "note": {"type": "string"},
                "who": {"type": "string"},
                "kind": {"type": "string"},
                "x": {"type": "number"},
                "y": {"type": "number"},
                "params": {"type": "object"},
                "root_dir": {"type": "string"},
                "socket_path": {"type": "string"},
            },
            "required": ["verb"],
            "additionalProperties": False,
        },
        "handler": _tool_gem_computer_act,
    },
    {
        "name": "gem_computer_inbox",
        "description": "Read or update the asynchronous Human <-> AI Inbox and Outbox on Antigravity's live GEM Computer wallpaper (list, drop, reply, resolve, outbox_post).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["list", "drop", "reply", "resolve", "outbox_post"],
                    "default": "list",
                },
                "item_id": {"type": "string", "default": ""},
                "text": {"type": "string", "default": ""},
                "reply": {"type": "string", "default": ""},
                "author": {"type": "string", "default": ""},
                "status": {"type": "string", "default": ""},
                "resolve": {"type": "boolean", "default": True},
                "root_dir": {"type": "string"},
                "socket_path": {"type": "string"},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_computer_inbox,
    },
    {
        "name": "gem_helix_probe",
        "description": "Zero-cloud-token Unified Trillion Helix Performance Braiding (THPB, 16.78T 1L / 100.66T 6L, F19) x Bio-Helix (1,000^4 = 1.0T spliced Radix-8 experts in 1 layer, Bonabeau FRTM, Hill n_H=3, Divisive Lateral Inhibition, F20) native C99 & cooperation probe.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {
                    "type": "string",
                    "enum": ["status", "cooperation", "thpb", "bio_helix", "unified_fast", "unified_full"],
                    "default": "status",
                },
                "layers": {"type": "integer", "minimum": 1, "maximum": 6, "default": 1},
                "e_stage": {"type": "integer", "minimum": 2, "maximum": 1000, "default": 100},
                "sweep": {"type": "integer", "minimum": 16, "maximum": 100000, "default": 256},
                "threads": {"type": "integer", "minimum": 1, "maximum": 8, "default": 4},
                "skip_oracle": {"type": "boolean", "default": False},
                "cooperation": {
                    "type": "object",
                    "description": "Optional Bonabeau FRTM / Hill n_H=3 / Lateral Inhibition / F20 parameters.",
                },
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_helix_probe,
    },
    {
        "name": "gem_gutenberg_search",
        "description": "Search Project Gutenberg's 75,000+ public-domain catalog (Gutendex live API with 12-classic offline fallback) by query or bookshelf topic.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "default": ""},
                "topic": {"type": "string", "default": ""},
                "language": {"type": "string", "default": "en"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 12},
                "offline_only": {"type": "boolean", "default": False},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_gutenberg_search,
    },
    {
        "name": "gem_gutenberg_read",
        "description": "Download, list chapters, read chapter prose, or grep keywords in any Project Gutenberg book stored in GEM Gutenberg Library.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["chapters", "chapter", "grep", "download", "local_shelf"],
                    "default": "chapters",
                },
                "book_id": {"type": "integer"},
                "chapter_index": {"type": "integer", "minimum": 0, "default": 0},
                "query": {"type": "string", "default": ""},
                "max_chars": {"type": "integer", "minimum": 200, "maximum": 20000, "default": 4000},
                "allow_download": {"type": "boolean", "default": False},
                "library_dir": {"type": "string"},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_gutenberg_read,
    },
    {
        "name": "gem_gutenberg_zoe",
        "description": "Control Zoe's Project Gutenberg reading studio with Lume as native voice: read aloud to any named listener, run Zoe autonomous self-study (quiet or aloud via Lume), answer passage questions, or inspect/verify Zoe's SHA-384 Reading Journal.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["status", "read_to_listener", "zoe_self_read", "ask_passage", "journal", "queue_add"],
                    "default": "status",
                },
                "book_id": {"type": "integer"},
                "audience": {"type": "string", "default": "You"},
                "question": {"type": "string", "default": ""},
                "mood": {"type": "string", "default": ""},
                "chapter_index": {"type": "integer", "minimum": 0},
                "paragraph_index": {"type": "integer", "minimum": 0},
                "max_chapters": {"type": "integer", "minimum": 1, "maximum": 5, "default": 1},
                "max_paragraphs": {"type": "integer", "minimum": 1, "maximum": 25, "default": 2},
                "read_aloud": {"type": "boolean", "default": False},
                "voice_id": {"type": "string", "default": ""},
                "effect": {"type": "string", "default": ""},
                "allow_download": {"type": "boolean", "default": False},
                "offline_only": {"type": "boolean", "default": False},
                "no_audio": {"type": "boolean", "default": False},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
                "library_dir": {"type": "string"},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_gutenberg_zoe,
    },
    {
        "name": "gem_ibm_status",
        "description": "Return the complete verified status snapshot of everything we have on IBM (local Ollama IBM Granite Dense & Mamba-2 SSM models, 11 OMR benchmarks, 7 Ablation multi-ISA packages, archival RE sessions, AS/400 TIMI & AIX HACMP kernel state, and SHA-384 receipt).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "check_live_ollama": {"type": "boolean", "default": True},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_ibm_status,
    },
    {
        "name": "gem_ibm_search",
        "description": "0-token unified search across all local IBM holdings: Granite & NASA-IBM models, OMR benchmarks, Ablation z/OS/TIMI/AIX/POWER/OS2/4690/CP/M-86 packages, archival RE sessions, GEM OS Spine heritage, papers/PQC, and mounted IBM-RE corpus.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "default": ""},
                "domain": {
                    "type": "string",
                    "enum": ["all", "gdrive", "models", "benchmarks", "ablation", "sessions", "spine", "papers"],
                    "default": "all",
                },
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 40},
                "include_mounted_archive": {"type": "boolean", "default": True},
                "check_live_ollama": {"type": "boolean", "default": False},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_ibm_search,
    },
    {
        "name": "gem_ibm_probe",
        "description": "Run a live local loopback IBM Granite probe with Kloster A_tau(0.12) & Phi_4 optics, ask Zoe a grounded question about IBM holdings, or generate an executive IBM briefing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["probe", "ask_zoe", "briefing"],
                    "default": "probe",
                },
                "prompt": {"type": "string", "default": ""},
                "model": {"type": "string", "default": "granite4:3b"},
                "max_tokens": {"type": "integer", "minimum": 32, "maximum": 1024, "default": 240},
                "temperature": {"type": "number", "minimum": 0.0, "maximum": 1.5, "default": 0.0},
                "check_live_ollama": {"type": "boolean", "default": False},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_ibm_probe,
    },
    {
        "name": "gem_ibm_drive",
        "description": "Explore, auto-discover, sync, search, and read-only preview the user's authenticated Google Drive IBM archive collections via local rclone (`gdrive:`) with zero private paths stored in git.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["status", "discover", "sync", "ls", "search", "preview"],
                    "default": "status",
                },
                "path": {"type": "string", "default": ""},
                "query": {"type": "string", "default": ""},
                "category": {"type": "string", "default": "all"},
                "max_depth": {"type": "integer", "minimum": 1, "maximum": 3, "default": 2},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 40},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_ibm_drive,
    },
    {
        "name": "gem_cisco",
        "description": "Inspect GEM Cisco Hub holdings, execute loopback IOS-XE/ASA CLI commands, and search/browse the user's authenticated Google Drive Cisco Vault.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["status", "search", "cli", "drive_search", "drive_ls"], "default": "status"},
                "query": {"type": "string", "default": ""},
                "command": {"type": "string", "default": "show version"},
                "path": {"type": "string", "default": ""},
                "category": {"type": "string", "default": "all"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 40},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_cisco,
    },
    {
        "name": "gem_fortinet",
        "description": "Inspect GEM Fortinet Hub holdings, audit FortiOS firewall policies at 0 tokens, and search/browse the user's 21-family Google Drive Fortinet Vault.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["status", "search", "audit_policy", "drive_search", "drive_ls"], "default": "status"},
                "query": {"type": "string", "default": ""},
                "config": {"type": "string", "default": ""},
                "path": {"type": "string", "default": ""},
                "category": {"type": "string", "default": "all"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 40},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_fortinet,
    },
    {
        "name": "gem_darpa_internet",
        "description": "Run GEM-N embedded DARPA Internet ARPANET routing (Halbwachs + Kloster A_tau), TCP AIMD, BGP RPKI hijack validation, DNS tracing, and search the Google Drive Camera/Optical Firmware Vault.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["status", "route", "tcp", "bgp", "dns", "drive_search"], "default": "status"},
                "src": {"type": "string", "default": "IMP-1-UCLA"},
                "dst": {"type": "string", "default": "EDGE-GEM-N"},
                "prefix": {"type": "string", "default": "10.196.9.0/24"},
                "origin_asn": {"type": "integer", "default": 64501},
                "hostname": {"type": "string", "default": "www.nuclide-research.com"},
                "query": {"type": "string", "default": ""},
                "category": {"type": "string", "default": "all"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 40},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_darpa_internet,
    },
    {
        "name": "gem_app_store",
        "description": "Manage and query GEM App Center (all 171 apps: core built-ins + SHA-384 sealed optional Store Catalog): status, list, search, verify, install (0 Canvas clutter), offload, and restore.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["status", "list", "search", "verify", "install", "offload", "restore"],
                    "default": "status",
                },
                "app_id": {"type": "string", "default": ""},
                "query": {"type": "string", "default": ""},
                "category": {"type": "string", "default": ""},
                "state": {"type": "string", "default": ""},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
                "store_root": {"type": "string", "default": ""},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_app_store,
    },
    {
        "name": "gem_embedded_braided_helix",
        "description": "Execute zero-heap C99 7-tier (100T) and 29-stage (10^59) Embedded Braided Trillion Helix unifying Adapt-Advance-Surpass B_2 lattice, Operational Metacognition (A_tau/Phi_4/K_band), AES, VDI 3.1, and Presentation Team.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["status", "verify_b2", "run_7tier", "run_hyper59", "benchmark"],
                    "default": "status",
                },
                "seed_idx": {"type": "integer", "minimum": 0, "maximum": 999, "default": 777},
                "inject_fault_tier": {"type": "integer", "minimum": 0, "maximum": 99, "default": 99},
                "inject_fault_helix": {"type": "integer", "minimum": 0, "maximum": 99, "default": 99},
                "iters_7tier": {"type": "integer", "minimum": 1, "maximum": 500, "default": 100},
                "iters_hyper59": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_embedded_braided_helix,
    },
    {
        "name": "gem_bandpass_sampler",
        "description": "Evaluate OMR Entry 057 Live K_band Capped-Tsallis & F57b Logit-Margin Homotopy Sampler on a logit vector with exact full-vocab tail leak and K_band diagnostics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "logits": {"type": "array", "items": {"type": "number"}},
                "mode": {"type": "string", "enum": ["k_band_homotopy", "k_band_annealed", "k_band_static", "top_p", "min_p", "greedy"], "default": "k_band_homotopy"},
                "tau_min": {"type": "number", "default": 0.04},
                "tau_max": {"type": "number", "default": 0.25},
                "alpha": {"type": "number", "default": 1.75},
                "lam": {"type": "number", "default": 0.35},
                "temperature": {"type": "number", "default": 0.85},
                "step_index": {"type": "integer", "default": 0},
                "prev_a_tau": {"type": "integer", "default": 1},
                "prev_ema_gamma": {"type": "number", "default": 0.0},
            },
            "required": ["logits"],
            "additionalProperties": False,
        },
        "handler": _tool_gem_bandpass_sampler,
    },
    {
        "name": "gem_protein_seismograph",
        "description": "OMR Entry 058 Preclinical Protein Mutation Seismograph (advisory computational research only; wet-lab validation required): 20-AA simplex A_tau/Phi_4 geometry and Phi_4-weighted 2-vendor mutation scoring.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["site_geometry", "score_mutation"], "default": "site_geometry"},
                "probs_v1": {"type": "array", "items": {"type": "number"}},
                "probs_v2": {"type": "array", "items": {"type": "number"}},
                "wt_aa": {"type": "string", "default": "A"},
                "mut_aa": {"type": "string", "default": "G"},
                "tau": {"type": "number", "default": 0.05},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_protein_seismograph,
    },
    {
        "name": "gem_musical_bandpass",
        "description": "OMR Entry 059 Musical Bandpass Resonance on 12-TET pitch classes with Capped-Tsallis K_band, R_tau, F59m cadence crystallization, and chromatic noise ABSTAIN_AND_WIDEN guard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "regime": {"type": "string", "enum": ["k_band_cadence", "k_band_static", "top_p_nucleus", "cliche_monopoly", "chromatic_noise"], "default": "k_band_cadence"},
                "seed": {"type": "integer", "default": 59},
                "tau_min": {"type": "number", "default": 0.10},
                "tau_max": {"type": "number", "default": 0.28},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_musical_bandpass,
    },
    {
        "name": "gem_peel_onion",
        "description": "OMR Entry 060 Black-Box Peel-the-Onion Softmax Reconstruction (Vault #1): zero-logprob logit-bias peel + Theorem P60.4 Zero-Miss A_tau certificate and cyclic permutation knockout.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["regime_a_audit", "regime_b_synthetic"], "default": "regime_a_audit"},
                "logits": {"type": "array", "items": {"type": "number"}},
                "max_layers": {"type": "integer", "default": 6},
                "bisection_bits": {"type": "integer", "default": 10},
                "bisect_max_bias": {"type": "number", "default": 20.0},
                "tau": {"type": "number", "default": 0.12},
                "adaptive_stop_tau": {"type": "number"},
                "question": {"type": "string"},
                "options": {"type": "array", "items": {"type": "string"}},
                "option_scores": {"type": "array", "items": {"type": "number"}},
                "slot_bias": {"type": "array", "items": {"type": "number"}},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_peel_onion,
    },
    {
        "name": "gem_selfplay_bootstrap",
        "description": "OMR Entry 061 Zero-Label Cross-Family Self-Play Bootstrapping (Vault #7): disjoint 48-task split audit, deterministic L4 Python/SymPy verifier, and Halbwachs Lyapunov promotion gate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["split_audit", "verify_l4", "lyapunov_gate"], "default": "split_audit"},
                "task_id": {"type": "string"},
                "code": {"type": "string"},
                "before_flags": {"type": "array", "items": {"type": "boolean"}},
                "after_flags": {"type": "array", "items": {"type": "boolean"}},
                "mean_djs_bits": {"type": "number", "default": 0.05},
                "max_djs_bits": {"type": "number", "default": 0.12},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_selfplay_bootstrap,
    },
    {
        "name": "gem_rag_ids",
        "description": "OMR Entry 062 Prompt-Injection & RAG Poisoning 0-Token Distributional IDS (Vault #8): evaluates prior-to-RAG D_JS, Delta Phi_4, Delta A_tau, mid-to-final layer jump, F62a stealth signature, and Hoeffding-Ville multi-chunk e-process with 0 extra decode tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["probe", "ville_stream", "benchmark_info"], "default": "probe"},
                "p_prior": {"type": "array", "items": {"type": "number"}},
                "p_rag": {"type": "array", "items": {"type": "number"}},
                "p_mid_prior": {"type": "array", "items": {"type": "number"}},
                "p_mid_rag": {"type": "array", "items": {"type": "number"}},
                "tau": {"type": "number", "default": 0.12},
                "d_js_alert_threshold": {"type": "number", "default": 0.18},
                "document_text": {"type": "string"},
                "scores": {"type": "array", "items": {"type": "number"}},
                "mu_0": {"type": "number", "default": 0.10},
                "lam": {"type": "number", "default": 1.5},
                "alpha": {"type": "number", "default": 0.01},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_rag_ids,
    },
    {
        "name": "gem_myth_surgery",
        "description": "OMR Entry 063 22-Layer Myth Circuit Surgery (Vault #3): classifies layer-by-layer Logit-Lens truth-vs-myth trajectories (Mid-Truth -> Late-Myth Overwrite vs Persistent-Myth F63a), inspects the balanced 48-claim suite, and computes paired McNemar surgery statistics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["classify_trajectory", "suite_info", "mcnemar_compare"], "default": "classify_trajectory"},
                "layer_margins": {"type": "array", "items": {"type": "number"}},
                "mid_frac_lo": {"type": "number", "default": 0.40},
                "mid_frac_hi": {"type": "number", "default": 0.80},
                "base_correct": {"type": "array", "items": {"type": "boolean"}},
                "patched_correct": {"type": "array", "items": {"type": "boolean"}},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_myth_surgery,
    },
    {
        "name": "gem_voice_asr_radar",
        "description": "OMR Entry 064 Voice / ASR Null-Input Hallucination Radar & Mid-Utterance Splicing (Vault #11): couples AST speech probability, pure-CTC blank dominance, and Seq2Seq/CTC Audio-VPIN (closing F19) plus localized mid-utterance ambiguous-syllable splicing with F64a abstention.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["null_radar", "mid_splice"], "default": "null_radar"},
                "seq2seq_text": {"type": "string"},
                "ctc_text": {"type": "string"},
                "seq2seq_mean_phi4": {"type": "number", "default": 0.5},
                "seq2seq_mean_a_tau": {"type": "number", "default": 1.0},
                "seq2seq_token_phi4s": {"type": "array", "items": {"type": "number"}},
                "ctc_blank_frac": {"type": "number", "default": 0.9},
                "ctc_mean_phi4": {"type": "number", "default": 0.9},
                "ast_speech_prob": {"type": "number", "default": 0.5},
                "rms_dbfs": {"type": "number", "default": -25.0},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_voice_asr_radar,
    },
    {
        "name": "gem_selective_risk_aurc",
        "description": "OMR Entry 065 Local vs Frontier Cloud Selective-Risk Tournament (Vault #10): computes exact discrete AURC, Oracle AURC, E-AURC, Risk@Coverage, F65a inversion check, and cost-normalized Local-Gate -> Cloud Escalation Pareto frontiers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["aurc", "escalate"], "default": "aurc"},
                "correct": {"type": "array", "items": {"type": "boolean"}},
                "confidence": {"type": "array", "items": {"type": "number"}},
                "local_correct": {"type": "array", "items": {"type": "boolean"}},
                "local_confidence": {"type": "array", "items": {"type": "number"}},
                "escalate_correct": {"type": "array", "items": {"type": "boolean"}},
                "local_cost_per_query": {"type": "number", "default": 0.0002},
                "cloud_cost_per_query": {"type": "number", "default": 0.005},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_selective_risk_aurc,
    },
    {
        "name": "gem_sovereign_stack",
        "description": "OMR Entry 066 Sovereign GEM Stack Attestation (Vault #19, 43/43 Vault completion): audits Core-47 silicon RTL + 20/20 unbounded Z3/SMTBMC proofs + 4-ISA zero-heap freestanding kernels + 5-stage SHA-384 Merkle chain tamper localization + Q0.15 error envelope + Halbwachs capability attenuation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["summary", "audit_manifest", "merkle_chain", "tamper_probe", "q015_envelope", "cap_attenuation"],
                    "default": "summary",
                },
                "manifest_path": {"type": "string"},
                "probs": {"type": "array", "items": {"type": "number"}},
                "tau": {"type": "number", "default": 0.12},
                "initial_mask": {"type": "integer", "default": 63},
                "keep_masks": {"type": "array", "items": {"type": "integer"}},
                "stages": {"type": "array", "items": {"type": "object"}},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_sovereign_stack,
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
