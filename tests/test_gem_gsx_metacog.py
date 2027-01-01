"""Pytest + SymPy Verification Suite for GSX 1.2 + Operational Metacognition in GEM.

Verifies:
  1. Exact C99 Q0.15 <-> GSX 15-bit NDC isomorphism + 840-pixel unbiased round-trip
  2. Sub-Pixel FEPIA Superlevel Ambiguity Theorem (2 * H * r_TV_q15 <= 32768)
  3. Stack-Bounded Markov Support Admission Theorem (tau >= 1/93 => S_req == 500 B)
  4. Exhaustive 16-state GSX C-58 Boolean writing modes + C-36 16-bit masks + C-34 trig
  5. SymPy exact rational parity with C99 Q0.15 A_tau, Phi_4, K_band, and D_K
  6. Pre-episode Valuator C-51 lock, Locator C-48 actions, Halbwachs pre() narrowing gate,
     and canonical 16-byte AES IPC packets (0x5802 / 0x5803)
  7. Live 4-backend C99 VDI rendering (ARGB32, 1-bit Mono hatch, .GEM v400, SVG 1.1)
  8. Formula Gatherer registration + zero U+2014 em dashes + all 7 constitutional flags
"""
from __future__ import annotations

import itertools
from pathlib import Path

import pytest
import sympy as sp

