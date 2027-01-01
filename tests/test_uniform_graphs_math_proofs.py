"""Formal SymPy Proofs & Numerical Precision Suite for GEM Uniform Native Graphs Math Core.

Verifies:
  1. All 12 SymPy symbolic theorems (`UGM-1 .. UGM-12`) with exact zero residual.
  2. Machine-precision (< 1e-12) parity with `zoe-metacognition` golden vectors
     (`lebesgue_stieltjes_k_phi_suite`, `capped_tsallis_kkt_projection`,
     `kloster_jensen_disagreement`).
  3. Statistical & sequential calibration estimators (Wilson 95% CI, BCa bootstrap,
     exact Murphy 3-way Brier decomposition, exact McNemar + Holm-Bonferroni FWER,
     OLS variance identity + 95% CI band, outlier-immune Theil-Sen + Spearman,
     and anytime-valid Hoeffding-Ville supermartingale `e`-process empirical Type-I
     control under Monte-Carlo null trajectories).
  4. Native Graphs visual overlays (Wilson CI whiskers, OLS band + Theil-Sen) and
     all 3 canonical Math Diagnostic Plates (`math_reliability`, `math_mcnemar`,
     `math_kloster_martingale`) rendered at 2x Retina under Obsidian Optical Studio.
"""
from __future__ import annotations

import math
from pathlib import Path
import random
import sys

import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from proofs.verify_uniform_graph_math_theorems import run_all_proofs
from caustic.gem_graph_gallery import extract_graph_dataset
from caustic.gem_graph_math import (
    UNIFORM_GRAPH_MATH_CONTRACT,
    Z_95,
    bca_bootstrap_ci,
    capped_tsallis_kkt_projection,
    hoeffding_ville_drift_martingale,
    holm_bonferroni_adjust,
    kloster_a_tau,
    kloster_a_tilde,
    kloster_jensen_disagreement,
    lebesgue_stieltjes_k_phi_suite,
    mcnemar_exact_test,
    murphy_brier_decomposition,
    ndtri,
    norm_cdf,
    ols_with_confidence_band,
    pairwise_mcnemar_matrix,
    spearman_rank_correlation,
    theil_sen_regression,
    wilson_score_ci,
)
from caustic.gem_uniform_graphs import (
    UNIFORM_MATH_SPECS,
    collect_math_kloster_martingale_plate,
    collect_math_mcnemar_plate,
    collect_math_reliability_plate,
    render_uniform_graph_png_bytes,
    validate_uniform_graph_dataset,
)
from caustic.telemetry_stats import HoeffdingMartingaleMonitor, OnlineTheilSenRegression


def test_all_20_sympy_theorems_proved_zero_residual() -> None:
    res = run_all_proofs()
    assert res["all_proved"] is True
    assert res["n_theorems"] == 20
    assert res["n_proved"] == 20
    assert len(res["receipt_sha384"]) == 96
    for thm in res["theorems"]:
        assert thm["proved"] is True
        assert thm["residual"] == 0


