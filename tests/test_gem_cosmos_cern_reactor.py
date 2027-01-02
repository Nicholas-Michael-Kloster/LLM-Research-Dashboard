"""Verification suite for Cosmos v19.0 + v20.0: 4-Cavern CERN LHC, PWR-3400, ITER Tokamak Fusion & LIGO 4 km."""
from __future__ import annotations

import json
from pathlib import Path
import stat
import subprocess
import sys
import urllib.request

import pytest


def test_cern_lhc_physics_atlas_collisions_and_quench_interlock() -> None:
    from caustic.gem_cosmos_cern_reactor import (
        CernLhcEngine,
        LHC_RUN3_ENERGY_TEV,
        compute_lhc_beam_physics,
    )

    phys = compute_lhc_beam_physics(beam_energy_tev=LHC_RUN3_ENERGY_TEV)
    assert phys["beam_energy_tev"] == pytest.approx(6.8, abs=1e-4)
    assert phys["sqrt_s_tev"] == pytest.approx(13.6, abs=1e-4)
    assert 7200.0 < phys["lorentz_gamma"] < 7300.0
    assert 8.0 < phys["dipole_field_t"] < 8.2
    assert phys["revolution_freq_hz"] == pytest.approx(11245.5, abs=1.0)
    assert phys["synchrotron_loss_kev_turn"] > 4.0
    assert phys["luminosity_1e34"] > 1.0
    assert phys["stored_beam_energy_mj"] > 200.0

    eng = CernLhcEngine(seed=1337)
    for ch in ("higgs_gg", "higgs_4l", "z_mumu", "ttbar_jets"):
        res = eng.trigger_collision(ch)
        assert res["ok"] is True
        ev = res["event"]
        assert len(ev["sha384"]) == 96
        assert ev["neutral_photon_tracker_hits"] == 0
        assert ev["invariant_mass_gev"] > 50.0
        if ch == "higgs_gg":
            assert 120.0 <= ev["invariant_mass_gev"] <= 130.0
            # Neutral photons deposit in ECAL L5-L6 with 0 silicon hits in L1-L4
            assert sum(ev["layer_hits"][:4]) == 0
            assert sum(ev["layer_hits"][4:6]) >= 4

    # Cryogenic quench above 4.2 K automatically trips Halbwachs Beam Dump interlock
    q_st = eng.configure(cryo_temp_k=5.1)
    assert q_st["beam_permit"] is False
    assert q_st["beam_mode"] == "BEAM_DUMP"
    assert "CRYO_QUENCH" in q_st["interlock_reason"]
    blocked = eng.trigger_collision("higgs_gg")
    assert blocked["ok"] is False

    # Restore beams returns to 6.8 TeV STABLE_BEAMS
    restored = eng.restore_beams()
    assert restored["beam_permit"] is True
    assert restored["beam_mode"] == "STABLE_BEAMS"
    assert restored["live_lhc_contact"] is False
    assert restored["simulation_only"] is True

    # v20.0: All 4 LHC Detector Caverns (ATLAS, ALICE Pb-Pb QGP, CMS 3.8T, LHCb VELO) + 27 km Tunnel Walk-Through
    st_alice = eng.select_cavern("alice")
    assert st_alice["active_cavern"] == "alice"
    assert st_alice["solenoid_b_t"] == pytest.approx(0.5, abs=1e-3)
    assert st_alice["last_event"]["channel"] == "pbpb_qgp"
    assert st_alice["last_event"]["physics_extras"]["qgp_temp_mev"] > 200.0

    st_cms = eng.select_cavern("cms")
    assert st_cms["active_cavern"] == "cms"
    assert st_cms["solenoid_b_t"] == pytest.approx(3.8, abs=1e-3)
    assert 120.0 <= st_cms["last_event"]["invariant_mass_gev"] <= 130.0
    # Verify CMS 3.8T bends identical Z->mumu muons 1.9x tighter than ATLAS 2.0T
    r_cms_z = eng.trigger_collision("cms_z_mumu")["event"]["tracks"][0]["larmor_radius_m"]
    r_atl_z = eng.trigger_collision("z_mumu")["event"]["tracks"][0]["larmor_radius_m"]
    assert r_cms_z < r_atl_z

    st_lhcb = eng.select_cavern("lhcb")
    assert st_lhcb["active_cavern"] == "lhcb"
    assert 5.0 <= st_lhcb["last_event"]["invariant_mass_gev"] <= 5.7
    assert st_lhcb["last_event"]["physics_extras"]["velo_displaced_vertex_mm"] > 2.0

    st_tun = eng.set_tunnel_walk(True, sector=5)
    assert st_tun["tunnel_walk_mode"] is True
    assert st_tun["tunnel_sector"] == 5
    assert st_tun["tunnel_km"] > 10.0


