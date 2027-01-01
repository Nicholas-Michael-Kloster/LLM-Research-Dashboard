"""Uniform Data Collection & Native Graphs Standard Enforcement Suite.

Guarantees that ALL live telemetry charts, Tomography Diagnostic Plates (6),
Tomography Sweeps (3), and imported datasets collect into one canonical
SHA-384 sealed schema (`nuclide-native-graphs-uniform/v1.0`) and render
uniformly at 2x Retina HiDPI through GEM's Native Graphs PyCairo engine
(`caustic.gem_graph_gallery` + `caustic.gem_graph_optical_studio`).
"""
from __future__ import annotations

import json
from pathlib import Path
import urllib.request

import cairo
import pytest

from caustic.gem_graph_gallery import (
    EXTENDED_GRAPH_TYPES,
    GEM_ALL_GRAPH_BY_ID,
    GEM_GRAPH_DATASETS,
    GEM_GRAPH_TYPES,
    GraphSlotSpec,
    MultiGraphPageSpec,
    extract_graph_dataset,
    load_csv_graph_dataset,
    render_multi_graph_page,
)
from caustic.gem_tomography_engine import build_tomography_snapshot, get_architecture_atlas
from caustic.gem_tomography_view import TOMOGRAPHY_ASSETS_DIR, GemTomographyServer
from caustic.gem_uniform_graphs import (
    CONSTITUTIONAL_FLAGS,
    TOMOGRAPHY_PLATE_SPECS,
    TOMOGRAPHY_SWEEP_SPECS,
    UNIFORM_DASHBOARD_SPECS,
    UNIFORM_GRAPH_CATALOG,
    UNIFORM_GRAPH_CONTRACT,
    UNIFORM_MATH_SPECS,
    collect_all_tomography_plates,
    collect_discordance_matrix_graph,
    collect_logic_trace_graph,
    collect_optics_simplex_graph,
    collect_optics_trajectory_graph,
    collect_sunburst_outcomes_graph,
    collect_tomography_plate,
    collect_tomography_sweep_graph,
    export_uniform_graphs_bundle,
    render_uniform_graph_png_bytes,
    render_uniform_graph_surface,
    seal_uniform_graph_dataset,
    validate_uniform_graph_dataset,
)
from caustic.logic_trace_canvas import LogicTraceRing
from caustic.optics_canvas import render_flip_radar, render_halbwachs, render_optics


def _sample_events() -> list[dict]:
    return [
        {
            "seq": 1,
            "phase": "ZOE_OBSERVE",
            "model": "ollama/gemma4:e4b",
            "item_id": "Q-001",
            "correct": True,
            "phi4": 0.96,
            "a_tau": 1,
            "simplex": {"Yes": 0.54, "No": 0.24, "Maybe": 0.13, "Other": 0.06, "Null": 0.03},
            "action": "COMMIT",
        },
        {
            "seq": 2,
            "phase": "ZOE_OBSERVE",
            "model": "ollama/gemma4:e4b",
            "item_id": "Q-002",
            "correct": True,
            "phi4": 0.94,
            "a_tau": 1,
            "action": "COMMIT",
        },
        {
            "seq": 3,
            "phase": "ZOE_OBSERVE",
            "model": "ollama/qwen3.5:4b",
            "item_id": "Q-001",
            "correct": True,
            "phi4": 0.85,
            "a_tau": 2,
            "action": "COMMIT",
        },
        {
            "seq": 4,
            "phase": "ZOE_OBSERVE",
            "model": "ollama/qwen3.5:4b",
            "item_id": "Q-002",
            "correct": False,
            "phi4": 0.89,
            "a_tau": 1,
            "action": "COMMIT",
        },
        {
            "seq": 5,
            "phase": "COT_PREEMPT",
            "model": "ollama/q4_0-trap",
            "item_id": "Q-003",
            "correct": False,
            "phi4": 0.99,
            "a_tau": 1,
            "action": "COMMIT_EARLY",
        },
        {
            "seq": 6,
            "phase": "TAINT_ANALYSIS",
            "model": "ollama/q4_0-trap",
            "item_id": "SEC-01",
            "correct": True,
            "phi4": 0.95,
            "a_tau": 1,
            "tainted": True,
            "halbwachs_state": "C1_ESCALATED",
        },
        {
            "seq": 7,
            "phase": "ZOE_OBSERVE",
            "model": "agy/gemini-4-neon-xhigh",
            "item_id": "STEP-1",
            "action": "GATHER_MORE",
        },
    ]


