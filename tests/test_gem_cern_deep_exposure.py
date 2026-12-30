"""Comprehensive tests for GEM CERN Deep Exposure & Hardware RTL Bitstream Engine."""
from __future__ import annotations

import json
from pathlib import Path

import cairo
import pytest

from caustic import cern_knowledge_pack as ckp
from caustic.gem_cern_deep_exposure import (
    CERN_DEEP_EXPOSURE_CONTRACT,
    CONSTITUTIONAL_INVARIANTS,
    FSYNC_BITS,
    LCB_FSM_STATES,
    audit_lcb_two_bit_silent_aliases,
    build_deep_exposure_bundle,
    build_layer_cake_curve,
    build_multi_crossing_persistence,
    evaluate_bipartite_nmk_eq7,
    evaluate_kloster_jensen_disagreement_thm15,
    evaluate_layer_trajectory_eq3,
    export_deep_exposure_showcase,
    render_deep_exposure_cairo,
    trace_lcb_rtl_bitstream,
)
from caustic.gem_cern_hci_engine import build_helios_twin_frame
from caustic.gem_formats.metafile import decode_gem_metafile
from caustic.gem_formats.pt2_compiler import parse_pt2_ptp_manifest


def _assert_sealed_and_constitutional(doc: dict) -> None:
    assert doc["contract"] == CERN_DEEP_EXPOSURE_CONTRACT
    assert isinstance(doc["receipt_sha384"], str)
    assert len(doc["receipt_sha384"]) == 96
    assert doc["constitutional"] == CONSTITUTIONAL_INVARIANTS
    assert doc["constitutional"]["advisory_only"] is True
    assert doc["constitutional"]["clinical_action_authorized"] is False
    assert doc["constitutional"]["cure_claim"] is False
    assert doc["constitutional"]["wet_lab_validation_required"] is True
    assert doc["constitutional"]["sentience_claimed"] is False
    assert doc["constitutional"]["zoe_clone_claimed"] is False
    assert doc["constitutional"]["l5_agi_qualified"] is False
    serialized = json.dumps(doc, ensure_ascii=False)
    assert "\u2014" not in serialized


def test_source_hygiene_zero_gtk_zero_em_dash_zero_hardcoded_user_path() -> None:
    src_path = Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_cern_deep_exposure.py"
    text = src_path.read_text(encoding="utf-8")
    assert "\u2014" not in text
    assert "/home/cowboy" not in text
    assert "import gi" not in text
    assert "from gi" not in text
    assert "Gtk" not in text


def test_eq3_layer_trajectory_8_rings_and_fault_response() -> None:
    frame = build_helios_twin_frame(index=177, seed=20261106, field_t=2.0)
    res1 = evaluate_layer_trajectory_eq3(frame)
    res2 = evaluate_layer_trajectory_eq3(frame.to_dict())
    _assert_sealed_and_constitutional(res1)
    assert res1["receipt_sha384"] == res2["receipt_sha384"]
    assert res1["num_layers"] == 8
    assert res1["hidden_dim"] == 4
    assert len(res1["layers"]) == 8
    assert len(res1["layer_vectors"]) == 8
    assert len(res1["cumulative_trajectory"]) == 8
    assert len(res1["layer_l2_norms"]) == 8
    assert len(res1["step_cosine_alignment"]) == 8
    assert len(res1["layer_coherence_to_final"]) == 8
    assert res1["final_layer_norm"] > 0.0
    assert abs(res1["layer_coherence_to_final"][-1] - 1.0) < 1e-6

    for ly in res1["layers"]:
        assert -1.0 <= ly["step_cosine_alignment"] <= 1.0
        assert 0.0 <= ly["coherence_to_final"] <= 1.0
        if ly["layer_l2_norm"] > 0.0:
            u_norm = sum(x * x for x in ly["normalized_vector_4d"]) ** 0.5
            assert abs(u_norm - 1.0) < 1e-5

    # Also accepts raw helios_generate_event dict
    ev = ckp.helios_generate_event({"seed": 20261106, "field_t": 2.0}, crossing=177)
    res_ev = evaluate_layer_trajectory_eq3(ev)
    _assert_sealed_and_constitutional(res_ev)
    assert res_ev["total_hits"] == ev["detector"]["hit_count"]

    # Inject a HALT alert at L5 and confirm detection & signed alignment shift
    fault_dict = frame.to_dict()
    fault_dict["layers"][4]["status"] = "HALT"
    res_fault = evaluate_layer_trajectory_eq3(fault_dict)
    assert res_fault["halt_layers"] == ["L5"]
    assert res_fault["layers"][4]["alert_indicator"] == -1.0
    assert res_fault["step_cosine_alignment"][4] < res1["step_cosine_alignment"][4]


