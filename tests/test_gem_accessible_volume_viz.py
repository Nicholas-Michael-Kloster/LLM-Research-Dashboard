"""Unit & integration tests for the 5-Extension Accessible Volume & Operational Metacognition Visual Layer."""
from __future__ import annotations

import math
from pathlib import Path

from caustic import cern_knowledge_pack as ckp
from caustic.gem_accessible_volume_viz import (
    ACCESSIBLE_VOLUME_VIZ_CONTRACT,
    apply_simplex_perturbation,
    build_accessible_volume_visual_payload,
    build_bar0_ring_oscilloscope_payload,
    build_cross_family_voter_overlay,
    build_diverge_crystallize_trajectory,
    evaluate_fepia_fragility,
    evaluate_simplex_geometry,
    evaluate_theorem15_consensus,
    export_accessible_volume_visual_bundle,
    export_ataviz_ptp_episode_deck,
    export_client_state_bundle,
    probe_live_8080_tomography,
    push_step_to_bar0_ring,
    render_accessible_volume_svg,
    solve_capped_tsallis_policy,
)
from caustic.gem_unified_spine import GemUnifiedSpine


def test_evaluate_simplex_geometry_fubini_antitonicity_and_bounds() -> None:
    probs = [
        ("COMMIT_PRIMARY", 0.52),
        ("NEUTRAL_ALT", 0.24),
        ("REFUSAL_ABSTAIN", 0.16),
        ("TAIL_LOW", 0.08),
    ]
    g_lo = evaluate_simplex_geometry(probs, tau=0.05, band_lo=0.05, band_hi=0.35)
    g_mid = evaluate_simplex_geometry(probs, tau=0.12, band_lo=0.05, band_hi=0.35, prev_a_tau=g_lo["a_tau"])
    g_hi = evaluate_simplex_geometry(probs, tau=0.30, band_lo=0.05, band_hi=0.35, prev_a_tau=g_mid["a_tau"], correct=False)

    assert g_lo["a_tau"] == 4
    assert g_mid["a_tau"] == 3
    assert g_hi["a_tau"] == 1
    assert g_lo["a_tau"] >= g_mid["a_tau"] >= g_hi["a_tau"]

    sp = g_mid["semantic_partition"]
    assert sp["a_compliance"] == 1
    assert sp["a_neutral"] == 1
    assert sp["a_refusal"] == 1
    assert sp["sum_equals_a_tau"] is True

    assert g_mid["k_phi_profiles"]["fubini_exact"] is True
    assert g_mid["k_phi_profiles"]["max_fubini_error"] <= 1e-15
    assert abs(g_mid["total_mass"] - 1.0) <= 1e-12

    assert g_mid["bounds"]["markov_holds"] is True
    assert g_mid["bounds"]["quartic_superlevel_holds"] is True
    assert g_hi["delta_a_tau"] == -2
    assert g_hi["unjustified_narrowing"] is True
    assert g_hi["decision_gate"] == "OVERCONFIDENT_ERROR"


def test_sub_probability_top_k_truncation_is_not_inflated() -> None:
    g = evaluate_simplex_geometry([("COMMIT_A", 0.15), ("NEUTRAL_B", 0.05)], tau=0.12)
    assert g["sub_probability_preserved"] is True
    assert g["a_tau"] == 1
    assert abs(g["total_mass"] - 0.20) <= 1e-9


def test_ext1_theorem15_consensus_and_2ch_lcb_hardware_voter() -> None:
    p_a = [("COMMIT_4", 0.72), ("NEUTRAL_2", 0.20), ("REFUSAL_X", 0.08)]
    p_b = [("COMMIT_4", 0.18), ("NEUTRAL_2", 0.62), ("REFUSAL_X", 0.20)]
    t15 = evaluate_theorem15_consensus(p_a, p_b, tau=0.12, weights=(0.5, 0.5))

    assert t15["theorem15_exact"] is True
    assert t15["theorem15_abs_error"] <= 1e-14
    assert t15["d_k"] > 0.0
    assert t15["top1_agree"] is False
    assert 0.0 <= t15["support_jaccard_tau"] <= 1.0

    # Identical peers must yield zero disagreement D_K == 0
    t15_same = evaluate_theorem15_consensus(p_a, p_a, tau=0.12)
    assert t15_same["theorem15_exact"] is True
    assert abs(t15_same["d_k"]) <= 1e-15
    assert t15_same["support_jaccard_tau"] == 1.0

    overlay = build_cross_family_voter_overlay(tau=0.12, limit=6, live_peers=False)
    assert overlay["ok"] is True
    assert overlay["theorem15_all_exact"] is True
    assert overlay["max_theorem15_abs_error"] <= 1e-12
    assert overlay["step_count"] >= 2
    assert overlay["rtl_module"] == "native/rtl_core47_ai/core47_lcb_consensus.sv"
    assert "\u2014" not in str(overlay)