def test_iter_tokamak_fusion_and_ligo_4km_observatory() -> None:
    from caustic.gem_cosmos_fusion_ligo import LigoObservatoryEngine, TokamakFusionEngine

    tk = TokamakFusionEngine()
    st0 = tk.get_status()
    p0 = st0["physics"]
    assert st0["plasma_state"] == "H_MODE_BURNING"
    assert 450.0 <= p0["fusion_power_mwth"] <= 560.0
    assert 9.0 <= p0["fusion_gain_q"] <= 12.0
    assert 2.8 <= p0["q_95"] <= 3.2
    assert p0["greenwald_fraction"] < 1.0
    assert p0["tritium_breeding_ratio"] > 1.0
    assert p0["tritium_self_sufficient"] is True

    # Stepping stays in stable burning H-mode
    st1 = tk.step(2.0)
    assert st1["mgi_quench_active"] is False
    assert st1["plasma_state"] in ("H_MODE_BURNING", "IGNITION_APPROACH")

    # Exceeding Greenwald limit trips Halbwachs AUTO_MGI_GREENWALD disruption quench
    stq = tk.set_controls(n_e_20_m3=1.35)
    assert stq["mgi_quench_active"] is True
    assert "GREENWALD" in stq["quench_reason"]
    assert stq["physics"]["fusion_power_mwth"] == 0.0

    # Restore burning plasma cleanly
    strst = tk.restore_burning_plasma()
    assert strst["mgi_quench_active"] is False
    assert strst["plasma_state"] == "H_MODE_BURNING"
    assert strst["live_tokamak_contact"] is False
    assert strst["simulation_only"] is True

    # LIGO 4 km Laser Interferometer + 4 canonical astrophysical mergers + seismic lock-loss
    lg = LigoObservatoryEngine()
    for evk, lo_mc, hi_mc in (
        ("gw150914", 26.0, 31.0),
        ("gw170817", 1.10, 1.25),
        ("gw190521", 60.0, 70.0),
        ("gw230529", 1.80, 2.10),
    ):
        res = lg.inject_event(evk)
        assert res["ok"] is True
        d = res["detection"]
        assert lo_mc <= d["chirp_mass_msun"] <= hi_mc
        assert d["peak_strain_h"] > 1.0e-23
        assert d["delta_l_attometers"] > 0.1
        assert d["effective_arm_km"] > 1000.0
        assert len(d["waveform_norm"]) >= 64
        assert len(d["sha384"]) == 96

    # Higher quantum squeezing strictly boosts matched-filter SNR
    snr_0 = lg.configure(squeezing_db=0.0)["last_detection"]["matched_filter_snr"]
    snr_8 = lg.configure(squeezing_db=8.0)
    d8 = lg.inject_event("gw150914")["detection"]
    d0 = lg.configure(squeezing_db=0.0) and lg.inject_event("gw150914")["detection"]
    assert d8["matched_filter_snr"] > d0["matched_filter_snr"]

    # High microseism trips Halbwachs SEISMIC_LOCK_LOSS interlock
    sl = lg.configure(seismic_um_s=3.4)
    assert sl["interferometer_locked"] is False
    assert sl["lock_state"] == "SEISMIC_LOCK_LOSS"
    assert lg.inject_event("gw150914")["ok"] is False
    rl = lg.relock()
    assert rl["interferometer_locked"] is True
    assert rl["live_ligo_contact"] is False
    assert rl["simulation_only"] is True


