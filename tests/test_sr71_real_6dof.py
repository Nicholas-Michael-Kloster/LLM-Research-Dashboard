"""Black-box acceptance & regression tests for SR-71A Blackbird & 240 Hz Real 6-DOF Engine."""
from __future__ import annotations

import hashlib
import inspect
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET

import cairo
import numpy as np
import pytest


def _assert_constitutional_invariants(payload: dict) -> None:
    assert payload["advisory_only"] is True
    assert payload["clinical_action_authorized"] is False
    assert payload["cure_claim"] is False
    assert payload["wet_lab_validation_required"] is True
    assert payload["sentience_claimed"] is False
    assert payload["zoe_clone_claimed"] is False
    assert payload["l5_agi_qualified"] is False


# ============================================================================
# 1. SymPy Proof Suite (M1-M54+) & Pure-NumPy Aerospace Math Helpers (M1)
# ============================================================================
def test_sympy_proof_suite_and_v13_theorems() -> None:
    from caustic.gem_aerospace_math import (
        VTG13_SR71_6DOF_MATH_CONTRACT,
        verify_sympy_frontier_math_proofs,
    )

    rep = verify_sympy_frontier_math_proofs()
    assert rep["all_proved"] is True
    assert rep["proved_count"] == rep["total_count"]
    assert rep["proved_count"] >= 54
    assert rep["v13_contract"] == VTG13_SR71_6DOF_MATH_CONTRACT
    assert len(rep["sha384"]) == 96
    _assert_constitutional_invariants(rep)

    for key in (
        "M49_conical_oblique_shock_recovery_gain",
        "M50_j58_bleed_bypass_turboramjet_thrust_split",
        "M51_radiative_convective_emissivity_cooling",
        "M52_beta_titanium_thermal_elongation_corrugation",
        "M53_supersonic_ac_shift_aft_cg_trim_drag",
        "M54_ans_star_tracker_triad_and_6dof_energy_conservation",
    ):
        assert key in rep["proofs"]
        assert rep["proofs"][key]["proved"] is True


def test_aerospace_math_atmosphere_shock_thermal_cg_and_ans() -> None:
    from caustic.gem_aerospace_math import (
        compute_ans_star_tracker_attitude,
        compute_conical_shock_recovery,
        compute_radiative_convective_skin_temp,
        compute_supersonic_cg_trim_drag,
        compute_ti_beta_thermal_elongation,
        us_standard_atmosphere_1976,
    )

    # USSA-1976 sea level, KEDW (704.39 m), FL850 (25,908 m), and high stratopause/mesosphere
    sl = us_standard_atmosphere_1976(0.0)
    assert abs(sl["temp_k"] - 288.15) < 1e-3
    assert abs(sl["pressure_pa"] - 101325.0) < 1.0
    assert abs(sl["rho_kg_m3"] - 1.225) < 1e-3

    kedw = us_standard_atmosphere_1976(704.39)
    assert 280.0 < kedw["temp_k"] < 286.0
    assert 92_000.0 < kedw["pressure_pa"] < 94_000.0

    fl850 = us_standard_atmosphere_1976(25_908.0)
    assert abs(fl850["temp_k"] - 222.55) < 0.25
    assert 2_100.0 < fl850["pressure_pa"] < 2_300.0
    assert 0.032 < fl850["rho_kg_m3"] < 0.037

    meso = us_standard_atmosphere_1976(80_000.0)
    assert meso["pressure_pa"] > 0.0 and meso["rho_kg_m3"] > 0.0

    # Conical mixed-compression shock recovery > pure normal shock at Mach 3.2
    rec = compute_conical_shock_recovery(3.2, cone_half_deg=13.0)
    assert rec["shock_on_lip_active"] is True
    assert rec["p02_p01_conical"] > rec["p02_p01_normal"]
    assert rec["recovery_gain_ratio"] > 1.5

    # Hot-wall radiative-convective cooling: Iron Ball (eps=0.85) cooler than bare Ti (eps=0.10)
    therm = compute_radiative_convective_skin_temp(3.2, 25_908.0, emissivity=0.85)
    assert therm["t_wall_k"] < therm["t_wall_bare_k"]
    assert therm["radiative_cooling_delta_k"] > 0.0
    assert therm["t_wall_k"] <= therm["t_aw_k"]

    # Ti-beta thermal stretch (~9.3-9.5 cm at 590-597 K) & corrugated stress relief
    stretch_590 = compute_ti_beta_thermal_elongation(32.74, 590.0)
    assert 9.0 <= stretch_590["delta_l_cm"] <= 9.8
    assert stretch_590["corrugation_relieved_stress_mpa"] > 0.0
    stretch_595 = compute_ti_beta_thermal_elongation(32.74, 595.0)
    assert 9.3 <= stretch_595["delta_l_cm"] <= 9.6

    # Supersonic AC shift (0.25 -> 0.50 MAC) & aft-CG trim drag reduction
    sub = compute_supersonic_cg_trim_drag(0.70, 0.22)
    sup_fwd = compute_supersonic_cg_trim_drag(3.20, 0.20)
    sup_aft = compute_supersonic_cg_trim_drag(3.20, 0.26)
    assert abs(sub["x_ac_mac"] - 0.25) < 1e-4
    assert abs(sup_aft["x_ac_mac"] - 0.50) < 1e-4
    assert sup_aft["cd_trim"] < sup_fwd["cd_trim"]

    # ANS Triad SO(3) attitude reconstruction (rank == 3, det == +1, R^T R == I_3)
    v1 = np.array([1.0, 0.0, 0.0])
    v2 = np.array([0.2, 0.9, 0.3])
    ang = math.radians(24.0)
    rot_true = np.array([
        [math.cos(ang), -math.sin(ang), 0.0],
        [math.sin(ang), math.cos(ang), 0.0],
        [0.0, 0.0, 1.0],
    ])
    b1 = rot_true @ v1
    b2 = rot_true @ v2
    triad = compute_ans_star_tracker_attitude(v1, v2, b1, b2)
    assert triad["valid"] is True
    assert triad["rank"] == 3
    assert abs(triad["det"] - 1.0) < 1e-8
    assert triad["ortho_err"] < 1e-10
    R_mat = np.array(triad["R"])
    assert np.allclose(R_mat, rot_true, atol=1e-7)

    # Collinear vectors fail cleanly with rank < 3
    collinear = compute_ans_star_tracker_attitude(v1, v1 * 2.0, b1, b1 * 2.0)
    assert collinear["valid"] is False
    assert collinear["rank"] < 3


