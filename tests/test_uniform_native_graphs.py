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
    GEM_ALL_GRAPH_BY_ID,
    GEM_GRAPH_DATASETS,
    extract_graph_dataset,
    load_csv_graph_dataset,
)
from caustic.gem_tomography_engine import build_tomography_snapshot, get_architecture_atlas
from caustic.gem_tomography_view import TOMOGRAPHY_ASSETS_DIR, GemTomographyServer
from caustic.gem_uniform_graphs import (
    CONSTITUTIONAL_FLAGS,
    TOMOGRAPHY_PLATE_SPECS,
    TOMOGRAPHY_SWEEP_SPECS,
    UNIFORM_GRAPH_CONTRACT,
    collect_all_tomography_plates,
    collect_tomography_plate,
    collect_tomography_sweep_graph,
    render_uniform_graph_png_bytes,
    render_uniform_graph_surface,
    seal_uniform_graph_dataset,
    validate_uniform_graph_dataset,
)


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
    assert "\u2014" not in js_txt
    assert "\u2014" not in html_txt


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
    finally:
        srv.stop()
