"""Unit & Verification Tests for GEM-N VTG v17.0 Layered Self-Evaluating Recursive Graphics Engine.

Covers:
  1. 10-Layer Multi-Braid Graphics Architecture (L0 immutable germline -> L9 meta-evolution).
  2. 100/100 Concrete Graphics Tool Gaps (G001..G100) verified live against real GLSL/Python symbols.
  3. 400+ Recursive Evolution Cycles with strict SHA-384 Lyapunov monotone descent V(s_{t+1}) < V(s_t)
     and zero L0 germline regressions.
  4. Capped-Tsallis Variational Bandpass layer allocation (0.0% tail leak, <= tau_max cap).
  5. Real-RGB 6-Dimension Perceptual Image Quality Evaluator (dynamic range, RMS contrast,
     Laplacian sharpness, clipping, sky banding index, chromatic harmony, Kloster A_tau/Phi_4).
  6. Touch Event Horizon (BlackHoleSimulator.touch_event_horizon + Kerr QNM l=2,m=2 ringdown).
  7. Floralverrse (two r's, Planet of Flowers) + K-PAX (Lyra Twin-Sun) Open-World bodies.
  8. 6 Machine-Checked SymPy Proofs M75-M80 + integrated 80/80 M1-M80 suite (0 residual).
  9. Shader corpus integrity (shader_count == 10, sim_lines < 9500) and CLI commands.
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import numpy as np

from caustic.gem_aerospace_math import (
    VTG17_LAYERED_GRAPHICS_MATH_CONTRACT,
    verify_sympy_frontier_math_proofs,
)
from caustic.gem_layered_graphics_engine import (
    GENOME_PARAM_BOUNDS,
    GENOME_PARAM_ORDER,
    GRAPHICS_LAYERS,
    GRAPHICS_TOOL_GAPS_100,
    VTG17_LAYERED_GRAPHICS_CONTRACT,
    GraphicsGenome,
    LayeredGraphicsEvolutionEngine,
    capped_tsallis_layer_weights,
    evaluate_rgb_frame,
    verify_100_gaps_closed,
    verify_sympy_layered_graphics_proofs,
)
from caustic.gem_open_world_universe import NAMED_OPEN_WORLD_BODIES, OpenWorldUniverseEngine
from caustic.gem_universe_f35_engine import BlackHoleSimulator
from caustic.gem_vtg_audio import VtgAudioSynthesizer
from caustic.gem_vtg_shaders import build_shader_corpus_manifest


def test_10_layers_and_100_concrete_graphics_gaps_closed() -> None:
    assert len(GRAPHICS_LAYERS) == 10
    assert GRAPHICS_LAYERS[0]["layer_id"] == "L0"
    assert GRAPHICS_LAYERS[0]["germline_locked"] is True
    assert len(GRAPHICS_TOOL_GAPS_100) == 100
    ids = [g["gap_id"] for g in GRAPHICS_TOOL_GAPS_100]
    assert ids == [f"G{i:03d}" for i in range(1, 101)]

    rep = verify_100_gaps_closed()
    assert rep["contract"] == VTG17_LAYERED_GRAPHICS_CONTRACT
    assert rep["closed_count"] == 100, f"Missing gaps: {rep['missing']}"
    assert rep["open_count"] == 0
    assert rep["all_100_closed"] is True
    for lid, lc in rep["layer_counts"].items():
        assert lc["total"] == 10 and lc["closed"] == 10, f"Layer {lid}: {lc}"
    assert len(rep["sha384"]) == 96


def test_400_cycle_layered_recursive_evolution_strict_monotone_descent(tmp_path: Path) -> None:
    store = tmp_path / "layered_graphics_genome.json"
    eng = LayeredGraphicsEvolutionEngine(store_path=store, autoload=False)
    rep = eng.run_recursive_evolution(cycles=400, seed=42, persist=True, reset=True)

    assert rep["cycles_completed"] == 400
    assert rep["monotone_accepts"] == 400
    assert rep["germline_rejects"] == 0
    assert rep["strict_monotone_descent"] is True
    assert rep["final_loss_v"] < rep["initial_loss_v"]
    assert rep["loss_reduction_pct"] > 95.0
    assert rep["final_visual_score"] > 99.0
    assert rep["min_gap_refinements"] == 4
    assert rep["max_gap_refinements"] == 4
    for lid, cnt in rep["layer_visits"].items():
        assert cnt == 40, f"Expected 40 visits on {lid}, got {cnt}"
    assert store.exists()
    assert (store.stat().st_mode & 0o777) == 0o600

    # Reload persisted genome and verify exact parameter restoration
    eng2 = LayeredGraphicsEvolutionEngine(store_path=store, autoload=True)
    assert eng2.cycles_completed == 400
    assert eng2.ledger_head_sha384 == rep["ledger_head_sha384"]
    u = eng2.genome.to_shader_uniforms()
    assert set(u.keys()) == {"u_gfx_post", "u_gfx_atmo", "u_gfx_pbr", "u_gfx_meta"}
    for k in GENOME_PARAM_ORDER:
        lo, hi = GENOME_PARAM_BOUNDS[k]
        val = float(getattr(eng2.genome, k))
        assert lo <= val <= hi


def test_capped_tsallis_bandpass_and_germline_l0_clamp() -> None:
    w = capped_tsallis_layer_weights([0.9, 0.85, 0.80, 0.75, 0.70, 0.20, 0.15, 0.10, 0.05, 0.01], alpha=1.75, tau_max=0.25)
    assert len(w) == 10
    assert abs(sum(w) - 1.0) < 1e-6
    assert max(w) <= 0.25 + 1e-6
    assert min(w) >= 0.0

    bad = GraphicsGenome(agx_blend=float("nan"), exposure_gain=99.0, ozone_chappuis=-5.0)
    clamped = bad.clamp_germline_l0()
    assert GENOME_PARAM_BOUNDS["agx_blend"][0] <= clamped.agx_blend <= GENOME_PARAM_BOUNDS["agx_blend"][1]
    assert clamped.exposure_gain == GENOME_PARAM_BOUNDS["exposure_gain"][1]
    assert clamped.ozone_chappuis == GENOME_PARAM_BOUNDS["ozone_chappuis"][0]


def test_real_rgb_perceptual_iqa_discriminates_quality_and_banding() -> None:
    # 1. Clean well-contrasted synthetic sunset/horizon + subject image
    h, w = 180, 320
    y_grad = np.linspace(0.08, 0.86, h, dtype=np.float32)[:, None]
    x_grad = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    rng = np.random.default_rng(7)
    dither = (rng.random((h, w, 3), dtype=np.float32) + rng.random((h, w, 3), dtype=np.float32) - 1.0) / 255.0
    r = np.clip(0.18 + 0.68 * y_grad + 0.08 * np.sin(x_grad * 14.0), 0.0, 1.0)
    g = np.clip(0.12 + 0.42 * y_grad + 0.06 * np.cos(x_grad * 11.0), 0.0, 1.0)
    b = np.clip(0.55 - 0.35 * y_grad + 0.12 * np.sin((x_grad + y_grad) * 9.0), 0.0, 1.0)
    good = np.clip(np.stack([r, g, b], axis=-1) + dither, 0.0, 1.0)
    good[70:115, 120:200] = np.array([0.06, 0.08, 0.12], dtype=np.float32)
    good_u8 = (good * 255.0).astype(np.uint8)

    # 2. Washed-out blown-out grey haze frame (high highlight clip + flat DR)
    bad_u8 = np.full((h, w, 3), 245, dtype=np.uint8)
    bad_u8[:90, :] = 255

    q_good = evaluate_rgb_frame(good_u8, frame_ms=14.8)
    q_bad = evaluate_rgb_frame(bad_u8, frame_ms=14.8)
    assert q_good["visual_score"] > q_bad["visual_score"] + 25.0
    assert q_good["lyapunov_loss_v"] < q_bad["lyapunov_loss_v"]
    assert q_bad["highlight_clip_frac"] >= 0.45
    assert q_good["kloster_zone_a_tau"] >= 4

    # Live closed-loop feedback adaptation on real RGB frame
    eng = LayeredGraphicsEvolutionEngine(autoload=False)
    fb = eng.evaluate_and_adapt_live_frame(bad_u8, frame_ms=15.0)
    assert fb["iqa"]["highlight_clip_frac"] >= 0.45
    assert "agx_blend" in fb["adjustments"]


def test_touch_event_horizon_and_floralverrse_and_kpax() -> None:
    bh = BlackHoleSimulator(start_bh="sgr_a")
    s0 = bh.snapshot()
    assert s0["touching_horizon"] is False
    s1 = bh.touch_event_horizon(engage=True)
    assert s1["touching_horizon"] is True
    assert s1["regime"] == "TOUCH_EVENT_HORIZON"
    assert s1["touch_intensity"] == 1.0
    assert s1["qnm_freq_hz"] > 0.0
    assert s1["qnm_tau_s"] > 0.0
    assert s1["unruh_temp_k"] > s1["hawking_temp_k"]
    s2 = bh.step(0.05)
    assert s2["touch_ripple_phase"] > s1["touch_ripple_phase"]

    # Audio horizon_touch QNM ringdown synth check
    synth = VtgAudioSynthesizer()
    synth.trigger_event("horizon_touch")
    pcm = synth.render_chunk_int16(256)
    assert len(pcm) == 256 * 4

    # Floralverrse (two r's!) & K-PAX in Open-World Universe
    assert "floralverrse" in NAMED_OPEN_WORLD_BODIES
    assert "kpax_lyra" in NAMED_OPEN_WORLD_BODIES
    ow = OpenWorldUniverseEngine()
    res_fl = ow.visit_body("floralverrse")
    assert res_fl["ok"] is True
    assert res_fl["body"]["body_id"] == "floralverrse"
    assert "Floralverrse" in res_fl["body"]["name"]
    res_fl_alias = ow.visit_body("flowers")
    assert res_fl_alias["body"]["body_id"] == "floralverrse"
    res_kp = ow.visit_body("k-pax")
    assert res_kp["ok"] is True
    assert res_kp["body"]["body_id"] == "kpax_lyra"


def test_sympy_m75_m80_and_80_of_80_frontier_proofs_and_shader_ceilings() -> None:
    sp6 = verify_sympy_layered_graphics_proofs()
    assert sp6["contract"] == VTG17_LAYERED_GRAPHICS_MATH_CONTRACT
    assert sp6["proved_count"] == 6
    assert sp6["total_count"] == 6
    assert sp6["all_proved"] is True
    assert len(sp6["sha384"]) == 96

    sp80 = verify_sympy_frontier_math_proofs()
    assert sp80["v17_contract"] == VTG17_LAYERED_GRAPHICS_MATH_CONTRACT
    assert sp80["proved_count"] >= 80 and sp80["proved_count"] == sp80["total_count"]
    assert sp80["total_count"] >= 80
    assert sp80["all_proved"] is True

    man = build_shader_corpus_manifest()
    assert man["shader_count"] == 10
    root = Path(__file__).resolve().parents[1]
    sim_lines = (root / "src/caustic/gem_flight_sim.py").read_text(encoding="utf-8").count("\n")
    assert sim_lines < 9500


def test_cli_graphics_evolve_commands() -> None:
    root = Path(__file__).resolve().parents[1]
    for subcmd in (["gaps", "--json"], ["proofs", "--json"], ["evolve", "--cycles", "40", "--no-persist", "--json"]):
        out = subprocess.check_output(
            [sys.executable, "-m", "caustic.cli", "graphics-evolve", *subcmd],
            cwd=str(root),
            env={**__import__("os").environ, "PYTHONPATH": str(root / "src")},
            text=True,
            timeout=30,
        )
        data = json.loads(out)
        if subcmd[0] == "gaps":
            assert data["closed_count"] == 100 and data["all_100_closed"] is True
        elif subcmd[0] == "proofs":
            assert data["proved_count"] == 6 and data["all_proved"] is True
        elif subcmd[0] == "evolve":
            assert data["cycles_completed"] == 40 and data["strict_monotone_descent"] is True