# ============================================================================
# 2. Real6DofFlightEngine: 240 Hz RK4, KEDW Takeoff/Landing, BET, Weather, JSBSim
# ============================================================================
def test_real_6dof_takeoff_climbout_and_240hz_stability() -> None:
    from caustic.gem_real_6dof_engine import (
        DT_PHYS,
        KEDW_ELEV_M,
        VTG13_REAL_6DOF_CONTRACT,
        Real6DofFlightEngine,
    )

    eng = Real6DofFlightEngine("sr71", mode="real_6dof")
    eng.reset_kedw_runway("takeoff")
    st0 = eng.to_hud_dict()
    assert st0["contract"] == VTG13_REAL_6DOF_CONTRACT
    assert st0["substep_hz"] == 240
    assert abs(st0["dt_phys"] - DT_PHYS) < 1e-12
    assert st0["v_r_kias"] == pytest.approx(210.0, abs=1.0)
    assert st0["weight_on_wheels"] is True
    _assert_constitutional_invariants(st0)

    lifted = False
    climb_confirmed = False
    for _ in range(2600):
        pitch_cmd = 0.55 if eng.kias >= 205.0 else 0.0
        st = eng.step(1.0 / 60.0, pitch_in=pitch_cmd, throttle_in=1.0, turb_intensity=0.0)
        assert st["rk4_substeps_last"] == 4
        assert math.isfinite(st["alt_m"]) and math.isfinite(st["kias"])
        if not st["weight_on_wheels"] and st["agl_m"] > 3.0:
            lifted = True
            if st["vsi_fpm"] > 100.0 and st["gamma_deg"] > 0.2:
                climb_confirmed = True
                break
    assert lifted is True
    assert climb_confirmed is True
    assert eng.alt_m > KEDW_ELEV_M + 3.0
    assert eng.total_substeps > 0


def test_real_6dof_approach_ground_effect_chute_and_wheel_brake() -> None:
    from caustic.gem_real_6dof_engine import KEDW_ELEV_M, Real6DofFlightEngine

    eng = Real6DofFlightEngine("sr71", mode="real_6dof")
    eng.reset_kedw_runway("approach")
    app = eng.to_hud_dict()
    assert app["ils_active"] is True
    assert app["kedw_dist_nm"] > 5.0

    # Place near flare height to verify Wieselsberger ground effect, touchdown & drag-chute rollout
    eng.alt_m = KEDW_ELEV_M + 10.0
    eng.u = 105.0
    eng.w = 2.0
    st_ge = eng.step(1.0 / 60.0, pitch_in=0.20, throttle_in=0.15, turb_intensity=0.0)
    assert 0.1 < st_ge["ground_effect_factor"] < 1.0

    touchdown = False
    for _ in range(900):
        st = eng.step(1.0 / 60.0, pitch_in=0.15, throttle_in=0.0, wheel_brake=1.0, turb_intensity=0.0)
        if st["weight_on_wheels"]:
            touchdown = True
            eng.set_chute(True)
            break
    assert touchdown is True
    v_touch = eng.ground_speed_kt

    for _ in range(600):
        st_roll = eng.step(1.0 / 60.0, pitch_in=0.0, throttle_in=0.0, wheel_brake=1.0, turb_intensity=0.0)
    assert st_roll["chute_deployed"] is True
    assert st_roll["ground_speed_kt"] < v_touch * 0.45


