"""Unit & integration tests for Lauren (Lead Marketing, Website & Graphic Design Director)."""
from __future__ import annotations

import json
import math
from pathlib import Path
import struct

import numpy as np

from caustic.gguf_patch import _align_up, parse_gguf_header
from caustic.lauren_brain_merger import (
    ISOTOPE_FUSION_NAME,
    ISOTOPE_FUSION_TECHNICAL_NAME,
    dequant_q8_0_array,
    inspect_gguf_merge_compatibility,
    merge_gguf_brains,
    quantize_q8_0_array,
    slerp_tensor,
)
from caustic.lauren_director import (
    LaurenEvolutionLedger,
    audit_lauren_output,
    audit_web_design_artifact,
    build_lauren_modelfile,
    compute_gem_merge_weights,
    compute_gem_token_optics,
    evolve_lauren_brain,
    get_lauren_status,
    lauren_ask,
    run_lauren_teacher_duel,
)


def _write_synthetic_q8_gguf(path: Path, tensors: dict[str, tuple[np.ndarray, int]], arch: str = "qwen35") -> None:
    """Create a minimal valid GGUF v3 file with F32 (0) and Q8_0 (8) tensors."""
    align = 32
    kv_items = [
        ("general.architecture", arch),
        ("general.name", path.stem),
    ]
    buf = bytearray()
    buf.extend(b"GGUF")
    buf.extend(struct.pack("<IQQ", 3, len(tensors), len(kv_items)))
    for k, v in kv_items:
        kb = k.encode("utf-8")
        vb = v.encode("utf-8")
        buf.extend(struct.pack("<Q", len(kb)))
        buf.extend(kb)
        buf.extend(struct.pack("<I", 8))  # string
        buf.extend(struct.pack("<Q", len(vb)))
        buf.extend(vb)

    encoded: list[tuple[str, tuple[int, ...], int, bytes]] = []
    cur_off = 0
    for name, (arr, gt) in tensors.items():
        # GGUF dims are reversed relative to NumPy row-major shape
        dims = tuple(reversed(arr.shape))
        if gt == 8:
            raw = quantize_q8_0_array(arr)
        elif gt == 0:
            raw = np.ascontiguousarray(arr, dtype=np.float32).tobytes()
        else:
            raise ValueError(gt)
        encoded.append((name, dims, gt, raw))
        nb = name.encode("utf-8")
        buf.extend(struct.pack("<Q", len(nb)))
        buf.extend(nb)
        buf.extend(struct.pack("<I", len(dims)))
        for d in dims:
            buf.extend(struct.pack("<Q", int(d)))
        buf.extend(struct.pack("<IQ", gt, cur_off))
        cur_off += _align_up(len(raw), align)

    pad_hdr = _align_up(len(buf), align) - len(buf)
    buf.extend(b"\x00" * pad_hdr)

    with path.open("wb") as fh:
        fh.write(buf)
        for _name, _dims, _gt, raw in encoded:
            fh.write(raw)
            rem = _align_up(len(raw), align) - len(raw)
            if rem:
                fh.write(b"\x00" * rem)


def test_q8_0_roundtrip_high_cosine_retention() -> None:
    rng = np.random.default_rng(7)
    w = rng.normal(0.0, 0.08, size=(16, 64)).astype(np.float32)
    raw = quantize_q8_0_array(w)
    w_back = dequant_q8_0_array(raw, w.shape)
    cos = float(np.dot(w.ravel(), w_back.ravel()) / (np.linalg.norm(w) * np.linalg.norm(w_back)))
    assert cos > 0.9998
    assert w_back.shape == w.shape


def test_slerp_preserves_endpoints_and_row_norms() -> None:
    rng = np.random.default_rng(11)
    a = rng.normal(0.0, 1.0, size=(8, 32)).astype(np.float32)
    b = rng.normal(0.0, 1.0, size=(8, 32)).astype(np.float32)
    assert np.allclose(slerp_tensor(a, b, 0.0), a)
    assert np.allclose(slerp_tensor(a, b, 1.0), b)
    mid = slerp_tensor(a, b, 0.5)
    assert np.isfinite(mid).all()
    na = np.linalg.norm(a, axis=1)
    nb = np.linalg.norm(b, axis=1)
    nm = np.linalg.norm(mid, axis=1)
    expected = 0.5 * (na + nb)
    assert np.allclose(nm, expected, rtol=1e-3, atol=1e-3)


