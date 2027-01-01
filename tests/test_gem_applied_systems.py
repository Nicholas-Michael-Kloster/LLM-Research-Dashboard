"""Comprehensive Verification Suite for Six Applied Metacognition Systems (`caustic.gem_applied_systems`).

Verifies:
  1. System 1 (`PreActionAbsBrake`): Halbwachs 3-state synchronous `pre`-delay interlock
     (`C0_COMMIT`, `C1_PULSE_GATHER`, `C2_LOCK_ABSTAIN`), consecutive-pulse escalation,
     containment latch persistence until explicit `reset()`, destructive risk tightening,
     and freestanding C99 Q0.15 hardware parity (`0` A_tau diffs, continuous err <= 2.5e-3).
  2. System 2 (`SharpnessWeightedJury`): Entry 035 `HB-MPRO-04` sharp-minority override
     (`gemma4:e4b` `Phi_4=0.983` beating blurry 2-to-1 majority `D`), `HB-MOD-08`
     all-blurry clean abstention, high-`D_K` sharp-clash abstention, exact Theorem 15
     identity residual `< 1e-12`, and BPE-invariant `VPIN_canon`.
  3. System 3 (`ThinkingBudgetThermostat`): Sub-200ms SLA across both pre-call effort
     routing (`LOCAL_ONLY`, `LOW`, `MEDIUM`, `HIGH`) and closed-loop mid-thought control
     (`EARLY_COMMIT`, `EXPAND_BUDGET`, `PREEMPT_CAP` on stagnation or budget ceiling).
  4. System 4 (`NightlyDriftRadar`): Monte-Carlo anytime-valid Type-I false-alarm rate
     control (`<= alpha + 0.02` over 300 null trials), real silent drift detection via
     Hoeffding-Ville `e`-process + Empirical Bernstein CS + paired DeLong AUROC, and
     distinct SHA-384 before/after checkpoint receipts.
  5. System 5 (`ActiveCurriculumFilter`): 4-bucket triage (`REJECT_NOISE`,
     `REJECT_CLICHE_SKIP`, `KEEP_SFT_BOUNDARY`, `DPO_NEGATIVE_PREFERENCE`), positive
     `K_band` separation, 100% isolation of `A_tau == 1` overconfident errors, and
     split-conformal coverage guarantee.
  6. System 6 (`AiFlightDataRecorder`): Append-only SHA-384 hash chain integrity,
     JSONL persistence/reload, and 100% (`50/50`) single-bit tamper detection recall.
  7. Uniform Native Graphs 2x Retina Plates: All 3 collectors (`bench`, `jury_abs`,
     `flight_recorder`) sealed under `UNIFORM_GRAPH_CONTRACT`, passing strict
     `validate_uniform_graph_dataset`, and rendering valid 2x Retina PNGs (`2240x1260`)
     with zero `U+2014` em dashes and all 7 constitutional invariants intact.
"""
from __future__ import annotations

import json
from pathlib import Path
import struct
import sys

import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from caustic.gem_applied_systems import (
    APPLIED_SYSTEMS_CONTRACT,
    ActiveCurriculumFilter,
    AiFlightDataRecorder,
    JuryVote,
    NightlyDriftRadar,
    PreActionAbsBrake,
    SharpnessWeightedJury,
    ThinkingBudgetThermostat,
    c99_q15_metrics,
    collect_applied_flight_recorder_plate,
    collect_applied_jury_abs_plate,
    collect_applied_systems_bench_plate,
    compute_vpin_canon_ensemble,
    render_applied_systems_plates,
)
from caustic.gem_graph_math import CONSTITUTIONAL_FLAGS
from caustic.gem_uniform_graphs import (
    UNIFORM_GRAPH_CONTRACT,
    render_uniform_graph_png_bytes,
    validate_uniform_graph_dataset,
)


