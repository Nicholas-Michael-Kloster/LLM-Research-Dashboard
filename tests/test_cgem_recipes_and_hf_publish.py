"""Tests for GEM Gap #4: Custom Task Editor, Normalized Weight Sliders, .cgem.json Recipes, & 1-Click HF Publish."""
from __future__ import annotations

import json
from pathlib import Path
import struct

import numpy as np
import pytest

from caustic.cli import main as cli_main
from caustic.isotope_fusion_studio import (
    ARCHETYPE_BY_ID,
    CGEM_RECIPE_CONTRACT,
    HF_PUBLISH_CONTRACT,
    LabPartnerRegistry,
    build_partner_hf_model_card,
    export_cgem_recipe,
    extract_task_keywords,
    load_cgem_recipe,
    normalize_manual_weights,
    normalize_task_entry,
    publish_partner_to_huggingface,
    run_isotope_fusion_pipeline,
    scan_text_for_publish_hygiene,
    score_partner_response,
)
from caustic.lauren_brain_merger import quantize_q8_0_array


def _write_tiny_q8_gguf(path: Path, seed: int = 1) -> Path:
    rng = np.random.default_rng(seed)
    w_mat = rng.normal(0.0, 0.2, size=(8, 32)).astype(np.float32)
    w_norm = rng.uniform(0.9, 1.1, size=(32,)).astype(np.float32)
    raw_mat = quantize_q8_0_array(w_mat)
    raw_norm = w_norm.tobytes()

    def _pack_str(s: str) -> bytes:
        b = s.encode("utf-8")
        return struct.pack("<Q", len(b)) + b

    kvs = [
        ("general.architecture", 8, _pack_str("llama")),
        ("general.alignment", 4, struct.pack("<I", 32)),
        ("tokenizer.chat_template", 8, _pack_str("{% for m in messages %}{{ m.content }}{% endfor %}")),
    ]
    align = 32
    align_up = lambda v: ((v + align - 1) // align) * align
    off0 = 0
    off1 = align_up(len(raw_mat))

    hdr = bytearray(b"GGUF")
    hdr.extend(struct.pack("<IQQ", 3, 2, len(kvs)))
    for k, vt, vbytes in kvs:
        hdr.extend(_pack_str(k))
        hdr.extend(struct.pack("<I", vt))
        hdr.extend(vbytes)
    hdr.extend(_pack_str("blk.0.attn_q.weight"))
    hdr.extend(struct.pack("<I", 2))
    hdr.extend(struct.pack("<QQ", 32, 8))
    hdr.extend(struct.pack("<IQ", 8, off0))
    hdr.extend(_pack_str("blk.0.attn_norm.weight"))
    hdr.extend(struct.pack("<I", 1))
    hdr.extend(struct.pack("<Q", 32))
    hdr.extend(struct.pack("<IQ", 0, off1))
    hdr.extend(b"\x00" * (align_up(len(hdr)) - len(hdr)))

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as fh:
        fh.write(hdr)
        fh.write(raw_mat)
        fh.write(b"\x00" * (align_up(len(raw_mat)) - len(raw_mat)))
        fh.write(raw_norm)
    return path


def test_normalize_custom_task_and_scoring() -> None:
    task = normalize_task_entry({
        "title": "Denominator Check",
        "prompt": "Explain why 7/8 vs 6/8 has McNemar p=1.0.",
        "required_keywords": "denominator, p=1.0, evidence",
        "min_words": 10,
        "max_words": 120,
    })
    assert task["id"].startswith("custom_01_")
    assert len(task["required_groups"]) == 3
    assert extract_task_keywords(task) == "denominator, p=1.0, evidence"

    good = (
        "With N=8 items the denominator is too small; McNemar exact p=1.0 "
        "is directional measurement rather than statistically significant evidence."
    )
    res_ok = score_partner_response(good, task)
    assert res_ok["passed"] is True
    assert res_ok["score"] == 100.0

    bad = "Looks great and totally significant."
    res_bad = score_partner_response(bad, task)
    assert res_bad["passed"] is False


def test_normalize_manual_weights_exact_sum_and_cap() -> None:
    r1 = normalize_manual_weights({"a": 60.0, "b": 30.0, "c": 10.0})
    assert abs(sum(r1["ordered"]) - 1.0) < 1e-6
    assert r1["weights"] == {"a": 0.6, "b": 0.3, "c": 0.1}
    assert r1["capped"] is False

    r2 = normalize_manual_weights({"a": 90.0, "b": 5.0, "c": 5.0}, max_single_share=0.55)
    assert r2["capped"] is True
    assert r2["weights"]["a"] <= 0.5501
    assert abs(sum(r2["ordered"]) - 1.0) < 1e-6

    with pytest.raises(ValueError):
        normalize_manual_weights({"a": 0.0, "b": 0.0})


def test_cgem_recipe_export_import_roundtrip_and_tamper_detection(tmp_path: Path) -> None:
    arch = ARCHETYPE_BY_ID["skeptical_reviewer"]
    recipe = {
        "name": "Elena Methodologist",
        "role_label": arch["role_label"],
        "desk_motto": "Check denominators before shipping.",
        "archetype_id": arch["id"],
        "backbone_id": "llama32_3b",
        "formula_mode": "standard",
        "system_prompt": arch["system_prompt"],
        "isotopes": [
            {"key": "iso_a", "path": "/home/testuser/private/iso_a_q8_0.gguf", "hf_repo": "org/iso-a"},
            {"key": "iso_b", "path": "/home/testuser/private/iso_b_q8_0.gguf", "hf_repo": "org/iso-b"},
        ],
        "use_manual_weights": True,
        "manual_weights": {"iso_a": 70.0, "iso_b": 30.0},
        "cgem": dict(arch["cgem"]),
        "runtime": dict(arch["runtime"]),
        "audition_tasks": [
            {
                "title": "Custom Audition 1",
                "prompt": "Check p-value under small N.",
                "required_keywords": "p-value, small N",
            }
        ],
        "heldout_tasks": list(arch["heldout_tasks"][:1]),
    }
    out_file = tmp_path / "elena.cgem.json"
    exp = export_cgem_recipe(recipe, out_file)
    assert exp["ok"] is True
    assert exp["hygiene"]["clean"] is True
    raw_txt = out_file.read_text(encoding="utf-8")
    # Personal absolute path must be stripped to basename only
    assert "/home/testuser" not in raw_txt
    assert "iso_a_q8_0.gguf" in raw_txt
    assert "\u2014" not in raw_txt

    loaded = load_cgem_recipe(out_file)
    assert loaded["ok"] is True
    assert loaded["contract"] == CGEM_RECIPE_CONTRACT
    assert loaded["sha384_valid"] is True
    assert loaded["recipe"]["manual_weights"] == {"iso_a": 0.7, "iso_b": 0.3}
    assert loaded["recipe"]["audition_tasks"][0]["title"] == "Custom Audition 1"

    # Tamper with file and verify SHA-384 detects the edit
    tampered = json.loads(raw_txt)
    tampered["name"] = "Tampered Name"
    out_file.write_text(json.dumps(tampered, indent=2), encoding="utf-8")
    loaded2 = load_cgem_recipe(out_file)
    assert loaded2["sha384_valid"] is False
    assert any("SHA-384" in w for w in loaded2["warnings"])


def test_cgem_recipe_export_blocks_embedded_secret(tmp_path: Path) -> None:
    bad_recipe = {
        "name": "Leaky Partner",
        "system_prompt": "Use token hf_abcdefghijklmnopqrstuvwxyz123456 to access hub.",
        "isotopes": [],
        "audition_tasks": [],
        "heldout_tasks": [],
    }
    with pytest.raises(ValueError, match="hygiene guard"):
        export_cgem_recipe(bad_recipe, tmp_path / "bad.cgem.json")


def test_pipeline_honors_loaded_recipe_manual_weights(tmp_path: Path) -> None:
    g1 = _write_tiny_q8_gguf(tmp_path / "iso_a.gguf", seed=11)
    g2 = _write_tiny_q8_gguf(tmp_path / "iso_b.gguf", seed=22)

    rec_file = tmp_path / "weighted.cgem.json"
    export_cgem_recipe(
        {
            "name": "Weighted Partner",
            "isotopes": [
                {"key": "iso_a", "path": str(g1)},
                {"key": "iso_b", "path": str(g2)},
            ],
            "use_manual_weights": True,
            "manual_weights": {"iso_a": 75.0, "iso_b": 25.0},
            "cgem": {"quant_type": "Q8_0"},
            "runtime": {"temperature": 0.35},
            "audition_tasks": [],
            "heldout_tasks": [],
        },
        rec_file,
    )
    loaded = load_cgem_recipe(rec_file)["recipe"]
    loaded["isotopes"] = [{"key": "iso_a", "path": str(g1)}, {"key": "iso_b", "path": str(g2)}]

    rep = run_isotope_fusion_pipeline(
        loaded,
        weights_root=tmp_path / "weights",
        skip_tournament=False,
        skip_quantize=True,
        skip_ollama_register=True,
        enforce_disk_guard=False,
    )
    assert rep["ok"] is True
    assert rep["weight_derivation"]["mode"] == "manual_override"
    assert rep["applied_weights"] == {"iso_a": 0.75, "iso_b": 0.25}


def test_hf_model_card_and_publish_dry_run_and_confirm(tmp_path: Path) -> None:
    reg = LabPartnerRegistry(tmp_path / "registry.json")
    gguf_file = _write_tiny_q8_gguf(tmp_path / "elena_v1.gguf", seed=7)
    rep_file = tmp_path / "elena_report.json"
    rep_file.write_text(json.dumps({"runtime_gguf": str(gguf_file)}), encoding="utf-8")

    reg.upsert_partner({
        "partner_id": "elena-vance",
        "name": "Elena Vance",
        "role_label": "Adversarial Reviewer & Fact Auditor",
        "desk_motto": "Report exact denominators and honest limits.",
        "architecture": "llama",
        "vendor_family": "llama",
        "generation": 1,
        "ollama_tag": "gem-partner-elena:latest",
        "ollama_latest": "gem-partner-elena:latest",
        "promoted_to_latest": True,
        "merged_tensors": 255,
        "nan_count": 0,
        "mean_rms_ratio": 1.0004,
        "applied_weights": {"/home/secretuser/models/iso_a.gguf": 0.6, "iso_b.gguf": 0.4},
        "heldout_mean_score": 96.5,
        "heldout_pass_count": 4,
        "heldout_n_tasks": 4,
        "mean_phi4": 0.912,
        "mean_a_tau": 1.15,
        "mcnemar": {"b01_post_wins": 2, "b10_pre_wins": 0, "mcnemar_exact_p": 0.5},
        "runtime_params": {"temperature": 0.25, "top_p": 0.9},
        "report_path": str(rep_file),
        "receipt_sha384": "a" * 96,
    })

    # Legacy namespace blocked
    legacy = publish_partner_to_huggingface("elena-vance", "Nicholas-Kloster/elena", registry=reg, dry_run=True)
    assert legacy["ok"] is False
    assert "blocked" in legacy["error"].lower()

    # Dry-run preview with optional GGUF
    dry = publish_partner_to_huggingface(
        "elena-vance",
        "Frontal-Lobe/elena-vance-gem",
        registry=reg,
        dry_run=True,
        include_gguf=True,
        token="hf_testtoken1234567890",
    )
    assert dry["ok"] is True
    assert dry["contract"] == HF_PUBLISH_CONTRACT
    assert dry["dry_run"] is True
    assert dry["hygiene"]["clean"] is True
    assert dry["token_available"] is True
    assert "hf_testtoken1234567890" not in json.dumps(dry)
    assert "/home/secretuser" not in dry["model_card_markdown"]
    assert "Nuclide Research |||" in dry["model_card_markdown"]
    assert "advisory_only=True" in dry["model_card_markdown"]
    assert "sentience_claimed=False" in dry["model_card_markdown"]
    assert "\u2014" not in dry["model_card_markdown"]
    staged_names = [f["path_in_repo"] for f in dry["files"]]
    assert staged_names == ["README.md", "recipe.cgem.json", "elena_v1.gguf"]

    # Confirmed publish with mocked upload_fn
    captured: dict = {}

    def fake_upload(*, repo_id, files, token, private):
        captured["repo_id"] = repo_id
        captured["files"] = [f["path_in_repo"] for f in files]
        captured["private"] = private
        return {"ok": True, "commit_url": f"https://huggingface.co/{repo_id}/commit/abc123"}

    pub = publish_partner_to_huggingface(
        "elena-vance",
        "Frontal-Lobe/elena-vance-gem",
        registry=reg,
        dry_run=False,
        private=True,
        token="hf_testtoken1234567890",
        upload_fn=fake_upload,
    )
    assert pub["ok"] is True
    assert pub["dry_run"] is False
    assert captured["repo_id"] == "Frontal-Lobe/elena-vance-gem"
    assert captured["files"] == ["README.md", "recipe.cgem.json"]
    assert captured["private"] is True

    # Registry persisted non-secret hf_published provenance
    saved = LabPartnerRegistry(tmp_path / "registry.json").get_partner("elena-vance")
    assert saved is not None
    assert saved["hf_published"]["repo_id"] == "Frontal-Lobe/elena-vance-gem"
    assert "hf_testtoken" not in json.dumps(saved)


def test_hf_publish_blocks_pii_in_partner_record(tmp_path: Path) -> None:
    reg = LabPartnerRegistry(tmp_path / "registry.json")
    reg.upsert_partner({
        "partner_id": "pii-partner",
        "name": "PII Partner",
        "role_label": "Contact admin@example.com for access",
        "desk_motto": "Normal motto",
        "architecture": "llama",
        "vendor_family": "llama",
        "ollama_tag": "pii:latest",
    })
    res = publish_partner_to_huggingface("pii-partner", "Frontal-Lobe/pii-test", registry=reg, dry_run=True)
    assert res["ok"] is False
    assert res["blocked_by_hygiene"] is True
    assert res["hygiene"]["clean"] is False


def test_cli_recipe_export_import_and_partner_publish_dry_run(tmp_path: Path, capsys) -> None:
    rec_path = tmp_path / "cli_test.cgem.json"
    rc = cli_main([
        "fuse", "export-recipe",
        "--out", str(rec_path),
        "--name", "CLI Reviewer",
        "--archetype", "skeptical_reviewer",
        "--weights", "60,40",
        "--json",
    ])
    assert rc == 0
    exp = json.loads(capsys.readouterr().out)
    assert exp["ok"] is True
    assert rec_path.is_file()

    rc2 = cli_main(["fuse", "import-recipe", str(rec_path), "--json"])
    assert rc2 == 0
    imp = json.loads(capsys.readouterr().out)
    assert imp["sha384_valid"] is True
    assert imp["recipe"]["name"] == "CLI Reviewer"

    reg_path = tmp_path / "reg.json"
    reg = LabPartnerRegistry(reg_path)
    reg.upsert_partner({
        "partner_id": "cli-reviewer",
        "name": "CLI Reviewer",
        "role_label": "Methodologist",
        "architecture": "llama",
        "vendor_family": "llama",
        "ollama_tag": "cli-rev:latest",
        "promoted_to_latest": True,
        "applied_weights": {"a.gguf": 0.5, "b.gguf": 0.5},
    })
    rc3 = cli_main([
        "partners", "publish", "cli-reviewer",
        "--repo", "Frontal-Lobe/cli-reviewer-gem",
        "--registry", str(reg_path),
        "--json",
    ])
    assert rc3 == 0
    pub = json.loads(capsys.readouterr().out)
    assert pub["ok"] is True
    assert pub["dry_run"] is True
    assert pub["hygiene"]["clean"] is True
