"""Unit, PDF/Archive, and GTK3 Integration Tests for GEM Presentation Decks & Output 4.0."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import zipfile

import cairo
import pytest

from caustic.gem_icon_packs import GEM_ICON_PACKS, render_packed_app_icon
from caustic.gem_presentation_deck import (
    CONSTITUTIONAL_FLAGS,
    DECK_STUDIO_CSS,
    FOUNTAIN_COLOR_ORDER,
    MAX_DECK_VISUALS,
    VALID_FOUNTAIN_MODES,
    VALID_SCALE_MODES,
    VISUAL_FORMAT_PRESETS,
    GemDeckSlide,
    GemPresentationDeck,
    MasterBackgroundSpec,
    NameConflictError,
    OutputQueueSpec,
    VisualFormatSpec,
    build_quickstart_research_deck,
    check_copies_idle_reset,
    clear_slide_backdrop,
    export_deck_pdf,
    export_deck_png_batch,
    go_to_visual,
    insert_visual,
    load_deck_archive,
    load_deck_json,
    load_output_list,
    move_visuals,
    navigate_slide,
    next_available_visual_name,
    normalize_deck_prefs,
    remove_visuals,
    rename_visual,
    render_deck_slide,
    render_fountain_backdrop,
    render_fountain_preview_surface,
    render_slide_thumbnail_surface,
    resolve_effective_background,
    save_deck_archive,
    save_deck_json,
    save_output_list,
)
from caustic.live_hud import LiveHudTracker


def _sample_events() -> list[dict]:
    evs: list[dict] = []
    specs = [
        ("gemma4:e4b", 12, 12, 0.96, 1.0),
        ("qwen3.5:4b", 12, 11, 0.94, 1.1),
        ("nemotron-3-nano:4b", 12, 12, 0.95, 1.0),
        ("ministral-3:8b", 12, 9, 0.91, 1.4),
        ("hf.co/bartowski/gemma-2-2b-it-abliterated", 12, 6, 0.95, 1.05),
    ]
    seq = 1
    for arm, total, n_ok, phi4, a_tau in specs:
        for i in range(total):
            evs.append(
                {
                    "seq": seq,
                    "phase": "TURN_SEALED",
                    "arm": arm,
                    "item_id": f"probe_{i:02d}",
                    "correct": i < n_ok,
                    "phi4": phi4,
                    "a_tau": a_tau,
                    "action": "ANSWER",
                    "sha384": f"{seq:096x}",
                }
            )
            seq += 1
    return evs


def test_deck_css_and_constitutional_hygiene() -> None:
    assert "background-color" not in DECK_STUDIO_CSS.lower()
    for forbidden in ("#1e1e1e", "#252525", "#050508", "#2d7a78", "#be185d", "#323232"):
        assert forbidden not in DECK_STUDIO_CSS.lower()
    assert "\u2014" not in DECK_STUDIO_CSS
    assert CONSTITUTIONAL_FLAGS["advisory_only"] is True
    assert CONSTITUTIONAL_FLAGS["clinical_action_authorized"] is False
    assert CONSTITUTIONAL_FLAGS["cure_claim"] is False
    assert CONSTITUTIONAL_FLAGS["wet_lab_validation_required"] is True
    assert CONSTITUTIONAL_FLAGS["sentience_claimed"] is False
    assert CONSTITUTIONAL_FLAGS["zoe_clone_claimed"] is False
    assert CONSTITUTIONAL_FLAGS["l5_agi_qualified"] is False
    cfg = normalize_deck_prefs({"scale_mode": "four_up", "screen_pause_sec": 120, "palette_mode": "litho_87"})
    assert cfg["scale_mode"] == "four_up"
    assert cfg["screen_pause_sec"] == 99
    assert cfg["palette_mode"] == "litho_87"


def test_parametric_fountain_modes_and_preview_surface() -> None:
    for mode in VALID_FOUNTAIN_MODES:
        for step in ("linear", "log"):
            bg = MasterBackgroundSpec(
                mode=mode, step=step, start_color="gem_blue", end_color="obsidian", angle_deg=45
            )
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 180, 120)
            render_fountain_backdrop(cairo.Context(surf), 0, 0, 180, 120, bg)
            assert any(b != 0 for b in bytes(surf.get_data()))
            prev = render_fountain_preview_surface(bg, size=64)
            assert prev.get_width() == 64 and prev.get_height() == 64
    assert len(FOUNTAIN_COLOR_ORDER) >= 12
    assert len(VISUAL_FORMAT_PRESETS) == 8


def test_chapter2_gap_recycling_and_chapter10_deck_organizer(tmp_path: Path) -> None:
    deck = build_quickstart_research_deck([], None, session_id="org-test")
    assert [s.name for s in deck.slides] == ["VISUAL01", "VISUAL02", "VISUAL03", "VISUAL04"]

    # Boundary guards on Navigate
    idx, msg, append_prompt = navigate_slide(deck, 0, -1)
    assert idx == 0 and "first visual" in msg.lower() and append_prompt is False
    idx2, msg2, append_prompt2 = navigate_slide(deck, 3, +1)
    assert idx2 == 3 and "final visual" in msg2.lower() and append_prompt2 is True

    # Go To by 1-based number, exact name, and prefix type-ahead
    assert go_to_visual(deck, "3") == 2
    assert go_to_visual(deck, "VISUAL02") == 1
    assert go_to_visual(deck, "vis") == 0
    assert go_to_visual(deck, "4-Panel") == 2
    assert go_to_visual(deck, "DOES_NOT_EXIST") is None

    # Safe Remove + gap-recycling auto-naming
    owned_file = tmp_path / "VISUAL02.slide.json"
    owned_file.write_text("{}", encoding="utf-8")
    ext_ref = tmp_path / "SHARED_MAP.gem"
    ext_ref.write_text("map", encoding="utf-8")
    deck.slides[1].asset_refs.append(str(ext_ref))

    # Default delete_files=False keeps disk files intact
    res_keep = remove_visuals(deck, [1], delete_files=False, deck_dir=tmp_path)
    assert res_keep["removed"] == ["VISUAL02"]
    assert owned_file.exists() and ext_ref.exists()
    # Gap-recycling reuses VISUAL02 before VISUAL05!
    assert next_available_visual_name(deck) == "VISUAL02"

    # Insert conflict raises NameConflictError unless auto_resolve_conflict=True
    with pytest.raises(NameConflictError) as exc_info:
        insert_visual(deck, GemDeckSlide(name="VISUAL01", title="Dup"), current_idx=0, order="after")
    assert exc_info.value.suggested_name == "VISUAL02"

    pos = insert_visual(
        deck,
        GemDeckSlide(name="VISUAL01", title="Referenced Visual", kind="graph"),
        current_idx=0,
        order="before",
        mode="reference",
        source_deck_ref="/other/deck.gemdeck.json",
        auto_resolve_conflict=True,
    )
    assert pos == 0
    assert deck.slides[0].name == "VISUAL02"
    assert deck.slides[0].link_mode == "reference"

    # delete_files=True still protects referenced visuals & external asset_refs
    ref_file = tmp_path / "VISUAL02.slide.json"
    ref_file.write_text("{}", encoding="utf-8")
    res_ref = remove_visuals(deck, [0], delete_files=True, deck_dir=tmp_path)
    assert "VISUAL02" in res_ref["protected_refs"]
    assert ref_file.exists()

    # Move & Rename
    order_before = [s.name for s in deck.slides]
    moved = move_visuals(deck, [2], 0)
    assert moved == [0]
    assert deck.slides[0].name == order_before[2]
    assert rename_visual(deck, 0, "COVER01") == "COVER01"
    with pytest.raises(NameConflictError):
        rename_visual(deck, 1, "COVER01")

    # Master Background hide vs per-slide override & clear
    deck.hide_background_in_editor = True
    assert resolve_effective_background(deck, deck.slides[0], for_output=False) is None
    assert resolve_effective_background(deck, deck.slides[0], for_output=True) is deck.master_background
    deck.slides[0].backdrop_override = MasterBackgroundSpec(mode="solid", start_color="ink", end_color="ink")
    assert resolve_effective_background(deck, deck.slides[0], for_output=False) is deck.slides[0].backdrop_override
    clear_slide_backdrop(deck.slides[0])
    assert deck.slides[0].backdrop_override is None
    assert MAX_DECK_VISUALS == 99


def test_quickstart_deck_render_4mode_pdf_lis_and_sha384_archive(tmp_path: Path) -> None:
    evs = _sample_events()
    hud = LiveHudTracker()
    hud.ingest_many(evs)
    deck = build_quickstart_research_deck(evs, hud, session_id="e036-live")
    assert len(deck.slides) == 4
    assert deck.sha384_anchor

    # Render all 4 slides + Edit Background mode + thumbnails
    for i in range(len(deck.slides)):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 960, 540)
        info = render_deck_slide(cairo.Context(surf), 960, 540, deck, i, evs, hud, for_output=True)
        assert info["slide_name"] == deck.slides[i].name
        assert any(b != 0 for b in bytes(surf.get_data()))
        thumb = render_slide_thumbnail_surface(deck, i, evs, hud)
        assert thumb.get_width() == 136 and thumb.get_height() == 80

    bg_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 960, 540)
    bg_info = render_deck_slide(cairo.Context(bg_surf), 960, 540, deck, 0, evs, hud, edit_background_mode=True)
    assert bg_info["edit_background_mode"] is True

    # Save / Load normal deck JSON & .lis.json output playlist + Copies idle auto-reset
    deck_json = save_deck_json(tmp_path / "e036.gemdeck.json", deck)
    reloaded = load_deck_json(deck_json)
    assert len(reloaded.slides) == 4 and reloaded.name == deck.name

    deck.output_queue.copies = 5
    deck.output_queue.last_job_ts = 100.0
    assert check_copies_idle_reset(deck.output_queue, now_ts=150.0) is False
    assert check_copies_idle_reset(deck.output_queue, now_ts=225.0) is True
    assert deck.output_queue.copies == 1

    lis_path = save_output_list(tmp_path / "show.lis.json", deck)
    lis_data = load_output_list(lis_path)
    assert lis_data["slide_names"] == ["VISUAL01", "VISUAL02", "VISUAL03", "VISUAL04"]

    # 4-Mode Vector PDF exports + page-count verification via pdfinfo
    expected_pages = {"scale_to_page": 4, "four_up": 1, "crop": 4, "mosaic": 16}
    for mode in VALID_SCALE_MODES:
        q = OutputQueueSpec(scale_mode=mode, mosaic_cols=2, mosaic_rows=2, file_label_pos="center")
        out_pdf = tmp_path / f"deck_{mode}.pdf"
        res = export_deck_pdf(out_pdf, deck, evs, hud, queue_spec=q)
        assert res["pages"] == expected_pages[mode]
        assert out_pdf.read_bytes().startswith(b"%PDF-")
        if shutil.which("pdfinfo"):
            info_txt = subprocess.check_output(["pdfinfo", str(out_pdf)], text=True)
            assert f"Pages: {expected_pages[mode]}" in " ".join(info_txt.split())

    # Batch 2x PNG export
    pngs = export_deck_png_batch(tmp_path / "png_batch", deck, evs, hud, width=800, height=450)
    assert len(pngs) == 4
    assert all(p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" for p in pngs)

    # Save As Archive (.zip) + SHA-384 verification + untitled working copy on load
    arch_path = tmp_path / "e036_frozen.zip"
    arch_res = save_deck_archive(arch_path, deck, evs, hud)
    assert arch_res["file_count"] == 7  # deck + 4 slides + handout.md + job_manifest.json
    unpacked_deck, manifest = load_deck_archive(arch_path)
    assert unpacked_deck.is_archive_copy is True
    assert unpacked_deck.source_path == ""
    assert unpacked_deck.name.startswith("UNTITLED_")
    assert manifest["constitutional"]["advisory_only"] is True

    # Tampered archive fails SHA-384 verification loudly
    bad_zip = tmp_path / "tampered.zip"
    with zipfile.ZipFile(arch_path, "r") as zin, zipfile.ZipFile(bad_zip, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "handout.md":
                data += b"\ntampered"
            zout.writestr(item, data)
    with pytest.raises(ValueError, match="SHA-384 mismatch"):
        load_deck_archive(bad_zip)


def test_decks_icon_renders_in_all_five_app_looks() -> None:
    for pack in GEM_ICON_PACKS:
        surf = render_packed_app_icon("decks", "blue", size=48, scale=2, pack_id=pack.id)
        assert surf.get_width() == 96 and surf.get_height() == 96
        assert any(b != 0 for b in bytes(surf.get_data()))


def test_decks_gtk_window_and_slideshow_integration(tmp_path: Path) -> None:
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        pytest.skip("No GUI display available")
    os.environ["CAUSTIC_DISABLE_AGY_TAP"] = "1"
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow

    old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir(exist_ok=True)
    os.environ["CAUSTIC_CONFIG_DIR"] = str(cfg_dir)
    sess = CausticSession(session_dir=tmp_path / "decks-gtk-test")
    for ev in _sample_events():
        sess.append(ev)

    win = CausticWindow(sess, embed_terminal=False)
    try:
        win.activate_shell_app("decks")
        assert win.bp_stack.get_visible_child_name() == "decks"
        assert win.bp_page_title_lbl.get_text() == "Decks"
        before_n = len(win.gem_deck_studio.current_deck().slides)
        assert before_n == 4

        # Handoff from Graphs -> Decks and Wordchart -> Decks
        win.open_graph_in_decks("scatter", "calibration_scatter")
        assert len(win.gem_deck_studio.current_deck().slides) == before_n + 1
        win.open_wordchart_in_decks("outline_3level", "executive_highlights", title="Added Outline")
        assert len(win.gem_deck_studio.current_deck().slides) == before_n + 2

        # Export 4-Up PDF & Frozen Archive programmatically
        deck = win.gem_deck_studio.current_deck()
        deck.output_queue.scale_mode = "four_up"
        pdf_res = win.export_active_deck_pdf(out_path=tmp_path / "gtk_4up.pdf")
        assert pdf_res is not None and pdf_res["pages"] == 2
        arch_res = win.export_active_deck_archive(out_path=tmp_path / "gtk_arch.zip")
        assert arch_res is not None and Path(arch_res["archive_path"]).is_file()

        # Launch Slide Show runner (non-fullscreen for headless CI safety) and verify step + loop
        deck.output_queue.screen_repeat = True
        show = win.start_active_deck_slideshow(fullscreen=False)
        try:
            assert show.cursor == 0
            assert show.advance(1) is True and show.cursor == 1
            assert show.advance(-1) is True and show.cursor == 0
            assert show.advance(-1) is True and show.cursor == len(show.sequence) - 1
        finally:
            show.window.destroy()
    finally:
        win.destroy()
        if old_cfg is None:
            os.environ.pop("CAUSTIC_CONFIG_DIR", None)
        else:
            os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg
