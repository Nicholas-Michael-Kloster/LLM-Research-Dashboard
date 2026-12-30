"""Comprehensive verification suite for Track 3 GEM Books Build:

  A. Tier 0 Live Bug Fixes (#3 Artline BezierPath.segments & #4 WordchartBlock col1/col2)
  B. Zero-Heap Freestanding C99 VDI 3.1 / FSM-GDOS / NVDI / GSX Engine + Python Bridge
  C. Binary Codec Parity (152B GEM/3.1 font, 9-word grayscale .IMG, RCS .DFN + LOCKED CI,
     Appendix C v_write_meta 10/49/50/51/80/81 + .OUT + .LIS, FNTMERGE WTABLES.WID + .AFM +
     Bitstream aa..es/a..v + .CNF + ASSIGN.SYS + NVDI.INF + PRINTMON, HiJaak bidirectional
     vector/raster interchange)
"""
from __future__ import annotations

from pathlib import Path
import struct
import subprocess

import cairo
import pytest

from caustic.gem_artline_studio import (
    ArtlineScene,
    BezierPath,
    TextWarpSpec,
    build_halbwachs_wrapper_scene,
)
from caustic.gem_formats.font_merge import (
    BITSTREAM_DEVICE_KEYS,
    BITSTREAM_TYPEFACE_KEYS,
    FONT_MERGE_CONSTITUTIONAL,
    NVDI_FIVE_CACHES,
    PrintMonSpooler,
    afm_to_width_entry,
    build_fontware_filename,
    compile_wtables_wid,
    parse_afm,
    parse_assign_sys,
    parse_nvdi_inf,
    parse_printer_cnf,
    read_wtables_wid,
    resolve_fontware_filename,
    serialize_printer_cnf,
    validate_nvdi_inf,
)
from caustic.gem_formats.interchange import (
    ALDUS_PLACEABLE_MAGIC,
    DOS_EPS_MAGIC,
    HIJAAK_CONSTITUTIONAL,
    decode_gem_img_pixels,
    dxf_to_gem,
    eps_to_gem,
    gem_to_dxf,
    gem_to_eps,
    gem_to_svg,
    gem_to_wmf,
    hijaak_convert,
    img_to_pcx,
    img_to_png,
    img_to_tiff,
    pcx_to_img,
    png_to_img,
    svg_to_gem,
    tiff_to_img,
    wmf_to_gem,
)
from caustic.gem_formats.metafile import (
    decode_gem_metafile,
    meta_record,
    parse_gem_out_document,
    parse_output_lis,
    read_gem_document,
    serialize_gem_out_document,
    serialize_output_lis,
    v_meta_extents_record,
    vm_compound_area_record,
    vm_filename_record,
    vm_group_record,
    vm_no_line_record,
    vm_shadow_record,
    write_gem,
)
from caustic.gem_formats.rasters_and_fonts import (
    compile_gem_rsc,
    decode_gem_font,
    decode_gem_img,
    decode_rcs_dfn,
    encode_gem_img_rle,
    encode_rcs_dfn,
    verify_rsc_locked_invariant,
)
from caustic.gem_formats.studio_bridge import (
    export_artline_gem_formats,
    export_wordchart_pts_and_gem,
)
from caustic.gem_vdi import (
    GEM_VDI_CONSTITUTIONAL,
    GemVdiEngine,
    VDI_DEV_IMG_RASTER,
    VDI_DEV_MEMORY_OFFSCREEN,
    VDI_DEV_METAFILE_GEM,
    VDI_DEV_PRINTER_MONO1,
    VDI_DEV_SCREEN_ARGB32,
    VDI_DEV_SVG_VECTOR,
    VDI_ESC_CLEAR_DISP_LIST,
    VDI_ESC_CURADDRESS,
    VDI_ESC_CURDOWN,
    VDI_ESC_CURHOME,
    VDI_ESC_CURLEFT,
    VDI_ESC_CURRIGHT,
    VDI_ESC_CURTEXT,
    VDI_ESC_CURUP,
    VDI_ESC_DSPCUR,
    VDI_ESC_EEOL,
    VDI_ESC_EEOS,
    VDI_ESC_ENTER_CUR,
    VDI_ESC_EXIT_CUR,
    VDI_ESC_HARDCOPY,
    VDI_ESC_OUTPUT_WINDOW,
    VDI_ESC_Q_CURADDRESS,
    VDI_ESC_Q_TABSTATUS,
    VDI_ESC_RMCUR,
    VDI_ESC_RVOFF,
    VDI_ESC_RVON,
    VDI_FIS_HATCH,
    VDI_FIS_SOLID,
    VDI_MD_REPLACE,
    VDI_WM_COMPOUND_END,
    VDI_WM_COMPOUND_START,
    VDI_WM_COORDS,
    VDI_WM_GROUP,
    VDI_WM_NO_LINE,
    VDI_WM_PAGESIZE,
    VDI_WM_SHADOW_OFF,
    VDI_WM_SHADOW_ON,
)
from caustic.gem_vdi_metafile import (
    parse_gem_metafile_bytes,
    render_gem_metafile_to_context,
    render_gem_out_document_to_context,
)
from caustic.gem_wordchart_studio import (
    WordchartBlock,
    WordchartDocument,
    build_wordchart_from_telemetry,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
C99_DIR = REPO_ROOT / "native" / "c99"


# ===========================================================================
# A. Tier 0 Live Bug Fixes (#3 Artline BezierPath.segments & #4 WordchartBlock)
# ===========================================================================


def test_bug3_artline_bezier_segments_export_never_drops_paths(tmp_path: Path) -> None:
    """Bug #3: ArtlineScene with M/L/Q/C/Z BezierPaths must emit ALL vector geometry."""
    scene = ArtlineScene(
        title="Bezier Geometry Test",
        width=640,
        height=400,
        paths=[
            BezierPath.from_rect("rect1", 20, 20, 120, 80, stroke_width=2.0),
            BezierPath.from_circle("circ1", 240, 120, 45),
            BezierPath.from_cubic("cub1", 40, 260, 120, 160, 260, 340, 380, 240),
            BezierPath(
                path_id="quad1",
                segments=[("M", (420.0, 60.0)), ("Q", (500.0, 180.0, 580.0, 60.0)), ("L", (580.0, 160.0)), ("Z", ())],
                closed=True,
                fill_rgba=(0.15, 0.42, 0.92, 1.0),
            ),
        ],
        warps=[TextWarpSpec(text="ARTLINE VDI", x=80, y=350)],
    )
    res = export_artline_gem_formats(scene, tmp_path, stem="bezier_test")
    assert res["ok"] is True
    assert res["emitted_paths"] == 4
    gem_b = Path(res["gem_path"]).read_bytes()
    meta = decode_gem_metafile(gem_b)
    assert meta["eof_marker"] is True
    assert meta["top_opcodes"].get("v_pline", 0) >= 4
    doc = read_gem_document(gem_b)
    vector_objs = [o for o in doc["objects"] if o["kind"] in ("quill", "sketch", "line")]
    assert len(vector_objs) >= 4
    eps_txt = Path(res["eps_path"]).read_text(encoding="utf-8")
    coo_txt = Path(res["coo_path"]).read_text(encoding="utf-8")
    assert eps_txt.count("lineto") >= 50
    assert coo_txt.count("lineto") >= 50

    # Halbwachs wrapper scene has 6+ BezierPaths: zero paths may be dropped
    hw_scene = build_halbwachs_wrapper_scene("Wrapper P'", "P", "B")
    res_hw = export_artline_gem_formats(hw_scene, tmp_path, stem="halbwachs_test")
    assert res_hw["emitted_paths"] == len(hw_scene.paths) and res_hw["emitted_paths"] >= 5


def test_bug4_wordchart_pts_emits_formatted_columns_not_repr(tmp_path: Path) -> None:
    """Bug #4: WordchartBlock col1/col2 must export real formatted column text, never repr()."""
    wc = WordchartDocument(
        blocks=[
            WordchartBlock(style_name="TITLE", col1="GEM VDI 3.1 CALIBRATION SUMMARY"),
            WordchartBlock(style_name="SUBTITLE", col1="Advisory Computational Telemetry"),
            WordchartBlock(style_name="BODY TEXT 2", col1="Qwen3-8B", col2="94.2% acc"),
            WordchartBlock(style_name="BODY TEXT 2", col1="Gemma4-E4B", col2="91.8% acc"),
            WordchartBlock(style_name="FOOTER", col1="SHA-384 Verified", col2="Advising Only"),
        ]
    )
    res = export_wordchart_pts_and_gem(wc, tmp_path, stem="WCCOLS")
    assert res["ok"] is True
    assert "WordchartBlock(" not in res["title"]
    assert "GEM VDI 3.1 CALIBRATION SUMMARY" in res["title"]
    meta = decode_gem_metafile(Path(res["pts_path"]).read_bytes())
    joined = " || ".join(meta["text_samples"])
    assert "WordchartBlock(" not in joined
    assert "Qwen3-8B" in joined and "94.2% acc" in joined
    assert "Gemma4-E4B" in joined and "91.8% acc" in joined

    # Also verify empty telemetry default WordchartDocument produces zero repr() leakage
    wc_default = build_wordchart_from_telemetry([], None)
    res2 = export_wordchart_pts_and_gem(wc_default, tmp_path, stem="WCDEF")
    meta2 = decode_gem_metafile(Path(res2["pts_path"]).read_bytes())
    assert all("WordchartBlock(" not in s for s in meta2["text_samples"])


# ===========================================================================
# B. Zero-Heap Freestanding C99 VDI 3.1 / FSM-GDOS / NVDI / GSX Engine
# ===========================================================================


def test_c99_freestanding_nm_u_zero_ceiling_and_asan_ubsan(tmp_path: Path) -> None:
    """Directly invoke gcc matching Makefile flags (no make collision): nm -u == 0, <= 81920 B, ASan+UBSan."""
    obj = tmp_path / "gem_vdi.o"
    bin_path = tmp_path / "test_gem_vdi"
    subprocess.run(
        [
            "gcc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror",
            "-ffreestanding", "-nostdlib", "-fno-tree-loop-distribute-patterns",
            "-Wpedantic", "-c", str(C99_DIR / "gem_vdi.c"), "-o", str(obj),
        ],
        check=True,
    )
    nm = subprocess.run(["nm", "-u", str(obj)], capture_output=True, text=True, check=True)
    undef_lines = [ln for ln in nm.stdout.splitlines() if ln.strip()]
    assert len(undef_lines) == 0, f"Unexpected undefined symbols: {undef_lines}"

    sz_out = subprocess.run(["size", str(obj)], capture_output=True, text=True, check=True).stdout
    text_bytes = int(sz_out.splitlines()[1].split()[0])
    assert text_bytes <= 81920, f"gem_vdi.o text {text_bytes} B exceeds 81920 B ceiling"

    subprocess.run(
        [
            "gcc", "-std=c99", "-O2", "-g", "-fsanitize=address,undefined",
            "-Wall", "-Wextra", "-Werror", "-Wpedantic",
            str(C99_DIR / "gem_vdi.c"), str(C99_DIR / "test_gem_vdi.c"),
            "-o", str(bin_path),
        ],
        check=True,
    )
    run = subprocess.run([str(bin_path)], capture_output=True, text=True, check=True)
    assert "PASS: libgem_vdi freestanding C99 suite" in run.stdout
    assert "17/17 sections" in run.stdout


def test_vdi_cellarray_and_vq_cellarray_across_all_drivers() -> None:
    eng = GemVdiEngine()
    mat = [[2, 3, 4, 5], [6, 7, 1, 2], [3, 4, 5, 6]]

    # 1. ARGB32 screen round-trip
    wk = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, 160, 120)
    eng.v_clrwk(wk.handle)
    eng.v_cellarray(wk.handle, 16, 16, 79, 63, mat)
    q = eng.vq_cellarray(wk.handle, 16, 16, 79, 63, 4, 3)
    assert q["status"] == 0 and q["el_used"] == 4 and q["rows_used"] == 3
    assert q["matrix"] == mat
    fb_sha = eng.framebuffer_sha384(wk.handle)
    eng.close_workstation(wk.handle)

    # 2. Metafile record + bit-exact replay
    wm = eng.open_workstation(VDI_DEV_METAFILE_GEM, 160, 120)
    eng.v_clrwk(wm.handle)
    eng.v_cellarray(wm.handle, 16, 16, 79, 63, mat)
    meta_b = eng.close_workstation(wm.handle)
    wr = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, 160, 120)
    assert eng.replay_metafile(wr.handle, meta_b) >= 2
    assert eng.framebuffer_sha384(wr.handle) == fb_sha
    eng.close_workstation(wr.handle)

    # 3. SVG driver emits cell <rect> grid
    ws = eng.open_workstation(VDI_DEV_SVG_VECTOR, 160, 120)
    eng.v_cellarray(ws.handle, 16, 16, 79, 63, mat)
    svg = eng.close_workstation(ws.handle).decode("utf-8")
    assert svg.count("<rect ") >= 12

    # 4. 1-bit Mono printer driver
    wp = eng.open_workstation(VDI_DEV_PRINTER_MONO1, 160, 120)
    eng.v_clrwk(wp.handle)
    eng.v_cellarray(wp.handle, 16, 16, 79, 63, [[1, 0], [0, 1]])
    qm = eng.vq_cellarray(wp.handle, 16, 16, 79, 63, 2, 2)
    assert qm["status"] == 0 and qm["matrix"] == [[1, 0], [0, 1]]
    eng.close_workstation(wp.handle)


