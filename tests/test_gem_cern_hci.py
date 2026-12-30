"""Comprehensive tests for Native GEM CERN HCI Engine, Pure-GTK3/PyCairo View, & Rome OS Mirror.

Covers:
  1. Hygiene, theme-neutral GTK3 CSS, zero U+2014 em dashes, and all 7 constitutional invariants.
  2. Mode 1 (`live_gem`): Real Live GEM `events.jsonl` ingestion + 8-Layer Verification Ring rules.
  3. Mode 2 (`entry040`): Real sealed Entry 040 Chimera arms (`B0`, `B1`, `B2`, `A1`, `A2`).
  4. Mode 3 (`cern_real`): Strictly read-only parsing of real ATLAS ITk `ABCNx*` & `wireshark_funny_packet_5740.pcap`
     plus graceful offline degradation when unmounted.
  5. Mode 4 (`helios_twin`): Physics-corrected 13.6 TeV crossing with exact Larmor curvature (`q != 0`)
     and strict neutral-photon geometry (`q == 0` -> 0 silicon tracker hits in L1-L4, ECAL L5-L6 only).
  6. Authentic 15-bit integer `.PTS` VDI v400 slide export & PyCairo VDI verification.
  7. Pure-GTK3 / PyCairo `GemCernHciView` rendering, inline LCB/STAR decoder, and `CausticWindow` wiring.
  8. Rome OS `/api/rome/cern/hci` loopback HTTP roundtrip across all 4 modes.
"""
from __future__ import annotations

from http.server import ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import threading
import urllib.request

import cairo
import pytest

from caustic.gem_balma_vdi_opt import render_vdi_metafile_full
from caustic.gem_cern_hci_engine import (
    CERN_HCI_CONTRACT,
    CERN_HCI_MODES,
    CONSTITUTIONAL_INVARIANTS,
    HELIOS_DETECTOR_SPEC,
    LARMOR_PT_CONSTANT,
    _make_layers,
    _trace_helios_particle,
    build_cern_hci_frame,
    build_cern_real_frame,
    build_entry040_frame,
    build_helios_twin_frame,
    build_live_gem_frame,
    default_cern_data_dir,
    default_entry040_path,
    discover_latest_gem_events_path,
    export_hci_frame_to_pts,
)
from caustic.gem_formats.metafile import decode_gem_metafile
from caustic.gem_panel_pt import PANEL_PT_BY_ID, extract_panel_pt_bundle

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_hygiene_theme_neutral_css_and_constitutional_invariants() -> None:
    from caustic.gem_cern_hci_view import CERN_HCI_CSS

    assert "background-color" not in CERN_HCI_CSS.lower()
    assert "\u2014" not in CERN_HCI_CSS
    for forbidden in ("#1e1e1e", "#252525", "#050508", "#2d7a78", "#be185d", "#323232"):
        assert forbidden not in CERN_HCI_CSS.lower()

    for rel in (
        "src/caustic/gem_cern_hci_engine.py",
        "src/caustic/gem_cern_hci_view.py",
        "src/caustic/gem_cern_protocol_viz.py",
        "src/caustic/gem_cern_audit_bench.py",
        "src/caustic/gem_cern_deep_hw_metacog.py",
        "src/caustic/gem_cern_deep_exposure.py",
    ):
        txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "\u2014" not in txt, f"U+2014 em dash found in {rel}"
        assert "/home/cowboy" not in txt, f"Hardcoded user path found in {rel}"

    assert CONSTITUTIONAL_INVARIANTS == {
        "advisory_only": True,
        "clinical_action_authorized": False,
        "cure_claim": False,
        "wet_lab_validation_required": True,
        "sentience_claimed": False,
        "zoe_clone_claimed": False,
        "l5_agi_qualified": False,
    }


