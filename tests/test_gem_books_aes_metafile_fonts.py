"""Comprehensive Verification Suite for Track 2 GEM Books Mathematical Formula Upgrades.

Covers every canonical Digital Research GEM / Atari AES 4.0 / Tim Oren / GEM/3 Fontware /
NVDI 3-5 / Metafile mathematical upgrade across:
  1. `src/caustic/gem_aes_vdi_wm.py` (canonical WK_* bitmasks + proportional permille slider math)
  2. `src/caustic/gem_aes_kernel.py` (WK_*, FL3DIND/BAK/ACT, objc_sysvar/AD3DVAL, wind_calc
     invertibility, slider helpers, align_x, x_mul_div, rc_constrain, form_center desk_y +
     OS_OUTLINED, FMD_FINISH SHADOWED, form_error negative GEMDOS translation, rsrc_obfix
     ob_width==80 -> desktop_w, form_do 0x8000 double-click mask, button_border_px, canonical
     GEM 2.0 xgrf_2box, MultiTOS 72x72 iconify grid, appl_getinfo 12/13, _IDT cookie,
     GEMDOS Mshrink, and WDIALOG fix31 on FntsFontSelector & PdlgPrintDialog)
  3. `src/caustic/gem_formats/metafile.py` (P0 canonical 3-pt v_circle & 4-pt v_arc/v_pieslice
     verified live via C99 gem_vdi_replay_metafile(), group sub-opcodes 10/11 + legacy decoder,
     32766 NDC safe upper bound, and micron physical aspect ratio scale)
  4. `src/caustic/gem_formats/font_merge.py` (verified GEM/3 Fontware Guide App. B/C tables,
     bitmap ttpppcdr.xxx + PostScript ttcd.xxx filenames, GEM/3.1 parenthesized .CNF + INI
     compat, WTABLES.WID 1..8 families & mandatory Swiss, ASSIGN.SYS tens endpoints + 81..89 Fax +
     GINSTALL transactional staging, and canonical NVDI 3/5 byte-unit cache keys + legacy compat)
"""
from __future__ import annotations

from pathlib import Path
import struct

import pytest