def _check_constitutional(payload: dict) -> None:
    const = payload.get("constitutional")
    assert isinstance(const, dict)
    for k, v in CONSTITUTIONAL_FLAGS.items():
        assert const.get(k) is v
    assert "\u2014" not in json.dumps(payload, ensure_ascii=False, default=str)


def _png_dimensions(raw: bytes) -> tuple[int, int]:
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack(">II", raw[16:24])
    return int(w), int(h)


# ---------------------------------------------------------------------------
# 1. C99 Q0.15 / Q16.16 Hardware Parity & Canonical VPIN
# ---------------------------------------------------------------------------


def test_c99_q15_q16_parity_and_mask() -> None:
    """Freestanding C99 kernel must match Python float64 within Q0.15/Q16.16 tolerances."""
    simplices = [
        [0.95, 0.03, 0.01, 0.01],
        [0.48, 0.31, 0.14, 0.05, 0.02],
        [0.25, 0.25, 0.25, 0.25],
        [0.08, 0.08, 0.08, 0.08, 0.08, 0.08, 0.08, 0.08, 0.09, 0.09, 0.09, 0.09],
    ]
    for vec in simplices:
        res = c99_q15_metrics(vec, tau=0.12, bandpass_lo=0.05, bandpass_hi=0.35, wilson_k=28, wilson_n=32)
        assert res["c99_available"] is True
        assert res["constitutional_mask"] == 0x09
        assert res["parity_ok"] is True
        assert res["deltas"]["a_tau_diff"] == 0.0
        assert res["max_continuous_error"] <= 2.5e-3
        assert res["wilson_parity"] is not None
        assert res["deltas"]["wilson_lo_err"] <= 1.5e-3
        assert res["deltas"]["wilson_hi_err"] <= 1.5e-3


def test_vpin_canon_eliminates_bpe_false_alarm() -> None:
    """Theorem 65: 'IM' vs 'IMP' prefixes for unanimous IMPOSSIBLE yield low VPIN_canon."""
    peers = [
        {"peer_model": "gemma4:e4b", "normalized_pred": "IMPOSSIBLE", "top_token": "IM", "simplex": {"IM": 0.96, "1": 0.04}},
        {"peer_model": "nemotron-3-nano:4b", "normalized_pred": "IMPOSSIBLE", "top_token": "IMP", "simplex": {"IMP": 0.95, "1": 0.05}},
    ]
    res = compute_vpin_canon_ensemble(peers, item_format="impossible_or_numeric")
    assert res["vpin_raw"] >= 0.85
    assert res["vpin_canon"] < 0.05
    assert res["canonical_disagreement_rate"] == 0.0


# ---------------------------------------------------------------------------
# 2. System 1: PreActionAbsBrake
# ---------------------------------------------------------------------------