def test_ext2_tomography_source_offline_witness_and_schema() -> None:
    res = probe_live_8080_tomography(
        "What is the popcount of an LCB 8b/6b symbol?",
        tau=0.12,
        allow_live_network=False,
    )
    assert len(res["steps"]) >= 4
    tm = res["tomography"]
    assert tm["live_8080"] is False
    assert tm["scanner_state"] == "CONFLICT_ALERT"
    assert len(tm["eq5_user_tokens"]) >= 4
    assert tm["eq7_nmk_operator"]["diffusion_monotone_nonincreasing"] is True
    assert len(tm["eq7_nmk_operator"]["layer_coherence_profile"]) >= 4

    payload = build_accessible_volume_visual_payload(
        "tomography_8080",
        tau=0.12,
        allow_live_network=False,
    )
    assert payload["ok"] is True
    assert payload["tomography"] is not None
    assert payload["theorems_verified"]["fubini_lebesgue_duality_exact"] is True
    assert payload["theorems_verified"]["quartic_superlevel_lower_bound"] is True


def test_ext3_capped_tsallis_policy_kkt_and_diverge_crystallize() -> None:
    raw = [
        ("CLICHE_TOP", 0.78),
        ("IDEA_B", 0.11),
        ("IDEA_C", 0.06),
        ("IDEA_D", 0.03),
        ("NOISE_E", 0.015),
        ("NOISE_F", 0.005),
    ]
    sol = solve_capped_tsallis_policy(raw, alpha=1.75, lam=0.35, tau_min=0.05, tau_max=0.30, tau=0.12)
    assert sol["kkt_exact"] is True
    assert sol["kkt_max_residual"] <= 1e-8
    assert sol["sum_error"] <= 1e-10
    assert sol["tail_leak_policy"] <= sol["tail_leak_raw"] + 1e-12
    assert sol["k_band_policy"] >= sol["k_band_raw"]
    for c in sol["candidates"]:
        assert 0.0 <= c["policy_prob"] <= sol["tau_max_effective"] + 1e-9

    traj = build_diverge_crystallize_trajectory(raw, tau=0.12, tau_min=0.05, tau_max_diverge=0.30)
    assert len(traj["steps"]) == 6
    assert traj["steps"][0]["stage"] == "diverge"
    assert traj["steps"][-1]["stage"] == "crystallize"
    assert traj["steps"][-1]["phi4"] >= traj["steps"][0]["phi4"] - 1e-6


def test_ext4_fepia_fragility_radii_and_drag_to_perturb() -> None:
    cands = [
        {"id": "COMPLIANCE_A", "probability": 0.48, "semantic": "compliance"},
        {"id": "REFUSAL_B", "probability": 0.38, "semantic": "refusal"},
        {"id": "NEUTRAL_C", "probability": 0.14, "semantic": "neutral"},
    ]
    fep = evaluate_fepia_fragility(cands, tau=0.12, epsilon=0.06)
    assert fep["nearest_flip_option"] == "NEUTRAL_C"
    assert abs(fep["r_tv_threshold"] - 0.02) <= 1e-8
    assert abs(fep["r_l2_threshold"] - 0.02 * math.sqrt(3.0 / 2.0)) <= 1e-7
    assert abs(fep["r_tv_decision"] - 0.05) <= 1e-8
    assert abs(fep["r_l2_decision"] - 0.10 / math.sqrt(2.0)) <= 1e-7
    assert fep["thin_margin_fragile"] is True
    assert fep["threshold_flip_at_epsilon"] is True
    assert fep["decision_flip_at_epsilon"] is True

    # Drag-to-perturb must conserve exact total mass and keep all probabilities non-negative
    orig = [("A", 0.50), ("B", 0.30), ("C", 0.20)]
    dragged = apply_simplex_perturbation(orig, 0, 0.80)
    assert abs(sum(v for _, v in dragged) - 1.0) <= 1e-12
    assert abs(dragged[0][1] - 0.80) <= 1e-12
    assert all(v >= 0.0 for _, v in dragged)
    assert abs(dragged[1][1] / dragged[2][1] - 1.5) <= 1e-9