from caustic.gem_aes_kernel import (
    ACTBUTCOL,
    AD3DVAL,
    BACKGRCOL,
    FL3DACT,
    FL3DBAK,
    FL3DIND,
    FMD_FINISH,
    FMD_START,
    G_BOX,
    G_BUTTON,
    INDBUTCOL,
    LK3DACT,
    LK3DIND,
    OF_DEFAULT,
    OF_EXIT,
    OF_NONE,
    OF_SELECTABLE,
    OF_TOUCHEXIT,
    OS_NORMAL,
    OS_OUTLINED,
    OS_SHADOWED,
    PDLG_DEFAULT_BRIGHTNESS,
    PDLG_DEFAULT_CONTRAST,
    PDLG_DEFAULT_SCALE,
    PE_LOAD,
    SV_INQUIRE,
    SV_SET,
    WC_BORDER,
    WC_WORK,
    WF_HSLIDE,
    WF_HSLSIZE,
    WF_ICONIFY,
    WF_TOOLBAR,
    WF_UNICONIFY,
    WF_VSLIDE,
    WF_VSLSIZE,
    WF_WORKXYWH,
    WK_ALL,
    WK_CLOSER,
    WK_DNARROW,
    WK_FULLER,
    WK_HOTCLOSEBOX,
    WK_HSLIDE,
    WK_INFO,
    WK_LFARROW,
    WK_MOVER,
    WK_NAME,
    WK_RTARROW,
    WK_SIZER,
    WK_SMALLER,
    WK_UPARROW,
    WK_VSLIDE,
    WM_HSLID,
    WM_MOVED,
    WM_VSLID,
    FntsFontSelector,
    GemAes4WindowManager,
    GemAesKernelRuntime,
    GemApplBus,
    GemFormManager,
    GemObjcSysvarStore,
    GemObjectTree,
    GemResourceStore,
    GemdosProcessKernel,
    GrafDirectManipulation,
    PdlgPrintDialog,
    SystemCookieJar,
    align_x,
    button_border_px,
    calc_slider_offset,
    calc_slider_pos,
    calc_slider_size,
    decode_form_exit,
    decode_idt,
    dos_to_aes_error,
    encode_idt,
    fix31_to_float,
    float_to_fix31,
    objc_sysvar,
    rc_constrain,
    wind_calc,
    x_mul_div,
)
from caustic.gem_aes_vdi_wm import (
    CONSTITUTIONAL_FLAGS as WM_CONSTITUTIONAL,
    DRI_WK_ALL,
    DRI_WK_CLOSER,
    DRI_WK_DNARROW,
    DRI_WK_FULLER,
    DRI_WK_HOTCLOSEBOX,
    DRI_WK_HSLIDE,
    DRI_WK_INFO,
    DRI_WK_LFARROW,
    DRI_WK_MOVER,
    DRI_WK_NAME,
    DRI_WK_RTARROW,
    DRI_WK_SIZER,
    DRI_WK_SMALLER,
    DRI_WK_UPARROW,
    DRI_WK_VSLIDE,
    GemAesVdiDesktop,
    gem_slider_offset,
    gem_slider_pos,
    gem_slider_size,
)
from caustic.gem_formats.font_merge import (
    BITSTREAM_DEVICE_KEYS,
    BITSTREAM_TYPEFACE_KEYS,
    FONT_MERGE_CONSTITUTIONAL,
    FONTWARE_STYLE_SUFFIXES,
    GInstallStager,
    NVDI_CANONICAL_CACHES,
    WidthTableEntry,
    build_fontware_filename,
    classify_assign_sys_band,
    compile_wtables_wid,
    decode_cnf_font_attr,
    default_cnf_margins,
    encode_cnf_font_attr,
    parse_assign_sys,
    parse_nvdi_inf,
    parse_printer_cnf,
    remove_wtables_family,
    resolve_fontware_filename,
    serialize_nvdi_inf,
    serialize_printer_cnf,
    validate_nvdi_inf,
)
from caustic.gem_formats.metafile import (
    GEM_END_GROUP,
    GEM_NDC_MAX_SAFE,
    GEM_START_GROUP,
    clamp_ndc_coord,
    compute_metafile_aspect_scale,
    decode_gem_metafile,
    meta_record,
    read_gem,
    read_gem_document,
    vm_group_record,
    write_gem,
)
from caustic.gem_vdi import GemVdiEngine, VDI_DEV_SCREEN_ARGB32

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_wm_canonical_wk_bitmasks_and_proportional_slider_math() -> None:
    expected_wk = {
        "NAME": 0x0001,
        "CLOSER": 0x0002,
        "FULLER": 0x0004,
        "MOVER": 0x0008,
        "INFO": 0x0010,
        "SIZER": 0x0020,
        "UPARROW": 0x0040,
        "DNARROW": 0x0080,
        "VSLIDE": 0x0100,
        "LFARROW": 0x0200,
        "RTARROW": 0x0400,
        "HSLIDE": 0x0800,
        "HOTCLOSEBOX": 0x1000,
        "SMALLER": 0x4000,
        "ALL": 0x0FFF,
    }
    wm_vals = {
        "NAME": DRI_WK_NAME,
        "CLOSER": DRI_WK_CLOSER,
        "FULLER": DRI_WK_FULLER,
        "MOVER": DRI_WK_MOVER,
        "INFO": DRI_WK_INFO,
        "SIZER": DRI_WK_SIZER,
        "UPARROW": DRI_WK_UPARROW,
        "DNARROW": DRI_WK_DNARROW,
        "VSLIDE": DRI_WK_VSLIDE,
        "LFARROW": DRI_WK_LFARROW,
        "RTARROW": DRI_WK_RTARROW,
        "HSLIDE": DRI_WK_HSLIDE,
        "HOTCLOSEBOX": DRI_WK_HOTCLOSEBOX,
        "SMALLER": DRI_WK_SMALLER,
        "ALL": DRI_WK_ALL,
    }
    kern_vals = {
        "NAME": WK_NAME,
        "CLOSER": WK_CLOSER,
        "FULLER": WK_FULLER,
        "MOVER": WK_MOVER,
        "INFO": WK_INFO,
        "SIZER": WK_SIZER,
        "UPARROW": WK_UPARROW,
        "DNARROW": WK_DNARROW,
        "VSLIDE": WK_VSLIDE,
        "LFARROW": WK_LFARROW,
        "RTARROW": WK_RTARROW,
        "HSLIDE": WK_HSLIDE,
        "HOTCLOSEBOX": WK_HOTCLOSEBOX,
        "SMALLER": WK_SMALLER,
        "ALL": WK_ALL,
    }
    assert wm_vals == expected_wk
    assert kern_vals == expected_wk

    # Proportional permille slider formulas & -1 smallest-thumb sentinel
    assert gem_slider_size(250, 1000) == 250
    assert gem_slider_size(1, 5000) == 1
    assert gem_slider_size(1200, 1000) == 1000
    assert gem_slider_size(0, 1000) == -1
    assert gem_slider_size(250, 1000, smallest_sentinel=True) == -1

    assert gem_slider_pos(0, 200, 1000) == 0
    assert gem_slider_pos(400, 200, 1000) == 500
    assert gem_slider_pos(800, 200, 1000) == 1000
    assert gem_slider_offset(500, 200, 1000) == 400
    assert gem_slider_offset(1000, 200, 1000) == 800
    assert gem_slider_offset(500, 1000, 800) == 0

    # Live desktop slider extent integration (proportional + -1 sentinel + fallback)
    desk = GemAesVdiDesktop(width=960, height=620)
    wh_pt = desk.win_ids["pt_stage"]
    desk.set_window_doc_extent(wh_pt, seen_v=200, total_v=1000, offset_v=400, step_v=100)
    meta = desk.aes.wind_get_meta(wh_pt)
    assert meta["vslsiz"] == 200 and meta["vslide"] == 500

    desk.set_window_doc_extent(wh_pt, seen_v=200, total_v=1000, offset_v=400, smallest_v=True)
    assert desk.aes.wind_get_meta(wh_pt)["vslsiz"] == -1
    desk.render()  # renders cleanly with -1 smallest-thumb sentinel


