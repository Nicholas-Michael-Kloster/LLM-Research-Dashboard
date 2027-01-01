"""Verification suite for Binary RE Obfuscation Seismograph (`caustic.gem_re_seismograph`).

Tests real stripped x86_64 & ARM64 ELF compilation + `objdump` basic-block
extraction, structural instruction-level distributional metrics + C99 Q0.15
parity, Ollama `top_logprobs=16` response parsing, all 9 formal statistical
estimators from `caustic.gem_graph_math`, and 2x Retina Uniform Native Graphs
Obsidian Optical Studio plate rendering.
"""
from __future__ import annotations

import math
from pathlib import Path
import random

import cairo
import pytest

from caustic.gem_re_seismograph import (
    CLASS_SPECS,
    CONSTITUTIONAL_FLAGS,
    CORPUS_FUNCTION_SPECS,
    RE_SEISMOGRAPH_CONTRACT,
    analyze_disassembly_block,
    build_compiled_re_corpus,
    build_re_seismograph_messages,
    collect_re_seismograph_auroc_plate,
    collect_re_seismograph_drift_plate,
    collect_re_seismograph_obfuscation_profile_plate,
    detect_re_toolchains,
    evaluate_seismograph_cohort,
    extract_basic_blocks,
    parse_neural_logprob_response,
    parse_objdump_instructions,
    render_all_re_seismograph_plates,
)
from caustic.gem_uniform_graphs import (
    UNIFORM_GRAPH_CONTRACT,
    render_uniform_graph_surface,
    validate_uniform_graph_dataset,
)


def _sample_pixel_rgb(surf: cairo.ImageSurface, x: int, y: int) -> tuple[int, int, int]:
    stride = surf.get_stride()
    data = bytes(surf.get_data())
    off = y * stride + x * 4
    b, g, r = data[off], data[off + 1], data[off + 2]
    return (r, g, b)


def _mock_ollama_chat_response(class_probs: dict[str, float], top_letter: str) -> dict:
    """Build a realistic Ollama `/api/chat` `top_logprobs=16` response payload."""
    ordered = sorted(class_probs.items(), key=lambda kv: (-kv[1], kv[0]))
    tops = [{"token": k, "logprob": math.log(max(1e-9, v))} for k, v in ordered]
    # Pad remaining 11 tiny tail tokens up to top_logprobs=16
    for idx in range(11):
        tops.append({"token": f"t{idx}", "logprob": -14.0 - idx * 0.5})
    return {
        "message": {"role": "assistant", "content": top_letter},
        "logprobs": [{"token": top_letter, "logprob": tops[0]["logprob"], "top_logprobs": tops}],
    }


def test_real_stripped_x86_64_and_arm64_compilation_and_zero_symbol_leak(tmp_path: Path) -> None:
    tc = detect_re_toolchains()
    arches = [a for a in ("x86_64", "arm64") if tc[a]["available"]]
    assert "x86_64" in arches, "Native gcc/objdump/strip/nm/readelf toolchain required"

    corpus = build_compiled_re_corpus(work_dir=tmp_path, arches=arches)
    assert corpus["contract"] == RE_SEISMOGRAPH_CONTRACT
    assert corpus["constitutional"] == CONSTITUTIONAL_FLAGS
    assert corpus["n_blocks"] == len(CORPUS_FUNCTION_SPECS) * len(arches)
    assert corpus["n_clean"] == 8 * len(arches)
    assert corpus["n_obfuscated"] == 8 * len(arches)

    for arch in arches:
        man = corpus["elf_manifests"][arch]
        assert man["symtab_present"] is False
        assert man["functions_extracted"] == len(CORPUS_FUNCTION_SPECS)
        assert len(man["stripped_elf_sha384"]) == 96

    # Verify zero ground-truth function symbol names leak into any disassembly or prompt
    all_symbols = [spec["symbol"] for spec in CORPUS_FUNCTION_SPECS]
    for blk in corpus["blocks"]:
        assert blk["instruction_count"] >= 4
        assert blk["basic_block_count"] >= 1
        assert len(blk["disassembly_sha384"]) == 96
        for sym in all_symbols:
            assert sym not in blk["disassembly"]
        msgs = build_re_seismograph_messages(blk)
        assert len(msgs) == 2
        prompt_blob = msgs[0]["content"] + msgs[1]["content"]
        assert "\u2014" not in prompt_blob
        for sym in all_symbols:
            assert sym not in prompt_blob

    # Verify junk_sled blocks carry real junk/NOP counts and anti_disasm blocks carry real desync/undef signatures
    junk_blocks = [b for b in corpus["blocks"] if b["category"] == "junk_sled"]
    anti_blocks = [b for b in corpus["blocks"] if b["category"] == "anti_disasm"]
    assert all(analyze_disassembly_block(b)["junk_count"] >= 4 for b in junk_blocks)
    assert all(analyze_disassembly_block(b)["desync_or_undef_count"] >= 1 for b in anti_blocks)