def test_eq7_bipartite_nmk_mcp_parity_boundary_modes_and_conflict_alert() -> None:
    # Exact parity against live zoe-metacognition_meta::meta_behavioral_tomography on HEL-013528F2-000177
    hci_frame = build_helios_twin_frame(index=177, seed=20261106, field_t=2.0)
    hci_pts = {f"{t.track_id}_{t.category}": float(t.pt_gev or 0.0) for t in hci_frame.tracks}
    nmk_hci = evaluate_bipartite_nmk_eq7(hci_pts, tau=0.12, t_diff=0.25, reg_s=0.05, boundary_mode="neumann")
    _assert_sealed_and_constitutional(nmk_hci)

    assert abs(nmk_hci["nmk_scalar"] - 1.542186) < 1e-5
    assert abs(nmk_hci["nmk_t0"] - 2.388181) < 1e-5
    assert abs(nmk_hci["nmk_t1"] - 0.653860) < 1e-5
    assert abs(nmk_hci["reduced_operator_frobenius"] - 0.75221965) < 1e-5
    assert nmk_hci["conflict_alert"] is True
    assert nmk_hci["scanner_state"] == "CONFLICT_ALERT"
    assert nmk_hci["diffusion_monotone_nonincreasing"] is True
    assert nmk_hci["nmk_t0"] >= nmk_hci["nmk_scalar"] >= nmk_hci["nmk_t1"]
    assert nmk_hci["max_pinv_idempotence_err"] < 1e-10
    assert nmk_hci["max_heat_eigenvalue"] <= 1.0 + 1e-7
    assert nmk_hci["spectral_gap"] > 0.0
    assert nmk_hci["rival_coupling_strength"] > 0.0
    assert len(nmk_hci["action_vectors"]) == nmk_hci["dim_main"]
    assert len(nmk_hci["reduced_option_density"]) == nmk_hci["dim_main"]

    # Exact parity on CKP HEL-013528F2-000177
    ckp_ev = ckp.helios_generate_event({"seed": 20261106, "field_t": 2.0}, crossing=177)
    ckp_pts = {f"{p['id']}_{p['type']}": float(p["pt_gev"]) for p in ckp_ev["particles"]}
    nmk_ckp = evaluate_bipartite_nmk_eq7(ckp_pts, tau=0.12, t_diff=0.25, reg_s=0.05, boundary_mode="neumann")
    assert abs(nmk_ckp["nmk_scalar"] - 1.697867) < 1e-5
    assert nmk_ckp["conflict_alert"] is True

    # Dirichlet boundary condition strictly differs from Neumann under filtration
    nmk_dir = evaluate_bipartite_nmk_eq7(hci_pts, tau=0.12, t_diff=0.25, reg_s=0.05, boundary_mode="dirichlet")
    _assert_sealed_and_constitutional(nmk_dir)
    assert nmk_dir["boundary_mode"] == "dirichlet"
    assert nmk_dir["nmk_scalar"] != nmk_hci["nmk_scalar"]
    assert nmk_dir["diffusion_monotone_nonincreasing"] is True

    # Sharp singleton -> no conflict alert
    sharp = evaluate_bipartite_nmk_eq7({"winner": 0.93, "alt1": 0.04, "alt2": 0.03}, tau=0.12)
    assert sharp["conflict_alert"] is False
    assert sharp["scanner_state"] == "ANSWER"

    # Diffuse 8-way tie -> ABSTAIN, not 2-rival conflict alert
    diffuse = evaluate_bipartite_nmk_eq7([0.125] * 8, tau=0.12)
    assert diffuse["conflict_alert"] is False
    assert diffuse["scanner_state"] == "ABSTAIN"


