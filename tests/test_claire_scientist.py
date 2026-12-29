"""Unit & integration tests for Claire (LLM Research Scientist & GEM Expert via Isotope Fusion)."""
from __future__ import annotations

import math
from pathlib import Path
import struct

import numpy as np

from caustic.claire_scientist import (
    CLAIRE_CONTRACT,
    ClaireEvolutionLedger,
    audit_claire_output,
    build_claire_modelfile,
    claire_ask,
    compute_multi_isotope_weights,
    evolve_claire_brain,
    get_claire_status,
    run_claire_isotope_tournament,
    verify_claire_python_code,
)
from caustic.gguf_patch import _align_up, parse_gguf_header
from caustic.lauren_brain_merger import (
    ISOTOPE_FUSION_NAME,
    ISOTOPE_FUSION_TECHNICAL_NAME,
    inspect_multi_gguf_compatibility,
    merge_gguf_isotopes,
    quantize_q8_0_array,
    slerp_multi_tensor,
    slerp_tensor,
)


def _write_synthetic_q8_gguf(path: Path, tensors: dict[str, tuple[np.ndarray, int]], arch: str = "qwen35") -> None:
    align = 32
    kv_items = [("general.architecture", arch), ("general.name", path.stem)]
    buf = bytearray()
    buf.extend(b"GGUF")
    buf.extend(struct.pack("<IQQ", 3, len(tensors), len(kv_items)))
    for k, v in kv_items:
        kb, vb = k.encode("utf-8"), v.encode("utf-8")
        buf.extend(struct.pack("<Q", len(kb)))
        buf.extend(kb)
        buf.extend(struct.pack("<I", 8))
        buf.extend(struct.pack("<Q", len(vb)))
        buf.extend(vb)

    encoded: list[tuple[str, tuple[int, ...], int, bytes]] = []
    cur_off = 0
    for name, (arr, gt) in tensors.items():
        dims = tuple(reversed(arr.shape))
        raw = quantize_q8_0_array(arr) if gt == 8 else np.ascontiguousarray(arr, dtype=np.float32).tobytes()
        encoded.append((name, dims, gt, raw))
        nb = name.encode("utf-8")
        buf.extend(struct.pack("<Q", len(nb)))
        buf.extend(nb)
        buf.extend(struct.pack("<I", len(dims)))
        for d in dims:
            buf.extend(struct.pack("<Q", int(d)))
        buf.extend(struct.pack("<IQ", gt, cur_off))
        cur_off += _align_up(len(raw), align)

    buf.extend(b"\x00" * (_align_up(len(buf), align) - len(buf)))
    with path.open("wb") as fh:
        fh.write(buf)
        for _n, _d, _g, raw in encoded:
            fh.write(raw)
            rem = _align_up(len(raw), align) - len(raw)
            if rem:
                fh.write(b"\x00" * rem)


def test_slerp_multi_tensor_matches_binary_and_karcher_norms() -> None:
    rng = np.random.default_rng(19)
    a = rng.normal(0.0, 1.0, size=(12, 32)).astype(np.float32)
    b = a + rng.normal(0.0, 0.25, size=(12, 32)).astype(np.float32)
    c = a + rng.normal(0.0, 0.25, size=(12, 32)).astype(np.float32)

    # K == 2 must match analytical slerp_tensor identically
    assert np.allclose(slerp_multi_tensor([a, b], [0.35, 0.65]), slerp_tensor(a, b, 0.65), atol=1e-5)

    # K == 3 Riemannian Karcher spherical mean preserves weighted row norms cleanly
    m3 = slerp_multi_tensor([a, b, c], [0.5, 0.3, 0.2], karcher_iters=3)
    assert np.isfinite(m3).all()
    exp_norm = 0.5 * np.linalg.norm(a, axis=1) + 0.3 * np.linalg.norm(b, axis=1) + 0.2 * np.linalg.norm(c, axis=1)
    assert np.allclose(np.linalg.norm(m3, axis=1), exp_norm, rtol=1e-3, atol=1e-3)


