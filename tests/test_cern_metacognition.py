"""SymPy Proofs & End-to-End Tests for 7-Pillar CERN Operational Metacognition & LCB Visual Parity."""
from __future__ import annotations

import importlib.util
import json
from http.server import ThreadingHTTPServer
from pathlib import Path
import re
import threading
import urllib.request

import pytest
import sympy as sp

from caustic import cern_knowledge_pack as ckp
from caustic.cern_metacognition import (
    CERN_METACOG_CONTRACT,
    DEFAULT_TAU,
    evaluate_abcn_silicon_metacog,
    evaluate_abcn_testbeam_longitudinal_metacog,
    evaluate_all_cern_metacognition,
    evaluate_boutique_and_helios_metacog,
    evaluate_episode_shift,
    evaluate_hsio_pcap_metacog,
    evaluate_ila_8b10b_metacog,
    evaluate_kloster_jensen_consensus,
    evaluate_lcb_frame_metacog,
    evaluate_lcb_seu_stream_metacog,
    evaluate_lcb_symbol_metacog,
    evaluate_slhc_root_metacog,
    evaluate_star_metacog,
    verify_lcb_256_byte_partition,
)
from caustic.cli import build_parser, cmd_cern
from caustic.gem_cern_hci_engine import CONSTITUTIONAL_INVARIANTS, default_cern_data_dir
from caustic.gem_cern_protocol_viz import (
    export_cern_7pillar_scorecard_bundle,
    export_protocol_visual_bundle,
    summarize_lcb_frames,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_sympy_exact_k_tie_identities_and_theorem_15_brier_discordance() -> None:
    """Symbolic SymPy proofs for k-way equidistant ties and Theorem 15 Kloster-Jensen consensus."""
    k = sp.Symbol("k", positive=True, integer=True)
    m2_root = sp.simplify((k * (1 / k) ** 2) ** sp.Rational(1, 2))
    phi4 = sp.simplify((k * (1 / k) ** 4) ** sp.Rational(1, 4))
    assert sp.simplify(m2_root - k ** (-sp.Rational(1, 2))) == 0
    assert sp.simplify(phi4 - k ** (-sp.Rational(3, 4))) == 0

    for kval in (1, 4, 5, 16, 68):
        assert abs(float(phi4.subs(k, kval)) - (kval ** -0.75)) < 1e-12

    # Symbolic Theorem 15 proof on 3 arbitrary 2D distributions with weights w1+w2+w3=1
    a, b, c = sp.symbols("a b c", real=True)
    w1, w2 = sp.symbols("w1 w2", real=True)
    w3 = 1 - w1 - w2
    pbar = w1 * a + w2 * b + w3 * c
    qbar = 1 - pbar
    mean_m2 = w1 * (a**2 + (1 - a) ** 2) + w2 * (b**2 + (1 - b) ** 2) + w3 * (c**2 + (1 - c) ** 2)
    m2_bar = pbar**2 + qbar**2
    lhs = sp.expand(mean_m2 - m2_bar)
    rhs = sp.expand(
        w1 * ((a - pbar) ** 2 + ((1 - a) - qbar) ** 2)
        + w2 * ((b - pbar) ** 2 + ((1 - b) - qbar) ** 2)
        + w3 * ((c - pbar) ** 2 + ((1 - c) - qbar) ** 2)
    )
    assert sp.simplify(lhs - rhs) == 0

    # Exact 3-lane TMR 2-vs-1 split: D_3 == 4/9
    tmr = evaluate_kloster_jensen_consensus([[1.0, 0.0], [1.0, 0.0], [0.0, 1.0]], tau=DEFAULT_TAU)
    assert abs(tmr["d_k"] - (4.0 / 9.0)) < 1e-10
    assert tmr["identity_residual"] < 1e-12
    assert tmr["mixture_a_tau"] == 2
    assert abs(tmr["mixture_phi4"] - ((17.0 / 81.0) ** 0.25)) < 1e-6


@pytest.mark.parametrize("revision", ["2016", "felix"])
def test_lcb_256_byte_exhaustive_partition_and_soft_llr(revision: str) -> None:
    part = verify_lcb_256_byte_partition(revision=revision, eps=1e-3, tau=DEFAULT_TAU)
    assert part["ok"] is True
    assert part["valid_hw4_commit"] == 68
    assert part["single_bit_seu_a_tau_4"] == 16
    assert part["single_bit_seu_a_tau_5"] == 96
    assert part["single_bit_seu_total"] == 112
    assert part["unused_hw4_parity_traps"] == ["0x0F", "0xF0"]
    assert part["multibit_abstain"] == 74
    assert part["c99_bmi2_bitmask_parity"]["parity_ok"] is True
    assert part["phase_lock_shift"]["delta_a_tau"] == -1
    assert part["phase_lock_shift"]["unjustified_narrowing"] is False

    # Exemplar checks: 0x79 (1-bit SEU on 0x78), 0x0F (unused hw=4 trap), 0xFF (68-way burst)
    e79 = part["exemplar_1bit_seu_0x79"]
    assert e79["a_tau"] == 5 and e79["decision_gate"] == "GATHER_MORE"
    assert abs(e79["phi4"] - (5.0 ** -0.75)) < 0.005
    assert abs(e79["k_band"] - 0.75) < 0.01

    e0f = part["exemplar_parity_trap_0x0f"]
    assert e0f["hamming_weight"] == 4 and e0f["a_tau"] == 0 and e0f["decision_gate"] == "ABSTAIN"
    assert abs(e0f["phi4"] - 0.125) < 0.01

    eff = part["exemplar_burst_0xff"]
    assert eff["a_tau"] == 0 and eff["decision_gate"] == "ABSTAIN" and eff["k_band"] == 0.0
    assert abs(eff["phi4"] - (68.0 ** -0.75)) < 0.005

    # Soft-LLR vector matching 0x78 = 0111_1000
    llrs = [-6.0, 6.0, 6.0, 6.0, 6.0, -6.0, -6.0, -6.0]
    soft = evaluate_lcb_symbol_metacog(llrs=llrs, revision=revision, tau=DEFAULT_TAU)
    assert soft["a_tau"] == 1
    assert soft["decision_gate"] == "COMMIT"
    assert soft["phi4"] > 0.99

    # Unjustified narrowing detection when provenance is weak
    bad_shift = evaluate_episode_shift([0.5, 0.5], [1.0, 0.0], tau=DEFAULT_TAU, provenance_strength=0.1)
    assert bad_shift["delta_a_tau"] == -1
    assert bad_shift["unjustified_narrowing"] is True


def test_lcb_seu_demo_stream_and_grammar_conditioning() -> None:
    demos = ckp.protocol_demonstrations()
    assert "lcb-seu-metacog" in demos
    pairs = [tuple(p) for p in demos["lcb-seu-metacog"]["pairs"]]
    ev = evaluate_lcb_seu_stream_metacog(pairs, revision="2016", tau=DEFAULT_TAU)
    assert ev["frame_count"] == 6
    gates = [f["decision_gate"] for f in ev["frames"]]
    assert gates == ["COMMIT", "COMMIT", "COMMIT", "GATHER_MORE", "ABSTAIN", "ABSTAIN"]
    assert ev["frames"][3]["a_tau"] == 5
    assert ev["frames"][3]["rival_attractor_conflict"] is True
    assert ev["frames"][4]["a_tau"] == 0
    assert ev["frames"][5]["a_tau"] == 0

    # Structural frame-error (K1 in Sym0) must never COMMIT
    fe = evaluate_lcb_frame_metacog(0x55, 0xC5, revision="2016")
    assert fe["decoded_status"] == "frame-error"
    assert fe["decision_gate"] == "ABSTAIN"


def test_all_7_cern_pillars_offline_and_live_plus_hygiene(tmp_path: Path) -> None:
    # 1. Offline fallback mode (unmounted read-only drive)
    off = evaluate_all_cern_metacognition(cern_data_dir=tmp_path / "unmounted", tau=DEFAULT_TAU)
    assert off["ok"] is True
    assert off["contract"] == CERN_METACOG_CONTRACT
    assert off["pillars_evaluated"] == 7
    assert off["constitutional"] == CONSTITUTIONAL_INVARIANTS
    assert len(off["receipt_sha384"]) == 96
    assert off["pillars"]["pillar_2_star_flink"]["invalid_0x0_metacog"]["a_tau"] == 4
    assert off["pillars"]["pillar_2_star_flink"]["invalid_0xF_metacog"]["a_tau"] == 4

    # Hygiene: zero U+2014 em dashes and zero MAC addresses in serialized output
    blob = json.dumps(off)
    assert "\u2014" not in blob
    assert not re.search(r"[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}", blob)

    # 2. Live read-only mode if CERN archive is mounted
    live_dir = default_cern_data_dir()
    if live_dir.is_dir():
        live = evaluate_all_cern_metacognition(cern_data_dir=live_dir, tau=DEFAULT_TAU)
        assert live["ok"] is True
        assert live["pillars"]["pillar_3_ila_8b10b"]["source_mode"] == "live_readonly_ods"
        assert live["pillars"]["pillar_3_ila_8b10b"]["sample_count"] == 134
        assert live["pillars"]["pillar_3_ila_8b10b"]["disparity_error_count"] == 2
        assert live["pillars"]["pillar_4_abcn_silicon"]["source_mode"] == "live_readonly_abcn"
        assert live["pillars"]["pillar_4_abcn_silicon"]["file_count"] == 21
        assert live["pillars"]["pillar_4_abcn_silicon"]["total_channels"] == 53760
        assert live["pillars"]["pillar_4_abcn_silicon"]["max_module_d_k"] > 0.45
        assert live["pillars"]["pillar_5_hsio_pcap"]["source_mode"] == "live_readonly_pcap"
        assert live["pillars"]["pillar_5_hsio_pcap"]["packet_count"] >= 1851
        assert live["pillars"]["pillar_6_slhc_root"]["source_mode"] == "live_readonly_root_stdlib_zlib"
        assert live["pillars"]["pillar_6_slhc_root"]["tkey_count"] == 103
        assert live["pillars"]["pillar_6_slhc_root"]["decompressed_ok_count"] == 103
        assert live["pillars"]["pillar_7_boutique_and_helios"]["helios_clean"]["unconverted_photon_tracker_hits"] == 0
        live_blob = json.dumps(live)
        assert "\u2014" not in live_blob
        assert not re.search(r"[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}", live_blob)


def test_lcb_nominal_and_seu_full_visual_bundle_parity(tmp_path: Path) -> None:
    demos = ckp.protocol_demonstrations()
    for key, stem, deck in (
        ("lcb-nominal", "lcb_8b6b_waveform", "LCBWAV"),
        ("lcb-seu-metacog", "lcb_seu_metacog", "LCBSEU"),
    ):
        pairs = [tuple(p) for p in demos[key]["pairs"]]
        payload = {
            "protocol": "LCB 8b/6b",
            "revision": "2016",
            "asic": "ABC",
            "frames": ckp.decode_lcb_stream(pairs, asic="ABC"),
        }
        rows = summarize_lcb_frames(payload["frames"], asic="ABC", revision="2016")
        assert len(rows) == 6
        res = export_protocol_visual_bundle(payload, tmp_path / key, stem=stem, deck_name=deck, sync_pt2_dos_dir=None)
        assert res["ok"] is True
        assert res["vdi_verification"]["meta_replay_bit_exact"] is True
        assert res["pt2_verification"]["ptp_verified"] is True
        assert res["pt2_verification"]["preview_primitives_drawn"] >= 40
        for art_key in ("cairo_png", "cairo_pdf", "vdi_png", "vdi_mono_png", "vdi_gem", "vdi_svg", "pt2_ptp", "pt2_pts", "pt2_preview_png", "receipt_json"):
            assert Path(res["artifacts"][art_key]).is_file()


def test_cli_cern_metacog_and_rome_os_http_endpoint(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    parser = build_parser()
    args = parser.parse_args(["cern", "metacog", "--json"])
    assert cmd_cern(args) == 0
    cli_out = json.loads(capsys.readouterr().out)
    assert cli_out["ok"] is True
    assert cli_out["pillars_evaluated"] == 7

    # Rome OS HTTP /api/rome/cern/metacog roundtrip
    desk = REPO_ROOT / "tools" / "rome_os" / "zoe_gem_desktop.py"
    spec = importlib.util.spec_from_file_location("rome_os_cern_metacog_http", str(desk))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    handler_cls = mod.make_handler(tmp_path)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/rome/cern/metacog?tau=0.12", timeout=10.0) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
        assert data["ok"] is True
        assert data["pillars_evaluated"] == 7
        assert data["contract"] == CERN_METACOG_CONTRACT
    finally:
        srv.shutdown()
        srv.server_close()


def test_b1_b2_b3_b4_deeper_cern_extensions_and_7pillar_scorecard(tmp_path: Path) -> None:
    """Verify B1 (ROOT 84 TH2F bins), B2 (23 ABCN logs), B3 (212k strobe), and B4 (CERN7P plate)."""
    # Offline fallback checks first
    off = evaluate_all_cern_metacognition(cern_data_dir=tmp_path / "unmounted", full_strobe=True)
    assert off["ok"] is True
    assert off["pillars"]["pillar_4_abcn_silicon"]["longitudinal_testbeam"]["log_file_count"] == 23
    assert off["pillars"]["pillar_5_hsio_pcap"]["strobe_delay_sweep"]["frames_total"] == 212412
    assert off["pillars"]["pillar_6_slhc_root"]["th2f_bins_parsed"] == 84

    # Live read-only checks when CERN archive is mounted
    live_dir = default_cern_data_dir()
    report_for_plate = off
    if live_dir.is_dir():
        live = evaluate_all_cern_metacognition(cern_data_dir=live_dir, full_strobe=True)
        assert live["ok"] is True
        report_for_plate = live

        # B1: 84/84 ROOT TH2F bin arrays + radial monotonic Phi_4 Layer 0 -> Layer 5
        p6 = live["pillars"]["pillar_6_slhc_root"]
        assert p6["th2f_bins_parsed"] == 84
        assert p6["total_bin_entries"] > 100_000_000.0
        assert p6["cross_layer_spatial_residual"] < 1e-12
        per_ly = p6["per_layer_spatial_metacog"]
        assert len(per_ly) == 6
        phi4_radial = [per_ly[f"Layer {i}"]["phi4"] for i in range(6)]
        assert phi4_radial == sorted(phi4_radial), f"Expected radial monotonic Phi4, got {phi4_radial}"

        # B2: 23/23 STFC RAL testbeam logs longitudinal drift
        lt = live["pillars"]["pillar_4_abcn_silicon"]["longitudinal_testbeam"]
        assert lt["source_mode"] == "live_readonly_23logs"
        assert lt["log_file_count"] == 23 and lt["dated_log_count"] == 23
        assert lt["three_point_gain_rows"] == 320
        assert lt["strobe_delay_values"] == 980
        assert lt["defect_blocks"] == 4553
        assert lt["longitudinal_d_k"] > 0.1

        # B3: Full 212,412-frame strobe-delay sweep with 0 MAC leaks
        sw = live["pillars"]["pillar_5_hsio_pcap"]["strobe_delay_sweep"]
        assert sw["full_scan"] is True
        assert sw["frames_total"] == 212412
        assert sw["host_tx_frames"] + sw["hsio_rx_frames"] == 212412
        assert sw["mac_addresses_redacted"] is True
        assert not re.search(r"[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}", json.dumps(live))

    # B4: Unified 7-Pillar Scorecard across PyCairo + C99 VDI 3.1 + 1990 PT 2.0
    sc = export_cern_7pillar_scorecard_bundle(report_for_plate, tmp_path / "cern7p", sync_pt2_dos_dir=None)
    assert sc["ok"] is True
    assert sc["vdi_verification"]["meta_replay_bit_exact"] is True
    assert sc["pt2_verification"]["ptp_verified"] is True
    assert sc["pt2_verification"]["preview_primitives_drawn"] >= 50
    for art_key in ("cairo_png", "cairo_pdf", "vdi_png", "vdi_mono_png", "vdi_gem", "vdi_svg", "pt2_ptp", "pt2_pts", "pt2_preview_png", "receipt_json"):
        assert Path(sc["artifacts"][art_key]).is_file()