def test_vdi_gks_logical_inputs_and_request_vs_sample_modes() -> None:
    eng = GemVdiEngine()
    wk = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, 200, 160)
    h = wk.handle

    # Request mode (1) for all 4 GKS input classes
    for dev in (1, 2, 3, 4):
        assert eng.vsin_mode(h, dev, 1) == 1
        assert eng.vqin_mode(h, dev) == 1
    eng.set_input_state(h, 42, 84, buttons=1, key_shift=0)
    eng.set_gks_input(h, valuator_val=88, valuator_status=2, choice_key=3, choice_status=1, text="HELLO", str_status=1)

    loc = eng.v_locator(h)
    assert loc["ptsout"] == [42, 84] and loc["intout"][0] == 0x21
    val = eng.v_valuator(h)
    assert val["intout"][0] == 88 and len(val["intout"]) == 2
    ch = eng.v_choice(h)
    assert ch["intout"] == [3]
    st = eng.v_string(h, 16)
    assert st["text"] == "HELLO"

    # Sample mode (2) returns empty when no pending event
    for dev in (1, 2, 3, 4):
        assert eng.vsin_mode(h, dev, 2) == 2
    eng.set_gks_input(h, valuator_val=88, valuator_status=0, choice_key=3, choice_status=0, text="HELLO", str_status=0)
    assert eng.v_valuator(h)["intout"] == []
    assert eng.v_choice(h)["intout"] == []
    assert eng.v_string(h, 16)["text"] == ""
    eng.close_workstation(h)