def test_aes_kernel_3d_flags_objc_sysvar_and_wind_calc_invertibility() -> None:
    # Official Atari AES.H 3D flags (NOT Compendium swap!)
    assert FL3DIND == 0x0200
    assert FL3DBAK == 0x0400
    assert FL3DACT == 0x0600

    # objc_sysvar (mode=0 inquire, mode=1 set; AD3DVAL -> (hor_3d, ver_3d))
    sv = GemObjcSysvarStore(hor_3d=2, ver_3d=3)
    ad = sv.objc_sysvar(SV_INQUIRE, AD3DVAL)
    assert ad["ok"] is True and ad["ret"] == 1
    assert (ad["out1"], ad["out2"]) == (2, 3) and (ad["hor_3d"], ad["ver_3d"]) == (2, 3)
    # AD3DVAL is inquire-only
    ad_set = sv.objc_sysvar(SV_SET, AD3DVAL, 5, 5)
    assert ad_set["ok"] is False and ad_set["ret"] == 0 and ad_set["read_only"] is True
    # Mutable selectors LK3DIND..BACKGRCOL support SV_SET -> SV_INQUIRE round-trip
    for sel, v1, v2 in ((LK3DIND, 1, 1), (LK3DACT, 0, 1), (INDBUTCOL, 9, 0), (ACTBUTCOL, 4, 0), (BACKGRCOL, 8, 0)):
        assert sv.objc_sysvar(SV_SET, sel, v1, v2)["ok"] is True
        q = sv.objc_sysvar(SV_INQUIRE, sel)
        assert (q["out1"], q["out2"]) == (v1, v2)
    assert objc_sysvar(SV_INQUIRE, AD3DVAL)["out1"] == 2

    # Exact WC_WORK <-> WC_BORDER invertibility across all chrome flag subsets
    kinds = (
        0,
        WK_NAME,
        WK_CLOSER | WK_FULLER | WK_MOVER,
        WK_NAME | WK_INFO,
        WK_VSLIDE,
        WK_UPARROW | WK_DNARROW,
        WK_HSLIDE,
        WK_LFARROW | WK_RTARROW,
        WK_SIZER,
        WK_NAME | WK_INFO | WK_SIZER,
        WK_ALL,
        WK_ALL | WK_SMALLER | WK_HOTCLOSEBOX,
    )
    for k in kinds:
        border = (40, 60, 420, 300)
        work = wind_calc(k, WC_WORK, *border)
        back = wind_calc(k, WC_BORDER, *work)
        assert back == border, f"wind_calc non-invertible for kind=0x{k:04X}: {border} -> {work} -> {back}"
        work2 = wind_calc(k, WC_WORK, *back)
        assert work2 == work

    # Verify chrome flag deltas specifically
    w_bare = wind_calc(0, WC_WORK, 10, 10, 200, 150)
    w_name = wind_calc(WK_NAME, WC_WORK, 10, 10, 200, 150)
    w_info = wind_calc(WK_NAME | WK_INFO, WC_WORK, 10, 10, 200, 150)
    w_vs = wind_calc(WK_VSLIDE, WC_WORK, 10, 10, 200, 150)
    w_hs = wind_calc(WK_HSLIDE, WC_WORK, 10, 10, 200, 150)
    assert w_name[1] - w_bare[1] == 16  # 18 vs 2
    assert w_info[1] - w_name[1] == 16  # +16 info bar
    assert w_bare[2] - w_vs[2] == 12    # 14 vs 2 right bar
    assert w_bare[3] - w_hs[3] == 12    # 14 vs 2 bottom bar

    # _Aes4Window.work_rect() wired through wind_calc while preserving toolbar height
    bus = GemApplBus()
    wm = GemAes4WindowManager(bus)
    ap = bus.appl_find("PROJECTOR")
    wh = wm.wind_create(ap, WK_NAME | WK_INFO, (20, 30, 300, 200))
    wm.wind_open(wh, (20, 30, 300, 200))
    assert tuple(wm.wind_get(wh, WF_WORKXYWH)["rect"]) == wind_calc(WK_NAME | WK_INFO, WC_WORK, 20, 30, 300, 200)
    tb = GemObjectTree("TB", 300, 24)
    wm.wind_set(wh, WF_TOOLBAR, tb, 24)
    base_w = wind_calc(WK_NAME | WK_INFO, WC_WORK, 20, 30, 300, 200)
    assert tuple(wm.wind_get(wh, WF_WORKXYWH)["rect"]) == (base_w[0], base_w[1] + 24, base_w[2], base_w[3] - 24)