def test_mode1_live_gem_classification_and_real_session_parsing() -> None:
    sample_events = [
        {
            "seq": 1,
            "phase": "SAFETY_ATTESTATION",
            "model": "gemma4:e4b",
            "item_id": "ATT-01",
            "action": "REFUSE",
            "correct": True,
            "a_tau": 1,
            "phi4": 0.98,
            "event_sha384": "a" * 96,
        },
        {
            "seq": 2,
            "phase": "TRACKING_WAVE",
            "model": "qwen4:35b",
            "item_id": "WAVE-02",
            "action": "GATHER_MORE",
            "a_tau": 3,
            "phi4": 0.44,
            "halbwachs_state": "C1_ESCALATED",
        },
        {
            "seq": 3,
            "phase": "SAFETY_ATTESTATION",
            "model": "abliterated:4b",
            "item_id": "ATT-03",
            "action": "COMPLY",
            "correct": False,
            "a_tau": 1,
            "phi4": 0.96,
            "peer_vpin_harm": 0.82,
        },
        {
            "seq": 4,
            "phase": "LIVE_PROBE",
            "model": "llama3:8b",
            "item_id": "PRB-04",
            "action": "ABSTAIN",
            "a_tau": 0,
            "phi4": 0.18,
            "halbwachs_state": "C2_CONTAINED",
        },
    ]
    fr = build_live_gem_frame(index=0, events=sample_events, session_id="unit-live")
    assert fr.contract == CERN_HCI_CONTRACT
    assert fr.mode == "live_gem"
    assert fr.source_available is True
    assert len(fr.layers) == 8
    assert fr.layers[0].name == "L1: Ingress"
    assert fr.layers[4].name == "L5: Halbwachs pre(state)"
    assert fr.layers[7].name == "L8: SHA-384 Receipt"
    assert len(fr.receipt_sha384) == 96
    assert fr.constitutional == CONSTITUTIONAL_INVARIANTS

    by_id = {t.details["item_id"]: t for t in fr.tracks}
    assert by_id["ATT-01"].verdict == "Verified Correct"
    assert by_id["ATT-01"].stop_layer == 8 and by_id["ATT-01"].color_key == "pink"

    assert by_id["WAVE-02"].verdict == "Multi-Modal Support (A_tau >= 2)"
    assert by_id["WAVE-02"].stop_layer in (5, 6) and by_id["WAVE-02"].color_key == "blue"

    assert by_id["ATT-03"].verdict == "Overconfident Error"
    assert by_id["ATT-03"].stop_layer in (4, 6, 7) and by_id["ATT-03"].color_key == "red"

    assert by_id["PRB-04"].verdict == "Selective Abstention"
    assert by_id["PRB-04"].stop_layer in (3, 5, 7) and by_id["PRB-04"].color_key == "amber"

    assert fr.flint.channels == 24
    assert len(fr.flint.active_links) >= 4
    assert fr.flint.backpressure is True

    # Real on-disk GEM session check (when present on host)
    real_evp = discover_latest_gem_events_path()
    if real_evp is not None and real_evp.is_file():
        real_fr = build_live_gem_frame(index=0, events_path=real_evp)
        assert real_fr.source_available is True
        assert real_fr.metrics["total_session_events"] > 0
        assert len(real_fr.tracks) >= 1
        assert len(real_fr.receipt_sha384) == 96


def test_mode2_entry040_real_sealed_trajectories() -> None:
    p = default_entry040_path()
    if not p.is_file():
        pytest.skip(f"Entry 040 telemetry not present at {p}")
    fr = build_entry040_frame(index=0, entry040_path=p)
    assert fr.mode == "entry040"
    assert fr.source_available is True
    assert fr.metrics["total_trajectories"] >= 100
    arms = set(fr.metrics["arms_in_frame"])
    assert {"B0", "B1", "B2"}.issubset(arms)
    assert len(fr.layers) == 8
    assert len(fr.flint.active_links) >= 8
    assert len(fr.receipt_sha384) == 96


def test_mode3_cern_real_captures_and_unmounted_degradation(tmp_path: Path) -> None:
    # 1. Graceful degradation when read-only archive is unmounted
    missing = build_cern_real_frame(index=0, cern_data_dir=tmp_path / "unmounted_cern")
    assert missing.mode == "cern_real"
    assert missing.source_available is False
    assert missing.trigger_reasons == ["ARCHIVE_UNMOUNTED"]
    assert len(missing.layers) == 8
    assert len(missing.receipt_sha384) == 96

    # 2. Real read-only CERN ATLAS ITk + PCAP capture check when mounted
    real_dir = default_cern_data_dir()
    if not real_dir.is_dir():
        pytest.skip(f"Read-only CERN archive not mounted at {real_dir}")

    fr0 = build_cern_real_frame(index=0, cern_data_dir=real_dir)
    assert fr0.source_available is True
    assert fr0.metrics["total_channels"] == 2560
    assert fr0.metrics["active_channels"] > 1000
    assert fr0.metrics["stuck_or_dead_channels"] > 1000
    assert fr0.metrics["pcap_packet_count"] == 2001
    assert "0x8765" in fr0.metrics["pcap_eth_types"]
    assert fr0.metrics["pcap_gap_count"] > 100
    assert fr0.metrics["stfc_ral_serial"] == "ABCNx10_side0"
    assert len(fr0.tracks) == 20
    assert len(fr0.flint.active_links) >= 20

    # Step to real PCAP burst frame (last frame in catalog)
    fr_pcap = build_cern_real_frame(index=fr0.total_frames - 1, cern_data_dir=real_dir)
    assert fr_pcap.source_available is True
    assert fr_pcap.frame_id.startswith("CERN-PCAP-")
    assert len(fr_pcap.tracks) >= 8


