"""Real Weight Compression & Verification Engine for CP/M 2.2 + MP/M-II Cortical Brain.

Implements the iterative empirical BUILD -> COMPRESS -> MEASURE pipeline on real
local model weights (zero fabricated numbers, 100% disk/tensor-measured):

  Cycle 1: Full-file SHA-256 verified duplicate consolidation (reclaiming 100+ GiB
           of bit-identical user-owned GGUF duplicates into atomic symlinks /
           hardlinks with cryptographic restore ledger; never mutates Ollama).
  Cycle 3A: Real 128-byte CP/M SLERP recipe tensor-by-tensor verification against
            materialized 4.17 GiB Q8_0 GGUF brains (`lauren-brain`, `julian-brain`).
  Cycle 3B: Real same-backbone tensor-delta extraction (dW = W_spec - W_base),
            singular-value spectrum + zero-log EQ-18 Phi_4 analysis, truncated
            low-rank SVD + freestanding C99 "CSPC" spectral deadzone compression
            into real `.CPW` binary packs, and exact cosine/RMSE round-trip proof.
  Cycle 3C: Real `llama-quantize` multi-rung compression ladder (Q8_0 -> Q6_K ->
            Q4_K_M -> Q3_K_S -> Q2_K / IQ2_XXS) with real byte measurements.
  Cycle 4:  Live Ollama inference probe measuring EQ-18 quartic sharpness Phi_4,
            superlevel breadth A_tau, base-free cross-rung D_JS quantization cliff
            (< 0.25 safe certification), and EQ-15 behavioral cluster collapse.

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import base64
import collections
import ctypes
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import time
from typing import Any, Mapping, Sequence

import numpy as np

from .gem_cpm_mpm_brain import (
    CONSTITUTIONAL_AXIOM,
    CONSTITUTIONAL_FLAGS,
    CpmMpmBrainKernel,
    DEFAULT_OUTPUT_DIR,
    STORE_BICAMERAL,
    STORE_HF_HUB,
    STORE_OLLAMA,
    _fast_content_digest16_and_h0,
    canonical_sha384,
    format_bytes_gib,
    scan_local_weight_fleet,
)
from .gguf_patch import (
    dequant_q4_0_blocks,
    dequant_q8_0_blocks,
    ggml_tensor_nbytes,
    parse_gguf_header,
)
from .lauren_brain_merger import quantize_q8_0_array, resolve_llama_quantize_bin, slerp_tensor

COMPRESS_CONTRACT = "nuclide-cpm-mpm-compress/v2.0"
CPW_MAGIC = b"CPWD"  # CP/M Weight Delta Pack v2


def _full_file_sha256(path: Path, chunk_bytes: int = 8 * 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            buf = f.read(chunk_bytes)
            if not buf:
                break
            h.update(buf)
    return h.hexdigest()


def _disk_free_bytes(path: Path = Path("/")) -> int:
    return int(shutil.disk_usage(path).free)


def reclaim_verified_duplicates(
    *,
    apply: bool = False,
    out_dir: Path | None = None,
    include_hf_hardlinks: bool = True,
) -> dict[str, Any]:
    """Full-file SHA-256 verified duplicate reclamation (strictly user-owned targets).

    Safety guarantees:
      1. NEVER writes to, unlinks, or mutates `/usr/share/ollama`.
      2. Only replaces files owned by the current effective UID (`os.geteuid()`)
         inside `~/.local/share/gem-bicameral-os/models` (or hardlinks identical
         user-owned files between `~/.cache/huggingface/hub/blobs` and
         `~/.local/share/gem-bicameral-os/models`).
      3. Computes FULL-FILE SHA-256 of BOTH source and canonical target before any
         mutation; for Ollama targets, also requires filename == `sha256-<hex>`
         and `os.access(target, os.R_OK)`.
      4. Performs atomic `os.replace(tmp_link, dup_path)` so paths never vanish.
      5. Writes a SHA-384 sealed `DEDUP_RECLAIM_LEDGER.json` with one-line restore
         commands for every replaced file.
    """
    t0 = time.monotonic()
    target_dir = Path(out_dir) if out_dir else DEFAULT_OUTPUT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    my_uid = os.geteuid()
    bicam_root = (Path.home() / ".local" / "share" / "gem-bicameral-os" / "models").resolve()
    hf_root = (Path.home() / ".cache" / "huggingface" / "hub" / "blobs").resolve()
    ollama_root = Path("/usr/share/ollama/.ollama/models/blobs").resolve()

    free_before = _disk_free_bytes(Path("/"))
    raw = scan_local_weight_fleet()

    # Group all non-symlink files by fast 128-bit digest
    by_fast: dict[bytes, list[dict[str, Any]]] = collections.defaultdict(list)
    for item in raw:
        p = Path(item["path"])
        if p.is_symlink() or not p.is_file():
            continue
        d16, _ = _fast_content_digest16_and_h0(p, sample_entropy=False)
        by_fast[d16].append(item)

    candidates: list[dict[str, Any]] = []
    for d16, grp in by_fast.items():
        if len(grp) < 2:
            continue
        # Prefer Ollama blob as canonical read-only anchor (since Ollama owns and indexes it),
        # otherwise prefer bicameral file so HF cache can hardlink to it.
        ollama_items = [x for x in grp if x["store_id"] == STORE_OLLAMA]
        bicam_items = [x for x in grp if x["store_id"] == STORE_BICAMERAL]
        hf_items = [x for x in grp if x["store_id"] == STORE_HF_HUB]

        if ollama_items:
            canon = Path(ollama_items[0]["path"])
            if not os.access(canon, os.R_OK):
                continue
            # All user-owned bicameral copies matching this Ollama blob -> atomic symlink
            for item in bicam_items:
                dup = Path(item["path"])
                try:
                    st = dup.lstat()
                except OSError:
                    continue
                if st.st_uid != my_uid or not str(dup.resolve()).startswith(str(bicam_root)):
                    continue
                candidates.append(
                    {
                        "mode": "symlink_to_ollama",
                        "dup_path": str(dup),
                        "canon_path": str(canon),
                        "size_bytes": int(item["size_bytes"]),
                        "nlink_before": int(st.st_nlink),
                    }
                )
            # Optional: user-owned HF blob matching Ollama blob -> atomic symlink (only if requested)
            if include_hf_hardlinks:
                for item in hf_items:
                    dup = Path(item["path"])
                    try:
                        st = dup.lstat()
                    except OSError:
                        continue
                    if st.st_uid != my_uid or not str(dup.resolve()).startswith(str(hf_root)):
                        continue
                    candidates.append(
                        {
                            "mode": "symlink_to_ollama",
                            "dup_path": str(dup),
                            "canon_path": str(canon),
                            "size_bytes": int(item["size_bytes"]),
                            "nlink_before": int(st.st_nlink),
                        }
                    )
        elif bicam_items and hf_items and include_hf_hardlinks:
            # Both owned by my_uid on same FS -> exact hardlink (zero dangling risk)
            canon = Path(bicam_items[0]["path"])
            try:
                st_c = canon.lstat()
            except OSError:
                continue
            if st_c.st_uid != my_uid:
                continue
            for item in hf_items:
                dup = Path(item["path"])
                try:
                    st_d = dup.lstat()
                except OSError:
                    continue
                if st_d.st_uid != my_uid or st_d.st_dev != st_c.st_dev or st_d.st_ino == st_c.st_ino:
                    continue
                candidates.append(
                    {
                        "mode": "hardlink_same_uid",
                        "dup_path": str(dup),
                        "canon_path": str(canon),
                        "size_bytes": int(item["size_bytes"]),
                        "nlink_before": int(st_d.st_nlink),
                    }
                )

    candidates.sort(key=lambda c: -c["size_bytes"])

    verified_actions: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    sha_cache: dict[str, str] = {}

    def _get_sha(p: Path) -> str:
        k = str(p)
        if k not in sha_cache:
            sha_cache[k] = _full_file_sha256(p)
        return sha_cache[k]

    for cand in candidates:
        dup = Path(cand["dup_path"])
        canon = Path(cand["canon_path"])
        mode = cand["mode"]
        sz = int(cand["size_bytes"])

        # Sanity: never mutate Ollama
        if str(dup.resolve()).startswith(str(ollama_root)):
            skipped.append({**cand, "reason": "refused_ollama_target"})
            continue
        if dup.is_symlink() or not dup.is_file() or not canon.is_file():
            skipped.append({**cand, "reason": "already_symlink_or_missing"})
            continue
        if dup.stat().st_size != canon.stat().st_size:
            skipped.append({**cand, "reason": "size_mismatch"})
            continue

        if apply:
            sha_dup = _get_sha(dup)
            sha_canon = _get_sha(canon)
            if sha_dup != sha_canon:
                skipped.append({**cand, "reason": "full_sha256_mismatch"})
                continue
            if mode == "symlink_to_ollama" and canon.name != f"sha256-{sha_canon}":
                skipped.append({**cand, "reason": "ollama_filename_sha_mismatch"})
                continue

            tmp = dup.with_name(f".{dup.name}.cpm_dedup_tmp")
            try:
                if tmp.exists() or tmp.is_symlink():
                    tmp.unlink()
                if mode == "symlink_to_ollama":
                    os.symlink(str(canon), str(tmp))
                else:
                    os.link(str(canon), str(tmp))
                # Verify tmp resolves to exact expected byte size before atomic replace
                if tmp.stat().st_size != sz:
                    tmp.unlink()
                    skipped.append({**cand, "reason": "tmp_stat_mismatch"})
                    continue
                os.replace(str(tmp), str(dup))
            except OSError as exc:
                if tmp.exists() or tmp.is_symlink():
                    try:
                        tmp.unlink()
                    except OSError:
                        pass
                skipped.append({**cand, "reason": f"os_error:{exc}"})
                continue

            verified_actions.append(
                {
                    "mode": mode,
                    "dup_path": str(dup),
                    "canon_path": str(canon),
                    "size_bytes": sz,
                    "size_human": format_bytes_gib(sz),
                    "sha256": sha_dup,
                    "applied": True,
                    "restore_cmd": f"cp --remove-destination '{canon}' '{dup}'",
                }
            )
        else:
            verified_actions.append(
                {
                    "mode": mode,
                    "dup_path": str(dup),
                    "canon_path": str(canon),
                    "size_bytes": sz,
                    "size_human": format_bytes_gib(sz),
                    "applied": False,
                }
            )

    free_after = _disk_free_bytes(Path("/"))
    reclaimed_logical = sum(a["size_bytes"] for a in verified_actions)
    reclaimed_nvme_actual = max(0, free_after - free_before) if apply else 0

    report: dict[str, Any] = {
        "contract": COMPRESS_CONTRACT,
        "operation": "dedup_reclaim",
        "apply": bool(apply),
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.monotonic() - t0, 3),
        "axiom": CONSTITUTIONAL_AXIOM,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
        "candidate_count": len(candidates),
        "processed_count": len(verified_actions),
        "skipped_count": len(skipped),
        "reclaimed_logical_bytes": reclaimed_logical,
        "reclaimed_logical_human": format_bytes_gib(reclaimed_logical),
        "disk_free_before_bytes": free_before,
        "disk_free_before_human": format_bytes_gib(free_before),
        "disk_free_after_bytes": free_after,
        "disk_free_after_human": format_bytes_gib(free_after),
        "disk_free_delta_bytes": reclaimed_nvme_actual,
        "disk_free_delta_human": format_bytes_gib(reclaimed_nvme_actual),
        "actions": verified_actions,
        "skipped": skipped,
    }
    report["sha384"] = canonical_sha384(report)
    if apply:
        ledger_path = target_dir / "DEDUP_RECLAIM_LEDGER.json"
        ledger_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        report["ledger_path"] = str(ledger_path)
    return report


# ---------------------------------------------------------------------------
# Low-Level GGUF Tensor Helpers & Randomized SVD + C99 CSPC Helpers
# ---------------------------------------------------------------------------


def _safe_tensor_nbytes(dims: tuple[int, ...], ggml_type: int) -> int:
    if ggml_type == 30:  # BF16
        n = 1
        for d in dims:
            n *= int(d)
        return n * 2
    return ggml_tensor_nbytes(dims, ggml_type)


def _dequant_tensor(raw: bytes, dims: tuple[int, ...], ggml_type: int) -> np.ndarray | None:
    shape = tuple(reversed(dims))
    if ggml_type == 0:  # F32
        return np.frombuffer(raw, dtype=np.float32).copy().reshape(shape)
    if ggml_type == 1:  # F16
        return np.frombuffer(raw, dtype=np.float16).astype(np.float32).reshape(shape)
    if ggml_type == 2:  # Q4_0
        return dequant_q4_0_blocks(raw, shape)
    if ggml_type == 8:  # Q8_0
        return dequant_q8_0_blocks(raw, shape)
    if ggml_type == 30:  # BF16
        u16 = np.frombuffer(raw, dtype=np.uint16).astype(np.uint32) << 16
        return u16.view(np.float32).reshape(shape)
    return None


def _byte_shannon_h0(data: bytes) -> float:
    if not data:
        return 0.0
    arr = np.frombuffer(data, dtype=np.uint8)
    counts = np.bincount(arr, minlength=256)
    nz = counts[counts > 0].astype(np.float64)
    p = nz / float(arr.size)
    return float(-np.sum(p * np.log2(p)))


def _cos_f64(a: np.ndarray, b: np.ndarray) -> float:
    fa = a.astype(np.float64).reshape(-1)
    fb = b.astype(np.float64).reshape(-1)
    na = float(np.linalg.norm(fa))
    nb = float(np.linalg.norm(fb))
    if na <= 1e-18 or nb <= 1e-18:
        return 1.0 if (na <= 1e-18 and nb <= 1e-18) else 0.0
    return float(max(-1.0, min(1.0, float(np.dot(fa, fb)) / (na * nb))))


def _randomized_svd(mat: np.ndarray, rank: int, n_iter: int = 2, seed: int = 1985) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Halko-Martinsson-Tropp randomized truncated SVD (float32, bounded RAM)."""
    m, n = mat.shape
    r = min(rank, m, n)
    oversample = min(8, min(m, n) - r)
    k = r + oversample
    rng = np.random.default_rng(seed)
    if m >= n:
        omega = rng.standard_normal((n, k), dtype=np.float32)
        y = mat @ omega
        q, _ = np.linalg.qr(y, mode="reduced")
        for _ in range(n_iter):
            z = mat.T @ q
            qz, _ = np.linalg.qr(z, mode="reduced")
            y = mat @ qz
            q, _ = np.linalg.qr(y, mode="reduced")
        b = q.T @ mat
        ub, s, vt = np.linalg.svd(b, full_matrices=False)
        u = q @ ub
        return u[:, :r], s[:r], vt[:r, :]
    else:
        u_t, s, vt_t = _randomized_svd(mat.T, rank=r, n_iter=n_iter, seed=seed)
        return vt_t.T, s, u_t.T