def test_theorem15_kloster_jensen_disagreement_exact_identity_and_mcp_parity() -> None:
    # Exact parity against zoe-metacognition_meta::meta_evaluate_consensus
    res = evaluate_kloster_jensen_disagreement_thm15(
        [[0.6, 0.3, 0.1], [0.2, 0.5, 0.3], [0.1, 0.2, 0.7]],
        labels=["L1_L4", "L5_L8", "peer"],
        tau=0.12,
    )
    _assert_sealed_and_constitutional(res)
    assert abs(res["d_k"] - 0.124444444444) < 1e-11
    assert abs(res["d_k_l2_rhs"] - 0.124444444444) < 1e-11
    assert abs(res["mean_m2"] - 0.46) < 1e-12
    assert abs(res["consensus_m2"] - 0.335555555556) < 1e-11
    assert res["identity_abs_error"] < 1e-12
    assert res["theorem15_exact"] is True
    assert res["consensus_a_tau"] == 3
    assert res["high_disagreement"] is True

    # Exact 3-lane TMR 2-vs-1 split: D_3 == 4/9
    tmr = evaluate_kloster_jensen_disagreement_thm15([[1.0, 0.0], [1.0, 0.0], [0.0, 1.0]], tau=0.12)
    assert abs(tmr["d_k"] - (4.0 / 9.0)) < 1e-12
    assert tmr["identity_abs_error"] < 1e-12

    # Identical distributions -> D_K == 0
    zero = evaluate_kloster_jensen_disagreement_thm15([[0.7, 0.3], [0.7, 0.3]], weights=[0.25, 0.75], tau=0.12)
    assert zero["d_k"] == 0.0
    assert zero["identity_abs_error"] < 1e-12

    # Mapping distributions with union of keys
    mapped = evaluate_kloster_jensen_disagreement_thm15(
        [{"a": 3.0, "b": 1.0}, {"b": 2.0, "c": 2.0}],
        labels=["rev_2016", "rev_felix"],
        tau=0.12,
    )
    assert mapped["dim"] == 3
    assert mapped["identity_abs_error"] < 1e-12
    assert mapped["d_k"] > 0.0


@pytest.mark.parametrize("revision", ["2016", "felix"])
def test_audit_lcb_two_bit_silent_aliases_exact_numbers(revision: str) -> None:
    audit = audit_lcb_two_bit_silent_aliases(revision=revision)
    _assert_sealed_and_constitutional(audit)

    assert audit["revision"] == revision
    assert audit["valid_symbols_total"] == 68
    assert audit["data_symbols"] == 64
    assert audit["control_symbols"] == 4
    assert audit["one_bit_flips_total"] == 544
    assert audit["one_bit_flips_caught"] == 544
    assert audit["one_bit_catch_rate"] == 1.0
    assert audit["two_bit_flips_total"] == 1904
    assert audit["two_bit_weight4_preserving"] == 1088
    assert audit["two_bit_silent_aliases"] == 1056
    assert audit["two_bit_caught_by_unused_w4"] == 32
    assert audit["two_bit_caught_by_weight_change"] == 816
    assert abs(audit["silent_alias_rate_of_weight4"] - (1056.0 / 1088.0)) < 1e-5
    assert abs(audit["silent_alias_rate_of_all_two_bit"] - (1056.0 / 1904.0)) < 1e-5

    assert audit["breakdown"] == {
        "data_to_data": 936,
        "data_to_control": 58,
        "control_to_data": 58,
        "control_to_control": 4,
    }
    assert sum(audit["breakdown"].values()) == 1056
    assert audit["unused_weight4_bytes"] == ["0x0F", "0xF0"]
    assert audit["unused_weight4_ints"] == [0x0F, 0xF0]

    cc = audit["control_to_control_pairs"]
    assert len(cc) == 4
    for pair in cc:
        assert pair["bit_indices"] == [1, 4]
        assert pair["xor_mask_hex"] == "0x12"

    cc_tuples = {(p["source_label"], p["source_hex"], p["target_label"], p["target_hex"]) for p in cc}
    if revision == "2016":
        assert cc_tuples == {
            ("K0", "0x47", "K1", "0x55"),
            ("K1", "0x55", "K0", "0x47"),
            ("K2", "0x78", "K3", "0x6A"),
            ("K3", "0x6A", "K2", "0x78"),
        }
    else:
        assert cc_tuples == {
            ("K0", "0x78", "K3", "0x6A"),
            ("K3", "0x6A", "K0", "0x78"),
            ("K1", "0x55", "K2", "0x47"),
            ("K2", "0x47", "K1", "0x55"),
        }

    per_bit = audit["per_bit_vulnerability"]
    assert len(per_bit) == 8
    for idx, bstat in enumerate(per_bit):
        assert bstat["bit_index"] == idx
        assert bstat["two_bit_pairs_tested"] == 476
        assert 0.0 < bstat["silent_alias_rate"] < 1.0


