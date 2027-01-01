"""GEM 3D Model Tomography Observatory v2.0 Math, API, CLI & Security Tests."""
from __future__ import annotations

import json
import math
from pathlib import Path
import struct
import urllib.request

import numpy as np
import pytest

from caustic.gem_tomography_engine import (
    build_tomography_snapshot,
    compute_simplex_metrics,
)
from caustic.gem_tomography_math import (
    TOMOGRAPHY_MATH_CONTRACT,
    analyze_gguf_quantization_distortion,
    compute_conformal_abstention_gate,
    compute_cross_model_diff,
    compute_layer_trajectory,
    compute_radon_fbp,
    compute_spectral_tomography,
    export_tomography_stl_bytes,
    simulate_counterfactual_knockout,
    verify_sympy_tomography_proofs,
)
from caustic.gem_tomography_view import GemTomographyServer


def test_sympy_tomography_proofs_t1_t12_zero_residual() -> None:
    rep = verify_sympy_tomography_proofs()
    assert rep["contract"] == TOMOGRAPHY_MATH_CONTRACT
    assert rep["all_proved"] is True
    assert rep["proved_count"] == 12
    assert rep["total_count"] == 12
    assert rep["total_symbolic_checks"] >= 42
    assert rep["advisory_only"] is True
    assert rep["clinical_action_authorized"] is False
    assert rep["sentience_claimed"] is False
    assert len(rep["sha384"]) == 96
    for k, v in rep["proofs"].items():
        assert v["proved"] is True, f"Failed {k}"
        for rk, rv in v["residuals"].items():
            assert rv == "0", f"Non-zero residual {k}.{rk}={rv}"


def test_logprob_normalization_bugfix_and_math_v2_snapshot() -> None:
    # Raw negative logprobs (Ollama/vLLM/OpenAI style) must normalize via log-sum-exp!
    m_sharp = compute_simplex_metrics({"Paris": -0.08, "Lyon": -3.2, "Nice": -4.1}, tau=0.12)
    assert m_sharp["a_tau"] == 1
    assert m_sharp["phi4"] > 0.85
    assert m_sharp["top1_prob"] > 0.90
    assert m_sharp["top_tokens"][0]["token"] == "Paris"

    m_multi = compute_simplex_metrics(
        [{"token": "A", "logprob": -1.1}, {"token": "B", "logprob": -1.15}, {"token": "C", "logprob": -1.2}],
        tau=0.12,
    )
    assert m_multi["a_tau"] == 3
    assert 0.30 < m_multi["phi4"] < 0.60

    events = [
        {"ts": "2027-01-01T17:00:01Z", "model": "gemma4:e4b", "case_id": "C1", "correct": True, "top_logprobs": {"Paris": -0.09, "Lyon": -3.1}},
        {"ts": "2027-01-01T17:00:02Z", "model": "qwen2.5:7b", "case_id": "C2", "correct": False, "top_logprobs": {"A": -1.0, "B": -1.1, "C": -1.2}},
    ]
    snap = build_tomography_snapshot(events, tau=0.12, selected_model="gemma4:e4b")
    assert snap["active_simplex"]["a_tau"] >= 1
    assert snap["active_simplex"]["phi4"] > 0.8
    assert "math_v2" in snap
    mv2 = snap["math_v2"]
    assert mv2["radon"]["n_angles"] == 24
    assert mv2["spectral"]["effective_rank"] >= 1.0
    assert mv2["trajectory"]["num_layers"] == 34
    assert mv2["conformal"]["advisory_gate"] in ("ANSWER", "GATHER_MORE", "ABSTAIN_DEFER")


