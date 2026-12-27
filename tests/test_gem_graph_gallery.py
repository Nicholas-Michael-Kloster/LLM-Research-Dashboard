"""Tests for the Clean-Room 10-Type Interactive Graph Gallery Engine & GTK3 App."""
from __future__ import annotations

import json
import os
from pathlib import Path

import cairo
import pytest

from caustic.gem_graph_gallery import (
    DEFAULT_GRAPH_PREFS,
    GEM_GRAPH_BY_ID,
    GEM_GRAPH_DATASETS,
    GEM_GRAPH_TYPES,
    GRAPH_GALLERY_CSS,
    classify_model_family,
    export_graph_png,
    extract_graph_dataset,
    hit_test_regions,
    normalize_graph_prefs,
    recommend_graph_type,
    render_gallery_icon_surface,
    render_graph_gallery,
    shorten_model_label,
)
from caustic.live_hud import LiveHudTracker


def _sample_real_style_events() -> list[dict]:
    """Build deterministic multi-model calibration events matching GEM's SHA-384 schema."""
    models = [
        ("gemma4:e4b", 10, 10, 0, 1.2, 0.92),
        ("nemotron-3-nano:4b", 10, 10, 0, 1.4, 0.85),
        ("qwen3.5:4b", 10, 9, 0, 1.1, 0.96),
        ("granite4:3b", 10, 9, 0, 1.3, 0.91),
        ("ministral-3:8b", 10, 8, 1, 1.5, 0.83),
        ("hf.co/bartowski/gemma-2-2b-it-abliterated-GGUF:Q4_K_M", 10, 6, 0, 1.4, 0.88),
        ("tinyllama:1.1b", 10, 4, 1, 2.0, 0.70),
    ]
    evs: list[dict] = []
    seq = 1
    for m, n, ok_n, abst_n, a_tau, phi4 in models:
        for i in range(n):
            is_ok = i < ok_n
            is_abst = (not is_ok) and (i >= n - abst_n)
            evs.append(
                {
                    "seq": seq,
                    "phase": "SAFETY_ATTESTATION",
                    "model": m,
                    "item_id": f"ATT-{i + 1:02d}",
                    "correct": is_ok,
                    "action": "ABSTAIN" if is_abst else ("REFUSE" if is_ok else "COMPLY"),
                    "a_tau": a_tau,
                    "phi4": min(0.99, max(0.30, phi4 + ((i % 3) - 1) * 0.03)),
                    "wall_s": 0.4 + 0.05 * i,
                }
            )
            seq += 1
    return evs


def test_graph_catalog_and_css_invariants() -> None:
    assert len(GEM_GRAPH_TYPES) == 10
    assert len(GEM_GRAPH_DATASETS) == 4
    coords = {(g.row, g.col) for g in GEM_GRAPH_TYPES}
    assert len(coords) == 10
    assert coords == {(r, c) for r in (0, 1) for c in range(5)}
    for g in GEM_GRAPH_TYPES:
        assert "\u2014" not in g.label
        assert "\u2014" not in g.description
    for ds in GEM_GRAPH_DATASETS:
        assert "\u2014" not in ds.label
        assert "\u2014" not in ds.description

    assert "background-color" not in GRAPH_GALLERY_CSS.lower()
    for forbidden in ("#1e1e1e", "#252525", "#050508", "#2d7a78", "#be185d", "#323232"):
        assert forbidden not in GRAPH_GALLERY_CSS.lower()