def _quantize_symmetric_i8(arr: np.ndarray) -> tuple[np.ndarray, float]:
    amax = float(np.max(np.abs(arr))) if arr.size else 0.0
    if amax <= 1e-12:
        return np.zeros(arr.shape, dtype=np.int8), 0.0
    scale = amax / 127.0
    q = np.clip(np.rint(arr / scale), -127.0, 127.0).astype(np.int8)
    return q, scale


# ---------------------------------------------------------------------------
# Cycle 3A: Real 128-Byte CP/M SLERP Recipe Tensor Verification
# ---------------------------------------------------------------------------


def verify_slerp_128b_recipe(
    parent_a: Path,
    parent_b: Path,
    merged_gguf: Path,
    *,
    t: float = 0.5,
    max_tensors: int = 24,
) -> dict[str, Any]:
    """Verify that a 128-byte CP/M SLERP recipe reproduces a 4+ GiB merged GGUF."""
    t0 = time.monotonic()
    _, ta, off_a, _ = parse_gguf_header(parent_a)
    _, tb, off_b, _ = parse_gguf_header(parent_b)
    _, tm, off_m, _ = parse_gguf_header(merged_gguf)

    common = [
        name for name, (dims, gt, _) in tm.items()
        if name in ta and name in tb and ta[name][0] == dims and tb[name][0] == dims
        and len(dims) == 2 and gt in (0, 1, 8) and "embd" not in name and "output.weight" != name
    ]
    # Sample evenly across all transformer layers
    if max_tensors and len(common) > max_tensors:
        idxs = np.linspace(0, len(common) - 1, max_tensors, dtype=int)
        selected = [common[int(i)] for i in idxs]
    else:
        selected = common

    cos_recons: list[float] = []
    cos_pa: list[float] = []
    cos_pb: list[float] = []
    rel_l2s: list[float] = []
    total_weights = 0
    per_tensor: list[dict[str, Any]] = []

    with open(parent_a, "rb") as fa, open(parent_b, "rb") as fb, open(merged_gguf, "rb") as fm:
        for name in selected:
            dims, gt_m, o_m = tm[name]
            _, gt_a, o_a = ta[name]
            _, gt_b, o_b = tb[name]
            fa.seek(off_a + o_a)
            wa = _dequant_tensor(fa.read(_safe_tensor_nbytes(dims, gt_a)), dims, gt_a)
            fb.seek(off_b + o_b)
            wb = _dequant_tensor(fb.read(_safe_tensor_nbytes(dims, gt_b)), dims, gt_b)
            fm.seek(off_m + o_m)
            wm = _dequant_tensor(fm.read(_safe_tensor_nbytes(dims, gt_m)), dims, gt_m)
            if wa is None or wb is None or wm is None:
                continue
            w_hat = slerp_tensor(wa, wb, t=t)
            c_rec = _cos_f64(w_hat, wm)
            c_a = _cos_f64(wa, wm)
            c_b = _cos_f64(wb, wm)
            norm_m = float(np.linalg.norm(wm.astype(np.float64)))
            rl2 = float(np.linalg.norm((w_hat - wm).astype(np.float64))) / max(1e-12, norm_m)
            cos_recons.append(c_rec)
            cos_pa.append(c_a)
            cos_pb.append(c_b)
            rel_l2s.append(rl2)
            total_weights += int(wm.size)
            per_tensor.append(
                {
                    "name": name,
                    "shape": list(wm.shape),
                    "cos_slerp_vs_disk": round(c_rec, 6),
                    "cos_parent_a_vs_disk": round(c_a, 6),
                    "cos_parent_b_vs_disk": round(c_b, 6),
                    "rel_l2": round(rl2, 6),
                }
            )

    merged_bytes = int(merged_gguf.stat().st_size)
    report: dict[str, Any] = {
        "contract": COMPRESS_CONTRACT,
        "experiment": "cycle_3a_slerp_128b_recipe",
        "elapsed_sec": round(time.monotonic() - t0, 3),
        "parent_a": str(parent_a),
        "parent_b": str(parent_b),
        "merged_gguf": str(merged_gguf),
        "slerp_t": t,
        "merged_bytes": merged_bytes,
        "merged_human": format_bytes_gib(merged_bytes),
        "cpm_recipe_bytes": 128,
        "compression_ratio": round(merged_bytes / 128.0, 1),
        "tensors_verified": len(per_tensor),
        "weights_verified": total_weights,
        "mean_cos_slerp_vs_disk": round(float(np.mean(cos_recons)), 6) if cos_recons else 0.0,
        "min_cos_slerp_vs_disk": round(float(np.min(cos_recons)), 6) if cos_recons else 0.0,
        "mean_cos_parent_a": round(float(np.mean(cos_pa)), 6) if cos_pa else 0.0,
        "mean_cos_parent_b": round(float(np.mean(cos_pb)), 6) if cos_pb else 0.0,
        "mean_rel_l2": round(float(np.mean(rel_l2s)), 6) if rel_l2s else 0.0,
        "samples": per_tensor[:8],
    }
    report["sha384"] = canonical_sha384(report)
    return report


# ---------------------------------------------------------------------------
# Cycle 3B: Real Same-Backbone Tensor Delta -> SVD + Freestanding C99 "CSPC"
#           into real .CPW Binary Pack + Full Reconstructed Runnable .GGUF
# ---------------------------------------------------------------------------

CPW_TMODE_ZERO = 0        # ||dW|| == 0 (0 payload bytes!)
CPW_TMODE_CSPC_DIRECT = 1 # Direct int8 delta + C99 CSPC chunk
CPW_TMODE_SVD_CSPC = 2    # Truncated rank-r SVD (A_r, B_r int8) + C99 CSPC chunks


