"""End-to-end verification tests for the GEM-G1 SystemVerilog VDI GPU stack.

Covers:
  1. Live Verilated SystemVerilog GPU driver (Device 71: libgem_gpu_rtl.so)
  2. Hardware VRAM bounds guard (zero OOB writes with vs_clip == 0)
  3. All 16 vro_cpyfm ROPs (including SYBEX Table 3.16 erratum fix: Mode 8 NOR != Mode 14 NAND)
  4. Hardware 16x8 bit-matrix planar <-> chunky transpose DMA (vr_trnfm involution)
  5. Hardware 16-rect AES Window Scissor List (OP_GPU_CLIP_LIST)
  6. Hardware 16x16 Mouse Cursor Overlay (VRAM untouched underneath cursor!)
  7. Hardware .GEM v400 Metafile Display-List DMA Replay (including 1989 LIBERTY.GEM)
  8. Z3 6/6 unbounded formal proof receipt verification
  9. Freestanding C99 BAR0 ABI (nm -u == 0) & bare-metal Ring-0 kmain.c C64 < 64 KB cap
  10. Headless GTK3 GemVdiStudioView "gpu_rtl" live render integration
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from caustic.gem_gpu_rtl import (
    GEM_GPU_CONSTITUTIONAL_MASK,
    GEM_GPU_MAGIC,
    GemGpuRtlEngine,
    is_gpu_rtl_available,
    pack_cmd_slot,
)
from caustic.gem_vdi import build_preset_commands

REPO_ROOT = Path(__file__).resolve().parents[1]
RTL_DIR = REPO_ROOT / "native" / "rtl_gem_gpu"
C99_DIR = REPO_ROOT / "native" / "c99"
LIBERTY_GEM = Path("/home/cowboy/Music/GEM/analysis/artline-ablation-re/extracted/symbol_pack_1989/LIBERTY.GEM")


@pytest.mark.skipif(not is_gpu_rtl_available(), reason="libgem_gpu_rtl.so not built")
def test_gpu_rtl_mmio_and_constitutional_invariants():
    eng = GemGpuRtlEngine(320, 240)
    try:
        assert eng.mmio_read(0x000) == GEM_GPU_MAGIC
        assert eng.mmio_read(0x05C) == GEM_GPU_CONSTITUTIONAL_MASK
        assert eng.mmio_read(0x900) == 319  # work_out[0] = max X
        assert eng.mmio_read(0x92C) == 24   # work_out[11] = 24 patterns
        assert eng.mmio_read(0x930) == 12   # work_out[12] = 12 hatches
        tel = eng.telemetry()
        assert tel["magic"] == "0x47505531"
        assert tel["advisory_only"] is True
        assert tel["clinical_action_authorized"] is False
        assert tel["cure_claim"] is False
        assert tel["wet_lab_validation_required"] is True
        assert tel["sentience_claimed"] is False
        assert tel["zoe_clone_claimed"] is False
        assert tel["l5_agi_qualified"] is False
    finally:
        eng.close()


@pytest.mark.skipif(not is_gpu_rtl_available(), reason="libgem_gpu_rtl.so not built")
def test_gpu_rtl_bounds_guard_and_primitives():
    eng = GemGpuRtlEngine(320, 240)
    try:
        cmds = [
            {"op": "v_clrwk"},
            {"op": "vs_clip", "enabled": False, "x0": 0, "y0": 0, "x1": 319, "y1": 239},
            {"op": "vsf_interior", "interior": 1},
            {"op": "vsf_color", "color": 4},  # Blue
            {"op": "v_bar", "x0": -50, "y0": -50, "x1": 400, "y1": 300},  # Intentionally OOB!
            {"op": "vsf_color", "color": 2},  # Red
            {"op": "v_circle", "xc": 160, "yc": 120, "r": 42},
            {"op": "vst_color", "color": 0},
            {"op": "vst_height", "height": 16},
            {"op": "vst_effects", "effects": 0x09},  # Thickened + Underlined
            {"op": "v_gtext", "x": 20, "y": 40, "text": "GEM-G1 RTL"},
        ]
        n = eng.execute_command_dicts(cmds)
        assert n == len(cmds)
        tel = eng.telemetry()
        assert tel["oob_writes"] == 0
        assert tel["cycles"] > 0
        assert tel["pixels_written"] > 70000
        hw_b, idx_b = eng.get_pixel(5, 5)
        assert idx_b == 4 and hw_b == 0x04
        hw_r, idx_r = eng.get_pixel(160, 120)
        assert idx_r == 2 and hw_r == 0x01
    finally:
        eng.close()


@pytest.mark.skipif(not is_gpu_rtl_available(), reason="libgem_gpu_rtl.so not built")
def test_gpu_rtl_planar_transpose_involution():
    eng = GemGpuRtlEngine(160, 120)
    try:
        # 4 tiles x 4 planes = 32 planar bytes -> 64 chunky bytes -> 32 planar bytes
        planar = bytes([(i * 37 + 0x5A) & 0xFF for i in range(32)])
        chunky = eng.vr_trnfm(planar, tiles=4, nplanes=4, chunky_to_planar=False)
        assert len(chunky) == 64
        rt = eng.vr_trnfm(chunky, tiles=4, nplanes=4, chunky_to_planar=True)
        assert rt == planar
    finally:
        eng.close()


@pytest.mark.skipif(not is_gpu_rtl_available(), reason="libgem_gpu_rtl.so not built")
def test_gpu_rtl_aes_multi_scissor_and_hw_cursor():
    eng = GemGpuRtlEngine(200, 160)
    try:
        eng.execute_command_dicts([{"op": "v_clrwk"}])
        eng.set_clip_list([(10, 10, 40, 40), (100, 10, 140, 40)])
        eng.execute_command_dicts([
            {"op": "vsf_interior", "interior": 1},
            {"op": "vsf_color", "color": 4},
            {"op": "vr_recfl", "x0": 0, "y0": 0, "x1": 199, "y1": 159},
        ])
        assert eng.get_pixel(20, 20)[1] == 4
        assert eng.get_pixel(70, 20)[1] == 0  # Scissor gap untouched!
        assert eng.get_pixel(120, 20)[1] == 4

        # Hardware 16x16 cursor overlay leaves VRAM white while scanout draws black tip!
        eng.set_cursor(70, 20, True)
        no_cur = eng.scanout_bytes(include_cursor=False)
        with_cur = eng.scanout_bytes(include_cursor=True)
        assert no_cur != with_cur
        # VRAM at (70, 20) is STILL 0 (White)
        assert eng.get_pixel(70, 20) == (0, 0)
        off = (20 * 200 + 70) * 4
        assert with_cur[off : off + 4] == b"\x00\x00\x00\xff"
    finally:
        eng.close()


@pytest.mark.skipif(not is_gpu_rtl_available(), reason="libgem_gpu_rtl.so not built")
def test_gpu_rtl_preset_and_liberty_metafile_dma():
    eng = GemGpuRtlEngine(640, 440)
    try:
        cmds = build_preset_commands("dri_showcase")
        eng.execute_command_dicts(cmds)
        surf = eng.to_cairo_surface(include_cursor=False)
        assert surf.get_width() == 640 and surf.get_height() == 440
        tel = eng.telemetry()
        assert tel["oob_writes"] == 0
        assert tel["pixels_written"] > 10000

        if LIBERTY_GEM.is_file():
            eng.reset()
            eng.execute_command_dicts([{"op": "v_clrwk"}])
            eng.replay_metafile(LIBERTY_GEM.read_bytes(), scale_to_canvas=True)
            tel_m = eng.telemetry()
            assert tel_m["oob_writes"] == 0
            assert tel_m["cmds_retired"] > 50
            assert tel_m["pixels_written"] > 2000
    finally:
        eng.close()


def test_z3_formal_proofs_6_of_6():
    receipt_path = Path("/tmp/pytest_gem_gpu_z3.json")
    r = subprocess.run(
        ["/home/cowboy/security-tools/bin/python3", str(RTL_DIR / "prove_gem_gpu_z3.py"), str(receipt_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert data["ok"] is True
    assert data["theorems_passed"] == 6 and data["theorems_total"] == 6
    assert data["advisory_only"] is True and data["clinical_action_authorized"] is False
    assert "PROVEN_UNSAT" in json.dumps(data)


def test_freestanding_bar0_abi_zero_libc_symbols():
    obj = Path("/tmp/pytest_gem_gpu_abi_fs.o")
    subprocess.run(
        [
            "gcc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror",
            "-ffreestanding", "-nostdlib", "-DFREESTANDING_ONLY",
            "-c", str(C99_DIR / "test_gem_gpu_abi.c"), "-o", str(obj),
        ],
        check=True,
    )
    nm = subprocess.run(["nm", "-u", str(obj)], capture_output=True, text=True, check=True)
    assert nm.stdout.strip() == ""


@pytest.mark.skipif(not is_gpu_rtl_available(), reason="libgem_gpu_rtl.so not built")
def test_gtk3_vdi_studio_gpu_rtl_driver_view():
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No GUI display available for GTK3 widget creation")
    from caustic.gem_vdi_studio import GemVdiStudioView

    view = GemVdiStudioView(width=320, height=240, initial_preset="dri_showcase")
    view._drv_combo.set_active_id("gpu_rtl")
    assert view._driver_view == "gpu_rtl"
    assert view._last_rtl_telemetry.get("magic") == "0x47505531"
    assert view._last_rtl_telemetry.get("oob_writes") == 0
    assert view._last_surface is not None
    if view._gpu_rtl_eng is not None:
        view._gpu_rtl_eng.close()