def test_exact_parity_with_zoe_metacognition_golden_vectors() -> None:
    # 1. Eq 6 canonical 5-profile Kloster K_phi Fubini duality
    p = [0.54, 0.24, 0.13, 0.06, 0.03]
    kp = lebesgue_stieltjes_k_phi_suite(p, bandpass_lo=0.05, bandpass_hi=0.35)
    assert kp["fubini_exact"] is True
    assert kp["max_fubini_error"] < 1e-14
    assert math.isclose(kp["k_band"], 0.58, abs_tol=1e-14)
    assert math.isclose(kp["m2"], 0.3706, abs_tol=1e-14)
    assert math.isclose(kp["m4"], 0.0886477, abs_tol=1e-14)
    assert math.isclose(kp["phi4"], 0.545653402979646, abs_tol=1e-13)
    assert math.isclose(kp["shannon_nats"], 1.2144785282761499, abs_tol=1e-13)

    # Smooth surrogate analytical error bound & Lipschitz constant
    sm = kloster_a_tilde(p, tau=0.12, temperature=0.05)
    assert sm["a_tau"] == float(kloster_a_tau(p, tau=0.12)) == 3.0
    assert sm["abs_error"] <= sm["analytical_error_bound"] + 1e-15
    assert math.isclose(sm["lipschitz_constant"], 5.0 / (4.0 * 0.05), abs_tol=1e-14)

    # 2. Exact Capped-Tsallis KKT variational policy (0% tail leak, shift-invariant)
    qs = [3.0, 2.8, 2.6, 2.4, 0.1, 0.0, -0.5, -1.0]
    kkt = capped_tsallis_kkt_projection(qs, alpha=1.75, lam=0.35, tau_max=0.30, tau_min=0.02)
    expected_p = [0.3, 0.3, 0.3, 0.1, 0.0, 0.0, 0.0, 0.0]
    assert max(abs(a - b) for a, b in zip(kkt["p_star"], expected_p)) < 1e-12
    assert math.isclose(kkt["mu"], 2.25477384818, abs_tol=1e-9)
    assert math.isclose(kkt["k_band"], 0.92, abs_tol=1e-12)
    assert kkt["kkt_residual"] < 1e-12
    assert kkt["tail_leak_pct"] == 0.0
    assert kkt["softmax_tail_leak_pct"] > 4.0

    # Shift invariance: q -> q + 17.5 produces identical p* and mu + 17.5
    kkt_shift = capped_tsallis_kkt_projection([q + 17.5 for q in qs], alpha=1.75, lam=0.35, tau_max=0.30, tau_min=0.02)
    assert max(abs(a - b) for a, b in zip(kkt["p_star"], kkt_shift["p_star"])) < 1e-12
    assert math.isclose(kkt_shift["mu"] - kkt["mu"], 17.5, abs_tol=1e-11)

    # 3. Theorem 15 exact multi-agent Kloster-Jensen Brier disagreement D_K
    dk = kloster_jensen_disagreement(
        [[0.75, 0.20, 0.05], [0.15, 0.70, 0.15], [0.10, 0.25, 0.65]],
        weights=[0.4, 0.3, 0.3],
        tau=0.12,
    )
    assert dk["theorem15_exact"] is True
    assert dk["theorem15_identity_residual"] < 1e-14
    assert math.isclose(dk["kloster_jensen_disagreement_dk"], 0.20955, abs_tol=1e-14)


