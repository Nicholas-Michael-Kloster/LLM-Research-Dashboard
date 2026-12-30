"""End-to-end verification of Pillars 8-9 + Wave 2-5 wiring into CERN9P.PTP, Rome OS, and GTK3."""
from __future__ import annotations

from http.server import ThreadingHTTPServer
import importlib.util
import json
import sys
import threading
import urllib.request
from pathlib import Path

import cairo
import pytest

from caustic.cern_knowledge_pack import decode_pt2_slide_for_rome, list_pt2_decks
from caustic.cern_multidetector_metacog import evaluate_multidetector_bundle
from caustic.cern_wave_corpus_metacog import evaluate_cern_wave_corpus_and_timing
from caustic.gem_cern_protocol_viz import (
    export_cern_9pillar_wave_scorecard_bundle,
    render_cern_9pillar_wave_scorecard_cairo,
)


def _load_rome_os_module():
    rome_path = Path(__file__).resolve().parents[1] / "tools" / "rome_os" / "zoe_gem_desktop.py"
    spec = importlib.util.spec_from_file_location("zoe_gem_desktop_fleet_test", rome_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_cern9p_bundle_export_and_pt2_deck_roundtrip(tmp_path: Path) -> None:
    multi = evaluate_multidetector_bundle(
        data_dir=Path("/nonexistent"),
        analysis_dir=Path("/nonexistent"),
    )
    wave = evaluate_cern_wave_corpus_and_timing(analysis_dir=Path("/nonexistent"))

    # Compact GTK3 Cairo draw smoke check
    compact_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 480, 260)
    cmeta = render_cern_9pillar_wave_scorecard_cairo(cairo.Context(compact_surf), multi, wave, 480, 260, compact=True)
    assert cmeta["rows"] == 7

    pt2_root = tmp_path / "pt2_root"
    (pt2_root / "CERN").mkdir(parents=True)
    res = export_cern_9pillar_wave_scorecard_bundle(
        multi,
        wave,
        tmp_path / "out",
        deck_name="CERN9P",
        sync_pt2_dos_dir=pt2_root,
    )
    assert res["ok"] is True
    assert res["vdi_verification"]["meta_replay_bit_exact"] is True
    assert res["pt2_verification"]["ptp_verified"] is True
    assert res["pt2_verification"]["deck_name"] == "CERN9P"
    for p in res["artifacts"].values():
        assert Path(p).is_file()

    # Verify PT 2.0 deck discovery & Rome OS OUTPUT.APP VDI decode
    listed = list_pt2_decks(pt2_root_dir=pt2_root)
    deck_ids = {d["deck_id"] for d in listed["decks"]}
    assert "cern9p" in deck_ids
    decoded = decode_pt2_slide_for_rome("cern9p", "VISUAL01.PTS", pt2_root_dir=pt2_root)
    assert decoded["deck_id"] == "cern9p"
    assert int(decoded["summary"]["record_count"]) > 20


def test_rome_os_cern_multidetector_and_wave_http_roundtrip(tmp_path: Path) -> None:
    mod = _load_rome_os_module()
    handler_cls = mod.make_handler(tmp_path)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    port = httpd.server_address[1]
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/rome/cern/multidetector?offline=1", timeout=10.0) as r:
            m = json.loads(r.read().decode("utf-8"))
        assert m["pillar_8_daq_logs"]["combined_summary_rows"] == 1439
        assert m["pillar_8_daq_logs"]["combined_nonzero_counter_rows"] == 0
        assert m["pillar_9_multidetector"]["subsystems_count"] == 19
        assert abs(float(m["pillar_9_multidetector"]["theorem_15_fleet_d_19"]) - 0.225494) < 1e-5

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/rome/cern/wave-corpus?offline=1", timeout=10.0) as r:
            w = json.loads(r.read().decode("utf-8"))
        assert w["trenz_truncated_stream"]["envelope_all_recovered"]["gate"] == "TRUNCATED_DEFER"
        assert w["endeavour_timing_tomography"]["correlated_cases"] == 625
        assert w["manifest_9965"]["total_entries"] == 9965
        assert w["manifest_9965"]["unaccounted"] == 0
        assert float(w["wave_fleets"]["law_of_total_brier_variance"]["decomposition_residual"]) < 1e-12

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/rome/cern/metacog?tau=0.12&include_fleet=1", timeout=15.0) as r:
            full = json.loads(r.read().decode("utf-8"))
        assert "multidetector_p8_p9" in full and "wave_corpus_e045" in full
        assert full["multidetector_p8_p9"]["pillar_9_multidetector"]["subsystems_count"] == 19
        assert full["wave_corpus_e045"]["endeavour_timing_tomography"]["total_rtl_timing_cases"] == 1134

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/rome/cern/fpga-regmap?offline=1", timeout=10.0) as r:
            fp = json.loads(r.read().decode("utf-8"))
        assert fp["xilinx_bitstream_fleet"]["total_bitstreams"] == 1387
        assert fp["felix_regmap_evolution"]["exact_single_step_transition"] is True
        assert fp["vivado_ltx_aperture"]["ltx_files_count"] == 37
    finally:
        httpd.shutdown()
        httpd.server_close()