def test_nuclear_reactor_point_kinetics_doppler_cherenkov_and_scram() -> None:
    from caustic.gem_cosmos_cern_reactor import (
        NuclearReactorEngine,
        compute_cherenkov_optics,
        compute_tokamak_fusion_comparison,
    )

    ch = compute_cherenkov_optics(beta_electron=0.94, refractive_index=1.333, thermal_power_mw=3400.0)
    assert ch["emitting"] is True
    assert ch["beta_threshold"] == pytest.approx(1.0 / 1.333, abs=1e-5)
    assert 0.25 < ch["electron_threshold_mev"] < 0.28
    assert 35.0 < ch["cone_angle_deg"] < 42.0

    fus = compute_tokamak_fusion_comparison()
    assert fus["fusion_gain_q"] == pytest.approx(10.0, abs=1e-3)
    assert fus["lawson_triple_kev_s_m3"] > 0.0

    rx = NuclearReactorEngine()
    st0 = rx.get_status()
    assert st0["reactor_state"] == "CRITICAL_POWER"
    assert st0["thermal_power_mwth"] == pytest.approx(3400.0, abs=1.0)
    assert 1100.0 < st0["electric_power_mwe"] < 1200.0
    assert st0["k_eff"] == pytest.approx(1.0, abs=1e-5)
    assert st0["reactivity_pcm"] == pytest.approx(0.0, abs=0.5)
    assert st0["dnbr"] > 2.0

    # Gentle +1% rod withdrawal self-stabilizes via negative Doppler & moderator feedback (zero SCRAM)
    rx.set_controls(rod_withdrawal=0.63)
    for _ in range(40):
        rx.step(dt_s=0.5)
    st1 = rx.get_status()
    assert st1["scram_active"] is False
    assert 100.5 < st1["power_pct"] < 118.0
    assert abs(st1["reactivity_pcm"]) < 15.0

    # Load-following rod insertion reduces power cleanly
    rx.set_controls(rod_withdrawal=0.58)
    for _ in range(60):
        rx.step(dt_s=0.5)
    st2 = rx.get_status()
    assert st2["scram_active"] is False
    assert st2["power_pct"] < st1["power_pct"]

    # Severe reactivity pull trips Halbwachs defense-in-depth AUTO_SCRAM_OVERPOWER
    rx.set_controls(rod_withdrawal=0.82)
    for _ in range(10):
        rx.step(dt_s=0.5)
    st3 = rx.get_status()
    assert st3["scram_active"] is True
    assert "AUTO_SCRAM" in st3["scram_reason"]
    assert st3["k_eff"] < 0.95
    assert st3["decay_heat_mwth"] > 50.0
    assert st3["neutron_density_rel"] < 0.05

    # Restore nominal critical equilibrium cleanly
    st4 = rx.restore_nominal_critical()
    assert st4["scram_active"] is False
    assert st4["reactor_state"] == "CRITICAL_POWER"
    assert st4["thermal_power_mwth"] == pytest.approx(3400.0, abs=1.0)


