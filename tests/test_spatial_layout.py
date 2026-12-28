"""Tests for GEM Enterprise Spatial Navigation Equations & AI Scene Graph."""
from __future__ import annotations

from caustic.gem_os_shell import GEM_APP_BY_ID
from caustic.spatial_layout import (
    ENTERPRISE_DOCK_APP_IDS,
    GOLDEN_RATIO,
    MIN_FITTS_TARGET_PX,
    SPATIAL_CONTRACT,
    SPATIAL_ZONES,
    app_role_cue,
    app_spatial_zone,
    build_spatial_scene_graph,
    evaluate_spatial_layout,
    fitts_2d_index,
    gestalt_separation_ratio,
    kloster_hick_decision_cost,
    verify_frequency_radius_monotonicity,
)


def test_spatial_laws_pass_all_enterprise_invariants() -> None:
    rep = evaluate_spatial_layout()
    assert rep["contract"] == SPATIAL_CONTRACT
    assert rep["all_invariants_passed"] is True
    assert rep["gestalt"]["gamma_gestalt"] > GOLDEN_RATIO
    assert rep["gestalt"]["passes_golden_separation"] is True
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


def test_gestalt_ratio_rejects_cramped_inter_zone_spacing() -> None:
    bad = gestalt_separation_ratio(intra_gap_px=20.0, inter_gap_px=24.0)
    assert bad["passes_golden_separation"] is False
    good = gestalt_separation_ratio(intra_gap_px=16.0, inter_gap_px=36.0)
    assert good["passes_golden_separation"] is True
    assert good["gamma_gestalt"] == 2.25


def test_kloster_hick_cost_increases_with_multimodal_ambiguity() -> None:
    sharp = kloster_hick_decision_cost([0.90, 0.05, 0.03, 0.02], tau=0.12)
    ambig = kloster_hick_decision_cost([0.30, 0.28, 0.22, 0.20], tau=0.12)
    assert sharp["a_tau"] == 1
    assert ambig["a_tau"] == 4
    assert sharp["phi_4"] > ambig["phi_4"]
    assert sharp["t_decide_s"] < ambig["t_decide_s"]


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


def test_spatial_scene_graph_covers_zones_dock_and_atk_names() -> None:
    for z in SPATIAL_ZONES:
        for aid in z.app_ids:
            assert aid in GEM_APP_BY_ID
            assert app_spatial_zone(aid) == z.id
            assert app_role_cue(aid) != ""
    for aid in ENTERPRISE_DOCK_APP_IDS:
        assert aid in GEM_APP_BY_ID

    sg = build_spatial_scene_graph(
        app_by_id=GEM_APP_BY_ID,
        open_apps=["live", "models"],
        active_page="canvas",
        canvas_icons=["live"],
    )
    assert len(sg["zones"]) == 3
    assert len(sg["dock"]) == len(ENTERPRISE_DOCK_APP_IDS)
    assert sg["dock"][0]["atk_name"].startswith("gem-dock:")
    assert sg["zones"][0]["apps"][0]["atk_name"].startswith("gem-app:")
    assert sg["shortcuts"]["command_palette"] == "Ctrl+K"
    assert sg["spatial_audit"]["all_invariants_passed"] is True