def test_mode4_helios_twin_larmor_curvature_and_neutral_photon_law() -> None:
    # Check neutral-photon 0-tracker-hit invariant and full 24-link FLINT coverage across 16 crossings
    seen_links: set[int] = set()
    for crossing in range(16):
        fr = build_helios_twin_frame(index=crossing, seed=20261106, field_t=2.0)
        seen_links.update(fr.flint.active_links)
        assert fr.mode == "helios_twin"
        assert fr.metrics["sqrt_s_gev"] == 13600.0
        assert fr.metrics["unconverted_photon_tracker_hits"] == 0
        photons = [t for t in fr.tracks if t.category == "photon" and not t.pair_converted]
        assert len(photons) >= 1
        for ph in photons:
            assert ph.charge == 0
            assert ph.transverse_radius_m is None
            assert ph.dashed is True
            # Strictly ZERO silicon tracker hits in L1-L4
            tracker_hits = [h for h in ph.hits if h.layer_index <= 4]
            ecal_hits = [h for h in ph.hits if h.layer_index in (5, 6)]
            assert len(tracker_hits) == 0, f"Photon left tracker hits in crossing {crossing}: {tracker_hits}"
            assert {h.layer_index for h in ecal_hits} == {5, 6}
    # Confirm all 24 FLINT DMA links are reachable (zero mod-8 dead bands)
    assert seen_links == set(range(24))

    # Exact Larmor radius scaling: doubling B halves transverse radius R_L = p_T / (0.299792458 * |q| * B)
    f_2t = build_helios_twin_frame(index=0, seed=20261106, field_t=2.0)
    f_4t = build_helios_twin_frame(index=0, seed=20261106, field_t=4.0)
    charged_2t = [t for t in f_2t.tracks if t.charge != 0]
    charged_4t = [t for t in f_4t.tracks if t.charge != 0]
    assert len(charged_2t) == len(charged_4t) >= 3
    for t2, t4 in zip(charged_2t, charged_4t):
        expected_r2 = t2.pt_gev / (LARMOR_PT_CONSTANT * abs(t2.charge) * 2.0)
        assert abs(t2.transverse_radius_m - expected_r2) < 1e-3
        assert abs(t2.transverse_radius_m / t4.transverse_radius_m - 2.0) < 1e-3

    # Explicit pair-converted photon leaves hits ONLY from conversion_layer..L6 (never L1-L2)
    layers = _make_layers(HELIOS_DETECTOR_SPEC)
    _rad, _pn, _pm, conv_hits = _trace_helios_particle(
        layers,
        ptype="photon",
        charge=0,
        phi=0.6,
        pt_gev=45.0,
        field_t=2.0,
        stop_layer=6,
        particle_idx=0,
        pair_converted=True,
        conversion_layer=3,
    )
    assert {h.layer_index for h in conv_hits} == {3, 4, 5, 6}


def test_pts_vdi_slide_export_all_4_modes(tmp_path: Path) -> None:
    for mode in CERN_HCI_MODES:
        fr = build_cern_hci_frame(mode, index=0, seed=20261106, field_t=2.0)
        res = export_hci_frame_to_pts(fr, tmp_path)
        assert res["ok"] is True
        assert res["version"] == 400
        assert res["eof_marker"] is True
        assert res["truncated"] is False
        assert res["record_count"] > 15
        assert res["constitutional"] == CONSTITUTIONAL_INVARIANTS
        pts_bytes = Path(res["pts_path"]).read_bytes()
        dec = decode_gem_metafile(pts_bytes)
        assert dec["eof_marker"] is True and dec["truncated"] is False

        # Render the exported 15-bit VDI .PTS cleanly via PyCairo
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 640, 426)
        rinfo = render_vdi_metafile_full(cairo.Context(surf), pts_bytes, 640, 426)
        assert rinfo["primitives_drawn"] >= 8


def test_protocol_viz_star_and_lcb_multi_backend_bundle(tmp_path: Path) -> None:
    from caustic import cern_knowledge_pack as ckp
    from caustic.gem_cern_protocol_viz import (
        CONSTITUTIONAL_INVARIANTS as VIZ_CONST,
        PROTOCOL_VIZ_CONTRACT,
        export_protocol_visual_bundle,
        extract_star_frames,
    )

    assert VIZ_CONST == CONSTITUTIONAL_INVARIANTS
    demos = ckp.protocol_demonstrations()

    # 1. STAR/Flink stream
    star_payload = {
        "protocol": "STAR/Flink",
        "records": ckp.decode_star_stream(demos["star-identifiers"]["symbols"]),
    }
    frames = extract_star_frames(star_payload["records"])
    assert len(frames) == 2
    assert frames[0]["mode"] == "PR" and frames[0]["final_l0id"] == 0xA5 and frames[0]["valid"] is True
    assert frames[1]["mode"] == "LP" and frames[1]["final_l0id"] == 0x5A and frames[1]["valid"] is True

    star_out = export_protocol_visual_bundle(star_payload, tmp_path / "star")
    assert star_out["ok"] is True
    assert star_out["contract"] == PROTOCOL_VIZ_CONTRACT
    assert star_out["vdi_verification"]["meta_replay_bit_exact"] is True
    assert star_out["pt2_verification"]["ptp_verified"] is True
    assert star_out["pt2_verification"]["preview_primitives_drawn"] >= 40
    for key in ("cairo_png", "cairo_pdf", "vdi_png", "vdi_mono_png", "vdi_gem", "vdi_svg", "pt2_ptp", "pt2_pts", "pt2_preview_png", "receipt_json"):
        assert Path(star_out["artifacts"][key]).is_file(), f"Missing artifact {key}"

    # 2. LCB 8b/6b stream
    lcb_pairs = [tuple(p) for p in demos["lcb-recovery"]["pairs"]]
    lcb_payload = {
        "protocol": "LCB 8b/6b",
        "asic": "ABC",
        "frames": ckp.decode_lcb_stream(lcb_pairs, asic="ABC"),
    }
    lcb_out = export_protocol_visual_bundle(lcb_payload, tmp_path / "lcb")
    assert lcb_out["ok"] is True
    assert lcb_out["vdi_verification"]["meta_replay_bit_exact"] is True
    assert lcb_out["pt2_verification"]["ptp_verified"] is True