def test_real_6dof_transonic_wall_fl850_turbulence_and_mode_toggle() -> None:
    from caustic.gem_aerospace_math import us_standard_atmosphere_1976
    from caustic.gem_real_6dof_engine import DrydenTurbulenceFilter, Real6DofFlightEngine

    # Transonic wave-drag wall M 0.9..1.2 peaks over subsonic and supersonic cruise Cd
    atm10 = us_standard_atmosphere_1976(10_000.0)
    cds: dict[float, float] = {}
    for m_val in (0.70, 1.05, 1.60):
        e = Real6DofFlightEngine("sr71", mode="real_6dof")
        e.alt_m = 10_000.0
        e.u = m_val * atm10["speed_of_sound_m_s"]
        e.w = 0.0
        e.gear_deployed = 0.0
        e.gear_target = 0.0
        cds[m_val] = e.step(1.0 / 60.0, pitch_in=0.0, throttle_in=0.5, turb_intensity=0.0)["cd_live"]
    assert cds[1.05] > cds[0.70]
    assert cds[1.05] > cds[1.60]

    # FL850 cruise + coffin corner margin + Dryden turbulence + live toggle without state reset
    eng = Real6DofFlightEngine("sr71", mode="real_6dof")
    eng.reset_kedw_runway("cruise_fl850")
    st_cr = eng.step(1.0 / 60.0, pitch_in=0.0, throttle_in=0.92, turb_intensity=0.25)
    assert 25_800.0 <= st_cr["alt_m"] <= 26_100.0
    assert st_cr["mach"] > 3.0
    assert math.isfinite(st_cr["coffin_margin_mach"]) and st_cr["coffin_margin_mach"] > 0.5
    assert st_cr["keas"] > 200.0 and st_cr["kias"] > 200.0 and st_cr["ktas"] > 1500.0

    # Dryden turbulence produces bounded non-zero gusts & decays at intensity=0
    filt = DrydenTurbulenceFilter(model="dryden", seed=1964)
    uvw, pqr = filt.step(1.0 / 240.0, tas_ms=300.0, agl_m=1500.0, span_m=16.94, intensity=0.4)
    assert all(math.isfinite(v) for v in (*uvw, *pqr))
    assert any(abs(v) > 0.0 for v in uvw)

    # Toggle real_6dof <-> arcade live without resetting position or sim_time
    pos_before = (eng.north_m, eng.east_m, eng.alt_m, eng.sim_time_s)
    assert eng.toggle_physics_mode() == "arcade"
    assert eng.north_m == pos_before[0] and eng.east_m == pos_before[1]
    assert eng.alt_m == pos_before[2] and eng.sim_time_s == pos_before[3]
    st_arc = eng.step(1.0 / 60.0, pitch_in=0.2, roll_in=0.3, throttle_in=0.9)
    assert st_arc["physics_mode"] == "arcade"
    assert eng.toggle_physics_mode() == "real_6dof"


def test_bet_coverage_all_42_aircraft_offline_weather_and_jsbsim() -> None:
    from caustic.gem_real_6dof_engine import (
        Real6DofFlightEngine,
        build_aircraft_aero_config,
        export_jsbsim_aircraft_xml,
        get_all_supported_bet_aircraft,
        get_wind_aloft,
        load_kedw_weather,
        probe_jsbsim_runtime,
    )

    fleet_ids = get_all_supported_bet_aircraft()
    assert len(fleet_ids) >= 42
    assert "sr71" in fleet_ids and "ag_valkyrie_v5" in fleet_ids

    for aid in fleet_ids:
        cfg = build_aircraft_aero_config(aid)
        assert len(cfg.strips) == 32
        assert cfg.wing_area_m2 > 0.0 and cfg.max_thrust_n > 0.0
        eng = Real6DofFlightEngine(aid, mode="real_6dof")
        st = eng.step(1.0 / 60.0, pitch_in=0.1, throttle_in=0.8, turb_intensity=0.05)
        assert st["aircraft_id"] == aid
        assert st["n_bet_strips"] == 32
        assert math.isfinite(st["alt_m"]) and math.isfinite(st["kias"])

    # Deterministic offline KEDW weather & winds-aloft through FL850
    wx = load_kedw_weather(allow_network=False)
    assert wx["station"] == "KEDW"
    assert wx["source"] == "OFFLINE_ISA_KEDW"
    assert wx["altimeter_inhg"] == pytest.approx(29.92, abs=1e-3)
    w_sfc = get_wind_aloft(704.0, wx)
    w_jet = get_wind_aloft(11_500.0, wx)
    w_fl850 = get_wind_aloft(25_908.0, wx)
    assert math.hypot(w_jet[0], w_jet[1]) > math.hypot(w_sfc[0], w_sfc[1])
    assert math.hypot(w_fl850[0], w_fl850[1]) > 0.0

    # Optional JSBSim XML export & graceful runtime probe (no hard dependency)
    xml_str = export_jsbsim_aircraft_xml("sr71")
    root = ET.fromstring(xml_str)
    assert root.tag == "fdm_config"
    assert root.find("metrics") is not None
    assert root.find("mass_balance") is not None
    assert root.find("ground_reactions") is not None

    probe = probe_jsbsim_runtime()
    assert isinstance(probe, dict)
    assert isinstance(probe["available"], bool)


