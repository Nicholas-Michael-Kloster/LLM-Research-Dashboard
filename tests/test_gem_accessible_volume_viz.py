"""Unit & integration tests for the 4-panel Accessible Volume & Operational Metacognition Visual Layer."""
from __future__ import annotations

from pathlib import Path

from caustic.gem_accessible_volume_viz import (
    ACCESSIBLE_VOLUME_VIZ_CONTRACT,
    build_accessible_volume_visual_payload,
    evaluate_simplex_geometry,
    export_accessible_volume_visual_bundle,
    render_accessible_volume_svg,
)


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

    # Exact semantic action-space partition A_tau(S) = A_refusal + A_compliance + A_neutral
    sp = g_mid["semantic_partition"]
    assert sp["a_compliance"] == 1
    assert sp["a_neutral"] == 1
    assert sp["a_refusal"] == 1
    assert sp["sum_equals_a_tau"] is True

    # Exact Lebesgue-Fubini sorted-knot quadrature across all 5 K_phi profiles
    assert g_mid["k_phi_profiles"]["fubini_exact"] is True
    assert g_mid["k_phi_profiles"]["max_fubini_error"] <= 1e-15
    assert abs(g_mid["total_mass"] - 1.0) <= 1e-12

    # Markov & Quartic-Superlevel bounds + Calibration Failure gate
    assert g_mid["bounds"]["markov_holds"] is True
    assert g_mid["bounds"]["quartic_superlevel_holds"] is True
    assert g_hi["delta_a_tau"] == -2
    assert g_hi["unjustified_narrowing"] is True
    assert g_hi["decision_gate"] == "OVERCONFIDENT_ERROR"


def test_sub_probability_top_k_truncation_is_not_inflated() -> None:
    # Top-2 truncated tail totaling 0.20 at tau=0.12: only 0.15 exceeds tau (0.05 must NOT inflate above 0.12)
    g = evaluate_simplex_geometry([("COMMIT_A", 0.15), ("NEUTRAL_B", 0.05)], tau=0.12)
    assert g["sub_probability_preserved"] is True
    assert g["a_tau"] == 1
    assert abs(g["total_mass"] - 0.20) <= 1e-9


def test_all_four_rome_os_sources_and_vdi_pts_svg_png_export(tmp_path: Path) -> None:
    for src in ("lcb_llm", "lcb_protocol", "helios_kinematics", "sunburst_simplex"):
        payload = build_accessible_volume_visual_payload(src, tau=0.12, limit=6, inject_fault=(src == "lcb_llm"))
        assert payload["ok"] is True
        assert payload["contract"] == ACCESSIBLE_VOLUME_VIZ_CONTRACT
        assert payload["step_count"] >= 2
        assert payload["theorems_verified"]["fubini_lebesgue_duality_exact"] is True
        assert payload["theorems_verified"]["semantic_partition_conservation"] is True
        assert payload["theorems_verified"]["quartic_superlevel_lower_bound"] is True
        assert payload["theorems_verified"]["markov_hyperbolic_envelope"] is True
        assert payload["constitutional"]["advisory_only"] is True
        assert payload["constitutional"]["clinical_action_authorized"] is False
        assert "\u2014" not in str(payload)

    p_lcb = build_accessible_volume_visual_payload("lcb_llm", tau=0.12, limit=8, inject_fault=True)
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
    assert bundle["vdi_verification"]["record_count"] > 15
    assert (dos_dir / "CERN" / "ATAVIZ01.PTS").is_file()