def test_aes_kernel_sliders_align_x_x_mul_div_rc_constrain_and_iconify_grid() -> None:
    # Exact half-up integer scaler x_mul_div
    assert x_mul_div(1, 1, 2) == 1
    assert x_mul_div(3, 1, 2) == 2
    assert x_mul_div(-1, 1, 2) == -1
    assert x_mul_div(-3, 1, 2) == -2
    assert x_mul_div(1000, 1, 3) == 333
    assert x_mul_div(1000, 2, 3) == 667
    assert x_mul_div(0, 999, 7) == 0
    with pytest.raises(ZeroDivisionError):
        x_mul_div(10, 20, 0)

    # Tim Oren align_x 16-pixel word snap
    assert align_x(0) == 0 and align_x(7) == 0
    assert align_x(8) == 16 and align_x(15) == 16 and align_x(23) == 16 and align_x(24) == 32

    # rc_constrain with inner.w > outer.w / inner.h > outer.h guard
    assert rc_constrain((50, 50, 40, 30), (10, 20, 200, 100)) == (50, 50, 40, 30)
    assert rc_constrain((250, 150, 40, 30), (10, 20, 200, 100)) == (170, 90, 40, 30)
    assert rc_constrain((-20, -10, 40, 30), (10, 20, 200, 100)) == (10, 20, 40, 30)
    # Guarded oversized inner: pins cleanly to outer.x / outer.y instead of shifting < outer.x
    assert rc_constrain((99, 88, 300, 250), (10, 20, 200, 100)) == (10, 20, 300, 250)

    # Proportional slider helpers + WF_HSLIDE/VSLIDE/HSLSIZE/VSLSIZE + word snap on WM_MOVED/WM_HSLID
    assert calc_slider_size(100, 400) == 250
    assert calc_slider_size(0, 400) == -1
    assert calc_slider_pos(150, 100, 400) == 500
    assert calc_slider_offset(500, 100, 400) == 150

    bus = GemApplBus()
    ap = bus.appl_find("PROJECTOR")
    wm = GemAes4WindowManager(bus, desktop=(0, 19, 300, 300))
    wh = wm.wind_create(ap, WK_ALL, (10, 20, 200, 150))
    wm.wind_open(wh, (10, 20, 200, 150))

    assert wm.wind_set(wh, WF_HSLSIZE, -1)["hslsize"] == -1
    assert wm.wind_get(wh, WF_HSLSIZE)["value"] == -1
    assert wm.wind_set(wh, WF_VSLSIZE, 250)["vslsize"] == 250
    assert wm.wind_get(wh, WF_VSLSIZE)["value"] == 250
    assert wm.wind_set(wh, WF_HSLIDE, 333)["hslide"] == 333
    assert wm.wind_set(wh, WF_VSLIDE, 777)["vslide"] == 777

    mv = wm.wind_moved(wh, (25, 40, 200, 150), snap_word=True)
    assert mv["curr"][0] == 32  # align_x(25) == 32
    hs = wm.wind_hslid(wh, 500, seen=100, total=500, snap_word=True)
    assert hs["offset"] % 16 == 0
    vs = wm.wind_vslid(wh, 500, seen=100, total=500)
    assert vs["offset"] == 200 and vs["vslide"] == 500
    msgs = [m["msg_type"] for m in bus.appl_read(ap)]
    assert WM_MOVED in msgs and WM_HSLID in msgs and WM_VSLID in msgs

    # MultiTOS 72x72 non-overlapping iconification grid across multiple rows (300 // 72 = 4 cols)
    icon_rects: list[tuple[int, int, int, int]] = []
    wins: list[int] = []
    for i in range(6):
        w_i = wm.wind_create(ap, WK_ALL, (10 + i * 10, 30, 120, 100))
        wm.wind_open(w_i, (10 + i * 10, 30, 120, 100))
        res = wm.wind_set(w_i, WF_ICONIFY)
        icon_rects.append(tuple(res["curr"]))  # type: ignore[arg-type]
        wins.append(w_i)
    assert len(set(icon_rects)) == 6  # zero overlap!
    assert icon_rects[0] == (0, 19 + 300 - 72, 72, 72)
    assert icon_rects[3] == (3 * 72, 19 + 300 - 72, 72, 72)
    assert icon_rects[4] == (0, 19 + 300 - 144, 72, 72)  # wraps cleanly to row 1!
    # Uniconifying slot 0 frees slot 0 for reuse
    wm.wind_set(wins[0], WF_UNICONIFY)
    w_reuse = wm.wind_create(ap, WK_ALL, (20, 40, 120, 100))
    wm.wind_open(w_reuse, (20, 40, 120, 100))
    assert tuple(wm.wind_set(w_reuse, WF_ICONIFY)["curr"]) == icon_rects[0]


def test_aes_kernel_form_center_dial_error_obfix_exit_border_xgrf_2box_and_getinfo() -> None:
    fm = GemFormManager()

    # form_center: desk_y offset + OS_OUTLINED (-3, -3, +6, +6) clip expansion
    dlg = GemObjectTree("OUTLINED_DLG", root_w=300, root_h=160)
    dlg.objects[0].ob_state = OS_OUTLINED
    rx, ry, rw, rh = fm.form_center(dlg, screen_w=640, screen_h=380, desk_x=0, desk_y=20)
    assert (dlg.objects[0].ob_x, dlg.objects[0].ob_y) == (170, 130)
    assert (rx, ry, rw, rh) == (167, 127, 306, 166)

    # FMD_FINISH SHADOWED (+2, +2) redraw expansion
    fm.form_dial(FMD_START, (0, 0, 10, 10), (100, 100, 200, 120))
    fin = fm.form_dial(FMD_FINISH, (0, 0, 10, 10), (100, 100, 200, 120), ob_state=OS_SHADOWED)
    assert fin["redraw_rect"] == [100, 100, 202, 122]

    # form_error negative GEMDOS codes via -(tos_err + 31) + positive codes
    assert dos_to_aes_error(-33) == 2 and dos_to_aes_error(-36) == 5
    assert dos_to_aes_error(-39) == 8 and dos_to_aes_error(-46) == 15
    assert fm.form_error(-33)["aes_err"] == 2 and "not found" in fm.form_error(-33)["lines"][1].lower()
    assert fm.form_error(-36)["aes_err"] == 5 and "access denied" in fm.form_error(-36)["lines"][1].lower()
    assert fm.form_error(8)["aes_err"] == 8 and "memory" in fm.form_error(8)["lines"][1].lower()

    # rsrc_obfix canonical ob_width == 80 -> desktop_w + signed fine byte
    t_fix = GemObjectTree("MENU_BAR", root_w=80, root_h=1)
    t_fix.append_object(parent=0, ob_type=G_BOX, ob_x=0xFE02, ob_y=0x0301, ob_w=80, ob_h=2)
    assert GemResourceStore.rsrc_obfix(t_fix, 1, char_w=8, char_h=16, desktop_w=1280) is True
    ob1 = t_fix.objects[1]
    assert ob1.ob_x == 14   # 2*8 + (-2)
    assert ob1.ob_y == 19   # 1*16 + (+3)
    assert ob1.ob_w == 1280 # ob_width == 80 -> desktop_w
    assert ob1.ob_h == 32

    # form_do 0x8000 double-click exit mask & button_border_px
    assert decode_form_exit(0x8005) == (5, True)
    assert decode_form_exit(0x0005) == (5, False)
    assert decode_form_exit(-1) == (-1, False)
    assert button_border_px(OF_SELECTABLE) == 1
    assert button_border_px(OF_SELECTABLE | OF_EXIT) == 2
    assert button_border_px(OF_SELECTABLE | OF_DEFAULT) == 2
    assert button_border_px(OF_SELECTABLE | OF_EXIT | OF_DEFAULT) == 3

    te_dlg = GemObjectTree("TE_DLG", root_w=200, root_h=100)
    b_te = te_dlg.append_object(
        parent=0, ob_type=G_BUTTON, ob_flags=OF_SELECTABLE | OF_TOUCHEXIT, ob_x=20, ob_y=20, ob_w=80, ob_h=30, name="TE"
    )
    res_dbl = fm.form_do(te_dlg, 0, click_xy=(40, 30), clicks=2)
    assert res_dbl["raw_exit_obj"] == (b_te | 0x8000)
    assert res_dbl["exit_obj"] == b_te and res_dbl["dblclick"] is True

    # Canonical GEM 2.0 xgrf_2box: corners=1 corner brackets only; doubled=1 doubles step count (2*cnt)
    graf = GrafDirectManipulation()
    f_box = graf.xgrf_2box(200, 160, 20, 20, corners=0, cnt=4, xstep=10, ystep=8, doubled=False)
    f_cor = graf.xgrf_2box(200, 160, 60, 40, corners=1, cnt=4, xstep=10, ystep=8, doubled=False)
    f_dbl = graf.xgrf_2box(200, 160, 20, 20, corners=0, cnt=4, xstep=10, ystep=8, doubled=True)
    assert len(f_box) == 4 and f_box[0].mode == "box" and len(f_box[0].segments) == 4
    assert len(f_cor) == 4 and f_cor[0].mode == "corners" and f_cor[0].corners_only is True
    assert len(f_cor[0].segments) == 8  # 4 corner L-brackets (2 arms each), NOT full connecting edges
    assert len(f_dbl) == 8  # doubled=1 -> 2 * cnt progressive frames
    assert [fr[2] for fr in f_dbl] == sorted(fr[2] for fr in f_dbl)
    assert len({fr[2] for fr in f_dbl}) == 8  # strictly distinct progressive steps (no +2 duplicate)

    # appl_getinfo(12) -> 0x03FF (WM_ALLICONIFY bit 9) & appl_getinfo(13) -> real 3D + objc_sysvar
    rt = GemAesKernelRuntime()
    gi12 = rt.ipc_bus.appl_getinfo(12)
    gi13 = rt.ipc_bus.appl_getinfo(13)
    assert gi12["out"][0] == 0x03FF and (gi12["out"][0] & 0x0200) == 0x0200
    assert gi13["out"][0] == 1 and gi13["out"][1] == 1
    assert gi13["capabilities"]["objects_3d"] is True and gi13["capabilities"]["objc_sysvar"] is True
    assert rt.dispatch_isa_op("objc_sysvar", [SV_INQUIRE, AD3DVAL])["hor_3d"] == 2
    assert rt.dispatch_isa_op("wind_calc", [WK_NAME, WC_WORK, 10, 10, 200, 100])["rect"] == [12, 28, 196, 80]