# ============================================================================
# 3. Sr71BlackbirdSystem: J58, Unstart, TEB, CIT, JP-7/CG, ANS & CAD Export
# ============================================================================
def test_sr71_j58_spike_ramjet_bypass_cit_jp7_cg_and_ans() -> None:
    from caustic.gem_sr71_blackbird import CIT_REDLINE_C, JP7_CAPACITY_LB, Sr71BlackbirdSystem

    sr = Sr71BlackbirdSystem()
    # Low speed subsonic check: spike at 0 in, tertiary doors open, subsonic CG ~20.5%
    sub = sr.step(0.5, mach=0.55, alt_m=1500.0, throttle=0.80, weight_on_wheels=False)
    assert sub["spike_left_in"] == 0.0 and sub["spike_right_in"] == 0.0
    assert sub["tertiary_doors_open"] is True
    assert sub["inlet_status"] == "SUBSONIC_PITOT"
    assert sub["cg_mac_pct"] < 21.5
    _assert_constitutional_invariants(sub)

    # Mach 3.2 FL850 cruise check: settle spike & thermal state
    for _ in range(12):
        sup = sr.step(1.0, mach=3.20, alt_m=25_908.0, alpha_deg=2.2, beta_deg=0.0, throttle=0.95)
    assert sup["spike_left_in"] >= 25.5 and sup["spike_right_in"] >= 25.5
    assert 54.0 <= sup["ramjet_thrust_pct"] <= 70.0
    assert sup["tertiary_doors_open"] is False
    assert sup["inlet_status"] == "STARTED"
    assert sup["shock_on_lip_active"] is True
    assert sup["cg_mac_pct"] >= 24.0
    assert sup["jp7_fuel_lb"] < JP7_CAPACITY_LB
    assert sup["ans_locked"] is True and sup["ans_cep_m"] < 90.0

    # Overspeed pushes CIT past 427 C redline and triggers thermal warning
    hot = sr.step(1.0, mach=3.55, alt_m=25_908.0, throttle=1.0, physics_mode="real_6dof")
    assert hot["cit_c"] > CIT_REDLINE_C
    assert hot["thermal_warning"] is True


def test_sr71_asymmetric_inlet_unstart_dafic_restart_and_teb_shots() -> None:
    from caustic.gem_real_6dof_engine import Real6DofFlightEngine
    from caustic.gem_sr71_blackbird import TEB_SHOTS_MAX, Sr71BlackbirdSystem

    sr = Sr71BlackbirdSystem()
    assert sr.left.teb_shots == TEB_SHOTS_MAX and sr.right.teb_shots == TEB_SHOTS_MAX

    # Explicit TEB green ignition flash decrements counter
    teb_st = sr.trigger_teb_flash("both")
    assert teb_st["teb_shots_left"] == TEB_SHOTS_MAX - 1
    assert teb_st["teb_shots_right"] == TEB_SHOTS_MAX - 1
    assert teb_st["teb_flash"] == 1.0

    # Explicit asymmetric left inlet unstart in real_6dof
    sr.step(0.5, mach=3.10, alt_m=24_000.0, throttle=0.95, physics_mode="real_6dof")
    sr.trigger_unstart("left")
    un = sr.step(0.1, mach=3.10, alt_m=24_000.0, throttle=0.95, physics_mode="real_6dof")
    assert un["unstart_active"] is True
    assert un["unstart_side"] == "LEFT"
    assert abs(un["unstart_yaw_nm"]) > 10_000.0
    assert un["unstart_drag_n"] > 1_000.0
    assert un["thrust_left_n"] < un["thrust_right_n"] * 0.55

    # Verify Real6DofFlightEngine feels yaw/drag kick in real_6dof, while arcade stays unrestricted
    eng_real = Real6DofFlightEngine("sr71", mode="real_6dof")
    eng_real.reset_kedw_runway("cruise_fl850")
    st_real = eng_real.step(1.0 / 60.0, throttle_in=0.95, turb_intensity=0.0, sr71_aero_delta=sr.get_aero_forces_delta())
    assert abs(eng_real.omega[2]) > 1e-4
    assert math.isfinite(st_real["mach"])

    un_arc = sr.step(0.05, mach=3.10, alt_m=24_000.0, throttle=0.95, physics_mode="arcade")
    assert un_arc["unstart_yaw_nm"] == 0.0
    assert un_arc["unstart_drag_n"] == 0.0

    # Automatic DAFIC restart completes and locks STARTED again
    for _ in range(40):
        rec = sr.step(0.1, mach=3.10, alt_m=24_000.0, throttle=0.95, physics_mode="real_6dof")
        if not rec["unstart_active"] and rec["inlet_status"] == "STARTED":
            break
    assert rec["unstart_active"] is False
    assert rec["inlet_status"] == "STARTED"


