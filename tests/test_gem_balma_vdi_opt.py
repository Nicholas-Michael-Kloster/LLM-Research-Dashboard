"""Comprehensive Unit, C99/Python Parity, Benchmark, & GTK3 Visual Tests for
the Balma & Fitler (1986) VDI/AES Optimization Kernel x Presentation Team Fusion.
"""
from __future__ import annotations

from pathlib import Path
import time

import cairo
import pytest

from caustic.gem_balma_vdi_opt import (
    APPENDIX_F_METAFILE_FUNCTIONS,
    ATTR_FILL_COLOR,
    ATTR_LINE_COLOR,
    ATTR_WR_MODE,
    AppendixFMetafileCompiler,
    BALMA_VDI_OPT_CONTRACT,
    BalmaVdiOptKernel,
    CONSTITUTIONAL_FLAGS,
    FORBIDDEN_METAFILE_FUNCTIONS,
    GRect,
    MD_ERASE,
    MD_REPLACE,
    MD_TRANS,
    MD_XOR,
    MOUSE_ARROW,
    MOUSE_FLAT_HAND,
    MOUSE_HOURGLASS,
    MOUSE_POINTING_HAND,
    MOUSE_TEXT_BAR,
    MOUSE_THIN_CROSSHAIR,
    OF_HIDETREE,
    OF_SELECTABLE,
    OS_OUTLINED,
    ROP_ALL_BLACK,
    ROP_ALL_WHITE,
    ROP_S_AND_D,
    ROP_S_ONLY,
    ROP_S_XOR_D,
    SlideOverlayObject,
    SlideProjectorCompositor,
    VdiAttrCache,
    compile_deck_to_pt2_optimized,
    load_ptp_deck_native,
    optimize_gem_metafile_bytes,
    render_vdi_metafile_full,
    validate_metafile_function,
)
from caustic.gem_formats.metafile import decode_gem_metafile
from caustic.gem_formats.pt2_compiler import Pt2SlideSpec, encode_pt2_pts_slide, parse_pt2_ptp_manifest
from caustic.gem_presentation_deck import build_quickstart_research_deck, render_deck_slide


def _both_kernels(tmp_path: Path) -> tuple[BalmaVdiOptKernel, BalmaVdiOptKernel]:
    c99_k = BalmaVdiOptKernel()
    py_k = BalmaVdiOptKernel(so_path=tmp_path / "nonexistent_fallback.so")
    assert py_k.backend_mode == "python_lockstep"
    return (c99_k, py_k)


def test_c99_and_python_grect_rectlist_parity(tmp_path: Path) -> None:
    c99_k, py_k = _both_kernels(tmp_path)
    assert c99_k.backend_mode == "c99_ffi"
    assert CONSTITUTIONAL_FLAGS["advisory_only"] is True
    assert CONSTITUTIONAL_FLAGS["clinical_action_authorized"] is False

    # Balma DEMO.C p. 451 word alignment & -1 border compensation
    for x in (-5, 0, 1, 3, 4, 15, 16, 19, 20, 31, 32, 100):
        assert c99_k.align_x(x) == py_k.align_x(x)
        assert c99_k.align_window_x(x) == py_k.align_window_x(x)
    assert c99_k.align_x(4) == 16
    assert c99_k.align_window_x(20) == 31
    assert c99_k.yscale(16, 200, 400) == py_k.yscale(16, 200, 400) == 8

    # Minimal non-overlapping visible rectangle list (WF_FIRSTXYWH/WF_NEXTXYWH)
    work = GRect(0, 0, 800, 600)
    occluders = [GRect(200, 150, 300, 200), GRect(450, 300, 200, 200)]
    c_vis = c99_k.rectlist_subtract(work, occluders)
    p_vis = py_k.rectlist_subtract(work, occluders)
    # Both must cover exact identical visible pixel area with zero pairwise overlaps
    c_area = sum(r.area for r in c_vis)
    p_area = sum(r.area for r in p_vis)
    assert c_area == p_area == (800 * 600 - 300 * 200 - 200 * 200 + 50 * 50)
    for vis in (c_vis, p_vis):
        for i in range(len(vis)):
            for j in range(i + 1, len(vis)):
                assert c99_k.rc_intersect(vis[i], vis[j]) is None

    # Double rc_intersect dirty-clip pixel savings
    dirty = [GRect(100, 100, 150, 100)]
    c_blits, c_px = c99_k.dirty_clip_list(dirty, work, c_vis)
    p_blits, p_px = py_k.dirty_clip_list(dirty, work, p_vis)
    assert c_px == p_px == (150 * 100 - 50 * 50)
    assert len(c_blits) >= 1 and len(p_blits) >= 1


