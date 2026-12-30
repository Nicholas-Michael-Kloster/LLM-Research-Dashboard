"""End-to-End Verification for All 4 Balma & Fitler (1986) GEM Architecture Tracks.

Covers:
  - Track 1: Unified 40-function Appendix F .GEM Metafile stack, OUTPUT.APP scaling rule,
             native GDPs, procedural patterns/hatches/markers/clip/XOR PyCairo renderer,
             DrawDocument .GEM export/import, and Spatial Scene Graph -> .GEM walker.
  - Track 2: Zero-heap freestanding C99 dri_gem_vdi + dri_gem_aes (ASan+UBSan -Werror),
             Zoe/edge_core/c/ byte-identical mirror, and live QEMU/KVM Ring-0 GEMUI + META proof.
  - Track 3: Twin-MFDB backing store + 1-blit Undo/Redo + rc_intersect in gem_draw_studio,
             persistent GTK3 canvas tile reuse (zero widget churn) + bounded form_alert grammar.
  - Track 4: Bidirectional .RSC/.RSH/.H compiler round-trip, Word-2 overflow IPC, appl_find,
             G_USERDEF non-reentrancy firewall, BEG_MCTRL + abort_app lock recovery, 6-flag
             dual-rect evnt_multi, 6-byte appl_trecord/appl_tplay tape, SCRAP.*, and shel_*.
"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile

import cairo
import pytest

from caustic.ccpm_kernel import GemAesVdiBridge, GemObjectNode
from caustic.gem_baremetal_os import build_gem_baremetal_images, run_baremetal_kvm_proof
from caustic.gem_draw_studio import (
    DrawDocument,
    DrawShape,
    GemDrawBackingStore,
    export_gem,
    import_gem_document,
    rc_intersect,
)
from caustic.gem_formats.metafile import (
    APPENDIX_F_METAFILE_FUNCTIONS,
    VDI_META_OPCODES,
    decode_gem_metafile,
    meta_record,
    read_gem,
    read_gem_document,
    spatial_scene_to_gem_metafile,
    write_gem,
)
from caustic.gem_formats.rasters_and_fonts import compile_gem_rsc, decode_gem_rsc
from caustic.gem_os_shell import GEM_APP_BY_ID, parse_gem_form_alert
from caustic.gem_vdi_metafile import parse_gem_metafile_bytes, render_gem_metafile_to_context
from caustic.spatial_layout import build_spatial_scene_graph

REPO_ROOT = Path(__file__).resolve().parents[1]
C99_DIR = REPO_ROOT / "native" / "c99"
ZOE_C_DIR = Path("/home/cowboy/research/Zoe/edge_core/c")


def test_track1_appendix_f_metafile_scaling_gdps_renderer_and_draw_roundtrip(tmp_path: Path) -> None:
    assert 119 in VDI_META_OPCODES and 120 in VDI_META_OPCODES
    assert len(APPENDIX_F_METAFILE_FUNCTIONS) >= 40

    doc = {
        "title": "Balma & Fitler Appendix F Proof",
        "canvas": {"width": 960, "height": 640},
        "layers": {"1": True},
        "clipRect": [0, 0, 960, 640],
        "objects": [
            {"id": "B1", "layer": 1, "kind": "rectangle", "x": 40, "y": 40, "w": 180, "h": 100,
             "stroke": "#0000ff", "fill": "#000000", "hollow": False, "fillInterior": 3, "fillStyle": 3, "width": 2},
            {"id": "RB1", "layer": 1, "kind": "rectangle", "x": 260, "y": 40, "w": 160, "h": 100,
             "cornerRadius": 12, "stroke": "#ff00ff", "fill": "#c0c0c0", "hollow": False, "fillInterior": 2, "fillStyle": 6},
            {"id": "C1", "layer": 1, "kind": "ellipse", "x": 480, "y": 40, "w": 100, "h": 100,
             "stroke": "#0000ff", "fill": "#ffffff", "hollow": True, "width": 2},
            {"id": "E1", "layer": 1, "kind": "ellipse", "x": 620, "y": 40, "w": 160, "h": 90,
             "stroke": "#ff00ff", "fill": "#0000ff", "hollow": False},
            {"id": "A1", "layer": 1, "kind": "arc", "x": 40, "y": 220, "w": 120, "h": 120,
             "startAngleDeg": 0, "endAngleDeg": 180, "stroke": "#0000ff", "width": 2},
            {"id": "L1", "layer": 1, "kind": "line", "x1": 200, "y1": 260, "x2": 420, "y2": 260,
             "stroke": "#ff00ff", "lineEnds": [0, 1], "writingMode": 2, "width": 2},
            {"id": "M1", "layer": 1, "kind": "marker", "points": [{"x": 500, "y": 260}, {"x": 540, "y": 260}],
             "markerType": 6, "markerHeight": 8, "stroke": "#0000ff"},
            {"id": "T1", "layer": 1, "kind": "text", "x": 40, "y": 420, "text": "NUCLIDE APPENDIX F",
             "stroke": "#ffffff", "fontSize": 18, "textFont": 2, "textEffects": 0x09, "textAlign": [0, 0]},
        ],
    }

    gem_bytes = write_gem(doc)
    parsed = read_gem(gem_bytes)
    # Balma & Fitler Ch 6 p. 371 OUTPUT.APP rule: world extent strictly exceeds page mm*10
    assert parsed["xmaxc"] > parsed["xpage"]
    assert abs(parsed["yminc"] - parsed["ymaxc"]) > parsed["ypage"]

    summary = decode_gem_metafile(gem_bytes)
    assert summary["eof_marker"] is True
    assert summary["truncated"] is False
    assert "v_write_meta" in summary["escapes"]
    assert {"v_bar", "v_rfbox", "v_circle", "v_ellipse", "v_arc"}.issubset(set(summary["gdps"].keys()))
    assert any(r["command"] == 7 for r in parsed["records"])

    # Round-trip import preserves all GDPs + markers + text
    reimp = read_gem_document(gem_bytes)
    kinds = {o["kind"] for o in reimp["objects"]}
    assert {"rectangle", "ellipse", "arc", "line", "marker", "text"}.issubset(kinds)

    # Render full Appendix F opcode stream on PyCairo surface
    vdi_doc = parse_gem_metafile_bytes(gem_bytes, source_name="appendix_f.gem")
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 640, 420)
    ctx = cairo.Context(surf)
    stats = render_gem_metafile_to_context(ctx, vdi_doc, 640, 420)
    assert stats["primitives_drawn"] >= 9
    assert stats["appendix_f_opcodes_supported"] >= 40

    # DrawDocument .GEM export/import round-trip + Spatial Scene -> .GEM walker
    draw_doc = DrawDocument(title="Ring-0 Proof Plate", width=800, height=520)
    draw_doc.insert_symbol("bicameral_chamber", x=48, y=48)
    gem_out = tmp_path / "plate.gem"
    rcpt = export_gem(draw_doc, gem_out)
    assert rcpt["format"] == "gem" and len(rcpt["sha384"]) == 96
    reloaded_draw = import_gem_document(gem_out)
    assert len(reloaded_draw.shapes) >= 3

    sg = build_spatial_scene_graph(
        app_by_id=GEM_APP_BY_ID, open_apps=["live"], active_page="canvas", canvas_icons=["live"], session_id="bf86"
    )
    scene_gem = spatial_scene_to_gem_metafile(sg)
    scene_meta = decode_gem_metafile(scene_gem)
    assert scene_meta["eof_marker"] is True
    assert any("Nuclide Research |||" in s for s in scene_meta["text_samples"])


def test_track2_c99_gem_vdi_aes_asan_mirror_and_ring0_kvm_meta(tmp_path: Path) -> None:
    # 1. Compile and execute standalone C99 ASan+UBSan -Werror suite
    bin_path = tmp_path / "test_dri_gem_aes_vdi"
    subprocess.run(
        [
            "gcc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=address,undefined",
            str(C99_DIR / "dri_gem_vdi.c"),
            str(C99_DIR / "dri_gem_aes.c"),
            str(C99_DIR / "test_dri_gem_aes_vdi.c"),
            "-o", str(bin_path),
        ],
        check=True,
    )
    run = subprocess.run([str(bin_path)], capture_output=True, text=True, check=True)
    assert "PASS: dri_gem_vdi + dri_gem_aes" in run.stdout

    # 2. Byte-identical mirror parity with Zoe/edge_core/c/
    if ZOE_C_DIR.is_dir():
        for fname in ("dri_gem_vdi.h", "dri_gem_vdi.c", "dri_gem_aes.h", "dri_gem_aes.c", "test_dri_gem_aes_vdi.c"):
            assert (C99_DIR / fname).read_bytes() == (ZOE_C_DIR / fname).read_bytes(), f"Mirror drift: {fname}"

    # 3. Live Ring-0 QEMU/KVM boot executing GEMUI + streaming real binary .GEM via META
    with tempfile.TemporaryDirectory(prefix="gem_bf86_ring0_") as td:
        bi = build_gem_baremetal_images(td, build_iso=False)
        assert bi["flat_bytes"] < 131072
        proof = run_baremetal_kvm_proof(bi, mode="bios_img", commands=("GEMUI", "META"))
        assert proof["bist_12_of_12"] is True
        tx = proof["com1_transcript"]
        assert "GEMUI: ok=1 objs=4 orects=4" in tx
        meta_lines = [ln for ln in tx.splitlines() if ln.startswith("META_HEX:")]
        assert len(meta_lines) == 1
        raw_gem = bytes.fromhex(meta_lines[0].split("META_HEX:", 1)[1].strip())
        decoded = decode_gem_metafile(raw_gem)
        assert decoded["eof_marker"] is True
        assert "Nuclide Research ||| Ring-0 GEM" in decoded["text_samples"]
        # Render Ring-0 emitted .GEM directly through host PyCairo VDI engine
        vdi_doc = parse_gem_metafile_bytes(raw_gem, source_name="ring0.gem")
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 320, 240)
        stats = render_gem_metafile_to_context(cairo.Context(surf), vdi_doc, 320, 240)
        assert stats["primitives_drawn"] >= 2


def test_track3_twin_mfdb_undo_form_alert_and_persistent_gtk_tiles(tmp_path: Path) -> None:
    # 1. Twin-MFDB backing store + rc_intersect + 1-blit Undo/Redo
    assert rc_intersect((0, 0, 100, 100), (80, 90, 50, 50)) == (80, 90, 20, 10)
    assert rc_intersect((0, 0, 10, 10), (20, 20, 10, 10)) is None

    doc = DrawDocument(width=320, height=200)
    store = GemDrawBackingStore(doc, show_grid=True)
    dst = cairo.ImageSurface(cairo.FORMAT_ARGB32, 320, 200)
    cr = cairo.Context(dst)
    assert store.blit_to(cr, dirty_rect=(0, 0, 160, 100)) == (0, 0, 160, 100)
    assert store.blit_to(cr, dirty_rect=(160, 0, 160, 100)) == (160, 0, 160, 100)
    assert store.raster_builds == 1  # zero re-rasterization across multiple clipped blits
    assert store.blit_count == 2

    store.snapshot_for_undo()
    doc.add_shape(DrawShape(shape_id="s1", kind="rect", x=16, y=16, w=64, h=48))
    store.invalidate()
    store.blit_to(cr)
    assert store.raster_builds == 2 and len(doc.shapes) == 1

    # 1-blit Undo & Redo perform zero extra scene raster builds
    assert store.undo() is True
    assert len(doc.shapes) == 0
    store.blit_to(cr)
    assert store.raster_builds == 2
    assert store.redo() is True
    assert len(doc.shapes) == 1
    store.blit_to(cr)
    assert store.raster_builds == 2

    # 2. Bounded declarative form_alert grammar
    al = parse_gem_form_alert(1, "[1][Advisory Research Gate|No Clinical Action][OK|Cancel]")
    assert al["icon"] == "NOTE" and al["lines"] == ["Advisory Research Gate", "No Clinical Action"]
    assert al["buttons"] == ["OK", "Cancel"] and al["advisory_only"] is True
    with pytest.raises(ValueError):
        parse_gem_form_alert(1, "[2][Too many buttons][A|B|C|D]")

    # 3. Persistent GTK3 desktop canvas widget reuse on refresh()
    if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
        if Gtk.init_check()[0]:
            os.environ["CAUSTIC_DISABLE_AGY_TAP"] = "1"
            cfg = tmp_path / "cfg"
            cfg.mkdir()
            old = os.environ.get("CAUSTIC_CONFIG_DIR")
            os.environ["CAUSTIC_CONFIG_DIR"] = str(cfg)
            from caustic.events import CausticSession
            from caustic.gtk_app import CausticWindow, pump
            sess = CausticSession(session_dir=tmp_path / "sess")
            win = CausticWindow(sess, embed_terminal=False)
            try:
                win.show_all()
                pump(until=lambda: win.bp_panel.get_allocated_width() > 20, timeout=1.5)
                win.toggle_canvas_shell_app("live", persist=False)
                win.toggle_canvas_shell_app("browser", persist=False)
                first_live_btn = win.gem_canvas_view._tile_widgets["live"]
                rebuilds_before = win.gem_canvas_view._tile_full_rebuilds
                win.gem_canvas_view.refresh()
                win.gem_canvas_view.refresh()
                assert win.gem_canvas_view._tile_widgets["live"] is first_live_btn
                assert win.gem_canvas_view._tile_full_rebuilds == rebuilds_before
                assert win.gem_canvas_view._tile_in_place_updates >= 2
            finally:
                win.destroy()
                if old is None:
                    os.environ.pop("CAUSTIC_CONFIG_DIR", None)
                else:
                    os.environ["CAUSTIC_CONFIG_DIR"] = old


def test_track4_rsc_compiler_ipc_userdef_scrap_shell_and_replay_tape(tmp_path: Path) -> None:
    # 1. Bidirectional .RSC/.H/.RSH compiler round-trip
    compiled = compile_gem_rsc({
        "trees": [{
            "name": "COCKPIT_DIALOG",
            "objects": [
                {"name": "ROOT_BOX", "type": "G_BOX", "x": 0, "y": 0, "w": 40, "h": 12},
                {"name": "OK_BTN", "parent": 0, "type": "G_BUTTON", "ext_type": 3, "text": "VERIFY",
                 "flags": ["SELECTABLE", "DEFAULT", "EXIT"], "x": 2, "y": 8, "w": 12, "h": 2},
                {"name": "TAU_FIELD", "parent": 0, "type": "G_FTEXT",
                 "tedinfo": {"text": "012", "template": "tau=___", "validation": "999"},
                 "flags": ["EDITABLE"], "x": 2, "y": 3, "w": 20, "h": 1},
            ],
        }],
        "free_strings": ["[1][Advisory Only][OK]"],
    })
    assert compiled["nobs"] == 3 and compiled["nted"] == 1 and len(compiled["sha384"]) == 96
    assert "#define OK_BTN 1" in compiled["header_h"]
    assert "static const dri_gem_obj_t k_gem_rsh_objects[3]" in compiled["rsh_c"]

    decoded = decode_gem_rsc(compiled["rsc_bytes"])
    assert decoded["nobs"] == 3 and decoded["nted"] == 1
    objs = decoded["trees"][0]["objects"]
    assert objs[1]["text"] == "VERIFY" and objs[1]["ext_type"] == 3
    assert objs[2]["tedinfo"]["validation"] == "999"

    # 2. Ingest .RSC into GemAesVdiBridge + rsrc_obfix + G_USERDEF non-reentrancy
    aes = GemAesVdiBridge()
    assert aes.load_gem_rsc(compiled["rsc_bytes"]) == 3
    aes.rsrc_obfix(0, char_w=8, char_h=16)
    aes.rsrc_obfix(1, char_w=8, char_h=16)
    assert aes.objc_find(20, 132) == 1

    aes.register_object(GemObjectNode(obj_id=10, parent_id=0, kind="G_USERDEF", x=0, y=0, w=20, h=20, ob_spec=1))
    reentry_result: dict = {}
    aes.register_userdef(1, lambda _node: reentry_result.update(aes.objc_change(1, 1)) or "VDI_OK")
    res_u = aes.invoke_userdef(10)
    assert res_u["ok"] is True and res_u["result"] == "VDI_OK"
    assert reentry_result["error"] == "REENTRANT_AES_FORBIDDEN"

    # 3. appl_find + Word-2 overflow IPC (>16 bytes) + BEG_MCTRL abort recovery
    aes.appl_register("GEM_DESK", 101)
    aes.appl_register("AI_SPINE", 202)
    assert aes.appl_find("AI_SPINE") == 202
    payload = b"FULL_UNTRUNCATED_EXTENDED_PAYLOAD_2026"
    wr = aes.appl_write(202, [20, 101], extra_payload=payload)
    assert wr["extra_bytes"] == len(payload)
    hdr = aes.appl_read(202)
    assert hdr is not None and hdr[2] == len(payload)
    assert aes.appl_read_overflow(202, hdr[2]) == payload

    assert aes.wind_update("BEG_MCTRL", owner_pid=202)["ok"] is True
    assert aes.wind_update("BEG_MCTRL", owner_pid=101)["ok"] is False
    assert aes.abort_app(202)["locks_recovered"] == 1
    assert aes.wind_update("BEG_MCTRL", owner_pid=101)["ok"] is True
    assert aes.wind_update("END_MCTRL", owner_pid=101)["ok"] is True

    # 4. Dual-rect evnt_multi + 6-byte deterministic replay tape
    aes.appl_trecord_start()
    aes.inject_mouse(50, 50, btn=1)
    aes.inject_key(0x1C0D, kstate=0)
    aes.advance_clock(125)
    assert aes.appl_trecord_stop() == 4
    tape_raw = aes.export_tape_bytes()
    assert len(tape_raw) == 24  # 4 events x 6 bytes
    ev = aes.evnt_multi(
        101, flags=0x01 | 0x02 | 0x04 | 0x08,
        m1_rect=(40, 40, 30, 30), m1_exit=False,
        m2_rect=(0, 0, 10, 10), m2_exit=True,
    )
    assert {"MU_KEYBD", "MU_BUTTON", "MU_M1", "MU_M2"}.issubset(set(ev["events"]))

    aes2 = GemAesVdiBridge()
    assert aes2.import_tape_bytes(tape_raw) == 4
    while aes2.appl_tplay_step():
        pass
    assert (aes2.mouse_x, aes2.mouse_y, aes2.mouse_btn, aes2.now_ms) == (50, 50, 1, 125)

    # 5. Typed multi-format SCRAP exchange + shel_* chaining/buffer
    aes.scrp_set_dir(tmp_path / "scrap")
    sc_w = aes.scrp_write("GEM", b"\xff\xff\x18\x00test")
    sc_r = aes.scrp_read("GEM")
    assert sc_r["ok"] is True and sc_r["sha384"] == sc_w["sha384"] and sc_r["data"] == b"\xff\xff\x18\x00test"

    aes.shel_write("gem-dashboard", "--session s1")
    assert aes.shel_read() == ("gem-dashboard", "--session s1")
    assert aes.shel_put("#DESKTOP.INF\nSCALE=1.0\n") > 0
    assert b"DESKTOP.INF" in aes.shel_get()