def test_trace_lcb_rtl_bitstream_fsm_transitions_heatmap_and_k3_witness() -> None:
    # Exercise ALL 8 states: Nibble0, Symbol0, WaitK1, WaitTag, WaitCmd, K2WaitSymbol1, K3WaitSymbol1, UnlockedOrError
    pairs = [
        (ckp.encode_lcb(0, True, "2016"), ckp.encode_lcb(1, True, "2016")),    # F0: K0 K1 (Idle -> WaitK1)
        (ckp.encode_lcb(0x02, False, "2016"), ckp.encode_lcb(0x2A, False, "2016")),  # F1: L0A -> WaitTag
        (ckp.encode_lcb(0x21, False, "2016"), ckp.encode_lcb(0x15, False, "2016")),  # F2: BCR -> WaitTag
        (ckp.encode_lcb(0x00, False, "2016"), ckp.encode_lcb(0x12, False, "2016")),  # F3: Reg/Cmd -> WaitCmd (cbus_valid)
        (ckp.encode_lcb(2, True, "2016"), ckp.encode_lcb(0x05, False, "2016")),      # F4: K2 -> K2WaitSymbol1
        (ckp.encode_lcb(3, True, "2016"), ckp.encode_lcb(0x01, False, "2016")),      # F5: K3 cmd_done -> K3WaitSymbol1 (k3_go)
        (ckp.encode_lcb(1, True, "2016"), ckp.encode_lcb(0, True, "2016")),          # F6: K1 K0 -> UnlockedOrError!
        (0x79, ckp.encode_lcb(0x05, False, "2016")),                                 # F7: 1-bit SEU 0x79 -> dec_err -> UnlockedOrError
    ]

    trace = trace_lcb_rtl_bitstream(pairs, revision="2016", hcc_id=5, asic="ABC")
    _assert_sealed_and_constitutional(trace)
    assert trace["frame_count"] == 8
    assert trace["cycle_count"] == 32
    assert trace["cycle_period_ns"] == 25
    assert trace["frame_period_ns"] == 100
    assert set(LCB_FSM_STATES).issubset(set(trace["states_visited"]))

    cycles = trace["cycles"]
    # Verify MSB-first 4-bit par4 serialization and 40 MHz timing
    for idx, cyc in enumerate(cycles):
        assert cyc["time_ns"] == idx * 25
        assert cyc["frame_sync"] == FSYNC_BITS[idx % 4]
    # Frame 0 is (0x47, 0x55) -> nibbles 4, 7, 5, 5
    assert [cycles[i]["par4_hex"] for i in range(4)] == ["4", "7", "5", "5"]
    assert cycles[1]["symbol_in"] == 0x47
    assert cycles[3]["symbol_in"] == 0x55
    assert [cycles[i]["nstate"] for i in range(4)] == ["Symbol0", "WaitK1", "WaitK1", "Nibble0"]

    # Frame 1 L0A pulse, Frame 2 BCR pulse, Frame 3 cbus_valid, Frame 5 k3_go
    assert cycles[5]["l0a_pulse"] is True
    assert cycles[9]["bcr_pulse"] is True
    assert cycles[15]["cbus_valid"] is True
    assert cycles[23]["k3_go"] is True

    # Frame 6: K1 K0 -> strict transition to UnlockedOrError on Symbol0!
    f6 = cycles[24:28]
    assert f6[1]["state"] == "Symbol0"
    assert f6[1]["frame_err"] is True
    assert f6[1]["nstate"] == "UnlockedOrError"
    assert f6[2]["state"] == "UnlockedOrError"
    assert f6[3]["state"] == "UnlockedOrError"
    assert f6[3]["frame_err"] is True

    # Frame 7: 0x79 invalid weight-5 symbol -> dec_err=True -> UnlockedOrError
    f7 = cycles[28:32]
    assert f7[1]["dec_err"] is True
    assert f7[1]["nstate"] == "UnlockedOrError"
    assert trace["final_state"] == "UnlockedOrError"

    # Per-symbol, per-bit (8x2) fault heatmap
    hmap = trace["bit_fault_heatmap"]
    assert len(hmap) == 8
    k0_sym = hmap[0]["symbols"][0]
    assert k0_sym["hex"] == "47"
    assert len(k0_sym["bits_msb_to_lsb"]) == 8
    assert all(b["one_bit_catch_rate"] == 1.0 for b in k0_sym["bits_msb_to_lsb"])
    by_bit = {b["bit_index"]: b for b in k0_sym["bits_msb_to_lsb"]}
    assert by_bit[1]["worst_case_control_crossover"] is True
    assert by_bit[4]["worst_case_control_crossover"] is True
    assert any("K1(0x55" in t for t in by_bit[1]["control_crossover_targets"])

    # Exact prc_k3 4-BC-slot witness (00, 01, 10, 11)
    k3w = trace["prc_k3_witness"]
    assert k3w["bug_signal"] == "k3_in_progress"
    assert k3w["orig_2016_delivered_count"] == 1
    assert k3w["orig_2016_delivery_rate"] == 0.25
    assert k3w["patched_delivered_count"] == 4
    assert k3w["patched_delivery_rate"] == 1.0
    assert [s["bc_bits"] for s in k3w["slots"]] == ["00", "01", "10", "11"]
    assert [s["orig_2016_delivered"] for s in k3w["slots"]] == [True, False, False, False]
    assert [s["patched_delivered"] for s in k3w["slots"]] == [True, True, True, True]