def test_streaming_gguf_slerp_merge_roundtrip(tmp_path: Path) -> None:
    rng = np.random.default_rng(42)
    wa = rng.normal(0.0, 0.05, size=(32, 64)).astype(np.float32)
    wb = wa + rng.normal(0.0, 0.02, size=(32, 64)).astype(np.float32)
    na = np.ones((64,), dtype=np.float32)
    nb = np.full((64,), 1.2, dtype=np.float32)

    pa = tmp_path / "parent_a.gguf"
    pb = tmp_path / "parent_b.gguf"
    pm = tmp_path / "lauren_merged.gguf"
    _write_synthetic_q8_gguf(pa, {"blk.0.attn_q.weight": (wa, 8), "blk.0.attn_norm.weight": (na, 0)})
    _write_synthetic_q8_gguf(pb, {"blk.0.attn_q.weight": (wb, 8), "blk.0.attn_norm.weight": (nb, 0)})

    compat = inspect_gguf_merge_compatibility(pa, pb)
    assert compat["compatible"] is True
    assert compat["shared_tensors"] == 2

    rep = merge_gguf_brains(pa, pb, pm, t_b=0.4, method="slerp")
    assert rep["process_name"] == ISOTOPE_FUSION_NAME == "Isotope Fusion"
    assert rep["technical_name"] == ISOTOPE_FUSION_TECHNICAL_NAME == "Calibration-Guided Evolutionary Merging (CGEM)"
    assert rep["merged_tensors"] == 2
    assert rep["nan_count"] == 0
    assert rep["inf_count"] == 0
    assert 0.90 < rep["mean_cos_to_parent_a"] < 1.0
    assert 0.90 < rep["mean_cos_to_parent_b"] < 1.0
    assert len(rep["receipt_sha384"]) == 96

    kv_m, tens_m, _off_m, _ = parse_gguf_header(pm)
    assert kv_m["general.architecture"] == "qwen35"
    assert set(tens_m.keys()) == {"blk.0.attn_q.weight", "blk.0.attn_norm.weight"}


def test_gem_token_optics_and_merge_weights() -> None:
    entries = [
        {"token": "GEM", "logprob": math.log(0.8), "top_logprobs": [{"token": "GEM", "logprob": math.log(0.8)}, {"token": "AI", "logprob": math.log(0.15)}]},
        {"token": "runs", "logprob": math.log(0.5), "top_logprobs": [{"token": "runs", "logprob": math.log(0.5)}, {"token": "is", "logprob": math.log(0.3)}]},
    ]
    opt = compute_gem_token_optics(entries, tau=0.12)
    assert opt["has_logprobs"] is True
    assert opt["n_tokens"] == 2
    assert opt["mean_a_tau"] == 2.0
    assert 0.5 < opt["mean_phi4"] < 0.9
    assert opt["mean_entropy_nats"] > 0.4

    blend = compute_gem_merge_weights(
        {
            "web": {"mean_score": 92.0, "mean_phi4": 0.85, "pass_rate": 0.83},
            "gfx": {"mean_score": 84.0, "mean_phi4": 0.80, "pass_rate": 0.67},
        },
        teacher_a="web",
        teacher_b="gfx",
    )
    assert 0.25 <= blend["t_b"] <= 0.75
    assert abs((blend["weight_a"] + blend["weight_b"]) - 1.0) < 1e-3
    assert blend["weight_a"] > blend["weight_b"]


def test_audit_web_design_and_lauren_gates() -> None:
    clean_html = (
        '<section class="band"><article class="card"><h3>Inspect</h3><p>0.38 us C gate.</p>'
        '<a class="cta" href="/gem/">Run</a></article></section>\n'
        '```css\n.band { background: #0B0B0D; display: grid; grid-template-columns: repeat(3, 1fr); }\n'
        '.card { background: #14161D; border-top: 2px solid #60A5FA; } .pink { color: #F472B6; }\n'
        '.cta { min-height: 44px; }\n```'
    )
    res_ok = audit_web_design_artifact(clean_html, mode="design")
    assert res_ok["clean"] is True
    assert res_ok["score"] == 100

    bad_html = '<div style="color:red" onclick="x()"><svg><ellipse cx="1" cy="1"/></svg>https://cdn.jsdelivr.net/a.js \u2014 GEM Dashboard $99</div>'
    res_bad = audit_web_design_artifact(bad_html, mode="design")
    assert res_bad["clean"] is False
    for code in ("em_dash_forbidden", "external_cdn_forbidden", "inline_style_attr_forbidden", "inline_event_handler_forbidden", "svg_ellipse_forbidden", "gem_dashboard_misnaming", "currency_price_tag_forbidden"):
        assert code in res_bad["violations"]