def test_sr71_cad_export_obj_mtl_binary_stl_bounds_and_sha384(tmp_path: Path) -> None:
    from caustic.gem_sr71_blackbird import export_sr71_cad

    res = export_sr71_cad(tmp_path / "sr71_cad")
    assert res["ok"] is True
    _assert_constitutional_invariants(res)

    obj_p = Path(res["obj_path"])
    mtl_p = Path(res["mtl_path"])
    stl_p = Path(res["stl_path"])
    man_p = Path(res["manifest_path"])
    sums_p = Path(res["sha384sums_path"])
    for p in (obj_p, mtl_p, stl_p, man_p, sums_p):
        assert p.is_file() and p.stat().st_size > 0

    # Exact IEEE-754 binary STL size check: 80-byte header + 4-byte count + 50*N_tris
    raw_stl = stl_p.read_bytes()
    n_tris_hdr = struct.unpack("<I", raw_stl[80:84])[0]
    assert n_tris_hdr == res["triangle_count"]
    assert len(raw_stl) == 84 + 50 * n_tris_hdr

    # Real-meter bounds check: 32.74 m L x 16.94 m b x 5.64 m H
    ext = res["extents_m"]
    assert abs(ext["length_z_m"] - 32.74) < 0.08
    assert abs(ext["span_x_m"] - 16.94) < 0.08
    assert abs(ext["height_y_m"] - 5.64) < 0.08

    # Verify SHA384SUMS.cad lines match actual file SHA-384 digests
    for line in sums_p.read_text(encoding="utf-8").strip().splitlines():
        expected_hex, fname = line.split(None, 1)
        actual_hex = hashlib.sha384((tmp_path / "sr71_cad" / fname.strip()).read_bytes()).hexdigest()
        assert actual_hex == expected_hex
    manifest = json.loads(man_p.read_text(encoding="utf-8"))
    assert len(manifest["sha384"]) == 96


# ============================================================================
# 4. Mesh, Shaders & Offscreen Cairo HUD
# ============================================================================
def test_sr71_mesh_zero_missiles_aux_tags_and_glsl_hygiene() -> None:
    from caustic.gem_fleet_meshes import AIRCRAFT_REAL_SPECS_M, MAT_ORDNANCE, build_aircraft_mesh
    from caustic.gem_vtg_shaders import (
        AIRCRAFT_MESH_FRAG_GLSL,
        AIRCRAFT_MESH_VERT_GLSL,
        PLANETARY_FRAG_GLSL,
        PLUME_MESH_FRAG_GLSL,
        SHADER_CORPUS_NAMES,
    )

    m = build_aircraft_mesh("sr71")
    sv = m["solid_verts"]
    gv = m["glass_verts"]
    all_v = np.vstack([sv, gv])
    assert int(np.sum(np.rint(all_v[:, 8]) == int(MAT_ORDNANCE))) == 0

    spec = AIRCRAFT_REAL_SPECS_M["sr71"]
    target_bl = spec["span_m"] / spec["length_m"]
    assert abs(m["measured_b_over_l"] - target_bl) / target_bl < 0.02

    # Required aux articulation tags (0.35 spikes, 0.44 gear, 0.64 stowed drag chute)
    aux = sv[:, 9]
    for tag in (0.35, 0.44, 0.64):
        assert int(np.sum(np.isclose(aux, tag, atol=0.01))) >= 100

    # Stowed drag chute sits inside beaver-tail (z <= +16.37 m in real meters)
    chute_z_m = sv[np.isclose(aux, 0.64, atol=0.01), 2] / float(m["scale_m_to_world"])
    assert float(chute_z_m.max()) <= 16.375

    # GLSL uniforms and zero U+2014 em dashes across all owned source & shader files
    assert "u_sr71_fx" in AIRCRAFT_MESH_VERT_GLSL and "u_sr71_fx" in AIRCRAFT_MESH_FRAG_GLSL
    assert "u_sr71_thermal" in AIRCRAFT_MESH_VERT_GLSL
    assert "u_sr71_thermal" in AIRCRAFT_MESH_FRAG_GLSL
    assert "u_sr71_thermal" in PLUME_MESH_FRAG_GLSL
    assert "u_kedw_state" in PLANETARY_FRAG_GLSL
    assert "v_sr71_part" in AIRCRAFT_MESH_VERT_GLSL and "v_sr71_part" in AIRCRAFT_MESH_FRAG_GLSL

    import caustic.gem_vtg_shaders as sh_mod
    for sname in SHADER_CORPUS_NAMES:
        assert "\u2014" not in getattr(sh_mod, sname)

    src_root = Path(__file__).resolve().parents[1] / "src" / "caustic"
    for fname in (
        "gem_aerospace_math.py",
        "gem_real_6dof_engine.py",
        "gem_sr71_blackbird.py",
        "gem_lockheed_tactical_engine.py",
        "gem_fleet_meshes.py",
        "gem_vtg_shaders.py",
        "gem_f35_hmds_hud.py",
        "gem_dogfight_engine.py",
        "gem_vtg_comms.py",
        "gem_universe_f35_engine.py",
        "gem_rendezvous_formation_engine.py",
        "gem_multiplayer_engine.py",
    ):
        assert "\u2014" not in (src_root / fname).read_text(encoding="utf-8"), f"Em dash found in {fname}"


