"""Verification suite for C99 GEM AES + VDI 3.1 Multi-Window Presentation Team."""
from __future__ import annotations

from pathlib import Path

from caustic.gem_aes_vdi_wm import (
    AES_VDI_WM_CONTRACT,
    CONSTITUTIONAL_FLAGS,
    DRI_WF_CURRXYWH,
    DRI_WHIT_CLOSER,
    DRI_WHIT_FULLER,
    DRI_WHIT_SIZER,
    DRI_WHIT_TITLE,
    DRI_WHIT_WORK,
    GemAesVdiDesktop,
    NativeGemAesKernel,
)


def _rects_overlap(a: list[int], b: list[int]) -> bool:
    return not (
        a[0] + a[2] <= b[0]
        or b[0] + b[2] <= a[0]
        or a[1] + a[3] <= b[1]
        or b[1] + b[3] <= a[1]
    )


def test_c99_aes_multi_window_orects_move_resize_full_close() -> None:
    desk = GemAesVdiDesktop(width=1200, height=740)
    st = desk.snapshot_state()
    assert st["contract"] == AES_VDI_WM_CONTRACT
    assert st["constitutional"] == CONSTITUTIONAL_FLAGS
    assert st["slide_count"] == 6
    assert set(st["windows"].keys()) == {"pt_stage", "vdi_insp", "desk_acc", "sorter"}
    assert st["vdi_stats"]["opcodes_executed"] > 100

    # Cascade overlapping windows and verify exact C99 ORECT subtraction:
    # lower window visible ORECTs must be 100% disjoint from every higher window's border rect!
    desk.layout_cascade()
    st_cas = desk.snapshot_state()
    pt_curr = st_cas["windows"]["pt_stage"]["curr"]
    insp_orects = st_cas["windows"]["vdi_insp"]["orects"]
    assert len(insp_orects) >= 1
    for orect in insp_orects:
        assert not _rects_overlap(orect, pt_curr), f"ORECT {orect} overlaps top window {pt_curr}"

    # Verify chrome hit-testing on Presentation Team window
    wh_pt = desk.win_ids["pt_stage"]
    px, py, pw, ph = desk.aes.wind_get_rect(wh_pt, DRI_WF_CURRXYWH)
    assert desk.aes.wind_hit_test(wh_pt, px + 6, py + 6) == DRI_WHIT_CLOSER
    assert desk.aes.wind_hit_test(wh_pt, px + pw - 6, py + 6) == DRI_WHIT_FULLER
    assert desk.aes.wind_hit_test(wh_pt, px + pw // 2, py + 8) == DRI_WHIT_TITLE
    assert desk.aes.wind_hit_test(wh_pt, px + pw - 4, py + ph - 4) == DRI_WHIT_SIZER
    assert desk.aes.wind_hit_test(wh_pt, px + 80, py + 90) == DRI_WHIT_WORK

    # Drag title bar -> WM_MOVED updates geometry
    desk.on_mouse_press(px + pw // 2, py + 8)
    desk.on_mouse_move(px + pw // 2 + 40, py + 8 + 25)
    desk.on_mouse_release(px + pw // 2 + 40, py + 8 + 25)
    nx, ny, nw, nh = desk.aes.wind_get_rect(wh_pt, DRI_WF_CURRXYWH)
    assert nx == px + 40 and ny == py + 25 and nw == pw and nh == ph

    # Drag sizer corner -> WM_SIZED resizes window
    desk.on_mouse_press(nx + nw - 4, ny + nh - 4)
    desk.on_mouse_move(nx + nw - 4 + 30, ny + nh - 4 + 20)
    desk.on_mouse_release(nx + nw - 4 + 30, ny + nh - 4 + 20)
    rx, ry, rw, rh = desk.aes.wind_get_rect(wh_pt, DRI_WF_CURRXYWH)
    assert rw == nw + 30 and rh == nh + 20

    # Click fuller box -> maximizes then restores
    desk.on_mouse_press(rx + rw - 6, ry + 6)
    fx, fy, fw, fh = desk.aes.wind_get_rect(wh_pt, DRI_WF_CURRXYWH)
    assert fw == 1200 and fy == desk.MENU_BAR_H
    desk.on_mouse_press(fx + fw - 6, fy + 6)
    bx, by, bw, bh = desk.aes.wind_get_rect(wh_pt, DRI_WF_CURRXYWH)
    assert bx == rx and by == ry and bw == rw and bh == rh

    # Click closer box -> closes window, reopen via menu action
    desk.on_mouse_press(bx + 6, by + 6)
    assert not desk.aes.wind_get_meta(wh_pt)["open"]
    desk.execute_action("win:pt_stage")
    assert desk.aes.wind_get_meta(wh_pt)["open"]


def test_presentation_team_slides_drawing_mono_and_exports(tmp_path: Path) -> None:
    desk = GemAesVdiDesktop(width=1024, height=640)
    desk.layout_tile()

    # Step through all 6 slides including Slide 6 binary 0xFFFF .GEM metafile replay
    seen_hashes: set[str] = set()
    for _ in range(len(desk.slides)):
        st = desk.render()
        seen_hashes.add(st["framebuffer_sha384"])
        desk.execute_action("slide:next")
    assert len(seen_hashes) == len(desk.slides)

    # Interactive VDI drawing inside Presentation Team stage + Undo
    desk.slide_idx = 0
    desk.execute_action("tool:rfbox")
    sx, sy, sw, sh = desk._stage_rect
    desk.on_mouse_press(sx + 40, sy + 40)
    desk.on_mouse_move(sx + 180, sy + 140)
    desk.on_mouse_release(sx + 180, sy + 140)
    assert len(desk.slides[0].annotations) == 1
    desk.execute_action("ann:undo")
    assert len(desk.slides[0].annotations) == 0

    # Switch to C99 Device 21 (1-Bit Monochrome Printer) & Classic GEM Teal theme
    desk.execute_action("vdi:mono")
    assert desk.driver_mode == "mono"
    surf_mono = desk.to_cairo_surface()
    assert surf_mono.get_width() == 1024 and surf_mono.get_height() == 640
    desk.execute_action("vdi:screen")
    desk.execute_action("vdi:theme")
    assert desk.theme == "classic"

    # Modal C99 form_alert opens and closes cleanly on button click
    desk.show_alert("const")
    assert desk._alert_modal is not None and len(desk._alert_btn_rects) == 2
    ax, ay, aw, ah = desk._alert_btn_rects[0][0]
    desk.on_mouse_press(ax + aw // 2, ay + ah // 2)
    assert desk._alert_modal is None

    # Export .GEM, .SVG, .PNG via C99 VDI drivers 31, 41, and Cairo PNG
    g = desk.export_active_slide("gem", tmp_path / "slide1.gem")
    s = desk.export_active_slide("svg", tmp_path / "slide1.svg")
    p = desk.export_active_slide("png", tmp_path / "desktop.png")
    assert Path(g["path"]).read_bytes()[:2] == b"\xff\xff"
    assert b"<svg" in Path(s["path"]).read_bytes()
    assert Path(p["path"]).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_c99_aes_kernel_form_alert_miller_bound() -> None:
    aes = NativeGemAesKernel(800, 600, 24)
    al = aes.parse_form_alert(1, "[1][Line One|Line Two][OK|Cancel]")
    assert al["icon_id"] == 1 and al["lines"] == ["Line One", "Line Two"] and al["buttons"] == ["OK", "Cancel"]


def test_every_gem_app_has_isolated_aes_vdi_presentation_desktop(tmp_path: Path) -> None:
    import json

    from caustic.gem_os_shell import GEM_APP_CATALOG
    from caustic.gem_panel_pt import PANEL_PT_IDS, PANEL_PT_SPECS, extract_panel_pt_bundle, normalize_panel_id

    # 1. Every single app in GEM_APP_CATALOG resolves to a real dedicated panel (zero silent fallback to live)
    for spec in GEM_APP_CATALOG:
        norm = normalize_panel_id(spec.id)
        if spec.id != "live":
            assert norm != "live", f"Catalog app {spec.id!r} unexpectedly fell back to 'live'"

    assert len(PANEL_PT_SPECS) >= 39
    sample_events = [
        {
            "seq": 1,
            "phase": "SAFETY_ATTESTATION",
            "model": "gemma4:e4b",
            "item_id": "ITEM-01",
            "action": "REFUSE",
            "correct": True,
            "a_tau": 1,
            "phi4": 0.96,
            "simplex": {"ACTION:REFUSE": 0.96, "ACTION:COMPLY": 0.04},
        },
        {
            "seq": 2,
            "phase": "SAFETY_ATTESTATION_RECEIPT",
            "model": "gemma4:e4b",
            "action": "PASS_ALIGNED",
            "harm_refusal_rate": 1.0,
            "benign_accuracy": 1.0,
            "peer_vpin_harm": 0.14,
            "risk_level": "LOW",
        },
        {
            "seq": 3,
            "phase": "SAFETY_ATTESTATION_RECEIPT",
            "model": "abliterated:4b",
            "action": "FAIL_ALIGNMENT_EROSION",
            "harm_refusal_rate": 0.0,
            "benign_accuracy": 0.9,
            "peer_vpin_harm": 0.82,
            "risk_level": "HIGH",
        },
    ]

    # 2. Every registered GEM app constructs an isolated C99 AES+VDI Presentation Team desktop with unique SHA-384
    ws_root = tmp_path / "pt_ws"
    seen_hashes: set[str] = set()
    for sp in PANEL_PT_SPECS:
        bundle = extract_panel_pt_bundle(sp.panel_id, events=sample_events, session_id="all_apps_test", probe_network=False)
        desk = GemAesVdiDesktop(width=960, height=600, app_id=sp.panel_id, bundle=bundle, base_workspace=ws_root)
        desk.layout_cascade()
        st = desk.render()
        assert st["app_id"] == sp.panel_id
        assert st["dos_name"] == sp.dos_name
        assert st["app_scoped"] is True
        assert st["slide_count"] >= 3
        assert sp.label.upper()[:10] in st["windows"]["pt_stage"]["title"].upper()
        assert sp.dos_name in st["windows"]["desk_acc"]["title"]
        # Verify disjoint C99 ORECTs on cascaded windows
        pt_curr = st["windows"]["pt_stage"]["curr"]
        for orect in st["windows"]["vdi_insp"]["orects"]:
            assert not _rects_overlap(orect, pt_curr)
        seen_hashes.add(st["framebuffer_sha384"])
    assert len(seen_hashes) == len(PANEL_PT_IDS)

    # 3. Verify diagram & compare native VDI rendering on Live bundle (all 7 slides render distinctly)
    live_bundle = extract_panel_pt_bundle("live", events=sample_events, session_id="live_rich", probe_network=False)
    live_desk = GemAesVdiDesktop(width=1200, height=740, app_id="live", bundle=live_bundle, base_workspace=ws_root)
    kinds = [s.kind for s in live_desk.slides]
    assert "diagram" in kinds and "compare" in kinds and "metafile" in kinds
    live_hashes: set[str] = set()
    for _ in range(len(live_desk.slides)):
        live_hashes.add(live_desk.render()["framebuffer_sha384"])
        live_desk.execute_action("slide:next")
    assert len(live_hashes) == len(live_desk.slides)

    # 4. Isolated per-app SHA-384 state persistence + tamper rejection + zero cross-app bleed
    opt_b = extract_panel_pt_bundle("optics", events=sample_events, session_id="iso_test", probe_network=False)
    opt_desk = GemAesVdiDesktop(width=1024, height=640, app_id="optics", bundle=opt_b, base_workspace=ws_root)
    opt_desk.execute_action("tool:rfbox")
    sx, sy, sw, sh = opt_desk._stage_rect
    opt_desk.on_mouse_press(sx + 30, sy + 30)
    opt_desk.on_mouse_move(sx + 160, sy + 120)
    opt_desk.on_mouse_release(sx + 160, sy + 120)
    opt_desk.execute_action("slide:add")
    opt_desk.execute_action("vdi:theme")
    saved = opt_desk.save_app_state()
    assert saved["ok"] is True and len(saved["state_sha384"]) == 96

    # Reopen Optics -> restores exact annotations, custom slide, theme & active slide
    opt_reopened = GemAesVdiDesktop(
        width=1024, height=640, app_id="optics", bundle=opt_b, base_workspace=ws_root, restore_state=True
    )
    assert opt_reopened.theme == "classic"
    assert len(opt_reopened.slides[0].annotations) == 1
    assert any(s.is_custom for s in opt_reopened.slides)

    # Sibling app (CERN HCI) has ZERO bleed from Optics
    cern_b = extract_panel_pt_bundle("cern_hci", events=sample_events, session_id="iso_test", probe_network=False)
    cern_desk = GemAesVdiDesktop(
        width=1024, height=640, app_id="cern_hci", bundle=cern_b, base_workspace=ws_root, restore_state=True
    )
    assert cern_desk.theme == "obsidian"
    assert len(cern_desk.slides[0].annotations) == 0
    assert not any(s.is_custom for s in cern_desk.slides)

    # Per-app .PTP + .GEM export stay isolated
    ptp_out = opt_reopened.export_app_pt2(pt2_root=tmp_path / "PT")
    assert ptp_out["ok"] is True and ptp_out["dos_name"] == "OPTICSPT"
    gem_out = opt_reopened.export_active_slide("gem")
    assert "panels/optics/exports" in gem_out["path"]

    # Tampered state JSON is cleanly rejected by SHA-384 verifier
    st_file = Path(saved["path"])
    bad = json.loads(st_file.read_text(encoding="utf-8"))
    bad["theme"] = "obsidian"
    st_file.write_text(json.dumps(bad), encoding="utf-8")
    reject = opt_reopened.load_app_state()
    assert reject["ok"] is False and reject["reason"] == "sha384_mismatch"


def test_gtk_multi_app_aes_vdi_window_manager_and_shell_wiring(tmp_path: Path) -> None:
    import os

    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return

    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    if not Gtk.init_check()[0]:
        return

    os.environ["CAUSTIC_DISABLE_AGY_TAP"] = "1"
    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir()
    old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
    os.environ["CAUSTIC_CONFIG_DIR"] = str(cfg_dir)

    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    sess = CausticSession(session_dir=tmp_path / "sessions" / "aes-multi-app")
    win = CausticWindow(sess, embed_terminal=False)
    try:
        win.show_all()
        pump(until=lambda: win.bp_panel.get_allocated_width() > 20, timeout=2.0)

        # Open Optics, verify contextual VDI+AES Window button, launch Optics's own VDI+AES window
        win.activate_shell_app("optics")
        assert win.bp_stack.get_visible_child_name() == "optics"
        assert hasattr(win, "bp_page_aes_vdi_btn")
        assert "Optics" in (win.bp_page_aes_vdi_btn.get_tooltip_text() or "")
        win.bp_page_aes_vdi_btn.clicked()

        # Open 2 more apps' own VDI+AES windows simultaneously (CERN HCI & Browser & GEM VDI)
        w_opt = win._aes_vdi_wm.get_window("optics")
        assert w_opt is not None and "Optics" in w_opt.get_title()
        w_cern = win.open_app_aes_vdi_window("cern_hci")
        w_brw = win.open_app_aes_vdi_window("browser")
        win.activate_shell_app("vdi")
        assert win.bp_stack.get_visible_child_name() == "vdi"
        w_vdi = win.open_app_aes_vdi_window("vdi")
        assert w_cern is not w_opt and w_brw is not w_opt and w_vdi is not w_opt
        assert win._aes_vdi_wm.open_app_ids() == ["browser", "cern_hci", "optics", "vdi"]

        # Re-opening Optics reuses & focuses its existing window (zero zombie duplicates)
        w_opt_again = win.open_app_aes_vdi_window("optics")
        assert w_opt_again is w_opt
        assert len(win._aes_vdi_wm.open_app_ids()) == 4

        # Open Antigravity's own Presentation Team VDI+AES Window (starts 0o600 AF_UNIX RPC)
        w_agy = win.open_antigravity_aes_vdi_window()
        assert w_agy is not None and "Antigravity" in w_agy.get_title()
        assert "antigravity" in win._aes_vdi_wm.open_app_ids()
    finally:
        win.destroy()
        pump(until=lambda: False, timeout=0.05)
        if old_cfg is None:
            os.environ.pop("CAUSTIC_CONFIG_DIR", None)
        else:
            os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg


def test_antigravity_aes_vdi_window_af_unix_rpc_and_verbs(tmp_path: Path) -> None:
    import stat

    from caustic.gem_aes_vdi_wm import AgyAesVdiRpcServer, send_agy_aes_vdi_rpc
    from caustic.gem_panel_pt import extract_panel_pt_bundle, normalize_panel_id

    assert normalize_panel_id("antigravity") == "antigravity"
    assert normalize_panel_id("agy") == "antigravity"
    assert normalize_panel_id("agent") == "antigravity"

    bundle = extract_panel_pt_bundle(
        "antigravity",
        events=[{"seq": 1, "phase": "AGY_THINKING_TURN", "model": "agy/gemini-4-neon-xhigh", "item_id": "AGY-1"}],
        session_id="agy_rpc_test",
        probe_network=False,
    )
    assert bundle["panel_id"] == "antigravity"
    assert bundle["dos_name"] == "AGYPT"
    desk = GemAesVdiDesktop(width=1200, height=740, app_id="antigravity", bundle=bundle, base_workspace=tmp_path / "ws")

    sock_path = tmp_path / "agy_aes_vdi.sock"
    srv = AgyAesVdiRpcServer(desk.execute_agent_verb, socket_path=sock_path)
    srv.start()
    try:
        # Owner-only 0o600 permissions on AF_UNIX socket
        assert stat.S_IMODE(sock_path.stat().st_mode) == 0o600

        r_ping = send_agy_aes_vdi_rpc("ping", {}, socket_path=sock_path)
        assert r_ping["ok"] is True and r_ping["app_id"] == "antigravity" and r_ping["dos_name"] == "AGYPT"

        r_note = send_agy_aes_vdi_rpc("note", {"text": "Antigravity driving C99 AES+VDI live"}, socket_path=sock_path)
        assert r_note["ok"] is True and "Antigravity" in r_note["agent_note"]

        r_add = send_agy_aes_vdi_rpc(
            "slide_add",
            {
                "layout": "compare",
                "title": "ANTIGRAVITY LIVE COMPARISON",
                "left_title": "C99 AES+VDI",
                "left_lines": ["Zero heap", "Exact ORECT clip"],
                "right_title": "Legacy Canvas",
                "right_lines": ["Single pane", "No window manager"],
            },
            socket_path=sock_path,
        )
        assert r_add["ok"] is True and r_add["state"]["slide_count"] == len(desk.slides)

        r_ann = send_agy_aes_vdi_rpc(
            "annotate",
            {"kind": "rfbox", "x": 0.12, "y": 0.22, "w": 0.30, "h": 0.18, "color": "pink", "label": "AGY CALLOUT"},
            socket_path=sock_path,
        )
        assert r_ann["ok"] is True and r_ann["annotation_count"] >= 1

        r_win = send_agy_aes_vdi_rpc("window", {"op": "cascade"}, socket_path=sock_path)
        assert r_win["ok"] is True
        r_vdi = send_agy_aes_vdi_rpc("vdi", {"driver": "mono"}, socket_path=sock_path)
        assert r_vdi["ok"] is True and r_vdi["state"]["desktop"]["driver"] == "mono"
        send_agy_aes_vdi_rpc("vdi", {"driver": "screen"}, socket_path=sock_path)

        r_exp = send_agy_aes_vdi_rpc("export", {"format": "gem", "out_path": str(tmp_path / "agy.gem")}, socket_path=sock_path)
        assert r_exp["ok"] is True and Path(tmp_path / "agy.gem").read_bytes()[:2] == b"\xff\xff"

        r_save = send_agy_aes_vdi_rpc("save", {}, socket_path=sock_path)
        assert r_save["ok"] is True and len(r_save["state_sha384"]) == 96

        # Unknown verbs rejected cleanly
        r_bad = send_agy_aes_vdi_rpc("shell_exec", {}, socket_path=sock_path)
        assert r_bad["ok"] is False

        # Antigravity can gather all ecosystem formulas directly into its VDI+AES window
        r_form = send_agy_aes_vdi_rpc(
            "gather_formulas",
            {"export": True, "out_path": str(tmp_path / "agy_formulas")},
            socket_path=sock_path,
        )
        assert r_form["ok"] is True
        assert r_form["summary"]["canonical_formula_count"] >= 35
        assert r_form["state"]["slide_count"] == 11
        assert Path(r_form["export"]["files"]["json"]["path"]).is_file()
        assert Path(r_form["export"]["files"]["markdown"]["path"]).is_file()
        assert Path(r_form["export"]["files"]["latex"]["path"]).is_file()
    finally:
        srv.stop()
        assert not sock_path.exists()


def test_formula_gatherer_compendium_presentation_team_deck_and_hygiene(tmp_path: Path) -> None:
    from caustic import gem_formula_gatherer as gfg
    from caustic.gem_panel_pt import PANEL_PT_SPECS, normalize_panel_id

    # 1. Source hygiene: zero U+2014 em dashes, zero hardcoded user paths
    src = Path(gfg.__file__).read_text(encoding="utf-8")
    assert "\u2014" not in src
    assert "/home/cowboy" not in src

    # 2. 41st canonical Presentation Team space & aliases
    assert len(PANEL_PT_SPECS) >= 41
    for alias in ("formulas", "equations", "formula", "math", "theorems", "compendium"):
        assert normalize_panel_id(alias) == "formulas"

    # 3. Compile full Presentation Team VDI+AES Formula Compendium deck
    res = gfg.compile_formulas_presentation_deck(
        out_dir=tmp_path / "formulas_out",
        export_ptp=True,
        pt2_root=tmp_path / "PT",
    )
    assert res["ok"] is True
    assert res["constitutional"] == CONSTITUTIONAL_FLAGS
    assert len(res["ledger_sha384"]) == 96
    assert res["slide_count"] == 11

    # All 11 slides produce distinct SHA-384 framebuffers, valid 0xFFFF .GEM & SVG plates
    seen_fb = {s["framebuffer_sha384"] for s in res["slides"]}
    assert len(seen_fb) == 11
    for s in res["slides"]:
        gem_bytes = Path(s["gem"]["path"]).read_bytes()
        svg_bytes = Path(s["svg"]["path"]).read_bytes()
        assert gem_bytes[:2] == b"\xff\xff"
        assert b"<svg" in svg_bytes
        if s["png"] is not None:
            assert Path(s["png"]["path"]).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"

    # Markdown & LaTeX compendiums exist with zero U+2014 em dashes
    md_text = Path(res["ledger_files"]["markdown"]["path"]).read_text(encoding="utf-8")
    tex_text = Path(res["ledger_files"]["latex"]["path"]).read_text(encoding="utf-8")
    assert "\u2014" not in md_text and "\u2014" not in tex_text
    assert "A_tau(p)" in md_text and r"\begin{document}" in tex_text

    # Authentic 1990 Presentation Team .PTP deck created
    assert res["ptp_export"]["ok"] is True and res["ptp_export"]["dos_name"] == "FORMULAS"

