"""End-to-end & verification tests for GEM Isotope Fusion Studio (CGEM) & Lab Partners."""
from __future__ import annotations

import json
import os
from pathlib import Path
import struct
import subprocess
import sys

import numpy as np
import pytest

from caustic.cli import main as cli_main
from caustic.gem_lab_partners_ui import LAB_PARTNERS_CSS
from caustic.isotope_fusion_studio import (
    ARCHETYPE_BY_ID,
    IncompleteGGUFHeaderError,
    InsufficientDiskSpaceError,
    LAB_PARTNER_ARCHETYPES,
    LabPartnerRegistry,
    ask_lab_partners_bench,
    build_partner_modelfile,
    build_preregistration,
    check_fusion_disk_budget,
    compare_gguf_header_specs,
    derive_cgem_weights,
    discover_storage_pools,
    download_hf_gguf_isotope,
    evaluate_promotion_gates,
    get_existing_fused_models_root,
    get_lab_partners_weights_root,
    import_existing_fused_staff,
    inspect_fusion_environment,
    inspect_gguf_header_summary,
    parse_gguf_header_from_bytes,
    probe_remote_gguf_header,
    run_isotope_fusion_pipeline,
    score_partner_response,
    set_lab_partners_weights_root,
    vet_and_check_isotopes,
)
from caustic.lauren_brain_merger import (
    quantize_gguf_with_llama_cpp,
    quantize_q8_0_array,
    resolve_llama_quantize_bin,
)


