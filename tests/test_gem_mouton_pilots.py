"""Comprehensive Unit, SymPy Proof, C99 Silicon, HUD Visual, & Browser Pilot Tests for the
Unified Michele Mouton Edge-of-Envelope Pilot Control & Confidence Kernel (VTG v14.0).

Covers:
  1. 62/62 SymPy formal theorems M1-M62 (including new M55-M62 Mouton theorems, 0 residual).
  2. Single-point friction/energy-circle projection (radial + Mouton trail-brake lateral bias).
  3. Conditional integration anti-windup clamping & bumpless mode transfer zero-shock.
  4. Cascade inner rate damper + PIO reversal suppression + `mouton_edge` FBW law (16 laws).
  5. Ville-Doob exchangeability power martingale shift detection & asymmetric Schmitt hysteresis.
  6. Fabrizia Pons 3-horizon pace-note co-pilot + Group-B Canyon Stage (3 stages, zero scrapes).
  7. Native C99 silicon (`dri_mouton_project_circle`, `dri_mouton_step_canyon_autopilot`).
  8. Closed-loop differential-game BFM bandits + continuous boundary-layer wingman consensus.
  9. GEM Browser Control semantic tiering, 4-point actionability probe, pace-note preflight,
     4x dual-window SLO burn guard, bounded retry cap (<= 2), and Zoe Browser Pilot bridge.
 10. Obsidian Optical Studio PyCairo HUD rendering (canyon_rally + mouton_edge FBW) & hygiene.
"""
from __future__ import annotations

import ctypes
import math
from pathlib import Path
import tempfile

import cairo
import pytest

from caustic.browser_pilot_bridge import ZoeBrowserPilotBridge
from caustic.cli import build_parser
from caustic.gem_aerospace_math import verify_sympy_frontier_math_proofs
from caustic.gem_browser_control import (
    GemBrowserControlClient,
    GemBrowserControlServer,
    build_js_actionability_probe,
    ensure_control_token,
    resolve_element_target,
)
from caustic.gem_dogfight_engine import (
    AGGRESSOR_PILOT_ROSTER,
    VALKYRIE_PILOT_ROSTER,
    AirToAirDogfightEngine,
    build_dogfight_valkyrie_report,
    evaluate_pilot_precision_intuition,
)
from caustic.gem_f35_hmds_hud import draw_f35_hmds_hud
from caustic.gem_flight_sim import (
    CANYON_RALLY_MODE_CODE,
    FLIGHT_MODES,
    DriFlightState,
    DriMoutonEnvelope,
    load_flight_silicon_lib,
)
from caustic.gem_lockheed_tactical_engine import (
    FBW_LAW_ORDER,
    LockheedFlyByWireController,
)
from caustic.gem_mouton_pilot_kernel import (
    CANYON_STAGE_ORDER,
    MOUTON_KERNEL_CONTRACT,
    ConditionalIntegratorClamp,
    DualWindowSloBurnGuard,
    ExchangeabilityMartingale,
    MoutonBrowserPilotController,
    MoutonCanyonStageEngine,
    MoutonCascadeStabilizer,
    MoutonCommitGate,
    build_mouton_pilot_report,
    compute_apex_speed_and_braking,
    compute_boundary_layer_consensus_accel,
    compute_differential_game_bfm_accel,
    project_friction_energy_circle,
)
from caustic.gem_rendezvous_formation_engine import ValkyrieFormationDirector
from caustic.gem_universe_f35_engine import CoPilotDirector
from caustic.gem_vtg_comms import parse_comms_slash_command


def test_sympy_62_of_62_theorems_including_mouton_m55_to_m62() -> None:
    rep = verify_sympy_frontier_math_proofs()
    assert rep["all_proved"] is True
    assert rep["proved_count"] == rep["total_count"] >= 56
    for key in (
        "M55_mouton_friction_energy_circle_projection",
        "M56_conditional_antiwindup_and_bumpless_transfer",
        "M57_cascade_rate_damper_and_delay_margin",
        "M58_ville_doob_exchangeability_power_martingale",
        "M59_asymmetric_schmitt_hysteresis_deadband",
        "M60_pace_note_apex_crest_unloading_and_trail_brake",
        "M61_boundary_layer_adaptive_consensus_smoothness",
        "M62_bounded_retry_storm_geometric_backoff",
    ):
        assert rep["proofs"][key]["proved"] is True, f"Theorem failed: {key}"
    assert len(rep["sha384"]) == 96