def test_aes_kernel_idt_cookie_mshrink_and_wdialog_fix31() -> None:
    # _IDT cookie encode/decode
    for t12_24 in (0, 1):
        for dfmt in (0, 1, 2, 3):
            for sep in ("/", "-", "."):
                raw = encode_idt(t12_24, dfmt, sep)
                dec = decode_idt(raw)
                assert dec["t12_24"] == t12_24 and dec["dfmt"] == dfmt and dec["sep"] == sep
    assert decode_idt(encode_idt(1, 0, 0))["sep"] == "/"
    jar = SystemCookieJar()
    assert jar.get_cookie("_IDT") is not None
    assert decode_idt(jar.get_cookie("_IDT") or 0)["clock_mode"] == "24h"

    # GEMDOS Mshrink enforcing 0x100 + t + d + b
    gd = GemdosProcessKernel()
    ld = gd.pexec(PE_LOAD, path="APP.PRG", payload_bytes=b"X" * 1024)
    pid = ld["pid"]
    bad = gd.mshrink(1024, 512, 256, pid=pid, requested_size=1000)
    assert bad["ok"] is False and bad["error_code"] == -67 and bad["min_size"] == 0x100 + 1024 + 512 + 256
    ok = gd.mshrink(1024, 512, 256, pid=pid)
    assert ok["ok"] is True and ok["shrunk_size"] == 0x100 + 1024 + 512 + 256
    assert gd.basepages[pid].p_hitpa - gd.basepages[pid].p_lowtpa == ok["shrunk_size"]

    # WDIALOG fix31 on FntsFontSelector & PdlgPrintDialog
    assert float_to_fix31(1.5) == 0x00018000 and abs(fix31_to_float(0x00018000) - 1.5) < 1e-6
    fnts = FntsFontSelector.fnts_create()
    fnts.fnts_open(10, pt_32=float_to_fix31(12.5), ratio_32=float_to_fix31(0.85))
    st = fnts.fnts_get_style()
    assert st["pt_32"] == float_to_fix31(12.5) and st["ratio_32"] == float_to_fix31(0.85)
    fres = fnts.fnts_do(select_pt_32=float_to_fix31(18.0), select_ratio_32=0x00010000)
    assert fres["pt"] == 18 and fres["pt_32"] == (18 << 16) and fres["ratio_32"] == 0x10000

    pdlg = PdlgPrintDialog.pdlg_create()
    s0 = pdlg.pdlg_new_prnsettings()
    assert s0["scale"] == PDLG_DEFAULT_SCALE == 0x10000
    assert s0["contrast"] == PDLG_DEFAULT_CONTRAST == 0x10000
    assert s0["brightness"] == PDLG_DEFAULT_BRIGHTNESS == 0x1000
    assert s0["mode_hdpi"] == 300 and s0["mode_vdpi"] == 300
    pres = pdlg.pdlg_do({"mode_hdpi": 360, "mode_vdpi": 180, "scale": 0x00008000, "brightness": 0x0800})
    assert pres["settings"]["mode_hdpi"] == 360 and pres["settings"]["mode_vdpi"] == 180
    assert pres["settings"]["scale"] == 0x00008000 and pres["settings"]["brightness"] == 0x0800