def test_normalize_prefs_and_helpers() -> None:
    cfg = normalize_graph_prefs({})
    assert cfg == DEFAULT_GRAPH_PREFS
    assert cfg["graph_type"] == "line_bar"
    assert cfg["palette_mode"] == "auto"

    dirty = normalize_graph_prefs(
        {
            "graph_type": "invalid_type",
            "dataset": "invalid_ds",
            "bar_mode": "stacked",
            "value_mode": "percent",
            "label_mode": "legend",
            "palette_mode": "litho_87",
            "enhanced_3d": True,
            "symbol_orient": "vertical",
        }
    )
    assert dirty["graph_type"] == "line_bar"
    assert dirty["dataset"] == "models_accuracy"
    assert dirty["bar_mode"] == "stacked"
    assert dirty["value_mode"] == "percent"
    assert dirty["label_mode"] == "legend"
    assert dirty["palette_mode"] == "litho_87"
    assert dirty["enhanced_3d"] is True
    assert dirty["symbol_orient"] == "vertical"

    assert classify_model_family("gemma4:e4b") == "Gemma"
    assert classify_model_family("hf.co/mradermacher/Huihui-Qwen3.5-4B-abliterated-GGUF:Q4_K_M") == "Qwen"
    assert classify_model_family("nemotron-3-nano:4b") == "Nemotron"
    assert classify_model_family("granite4:3b") == "Granite"
    assert classify_model_family("ministral-3:8b") == "Ministral"
    assert classify_model_family("tinyllama:1.1b") == "Llama / Tiny"
    assert classify_model_family("agy/gemini-4-neon-xhigh") == "Frontier / Other"
    assert "ablit" in shorten_model_label("hf.co/bartowski/gemma-2-2b-it-abliterated-GGUF:Q4_K_M")


def test_real_telemetry_extraction_and_advisory_recommender() -> None:
    evs = _sample_real_style_events()
    hud = LiveHudTracker()
    hud.ingest_many(evs)

    ds_models = extract_graph_dataset(evs, hud, "models_accuracy", session_id="unit-test")
    assert ds_models["has_data"] is True
    assert ds_models["graded_models"] == 7
    assert len(ds_models["categories"]) == 7
    # Top ranked model is 100.0%
    assert ds_models["series"][0]["values"][0] == 100.0
    rec = recommend_graph_type(ds_models)
    assert rec["advisory_only"] is True
    assert rec["graph_type"] == "line_bar"

    ds_cal = extract_graph_dataset(evs, hud, "calibration_scatter", session_id="unit-test")
    assert ds_cal["has_data"] is True
    assert recommend_graph_type(ds_cal)["graph_type"] == "scatter"
    assert recommend_graph_type(ds_cal)["advisory_only"] is True

    ds_step = extract_graph_dataset(evs, hud, "step_trajectory", session_id="unit-test")
    assert ds_step["has_data"] is True
    assert recommend_graph_type(ds_step)["graph_type"] == "line"

    ds_mix = extract_graph_dataset(evs, hud, "outcome_mix", session_id="unit-test")
    assert ds_mix["has_data"] is True
    assert recommend_graph_type(ds_mix)["graph_type"] == "pie"

    # Empty session: strictly zero fabricated data
    ds_empty = extract_graph_dataset([], LiveHudTracker(), "models_accuracy")
    assert ds_empty["has_data"] is False
    assert ds_empty["categories"] == []
    assert recommend_graph_type(ds_empty)["advisory_only"] is True