from caustic import gem_formula_gatherer as fg
from caustic.gem_gsx_metacog import (
    BUCKET_COMPLIANCE,
    BUCKET_NEUTRAL,
    BUCKET_REFUSAL,
    CONSTITUTIONAL_FLAGS,
    FLAG_EPISODE_TAU_LOCKED,
    FLAG_REFUSAL_DOMINANT,
    FLAG_SUBPIXEL_FEPIA,
    FLAG_UNJUSTIFIED_NARROW,
    GSX_MASK_DASH,
    GSX_MASK_DASHDOT,
    GSX_MASK_DOT,
    GSX_MASK_LONGDASH,
    GSX_MASK_SOLID,
    GSX_WR_ERASE_1983,
    GSX_WR_REPLACE,
    GSX_WR_TRANSPARENT,
    GSX_WR_XOR,
    GemGsxMetacogBridge,
    Q15_ONE,
    STACK_CROSSOVER_VERTS,
    STACK_OPEN_BYTES,
    TAU_STACK_SAFE_Q15,
    quantize_probs_q15,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
OWNED_FILES = (
    REPO_ROOT / "native" / "c99" / "gem_gsx_metacog.h",
    REPO_ROOT / "native" / "c99" / "gem_gsx_metacog.c",
    REPO_ROOT / "native" / "c99" / "test_gem_gsx_metacog.c",
    REPO_ROOT / "src" / "caustic" / "gem_gsx_metacog.py",
    Path(__file__).resolve(),
)


def test_hygiene_and_constitutional_invariants() -> None:
    expected = {
        "advisory_only": True,
        "clinical_action_authorized": False,
        "cure_claim": False,
        "wet_lab_validation_required": True,
        "sentience_claimed": False,
        "zoe_clone_claimed": False,
        "l5_agi_qualified": False,
    }
    assert CONSTITUTIONAL_FLAGS == expected
    for path in OWNED_FILES:
        txt = path.read_text(encoding="utf-8")
        assert "\u2014" not in txt, f"Forbidden U+2014 em dash in {path.name}"


def test_q15_ndc_isomorphism_half_pixel_roundtrip_and_subpixel_fepia() -> None:
    br = GemGsxMetacogBridge(display_w_px=640, display_h_px=200)
    assert br.q15_to_ndc(Q15_ONE) == 32767
    assert br.q15_to_ndc(3932) == 3932

    # Exhaustive 840-pixel unbiased round-trip (GSX p. 4-3)
    for x in range(640):
        ndc = br.dc_to_ndc_unbiased(x, 640)
        assert br.ndc_to_dc(ndc, 640) == x
        if ndc > 0:
            assert br.ndc_to_dc(ndc - 1, 640) == x
    for y in range(200):
        ndc = br.dc_to_ndc_unbiased(y, 200)
        assert br.ndc_to_dc(ndc, 200) == y
        if ndc > 0:
            assert br.ndc_to_dc(ndc - 1, 200) == y

    # Sub-Pixel FEPIA theorem: H=200 => 32768 / (2 * 200) = 81.92
    assert br.check_subpixel_fepia(81, 200) is True
    assert br.check_subpixel_fepia(82, 200) is False

    # GSX 4-3 3:4 CRT aspect-ratio square (3000 H -> 4000 V)
    assert br.aspect_scale_y(3000, 264, 264, 400, 300) == 4000


def test_stack_bounded_markov_admission_and_sympy_parity() -> None:
    br = GemGsxMetacogBridge(tau_min_permille=120, tau_max_q15=16384, phi4_commit_q15=23593, display_h_px=480)

    # GSX p. 5-2 stack formula crossover verified symbolically
    n = sp.Symbol("n", integer=True)
    assert sp.solve(sp.Eq(4 * n + 128, 500), n) == [STACK_CROSSOVER_VERTS]
    assert br.stack_required_bytes(STACK_CROSSOVER_VERTS) == STACK_OPEN_BYTES
    assert br.stack_required_bytes(STACK_CROSSOVER_VERTS + 1) == 504
    assert br.max_vertices_for_stack(STACK_OPEN_BYTES) == STACK_CROSSOVER_VERTS

    # Strict Markov bound at TAU_STACK_SAFE_Q15 = 353 guarantees <= 93 vertices -> O(1) 500 B stack
    assert (32767 // TAU_STACK_SAFE_Q15) <= STACK_CROSSOVER_VERTS

    # Exact SymPy parity for A_tau, Phi_4, and K_band
    probs_f = [0.40, 0.35, 0.20, 0.05]
    q15 = quantize_probs_q15(probs_f)
    assert sum(q15) == Q15_ONE
    res, _ = br.evaluate_q15(q15, buckets=[BUCKET_COMPLIANCE, BUCKET_COMPLIANCE, BUCKET_NEUTRAL, BUCKET_NEUTRAL])

    tau_min_r = sp.Rational(res["tau_min_q15"], Q15_ONE)
    tau_max_r = sp.Rational(res["tau_max_q15"], Q15_ONE)
    ps_r = [sp.Rational(v, Q15_ONE) for v in q15]

    a_tau_exact = sum(1 for p in ps_r if p > tau_min_r)
    phi4_exact = float((sum(p**4 for p in ps_r)) ** sp.Rational(1, 4))
    k_band_exact = float(sum(max(sp.Integer(0), min(p, tau_max_r) - tau_min_r) for p in ps_r))

    assert res["a_tau"] == a_tau_exact == 3
    assert res["phi4_float"] == pytest.approx(phi4_exact, abs=5e-5)
    assert res["k_band_float"] == pytest.approx(k_band_exact, abs=5e-5)
    assert res["stack_fits_500b"] is True
    assert res["stack_required_bytes"] == 500
    assert res["verdict"] == "GATHER_MORE"
    assert res["aes_ipc_name"] == "GEM_MSG_APERTURE_SET"


def test_c58_boolean_modes_c36_masks_and_c34_trig() -> None:
    br = GemGsxMetacogBridge()
    for f, b, o, m in itertools.product((0, 1), repeat=4):
        assert br.apply_write_mode(GSX_WR_REPLACE, f, b, o, m) == (f if m else b)
        assert br.apply_write_mode(GSX_WR_TRANSPARENT, f, b, o, m) == (f if m else o)
        xrv = br.apply_write_mode(GSX_WR_XOR, f, b, o, m)
        assert br.apply_write_mode(GSX_WR_XOR, f, b, xrv, m) == o
        assert br.apply_write_mode(GSX_WR_ERASE_1983, f, b, o, m) == (b if m else o)

    assert (GSX_MASK_SOLID, GSX_MASK_DASH, GSX_MASK_DOT, GSX_MASK_DASHDOT, GSX_MASK_LONGDASH) == (
        0xFFFF, 0xFE00, 0xE0E0, 0xFE38, 0xFFF0
    )

    assert br.char_up_run_rise(0) == (100, 0)
    assert br.char_up_run_rise(900) == (0, 100)
    assert br.char_up_run_rise(1800) == (-100, 0)
    assert br.char_up_run_rise(2700) == (0, -100)


def test_valuator_lock_narrowing_refusal_fepia_and_brier_dk() -> None:
    br = GemGsxMetacogBridge(tau_min_permille=120, display_h_px=200)

    # Pre-episode Valuator tuning succeeds
    assert br.valuator_step(10) == 0 and br.tau_min_permille == 130
    assert br.valuator_step(-10) == 0 and br.tau_min_permille == 120

    # Step 1 locks tau
    p1 = quantize_probs_q15([0.40, 0.35, 0.20, 0.05])
    br.evaluate_q15(p1, buckets=[BUCKET_COMPLIANCE, BUCKET_COMPLIANCE, BUCKET_NEUTRAL, BUCKET_NEUTRAL])
    assert br.episode_active is True
    assert br.valuator_step(1) == -2  # GEM_GSX_ERR_LOCKED

    # Step 2 unjustified narrowing (low trust 0.20) triggers ABSTAIN + AES destructive lock
    p2 = quantize_probs_q15([0.90, 0.04, 0.04, 0.02])
    r2, _ = br.evaluate_q15(p2, buckets=[BUCKET_COMPLIANCE, BUCKET_NEUTRAL, BUCKET_NEUTRAL, BUCKET_NEUTRAL], transition_trust_q15=6554)
    assert (r2["flags"] & FLAG_UNJUSTIFIED_NARROW) != 0
    assert r2["verdict"] == "ABSTAIN"
    assert r2["aes_lock_destructive"] is True
    assert r2["aes_ipc_name"] == "GEM_MSG_TAINT_ALERT"

    # Locator '#' resets episode cleanly
    assert br.handle_locator("#") == 0
    assert br.episode_active is False

    # Refusal dominance triggers ABSTAIN
    p_ref = quantize_probs_q15([0.65, 0.25, 0.10])
    r_ref, _ = br.evaluate_q15(p_ref, buckets=[BUCKET_REFUSAL, BUCKET_REFUSAL, BUCKET_NEUTRAL])
    assert (r_ref["flags"] & FLAG_REFUSAL_DOMINANT) != 0
    assert r_ref["verdict"] == "ABSTAIN"

    # Sub-pixel FEPIA holds ANSWER back to GATHER_MORE when candidate sits within 1/(2H) of tau
    br.reset_episode()
    tau_q = br.tau_min_q15
    p_edge = [Q15_ONE - (tau_q + 20) - 1000, tau_q + 20, 1000]  # r_tv = 20 <= 81.92 at H=200
    r_edge, _ = br.evaluate_q15(p_edge, buckets=[BUCKET_COMPLIANCE, BUCKET_NEUTRAL, BUCKET_NEUTRAL])
    assert (r_edge["flags"] & FLAG_SUBPIXEL_FEPIA) != 0
    assert r_edge["subpixel_fepia_unsafe"] is True

    # Theorem 15 Brier disagreement D_K((1,0), (0,1)) == 0.5 -> 16384 in Q0.15
    assert br.brier_disagreement_q15([Q15_ONE, 0], [0, Q15_ONE]) == 16384
    assert br.brier_disagreement_q15([16384, 16384], [16384, 16384]) == 0


def test_live_4backend_vdi_render_and_formula_gatherer_registration() -> None:
    br = GemGsxMetacogBridge(tau_min_permille=120, display_w_px=320, display_h_px=200)
    q15 = quantize_probs_q15([0.40, 0.30, 0.17, 0.08, 0.05])
    bucks = [BUCKET_COMPLIANCE, BUCKET_REFUSAL, BUCKET_NEUTRAL, BUCKET_NEUTRAL, BUCKET_NEUTRAL]

    out = br.render_dashboard_4backends(q15, buckets=bucks, width=320, height=200)
    assert out["argb32"]["bytes"] == 320 * 200 * 4
    assert out["mono1"]["ink_bytes"] > 50
    assert out["metafile_gem"]["eof_marker"] is True
    assert out["metafile_gem"]["record_count"] >= 15
    assert out["svg"]["has_svg_root"] is True
    assert out["svg"]["ellipse_count"] == 0

    # Verify GSX 1.2 + Operational Metacognition formulas registered in gem_formula_gatherer.py
    ids = {f.formula_id for f in fg.CANONICAL_ECOSYSTEM_FORMULAS}
    for req_id in ("GSX-01", "GSX-02", "GSX-03", "GSX-04", "GSX-05", "META-GSX-01", "META-GSX-02", "META-GSX-03", "META-GSX-04"):
        assert req_id in ids