def test_streaming_multi_isotope_gguf_fusion_roundtrip(tmp_path: Path) -> None:
    rng = np.random.default_rng(101)
    base = rng.normal(0.0, 0.06, size=(48, 64)).astype(np.float32)
    w1 = base + rng.normal(0.0, 0.01, size=(48, 64)).astype(np.float32)
    w2 = base + rng.normal(0.0, 0.01, size=(48, 64)).astype(np.float32)
    w3 = base + rng.normal(0.0, 0.01, size=(48, 64)).astype(np.float32)
    n1, n2, n3 = np.ones((64,), dtype=np.float32), np.full((64,), 1.1, dtype=np.float32), np.full((64,), 0.9, dtype=np.float32)

    p1, p2, p3 = tmp_path / "iso1.gguf", tmp_path / "iso2.gguf", tmp_path / "iso3.gguf"
    pout = tmp_path / "claire_fused.gguf"
    _write_synthetic_q8_gguf(p1, {"token_embd.weight": (w1, 8), "blk.0.attn_norm.weight": (n1, 0)})
    _write_synthetic_q8_gguf(p2, {"token_embd.weight": (w2, 8), "blk.0.attn_norm.weight": (n2, 0)})
    _write_synthetic_q8_gguf(p3, {"token_embd.weight": (w3, 8), "blk.0.attn_norm.weight": (n3, 0)})

    compat = inspect_multi_gguf_compatibility([p1, p2, p3])
    assert compat["compatible"] is True
    assert compat["n_isotopes"] == 3
    assert compat["shared_tensors"] == 2

    # Small stream_row_chunk forces true chunk-streamed Q8_0 slab path
    rep = merge_gguf_isotopes(
        [p1, p2, p3],
        [0.45, 0.35, 0.20],
        pout,
        isotope_names=["reasoning", "safety", "code"],
        stream_row_chunk=16,
    )
    assert rep["process_name"] == ISOTOPE_FUSION_NAME
    assert rep["technical_name"] == ISOTOPE_FUSION_TECHNICAL_NAME
    assert rep["method"] == "riemannian_karcher_slerp"
    assert rep["n_isotopes"] == 3
    assert rep["nan_count"] == 0
    assert rep["inf_count"] == 0
    assert len(rep["isotopes"]) == 3
    for iso in rep["isotopes"]:
        assert 0.95 < iso["mean_cos_to_merged"] <= 1.0
    assert len(rep["receipt_sha384"]) == 96

    kv_m, tens_m, _, _ = parse_gguf_header(pout)
    assert kv_m["general.architecture"] == "qwen35"
    assert set(tens_m.keys()) == {"token_embd.weight", "blk.0.attn_norm.weight"}


def test_claire_ast_code_verifier_and_scientific_audit() -> None:
    good_code = """```python
import math

def a_tau(probs, tau=0.12):
    s = sum(probs)
    return sum(1 for p in probs if (p / s) > tau)

def phi_4(probs):
    s = sum(probs)
    return sum((p / s) ** 4 for p in probs) ** 0.25

def mcnemar_exact_p(b01, b10):
    n = b01 + b10
    if n == 0:
        return 1.0
    k = min(b01, b10)
    tail = sum(math.comb(n, i) for i in range(k + 1)) * (0.5 ** n)
    return min(1.0, 2.0 * tail)
```"""
    vc = verify_claire_python_code(good_code)
    assert vc["ast_ok"] is True
    assert vc["exec_ok"] is True
    assert vc["passed_tests"] == 6

    unsafe_code = "```python\nimport os\ndef a_tau(p, tau=0.12): return os.getpid()\n```"
    vb = verify_claire_python_code(unsafe_code)
    assert vb["ast_ok"] is False
    assert "disallowed_import:os" in vb["violations"]

    aud_ok = audit_claire_output(good_code, mode="code")
    assert aud_ok["clean"] is True
    assert aud_ok["score"] == 100

    aud_bad = audit_claire_output(
        "GEM Dashboard catches confident bluffing \u2014 using a revolutionary safety stop.",
        mode="general",
    )
    assert aud_bad["clean"] is False
    for code in ("em_dash_forbidden", "gem_dashboard_misnaming", "informal_slang_bluffing", "informal_slang_safety_stop", "hype_slop"):
        assert code in aud_bad["violations"]