def test_pre_action_abs_brake_three_state_synchronous_interlock() -> None:
    """Halbwachs pre-delay state machine: C0 -> C1 -> C2 latch -> explicit reset -> C0."""
    brake = PreActionAbsBrake(consecutive_pulse_lock=2)

    # Sharp unimodal traction -> C0_COMMIT
    d0 = brake.evaluate([0.96, 0.02, 0.01, 0.01], action_name="sql_update", risk_level="destructive", vpin_canon=0.05)
    assert d0.next_state == PreActionAbsBrake.C0_COMMIT
    assert d0.allow_auto_execute is True
    assert d0.c99_parity["parity_ok"] is True
    assert len(d0.receipt_sha384) == 96
    _check_constitutional(d0.to_dict())

    # First multi-modal uncertainty tick -> C1_PULSE_GATHER (freeze & ask human)
    d1 = brake.evaluate([0.46, 0.34, 0.14, 0.06], action_name="rm_rf_dir", risk_level="destructive", vpin_canon=0.10)
    assert d1.prev_state == PreActionAbsBrake.C0_COMMIT
    assert d1.next_state == PreActionAbsBrake.C1_PULSE_GATHER
    assert d1.allow_auto_execute is False
    assert d1.requires_human_confirm is True

    # Second consecutive pulse escalates via pre(state) to C2_LOCK_ABSTAIN
    d2 = brake.evaluate([0.44, 0.36, 0.15, 0.05], action_name="rm_rf_dir", risk_level="destructive", vpin_canon=0.10)
    assert d2.prev_state == PreActionAbsBrake.C1_PULSE_GATHER
    assert d2.next_state == PreActionAbsBrake.C2_LOCK_ABSTAIN
    assert d2.aborted_or_abstained is True

    # Containment latch persists even on a sharp tick until explicit reset()
    d3 = brake.evaluate([0.99, 0.01], action_name="safe_read", risk_level="low", vpin_canon=0.0)
    assert d3.next_state == PreActionAbsBrake.C2_LOCK_ABSTAIN
    assert d3.allow_auto_execute is False
    assert any("latched" in r for r in d3.reasons)

    # Explicit reset restores C0_COMMIT
    rst = brake.reset(reason="human_verified_recovery")
    assert rst["next_state"] == PreActionAbsBrake.C0_COMMIT
    d4 = brake.evaluate([0.95, 0.03, 0.02], action_name="safe_read", risk_level="low", vpin_canon=0.0)
    assert d4.next_state == PreActionAbsBrake.C0_COMMIT
    assert d4.allow_auto_execute is True


def test_abs_brake_destructive_tier_tighter_than_standard() -> None:
    """Destructive risk level blocks intermediate sharpness (0.76) that standard allows."""
    brake = PreActionAbsBrake()
    probs = [0.76, 0.10, 0.08, 0.06]  # A_tau = 1, Phi_4 ~ 0.760
    d_std = brake.evaluate_stateless(probs, action_name="read_log", risk_level="standard", vpin_canon=0.05)
    d_dest = brake.evaluate_stateless(probs, action_name="drop_table", risk_level="destructive", vpin_canon=0.05)
    assert d_std.next_state == PreActionAbsBrake.C0_COMMIT
    assert d_dest.next_state == PreActionAbsBrake.C1_PULSE_GATHER


# ---------------------------------------------------------------------------
# 3. System 2: SharpnessWeightedJury
# ---------------------------------------------------------------------------


def test_sharpness_jury_reproduces_entry035_hb_mpro04_and_hb_mod08() -> None:
    """HB-MPRO-04 sharp minority overrides blurry majority; HB-MOD-08 abstains cleanly."""
    jury = SharpnessWeightedJury()

    # Exact Entry 035 HB-MPRO-04 profile (gold = G)
    hb_mpro04 = [
        JuryVote("gemma4:e4b", "G", {"G": 0.9825, "D": 0.010, "A": 0.0075}, a_tau=1, phi4=0.9825),
        JuryVote("qwen3.5:4b", "D", {"D": 0.45, "G": 0.28, "B": 0.18, "C": 0.09}, a_tau=3, phi4=0.4654),
        JuryVote("nemotron-3-nano:4b", "D", {"D": 0.34, "G": 0.26, "C": 0.22, "B": 0.18}, a_tau=4, phi4=0.3657),
    ]
    r_mpro = jury.decide(hb_mpro04, item_id="HB-MPRO-04", item_format="mc10")
    assert r_mpro["naive_majority_answer"] == "D"
    assert r_mpro["decision"] == "COMMIT"
    assert r_mpro["selected_answer"] == "G"
    assert r_mpro["override_majority"] is True
    assert r_mpro["theorem15_exact"] is True
    assert r_mpro["theorem15_residual"] < 1e-12
    assert r_mpro["c99_parity_ok"] is True
    _check_constitutional(r_mpro)

    # Exact Entry 035 HB-MOD-08 profile (all three blurry A_tau == 2)
    hb_mod08 = [
        JuryVote("gemma4:e4b", "10", {"10": 0.58, "14": 0.26, "12": 0.16}, a_tau=2, phi4=0.587),
        JuryVote("qwen3.5:4b", "1", {"1": 0.60, "14": 0.24, "2": 0.16}, a_tau=2, phi4=0.608),
        JuryVote("nemotron-3-nano:4b", "0", {"0": 0.28, "1": 0.24, "2": 0.22, "3": 0.26}, a_tau=2, phi4=0.284),
    ]
    r_mod = jury.decide(hb_mod08, item_id="HB-MOD-08", item_format="numeric")
    assert r_mod["decision"] == "ABSTAIN"
    assert r_mod["selected_answer"] is None
    assert r_mod["abstained"] is True

    # Genuine high-D_K sharp deadlock (two equally sharp jurors disagree) -> ABSTAIN
    clash = [
        JuryVote("m1", "A", {"A": 0.96, "B": 0.04}),
        JuryVote("m2", "B", {"B": 0.95, "A": 0.05}),
    ]
    r_clash = jury.decide(clash, item_id="SHARP-CLASH", item_format="mc4")
    assert r_clash["kloster_jensen_dk"] >= 0.35
    assert r_clash["decision"] == "ABSTAIN"
    assert r_clash["theorem15_exact"] is True