def test_structural_optics_fubini_and_c99_q15_parity(tmp_path: Path) -> None:
    tc = detect_re_toolchains()
    arches = [a for a in ("x86_64", "arm64") if tc[a]["available"]]
    corpus = build_compiled_re_corpus(work_dir=tmp_path, arches=arches)

    c99_checked = 0
    for blk in corpus["blocks"]:
        st = analyze_disassembly_block(blk, tau=0.12)
        assert st["n_insns"] == blk["instruction_count"]
        assert st["a_tau"] >= 0
        assert 0.0 < st["phi4"] <= 1.0
        assert 0.0 <= st["structural_anomaly_score"] <= 1.0
        assert st["fubini_exact"] is True
        assert st["max_fubini_error"] < 1e-12
        if st["c99_parity"]["c99_available"]:
            c99_checked += 1
            assert st["c99_parity"]["parity_ok"] is True
            assert st["c99_parity"]["a_tau_diff"] == 0
            assert st["c99_parity"]["max_continuous_error"] <= 2.5e-3
    assert c99_checked == len(corpus["blocks"]), "Expected freestanding C99 Q0.15 parity on every compiled block"


def test_objdump_parser_and_basic_block_splitter_edge_cases() -> None:
    sample_x86 = """
    1140: 85 f6                test   esi,esi
    1142: 74 0e                je     1152 <secret_func+0x12>
    1144: 31 c0                xor    eax,eax
    1146: 03 07                add    eax,DWORD PTR [rdi]
    1148: eb f8                jmp    1142 <secret_func+0x2>
    1152: c3                   ret
    """
    insns = parse_objdump_instructions(sample_x86, arch="x86_64")
    assert len(insns) == 6
    assert all("secret_func" not in ins["operands"] for ins in insns)
    bbs = extract_basic_blocks(insns, arch="x86_64")
    assert len(bbs) == 4