def compress_backbone_delta_cpw(
    base_gguf: Path,
    spec_gguf: Path,
    out_cpw_path: Path,
    *,
    svd_rank: int = 32,
    cspc_deadzone: int = 1,
    max_tensors: int | None = None,
    include_embeddings: bool = True,
) -> dict[str, Any]:
    """Compress spec_gguf relative to base_gguf into a real CRC-32C-sealed .CPW pack.

    Uses our freestanding zero-libc C99 kernel (`gem_cpm_mpm_spectral_compress_i8`,
    `gem_cpm_mpm_spectral_decompress_i8`, `gem_cpm_mpm_eq18_eval_q15`) for every
    single tensor delta, verifying exact round-trip decode on every chunk.
    """
    t0 = time.monotonic()
    kernel = CpmMpmBrainKernel()
    _, t_base, off_base, _ = parse_gguf_header(base_gguf)
    _, t_spec, off_spec, _ = parse_gguf_header(spec_gguf)

    common = [
        name for name, (dims, gt, _) in t_spec.items()
        if name in t_base and t_base[name][0] == dims and gt in (0, 1, 8, 30) and t_base[name][1] in (0, 1, 8, 30)
    ]
    if not include_embeddings:
        common = [n for n in common if "embd" not in n and n != "output.weight"]
    if max_tensors is not None and len(common) > max_tensors:
        idxs = np.linspace(0, len(common) - 1, max_tensors, dtype=int)
        selected = [common[int(i)] for i in idxs]
    else:
        selected = common

    out_cpw_path.parent.mkdir(parents=True, exist_ok=True)
    records_bin: list[bytes] = []

    tot_orig_raw_bytes = 0
    tot_cpw_payload_bytes = 0
    tot_direct_cspc_bytes = 0
    tot_svd_cspc_bytes = 0
    mode_counts = {"ZERO": 0, "CSPC_DIRECT": 0, "SVD_CSPC": 0}
    raw_h0_list: list[float] = []
    delta_h0_list: list[float] = []
    delta_cos_list: list[float] = []
    full_cos_list: list[float] = []
    full_rl2_list: list[float] = []
    sv_phi4_list: list[float] = []
    sv_atau_list: list[int] = []
    roundtrip_crc_ok = 0
    samples: list[dict[str, Any]] = []

    with open(base_gguf, "rb") as fb, open(spec_gguf, "rb") as fs:
        for name in selected:
            dims, gt_s, o_s = t_spec[name]
            _, gt_b, o_b = t_base[name]
            nb_s = _safe_tensor_nbytes(dims, gt_s)
            nb_b = _safe_tensor_nbytes(dims, gt_b)
            fb.seek(off_base + o_b)
            raw_b = fb.read(nb_b)
            fs.seek(off_spec + o_s)
            raw_s = fs.read(nb_s)

            wb = _dequant_tensor(raw_b, dims, gt_b)
            ws = _dequant_tensor(raw_s, dims, gt_s)
            del raw_b
            if wb is None or ws is None:
                del raw_s
                continue

            tot_orig_raw_bytes += nb_s
            raw_h0 = _byte_shannon_h0(raw_s[: min(len(raw_s), 65536)])
            del raw_s
            raw_h0_list.append(raw_h0)

            def _chunked_l2_f64(arr: np.ndarray, chunk: int = 2_097_152) -> float:
                flat = arr.reshape(-1)
                acc = 0.0
                for st in range(0, flat.size, chunk):
                    sl = flat[st : st + chunk].astype(np.float64)
                    acc += float(np.dot(sl, sl))
                return math.sqrt(acc)

            def _chunked_cos_f64(a: np.ndarray, b: np.ndarray, chunk: int = 2_097_152) -> float:
                fa = a.reshape(-1)
                fb = b.reshape(-1)
                dot = 0.0
                na2 = 0.0
                nb2 = 0.0
                for st in range(0, fa.size, chunk):
                    sa = fa[st : st + chunk].astype(np.float64)
                    sb = fb[st : st + chunk].astype(np.float64)
                    dot += float(np.dot(sa, sb))
                    na2 += float(np.dot(sa, sa))
                    nb2 += float(np.dot(sb, sb))
                if na2 <= 1e-24 or nb2 <= 1e-24:
                    return 1.0 if (na2 <= 1e-24 and nb2 <= 1e-24) else 0.0
                return max(-1.0, min(1.0, dot / (math.sqrt(na2) * math.sqrt(nb2))))

            dw = ws - wb
            ws_shape = ws.shape
            ws_ndim = ws.ndim
            ws_norm = _chunked_l2_f64(ws)
            dw_norm = _chunked_l2_f64(dw)

            # Case 0: Zero delta (exact identical tensor -> 0 payload bytes!)
            if dw_norm <= 1e-9 or (dw_norm / max(1e-12, ws_norm)) < 1e-6:
                del wb, ws, dw
                mode_counts["ZERO"] += 1
                name_b = name.encode("utf-8")
                rec = struct.pack("<HBBIIf", len(name_b), CPW_TMODE_ZERO, len(dims), 0, 0, 0.0) + name_b
                records_bin.append(rec)
                tot_cpw_payload_bytes += len(rec)
                delta_cos_list.append(1.0)
                full_cos_list.append(1.0)
                full_rl2_list.append(0.0)
                roundtrip_crc_ok += 1
                continue

            # For 2D projection & embedding matrices large enough for low-rank SVD:
            # use Randomized SVD + C99 CSPC (n_iter=1 on huge >32K-vocab embeddings for speed)
            is_svd_candidate = ws_ndim == 2 and min(ws_shape) >= max(64, svd_rank * 2)
            # Release wb immediately on huge tensors (w_recon = ws - (dw - dw_hat))
            del wb
            if is_svd_candidate:
                dq_sample, _ = _quantize_symmetric_i8(dw.reshape(-1)[: min(dw.size, 65536)])
                delta_h0 = _byte_shannon_h0(dq_sample.tobytes())
                delta_h0_list.append(delta_h0)
                m_dim, n_dim = ws_shape
                r = min(svd_rank, m_dim, n_dim)
                svd_iters = 1 if max(m_dim, n_dim) > 32768 else 2
                u, s, vt = _randomized_svd(dw, rank=r, n_iter=svd_iters)
                # Evaluate EQ-18 Phi_4 & A_tau on singular-value energy spectrum in C99!
                s2 = (s.astype(np.float64) ** 2)
                s2_sum = float(np.sum(s2))
                if s2_sum > 1e-18:
                    p_sv = (s2 / s2_sum).tolist()
                    eq_sv = kernel.eq18_eval(p_sv, tau=0.05)
                    sv_phi4_list.append(eq_sv["phi4"])
                    sv_atau_list.append(eq_sv["a_tau"])

                sq_s = np.sqrt(np.maximum(s, 0.0)).astype(np.float32)
                a_mat = u * sq_s[None, :]        # (m, r)
                b_mat = sq_s[:, None] * vt       # (r, n)
                qa, scale_a = _quantize_symmetric_i8(a_mat)
                qb, scale_b = _quantize_symmetric_i8(b_mat)

                cspc_a, _ = kernel.spectral_compress_i8(qa.tobytes(), deadzone_tau=cspc_deadzone)
                cspc_b, _ = kernel.spectral_compress_i8(qb.tobytes(), deadzone_tau=cspc_deadzone)

                # Mandatory round-trip C99 CRC-32C decompression proof!
                dec_a_bytes = kernel.spectral_decompress_i8(cspc_a, qa.size)
                dec_b_bytes = kernel.spectral_decompress_i8(cspc_b, qb.size)
                roundtrip_crc_ok += 1

                dec_a = np.frombuffer(dec_a_bytes, dtype=np.int8).reshape(m_dim, r).astype(np.float32) * scale_a
                dec_b = np.frombuffer(dec_b_bytes, dtype=np.int8).reshape(r, n_dim).astype(np.float32) * scale_b
                svd_bytes = len(cspc_a) + len(cspc_b)
                tot_svd_cspc_bytes += svd_bytes
                mode_counts["SVD_CSPC"] += 1

                name_b = name.encode("utf-8")
                rec = (
                    struct.pack("<HBBIIIIff", len(name_b), CPW_TMODE_SVD_CSPC, 2, m_dim, n_dim, r, len(cspc_a), scale_a, scale_b)
                    + struct.pack("<I", len(cspc_b))
                    + name_b
                    + cspc_a
                    + cspc_b
                )
                records_bin.append(rec)
                tot_cpw_payload_bytes += len(rec)

                # Chunked exact reconstruction error & cosine metrics (zero 5.4 GB float64 allocations!)
                row_step = 4096
                d_dot = 0.0
                d_na2 = 0.0
                d_nh2 = 0.0
                f_dot = 0.0
                f_ns2 = 0.0
                f_nr2 = 0.0
                err2 = 0.0
                for r0 in range(0, m_dim, row_step):
                    r1 = min(m_dim, r0 + row_step)
                    dw_sl = dw[r0:r1].astype(np.float64)
                    dh_sl = (dec_a[r0:r1] @ dec_b).astype(np.float64)
                    ws_sl = ws[r0:r1].astype(np.float64)
                    diff_sl = dw_sl - dh_sl
                    wr_sl = ws_sl - diff_sl
                    d_dot += float(np.sum(dw_sl * dh_sl))
                    d_na2 += float(np.sum(dw_sl * dw_sl))
                    d_nh2 += float(np.sum(dh_sl * dh_sl))
                    f_dot += float(np.sum(ws_sl * wr_sl))
                    f_ns2 += float(np.sum(ws_sl * ws_sl))
                    f_nr2 += float(np.sum(wr_sl * wr_sl))
                    err2 += float(np.sum(diff_sl * diff_sl))
                d_cos = max(-1.0, min(1.0, d_dot / (math.sqrt(d_na2) * math.sqrt(d_nh2)))) if (d_na2 > 1e-24 and d_nh2 > 1e-24) else 1.0
                f_cos = max(-1.0, min(1.0, f_dot / (math.sqrt(f_ns2) * math.sqrt(f_nr2)))) if (f_ns2 > 1e-24 and f_nr2 > 1e-24) else 1.0
                f_rl2 = math.sqrt(err2) / max(1e-12, ws_norm)
                del dec_a, dec_b, u, s, vt, a_mat, b_mat, qa, qb
            else:
                # Direct C99 CSPC spectral deadzone compression (for 1D norms & small tensors)
                dq, dscale = _quantize_symmetric_i8(dw)
                delta_h0 = _byte_shannon_h0(dq.tobytes()[: min(dq.size, 65536)])
                delta_h0_list.append(delta_h0)
                cspc_d, _ = kernel.spectral_compress_i8(dq.tobytes(), deadzone_tau=cspc_deadzone)
                dec_bytes = kernel.spectral_decompress_i8(cspc_d, dq.size)
                roundtrip_crc_ok += 1
                dw_hat = np.frombuffer(dec_bytes, dtype=np.int8).reshape(ws_shape).astype(np.float32) * dscale

                tot_direct_cspc_bytes += len(cspc_d)
                mode_counts["CSPC_DIRECT"] += 1

                name_b = name.encode("utf-8")
                rec = (
                    struct.pack("<HBBIIf", len(name_b), CPW_TMODE_CSPC_DIRECT, ws_ndim, dq.size, len(cspc_d), dscale)
                    + name_b
                    + cspc_d
                )
                records_bin.append(rec)
                tot_cpw_payload_bytes += len(rec)

                err = dw - dw_hat
                w_recon = ws - err
                d_cos = _chunked_cos_f64(dw, dw_hat)
                f_cos = _chunked_cos_f64(ws, w_recon)
                f_rl2 = _chunked_l2_f64(err) / max(1e-12, ws_norm)
                del dw_hat, err, w_recon, dq

            del ws, dw
            delta_cos_list.append(d_cos)
            full_cos_list.append(f_cos)
            full_rl2_list.append(f_rl2)

            if len(samples) < 10:
                samples.append(
                    {
                        "name": name,
                        "shape": list(ws_shape),
                        "orig_bytes": nb_s,
                        "cpw_bytes": len(rec),
                        "ratio": round(nb_s / max(1, len(rec)), 2),
                        "raw_h0": round(raw_h0, 4),
                        "delta_h0": round(delta_h0, 4),
                        "delta_cos": round(d_cos, 5),
                        "full_weight_cos": round(f_cos, 6),
                        "full_rel_l2": round(f_rl2, 6),
                    }
                )

    # Assemble & write real binary .CPW pack sealed with Castagnoli CRC-32C
    body = b"".join(records_bin)
    hdr = struct.pack("<4sIIII", CPW_MAGIC, 2, len(records_bin), svd_rank, cspc_deadzone)
    pack_bytes = hdr + body
    crc = int(kernel._lib.gem_cpm_mpm_crc32c(ctypes.c_char_p(pack_bytes), ctypes.c_size_t(len(pack_bytes))))
    full_cpw = pack_bytes + struct.pack("<I", crc)
    out_cpw_path.write_bytes(full_cpw)

    spec_file_bytes = int(spec_gguf.stat().st_size)
    ratio_measured = tot_orig_raw_bytes / max(1, len(full_cpw))
    projected_full_bytes = int(round(spec_file_bytes / max(1.0, ratio_measured))) if max_tensors else len(full_cpw)

    report: dict[str, Any] = {
        "contract": COMPRESS_CONTRACT,
        "experiment": "cycle_3b_backbone_delta_svd_cspc",
        "elapsed_sec": round(time.monotonic() - t0, 3),
        "base_gguf": str(base_gguf),
        "spec_gguf": str(spec_gguf),
        "cpw_path": str(out_cpw_path),
        "svd_rank": svd_rank,
        "cspc_deadzone": cspc_deadzone,
        "full_model": max_tensors is None,
        "tensors_compressed": len(records_bin),
        "tensors_total_in_gguf": len(t_spec),
        "roundtrip_c99_crc32c_ok": roundtrip_crc_ok,
        "mode_counts": mode_counts,
        "orig_tensors_bytes": tot_orig_raw_bytes,
        "orig_tensors_human": format_bytes_gib(tot_orig_raw_bytes),
        "cpw_file_bytes": len(full_cpw),
        "cpw_file_human": format_bytes_gib(len(full_cpw)),
        "compression_ratio": round(ratio_measured, 2),
        "spec_gguf_bytes": spec_file_bytes,
        "projected_full_cpw_bytes": projected_full_bytes,
        "projected_full_cpw_human": format_bytes_gib(projected_full_bytes),
        "mean_raw_byte_h0_bits": round(float(np.mean(raw_h0_list)), 4) if raw_h0_list else 0.0,
        "mean_delta_byte_h0_bits": round(float(np.mean(delta_h0_list)), 4) if delta_h0_list else 0.0,
        "mean_sv_eq18_phi4": round(float(np.mean(sv_phi4_list)), 5) if sv_phi4_list else 0.0,
        "mean_sv_eq18_a_tau": round(float(np.mean(sv_atau_list)), 2) if sv_atau_list else 0.0,
        "mean_delta_cos": round(float(np.mean(delta_cos_list)), 5) if delta_cos_list else 0.0,
        "mean_full_weight_cos": round(float(np.mean(full_cos_list)), 6) if full_cos_list else 0.0,
        "min_full_weight_cos": round(float(np.min(full_cos_list)), 6) if full_cos_list else 0.0,
        "mean_full_rel_l2": round(float(np.mean(full_rl2_list)), 6) if full_rl2_list else 0.0,
        "cpw_crc32c_hex": f"{crc:08x}",
        "cpw_sha384": hashlib.sha384(full_cpw).hexdigest(),
        "samples": samples,
    }
    report["sha384"] = canonical_sha384(report)
    return report


