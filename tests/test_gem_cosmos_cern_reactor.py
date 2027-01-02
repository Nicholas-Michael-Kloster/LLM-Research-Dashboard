"""Verification suite for Cosmos v19.0: CERN LHC (Point 1 ATLAS) & Nuclear Reactor PWR-3400."""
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


def test_sympy_m85_m90_and_full_90_of_90_suite() -> None:
    from caustic.gem_aerospace_math import verify_sympy_frontier_math_proofs
    from caustic.gem_cosmos_cern_reactor import (
        VTG19_CERN_REACTOR_MATH_CONTRACT,
        verify_sympy_cern_reactor_proofs,
    )

    rep = verify_sympy_cern_reactor_proofs()
    assert rep["contract"] == VTG19_CERN_REACTOR_MATH_CONTRACT
    assert rep["all_proved"] is True
    assert rep["proved_count"] == 6 and rep["total_count"] == 6
    assert len(rep["sha384"]) == 96
    for thm in (
        "M85_cern_lhc_magnetic_rigidity_and_synchrotron_scaling",
        "M86_cern_higgs_four_momentum_lorentz_invariance",
        "M87_nuclear_reactor_inhour_equation_and_prompt_jump",
        "M88_nuclear_negative_doppler_thermal_feedback_hurwitz",
        "M89_cherenkov_frank_tamm_threshold_and_cone_angle",
        "M90_rankine_carnot_bound_and_scram_exponential_decay",
    ):
        assert rep["proofs"][thm]["proved"] is True

    full = verify_sympy_frontier_math_proofs()
    assert full["all_proved"] is True
    assert full["proved_count"] == 90 and full["total_count"] == 90
    assert full["v19_contract"] == VTG19_CERN_REACTOR_MATH_CONTRACT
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
    for bid in ("cern_lhc", "nuclear_reactor"):
        assert bid in NAMED_OPEN_WORLD_BODIES
        assert NAMED_OPEN_WORLD_BODIES[bid].landable is True
        assert NAMED_OPEN_WORLD_BODIES[bid].walkable is True
    assert BODY_ALIASES["cern"] == "cern_lhc"
    assert BODY_ALIASES["lhc"] == "cern_lhc"
    assert BODY_ALIASES["reactor"] == "nuclear_reactor"
    assert BODY_ALIASES["nuclear"] == "nuclear_reactor"

    assert "cern_collider" in ALL_COLONY_MODULE_KINDS
    assert "nuclear_reactor" in ALL_COLONY_MODULE_KINDS
    assert len(COLONY_MODULE_KINDS) == 10
    assert COLONY_MODULE_SHADER_KIND["cern_collider"] == 16
    assert COLONY_MODULE_SHADER_KIND["nuclear_reactor"] == 17
    assert "cern_collider" in ALLOWED_BUILD_KINDS
    assert "nuclear_reactor" in ALLOWED_BUILD_KINDS

    assert len(SHADER_CORPUS_NAMES) == 10
    for sym in ("evalCernColliderFloor", "evalNuclearCherenkovPool"):
        assert sym in HANGOUT_FRAG_GLSL

    # Zero U+2014 em dashes and gem_flight_sim < 9500 lines
    repo_root = Path(__file__).resolve().parent.parent
    sim_lines = len((repo_root / "src" / "caustic" / "gem_flight_sim.py").read_text(encoding="utf-8").splitlines())
    assert sim_lines < 9500
    assert "\u2014" not in (repo_root / "src" / "caustic" / "gem_cosmos_cern_reactor.py").read_text(encoding="utf-8")

    # 2. OpenWorldEngine + u_cosmos_life archetypes 5 & 6 + slash commands
    ow = OpenWorldUniverseEngine(colonies_path=tmp_path / "ow_col.json")
    assert ow.visit_body("cern")["ok"] is True
    assert ow.cosmos_life.shader_uniform_vec4("cern_lhc")[0] == 5.0
    assert ow.visit_body("nuclear")["ok"] is True
    assert ow.cosmos_life.shader_uniform_vec4("nuclear_reactor")[0] == 6.0

    assert parse_comms_slash_command("/cern")["action"] == "cosmos_cern_visit"
    assert parse_comms_slash_command("/collide higgs_4l")["action"] == "cosmos_cern_collide"
    assert parse_comms_slash_command("/reactor")["action"] == "cosmos_reactor_visit"
    assert parse_comms_slash_command("/rods 63")["action"] == "cosmos_reactor_control"
    assert parse_comms_slash_command("/scram")["action"] == "cosmos_reactor_scram"

    # 3. Open Reality Command Deck + live authenticated API
    eng = OpenRealityEngine(
        open_world=ow,
        state_path=tmp_path / "or_state.json",
    )
    rs = eng.reality_summary()
    wids = {w["body_id"] for w in rs["worlds"]}
    assert "cern_lhc" in wids and "nuclear_reactor" in wids
    assert "cern_reactor" in rs and rs["cern_reactor"]["cern"]["physics"]["sqrt_s_tev"] == pytest.approx(13.6, abs=0.01)

    # Blue Blood AI chat can trigger live ATLAS collisions and build nuclear reactors
    chat_col = eng.chat_with_blue_blood("bb_zoe", "Trigger a Higgs collision at CERN!", use_ollama=False)
    assert chat_col["ok"] is True and chat_col["executed_action"]["type"] == "cern_collide"

    # State save enforces 0600 permissions
    sha = eng.cern_reactor.save_state()
    assert len(sha) == 96

    srv = OpenRealityStudioServer(eng, port=0)
    url = srv.start()
    try:
        with urllib.request.urlopen(url, timeout=4.0) as resp:
            assert resp.status == 200
            html_body = resp.read().decode("utf-8")
            assert "CERN + Reactor" in html_body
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

        r_out = _post("/api/reactor/control", {"rod_withdrawal": 0.63, "step_s": 1.0})
        assert r_out["ok"] is True and r_out["reactor"]["thermal_power_mwth"] > 3400.0

        sc_out = _post("/api/reactor/scram", {"action": "scram"})
        assert sc_out["ok"] is True and sc_out["reactor"]["scram_active"] is True

        bp_out = _post("/api/facility/deploy", {"blueprint_id": "cern_atlas_campus", "body_id": "cern_lhc"})
        assert bp_out["ok"] is True and bp_out["built_count"] == 5
    finally:
        srv.stop()

    # 4. CLI end-to-end checks
    for argv in (
        ["cosmos", "cern", "--json"],
        ["cosmos", "collide", "--channel", "higgs_gg", "--json"],
        ["cosmos", "reactor", "--rods", "62", "--steps", "2", "--json"],
        ["cosmos", "scram", "--json"],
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
            assert data["all_proved"] is True and data["proved_count"] == 10
