"""Tests for GEM's 9-Law Spatial Geometry, Kloster Intent Router, & AI Scene Graph."""
from __future__ import annotations

from caustic.gem_os_shell import GEM_APP_BY_ID
from caustic.spatial_layout import (
    ENTERPRISE_DOCK_APP_IDS,
    GOLDEN_RATIO,
    MAX_NAV_DIAMETER,
    MIN_FITTS_TARGET_PX,
    NINE_SISTER_LAW_MAP,
    ROME_OS_WORKSPACES,
    SPATIAL_CONTRACT,
    SPATIAL_ZONES,
    app_role_cue,
    app_spatial_zone,
    build_spatial_scene_graph,
    evaluate_spatial_layout,
    fitts_2d_index,
    foveal_wasserstein_scanpath,
    gestalt_separation_ratio,
    kloster_hick_decision_cost,
    kolmogorov_ai_elegance,
    navigation_graph_metrics,
    resolve_ai_intent,
    spatial_constancy_score,
    verify_frequency_radius_monotonicity,
    whitespace_breathing_equilibrium,
)


def test_all_9_spatial_laws_pass_and_map_to_9_sisters() -> None:
    rep = evaluate_spatial_layout()
    assert rep["contract"] == SPATIAL_CONTRACT
    assert rep["laws_total"] == 9
    assert rep["laws_passed_count"] == 9
    assert len(NINE_SISTER_LAW_MAP) == 9
    assert rep["all_invariants_passed"] is True
    assert rep["gestalt"]["gamma_gestalt"] > GOLDEN_RATIO
    assert rep["gestalt"]["passes_golden_separation"] is True
    assert rep["navigation_graph"]["visual_diameter_hops"] <= MAX_NAV_DIAMETER
    assert rep["navigation_graph"]["ai_direct_diameter_hops"] == 1
    assert rep["navigation_graph"]["rome_miller_ok"] is True
    assert rep["breathing"]["passes_breathing_law"] is True
    assert rep["constancy"]["constancy_score"] == 1.0
    assert rep["foveal_scanpath"]["passes_foveal_law"] is True
    assert rep["foveal_scanpath"]["bilateral_torque"] == 0.0
    assert rep["ai_elegance"]["passes_ai_elegance_law"] is True
    assert rep["ai_elegance"]["rome_on_center_axis"] is True
    assert rep["miller_lanes_ok"] is True
    assert rep["dock_miller_ok"] is True
    assert rep["duplicate_zone_ids"] == []
    assert rep["no_duplicate_settings_in_core"] is True
    assert rep["fitts_floor_ok"] is True
    assert rep["min_target_px"] >= MIN_FITTS_TARGET_PX
    assert rep["kloster_hick"]["a_tau"] == 1
    assert rep["j_nav"] > 0.65
    assert rep["constitutional"]["advisory_only"] is True
    assert rep["constitutional"]["sentience_claimed"] is False


def test_gestalt_breathing_constancy_foveal_and_elegance_bounds() -> None:
    assert gestalt_separation_ratio(intra_gap_px=20.0, inter_gap_px=24.0)["passes_golden_separation"] is False
    assert gestalt_separation_ratio(intra_gap_px=16.0, inter_gap_px=36.0)["gamma_gestalt"] == 2.25

    cramped = whitespace_breathing_equilibrium(active_area_px2=800_000.0, viewport_area_px2=1_000_000.0)
    assert cramped["passes_breathing_law"] is False
    calm = whitespace_breathing_equilibrium()
    assert calm["passes_breathing_law"] is True
    assert calm["breathing_score"] > 0.95

    drifted = spatial_constancy_score(
        anchors_before={"dock": (640.0, 700.0), "back": (50.0, 50.0), "logo": (640.0, 20.0)},
        anchors_after={"dock": (100.0, 120.0)},
    )
    assert drifted["passes_constancy_law"] is False
    assert spatial_constancy_score()["constancy_score"] == 1.0

    skewed = foveal_wasserstein_scanpath(
        targets=[{"id": "far_left", "weight": 1.0, "x": 40.0, "y": 40.0}],
    )
    assert skewed["passes_bilateral_symmetry"] is False
    assert foveal_wasserstein_scanpath()["bilateral_torque"] == 0.0

    nav = navigation_graph_metrics()
    assert nav["bounded_diameter_ok"] is True
    assert nav["rome_workspace_count"] == len(ROME_OS_WORKSPACES) == 6
    assert kolmogorov_ai_elegance()["passes_ai_elegance_law"] is True