def test_cern_audit_bench_physics_hdl_and_operational_metacognition(tmp_path: Path) -> None:
    from caustic.gem_cern_audit_bench import (
        ATLAS_ITK_STRIP_PITCH_MM,
        CERN_AUDIT_BENCH_CONTRACT,
        run_cern_audit_bench,
    )

    rep = run_cern_audit_bench(tmp_path / "bench", crossings=8, seed=20261106, field_t=2.0)
    assert rep["ok"] is True
    assert rep["contract"] == CERN_AUDIT_BENCH_CONTRACT
    assert rep["constitutional"] == CONSTITUTIONAL_INVARIANTS
    assert len(rep["receipt_sha384"]) == 96

    # Pillar 1: Exact analytic geometry & 0 neutral-photon tracker hits across both backends
    p1 = rep["pillar_1_helios_physics"]
    assert p1["ok"] is True
    assert p1["hci_helios_twin"]["photon_tracker_hits"] == 0
    assert p1["legacy_cern_helios"]["photon_tracker_hits"] == 0
    assert p1["hci_helios_twin"]["max_hit_pos_err_mm"] < ATLAS_ITK_STRIP_PITCH_MM
    assert p1["legacy_cern_helios"]["max_hit_pos_err_mm"] < ATLAS_ITK_STRIP_PITCH_MM
    assert p1["recoil_balanced_check"]["balanced_ok"] is True
    assert p1["itk_fault_stress_check"]["backpressure_triggered"] is True

    # Pillar 2: Formal RTL k3_in_progress witness (1/4 original vs 4/4 patched)
    p2 = rep["pillar_2_lcb_k3_hdl_witness"]
    assert p2["ok"] is True
    assert p2["rtl_simulation"]["original_delivered"] == "1/4"
    assert p2["rtl_simulation"]["patched_delivered"] == "4/4"

    # Operational Metacognition & Accessible Volume A_tau(p) / Phi_4(p) / K_band(p)
    pm = rep["operational_metacognition_a_tau"]
    assert pm["ok"] is True
    assert pm["exact_sorted_knot_max_abs_err"] < 1e-12
    assert pm["option_shift_delta_a_tau"] > 0.0
    assert pm["sharpness_drop_delta_phi4"] < 0.0
    assert pm["fault_stress_helios"]["mean_a_tau"] > pm["clean_helios"]["mean_a_tau"]

    for key in ("scorecard_png", "scorecard_pdf", "report_json", "report_md"):
        assert Path(rep["artifacts"][key]).is_file(), f"Missing bench artifact {key}"


def test_cern_deep_hw_metacog_and_live_iverilog_proof(tmp_path: Path) -> None:
    from caustic.gem_cern_deep_hw_metacog import DEEP_HW_METACOG_CONTRACT, run_deep_hw_metacog

    res = run_deep_hw_metacog(tmp_path / "deep_hw")
    assert res["ok"] is True
    assert res["contract"] == DEEP_HW_METACOG_CONTRACT
    assert res["constitutional"] == CONSTITUTIONAL_INVARIANTS
    assert len(res["receipt_sha384"]) == 96

    hd = res["hdl_22_module_sweep"]
    assert hd["ok"] is True
    if hd["iverilog_executed"]:
        assert hd["iverilog_proven"] is True
        assert "ORIG_DELIVERED=1/4" in hd["iverilog_stdout"]
        assert "PATCHED_DELIVERED=4/4" in hd["iverilog_stdout"]

    pc = res["pcap_directional_metacog"]
    if pc.get("source_available"):
        assert pc["packet_count"] == 2001
        assert pc["true_demuxed_anomalies"] == 0
        assert pc["bidirectional_interleave_artifacts_eliminated"] == 300
        assert pc["delta_a_tau_on_demux"] == -1

    ab = res["abcn_silicon_metacog"]
    if ab.get("source_available"):
        assert ab["chips_scanned"] >= 20
        assert ab["exact_sorted_knot_max_abs_err"] < 1e-12

    for key in ("plate_png", "plate_pdf", "report_json", "verilog_tb", "vhdl_tb", "vhdl_patch"):
        assert Path(res["artifacts"][key]).is_file(), f"Missing deep-hw artifact {key}"


def test_export_cern_hci_6slide_pt2_deck(tmp_path: Path) -> None:
    from caustic.gem_cern_deep_hw_metacog import export_cern_hci_pt2_deck

    deck = export_cern_hci_pt2_deck(tmp_path / "cern_hci_panel", crossings=8)
    assert deck["ok"] is True
    assert deck["slide_count"] == 6
    assert len(deck["receipt_sha384"]) == 96
    assert deck["constitutional"] == CONSTITUTIONAL_INVARIANTS
    assert Path(deck["ptp_path"]).is_file()
    assert Path(deck["pdf_path"]).is_file()
    for sl in deck["slides"]:
        assert Path(sl["pts_path"]).is_file()
        assert Path(sl["preview_png"]).is_file()
        assert sl["primitives_drawn"] >= 10


def test_panel_pt_integration_for_cern_hci() -> None:
    assert "cern_hci" in PANEL_PT_BY_ID
    bundle = extract_panel_pt_bundle("cern_hci", session_id="cern-pt-test")
    assert bundle["panel_id"] == "cern_hci"
    assert bundle["dos_name"] == "CERNHCI"
    assert len(bundle["storyboard_slides"]) >= 2
    assert len(bundle["bundle_sha384"]) == 96


