"""Comprehensive Verification Suite for Track 1: AES 4.0 / MagiC / Tim Oren / XBRA / WDIALOG / MultiTOS / GEMDOS.

Covers:
  1. Tier 0 Live Bug Fixes:
       - Custom GEM IPC opcodes relocated from 0x4701..0x4704 (AV-Protocol) to 0x5801..0x5804
       - DRI_AC_OPEN / DRI_AC_CLOSE fixed to canonical 40 / 41 matching C99 & Python
       - Live C99 compilation & ASan/UBSan execution of dri_gem_aes.{h,c} + test_dri_gem_aes_vdi.c
  2. Tim Oren O(1)-stack iterative map_tree (prune-on-False), OF_INDIRECT, high-byte ob_type >> 8,
     TEDINFO te_ptmplt ('_' slots + '@' blank sentinel + te_pvalid masks), objc_edit, G_CICON (33)
     ARGB32 -> SM124 1-bit resolution fallback.
  3. Non-blocking try-lock wind_update (257 / 259) + graf_mouse ownership (M_SAVE/M_RESTORE/M_LAST/M_FORCE).
  4. AES 4.0 / MagiC Windows & Chrome (WF_NEWDESK/SCREEN/COLOR/DCOLOR/OWNER/BEVENT/BOTTOM/ICONIFY/
     TOOLBAR/SHADE, WM_UNTOPPED/ONTOP/BOTTOMED/ICONIFY/UNICONIFY/ALLICONIFY/TOOLBAR/SHADED/UNSHADED)
     and MagiC Smart Redraw (<= 2 disjoint L-shaped delta strips).
  5. Modeless form_keybd (55) / form_button (56), hierarchical menus (MN_SET 200ms/10000ms),
     menu_click, 6-slot Desk Accessory lifecycle (AC_OPEN/AC_CLOSE teardown), evnt_dclick,
     0x0100 negated multi-button OR matching, xgrf_stepcalc & xgrf_2box.
  6. XBRA 12-byte hook chains (head/middle/tail unlink), System Cookie Jar (_p_cookies),
     appl_getinfo (130), appl_search (18), rsrc_rcfix (115), appl_read(APR_NOWAIT=-1).
  7. WDIALOG / MagiC 4 Non-Modal Widget Libraries: WdlgWindowedDialog, LboxNativeList (dual-slider),
     XtedScrollField, FntsFontSelector, PdlgPrintDialog, FlydialDialog.
  8. MultiTOS Extended Process Supervision: shel_write modes 0/1/3/4/5/7/8/9/10, AP_TERM (50),
     AP_TFAIL (51) shutdown veto during SHA-384 ledger sealing, CH_EXIT (80), shel_find/envrn/rdef/wdef,
     appl_bvset, appl_yield.
  9. GEMDOS Process Isolation: GemdosBasepage PD.p_uft[], Fdup/Fforce atomic handle redirection,
     two-stage Pexec(3 -> SHA-384 verify -> 4), etv_term/etv_critic, MD.m_own owner-tagged arena cleanup.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import shutil
import subprocess

from caustic.gem_aes_kernel import (
    AC_CLOSE,
    AC_OPEN,
    AP_TERM,
    AP_TFAIL,
    APP_ACCESSORY,
    APP_FIRST,
    APP_NEXT,
    APR_NOWAIT,
    ARROW,
    AV_PROTOKOLL,
    AV_STATUS,
    BEG_MCTRL_TRY,
    BEG_UPDATE_TRY,
    CH_EXIT,
    ED_CHAR,
    ED_INIT,
    END_MCTRL,
    END_UPDATE,
    EVNT_BCLICK_NEGATE,
    FntsFontSelector,
    FlydialDialog,
    G_BOX,
    G_BUTTON,
    G_CICON,
    G_FTEXT,
    GEM_APERTURE_SET,
    GEM_FULL_ISA_CATALOG,
    GEM_NODE_FOCUS,
    GEM_POLICY_EVOLVE,
    GEM_TAINT_ALERT,
    HOURGLASS,
    LboxNativeList,
    M_FORCE,
    M_LAST,
    M_RESTORE,
    M_SAVE,
    ME_ATTACH,
    ME_INQUIRE,
    ME_REMOVE,
    OF_DEFAULT,
    OF_EDITABLE,
    OF_EXIT,
    OF_INDIRECT,
    OF_NONE,
    OF_RBUTTON,
    OF_SELECTABLE,
    OF_TOUCHEXIT,
    OS_NORMAL,
    OS_SELECTED,
    PE_GO,
    PE_LOAD,
    POINT_HAND,
    SWM_AESMSG,
    SWM_BROADCAST,
    SWM_ENVIRON,
    SWM_LAUNCH,
    SWM_LAUNCHACC,
    SWM_LAUNCHNOW,
    SWM_NEWMSG,
    SWM_REZCHANGE,
    SWM_SHUTDOWN,
    THIN_CROSS,
    VA_PROTOSTATUS,
    WF_BEVENT,
    WF_BOTTOM,
    WF_COLOR,
    WF_DCOLOR,
    WF_ICONIFY,
    WF_NEWDESK,
    WF_OWNER,
    WF_SCREEN,
    WF_SHADE,
    WF_TOOLBAR,
    WF_UNICONIFY,
    WF_WORKXYWH,
    WM_ALLICONIFY,
    WM_BOTTOMED,
    WM_ICONIFY,
    WM_ONTOP,
    WM_SHADED,
    WM_TOOLBAR,
    WM_UNICONIFY,
    WM_UNSHADED,
    WM_UNTOPPED,
    GemAes4WindowManager,
    GemAesKernelRuntime,
    GemApplBus,
    GemCicon,
    GemEventScheduler,
    GemFormManager,
    GemMenuManager,
    GemObjectTree,
    GemResourceStore,
    GemdosProcessKernel,
    GrafDirectManipulation,
    MultiTosShellSupervisor,
    PdlgPrintDialog,
    SystemCookieJar,
    TedInfo,
    WdlgWindowedDialog,
    XbraRegistry,
    XtedScrollField,
    ted_validate_char,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
C99_DIR = REPO_ROOT / "native" / "c99"


def test_tier0_bug_fixes_opcode_relocation_ac_codes_and_c99_gate(tmp_path: Path) -> None:
    # Bug #1: Custom IPC opcodes relocated to 0x5801..0x5804 (zero AV-Protocol 0x4700..0x47FF collision)
    assert (GEM_NODE_FOCUS, GEM_APERTURE_SET, GEM_TAINT_ALERT, GEM_POLICY_EVOLVE) == (
        0x5801,
        0x5802,
        0x5803,
        0x5804,
    )
    assert AV_PROTOKOLL == 0x4700 and VA_PROTOSTATUS == 0x4701 and AV_STATUS == 0x4704

    # Bug #2: AC_OPEN / AC_CLOSE canonical 40 / 41 in both Python and C99 headers
    assert AC_OPEN == 40 and AC_CLOSE == 41
    aes_h = (C99_DIR / "dri_gem_aes.h").read_text(encoding="utf-8")
    abi_h = (C99_DIR / "gem_aes_vdi_abi.h").read_text(encoding="utf-8")
    assert "#define DRI_AC_OPEN             40" in aes_h
    assert "#define DRI_AC_CLOSE            41" in aes_h
    assert "#define GEM_MSG_NODE_FOCUS       0x5801u" in abi_h
    assert "#define GEM_MSG_POLICY_EVOLVE    0x5804u" in abi_h

    # Verify zero malloc/calloc/realloc/free calls in dri_gem_aes.c (strip comments)
    aes_c = (C99_DIR / "dri_gem_aes.c").read_text(encoding="utf-8")
    for tok in ("malloc(", "calloc(", "realloc(", "free("):
        assert tok not in aes_c

    # Verify zero U+2014 em dashes across all Track 1 files
    for p in (
        C99_DIR / "gem_aes_vdi_abi.h",
        C99_DIR / "dri_gem_aes.h",
        C99_DIR / "dri_gem_aes.c",
        C99_DIR / "test_dri_gem_aes_vdi.c",
        REPO_ROOT / "src" / "caustic" / "gem_aes_kernel.py",
        Path(__file__),
    ):
        assert "\u2014" not in p.read_text(encoding="utf-8"), f"Em dash found in {p}"

    # Compile and run the C99 ASan+UBSan verification binary directly
    gcc = shutil.which("gcc")
    assert gcc is not None
    out_bin = tmp_path / "test_dri_gem_aes_vdi"
    subprocess.run(
        [
            gcc,
            "-std=c99",
            "-O2",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-fsanitize=address,undefined",
            str(C99_DIR / "dri_gem_vdi.c"),
            str(C99_DIR / "dri_gem_aes.c"),
            str(C99_DIR / "test_dri_gem_aes_vdi.c"),
            "-o",
            str(out_bin),
        ],
        check=True,
    )
    res = subprocess.run([str(out_bin)], capture_output=True, text=True, check=True)
    assert "PASS: dri_gem_vdi + dri_gem_aes" in res.stdout


def test_oren_iterative_map_tree_indirect_extype_tedinfo_and_g_cicon() -> None:
    tree = GemObjectTree("OREN_DLG", root_w=400, root_h=240)
    p1 = tree.append_object(parent=0, ob_type=G_BOX, ob_x=10, ob_y=10, ob_w=160, ob_h=100, name="P1")
    c1 = tree.append_object(parent=p1, ob_type=G_BUTTON, ob_flags=OF_SELECTABLE, ob_x=5, ob_y=5, ob_w=60, ob_h=20, name="C1")
    c2 = tree.append_object(parent=p1, ob_type=G_BUTTON, ob_flags=OF_SELECTABLE, ob_x=5, ob_y=30, ob_w=60, ob_h=20, name="C2")
    p2 = tree.append_object(parent=0, ob_type=G_BOX, ob_x=180, ob_y=10, ob_w=180, ob_h=100, name="P2")
    c3 = tree.append_object(
        parent=p2,
        ob_type=G_BUTTON | 0x0500,
        ob_flags=OF_SELECTABLE | OF_INDIRECT,
        ob_spec="IND_SLOT_1",
        ob_x=10,
        ob_y=10,
        ob_w=80,
        ob_h=24,
        name="C3_EXT",
    )

    # Iterative O(1)-stack full walk & prune-on-False callback (rsrctree.5)
    assert tree.map_tree(0) == [0, p1, c1, c2, p2, c3]
    pruned = tree.map_tree(0, fn=lambda idx, _ax, _ay, _d: idx != p1)
    assert pruned == [0, p1, p2, c3]

    # High-byte extended ob_type >> 8 & OF_INDIRECT resolution
    assert tree.objc_extype(c3) == 5
    assert tree.objc_basetype(c3) == G_BUTTON
    tree.set_indirect_spec("IND_SLOT_1", "RESOLVED_LABEL", aux_data={"tag": "ext5"})
    assert tree.resolve_indirect(c3) == ("RESOLVED_LABEL", {"tag": "ext5"})

    # TEDINFO te_ptmplt ('_' slots + '@' blank sentinel + te_pvalid validation) & objc_edit
    ted = TedInfo(te_ptext="@", te_ptmplt="Date: __/__/____", te_pvalid="99999999")
    assert ted.format_template() == "Date: __/__/____"
    assert ted_validate_char("9", "5") is True and ted_validate_char("9", "Z") is False
    ed = tree.append_object(parent=p2, ob_type=G_FTEXT, ob_flags=OF_EDITABLE, ob_x=10, ob_y=40, ob_w=150, ob_h=24, name="ED_DATE")
    tree.attach_tedinfo(ed, ted)
    r_init = tree.objc_edit(ed, "", 0, ED_INIT)
    assert r_init["cursor_idx"] == 0 and r_init["formatted"] == "Date: __/__/____"
    assert tree.objc_edit(ed, "X", 0, ED_CHAR)["rejected"] is True
    cur = 0
    for d in "12302026":
        er = tree.objc_edit(ed, d, cur, ED_CHAR)
        assert er["ok"] is True
        cur = er["cursor_idx"]
    assert ted.format_template() == "Date: 12/30/2026"

    # G_CICON (33) resolution fallback: ARGB32 (32-plane) -> SM124 1-bit monochrome (1-plane)
    ci_obj = tree.append_object(parent=0, ob_type=G_CICON, ob_x=20, ob_y=130, ob_w=16, ob_h=16, name="ICON_ZOE")
    cicon = GemCicon(w=16, h=16, mono_data=[0xFFFF] * 16, argb32_data=[0xFF3B82F6] * 256)
    tree.attach_cicon(ci_obj, cicon)
    draw32 = [d for d in tree.objc_draw(0, 8, nplanes=32) if d["id"] == ci_obj][0]
    draw1 = [d for d in tree.objc_draw(0, 8, nplanes=1) if d["id"] == ci_obj][0]
    assert draw32["cicon"]["mode"] == "ARGB32" and draw32["cicon"]["used_planes"] == 32
    assert draw1["cicon"]["mode"] == "SM124_MONO_1BIT" and draw1["cicon"]["used_planes"] == 1


def test_aes4_windows_trylock_graf_mouse_smart_redraw_menus_xbra_cookies() -> None:
    bus = GemApplBus()
    ap1 = bus.appl_find("PROJECTOR")
    ap2 = bus.appl_find("OCEAN")
    da_ap = bus.appl_init("ZOE_ACC", app_type=APP_ACCESSORY)
    wm = GemAes4WindowManager(bus, desktop=(0, 0, 1080, 620))

    # Non-blocking try-lock wind_update (257 / 259)
    assert wm.wind_update(ap1, BEG_UPDATE_TRY) == 1
    assert wm.wind_update(ap2, BEG_UPDATE_TRY) == 0  # contention -> 0 immediately
    assert wm.wind_update(ap1, END_UPDATE) == 0
    assert wm.wind_update(ap2, BEG_MCTRL_TRY) == 1
    assert wm.wind_update(ap1, BEG_MCTRL_TRY) == 0
    assert wm.wind_update(ap2, END_MCTRL) == 0

    # graf_mouse ownership (M_SAVE, M_RESTORE, M_LAST, M_FORCE)
    graf = GrafDirectManipulation()
    assert graf.graf_mouse(HOURGLASS, ap_id=ap1) == HOURGLASS
    assert graf.graf_mouse(M_SAVE, ap_id=ap1) == HOURGLASS
    assert graf.graf_mouse(THIN_CROSS, ap_id=ap1) == THIN_CROSS
    assert graf.graf_mouse(ARROW, ap_id=ap2) == -5  # locked by ap1
    assert graf.graf_mouse(M_LAST, ap_id=ap1) == HOURGLASS
    assert graf.graf_mouse(POINT_HAND, ap_id=ap1) == POINT_HAND
    assert graf.graf_mouse(M_RESTORE, ap_id=ap1) == HOURGLASS
    assert graf.graf_mouse(ARROW | M_FORCE, ap_id=ap2) == ARROW and graf.mouse_owner_ap_id == ap2

    # AES 4.0 / MagiC Windows: WF_NEWDESK/SCREEN/COLOR/DCOLOR/OWNER/BEVENT/BOTTOM/ICONIFY/TOOLBAR/SHADE
    desk_tree = GemObjectTree("DESK", 1080, 620)
    assert wm.wind_set(0, WF_NEWDESK, desk_tree)["has_newdesk"] is True
    assert wm.wind_get(0, WF_NEWDESK)["tree"] is desk_tree
    assert wm.wind_set(0, WF_SCREEN, 0xA0000, 16384)["ok"] is True
    assert wm.wind_get(0, WF_SCREEN)["length"] == 16384
    assert wm.wind_set(0, WF_DCOLOR, 2, 9)["value"] == 9
    assert wm.wind_get(0, WF_DCOLOR, 2)["value"] == 9

    w1 = wm.wind_create(ap1, 0x0FFF, (20, 20, 240, 180))
    w2 = wm.wind_create(ap2, 0x0FFF, (120, 60, 240, 180))
    assert wm.wind_open(w1, (20, 20, 240, 180)) is True
    assert wm.wind_open(w2, (120, 60, 240, 180)) is True
    assert wm.wind_set(w1, WF_COLOR, 1, 12)["value"] == 12
    assert wm.wind_get(w1, WF_COLOR, 1)["value"] == 12
    own = wm.wind_get(w1, WF_OWNER)
    assert own["owner"] == ap1 and own["above"] == w2 and own["below"] == -1

    # WF_BEVENT click-through without topping
    wm.wind_set(w1, WF_BEVENT, 1)
    ct = wm.wind_click(40, 40)
    assert ct["wh"] == w1 and ct["topped"] is False and ct.get("click_through") is True and wm.top_wh == w2
    wm.wind_set(w1, WF_BEVENT, 0)
    tp = wm.wind_click(40, 40)
    assert tp["wh"] == w1 and tp["topped"] is True and wm.top_wh == w1
    assert bus.appl_read(ap2)[0]["msg_type"] == WM_UNTOPPED
    assert bus.appl_read(ap1)[0]["msg_type"] == WM_ONTOP

    # WF_BOTTOM / WM_BOTTOMED
    wm.wind_set(w1, WF_BOTTOM)
    assert wm.top_wh == w2
    assert bus.appl_read(ap1)[0]["msg_type"] == WM_BOTTOMED
    assert bus.appl_read(ap2)[0]["msg_type"] == WM_ONTOP

    # WF_TOOLBAR / WM_TOOLBAR
    work_before = wm.wind_get(w1, WF_WORKXYWH)["rect"]
    tb_tree = GemObjectTree("TB", 240, 24)
    wm.wind_set(w1, WF_TOOLBAR, tb_tree, 24)
    work_after = wm.wind_get(w1, WF_WORKXYWH)["rect"]
    assert work_after[1] == work_before[1] + 24 and work_after[3] == work_before[3] - 24
    wm.wind_click_toolbar(w1, 1)
    assert bus.appl_read(ap1)[0]["msg_type"] == WM_TOOLBAR

    # WF_ICONIFY / WM_ICONIFY / WF_UNICONIFY / WM_ALLICONIFY & WF_SHADE / WM_SHADED / WM_UNSHADED
    wm.wind_set(w1, WF_ICONIFY)
    assert bus.appl_read(ap1)[0]["msg_type"] == WM_ICONIFY
    wm.wind_set(w1, WF_UNICONIFY)
    assert bus.appl_read(ap1)[0]["msg_type"] == WM_UNICONIFY
    wm.wind_alliconify(ap1)
    assert bus.appl_read(ap1)[0]["msg_type"] == WM_ALLICONIFY
    wm.wind_set(w2, WF_SHADE, True)
    assert bus.appl_read(ap2)[0]["msg_type"] == WM_SHADED
    wm.wind_set(w2, WF_SHADE, False)
    assert bus.appl_read(ap2)[0]["msg_type"] == WM_UNSHADED

    # MagiC Smart Redraw: <= 2 disjoint L-shaped delta strips
    sr = wm.smart_redraw_rects((10, 20, 100, 80), (10, 20, 150, 120))
    assert sr["count"] == 2 and sr["area_exposed"] == (150 * 120 - 100 * 80)

    # Hierarchical menus, MN_SET (200ms / 10000ms), menu_click, & 6-slot DA lifecycle with AC_CLOSE teardown
    menus = GemMenuManager(bus)
    mns = menus.menu_settings(0)["mn_set"]
    assert mns["display_ms"] == 200 and mns["drag_ms"] == 10000
    assert menus.menu_click(1, setit=True) == 1
    assert menus.menu_attach(ME_ATTACH, 3, sub_tree=desk_tree, sub_root=0, scroll=True)["ok"] is True
    assert menus.menu_attach(ME_INQUIRE, 3)["submenu"]["scroll"] is True
    assert menus.menu_popup(desk_tree, 50, 50, click_obj=0)["selected_obj"] == 0
    assert menus.menu_attach(ME_REMOVE, 3)["removed"] is True

    reg = menus.menu_register(da_ap, "  Zoe Monitor")
    mid = reg["menu_id"]
    menus.ac_open(mid)
    assert bus.appl_read(da_ap)[0]["msg_type"] == AC_OPEN
    da_w = wm.wind_create(da_ap, 0x0001, (30, 30, 120, 90))
    wm.wind_open(da_w, (30, 30, 120, 90))
    acl = menus.ac_close(mid, wm=wm)
    assert da_w in acl["closed_windows"] and da_w not in wm.windows and acl["resident_retained"] is True
    assert bus.appl_read(da_ap)[0]["msg_type"] == AC_CLOSE
    assert menus.menu_unregister(mid) is True

    # evnt_dclick, 0x0100 negated multi-button OR matching, xgrf_stepcalc & xgrf_2box
    ev = GemEventScheduler()
    assert ev.evnt_dclick() == 2 and ev.evnt_dclick(4, setit=True) == 4
    m_or = ev.match_button(live_btn=2, bclicks=EVNT_BCLICK_NEGATE | 1, bmask=3, bstate=0)
    assert m_or["matched"] is True and m_or["negated_or_mode"] is True
    sc = graf.xgrf_stepcalc(16, 16, 100, 100, 200, 120)
    assert sc["cx"] == 200 and sc["cy"] == 160 and sc["cnt"] >= 2
    frames = graf.xgrf_2box(sc["cx"], sc["cy"], 16, 16, 0, sc["cnt"], sc["xstep"], sc["ystep"], doubled=True)
    assert len(frames) == sc["cnt"] * 2

    # XBRA 12-byte hook chain (middle unlink), Cookie Jar, appl_getinfo, appl_search, rsrc_rcfix, appl_read(-1)
    xbra = XbraRegistry()
    assert len(XbraRegistry.pack_header12("ZOE1", 0)) == 12
    assert xbra.install(0, "HK01", "h1")["ok"] is True
    assert xbra.install(0, "HK02", "h2")["ok"] is True
    assert xbra.install(0, "HK03", "h3")["ok"] is True
    assert xbra.install(0, "HK02", "dup")["ok"] is False
    assert xbra.unlink(0, "HK02")["chain_ids"] == ["HK03", "HK01"]
    assert xbra.walk(0) == ["HK03", "HK01"]

    jar = SystemCookieJar()
    assert jar.get_cookie("MagX") == 0x0600 and jar.get_cookie("NUCL") == 0x00040000
    assert jar.set_cookie("ZOE4", 0xCAFEBABE)["ok"] is True
    assert jar.get_cookie("ZOE4") == 0xCAFEBABE

    assert bus.appl_getinfo(6)["out"][0] == 1 and bus.appl_getinfo(11)["out"][2] == 3
    found = []
    srch = bus.appl_search(APP_FIRST)
    while srch["found"]:
        found.append(srch["name"])
        srch = bus.appl_search(APP_NEXT)
    assert "PROJECTOR" in found and "ZOE_ACC" in found

    rsc = GemResourceStore()
    rcf = rsc.rsrc_rcfix([
        {"ob_type": G_BOX, "ob_x": 0, "ob_y": 0, "ob_w": 20, "ob_h": 10},
        {"parent": 0, "ob_type": G_BUTTON, "ob_x": 0x0201, "ob_y": 0x0002, "ob_w": 10, "ob_h": 2, "ob_spec": "OK"},
    ])
    assert rcf["ok"] is True and rcf["tree"].objects[1].ob_x == 10 and rcf["tree"].objects[1].ob_y == 32

    bus.set_current_app(ap1)
    assert bus.appl_read(APR_NOWAIT) == []
    bus.appl_write(ap1, [GEM_NODE_FOCUS, ap2, 0, 1])
    assert len(bus.appl_peek(APR_NOWAIT)) == 1
    assert bus.appl_read(APR_NOWAIT)[0]["msg_type"] == GEM_NODE_FOCUS
    assert bus.appl_read(APR_NOWAIT) == []


def test_wdialog_magic4_non_modal_widget_libraries() -> None:
    bus = GemApplBus()
    wm = GemAes4WindowManager(bus)
    forms = GemFormManager()

    # 1. WdlgWindowedDialog (wdlg_*) + form_keybd (55) + form_button (56)
    dlg_tree = GemObjectTree("WDLG_TEST", 320, 160)
    ed1 = dlg_tree.append_object(parent=0, ob_type=G_FTEXT, ob_flags=OF_EDITABLE, ob_spec="A", ob_x=10, ob_y=10, ob_w=120, ob_h=24, name="ED1")
    ed2 = dlg_tree.append_object(parent=0, ob_type=G_FTEXT, ob_flags=OF_EDITABLE, ob_spec="B", ob_x=10, ob_y=40, ob_w=120, ob_h=24, name="ED2")
    rb1 = dlg_tree.append_object(parent=0, ob_type=G_BUTTON, ob_flags=OF_SELECTABLE | OF_RBUTTON, ob_state=OS_SELECTED, ob_x=10, ob_y=70, ob_w=60, ob_h=24, name="RB1")
    rb2 = dlg_tree.append_object(parent=0, ob_type=G_BUTTON, ob_flags=OF_SELECTABLE | OF_RBUTTON, ob_state=OS_NORMAL, ob_x=80, ob_y=70, ob_w=60, ob_h=24, name="RB2")
    okb = dlg_tree.append_object(parent=0, ob_type=G_BUTTON, ob_flags=OF_SELECTABLE | OF_DEFAULT | OF_EXIT | OF_TOUCHEXIT, ob_x=150, ob_y=70, ob_w=80, ob_h=24, name="OK")

    wdlg = WdlgWindowedDialog.wdlg_create(dlg_tree, title="Calibration")
    assert wdlg.wdlg_open(wm, bus.appl_find("PROJECTOR"), 50, 60)["ok"] is True
    assert wdlg.wdlg_set_edit(ed1) == ed1
    assert wdlg.wdlg_evnt(forms, kchar="\t")["edit_obj"] == ed2
    assert wdlg.wdlg_evnt(forms, click_obj=rb2)["cont"] == 1
    assert dlg_tree.objects[rb1].ob_state == OS_NORMAL and dlg_tree.objects[rb2].ob_state == OS_SELECTED
    dclick_exit = wdlg.wdlg_evnt(forms, click_obj=okb, clicks=2)
    assert dclick_exit["cont"] == 0 and dclick_exit["exit_obj"] == (okb | 0x8000)
    assert len(wdlg.wdlg_redraw()) >= 5
    assert wdlg.wdlg_set_iconify(wm)["iconified"] is True
    assert wdlg.wdlg_set_uniconify(wm)["iconified"] is False
    assert wdlg.wdlg_close(wm)["ok"] is True
    assert wdlg.wdlg_delete(wm) is True

    # 2. LboxNativeList (lbox_*) dual-slider vertical A + horizontal B
    items = [f"ITEM_{i:02d}_ABCDEFGHIJKLMNOPQRSTUVWXYZ" for i in range(12)]
    lb = LboxNativeList.lbox_create(items, visible_rows=4, visible_cols=10)
    assert lb.lbox_cnt_items() == 12
    assert lb.lbox_set_asldr(500) == 4 and lb.lbox_get_afirst() == 4
    assert lb.lbox_set_bsldr(500) > 0 and lb.lbox_get_bfirst() > 0
    upd = lb.lbox_do(1)  # clicks row first_a + 1 == 5
    assert lb.lbox_get_slct_idx() == 5 and len(upd["visible_rows"]) == 4
    assert lb.lbox_delete() is True

    # 3. XtedScrollField horizontal scroll + te_pvalid enforcement
    xted = XtedScrollField(view_width=8, max_len=32, pvalid="A")
    ins = xted.insert("HELLOWORLDGEM123")
    assert ins["accepted"] == 13 and ins["rejected"] == 3  # '123' rejected by 'A' mask
    assert ins["text"] == "HELLOWORLDGEM" and ins["scroll_offset"] == 5 and ins["visible"] == "WORLDGEM"
    assert xted.move_cursor(2)["scroll_offset"] == 2
    assert xted.backspace()["text"] == "HLLOWORLDGEM"
    assert xted.delete()["text"] == "HLOWORLDGEM"

    # 4. FntsFontSelector, PdlgPrintDialog, FlydialDialog
    fnts = FntsFontSelector.fnts_create()
    assert fnts.fnts_open(1, 12)["open"] is True
    fres = fnts.fnts_do(select_id=11, select_pt=18, confirm=True)
    assert fres["info"]["name"] == "Swiss Sans (Speedo)" and fnts.fnts_get_style()["pt"] == 18
    assert fnts.fnts_close() is True and fnts.fnts_delete() is True

    pdlg = PdlgPrintDialog.pdlg_create()
    assert pdlg.pdlg_open()["open"] is True
    pres = pdlg.pdlg_do({"device": "SM124_MONO1", "dpi": 600, "copies": 2}, action="PRINT")
    assert pres["settings"]["device"] == "SM124_MONO1" and pres["settings"]["dpi"] == 600
    assert pdlg.pdlg_close() is True and pdlg.pdlg_delete() is True

    fly = FlydialDialog(GemObjectTree("FLY", 200, 120))
    assert fly.open(100, 100)["ok"] is True
    dr = fly.drag_to(300, 220)
    assert dr["restored_rect"] == [100, 100, 200, 120] and dr["new_rect"] == [300, 220, 200, 120]
    assert fly.close()["restored_rect"] == [300, 220, 200, 120]


def test_multitos_supervision_and_gemdos_process_isolation() -> None:
    rt = GemAesKernelRuntime()
    sup: MultiTosShellSupervisor = rt.supervisor
    proj_id = rt.ipc_bus.appl_find("PROJECTOR")
    ocean_id = rt.ipc_bus.appl_find("OCEAN")

    # MultiTOS shel_write modes 0, 1, 3, 7, 8, 9, 10
    l0 = sup.shel_write(SWM_LAUNCH, 1, 0, "/gem/BENCH.PRG", "--fast", src_ap_id=proj_id)
    l1 = sup.shel_write(SWM_LAUNCHNOW, 1, 0, "/gem/WORKER.PRG", "", src_ap_id=proj_id)
    l3 = sup.shel_write(SWM_LAUNCHACC, 1, 0, "/gem/ZOE.ACC", "", src_ap_id=proj_id)
    assert l0["ok"] and l1["ok"] and l3["ok"] and l3["menu_id"] >= 0
    assert sup.shel_write(SWM_NEWMSG, 1, 0, src_ap_id=ocean_id)["ok"] is True
    assert sup.shel_write(SWM_ENVIRON, 1, 0, "LEDGER_SEAL=SHA384")["environ"]["LEDGER_SEAL"] == "SHA384"
    assert sup.shel_envrn("LEDGER_SEAL=") == "SHA384"
    assert sup.shel_write(SWM_BROADCAST, src_ap_id=proj_id, broadcast_words=[GEM_APERTURE_SET, proj_id, 0, 50])["ok"] is True
    assert sup.shel_write(SWM_AESMSG, cmd="SYNC", src_ap_id=proj_id)["accepted"] is True

    # Shutdown veto (AP_TERM=50 -> AP_TFAIL=51 while sealing SHA-384 ledger) & clean retry
    sup.veto_shutdown(ocean_id, reason="sealing_sha384_ledger")
    sd_veto = sup.shel_write(SWM_SHUTDOWN, src_ap_id=proj_id)
    assert sd_veto["ok"] is False and sd_veto["shutdown_aborted"] is True
    proj_msgs = rt.ipc_bus.appl_read(proj_id)
    assert any(m["msg_type"] == AP_TFAIL and m["payload"]["reason"] == "sealing_sha384_ledger" for m in proj_msgs)
    ocean_msgs = rt.ipc_bus.appl_read(ocean_id)
    assert any(m["msg_type"] == AP_TERM for m in ocean_msgs)
    assert sup.clear_veto(ocean_id) is True
    sd_ok = sup.shel_write(SWM_REZCHANGE, src_ap_id=proj_id)
    assert sd_ok["ok"] is True and sd_ok["shutdown_aborted"] is False

    # CH_EXIT (80) delivery to parent on child termination
    ch_res = sup.terminate_child(l1["child_ap_id"], exit_code=0)
    assert ch_res["delivered"] is True and ch_res["msg_type"] == CH_EXIT
    assert any(m["msg_type"] == CH_EXIT and m["words_16b"][3] == l1["child_ap_id"] for m in rt.ipc_bus.appl_read(proj_id))

    # shel_find, shel_rdef/shel_wdef, appl_bvset, appl_yield
    assert sup.shel_find("ZOE.RSC", search_paths=["/gem/rsc"], existing_files=["/gem/rsc/ZOE.RSC"])["found"] is True
    assert sup.shel_wdef("TERADESK.PRG", "/gem/desk")["cmd"] == "TERADESK.PRG"
    assert sup.shel_rdef()["dir"] == "/gem/desk"
    assert sup.appl_bvset(0x000F, 0x000C)["bvdisk"] == 0x000F
    assert sup.appl_yield()["yield_count"] == 1

    # GEMDOS Process Isolation: two-stage Pexec(3 -> SHA-384 verify -> 4), Fdup/Fforce, etv_*, MD.m_own cleanup
    gd: GemdosProcessKernel = rt.gemdos
    img_a = b"NUCLIDE_GEMDOS_IMAGE_A_V4"
    img_b = b"NUCLIDE_GEMDOS_IMAGE_B_V4"
    sha_a = hashlib.sha384(img_a).hexdigest()
    sha_b = hashlib.sha384(img_b).hexdigest()

    load_a = gd.pexec(PE_LOAD, path="A.PRG", payload_bytes=img_a, parent_pid=0)
    load_b = gd.pexec(PE_LOAD, path="B.PRG", payload_bytes=img_b, parent_pid=0)
    bp_a, bp_b = load_a["basepage"], load_b["basepage"]

    # Unverified Pexec(4) MUST be refused; tampered SHA-384 MUST fail verification
    assert gd.pexec(PE_GO, basepage=bp_a)["ok"] is False
    assert gd.verify_basepage_sha384(bp_a.pid, "0" * 96)["verified"] is False
    assert gd.verify_basepage_sha384(bp_a.pid, sha_a)["verified"] is True
    assert gd.verify_basepage_sha384(bp_b.pid, sha_b)["verified"] is True
    assert gd.pexec(PE_GO, basepage=bp_a)["executed"] is True
    assert gd.pexec(PE_GO, basepage=bp_b)["executed"] is True

    # Fdup / Fforce atomic handle redirection on PD.p_uft[]
    saved_stdout = gd.fdup(bp_a.pid, 1)
    log_fd = gd.fopen(bp_a.pid, "/tmp/ledger.log")
    ff = gd.fforce(bp_a.pid, 1, log_fd)
    assert ff["ok"] is True and ff["target_name"] == "/tmp/ledger.log"
    assert bp_a.p_uft[1] == bp_a.p_uft[log_fd]
    assert gd.fforce(bp_a.pid, 1, saved_stdout)["target_name"] == "CON:stdout"

    # etv_term, etv_critic, and MD.m_own owner-tagged arena cleanup
    term_events: list[tuple[int, int]] = []
    gd.set_etv_term(bp_a.pid, lambda p, ec: term_events.append((p, ec)))
    gd.set_etv_critic(bp_a.pid, lambda _p, _err, _drv: 0x00010000)  # retry sentinel
    assert gd.trigger_critical_error(bp_a.pid, -11, drive=2)["critic_return"] == 0x00010000
    assert gd.mxalloc(bp_a.pid, 4096)["m_own"] == bp_a.pid
    assert gd.mxalloc(bp_b.pid, 8192)["m_own"] == bp_b.pid
    assert len(gd.arena_blocks_for(bp_a.pid)) == 2  # TPA + mxalloc
    assert len(gd.arena_blocks_for(bp_b.pid)) == 2

    term_a = gd.terminate_process(bp_a.pid, exit_code=0)
    assert term_a["etv_term_hooks_ran"] == 1 and term_events == [(bp_a.pid, 0)]
    assert len(gd.arena_blocks_for(bp_a.pid)) == 0  # all A MD.m_own blocks swept!
    assert len(gd.arena_blocks_for(bp_b.pid)) == 2  # sibling B untouched!
    assert bp_a.p_uft == {} and bp_a.alive is False

    # ISA Catalog dispatch for newly registered AES 4.0 opcodes
    assert "appl_getinfo" in GEM_FULL_ISA_CATALOG and "wdlg_create" in GEM_FULL_ISA_CATALOG
    assert rt.dispatch_isa_op("appl_getinfo", [11])["ok"] is True
    assert rt.dispatch_isa_op("menu_settings", [])["mn_set"]["display_ms"] == 200
    assert rt.dispatch_isa_op("appl_yield", [])["yield_count"] == 2