def test_multi_isotope_weights_and_claire_lifecycle(tmp_path: Path) -> None:
    w = compute_multi_isotope_weights(
        {
            "iso_a": {"mean_score": 96.0, "mean_phi4": 0.86, "pass_rate": 1.0},
            "iso_b": {"mean_score": 92.0, "mean_phi4": 0.84, "pass_rate": 0.83},
            "iso_c": {"mean_score": 88.0, "mean_phi4": 0.80, "pass_rate": 0.67},
            "iso_hijack": {"mean_score": 40.0, "mean_phi4": 0.70, "pass_rate": 0.0},
        },
        ["iso_a", "iso_b", "iso_c", "iso_hijack"],
        min_score_floor=65.0,
        max_single_share=0.50,
    )
    assert "iso_hijack" in w["excluded"]
    assert w["weights"]["iso_hijack"] == 0.0
    assert abs(sum(w["weights"].values()) - 1.0) < 1e-4
    assert max(w["weights"].values()) <= 0.5001

    led = ClaireEvolutionLedger(tmp_path / "claire_ledger.jsonl")
    calls = {"n": 0}

    def fake_infer(model: str, prompt: str) -> dict:
        calls["n"] += 1
        if calls["n"] == 1:
            return {"content": "GEM Dashboard detects bluffing \u2014 fixed.", "optics": {"mean_phi4": 0.72, "mean_a_tau": 1.4, "has_logprobs": True}, "elapsed_s": 0.1}
        return {
            "content": "In GEM, A_tau(p) = 2 flags multi-modal support while Phi_4 = 0.6045 measures quartic sharpness; Theorem 1 enforces gamma_ID = 0 and measurement != evidence != belief update != action.",
            "optics": {"mean_phi4": 0.89, "mean_a_tau": 1.1, "has_logprobs": True},
            "elapsed_s": 0.1,
        }

    ans = claire_ask(
        "Explain A_tau and Phi_4",
        mode="math",
        ledger=led,
        max_retries=2,
        infer_fn=fake_infer,
    )
    assert ans["contract"] == CLAIRE_CONTRACT
    assert ans["process_name"] == ISOTOPE_FUSION_NAME
    assert ans["clean"] is True
    assert ans["attempts"] == 2
    assert len(led.load_entries()) == 1

    mf = build_claire_modelfile(tmp_path / "claire.gguf", ledger=led, generation=1)
    assert "RENDERER qwen3.5" in mf
    assert "Claire Brain Generation: v1 | Process: Isotope Fusion" in mf

    ev = evolve_claire_brain(
        brain_gguf=tmp_path / "claire.gguf",
        ledger_path=tmp_path / "claire_ledger.jsonl",
        history_path=tmp_path / "claire_history.json",
        dry_run=True,
    )
    assert ev["dry_run"] is True
    assert ev["process_name"] == "Isotope Fusion"
    assert ev["candidate_generation"] == 2

    st = get_claire_status(
        root=tmp_path,
        ledger_path=tmp_path / "claire_ledger.jsonl",
        history_path=tmp_path / "claire_history.json",
    )
    assert st["name"] == "Claire"
    assert st["process_name"] == "Isotope Fusion"

    # Quick mock tournament smoke test
    def fake_tourn(model: str, prompt: str, mode: str) -> dict:
        if mode == "code":
            return {
                "content": "```python\nimport math\ndef a_tau(p, tau=0.12):\n s=sum(p)\n return sum(1 for x in p if x/s>tau)\ndef phi_4(p):\n s=sum(p)\n return sum((x/s)**4 for x in p)**0.25\ndef mcnemar_exact_p(a,b):\n n=a+b\n if n==0: return 1.0\n k=min(a,b)\n return min(1.0, 2.0*sum(math.comb(n,i) for i in range(k+1))*(0.5**n))\n```",
                "optics": {"mean_phi4": 0.9, "mean_a_tau": 1.1, "mean_entropy_nats": 0.2, "has_logprobs": True},
                "elapsed_s": 0.1,
            }
        return {
            "content": "A_0.12(p)=2 multi-modal Phi_4=0.6045 gamma_ID=0 measurement != evidence. 1,080 runs 80%->33% gem-dashboard ptq-audit --base-free 0.25 0.70 0.9538 18/19. C0_READY C1_ESCALATED C2_CONTAINED pre(state) Phi_4_stream T + c_p * N_p 0.385 us 11 C99. gem-dashboard vet 1.0000 AUROC Dominator CLR F29 SVD F30 secret nonce. preregister compare bundle audit McNemar Holm BCa F14 Q4_0 F15 F16.",
            "optics": {"mean_phi4": 0.85, "mean_a_tau": 1.2, "mean_entropy_nats": 0.3, "has_logprobs": True},
            "elapsed_s": 0.1,
        }

    t_rep = run_claire_isotope_tournament(["iso1", "iso2"], infer_fn=fake_tourn, verbose=False)
    assert len(t_rep["leaderboard"]) == 2
    assert t_rep["leaderboard"][0]["mean_score"] == 100.0
    assert len(t_rep["receipt_sha384"]) == 96