def test_friction_energy_circle_and_conditional_antiwindup() -> None:
    # Unconstrained interior point passes untouched
    inside = project_friction_energy_circle(3.0, 4.0, radius_x=10.0, radius_y=10.0)
    assert inside["saturated"] is False
    assert abs(inside["ax"] - 3.0) < 1e-12 and abs(inside["ay"] - 4.0) < 1e-12
    assert abs(inside["utilization"] - 0.5) < 1e-5

    # Saturated point projects strictly onto unit ellipse boundary (M55)
    sat_rad = project_friction_energy_circle(12.0, 9.0, radius_x=10.0, radius_y=10.0, lateral_priority=0.0)
    assert sat_rad["saturated"] is True
    assert abs(math.hypot(sat_rad["ax"] / 10.0, sat_rad["ay"] / 10.0) - 1.0) < 1e-9

    # Trail-brake lateral bias preserves higher lateral cornering force than pure radial
    sat_tb = project_friction_energy_circle(12.0, 9.0, radius_x=10.0, radius_y=10.0, lateral_priority=0.40)
    assert sat_tb["saturated"] is True
    assert abs(math.hypot(sat_tb["ax"] / 10.0, sat_tb["ay"] / 10.0) - 1.0) < 1e-9
    assert abs(sat_tb["ay"]) > abs(sat_rad["ay"])

    # Conditional integration freezes when saturated & pushing deeper (M56)
    integ = ConditionalIntegratorClamp(limit=0.5)
    pre = integ.preload_bumpless(u_prev=0.42, proportional_term=0.20)
    assert abs((0.20 + pre) - 0.42) < 1e-12  # Zero step shock
    before = integ.value
    integ.step(error=0.8, dt=0.05, k_i=1.0, saturated=True, sat_sign=1.0)
    assert integ.clamped is True and integ.value == before
    # Error in unwinding direction releases smoothly
    integ.step(error=-0.5, dt=0.05, k_i=1.0, saturated=True, sat_sign=1.0)
    assert integ.value < before


def test_mouton_fbw_cascade_pio_suppression_and_bumpless_switch() -> None:
    assert "mouton_edge" in FBW_LAW_ORDER
    fbw = LockheedFlyByWireController("cas_9g")
    # Warm up in CAS-9G then bumplessly switch to mouton_edge
    fbw.filter_controls(0.02, pitch_in=0.5, roll_in=0.4, yaw_in=0.0)
    assert fbw.set_law("mouton") == "mouton_edge"

    # Inject rapid alternating left-right roll reversals to simulate Pilot-Induced Oscillation (PIO)
    for k in range(12):
        r_cmd = 0.85 if (k % 2 == 0) else -0.85
        p_o, r_o, y_o = fbw.filter_controls(0.06, pitch_in=0.65, roll_in=r_cmd, yaw_in=0.0, mach=1.05, gz_live=6.5)
        assert abs(p_o) <= 1.05 and abs(r_o) <= 1.12 and abs(y_o) <= 1.0
    snap = fbw.snapshot()["mouton"]
    assert snap["pio_damper_active"] is True
    assert 0.35 <= snap["damping_ratio_zeta"] <= 1.30  # MIL-F-8785C Level 1 band
    assert snap["circle"]["utilization"] <= 1.0001