def test_vdi_escapes_vqt_justified_interrupt_hooks_and_gem31_precision() -> None:
    eng = GemVdiEngine()
    wk = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, 320, 240)
    vwk = eng.open_virtual_workstation(wk.handle)
    h = wk.handle

    # vqt_justified (132)
    offs = eng.vqt_justified(h, 10, 40, "GEM 3.1 VDI", 160, 1, 0)
    assert len(offs) == len("GEM 3.1 VDI")
    assert sum(dx for dx, _dy in offs) == 160

    # Escape 5-2..19 alpha cursor & hardcopy
    assert eng.v_escape(h, VDI_ESC_ENTER_CUR)["status"] == 0
    assert eng.v_escape(h, VDI_ESC_CURADDRESS, intin=(4, 7))["status"] == 0
    assert eng.v_escape(h, VDI_ESC_CURUP)["status"] == 0
    assert eng.v_escape(h, VDI_ESC_CURLEFT)["status"] == 0
    assert eng.v_escape(h, VDI_ESC_CURDOWN)["status"] == 0
    assert eng.v_escape(h, VDI_ESC_CURRIGHT)["status"] == 0
    assert eng.v_escape(h, VDI_ESC_Q_CURADDRESS)["intout"] == [4, 7]
    assert eng.v_escape(h, VDI_ESC_CURTEXT, intin=[ord(c) for c in "OK"])["status"] == 0
    assert eng.v_escape(h, VDI_ESC_RVON)["status"] == 0
    assert eng.v_escape(h, VDI_ESC_RVOFF)["status"] == 0
    assert eng.v_escape(h, VDI_ESC_EEOL)["status"] == 0
    assert eng.v_escape(h, VDI_ESC_EEOS)["status"] == 0
    assert eng.v_escape(h, VDI_ESC_CURHOME)["status"] == 0
    assert eng.v_escape(h, VDI_ESC_Q_TABSTATUS)["intout"] == [0]
    assert eng.v_escape(h, VDI_ESC_HARDCOPY)["status"] == 0
    assert eng.v_escape(h, VDI_ESC_DSPCUR, ptsin=(50, 60))["status"] == 0
    assert eng.v_escape(h, VDI_ESC_RMCUR)["status"] == 0
    assert eng.v_escape(h, VDI_ESC_EXIT_CUR)["status"] == 0

    # Escapes 21, 22, 24, 27, 28, 29, 32, 98, 99, 100, 102, 0x4844, 0x4845
    assert eng.v_escape(h, VDI_ESC_OUTPUT_WINDOW, ptsin=(0, 0, 319, 63))["status"] == 0
    assert eng.v_escape(h, VDI_ESC_CLEAR_DISP_LIST)["status"] == 0
    scan = eng.vq_scan(h)
    assert scan["g_slice"] == 64 and scan["g_page"] == 4 and scan["div_fac"] == 1
    assert eng.v_orient(h, 1) == 1
    assert eng.v_copies(h, 4) == 4
    assert eng.v_tray(h, 2, 1) == (2, 1)
    assert eng.v_ps_halftone(h, 2, 450, 133) == (2, 450, 133)
    eng.v_meta_extents(h, 0, 0, 319, 239)
    for wm_args in (
        (VDI_WM_PAGESIZE, 2100, 2970),
        (VDI_WM_COORDS, 0, 239, 319, 0),
        (VDI_WM_GROUP, 1, 7),
        (VDI_WM_NO_LINE, 1),
        (VDI_WM_NO_LINE, 0),
        (VDI_WM_SHADOW_ON, 5, 5),
        (VDI_WM_SHADOW_OFF,),
        (VDI_WM_COMPOUND_START,),
        (VDI_WM_COMPOUND_END,),
        (VDI_WM_GROUP, 0, 7),
    ):
        assert eng.v_write_meta(h, *wm_args)["status"] == 0
    eng.vm_filename(h, "PLATE01.GEM")
    assert eng.vs_bkcolor(h, 8) == 0
    eng.v_setrgbi(h, 123, 456, 789, 10)
    assert eng.vq_color(h, 10) == (123, 456, 789)
    assert eng.v_topbot(h, 12, 76) == (12, 76)

    # Physical-workstation interrupt vector hooks (118, 125, 126, 127)
    events: list[tuple[str, int, int]] = []
    r_tim = eng.vex_timv(vwk.handle, lambda a, b: events.append(("tim", a, b)))
    assert r_tim["tick_ms"] == 50
    eng.vex_butv(vwk.handle, lambda a, b: events.append(("but", a, b)))
    eng.vex_motv(vwk.handle, lambda a, b: events.append(("mot", a, b)))
    eng.vex_curv(vwk.handle, lambda a, b: events.append(("cur", a, b)))
    eng.fire_timer_tick(h, 9)
    eng.set_input_state(h, 111, 222, buttons=2, key_shift=0)
    assert ("tim", 9, 50) in events
    assert ("but", 2, 0) in events
    assert ("mot", 111, 222) in events
    assert ("cur", 111, 222) in events
    eng.vex_timv(vwk.handle, None)
    eng.vex_butv(vwk.handle, None)
    eng.vex_motv(vwk.handle, None)
    eng.vex_curv(vwk.handle, None)

    # GEM/3.1 precision vectors & attributes
    arena = eng.v_set_app_buff(h, 256)
    assert eng.v_bez_qual(h, 15) == 15
    r_lo = eng.v_bez(h, [(10, 100), (60, 10), (160, 190), (220, 100)], [1, 0, 0, 0])
    assert eng.v_bez_qual(h, 95) == 95
    r_hi = eng.v_bez(h, [(10, 100), (60, 10), (160, 190), (220, 100)], [1, 0, 0, 0])
    assert r_hi["totpts"] >= r_lo["totpts"] and arena[0] == 10
    eng.v_set_app_buff(h, 0)
    eng.v_etext(h, 20, 80, "GEM", [(10, 0), (12, 2), (10, 0)])
    assert eng.vs_grayoverride(h, 500) == 500
    assert eng.v_pat_rotate(h, 270) == 270
    assert eng.vsf_xperimeter(h, 2, 5) == 2
    eng.v_bar(h, 20, 20, 70, 70)
    eng.vs_grayoverride(h, -1)
    eng.v_pat_rotate(h, 0)
    eng.vsf_xperimeter(h, 1, 1)
    loaded, free_slots = eng.vst_ex_load_fonts(h)
    assert loaded >= 3 and free_slots == 16 - loaded

    # Jump-point disconnected multi-polygon
    eng.v_clrwk(h)
    eng.vsf_interior(h, VDI_FIS_SOLID)
    eng.vsf_color(h, 4)
    eng.v_fillarea_jumps(
        h,
        [(10, 10), (40, 10), (40, 40), (10, 40), (120, 10), (150, 10), (150, 40), (120, 40)],
        [4],
    )
    assert eng.v_get_pixel(h, 25, 25)[1] == 4
    assert eng.v_get_pixel(h, 135, 25)[1] == 4
    assert eng.v_get_pixel(h, 80, 25)[1] == 0

    eng.close_virtual_workstation(vwk.handle)
    eng.close_workstation(h)