def test_radon_fbp_spectral_rank_and_gguf_bennett_distortion() -> None:
    # Build a 16x16 Gaussian phantom and verify Radon/FBP reconstruction + spectral rank
    yy, xx = np.mgrid[-7.5:8.5, -7.5:8.5]
    phantom = np.exp(-(xx**2 + yy**2) / 18.0)
    for filt in ("ram_lak", "shepp_logan", "hann"):
        rad = compute_radon_fbp(phantom, n_angles=28, filter_name=filt, gamma_id_weights=1)
        assert rad["crowther_satisfied"] is True
        assert rad["missing_wedge_warning"] is False
        assert rad["psnr_db"] > 12.0
        assert len(rad["sinogram"]) == 28
        assert len(rad["reconstruction"]) == 16

    rad_wedge = compute_radon_fbp(phantom, n_angles=12, angular_span_deg=110.0)
    assert rad_wedge["missing_wedge_warning"] is True
    assert rad_wedge["missing_wedge_deg"] == 70.0

    # Rank-1 outer product -> effective rank == 1.0; identity -> effective rank == 8.0
    r1 = compute_spectral_tomography(np.outer(np.arange(1, 9), np.arange(1, 9)))
    assert abs(r1["effective_rank"] - 1.0) < 1e-3
    r_iso = compute_spectral_tomography(np.eye(8))
    assert abs(r_iso["effective_rank"] - 8.0) < 1e-3

    # GGUF Bennett SQNR increases by ~6.02 dB/bit and flags Q2_K critical cliff
    q2 = analyze_gguf_quantization_distortion("Q2_K")
    q4 = analyze_gguf_quantization_distortion("Q4_0")
    q8 = analyze_gguf_quantization_distortion("Q8_0")
    assert q2["cliff_tier"] == "CRITICAL_CLIFF"
    assert q4["cliff_tier"] == "WATCH_F14"
    assert q8["cliff_tier"] == "STABLE"
    assert q8["sqnr_db"] > q4["sqnr_db"] > q2["sqnr_db"]


def test_counterfactual_knockout_t5_certificate_cross_diff_conformal_and_stl() -> None:
    sx = compute_simplex_metrics({"Paris": -0.15, "Lyon": -2.4, "Nice": -3.1, "Lille": -3.6}, tau=0.12)
    grid = np.linspace(0.2, 0.9, 256).reshape(16, 16).tolist()
    for l_idx in (0, 12, 23):
        for scale in (0.0, 0.5, 1.0):
            ko = simulate_counterfactual_knockout(sx, grid, layer_idx=l_idx, head_idx=2, scale=scale, tau=0.12)
            assert ko["t5_certificate_holds"] is True
            if scale == 1.0:
                assert ko["l1_shift"] == 0.0
                assert ko["delta_a_tau"] == 0

    # Cross-model diff: identical -> 0 divergence; distinct -> positive divergence
    ma = {"id": "gemma4:e4b", "mean_phi4": 0.92, "mean_a_tau": 1.0, "accuracy_pct": 94.0}
    mb = {"id": "qwen2.5:7b", "mean_phi4": 0.41, "mean_a_tau": 3.0, "accuracy_pct": 58.0}
    d_same = compute_cross_model_diff(ma, ma, grid, grid)
    assert d_same["frobenius_norm"] == 0.0 and d_same["jsd_bits"] == 0.0 and d_same["kloster_d_k"] == 0.0
    grid_b = (np.ones((16, 16)) * 0.25).tolist()
    d_ab = compute_cross_model_diff(ma, mb, grid, grid_b)
    assert d_ab["frobenius_norm"] > 0.5 and d_ab["jsd_bits"] > 0.0 and d_ab["kloster_d_k"] == 2.0

    # Conformal abstention gate flags ABSTAIN_DEFER when A_tau >= 2
    sx_amb = compute_simplex_metrics({"A": -0.75, "B": -0.82, "C": -2.5}, tau=0.12)
    cf = compute_conformal_abstention_gate([0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.85], sx_amb, alpha=0.10)
    assert cf["advisory_gate"] == "ABSTAIN_DEFER"
    assert cf["coverage_lower"] == 0.9

    # Valid IEEE-754 binary STL export
    snap = build_tomography_snapshot([], tau=0.12)
    stl = export_tomography_stl_bytes(snap)
    assert len(stl) > 84
    n_tris = struct.unpack("<I", stl[80:84])[0]
    assert n_tris > 1000
    assert len(stl) == 84 + 50 * n_tris
    # Verify finite floats on first triangle
    vals = struct.unpack("<12fH", stl[84:134])
    assert all(math.isfinite(x) for x in vals[:12])


