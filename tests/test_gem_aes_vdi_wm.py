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