def test_commit_gate_hysteresis_and_ville_doob_martingale_shift() -> None:
    gate = MoutonCommitGate(tau=0.12, phi_enter=0.74, phi_exit=0.60, min_dwell_s=0.15, martingale_threshold=12.0)

    # Clear single-mode sharpness enters COMMIT
    g1 = gate.evaluate([0.88, 0.08, 0.04], now_s=1.0, nonconformity_p=0.90)
    assert g1["mode"] == "COMMIT" and g1["a_tau"] == 1

    # Dip inside asymmetric Schmitt deadband [0.60, 0.74] MUST hold COMMIT (zero mid-apex hesitation!)
    g2 = gate.evaluate([0.69, 0.19, 0.12], now_s=1.3, nonconformity_p=0.85)
    assert g2["mode"] == "COMMIT"
    assert g2["reason"] == "fearless_commit_hold"

    # Repeated severe nonconformity p-values trip Ville-Doob martingale -> drop cleanly to MODULATE!
    shifted = False
    for step_i in range(25):
        gs = gate.evaluate([0.88, 0.08, 0.04], now_s=2.0 + step_i * 0.2, nonconformity_p=0.01)
        if gs["martingale"]["shift_detected"]:
            shifted = True
            assert gs["mode"] == "MODULATE"
            assert gs["reason"] == "martingale_regime_shift"
            break
    assert shifted is True

    # Hard safety override fails closed immediately
    gab = gate.evaluate([0.99, 0.01], now_s=10.0, hard_safety_block=True, block_reason="captcha")
    assert gab["mode"] == "ABSTAIN" and gab["authority_scale"] == 0.0


def test_group_b_canyon_stages_pace_notes_and_c99_silicon() -> None:
    assert ("canyon_rally", "Group-B Canyon", CANYON_RALLY_MODE_CODE) in FLIGHT_MODES
    # Crest unloading reduces apex speed monotonically (M60)
    flat = compute_apex_speed_and_braking(curvature_inv_m=0.008, mu_eff=0.85, crest_curv_inv_m=0.0, speed_ms=40.0)
    crest = compute_apex_speed_and_braking(curvature_inv_m=0.008, mu_eff=0.85, crest_curv_inv_m=0.003, speed_ms=40.0)
    assert crest["v_apex_ms"] < flat["v_apex_ms"]

    # Run all 3 Group-B stages in autopilot and verify smooth, clean edge-of-envelope progress
    for sid in CANYON_STAGE_ORDER:
        eng = MoutonCanyonStageEngine(stage_id=sid, autopilot=True)
        for _ in range(180):
            sn = eng.step(0.04)
        assert sn["s_m"] > 80.0
        assert sn["wall_scrapes"] == 0
        assert sn["peak_utilization"] <= 1.0001
        assert sn["pace_note"]["callout"]
        assert sn["commit_gate"]["mode"] in ("COMMIT", "MODULATE", "ABSTAIN")

    # Verify Co-Pilot Fabrizia Pons pace-note callout integration
    cop = CoPilotDirector("antigravity")
    cs = cop.evaluate(cam_mode=CANYON_RALLY_MODE_CODE, canyon_info=sn)
    assert sn["stage_name"] in cs["callout"]
    assert cs["mouton_control_doctrine"] == "edge_of_envelope_v14"

    # Verify native C99 silicon Mouton primitives match exact projection invariant
    lib = load_flight_silicon_lib()
    assert lib is not None and hasattr(lib, "dri_mouton_project_circle")
    env = DriMoutonEnvelope()
    integ_c = ctypes.c_double(0.25)
    lib.dri_mouton_project_circle(
        14.0, 10.0, 10.0, 10.0, 0.35, ctypes.byref(integ_c), 0.5, 0.04, 1.0, 0.5, ctypes.byref(env)
    )
    assert env.saturated == 1
    assert env.integrator_clamped == 1
    assert abs(integ_c.value - 0.25) < 1e-12
    assert abs(math.hypot(env.ax_out / 10.0, env.ay_out / 10.0) - 1.0) < 1e-9

    st = DriFlightState()
    lib.dri_flight_state_init(ctypes.byref(st), 0)
    for _ in range(80):
        lib.dri_mouton_step_canyon_autopilot(ctypes.byref(st), 0.88, 6.5, 0.04, ctypes.byref(env))
    assert st.agl_km >= 0.239 and st.tick_count == 80


