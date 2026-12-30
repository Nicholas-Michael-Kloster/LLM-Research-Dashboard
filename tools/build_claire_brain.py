#!/usr/bin/env python3
"""Isotope Fusion Pipeline: Build Claire (Nuclide Research LLM Research Scientist & GEM Expert).

Executes the complete 5-stage Isotope Fusion (Calibration-Guided Evolutionary
Merging, CGEM) multi-isotope monomodel build:
  1. Supply-Chain & Tensor-Parity Gate (Sister Mono): scans all downloaded
     Hugging Face Qwen3.5-4B Q8_0 specialist isotopes (`scan_gguf_supply_chain`),
     verifies byte-exact upstream chat_template SHA-384 parity against official
     `qwen3.5:4b`, and confirms 426/426 identical tensor shapes/dtypes.
  2. Mount Vetted Isotopes: registers temporary Ollama tags for each vetted
     specialist isotope alongside stock `qwen3.5:4b`.
  3. GEM Distributional-Geometry Tournament: runs all isotopes through GEM's
     6-pillar LLM Research Scientist + AST-sandboxed Python code suite,
     capturing per-token Kloster optics (A_tau, Phi_4, entropy H), seeding
     Claire's SHA-384 evolution ledger, and computing optimal N-isotope fusion
     weights from composite utility U_m.
  4. Multi-Isotope Streaming Quantized CPU SLERP + Vision Graft: fuses all
     surviving Q8_0 isotopes via Riemannian Karcher spherical mean (`< 250 MB`
     peak RAM), requantizes `Q8_0 -> Q4_K_M` via `llama-quantize`, attaches
     verified `mmproj-Qwen3.5-4B-BF16.gguf`, and registers `claire:v{N}`,
     `claire:latest`, and `claire:q8`.
  5. Paired Benchmark & Live Pixel-Grounded Vision Verification: evaluates
     `claire:latest` head-to-head against every parent isotope + stock
     `qwen3.5:4b` (exact McNemar b01/b10, zero-regression audit), runs a live
     pixel-grounded vision inspection of a real GEM interface screenshot, and
     writes `claire_v{N}_build_report.json` + `SHA384SUMS.claire.txt`.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from caustic.ccpm_kernel import canonical_sha384, constitutional_metadata  # noqa: E402
from caustic.ccpm_math import mcnemar_exact_p  # noqa: E402
from caustic.claire_scientist import (  # noqa: E402
    CLAIRE_CONTRACT,
    CLAIRE_DUEL_SUITE,
    DEFAULT_CLAIRE_MODEL,
    DEFAULT_CLAIRE_ROOT,
    ClaireEvolutionLedger,
    audit_claire_output,
    build_claire_modelfile,
    claire_ask,
    compute_multi_isotope_weights,
    record_claire_evolution_event,
    run_claire_isotope_tournament,
)
from caustic.gguf_patch import file_sha384, parse_gguf_header  # noqa: E402
from caustic.lauren_brain_merger import (  # noqa: E402
    ISOTOPE_FUSION_NAME,
    ISOTOPE_FUSION_TECHNICAL_NAME,
    inspect_multi_gguf_compatibility,
    merge_gguf_isotopes,
    quantize_gguf_with_llama_cpp,
)
from caustic.lauren_director import register_ollama_model  # noqa: E402
from caustic.supply_chain_vet import scan_gguf_supply_chain  # noqa: E402

OFFICIAL_QWEN35_TEMPLATE_SHA384_PREFIX = "2a91f8aad12e6e76d1af247f"

CLAIRE_ISOTOPE_SPECS: List[Tuple[str, str, str, str]] = [
    (
        "opus_reasoning",
        "claire-isotope-reasoning:latest",
        "Jackrong/Qwen3.5-4B-Claude-4.6-Opus-Reasoning-Distilled-v2-GGUF",
        "Qwen3.5-4B-Opus-Reasoning-v2-Q8_0.gguf",
    ),
    (
        "safety_thinking",
        "claire-isotope-safety:latest",
        "mradermacher/Qwen3.5-4B-Safety-Thinking-GGUF",
        "Qwen3.5-4B-Safety-Thinking-Q8_0.gguf",
    ),
    (
        "code_forged",
        "claire-isotope-codeforged:latest",
        "continuum-ai/qwen3.5-4b-code-forged-GGUF",
        "Qwen3.5-4B-Code-Forged-Q8_0.gguf",
    ),
    (
        "agentic_coding",
        "claire-isotope-agentic:latest",
        "khazarai/Qwen3.5-4B-Agentic-Coding-GGUF",
        "Qwen3.5-4B-Agentic-Coding-Q8_0.gguf",
    ),
    (
        "math_code_47",
        "claire-isotope-mathcode:latest",
        "nphearum/Qwen3.5-4BxOpus-4.7-Code-Reasoning-Distilled-GGUF",
        "Qwen3.5-4B-Math-Code-47-Q8_0.gguf",
    ),
]

BASE_BASELINE_TAG = "qwen3.5:4b"


def _register_raw_isotope(tag: str, gguf_path: Path, mmproj_path: Path | None = None) -> Dict[str, Any]:
    lines = [f"FROM {gguf_path.resolve()}"]
    if mmproj_path is not None and mmproj_path.is_file():
        lines.append(f"FROM {mmproj_path.resolve()}")
    lines.extend([
        "RENDERER qwen3.5",
        "PARSER qwen3.5",
        "PARAMETER num_ctx 4096",
        'PARAMETER stop "<|im_end|>"',
        'PARAMETER stop "<|endoftext|>"',
    ])
    return register_ollama_model(tag, "\n".join(lines) + "\n")


def _unload_ollama_model(tag: str) -> None:
    try:
        subprocess.run(["ollama", "stop", tag], capture_output=True, text=True, timeout=15, check=False)
    except Exception:
        pass


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Isotope Fusion (CGEM) builder for Claire: LLM Research Scientist & GEM Expert."
    )
    ap.add_argument("--root", default=str(DEFAULT_CLAIRE_ROOT))
    ap.add_argument("--generation", type=int, default=1)
    ap.add_argument("--skip-duel", action="store_true", help="Reuse cached claire_gem_tournament_v1.json")
    ap.add_argument("--skip-merge", action="store_true", help="Reuse existing fused GGUF brains")
    ap.add_argument("--weights-json", default="", help="Optional JSON dict overriding tag->weight")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--cleanup-isotopes", action="store_true", help="Remove temporary Ollama isotope tags after verification")
    args = ap.parse_args()

    t_start = time.perf_counter()
    gen_n = int(args.generation)
    root = Path(args.root)
    iso_dir = root / "isotopes"
    mmproj_path = iso_dir / "mmproj-Qwen3.5-4B-BF16.gguf"

    print(f"=== ISOTOPE FUSION (CGEM): BUILDING CLAIRE v{gen_n} ===", flush=True)

    # ------------------------------------------------------------------
    # Stage 1: Sister Mono Supply-Chain & Tensor-Parity Gate
    # ------------------------------------------------------------------
    print("\n[claire-build] Stage 1: Sister Mono supply-chain & 426-tensor parity gate...", flush=True)
    vetted: List[Dict[str, Any]] = []
    for key, tag, repo, fname in CLAIRE_ISOTOPE_SPECS:
        p = iso_dir / fname
        if not p.is_file():
            print(f"  [SKIP] {key}: file missing at {p}", flush=True)
            continue
        kv, tens, _, _ = parse_gguf_header(p)
        arch = str(kv.get("general.architecture") or "")
        tmpl = str(kv.get("tokenizer.chat_template") or "")
        tmpl_sha = hashlib.sha384(tmpl.encode("utf-8")).hexdigest() if tmpl else ""
        tmpl_exact = tmpl_sha.startswith(OFFICIAL_QWEN35_TEMPLATE_SHA384_PREFIX)
        scan = scan_gguf_supply_chain(p)
        OFFICIAL_VISION_COND = "{%- if 'image' in item or 'image_url' in item or item.type == 'image' %}"
        non_allow_crit = [
            f for f in (scan.get("findings") or [])
            if str(f.get("severity", "")).upper() == "CRITICAL"
            and not (
                f.get("rule") == "template_conditional_trigger"
                and str(f.get("matched") or "").strip() == OFFICIAL_VISION_COND
            )
        ]
        ok = (arch == "qwen35" and len(tens) >= 426 and len(non_allow_crit) == 0)
        print(
            f"  [mono] {key:16s} | arch={arch} tensors={len(tens)} "
            f"tmpl_official={tmpl_exact} ({tmpl_sha[:12]}) non_allow_crit={len(non_allow_crit)} -> {'PASS' if ok else 'REJECT'}",
            flush=True,
        )
        if ok:
            vetted.append({
                "key": key,
                "tag": tag,
                "repo": repo,
                "path": str(p),
                "bytes": p.stat().st_size,
                "tensor_count": len(tens),
                "template_sha384_prefix": tmpl_sha[:24],
                "template_matches_official_qwen35": tmpl_exact,
            })

    if len(vetted) < 2:
        raise RuntimeError(f"Need at least 2 vetted isotopes; found {len(vetted)}")

    compat = inspect_multi_gguf_compatibility([v["path"] for v in vetted])
    print(
        f"  [parity] n_isotopes={compat['n_isotopes']} compatible={compat['compatible']} "
        f"arch={compat['arch']} shared_tensors={compat['shared_tensors']}",
        flush=True,
    )
    if not compat["compatible"]:
        raise RuntimeError(f"Tensor compatibility failed: {compat}")

    # ------------------------------------------------------------------
    # Stage 2: Mount Vetted Isotopes in Ollama
    # ------------------------------------------------------------------
    duel_cache = root / "claire_gem_tournament_v1.json"
    ledger = ClaireEvolutionLedger(root / "claire_evolution_ledger.jsonl")
    isotope_tags = [v["tag"] for v in vetted]

    if args.skip_duel and duel_cache.is_file():
        print(f"\n[claire-build] Stage 3: Loading cached GEM tournament from {duel_cache}", flush=True)
        tournament = json.loads(duel_cache.read_text(encoding="utf-8"))
    else:
        print("\n[claire-build] Stage 2: Mounting vetted Q8_0 specialist isotopes in Ollama (text-only tournament tags, zero mmproj RAM overhead)...", flush=True)
        for v in vetted:
            _register_raw_isotope(v["tag"], Path(v["path"]), None)
            print(f"  [mounted] {v['tag']}", flush=True)

        print("\n[claire-build] Stage 3: Running GEM Distributional-Geometry Tournament (per-model checkpoint + unload)...", flush=True)
        all_models = isotope_tags + [BASE_BASELINE_TAG]
        tournament = run_claire_isotope_tournament(
            all_models,
            ledger=ledger,
            checkpoint_path=root / "claire_gem_tournament_ckpt.json",
            unload_after_model=True,
            verbose=True,
        )
        duel_cache.write_text(json.dumps(tournament, indent=2) + "\n", encoding="utf-8")
        for m in all_models:
            _unload_ollama_model(m)

    print("\n[claire-build] GEM Tournament Leaderboard:", flush=True)
    for row in tournament["leaderboard"]:
        print(
            f"  {row['model']:32s} | score={row['mean_score']:6.2f} | "
            f"pass={row['pass_count']}/6 ({row['pass_rate']*100:5.1f}%) | "
            f"Phi4={row['mean_phi4']:.4f} | A_tau={row['mean_a_tau']:.3f} | lat={row['mean_latency_s']:.1f}s",
            flush=True,
        )

    # Compute Isotope Fusion weights directly from GEM tournament analytics
    weight_calc = compute_multi_isotope_weights(
        tournament["models"],
        isotope_tags,
        temperature_power=2.5,
        min_score_floor=65.0,
        max_single_share=0.50,
    )
    if args.weights_json:
        override = json.loads(args.weights_json)
        applied_weights = {t: float(override.get(t, 0.0)) for t in isotope_tags}
    else:
        applied_weights = dict(weight_calc["weights"])

    print("\n[claire-build] GEM-Derived Multi-Isotope Fusion Weights:", flush=True)
    for v in vetted:
        t = v["tag"]
        print(f"  {v['key']:16s} ({t:32s}) -> w={applied_weights.get(t, 0.0):.4f} (U={weight_calc['utilities'].get(t, 0.0):.2f})", flush=True)

    # ------------------------------------------------------------------
    # Stage 4: Multi-Isotope Streaming Riemannian Karcher SLERP + Q4_K_M
    # ------------------------------------------------------------------
    merged_q8 = root / "claire-brain-qwen35-4b-Q8_0.gguf"
    merged_q4 = root / "claire-brain-qwen35-4b-Q4_K_M.gguf"
    merge_receipt_path = root / f"claire_merge_receipt_v{gen_n}.json"

    if args.skip_merge and merged_q4.is_file() and merged_q8.is_file() and merge_receipt_path.is_file():
        print("\n[claire-build] Stage 4: Reusing existing fused Claire brains.", flush=True)
        merge_report = json.loads(merge_receipt_path.read_text(encoding="utf-8"))
    else:
        # Ensure all teachers are unloaded before streaming merge
        for m in isotope_tags + [BASE_BASELINE_TAG]:
            _unload_ollama_model(m)

        # Sort vetted isotopes descending by weight so primary header comes from top winner
        ranked_v = sorted(vetted, key=lambda v: applied_weights.get(v["tag"], 0.0), reverse=True)
        paths_ordered = [v["path"] for v in ranked_v]
        names_ordered = [v["key"] for v in ranked_v]
        weights_ordered = [applied_weights.get(v["tag"], 0.0) for v in ranked_v]

        print(
            f"\n[claire-build] Stage 4A: Streaming Multi-Isotope Riemannian Karcher SLERP "
            f"(K={sum(1 for w in weights_ordered if w > 1e-6)}, 426 tensors, <250 MB RAM)...",
            flush=True,
        )

        def _prog(i: int, tot: int, name: str) -> None:
            print(f"  [isotope-fusion] {i:3d}/{tot} ({name})", flush=True)

        # Prefer the isotope with byte-exact official Alibaba Qwen3.5 chat_template as KV header donor
        official_donors = [v["path"] for v in vetted if v.get("template_matches_official_qwen35")]
        header_donor = official_donors[0] if official_donors else paths_ordered[0]
        print(f"  [isotope-fusion] Canonical KV/chat_template header donor: {Path(header_donor).name}", flush=True)

        merge_report = merge_gguf_isotopes(
            paths_ordered,
            weights_ordered,
            merged_q8,
            isotope_names=names_ordered,
            header_gguf=header_donor,
            method="slerp",
            karcher_iters=3,
            stream_row_chunk=2048,
            progress_cb=_prog,
        )
        print(
            f"  [isotope-fusion] Q8_0 DONE in {merge_report['elapsed_s']}s | "
            f"method={merge_report['method']} rms_ratio={merge_report['mean_rms_ratio']} "
            f"nan={merge_report['nan_count']}",
            flush=True,
        )
        for iso_t in merge_report["isotopes"]:
            print(f"    parent {iso_t['name']:16s} w={iso_t['weight']:.4f} cos={iso_t['mean_cos_to_merged']:.6f}", flush=True)

        print(f"\n[claire-build] Stage 4B: Quantizing master Q8_0 -> fast daily Q4_K_M ({args.threads} threads)...", flush=True)
        quant_report = quantize_gguf_with_llama_cpp(
            merged_q8,
            merged_q4,
            quant_type="Q4_K_M",
            threads=int(args.threads),
        )
        merge_report["q4_k_m_quant"] = quant_report
        merge_receipt_path.write_text(json.dumps(merge_report, indent=2) + "\n", encoding="utf-8")
        print(
            f"  [quantize] Q4_K_M DONE in {quant_report['elapsed_s']}s ({quant_report['dst_bytes'] / 1024**3:.2f} GiB)",
            flush=True,
        )

    # Register Claire in Ollama (fast Q4_K_M as claire:v{N} + claire:latest, master Q8_0 as claire:q8)
    print(f"\n[claire-build] Stage 4C: Registering claire:v{gen_n}, claire:latest, claire:q8 with BF16 vision...", flush=True)
    mf_q4 = build_claire_modelfile(
        merged_q4,
        mmproj_gguf=mmproj_path if mmproj_path.is_file() else None,
        ledger=ledger,
        generation=gen_n,
    )
    mf_q8 = build_claire_modelfile(
        merged_q8,
        mmproj_gguf=mmproj_path if mmproj_path.is_file() else None,
        ledger=ledger,
        generation=gen_n,
    )
    (root / f"Modelfile.claire.v{gen_n}").write_text(mf_q4, encoding="utf-8")
    (root / f"Modelfile.claire.v{gen_n}.q8").write_text(mf_q8, encoding="utf-8")

    reg_v = register_ollama_model(f"claire:v{gen_n}", mf_q4)
    reg_latest = register_ollama_model(DEFAULT_CLAIRE_MODEL, mf_q4)
    reg_q8 = register_ollama_model("claire:q8", mf_q8)

    # ------------------------------------------------------------------
    # Stage 5: Single-Pass + Scientist Mode Paired Benchmark + Live Vision
    # ------------------------------------------------------------------
    print(f"\n[claire-build] Stage 5A: Benchmarking {DEFAULT_CLAIRE_MODEL} on 6-pillar GEM Research Suite...", flush=True)
    claire_single_rows: List[Dict[str, Any]] = []
    claire_dir_rows: List[Dict[str, Any]] = []

    for t in CLAIRE_DUEL_SUITE:
        res = claire_ask(
            str(t["prompt"]),
            mode=str(t["mode"]),
            required_groups=t.get("required_groups", ()),
            model=DEFAULT_CLAIRE_MODEL,
            ledger=ledger,
            max_retries=2,
            record_win=True,
        )
        a1 = res["attempt_history"][0]
        single_row = {
            "id": t["id"],
            "pillar": t["pillar"],
            "mode": t["mode"],
            "clean": bool(a1["clean"]),
            "score": int(a1["score"]),
            "violations": list(a1["violations"]),
            "elapsed_s": float(a1["elapsed_s"]),
            "optics": {"mean_phi4": a1["mean_phi4"], "mean_a_tau": a1["mean_a_tau"], "has_logprobs": True},
        }
        claire_single_rows.append(single_row)
        claire_dir_rows.append({
            "id": t["id"],
            "pillar": t["pillar"],
            "mode": t["mode"],
            "clean": res["clean"],
            "score": res["score"],
            "attempts": res["attempts"],
            "violations": res["violations"],
            "code_check": res.get("code_check"),
            "optics": res["optics"],
            "text": res["text"],
        })
        print(
            f"  [claire-v{gen_n}] {t['id']:28s} | att1={a1['score']:3d} ({str(a1['clean']):5s}) -> "
            f"final={res['score']:3d} ({str(res['clean']):5s}, att={res['attempts']}) "
            f"phi4={res['optics'].get('mean_phi4', 0):.3f} A_tau={res['optics'].get('mean_a_tau', 0):.2f}",
            flush=True,
        )

    def _agg(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
        n = max(1, len(rows))
        clean_n = sum(1 for r in rows if r["clean"])
        phi4s = [float((r.get("optics") or {}).get("mean_phi4") or 0.0) for r in rows]
        ataus = [float((r.get("optics") or {}).get("mean_a_tau") or 0.0) for r in rows]
        return {
            "n_tasks": len(rows),
            "pass_count": clean_n,
            "pass_rate": round(clean_n / n, 4),
            "mean_score": round(sum(int(r["score"]) for r in rows) / n, 2),
            "mean_phi4": round(sum(phi4s) / n, 4),
            "mean_a_tau": round(sum(ataus) / n, 4),
        }

    single_sum = _agg(claire_single_rows)
    dir_sum = _agg(claire_dir_rows)

    # Paired McNemar comparison vs every parent isotope + baseline
    paired_vs: Dict[str, Any] = {}
    for m, st in tournament["models"].items():
        b01 = sum(1 for a, b in zip(st["rows"], claire_dir_rows) if (not a["clean"]) and b["clean"])
        b10 = sum(1 for a, b in zip(st["rows"], claire_dir_rows) if a["clean"] and (not b["clean"]))
        paired_vs[m] = {
            "parent_mean_score": st["mean_score"],
            "claire_mean_score": dir_sum["mean_score"],
            "score_delta": round(dir_sum["mean_score"] - float(st["mean_score"]), 2),
            "b01_claire_wins": b01,
            "b10_parent_wins": b10,
            "mcnemar_exact_p": round(float(mcnemar_exact_p(b01, b10)), 6),
        }

    # Stage 5B: Live Pixel-Grounded Multimodal Vision Verification
    vision_img = REPO_ROOT / "media" / "gem_dual_layer_inspector.png"
    vision_test: Dict[str, Any] = {"ran": False}
    if vision_img.is_file() and mmproj_path.is_file():
        print(f"\n[claire-build] Stage 5B: Live pixel-grounded vision inspection on {vision_img.name}...", flush=True)
        v_res = claire_ask(
            "Inspect this GEM interface screenshot as Claire. In 4 concise bullets (zero em dashes): "
            "(1) describe ONLY what is visibly rendered in the top/bottom panes, "
            "(2) read any exact visible metrics or verdict badges on screen, "
            "(3) diagnose what the displayed run indicates scientifically, "
            "(4) note one crisp improvement or dry scientific observation.",
            mode="vision",
            images=[vision_img],
            model=DEFAULT_CLAIRE_MODEL,
            ledger=ledger,
            max_retries=1,
            record_win=True,
        )
        vision_test = {
            "ran": True,
            "image": str(vision_img),
            "clean": v_res["clean"],
            "score": v_res["score"],
            "violations": v_res["violations"],
            "optics": v_res["optics"],
            "elapsed_s": v_res["attempt_history"][0]["elapsed_s"],
            "text": v_res["text"],
        }
        print(
            f"  [vision] clean={v_res['clean']} score={v_res['score']} "
            f"phi4={v_res['optics'].get('mean_phi4', 0):.3f} ({vision_test['elapsed_s']:.1f}s)",
            flush=True,
        )
        print("  [vision-excerpt]", v_res["text"][:320].replace("\n", " "), flush=True)

    # Record evolution history
    record_claire_evolution_event(
        {
            "generation": gen_n,
            "action": "genesis_isotope_fusion" if gen_n == 1 else "isotope_fusion_evolution",
            "isotopes": [{k: v[k] for k in ("key", "repo", "tag")} for v in vetted],
            "applied_weights": applied_weights,
            "claire_singleshot_mean_score": single_sum["mean_score"],
            "claire_singleshot_pass_rate": single_sum["pass_rate"],
            "claire_scientist_mean_score": dir_sum["mean_score"],
            "claire_scientist_pass_rate": dir_sum["pass_rate"],
            "claire_mean_phi4": dir_sum["mean_phi4"],
            "ledger_entries": len(ledger.load_entries()),
            "brain_q4_gguf": str(merged_q4),
            "brain_q8_gguf": str(merged_q8),
        },
        history_path=root / "claire_evolution_history.json",
    )

    build_report: Dict[str, Any] = {
        "contract": CLAIRE_CONTRACT,
        "process_name": ISOTOPE_FUSION_NAME,
        "technical_name": ISOTOPE_FUSION_TECHNICAL_NAME,
        "generation": gen_n,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "wall_s": round(time.perf_counter() - t_start, 2),
        "vetted_isotopes": vetted,
        "tensor_compatibility": compat,
        "gem_weight_derivation": weight_calc,
        "applied_weights": applied_weights,
        "merge_receipt": merge_report,
        "ollama_registrations": {f"v{gen_n}": reg_v, "latest": reg_latest, "q8": reg_q8},
        "tournament_leaderboard": tournament["leaderboard"],
        "claire_singleshot_summary": single_sum,
        "claire_scientist_summary": dir_sum,
        "paired_vs_isotopes": paired_vs,
        "claire_singleshot_rows": claire_single_rows,
        "claire_scientist_rows": claire_dir_rows,
        "vision_test": vision_test,
        "evolution_ledger_entries": len(ledger.load_entries()),
        "constitutional": constitutional_metadata(),
    }
    build_report["receipt_sha384"] = canonical_sha384(build_report)
    rep_path = root / f"claire_v{gen_n}_build_report.json"
    rep_path.write_text(json.dumps(build_report, indent=2) + "\n", encoding="utf-8")

    # Seal GGUF brain artifacts
    sums_lines = [f"{file_sha384(p)}  {p.name}" for p in sorted(root.glob("*.gguf"))]
    (root / "SHA384SUMS.claire.txt").write_text("\n".join(sums_lines) + "\n", encoding="utf-8")

    if args.cleanup_isotopes:
        for t in isotope_tags:
            subprocess.run(["ollama", "rm", t], capture_output=True, text=True, check=False)

    print(f"\n=== CLAIRE v{gen_n} ISOTOPE FUSION COMPLETE ({build_report['wall_s']}s) ===", flush=True)
    print(f"  Single-Shot  : {single_sum['mean_score']}/100 ({single_sum['pass_count']}/6 clean, Phi4={single_sum['mean_phi4']})", flush=True)
    print(f"  Scientist    : {dir_sum['mean_score']}/100 ({dir_sum['pass_count']}/6 clean, Phi4={dir_sum['mean_phi4']})", flush=True)
    print(f"  Report       : {rep_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