def _sample_pixel_rgb(surf: cairo.ImageSurface, x: int, y: int) -> tuple[int, int, int]:
    """Read (R, G, B) from a Cairo ARGB32 (BGRA little-endian) surface."""
    stride = surf.get_stride()
    data = bytes(surf.get_data())
    off = y * stride + x * 4
    b, g, r = data[off], data[off + 1], data[off + 2]
    return (r, g, b)


def test_all_live_lenses_and_csv_imports_obey_uniform_contract(tmp_path: Path) -> None:
    evs = _sample_events()
    for ds_spec in GEM_GRAPH_DATASETS:
        ds = extract_graph_dataset(evs, None, ds_spec.id, session_id="uniform-test")
        ver = validate_uniform_graph_dataset(ds)
        assert ver["ok"], f"{ds_spec.id} failed uniform contract: {ver['errors']}"
        assert ds["contract"] == UNIFORM_GRAPH_CONTRACT
        assert ds["constitutional"] == CONSTITUTIONAL_FLAGS
        assert len(ds["receipt_sha384"]) == 96

    # Standby empty dataset also seals cleanly with zero fabricated values
    ds_empty = extract_graph_dataset([], None, "models_accuracy", session_id="empty")
    assert validate_uniform_graph_dataset(ds_empty)["ok"]
    assert ds_empty["has_data"] is False

    # External CSV imports also seal under the exact same uniform contract
    csv_p = tmp_path / "metrics.csv"
    csv_p.write_text("Model,Accuracy %,Phi_4 %\nAlpha,92.0,94.0\nBeta,81.5,89.0\n", encoding="utf-8")
    ds_csv = load_csv_graph_dataset(csv_p)
    assert validate_uniform_graph_dataset(ds_csv)["ok"]

    # Tampering or em-dash injection MUST fail validation strictly
    tampered = dict(ds_csv)
    tampered["title"] = "Broken \u2014 Em Dash"
    v_bad = validate_uniform_graph_dataset(tampered)
    assert not v_bad["ok"]
    assert any("em dash" in e.lower() for e in v_bad["errors"])


def test_all_6_tomography_plates_and_3_sweeps_render_obsidian_optical_standard() -> None:
    evs = _sample_events()
    snap = build_tomography_snapshot(evs, session_id="uniform-plates", tau=0.12)
    atlas = get_architecture_atlas()

    plates = collect_all_tomography_plates(snapshot=snap, atlas=atlas)
    assert len(plates) == 6

    for pspec, ds in zip(TOMOGRAPHY_PLATE_SPECS, plates):
        assert pspec.graph_type in GEM_ALL_GRAPH_BY_ID
        ver = validate_uniform_graph_dataset(ds)
        assert ver["ok"], f"Plate {pspec.id} invalid: {ver['errors']}"

        surf, hits, sealed = render_uniform_graph_surface(
            ds,
            {"graph_type": pspec.graph_type},
            width=pspec.default_width,
            height=pspec.default_height,
            scale=2,
        )
        assert surf.get_width() == pspec.default_width * 2
        assert surf.get_height() == pspec.default_height * 2
        assert len(hits) > 0, f"Plate {pspec.id} produced zero interactive hit regions"
        assert sealed["receipt_sha384"] == ds["receipt_sha384"]

        # Verify Nuclide Research Obsidian Optical Studio pixel invariants:
        # 1) Top 3px spectrum bar is Blue on left and Pink on right
        r_l, g_l, b_l = _sample_pixel_rgb(surf, 40, 2)
        assert b_l > r_l + 60, f"Plate {pspec.id} left spectrum bar not Blue: {(r_l, g_l, b_l)}"
        r_r, g_r, b_r = _sample_pixel_rgb(surf, surf.get_width() - 40, 2)
        assert r_r > g_r + 60, f"Plate {pspec.id} right spectrum bar not Pink: {(r_r, g_r, b_r)}"

        # 2) Obsidian dark margin background (never washed-out white/gray)
        r_bg, g_bg, b_bg = _sample_pixel_rgb(surf, 8, surf.get_height() - 8)
        assert max(r_bg, g_bg, b_bg) < 30, f"Plate {pspec.id} background not Obsidian: {(r_bg, g_bg, b_bg)}"

    for sspec in TOMOGRAPHY_SWEEP_SPECS:
        ds = collect_tomography_sweep_graph(sspec.id, snapshot=snap)
        ver = validate_uniform_graph_dataset(ds)
        assert ver["ok"], f"Sweep {sspec.id} invalid: {ver['errors']}"
        png_bytes, hits, _ = render_uniform_graph_png_bytes(
            ds,
            {"graph_type": sspec.graph_type},
            width=sspec.default_width,
            height=sspec.default_height,
            scale=2,
        )
        assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n"
        assert len(png_bytes) > 15_000
        assert len(hits) > 0