def test_vdi_fsm_gdos_nvdi_and_memory_img_device_bands() -> None:
    eng = GemVdiEngine()
    wk = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, 240, 160)
    h = wk.handle

    prev_err, err_var = eng.vst_error(h, 2)
    assert prev_err == 0 and err_var.value == 0
    assert eng.vst_arbpt(h, 14)[0] == 14
    assert eng.vst_setsize(h, 12)[0] == 12
    assert eng.vst_skew(h, -200) == -200
    assert eng.vst_skew(h, 1500) == 900  # clamped to +900 tenths-deg
    adv = eng.vqt_advance(h, "A")
    assert adv["x_adv"] > 0 and 0 <= adv["x_rem"] < 16384
    fext = eng.vqt_f_extent(h, "NVDI")
    assert fext[2] > 20 and fext[5] >= 14
    eng.v_ftext(h, 16, 48, "NVDI")

    outline = eng.v_getoutline(h, "A", 32)
    assert outline["count"] == 7 and len(outline["points"]) == 7
    eng.v_bez(h, outline["points"], outline["bezarr"])
    eng.v_killoutline(h)

    # Negative point mirrors X advance
    assert eng.vst_arbpt(h, -12)[0] == 12
    assert eng.vqt_advance(h, "A")["x_adv"] < 0

    # Persistent glyph cache save/flush/load/cachesize
    assert eng.vqt_cachesize(h, 0) > 0
    rc_s, snap, cnt = eng.v_savecache(h, 1024)
    assert rc_s == 0 and cnt >= 1 and snap[:4] == b"GCCH"
    assert eng.v_flushcache(h) == 0
    assert eng.v_loadcache(h, snap, append=False) == 0
    # Corrupt cache load triggers non-blocking vst_error variable!
    assert eng.v_loadcache(h, b"BAD!", append=False) == -1
    assert err_var.value == -2

    # vqt_devinfo across ASSIGN.SYS bands
    assert eng.vqt_devinfo(h, 1) == {"device_id": 1, "open": True, "name": "SCREEN.SYS"}
    assert eng.vqt_devinfo(h, 61)["name"] == "MEMORY.SYS"
    assert eng.vqt_devinfo(h, 91)["name"] == "IMG.SYS"
    eng.close_workstation(h)

    # Device 61 (MEMORY.SYS) offscreen workstation
    wm = eng.open_workstation(VDI_DEV_MEMORY_OFFSCREEN, 64, 48)
    eng.v_clrwk(wm.handle)
    eng.vsf_interior(wm.handle, VDI_FIS_SOLID)
    eng.vsf_color(wm.handle, 2)
    eng.v_bar(wm.handle, 8, 8, 40, 32)
    assert eng.v_get_pixel(wm.handle, 20, 20)[1] == 2
    eng.close_workstation(wm.handle)

    # Device 91 (IMG.SYS) raster sink produces valid big-endian GEM .IMG RLE!
    wi = eng.open_workstation(VDI_DEV_IMG_RASTER, 64, 32)
    eng.v_clrwk(wi.handle)
    eng.vsf_interior(wi.handle, VDI_FIS_SOLID)
    eng.vsf_color(wi.handle, 1)
    eng.v_bar(wi.handle, 4, 4, 50, 24)
    img_bytes = eng.close_workstation(wi.handle)
    dec_img = decode_gem_img(img_bytes)
    assert dec_img["format"] == "GEM_IMG" and dec_img["dimensions"] == [64, 32]
    assert dec_img["planes"] == 1 and dec_img["rle"]["complete"] is True


