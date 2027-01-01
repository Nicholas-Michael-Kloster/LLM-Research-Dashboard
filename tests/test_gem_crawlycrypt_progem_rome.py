"""Comprehensive Verification Suite for Tim Oren ProGEM, Compendium Errata #1 & Rome OS R:\\ATARI_ST.

Tests:
  - C99 `ProGemErrataC99` (`libdri_gem_aes.so`): `form_hot` (fixed `break_y` `pxy[2]`), `dos_error`,
    `align_x`, `decode_colrwd`, ST 30-char `parse_form_alert_st`, and `menu_popup_ex` (`mn_keystate`).
  - Pure-Python `tim_oren_form_hot` & `tim_oren_dos_error` 1:1 parity with C99.
  - `COMPENDIUM_ERRATA_CATALOG` (all 9 Errata #1 fixes) & `get_atari_stack_status()`.
  - Live loopback Rome OS HTTP server (`tools/rome_os/zoe_gem_desktop.py`) serving all 5
    `/api/rome/atari/*` endpoints (GET + POST) and `#win-atari-st` HTML presence + `sync_rome_os.py --check`.
"""
from __future__ import annotations

from http.server import ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import threading
import urllib.request

from caustic.gem_aes_kernel import (
    G_BOX,
    G_BUTTON,
    OF_HIDETREE,
    OF_NONE,
    OF_SELECTABLE,
    OS_DISABLED,
    OS_NORMAL,
    GemdosProcessKernel,
    GemObjectTree,
    tim_oren_dos_error,
    tim_oren_form_hot,
)
from caustic.gem_atari_stack import (
    COMPENDIUM_ERRATA_CATALOG,
    CONSTITUTIONAL_INVARIANTS,
    DRI_AES_NIL,
    DRI_G_BOX,
    DRI_G_BUTTON,
    DRI_OF_HIDETREE,
    DRI_OF_NONE,
    DRI_OF_SELECTABLE,
    DRI_OS_DISABLED,
    DRI_OS_NORMAL,
    ProGemErrataC99,
    get_atari_stack_status,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def _assert_all_7_constitutional(obj: dict) -> None:
    for k, expected in CONSTITUTIONAL_INVARIANTS.items():
        if k in obj:
            assert obj[k] is expected, f"Top-level invariant {k} mismatch"
        if "constitutional" in obj:
            assert obj["constitutional"][k] is expected, f"constitutional.{k} mismatch"
        if "safety_invariants" in obj:
            assert obj["safety_invariants"][k] is expected, f"safety_invariants.{k} mismatch"


def test_progem_errata_c99_and_python_parity() -> None:
    pg = ProGemErrataC99(desk_w=640, desk_h=400)
    assert pg.size() > 1000

    # Build identical object trees in C99 and Python GemObjectTree:
    #   root: (0, 0, 320, 200)
    #   b1 (selectable): (20, 20, 80, 30)       -> y in [20, 50)
    #   b2 (selectable): (20, 120, 80, 30)      -> y in [120, 150)
    #   b3 (selectable): (180, 60, 80, 40)      -> x in [180, 260)
    #   b_hid (HIDETREE): (60, 60, 50, 50)      -> MUST be ignored
    #   b_dis (DISABLED): (60, 60, 50, 50)      -> MUST be ignored
    _, c_root = pg.obj_alloc(DRI_G_BOX, DRI_OF_NONE, DRI_OS_NORMAL, 0, 0, 0, 320, 200)
    _, c_b1 = pg.obj_alloc(DRI_G_BUTTON, DRI_OF_SELECTABLE, DRI_OS_NORMAL, 0, 20, 20, 80, 30)
    _, c_b2 = pg.obj_alloc(DRI_G_BUTTON, DRI_OF_SELECTABLE, DRI_OS_NORMAL, 0, 20, 120, 80, 30)
    _, c_b3 = pg.obj_alloc(DRI_G_BUTTON, DRI_OF_SELECTABLE, DRI_OS_NORMAL, 0, 180, 60, 80, 40)
    _, c_hid = pg.obj_alloc(DRI_G_BUTTON, DRI_OF_SELECTABLE | DRI_OF_HIDETREE, DRI_OS_NORMAL, 0, 60, 60, 50, 50)
    _, c_dis = pg.obj_alloc(DRI_G_BUTTON, DRI_OF_SELECTABLE, DRI_OS_DISABLED, 0, 60, 60, 50, 50)
    for ch in (c_b1, c_b2, c_b3, c_hid, c_dis):
        assert pg.objc_add(c_root, ch) == 0

    py_tree = GemObjectTree("PROGEM_HOT", root_w=320, root_h=200)
    py_tree.append_object(parent=0, ob_type=G_BUTTON, ob_flags=OF_SELECTABLE, ob_state=OS_NORMAL, ob_x=20, ob_y=20, ob_w=80, ob_h=30, name="B1")
    py_tree.append_object(parent=0, ob_type=G_BUTTON, ob_flags=OF_SELECTABLE, ob_state=OS_NORMAL, ob_x=20, ob_y=120, ob_w=80, ob_h=30, name="B2")
    py_tree.append_object(parent=0, ob_type=G_BUTTON, ob_flags=OF_SELECTABLE, ob_state=OS_NORMAL, ob_x=180, ob_y=60, ob_w=80, ob_h=40, name="B3")
    py_tree.append_object(parent=0, ob_type=G_BUTTON, ob_flags=OF_SELECTABLE | OF_HIDETREE, ob_state=OS_NORMAL, ob_x=60, ob_y=60, ob_w=50, ob_h=50, name="HID")
    py_tree.append_object(parent=0, ob_type=G_BUTTON, ob_flags=OF_SELECTABLE, ob_state=OS_DISABLED, ob_x=60, ob_y=60, ob_w=50, ob_h=50, name="DIS")

    # Test outside root, inside b1, and neutral band vertically between b1 (y=20..50) and b2 (y=120..150)
    # Cursor at (70, 80) sits directly below b1 and directly above b2 (proving fixed break_y pxy[2] check!)
    test_coords = [
        (400, 100),  # outside root -> m1_exit=0, root_rect
        (40, 30),    # hits b1
        (70, 80),    # neutral space between b1 & b2 (inside HID & DIS which must be ignored!)
        (200, 75),   # hits b3
        (140, 80),   # neutral space left of b3
    ]
    for mx, my in test_coords:
        c_hot = pg.form_hot(c_root, mx, my)
        p_hot = tim_oren_form_hot(py_tree, mx, my)
        k_hot = GemdosProcessKernel.tim_oren_form_hot(py_tree, mx, my)
        assert c_hot["ok"] is True and p_hot["ok"] is True
        assert c_hot["hot_obj"] == p_hot["hot_obj"] == k_hot["hot_obj"]
        assert c_hot["m1_exit"] == p_hot["m1_exit"]
        assert c_hot["hot_rect"] == p_hot["hot_rect"]

    # Specifically verify (70, 80) empty rect is bounded vertically by b1 bottom (y>=50) and b2 top (y+h<=120)
    mid = pg.form_hot(c_root, 70, 80)
    assert mid["hot_obj"] == DRI_AES_NIL and mid["m1_exit"] == 1
    rx, ry, rw, rh = mid["hot_rect"]
    assert rx <= 70 < rx + rw and ry <= 80 < ry + rh
    assert ry >= 50 and (ry + rh) <= 120  # Fixed break_y trimmed cleanly around both b1 and b2!

    # Tim Oren gemdos.15 dos_error C99 <-> Python parity
    for tos_err, expected in ((-33, 2), (-34, 3), (-39, 8), (-49, 18), (-50, -50), (-66, -66), (0, 0)):
        assert pg.dos_error(tos_err) == expected
        assert tim_oren_dos_error(tos_err) == expected
        assert GemdosProcessKernel.tim_oren_dos_error(tos_err) == expected

    # Tim Oren vditext.10 align_x word rounding
    assert pg.align_x(0) == 0
    assert pg.align_x(7) == 0
    assert pg.align_x(8) == 16
    assert pg.align_x(13) == 16
    assert pg.align_x(23) == 16
    assert pg.align_x(24) == 32

    # Tim Oren hooks.11 decode_colrwd
    # ob_spec: border=2 (forced odd -> 1), bdc=3, chc=5, hatch bit7=1, pat=4, bgc=1 -> 0x000235C1
    cw = pg.decode_colrwd(0x000235C1)
    assert cw["bgc"] == 1 and cw["chc"] == 5 and cw["bdc"] == 3
    assert cw["fill_interior_name"] == "hatch" and cw["fill_style"] == 4
    assert cw["border_width"] == 1
    assert pg.decode_colrwd(0x00000070)["fill_interior_name"] == "solid"
    assert pg.decode_colrwd(0x00000000)["fill_interior_name"] == "hollow"

    # Compendium Errata #1: Atari ST form_alert enforces max 30 chars/line (rejects 31 chars)
    ok_30 = pg.parse_form_alert_st(1, "[1][" + ("A" * 30) + "][OK]")
    assert ok_30["ok"] is True and ok_30["lines"] == ["A" * 30]
    bad_31 = pg.parse_form_alert_st(1, "[1][" + ("B" * 31) + "][OK]")
    assert bad_31["ok"] is False

    # Compendium Errata #1: menu_popup_ex returns 5th MENU field mn_keystate
    assert pg.inject_key(0x1E61, 0x0005) == 0  # Right-Shift + Ctrl
    pop = pg.menu_popup_ex(c_root, 10, 10, c_b1)
    assert pop["ok"] is True and pop["mn_item"] == c_b1 and pop["mn_keystate"] == 0x0005


def test_compendium_errata_catalog_and_stack_status() -> None:
    expected_keys = {
        "FSMC_GDOS_INFO",
        "FCNTL_13_OPS",
        "FORM_ALERT_30C_CAP",
        "MENU_MN_KEYSTATE",
        "AC_OPEN_MSG4",
        "SMALLER_BIT14",
        "PEXEC_MODE_6",
        "MEMORY_SYS_61",
        "SPEEDO_FONT_PLUS_5000",
    }
    assert expected_keys.issubset(COMPENDIUM_ERRATA_CATALOG.keys())
    assert len(COMPENDIUM_ERRATA_CATALOG["FCNTL_13_OPS"]["constants"]) == 13
    assert COMPENDIUM_ERRATA_CATALOG["FORM_ALERT_30C_CAP"]["constants"]["MAX_LINE_CHARS_ST"] == 30
    assert COMPENDIUM_ERRATA_CATALOG["AC_OPEN_MSG4"]["constants"]["AC_OPEN_MENU_ID_WORD"] == 4
    assert COMPENDIUM_ERRATA_CATALOG["SMALLER_BIT14"]["constants"]["SMALLER_MASK"] == 0x4000
    assert COMPENDIUM_ERRATA_CATALOG["PEXEC_MODE_6"]["constants"]["PE_GO_FREE"] == 6
    assert COMPENDIUM_ERRATA_CATALOG["MEMORY_SYS_61"]["constants"]["DEVICE_ID"] == 61
    assert COMPENDIUM_ERRATA_CATALOG["SPEEDO_FONT_PLUS_5000"]["constants"]["SPEEDO_ID_OFFSET"] == 5000

    st = get_atari_stack_status()
    assert st["ok"] is True and st["all_available"] is True
    assert set(st["libraries"].keys()) == {"atari_blitter", "gemdos_exec", "xhdi_unix", "progem_errata"}
    for lib_info in st["libraries"].values():
        assert lib_info["available"] is True and lib_info["sizeof_bytes"] > 0
    _assert_all_7_constitutional(st)


def test_rome_os_live_http_atari_endpoints_and_win_atari_st_html(tmp_path: Path) -> None:
    desk_path = REPO_ROOT / "tools" / "rome_os" / "zoe_gem_desktop.py"
    spec = importlib.util.spec_from_file_location("rome_os_atari_test_mod", str(desk_path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    # Confirm HTML source mounts R:\ATARI_ST icon and #win-atari-st with all 5 tabs
    src = desk_path.read_text(encoding="utf-8")
    assert 'id="win-atari-st"' in src
    assert "R:\\\\ATARI_ST" in src
    for tab_id in (
        "atari-tab-blitter",
        "atari-tab-gemdos",
        "atari-tab-xhdi",
        "atari-tab-progem",
        "atari-tab-codecs",
    ):
        assert tab_id in src
    assert "\u2014" not in src

    # Spin up live loopback ThreadingHTTPServer on ephemeral port 0
    handler_cls = mod.make_handler(tmp_path)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def _get(path: str) -> tuple[int, dict]:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def _post(path: str, payload: dict) -> tuple[int, dict]:
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    try:
        # 1. GET /api/rome/atari/status
        code, st = _get("/api/rome/atari/status?tos_err=-33&mx=115&my=70")
        assert code == 200 and st["ok"] is True and st["all_available"] is True
        assert st["progem"]["dos_error_translated"] == 2
        assert st["progem"]["menu_popup_ex"]["mn_keystate"] == 4
        assert st["codeheads_audit"]["compliant"] is True
        assert st["errata_count"] == 9
        _assert_all_7_constitutional(st)

        # 2. GET + POST /api/rome/atari/blitter
        code_bg, bg = _get("/api/rome/atari/blitter?hop=3&op=3&skew=4&nfsr=1")
        assert code_bg == 200 and bg["ok"] is True and bg["dst_writes"] == 16 and bg["dst_rmw_reads"] >= 4
        _assert_all_7_constitutional(bg)

        code_bp, bp = _post("/api/rome/atari/blitter", {"hop": 2, "op": 6, "skew": 2, "fxsr": True, "nfsr": False, "hog": True})
        assert code_bp == 200 and bp["ok"] is True and bp["before_ram_hex"] != bp["after_ram_hex"]
        assert bp["cycles_total"] > 0
        _assert_all_7_constitutional(bp)

        # 3. GET + POST /api/rome/atari/gemdos
        code_gg, gg = _get("/api/rome/atari/gemdos")
        assert code_gg == 200 and gg["ok"] is True
        assert gg["sizeof_basepage"] == 256 and gg["sizeof_dta"] == 44
        assert gg["argv"]["sentinel_0x7f"] is True and gg["prg"]["magic_hex"] == "0x601A"
        assert gg["pexec_lifecycle"]["reclaimed_cleanly"] is True
        _assert_all_7_constitutional(gg)

        code_gp, gp = _post("/api/rome/atari/gemdos", {"args": ["--fast", "demo"], "mwc_symbols": False})
        assert code_gp == 200 and gp["ok"] is True
        assert gp["argv"]["args"][1:] == ["--fast", "demo"]
        assert gp["prg"]["sym_format_name"] == "DRI-14B"
        _assert_all_7_constitutional(gp)

        # 4. GET + POST /api/rome/atari/xhdi-unix
        code_xg, xg = _get("/api/rome/atari/xhdi-unix")
        assert code_xg == 200 and xg["ok"] is True
        assert xg["xhdi"]["version_hex"] == "0x0110"
        assert len(xg["xhdi"]["opcodes"]) == 15
        assert xg["unixmode"]["translations"]["foo.c.z"] == "FOO.C_Z"
        assert xg["unixmode"]["translations"]["foo.c.bak"] == "FOO_C.BAK"
        assert xg["unixmode"]["translations"]["/dev/console"] == "CON:"
        assert xg["desktop_inf"]["match"]["app"] == "C:\\BIN\\TEMPUS.PRG"
        _assert_all_7_constitutional(xg)

        code_xp, xp = _post("/api/rome/atari/xhdi-unix", {"unixmode": "/._drC", "unix_path": "a.b.c.d", "filename": "TEST.C"})
        assert code_xp == 200 and xp["ok"] is True
        assert xp["unixmode"]["translations"]["a.b.c.d"] == "A_B.C_D"
        _assert_all_7_constitutional(xp)

        # 5. GET /api/rome/atari/codecs
        code_cg, cg = _get("/api/rome/atari/codecs?q=blitter&limit=5")
        assert code_cg == 200 and cg["ok"] is True
        assert cg["codecs"]["available"] is True
        assert cg["codecs"]["degas_roundtrip"]["bit_exact_roundtrip"] is True
        assert cg["knowledgeset_index"]["available"] is True
        assert cg["knowledgeset_index"]["total_manuals"] == 16
        assert len(cg["knowledgeset_index"]["hits"]) >= 1
        _assert_all_7_constitutional(cg)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    # Confirm tracked Rome OS stays synced with ~/zoe_gem_desktop.py
    sync_script = REPO_ROOT / "tools" / "rome_os" / "sync_rome_os.py"
    res = subprocess.run([sys.executable, str(sync_script), "--check"], capture_output=True, text=True, check=True)
    sync_json = json.loads(res.stdout)
    assert sync_json["desktop_in_sync"] is True