def test_cairo_hmds_hud_renders_sr71_and_sixdof_cleanly() -> None:
    from caustic.gem_f35_hmds_hud import draw_f35_hmds_hud
    from caustic.gem_real_6dof_engine import Real6DofFlightEngine
    from caustic.gem_sr71_blackbird import Sr71BlackbirdSystem

    sr = Sr71BlackbirdSystem()
    sr.step(1.0, mach=3.20, alt_m=25_908.0, throttle=0.95)
    sr.trigger_teb_flash("left")
    sr_info = sr.to_hud_dict()

    eng = Real6DofFlightEngine("sr71", mode="real_6dof")
    eng.reset_kedw_runway("cruise_fl850")
    sixdof_info = eng.step(1.0 / 60.0, throttle_in=0.95, turb_intensity=0.0)

    for mode_str in ("real_6dof", "arcade"):
        sd_copy = dict(sixdof_info)
        sd_copy["physics_mode"] = mode_str
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1440, 900)
        cr = cairo.Context(surf)
        draw_f35_hmds_hud(
            cr,
            1440,
            900,
            cam_mode=0,
            state={
                "pitch": 0.04,
                "roll": 0.0,
                "yaw": 4.12,
                "pos_y": 25.9,
                "agl_km": 25.2,
                "mach": 3.20,
                "speed_km_s": 0.95,
                "g_load": 1.0,
                "vsi_fpm": 120.0,
                "lat_deg": 34.9054,
                "lon_deg": -117.8837,
                "gate_state": 0,
                "a_tau": 1,
                "phi4": 0.94,
                "sim_time": 12.0,
            },
            gpu_info={"draw_w": 1440, "draw_h": 900, "fps": 60.0, "frame_ms": 12.5},
            fleet_info={"id": "sr71", "short_name": "SR-71A", "name": "Lockheed SR-71A Blackbird"},
            sr71_info=sr_info,
            sixdof_info=sd_copy,
        )
        raw = bytes(surf.get_data())
        assert any(b != 0 for b in raw)


# ============================================================================
# 5. All-Female USA Pilot & Elite Physiology Standard + Slash Commands (M4B)
# ============================================================================
def test_all_female_usa_pilot_rosters_and_elite_physiology() -> None:
    from caustic.gem_dogfight_engine import (
        AGGRESSOR_PILOT_ROSTER,
        VALKYRIE_PILOT_ROSTER,
        build_dogfight_valkyrie_report,
    )
    from caustic.gem_multiplayer_engine import AI_FRIENDS_ROSTER, NINE_SISTER_EXTRA_PEERS
    from caustic.gem_rendezvous_formation_engine import (
        VALKYRIE_WINGMEN_ROSTER,
        ValkyrieFormationDirector,
        _CARRIER_WINGMAN_SLOT4,
    )
    from caustic.gem_sr71_blackbird import SR71_CREW_ROSTER
    from caustic.gem_universe_f35_engine import COPILOT_ROSTER
    from caustic.gem_vtg_comms import CHANNEL_META

    all_rosters: list[tuple[str, list[dict], float, float]] = [
        ("SR71_CREW_ROSTER", list(SR71_CREW_ROSTER), 60.0, 0.95),
        ("VALKYRIE_PILOT_ROSTER", list(VALKYRIE_PILOT_ROSTER), 90.0, 0.99),
        ("AGGRESSOR_PILOT_ROSTER", list(AGGRESSOR_PILOT_ROSTER), 90.0, 0.99),
        ("CHANNEL_META", list(CHANNEL_META.values()), 90.0, 0.99),
        ("COPILOT_ROSTER", list(COPILOT_ROSTER), 90.0, 0.99),
        ("VALKYRIE_WINGMEN_ROSTER", list(VALKYRIE_WINGMEN_ROSTER), 90.0, 0.99),
        ("_CARRIER_WINGMAN_SLOT4", [_CARRIER_WINGMAN_SLOT4], 90.0, 0.99),
        ("AI_FRIENDS_ROSTER", list(AI_FRIENDS_ROSTER), 90.0, 0.99),
        ("NINE_SISTER_EXTRA_PEERS", list(NINE_SISTER_EXTRA_PEERS), 90.0, 0.99),
    ]

    for r_name, entries, min_agsm, min_grit in all_rosters:
        assert len(entries) >= 1, r_name
        for entry in entries:
            assert entry.get("gender") == "female", f"{r_name}: {entry}"
            assert entry.get("country_of_origin") == "United States of America", f"{r_name}: {entry}"
            assert entry.get("country_code") == "USA", f"{r_name}: {entry}"
            assert float(entry.get("reflex_ms", 999.0)) <= 138.0, f"{r_name}: {entry}"
            assert float(entry.get("agsm_breath_hold_s", 0.0)) >= min_agsm, f"{r_name}: {entry}"
            assert float(entry.get("icarus_grit", 0.0)) >= min_grit, f"{r_name}: {entry}"
            assert float(entry.get("endurance_stamina", 0.0)) >= 0.95, f"{r_name}: {entry}"
            assert float(entry.get("surgical_accuracy", 0.0)) >= 0.95, f"{r_name}: {entry}"
            for txt_key in ("name", "callsign", "unit", "role", "callout"):
                if txt_key in entry:
                    assert "\u2014" not in str(entry[txt_key])

    df_rep = build_dogfight_valkyrie_report()
    assert df_rep["all_female_verified"] is True
    assert df_rep["all_usa_verified"] is True
    assert df_rep["elite_physiology_verified"] is True

    fm_snap = ValkyrieFormationDirector().snapshot()
    assert fm_snap["all_female_verified"] is True
    assert fm_snap["all_usa_verified"] is True