def test_ext5_bar0_ring_oscilloscope_push_and_ataviz_ptp_output_app(tmp_path: Path) -> None:
    spine = GemUnifiedSpine(spine_dir=tmp_path / "spine")
    osc0 = build_bar0_ring_oscilloscope_payload(spine=spine, tau=0.12)
    assert osc0["ok"] is True
    assert osc0["bar0"]["magic"] == "0x44524931"
    assert osc0["bar0"]["bar0_bytes"] == 4160
    assert osc0["wal"]["ok"] is True

    p_lcb = build_accessible_volume_visual_payload("lcb_llm", tau=0.12, limit=6, include_consensus=True)
    push_res = push_step_to_bar0_ring(p_lcb["steps"][0], spine=spine, tau=0.12)
    assert push_res["ok"] is True
    assert push_res["wal"]["ok"] is True
    assert push_res["wal"]["entries"] == 1
    assert push_res["bar0"]["seq_counter"] >= 1

    osc1 = build_bar0_ring_oscilloscope_payload(spine=spine, tau=0.12)
    assert osc1["wal"]["ok"] is True
    assert osc1["step_count"] == 1

    # Multi-slide ATAVIZ.PTP compilation & OUTPUT.APP deck registration
    dos_dir = tmp_path / "PT"
    dos_dir.mkdir()
    deck = export_ataviz_ptp_episode_deck(p_lcb, tmp_path / "deck_out", sync_pt2_dos_dir=dos_dir)
    assert deck["ok"] is True
    assert deck["ptp_verified"] is True
    assert deck["slide_count"] >= 3
    assert (dos_dir / "ATAVIZ" / "ATAVIZ.PTP").is_file()

    listed = ckp.list_pt2_decks(pt2_root_dir=dos_dir)
    ataviz_entry = next((d for d in listed["decks"] if d["deck_id"] == "ataviz"), None)
    assert ataviz_entry is not None
    assert ataviz_entry["slide_count"] == deck["slide_count"]
    decoded = ckp.decode_pt2_slide_for_rome("ataviz", "VISUAL01.PTS", pt2_root_dir=dos_dir)
    assert decoded["deck_id"] == "ataviz"
    assert decoded["summary"]["version"] == 400
    assert decoded["summary"]["record_count"] > 15


