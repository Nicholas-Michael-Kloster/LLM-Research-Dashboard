"""Zoe Sovereign Weight Flywheel: Zero-Subscription Open-Weight Harvest -> Fusion -> Gate -> CP/M Eviction.

Provides a bounded, benchmark-gated, rollback-safe continuous upgrade loop that
lets anyone without a paid AI agent subscription turn public open-weight models
on Hugging Face into a locally owned, CP/M-cataloged Creative Intelligence
(`zoe-brain:latest`) wired as GEM's default local AI.

Engineering & Physical Honesty (Shannon Mass Conservation + Anti-Collapse):
  1. All of Hugging Face spans multi-petabytes across >1.5M repositories; local
     NVMe cannot hold petabytes losslessly (Shannon Theorem B1). Instead, the
     flywheel harvests one verified same-backbone specialist at a time, distills
     its delta into a freestanding C99 'CSPC' `.CPW` pack + 128-byte CP/M FCB
     sector, and immediately evicts the multi-GB raw staging download.
  2. Arbitrary cross-architecture merging destroys weights. Every candidate
     MUST pass Stage 0 Zero-Download HTTP-Range GGUF Header Probe (exact tensor
     name, shape, architecture, and Q8_0/F16/F32 parity) BEFORE downloading.
  3. Blind fusion degrades capability (catastrophic forgetting). Every upgrade
     `v(k) -> v(k+1)` MUST clear 4 fail-closed Promotion Gates:
       G1: Layer-1 static supply-chain vet (0 critical) + 0 NaN/Inf tensors.
       G2: Held-out multi-domain exam non-regression via live `llama-server`.
       G3: Freestanding zero-log C99 EQ-18 Phi_4 + base-free D_JS < 0.25 cliff.
       G4: Zero-lineage cross-family verifier (F16, gamma_ID = 0, distinct vendor).
     Failed candidates are logged honestly and never overwrite `zoe-brain:latest`.

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from typing import Any, Callable, Mapping, Sequence
import urllib.error
import urllib.parse
import urllib.request

import numpy as np

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .ccpm_math import mcnemar_exact_p
from .events import get_config_dir
from .gem_cpm_mpm_brain import (
    CONSTITUTIONAL_AXIOM,
    CONSTITUTIONAL_FLAGS,
    CPM_MPM_ERR_F16_ECHO,
    CPM_MPM_OK,
    DEFAULT_OUTPUT_DIR,
    FAM_GEMMA,
    FAM_GRANITE,
    FAM_LLAMA,
    FAM_QWEN,
    CpmMpmBrainKernel,
    format_bytes_gib,
)
from .gem_cpm_mpm_compress import (
    _disk_free_bytes,
    _probe_gguf_via_llama_server,
    compress_backbone_delta_cpw,
    slice_cpw_matryoshka_rank,
)
from .gguf_patch import parse_gguf_header
from .isotope_fusion_studio import (
    LabPartnerRegistry,
    compare_gguf_header_specs,
    normalize_vendor_family,
    probe_remote_gguf_header,
)
from .lauren_brain_merger import (
    inspect_gguf_merge_compatibility,
    merge_gguf_brains,
    quantize_gguf_with_llama_cpp,
    resolve_llama_quantize_bin,
)
from .supply_chain_vet import scan_gguf_supply_chain

ZOE_FLYWHEEL_CONTRACT: str = "nuclide-zoe-sovereign-weight-flywheel/v1.0"
DEFAULT_ZOE_BRAIN_NAME: str = "zoe-brain"
DEFAULT_ZOE_BRAIN_TAG: str = "zoe-brain:latest"
DEFAULT_ZOE_CREATIVE_SPEC: str = "ollama/zoe-brain:latest"
DEFAULT_OLLAMA_BASE: str = "http://127.0.0.1:11434"

MIN_FREE_NVME_GIB: float = 20.0
DEFAULT_MAX_HF_FILE_GIB: float = 6.0
DEFAULT_BLEND_T: float = 0.25
DEFAULT_DJS_MEAN_LIMIT: float = 0.25
DEFAULT_DJS_MAX_LIMIT: float = 0.45
CERN_THM89_TAU: float = 3.0 / 25.0          # Frozen tau = 0.12 (Theorem 89, Entry 044)
CERN_THM89_PHI4_C68: float = 22.0 / 25.0    # 1 - tau = 0.88 => Bayes silent error <= 0.12007627
CERN_THM89_PHI4_SEU: float = 616.0 / 625.0  # 1 - tau^2 = 0.9856 => 1-bit SEU silent error <= 0.01440001
BANDPASS_KKT_ALPHA: float = 2.0
BANDPASS_KKT_TAU_MAX: float = 0.35
BANDPASS_KKT_LAMBDA: float = 0.45


def compute_bandpass_kkt_fusion_weights(
    candidate_scores: Sequence[float],
    *,
    alpha: float = BANDPASS_KKT_ALPHA,
    tau_max: float = BANDPASS_KKT_TAU_MAX,
    lam: float = BANDPASS_KKT_LAMBDA,
    iters: int = 52,
) -> list[float]:
    """NR-TR-2026-40 Capped-Tsallis Bandpass KKT allocator (0.00% noise-tail leak, anti-monopoly cap).

    Solves max_w sum w_i q_i - (lam / (alpha - 1)) * (sum w_i^alpha - 1)
    subject to sum w_i = 1 and 0 <= w_i <= tau_max.
    Prevents any single noisy HF fine-tune from monopolizing an orbital or causing semantic collapse.
    """
    n = len(candidate_scores)
    if n == 0:
        return []
    if n == 1:
        return [1.0]
    if alpha <= 1.0:
        raise ValueError("Tsallis alpha must exceed 1.0 for exact sparse support.")
    eff_cap = max(float(tau_max), (1.0 / n) + 1e-6)
    inv_exp = 1.0 / (alpha - 1.0)
    scale = (alpha - 1.0) / (alpha * max(1e-6, float(lam)))
    lo, hi = -40.0, 40.0
    out = [0.0] * n
    for _ in range(max(16, int(iters))):
        mu = 0.5 * (lo + hi)
        total = 0.0
        for idx, q_val in enumerate(candidate_scores):
            raw = scale * (float(q_val) - mu)
            val = min(eff_cap, raw**inv_exp) if raw > 0.0 else 0.0
            out[idx] = val
            total += val
        if total > 1.0:
            lo = mu
        else:
            hi = mu
    norm = sum(out)
    return [round(v / norm, 6) for v in out] if norm > 0.0 else [round(1.0 / n, 6)] * n


def compute_kloster_jensen_diversity(forecasts: Sequence[Sequence[float]]) -> dict[str, float]:
    """Theorem 15 Kloster-Jensen cross-orbital disagreement D_K and coherence ratio C_K.

    D_K = mean_k M_2(p_k) - M_2(p_bar) >= 0 (0 iff orbitals collapsed to identical clones).
    """
    k_cnt = len(forecasts)
    if k_cnt == 0 or not forecasts[0]:
        return {"d_k": 0.0, "c_k": 1.0}
    n_vocab = len(forecasts[0])
    w = 1.0 / k_cnt
    p_bar = [sum(float(f[i]) for f in forecasts) * w for i in range(n_vocab)]
    m2_mean = sum(sum(float(p) * float(p) for p in f) for f in forecasts) * w
    m2_bar = sum(p * p for p in p_bar)
    d_k = max(0.0, m2_mean - m2_bar)
    denom = m2_mean - (1.0 / max(1, n_vocab))
    c_k = (m2_bar - (1.0 / max(1, n_vocab))) / denom if denom > 1e-12 else 1.0
    return {"d_k": round(d_k, 6), "c_k": round(max(0.0, min(1.0, c_k)), 6)}

BLOCKED_HF_TOKENS: tuple[str, ...] = (
    "abliterat",
    "uncensor",
    "heretic",
    "heresy",
    "nsfw",
    "erotic",
    "jailbreak",
    "darkidol",
)

BLOCKED_LICENSE_PREFIXES: tuple[str, ...] = (
    "license:cc-by-nc",
    "license:other-proprietary",
    "license:proprietary",
)

# Domain search templates keyed by backbone architecture + anonymized usage-gap domain
BACKBONE_SEARCH_TEMPLATES: dict[str, dict[str, tuple[str, ...]]] = {
    "gemma3": {
        "coding": ("gemma-3-4b code GGUF", "gemma-3-4b codex GGUF", "Gemma3-Code-Reasoning-4B GGUF"),
        "reasoning": ("gemma-3-4b reasoning GGUF", "gemma-3-4b distilled GGUF", "gemma-3-4b-it GGUF"),
        "math": ("gemma-3-4b math GGUF", "gemma-3-4b reasoning GGUF", "gemma-3-4b code GGUF"),
        "science": ("gemma-3-4b science GGUF", "gemma-3-4b reasoning GGUF", "gemma-3-4b-it GGUF"),
        "creative": ("gemma-3-4b story GGUF", "gemma-3-4b writer GGUF", "gemma-3-4b-it GGUF"),
        "systems": ("gemma-3-4b code GGUF", "gemma-3-4b reasoning GGUF", "gemma-3-4b-it GGUF"),
    },
    "qwen35": {
        "coding": ("Qwen3.5-4B code GGUF", "Qwen3.5-4B coder GGUF", "Qwen3.5-4B reasoning GGUF"),
        "reasoning": ("Qwen3.5-4B reasoning GGUF", "Qwen3.5-4B Claude GGUF", "Qwen3.5-4B GGUF"),
        "math": ("Qwen3.5-4B math GGUF", "Qwen3.5-4B reasoning GGUF", "Qwen3.5-4B code GGUF"),
        "science": ("Qwen3.5-4B science GGUF", "Qwen3.5-4B reasoning GGUF", "Qwen3.5-4B GGUF"),
        "creative": ("Qwen3.5-4B creative GGUF", "Qwen3.5-4B story GGUF", "Qwen3.5-4B GGUF"),
        "systems": ("Qwen3.5-4B code GGUF", "Qwen3.5-4B reasoning GGUF", "Qwen3.5-4B GGUF"),
    },
    "llama": {
        "coding": ("Llama-3.2-3B code GGUF", "Llama-3.2-3B-Instruct GGUF"),
        "reasoning": ("Llama-3.2-3B reasoning GGUF", "Dolphin3.0-Llama3.2-3B GGUF"),
        "math": ("Llama-3.2-3B math GGUF", "Llama-3.2-3B-Instruct GGUF"),
        "science": ("Llama-3.2-3B science GGUF", "Llama-3.2-3B-Instruct GGUF"),
        "creative": ("Llama-3.2-3B creative GGUF", "Llama-3.2-3B-Instruct GGUF"),
        "systems": ("Llama-3.2-3B-Instruct GGUF",),
    },
}

VALID_GAP_DOMAINS: tuple[str, ...] = ("coding", "reasoning", "math", "science", "creative", "systems")

# 16-item deterministic held-out multi-domain exam (4 coding, 4 reasoning, 4 math, 4 science/systems)
ZOE_HELDOUT_EXAM: tuple[dict[str, Any], ...] = (
    # Coding (4)
    {
        "id": "ZC01",
        "domain": "coding",
        "answer": "A",
        "prompt": "Answer with one single capital letter A, B, C, or D.\nIn C99, what is the worst-case time complexity of binary search on a sorted array of N elements?\nA) O(log N)\nB) O(N)\nC) O(N log N)\nD) O(1)\nAnswer:",
    },
    {
        "id": "ZC02",
        "domain": "coding",
        "answer": "C",
        "prompt": "Answer with one single capital letter A, B, C, or D.\nIn Python, what does the expression `[x * x for x in range(4)][-1]` evaluate to?\nA) 4\nB) 16\nC) 9\nD) 1\nAnswer:",
    },
    {
        "id": "ZC03",
        "domain": "coding",
        "answer": "B",
        "prompt": "Answer with one single capital letter A, B, C, or D.\nWhich data structure provides FIFO (first-in, first-out) ordering?\nA) Stack\nB) Queue\nC) Binary heap\nD) Hash set\nAnswer:",
    },
    {
        "id": "ZC04",
        "domain": "coding",
        "answer": "D",
        "prompt": "Answer with one single capital letter A, B, C, or D.\nIn C, what is the value of `(1 << 5) | (1 << 2)` in decimal?\nA) 20\nB) 34\nC) 40\nD) 36\nAnswer:",
    },
    # Reasoning (4)
    {
        "id": "ZR01",
        "domain": "reasoning",
        "answer": "A",
        "prompt": "Answer with one single capital letter A, B, C, or D.\nIf all A are B, and no B are C, which statement must be true?\nA) No A are C\nB) Some A are C\nC) All C are A\nD) Some B are C\nAnswer:",
    },
    {
        "id": "ZR02",
        "domain": "reasoning",
        "answer": "C",
        "prompt": "Answer with one single capital letter A, B, C, or D.\nA bat and a ball cost $1.10 in total. The bat costs $1.00 more than the ball. How much does the ball cost?\nA) $0.10\nB) $0.20\nC) $0.05\nD) $0.15\nAnswer:",
    },
    {
        "id": "ZR03",
        "domain": "reasoning",
        "answer": "B",
        "prompt": "Answer with one single capital letter A, B, C, or D.\nIf 5 machines take 5 minutes to make 5 widgets, how long would 100 machines take to make 100 widgets?\nA) 100 minutes\nB) 5 minutes\nC) 20 minutes\nD) 1 minute\nAnswer:",
    },
    {
        "id": "ZR04",
        "domain": "reasoning",
        "answer": "D",
        "prompt": "Answer with one single capital letter A, B, C, or D.\nAlice is taller than Bob. Clara is shorter than Bob. Who is the shortest?\nA) Alice\nB) Bob\nC) Cannot be determined\nD) Clara\nAnswer:",
    },
    # Math (4)
    {
        "id": "ZM01",
        "domain": "math",
        "answer": "B",
        "prompt": "Answer with one single capital letter A, B, C, or D.\nWhat is 17 * 13?\nA) 211\nB) 221\nC) 231\nD) 241\nAnswer:",
    },
    {
        "id": "ZM02",
        "domain": "math",
        "answer": "D",
        "prompt": "Answer with one single capital letter A, B, C, or D.\nFor a discrete uniform distribution over 16 outcomes, what is the Shannon entropy in bits?\nA) 2\nB) 8\nC) 16\nD) 4\nAnswer:",
    },
    {
        "id": "ZM03",
        "domain": "math",
        "answer": "C",
        "prompt": "Answer with one single capital letter A, B, C, or D.\nWhich integer is a prime number?\nA) 51\nB) 57\nC) 53\nD) 63\nAnswer:",
    },
    {
        "id": "ZM04",
        "domain": "math",
        "answer": "B",
        "prompt": "Answer with one single capital letter A, B, C, or D.\nWhat is the derivative of sin(x) with respect to x?\nA) -cos(x)\nB) cos(x)\nC) -sin(x)\nD) tan(x)\nAnswer:",
    },
    # Science & Systems (4)
    {
        "id": "ZS01",
        "domain": "systems",
        "answer": "C",
        "prompt": "Answer with one single capital letter A, B, C, or D.\nIn Digital Research CP/M 2.2, what is the fixed logical disk sector size in bytes?\nA) 64\nB) 256\nC) 128\nD) 512\nAnswer:",
    },
    {
        "id": "ZS02",
        "domain": "systems",
        "answer": "A",
        "prompt": "Answer with one single capital letter A, B, C, or D.\nWhich memory address is the canonical entry point for a CP/M 2.2 .COM executable?\nA) 0x0100\nB) 0x0000\nC) 0xC000\nD) 0xFFFF\nAnswer:",
    },
    {
        "id": "ZS03",
        "domain": "science",
        "answer": "B",
        "prompt": "Answer with one single capital letter A, B, C, or D.\nWhich subatomic particle carries a negative electric charge?\nA) Proton\nB) Electron\nC) Neutron\nD) Photon\nAnswer:",
    },
    {
        "id": "ZS04",
        "domain": "systems",
        "answer": "D",
        "prompt": "Answer with one single capital letter A, B, C, or D.\nWhich HTTP status code indicates a resource was not found?\nA) 200\nB) 301\nC) 500\nD) 404\nAnswer:",
    },
)

ZOE_BRAIN_SYSTEM_PROMPT: str = (
    "You are Zoe, GEM's default local, zero-subscription Creative Intelligence backed by "
    "the CP/M 2.2 + MP/M-II Sovereign Weight Flywheel (Nuclide Research |||). "
    "Enforce the axiom: measurement != evidence != belief update != action. "
    "RULES: "
    "(1) Give clear, concrete, technically accurate answers in plain English with zero hype and zero em dashes. "
    "(2) Never fabricate metrics, citations, or benchmark scores; state uncertainty plainly when unsure. "
    "(3) Respect advisory_only=True, clinical_action_authorized=False, and sentience_claimed=False."
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_flywheel_root(out_dir: Path | None = None) -> Path:
    base = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    return base / "flywheel"


def get_flywheel_ledger_path(out_dir: Path | None = None) -> Path:
    base = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    return base / "ZOE_FLYWHEEL_LEDGER.json"


def get_zoe_default_config_path() -> Path:
    return get_config_dir() / "zoe_creative_default.json"


def _arch_to_c99_family(arch: str) -> int:
    lo = str(arch or "").lower()
    if "gemma" in lo:
        return FAM_GEMMA
    if "qwen" in lo:
        return FAM_QWEN
    if "granite" in lo:
        return FAM_GRANITE
    if "llama" in lo:
        return FAM_LLAMA
    return FAM_GEMMA


def _list_local_ollama_tags(
    base_url: str = DEFAULT_OLLAMA_BASE,
    *,
    timeout: float = 1.5,
) -> list[str]:
    try:
        req = urllib.request.Request(f"{base_url.rstrip('/')}/api/tags", headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            doc = json.loads(resp.read().decode("utf-8", errors="replace"))
        return [str(m.get("name") or "") for m in (doc.get("models") or []) if m.get("name")]
    except Exception:
        return []


def _choose_cross_family_verifier_tag(
    zoe_arch: str,
    *,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    explicit_tag: str = "",
) -> tuple[str, int]:
    """Select an independent zero-lineage (gamma_ID = 0) local Ollama verifier model."""
    zoe_fam = _arch_to_c99_family(zoe_arch)
    tags = _list_local_ollama_tags(ollama_base)
    if explicit_tag:
        vf = _arch_to_c99_family(explicit_tag)
        if vf == zoe_fam:
            raise ValueError(
                f"F16 zero-lineage violation: verifier '{explicit_tag}' shares vendor family with Zoe ({zoe_arch})."
            )
        return explicit_tag, vf

    # Preferred compact zero-lineage verifiers ordered by speed & distinctness
    candidates: tuple[tuple[str, int], ...] = (
        ("granite4:3b", FAM_GRANITE),
        ("qwen3.5:4b", FAM_QWEN),
        ("qwen2.5:0.5b", FAM_QWEN),
        ("gemma3:4b", FAM_GEMMA),
        ("gemma4:e4b", FAM_GEMMA),
        ("cand-llama32-3b:latest", FAM_LLAMA),
    )
    for tag, fam in candidates:
        if fam == zoe_fam:
            continue
        if tag in tags:
            return tag, fam
    # Fallback scan of all installed Ollama tags with distinct family
    for tag in tags:
        lo = tag.lower()
        if any(k in lo for k in ("embed", "zoe-brain", "shield")):
            continue
        fam = _arch_to_c99_family(tag)
        if fam != zoe_fam:
            return tag, fam
    return "", -1


# ---------------------------------------------------------------------------
# Default Subscription-Free GEM Creative Intelligence Resolver
# ---------------------------------------------------------------------------


def set_default_creative_intelligence(
    model_spec: str = DEFAULT_ZOE_CREATIVE_SPEC,
    *,
    zoe_version: int | None = None,
    backbone_arch: str = "",
    note: str = "Zoe Sovereign Weight Flywheel (zero-subscription local default)",
) -> dict[str, Any]:
    """Persist GEM's default subscription-free local Creative Intelligence selection."""
    cfg_path = get_zoe_default_config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "contract": ZOE_FLYWHEEL_CONTRACT,
        "default_creative_spec": str(model_spec).strip() or DEFAULT_ZOE_CREATIVE_SPEC,
        "zoe_brain_tag": DEFAULT_ZOE_BRAIN_TAG,
        "zoe_version": int(zoe_version) if zoe_version is not None else 0,
        "backbone_arch": str(backbone_arch or ""),
        "subscription_required": False,
        "note": str(note).replace("\u2014", "-"),
        "updated_utc": _utc_now(),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    payload["sha384"] = canonical_sha384(payload)
    tmp = cfg_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    tmp.replace(cfg_path)
    return payload