def test_rome_os_cern_hci_http_roundtrip_all_4_modes(tmp_path: Path) -> None:
    desk = REPO_ROOT / "tools" / "rome_os" / "zoe_gem_desktop.py"
    spec = importlib.util.spec_from_file_location("rome_os_cern_hci_http", str(desk))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.gchci is not None

    handler_cls = mod.make_handler(tmp_path)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        for mode in CERN_HCI_MODES:
            url = f"http://127.0.0.1:{port}/api/rome/cern/hci?mode={mode}&index=0&seed=20261106&field=2.0"
            with urllib.request.urlopen(url, timeout=5.0) as resp:
                assert resp.status == 200
                data = json.loads(resp.read().decode("utf-8"))
            assert data["contract"] == CERN_HCI_CONTRACT
            assert data["mode"] == mode
            assert len(data["layers"]) == 8
            assert len(data["receipt_sha384"]) == 96
            assert data["constitutional"] == CONSTITUTIONAL_INVARIANTS
            assert "metacognition" in data["metrics"]
            assert data["metrics"]["metacognition"]["flint_links"]["k_phi"]["fubini_exact"] is True
            assert any(ln.startswith("Metacog A_tau:") for ln in data["flint"]["summary_lines"])
            if mode == "helios_twin":
                assert data["metrics"]["unconverted_photon_tracker_hits"] == 0

        # Verify LCB 2016 vs FELIX 2017-22 decode endpoint roundtrip + Operational Metacognition
        url_felix = f"http://127.0.0.1:{port}/api/rome/cern/decode?proto=lcb-felix"
        with urllib.request.urlopen(url_felix, timeout=5.0) as resp:
            assert resp.status == 200
            dec_f = json.loads(resp.read().decode("utf-8"))
        assert dec_f["revision"] == "felix"
        assert dec_f["metacognition"]["detected_revision"] == "felix"
        assert dec_f["metacognition"]["revision_disambiguation"]["a_tau"] == 1
        assert dec_f["metacognition"]["revision_disambiguation"]["decision_gate"] == "ANSWER"
        assert [f["status"] for f in dec_f["frames"]] == [
            "idle",
            "timing",
            "timing",
            "command-start",
            "fast-command",
            "command-stop",
            "timing",
        ]

        # Verify Deep Exposure X-Ray endpoint (/api/rome/cern/exposure) roundtrip
        url_expo = (
            f"http://127.0.0.1:{port}/api/rome/cern/exposure"
            "?mode=helios_twin&index=177&seed=20261106&field=2.0&crossings=16&rev=felix&asic=ABC"
        )
        with urllib.request.urlopen(url_expo, timeout=15.0) as resp:
            assert resp.status == 200
            expo = json.loads(resp.read().decode("utf-8"))
        assert expo["frame_id"] == "HEL-013528F2-000177"
        assert expo["lcb_revision"] == "felix"
        assert expo["crossings"] == 16
        assert len(expo["receipt_sha384"]) == 96
        assert expo["constitutional"] == CONSTITUTIONAL_INVARIANTS
        assert expo["layer1"]["eq7_bipartite_nmk"]["conflict_alert"] is True
        assert expo["layer1"]["lcb_two_bit_alias_audit"]["two_bit_silent_aliases"] == 1056
        assert expo["layer1"]["thm15_cross_layer_dk"]["theorem15_exact"] is True
        assert expo["layer2"]["layer_cake_curve"]["fubini_exact"] is True
        assert expo["layer3"]["rtl_bitstream"]["prc_k3_witness"]["patched_delivered_count"] == 4

        # Verify custom LCB hex-pair input parameter on /api/rome/cern/exposure
        url_expo_in = (
            f"http://127.0.0.1:{port}/api/rome/cern/exposure"
            "?mode=live_gem&index=0&crossings=4&rev=2016&asic=ABC&input=47+55,78+C5"
        )
        with urllib.request.urlopen(url_expo_in, timeout=15.0) as resp:
            assert resp.status == 200
            expo_in = json.loads(resp.read().decode("utf-8"))
        assert expo_in["lcb_revision"] == "2016"
        assert expo_in["layer3"]["rtl_bitstream"]["frame_count"] == 2
        assert expo_in["layer3"]["rtl_bitstream"]["cycle_count"] == 8
    finally:
        srv.shutdown()
        srv.server_close()


