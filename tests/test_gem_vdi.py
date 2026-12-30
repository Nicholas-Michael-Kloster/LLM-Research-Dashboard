"""Comprehensive verification suite for the freestanding C99 Digital Research GEM VDI engine,
Python ctypes bridge, GDOS font loader, 4-backend bit-exact parity, CLI, and GTK3 VDI Studio.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import struct
import subprocess
import sys

import pytest

from caustic.gem_vdi import (
    GEM_VDI_CONSTITUTIONAL,
    GEM_VDI_CONTRACT,
    GemVdiEngine,
    VDI_COORD_NDC,
    VDI_COORD_RC,
    VDI_DEV_METAFILE_GEM,
    VDI_DEV_PRINTER_MONO1,
    VDI_DEV_SCREEN_ARGB32,
    VDI_DEV_SVG_VECTOR,
    VDI_FIS_HATCH,
    VDI_FIS_SOLID,
    VDI_MD_REPLACE,
    VDI_MD_XOR,
    VDI_STUDIO_PRESETS,
    VDI_TF_OUTLINED,
    VDI_TF_THICKENED,
    VdiCommandList,
    build_preset_commands,
    discover_uncompressed_gdos_fonts,
)
from caustic.gem_vdi_metafile import parse_gem_metafile_bytes

REPO_ROOT = Path(__file__).resolve().parents[1]
C99_DIR = REPO_ROOT / "native" / "c99"


def _make_synthetic_gdos_font(big_endian: bool = False) -> bytes:
    buf = bytearray(128)
    e = ">" if big_endian else "<"
    struct.pack_into(f"{e}HH", buf, 0, 19 if big_endian else 18, 10)
    buf[4:13] = b"AtariTest" if big_endian else b"SwissTest"
    struct.pack_into(
        f"{e}16H",
        buf,
        36,
        65, 67,  # 'A'..'C'
        6, 5, 4, 1, 1,  # top, asc, half, desc, bot
        8, 8, 0, 0, 1, 1, 0x5555, 0x5555,
        0x0C if big_endian else 0x08,
    )
    struct.pack_into(f"{e}3I", buf, 68, 0, 88, 96)
    struct.pack_into(f"{e}HH", buf, 80, 4, 8)
    struct.pack_into(f"{e}4H", buf, 88, 0, 8, 16, 24)
    for row in range(1, 7):
        buf[96 + row * 4 + 0] = 0x7E if row in (1, 4) else 0x42
        buf[96 + row * 4 + 1] = 0x7C
        buf[96 + row * 4 + 2] = 0x7E if row in (1, 6) else 0x40
    return bytes(buf)


def test_c99_freestanding_zero_libc_and_asan_ubsan_gate() -> None:
    """Verify native/c99/gem_vdi.c builds freestanding (nm -u == 0) and passes ASan+UBSan."""
    proc = subprocess.run(
        ["make", "-C", str(C99_DIR), "verify-vdi"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "undef=0" in proc.stdout
    assert "PASS: libgem_vdi freestanding C99 suite" in proc.stdout


def test_workstation_isolation_vdipb_dispatch_clip_xor_and_ndc() -> None:
    eng = GemVdiEngine()
    assert eng.constitutional_mask == 0x09
    assert GEM_VDI_CONSTITUTIONAL["advisory_only"] is True
    assert GEM_VDI_CONSTITUTIONAL["clinical_action_authorized"] is False

    wk1 = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, 200, 160, coord_mode=VDI_COORD_RC)
    eng.v_clrwk(wk1.handle)

    # Virtual workstation attribute isolation
    vwk = eng.open_virtual_workstation(wk1.handle, coord_mode=VDI_COORD_NDC)
    eng.vsl_color(wk1.handle, 2)
    eng.vsl_color(vwk.handle, 4)
    pb_q1 = eng.dispatch_pb(35, wk1.handle)  # vql_attributes
    pb_q2 = eng.dispatch_pb(35, vwk.handle)
    assert pb_q1["status"] == 0 and pb_q1["intout"][1] == 2
    assert pb_q2["status"] == 0 and pb_q2["intout"][1] == 4

    # vs_clip firewall + XOR involution
    eng.vs_clip(wk1.handle, True, 20, 20, 90, 90)
    eng.vsf_interior(wk1.handle, VDI_FIS_SOLID)
    eng.vsf_color(wk1.handle, 4)
    eng.v_bar(wk1.handle, 0, 0, 140, 140)
    assert eng.v_get_pixel(wk1.handle, 50, 50)[1] == 4
    assert eng.v_get_pixel(wk1.handle, 10, 10)[1] == 0
    assert eng.v_get_pixel(wk1.handle, 110, 110)[1] == 0

    before_xor = eng.framebuffer_sha384(wk1.handle)
    eng.vswr_mode(wk1.handle, VDI_MD_XOR)
    eng.vsf_perimeter(wk1.handle, 0)
    eng.v_ellipse(wk1.handle, 55, 55, 24, 16)
    mid_xor = eng.framebuffer_sha384(wk1.handle)
    assert mid_xor != before_xor
    eng.v_ellipse(wk1.handle, 55, 55, 24, 16)
    assert eng.framebuffer_sha384(wk1.handle) == before_xor

    # NDC virtual workstation writes top-right quadrant cleanly
    eng.vswr_mode(wk1.handle, VDI_MD_REPLACE)
    eng.vs_clip(wk1.handle, False)
    eng.vsf_color(vwk.handle, 2)
    eng.v_bar(vwk.handle, 16384, 16384, 32767, 32767)
    assert eng.v_get_pixel(wk1.handle, 160, 20)[1] == 2

    # Palette 0..1000 RGB round-trip
    eng.vs_color(wk1.handle, 7, 925, 240, 605)
    assert eng.vq_color(wk1.handle, 7) == (925, 240, 605)

    eng.close_virtual_workstation(vwk.handle)
    eng.close_workstation(wk1.handle)


def test_gdos_le_be_font_loading_and_metrics() -> None:
    eng = GemVdiEngine()
    wk = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, 240, 120)
    eng.v_clrwk(wk.handle)

    fid_le = eng.load_gdos_font(_make_synthetic_gdos_font(big_endian=False))
    fid_be = eng.load_gdos_font(_make_synthetic_gdos_font(big_endian=True))
    assert fid_le == 18 and fid_be == 19

    eng.vst_font(wk.handle, fid_le)
    info = eng.vqt_fontinfo(wk.handle)
    assert info["ok"] is True and info["min_ade"] == 65 and info["max_ade"] == 67
    eng.vst_effects(wk.handle, VDI_TF_THICKENED | VDI_TF_OUTLINED)
    ext = eng.vqt_extent(wk.handle, "ABC")
    assert ext[2] >= 24 and ext[5] >= 8
    eng.v_gtext(wk.handle, 12, 40, "ABC")

    # Also test real uncompressed .VGA GDOS font if mounted on disk
    for fp in discover_uncompressed_gdos_fonts()[:1]:
        real_fid = eng.load_gdos_font(fp)
        eng.vst_font(wk.handle, real_fid)
        eng.v_gtext(wk.handle, 12, 80, "SWISS GDOS")

    fonts = eng.list_fonts(wk.handle)
    assert len(fonts) >= 5
    eng.close_workstation(wk.handle)


@pytest.mark.parametrize("preset_name", list(VDI_STUDIO_PRESETS.keys()))
def test_all_presets_four_backend_bit_exact_parity_and_metafile_parser(preset_name: str) -> None:
    cl = VdiCommandList(build_preset_commands(preset_name))
    bundle = cl.render_all_backends(640, 440)
    assert bundle["contract"] == GEM_VDI_CONTRACT
    assert bundle["meta_replay_bit_exact"] is True
    assert bundle["fb_sha384"] == bundle["meta_replay_sha384"]
    assert bundle["meta_bytes"][:2] == b"\xff\xff"
    assert bundle["meta_replayed_records"] >= 20
    assert bundle["svg_text"].startswith("<svg xmlns=")
    assert bundle["svg_text"].strip().endswith("</svg>")
    assert "<ellipse" not in bundle["svg_text"]
    assert len(bundle["prn_sha384"]) == 96

    # Verify our C99 .GEM binary stream parses cleanly through caustic.gem_vdi_metafile too!
    doc = parse_gem_metafile_bytes(bundle["meta_bytes"], source_name=f"{preset_name}.gem")
    assert len(doc.records) >= 20


def test_command_list_undo_redo_json_and_opcode_stepper() -> None:
    cl = VdiCommandList(build_preset_commands("halbwachs_schematic"))
    n0 = len(cl)
    cl.append({"op": "v_circle", "xc": 320, "yc": 220, "r": 25})
    assert len(cl) == n0 + 1
    assert cl.can_undo()
    assert cl.undo() is True
    assert len(cl) == n0
    assert cl.can_redo()
    assert cl.redo() is True
    assert len(cl) == n0 + 1

    # JSON round-trip
    rt = VdiCommandList.from_json(cl.to_json())
    assert len(rt) == len(cl)

    # Stepper partial execution vs full execution must differ deterministically
    b_half = cl.render_all_backends(320, 220, max_step=5)
    b_full = cl.render_all_backends(320, 220)
    assert b_half["commands_executed"] == 5
    assert b_half["fb_sha384"] != b_full["fb_sha384"]
    assert b_half["meta_replay_bit_exact"] is True


def test_cli_vdi_commands_and_launcher(tmp_path: Path) -> None:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT / "src")

    p_status = subprocess.run(
        [sys.executable, "-m", "caustic.cli", "vdi", "status", "--json"],
        capture_output=True, text=True, check=True, env=env,
    )
    st = json.loads(p_status.stdout)
    assert st["contract"] == GEM_VDI_CONTRACT and st["gdps"] == 10 and st["bezier_supported"] is True

    p_ver = subprocess.run(
        [sys.executable, "-m", "caustic.cli", "vdi", "verify", "--preset", "all", "--json"],
        capture_output=True, text=True, check=True, env=env,
    )
    ver = json.loads(p_ver.stdout)
    assert ver["ok"] is True and len(ver["results"]) == 4
    assert all(r["meta_replay_bit_exact"] for r in ver["results"])

    p_exp = subprocess.run(
        [sys.executable, "-m", "caustic.cli", "vdi", "export", "--preset", "dri_showcase", "--out", str(tmp_path), "--json"],
        capture_output=True, text=True, check=True, env=env,
    )
    exp = json.loads(p_exp.stdout)
    gem_file = Path(exp["results"][0]["files"]["gem"])
    assert gem_file.is_file() and gem_file.stat().st_size > 500

    p_rep = subprocess.run(
        [sys.executable, "-m", "caustic.cli", "vdi", "replay", "--input", str(gem_file), "--out", str(tmp_path), "--json"],
        capture_output=True, text=True, check=True, env=env,
    )
    rep = json.loads(p_rep.stdout)
    assert rep["ok"] is True and rep["fb_sha384"] == exp["results"][0]["fb_sha384"]
    assert Path(rep["png"]).is_file()


def test_gtk3_vdi_studio_smoke(tmp_path: Path) -> None:
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        pytest.skip("No live GUI display in headless environment")
    from caustic.gem_vdi_studio import VDI_STUDIO_CSS, GemVdiStudioView

    assert "background-color" not in VDI_STUDIO_CSS.lower()
    assert "\u2014" not in VDI_STUDIO_CSS

    view = GemVdiStudioView(initial_preset="dri_showcase")
    b = view.verify_and_report_parity()
    assert b["meta_replay_bit_exact"] is True
    p_gem = view.export_artifact("gem", out_dir=tmp_path)
    p_svg = view.export_artifact("svg", out_dir=tmp_path)
    p_png = view.export_artifact("png", out_dir=tmp_path)
    assert p_gem.is_file() and p_svg.is_file() and p_png.is_file()
    recs = view.replay_metafile_path(p_gem)
    assert recs >= 20
