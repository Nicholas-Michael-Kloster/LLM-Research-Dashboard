"""Pure-NumPy Mixed-Precision Q4_0 + F16 GGUF LoRA Patcher (Counterexample F14 Fix).

Merging a small rank-8 LoRA delta (||dW||_rms ~ 4e-4) back into 4-bit Q4_0 weights
erases more than 90% of the update direction (Counterexample F14: cosine retention
~ 0.091) because Q4_0 has only 16 discrete quantization levels per 32-weight block.

This module provides a PyTorch-free, pure-Python + NumPy utility that:
1. Measures exact Q4_0 vs. F16 cosine retention of any candidate LoRA delta `dW`
   on base weights `W0` (`measure_q4_0_vs_f16_lora_retention`).
2. Rewrites a GGUF file keeping all untouched tensors verbatim in their original
   quantized format (Q4_0 / Q6_K / Q8_0 / F32 / F16) while upgrading ONLY the
   LoRA-patched tensors to exact F16 (`ggml_type = 1`, cosine retention > 0.999),
   so patched models run natively in Ollama without runtime `ADAPTER` support.

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import math
import os
import struct
from pathlib import Path
from typing import Any

import numpy as np

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS, canonical_sha384

GGUF_PATCH_CONTRACT: str = "gem-gguf-mixed-f16/v2.2"

# GGUF scalar metadata byte widths by gguf_metadata_value_type
_GGUF_SCALAR_FMT: dict[int, tuple[str, int]] = {
    0: ("<B", 1),
    1: ("<b", 1),
    2: ("<H", 2),
    3: ("<h", 2),
    4: ("<I", 4),
    5: ("<i", 4),
    6: ("<f", 4),
    7: ("<?", 1),
    10: ("<Q", 8),
    11: ("<q", 8),
    12: ("<d", 8),
}


def ggml_tensor_nbytes(dims: tuple[int, ...], ggml_type: int) -> int:
    """Return exact raw byte size for a GGUF tensor of shape `dims` and `ggml_type`."""
    n = 1
    for d in dims:
        n *= int(d)
    if ggml_type == 0:  # F32
        return n * 4
    if ggml_type == 1:  # F16
        return n * 2
    if ggml_type == 2:  # Q4_0 (32 weights = 2B f16 scale + 16B nibbles)
        return (n // 32) * 18
    if ggml_type == 3:  # Q4_1
        return (n // 32) * 20
    if ggml_type == 6:  # Q5_0
        return (n // 32) * 22
    if ggml_type == 7:  # Q5_1
        return (n // 32) * 24
    if ggml_type == 8:  # Q8_0 (32 weights = 2B f16 scale + 32B int8)
        return (n // 32) * 34
    if ggml_type == 12:  # Q4_K
        return (n // 256) * 144
    if ggml_type == 13:  # Q5_K
        return (n // 256) * 176
    if ggml_type == 14:  # Q6_K
        return (n // 256) * 210
    raise ValueError(f"Unsupported ggml_type {ggml_type}")


def dequant_q4_0_blocks(raw: bytes, shape: tuple[int, ...]) -> np.ndarray:
    """Dequantize GGML Q4_0 raw bytes into a float32 NumPy array of `shape`."""
    n = int(np.prod(shape))
    if n % 32 != 0:
        raise ValueError(f"Q4_0 element count must be a multiple of 32, got {n}")
    n_blocks = n // 32
    arr = np.frombuffer(raw, dtype=np.uint8).reshape(n_blocks, 18)
    scales = arr[:, :2].copy().view(np.float16).astype(np.float32)  # (n_blocks, 1)
    qs = arr[:, 2:]  # (n_blocks, 16)
    lo = (qs & 0x0F).astype(np.int8) - 8
    hi = ((qs >> 4) & 0x0F).astype(np.int8) - 8
    vals = np.concatenate([lo, hi], axis=1).astype(np.float32) * scales
    return vals.reshape(shape)


def quantize_q4_0_blocks(w: np.ndarray) -> bytes:
    """Quantize a float32 NumPy array into GGML Q4_0 raw bytes."""
    flat = np.ascontiguousarray(w, dtype=np.float32).reshape(-1)
    if flat.size % 32 != 0:
        raise ValueError(f"Q4_0 element count must be a multiple of 32, got {flat.size}")
    blocks = flat.reshape(-1, 32)
    idx_max = np.argmax(np.abs(blocks), axis=1)
    max_signed = blocks[np.arange(blocks.shape[0]), idx_max]
    d = max_signed / -8.0
    inv_d = np.where(d != 0.0, 1.0 / d, 0.0)
    q = np.clip(np.trunc(blocks * inv_d[:, None] + 8.5), 0, 15).astype(np.uint8)
    packed = (q[:, :16] & 0x0F) | ((q[:, 16:] & 0x0F) << 4)
    d_f16 = d.astype(np.float16).view(np.uint8).reshape(-1, 2)
    out = np.concatenate([d_f16, packed], axis=1)
    return out.tobytes()


def _cosine_flat(a: np.ndarray, b: np.ndarray) -> float:
    fa = a.astype(np.float64).reshape(-1)
    fb = b.astype(np.float64).reshape(-1)
    na = float(np.linalg.norm(fa))
    nb = float(np.linalg.norm(fb))
    if na <= 1e-18 or nb <= 1e-18:
        return 0.0
    val = float(np.dot(fa, fb) / (na * nb))
    return max(-1.0, min(1.0, val))


def measure_q4_0_vs_f16_lora_retention(
    w0: np.ndarray,
    dw: np.ndarray,
    *,
    min_q4_retention: float = 0.85,
) -> dict[str, Any]:
    """Compare Q4_0 re-quantization vs. F16 upcast retention of LoRA delta `dw`.

    Demonstrates Counterexample F14 deterministically: when `||dw||_rms` is small
    relative to Q4_0 quantization step size, `q4_0_cos_retention` collapses while
    `f16_cos_retention` stays near 1.0.
    """
    w0_f32 = np.ascontiguousarray(w0, dtype=np.float32)
    dw_f32 = np.ascontiguousarray(dw, dtype=np.float32)
    if w0_f32.shape != dw_f32.shape:
        raise ValueError(f"Shape mismatch: w0={w0_f32.shape} vs dw={dw_f32.shape}")

    # Align w0 to an exact Q4_0 base grid so we isolate delta erasure cleanly
    w0_q4 = dequant_q4_0_blocks(quantize_q4_0_blocks(w0_f32), w0_f32.shape)
    w1_target = w0_q4 + dw_f32

    w1_q4 = dequant_q4_0_blocks(quantize_q4_0_blocks(w1_target), w0_f32.shape)
    w1_f16 = w1_target.astype(np.float16).astype(np.float32)

    q4_cos = _cosine_flat(w1_q4 - w0_q4, dw_f32)
    f16_cos = _cosine_flat(w1_f16 - w0_q4, dw_f32)
    dw_rms = float(np.sqrt(np.mean(dw_f32.astype(np.float64) ** 2)))
    w0_rms = float(np.sqrt(np.mean(w0_q4.astype(np.float64) ** 2)))

    report = {
        "contract": GGUF_PATCH_CONTRACT,
        "shape": list(w0_f32.shape),
        "w0_rms": round(w0_rms, 6),
        "dw_rms": round(dw_rms, 6),
        "q4_0_cos_retention": round(q4_cos, 6),
        "f16_cos_retention": round(f16_cos, 6),
        "f14_erasure_detected": bool(q4_cos < min_q4_retention),
        "recommend_mixed_f16": bool(q4_cos < min_q4_retention and f16_cos > q4_cos),
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    report["receipt_sha384"] = canonical_sha384(report)
    return report


def gguf_to_hf_qk(w: np.ndarray, n_heads: int, head_dim: int) -> np.ndarray:
    """Permute GGUF interleaved RoPE Q/K weight rows into HuggingFace split-half layout."""
    in_dim = w.shape[1]
    return (
        w.reshape(n_heads, head_dim // 2, 2, in_dim)
        .transpose(0, 2, 1, 3)
        .reshape(n_heads * head_dim, in_dim)
    )


def hf_to_gguf_qk(w: np.ndarray, n_heads: int, head_dim: int) -> np.ndarray:
    """Inverse permutation from HuggingFace split-half Q/K layout back to GGUF layout."""
    in_dim = w.shape[1]
    return (
        w.reshape(n_heads, 2, head_dim // 2, in_dim)
        .transpose(0, 2, 1, 3)
        .reshape(n_heads * head_dim, in_dim)
    )


def parse_gguf_header(
    src_gguf: Path,
) -> tuple[dict[str, Any], dict[str, tuple[tuple[int, ...], int, int]], int, bytes]:
    """Parse GGUF KV metadata, tensor table, aligned data offset, and verbatim KV prefix."""
    path = Path(src_gguf)
    with path.open("rb") as f:
        magic = f.read(4)
        if magic != b"GGUF":
            raise ValueError(f"Not a GGUF file: {path}")
        _ver, n_tensors, n_kv = struct.unpack("<IQQ", f.read(20))

        def read_str() -> str:
            n = struct.unpack("<Q", f.read(8))[0]
            return f.read(n).decode("utf-8", errors="replace")

        def read_val(vtype: int) -> Any:
            if vtype == 8:
                return read_str()
            if vtype == 9:
                etype, cnt = struct.unpack("<IQ", f.read(12))
                if etype == 8:
                    return [read_str() for _ in range(cnt)]
                fmt, sz = _GGUF_SCALAR_FMT[etype]
                # Skip large arrays like tokenizer vocab cleanly without bloating RAM
                if cnt > 64:
                    f.seek(sz * cnt, os.SEEK_CUR)
                    return f"<array len={cnt} type={etype}>"
                return [struct.unpack(fmt, f.read(sz))[0] for _ in range(cnt)]
            fmt, sz = _GGUF_SCALAR_FMT[vtype]
            return struct.unpack(fmt, f.read(sz))[0]

        kv: dict[str, Any] = {}
        for _ in range(n_kv):
            k = read_str()
            vt = struct.unpack("<I", f.read(4))[0]
            kv[k] = read_val(vt)
        kv_end = f.tell()

        tensors: dict[str, tuple[tuple[int, ...], int, int]] = {}
        for _ in range(n_tensors):
            name = read_str()
            ndims = struct.unpack("<I", f.read(4))[0]
            dims = tuple(struct.unpack("<Q", f.read(8))[0] for _ in range(ndims))
            gt, off = struct.unpack("<IQ", f.read(12))
            tensors[name] = (dims, gt, off)

        align = int(kv.get("general.alignment", 32))
        pos = f.tell()
        data_off = ((pos + align - 1) // align) * align

        f.seek(0)
        raw_kv_prefix = f.read(kv_end)
    return kv, tensors, data_off, raw_kv_prefix


def write_mixed_precision_f16_gguf(
    src_gguf: Path,
    npz_path: Path,
    out_gguf: Path,
    *,
    alpha: float = 16.0,
    rank: int | None = None,
    permute_llama_qk: bool = True,
) -> dict[str, Any]:
    """Patch LoRA adapters into a GGUF keeping untouched tensors quantized and patched tensors in F16.

    Expects `npz_path` to store `<tensor_name>__A` `(r, in_dim)` and `<tensor_name>__B`
    `(out_dim, r)` pairs for each patched `Q4_0` or `F16`/`F32` tensor.
    """
    src_path = Path(src_gguf)
    out_path = Path(out_gguf)
    kv, tensors, data_off, raw_kv_prefix = parse_gguf_header(src_path)
    align = int(kv.get("general.alignment", 32))
    n_heads = int(kv.get("llama.attention.head_count", 0) or 0)
    n_kv_heads = int(kv.get("llama.attention.head_count_kv", n_heads) or 0)
    emb_len = int(kv.get("llama.embedding_length", 0) or 0)
    head_dim = (emb_len // n_heads) if n_heads > 0 and emb_len > 0 else 0

    npz = np.load(Path(npz_path))
    patched_names = {k.rsplit("__", 1)[0] for k in npz.files if k.endswith("__A")}

    ordered = list(tensors.items())
    new_meta: list[tuple[str, tuple[int, ...], int, int]] = []
    cur_off = 0
    for name, (dims, gt, _old_off) in ordered:
        new_gt = 1 if name in patched_names else gt  # 1 = GGML_TYPE_F16
        nb = ggml_tensor_nbytes(dims, new_gt)
        new_meta.append((name, dims, new_gt, cur_off))
        cur_off += ((nb + align - 1) // align) * align

    header = bytearray(raw_kv_prefix)
    for name, dims, new_gt, off in new_meta:
        nb_name = name.encode("utf-8")
        header.extend(struct.pack("<Q", len(nb_name)))
        header.extend(nb_name)
        header.extend(struct.pack("<I", len(dims)))
        for d in dims:
            header.extend(struct.pack("<Q", int(d)))
        header.extend(struct.pack("<IQ", new_gt, off))

    pad_hdr = ((len(header) + align - 1) // align) * align - len(header)
    header.extend(b"\x00" * pad_hdr)

    cos_checks: list[float] = []
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with src_path.open("rb") as fin, out_path.open("wb") as fout:
        fout.write(header)
        for name, _dims, _new_gt, _new_off in new_meta:
            old_dims, old_gt, old_off = tensors[name]
            fin.seek(data_off + old_off)
            raw_old = fin.read(ggml_tensor_nbytes(old_dims, old_gt))
            if name in patched_names:
                pt_shape = tuple(reversed(old_dims))
                if old_gt == 2:
                    w0 = dequant_q4_0_blocks(raw_old, pt_shape)
                elif old_gt == 1:
                    w0 = np.frombuffer(raw_old, dtype=np.float16).astype(np.float32).reshape(pt_shape)
                elif old_gt == 0:
                    w0 = np.frombuffer(raw_old, dtype=np.float32).copy().reshape(pt_shape)
                else:
                    raise ValueError(f"Unsupported source ggml_type={old_gt} for patched tensor {name}")

                do_qk = bool(permute_llama_qk and n_heads > 0 and head_dim > 0)
                if do_qk and name.endswith("attn_q.weight"):
                    w0_hf = gguf_to_hf_qk(w0, n_heads, head_dim)
                elif do_qk and name.endswith("attn_k.weight"):
                    w0_hf = gguf_to_hf_qk(w0, n_kv_heads, head_dim)
                else:
                    w0_hf = w0

                A = np.asarray(npz[f"{name}__A"], dtype=np.float32)
                B = np.asarray(npz[f"{name}__B"], dtype=np.float32)
                r_eff = int(rank) if rank is not None else int(A.shape[0])
                scale = float(alpha) / max(1, r_eff)
                dw = (B @ A) * scale
                w1_hf = w0_hf + dw
                w1_f16_back = w1_hf.astype(np.float16).astype(np.float32)
                cos_checks.append(_cosine_flat(w1_f16_back - w0_hf, dw))

                if do_qk and name.endswith("attn_q.weight"):
                    w1_gguf = hf_to_gguf_qk(w1_hf, n_heads, head_dim)
                elif do_qk and name.endswith("attn_k.weight"):
                    w1_gguf = hf_to_gguf_qk(w1_hf, n_kv_heads, head_dim)
                else:
                    w1_gguf = w1_hf
                raw_out = np.ascontiguousarray(w1_gguf, dtype=np.float16).tobytes()
            else:
                raw_out = raw_old
            fout.write(raw_out)
            rem = ((len(raw_out) + align - 1) // align) * align - len(raw_out)
            if rem:
                fout.write(b"\x00" * rem)

    mean_cos = (sum(cos_checks) / len(cos_checks)) if cos_checks else 1.0
    min_cos = min(cos_checks) if cos_checks else 1.0
    report = {
        "contract": GGUF_PATCH_CONTRACT,
        "patched_tensors": len(cos_checks),
        "total_tensors": len(new_meta),
        "mean_f16_cos_retention": round(mean_cos, 6),
        "min_f16_cos_retention": round(min_cos, 6),
        "gguf_bytes": out_path.stat().st_size,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    report["receipt_sha384"] = canonical_sha384(report)
    return report


__all__ = [
    "GGUF_PATCH_CONTRACT",
    "dequant_q4_0_blocks",
    "ggml_tensor_nbytes",
    "gguf_to_hf_qk",
    "hf_to_gguf_qk",
    "measure_q4_0_vs_f16_lora_retention",
    "parse_gguf_header",
    "quantize_q4_0_blocks",
    "write_mixed_precision_f16_gguf",
]
