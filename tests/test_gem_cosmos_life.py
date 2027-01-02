"""Tests for Cosmos v18.0: Living Universe Ecology, 4 Signature Worlds, Eclipses of Time, Complete Freedom & M81-M84."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pytest


def test_four_signature_worlds_and_floralverrse_in_open_world_catalog() -> None:
    from caustic.gem_open_world_universe import BODY_ALIASES, NAMED_OPEN_WORLD_BODIES, OpenWorldUniverseEngine

    for bid in ("floralverrse", "kpax_lyra", "planet_voynich", "planet_hemocord", "planet_mesozoic", "valkyrie_elysium"):
        assert bid in NAMED_OPEN_WORLD_BODIES, f"Missing signature world: {bid}"
        body = NAMED_OPEN_WORLD_BODIES[bid]
        assert body.landable is True
        assert body.walkable is True
        assert body.colonizable is True

    for alias, expected in (
        ("voynich", "planet_voynich"),
        ("hemocord", "planet_hemocord"),
        ("blue_red", "planet_hemocord"),
        ("dinosaurs", "planet_mesozoic"),
        ("jurassic", "planet_mesozoic"),
        ("cretaceous", "planet_mesozoic"),
        ("elysium", "valkyrie_elysium"),
        ("floralverrse", "floralverrse"),
    ):
        assert BODY_ALIASES[alias] == expected

    ow = OpenWorldUniverseEngine()
    for target in ("voynich", "hemocord", "dinosaurs", "elysium", "floralverrse"):
        res = ow.visit_body(target)
        assert res["ok"] is True


def test_cosmos_living_ecosystems_eclipses_and_complete_freedom(tmp_path: Path) -> None:
    from caustic.gem_cosmos_life import (
        COSMOS_LIVING_CONTRACT,
        CosmosLivingUniverseEngine,
        compute_blue_red_symbiosis_equilibrium,
        compute_solar_eclipse_geometry,
    )

    jpath = tmp_path / "cosmos_journal.json"
    eng = CosmosLivingUniverseEngine(journal_path=jpath, seed=1337)
    st = eng.get_status()
    assert st["contract"] == COSMOS_LIVING_CONTRACT
    assert st["total_living_organisms"] >= 30
    assert st["complete_freedom"]["land_anywhere"] is True
    assert st["complete_freedom"]["walk_eva"] is True
    assert st["complete_freedom"]["build_anything"] is True
    assert st["complete_freedom"]["scientific_research"] is True

    # Step 3D Boids ecosystems and confirm organisms stay bounded and move cleanly
    before_pos = [(b.x, b.z) for b in eng.boids["planet_mesozoic"]]
    step = eng.step_ecosystems(dt_s=0.3)
    assert step["ok"] is True and step["updated_organisms"] == st["total_living_organisms"]
    after_pos = [(b.x, b.z) for b in eng.boids["planet_mesozoic"]]
    assert before_pos != after_pos

    # Eclipses of Time deep-time scaling across Triassic, Jurassic, Cretaceous
    tri = eng.set_deep_time(epoch_id="triassic", eclipse_phase=0.4)
    assert tri["epoch"]["ma"] == 230.0 and tri["totality_active"] is False
    jur = eng.set_deep_time(epoch_id="jurassic", eclipse_phase=0.92)
    assert jur["epoch"]["ma"] == 155.0 and jur["totality_active"] is True
    cre = eng.set_deep_time(epoch_id="cretaceous", eclipse_phase=0.96)
    assert cre["epoch"]["ma"] == 68.0 and cre["totality_active"] is True

    # Exact eclipse geometry & Blue/Red mutualism checks
    eg = compute_solar_eclipse_geometry()
    assert eg["is_total_eclipse"] is True and eg["surface_umbra_radius_km"] > 0.0
    sym = compute_blue_red_symbiosis_equilibrium()
    assert sym["hurwitz_stable"] is True and sym["blue_equilibrium"] > 100.0 and sym["red_equilibrium"] > 100.0

    # Complete Freedom scientific research & freeform building on every signature world
    for bid in ("planet_voynich", "planet_hemocord", "planet_mesozoic", "valkyrie_elysium", "floralverrse"):
        r = eng.conduct_research(bid, investigator="EXPLORER-ZOE")
        assert r["ok"] is True and len(r["specimen"]["sha384"]) == 96
        b = eng.build_freeform(bid, kind="voynich_conservatory", title=f"{bid} Field Lab")
        assert b["ok"] is True and len(b["structure"]["sha384"]) == 96

    sha = eng.save_journal()
    assert len(sha) == 96 and jpath.is_file()
    assert (jpath.stat().st_mode & 0o777) == 0o600

    # Reload persisted journal + verify CRDT merge idempotence
    eng2 = CosmosLivingUniverseEngine(journal_path=jpath)
    assert len(eng2.specimens) == 5
    assert len(eng2.freeform_builds) == 5
    m1 = eng2.merge_journal(eng.specimens, eng.freeform_builds)
    assert m1["specimen_count"] == 5 and m1["freeform_build_count"] == 5

    # Shader archetype uniform vectors
    assert eng.shader_uniform_vec4("planet_voynich")[0] == 1.0
    assert eng.shader_uniform_vec4("planet_hemocord")[0] == 2.0
    assert eng.shader_uniform_vec4("planet_mesozoic")[0] == 3.0
    assert eng.shader_uniform_vec4("valkyrie_elysium")[0] == 4.0


def test_sympy_cosmos_life_m81_m84_and_full_84_of_84_suite() -> None:
    from caustic.gem_aerospace_math import verify_sympy_frontier_math_proofs
    from caustic.gem_cosmos_life import VTG18_COSMOS_LIFE_MATH_CONTRACT, verify_sympy_cosmos_life_proofs

    rep = verify_sympy_cosmos_life_proofs()
    assert rep["contract"] == VTG18_COSMOS_LIFE_MATH_CONTRACT
    assert rep["all_proved"] is True
    assert rep["proved_count"] == 4 and rep["total_count"] == 4
    for thm in (
        "M81_boids_flocking_momentum_and_bounded_cohesion",
        "M82_hemocord_blue_red_mutualistic_symbiosis_equilibrium",
        "M83_mesozoic_solar_eclipse_umbra_geometry_and_totality",
        "M84_cosmos_freeform_research_crdt_semilattice_and_sha384",
    ):
        assert rep["proofs"][thm]["proved"] is True

    full = verify_sympy_frontier_math_proofs()
    assert full["all_proved"] is True
    assert full["proved_count"] >= 84 and full["proved_count"] == full["total_count"]
    assert full["v18_contract"] == VTG18_COSMOS_LIFE_MATH_CONTRACT
    assert full["advisory_only"] is True
    assert full["clinical_action_authorized"] is False
    assert full["cure_claim"] is False
    assert full["wet_lab_validation_required"] is True
    assert full["sentience_claimed"] is False
    assert full["zoe_clone_claimed"] is False
    assert full["l5_agi_qualified"] is False


def test_cosmos_shader_invariants_and_cli() -> None:
    from caustic.gem_vtg_shaders import HANGOUT_FRAG_GLSL, SHADER_CORPUS_NAMES

    assert len(SHADER_CORPUS_NAMES) == 10
    for sym in ("u_cosmos_life", "evalVoynichGround", "evalMesozoicLagoon", "evalCosmosSkyArchetype"):
        assert sym in HANGOUT_FRAG_GLSL

    # Ensure evalFloralverrseMeadow is declared strictly AFTER fbm3 in GLSL
    assert HANGOUT_FRAG_GLSL.index("float fbm3(") < HANGOUT_FRAG_GLSL.index("vec3 evalFloralverrseMeadow(")

    repo_root = Path(__file__).resolve().parent.parent
    sim_lines = len((repo_root / "src" / "caustic" / "gem_flight_sim.py").read_text(encoding="utf-8").splitlines())
    assert sim_lines < 9500, f"gem_flight_sim.py exceeded 9500 lines: {sim_lines}"

    # Verify zero U+2014 em dashes in our new Cosmos Living Universe module
    src_text = (repo_root / "src" / "caustic" / "gem_cosmos_life.py").read_text(encoding="utf-8")
    assert "\u2014" not in src_text

    # CLI check (status & worlds)
    p = subprocess.run(
        [sys.executable, "-m", "caustic.cli", "cosmos", "worlds", "--json"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(p.stdout)
    for bid in ("planet_voynich", "planet_hemocord", "planet_mesozoic", "valkyrie_elysium", "floralverrse"):
        assert bid in data