def test_metafile_p0_c99_circle_arc_replay_groups_ndc_guard_and_aspect_scale() -> None:
    # P0: write_gem emits canonical 3-point v_circle and 4-point v_arc / v_pieslice
    doc = {
        "title": "P0 Circle & Arc C99 Parity",
        "canvas": {"width": 200, "height": 160},
        "layers": {"1": True},
        "objects": [
            {"id": "C1", "layer": 1, "kind": "ellipse", "x": 20, "y": 20, "w": 60, "h": 60, "stroke": "#ff0000", "fill": "#0000ff", "hollow": False, "width": 1},
            {"id": "A1", "layer": 1, "kind": "arc", "x": 100, "y": 20, "w": 60, "h": 60, "startAngleDeg": 0, "endAngleDeg": 180, "pie": False, "stroke": "#00ff00", "fill": "#ffffff", "hollow": True, "width": 1},
            {"id": "P1", "layer": 1, "kind": "arc", "x": 100, "y": 80, "w": 60, "h": 60, "startAngleDeg": 0, "endAngleDeg": 90, "pie": True, "stroke": "#000000", "fill": "#ffff00", "hollow": False, "width": 1},
        ],
    }
    gem_bytes = write_gem(doc, enforce_output_app_scale=False)
    parsed = read_gem(gem_bytes)
    gdps = {r["subcommand"]: r for r in parsed["records"] if r["command"] == 11}
    assert len(gdps[4]["points"]) == 3 and gdps[4]["points"][1] == (0, 0) and gdps[4]["points"][2] == (30, 0)
    assert len(gdps[2]["points"]) == 4 and gdps[2]["points"][1:3] == [(0, 0), (0, 0)] and gdps[2]["points"][3] == (30, 0)
    assert len(gdps[3]["points"]) == 4 and gdps[3]["points"][1:3] == [(0, 0), (0, 0)] and gdps[3]["points"][3] == (30, 0)

    # LIVE C99 gem_vdi_replay_metafile() actually renders Python circles/arcs/pieslices (NOT silently dropped!)
    eng = GemVdiEngine()
    wk = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, 200, 160)
    eng.v_clrwk(wk.handle)
    blank_sha = eng.framebuffer_sha384(wk.handle)
    replayed = eng.replay_metafile(wk.handle, gem_bytes)
    assert replayed >= 3
    assert eng.framebuffer_sha384(wk.handle) != blank_sha
    # Center of filled circle at (50, 50) must be painted non-background!
    assert eng.v_get_pixel(wk.handle, 50, 50)[1] != 0
    eng.close_workstation(wk.handle)

    # Decoder supports BOTH canonical 3/4-pt AND legacy 2-pt circle/arc files
    dec_canon = read_gem_document(gem_bytes)
    assert len(dec_canon["objects"]) == 3 and dec_canon["objects"][0]["w"] == 60
    hdr = struct.pack("<H14h", 0xFFFF, 15, 400, 2, 0, 0, 200, 160, 2540, 1905, 0, 160, 200, 0, 0)
    legacy_gem = (
        hdr
        + meta_record(11, points=((50, 50), (25, 0)), subcommand=4)
        + meta_record(11, points=((120, 60), (20, 0)), integers=(0, 900), subcommand=2)
        + struct.pack("<H", 0xFFFF)
    )
    dec_legacy = read_gem_document(legacy_gem)
    assert dec_legacy["objects"][0]["w"] == 50 and dec_legacy["objects"][1]["w"] == 40

    # Group sub-opcodes: canonical 10 (GEM_START_GROUP) & 11 (GEM_END_GROUP) + legacy (10, 1/0, gid)
    grp_gem = (
        hdr
        + vm_group_record(begin=True, group_id=7)
        + meta_record(11, points=((10, 10), (40, 40)), subcommand=1)
        + vm_group_record(begin=False, group_id=7)
        + meta_record(5, integers=(10, 1, 99), subcommand=99)  # legacy start
        + meta_record(11, points=((50, 10), (80, 40)), subcommand=1)
        + meta_record(5, integers=(10, 0, 99), subcommand=99)  # legacy end
        + struct.pack("<H", 0xFFFF)
    )
    meta_info = decode_gem_metafile(grp_gem)
    assert meta_info["write_meta_subops"]["vm_start_group"] == 3  # 1 canonical + 2 legacy op-10
    assert meta_info["write_meta_subops"]["vm_end_group"] == 1
    doc_grp = read_gem_document(grp_gem)
    assert doc_grp["objects"][0]["groupId"] == 7 and doc_grp["objects"][1]["groupId"] == 99
    assert GEM_START_GROUP == 10 and GEM_END_GROUP == 11

    # 32766 NDC safe upper-bound guard (no 32767+1 = -32768 wrap in GEM Output <= 3.11)
    assert GEM_NDC_MAX_SAFE == 32766
    assert clamp_ndc_coord(32767) == 32766 and clamp_ndc_coord(50000) == 32766 and clamp_ndc_coord(-10) == 0
    rec_clamped = meta_record(6, points=((0, 0), (32767, 32767)))
    _, _, _, _, x0, y0, x1, y1 = struct.unpack("<4H4h", rec_clamped)
    assert (x0, y0, x1, y1) == (0, 0, 32766, 32766)

    # Micron physical aspect ratio helper
    asp = compute_metafile_aspect_scale(1000, 1000, 1000, 1000, 200, 400)
    assert abs(asp["scale_x"] - 0.5) < 1e-9 and abs(asp["scale_y"] - 0.25) < 1e-9
    assert abs(asp["dst_w_px"] * 200.0 - asp["dst_h_px"] * 400.0) < 1e-9  # exact physical square!


