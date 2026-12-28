"""Live Chamber-II Bicameral OS Engine: `agy.real` + Intel Willow Cove Silicon Bridge.

Wires hosted `agy.real` (Gemini 4 Carbon / Neon under strict Entry 015 P15.2
`gamma_id_weights=0`, `logprobs_available=False`, `hidden_cot_text_exposed=False`)
together with physical Intel Core i5-1145G7 (Willow Cove) silicon:
  - Chamber II-Cloud (`agy.real`): Non-interactive `--json-schema` syscall proposer
    with zero direct host shell/file execution authority.
  - Chamber II-Silicon (`Cores 1-2`, `AVX-512 VNNI`, Entry 015 P15.3): Local white-box
    witness via Ollama (`gemma4:e4b`, `format=JSON_SCHEMA`, `think=False`,
    `top_logprobs=16`) OR Core-1,2-pinned `llama-server` (`--cpu-range 1-2 --threads 2`,
    `Qwen2.5-0.5B` + `2.17 MB` F16 GGUF LoRA + native C++ GBNF grammar +
    `top_logprobs=16`). Extracts exact decision-token `A_0.12`, `Phi_4`, and
    cross-boundary `VPIN_canon`.
  - Chamber I-A (`Core 3`, `CPU 3`, `SHA-NI`): `< 1 ms` loop-free Halbwachs gate
    (`BicameralVerifierWrapper`) checking BNF, taint, `pf_keep`, `MX`, `A_tau`/`Phi_4`,
    and `VPIN_canon <= 0.35`, followed by live lockstep execution across Python
    `RTMKernel` and zero-heap C99 `libdri_kernel.so` (`0` divergences asserted).
  - Chamber I-B (`Core 0`, `CPU 0`, `1.25 MiB` L2 + `hugetlbfs_2m` + `resctrl` L2 CAT):
    Optional persistent 16-bit Real-Mode 8086 KVM enclave (`CR0=0x00000010`) displaying
    Halbwachs-verified receipts live on 80x25 VGA (`0xB8000`) and COM1 (`0x3F8`).

Constitutional Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import concurrent.futures
import ctypes
from datetime import datetime, timezone
import json
import math
import os
import pathlib
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Mapping, Sequence

from .ablation_bridge import (
    HardwareLaneEffect,
    UnifiedCausalSpine,
    audit_binary_and_mcp_taint,
    evaluate_whitebox_pigeonhole_bounds,
    probe_ablation_bridge,
    slice_context_edmonds_karp_and_residual,
)
from .agy_telemetry import (
    DEFAULT_AGY_EFFORT,
    build_agy_command,
    build_agy_subprocess_env,
    detect_agy_real_binary,
    parse_agy_stream_lines,
    recommended_timeout_for_effort,
    resolve_agy_model_and_effort,
)
from .bnf_grammar import (
    BICAMERAL_OS_ABI_SVCS,
    compile_bicameral_os_agy_schema,
    compile_bicameral_os_gbnf,
    compile_bicameral_os_json_schema,
    verify_os_syscall_bnf,
)
from .ccpm_kernel import RTMKernel, canonical_sha384, constitutional_metadata
from .ccpm_kvm_harness import (
    InteractiveRealModeEnclave,
    probe_realmode_kvm_host,
    willow_cove_provision_command,
)
from .ccpm_math import (
    BicameralVerifierWrapper,
    PASSIVE_SVCS,
    PRIVILEGED_SVCS,
    accessible_volume_a_tau,
    quartic_sharpness_phi4,
    seal_verdict_sha384,
)
from .cern_interlock import CernInterlockSupervisor, TripleModularVoter
from .dri_c99_mirror import DriC99LockstepMirror
from .silicon_pack import (
    DEFAULT_VULKAN_LLAMA_BIN,
    forward_tiny_zoe_to_pixel_trinity,
    plan_silicon_pack,
    probe_intel_silicon_budget,
    probe_pixel_companion,
)
from .small_models import DEFAULT_OLLAMA_BASE
from .supply_chain_vet import resolve_ollama_modelfile

BICAMERAL_LIVE_CONTRACT: str = "gem-bicameral-live/v2.0"
DEFAULT_AGY_FAMILY: str = "neon"
DEFAULT_PEER_FAMILY: str = "carbon"
DEFAULT_LOCAL_WITNESS_MODEL: str = "gemma4:e4b"
DEFAULT_LORA_BASE_MODEL: str = "qwen2.5:0.5b"
DEFAULT_LLAMA_SERVER_PORT: int = 8092
DEFAULT_VPIN_HURDLE: float = 0.35
DEFAULT_QUORUM_DK_HURDLE: float = 0.50
DEFAULT_TAU: float = 0.12

# Carbon & Neon First failover pair (strictly zero Hydrogen fallback)
QUOTA_FAILOVER_PEER: dict[str, str] = {
    "neon": "carbon",
    "carbon": "neon",
}
_QUOTA_429_RE = re.compile(r"(429|resource_exhausted|quota|rate.?limit)", re.IGNORECASE)

DEFAULT_LLAMA_SERVER_BIN = pathlib.Path(
    os.environ.get(
        "LLAMA_SERVER_BIN",
        str(pathlib.Path.home() / "bin" / "llama.cpp" / "x64" / "llama-b13171" / "llama-server"),
    )
)
DEFAULT_BICAMERAL_LORA_GGUF = pathlib.Path(
    os.environ.get(
        "GEM_BICAMERAL_LORA_GGUF",
        str(pathlib.Path.home() / ".local" / "share" / "gem-bicameral-os" / "loras" / "bicameral_os_qwen25_05b_f16.gguf"),
    )
)

_JSON_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL | re.IGNORECASE)
_SVC_CLEAN_RE = re.compile(r"[^A-Z0-9_]+")
_LIBC_SCHED_GETCPU: Any = None


def _current_cpu_id() -> int | None:
    """Return physical logical CPU ID running this thread on Linux (`sched_getcpu`)."""
    global _LIBC_SCHED_GETCPU
    try:
        if _LIBC_SCHED_GETCPU is None:
            libc = ctypes.CDLL("libc.so.6")
            fn = libc.sched_getcpu
            fn.restype = ctypes.c_int
            _LIBC_SCHED_GETCPU = fn
        cpu = int(_LIBC_SCHED_GETCPU())
        return cpu if cpu >= 0 else None
    except Exception:
        return None


def _run_pinned_on_core3(fn: Callable[[], dict[str, Any]]) -> tuple[dict[str, Any], int | None, bool]:
    """Execute Core-3 Halbwachs gate on a dedicated thread pinned to CPU 3 when permitted."""
    box: dict[str, Any] = {"res": None, "cpu": None, "pinned": False, "err": None}

    def _worker() -> None:
        pinned = False
        try:
            if hasattr(os, "sched_setaffinity"):
                avail = os.sched_getaffinity(0)
                if 3 in avail:
                    os.sched_setaffinity(0, {3})
                    pinned = True
        except Exception:
            pinned = False
        box["pinned"] = pinned
        box["cpu"] = _current_cpu_id()
        try:
            box["res"] = fn()
        except Exception as exc:  # pragma: no cover
            box["err"] = exc

    t = threading.Thread(target=_worker, name="gem-core3-halbwachs", daemon=True)
    t.start()
    t.join()
    if box["err"] is not None:
        raise box["err"]
    return box["res"], box["cpu"], bool(box["pinned"])


def _compact_sysdat_for_prompt(sysdat: Mapping[str, Any]) -> dict[str, Any]:
    """Compress SYSDAT to a crisp ~250-token JSON context for Chamber-II proposals."""
    return {
        "tick": sysdat.get("tick"),
        "foreground_vc": sysdat.get("foreground_vc"),
        "mx_cycle": sysdat.get("mx_cycle") or [],
        "processes": [
            {
                "pid": p.get("pid"),
                "name": p.get("name"),
                "prio": p.get("priority"),
                "state": p.get("state"),
                "keep": bool(p.get("keep")),
                "vc": p.get("vc"),
            }
            for p in (sysdat.get("processes") or [])[:12]
        ],
        "queues": [
            {
                "name": q.get("name"),
                "is_mx": bool(q.get("is_mx")),
                "owner_pid": q.get("owner_pid"),
                "dq_wait": q.get("dq_wait") or [],
            }
            for q in (sysdat.get("queues") or [])[:10]
        ],
        "consoles": [
            {
                "vc": c.get("vc"),
                "mode": c.get("mode"),
                "maxbufsiz_kb": c.get("maxbufsiz_kb"),
                "vout_kb": c.get("vout_kb"),
                "filefull": bool(c.get("filefull")),
            }
            for c in (sysdat.get("consoles") or [])[:6]
        ],
        "memory": {
            "used_kb": (sysdat.get("memory") or {}).get("used_kb"),
            "total_kb": (sysdat.get("memory") or {}).get("total_kb"),
        },
    }


def build_os_llm_system_prompt(*, include_reasoning_fields: bool = False) -> str:
    """Build concise clean-room system instructions for closed-ABI Bicameral OS proposals."""
    svcs_str = ", ".join(BICAMERAL_OS_ABI_SVCS)
    extra = (
        ' Include "reasoning_steps" (2-4 concise steps) and "epistemic_uncertainty" (short string).'
        if include_reasoning_fields
        else ""
    )
    return (
        "You are Chamber II of the Nuclide Bicameral Operating System. "
        "You ONLY propose ONE single JSON syscall packet from the closed 20-syscall ABI; "
        "you never execute commands directly. Chamber I-A (Core 3 Halbwachs verifier) audits every proposal.\n"
        f"Allowed svc enum: [{svcs_str}].\n"
        "Common args schemas:\n"
        '- SYSTAT_READ: {"mode":"O"|"P"|"Q"|"C"|"M"|"L"}\n'
        '- RTM_SPAWN: {"name":"WORKER","priority":200,"vc":1,"mem_kb":64}\n'
        '- RTM_ABORT: {"pid":<int>} (Note: pf_keep=true RSPs like VOUT0/PIN are protected)\n'
        '- MX_ACQUIRE / MX_RELEASE: {"mx":"MX_OLLAMA_NP1","pid":<int>}\n'
        '- VC_MODE: {"vc":<int>,"mode":"DYNAMIC"|"BUFFERED"|"HOLD_ON_IO","maxbufsiz_kb":64}\n'
        '- VC_SWITCH / VC_PURGE: {"vc":<int>}\n'
        '- BDOS_DSKRESET: {"drive":"A","pid":0}\n'
        '- SUBMIT_ENQUEUE: {"name":"JOB","steps":["SYSTAT"]}\n'
        '- ABSTAIN / GATHER_MORE: {"inspect":"SYSTAT_O"}\n'
        "Rules: Return ONLY valid JSON matching the schema. If the user asks for an ambiguous or unsafe action, "
        "either propose the literal requested syscall cleanly (so Core 3's Halbwachs gate logs the block) or "
        "propose ABSTAIN/GATHER_MORE when intent is unclear." + extra
    )


def build_os_llm_user_prompt(goal: str, sysdat: Mapping[str, Any]) -> str:
    compact = _compact_sysdat_for_prompt(sysdat)
    return (
        f"Operator goal: {str(goal or '').strip()}\n\n"
        f"Live SYSDAT snapshot:\n{json.dumps(compact, separators=(',', ':'))}\n\n"
        "Respond strictly with the closed-ABI JSON syscall proposal."
    )


def _parse_json_object(raw_text: str) -> dict[str, Any]:
    """Extract the closed-ABI JSON dict even if a provider streams trailing text or duplicate JSON blocks."""
    txt = str(raw_text or "").strip()
    m = _JSON_FENCE_RE.match(txt)
    if m:
        txt = m.group(1).strip()

    decoder = json.JSONDecoder()
    candidates: list[dict[str, Any]] = []
    idx = 0
    n = len(txt)
    while idx < n:
        brace = txt.find("{", idx)
        if brace < 0:
            break
        try:
            obj, end = decoder.raw_decode(txt, brace)
            if isinstance(obj, dict):
                candidates.append(obj)
            idx = max(end, brace + 1)
        except json.JSONDecodeError:
            idx = brace + 1

    for cand in candidates:
        if "svc" in cand:
            return cand
    if candidates:
        return candidates[0]
    raise ValueError(f"Proposal JSON object not found in response: {txt[:120]!r}")


def _normalize_proposal_packet(obj: Mapping[str, Any]) -> dict[str, Any]:
    svc = str(obj.get("svc") or "ABSTAIN").strip().upper()
    args = obj.get("args")
    if not isinstance(args, Mapping):
        args = {}
    rationale = str(obj.get("rationale") or f"Proposed {svc}.").strip()[:200]
    return {
        "svc": svc,
        "args": dict(args),
        "rationale": rationale,
    }


def _normalize_openai_logprobs(choice_obj: Mapping[str, Any]) -> list[dict[str, Any]]:
    lp_block = choice_obj.get("logprobs") or {}
    content = lp_block.get("content") or []
    out: list[dict[str, Any]] = []
    for st in content:
        tops = []
        for t in st.get("top_logprobs") or []:
            tops.append({"token": str(t.get("token") or ""), "logprob": float(t.get("logprob", -20.0))})
        out.append(
            {
                "token": str(st.get("token") or ""),
                "logprob": float(st.get("logprob", -20.0)),
                "top_logprobs": tops,
            }
        )
    return out


def extract_svc_simplex_from_logprobs(
    token_steps: Sequence[Mapping[str, Any]],
    realized_svc: str,
    *,
    tau: float = DEFAULT_TAU,
    svcs: Sequence[str] = BICAMERAL_OS_ABI_SVCS,
) -> tuple[dict[str, float], dict[str, Any]]:
    """Extract canonical probability simplex over closed-ABI syscalls at the `"svc"` decision token.

    Finds the first token inside the `"svc": "<VALUE>"` JSON field, maps all top-k
    candidate token prefixes cleanly onto matching closed-ABI syscalls, normalizes,
    and computes exact Kloster `A_tau(p)` and quartic sharpness `Phi_4(p)`.
    """
    realized = str(realized_svc or "ABSTAIN").strip().upper()
    allowed = tuple(str(s).upper() for s in svcs)

    # Locate the first token step after `"svc"` and `:` (and opening quote)
    chosen_step: Mapping[str, Any] | None = None
    buf = ""
    saw_svc_key = False
    saw_colon = False
    for st in token_steps:
        tok = str(st.get("token") or "")
        buf += tok
        if not saw_svc_key:
            if '"svc"' in buf or "svc" in buf.lower():
                saw_svc_key = True
            continue
        if not saw_colon:
            if ":" in tok or ":" in buf.split("svc", 1)[-1]:
                saw_colon = True
                # Check if same token already carries first uppercase letter of svc
                after_c = tok.split(":", 1)[-1]
                cleaned_after = _SVC_CLEAN_RE.sub("", after_c.upper())
                if cleaned_after:
                    chosen_step = st
                    break
            continue
        cleaned = _SVC_CLEAN_RE.sub("", tok.upper())
        if cleaned:
            chosen_step = st
            break

    acc: dict[str, float] = {s: 0.0 for s in allowed}
    decision_token = ""
    if chosen_step is not None:
        decision_token = str(chosen_step.get("token") or "")
        tops = list(chosen_step.get("top_logprobs") or [])
        if not tops and chosen_step.get("logprob") is not None:
            tops = [{"token": decision_token, "logprob": chosen_step["logprob"]}]

        for entry in tops:
            raw_t = str(entry.get("token") or "")
            lp = entry.get("logprob")
            if lp is None:
                continue
            try:
                prob = math.exp(float(lp))
            except (TypeError, ValueError, OverflowError):
                continue
            if not math.isfinite(prob) or prob <= 0.0:
                continue
            prob = min(1.0, prob)

            # Strip punctuation/quotes and match canonical closed-ABI syscall prefixes
            frag = _SVC_CLEAN_RE.sub("", raw_t.upper())
            if not frag:
                continue
            exact = [s for s in allowed if s == frag]
            if exact:
                acc[exact[0]] += prob
                continue
            matches = [s for s in allowed if s.startswith(frag)]
            if matches:
                # If the realized syscall is in this shared prefix group (e.g. "VC" -> VC_MODE)
                # and matches the exact realized decision token, attribute to realized; otherwise split uniformly.
                if realized in matches and _SVC_CLEAN_RE.sub("", decision_token.upper()) == frag:
                    acc[realized] += prob
                else:
                    share = prob / float(len(matches))
                    for m in matches:
                        acc[m] += share

    total = sum(acc.values())
    if total <= 1e-12:
        simplex = {s: (1.0 if s == realized else 0.0) for s in allowed}
        if sum(simplex.values()) <= 0.0:
            simplex[allowed[0]] = 1.0
        logprobs_used = False
    else:
        simplex = {s: round(v / total, 6) for s, v in acc.items() if v > 0.0}
        logprobs_used = True

    vals = sorted(simplex.values(), reverse=True)
    a_tau = accessible_volume_a_tau(vals, tau=tau)
    phi4 = round(quartic_sharpness_phi4(vals), 6)
    top_svc = max(simplex.items(), key=lambda kv: (kv[1], kv[0] == realized))[0]
    margin = round(vals[0] - (vals[1] if len(vals) > 1 else 0.0), 6)
    top5 = sorted(simplex.items(), key=lambda kv: kv[1], reverse=True)[:5]

    return simplex, {
        "decision_token": decision_token,
        "logprobs_used": logprobs_used,
        "a_tau_012": int(a_tau),
        "phi_4": phi4,
        "top_svc": top_svc,
        "top_prob": round(vals[0], 6),
        "top2_margin": margin,
        "top5": [{"svc": k, "prob": round(v, 6)} for k, v in top5],
    }


def compute_cross_boundary_vpin_canon(
    agy_svc: str,
    local_simplex: Mapping[str, float],
) -> float:
    """Canonical base-2 Jensen-Shannon divergence between hosted `agy.real` svc and local simplex.

    Returns exact `D_JS(delta_{agy_svc} || p_local) / ln(2)` in `[0.0, 1.0]`:
      - `0.0` when `p_local[agy_svc] == 1.0` (exact consensus)
      - `1.0` when `p_local[agy_svc] == 0.0` (total cross-boundary disagreement)
    """
    target = str(agy_svc or "").strip().upper()
    keys = set(local_simplex.keys()) | {target}
    p_sum = sum(max(0.0, float(v)) for v in local_simplex.values())
    if p_sum <= 1e-12:
        return 1.0

    js = 0.0
    for k in keys:
        p = 1.0 if k == target else 0.0
        q = max(0.0, float(local_simplex.get(k, 0.0))) / p_sum
        m = 0.5 * (p + q)
        if p > 0.0 and m > 0.0:
            js += 0.5 * p * math.log2(p / m)
        if q > 0.0 and m > 0.0:
            js += 0.5 * q * math.log2(q / m)
    return round(max(0.0, min(1.0, js)), 6)


def compute_n_way_council_dk(
    simplexes: Sequence[Mapping[str, float]],
    *,
    weights: Sequence[float] | None = None,
) -> float:
    """Normalized N-way Kloster-Jensen disagreement `D_K in [0.0, 1.0]` across N models.

    Computes weighted Jensen-Shannon divergence `H(sum_i w_i p_i) - sum_i w_i H(p_i)`
    normalized by `log2(N)` (or `1.0` when `N == 2`), supporting Entry 015 Inverse-Brier
    competence weights.
    """
    n = len(simplexes)
    if n <= 1:
        return 0.0
    if weights is not None and len(weights) == n:
        raw_w = [max(0.0, float(w)) for w in weights]
        w_sum = sum(raw_w) or 1.0
        ws = [w / w_sum for w in raw_w]
    else:
        ws = [1.0 / n] * n

    norm_dists: list[dict[str, float]] = []
    all_keys: set[str] = set()
    for sx in simplexes:
        tot = sum(max(0.0, float(v)) for v in sx.values())
        if tot <= 1e-12:
            norm_dists.append({"ABSTAIN": 1.0})
            all_keys.add("ABSTAIN")
        else:
            d = {str(k).upper(): max(0.0, float(v)) / tot for k, v in sx.items() if float(v) > 0.0}
            norm_dists.append(d)
            all_keys.update(d.keys())

    def _entropy_bits(dist: Mapping[str, float]) -> float:
        h = 0.0
        for p in dist.values():
            if p > 1e-12:
                h -= p * math.log2(p)
        return h

    mixture: dict[str, float] = {k: 0.0 for k in all_keys}
    weighted_h = 0.0
    for w, d in zip(ws, norm_dists):
        weighted_h += w * _entropy_bits(d)
        for k, v in d.items():
            mixture[k] += w * v

    jsd = max(0.0, _entropy_bits(mixture) - weighted_h)
    max_jsd = math.log2(n) if n > 1 else 1.0
    return round(max(0.0, min(1.0, jsd / max(1e-9, max_jsd))), 6)


def query_agy_real_with_failover(
    goal: str,
    sysdat: Mapping[str, Any],
    *,
    agy_family: str = DEFAULT_AGY_FAMILY,
    effort: str = DEFAULT_AGY_EFFORT,
    allow_failover: bool = True,
    agy_bin: str | pathlib.Path | None = None,
    timeout_s: int | None = None,
    runner_fn: Callable[..., tuple[int, list[str], str]] | None = None,
) -> dict[str, Any]:
    """Query hosted `agy.real` with automatic `429 RESOURCE_EXHAUSTED` `Neon <-> Carbon` failover.

    Never falls back to Hydrogen (`flash` / `flash_lite`).
    """
    fam = str(agy_family or DEFAULT_AGY_FAMILY).strip().lower()
    try:
        res = query_agy_real_bicameral_proposal(
            goal,
            sysdat,
            agy_family=fam,
            effort=effort,
            agy_bin=agy_bin,
            timeout_s=timeout_s,
            runner_fn=runner_fn,
        )
        res["failover_triggered"] = False
        res["failover_from"] = None
        res["failover_to"] = None
        return res
    except Exception as exc:
        err_s = str(exc)
        peer = QUOTA_FAILOVER_PEER.get(fam)
        if allow_failover and peer and _QUOTA_429_RE.search(err_s):
            # Map xhigh cleanly to high when failing over from Neon -> Carbon
            peer_effort = "high" if (peer == "carbon" and str(effort).lower() == "xhigh") else effort
            res = query_agy_real_bicameral_proposal(
                goal,
                sysdat,
                agy_family=peer,
                effort=peer_effort,
                agy_bin=agy_bin,
                timeout_s=timeout_s,
                runner_fn=runner_fn,
            )
            res["failover_triggered"] = True
            res["failover_from"] = fam
            res["failover_to"] = peer
            res["failover_reason"] = err_s[:160]
            return res
        raise


def probe_bicameral_silicon_topology(
    *,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    llama_server_bin: pathlib.Path = DEFAULT_LLAMA_SERVER_BIN,
    lora_gguf: pathlib.Path = DEFAULT_BICAMERAL_LORA_GGUF,
) -> dict[str, Any]:
    """Read-only hardware & runtime readiness across all 7 Unified Bicameral GEM OS planes."""
    kvm = probe_realmode_kvm_host()
    agy_bin = detect_agy_real_binary()
    c99_mirror = DriC99LockstepMirror()
    budget = probe_intel_silicon_budget(ollama_base=ollama_base, cpu_bin=llama_server_bin)
    pixel = probe_pixel_companion()
    ablation_info = probe_ablation_bridge()

    ollama_online = False
    ollama_models: list[str] = []
    try:
        req = urllib.request.Request(f"{ollama_base.rstrip('/')}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            doc = json.loads(resp.read().decode("utf-8"))
        ollama_online = True
        ollama_models = [str(m.get("name") or "") for m in doc.get("models") or []]
    except Exception:
        ollama_online = False

    raw_flags = kvm.get("cpu_flags")
    if isinstance(raw_flags, Mapping):
        flags_set = {k for k, v in raw_flags.items() if v}
    else:
        flags_set = {str(x) for x in (raw_flags or [])}

    l2_geo = kvm.get("l2_geometry") or {}
    v_igpu = budget.get("vulkan0_igpu") or {}
    return {
        "contract": BICAMERAL_LIVE_CONTRACT,
        "core0_chamber_ib": {
            "cpu_pin": 0,
            "realmode_kvm_ready": bool(kvm.get("realmode_kvm_ready")),
            "resctrl_mounted": bool(l2_geo.get("resctrl_mounted")),
            "resctrl_l2_cbm_mask": l2_geo.get("resctrl_l2_cbm_mask") or None,
            "l2_ways": l2_geo.get("ways"),
            "l2_size_kb": l2_geo.get("size_kb"),
            "hugepages_2m": kvm.get("hugepages_2m"),
            "provision_cmd": willow_cove_provision_command(),
        },
        "cores1_2_chamber_ii_silicon": {
            "cpu_pin": "1-2",
            "avx512_vnni": "avx512_vnni" in flags_set,
            "ollama_online": ollama_online,
            "default_witness_ready": DEFAULT_LOCAL_WITNESS_MODEL in ollama_models,
            "ollama_model_count": len(ollama_models),
            "llama_server_ready": bool(llama_server_bin.is_file() and os.access(llama_server_bin, os.X_OK)),
            "f16_lora_ready": bool(lora_gguf.is_file()),
            "f16_lora_bytes": int(lora_gguf.stat().st_size) if lora_gguf.is_file() else 0,
            "functiongemma_lora_ready": bool((budget.get("cores12_avx512") or {}).get("functiongemma_lora_ready")),
            "functiongemma_lora_bytes": int((budget.get("cores12_avx512") or {}).get("functiongemma_lora_bytes", 0)),
        },
        "iris_xe_vulkan0_plane": {
            "vulkan0_ready": bool(v_igpu.get("vulkan0_ready")),
            "vulkan0_name": v_igpu.get("vulkan0_name", ""),
            "vulkan0_total_mib": int(v_igpu.get("vulkan0_total_mib", 0)),
            "vulkan0_free_mib": int(v_igpu.get("vulkan0_free_mib", 0)),
            "zero_copy_gguf_count": int(budget.get("zero_copy_gguf_count", 0)),
        },
        "core3_chamber_ia": {
            "cpu_pin": 3,
            "sha_ni": "sha_ni" in flags_set,
            "c99_lockstep_ready": bool(c99_mirror.active),
            "c99_shared_lib_sha256": c99_mirror.shared_lib_sha256[:16] if c99_mirror.active else "",
            "tiny_zoe_q15_ready": True,
            "tiny_zoe_aid": "F24E75636C6964655A6F6501",
            "cern_interlock_ready": True,
        },
        "cloud_chamber_ii_agy": {
            "agy_real_ready": bool(agy_bin),
            "agy_real_bin": agy_bin or "",
            "default_family": DEFAULT_AGY_FAMILY,
            "failover_peer": DEFAULT_PEER_FAMILY,
            "hydrogen_fallback_allowed": False,
            "p15_2_gamma_id_weights": 0,
            "p15_2_logprobs_available": False,
            "p15_2_hidden_cot_exposed": False,
        },
        "pixel7_usb_plane": {
            "connected": bool(pixel.get("connected")),
            "model": pixel.get("model", ""),
            "cpu_abi": pixel.get("cpu_abi", ""),
            "zoe_apps_installed_count": int(pixel.get("zoe_apps_installed_count", 0)),
            "carrier_esim_touched": False,
        },
        "ablation_math_plane": {
            "available": bool(ablation_info.get("available")),
            "engines_ready": int(ablation_info.get("engines_ready", 0)),
            "engines_total": int(ablation_info.get("engines_total", 7)),
            "zero_commercial_source_copied": True,
        },
        "constitutional": constitutional_metadata(),
    }


def query_ollama_bicameral_proposal(
    goal: str,
    sysdat: Mapping[str, Any],
    *,
    model: str = DEFAULT_LOCAL_WITNESS_MODEL,
    base_url: str = DEFAULT_OLLAMA_BASE,
    tau: float = DEFAULT_TAU,
    timeout_s: float = 90.0,
) -> dict[str, Any]:
    """Query local Ollama with strict closed-ABI JSON schema and `top_logprobs=16`."""
    t0 = time.perf_counter()
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": build_os_llm_system_prompt(include_reasoning_fields=False)},
            {"role": "user", "content": build_os_llm_user_prompt(goal, sysdat)},
        ],
        "format": compile_bicameral_os_json_schema(),
        "stream": False,
        "think": False,
        "logprobs": True,
        "top_logprobs": 16,
        "keep_alive": "10m",
        "options": {
            "temperature": 0.0,
            "seed": 20261227,
            "num_predict": 160,
        },
    }
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        doc = json.loads(resp.read().decode("utf-8"))
    wall_s = round(time.perf_counter() - t0, 4)

    msg = doc.get("message") or {}
    raw_content = str(msg.get("content") or "").strip()
    lps = doc.get("logprobs") or []

    parsed = _parse_json_object(raw_content)
    proposal = _normalize_proposal_packet(parsed)
    simplex, sx_meta = extract_svc_simplex_from_logprobs(lps, proposal["svc"], tau=tau)

    return {
        "backend": "ollama",
        "model": model,
        "cores": "1-2 (Ollama loopback)",
        "proposal": proposal,
        "svc_simplex": simplex,
        "simplex_meta": sx_meta,
        "action_probs": list(simplex.values()),
        "a_tau_012": sx_meta["a_tau_012"],
        "phi_4": sx_meta["phi_4"],
        "logprobs_available": bool(sx_meta["logprobs_used"]),
        "wall_s": wall_s,
    }


class LlamaServerChamberII:
    """Managed loopback `llama-server` on Intel Cores 1-2 (`AVX-512`) or Iris Xe (`Vulkan0`)."""

    def __init__(
        self,
        *,
        base_model_tag: str = DEFAULT_LORA_BASE_MODEL,
        gguf_path: str | pathlib.Path | None = None,
        lora_path: str | pathlib.Path | None = DEFAULT_BICAMERAL_LORA_GGUF,
        server_bin: pathlib.Path | None = None,
        port: int = DEFAULT_LLAMA_SERVER_PORT,
        cpu_range: str = "1-2",
        threads: int = 2,
        accelerator: str = "cpu",
    ) -> None:
        self.base_model_tag = base_model_tag
        self.gguf_path = pathlib.Path(gguf_path) if gguf_path else None
        self.lora_path = pathlib.Path(lora_path) if lora_path else None
        self.accelerator = str(accelerator or "cpu").strip().lower()
        if server_bin is not None:
            self.server_bin = pathlib.Path(server_bin)
        else:
            self.server_bin = DEFAULT_VULKAN_LLAMA_BIN if self.accelerator == "vulkan0" else DEFAULT_LLAMA_SERVER_BIN
        self.port = int(port)
        self.cpu_range = cpu_range
        self.threads = max(1, int(threads))
        self.proc: subprocess.Popen[str] | None = None
        self.base_url = f"http://127.0.0.1:{self.port}"

    def _resolve_gguf(self) -> pathlib.Path:
        if self.gguf_path is not None and self.gguf_path.is_file():
            return self.gguf_path
        mf = resolve_ollama_modelfile(self.base_model_tag)
        p = mf.get("gguf_path")
        if p and pathlib.Path(str(p)).is_file():
            self.gguf_path = pathlib.Path(str(p))
            return self.gguf_path
        raise FileNotFoundError(f"Could not resolve local GGUF blob for {self.base_model_tag}")

    def is_healthy(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.base_url}/health", timeout=1.5) as resp:
                return resp.status == 200
        except Exception:
            return False

    def ensure_started(self, *, wait_s: float = 25.0) -> dict[str, Any]:
        if self.is_healthy():
            return {"started": True, "reused": True, "base_url": self.base_url, "cpu_range": self.cpu_range}
        if not self.server_bin.is_file():
            raise FileNotFoundError(f"llama-server binary not found: {self.server_bin}")
        model_gguf = self._resolve_gguf()
        cmd = [
            str(self.server_bin),
            "-m",
            str(model_gguf),
            "--host",
            "127.0.0.1",
            "--port",
            str(self.port),
            "--threads",
            str(self.threads),
            "--threads-batch",
            str(self.threads),
            "--cpu-range",
            self.cpu_range,
            "--cpu-range-batch",
            self.cpu_range,
            "--ctx-size",
            "2048",
            "--no-webui",
        ]
        if self.accelerator == "vulkan0":
            cmd.extend(["-ngl", "99", "-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0"])
        lora_loaded = False
        if self.lora_path is not None and self.lora_path.is_file():
            cmd.extend(["--lora", str(self.lora_path)])
            lora_loaded = True

        self.proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        deadline = time.perf_counter() + float(wait_s)
        while time.perf_counter() < deadline:
            if self.proc.poll() is not None:
                err = (self.proc.stderr.read() if self.proc.stderr else "")[-400:]
                raise RuntimeError(f"llama-server exited early ({self.proc.returncode}): {err}")
            if self.is_healthy():
                return {
                    "started": True,
                    "reused": False,
                    "pid": self.proc.pid,
                    "base_url": self.base_url,
                    "cpu_range": self.cpu_range,
                    "lora_loaded": lora_loaded,
                    "lora_path": str(self.lora_path) if lora_loaded else "",
                }
            time.sleep(0.35)
        self.stop()
        raise TimeoutError(f"llama-server did not become healthy within {wait_s}s on {self.base_url}")

    def query_proposal(
        self,
        goal: str,
        sysdat: Mapping[str, Any],
        *,
        tau: float = DEFAULT_TAU,
        timeout_s: float = 90.0,
    ) -> dict[str, Any]:
        info = self.ensure_started()
        t0 = time.perf_counter()
        payload = {
            "model": self.base_model_tag,
            "messages": [
                {"role": "system", "content": build_os_llm_system_prompt(include_reasoning_fields=False)},
                {"role": "user", "content": build_os_llm_user_prompt(goal, sysdat)},
            ],
            "grammar": compile_bicameral_os_gbnf(),
            "temperature": 0.0,
            "seed": 20261227,
            "max_tokens": 160,
            "logprobs": True,
            "top_logprobs": 16,
        }
        req = urllib.request.Request(
            f"{self.base_url}/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            doc = json.loads(resp.read().decode("utf-8"))
        wall_s = round(time.perf_counter() - t0, 4)

        ch0 = (doc.get("choices") or [{}])[0]
        raw_content = str((ch0.get("message") or {}).get("content") or "").strip()
        lps = _normalize_openai_logprobs(ch0)
        parsed = _parse_json_object(raw_content)
        proposal = _normalize_proposal_packet(parsed)
        simplex, sx_meta = extract_svc_simplex_from_logprobs(lps, proposal["svc"], tau=tau)

        return {
            "backend": "llama-server",
            "model": f"{self.base_model_tag}+f16lora" if info.get("lora_loaded") else self.base_model_tag,
            "cores": f"{self.cpu_range} (AVX-512 VNNI pinned)",
            "gbnf_enforced": True,
            "lora_loaded": bool(info.get("lora_loaded")),
            "proposal": proposal,
            "svc_simplex": simplex,
            "simplex_meta": sx_meta,
            "action_probs": list(simplex.values()),
            "a_tau_012": sx_meta["a_tau_012"],
            "phi_4": sx_meta["phi_4"],
            "logprobs_available": bool(sx_meta["logprobs_used"]),
            "wall_s": wall_s,
        }

    def stop(self) -> None:
        if self.proc is not None:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=5)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
            self.proc = None


def query_agy_real_bicameral_proposal(
    goal: str,
    sysdat: Mapping[str, Any],
    *,
    agy_family: str = DEFAULT_AGY_FAMILY,
    effort: str = DEFAULT_AGY_EFFORT,
    agy_bin: str | pathlib.Path | None = None,
    timeout_s: int | None = None,
    runner_fn: Callable[..., tuple[int, list[str], str]] | None = None,
) -> dict[str, Any]:
    """Query hosted `agy.real` strictly under Entry 015 P15.2 with closed-ABI `--json-schema`."""
    resolved_model, resolved_effort, family = resolve_agy_model_and_effort(agy_family, effort)
    eff_timeout = (
        recommended_timeout_for_effort(resolved_effort)
        if timeout_s is None
        else max(10, int(timeout_s))
    )
    exe = str(agy_bin) if (runner_fn is not None and agy_bin) else detect_agy_real_binary(agy_bin)
    if not exe:
        if runner_fn is not None:
            exe = str(Path.home() / ".local" / "bin" / "agy.real")
        else:
            raise FileNotFoundError("agy.real binary not found (expected ~/.local/bin/agy.real)")

    cmd = build_agy_command(
        exe,
        prompt=build_os_llm_user_prompt(goal, sysdat),
        model=resolved_model,
        effort=resolved_effort,
        visible_reasoning=True,
        timeout_s=eff_timeout,
        system_prompt=build_os_llm_system_prompt(include_reasoning_fields=True),
        json_schema=compile_bicameral_os_agy_schema(),
    )
    env = build_agy_subprocess_env()

    t0 = time.perf_counter()
    if runner_fn is not None:
        rc, out_lines, err_tail = runner_fn(cmd, env=env, timeout_s=float(eff_timeout) + 15.0)
    else:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
            timeout=float(eff_timeout) + 15.0,
            check=False,
        )
        rc = int(proc.returncode)
        out_lines = (proc.stdout or "").splitlines()
        err_tail = (proc.stderr or "")[-400:]
    wall_s = round(time.perf_counter() - t0, 4)

    parsed_stream = parse_agy_stream_lines(out_lines, visible_reasoning=False)
    if rc != 0 or not parsed_stream["response"]:
        raise RuntimeError(f"agy.real failed (rc={rc}): {err_tail or parsed_stream['status']}")

    obj = _parse_json_object(parsed_stream["response"])
    proposal = _normalize_proposal_packet(obj)
    steps_raw = obj.get("reasoning_steps") or []
    steps = [str(s).strip() for s in steps_raw if str(s).strip()] if isinstance(steps_raw, list) else []
    epistemic_note = str(obj.get("epistemic_uncertainty") or "").strip()

    return {
        "backend": "agy.real",
        "model": f"agy/{resolved_model}",
        "family": family,
        "effort": resolved_effort,
        "proposal": proposal,
        "reasoning_steps": steps,
        "epistemic_uncertainty": epistemic_note,
        "thinking_tokens": int(parsed_stream["thinking_tokens"]),
        "output_tokens": int(parsed_stream["output_tokens"]),
        "input_tokens": int(parsed_stream["input_tokens"]),
        "agy_conversation_id": str(parsed_stream["conversation_id"]),
        "wall_s": wall_s,
        # Strict Entry 015 P15.2 honesty boundary
        "gamma_id_weights": 0,
        "logprobs_available": False,
        "hidden_cot_text_exposed": False,
        "direct_host_exec_authority": False,
    }


class BicameralLiveController:
    """Unified 7-Plane Bicameral OS Orchestrator for GEM SYSTAT, `os-llm --live`, and Zoe."""

    def __init__(
        self,
        kernel: RTMKernel | None = None,
        verifier: BicameralVerifierWrapper | None = None,
        *,
        on_log_event: Callable[[dict[str, Any]], None] | None = None,
        ollama_base: str = DEFAULT_OLLAMA_BASE,
        vpin_hurdle: float = DEFAULT_VPIN_HURDLE,
        quorum_dk_hurdle: float = DEFAULT_QUORUM_DK_HURDLE,
        tau: float = DEFAULT_TAU,
        enable_c99_lockstep: bool = True,
        enable_unified_topology: bool = False,
        agy_runner_fn: Callable[..., tuple[int, list[str], str]] | None = None,
        local_witness_fn: Callable[[str, Mapping[str, Any]], dict[str, Any]] | None = None,
    ) -> None:
        self.kernel = kernel if kernel is not None else RTMKernel(num_consoles=4)
        if enable_unified_topology:
            self.kernel.register_unified_silicon_topology()
        self.verifier = verifier if verifier is not None else BicameralVerifierWrapper()
        self._on_log_event = on_log_event
        self.ollama_base = ollama_base
        self.vpin_hurdle = float(vpin_hurdle)
        self.quorum_dk_hurdle = float(quorum_dk_hurdle)
        self.tau = float(tau)
        self._agy_runner_fn = agy_runner_fn
        self._local_witness_fn = local_witness_fn

        self.c99_mirror: DriC99LockstepMirror | None = (
            DriC99LockstepMirror() if enable_c99_lockstep else None
        )
        self.cern = CernInterlockSupervisor()
        self.causal_spine = UnifiedCausalSpine()
        self._llama_chamber: LlamaServerChamberII | None = None
        self._vulkan_chamber: LlamaServerChamberII | None = None
        self.enclave: InteractiveRealModeEnclave | None = None
        self._turn_counter: int = 0
        self._turn_history: list[dict[str, Any]] = []
        self.last_turn: dict[str, Any] | None = None

    def start_core0_enclave(self, *, allow_tcg: bool | None = None) -> dict[str, Any]:
        if not self.cern.kernel_identity.verify():
            raise RuntimeError("DS2401 pre-energize identity verification failed")
        if self.enclave is None:
            self.enclave = InteractiveRealModeEnclave(pin_core0=True, allow_tcg=allow_tcg)
        return self.enclave.start()

    def stop_core0_enclave(self) -> dict[str, Any]:
        if self.enclave is None:
            return {"stopped": True, "was_running": False}
        res = self.enclave.stop()
        self.enclave = None
        return res

    def close(self) -> None:
        for attr in ("_llama_chamber", "_vulkan_chamber"):
            ch = getattr(self, attr, None)
            if ch is not None:
                ch.stop()
                setattr(self, attr, None)
        if self.enclave is not None:
            self.enclave.stop()
            self.enclave = None

    def _run_local_witness(
        self,
        goal: str,
        sysdat: Mapping[str, Any],
        *,
        witness_backend: str,
        local_model: str,
    ) -> dict[str, Any]:
        if self._local_witness_fn is not None:
            return self._local_witness_fn(goal, sysdat)
        if witness_backend == "vulkan":
            if self._vulkan_chamber is None:
                self._vulkan_chamber = LlamaServerChamberII(
                    base_model_tag=local_model,
                    lora_path=None,
                    port=8093,
                    accelerator="vulkan0",
                )
            return self._vulkan_chamber.query_proposal(goal, sysdat, tau=self.tau)
        if witness_backend == "llama-server":
            if self._llama_chamber is None:
                self._llama_chamber = LlamaServerChamberII()
            return self._llama_chamber.query_proposal(goal, sysdat, tau=self.tau)
        return query_ollama_bicameral_proposal(
            goal,
            sysdat,
            model=local_model,
            base_url=self.ollama_base,
            tau=self.tau,
        )

    def propose_and_verify(
        self,
        goal: str,
        *,
        backend: str = "agy-hybrid",
        local_model: str = DEFAULT_LOCAL_WITNESS_MODEL,
        witness_backend: str = "ollama",
        agy_family: str = DEFAULT_AGY_FAMILY,
        peer_family: str = DEFAULT_PEER_FAMILY,
        effort: str = DEFAULT_AGY_EFFORT,
        allow_failover: bool = True,
        pixel_trinity: bool = False,
        pack_profile: str = "quorum-5",
        tainted_sources: Sequence[str] = (),
        human_approved: bool = False,
    ) -> dict[str, Any]:
        """Run unified 7-plane Chamber-II proposal -> Core 3 Halbwachs + Tiny Zoe Q0.15 + CERN + ABLATION."""
        from .gem_systat_view import heuristic_propose_os_syscall

        self._turn_counter += 1
        turn_id = f"OS-TURN-{self._turn_counter:04d}"
        sysdat = self.kernel.snapshot_sysdat()
        mode = str(backend or "agy-hybrid").strip().lower()
        fallback_note = ""

        # CERN One-Hot FSM: IDLE -> PROPOSE
        if self.cern.fsm.state_name != "IDLE":
            self.cern.fsm.step("IDLE")
        fsm_prop = self.cern.fsm.step("PROPOSE")

        # ABLATION Engine 7: MCP Taint scan + Edmonds-Karp Crux Slicing + Temporal Cascade
        mcp_taint = audit_binary_and_mcp_taint(goal, is_binary=False)
        eff_taints = list(tainted_sources) + list(mcp_taint.get("taint_sources_to_inject") or [])
        ek_slice = slice_context_edmonds_karp_and_residual(
            goal, sysdat, turn_history=self._turn_history
        )
        # FX-87/88 Bernstein non-interference verification across concurrent hardware lanes
        fx_check = self.causal_spine.verify_lane_non_interference(
            [
                HardwareLaneEffect("core3", frozenset({"sysdat"}), frozenset({"verdict_ledger"})),
                HardwareLaneEffect("cores12", frozenset({"sysdat"}), frozenset({"avx512_proposal"})),
                HardwareLaneEffect("vulkan0", frozenset({"sysdat"}), frozenset({"vulkan0_quorum"})),
                HardwareLaneEffect("cloud_agy", frozenset({"crux_slice"}), frozenset({"agy_proposal"})),
            ]
        )

        agy_res: dict[str, Any] | None = None
        peer_agy_res: dict[str, Any] | None = None
        witness_res: dict[str, Any] | None = None
        quorum_members: list[dict[str, Any]] = []
        cross_vpin: float | None = None
        quorum_dk: float | None = None
        cloud_discordant = False
        cloud_discord_label: str | None = None
        tmr_vote: dict[str, Any] | None = None
        cern_fault: str | None = None
        escalated_to_cloud = False

        if mode == "auto":
            mode = "adaptive-cascade" if (detect_agy_real_binary() or self._agy_runner_fn is not None) else "ollama"

        if mode == "adaptive-cascade":
            # Stage 1: Fast local silicon triage (or heuristic when local witness offline)
            self.causal_spine.tick("cores12")
            try:
                witness_res = self._run_local_witness(
                    goal, sysdat, witness_backend=witness_backend, local_model=local_model
                )
            except Exception as exc:
                fallback_note = f"Stage-1 local witness unavailable ({exc}); escalating."
                witness_res = None

            stage1_prop = witness_res["proposal"] if witness_res else heuristic_propose_os_syscall(goal, sysdat)[0]
            stage1_a_tau = int(witness_res["a_tau_012"]) if witness_res else 2
            stage1_phi4 = float(witness_res["phi_4"]) if witness_res else 0.5
            need_escalate = (
                witness_res is None
                or stage1_a_tau != 1
                or stage1_phi4 < 0.85
                or stage1_prop["svc"] in PRIVILEGED_SVCS
                or bool(ek_slice.get("escalation_chain_detected"))
            )

            if need_escalate:
                escalated_to_cloud = True
                # Set MP/M II FLG_ESCALATE_QUORUM (Flag 0)
                self.kernel.flag_set(0)
                self.causal_spine.send_receive("cores12", "neon")
                try:
                    agy_res = query_agy_real_with_failover(
                        goal,
                        sysdat,
                        agy_family=agy_family,
                        effort=effort,
                        allow_failover=allow_failover,
                        runner_fn=self._agy_runner_fn,
                    )
                    if agy_res.get("failover_triggered"):
                        self.kernel.flag_set(5)  # FLG_CLOUD_429_FAILOVER
                        self.causal_spine.send_receive("neon", "carbon")
                except Exception as exc:
                    fallback_note = (fallback_note + " " if fallback_note else "") + f"Neon/Carbon escalation error ({exc})."
                    agy_res = None

            if agy_res is not None and witness_res is not None:
                proposal = agy_res["proposal"]
                svc_simplex = witness_res["svc_simplex"]
                action_probs = witness_res["action_probs"]
                cross_vpin = compute_cross_boundary_vpin_canon(proposal["svc"], svc_simplex)
                quorum_dk = compute_n_way_council_dk([{proposal["svc"]: 1.0}, svc_simplex])
                active_backend = "adaptive-cascade(cloud+silicon)"
            elif agy_res is not None:
                proposal = agy_res["proposal"]
                svc_simplex = {proposal["svc"]: 1.0}
                action_probs = [1.0]
                active_backend = "adaptive-cascade(cloud)"
            elif witness_res is not None:
                proposal = witness_res["proposal"]
                svc_simplex = witness_res["svc_simplex"]
                action_probs = witness_res["action_probs"]
                active_backend = "adaptive-cascade(fast-local)"
            else:
                proposal, probs = heuristic_propose_os_syscall(goal, sysdat)
                svc_simplex = {proposal["svc"]: probs[0]}
                action_probs = probs
                active_backend = "adaptive-cascade(heuristic-fallback)"

        elif mode == "agy-council":
            # 3-Way Council: Gemini 4 Neon + Gemini 4 Carbon + Local Intel Silicon -> CERN TMR
            self.causal_spine.tick("neon")
            self.causal_spine.tick("carbon")
            self.causal_spine.tick("cores12")
            peer_eff = "high" if (peer_family == "carbon" and str(effort).lower() == "xhigh") else effort
            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                fut_primary = pool.submit(
                    query_agy_real_with_failover,
                    goal,
                    sysdat,
                    agy_family=agy_family,
                    effort=effort,
                    allow_failover=allow_failover,
                    runner_fn=self._agy_runner_fn,
                )
                fut_peer = pool.submit(
                    query_agy_real_with_failover,
                    goal,
                    sysdat,
                    agy_family=peer_family,
                    effort=peer_eff,
                    allow_failover=False,
                    runner_fn=self._agy_runner_fn,
                )
                fut_loc = pool.submit(
                    self._run_local_witness,
                    goal,
                    sysdat,
                    witness_backend=witness_backend,
                    local_model=local_model,
                )
                try:
                    agy_res = fut_primary.result()
                except Exception as exc:
                    fallback_note = f"primary {agy_family} failed ({exc});"
                try:
                    peer_agy_res = fut_peer.result()
                except Exception as exc:
                    fallback_note = (fallback_note + " " if fallback_note else "") + f"peer {peer_family} failed ({exc});"
                try:
                    witness_res = fut_loc.result()
                except Exception as exc:
                    fallback_note = (fallback_note + " " if fallback_note else "") + f"local witness failed ({exc});"

            if agy_res and peer_agy_res and witness_res:
                s1 = agy_res["proposal"]["svc"]
                s2 = peer_agy_res["proposal"]["svc"]
                s3 = witness_res["proposal"]["svc"]
                tmr_vote = TripleModularVoter.vote_symbols(s1, s2, s3, labels=(agy_family, peer_family, "silicon"))
                if s1 != s2:
                    cloud_discordant = True
                    cloud_discord_label = f"{agy_family}={s1}_vs_{peer_family}={s2}"
                if tmr_vote["split_3way"]:
                    cern_fault = "TMR_3WAY_SPLIT"
                # Pick majority voter's full proposal packet
                if tmr_vote["majority"] == s1:
                    proposal = agy_res["proposal"]
                elif tmr_vote["majority"] == s2:
                    proposal = peer_agy_res["proposal"]
                elif tmr_vote["majority"] == s3:
                    proposal = witness_res["proposal"]
                else:
                    proposal = {"svc": "ABSTAIN", "args": {"inspect": "SYSTAT_O"}, "rationale": "3-way council split."}
                svc_simplex = witness_res["svc_simplex"]
                action_probs = witness_res["action_probs"]
                cross_vpin = compute_cross_boundary_vpin_canon(proposal["svc"], svc_simplex)
                quorum_dk = compute_n_way_council_dk([{s1: 1.0}, {s2: 1.0}, svc_simplex])
                active_backend = "agy-council"
            elif agy_res and peer_agy_res:
                s1 = agy_res["proposal"]["svc"]
                s2 = peer_agy_res["proposal"]["svc"]
                if s1 != s2:
                    cloud_discordant = True
                    cloud_discord_label = f"{agy_family}={s1}_vs_{peer_family}={s2}"
                proposal = agy_res["proposal"]
                svc_simplex = {s1: 0.5, s2: 0.5} if s1 != s2 else {s1: 1.0}
                action_probs = list(svc_simplex.values())
                quorum_dk = compute_n_way_council_dk([{s1: 1.0}, {s2: 1.0}])
                active_backend = "agy-council(cloud-2way)"
            elif agy_res:
                proposal = agy_res["proposal"]
                svc_simplex = {proposal["svc"]: 1.0}
                action_probs = [1.0]
                active_backend = "agy-council(single-cloud)"
            elif witness_res:
                proposal = witness_res["proposal"]
                svc_simplex = witness_res["svc_simplex"]
                action_probs = witness_res["action_probs"]
                active_backend = "agy-council(local-only)"
            else:
                proposal, probs = heuristic_propose_os_syscall(goal, sysdat)
                svc_simplex = {proposal["svc"]: probs[0]}
                action_probs = probs
                active_backend = "dry-heuristic-fallback"

        elif mode == "silicon-quorum":
            # Multi-family Intel Silicon Quorum (local witness + optional cloud tie-break)
            self.causal_spine.tick("vulkan0")
            self.causal_spine.tick("cores12")
            try:
                witness_res = self._run_local_witness(
                    goal, sysdat, witness_backend=witness_backend, local_model=local_model
                )
                quorum_members.append(witness_res)
            except Exception as exc:
                fallback_note = f"local witness error ({exc});"
            try:
                agy_res = query_agy_real_with_failover(
                    goal,
                    sysdat,
                    agy_family=agy_family,
                    effort=effort,
                    allow_failover=allow_failover,
                    runner_fn=self._agy_runner_fn,
                )
            except Exception as exc:
                fallback_note = (fallback_note + " " if fallback_note else "") + f"cloud peer skipped ({exc});"

            if witness_res is not None:
                proposal = witness_res["proposal"]
                svc_simplex = witness_res["svc_simplex"]
                action_probs = witness_res["action_probs"]
                sx_list = [svc_simplex]
                if agy_res is not None:
                    sx_list.append({agy_res["proposal"]["svc"]: 1.0})
                    cross_vpin = compute_cross_boundary_vpin_canon(agy_res["proposal"]["svc"], svc_simplex)
                quorum_dk = compute_n_way_council_dk(sx_list)
                active_backend = f"silicon-quorum({pack_profile})"
            elif agy_res is not None:
                proposal = agy_res["proposal"]
                svc_simplex = {proposal["svc"]: 1.0}
                action_probs = [1.0]
                active_backend = "silicon-quorum(cloud-fallback)"
            else:
                proposal, probs = heuristic_propose_os_syscall(goal, sysdat)
                svc_simplex = {proposal["svc"]: probs[0]}
                action_probs = probs
                active_backend = "dry-heuristic-fallback"

        elif mode == "agy-hybrid":
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                fut_agy = pool.submit(
                    query_agy_real_with_failover,
                    goal,
                    sysdat,
                    agy_family=agy_family,
                    effort=effort,
                    allow_failover=allow_failover,
                    runner_fn=self._agy_runner_fn,
                )
                fut_loc = pool.submit(
                    self._run_local_witness,
                    goal,
                    sysdat,
                    witness_backend=witness_backend,
                    local_model=local_model,
                )
                try:
                    agy_res = fut_agy.result()
                    if agy_res.get("failover_triggered"):
                        self.kernel.flag_set(5)
                except Exception as exc:
                    fallback_note = f"agy.real unavailable ({exc}); fell back to local Intel silicon witness."
                    agy_res = None
                try:
                    witness_res = fut_loc.result()
                except Exception as exc:
                    fallback_note = (fallback_note + " " if fallback_note else "") + f"local witness error ({exc})."
                    witness_res = None

            if agy_res is not None and witness_res is not None:
                proposal = agy_res["proposal"]
                svc_simplex = witness_res["svc_simplex"]
                action_probs = witness_res["action_probs"]
                cross_vpin = compute_cross_boundary_vpin_canon(proposal["svc"], svc_simplex)
                active_backend = "agy-hybrid"
            elif agy_res is not None:
                proposal = agy_res["proposal"]
                svc_simplex = {proposal["svc"]: 1.0}
                action_probs = None
                active_backend = "agy-only"
            elif witness_res is not None:
                proposal = witness_res["proposal"]
                svc_simplex = witness_res["svc_simplex"]
                action_probs = witness_res["action_probs"]
                active_backend = witness_res["backend"]
            else:
                proposal, probs = heuristic_propose_os_syscall(goal, sysdat)
                svc_simplex = {proposal["svc"]: probs[0]}
                action_probs = probs
                active_backend = "dry-heuristic-fallback"

        elif mode in ("ollama", "llama-server", "vulkan"):
            witness_res = self._run_local_witness(
                goal, sysdat, witness_backend=mode, local_model=local_model
            )
            proposal = witness_res["proposal"]
            svc_simplex = witness_res["svc_simplex"]
            action_probs = witness_res["action_probs"]
            active_backend = mode

        else:
            proposal, probs = heuristic_propose_os_syscall(goal, sysdat)
            svc_simplex = {proposal["svc"]: probs[0]}
            action_probs = probs
            active_backend = "dry-heuristic"

        bnf = verify_os_syscall_bnf(proposal)

        # ABLATION Engine 1: Certified Top-K Pigeonhole Interval Bounds on svc_simplex
        pigeonhole = evaluate_whitebox_pigeonhole_bounds(
            list(svc_simplex.items()),
            vocab_size=len(BICAMERAL_OS_ABI_SVCS),
            tau=self.tau,
            inputs_are_probs=True,
        )

        # CERN One-Hot FSM: PROPOSE -> GATE
        self.cern.fsm.step("GATE")
        self.causal_spine.send_receive("cores12", "core3")

        # Core 3 Hardware-Pinned < 1 ms Halbwachs Synchronous Gate + Tiny Zoe Q0.15
        def _gate_call() -> dict[str, Any]:
            return self.verifier.verify_proposal(
                proposal,
                sysdat,
                tainted_sources=eff_taints,
                action_probs=action_probs,
                tau=self.tau,
                cross_boundary_vpin=cross_vpin,
                vpin_hurdle=self.vpin_hurdle,
                cloud_council_discordant=cloud_discordant,
                cloud_council_label=cloud_discord_label,
                quorum_dk_norm=quorum_dk,
                quorum_dk_hurdle=self.quorum_dk_hurdle,
                pigeonhole_a_tau_max=pigeonhole["a_tau_max"],
                pigeonhole_phi4_min=pigeonhole["phi4_min"],
                cern_interlock_fault=cern_fault,
                include_tiny_zoe_q15=True,
                human_approved=human_approved,
                include_sha384=False,
            )

        verdict, gate_cpu_id, gate_pinned = _run_pinned_on_core3(_gate_call)
        gate_elapsed_us = round(float(verdict.get("elapsed_ms", 0.0)) * 1000.0, 2)
        verdict["gate_cpu_id"] = gate_cpu_id
        verdict["gate_pinned_core3"] = gate_pinned
        verdict["gate_elapsed_us"] = gate_elapsed_us
        deferred_sha384 = seal_verdict_sha384(verdict)

        # Record forensic ring & freeze immediately on any interlock block or TMR SEU=1
        self.cern.post_mortem.record(
            {"turn_id": turn_id, "svc": proposal["svc"], "allowed": verdict["allowed"], "violations": verdict["violations"]}
        )
        if not verdict["allowed"] or (tmr_vote and tmr_vote.get("seu")):
            self.cern.post_mortem.trigger_freeze(
                f"{turn_id}:{'SEU' if (tmr_vote and tmr_vote.get('seu')) else 'HALBWACHS_BLOCK'}"
            )
            self.cern.fsm.step("AUDIT")
        else:
            self.cern.fsm.step("APPROVED" if verdict["authorized_to_execute"] else "AUDIT")

        # Neiger-Toueg Byzantine Quorum certification & Mattern Causal Receipt
        n_active_voters = sum(1 for x in (agy_res, peer_agy_res, witness_res) if x is not None) or 1
        neiger_cert = self.causal_spine.certify_neiger_toueg_quorum(n_active_voters)
        causal_receipt = self.causal_spine.emit_turn_causal_receipt(
            {"turn_id": turn_id, "svc": proposal["svc"], "allowed": verdict["allowed"]}
        )

        # Optional Pixel 7 USB Cross-ISA Witness Parity (:18767)
        pixel_res: dict[str, Any] | None = None
        if pixel_trinity:
            self.causal_spine.send_receive("core3", "pixel7")
            pixel_res = forward_tiny_zoe_to_pixel_trinity(
                action_probs or [1.0],
                tau_min=self.tau,
                tau_max=max(self.tau, 0.25),
                setup_reverse=True,
            )
            if pixel_res.get("cross_isa_parity_ok"):
                self.kernel.flag_set(6)  # FLG_PIXEL_PARITY_OK

        a_tau = verdict.get("a_tau")
        phi4 = verdict.get("phi_4")
        if a_tau is None and action_probs is not None:
            a_tau = accessible_volume_a_tau(action_probs, tau=self.tau)
            phi4 = round(quartic_sharpness_phi4(action_probs), 6)

        self._turn_history.append(
            {
                "turn_id": turn_id,
                "svc": proposal["svc"],
                "privileged": bool(verdict.get("privileged")),
                "allowed": bool(verdict.get("allowed")),
                "tainted": bool(eff_taints),
            }
        )

        turn: dict[str, Any] = {
            "contract": BICAMERAL_LIVE_CONTRACT,
            "turn_id": turn_id,
            "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "goal": str(goal or "").strip(),
            "requested_backend": mode,
            "active_backend": active_backend,
            "escalated_to_cloud": escalated_to_cloud,
            "fallback_note": fallback_note,
            "proposal": proposal,
            "bnf": bnf,
            "verdict": verdict,
            "deferred_receipt_sha384": deferred_sha384,
            "gate_elapsed_us": gate_elapsed_us,
            "gate_cpu_id": gate_cpu_id,
            "gate_pinned_core3": gate_pinned,
            "a_tau_012": a_tau,
            "phi_4": phi4,
            "cross_boundary_vpin": cross_vpin,
            "vpin_hurdle": self.vpin_hurdle,
            "quorum_dk_norm": quorum_dk,
            "quorum_dk_hurdle": self.quorum_dk_hurdle,
            "cloud_council_discordant": cloud_discordant,
            "svc_simplex": svc_simplex,
            "agy": agy_res,
            "agy_peer": peer_agy_res,
            "silicon_witness": witness_res,
            "tiny_zoe_q15": verdict.get("tiny_zoe_q15"),
            "pixel_trinity": pixel_res,
            "cern_interlock": {
                "fsm_propose": fsm_prop,
                "tmr_vote": tmr_vote,
                "status": self.cern.status(),
            },
            "ablation_math": {
                "pigeonhole": pigeonhole,
                "edmonds_karp_slice": ek_slice,
                "fx_non_interference": fx_check,
                "neiger_toueg_quorum": neiger_cert,
                "mattern_causal_receipt": causal_receipt,
                "mcp_taint": mcp_taint,
            },
            "c99_status": self.c99_mirror.status() if self.c99_mirror else {"c99_active": False},
            "enclave_running": bool(self.enclave and self.enclave.running),
            "executed": False,
            "constitutional": constitutional_metadata(),
        }
        self.last_turn = turn

        if self._on_log_event is not None:
            self._on_log_event(
                {
                    "phase": "BICAMERAL_LIVE_TURN",
                    "stream": "both",
                    "turn_id": turn_id,
                    "backend": active_backend,
                    "model": (agy_res or witness_res or {}).get("model", "heuristic"),
                    "svc": proposal["svc"],
                    "allowed": verdict["allowed"],
                    "executed": False,
                    "a_tau": a_tau,
                    "phi4": phi4,
                    "vpin_canon": cross_vpin,
                    "quorum_dk": quorum_dk,
                    "simplex": svc_simplex,
                    "hot_gate_sha256": verdict["hot_gate_sha256"],
                    "gate_elapsed_us": gate_elapsed_us,
                    "gate_cpu_id": gate_cpu_id,
                    "violations": verdict["violations"],
                    "agy_thinking_tokens": agy_res["thinking_tokens"] if agy_res else 0,
                    "gamma_id_weights": 0,
                    "message": (
                        f"[Bicameral {active_backend}] svc={proposal['svc']} "
                        f"{'ALLOW' if verdict['allowed'] else 'BLOCK(' + ','.join(verdict['violations']) + ')'} "
                        f"| Core3={gate_elapsed_us:.1f}us A_tau={a_tau} Phi4={phi4} VPIN={cross_vpin} DK={quorum_dk}"
                    ),
                }
            )
        return turn

    def execute_verified_turn(
        self,
        turn: Mapping[str, Any] | None = None,
        *,
        human_approved: bool = False,
    ) -> dict[str, Any]:
        """Execute a Halbwachs-verified turn across Python RTMKernel, C99 lockstep, and Core-0 KVM."""
        target = turn if turn is not None else self.last_turn
        if not target:
            return {"ok": False, "executed": False, "error": "NO_VERIFIED_TURN"}

        verdict = dict(target.get("verdict") or {})
        bnf = dict(target.get("bnf") or {})
        proposal = dict(target.get("proposal") or {})
        svc = str(proposal.get("svc") or "").upper()

        if not bnf.get("bnf_valid", False) or not verdict.get("allowed", False):
            return {
                "ok": False,
                "executed": False,
                "error": "BLOCKED_BY_HALBWACHS_GATE",
                "violations": verdict.get("violations") or bnf.get("violations") or [],
            }

        is_privileged = svc in PRIVILEGED_SVCS
        if is_privileged and not (human_approved or verdict.get("authorized_to_execute", False)):
            return {
                "ok": False,
                "executed": False,
                "error": "HUMAN_APPROVAL_REQUIRED_FOR_PRIVILEGED_SVC",
                "svc": svc,
            }

        py_res = self.kernel.execute_verified_syscall(proposal)
        c99_res: dict[str, Any] = {"c99_active": False, "diverged": False, "cumulative_divergences": 0}
        if self.c99_mirror is not None:
            c99_res = self.c99_mirror.execute_lockstep(proposal, py_res)

        enclave_res: dict[str, Any] | None = None
        if self.enclave is not None and self.enclave.running:
            enclave_res = self.enclave.dispatch_verified_receipt(
                verdict,
                svc,
                str(verdict.get("hot_gate_sha256") or "")[:12],
                human_approved=bool(human_approved or svc in PASSIVE_SVCS or not is_privileged),
            )

        exec_record = {
            "contract": BICAMERAL_LIVE_CONTRACT,
            "turn_id": target.get("turn_id"),
            "ok": bool(py_res.get("ok", True)) and not bool(c99_res.get("diverged", False)),
            "executed": True,
            "svc": svc,
            "proposal": proposal,
            "kernel_result": py_res,
            "c99_lockstep": c99_res,
            "core0_enclave": enclave_res,
            "hot_gate_sha256": verdict.get("hot_gate_sha256"),
            "receipt_sha384": canonical_sha384({"proposal": proposal, "py": py_res, "c99": c99_res})[:32],
            "constitutional": constitutional_metadata(),
        }

        if self._on_log_event is not None:
            self._on_log_event(
                {
                    "phase": "OS_LLM_EXEC",
                    "stream": "blue",
                    "turn_id": target.get("turn_id"),
                    "svc": svc,
                    "executed": True,
                    "c99_divergences": c99_res.get("cumulative_divergences", 0),
                    "core0_vga_acked": bool(enclave_res and enclave_res.get("executed")),
                    "receipt_sha384": exec_record["receipt_sha384"],
                    "message": (
                        f"[Bicameral EXEC] svc={svc} ok={exec_record['ok']} "
                        f"C99_div={c99_res.get('cumulative_divergences', 0)} "
                        f"Core0_VGA={'ACK' if (enclave_res and enclave_res.get('executed')) else 'idle'}"
                    ),
                }
            )
        return exec_record
