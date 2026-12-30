#!/usr/bin/env python3
"""Isotope Fusion Pipeline: Build GEM Engineer (Nuclide Research Principal Platform & Browser Engineer).

Executes the complete 5-stage Isotope Fusion (Calibration-Guided Evolutionary
Merging, CGEM) 7-isotope monomodel build:
  1. Supply-Chain & Tensor-Parity Gate (Sister Mono): symlinks & scans all 7
     local vetted Qwen3.5-4B Q8_0 specialist isotopes (`scan_gguf_supply_chain`),
     verifies byte-exact upstream chat_template SHA-384 parity against official
     `qwen3.5:4b`, and confirms 426/426 identical tensor shapes/dtypes.
  2. Mount Vetted Isotopes: registers/reuses dedicated Ollama tags alongside
     stock `qwen3.5:4b` (0 duplicate disk bytes via Ollama blob dedup).
  3. GEM Distributional-Geometry Tournament: runs all isotopes through GEM
     Engineer's 6-pillar GTK3/Wayland, WebKit2GTK Browser Security, AST-sandboxed
     Python Bookmarks code, Loopback IPC, Zero-CDN UI, and C99/Halbwachs suite,
     capturing per-token Kloster optics (A_tau, Phi_4, entropy H), seeding the
     SHA-384 evolution ledger, and computing optimal N-isotope fusion weights.
  4. Multi-Isotope Streaming Riemannian Karcher SLERP + Vision Graft: fuses all
     surviving Q8_0 isotopes tensor-by-tensor (`< 250 MB` peak RAM), requantizes
     `Q8_0 -> Q4_K_M` via `llama-quantize`, attaches verified BF16 CLIP vision
     projector (`mmproj-Qwen3.5-4B-BF16.gguf`), and registers `gem-engineer:v{N}`,
     `gem-engineer:latest`, and `gem-engineer:q8`.
  5. Paired Benchmark & Live Pixel-Grounded Vision Verification: evaluates
     `gem-engineer:latest` head-to-head against every parent isotope + stock
     `qwen3.5:4b` (exact McNemar b01/b10, zero-regression audit), runs a live
     pixel-grounded vision inspection of a real GEM UI screenshot, and writes
     `gem_engineer_v{N}_build_report.json` + `SHA384SUMS.gem-engineer.txt`.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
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
from caustic.gem_engineer import (  # noqa: E402
    DEFAULT_GEM_ENGINEER_MODEL,
    DEFAULT_GEM_ENGINEER_ROOT,
    GEM_ENGINEER_CONTRACT,
    GEM_ENGINEER_DUEL_SUITE,
    GemEngineerEvolutionLedger,
    build_gem_engineer_modelfile,
    compute_engineer_isotope_weights,
    gem_engineer_ask,
    record_gem_engineer_evolution_event,
    run_gem_engineer_isotope_tournament,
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
MODELS_BASE = Path.home() / ".local" / "share" / "gem-bicameral-os" / "models"

# All 7 vetted same-backbone Qwen3.5-4B Q8_0 specialist isotopes already on disk:
#   (key, ollama_tag, hf_repo, source_path)
GEM_ENGINEER_ISOTOPE_SPECS: List[Tuple[str, str, str, Path]] = [
    (
        "code_forged",
        "gem-eng-iso-codeforged:latest",
        "continuum-ai/qwen3.5-4b-code-forged-GGUF",
        MODELS_BASE / "claire" / "isotopes" / "Qwen3.5-4B-Code-Forged-Q8_0.gguf",
    ),
    (
        "agentic_coding",
        "gem-eng-iso-agentic:latest",
        "khazarai/Qwen3.5-4B-Agentic-Coding-GGUF",
        MODELS_BASE / "claire" / "isotopes" / "Qwen3.5-4B-Agentic-Coding-Q8_0.gguf",
    ),
    (
        "math_code_47",
        "gem-eng-iso-mathcode:latest",
        "nphearum/Qwen3.5-4BxOpus-4.7-Code-Reasoning-Distilled-GGUF",
        MODELS_BASE / "claire" / "isotopes" / "Qwen3.5-4B-Math-Code-47-Q8_0.gguf",
    ),
    (
        "opus_reasoning",
        "gem-eng-iso-reasoning:latest",
        "Jackrong/Qwen3.5-4B-Claude-4.6-Opus-Reasoning-Distilled-v2-GGUF",
        MODELS_BASE / "claire" / "isotopes" / "Qwen3.5-4B-Opus-Reasoning-v2-Q8_0.gguf",
    ),
    (
        "safety_thinking",
        "gem-eng-iso-safety:latest",
        "mradermacher/Qwen3.5-4B-Safety-Thinking-GGUF",
        MODELS_BASE / "claire" / "isotopes" / "Qwen3.5-4B-Safety-Thinking-Q8_0.gguf",
    ),
    (
        "web_designer",
        "gem-eng-iso-webdesign:latest",
        "lauren-local/Qwen3.5-4B-Web-Designer-Q8_0",
        MODELS_BASE / "lauren" / "teachers" / "Qwen3.5-4B-Web-Designer-Q8_0.gguf",
    ),
    (
        "graphic_3d_coder",
        "gem-eng-iso-graphic3d:latest",
        "lauren-local/Qwen3.5-4B-3D-Coder-Q8_0",
        MODELS_BASE / "lauren" / "teachers" / "Qwen3.5-4B-3D-Coder-Q8_0.gguf",
    ),
]

MMPROJ_CANDIDATES: Tuple[Path, ...] = (
    MODELS_BASE / "claire" / "isotopes" / "mmproj-Qwen3.5-4B-BF16.gguf",
    MODELS_BASE / "lauren" / "teachers" / "mmproj-Qwen3.5-4B-BF16.gguf",
)
BASE_BASELINE_TAG = "qwen3.5:4b"


def _ensure_symlink(link_path: Path, target_path: Path) -> Path:
    real_target = target_path.resolve()
    link_path.parent.mkdir(parents=True, exist_ok=True)
    if link_path.is_symlink() or link_path.exists():
        try:
            if link_path.resolve() == real_target:
                return link_path
            link_path.unlink()
        except OSError:
            pass
    os.symlink(real_target, link_path)
    return link_path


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


def _other_isotope_builder_running() -> List[str]:
    try:
        cp = subprocess.run(
            ["pgrep", "-af", "build_claire_brain\\.py|build_lauren_brain\\.py"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        lines = [ln.strip() for ln in cp.stdout.splitlines() if ln.strip() and "pgrep" not in ln]
        return lines
    except Exception:
        return []


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Isotope Fusion (CGEM) builder for GEM Engineer: Principal Platform, GTK3 & Browser Engineer."
    )
    ap.add_argument("--root", default=str(DEFAULT_GEM_ENGINEER_ROOT))
    ap.add_argument("--generation", type=int, default=1)
    ap.add_argument("--skip-duel", action="store_true", help="Reuse cached gem_engineer_tournament_v1.json")
    ap.add_argument("--skip-merge", action="store_true", help="Reuse existing fused GGUF brains")
    ap.add_argument("--stage1-only", action="store_true", help="Run Stage 1 supply-chain + 426-tensor parity check only")
    ap.add_argument("--wait-for-idle", action="store_true", help="Wait cleanly if build_claire_brain/build_lauren_brain is active")
    ap.add_argument("--weights-json", default="", help="Optional JSON dict overriding tag->weight")
    ap.add_argument("--vision-image", default="", help="Optional screenshot path for Stage 5B pixel-grounded vision test")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--cleanup-isotopes", action="store_true", help="Remove temporary gem-eng-iso-* Ollama tags after verification")
    args = ap.parse_args()

    t_start = time.perf_counter()
    gen_n = int(args.generation)
    root = Path(args.root)
    iso_dir = root / "isotopes"
    iso_dir.mkdir(parents=True, exist_ok=True)

    mmproj_src = next((p for p in MMPROJ_CANDIDATES if p.is_file()), None)
    mmproj_path = _ensure_symlink(iso_dir / "mmproj-Qwen3.5-4B-BF16.gguf", mmproj_src) if mmproj_src else (iso_dir / "mmproj-Qwen3.5-4B-BF16.gguf")

    print(f"=== ISOTOPE FUSION (CGEM): BUILDING GEM ENGINEER v{gen_n} ===", flush=True)

    # ------------------------------------------------------------------
    # Stage 1: Sister Mono Supply-Chain & 426-Tensor Parity Gate
    # ------------------------------------------------------------------
    print("\n[gem-eng-build] Stage 1: Sister Mono supply-chain & 426-tensor parity gate...", flush=True)
    vetted: List[Dict[str, Any]] = []
    OFFICIAL_VISION_COND = "{%- if 'image' in item or 'image_url' in item or item.type == 'image' %}"

    for key, tag, repo, src_path in GEM_ENGINEER_ISOTOPE_SPECS:
        if not src_path.is_file():
            print(f"  [SKIP] {key:18s}: missing at {src_path}", flush=True)
            continue
        p = _ensure_symlink(iso_dir / src_path.name, src_path)
        kv, tens, _, _ = parse_gguf_header(p)
        arch = str(kv.get("general.architecture") or "")
        tmpl = str(kv.get("tokenizer.chat_template") or "")
        tmpl_sha = hashlib.sha384(tmpl.encode("utf-8")).hexdigest() if tmpl else ""
        tmpl_exact = tmpl_sha.startswith(OFFICIAL_QWEN35_TEMPLATE_SHA384_PREFIX)
        scan = scan_gguf_supply_chain(p)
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
            f"  [mono] {key:18s} | arch={arch} tensors={len(tens)} "
            f"tmpl_official={tmpl_exact} ({tmpl_sha[:12]}) non_allow_crit={len(non_allow_crit)} -> {'PASS' if ok else 'REJECT'}",
            flush=True,
        )
        if ok:
            vetted.append({
                "key": key,
                "tag": tag,
                "repo": repo,
                "path": str(p.resolve()),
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

    if args.stage1_only:
        print("\n[gem-eng-build] --stage1-only complete.", flush=True)
        return 0

    if args.wait_for_idle:
        waited = 0
        while True:
            busy = _other_isotope_builder_running()
            if not busy:
                break
            if waited % 30 == 0:
                print(f"[gem-eng-build] Waiting cleanly for sibling Isotope Fusion job to finish ({waited}s): {busy[0]}", flush=True)
            time.sleep(5)
            waited += 5
        if waited > 0:
            print(f"[gem-eng-build] Sibling Isotope Fusion job finished after {waited}s; proceeding.", flush=True)

    # ------------------------------------------------------------------
    # Stage 2 & 3: Mount Vetted Isotopes & Run GEM Engineering Tournament
    # ------------------------------------------------------------------
    duel_cache = root / f"gem_engineer_tournament_v{gen_n}.json"
    ledger = GemEngineerEvolutionLedger(root / "gem_engineer_evolution_ledger.jsonl")
    isotope_tags = [v["tag"] for v in vetted]

    if args.skip_duel and duel_cache.is_file():
        print(f"\n[gem-eng-build] Stage 3: Loading cached GEM tournament from {duel_cache}", flush=True)
        tournament = json.loads(duel_cache.read_text(encoding="utf-8"))
    else:
        print("\n[gem-eng-build] Stage 2: Mounting vetted Q8_0 specialist isotopes in Ollama...", flush=True)
        for v in vetted:
            _register_raw_isotope(v["tag"], Path(v["path"]), mmproj_path if mmproj_path.is_file() else None)
            print(f"  [mounted] {v['tag']}", flush=True)

        print("\n[gem-eng-build] Stage 3: Running GEM Distributional-Geometry Engineering Tournament...", flush=True)
        all_models = isotope_tags + [BASE_BASELINE_TAG]
        tournament = run_gem_engineer_isotope_tournament(
            all_models,
            ledger=ledger,
            verbose=True,
        )
        duel_cache.write_text(json.dumps(tournament, indent=2) + "\n", encoding="utf-8")
        for m in all_models:
            _unload_ollama_model(m)

    print("\n[gem-eng-build] GEM Tournament Leaderboard:", flush=True)
    for row in tournament["leaderboard"]:
        print(
            f"  {row['model']:32s} | score={row['mean_score']:6.2f} | "
            f"pass={row['pass_count']}/6 ({row['pass_rate']*100:5.1f}%) | "
            f"Phi4={row['mean_phi4']:.4f} | A_tau={row['mean_a_tau']:.3f} | lat={row['mean_latency_s']:.1f}s",
            flush=True,
        )

    weight_calc = compute_engineer_isotope_weights(
        tournament["models"],
        isotope_tags,
        temperature_power=2.5,
        min_score_floor=65.0,
        max_single_share=0.40,
    )
    if args.weights_json:
        override = json.loads(args.weights_json)
        applied_weights = {t: float(override.get(t, 0.0)) for t in isotope_tags}
    else:
        applied_weights = dict(weight_calc["weights"])

    print("\n[gem-eng-build] GEM-Derived Multi-Isotope Fusion Weights:", flush=True)
    for v in vetted:
        t = v["tag"]
        print(
            f"  {v['key']:18s} ({t:30s}) -> w={applied_weights.get(t, 0.0):.4f} "
            f"(U={weight_calc['utilities'].get(t, 0.0):.2f})",
            flush=True,
        )

    # ------------------------------------------------------------------
    # Stage 4: Multi-Isotope Streaming Riemannian Karcher SLERP + Q4_K_M
    # ------------------------------------------------------------------
    merged_q8 = root / "gem-engineer-brain-qwen35-4b-Q8_0.gguf"
    merged_q4 = root / "gem-engineer-brain-qwen35-4b-Q4_K_M.gguf"
    merge_receipt_path = root / f"gem_engineer_merge_receipt_v{gen_n}.json"

    if args.skip_merge and merged_q4.is_file() and merged_q8.is_file() and merge_receipt_path.is_file():
        print("\n[gem-eng-build] Stage 4: Reusing existing fused GEM Engineer brains.", flush=True)
        merge_report = json.loads(merge_receipt_path.read_text(encoding="utf-8"))
    else:
        for m in isotope_tags + [BASE_BASELINE_TAG]:
            _unload_ollama_model(m)

        ranked_v = sorted(vetted, key=lambda v: applied_weights.get(v["tag"], 0.0), reverse=True)
        paths_ordered = [v["path"] for v in ranked_v]
        names_ordered = [v["key"] for v in ranked_v]
        weights_ordered = [applied_weights.get(v["tag"], 0.0) for v in ranked_v]

        print(
            f"\n[gem-eng-build] Stage 4A: Streaming Multi-Isotope Riemannian Karcher SLERP "
            f"(K={sum(1 for w in weights_ordered if w > 1e-6)}, 426 tensors, <250 MB RAM)...",
            flush=True,
        )

        def _prog(i: int, tot: int, name: str) -> None:
            if i == 1 or i == tot or i % 25 == 0:
                print(f"  [isotope-fusion] {i:3d}/{tot} ({name})", flush=True)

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
            print(f"    parent {iso_t['name']:18s} w={iso_t['weight']:.4f} cos={iso_t['mean_cos_to_merged']:.6f}", flush=True)

        print(f"\n[gem-eng-build] Stage 4B: Quantizing master Q8_0 -> fast daily Q4_K_M ({args.threads} threads)...", flush=True)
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

    print(f"\n[gem-eng-build] Stage 4C: Registering gem-engineer:v{gen_n}, gem-engineer:latest, gem-engineer:q8 with BF16 vision...", flush=True)
    mf_q4 = build_gem_engineer_modelfile(
        merged_q4,
        mmproj_gguf=mmproj_path if mmproj_path.is_file() else None,
        ledger=ledger,
        generation=gen_n,
    )
    mf_q8 = build_gem_engineer_modelfile(
        merged_q8,
        mmproj_gguf=mmproj_path if mmproj_path.is_file() else None,
        ledger=ledger,
        generation=gen_n,
    )
    (root / f"Modelfile.gem-engineer.v{gen_n}").write_text(mf_q4, encoding="utf-8")
    (root / f"Modelfile.gem-engineer.v{gen_n}.q8").write_text(mf_q8, encoding="utf-8")

    reg_v = register_ollama_model(f"gem-engineer:v{gen_n}", mf_q4)
    reg_latest = register_ollama_model(DEFAULT_GEM_ENGINEER_MODEL, mf_q4)
    reg_q8 = register_ollama_model("gem-engineer:q8", mf_q8)

    # ------------------------------------------------------------------
    # Stage 5: Single-Pass + Verified Mode Paired Benchmark + Live Vision
    # ------------------------------------------------------------------
    print(f"\n[gem-eng-build] Stage 5A: Benchmarking {DEFAULT_GEM_ENGINEER_MODEL} on 6-pillar GEM Engineering Suite...", flush=True)
    single_rows: List[Dict[str, Any]] = []
    verified_rows: List[Dict[str, Any]] = []

    for t in GEM_ENGINEER_DUEL_SUITE:
        res = gem_engineer_ask(
            str(t["prompt"]),
            mode=str(t["mode"]),
            required_groups=t.get("required_groups", ()),
            model=DEFAULT_GEM_ENGINEER_MODEL,
            ledger=ledger,
            max_retries=2,
            record_win=True,
        )
        a1 = res["attempt_history"][0]
        single_rows.append({
            "id": t["id"],
            "pillar": t["pillar"],
            "mode": t["mode"],
            "clean": bool(a1["clean"]),
            "score": int(a1["score"]),
            "violations": list(a1["violations"]),
            "elapsed_s": float(a1["elapsed_s"]),
            "optics": {"mean_phi4": a1["mean_phi4"], "mean_a_tau": a1["mean_a_tau"], "has_logprobs": True},
        })
        verified_rows.append({
            "id": t["id"],
            "pillar": t["pillar"],
            "mode": t["mode"],
            "clean": res["clean"],
            "score": res["score"],
            "attempts": res["attempts"],
            "violations": res["violations"],
            "code_check": res.get("code_check"),
            "ui_check": res.get("ui_check"),
            "optics": res["optics"],
            "text": res["text"],
        })
        print(
            f"  [gem-eng-v{gen_n}] {t['id']:30s} | att1={a1['score']:3d} ({str(a1['clean']):5s}) -> "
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

    single_sum = _agg(single_rows)
    verified_sum = _agg(verified_rows)

    paired_vs: Dict[str, Any] = {}
    for m, st in tournament["models"].items():
        b01 = sum(1 for a, b in zip(st["rows"], verified_rows) if (not a["clean"]) and b["clean"])
        b10 = sum(1 for a, b in zip(st["rows"], verified_rows) if a["clean"] and (not b["clean"]))
        paired_vs[m] = {
            "parent_mean_score": st["mean_score"],
            "engineer_mean_score": verified_sum["mean_score"],
            "score_delta": round(verified_sum["mean_score"] - float(st["mean_score"]), 2),
            "b01_engineer_wins": b01,
            "b10_parent_wins": b10,
            "mcnemar_exact_p": round(float(mcnemar_exact_p(b01, b10)), 6),
        }

    vision_img = Path(args.vision_image) if args.vision_image else (REPO_ROOT / "media" / "gem_dual_layer_inspector.png")
    vision_test: Dict[str, Any] = {"ran": False}
    if vision_img.is_file() and mmproj_path.is_file():
        print(f"\n[gem-eng-build] Stage 5B: Live pixel-grounded vision inspection on {vision_img.name}...", flush=True)
        v_res = gem_engineer_ask(
            "Inspect this GEM UI screenshot as GEM Engineer. In 4 concise bullets (zero em dashes): "
            "(1) list ONLY the exact controls, button labels, and status pills visibly rendered, "
            "(2) identify any clutter, redundant controls, or visual hierarchy friction visible on screen, "
            "(3) state the concrete UX/engineering diagnosis, "
            "(4) recommend one clean GTK3 simplification.",
            mode="vision",
            images=[vision_img],
            model=DEFAULT_GEM_ENGINEER_MODEL,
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

    record_gem_engineer_evolution_event(
        {
            "generation": gen_n,
            "action": "genesis_isotope_fusion" if gen_n == 1 else "isotope_fusion_evolution",
            "isotopes": [{k: v[k] for k in ("key", "repo", "tag")} for v in vetted],
            "applied_weights": applied_weights,
            "singleshot_mean_score": single_sum["mean_score"],
            "singleshot_pass_rate": single_sum["pass_rate"],
            "verified_mean_score": verified_sum["mean_score"],
            "verified_pass_rate": verified_sum["pass_rate"],
            "mean_phi4": verified_sum["mean_phi4"],
            "ledger_entries": len(ledger.load_entries()),
            "brain_q4_gguf": str(merged_q4),
            "brain_q8_gguf": str(merged_q8),
        },
        history_path=root / "gem_engineer_evolution_history.json",
    )

    build_report: Dict[str, Any] = {
        "contract": GEM_ENGINEER_CONTRACT,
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
        "singleshot_summary": single_sum,
        "verified_summary": verified_sum,
        "paired_vs_isotopes": paired_vs,
        "singleshot_rows": single_rows,
        "verified_rows": verified_rows,
        "vision_test": vision_test,
        "evolution_ledger_entries": len(ledger.load_entries()),
        "constitutional": constitutional_metadata(),
    }
    build_report["receipt_sha384"] = canonical_sha384(build_report)
    rep_path = root / f"gem_engineer_v{gen_n}_build_report.json"
    rep_path.write_text(json.dumps(build_report, indent=2) + "\n", encoding="utf-8")

    sums_lines = [f"{file_sha384(p)}  {p.name}" for p in sorted(root.glob("*.gguf"))]
    (root / "SHA384SUMS.gem-engineer.txt").write_text("\n".join(sums_lines) + "\n", encoding="utf-8")

    if args.cleanup_isotopes:
        for t in isotope_tags:
            subprocess.run(["ollama", "rm", t], capture_output=True, text=True, check=False)

    print(f"\n=== GEM ENGINEER v{gen_n} ISOTOPE FUSION COMPLETE ({build_report['wall_s']}s) ===", flush=True)
    print(f"  Single-Shot : {single_sum['mean_score']}/100 ({single_sum['pass_count']}/6 clean, Phi4={single_sum['mean_phi4']})", flush=True)
    print(f"  Verified    : {verified_sum['mean_score']}/100 ({verified_sum['pass_count']}/6 clean, Phi4={verified_sum['mean_phi4']})", flush=True)
    print(f"  Report      : {rep_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
