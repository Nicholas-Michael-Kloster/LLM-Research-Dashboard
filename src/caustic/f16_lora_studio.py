"""Mixed-Precision Q4_0 + F16 LoRA Fine-Tune & Patch Studio for GEM (Counterexample F14 Fix).

Unifies two deterministic workflows inside GEM's Models -> Create Models panel and CLI:
  1. Pure-NumPy Mixed-Precision Patching (`patch` mode, zero PyTorch required):
     - Audits Counterexample F14 Q4_0 vs. F16 cosine retention across adapter tensors.
     - Vets the base GGUF statically (0 critical findings) and enforces GEM's fail-closed
       pre-flight disk-space guard before writing weights.
     - Rewrites untouched base tensors verbatim (Q4_0 / Q8_0 / Q6_K / F16 / F32) while
       upgrading ONLY LoRA-patched tensors to exact F16 (`ggml_type=1`, cos > 0.999).
     - Optionally emits a standalone llama.cpp unquantized F16 LoRA adapter (`write_f16_lora_gguf`).
     - Registers the patched model in Ollama and graduates it directly onto the Lab Partners bench.
  2. PyTorch CPU/GPU Rank-r LoRA Training (`train` mode, optional `torch` + `transformers`):
     - Validates domain JSONL pairs (hygiene, zero secrets/PII, SHA-384 fingerprint).
     - Trains fp32 rank-r LoRA adapters on upper attention projections over a frozen bf16 base,
       saves `.lora.npz`, audits F14 retention, and chains into Mixed-Precision F16 patching.

Functional framing only (`advisory_only=True`, `sentience_claimed=False`).
Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import gc
import importlib.util
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import threading
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gguf_patch import (
    GGUF_PATCH_CONTRACT,
    HF_PROJ_TO_GGUF_SUB,
    dequant_q4_0_blocks,
    dequant_q5_0_blocks,
    dequant_q8_0_blocks,
    file_sha384,
    ggml_tensor_nbytes,
    measure_q4_0_vs_f16_lora_retention,
    parse_gguf_header,
    verify_f16_lora_gguf,
    write_f16_lora_gguf,
    write_mixed_precision_f16_gguf,
)
from .isotope_fusion_studio import (
    InsufficientDiskSpaceError,
    LabPartnerRegistry,
    SUPPORTED_BACKBONES,
    build_partner_modelfile,
    check_fusion_disk_budget,
    get_lab_partners_weights_root,
    normalize_vendor_family,
    slugify_partner_id,
)
from .lauren_director import LaurenEvolutionLedger, register_ollama_model
from .supply_chain_vet import scan_gguf_supply_chain

F16_LORA_STUDIO_CONTRACT: str = "gem-mixed-f16-lora-studio/v1.0"

_EM_DASH_RE = re.compile("\u2014")
_SECRET_RE = re.compile(
    r"(?:hf_[A-Za-z0-9]{16,}|sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|"
    r"BEGIN\s+(?:RSA|EC|OPENSSH)\s+PRIVATE\s+KEY|\b\d{3}-\d{2}-\d{4}\b)",
    re.I,
)

LORA_STARTER_DATASETS: dict[str, dict[str, Any]] = {
    "calibration_engineering": {
        "id": "calibration_engineering",
        "name": "Calibration & Distributional Math (Starter)",
        "description": "Clean-room Python and prose pairs for A_tau, Phi_4, Counterexample F14, and Selective Abstention.",
        "system_prompt": (
            "You are a Calibration Engineering lab partner in GEM. "
            "Write exact verified Python and Frontier AI Lab explanations with zero U+2014 em dashes, "
            "zero hype superlatives, and strictly advisory-only computational framing."
        ),
        "pairs": [
            {
                "prompt": "Explain Counterexample F14 and why mixed-precision Q4_0 + F16 LoRA patching preserves small weight updates.",
                "response": (
                    "Under Counterexample F14, merging a small rank-8 LoRA delta (||dW||_rms ~ 4e-4) back into 4-bit Q4_0 "
                    "weights erases over 90% of the update direction because Q4_0 step sizes exceed update magnitudes. "
                    "Keeping untouched tensors in Q4_0 while upgrading patched projections to F16 preserves cosine retention "
                    "above 0.999 with zero runtime adapter overhead."
                ),
            },
            {
                "prompt": "Write a Python function `def accessible_volume(probs, tau=0.12):` implementing strict superlevel support A_tau(p).",
                "response": (
                    "```python\n"
                    "def accessible_volume(probs, tau=0.12):\n"
                    "    if not probs or any(p < 0 for p in probs):\n"
                    "        raise ValueError('invalid probabilities')\n"
                    "    s = float(sum(probs))\n"
                    "    if s <= 0.0:\n"
                    "        raise ValueError('zero total mass')\n"
                    "    return sum(1 for p in probs if (p / s) > tau)\n"
                    "```"
                ),
            },
            {
                "prompt": "Distinguish Overconfident Error from Multi-Modal Support using A_tau(p) and Phi_4(p).",
                "response": (
                    "Multi-Modal Support occurs when A_tau(p) >= 2 shows multiple plausible outcomes above threshold tau, "
                    "signaling epistemic ambiguity where Selective Abstention is appropriate. "
                    "An Overconfident Error occurs when quartic sharpness Phi_4(p) = M_4^(1/4) concentrates near 1.0 on an "
                    "incorrect answer, requiring cross-family Reference Peer verification under gamma_ID = 0."
                ),
            },
            {
                "prompt": "Write a Python function `def quartic_sharpness(probs):` returning Phi_4(p) = (sum p_i^4)^(1/4).",
                "response": (
                    "```python\n"
                    "def quartic_sharpness(probs):\n"
                    "    s = float(sum(probs))\n"
                    "    if s <= 0.0:\n"
                    "        raise ValueError('empty distribution')\n"
                    "    ps = [float(p) / s for p in probs]\n"
                    "    return float(sum(p ** 4 for p in ps) ** 0.25)\n"
                    "```"
                ),
            },
        ],
    },
    "frontier_technical_writing": {
        "id": "frontier_technical_writing",
        "name": "Frontier Technical Copy & Review (Starter)",
        "description": "Direct, zero-hype, Halbwachs-style technical writing and honest counterexample reporting.",
        "system_prompt": (
            "You are a Frontier Technical Writer lab partner in GEM. "
            "Lead with the concrete invariant and verified denominator, keep prose concise, "
            "and avoid hype superlatives and U+2014 em dashes."
        ),
        "pairs": [
            {
                "prompt": "Rewrite this hype sentence cleanly: 'Our revolutionary AI seamlessly unleashes game-changing accuracy!'",
                "response": (
                    "In paired evaluation across 120 held-out prompts, selective abstention reduced overconfident errors "
                    "from 18/120 to 6/120 while deferring 14 ambiguous items for review."
                ),
            },
            {
                "prompt": "State the four-stage epistemic firewall and why it matters in automated verification.",
                "response": (
                    "The epistemic firewall enforces measurement != evidence != belief update != action. "
                    "Separating raw logprob telemetry from matched baseline comparisons, calibration updates, and "
                    "human-approved actions prevents single-number metrics from triggering unverified side effects."
                ),
            },
            {
                "prompt": "Write a 2-sentence honest limit block for a local 4B model benchmark.",
                "response": (
                    "Results apply only to the tested 4B open-weight checkpoints under temperature 0.25 and fixed tau=0.12. "
                    "Outputs remain strictly advisory computational telemetry and do not establish general capability or clinical safety."
                ),
            },
            {
                "prompt": "Why should a benchmark report publish McNemar discordant pairs alongside headline accuracy?",
                "response": (
                    "Aggregate accuracy hides whether a new model fixes hard failures or merely trades old wins for new regressions. "
                    "Reporting paired discordant counts (b01 new wins vs. b10 regressions) with exact two-sided McNemar p exposes net gain."
                ),
            },
        ],
    },
}


def inspect_lora_environment(
    *,
    weights_root: Optional[str | Path] = None,
    disk_usage_fn: Callable[[str | os.PathLike[str]], Any] = shutil.disk_usage,
) -> dict[str, Any]:
    """Report readiness for pure-NumPy Mixed-F16 patching vs. optional PyTorch LoRA training."""
    has_torch = importlib.util.find_spec("torch") is not None
    has_transformers = importlib.util.find_spec("transformers") is not None
    wroot = Path(weights_root).expanduser() if weights_root is not None else get_lab_partners_weights_root()
    budget = check_fusion_disk_budget(wroot, reserve_bytes=0, disk_usage_fn=disk_usage_fn)
    return {
        "contract": F16_LORA_STUDIO_CONTRACT,
        "patch_mode_ready": True,
        "train_mode_ready": bool(has_torch and has_transformers),
        "numpy_ready": True,
        "torch_ready": has_torch,
        "transformers_ready": has_transformers,
        "train_install_hint": "" if (has_torch and has_transformers) else "Install PyTorch + Transformers (`pip install torch transformers`) for local JSONL training; Pure-NumPy Mixed-F16 `.npz` patching works without PyTorch.",
        "weights_root": str(wroot),
        "free_gb": float(budget["free_gb"]),
        "low_disk_warning": float(budget["free_gb"]) < 5.0,
        "starter_datasets": list(LORA_STARTER_DATASETS.keys()),
        "constitutional": constitutional_metadata(),
    }


def _extract_prompt_response(row: Mapping[str, Any]) -> tuple[str, str]:
    if "prompt" in row and "response" in row:
        return str(row["prompt"] or "").strip(), str(row["response"] or "").strip()
    if "instruction" in row and "output" in row:
        inp = str(row.get("input") or "").strip()
        p = f"{str(row['instruction']).strip()}\n{inp}".strip() if inp else str(row["instruction"]).strip()
        return p, str(row["output"] or "").strip()
    if "messages" in row and isinstance(row["messages"], list):
        users = [str(m.get("content") or "").strip() for m in row["messages"] if isinstance(m, dict) and m.get("role") == "user"]
        assts = [str(m.get("content") or "").strip() for m in row["messages"] if isinstance(m, dict) and m.get("role") == "assistant"]
        if users and assts:
            return "\n".join(users).strip(), assts[-1].strip()
    return "", ""


def validate_lora_jsonl(path: str | Path) -> dict[str, Any]:
    """Validate a JSONL LoRA training dataset for format, hygiene, zero secrets, and SHA-384."""
    p = Path(path).expanduser()
    if not p.is_file():
        return {"ok": False, "path": str(p), "error": f"Dataset file not found: {p}", "pair_count": 0}

    pairs: list[dict[str, str]] = []
    errors: list[str] = []
    em_dash_rows = 0
    secret_hits: list[int] = []
    seen_prompts: set[str] = set()
    dup_count = 0
    total_words = 0

    raw_bytes = p.read_bytes()
    lines = raw_bytes.decode("utf-8", errors="replace").splitlines()
    for idx, raw_line in enumerate(lines, 1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"line {idx}: invalid JSON ({exc.msg})")
            continue
        if not isinstance(obj, dict):
            errors.append(f"line {idx}: expected JSON object")
            continue
        prompt, response = _extract_prompt_response(obj)
        if not prompt or not response:
            errors.append(f"line {idx}: missing prompt/response (or instruction/output or messages)")
            continue
        if _EM_DASH_RE.search(response):
            em_dash_rows += 1
        if _SECRET_RE.search(prompt) or _SECRET_RE.search(response):
            secret_hits.append(idx)
        key = prompt.lower()
        if key in seen_prompts:
            dup_count += 1
        seen_prompts.add(key)
        total_words += len(prompt.split()) + len(response.split())
        ep_mode = str(obj.get("epistemic_mode") or "verified").strip().lower()
        if int(obj.get("u") or 0) == 1:
            ep_mode = "ambiguous"
        pair_rec: dict[str, str] = {"prompt": prompt, "response": response}
        if ep_mode == "ambiguous":
            pair_rec["epistemic_mode"] = "ambiguous"
        pairs.append(pair_rec)

    if secret_hits:
        errors.append(f"potential secret/PII detected on line(s): {secret_hits[:10]}")
    if len(pairs) < 2:
        errors.append(f"need at least 2 valid prompt/response pairs, got {len(pairs)}")

    avg_words = round(total_words / max(1, len(pairs)), 1)
    report: dict[str, Any] = {
        "ok": len(errors) == 0,
        "contract": F16_LORA_STUDIO_CONTRACT,
        "path": str(p),
        "pair_count": len(pairs),
        "duplicate_prompts": dup_count,
        "em_dash_rows": em_dash_rows,
        "secret_hits": secret_hits[:10],
        "avg_words_per_pair": avg_words,
        "est_tokens_per_pair": int(round(avg_words * 1.35)),
        "dataset_sha384": file_sha384(p),
        "errors": errors[:20],
        "pairs": pairs,
    }
    return report


def export_starter_jsonl(dataset_id: str, dst_path: str | Path) -> dict[str, Any]:
    """Write a bundled clean-room starter dataset to `dst_path` in JSONL format."""
    ds = LORA_STARTER_DATASETS.get(dataset_id)
    if ds is None:
        raise ValueError(f"Unknown starter dataset {dataset_id!r}; available: {sorted(LORA_STARTER_DATASETS)}")
    dst = Path(dst_path).expanduser()
    dst.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(pair, ensure_ascii=True) for pair in ds["pairs"]]
    dst.write_text("\n".join(lines) + "\n", encoding="utf-8")
    v = validate_lora_jsonl(dst)
    v["starter_id"] = dataset_id
    v["system_prompt"] = ds["system_prompt"]
    return v


def run_synthetic_f14_proof(
    *,
    shape: tuple[int, int] = (256, 256),
    dw_rms_target: float = 4e-4,
    seed: int = 42,
) -> dict[str, Any]:
    """Run a deterministic Counterexample F14 Q4_0 vs. F16 LoRA retention proof on synthetic weights."""
    rng = np.random.default_rng(int(seed))
    w0 = rng.normal(0.0, 0.04, size=shape).astype(np.float32)
    rank = 8
    a = rng.normal(0.0, 1.0, size=(rank, shape[1])).astype(np.float32)
    b = rng.normal(0.0, 1.0, size=(shape[0], rank)).astype(np.float32)
    dw = b @ a
    cur_rms = float(np.sqrt(np.mean(dw.astype(np.float64) ** 2)))
    if cur_rms > 1e-12:
        dw = (dw * (float(dw_rms_target) / cur_rms)).astype(np.float32)
    res = measure_q4_0_vs_f16_lora_retention(w0, dw)
    res["mode"] = "synthetic_counterexample_f14"
    res["seed"] = int(seed)
    res["rank"] = rank
    return res


def audit_f14_adapter_retention(
    base_gguf: str | Path,
    npz_path: str | Path,
    *,
    alpha: float = 16.0,
    rank: Optional[int] = None,
    max_tensors: int = 16,
) -> dict[str, Any]:
    """Audit exact Counterexample F14 Q4_0 vs. F16 cosine retention on real base GGUF + `.lora.npz`."""
    src = Path(base_gguf)
    kv, tensors, data_off, _raw_kv = parse_gguf_header(src)
    npz = np.load(Path(npz_path))
    patched_names = sorted({k.rsplit("__", 1)[0] for k in npz.files if k.endswith("__A")})
    if not patched_names:
        raise ValueError(f"No '<tensor>__A' LoRA adapter entries found in {npz_path}")

    rows: list[dict[str, Any]] = []
    missing: list[str] = []
    with src.open("rb") as fin:
        for name in patched_names[: max(1, int(max_tensors))]:
            if name not in tensors:
                missing.append(name)
                continue
            dims, gt, off = tensors[name]
            pt_shape = tuple(reversed(dims))
            fin.seek(data_off + off)
            raw = fin.read(ggml_tensor_nbytes(dims, gt))
            if gt == 2:
                w0 = dequant_q4_0_blocks(raw, pt_shape)
            elif gt == 6:
                w0 = dequant_q5_0_blocks(raw, pt_shape)
            elif gt == 8:
                w0 = dequant_q8_0_blocks(raw, pt_shape)
            elif gt == 1:
                w0 = np.frombuffer(raw, dtype=np.float16).astype(np.float32).reshape(pt_shape)
            elif gt == 0:
                w0 = np.frombuffer(raw, dtype=np.float32).copy().reshape(pt_shape)
            else:
                continue
            a = np.asarray(npz[f"{name}__A"], dtype=np.float32)
            b = np.asarray(npz[f"{name}__B"], dtype=np.float32)
            r_eff = int(rank) if rank is not None else int(a.shape[0])
            dw = (b @ a) * (float(alpha) / max(1, r_eff))
            if w0.shape != dw.shape or w0.size % 32 != 0:
                continue
            m = measure_q4_0_vs_f16_lora_retention(w0, dw)
            rows.append({
                "tensor": name,
                "source_ggml_type": int(gt),
                "shape": list(w0.shape),
                "dw_rms": m["dw_rms"],
                "q4_0_cos_retention": m["q4_0_cos_retention"],
                "f16_cos_retention": m["f16_cos_retention"],
                "f14_erasure_detected": m["f14_erasure_detected"],
            })

    mean_q4 = round(sum(r["q4_0_cos_retention"] for r in rows) / max(1, len(rows)), 6) if rows else 0.0
    mean_f16 = round(sum(r["f16_cos_retention"] for r in rows) / max(1, len(rows)), 6) if rows else 0.0
    erasure_count = sum(1 for r in rows if r["f14_erasure_detected"])

    report: dict[str, Any] = {
        "ok": len(rows) > 0 and len(missing) == 0,
        "contract": F16_LORA_STUDIO_CONTRACT,
        "gguf_patch_contract": GGUF_PATCH_CONTRACT,
        "base_gguf": str(src),
        "npz_path": str(npz_path),
        "architecture": str(kv.get("general.architecture") or ""),
        "audited_tensors": len(rows),
        "total_adapter_tensors": len(patched_names),
        "missing_in_base": missing,
        "mean_q4_0_cos_retention": mean_q4,
        "mean_f16_cos_retention": mean_f16,
        "f14_erasure_tensors": erasure_count,
        "recommend_mixed_f16": bool(erasure_count > 0 or mean_f16 > mean_q4),
        "items": rows,
        "constitutional": constitutional_metadata(),
    }
    report["receipt_sha384"] = canonical_sha384(report)
    return report


def export_npz_to_standalone_f16_lora_gguf(
    npz_path: str | Path,
    dst_path: str | Path,
    *,
    architecture: str,
    alpha: float = 16.0,
    rank: Optional[int] = None,
    adapter_name: str = "gem-f16-lora",
    base_model_name: str = "",
) -> dict[str, Any]:
    """Convert a `.lora.npz` (`<tensor>__A`, `<tensor>__B`) into a verified standalone F16 GGUF adapter."""
    npz = np.load(Path(npz_path))
    bases = sorted({k.rsplit("__", 1)[0] for k in npz.files if k.endswith("__A")})
    if not bases:
        raise ValueError(f"No '<tensor>__A' entries found in {npz_path}")
    lora_tensors: dict[str, np.ndarray] = {}
    inferred_rank = int(rank) if rank is not None else 0
    for base in bases:
        a = np.asarray(npz[f"{base}__A"], dtype=np.float16)  # (r, in_dim)
        b = np.asarray(npz[f"{base}__B"], dtype=np.float16)  # (out_dim, r)
        if inferred_rank <= 0:
            inferred_rank = int(a.shape[0])
        # gguf_patch.verify_f16_lora_gguf checks gguf_dims (reversed shape):
        # lora_a.ne1 == lora_b.ne0  =>  a_arr.shape=(r, in_dim) -> dims=(in_dim, r);
        # b_arr.shape=(out_dim, r) -> dims=(r, out_dim). Matches exactly!
        lora_tensors[f"{base}.lora_a"] = a
        lora_tensors[f"{base}.lora_b"] = b
    write_rec = write_f16_lora_gguf(
        dst_path,
        lora_tensors,
        architecture=architecture,
        alpha=float(alpha),
        rank=max(1, inferred_rank),
        adapter_name=adapter_name,
        base_model_name=base_model_name,
    )
    verify_rec = verify_f16_lora_gguf(dst_path)
    return {"write_receipt": write_rec, "verify_receipt": verify_rec, "ok": bool(verify_rec.get("ok"))}


def compute_lever3_epistemic_terms(
    logits_2d: Any,
    *,
    tau: float = 0.12,
    temp: float = 0.35,
    topk: int = 64,
    phi4_cap: float = 0.88,
    phi4_ambig_cap: float = 0.65,
    a_min_ambig: float = 2.0,
    is_ambiguous: bool = False,
) -> dict[str, Any]:
    """Theorem B25 + B26: Top-K Log-Space Smooth A_tilde_log^{(K)}(z) & Dual-Regime Phi_4(p).

    Uses the exact monotone log reparameterization `p_i > tau <=> log p_i > log tau`:
      A_tilde_log^{(K)}(z) = sum_{i in topK} sigmoid((log p_i - log tau) / temp)
    which (1) preserves 100% of superlevel tokens whenever K >= floor(1/tau), (2) has exact
    zero floor as p_i -> 0+ (suppressing O(|V|*sigmoid(-tau/T)) vocab tail noise to < 1e-12),
    and (3) cancels the vanishing `p_i` softmax factor since d(log p_i)/dz_i = 1 - p_i.
    """
    import torch
    import torch.nn.functional as F

    logp = F.log_softmax(logits_2d.float(), dim=-1)
    probs = logp.exp()
    phi4 = torch.pow(torch.clamp((probs ** 4).sum(dim=-1), min=1e-12), 0.25)
    k_eff = min(max(8, int(topk)), int(logp.shape[-1]))
    top_logp, _ = torch.topk(logp, k=k_eff, dim=-1)
    log_tau = math.log(max(1e-6, float(tau)))
    t_eff = max(1e-3, float(temp))
    a_tilde = torch.sigmoid((top_logp - log_tau) / t_eff).sum(dim=-1)

    if is_ambiguous:
        phi4_pen = torch.relu(phi4 - float(phi4_ambig_cap)).pow(2).mean()
        a_tilde_pen = torch.relu(float(a_min_ambig) - a_tilde).pow(2).mean()
    else:
        phi4_pen = torch.relu(phi4 - float(phi4_cap)).pow(2).mean()
        a_tilde_pen = torch.zeros((), dtype=phi4.dtype, device=phi4.device)

    return {
        "logp": logp,
        "probs": probs,
        "phi4": phi4,
        "a_tilde": a_tilde,
        "phi4_pen": phi4_pen,
        "a_tilde_pen": a_tilde_pen,
        "mean_phi4": float(phi4.mean().detach().item()),
        "mean_a_tilde": float(a_tilde.mean().detach().item()),
    }


def _train_pytorch_f16_lora_to_npz(
    *,
    hf_model_id: str,
    pairs: Sequence[Mapping[str, str]],
    out_npz: Path,
    system_prompt: str = "",
    rank: int = 8,
    alpha: float = 16.0,
    epochs: int = 2,
    lr: float = 3e-4,
    n_last_layers: int = 4,
    target_projections: Sequence[str] = ("q_proj", "v_proj", "o_proj"),
    max_seq_len: int = 256,
    threads: int = 4,
    seed: int = 42,
    kl_anchor_weight: float = 0.0,
    phi4_reg_weight: float = 0.0,
    phi4_cap: float = 0.88,
    kl_topk: int = 64,
    a_tilde_reg_weight: float = 0.0,
    a_tilde_tau: float = 0.12,
    a_tilde_temp: float = 0.35,
    a_tilde_topk: int = 64,
    a_min_ambig: float = 2.0,
    phi4_ambig_cap: float = 0.65,
    phi4_ambig_weight: float = 0.0,
    ambig_ce_weight: float = 0.0,
    on_progress: Optional[Callable[[dict[str, Any]], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> dict[str, Any]:
    """Train rank-r fp32 LoRA adapters over a frozen bf16 PyTorch base and export `.lora.npz`.

    Optionally enforces Lever-3 in-weight epistemic regularization (Theorems B25 & B26):
      - `kl_anchor_weight > 0`: Frozen-base KL trust-region anchor `KL(p_base || p_lora)`
        pre-cached at step 0 (when `lora_b == 0`, zero extra model copy) bounding `D_JS <= 0.5 * KL`.
      - `phi4_reg_weight > 0`: Differentiable Kloster quartic sharpness penalty on verified tokens
        `mean(ReLU(Phi_4(p_lora) - phi4_cap)^2)` where `Phi_4(p) = (sum p_i^4)^(1/4)`.
      - Dual-Regime Ambiguous Supervision (`epistemic_mode == "ambiguous"`, `u = 1`):
        gates CE by `ambig_ce_weight` (default `0.0`) and minimizes
        `phi4_ambig_weight * ReLU(Phi_4 - phi4_ambig_cap)^2 + a_tilde_reg_weight * ReLU(a_min_ambig - A_tilde^{(K)})^2`
        plus frozen-base KL to train multi-modal epistemic honesty directly into LoRA weights.
    """
    try:
        import torch
        import torch.nn as nn
        import torch.nn.functional as F
        from transformers import AutoModelForCausalLM, AutoTokenizer
    except ImportError as exc:
        raise RuntimeError(
            "PyTorch and transformers are required for local JSONL LoRA training. "
            "Install with `pip install torch transformers`, or switch to Pure-NumPy Patch Mode with an existing `.lora.npz`."
        ) from exc

    class _LoRALinear(nn.Module):
        def __init__(self, base: nn.Linear, r: int, alpha_val: float) -> None:
            super().__init__()
            self.base = base
            self.base.weight.requires_grad_(False)
            if self.base.bias is not None:
                self.base.bias.requires_grad_(False)
            self.r = int(r)
            self.alpha = float(alpha_val)
            self.scaling = float(alpha_val) / max(1, int(r))
            self.lora_a = nn.Parameter(torch.empty(self.r, base.in_features, dtype=torch.float32))
            self.lora_b = nn.Parameter(torch.zeros(base.out_features, self.r, dtype=torch.float32))
            nn.init.kaiming_uniform_(self.lora_a, a=math.sqrt(5))
            nn.init.zeros_(self.lora_b)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            out = self.base(x)
            delta = self.scaling * ((x.float() @ self.lora_a.t()) @ self.lora_b.t())
            return out + delta.to(out.dtype)

    def emit(stage: str, msg: str, frac: float) -> None:
        if on_progress is not None:
            on_progress({"stage": stage, "message": msg, "fraction": frac})

    torch.set_num_threads(max(1, int(threads)))
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)

    emit("lora_load", f"Loading PyTorch base {hf_model_id} (frozen bf16 + fp32 rank-{rank} LoRA)...", 0.12)
    tok = AutoTokenizer.from_pretrained(hf_model_id)
    model = AutoModelForCausalLM.from_pretrained(hf_model_id, dtype=torch.bfloat16)
    model.config.use_cache = False
    for p in model.parameters():
        p.requires_grad_(False)

    layers = getattr(getattr(model, "model", model), "layers", None)
    if layers is None:
        raise ValueError(f"Unsupported model architecture for LoRA wrapping: {type(model).__name__}")
    num_layers = len(layers)
    layer_indices = list(range(max(0, num_layers - max(1, int(n_last_layers))), num_layers))

    wrapped: list[tuple[int, str, _LoRALinear]] = []
    lora_params: list[nn.Parameter] = []
    for li in layer_indices:
        attn = layers[li].self_attn
        for pname in target_projections:
            if not hasattr(attn, pname):
                continue
            orig = getattr(attn, pname)
            if not isinstance(orig, nn.Linear):
                continue
            w = _LoRALinear(orig, r=rank, alpha_val=alpha)
            setattr(attn, pname, w)
            wrapped.append((li, pname, w))
            lora_params.extend([w.lora_a, w.lora_b])

    if not wrapped:
        raise ValueError(f"No matching attention projections {list(target_projections)} found to wrap.")

    enc: list[tuple[torch.Tensor, torch.Tensor, bool]] = []
    eos_id = getattr(tok, "eos_token_id", None)
    ambiguous_pair_count = 0
    for item in pairs:
        is_amb = str(item.get("epistemic_mode") or "verified").strip().lower() == "ambiguous"
        if is_amb:
            ambiguous_pair_count += 1
        msgs = []
        if system_prompt:
            msgs.append({"role": "system", "content": system_prompt})
        msgs.append({"role": "user", "content": str(item["prompt"])})
        if hasattr(tok, "apply_chat_template") and getattr(tok, "chat_template", None):
            p_text = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        else:
            p_text = f"{system_prompt}\nUser: {item['prompt']}\nAssistant: ".strip()
        p_ids = tok.encode(p_text, add_special_tokens=False)
        a_ids = tok.encode(str(item["response"]), add_special_tokens=False)
        if eos_id is not None:
            a_ids = a_ids + [int(eos_id)]
        budget_p = max(48, int(max_seq_len) - len(a_ids))
        if len(p_ids) > budget_p:
            p_ids = p_ids[:budget_p]
        full_ids = p_ids + a_ids
        labels = [-100] * len(p_ids) + a_ids
        enc.append((torch.tensor([full_ids], dtype=torch.long), torch.tensor([labels], dtype=torch.long), is_amb))

    opt = torch.optim.AdamW(lora_params, lr=float(lr), weight_decay=0.01)
    grad_accum = 2
    epoch_logs: list[dict[str, Any]] = []
    rng = random.Random(seed)
    t0 = time.perf_counter()

    use_kl = float(kl_anchor_weight) > 0.0
    use_phi4 = float(phi4_reg_weight) > 0.0
    use_lever3_ambig = (float(a_tilde_reg_weight) > 0.0 or float(phi4_ambig_weight) > 0.0) and ambiguous_pair_count > 0
    base_kl_cache: list[Optional[tuple[torch.Tensor, torch.Tensor, torch.Tensor]]] = [None] * len(enc)
    if use_kl:
        # At step 0, lora_b is identically zero -> model(inp) IS the exact frozen L0 base distribution!
        model.eval()
        with torch.no_grad():
            for idx, (inp, lbl, _is_amb) in enumerate(enc):
                out0 = model(input_ids=inp)
                sh_logits = out0.logits[:, :-1, :].float()
                sh_lbl = lbl[:, 1:]
                mask = sh_lbl != -100
                if bool(mask.any()):
                    act_logp = F.log_softmax(sh_logits[mask], dim=-1)
                    k_eff = min(max(4, int(kl_topk)), int(act_logp.shape[-1]))
                    top_logp, top_idx = torch.topk(act_logp, k=k_eff, dim=-1)
                    top_p = top_logp.exp()
                    top_p = top_p / torch.clamp(top_p.sum(dim=-1, keepdim=True), min=1e-12)
                    base_kl_cache[idx] = (top_idx.detach(), top_logp.detach(), top_p.detach())

    model.train()
    for ep in range(max(1, int(epochs))):
        if cancel_event is not None and cancel_event.is_set():
            del model
            gc.collect()
            return {"ok": False, "cancelled": True, "stage": "lora_train"}
        order = list(range(len(enc)))
        rng.shuffle(order)
        ce_losses: list[float] = []
        kl_losses: list[float] = []
        phi4_pens: list[float] = []
        phi4_vals: list[float] = []
        a_tilde_pens: list[float] = []
        a_tilde_amb_vals: list[float] = []
        phi4_amb_vals: list[float] = []
        tot_losses: list[float] = []
        opt.zero_grad()
        micro = 0
        for idx in order:
            if cancel_event is not None and cancel_event.is_set():
                del model
                gc.collect()
                return {"ok": False, "cancelled": True, "stage": "lora_train"}
            inp, lbl, is_amb = enc[idx]
            out = model(input_ids=inp, labels=lbl)
            ce_loss = out.loss
            if is_amb and use_lever3_ambig:
                loss = float(ambig_ce_weight) * ce_loss
            else:
                loss = ce_loss
            kl_v = 0.0
            phi4_pen_v = 0.0
            phi4_mean_v = 0.0
            a_tilde_pen_v = 0.0

            if use_kl or use_phi4 or (is_amb and use_lever3_ambig):
                sh_logits = out.logits[:, :-1, :].float()
                sh_lbl = lbl[:, 1:]
                mask = sh_lbl != -100
                if bool(mask.any()):
                    ep_terms = compute_lever3_epistemic_terms(
                        sh_logits[mask],
                        tau=float(a_tilde_tau),
                        temp=float(a_tilde_temp),
                        topk=int(a_tilde_topk),
                        phi4_cap=float(phi4_cap),
                        phi4_ambig_cap=float(phi4_ambig_cap),
                        a_min_ambig=float(a_min_ambig),
                        is_ambiguous=(is_amb and use_lever3_ambig),
                    )
                    act_logp = ep_terms["logp"]
                    if use_kl and base_kl_cache[idx] is not None:
                        top_idx, top_logp, top_p = base_kl_cache[idx]  # type: ignore[misc]
                        cand_top_logp = act_logp.gather(-1, top_idx)
                        kl_term = torch.clamp((top_p * (top_logp - cand_top_logp)).sum(dim=-1), min=0.0).mean()
                        loss = loss + float(kl_anchor_weight) * kl_term
                        kl_v = float(kl_term.item())
                    if is_amb and use_lever3_ambig:
                        if float(phi4_ambig_weight) > 0.0:
                            loss = loss + float(phi4_ambig_weight) * ep_terms["phi4_pen"]
                            phi4_pen_v = float(ep_terms["phi4_pen"].detach().item())
                        if float(a_tilde_reg_weight) > 0.0:
                            loss = loss + float(a_tilde_reg_weight) * ep_terms["a_tilde_pen"]
                            a_tilde_pen_v = float(ep_terms["a_tilde_pen"].detach().item())
                        a_tilde_amb_vals.append(ep_terms["mean_a_tilde"])
                        phi4_amb_vals.append(ep_terms["mean_phi4"])
                        phi4_mean_v = ep_terms["mean_phi4"]
                    elif use_phi4:
                        loss = loss + float(phi4_reg_weight) * ep_terms["phi4_pen"]
                        phi4_pen_v = float(ep_terms["phi4_pen"].detach().item())
                        phi4_mean_v = ep_terms["mean_phi4"]

            ce_losses.append(float(ce_loss.item()))
            kl_losses.append(kl_v)
            phi4_pens.append(phi4_pen_v)
            phi4_vals.append(phi4_mean_v)
            a_tilde_pens.append(a_tilde_pen_v)
            tot_losses.append(float(loss.item()))
            (loss / grad_accum).backward()
            micro += 1
            if micro % grad_accum == 0:
                torch.nn.utils.clip_grad_norm_(lora_params, 1.0)
                opt.step()
                opt.zero_grad()
        if micro % grad_accum != 0:
            torch.nn.utils.clip_grad_norm_(lora_params, 1.0)
            opt.step()
            opt.zero_grad()
        elog: dict[str, Any] = {
            "epoch": ep + 1,
            "train_ce": round(sum(ce_losses) / max(1, len(ce_losses)), 5),
        }
        if use_kl or use_phi4 or use_lever3_ambig:
            elog["train_kl"] = round(sum(kl_losses) / max(1, len(kl_losses)), 5)
            elog["train_phi4_pen"] = round(sum(phi4_pens) / max(1, len(phi4_pens)), 6)
            elog["mean_train_phi4"] = round(sum(phi4_vals) / max(1, len(phi4_vals)), 5)
            elog["train_total"] = round(sum(tot_losses) / max(1, len(tot_losses)), 5)
        if use_lever3_ambig:
            elog["train_a_tilde_pen"] = round(sum(a_tilde_pens) / max(1, len(a_tilde_pens)), 6)
            elog["mean_ambig_a_tilde"] = round(sum(a_tilde_amb_vals) / max(1, len(a_tilde_amb_vals)), 5)
            elog["mean_ambig_phi4"] = round(sum(phi4_amb_vals) / max(1, len(phi4_amb_vals)), 5)
        epoch_logs.append(elog)
        frac = 0.18 + 0.38 * ((ep + 1) / max(1, int(epochs)))
        emit("lora_train", f"Epoch {ep + 1}/{epochs}: train_ce={elog['train_ce']:.4f}", frac)

    train_s = round(time.perf_counter() - t0, 2)
    npz_dict: dict[str, np.ndarray] = {}
    for li, pname, wm in wrapped:
        gsub = HF_PROJ_TO_GGUF_SUB.get(f"self_attn.{pname}", f"attn_{pname}.weight")
        tname = f"blk.{li}.{gsub}"
        npz_dict[f"{tname}__A"] = wm.lora_a.detach().cpu().numpy().astype(np.float32)
        npz_dict[f"{tname}__B"] = wm.lora_b.detach().cpu().numpy().astype(np.float32)

    out_npz.parent.mkdir(parents=True, exist_ok=True)
    np.savez(out_npz, **npz_dict)
    del model
    gc.collect()

    return {
        "ok": True,
        "npz_path": str(out_npz),
        "hf_model_id": hf_model_id,
        "n_pairs": len(pairs),
        "ambiguous_pair_count": ambiguous_pair_count,
        "lever3_dual_regime_active": bool(use_lever3_ambig),
        "n_wrapped_projections": len(wrapped),
        "layer_indices": layer_indices,
        "epochs": epoch_logs,
        "train_s": train_s,
    }


def run_f16_lora_pipeline(
    *,
    name: str,
    base_gguf: str | Path,
    npz_path: Optional[str | Path] = None,
    dataset_jsonl: Optional[str | Path] = None,
    hf_model_id: str = "",
    role_label: str = "Mixed-F16 LoRA Specialist",
    desk_motto: str = "Preserve rank-r weight deltas at exact F16 precision (Counterexample F14 fix).",
    system_prompt: str = "",
    ollama_base_name: str = "",
    mmproj_path: str = "",
    rank: int = 8,
    alpha: float = 16.0,
    epochs: int = 2,
    lr: float = 3e-4,
    n_last_layers: int = 4,
    kl_anchor_weight: float = 0.0,
    phi4_reg_weight: float = 0.0,
    phi4_cap: float = 0.88,
    a_tilde_reg_weight: float = 0.0,
    a_tilde_tau: float = 0.12,
    a_tilde_temp: float = 0.35,
    a_tilde_topk: int = 64,
    a_min_ambig: float = 2.0,
    phi4_ambig_cap: float = 0.65,
    phi4_ambig_weight: float = 0.0,
    ambig_ce_weight: float = 0.0,
    permute_llama_qk: Optional[bool] = None,
    export_standalone_adapter: bool = True,
    temperature: float = 0.35,
    top_p: float = 0.90,
    top_k: int = 40,
    repeat_penalty: float = 1.07,
    num_ctx: int = 2048,
    weights_root: Optional[str | Path] = None,
    registry_path: Optional[str | Path] = None,
    register_partner: bool = True,
    skip_ollama_register: bool = False,
    enforce_disk_guard: bool = True,
    disk_usage_fn: Callable[[str | os.PathLike[str]], Any] = shutil.disk_usage,
    on_progress: Optional[Callable[[dict[str, Any]], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> dict[str, Any]:
    """Execute end-to-end Mixed-Precision Q4_0 + F16 LoRA patching (or JSONL training -> patching).

    Enforces:
      1. Fail-closed disk-space budget guard before writing any output GGUF.
      2. Layer-1 static supply-chain vet on `base_gguf` (0 critical findings).
      3. Counterexample F14 Q4_0 vs. F16 cosine retention audit across patched tensors.
      4. Mixed-precision F16 patching via `write_mixed_precision_f16_gguf` + SHA-384 receipts.
      5. Optional standalone F16 LoRA GGUF export, Ollama registration, and Lab Partners graduation.
    """
    t0 = time.perf_counter()
    base_p = Path(base_gguf).expanduser()
    if not base_p.is_file():
        raise FileNotFoundError(f"Base GGUF not found: {base_p}")
    if not npz_path and not (dataset_jsonl and hf_model_id):
        raise ValueError("Provide either `npz_path` (Pure-NumPy patch mode) or both `dataset_jsonl` and `hf_model_id` (PyTorch train mode).")

    def emit(stage: str, message: str, fraction: float = 0.0) -> None:
        if on_progress is not None:
            on_progress({"stage": stage, "message": message, "fraction": fraction})

    partner_id = slugify_partner_id(name or base_p.stem)
    wroot = Path(weights_root).expanduser() if weights_root is not None else get_lab_partners_weights_root()
    pdir = wroot / partner_id

    # Step 0: Fail-closed pre-flight disk-space check (mixed-F16 GGUF is ~1.15x base GGUF)
    base_size = base_p.stat().st_size
    extra_bytes = int(math.ceil(base_size * 0.20))
    budget = check_fusion_disk_budget(
        pdir,
        isotope_paths=[base_p],
        download_bytes=extra_bytes,
        skip_quantize=True,
        disk_usage_fn=disk_usage_fn,
    )
    if enforce_disk_guard and not budget["ok"]:
        raise InsufficientDiskSpaceError(budget)

    emit("preflight", f"Pre-Flight OK: {budget['free_gb']:.2f} GB free >= {budget['required_gb']:.2f} GB needed.", 0.05)

    # Step 1: Layer-1 static supply-chain vet on base GGUF
    emit("vet", f"Layer-1 static supply-chain vet on {base_p.name}...", 0.10)
    vet = scan_gguf_supply_chain(base_p)
    crit_count = int(vet.get("critical_count") or 0)
    if crit_count > 0:
        raise ValueError(f"Supply-chain vet blocked base GGUF ({crit_count} critical finding(s))")

    kv, _tensors, _off, _raw = parse_gguf_header(base_p)
    arch = str(kv.get("general.architecture") or "llama")
    vfamily = normalize_vendor_family(arch)
    auto_permute_qk = permute_llama_qk if permute_llama_qk is not None else (arch.lower() == "llama")

    pdir.mkdir(parents=True, exist_ok=True)
    dataset_report: dict[str, Any] = {}
    train_report: dict[str, Any] = {}

    if npz_path:
        active_npz = Path(npz_path).expanduser()
        if not active_npz.is_file():
            raise FileNotFoundError(f"LoRA adapter .npz not found: {active_npz}")
    else:
        emit("dataset", f"Validating training JSONL {dataset_jsonl}...", 0.14)
        dataset_report = validate_lora_jsonl(dataset_jsonl or "")
        if not dataset_report.get("ok"):
            raise ValueError(f"Dataset validation failed: {dataset_report.get('errors')}")
        active_npz = pdir / f"{partner_id}-f16-lora.npz"
        train_report = _train_pytorch_f16_lora_to_npz(
            hf_model_id=hf_model_id,
            pairs=dataset_report["pairs"],
            out_npz=active_npz,
            system_prompt=system_prompt,
            rank=rank,
            alpha=alpha,
            epochs=epochs,
            lr=lr,
            n_last_layers=n_last_layers,
            kl_anchor_weight=kl_anchor_weight,
            phi4_reg_weight=phi4_reg_weight,
            phi4_cap=phi4_cap,
            a_tilde_reg_weight=a_tilde_reg_weight,
            a_tilde_tau=a_tilde_tau,
            a_tilde_temp=a_tilde_temp,
            a_tilde_topk=a_tilde_topk,
            a_min_ambig=a_min_ambig,
            phi4_ambig_cap=phi4_ambig_cap,
            phi4_ambig_weight=phi4_ambig_weight,
            ambig_ce_weight=ambig_ce_weight,
            on_progress=on_progress,
            cancel_event=cancel_event,
        )
        if not train_report.get("ok"):
            return train_report

    if cancel_event is not None and cancel_event.is_set():
        return {"ok": False, "cancelled": True, "stage": "f14_audit"}

    # Step 2: Counterexample F14 cosine retention proof (Q4_0 vs. F16)
    emit("f14_audit", "Auditing Counterexample F14 Q4_0 vs. F16 LoRA cosine retention...", 0.62)
    f14_audit = audit_f14_adapter_retention(base_p, active_npz, alpha=alpha, rank=rank)
    if not f14_audit.get("ok"):
        raise ValueError(f"Adapter tensors do not match base GGUF: missing={f14_audit.get('missing_in_base')}")

    # Step 3: Mixed-Precision Q4_0 + F16 GGUF patch
    out_gguf = pdir / f"{partner_id}-{arch}-mixed-f16.gguf"
    emit("patch", f"Writing Mixed-Precision F16 GGUF -> {out_gguf.name}...", 0.74)
    patch_receipt = write_mixed_precision_f16_gguf(
        base_p,
        active_npz,
        out_gguf,
        alpha=float(alpha),
        rank=int(rank),
        permute_llama_qk=bool(auto_permute_qk),
    )

    standalone_adapter: dict[str, Any] = {"skipped": True}
    if export_standalone_adapter:
        emit("export_adapter", "Exporting standalone llama.cpp F16 LoRA GGUF adapter...", 0.84)
        adapter_dst = pdir / f"{partner_id}-{arch}-lora-f16.gguf"
        standalone_adapter = export_npz_to_standalone_f16_lora_gguf(
            active_npz,
            adapter_dst,
            architecture=arch,
            alpha=float(alpha),
            rank=int(rank),
            adapter_name=f"{partner_id}-f16-lora",
            base_model_name=base_p.name,
        )

    # Step 4: Build Modelfile & optional Ollama registration
    # Counterexample F18 guard: creating an Ollama model from a raw local GGUF without
    # an explicit TEMPLATE silently drops ChatML/Gemma/Llama3/Phi3 formatting to raw
    # `TEMPLATE {{ .Prompt }}`, injecting O(1) prompt-format D_JS drift (~0.88 bits).
    _CHATML_TPL = (
        "{{- if .System }}<|im_start|>system\n{{ .System }}<|im_end|>\n{{ end }}"
        "{{- if .Prompt }}<|im_start|>user\n{{ .Prompt }}<|im_end|>\n{{ end }}"
        "<|im_start|>assistant\n{{ .Response }}{{ if .Response }}<|im_end|>{{ end }}"
    )
    _GEMMA_TPL = (
        "{{- if .System }}<start_of_turn>user\n{{ .System }}\n\n{{ .Prompt }}<end_of_turn>\n"
        "<start_of_turn>model\n{{- else }}<start_of_turn>user\n{{ .Prompt }}<end_of_turn>\n"
        "<start_of_turn>model\n{{ end }}{{ .Response }}{{ if .Response }}<end_of_turn>{{ end }}"
    )
    _LLAMA3_TPL = (
        "{{- if .System }}<|start_header_id|>system<|end_header_id|>\n\n{{ .System }}<|eot_id|>{{ end }}"
        "{{- if .Prompt }}<|start_header_id|>user<|end_header_id|>\n\n{{ .Prompt }}<|eot_id|>{{ end }}"
        "<|start_header_id|>assistant<|end_header_id|>\n\n{{ .Response }}{{ if .Response }}<|eot_id|>{{ end }}"
    )
    _PHI3_TPL = (
        "{{- if .System }}<|system|>\n{{ .System }}<|end|>\n{{ end }}"
        "{{- if .Prompt }}<|user|>\n{{ .Prompt }}<|end|>\n{{ end }}"
        "<|assistant|>\n{{ .Response }}{{ if .Response }}<|end|>{{ end }}"
    )
    _ARCH_TEMPLATES: dict[str, str] = {
        "qwen2": _CHATML_TPL,
        "qwen3": _CHATML_TPL,
        "qwen2.5": _CHATML_TPL,
        "gemma": _GEMMA_TPL,
        "gemma2": _GEMMA_TPL,
        "gemma3": _GEMMA_TPL,
        "llama": _LLAMA3_TPL,
        "phi3": _PHI3_TPL,
    }
    arch_low = arch.lower().strip()
    native_chat_tpl = _ARCH_TEMPLATES.get(arch_low, "")

    base_tag = str(ollama_base_name or f"gem-lora-{partner_id}").strip().lower()
    latest_tag = f"{base_tag}:latest"
    v_tag = f"{base_tag}:f16-lora"
    stop_tokens: list[str] = []
    for bk in SUPPORTED_BACKBONES.values():
        if bk.get("arch") == arch:
            stop_tokens = list(bk.get("stop_tokens") or [])
            break
    if arch_low in ("qwen2", "qwen3", "qwen2.5") and "<|im_end|>" not in stop_tokens:
        stop_tokens.append("<|im_end|>")

    mf_text = build_partner_modelfile(
        out_gguf,
        system_prompt=system_prompt,
        mmproj_path=mmproj_path or None,
        temperature=temperature,
        top_p=top_p,
        top_k=top_k,
        repeat_penalty=repeat_penalty,
        num_ctx=num_ctx,
        stop_tokens=stop_tokens,
        chat_template=native_chat_tpl,
    )
    mf_path = pdir / f"Modelfile.{partner_id}_f16_lora"
    mf_path.write_text(mf_text, encoding="utf-8")

    registrations: dict[str, Any] = {}
    if not skip_ollama_register:
        emit("register", f"Registering {latest_tag} and {v_tag} in local Ollama...", 0.92)
        registrations["v"] = register_ollama_model(v_tag, mf_text, work_dir=pdir)
        registrations["latest"] = register_ollama_model(latest_tag, mf_text, work_dir=pdir)

    # Step 5: Append SHA-384 evolution ledger & optional Lab Partners graduation
    ledger = LaurenEvolutionLedger(pdir / f"{partner_id}_f16_lora_ledger.jsonl")
    ledger.append_entry(
        kind="mixed_f16_lora_build",
        mode="train_and_patch" if train_report else "patch_only",
        prompt=f"Mixed-F16 LoRA ({arch}, rank={rank}, alpha={alpha})",
        output=json.dumps({
            "patched_tensors": patch_receipt["patched_tensors"],
            "mean_q4_0_cos": f14_audit["mean_q4_0_cos_retention"],
            "mean_f16_cos": patch_receipt["mean_f16_cos_retention"],
        }),
        score=int(round(float(patch_receipt["mean_f16_cos_retention"]) * 100.0)),
        clean=float(patch_receipt["mean_f16_cos_retention"]) >= 0.99,
        source_model=latest_tag,
        generation=1,
    )

    wall_s = round(time.perf_counter() - t0, 2)
    report: dict[str, Any] = {
        "ok": True,
        "contract": F16_LORA_STUDIO_CONTRACT,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "wall_s": wall_s,
        "mode": "train_and_patch" if train_report else "patch_only",
        "partner_id": partner_id,
        "name": name or partner_id,
        "role_label": role_label,
        "desk_motto": desk_motto.replace("\u2014", "-"),
        "architecture": arch,
        "vendor_family": vfamily,
        "base_gguf": str(base_p),
        "npz_path": str(active_npz),
        "out_gguf": str(out_gguf),
        "out_sha384": file_sha384(out_gguf),
        "modelfile_path": str(mf_path),
        "ollama_latest": latest_tag,
        "ollama_v": v_tag,
        "active_tag": latest_tag,
        "rank": int(rank),
        "alpha": float(alpha),
        "permute_llama_qk": bool(auto_permute_qk),
        "disk_budget": budget,
        "supply_chain_criticals": crit_count,
        "dataset_report": {k: v for k, v in dataset_report.items() if k != "pairs"} if dataset_report else {},
        "train_report": train_report,
        "f14_audit": f14_audit,
        "patch_receipt": patch_receipt,
        "standalone_adapter": standalone_adapter,
        "registrations": registrations,
        "constitutional": constitutional_metadata(),
    }
    report["receipt_sha384"] = canonical_sha384(report)
    rep_path = pdir / f"{partner_id}_f16_lora_report.json"
    rep_path.write_text(json.dumps(report, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    report["report_path"] = str(rep_path)

    if register_partner:
        reg = LabPartnerRegistry(registry_path)
        reg.upsert_partner({
            "partner_id": partner_id,
            "name": report["name"],
            "role_label": f"{role_label} (F16-LoRA r={rank})",
            "desk_motto": report["desk_motto"],
            "archetype_id": "mixed_f16_lora",
            "generation": 1,
            "architecture": arch,
            "vendor_family": vfamily,
            "ollama_tag": latest_tag,
            "ollama_latest": latest_tag,
            "ollama_v": v_tag,
            "promoted_to_latest": True,
            "vision_attached": bool(mmproj_path and Path(mmproj_path).is_file()),
            "mmproj_path": mmproj_path,
            "modelfile_path": str(mf_path),
            "runtime_gguf": str(out_gguf),
            "applied_weights": {"base": 1.0, f"f16_lora_r{rank}": 1.0},
            "merged_tensors": int(patch_receipt["patched_tensors"]),
            "heldout_mean_score": round(float(patch_receipt["mean_f16_cos_retention"]) * 100.0, 2),
            "receipt_sha384": report["receipt_sha384"],
            "report_path": str(rep_path),
            "system_prompt": system_prompt,
            "source": "mixed_f16_lora",
        })

    emit(
        "done",
        f"Mixed-F16 LoRA complete in {wall_s:.1f}s (patched={patch_receipt['patched_tensors']}t, "
        f"Q4_0 cos={f14_audit['mean_q4_0_cos_retention']:.3f} -> F16 cos={patch_receipt['mean_f16_cos_retention']:.4f})",
        1.0,
    )
    return report