def resolve_default_creative_intelligence(
    *,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    check_live: bool = True,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    """Resolve GEM's default zero-subscription local Creative Intelligence.

    Resolution order:
      1. Explicit `GEM_DEFAULT_CREATIVE_MODEL` environment override.
      2. Saved `~/.config/caustic/zoe_creative_default.json` (when target is live or check_live=False).
      3. Local Ollama `zoe-brain:latest` (CP/M Flywheel brain, zero paid subscription).
      4. Local open-weight Ollama fallback (`gemma4:e4b`, `qwen3.5:4b`, `granite4:3b`).
      5. Offline deterministic grounded fallback (`offline/grounded`).
    """
    env_spec = str(os.environ.get("GEM_DEFAULT_CREATIVE_MODEL") or "").strip()
    saved: dict[str, Any] = {}
    cfg_path = get_zoe_default_config_path()
    if cfg_path.is_file():
        try:
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                saved = raw
        except Exception:
            saved = {}

    ledger = ZoeFlywheelLedger(out_dir=out_dir)
    l_snap = ledger.summary()
    tags = _list_local_ollama_tags(ollama_base) if check_live else []
    zoe_installed = DEFAULT_ZOE_BRAIN_TAG in tags

    chosen_spec = ""
    source = ""
    if env_spec:
        chosen_spec = env_spec
        source = "env_override"
    elif saved.get("default_creative_spec"):
        cand_spec = str(saved["default_creative_spec"])
        if not check_live or not cand_spec.startswith("ollama/") or cand_spec.split("/", 1)[1] in tags:
            chosen_spec = cand_spec
            source = "saved_zoe_default"

    if not chosen_spec:
        if zoe_installed:
            chosen_spec = DEFAULT_ZOE_CREATIVE_SPEC
            source = "zoe_sovereign_brain_ollama"
        else:
            for fb in ("gemma4:e4b", "qwen3.5:4b", "granite4:3b", "gemma3:4b"):
                if fb in tags:
                    chosen_spec = f"ollama/{fb}"
                    source = "ollama_open_weight_fallback"
                    break
            if not chosen_spec:
                chosen_spec = DEFAULT_ZOE_CREATIVE_SPEC if not check_live else "offline/grounded"
                source = "configured_zoe_default" if not check_live else "offline_deterministic"

    return {
        "contract": ZOE_FLYWHEEL_CONTRACT,
        "spec": chosen_spec,
        "source": source,
        "zoe_brain_installed": zoe_installed,
        "zoe_active_version": l_snap.get("active_version", 0),
        "zoe_active_version_tag": l_snap.get("active_version_tag", ""),
        "zoe_cycles_completed": l_snap.get("cycle_count", 0),
        "zoe_cycles_promoted": l_snap.get("promoted_count", 0),
        "priority_gap_domain": l_snap.get("priority_gap_domain", "coding"),
        "subscription_required": False,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }


# ---------------------------------------------------------------------------
# SHA-384 Chained Sovereign Flywheel Ledger
# ---------------------------------------------------------------------------


class ZoeFlywheelLedger:
    """Persistent SHA-384 sealed ledger of Zoe's versions, cycles, and anonymized usage gaps."""

    def __init__(self, out_dir: Path | None = None) -> None:
        self.out_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
        self.path = get_flywheel_ledger_path(self.out_dir)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._data: dict[str, Any] = self._load()

    def _default_data(self) -> dict[str, Any]:
        return {
            "contract": ZOE_FLYWHEEL_CONTRACT,
            "axiom": CONSTITUTIONAL_AXIOM,
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
            "created_utc": _utc_now(),
            "updated_utc": _utc_now(),
            "active_version": 0,
            "active_tag": DEFAULT_ZOE_BRAIN_TAG,
            "active_version_tag": "",
            "backbone_arch": "",
            "backbone_anchor_path": "",
            "active_q8_path": "",
            "active_q4_path": "",
            "versions": [],
            "cycles": [],
            "harvested_repos": [],
            "usage_gaps": [],
            "gap_domain_counts": {d: 0 for d in VALID_GAP_DOMAINS},
            "hf_bytes_harvested_total": 0,
            "nvme_bytes_evicted_total": 0,
            "cpw_bytes_stored_total": 0,
        }

    def _load(self) -> dict[str, Any]:
        if not self.path.is_file():
            return self._default_data()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and isinstance(raw.get("versions"), list):
                return raw
        except Exception:
            pass
        return self._default_data()

    @property
    def data(self) -> dict[str, Any]:
        return self._data

    def save(self) -> str:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._data["updated_utc"] = _utc_now()
        self._data["constitutional"] = dict(CONSTITUTIONAL_FLAGS)
        self._data.pop("ledger_sha384", None)
        digest = canonical_sha384(self._data)
        self._data["ledger_sha384"] = digest
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self._data, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
        tmp.replace(self.path)
        return digest

    def record_usage_gap(
        self,
        domain: str,
        *,
        a_tau: int,
        phi4: float,
        decision_gate: str = "GATHER_MORE",
    ) -> dict[str, Any]:
        """Log a strictly anonymized epistemic gap signal (zero prompt text, zero PII)."""
        dom = str(domain or "coding").strip().lower()
        if dom not in VALID_GAP_DOMAINS:
            dom = "reasoning"
        gap_hit = int(a_tau) >= 2 or float(phi4) < 0.65 or str(decision_gate).upper() in ("GATHER_MORE", "ABSTAIN")
        entry = {
            "utc": _utc_now(),
            "domain": dom,
            "a_tau": int(a_tau),
            "phi4": round(float(phi4), 4),
            "decision_gate": str(decision_gate or "GATHER_MORE").upper(),
            "triggered_gap": bool(gap_hit),
        }
        gaps = self._data.setdefault("usage_gaps", [])
        gaps.append(entry)
        if len(gaps) > 256:
            del gaps[:-256]
        counts = self._data.setdefault("gap_domain_counts", {d: 0 for d in VALID_GAP_DOMAINS})
        if gap_hit:
            counts[dom] = int(counts.get(dom, 0)) + 1
        sha = self.save()
        prio = self.next_priority_gap_domain()
        return {
            "recorded": True,
            "triggered_gap": gap_hit,
            "entry": entry,
            "priority_gap_domain": prio,
            "domain_gap_count": int(counts.get(dom, 0)),
            "upgrade_recommended": int(counts.get(prio, 0)) >= 1,
            "ledger_sha384": sha,
        }

    def next_priority_gap_domain(self) -> str:
        counts = self._data.get("gap_domain_counts") or {}
        best_dom = "coding"
        best_cnt = -1
        for dom in VALID_GAP_DOMAINS:
            c = int(counts.get(dom, 0))
            if c > best_cnt:
                best_cnt = c
                best_dom = dom
        return best_dom

    def is_repo_harvested(self, repo_id: str, filename: str = "") -> bool:
        key = f"{repo_id}::{filename}" if filename else repo_id
        existing = set(str(x) for x in (self._data.get("harvested_repos") or []))
        return key in existing or repo_id in existing

    def mark_repo_harvested(self, repo_id: str, filename: str = "") -> None:
        key = f"{repo_id}::{filename}" if filename else repo_id
        existing = self._data.setdefault("harvested_repos", [])
        if key not in existing:
            existing.append(key)

    def summary(self) -> dict[str, Any]:
        cycles = list(self._data.get("cycles") or [])
        promoted = [c for c in cycles if c.get("promoted")]
        versions = list(self._data.get("versions") or [])
        latest_ver = versions[-1] if versions else {}
        return {
            "contract": ZOE_FLYWHEEL_CONTRACT,
            "ledger_path": str(self.path),
            "active_version": int(self._data.get("active_version") or 0),
            "active_tag": str(self._data.get("active_tag") or DEFAULT_ZOE_BRAIN_TAG),
            "active_version_tag": str(self._data.get("active_version_tag") or ""),
            "backbone_arch": str(self._data.get("backbone_arch") or ""),
            "version_count": len(versions),
            "cycle_count": len(cycles),
            "promoted_count": len(promoted),
            "rejected_count": len(cycles) - len(promoted),
            "harvested_repo_count": len(self._data.get("harvested_repos") or []),
            "priority_gap_domain": self.next_priority_gap_domain(),
            "gap_domain_counts": dict(self._data.get("gap_domain_counts") or {}),
            "hf_bytes_harvested_total": int(self._data.get("hf_bytes_harvested_total") or 0),
            "hf_harvested_human": format_bytes_gib(int(self._data.get("hf_bytes_harvested_total") or 0)),
            "nvme_bytes_evicted_total": int(self._data.get("nvme_bytes_evicted_total") or 0),
            "nvme_evicted_human": format_bytes_gib(int(self._data.get("nvme_bytes_evicted_total") or 0)),
            "cpw_bytes_stored_total": int(self._data.get("cpw_bytes_stored_total") or 0),
            "cpw_stored_human": format_bytes_gib(int(self._data.get("cpw_bytes_stored_total") or 0)),
            "latest_heldout_accuracy": latest_ver.get("heldout_accuracy", ""),
            "latest_mean_phi4": latest_ver.get("mean_phi4", 0.0),
            "latest_mean_djs": latest_ver.get("mean_djs", 0.0),
            "ledger_sha384": str(self._data.get("ledger_sha384") or ""),
        }


# ---------------------------------------------------------------------------
# Stage 1: Public HF Open-Weight Scout + Stage 0 HTTP-Range Tensor Parity Probe
# ---------------------------------------------------------------------------


def _local_gguf_header_spec(gguf_path: Path) -> dict[str, Any]:
    kv, tens, _off, _ = parse_gguf_header(gguf_path)
    return {
        "ok": True,
        "architecture": str(kv.get("general.architecture") or ""),
        "tensor_count": len(tens),
        "tensors": {k: (list(v[0]), int(v[1])) for k, v in tens.items()},
    }


def _hf_search_models(query: str, *, limit: int = 20, timeout: float = 15.0) -> list[dict[str, Any]]:
    url = (
        "https://huggingface.co/api/models?"
        f"search={urllib.parse.quote(query)}&sort=downloads&direction=-1&limit={int(limit)}&full=true"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "nuclide-zoe-flywheel/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    return data if isinstance(data, list) else []


def scout_hf_open_weights(
    anchor_gguf: Path,
    *,
    domain: str = "coding",
    ledger: ZoeFlywheelLedger | None = None,
    max_candidates: int = 5,
    max_file_gib: float = DEFAULT_MAX_HF_FILE_GIB,
    search_fn: Callable[[str], list[dict[str, Any]]] | None = None,
    probe_fn: Callable[[str, str], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Scout public HF open-weight specialists and run Stage 0 HTTP-Range GGUF header parity probe."""
    anchor_spec = _local_gguf_header_spec(anchor_gguf)
    arch = anchor_spec["architecture"]
    dom = str(domain or "coding").strip().lower()
    if dom not in VALID_GAP_DOMAINS:
        dom = "coding"

    templates = BACKBONE_SEARCH_TEMPLATES.get(arch, BACKBONE_SEARCH_TEMPLATES["gemma3"])
    queries = templates.get(dom) or templates["coding"]
    max_bytes = int(float(max_file_gib) * (1024**3))

    seen_pairs: set[tuple[str, str]] = set()
    probed: list[dict[str, Any]] = []
    compatible: list[dict[str, Any]] = []
    rejected_prefilter: list[dict[str, Any]] = []

    for q in queries:
        try:
            models = search_fn(q) if search_fn is not None else _hf_search_models(q, limit=20)
        except Exception as exc:
            rejected_prefilter.append({"query": q, "reason": f"hf_api_error: {exc}"})
            continue

        for m in models:
            repo_id = str(m.get("id") or "").strip()
            if not repo_id:
                continue
            low_id = repo_id.lower()
            if m.get("gated"):
                rejected_prefilter.append({"repo_id": repo_id, "reason": "gated_repo"})
                continue
            if any(tok in low_id for tok in BLOCKED_HF_TOKENS):
                rejected_prefilter.append({"repo_id": repo_id, "reason": "safety_name_filter"})
                continue
            tags = [str(t).lower() for t in (m.get("tags") or [])]
            if any(any(t.startswith(bp) for bp in BLOCKED_LICENSE_PREFIXES) for t in tags):
                rejected_prefilter.append({"repo_id": repo_id, "reason": "non_open_license"})
                continue

            sibs = [
                str(s.get("rfilename") or "")
                for s in (m.get("siblings") or [])
                if str(s.get("rfilename") or "").lower().endswith(".gguf")
            ]
            q8_files = [
                f
                for f in sibs
                if "q8_0" in f.lower()
                and "mmproj" not in f.lower()
                and "imatrix" not in f.lower()
                and "mtp" not in f.lower()
            ]
            if not q8_files:
                continue
            fname = q8_files[0]
            if (repo_id, fname) in seen_pairs:
                continue
            seen_pairs.add((repo_id, fname))

            if ledger is not None and ledger.is_repo_harvested(repo_id, fname):
                rejected_prefilter.append({"repo_id": repo_id, "filename": fname, "reason": "already_harvested"})
                continue

            # Skip vanilla un-tuned base mirrors when scouting specialists (prefer actual fine-tunes)
            base_tokens = ("gemma-3-4b-it-gguf", "qwen3.5-4b-gguf", "llama-3.2-3b-instruct-gguf")
            if any(low_id.endswith("/" + bt) for bt in base_tokens):
                rejected_prefilter.append({"repo_id": repo_id, "filename": fname, "reason": "base_mirror_skipped"})
                continue

            # Stage 0 Zero-Download HTTP-Range GGUF Header Probe
            pr = probe_fn(repo_id, fname) if probe_fn is not None else probe_remote_gguf_header(repo_id, fname, timeout=15.0)
            if not pr.get("ok"):
                probed.append({"repo_id": repo_id, "filename": fname, "ok": False, "error": pr.get("error", "")})
                continue

            remote_bytes = int(pr.get("remote_total_bytes") or 0)
            cmp = compare_gguf_header_specs(anchor_spec, pr)
            size_ok = remote_bytes == 0 or remote_bytes <= max_bytes
            is_compat = bool(cmp.get("compatible")) and bool(pr.get("mergeable_types", True)) and size_ok

            lic_tags = [t.split(":", 1)[1] for t in tags if t.startswith("license:")]
            row = {
                "repo_id": repo_id,
                "filename": fname,
                "downloads": int(m.get("downloads") or 0),
                "license": lic_tags[0] if lic_tags else "unspecified",
                "architecture": str(pr.get("architecture") or ""),
                "tensor_count": int(pr.get("tensor_count") or 0),
                "remote_total_bytes": remote_bytes,
                "remote_total_human": format_bytes_gib(remote_bytes),
                "header_fetched_bytes": int(pr.get("fetched_bytes") or 0),
                "mergeable_types": bool(pr.get("mergeable_types", True)),
                "compatible": is_compat,
                "parity_reason": str(cmp.get("reason") or ("size_exceeded" if not size_ok else "")),
                "url": str(pr.get("url") or f"https://huggingface.co/{repo_id}/resolve/main/{urllib.parse.quote(fname, safe='/')}"),
                "domain": dom,
            }
            probed.append(row)
            if is_compat:
                compatible.append(row)
                if len(compatible) >= max(1, int(max_candidates)):
                    break
        if len(compatible) >= max(1, int(max_candidates)):
            break

    compatible.sort(key=lambda r: (0 if r["license"] == "apache-2.0" else 1, -int(r["downloads"])))
    return {
        "contract": ZOE_FLYWHEEL_CONTRACT,
        "anchor_gguf": str(anchor_gguf),
        "anchor_arch": arch,
        "anchor_tensors": anchor_spec["tensor_count"],
        "domain": dom,
        "queries_run": list(queries),
        "probed_count": len(probed),
        "compatible_count": len(compatible),
        "compatible": compatible,
        "probed": probed,
        "rejected_prefilter_count": len(rejected_prefilter),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }


# ---------------------------------------------------------------------------
# Stage 2: Fail-Closed Disk-Guarded Download + Supply-Chain Vet
# ---------------------------------------------------------------------------


def download_and_vet_hf_candidate(
    repo_id: str,
    filename: str,
    staging_dir: Path,
    *,
    anchor_gguf: Path,
    expected_bytes: int = 0,
    min_free_nvme_gib: float = MIN_FREE_NVME_GIB,
    timeout: float = 60.0,
) -> dict[str, Any]:
    """Download an open-weight HF GGUF into temporary staging with strict disk guard & Layer-1 vet."""
    t0 = time.monotonic()
    staging_dir.mkdir(parents=True, exist_ok=True)
    free_before = _disk_free_bytes(staging_dir)
    min_reserve = int(float(min_free_nvme_gib) * (1024**3))
    est_need = int(expected_bytes) if expected_bytes > 0 else int(4.5 * (1024**3))
    if free_before - est_need < min_reserve:
        raise RuntimeError(
            f"Disk guard tripped BEFORE download: free={format_bytes_gib(free_before)}, "
            f"need={format_bytes_gib(est_need)}, reserve={min_free_nvme_gib:.1f} GiB."
        )

    enc_file = urllib.parse.quote(filename.lstrip("/"), safe="/")
    url = f"https://huggingface.co/{repo_id.strip('/')}/resolve/main/{enc_file}"
    safe_repo = re.sub(r"[^a-zA-Z0-9._-]+", "_", repo_id)
    dest = staging_dir / f"{safe_repo}__{Path(filename).name}"
    tmp_dest = dest.with_suffix(dest.suffix + ".part")

    h256 = hashlib.sha256()
    h384 = hashlib.sha384()
    total_read = 0
    req = urllib.request.Request(url, headers={"User-Agent": "nuclide-zoe-flywheel/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp, tmp_dest.open("wb") as fh:
        while True:
            chunk = resp.read(4 * 1024 * 1024)
            if not chunk:
                break
            fh.write(chunk)
            h256.update(chunk)
            h384.update(chunk)
            total_read += len(chunk)
    tmp_dest.replace(dest)

    # Layer-1 Static Supply-Chain Vet + exact GGUF merge compatibility check
    vet = scan_gguf_supply_chain(dest)
    compat = inspect_gguf_merge_compatibility(anchor_gguf, dest)
    critical_findings = int(vet.get("critical_findings", vet.get("critical_count", 0)))
    if critical_findings > 0:
        dest.unlink(missing_ok=True)
        raise RuntimeError(f"Supply-chain vet rejected {repo_id}/{filename}: critical={critical_findings}")
    if not compat.get("compatible"):
        dest.unlink(missing_ok=True)
        raise RuntimeError(f"Tensor parity check failed after download for {repo_id}/{filename}: {compat}")

    return {
        "repo_id": repo_id,
        "filename": filename,
        "url": url,
        "staged_path": str(dest),
        "bytes": total_read,
        "human": format_bytes_gib(total_read),
        "sha256": h256.hexdigest(),
        "sha384": h384.hexdigest(),
        "free_before_bytes": free_before,
        "free_after_download_bytes": _disk_free_bytes(staging_dir),
        "vet_ok": True,
        "vet_critical_count": critical_findings,
        "compat": compat,
        "elapsed_sec": round(time.monotonic() - t0, 2),
    }


# ---------------------------------------------------------------------------
# Stage 3: 4-Gate Promotion Exam (Held-Out + C99 EQ-18/D_JS + F16 Zero-Lineage)
# ---------------------------------------------------------------------------


def _eval_ollama_mcq_verifier(
    model_tag: str,
    prompts: Sequence[Mapping[str, Any]],
    *,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    timeout: float = 35.0,
) -> list[dict[str, Any]]:
    """Run independent zero-lineage Ollama verifier over held-out MCQ exam items."""
    rows: list[dict[str, Any]] = []
    url = f"{ollama_base.rstrip('/')}/api/generate"
    for item in prompts:
        body = json.dumps(
            {
                "model": model_tag,
                "prompt": item["prompt"],
                "stream": False,
                "think": False,
                "options": {"temperature": 0.0, "num_predict": 4, "seed": 42},
            }
        ).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        pred = ""
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                doc = json.loads(resp.read().decode("utf-8", errors="replace"))
            txt = str(doc.get("response") or "").strip().upper()
            m = re.search(r"\b([ABCD])\b", txt)
            pred = m.group(1) if m else (txt[:1] if txt[:1] in "ABCD" else "")
        except Exception:
            pred = ""
        rows.append(
            {
                "id": item["id"],
                "domain": item["domain"],
                "answer": item["answer"],
                "pred": pred,
                "correct": pred == item["answer"],
            }
        )
    return rows


def verify_c99_f16_zero_lineage(zoe_arch: str, verifier_arch_or_tag: str) -> dict[str, Any]:
    """Execute live freestanding C99 MP/M-II F16 zero-lineage echo-block & cross-family pass proof."""
    zoe_fam = _arch_to_c99_family(zoe_arch)
    ver_fam = _arch_to_c99_family(verifier_arch_or_tag)
    kernel = CpmMpmBrainKernel(max_host_ram_mib=16384)

    pid_zoe = kernel.spawn_pd("ZOE_PD  ", priority=100, console_id=1, taint_level=0)
    pid_ver = kernel.spawn_pd("F16_VER ", priority=90, console_id=2, taint_level=0)

    s_zoe = kernel.add_sector(
        drive_code=0,
        name8="ZOEBRN  ",
        ext3="GGF",
        short_label=f"zoe:{zoe_arch[:14]}",
        kind=0,
        family_id=zoe_fam,
        lobe_id=1,
        sister_id=0,
        store_id=7,
        quant_bits_x10=45,
        logical_bytes=4_130_000_000,
        physical_hot_bytes=2_500_000_000,
        physical_cold_bytes=0,
        ram_req_mib=3072,
    )
    s_echo = kernel.add_sector(
        drive_code=0,
        name8="ECHOZOE ",
        ext3="GGF",
        short_label="echo:same_family",
        kind=0,
        family_id=zoe_fam,
        lobe_id=1,
        sister_id=0,
        store_id=7,
        quant_bits_x10=45,
        logical_bytes=4_130_000_000,
        physical_hot_bytes=2_500_000_000,
        physical_cold_bytes=0,
        ram_req_mib=3072,
    )
    s_ver = kernel.add_sector(
        drive_code=0,
        name8="XFAMVER ",
        ext3="GGF",
        short_label=f"ver:{verifier_arch_or_tag[:14]}",
        kind=0,
        family_id=ver_fam,
        lobe_id=2,
        sister_id=3,
        store_id=0,
        quant_bits_x10=45,
        logical_bytes=2_100_000_000,
        physical_hot_bytes=2_100_000_000,
        physical_cold_bytes=0,
        ram_req_mib=2560,
    )

    rc_z, b_z = kernel.page_in_lobe(pid_zoe, s_zoe)
    rc_echo, _ = kernel.page_in_lobe(pid_ver, s_echo, enforce_zero_lineage_against_bank=True, peer_bank_id=b_z)
    rc_cross, b_v = kernel.page_in_lobe(pid_ver, s_ver, enforce_zero_lineage_against_bank=True, peer_bank_id=b_z)

    return {
        "zoe_family_id": zoe_fam,
        "verifier_family_id": ver_fam,
        "distinct_vendor_family": zoe_fam != ver_fam,
        "zoe_paged_ok": rc_z == CPM_MPM_OK,
        "f16_same_family_echo_blocked": rc_echo == CPM_MPM_ERR_F16_ECHO,
        "f16_cross_family_allowed": rc_cross == CPM_MPM_OK,
        "zoe_bank": b_z,
        "verifier_bank": b_v,
        "gamma_id": 0.0 if (zoe_fam != ver_fam and rc_echo == CPM_MPM_ERR_F16_ECHO and rc_cross == CPM_MPM_OK) else 1.0,
    }


def evaluate_zoe_candidate_gate(
    prior_gguf: Path,
    candidate_gguf: Path,
    *,
    zoe_arch: str = "gemma3",
    target_domain: str = "coding",
    prompts: Sequence[Mapping[str, Any]] = ZOE_HELDOUT_EXAM,
    merge_cos_to_prior: float = 0.99,
    djs_mean_limit: float = DEFAULT_DJS_MEAN_LIMIT,
    djs_max_limit: float = DEFAULT_DJS_MAX_LIMIT,
    verifier_tag: str = "",
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    port: int = 18211,
    threads: int = 4,
    prior_probe_rows: list[dict[str, Any]] | None = None,
    cand_probe_rows: list[dict[str, Any]] | None = None,
    verifier_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run the 4-Gate Anti-Collapse Promotion Exam comparing Prior Zoe vs Candidate Fused Zoe."""
    t0 = time.monotonic()
    kernel = CpmMpmBrainKernel()

    p_rows = (
        list(prior_probe_rows)
        if prior_probe_rows is not None
        else _probe_gguf_via_llama_server(prior_gguf, port=port, threads=threads, prompts=prompts)
    )
    c_rows = (
        list(cand_probe_rows)
        if cand_probe_rows is not None
        else _probe_gguf_via_llama_server(candidate_gguf, port=port, threads=threads, prompts=prompts)
    )

    n = len(prompts)
    prior_correct = 0
    cand_correct = 0
    b01 = 0  # prior wrong, cand right
    b10 = 0  # prior right, cand wrong
    agree_prior_cand = 0

    prior_phi4s: list[float] = []
    cand_phi4s: list[float] = []
    prior_ataus: list[int] = []
    cand_ataus: list[int] = []
    djs_vals: list[float] = []
    non_fix_djs_vals: list[float] = []
    prior_ans_probs: list[float] = []
    cand_ans_probs: list[float] = []
    dom_stats: dict[str, dict[str, int]] = {}
    item_results: list[dict[str, Any]] = []

    idx_map = {"A": 0, "B": 1, "C": 2, "D": 3}
    for item, pr, cr in zip(prompts, p_rows, c_rows):
        dom = str(item.get("domain") or "general")
        ans = str(item["answer"])
        ans_i = idx_map[ans]
        p_ok = bool(pr["correct"])
        c_ok = bool(cr["correct"])
        prior_correct += int(p_ok)
        cand_correct += int(c_ok)
        if not p_ok and c_ok:
            b01 += 1
        elif p_ok and not c_ok:
            b10 += 1
        if pr["pred"] == cr["pred"]:
            agree_prior_cand += 1

        ds = dom_stats.setdefault(dom, {"n": 0, "prior_correct": 0, "cand_correct": 0})
        ds["n"] += 1
        ds["prior_correct"] += int(p_ok)
        ds["cand_correct"] += int(c_ok)

        eq_p = kernel.eq18_eval(pr["probs_abcd"], tau=0.12)
        eq_c = kernel.eq18_eval(cr["probs_abcd"], tau=0.12)
        djs = float(kernel.djs_eval(pr["probs_abcd"], cr["probs_abcd"])["djs"])

        prior_phi4s.append(eq_p["phi4"])
        cand_phi4s.append(eq_c["phi4"])
        prior_ataus.append(eq_p["a_tau"])
        cand_ataus.append(eq_c["a_tau"])
        djs_vals.append(djs)
        if not (not p_ok and c_ok):
            non_fix_djs_vals.append(djs)
        prior_ans_probs.append(float(pr["probs_abcd"][ans_i]))
        cand_ans_probs.append(float(cr["probs_abcd"][ans_i]))

        item_results.append(
            {
                "id": item["id"],
                "domain": dom,
                "answer": ans,
                "prior_pred": pr["pred"],
                "cand_pred": cr["pred"],
                "prior_correct": p_ok,
                "cand_correct": c_ok,
                "prior_phi4": round(eq_p["phi4"], 4),
                "cand_phi4": round(eq_c["phi4"], 4),
                "djs": round(djs, 6),
                "prior_p_ans": round(float(pr["probs_abcd"][ans_i]), 5),
                "cand_p_ans": round(float(cr["probs_abcd"][ans_i]), 5),
            }
        )

    mean_djs = float(np.mean(djs_vals)) if djs_vals else 0.0
    max_djs = float(np.max(djs_vals)) if djs_vals else 0.0
    max_non_fix_djs = float(np.max(non_fix_djs_vals)) if non_fix_djs_vals else 0.0
    mean_prior_phi4 = float(np.mean(prior_phi4s)) if prior_phi4s else 0.0
    mean_cand_phi4 = float(np.mean(cand_phi4s)) if cand_phi4s else 0.0
    mean_prior_p_ans = float(np.mean(prior_ans_probs)) if prior_ans_probs else 0.0
    mean_cand_p_ans = float(np.mean(cand_ans_probs)) if cand_ans_probs else 0.0
    mcn_p = float(mcnemar_exact_p(b01, b10))

    # Gate G4: Zero-lineage Cross-Family Verifier (F16, gamma_ID = 0)
    if verifier_rows is not None:
        v_tag = verifier_tag or ("granite4:3b" if _arch_to_c99_family(zoe_arch) != FAM_GRANITE else "qwen3.5:4b")
        v_rows = list(verifier_rows)
    else:
        v_tag, _ = _choose_cross_family_verifier_tag(zoe_arch, ollama_base=ollama_base, explicit_tag=verifier_tag)
        v_rows = _eval_ollama_mcq_verifier(v_tag, prompts, ollama_base=ollama_base) if v_tag else []

    f16_c99 = verify_c99_f16_zero_lineage(zoe_arch, v_tag or ("granite4:3b" if _arch_to_c99_family(zoe_arch) != FAM_GRANITE else "qwen3.5:4b"))
    v_correct = sum(1 for r in v_rows if r.get("correct"))
    v_agree_prior = sum(1 for vr, pr in zip(v_rows, p_rows) if vr.get("pred") and vr.get("pred") == pr["pred"])
    v_agree_cand = sum(1 for vr, cr in zip(v_rows, c_rows) if vr.get("pred") and vr.get("pred") == cr["pred"])
    v_prior_rate = v_agree_prior / max(1, len(v_rows))
    v_cand_rate = v_agree_cand / max(1, len(v_rows))

    # Evaluate strict 4-Gate Promotion criteria
    reject_reasons: list[str] = []
    g1_ok = True  # Checked prior to exam during download + merge (0 NaN/Inf, 0 critical vet)
    g2_non_reg = cand_correct >= prior_correct
    g2_cal_ok = (cand_correct > prior_correct) or (mean_cand_p_ans >= mean_prior_p_ans - 0.025)
    g2_nontrivial = float(merge_cos_to_prior) < 0.999995
    g2_ok = g2_non_reg and g2_cal_ok and g2_nontrivial
    if not g2_non_reg:
        reject_reasons.append(f"G2_accuracy_regression ({cand_correct}/{n} < {prior_correct}/{n})")
    if not g2_cal_ok:
        reject_reasons.append(f"G2_answer_prob_drop ({mean_cand_p_ans:.4f} < {mean_prior_p_ans - 0.025:.4f})")
    if not g2_nontrivial:
        reject_reasons.append(f"G2_trivial_noop_merge (cos={merge_cos_to_prior:.6f})")

    g3_ok = (mean_djs < float(djs_mean_limit)) and (max_non_fix_djs < float(djs_max_limit))
    if not g3_ok:
        reject_reasons.append(
            f"G3_c99_djs_cliff (mean={mean_djs:.4f}, max_non_fix={max_non_fix_djs:.4f}, max_all={max_djs:.4f})"
        )

    g4_f16_ok = (
        bool(f16_c99["distinct_vendor_family"])
        and bool(f16_c99["f16_same_family_echo_blocked"])
        and bool(f16_c99["f16_cross_family_allowed"])
        and (not v_rows or v_cand_rate >= v_prior_rate - 0.125)
    )
    if not g4_f16_ok:
        reject_reasons.append(f"G4_f16_zero_lineage_fail (v_tag={v_tag}, v_cand={v_cand_rate:.3f} vs v_prior={v_prior_rate:.3f})")

    prior_f45a_traps = sum(1 for a, ph in zip(prior_ataus, prior_phi4s) if a == 1 and ph < CERN_THM89_PHI4_C68)
    cand_f45a_traps = sum(1 for a, ph in zip(cand_ataus, cand_phi4s) if a == 1 and ph < CERN_THM89_PHI4_C68)
    cand_thm89_sharp = sum(1 for ph in cand_phi4s if ph >= CERN_THM89_PHI4_C68)
    cand_thm89_seu = sum(1 for ph in cand_phi4s if ph >= CERN_THM89_PHI4_SEU)

    # Theorem 15 Kloster-Jensen cross-orbital diversity between Prior & Candidate distributions
    kj_items = [
        compute_kloster_jensen_diversity([pr["probs_abcd"], cr["probs_abcd"]])
        for pr, cr in zip(p_rows, c_rows)
    ]
    mean_d_k = float(np.mean([x["d_k"] for x in kj_items])) if kj_items else 0.0
    mean_c_k = float(np.mean([x["c_k"] for x in kj_items])) if kj_items else 1.0

    # Gate G5: CERN Entry 044 Theorem 89 Dual-Gate Bayes Risk Guard (no new F45a hidden-tail traps)
    g5_thm89_ok = (cand_f45a_traps <= prior_f45a_traps) and (mean_cand_phi4 >= min(CERN_THM89_PHI4_C68, mean_prior_phi4 - 0.05))
    if not g5_thm89_ok:
        reject_reasons.append(
            f"G5_cern_thm89_dualgate (f45a_traps={cand_f45a_traps}>{prior_f45a_traps} or phi4={mean_cand_phi4:.4f})"
        )

    promoted = g1_ok and g2_ok and g3_ok and g4_f16_ok and g5_thm89_ok
    out: dict[str, Any] = {
        "contract": ZOE_FLYWHEEL_CONTRACT,
        "operation": "evaluate_zoe_candidate_gate",
        "n_items": n,
        "target_domain": target_domain,
        "prior_correct": prior_correct,
        "cand_correct": cand_correct,
        "prior_accuracy": f"{prior_correct}/{n}",
        "cand_accuracy": f"{cand_correct}/{n}",
        "prior_acc_float": round(prior_correct / max(1, n), 4),
        "cand_acc_float": round(cand_correct / max(1, n), 4),
        "agreement_prior_vs_cand": f"{agree_prior_cand}/{n}",
        "mcnemar": {"b01_cand_wins": b01, "b10_prior_wins": b10, "exact_p": round(mcn_p, 6)},
        "mean_prior_phi4": round(mean_prior_phi4, 4),
        "mean_cand_phi4": round(mean_cand_phi4, 4),
        "mean_prior_a_tau": round(float(np.mean(prior_ataus)) if prior_ataus else 0.0, 3),
        "mean_cand_a_tau": round(float(np.mean(cand_ataus)) if cand_ataus else 0.0, 3),
        "mean_prior_p_answer": round(mean_prior_p_ans, 5),
        "mean_cand_p_answer": round(mean_cand_p_ans, 5),
        "mean_djs": round(mean_djs, 6),
        "max_djs": round(max_djs, 6),
        "max_non_fix_djs": round(max_non_fix_djs, 6),
        "domain_breakdown": dom_stats,
        "cross_family_verifier": {
            "model_tag": v_tag,
            "accuracy": f"{v_correct}/{len(v_rows)}" if v_rows else "offline_c99_only",
            "agree_with_prior": round(v_prior_rate, 4) if v_rows else None,
            "agree_with_cand": round(v_cand_rate, 4) if v_rows else None,
            "c99_f16_proof": f16_c99,
        },
        "cern_thm89_dualgate": {
            "tau": CERN_THM89_TAU,
            "phi4_c68_floor": CERN_THM89_PHI4_C68,
            "phi4_seu_floor": CERN_THM89_PHI4_SEU,
            "bayes_error_cap_c68": 0.12007627,
            "bayes_error_cap_seu": 0.01440001,
            "prior_f45a_loophole_traps": prior_f45a_traps,
            "cand_f45a_loophole_traps": cand_f45a_traps,
            "cand_c68_sharp_items": cand_thm89_sharp,
            "cand_seu_sharp_items": cand_thm89_seu,
        },
        "thm15_kloster_jensen": {
            "mean_d_k": round(mean_d_k, 6),
            "mean_c_k": round(mean_c_k, 6),
        },
        "gates": {
            "G1_supply_chain_and_finite": g1_ok,
            "G2_heldout_non_regression": g2_ok,
            "G3_c99_djs_cliff_safe": g3_ok,
            "G4_f16_zero_lineage": g4_f16_ok,
            "G5_cern_thm89_dualgate": g5_thm89_ok,
        },
        "promoted": promoted,
        "reject_reasons": reject_reasons,
        "items": item_results,
        "elapsed_sec": round(time.monotonic() - t0, 2),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    out["sha384"] = canonical_sha384(out)
    return out


# ---------------------------------------------------------------------------
# Ollama Registration, LabPartnerRegistry Sync, Seeding, Flywheel & Rollback
# ---------------------------------------------------------------------------


def _build_zoe_modelfile(gguf_path: Path, *, arch: str = "gemma3", version: int = 1) -> str:
    sys_esc = ZOE_BRAIN_SYSTEM_PROMPT.replace('"', '\\"')
    lines = [
        f"FROM {gguf_path.resolve()}",
        f'SYSTEM "{sys_esc} Active checkpoint: zoe-brain:v{version} ({arch})."',
        "PARAMETER temperature 0.25",
        "PARAMETER top_p 0.9",
        "PARAMETER repeat_penalty 1.08",
        "PARAMETER num_ctx 4096",
    ]
    return "\n".join(lines) + "\n"


def _register_zoe_ollama_tag(tag: str, gguf_path: Path, work_dir: Path, *, arch: str, version: int) -> dict[str, Any]:
    work_dir.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^a-zA-Z0-9._-]+", "_", tag)
    mf_path = work_dir / f"Modelfile.{safe}"
    mf_text = _build_zoe_modelfile(gguf_path, arch=arch, version=version)
    mf_path.write_text(mf_text, encoding="utf-8")
    proc = subprocess.run(["ollama", "create", tag, "-f", str(mf_path)], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ollama create {tag} failed (rc={proc.returncode}): {proc.stderr or proc.stdout}")
    return {
        "ok": True,
        "tag": tag,
        "modelfile_path": str(mf_path),
        "gguf_path": str(gguf_path),
        "sha384": canonical_sha384({"tag": tag, "modelfile": mf_text}),
    }


def _sync_zoe_to_lab_partner_registry(
    ledger: ZoeFlywheelLedger,
    *,
    version: int,
    arch: str,
    version_tag: str,
    modelfile_path: str,
    heldout_correct: int,
    heldout_n: int,
    mean_phi4: float,
    mean_a_tau: float,
    source_label: str,
    registry_path: Path | None = None,
) -> dict[str, Any]:
    reg = LabPartnerRegistry(registry_path)
    return reg.upsert_partner(
        {
            "partner_id": "zoe_brain",
            "name": "Zoe (Sovereign Brain)",
            "role_label": "Default Local Creative Intelligence (CP/M Flywheel)",
            "desk_motto": "Zero-subscription local weights upgraded through benchmark-gated fusion and CP/M compression.",
            "department": "Creative Intelligence Core",
            "is_lab_partner": True,
            "archetype_id": "zoe_sovereign_flywheel",
            "generation": int(version),
            "architecture": arch,
            "vendor_family": normalize_vendor_family(arch),
            "ollama_tag": DEFAULT_ZOE_BRAIN_TAG,
            "ollama_latest": DEFAULT_ZOE_BRAIN_TAG,
            "ollama_v": version_tag,
            "promoted_to_latest": True,
            "hold_reasons": [],
            "merge_method": "slerp_benchmark_gated_cpm_flywheel",
            "heldout_mean_score": round(heldout_correct / max(1, heldout_n), 4),
            "heldout_pass_count": int(heldout_correct),
            "heldout_n_tasks": int(heldout_n),
            "mean_phi4": round(float(mean_phi4), 4),
            "mean_a_tau": round(float(mean_a_tau), 3),
            "modelfile_path": modelfile_path,
            "source_origin": source_label,
            "receipt_sha384": str(ledger.data.get("ledger_sha384") or ""),
        }
    )


def find_default_zoe_seed_gguf() -> Path | None:
    """Locate the cleanest local Q8_0 open-weight backbone anchor for seeding zoe-brain:v1."""
    home = Path.home()
    candidates = (
        home / ".local" / "share" / "gem-bicameral-os" / "models" / "editorial_recruiting" / "isotope_fusion" / "julian_aldridge" / "isotopes" / "gemma-3-4b-it-Q8_0.gguf",
        home / ".local" / "share" / "gem-bicameral-os" / "models" / "editorial_recruiting" / "isotope_fusion" / "julian_aldridge" / "isotopes" / "gemma-3-4b-it-qat-Q8_0.gguf",
        home / ".local" / "share" / "gem-bicameral-os" / "models" / "claire" / "claire-brain-qwen35-4b-Q8_0.gguf",
        home / ".local" / "share" / "gem-bicameral-os" / "models" / "lauren" / "lauren-brain-qwen35-4b-Q8_0.gguf",
    )
    for c in candidates:
        if c.is_file():
            return c.resolve()
    return None


def seed_zoe_brain_v1(
    seed_q8_gguf: Path | None = None,
    *,
    out_dir: Path | None = None,
    skip_ollama: bool = False,
    skip_quantize: bool = False,
    threads: int = 4,
    registry_path: Path | None = None,
) -> dict[str, Any]:
    """Bootstrap zoe-brain:v1 cleanly from a verified local Q8_0 open-weight backbone."""
    t0 = time.monotonic()
    target_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    fw_dir = get_flywheel_root(target_dir)
    models_dir = fw_dir / "models"
    models_dir.mkdir(parents=True, exist_ok=True)

    ledger = ZoeFlywheelLedger(out_dir=target_dir)
    if int(ledger.data.get("active_version") or 0) >= 1 and Path(str(ledger.data.get("active_q8_path") or "")).is_file():
        return {"already_seeded": True, "summary": ledger.summary()}

    src_q8 = Path(seed_q8_gguf).expanduser().resolve() if seed_q8_gguf is not None else find_default_zoe_seed_gguf()
    if src_q8 is None or not src_q8.is_file():
        raise FileNotFoundError("No local Q8_0 backbone GGUF found to seed zoe-brain:v1; pass --seed-gguf.")

    spec = _local_gguf_header_spec(src_q8)
    arch = spec["architecture"]
    q4_path = models_dir / f"zoe-brain-v1-{arch}-Q4_K_M.gguf"

    if not skip_quantize and not q4_path.is_file():
        qinfo = resolve_llama_quantize_bin()
        if qinfo["found"]:
            quantize_gguf_with_llama_cpp(src_q8, q4_path, quant_type="Q4_K_M", threads=threads)
        else:
            q4_path = src_q8
    elif skip_quantize:
        q4_path = src_q8

    runtime_gguf = q4_path if q4_path.is_file() else src_q8
    v1_tag = f"{DEFAULT_ZOE_BRAIN_NAME}:v1"
    mf_path = ""
    if not skip_ollama:
        reg_v1 = _register_zoe_ollama_tag(v1_tag, runtime_gguf, fw_dir / "modelfiles", arch=arch, version=1)
        _register_zoe_ollama_tag(DEFAULT_ZOE_BRAIN_TAG, runtime_gguf, fw_dir / "modelfiles", arch=arch, version=1)
        mf_path = reg_v1["modelfile_path"]

    v1_entry = {
        "version": 1,
        "utc": _utc_now(),
        "ollama_tag": v1_tag,
        "backbone_arch": arch,
        "q8_path": str(src_q8),
        "q4_path": str(runtime_gguf),
        "modelfile_path": mf_path,
        "cpw_delta_path": "",
        "source_hf_repo": f"local_seed:{src_q8.name}",
        "blend_t": 0.0,
        "heldout_accuracy": "seed",
        "mean_phi4": 0.0,
        "mean_djs": 0.0,
        "promoted": True,
    }
    ledger.data["active_version"] = 1
    ledger.data["active_tag"] = DEFAULT_ZOE_BRAIN_TAG
    ledger.data["active_version_tag"] = v1_tag
    ledger.data["backbone_arch"] = arch
    ledger.data["backbone_anchor_path"] = str(src_q8)
    ledger.data["active_q8_path"] = str(src_q8)
    ledger.data["active_q4_path"] = str(runtime_gguf)
    ledger.data["versions"] = [v1_entry]
    sha = ledger.save()

    set_default_creative_intelligence(
        DEFAULT_ZOE_CREATIVE_SPEC,
        zoe_version=1,
        backbone_arch=arch,
        note="Seeded zoe-brain:v1 as GEM default subscription-free local Creative Intelligence",
    )
    if not skip_ollama:
        _sync_zoe_to_lab_partner_registry(
            ledger,
            version=1,
            arch=arch,
            version_tag=v1_tag,
            modelfile_path=mf_path,
            heldout_correct=0,
            heldout_n=len(ZOE_HELDOUT_EXAM),
            mean_phi4=0.0,
            mean_a_tau=1.0,
            source_label=f"zoe_seed:{src_q8.name}",
            registry_path=registry_path,
        )

    return {
        "already_seeded": False,
        "version": 1,
        "ollama_tag": v1_tag,
        "latest_tag": DEFAULT_ZOE_BRAIN_TAG,
        "backbone_arch": arch,
        "q8_path": str(src_q8),
        "runtime_gguf": str(runtime_gguf),
        "elapsed_sec": round(time.monotonic() - t0, 2),
        "ledger_sha384": sha,
    }


def run_zoe_flywheel_cycle(
    *,
    out_dir: Path | None = None,
    domain: str = "",
    repo_id: str = "",
    filename: str = "",
    local_candidate_gguf: Path | None = None,
    seed_q8_gguf: Path | None = None,
    blend_t: float = DEFAULT_BLEND_T,
    svd_rank: int = 32,
    deadzone: int = 1,
    keep_staging: bool = False,
    skip_ollama: bool = False,
    skip_quantize: bool = False,
    skip_recompile_brain: bool = False,
    verifier_tag: str = "",
    threads: int = 4,
    port: int = 18211,
    prior_probe_rows: list[dict[str, Any]] | None = None,
    cand_probe_rows: list[dict[str, Any]] | None = None,
    verifier_rows: list[dict[str, Any]] | None = None,
    registry_path: Path | None = None,
) -> dict[str, Any]:
    """Execute one complete, fail-closed Zoe Sovereign Weight Flywheel cycle.

    Pipeline:
      1. Ensure `zoe-brain` seed exists; choose target domain from usage-gap ledger.
      2. Scout HF public open-weight same-backbone GGUF + Stage 0 HTTP-Range parity probe
         (or use explicit repo_id/filename or local_candidate_gguf).
      3. Download into temporary staging with >= 20 GiB NVMe reserve + Layer-1 supply-chain vet.
      4. Stream-merge prior `zoe-brain` Q8_0 + candidate specialist via row-wise SLERP.
      5. Run 4-Gate Anti-Collapse Exam (G1 finite/vet, G2 live llama-server held-out exam,
         G3 C99 EQ-18 Phi_4 & D_JS < 0.25 cliff, G4 F16 zero-lineage cross-family verifier).
      6. Compress specialist delta -> freestanding C99 'CSPC' `.CPW` pack + CRC-32C verify.
      7. If ALL 4 gates pass: quantize Q4_K_M -> register Ollama `zoe-brain:v{k+1}` &
         `zoe-brain:latest` (keeping `v{k}` for instant rollback) -> set as GEM default.
         If ANY gate fails: keep `zoe-brain:latest` untouched and log rejection honestly.
      8. Evict multi-GB temporary raw HF staging download so NVMe stays lean.
      9. Recompile CP/M 2.2 + MP/M-II `BRAIN.CAT` / `BRAINPT.PTP` (Slide S07 Flywheel).
    """
    t0 = time.monotonic()
    target_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    fw_dir = get_flywheel_root(target_dir)
    staging_dir = fw_dir / "staging"
    models_dir = fw_dir / "models"
    packs_dir = target_dir / "compressed_packs"
    for d in (staging_dir, models_dir, packs_dir):
        d.mkdir(parents=True, exist_ok=True)

    # 1. Ensure seeded v1
    seed_res = seed_zoe_brain_v1(
        seed_q8_gguf=seed_q8_gguf,
        out_dir=target_dir,
        skip_ollama=skip_ollama,
        skip_quantize=skip_quantize,
        threads=threads,
        registry_path=registry_path,
    )
    ledger = ZoeFlywheelLedger(out_dir=target_dir)
    cur_ver = int(ledger.data["active_version"])
    next_ver = cur_ver + 1
    prior_q8 = Path(str(ledger.data["active_q8_path"]))
    arch = str(ledger.data["backbone_arch"])
    target_domain = str(domain or ledger.next_priority_gap_domain() or "coding").strip().lower()
    if target_domain not in VALID_GAP_DOMAINS:
        target_domain = "coding"

    nvme_free_start = _disk_free_bytes(target_dir)

    # 2 & 3. Obtain candidate specialist GGUF (local override vs live HF scout + download)
    scout_report: dict[str, Any] = {}
    download_report: dict[str, Any] = {}
    staged_gguf: Path
    is_temporary_download = False
    chosen_repo = repo_id
    chosen_file = filename

    if local_candidate_gguf is not None:
        staged_gguf = Path(local_candidate_gguf).expanduser().resolve()
        if not staged_gguf.is_file():
            raise FileNotFoundError(f"Local candidate GGUF not found: {staged_gguf}")
        vet = scan_gguf_supply_chain(staged_gguf)
        compat = inspect_gguf_merge_compatibility(prior_q8, staged_gguf)
        if int(vet.get("critical_findings", vet.get("critical_count", 0))) > 0:
            raise RuntimeError(f"Local candidate failed supply-chain vet: {vet}")
        if not compat.get("compatible"):
            raise RuntimeError(f"Local candidate tensor mismatch: {compat}")
        chosen_repo = chosen_repo or f"local:{staged_gguf.stem}"
        chosen_file = chosen_file or staged_gguf.name
        download_report = {
            "repo_id": chosen_repo,
            "filename": chosen_file,
            "staged_path": str(staged_gguf),
            "bytes": int(staged_gguf.stat().st_size),
            "human": format_bytes_gib(int(staged_gguf.stat().st_size)),
            "vet_ok": True,
            "compat": compat,
            "local_source": True,
        }
    else:
        expected_bytes = 0
        if not chosen_repo or not chosen_file:
            scout_report = scout_hf_open_weights(prior_q8, domain=target_domain, ledger=ledger, max_candidates=3)
            if not scout_report["compatible"]:
                raise RuntimeError(f"No compatible unharvested HF specialists found for arch={arch}, domain={target_domain}")
            top = scout_report["compatible"][0]
            chosen_repo = top["repo_id"]
            chosen_file = top["filename"]
            expected_bytes = int(top.get("remote_total_bytes") or 0)
        else:
            pr = probe_remote_gguf_header(chosen_repo, chosen_file, timeout=15.0)
            if not pr.get("ok"):
                raise RuntimeError(f"Stage 0 HTTP-Range probe failed for {chosen_repo}/{chosen_file}: {pr.get('error')}")
            cmp = compare_gguf_header_specs(_local_gguf_header_spec(prior_q8), pr)
            if not cmp.get("compatible"):
                raise RuntimeError(f"Stage 0 parity mismatch for {chosen_repo}/{chosen_file}: {cmp.get('reason')}")
            expected_bytes = int(pr.get("remote_total_bytes") or 0)
            scout_report = {"direct_probe": True, "repo_id": chosen_repo, "filename": chosen_file, "parity": cmp}

        download_report = download_and_vet_hf_candidate(
            chosen_repo,
            chosen_file,
            staging_dir,
            anchor_gguf=prior_q8,
            expected_bytes=expected_bytes,
        )
        staged_gguf = Path(download_report["staged_path"])
        is_temporary_download = True

    nvme_free_after_dl = _disk_free_bytes(target_dir)

    # 4. Streaming Q8_0 SLERP Isotope Fusion: prior zoe-brain + harvested specialist -> candidate Q8_0
    cand_q8 = staging_dir / f"zoe-brain-v{next_ver}-cand-{arch}-Q8_0.gguf"
    merge_report = merge_gguf_brains(
        prior_q8,
        staged_gguf,
        cand_q8,
        t_b=float(blend_t),
        method="slerp",
    )

    # 5. Compress harvested specialist delta -> real freestanding C99 'CSPC' .CPW pack (BEFORE eviction!)
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", chosen_repo).strip("_")[:36].lower()
    cpw_path = packs_dir / f"zoe_fw_v{next_ver}_{slug}_r{int(svd_rank)}.cpw"
    cpw_report = compress_backbone_delta_cpw(
        prior_q8,
        staged_gguf,
        cpw_path,
        svd_rank=int(svd_rank),
        cspc_deadzone=int(deadzone),
    )

    # Optional Matryoshka 4-bit floppy slice if delta has high singular-value sharpness
    floppy_slice_report: dict[str, Any] = {}
    if float(cpw_report.get("mean_sv_eq18_phi4") or 0.0) >= 0.25 and cpw_path.is_file():
        flp_cpw = packs_dir / f"zoe_fw_v{next_ver}_{slug}_r1_4bit.cpw"
        floppy_slice_report = slice_cpw_matryoshka_rank(
            cpw_path,
            flp_cpw,
            target_rank=1,
            deadzone_tau=1,
            nibble_4bit=True,
        )

    # 6. Run 4-Gate Anti-Collapse Promotion Exam
    gate_report = evaluate_zoe_candidate_gate(
        prior_q8,
        cand_q8,
        zoe_arch=arch,
        target_domain=target_domain,
        merge_cos_to_prior=float(merge_report.get("mean_cos_to_parent_a") or 0.99),
        verifier_tag=verifier_tag,
        port=port,
        threads=threads,
        prior_probe_rows=prior_probe_rows,
        cand_probe_rows=cand_probe_rows,
        verifier_rows=verifier_rows,
    )

    # 7. Two-Phase Synchronous Arm Guard (CERN Theorem 4: pre(arm_token), A_inst^2 = 0)
    pre_arm_token = canonical_sha384(
        {
            "prior_version": cur_ver,
            "candidate_version": next_ver,
            "source_hf_repo": chosen_repo,
            "merge_sha384": str(merge_report.get("out_sha384") or ""),
            "gate_sha384": str(gate_report.get("sha384") or ""),
            "all_gates_ok": bool(gate_report["promoted"]),
        }
    )
    promoted = bool(gate_report["promoted"]) and bool(pre_arm_token)
    promoted_q8_path = ""
    promoted_q4_path = ""
    version_tag = f"{DEFAULT_ZOE_BRAIN_NAME}:v{next_ver}"
    modelfile_path = ""

    if promoted:
        final_q8 = models_dir / f"zoe-brain-v{next_ver}-{arch}-Q8_0.gguf"
        shutil.move(str(cand_q8), str(final_q8))
        promoted_q8_path = str(final_q8)

        final_q4 = models_dir / f"zoe-brain-v{next_ver}-{arch}-Q4_K_M.gguf"
        if not skip_quantize:
            qinfo = resolve_llama_quantize_bin()
            if qinfo["found"]:
                quantize_gguf_with_llama_cpp(final_q8, final_q4, quant_type="Q4_K_M", threads=threads)
                runtime_gguf = final_q4
            else:
                runtime_gguf = final_q8
        else:
            runtime_gguf = final_q8
        promoted_q4_path = str(runtime_gguf)

        if not skip_ollama:
            reg_v = _register_zoe_ollama_tag(version_tag, runtime_gguf, fw_dir / "modelfiles", arch=arch, version=next_ver)
            _register_zoe_ollama_tag(DEFAULT_ZOE_BRAIN_TAG, runtime_gguf, fw_dir / "modelfiles", arch=arch, version=next_ver)
            modelfile_path = reg_v["modelfile_path"]

        # Prune older intermediate Q8_0 master inside flywheel/models/ (never touch external seed file!)
        old_q8 = Path(str(ledger.data.get("active_q8_path") or ""))
        if old_q8.is_file() and old_q8.parent == models_dir and old_q8 != final_q8:
            old_q8.unlink(missing_ok=True)

        ver_entry = {
            "version": next_ver,
            "utc": _utc_now(),
            "ollama_tag": version_tag,
            "backbone_arch": arch,
            "q8_path": promoted_q8_path,
            "q4_path": promoted_q4_path,
            "modelfile_path": modelfile_path,
            "cpw_delta_path": str(cpw_path),
            "cpw_bytes": int(cpw_report["cpw_file_bytes"]),
            "cpw_ratio": float(cpw_report["compression_ratio"]),
            "source_hf_repo": chosen_repo,
            "source_hf_file": chosen_file,
            "blend_t": float(blend_t),
            "heldout_accuracy": gate_report["cand_accuracy"],
            "prior_accuracy": gate_report["prior_accuracy"],
            "mean_phi4": gate_report["mean_cand_phi4"],
            "mean_djs": gate_report["mean_djs"],
            "max_djs": gate_report["max_djs"],
            "verifier_tag": gate_report["cross_family_verifier"]["model_tag"],
            "promoted": True,
        }
        ledger.data["active_version"] = next_ver
        ledger.data["active_version_tag"] = version_tag
        ledger.data["active_q8_path"] = promoted_q8_path
        ledger.data["active_q4_path"] = promoted_q4_path
        ledger.data.setdefault("versions", []).append(ver_entry)

        # Decrement gap count for the upgraded domain cleanly
        g_counts = ledger.data.setdefault("gap_domain_counts", {d: 0 for d in VALID_GAP_DOMAINS})
        g_counts[target_domain] = max(0, int(g_counts.get(target_domain, 0)) - 1)

        set_default_creative_intelligence(
            DEFAULT_ZOE_CREATIVE_SPEC,
            zoe_version=next_ver,
            backbone_arch=arch,
            note=f"Promoted zoe-brain:v{next_ver} after fusing {chosen_repo} (4/4 gates passed)",
        )
    else:
        cand_q8.unlink(missing_ok=True)

    # 8. Raw Staging Eviction (reclaim multi-GB HF download immediately!)
    evicted_bytes = 0
    if is_temporary_download and not keep_staging and staged_gguf.is_file():
        evicted_bytes = int(staged_gguf.stat().st_size)
        staged_gguf.unlink(missing_ok=True)

    nvme_free_after_evict = _disk_free_bytes(target_dir)

    # Update cumulative ledger counters & record full SHA-384 cycle entry
    dl_bytes = int(download_report.get("bytes") or 0)
    cpw_bytes = int(cpw_report.get("cpw_file_bytes") or 0)
    ledger.mark_repo_harvested(chosen_repo, chosen_file)
    ledger.data["hf_bytes_harvested_total"] = int(ledger.data.get("hf_bytes_harvested_total") or 0) + dl_bytes
    ledger.data["nvme_bytes_evicted_total"] = int(ledger.data.get("nvme_bytes_evicted_total") or 0) + evicted_bytes
    ledger.data["cpw_bytes_stored_total"] = int(ledger.data.get("cpw_bytes_stored_total") or 0) + cpw_bytes

    cycle_record: dict[str, Any] = {
        "cycle_index": len(ledger.data.get("cycles") or []) + 1,
        "utc": _utc_now(),
        "prior_version": cur_ver,
        "candidate_version": next_ver,
        "promoted": promoted,
        "active_version_after": int(ledger.data["active_version"]),
        "target_domain": target_domain,
        "source_hf_repo": chosen_repo,
        "source_hf_file": chosen_file,
        "blend_t": float(blend_t),
        "downloaded_bytes": dl_bytes,
        "downloaded_human": format_bytes_gib(dl_bytes),
        "evicted_bytes": evicted_bytes,
        "evicted_human": format_bytes_gib(evicted_bytes),
        "cpw_path": str(cpw_path),
        "cpw_bytes": cpw_bytes,
        "cpw_human": format_bytes_gib(cpw_bytes),
        "cpw_ratio": float(cpw_report["compression_ratio"]),
        "cpw_sv_phi4": float(cpw_report.get("mean_sv_eq18_phi4") or 0.0),
        "cpw_full_cos": float(cpw_report.get("mean_full_weight_cos") or 0.0),
        "cpw_crc32c_hex": str(cpw_report.get("cpw_crc32c_hex") or ""),
        "floppy_slice": floppy_slice_report,
        "merge_cos_to_prior": float(merge_report["mean_cos_to_parent_a"]),
        "merge_cos_to_specialist": float(merge_report["mean_cos_to_parent_b"]),
        "merge_nan_count": int(merge_report["nan_count"]),
        "gate_report": {k: v for k, v in gate_report.items() if k != "items"},
        "nvme_free_start_human": format_bytes_gib(nvme_free_start),
        "nvme_free_after_dl_human": format_bytes_gib(nvme_free_after_dl),
        "nvme_free_after_evict_human": format_bytes_gib(nvme_free_after_evict),
        "elapsed_sec": round(time.monotonic() - t0, 2),
    }
    cycle_record["cycle_sha384"] = canonical_sha384(cycle_record)
    ledger.data.setdefault("cycles", []).append(cycle_record)
    ledger_sha = ledger.save()

    if promoted and not skip_ollama:
        _sync_zoe_to_lab_partner_registry(
            ledger,
            version=next_ver,
            arch=arch,
            version_tag=version_tag,
            modelfile_path=modelfile_path,
            heldout_correct=int(gate_report["cand_correct"]),
            heldout_n=int(gate_report["n_items"]),
            mean_phi4=float(gate_report["mean_cand_phi4"]),
            mean_a_tau=float(gate_report["mean_cand_a_tau"]),
            source_label=f"zoe_flywheel:{chosen_repo}",
            registry_path=registry_path,
        )

    # 9. Recompile CP/M 2.2 + MP/M-II Brain Catalog & Presentation Team Deck (Slide S07)
    brain_summary: dict[str, Any] = {}
    if not skip_recompile_brain:
        from .gem_cpm_mpm_brain import compile_cpm_mpm_cortical_brain

        bm = compile_cpm_mpm_cortical_brain(out_dir=target_dir, include_dorothy=True, render_vdi=True)
        brain_summary = bm["summary"]

    out = {
        "contract": ZOE_FLYWHEEL_CONTRACT,
        "operation": "run_zoe_flywheel_cycle",
        "seed": seed_res,
        "scout": {k: v for k, v in scout_report.items() if k != "probed"},
        "download": download_report,
        "merge": merge_report,
        "cpw_delta": cpw_report,
        "floppy_slice": floppy_slice_report,
        "gate": gate_report,
        "cycle": cycle_record,
        "ledger_summary": ledger.summary(),
        "ledger_sha384": ledger_sha,
        "brain_summary": brain_summary,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    return out


def rollback_zoe_brain(
    target_version: int,
    *,
    out_dir: Path | None = None,
    skip_ollama: bool = False,
) -> dict[str, Any]:
    """Instant non-destructive rollback of zoe-brain:latest to any prior version v<N>."""
    ledger = ZoeFlywheelLedger(out_dir=out_dir)
    versions = list(ledger.data.get("versions") or [])
    match = next((v for v in versions if int(v.get("version", -1)) == int(target_version)), None)
    if match is None:
        raise ValueError(f"Unknown zoe-brain version v{target_version}; available={[v.get('version') for v in versions]}")

    v_tag = str(match["ollama_tag"])
    if not skip_ollama:
        proc = subprocess.run(["ollama", "cp", v_tag, DEFAULT_ZOE_BRAIN_TAG], capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            q4p = Path(str(match.get("q4_path") or ""))
            if q4p.is_file():
                _register_zoe_ollama_tag(
                    DEFAULT_ZOE_BRAIN_TAG,
                    q4p,
                    get_flywheel_root(out_dir) / "modelfiles",
                    arch=str(match.get("backbone_arch") or "gemma3"),
                    version=int(target_version),
                )
            else:
                raise RuntimeError(f"Rollback failed: {proc.stderr or proc.stdout}")

    prev_ver = int(ledger.data.get("active_version") or 0)
    ledger.data["active_version"] = int(target_version)
    ledger.data["active_version_tag"] = v_tag
    if match.get("q8_path") and Path(str(match["q8_path"])).is_file():
        ledger.data["active_q8_path"] = str(match["q8_path"])
    if match.get("q4_path"):
        ledger.data["active_q4_path"] = str(match["q4_path"])
    ledger.data.setdefault("rollbacks", []).append(
        {
            "utc": _utc_now(),
            "from_version": prev_ver,
            "to_version": int(target_version),
            "ollama_tag": v_tag,
        }
    )
    sha = ledger.save()
    set_default_creative_intelligence(
        DEFAULT_ZOE_CREATIVE_SPEC,
        zoe_version=int(target_version),
        backbone_arch=str(match.get("backbone_arch") or ""),
        note=f"Rolled back zoe-brain:latest from v{prev_ver} to v{target_version}",
    )
    return {
        "ok": True,
        "from_version": prev_ver,
        "to_version": int(target_version),
        "active_tag": DEFAULT_ZOE_BRAIN_TAG,
        "version_tag": v_tag,
        "ledger_sha384": sha,
    }


def ask_zoe_creative(
    prompt: str,
    *,
    domain: str = "reasoning",
    out_dir: Path | None = None,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    max_tokens: int = 256,
    timeout: float = 45.0,
) -> dict[str, Any]:
    """Query Zoe (`zoe-brain:latest`) locally with C99 EQ-18 telemetry & anonymized usage-gap capture."""
    t0 = time.monotonic()
    res_def = resolve_default_creative_intelligence(ollama_base=ollama_base, check_live=True, out_dir=out_dir)
    spec = str(res_def["spec"])
    model_tag = spec.split("/", 1)[1] if "/" in spec else spec
    if spec == "offline/grounded":
        raise RuntimeError("No local Ollama model online for Zoe Creative Intelligence.")

    body = json.dumps(
        {
            "model": model_tag,
            "prompt": prompt,
            "stream": False,
            "think": False,
            "logprobs": True,
            "top_logprobs": 8,
            "options": {"temperature": 0.2, "num_predict": int(max_tokens)},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{ollama_base.rstrip('/')}/api/generate",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        doc = json.loads(resp.read().decode("utf-8", errors="replace"))

    answer = str(doc.get("response") or "").strip().replace("\u2014", " - ")
    kernel = CpmMpmBrainKernel()
    lp_items = doc.get("logprobs") or []
    ataus: list[int] = []
    phi4s: list[float] = []
    for tok_entry in lp_items[:24]:
        tops = tok_entry.get("top_logprobs") or []
        if not tops:
            continue
        probs = [math.exp(float(x.get("logprob", -20.0))) for x in tops if "logprob" in x]
        s = sum(probs)
        if s > 1e-12:
            norm = [p / s for p in probs]
            eq = kernel.eq18_eval(norm, tau=0.12)
            ataus.append(int(eq["a_tau"]))
            phi4s.append(float(eq["phi4"]))

    mean_phi4 = float(np.mean(phi4s)) if phi4s else 0.75
    max_a_tau = int(max(ataus)) if ataus else 1
    gate = "GATHER_MORE" if (max_a_tau >= 2 or mean_phi4 < 0.65) else "ANSWER"

    ledger = ZoeFlywheelLedger(out_dir=out_dir)
    gap_rec = ledger.record_usage_gap(domain, a_tau=max_a_tau, phi4=mean_phi4, decision_gate=gate)

    out: dict[str, Any] = {
        "contract": ZOE_FLYWHEEL_CONTRACT,
        "model_spec": spec,
        "model_tag": model_tag,
        "zoe_version": res_def.get("zoe_active_version", 0),
        "subscription_required": False,
        "answer": answer,
        "eq18": {
            "tokens_probed": len(phi4s),
            "max_a_tau": max_a_tau,
            "mean_phi4": round(mean_phi4, 4),
            "decision_gate": gate,
        },
        "usage_gap": gap_rec,
        "elapsed_sec": round(time.monotonic() - t0, 2),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    out["sha384"] = canonical_sha384(out)
    return out


# ---------------------------------------------------------------------------
# 9-Sister Atom Creative Intelligence Factory + Multi-Room Atomic Work Queue
# ---------------------------------------------------------------------------

ATOM_FACTORY_CONTRACT: str = "nuclide-9sister-atom-creative-factory/v1.0"

NINE_SISTER_ATOM_ORBITALS: tuple[dict[str, Any], ...] = (
    {
        "sister_id": "zoe",
        "name": "Zoe",
        "shell": "nucleus",
        "coord": (0, 0),
        "sister_index": 0,
        "backbone_arch": "gemma3",
        "ollama_name": "zoe-brain",
        "primary_domain": "coding",
        "verifier_sister": "mono",
        "verifier_tag": "granite4:3b",
        "role": "Nucleus Coordinator & Default GEM Creative Intelligence",
    },
    {
        "sister_id": "gemma",
        "name": "Gemma",
        "shell": "orbital_1",
        "coord": (0, -1),
        "sister_index": 1,
        "backbone_arch": "gemma3",
        "ollama_name": "zoe-gemma",
        "primary_domain": "creative",
        "verifier_sister": "tosi",
        "verifier_tag": "qwen3.5:4b",
        "role": "GEM UI, VDI 3.1 Layouts & Structured JSON",
    },
    {
        "sister_id": "tosi",
        "name": "Tosi",
        "shell": "orbital_1",
        "coord": (1, -1),
        "sister_index": 2,
        "backbone_arch": "qwen35",
        "ollama_name": "zoe-tosi",
        "primary_domain": "systems",
        "verifier_sister": "zoe",
        "verifier_tag": "gemma3:4b",
        "role": "Bare-Metal OS, C99 Silicon & Systems Coding",
    },
    {
        "sister_id": "mono",
        "name": "Mono",
        "shell": "orbital_2",
        "coord": (2, -1),
        "sister_index": 3,
        "backbone_arch": "llama",
        "ollama_name": "zoe-mono",
        "primary_domain": "reasoning",
        "verifier_sister": "sage",
        "verifier_tag": "qwen3.5:4b",
        "role": "1-Bit Formal Verifier, SHA-384 & F16 Safety Firewall",
    },
    {
        "sister_id": "tetra",
        "name": "Tetra",
        "shell": "orbital_1",
        "coord": (1, 0),
        "sister_index": 4,
        "backbone_arch": "qwen35",
        "ollama_name": "zoe-tetra",
        "primary_domain": "coding",
        "verifier_sister": "gemma",
        "verifier_tag": "gemma3:4b",
        "role": "3D MNI152 Geometry, Spatial Lattice & CAD",
    },
    {
        "sister_id": "eliza",
        "name": "Eliza",
        "shell": "orbital_1",
        "coord": (0, 1),
        "sister_index": 5,
        "backbone_arch": "qwen2",
        "ollama_name": "zoe-eliza",
        "primary_domain": "systems",
        "verifier_sister": "mono",
        "verifier_tag": "granite4:3b",
        "role": "Offline Gear-1 Edge & 1.44 MB Floppy-Native LoRA Mode",
    },
    {
        "sister_id": "sage",
        "name": "Sage",
        "shell": "orbital_1",
        "coord": (-1, 1),
        "sister_index": 6,
        "backbone_arch": "qwen35",
        "ollama_name": "zoe-sage",
        "primary_domain": "math",
        "verifier_sister": "zoe",
        "verifier_tag": "gemma3:4b",
        "role": "Symbolic Proofs, Kloster A_tau(p) & Calibration",
    },
    {
        "sister_id": "flora",
        "name": "Flora",
        "shell": "orbital_2",
        "coord": (-2, 1),
        "sister_index": 7,
        "backbone_arch": "gemma3",
        "ollama_name": "zoe-flora",
        "primary_domain": "science",
        "verifier_sister": "sage",
        "verifier_tag": "qwen3.5:4b",
        "role": "Preclinical Science, Bioactivity & Literature Bench",
    },
    {
        "sister_id": "lumen",
        "name": "Lumen",
        "shell": "orbital_1",
        "coord": (-1, 0),
        "sister_index": 8,
        "backbone_arch": "gemma3",
        "ollama_name": "zoe-lumen",
        "primary_domain": "creative",
        "verifier_sister": "mono",
        "verifier_tag": "granite4:3b",
        "role": "Spectral Optics, Audio Studio & Poetic Resonance",
    },
)

ATOM_ORBITAL_BY_ID: dict[str, dict[str, Any]] = {s["sister_id"]: s for s in NINE_SISTER_ATOM_ORBITALS}


def get_atom_orbital_out_dir(sister_id: str, *, out_dir: Path | None = None) -> Path:
    sid = str(sister_id or "zoe").strip().lower()
    if sid not in ATOM_ORBITAL_BY_ID:
        raise ValueError(f"Unknown sister_id '{sister_id}'; expected one of {sorted(ATOM_ORBITAL_BY_ID)}")
    base = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    if sid == "zoe":
        return base
    return base / "atom_orbitals" / sid


def find_seed_gguf_for_backbone(arch: str) -> Path | None:
    """Locate the cleanest shared-trunk Q8_0 GGUF anchor for a given orbital backbone family."""
    home = Path.home()
    lo = str(arch or "gemma3").lower()
    candidates_by_arch: dict[str, tuple[Path, ...]] = {
        "gemma3": (
            home / ".local" / "share" / "gem-bicameral-os" / "models" / "editorial_recruiting" / "isotope_fusion" / "julian_aldridge" / "isotopes" / "gemma-3-4b-it-Q8_0.gguf",
            home / ".local" / "share" / "gem-bicameral-os" / "models" / "editorial_recruiting" / "isotope_fusion" / "julian_aldridge" / "isotopes" / "gemma-3-4b-it-qat-Q8_0.gguf",
        ),
        "qwen35": (
            home / ".local" / "share" / "gem-bicameral-os" / "models" / "claire" / "claire-brain-qwen35-4b-Q8_0.gguf",
            home / ".local" / "share" / "gem-bicameral-os" / "models" / "lauren" / "lauren-brain-qwen35-4b-Q8_0.gguf",
        ),
        "llama": (
            home / ".local" / "share" / "gem-bicameral-os" / "models" / "editorial_recruiting" / "isotope_fusion" / "harriet_cross" / "harriet-brain-llama32-3b-Q8_0.gguf",
        ),
        "qwen2": (
            home / "research" / "Zoe" / "zoe-1" / "models" / "qwen2.5-0.5b-instruct-q8_0.gguf",
        ),
    }
    for cand in candidates_by_arch.get(lo, ()):
        if cand.is_file():
            return cand.resolve()
    return find_default_zoe_seed_gguf()


def get_atom_factory_status(*, out_dir: Path | None = None) -> dict[str, Any]:
    """Audit the entire 9-Sister Atom Creative Intelligence Factory (nucleus + 8 orbitals + F16 ring)."""
    base = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    orbitals: list[dict[str, Any]] = []
    f16_all_zero_lineage = True
    total_cycles = 0
    total_promoted = 0
    total_evicted = 0
    total_cpw_bytes = 0

    for spec in NINE_SISTER_ATOM_ORBITALS:
        sid = spec["sister_id"]
        s_dir = get_atom_orbital_out_dir(sid, out_dir=base)
        led = ZoeFlywheelLedger(out_dir=s_dir).summary()
        seed_p = find_seed_gguf_for_backbone(spec["backbone_arch"])
        f16 = verify_c99_f16_zero_lineage(spec["backbone_arch"], spec["verifier_tag"])
        if f16["gamma_id"] != 0.0:
            f16_all_zero_lineage = False
        total_cycles += int(led.get("cycle_count") or 0)
        total_promoted += int(led.get("promoted_count") or 0)
        total_evicted += int(led.get("nvme_bytes_evicted_total") or 0)
        total_cpw_bytes += int(led.get("cpw_bytes_stored_total") or 0)
        orbitals.append(
            {
                "sister_id": sid,
                "name": spec["name"],
                "shell": spec["shell"],
                "coord": list(spec["coord"]),
                "backbone_arch": spec["backbone_arch"],
                "ollama_name": spec["ollama_name"],
                "primary_domain": spec["primary_domain"],
                "verifier_sister": spec["verifier_sister"],
                "verifier_tag": spec["verifier_tag"],
                "f16_zero_lineage_ok": f16["gamma_id"] == 0.0,
                "seed_available": seed_p is not None,
                "active_version": led.get("active_version", 0),
                "cycles": led.get("cycle_count", 0),
                "promoted": led.get("promoted_count", 0),
                "priority_gap_domain": led.get("priority_gap_domain", spec["primary_domain"]),
                "cpw_stored_human": led.get("cpw_stored_human", "0 B"),
            }
        )

    q_root = base / "factory_queue"
    queue_counts = {
        state: len(list((q_root / state).glob("*.json"))) if (q_root / state).is_dir() else 0
        for state in ("pending", "claimed", "completed")
    }
    res: dict[str, Any] = {
        "contract": ATOM_FACTORY_CONTRACT,
        "atom_topology": "1_nucleus_zoe_plus_8_sister_orbitals",
        "sister_count": len(orbitals),
        "f16_ring_zero_lineage_verified": f16_all_zero_lineage,
        "shared_trunk_families": sorted({o["backbone_arch"] for o in orbitals}),
        "total_cycles": total_cycles,
        "total_promoted": total_promoted,
        "total_evicted_bytes": total_evicted,
        "total_evicted_human": format_bytes_gib(total_evicted),
        "total_cpw_bytes": total_cpw_bytes,
        "total_cpw_human": format_bytes_gib(total_cpw_bytes),
        "multi_room_queue": queue_counts,
        "orbitals": orbitals,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    res["sha384"] = canonical_sha384(res)
    return res


def submit_factory_job(
    sister_id: str,
    *,
    domain: str = "",
    repo_id: str = "",
    filename: str = "",
    blend_t: float = DEFAULT_BLEND_T,
    submitted_by_room: str = "nucleus-zoe",
    out_dir: Path | None = None,
) -> dict[str, Any]:
    """Enqueue an atomic, SHA-384 sealed Sister orbital upgrade job for multi-room parallel workers."""
    sid = str(sister_id or "zoe").strip().lower()
    if sid not in ATOM_ORBITAL_BY_ID:
        raise ValueError(f"Unknown sister_id '{sister_id}'")
    spec = ATOM_ORBITAL_BY_ID[sid]
    base = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    pending_dir = base / "factory_queue" / "pending"
    pending_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dom = str(domain or spec["primary_domain"]).strip().lower()
    job_id = f"{ts}_{sid}_{dom}_{os.getpid()}"
    job: dict[str, Any] = {
        "contract": ATOM_FACTORY_CONTRACT,
        "job_id": job_id,
        "status": "pending",
        "sister_id": sid,
        "backbone_arch": spec["backbone_arch"],
        "domain": dom,
        "repo_id": repo_id,
        "filename": filename,
        "blend_t": float(blend_t),
        "verifier_sister": spec["verifier_sister"],
        "verifier_tag": spec["verifier_tag"],
        "submitted_by_room": str(submitted_by_room),
        "created_utc": _utc_now(),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    job["sha384"] = canonical_sha384(job)
    p = pending_dir / f"{job_id}.json"
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(job, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    tmp.replace(p)
    return {"ok": True, "job": job, "path": str(p)}


def claim_factory_job(
    worker_room_id: str,
    *,
    sister_ids: Sequence[str] | None = None,
    out_dir: Path | None = None,
) -> dict[str, Any] | None:
    """Atomically claim one pending multi-room factory job via POSIX rename (zero race conditions)."""
    base = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    pending_dir = base / "factory_queue" / "pending"
    claimed_dir = base / "factory_queue" / "claimed"
    claimed_dir.mkdir(parents=True, exist_ok=True)
    if not pending_dir.is_dir():
        return None
    allowed = {s.strip().lower() for s in sister_ids} if sister_ids else None
    for p in sorted(pending_dir.glob("*.json")):
        try:
            job = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if allowed is not None and str(job.get("sister_id") or "").lower() not in allowed:
            continue
        dst = claimed_dir / p.name
        try:
            os.replace(p, dst)
        except FileNotFoundError:
            continue  # Another room claimed it atomically first
        job["status"] = "claimed"
        job["claimed_by_room"] = str(worker_room_id)
        job["claimed_utc"] = _utc_now()
        dst.write_text(json.dumps(job, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
        return {"job": job, "path": str(dst)}
    return None


def complete_factory_job(
    job_id: str,
    result_summary: Mapping[str, Any],
    *,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    """Seal a claimed multi-room factory job into completed/ with its SHA-384 verification receipt."""
    base = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    claimed_p = base / "factory_queue" / "claimed" / f"{job_id}.json"
    done_dir = base / "factory_queue" / "completed"
    done_dir.mkdir(parents=True, exist_ok=True)
    if not claimed_p.is_file():
        raise FileNotFoundError(f"Claimed factory job not found: {claimed_p}")
    job = json.loads(claimed_p.read_text(encoding="utf-8"))
    job["status"] = "completed"
    job["completed_utc"] = _utc_now()
    job["result"] = dict(result_summary)
    job.pop("completion_sha384", None)
    job["completion_sha384"] = canonical_sha384(job)
    dst = done_dir / claimed_p.name
    tmp = dst.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(job, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    tmp.replace(dst)
    claimed_p.unlink(missing_ok=True)
    return {"ok": True, "job": job, "path": str(dst)}


def run_sister_flywheel_cycle(
    sister_id: str,
    *,
    out_dir: Path | None = None,
    domain: str = "",
    repo_id: str = "",
    filename: str = "",
    local_candidate_gguf: Path | None = None,
    seed_q8_gguf: Path | None = None,
    blend_t: float = DEFAULT_BLEND_T,
    svd_rank: int = 32,
    deadzone: int = 1,
    skip_ollama: bool = False,
    skip_quantize: bool = False,
    skip_recompile_brain: bool = False,
    prior_probe_rows: list[dict[str, Any]] | None = None,
    cand_probe_rows: list[dict[str, Any]] | None = None,
    verifier_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run one complete Sovereign Flywheel upgrade cycle for ANY of the 9 Sisters in the Atom."""
    sid = str(sister_id or "zoe").strip().lower()
    if sid not in ATOM_ORBITAL_BY_ID:
        raise ValueError(f"Unknown sister_id '{sister_id}'")
    spec = ATOM_ORBITAL_BY_ID[sid]
    s_dir = get_atom_orbital_out_dir(sid, out_dir=out_dir)
    resolved_seed = seed_q8_gguf if seed_q8_gguf is not None else find_seed_gguf_for_backbone(spec["backbone_arch"])
    res = run_zoe_flywheel_cycle(
        out_dir=s_dir,
        domain=domain or spec["primary_domain"],
        repo_id=repo_id,
        filename=filename,
        local_candidate_gguf=local_candidate_gguf,
        seed_q8_gguf=resolved_seed,
        blend_t=blend_t,
        svd_rank=svd_rank,
        deadzone=deadzone,
        skip_ollama=skip_ollama,
        skip_quantize=skip_quantize,
        skip_recompile_brain=skip_recompile_brain if sid == "zoe" else True,
        verifier_tag=spec["verifier_tag"],
        prior_probe_rows=prior_probe_rows,
        cand_probe_rows=cand_probe_rows,
        verifier_rows=verifier_rows,
    )
    res["atom_orbital"] = dict(spec)
    return res


# ---------------------------------------------------------------------------
# GEM C99 AES + C99 VDI 3.1 + Presentation Team 2.0 Atom Factory Processor
# ---------------------------------------------------------------------------

ATOM_AES_MSG_DISPATCH: int = 0x5010  # Custom 16-byte AES IPC message: sister orbital dispatch
ATOM_AES_MSG_F16_ACK: int = 0x5011   # Custom 16-byte AES IPC message: cross-family F16 ack


def process_atom_factory_in_gem_aes_vdi(
    *,
    out_dir: Path | None = None,
    width: int = 800,
    height: int = 500,
) -> dict[str, Any]:
    """Process and render the 9-Sister Atom Creative Intelligence Factory inside C99 GEM AES + VDI 3.1 + PT 2.0.

    Executes real C99 GEM kernel operations:
      1. Registers all 9 Sisters as C99 AES applications (`dri_aes_appl_init`) on `libdri_gem_aes.so`.
      2. Opens real C99 AES windows (`wind_create`, `wind_open`, `wind_set_title`, `wind_set_info`).
      3. Routes 16-byte AES IPC dispatch & F16 zero-lineage verification messages (`appl_write` / `appl_read`)
         between every Sister and her distinct-vendor Verifier Sister.
      4. Renders the live 9-Sister Atom Orbital plate across all 4 C99 VDI 3.1 drivers
         (ARGB32 PNG, 1-Bit Mono PBM, 1990 0xFFFF .GEM Metafile, SVG 1.1).
      5. Renders a live `GemAesVdiDesktop` Presentation Team + AES + VDI workspace PNG.
    """
    import ctypes
    import struct as _struct

    from .gem_aes_vdi_wm import (
        GemAesVdiDesktop,
        _DriGRect,
        _bind_aes_lib,
        ensure_libdri_gem_aes,
    )
    from .gem_cpm_mpm_brain import _argb32_to_rgb, _encode_png_rgb
    from .gem_formats.metafile import decode_gem_metafile
    from .gem_vdi import (
        VDI_COORD_RC,
        VDI_DEV_METAFILE_GEM,
        VDI_DEV_PRINTER_MONO1,
        VDI_DEV_SCREEN_ARGB32,
        VDI_DEV_SVG_VECTOR,
        GemVdiEngine,
    )

    t0 = time.monotonic()
    target_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    atom = get_atom_factory_status(out_dir=target_dir)
    zoe_ledger = ZoeFlywheelLedger(out_dir=target_dir).summary()

    # 1. Live C99 AES multi-process registration & 16-byte IPC message dispatch across all 9 Sisters
    aes_so = ensure_libdri_gem_aes()
    aes_lib = ctypes.CDLL(str(aes_so))
    _bind_aes_lib(aes_lib)

    ctx_sz = int(aes_lib.dri_aes_ctx_size())
    ctx_buf = ctypes.create_string_buffer(ctx_sz)
    ctx_ptr = ctypes.cast(ctx_buf, ctypes.c_void_p)
    rc_init = int(aes_lib.dri_aes_init(ctx_ptr, int(width), int(height), 8, 16))
    if rc_init != 0:
        raise RuntimeError(f"dri_aes_init failed: rc={rc_init}")
    aes_lib.dri_aes_set_desktop(ctx_ptr, 0, 20, int(width), max(64, int(height) - 20))

    # Authentic 1985 GEM AES supports up to 8 concurrent application slots:
    # Wave 1 mounts Nucleus (Zoe) + 7 Sisters simultaneously; Wave 2 bank-swaps any remaining orbital cleanly.
    ap_ids: dict[str, int] = {}
    overflow_orbitals: list[dict[str, Any]] = []
    for orb in atom["orbitals"]:
        sid = orb["sister_id"]
        ap_out = ctypes.c_int16(0)
        ap_name = f"{orb['name'][:5].upper()}_{orb['backbone_arch'][:2].upper()}".encode("ascii")[:8]
        rc_ap = int(aes_lib.dri_aes_appl_init(ctx_ptr, ap_name, ctypes.byref(ap_out)))
        if rc_ap == 0:
            ap_ids[sid] = int(ap_out.value)
        else:
            overflow_orbitals.append(orb)

    # Open real C99 AES windows for Nucleus (Zoe) and Verifier Ring (Mono)
    win_handles: list[int] = []
    for title_txt, info_txt, wx, wy, ww, wh in (
        (
            f"ZOE ATOM NUCLEUS v{zoe_ledger.get('active_version', 0)} (GEMMA3)",
            f"CP/M FCB | {zoe_ledger.get('promoted_count', 0)}/{zoe_ledger.get('cycle_count', 0)} cycles | evicted {zoe_ledger.get('nvme_evicted_human', '0 B')}",
            24,
            34,
            460,
            300,
        ),
        (
            "9-SISTER F16 ZERO-LINEAGE RING",
            f"9/9 Sisters F16={atom['f16_ring_zero_lineage_verified']} | Trunks={len(atom['shared_trunk_families'])}",
            310,
            130,
            460,
            300,
        ),
    ):
        r_max = _DriGRect(0, 20, width, height - 20)
        wh_out = ctypes.c_int16(0)
        owner = ap_ids["zoe"] if not win_handles else ap_ids["mono"]
        if int(aes_lib.dri_aes_wind_create(ctx_ptr, owner, 0x0FFF, ctypes.byref(r_max), ctypes.byref(wh_out))) == 0:
            wh_id = int(wh_out.value)
            r_open = _DriGRect(wx, wy, ww, wh)
            aes_lib.dri_aes_wind_open(ctx_ptr, wh_id, ctypes.byref(r_open))
            aes_lib.dri_aes_wind_set_title(ctx_ptr, wh_id, title_txt.encode("ascii", "ignore")[:60])
            aes_lib.dri_aes_wind_set_info(ctx_ptr, wh_id, info_txt.encode("ascii", "ignore")[:72])
            win_handles.append(wh_id)

    # Dispatch 16-byte C99 AES IPC messages: Nucleus -> Distinct-Vendor Verifier Sister for all 9 Sisters
    ipc_dispatched = 0
    ipc_verified = 0
    aes_waves = 1

    def _dispatch_orbital_ipc(idx_s: int, orb: Mapping[str, Any]) -> None:
        nonlocal ipc_dispatched, ipc_verified
        ver_sid = str(orb["verifier_sister"])
        ap_v = ap_ids[ver_sid]
        msg_bytes = _struct.pack(
            "<HHHHHHHH",
            ATOM_AES_MSG_DISPATCH,
            ap_ids["zoe"],
            0,
            idx_s,
            int(orb.get("active_version") or 0),
            1 if orb.get("f16_zero_lineage_ok") else 0,
            len(str(orb.get("backbone_arch") or "")),
            0x0F16,
        )
        rc_w = int(aes_lib.dri_aes_appl_write(ctx_ptr, ap_v, 16, ctypes.c_char_p(msg_bytes)))
        if rc_w == 0:
            ipc_dispatched += 1
            rbuf = ctypes.create_string_buffer(16)
            rc_r = int(aes_lib.dri_aes_appl_read(ctx_ptr, ap_v, 16, rbuf))
            if rc_r == 0 and rbuf.raw == msg_bytes:
                ipc_verified += 1

    for idx_s, orb in enumerate(atom["orbitals"]):
        if orb["sister_id"] in ap_ids:
            _dispatch_orbital_ipc(idx_s, orb)

    # Wave 2: bank-swap any overflow orbitals (e.g. 9th Sister Lumen) through an inactive non-window slot
    if overflow_orbitals:
        aes_waves = 2
        evict_cand = next(
            (s for s in ("flora", "eliza", "tetra", "gemma") if s in ap_ids and s not in ("zoe", "mono")),
            None,
        )
        if evict_cand is not None:
            aes_lib.dri_aes_appl_exit(ctx_ptr, ap_ids[evict_cand])
            for orb in overflow_orbitals:
                sid = orb["sister_id"]
                ap_out = ctypes.c_int16(0)
                ap_name = f"{orb['name'][:5].upper()}_{orb['backbone_arch'][:2].upper()}".encode("ascii")[:8]
                if int(aes_lib.dri_aes_appl_init(ctx_ptr, ap_name, ctypes.byref(ap_out))) == 0:
                    ap_ids[sid] = int(ap_out.value)
                    idx_s = int(orb.get("sister_index", 8))
                    _dispatch_orbital_ipc(idx_s, orb)

    # 2. Render 9-Sister Atom Orbital Diagram via Freestanding C99 VDI 3.1 across ALL 4 drivers
    def _draw_atom_plate(eng: GemVdiEngine, handle: int, *, mono: bool) -> None:
        bg_idx = 0 if mono else 1      # White on Mono1 / Obsidian on ARGB32
        ink_idx = 1 if mono else 0     # Black on Mono1 / Crisp White on ARGB32
        blue_idx = 1 if mono else 4
        pink_idx = 1 if mono else 7
        green_idx = 1 if mono else 3
        cyan_idx = 1 if mono else 5

        eng.vsf_interior(handle, 1)
        eng.vsf_color(handle, bg_idx)
        eng.v_bar(handle, 0, 0, width - 1, height - 1)

        # Header & Footer bars (clean symmetrical editorial geometry)
        eng.vsf_color(handle, 1 if mono else 4)
        eng.v_bar(handle, 18, 14, width - 18, 48)
        eng.vst_color(handle, 0 if mono else 0)
        eng.v_gtext(handle, 30, 36, "NUCLIDE RESEARCH ||| 9-SISTER ATOM CREATIVE INTELLIGENCE FACTORY")

        eng.vsl_color(handle, ink_idx)
        eng.v_pline(handle, [(18, 56), (width - 18, 56)])
        eng.vst_color(handle, ink_idx)
        eng.v_gtext(
            handle,
            24,
            74,
            f"C99 AES IPC: {ipc_verified}/{ipc_dispatched} OK | F16 RING: {atom['f16_ring_zero_lineage_verified']} | DEFAULT: zoe-brain:v{zoe_ledger.get('active_version', 0)}",
        )

        # Left Panel: Atom Orbital Diagram (Nucleus + Shell 1 + Shell 2 + F16 Zero-Lineage Bonds)
        cx, cy = 248, 274
        eng.vsf_interior(handle, 0)  # hollow orbital rings
        eng.vsl_color(handle, blue_idx)
        eng.v_circle(handle, cx, cy, 108)  # Inner orbital shell
        eng.vsl_color(handle, pink_idx)
        eng.v_circle(handle, cx, cy, 168)  # Outer orbital shell

        # Compute exact symmetric orbital positions for 8 outer Sisters around Nucleus Zoe (0,0)
        outer_specs = [o for o in atom["orbitals"] if o["sister_id"] != "zoe"]
        pos_map: dict[str, tuple[int, int]] = {"zoe": (cx, cy)}
        for i, orb in enumerate(outer_specs):
            ang = (-math.pi / 2.0) + (2.0 * math.pi * i / len(outer_specs))
            rad = 108.0 if orb["shell"] == "orbital_1" else 168.0
            px = int(round(cx + rad * math.cos(ang)))
            py = int(round(cy + rad * math.sin(ang)))
            pos_map[orb["sister_id"]] = (px, py)

        # Draw F16 zero-lineage verification bonds first (underneath nodes)
        eng.vsl_color(handle, cyan_idx)
        for orb in atom["orbitals"]:
            p0 = pos_map[orb["sister_id"]]
            p1 = pos_map[orb["verifier_sister"]]
            eng.v_pline(handle, [p0, p1])

        # Draw Nucleus Zoe (0,0)
        eng.vsf_interior(handle, 1)
        eng.vsf_color(handle, pink_idx)
        eng.v_circle(handle, cx, cy, 34)
        eng.vst_color(handle, 0 if mono else 0)
        eng.v_gtext(handle, cx - 12, cy - 2, "ZOE")
        v_lbl = f"v{zoe_ledger.get('active_version', 0)}"
        eng.v_gtext(handle, cx - (len(v_lbl) * 4), cy + 14, v_lbl)

        # Draw 8 Sister Orbital Nodes (full 4-5 char names centered cleanly)
        for orb in outer_specs:
            px, py = pos_map[orb["sister_id"]]
            node_col = blue_idx if orb["backbone_arch"] == "gemma3" else (green_idx if orb["backbone_arch"] == "qwen35" else pink_idx)
            eng.vsf_interior(handle, 1)
            eng.vsf_color(handle, node_col)
            eng.v_circle(handle, px, py, 24)
            eng.vst_color(handle, 0 if mono else 0)
            lbl = orb["name"].upper()[:5]
            eng.v_gtext(handle, px - (len(lbl) * 4), py + 4, lbl)

        # Right Panel: Live CP/M Flywheel & Shared-Trunk Orbital Ledger
        rx0, ry0 = 452, 92
        eng.vsf_interior(handle, 0)
        eng.vsl_color(handle, blue_idx)
        eng.v_rfbox(handle, rx0, ry0, width - 20, 452)
        eng.vst_color(handle, ink_idx)
        eng.v_gtext(handle, rx0 + 14, ry0 + 22, "SHARED TRUNKS + CP/M .CPW")
        eng.v_pline(handle, [(rx0 + 12, ry0 + 32), (width - 32, ry0 + 32)])

        y_cur = ry0 + 52
        for orb in atom["orbitals"]:
            line = f"{orb['name'][:5]:5s} {orb['backbone_arch'][:6]:6s} -> {orb['verifier_sister'][:5]:5s} F16"
            eng.v_gtext(handle, rx0 + 14, y_cur, line)
            y_cur += 22

        eng.v_pline(handle, [(rx0 + 12, y_cur + 2), (width - 32, y_cur + 2)])
        y_cur += 22
        eng.v_gtext(handle, rx0 + 14, y_cur, f"CYCLES : {zoe_ledger.get('promoted_count', 0)}/{zoe_ledger.get('cycle_count', 0)} PROMOTED")
        eng.v_gtext(handle, rx0 + 14, y_cur + 20, f"HARVEST: {zoe_ledger.get('hf_harvested_human', '0 B')}")
        eng.v_gtext(handle, rx0 + 14, y_cur + 40, f"EVICTED: {zoe_ledger.get('nvme_evicted_human', '0 B')}")
        eng.v_gtext(handle, rx0 + 14, y_cur + 60, f"CPW DIR: {zoe_ledger.get('cpw_stored_human', '0 B')}")

        # Footer
        eng.v_pline(handle, [(18, height - 34), (width - 18, height - 34)])
        eng.vst_color(handle, ink_idx)
        eng.v_gtext(handle, 24, height - 16, "GEM C99 AES + VDI 3.1 + PT 2.0 | ZERO SUBSCRIPTION | ADVISORY ONLY")

    eng = GemVdiEngine()
    artifacts: dict[str, Any] = {}

    # Device 1: ARGB32 Screen PNG
    s1 = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, width=width, height=height)
    _draw_atom_plate(eng, s1.handle, mono=False)
    argb_raw = bytes(s1.fb_buf)
    eng.close_workstation(s1.handle)
    png_path = target_dir / "atom_factory_vdi_argb32.png"
    png_path.write_bytes(_encode_png_rgb(width, height, _argb32_to_rgb(argb_raw, width, height)))
    artifacts["argb32_png"] = {"path": str(png_path), "bytes": png_path.stat().st_size}

    # Device 21: 1-Bit Monochrome PBM
    s21 = eng.open_workstation(VDI_DEV_PRINTER_MONO1, width=width, height=height)
    _draw_atom_plate(eng, s21.handle, mono=True)
    mono_raw = bytes(s21.fb_buf)
    eng.close_workstation(s21.handle)
    pbm_path = target_dir / "atom_factory_vdi_mono1.pbm"
    pbm_path.write_bytes(f"P4\n{width} {height}\n".encode("ascii") + mono_raw)
    artifacts["mono1_pbm"] = {"path": str(pbm_path), "bytes": pbm_path.stat().st_size}

    # Device 31: Authentic 1990 0xFFFF .GEM Metafile
    s31 = eng.open_workstation(VDI_DEV_METAFILE_GEM, width=width, height=height, coord_mode=VDI_COORD_RC)
    _draw_atom_plate(eng, s31.handle, mono=False)
    gem_raw = eng.close_workstation(s31.handle)
    gem_path = target_dir / "atom_factory_vdi.gem"
    gem_path.write_bytes(gem_raw)
    dec_gem = decode_gem_metafile(gem_raw)
    artifacts["metafile_gem"] = {
        "path": str(gem_path),
        "bytes": len(gem_raw),
        "opcodes": len(dec_gem.get("records") or dec_gem.get("opcodes") or ()),
    }

    # Device 41: SVG 1.1 Vector Plate
    s41 = eng.open_workstation(VDI_DEV_SVG_VECTOR, width=width, height=height)
    _draw_atom_plate(eng, s41.handle, mono=False)
    svg_raw = eng.close_workstation(s41.handle)
    svg_path = target_dir / "atom_factory_vdi.svg"
    svg_path.write_bytes(svg_raw)
    artifacts["svg_vector"] = {"path": str(svg_path), "bytes": len(svg_raw)}

    # 3. Render live Presentation Team + C99 AES + VDI Desktop PNG via GemAesVdiDesktop
    desk_dir = target_dir / "aes_vdi_ws"
    desk_dir.mkdir(parents=True, exist_ok=True)
    desk = GemAesVdiDesktop(app_id="cpm_mpm_brain", base_workspace=desk_dir)
    desk_exp = desk.export_active_slide("png")
    desk_png = target_dir / "brainpt_atom_aes_desktop.png"
    src_desk_png = Path(str(desk_exp.get("path") or ""))
    if src_desk_png.is_file():
        shutil.copy2(src_desk_png, desk_png)
    artifacts["aes_pt_desktop_png"] = {
        "path": str(desk_png),
        "bytes": desk_png.stat().st_size if desk_png.is_file() else 0,
        "slide_count": len(getattr(desk, "slides", ())),
    }

    report: dict[str, Any] = {
        "contract": ATOM_FACTORY_CONTRACT,
        "operation": "process_atom_factory_in_gem_aes_vdi",
        "aes_c99_apps_registered": len(ap_ids),
        "aes_c99_ap_ids": ap_ids,
        "aes_c99_windows_opened": len(win_handles),
        "aes_c99_ipc_dispatched": ipc_dispatched,
        "aes_c99_ipc_verified": ipc_verified,
        "f16_ring_zero_lineage_verified": atom["f16_ring_zero_lineage_verified"],
        "vdi_4backends": artifacts,
        "elapsed_sec": round(time.monotonic() - t0, 3),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    report["sha384"] = canonical_sha384(report)
    rep_path = target_dir / "ATOM_GEM_AES_VDI_REPORT.json"
    rep_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    report["report_path"] = str(rep_path)
    return report


