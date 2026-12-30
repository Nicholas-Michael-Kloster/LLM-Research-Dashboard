"""End-to-end & Counterexample F14 verification tests for Mixed-Precision Q4_0 + F16 LoRA Studio."""
from __future__ import annotations

from collections import namedtuple
import json
import os
from pathlib import Path
import struct

import numpy as np
import pytest

from caustic.cli import main as cli_main
from caustic.f16_lora_studio import (
    LORA_STARTER_DATASETS,
    audit_f14_adapter_retention,
    export_starter_jsonl,
    inspect_lora_environment,
    run_f16_lora_pipeline,
    run_synthetic_f14_proof,
    validate_lora_jsonl,
)
from caustic.gguf_patch import parse_gguf_header, quantize_q4_0_blocks
from caustic.isotope_fusion_studio import InsufficientDiskSpaceError, LabPartnerRegistry
from caustic.lauren_brain_merger import quantize_q8_0_array


def _write_synthetic_gguf(
    path: Path,
    *,
    ggml_type: int = 2,
    arch: str = "llama",
    seed: int = 7,
    mat_dims: tuple[int, int] = (64, 32),
) -> Path:
    """Create a valid GGUF v3 file with two 2D weight tensors (`Q4_0` or `Q8_0`) + 1D F32 norm."""
    rng = np.random.default_rng(seed)
    w_q = rng.normal(0.0, 0.04, size=(mat_dims[1], mat_dims[0])).astype(np.float32)
    w_v = rng.normal(0.0, 0.04, size=(mat_dims[1], mat_dims[0])).astype(np.float32)
    w_norm = rng.uniform(0.9, 1.1, size=(mat_dims[0],)).astype(np.float32)

    if ggml_type == 2:
        raw_q = quantize_q4_0_blocks(w_q)
        raw_v = quantize_q4_0_blocks(w_v)
    elif ggml_type == 8:
        raw_q = quantize_q8_0_array(w_q)
        raw_v = quantize_q8_0_array(w_v)
    else:
        raise ValueError(f"Unsupported synthetic type {ggml_type}")
    raw_norm = w_norm.tobytes()

    def _pack_str(s: str) -> bytes:
        b = s.encode("utf-8")
        return struct.pack("<Q", len(b)) + b

    kvs = [
        ("general.architecture", 8, _pack_str(arch)),
        ("general.alignment", 4, struct.pack("<I", 32)),
        ("tokenizer.chat_template", 8, _pack_str("{% for m in messages %}{{ m.content }}{% endfor %}")),
    ]
    align = 32

    def _align_up(v: int) -> int:
        return ((v + align - 1) // align) * align

    off0 = 0
    off1 = _align_up(len(raw_q))
    off2 = off1 + _align_up(len(raw_v))

    hdr = bytearray(b"GGUF")
    hdr.extend(struct.pack("<IQQ", 3, 3, len(kvs)))
    for k, vt, vb in kvs:
        hdr.extend(_pack_str(k))
        hdr.extend(struct.pack("<I", vt))
        hdr.extend(vb)

    # Tensor 0: blk.0.attn_q.weight (will be LoRA patched -> F16)
    hdr.extend(_pack_str("blk.0.attn_q.weight"))
    hdr.extend(struct.pack("<IQQIQ", 2, mat_dims[0], mat_dims[1], ggml_type, off0))
    # Tensor 1: blk.0.attn_v.weight (untouched -> must remain original ggml_type)
    hdr.extend(_pack_str("blk.0.attn_v.weight"))
    hdr.extend(struct.pack("<IQQIQ", 2, mat_dims[0], mat_dims[1], ggml_type, off1))
    # Tensor 2: blk.0.attn_norm.weight (untouched 1D F32)
    hdr.extend(_pack_str("blk.0.attn_norm.weight"))
    hdr.extend(struct.pack("<IQIQ", 1, mat_dims[0], 0, off2))

    hdr.extend(b"\x00" * (_align_up(len(hdr)) - len(hdr)))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as fh:
        fh.write(hdr)
        fh.write(raw_q)
        fh.write(b"\x00" * (_align_up(len(raw_q)) - len(raw_q)))
        fh.write(raw_v)
        fh.write(b"\x00" * (_align_up(len(raw_v)) - len(raw_v)))
        fh.write(raw_norm)
    return path


def _write_synthetic_lora_npz(
    path: Path,
    *,
    tensor_name: str = "blk.0.attn_q.weight",
    out_dim: int = 32,
    in_dim: int = 64,
    rank: int = 8,
    alpha: float = 16.0,
    dw_rms: float = 4e-4,
    seed: int = 99,
) -> Path:
    rng = np.random.default_rng(seed)
    a = rng.normal(0.0, 1.0, size=(rank, in_dim)).astype(np.float32)
    b = rng.normal(0.0, 1.0, size=(out_dim, rank)).astype(np.float32)
    dw = (b @ a) * (alpha / rank)
    cur_rms = float(np.sqrt(np.mean(dw.astype(np.float64) ** 2)))
    if cur_rms > 1e-12:
        b = (b * (dw_rms / cur_rms)).astype(np.float32)
    np.savez(path, **{f"{tensor_name}__A": a, f"{tensor_name}__B": b})
    return path


def test_f16_lora_hygiene_and_counterexample_f14_proof() -> None:
    src_dir = Path(__file__).resolve().parent.parent / "src" / "caustic"
    for fname in ("f16_lora_studio.py", "gguf_patch.py"):
        txt = (src_dir / fname).read_text(encoding="utf-8")
        assert "\u2014" not in txt, f"U+2014 em dash found in {fname}"
        assert "/home/cowboy" not in txt, f"Hardcoded personal path found in {fname}"

    proof = run_synthetic_f14_proof(dw_rms_target=4e-4, seed=42)
    assert proof["f14_erasure_detected"] is True
    assert proof["q4_0_cos_retention"] < 0.35
    assert proof["f16_cos_retention"] > 0.999
    assert proof["recommend_mixed_f16"] is True
    assert proof["constitutional"]["sentience_claimed"] is False


def test_jsonl_validator_starters_and_secret_rejection(tmp_path: Path) -> None:
    for ds_id in LORA_STARTER_DATASETS:
        out_p = tmp_path / f"{ds_id}.jsonl"
        res = export_starter_jsonl(ds_id, out_p)
        assert res["ok"] is True
        assert res["pair_count"] >= 4
        assert res["em_dash_rows"] == 0
        assert len(res["dataset_sha384"]) == 96

    # Supports instruction/output and OpenAI messages formats
    mixed = tmp_path / "mixed.jsonl"
    mixed.write_text(
        json.dumps({"instruction": "Define tau", "output": "Fixed floor threshold."}) + "\n"
        + json.dumps({"messages": [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello"}]}) + "\n",
        encoding="utf-8",
    )
    vm = validate_lora_jsonl(mixed)
    assert vm["ok"] is True
    assert vm["pair_count"] == 2

    # Rejects leaked secret tokens
    bad = tmp_path / "secret.jsonl"
    bad.write_text(
        json.dumps({"prompt": "key", "response": "hf_abcdefghijklmnopqrstuvwxyz123456"}) + "\n"
        + json.dumps({"prompt": "p2", "response": "ok"}) + "\n",
        encoding="utf-8",
    )
    vb = validate_lora_jsonl(bad)
    assert vb["ok"] is False
    assert len(vb["secret_hits"]) == 1


def test_end_to_end_mixed_f16_patch_q4_and_q8_disk_guard_and_partner_graduation(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    base_q4 = _write_synthetic_gguf(tmp_path / "base-q4_0.gguf", ggml_type=2, arch="llama", seed=11)
    base_q8 = _write_synthetic_gguf(tmp_path / "base-q8_0.gguf", ggml_type=8, arch="qwen35", seed=12)
    npz = _write_synthetic_lora_npz(tmp_path / "adapter.lora.npz", dw_rms=4e-4)

    # Counterexample F14 real-tensor audit
    audit = audit_f14_adapter_retention(base_q4, npz, alpha=16.0, rank=8)
    assert audit["ok"] is True
    assert audit["mean_q4_0_cos_retention"] < 0.35
    assert audit["mean_f16_cos_retention"] > 0.999
    assert audit["f14_erasure_tensors"] == 1

    # Fail-closed disk-space guard blocks low disk before creating output directory
    Usage = namedtuple("Usage", ["total", "used", "free"])
    with pytest.raises(InsufficientDiskSpaceError):
        run_f16_lora_pipeline(
            name="Blocked Low Disk",
            base_gguf=base_q4,
            npz_path=npz,
            weights_root=tmp_path / "low_out",
            skip_ollama_register=True,
            register_partner=False,
            disk_usage_fn=lambda _p: Usage(100 * 1024 ** 3, 100 * 1024 ** 3, 1024 * 1024),
        )
    assert not (tmp_path / "low_out" / "blocked-low-disk").exists()

    # Full Mixed-Precision Q4_0 + F16 patch + standalone F16 adapter + Lab Partner graduation
    reg_path = tmp_path / "partners.json"
    rep = run_f16_lora_pipeline(
        name="Elena F16 Specialist",
        base_gguf=base_q4,
        npz_path=npz,
        rank=8,
        alpha=16.0,
        permute_llama_qk=False,
        export_standalone_adapter=True,
        weights_root=tmp_path / "weights",
        registry_path=reg_path,
        register_partner=True,
        skip_ollama_register=True,
        disk_usage_fn=lambda _p: Usage(500 * 1024 ** 3, 100 * 1024 ** 3, 400 * 1024 ** 3),
    )
    assert rep["ok"] is True
    assert rep["patch_receipt"]["patched_tensors"] == 1
    assert rep["patch_receipt"]["mean_f16_cos_retention"] > 0.999
    assert rep["standalone_adapter"]["ok"] is True
    assert rep["standalone_adapter"]["verify_receipt"]["all_f16"] is True
    assert rep["standalone_adapter"]["verify_receipt"]["zero_chat_template"] is True

    # Verify patched GGUF kept untouched tensor in Q4_0 (type 2) and upgraded patched tensor to F16 (type 1)
    _kv, patched_tensors, _off, _raw = parse_gguf_header(Path(rep["out_gguf"]))
    assert patched_tensors["blk.0.attn_q.weight"][1] == 1  # F16
    assert patched_tensors["blk.0.attn_v.weight"][1] == 2  # Q4_0 verbatim
    assert patched_tensors["blk.0.attn_norm.weight"][1] == 0  # F32 verbatim

    # Verify Lab Partners bench graduation
    reg = LabPartnerRegistry(reg_path)
    partner = reg.get_partner("elena-f16-specialist")
    assert partner is not None
    assert partner["source"] == "mixed_f16_lora"
    assert partner["vendor_family"] == "llama"

    # Also verify Q8_0 base -> Mixed Q8_0 + F16 patching works
    rep_q8 = run_f16_lora_pipeline(
        name="Qwen Mixed F16",
        base_gguf=base_q8,
        npz_path=npz,
        rank=8,
        alpha=16.0,
        permute_llama_qk=False,
        export_standalone_adapter=False,
        weights_root=tmp_path / "weights",
        registry_path=reg_path,
        register_partner=True,
        skip_ollama_register=True,
        disk_usage_fn=lambda _p: Usage(500 * 1024 ** 3, 100 * 1024 ** 3, 400 * 1024 ** 3),
    )
    assert rep_q8["ok"] is True
    _kv8, t8, _o8, _r8 = parse_gguf_header(Path(rep_q8["out_gguf"]))
    assert t8["blk.0.attn_q.weight"][1] == 1  # F16
    assert t8["blk.0.attn_v.weight"][1] == 8  # Q8_0 verbatim
    # Bench now has 2 independent lineages (meta_llama + alibaba_qwen) -> gamma_ID = 0 ready!
    reg_reloaded = LabPartnerRegistry(reg_path)
    assert reg_reloaded.compute_bench_diversity()["cross_family_ready"] is True

    # CLI parity: lora env, f14-proof, starter, validate, patch
    assert cli_main(["lora", "env", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["patch_mode_ready"] is True

    assert cli_main(["lora", "f14-proof", "--json"]) == 0
    f14_cli = json.loads(capsys.readouterr().out)
    assert f14_cli["f14_erasure_detected"] is True and f14_cli["f16_cos_retention"] > 0.999

    st_file = tmp_path / "cli_starter.jsonl"
    assert cli_main(["lora", "starter", str(st_file), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    assert cli_main(["lora", "validate", str(st_file), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True


def test_gtk3_create_models_lora_engine_switcher_smoke(tmp_path: Path) -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No graphical display available for GTK3 widget smoke test")
    from caustic.gem_lab_partners_ui import GemIsotopeFusionStudioView

    view = GemIsotopeFusionStudioView(
        registry=LabPartnerRegistry(tmp_path / "gtk_lora_reg.json"),
        auto_import_existing=False,
    )
    view.create_widget.show_all()
    view.set_create_engine("lora")
    assert view.create_engine_stack.get_visible_child_name() == "lora"
    view._on_run_f14_proof()
    buf = view._txt_lora_log.get_buffer()
    log_txt = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
    assert "F14 PROOF" in log_txt and "Mixed-F16 cos=" in log_txt
    view.set_create_engine("fusion")
    assert view.create_engine_stack.get_visible_child_name() == "fusion"