def test_kloster_hick_and_ai_intent_router_commit_vs_abstain() -> None:
    sharp = kloster_hick_decision_cost([0.90, 0.05, 0.03, 0.02], tau=0.12)
    ambig = kloster_hick_decision_cost([0.30, 0.28, 0.22, 0.20], tau=0.12)
    assert sharp["a_tau"] == 1
    assert ambig["a_tau"] == 4
    assert sharp["phi_4"] > ambig["phi_4"]
    assert sharp["t_decide_s"] < ambig["t_decide_s"]

    r_browser = resolve_ai_intent("browser", app_by_id=GEM_APP_BY_ID)
    assert r_browser["decision_gate"] == "COMMIT"
    assert r_browser["a_tau"] == 1
    assert r_browser["target"]["app_id"] == "browser"

    r_pixel = resolve_ai_intent("open pixel7 in rome os", app_by_id=GEM_APP_BY_ID)
    assert r_pixel["decision_gate"] == "COMMIT"
    assert r_pixel["target"]["kind"] == "rome_workspace"
    assert r_pixel["target"]["rome_workspace"] == "pixel7"
    assert r_pixel["target"]["ipc_command"]["action"] == "OPEN_ROME_WORKSPACE"

    r_empty = resolve_ai_intent("zzzz_nonexistent_xyz", app_by_id=GEM_APP_BY_ID)
    assert r_empty["decision_gate"] == "ABSTAIN"
    assert r_empty["a_tau"] == 0
    assert r_empty["target"] is None


def test_fitts_and_frequency_radius_monotonicity() -> None:
    edge_id = fitts_2d_index((640, 420), (640, 740), 54, 54, edge_anchored=True)
    free_id = fitts_2d_index((640, 420), (640, 740), 54, 54, edge_anchored=False)
    assert edge_id < free_id

    ok = verify_frequency_radius_monotonicity([
        {"id": "browser", "frequency": 0.40, "distance_px": 180.0},
        {"id": "live", "frequency": 0.35, "distance_px": 200.0},
        {"id": "scan", "frequency": 0.02, "distance_px": 540.0},
    ])
    assert ok["monotone"] is True

    bad = verify_frequency_radius_monotonicity([
        {"id": "browser", "frequency": 0.40, "distance_px": 540.0},
        {"id": "scan", "frequency": 0.02, "distance_px": 180.0},
    ])
    assert bad["monotone"] is False
    assert bad["violation_count"] == 1


def test_spatial_scene_graph_covers_zones_dock_rome_and_atk_names() -> None:
    for z in SPATIAL_ZONES:
        for aid in z.app_ids:
            assert aid in GEM_APP_BY_ID
            assert app_spatial_zone(aid) == z.id
            assert app_role_cue(aid) != ""
    assert len(ENTERPRISE_DOCK_APP_IDS) == 7
    assert ENTERPRISE_DOCK_APP_IDS[3] == "action:gemz_os"
    for aid in ENTERPRISE_DOCK_APP_IDS:
        assert aid in GEM_APP_BY_ID

    sg = build_spatial_scene_graph(
        app_by_id=GEM_APP_BY_ID,
        open_apps=["live", "models"],
        active_page="rome_os",
        canvas_icons=["live"],
        session_id="demo-session",
    )
    assert len(sg["zones"]) == 3
    assert len(sg["dock"]) == 7
    assert sg["dock"][3]["id"] == "action:gemz_os"
    assert sg["dock"][0]["atk_name"].startswith("gem-dock:")
    assert sg["zones"][0]["apps"][0]["atk_name"].startswith("gem-app:")
    assert len(sg["rome_os"]["workspaces"]) == 6
    assert any(a["action"] == "OPEN_ROME_WORKSPACE" for a in sg["valid_actions"])
    assert sg["shortcuts"]["command_palette"] == "Ctrl+K"
    assert sg["spatial_audit"]["laws_passed_count"] == 9
    assert sg["spatial_audit"]["all_invariants_passed"] is True