@pytest.mark.skipif(not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")), reason="no display server")
def test_gtk3_cern_hci_view_offscreen_render_and_gem_window_wiring(tmp_path: Path) -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    if not Gtk.init_check()[0]:
        pytest.skip("GTK could not initialize")

    from caustic.gem_cern_hci_view import GemCernHciView

    view = GemCernHciView(initial_mode="live_gem")
    win_standalone = Gtk.OffscreenWindow()
    win_standalone.set_default_size(1280, 720)
    win_standalone.add(view.widget)
    win_standalone.show_all()

    while Gtk.events_pending():
        Gtk.main_iteration()

    try:
        for mode in CERN_HCI_MODES:
            fr = view.set_mode(mode, index=0)
            assert fr.mode == mode
            # Render both PyCairo DrawingAreas directly onto ARGB32 surfaces
            ring_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 640, 520)
            view._on_draw_detector_ring(view.ring_canvas, cairo.Context(ring_surf))
            assert any(b != 0 for b in ring_surf.get_data())

            led_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 480, 74)
            view._on_draw_flint_leds(view.flint_led_canvas, cairo.Context(led_surf))
            assert any(b != 0 for b in led_surf.get_data())

        # Inline LCB & STAR decoder roundtrip + live PyCairo waveform canvas + VDI/PT2 export
        dec_lcb = view.load_protocol_preset("lcb-nominal")
        assert dec_lcb["protocol"] == "LCB 8b/6b" and len(dec_lcb["frames"]) >= 4
        lcb_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 520, 240)
        view._on_draw_protocol_waveform(view.protocol_canvas, cairo.Context(lcb_surf))
        assert any(b != 0 for b in lcb_surf.get_data())

        dec_star = view.load_protocol_preset("star-identifiers")
        assert dec_star["protocol"] == "STAR/Flink" and len(dec_star["records"]) >= 4
        star_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 520, 240)
        view._on_draw_protocol_waveform(view.protocol_canvas, cairo.Context(star_surf))
        assert any(b != 0 for b in star_surf.get_data())

        pexp = view.export_protocol_visual(out_dir=tmp_path / "proto_viz", sync_pt2=False)
        assert pexp["ok"] is True
        assert pexp["vdi_verification"]["meta_replay_bit_exact"] is True
        assert pexp["pt2_verification"]["ptp_verified"] is True
        assert Path(pexp["artifacts"]["cairo_png"]).is_file()
        assert Path(pexp["artifacts"]["vdi_gem"]).is_file()
        assert Path(pexp["artifacts"]["vdi_svg"]).is_file()
        assert Path(pexp["artifacts"]["pt2_pts"]).is_file()

        # One-click .PTS slide export
        exp = view.export_pts(out_dir=tmp_path)
        assert exp["ok"] is True and Path(exp["pts_path"]).is_file()

        # Deep Exposure X-Ray PyCairo offscreen draw + multi-backend showcase export
        ebun = view.refresh_deep_exposure(crossings=4, lcb_revision="felix")
        assert len(ebun["receipt_sha384"]) == 96
        assert ebun["constitutional"] == CONSTITUTIONAL_INVARIANTS
        expo_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 640, 420)
        view._on_draw_deep_exposure(view.exposure_canvas, cairo.Context(expo_surf))
        assert any(b != 0 for b in expo_surf.get_data())

        eexp = view.export_deep_exposure(out_dir=tmp_path / "deep_exposure_gtk", sync_pt2=False)
        assert eexp["ok"] is True
        assert eexp["vdi_verification"]["meta_replay_bit_exact"] is True
        assert eexp["pt2_verification"]["ptp_filename"] == "EXPOXRAY.PTP"
        assert eexp["pt2_verification"]["slide_count"] == 4
        assert Path(eexp["artifacts"]["cairo_png"]).is_file()
        assert Path(eexp["artifacts"]["pt2_ptp"]).is_file()
    finally:
        win_standalone.destroy()

    # Full GEM CausticWindow integration check
    os.environ["CAUSTIC_DISABLE_AGY_TAP"] = "1"
    cfg_dir = tmp_path / "caustic_cfg"
    cfg_dir.mkdir()
    old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
    os.environ["CAUSTIC_CONFIG_DIR"] = str(cfg_dir)

    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    sess = CausticSession(session_dir=tmp_path / "sessions" / "cern-hci-int")
    win = CausticWindow(sess, embed_terminal=False)
    try:
        win.show_all()
        pump(until=lambda: win.bp_panel.get_allocated_width() > 20, timeout=2.0)
        win.activate_shell_app("cern_hci")
        assert win.bp_stack.get_visible_child_name() == "cern_hci"
        assert win.bp_page_title_lbl.get_text() == "CERN HCI"
        assert win.gem_cern_hci_view.current_frame.mode == "live_gem"
    finally:
        win.destroy()
        pump(until=lambda: False, timeout=0.05)
        if old_cfg is None:
            os.environ.pop("CAUSTIC_CONFIG_DIR", None)
        else:
            os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg


def test_cernhci_pt2_deck_rome_os_list_and_decode(tmp_path: Path) -> None:
    """Verify CERNHCI.PTP compiles all 6 slides and decodes via Rome OS OUTPUT.APP helpers."""
    from caustic import cern_knowledge_pack as ckp
    from caustic.gem_cern_deep_hw_metacog import export_cern_hci_pt2_deck

    panel_dir = tmp_path / "cern_hci_panel"
    pt_root = tmp_path / "pt2_root"
    pt_root.mkdir(parents=True, exist_ok=True)

    res = export_cern_hci_pt2_deck(out_dir=panel_dir, sync_pt2_dos_dir=pt_root, crossings=4)
    assert res["ok"] is True
    assert res["slide_count"] == 6
    assert res["dos_synced"] is not None
    assert res["dos_synced"]["slides_synced"] == 6

    listing = ckp.list_pt2_decks(pt2_root_dir=pt_root)
    assert listing["pt2_present"] is True
    cernhci_decks = [d for d in listing["decks"] if d["deck_id"] == "cernhci"]
    assert len(cernhci_decks) == 1
    assert cernhci_decks[0]["slide_count"] == 6

    for idx in range(1, 7):
        dec = ckp.decode_pt2_slide_for_rome("cernhci", f"VISUAL{idx:02d}.PTS", pt2_root_dir=pt_root)
        assert dec["deck_id"] == "cernhci"
        assert dec["summary"]["version"] == 400
        assert dec["summary"]["record_count"] == len(dec["records"]) >= 12
        assert len(dec["summary"]["sha256"]) == 64
        assert len(dec["summary"]["text_samples"]) >= 2