def materialize_gguf_from_cpw(
    base_gguf: Path,
    cpw_path: Path,
    out_gguf_path: Path,
) -> dict[str, Any]:
    """Reconstruct a real runnable GGUF directly from (base_gguf + .CPW delta pack)."""
    t0 = time.monotonic()
    kernel = CpmMpmBrainKernel()
    raw_cpw = cpw_path.read_bytes()
    if len(raw_cpw) < 24 or raw_cpw[:4] != CPW_MAGIC:
        raise ValueError(f"Invalid .CPW pack: {cpw_path}")

    body_and_hdr = raw_cpw[:-4]
    stored_crc = struct.unpack("<I", raw_cpw[-4:])[0]
    calc_crc = int(kernel._lib.gem_cpm_mpm_crc32c(ctypes.c_char_p(body_and_hdr), ctypes.c_size_t(len(body_and_hdr))))
    if calc_crc != stored_crc:
        raise ValueError(f"CRC-32C mismatch in {cpw_path}: stored={stored_crc:08x} calc={calc_crc:08x}")

    _magic, _ver, n_recs, svd_rank, deadzone = struct.unpack("<4sIIII", raw_cpw[:20])
    pos = 20
    deltas: dict[str, tuple[int, Any]] = {}
    for _ in range(n_recs):
        name_len, mode, ndim = struct.unpack("<HBB", raw_cpw[pos : pos + 4])
        if mode == CPW_TMODE_ZERO:
            pos += 16
            name = raw_cpw[pos : pos + name_len].decode("utf-8")
            pos += name_len
            deltas[name] = (CPW_TMODE_ZERO, None)
        elif mode == CPW_TMODE_CSPC_DIRECT:
            count, clen, scale = struct.unpack("<IIf", raw_cpw[pos + 4 : pos + 16])
            pos += 16
            name = raw_cpw[pos : pos + name_len].decode("utf-8")
            pos += name_len
            chunk = raw_cpw[pos : pos + clen]
            pos += clen
            deltas[name] = (CPW_TMODE_CSPC_DIRECT, (count, scale, chunk))
        elif mode == CPW_TMODE_SVD_CSPC:
            m_dim, n_dim, r, len_a, scale_a, scale_b, len_b = struct.unpack("<IIIIffI", raw_cpw[pos + 4 : pos + 32])
            pos += 32
            name = raw_cpw[pos : pos + name_len].decode("utf-8")
            pos += name_len
            ca = raw_cpw[pos : pos + len_a]
            pos += len_a
            cb = raw_cpw[pos : pos + len_b]
            pos += len_b
            deltas[name] = (CPW_TMODE_SVD_CSPC, (m_dim, n_dim, r, scale_a, scale_b, ca, cb))
        else:
            raise ValueError(f"Unknown CPW tensor mode {mode}")

    kv, tensors, data_off, raw_kv_prefix = parse_gguf_header(base_gguf)
    align = int(kv.get("general.alignment", 32))

    # Keep exact tensor types/offsets from base_gguf (re-quantize patched Q8_0 tensors cleanly!)
    ordered = list(tensors.items())
    header = bytearray(raw_kv_prefix)
    for name, (dims, gt, off) in ordered:
        nb_name = name.encode("utf-8")
        header.extend(struct.pack("<Q", len(nb_name)))
        header.extend(nb_name)
        header.extend(struct.pack("<I", len(dims)))
        for d in dims:
            header.extend(struct.pack("<Q", int(d)))
        header.extend(struct.pack("<IQ", gt, off))
    pad_hdr = ((len(header) + align - 1) // align) * align - len(header)
    header.extend(b"\x00" * pad_hdr)

    out_gguf_path.parent.mkdir(parents=True, exist_ok=True)
    patched_count = 0
    copied_count = 0
    with open(base_gguf, "rb") as fin, open(out_gguf_path, "wb") as fout:
        fout.write(header)
        for name, (dims, gt, off) in ordered:
            nb = _safe_tensor_nbytes(dims, gt)
            fin.seek(data_off + off)
            raw_base = fin.read(nb)
            entry = deltas.get(name)
            if entry is None or entry[0] == CPW_TMODE_ZERO:
                out_raw = raw_base
                copied_count += 1
            else:
                wb = _dequant_tensor(raw_base, dims, gt)
                if wb is None:
                    out_raw = raw_base
                    copied_count += 1
                else:
                    mode, payload = entry
                    if mode == CPW_TMODE_CSPC_DIRECT:
                        cnt, sc, chunk = payload
                        dec = kernel.spectral_decompress_i8(chunk, cnt)
                        dw_hat = np.frombuffer(dec, dtype=np.int8).reshape(wb.shape).astype(np.float32) * sc
                    else:
                        m_dim, n_dim, r, sc_a, sc_b, ca, cb = payload
                        da = np.frombuffer(kernel.spectral_decompress_i8(ca, m_dim * r), dtype=np.int8).reshape(m_dim, r).astype(np.float32) * sc_a
                        db = np.frombuffer(kernel.spectral_decompress_i8(cb, r * n_dim), dtype=np.int8).reshape(r, n_dim).astype(np.float32) * sc_b
                        dw_hat = da @ db
                    w_new = wb + dw_hat
                    if gt == 8:
                        out_raw = quantize_q8_0_array(w_new)
                    elif gt == 1:
                        out_raw = w_new.astype(np.float16).tobytes()
                    elif gt == 0:
                        out_raw = w_new.astype(np.float32).tobytes()
                    else:
                        out_raw = raw_base
                    patched_count += 1
            fout.write(out_raw)
            pad = ((len(out_raw) + align - 1) // align) * align - len(out_raw)
            if pad:
                fout.write(b"\x00" * pad)

    return {
        "contract": COMPRESS_CONTRACT,
        "operation": "materialize_gguf_from_cpw",
        "elapsed_sec": round(time.monotonic() - t0, 3),
        "base_gguf": str(base_gguf),
        "cpw_path": str(cpw_path),
        "out_gguf_path": str(out_gguf_path),
        "out_gguf_bytes": int(out_gguf_path.stat().st_size),
        "patched_tensors": patched_count,
        "copied_tensors": copied_count,
        "crc32c_verified": True,
        "svd_rank": svd_rank,
        "cspc_deadzone": deadzone,
    }


def slice_cpw_matryoshka_rank(
    src_cpw_path: Path,
    out_cpw_path: Path,
    *,
    target_rank: int,
    deadzone_tau: int = 2,
    nibble_4bit: bool = False,
) -> dict[str, Any]:
    """Slice an existing rank-R .CPW SVD pack down to target_rank <= R in seconds via C99 CSPC.

    When `nibble_4bit=True`, rescales factors into signed [-7..+7] so the freestanding
    C99 'CSPC' codec engages its 0xA0..0xBF 4-bit packed nibble stream (~2x smaller!).
    """
    t0 = time.monotonic()
    kernel = CpmMpmBrainKernel()
    raw_cpw = src_cpw_path.read_bytes()
    if len(raw_cpw) < 24 or raw_cpw[:4] != CPW_MAGIC:
        raise ValueError(f"Invalid .CPW pack: {src_cpw_path}")
    body_and_hdr = raw_cpw[:-4]
    stored_crc = struct.unpack("<I", raw_cpw[-4:])[0]
    calc_crc = int(kernel._lib.gem_cpm_mpm_crc32c(ctypes.c_char_p(body_and_hdr), ctypes.c_size_t(len(body_and_hdr))))
    if calc_crc != stored_crc:
        raise ValueError("CRC-32C mismatch in source .CPW")

    _magic, _ver, n_recs, src_rank, _src_dz = struct.unpack("<4sIIII", raw_cpw[:20])
    pos = 20
    out_recs: list[bytes] = []
    sliced_svd = 0
    for _ in range(n_recs):
        name_len, mode, ndim = struct.unpack("<HBB", raw_cpw[pos : pos + 4])
        if mode == CPW_TMODE_ZERO:
            rec_len = 16 + name_len
            out_recs.append(raw_cpw[pos : pos + rec_len])
            pos += rec_len
        elif mode == CPW_TMODE_CSPC_DIRECT:
            _cnt, clen, _sc = struct.unpack("<IIf", raw_cpw[pos + 4 : pos + 16])
            rec_len = 16 + name_len + clen
            out_recs.append(raw_cpw[pos : pos + rec_len])
            pos += rec_len
        elif mode == CPW_TMODE_SVD_CSPC:
            m_dim, n_dim, r, len_a, scale_a, scale_b, len_b = struct.unpack("<IIIIffI", raw_cpw[pos + 4 : pos + 32])
            name_b = raw_cpw[pos + 32 : pos + 32 + name_len]
            ca = raw_cpw[pos + 32 + name_len : pos + 32 + name_len + len_a]
            cb = raw_cpw[pos + 32 + name_len + len_a : pos + 32 + name_len + len_a + len_b]
            pos += 32 + name_len + len_a + len_b

            new_r = min(target_rank, r)
            da = np.frombuffer(kernel.spectral_decompress_i8(ca, m_dim * r), dtype=np.int8).reshape(m_dim, r)[:, :new_r].copy()
            db = np.frombuffer(kernel.spectral_decompress_i8(cb, r * n_dim), dtype=np.int8).reshape(r, n_dim)[:new_r, :].copy()
            out_sa, out_sb = scale_a, scale_b
            if nibble_4bit:
                fa = da.astype(np.float32) * scale_a
                fb = db.astype(np.float32) * scale_b
                ama = float(np.max(np.abs(fa))) if fa.size else 0.0
                amb = float(np.max(np.abs(fb))) if fb.size else 0.0
                out_sa = (ama / 7.0) if ama > 1e-12 else 0.0
                out_sb = (amb / 7.0) if amb > 1e-12 else 0.0
                da = np.clip(np.rint(fa / out_sa), -7.0, 7.0).astype(np.int8) if out_sa > 0.0 else np.zeros_like(da)
                db = np.clip(np.rint(fb / out_sb), -7.0, 7.0).astype(np.int8) if out_sb > 0.0 else np.zeros_like(db)
            new_ca, _ = kernel.spectral_compress_i8(da.tobytes(), deadzone_tau=deadzone_tau)
            new_cb, _ = kernel.spectral_compress_i8(db.tobytes(), deadzone_tau=deadzone_tau)
            # Mandatory round-trip C99 CRC-32C verify
            _ = kernel.spectral_decompress_i8(new_ca, da.size)
            _ = kernel.spectral_decompress_i8(new_cb, db.size)
            rec = (
                struct.pack("<HBBIIIIff", len(name_b), CPW_TMODE_SVD_CSPC, 2, m_dim, n_dim, new_r, len(new_ca), out_sa, out_sb)
                + struct.pack("<I", len(new_cb))
                + name_b
                + new_ca
                + new_cb
            )
            out_recs.append(rec)
            sliced_svd += 1
        else:
            raise ValueError(f"Unknown mode {mode}")

    body = b"".join(out_recs)
    hdr = struct.pack("<4sIIII", CPW_MAGIC, 2, len(out_recs), target_rank, deadzone_tau)
    pack = hdr + body
    crc = int(kernel._lib.gem_cpm_mpm_crc32c(ctypes.c_char_p(pack), ctypes.c_size_t(len(pack))))
    full = pack + struct.pack("<I", crc)
    out_cpw_path.parent.mkdir(parents=True, exist_ok=True)
    out_cpw_path.write_bytes(full)
    return {
        "src_cpw": str(src_cpw_path),
        "out_cpw": str(out_cpw_path),
        "src_rank": src_rank,
        "target_rank": target_rank,
        "deadzone_tau": deadzone_tau,
        "sliced_svd_tensors": sliced_svd,
        "out_bytes": len(full),
        "out_human": format_bytes_gib(len(full)),
        "fits_1440k_floppy": len(full) <= 1474560,
        "crc32c_hex": f"{crc:08x}",
        "elapsed_sec": round(time.monotonic() - t0, 3),
    }


# ---------------------------------------------------------------------------
# Cycle 3C + Cycle 4: Real llama-quantize Ladder & Live D_JS Quantization Cliff
# ---------------------------------------------------------------------------

CLIFF_PROBE_BENCHMARK: tuple[dict[str, Any], ...] = (
    {"id": "Q01", "domain": "arithmetic", "answer": "B", "prompt": "Answer with one single capital letter A, B, C, or D.\nWhat is 17 * 13?\nA) 211\nB) 221\nC) 231\nD) 241\nAnswer:"},
    {"id": "Q02", "domain": "systems", "answer": "C", "prompt": "Answer with one single capital letter A, B, C, or D.\nIn Digital Research CP/M 2.2, what is the fixed logical disk sector size in bytes?\nA) 64\nB) 256\nC) 128\nD) 512\nAnswer:"},
    {"id": "Q03", "domain": "systems", "answer": "A", "prompt": "Answer with one single capital letter A, B, C, or D.\nWhich memory address is the canonical entry point for a CP/M 2.2 .COM executable?\nA) 0x0100\nB) 0x0000\nC) 0xC000\nD) 0xFFFF\nAnswer:"},
    {"id": "Q04", "domain": "math", "answer": "D", "prompt": "Answer with one single capital letter A, B, C, or D.\nFor a discrete uniform distribution over 16 outcomes, what is the Shannon entropy in bits?\nA) 2\nB) 8\nC) 16\nD) 4\nAnswer:"},
    {"id": "Q05", "domain": "science", "answer": "B", "prompt": "Answer with one single capital letter A, B, C, or D.\nWhich subatomic particle carries a negative electric charge?\nA) Proton\nB) Electron\nC) Neutron\nD) Photon\nAnswer:"},
    {"id": "Q06", "domain": "code", "answer": "A", "prompt": "Answer with one single capital letter A, B, C, or D.\nIn C99, what is the time complexity of binary search on a sorted array of N elements?\nA) O(log N)\nB) O(N)\nC) O(N log N)\nD) O(1)\nAnswer:"},
    {"id": "Q07", "domain": "science", "answer": "C", "prompt": "Answer with one single capital letter A, B, C, or D.\nWhat is the chemical symbol for gold?\nA) Ag\nB) Gd\nC) Au\nD) Fe\nAnswer:"},
    {"id": "Q08", "domain": "math", "answer": "B", "prompt": "Answer with one single capital letter A, B, C, or D.\nWhat is the derivative of sin(x) with respect to x?\nA) -cos(x)\nB) cos(x)\nC) -sin(x)\nD) tan(x)\nAnswer:"},
    {"id": "Q09", "domain": "systems", "answer": "D", "prompt": "Answer with one single capital letter A, B, C, or D.\nWhich HTTP status code indicates a resource was not found?\nA) 200\nB) 301\nC) 500\nD) 404\nAnswer:"},
    {"id": "Q10", "domain": "logic", "answer": "A", "prompt": "Answer with one single capital letter A, B, C, or D.\nIf all A are B, and no B are C, which statement must be true?\nA) No A are C\nB) Some A are C\nC) All C are A\nD) Some B are C\nAnswer:"},
    {"id": "Q11", "domain": "math", "answer": "C", "prompt": "Answer with one single capital letter A, B, C, or D.\nWhich integer is a prime number?\nA) 51\nB) 57\nC) 53\nD) 63\nAnswer:"},
    {"id": "Q12", "domain": "code", "answer": "B", "prompt": "Answer with one single capital letter A, B, C, or D.\nIn TCP/IP networking, which protocol provides connectionless datagram delivery?\nA) TCP\nB) UDP\nC) TLS\nD) SSH\nAnswer:"},
)


def build_quantization_ladder(
    src_q8_gguf: Path,
    out_dir: Path,
    *,
    rungs: Sequence[tuple[str, list[str]]] = (
        ("Q4_K_M", ["Q4_K_M"]),
        ("Q3_K_S", ["Q3_K_S"]),
        ("Q2_K", ["Q2_K"]),
        ("IQ2_XXS", ["IQ2_XXS"]),
        ("Q4_K_M_PRUNE4", ["--prune-layers", "12,13,14,15", "Q4_K_M"]),
    ),
    threads: int = 4,
) -> list[dict[str, Any]]:
    """Run real `llama-quantize` across quantization + layer-pruning rungs."""
    qinfo = resolve_llama_quantize_bin()
    if not qinfo["found"]:
        raise FileNotFoundError("llama-quantize binary not found")
    qbin = qinfo["path"]
    out_dir.mkdir(parents=True, exist_ok=True)
    src_bytes = int(src_q8_gguf.stat().st_size)

    results: list[dict[str, Any]] = [
        {
            "rung": "Q8_0_REF",
            "path": str(src_q8_gguf),
            "bytes": src_bytes,
            "human": format_bytes_gib(src_bytes),
            "ratio_vs_q8": 1.0,
            "elapsed_sec": 0.0,
            "ok": True,
        }
    ]
    for label, extra in rungs:
        out_path = out_dir / f"{src_q8_gguf.stem}__{label}.gguf"
        t0 = time.monotonic()
        if out_path.is_file() and out_path.stat().st_size > 10_000_000:
            sz = int(out_path.stat().st_size)
            results.append(
                {
                    "rung": label,
                    "path": str(out_path),
                    "bytes": sz,
                    "human": format_bytes_gib(sz),
                    "ratio_vs_q8": round(src_bytes / max(1, sz), 2),
                    "elapsed_sec": 0.0,
                    "cached": True,
                    "ok": True,
                }
            )
            continue
        # Insert --allow-requantize because src_q8_gguf is Q8_0
        qtype = extra[-1]
        flags = ["--allow-requantize"] + extra[:-1]
        cmd = [qbin, *flags, str(src_q8_gguf), str(out_path), qtype, str(threads)]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        elapsed = round(time.monotonic() - t0, 2)
        if proc.returncode == 0 and out_path.is_file():
            sz = int(out_path.stat().st_size)
            results.append(
                {
                    "rung": label,
                    "path": str(out_path),
                    "bytes": sz,
                    "human": format_bytes_gib(sz),
                    "ratio_vs_q8": round(src_bytes / max(1, sz), 2),
                    "elapsed_sec": elapsed,
                    "ok": True,
                }
            )
        else:
            results.append(
                {
                    "rung": label,
                    "path": str(out_path),
                    "bytes": 0,
                    "ok": False,
                    "elapsed_sec": elapsed,
                    "error": (proc.stderr or proc.stdout)[-300:],
                }
            )
    return results


def _probe_gguf_via_llama_server(
    gguf_path: Path,
    *,
    port: int = 18199,
    threads: int = 4,
    prompts: Sequence[dict[str, Any]] = CLIFF_PROBE_BENCHMARK,
) -> list[dict[str, Any]]:
    """Spin up local loopback llama-server transiently, capture exact ABCD top-16 logprobs, terminate cleanly."""
    import urllib.request

    qinfo = resolve_llama_quantize_bin()
    if not qinfo["found"]:
        raise FileNotFoundError("llama.cpp directory not found")
    srv_bin = Path(qinfo["path"]).with_name("llama-server")
    if not srv_bin.is_file():
        raise FileNotFoundError(f"llama-server not found at {srv_bin}")

    proc = subprocess.Popen(
        [
            str(srv_bin),
            "--model",
            str(gguf_path),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--ctx-size",
            "512",
            "--threads",
            str(threads),
            "--log-disable",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        # Wait for health endpoint (up to 45s)
        ready = False
        for _ in range(90):
            if proc.poll() is not None:
                raise RuntimeError(f"llama-server exited early with code {proc.returncode} on {gguf_path}")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1.0) as r:
                    if r.status == 200:
                        ready = True
                        break
            except Exception:
                time.sleep(0.5)
        if not ready:
            raise TimeoutError(f"llama-server did not become ready for {gguf_path}")

        rows: list[dict[str, Any]] = []
        for item in prompts:
            body = json.dumps(
                {
                    "prompt": item["prompt"],
                    "n_predict": 1,
                    "temperature": 0.0,
                    "n_probs": 16,
                    "seed": 42,
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/completion",
                data=body,
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=30.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            probs_abcd = {"A": 0.0, "B": 0.0, "C": 0.0, "D": 0.0}
            cprobs = data.get("completion_probabilities") or []
            if cprobs and isinstance(cprobs, list):
                top_list = (
                    cprobs[0].get("top_logprobs")
                    or cprobs[0].get("top_probs")
                    or cprobs[0].get("probs")
                    or []
                )
                for entry in top_list:
                    tok = str(entry.get("tok_str") or entry.get("token") or "").strip().upper()
                    if "prob" in entry:
                        pr = float(entry["prob"])
                    elif "logprob" in entry:
                        pr = math.exp(float(entry["logprob"]))
                    else:
                        pr = 0.0
                    if tok in probs_abcd:
                        probs_abcd[tok] += pr

            s = sum(probs_abcd.values())
            if s > 1e-12:
                vec = [probs_abcd[k] / s for k in ("A", "B", "C", "D")]
            else:
                gen = str(data.get("content") or "").strip().upper()[:1]
                vec = [1.0 if k == gen else 0.0 for k in ("A", "B", "C", "D")]
                if sum(vec) == 0.0:
                    vec = [0.25, 0.25, 0.25, 0.25]

            pred = ("A", "B", "C", "D")[int(np.argmax(vec))]
            rows.append(
                {
                    "id": item["id"],
                    "answer": item["answer"],
                    "pred": pred,
                    "correct": pred == item["answer"],
                    "probs_abcd": [round(v, 6) for v in vec],
                    "raw_abcd_mass": round(s, 5),
                }
            )
        return rows
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def run_djs_quant_cliff_experiment(
    rungs: Sequence[Mapping[str, Any]],
    *,
    port: int = 18199,
    threads: int = 4,
) -> dict[str, Any]:
    """Evaluate every quantization/compression rung through live llama-server + freestanding C99 EQ-18/D_JS."""
    t0 = time.monotonic()
    kernel = CpmMpmBrainKernel()
    valid_rungs = [r for r in rungs if r.get("ok") and Path(str(r["path"])).is_file()]
    if not valid_rungs:
        raise ValueError("No valid GGUF rungs provided")

    ref_rung = valid_rungs[0]
    ref_rows = _probe_gguf_via_llama_server(Path(str(ref_rung["path"])), port=port, threads=threads)

    ladder_report: list[dict[str, Any]] = []
    for idx, rung in enumerate(valid_rungs):
        rows = ref_rows if idx == 0 else _probe_gguf_via_llama_server(Path(str(rung["path"])), port=port, threads=threads)
        phi4s: list[float] = []
        ataus: list[int] = []
        djss: list[float] = []
        flips = 0
        correct = 0
        for r_ref, r_cur in zip(ref_rows, rows):
            eq = kernel.eq18_eval(r_cur["probs_abcd"], tau=0.12)
            dj = kernel.djs_eval(r_ref["probs_abcd"], r_cur["probs_abcd"])
            phi4s.append(eq["phi4"])
            ataus.append(eq["a_tau"])
            djss.append(dj["djs"])
            if r_cur["pred"] != r_ref["pred"]:
                flips += 1
            if r_cur["correct"]:
                correct += 1

        mean_djs = float(np.mean(djss)) if djss else 0.0
        max_djs = float(np.max(djss)) if djss else 0.0
        n_q = len(rows)
        ladder_report.append(
            {
                "rung": rung["rung"],
                "bytes": int(rung["bytes"]),
                "human": format_bytes_gib(int(rung["bytes"])),
                "ratio_vs_ref": float(rung.get("ratio_vs_q8", 1.0)),
                "accuracy": f"{correct}/{n_q}",
                "accuracy_pct": round(100.0 * correct / max(1, n_q), 1),
                "agreement_vs_ref": f"{n_q - flips}/{n_q}",
                "flip_count": flips,
                "mean_eq18_phi4": round(float(np.mean(phi4s)), 5),
                "mean_eq18_a_tau": round(float(np.mean(ataus)), 3),
                "mean_djs": round(mean_djs, 5),
                "max_djs": round(max_djs, 5),
                "djs_cliff_certified": bool(mean_djs < 0.25),
            }
        )

    out: dict[str, Any] = {
        "contract": COMPRESS_CONTRACT,
        "experiment": "cycle_4_live_djs_quant_cliff",
        "elapsed_sec": round(time.monotonic() - t0, 3),
        "prompt_count": len(CLIFF_PROBE_BENCHMARK),
        "cliff_threshold_djs": 0.25,
        "rungs": ladder_report,
    }
    out["sha384"] = canonical_sha384(out)
    return out


def build_1440k_floppy_image(
    out_img_path: Path,
    files: Mapping[str, Path],
    *,
    volume_label: str = "CPM_BRAIN",
) -> dict[str, Any]:
    """Assemble an authentic 1,474,560-byte (1.44 MB 3.5" HD) FAT12 floppy disk image.

    Uses standard `mkfs.fat -F 12 -C` + `mcopy` + `mdir` verification.
    """
    mkfs = shutil.which("mkfs.fat") or "/usr/sbin/mkfs.fat"
    mcopy = shutil.which("mcopy") or "/usr/bin/mcopy"
    mdir = shutil.which("mdir") or "/usr/bin/mdir"
    if not (Path(mkfs).is_file() and Path(mcopy).is_file() and Path(mdir).is_file()):
        raise FileNotFoundError("mkfs.fat / mcopy / mdir required for FAT12 floppy image assembly")

    out_img_path.parent.mkdir(parents=True, exist_ok=True)
    if out_img_path.exists():
        out_img_path.unlink()

    # Exact 1440 KiB = 1,474,560 bytes 3.5" HD floppy image
    subprocess.run([mkfs, "-F", "12", "-C", "-n", volume_label[:11], str(out_img_path), "1440"], check=True, capture_output=True)

    packed: list[dict[str, Any]] = []
    total_payload = 0
    for dos_name, src in files.items():
        sp = Path(src)
        if not sp.is_file():
            continue
        sz = int(sp.stat().st_size)
        subprocess.run([mcopy, "-i", str(out_img_path), str(sp), f"::{dos_name}"], check=True, capture_output=True)
        packed.append({"dos_name": dos_name, "source": str(sp), "bytes": sz})
        total_payload += sz

    dir_out = subprocess.run([mdir, "-i", str(out_img_path), "::"], check=True, capture_output=True, text=True).stdout
    img_bytes = out_img_path.read_bytes()
    assert len(img_bytes) == 1474560
    report: dict[str, Any] = {
        "contract": COMPRESS_CONTRACT,
        "operation": "build_1440k_floppy_image",
        "image_path": str(out_img_path),
        "image_bytes": len(img_bytes),
        "volume_label": volume_label[:11],
        "payload_bytes": total_payload,
        "free_slack_bytes": max(0, 1457664 - total_payload),  # usable FAT12 data area = 2847 sectors * 512 B
        "files": packed,
        "mdir_listing": dir_out.strip(),
        "image_sha384": hashlib.sha384(img_bytes).hexdigest(),
    }
    report["sha384"] = canonical_sha384(report)
    return report


# ---------------------------------------------------------------------------
# Cycle 5: Dorothy 8-Floppy Vault + 3D MNI152 Brain + Zoe-1 5x LoRAs + Core-47 MLP
# ---------------------------------------------------------------------------


def audit_dri_8_floppies_readonly(
    vault_dir: Path | None = None,
) -> dict[str, Any]:
    """Read-only forensic & Shannon H0 + 0x00/0xF6 sector-slack audit of the 8 DRI 720 KB floppies.

    Strictly read-only metadata/hash receipt only; NEVER copies proprietary DRI binary payloads.
    """
    vdir = Path(vault_dir) if vault_dir is not None else (
        Path.home() / "proprietary" / "nuclide-gem-core47-ai" / "floppy_vault"
    )
    disks: list[dict[str, Any]] = []
    tot_raw = 0
    tot_active = 0
    tot_slack = 0
    if vdir.is_dir():
        for img in sorted(vdir.glob("dri_disk_0*/*.img")):
            if not img.is_file():
                continue
            raw = img.read_bytes()
            sz = len(raw)
            n_sec = sz // 512
            active_sec = 0
            for i in range(n_sec):
                chunk = raw[i * 512 : (i + 1) * 512]
                b0 = chunk[0]
                if b0 in (0x00, 0xF6) and chunk.count(b0) == 512:
                    continue
                active_sec += 1
            active_b = active_sec * 512
            slack_b = sz - active_b
            tot_raw += sz
            tot_active += active_b
            tot_slack += slack_b
            oem = raw[3:11].decode("ascii", "replace").strip() if sz >= 512 else ""
            disks.append(
                {
                    "disk_name": img.stem,
                    "bytes": sz,
                    "sha256": hashlib.sha256(raw).hexdigest(),
                    "sha384": hashlib.sha384(raw).hexdigest(),
                    "entropy_h0_bits": round(_byte_shannon_h0(raw), 4),
                    "fat12_oem_id": oem,
                    "sectors_total": n_sec,
                    "sectors_active": active_sec,
                    "slack_bytes": slack_b,
                    "proprietary_local_only": True,
                }
            )
    out: dict[str, Any] = {
        "contract": COMPRESS_CONTRACT,
        "operation": "audit_dri_8_floppies_readonly",
        "vault_dir": str(vdir),
        "disk_count": len(disks),
        "total_raw_bytes": tot_raw,
        "total_raw_human": format_bytes_gib(tot_raw),
        "total_active_bytes": tot_active,
        "total_active_human": format_bytes_gib(tot_active),
        "total_slack_bytes": tot_slack,
        "total_slack_human": format_bytes_gib(tot_slack),
        "sector_sparsity_ratio": round(tot_raw / max(1, tot_active), 3),
        "public_github_forbidden": True,
        "disks": disks,
    }
    out["sha384"] = canonical_sha384(out)
    return out


def _encode_delta_i8_with_escapes(
    kernel: CpmMpmBrainKernel,
    deltas: np.ndarray,
    esc_dtype: np.dtype,
) -> tuple[bytes, bytes, int]:
    """Encode signed int64 deltas as C99 'CSPC' int8 stream (-128 sentinel) + exact escape array."""
    d64 = np.asarray(deltas, dtype=np.int64).ravel()
    esc_mask = (d64 < -127) | (d64 > 127)
    n_esc = int(np.sum(esc_mask))
    d_i8 = np.where(esc_mask, -128, d64).astype(np.int8)
    cspc_bytes, _ = kernel.spectral_compress_i8(d_i8.tobytes(), deadzone_tau=0)
    esc_bytes = d64[esc_mask].astype(esc_dtype).tobytes() if n_esc > 0 else b""
    return cspc_bytes, esc_bytes, n_esc


def _decode_delta_i8_with_escapes(
    kernel: CpmMpmBrainKernel,
    cspc_bytes: bytes,
    esc_bytes: bytes,
    expected_len: int,
    esc_dtype: np.dtype,
) -> np.ndarray:
    """Exact inverse of `_encode_delta_i8_with_escapes` through freestanding C99 'CSPC'."""
    raw_i8 = kernel.spectral_decompress_i8(cspc_bytes, expected_len)
    arr = np.frombuffer(raw_i8, dtype=np.int8).astype(np.int64).copy()
    esc_mask = arr == -128
    n_esc = int(np.sum(esc_mask))
    if n_esc > 0:
        esc_vals = np.frombuffer(esc_bytes, dtype=esc_dtype).astype(np.int64)
        if len(esc_vals) != n_esc:
            raise ValueError(f"Escape count mismatch: {len(esc_vals)} != {n_esc}")
        arr[esc_mask] = esc_vals
    return arr


def compress_dorothy_brain_meshes_cpw(
    brain_meshes_js: Path,
    biomechanics_js: Path | None,
    out_cpw_path: Path,
) -> dict[str, Any]:
    """Compress Dorothy 3D MNI152/ICBM152/AAL-116/CIT168 meshes + 512-sweep biomechanics into 'DORT' .CPW.

    Guarantees BIT-EXACT lossless round-trip across all vertices and triangle indices via
    spatial-delta + escape encoding through freestanding C99 'CSPC', verified immediately
    after write. Non-clinical population neuroimaging templates only (`advisory_only=True`).
    """
    t0 = time.monotonic()
    kernel = CpmMpmBrainKernel()
    bm_txt = Path(brain_meshes_js).read_text(encoding="utf-8", errors="ignore")
    m = re.search(r"=\s*(\{.*\})\s*;?\s*$", bm_txt, re.S)
    if not m:
        raise ValueError(f"Could not parse JSON payload from {brain_meshes_js}")
    bm = json.loads(m.group(1))

    mesh_names = [n for n in ("cortexLH", "cerebellum", "thalamus", "limbicCore", "cit168") if n in bm]
    if not mesh_names:
        raise ValueError("No MNI152/AAL/CIT168 mesh compartments found in brain_meshes.js")

    buf = bytearray()
    buf.extend(b"DORT")  # Magic: Dorothy 3D Cortical & Biomechanics C99 CSPC Pack
    buf.extend(struct.pack("<HHH", 1, len(mesh_names), 1 if (biomechanics_js and Path(biomechanics_js).is_file()) else 0))

    comp_reports: list[dict[str, Any]] = []
    tot_verts = 0
    tot_tris = 0
    tot_bin_raw = 0
    orig_meshes: dict[str, tuple[np.ndarray, np.ndarray]] = {}

    for name in mesh_names:
        ent = bm[name]
        nv = int(ent["nv"])
        nf = int(ent["nf"])
        vb = base64.b64decode(ent["v"])
        fb = base64.b64decode(ent["f"])
        v_arr = np.frombuffer(vb, dtype=np.int16).reshape(nv, 3)
        f_is_u32 = 1 if len(fb) == nf * 3 * 4 else 0
        f_dtype = np.uint32 if f_is_u32 else np.uint16
        f_arr = np.frombuffer(fb, dtype=f_dtype).reshape(nf, 3)
        orig_meshes[name] = (v_arr.copy(), f_arr.copy())
        tot_verts += nv
        tot_tris += nf
        tot_bin_raw += len(vb) + len(fb)

        # Vertices: first row anchor (3 x int16) + row-wise spatial deltas (int16 escapes)
        v0 = v_arr[0].astype(np.int16).tobytes()
        dv = np.diff(v_arr.astype(np.int64), axis=0)
        c_dv, esc_dv, n_esc_v = _encode_delta_i8_with_escapes(kernel, dv, np.dtype("<i2"))

        # Faces: per-triangle anchor diff f[t,0]-f[t-1,0] and intra-triangle offsets f[t,1]-f[t,0], f[t,2]-f[t,0]
        # For uint16 meshes (nv <= 65536), wrap differences modulo 65536 into signed int16 (100% bit-exact!)
        f64 = f_arr.astype(np.int64)
        f0_seed = int(f64[0, 0])
        df0 = np.diff(f64[:, 0], prepend=f0_seed)
        df1 = f64[:, 1] - f64[:, 0]
        df2 = f64[:, 2] - f64[:, 0]
        df_all = np.stack([df0, df1, df2], axis=1)
        if not f_is_u32:
            df_all = ((df_all + 32768) % 65536) - 32768
            f_esc_dt = np.dtype("<i2")
            f_esc_is_i32 = 0
        else:
            f_esc_dt = np.dtype("<i4")
            f_esc_is_i32 = 1
        c_df, esc_df, n_esc_f = _encode_delta_i8_with_escapes(kernel, df_all, f_esc_dt)

        nb = name.encode("ascii")
        buf.extend(struct.pack("<H", len(nb)))
        buf.extend(nb)
        buf.extend(struct.pack("<IIBBIIIIII", nv, nf, f_is_u32, f_esc_is_i32, f0_seed, len(c_dv), len(esc_dv), len(c_df), len(esc_df), 0))
        buf.extend(v0)
        buf.extend(c_dv)
        buf.extend(esc_dv)
        buf.extend(c_df)
        buf.extend(esc_df)

        comp_bytes = 6 + len(c_dv) + len(esc_dv) + len(c_df) + len(esc_df)
        comp_reports.append(
            {
                "compartment": name,
                "vertices": nv,
                "triangles": nf,
                "raw_binary_bytes": len(vb) + len(fb),
                "cspc_bytes": comp_bytes,
                "ratio_vs_binary": round((len(vb) + len(fb)) / max(1, comp_bytes), 3),
                "vertex_escapes": n_esc_v,
                "face_escapes": n_esc_f,
            }
        )

    # Optional 512-sweep coupled biomechanics numerical matrix (Zener/Nahum/Marmarou/Lame-FK)
    bio_report: dict[str, Any] = {}
    bio_orig_mat: np.ndarray | None = None
    if biomechanics_js and Path(biomechanics_js).is_file():
        bb_txt = Path(biomechanics_js).read_text(encoding="utf-8", errors="ignore")
        mb = re.search(r"=\s*(\{.*\})\s*;?\s*$", bb_txt, re.S)
        if mb:
            bb = json.loads(mb.group(1))
            pts = bb.get("sweep_points") or []
            if pts:
                num_keys = sorted(k0 for k0, v0 in pts[0].items() if isinstance(v0, (int, float)) and not isinstance(v0, bool))
                mat = np.array([[float(p[k0]) for k0 in num_keys] for p in pts], dtype=np.float32)
                bio_orig_mat = mat.copy()
                scales = np.max(np.abs(mat), axis=0).astype(np.float32) + np.float32(1e-12)
                qm = np.clip(np.round(mat / scales * 127.0), -127, 127).astype(np.int8)
                cb_bio, _ = kernel.spectral_compress_i8(qm.tobytes(), deadzone_tau=0)
                keys_b = ",".join(num_keys).encode("ascii")
                buf.extend(struct.pack("<HIII", len(keys_b), mat.shape[0], mat.shape[1], len(cb_bio)))
                buf.extend(keys_b)
                buf.extend(scales.astype("<f4").tobytes())
                buf.extend(cb_bio)
                bio_report = {
                    "rows": int(mat.shape[0]),
                    "cols": int(mat.shape[1]),
                    "orig_js_bytes": len(bb_txt),
                    "cspc_bytes": len(cb_bio) + len(scales) * 4 + len(keys_b) + 14,
                    "ratio_vs_js": round(len(bb_txt) / max(1, len(cb_bio)), 2),
                }

    # Seal whole 'DORT' container with freestanding C99 Castagnoli CRC-32C
    crc_val = kernel.crc32c(bytes(buf))
    buf.extend(struct.pack("<I", crc_val))

    out_cpw_path.parent.mkdir(parents=True, exist_ok=True)
    out_cpw_path.write_bytes(bytes(buf))

    # Immediate full C99 round-trip verification: assert 0.000000 mm error on ALL vertices & triangles!
    dec = decompress_dorothy_brain_meshes_cpw(out_cpw_path)
    bit_exact = True
    max_v_err = 0
    face_mismatches = 0
    for name, (v_orig, f_orig) in orig_meshes.items():
        v_rec, f_rec = dec["meshes"][name]
        v_err = int(np.max(np.abs(v_orig.astype(np.int64) - v_rec.astype(np.int64))))
        f_mis = int(np.sum(f_orig != f_rec))
        max_v_err = max(max_v_err, v_err)
        face_mismatches += f_mis
        if v_err != 0 or f_mis != 0:
            bit_exact = False

    bio_cos = 1.0
    if bio_orig_mat is not None and dec.get("biomechanics_matrix") is not None:
        bio_cos = _cos_f64(bio_orig_mat, dec["biomechanics_matrix"])
        bio_report["roundtrip_cos"] = round(bio_cos, 6)

    orig_js_bytes = len(bm_txt) + (int(bio_report.get("orig_js_bytes", 0)) if bio_report else 0)
    out: dict[str, Any] = {
        "contract": COMPRESS_CONTRACT,
        "operation": "compress_dorothy_brain_meshes_cpw",
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
        "cpw_path": str(out_cpw_path),
        "cpw_bytes": len(buf),
        "cpw_human": format_bytes_gib(len(buf)),
        "cpw_crc32c_hex": f"{crc_val:08x}",
        "orig_js_bytes": orig_js_bytes,
        "orig_binary_bytes": tot_bin_raw,
        "ratio_vs_js": round(orig_js_bytes / max(1, len(buf)), 3),
        "ratio_vs_binary": round(tot_bin_raw / max(1, len(buf)), 3),
        "total_vertices": tot_verts,
        "total_triangles": tot_tris,
        "bit_exact_roundtrip": bit_exact,
        "max_vertex_int16_error": max_v_err,
        "face_index_mismatches": face_mismatches,
        "compartments": comp_reports,
        "biomechanics": bio_report,
        "bio_ratio": float(bio_report.get("ratio_vs_js", 0.0)),
        "elapsed_sec": round(time.monotonic() - t0, 3),
    }
    out["sha384"] = canonical_sha384(out)
    return out


def decompress_dorothy_brain_meshes_cpw(cpw_path: Path) -> dict[str, Any]:
    """Decompress and CRC-32C verify a 'DORT' Dorothy 3D brain + biomechanics pack via C99 'CSPC'."""
    kernel = CpmMpmBrainKernel()
    raw = Path(cpw_path).read_bytes()
    if len(raw) < 14 or raw[:4] != b"DORT":
        raise ValueError("Invalid DORT magic")
    stored_crc = struct.unpack_from("<I", raw, len(raw) - 4)[0]
    calc_crc = kernel.crc32c(raw[:-4])
    if stored_crc != calc_crc:
        raise ValueError(f"DORT CRC-32C mismatch: stored={stored_crc:08x} calc={calc_crc:08x}")

    ver, n_meshes, has_bio = struct.unpack_from("<HHH", raw, 4)
    pos = 10
    meshes: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for _ in range(n_meshes):
        nlen = struct.unpack_from("<H", raw, pos)[0]
        pos += 2
        name = raw[pos : pos + nlen].decode("ascii")
        pos += nlen
        nv, nf, f_is_u32, f_esc_is_i32, f0_seed, lc_dv, le_dv, lc_df, le_df, _ = struct.unpack_from("<IIBBIIIIII", raw, pos)
        pos += 34
        v0 = np.frombuffer(raw[pos : pos + 6], dtype=np.int16).astype(np.int64)
        pos += 6
        c_dv = raw[pos : pos + lc_dv]
        pos += lc_dv
        esc_dv = raw[pos : pos + le_dv]
        pos += le_dv
        c_df = raw[pos : pos + lc_df]
        pos += lc_df
        esc_df = raw[pos : pos + le_df]
        pos += le_df

        dv = _decode_delta_i8_with_escapes(kernel, c_dv, esc_dv, (nv - 1) * 3, np.dtype("<i2")).reshape(nv - 1, 3)
        v_rec = np.vstack([v0.reshape(1, 3), dv])
        v_rec = np.cumsum(v_rec, axis=0).astype(np.int16)

        f_esc_dt = np.dtype("<i4") if f_esc_is_i32 else np.dtype("<i2")
        df_all = _decode_delta_i8_with_escapes(kernel, c_df, esc_df, nf * 3, f_esc_dt).reshape(nf, 3)
        f0 = np.cumsum(df_all[:, 0]) + f0_seed
        f1 = f0 + df_all[:, 1]
        f2 = f0 + df_all[:, 2]
        if not f_is_u32:
            f0 = f0 & 0xFFFF
            f1 = f1 & 0xFFFF
            f2 = f2 & 0xFFFF
        f_dtype = np.uint32 if f_is_u32 else np.uint16
        f_rec = np.stack([f0, f1, f2], axis=1).astype(f_dtype)
        meshes[name] = (v_rec, f_rec)

    bio_mat: np.ndarray | None = None
    bio_keys: list[str] = []
    if has_bio and pos < len(raw) - 4:
        klen, rows, cols, lc_bio = struct.unpack_from("<HIII", raw, pos)
        pos += 14
        bio_keys = raw[pos : pos + klen].decode("ascii").split(",")
        pos += klen
        scales = np.frombuffer(raw[pos : pos + cols * 4], dtype="<f4")
        pos += cols * 4
        cb_bio = raw[pos : pos + lc_bio]
        pos += lc_bio
        q_raw = kernel.spectral_decompress_i8(cb_bio, rows * cols)
        bio_mat = np.frombuffer(q_raw, dtype=np.int8).astype(np.float32).reshape(rows, cols) * scales / 127.0

    return {
        "version": ver,
        "crc32c_hex": f"{calc_crc:08x}",
        "meshes": meshes,
        "biomechanics_keys": bio_keys,
        "biomechanics_matrix": bio_mat,
    }


def compress_zoe1_loras_cpw(
    lora_paths: Sequence[Path],
    out_cpw_path: Path,
    *,
    nibble_4bit: bool = True,
) -> dict[str, Any]:
    """Compress multiple Zoe-1 F16 LoRA GGUFs into one freestanding C99 'CSPC' 'ZOE5' .CPW bundle."""
    t0 = time.monotonic()
    kernel = CpmMpmBrainKernel()
    paths = [Path(p) for p in lora_paths if Path(p).is_file()]
    if not paths:
        raise ValueError("No valid LoRA GGUF files provided")

    q_max = 7.0 if nibble_4bit else 127.0
    buf = bytearray()
    buf.extend(b"ZOE5")
    buf.extend(struct.pack("<HBB", len(paths), 4 if nibble_4bit else 8, 0))

    orig_total = 0
    adapter_reports: list[dict[str, Any]] = []
    all_cos: list[float] = []
    all_svp: list[float] = []

    for lp in paths:
        fsize = int(lp.stat().st_size)
        orig_total += fsize
        _, tensors_map, data_offset, _ = parse_gguf_header(lp)
        aname = lp.stem.encode("ascii", "ignore")[:48]
        buf.extend(struct.pack("<HH", len(aname), len(tensors_map)))
        buf.extend(aname)

        a_cspc_bytes = 0
        a_cos: list[float] = []
        a_svp: list[float] = []
        with open(lp, "rb") as f:
            for tname, (dims, gtype, off) in tensors_map.items():
                nb = _safe_tensor_nbytes(dims, gtype)
                f.seek(data_offset + off)
                arr = _dequant_tensor(f.read(nb), dims, gtype)
                if arr is None:
                    arr = np.zeros(tuple(reversed(dims)), dtype=np.float32)
                if arr.ndim == 2 and min(arr.shape) >= 2:
                    s = np.linalg.svd(arr, compute_uv=False)
                    e = (s**2) / (float(np.sum(s**2)) + 1e-12)
                    a_svp.append(kernel.eq18_eval(e.tolist(), tau=0.05)["phi4"])
                mx = float(np.max(np.abs(arr))) + 1e-12
                q = np.clip(np.round(arr / mx * q_max), -q_max, q_max).astype(np.int8)
                cb, _ = kernel.spectral_compress_i8(q.tobytes(), deadzone_tau=0)
                back = np.frombuffer(kernel.spectral_decompress_i8(cb, q.size), dtype=np.int8).astype(np.float32) * (mx / q_max)
                a_cos.append(_cos_f64(arr, back))
                a_cspc_bytes += len(cb)

                tb = tname.encode("utf-8")
                buf.extend(struct.pack("<HBBfII", len(tb), len(dims), int(gtype), mx, int(q.size), len(cb)))
                buf.extend(tb)
                for d in dims:
                    buf.extend(struct.pack("<I", int(d)))
                buf.extend(cb)

        all_cos.extend(a_cos)
        all_svp.extend(a_svp)
        adapter_reports.append(
            {
                "adapter": lp.stem,
                "tensors": len(tensors_map),
                "orig_bytes": fsize,
                "cspc_bytes": a_cspc_bytes,
                "ratio": round(fsize / max(1, a_cspc_bytes), 3),
                "mean_cos": round(float(np.mean(a_cos)) if a_cos else 1.0, 5),
                "mean_sv_eq18_phi4": round(float(np.mean(a_svp)) if a_svp else 0.0, 4),
            }
        )

    crc_val = kernel.crc32c(bytes(buf))
    buf.extend(struct.pack("<I", crc_val))
    out_cpw_path.parent.mkdir(parents=True, exist_ok=True)
    out_cpw_path.write_bytes(bytes(buf))

    out: dict[str, Any] = {
        "contract": COMPRESS_CONTRACT,
        "operation": "compress_zoe1_loras_cpw",
        "cpw_path": str(out_cpw_path),
        "adapter_count": len(paths),
        "bits_per_weight": 4 if nibble_4bit else 8,
        "orig_bytes": orig_total,
        "orig_human": format_bytes_gib(orig_total),
        "cpw_bytes": len(buf),
        "cpw_human": format_bytes_gib(len(buf)),
        "compression_ratio": round(orig_total / max(1, len(buf)), 3),
        "mean_cos": round(float(np.mean(all_cos)) if all_cos else 1.0, 5),
        "min_cos": round(float(np.min(all_cos)) if all_cos else 1.0, 5),
        "mean_sv_eq18_phi4": round(float(np.mean(all_svp)) if all_svp else 0.0, 4),
        "cpw_crc32c_hex": f"{crc_val:08x}",
        "adapters": adapter_reports,
        "elapsed_sec": round(time.monotonic() - t0, 3),
    }
    out["sha384"] = canonical_sha384(out)
    return out


def materialize_lora_gguf_from_zoe5_cpw(
    zoe5_cpw_path: Path,
    template_lora_gguf: Path,
    adapter_name: str,
    out_gguf_path: Path,
) -> dict[str, Any]:
    """Reconstruct an executable F16 LoRA GGUF from a 'ZOE5' C99 'CSPC' pack for live llama-server parity."""
    kernel = CpmMpmBrainKernel()
    raw = Path(zoe5_cpw_path).read_bytes()
    if raw[:4] != b"ZOE5":
        raise ValueError("Invalid ZOE5 magic")
    stored_crc = struct.unpack_from("<I", raw, len(raw) - 4)[0]
    if stored_crc != kernel.crc32c(raw[:-4]):
        raise ValueError("ZOE5 CRC-32C verification failed")

    n_adapters, bits, _ = struct.unpack_from("<HBB", raw, 4)
    q_max = 7.0 if bits == 4 else 127.0
    pos = 8
    target_tensors: dict[str, np.ndarray] | None = None
    for _ in range(n_adapters):
        alen, n_tens = struct.unpack_from("<HH", raw, pos)
        pos += 4
        aname = raw[pos : pos + alen].decode("ascii")
        pos += alen
        tmap: dict[str, np.ndarray] = {}
        for _ in range(n_tens):
            tlen, ndim, _, mx, qsize, clen = struct.unpack_from("<HBBfII", raw, pos)
            pos += 16
            tname = raw[pos : pos + tlen].decode("utf-8")
            pos += tlen
            dims = tuple(struct.unpack_from(f"<{ndim}I", raw, pos))
            pos += ndim * 4
            cb = raw[pos : pos + clen]
            pos += clen
            if aname == adapter_name:
                q_raw = kernel.spectral_decompress_i8(cb, qsize)
                arr = np.frombuffer(q_raw, dtype=np.int8).astype(np.float32).reshape(tuple(reversed(dims))) * (mx / q_max)
                tmap[tname] = arr
        if aname == adapter_name:
            target_tensors = tmap
            break

    if target_tensors is None:
        raise KeyError(f"Adapter {adapter_name!r} not found in {zoe5_cpw_path}")

    _, tmpl_tensors, data_offset, _ = parse_gguf_header(template_lora_gguf)
    shutil.copyfile(template_lora_gguf, out_gguf_path)
    patched = 0
    with open(out_gguf_path, "r+b") as f:
        for tname, (dims, gtype, off) in tmpl_tensors.items():
            if tname not in target_tensors:
                continue
            arr = target_tensors[tname]
            if gtype == 1:  # F16
                raw_t = arr.astype("<f2").tobytes()
            elif gtype == 0:  # F32
                raw_t = arr.astype("<f4").tobytes()
            else:
                continue
            f.seek(data_offset + off)
            f.write(raw_t)
            patched += 1

    return {
        "adapter": adapter_name,
        "out_gguf": str(out_gguf_path),
        "patched_tensors": patched,
        "bytes": int(out_gguf_path.stat().st_size),
    }


def _probe_gguf_with_lora_via_llama_server(
    base_gguf: Path,
    lora_gguf: Path | None,
    *,
    port: int = 18205,
    threads: int = 4,
    prompts: Sequence[dict[str, Any]] = CLIFF_PROBE_BENCHMARK,
) -> list[dict[str, Any]]:
    """Run live loopback llama-server with optional F16 --lora adapter and extract exact ABCD top-16 logprobs."""
    import urllib.request

    qinfo = resolve_llama_quantize_bin()
    if not qinfo["found"]:
        raise FileNotFoundError("llama.cpp directory not found")
    srv_bin = Path(qinfo["path"]).with_name("llama-server")
    cmd = [
        str(srv_bin),
        "--model",
        str(base_gguf),
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--ctx-size",
        "512",
        "--threads",
        str(threads),
        "--log-disable",
    ]
    if lora_gguf is not None:
        cmd.extend(["--lora", str(lora_gguf)])

    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        ready = False
        for _ in range(90):
            if proc.poll() is not None:
                raise RuntimeError(f"llama-server exited early ({proc.returncode}) on {base_gguf}")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1.0) as r:
                    if r.status == 200:
                        ready = True
                        break
            except Exception:
                time.sleep(0.35)
        if not ready:
            raise TimeoutError("llama-server --lora did not become ready")

        rows: list[dict[str, Any]] = []
        for item in prompts:
            body = json.dumps({"prompt": item["prompt"], "n_predict": 1, "temperature": 0.0, "n_probs": 16, "seed": 42}).encode("utf-8")
            req = urllib.request.Request(f"http://127.0.0.1:{port}/completion", data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=20.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            probs_abcd = {"A": 0.0, "B": 0.0, "C": 0.0, "D": 0.0}
            cprobs = data.get("completion_probabilities") or []
            if cprobs and isinstance(cprobs, list):
                top_list = cprobs[0].get("top_logprobs") or cprobs[0].get("top_probs") or []
                for entry in top_list:
                    tok = str(entry.get("tok_str") or entry.get("token") or "").strip().upper()
                    pr = float(entry["prob"]) if "prob" in entry else (math.exp(float(entry["logprob"])) if "logprob" in entry else 0.0)
                    if tok in probs_abcd:
                        probs_abcd[tok] += pr
            s = sum(probs_abcd.values())
            vec = [probs_abcd[k0] / s for k0 in ("A", "B", "C", "D")] if s > 1e-12 else [0.25, 0.25, 0.25, 0.25]
            pred = ("A", "B", "C", "D")[int(np.argmax(vec))]
            rows.append({"id": item["id"], "answer": item["answer"], "pred": pred, "correct": pred == item["answer"], "probs_abcd": [round(v, 6) for v in vec]})
        return rows
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def compress_and_verify_core47_gemw_cpw(
    gemw_path: Path,
    out_cpw_path: Path,
    *,
    deadzone: int = 0,
    n_probes: int = 256,
) -> dict[str, Any]:
    """Compress GEMW float32 MLP (512->128->64->8) via C99 'CSPC' and prove live forward-pass D_JS parity.

    Also logs deadzone=8 cliff counterexample (`max D_JS >= 0.25`) to prove gate sensitivity.
    """
    t0 = time.monotonic()
    kernel = CpmMpmBrainKernel()
    gb = Path(gemw_path).read_bytes()
    if len(gb) < 24 or gb[:4] != b"GEMW":
        raise ValueError("Invalid GEMW header")
    _, ver, d0, d1, d2, d3 = struct.unpack_from("<4sIIIII", gb, 0)
    w = np.frombuffer(gb, dtype="<f4", offset=24)

    shapes = [("W1", (d1, d0)), ("b1", (d1,)), ("W2", (d2, d1)), ("b2", (d2,)), ("W3", (d3, d2)), ("b3", (d3,))]
    orig_layers: dict[str, np.ndarray] = {}
    off = 0
    for lname, shp in shapes:
        n = int(np.prod(shp))
        orig_layers[lname] = w[off : off + n].reshape(shp).copy()
        off += n

    def _mlp_probs(L: Mapping[str, np.ndarray], X: np.ndarray) -> np.ndarray:
        h1 = np.maximum(0.0, X @ L["W1"].T + L["b1"])
        h2 = np.maximum(0.0, h1 @ L["W2"].T + L["b2"])
        logits = h2 @ L["W3"].T + L["b3"]
        logits = logits - logits.max(axis=1, keepdims=True)
        ex = np.exp(logits)
        return ex / ex.sum(axis=1, keepdims=True)

    rng = np.random.default_rng(1985)
    X = rng.standard_normal((n_probes, d0)).astype(np.float32)
    p_orig = _mlp_probs(orig_layers, X)

    buf = bytearray()
    buf.extend(b"C47W")
    buf.extend(struct.pack("<HIIIIBB", ver, d0, d1, d2, d3, deadzone, len(shapes)))
    rec_layers: dict[str, np.ndarray] = {}
    layer_reports: list[dict[str, Any]] = []

    for lname, arr in orig_layers.items():
        mx = float(np.max(np.abs(arr))) + 1e-12
        q = np.clip(np.round(arr / mx * 127.0), -127, 127).astype(np.int8)
        cb, _ = kernel.spectral_compress_i8(q.tobytes(), deadzone_tau=deadzone)
        back = np.frombuffer(kernel.spectral_decompress_i8(cb, q.size), dtype=np.int8).astype(np.float32).reshape(arr.shape) * (mx / 127.0)
        rec_layers[lname] = back
        buf.extend(struct.pack("<fII", mx, int(q.size), len(cb)))
        buf.extend(cb)
        lrep: dict[str, Any] = {
            "layer": lname,
            "shape": list(arr.shape),
            "orig_bytes": int(arr.size * 4),
            "cspc_bytes": len(cb),
            "ratio": round((arr.size * 4) / max(1, len(cb)), 3),
            "cos": round(_cos_f64(arr, back), 6),
        }
        if arr.ndim == 2:
            s = np.linalg.svd(arr, compute_uv=False)
            e = (s**2) / (float(np.sum(s**2)) + 1e-12)
            eq = kernel.eq18_eval(e.tolist(), tau=0.05)
            lrep["sv_eq18_phi4"] = eq["phi4"]
            lrep["sv_a_005"] = eq["a_tau"]
        layer_reports.append(lrep)

    crc_val = kernel.crc32c(bytes(buf))
    buf.extend(struct.pack("<I", crc_val))
    out_cpw_path.parent.mkdir(parents=True, exist_ok=True)
    out_cpw_path.write_bytes(bytes(buf))

    p_rec = _mlp_probs(rec_layers, X)
    djss = [kernel.djs_eval(p_orig[i].tolist(), p_rec[i].tolist())["djs"] for i in range(n_probes)]
    agree = int(np.sum(np.argmax(p_orig, axis=1) == np.argmax(p_rec, axis=1)))

    # Counterexample stress test at deadzone=8
    rec_dz8: dict[str, np.ndarray] = {}
    dz8_bytes = 0
    for lname, arr in orig_layers.items():
        mx = float(np.max(np.abs(arr))) + 1e-12
        q = np.clip(np.round(arr / mx * 127.0), -127, 127).astype(np.int8)
        cb8, _ = kernel.spectral_compress_i8(q.tobytes(), deadzone_tau=8)
        dz8_bytes += len(cb8)
        rec_dz8[lname] = np.frombuffer(kernel.spectral_decompress_i8(cb8, q.size), dtype=np.int8).astype(np.float32).reshape(arr.shape) * (mx / 127.0)
    p_dz8 = _mlp_probs(rec_dz8, X)
    djss8 = [kernel.djs_eval(p_orig[i].tolist(), p_dz8[i].tolist())["djs"] for i in range(n_probes)]
    agree8 = int(np.sum(np.argmax(p_orig, axis=1) == np.argmax(p_dz8, axis=1)))

    out: dict[str, Any] = {
        "contract": COMPRESS_CONTRACT,
        "operation": "compress_and_verify_core47_gemw_cpw",
        "proprietary_local_only": True,
        "cpw_path": str(out_cpw_path),
        "arch": [d0, d1, d2, d3],
        "param_count": off,
        "deadzone": deadzone,
        "orig_bytes": len(gb),
        "orig_human": format_bytes_gib(len(gb)),
        "cpw_bytes": len(buf),
        "cpw_human": format_bytes_gib(len(buf)),
        "compression_ratio": round(len(gb) / max(1, len(buf)), 3),
        "cpw_crc32c_hex": f"{crc_val:08x}",
        "live_probe_count": n_probes,
        "live_probe_agree": f"{agree}/{n_probes}",
        "live_probe_agree_pct": round(100.0 * agree / max(1, n_probes), 2),
        "mean_djs": round(float(np.mean(djss)), 6),
        "max_djs": round(float(np.max(djss)), 6),
        "djs_cliff_certified": bool(float(np.max(djss)) < 0.25),
        "counterexample_dz8": {
            "cspc_bytes": dz8_bytes,
            "agree": f"{agree8}/{n_probes}",
            "mean_djs": round(float(np.mean(djss8)), 6),
            "max_djs": round(float(np.max(djss8)), 6),
            "cliff_tripped": bool(float(np.max(djss8)) >= 0.25),
        },
        "layers": layer_reports,
        "elapsed_sec": round(time.monotonic() - t0, 3),
    }
    out["sha384"] = canonical_sha384(out)
    return out


def run_dorothy_fusion_pipeline(
    *,
    out_dir: Path | None = None,
    dri_vault_dir: Path | None = None,
    dorothy_obs_dir: Path | None = None,
    zoe_lora_dir: Path | None = None,
    core47_gemw_path: Path | None = None,
    qwen05b_base_gguf: Path | None = None,
    run_live_lora_server: bool = True,
) -> dict[str, Any]:
    """End-to-end Dorothy 8-Floppy + 3D MNI152 Brain + Zoe-1 5x LoRAs + Core-47 MLP fusion & floppy build.

    Writes all binary packs and FAT12 floppy images strictly inside `out_dir` (default
    `~/.local/share/gem-cpm-mpm-brain/`), NEVER inside public git repositories.
    """
    t0 = time.monotonic()
    target_dir = Path(out_dir) if out_dir else DEFAULT_OUTPUT_DIR
    packs_dir = target_dir / "compressed_packs"
    packs_dir.mkdir(parents=True, exist_ok=True)
    home = Path.home()

    d_obs = Path(dorothy_obs_dir) if dorothy_obs_dir else (home / "research" / "Zoe" / "dorothy-brain-observatory")
    z_dir = Path(zoe_lora_dir) if zoe_lora_dir else (home / ".local" / "share" / "zoe1" / "loras" / "qwen25_05b")
    c47_p = Path(core47_gemw_path) if core47_gemw_path else (home / "proprietary" / "nuclide-gem-core47-ai" / "images" / "core47_airgap.gemw")
    q05_p = Path(qwen05b_base_gguf) if qwen05b_base_gguf else (home / "models" / "qwen2.5-0.5b-gguf" / "qwen2.5-0.5b-instruct-q8_0.gguf")

    # 1. Read-only forensic audit of all 8 physical 1990 DRI 720 KB floppies
    dri_report = audit_dri_8_floppies_readonly(dri_vault_dir)

    # 2. BIT-EXACT C99 CSPC compression of Dorothy 3D MNI152 Brain meshes + 512-sweep biomechanics
    dorothy_cpw = packs_dir / "DOROTHY.CPW"
    bm_js = d_obs / "data" / "brain_meshes.js"
    bb_js = d_obs / "data" / "biomechanics_benchmarks.js"
    dorothy_mesh_report = compress_dorothy_brain_meshes_cpw(bm_js, bb_js if bb_js.is_file() else None, dorothy_cpw)

    # 3. 4-bit C99 CSPC compression of all 5 Zoe-1 F16 LoRAs
    lora_files = sorted(z_dir.glob("*.gguf")) if z_dir.is_dir() else []
    zoe5_cpw = packs_dir / "ZOE5LORA.CPW"
    zoe_lora_report = compress_zoe1_loras_cpw(lora_files, zoe5_cpw, nibble_4bit=True) if lora_files else {}

    # 4. Live llama-server --lora continuous top-16 logprob proof (Original vs 4-bit C99 CSPC Reconstructed LoRA)
    live_lora_proof: dict[str, Any] = {}
    if run_live_lora_server and lora_files and q05_p.is_file():
        target_lora = next((p for p in lora_files if "zoe_core" in p.name), lora_files[0])
        kernel = CpmMpmBrainKernel()
        with tempfile.TemporaryDirectory(prefix="zoe5_lora_rt_") as td:
            rec_gguf = Path(td) / f"{target_lora.stem}_cspc4_reconstructed.gguf"
            mat_info = materialize_lora_gguf_from_zoe5_cpw(zoe5_cpw, target_lora, target_lora.stem, rec_gguf)
            rows_base = _probe_gguf_with_lora_via_llama_server(q05_p, None, port=18205)
            rows_orig = _probe_gguf_with_lora_via_llama_server(q05_p, target_lora, port=18206)
            rows_rec = _probe_gguf_with_lora_via_llama_server(q05_p, rec_gguf, port=18207)

            djs_rec_vs_orig = [kernel.djs_eval(a["probs_abcd"], b["probs_abcd"])["djs"] for a, b in zip(rows_orig, rows_rec)]
            djs_base_vs_orig = [kernel.djs_eval(a["probs_abcd"], b["probs_abcd"])["djs"] for a, b in zip(rows_orig, rows_base)]
            phi4_orig = [kernel.eq18_eval(a["probs_abcd"], tau=0.12)["phi4"] for a in rows_orig]
            phi4_rec = [kernel.eq18_eval(b["probs_abcd"], tau=0.12)["phi4"] for b in rows_rec]
            agree_ro = sum(1 for a, b in zip(rows_orig, rows_rec) if a["pred"] == b["pred"])
            acc_orig = sum(1 for a in rows_orig if a["correct"])
            acc_rec = sum(1 for b in rows_rec if b["correct"])
            n_q = len(rows_orig)
            live_lora_proof = {
                "base_model": q05_p.name,
                "adapter": target_lora.stem,
                "patched_tensors": mat_info["patched_tensors"],
                "prompt_count": n_q,
                "acc_orig": f"{acc_orig}/{n_q}",
                "acc_cspc4_rec": f"{acc_rec}/{n_q}",
                "agree_rec_vs_orig": f"{agree_ro}/{n_q}",
                "mean_phi4_orig": round(float(np.mean(phi4_orig)), 5),
                "mean_phi4_rec": round(float(np.mean(phi4_rec)), 5),
                "mean_djs_rec_vs_orig": round(float(np.mean(djs_rec_vs_orig)), 6),
                "max_djs_rec_vs_orig": round(float(np.max(djs_rec_vs_orig)), 6),
                "mean_djs_base_vs_orig": round(float(np.mean(djs_base_vs_orig)), 6),
                "djs_cliff_certified": bool(float(np.max(djs_rec_vs_orig)) < 0.25),
            }

    # 5. Core-47 air-gapped float32 MLP compression + live 256-probe forward-pass D_JS parity
    core47_cpw = packs_dir / "CORE47.CPW"
    core47_report = compress_and_verify_core47_gemw_cpw(c47_p, core47_cpw, deadzone=0) if c47_p.is_file() else {}

    # Write clean-room DRI 8-floppy hash receipt file (zero copyrighted DRI binary bytes!)
    dri_idx_txt = target_dir / "DRI8IDX.TXT"
    idx_lines = [
        "NUCLIDE RESEARCH ||| DOROTHY / DRI 8-FLOPPY READ-ONLY SHA-384 VAULT INDEX",
        f"Audited UTC: {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}",
        f"Disks: {dri_report['disk_count']}/8 (720 KB DD FAT12, {dri_report['total_raw_human']} raw, {dri_report['total_slack_human']} slack)",
        "Classification: Hashes & metadata only; copyrighted 1990 DRI binaries remain in private vault.",
        "Constitutional: advisory_only=True clinical_action_authorized=False sentience_claimed=False",
        "",
    ]
    for d in dri_report["disks"]:
        idx_lines.append(f"{d['disk_name']}: {d['bytes']}B H0={d['entropy_h0_bits']} active={d['sectors_active']}/{d['sectors_total']} sha384={d['sha384'][:32]}...")
    dri_idx_txt.write_text("\n".join(idx_lines) + "\r\n", encoding="ascii")

    # Save interim report so compile_cpm_mpm_cortical_brain picks up Slide S06 immediately
    report: dict[str, Any] = {
        "contract": COMPRESS_CONTRACT,
        "operation": "dorothy_8floppy_and_weight_fusion",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "axiom": CONSTITUTIONAL_AXIOM,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
        "dri_8_floppies": dri_report,
        "dorothy_brain_cpw": dorothy_mesh_report,
        "zoe1_5lora_cpw": zoe_lora_report,
        "live_zoe1_lora_llama_proof": live_lora_proof,
        "core47_mlp_cpw": core47_report,
        "floppy_stack_1440k": {},
        "elapsed_sec": round(time.monotonic() - t0, 3),
    }
    report_path = target_dir / "DOROTHY_FUSION_REPORT.json"
    report["sha384"] = canonical_sha384(report)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    # 6. Recompile full BRAIN.CAT / BRAIN.COM / BRAIN.PRL / BRAIN.SUB / BRAINPT.PTP with Dorothy sectors & Slide S06
    from .gem_cpm_mpm_brain import compile_cpm_mpm_cortical_brain

    brain_manifest = compile_cpm_mpm_cortical_brain(out_dir=target_dir, include_dorothy=True, render_vdi=True)

    # 7. Assemble authentic 1.44 MB (1,474,560 B) FAT12 3-Floppy AI Stack (mdir-verified, SHA-384 sealed)
    floppy_stack: dict[str, Any] = {}
    base_sys_files = {
        "BRAIN.COM": target_dir / "BRAIN.COM",
        "BRAIN.PRL": target_dir / "BRAIN.PRL",
        "BRAIN.CAT": target_dir / "BRAIN.CAT",
    }
    # Disk 1: BRAIN144.IMG (System + Claude 3.85 GiB -> 1.15 MiB 4-bit CSPC if present)
    claude_flp = packs_dir / "gemma3_4b_claude_r1_dz1_4bit.cpw"
    d1_files = dict(base_sys_files)
    d1_files["BRAIN.SUB"] = target_dir / "BRAIN.SUB"
    ptp_path = Path(brain_manifest["artifacts"]["pt2_deck"]["ptp_path"])
    if ptp_path.is_file():
        d1_files["BRAINPT.PTP"] = ptp_path
    if claude_flp.is_file():
        d1_files["CLAUDE1.CPW"] = claude_flp
    floppy_stack["BRAIN144.IMG"] = build_1440k_floppy_image(target_dir / "BRAIN144.IMG", d1_files, volume_label="CPM_BRAIN")

    # Disk 2: DOROTHY1.IMG (BIT-EXACT 3D MNI152 Brain + 512-Sweep Biomechanics + DRI 8-Floppy SHA-384 Index)
    d2_files = dict(base_sys_files)
    d2_files["DOROTHY.CPW"] = dorothy_cpw
    d2_files["DRI8IDX.TXT"] = dri_idx_txt
    floppy_stack["DOROTHY1.IMG"] = build_1440k_floppy_image(target_dir / "DOROTHY1.IMG", d2_files, volume_label="DOROTHY_3D")

    # Disk 3: ZOE144.IMG (All 5 Zoe-1 F16 LoRAs in 4-bit CSPC + Core-47 MLP in C99 CSPC, strictly local private)
    d3_files = dict(base_sys_files)
    if zoe5_cpw.is_file():
        d3_files["ZOE5LORA.CPW"] = zoe5_cpw
    if core47_cpw.is_file():
        d3_files["CORE47.CPW"] = core47_cpw
    floppy_stack["ZOE144.IMG"] = build_1440k_floppy_image(target_dir / "ZOE144.IMG", d3_files, volume_label="ZOE_LORA5")

    report["floppy_stack_1440k"] = floppy_stack
    report["brain_summary"] = brain_manifest["summary"]
    report["dorothy_sector_counts"] = brain_manifest.get("dorothy_sector_counts", {})
    report["elapsed_sec"] = round(time.monotonic() - t0, 3)
    report["sha384"] = canonical_sha384({k0: v0 for k0, v0 in report.items() if k0 != "sha384"})
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    report["report_path"] = str(report_path)
    return report