def test_c99_and_python_object_tree_and_rop16_parity(tmp_path: Path) -> None:
    c99_k, py_k = _both_kernels(tmp_path)
    work = GRect(0, 0, 640, 480)
    rects = [
        (GRect(20, 20, 120, 80), OF_SELECTABLE, OS_OUTLINED),
        (GRect(80, 50, 120, 80), OF_SELECTABLE, OS_OUTLINED),
        (GRect(80, 50, 120, 80), OF_SELECTABLE | OF_HIDETREE, 0),
    ]
    # Topmost visible sibling (idx 1) wins overlap; HIDETREE (idx 2) skipped
    for pt, expected in (((90, 60), 1), ((30, 30), 0), ((500, 400), -1)):
        assert c99_k.objc_find_rects(work, rects, pt[0], pt[1]) == expected
        assert py_k.objc_find_rects(work, rects, pt[0], pt[1]) == expected

    # Balma App D p. 476 redraw_do 3-pixel outline inflation
    bb_c = c99_k.objc_dirty_bbox(GRect(50, 60, 100, 40), OS_OUTLINED)
    bb_p = py_k.objc_dirty_bbox(GRect(50, 60, 100, 40), OS_OUTLINED)
    assert bb_c == bb_p == GRect(47, 57, 106, 46)

    # All 16 vro_cpyfm logic modes bit-exact between C99 and Python lockstep
    src = cairo.ImageSurface(cairo.FORMAT_ARGB32, 32, 16)
    cr = cairo.Context(src)
    cr.set_source_rgb(0.2, 0.5, 0.9)
    cr.rectangle(0, 0, 32, 16)
    cr.fill()

    for op in range(16):
        dc = cairo.ImageSurface(cairo.FORMAT_ARGB32, 32, 16)
        dp = cairo.ImageSurface(cairo.FORMAT_ARGB32, 32, 16)
        for d in (dc, dp):
            cd = cairo.Context(d)
            cd.set_source_rgb(0.9, 0.3, 0.6)
            cd.rectangle(0, 0, 32, 16)
            cd.fill()
        ch_c = c99_k.vro_cpyfm_surfaces(op, src, dc)
        ch_p = py_k.vro_cpyfm_surfaces(op, src, dp)
        assert ch_c == ch_p
        assert bytes(dc.get_data()) == bytes(dp.get_data())

    # vrt_cpyfm 1-bit monochrome -> ARGB32 color expansion parity across all 4 writing modes
    mono = [0xAA55, 0xF00F]
    for mode in (MD_REPLACE, MD_TRANS, MD_XOR, MD_ERASE):
        dc = cairo.ImageSurface(cairo.FORMAT_ARGB32, 16, 2)
        dp = cairo.ImageSurface(cairo.FORMAT_ARGB32, 16, 2)
        wc = c99_k.vrt_cpyfm_mono1(mode, mono, 1, 2, dc, 0, 0, 0xFF3B82F6, 0xFF101010)
        wp = py_k.vrt_cpyfm_mono1(mode, mono, 1, 2, dp, 0, 0, 0xFF3B82F6, 0xFF101010)
        assert wc == wp
        assert bytes(dc.get_data()) == bytes(dp.get_data())

    # vr_trnfm plane-sequential -> packed parity
    planes = [0x8001, 0xC000]
    assert c99_k.vr_trnfm_plane_to_packed(planes, 1, 1, 2) == py_k.vr_trnfm_plane_to_packed(planes, 1, 1, 2)

    # World->RC batch transform parity
    pts = [(-4000, -2668), (0, 0), (4000, 2668)]
    rc = GRect(0, 0, 960, 640)
    assert c99_k.world_to_rc_batch(pts, (-4000, -2668, 4000, 2668), rc) == py_k.world_to_rc_batch(
        pts, (-4000, -2668, 4000, 2668), rc
    )