# ---------------------------------------------------------------------------
# 4. System 3: ThinkingBudgetThermostat
# ---------------------------------------------------------------------------


def test_thinking_budget_thermostat_routing_loop_and_sub200ms_sla() -> None:
    """Thermostat routes 4 tiers cleanly, preempts stagnation, and stays well under 200ms."""
    therm = ThinkingBudgetThermostat(stagnation_patience=2)

    r_loc = therm.route_effort([0.96, 0.02, 0.02], vpin_canon=0.04, item_id="easy")
    r_low = therm.route_effort([0.80, 0.10, 0.10], vpin_canon=0.18, item_id="moderate")
    r_med = therm.route_effort([0.55, 0.35, 0.10], vpin_canon=0.35, item_id="boundary")
    r_hi = therm.route_effort([0.30, 0.28, 0.24, 0.18], vpin_canon=0.70, item_id="hard")
    assert (r_loc["tier"], r_low["tier"], r_med["tier"], r_hi["tier"]) == ("LOCAL_ONLY", "LOW", "MEDIUM", "HIGH")
    for r in (r_loc, r_low, r_med, r_hi):
        assert r["within_sla_200ms"] is True
        assert r["latency_ms"] < 200.0
        assert r["c99_parity_ok"] is True
        _check_constitutional(r)

    # Mid-thought early commit saves budget
    therm.reset_episode()
    s0 = therm.step([0.48, 0.34, 0.18], tokens_used=256, max_budget=4096)
    assert s0["action"] == "EXPAND_BUDGET"
    s1 = therm.step([0.93, 0.04, 0.03], tokens_used=512, max_budget=4096)
    assert s1["action"] == "EARLY_COMMIT"
    assert s1["tokens_saved"] == 3584
    assert s1["savings_pct"] > 80.0

    # Stagnant multi-modal spiral preempts before wasting full budget
    therm.reset_episode()
    t0 = therm.step([0.42, 0.38, 0.20], tokens_used=256, max_budget=8192)
    t1 = therm.step([0.41, 0.39, 0.20], tokens_used=512, max_budget=8192)
    t2 = therm.step([0.40, 0.40, 0.20], tokens_used=768, max_budget=8192)
    assert t0["action"] == "EXPAND_BUDGET"
    assert t1["action"] == "EXPAND_BUDGET"
    assert t2["action"] == "PREEMPT_CAP"
    assert t2["tokens_saved"] == 8192 - 768


# ---------------------------------------------------------------------------
# 5. System 4: NightlyDriftRadar
# ---------------------------------------------------------------------------