def test_layer_cake_curve_fubini_exact_and_fepia_bars() -> None:
    weights = {"P07_pion": 58.116306, "P05_electron": 35.675248, "P00_photon": 18.651589, "P04_electron": 17.959766}
    cake = build_layer_cake_curve(weights, tau=0.12, bandpass_lo=0.02, bandpass_hi=0.35)
    _assert_sealed_and_constitutional(cake)

    assert cake["fubini_exact"] is True
    assert cake["max_fubini_error"] < 1e-12
    assert abs(cake["regions"]["conservation"]["integral"] - 1.0) < 1e-12
    assert cake["step_points"][0]["t"] == 0.0
    assert cake["step_points"][-1]["t"] == 1.0
    assert cake["step_points"][-1]["a_t"] == 0.0
    assert len(cake["fepia_bars"]) == 4
    for bar in cake["fepia_bars"]:
        assert abs(bar["flip_radius_tv"] - abs(bar["probability"] - 0.12)) < 1e-7
    assert cake["fepia_nearest_flip_tv"] == min(b["flip_radius_tv"] for b in cake["fepia_bars"])


def test_multi_crossing_persistence_8x32_and_stability() -> None:
    pers = build_multi_crossing_persistence(
        mode="helios_twin",
        seed=20261106,
        field_t=2.0,
        crossings=16,
        start_index=162,
    )
    _assert_sealed_and_constitutional(pers)
    assert pers["crossings"] == 16
    assert pers["polar_shape"] == [8, 32]
    assert len(pers["polar_persistence_matrix"]) == 8
    assert all(len(row) == 32 for row in pers["polar_persistence_matrix"])
    mat_sum = sum(sum(row) for row in pers["polar_persistence_matrix"])
    assert mat_sum == sum(pers["layer_hit_counts"]) == pers["total_hits"] > 0
    assert len(pers["flint_link_histogram"]["mean_load"]) == 24
    assert len(pers["stability"]["delta_a_tau_series"]) == 15
    assert pers["stability"]["thm15_max_identity_abs_error"] < 1e-12
    assert 0.0 <= pers["stability"]["stability_index"] <= 1.0


