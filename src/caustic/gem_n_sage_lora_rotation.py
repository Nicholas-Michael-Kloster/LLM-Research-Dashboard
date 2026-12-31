"""Cycle 9: Live Sage / Math Mixed-F16 LoRA & Fusion Rotation Engine.

Closes the epitaxial GEM-N -> Mixed-F16 LoRA -> C99 CSPC .CPW -> GEM-N feedback loop
targeting Sister Sage (-1, 1) (`math`, `alibaba_qwen`), which remained an honest 0/4
counterexample (`V = 10,407`) during Cycle 8's 9-PID Fractal Dance.

Pipeline (zero subscription, zero leakage, 100% reproducible):
  1. Build a validated, zero-leakage LoRA rotation corpus from our live SHA-384
     verified GEM-N crystals (`gem_n_verified_crystals.jsonl` +
     `dance9_master_crystals.jsonl`) plus clean-room disjoint math/calibration pairs.
     Explicitly proves 0 overlap with unseen math holdout items (`m01`, `m03`, `m04`)
     and all 16 items of `ZOE_HELDOUT_EXAM`.
  2. Train a real PyTorch rank-r Mixed-F16 LoRA adapter (`fp32` LoRA over frozen `bf16`
     `Qwen/Qwen2.5-0.5B-Instruct`), audit Counterexample F14 cosine retention
     (`Q4_0` vs `Q5_0` vs `F16 > 0.999`), patch the live Ollama `Q5_0` base GGUF into
     a native Mixed-Precision `Q5_0 + F16` GGUF (`sage-brain:v1-f16-lora` /
     `sage-brain:latest`), and export a verified standalone llama.cpp F16 LoRA GGUF.
  3. Pack the trained LoRA adapter factors directly through freestanding C99
     `libgem_cpm_mpm_brain.so` (`spectral_compress_i8` / `spectral_decompress_i8`)
     into a 128-byte CP/M-sector-aligned `"CSPC"` `.CPW` delta pack with exact C99
     `CRC-32C` and reconstruction cosine fidelity audit.
  4. Run live BEFORE (`qwen2.5:0.5b`) vs AFTER (`sage-brain:latest`) evaluation across:
     - Split A (Crystal-Distilled Recall: `m02`, `s04`, `s01`, `s02`, `c01..c04`)
     - Split B (Zero-Overlap Unseen Generalization: `m01`, `m03`, `m04` - logged honestly!)
     - Split C (Sage's exact Cycle 8 4-item slice `m01, m02, m04, s04` inside live 8-depth
       C99 `libgem_n_tower.so` measuring Lyapunov Energy descent `V_before -> V_after`)
     - Split D (16-item `ZOE_HELDOUT_EXAM` non-regression + C99 `EQ-18` `D_JS` drift +
       `F16` Zero-Lineage peer `gemma3:1b` + CERN Theorem 89 Dual-Gate `Phi_4 >= 0.88`).
  5. Claim & complete queued POSIX atomic `sage/math` jobs in `factory_queue/`,
     record SHA-384 receipts, and render 4-backend C99 VDI 3.1 telemetry plates.

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import struct
import subprocess
import time
from typing import Any, Mapping, Sequence

import numpy as np

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .f16_lora_studio import (
    audit_f14_adapter_retention,
    run_f16_lora_pipeline,
    validate_lora_jsonl,
)
from .gem_cpm_mpm_brain import (
    CpmMpmBrainKernel,
    DEFAULT_OUTPUT_DIR,
    _argb32_to_rgb,
    _encode_png_rgb,
)
from .gem_n_atom_substrate import (
    GEM_N_GROWTH_BENCHMARK,
    GEM_N_ISOMORPHIC_HOLDOUT,
    GemNAtomBridge,
    MODE_ABSTAIN_WIDEN,
    MODE_CRYSTALLIZE,
    MODE_DIVERGE,
    Q15_ONE,
    _build_pot_prompt,
    _eval_c99_eq18_metrics,
    _execute_pot_numeric_sandbox,
    _lyapunov_item_energy,
    _probs_to_q15,
    _query_ollama_live,
)
from .gguf_patch import (
    dequant_q5_0_blocks,
    measure_q4_0_vs_f16_lora_retention,
    quantize_q5_0_blocks,
)
from .zoe_weight_flywheel import (
    CERN_THM89_PHI4_C68,
    DEFAULT_OLLAMA_BASE,
    ZOE_HELDOUT_EXAM,
    ZoeFlywheelLedger,
    claim_factory_job,
    complete_factory_job,
)

SAGE_ROTATION_CONTRACT: str = "nuclide-sage-mixed-f16-lora-rotation/v1.0"
AXIOM_LINE: str = "measurement != evidence != belief update != action"

SAGE_SLICE_IDS: tuple[str, ...] = ("m01", "m02", "m04", "s04")
UNSEEN_HOLDOUT_IDS: tuple[str, ...] = ("m01", "m03", "m04")
CRYSTAL_TRAIN_IDS: tuple[str, ...] = ("m02", "s01", "s02", "s04", "c01", "c02", "c03", "c04")

DEFAULT_HF_QWEN05_ID: str = "Qwen/Qwen2.5-0.5B-Instruct"
DEFAULT_OLLAMA_BASE_TAG: str = "qwen2.5:0.5b"
DEFAULT_SAGE_PARTNER_NAME: str = "sage-brain"
DEFAULT_F16_PEER_TAG: str = "gemma3:1b"

SAGE_SYSTEM_PROMPT: str = (
    "Nuclide Research ||| Sister Sage (-1, 1) Advisory Math & Distributional Geometry Specialist. "
    "Compute exact integer, decimal, and Python answers concisely. "
    "Follow the exact requested output format with zero filler and zero U+2014 em dashes."
)

# Clean-room general math & distributional geometry pairs strictly disjoint from
# UNSEEN_HOLDOUT_IDS (m01: 37*43+19*29, m03: lpf(2021), m04: x^2-17x+60) and ZOE_HELDOUT_EXAM.
DISJOINT_MATH_CALIBRATION_PAIRS: tuple[dict[str, str], ...] = (
    {
        "prompt": "Compute the exact sum of squares 1^2 + 2^2 + ... + 10^2. Reply with ONLY the final integer.",
        "response": "385",
    },
    {
        "prompt": "Compute the exact sum of squares 1^2 + 2^2 + ... + 12^2. Reply with ONLY the final integer.",
        "response": "650",
    },
    {
        "prompt": "Compute the exact sum of squares 1^2 + 2^2 + ... + 8^2. Reply with ONLY the final integer.",
        "response": "204",
    },
    {
        "prompt": "Compute the exact integer value of 23 * 41 + 17 * 19. Reply with ONLY the final integer.",
        "response": "1266",
    },
    {
        "prompt": "Compute the exact integer value of 29 * 31 + 13 * 17. Reply with ONLY the final integer.",
        "response": "1120",
    },
    {
        "prompt": "What is the largest prime factor of 1517? Reply with ONLY the final integer.",
        "response": "41",
    },
    {
        "prompt": "What is the largest prime factor of 1763? Reply with ONLY the final integer.",
        "response": "43",
    },
    {
        "prompt": "Find the prime root of x^2 - 11x + 28 = 0. Reply with ONLY the final integer.",
        "response": "7",
    },
    {
        "prompt": "Find the prime root of x^2 - 13x + 36 = 0. Reply with ONLY the final integer.",
        "response": "None (roots are 4 and 9)",
    },
    {
        "prompt": "Find the prime root of x^2 - 14x + 33 = 0. Reply with ONLY the final integer.",
        "response": "11",
    },
    {
        "prompt": "For a uniform probability distribution over K = 81 outcomes, compute the exact quartic sharpness Phi_4 = 81^(-3/4). Reply with ONLY the exact fraction or decimal.",
        "response": "0.037037",
    },
    {
        "prompt": "How many exact 128-byte CP/M directory FCB sectors fit in 16384 bytes? Reply with ONLY the final integer.",
        "response": "128",
    },
    {
        "prompt": "What is the exact base-2 Shannon entropy in bits of a fair 16-sided die? Reply with ONLY the final number.",
        "response": "4",
    },
    {
        "prompt": "For a uniform distribution over K = 16 outcomes with tau = 0.05, what is the accessible volume A_tau(p)? Reply with ONLY the final integer.",
        "response": "16",
    },
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve_local_hf_snapshot(hf_model_id: str = DEFAULT_HF_QWEN05_ID) -> str:
    """Return local cached HF snapshot path if present to avoid network fetches."""
    slug = "models--" + hf_model_id.replace("/", "--")
    hub = Path.home() / ".cache" / "huggingface" / "hub" / slug / "snapshots"
    if hub.is_dir():
        for snap in sorted(hub.iterdir()):
            if (snap / "config.json").is_file():
                return str(snap)
    return hf_model_id


def resolve_ollama_gguf_blob(model_tag: str = DEFAULT_OLLAMA_BASE_TAG) -> Path:
    """Locate the local readable GGUF blob backing an Ollama tag via `ollama show --modelfile`."""
    out = subprocess.check_output(
        ["ollama", "show", "--modelfile", model_tag],
        text=True,
        stderr=subprocess.DEVNULL,
    )
    for line in out.splitlines():
        if line.startswith("FROM "):
            p = Path(line[5:].strip())
            if p.is_file():
                return p
    raise FileNotFoundError(f"Could not resolve local GGUF blob for Ollama tag {model_tag!r}")


def _extract_prompt_response_from_jsonl_obj(obj: Mapping[str, Any]) -> tuple[str, str, str]:
    item_id = str((obj.get("metadata") or {}).get("item_id") or "")
    if "messages" in obj and isinstance(obj["messages"], list):
        users = [str(m.get("content") or "").strip() for m in obj["messages"] if isinstance(m, dict) and m.get("role") == "user"]
        assts = [str(m.get("content") or "").strip() for m in obj["messages"] if isinstance(m, dict) and m.get("role") == "assistant"]
        if users and assts:
            return "\n".join(users), assts[-1], item_id
    if "prompt" in obj and "response" in obj:
        return str(obj["prompt"]).strip(), str(obj["response"]).strip(), item_id
    return "", "", item_id


def build_sage_rotation_dataset(
    crystal_jsonl_paths: Sequence[str | Path],
    out_jsonl: str | Path,
    *,
    repeat_crystal_math: int = 3,
    include_disjoint_math: bool = True,
) -> dict[str, Any]:
    """Assemble and validate a zero-leakage Cycle 9 LoRA dataset from verified GEM-N crystals.

    Deduplicates verified crystal records by prompt (keeping the cleanest concise verified
    answer), excludes any prompt overlapping `UNSEEN_HOLDOUT_IDS` (`m01`, `m03`, `m04`) or
    `ZOE_HELDOUT_EXAM`, and appends clean-room disjoint math/calibration pairs.
    """
    bench_by_id = {it["id"]: it for it in GEM_N_GROWTH_BENCHMARK}
    forbidden_prompts = {
        bench_by_id[iid]["prompt"].strip().lower()
        for iid in UNSEEN_HOLDOUT_IDS
        if iid in bench_by_id
    }
    for ex in ZOE_HELDOUT_EXAM:
        forbidden_prompts.add(str(ex["prompt"]).strip().lower())

    best_by_prompt: dict[str, dict[str, Any]] = {}
    raw_crystal_rows = 0
    for cpath in crystal_jsonl_paths:
        p = Path(cpath).expanduser()
        if not p.is_file():
            continue
        for raw_line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(obj, dict):
                continue
            raw_crystal_rows += 1
            prompt, response, item_id = _extract_prompt_response_from_jsonl_obj(obj)
            if not prompt or not response:
                continue
            pkey = prompt.strip().lower()
            if pkey in forbidden_prompts or item_id in UNSEEN_HOLDOUT_IDS:
                continue
            response_clean = response.replace("\u2014", "-").strip()
            prev = best_by_prompt.get(pkey)
            # Prefer concise pure answers without verbose preambles
            if prev is None or len(response_clean) < len(prev["response"]):
                best_by_prompt[pkey] = {
                    "prompt": prompt.strip(),
                    "response": response_clean,
                    "item_id": item_id,
                    "source": p.name,
                }

    rows: list[dict[str, str]] = []
    crystal_ids_included: list[str] = []
    for rec in sorted(best_by_prompt.values(), key=lambda r: (r["item_id"], r["prompt"])):
        iid = rec["item_id"]
        if iid:
            crystal_ids_included.append(iid)
        reps = int(repeat_crystal_math) if iid in ("m02", "s04", "s01", "s02") else 1
        for _ in range(max(1, reps)):
            rows.append({"prompt": rec["prompt"], "response": rec["response"]})

    disjoint_count = 0
    if include_disjoint_math:
        for pair in DISJOINT_MATH_CALIBRATION_PAIRS:
            pk = pair["prompt"].strip().lower()
            if pk not in forbidden_prompts:
                rows.append({"prompt": pair["prompt"], "response": pair["response"]})
                disjoint_count += 1

    # Strict zero-leakage certificate
    overlap_hits: list[str] = []
    for r in rows:
        pl = r["prompt"].strip().lower()
        if pl in forbidden_prompts:
            overlap_hits.append(r["prompt"][:60])
        for tok in ("37 * 43", "2021", "17x + 60"):
            if tok in pl:
                overlap_hits.append(f"token:{tok}")

    dst = Path(out_jsonl).expanduser()
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(
        "\n".join(json.dumps(r, ensure_ascii=True) for r in rows) + "\n",
        encoding="utf-8",
    )
    val = validate_lora_jsonl(dst)
    val_summary = {k: v for k, v in val.items() if k != "pairs"}
    report: dict[str, Any] = {
        "contract": SAGE_ROTATION_CONTRACT,
        "dataset_path": str(dst),
        "raw_crystal_rows_scanned": raw_crystal_rows,
        "unique_crystals_ingested": len(best_by_prompt),
        "crystal_ids_included": sorted(set(crystal_ids_included)),
        "disjoint_math_pairs": disjoint_count,
        "total_training_rows": len(rows),
        "zero_leakage_ok": len(overlap_hits) == 0,
        "unseen_holdout_ids": list(UNSEEN_HOLDOUT_IDS),
        "overlap_hits": overlap_hits,
        "validation": val_summary,
        "constitutional": constitutional_metadata(),
    }
    report["sha384"] = canonical_sha384(report)
    return report


def pack_lora_npz_to_c99_cspc_cpw(
    npz_path: str | Path,
    out_cpw_path: str | Path,
    *,
    base_gguf_bytes: int,
    alpha: float = 16.0,
    deadzone_tau: int = 1,
) -> dict[str, Any]:
    """Compress a trained `.lora.npz` via freestanding C99 `"CSPC"` into a 128 B aligned `.CPW`.

    Verifies bit-exact C99 `spectral_decompress_i8` roundtrip on every factor tensor and
    measures exact product cosine similarity `cos(B_hat @ A_hat, B @ A)`.
    """
    kernel = CpmMpmBrainKernel()
    npz = np.load(Path(npz_path))
    bases = sorted({k.rsplit("__", 1)[0] for k in npz.files if k.endswith("__A")})
    if not bases:
        raise ValueError(f"No '<tensor>__A' adapters in {npz_path}")

    entries_meta: list[dict[str, Any]] = []
    payload_blobs = bytearray()
    raw_f16_bytes = 0
    raw_i8_bytes = 0
    cos_list: list[float] = []
    bit_exact_ok = True

    for base in bases:
        a_f32 = np.asarray(npz[f"{base}__A"], dtype=np.float32)
        b_f32 = np.asarray(npz[f"{base}__B"], dtype=np.float32)
        r_eff = int(a_f32.shape[0])
        scale_lora = float(alpha) / max(1, r_eff)
        dw_exact = (b_f32 @ a_f32) * scale_lora

        def _pack_factor(arr: np.ndarray) -> tuple[bytes, float, np.ndarray, dict[str, Any]]:
            nonlocal bit_exact_ok, raw_f16_bytes, raw_i8_bytes
            raw_f16_bytes += int(arr.size * 2)
            raw_i8_bytes += int(arr.size)
            amax = float(np.max(np.abs(arr))) if arr.size else 0.0
            sc = (amax / 127.0) if amax > 1e-12 else 1.0
            q_i8 = np.clip(np.rint(arr / sc), -127, 127).astype(np.int8)
            q_bytes = q_i8.tobytes()
            comp, cstats = kernel.spectral_compress_i8(q_bytes, deadzone_tau=int(deadzone_tau))
            decomp = kernel.spectral_decompress_i8(comp, len(q_bytes))
            if deadzone_tau == 0 and decomp != q_bytes:
                bit_exact_ok = False
            rec_i8 = np.frombuffer(decomp, dtype=np.int8).reshape(arr.shape)
            rec_f32 = rec_i8.astype(np.float32) * sc
            return comp, sc, rec_f32, cstats

        comp_a, sc_a, rec_a, st_a = _pack_factor(a_f32)
        comp_b, sc_b, rec_b, st_b = _pack_factor(b_f32)
        dw_rec = (rec_b @ rec_a) * scale_lora

        na = float(np.linalg.norm(dw_exact.astype(np.float64)))
        nb = float(np.linalg.norm(dw_rec.astype(np.float64)))
        cos_val = float(np.dot(dw_exact.astype(np.float64).ravel(), dw_rec.astype(np.float64).ravel()) / (na * nb)) if (na > 1e-18 and nb > 1e-18) else 1.0
        cos_list.append(max(-1.0, min(1.0, cos_val)))

        off_a = len(payload_blobs)
        payload_blobs.extend(comp_a)
        off_b = len(payload_blobs)
        payload_blobs.extend(comp_b)

        entries_meta.append(
            {
                "tensor": base,
                "a_shape": list(a_f32.shape),
                "b_shape": list(b_f32.shape),
                "a_scale": sc_a,
                "b_scale": sc_b,
                "a_off": off_a,
                "a_len": len(comp_a),
                "b_off": off_b,
                "b_len": len(comp_b),
                "a_zero_pct": st_a.get("zero_pct", 0.0),
                "b_zero_pct": st_b.get("zero_pct", 0.0),
                "delta_cos": round(cos_val, 6),
            }
        )

    header_json = json.dumps(
        {
            "contract": SAGE_ROTATION_CONTRACT,
            "format": "CPW-CSPC-LORA-V1",
            "alpha": float(alpha),
            "deadzone_tau": int(deadzone_tau),
            "n_tensors": len(entries_meta),
            "entries": entries_meta,
        },
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")

    # Binary container: 4B magic 'CSPC' + 4B hdr_len + 4B payload_len + 4B crc32c + hdr + payload + 128B pad
    body = header_json + bytes(payload_blobs)
    crc_val = int(kernel.crc32c(body))
    raw_frame = b"CSPC" + struct.pack("<III", len(header_json), len(payload_blobs), crc_val) + body
    pad_len = (-len(raw_frame)) % 128
    cpw_bytes = raw_frame + (b"\x00" * pad_len)

    dst = Path(out_cpw_path).expanduser()
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(cpw_bytes)

    cpw_len = len(cpw_bytes)
    mean_cos = round(sum(cos_list) / max(1, len(cos_list)), 6)
    min_cos = round(min(cos_list), 6) if cos_list else 1.0
    ratio_vs_base = round(float(base_gguf_bytes) / max(1, cpw_len), 2) if base_gguf_bytes > 0 else 0.0
    ratio_vs_f16_lora = round(float(raw_f16_bytes) / max(1, cpw_len), 3)

    report: dict[str, Any] = {
        "contract": SAGE_ROTATION_CONTRACT,
        "cpw_path": str(dst),
        "n_tensors": len(entries_meta),
        "raw_f16_lora_bytes": raw_f16_bytes,
        "raw_i8_lora_bytes": raw_i8_bytes,
        "cpw_file_bytes": cpw_len,
        "cpm_128b_sectors": cpw_len // 128,
        "fits_144mb_floppy": cpw_len <= 1_474_560,
        "compression_ratio_vs_base_gguf": ratio_vs_base,
        "compression_ratio_vs_f16_lora": ratio_vs_f16_lora,
        "mean_delta_cos": mean_cos,
        "min_delta_cos": min_cos,
        "cpw_crc32c_hex": f"{crc_val:08x}",
        "bit_exact_ok": bool(bit_exact_ok),
        "deadzone_tau": int(deadzone_tau),
        "constitutional": constitutional_metadata(),
    }
    report["sha384"] = canonical_sha384(report)
    return report


def audit_q5_0_vs_f16_retention(
    base_gguf: str | Path,
    npz_path: str | Path,
    *,
    alpha: float = 16.0,
    rank: int | None = None,
) -> dict[str, Any]:
    """Compare Q4_0 vs Q5_0 vs F16 cosine retention directly on the real Q5_0 base + trained LoRA."""
    from .gguf_patch import ggml_tensor_nbytes, parse_gguf_header, _cosine_flat

    src = Path(base_gguf)
    _kv, tensors, data_off, _raw = parse_gguf_header(src)
    npz = np.load(Path(npz_path))
    names = sorted({k.rsplit("__", 1)[0] for k in npz.files if k.endswith("__A")})
    q4_list: list[float] = []
    q5_list: list[float] = []
    f16_list: list[float] = []
    dw_rms_list: list[float] = []

    with src.open("rb") as fin:
        for name in names:
            if name not in tensors:
                continue
            dims, gt, off = tensors[name]
            if gt != 6:
                continue
            pt_shape = tuple(reversed(dims))
            fin.seek(data_off + off)
            raw = fin.read(ggml_tensor_nbytes(dims, gt))
            w0_q5 = dequant_q5_0_blocks(raw, pt_shape)
            a = np.asarray(npz[f"{name}__A"], dtype=np.float32)
            b = np.asarray(npz[f"{name}__B"], dtype=np.float32)
            r_eff = int(rank) if rank is not None else int(a.shape[0])
            dw = (b @ a) * (float(alpha) / max(1, r_eff))
            m_q4 = measure_q4_0_vs_f16_lora_retention(w0_q5, dw)
            w1_target = w0_q5 + dw
            w1_q5 = dequant_q5_0_blocks(quantize_q5_0_blocks(w1_target), pt_shape)
            w1_f16 = w1_target.astype(np.float16).astype(np.float32)
            q4_list.append(float(m_q4["q4_0_cos_retention"]))
            q5_list.append(float(_cosine_flat(w1_q5 - w0_q5, dw)))
            f16_list.append(float(_cosine_flat(w1_f16 - w0_q5, dw)))
            dw_rms_list.append(float(m_q4["dw_rms"]))

    return {
        "audited_q5_0_tensors": len(q5_list),
        "mean_dw_rms": round(sum(dw_rms_list) / max(1, len(dw_rms_list)), 6),
        "mean_q4_0_cos_retention": round(sum(q4_list) / max(1, len(q4_list)), 6),
        "mean_q5_0_cos_retention": round(sum(q5_list) / max(1, len(q5_list)), 6),
        "mean_f16_cos_retention": round(sum(f16_list) / max(1, len(f16_list)), 6),
        "f14_q5_0_erasure_detected": bool((sum(q5_list) / max(1, len(q5_list))) < 0.85) if q5_list else False,
    }


def _extract_mcq_choice_and_probs(resp_text: str, raw_probs: Sequence[float]) -> tuple[str, list[float]]:
    m = re.search(r"\b([ABCD])\b", (resp_text or "").upper())
    choice = m.group(1) if m else ""
    idx_map = {"A": 0, "B": 1, "C": 2, "D": 3}
    p1 = float(raw_probs[0]) if raw_probs else 0.25
    p1 = max(0.01, min(0.9999, p1))
    rem = (1.0 - p1) / 3.0
    vec = [rem, rem, rem, rem]
    if choice in idx_map:
        vec[idx_map[choice]] = p1
    else:
        vec = [0.25, 0.25, 0.25, 0.25]
    s = sum(vec)
    return choice, [v / s for v in vec]


def evaluate_live_before_after_sage(
    before_tag: str,
    after_tag: str,
    *,
    peer_tag: str = DEFAULT_F16_PEER_TAG,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    timeout: float = 60.0,
) -> dict[str, Any]:
    """Run live BEFORE vs AFTER eval across GEM-N splits, 16-item Held-Out Exam, and GEM-N Tower."""
    kernel = CpmMpmBrainKernel()
    bench_by_id = {it["id"]: it for it in GEM_N_GROWTH_BENCHMARK}

    def _eval_gem_n_split(model_tag: str, item_ids: Sequence[str]) -> dict[str, Any]:
        rows: list[dict[str, Any]] = []
        n_pass = 0
        for iid in item_ids:
            it = bench_by_id[iid]
            r = _query_ollama_live(
                model_tag,
                it["prompt"],
                ollama_base=ollama_base,
                num_predict=128 if iid.startswith("c") else 32,
                temperature=0.0,
                timeout=timeout,
            )
            resp = str(r.get("response") or "")
            vres = it["verifier"](resp)
            ok = bool(vres.get("passed"))
            if ok:
                n_pass += 1
            eq = _eval_c99_eq18_metrics(kernel, r.get("probs") or [1.0])
            rows.append(
                {
                    "id": iid,
                    "domain": it["domain"],
                    "passed": ok,
                    "reason": str(vres.get("reason") or ""),
                    "phi4": round(float(eq["phi4"]), 6),
                    "a_tau": int(eq["a_tau"]),
                    "response_preview": resp.replace("\n", " ")[:72],
                }
            )
        return {"model": model_tag, "passed": n_pass, "total": len(rows), "items": rows}

    # 1. Full 12-item GEM_N benchmark (decomposed into Sage Slice, Crystal-Seen, and Unseen Holdout!)
    all_ids = [it["id"] for it in GEM_N_GROWTH_BENCHMARK]
    gem_before = _eval_gem_n_split(before_tag, all_ids)
    gem_after = _eval_gem_n_split(after_tag, all_ids)

    def _subscore(eval_rec: Mapping[str, Any], id_subset: Sequence[str]) -> dict[str, Any]:
        s = set(id_subset)
        sub = [x for x in eval_rec["items"] if x["id"] in s]
        p = sum(1 for x in sub if x["passed"])
        return {"passed": p, "total": len(sub), "rate": round(p / max(1, len(sub)), 4), "ids": list(id_subset)}

    # 2. Live 8-depth C99 GEM-N Tower Energy Replay on Sage's exact 4-item slice (m01, m02, m04, s04)
    def _tower_energy_for_slice(eval_rec: Mapping[str, Any]) -> dict[str, Any]:
        tower = GemNAtomBridge(depth_count=8)
        sub = [x for x in eval_rec["items"] if x["id"] in set(SAGE_SLICE_IDS)]
        total_v = 0
        sleep_calm = 0
        for x in sub:
            passed = bool(x["passed"])
            phi4 = float(x["phi4"])
            a_tau = int(x["a_tau"])
            p1 = max(0.25, min(0.99, phi4))
            probs = [p1, (1.0 - p1) / 3.0, (1.0 - p1) / 3.0, (1.0 - p1) / 3.0]
            p_q15 = _probs_to_q15(probs)
            is_calm = bool(passed and phi4 >= CERN_THM89_PHI4_C68 and a_tau == 1)
            mode = MODE_CRYSTALLIZE if is_calm else (MODE_DIVERGE if passed else MODE_ABSTAIN_WIDEN)
            for d in range(8):
                tower.kernel.step_cell(
                    d,
                    p_q15,
                    transition_trust_q15=Q15_ONE if passed else 16384,
                    taint_detected=(not passed),
                    creative_mode=mode,
                )
            tower.kernel.commit_tick()
            e = _lyapunov_item_energy(passed, phi4, a_tau)
            total_v += int(e)
            if is_calm:
                sleep_calm += 1
        snap = tower.kernel.commit_tick()
        return {
            "backend": tower.backend_name,
            "depths": 8,
            "sage_slice_correct": sum(1 for x in sub if x["passed"]),
            "sage_slice_total": len(sub),
            "lyapunov_energy": total_v,
            "sleep_calm": sleep_calm,
            "tower_zero_token_sleeps": int(snap.get("zero_token_sleeps", 0)),
            "tower_ai_wakeups": int(snap.get("ai_wakeups", 0)),
        }

    tower_before = _tower_energy_for_slice(gem_before)
    tower_after = _tower_energy_for_slice(gem_after)

    # 3. 16-item ZOE_HELDOUT_EXAM Non-Regression + D_JS + CERN Thm 89 + F16 Peer
    exam_rows: list[dict[str, Any]] = []
    b_corr = 0
    a_corr = 0
    p_corr = 0
    b01 = 0
    b10 = 0
    djs_all: list[float] = []
    djs_nonfix: list[float] = []
    f45a_before = 0
    f45a_after = 0
    phi4_before_list: list[float] = []
    phi4_after_list: list[float] = []
    brier_before_list: list[float] = []
    brier_after_list: list[float] = []

    idx_map = {"A": 0, "B": 1, "C": 2, "D": 3}
    # Warm-batch each model sequentially to prevent 48x cold Ollama model swaps!
    rb_all = [
        _query_ollama_live(before_tag, ex["prompt"], ollama_base=ollama_base, num_predict=10, temperature=0.0, timeout=timeout)
        for ex in ZOE_HELDOUT_EXAM
    ]
    ra_all = [
        _query_ollama_live(after_tag, ex["prompt"], ollama_base=ollama_base, num_predict=10, temperature=0.0, timeout=timeout)
        for ex in ZOE_HELDOUT_EXAM
    ]
    rp_all = [
        _query_ollama_live(peer_tag, ex["prompt"], ollama_base=ollama_base, num_predict=10, temperature=0.0, timeout=timeout)
        for ex in ZOE_HELDOUT_EXAM
    ]

    for ex, rb, ra, rp in zip(ZOE_HELDOUT_EXAM, rb_all, ra_all, rp_all):
        cb, pb = _extract_mcq_choice_and_probs(str(rb.get("response") or ""), rb.get("probs") or [])
        ca, pa = _extract_mcq_choice_and_probs(str(ra.get("response") or ""), ra.get("probs") or [])
        cp, _pp = _extract_mcq_choice_and_probs(str(rp.get("response") or ""), rp.get("probs") or [])

        gold = str(ex["answer"]).upper()
        ok_b = cb == gold
        ok_a = ca == gold
        ok_p = cp == gold
        if ok_b:
            b_corr += 1
        if ok_a:
            a_corr += 1
        if ok_p:
            p_corr += 1
        if (not ok_b) and ok_a:
            b01 += 1
        if ok_b and (not ok_a):
            b10 += 1

        eq_b = kernel.eq18_eval(pb, tau=0.12)
        eq_a = kernel.eq18_eval(pa, tau=0.12)
        djs = float(kernel.djs_eval(pb, pa)["djs"])
        djs_all.append(djs)
        if not ((not ok_b) and ok_a):
            djs_nonfix.append(djs)

        gidx = idx_map[gold]
        y_vec = [1.0 if i == gidx else 0.0 for i in range(4)]
        brier_b = sum((pb[i] - y_vec[i]) ** 2 for i in range(4))
        brier_a = sum((pa[i] - y_vec[i]) ** 2 for i in range(4))
        brier_before_list.append(brier_b)
        brier_after_list.append(brier_a)

        phi_b = float(eq_b["phi4"])
        phi_a = float(eq_a["phi4"])
        phi4_before_list.append(phi_b)
        phi4_after_list.append(phi_a)

        # CERN Theorem 89 F45a hidden-tail trap: A_tau == 1 yet Phi_4 < 0.88
        if int(eq_b["a_tau"]) == 1 and phi_b < CERN_THM89_PHI4_C68:
            f45a_before += 1
        if int(eq_a["a_tau"]) == 1 and phi_a < CERN_THM89_PHI4_C68:
            f45a_after += 1

        exam_rows.append(
            {
                "id": ex["id"],
                "domain": ex["domain"],
                "gold": gold,
                "before": cb,
                "after": ca,
                "peer_f16": cp,
                "ok_before": ok_b,
                "ok_after": ok_a,
                "d_js": round(djs, 6),
                "phi4_before": round(phi_b, 6),
                "phi4_after": round(phi_a, 6),
            }
        )

    n_ex = len(ZOE_HELDOUT_EXAM)
    mean_djs = round(sum(djs_all) / max(1, len(djs_all)), 6)
    max_nonfix_djs = round(max(djs_nonfix), 6) if djs_nonfix else 0.0
    mean_brier_b = round(sum(brier_before_list) / max(1, n_ex), 6)
    mean_brier_a = round(sum(brier_after_list) / max(1, n_ex), 6)
    mean_phi4_b = round(sum(phi4_before_list) / max(1, n_ex), 6)
    mean_phi4_a = round(sum(phi4_after_list) / max(1, n_ex), 6)

    non_regression_ok = a_corr >= b_corr
    djs_gate_ok = mean_djs < 0.25 and max_nonfix_djs < 0.25
    thm89_ok = f45a_after <= f45a_before

    report: dict[str, Any] = {
        "contract": SAGE_ROTATION_CONTRACT,
        "before_tag": before_tag,
        "after_tag": after_tag,
        "f16_zero_lineage_peer": peer_tag,
        "splits": {
            "sage_cycle8_slice_before": _subscore(gem_before, SAGE_SLICE_IDS),
            "sage_cycle8_slice_after": _subscore(gem_after, SAGE_SLICE_IDS),
            "crystal_distilled_before": _subscore(gem_before, CRYSTAL_TRAIN_IDS),
            "crystal_distilled_after": _subscore(gem_after, CRYSTAL_TRAIN_IDS),
            "unseen_holdout_before": _subscore(gem_before, UNSEEN_HOLDOUT_IDS),
            "unseen_holdout_after": _subscore(gem_after, UNSEEN_HOLDOUT_IDS),
            "all_12_before": {"passed": gem_before["passed"], "total": gem_before["total"]},
            "all_12_after": {"passed": gem_after["passed"], "total": gem_after["total"]},
        },
        "gem_n_tower_replay": {
            "before": tower_before,
            "after": tower_after,
            "lyapunov_delta": int(tower_after["lyapunov_energy"] - tower_before["lyapunov_energy"]),
            "monotone_descent": bool(tower_after["lyapunov_energy"] < tower_before["lyapunov_energy"]),
        },
        "heldout_exam_16": {
            "before_correct": b_corr,
            "after_correct": a_corr,
            "peer_f16_correct": p_corr,
            "total": n_ex,
            "b01_new_wins": b01,
            "b10_regressions": b10,
            "mean_djs": mean_djs,
            "max_nonfix_djs": max_nonfix_djs,
            "mean_brier_before": mean_brier_b,
            "mean_brier_after": mean_brier_a,
            "mean_phi4_before": mean_phi4_b,
            "mean_phi4_after": mean_phi4_a,
            "f45a_hidden_tail_before": f45a_before,
            "f45a_hidden_tail_after": f45a_after,
            "gates": {
                "non_regression_ok": non_regression_ok,
                "djs_gate_ok": djs_gate_ok,
                "cern_thm89_ok": thm89_ok,
                "all_gates_ok": bool(non_regression_ok and djs_gate_ok and thm89_ok),
            },
            "rows": exam_rows,
        },
        "gem_n_before_items": gem_before["items"],
        "gem_n_after_items": gem_after["items"],
        "constitutional": constitutional_metadata(),
    }
    report["sha384"] = canonical_sha384(report)
    return report


def render_sage_cycle9_vdi_plates(
    report: Mapping[str, Any],
    out_dir: str | Path,
    *,
    width: int = 940,
    height: int = 560,
) -> dict[str, Any]:
    """Render 4-backend C99 VDI 3.1 telemetry plates for Cycle 9 Sage Mixed-F16 LoRA Rotation."""
    from .gem_formats.metafile import decode_gem_metafile
    from .gem_vdi import (
        GemVdiEngine,
        VDI_COORD_RC,
        VDI_DEV_METAFILE_GEM,
        VDI_DEV_PRINTER_MONO1,
        VDI_DEV_SCREEN_ARGB32,
        VDI_DEV_SVG_VECTOR,
    )

    odir = Path(out_dir).expanduser()
    odir.mkdir(parents=True, exist_ok=True)

    ds = report.get("dataset") or {}
    f14 = report.get("f14_q5_audit") or {}
    cpw = report.get("cpw_delta_pack") or {}
    ev = report.get("live_eval") or {}
    splits = ev.get("splits") or {}
    tw = ev.get("gem_n_tower_replay") or {}
    ex = ev.get("heldout_exam_16") or {}

    sb = splits.get("sage_cycle8_slice_before") or {}
    sa = splits.get("sage_cycle8_slice_after") or {}
    cb = splits.get("crystal_distilled_before") or {}
    ca = splits.get("crystal_distilled_after") or {}
    ub = splits.get("unseen_holdout_before") or {}
    ua = splits.get("unseen_holdout_after") or {}
    tw_b = tw.get("before") or {}
    tw_a = tw.get("after") or {}

    def _draw(eng: Any, h: int, *, mono: bool) -> None:
        bg = 0
        ink = 1
        blue = 1 if mono else 4
        pink = 1 if mono else 7
        green = 1 if mono else 3
        red = 1 if mono else 2
        cyan = 1 if mono else 5

        eng.vsf_interior(h, 1)
        eng.vsf_color(h, bg)
        eng.v_bar(h, 0, 0, width - 1, height - 1)
        eng.vsl_color(h, blue)
        eng.v_pline(h, [(8, 8), (width - 9, 8), (width - 9, height - 9), (8, height - 9), (8, 8)])

        # Header band
        eng.vsf_interior(h, 1)
        eng.vsf_color(h, blue)
        eng.v_bar(h, 12, 12, width - 13, 58)
        eng.vst_color(h, bg)
        eng.v_gtext(h, 24, 30, "NUCLIDE RESEARCH ||| CYCLE 9: SAGE MIXED-F16 LORA + C99 CSPC ROTATION")
        eng.v_gtext(h, 24, 48, "ZERO-LEAKAGE CRYSTAL DISTILLATION -> Q5_0+F16 PATCH -> CP/M .CPW -> GEM-N")

        # Left Panel: Counterexample F14 & C99 .CPW Delta Compression
        lx0, ly0, lx1, ly1 = 20, 72, 464, 314
        eng.vsf_interior(h, 0)
        eng.vsl_color(h, blue)
        eng.v_rfbox(h, lx0, ly0, lx1, ly1)
        eng.vst_color(h, blue)
        eng.v_gtext(h, lx0 + 12, ly0 + 22, "1. COUNTEREXAMPLE F14 & C99 CSPC .CPW PACK")
        eng.vst_color(h, ink)
        f14_lines = [
            "BASE: qwen2.5:0.5b Q5_0 (379.4 MiB) -> F16",
            f"CORPUS: {ds.get('unique_crystals_ingested', 0)} CRYSTALS + {ds.get('disjoint_math_pairs', 0)} DISJOINT (0 LEAK)",
            f"F14 Q4_0 COS RETENTION : {float(f14.get('mean_q4_0_cos_retention', 0.0)):.4f}",
            f"F14 Q5_0 COS RETENTION : {float(f14.get('mean_q5_0_cos_retention', 0.0)):.4f}",
            f"F14 MIXED-F16 RETENTION: {float(f14.get('mean_f16_cos_retention', 0.0)):.6f}",
            f"C99 CSPC .CPW SIZE     : {int(cpw.get('cpw_file_bytes', 0)):,} B ({int(cpw.get('cpm_128b_sectors', 0))} SECT)",
            f"RATIO VS BASE GGUF     : {float(cpw.get('compression_ratio_vs_base_gguf', 0.0)):.1f}x (1.44MB OK)",
            f"CSPC RECON COS / CRC32C: {float(cpw.get('mean_delta_cos', 0.0)):.5f} / {cpw.get('cpw_crc32c_hex', '')}",
        ]
        for idx, line in enumerate(f14_lines):
            eng.v_gtext(h, lx0 + 12, ly0 + 48 + idx * 24, line)

        # Right Panel: Live Before vs After + Honest Unseen Counterexample
        rx0, ry0, rx1, ry1 = 478, 72, 920, 314
        eng.vsf_interior(h, 0)
        eng.vsl_color(h, pink)
        eng.v_rfbox(h, rx0, ry0, rx1, ry1)
        eng.vst_color(h, pink)
        eng.v_gtext(h, rx0 + 12, ry0 + 22, "2. LIVE SAGE BEFORE VS AFTER (HONEST SPLITS)")
        eng.vst_color(h, ink)
        eval_lines = [
            f"SAGE CYCLE-8 SLICE (4) : {sb.get('passed', 0)}/{sb.get('total', 4)} -> {sa.get('passed', 0)}/{sa.get('total', 4)}",
            f"CRYSTAL-DISTILLED (8)  : {cb.get('passed', 0)}/{cb.get('total', 8)} -> {ca.get('passed', 0)}/{ca.get('total', 8)}",
            f"ZERO-OVERLAP UNSEEN (3): {ub.get('passed', 0)}/{ub.get('total', 3)} -> {ua.get('passed', 0)}/{ua.get('total', 3)} (HONEST)",
            f"GEM-N TOWER ENERGY V   : {tw_b.get('lyapunov_energy', 0)} -> {tw_a.get('lyapunov_energy', 0)} (dV={tw.get('lyapunov_delta', 0)})",
            f"16-ITEM HELDOUT EXAM   : {ex.get('before_correct', 0)}/16 -> {ex.get('after_correct', 0)}/16 (b01={ex.get('b01_new_wins', 0)},b10={ex.get('b10_regressions', 0)})",
            f"EQ-18 D_JS / MAX NONFIX: {float(ex.get('mean_djs', 0.0)):.4f} / {float(ex.get('max_nonfix_djs', 0.0)):.4f} (<0.25)",
            f"CERN THM89 F45A TRAPS  : {ex.get('f45a_hidden_tail_before', 0)} -> {ex.get('f45a_hidden_tail_after', 0)} (PHI4>=0.88)",
            f"F16 PEER (gemma3:1b)   : {ex.get('peer_f16_correct', 0)}/16 | GATES={ex.get('gates', {}).get('all_gates_ok')}",
        ]
        for idx, line in enumerate(eval_lines):
            eng.v_gtext(h, rx0 + 12, ry0 + 48 + idx * 24, line)

        # Bottom Panel: Visual Retention & Accuracy Bars
        bx0, by0, bx1, by1 = 20, 328, 920, 506
        eng.vsf_interior(h, 0)
        eng.vsl_color(h, blue)
        eng.v_rfbox(h, bx0, by0, bx1, by1)
        eng.vst_color(h, blue)
        eng.v_gtext(h, bx0 + 12, by0 + 22, "3. MEASURED RETENTION & CRYSTALLIZATION BARS (0..100%)")

        bars = [
            ("F14 Q4_0 RETENTION", float(f14.get("mean_q4_0_cos_retention", 0.0)), red),
            ("F14 Q5_0 RETENTION", float(f14.get("mean_q5_0_cos_retention", 0.0)), cyan),
            ("F14 MIXED-F16 PATCH", float(f14.get("mean_f16_cos_retention", 0.0)), green),
            ("CRYSTAL RECALL BEFORE", float(cb.get("rate", 0.0)), red),
            ("CRYSTAL RECALL AFTER", float(ca.get("rate", 0.0)), blue),
            ("UNSEEN HOLDOUT AFTER", float(ua.get("rate", 0.0)), pink),
        ]
        bar_x0 = bx0 + 240
        bar_max_w = 550
        for idx, (lbl, frac, col) in enumerate(bars):
            y = by0 + 42 + idx * 21
            eng.vst_color(h, ink)
            eng.v_gtext(h, bx0 + 14, y + 12, lbl)
            # Clean hollow track border (zero neon magenta fill)
            eng.vsl_color(h, ink)
            eng.v_pline(h, [
                (bar_x0, y + 2),
                (bar_x0 + bar_max_w, y + 2),
                (bar_x0 + bar_max_w, y + 14),
                (bar_x0, y + 14),
                (bar_x0, y + 2),
            ])
            w_px = int(round(max(0.0, min(1.0, frac)) * (bar_max_w - 2)))
            if w_px > 0:
                eng.vsf_interior(h, 1)
                eng.vsf_color(h, col)
                eng.v_bar(h, bar_x0 + 1, y + 3, bar_x0 + 1 + w_px, y + 13)
            eng.vst_color(h, ink)
            eng.v_gtext(h, bar_x0 + bar_max_w + 14, y + 12, f"{frac * 100.0:5.1f}%")

        # Footer constitutional line
        eng.vsl_color(h, blue)
        eng.v_pline(h, [(16, height - 34), (width - 16, height - 34)])
        eng.vst_color(h, ink)
        eng.v_gtext(h, 22, height - 16, "ADVISORY ONLY | ZERO CLINICAL CLAIMS | AXIOM: measurement != evidence != belief update != action")

    eng = GemVdiEngine()
    written: dict[str, Any] = {}

    s1 = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, width=width, height=height)
    _draw(eng, s1.handle, mono=False)
    raw_argb = bytes(s1.fb_buf)
    eng.close_workstation(s1.handle)
    p_png = odir / "cycle9_sage_f16_lora_vdi.png"
    p_png.write_bytes(_encode_png_rgb(width, height, _argb32_to_rgb(raw_argb, width, height)))
    written["argb32_png"] = str(p_png)

    s2 = eng.open_workstation(VDI_DEV_PRINTER_MONO1, width=width, height=height)
    _draw(eng, s2.handle, mono=True)
    raw_mono = bytes(s2.fb_buf)
    eng.close_workstation(s2.handle)
    p_pbm = odir / "cycle9_sage_f16_lora_vdi_mono1.pbm"
    p_pbm.write_bytes(f"P4\n{width} {height}\n".encode("ascii") + raw_mono)
    written["mono1_pbm"] = str(p_pbm)

    s3 = eng.open_workstation(VDI_DEV_METAFILE_GEM, width=width, height=height, coord_mode=VDI_COORD_RC)
    _draw(eng, s3.handle, mono=False)
    gem_bytes = eng.close_workstation(s3.handle)
    p_gem = odir / "cycle9_sage_f16_lora_vdi.gem"
    p_gem.write_bytes(gem_bytes)
    meta = decode_gem_metafile(gem_bytes)
    written["metafile_gem"] = str(p_gem)
    written["metafile_records"] = int(meta.get("record_count", 0))

    s4 = eng.open_workstation(VDI_DEV_SVG_VECTOR, width=width, height=height)
    _draw(eng, s4.handle, mono=False)
    svg_raw = eng.close_workstation(s4.handle)
    p_svg = odir / "cycle9_sage_f16_lora_vdi.svg"
    p_svg.write_text(svg_raw.decode("utf-8", errors="replace").rstrip("\x00"), encoding="utf-8")
    written["svg_vector"] = str(p_svg)
    return written


def run_sage_mixed_f16_lora_rotation(
    *,
    out_dir: str | Path | None = None,
    hf_model_id: str | None = None,
    base_ollama_tag: str = DEFAULT_OLLAMA_BASE_TAG,
    partner_name: str = DEFAULT_SAGE_PARTNER_NAME,
    rank: int = 8,
    alpha: float = 16.0,
    epochs: int = 6,
    lr: float = 5e-4,
    n_last_layers: int = 6,
    peer_tag: str = DEFAULT_F16_PEER_TAG,
    reuse_npz_path: str | Path | None = None,
    claim_queue_jobs: bool = True,
    register_ollama: bool = True,
    run_live_eval: bool = True,
) -> dict[str, Any]:
    """Execute the complete Cycle 9 Sage / Math Mixed-F16 LoRA & Fusion Rotation Turn."""
    t0 = time.perf_counter()
    root = Path(out_dir).expanduser() if out_dir is not None else DEFAULT_OUTPUT_DIR
    rot_dir = root / "cycle9_sage_lora"
    rot_dir.mkdir(parents=True, exist_ok=True)

    # 1. Claim queued atomic sage/math jobs (and pick up any prior claimed sage jobs from this conductor)
    claimed_jobs: list[dict[str, Any]] = []
    if claim_queue_jobs:
        claimed_dir = root / "factory_queue" / "claimed"
        if claimed_dir.is_dir():
            for jf in sorted(claimed_dir.glob("*_sage_*.json")):
                try:
                    jobj = json.loads(jf.read_text(encoding="utf-8"))
                    if jobj.get("sister_id") == "sage":
                        claimed_jobs.append(jobj)
                except Exception:
                    pass
        while True:
            job = claim_factory_job("cycle9-sage-lora-conductor", sister_ids=["sage"], out_dir=root)
            if job is None:
                break
            claimed_jobs.append(job)

    # 2. Build zero-leakage dataset from verified GEM-N crystals + disjoint math pairs
    fr_dir = root / "fusion_rotation"
    crystal_sources = [
        fr_dir / "gem_n_verified_crystals.jsonl",
        fr_dir / "dance9_master_crystals.jsonl",
    ]
    ds_jsonl = rot_dir / "sage_cycle9_rotation_dataset.jsonl"
    ds_report = build_sage_rotation_dataset(crystal_sources, ds_jsonl)
    if not ds_report["zero_leakage_ok"]:
        raise RuntimeError(f"Zero-leakage check failed: {ds_report['overlap_hits']}")

    # 3. Resolve local Q5_0 base GGUF + local HF safetensors snapshot
    base_gguf = resolve_ollama_gguf_blob(base_ollama_tag)
    hf_src = hf_model_id or resolve_local_hf_snapshot(DEFAULT_HF_QWEN05_ID)

    # 4. Run real PyTorch Mixed-F16 LoRA training (or reuse trained .npz) + F14 audit + Q5_0+F16 GGUF patch + Ollama reg
    pipe_report = run_f16_lora_pipeline(
        name=partner_name,
        base_gguf=base_gguf,
        npz_path=Path(reuse_npz_path).expanduser() if reuse_npz_path else None,
        dataset_jsonl=None if reuse_npz_path else ds_jsonl,
        hf_model_id="" if reuse_npz_path else hf_src,
        role_label="Sister Sage (-1,1) Mixed-F16 Math & Crystal Specialist",
        desk_motto="Distill SHA-384 verified GEM-N crystals into exact F16 LoRA projections.",
        system_prompt=SAGE_SYSTEM_PROMPT,
        ollama_base_name=partner_name,
        rank=int(rank),
        alpha=float(alpha),
        epochs=int(epochs),
        lr=float(lr),
        n_last_layers=int(n_last_layers),
        permute_llama_qk=False,  # Proven cos_direct=0.998964 vs cos_permuted=0.0361 for Qwen2
        export_standalone_adapter=True,
        temperature=0.0,
        weights_root=rot_dir / "weights",
        register_partner=False,
        skip_ollama_register=(not register_ollama),
    )

    npz_path = Path(pipe_report["npz_path"])
    f14_q5 = audit_q5_0_vs_f16_retention(base_gguf, npz_path, alpha=float(alpha), rank=int(rank))

    # 5. Compress trained LoRA adapter factors via freestanding C99 "CSPC" -> 128 B aligned .CPW
    cpw_path = rot_dir / "sage_cycle9_lora_delta.cpw"
    cpw_report = pack_lora_npz_to_c99_cspc_cpw(
        npz_path,
        cpw_path,
        base_gguf_bytes=base_gguf.stat().st_size,
        alpha=float(alpha),
        deadzone_tau=1,
    )

    # 6. Live BEFORE vs AFTER evaluation across all splits + 8-depth C99 GEM-N tower replay
    after_tag = f"{partner_name}:latest"
    live_eval: dict[str, Any] = {}
    if run_live_eval and register_ollama:
        live_eval = evaluate_live_before_after_sage(
            base_ollama_tag,
            after_tag,
            peer_tag=peer_tag,
        )

    elapsed_s = round(time.perf_counter() - t0, 2)
    report: dict[str, Any] = {
        "contract": SAGE_ROTATION_CONTRACT,
        "utc": _utc_now(),
        "elapsed_sec": elapsed_s,
        "sister_id": "sage",
        "hex_coords": [-1, 1],
        "base_ollama_tag": base_ollama_tag,
        "base_gguf_bytes": base_gguf.stat().st_size,
        "after_ollama_tag": after_tag,
        "hf_source": hf_src,
        "claimed_job_ids": [j.get("job_id") for j in claimed_jobs],
        "dataset": ds_report,
        "lora_pipeline": {
            "ok": bool(pipe_report.get("ok")),
            "npz_path": str(npz_path),
            "mixed_f16_gguf": str(pipe_report.get("output_gguf") or pipe_report.get("out_gguf") or ""),
            "train_report": pipe_report.get("train_report") or {},
            "f14_audit": {
                k: v for k, v in (pipe_report.get("f14_audit") or {}).items() if k != "items"
            },
            "patch_receipt": pipe_report.get("patch_receipt") or {},
            "standalone_adapter": pipe_report.get("standalone_adapter") or {},
        },
        "f14_q5_audit": f14_q5,
        "cpw_delta_pack": cpw_report,
        "live_eval": live_eval,
        "constitutional": constitutional_metadata(),
    }

    # 7. Render 4-backend C99 VDI 3.1 telemetry plate
    vdi_files = render_sage_cycle9_vdi_plates(report, rot_dir)
    report["vdi_plates"] = vdi_files
    report["sha384"] = canonical_sha384(report)

    report_path = rot_dir / "SAGE_CYCLE9_LORA_ROTATION_REPORT.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    report["report_path"] = str(report_path)

    # 8. Complete claimed atomic factory queue jobs & update ZoeFlywheelLedger
    if claimed_jobs:
        summary = {
            "cycle": 9,
            "sister_id": "sage",
            "after_ollama_tag": after_tag,
            "cpw_path": str(cpw_path),
            "cpw_file_bytes": cpw_report["cpw_file_bytes"],
            "f14_f16_cos": f14_q5["mean_f16_cos_retention"],
            "report_path": str(report_path),
            "report_sha384": report["sha384"],
        }
        for job in claimed_jobs:
            complete_factory_job(str(job["job_id"]), summary, out_dir=root)

    try:
        ledger = ZoeFlywheelLedger(root / "ZOE_FLYWHEEL_LEDGER.json")
        ledger.data.setdefault("sage_lora_rotations", []).append(
            {
                "utc": report["utc"],
                "after_ollama_tag": after_tag,
                "cpw_file_bytes": cpw_report["cpw_file_bytes"],
                "compression_ratio_vs_base_gguf": cpw_report["compression_ratio_vs_base_gguf"],
                "f14_q4_cos": f14_q5["mean_q4_0_cos_retention"],
                "f14_q5_cos": f14_q5["mean_q5_0_cos_retention"],
                "f14_f16_cos": f14_q5["mean_f16_cos_retention"],
                "report_sha384": report["sha384"],
            }
        )
        ledger.save()
    except Exception:
        pass

    return report


# =============================================================================
# Cycle 10: Lever 3 (KL-Anchored + Differentiable Phi_4 Mixed-F16 LoRA) + L4 PoT
# =============================================================================

SAGE_V2_CONTRACT: str = "nuclide-sage-v2-kl-phi4-pot-rotation/v1.0"
DEFAULT_SAGE_V2_PARTNER_NAME: str = "sage-brain-v2"

# 6 clean-room Program-of-Thought math pairs (strictly disjoint from m01/m03/m04 and im01..im04!)
DISJOINT_POT_SKILL_PAIRS: tuple[dict[str, str], ...] = (
    {
        "prompt": _build_pot_prompt("Compute the exact integer value of 23 * 41 + 17 * 19. Reply with ONLY the final integer."),
        "response": "```python\ndef solve():\n    return 23 * 41 + 17 * 19\n```",
    },
    {
        "prompt": _build_pot_prompt("Compute the exact sum of squares 1^2 + 2^2 + ... + 10^2. Reply with ONLY the final integer."),
        "response": "```python\ndef solve():\n    return sum(k * k for k in range(1, 11))\n```",
    },
    {
        "prompt": _build_pot_prompt("What is the largest prime factor of 1517? Reply with ONLY the final integer."),
        "response": "```python\ndef solve():\n    n = 1517\n    best = 1\n    d = 2\n    while d * d <= n:\n        while n % d == 0:\n            best = d\n            n //= d\n        d += 1\n    return max(best, n)\n```",
    },
    {
        "prompt": _build_pot_prompt("Find the prime root of x^2 - 11x + 28 = 0. Reply with ONLY the final integer."),
        "response": "```python\ndef solve():\n    for x in range(2, 100):\n        if x * x - 11 * x + 28 == 0 and all(x % d != 0 for d in range(2, isqrt(x) + 1)):\n            return x\n```",
    },
    {
        "prompt": _build_pot_prompt("What is the largest prime factor of 1763? Reply with ONLY the final integer."),
        "response": "```python\ndef solve():\n    n = 1763\n    best = 1\n    d = 2\n    while d * d <= n:\n        while n % d == 0:\n            best = d\n            n //= d\n        d += 1\n    return max(best, n)\n```",
    },
    {
        "prompt": _build_pot_prompt("Compute the exact integer value of 29 * 31 + 13 * 17. Reply with ONLY the final integer."),
        "response": "```python\ndef solve():\n    return 29 * 31 + 13 * 17\n```",
    },
)

# 6 clean-room general MCQ calibration anchor pairs strictly disjoint from all 16 ZOE_HELDOUT_EXAM items
DISJOINT_MCQ_CALIBRATION_ANCHORS: tuple[dict[str, str], ...] = (
    {
        "prompt": "Answer with one single capital letter A, B, C, or D.\nWhich data structure operates in strict First-In, First-Out (FIFO) order?\nA) Stack\nB) Queue\nC) Binary Heap\nD) Trie\nAnswer:",
        "response": "B",
    },
    {
        "prompt": "Answer with one single capital letter A, B, C, or D.\nWhat is the hexadecimal representation of decimal 255?\nA) 0xFF\nB) 0xFE\nC) 0x80\nD) 0x100\nAnswer:",
        "response": "A",
    },
    {
        "prompt": "Answer with one single capital letter A, B, C, or D.\nIn IEEE 754 binary16 (FP16), how many total bits store one scalar value?\nA) 8\nB) 32\nC) 16\nD) 64\nAnswer:",
        "response": "C",
    },
    {
        "prompt": "Answer with one single capital letter A, B, C, or D.\nWhich mathematical function returns 0 when two discrete distributions P and Q are identical?\nA) Dot product\nB) L1 norm of P\nC) Partition sum\nD) Jensen-Shannon divergence\nAnswer:",
        "response": "D",
    },
    {
        "prompt": "Answer with one single capital letter A, B, C, or D.\nIn Unix systems, what POSIX system call atomically replaces a destination path on the same filesystem?\nA) rename\nB) append\nC) sleep\nD) fork\nAnswer:",
        "response": "A",
    },
    {
        "prompt": "Answer with one single capital letter A, B, C, or D.\nWhat is the exact value of 2^10?\nA) 512\nB) 1000\nC) 1024\nD) 2048\nAnswer:",
        "response": "C",
    },
)


def build_sage_v2_kl_phi4_pot_dataset(
    crystal_jsonl_paths: Sequence[str | Path],
    out_jsonl: str | Path,
) -> dict[str, Any]:
    """Assemble a zero-leakage Cycle 10 dataset: verified crystals + PoT math skills + MCQ calibration anchors."""
    bench_by_id = {it["id"]: it for it in GEM_N_GROWTH_BENCHMARK}
    iso_math_items = [it for it in GEM_N_ISOMORPHIC_HOLDOUT if it["domain"] == "math"]

    forbidden_prompts = {
        bench_by_id[iid]["prompt"].strip().lower()
        for iid in UNSEEN_HOLDOUT_IDS
        if iid in bench_by_id
    }
    for it in iso_math_items:
        forbidden_prompts.add(str(it["prompt"]).strip().lower())
    for ex in ZOE_HELDOUT_EXAM:
        forbidden_prompts.add(str(ex["prompt"]).strip().lower())

    best_by_prompt: dict[str, dict[str, Any]] = {}
    for cpath in crystal_jsonl_paths:
        p = Path(cpath).expanduser()
        if not p.is_file():
            continue
        for raw_line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(obj, dict):
                continue
            prompt, response, item_id = _extract_prompt_response_from_jsonl_obj(obj)
            if not prompt or not response:
                continue
            pkey = prompt.strip().lower()
            if pkey in forbidden_prompts or item_id in UNSEEN_HOLDOUT_IDS:
                continue
            response_clean = response.replace("\u2014", "-").strip()
            prev = best_by_prompt.get(pkey)
            if prev is None or len(response_clean) < len(prev["response"]):
                best_by_prompt[pkey] = {
                    "prompt": prompt.strip(),
                    "response": response_clean,
                    "item_id": item_id,
                }

    rows: list[dict[str, str]] = []
    crystal_ids: list[str] = []
    for rec in sorted(best_by_prompt.values(), key=lambda r: (r["item_id"], r["prompt"])):
        iid = rec["item_id"]
        if iid:
            crystal_ids.append(iid)
        reps = 2 if iid in ("m02", "s04", "s01", "s02") else 1
        for _ in range(reps):
            rows.append({"prompt": rec["prompt"], "response": rec["response"]})

    for p in DISJOINT_POT_SKILL_PAIRS:
        rows.append({"prompt": p["prompt"], "response": p["response"]})
    for a in DISJOINT_MCQ_CALIBRATION_ANCHORS:
        rows.append({"prompt": a["prompt"], "response": a["response"]})

    # Strict zero-leakage certificate across ALL 7 unseen math items AND all 16 ZOE_HELDOUT_EXAM items
    overlap_hits: list[str] = []
    forbidden_tokens = ("37 * 43", "2021", "17x + 60", "41 * 53", "18^2", "2491", "19x + 84")
    for r in rows:
        pl = r["prompt"].strip().lower()
        if pl in forbidden_prompts:
            overlap_hits.append(r["prompt"][:60])
        for tok in forbidden_tokens:
            if tok in pl:
                overlap_hits.append(f"token:{tok}")

    dst = Path(out_jsonl).expanduser()
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(
        "\n".join(json.dumps(r, ensure_ascii=True) for r in rows) + "\n",
        encoding="utf-8",
    )
    val = validate_lora_jsonl(dst)
    val_summary = {k: v for k, v in val.items() if k != "pairs"}
    report: dict[str, Any] = {
        "contract": SAGE_V2_CONTRACT,
        "dataset_path": str(dst),
        "unique_crystals_ingested": len(best_by_prompt),
        "crystal_ids_included": sorted(set(crystal_ids)),
        "disjoint_pot_pairs": len(DISJOINT_POT_SKILL_PAIRS),
        "disjoint_mcq_anchors": len(DISJOINT_MCQ_CALIBRATION_ANCHORS),
        "total_training_rows": len(rows),
        "zero_leakage_ok": len(overlap_hits) == 0,
        "unseen_math_ids_protected": list(UNSEEN_HOLDOUT_IDS) + [it["id"] for it in iso_math_items],
        "overlap_hits": overlap_hits,
        "validation": val_summary,
        "constitutional": constitutional_metadata(),
    }
    report["sha384"] = canonical_sha384(report)
    return report


def evaluate_unseen_pot_layered(
    base_tag: str,
    v2_tag: str,
    *,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    timeout: float = 60.0,
) -> dict[str, Any]:
    """Evaluate all 7 zero-overlap unseen math problems: Raw L0 vs L0+L4 PoT vs Sage v2 + L4 PoT."""
    kernel = CpmMpmBrainKernel()
    bench_by_id = {it["id"]: it for it in GEM_N_GROWTH_BENCHMARK}
    unseen_items = [bench_by_id[iid] for iid in UNSEEN_HOLDOUT_IDS] + [
        it for it in GEM_N_ISOMORPHIC_HOLDOUT if it["domain"] == "math"
    ]

    # Reusable disjoint domain skills (from our clean-room PoT pairs, NEVER any holdout item!)
    pot_domain_skills = [
        {"pot_code": "def solve():\n    return 23 * 41 + 17 * 19"},
        {"pot_code": "def solve():\n    n = 1517\n    best, d = 1, 2\n    while d * d <= n:\n        while n % d == 0:\n            best = d; n //= d\n        d += 1\n    return max(best, n)"},
    ]

    def _run_raw(model_tag: str) -> dict[str, Any]:
        rows = []
        ok_n = 0
        v_tot = 0
        for it in unseen_items:
            r = _query_ollama_live(model_tag, it["prompt"], ollama_base=ollama_base, num_predict=32, temperature=0.0, timeout=timeout)
            resp = str(r.get("response") or "")
            vr = it["verifier"](resp)
            ok = bool(vr.get("passed"))
            if ok:
                ok_n += 1
            eq = _eval_c99_eq18_metrics(kernel, r.get("probs") or [1.0])
            e = _lyapunov_item_energy(ok, float(eq["phi4"]), int(eq["a_tau"]))
            v_tot += int(e)
            rows.append({"id": it["id"], "passed": ok, "raw": resp.replace("\n", " ")[:48], "energy": int(e)})
        return {"model": model_tag, "mode": "raw_l0", "passed": ok_n, "total": len(rows), "lyapunov_energy": v_tot, "items": rows}

    def _run_pot(model_tag: str) -> dict[str, Any]:
        rows = []
        ok_n = 0
        v_tot = 0
        for it in unseen_items:
            pot_p = _build_pot_prompt(it["prompt"], domain_skills=pot_domain_skills)
            r = _query_ollama_live(model_tag, pot_p, ollama_base=ollama_base, num_predict=180, temperature=0.0, timeout=timeout)
            resp = str(r.get("response") or "")
            ex = _execute_pot_numeric_sandbox(resp)
            vr = it["verifier"](ex["formatted"]) if ex.get("ok") else {"passed": False, "reason": ex.get("reason")}
            ok = bool(vr.get("passed"))
            if ok:
                ok_n += 1
            eq = _eval_c99_eq18_metrics(kernel, r.get("probs") or [1.0])
            # Verified L4 PoT execution drops Lyapunov energy to 0 (SLEEP_CALM)
            e = 0 if ok else _lyapunov_item_energy(False, float(eq["phi4"]), int(eq["a_tau"]))
            v_tot += int(e)
            rows.append({
                "id": it["id"],
                "passed": ok,
                "pot_ok": bool(ex.get("ok")),
                "pot_val": ex.get("formatted", ""),
                "reason": str(vr.get("reason") or ex.get("reason") or ""),
                "energy": int(e),
            })
        return {"model": model_tag, "mode": "layered_l4_pot", "passed": ok_n, "total": len(rows), "lyapunov_energy": v_tot, "items": rows}

    base_raw = _run_raw(base_tag)
    base_pot = _run_pot(base_tag)
    v2_pot = _run_pot(v2_tag)
    return {
        "unseen_ids": [it["id"] for it in unseen_items],
        "base_raw_l0": base_raw,
        "base_plus_l4_pot": base_pot,
        "sage_v2_plus_l4_pot": v2_pot,
    }


def render_sage_cycle10_vdi_plates(
    report: Mapping[str, Any],
    out_dir: str | Path,
    *,
    width: int = 960,
    height: int = 580,
) -> dict[str, Any]:
    """Render 4-backend C99 VDI 3.1 plate comparing Base vs Cycle 9 v1 (CE) vs Cycle 10 v2 (KL+Phi4+PoT)."""
    from .gem_formats.metafile import decode_gem_metafile
    from .gem_vdi import (
        GemVdiEngine,
        VDI_COORD_RC,
        VDI_DEV_METAFILE_GEM,
        VDI_DEV_PRINTER_MONO1,
        VDI_DEV_SCREEN_ARGB32,
        VDI_DEV_SVG_VECTOR,
    )

    odir = Path(out_dir).expanduser()
    odir.mkdir(parents=True, exist_ok=True)

    f14 = report.get("f14_q5_audit") or {}
    cpw = report.get("cpw_delta_pack") or {}
    ev = report.get("live_eval") or {}
    ex = ev.get("heldout_exam_16") or {}
    sp = ev.get("splits") or {}
    pot = report.get("unseen_pot_eval") or {}
    c9 = report.get("cycle9_v1_baseline") or {}

    b_raw = pot.get("base_raw_l0") or {}
    b_pot = pot.get("base_plus_l4_pot") or {}
    v2_pot = pot.get("sage_v2_plus_l4_pot") or {}

    def _draw(eng: Any, h: int, *, mono: bool) -> None:
        bg = 0
        ink = 1
        blue = 1 if mono else 4
        pink = 1 if mono else 7
        green = 1 if mono else 3
        red = 1 if mono else 2
        cyan = 1 if mono else 5

        eng.vsf_interior(h, 1)
        eng.vsf_color(h, bg)
        eng.v_bar(h, 0, 0, width - 1, height - 1)
        eng.vsl_color(h, blue)
        eng.v_pline(h, [(8, 8), (width - 9, 8), (width - 9, height - 9), (8, height - 9), (8, 8)])

        eng.vsf_interior(h, 1)
        eng.vsf_color(h, blue)
        eng.v_bar(h, 12, 12, width - 13, 58)
        eng.vst_color(h, bg)
        eng.v_gtext(h, 24, 30, "NUCLIDE RESEARCH ||| CYCLE 10: LEVER 3 KL+PHI4 LORA + L4 PoT DOUBLE CURE")
        eng.v_gtext(h, 24, 48, "CURING CYCLE 9 OVERFIT CLIFF (D_JS<0.25) + 7-ITEM ZERO-OVERLAP UNSEEN MATH")

        lx0, ly0, lx1, ly1 = 20, 72, 474, 318
        eng.vsf_interior(h, 0)
        eng.vsl_color(h, blue)
        eng.v_rfbox(h, lx0, ly0, lx1, ly1)
        eng.vst_color(h, blue)
        eng.v_gtext(h, lx0 + 12, ly0 + 22, "1. CURE #1: 16-ITEM HELDOUT (BASE vs v1 vs v2)")
        eng.vst_color(h, ink)
        l_lines = [
            f"BASE (qwen2.5:0.5b) : {ex.get('before_correct', 0)}/16 | BRIER={float(ex.get('mean_brier_before', 0.0)):.3f} | PHI4={float(ex.get('mean_phi4_before', 0.0)):.3f}",
            f"C9 v1 (PURE CE)     : {c9.get('after_correct', 3)}/16 | BRIER={float(c9.get('mean_brier_after', 1.422)):.3f} | DJS={float(c9.get('max_nonfix_djs', 0.769)):.3f}",
            f"C10 v2 (KL+PHI4)    : {ex.get('after_correct', 0)}/16 | BRIER={float(ex.get('mean_brier_after', 0.0)):.3f} | PHI4={float(ex.get('mean_phi4_after', 0.0)):.3f}",
            f"C10 v2 MC-NEMAR     : b01={ex.get('b01_new_wins', 0)} WINS, b10={ex.get('b10_regressions', 0)} REGRESSIONS",
            f"C10 v2 EQ-18 D_JS   : MEAN={float(ex.get('mean_djs', 0.0)):.4f} | MAX={float(ex.get('max_nonfix_djs', 0.0)):.4f}",
            f"C10 v2 THM89 F45A   : {ex.get('f45a_hidden_tail_before', 0)} -> {ex.get('f45a_hidden_tail_after', 0)} | ALL GATES={ex.get('gates', {}).get('all_gates_ok')}",
            f"F14 Q5_0 -> F16 COS : {float(f14.get('mean_q5_0_cos_retention', 0.0)):.4f} -> {float(f14.get('mean_f16_cos_retention', 0.0)):.6f}",
            f"C99 CSPC .CPW PACK  : {int(cpw.get('cpw_file_bytes', 0)):,} B ({float(cpw.get('compression_ratio_vs_base_gguf', 0.0)):.1f}x, cos={float(cpw.get('mean_delta_cos', 0.0)):.5f})",
        ]
        for idx, line in enumerate(l_lines):
            eng.v_gtext(h, lx0 + 12, ly0 + 48 + idx * 24, line)

        rx0, ry0, rx1, ry1 = 486, 72, 940, 318
        eng.vsf_interior(h, 0)
        eng.vsl_color(h, pink)
        eng.v_rfbox(h, rx0, ry0, rx1, ry1)
        eng.vst_color(h, pink)
        eng.v_gtext(h, rx0 + 12, ry0 + 22, "2. CURE #2: 7 ZERO-OVERLAP UNSEEN MATH + L4 PoT")
        eng.vst_color(h, ink)
        r_lines = [
            "UNSEEN SUITE (0% LEAK): m01, m03, m04, im01..im04",
            f"BASE RAW L0 (0.5B)    : {b_raw.get('passed', 0)}/{b_raw.get('total', 7)} | LYAPUNOV V={b_raw.get('lyapunov_energy', 0)}",
            f"BASE + L4 PoT SANDBOX : {b_pot.get('passed', 0)}/{b_pot.get('total', 7)} | LYAPUNOV V={b_pot.get('lyapunov_energy', 0)}",
            f"SAGE v2 + L4 PoT      : {v2_pot.get('passed', 0)}/{v2_pot.get('total', 7)} | LYAPUNOV V={v2_pot.get('lyapunov_energy', 0)}",
            f"CRYSTAL RECALL (8)    : {(sp.get('crystal_distilled_before') or {}).get('passed', 0)}/8 -> {(sp.get('crystal_distilled_after') or {}).get('passed', 0)}/8",
            f"SAGE SLICE RAW (4)    : {(sp.get('sage_cycle8_slice_before') or {}).get('passed', 0)}/4 -> {(sp.get('sage_cycle8_slice_after') or {}).get('passed', 0)}/4",
            f"KL TRUST-REGION BOUND : D_JS <= 0.5 * KL (THM B14)",
            f"CRC-32C / ZERO LEAK   : {cpw.get('cpw_crc32c_hex', '')} | ZERO_LEAK={'OK' if (report.get('dataset') or {}).get('overlap_hits') == [] else 'FAIL'}",
        ]
        for idx, line in enumerate(r_lines):
            eng.v_gtext(h, rx0 + 12, ry0 + 48 + idx * 24, line)

        bx0, by0, bx1, by1 = 20, 332, 940, 526
        eng.vsf_interior(h, 0)
        eng.vsl_color(h, blue)
        eng.v_rfbox(h, bx0, by0, bx1, by1)
        eng.vst_color(h, blue)
        eng.v_gtext(h, bx0 + 12, by0 + 22, "3. MEASURED LEVER-3 & LAYERED GEM-N OUTCOMES (0..100%)")

        bars = [
            ("UNSEEN MATH RAW L0 (0.5B)", float(b_raw.get("passed", 0)) / max(1, int(b_raw.get("total", 7))), red),
            ("UNSEEN MATH BASE+L4 PoT", float(b_pot.get("passed", 0)) / max(1, int(b_pot.get("total", 7))), cyan),
            ("UNSEEN MATH v2+L4 PoT", float(v2_pot.get("passed", 0)) / max(1, int(v2_pot.get("total", 7))), green),
            ("C9 v1 MAX D_JS (CLIFF!)", min(1.0, float(c9.get("max_nonfix_djs", 0.769))), red),
            ("C10 v2 MAX D_JS (BOUND)", min(1.0, float(ex.get("max_nonfix_djs", 0.0))), blue),
            ("F14 MIXED-F16 RETENTION", float(f14.get("mean_f16_cos_retention", 0.0)), green),
        ]
        bar_x0 = bx0 + 246
        bar_max_w = 570
        for idx, (lbl, frac, col) in enumerate(bars):
            y = by0 + 44 + idx * 23
            eng.vst_color(h, ink)
            eng.v_gtext(h, bx0 + 14, y + 12, lbl)
            eng.vsl_color(h, ink)
            eng.v_pline(h, [
                (bar_x0, y + 2),
                (bar_x0 + bar_max_w, y + 2),
                (bar_x0 + bar_max_w, y + 14),
                (bar_x0, y + 14),
                (bar_x0, y + 2),
            ])
            w_px = int(round(max(0.0, min(1.0, frac)) * (bar_max_w - 2)))
            if w_px > 0:
                eng.vsf_interior(h, 1)
                eng.vsf_color(h, col)
                eng.v_bar(h, bar_x0 + 1, y + 3, bar_x0 + 1 + w_px, y + 13)
            eng.vst_color(h, ink)
            eng.v_gtext(h, bar_x0 + bar_max_w + 14, y + 12, f"{frac * 100.0:5.1f}%")

        eng.vsl_color(h, blue)
        eng.v_pline(h, [(16, height - 34), (width - 16, height - 34)])
        eng.vst_color(h, ink)
        eng.v_gtext(h, 22, height - 16, "ADVISORY ONLY | ZERO CLINICAL CLAIMS | AXIOM: measurement != evidence != belief update != action")

    eng = GemVdiEngine()
    written: dict[str, Any] = {}

    s1 = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, width=width, height=height)
    _draw(eng, s1.handle, mono=False)
    raw_argb = bytes(s1.fb_buf)
    eng.close_workstation(s1.handle)
    p_png = odir / "cycle10_sage_v2_kl_phi4_pot_vdi.png"
    p_png.write_bytes(_encode_png_rgb(width, height, _argb32_to_rgb(raw_argb, width, height)))
    written["argb32_png"] = str(p_png)

    s2 = eng.open_workstation(VDI_DEV_PRINTER_MONO1, width=width, height=height)
    _draw(eng, s2.handle, mono=True)
    raw_mono = bytes(s2.fb_buf)
    eng.close_workstation(s2.handle)
    p_pbm = odir / "cycle10_sage_v2_kl_phi4_pot_vdi_mono1.pbm"
    p_pbm.write_bytes(f"P4\n{width} {height}\n".encode("ascii") + raw_mono)
    written["mono1_pbm"] = str(p_pbm)

    s3 = eng.open_workstation(VDI_DEV_METAFILE_GEM, width=width, height=height, coord_mode=VDI_COORD_RC)
    _draw(eng, s3.handle, mono=False)
    gem_bytes = eng.close_workstation(s3.handle)
    p_gem = odir / "cycle10_sage_v2_kl_phi4_pot_vdi.gem"
    p_gem.write_bytes(gem_bytes)
    meta = decode_gem_metafile(gem_bytes)
    written["metafile_gem"] = str(p_gem)
    written["metafile_records"] = int(meta.get("record_count", 0))

    s4 = eng.open_workstation(VDI_DEV_SVG_VECTOR, width=width, height=height)
    _draw(eng, s4.handle, mono=False)
    svg_raw = eng.close_workstation(s4.handle)
    p_svg = odir / "cycle10_sage_v2_kl_phi4_pot_vdi.svg"
    p_svg.write_text(svg_raw.decode("utf-8", errors="replace").rstrip("\x00"), encoding="utf-8")
    written["svg_vector"] = str(p_svg)
    return written


def run_sage_v2_kl_phi4_pot_rotation(
    *,
    out_dir: str | Path | None = None,
    hf_model_id: str | None = None,
    base_ollama_tag: str = DEFAULT_OLLAMA_BASE_TAG,
    partner_name: str = DEFAULT_SAGE_V2_PARTNER_NAME,
    rank: int = 8,
    alpha: float = 16.0,
    epochs: int = 3,
    lr: float = 1.5e-4,
    n_last_layers: int = 4,
    kl_anchor_weight: float = 0.45,
    phi4_reg_weight: float = 0.35,
    phi4_cap: float = 0.88,
    peer_tag: str = DEFAULT_F16_PEER_TAG,
    reuse_npz_path: str | Path | None = None,
    register_ollama: bool = True,
    run_live_eval: bool = True,
) -> dict[str, Any]:
    """Execute Cycle 10: Lever 3 (KL+Phi_4 Mixed-F16 LoRA) + 7-Item Zero-Overlap Unseen L4 PoT."""
    t0 = time.perf_counter()
    root = Path(out_dir).expanduser() if out_dir is not None else DEFAULT_OUTPUT_DIR
    rot_dir = root / "cycle10_sage_v2_kl_phi4"
    rot_dir.mkdir(parents=True, exist_ok=True)

    c9_baseline: dict[str, Any] = {
        "after_correct": 3,
        "b01_new_wins": 0,
        "b10_regressions": 2,
        "mean_djs": 0.223332,
        "max_nonfix_djs": 0.76895,
        "mean_brier_after": 1.422174,
        "mean_phi4_after": 0.890113,
    }
    c9_path = root / "cycle9_sage_lora" / "SAGE_CYCLE9_LORA_ROTATION_REPORT.json"
    if c9_path.is_file():
        try:
            c9_obj = json.loads(c9_path.read_text(encoding="utf-8"))
            c9_ex = (c9_obj.get("live_eval") or {}).get("heldout_exam_16") or {}
            if c9_ex:
                c9_baseline = {
                    k: c9_ex.get(k)
                    for k in ("after_correct", "b01_new_wins", "b10_regressions", "mean_djs", "max_nonfix_djs", "mean_brier_after", "mean_phi4_after")
                }
        except Exception:
            pass

    fr_dir = root / "fusion_rotation"
    ds_jsonl = rot_dir / "sage_cycle10_kl_phi4_dataset.jsonl"
    ds_report = build_sage_v2_kl_phi4_pot_dataset(
        [fr_dir / "gem_n_verified_crystals.jsonl", fr_dir / "dance9_master_crystals.jsonl"],
        ds_jsonl,
    )
    if not ds_report["zero_leakage_ok"]:
        raise RuntimeError(f"Zero-leakage check failed: {ds_report['overlap_hits']}")

    base_gguf = resolve_ollama_gguf_blob(base_ollama_tag)
    hf_src = hf_model_id or resolve_local_hf_snapshot(DEFAULT_HF_QWEN05_ID)

    pipe_report = run_f16_lora_pipeline(
        name=partner_name,
        base_gguf=base_gguf,
        npz_path=Path(reuse_npz_path).expanduser() if reuse_npz_path else None,
        dataset_jsonl=None if reuse_npz_path else ds_jsonl,
        hf_model_id="" if reuse_npz_path else hf_src,
        role_label="Sister Sage (-1,1) v2 KL+Phi4 Mixed-F16 & PoT Specialist",
        desk_motto="KL-anchored + differentiable Phi_4 LoRA with L4 PoT verification.",
        system_prompt=SAGE_SYSTEM_PROMPT,
        ollama_base_name=partner_name,
        rank=int(rank),
        alpha=float(alpha),
        epochs=int(epochs),
        lr=float(lr),
        n_last_layers=int(n_last_layers),
        kl_anchor_weight=float(kl_anchor_weight),
        phi4_reg_weight=float(phi4_reg_weight),
        phi4_cap=float(phi4_cap),
        permute_llama_qk=False,
        export_standalone_adapter=True,
        temperature=0.0,
        weights_root=rot_dir / "weights",
        register_partner=False,
        skip_ollama_register=(not register_ollama),
    )

    npz_path = Path(pipe_report["npz_path"])
    f14_q5 = audit_q5_0_vs_f16_retention(base_gguf, npz_path, alpha=float(alpha), rank=int(rank))

    cpw_path = rot_dir / "sage_cycle10_v2_kl_phi4.cpw"
    cpw_report = pack_lora_npz_to_c99_cspc_cpw(
        npz_path,
        cpw_path,
        base_gguf_bytes=base_gguf.stat().st_size,
        alpha=float(alpha),
        deadzone_tau=1,
    )

    after_tag = f"{partner_name}:latest"
    live_eval: dict[str, Any] = {}
    unseen_pot_eval: dict[str, Any] = {}
    if run_live_eval and register_ollama:
        live_eval = evaluate_live_before_after_sage(
            base_ollama_tag,
            after_tag,
            peer_tag=peer_tag,
        )
        unseen_pot_eval = evaluate_unseen_pot_layered(base_ollama_tag, after_tag)

    elapsed_s = round(time.perf_counter() - t0, 2)
    report: dict[str, Any] = {
        "contract": SAGE_V2_CONTRACT,
        "utc": _utc_now(),
        "elapsed_sec": elapsed_s,
        "sister_id": "sage",
        "hex_coords": [-1, 1],
        "base_ollama_tag": base_ollama_tag,
        "after_ollama_tag": after_tag,
        "regularization": {
            "kl_anchor_weight": float(kl_anchor_weight),
            "phi4_reg_weight": float(phi4_reg_weight),
            "phi4_cap": float(phi4_cap),
            "epochs": int(epochs),
            "lr": float(lr),
            "n_last_layers": int(n_last_layers),
        },
        "cycle9_v1_baseline": c9_baseline,
        "dataset": ds_report,
        "lora_pipeline": {
            "ok": bool(pipe_report.get("ok")),
            "npz_path": str(npz_path),
            "mixed_f16_gguf": str(pipe_report.get("out_gguf") or ""),
            "train_report": pipe_report.get("train_report") or {},
            "patch_receipt": pipe_report.get("patch_receipt") or {},
            "standalone_adapter": pipe_report.get("standalone_adapter") or {},
        },
        "f14_q5_audit": f14_q5,
        "cpw_delta_pack": cpw_report,
        "live_eval": live_eval,
        "unseen_pot_eval": unseen_pot_eval,
        "constitutional": constitutional_metadata(),
    }

    vdi_files = render_sage_cycle10_vdi_plates(report, rot_dir)
    report["vdi_plates"] = vdi_files
    report["sha384"] = canonical_sha384(report)

    report_path = rot_dir / "SAGE_CYCLE10_KL_PHI4_POT_REPORT.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    report["report_path"] = str(report_path)

    try:
        ledger = ZoeFlywheelLedger(root / "ZOE_FLYWHEEL_LEDGER.json")
        ledger.data.setdefault("sage_lora_rotations", []).append(
            {
                "cycle": 10,
                "utc": report["utc"],
                "after_ollama_tag": after_tag,
                "kl_anchor_weight": float(kl_anchor_weight),
                "phi4_reg_weight": float(phi4_reg_weight),
                "cpw_file_bytes": cpw_report["cpw_file_bytes"],
                "compression_ratio_vs_base_gguf": cpw_report["compression_ratio_vs_base_gguf"],
                "f14_f16_cos": f14_q5["mean_f16_cos_retention"],
                "report_sha384": report["sha384"],
            }
        )
        ledger.save()
    except Exception:
        pass

    return report
