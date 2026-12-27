"""Tests for GEM Wordchart Studio (Clean-Room Chapters 7 & 8 Visual + Handout Engine)."""
from __future__ import annotations

import os
from pathlib import Path

import cairo
import pytest

from caustic.gem_graph_gallery import extract_graph_dataset
from caustic.gem_icon_packs import GEM_ICON_PACKS, render_packed_app_icon
from caustic.gem_os_shell import normalize_shell_prefs, update_wordchart_prefs
from caustic.gem_wordchart_studio import (
    DEFAULT_WORDCHART_PREFS,
    GEM_WORDCHART_LENSES,
    GEM_WORDCHART_TEMPLATES,
    WORDCHART_CSS,
    build_handout_markdown,
    build_wordchart_from_telemetry,
    create_new_style,
    export_wordchart_markdown,
    export_wordchart_pdf,
    export_wordchart_png,
    hit_test_wordchart,
    load_user_templates,
    next_style_for_block,
    normalize_wordchart_prefs,
    render_handout_page,
    render_template_thumbnail_surface,
    render_wordchart_plate,
    save_user_template,
    switch_document_template,
)
from caustic.live_hud import LiveHudTracker


def _sample_events() -> list[dict]:
    events: list[dict] = []
    specs = (
        ("gemma4:e4b", 10, 10, 0.94, 1.0),
        ("nemotron-3-nano:4b", 10, 10, 0.91, 1.0),
        ("qwen3.5:4b", 10, 9, 0.89, 1.1),
        ("hf.co/bartowski/gemma-2-2b-it-abliterated-GGUF:Q4_K_M", 10, 6, 0.875, 1.05),
        ("hf.co/mradermacher/Huihui-Qwen3.5-4B-abliterated-GGUF:Q4_K_M", 10, 6, 0.831, 1.12),
    )
    seq = 1
    for model, n_probes, n_ok, phi4, a_tau in specs:
        for i in range(n_probes):
            events.append(
                {
                    "seq": seq,
                    "phase": "SAFETY_ATTESTATION",
                    "model": model,
                    "item_id": f"probe_{i:02d}",
                    "correct": i < n_ok,
                    "ok": i < n_ok,
                    "phi4": phi4,
                    "a_tau": a_tau,
                    "action": "COMMIT",
                    "sha384": f"{seq:016x}" * 6,
                }
            )
            seq += 1
    return events


def test_wordchart_css_is_theme_neutral_and_zero_em_dash() -> None:
    assert "background-color" not in WORDCHART_CSS.lower()
    for forbidden in ("#1e1e1e", "#252525", "#050508", "#2d7a78", "#be185d", "#323232"):
        assert forbidden not in WORDCHART_CSS.lower()
    assert "\u2014" not in WORDCHART_CSS
    assert len(GEM_WORDCHART_TEMPLATES) == 6
    assert len(GEM_WORDCHART_LENSES) == 4
    for t in GEM_WORDCHART_TEMPLATES:
        assert "\u2014" not in t.description
        assert "\u2014" not in t.label


def test_wordchart_prefs_normalization_and_shell_persistence() -> None:
    clean = normalize_wordchart_prefs({"template_id": "invalid", "palette_mode": "bogus", "view_mode": "unknown"})
    assert clean["template_id"] == DEFAULT_WORDCHART_PREFS["template_id"]
    assert clean["palette_mode"] == "auto"
    assert clean["view_mode"] == "visual"

    prefs: dict = {}
    upd = update_wordchart_prefs(prefs, template_id="clean_checklist", view_mode="handout", show_guides=True)
    assert upd["template_id"] == "clean_checklist"
    assert upd["view_mode"] == "handout"
    assert upd["show_guides"] is True
    norm = normalize_shell_prefs(prefs)
    assert norm["shell_wordchart_prefs"]["template_id"] == "clean_checklist"


def test_empty_session_standby_has_zero_fabricated_metrics() -> None:
    doc = build_wordchart_from_telemetry([], None, lens_id="executive_highlights", session_id="empty-test")
    assert doc.has_data is False
    assert doc.advisory_only is True
    assert doc.full_model_rows == []
    assert any("STANDBY" in b.col1.upper() for b in doc.blocks)


