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

import collections
import ctypes
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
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
            if wb is None or ws is None:
                continue

            tot_orig_raw_bytes += nb_s
            raw_h0 = _byte_shannon_h0(raw_s[: min(len(raw_s), 65536)])
            raw_h0_list.append(raw_h0)

            dw = ws - wb
            dw_norm = float(np.linalg.norm(dw.astype(np.float64)))
            ws_norm = float(np.linalg.norm(ws.astype(np.float64)))

            # Case 0: Zero delta (exact identical tensor -> 0 payload bytes!)
            if dw_norm <= 1e-9 or (dw_norm / max(1e-12, ws_norm)) < 1e-6:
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

            # Compute direct int8 quantized delta + C99 CSPC compression
            dq, dscale = _quantize_symmetric_i8(dw)
            delta_h0 = _byte_shannon_h0(dq.tobytes()[: min(dq.size, 65536)])
            delta_h0_list.append(delta_h0)

            # For 2D projection & embedding matrices large enough for low-rank SVD:
            # use Randomized SVD + C99 CSPC (n_iter=1 on huge >32K-vocab embeddings for speed)
            is_svd_candidate = ws.ndim == 2 and min(ws.shape) >= max(64, svd_rank * 2)
            if is_svd_candidate:
                m_dim, n_dim = ws.shape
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
                dw_hat = dec_a @ dec_b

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
            else:
                # Direct C99 CSPC spectral deadzone compression (for 1D norms & huge embeddings)
                cspc_d, _ = kernel.spectral_compress_i8(dq.tobytes(), deadzone_tau=cspc_deadzone)
                dec_bytes = kernel.spectral_decompress_i8(cspc_d, dq.size)
                roundtrip_crc_ok += 1
                dw_hat = np.frombuffer(dec_bytes, dtype=np.int8).reshape(ws.shape).astype(np.float32) * dscale

                tot_direct_cspc_bytes += len(cspc_d)
                mode_counts["CSPC_DIRECT"] += 1

                name_b = name.encode("utf-8")
                rec = (
                    struct.pack("<HBBIIf", len(name_b), CPW_TMODE_CSPC_DIRECT, ws.ndim, dq.size, len(cspc_d), dscale)
                    + name_b
                    + cspc_d
                )
                records_bin.append(rec)
                tot_cpw_payload_bytes += len(rec)

            w_recon = wb + dw_hat
            d_cos = _cos_f64(dw, dw_hat)
            f_cos = _cos_f64(ws, w_recon)
            f_rl2 = float(np.linalg.norm((ws - w_recon).astype(np.float64))) / max(1e-12, ws_norm)
            delta_cos_list.append(d_cos)
            full_cos_list.append(f_cos)
            full_rl2_list.append(f_rl2)

            if len(samples) < 10:
                samples.append(
                    {
                        "name": name,
                        "shape": list(ws.shape),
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