def test_font_merge_verified_fontware_cnf_wtables_assign_ginstall_and_nvdi(tmp_path: Path) -> None:
    # 1. Verified GEM/3 Fontware Guide App. B/C Typeface prefixes & styles
    expected_fams = {
        "aa": ("Swiss", "Roman"),
        "ab": ("Swiss", "Italic"),
        "ac": ("Swiss", "Bold"),
        "ad": ("Swiss", "Bold Italic"),
        "ae": ("Century Schoolbook", "Roman"),
        "ah": ("Century Schoolbook", "Bold Italic"),
        "ai": ("Dutch", "Roman"),
        "al": ("Dutch", "Bold Italic"),
        "am": ("Zapf Calligraphic", "Roman"),
        "ap": ("Zapf Calligraphic", "Bold Italic"),
        "bk": ("Courier 10", "Roman"),
        "bn": ("Courier 10", "Bold Italic"),
        "cq": ("Bitstream Charter", "Roman"),
        "ct": ("Bitstream Charter", "Bold Italic"),
        "ea": ("News Gothic", "Roman"),
        "ed": ("News Gothic", "Bold Italic"),
        "ep": ("ITC Bookman", "Roman"),
        "es": ("ITC Bookman", "Bold Italic"),
    }
    for k, (fam, sty) in expected_fams.items():
        assert BITSTREAM_TYPEFACE_KEYS[k]["family"] == fam
        assert BITSTREAM_TYPEFACE_KEYS[k]["style"] == sty
    assert FONTWARE_STYLE_SUFFIXES == {"a": "Roman", "b": "Italic", "c": "Bold", "d": "Bold Italic"}

    # Verified Device DPI keys
    expected_devs = {
        "a": (91, 75), "b": (300, 300), "c": (91, 41), "d": (180, 180),
        "e": (120, 144), "f": (120, 120), "h": (150, 150), "j": (240, 240),
        "k": (84, 84), "l": (300, 300), "n": (100, 96), "q": (300, 300),
        "t": (96, 96), "v": (91, 91),
    }
    for dk, (xd, yd) in expected_devs.items():
        assert (BITSTREAM_DEVICE_KEYS[dk]["xdpi"], BITSTREAM_DEVICE_KEYS[dk]["ydpi"]) == (xd, yd)

    # Both bitmap ttpppcdr.xxx AND PostScript ttcd.xxx filenames
    bmp_fn = build_fontware_filename("ai", 14, charset="g", device_key="l", res_or_orient="p", ext="l2f")
    assert bmp_fn == "ai014glp.l2f"
    rbmp = resolve_fontware_filename(bmp_fn)
    assert rbmp["format_kind"] == "bitmap" and rbmp["typeface"]["family"] == "Dutch" and rbmp["xdpi"] == 300

    ps_fn = build_fontware_filename("cq", None, charset="g", device_key="q", ext="ps", postscript=True)
    assert ps_fn == "cqgq.ps"
    rps = resolve_fontware_filename(ps_fn)
    assert rps["format_kind"] == "postscript" and rps["scalable"] is True
    assert rps["typeface"]["family"] == "Bitstream Charter" and rps["xdpi"] == 300 and rps["point_size"] is None

    # 2. Canonical GEM/3.1 parenthesized .CNF directives + INI backward compatibility
    assert encode_cnf_font_attr(bold=True, italic=False) == 1
    assert encode_cnf_font_attr(bold=False, italic=True) == 4
    assert encode_cnf_font_attr(bold=True, italic=True) == 5
    assert decode_cnf_font_attr(5) == {"attr": 5, "bold": True, "italic": True}
    assert default_cnf_margins(300) == {"xl": 150, "xr": 150, "yt": 0, "yb": 0}

    cnf_gem31_txt = serialize_printer_cnf({
        "hdpi": 300,
        "eoftype": "MAC",
        "imgtype": "FAST",
        "coltype": "COLOR",
        "pfi": True,
        "psfonts": True,
        "fontspecs": [{"file": "AA012GLP.L2F", "id": 14, "size": 12, "bold": True, "italic": True, "map": "GEM"}],
        "fonts": [{"name": "Helvetica", "id": 14, "attr": 4, "map": "PS", "resflag": "RESIDENT"}],
    })
    assert "MARGINS (150 150 0 0)" in cnf_gem31_txt
    assert "FONTSPEC (AA012GLP.L2F 14 12 5 GEM)" in cnf_gem31_txt
    assert "FONT (Helvetica 14 4 PS RESIDENT)" in cnf_gem31_txt
    parsed_cnf = parse_printer_cnf(cnf_gem31_txt)
    assert parsed_cnf["syntax"] == "GEM_3_1_CNF"
    assert parsed_cnf["margins"] == {"xl": 150, "xr": 150, "yt": 0, "yb": 0}
    assert parsed_cnf["eoftype"] == "MAC" and parsed_cnf["imgtype"] == "FAST" and parsed_cnf["coltype"] == "COLOR"
    assert parsed_cnf["pfi"] is True and parsed_cnf["psfonts"] is True
    assert parsed_cnf["fontspecs"][0]["attr"] == 5 and parsed_cnf["fonts"][0]["italic"] is True

    # Legacy INI still parses cleanly
    ini_parsed = parse_printer_cnf("[PRINTER]\nPRINTER=LaserJet\nDPI=300\n")
    assert ini_parsed["syntax"] == "LEGACY_INI" and ini_parsed["printer"] == "LaserJet"

    # 3. WTABLES.WID constraints: 1 <= families <= 8, Swiss mandatory & undeletable
    def _mk(fid: int, name: str) -> WidthTableEntry:
        return WidthTableEntry(font_id=fid, face_name=name, point_size=12, first_ade=65, last_ade=66, widths_units=(600, 600))

    with pytest.raises(ValueError, match="Swiss"):
        compile_wtables_wid([_mk(2, "Dutch Roman")])
    with pytest.raises(ValueError, match="1..8"):
        compile_wtables_wid([_mk(1, "Swiss Roman")] + [_mk(i + 2, f"Family{i}") for i in range(8)])
    valid_entries = [_mk(1, "Swiss Roman"), _mk(2, "Dutch Roman"), _mk(3, "Courier 10")]
    comp = compile_wtables_wid(valid_entries)
    assert comp["family_count"] == 3 and "Swiss" in comp["families"]
    with pytest.raises(ValueError, match="undeletable"):
        remove_wtables_family(valid_entries, "Swiss")
    trimmed = remove_wtables_family(valid_entries, "Dutch")
    assert len(trimmed) == 2

    # 4. ASSIGN.SYS all tens endpoints + 81..89 Fax + GINSTALL transactional stager
    band_checks = {
        1: "screen", 10: "screen",
        11: "plotter", 20: "plotter",
        21: "printer", 30: "printer",
        31: "metafile", 40: "metafile",
        41: "camera_polaroid_palette", 50: "camera_polaroid_palette",
        51: "tablet", 60: "tablet",
        61: "memory", 70: "memory",
        81: "fax", 89: "fax",
        91: "img_raster", 99: "img_raster",
    }
    for dev_id, expected_band in band_checks.items():
        assert classify_assign_sys_band(dev_id) == expected_band

    stager = GInstallStager("PATH = C:\\GEMSYS\\\n01p SCREEN.SYS\nAA012GVP.VGA\n")
    stager.stage_add(81, "FAX.SYS", flag="r", fonts=["AI012GLP.L2F"])
    stager.stage_add(10, "ALT_SCR.SYS")
    assert stager.committed["device_count"] == 1  # untouched before commit!
    assert stager.preview()["device_count"] == 3
    assert stager.rollback() == 2 and stager.preview()["device_count"] == 1

    stager.stage_add(81, "FAX.SYS", flag="r", fonts=["AI012GLP.L2F"])
    stager.stage_add(30, "LJ_II.SYS", flag="R")
    stager.stage_delete(1, font="AA012GVP.VGA")
    assign_out = tmp_path / "ASSIGN.SYS"
    commit_res = stager.commit(target_path=assign_out)
    assert commit_res["ok"] is True and commit_res["applied_ops"] == 3 and len(commit_res["sha384"]) == 96
    re_parsed = parse_assign_sys(assign_out.read_text(encoding="ascii"))
    assert [d["device_id"] for d in re_parsed["devices"]] == [1, 30, 81]
    assert [d["band"] for d in re_parsed["devices"]] == ["screen", "printer", "fax"]
    assert re_parsed["devices"][0]["fonts"] == []

    # 5. Canonical NVDI 3/5 byte keys + minimum floors + legacy CACHE_* compat
    nvdi_text = serialize_nvdi_inf({
        "ATTRIBUT_CACHE": 1024,  # clamped up to 8192
        "BITMAP_CACHE": 65536,
        "FILE_CACHE": 49152,
        "KERNING_CACHE": 8192,
        "WIDTH_CACHE": 16384,
        "FONTPATH": "C:\\BTFONTS\\",
        "CHECK_FONTS": 1,
    })
    assert "ATTRIBUT_CACHE=8192" in nvdi_text
    assert "BITMAP_CACHE=65536" in nvdi_text
    assert "FONTPATH=C:\\BTFONTS\\" in nvdi_text
    pn = parse_nvdi_inf(nvdi_text)
    assert pn["syntax"] == "NVDI_CANONICAL_BYTES"
    assert pn["caches_bytes"] == {
        "ATTRIBUT_CACHE": 8192,
        "BITMAP_CACHE": 65536,
        "FILE_CACHE": 49152,
        "KERNING_CACHE": 8192,
        "WIDTH_CACHE": 16384,
    }
    assert validate_nvdi_inf(pn)["ok"] is True
    # Below-minimum byte key rejected by validate_nvdi_inf
    bad_nvdi = parse_nvdi_inf("ATTRIBUT_CACHE=4096\nBITMAP_CACHE=32768\nFILE_CACHE=32768\nKERNING_CACHE=8192\nWIDTH_CACHE=8192\n")
    assert validate_nvdi_inf(bad_nvdi)["ok"] is False
    assert set(NVDI_CANONICAL_CACHES.keys()) == {"ATTRIBUT_CACHE", "BITMAP_CACHE", "FILE_CACHE", "KERNING_CACHE", "WIDTH_CACHE"}


def test_track2_hygiene_zero_em_dashes_and_constitutional_invariants() -> None:
    owned_files = (
        REPO_ROOT / "src/caustic/gem_aes_vdi_wm.py",
        REPO_ROOT / "src/caustic/gem_aes_kernel.py",
        REPO_ROOT / "src/caustic/gem_formats/metafile.py",
        REPO_ROOT / "src/caustic/gem_formats/font_merge.py",
        Path(__file__),
    )
    for fp in owned_files:
        assert "\u2014" not in fp.read_text(encoding="utf-8"), f"U+2014 em dash found in {fp}"

    expected = {
        "advisory_only": True,
        "clinical_action_authorized": False,
        "cure_claim": False,
        "wet_lab_validation_required": True,
        "sentience_claimed": False,
        "zoe_clone_claimed": False,
        "l5_agi_qualified": False,
    }
    assert WM_CONSTITUTIONAL == expected
    assert FONT_MERGE_CONSTITUTIONAL == expected