def test_normal_quantile_wilson_bca_murphy_and_mcnemar_precision() -> None:
    # Exact round-trip Phi(Phi^(-1)(p)) == p across extreme tails
    for p in (1e-8, 0.001, 0.025, 0.1, 0.5, 0.9, 0.975, 0.999, 1.0 - 1e-8):
        z = ndtri(p)
        assert abs(norm_cdf(z) - p) < 1e-13
    assert abs(ndtri(0.975) - Z_95) < 1e-12

    # Wilson score exact quadratic root residual & boundary non-degeneracy
    for k, n in ((0, 15), (1, 15), (7, 15), (15, 15), (42, 50)):
        w = wilson_score_ci(k, n)
        assert 0.0 <= w["lo"] <= w["p_hat"] <= w["hi"] <= 1.0
        assert w["hi"] > w["lo"]
        for root in (w["lo"], w["hi"]):
            if 0.0 < root < 1.0:
                res = n * ((w["p_hat"] - root) ** 2) - (Z_95 ** 2) * root * (1.0 - root)
                assert abs(res) < 1e-11

    # BCa bootstrap determinism & interior point containment
    sample = [0.74, 0.81, 0.85, 0.88, 0.90, 0.92, 0.94, 0.96, 0.83, 0.87]
    b1 = bca_bootstrap_ci(sample, n_boot=500, seed=42)
    b2 = bca_bootstrap_ci(sample, n_boot=500, seed=42)
    assert b1 == b2
    assert b1["lo"] < b1["point"] < b1["hi"]

    # Exact Murphy 3-way Brier decomposition (binned AND raw refinement identities)
    confs = [0.98, 0.94, 0.91, 0.86, 0.82, 0.77, 0.71, 0.63, 0.54, 0.42, 0.31, 0.18]
    outs = [True, True, False, True, True, False, True, True, False, False, False, False]
    mb = murphy_brier_decomposition(confs, outs, n_bins=6)
    assert mb["murphy_binned_residual"] < 1e-14
    assert mb["murphy_raw_residual"] < 1e-14
    assert 0.0 <= mb["ece"] <= mb["mce"] <= 1.0

    # Exact McNemar symmetry, tied identity, and Holm-Bonferroni FWER ordering
    assert mcnemar_exact_test(14, 2)["p_value"] == mcnemar_exact_test(2, 14)["p_value"]
    assert mcnemar_exact_test(9, 9)["p_value"] == 1.0
    assert mcnemar_exact_test(18, 0)["p_value"] < 1e-4

    raw_p = {"a": 0.004, "b": 0.02, "c": 0.04, "d": 0.50}
    adj_p = holm_bonferroni_adjust(raw_p)
    assert isinstance(adj_p, dict)
    assert adj_p["a"] <= adj_p["b"] <= adj_p["c"] <= adj_p["d"] <= 1.0
    for k_name, pv in raw_p.items():
        assert adj_p[k_name] >= pv

    mat = pairwise_mcnemar_matrix({
        "m_strong": {f"Q{i}": True for i in range(25)},
        "m_weak": {f"Q{i}": (i < 8) for i in range(25)},
        "m_mid": {f"Q{i}": (i < 20) for i in range(25)},
    })
    assert mat["n_pairs"] == 3
    assert mat["n_significant"] >= 1


def test_ols_theil_sen_spearman_and_hoeffding_ville_martingale() -> None:
    xs = [10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0]
    ys = [12.0, 21.0, 29.0, 42.0, 49.0, 61.0, 68.0]
    ols = ols_with_confidence_band(xs, ys, n_grid=15)
    assert ols["variance_identity_residual"] < 1e-11
    assert abs(ols["sum_residuals"]) < 1e-11
    assert abs(ols["x_orthogonality"]) < 1e-9
    assert len(ols["band"]) == 15
    assert all(b["ci_lo"] < b["y_hat"] < b["ci_hi"] for b in ols["band"])

    # Outlier immunity: corrupt 1 of 7 points massively -> Theil-Sen stays near 1.0 while OLS explodes!
    ys_outlier = [10.0, 20.0, 30.0, 40.0, 50.0, 60.0, -400.0]
    ts = theil_sen_regression(xs, ys_outlier)
    ols_bad = ols_with_confidence_band(xs, ys_outlier)
    assert abs(ts["slope"] - 1.0) < 1e-9
    assert abs(ols_bad["slope"] - 1.0) > 4.0

    # Spearman midrank tie handling
    assert math.isclose(spearman_rank_correlation([1, 2, 2, 4, 5], [10, 20, 20, 40, 50]), 1.0, abs_tol=1e-12)

    # Streaming wrappers in telemetry_stats
    ots = OnlineTheilSenRegression(window=16)
    for x, y in zip(xs, ys_outlier):
        fit_s = ots.update(x, y)
    assert abs(fit_s["slope"] - 1.0) < 1e-9

    # Anytime-valid Hoeffding-Ville supermartingale: detects true shift AND controls Type-I under null
    mon = HoeffdingMartingaleMonitor(mu0=1.0, lower=0.0, upper=6.0, alpha=0.05)
    for v in [1.0, 1.0, 1.0, 1.0, 4.5, 5.0, 5.0, 5.0, 5.0, 5.0, 5.0, 5.0]:
        st = mon.update(v)
    assert st["drift_detected"] is True
    assert st["max_e"] >= 20.0
    assert st["anytime_p"] <= 0.05

    # Monte-Carlo Ville Type-I verification across 400 null trajectories (bounded X in [0, 6], mean 3.0)
    rng = random.Random(20260402)
    false_alarms = 0
    n_trials = 400
    for _ in range(n_trials):
        seq = [rng.uniform(0.0, 6.0) for _ in range(30)]
        hv_null = hoeffding_ville_drift_martingale(seq, mu0=3.0, lower=0.0, upper=6.0, alpha=0.05)
        if hv_null["drift_detected"]:
            false_alarms += 1
    assert false_alarms / n_trials <= 0.05