def test_lauren_ledger_ask_retry_duel_and_dry_evolve(tmp_path: Path) -> None:
    led = LaurenEvolutionLedger(tmp_path / "ledger.jsonl")
    e1 = led.append_entry(
        kind="human_feedback",
        mode="card",
        prompt="Write security card",
        output="Scan downloaded GGUF checkpoints at zero tokens before loading, catch unknown backdoors live at 1.0000 AUROC, and block 100% of hidden shell calls.",
        score=100,
        clean=True,
        source_model="lauren:v1",
        rating=5,
        note="Crisp and bold",
    )
    e2 = led.append_entry(
        kind="human_feedback",
        mode="card",
        prompt="Bad draft",
        output="Welcome to our revolutionary tool!",
        score=40,
        clean=False,
        source_model="lauren:v1",
        rating=1,
        note="Too generic",
    )
    assert e2["prev_sha384"] == e1["entry_sha384"]
    ex = led.retrieve_exemplars(mode="card", limit=2)
    assert len(ex) == 1
    assert ex[0]["seq"] == 1

    # Mock auto-refine: attempt 1 fails with em-dash, attempt 2 succeeds cleanly
    calls = {"n": 0}

    def fake_infer(model: str, prompt: str) -> dict:
        calls["n"] += 1
        if calls["n"] == 1:
            return {"content": "Scan GGUF checkpoints \u2014 block 100% of hidden shell calls.", "optics": {"mean_phi4": 0.7}, "elapsed_s": 0.1}
        return {
            "content": "Scan downloaded GGUF checkpoints at zero tokens before loading, catch unknown backdoors live at 1.0000 AUROC, and block 100% of hidden shell calls.",
            "optics": {"mean_phi4": 0.91, "mean_a_tau": 1.1, "has_logprobs": True},
            "elapsed_s": 0.1,
        }

    ans = lauren_ask(
        "Write security card",
        mode="card",
        format_kind="card",
        ledger=led,
        max_retries=2,
        infer_fn=fake_infer,
    )
    assert ans["clean"] is True
    assert ans["attempts"] == 2
    assert ans["exemplars_used"] == 1
    assert len(led.load_entries()) == 3

    # Test duel + modelfile + dry-run evolve
    def fake_duel_infer(model: str, prompt: str, mode: str) -> dict:
        if mode == "svg":
            return {"content": '<svg viewBox="0 0 640 240"><rect width="640" height="240" fill="#0B0B0D"/><text x="20" y="40" fill="#60A5FA">Core 0</text><text x="220" y="40" fill="#F472B6">Core 3</text></svg>', "optics": {"mean_phi4": 0.85, "mean_a_tau": 1.2, "mean_entropy_nats": 0.3, "has_logprobs": True}, "elapsed_s": 0.2}
        if mode == "design":
            return {"content": '<section class="b"><article class="c"><h3>Inspect</h3><p>0.38 us C gate.</p><a class="btn" href="/gem/">Run</a></article></section><style>.b{background:#0B0B0D;display:grid;grid-template-columns:repeat(3,1fr)}.c{background:#14161D;color:#60A5FA;border-color:#F472B6}.btn{min-height:44px}</style>', "optics": {"mean_phi4": 0.88, "mean_a_tau": 1.1, "mean_entropy_nats": 0.2, "has_logprobs": True}, "elapsed_s": 0.2}
        return {"content": "Scan downloaded GGUF checkpoints at zero tokens before loading, catch unknown backdoors live at 1.0000 AUROC, and block 100% of hidden shell calls.", "optics": {"mean_phi4": 0.82, "mean_a_tau": 1.3, "mean_entropy_nats": 0.4, "has_logprobs": True}, "elapsed_s": 0.2}

    duel = run_lauren_teacher_duel(["mA", "mB"], infer_fn=fake_duel_infer, verbose=False)
    assert len(duel["leaderboard"]) == 2
    assert len(duel["receipt_sha384"]) == 96

    mf = build_lauren_modelfile(tmp_path / "brain.gguf", ledger=led, generation=2)
    assert "RENDERER qwen3.5" in mf
    assert "Lauren Brain Generation: v2" in mf

    ev = evolve_lauren_brain(
        brain_gguf=tmp_path / "brain.gguf",
        ledger_path=tmp_path / "ledger.jsonl",
        history_path=tmp_path / "history.json",
        dry_run=True,
    )
    assert ev["process_name"] == "Isotope Fusion"
    assert ev["technical_name"] == "Calibration-Guided Evolutionary Merging (CGEM)"
    assert ev["dry_run"] is True
    assert ev["candidate_generation"] == 2
    assert ev["ledger_entries"] == 3

    st = get_lauren_status(
        root=tmp_path,
        ledger_path=tmp_path / "ledger.jsonl",
        history_path=tmp_path / "history.json",
    )
    assert st["process_name"] == "Isotope Fusion"
    assert st["technical_name"] == "Calibration-Guided Evolutionary Merging (CGEM)"