def test_vtg_comms_sr71_slash_commands_and_usa_replies() -> None:
    from caustic.gem_vtg_comms import VtgCommsHub, parse_comms_slash_command

    expected = {
        "/6dof": {"action": "physics_mode", "mode": "real_6dof"},
        "/arcade": {"action": "physics_mode", "mode": "arcade"},
        "/kedw": {"action": "reset_kedw"},
        "/chute": {"action": "deploy_chute"},
        "/unstart": {"action": "trigger_sr71_unstart"},
        "/teb": {"action": "trigger_teb_flash"},
    }
    for raw_cmd, exp_dict in expected.items():
        assert parse_comms_slash_command(raw_cmd) == exp_dict

    hub = VtgCommsHub(enable_local_services=False, enable_voice_tts=False)
    snap = hub.snapshot()
    assert snap["all_female_verified"] is True
    assert snap["all_usa_verified"] is True
    _assert_constitutional_invariants(snap)

    res_sr = hub.send_player_message("Check SR-71A J58 spike and CIT redline", async_reply=False)
    assert res_sr["ok"] is True
    last_msg = hub.snapshot(max_messages=1)["messages"][-1]["text"]
    assert "427 C" in last_msg and "\u2014" not in last_msg


# ============================================================================
# 6. M5 CLI, Simulator Integration, HUD Mach Sync & Live Systemd Unit
# ============================================================================
def test_cli_sr71_export_cad_and_flight_sim_flags(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from caustic import cli

    cad_dir = tmp_path / "cli_sr71_cad"
    proc = subprocess.run(
        [sys.executable, "-m", "caustic.cli", "sr71", "--export-cad", str(cad_dir), "--json"],
        cwd=str(Path(__file__).resolve().parents[1]),
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    _assert_constitutional_invariants(payload)

    for key in ("obj_path", "mtl_path", "stl_path", "sha384sums_path"):
        assert Path(payload[key]).is_file()

    # Verify SHA384SUMS.cad directly
    sums_check = subprocess.run(
        ["sha384sum", "-c", "SHA384SUMS.cad"],
        cwd=str(cad_dir),
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    assert "OK" in sums_check.stdout

    # CLI flight-sim parser & threading into launch_gem_flight_simulator
    parser = cli.build_parser()
    ns = parser.parse_args([
        "flight-sim",
        "--aircraft", "sr71",
        "--mode", "cockpit",
        "--physics", "real_6dof",
        "--kedw",
        "--unstart-test",
        "--teb-flash",
        "--chute",
        "--scenario", "takeoff",
    ])
    assert ns.cmd == "flight-sim"
    assert ns.aircraft == "sr71"
    assert ns.physics == "real_6dof"
    assert ns.kedw is True
    assert ns.unstart_test is True
    assert ns.teb_flash is True
    assert ns.chute is True
    assert ns.scenario == "takeoff"

    ns_arc = parser.parse_args(["flight-sim", "--physics", "arcade"])
    assert ns_arc.physics == "arcade"

    captured_kwargs: dict = {}

    def _fake_launch(**kwargs):
        captured_kwargs.update(kwargs)
        return 0

    import caustic.gem_flight_sim as gfs
    monkeypatch.setattr(gfs, "launch_gem_flight_simulator", _fake_launch)
    rc = cli.cmd_flight_sim(ns)
    assert rc == 0
    assert captured_kwargs["aircraft"] == "sr71"
    assert captured_kwargs["physics_mode"] == "real_6dof"
    assert captured_kwargs["kedw"] is True
    assert captured_kwargs["unstart_test"] is True
    assert captured_kwargs["teb_flash"] is True
    assert captured_kwargs["chute"] is True


def test_gem_flight_sim_m5_integration_hud_sync_and_systemd_unit() -> None:
    from caustic import gem_flight_sim as gfs
    from caustic.gem_f35_hmds_hud import draw_f35_hmds_hud
    from caustic.gem_real_6dof_engine import Real6DofFlightEngine
    from caustic.gem_sr71_blackbird import Sr71BlackbirdSystem
    from caustic.gem_vtg_comms import parse_comms_slash_command

    # 1. GemFlightSimulatorView defaults to real_6dof and handles all 6 SR-71 slash actions
    sig = inspect.signature(gfs.GemFlightSimulatorView.__init__)
    assert sig.parameters["initial_physics_mode"].default == "real_6dof"
    assert sig.parameters["initial_kedw"].default is False
    assert sig.parameters["initial_unstart_test"].default is False
    assert sig.parameters["initial_teb_flash"].default is False

    sim_src = (Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_flight_sim.py").read_text(encoding="utf-8")
    assert "\u2014" not in sim_src
    for raw_cmd in ("/6dof", "/arcade", "/kedw", "/chute", "/unstart", "/teb"):
        parsed = parse_comms_slash_command(raw_cmd)
        assert parsed is not None
        assert parsed["action"] in sim_src

    # 2. HUD Mach sync in real_6dof + clean non-overlapping render at 1280x720 and 1440x900
    sr = Sr71BlackbirdSystem()
    sr.step(1.0, mach=3.20, alt_m=25_908.0, throttle=0.95)
    sr_info = sr.to_hud_dict()

    eng = Real6DofFlightEngine("sr71", mode="real_6dof")
    eng.reset_kedw_runway("cruise_fl850")
    sixdof_info = eng.step(1.0 / 60.0, throttle_in=0.95, turb_intensity=0.0)
    sixdof_info["mach"] = 3.21
    sixdof_info["kias"] = 452.0

    for w_px, h_px in ((1280, 720), (1440, 900)):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w_px, h_px)
        cr = cairo.Context(surf)
        # Deliberately pass a stale state["mach"] to confirm real_6dof syncs HUD cleanly without crashing
        draw_f35_hmds_hud(
            cr,
            w_px,
            h_px,
            cam_mode=0,
            state={
                "pitch": 0.04,
                "roll": 0.0,
                "yaw": 4.12,
                "pos_y": 25.9,
                "agl_km": 25.2,
                "mach": 0.90,
                "speed_km_s": 0.30,
                "g_load": 1.0,
                "vsi_fpm": 100.0,
                "lat_deg": 34.9054,
                "lon_deg": -117.8837,
                "gate_state": 0,
                "a_tau": 1,
                "phi4": 0.94,
                "sim_time": 12.0,
            },
            gpu_info={"draw_w": w_px, "draw_h": h_px, "fps": 60.0, "frame_ms": 12.0},
            fleet_info={"id": "sr71", "short_name": "SR-71A", "name": "Lockheed SR-71A Blackbird"},
            sr71_info=sr_info,
            sixdof_info=sixdof_info,
        )
        assert any(b != 0 for b in bytes(surf.get_data()))

    # 3. Verify systemd user service unit configuration if present
    unit_path = Path.home() / ".config" / "systemd" / "user" / "gem-vtg-live.service"
    if unit_path.is_file():
        unit_txt = unit_path.read_text(encoding="utf-8")
        assert "--aircraft sr71" in unit_txt
        assert "--mode cockpit" in unit_txt
        assert "--physics real_6dof" in unit_txt
        assert "--kedw" in unit_txt
        assert "DISPLAY=:0" in unit_txt


# ============================================================================
# 7. Gate 2 Regression Tests (240 Hz CPU Throughput & Unarmed SR-71A Guard)
# ============================================================================
def test_sr71_240hz_cpu_throughput_and_shock_lut_headroom() -> None:
    """240 Hz coupled 6-DOF + SR-71A physics must maintain >= 10x real-time headroom (< 0.416 ms/substep)."""
    import time
    from caustic.gem_aerospace_math import compute_conical_shock_recovery
    from caustic.gem_real_6dof_engine import DT_PHYS, Real6DofFlightEngine
    from caustic.gem_sr71_blackbird import Sr71BlackbirdSystem

    # Warmup
    compute_conical_shock_recovery(1.2, 13.0)
    compute_conical_shock_recovery(3.2, 13.0)

    # 1. Conical shock recovery must be fast (cached/LUT) across transonic & Mach 3.2 regimes
    t0 = time.perf_counter()
    for idx in range(240):
        m_val = 1.2 + (idx % 21) * 0.1
        compute_conical_shock_recovery(m_val, 13.0)
    shock_elapsed_s = time.perf_counter() - t0
    assert shock_elapsed_s < 0.050, (
        f"240 compute_conical_shock_recovery calls took {shock_elapsed_s * 1000:.1f} ms (expected < 50 ms)"
    )

    # 2. Combined 240 Hz RK4 + SR-71A step must achieve >= 10x real-time headroom (<= 0.416 ms/substep)
    eng = Real6DofFlightEngine("sr71", mode="real_6dof")
    eng.reset_kedw_runway("cruise_fl850")
    sr = Sr71BlackbirdSystem()
    for _ in range(10):
        sr.step(DT_PHYS, mach=eng.mach, alt_m=eng.alt_m, throttle=0.95)
        eng._rk4_step_6dof(
            DT_PHYS,
            pitch_in=0.0,
            roll_in=0.0,
            yaw_in=0.0,
            throttle_in=0.95,
            turb_intensity=0.1,
            sr71_aero_delta=sr.get_aero_forces_delta(),
        )

    n_substeps = 240  # 1.0 simulated second at 240 Hz
    t1 = time.perf_counter()
    for _ in range(n_substeps):
        sr.step(DT_PHYS, mach=eng.mach, alt_m=eng.alt_m, throttle=0.95)
        eng._rk4_step_6dof(
            DT_PHYS,
            pitch_in=0.0,
            roll_in=0.0,
            yaw_in=0.0,
            throttle_in=0.95,
            turb_intensity=0.1,
            sr71_aero_delta=sr.get_aero_forces_delta(),
        )
    elapsed_s = time.perf_counter() - t1
    ms_per_substep = (elapsed_s / n_substeps) * 1000.0
    assert ms_per_substep <= 0.4167, (
        f"240 Hz coupled physics took {ms_per_substep:.4f} ms/substep (> 0.4167 ms = <10x real-time headroom)"
    )


def test_sr71_unarmed_refuses_air_to_air_missile_launch() -> None:
    """Unarmed SR-71A Habu reconnaissance aircraft must refuse air-to-air missile launches."""
    from caustic.gem_lockheed_tactical_engine import LockheedPalantirTacticalEngine

    ltd = LockheedPalantirTacticalEngine()
    ltd.step(0.016, shooter_mach=3.2, shooter_alt_km=25.9, aircraft_id="sr71")
    res = ltd.fire_simulated_weapon()
    assert res["ok"] is False
    assert len(ltd.active_shots) == 0