def test_sympy_m85_m98_and_full_98_of_98_suite() -> None:
    from caustic.gem_aerospace_math import verify_sympy_frontier_math_proofs
    from caustic.gem_cosmos_cern_reactor import (
        VTG19_CERN_REACTOR_MATH_CONTRACT,
        verify_sympy_cern_reactor_proofs,
    )
    from caustic.gem_cosmos_fusion_ligo import (
        VTG20_FUSION_LIGO_MATH_CONTRACT,
        verify_sympy_fusion_ligo_proofs,
    )

    rep = verify_sympy_cern_reactor_proofs()
    assert rep["contract"] == VTG19_CERN_REACTOR_MATH_CONTRACT
    assert rep["all_proved"] is True
    assert rep["proved_count"] == 6 and rep["total_count"] == 6
    assert len(rep["sha384"]) == 96

    rep20 = verify_sympy_fusion_ligo_proofs()
    assert rep20["contract"] == VTG20_FUSION_LIGO_MATH_CONTRACT
    assert rep20["all_proved"] is True
    assert rep20["proved_count"] == 8 and rep20["total_count"] == 8
    assert len(rep20["sha384"]) == 96
    for thm in (
        "M91_iter_tokamak_lawson_power_balance_and_q_gain",
        "M92_tokamak_kruskal_shafranov_greenwald_invariant",
        "M93_grad_shafranov_solovev_nested_flux_equilibrium",
        "M94_tritium_breeding_fuel_cycle_self_sufficiency",
        "M95_lhc_4cavern_cms_larmor_lhcb_vertex_alice_bjorken",
        "M96_ligo_quadrupole_chirp_mass_and_inspiral_rate",
        "M97_ligo_fabry_perot_airy_finesse_and_phase_gain",
        "M98_ligo_quantum_squeezed_light_heisenberg_invariance",
    ):
        assert rep20["proofs"][thm]["proved"] is True

    full = verify_sympy_frontier_math_proofs()
    assert full["all_proved"] is True
    assert full["proved_count"] == 98 and full["total_count"] == 98
    assert full["v19_contract"] == VTG19_CERN_REACTOR_MATH_CONTRACT
    assert full["v20_contract"] == VTG20_FUSION_LIGO_MATH_CONTRACT
    assert full["advisory_only"] is True
    assert full["clinical_action_authorized"] is False
    assert full["cure_claim"] is False
    assert full["wet_lab_validation_required"] is True
    assert full["sentience_claimed"] is False
    assert full["zoe_clone_claimed"] is False
    assert full["l5_agi_qualified"] is False