def test_appendix_f_validator_compiler_and_metafile_dedup(tmp_path: Path) -> None:
    assert len(APPENDIX_F_METAFILE_FUNCTIONS) == 40
    for fn in APPENDIX_F_METAFILE_FUNCTIONS:
        ok, _ = validate_metafile_function(fn)
        assert ok is True
    for bad in FORBIDDEN_METAFILE_FUNCTIONS:
        ok, reason = validate_metafile_function(bad)
        assert ok is False and "excluded" in reason

    # Ch. 6 p. 371 OUTPUT.APP guard: small RC bounds auto-scale 10x so world > page_size_tmm
    comp = AppendixFMetafileCompiler(world_bounds=(0, 0, 640, 480), page_size_tmm=(2540, 1694))
    assert comp.world_bounds == (0, 0, 6400, 4800)
    comp.set_writing_mode(MD_REPLACE)
    comp.set_writing_mode(MD_REPLACE)  # redundant -> skipped
    comp.set_fill(interior=1, color=4)
    comp.set_fill(interior=1, color=4)  # redundant -> skipped
    comp.vr_recfl(10, 10, 200, 100)     # auto-lowered -> v_bar
    comp.v_circle(300, 200, 60)         # auto-lowered -> v_ellipse
    blob, stats = comp.build_bytes()
    assert stats["world_gt_page_guard"] is True
    assert "vr_recfl->v_bar" in stats["lowered_calls"]
    assert "v_circle->v_ellipse" in stats["lowered_calls"]
    assert stats["dedup_skipped"] >= 3
    chk = decode_gem_metafile(blob)
    assert chk["eof_marker"] is True and chk["truncated"] is False

    # Optimize a real PT 2.0 slide binary and confirm measurable opcode & byte reduction
    spec = Pt2SlideSpec(
        slide_id="OPT01",
        kicker="BALMA 1986",
        title="Virtual Workstation Attribute Deduplication",
        subtitle="Real PT 2.0 v400 Metafile",
        bullets=("One", "Two", "Three", "Four"),
        metrics=(("A", "1"), ("B", "2"), ("C", "3")),
    )
    raw_pts = encode_pt2_pts_slide(spec, dedup_attrs=False)
    opt_pts, ostats = optimize_gem_metafile_bytes(raw_pts)
    assert ostats["opcodes_removed"] > 0
    assert ostats["bytes_saved"] > 0
    assert len(opt_pts) < len(raw_pts)
    # Default emission-time modal dedup already produces compact zero-bloat .PTS slides
    dedup_pts = encode_pt2_pts_slide(spec)
    assert len(dedup_pts) <= len(opt_pts)

    # Full native PyCairo renderer executes cleanly in color AND monochrome pattern mode
    for mono in (False, True):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 640, 426)
        rinfo = render_vdi_metafile_full(cairo.Context(surf), opt_pts, 640, 426, mono_pattern_mode=mono)
        assert rinfo["primitives_drawn"] >= 10