def test_loopback_v2_endpoints_cli_and_zero_em_dashes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from caustic.cli import main as cli_main

    demo = {
        "events": [
            {"ts": "2027-01-01T17:00:01Z", "model": "gemma4:e4b", "case_id": "C1", "correct": True, "top_logprobs": {"Paris": -0.1, "Lyon": -2.9}},
            {"ts": "2027-01-01T17:00:02Z", "model": "qwen2.5:7b", "case_id": "C2", "correct": False, "top_logprobs": {"A": -1.1, "B": -1.2, "C": -1.3}},
        ]
    }
    srv = GemTomographyServer(get_live_state=lambda: demo)
    base = srv.start()
    try:
        with urllib.request.urlopen(f"{base}/api/tomography/proofs", timeout=30.0) as r:
            p = json.loads(r.read().decode("utf-8"))
        assert p["ok"] is True and p["all_proved"] is True and p["proved_count"] == 12

        with urllib.request.urlopen(f"{base}/api/tomography/radon?filter=shepp_logan&angles=24", timeout=5.0) as r:
            rad = json.loads(r.read().decode("utf-8"))
        assert rad["ok"] is True and rad["radon"]["filter_name"] == "shepp_logan"

        req_ko = urllib.request.Request(
            f"{base}/api/tomography/knockout",
            data=json.dumps({"layer_idx": 10, "head_idx": 1, "scale": 0.0, "tau": 0.12}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_ko, timeout=5.0) as r:
            ko = json.loads(r.read().decode("utf-8"))
        assert ko["ok"] is True and ko["knockout"]["t5_certificate_holds"] is True

        req_df = urllib.request.Request(
            f"{base}/api/tomography/diff",
            data=json.dumps({"model_a": "gemma4:e4b", "model_b": "qwen2.5:7b"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_df, timeout=5.0) as r:
            df = json.loads(r.read().decode("utf-8"))
        assert df["ok"] is True and df["diff"]["model_a"] == "gemma4:e4b"

        with urllib.request.urlopen(f"{base}/api/export/stl", timeout=5.0) as r:
            stl_b = r.read()
        assert len(stl_b) == 84 + 50 * struct.unpack("<I", stl_b[80:84])[0]

        with urllib.request.urlopen(f"{base}/api/export/packet.json", timeout=5.0) as r:
            pkt = json.loads(r.read().decode("utf-8"))
        assert pkt["ok"] is True and pkt["tomography_proofs_summary"]["proved_count"] == 12
    finally:
        srv.stop()

    # CLI subcommands
    assert cli_main(["tomography", "proofs", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["proved_count"] == 12
    stl_out = tmp_path / "tomo.stl"
    assert cli_main(["tomography", "export-stl", "--out", str(stl_out), "--json"]) == 0
    assert stl_out.exists() and stl_out.stat().st_size > 10000
    capsys.readouterr()

    # Zero U+2014 em dashes across all authored/modified Tomography files
    root = Path(__file__).resolve().parents[1]
    for rel in (
        "src/caustic/gem_tomography_math.py",
        "src/caustic/gem_tomography_engine.py",
        "src/caustic/gem_tomography_view.py",
        "src/caustic/tomography_assets/index.html",
        "src/caustic/tomography_assets/tomography.js",
        "tests/test_gem_tomography_v2.py",
    ):
        assert "\u2014" not in (root / rel).read_text(encoding="utf-8"), f"em dash found in {rel}"