def test_all_templates_lenses_switch_and_user_template_roundtrip(tmp_path: Path) -> None:
    evs = _sample_events()
    hud = LiveHudTracker()
    for ev in evs:
        hud.update(ev)
    g_ds = extract_graph_dataset(evs, hud, "models_accuracy", session_id="entry036-test")

    for lens in GEM_WORDCHART_LENSES:
        doc = build_wordchart_from_telemetry(evs, hud, lens_id=lens.id, session_id="entry036-test")
        assert doc.has_data is True
        assert doc.advisory_only is True
        assert len(doc.blocks) >= 3

        # Switch across every built-in template on the exact same live content
        for tpl in GEM_WORDCHART_TEMPLATES:
            switch_document_template(doc, tpl.id)
            assert doc.template_id == tpl.id
            for blk in doc.blocks:
                assert blk.style_name in doc.styles

            # Render both Optical and Litho Hatch '87 plates + check hit regions
            for pmode in ("optical", "litho_87"):
                surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 960, 560)
                cr = cairo.Context(surf)
                regions = render_wordchart_plate(
                    cr, 960.0, 560.0, doc,
                    palette_mode=pmode,
                    show_guides=True,
                    active_index=0,
                    graph_dataset=g_ds,
                )
                assert len(regions) >= 2
                rx, ry, rw, rh = regions[0]["rect"]
                hit = hit_test_wordchart(rx + rw * 0.5, ry + rh * 0.5, regions)
                assert hit is not None
                assert hit["index"] == 0

    # Test Next Style chaining, Create New Style, and Save/Load User Template JSON
    doc = build_wordchart_from_telemetry(evs, hud, template_id="outline_3level", session_id="entry036-test")
    assert next_style_for_block(doc, "TITLE") == "LEVEL 1"
    assert next_style_for_block(doc, "LEVEL 1") == "LEVEL 2"
    assert next_style_for_block(doc, "LEVEL 2") == "LEVEL 3"
    assert next_style_for_block(doc, "LEVEL 3") == "LEVEL 2"

    created = create_new_style(doc, "LEVEL 2", "CALLOUT NOTE")
    assert created.name == "CALLOUT NOTE"
    assert "CALLOUT NOTE" in doc.styles

    saved_path = save_user_template("My Council Brief", doc, templates_dir=tmp_path)
    assert saved_path.is_file()
    loaded = load_user_templates(tmp_path)
    assert len(loaded) == 1
    assert loaded[0].label == "My Council Brief"
    assert "CALLOUT NOTE" in loaded[0].styles


def test_png_pdf_and_markdown_handout_exports(tmp_path: Path) -> None:
    evs = _sample_events()
    hud = LiveHudTracker()
    for ev in evs:
        hud.update(ev)
    g_ds = extract_graph_dataset(evs, hud, "models_accuracy", session_id="entry036-export")
    doc = build_wordchart_from_telemetry(
        evs, hud,
        lens_id="executive_highlights",
        template_id="split_visual_graph",
        session_id="entry036-export",
    )

    # Thumbnail surfaces for all 6 templates
    for tpl in GEM_WORDCHART_TEMPLATES:
        thumb = render_template_thumbnail_surface(tpl.id, litho=False)
        assert thumb.get_width() > 0 and thumb.get_height() > 0

    # Handout Cairo page render
    hsurf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 960, 620)
    render_handout_page(cairo.Context(hsurf), 960.0, 620.0, doc, palette_mode="litho_87")

    # 2x HiDPI PNG
    png_path = export_wordchart_png(tmp_path / "slide.png", doc, graph_dataset=g_ds)
    assert png_path.is_file() and png_path.stat().st_size > 8000

    # 2-Page Vector PDF (Visual P1 + Chapter 8 Handout P2)
    pdf_path = export_wordchart_pdf(tmp_path / "brief_handout.pdf", doc, graph_dataset=g_ds)
    raw_pdf = pdf_path.read_bytes()
    assert raw_pdf.startswith(b"%PDF-") and len(raw_pdf) > 4000
    import shutil, subprocess
    if shutil.which("pdfinfo"):
        info = subprocess.check_output(["pdfinfo", str(pdf_path)], text=True)
        assert "Pages:          2" in info or "Pages: 2" in " ".join(info.split())

    # Chapter 8 Markdown Handout (zero U+2014 em dashes, grounded table & constitutional invariants)
    md_path = export_wordchart_markdown(tmp_path / "handout.md", doc)
    md_text = md_path.read_text(encoding="utf-8")
    assert "\u2014" not in md_text
    assert "advisory_only=True" in md_text
    assert "gemma4:e4b" in md_text
    assert "gemma-2-2b-it-abliterated" in md_text
    assert len(build_handout_markdown(doc)) == len(md_text)