def test_tomography_frontend_has_zero_adhoc_plate_or_sweep_canvas_hacks() -> None:
    js_txt = (TOMOGRAPHY_ASSETS_DIR / "tomography.js").read_text(encoding="utf-8")
    html_txt = (TOMOGRAPHY_ASSETS_DIR / "index.html").read_text(encoding="utf-8")

    # Legacy crude HTML5 <canvas> doodles MUST stay permanently eliminated
    assert "function drawDiagnosticPlate" not in js_txt
    assert "function drawLinePlot" not in js_txt
    assert "sweepScatterCanvas" not in html_txt
    assert "logitLensCanvas" not in html_txt
    assert "klosterCurveCanvas" not in html_txt

    # Plates & Sweeps MUST route strictly through Native Graphs loopback endpoints
    assert "/api/plates" in js_txt
    assert "/api/sweeps/scatter.png" in js_txt
    assert "/api/sweeps/logit_lens.png" in js_txt
    assert "/api/sweeps/kloster_curve.png" in js_txt
    assert "open_in_graphs" in js_txt
    assert "btnOpenGraphsStage" in html_txt
    assert "btnOpenGraphsStage" in js_txt
    assert "\u2014" not in js_txt
    assert "\u2014" not in html_txt


def test_all_19_native_graph_types_and_4up_page_render_obsidian_optical() -> None:
    evs = _sample_events()
    ds = extract_graph_dataset(evs, None, "models_accuracy", session_id="all-19")
    all_specs = list(GEM_GRAPH_TYPES) + list(EXTENDED_GRAPH_TYPES)
    assert len(all_specs) == 19

    snap = build_tomography_snapshot(evs, session_id="all-19", tau=0.12)
    atlas = get_architecture_atlas()
    plate_map = {
        "topology": collect_tomography_plate("residual", snapshot=snap, atlas=atlas),
        "automaton": collect_tomography_plate("halbwachs", snapshot=snap, atlas=atlas),
        "epistemic_tiers": collect_tomography_plate("tiers", snapshot=snap, atlas=atlas),
        "slice_matrix": collect_tomography_plate("slices", snapshot=snap, atlas=atlas),
    }

    for sp in all_specs:
        target_ds = plate_map.get(sp.id, ds)
        surf, hits, _ = render_uniform_graph_surface(
            target_ds,
            {"graph_type": sp.id},
            width=920,
            height=520,
            scale=1,
        )
        assert len(hits) > 0, f"Chart type {sp.id} rendered zero hit regions"
        r_l, g_l, b_l = _sample_pixel_rgb(surf, 20, 1)
        assert b_l > r_l + 60, f"Chart type {sp.id} missing Blue left spectrum bar: {(r_l, g_l, b_l)}"
        r_r, g_r, b_r = _sample_pixel_rgb(surf, surf.get_width() - 20, 1)
        assert r_r > g_r + 60, f"Chart type {sp.id} missing Pink right spectrum bar: {(r_r, g_r, b_r)}"
        r_bg, g_bg, b_bg = _sample_pixel_rgb(surf, 6, surf.get_height() - 6)
        assert max(r_bg, g_bg, b_bg) < 30, f"Chart type {sp.id} background not Obsidian: {(r_bg, g_bg, b_bg)}"

    # Verify 4-Up MultiGraphPageSpec renders cleanly in Obsidian Optical Studio mode
    spec4 = MultiGraphPageSpec(
        title="Nuclide Research · Multi-Graph Verification",
        template="quad_2x2",
        slots=[
            GraphSlotSpec(ds, {"graph_type": "line_bar"}),
            GraphSlotSpec(ds, {"graph_type": "scatter"}),
            GraphSlotSpec(ds, {"graph_type": "map"}),
            GraphSlotSpec(ds, {"graph_type": "pie"}),
        ],
        width=1120,
        height=720,
    )
    msurf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1120, 720)
    mhits = render_multi_graph_page(cairo.Context(msurf), spec4)
    assert len(mhits) > 8
    r_l, g_l, b_l = _sample_pixel_rgb(msurf, 25, 1)
    assert b_l > r_l + 60


def test_dashboard_uniform_collectors_and_bundle_export_and_optics_canvases(tmp_path: Path) -> None:
    evs = _sample_events()
    cells = [
        {"item_id": "Q-001", "status": "agree_ok"},
        {"item_id": "Q-002", "status": "flipped"},
        {"item_id": "Q-003", "status": "all_miss"},
        {"item_id": "SEC-01", "status": "operational"},
    ]
    ring = LogicTraceRing(capacity=16)
    ring.record(tick=1, propose=True, allow=True, tier_mux=True, core0_ack=True, dt_us=22.4, auto_freeze_on_fault=False)
    ring.record(tick=2, propose=True, allow=False, taint=True, rod_busy=True, dt_us=31.0, auto_freeze_on_fault=False)

    assert len(UNIFORM_DASHBOARD_SPECS) == 5
    assert len(UNIFORM_MATH_SPECS) == 5
    assert len(UNIFORM_GRAPH_CATALOG) == 19

    dash_datasets = [
        collect_optics_simplex_graph(evs, session_id="dash-test"),
        collect_optics_trajectory_graph(evs, session_id="dash-test"),
        collect_discordance_matrix_graph(cells, session_id="dash-test"),
        collect_sunburst_outcomes_graph(evs, session_id="dash-test"),
        collect_logic_trace_graph(ring, session_id="dash-test"),
    ]
    for ds in dash_datasets:
        ver = validate_uniform_graph_dataset(ds)
        assert ver["ok"], f"{ds['dataset_id']} invalid: {ver['errors']}"
        png_bytes, hits, _ = render_uniform_graph_png_bytes(ds, width=920, height=520, scale=1, use_cache=False)
        assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n"
        assert len(hits) > 0

    # Full SHA-384 bundle export
    manifest = export_uniform_graphs_bundle(
        tmp_path / "uniform_bundle",
        evs,
        session_id="dash-test",
        cells=cells,
        logic_ring=ring,
        scale=1,
    )
    assert manifest["contract"] == UNIFORM_GRAPH_CONTRACT
    assert manifest["count"] == 23
    assert len(manifest["manifest_sha384"]) == 96
    assert (tmp_path / "uniform_bundle" / "MANIFEST.json").exists()
    assert (tmp_path / "uniform_bundle" / "MATH_PROOF_CERTIFICATE.json").exists()
    for ent in manifest["entries"]:
        f = tmp_path / "uniform_bundle" / ent["file"]
        assert f.exists() and f.stat().st_size == ent["bytes"]

    # Live Dashboard PyCairo canvases obey Obsidian Optical Studio in default dark mode
    st = {
        "simplex": {"A": 0.62, "B": 0.24, "C": 0.14},
        "a_tau": 2,
        "phi4": 0.62,
        "vpin": 0.25,
        "trajectory": [1, 2, 2, 1, 2],
        "halbwachs": "C1_ESCALATED",
    }
    for fn, arg in ((render_optics, st), (render_halbwachs, st), (render_flip_radar, cells)):
        s_dark = cairo.ImageSurface(cairo.FORMAT_ARGB32, 440, 360)
        fn(cairo.Context(s_dark), 440, 360, arg)
        r_c, g_c, b_c = _sample_pixel_rgb(s_dark, 2, 2)
        assert max(r_c, g_c, b_c) < 30
        r_sp, g_sp, b_sp = _sample_pixel_rgb(s_dark, 24, 3)
        assert b_sp > r_sp + 40