def test_math_plates_and_wilson_overlays_render_under_uniform_contract() -> None:
    from caustic.gem_uniform_graphs import (
        collect_math_auroc_delong_plate,
        collect_math_conformal_eb_plate,
        collect_math_plate,
    )

    assert UNIFORM_GRAPH_MATH_CONTRACT == "nuclide-native-graphs-math/v1.0"
    assert len(UNIFORM_MATH_SPECS) == 5

    events: list[dict] = []
    models_cfg = [
        ("ollama/gemma4:e4b", 0.94, 0.92, 1),
        ("ollama/qwen3.5:4b", 0.87, 0.80, 2),
        ("ollama/ministral-3:8b", 0.81, 0.72, 2),
        ("ollama/q4_0-trap", 0.97, 0.36, 1),
    ]
    seq = 0
    for i in range(25):
        for m_name, p4, acc_rate, a_t in models_cfg:
            seq += 1
            events.append({
                "seq": seq,
                "phase": "ZOE_OBSERVE",
                "model": m_name,
                "item_id": f"ITEM-{i:02d}",
                "correct": (i / 25.0) < acc_rate,
                "phi4": p4 - (0.01 * i if (i / 25.0) >= acc_rate else 0.0),
                "a_tau": a_t if i < 12 else (a_t + 3),
                "simplex": {"A": 0.54, "B": 0.24, "C": 0.13, "D": 0.06, "E": 0.03},
                "action": "COMMIT",
            })

    # Live models_accuracy lens now carries exact Wilson 95% CIs on series[0]
    ds_live = extract_graph_dataset(events, None, "models_accuracy", session_id="math-test")
    assert validate_uniform_graph_dataset(ds_live)["ok"]
    s0 = ds_live["series"][0]
    assert "ci_low" in s0 and "ci_high" in s0
    assert len(s0["ci_low"]) == len(s0["values"]) == 4
    for v, lo, hi in zip(s0["values"], s0["ci_low"], s0["ci_high"]):
        assert lo <= v <= hi

    for gt in ("line_bar", "vbar", "hbar", "scatter"):
        png, hits, _ = render_uniform_graph_png_bytes(ds_live, {"graph_type": gt}, width=1120, height=630, scale=1, use_cache=False)
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
        assert len(hits) > 0

    # All 5 canonical Math Diagnostic Plates validate & render cleanly
    plates = [
        (collect_math_reliability_plate(events, session_id="math-test"), "line_bar"),
        (collect_math_mcnemar_plate(events, session_id="math-test"), "hbar"),
        (collect_math_kloster_martingale_plate(events, session_id="math-test"), "line"),
        (collect_math_auroc_delong_plate(events, session_id="math-test"), "hbar"),
        (collect_math_conformal_eb_plate(events, session_id="math-test"), "line"),
    ]
    for ds, expected_gt in plates:
        ver = validate_uniform_graph_dataset(ds)
        assert ver["ok"], f"{ds['dataset_id']} failed validation: {ver['errors']}"
        assert ds["recommended_graph_type"] == expected_gt
        png, hits, _ = render_uniform_graph_png_bytes(ds, {"graph_type": expected_gt}, width=1120, height=630, scale=1, use_cache=False)
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
        assert len(png) > 15_000
        assert len(hits) > 0

    # Uniform dispatcher parity check
    for mspec in UNIFORM_MATH_SPECS:
        ds_m = collect_math_plate(mspec.id, events=events, session_id="math-test")
        assert ds_m["dataset_id"] == mspec.id
        assert validate_uniform_graph_dataset(ds_m)["ok"]