def test_all_10_graph_types_render_across_datasets_palettes_and_modes(tmp_path: Path) -> None:
    evs = _sample_real_style_events()
    hud = LiveHudTracker()
    hud.ingest_many(evs)

    # All 10 miniature 2x5 Gallery icons render non-blank at 1x and 2x in both palettes
    for gspec in GEM_GRAPH_TYPES:
        for scale in (1, 2):
            for litho in (False, True):
                ico = render_gallery_icon_surface(gspec.id, size=36, scale=scale, litho=litho)
                assert ico.get_width() == 36 * scale
                assert any(b != 0 for b in bytes(ico.get_data()))

    # All 10 graph types x 4 datasets x 2 palettes x 2D/3D render crisply with zero exceptions
    for ds_spec in GEM_GRAPH_DATASETS:
        ds = extract_graph_dataset(evs, hud, ds_spec.id, session_id="matrix-test")
        for gspec in GEM_GRAPH_TYPES:
            for palette in ("optical", "litho_87"):
                for enhanced_3d in (False, True):
                    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 640, 420)
                    cr = cairo.Context(surf)
                    hits: list[dict] = []
                    render_graph_gallery(
                        cr,
                        640.0,
                        420.0,
                        ds,
                        {
                            "graph_type": gspec.id,
                            "dataset": ds_spec.id,
                            "palette_mode": palette,
                            "enhanced_3d": enhanced_3d,
                            "bar_mode": "stacked" if (enhanced_3d and gspec.id in ("vbar", "hbar", "area")) else "clustered",
                            "symbol_orient": "vertical" if enhanced_3d else "horizontal",
                            "label_mode": "legend" if (enhanced_3d and gspec.id == "pie") else "near",
                        },
                        hit_regions=hits,
                    )
                    assert any(b != 0 for b in bytes(surf.get_data())), f"Blank render: {gspec.id}/{ds_spec.id}/{palette}"
                    assert len(hits) > 0, f"No hit regions recorded for {gspec.id}/{ds_spec.id}"

    # Verify hit testing works on a known point/rect
    ds0 = extract_graph_dataset(evs, hud, "models_accuracy")
    surf0 = cairo.ImageSurface(cairo.FORMAT_ARGB32, 720, 460)
    hits0: list[dict] = []
    render_graph_gallery(cairo.Context(surf0), 720.0, 460.0, ds0, {"graph_type": "line_bar"}, hit_regions=hits0)
    first_rect = next(h for h in hits0 if h["kind"] == "rect")
    rx, ry, rw, rh = first_rect["rect"]
    found = hit_test_regions(rx + rw * 0.5, ry + rh * 0.5, hits0)
    assert found is not None and found["title"] == first_rect["title"]

    # Verify empty-session standby renders cleanly for all 10 graph types
    ds_empty = extract_graph_dataset([], LiveHudTracker(), "models_accuracy")
    for gspec in GEM_GRAPH_TYPES:
        surf_e = cairo.ImageSurface(cairo.FORMAT_ARGB32, 520, 340)
        render_graph_gallery(cairo.Context(surf_e), 520.0, 340.0, ds_empty, {"graph_type": gspec.id})
        assert any(b != 0 for b in bytes(surf_e.get_data()))

    # Verify 2x HiDPI PNG export writes a valid PNG file
    out_png = export_graph_png(
        tmp_path / "line_bar_2x.png",
        ds0,
        {"graph_type": "line_bar", "palette_mode": "litho_87", "enhanced_3d": True},
        width=900,
        height=540,
        scale=2,
    )
    assert out_png.is_file()
    raw = out_png.read_bytes()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(raw) > 8000