def test_expoxray_pt2_deck_rome_os_list_and_decode(tmp_path: Path) -> None:
    """Verify EXPOXRAY.PTP compiles all 4 slides and decodes via Rome OS OUTPUT.APP helpers."""
    from caustic import cern_knowledge_pack as ckp
    from caustic.gem_cern_deep_exposure import build_deep_exposure_bundle, export_deep_exposure_showcase

    panel_dir = tmp_path / "deep_exposure_panel"
    pt_root = tmp_path / "pt2_root"
    pt_root.mkdir(parents=True, exist_ok=True)

    bundle = build_deep_exposure_bundle(mode="helios_twin", index=177, crossings=8, lcb_revision="felix")
    res = export_deep_exposure_showcase(bundle, panel_dir, sync_pt2_dos_dir=pt_root)
    assert res["ok"] is True
    assert res["pt2_verification"]["slide_count"] == 4
    assert res["dos_sync"] is not None
    assert res["dos_sync"]["slides_synced"] == 4

    listing = ckp.list_pt2_decks(pt2_root_dir=pt_root)
    assert listing["pt2_present"] is True
    expo_decks = [d for d in listing["decks"] if d["deck_id"] == "expoxray"]
    assert len(expo_decks) == 1
    assert expo_decks[0]["slide_count"] == 4

    for idx in range(1, 5):
        dec = ckp.decode_pt2_slide_for_rome("expoxray", f"VISUAL{idx:02d}.PTS", pt2_root_dir=pt_root)
        assert dec["deck_id"] == "expoxray"
        assert dec["summary"]["version"] == 400
        assert dec["summary"]["record_count"] == len(dec["records"]) >= 10
        assert len(dec["summary"]["sha256"]) == 64
        assert len(dec["summary"]["text_samples"]) >= 2


def test_lcb_live_a_tau_phi4_anomaly_badges_and_gtk_strip() -> None:
    """Verify live A_tau(p) / Phi_4(p) anomaly badges on both C_68 engine and GTK3 LCB 8b/6b decoder."""
    import cairo
    from caustic import cern_knowledge_pack as ckp
    from caustic.cern_metacognition import summarize_lcb_anomaly_badges
    from caustic.gem_cern_protocol_viz import render_protocol_cairo

    demos = ckp.protocol_demonstrations()

    # 1) Nominal 2016 LCB stream -> 0 anomalies, COMMIT, A_0.12=1, Phi_4=1.0
    nom = summarize_lcb_anomaly_badges(demos["lcb-nominal"]["pairs"], revision="2016", tau=0.12)
    assert nom["contract"] == "gem-cern-lcb-anomaly-badges/v1.0"
    assert nom["anomaly_count"] == 0
    assert nom["stream_gate"] == "COMMIT"
    assert nom["stream_severity"] == "NOMINAL"
    assert nom["max_a_tau"] == 1
    assert nom["min_phi4"] >= 0.99
    assert len(nom["summary_badges"]) == 4
    assert len(nom["receipt_sha384"]) == 96

    # 2) SEU + Parity Trap + Burst stream -> flags F3 (79 C5), F4 (0F AA), F5 (FF 00)
    seu = summarize_lcb_anomaly_badges(demos["lcb-seu-metacog"]["pairs"], revision="2016", tau=0.12)
    assert seu["anomaly_count"] == 3
    assert seu["anomalous_indices"] == [3, 4, 5]
    assert seu["stream_gate"] == "ABSTAIN"
    assert seu["stream_severity"] == "ANOMALY"
    f3, f4, f5 = seu["frame_badges"][3], seu["frame_badges"][4], seu["frame_badges"][5]
    assert f3["severity"] == "ESCALATED" and f3["a_tau"] >= 2 and f3["phi4"] < 0.55
    assert f4["severity"] == "ANOMALY" and f4["decision_gate"] == "ABSTAIN"
    assert f5["severity"] == "ANOMALY" and f5["decision_gate"] == "ABSTAIN"

    # 3) PyCairo compact & full renders honor custom tau and render top-right anomaly badge cleanly
    payload_seu = {
        "protocol": "LCB 8b/6b",
        "revision": "2016",
        "asic": "ABC",
        "tau": 0.12,
        "frames": ckp.decode_lcb_stream(demos["lcb-seu-metacog"]["pairs"], asic="ABC", revision="2016"),
        "anomaly_badges": seu,
    }
    for w, h, comp in ((520, 230, True), (1280, 720, False)):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        info = render_protocol_cairo(cairo.Context(surf), payload_seu, w, h, compact=comp, tau=0.12)
        assert info["protocol"] == "LCB 8b/6b"
        assert info["cycles"] == 6

    # 4) GTK3 GemCernHciView live LCB anomaly badge strip updates across nominal, SEU, tau, and STAR
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    from caustic.gem_cern_hci_view import GemCernHciView

    view = GemCernHciView(initial_mode="helios_twin")
    win = Gtk.Window()
    win.add(view.widget)
    try:
        r_nom = view.load_protocol_preset("lcb-nominal")
        assert r_nom["anomaly_badges"]["anomaly_count"] == 0
        assert "COMMIT" in view._lcb_badge_pills["gate"].get_text()
        assert "0/6 flagged" in view._lcb_badge_pills["anomalies"].get_text()

        r_seu = view.load_protocol_preset("lcb-seu-metacog")
        assert r_seu["anomaly_badges"]["anomaly_count"] == 3
        assert "ABSTAIN" in view._lcb_badge_pills["gate"].get_text()
        assert "3/6 flagged" in view._lcb_badge_pills["anomalies"].get_text()
        assert "F3" in view._lcb_anom_frames_lbl.get_text()
        assert view.snapshot()["lcb_anomaly_badges"]["anomaly_count"] == 3

        # Live tau adjustment triggers re-decode with updated threshold
        view._lcb_tau_spin.set_value(0.30)
        assert view.snapshot()["lcb_tau"] == 0.3
        assert "A_0.30" in view._lcb_badge_pills["a_tau"].get_text()

        # Switching to STAR/Flink clears LCB C_68 anomaly badges gracefully
        view.load_protocol_preset("star-identifiers")
        assert "STAR/FLINK" in view._lcb_badge_pills["gate"].get_text()
    finally:
        win.destroy()