def test_delong_empirical_bernstein_conformal_jsd_and_c99_parity() -> None:
    import cairo
    from caustic.gem_graph_math import (
        build_math_proof_certificate,
        c99_uniform_graph_math_parity,
        delong_auroc_ci,
        delong_paired_auroc_test,
        ece_with_bca_ci,
        empirical_bernstein_confidence_sequence,
        jensen_shannon_divergence,
        split_conformal_prediction,
    )
    from caustic.gem_presentation_deck import build_math_audit_research_deck, render_deck_slide
    from caustic.gem_wordchart_studio import build_handout_markdown, build_wordchart_from_telemetry
    from caustic.telemetry_stats import EmpiricalBernsteinConfidenceMonitor

    # 1. Exact DeLong AUROC vs brute-force Mann-Whitney U + paired covariance contraction
    scores_a = [0.94, 0.89, 0.82, 0.78, 0.78, 0.62, 0.56, 0.41, 0.29, 0.20]
    scores_b = [0.85, 0.80, 0.75, 0.70, 0.73, 0.58, 0.60, 0.44, 0.34, 0.24]
    labels = [1, 1, 1, 1, 0, 1, 0, 0, 0, 0]
    dl = delong_auroc_ci(scores_a, labels)
    pos = [s for s, y in zip(scores_a, labels) if y]
    neg = [s for s, y in zip(scores_a, labels) if not y]
    mw = sum((1.0 if x > y else (0.5 if x == y else 0.0)) for x in pos for y in neg) / (len(pos) * len(neg))
    assert abs(dl["auroc"] - mw) < 1e-14
    assert dl["auroc_identity_residual"] < 1e-14
    assert 0.0 <= dl["ci_lo"] <= dl["auroc"] <= dl["ci_hi"] <= 1.0

    dp = delong_paired_auroc_test(scores_a, scores_b, labels)
    assert dp["valid"] is True
    assert dp["cov_ab"] > 0.0
    assert dp["var_diff"] < dp["var_a"] + dp["var_b"]
    assert 0.0 <= dp["p_value"] <= 1.0

    # 2. Empirical Bernstein anytime-valid CS: simultaneous Type-I <= 0.05 & strictly tighter than Hoeffding
    rng = random.Random(2027)
    miscov = 0
    ratios: list[float] = []
    for _ in range(200):
        seq = [0.76 if rng.random() < 0.5 else 0.84 for _ in range(100)]
        eb = empirical_bernstein_confidence_sequence(seq, lower=0.0, upper=1.0, alpha=0.05)
        ratios.append(eb["width_ratio_eb_vs_hoeffding"])
        if any(lo > 0.80 + 1e-12 or hi < 0.80 - 1e-12 for lo, hi in zip(eb["eb_low"], eb["eb_high"])):
            miscov += 1
    assert miscov / 200.0 <= 0.05
    assert (sum(ratios) / len(ratios)) < 0.55

    mon = EmpiricalBernsteinConfidenceMonitor(lower=0.0, upper=1.0, alpha=0.05)
    for v in [0.82, 0.85, 0.79, 0.84, 0.81, 0.83]:
        snap_m = mon.update(v)
    assert snap_m["n"] == 6 and snap_m["eb_low"] <= snap_m["mean"] <= snap_m["eb_high"]

    # 3. Split Conformal finite-sample coverage sandwich & ECE BCa CI & JSD
    sc = split_conformal_prediction([0.04, 0.09, 0.12, 0.18, 0.24, 0.29, 0.35, 0.41, 0.49], alpha=0.10, test_scores=[0.05, 0.21, 0.44, 0.62])
    assert sc["order_index_k"] == 9
    assert abs(sc["q_hat"] - 0.49) < 1e-12
    assert sc["theoretical_lo"] >= 0.90 - 1e-12
    assert sc["empirical_coverage"] == 0.75

    ece_res = ece_with_bca_ci(scores_a, labels, n_bins=5, n_boot=120, seed=7)
    assert 0.0 <= ece_res["ece_bca_ci"][0] <= ece_res["ece_bca_ci"][1] <= 1.0
    assert 0.0 <= ece_res["brier_bca_ci"][0] <= ece_res["brier_bca_ci"][1] <= 1.0

    js1 = jensen_shannon_divergence([0.6, 0.3, 0.1], [0.2, 0.5, 0.3])
    js2 = jensen_shannon_divergence([0.2, 0.5, 0.3], [0.6, 0.3, 0.1])
    assert abs(js1["d_js_nats"] - js2["d_js_nats"]) < 1e-15
    assert 0.0 < js1["d_js_bits"] <= 1.0

    # 4. Freestanding C99 Q0.15/Q16.16 hardware parity & SHA-384 Proof Certificate
    import shutil
    import subprocess
    import caustic.gem_graph_math as _gm

    c99_dir = ROOT_DIR / "native" / "c99"
    so_path = c99_dir / "libdri_uniform_graph_math.so"
    if not so_path.is_file() and shutil.which("gcc") and (c99_dir / "dri_uniform_graph_math.c").is_file():
        obj_tmp = c99_dir / ".test_dri_ugm.o"
        subprocess.run(
            ["gcc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror", "-ffreestanding", "-fno-builtin", "-fPIC", "-c", str(c99_dir / "dri_uniform_graph_math.c"), "-o", str(obj_tmp)],
            check=True,
        )
        nm_out = subprocess.check_output(["nm", "-u", str(obj_tmp)], text=True).strip()
        assert nm_out == "", f"Expected zero libc imports, got: {nm_out}"
        subprocess.run(["gcc", "-shared", "-nostdlib", "-o", str(so_path), str(obj_tmp)], check=True)
        obj_tmp.unlink(missing_ok=True)
        _gm._C99_UGM_SEARCHED = False
        _gm._C99_UGM_LIB = None

    par = c99_uniform_graph_math_parity([0.54, 0.24, 0.13, 0.06, 0.03], k=34, n=40)
    assert par["c99_available"] is True
    assert par["parity_ok"] is True
    assert par["constitutional_mask"] == 0x09
    assert par["deltas"]["a_tau_diff"] == 0
    assert par["max_continuous_error"] < 2e-4

    cert = build_math_proof_certificate([], session_id="cert-test", run_sympy=True)
    assert cert["sympy"]["all_proved"] is True
    assert cert["sympy"]["n_theorems"] == 20
    assert cert["c99_fixed_point_parity"]["parity_ok"] is True
    assert len(cert["certificate_sha384"]) == 96

    # 5. Wordchart formal math auto-embedding & Presentation Deck 6-slide Math Audit Deck
    evs = [
        {"model": "ollama/gemma4:e4b", "item_id": f"Q{i}", "correct": (i < 8), "phi4": 0.90 if i < 8 else 0.40, "a_tau": 1}
        for i in range(10)
    ]
    wdoc = build_wordchart_from_telemetry(evs, None, session_id="wc-math")
    fm = wdoc.summary_kpis.get("formal_math") or {}
    assert "cohort_wilson_95_pct" in fm and "brier_binned" in fm and "delong_auroc_pct" in fm
    md = build_handout_markdown(wdoc)
    assert "Wilson 95% CI" in md and "Murphy 3-Way Brier" in md and "DeLong Exact AUROC" in md

    deck = build_math_audit_research_deck(evs, None, session_id="deck-math")
    assert len(deck.slides) == 6
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 960, 540)
    cr = cairo.Context(surf)
    for idx in range(len(deck.slides)):
        info = render_deck_slide(cr, 960, 540, deck, idx, events=evs, hud=None)
        assert info["slide_index"] == idx