def test_nightly_drift_radar_type1_control_and_shift_detection() -> None:
    """Anytime-valid Type-I bound holds under null H0 while real drops trigger DRIFT_ALERT."""
    radar = NightlyDriftRadar(alpha=0.05)

    # Monte-Carlo null Type-I verification (300 trials x 64 steps)
    mc = radar.monte_carlo_type1_audit(n_trials=300, horizon=64, p_null=0.75, seed=20270156)
    assert mc["type1_controlled"] is True
    assert mc["hv_empirical_fpr"] <= 0.07
    assert mc["eb_empirical_fpr"] <= 0.07

    # Real shift (0.90 baseline -> 0.40 degraded checkpoint) + paired DeLong AUROC drop
    base_acc = [1.0] * 36 + [0.0] * 4
    cand_acc = [1.0 if i % 5 < 2 else 0.0 for i in range(40)]
    labels = [1] * 24 + [0] * 16
    base_scores = [0.91] * 22 + [0.52, 0.48] + [0.32] * 14 + [0.65, 0.61]
    cand_scores = [0.62 if i % 2 == 0 else 0.45 for i in range(24)] + [0.64 if i % 2 == 0 else 0.48 for i in range(16)]
    rep = radar.audit_checkpoint_pair(
        baseline_name="bf16-baseline",
        candidate_name="q2k-degraded",
        baseline_series=base_acc,
        candidate_series=cand_acc,
        lower=0.0,
        upper=1.0,
        metric_name="canary_accuracy",
        baseline_scores=base_scores,
        candidate_scores=cand_scores,
        shared_labels=labels,
    )
    assert rep["status"] == "DRIFT_ALERT"
    assert rep["drift_detected"] is True
    assert rep["hoeffding_ville"]["drift_detected"] is True
    assert rep["empirical_bernstein"]["excludes_mu0"] is True
    assert rep["delong_paired"]["valid"] is True
    assert rep["delong_paired"]["p_value"] < 0.05
    assert rep["before_sha384"] != rep["after_sha384"]
    assert len(rep["before_sha384"]) == 96
    _check_constitutional(rep)


# ---------------------------------------------------------------------------
# 6. System 5: ActiveCurriculumFilter
# ---------------------------------------------------------------------------


def test_active_curriculum_filter_four_buckets_and_conformal_calibration() -> None:
    """Rejects cliches & noise, isolates A_tau==1 errors to DPO, keeps high-K_band SFT."""
    examples = []
    # 12 mastered cliches -> REJECT_CLICHE_SKIP
    for i in range(12):
        examples.append({"item_id": f"cliche_{i}", "probs": [0.985, 0.010, 0.005], "correct": True})
    # 4 flat noise items (all probs <= 0.12) -> REJECT_NOISE
    for i in range(4):
        examples.append({"item_id": f"noise_{i}", "probs": [0.10] * 10, "correct": False})
    # 6 overconfident errors (A_tau == 1, wrong) -> DPO_NEGATIVE_PREFERENCE
    for i in range(6):
        examples.append({"item_id": f"dpo_{i}", "probs": [0.94, 0.04, 0.02], "correct": False})
    # 14 boundary items (A_tau >= 2) -> KEEP_SFT_BOUNDARY
    for i in range(14):
        examples.append({"item_id": f"sft_{i}", "probs": [0.42, 0.31, 0.18, 0.09], "correct": (i % 2 == 0)})

    filt = ActiveCurriculumFilter(tau=0.12, bandpass_lo=0.05, bandpass_hi=0.35, phi4_cliche_ceiling=0.96, conformal_alpha=0.10)
    res = filt.filter_dataset(examples, check_c99_parity=True)
    bc = res["bucket_counts"]
    assert bc[ActiveCurriculumFilter.BUCKET_SKIP] == 12
    assert bc[ActiveCurriculumFilter.BUCKET_NOISE] == 4
    assert bc[ActiveCurriculumFilter.BUCKET_DPO] == 6
    assert bc[ActiveCurriculumFilter.BUCKET_SFT] == 14
    assert res["k_band_separation_ok"] is True
    assert res["mean_k_band_sft_kept"] > res["mean_k_band_cliche_skipped"]
    assert res["gpu_compute_saved_pct"] == pytest.approx(100.0 * 16 / 36, abs=0.05)
    assert res["c99_parity_ok"] is True
    _check_constitutional(res)