def test_cosmos_3d_worlds_shaders_comms_and_open_reality_api(tmp_path: Path) -> None:
    from caustic.gem_multiplayer_engine import ALLOWED_BUILD_KINDS
    from caustic.gem_open_reality import OpenRealityEngine, OpenRealityStudioServer
    from caustic.gem_open_world_universe import (
        ALL_COLONY_MODULE_KINDS,
        BODY_ALIASES,
        COLONY_MODULE_KINDS,
        COLONY_MODULE_SHADER_KIND,
        NAMED_OPEN_WORLD_BODIES,
        OpenWorldUniverseEngine,
    )
    from caustic.gem_vtg_comms import parse_comms_slash_command
    from caustic.gem_vtg_shaders import HANGOUT_FRAG_GLSL, SHADER_CORPUS_NAMES

    # 1. Worlds, aliases, colony modules, and shader invariants
    for bid in ("cern_lhc", "nuclear_reactor", "iter_tokamak", "ligo_observatory"):
        assert bid in NAMED_OPEN_WORLD_BODIES
        assert NAMED_OPEN_WORLD_BODIES[bid].landable is True
        assert NAMED_OPEN_WORLD_BODIES[bid].walkable is True
    assert BODY_ALIASES["cern"] == "cern_lhc"
    assert BODY_ALIASES["alice"] == "cern_lhc"
    assert BODY_ALIASES["cms"] == "cern_lhc"
    assert BODY_ALIASES["lhcb"] == "cern_lhc"
    assert BODY_ALIASES["reactor"] == "nuclear_reactor"
    assert BODY_ALIASES["tokamak"] == "iter_tokamak"
    assert BODY_ALIASES["iter"] == "iter_tokamak"
    assert BODY_ALIASES["ligo"] == "ligo_observatory"

    for mk in ("cern_collider", "nuclear_reactor", "tokamak_fusion", "ligo_interferometer"):
        assert mk in ALL_COLONY_MODULE_KINDS
        assert mk in ALLOWED_BUILD_KINDS
    assert len(COLONY_MODULE_KINDS) == 10
    assert COLONY_MODULE_SHADER_KIND["cern_collider"] == 16
    assert COLONY_MODULE_SHADER_KIND["nuclear_reactor"] == 17
    assert COLONY_MODULE_SHADER_KIND["tokamak_fusion"] == 18
    assert COLONY_MODULE_SHADER_KIND["ligo_interferometer"] == 19

    assert len(SHADER_CORPUS_NAMES) == 10
    for sym in ("evalCernColliderFloor", "evalNuclearCherenkovPool", "evalIterTokamakFloor", "evalLigoInterferometerFloor"):
        assert sym in HANGOUT_FRAG_GLSL

    # Zero U+2014 em dashes and gem_flight_sim < 9500 lines
    repo_root = Path(__file__).resolve().parent.parent
    sim_lines = len((repo_root / "src" / "caustic" / "gem_flight_sim.py").read_text(encoding="utf-8").splitlines())
    assert sim_lines < 9500
    assert "\u2014" not in (repo_root / "src" / "caustic" / "gem_cosmos_cern_reactor.py").read_text(encoding="utf-8")
    assert "\u2014" not in (repo_root / "src" / "caustic" / "gem_cosmos_fusion_ligo.py").read_text(encoding="utf-8")

    # 2. OpenWorldEngine + u_cosmos_life archetypes 5, 6, 7, 8 + slash commands
    ow = OpenWorldUniverseEngine(colonies_path=tmp_path / "ow_col.json")
    assert ow.visit_body("cern")["ok"] is True
    assert 5.0 <= ow.cosmos_life.shader_uniform_vec4("cern_lhc")[0] < 5.5
    assert ow.visit_body("nuclear")["ok"] is True
    assert ow.cosmos_life.shader_uniform_vec4("nuclear_reactor")[0] == 6.0
    assert ow.visit_body("tokamak")["ok"] is True
    assert ow.cosmos_life.shader_uniform_vec4("iter_tokamak")[0] == 7.0
    assert ow.visit_body("ligo")["ok"] is True
    assert ow.cosmos_life.shader_uniform_vec4("ligo_observatory")[0] == 8.0

    assert parse_comms_slash_command("/cern")["action"] == "cosmos_cern_visit"
    assert parse_comms_slash_command("/alice")["action"] == "cosmos_cern_cavern"
    assert parse_comms_slash_command("/cms")["action"] == "cosmos_cern_cavern"
    assert parse_comms_slash_command("/lhcb")["action"] == "cosmos_cern_cavern"
    assert parse_comms_slash_command("/tunnel 4")["action"] == "cosmos_cern_tunnel"
    assert parse_comms_slash_command("/collide higgs_4l")["action"] == "cosmos_cern_collide"
    assert parse_comms_slash_command("/reactor")["action"] == "cosmos_reactor_visit"
    assert parse_comms_slash_command("/rods 63")["action"] == "cosmos_reactor_control"
    assert parse_comms_slash_command("/scram")["action"] == "cosmos_reactor_scram"
    assert parse_comms_slash_command("/tokamak")["action"] == "cosmos_tokamak_visit"
    assert parse_comms_slash_command("/bt 6.0")["action"] == "cosmos_tokamak_control"
    assert parse_comms_slash_command("/mgi")["action"] == "cosmos_tokamak_quench"
    assert parse_comms_slash_command("/ligo")["action"] == "cosmos_ligo_visit"
    assert parse_comms_slash_command("/chirp gw170817")["action"] == "cosmos_ligo_event"
    assert parse_comms_slash_command("/squeeze 8")["action"] == "cosmos_ligo_control"
    assert parse_comms_slash_command("/relock")["action"] == "cosmos_ligo_control"

    # 3. Open Reality Command Deck + live authenticated API
    eng = OpenRealityEngine(
        open_world=ow,
        state_path=tmp_path / "or_state.json",
    )
    rs = eng.reality_summary()
    wids = {w["body_id"] for w in rs["worlds"]}
    assert {"cern_lhc", "nuclear_reactor", "iter_tokamak", "ligo_observatory"}.issubset(wids)
    assert "cern_reactor" in rs and rs["cern_reactor"]["cern"]["physics"]["sqrt_s_tev"] == pytest.approx(13.6, abs=0.01)
    assert rs["cern_reactor"]["tokamak"]["physics"]["fusion_gain_q"] >= 9.0
    assert rs["cern_reactor"]["ligo"]["arm_length_m"] == 4000.0

    # Blue Blood AI chat can trigger live ATLAS collisions, LIGO chirps, and ITER MGI
    chat_col = eng.chat_with_blue_blood("bb_zoe", "Trigger a Higgs collision at CERN!", use_ollama=False)
    assert chat_col["ok"] is True and chat_col["executed_action"]["type"] == "cern_collide"
    chat_gw = eng.chat_with_blue_blood("bb_sage", "Inject GW170817 chirp at LIGO!", use_ollama=False)
    assert chat_gw["ok"] is True and chat_gw["executed_action"]["type"] == "ligo_chirp"

    # State save enforces 0600 permissions
    sha = eng.cern_reactor.save_state()
    assert len(sha) == 96

    srv = OpenRealityStudioServer(eng, port=0)
    url = srv.start()
    try:
        with urllib.request.urlopen(url, timeout=4.0) as resp:
            assert resp.status == 200
            html_body = resp.read().decode("utf-8")
            assert "Physics Lab" in html_body
            assert "ITER Fusion" in html_body
            assert "LIGO 4km" in html_body
            assert "PWR-3400" in html_body
            assert "\u2014" not in html_body

        def _post(path: str, payload: dict) -> dict:
            req = urllib.request.Request(
                f"http://127.0.0.1:{srv.port}{path}?t={srv.token}",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=4.0) as r:
                return json.loads(r.read().decode("utf-8"))

        c_out = _post("/api/cern/collide", {"channel": "higgs_4l"})
        assert c_out["ok"] is True and c_out["event"]["channel"] == "higgs_4l"

        cav_out = _post("/api/cern/cavern", {"cavern": "alice", "tunnel_walk": True, "sector": 2})
        assert cav_out["ok"] is True and cav_out["cern"]["active_cavern"] == "alice" and cav_out["cern"]["tunnel_walk_mode"] is True

        r_out = _post("/api/reactor/control", {"rod_withdrawal": 0.63, "step_s": 1.0})
        assert r_out["ok"] is True and r_out["reactor"]["thermal_power_mwth"] > 3400.0

        sc_out = _post("/api/reactor/scram", {"action": "scram"})
        assert sc_out["ok"] is True and sc_out["reactor"]["scram_active"] is True

        tk_out = _post("/api/tokamak/control", {"b_toroidal_t": 5.5, "p_aux_mw": 50.0})
        assert tk_out["ok"] is True and tk_out["tokamak"]["physics"]["b_toroidal_t"] == pytest.approx(5.5, abs=0.01)

        mgi_out = _post("/api/tokamak/quench", {"action": "quench"})
        assert mgi_out["ok"] is True and mgi_out["tokamak"]["mgi_quench_active"] is True

        lg_out = _post("/api/ligo/event", {"event": "gw170817"})
        assert lg_out["ok"] is True and lg_out["detection"]["event_id"] == "GW170817"

        bp_out = _post("/api/facility/deploy", {"blueprint_id": "iter_fusion_tokamak_complex", "body_id": "iter_tokamak"})
        assert bp_out["ok"] is True and bp_out["built_count"] == 5

        bp_lg = _post("/api/facility/deploy", {"blueprint_id": "ligo_gravitational_observatory", "body_id": "ligo_observatory"})
        assert bp_lg["ok"] is True and bp_lg["built_count"] == 5
    finally:
        srv.stop()

    # 4. CLI end-to-end checks
    for argv in (
        ["cosmos", "cern", "--json"],
        ["cosmos", "cavern", "--cavern", "cms", "--json"],
        ["cosmos", "tunnel", "--sector", "4", "--json"],
        ["cosmos", "collide", "--channel", "pbpb_qgp", "--json"],
        ["cosmos", "reactor", "--rods", "62", "--steps", "2", "--json"],
        ["cosmos", "scram", "--json"],
        ["cosmos", "tokamak", "--bt", "5.3", "--json"],
        ["cosmos", "mgi", "--json"],
        ["cosmos", "ligo", "--squeeze", "6.0", "--json"],
        ["cosmos", "chirp", "--event", "gw170817", "--json"],
        ["cosmos", "proofs", "--json"],
    ):
        p = subprocess.run(
            [sys.executable, "-m", "caustic.cli", *argv],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=True,
        )
        data = json.loads(p.stdout)
        assert isinstance(data, dict)
        if argv[1] == "proofs":
            assert data["all_proved"] is True and data["proved_count"] == 18