def _write_synthetic_q8_gguf(
    path: Path,
    *,
    arch: str = "llama",
    seed: int = 1,
    mat_dims: tuple[int, int] = (32, 8),
    include_chat_template: bool = True,
) -> Path:
    """Create a minimal valid GGUF v3 file with Q8_0 2D tensor + F32 1D norm tensor."""
    rng = np.random.default_rng(seed)
    w_mat = rng.normal(0.0, 0.25, size=(mat_dims[1], mat_dims[0])).astype(np.float32)
    w_norm = rng.uniform(0.8, 1.2, size=(mat_dims[0],)).astype(np.float32)
    raw_mat = quantize_q8_0_array(w_mat)
    raw_norm = w_norm.tobytes()

    kvs: list[tuple[str, int, bytes]] = []

    def _pack_str(s: str) -> bytes:
        b = s.encode("utf-8")
        return struct.pack("<Q", len(b)) + b

    kvs.append(("general.architecture", 8, _pack_str(arch)))
    kvs.append(("general.alignment", 4, struct.pack("<I", 32)))
    if include_chat_template:
        kvs.append(("tokenizer.chat_template", 8, _pack_str("{% for m in messages %}{{ m.content }}{% endfor %}")))

    align = 32

    def _align_up(v: int) -> int:
        return ((v + align - 1) // align) * align

    off0 = 0
    off1 = _align_up(len(raw_mat))

    hdr = bytearray(b"GGUF")
    hdr.extend(struct.pack("<IQQ", 3, 2, len(kvs)))
    for k, vt, vbytes in kvs:
        hdr.extend(_pack_str(k))
        hdr.extend(struct.pack("<I", vt))
        hdr.extend(vbytes)

    # Tensor 0: 2D Q8_0 (dims stored in GGML reverse order: [cols, rows])
    hdr.extend(_pack_str("blk.0.attn_q.weight"))
    hdr.extend(struct.pack("<I", 2))
    hdr.extend(struct.pack("<QQ", mat_dims[0], mat_dims[1]))
    hdr.extend(struct.pack("<IQ", 8, off0))

    # Tensor 1: 1D F32 norm
    hdr.extend(_pack_str("blk.0.attn_norm.weight"))
    hdr.extend(struct.pack("<I", 1))
    hdr.extend(struct.pack("<Q", mat_dims[0]))
    hdr.extend(struct.pack("<IQ", 0, off1))

    pad_hdr = _align_up(len(hdr)) - len(hdr)
    hdr.extend(b"\x00" * pad_hdr)

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as fh:
        fh.write(hdr)
        fh.write(raw_mat)
        fh.write(b"\x00" * (_align_up(len(raw_mat)) - len(raw_mat)))
        fh.write(raw_norm)
    return path


def test_css_and_frontier_hygiene_zero_em_dashes() -> None:
    assert "background-color" not in LAB_PARTNERS_CSS.lower()
    assert "\u2014" not in LAB_PARTNERS_CSS
    src_dir = Path(__file__).resolve().parent.parent / "src" / "caustic"
    for fname in ("isotope_fusion_studio.py", "gem_lab_partners_ui.py", "lauren_brain_merger.py"):
        txt = (src_dir / fname).read_text(encoding="utf-8")
        assert "\u2014" not in txt, f"U+2014 em dash found in {fname}"
        assert "GEM Dashboard" not in txt, f"Legacy 'GEM Dashboard' wording found in {fname}"
        assert "/home/cowboy" not in txt, f"Hardcoded personal path found in {fname}"
    for arch in LAB_PARTNER_ARCHETYPES:
        assert "\u2014" not in arch["system_prompt"]
        assert "\u2014" not in arch["desk_motto"]
        assert len(arch["audition_tasks"]) >= 2
        assert len(arch["heldout_tasks"]) >= 2


def test_stage0_http_range_header_probe_and_mismatch_rejection(tmp_path: Path) -> None:
    p_anchor = _write_synthetic_q8_gguf(tmp_path / "anchor.gguf", arch="llama", seed=1, mat_dims=(32, 8))
    p_match = _write_synthetic_q8_gguf(tmp_path / "match.gguf", arch="llama", seed=2, mat_dims=(32, 8))
    p_bad_shape = _write_synthetic_q8_gguf(tmp_path / "bad_shape.gguf", arch="llama", seed=3, mat_dims=(64, 8))
    p_bad_arch = _write_synthetic_q8_gguf(tmp_path / "bad_arch.gguf", arch="gemma2", seed=4, mat_dims=(32, 8))

    # Truncated buffer must raise IncompleteGGUFHeaderError so range probe widens cleanly
    raw_match = p_match.read_bytes()
    with pytest.raises(IncompleteGGUFHeaderError):
        parse_gguf_header_from_bytes(raw_match[:48])

    calls: list[int] = []

    def _mock_fetch(url: str, max_bytes: int, _tok: str) -> tuple[bytes, int]:
        calls.append(max_bytes)
        src = p_match if "match" in url else (p_bad_shape if "bad_shape" in url else p_bad_arch)
        data = src.read_bytes()
        return data[:max_bytes], len(data)

    anchor_spec = inspect_gguf_header_summary(p_anchor)
    assert anchor_spec["ok"] is True
    assert anchor_spec["tensor_count"] == 2
    assert anchor_spec["mergeable_types"] is True

    # Probe widens from 48 B -> 4096 B automatically
    cand_ok = probe_remote_gguf_header(
        "demo/match-repo",
        "match.gguf",
        range_steps=(48, 4096),
        fetcher=_mock_fetch,
    )
    assert cand_ok["ok"] is True
    assert calls == [48, 4096]
    cmp_ok = compare_gguf_header_specs(anchor_spec, cand_ok)
    assert cmp_ok["compatible"] is True
    assert cmp_ok["shared_tensors"] == 2

    cand_shape = probe_remote_gguf_header("demo/bad_shape", "bad_shape.gguf", range_steps=(4096,), fetcher=_mock_fetch)
    cmp_shape = compare_gguf_header_specs(anchor_spec, cand_shape)
    assert cmp_shape["compatible"] is False
    assert len(cmp_shape["shape_mismatches"]) >= 1

    cand_arch = probe_remote_gguf_header("demo/bad_arch", "bad_arch.gguf", range_steps=(4096,), fetcher=_mock_fetch)
    cmp_arch = compare_gguf_header_specs(anchor_spec, cand_arch)
    assert cmp_arch["compatible"] is False
    assert "architecture mismatch" in cmp_arch["reason"]


def test_cgem_weight_derivation_pruning_and_diversity_cap() -> None:
    summaries = {
        "anchor": {"mean_score": 90.0, "mean_phi4": 0.76, "pass_rate": 0.75, "mean_r100": 35.0},
        "specialist": {"mean_score": 88.0, "mean_phi4": 0.74, "pass_rate": 0.75, "mean_r100": 38.0},
        "math_iso": {"mean_score": 85.0, "mean_phi4": 0.70, "pass_rate": 0.50, "mean_r100": 36.0},
        "broken_collapse": {"mean_score": 55.0, "mean_phi4": 0.96, "pass_rate": 0.0, "mean_r100": 20.0},
    }
    res = derive_cgem_weights(
        summaries,
        list(summaries.keys()),
        formula_mode="standard",
        temperature_power=2.5,
        min_score_floor=65.0,
        max_single_share=0.55,
    )
    w = res["weights"]
    assert w["broken_collapse"] == 0.0
    assert "broken_collapse" in res["excluded"]
    assert abs(sum(w.values()) - 1.0) < 1e-4
    assert max(w.values()) <= 0.5501
    assert w["anchor"] > w["specialist"] > w["math_iso"] > 0.0

    # Creative mode with tighter 0.50 cap and Swellmark R100 tie-breaker
    creative_summaries = {
        "iso_a": {"mean_score": 95.0, "mean_phi4": 0.75, "pass_rate": 1.0, "mean_r100": 58.0},
        "iso_b": {"mean_score": 70.0, "mean_phi4": 0.65, "pass_rate": 0.5, "mean_r100": 30.0},
        "iso_c": {"mean_score": 70.0, "mean_phi4": 0.65, "pass_rate": 0.5, "mean_r100": 48.0},
    }
    res_c = derive_cgem_weights(
        creative_summaries,
        list(creative_summaries.keys()),
        formula_mode="creative",
        min_score_floor=65.0,
        max_single_share=0.50,
    )
    wc = res_c["weights"]
    assert wc["iso_a"] <= 0.5001
    assert wc["iso_c"] > wc["iso_b"]
    assert abs(sum(wc.values()) - 1.0) < 1e-4


def test_rubric_scorer_ast_python_and_promotion_gates() -> None:
    # AST code verification task
    code_task = ARCHETYPE_BY_ID["quant_analyst"]["heldout_tasks"][0]
    good_code = """```python
import math
def a_tau(probs, tau=0.12):
    s = sum(probs)
    ps = [p / s for p in probs]
    return sum(1 for p in ps if p > tau)
def phi_4(probs):
    s = sum(probs)
    ps = [p / s for p in probs]
    return sum(p ** 4 for p in ps) ** 0.25
def mcnemar_exact_p(b01, b10):
    n = b01 + b10
    if n == 0:
        return 1.0
    k = min(b01, b10)
    tail = sum(math.comb(n, i) for i in range(k + 1)) * (0.5 ** n)
    return min(1.0, 2.0 * tail)
```"""
    gr = score_partner_response(good_code, code_task)
    assert gr["passed"] is True
    assert gr["score"] >= 95.0

    # Em dash & hype slop must fail even with matching keywords
    rev_task = ARCHETYPE_BY_ID["skeptical_reviewer"]["audition_tasks"][3]
    bad = "Our revolutionary tool \u2014 94.7% across 1,080 runs."
    gr_bad = score_partner_response(bad, rev_task)
    assert gr_bad["passed"] is False
    assert gr_bad["em_dashes"] == 1
    assert len(gr_bad["hype_hits"]) == 1

    # Paired McNemar promotion gates: clean pass vs held gate
    pre = {"mean_score": 80.0, "pass_count": 2, "n_tasks": 4, "items": [
        {"task_id": "t1", "passed": True}, {"task_id": "t2", "passed": True},
        {"task_id": "t3", "passed": False}, {"task_id": "t4", "passed": False},
    ]}
    post_ok = {
        "mean_score": 95.0, "pass_count": 4, "n_tasks": 4,
        "em_dashes_total": 0, "hype_hits_total": 0, "privacy_leaks_total": 0,
        "items": [
            {"task_id": "t1", "passed": True}, {"task_id": "t2", "passed": True},
            {"task_id": "t3", "passed": True}, {"task_id": "t4", "passed": True},
        ],
    }
    g_ok = evaluate_promotion_gates(pre, post_ok, {"nan_count": 0, "inf_count": 0})
    assert g_ok["all_passed"] is True
    assert g_ok["mcnemar"]["b01_post_wins"] == 2
    assert g_ok["mcnemar"]["b10_pre_wins"] == 0
    assert g_ok["mcnemar"]["mcnemar_exact_p"] == pytest.approx(0.5)

    post_hype = {**post_ok, "hype_hits_total": 1}
    g_hold = evaluate_promotion_gates(pre, post_hype, {"nan_count": 0, "inf_count": 0})
    assert g_hold["all_passed"] is False
    assert "zero_hype_post" in g_hold["hold_reasons"]


def test_end_to_end_5stage_fusion_pipeline_and_registry(tmp_path: Path) -> None:
    p1 = _write_synthetic_q8_gguf(tmp_path / "iso_anchor.gguf", arch="llama", seed=11)
    p2 = _write_synthetic_q8_gguf(tmp_path / "iso_math.gguf", arch="llama", seed=12)
    p3 = _write_synthetic_q8_gguf(tmp_path / "iso_broken.gguf", arch="llama", seed=13)

    # Stage 1 static supply-chain vet & parity
    vet = vet_and_check_isotopes([p1, p2, p3])
    assert vet["ok"] is True
    assert vet["total_criticals"] == 0
    assert vet["tensor_compatibility"]["shared_tensors"] == 2

    def _mock_query(tag: str, prompt: str, **_kwargs) -> dict[str, object]:
        if "broken" in tag:
            return {
                "ok": True,
                "response": "revolutionary error",
                "elapsed_s": 0.1,
                "optics": {"mean_phi4": 0.96, "mean_a_tau": 1.01, "mean_entropy_nats": 0.10},
            }
        # Good answer clearing all custom_blank rubric groups
        return {
            "ok": True,
            "response": (
                "A measurement is raw data, evidence requires matched baselines, and an action changes state. "
                "When A_tau >= 2 shows multi-modal ambiguity, abstain or gather more evidence rather than guessing. "
                "Memorization on seen prompts does not guarantee unseen held-out generalization, so external deterministic checks matter."
            ),
            "elapsed_s": 0.2,
            "optics": {"mean_phi4": 0.78, "mean_a_tau": 1.40, "mean_entropy_nats": 0.62},
        }

    arch = ARCHETYPE_BY_ID["custom_blank"]
    recipe = {
        "partner_id": "elena-test",
        "name": "Elena Test",
        "role_label": "Unit Test Partner",
        "desk_motto": "Verify every invariant deterministically.",
        "is_lab_partner": True,
        "archetype_id": "custom_blank",
        "backbone_id": "llama32_3b",
        "ollama_base_name": "gem-partner-elena-test",
        "formula_mode": "standard",
        "system_prompt": arch["system_prompt"],
        "isotopes": [
            {"key": "anchor", "path": str(p1)},
            {"key": "math", "path": str(p2)},
            {"key": "broken", "path": str(p3)},
        ],
        "cgem": dict(arch["cgem"]),
        "runtime": dict(arch["runtime"]),
        "audition_tasks": list(arch["audition_tasks"]),
        "heldout_tasks": list(arch["heldout_tasks"]),
    }

    report = run_isotope_fusion_pipeline(
        recipe,
        weights_root=tmp_path / "weights",
        skip_tournament=False,
        skip_ollama_register=True,
        skip_quantize=True,
        query_fn=_mock_query,
    )
    assert report["ok"] is True
    assert report["applied_weights"]["broken"] == 0.0
    assert report["merge_receipt"]["nan_count"] == 0
    assert report["merge_receipt"]["inf_count"] == 0
    assert report["merge_receipt"]["merged_tensors"] == 2
    assert report["promotion_gate"]["all_passed"] is True
    assert Path(report["master_q8_gguf"]).is_file()
    assert Path(report["preregistration_path"]).is_file()
    assert report["constitutional"]["sentience_claimed"] is False

    # Register in LabPartnerRegistry + test cross-family pairing & bench
    reg = LabPartnerRegistry(tmp_path / "registry.json")
    rec1 = reg.register_from_build_report(report)
    assert rec1["partner_id"] == "elena-test"

    # Single lineage cannot pair cross-family
    pair_fail = reg.suggest_cross_family_pair()
    assert pair_fail["ok"] is False

    # Add second partner on a different vendor lineage (gemma3)
    reg.upsert_partner({
        "partner_id": "marcus-gemma",
        "name": "Marcus Gemma",
        "role_label": "Cross-Family Reviewer",
        "architecture": "gemma3",
        "vendor_family": "gemma3",
        "ollama_tag": "gem-partner-marcus:latest",
        "ollama_latest": "gem-partner-marcus:latest",
        "ollama_v": "gem-partner-marcus:v1",
        "promoted_to_latest": True,
        "heldout_mean_score": 96.0,
    })
    div = reg.compute_bench_diversity()
    assert div["vendor_lineage_count"] == 2
    assert div["cross_family_ready"] is True

    pair_ok = reg.suggest_cross_family_pair(preferred_target_id="elena-test")
    assert pair_ok["ok"] is True
    assert pair_ok["gamma_id_independent"] is True
    assert pair_ok["target_lineage"] == "meta_llama"
    assert pair_ok["peer_lineage"] == "google_gemma"

    # Audited override promotion on a held partner
    ov = reg.approve_override_promotion("elena-test", reason="Verified offline test sign-off", skip_ollama=True)
    assert ov["ok"] is True
    assert reg.get_partner("elena-test")["promoted_to_latest"] is True

    # Quick Cross-Family Desk Bench
    bench = ask_lab_partners_bench(
        ["elena-test", "marcus-gemma"],
        "Verify cross-family calibration.",
        registry=reg,
        query_fn=_mock_query,
    )
    assert bench["n_partners"] == 2
    assert bench["cross_family_independent"] is True
    assert len(bench["distinct_vendor_lineages"]) == 2


def test_import_existing_fused_staff_and_cli_commands(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    reg_path = tmp_path / "cli_registry.json"
    reg = LabPartnerRegistry(reg_path)
    existing_root = get_existing_fused_models_root()
    if existing_root.is_dir():
        res = import_existing_fused_staff(reg, models_root=existing_root)
        assert res["ok"] is True
        assert res["imported_count"] >= 1
        assert res["diversity"]["cross_family_ready"] is True

    # CLI parity: partners archetypes / list / diversity / pair
    rc = cli_main(["partners", "archetypes", "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert len(out) == len(LAB_PARTNER_ARCHETYPES)

    rc = cli_main(["partners", "list", "--registry", str(reg_path), "--json"])
    assert rc == 0
    listed = json.loads(capsys.readouterr().out)
    assert "partners" in listed and "diversity" in listed

    # CLI parity: fuse vet + fuse run (offline synthetic Q8_0)
    p1 = _write_synthetic_q8_gguf(tmp_path / "cli_a.gguf", arch="qwen35", seed=21)
    p2 = _write_synthetic_q8_gguf(tmp_path / "cli_b.gguf", arch="qwen35", seed=22)
    rc = cli_main(["fuse", "vet", str(p1), str(p2), "--json"])
    assert rc == 0
    vet_out = json.loads(capsys.readouterr().out)
    assert vet_out["ok"] is True

    rc = cli_main([
        "fuse", "run",
        "--name", "CLI Smoke Partner",
        "--isotopes", f"{p1},{p2}",
        "--skip-tournament", "--skip-quantize", "--skip-register",
        "--registry", str(reg_path),
        "--json",
    ])
    assert rc == 0
    run_out = json.loads(capsys.readouterr().out)
    assert run_out["ok"] is True
    assert run_out["merge_receipt"]["nan_count"] == 0


def test_gtk3_lab_partners_and_create_models_smoke(tmp_path: Path) -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No graphical display available for GTK3 widget smoke test")
    from caustic.gem_lab_partners_ui import GemIsotopeFusionStudioView

    reg = LabPartnerRegistry(tmp_path / "gtk_reg.json")
    reg.upsert_partner({
        "partner_id": "claire-smoke",
        "name": "Claire Smoke",
        "role_label": "Research Scientist",
        "architecture": "qwen35",
        "vendor_family": "qwen",
        "ollama_tag": "claire:latest",
        "promoted_to_latest": True,
        "vision_attached": True,
        "applied_weights": {"a": 0.6, "b": 0.4},
        "merged_tensors": 426,
    })
    paired: list[tuple[str, str]] = []
    view = GemIsotopeFusionStudioView(
        registry=reg,
        auto_import_existing=False,
        on_pair_duo=lambda t, p: paired.append((t, p)),
    )
    assert view.create_widget is not None
    assert view.partners_widget is not None
    for st in ("stage1", "stage2", "stage3", "stage4", "stage5"):
        view.set_wizard_stage(st)
    view._on_lock_prereg()
    assert view._locked_prereg is not None
    view.refresh_partners()


def test_portable_llama_quantize_resolution(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_bin = tmp_path / "llama-quantize"
    fake_bin.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    fake_bin.chmod(0o755)

    # 1. Explicit path takes highest priority
    r1 = resolve_llama_quantize_bin(fake_bin)
    assert r1["found"] is True
    assert r1["source"] == "explicit"
    assert Path(r1["path"]).resolve() == fake_bin.resolve()

    # 2. Environment variable takes second priority
    monkeypatch.setenv("LLAMA_QUANTIZE_BIN", str(fake_bin))
    r2 = resolve_llama_quantize_bin()
    assert r2["found"] is True
    assert r2["source"] == "env:LLAMA_QUANTIZE_BIN"

    # 3. PATH lookup via shutil.which takes third priority
    monkeypatch.delenv("LLAMA_QUANTIZE_BIN", raising=False)
    monkeypatch.delenv("GEM_LLAMA_QUANTIZE_BIN", raising=False)
    monkeypatch.setattr("caustic.lauren_brain_merger.shutil.which", lambda name: str(fake_bin) if name == "llama-quantize" else None)
    r3 = resolve_llama_quantize_bin()
    assert r3["found"] is True
    assert r3["source"] == "PATH:llama-quantize"

    # 4. Missing everywhere returns actionable install_hint and quantize raises cleanly
    monkeypatch.setattr("caustic.lauren_brain_merger.shutil.which", lambda _name: None)
    monkeypatch.setattr("caustic.lauren_brain_merger._is_executable_file", lambda _p: False)
    r4 = resolve_llama_quantize_bin()
    assert r4["found"] is False
    assert r4["source"] == "missing"
    assert "LLAMA_QUANTIZE_BIN" in r4["install_hint"]
    with pytest.raises(FileNotFoundError, match="LLAMA_QUANTIZE_BIN"):
        quantize_gguf_with_llama_cpp(tmp_path / "in.gguf", tmp_path / "out.gguf")


def test_disk_guard_blocks_low_disk_and_routes_alternate_pool(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from collections import namedtuple

    Usage = namedtuple("Usage", ["total", "used", "free"])
    low_dir = tmp_path / "low_root"
    big_dir = tmp_path / "big_pool"
    low_dir.mkdir()
    big_dir.mkdir()

    p1 = _write_synthetic_q8_gguf(tmp_path / "iso_1.gguf", arch="llama", seed=31)
    p2 = _write_synthetic_q8_gguf(tmp_path / "iso_2.gguf", arch="llama", seed=32)

    def _fake_usage(path: object) -> Any:
        s = str(path)
        if str(low_dir) in s:
            return Usage(total=100 * 1024 ** 3, used=99 * 1024 ** 3, free=1024 * 1024)  # 1 MiB free
        return Usage(total=500 * 1024 ** 3, used=440 * 1024 ** 3, free=60 * 1024 ** 3)  # 60 GiB free

    # Fail-closed disk budget check on low_dir
    budget_low = check_fusion_disk_budget(
        low_dir / "partner-a",
        isotope_paths=[p1, p2],
        quant_type="Q4_K_M",
        skip_quantize=False,
        disk_usage_fn=_fake_usage,
    )
    assert budget_low["ok"] is False
    assert budget_low["shortfall_bytes"] > 0
    assert "Insufficient free disk space" in budget_low["remediation"]

    # Download pre-flight guard rejects 4 GB pull BEFORE opening network
    dl_blocked = download_hf_gguf_isotope(
        "demo/repo",
        "model-Q8_0.gguf",
        low_dir / "isotopes",
        expected_bytes=4 * 1024 ** 3,
        disk_usage_fn=_fake_usage,
    )
    assert dl_blocked["ok"] is False
    assert dl_blocked["disk_insufficient"] is True
    assert not (low_dir / "isotopes" / "model-Q8_0.gguf").exists()

    # Pipeline pre-flight guard raises InsufficientDiskSpaceError BEFORE writing merged GGUF
    arch = ARCHETYPE_BY_ID["custom_blank"]
    recipe = {
        "partner_id": "disk-guard-test",
        "name": "Disk Guard Test",
        "role_label": "Pre-Flight Verifier",
        "archetype_id": "custom_blank",
        "backbone_id": "llama32_3b",
        "ollama_base_name": "gem-partner-disk-guard-test",
        "system_prompt": arch["system_prompt"],
        "isotopes": [{"key": "a", "path": str(p1)}, {"key": "b", "path": str(p2)}],
        "cgem": dict(arch["cgem"]),
        "runtime": dict(arch["runtime"]),
        "audition_tasks": [],
        "heldout_tasks": [],
    }
    with pytest.raises(InsufficientDiskSpaceError) as exc_info:
        run_isotope_fusion_pipeline(
            recipe,
            weights_root=low_dir,
            skip_tournament=True,
            skip_quantize=True,
            skip_ollama_register=True,
            disk_usage_fn=_fake_usage,
        )
    assert exc_info.value.budget["ok"] is False
    assert not (low_dir / "disk-guard-test").exists()

    # Persistent storage pool switching via studio_config.json (isolated via GEM_LAB_PARTNERS_DIR)
    monkeypatch.setenv("GEM_LAB_PARTNERS_DIR", str(tmp_path / "lab_data"))
    monkeypatch.delenv("GEM_LAB_PARTNERS_WEIGHTS_DIR", raising=False)
    env_after = set_lab_partners_weights_root(big_dir / "lab_partners")
    assert Path(env_after["weights_root"]).resolve() == (big_dir / "lab_partners").resolve()
    assert get_lab_partners_weights_root().resolve() == (big_dir / "lab_partners").resolve()

    # Pipeline succeeds cleanly on roomy pool and records disk_budget + llama_quantize
    rep = run_isotope_fusion_pipeline(
        recipe,
        skip_tournament=True,
        skip_quantize=True,
        skip_ollama_register=True,
        disk_usage_fn=_fake_usage,
    )
    assert rep["ok"] is True
    assert rep["disk_budget"]["ok"] is True
    assert str((big_dir / "lab_partners").resolve()) in rep["weights_dir"]

    # CLI parity: fuse env, fuse set-pool, fuse run --weights-dir, and doctor
    rc = cli_main(["fuse", "env", "--json"])
    assert rc == 0
    env_cli = json.loads(capsys.readouterr().out)
    assert "storage_pools" in env_cli and "llama_quantize" in env_cli

    rc = cli_main(["fuse", "set-pool", str(big_dir / "cli_pool"), "--json"])
    assert rc == 0
    sp_cli = json.loads(capsys.readouterr().out)
    assert Path(sp_cli["weights_root"]).resolve() == (big_dir / "cli_pool").resolve()

    rc = cli_main(["doctor", "--json"])
    assert rc in (0, 1)
    doc_cli = json.loads(capsys.readouterr().out)
    assert "disk_low_warning" in doc_cli
    assert "llama_quantize_ready" in doc_cli
    assert "lab_partners_weights_dir" in doc_cli