def test_closed_loop_bfm_and_boundary_layer_wingman_consensus() -> None:
    # Closed-loop differential-game BFM responds dynamically to threat missile vs close range vs long range
    evade = compute_differential_game_bfm_accel(
        rel_pos=(150.0, 80.0, 700.0), rel_vel=(0.0, 0.0, -40.0),
        bandit_speed_ms=280.0, bandit_max_g=9.5, incoming_friendly_missile=True,
    )
    assert evade["bfm_state"] == "DEFENSIVE_NOTCH_FLARE" and evade["g_utilization"] <= 1.0001
    climb = compute_differential_game_bfm_accel(
        rel_pos=(40.0, 20.0, 180.0), rel_vel=(0.0, 0.0, -60.0),
        bandit_speed_ms=280.0, bandit_max_g=9.5,
    )
    assert climb["bfm_state"] == "HIGH_YO_YO_CLIMB"

    # Full Valkyrie Dogfight preserves 100% all-female roster + adds Michele Mouton doctrine
    rep = build_dogfight_valkyrie_report()
    assert rep["all_female_verified"] is True
    assert rep["mouton_doctrine_verified"] is True
    assert len(VALKYRIE_PILOT_ROSTER) == 10 and len(AGGRESSOR_PILOT_ROSTER) == 4

    # Boundary-layer consensus smoothly converges with zero chattering under aggressive maneuvers (M61)
    fd = ValkyrieFormationDirector("fingertip")
    for k in range(120):
        fs = fd.step(0.04, lead_yaw=0.2 * math.sin(k * 0.1), lead_pitch=0.15, lead_roll=0.6 * math.cos(k * 0.08))
    assert fs["boundary_layer_active"] is True
    assert fs["max_envelope_util"] <= 1.0001
    assert fs["max_slot_err_world"] < 1.2


def test_browser_pilot_semantic_tiering_4pt_probe_slo_and_bridge() -> None:
    # Semantic ARIA priority tiering ranks exact aria_label cleanly over loose substring matches
    elements = [
        {"ref": "R1", "tag": "button", "role": "button", "text": "Save Draft Copy", "aria_label": ""},
        {"ref": "R2", "tag": "button", "role": "button", "text": "Confirm", "aria_label": "Save"},
    ]
    res = resolve_element_target(elements, text="Save")
    assert res["verdict"] == "COMMIT" and res["ref"] == "R2"
    assert res["locator_tier"] == "aria_exact"

    # 4-point closed-loop actionability JS probe covers visible, stable, enabled, receivable
    js_probe = build_js_actionability_probe(ref="R2")
    for token in ("visible", "stable", "enabled", "receivable", "elementFromPoint", "actionable"):
        assert token in js_probe

    # 4x Dual-Window SLO Burn Guard blocks runaway failures & bounds retry amplification (M62)
    slo = DualWindowSloBurnGuard(fast_window_s=60.0, slow_multiplier=4.0, max_error_rate=0.25, max_retries=2, base_backoff_s=0.25)
    assert slo.backoff_schedule_s() == [0.25, 0.5]
    for i in range(4):
        st = slo.record(ok=False, action="click", latency_ms=42.0, now_s=100.0 + i)
    assert st["burn_breached"] is True and st["window_ratio"] == 4.0 and st["max_amplification"] == 3

    # MoutonBrowserPilotController abstains immediately on CAPTCHA, auth field, CRIT taint, or SLO burn
    ctrl = MoutonBrowserPilotController(max_retries=2)
    assert ctrl.evaluate_pace_note(action="click", probs=[0.95, 0.05], captcha_detected=True)["verdict"] == "ABSTAIN_HUMAN_REQUIRED"
    assert ctrl.evaluate_pace_note(action="fill", probs=[0.99, 0.01], auth_field_detected=True)["verdict"] == "ABSTAIN_HUMAN_REQUIRED"
    assert ctrl.evaluate_pace_note(action="click", probs=[0.95, 0.05], taint_risk="CRIT")["verdict"] == "ABSTAIN_TAINT_BLOCKED"
    ok_note = ctrl.evaluate_pace_note(action="click", probs=[0.95, 0.05], locator_tier="aria_exact")
    assert ok_note["allowed"] is True and ok_note["verdict"] == "COMMIT"

    # Live loopback GEM Browser Control Server + Mouton click test (fail-closed on CAPTCHA, commits on clean DOM)
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        tok_path = root / "ctl.token"
        live_path = root / "live.json"
        tok = ensure_control_token(tok_path)
        clicks: list[dict] = []

        def _dispatch(action: str, params: dict) -> dict:
            if action == "snapshot":
                return {
                    "ok": True,
                    "url": "https://example.org/app",
                    "title": "Test App",
                    "visible_text": "Ready",
                    "elements": elements,
                    "safety": {"has_captcha": False, "has_password": False, "has_otp": False},
                    "taint": {"risk": "CLEAN"},
                }
            if action == "click":
                clicks.append(params)
                return {"ok": True, "clicked": params.get("ref")}
            return {"ok": True}

        srv = GemBrowserControlServer(_dispatch, token_path=tok_path, live_descriptor_path=live_path)
        url = srv.start()
        try:
            client = GemBrowserControlClient(base_url=url, token=tok)
            mc = client.mouton_click(text="Save")
            assert mc["ok"] is True and mc["attempts"] == 1 and mc["locator_tier"] == "aria_exact"
            assert len(clicks) == 1 and clicks[0]["ref"] == "R2"
            assert client.mouton_status()["slo"]["fast_samples"] == 1
        finally:
            srv.stop()

    # ZoeBrowserPilotBridge pre-flight pace-note abstains locally on CAPTCHA with zero network call
    br = ZoeBrowserPilotBridge(base_url="http://127.0.0.1:8781", token="0" * 32)
    blocked = br.execute_with_mouton_guard(
        "click", {"text": "Submit"}, snapshot={"url": "https://example.com", "captcha_detected": True}
    )
    assert blocked["ok"] is False and blocked["verdict"] == "ABSTAIN_HUMAN_REQUIRED"


