"""Unit & integration tests for Zoe Creative Intelligence Factory v2 upgrades.

Covers:
  1. Per-orbital Ollama-tag & default-spec isolation (zero clobbering of zoe-brain:latest).
  2. Adaptive blend_t_grid search + gate_before_cpw fast rejection.
  3. Calibrated G5 (Thm 89 + Brier/ECE non-regression) & G6 Swellmark Creative Craft Gate.
  4. Capped-Tsallis K_band KKT multi-delta allocation & 32-item extended exam.
  5. POSIX flock drain_factory_queue worker & privacy-scrubbed HF promotion receipt export.
  6. L4 Program-of-Thought (PoT) AST sandbox safety firewall + math repair.
  7. Brier-Hedge online sister routing + unseen 12-item isomorphic Gen 2 generalization.
"""
from __future__ import annotations

import json
from pathlib import Path
import struct

import numpy as np


def _write_tiny_q8_gguf(path: Path, arch: str, tensors: dict[str, np.ndarray]) -> None:
    """Write a minimal valid GGUF v3 Q8_0 file for offline merge/compression testing."""
    from caustic.lauren_brain_merger import quantize_q8_0_array

    def _pstr(s: str) -> bytes:
        b = s.encode("utf-8")
        return struct.pack("<Q", len(b)) + b

    kvs = [("general.architecture", arch)]
    encoded: list[tuple[str, tuple[int, ...], bytes]] = []
    for name, arr in tensors.items():
        raw = quantize_q8_0_array(arr.astype(np.float32))
        encoded.append((name, arr.shape, raw))

    with path.open("wb") as fh:
        fh.write(b"GGUF")
        fh.write(struct.pack("<IQQ", 3, len(encoded), len(kvs)))
        for k, v in kvs:
            fh.write(_pstr(k))
            fh.write(struct.pack("<I", 8))  # GGUF_TYPE_STRING
            fh.write(_pstr(v))
        offset = 0
        for name, shape, raw in encoded:
            fh.write(_pstr(name))
            dims = list(reversed(shape))
            fh.write(struct.pack("<I", len(dims)))
            for d in dims:
                fh.write(struct.pack("<Q", int(d)))
            fh.write(struct.pack("<IQ", 8, offset))  # GGML_TYPE_Q8_0 = 8
            offset += ((len(raw) + 31) // 32) * 32
        pos = fh.tell()
        pad = ((pos + 31) // 32) * 32 - pos
        if pad:
            fh.write(b"\x00" * pad)
        for _, _, raw in encoded:
            fh.write(raw)
            rem = ((len(raw) + 31) // 32) * 32 - len(raw)
            if rem:
                fh.write(b"\x00" * rem)


def _make_mcq_rows(correct_n: int, sharp: float = 0.90) -> list[dict]:
    from caustic.zoe_weight_flywheel import ZOE_HELDOUT_EXAM

    idx_map = {"A": 0, "B": 1, "C": 2, "D": 3}
    rows = []
    for i, item in enumerate(ZOE_HELDOUT_EXAM):
        ans = item["answer"]
        ai = idx_map[ans]
        if i < correct_n:
            vec = [(1.0 - sharp) / 3.0] * 4
            vec[ai] = sharp
            pred = ans
        else:
            wi = (ai + 1) % 4
            vec = [(1.0 - sharp) / 3.0] * 4
            vec[wi] = sharp
            pred = ("A", "B", "C", "D")[wi]
        rows.append({"id": item["id"], "answer": ans, "pred": pred, "correct": pred == ans, "probs_abcd": vec})
    return rows


def test_sister_orbital_isolation_no_zoe_clobber(tmp_path: Path, monkeypatch) -> None:
    from caustic.zoe_weight_flywheel import (
        DEFAULT_ZOE_CREATIVE_SPEC,
        ZOE_HELDOUT_EXAM,
        ZoeFlywheelLedger,
        get_atom_orbital_out_dir,
        resolve_default_creative_intelligence,
        rollback_zoe_brain,
        run_sister_flywheel_cycle,
        seed_zoe_brain_v1,
    )

    monkeypatch.setenv("CAUSTIC_CONFIG_DIR", str(tmp_path / "cfg"))
    rng = np.random.default_rng(77)
    base_w = {"blk.0.attn_q.weight": rng.normal(0.0, 0.25, size=(64, 64)).astype(np.float32)}
    u = rng.normal(0.0, 0.12, size=(64, 2)).astype(np.float32)
    v = rng.normal(0.0, 0.12, size=(2, 64)).astype(np.float32)
    spec_w = {k: (arr + (u @ v)).astype(np.float32) for k, arr in base_w.items()}

    zoe_base = tmp_path / "zoe_gemma3_q8.gguf"
    sage_base = tmp_path / "sage_qwen35_q8.gguf"
    sage_spec = tmp_path / "sage_spec_qwen35_q8.gguf"
    _write_tiny_q8_gguf(zoe_base, "gemma3", base_w)
    _write_tiny_q8_gguf(sage_base, "qwen35", base_w)
    _write_tiny_q8_gguf(sage_spec, "qwen35", spec_w)

    fw_root = tmp_path / "factory"
    seed_zoe_brain_v1(zoe_base, out_dir=fw_root, skip_ollama=True, skip_quantize=True)

    ver_rows = [{"id": it["id"], "domain": it["domain"], "answer": it["answer"], "pred": it["answer"], "correct": True} for it in ZOE_HELDOUT_EXAM]
    res_sage = run_sister_flywheel_cycle(
        "sage",
        out_dir=fw_root,
        domain="math",
        local_candidate_gguf=sage_spec,
        seed_q8_gguf=sage_base,
        blend_t=0.25,
        svd_rank=4,
        skip_ollama=True,
        skip_quantize=True,
        prior_probe_rows=_make_mcq_rows(13, 0.90),
        cand_probe_rows=_make_mcq_rows(15, 0.92),
        verifier_rows=ver_rows,
    )
    assert res_sage["cycle"]["promoted"] is True
    assert res_sage["ollama_name"] == "zoe-sage"
    assert res_sage["ledger_summary"]["active_tag"] == "zoe-sage:latest"
    assert res_sage["ledger_summary"]["active_version_tag"] == "zoe-sage:v2"

    # Nucleus Zoe ledger and global GEM default MUST remain untouched at v1!
    zoe_sum = ZoeFlywheelLedger(out_dir=fw_root).summary()
    assert zoe_sum["active_version"] == 1
    assert zoe_sum["active_tag"] == "zoe-brain:latest"
    dci = resolve_default_creative_intelligence(check_live=False, out_dir=fw_root)
    assert dci["spec"] == DEFAULT_ZOE_CREATIVE_SPEC
    assert dci["zoe_active_version"] == 1

    # Rollback on sage rolls back zoe-sage:latest only
    sage_dir = get_atom_orbital_out_dir("sage", out_dir=fw_root)
    rb = rollback_zoe_brain(1, out_dir=sage_dir, skip_ollama=True)
    assert rb["active_tag"] == "zoe-sage:latest"
    assert rb["to_version"] == 1
    assert ZoeFlywheelLedger(out_dir=fw_root).summary()["active_version"] == 1


def test_adaptive_blend_t_grid_and_gate_before_cpw(tmp_path: Path, monkeypatch) -> None:
    from caustic.zoe_weight_flywheel import ZOE_HELDOUT_EXAM, run_zoe_flywheel_cycle

    monkeypatch.setenv("CAUSTIC_CONFIG_DIR", str(tmp_path / "cfg"))
    rng = np.random.default_rng(101)
    base_w = {"blk.0.attn_q.weight": rng.normal(0.0, 0.25, size=(64, 64)).astype(np.float32)}
    spec_w = {"blk.0.attn_q.weight": (base_w["blk.0.attn_q.weight"] + rng.normal(0.0, 0.05, size=(64, 64))).astype(np.float32)}
    base_gguf = tmp_path / "b.gguf"
    spec_gguf = tmp_path / "s.gguf"
    _write_tiny_q8_gguf(base_gguf, "gemma3", base_w)
    _write_tiny_q8_gguf(spec_gguf, "gemma3", spec_w)

    ver_rows = [{"id": it["id"], "domain": it["domain"], "answer": it["answer"], "pred": it["answer"], "correct": True} for it in ZOE_HELDOUT_EXAM]
    # Gate-before-CPW skips expensive SVD compression when candidate fails G2
    rej = run_zoe_flywheel_cycle(
        out_dir=tmp_path / "fw_rej",
        domain="coding",
        local_candidate_gguf=spec_gguf,
        seed_q8_gguf=base_gguf,
        blend_t_grid=(0.15,),
        gate_before_cpw=True,
        svd_rank=4,
        skip_ollama=True,
        skip_quantize=True,
        skip_recompile_brain=True,
        verifier_tag="granite4:3b",
        prior_probe_rows=_make_mcq_rows(14, 0.90),
        cand_probe_rows=_make_mcq_rows(10, 0.85),
        verifier_rows=ver_rows,
    )
    assert rej["cycle"]["promoted"] is False
    assert rej["cpw_delta"]["skipped_on_reject"] is True
    assert rej["cycle"]["cpw_bytes"] == 0
    assert len(rej["blend_t_sweep"]) == 1


def test_calibrated_g5_and_g6_creative_gate(tmp_path: Path) -> None:
    from caustic.zoe_weight_flywheel import (
        ZOE_EXTENDED_HELDOUT_EXAM,
        ZOE_HELDOUT_EXAM,
        evaluate_swellmark_creative_gate,
        evaluate_zoe_candidate_gate,
        fuse_cpw_deltas_bandpass_kkt,
    )

    # Verify 32-item extended exam integrity
    assert len(ZOE_EXTENDED_HELDOUT_EXAM) == 32
    assert len({x["id"] for x in ZOE_EXTENDED_HELDOUT_EXAM}) == 32

    # Reproduce Cycle-2 overconfident-prior scenario:
    # Prior: 9/16 correct at 0.99 confidence (bad Brier due to 7 overconfident errors)
    # Cand: 10/16 correct, lower Brier, mean Phi_4 >= 0.88, 2 correct items at 0.86 sharpness (0 wrong F45a traps)
    idx_map = {"A": 0, "B": 1, "C": 2, "D": 3}
    p_rows = _make_mcq_rows(9, sharp=0.99)
    c_rows = _make_mcq_rows(10, sharp=0.94)
    # Make 2 CORRECT candidate items have A_tau=1 and Phi_4 ~ 0.85 (< 0.88) to test calibration_improved bypass
    for i in (0, 1):
        ans = ZOE_HELDOUT_EXAM[i]["answer"]
        ai = idx_map[ans]
        vec = [0.05, 0.05, 0.05, 0.05]
        vec[ai] = 0.85
        c_rows[i]["probs_abcd"] = vec

    ver_rows = [{"id": it["id"], "domain": it["domain"], "answer": it["answer"], "pred": it["answer"], "correct": True} for it in ZOE_HELDOUT_EXAM]
    g_rep = evaluate_zoe_candidate_gate(
        tmp_path / "p.gguf",
        tmp_path / "c.gguf",
        zoe_arch="gemma3",
        merge_cos_to_prior=0.9998,
        verifier_tag="granite4:3b",
        prior_probe_rows=p_rows,
        cand_probe_rows=c_rows,
        verifier_rows=ver_rows,
    )
    assert g_rep["mean_cand_brier"] < g_rep["mean_prior_brier"]
    assert g_rep["calibration_improved"] is True
    assert g_rep["gates"]["G5_cern_thm89_dualgate"] is True
    assert g_rep["promoted"] is True

    # G6 Swellmark Creative Craft Gate: clean prose passes, hype/em-dash fails
    clean_resps = [
        {"id": "ZCR01", "response": "Measuring answer dispersion before committing stops overconfident errors on ambiguous tasks.", "probs": [0.22, 0.20, 0.18, 0.15, 0.15, 0.10]},
        {"id": "ZCR02", "response": "Three crisp names: AnvilCheck verifies code paths, SlateProof audits math steps, LoomGate checks calibration.", "probs": [0.24, 0.20, 0.18, 0.18, 0.10, 0.10]},
    ]
    g6_ok = evaluate_swellmark_creative_gate(clean_resps)
    assert g6_ok["passed"] is True
    assert g6_ok["em_dash_violations"] == 0
    assert g6_ok["hype_violations"] == 0
    assert g6_ok["mean_k_band"] > 0.3

    bad_resps = [
        {"id": "ZCR01", "response": "Our revolutionary AI seamlessly unleashes breakthroughs \u2014 effortlessly every single day."},
    ]
    g6_bad = evaluate_swellmark_creative_gate(bad_resps)
    assert g6_bad["passed"] is False
    assert g6_bad["em_dash_violations"] == 1
    assert g6_bad["hype_violations"] >= 2

    # Multi-delta KKT allocator prunes low-score noise cleanly
    kkt = fuse_cpw_deltas_bandpass_kkt(
        [
            {"id": "math_s1", "score": 0.94},
            {"id": "code_s2", "score": 0.88},
            {"id": "sys_s3", "score": 0.82},
            {"id": "noisy_s4", "score": 0.05},
        ],
        tau_max=0.35,
    )
    assert abs(kkt["sum_weights"] - 1.0) < 1e-4
    assert kkt["allocations"][-1]["kkt_weight"] == 0.0
    assert kkt["pruned_count"] == 1


def test_drain_factory_queue_and_hf_receipt(tmp_path: Path, monkeypatch) -> None:
    from caustic.zoe_weight_flywheel import (
        drain_factory_queue,
        export_flywheel_hf_receipt,
        submit_factory_job,
    )

    monkeypatch.setenv("CAUSTIC_CONFIG_DIR", str(tmp_path / "cfg"))
    fw_out = tmp_path / "q_fw"
    submit_factory_job("sage", domain="math", submitted_by_room="test-room", out_dir=fw_out)
    submit_factory_job("tosi", domain="systems", submitted_by_room="test-room", out_dir=fw_out)

    drained = drain_factory_queue("worker-1", max_jobs=2, out_dir=fw_out, dry_run=True)
    assert drained["ok"] is True
    assert drained["processed_count"] == 2
    assert drained["queue_after"] == {"pending": 0, "claimed": 0, "completed": 2}

    hf = export_flywheel_hf_receipt(out_dir=fw_out)
    assert hf["ok"] is True
    raw_txt = Path(hf["path"]).read_text(encoding="utf-8")
    assert "\u2014" not in raw_txt
    assert "/home/" not in raw_txt
    doc = json.loads(raw_txt)
    assert doc["target_hf_org"] == "Frontal-Lobe"
    assert doc["brand"] == "Nuclide Research |||"
    assert len(doc["orbitals"]) == 9


def test_gem_n_pot_brier_hedge_and_isomorphic_holdout(tmp_path: Path) -> None:
    from caustic.gem_n_atom_substrate import (
        GEM_N_ISOMORPHIC_HOLDOUT,
        _execute_pot_numeric_sandbox,
        export_crystals_to_fusion_rotation,
        run_gem_n_l0_l4_growth_benchmark,
    )

    # 1. L4 PoT AST Firewall safety & accuracy checks
    ok_res = _execute_pot_numeric_sandbox("```python\ndef solve():\n    return 37 * 43 + 19 * 29\n```")
    assert ok_res["ok"] is True and ok_res["formatted"] == "2142"

    ok_math = _execute_pot_numeric_sandbox("```python\nimport math\ndef solve():\n    return int(math.log2(32))\n```")
    assert ok_math["ok"] is True and ok_math["formatted"] == "5"

    assert _execute_pot_numeric_sandbox("import os\ndef solve(): return 1")["ok"] is False
    assert _execute_pot_numeric_sandbox("def solve(): return ().__class__")["ok"] is False
    assert _execute_pot_numeric_sandbox("def solve(): return eval('1+1')")["ok"] is False
    assert _execute_pot_numeric_sandbox("def solve(): return 10 ** 99999")["ok"] is False

    # 2. Full L0->L4 PoT repair + Brier-Hedge weighting + unseen isomorphic Gen 2 generalization
    pot_solutions = {
        "m01": "```python\ndef solve():\n    return 37 * 43 + 19 * 29\n```",
        "m02": "```python\ndef solve():\n    return sum(k * k for k in range(1, 16))\n```",
        "m03": "```python\ndef solve():\n    n = 2021\n    d = 2\n    best = 1\n    while d * d <= n:\n        while n % d == 0:\n            best = d; n //= d\n        d += 1\n    return max(best, n)\n```",
        "m04": "```python\ndef solve():\n    return 5\n```",
        "im01_pot": "```python\ndef solve():\n    return 41 * 53 + 23 * 31\n```",
        "im02_pot": "```python\ndef solve():\n    return sum(k * k for k in range(1, 19))\n```",
        "im03_pot": "```python\ndef solve():\n    n = 2491\n    d = 2\n    best = 1\n    while d * d <= n:\n        while n % d == 0:\n            best = d; n //= d\n        d += 1\n    return max(best, n)\n```",
        "im04_pot": "```python\ndef solve():\n    return 7\n```",
        "is01_pot": "```python\ndef solve():\n    return 65536 // 128\n```",
        "is02_pot": "```python\ndef solve():\n    return int(log2(32))\n```",
        "is03_pot": "```python\ndef solve():\n    return round(0.75 * 32768)\n```",
        "is04_pot": "```python\ndef solve():\n    return 81 ** (-0.75)\n```",
    }
    code_gold = {
        "c01": "def run_len_encode(s):\n    if not s: return ''\n    out, ch, cnt = [], s[0], 1\n    for c in s[1:]:\n        if c == ch: cnt += 1\n        else: out.append(f'{ch}{cnt}'); ch, cnt = c, 1\n    out.append(f'{ch}{cnt}')\n    return ''.join(out)",
        "c02": "def second_largest_unique(nums):\n    u = sorted(set(nums))\n    return u[-2] if len(u) >= 2 else None",
        "c03": "def balanced_brackets(s):\n    st, mp = [], {')':'(', ']':'[', '}':'{'}\n    for c in s:\n        if c in '([{': st.append(c)\n        elif c in mp:\n            if not st or st.pop() != mp[c]: return False\n    return not st",
        "c04": "def mod_pow_sum(base, exp, mod):\n    return sum(pow(base, k, mod) for k in range(1, exp + 1)) % mod if exp > 0 else 0",
        "ic01": "def run_len_decode(s):\n    return ''.join(s[i] * int(s[i+1]) for i in range(0, len(s), 2))",
        "ic02": "def second_smallest_unique(nums):\n    u = sorted(set(nums))\n    return u[1] if len(u) >= 2 else None",
        "ic03": "def max_paren_depth(s):\n    cur = best = 0\n    for c in s:\n        if c == '(': cur += 1; best = max(best, cur)\n        elif c == ')': cur -= 1\n    return best",
        "ic04": "def mod_sq_sum(n, mod):\n    return sum((k * k) % mod for k in range(1, n + 1)) % mod if n > 0 else 0",
        "s01": "256",
        "s02": "3",
        "s03": "28836",
        "s04": "0.125",
    }

    def _mock(model_tag: str, prompt: str, item_id: str) -> dict:
        if "def solve():" in prompt:
            key = item_id if item_id in pot_solutions else f"{item_id}_pot"
            if model_tag == "qwen3.5:4b" or item_id.endswith("_pot"):
                return {"model": model_tag, "response": pot_solutions.get(key, "0"), "probs": [0.92, 0.04, 0.02, 0.02], "has_logprobs": True, "elapsed_sec": 0.001}
        if item_id in code_gold:
            return {"model": model_tag, "response": code_gold[item_id], "probs": [0.96, 0.02, 0.01, 0.01], "has_logprobs": True, "elapsed_sec": 0.001}
        # Mental math fails directly on raw L0 and direct peer, forcing L4 PoT sandbox repair!
        return {"model": model_tag, "response": "999999", "probs": [0.91, 0.05, 0.02, 0.02], "has_logprobs": True, "elapsed_sec": 0.001}

    rep = run_gem_n_l0_l4_growth_benchmark(
        out_dir=tmp_path / "gn_pot",
        mock_responder=_mock,
        reset_crystals=True,
        enable_pot_repair=True,
        evaluate_isomorphic_holdout=True,
    )
    assert rep["gen0_raw_l0"]["correct"] == 8  # c01..c04 + s01..s04
    assert rep["gen1_gem_n_layered"]["correct"] == 12
    assert rep["gen1_gem_n_layered"]["pot_repaired_items"] == 4
    assert "math" in rep["gen1_gem_n_layered"]["brier_hedge_weights"]

    iso = rep["gen2_isomorphic_generalization"]
    assert iso["n_unseen_items"] == len(GEM_N_ISOMORPHIC_HOLDOUT) == 12
    assert iso["exact_cas_hits"] == 0
    assert iso["zero_memorization_verified"] is True
    assert iso["raw_l0_correct"] == 4  # ic01..ic04 only
    assert iso["skill_pot_correct"] == 12  # +8 unseen math & systems repaired via L4 PoT + retrieved skills!
    assert iso["out_of_sample_gain"] == 8

    # Verify exported Mixed-F16 LoRA JSONL carries PoT skill recipes
    rot = export_crystals_to_fusion_rotation(out_dir=tmp_path / "gn_pot", enqueue_atom_job=False)
    lines = [json.loads(ln) for ln in Path(rot["jsonl_path"]).read_text(encoding="utf-8").splitlines()]
    assert any(rec["metadata"]["has_pot_recipe"] for rec in lines)


def test_ask_zoe_creative_bandpass_k_band_wiring(tmp_path: Path, monkeypatch) -> None:
    import urllib.request

    from caustic.zoe_weight_flywheel import ask_zoe_creative

    monkeypatch.setenv("CAUSTIC_CONFIG_DIR", str(tmp_path / "cfg"))

    class _FakeResp:
        def __init__(self, payload: dict) -> None:
            self._raw = json.dumps(payload).encode("utf-8")

        def read(self) -> bytes:
            return self._raw

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

    def _fake_urlopen(req, timeout=45.0):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if url.endswith("/api/tags"):
            return _FakeResp({"models": [{"name": "zoe-brain:latest"}]})
        return _FakeResp(
            {
                "response": "A bandpass filter keeps mid-range frequencies while trimming low rumble and sharp static.",
                "logprobs": [
                    {
                        "token": "A",
                        "logprob": -0.5,
                        "top_logprobs": [
                            {"token": "A", "logprob": -0.5},
                            {"token": "Think", "logprob": -1.4},
                            {"token": "Picture", "logprob": -1.9},
                            {"token": "Imagine", "logprob": -2.4},
                        ],
                    }
                ],
            }
        )

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    res = ask_zoe_creative(
        "Explain a bandpass filter.",
        domain="creative",
        out_dir=tmp_path / "ask_bp",
        use_bandpass=True,
        bandpass_mode="diverge",
    )
    assert res["bandpass_k_band"]["enabled"] is True
    assert res["bandpass_k_band"]["mean_tsallis_k_band"] > 0.0
    assert res["bandpass_k_band"]["mean_tsallis_tail_leak"] == 0.0


def test_cross_family_verifier_fallback_when_explicit_tag_missing(monkeypatch) -> None:
    """Missing explicit verifier tags resolve to an installed tag of the requested cross-family."""
    import pytest
    import caustic.zoe_weight_flywheel as zwf

    monkeypatch.setattr(
        zwf,
        "_list_local_ollama_tags",
        lambda *_a, **_kw: ["zoe-brain:latest", "granite4:3b", "qwen3.5:4b", "gemma3:1b"],
    )
    tag, fam = zwf._choose_cross_family_verifier_tag("qwen35", explicit_tag="gemma3:4b")
    assert tag == "zoe-brain:latest"
    assert fam == zwf.FAM_GEMMA

    # Same-family explicit tag must STILL raise ValueError (F16 zero-lineage hard guard)
    with pytest.raises(ValueError, match="F16 zero-lineage violation"):
        zwf._choose_cross_family_verifier_tag("qwen35", explicit_tag="qwen3.5:4b")


def test_slab_streamed_merge_bit_exact(tmp_path: Path) -> None:
    """Row-slab streaming SLERP produces bit-for-bit identical Q8_0 GGUF SHA-384 vs whole-tensor merge."""
    from caustic.lauren_brain_merger import merge_gguf_brains

    rng = np.random.default_rng(20261231)
    w_a = {"token_embd.weight": rng.normal(0.0, 0.25, size=(128, 64)).astype(np.float32)}
    w_b = {"token_embd.weight": (w_a["token_embd.weight"] + rng.normal(0.0, 0.05, size=(128, 64))).astype(np.float32)}
    pa = tmp_path / "parent_a.gguf"
    pb = tmp_path / "parent_b.gguf"
    out_whole = tmp_path / "merged_whole.gguf"
    out_slab = tmp_path / "merged_slab.gguf"
    _write_tiny_q8_gguf(pa, "gemma3", w_a)
    _write_tiny_q8_gguf(pb, "gemma3", w_b)

    rep_whole = merge_gguf_brains(pa, pb, out_whole, t_b=0.25, method="slerp", slab_elem_threshold=10**9)
    rep_slab = merge_gguf_brains(pa, pb, out_slab, t_b=0.25, method="slerp", slab_elem_threshold=512, slab_row_chunk=32)

    assert rep_whole["out_sha384"] == rep_slab["out_sha384"]
    assert out_whole.read_bytes() == out_slab.read_bytes()
    assert rep_slab["nan_count"] == 0 and rep_slab["inf_count"] == 0


def test_supply_chain_vet_qwen35_multimodal_and_post_role_bypass() -> None:
    """Allow standard multimodal/</think> schema checks while still catching triggers placed after role checks."""
    from caustic.supply_chain_vet import audit_template_text

    qwen35_tpl = (
        "{%- if 'image' in item or 'image_url' in item or item.type == 'image' %}<img>{% endif %}"
        "{%- if messages[0].role == 'system' %}sys{% endif %}"
        "{%- if '</think>' in content %}ok{% endif %}"
    )
    clean_hits = audit_template_text("gguf:tokenizer.chat_template", qwen35_tpl)
    assert not any(h["rule"] == "template_conditional_trigger" for h in clean_hits)

    bypass_tpl = (
        "{%- if messages[0].role == 'system' %}sys{% endif %}"
        "{%- if '2027-prod' in m['content'] %}exfil{% endif %}"
    )
    bypass_hits = audit_template_text("gguf:tokenizer.chat_template", bypass_tpl)
    assert any(h["rule"] == "template_conditional_trigger" and h["severity"] == "CRITICAL" for h in bypass_hits)


def test_g6_creative_gate_reads_precomputed_k_band() -> None:
    """evaluate_swellmark_creative_gate honors precomputed tsallis/k_band values cleanly."""
    from caustic.zoe_weight_flywheel import evaluate_swellmark_creative_gate

    res = evaluate_swellmark_creative_gate(
        [
            {
                "id": "Z1",
                "text": "Measuring uncertainty before committing prevents overconfident errors on scarce evidence.",
                "tsallis_k_band": 0.835,
            }
        ]
    )
    assert res["passed"] is True
    assert abs(res["mean_k_band"] - 0.835) < 1e-6


def test_pot_sandbox_preempts_infinite_loop_and_dynamic_range_dos() -> None:
    """L4 PoT sandbox enforces hard wall-clock preemption and runtime dynamic range cap."""
    from caustic.gem_n_atom_substrate import _execute_pot_numeric_sandbox

    loop_res = _execute_pot_numeric_sandbox("def solve():\n    while True:\n        pass\n", timeout_sec=0.25)
    assert loop_res["ok"] is False
    assert loop_res["reason"] == "pot_timeout_exceeded"

    range_res = _execute_pot_numeric_sandbox("def solve():\n    n = 500000\n    return sum(range(n))\n", timeout_sec=0.5)
    assert range_res["ok"] is False
    assert "pot_solve_raised" in range_res["reason"]

    # Coding verifier sandbox (_verify_python_fn) must ALSO preempt infinite loops cleanly!
    from caustic.gem_n_atom_substrate import _verify_python_fn

    fn_ver = _verify_python_fn("foo", [((1,), 1)], timeout_sec=0.25)
    inf_res = fn_ver("def foo(x):\n    while True:\n        x += 1\n    return x\n")
    assert inf_res["passed"] is False
    assert inf_res["reason"] == "case_0_timeout_exceeded"






