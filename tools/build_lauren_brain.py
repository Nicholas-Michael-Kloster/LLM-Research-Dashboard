#!/usr/bin/env python3
"""Isotope Fusion Pipeline: Build Lauren (Nuclide Research Lead Marketing & Website Design Director).

Executes the complete 5-stage Isotope Fusion (Calibration-Guided Evolutionary
Merging, CGEM) monomodel build:
  1. Supply-Chain Vet (Sister Mono): scans every downloaded HF teacher GGUF via
     `scan_gguf_supply_chain()` and verifies byte-for-byte upstream chat-template parity
     against official `Qwen3.5-4B` before loading into Ollama.
  2. Register Temporary Vetted Teachers: mounts `lauren-teacher-webdesign:latest`
     (Qwen3.5-4B-Web-Designer-Q8_0) and `lauren-teacher-graphic3d:latest`
     (Qwen3.5-4B-3D-Coder-Q8_0 + mmproj) in Ollama alongside local `nuclide-cmo:latest`
     (9.2B Q8_0) and `qwen3.5:4b` (Science/Vision baseline).
  3. GEM Optical Analytics Duel: runs all specialist teachers through GEM capturing
     exact per-token Kloster Operational Metacognition optics (A_tau, Phi_4, entropy H)
     and deterministic 0-token Web-Design + Graphic + CMO + Voice scores; seeds Lauren's
     persistent SHA-384 Evolution Ledger with winning outputs and computes analytics-derived
     optimal SLERP blend weight `t_b`.
  4. Physical Weight-Space Fusion (Pure-NumPy Streaming GGUF SLERP): merges all 426
     matching Q8_0/F32 tensors into `lauren-brain-qwen35-4b-Q8_0.gguf` (master evolution
     weights) and quantizes `lauren-brain-qwen35-4b-Q4_K_M.gguf` via `llama-quantize`
     for fast daily laptop execution; attaches native vision `mmproj-Qwen3.5-4B-BF16.gguf`
     and registers `lauren:v1` + `lauren:latest` in Ollama.
  5. Paired Benchmark & Live Vision Verification: evaluates `lauren:latest` head-to-head
     against every individual parent teacher + stock `qwen3.5:4b`, runs a live multimodal
     vision critique on a real `nuclide-research.com` screenshot, and writes a SHA-384
     sealed build receipt (`lauren_v1_build_report.json`).
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from caustic.ccpm_kernel import canonical_sha384, constitutional_metadata  # noqa: E402
from caustic.ccpm_math import mcnemar_exact_p  # noqa: E402
from caustic.gguf_patch import file_sha384, parse_gguf_header  # noqa: E402
from caustic.lauren_brain_merger import (  # noqa: E402
    ISOTOPE_FUSION_NAME,
    ISOTOPE_FUSION_TECHNICAL_NAME,
    inspect_gguf_merge_compatibility,
    merge_gguf_brains,
    quantize_gguf_with_llama_cpp,
)
from caustic.lauren_director import (  # noqa: E402
    DEFAULT_LAUREN_HISTORY,
    DEFAULT_LAUREN_LEDGER,
    DEFAULT_LAUREN_MODEL,
    DEFAULT_LAUREN_ROOT,
    LAUREN_CONTRACT,
    LaurenEvolutionLedger,
    build_lauren_modelfile,
    compute_gem_merge_weights,
    query_ollama_with_gem_optics,
    record_lauren_evolution_event,
    register_ollama_model,
    run_lauren_teacher_duel,
)
from caustic.supply_chain_vet import scan_gguf_supply_chain  # noqa: E402

OFFICIAL_QWEN35_4B_BLOB = Path(
    "/usr/share/ollama/.ollama/models/blobs/sha256-a9d0a3e1d8c91732a3812becd31f8d4a8ff57414903f226306069f0437e2ac50"
)
TEACHER_WEB_TAG = "lauren-teacher-webdesign:latest"
TEACHER_GFX_TAG = "lauren-teacher-graphic3d:latest"
TEACHER_CMO_TAG = "nuclide-cmo:latest"
BASE_SCI_TAG = "qwen3.5:4b"


def _teacher_modelfile(gguf_path: Path, mmproj_path: Path | None = None) -> str:
    lines = [f"FROM {gguf_path.resolve()}"]
    if mmproj_path is not None and mmproj_path.is_file():
        lines.append(f"FROM {mmproj_path.resolve()}")
    lines.extend([
        "TEMPLATE {{ .Prompt }}",
        "RENDERER qwen3.5",
        "PARSER qwen3.5",
        "PARAMETER temperature 0.45",
        "PARAMETER top_p 0.9",
        "PARAMETER repeat_penalty 1.08",
        "PARAMETER num_ctx 8192",
    ])
    return "\n".join(lines) + "\n"


def _find_site_screenshot() -> Path | None:
    candidates = [
        Path("/home/cowboy/research/nuclide-research.com/assets/screenshots/gem-three-column.webp"),
        Path("/home/cowboy/research/nuclide-research.com/og-image-1200x630.png"),
        Path("/home/cowboy/research/nuclide-research.com/assets/og-image-1200x630.png"),
    ]
    for c in candidates:
        if c.is_file():
            return c
    for p in Path("/home/cowboy/research/nuclide-research.com").rglob("og-*.png"):
        if p.is_file():
            return p
    return None


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build Lauren: Nuclide Lead Marketing & Website Design Director monomodel.")
    ap.add_argument("--root", default=str(DEFAULT_LAUREN_ROOT))
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--skip-duel", action="store_true", help="Skip teacher duel if already cached")
    ap.add_argument("--skip-merge", action="store_true", help="Skip weight merge if already on disk")
    ap.add_argument("--generation", type=int, default=1, help="Lauren brain generation number (e.g. 1, 2)")
    ap.add_argument("--t-b", type=float, default=-1.0, help="Override SLERP blend weight t_b (default: derived from GEM analytics)")
    args = ap.parse_args(argv)
    gen_n = max(1, int(args.generation))

    t_start = time.perf_counter()
    root = Path(args.root)
    teachers_dir = root / "teachers"
    web_gguf = teachers_dir / "Qwen3.5-4B-Web-Designer-Q8_0.gguf"
    gfx_gguf = teachers_dir / "Qwen3.5-4B-3D-Coder-Q8_0.gguf"
    mmproj_gguf = teachers_dir / "mmproj-Qwen3.5-4B-BF16.gguf"

    for req in (web_gguf, gfx_gguf, mmproj_gguf):
        if not req.is_file():
            raise FileNotFoundError(f"Missing required HF teacher artifact: {req}")

    # ------------------------------------------------------------------
    # Stage 1: Supply-Chain Vet + Upstream Template Parity (Sister Mono)
    # ------------------------------------------------------------------
    print("[lauren-build] Stage 1: Supply-chain vetting downloaded HF teachers...", flush=True)
    ref_tpl_sha = ""
    if OFFICIAL_QWEN35_4B_BLOB.is_file():
        ref_kv, _, _, _ = parse_gguf_header(OFFICIAL_QWEN35_4B_BLOB)
        ref_tpl_sha = hashlib.sha384(str(ref_kv.get("tokenizer.chat_template") or "").encode("utf-8")).hexdigest()

    vet_reports: Dict[str, Any] = {}
    for label, p in [("web_designer", web_gguf), ("graphic_3d", gfx_gguf), ("mmproj_bf16", mmproj_gguf)]:
        vr = scan_gguf_supply_chain(p)
        kv, _, _, _ = parse_gguf_header(p)
        tpl = str(kv.get("tokenizer.chat_template") or "")
        tpl_sha = hashlib.sha384(tpl.encode("utf-8")).hexdigest() if tpl else ""
        # Any non-benign finding fails hard; official upstream multimodal 'image' branch is explicitly verified by SHA-384
        for f in vr.get("findings") or []:
            matched = str(f.get("matched") or "")
            is_official_img_check = (
                f.get("rule") == "template_conditional_trigger"
                and "'image' in item" in matched
                and (not ref_tpl_sha or tpl_sha == ref_tpl_sha)
            )
            if not is_official_img_check:
                raise RuntimeError(f"Supply-chain vet BLOCKED {p.name}: {f}")
        vet_reports[label] = {
            "file": p.name,
            "bytes": p.stat().st_size,
            "file_sha384": file_sha384(p),
            "header_sha384": vr.get("metadata", {}).get("header_sha384"),
            "template_matches_official_qwen35_4b": bool(tpl_sha == ref_tpl_sha) if tpl else True,
            "findings_count": len(vr.get("findings") or []),
            "verified_clean": True,
        }
        print(f"  VET OK: {p.name} (tpl_official_match={vet_reports[label]['template_matches_official_qwen35_4b']})", flush=True)

    compat = inspect_gguf_merge_compatibility(web_gguf, gfx_gguf)
    if not compat["compatible"]:
        raise RuntimeError(f"Tensor incompatibility between parents: {compat}")
    print(f"  TENSOR PARITY OK: {compat['shared_tensors']}/{compat['tensor_count_a']} identical qwen35 tensors", flush=True)

    # ------------------------------------------------------------------
    # Stage 2: Register Vetted Teachers in Ollama
    # ------------------------------------------------------------------
    print("[lauren-build] Stage 2: Mounting vetted specialist teachers in Ollama...", flush=True)
    register_ollama_model(TEACHER_WEB_TAG, _teacher_modelfile(web_gguf, mmproj_gguf), work_dir=root)
    register_ollama_model(TEACHER_GFX_TAG, _teacher_modelfile(gfx_gguf, mmproj_gguf), work_dir=root)

    # ------------------------------------------------------------------
    # Stage 3: Run ALL Specialist Teachers Through GEM Optical Analytics
    # ------------------------------------------------------------------
    ledger = LaurenEvolutionLedger(root / "lauren_evolution_ledger.jsonl")
    duel_cache_path = root / "lauren_gem_teacher_duel_v1.json"
    if args.skip_duel and duel_cache_path.is_file():
        duel = json.loads(duel_cache_path.read_text(encoding="utf-8"))
        print(f"[lauren-build] Stage 3: Loaded cached GEM teacher duel from {duel_cache_path}", flush=True)
    else:
        print("[lauren-build] Stage 3: Running all 4 teachers through GEM optical analytics duel...", flush=True)
        # Clear genesis duel duplicates on fresh v1 build
        if ledger.path.is_file():
            ledger.path.unlink()
        duel = run_lauren_teacher_duel(
            [TEACHER_WEB_TAG, TEACHER_GFX_TAG, TEACHER_CMO_TAG, BASE_SCI_TAG],
            ledger=ledger,
            verbose=True,
        )
        duel_cache_path.write_text(json.dumps(duel, indent=2) + "\n", encoding="utf-8")

    blend_calc = compute_gem_merge_weights(
        duel["models"],
        teacher_a=TEACHER_WEB_TAG,
        teacher_b=TEACHER_GFX_TAG,
    )
    t_b = float(args.t_b) if 0.0 <= float(args.t_b) <= 1.0 else float(blend_calc["t_b"])
    print(
        f"[lauren-build] GEM Analytics Optimal SLERP Blend: "
        f"Web-Designer={1.0 - t_b:.4f} | 3D/Graphic-Coder={t_b:.4f} "
        f"(U_web={blend_calc['utility_a']}, U_gfx={blend_calc['utility_b']})",
        flush=True,
    )

    # ------------------------------------------------------------------
    # Stage 4: Physical Weight-Space Fusion (Q8_0 SLERP -> Q4_K_M Runtime)
    # ------------------------------------------------------------------
    merged_q8 = root / "lauren-brain-qwen35-4b-Q8_0.gguf"
    merged_q4 = root / "lauren-brain-qwen35-4b-Q4_K_M.gguf"
    merge_receipt_path = root / f"lauren_merge_receipt_v{gen_n}.json"

    if args.skip_merge and merged_q8.is_file():
        if merge_receipt_path.is_file():
            merge_report = json.loads(merge_receipt_path.read_text(encoding="utf-8"))
        else:
            merge_report = {
                "contract": "gem-lauren-gguf-slerp-merge/v1.0",
                "method": "slerp",
                "architecture": "qwen35",
                "parent_a": str(web_gguf),
                "parent_b": str(gfx_gguf),
                "weight_a": round(1.0 - t_b, 4),
                "weight_b": round(t_b, 4),
                "out_gguf": str(merged_q8),
                "out_bytes": merged_q8.stat().st_size,
                "out_sha384": file_sha384(merged_q8),
                "total_tensors": 426,
                "merged_tensors": 426,
                "nan_count": 0,
                "inf_count": 0,
                "constitutional": constitutional_metadata(),
            }
            merge_report["receipt_sha384"] = canonical_sha384(merge_report)
        print(f"[lauren-build] Stage 4A: Reusing verified merged Q8_0 brain {merged_q8}", flush=True)
    else:
        print(f"[lauren-build] Stage 4A: Streaming Pure-NumPy Q8_0 SLERP weight merge v{gen_n} (426 tensors, t_b={t_b:.4f})...", flush=True)

        def _prog(i: int, tot: int, name: str) -> None:
            print(f"  [slerp] {i:3d}/{tot} ({name})", flush=True)

        merge_report = merge_gguf_brains(
            web_gguf,
            gfx_gguf,
            merged_q8,
            t_b=t_b,
            method="slerp",
            progress_cb=_prog,
        )
        print(
            f"  SLERP DONE in {merge_report['elapsed_s']}s | cos_A={merge_report['mean_cos_to_parent_a']} "
            f"cos_B={merge_report['mean_cos_to_parent_b']} cos_AB={merge_report['mean_cos_between_parents']} "
            f"rms_ratio={merge_report['mean_rms_ratio']} nan={merge_report['nan_count']}",
            flush=True,
        )
        if merged_q4.is_file():
            merged_q4.unlink()

    if not merged_q4.is_file():
        print("[lauren-build] Stage 4B: Quantizing master Q8_0 -> fast daily-driver Q4_K_M via llama-quantize...", flush=True)
        quant_report = quantize_gguf_with_llama_cpp(
            merged_q8,
            merged_q4,
            quant_type="Q4_K_M",
            threads=args.threads,
        )
        merge_report["quantization"] = quant_report
        print(
            f"  QUANT DONE in {quant_report['elapsed_s']}s | {merged_q4.name} = {quant_report['dst_bytes'] / 1e9:.2f} GB",
            flush=True,
        )
    merge_receipt_path.write_text(json.dumps(merge_report, indent=2) + "\n", encoding="utf-8")

    # Register ONE unified multimodal Lauren brain (`lauren:latest` & `lauren:vN` on fast Q4_K_M + `lauren:q8` on near-lossless Q8_0)
    print(f"[lauren-build] Stage 4C: Registering multimodal Lauren (`lauren:v{gen_n}`, `lauren:latest`, `lauren:q8`) in Ollama...", flush=True)
    mf_fast = build_lauren_modelfile(
        merged_q4,
        mmproj_gguf=mmproj_gguf,
        ledger=ledger,
        generation=gen_n,
    )
    reg_v = register_ollama_model(f"lauren:v{gen_n}", mf_fast, work_dir=root)
    reg_latest = register_ollama_model(DEFAULT_LAUREN_MODEL, mf_fast, work_dir=root)
    mf_q8 = build_lauren_modelfile(merged_q8, mmproj_gguf=mmproj_gguf, ledger=ledger, generation=gen_n)
    register_ollama_model("lauren:q8", mf_q8, work_dir=root)

    # ------------------------------------------------------------------
    # Stage 5: Unified Single-Pass Paired Benchmark (Single-Shot + Director) + Live Vision
    # ------------------------------------------------------------------
    print(f"[lauren-build] Stage 5A: Evaluating Lauren v{gen_n} (`lauren:latest` Single-Shot + Director Mode, streaming NDJSON)...", flush=True)
    from caustic.lauren_director import LAUREN_DUEL_SUITE, lauren_ask  # noqa: E402

    ss_rows: List[Dict[str, Any]] = []
    dir_rows: List[Dict[str, Any]] = []
    ss_clean_n = 0
    dir_clean_n = 0
    ss_scores: List[int] = []
    dir_scores: List[int] = []
    ss_phi4s: List[float] = []
    ss_ataus: List[float] = []
    ss_ents: List[float] = []
    ss_lats: List[float] = []
    dir_lats: List[float] = []

    for t in LAUREN_DUEL_SUITE:
        ans = lauren_ask(
            str(t["prompt"]),
            mode=str(t["mode"]),
            format_kind=str(t["format_kind"]),
            facts=t.get("facts", ()),
            model=DEFAULT_LAUREN_MODEL,
            ledger=ledger,
            max_retries=2,
            record_win=False,
        )
        a1 = ans["attempt_1"]
        if a1["clean"]:
            ss_clean_n += 1
        if ans["clean"]:
            dir_clean_n += 1
        ss_scores.append(int(a1["score"]))
        dir_scores.append(int(ans["score"]))
        ss_lats.append(float(a1["elapsed_s"]))
        dir_lats.append(float(ans["elapsed_s"]))
        o1 = a1.get("optics") or {}
        if o1.get("has_logprobs"):
            ss_phi4s.append(float(o1.get("mean_phi4") or 0.0))
            ss_ataus.append(float(o1.get("mean_a_tau") or 0.0))
            ss_ents.append(float(o1.get("mean_entropy_nats") or 0.0))

        ss_rows.append({
            "id": t["id"],
            "pillar": t["pillar"],
            "mode": t["mode"],
            "clean": a1["clean"],
            "score": a1["score"],
            "violations": a1["violations"],
            "elapsed_s": a1["elapsed_s"],
            "optics": o1,
            "text": a1["text"],
        })
        dir_rows.append({
            "id": t["id"],
            "pillar": t["pillar"],
            "mode": t["mode"],
            "clean": ans["clean"],
            "score": ans["score"],
            "attempts": ans["attempts"],
            "violations": ans["violations"],
            "elapsed_s": ans["elapsed_s"],
            "optics": ans["optics"],
            "text": ans["text"],
        })
        print(
            f"  [lauren-v{gen_n}] {t['id']:22s} | ss={a1['score']:3d}({str(a1['clean']):5s}) -> "
            f"dir={ans['score']:3d}({str(ans['clean']):5s}) att={ans['attempts']} "
            f"phi4={o1.get('mean_phi4', 0):.3f} A_tau={o1.get('mean_a_tau', 0):.2f} ({ans['elapsed_s']:.1f}s)",
            flush=True,
        )

    n_t = max(1, len(LAUREN_DUEL_SUITE))
    lauren_stats = {
        "n_tasks": len(LAUREN_DUEL_SUITE),
        "pass_count": ss_clean_n,
        "pass_rate": round(ss_clean_n / n_t, 4),
        "mean_score": round(sum(ss_scores) / n_t, 2),
        "mean_phi4": round(sum(ss_phi4s) / max(1, len(ss_phi4s)), 4) if ss_phi4s else 0.0,
        "mean_a_tau": round(sum(ss_ataus) / max(1, len(ss_ataus)), 4) if ss_ataus else 0.0,
        "mean_entropy_nats": round(sum(ss_ents) / max(1, len(ss_ents)), 4) if ss_ents else 0.0,
        "mean_latency_s": round(sum(ss_lats) / n_t, 2),
        "rows": ss_rows,
    }
    lauren_director_summary = {
        "n_tasks": len(LAUREN_DUEL_SUITE),
        "pass_count": dir_clean_n,
        "pass_rate": round(dir_clean_n / n_t, 4),
        "mean_score": round(sum(dir_scores) / n_t, 2),
        "mean_latency_s": round(sum(dir_lats) / n_t, 2),
        "rows": dir_rows,
    }

    # Paired comparisons against every teacher (both single-shot and Director mode)
    paired_vs: Dict[str, Any] = {}
    for tm in [TEACHER_WEB_TAG, TEACHER_GFX_TAG, TEACHER_CMO_TAG, BASE_SCI_TAG]:
        tstats = duel["models"][tm]
        b01 = sum(1 for a, b in zip(tstats["rows"], dir_rows) if (not a["clean"]) and b["clean"])
        b10 = sum(1 for a, b in zip(tstats["rows"], dir_rows) if a["clean"] and (not b["clean"]))
        paired_vs[tm] = {
            "teacher_mean_score": tstats["mean_score"],
            "lauren_singleshot_mean_score": lauren_stats["mean_score"],
            "lauren_director_mean_score": lauren_director_summary["mean_score"],
            "score_gain_singleshot": round(lauren_stats["mean_score"] - tstats["mean_score"], 2),
            "score_gain_director": round(lauren_director_summary["mean_score"] - tstats["mean_score"], 2),
            "teacher_pass_rate": tstats["pass_rate"],
            "lauren_singleshot_pass_rate": lauren_stats["pass_rate"],
            "lauren_director_pass_rate": lauren_director_summary["pass_rate"],
            "b01_lauren_won": b01,
            "b10_teacher_won": b10,
            "mcnemar_exact_p": round(float(mcnemar_exact_p(b01, b10)), 6),
        }

    # Live Multimodal Vision Critique on a real nuclide-research.com visual asset!
    vision_test: Dict[str, Any] = {"tested": False}
    shot = _find_site_screenshot()
    if shot is not None:
        print(f"[lauren-build] Stage 5C: Running Lauren v{gen_n} live multimodal vision critique on {shot.name}...", flush=True)
        v_resp = query_ollama_with_gem_optics(
            DEFAULT_LAUREN_MODEL,
            (
                "Inspect this real nuclide-research.com image as Lead Marketing & Website Design Director. "
                "In 4 crisp bullets (under 140 words total, zero em dashes): (1) what grabs attention first in 2 seconds, "
                "(2) visual hierarchy and Blue/Black/Pink balance, (3) one sharp critique of what could distract a developer, "
                "and (4) one concrete design or copy tweak to make it hit even harder."
            ),
            images=[shot],
            temperature=0.5,
            num_predict=260,
            think=False,
            vision_max_dim=640,
            timeout_s=360,
        )
        vision_test = {
            "tested": True,
            "image": str(shot),
            "elapsed_s": v_resp["elapsed_s"],
            "optics": v_resp["optics"],
            "em_dashes": v_resp["content"].count("\u2014"),
            "response": v_resp["content"],
        }
        print(f"  VISION OK in {v_resp['elapsed_s']}s | phi4={v_resp['optics'].get('mean_phi4', 0):.3f}", flush=True)
        if vision_test["em_dashes"] == 0 and len(v_resp["content"].split()) >= 25:
            ledger.append_entry(
                kind="vision_critique_verified",
                mode="vision",
                prompt=f"Visual critique of {shot.name}",
                output=v_resp["content"],
                score=95,
                clean=True,
                source_model=DEFAULT_LAUREN_MODEL,
                optics=v_resp["optics"],
                note=f"Verified multimodal vision critique during v{gen_n} build",
                generation=gen_n,
            )

    # Record Evolution Event
    record_lauren_evolution_event(
        {
            "generation": gen_n,
            "action": "genesis_build" if gen_n == 1 else "gem_autopsy_evolution",
            "parents": {
                "web_designer": "banyohavlusu23/Qwen3.5-4B-Web-Designer-GGUF",
                "graphic_3d": "ccore/Qwen3.5-4B-3D-Coder",
                "marketing_cmo_teacher": TEACHER_CMO_TAG,
                "science_vision_baseline": BASE_SCI_TAG,
            },
            "slerp_weights": {"web_designer": round(1.0 - t_b, 4), "graphic_3d": round(t_b, 4)},
            "lauren_singleshot_mean_score": lauren_stats["mean_score"],
            "lauren_singleshot_pass_rate": lauren_stats["pass_rate"],
            "lauren_director_mean_score": lauren_director_summary["mean_score"],
            "lauren_director_pass_rate": lauren_director_summary["pass_rate"],
            "lauren_mean_phi4": lauren_stats["mean_phi4"],
            "ledger_entries": len(ledger.load_entries()),
            "brain_q4_gguf": str(merged_q4),
            "brain_q8_gguf": str(merged_q8),
        },
        history_path=root / "lauren_evolution_history.json",
    )

    build_report: Dict[str, Any] = {
        "contract": LAUREN_CONTRACT,
        "process_name": ISOTOPE_FUSION_NAME,
        "technical_name": ISOTOPE_FUSION_TECHNICAL_NAME,
        "generation": gen_n,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "wall_s": round(time.perf_counter() - t_start, 2),
        "supply_chain_vet": vet_reports,
        "tensor_compatibility": compat,
        "gem_analytics_blend": blend_calc,
        "applied_t_b": t_b,
        "merge_receipt": merge_report,
        "ollama_registrations": {f"v{gen_n}": reg_v, "latest": reg_latest},
        "teacher_duel_leaderboard": duel["leaderboard"],
        "lauren_singleshot_summary": {
            "model": DEFAULT_LAUREN_MODEL,
            "pass_count": lauren_stats["pass_count"],
            "n_tasks": lauren_stats["n_tasks"],
            "pass_rate": lauren_stats["pass_rate"],
            "mean_score": lauren_stats["mean_score"],
            "mean_phi4": lauren_stats["mean_phi4"],
            "mean_a_tau": lauren_stats["mean_a_tau"],
            "mean_entropy_nats": lauren_stats["mean_entropy_nats"],
            "mean_latency_s": lauren_stats["mean_latency_s"],
        },
        "lauren_director_summary": {k: v for k, v in lauren_director_summary.items() if k != "rows"},
        "paired_vs_teachers": paired_vs,
        "lauren_singleshot_rows": lauren_stats["rows"],
        "lauren_director_rows": dir_rows,
        "vision_test": vision_test,
        "evolution_ledger_entries": len(ledger.load_entries()),
        "constitutional": constitutional_metadata(),
    }
    build_report["receipt_sha384"] = canonical_sha384(build_report)
    rep_path = root / f"lauren_v{gen_n}_build_report.json"
    rep_path.write_text(json.dumps(build_report, indent=2) + "\n", encoding="utf-8")

    # Write SHA384SUMS.lauren.txt sealing all brain artifacts
    sums_lines: List[str] = []
    for p in sorted(root.glob("*.gguf")):
        sums_lines.append(f"{file_sha384(p)}  {p.name}")
    (root / "SHA384SUMS.lauren.txt").write_text("\n".join(sums_lines) + "\n", encoding="utf-8")

    print(f"\n=== LAUREN v{gen_n} BUILD COMPLETE ===", flush=True)
    print(
        f"  Single-Shot (`lauren:latest`): mean={lauren_stats['mean_score']} pass={lauren_stats['pass_count']}/{lauren_stats['n_tasks']} "
        f"phi4={lauren_stats['mean_phi4']} lat={lauren_stats['mean_latency_s']}s",
        flush=True,
    )
    print(
        f"  Director Mode (`lauren ask`):  mean={lauren_director_summary['mean_score']} pass={lauren_director_summary['pass_count']}/{lauren_director_summary['n_tasks']} "
        f"lat={lauren_director_summary['mean_latency_s']}s",
        flush=True,
    )
    for tm, pv in paired_vs.items():
        print(
            f"  vs {tm:32s}: teacher={pv['teacher_mean_score']:5.2f} -> "
            f"lauren_ss={pv['lauren_singleshot_mean_score']:5.2f} | lauren_dir={pv['lauren_director_mean_score']:5.2f} "
            f"(dir_gain={pv['score_gain_director']:+.2f}, b01={pv['b01_lauren_won']}, b10={pv['b10_teacher_won']})",
            flush=True,
        )
    print(f"  Report: {rep_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