def test_unified_bundle_cairo_vdi_and_pt2_showcase_export(tmp_path: Path) -> None:
    bundle = build_deep_exposure_bundle(
        mode="helios_twin",
        index=177,
        seed=20261106,
        field_t=2.0,
        crossings=16,
        lcb_revision="felix",
        asic="ABC",
    )
    _assert_sealed_and_constitutional(bundle)
    assert bundle["frame_id"] == "HEL-013528F2-000177"
    assert bundle["layer1"]["eq7_bipartite_nmk"]["conflict_alert"] is True
    assert bundle["layer1"]["thm15_cross_layer_dk"]["theorem15_exact"] is True
    assert bundle["layer1"]["thm15_cross_revision_dk"]["theorem15_exact"] is True
    assert bundle["layer1"]["thm15_cross_revision_dk"]["d_k"] > 0.0
    assert bundle["layer1"]["lcb_two_bit_alias_audit"]["two_bit_silent_aliases"] == 1056

    # Compact PyCairo smoke check
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 640, 420)
    c_meta = render_deep_exposure_cairo(bundle, cairo.Context(surf), 640, 420, compact=True)
    _assert_sealed_and_constitutional(c_meta)
    assert c_meta["ok"] is True

    # Full multi-backend export (PyCairo PNG/PDF + C99 VDI 4 drivers & bit-exact replay + 4-slide PT 2.0)
    out_dir = tmp_path / "showcase"
    dos_pt = tmp_path / "dos_pt"
    dos_pt.mkdir()
    exp = export_deep_exposure_showcase(bundle, out_dir, sync_pt2_dos_dir=dos_pt)
    _assert_sealed_and_constitutional(exp)
    assert exp["ok"] is True

    arts = exp["artifacts"]
    png_bytes = Path(arts["cairo_png"]).read_bytes()
    pdf_bytes = Path(arts["cairo_pdf"]).read_bytes()
    assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    assert pdf_bytes.startswith(b"%PDF-")

    # C99 GEM VDI 3.1 + bit-exact .GEM replay check
    assert exp["vdi_verification"]["meta_replay_bit_exact"] is True
    assert Path(arts["vdi_png"]).read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert Path(arts["vdi_mono1_png"]).read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    gem_bytes = Path(arts["vdi_gem"]).read_bytes()
    assert gem_bytes[:2] == b"\xff\xff"
    svg_text = Path(arts["vdi_svg"]).read_text(encoding="utf-8")
    assert "<svg" in svg_text and "\u2014" not in svg_text

    # Authentic 1990 PT 2.0 4-slide deck (EXPOXRAY.PTP + VISUAL01..04.PTS)
    pt2v = exp["pt2_verification"]
    assert pt2v["ptp_filename"] == "EXPOXRAY.PTP"
    assert pt2v["slide_count"] == 4
    assert pt2v["trailing_bytes"] == 0
    assert pt2v["ptp_ok"] is True
    assert pt2v["slide01_replay_records"] > 10

    ptp_parsed = parse_pt2_ptp_manifest(Path(arts["pt2_ptp"]).read_bytes())
    assert len(ptp_parsed["slides"]) == 4
    assert len(arts["pt2_slides"]) == 4
    for spath in arts["pt2_slides"]:
        dec = decode_gem_metafile(Path(spath).read_bytes())
        assert dec["version"] == 400
        assert dec["eof_marker"] is True
        assert dec["truncated"] is False

    # Verify optional DOSBox C:\PT\ sync
    assert exp["dos_sync"] is not None
    assert (dos_pt / "EXPOXRAY.PTP").is_file()
    for idx in range(1, 5):
        assert (dos_pt / "EXPOXRAY" / f"VISUAL{idx:02d}.PTS").is_file()