# ===========================================================================
# C. Binary Codec Parity, Font Merge & HiJaak Interchange
# ===========================================================================


def _build_gem31_152b_font() -> bytes:
    """Build a synthetic 152-byte GEM/3.1 GDOS font header (paged + full_id + compressed_size)."""
    buf = bytearray(220)
    struct.pack_into("<HH", buf, 0, 22, 12)
    buf[4:16] = b"SwissGEM31\x00\x00"
    flags = 0x0008 | 0x0010 | 0x2000  # MONOSPACE | PAGED_FONT | FULL_ID
    struct.pack_into("<16H", buf, 36, 65, 67, 10, 8, 6, 2, 2, 8, 8, 0, 0, 1, 1, 0x5555, 0x5555, flags)
    struct.pack_into("<3I", buf, 68, 0, 152, 160)
    struct.pack_into("<HH", buf, 80, 4, 8)
    struct.pack_into("<I", buf, 88, 0x00001234)  # next_sect
    struct.pack_into("<H", buf, 110, 0x5016)     # full_id
    struct.pack_into("<H", buf, 150, 48)         # compressed_size
    struct.pack_into("<4H", buf, 152, 0, 8, 16, 24)
    return bytes(buf)


def _build_gem20_88b_font() -> bytes:
    buf = bytearray(128)
    struct.pack_into("<HH", buf, 0, 14, 10)
    buf[4:11] = b"Gem20\x00\x00"
    struct.pack_into("<16H", buf, 36, 65, 67, 6, 5, 4, 1, 1, 8, 8, 0, 0, 1, 1, 0x5555, 0x5555, 0x08)
    struct.pack_into("<3I", buf, 68, 0, 88, 96)
    struct.pack_into("<HH", buf, 80, 4, 8)
    struct.pack_into("<4H", buf, 88, 0, 8, 16, 24)
    return bytes(buf)


def test_gem31_152b_font_9word_grayscale_img_and_rcs_dfn_locked_ci() -> None:
    # 1. 152-byte GEM/3.1 font + 88-byte GEM 2.0 backwards compatibility
    f31 = decode_gem_font(_build_gem31_152b_font())
    assert f31["header_version"] == "GEM_3_1_152B" and f31["header_bytes"] == 152
    assert f31["is_paged"] is True and f31["has_full_id"] is True
    assert f31["next_sect"] == 0x00001234 and f31["full_id"] == 0x5016 and f31["compressed_size"] == 48
    assert "PAGED_FONT" in f31["flags"] and "FULL_ID" in f31["flags"]

    f20 = decode_gem_font(_build_gem20_88b_font())
    assert f20["header_version"] == "GEM_2_0_88B" and f20["header_bytes"] == 88
    assert f20["next_sect"] is None and f20["full_id"] is None

    # 2. 9-word GEM/3.1 grayscale .IMG + 8-word backwards compatibility
    grid = [[(x + y) % 16 for x in range(16)] for y in range(8)]
    img_gray = encode_gem_img_rle(16, 8, grid, planes=4, grayscale=True)
    dec_g = decode_gem_img(img_gray)
    assert dec_g["header_words"] == 9 and dec_g["gem31_extended_header"] is True
    assert dec_g["grayscale_flag"] is True and dec_g["rle"]["complete"] is True
    img_std = encode_gem_img_rle(16, 8, grid, planes=4, grayscale=False)
    dec_s = decode_gem_img(img_std)
    assert dec_s["header_words"] == 8 and dec_s["grayscale_flag"] is False

    # 3. RCS .DFN codec + LOCKED-mode invariant verifier
    spec_v1 = {
        "trees": [{
            "name": "MAIN_DLG",
            "objects": [
                {"name": "ROOT", "type": "G_BOX", "x": 0, "y": 0, "w": 40, "h": 12},
                {"name": "BTN_OK", "type": "G_BUTTON", "parent": 0, "text": "OK", "flags": ["SELECTABLE", "EXIT"], "x": 4, "y": 8, "w": 10, "h": 2},
                {"name": "LBL_HDR", "type": "G_STRING", "parent": 0, "text": "Calibration", "x": 4, "y": 2, "w": 20, "h": 1},
            ],
        }],
        "free_strings": ["Advisory Only"],
    }
    spec_copy_edit = {
        "trees": [{
            "name": "MAIN_DLG",
            "objects": [
                {"name": "ROOT", "type": "G_BOX", "x": 0, "y": 0, "w": 40, "h": 12},
                {"name": "BTN_OK", "type": "G_BUTTON", "parent": 0, "text": "Confirm", "flags": ["SELECTABLE", "EXIT"], "x": 4, "y": 8, "w": 10, "h": 2},
                {"name": "LBL_HDR", "type": "G_STRING", "parent": 0, "text": "Diagnostics", "x": 4, "y": 2, "w": 20, "h": 1},
            ],
        }],
        "free_strings": ["Advisory Only"],
    }
    spec_broken_shift = {
        "trees": [{
            "name": "MAIN_DLG",
            "objects": [
                {"name": "ROOT", "type": "G_BOX", "x": 0, "y": 0, "w": 40, "h": 12},
                {"name": "LBL_HDR", "type": "G_STRING", "parent": 0, "text": "Diagnostics", "x": 4, "y": 2, "w": 20, "h": 1},
                {"name": "BTN_OK", "type": "G_BUTTON", "parent": 0, "text": "Confirm", "flags": ["SELECTABLE", "EXIT"], "x": 4, "y": 8, "w": 10, "h": 2},
            ],
        }],
        "free_strings": ["Advisory Only"],
    }
    rsc1 = compile_gem_rsc(spec_v1)["rsc_bytes"]
    rsc2 = compile_gem_rsc(spec_copy_edit)["rsc_bytes"]
    rsc_bad = compile_gem_rsc(spec_broken_shift)["rsc_bytes"]

    dfn_b = encode_rcs_dfn([
        {"obj_idx": 0, "tree_idx": 0, "sym_type": "DIALOG_TREE", "name": "MAIN_DLG"},
        {"obj_idx": 1, "tree_idx": 0, "sym_type": "OBJECT", "name": "BTN_OK"},
        {"obj_idx": 2, "tree_idx": 0, "sym_type": "OBJECT", "name": "LBL_HDR"},
    ])
    dfn_dec = decode_rcs_dfn(dfn_b)
    assert dfn_dec["symbol_count"] == 3 and dfn_dec["symbols"][1]["name"] == "BTN_OK"

    ok_check = verify_rsc_locked_invariant(rsc1, rsc2, dfn_bytes=dfn_b)
    assert ok_check["locked_invariant_ok"] is True
    assert len(ok_check["text_edits"]) == 2 and ok_check["dfn_symbols_checked"] == 3

    bad_check = verify_rsc_locked_invariant(rsc1, rsc_bad, dfn_bytes=dfn_b)
    assert bad_check["locked_invariant_ok"] is False and len(bad_check["violations"]) >= 2