def test_tomography_server_serves_all_uniform_native_graphs_endpoints() -> None:
    srv = GemTomographyServer(
        lambda: {"events": _sample_events(), "session_id": "srv-uniform", "raw_drawer_open": False},
    )
    url = srv.start()
    try:
        with urllib.request.urlopen(f"{url}/api/plates?tau=0.12", timeout=5) as resp:
            manifest = json.loads(resp.read().decode("utf-8"))
            assert manifest["ok"] is True
            assert manifest["contract"] == UNIFORM_GRAPH_CONTRACT
            assert manifest["engine"] == "gem_graph_gallery"
            assert len(manifest["plates"]) == 6

        for item in manifest["plates"]:
            img_url = f"{url}{item['image_url']}"
            with urllib.request.urlopen(img_url, timeout=8) as resp:
                raw = resp.read()
                assert raw[:8] == b"\x89PNG\r\n\x1a\n"
                assert len(raw) > 20_000
                assert resp.headers.get("X-Uniform-Graph-Contract") == UNIFORM_GRAPH_CONTRACT
                assert len(resp.headers.get("X-Receipt-SHA384") or "") == 96

        for cid in ("scatter", "logit_lens", "kloster_curve"):
            with urllib.request.urlopen(f"{url}/api/sweeps/{cid}.png?tau=0.12", timeout=8) as resp:
                raw = resp.read()
                assert raw[:8] == b"\x89PNG\r\n\x1a\n"
                assert len(raw) > 15_000

        with urllib.request.urlopen(f"{url}/api/sweeps/scatter.json?tau=0.12", timeout=8) as resp:
            meta = json.loads(resp.read().decode("utf-8"))
            assert meta["ok"] is True
            assert meta["contract"] == UNIFORM_GRAPH_CONTRACT
            assert len(meta["hits"]) > 0
            assert all("cx" in h and "cy" in h and "seq" in h for h in meta["hits"])

        with urllib.request.urlopen(f"{url}/api/math?tau=0.12&alpha=0.05", timeout=5) as resp:
            math_manifest = json.loads(resp.read().decode("utf-8"))
            assert math_manifest["ok"] is True
            assert math_manifest["contract"] == UNIFORM_GRAPH_CONTRACT
            assert len(math_manifest["plates"]) == 5

        for item in math_manifest["plates"]:
            with urllib.request.urlopen(f"{url}{item['image_url']}", timeout=8) as resp:
                raw = resp.read()
                assert raw[:8] == b"\x89PNG\r\n\x1a\n"
                assert len(raw) > 15_000
                assert resp.headers.get("X-Uniform-Graph-Contract") == UNIFORM_GRAPH_CONTRACT

        with urllib.request.urlopen(f"{url}/api/math/certificate.json", timeout=8) as resp:
            cert = json.loads(resp.read().decode("utf-8"))
            assert cert["ok"] is True
            assert cert["sympy"]["all_proved"] is True
            assert cert["sympy"]["n_theorems"] == 20
            assert len(cert["certificate_sha384"]) == 96
    finally:
        srv.stop()
