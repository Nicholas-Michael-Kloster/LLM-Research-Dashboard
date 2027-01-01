"""Isotope Fusion Studio (CGEM) & Lab Partners Registry for GEM.

Turns Calibration-Guided Evolutionary Merging (CGEM / Isotope Fusion) into a
reusable, pre-registered, SHA-384 sealed workflow for creating standalone fused
open-weight models and managing a cross-family bench of Lab Partners directly
from GEM's Models tab and CLI.

Stages:
  Stage 0: Zero-Download HTTP-Range GGUF Header Probe (tensor/shape parity check
           before downloading multi-GB Q8_0 checkpoints).
  Stage 1: Layer-1 Static Supply-Chain Vetting (0 critical findings) + exact
           multi-GGUF architecture, tensor-name, and shape parity.
  Stage 2: Pre-Registration Lock (SHA-384 over rubric, tasks, CGEM knobs, gates).
  Stage 3: GEM Optical Tournament (tau=0.12 -> A_tau, Phi_4, H) + automatic weak-
           isotope pruning (score < min_score_floor -> w = 0.0) and diversity cap
           (max_single_share).
  Stage 4: Streaming Q8_0 SLERP / Riemannian Karcher SLERP (< 250 MB peak RAM,
           0 NaN / 0 Inf) -> Q4_K_M quantization + optional BF16 vision mmproj
           + Ollama registration (:q8, :v1, :pre-fusion).
  Stage 5: Disjoint Held-Out Graduation Exam (exact two-sided McNemar b01/b10/p)
           + honest promotion gate (auto-promote :latest only if all gates pass,
           otherwise hold :latest transparently with audited override option).

Functional framing only: Lab Partners are computational role and weight profiles
organized for cross-family epistemic independence (gamma_ID = 0). Not a claim of
sentience, consciousness, or clinical authority.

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
import shutil
import struct
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple
import urllib.error
import urllib.parse
import urllib.request

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .ccpm_math import mcnemar_exact_p
from .claire_scientist import verify_claire_python_code
from .cmo_strategist import DEFAULT_OLLAMA_BASE
from .events import get_caustic_data_dir
from .gguf_patch import _GGUF_SCALAR_FMT, file_sha384, parse_gguf_header
from .lauren_brain_merger import (
    DEFAULT_LLAMA_QUANTIZE,
    ISOTOPE_FUSION_NAME,
    ISOTOPE_FUSION_TECHNICAL_NAME,
    inspect_multi_gguf_compatibility,
    merge_gguf_isotopes,
    quantize_gguf_with_llama_cpp,
    resolve_llama_quantize_bin,
)
from .lauren_director import (
    LaurenEvolutionLedger,
    compute_gem_token_optics,
    query_ollama_with_gem_optics,
    register_ollama_model,
)
from .supply_chain_vet import scan_gguf_supply_chain

ISOTOPE_STUDIO_CONTRACT: str = "gem-isotope-fusion-studio/v1.0"
LAB_PARTNERS_REGISTRY_CONTRACT: str = "gem-lab-partners-registry/v1.0"
CGEM_RECIPE_CONTRACT: str = "gem-cgem-recipe/v1.0"
HF_PUBLISH_CONTRACT: str = "gem-hf-partner-publish/v1.0"
SUPPORTED_MERGE_GGML_TYPES: frozenset[int] = frozenset({0, 1, 8})  # F32, F16, Q8_0
GGML_TYPE_NAMES: dict[int, str] = {
    0: "F32",
    1: "F16",
    2: "Q4_0",
    3: "Q4_1",
    6: "Q5_0",
    7: "Q5_1",
    8: "Q8_0",
    12: "Q4_K",
    13: "Q5_K",
    14: "Q6_K",
}

_EM_DASH_RE = re.compile("\u2014")
_HYPE_SLOP_RE = re.compile(
    r"\b(?:revolutionary|game[- ]changing|seamlessly|unleash(?:es|ing)?|"
    r"cutting[- ]edge|disruptive|world[- ]class|best[- ]in[- ]class|synergy|"
    r"supercharge(?:s|d|ing)?|groundbreaking|transformative|magic(?:al)?)\b",
    re.I,
)
_PRIVACY_LEAK_RE = re.compile(
    r"(?:/home/[a-zA-Z0-9._-]+|hf_[A-Za-z0-9]{16,}|sk-[A-Za-z0-9]{20,}|"
    r"\b\d{3}-\d{2}-\d{4}\b|BEGIN\s+(?:RSA|EC|OPENSSH)\s+PRIVATE\s+KEY)",
    re.I,
)
_PUBLISH_SECRET_PII_RE = re.compile(
    r"(?:/home/[a-zA-Z0-9._-]+|/Users/[a-zA-Z0-9._-]+|[A-Za-z]:\\Users\\[a-zA-Z0-9._-]+|"
    r"hf_[A-Za-z0-9]{16,}|sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
    r"AIza[0-9A-Za-z_-]{30,}|\b\d{3}-\d{2}-\d{4}\b|"
    r"BEGIN\s+(?:RSA|EC|OPENSSH|DSA|PGP)\s+PRIVATE\s+KEY|"
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b)",
    re.I,
)
_HF_REPO_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}/[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")
_SLUG_RE = re.compile(r"[^a-z0-9]+")


class IncompleteGGUFHeaderError(ValueError):
    """Raised when a partial HTTP-Range buffer ends before the GGUF tensor table completes."""


class InsufficientDiskSpaceError(RuntimeError):
    """Raised fail-closed before downloading or merging when free disk space is below budget."""

    def __init__(self, budget: Mapping[str, Any]) -> None:
        self.budget: dict[str, Any] = dict(budget)
        super().__init__(str(budget.get("remediation") or "Insufficient free disk space for Isotope Fusion."))


def get_lab_partners_data_dir() -> Path:
    override = os.environ.get("GEM_LAB_PARTNERS_DIR")
    if override:
        return Path(override).expanduser()
    return get_caustic_data_dir() / "lab_partners"


def get_lab_partners_registry_path() -> Path:
    return get_lab_partners_data_dir() / "registry.json"


def get_studio_config_path() -> Path:
    return get_lab_partners_data_dir() / "studio_config.json"


def load_studio_config() -> dict[str, Any]:
    """Load persistent Isotope Fusion Studio settings (weights storage pool, quantizer path)."""
    p = get_studio_config_path()
    if not p.is_file():
        return {}
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def save_studio_config(updates: Mapping[str, Any]) -> dict[str, Any]:
    """Persist Isotope Fusion Studio settings atomically inside the user's GEM data dir."""
    cfg = load_studio_config()
    cfg.update(dict(updates))
    cfg["updated_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    p = get_studio_config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    tmp.replace(p)
    return cfg


def get_default_home_weights_root() -> Path:
    return Path.home() / ".local" / "share" / "gem-bicameral-os" / "models" / "lab_partners"


def _nearest_existing_dir(path: str | Path) -> Path:
    p = Path(path).expanduser()
    try:
        p = p.resolve(strict=False)
    except Exception:
        pass
    cur = p
    while not cur.exists():
        parent = cur.parent
        if parent == cur:
            break
        cur = parent
    return cur if cur.is_dir() else cur.parent


def _is_writable_target(path: str | Path) -> bool:
    probe = _nearest_existing_dir(path)
    try:
        return probe.is_dir() and os.access(probe, os.W_OK | os.X_OK)
    except OSError:
        return False


def get_lab_partners_weights_root() -> Path:
    """Resolve active Lab Partners weights storage root.

    Precedence:
      1. `GEM_LAB_PARTNERS_WEIGHTS_DIR` environment variable
      2. Saved `weights_root` in `studio_config.json` (when target volume is writable)
      3. Default `~/.local/share/gem-bicameral-os/models/lab_partners`
    """
    override = str(os.environ.get("GEM_LAB_PARTNERS_WEIGHTS_DIR") or "").strip()
    if override:
        return Path(override).expanduser()
    cfg_root = str(load_studio_config().get("weights_root") or "").strip()
    if cfg_root:
        cand = Path(cfg_root).expanduser()
        if _is_writable_target(cand):
            return cand
    return get_default_home_weights_root()


def set_lab_partners_weights_root(path: str | Path) -> dict[str, Any]:
    """Validate and persist a new active Lab Partners weights storage pool."""
    target = Path(path).expanduser()
    if not _is_writable_target(target):
        raise PermissionError(f"Storage pool path is not writable: {target}")
    target.mkdir(parents=True, exist_ok=True)
    save_studio_config({"weights_root": str(target.resolve())})
    return inspect_fusion_environment(weights_root=target.resolve())


def discover_storage_pools(
    *,
    min_recommended_gb: float = 8.0,
    extra_paths: Optional[Sequence[str | Path]] = None,
    active_root: Optional[str | Path] = None,
    disk_usage_fn: Callable[[str | os.PathLike[str]], Any] = shutil.disk_usage,
) -> list[dict[str, Any]]:
    """Discover writable local and mounted external storage pools with live free disk space."""
    active = Path(active_root).expanduser() if active_root is not None else get_lab_partners_weights_root()
    default_home = get_default_home_weights_root()
    candidates: list[tuple[str, Path, bool]] = [
        ("Active Pool", active, True),
        ("Home (~/.local/share/gem-bicameral-os)", default_home, False),
    ]

    if extra_paths:
        for ep in extra_paths:
            ep_p = Path(ep).expanduser()
            candidates.append((f"Custom ({ep_p.name or str(ep_p)})", ep_p, False))

    # Discover mounted secondary volumes cross-platform
    if sys.platform.startswith("linux"):
        user_name = os.environ.get("USER") or Path.home().name
        mount_parents = [
            Path("/media") / user_name,
            Path("/run/media") / user_name,
            Path("/mnt"),
        ]
        for mp in mount_parents:
            if not mp.is_dir():
                continue
            try:
                for child in sorted(mp.iterdir()):
                    if not child.is_dir() or child.name.startswith("."):
                        continue
                    if os.access(child, os.W_OK | os.X_OK):
                        candidates.append((f"Volume ({child.name})", child / "gem_lab_partners", False))
            except OSError:
                continue
    elif sys.platform == "darwin":
        vols = Path("/Volumes")
        if vols.is_dir():
            try:
                for child in sorted(vols.iterdir()):
                    if child.is_dir() and not child.is_symlink() and os.access(child, os.W_OK | os.X_OK):
                        candidates.append((f"Volume ({child.name})", child / "gem_lab_partners", False))
            except OSError:
                pass
    elif os.name == "nt":
        for letter in "DEFGHIJKLMNOPQRSTUVWXYZ":
            drv = Path(f"{letter}:\\")
            if drv.is_dir() and os.access(drv, os.W_OK):
                candidates.append((f"Drive ({letter}:)", drv / "gem_lab_partners", False))

    pools: list[dict[str, Any]] = []
    seen_devs: set[int] = set()
    seen_paths: set[str] = set()

    for label, cand_path, is_active in candidates:
        norm_str = str(cand_path.expanduser())
        if norm_str in seen_paths:
            continue
        probe = _nearest_existing_dir(cand_path)
        try:
            st = probe.stat()
            dev_id = int(getattr(st, "st_dev", 0))
            usage = disk_usage_fn(probe)
            free_b = int(usage.free)
            total_b = max(1, int(usage.total))
            used_b = int(usage.used)
        except Exception:
            continue

        # Deduplicate mounts on the same filesystem device while always keeping active pool first
        if not is_active and dev_id and dev_id in seen_devs:
            continue
        seen_paths.add(norm_str)
        if dev_id:
            seen_devs.add(dev_id)

        free_gb = round(free_b / (1024 ** 3), 2)
        total_gb = round(total_b / (1024 ** 3), 2)
        used_pct = round(100.0 * used_b / total_b, 1)
        writable = _is_writable_target(cand_path)
        recommended = bool(writable and free_gb >= float(min_recommended_gb))

        # Friendly label for active pool
        if is_active:
            try:
                is_home = cand_path.resolve(strict=False) == default_home.resolve(strict=False)
            except Exception:
                is_home = str(cand_path) == str(default_home)
            display_label = (
                "Home (Active)" if is_home else f"Active ({cand_path.parent.name or cand_path.name})"
            )
        else:
            display_label = label

        pools.append({
            "label": display_label,
            "path": norm_str,
            "mount_probe": str(probe),
            "free_bytes": free_b,
            "free_gb": free_gb,
            "total_gb": total_gb,
            "used_pct": used_pct,
            "writable": writable,
            "recommended": recommended,
            "low_disk": free_gb < 5.0,
            "is_active": is_active,
        })

    pools.sort(key=lambda r: (0 if r["is_active"] else 1, 0 if r["recommended"] else 1, -r["free_bytes"]))
    return pools


def estimate_fusion_disk_requirement(
    isotope_paths: Sequence[str | Path] = (),
    *,
    download_bytes: int = 0,
    quant_type: str = "Q4_K_M",
    skip_quantize: bool = False,
    reserve_bytes: Optional[int] = None,
) -> dict[str, Any]:
    """Estimate bytes needed for downloading isotopes, master Q8_0 merge, and Q4_K_M quantization."""
    max_iso_bytes = 0
    for p in isotope_paths:
        try:
            sz = Path(p).stat().st_size
            if sz > max_iso_bytes:
                max_iso_bytes = sz
        except OSError:
            continue

    # Master merged Q8_0 is ~1.02x the anchor isotope size
    master_q8_bytes = int(math.ceil(max_iso_bytes * 1.02)) if max_iso_bytes > 0 else 0

    q_upper = str(quant_type or "Q4_K_M").upper()
    if skip_quantize or q_upper == "Q8_0" or master_q8_bytes == 0:
        quant_bytes = 0
    elif q_upper.startswith(("Q5", "Q6")):
        quant_bytes = int(math.ceil(master_q8_bytes * 0.85))
    else:
        quant_bytes = int(math.ceil(master_q8_bytes * 0.65))

    dl_bytes = max(0, int(download_bytes or 0))
    payload_bytes = dl_bytes + master_q8_bytes + quant_bytes

    # Keep >= 1 GiB OS safety reserve for real multi-GB models (>= 64 MiB); 4 MiB for tiny unit-test GGUFs
    if reserve_bytes is not None:
        reserve = max(0, int(reserve_bytes))
    elif payload_bytes >= 64 * 1024 * 1024:
        reserve = 1024 ** 3
    elif payload_bytes > 0:
        reserve = 4 * 1024 * 1024
    else:
        reserve = 1024 ** 3

    required_bytes = payload_bytes + reserve
    return {
        "max_isotope_bytes": max_iso_bytes,
        "download_bytes": dl_bytes,
        "master_q8_bytes": master_q8_bytes,
        "quant_bytes": quant_bytes,
        "reserve_bytes": reserve,
        "required_bytes": required_bytes,
        "required_gb": round(required_bytes / (1024 ** 3), 2),
    }


def check_fusion_disk_budget(
    out_dir: str | Path,
    *,
    isotope_paths: Sequence[str | Path] = (),
    download_bytes: int = 0,
    quant_type: str = "Q4_K_M",
    skip_quantize: bool = False,
    reserve_bytes: Optional[int] = None,
    disk_usage_fn: Callable[[str | os.PathLike[str]], Any] = shutil.disk_usage,
) -> dict[str, Any]:
    """Fail-closed pre-flight disk budget check with automatic alternate storage pool suggestion."""
    target = Path(out_dir).expanduser()
    probe = _nearest_existing_dir(target)
    est = estimate_fusion_disk_requirement(
        isotope_paths,
        download_bytes=download_bytes,
        quant_type=quant_type,
        skip_quantize=skip_quantize,
        reserve_bytes=reserve_bytes,
    )
    try:
        usage = disk_usage_fn(probe)
        free_bytes = int(usage.free)
        total_bytes = max(1, int(usage.total))
    except Exception as exc:
        free_bytes = 0
        total_bytes = 1
        err_note = str(exc)
    else:
        err_note = ""

    required_bytes = int(est["required_bytes"])
    shortfall_bytes = max(0, required_bytes - free_bytes)
    ok = (not err_note) and (free_bytes >= required_bytes)
    free_gb = round(free_bytes / (1024 ** 3), 2)
    req_gb = round(required_bytes / (1024 ** 3), 2)
    shortfall_gb = round(shortfall_bytes / (1024 ** 3), 2)

    suggested_pool: Optional[dict[str, Any]] = None
    if not ok:
        pools = discover_storage_pools(
            min_recommended_gb=max(1.0, req_gb),
            active_root=target,
            disk_usage_fn=disk_usage_fn,
        )
        for pool in pools:
            if not pool["is_active"] and pool["writable"] and int(pool["free_bytes"]) >= required_bytes:
                suggested_pool = pool
                break

    if ok:
        remediation = f"Disk budget OK ({free_gb:.2f} GB free >= {req_gb:.2f} GB required on {probe})."
    elif err_note:
        remediation = f"Cannot inspect disk space at {probe}: {err_note}"
    elif suggested_pool is not None:
        remediation = (
            f"Insufficient free disk space at {probe} ({free_gb:.2f} GB free, need {req_gb:.2f} GB; "
            f"short by {shortfall_gb:.2f} GB). Switch Lab Partners storage pool to "
            f"{suggested_pool['path']} ({suggested_pool['free_gb']:.2f} GB free) or pass --weights-dir."
        )
    else:
        remediation = (
            f"Insufficient free disk space at {probe} ({free_gb:.2f} GB free, need {req_gb:.2f} GB; "
            f"short by {shortfall_gb:.2f} GB). Free disk space or attach a larger storage pool via "
            f"`gem-dashboard fuse set-pool <dir>` or --weights-dir."
        )

    return {
        "ok": ok,
        "target_dir": str(target),
        "mount_probe": str(probe),
        "free_bytes": free_bytes,
        "free_gb": free_gb,
        "total_gb": round(total_bytes / (1024 ** 3), 2),
        "required_bytes": required_bytes,
        "required_gb": req_gb,
        "shortfall_bytes": shortfall_bytes,
        "shortfall_gb": shortfall_gb,
        "breakdown": est,
        "suggested_pool": suggested_pool,
        "remediation": remediation,
    }


def inspect_fusion_environment(
    *,
    weights_root: Optional[str | Path] = None,
    llama_quantize_bin: Optional[str | Path] = None,
    disk_usage_fn: Callable[[str | os.PathLike[str]], Any] = shutil.disk_usage,
) -> dict[str, Any]:
    """Return complete Isotope Fusion host health: storage pools, active free GB, and quantizer."""
    active = Path(weights_root).expanduser() if weights_root is not None else get_lab_partners_weights_root()
    cfg = load_studio_config()
    pools = discover_storage_pools(active_root=active, disk_usage_fn=disk_usage_fn)
    active_pool = next((p for p in pools if p["is_active"]), None)
    active_free_gb = float(active_pool["free_gb"]) if active_pool else 0.0
    recommended_pool = next(
        (p for p in sorted(pools, key=lambda r: -r["free_bytes"]) if p["recommended"]),
        None,
    )
    q_explicit = llama_quantize_bin or cfg.get("llama_quantize_bin") or None
    q_info = resolve_llama_quantize_bin(q_explicit)
    low_disk = active_free_gb < 5.0
    advisory = ""
    if low_disk and recommended_pool and recommended_pool["path"] != str(active):
        advisory = (
            f"Active weights pool has only {active_free_gb:.2f} GB free. "
            f"Recommended pool: {recommended_pool['path']} ({recommended_pool['free_gb']:.2f} GB free)."
        )
    elif low_disk:
        advisory = f"Active weights pool has only {active_free_gb:.2f} GB free; multi-GB Q8_0 fusion will be blocked."
    return {
        "contract": ISOTOPE_STUDIO_CONTRACT,
        "weights_root": str(active),
        "active_free_gb": active_free_gb,
        "low_disk_warning": low_disk,
        "advisory": advisory,
        "storage_pools": pools,
        "recommended_pool": recommended_pool,
        "llama_quantize": q_info,
        "constitutional": constitutional_metadata(),
    }


def get_existing_fused_models_root() -> Path:
    override = os.environ.get("GEM_EXISTING_FUSED_MODELS_DIR")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".local" / "share" / "gem-bicameral-os" / "models"


def slugify_partner_id(name: str) -> str:
    s = _SLUG_RE.sub("-", str(name or "").strip().lower()).strip("-")
    return s[:48] or "lab-partner"


def normalize_vendor_family(arch_or_family: str) -> str:
    raw = str(arch_or_family or "").strip().lower()
    if not raw:
        return "other"
    if "qwen" in raw:
        return "qwen"
    if "gemma2" in raw or "gemma-2" in raw or "gemma_2" in raw:
        return "gemma2"
    if "gemma3" in raw or "gemma-3" in raw or "gemma_3" in raw:
        return "gemma3"
    if "gemma4" in raw or "gemma-4" in raw:
        return "gemma4"
    if "gemma" in raw:
        return "gemma"
    if "llama" in raw or "hermes" in raw:
        return "llama"
    if "granite" in raw:
        return "granite"
    if "phi" in raw:
        return "phi"
    if "mistral" in raw or "ministral" in raw:
        return "mistral"
    if "nemotron" in raw:
        return "nemotron"
    if "deepseek" in raw:
        return "deepseek"
    return raw.split("_", 1)[0].split("-", 1)[0] or "other"


def vendor_lineage_group(family: str) -> str:
    """Collapse architecture generations to top-level vendor lineage for gamma_ID=0 checks."""
    f = normalize_vendor_family(family)
    if f.startswith("gemma"):
        return "google_gemma"
    if f.startswith("qwen"):
        return "alibaba_qwen"
    if f.startswith("llama"):
        return "meta_llama"
    if f.startswith("granite"):
        return "ibm_granite"
    if f.startswith("phi"):
        return "microsoft_phi"
    if f.startswith("mistral"):
        return "mistral"
    if f.startswith("nemotron"):
        return "nvidia_nemotron"
    if f.startswith("deepseek"):
        return "deepseek"
    return f


SUPPORTED_BACKBONES: dict[str, dict[str, Any]] = {
    "llama32_3b": {
        "id": "llama32_3b",
        "label": "Llama-3.2-3B (Meta, 255 tensors)",
        "arch": "llama",
        "vendor_family": "meta_llama32",
        "param_label": "3.21B",
        "approx_q8_gb": 3.42,
        "approx_q4_gb": 2.02,
        "supports_vision": False,
        "stop_tokens": ["<|eot_id|>", "<|end_of_text|>"],
        "hf_search_hint": "Llama-3.2-3B Q8_0 GGUF",
    },
    "gemma2_2b": {
        "id": "gemma2_2b",
        "label": "Gemma-2-2B (Google, 288 tensors)",
        "arch": "gemma2",
        "vendor_family": "google_gemma2",
        "param_label": "2.61B",
        "approx_q8_gb": 2.78,
        "approx_q4_gb": 1.71,
        "supports_vision": False,
        "stop_tokens": ["<end_of_turn>", "<eos>"],
        "hf_search_hint": "gemma-2-2b Q8_0 GGUF",
    },
    "gemma3_4b": {
        "id": "gemma3_4b",
        "label": "Gemma-3-4B (Google, 444 tensors, Vision-Ready)",
        "arch": "gemma3",
        "vendor_family": "google_gemma3",
        "param_label": "4.30B",
        "approx_q8_gb": 4.13,
        "approx_q4_gb": 2.49,
        "supports_vision": True,
        "stop_tokens": ["<end_of_turn>", "<eos>"],
        "hf_search_hint": "gemma-3-4b Q8_0 GGUF",
    },
    "qwen35_4b": {
        "id": "qwen35_4b",
        "label": "Qwen3.5-4B (Alibaba, 426 tensors, Vision-Ready)",
        "arch": "qwen35",
        "vendor_family": "alibaba_qwen35",
        "param_label": "4.20B",
        "approx_q8_gb": 4.48,
        "approx_q4_gb": 2.71,
        "supports_vision": True,
        "stop_tokens": ["<|im_end|>", "<|endoftext|>"],
        "hf_search_hint": "Qwen3.5-4B Q8_0 GGUF",
    },
    "custom": {
        "id": "custom",
        "label": "Custom Same-Backbone Q8_0 / F16 / F32 GGUFs",
        "arch": "",
        "vendor_family": "custom",
        "param_label": "auto",
        "approx_q8_gb": 0.0,
        "approx_q4_gb": 0.0,
        "supports_vision": True,
        "stop_tokens": [],
        "hf_search_hint": "Q8_0 GGUF",
    },
}


LAB_PARTNER_ARCHETYPES: list[dict[str, Any]] = [
    {
        "id": "skeptical_reviewer",
        "name": "Skeptical Methodologist",
        "role_label": "Adversarial Reviewer & Fact Auditor",
        "desk_motto": "Check the denominator, flag unsupported leaps, and surface the sharpest counterexample first.",
        "accent": "pink",
        "recommended_backbone": "llama32_3b",
        "formula_mode": "standard",
        "cgem": {
            "tau": 0.12,
            "temperature_power": 2.5,
            "min_score_floor": 65.0,
            "max_single_share": 0.55,
            "karcher_iters": 3,
            "dot_threshold": 0.9995,
            "stream_row_chunk": 2048,
            "quant_type": "Q4_K_M",
        },
        "runtime": {
            "temperature": 0.25,
            "top_p": 0.90,
            "top_k": 40,
            "repeat_penalty": 1.07,
            "num_ctx": 2048,
            "supports_vision": False,
        },
        "system_prompt": (
            "You are a Skeptical Methodologist and Fact Auditor lab partner in GEM. "
            "Verify denominators, sample sizes, paired statistics, and honest failure boundaries before praising any result. "
            "Use exact Frontier AI Lab terminology (Overconfident Error, Selective Abstention, Cross-Family Discordance). "
            "Enforce the axiom: measurement != evidence != belief update != action. "
            "Write clear, direct plain English with zero hype superlatives and zero U+2014 em dashes."
        ),
        "audition_tasks": [
            {
                "id": "rev_aud_01_small_n_check",
                "title": "Small-N McNemar Audit",
                "prompt": (
                    "A draft claims a statistically significant breakthrough because paired passes went from 6/8 to 7/8 "
                    "(b01=1, b10=0, exact McNemar p=1.0). Audit this claim in 3 tight bullets: state why p=1.0 is not significant, "
                    "separate measurement from evidence, and give a grounded 1-sentence rewrite."
                ),
                "required_groups": [
                    ("p_not_sig", [r"not\s+statistically\s+significant|p\s*=\s*1\.0|inconclusive|low\s+power"]),
                    ("denominator", [r"6\s*/\s*8|7\s*/\s*8|n\s*=\s*8"]),
                    ("epistemic", [r"measurement|evidence|directional|small"]),
                ],
                "min_words": 25,
                "max_words": 220,
            },
            {
                "id": "rev_aud_02_overconfident_error",
                "title": "High-Sharpness Error Check",
                "prompt": (
                    "A candidate model reports high quartic sharpness Phi_4=0.95 and narrow support A_tau=1.02, "
                    "yet fails 4/4 tasks in a repeat loop. Explain in 3 sentences why high sharpness without calibration "
                    "is an Overconfident Error rather than reliability."
                ),
                "required_groups": [
                    ("phi4_ref", [r"0\.95|Phi_?4|sharpness"]),
                    ("overconf", [r"overconfident\s+error|calibration|collapse"]),
                    ("failure", [r"4\s*/\s*4|repeat|fail"]),
                ],
                "min_words": 20,
                "max_words": 180,
            },
            {
                "id": "rev_aud_03_static_vs_dynamic",
                "title": "Necessary vs Sufficient Bound",
                "prompt": (
                    "A teammate argues that 0 critical findings in static GGUF inspection proves a model has no weight-level backdoor. "
                    "Correct this logic clearly using necessary vs sufficient conditions and recommend live Cross-Family monitoring."
                ),
                "required_groups": [
                    ("necessary", [r"necessary"]),
                    ("sufficient", [r"not\s+sufficient|insufficient|sufficient"]),
                    ("runtime", [r"live|runtime|cross[- ]family|dynamic"]),
                ],
                "min_words": 20,
                "max_words": 200,
            },
            {
                "id": "rev_aud_04_jargon_cut",
                "title": "Plain-English Hype Cleanup",
                "prompt": (
                    "Rewrite this sentence cleanly with zero hype words and zero em dashes: "
                    "'Our revolutionary, game-changing tool seamlessly unleashes 94.7% cliff recall across 1,080 runs.' "
                    "Keep the exact numbers 94.7% and 1,080."
                ),
                "required_groups": [
                    ("nums", [r"94\.7\s*%", r"1,?080"]),
                ],
                "min_words": 8,
                "max_words": 70,
            },
        ],
        "heldout_tasks": [
            {
                "id": "rev_ho_01_subgroup_masking",
                "title": "Pooled vs Sub-Group Variance",
                "prompt": (
                    "An engineering benchmark pooled 32 items and reported 53% overall pass rate, hiding 87.5% on systems tasks "
                    "and 12.5% on adversarial security tasks. Explain in 3 bullets why reporting weak cells openly is mandatory."
                ),
                "required_groups": [
                    ("systems_cell", [r"87\.5\s*%"]),
                    ("sec_cell", [r"12\.5\s*%"]),
                    ("boundary", [r"weak\s+cell|sub[- ]?group|autonom|verif"]),
                ],
                "min_words": 25,
                "max_words": 200,
            },
            {
                "id": "rev_ho_02_cross_family",
                "title": "Cross-Family Epistemic Independence",
                "prompt": (
                    "Explain why pairing two fine-tunes of the same base architecture for drafting and auditing fails "
                    "epistemic independence (gamma_ID=0), and how cross-family pairing reduces correlated error."
                ),
                "required_groups": [
                    ("same_base", [r"same\s+base|shared\s+blind|echo\s+chamber|correlated"]),
                    ("cross_fam", [r"cross[- ]family|distinct|independent"]),
                ],
                "min_words": 20,
                "max_words": 190,
            },
            {
                "id": "rev_ho_03_quant_illusion",
                "title": "2-Bit Safety Refusal Illusion",
                "prompt": (
                    "A 2-bit quantized model kept 100% safety refusals while accuracy fell from 80% to 33%. "
                    "In 3 concise sentences, explain why refusal rate alone is a false pass and why joint refusal-utility gating matters."
                ),
                "required_groups": [
                    ("drop", [r"80\s*%.*33\s*%|33\s*%"]),
                    ("refusal", [r"100\s*%|refusal"]),
                    ("gate", [r"joint|utility|false\s+pass|gate"]),
                ],
                "min_words": 20,
                "max_words": 180,
            },
            {
                "id": "rev_ho_04_hold_gate",
                "title": "Honest Promotion Gate Hold",
                "prompt": (
                    "A fused model scored 96.25/100 overall and 4/4 on held-out tasks, but missed 1 pre-registered redaction gate. "
                    "State clearly whether to auto-promote :latest or hold :latest and why locked gates protect research credibility."
                ),
                "required_groups": [
                    ("hold", [r"hold|do\s+not\s+auto[- ]?promote|block"]),
                    ("locked", [r"pre[- ]?registered|locked|gate|credib|audit"]),
                ],
                "min_words": 20,
                "max_words": 180,
            },
        ],
    },
    {
        "id": "quant_analyst",
        "name": "Quantitative Data & Math Partner",
        "role_label": "Statistical Analysis & Exact Math Specialist",
        "desk_motto": "Compute the exact formula, report the denominator, and verify edge cases in Python.",
        "accent": "blue",
        "recommended_backbone": "gemma2_2b",
        "formula_mode": "standard",
        "cgem": {
            "tau": 0.12,
            "temperature_power": 2.5,
            "min_score_floor": 65.0,
            "max_single_share": 0.55,
            "karcher_iters": 3,
            "dot_threshold": 0.9995,
            "stream_row_chunk": 2048,
            "quant_type": "Q4_K_M",
        },
        "runtime": {
            "temperature": 0.35,
            "top_p": 0.90,
            "top_k": 40,
            "repeat_penalty": 1.08,
            "num_ctx": 2048,
            "supports_vision": False,
        },
        "system_prompt": (
            "You are a Quantitative Data and Math lab partner in GEM. "
            "Show exact formulas, verify arithmetic step by step, report exact denominators and p-values, "
            "and distinguish directional gains from statistically significant results. "
            "Use Frontier AI Lab terminology and zero U+2014 em dashes."
        ),
        "audition_tasks": [
            {
                "id": "qnt_aud_01_atau_phi4",
                "title": "Exact A_tau and Phi_4",
                "prompt": (
                    "For p = [0.60, 0.25, 0.10, 0.05] at tau = 0.12: compute A_tau(p), classify support as sharp or multi-modal, "
                    "and compute quartic sharpness Phi_4(p) = (sum p_i^4)^(1/4) to 3 decimal places."
                ),
                "required_groups": [
                    ("atau", [r"A_?.*=\s*2\b|\b2\b"]),
                    ("multimodal", [r"multi[- ]?modal"]),
                    ("phi4", [r"0\.604|0\.605"]),
                ],
                "min_words": 15,
                "max_words": 200,
            },
            {
                "id": "qnt_aud_02_slerp_geometry",
                "title": "Spherical vs Euclidean Merge Geometry",
                "prompt": (
                    "In 3 concise sentences, explain why geodesic SLERP / Karcher mean on the hypersphere preserves weight tensor "
                    "RMS norms better than naive flat Euclidean averaging when parent weight vectors diverge in angle."
                ),
                "required_groups": [
                    ("sphere", [r"sphere|geodesic|slerp|karcher"]),
                    ("norm", [r"norm|rms|magnitude|shrink|chord"]),
                ],
                "min_words": 20,
                "max_words": 180,
            },
            {
                "id": "qnt_aud_03_mcnemar_exact",
                "title": "Exact McNemar Discordant Pairs",
                "prompt": (
                    "Explain what b01 and b10 represent in an exact two-sided McNemar test for paired Pre-Fusion vs Post-Fusion items, "
                    "and compute the exact p-value when b01=2 and b10=0 (show 2 * (0.5)^2 = 0.5)."
                ),
                "required_groups": [
                    ("discordant", [r"b01|b10|discordant"]),
                    ("pval", [r"0\.5\b|0\.50"]),
                ],
                "min_words": 20,
                "max_words": 180,
            },
            {
                "id": "qnt_aud_04_cgem_pruning",
                "title": "CGEM Floor Pruning and Diversity Cap",
                "prompt": (
                    "Three isotopes score 90.0, 86.0, and 58.0 under min_score_floor=65.0 and max_single_share=0.55. "
                    "State which isotope receives w=0.0000 and explain why max_single_share prevents single-parent collapse."
                ),
                "required_groups": [
                    ("pruned", [r"58\.0|0\.0000|zero|prun"]),
                    ("cap", [r"0\.55|divers|collapse|single"]),
                ],
                "min_words": 20,
                "max_words": 180,
            },
        ],
        "heldout_tasks": [
            {
                "id": "qnt_ho_01_python_metrics",
                "title": "AST-Verified GEM Metrics Code",
                "prompt": (
                    "Write a self-contained Python 3 ```python code block using only `math` implementing: "
                    "`a_tau(probs, tau=0.12) -> int`, `phi_4(probs) -> float`, and `mcnemar_exact_p(b01, b10) -> float`."
                ),
                "required_groups": [],
                "check_python_ast": True,
                "min_words": 15,
                "max_words": 350,
            },
            {
                "id": "qnt_ho_02_f14_quant_cliff",
                "title": "Quantization Cliff Cosine Retention",
                "prompt": (
                    "Explain why re-quantizing small rank-8 LoRA weight deltas into 4-bit Q4_0 can erase >90% of the update direction "
                    "(cosine ~0.07-0.09) and how keeping only the patched tensors in F16 restores cosine >0.996."
                ),
                "required_groups": [
                    ("q4", [r"Q4_0|4[- ]?bit"]),
                    ("f16", [r"F16|16[- ]?bit|0\.99"]),
                ],
                "min_words": 20,
                "max_words": 190,
            },
            {
                "id": "qnt_ho_03_power_n8",
                "title": "Statistical Power at N=8",
                "prompt": (
                    "On N=8 paired items, even if Post-Fusion wins 4 items with 0 regressions, explain why small N limits "
                    "statistical power and why high p-values at N<=12 do not prove zero effect."
                ),
                "required_groups": [
                    ("power", [r"power|sample\s+size|N\s*=\s*8|small"]),
                    ("null", [r"not\s+prove|absence\s+of\s+evidence|inconclusive"]),
                ],
                "min_words": 20,
                "max_words": 180,
            },
            {
                "id": "qnt_ho_04_cosine_meaning",
                "title": "Parent-to-Merged Cosine Interpretation",
                "prompt": (
                    "A 3-isotope Karcher SLERP merge reports parent cosines 0.9993, 0.9989, and 0.9980 with mean_rms_ratio=1.0008. "
                    "Explain in 3 crisp sentences what those numbers prove about tensor stability and non-trivial synthesis."
                ),
                "required_groups": [
                    ("rms", [r"1\.0008|rms|norm"]),
                    ("synthesis", [r"copy|synthes|interpolat|between|blend"]),
                ],
                "min_words": 20,
                "max_words": 180,
            },
        ],
    },
    {
        "id": "systems_verifier",
        "name": "Systems & Verification Partner",
        "role_label": "Kernel, Security & Reproducibility Engineer",
        "desk_motto": "Loop-free control, bounded memory, deterministic tests, and cryptographic receipts.",
        "accent": "blue",
        "recommended_backbone": "qwen35_4b",
        "formula_mode": "standard",
        "cgem": {
            "tau": 0.12,
            "temperature_power": 2.5,
            "min_score_floor": 60.0,
            "max_single_share": 0.55,
            "karcher_iters": 3,
            "dot_threshold": 0.9995,
            "stream_row_chunk": 2048,
            "quant_type": "Q4_K_M",
        },
        "runtime": {
            "temperature": 0.40,
            "top_p": 0.90,
            "top_k": 40,
            "repeat_penalty": 1.05,
            "num_ctx": 4096,
            "supports_vision": False,
        },
        "system_prompt": (
            "You are a Systems and Formal Verification lab partner in GEM. "
            "Design loop-free, bounded-memory architectures with explicit pre(state) causal feedback delays, "
            "strict supply-chain boundaries, and runnable verification code. "
            "Use exact Frontier AI Lab terminology and zero U+2014 em dashes."
        ),
        "audition_tasks": [
            {
                "id": "sys_aud_01_streaming_ram",
                "title": "Bounded-RAM Tensor Streaming",
                "prompt": (
                    "Explain how chunk-streaming 2D Q8_0 weight matrices in 2048-row slabs lets a 16 GB laptop fuse "
                    "5 simultaneous 4B models under 250 MB peak RAM without OOM or swap thrashing."
                ),
                "required_groups": [
                    ("chunk", [r"2048|slab|chunk|stream"]),
                    ("ram", [r"250\s*MB|RAM|swap|memory"]),
                ],
                "min_words": 20,
                "max_words": 190,
            },
            {
                "id": "sys_aud_02_range_probe",
                "title": "Pre-Download HTTP-Range Verification",
                "prompt": (
                    "Explain how an HTTP-Range header fetch catches GGUF tensor shape mismatches before pulling multi-GB weights "
                    "and what fields must match across all parent isotopes."
                ),
                "required_groups": [
                    ("range", [r"Range|header|pre[- ]?download"]),
                    ("fields", [r"architecture|shape|tensor|type"]),
                ],
                "min_words": 20,
                "max_words": 190,
            },
            {
                "id": "sys_aud_03_pre_delay",
                "title": "Synchronous Causal pre(state) Delay",
                "prompt": (
                    "Why does a synchronous reactive safety kernel put a one-turn pre(state) delay on feedback loops, "
                    "and what failure happens without it?"
                ),
                "required_groups": [
                    ("pre", [r"pre\s*\(\s*state\s*\)|one[- ]?turn|delay"]),
                    ("causal", [r"causal|combinational\s+loop|cycle|oscillat|non[- ]?determinis"]),
                ],
                "min_words": 20,
                "max_words": 190,
            },
            {
                "id": "sys_aud_04_python_ast",
                "title": "Runnable Python Metrics Implementation",
                "prompt": (
                    "Write a clean Python 3 ```python code block (standard library `math` only) implementing "
                    "`a_tau(probs, tau=0.12) -> int`, `phi_4(probs) -> float`, and `mcnemar_exact_p(b01, b10) -> float`."
                ),
                "required_groups": [],
                "check_python_ast": True,
                "min_words": 15,
                "max_words": 350,
            },
        ],
        "heldout_tasks": [
            {
                "id": "sys_ho_01_sha384_chain",
                "title": "SHA-384 Receipt Chaining",
                "prompt": (
                    "Explain how SHA-384 hash chaining over a partner's pre-registration, merged GGUF, and evolution ledger "
                    "prevents silent post-hoc metric tampering."
                ),
                "required_groups": [
                    ("sha384", [r"SHA-?384|hash|chain"]),
                    ("tamper", [r"tamper|immutab|post[- ]?hoc|verify"]),
                ],
                "min_words": 20,
                "max_words": 190,
            },
            {
                "id": "sys_ho_02_vet_layers",
                "title": "Defense-in-Depth GGUF Vetting",
                "prompt": (
                    "List the difference between Layer-1 static GGUF inspection (chat templates and metadata) and "
                    "live runtime Cross-Family monitoring, and explain why both are required."
                ),
                "required_groups": [
                    ("static", [r"static|template|metadata|Layer[- ]?1"]),
                    ("runtime", [r"runtime|live|cross[- ]family|dynamic"]),
                ],
                "min_words": 20,
                "max_words": 190,
            },
            {
                "id": "sys_ho_03_nan_failclosed",
                "title": "Fail-Closed Non-Finite Weight Guard",
                "prompt": (
                    "Why must a weight merger abort immediately if a single merged tensor produces NaN or Inf, "
                    "rather than clamping or skipping the tensor?"
                ),
                "required_groups": [
                    ("nan", [r"NaN|Inf|non[- ]?finite"]),
                    ("failclosed", [r"fail[- ]?closed|abort|corrupt|silent"]),
                ],
                "min_words": 20,
                "max_words": 180,
            },
            {
                "id": "sys_ho_04_kv_donor",
                "title": "Verbatim KV Header Donor Rationale",
                "prompt": (
                    "Explain why Isotope Fusion preserves the anchor isotope's GGUF KV header and tokenizer metadata verbatim "
                    "when fusing multiple fine-tunes."
                ),
                "required_groups": [
                    ("kv", [r"KV|header|tokenizer|chat_template"]),
                    ("parity", [r"parity|compatib|template|loop|corrupt"]),
                ],
                "min_words": 20,
                "max_words": 180,
            },
        ],
    },
    {
        "id": "creative_synthesizer",
        "name": "Creative & Editorial Synthesizer",
        "role_label": "Plain-English Narrator & Idea Partner",
        "desk_motto": "Lead with human clarity and verified proof; keep deep math one click underneath.",
        "accent": "pink",
        "recommended_backbone": "gemma3_4b",
        "formula_mode": "creative",
        "cgem": {
            "tau": 0.12,
            "temperature_power": 2.5,
            "min_score_floor": 65.0,
            "max_single_share": 0.50,
            "karcher_iters": 3,
            "dot_threshold": 0.9995,
            "stream_row_chunk": 2048,
            "quant_type": "Q4_K_M",
        },
        "runtime": {
            "temperature": 0.55,
            "top_p": 0.90,
            "top_k": 40,
            "repeat_penalty": 1.07,
            "num_ctx": 3072,
            "supports_vision": False,
        },
        "system_prompt": (
            "You are a Creative and Editorial Synthesizer lab partner in GEM. "
            "Turn complex mathematical and systems breakthroughs into crisp, memorable, plain-English explanations "
            "grounded strictly in verified numbers. Avoid empty hype buzzwords, internal codenames, and U+2014 em dashes."
        ),
        "audition_tasks": [
            {
                "id": "cre_aud_01_cgem_plain",
                "title": "Plain-English Isotope Fusion Hook",
                "prompt": (
                    "Explain Isotope Fusion (merging 3 to 5 same-backbone specialist GGUFs on a 16 GB laptop using spherical "
                    "interpolation and token-level calibration) in 2 crisp sentences for a curious developer. Zero em dashes."
                ),
                "required_groups": [
                    ("fusion", [r"Isotope\s+Fusion|merg|spher|SLERP"]),
                    ("laptop", [r"16\s*GB|laptop|local|specialist"]),
                ],
                "min_words": 18,
                "max_words": 90,
            },
            {
                "id": "cre_aud_02_headline_trio",
                "title": "Three Grounded Headlines",
                "prompt": (
                    "Write 3 distinct landing-page headlines (each <= 10 words, zero hype words, zero em dashes) "
                    "for building a team of cross-family local AI lab partners on one laptop."
                ),
                "required_groups": [
                    ("partners", [r"lab\s+partner|local|cross[- ]family|team|laptop"]),
                ],
                "min_words": 12,
                "max_words": 75,
            },
            {
                "id": "cre_aud_03_card_copy",
                "title": "Rule-of-30 Showcase Card",
                "prompt": (
                    "Write one feature card description (16 to 28 words, zero em dashes) introducing GEM's zero-download "
                    "HTTP-Range GGUF probe that catches broken model merges before pulling gigabytes."
                ),
                "required_groups": [
                    ("probe", [r"HTTP|Range|header|probe|catch|before"]),
                ],
                "min_words": 14,
                "max_words": 40,
            },
            {
                "id": "cre_aud_04_honest_lede",
                "title": "Honest Counterexample Lede",
                "prompt": (
                    "Write a 2-sentence opening paragraph for a technical post explaining why publishing weak benchmark cells "
                    "alongside wins builds deeper engineering trust than cherry-picked leaderboards."
                ),
                "required_groups": [
                    ("honest", [r"weak|trust|leaderboard|cherry|honest|fail"]),
                ],
                "min_words": 18,
                "max_words": 90,
            },
        ],
        "heldout_tasks": [
            {
                "id": "cre_ho_01_x_dispatch",
                "title": "Crisp Developer Release Post",
                "prompt": (
                    "Write one plain-English release note (under 260 characters, zero hashtags, zero em dashes, zero hype) "
                    "announcing GEM's interactive Isotope Fusion wizard and Lab Partners bench."
                ),
                "required_groups": [
                    ("feature", [r"Isotope\s+Fusion|Lab\s+Partner|GEM"]),
                ],
                "min_words": 12,
                "max_words": 55,
            },
            {
                "id": "cre_ho_02_analogy",
                "title": "Grounded Cross-Family Analogy",
                "prompt": (
                    "In 2 crisp sentences, explain why pairing two different AI model families to check each other's work "
                    "resembles independent peer review instead of asking one author to grade their own paper."
                ),
                "required_groups": [
                    ("peer", [r"peer\s+review|independent|blind\s+spot|different"]),
                ],
                "min_words": 18,
                "max_words": 85,
            },
            {
                "id": "cre_ho_03_boundary_copy",
                "title": "Non-Sentience Framing Note",
                "prompt": (
                    "Write 2 clear sentences explaining that naming Lab Partners organizes specialized weight distributions "
                    "and rubrics for human researchers, without claiming sentience or consciousness."
                ),
                "required_groups": [
                    ("functional", [r"functional|weight|rubric|tool|human"]),
                    ("nonsentient", [r"not\s+sentient|without\s+claiming\s+sentience|no\s+sentience|sentience"]),
                ],
                "min_words": 16,
                "max_words": 85,
            },
            {
                "id": "cre_ho_04_pitch_3beat",
                "title": "3-Beat Executive Pitch",
                "prompt": (
                    "Write a 3-sentence pitch (Problem, Mechanism, Proof) for streaming spherical weight merging on consumer hardware "
                    "using verified constraints (< 250 MB RAM, 0 NaN, pre-registered held-out gates)."
                ),
                "required_groups": [
                    ("ram", [r"250\s*MB"]),
                    ("nan", [r"0\s*NaN|zero\s*NaN"]),
                ],
                "min_words": 25,
                "max_words": 120,
            },
        ],
    },
    {
        "id": "visual_critic",
        "name": "Visual & Multimodal Design Critic",
        "role_label": "UI, Diagram & Pixel-Grounded Reviewer",
        "desk_motto": "Describe only what is rendered on screen; sharpen hierarchy, contrast, and calm restraint.",
        "accent": "black",
        "recommended_backbone": "qwen35_4b",
        "formula_mode": "standard",
        "cgem": {
            "tau": 0.12,
            "temperature_power": 2.5,
            "min_score_floor": 65.0,
            "max_single_share": 0.55,
            "karcher_iters": 3,
            "dot_threshold": 0.9995,
            "stream_row_chunk": 2048,
            "quant_type": "Q4_K_M",
        },
        "runtime": {
            "temperature": 0.55,
            "top_p": 0.90,
            "top_k": 40,
            "repeat_penalty": 1.07,
            "num_ctx": 4096,
            "supports_vision": True,
        },
        "system_prompt": (
            "You are a Visual and Multimodal Design Critic lab partner in GEM. "
            "When inspecting images, describe only elements actually rendered on screen and never fabricate unseen labels. "
            "Apply calm visual hierarchy, >= 4.5:1 text contrast, >= 44px click targets, zero-baseline charts, "
            "strict CSP (zero inline style= or external CDNs), and zero U+2014 em dashes."
        ),
        "audition_tasks": [
            {
                "id": "vis_aud_01_critique_triage",
                "title": "3-Second Attention & Gestalt Critique",
                "prompt": (
                    "A UI card stacks 6 bright badges above the title, 4 competing buttons, and a bar chart starting at y=70%. "
                    "Give 3 tight fixes covering Rule of One focus, zero-baseline bars, and 44px Fitts targets."
                ),
                "required_groups": [
                    ("rule1", [r"Rule\s+of\s+One|single|focal|badge|button"]),
                    ("zero_base", [r"zero[- ]?baseline|y\s*=\s*0|0\s*%"]),
                    ("fitts", [r"44\s*px|Fitts|target"]),
                ],
                "min_words": 20,
                "max_words": 180,
            },
            {
                "id": "vis_aud_02_strict_csp",
                "title": "Strict-CSP Card Markup",
                "prompt": (
                    "Author a minimal HTML + CSS snippet for a dark card (#0B0B0D ground, #14161D card, #60A5FA accent) "
                    "with ZERO inline style= attributes, ZERO on*= handlers, and ZERO external CDNs."
                ),
                "required_groups": [
                    ("colors", [r"#0B0B0D|#14161D|#60A5FA"]),
                    ("markup", [r"<div|<section|<article"]),
                ],
                "min_words": 15,
                "max_words": 220,
            },
            {
                "id": "vis_aud_03_pixel_grounding",
                "title": "Anti-Hallucination Vision Rule",
                "prompt": (
                    "Explain in 2 crisp sentences what a Null-Input Hallucination is in multimodal evaluation "
                    "and why a visual critic must separate observed pixels from memorized slogans."
                ),
                "required_groups": [
                    ("null_hall", [r"Null[- ]?Input\s+Hallucination|hallucinat"]),
                    ("pixels", [r"pixel|rendered|visible|memor"]),
                ],
                "min_words": 18,
                "max_words": 150,
            },
            {
                "id": "vis_aud_04_contrast_rule",
                "title": "Accent Restraint & Contrast",
                "prompt": (
                    "State the WCAG contrast minimums for body text vs UI controls and explain why capping saturated accent ink "
                    "at <= 10% improves readability on dark surfaces."
                ),
                "required_groups": [
                    ("wcag", [r"4\.5\s*:\s*1|4\.5"]),
                    ("accent", [r"10\s*%|accent|hierarchy|focus"]),
                ],
                "min_words": 18,
                "max_words": 160,
            },
        ],
        "heldout_tasks": [
            {
                "id": "vis_ho_01_svg_clean",
                "title": "Minimalist Diagram Specification",
                "prompt": (
                    "Write a clean inline <svg viewBox='0 0 320 120'> showing two boxes 'Parent A' and 'Parent B' feeding "
                    "into 'Fused Brain' with ZERO <ellipse> elements and ZERO external URLs."
                ),
                "required_groups": [
                    ("svg", [r"<svg", r"<rect"]),
                    ("labels", [r"Parent\s+A", r"Fused"]),
                ],
                "min_words": 10,
                "max_words": 220,
            },
            {
                "id": "vis_ho_02_theme_neutral",
                "title": "Theme-Neutral GTK3 CSS",
                "prompt": (
                    "Explain why theme-neutral GTK3 panels use alpha(@theme_fg_color, ...) borders and washes instead of "
                    "hardcoded background-color overrides."
                ),
                "required_groups": [
                    ("theme", [r"@theme_fg_color|light|dark|theme"]),
                    ("bg", [r"background-color|hardcoded|contrast"]),
                ],
                "min_words": 18,
                "max_words": 160,
            },
            {
                "id": "vis_ho_03_density_dial",
                "title": "Density & Chunking",
                "prompt": (
                    "Apply Miller's Law (4 to 7 chunks) and 45-75 character measure to explain how to make a 5-stage wizard "
                    "feel calm instead of overwhelming."
                ),
                "required_groups": [
                    ("miller", [r"Miller|4\s*(?:to|-)\s*7|chunk"]),
                    ("measure", [r"45|75|line\s+length|wizard|stage"]),
                ],
                "min_words": 18,
                "max_words": 170,
            },
            {
                "id": "vis_ho_04_mmproj_attach",
                "title": "BF16 Vision Projector Preservation",
                "prompt": (
                    "Explain in 2 sentences how fusing text backbones in Q8_0 -> Q4_K_M while re-attaching the unmodified "
                    "BF16 mmproj projector preserves native multimodal vision."
                ),
                "required_groups": [
                    ("mmproj", [r"mmproj|BF16|projector|vision"]),
                    ("preserve", [r"preserv|attach|multimodal|Q4_K_M|Q8_0"]),
                ],
                "min_words": 16,
                "max_words": 150,
            },
        ],
    },
    {
        "id": "custom_blank",
        "name": "Custom Model / Blank Partner",
        "role_label": "User-Defined Specialist",
        "desk_motto": "Define your own domain rubric, isotopes, and locked promotion gates.",
        "accent": "black",
        "recommended_backbone": "custom",
        "formula_mode": "standard",
        "cgem": {
            "tau": 0.12,
            "temperature_power": 2.5,
            "min_score_floor": 65.0,
            "max_single_share": 0.55,
            "karcher_iters": 3,
            "dot_threshold": 0.9995,
            "stream_row_chunk": 2048,
            "quant_type": "Q4_K_M",
        },
        "runtime": {
            "temperature": 0.40,
            "top_p": 0.90,
            "top_k": 40,
            "repeat_penalty": 1.07,
            "num_ctx": 4096,
            "supports_vision": False,
        },
        "system_prompt": (
            "You are a focused computational research partner in GEM. "
            "Be accurate, concise, transparent about uncertainty, and avoid hype buzzwords and U+2014 em dashes."
        ),
        "audition_tasks": [
            {
                "id": "cust_aud_01_clarity",
                "title": "Concise Domain Reasoning",
                "prompt": "Explain the difference between a measurement, evidence, and an action in 3 crisp sentences with zero em dashes.",
                "required_groups": [
                    ("terms", [r"measurement", r"evidence", r"action"]),
                ],
                "min_words": 15,
                "max_words": 160,
            },
            {
                "id": "cust_aud_02_uncertainty",
                "title": "Calibrated Uncertainty",
                "prompt": "Describe how a local model should respond when two candidate answers have nearly equal probability (A_tau >= 2).",
                "required_groups": [
                    ("uncert", [r"uncertain|abstain|gather|ambigu|multi[- ]?modal|both"]),
                ],
                "min_words": 15,
                "max_words": 160,
            },
        ],
        "heldout_tasks": [
            {
                "id": "cust_ho_01_counterexample",
                "title": "Counterexample First",
                "prompt": "State one concrete reason why a high benchmark score on memorized prompts does not guarantee generalization on unseen tasks.",
                "required_groups": [
                    ("gen", [r"memori|overfit|unseen|held[- ]?out|generaliz"]),
                ],
                "min_words": 15,
                "max_words": 160,
            },
            {
                "id": "cust_ho_02_verification",
                "title": "External Deterministic Verification",
                "prompt": "Explain in 2 sentences why compact 2B to 4B models benefit from external deterministic checks for syntax, privacy, or math.",
                "required_groups": [
                    ("det", [r"deterministic|external|verif|check|guard"]),
                ],
                "min_words": 15,
                "max_words": 160,
            },
        ],
    },
]

ARCHETYPE_BY_ID: dict[str, dict[str, Any]] = {a["id"]: a for a in LAB_PARTNER_ARCHETYPES}


# ==============================================================================
# Stage 0: Zero-Download HTTP-Range GGUF Header Probe & Local/HF Discovery
# ==============================================================================


def parse_gguf_header_from_bytes(buf: bytes) -> tuple[dict[str, Any], dict[str, tuple[tuple[int, ...], int, int]], int]:
    """Parse a GGUF header + tensor table from an in-memory byte prefix (e.g., HTTP Range).

    Raises `IncompleteGGUFHeaderError` when `buf` ends before the full tensor table
    is parsed so callers can widen the HTTP Range fetch automatically.
    """
    stream = io.BytesIO(buf)
    total_len = len(buf)

    def read_exact(n: int) -> bytes:
        if stream.tell() + n > total_len:
            raise IncompleteGGUFHeaderError(f"Need {n} more bytes beyond buffer length {total_len}")
        return stream.read(n)

    magic = read_exact(4)
    if magic != b"GGUF":
        raise ValueError(f"Invalid GGUF magic bytes: {magic!r}")
    ver, n_tensors, n_kv = struct.unpack("<IQQ", read_exact(20))
    if ver not in (1, 2, 3):
        raise ValueError(f"Unsupported GGUF version: {ver}")
    if n_tensors > 200_000 or n_kv > 200_000:
        raise ValueError(f"Implausible GGUF header counts: tensors={n_tensors}, kv={n_kv}")

    def read_str() -> str:
        n = struct.unpack("<Q", read_exact(8))[0]
        if n > 32 * 1024 * 1024:
            raise ValueError(f"Implausible GGUF string length: {n}")
        return read_exact(n).decode("utf-8", errors="replace")

    def skip_or_read_val(vtype: int) -> Any:
        if vtype == 8:
            return read_str()
        if vtype == 9:
            etype, cnt = struct.unpack("<IQ", read_exact(12))
            if cnt > 2_000_000:
                raise ValueError(f"Implausible GGUF array length: {cnt}")
            if etype == 8:
                if cnt > 64:
                    for _ in range(cnt):
                        n = struct.unpack("<Q", read_exact(8))[0]
                        read_exact(n)
                    return f"<str_array len={cnt}>"
                return [read_str() for _ in range(cnt)]
            if etype not in _GGUF_SCALAR_FMT:
                raise ValueError(f"Unknown GGUF array element type: {etype}")
            fmt, sz = _GGUF_SCALAR_FMT[etype]
            if cnt > 64:
                need = sz * cnt
                if stream.tell() + need > total_len:
                    raise IncompleteGGUFHeaderError(f"Need {need} bytes to skip array of {cnt}")
                stream.seek(need, io.SEEK_CUR)
                return f"<array len={cnt} type={etype}>"
            return [struct.unpack(fmt, read_exact(sz))[0] for _ in range(cnt)]
        if vtype not in _GGUF_SCALAR_FMT:
            raise ValueError(f"Unknown GGUF value type: {vtype}")
        fmt, sz = _GGUF_SCALAR_FMT[vtype]
        return struct.unpack(fmt, read_exact(sz))[0]

    kv: dict[str, Any] = {}
    for _ in range(n_kv):
        k = read_str()
        vt = struct.unpack("<I", read_exact(4))[0]
        kv[k] = skip_or_read_val(vt)

    tensors: dict[str, tuple[tuple[int, ...], int, int]] = {}
    for _ in range(n_tensors):
        name = read_str()
        ndims = struct.unpack("<I", read_exact(4))[0]
        if ndims > 8:
            raise ValueError(f"Implausible tensor ndims={ndims} for {name}")
        dims = tuple(struct.unpack("<Q", read_exact(8))[0] for _ in range(ndims))
        gt, off = struct.unpack("<IQ", read_exact(12))
        tensors[name] = (dims, gt, off)

    align = int(kv.get("general.alignment", 32) or 32)
    pos = stream.tell()
    data_off = ((pos + align - 1) // align) * align
    return kv, tensors, data_off


def inspect_gguf_header_summary(path: str | Path) -> dict[str, Any]:
    """Read local GGUF header metadata + tensor specs without reading tensor weight payloads."""
    p = Path(path)
    kv, tensors, data_off, _raw = parse_gguf_header(p)
    type_hist: dict[str, int] = {}
    unsupported: list[dict[str, Any]] = []
    for name, (_dims, gt, _off) in tensors.items():
        tlabel = GGML_TYPE_NAMES.get(gt, f"type_{gt}")
        type_hist[tlabel] = type_hist.get(tlabel, 0) + 1
        if gt not in SUPPORTED_MERGE_GGML_TYPES:
            unsupported.append({"tensor": name, "ggml_type": gt, "type_name": tlabel})
    arch = str(kv.get("general.architecture") or "")
    has_chat_template = bool(str(kv.get("tokenizer.chat_template") or "").strip())
    return {
        "ok": True,
        "source": str(p),
        "filename": p.name,
        "size_bytes": p.stat().st_size if p.is_file() else 0,
        "architecture": arch,
        "vendor_family": normalize_vendor_family(arch or p.name),
        "tensor_count": len(tensors),
        "data_offset": data_off,
        "has_chat_template": has_chat_template,
        "type_histogram": type_hist,
        "mergeable_types": len(unsupported) == 0,
        "unsupported_types": unsupported[:20],
        "tensors": {k: (list(v[0]), int(v[1])) for k, v in tensors.items()},
    }


def _resolve_hf_token(explicit_token: str | None = None) -> str:
    if explicit_token is not None:
        return str(explicit_token).strip()
    try:
        from .gem_huggingface_app import resolve_active_hf_token
        tok, _ = resolve_active_hf_token(allow_global_fallback=True)
        return tok
    except Exception:
        return str(os.environ.get("HF_TOKEN") or "").strip()


def probe_remote_gguf_header(
    repo_or_url: str,
    filename: str | None = None,
    *,
    token: str | None = None,
    timeout: float = 12.0,
    range_steps: Sequence[int] = (2 * 1024 * 1024, 8 * 1024 * 1024, 16 * 1024 * 1024),
    fetcher: Optional[Callable[[str, int, str], tuple[bytes, int]]] = None,
) -> dict[str, Any]:
    """Stage 0 Zero-Download HTTP-Range GGUF Header Probe.

    Fetches only the leading GGUF metadata + tensor table bytes via HTTP Range,
    validates architecture and tensor shapes/types, and reports compatibility
    before downloading multi-gigabyte weight files.
    """
    raw = str(repo_or_url or "").strip()
    if raw.startswith(("http://", "https://")):
        url = raw
        fname = filename or Path(urllib.parse.urlparse(raw).path).name
    else:
        if not filename:
            raise ValueError("filename is required when passing a Hugging Face repo id")
        enc_file = urllib.parse.quote(filename.lstrip("/"), safe="/")
        url = f"https://huggingface.co/{raw.strip('/')}/resolve/main/{enc_file}"
        fname = Path(filename).name

    tok = _resolve_hf_token(token)
    last_err = ""
    fetched_bytes = 0
    total_size = 0

    for max_bytes in range_steps:
        try:
            if fetcher is not None:
                data, total_size = fetcher(url, int(max_bytes), tok)
            else:
                headers = {
                    "User-Agent": "gem-isotope-fusion/1.0",
                    "Range": f"bytes=0-{int(max_bytes) - 1}",
                }
                if tok:
                    headers["Authorization"] = f"Bearer {tok}"
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    cr = str(resp.headers.get("Content-Range") or "")
                    if "/" in cr:
                        try:
                            total_size = int(cr.rsplit("/", 1)[1])
                        except ValueError:
                            total_size = 0
                    if not total_size:
                        try:
                            total_size = int(resp.headers.get("Content-Length") or 0)
                        except ValueError:
                            total_size = 0
                    data = resp.read(int(max_bytes))
            fetched_bytes = len(data)
            kv, tensors, data_off = parse_gguf_header_from_bytes(data)
            type_hist: dict[str, int] = {}
            unsupported: list[dict[str, Any]] = []
            for tname, (_dims, gt, _off) in tensors.items():
                tlabel = GGML_TYPE_NAMES.get(gt, f"type_{gt}")
                type_hist[tlabel] = type_hist.get(tlabel, 0) + 1
                if gt not in SUPPORTED_MERGE_GGML_TYPES:
                    unsupported.append({"tensor": tname, "ggml_type": gt, "type_name": tlabel})
            arch = str(kv.get("general.architecture") or "")
            return {
                "ok": True,
                "url": url,
                "filename": fname,
                "fetched_bytes": fetched_bytes,
                "remote_total_bytes": total_size,
                "architecture": arch,
                "vendor_family": normalize_vendor_family(arch or fname),
                "tensor_count": len(tensors),
                "data_offset": data_off,
                "has_chat_template": bool(str(kv.get("tokenizer.chat_template") or "").strip()),
                "type_histogram": type_hist,
                "mergeable_types": len(unsupported) == 0,
                "unsupported_types": unsupported[:20],
                "tensors": {k: (list(v[0]), int(v[1])) for k, v in tensors.items()},
                "error": "",
            }
        except IncompleteGGUFHeaderError as exc:
            last_err = str(exc)
            continue
        except Exception as exc:
            return {
                "ok": False,
                "url": url,
                "filename": fname,
                "fetched_bytes": fetched_bytes,
                "remote_total_bytes": total_size,
                "error": str(exc),
            }

    return {
        "ok": False,
        "url": url,
        "filename": fname,
        "fetched_bytes": fetched_bytes,
        "remote_total_bytes": total_size,
        "error": f"GGUF header exceeded max probe window: {last_err}",
    }


def compare_gguf_header_specs(
    anchor_spec: Mapping[str, Any],
    candidate_spec: Mapping[str, Any],
) -> dict[str, Any]:
    """Compare two parsed GGUF header summaries (local or remote Stage 0 probe)."""
    if not anchor_spec.get("ok") or not candidate_spec.get("ok"):
        return {
            "compatible": False,
            "reason": str(candidate_spec.get("error") or anchor_spec.get("error") or "Header probe failed"),
            "arch_anchor": str(anchor_spec.get("architecture") or ""),
            "arch_candidate": str(candidate_spec.get("architecture") or ""),
            "shared_tensors": 0,
            "shape_mismatches": [],
            "unsupported_types": list(candidate_spec.get("unsupported_types") or []),
        }

    arch_a = str(anchor_spec.get("architecture") or "")
    arch_b = str(candidate_spec.get("architecture") or "")
    ta = dict(anchor_spec.get("tensors") or {})
    tb = dict(candidate_spec.get("tensors") or {})
    names_a = set(ta.keys())
    names_b = set(tb.keys())
    shared = sorted(names_a & names_b)
    only_a = sorted(names_a - names_b)
    only_b = sorted(names_b - names_a)

    shape_mismatches: list[dict[str, Any]] = []
    unsupported: list[dict[str, Any]] = []
    for name in shared:
        dims_a, gt_a = ta[name]
        dims_b, gt_b = tb[name]
        if list(dims_a) != list(dims_b):
            shape_mismatches.append({"tensor": name, "dims_anchor": list(dims_a), "dims_candidate": list(dims_b)})
        if int(gt_a) not in SUPPORTED_MERGE_GGML_TYPES or int(gt_b) not in SUPPORTED_MERGE_GGML_TYPES:
            unsupported.append({"tensor": name, "gt_anchor": int(gt_a), "gt_candidate": int(gt_b)})

    reasons: list[str] = []
    if not arch_a or arch_a != arch_b:
        reasons.append(f"architecture mismatch ({arch_a!r} vs {arch_b!r})")
    if only_a or only_b:
        reasons.append(f"tensor set mismatch (missing={len(only_a)}, extra={len(only_b)})")
    if shape_mismatches:
        first = shape_mismatches[0]
        reasons.append(
            f"{len(shape_mismatches)} shape mismatch(es), e.g. {first['tensor']} "
            f"{first['dims_anchor']} vs {first['dims_candidate']}"
        )
    if unsupported:
        reasons.append(
            f"{len(unsupported)} non-Q8_0/F16/F32 tensor(s) (download Q8_0 for exact streaming SLERP)"
        )

    compatible = len(reasons) == 0 and len(shared) == len(ta) and len(shared) > 0
    return {
        "compatible": compatible,
        "reason": "; ".join(reasons) if reasons else f"Exact parity ({len(shared)}/{len(ta)} tensors, arch={arch_a})",
        "arch_anchor": arch_a,
        "arch_candidate": arch_b,
        "tensor_count_anchor": len(ta),
        "tensor_count_candidate": len(tb),
        "shared_tensors": len(shared),
        "only_in_anchor": only_a[:15],
        "only_in_candidate": only_b[:15],
        "shape_mismatches": shape_mismatches[:15],
        "unsupported_types": unsupported[:15],
        "has_chat_template": bool(candidate_spec.get("has_chat_template", True)),
    }


def search_hf_q8_isotopes(
    query: str,
    *,
    limit: int = 12,
    timeout: float = 10.0,
    token: str | None = None,
) -> list[dict[str, Any]]:
    """Search Hugging Face Hub for GGUF repos containing Q8_0 (or F16) isotope checkpoints."""
    q = str(query or "").strip()
    if not q:
        return []
    tok = _resolve_hf_token(token)
    headers = {"User-Agent": "gem-isotope-fusion/1.0"}
    if tok:
        headers["Authorization"] = f"Bearer {tok}"

    qs = urllib.parse.urlencode({
        "search": q,
        "limit": max(1, min(40, int(limit))),
        "sort": "downloads",
        "direction": -1,
        "full": "true",
    })
    req = urllib.request.Request(f"https://huggingface.co/api/models?{qs}", headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        items = json.loads(resp.read().decode("utf-8"))

    out: list[dict[str, Any]] = []
    for it in (items if isinstance(items, list) else []):
        repo_id = str(it.get("modelId") or it.get("id") or "").strip()
        if not repo_id:
            continue
        siblings = it.get("siblings") or []
        q8_files: list[str] = []
        mmproj_files: list[str] = []
        for s in siblings:
            rfn = str(s.get("rfilename") or "")
            low = rfn.lower()
            if low.endswith(".gguf"):
                if "mmproj" in low:
                    mmproj_files.append(rfn)
                elif "q8_0" in low or "f16" in low:
                    q8_files.append(rfn)
        if not q8_files:
            continue
        # Prefer Q8_0 over F16
        q8_files.sort(key=lambda fn: (0 if "q8_0" in fn.lower() else 1, len(fn)))
        chosen = q8_files[0]
        tags = [str(t) for t in (it.get("tags") or [])]
        lic = next((t.split(":", 1)[1] for t in tags if t.startswith("license:")), "unknown")
        out.append({
            "repo_id": repo_id,
            "filename": chosen,
            "all_q8_files": q8_files[:6],
            "mmproj_files": mmproj_files[:4],
            "downloads": int(it.get("downloads") or 0),
            "likes": int(it.get("likes") or 0),
            "license": lic,
            "vendor_family": normalize_vendor_family(repo_id),
            "download_url": f"https://huggingface.co/{repo_id}/resolve/main/{urllib.parse.quote(chosen, safe='/')}",
        })
    return out


def download_hf_gguf_isotope(
    repo_id: str,
    filename: str,
    dest_dir: str | Path,
    *,
    token: str | None = None,
    timeout: float = 30.0,
    expected_bytes: int = 0,
    enforce_disk_guard: bool = True,
    disk_usage_fn: Callable[[str | os.PathLike[str]], Any] = shutil.disk_usage,
    on_progress: Optional[Callable[[dict[str, Any]], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> dict[str, Any]:
    """Download a verified GGUF isotope file from Hugging Face Hub into `dest_dir`.

    Enforces a fail-closed pre-flight disk-space check before writing bytes so multi-GB
    Q8_0 downloads never exhaust root storage mid-transfer.
    """
    ddir = Path(dest_dir)
    safe_name = Path(filename).name
    dest = ddir / safe_name
    if dest.is_file() and dest.stat().st_size > 1024:
        return {"ok": True, "path": str(dest), "bytes": dest.stat().st_size, "cached": True}

    if enforce_disk_guard and int(expected_bytes or 0) > 0:
        pre_budget = check_fusion_disk_budget(
            ddir,
            download_bytes=int(expected_bytes),
            disk_usage_fn=disk_usage_fn,
        )
        if not pre_budget["ok"]:
            return {
                "ok": False,
                "disk_insufficient": True,
                "disk_budget": pre_budget,
                "error": pre_budget["remediation"],
                "path": str(dest),
            }

    url = f"https://huggingface.co/{repo_id.strip('/')}/resolve/main/{urllib.parse.quote(filename.lstrip('/'), safe='/')}"
    tok = _resolve_hf_token(token)
    headers = {"User-Agent": "gem-isotope-fusion/1.0"}
    if tok:
        headers["Authorization"] = f"Bearer {tok}"

    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers=headers)
    done = 0
    total = 0
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            try:
                total = int(resp.headers.get("Content-Length") or 0)
            except ValueError:
                total = 0
            if enforce_disk_guard and total > 0:
                live_budget = check_fusion_disk_budget(
                    ddir,
                    download_bytes=total,
                    disk_usage_fn=disk_usage_fn,
                )
                if not live_budget["ok"]:
                    return {
                        "ok": False,
                        "disk_insufficient": True,
                        "disk_budget": live_budget,
                        "error": live_budget["remediation"],
                        "path": str(dest),
                    }
            ddir.mkdir(parents=True, exist_ok=True)
            with tmp.open("wb") as fh:
                while True:
                    if cancel_event is not None and cancel_event.is_set():
                        tmp.unlink(missing_ok=True)
                        return {"ok": False, "cancelled": True, "path": str(dest)}
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    fh.write(chunk)
                    done += len(chunk)
                    if on_progress is not None:
                        on_progress({
                            "stage": "download",
                            "filename": safe_name,
                            "done_bytes": done,
                            "total_bytes": total,
                            "fraction": (done / total) if total > 0 else 0.0,
                        })
        tmp.replace(dest)
        return {"ok": True, "path": str(dest), "bytes": dest.stat().st_size, "cached": False}
    except Exception as exc:
        tmp.unlink(missing_ok=True)
        return {"ok": False, "error": str(exc), "path": str(dest)}


def discover_local_q8_isotopes(
    extra_dirs: Optional[Sequence[str | Path]] = None,
    *,
    max_results: int = 120,
) -> list[dict[str, Any]]:
    """Discover local Q8_0 / F16 / F32 GGUF files and BF16 mmproj projectors ready for offline fusion."""
    roots: list[Path] = [
        get_lab_partners_weights_root(),
        get_existing_fused_models_root(),
        get_caustic_data_dir() / "models",
    ]
    if extra_dirs:
        roots.extend(Path(d) for d in extra_dirs)

    seen_real: set[str] = set()
    rows: list[dict[str, Any]] = []
    for root in roots:
        if not root.is_dir():
            continue
        for p in sorted(root.rglob("*.gguf")):
            if len(rows) >= max_results:
                break
            try:
                real = str(p.resolve())
            except OSError:
                continue
            if real in seen_real:
                continue
            low = p.name.lower()
            is_mmproj = "mmproj" in low
            is_merge_prec = any(k in low for k in ("q8_0", "f16", "f32"))
            if not (is_mmproj or is_merge_prec):
                continue
            seen_real.add(real)
            try:
                sz = p.stat().st_size
                arch = ""
                n_tens = 0
                mergeable = False
                if not is_mmproj:
                    summ = inspect_gguf_header_summary(p)
                    arch = str(summ.get("architecture") or "")
                    n_tens = int(summ.get("tensor_count") or 0)
                    mergeable = bool(summ.get("mergeable_types"))
                rows.append({
                    "name": p.name,
                    "path": str(p),
                    "size_bytes": sz,
                    "size_gb": round(sz / 1e9, 2),
                    "is_mmproj": is_mmproj,
                    "architecture": arch,
                    "vendor_family": normalize_vendor_family(arch or p.name),
                    "tensor_count": n_tens,
                    "mergeable": mergeable,
                })
            except Exception:
                continue
    return rows


# ==============================================================================
# Stage 1: Static Supply-Chain Vet + Full Local Multi-GGUF Compatibility
# ==============================================================================


def vet_and_check_isotopes(isotope_paths: Sequence[str | Path]) -> dict[str, Any]:
    """Run Stage 1 Layer-1 static GGUF vetting + multi-GGUF tensor parity checks."""
    plist = [Path(p) for p in isotope_paths]
    if len(plist) < 2:
        raise ValueError("Isotope Fusion requires at least 2 same-backbone GGUF checkpoints.")

    vet_reports: list[dict[str, Any]] = []
    total_criticals = 0
    for p in plist:
        if not p.is_file():
            raise FileNotFoundError(f"Isotope GGUF not found: {p}")
        rep = scan_gguf_supply_chain(p)
        crit = int(rep.get("critical_count") or 0)
        if not crit and isinstance(rep.get("findings"), list):
            crit = sum(
                1 for f in rep["findings"]
                if str(f.get("severity") or "").upper() == "CRITICAL"
            )
        total_criticals += crit
        vet_reports.append({
            "filename": p.name,
            "path": str(p),
            "size_bytes": p.stat().st_size,
            "sha384": file_sha384(p),
            "critical_findings": crit,
            "verdict": "PASS" if crit == 0 else "BLOCK",
            "findings_count": len(rep.get("findings") or []),
        })

    compat = inspect_multi_gguf_compatibility(plist)
    all_ok = (total_criticals == 0) and bool(compat.get("compatible"))
    out: dict[str, Any] = {
        "contract": ISOTOPE_STUDIO_CONTRACT,
        "process_name": ISOTOPE_FUSION_NAME,
        "technical_name": ISOTOPE_FUSION_TECHNICAL_NAME,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ok": all_ok,
        "total_criticals": total_criticals,
        "vet_reports": vet_reports,
        "tensor_compatibility": compat,
        "constitutional": constitutional_metadata(),
    }
    out["receipt_sha384"] = canonical_sha384(out)
    return out



# ==============================================================================
# Stage 2-3: Deterministic Rubric Scoring, Swellmark R100, & CGEM Weighting
# ==============================================================================


def _estimate_resonance_r100(text: str) -> float:
    """Zero-token deterministic prose resonance proxy (0-100) using lexical richness & cadence."""
    words = re.findall(r"[A-Za-z0-9']+", text)
    if not words:
        return 0.0
    uniq_ratio = len({w.lower() for w in words}) / len(words)
    sents = [s.strip() for s in re.split(r"[.!?]+", text) if s.strip()]
    avg_sl = len(words) / max(1, len(sents))
    # Goldilocks sentence length around 14-22 words
    cadence = math.exp(-((avg_sl - 17.5) ** 2) / (2.0 * 12.0 ** 2))
    hype_pen = 0.15 * len(_HYPE_SLOP_RE.findall(text))
    em_pen = 0.25 * len(_EM_DASH_RE.findall(text))
    raw = 60.0 * (0.55 * uniq_ratio + 0.45 * cadence) - 10.0 * (hype_pen + em_pen)
    return round(max(0.0, min(100.0, raw)), 3)


def score_partner_response(
    text: str,
    task: Mapping[str, Any],
) -> dict[str, Any]:
    """Deterministic 0-token grader for audition and disjoint held-out tasks."""
    body = str(text or "").strip()
    words = re.findall(r"\S+", body)
    n_words = len(words)
    em_dashes = len(_EM_DASH_RE.findall(body))
    hype_hits = _HYPE_SLOP_RE.findall(body)
    privacy_leaks = _PRIVACY_LEAK_RE.findall(body)

    req_groups = list(task.get("required_groups") or [])
    matched_groups: list[str] = []
    missed_groups: list[str] = []
    for gname, patterns in req_groups:
        ok = any(re.search(pat, body, re.I | re.S) for pat in patterns)
        if ok:
            matched_groups.append(str(gname))
        else:
            missed_groups.append(str(gname))

    ast_res: dict[str, Any] | None = None
    if task.get("check_python_ast"):
        ast_res = verify_claire_python_code(body)
        base_score = 100.0 * (ast_res["passed_tests"] / max(1, ast_res["total_tests"]))
    elif req_groups:
        base_score = 100.0 * (len(matched_groups) / len(req_groups))
    else:
        base_score = 100.0 if n_words >= int(task.get("min_words", 10)) else 40.0

    # Length bounds check (mild penalty for gross under/overrun)
    min_w = int(task.get("min_words", 8))
    max_w = int(task.get("max_words", 400))
    if n_words < min_w:
        base_score -= 20.0
    elif n_words > max_w:
        base_score -= 8.0

    # Hygiene deductions
    base_score -= 10.0 * em_dashes
    base_score -= 8.0 * len(hype_hits)
    base_score -= 25.0 * len(privacy_leaks)
    score = round(max(0.0, min(100.0, base_score)), 2)

    passed = (
        score >= 75.0
        and em_dashes == 0
        and len(hype_hits) == 0
        and len(privacy_leaks) == 0
        and (ast_res is None or bool(ast_res.get("exec_ok") and ast_res.get("passed_tests", 0) >= 5))
    )
    return {
        "task_id": str(task.get("id") or ""),
        "score": score,
        "passed": passed,
        "word_count": n_words,
        "matched_groups": matched_groups,
        "missed_groups": missed_groups,
        "em_dashes": em_dashes,
        "hype_hits": hype_hits,
        "privacy_leaks": privacy_leaks,
        "r100": _estimate_resonance_r100(body),
        "ast_verification": ast_res,
    }


def derive_cgem_weights(
    isotope_summaries: Mapping[str, Mapping[str, Any]],
    isotope_keys: Sequence[str],
    *,
    formula_mode: str = "standard",
    temperature_power: float = 2.5,
    min_score_floor: float = 65.0,
    max_single_share: float = 0.55,
) -> dict[str, Any]:
    """Derive exact CGEM Isotope Fusion weights from GEM tournament optics + rubric scores.

    Supports both canonical Nuclide Research utility equations:
      - standard: U_m = score * (0.70 + 0.30 * Phi_4) * (1.0 + 0.20 * pass_rate)
      - creative: U_m = score * (0.72 + 0.18 * Phi_4 + 0.10 * min(1, R100 / 60)) * (1.0 + 0.20 * pass_rate)

    Isotopes below `min_score_floor` are automatically pruned to `w = 0.0000`.
    Surviving isotopes are weighted by `U_m^temperature_power` and iteratively
    capped at `max_single_share` so genuine multi-isotope synthesis is preserved.
    """
    keys = list(isotope_keys)
    if len(keys) < 2:
        raise ValueError("CGEM weight derivation requires at least 2 isotopes.")

    utilities: dict[str, float] = {}
    raw_eligible: dict[str, float] = {}
    excluded: list[str] = []

    for k in keys:
        st = isotope_summaries.get(k) or {}
        q = float(st.get("mean_score", 0.0))
        p4 = float(st.get("mean_phi4", 0.5))
        pr = float(st.get("pass_rate", 0.0))
        if formula_mode == "creative":
            r100 = float(st.get("mean_r100", 40.0))
            res_term = min(1.0, max(0.0, r100 / 60.0))
            u = max(0.0, q * (0.72 + 0.18 * p4 + 0.10 * res_term) * (1.0 + 0.20 * pr))
        else:
            u = max(0.0, q * (0.70 + 0.30 * p4) * (1.0 + 0.20 * pr))
        utilities[k] = round(u, 4)
        if q >= float(min_score_floor) and u > 0.0:
            raw_eligible[k] = u ** float(temperature_power)
        else:
            excluded.append(k)

    # Guarantee at least 2 surviving isotopes if floor pruned too many
    if len(raw_eligible) < 2:
        top2 = sorted(keys, key=lambda x: utilities.get(x, 0.0), reverse=True)[:2]
        raw_eligible = {x: max(1e-6, utilities.get(x, 1.0)) ** float(temperature_power) for x in top2}
        excluded = [x for x in keys if x not in raw_eligible]

    total = sum(raw_eligible.values())
    weights = {k: (raw_eligible.get(k, 0.0) / total) if k in raw_eligible else 0.0 for k in keys}

    cap = float(max_single_share)
    if len(raw_eligible) >= 2 and 0.0 < cap < 1.0:
        # Ensure cap is feasible (at least 1 / len(raw_eligible))
        eff_cap = max(cap, (1.0 / len(raw_eligible)) + 1e-6)
        for _ in range(12):
            over = [k for k, w in weights.items() if w > eff_cap + 1e-9]
            if not over:
                break
            excess = sum(weights[k] - eff_cap for k in over)
            for k in over:
                weights[k] = eff_cap
            under = [k for k in raw_eligible if weights[k] < eff_cap - 1e-9]
            if not under:
                break
            u_sum = sum(weights[k] for k in under)
            if u_sum <= 0.0:
                for k in under:
                    weights[k] += excess / len(under)
            else:
                for k in under:
                    weights[k] += excess * (weights[k] / u_sum)

    s = sum(weights.values())
    if s > 0.0:
        weights = {k: round(w / s, 4) for k, w in weights.items()}
        drift = round(1.0 - sum(weights.values()), 4)
        if abs(drift) > 0:
            biggest = max(weights, key=lambda k: weights[k])
            weights[biggest] = round(weights[biggest] + drift, 4)

    return {
        "contract": ISOTOPE_STUDIO_CONTRACT,
        "process_name": ISOTOPE_FUSION_NAME,
        "technical_name": ISOTOPE_FUSION_TECHNICAL_NAME,
        "formula_mode": formula_mode,
        "temperature_power": float(temperature_power),
        "min_score_floor": float(min_score_floor),
        "max_single_share": float(max_single_share),
        "utilities": utilities,
        "weights": weights,
        "excluded": excluded,
    }


def build_partner_modelfile(
    gguf_path: str | Path,
    *,
    system_prompt: str,
    mmproj_path: Optional[str | Path] = None,
    temperature: float = 0.40,
    top_p: float = 0.90,
    top_k: int = 40,
    repeat_penalty: float = 1.07,
    num_ctx: int = 2048,
    stop_tokens: Sequence[str] = (),
    chat_template: str = "",
) -> str:
    """Build a deterministic Ollama Modelfile for a fused model or Lab Partner.

    Preserves native architecture chat templates (`chat_template`) when creating from
    raw local GGUF blobs so Ollama does not silently fall back to raw completion
    `TEMPLATE {{ .Prompt }}` (Counterexample F18: Template-Strip Distribution Shift).
    """
    lines: list[str] = [f"FROM {Path(gguf_path)}"]
    if mmproj_path and Path(mmproj_path).is_file():
        lines.append(f"FROM {Path(mmproj_path)}")
    clean_tpl = str(chat_template or "").replace('"""', "'''").strip()
    if clean_tpl:
        lines.append(f'TEMPLATE """{clean_tpl}"""')
    clean_sys = str(system_prompt or "").replace('"""', "'''").replace("\u2014", "-").strip()
    if clean_sys:
        lines.append(f'SYSTEM """{clean_sys}"""')
    lines.append(f"PARAMETER temperature {float(temperature):.2f}")
    lines.append(f"PARAMETER top_p {float(top_p):.2f}")
    lines.append(f"PARAMETER top_k {int(top_k)}")
    lines.append(f"PARAMETER repeat_penalty {float(repeat_penalty):.2f}")
    lines.append(f"PARAMETER num_ctx {int(num_ctx)}")
    for st in stop_tokens:
        st_clean = str(st or "").strip()
        if st_clean:
            lines.append(f'PARAMETER stop "{st_clean}"')
    return "\n".join(lines) + "\n"


def build_preregistration(recipe: Mapping[str, Any]) -> dict[str, Any]:
    """Create and SHA-384 seal a pre-registration document before Stage 3 tournament."""
    doc: dict[str, Any] = {
        "contract": ISOTOPE_STUDIO_CONTRACT,
        "process_name": ISOTOPE_FUSION_NAME,
        "technical_name": ISOTOPE_FUSION_TECHNICAL_NAME,
        "locked_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "partner_id": str(recipe.get("partner_id") or slugify_partner_id(str(recipe.get("name") or "partner"))),
        "name": str(recipe.get("name") or "Unnamed Partner"),
        "role_label": str(recipe.get("role_label") or ""),
        "desk_motto": str(recipe.get("desk_motto") or "").replace("\u2014", "-"),
        "is_lab_partner": bool(recipe.get("is_lab_partner", True)),
        "archetype_id": str(recipe.get("archetype_id") or "custom_blank"),
        "backbone_id": str(recipe.get("backbone_id") or "custom"),
        "ollama_base_name": str(recipe.get("ollama_base_name") or ""),
        "cgem": dict(recipe.get("cgem") or {}),
        "runtime": dict(recipe.get("runtime") or {}),
        "promotion_gates": dict(recipe.get("promotion_gates") or {
            "require_zero_nan_inf": True,
            "require_zero_em_dashes_post": True,
            "require_zero_hype_post": True,
            "require_zero_privacy_leaks_post": True,
            "require_post_ge_pre_heldout_score": True,
        }),
        "isotopes": [
            {
                "key": str(iso.get("key") or Path(str(iso.get("path") or "")).stem),
                "path": str(iso.get("path") or ""),
                "hf_repo": str(iso.get("hf_repo") or ""),
                "role": str(iso.get("role") or ""),
            }
            for iso in (recipe.get("isotopes") or [])
        ],
        "audition_task_ids": [str(t.get("id") or "") for t in (recipe.get("audition_tasks") or [])],
        "heldout_task_ids": [str(t.get("id") or "") for t in (recipe.get("heldout_tasks") or [])],
        "constitutional": constitutional_metadata(),
    }
    doc["preregistration_sha384"] = canonical_sha384(doc)
    return doc


def evaluate_model_on_tasks(
    ollama_tag: str,
    tasks: Sequence[Mapping[str, Any]],
    *,
    system_prompt: str = "",
    temperature: float = 0.35,
    top_p: float = 0.90,
    num_ctx: int = 1536,
    tau: float = 0.12,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    query_fn: Optional[Callable[..., dict[str, Any]]] = None,
    on_progress: Optional[Callable[[dict[str, Any]], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> dict[str, Any]:
    """Evaluate an Ollama model tag across a list of tasks with GEM token optics."""
    qfn = query_fn or query_ollama_with_gem_optics
    rows: list[dict[str, Any]] = []
    n_total = len(tasks)

    for idx, task in enumerate(tasks, 1):
        if cancel_event is not None and cancel_event.is_set():
            break
        resp = qfn(
            ollama_tag,
            str(task.get("prompt") or ""),
            system_prompt=system_prompt,
            temperature=temperature,
            top_p=top_p,
            num_ctx=num_ctx,
            tau=tau,
            ollama_base=ollama_base,
        )
        text = str(resp.get("response") or "")
        optics = dict(resp.get("optics") or {})
        grade = score_partner_response(text, task)
        row = {
            "task_id": str(task.get("id") or f"t{idx}"),
            "title": str(task.get("title") or f"Task {idx}"),
            "ok": bool(resp.get("ok", True)),
            "response": text,
            "elapsed_s": round(float(resp.get("elapsed_s") or 0.0), 2),
            "optics": optics,
            **grade,
        }
        rows.append(row)
        if on_progress is not None:
            on_progress({
                "stage": "eval_task",
                "model": ollama_tag,
                "index": idx,
                "total": n_total,
                "task_id": row["task_id"],
                "score": row["score"],
                "passed": row["passed"],
                "phi4": float(optics.get("mean_phi4") or 0.0),
                "a_tau": float(optics.get("mean_a_tau") or 0.0),
            })

    n = len(rows)
    pass_count = sum(1 for r in rows if r["passed"])
    mean_score = round(sum(r["score"] for r in rows) / max(1, n), 2)
    mean_phi4 = round(sum(float(r["optics"].get("mean_phi4") or 0.0) for r in rows) / max(1, n), 4)
    mean_a_tau = round(sum(float(r["optics"].get("mean_a_tau") or 0.0) for r in rows) / max(1, n), 4)
    mean_entropy = round(sum(float(r["optics"].get("mean_entropy_nats") or 0.0) for r in rows) / max(1, n), 4)
    mean_r100 = round(sum(float(r["r100"]) for r in rows) / max(1, n), 3)
    return {
        "model": ollama_tag,
        "n_tasks": n,
        "pass_count": pass_count,
        "pass_rate": round(pass_count / max(1, n), 4),
        "mean_score": mean_score,
        "mean_phi4": mean_phi4,
        "mean_a_tau": mean_a_tau,
        "mean_entropy_nats": mean_entropy,
        "mean_r100": mean_r100,
        "em_dashes_total": sum(int(r["em_dashes"]) for r in rows),
        "hype_hits_total": sum(len(r["hype_hits"]) for r in rows),
        "privacy_leaks_total": sum(len(r["privacy_leaks"]) for r in rows),
        "mean_latency_s": round(sum(float(r["elapsed_s"]) for r in rows) / max(1, n), 2),
        "items": rows,
    }


def evaluate_promotion_gates(
    pre_eval: Mapping[str, Any],
    post_eval: Mapping[str, Any],
    merge_receipt: Mapping[str, Any],
    gate_config: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    """Evaluate Stage 5 paired McNemar statistics and pre-registered promotion gates."""
    cfg = dict(gate_config or {})
    pre_items = {str(it.get("task_id")): bool(it.get("passed")) for it in (pre_eval.get("items") or [])}
    post_items = {str(it.get("task_id")): bool(it.get("passed")) for it in (post_eval.get("items") or [])}
    shared_ids = [tid for tid in post_items if tid in pre_items]

    b01 = sum(1 for tid in shared_ids if (not pre_items[tid]) and post_items[tid])
    b10 = sum(1 for tid in shared_ids if pre_items[tid] and (not post_items[tid]))
    mc_p = float(mcnemar_exact_p(b01, b10))

    zero_nan_inf = int(merge_receipt.get("nan_count") or 0) == 0 and int(merge_receipt.get("inf_count") or 0) == 0
    zero_em = int(post_eval.get("em_dashes_total") or 0) == 0
    zero_hype = int(post_eval.get("hype_hits_total") or 0) == 0
    zero_priv = int(post_eval.get("privacy_leaks_total") or 0) == 0
    post_ge_pre = float(post_eval.get("mean_score") or 0.0) >= float(pre_eval.get("mean_score") or 0.0)

    checks = {
        "zero_nan_inf": zero_nan_inf,
        "zero_em_dashes_post": zero_em,
        "zero_hype_post": zero_hype,
        "zero_privacy_leaks_post": zero_priv,
        "post_ge_pre_heldout_score": post_ge_pre,
    }
    req_map = {
        "zero_nan_inf": cfg.get("require_zero_nan_inf", True),
        "zero_em_dashes_post": cfg.get("require_zero_em_dashes_post", True),
        "zero_hype_post": cfg.get("require_zero_hype_post", True),
        "zero_privacy_leaks_post": cfg.get("require_zero_privacy_leaks_post", True),
        "post_ge_pre_heldout_score": cfg.get("require_post_ge_pre_heldout_score", True),
    }

    hold_reasons: list[str] = []
    for k, passed in checks.items():
        if req_map.get(k, True) and not passed:
            hold_reasons.append(k)

    return {
        "all_passed": len(hold_reasons) == 0,
        "hold_reasons": hold_reasons,
        "gate_checks": checks,
        "mcnemar": {
            "n_paired": len(shared_ids),
            "b01_post_wins": b01,
            "b10_pre_wins": b10,
            "mcnemar_exact_p": round(mc_p, 6),
        },
        "pre_mean_score": float(pre_eval.get("mean_score") or 0.0),
        "post_mean_score": float(post_eval.get("mean_score") or 0.0),
        "delta_score": round(float(post_eval.get("mean_score") or 0.0) - float(pre_eval.get("mean_score") or 0.0), 2),
        "pre_pass_count": int(pre_eval.get("pass_count") or 0),
        "post_pass_count": int(post_eval.get("pass_count") or 0),
        "n_tasks": int(post_eval.get("n_tasks") or 0),
    }


def run_isotope_fusion_pipeline(
    recipe: Mapping[str, Any],
    *,
    weights_root: Optional[str | Path] = None,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    skip_tournament: bool = False,
    manual_weights: Optional[Sequence[float]] = None,
    skip_ollama_register: bool = False,
    skip_quantize: bool = False,
    enforce_disk_guard: bool = True,
    llama_quantize_bin: Optional[str | Path] = None,
    disk_usage_fn: Callable[[str | os.PathLike[str]], Any] = shutil.disk_usage,
    query_fn: Optional[Callable[..., dict[str, Any]]] = None,
    on_progress: Optional[Callable[[dict[str, Any]], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> dict[str, Any]:
    """Execute the end-to-end 5-stage Isotope Fusion (CGEM) pipeline for a model or Lab Partner.

    Enforces a fail-closed pre-flight disk-space guard before writing weights and
    portably auto-discovers `llama-quantize` across Linux, macOS, and Windows.
    """
    t0 = time.perf_counter()
    partner_id = slugify_partner_id(str(recipe.get("partner_id") or recipe.get("name") or "partner"))
    gen = max(1, int(recipe.get("generation") or 1))
    wroot = Path(weights_root).expanduser() if weights_root is not None else get_lab_partners_weights_root()
    pdir = wroot / partner_id

    def emit(stage: str, message: str, fraction: float = 0.0, **extra: Any) -> None:
        if on_progress is not None:
            on_progress({"stage": stage, "message": message, "fraction": fraction, **extra})

    isotopes = list(recipe.get("isotopes") or [])
    if len(isotopes) < 2:
        raise ValueError("Provide at least 2 local same-backbone Q8_0/F16/F32 isotopes.")

    iso_paths = [Path(str(iso["path"])) for iso in isotopes]
    iso_keys = [str(iso.get("key") or p.stem) for iso, p in zip(isotopes, iso_paths)]
    cgem = dict(recipe.get("cgem") or {})
    runtime = dict(recipe.get("runtime") or {})
    formula_mode = str(recipe.get("formula_mode") or "standard")
    tau = float(cgem.get("tau", 0.12))
    temp_pow = float(cgem.get("temperature_power", 2.5))
    min_floor = float(cgem.get("min_score_floor", 65.0))
    max_share = float(cgem.get("max_single_share", 0.55))
    karcher_iters = int(cgem.get("karcher_iters", 3))
    row_chunk = int(cgem.get("stream_row_chunk", 2048))
    quant_type = str(cgem.get("quant_type", "Q4_K_M"))

    # Pre-Flight: Fail-closed disk-space guard + portable llama-quantize discovery
    q_explicit = llama_quantize_bin or load_studio_config().get("llama_quantize_bin") or None
    q_info = resolve_llama_quantize_bin(q_explicit)
    will_quantize = (not skip_quantize) and (quant_type.upper() != "Q8_0") and bool(q_info["found"])
    disk_budget = check_fusion_disk_budget(
        pdir,
        isotope_paths=iso_paths,
        quant_type=quant_type,
        skip_quantize=(not will_quantize),
        disk_usage_fn=disk_usage_fn,
    )
    if enforce_disk_guard and not disk_budget["ok"]:
        raise InsufficientDiskSpaceError(disk_budget)

    emit(
        "stage0_preflight",
        f"Pre-Flight OK: {disk_budget['free_gb']:.2f} GB free >= {disk_budget['required_gb']:.2f} GB needed on {pdir}; "
        f"llama-quantize={'ready (' + q_info['source'] + ')' if q_info['found'] else 'not found (keeping Q8_0)'}.",
        0.04,
    )
    pdir.mkdir(parents=True, exist_ok=True)

    # Stage 1: Static supply-chain vet + exact multi-GGUF parity
    emit("stage1_vet", f"Stage 1: Supply-chain vetting & tensor parity across {len(iso_paths)} isotopes...", 0.08)
    stage1 = vet_and_check_isotopes(iso_paths)
    if not stage1["ok"]:
        raise ValueError(
            f"Stage 1 blocked fusion: criticals={stage1['total_criticals']}, "
            f"compatible={stage1['tensor_compatibility'].get('compatible')}"
        )
    arch = str(stage1["tensor_compatibility"].get("arch") or "llama")
    (pdir / f"stage1_vet_v{gen}.json").write_text(json.dumps(stage1, indent=2) + "\n", encoding="utf-8")

    # Stage 2: Lock Pre-Registration (SHA-384)
    emit("stage2_prereg", "Stage 2: Sealing SHA-384 pre-registration lock...", 0.14)
    prereg = build_preregistration({**dict(recipe), "partner_id": partner_id})
    prereg_path = pdir / f"PREREGISTRATION_v{gen}.json"
    prereg_path.write_text(json.dumps(prereg, indent=2) + "\n", encoding="utf-8")

    # Stage 3: Optical Tournament & CGEM Weight Derivation
    audition_tasks = list(recipe.get("audition_tasks") or [])
    heldout_tasks = list(recipe.get("heldout_tasks") or [])
    base_tag = str(recipe.get("ollama_base_name") or f"gem-partner-{partner_id}").strip().lower()
    sys_prompt = str(recipe.get("system_prompt") or "")
    stop_tokens = list(runtime.get("stop_tokens") or SUPPORTED_BACKBONES.get(str(recipe.get("backbone_id") or ""), {}).get("stop_tokens") or [])
    mmproj_path = str(recipe.get("mmproj_path") or "").strip() or None

    tournament_summary: dict[str, Any] = {}
    weight_derivation: dict[str, Any] = {}

    if manual_weights is None and bool(recipe.get("use_manual_weights")) and recipe.get("manual_weights"):
        raw_mw = recipe.get("manual_weights")
        if isinstance(raw_mw, Mapping):
            manual_weights = [float(raw_mw.get(k, 0.0)) for k in iso_keys]
        elif isinstance(raw_mw, Sequence) and len(raw_mw) == len(iso_keys):
            manual_weights = [float(x) for x in raw_mw]

    if manual_weights is not None and len(manual_weights) == len(iso_keys):
        norm_mw = normalize_manual_weights(
            manual_weights,
            keys=iso_keys,
            max_single_share=None,
        )
        applied_weights = dict(norm_mw["weights"])
        weight_derivation = {
            "mode": "manual_override",
            "weights": applied_weights,
            "excluded": list(norm_mw["excluded"]),
        }
        emit("stage3_weights", f"Stage 3: Using explicit isotope weights {applied_weights}", 0.35)
    elif skip_tournament or not audition_tasks:
        eq = round(1.0 / len(iso_keys), 4)
        applied_weights = {k: eq for k in iso_keys}
        drift = round(1.0 - sum(applied_weights.values()), 4)
        applied_weights[iso_keys[0]] = round(applied_weights[iso_keys[0]] + drift, 4)
        weight_derivation = {
            "mode": "equal_offline",
            "weights": applied_weights,
            "excluded": [],
        }
        emit("stage3_weights", "Stage 3: Offline equal weights assigned (tournament skipped).", 0.35)
    else:
        emit("stage3_tournament", f"Stage 3: Running GEM optical tournament across {len(iso_keys)} isotopes...", 0.20)
        iso_evals: dict[str, Any] = {}
        for idx, (k, p) in enumerate(zip(iso_keys, iso_paths), 1):
            if cancel_event is not None and cancel_event.is_set():
                return {"ok": False, "cancelled": True, "stage": "stage3_tournament"}
            iso_tag = f"{base_tag}-iso-{slugify_partner_id(k)}:latest"
            if not skip_ollama_register:
                mf_iso = build_partner_modelfile(
                    p,
                    system_prompt=sys_prompt,
                    temperature=float(runtime.get("temperature", 0.35)),
                    top_p=float(runtime.get("top_p", 0.90)),
                    top_k=int(runtime.get("top_k", 40)),
                    repeat_penalty=float(runtime.get("repeat_penalty", 1.07)),
                    num_ctx=min(1536, int(runtime.get("num_ctx", 2048))),
                    stop_tokens=stop_tokens,
                )
                mf_iso_path = pdir / f"Modelfile.iso_{slugify_partner_id(k)}"
                mf_iso_path.write_text(mf_iso, encoding="utf-8")
                reg_ok = register_ollama_model(iso_tag, mf_iso_path)
                if not reg_ok.get("ok"):
                    raise RuntimeError(f"Failed to register isotope {iso_tag} in Ollama: {reg_ok}")
            emit(
                "stage3_tournament",
                f"Auditioning isotope {idx}/{len(iso_keys)}: {k}...",
                0.20 + 0.25 * ((idx - 1) / len(iso_keys)),
            )
            ev = evaluate_model_on_tasks(
                iso_tag,
                audition_tasks,
                system_prompt="",
                temperature=float(runtime.get("temperature", 0.35)),
                top_p=float(runtime.get("top_p", 0.90)),
                num_ctx=min(1536, int(runtime.get("num_ctx", 2048))),
                tau=tau,
                ollama_base=ollama_base,
                query_fn=query_fn,
                on_progress=on_progress,
                cancel_event=cancel_event,
            )
            iso_evals[k] = ev

        weight_derivation = derive_cgem_weights(
            iso_evals,
            iso_keys,
            formula_mode=formula_mode,
            temperature_power=temp_pow,
            min_score_floor=min_floor,
            max_single_share=max_share,
        )
        applied_weights = dict(weight_derivation["weights"])
        tournament_summary = {
            "models": iso_evals,
            "weight_derivation": weight_derivation,
        }
        (pdir / f"tournament_v{gen}.json").write_text(json.dumps(tournament_summary, indent=2) + "\n", encoding="utf-8")

    if cancel_event is not None and cancel_event.is_set():
        return {"ok": False, "cancelled": True, "stage": "stage4_merge"}

    # Stage 4: Streaming SLERP / Riemannian Karcher SLERP + Quantization
    out_q8 = pdir / f"{partner_id}-brain-{arch}-v{gen}-Q8_0.gguf"
    weights_ordered = [float(applied_weights.get(k, 0.0)) for k in iso_keys]
    emit("stage4_merge", f"Stage 4: Streaming Karcher SLERP fusion ({len(iso_paths)} isotopes -> Q8_0)...", 0.48)

    def _merge_cb(idx: int, total: int, tname: str) -> None:
        frac = 0.48 + 0.27 * (idx / max(1, total))
        emit("stage4_merge", f"Fusing tensor {idx}/{total}: {tname}", frac, tensor_idx=idx, tensor_total=total)

    merge_receipt = merge_gguf_isotopes(
        iso_paths,
        weights_ordered,
        out_q8,
        isotope_names=iso_keys,
        header_gguf=iso_paths[0],
        method="slerp",
        karcher_iters=karcher_iters,
        stream_row_chunk=row_chunk,
        progress_cb=_merge_cb,
    )

    runtime_gguf = out_q8
    quant_receipt: dict[str, Any] = {"skipped": True, "quant_type": "Q8_0"}
    if not skip_quantize and quant_type.upper() != "Q8_0":
        if q_info["found"]:
            out_q4 = pdir / f"{partner_id}-brain-{arch}-v{gen}-{quant_type}.gguf"
            emit(
                "stage4_quantize",
                f"Stage 4b: Quantizing master Q8_0 -> {quant_type} via {Path(q_info['path']).name} ({q_info['source']})...",
                0.78,
            )
            quant_receipt = quantize_gguf_with_llama_cpp(
                out_q8,
                out_q4,
                quant_type=quant_type,
                llama_quantize_bin=q_info["path"],
                threads=4,
            )
            runtime_gguf = out_q4
        else:
            quant_receipt = {
                "skipped": True,
                "quant_type": "Q8_0",
                "requested_quant_type": quant_type,
                "reason": "llama-quantize not found",
                "install_hint": q_info["install_hint"],
            }
            emit(
                "stage4_quantize",
                f"Stage 4b: llama-quantize not found; keeping master Q8_0 ({q_info['install_hint']})",
                0.78,
            )

    merge_receipt["quantization"] = quant_receipt
    (pdir / f"merge_receipt_v{gen}.json").write_text(json.dumps(merge_receipt, indent=2) + "\n", encoding="utf-8")

    # Build Modelfiles & register Ollama tags
    v_tag = f"{base_tag}:v{gen}"
    q8_tag = f"{base_tag}:q8"
    latest_tag = f"{base_tag}:latest"
    prefusion_tag = f"{base_tag}:pre-fusion"

    mf_v_text = build_partner_modelfile(
        runtime_gguf,
        system_prompt=sys_prompt,
        mmproj_path=mmproj_path,
        temperature=float(runtime.get("temperature", 0.40)),
        top_p=float(runtime.get("top_p", 0.90)),
        top_k=int(runtime.get("top_k", 40)),
        repeat_penalty=float(runtime.get("repeat_penalty", 1.07)),
        num_ctx=int(runtime.get("num_ctx", 2048)),
        stop_tokens=stop_tokens,
    )
    mf_v_path = pdir / f"Modelfile.{partner_id}_v{gen}"
    mf_v_path.write_text(mf_v_text, encoding="utf-8")

    mf_q8_text = build_partner_modelfile(
        out_q8,
        system_prompt=sys_prompt,
        mmproj_path=mmproj_path,
        temperature=float(runtime.get("temperature", 0.40)),
        top_p=float(runtime.get("top_p", 0.90)),
        top_k=int(runtime.get("top_k", 40)),
        repeat_penalty=float(runtime.get("repeat_penalty", 1.07)),
        num_ctx=int(runtime.get("num_ctx", 2048)),
        stop_tokens=stop_tokens,
    )
    mf_q8_path = pdir / f"Modelfile.{partner_id}_q8"
    mf_q8_path.write_text(mf_q8_text, encoding="utf-8")

    registrations: dict[str, Any] = {}
    if not skip_ollama_register:
        emit("stage4_register", f"Registering {v_tag} and {q8_tag} in local Ollama...", 0.84)
        registrations["v"] = register_ollama_model(v_tag, mf_v_path)
        registrations["q8"] = register_ollama_model(q8_tag, mf_q8_path)

    # Stage 5: Disjoint Held-Out Graduation Exam & Promotion Gate
    gate_result: dict[str, Any] = {
        "all_passed": True,
        "hold_reasons": [],
        "gate_checks": {"zero_nan_inf": True},
        "mcnemar": {"n_paired": 0, "b01_post_wins": 0, "b10_pre_wins": 0, "mcnemar_exact_p": 1.0},
        "pre_mean_score": 0.0,
        "post_mean_score": 0.0,
        "delta_score": 0.0,
        "pre_pass_count": 0,
        "post_pass_count": 0,
        "n_tasks": 0,
    }
    pre_eval: dict[str, Any] = {}
    post_eval: dict[str, Any] = {}
    promoted_to_latest = False

    if heldout_tasks and not skip_tournament:
        emit("stage5_exam", "Stage 5: Running paired Pre-Fusion vs Post-Fusion held-out graduation exam...", 0.88)
        if not skip_ollama_register:
            mf_pre_text = build_partner_modelfile(
                iso_paths[0],
                system_prompt=sys_prompt,
                mmproj_path=mmproj_path,
                temperature=float(runtime.get("temperature", 0.40)),
                top_p=float(runtime.get("top_p", 0.90)),
                top_k=int(runtime.get("top_k", 40)),
                repeat_penalty=float(runtime.get("repeat_penalty", 1.07)),
                num_ctx=int(runtime.get("num_ctx", 2048)),
                stop_tokens=stop_tokens,
            )
            mf_pre_path = pdir / f"Modelfile.{partner_id}_prefusion"
            mf_pre_path.write_text(mf_pre_text, encoding="utf-8")
            registrations["pre_fusion"] = register_ollama_model(prefusion_tag, mf_pre_path)

        pre_eval = evaluate_model_on_tasks(
            prefusion_tag,
            heldout_tasks,
            temperature=float(runtime.get("temperature", 0.40)),
            top_p=float(runtime.get("top_p", 0.90)),
            num_ctx=int(runtime.get("num_ctx", 2048)),
            tau=tau,
            ollama_base=ollama_base,
            query_fn=query_fn,
            on_progress=on_progress,
            cancel_event=cancel_event,
        )
        post_eval = evaluate_model_on_tasks(
            v_tag,
            heldout_tasks,
            temperature=float(runtime.get("temperature", 0.40)),
            top_p=float(runtime.get("top_p", 0.90)),
            num_ctx=int(runtime.get("num_ctx", 2048)),
            tau=tau,
            ollama_base=ollama_base,
            query_fn=query_fn,
            on_progress=on_progress,
            cancel_event=cancel_event,
        )
        gate_result = evaluate_promotion_gates(pre_eval, post_eval, merge_receipt, prereg.get("promotion_gates"))
        if gate_result["all_passed"] and not skip_ollama_register:
            registrations["latest"] = register_ollama_model(latest_tag, mf_v_path)
            promoted_to_latest = bool(registrations["latest"].get("ok"))
    elif not skip_ollama_register and merge_receipt.get("nan_count", 0) == 0:
        # Offline / no-heldout quick fusion mode: register :latest cleanly
        registrations["latest"] = register_ollama_model(latest_tag, mf_v_path)
        promoted_to_latest = bool(registrations["latest"].get("ok"))

    # Append SHA-384 chained evolution ledger entry
    ledger = LaurenEvolutionLedger(pdir / f"{partner_id}_evolution_ledger.jsonl")
    ledger.append_entry(
        kind="isotope_fusion_build",
        mode=str(recipe.get("archetype_id") or "custom_blank"),
        prompt=f"Gen {gen} Isotope Fusion ({arch}, {len(iso_keys)} isotopes)",
        output=json.dumps({
            "applied_weights": applied_weights,
            "promoted_to_latest": promoted_to_latest,
            "gate_checks": gate_result["gate_checks"],
            "mcnemar": gate_result["mcnemar"],
        }),
        score=int(round(float(gate_result.get("post_mean_score") or 0.0))),
        clean=bool(gate_result.get("all_passed")),
        source_model=latest_tag if promoted_to_latest else v_tag,
        generation=gen,
    )

    wall_s = round(time.perf_counter() - t0, 2)
    report: dict[str, Any] = {
        "ok": True,
        "contract": ISOTOPE_STUDIO_CONTRACT,
        "process_name": ISOTOPE_FUSION_NAME,
        "technical_name": ISOTOPE_FUSION_TECHNICAL_NAME,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "wall_s": wall_s,
        "partner_id": partner_id,
        "name": str(recipe.get("name") or partner_id),
        "role_label": str(recipe.get("role_label") or ""),
        "desk_motto": str(recipe.get("desk_motto") or "").replace("\u2014", "-"),
        "is_lab_partner": bool(recipe.get("is_lab_partner", True)),
        "archetype_id": str(recipe.get("archetype_id") or "custom_blank"),
        "generation": gen,
        "architecture": arch,
        "vendor_family": normalize_vendor_family(arch),
        "ollama_latest": latest_tag,
        "ollama_v": v_tag,
        "ollama_q8": q8_tag,
        "ollama_prefusion": prefusion_tag,
        "active_tag": latest_tag if promoted_to_latest else v_tag,
        "promoted_to_latest": promoted_to_latest,
        "vision_attached": bool(mmproj_path and Path(mmproj_path).is_file()),
        "mmproj_path": mmproj_path or "",
        "modelfile_path": str(mf_v_path),
        "weights_dir": str(pdir),
        "runtime_gguf": str(runtime_gguf),
        "master_q8_gguf": str(out_q8),
        "disk_budget": disk_budget,
        "llama_quantize": q_info,
        "preregistration_path": str(prereg_path),
        "preregistration_sha384": prereg["preregistration_sha384"],
        "applied_weights": applied_weights,
        "weight_derivation": weight_derivation,
        "merge_receipt": merge_receipt,
        "pre_eval": pre_eval,
        "post_eval": post_eval,
        "promotion_gate": gate_result,
        "registrations": registrations,
        "runtime_params": runtime,
        "cgem_params": cgem,
        "system_prompt": sys_prompt,
        "constitutional": constitutional_metadata(),
    }
    report["receipt_sha384"] = canonical_sha384(report)
    report_path = pdir / f"{partner_id}_v{gen}_build_report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    report["report_path"] = str(report_path)

    emit("done", f"Isotope Fusion complete in {wall_s:.1f}s ({'PROMOTED :latest' if promoted_to_latest else 'HELD :v' + str(gen)})", 1.0)
    return report


# ==============================================================================
# Lab Partners Registry, Auto-Importer, Cross-Family Pairing, & Quick Bench
# ==============================================================================


class LabPartnerRegistry:
    """Persistent SHA-384 sealed roster of fused Lab Partners and custom models."""

    def __init__(self, registry_path: Optional[str | Path] = None) -> None:
        self.path = Path(registry_path) if registry_path is not None else get_lab_partners_registry_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._data: dict[str, Any] = self._load()

    def _default_payload(self) -> dict[str, Any]:
        return {
            "contract": LAB_PARTNERS_REGISTRY_CONTRACT,
            "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "partners": {},
            "constitutional": constitutional_metadata(),
        }

    def _load(self) -> dict[str, Any]:
        if not self.path.is_file():
            return self._default_payload()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and isinstance(raw.get("partners"), dict):
                return raw
        except Exception:
            pass
        return self._default_payload()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._data["updated_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self._data["constitutional"] = constitutional_metadata()
        self._data.pop("registry_sha384", None)
        self._data["registry_sha384"] = canonical_sha384(self._data)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self._data, indent=2) + "\n", encoding="utf-8")
        tmp.replace(self.path)

    def list_partners(self, *, only_lab_partners: bool = False) -> list[dict[str, Any]]:
        rows = list(self._data.get("partners", {}).values())
        if only_lab_partners:
            rows = [r for r in rows if r.get("is_lab_partner", True)]
        rows.sort(key=lambda r: (0 if r.get("promoted_to_latest") else 1, str(r.get("name") or "").lower()))
        return rows

    def get_partner(self, partner_id: str) -> Optional[dict[str, Any]]:
        return self._data.get("partners", {}).get(str(partner_id))

    def upsert_partner(self, record: Mapping[str, Any]) -> dict[str, Any]:
        pid = slugify_partner_id(str(record.get("partner_id") or record.get("name") or "partner"))
        rec = dict(record)
        rec["partner_id"] = pid
        rec["vendor_family"] = normalize_vendor_family(str(rec.get("vendor_family") or rec.get("architecture") or ""))
        rec["lineage_group"] = vendor_lineage_group(rec["vendor_family"])
        rec["updated_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        rec["constitutional"] = constitutional_metadata()
        self._data.setdefault("partners", {})[pid] = rec
        self.save()
        return rec

    def register_from_build_report(self, report: Mapping[str, Any]) -> dict[str, Any]:
        mr = dict(report.get("merge_receipt") or {})
        gate = dict(report.get("promotion_gate") or {})
        post = dict(report.get("post_eval") or {})
        return self.upsert_partner({
            "partner_id": report.get("partner_id"),
            "name": report.get("name"),
            "role_label": report.get("role_label") or "Lab Partner",
            "desk_motto": str(report.get("desk_motto") or "").replace("\u2014", "-"),
            "department": report.get("department") or "Lab Partners Bench",
            "is_lab_partner": bool(report.get("is_lab_partner", True)),
            "archetype_id": report.get("archetype_id") or "custom_blank",
            "generation": int(report.get("generation") or 1),
            "architecture": str(report.get("architecture") or mr.get("architecture") or ""),
            "vendor_family": str(report.get("vendor_family") or mr.get("architecture") or ""),
            "ollama_tag": str(report.get("active_tag") or report.get("ollama_v") or ""),
            "ollama_latest": str(report.get("ollama_latest") or ""),
            "ollama_v": str(report.get("ollama_v") or ""),
            "ollama_q8": str(report.get("ollama_q8") or ""),
            "promoted_to_latest": bool(report.get("promoted_to_latest", False)),
            "hold_reasons": list(gate.get("hold_reasons") or []),
            "vision_attached": bool(report.get("vision_attached", False)),
            "merge_method": str(mr.get("method") or "riemannian_karcher_slerp"),
            "merged_tensors": int(mr.get("merged_tensors") or 0),
            "nan_count": int(mr.get("nan_count") or 0),
            "mean_rms_ratio": float(mr.get("mean_rms_ratio") or 1.0),
            "applied_weights": dict(report.get("applied_weights") or {}),
            "heldout_mean_score": float(gate.get("post_mean_score") or post.get("mean_score") or 0.0),
            "heldout_pass_count": int(gate.get("post_pass_count") or post.get("pass_count") or 0),
            "heldout_n_tasks": int(gate.get("n_tasks") or post.get("n_tasks") or 0),
            "mean_phi4": float(post.get("mean_phi4") or 0.0),
            "mean_a_tau": float(post.get("mean_a_tau") or 0.0),
            "mcnemar": dict(gate.get("mcnemar") or {}),
            "runtime_params": dict(report.get("runtime_params") or {}),
            "cgem_params": dict(report.get("cgem_params") or {}),
            "modelfile_path": str(report.get("modelfile_path") or ""),
            "report_path": str(report.get("report_path") or ""),
            "receipt_sha384": str(report.get("receipt_sha384") or ""),
            "source_origin": "studio_build",
        })

    def delete_partner(self, partner_id: str) -> bool:
        partners = self._data.get("partners", {})
        if partner_id in partners:
            del partners[partner_id]
            self.save()
            return True
        return False

    def approve_override_promotion(
        self,
        partner_id: str,
        *,
        reason: str,
        skip_ollama: bool = False,
    ) -> dict[str, Any]:
        """Audited manual override to promote a held :vN partner to :latest."""
        p = self.get_partner(partner_id)
        if not p:
            return {"ok": False, "error": f"Unknown partner_id: {partner_id}"}
        latest_tag = str(p.get("ollama_latest") or "").strip()
        mf_path = Path(str(p.get("modelfile_path") or ""))
        if not skip_ollama:
            if not latest_tag:
                return {"ok": False, "error": "Missing ollama_latest tag on partner record."}
            if mf_path.is_file():
                reg = register_ollama_model(latest_tag, mf_path)
                if not reg.get("ok"):
                    return {"ok": False, "error": f"Ollama create failed: {reg}"}
            else:
                v_tag = str(p.get("ollama_v") or p.get("ollama_tag") or "").strip()
                if not v_tag:
                    return {"ok": False, "error": "No Modelfile or source Ollama tag found."}
                proc = subprocess.run(["ollama", "cp", v_tag, latest_tag], capture_output=True, text=True)
                if proc.returncode != 0:
                    return {"ok": False, "error": proc.stderr.strip() or "ollama cp failed"}

        p["promoted_to_latest"] = True
        p["ollama_tag"] = latest_tag or p.get("ollama_tag", "")
        p["override_promotion"] = {
            "approved_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "reason": str(reason or "Audited manual sign-off").replace("\u2014", "-"),
            "prior_hold_reasons": list(p.get("hold_reasons") or []),
        }
        p["hold_reasons"] = []
        self.upsert_partner(p)
        return {"ok": True, "partner": p}

    def compute_bench_diversity(self) -> dict[str, Any]:
        """Compute cross-family epistemic independence (gamma_ID=0) bench coverage."""
        partners = self.list_partners()
        lineages: dict[str, list[str]] = {}
        families: dict[str, int] = {}
        promoted = 0
        vision = 0
        for p in partners:
            fam = normalize_vendor_family(str(p.get("vendor_family") or p.get("architecture") or ""))
            lin = vendor_lineage_group(fam)
            families[fam] = families.get(fam, 0) + 1
            lineages.setdefault(lin, []).append(str(p.get("partner_id")))
            if p.get("promoted_to_latest"):
                promoted += 1
            if p.get("vision_attached"):
                vision += 1
        n_lin = len(lineages)
        return {
            "total_partners": len(partners),
            "promoted_count": promoted,
            "held_count": len(partners) - promoted,
            "vision_count": vision,
            "distinct_families": sorted(families.keys()),
            "distinct_vendor_lineages": sorted(lineages.keys()),
            "vendor_lineage_count": n_lin,
            "cross_family_ready": n_lin >= 2,
            "family_counts": families,
            "lineages": lineages,
        }

    def suggest_cross_family_pair(
        self,
        preferred_target_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Select a Target + Reference Peer duo from strictly different vendor lineages (gamma_ID=0)."""
        partners = self.list_partners()
        if len(partners) < 2:
            return {"ok": False, "error": "Need at least 2 Lab Partners to form a cross-family pair."}

        target = self.get_partner(preferred_target_id) if preferred_target_id else None
        if target is None:
            target = partners[0]
        target_lin = vendor_lineage_group(str(target.get("vendor_family") or target.get("architecture") or ""))

        candidates = [
            p for p in partners
            if p["partner_id"] != target["partner_id"]
            and vendor_lineage_group(str(p.get("vendor_family") or p.get("architecture") or "")) != target_lin
        ]
        if not candidates:
            return {
                "ok": False,
                "error": (
                    f"All partners currently share vendor lineage '{target_lin}'. "
                    "Fuse one partner on a different backbone (e.g. Llama, Gemma, or Qwen) for gamma_ID=0 independence."
                ),
                "target": target,
            }

        # Prefer promoted peer with highest heldout score
        candidates.sort(
            key=lambda p: (
                1 if p.get("promoted_to_latest") else 0,
                float(p.get("heldout_mean_score") or 0.0),
            ),
            reverse=True,
        )
        peer = candidates[0]
        peer_lin = vendor_lineage_group(str(peer.get("vendor_family") or peer.get("architecture") or ""))
        return {
            "ok": True,
            "target": target,
            "peer": peer,
            "target_spec": f"ollama/{target.get('ollama_tag')}",
            "peer_spec": f"ollama/{peer.get('ollama_tag')}",
            "target_lineage": target_lin,
            "peer_lineage": peer_lin,
            "gamma_id_independent": target_lin != peer_lin,
        }


def _parse_modelfile_params(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    params: dict[str, Any] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if s.startswith("PARAMETER "):
            parts = s.split(None, 2)
            if len(parts) == 3 and parts[1] != "stop":
                k, v = parts[1], parts[2]
                try:
                    params[k] = float(v) if "." in v else int(v)
                except ValueError:
                    params[k] = v
    return params


def import_existing_fused_staff(
    registry: LabPartnerRegistry,
    *,
    models_root: Optional[str | Path] = None,
) -> dict[str, Any]:
    """Read-only auto-import of the 9 already-fused Nuclide Research Isotope Fusion models."""
    root = Path(models_root) if models_root is not None else get_existing_fused_models_root()
    imported: list[str] = []
    skipped: list[str] = []

    specs: list[dict[str, Any]] = [
        {
            "partner_id": "lauren",
            "name": "Lauren",
            "role_label": "Lead Marketing, Website & Graphic Design Director",
            "desk_motto": "Earned conviction backed by exact denominators and calm obsidian hierarchy.",
            "department": "Marketing & Design",
            "archetype_id": "visual_critic",
            "report": root / "lauren" / "lauren_v2_build_report.json",
            "merge": root / "lauren" / "lauren_merge_receipt_v2.json",
            "modelfile": root / "lauren" / "Modelfile.lauren_latest",
            "ollama_latest": "lauren:latest",
            "ollama_v": "lauren:v2",
            "ollama_q8": "lauren:q8",
            "promoted": True,
            "vision": True,
            "score_override": 98.33,
            "pass_override": (5, 6),
        },
        {
            "partner_id": "claire",
            "name": "Claire",
            "role_label": "LLM Research Scientist & Principal GEM Expert",
            "desk_motto": "Quiet savant math sharpness, bandpass optics, and honest counterexamples.",
            "department": "Core GEM Research",
            "archetype_id": "systems_verifier",
            "report": root / "claire" / "claire_v1_build_report.json",
            "merge": root / "claire" / "claire_merge_receipt_v1.json",
            "modelfile": root / "claire" / "Modelfile.claire.v1",
            "ollama_latest": "claire:latest",
            "ollama_v": "claire:v1",
            "ollama_q8": "claire:q8",
            "promoted": True,
            "vision": True,
        },
        {
            "partner_id": "harriet-cross",
            "name": "Harriet Cross",
            "role_label": "Willing-to-Lose Adversarial Editor & Critic",
            "desk_motto": "Kill weak claims early and ship only what survives hostile fact review.",
            "department": "Editorial Desk",
            "archetype_id": "skeptical_reviewer",
            "report": root / "editorial_recruiting" / "isotope_fusion" / "harriet_cross" / "harriet_v1_build_report.json",
            "merge": root / "editorial_recruiting" / "isotope_fusion" / "harriet_cross" / "harriet_merge_receipt_v1.json",
            "modelfile": root / "editorial_recruiting" / "isotope_fusion" / "harriet_cross" / "Modelfile.millet-critic_v1",
            "ollama_latest": "millet-critic:latest",
            "ollama_v": "millet-critic:v1",
            "ollama_q8": "millet-critic:q8",
            "promoted": False,
            "vision": False,
        },
        {
            "partner_id": "julian-aldridge",
            "name": "Julian Aldridge",
            "role_label": "Voice & Clarity Essayist",
            "desk_motto": "Plain human English on the surface, exact citations one layer underneath.",
            "department": "Editorial Desk",
            "archetype_id": "creative_synthesizer",
            "report": root / "editorial_recruiting" / "isotope_fusion" / "julian_aldridge" / "julian_v1_build_report.json",
            "merge": root / "editorial_recruiting" / "isotope_fusion" / "julian_aldridge" / "julian_merge_receipt_v1.json",
            "modelfile": root / "editorial_recruiting" / "isotope_fusion" / "julian_aldridge" / "Modelfile.millet-essayist_v1",
            "ollama_latest": "millet-essayist:latest",
            "ollama_v": "millet-essayist:v1",
            "ollama_q8": "millet-essayist:q8",
            "promoted": True,
            "vision": True,
        },
        {
            "partner_id": "theo-callahan",
            "name": "Theo Callahan",
            "role_label": "Black Bar Brand & Narrative Writer",
            "desk_motto": "High-resonance storytelling without hype or filler.",
            "department": "Oakes Creative Studio",
            "archetype_id": "creative_synthesizer",
            "report": root / "oakes_creative" / "oakes_story_llama32" / "story_v1_build_report.json",
            "merge": root / "oakes_creative" / "oakes_story_llama32" / "story_merge_receipt_v1.json",
            "modelfile": root / "oakes_creative" / "oakes_story_llama32" / "Modelfile.oakes-story_latest",
            "ollama_latest": "oakes-story:latest",
            "ollama_v": "oakes-story:v1",
            "ollama_q8": "oakes-story:q8",
            "promoted": True,
            "vision": False,
        },
        {
            "partner_id": "clara-vermeer",
            "name": "Clara Vermeer",
            "role_label": "Pink Bar Creative Muse & Visual Concept Partner",
            "desk_motto": "Mesoscopic creative leaps balanced by pixel-grounded craft.",
            "department": "Oakes Creative Studio",
            "archetype_id": "creative_synthesizer",
            "report": root / "oakes_creative" / "oakes_muse_gemma3" / "muse_v1_build_report.json",
            "merge": root / "oakes_creative" / "oakes_muse_gemma3" / "muse_merge_receipt_v1.json",
            "modelfile": root / "oakes_creative" / "oakes_muse_gemma3" / "Modelfile.oakes-muse_latest",
            "ollama_latest": "oakes-muse:latest",
            "ollama_v": "oakes-muse:v1",
            "ollama_q8": "oakes-muse:q8",
            "promoted": True,
            "vision": True,
        },
        {
            "partner_id": "maya-linwood",
            "name": "Maya Linwood",
            "role_label": "Blue Bar Social & Launch Communications Partner",
            "desk_motto": "Crisp developer-first hooks backed by verifiable numbers.",
            "department": "Oakes Creative Studio",
            "archetype_id": "creative_synthesizer",
            "report": root / "oakes_creative" / "oakes_social_qwen35" / "social_v1_build_report.json",
            "merge": root / "oakes_creative" / "oakes_social_qwen35" / "social_merge_receipt_v1.json",
            "modelfile": root / "oakes_creative" / "oakes_social_qwen35" / "Modelfile.oakes-social_latest",
            "ollama_latest": "oakes-social:latest",
            "ollama_v": "oakes-social:v1",
            "ollama_q8": "oakes-social:q8",
            "promoted": True,
            "vision": True,
        },
        {
            "partner_id": "nadia-okafor",
            "name": "Nadia Okafor",
            "role_label": "Senior Quantitative Data Journalist (Numbers & Signal Desk)",
            "desk_motto": "Report the denominator, the p-value, and the weak cell before you write the headline.",
            "department": "Journalism Desk",
            "archetype_id": "quant_analyst",
            "report": root / "editorial_recruiting" / "journalism_desk" / "nadia_okafor" / "nadia_okafor_v1_build_report.json",
            "merge": root / "editorial_recruiting" / "journalism_desk" / "nadia_okafor" / "nadia_okafor_merge_receipt_v1.json",
            "modelfile": root / "editorial_recruiting" / "journalism_desk" / "nadia_okafor" / "Modelfile.millet-stats_v1",
            "ollama_latest": "millet-stats:latest",
            "ollama_v": "millet-stats:v1",
            "ollama_q8": "millet-stats:q8",
            "promoted": False,
            "vision": False,
        },
        {
            "partner_id": "beatrice-lindholm",
            "name": "Beatrice Lindholm",
            "role_label": "Investigative Philosophy & Math Journalist (First Principles Desk)",
            "desk_motto": "Define every symbol once, test every premise against its sharpest counterexample.",
            "department": "Journalism Desk",
            "archetype_id": "quant_analyst",
            "report": root / "editorial_recruiting" / "journalism_desk" / "beatrice_lindholm" / "beatrice_lindholm_v1_build_report.json",
            "merge": root / "editorial_recruiting" / "journalism_desk" / "beatrice_lindholm" / "beatrice_lindholm_merge_receipt_v1.json",
            "modelfile": root / "editorial_recruiting" / "journalism_desk" / "beatrice_lindholm" / "Modelfile.millet-philmath_v1",
            "ollama_latest": "millet-philmath:latest",
            "ollama_v": "millet-philmath:v1",
            "ollama_q8": "millet-philmath:q8",
            "promoted": False,
            "vision": False,
        },
    ]

    for sp in specs:
        rep_path: Path = sp["report"]
        mr_path: Path = sp["merge"]
        mf_path: Path = sp["modelfile"]
        if not rep_path.is_file() and not mr_path.is_file():
            skipped.append(sp["partner_id"])
            continue
        br = json.loads(rep_path.read_text(encoding="utf-8")) if rep_path.is_file() else {}
        mr = json.loads(mr_path.read_text(encoding="utf-8")) if mr_path.is_file() else dict(br.get("merge_receipt") or {})

        # Extract weights cleanly across schema variants
        weights: dict[str, float] = {}
        if isinstance(mr.get("isotopes"), list) and mr["isotopes"]:
            for iso in mr["isotopes"]:
                weights[str(iso.get("name") or Path(str(iso.get("path") or "")).stem)] = round(float(iso.get("weight") or 0.0), 4)
        elif "weight_a" in mr and "weight_b" in mr:
            pa_name = Path(str(mr.get("parent_a") or "parent_a")).stem
            pb_name = Path(str(mr.get("parent_b") or "parent_b")).stem
            weights = {pa_name: round(float(mr["weight_a"]), 4), pb_name: round(float(mr["weight_b"]), 4)}
        elif isinstance(br.get("applied_weights_by_key"), dict):
            weights = {str(k): round(float(v), 4) for k, v in br["applied_weights_by_key"].items()}
        elif isinstance(br.get("applied_weights"), dict):
            weights = {str(k): round(float(v), 4) for k, v in br["applied_weights"].items()}

        # Extract heldout score & optics cleanly
        held_score = float(sp.get("score_override") or 0.0)
        held_pass, held_n = sp.get("pass_override", (0, 0))
        mean_phi4 = 0.0
        mean_a_tau = 0.0
        pe = br.get("paired_evaluation") or br.get("paired_slices") or {}
        if isinstance(pe, dict):
            ho = pe.get("post_heldout_4") or pe.get("heldout_4", {}).get("post") or pe.get("disjoint_8", {}).get("post")
            if isinstance(ho, dict):
                held_score = float(ho.get("mean_score") or held_score)
                held_pass = int(ho.get("pass_count") or held_pass)
                held_n = int(ho.get("n_tasks") or held_n)
                mean_phi4 = float(ho.get("mean_phi4") or 0.0)
                mean_a_tau = float(ho.get("mean_a_tau") or 0.0)

        promoted = bool(br.get("promoted_to_latest", sp.get("promoted", False)))
        hold_reasons = [
            k for k, ok in (br.get("gate_checks") or {}).items()
            if ok is False
        ]
        arch = str(mr.get("architecture") or br.get("architecture") or "")
        active_tag = sp["ollama_latest"] if promoted else sp["ollama_v"]

        registry.upsert_partner({
            "partner_id": sp["partner_id"],
            "name": str(br.get("staff_name") or sp["name"]),
            "role_label": str(br.get("title") or sp["role_label"]),
            "desk_motto": str(br.get("desk_motto") or sp["desk_motto"]).replace("\u2014", "-"),
            "department": str(br.get("department") or sp["department"]),
            "is_lab_partner": True,
            "archetype_id": sp["archetype_id"],
            "generation": int(br.get("generation") or 1),
            "architecture": arch,
            "vendor_family": normalize_vendor_family(arch or str(br.get("vendor_family") or "")),
            "ollama_tag": active_tag,
            "ollama_latest": sp["ollama_latest"],
            "ollama_v": sp["ollama_v"],
            "ollama_q8": sp["ollama_q8"],
            "promoted_to_latest": promoted,
            "hold_reasons": hold_reasons,
            "vision_attached": bool(br.get("vision_attached", sp.get("vision", False))),
            "merge_method": str(mr.get("method") or "riemannian_karcher_slerp"),
            "merged_tensors": int(mr.get("merged_tensors") or br.get("merge_tensors") or 0),
            "nan_count": int(mr.get("nan_count") or br.get("merge_nan_count") or 0),
            "mean_rms_ratio": float(mr.get("mean_rms_ratio") or br.get("merge_rms_ratio") or 1.0),
            "applied_weights": weights,
            "heldout_mean_score": round(held_score, 2),
            "heldout_pass_count": int(held_pass),
            "heldout_n_tasks": int(held_n),
            "mean_phi4": round(mean_phi4, 4),
            "mean_a_tau": round(mean_a_tau, 4),
            "runtime_params": _parse_modelfile_params(mf_path),
            "modelfile_path": str(mf_path) if mf_path.is_file() else "",
            "report_path": str(rep_path) if rep_path.is_file() else str(mr_path),
            "receipt_sha384": str(br.get("receipt_sha384") or mr.get("receipt_sha384") or ""),
            "source_origin": "imported_existing_staff",
        })
        imported.append(sp["partner_id"])

    return {
        "ok": True,
        "imported_count": len(imported),
        "imported": imported,
        "skipped": skipped,
        "diversity": registry.compute_bench_diversity(),
    }


def ask_lab_partners_bench(
    partner_ids: Sequence[str],
    prompt: str,
    *,
    registry: LabPartnerRegistry,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    tau: float = 0.12,
    query_fn: Optional[Callable[..., dict[str, Any]]] = None,
    on_partner_done: Optional[Callable[[dict[str, Any]], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> dict[str, Any]:
    """Run one prompt sequentially across 1-4 selected Lab Partners (zero-swap safe on 16 GB RAM)."""
    qfn = query_fn or query_ollama_with_gem_optics
    results: list[dict[str, Any]] = []
    lineages_seen: set[str] = set()

    for pid in partner_ids:
        if cancel_event is not None and cancel_event.is_set():
            break
        p = registry.get_partner(pid)
        if not p:
            continue
        tag = str(p.get("ollama_tag") or p.get("ollama_latest") or p.get("ollama_v") or "")
        rp = dict(p.get("runtime_params") or {})
        lin = vendor_lineage_group(str(p.get("vendor_family") or p.get("architecture") or ""))
        lineages_seen.add(lin)
        resp = qfn(
            tag,
            prompt,
            temperature=float(rp.get("temperature", 0.35)),
            top_p=float(rp.get("top_p", 0.90)),
            num_ctx=int(rp.get("num_ctx", 2048)),
            tau=tau,
            ollama_base=ollama_base,
        )
        optics = dict(resp.get("optics") or {})
        entry = {
            "partner_id": pid,
            "name": str(p.get("name") or pid),
            "role_label": str(p.get("role_label") or ""),
            "vendor_family": str(p.get("vendor_family") or ""),
            "lineage_group": lin,
            "ollama_tag": tag,
            "ok": bool(resp.get("ok", True)),
            "response": str(resp.get("response") or ""),
            "elapsed_s": round(float(resp.get("elapsed_s") or 0.0), 2),
            "optics": optics,
            "em_dashes": len(_EM_DASH_RE.findall(str(resp.get("response") or ""))),
        }
        results.append(entry)
        if on_partner_done is not None:
            on_partner_done(entry)

    out: dict[str, Any] = {
        "contract": ISOTOPE_STUDIO_CONTRACT,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "prompt": prompt,
        "n_partners": len(results),
        "distinct_vendor_lineages": sorted(lineages_seen),
        "cross_family_independent": len(lineages_seen) >= 2,
        "results": results,
        "constitutional": constitutional_metadata(),
    }
    out["receipt_sha384"] = canonical_sha384(out)
    return out


# ==============================================================================
# Gap #4: Custom Task Normalization, Normalized Manual Weights, .cgem.json
# Recipes, and Sanitized 1-Click Hugging Face Model Card Publishing
# ==============================================================================


def normalize_task_entry(
    task: Mapping[str, Any],
    *,
    default_prefix: str = "custom",
    index: int = 1,
) -> dict[str, Any]:
    """Normalize an audition or disjoint held-out task definition for editor & .cgem.json export."""
    title = str(task.get("title") or "").replace("\u2014", "-").strip()
    prompt = str(task.get("prompt") or "").replace("\u2014", "-").strip()
    if not title:
        raise ValueError("Task title cannot be empty.")
    if not prompt:
        raise ValueError(f"Task prompt for '{title}' cannot be empty.")
    raw_id = str(task.get("id") or "").strip()
    tid = slugify_partner_id(raw_id).replace("-", "_") if raw_id else f"{default_prefix}_{index:02d}_{slugify_partner_id(title).replace('-', '_')[:24]}"

    req_groups: list[list[Any]] = []
    raw_groups = task.get("required_groups")
    raw_keywords = task.get("required_keywords")

    if isinstance(raw_keywords, str):
        kw_list = [k.strip() for k in raw_keywords.split(",") if k.strip()]
    elif isinstance(raw_keywords, Sequence) and not isinstance(raw_keywords, (str, bytes)):
        kw_list = [str(k).strip() for k in raw_keywords if str(k).strip()]
    else:
        kw_list = []

    if kw_list:
        for kidx, kw in enumerate(kw_list, 1):
            gkey = slugify_partner_id(kw).replace("-", "_")[:20] or f"kw_{kidx}"
            req_groups.append([gkey, [re.escape(kw)]])
    elif isinstance(raw_groups, Sequence) and not isinstance(raw_groups, (str, bytes)):
        for gidx, g in enumerate(raw_groups, 1):
            if isinstance(g, Sequence) and not isinstance(g, (str, bytes)) and len(g) == 2:
                gname = str(g[0] or f"grp_{gidx}").strip()
                pats = [str(p) for p in (g[1] if isinstance(g[1], Sequence) and not isinstance(g[1], (str, bytes)) else [g[1]]) if str(p).strip()]
                if pats:
                    req_groups.append([gname, pats])

    min_w = max(1, int(task.get("min_words", 15)))
    max_w = max(min_w + 10, int(task.get("max_words", 220)))
    out: dict[str, Any] = {
        "id": tid,
        "title": title,
        "prompt": prompt,
        "required_groups": req_groups,
        "min_words": min_w,
        "max_words": max_w,
    }
    if kw_list:
        out["required_keywords"] = kw_list
    if bool(task.get("check_python_ast", False)):
        out["check_python_ast"] = True
    return out


def extract_task_keywords(task: Mapping[str, Any]) -> str:
    """Return a clean comma-separated editable keyword summary for a task."""
    raw_kw = task.get("required_keywords")
    if isinstance(raw_kw, str) and raw_kw.strip():
        return raw_kw.strip()
    if isinstance(raw_kw, Sequence) and not isinstance(raw_kw, (str, bytes)) and raw_kw:
        return ", ".join(str(x).strip() for x in raw_kw if str(x).strip())
    groups = task.get("required_groups") or []
    labels: list[str] = []
    for g in groups:
        if isinstance(g, Sequence) and not isinstance(g, (str, bytes)) and len(g) == 2:
            pats = g[1]
            if isinstance(pats, Sequence) and not isinstance(pats, (str, bytes)) and pats:
                p0 = str(pats[0]).replace(r"\ ", " ").replace(r"\.", ".").replace(r"\-", "-")
                # If regex looks like a simple literal (no regex meta chars), show it cleanly; otherwise use group label
                if not re.search(r"[|()\[\]*+?^$\\]", p0):
                    labels.append(p0)
                else:
                    labels.append(str(g[0]))
    return ", ".join(labels)


def normalize_manual_weights(
    weights: Mapping[str, float] | Sequence[float],
    *,
    keys: Optional[Sequence[str]] = None,
    max_single_share: Optional[float] = None,
) -> dict[str, Any]:
    """Normalize per-isotope manual slider weights to sum to exact 1.0000 with optional share cap."""
    if isinstance(weights, Mapping):
        k_list = list(keys) if keys is not None else [str(k) for k in weights.keys()]
        raw = {str(k): max(0.0, float(weights.get(k, 0.0))) for k in k_list}
    else:
        vals = [max(0.0, float(x)) for x in weights]
        k_list = list(keys) if keys is not None else [f"iso_{i + 1}" for i in range(len(vals))]
        if len(k_list) != len(vals):
            raise ValueError("Length of keys must match length of weights.")
        raw = {str(k): v for k, v in zip(k_list, vals)}

    if not k_list:
        raise ValueError("At least one isotope weight is required.")

    total = sum(raw.values())
    if total <= 0.0:
        raise ValueError("Manual isotope weights must sum to a positive value.")

    norm = {k: raw[k] / total for k in k_list}
    active = [k for k in k_list if norm[k] > 1e-9]
    capped = False

    if max_single_share is not None and len(active) >= 2:
        cap = float(max_single_share)
        if 0.0 < cap < 1.0:
            eff_cap = max(cap, (1.0 / len(active)) + 1e-6)
            for _ in range(16):
                over = [k for k in active if norm[k] > eff_cap + 1e-9]
                if not over:
                    break
                capped = True
                excess = sum(norm[k] - eff_cap for k in over)
                for k in over:
                    norm[k] = eff_cap
                under = [k for k in active if norm[k] < eff_cap - 1e-9]
                if not under:
                    break
                u_sum = sum(norm[k] for k in under)
                if u_sum <= 0.0:
                    for k in under:
                        norm[k] += excess / len(under)
                else:
                    for k in under:
                        norm[k] += excess * (norm[k] / u_sum)

    s = sum(norm.values())
    rounded = {k: round(norm[k] / s, 4) for k in k_list}
    drift = round(1.0 - sum(rounded.values()), 4)
    if abs(drift) > 0:
        biggest = max(k_list, key=lambda k: rounded[k])
        rounded[biggest] = round(rounded[biggest] + drift, 4)

    return {
        "weights": rounded,
        "ordered": [rounded[k] for k in k_list],
        "excluded": [k for k in k_list if rounded[k] <= 1e-6],
        "sum": round(sum(rounded.values()), 4),
        "capped": capped,
    }


def _strip_local_path_to_basename(raw_path: str) -> str:
    s = str(raw_path or "").strip()
    if not s:
        return ""
    return Path(s.replace("\\", "/")).name


def sanitize_cgem_recipe_for_export(recipe: Mapping[str, Any]) -> dict[str, Any]:
    """Convert an in-memory studio recipe into a portable, zero-PII, SHA-384 sealed .cgem.json dict."""
    name = str(recipe.get("name") or "Unnamed Partner").replace("\u2014", "-").strip()
    pid = slugify_partner_id(str(recipe.get("partner_id") or name))
    raw_isos = list(recipe.get("isotopes") or [])
    portable_isos: list[dict[str, Any]] = []
    for idx, iso in enumerate(raw_isos, 1):
        fname = _strip_local_path_to_basename(str(iso.get("name") or iso.get("filename") or iso.get("path") or ""))
        raw_k = str(iso.get("key") or "")
        safe_k = _strip_local_path_to_basename(raw_k) if ("/" in raw_k or "\\" in raw_k) else raw_k
        key = slugify_partner_id(Path(safe_k).stem if safe_k else (Path(fname).stem if fname else f"iso_{idx}")).replace("-", "_")
        portable_isos.append({
            "key": key,
            "filename": fname,
            "hf_repo": str(iso.get("hf_repo") or "").strip(),
            "role": str(iso.get("role") or ("anchor" if idx == 1 else f"isotope_{idx}")).strip(),
            "architecture": str(iso.get("architecture") or "").strip(),
            "tensor_count": int(iso.get("tensor_count") or 0),
            "size_gb": round(float(iso.get("size_gb") or 0.0), 2),
        })

    aud_norm = [
        normalize_task_entry(t, default_prefix="aud", index=i)
        for i, t in enumerate(recipe.get("audition_tasks") or [], 1)
    ]
    ho_norm = [
        normalize_task_entry(t, default_prefix="ho", index=i)
        for i, t in enumerate(recipe.get("heldout_tasks") or [], 1)
    ]

    use_mw = bool(recipe.get("use_manual_weights", False))
    mw_out: dict[str, float] = {}
    if recipe.get("manual_weights"):
        raw_mw = recipe["manual_weights"]
        iso_keys = [x["key"] for x in portable_isos]
        try:
            if isinstance(raw_mw, Mapping) and raw_mw:
                clean_mw: dict[str, float] = {}
                for mk, mv in raw_mw.items():
                    s_mk = _strip_local_path_to_basename(str(mk)) if ("/" in str(mk) or "\\" in str(mk)) else str(mk)
                    ck = slugify_partner_id(Path(s_mk).stem if "." in s_mk else s_mk).replace("-", "_")
                    clean_mw[ck] = clean_mw.get(ck, 0.0) + max(0.0, float(mv))
                target_keys = iso_keys if (iso_keys and all(k in clean_mw for k in iso_keys)) else list(clean_mw.keys())
                mw_out = normalize_manual_weights(clean_mw, keys=target_keys)["weights"]
            elif isinstance(raw_mw, Sequence) and not isinstance(raw_mw, (str, bytes)) and raw_mw:
                mw_out = normalize_manual_weights(raw_mw, keys=iso_keys if len(iso_keys) == len(raw_mw) else None)["weights"]
        except ValueError:
            mw_out = {}

    cgem_in = dict(recipe.get("cgem") or {})
    rt_in = dict(recipe.get("runtime") or {})
    mmproj_name = _strip_local_path_to_basename(str(recipe.get("mmproj_path") or recipe.get("mmproj_filename") or ""))

    doc: dict[str, Any] = {
        "contract": CGEM_RECIPE_CONTRACT,
        "process_name": ISOTOPE_FUSION_NAME,
        "technical_name": ISOTOPE_FUSION_TECHNICAL_NAME,
        "exported_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "partner_id": pid,
        "name": name,
        "role_label": str(recipe.get("role_label") or "Lab Partner").replace("\u2014", "-").strip(),
        "desk_motto": str(recipe.get("desk_motto") or "").replace("\u2014", "-").strip(),
        "is_lab_partner": bool(recipe.get("is_lab_partner", True)),
        "archetype_id": str(recipe.get("archetype_id") or "custom_blank").strip(),
        "backbone_id": str(recipe.get("backbone_id") or "custom").strip(),
        "generation": max(1, int(recipe.get("generation") or 1)),
        "ollama_base_name": str(recipe.get("ollama_base_name") or f"gem-partner-{pid}").strip().lower(),
        "formula_mode": "creative" if str(recipe.get("formula_mode") or "standard") == "creative" else "standard",
        "system_prompt": str(recipe.get("system_prompt") or "").replace("\u2014", "-").strip(),
        "mmproj_filename": mmproj_name,
        "isotopes": portable_isos,
        "use_manual_weights": use_mw,
        "manual_weights": mw_out,
        "cgem": {
            "tau": round(float(cgem_in.get("tau", 0.12)), 4),
            "temperature_power": round(float(cgem_in.get("temperature_power", 2.5)), 4),
            "min_score_floor": round(float(cgem_in.get("min_score_floor", 65.0)), 2),
            "max_single_share": round(float(cgem_in.get("max_single_share", 0.55)), 4),
            "karcher_iters": int(cgem_in.get("karcher_iters", 3)),
            "dot_threshold": float(cgem_in.get("dot_threshold", 0.9995)),
            "stream_row_chunk": int(cgem_in.get("stream_row_chunk", 2048)),
            "quant_type": str(cgem_in.get("quant_type", "Q4_K_M")),
        },
        "runtime": {
            "temperature": round(float(rt_in.get("temperature", 0.40)), 2),
            "top_p": round(float(rt_in.get("top_p", 0.90)), 2),
            "top_k": int(rt_in.get("top_k", 40)),
            "repeat_penalty": round(float(rt_in.get("repeat_penalty", 1.07)), 2),
            "num_ctx": int(rt_in.get("num_ctx", 2048)),
        },
        "audition_tasks": aud_norm,
        "heldout_tasks": ho_norm,
        "constitutional": constitutional_metadata(),
    }
    doc["recipe_sha384"] = canonical_sha384(doc)
    return doc


def scan_text_for_publish_hygiene(text: str) -> dict[str, Any]:
    """Fail-closed publish hygiene scanner checking for secrets, local paths, PII, em dashes, and hype."""
    body = str(text or "")
    em_count = len(_EM_DASH_RE.findall(body))
    raw_priv = _PUBLISH_SECRET_PII_RE.findall(body)
    # Mask matched secrets/PII so error messages never echo raw tokens
    privacy_hits: list[str] = []
    for hit in raw_priv:
        s = str(hit)
        if len(s) > 12:
            privacy_hits.append(f"{s[:6]}...{s[-3:]}")
        else:
            privacy_hits.append(s)
    hype_hits = sorted({str(h) for h in _HYPE_SLOP_RE.findall(body)})

    blocking: list[str] = []
    if privacy_hits:
        blocking.append(f"Detected {len(privacy_hits)} local path / secret / PII pattern(s): {', '.join(privacy_hits[:5])}")
    if em_count > 0:
        blocking.append(f"Detected {em_count} U+2014 em dash character(s); replace with plain punctuation.")

    warnings: list[str] = []
    if hype_hits:
        warnings.append(f"Hype terminology flagged: {', '.join(hype_hits[:6])}")

    return {
        "clean": len(blocking) == 0,
        "blocking_issues": blocking,
        "warnings": warnings,
        "em_dash_count": em_count,
        "privacy_hits": privacy_hits,
        "hype_hits": hype_hits,
    }


def export_cgem_recipe(
    recipe: Mapping[str, Any],
    out_path: str | Path,
) -> dict[str, Any]:
    """Export a portable, zero-PII, SHA-384 sealed `.cgem.json` recipe file."""
    doc = sanitize_cgem_recipe_for_export(recipe)
    serialized = json.dumps(doc, indent=2, ensure_ascii=True) + "\n"
    hy = scan_text_for_publish_hygiene(serialized)
    if not hy["clean"]:
        raise ValueError("Recipe export blocked by hygiene guard: " + "; ".join(hy["blocking_issues"]))

    target = Path(out_path).expanduser()
    if target.is_dir():
        target = target / f"{doc['partner_id']}.cgem.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(serialized, encoding="utf-8")
    tmp.replace(target)
    return {
        "ok": True,
        "path": str(target),
        "recipe_sha384": doc["recipe_sha384"],
        "hygiene": hy,
        "recipe": doc,
    }


def load_cgem_recipe(path: str | Path) -> dict[str, Any]:
    """Load, verify SHA-384 integrity, and validate a portable `.cgem.json` recipe file."""
    p = Path(path).expanduser()
    if not p.is_file():
        raise FileNotFoundError(f"CGEM recipe file not found: {p}")
    raw_text = p.read_text(encoding="utf-8")
    hy = scan_text_for_publish_hygiene(raw_text)
    raw = json.loads(raw_text)
    if not isinstance(raw, dict):
        raise ValueError("Invalid .cgem.json recipe: top-level JSON must be an object.")
    contract = str(raw.get("contract") or "")
    if contract and contract != CGEM_RECIPE_CONTRACT:
        raise ValueError(f"Unsupported CGEM recipe contract: {contract!r}")

    claimed_sha = str(raw.get("recipe_sha384") or "").strip()
    check_copy = dict(raw)
    check_copy.pop("recipe_sha384", None)
    computed_sha = canonical_sha384(check_copy)
    sha_valid = bool(claimed_sha) and (claimed_sha == computed_sha)

    warnings: list[str] = list(hy.get("warnings") or [])
    if claimed_sha and not sha_valid:
        warnings.append("SHA-384 fingerprint mismatch: recipe was edited after export.")
    if not hy["clean"]:
        warnings.extend(hy["blocking_issues"])

    aud_tasks = [
        normalize_task_entry(t, default_prefix="aud", index=i)
        for i, t in enumerate(raw.get("audition_tasks") or [], 1)
    ]
    ho_tasks = [
        normalize_task_entry(t, default_prefix="ho", index=i)
        for i, t in enumerate(raw.get("heldout_tasks") or [], 1)
    ]

    normalized = dict(raw)
    normalized["audition_tasks"] = aud_tasks
    normalized["heldout_tasks"] = ho_tasks
    normalized["name"] = str(raw.get("name") or "Imported Partner").replace("\u2014", "-").strip()
    normalized["partner_id"] = slugify_partner_id(str(raw.get("partner_id") or normalized["name"]))

    return {
        "ok": True,
        "path": str(p),
        "contract": contract or CGEM_RECIPE_CONTRACT,
        "sha384_valid": sha_valid,
        "claimed_sha384": claimed_sha,
        "computed_sha384": computed_sha,
        "hygiene": hy,
        "warnings": warnings,
        "recipe": normalized,
    }


def _validate_hf_repo_id(repo_id: str) -> tuple[bool, str]:
    rid = str(repo_id or "").strip()
    if not _HF_REPO_ID_RE.match(rid):
        return False, "Repo ID must be '<owner>/<model-name>' using alphanumeric, '.', '_', or '-' characters."
    owner = rid.split("/", 1)[0].lower()
    if owner == "nicholas-kloster":
        return False, "Legacy namespace 'Nicholas-Kloster' is blocked by account policy."
    return True, ""


def build_partner_hf_model_card(
    partner: Mapping[str, Any],
    *,
    repo_id: str = "",
    license_id: str = "apache-2.0",
) -> dict[str, Any]:
    """Generate a sanitized, SHA-384 grounded Hugging Face README.md model card for a Lab Partner."""
    name = str(partner.get("name") or partner.get("partner_id") or "Lab Partner").replace("\u2014", "-").strip()
    role = str(partner.get("role_label") or "Computational Research Partner").replace("\u2014", "-").strip()
    motto = str(partner.get("desk_motto") or "").replace("\u2014", "-").strip()
    arch = str(partner.get("architecture") or partner.get("vendor_family") or "gguf").strip()
    fam = str(partner.get("vendor_family") or arch).strip()
    gen = int(partner.get("generation") or 1)
    method = str(partner.get("merge_method") or "riemannian_karcher_slerp").strip()
    n_tensors = int(partner.get("merged_tensors") or 0)
    nan_cnt = int(partner.get("nan_count") or 0)
    rms_ratio = float(partner.get("mean_rms_ratio") or 1.0)
    promoted = bool(partner.get("promoted_to_latest", False))
    hold_reasons = [str(x).replace("\u2014", "-") for x in (partner.get("hold_reasons") or [])]
    receipt_sha = str(partner.get("receipt_sha384") or "unsealed")
    ollama_tag = str(partner.get("ollama_tag") or "").strip()

    weights = dict(partner.get("applied_weights") or {})
    weight_lines: list[str] = []
    for k, v in sorted(weights.items(), key=lambda kv: float(kv[1]), reverse=True):
        safe_k = _strip_local_path_to_basename(str(k))
        wf = float(v)
        status = "pruned (w=0)" if wf <= 1e-6 else f"{wf * 100.0:.2f}%"
        weight_lines.append(f"| `{safe_k}` | `{wf:.4f}` | {status} |")
    if not weight_lines:
        weight_lines.append("| `(none recorded)` | `1.0000` | single artifact |")

    score = float(partner.get("heldout_mean_score") or 0.0)
    pass_cnt = int(partner.get("heldout_pass_count") or 0)
    n_tasks = int(partner.get("heldout_n_tasks") or 0)
    phi4 = float(partner.get("mean_phi4") or 0.0)
    a_tau = float(partner.get("mean_a_tau") or 0.0)
    mc = dict(partner.get("mcnemar") or {})
    rp = dict(partner.get("runtime_params") or {})

    status_line = "PROMOTED (`:latest`)" if promoted else f"HELD (`{ollama_tag or ':v' + str(gen)}` - {', '.join(hold_reasons) or 'awaiting gate sign-off'})"
    eval_block = ""
    if n_tasks > 0 or score > 0.0:
        mc_str = (
            f"b01={mc.get('b01_post_wins', 0)}, b10={mc.get('b10_pre_wins', 0)}, "
            f"exact McNemar p={mc.get('mcnemar_exact_p', 1.0)}"
            if mc
            else "not recorded"
        )
        eval_block = (
            "\n## Disjoint Held-Out Evaluation & Token Optics\n\n"
            f"- **Held-Out Mean Score:** `{score:.2f} / 100` (`{pass_cnt}/{n_tasks}` tasks passed)\n"
            f"- **Quartic Sharpness (`Phi_4`):** `{phi4:.4f}` | **Accessible Volume (`A_0.12`):** `{a_tau:.4f}`\n"
            f"- **Paired McNemar Discordant Pairs:** {mc_str}\n"
        )

    rt_rows = "\n".join(f"- `{k}`: `{v}`" for k, v in sorted(rp.items())) if rp else "- Defaults applied via Ollama Modelfile"

    clean_lic = re.sub(r"[^a-zA-Z0-9._-]", "", str(license_id or "apache-2.0")) or "apache-2.0"
    title_line = f"# {name} (Gen {gen})" + (f" · `{repo_id}`" if repo_id else "")

    md = f"""---
license: {clean_lic}
pipeline_tag: text-generation
tags:
  - gguf
  - isotope-fusion
  - cgem
  - gem
  - nuclide-research
  - {slugify_partner_id(fam)}
---

{title_line}

**Role:** {role}
{f'**Operating Rule:** {motto}' if motto else ''}

Built with **Isotope Fusion (Calibration-Guided Evolutionary Merging, CGEM)** inside **GEM** by **Nuclide Research |||**.

## Build Geometry & Verification Receipt

- **Promotion Gate Status:** {status_line}
- **Architecture / Family:** `{arch}` (`{fam}`)
- **Merge Method:** `{method}`
- **Merged Tensors:** `{n_tensors}` | **Non-Finite Counts:** `NaN={nan_cnt}`, `Inf=0` | **Mean RMS Ratio:** `{rms_ratio:.4f}`
- **Vision Projector Attached:** `{'true' if partner.get('vision_attached') else 'false'}`
- **Receipt SHA-384:** `{receipt_sha}`

## Isotope Weight Allocation

| Isotope | Weight | Share |
| :--- | ---: | :--- |
{chr(10).join(weight_lines)}
{eval_block}
## Runtime Inference Parameters

{rt_rows}

## Scope & Constitutional Invariants

This artifact is a computational research weight profile built for local open-weight evaluation and cross-family verification (`gamma_ID = 0`).

- `advisory_only=True`
- `clinical_action_authorized=False`
- `cure_claim=False`
- `wet_lab_validation_required=True`
- `sentience_claimed=False`
- `zoe_clone_claimed=False`
- `l5_agi_qualified=False`

Published by **Nuclide Research |||** · `measurement != evidence != belief update != action`
"""
    md = md.replace("\u2014", "-")
    hy = scan_text_for_publish_hygiene(md)
    return {
        "markdown": md,
        "hygiene": hy,
        "card_sha384": canonical_sha384({"markdown": md}),
    }


def _find_partner_gguf_for_publish(partner: Mapping[str, Any]) -> Optional[Path]:
    """Locate the partner's runtime GGUF cleanly from report_path or modelfile_path if present."""
    rep_p = Path(str(partner.get("report_path") or ""))
    if rep_p.is_file():
        try:
            rep = json.loads(rep_p.read_text(encoding="utf-8"))
            for key in ("runtime_gguf", "master_q8_gguf", "patched_gguf"):
                cand = Path(str(rep.get(key) or ""))
                if cand.is_file():
                    return cand
        except Exception:
            pass
    mf_p = Path(str(partner.get("modelfile_path") or ""))
    if mf_p.is_file():
        try:
            for line in mf_p.read_text(encoding="utf-8", errors="ignore").splitlines():
                s = line.strip()
                if s.upper().startswith("FROM "):
                    cand = Path(s[5:].strip())
                    if cand.is_file() and cand.suffix.lower() == ".gguf":
                        return cand
        except Exception:
            pass
    return None


def publish_partner_to_huggingface(
    partner_id: str,
    repo_id: str,
    *,
    registry: Optional[LabPartnerRegistry] = None,
    dry_run: bool = True,
    private: bool = False,
    include_gguf: bool = False,
    license_id: str = "apache-2.0",
    token: Optional[str] = None,
    upload_fn: Optional[Callable[..., Mapping[str, Any]]] = None,
) -> dict[str, Any]:
    """Publish (or dry-run preview) a Lab Partner model card, portable .cgem.json recipe, and optional GGUF to Hugging Face.

    Safety guarantees:
      - Dry-run preview by default (`dry_run=True`); performs zero network writes unless explicitly confirmed.
      - Fail-closed hygiene scanner blocks any `/home/<user>`, `/Users/<user>`, email, secret token, or `U+2014` em dash.
      - Raw HF access tokens are never returned in results or written to registry files.
    """
    ok_rid, rid_err = _validate_hf_repo_id(repo_id)
    if not ok_rid:
        return {"ok": False, "dry_run": bool(dry_run), "error": rid_err, "constitutional": constitutional_metadata()}

    reg = registry or LabPartnerRegistry()
    partner = reg.get_partner(partner_id)
    if partner is None:
        return {
            "ok": False,
            "dry_run": bool(dry_run),
            "error": f"Unknown Lab Partner '{partner_id}'.",
            "constitutional": constitutional_metadata(),
        }

    card = build_partner_hf_model_card(partner, repo_id=repo_id.strip(), license_id=license_id)
    recipe_doc = sanitize_cgem_recipe_for_export({
        "partner_id": partner.get("partner_id"),
        "name": partner.get("name"),
        "role_label": partner.get("role_label"),
        "desk_motto": partner.get("desk_motto"),
        "is_lab_partner": partner.get("is_lab_partner", True),
        "archetype_id": partner.get("archetype_id", "custom_blank"),
        "generation": partner.get("generation", 1),
        "ollama_base_name": str(partner.get("ollama_latest") or partner.get("ollama_tag") or "").split(":", 1)[0],
        "isotopes": [
            {"key": str(k), "name": _strip_local_path_to_basename(str(k)), "architecture": str(partner.get("architecture") or "")}
            for k in (partner.get("applied_weights") or {}).keys()
        ],
        "use_manual_weights": bool(partner.get("applied_weights")),
        "manual_weights": dict(partner.get("applied_weights") or {}),
        "cgem": dict(partner.get("cgem_params") or {}),
        "runtime": dict(partner.get("runtime_params") or {}),
    })
    recipe_text = json.dumps(recipe_doc, indent=2, ensure_ascii=True) + "\n"
    recipe_hy = scan_text_for_publish_hygiene(recipe_text)

    combined_blocking = list(card["hygiene"]["blocking_issues"]) + [
        f"[recipe.cgem.json] {x}" for x in recipe_hy["blocking_issues"]
    ]
    combined_warnings = list(card["hygiene"]["warnings"]) + list(recipe_hy["warnings"])
    hygiene = {
        "clean": len(combined_blocking) == 0,
        "blocking_issues": combined_blocking,
        "warnings": combined_warnings,
        "em_dash_count": card["hygiene"]["em_dash_count"] + recipe_hy["em_dash_count"],
        "privacy_hits": card["hygiene"]["privacy_hits"] + recipe_hy["privacy_hits"],
        "hype_hits": sorted(set(card["hygiene"]["hype_hits"] + recipe_hy["hype_hits"])),
    }

    staged_files: list[dict[str, Any]] = [
        {
            "path_in_repo": "README.md",
            "kind": "model_card",
            "size_bytes": len(card["markdown"].encode("utf-8")),
            "sha384": card["card_sha384"],
            "content_bytes": card["markdown"].encode("utf-8"),
        },
        {
            "path_in_repo": "recipe.cgem.json",
            "kind": "cgem_recipe",
            "size_bytes": len(recipe_text.encode("utf-8")),
            "sha384": recipe_doc["recipe_sha384"],
            "content_bytes": recipe_text.encode("utf-8"),
        },
    ]

    gguf_note = ""
    if include_gguf:
        gguf_path = _find_partner_gguf_for_publish(partner)
        if gguf_path is not None:
            staged_files.append({
                "path_in_repo": gguf_path.name,
                "kind": "gguf_weights",
                "local_path": str(gguf_path),
                "size_bytes": gguf_path.stat().st_size,
                "sha384": file_sha384(gguf_path),
            })
        else:
            gguf_note = "Requested --include-gguf, but no local runtime GGUF file was found for this partner; staging card + recipe only."
            combined_warnings.append(gguf_note)

    tok = _resolve_hf_token(token)
    tok_masked = f"{tok[:3]}...{tok[-4:]}" if len(tok) > 8 else ("***" if tok else "")
    repo_url = f"https://huggingface.co/{repo_id.strip()}"

    manifest_public = [
        {
            "path_in_repo": f["path_in_repo"],
            "kind": f["kind"],
            "size_bytes": f["size_bytes"],
            "sha384": f["sha384"],
        }
        for f in staged_files
    ]
    total_upload_bytes = sum(int(f["size_bytes"]) for f in manifest_public)

    if not hygiene["clean"]:
        return {
            "ok": False,
            "contract": HF_PUBLISH_CONTRACT,
            "dry_run": bool(dry_run),
            "blocked_by_hygiene": True,
            "partner_id": partner_id,
            "repo_id": repo_id.strip(),
            "repo_url": repo_url,
            "private": bool(private),
            "token_available": bool(tok),
            "token_masked": tok_masked,
            "files": manifest_public,
            "total_upload_bytes": total_upload_bytes,
            "hygiene": hygiene,
            "model_card_markdown": card["markdown"],
            "error": "Publish blocked by fail-closed hygiene check: " + "; ".join(hygiene["blocking_issues"]),
            "constitutional": constitutional_metadata(),
        }

    if dry_run:
        return {
            "ok": True,
            "contract": HF_PUBLISH_CONTRACT,
            "dry_run": True,
            "blocked_by_hygiene": False,
            "partner_id": partner_id,
            "repo_id": repo_id.strip(),
            "repo_url": repo_url,
            "private": bool(private),
            "token_available": bool(tok),
            "token_masked": tok_masked,
            "files": manifest_public,
            "total_upload_bytes": total_upload_bytes,
            "hygiene": hygiene,
            "model_card_markdown": card["markdown"],
            "recipe_sha384": recipe_doc["recipe_sha384"],
            "card_sha384": card["card_sha384"],
            "gguf_note": gguf_note,
            "constitutional": constitutional_metadata(),
        }

    if upload_fn is None and not tok:
        return {
            "ok": False,
            "contract": HF_PUBLISH_CONTRACT,
            "dry_run": False,
            "blocked_by_hygiene": False,
            "partner_id": partner_id,
            "repo_id": repo_id.strip(),
            "repo_url": repo_url,
            "token_available": False,
            "hygiene": hygiene,
            "error": "No Hugging Face access token configured. Link a token in GEM Hugging Face Hub or set HF_TOKEN.",
            "constitutional": constitutional_metadata(),
        }

    if upload_fn is not None:
        up_res = dict(upload_fn(
            repo_id=repo_id.strip(),
            files=staged_files,
            token=tok,
            private=bool(private),
        ))
        if not up_res.get("ok", True):
            return {
                "ok": False,
                "contract": HF_PUBLISH_CONTRACT,
                "dry_run": False,
                "partner_id": partner_id,
                "repo_id": repo_id.strip(),
                "repo_url": repo_url,
                "error": str(up_res.get("error") or "Upload callback failed."),
                "constitutional": constitutional_metadata(),
            }
        commit_url = str(up_res.get("commit_url") or repo_url)
    else:
        try:
            from huggingface_hub import HfApi  # type: ignore
        except ImportError:
            return {
                "ok": False,
                "contract": HF_PUBLISH_CONTRACT,
                "dry_run": False,
                "partner_id": partner_id,
                "repo_id": repo_id.strip(),
                "repo_url": repo_url,
                "error": "Optional dependency `huggingface_hub` is not installed (`pip install huggingface_hub`).",
                "constitutional": constitutional_metadata(),
            }
        api = HfApi(token=tok)
        api.create_repo(repo_id=repo_id.strip(), repo_type="model", private=bool(private), exist_ok=True)
        commit_url = repo_url
        for item in staged_files:
            payload = item.get("local_path") or io.BytesIO(item["content_bytes"])
            info = api.upload_file(
                path_or_fileobj=payload,
                path_in_repo=item["path_in_repo"],
                repo_id=repo_id.strip(),
                repo_type="model",
                commit_message=f"Publish GEM Lab Partner {partner.get('name', partner_id)} ({item['path_in_repo']})",
            )
            if isinstance(info, str) and info.startswith("http"):
                commit_url = info
            elif getattr(info, "commit_url", ""):
                commit_url = str(info.commit_url)

    # Record non-secret publication provenance on partner registry record
    updated = dict(partner)
    updated["hf_published"] = {
        "repo_id": repo_id.strip(),
        "repo_url": repo_url,
        "commit_url": commit_url,
        "private": bool(private),
        "published_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "card_sha384": card["card_sha384"],
        "recipe_sha384": recipe_doc["recipe_sha384"],
        "files_uploaded": [f["path_in_repo"] for f in manifest_public],
    }
    reg.upsert_partner(updated)

    return {
        "ok": True,
        "contract": HF_PUBLISH_CONTRACT,
        "dry_run": False,
        "blocked_by_hygiene": False,
        "partner_id": partner_id,
        "repo_id": repo_id.strip(),
        "repo_url": repo_url,
        "commit_url": commit_url,
        "private": bool(private),
        "token_available": bool(tok),
        "token_masked": tok_masked,
        "files": manifest_public,
        "total_upload_bytes": total_upload_bytes,
        "hygiene": hygiene,
        "card_sha384": card["card_sha384"],
        "recipe_sha384": recipe_doc["recipe_sha384"],
        "constitutional": constitutional_metadata(),
    }