def test_appendix_c_write_meta_scene_graph_out_compound_and_lis_queue(tmp_path: Path) -> None:
    # Build .GEM with Appendix C 5/99 sub-opcodes 10, 49, 50/51, 80/81 + 5/98 + 5/100
    hdr = struct.pack("<H14h", 0xFFFF, 15, 400, 2, 0, 0, 400, 300, 2540, 1905, 0, 300, 400, 0, 0)
    body = bytearray(hdr)
    body += v_meta_extents_record(0, 0, 400, 300)
    body += vm_filename_record("SCENE_C.GEM")
    body += vm_group_record(begin=True, group_id=42)
    body += vm_shadow_record(enabled=True, dx=6, dy=6)
    body += meta_record(23, integers=(1,))
    body += meta_record(25, integers=(4,))
    body += meta_record(11, points=((30, 30), (150, 120)), subcommand=1)  # v_bar with shadow
    body += vm_shadow_record(enabled=False)
    body += vm_no_line_record(enabled=True)
    body += meta_record(6, points=((10, 10), (200, 10)))  # suppressed by No-Line
    body += vm_no_line_record(enabled=False)
    body += vm_compound_area_record(begin=True)
    body += meta_record(9, points=((200, 40), (360, 40), (360, 200), (200, 200)))
    body += meta_record(9, points=((240, 80), (320, 80), (320, 160), (240, 160)))
    body += vm_compound_area_record(begin=False)
    body += vm_group_record(begin=False, group_id=42)
    body += struct.pack("<H", 0xFFFF)
    gem_bytes = bytes(body)

    meta = decode_gem_metafile(gem_bytes)
    assert meta["write_meta_subops"]["vm_start_group"] == 1
    assert meta["write_meta_subops"]["vm_end_group"] == 1
    assert meta["write_meta_subops"]["vm_no_line"] == 2
    assert meta["write_meta_subops"]["vm_shadow_on"] == 1
    assert meta["write_meta_subops"]["vm_shadow_off"] == 1
    assert meta["write_meta_subops"]["vm_compound_area_start"] == 1
    assert meta["write_meta_subops"]["vm_compound_area_end"] == 1
    assert meta["meta_filenames"] == ["SCENE_C.GEM"]
    assert meta["meta_extents"] == [[0, 0, 400, 300]]

    atelier = read_gem_document(gem_bytes)
    assert atelier["objects"][0]["groupId"] == 42
    assert atelier["objects"][0]["shadow"] == {"dx": 6, "dy": 6}
    assert atelier["source_format"]["meta_filenames"] == ["SCENE_C.GEM"]

    # Render through PyCairo gem_vdi_metafile
    doc = parse_gem_metafile_bytes(gem_bytes, source_name="SCENE_C.GEM")
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 480, 360)
    rinfo = render_gem_metafile_to_context(cairo.Context(surf), doc, 480.0, 360.0)
    sg = rinfo["scene_graph_stats"]
    assert sg["groups_seen"] == 1
    assert sg["shadow_primitives"] >= 1
    assert sg["no_line_primitives"] >= 1
    assert sg["compound_areas_completed"] == 1
    assert sg["meta_filenames"] == ["SCENE_C.GEM"]

    # .OUT Compound-Document parse, serialize & render
    embed_gem = tmp_path / "PLATE.GEM"
    embed_gem.write_bytes(gem_bytes)
    out_raw = serialize_gem_out_document([
        {"kind": "text", "text": "Nuclide Research ||| Compound Document"},
        {"kind": "gem_embed", "x": 40, "y": 50, "w": 320, "h": 220, "path": "PLATE.GEM", "options": ["FIT"]},
        {"kind": "text", "text": "Figure 1: Embedded GEM VDI Metafile"},
    ])
    parsed_out = parse_gem_out_document(out_raw)
    assert parsed_out["embed_count"] == 1 and parsed_out["embeds"][0]["path"] == "PLATE.GEM"
    surf_out = cairo.ImageSurface(cairo.FORMAT_ARGB32, 480, 360)
    out_r = render_gem_out_document_to_context(cairo.Context(surf_out), parsed_out, 480.0, 360.0, base_dir=tmp_path)
    assert out_r["embeds_rendered"] == 1 and out_r["text_lines_drawn"] == 2 and out_r["missing_embeds"] == []

    # OUTPUT.APP 1..36-entry .LIS batch queue
    lis_text = serialize_output_lis(
        [{"path": f"SLIDE{i:02d}.GEM", "copies": 2 if i == 1 else 1, "pause": (i == 3), "device": "LASER"} for i in range(1, 37)],
        options={"DEVICE": "LASER", "ORIENT": "LANDSCAPE"},
    )
    lis_parsed = parse_output_lis(lis_text)
    assert lis_parsed["entry_count"] == 36
    assert lis_parsed["entries"][0]["copies"] == 2
    assert lis_parsed["entries"][2]["pause"] is True
    with pytest.raises(ValueError):
        serialize_output_lis([])
    with pytest.raises(ValueError):
        serialize_output_lis([f"S{i}.GEM" for i in range(37)])


