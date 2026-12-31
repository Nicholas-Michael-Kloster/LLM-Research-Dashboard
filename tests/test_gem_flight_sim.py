"""Unit & hardware verification tests for GEM GPU Planetary Flight Simulator & Core-3 Silicon."""
from __future__ import annotations

import ctypes
from pathlib import Path
import cairo
import pytest

from caustic.cli import build_parser
from caustic.gem_ai_computer import VALID_SURFACES
from caustic.gem_flight_sim import (
    DriFlightInput,
    DriFlightState,
    FLIGHT_CPM_CARTRIDGE_CONTRACT,
    FLIGHT_SIM_CONTRACT,
    PLANETARY_FRAG_GLSL,
    POST_FRAG_GLSL,
    QUAD_VERT_GLSL,
    QUALITY_PRESETS,
    build_or_load_cpm_flight_cartridge,
    compute_hud_dirty_rects,
    draw_glass_cockpit_hud,
    load_flight_silicon_lib,
    run_core3_silicon_benchmark,
    run_core3_vtx_ring0_coprocessor,
)


def test_core3_c99_silicon_benchmark_live() -> None:
    res = run_core3_silicon_benchmark(iterations=4_000_000, target_cpu=3)
    assert res["ok"] is True
    assert res["contract"] == FLIGHT_SIM_CONTRACT
    assert res["reboot_volatile"] is True
    assert res["bios_uefi_modified"] is False
    assert res["host_linux_alive"] is True
    assert res["ns_per_op"] > 0.0
    assert res["mops_per_sec"] > 50.0
    assert res["c0_count"] + res["c1_count"] + res["c2_count"] == res["iterations"]
    assert len(res["sha384"]) == 96
    # All 7 non-clinical constitutional invariants
    assert res["advisory_only"] is True
    assert res["clinical_action_authorized"] is False
    assert res["cure_claim"] is False
    assert res["wet_lab_validation_required"] is True
    assert res["sentience_claimed"] is False
    assert res["zoe_clone_claimed"] is False
    assert res["l5_agi_qualified"] is False


def test_c99_6dof_physics_and_halbwachs_terrain_floor() -> None:
    lib = load_flight_silicon_lib()
    assert lib is not None

    st = DriFlightState()
    lib.dri_flight_state_init(ctypes.byref(st), 0)
    assert st.pos_y > 1.0
    assert st.gate_state == 0

    # Dive nose-down hard: Halbwachs terrain floor must prevent clipping underground
    inp = DriFlightInput(
        pitch_in=-1.0,
        roll_in=0.2,
        yaw_in=0.0,
        throttle_in=0.5,
        autopilot=0,
        level_wings=0,
        cpu_pct=35.0,
        phi4_live=0.92,
        a_tau_live=1,
    )
    for _ in range(180):
        lib.dri_flight_step_6dof(ctypes.byref(st), ctypes.byref(inp), 0.04)
    surface = max(0.0, st.ground_alt_km)
    assert st.pos_y >= surface + 0.239
    assert st.agl_km >= 0.239
    assert st.tick_count == 180

    # Low Phi_4 triggers C1_ADVISORY when above terrain floor
    lib.dri_flight_state_init(ctypes.byref(st), 0)
    st.pos_y = 4.0
    inp_adv = DriFlightInput(0.0, 0.0, 0.0, 0.0, 1, 0, 20.0, 0.42, 3)
    lib.dri_flight_step_6dof(ctypes.byref(st), ctypes.byref(inp_adv), 0.02)
    assert st.gate_state == 1


def test_glsl_shaders_and_zero_em_dash_hygiene() -> None:
    for src in (QUAD_VERT_GLSL, PLANETARY_FRAG_GLSL, POST_FRAG_GLSL):
        assert "#version 330 core" in src
        assert "\u2014" not in src
    src_file = Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_flight_sim.py"
    assert "\u2014" not in src_file.read_text(encoding="utf-8")
    assert set(QUALITY_PRESETS.keys()) == {"balanced", "high", "ultra", "overdrive"}