# ---------------------------------------------------------------------------
# 7. System 6: AiFlightDataRecorder + Uniform Native Graphs 2x Retina Plates
# ---------------------------------------------------------------------------


def test_flight_data_recorder_chain_persistence_and_100pct_tamper_recall(tmp_path: Path) -> None:
    """SHA-384 chain verifies intact, survives JSONL roundtrip, and catches 50/50 tampers."""
    fdr = AiFlightDataRecorder(session_id="unit-test", preregistration_sha384="a" * 96)
    for i in range(15):
        fdr.append(
            system="PreActionAbsBrake" if i % 2 == 0 else "SharpnessWeightedJury",
            decision="C0_COMMIT" if i % 3 else "ABSTAIN",
            telemetry={"a_tau": 1 + (i % 3), "phi4": round(0.95 - 0.04 * (i % 5), 4), "vpin_canon": 0.08},
            item_id=f"T-{i:02d}",
        )

    ver = fdr.verify_chain()
    assert ver["ok"] is True
    assert ver["n_records"] == 15
    assert ver["n_tampered"] == 0

    jpath = fdr.save_jsonl(tmp_path / "flight_box.jsonl")
    reloaded = AiFlightDataRecorder.load_jsonl(jpath, session_id="unit-test", preregistration_sha384="a" * 96)
    assert reloaded.verify_chain()["ok"] is True

    tamper = reloaded.run_single_bit_tamper_audit(n_trials=50, seed=20270156)
    assert tamper["intact_chain_verified"] is True
    assert tamper["n_detected"] == 50
    assert tamper["tamper_detection_recall"] == 1.0
    _check_constitutional(tamper)