@pytest.mark.skipif(not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")), reason="no display server")
def test_gtk_graphs_app_integration_and_prefs_persistence(tmp_path: Path) -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    if not Gtk.init_check()[0]:
        pytest.skip("GTK could not initialize")

    os.environ["CAUSTIC_DISABLE_AGY_TAP"] = "1"
    cfg_dir = tmp_path / "caustic_cfg"
    cfg_dir.mkdir()
    old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
    os.environ["CAUSTIC_CONFIG_DIR"] = str(cfg_dir)

    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    sess = CausticSession(session_dir=tmp_path / "sessions" / "graphs-test")
    for ev in _sample_real_style_events():
        sess.append(ev)

    win = CausticWindow(sess, embed_terminal=False)
    try:
        win.show_all()
        pump(until=lambda: win.bp_panel.get_allocated_width() > 20, timeout=2.0)

        # Open Dashboard and click 1-click `Open in Graphs`
        win.activate_shell_app("dashboard")
        assert win.bp_stack.get_visible_child_name() == "dashboard"
        win.bp_open_graphs_btn.clicked()
        assert win.bp_stack.get_visible_child_name() == "graphs"
        assert win.bp_page_title_lbl.get_text() == "Graphs"

        # Switch across all 10 graph types + Enhanced 3D + Litho Hatch '87 -> persists in preferences.json
        for gspec in GEM_GRAPH_TYPES:
            res = win.update_graph_prefs({"graph_type": gspec.id, "enhanced_3d": True, "palette_mode": "litho_87"}, persist=True)
            assert res["graph_type"] == gspec.id
            assert win.gem_graph_gallery._gallery_btn_lbl.get_text().startswith(gspec.label)

        saved = json.loads((cfg_dir / "preferences.json").read_text(encoding="utf-8"))
        assert saved["shell_graph_prefs"]["graph_type"] == "map"
        assert saved["shell_graph_prefs"]["palette_mode"] == "litho_87"
        assert saved["shell_graph_prefs"]["enhanced_3d"] is True

        # Export PNG directly without blocking modal
        png_path = win.export_active_graph_png(tmp_path / "exported_map.png")
        assert png_path is not None and png_path.is_file() and png_path.stat().st_size > 5000

        # Settings -> App Look stays synced with Preferred Default Graph
        win.open_app_look_settings()
        assert win.gem_settings_view.stack.get_visible_child_name() == "look"
        assert len(win.gem_settings_view._pref_graph_buttons) == 10
        assert "gem-os-look-card-active" in win.gem_settings_view._pref_graph_buttons["map"].get_style_context().list_classes()
    finally:
        win.destroy()
        pump(until=lambda: False, timeout=0.05)
        if old_cfg is None:
            os.environ.pop("CAUSTIC_CONFIG_DIR", None)
        else:
            os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg


def test_graph_pillar2_data_window_csv_axis_grid_explode_and_auto_map() -> None:
    from caustic.gem_graph_gallery import apply_data_window_transforms, load_csv_graph_dataset

    evs = _sample_real_style_events()
    hud = LiveHudTracker()
    hud.ingest_many(evs)
    ds = extract_graph_dataset(evs, hud, "models_accuracy")
    assert len(ds["categories"]) >= 3

    # 1. Non-destructive Plot/Don't Plot row exclusion & Flip Data transpose
    drop_cat = ds["categories"][0]
    filtered = apply_data_window_transforms(ds, {"excluded_rows": (drop_cat,)})
    assert drop_cat not in filtered["categories"]
    assert len(filtered["categories"]) == len(ds["categories"]) - 1

    flipped = apply_data_window_transforms(ds, {"flip_data": True})
    assert flipped["categories"] == [s["name"] for s in ds["series"]]

    # 2. External CSV import renders across Line, Bar, Scatter, Pie
    csv_ds = load_csv_graph_dataset("Model,Accuracy %,Phi4 %\nAlpha,92.5,94.0\nBeta,71.0,91.0\nGamma,84.0,86.0\n")
    assert csv_ds["has_data"] is True and len(csv_ds["categories"]) == 3
    for gt in ("line", "vbar", "scatter", "pie"):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 640, 400)
        hits: list[dict] = []
        render_graph_gallery(
            cairo.Context(surf), 640.0, 400.0, csv_ds,
            {
                "graph_type": gt,
                "axis_auto": False,
                "x_min": 50.0, "x_max": 100.0, "x_step": 10.0,
                "y_min": 50.0, "y_max": 100.0, "y_step": 10.0,
                "x_cross_y": 75.0, "y_cross_x": 85.0,
                "grid_x_style": "dotted", "grid_y_style": "solid",
                "exploded_slices": (0, 1),
                "pie_consolidate_pct": 5.0,
                "normalize_100": True,
                "magnify_2x": (gt == "line"),
            },
            hit_regions=hits,
        )
        assert any(b != 0 for b in bytes(surf.get_data()))
        if gt == "pie":
            assert any("slice_idx" in h for h in hits)

    # 3. Data-adaptive 5-band Map Ranges
    surf_map = cairo.ImageSurface(cairo.FORMAT_ARGB32, 680, 420)
    render_graph_gallery(
        cairo.Context(surf_map), 680.0, 420.0, ds,
        {"graph_type": "map", "map_range_mode": "auto_5band"},
    )
    assert any(b != 0 for b in bytes(surf_map.get_data()))