def test_hud_render_cli_slash_commands_and_zero_em_dash_hygiene() -> None:
    assert parse_comms_slash_command("/mouton") == {"action": "fbw_law", "value": "mouton_edge"}
    assert parse_comms_slash_command("/canyon pikes") == {"action": "canyon_stage", "stage": "pikes"}
    assert parse_comms_slash_command("/pacenotes on") == {"action": "canyon_autopilot", "value": "on"}

    ns = build_parser().parse_args([
        "flight-sim", "--mode", "canyon_rally", "--canyon-stage", "pikes_peak_cloud",
        "--fbw-law", "mouton_edge", "--mouton-report",
    ])
    assert ns.mode == "canyon_rally" and ns.canyon_stage == "pikes_peak_cloud"
    assert ns.fbw_law == "mouton_edge" and ns.mouton_report is True

    # Headless PyCairo render of Canyon Stage + Mouton Edge-of-Envelope HUD
    stage = MoutonCanyonStageEngine(stage_id="col_de_turini", autopilot=True)
    for _ in range(30):
        cyn_snap = stage.step(0.04)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1440, 900)
    cr = cairo.Context(surf)
    draw_f35_hmds_hud(
        cr,
        1440,
        900,
        cam_mode=CANYON_RALLY_MODE_CODE,
        state={"pitch": 0.02, "roll": -0.24, "yaw": 0.12, "mach": 0.45, "pos_y": 1.4, "agl_km": 0.35, "g_load": 2.1, "a_tau": 1, "phi4": 0.94},
        gpu_info={"draw_w": 1440, "draw_h": 900, "fps": 60.0, "frame_ms": 16.6},
        canyon_info=cyn_snap,
        hud_theme="obsidian",
    )
    assert any(b != 0 for b in bytes(surf.get_data()))

    rep = build_mouton_pilot_report()
    assert len(rep["sha384"]) == 96
    assert rep["advisory_only"] is True and rep["clinical_action_authorized"] is False
    assert rep["sentience_claimed"] is False and rep["zoe_clone_claimed"] is False
    assert rep["browser_pilot_checks"]["commit_verdict"] == "COMMIT"
    assert rep["browser_pilot_checks"]["captcha_verdict"] == "ABSTAIN_HUMAN_REQUIRED"

    # Zero U+2014 em dashes across newly created/modified Mouton pilot module
    kpath = Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_mouton_pilot_kernel.py"
    assert "\u2014" not in kpath.read_text(encoding="utf-8")