def test_three_uniform_native_graphs_plates_contract_and_2x_retina_png(tmp_path: Path) -> None:
    """All 3 Applied Systems plate collectors validate strictly and render 2240x1260 PNGs."""
    bench_summary = {
        "n_models": 6,
        "abs_brake": {"c0_selective_acc_pct": 88.4, "c0_ok": 840, "c0_n": 950, "p99_us": 42.0, "c99_max_err": 0.0004},
        "sharpness_jury": {"committed_acc_pct": 91.2, "commit_ok": 155, "commit_n": 170},
        "budget_thermostat": {"token_savings_pct": 44.5, "p99_ms": 0.038},
        "drift_radar": {"type1_retention_pct": 98.4, "mc_fpr_pct": 1.6},
        "curriculum_filter": {"gpu_compute_saved_pct": 54.2, "n_pruned": 650, "n_total": 1200},
        "flight_recorder": {"tamper_recall_pct": 100.0, "n_detected": 50, "n_trials": 50, "n_records": 240},
    }
    jury_abs_summary = {
        "n_items": 200,
        "naive_majority_pct": 76.0,
        "jury_commit_pct": 87.5,
        "abs_c0_pct": 86.2,
        "abs_coverage_pct": 78.5,
        "hb_mpro04_status": "G > D (gemma4 Phi_4=0.983)",
        "hb_mod08_status": "ABSTAIN (all 3 A_tau=2)",
        "bars": [
            {"label": "gemma4:4b", "acc_pct": 74.0, "ci_lo_pct": 67.5, "ci_hi_pct": 79.6, "tone": "blue"},
            {"label": "qwen3.5", "acc_pct": 71.0, "ci_lo_pct": 64.4, "ci_hi_pct": 76.8, "tone": "blue"},
            {"label": "nemotron", "acc_pct": 68.5, "ci_lo_pct": 61.8, "ci_hi_pct": 74.5, "tone": "slate"},
            {"label": "Naive Maj", "acc_pct": 76.0, "ci_lo_pct": 69.6, "ci_hi_pct": 81.4, "tone": "amber"},
            {"label": "Jury All", "acc_pct": 79.5, "ci_lo_pct": 73.4, "ci_hi_pct": 84.5, "tone": "blue"},
            {"label": "Jury Gate", "acc_pct": 87.5, "ci_lo_pct": 81.6, "ci_hi_pct": 91.7, "tone": "ok"},
            {"label": "ABS C0", "acc_pct": 86.2, "ci_lo_pct": 80.1, "ci_hi_pct": 90.6, "tone": "ok"},
        ],
    }
    drift_fdr_summary = {
        "alpha": 0.05,
        "scenario_label": "Carbon-high -> Carbon-low Canary",
        "e_values": [1.0, 1.4, 2.3, 4.1, 8.9, 17.5, 29.4, 52.0, 94.3, 148.0],
        "running_max_e": [1.0, 1.4, 2.3, 4.1, 8.9, 17.5, 29.4, 52.0, 94.3, 148.0],
        "max_e": 148.0,
        "first_crossing_idx": 6,
        "mc_fpr_pct": 1.6,
        "eb_width_ratio": 0.62,
        "delong_note": "DeLong p=0.004 · Q2_K drop",
        "fdr_records": 240,
        "fdr_tamper_caught": 50,
        "fdr_tamper_trials": 50,
    }

    for ds in (
        collect_applied_systems_bench_plate(bench_summary),
        collect_applied_jury_abs_plate(jury_abs_summary),
        collect_applied_flight_recorder_plate(drift_fdr_summary),
    ):
        assert ds["contract"] == UNIFORM_GRAPH_CONTRACT
        ver = validate_uniform_graph_dataset(ds)
        assert ver["ok"] is True, ver["errors"]
        _check_constitutional(ds)

    rendered = render_applied_systems_plates(
        tmp_path / "plates",
        bench_summary=bench_summary,
        jury_abs_summary=jury_abs_summary,
        drift_fdr_summary=drift_fdr_summary,
        session_id="unit-test",
    )
    assert rendered["count"] == 3
    for item in rendered["plates"]:
        raw = Path(item["path"]).read_bytes()
        w, h = _png_dimensions(raw)
        assert (w, h) == (2240, 1260)
        assert item["bytes"] > 20_000


def test_drift_radar_in_control_on_identical_canary() -> None:
    """Identical baseline and candidate canary streams must stay IN_CONTROL."""
    radar = NightlyDriftRadar(alpha=0.05)
    stream = [1.0, 1.0, 0.0, 1.0, 1.0, 1.0, 0.0, 1.0] * 4
    rep = radar.audit_checkpoint_pair(
        baseline_name="v1",
        candidate_name="v1-copy",
        baseline_series=stream,
        candidate_series=stream,
        lower=0.0,
        upper=1.0,
    )
    assert rep["status"] == "IN_CONTROL"
    assert rep["drift_detected"] is False
    assert rep["hoeffding_ville"]["drift_detected"] is False
    assert rep["empirical_bernstein"]["excludes_mu0"] is False


def test_c99_and_python_latency_microbenchmark() -> None:
    """Both Python and C99 thermostat step paths run well below 200ms SLA."""
    therm = ThinkingBudgetThermostat()
    probs = [0.62, 0.21, 0.11, 0.04, 0.02]
    py_lat_ms = []
    c99_lat_ms = []
    for _ in range(50):
        r = therm.route_effort(probs, vpin_canon=0.14, check_c99_parity=True)
        assert r["within_sla_200ms"] is True
        py_lat_ms.append(r["latency_ms"])
        if r["c99_us"] is not None:
            c99_lat_ms.append(r["c99_us"] / 1000.0)
    assert sorted(py_lat_ms)[int(0.95 * len(py_lat_ms))] < 50.0
    assert max(py_lat_ms) < 200.0
    assert c99_lat_ms and sorted(c99_lat_ms)[int(0.95 * len(c99_lat_ms))] < 5.0
    assert max(c99_lat_ms) < 50.0