def test_font_merge_wtables_afm_fontware_cnf_assign_nvdi_and_printmon(tmp_path: Path) -> None:
    assert FONT_MERGE_CONSTITUTIONAL["advisory_only"] is True
    assert len(BITSTREAM_TYPEFACE_KEYS) == 123  # complete aa..es
    assert "aa" in BITSTREAM_TYPEFACE_KEYS and "es" in BITSTREAM_TYPEFACE_KEYS
    assert len(BITSTREAM_DEVICE_KEYS) == 22     # complete a..v
    assert BITSTREAM_DEVICE_KEYS["b"]["xdpi"] == 300 and BITSTREAM_DEVICE_KEYS["v"]["xdpi"] == 91
    assert BITSTREAM_DEVICE_KEYS["q"]["xdpi"] == 300

    # Bitstream ttpppcdr.xxx bitmap filename builder & resolver (GEM/3 Fontware Guide App. B/C)
    fn = build_fontware_filename("aa", 12, charset="g", device_key="v", res_or_orient="p", ext="vga")
    assert fn == "aa012gvp.vga"
    resolved = resolve_fontware_filename(fn)
    assert resolved["typeface"]["family"] == "Swiss"
    assert resolved["point_size"] == 12 and resolved["xdpi"] == 91 and resolved["ydpi"] == 91

    # .AFM -> WidthTableEntry -> WTABLES.WID compile + read round-trip
    afm_sample = """StartFontMetrics 2.0
FontName Swiss721-Roman
FullName Swiss 721 Roman
FamilyName Swiss 721
Weight Regular
FontBBox -100 -250 1000 900
StartCharMetrics 4
C 32 ; WX 278 ; N space ; B 0 0 0 0 ;
C 65 ; WX 667 ; N A ; B 0 0 667 718 ;
C 86 ; WX 667 ; N V ; B 0 0 667 718 ;
C 111 ; WX 556 ; N o ; B 20 0 536 520 ;
EndCharMetrics
StartKernData
StartKernPairs 2
KPX A V -70
KPX V o -40
EndKernPairs
EndKernData
EndFontMetrics
"""
    afm = parse_afm(afm_sample)
    assert afm["font_name"] == "Swiss721-Roman" and afm["kern_pair_count"] == 2
    assert afm["kern_pairs"][("A", "V")] == -70
    entry = afm_to_width_entry(afm, font_id=14, point_size=12, first_ade=32, last_ade=126)
    compiled = compile_wtables_wid([entry])
    decoded = read_wtables_wid(compiled["data"])
    assert decoded["entry_count"] == 1 and decoded["sha384"] == compiled["sha384"]
    rt_e = decoded["entries"][0]
    assert rt_e.font_id == 14 and rt_e.widths_units[65 - 32] == 667
    assert rt_e.kerning_pairs[(65, 86)] == -70 and rt_e.kerning_pairs[(86, 111)] == -40

    # .CNF parser & serializer
    cnf_s = serialize_printer_cnf({"PRINTER": "HP LaserJet II", "PORT": "LPT1", "DPI": 300, "ORIENTATION": "LANDSCAPE"})
    cnf = parse_printer_cnf(cnf_s)
    assert cnf["printer"] == "HP LaserJet II" and cnf["dpi"] == 300 and cnf["orientation"] == "LANDSCAPE"

    # ASSIGN.SYS (p/r/R/S) + NVDI.INF 5-cache + CHECK_FONTS=1 validator
    (tmp_path / "SWISS12.VGA").write_bytes(_build_gem31_152b_font())
    assign_txt = """PATH = C:\\GEMSYS\\
01p SCREEN.SYS
SWISS12.VGA
21r PRINTER.SYS
31R META.SYS
61S MEMORY.SYS
91 IMG.SYS
"""
    asys = parse_assign_sys(assign_txt)
    assert asys["device_count"] == 5
    assert [d["flag"] for d in asys["devices"]] == ["p", "r", "R", "S", ""]
    assert [d["band"] for d in asys["devices"]] == ["screen", "printer", "metafile", "memory", "img_raster"]

    nvdi_txt = """CACHE_BITMAP=512
CACHE_VECTOR=256
CACHE_WIDTH=64
CACHE_KERNING=32
CACHE_MISC=64
CHECK_FONTS=1
"""
    nvdi = parse_nvdi_inf(nvdi_txt)
    assert set(nvdi["caches_kb"].keys()) == set(NVDI_FIVE_CACHES)
    assert nvdi["total_cache_kb"] == 928 and nvdi["check_fonts"] is True
    val_ok = validate_nvdi_inf(nvdi, assign_sys=asys, font_dir=tmp_path)
    assert val_ok["ok"] is True and val_ok["fonts_checked"] == 1
    # Missing font triggers CHECK_FONTS=1 error
    asys_missing = parse_assign_sys("01p SCREEN.SYS\nMISSING.FNT\n")
    val_bad = validate_nvdi_inf(nvdi, assign_sys=asys_missing, font_dir=tmp_path)
    assert val_bad["ok"] is False and any("MISSING.FNT" in e for e in val_bad["errors"])

    # PRINTMON bounded-memory export spooler
    spooler = PrintMonSpooler(max_memory_bytes=200)
    j1 = spooler.enqueue("PLATE1.GEM", b"A" * 120, device_id=21, copies=2)
    assert spooler.used_bytes == 120 and spooler.free_bytes == 80
    with pytest.raises(MemoryError):
        spooler.enqueue("TOO_BIG.GEM", b"B" * 100)
    j2 = spooler.enqueue("PLATE2.GEM", b"C" * 50)
    assert spooler.cancel_job(j2.job_id) is True
    receipts = spooler.drain()
    assert len(receipts) == 1 and receipts[0]["job_id"] == j1.job_id and receipts[0]["emitted_bytes"] == 240
    assert spooler.used_bytes == 0