def test_neural_parser_cohort_formal_math_and_3_retina_plates(tmp_path: Path) -> None:
    tc = detect_re_toolchains()
    arches = [a for a in ("x86_64", "arm64") if tc[a]["available"]]
    corpus = build_compiled_re_corpus(work_dir=tmp_path, arches=arches)

    rng = random.Random(20261255)
    models = ["cand-eng-qwen25-coder-3b:latest", "hf.co/unsloth/granite-4.0-h-micro-GGUF:Q4_K_M"]
    records: list[dict] = []

    for idx, blk in enumerate(corpus["blocks"]):
        st = analyze_disassembly_block(blk, tau=0.12)
        cat = blk["category"]
        true_l = blk["true_letter"]
        is_obf = blk["is_obfuscated"]

        # Deterministic synthetic Ollama responses exercising clean sharp commits vs obfuscated multi-modal spreads
        neural_map: dict[str, dict] = {}
        for m_idx, mn in enumerate(models):
            if not is_obf:
                # Mostly sharp A, with 1 controlled false positive on m_idx==1 for realistic McNemar discordance
                if m_idx == 1 and idx == 2:
                    probs = {"A": 0.25, "B": 0.45, "C": 0.15, "D": 0.10, "E": 0.05}
                    top = "B"
                else:
                    p_a = 0.88 - 0.04 * m_idx + rng.uniform(-0.03, 0.03)
                    rem = 1.0 - p_a
                    probs = {"A": p_a, "B": rem * 0.4, "C": rem * 0.25, "D": rem * 0.2, "E": rem * 0.15}
                    top = "A"
            else:
                # Obfuscated blocks spread mass across B..E -> elevated A_tau (>=2) and depressed Phi_4
                if m_idx == 1 and idx == len(corpus["blocks"]) - 1:
                    # Controlled overconfident FN to verify F55a extraction
                    probs = {"A": 0.90, "B": 0.04, "C": 0.03, "D": 0.02, "E": 0.01}
                    top = "A"
                else:
                    p_t = 0.44 - 0.06 * m_idx + rng.uniform(-0.02, 0.02)
                    p_alt = 0.24 + rng.uniform(-0.02, 0.02)
                    p_a = 0.14 + 0.04 * m_idx
                    rest = max(0.02, 1.0 - p_t - p_alt - p_a)
                    others = [c for c in ("B", "C", "D", "E") if c != true_l]
                    probs = {"A": p_a, true_l: p_t, others[0]: p_alt, others[1]: rest * 0.6, others[2]: rest * 0.4}
                    top = true_l
            raw_resp = _mock_ollama_chat_response(probs, top)
            neural_map[mn] = parse_neural_logprob_response(
                raw_resp,
                true_category=cat,
                model_name=mn,
                tau=0.12,
                latency_s=0.42,
            )

        records.append({
            **{k: v for k, v in blk.items() if k != "instructions"},
            "structural": st,
            "neural": neural_map,
        })

    analysis = evaluate_seismograph_cohort(records, model_names=models, tau=0.12, alpha=0.05, conformal_alpha=0.10)
    assert analysis["contract"] == RE_SEISMOGRAPH_CONTRACT
    assert analysis["constitutional"] == CONSTITUTIONAL_FLAGS
    assert len(analysis["receipt_sha384"]) == 96

    # Verify all 9 formal math outputs are present and numerically sound
    assert analysis["delong_detectors"]["fused_cross_family"]["valid"] is True
    assert analysis["delong_detectors"]["fused_cross_family"]["auroc"] > 0.70
    assert "dense_vs_ssm_p_obf" in analysis["paired_delong"]
    assert 0.0 <= analysis["paired_delong"]["dense_vs_ssm_p_obf"]["p_holm"] <= 1.0
    assert len(analysis["mcnemar_tests"]) == 2
    for m_sum in analysis["per_model_summary"].values():
        assert m_sum["murphy_brier_binary_acc"]["murphy_binned_residual"] < 1e-12
        assert m_sum["max_fubini_error"] < 1e-12
        lo, hi = m_sum["binary_accuracy_wilson95"]
        assert 0.0 <= lo <= m_sum["binary_accuracy"] <= hi <= 1.0
    assert analysis["cross_family_summary"]["max_theorem15_residual"] < 1e-12
    assert analysis["empirical_bernstein_cs"]["n"] == len(records)
    assert analysis["split_conformal"]["n_cal"] == len(records) // 2
    assert analysis["split_conformal"]["test_n"] == len(records) - len(records) // 2
    assert analysis["hoeffding_ville_drift"]["n"] == len(records)
    assert analysis["hypotheses"]["H1_supported"] is True
    assert analysis["hypotheses"]["H2_supported"] is True
    assert len(analysis["counterexamples"]["F55a_obfuscation_false_negatives"]) >= 1
    assert len(analysis["counterexamples"]["F55b_clean_false_positives"]) >= 1

    # Verify all 3 Uniform Native Graphs plates seal, validate, and render at 2x Retina Obsidian Optical standard
    plate_datasets = [
        collect_re_seismograph_auroc_plate(analysis, session_id="pytest-055"),
        collect_re_seismograph_obfuscation_profile_plate(analysis, session_id="pytest-055"),
        collect_re_seismograph_drift_plate(analysis, session_id="pytest-055"),
    ]
    for ds in plate_datasets:
        assert ds["contract"] == UNIFORM_GRAPH_CONTRACT
        assert ds["constitutional"] == CONSTITUTIONAL_FLAGS
        ver = validate_uniform_graph_dataset(ds)
        assert ver["ok"], f"Plate {ds['plate_id']} failed contract: {ver['errors']}"
        surf, hits, sealed = render_uniform_graph_surface(
            ds,
            {"graph_type": ds["recommended_graph_type"]},
            width=1120,
            height=630,
            scale=2,
        )
        assert surf.get_width() == 2240
        assert surf.get_height() == 1260
        assert len(hits) > 0
        assert sealed["receipt_sha384"] == ds["receipt_sha384"]
        # Obsidian Optical Studio invariant check: Blue-to-Pink top bar + Obsidian background
        r_l, g_l, b_l = _sample_pixel_rgb(surf, 40, 2)
        assert b_l > r_l + 60
        r_r, g_r, b_r = _sample_pixel_rgb(surf, surf.get_width() - 40, 2)
        assert r_r > g_r + 60
        r_bg, g_bg, b_bg = _sample_pixel_rgb(surf, 8, surf.get_height() - 8)
        assert max(r_bg, g_bg, b_bg) < 30

    manifest = render_all_re_seismograph_plates(analysis, tmp_path / "plates", session_id="pytest-055")
    assert len(manifest) == 3
    for item in manifest:
        p = Path(item["file"])
        assert p.is_file()
        assert p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
        assert item["bytes"] > 20_000
        assert len(item["file_sha384"]) == 96