def test_compositor_mfdb_speedup_dirty_clip_undo_and_pt2_roundtrip(tmp_path: Path) -> None:
    events = [
        {"seq": i + 1, "model": f"m{i % 3}", "item_id": f"q{i // 3}", "is_correct": (i % 2 == 0),
         "a_tau": 1 + (i % 2), "phi4": 0.65, "margin": 0.30, "latency_ms": 80 + i}
        for i in range(24)
    ]
    deck = build_quickstart_research_deck(events, None, session_id="balma_test")
    comp = SlideProjectorCompositor()

    # Add Plane-2 interactive annotations + verify Undo/Redo & MU_M1 cursor forms
    skey = deck.slides[0].name
    comp.push_undo_snapshot(skey)
    comp.get_overlays(skey).append(
        SlideOverlayObject(obj_id="O1", kind="rect", nx=0.10, ny=0.15, nw=0.25, nh=0.18, label="Zone A", color="pink")
    )
    assert len(comp.get_overlays(skey)) == 1
    assert comp.hit_test_overlay(skey, 1000, 560, 150, 120) == 0
    assert comp.resolve_cursor_form(skey, 1000, 560, -5, 10) == MOUSE_ARROW
    assert comp.resolve_cursor_form(skey, 1000, 560, 150, 120, active_tool="select", selected_idx=0) == MOUSE_FLAT_HAND
    assert comp.resolve_cursor_form(skey, 1000, 560, 100, 84, active_tool="select", selected_idx=0) == MOUSE_POINTING_HAND
    assert comp.resolve_cursor_form(skey, 1000, 560, 500, 300, active_tool="rect") == MOUSE_THIN_CROSSHAIR
    assert comp.resolve_cursor_form(skey, 1000, 560, 500, 300, active_tool="text") == MOUSE_TEXT_BAR
    assert comp.resolve_cursor_form(skey, 1000, 560, 500, 300, busy=True) == MOUSE_HOURGLASS

    assert comp.undo(skey) is True and len(comp.get_overlays(skey)) == 0
    assert comp.redo(skey) is True and len(comp.get_overlays(skey)) == 1

    # Plane 1 MFDB cache hit + double rc_intersect dirty-rect partial blit
    t0 = time.perf_counter()
    base, hit1 = comp.get_or_render_base_slide(
        "s0", 960, 540, lambda cr, w, h: render_deck_slide(cr, w, h, deck, 0, events, None)
    )
    cold_ms = (time.perf_counter() - t0) * 1000.0
    assert hit1 is False

    base2, hit2 = comp.get_or_render_base_slide(
        "s0", 960, 540, lambda cr, w, h: render_deck_slide(cr, w, h, deck, 0, events, None)
    )
    assert hit2 is True and base2 is base

    out_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 960, 540)
    res_dirty = comp.composite_frame(
        cairo.Context(out_surf),
        base2,
        skey,
        was_cache_hit=True,
        selected_idx=0,
        dirty_rects=[GRect(90, 75, 260, 120)],
    )
    assert res_dirty["dirty_savings_pct"] > 90.0
    assert res_dirty["elapsed_ms"] < max(cold_ms, 5.0)

    # C99 vro_cpyfm S_XOR_D Slide X-Ray Diff
    base_b, _ = comp.get_or_render_base_slide(
        "s1", 960, 540, lambda cr, w, h: render_deck_slide(cr, w, h, deck, 1, events, None)
    )
    diff_surf, dinfo = comp.diff_surfaces_vro_cpyfm(base, base_b, logic_op=ROP_S_XOR_D)
    assert diff_surf.get_width() == 960
    assert dinfo["changed_pixels"] > 0 and dinfo["diff_pct"] > 0.0

    # Compile full deck + Plane-2 annotations -> 1990 .PTP/.PTS and reload natively
    manifest = compile_deck_to_pt2_optimized(
        deck, tmp_path, events=events, overlays_by_slide={skey: comp.get_overlays(skey)}, deck_name="BALMAOPT"
    )
    assert manifest["ptp_verified"] is True
    assert manifest["slide_count"] == 4
    assert manifest["overall_dedup_pct"] > 0.0
    loaded = load_ptp_deck_native(Path(manifest["ptp_path"]))
    assert loaded["resolved_slide_count"] == 4


def test_gtk3_unified_presentation_team_studio_smoke(tmp_path: Path) -> None:
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk  # type: ignore
    from caustic.gem_pt_studio import GemPresentationTeamStudio

    studio = GemPresentationTeamStudio()
    assert studio.widget is not None
    assert studio.compositor.kernel.backend_mode == "c99_ffi"
    assert len(studio._filmstrip_cards) == 4

    # Selecting slides must NOT rebuild thumbnails (100% cache reuse!)
    misses_before = studio.compositor.telemetry.thumb_misses
    studio.select_slide(1)
    studio.select_slide(2)
    studio.select_slide(0)
    assert studio.compositor.telemetry.thumb_misses == misses_before

    # Compile deck via Studio and toggle XOR Diff & Mono 1-Bit cleanly
    m = studio.compile_active_deck_to_pt2(out_dir=tmp_path / "pt2")
    assert m["ptp_verified"] is True
    studio.toggle_mono_mode()
    studio.toggle_xor_diff()
    studio.toggle_xor_diff()
    studio.toggle_mono_mode()

    # Export PDF via Studio
    pdf_out = tmp_path / "studio_export.pdf"
    pdf_res = studio._export_pdf(out_path=pdf_out)
    assert pdf_res is not None and pdf_out.is_file() and pdf_out.stat().st_size > 1000

    # Load compiled .PTP right back into Studio natively
    loaded = studio.load_ptp_or_gem_path(Path(m["ptp_path"]))
    assert loaded["resolved_slide_count"] == 4
    assert studio._source_mode == "ptp"