def test_hijaak_bidirectional_vector_and_raster_interchange() -> None:
    assert HIJAAK_CONSTITUTIONAL["advisory_only"] is True

    # 1. Vector round-trips: .GEM <-> .SVG, .DXF, .EPS (+DOS TIFF preview & hex preview), .WMF (Aldus Placeable)
    src_doc = {
        "title": "HiJaak Vector Test",
        "canvas": {"width": 640, "height": 400},
        "layers": {"1": True},
        "objects": [
            {"id": "R1", "layer": 1, "kind": "rectangle", "x": 40, "y": 40, "w": 180, "h": 100, "stroke": "#0000ff", "fill": "#00ffff", "hollow": False, "width": 2},
            {"id": "L1", "layer": 1, "kind": "line", "x1": 40, "y1": 200, "x2": 320, "y2": 260, "stroke": "#ff0000", "fill": "#ffffff", "hollow": True, "width": 2},
            {"id": "C1", "layer": 1, "kind": "ellipse", "x": 380, "y": 60, "w": 100, "h": 100, "stroke": "#000000", "fill": "#ffff00", "hollow": True, "width": 1},
            {"id": "T1", "layer": 1, "kind": "text", "x": 40, "y": 340, "text": "HIJAAK GEM", "stroke": "#000000", "fill": "#000000", "fontSize": 14},
        ],
    }
    gem0 = write_gem(src_doc)

    # .GEM <-> .SVG (zero <ellipse>)
    svg_b = gem_to_svg(gem0)
    assert b"<ellipse" not in svg_b and b"HIJAAK GEM" in svg_b
    gem_from_svg = svg_to_gem(svg_b)
    assert decode_gem_metafile(gem_from_svg)["eof_marker"] is True

    # .GEM <-> .DXF (ASCII R12 ENTITIES)
    dxf_b = gem_to_dxf(gem0)
    assert b"AC1009" in dxf_b and b"ENTITIES" in dxf_b and b"HIJAAK GEM" in dxf_b
    gem_from_dxf = dxf_to_gem(dxf_b)
    assert len(read_gem_document(gem_from_dxf)["objects"]) >= 3

    # .GEM <-> .EPS (DOS EPS Binary TIFF Preview + ASCII hex preview)
    eps_bin = gem_to_eps(gem0, include_tiff_preview=True)
    assert eps_bin[:4] == DOS_EPS_MAGIC and b"II*\x00" in eps_bin
    gem_from_eps = eps_to_gem(eps_bin)
    assert len(read_gem_document(gem_from_eps)["objects"]) >= 3
    eps_hex = gem_to_eps(gem0, include_tiff_preview=False, include_hex_preview=True)
    assert b"%%BeginPreview:" in eps_hex

    # .GEM <-> .WMF (Aldus Placeable checksum verified)
    wmf_b = gem_to_wmf(gem0)
    assert struct.unpack_from("<I", wmf_b, 0)[0] == ALDUS_PLACEABLE_MAGIC
    gem_from_wmf = wmf_to_gem(wmf_b)
    assert len(read_gem_document(gem_from_wmf)["objects"]) >= 3

    # Unified hijaak_convert vector chain receipt
    conv_v = hijaak_convert(dxf_b, "DXF", "WMF")
    assert conv_v["ok"] is True and len(conv_v["dst_sha384"]) == 96 and conv_v["telemetry"]["hub"] == "GEM_VDI_V400"

    # 2. Raster pixel-exact round-trips: .IMG <-> .PCX, .TIFF, .PNG
    w, h = 24, 16
    pixels = [[(x * 3 + y * 5) % 16 for x in range(w)] for y in range(h)]
    img0 = encode_gem_img_rle(w, h, pixels, planes=4)
    assert decode_gem_img_pixels(img0)["pixels"] == pixels

    pcx_b = img_to_pcx(img0)
    assert pcx_b[0] == 0x0A
    assert decode_gem_img_pixels(pcx_to_img(pcx_b, planes=4))["pixels"] == pixels

    tiff_b = img_to_tiff(img0)
    assert tiff_b[:4] == b"II*\x00"
    assert decode_gem_img_pixels(tiff_to_img(tiff_b, planes=4))["pixels"] == pixels

    png_b = img_to_png(img0)
    assert png_b[:8] == b"\x89PNG\r\n\x1a\n"
    assert decode_gem_img_pixels(png_to_img(png_b, planes=4))["pixels"] == pixels

    # Cross-format raster chain via hijaak_convert
    c1 = hijaak_convert(pcx_b, "PCX", "TIFF")
    c2 = hijaak_convert(c1["data"], "TIFF", "PNG")
    c3 = hijaak_convert(c2["data"], "PNG", "IMG")
    assert c3["ok"] is True and c3["telemetry"]["rle_complete"] is True
    assert decode_gem_img_pixels(c3["data"])["pixels"] == pixels


def test_zero_em_dashes_and_constitutional_invariants_across_track3_files() -> None:
    """Confirm zero U+2014 em dashes across all 11 Track 3 files and all 7 constitutional invariants."""
    track3_files = [
        REPO_ROOT / "native/c99/gem_vdi.h",
        REPO_ROOT / "native/c99/gem_vdi.c",
        REPO_ROOT / "native/c99/test_gem_vdi.c",
        REPO_ROOT / "src/caustic/gem_vdi.py",
        REPO_ROOT / "src/caustic/gem_formats/rasters_and_fonts.py",
        REPO_ROOT / "src/caustic/gem_formats/metafile.py",
        REPO_ROOT / "src/caustic/gem_vdi_metafile.py",
        REPO_ROOT / "src/caustic/gem_formats/studio_bridge.py",
        REPO_ROOT / "src/caustic/gem_formats/font_merge.py",
        REPO_ROOT / "src/caustic/gem_formats/interchange.py",
        REPO_ROOT / "tests/test_gem_vdi_31_fsm_codecs.py",
    ]
    for fp in track3_files:
        txt = fp.read_text(encoding="utf-8")
        assert "\u2014" not in txt, f"U+2014 em dash found in {fp}"

    expected = {
        "advisory_only": True,
        "clinical_action_authorized": False,
        "cure_claim": False,
        "wet_lab_validation_required": True,
        "sentience_claimed": False,
        "zoe_clone_claimed": False,
        "l5_agi_qualified": False,
    }
    assert GEM_VDI_CONSTITUTIONAL == expected
    assert FONT_MERGE_CONSTITUTIONAL == expected
    assert HIJAAK_CONSTITUTIONAL == expected
