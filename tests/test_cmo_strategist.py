"""Unit tests for the Nuclide CMO Strategist (`gem-dashboard cmo`)."""
from __future__ import annotations

from pathlib import Path

from caustic.cli import build_parser
from caustic.cmo_strategist import (
    CMO_CONTRACT,
    NUCLIDE_CMO_BENCHMARK_BRIEFS,
    audit_marketing_copy,
    audit_site_directory,
    build_canonry_brief,
    compare_cmo_models,
    generate_marketing_asset,
    load_nuclide_fact_sheet,
)


def test_jargon_undersell_emdash_and_hallucination_gates() -> None:
    bad_jargon = "Pillar 7 Draughts 32-Square Zero-Swap Silicon Allocator ships Chamber I-A and Entry 038 F40a."
    res_j = audit_marketing_copy(bad_jargon, format_kind="card")
    assert res_j["clean"] is False
    assert len(res_j["jargon_violations"]) >= 4

    bad_undersell = "We turned just a regular laptop chip into an advisory only experiment with Zero Firmware Edits."
    res_u = audit_marketing_copy(bad_undersell, format_kind="card")
    assert res_u["clean"] is False
    assert len(res_u["undersell_violations"]) >= 3

    bad_hallucination = "GEM packs 99 models in 15 minutes \u2014 revolutionary and seamless for $40,000 savings."
    res_h = audit_marketing_copy(bad_hallucination, format_kind="card")
    assert res_h["clean"] is False
    assert res_h["em_dash_count"] == 1
    assert "99" in res_h["unverified_numbers"]
    assert "15" in res_h["unverified_numbers"]
    assert len(res_h["hype_violations"]) >= 1
    assert any(v["rule"] == "currency_price_tag" for v in res_h["site_forbidden_violations"])

    good_flagship = (
        "Nuclide Research ||| Air-gapped AI appliances with a 47 KB hardware-isolated safety kernel. "
        "Smaller than the RAM in a Commodore 64, running directly on modern x86 and ARM64 silicon."
    )
    res_f = audit_marketing_copy(good_flagship, format_kind="hero")
    assert res_f["clean"] is True
    assert res_f["score"] == 100
    assert res_f["unverified_numbers"] == []

    good_card = (
        "Fixed 512 MiB memory slots and 85.8% shared KV memory pack 12 live local AI models "
        "onto a 16 GB laptop with zero disk swapping."
    )
    res_g = audit_marketing_copy(good_card, format_kind="card")
    assert res_g["clean"] is True
    assert res_g["score"] == 100
    assert res_g["em_dash_count"] == 0
    assert res_g["unverified_numbers"] == []
    assert res_g["constitutional"]["advisory_only"] is True
    assert len(res_g["receipt_sha384"]) == 96


def test_canonry_brief_and_retry_loop() -> None:
    fs = load_nuclide_fact_sheet()
    assert fs["version"] == "2.7.0"
    assert len(fs["verified_pillars"]) == 6

    brief = build_canonry_brief(
        format_spec="Feature card (15 to 28 words)",
        audience="Systems engineers",
        goal="Explain CPU split",
        facts=["Core 3 checks every AI command in 0.38 microseconds."],
    )
    assert "Format: Feature card" in brief
    assert "Facts you may use:" in brief

    calls = {"n": 0}

    def fake_infer(_model: str, _prompt: str) -> dict:
        calls["n"] += 1
        if calls["n"] == 1:
            return {
                "content": "Pillar 7 Draughts \u2014 revolutionary tool for 999 models in 15 minutes.",
                "elapsed_s": 0.1,
            }
        return {
            "content": (
                "Core 0 isolates the OS, Cores 1-2 run local models, and Core 3 checks "
                "every AI command in 0.38 microseconds before execution."
            ),
            "elapsed_s": 0.1,
        }

    out = generate_marketing_asset(
        format_kind="card",
        format_spec="Feature card (15 to 28 words)",
        audience="Systems engineers",
        goal="Explain CPU split",
        facts=["Core 0 isolates the OS, Cores 1-2 run local models, Core 3 checks every command in 0.38 microseconds."],
        model="mock-cmo",
        max_retries=3,
        infer_fn=fake_infer,
    )
    assert out["contract"] == CMO_CONTRACT
    assert out["passed"] is True
    assert out["attempts"] == 2
    assert out["best_score"] == 100


def test_compare_models_and_site_audit(tmp_path: Path) -> None:
    assert len(NUCLIDE_CMO_BENCHMARK_BRIEFS) == 20

    def mock_cmp(model: str, _prompt: str) -> dict:
        if model == "good-cmo":
            return {
                "content": (
                    "Core 0 isolates the OS, Cores 1-2 run local AI models, and Core 3 checks "
                    "every command in 0.38 microseconds on a 16 GB laptop."
                ),
                "elapsed_s": 0.2,
            }
        return {
            "content": "Just a regular laptop running Pillar 7 Draughts \u2014 revolutionary 999x boost!",
            "elapsed_s": 0.1,
        }

    cmp_res = compare_cmo_models(["bad-base", "good-cmo"], n_briefs=4, infer_fn=mock_cmp)
    assert cmp_res["winner"] == "good-cmo"
    assert cmp_res["models"]["good-cmo"]["mean_score"] > cmp_res["models"]["bad-base"]["mean_score"]

    (tmp_path / "gem").mkdir()
    (tmp_path / "research").mkdir()
    (tmp_path / "index.html").write_text(
        "<html><body><h1>Pillar 7 Draughts 32-Square</h1><p>Just a regular chip.</p></body></html>",
        encoding="utf-8",
    )
    (tmp_path / "gem" / "index.html").write_text(
        "<html><body><h1>Run an AI OS on Your Intel CPU</h1><p>Frontal-Lobe/bicameral-os-qwen25-05b-lora</p></body></html>",
        encoding="utf-8",
    )
    (tmp_path / "research" / "index.html").write_text(
        "<html><body><h1>GEM Benchmarks</h1><p>0.9538 AUROC</p></body></html>",
        encoding="utf-8",
    )
    audit = audit_site_directory(tmp_path)
    assert audit["total_headline_issues"] >= 1
    assert audit["pages"]["home"]["headline_issues_count"] >= 1
    assert "hf_bicameral_lora" in audit["pages"]["home"]["missing_flagship"]

    parser = build_parser()
    subs = [a for a in parser._actions if hasattr(a, "choices") and isinstance(a.choices, dict)][0].choices
    assert "cmo" in subs