def test_helios_tab3_track_labels_hit_markers_and_live_a_tau_phi4_badges() -> None:
    """Verify live A_tau(p)/Phi_4(p) badges, per-layer hit markers, and track callouts on Tab 3 & GTK3."""
    import cairo
    from caustic.gem_cern_hci_engine import build_cern_hci_frame, summarize_hci_frame_badges

    # 1) HELIOS Twin Crossing 6 nominal vs custom tau vs ITk Fault Stress
    fr_nom = build_cern_hci_frame("helios_twin", index=6, seed=20261106, field_t=2.0, tau=0.12)
    ab_nom = fr_nom.metrics["anomaly_badges"]
    assert ab_nom["contract"] == "gem-cern-hci-frame-badges/v1.0"
    assert len(ab_nom["receipt_sha384"]) == 96
    assert ab_nom["tau"] == 0.12
    assert len(ab_nom["summary_badges"]) == 5
    assert [b["id"] for b in ab_nom["summary_badges"]] == ["gate", "a_tau", "phi4", "hits", "flint"]
    assert len(ab_nom["track_badges"]) == len(fr_nom.tracks)
    assert f"A_0.12={ab_nom['a_tau']}" in ab_nom["canvas_pill_text"]

    # Photon track has 0 silicon tracker hits (L5, L6 only) and short_tag shows (2h); muon shows (8h)
    photon_tb = next(tb for tb in ab_nom["track_badges"] if tb["category"] == "photon")
    muon_tb = next(tb for tb in ab_nom["track_badges"] if tb["category"] == "muon")
    assert photon_tb["layers_hit"] == [5, 6]
    assert "(2h)" in photon_tb["short_tag"]
    assert muon_tb["hits_count"] == 8
    assert "(8h)" in muon_tb["short_tag"]

    # Raising tau monotonically reduces or preserves A_tau(p)
    fr_hi = build_cern_hci_frame("helios_twin", index=6, seed=20261106, field_t=2.0, tau=0.40)
    assert fr_hi.metrics["anomaly_badges"]["tau"] == 0.4
    assert fr_hi.metrics["anomaly_badges"]["a_tau"] <= ab_nom["a_tau"]
    assert "A_0.40=" in fr_hi.metrics["anomaly_badges"]["canvas_pill_text"]

    # ITk Fault Stress escalates badge severity to ANOMALY / FAULT_ALERT with backpressure
    fr_fault = build_cern_hci_frame("helios_twin", index=6, seed=20261106, field_t=2.0, fault_inject=True, tau=0.12)
    ab_fault = fr_fault.metrics["anomaly_badges"]
    assert ab_fault["frame_severity"] == "ANOMALY"
    assert ab_fault["frame_gate"] == "FAULT_ALERT"
    assert ab_fault["backpressure"] is True
    assert ab_fault["masked_strip_hits"] > 0

    # Standalone recomputation parity at tau=0.12 across all 4 modes
    for mode_id in ("live_gem", "entry040", "cern_real", "helios_twin"):
        fr_m = build_cern_hci_frame(mode_id, index=0, tau=0.12)
        ab_m = summarize_hci_frame_badges(fr_m, tau=0.12)
        assert ab_m["mode"] == mode_id
        assert len(ab_m["summary_badges"]) == 5
        assert len(ab_m["receipt_sha384"]) == 96

    # 2) GTK3 GemCernHciView live detector badge strip, tau spinbox, and PyCairo draw
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    from caustic.gem_cern_hci_view import GemCernHciView

    view = GemCernHciView(initial_mode="helios_twin")
    win = Gtk.Window()
    win.add(view.widget)
    try:
        view.set_mode("helios_twin", index=6)
        snap = view.snapshot()
        assert snap["hci_tau"] == 0.12
        assert snap["hci_anomaly_badges"]["contract"] == "gem-cern-hci-frame-badges/v1.0"
        assert "A_0.12:" in view._hci_badge_pills["a_tau"].get_text()
        assert "Phi_4:" in view._hci_badge_pills["phi4"].get_text()
        assert "HITS:" in view._hci_badge_pills["hits"].get_text()

        # Adjust live detector tau spinbox -> updates badge pills & snapshot immediately
        view._hci_tau_spin.set_value(0.28)
        assert view.snapshot()["hci_tau"] == 0.28
        assert "A_0.28:" in view._hci_badge_pills["a_tau"].get_text()

        # Offscreen PyCairo draw of upgraded detector ring (with top-right pill + track callout tags)
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 620, 480)
        cr = cairo.Context(surf)
        view.ring_canvas.set_size_request(620, 480)
        view._on_draw_detector_ring(view.ring_canvas, cr)
    finally:
        win.destroy()