def test_cairo_glass_cockpit_hud_both_modes() -> None:
    for cam_mode in (0, 1):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1280, 720)
        cr = cairo.Context(surf)
        draw_glass_cockpit_hud(
            cr,
            1280,
            720,
            state={
                "pitch": 0.05,
                "roll": -0.12,
                "yaw": 0.4,
                "pos_y": 185.0 if cam_mode == 1 else 1.85,
                "agl_km": 1.4,
                "mach": 1.25,
                "speed_km_s": 0.42,
                "g_load": 1.2,
                "vsi_fpm": 420.0,
                "lat_deg": 64.14,
                "lon_deg": -21.94,
                "gate_state": 0,
                "a_tau": 1,
                "phi4": 0.91,
                "sim_time": 4.2,
            },
            gpu_info={"renderer": "Mesa Intel Iris Xe", "fbo_w": 2400, "fbo_h": 1286, "fps": 30.0, "frame_ms": 33.3},
            host_info={"cpu_pct": 28.5, "mem_used_mb": 12000, "mem_total_mb": 31332, "temp_c": 62.0, "core3_mhz": 3400},
            silicon_info={"ok": True, "core3_mhz": 3400, "ns_per_op": 0.31, "mops_per_sec": 3200.0},
            vtx_info={"ok": True, "pinned_cores": "3,7", "bist_passed": 12, "bist_total": 12},
            cam_mode=cam_mode,
            quality_key="overdrive",
            time_key="twilight",
            show_hud=True,
        )
        # Verify non-empty rendered HUD pixels
        raw = bytes(surf.get_data())
        assert any(b != 0 for b in raw)


def test_surfaces_and_cli_parser_wiring() -> None:
    assert "flight_sim" in VALID_SURFACES
    p = build_parser()
    ns = p.parse_args(["flight-sim", "--mode", "orbit", "--quality", "overdrive", "--core3-vtx", "--bench-core3", "--cpm-pack", "--no-drs", "--json"])
    assert ns.cmd == "flight-sim"
    assert ns.mode == "orbit"
    assert ns.quality == "overdrive"
    assert ns.core3_vtx is True
    assert ns.bench_core3 is True
    assert ns.cpm_pack is True
    assert ns.no_drs is True


def test_cpm22_cspc_planetary_cartridge_and_dirty_hud(tmp_path: Path) -> None:
    cart_file = tmp_path / "test_flight.cpm"
    textures, rcpt = build_or_load_cpm_flight_cartridge(cache_path=cart_file, force_rebuild=True, target_cpu=3)
    assert rcpt["ok"] is True, rcpt
    assert rcpt["contract"] == FLIGHT_CPM_CARTRIDGE_CONTRACT
    assert rcpt["sector_size_bytes"] == 128
    assert rcpt["sector_count"] == 4
    assert rcpt["catalog_bytes"] == 512
    assert rcpt["cpu8080_steps"] > 0
    assert rcpt["bdos_xdos_calls"] >= 4
    assert rcpt["crc32c_verified_chunks"] == 12
    assert rcpt["compression_ratio"] > 2.2
    assert rcpt["invariants"]["I1_mx_conservation"] is True
    assert rcpt["invariants"]["I4_ram_and_common"] is True
    assert rcpt["invariants"]["B1_mass_conserved"] is True
    assert len(rcpt["sha384"]) == 96
    assert textures["terrain"].shape == (512, 512, 4)
    assert textures["earth"].shape == (512, 1024, 4)
    assert textures["clouds"].shape == (256, 256, 4)
    for k in ("terrain", "earth", "clouds"):
        assert rcpt["atlases"][k]["psnr_db"] >= 37.0

    # Verify cached fast-path reload validates SHA-384 + 12/12 CRC-32C cleanly
    textures2, rcpt2 = build_or_load_cpm_flight_cartridge(cache_path=cart_file, force_rebuild=False, target_cpu=3)
    assert rcpt2["ok"] is True
    assert rcpt2["cache_hit"] is True
    assert rcpt2["crc32c_verified_chunks"] == 12
    assert int(textures2["terrain"][128, 128, 0]) == int(textures["terrain"][128, 128, 0])

    # Verify compact dirty-rect HUD bounds cover well under 45% of screen area
    rects = compute_hud_dirty_rects(1600, 900, 0)
    assert len(rects) == 6
    covered = sum(rw * rh for _x, _y, rw, rh in rects)
    assert covered < int(1600 * 900 * 0.45)


def test_core3_vtx_ring0_coprocessor_when_qemu_available() -> None:
    res = run_core3_vtx_ring0_coprocessor(timeout=15.0)
    if not res.get("ok") and "unavailable" in str(res.get("error") or ""):
        pytest.skip("QEMU/KVM unavailable on this host")
    assert res["ok"] is True, res
    assert res["bist_passed"] >= 12
    assert res["reboot_volatile"] is True
    assert res["bios_uefi_modified"] is False
    assert res["boot_invariance"]["unchanged"] is True
    assert len(res["sha384"]) == 96