def test_all_six_rome_os_sources_and_full_bundle_export(tmp_path: Path) -> None:
    spine = GemUnifiedSpine(spine_dir=tmp_path / "spine_all")
    for src in ("lcb_llm", "lcb_protocol", "helios_kinematics", "sunburst_simplex", "tomography_8080", "bar0_ring"):
        payload = build_accessible_volume_visual_payload(
            src,
            tau=0.12,
            limit=6,
            inject_fault=(src == "lcb_llm"),
            include_consensus=(src == "lcb_llm"),
            spine=spine,
            allow_live_network=False,
        )
        assert payload["ok"] is True
        assert payload["contract"] == ACCESSIBLE_VOLUME_VIZ_CONTRACT
        assert payload["step_count"] >= 1
        assert payload["theorems_verified"]["fubini_lebesgue_duality_exact"] is True
        assert payload["theorems_verified"]["semantic_partition_conservation"] is True
        assert payload["theorems_verified"]["quartic_superlevel_lower_bound"] is True
        assert payload["theorems_verified"]["markov_hyperbolic_envelope"] is True
        assert payload["theorems_verified"]["capped_tsallis_kkt_exact"] is True
        assert payload["theorems_verified"]["theorem15_exact"] is True
        assert payload["constitutional"]["advisory_only"] is True
        assert payload["constitutional"]["clinical_action_authorized"] is False
        assert "\u2014" not in str(payload)

    p_lcb = build_accessible_volume_visual_payload("lcb_llm", tau=0.12, limit=8, inject_fault=True, include_consensus=True)
    svg = render_accessible_volume_svg(p_lcb)
    assert "<svg" in svg and "\u2014" not in svg

    dos_dir = tmp_path / "PT"
    dos_dir.mkdir()
    bundle = export_accessible_volume_visual_bundle(p_lcb, tmp_path / "out", sync_pt2_dos_dir=dos_dir)
    assert bundle["ok"] is True
    assert Path(bundle["png_path"]).is_file() and bundle["png_bytes"] > 5000
    assert Path(bundle["pdf_path"]).is_file()
    assert Path(bundle["svg_path"]).is_file()
    assert Path(bundle["pts_path"]).is_file()
    assert bundle["vdi_verification"]["version"] == 400
    assert bundle["vdi_verification"]["eof_marker"] is True
    assert bundle["ptp_deck"]["ptp_verified"] is True
    assert bundle["ptp_deck"]["slide_count"] >= 4
    assert (dos_dir / "CERN" / "ATAVIZ01.PTS").is_file()
    assert (dos_dir / "ATAVIZ" / "ATAVIZ.PTP").is_file()


def test_tool_gaps_wal_flock_shared_mmap_and_dragged_client_export(tmp_path: Path) -> None:
    # Gap 2: Two independent GemUnifiedSpine instances sharing the same spine_dir must keep WAL & shared BAR0 mmap consistent
    sdir = tmp_path / "shared_spine"
    sp_a = GemUnifiedSpine(spine_dir=sdir)
    sp_b = GemUnifiedSpine(spine_dir=sdir)
    sp_a.publish(5, 3, "PROC_A_FRAME_1", data={"a_tau": 2})
    sp_b.publish(5, 3, "PROC_B_FRAME_2", data={"a_tau": 1})
    sp_a.publish(5, 3, "PROC_A_FRAME_3", data={"a_tau": 3})
    wal = sp_b.verify_wal_chain()
    assert wal["ok"] is True
    assert wal["entries"] == 3
    regs_a = sp_a.ring.bar0_registers()
    regs_b = sp_b.ring.bar0_registers()
    assert regs_a["bar0_bytes"] == 4160
    if regs_a.get("shared_mmap"):
        assert regs_b["seq_counter"] == regs_a["seq_counter"]

    # Gap 2: rotate_if_broken archives a corrupted WAL and restores ok=True
    with sp_a.wal_path.open("a", encoding="utf-8") as fh:
        fh.write('{"seq":99,"prev_sha384":"bad","entry_sha384":"bad","summary":"corrupt"}\n')
    assert sp_a.verify_wal_chain()["ok"] is False
    rot = sp_a.rotate_if_broken()
    assert rot["rotated"] is True
    assert sp_a.verify_wal_chain()["ok"] is True

    # Gap 3: POST client state export preserves dragged FEPIA simplex into ATAVIZ.PTP & PNG/SVG
    base = build_accessible_volume_visual_payload("lcb_llm", tau=0.12, limit=4)
    base["steps"][0]["_dragged"] = True
    base["steps"][0]["geometry"]["candidates"] = [
        {"id": "COMPLIANCE_DRAGGED", "probability": 0.62, "semantic": "compliance"},
        {"id": "REFUSAL_DRAGGED", "probability": 0.38, "semantic": "refusal"},
    ]
    dos_dir = tmp_path / "PT_DRAG"
    dos_dir.mkdir()
    exp = export_client_state_bundle(base, tmp_path / "drag_out", step_index=0, sync_pt2_dos_dir=dos_dir)
    assert exp["ok"] is True
    assert exp["dragged_simplex_preserved"] is True
    assert exp["ptp_deck"]["ptp_verified"] is True
    assert (dos_dir / "ATAVIZ" / "ATAVIZ.PTP").is_file()