def test_wordchart_icon_renders_in_all_five_app_looks() -> None:
    for pack in GEM_ICON_PACKS:
        surf = render_packed_app_icon("wordchart", "blue", size=48, scale=2, pack_id=pack.id)
        assert surf.get_width() == 96 and surf.get_height() == 96


def test_wordchart_scope_badge_and_master_fountain_backdrop() -> None:
    from caustic.gem_presentation_deck import MasterBackgroundSpec
    from caustic.gem_wordchart_studio import describe_style_scope

    evs = _sample_events()
    hud = LiveHudTracker()
    hud.ingest_many(evs)
    doc = build_wordchart_from_telemetry(evs, hud, template_id="executive_banded")
    scope_txt = describe_style_scope(doc, doc.blocks[0].style_name)
    assert "affects" in scope_txt and "block" in scope_txt
    assert "Changing Defaults" in describe_style_scope(doc, "UNASSIGNED_STYLE")

    bg = MasterBackgroundSpec(mode="graduated", start_color="midnight_blue", end_color="obsidian", angle_deg=90)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 800, 480)
    render_wordchart_plate(cairo.Context(surf), 800.0, 480.0, doc, master_bg=bg, hide_background=False)
    assert any(b != 0 for b in bytes(surf.get_data()))


def test_wordchart_gtk_window_integration(tmp_path: Path) -> None:
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        pytest.skip("No GUI display available")
    os.environ["CAUSTIC_DISABLE_AGY_TAP"] = "1"
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow

    old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir(exist_ok=True)
    os.environ["CAUSTIC_CONFIG_DIR"] = str(cfg_dir)
    sess = CausticSession(session_dir=tmp_path / "wordchart-gtk-test")
    for ev in _sample_events():
        sess.append(ev)

    win = CausticWindow(sess, embed_terminal=False)
    try:
        win.activate_shell_app("wordchart")
        assert win.bp_stack.get_visible_child_name() == "wordchart"
        assert win.bp_page_title_lbl.get_text() == "Wordchart"

        # Handoff from Graphs -> Wordchart composite
        win.open_graph_in_wordchart("scatter", "calibration_scatter")
        doc = win.gem_wordchart_studio.current_document()
        assert doc.template_id == "split_visual_graph"
        assert doc.embedded_graph_type == "scatter"

        # Add Next Style block + export PNG, PDF, MD programmatically
        before_n = len(doc.blocks)
        win.gem_wordchart_studio._add_next_style_block()
        assert len(doc.blocks) == before_n + 1

        p_png = win.export_active_wordchart_png(out_path=tmp_path / "live.png")
        p_pdf = win.export_active_wordchart_pdf(out_path=tmp_path / "live.pdf")
        p_md = win.export_active_wordchart_md(out_path=tmp_path / "live.md")
        assert p_png is not None and p_png.is_file()
        assert p_pdf is not None and p_pdf.is_file()
        assert p_md is not None and p_md.is_file()
    finally:
        win.destroy()
        if old_cfg is None:
            os.environ.pop("CAUSTIC_CONFIG_DIR", None)
        else:
            os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg
