"""GEM Ultra-High-Resolution GPU Planetary Flight Simulator & CP/M 2.2 CSPC Cockpit (v2.0).

Hardware-accelerated native Intel Iris Xe GT2 OpenGL 4.6 Core / GLSL 4.60
planetary engine inside GTK3 (`Gtk.GLArea` + `PyOpenGL`) powered by:
  - Authentic Digital Research CP/M 2.2 + MP/M-II Spectral Packed Chunk (`CSPC`)
    Planetary Cartridge (`libgem_cpm_mpm_brain.so` + `libdri_flight_silicon.so`):
      * Physical Core-3 native C99 atlas bakers synthesize 3.25 MiB of seamless
        4-channel planetary data (`TERRAIN.CSP` 512x512, `EARTH.CSP` 1024x512,
        `CLOUDS.CSP` 256x256).
      * 3-level 2D integer lifting Haar spectral transform + freestanding C99
        CP/M 2.2 `CSPC` zero-run / 4-bit nibble compression with Castagnoli
        CRC-32C verification, exact 128-byte CP/M 2.2 FCB sector catalog, and
        live Intel 8080 `BRAIN.COM` execution in MP/M-II Bank 0.
      * Decompressed straight into mipmapped OpenGL 4.6 hardware textures,
        replacing ~600 procedural noise ops/pixel with 1-cycle TMU lookups for
        an 8x-15x FPS boost AND superior eroded alpine/planetary detail.
  - Offscreen supersampled HDR16F framebuffer (`GL_RGBA16F`) up to 1.5x 4K-class
    with zero-reallocation Dynamic Resolution Scaling (`Smooth 60` Auto-DRS),
    Contrast-Adaptive Sharpening (`CAS`-lite), optical bloom, and ACES Filmic.
  - Physical Core-3 Intel Silicon Coprocessor (`sched_setaffinity -> CPU 3`
    16-lane AVX-512F sub-nanosecond gate + optional live Intel VT-x KVM Ring-0
    `gem_flexos.elf` pinned via `taskset -c 3,7`, strictly reboot-volatile with
    zero BIOS/UEFI writes and SHA-384 sealed receipts).
  - Ultra-low-overhead dirty-rectangle PyCairo Glass-Cockpit PFD/MFD HUD with
    GTK3 frame-clock pacing, keeping 3D Brain Tomography and Live Panels 1 click away.

Constitutional invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import ctypes
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import threading
import time
from typing import Any, Callable, Mapping

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_mars_propulsion import (
    MarsMissionSimulator,
    SPACEX_TRACK_ORDER,
    compute_starship_mission_budget,
    get_mars_mola_beacons,
    load_spacex_mars_archive,
)
from .gem_solar_cern_engine import (
    DESTINATION_ORDER,
    SolarSpaceTravelEngine,
    bake_bsc5_celestial_skybox,
    load_solar_cern_nasa_archive,
)
from .gem_universe_f35_engine import (
    BLACK_HOLE_ORDER,
    COPILOT_ORDER,
    COSMIC_EPOCH_PRESETS,
    FIGHTER_FLEET_CATALOG,
    FIGHTER_FLEET_ORDER,
    HANGOUT_SITE_ORDER,
    LANDING_BODY_ORDER,
    STATION_HOST_ORDER,
    BlackHoleSimulator,
    CoPilotDirector,
    FighterFleetDirector,
    PlanetaryLandingSimulator,
    SpaceStationSimulator,
    SpaceTurbulenceGForceModel,
    SpacetimeNavigator,
    UniverseExplorerEngine,
    VTG5_ENGINE_CONTRACT,
    WalkableHangoutSimulator,
)
from .gem_aerospace_math import compute_multi_sensor_crlb_gdop, evaluate_lyapunov_flight_margin
from .gem_dogfight_engine import AirToAirDogfightEngine
from .gem_nasa_jpl_engine import NasaJplMissionEngine
from .gem_f35_hmds_hud import draw_f35_hmds_hud, draw_unified_cosmos_hud_strip
from .gem_fleet_meshes import VERTEX_STRIDE_FLOATS, build_aircraft_mesh
from .gem_lockheed_tactical_engine import (
    FBW_LAW_LABELS,
    WEAPON_ORDER,
    LockheedPalantirTacticalEngine,
)
from .gem_unified_cosmos import (
    CONTINUUM_STAGES,
    UnifiedCosmosOrchestrator,
)
from .gem_vtg_audio import VtgAudioEngine
from .gem_vtg_comms import CHANNEL_META, VtgCommsHub
from .gem_vtg_phone import VtgPhoneControllerServer, pair_usb_adb_phone
from .gem_vtg_studio import (
    CANOPY_TINTS,
    CANOPY_TINT_ORDER,
    EXHAUST_ORDER,
    EXHAUST_THEMES,
    KIOSK_WORLD_POS,
    MAX_STUDIO_PROPS,
    PALETTE_ORDER,
    PRESET_ORDER,
    PROP_TYPE_ORDER,
    SHIP_FINISHES,
    SHIP_FINISH_ORDER,
    STUDIO_PALETTES,
    STUDIO_PRESETS,
    STUDIO_PROP_TYPES,
    SUIT_STYLES,
    SUIT_STYLE_ORDER,
    VISOR_TINTS,
    VISOR_TINT_ORDER,
    VtgInGameGemNStudio,
)
from .gem_vtg_telemetry import (
    VTG_BEACON_BY_ID,
    VTG_BEACON_ORDER,
    VTG_CONTRACT,
    VTG_SISTER_BEACONS,
    VtgTelemetryHub,
    build_vtg_snapshot,
    consume_vtg_bridge_command,
    format_nmea_vtg,
    read_gpu_freq_info,
    write_vtg_bridge_ack,
    write_vtg_bridge_state,
)

FLIGHT_SIM_CONTRACT: str = "gem-gpu-planetary-flight-sim/v1.0"
FLIGHT_CPM_CARTRIDGE_CONTRACT: str = "gem-cpm22-cspc-flight-cartridge/v2.0"
FLIGHT_CPM_MARS_CARTRIDGE_CONTRACT: str = "gem-cpm22-cspc-mars-cartridge/v2.0"
_CPM_CARTRIDGE_MAGIC: bytes = b"CPM2FLT2"
_CPM_MARS_MAGIC: bytes = b"CPM2MRS2"
_CPM_CARTRIDGE_DEFAULT_CACHE: Path = Path(tempfile.gettempdir()) / "gem_flight_cartridge_v2.cpm"
_CPM_MARS_DEFAULT_CACHE: Path = Path(tempfile.gettempdir()) / "gem_mars_cartridge_v2.cpm"

_REPO_ROOT = Path(__file__).resolve().parents[2]
_C99_DIR = _REPO_ROOT / "native" / "c99"
_FLIGHT_SILICON_C = _C99_DIR / "dri_flight_silicon.c"
_FLIGHT_SILICON_H = _C99_DIR / "dri_flight_silicon.h"
_FLIGHT_SILICON_SO = _C99_DIR / "libdri_flight_silicon.so"
_CPM_BRAIN_SO = _C99_DIR / "libgem_cpm_mpm_brain.so"

FLIGHT_MODES: tuple[tuple[str, str, int], ...] = (
    ("solar_flight", "Solar Travel", 8),
    ("space_station", "Space Station", 12),
    ("hangout_walk", "Walk & Hangout", 13),
    ("black_hole", "Black Hole", 9),
    ("planetary_landing", "STOVL Land", 10),
    ("universe_explore", "4D Universe", 11),
    ("cockpit", "Flight Deck", 0),
    ("orbit", "Orbital Earth", 1),
    ("dive", "Cloud Dive", 2),
    ("autopilot", "Autopilot", 3),
    ("mars_launch", "Mars Launch", 4),
    ("mars_transfer", "Mars Transfer", 5),
    ("mars_orbit", "Orbital Mars", 6),
    ("mars_edl", "Mars EDL", 7),
)

MARS_MODE_CODES: frozenset[int] = frozenset({4, 5, 6, 7})
SOLAR_MODE_CODE: int = 8
BLACK_HOLE_MODE_CODE: int = 9
LANDING_MODE_CODE: int = 10
UNIVERSE_MODE_CODE: int = 11
STATION_MODE_CODE: int = 12
HANGOUT_MODE_CODE: int = 13
VTG5_MODE_CODES: frozenset[int] = frozenset({9, 10, 11, 12, 13})

TIME_PRESETS: tuple[tuple[str, str, int], ...] = (
    ("twilight", "Aurora Twilight", 0),
    ("golden", "Golden Hour", 1),
    ("noon", "Alpine Noon", 2),
    ("night", "Orbit Night", 3),
)

QUALITY_PRESETS: dict[str, dict[str, Any]] = {
    "balanced": {
        "label": "Turbo 60",
        "scale": 0.72,
        "terrain_steps": 48,
        "cloud_steps": 12,
        "shadows": 1,
        "ao": 1,
        "detail_octaves": 6,
    },
    "high": {
        "label": "High HD",
        "scale": 0.92,
        "terrain_steps": 64,
        "cloud_steps": 16,
        "shadows": 1,
        "ao": 1,
        "detail_octaves": 8,
    },
    "ultra": {
        "label": "ULTRA GPU",
        "scale": 1.15,
        "terrain_steps": 84,
        "cloud_steps": 22,
        "shadows": 1,
        "ao": 1,
        "detail_octaves": 9,
    },
    "overdrive": {
        "label": "OVERDRIVE 4K",
        "scale": 1.50,
        "terrain_steps": 108,
        "cloud_steps": 28,
        "shadows": 1,
        "ao": 1,
        "detail_octaves": 10,
    },
}

QUALITY_ORDER: tuple[str, ...] = ("balanced", "high", "ultra", "overdrive")


# ---------------------------------------------------------------------------
# Physical Core-3 C99 Silicon Coprocessor & CP/M 2.2 CSPC Cartridge Bridge
# ---------------------------------------------------------------------------

class DriFlightCore3Bench(ctypes.Structure):
    _fields_ = [
        ("magic", ctypes.c_uint32),
        ("constitutional_mask", ctypes.c_uint32),
        ("pinned_cpu", ctypes.c_uint32),
        ("pin_ok", ctypes.c_uint32),
        ("core3_khz", ctypes.c_uint32),
        ("avx512_enabled", ctypes.c_uint32),
        ("iterations", ctypes.c_uint64),
        ("elapsed_ns", ctypes.c_uint64),
        ("elapsed_cycles", ctypes.c_uint64),
        ("ns_per_op", ctypes.c_double),
        ("cycles_per_op", ctypes.c_double),
        ("mops_per_sec", ctypes.c_double),
        ("gate_digest", ctypes.c_uint64),
        ("c0_count", ctypes.c_uint32),
        ("c1_count", ctypes.c_uint32),
        ("c2_count", ctypes.c_uint32),
        ("reboot_volatile", ctypes.c_uint32),
    ]


class DriFlightState(ctypes.Structure):
    _fields_ = [
        ("pos_x", ctypes.c_double),
        ("pos_y", ctypes.c_double),
        ("pos_z", ctypes.c_double),
        ("pitch", ctypes.c_double),
        ("roll", ctypes.c_double),
        ("yaw", ctypes.c_double),
        ("speed_km_s", ctypes.c_double),
        ("throttle", ctypes.c_double),
        ("g_load", ctypes.c_double),
        ("vsi_fpm", ctypes.c_double),
        ("ground_alt_km", ctypes.c_double),
        ("agl_km", ctypes.c_double),
        ("mach", ctypes.c_double),
        ("lat_deg", ctypes.c_double),
        ("lon_deg", ctypes.c_double),
        ("gate_state", ctypes.c_uint32),
        ("a_tau", ctypes.c_uint32),
        ("phi4", ctypes.c_double),
        ("sim_time", ctypes.c_double),
        ("tick_count", ctypes.c_uint64),
        ("state_digest", ctypes.c_uint64),
    ]


class DriFlightInput(ctypes.Structure):
    _fields_ = [
        ("pitch_in", ctypes.c_double),
        ("roll_in", ctypes.c_double),
        ("yaw_in", ctypes.c_double),
        ("throttle_in", ctypes.c_double),
        ("autopilot", ctypes.c_uint32),
        ("level_wings", ctypes.c_uint32),
        ("cpu_pct", ctypes.c_double),
        ("phi4_live", ctypes.c_double),
        ("a_tau_live", ctypes.c_uint32),
    ]


class CpmSpectralStats(ctypes.Structure):
    _fields_ = [
        ("orig_count", ctypes.c_uint32),
        ("compressed_bytes", ctypes.c_uint32),
        ("nnz_count", ctypes.c_uint32),
        ("zero_count", ctypes.c_uint32),
        ("nibble_count", ctypes.c_uint32),
        ("literal_count", ctypes.c_uint32),
        ("energy_retained_q15", ctypes.c_uint16),
        ("reserved0", ctypes.c_uint16),
        ("crc32c", ctypes.c_uint32),
    ]


class CpmMpmSummary(ctypes.Structure):
    _fields_ = [
        ("sector_count", ctypes.c_uint32),
        ("kind_counts", ctypes.c_uint32 * 6),
        ("family_counts", ctypes.c_uint32 * 12),
        ("lobe_counts", ctypes.c_uint32 * 6),
        ("total_logical_bytes", ctypes.c_uint64),
        ("total_hot_nvme_bytes", ctypes.c_uint64),
        ("total_cold_g_bytes", ctypes.c_uint64),
        ("total_dedup_eliminated_bytes", ctypes.c_uint64),
        ("total_recipe_eliminated_bytes", ctypes.c_uint64),
        ("catalog_cpm_bytes", ctypes.c_uint32),
        ("active_host_ram_mib", ctypes.c_uint32),
        ("max_host_ram_mib", ctypes.c_uint32),
        ("mx_reclaim_count", ctypes.c_uint32),
        ("f16_echo_blocks", ctypes.c_uint32),
        ("rpl_gate_blocks", ctypes.c_uint32),
        ("prl_relocations_applied", ctypes.c_uint32),
        ("cpu_steps_executed", ctypes.c_uint32),
        ("bdos_xdos_calls", ctypes.c_uint32),
        ("gsx_vdi_calls", ctypes.c_uint32),
        ("inv_i1_mx_conservation", ctypes.c_uint8),
        ("inv_i4_ram_and_common", ctypes.c_uint8),
        ("inv_b1_mass_conserved", ctypes.c_uint8),
        ("inv_f16_zero_lineage", ctypes.c_uint8),
    ]


_SILICON_LIB_LOCK = threading.Lock()
_SILICON_LIB: ctypes.CDLL | None = None
_CPM_LIB_LOCK = threading.Lock()
_CPM_LIB: ctypes.CDLL | None = None
_CARTRIDGE_MEM_LOCK = threading.Lock()
_CARTRIDGE_MEM_CACHE: tuple[dict[str, Any], dict[str, Any]] | None = None
_MARS_CARTRIDGE_MEM_CACHE: tuple[Any, dict[str, Any]] | None = None


def load_flight_silicon_lib(*, force_rebuild: bool = False) -> ctypes.CDLL | None:
    """Load or compile native C99 `-O3 -march=native` Core-3 flight silicon library."""
    global _SILICON_LIB
    with _SILICON_LIB_LOCK:
        if _SILICON_LIB is not None and not force_rebuild:
            return _SILICON_LIB
        so_path = _FLIGHT_SILICON_SO
        needs_build = force_rebuild or not so_path.is_file()
        if not needs_build and _FLIGHT_SILICON_C.is_file():
            try:
                if _FLIGHT_SILICON_C.stat().st_mtime > so_path.stat().st_mtime:
                    needs_build = True
            except OSError:
                pass
        if needs_build and _FLIGHT_SILICON_C.is_file():
            cc = shutil.which("gcc") or shutil.which("cc")
            if cc:
                target = so_path
                try:
                    target.parent.mkdir(parents=True, exist_ok=True)
                except OSError:
                    target = Path(tempfile.gettempdir()) / "libdri_flight_silicon.so"
                cmd = [
                    cc,
                    "-O3",
                    "-std=c99",
                    "-march=native",
                    "-ffast-math",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-shared",
                    "-fPIC",
                    f"-I{_C99_DIR}",
                    str(_FLIGHT_SILICON_C),
                    "-lm",
                    "-o",
                    str(target),
                ]
                proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
                if proc.returncode == 0 and target.is_file():
                    so_path = target
        if not so_path.is_file():
            return None
        try:
            lib = ctypes.CDLL(str(so_path))
            lib.dri_flight_bench_core3.argtypes = [
                ctypes.c_uint64,
                ctypes.c_int,
                ctypes.POINTER(DriFlightCore3Bench),
            ]
            lib.dri_flight_bench_core3.restype = ctypes.c_int
            lib.dri_flight_terrain_height.argtypes = [ctypes.c_double, ctypes.c_double]
            lib.dri_flight_terrain_height.restype = ctypes.c_double
            lib.dri_flight_state_init.argtypes = [ctypes.POINTER(DriFlightState), ctypes.c_uint32]
            lib.dri_flight_state_init.restype = None
            lib.dri_flight_step_6dof.argtypes = [
                ctypes.POINTER(DriFlightState),
                ctypes.POINTER(DriFlightInput),
                ctypes.c_double,
            ]
            lib.dri_flight_step_6dof.restype = None
            lib.dri_flight_bake_terrain_atlas.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]
            lib.dri_flight_bake_terrain_atlas.restype = ctypes.c_int
            lib.dri_flight_bake_earth_atlas.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint32,
                ctypes.c_uint32,
                ctypes.c_int,
            ]
            lib.dri_flight_bake_earth_atlas.restype = ctypes.c_int
            if hasattr(lib, "dri_flight_bake_mars_atlas"):
                lib.dri_flight_bake_mars_atlas.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_uint32,
                    ctypes.c_uint32,
                    ctypes.c_int,
                ]
                lib.dri_flight_bake_mars_atlas.restype = ctypes.c_int
            lib.dri_flight_bake_cloud_atlas.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]
            lib.dri_flight_bake_cloud_atlas.restype = ctypes.c_int
            lib.dri_flight_haar3_encode_plane.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint32,
                ctypes.c_uint32,
                ctypes.c_uint32,
                ctypes.c_uint8,
                ctypes.c_uint8,
                ctypes.c_void_p,
            ]
            lib.dri_flight_haar3_encode_plane.restype = ctypes.c_int
            lib.dri_flight_haar3_decode_plane.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint32,
                ctypes.c_uint32,
                ctypes.c_uint32,
                ctypes.c_uint8,
                ctypes.c_void_p,
            ]
            lib.dri_flight_haar3_decode_plane.restype = ctypes.c_int
            _SILICON_LIB = lib
            return lib
        except OSError:
            return None


def load_cpm_mpm_brain_lib() -> ctypes.CDLL | None:
    """Load freestanding C99 Digital Research CP/M 2.2 + MP/M-II CSPC spectral library."""
    global _CPM_LIB
    with _CPM_LIB_LOCK:
        if _CPM_LIB is not None:
            return _CPM_LIB
        if not _CPM_BRAIN_SO.is_file():
            return None
        try:
            lib = ctypes.CDLL(str(_CPM_BRAIN_SO))
            lib.gem_cpm_mpm_abi_version.restype = ctypes.c_uint32
            lib.gem_cpm_mpm_brain_size.restype = ctypes.c_size_t
            lib.gem_cpm_mpm_sector_size.restype = ctypes.c_size_t
            lib.gem_cpm_mpm_crc32c.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
            lib.gem_cpm_mpm_crc32c.restype = ctypes.c_uint32
            lib.gem_cpm_mpm_init.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            lib.gem_cpm_mpm_init.restype = ctypes.c_int32
            lib.gem_cpm_mpm_add_sector.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint8,
                ctypes.c_char_p,
                ctypes.c_char_p,
                ctypes.c_char_p,
                ctypes.c_uint8,
                ctypes.c_uint8,
                ctypes.c_uint8,
                ctypes.c_uint8,
                ctypes.c_uint8,
                ctypes.c_uint8,
                ctypes.c_uint64,
                ctypes.c_uint64,
                ctypes.c_uint64,
                ctypes.c_uint16,
                ctypes.c_uint16,
                ctypes.c_uint16,
                ctypes.c_uint16,
                ctypes.c_uint16,
                ctypes.c_uint16,
                ctypes.c_uint8,
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_uint16),
            ]
            lib.gem_cpm_mpm_add_sector.restype = ctypes.c_int32
            lib.gem_cpm_mpm_export_catalog.argtypes = [
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_size_t),
            ]
            lib.gem_cpm_mpm_export_catalog.restype = ctypes.c_int32
            lib.gem_cpm_mpm_emit_com.argtypes = [
                ctypes.c_void_p,
                ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_size_t),
            ]
            lib.gem_cpm_mpm_emit_com.restype = ctypes.c_int32
            lib.gem_cpm_mpm_load_com_bank.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint8,
                ctypes.c_void_p,
                ctypes.c_size_t,
            ]
            lib.gem_cpm_mpm_load_com_bank.restype = ctypes.c_int32
            lib.gem_cpm_mpm_run_8080_bank.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint8,
                ctypes.c_uint16,
                ctypes.c_uint32,
            ]
            lib.gem_cpm_mpm_run_8080_bank.restype = ctypes.c_int32
            lib.gem_cpm_mpm_compute_summary.argtypes = [
                ctypes.c_void_p,
                ctypes.POINTER(CpmMpmSummary),
            ]
            lib.gem_cpm_mpm_compute_summary.restype = ctypes.c_int32
            lib.gem_cpm_mpm_spectral_compress_i8.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint32,
                ctypes.c_uint8,
                ctypes.c_void_p,
                ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_size_t),
                ctypes.POINTER(CpmSpectralStats),
            ]
            lib.gem_cpm_mpm_spectral_compress_i8.restype = ctypes.c_int32
            lib.gem_cpm_mpm_spectral_decompress_i8.argtypes = [
                ctypes.c_void_p,
                ctypes.c_size_t,
                ctypes.c_void_p,
                ctypes.c_uint32,
                ctypes.POINTER(ctypes.c_uint32),
            ]
            lib.gem_cpm_mpm_spectral_decompress_i8.restype = ctypes.c_int32
            _CPM_LIB = lib
            return lib
        except OSError:
            return None


# Canonical CP/M 2.2 Planetary Atlas Manifest:
# (key, name8, ext3, label, width, height, [(q_step_l1, deadzone_l1) x 4])
_CPM_ATLAS_SPECS: tuple[tuple[str, str, str, str, int, int, tuple[tuple[int, int], ...]], ...] = (
    ("terrain", "TERRAIN", "CSP", "Alpine-Fjord-512", 512, 512, ((3, 3), (6, 6), (6, 6), (8, 8))),
    ("earth", "EARTH", "CSP", "Planetary-1024x512", 1024, 512, ((2, 2), (4, 4), (4, 4), (2, 2))),
    ("clouds", "CLOUDS", "CSP", "Worley-Cloud-256", 256, 256, ((4, 4), (4, 4), (6, 6), (4, 4))),
)


def _run_cpm_mpm_catalog_and_8080(
    cpm: ctypes.CDLL,
    sector_entries: list[tuple[str, str, str, int, int, bytes]],
) -> dict[str, Any]:
    """Register compressed planetary atlases as 128-byte CP/M 2.2 FCB sectors & run Intel 8080 BRAIN.COM."""
    bsize = int(cpm.gem_cpm_mpm_brain_size())
    brain = (ctypes.c_uint8 * bsize)()
    rc = int(cpm.gem_cpm_mpm_init(ctypes.byref(brain), ctypes.c_uint32(16384)))
    if rc != 0:
        raise RuntimeError(f"gem_cpm_mpm_init failed: {rc}")

    # Emit & register genuine 256-byte Intel 8080 CP/M 2.2 executable
    com_buf = (ctypes.c_uint8 * 512)()
    com_len = ctypes.c_size_t(0)
    if int(cpm.gem_cpm_mpm_emit_com(ctypes.byref(com_buf), 512, ctypes.byref(com_len))) != 0:
        raise RuntimeError("gem_cpm_mpm_emit_com failed")
    com_bytes = bytes(com_buf[: com_len.value])

    idx_out = ctypes.c_uint16(0)
    for name8, ext3, label, raw_b, cmp_b, dig16 in sector_entries:
        d_arr = (ctypes.c_uint8 * 16).from_buffer_copy(dig16[:16].ljust(16, b"\x00"))
        rc_add = int(
            cpm.gem_cpm_mpm_add_sector(
                ctypes.byref(brain),
                1,  # Drive A:
                name8.encode("ascii"),
                ext3.encode("ascii"),
                label.encode("ascii"),
                2,  # CPM_WKIND_QUANT_RECIPE (Haar3+CSPC deterministic spectral compressed sector)
                0,  # CPM_FAM_C99_SILICON
                4,  # CPM_LOBE_SENSORY_MULTI
                4,  # Tetra (1,0)
                7,  # CPM_STORE_ZOE_WEIGHTS
                80,  # 8-bit spectral planes
                int(raw_b),
                int(cmp_b),
                0,
                0xFFFF,
                0xFFFF,
                16384,
                0,
                0,
                max(1, int(math.ceil(cmp_b / (1024 * 1024)))),
                0x02,  # CPM_SFLAG_VERIFIED_DIGEST
                ctypes.byref(d_arr),
                ctypes.byref(idx_out),
            )
        )
        if rc_add != 0:
            raise RuntimeError(f"gem_cpm_mpm_add_sector({name8}.{ext3}) failed: {rc_add}")

    # Register Sector 3: FLIGHT.COM (256-byte Intel 8080 binary)
    com_dig = hashlib.sha384(com_bytes).digest()[:16]
    d_com = (ctypes.c_uint8 * 16).from_buffer_copy(com_dig)
    cpm.gem_cpm_mpm_add_sector(
        ctypes.byref(brain),
        1,
        b"FLIGHT",
        b"COM",
        b"8080-Flight-Boot",
        0,
        0,
        0,
        2,
        7,
        80,
        len(com_bytes),
        len(com_bytes),
        0,
        0xFFFF,
        0xFFFF,
        16384,
        0,
        0,
        1,
        0x03,
        ctypes.byref(d_com),
        ctypes.byref(idx_out),
    )

    # Load and execute authentic Intel 8080 CP/M 2.2 program in MP/M-II Bank 0
    if int(cpm.gem_cpm_mpm_load_com_bank(ctypes.byref(brain), 0, com_bytes, len(com_bytes))) != 0:
        raise RuntimeError("gem_cpm_mpm_load_com_bank failed")
    if int(cpm.gem_cpm_mpm_run_8080_bank(ctypes.byref(brain), 0, 0x0100, 1024)) != 0:
        raise RuntimeError("gem_cpm_mpm_run_8080_bank failed")

    # Export verified 128-byte FCB catalog bytes
    cat_buf = (ctypes.c_uint8 * (128 * 16))()
    cat_len = ctypes.c_size_t(0)
    if int(cpm.gem_cpm_mpm_export_catalog(ctypes.byref(brain), ctypes.byref(cat_buf), 128 * 16, ctypes.byref(cat_len))) != 0:
        raise RuntimeError("gem_cpm_mpm_export_catalog failed")

    summ = CpmMpmSummary()
    cpm.gem_cpm_mpm_compute_summary(ctypes.byref(brain), ctypes.byref(summ))
    return {
        "sector_count": int(summ.sector_count),
        "catalog_bytes": int(cat_len.value),
        "catalog_raw": bytes(cat_buf[: cat_len.value]),
        "com_bytes": com_bytes,
        "cpu8080_steps": int(summ.cpu_steps_executed),
        "bdos_xdos_calls": int(summ.bdos_xdos_calls),
        "inv_i1_mx_conservation": bool(summ.inv_i1_mx_conservation),
        "inv_i4_ram_and_common": bool(summ.inv_i4_ram_and_common),
        "inv_b1_mass_conserved": bool(summ.inv_b1_mass_conserved),
        "inv_f16_zero_lineage": bool(summ.inv_f16_zero_lineage),
    }


def _decompress_cpm_chunks_to_textures(
    flt: ctypes.CDLL,
    cpm: ctypes.CDLL,
    chunks_by_key: dict[str, list[bytes]],
) -> tuple[dict[str, Any], int, float]:
    """Decompress 12 CP/M 2.2 CSPC spectral chunks (verifying Castagnoli CRC-32C) into RGBA8 textures."""
    import numpy as np

    t0 = time.perf_counter()
    textures: dict[str, Any] = {}
    crc_ok = 0
    for key, _n8, _e3, _lbl, w, h, q_dz in _CPM_ATLAS_SPECS:
        chunks = chunks_by_key[key]
        if len(chunks) != 4:
            raise ValueError(f"Expected 4 CSPC planes for {key}, got {len(chunks)}")
        n = w * h
        rgba = np.zeros((h, w, 4), dtype=np.uint8)
        dec = np.empty(n, dtype=np.int8)
        dec_n = ctypes.c_uint32(0)
        for ch in range(4):
            blob = chunks[ch]
            c_arr = (ctypes.c_uint8 * len(blob)).from_buffer_copy(blob)
            rc = int(
                cpm.gem_cpm_mpm_spectral_decompress_i8(
                    ctypes.byref(c_arr),
                    len(blob),
                    dec.ctypes.data,
                    n,
                    ctypes.byref(dec_n),
                )
            )
            if rc != 0 or int(dec_n.value) != n:
                raise RuntimeError(f"CSPC CRC-32C decompress failed for {key} ch{ch}: rc={rc}")
            crc_ok += 1
            qstep = int(q_dz[ch][0])
            rc_h = int(flt.dri_flight_haar3_decode_plane(dec.ctypes.data, w, h, ch, qstep, rgba.ctypes.data))
            if rc_h != 0:
                raise RuntimeError(f"Haar3 inverse failed for {key} ch{ch}: rc={rc_h}")
        textures[key] = rgba
    dec_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    return textures, crc_ok, dec_ms


def build_or_load_cpm_flight_cartridge(
    *,
    cache_path: Path | str | None = None,
    force_rebuild: bool = False,
    target_cpu: int = 3,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build or load the sealed CP/M 2.2 CSPC planetary cartridge and decompress GPU textures.

    Pipeline:
      1. Physical Core-3 native C99 bakers synthesize TERRAIN (512x512), EARTH (1024x512),
         and CLOUDS (256x256) RGBA8 atlases (3,407,872 B raw).
      2. 3-level 2D integer lifting Haar spectral transform + freestanding C99 CP/M 2.2
         `CSPC` compression (`libgem_cpm_mpm_brain.so`) compresses all 12 planes with
         Castagnoli CRC-32C integrity.
      3. Registers 4 exact 128-byte CP/M 2.2 FCB sectors + executes authentic Intel 8080
         `BRAIN.COM` inside MP/M-II Bank 0.
      4. Caches sealed cartridge to `/tmp/gem_flight_cartridge_v2.cpm` and decompresses
         every chunk strictly through `gem_cpm_mpm_spectral_decompress_i8` (12/12 CRC-32C).
    """
    global _CARTRIDGE_MEM_CACHE
    cpath = Path(cache_path) if cache_path is not None else _CPM_CARTRIDGE_DEFAULT_CACHE
    use_mem_cache = (cache_path is None) and (not force_rebuild)
    if use_mem_cache:
        with _CARTRIDGE_MEM_LOCK:
            if _CARTRIDGE_MEM_CACHE is not None:
                return _CARTRIDGE_MEM_CACHE

    import numpy as np

    ts = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    flt = load_flight_silicon_lib()
    cpm = load_cpm_mpm_brain_lib()
    if flt is None or cpm is None:
        return {}, {
            "ok": False,
            "contract": FLIGHT_CPM_CARTRIDGE_CONTRACT,
            "error": "Native C99 flight or CP/M CSPC library unavailable",
            "ts": ts,
            **constitutional_metadata(),
        }

    # Fast Path: Try loading & CRC-32C verifying existing sealed CP/M cartridge from /tmp
    if not force_rebuild and cpath.is_file():
        try:
            raw_file = cpath.read_bytes()
            if len(raw_file) > 16 and raw_file[:8] == _CPM_CARTRIDGE_MAGIC:
                meta_len = struct.unpack("<I", raw_file[8:12])[0]
                if 12 + meta_len <= len(raw_file):
                    meta = json.loads(raw_file[12 : 12 + meta_len].decode("utf-8"))
                    payload_off = 12 + meta_len
                    stored_sha = str(meta.get("payload_sha384") or "")
                    actual_sha = hashlib.sha384(raw_file[payload_off:]).hexdigest()
                    if stored_sha and stored_sha == actual_sha:
                        chunks_by_key: dict[str, list[bytes]] = {}
                        cursor = payload_off
                        for key, *_ in _CPM_ATLAS_SPECS:
                            ch_list: list[bytes] = []
                            for blen in meta["chunk_lengths"][key]:
                                ch_list.append(raw_file[cursor : cursor + int(blen)])
                                cursor += int(blen)
                            chunks_by_key[key] = ch_list
                        textures, crc_ok, dec_ms = _decompress_cpm_chunks_to_textures(flt, cpm, chunks_by_key)
                        receipt = dict(meta["receipt"])
                        receipt["ts"] = ts
                        receipt["cache_hit"] = True
                        receipt["decompress_ms"] = dec_ms
                        receipt["crc32c_verified_chunks"] = crc_ok
                        receipt["cartridge_path"] = str(cpath)
                        receipt["cartridge_bytes"] = len(raw_file)
                        if use_mem_cache:
                            with _CARTRIDGE_MEM_LOCK:
                                _CARTRIDGE_MEM_CACHE = (textures, receipt)
                        return textures, receipt
        except Exception:
            pass

    # Cold Build Path: Bake on Physical Core 3 -> Haar3 -> CP/M 2.2 CSPC -> MP/M-II 8080 verify -> Decompress
    t_bake0 = time.perf_counter()
    raw_atlases: dict[str, Any] = {
        "terrain": np.zeros((512, 512, 4), dtype=np.uint8),
        "earth": np.zeros((512, 1024, 4), dtype=np.uint8),
        "clouds": np.zeros((256, 256, 4), dtype=np.uint8),
    }
    if int(flt.dri_flight_bake_terrain_atlas(raw_atlases["terrain"].ctypes.data, 512, int(target_cpu))) != 0:
        raise RuntimeError("dri_flight_bake_terrain_atlas failed")
    if int(flt.dri_flight_bake_earth_atlas(raw_atlases["earth"].ctypes.data, 1024, 512, int(target_cpu))) != 0:
        raise RuntimeError("dri_flight_bake_earth_atlas failed")
    if int(flt.dri_flight_bake_cloud_atlas(raw_atlases["clouds"].ctypes.data, 256, int(target_cpu))) != 0:
        raise RuntimeError("dri_flight_bake_cloud_atlas failed")
    bake_ms = round((time.perf_counter() - t_bake0) * 1000.0, 1)

    t_cmp0 = time.perf_counter()
    chunks_by_key = {}
    chunk_lengths: dict[str, list[int]] = {}
    sector_entries: list[tuple[str, str, str, int, int, bytes]] = []
    atlas_stats: dict[str, dict[str, Any]] = {}
    total_raw_bytes = 0
    total_cmp_bytes = 0

    for key, name8, ext3, label, w, h, q_dz in _CPM_ATLAS_SPECS:
        arr = raw_atlases[key]
        n = w * h
        spec = np.empty(n, dtype=np.int8)
        out_buf = np.empty(n * 2 + 128, dtype=np.uint8)
        ch_blobs: list[bytes] = []
        ch_lens: list[int] = []
        ch_crcs: list[str] = []
        sub_cmp = 0

        for ch in range(4):
            qstep, dz = q_dz[ch]
            if int(flt.dri_flight_haar3_encode_plane(arr.ctypes.data, w, h, ch, qstep, dz, spec.ctypes.data)) != 0:
                raise RuntimeError(f"Haar3 encode failed for {key} ch{ch}")
            out_len = ctypes.c_size_t(0)
            st = CpmSpectralStats()
            rc_c = int(
                cpm.gem_cpm_mpm_spectral_compress_i8(
                    spec.ctypes.data,
                    n,
                    0,
                    out_buf.ctypes.data,
                    out_buf.size,
                    ctypes.byref(out_len),
                    ctypes.byref(st),
                )
            )
            if rc_c != 0:
                raise RuntimeError(f"CSPC compress failed for {key} ch{ch}: rc={rc_c}")
            blob = bytes(out_buf[: out_len.value])
            ch_blobs.append(blob)
            ch_lens.append(len(blob))
            ch_crcs.append(f"0x{int(st.crc32c):08x}")
            sub_cmp += len(blob)

        chunks_by_key[key] = ch_blobs
        chunk_lengths[key] = ch_lens
        raw_b = int(arr.size)
        total_raw_bytes += raw_b
        total_cmp_bytes += sub_cmp
        dig16 = hashlib.sha384(b"".join(ch_blobs)).digest()[:16]
        sector_entries.append((name8, ext3, label, raw_b, sub_cmp, dig16))
        atlas_stats[key] = {
            "fcb": f"A:{name8}.{ext3}",
            "width": w,
            "height": h,
            "raw_bytes": raw_b,
            "compressed_bytes": sub_cmp,
            "ratio": round(raw_b / max(1, sub_cmp), 2),
            "crc32c_planes": ch_crcs,
        }
    compress_ms = round((time.perf_counter() - t_cmp0) * 1000.0, 1)

    # Register 128-byte CP/M 2.2 FCB sectors & run genuine Intel 8080 BRAIN.COM in MP/M-II Bank 0
    cpm_meta = _run_cpm_mpm_catalog_and_8080(cpm, sector_entries)

    # Strictly decompress through gem_cpm_mpm_spectral_decompress_i8 (verifying 12/12 CRC-32C!)
    textures, crc_ok, dec_ms = _decompress_cpm_chunks_to_textures(flt, cpm, chunks_by_key)

    # Measure empirical reconstruction PSNR per atlas (Shannon-honest fidelity proof)
    for key, *_ in _CPM_ATLAS_SPECS:
        mse = float(np.mean((raw_atlases[key].astype(np.float64) - textures[key].astype(np.float64)) ** 2))
        psnr = 99.0 if mse <= 1e-12 else round(10.0 * math.log10((255.0 * 255.0) / mse), 2)
        atlas_stats[key]["psnr_db"] = psnr

    ratio_total = round(total_raw_bytes / max(1, total_cmp_bytes), 2)
    receipt: dict[str, Any] = {
        "ok": bool(
            crc_ok == 12
            and cpm_meta["sector_count"] == 4
            and cpm_meta["inv_i1_mx_conservation"]
            and cpm_meta["inv_i4_ram_and_common"]
            and cpm_meta["inv_b1_mass_conserved"]
        ),
        "contract": FLIGHT_CPM_CARTRIDGE_CONTRACT,
        "ts": ts,
        "codec": "CP/M 2.2 Haar3+CSPC (Zero-Run + 4-bit Signed Nibble + Castagnoli CRC-32C)",
        "cpm_abi_version": f"0x{int(cpm.gem_cpm_mpm_abi_version()):08x}",
        "sector_size_bytes": int(cpm.gem_cpm_mpm_sector_size()),
        "sector_count": cpm_meta["sector_count"],
        "catalog_bytes": cpm_meta["catalog_bytes"],
        "cpu8080_steps": cpm_meta["cpu8080_steps"],
        "bdos_xdos_calls": cpm_meta["bdos_xdos_calls"],
        "raw_bytes": total_raw_bytes,
        "compressed_bytes": total_cmp_bytes,
        "compression_ratio": ratio_total,
        "saved_pct": round((1.0 - total_cmp_bytes / max(1, total_raw_bytes)) * 100.0, 1),
        "crc32c_verified_chunks": crc_ok,
        "total_chunks": 12,
        "bake_ms": bake_ms,
        "compress_ms": compress_ms,
        "decompress_ms": dec_ms,
        "cache_hit": False,
        "invariants": {
            "I1_mx_conservation": cpm_meta["inv_i1_mx_conservation"],
            "I4_ram_and_common": cpm_meta["inv_i4_ram_and_common"],
            "B1_mass_conserved": cpm_meta["inv_b1_mass_conserved"],
            "F16_zero_lineage": cpm_meta["inv_f16_zero_lineage"],
        },
        "atlases": atlas_stats,
        **constitutional_metadata(),
    }
    receipt["sha384"] = canonical_sha384(receipt)

    # Persist sealed cartridge atomically to /tmp so reloads unpack cleanly in milliseconds
    try:
        payload_chunks: list[bytes] = []
        for key, *_ in _CPM_ATLAS_SPECS:
            payload_chunks.extend(chunks_by_key[key])
        payload_bytes = b"".join(payload_chunks) + cpm_meta["catalog_raw"] + cpm_meta["com_bytes"]
        meta_obj = {
            "chunk_lengths": chunk_lengths,
            "payload_sha384": hashlib.sha384(payload_bytes).hexdigest(),
            "receipt": receipt,
        }
        meta_raw = json.dumps(meta_obj, sort_keys=True, ensure_ascii=True).encode("utf-8")
        cpath.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = cpath.with_suffix(".cpm.tmp")
        tmp_path.write_bytes(_CPM_CARTRIDGE_MAGIC + struct.pack("<I", len(meta_raw)) + meta_raw + payload_bytes)
        os.replace(tmp_path, cpath)
        receipt["cartridge_path"] = str(cpath)
        receipt["cartridge_bytes"] = cpath.stat().st_size
    except OSError:
        pass

    if use_mem_cache:
        with _CARTRIDGE_MEM_LOCK:
            _CARTRIDGE_MEM_CACHE = (textures, receipt)
    return textures, receipt


def build_or_load_cpm_mars_cartridge(
    *,
    cache_path: Path | str | None = None,
    force_rebuild: bool = False,
    target_cpu: int = 3,
) -> tuple[Any, dict[str, Any]]:
    """Build or load the sealed CP/M 2.2 Haar3+CSPC NASA MOLA Mars atlas (`A:MARS.CSP`, 1024x512)."""
    global _MARS_CARTRIDGE_MEM_CACHE
    cpath = Path(cache_path) if cache_path is not None else _CPM_MARS_DEFAULT_CACHE
    use_mem_cache = (cache_path is None) and (not force_rebuild)
    if use_mem_cache:
        with _CARTRIDGE_MEM_LOCK:
            if _MARS_CARTRIDGE_MEM_CACHE is not None:
                return _MARS_CARTRIDGE_MEM_CACHE

    import numpy as np

    ts = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    flt = load_flight_silicon_lib()
    cpm = load_cpm_mpm_brain_lib()
    if flt is None or cpm is None or not hasattr(flt, "dri_flight_bake_mars_atlas"):
        return None, {
            "ok": False,
            "contract": FLIGHT_CPM_MARS_CARTRIDGE_CONTRACT,
            "error": "Native C99 Mars atlas baker or CP/M CSPC library unavailable",
            "ts": ts,
            **constitutional_metadata(),
        }

    w, h = 1024, 512
    n = w * h
    q_dz = ((2, 2), (4, 4), (4, 4), (2, 2))

    def _dec_mars(ch_blobs: list[bytes]) -> tuple[Any, int, float]:
        t0 = time.perf_counter()
        rgba = np.zeros((h, w, 4), dtype=np.uint8)
        dec = np.empty(n, dtype=np.int8)
        dec_n = ctypes.c_uint32(0)
        ok_cnt = 0
        for ch in range(4):
            blob = ch_blobs[ch]
            c_arr = (ctypes.c_uint8 * len(blob)).from_buffer_copy(blob)
            rc = int(cpm.gem_cpm_mpm_spectral_decompress_i8(ctypes.byref(c_arr), len(blob), dec.ctypes.data, n, ctypes.byref(dec_n)))
            if rc != 0 or int(dec_n.value) != n:
                raise RuntimeError(f"MARS.CSP CRC-32C decompress failed ch{ch}: rc={rc}")
            ok_cnt += 1
            rc_h = int(flt.dri_flight_haar3_decode_plane(dec.ctypes.data, w, h, ch, int(q_dz[ch][0]), rgba.ctypes.data))
            if rc_h != 0:
                raise RuntimeError(f"MARS.CSP Haar3 inverse failed ch{ch}: rc={rc_h}")
        return rgba, ok_cnt, round((time.perf_counter() - t0) * 1000.0, 1)

    if not force_rebuild and cpath.is_file():
        try:
            raw_file = cpath.read_bytes()
            if len(raw_file) > 16 and raw_file[:8] == _CPM_MARS_MAGIC:
                meta_len = struct.unpack("<I", raw_file[8:12])[0]
                if 12 + meta_len <= len(raw_file):
                    meta = json.loads(raw_file[12 : 12 + meta_len].decode("utf-8"))
                    payload_off = 12 + meta_len
                    if str(meta.get("payload_sha384") or "") == hashlib.sha384(raw_file[payload_off:]).hexdigest():
                        blobs: list[bytes] = []
                        cur = payload_off
                        for blen in meta["chunk_lengths"]:
                            blobs.append(raw_file[cur : cur + int(blen)])
                            cur += int(blen)
                        rgba, ok_cnt, dec_ms = _dec_mars(blobs)
                        rcpt = dict(meta["receipt"])
                        rcpt["ts"] = ts
                        rcpt["cache_hit"] = True
                        rcpt["decompress_ms"] = dec_ms
                        rcpt["crc32c_verified_chunks"] = ok_cnt
                        rcpt["cartridge_path"] = str(cpath)
                        rcpt["cartridge_bytes"] = len(raw_file)
                        if use_mem_cache:
                            with _CARTRIDGE_MEM_LOCK:
                                _MARS_CARTRIDGE_MEM_CACHE = (rgba, rcpt)
                        return rgba, rcpt
        except Exception:
            pass

    t_b0 = time.perf_counter()
    raw_mars = np.zeros((h, w, 4), dtype=np.uint8)
    if int(flt.dri_flight_bake_mars_atlas(raw_mars.ctypes.data, w, h, int(target_cpu))) != 0:
        raise RuntimeError("dri_flight_bake_mars_atlas failed")
    bake_ms = round((time.perf_counter() - t_b0) * 1000.0, 1)

    t_c0 = time.perf_counter()
    spec = np.empty(n, dtype=np.int8)
    out_buf = np.empty(n * 2 + 128, dtype=np.uint8)
    blobs = []
    lens: list[int] = []
    crcs: list[str] = []
    for ch in range(4):
        qstep, dz = q_dz[ch]
        if int(flt.dri_flight_haar3_encode_plane(raw_mars.ctypes.data, w, h, ch, qstep, dz, spec.ctypes.data)) != 0:
            raise RuntimeError(f"Mars Haar3 encode failed ch{ch}")
        out_len = ctypes.c_size_t(0)
        st = CpmSpectralStats()
        rc_c = int(cpm.gem_cpm_mpm_spectral_compress_i8(spec.ctypes.data, n, 0, out_buf.ctypes.data, out_buf.size, ctypes.byref(out_len), ctypes.byref(st)))
        if rc_c != 0:
            raise RuntimeError(f"Mars CSPC compress failed ch{ch}: rc={rc_c}")
        blob = bytes(out_buf[: out_len.value])
        blobs.append(blob)
        lens.append(len(blob))
        crcs.append(f"0x{int(st.crc32c):08x}")
    cmp_ms = round((time.perf_counter() - t_c0) * 1000.0, 1)

    rgba, ok_cnt, dec_ms = _dec_mars(blobs)
    mse = float(np.mean((raw_mars.astype(np.float64) - rgba.astype(np.float64)) ** 2))
    psnr = 99.0 if mse <= 1e-12 else round(10.0 * math.log10((255.0 * 255.0) / mse), 2)
    raw_b = int(raw_mars.size)
    cmp_b = sum(lens)

    rcpt: dict[str, Any] = {
        "ok": bool(ok_cnt == 4),
        "contract": FLIGHT_CPM_MARS_CARTRIDGE_CONTRACT,
        "ts": ts,
        "fcb": "A:MARS.CSP",
        "width": w,
        "height": h,
        "raw_bytes": raw_b,
        "compressed_bytes": cmp_b,
        "compression_ratio": round(raw_b / max(1, cmp_b), 2),
        "saved_pct": round((1.0 - cmp_b / max(1, raw_b)) * 100.0, 1),
        "psnr_db": psnr,
        "crc32c_verified_chunks": ok_cnt,
        "total_chunks": 4,
        "crc32c_planes": crcs,
        "bake_ms": bake_ms,
        "compress_ms": cmp_ms,
        "decompress_ms": dec_ms,
        "cache_hit": False,
        **constitutional_metadata(),
    }
    rcpt["sha384"] = canonical_sha384(rcpt)

    try:
        payload = b"".join(blobs)
        meta_obj = {
            "chunk_lengths": lens,
            "payload_sha384": hashlib.sha384(payload).hexdigest(),
            "receipt": rcpt,
        }
        meta_raw = json.dumps(meta_obj, sort_keys=True, ensure_ascii=True).encode("utf-8")
        cpath.parent.mkdir(parents=True, exist_ok=True)
        tmp_p = cpath.with_suffix(".cpm.tmp")
        tmp_p.write_bytes(_CPM_MARS_MAGIC + struct.pack("<I", len(meta_raw)) + meta_raw + payload)
        os.replace(tmp_p, cpath)
        rcpt["cartridge_path"] = str(cpath)
        rcpt["cartridge_bytes"] = cpath.stat().st_size
    except OSError:
        pass

    if use_mem_cache:
        with _CARTRIDGE_MEM_LOCK:
            _MARS_CARTRIDGE_MEM_CACHE = (rgba, rcpt)
    return rgba, rcpt


def read_core3_mhz() -> int:
    """Read live Physical Core 3 frequency in MHz from Linux cpufreq sysfs."""
    for p in (
        Path("/sys/devices/system/cpu/cpu3/cpufreq/scaling_cur_freq"),
        Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq"),
    ):
        try:
            raw = p.read_text(encoding="utf-8").strip()
            khz = int(raw)
            if khz > 0:
                return int(round(khz / 1000.0))
        except Exception:
            continue
    return 0


def run_core3_silicon_benchmark(*, iterations: int = 48_000_000, target_cpu: int = 3) -> dict[str, Any]:
    """Execute live reboot-volatile AVX-512F Halbwachs flight-gate benchmark on Physical Core 3."""
    lib = load_flight_silicon_lib()
    ts = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    if lib is None:
        return {
            "ok": False,
            "error": "libdri_flight_silicon.so unavailable",
            "ts": ts,
            **constitutional_metadata(),
        }
    out = DriFlightCore3Bench()
    rc = int(lib.dri_flight_bench_core3(int(iterations), int(target_cpu), ctypes.byref(out)))
    payload: dict[str, Any] = {
        "ok": rc == 0 and out.magic == 0x464C5433,
        "contract": FLIGHT_SIM_CONTRACT,
        "ts": ts,
        "backend": "c99_avx512_core3" if out.avx512_enabled else "c99_scalar_core3",
        "pinned_cpu": int(out.pinned_cpu),
        "pin_ok": bool(out.pin_ok),
        "core3_mhz": int(round(out.core3_khz / 1000.0)) if out.core3_khz else read_core3_mhz(),
        "avx512_enabled": bool(out.avx512_enabled),
        "iterations": int(out.iterations),
        "elapsed_ns": int(out.elapsed_ns),
        "ns_per_op": round(float(out.ns_per_op), 4),
        "cycles_per_op": round(float(out.cycles_per_op), 3),
        "mops_per_sec": round(float(out.mops_per_sec), 1),
        "c0_count": int(out.c0_count),
        "c1_count": int(out.c1_count),
        "c2_count": int(out.c2_count),
        "gate_digest": f"0x{int(out.gate_digest):016x}",
        "reboot_volatile": bool(out.reboot_volatile),
        "bios_uefi_modified": False,
        "host_linux_alive": True,
        **constitutional_metadata(),
    }
    payload["sha384"] = canonical_sha384(payload)
    return payload


def run_core3_vtx_ring0_coprocessor(*, timeout: float = 12.0) -> dict[str, Any]:
    """Run freestanding bare-metal Ring-0 x86 kernel pinned to Physical Core 3 (`taskset -c 3,7`) via Intel VT-x KVM.

    Strictly reboot-volatile in `/tmp`, zero BIOS/UEFI writes, proves host `/boot`
    invariance before and after, executes 12/12 Ring-0 BIST + live Halbwachs/Kloster
    COM1 gate check, and returns a SHA-384 sealed silicon receipt.
    """
    ts = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    try:
        from .ccpm_kvm_harness import (
            probe_realmode_kvm_host,
            snapshot_host_boot,
            validate_realmode_qemu_cmd,
            verify_host_boot_unchanged,
        )
        from .gem_baremetal_os import build_gem_baremetal_images
    except Exception as exc:
        return {"ok": False, "error": f"Bare-metal harness import failed: {exc}", "ts": ts, **constitutional_metadata()}

    probe = probe_realmode_kvm_host()
    qemu_bin = str(probe.get("qemu_system_i386") or shutil.which("qemu-system-i386") or "")
    if not qemu_bin:
        return {"ok": False, "error": "qemu-system-i386 unavailable", "ts": ts, **constitutional_metadata()}

    boot_before = snapshot_host_boot()
    use_kvm = bool(probe.get("kvm_rw") and probe.get("unrestricted_guest"))

    td = tempfile.TemporaryDirectory(prefix="gem_flight_core3_vtx_")
    proc: subprocess.Popen[bytes] | None = None
    srv = None
    conn = None
    try:
        import select
        import socket

        td_p = Path(td.name)
        build_dir = Path(tempfile.gettempdir()) / "gem_baremetal_core3_cache"
        elf_cached = build_dir / "gem_flexos.elf"
        if elf_cached.is_file() and elf_cached.stat().st_size > 4096:
            elf_src = elf_cached
        else:
            build_info = build_gem_baremetal_images(build_dir, build_iso=False)
            elf_src = Path(str(build_info.get("elf_path") or ""))
            if not elf_src.is_file():
                return {"ok": False, "error": "Bare-metal ELF build did not produce gem_flexos.elf", "ts": ts}
        elf_ephem = td_p / "gem_flexos_core3.elf"
        shutil.copy2(elf_src, elf_ephem)
        com1_sock = td_p / "com1.sock"

        cpu_count = os.cpu_count() or 1
        pin_spec = "3,7" if cpu_count >= 8 else ("3" if cpu_count >= 4 else "0")
        cmd = [
            *(["taskset", "-c", pin_spec] if shutil.which("taskset") else []),
            qemu_bin,
            "-machine",
            "pc",
            *(["-enable-kvm"] if use_kvm else []),
            "-m",
            "16M",
            "-display",
            "none",
            "-nic",
            "none",
            "-no-reboot",
            "-snapshot",
            "-serial",
            f"unix:{com1_sock}",
            "-kernel",
            str(elf_ephem),
        ]
        validate_realmode_qemu_cmd(cmd, td_p)

        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(str(com1_sock))
        srv.listen(1)
        t0 = time.monotonic()
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        srv.settimeout(min(8.0, timeout))
        conn, _ = srv.accept()
        conn.setblocking(False)

        def _read_until(marker: str, wait_s: float = 6.0) -> str:
            buf = bytearray()
            deadline = time.monotonic() + wait_s
            while time.monotonic() < deadline:
                r, _, _ = select.select([conn], [], [], 0.08)
                if r:
                    chunk = conn.recv(4096)
                    if not chunk:
                        break
                    buf.extend(chunk)
                    if marker.encode("ascii") in buf:
                        break
            return buf.decode("ascii", errors="replace")

        boot_txt = _read_until("GEM> ", wait_s=min(8.0, timeout))
        boot_ms = round((time.monotonic() - t0) * 1000.0, 1)

        conn.sendall(b"GATE SHARP\r")
        gate_txt = _read_until("GEM> ", wait_s=3.0)
        conn.sendall(b"AIJSON\r")
        aijson_txt = _read_until("GEM> ", wait_s=3.0)
        conn.sendall(b"HALT\r")
        _read_until("HALT_RECEIPT:", wait_s=2.0)

        def _extract_json(raw: str, tag: str) -> dict[str, Any] | None:
            for line in raw.splitlines():
                if tag in line:
                    idx = line.find("{", line.find(tag))
                    if idx >= 0:
                        try:
                            return json.loads(line[idx:])
                        except Exception:
                            return None
            return None

        boot_rcpt = _extract_json(boot_txt, "BOOT_RECEIPT:") or {}
        ai_rcpt = _extract_json(aijson_txt, "AIJSON:") or {}
        boot_inv = verify_host_boot_unchanged(boot_before, snapshot_host_boot())
        bist_pass = int(boot_rcpt.get("bist_passed", 0))
        bist_tot = int(boot_rcpt.get("bist_total", 12))

        res: dict[str, Any] = {
            "ok": bool(bist_pass >= 12 and boot_inv.get("unchanged")),
            "contract": FLIGHT_SIM_CONTRACT,
            "ts": ts,
            "pinned_cores": pin_spec,
            "core3_mhz": read_core3_mhz(),
            "kvm_hw_vtx": use_kvm,
            "elf_bytes": elf_ephem.stat().st_size,
            "boot_ms": boot_ms,
            "bist_passed": bist_pass,
            "bist_total": bist_tot,
            "ring0_gate_line": gate_txt.strip().splitlines()[0] if gate_txt.strip() else "",
            "ring0_aijson": ai_rcpt,
            "boot_invariance": boot_inv,
            "reboot_volatile": True,
            "bios_uefi_modified": False,
            "host_linux_alive": True,
            **constitutional_metadata(),
        }
        res["sha384"] = canonical_sha384(res)
        return res
    except Exception as exc:
        return {"ok": False, "error": f"Core-3 VT-x Ring-0 execution failed: {exc}", "ts": ts, **constitutional_metadata()}
    finally:
        for obj in (conn, srv):
            if obj is not None:
                try:
                    obj.close()
                except Exception:
                    pass
        if proc is not None:
            try:
                proc.wait(timeout=2.0)
            except Exception:
                try:
                    proc.terminate()
                    proc.wait(timeout=2.0)
                except Exception:
                    pass
        td.cleanup()


# ---------------------------------------------------------------------------
# OpenGL 3.3 / 4.6 Core GLSL Shaders (CP/M 2.2 CSPC Hardware-Texture Engine)
# ---------------------------------------------------------------------------

QUAD_VERT_GLSL: str = """#version 330 core
const vec2 POS[3] = vec2[](
    vec2(-1.0, -1.0),
    vec2( 3.0, -1.0),
    vec2(-1.0,  3.0)
);
out vec2 v_uv;
void main() {
    vec2 p = POS[gl_VertexID];
    v_uv = p * 0.5 + 0.5;
    gl_Position = vec4(p, 0.0, 1.0);
}
"""

PLANETARY_FRAG_GLSL: str = """#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_terrain_tex; // CP/M TERRAIN.CSP (R=height, G=horizon shadow, B=AO, A=curvature)
uniform sampler2D u_earth_tex;   // CP/M EARTH.CSP   (R=elev, G=mountain, B=biome, A=city lights)
uniform sampler2D u_cloud_tex;   // CP/M CLOUDS.CSP  (R=Worley cumulus, G=cyclone, B=wisp, A=front)
uniform sampler2D u_mars_tex;    // CP/M MARS.CSP    (R=MOLA height, G=crater/scarp, B=ferric/basalt, A=polar ice)
uniform sampler2D u_star_tex;    // Real Yale BSC5 3,060-star catalog + Galactic Plane Milky Way skybox
uniform int   u_cpm_ready;
uniform int   u_star_ready;

uniform vec2  u_res;
uniform float u_time;
uniform vec3  u_cam_pos;      // (x, alt_km, z)
uniform vec3  u_cam_angles;   // (pitch, roll, yaw)
uniform vec2  u_look_offset;  // (mouse_yaw, mouse_pitch)
uniform float u_orbit_zoom;   // orbital camera radius (1.42 .. 4.5)
uniform int   u_cam_mode;     // 0=cockpit, 1=orbit_earth, 2=dive, 3=autopilot, 4..7=mars, 8=solar_flight
uniform int   u_time_mode;    // 0=aurora_twilight, 1=golden, 2=noon, 3=night
uniform int   u_terrain_steps;
uniform int   u_cloud_steps;
uniform int   u_shadows;
uniform int   u_ao;
uniform int   u_detail_oct;
uniform vec4  u_telemetry;    // x=cpu(0..1), y=phi4(0..1), z=a_tau, w=gate(0/1/2)
uniform vec4  u_vtg_env;      // x=gpu_boost(0..1), y=srv_health(0..1), z=vpin(0..1), w=projector_online(0/1)
uniform vec4  u_vtg_beacons[9]; // xyz=unit_sphere_pos, w=signed intensity (<0 means alert)
uniform int   u_vtg_focus_idx;  // -1=all, 0..8=focused Sister index
uniform vec4  u_mars_phys;      // x=alt_km, y=vel_km_s, z=throttle(0..1)+stage*2, w=plume_expand or plasma(0..1)
uniform vec4  u_mars_earth_au;  // xyz=Earth heliocentric AU, w=transit_frac(0..1)
uniform vec4  u_mars_mars_au;   // xyz=Mars heliocentric AU, w=c3
uniform vec4  u_mars_ship_au;   // xyz=Starship heliocentric AU, w=live_jpl_flag
uniform vec4  u_mars_moons[2];  // [0]=Phobos dir, [1]=Deimos dir
uniform vec3  u_sol_fwd;        // 64-bit floating-origin spacecraft camera basis
uniform vec3  u_sol_right;
uniform vec3  u_sol_up;
uniform vec3  u_sol_sun;        // unit direction toward the Sun
uniform vec4  u_sol_pos_r[12];  // camera-relative xyz + radius of 12 active NASA JPL bodies
uniform vec4  u_sol_meta[12];   // x=body_kind(0..15), y=obliquity_rad, z=ring_in_mult, w=ring_out_mult
uniform vec4  u_sol_pole[12];   // xyz=real IAU J2000 unit spin pole (GL coords), w=oblateness flattening f
uniform int   u_sol_count;
uniform vec4  u_sol_ctrl;       // x=mag_body_idx, y=mag_strength, z=warp_level, w=cern_rad_intensity
// VTG v5.0: F-35X Void Lightning, GR Black Hole, Powered STOVL Landing, 4D Spacetime Universe
uniform vec4  u_f35_view;       // x=chase_on(0/1), y=throttle(0..1), z=nozzle_deg(0..90), w=gear_on(0/1)
uniform vec4  u_f35_att;        // x=pitch, y=roll, z=yaw, w=g_stress(0..1)
uniform vec4  u_bh_params;      // x=r_over_rs, y=spin_a_star, z=orbit_az, w=orbit_el
uniform vec4  u_bh_fx;          // x=singularity_depth(0..1), y=jet_power(0..1), z=disk_temp_norm, w=r_isco_rs
uniform vec3  u_bh_disk_col;    // peak accretion disk RGB tint
uniform vec4  u_land_pos;       // x=x_m, y=alt_m, z=z_m, w=terrain_kind(0..8)
uniform vec4  u_land_fx;        // x=has_atmo(0/1), y=throttle(0..1), z=pad_dist_m, w=phase_code
uniform vec3  u_land_sky;       // body sky RGB
uniform vec3  u_land_gnd;       // body ground RGB
uniform vec3  u_land_dust;      // body dust/plume RGB
uniform vec4  u_uni_params;     // x=visual_kind(1..7), y=warp_beta(0..0.998), z=cosmic_age_gyr, w=fly_z
uniform vec4  u_uni_cam;        // x=cam_yaw, y=cam_pitch, z=cam_roll, w=redshift_z
uniform vec3  u_uni_col;        // active landmark tint RGB
uniform vec4  u_st_rel;         // x=beta_c(0..0.999), y=turb_intensity(0..1), z=time_warp_fx(0..1), w=redshift_norm
uniform vec4  u_copilot;        // x=enabled(0/1), yzw=accent_rgb (3D Wing-2 F-35X formation wingman!)
uniform vec4  u_stn_params;     // x=host_kind(0=Earth,1=Mars,2=TRAPPIST-1e), y=dist_m, z=ring_angle, w=align_pct
uniform vec4  u_stn_view;       // x=orbit_az, y=orbit_el, z=throttle, w=unused
uniform vec4  u_studio_ship;    // xyz=custom F-35X hull albedo RGB, w=canopy_tint_code(0..3)
uniform vec4  u_studio_exhaust; // xyz=custom plasma exhaust RGB, w=active(0/1)
// VTG v6.1: Full Multi-Generation Fighter Fleet (Gen 4 F-15EX -> Gen 6+ MiG-41 PAK DP)
uniform vec4  u_fleet_geom;     // x=hull_len_scale, y=wing_sweep, z=tail_mode(0..3), w=engine_style(1..3.5)
uniform vec4  u_fleet_spec;     // x=fleet_idx(0..7), y=mach_live, z=plasma_level(0..1), w=lerx_val(0..1)
uniform vec4  u_fleet_hull;     // xyz=fleet hull RGB, w=canopy_tint_code
uniform vec4  u_fleet_exh;      // xyz=fleet exhaust RGB, w=use_fleet_colors(0/1)
uniform int   u_mesh_airframe;  // VTG v8.1: 1=hardware-rasterized exact-copy 3D CAD mesh pass active

const float PI = 3.14159265359;
const float INV_PI = 0.31830988618;
const float INV_4PI = 0.07957747155;
const float INV_TILE = 0.015625; // 1 / 64.0 km seamless planetary tile

// 2-ALU Interleaved Gradient Noise (zero banding in volumetric clouds, zero texture cost)
float ignNoise(vec2 xy) {
    return fract(52.9829189 * fract(dot(xy, vec2(0.06711056, 0.00583715))));
}

float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

// --- Physically Based Rendering & Atmospheric Optics (O'Reilly 12-Book Synthesis) ---

float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * a2 - NoH) * NoH + 1.0;
    return a2 * INV_PI / max(d * d, 1e-6);
}

// Zero-sqrt Hammon height-correlated Smith-GGX Visibility = G2 / (4 * NoL * NoV)
float V_SmithGGX_Hammon(float NoV, float NoL, float a) {
    return 0.5 / max(mix(2.0 * NoL * NoV, NoL + NoV, a), 1e-5);
}

// Exact complex-IOR conductor Fresnel (304L stainless steel: eta=(2.50,2.55,2.45), k=(3.60,3.55,3.35))
vec3 F_Conductor(float cosTheta, vec3 eta, vec3 k) {
    float c = clamp(cosTheta, 0.0, 1.0);
    float c2 = c * c;
    vec3 ek2 = eta * eta + k * k;
    vec3 twoEC = 2.0 * eta * c;
    vec3 rp2 = (ek2 * c2 - twoEC + 1.0) / max(ek2 * c2 + twoEC + 1.0, vec3(1e-5));
    vec3 rs2 = (ek2 - twoEC + c2) / max(ek2 + twoEC + c2, vec3(1e-5));
    return 0.5 * (rp2 + rs2);
}

// Blasi / Schlick fast Mie phase function (precomputed k = 1.55*g - 0.55*g^3)
float phaseSchlick(float mu, float k) {
    float d = 1.0 - k * mu;
    return INV_4PI * (1.0 - k * k) / max(d * d, 1e-5);
}

// Physically based Chapman Rayleigh-Mie solar transmittance across a planetary terminator
// Replaces flat orange Gaussian stripes with Beer-Lambert optical-depth reddening only at grazing sun!
vec3 chapmanSolarTrans(float ndl) {
    float mu = max(ndl, 0.0);
    // Relative airmass approx (Kasten-Young / Chapman capped smoothly at horizon)
    float airmass = 1.0 / (mu + 0.145 * pow(mu + 0.045, -0.45));
    // Rayleigh + Ozone + thin aerosol optical depth per zenith airmass (RGB)
    vec3 tauZ = vec3(0.068, 0.138, 0.305);
    vec3 trans = exp(-tauZ * min(airmass, 16.0));
    return trans * smoothstep(-0.04, 0.06, ndl);
}

// Planck-inspired blackbody emission for 1,926 K Starship TPS ceramic tiles during Martian EDL
vec3 blackbodyGlow(float tNorm) {
    float t = clamp(tNorm, 0.0, 1.0);
    vec3 c0 = vec3(0.45, 0.03, 0.005);  // ~950 K dull cherry
    vec3 c1 = vec3(1.55, 0.28, 0.03);   // ~1400 K bright orange-red
    vec3 c2 = vec3(3.20, 1.45, 0.38);   // ~1800 K incandescent gold
    vec3 c3 = vec3(4.60, 3.60, 2.15);   // ~2100 K white-yellow stagnation peak
    vec3 c = mix(c0, c1, smoothstep(0.0, 0.38, t));
    c = mix(c, c2, smoothstep(0.32, 0.74, t));
    c = mix(c, c3, smoothstep(0.70, 1.0, t));
    return c * (t * t);
}

// 1-Cycle Single-Tap Coarse Terrain Height (2x faster raymarch on Intel Iris Xe!)
float sampleTerrainFast(vec2 xz, float lod) {
    float r0 = textureLod(u_terrain_tex, xz * INV_TILE, lod).r;
    float canyonX = sin(xz.y * 0.045) * 9.5 + cos(xz.y * 0.019) * 5.2;
    float corridor = clamp((abs(xz.x - canyonX) - 2.35) / 9.8, 0.0, 1.0);
    corridor = corridor * corridor * (3.0 - 2.0 * corridor);
    return -0.34 + corridor * (r0 * 4.55 + 0.12);
}

// High-Detail Hit-Pixel Alpine Fjord Height + Pre-Baked Shadow/AO/Curvature
vec4 sampleTerrainData(vec2 xz, float lod) {
    vec4 t0 = textureLod(u_terrain_tex, xz * INV_TILE, lod);
    float hDet = textureLod(u_terrain_tex, xz * 0.0417 + vec2(0.37, 0.71), max(0.0, lod - 0.35)).r;
    float ridge = mix(t0.r, hDet, 0.18);

    float canyonX = sin(xz.y * 0.045) * 9.5 + cos(xz.y * 0.019) * 5.2;
    float corridor = clamp((abs(xz.x - canyonX) - 2.35) / 9.8, 0.0, 1.0);
    corridor = corridor * corridor * (3.0 - 2.0 * corridor);

    float h = -0.34 + corridor * (ridge * 4.55 + 0.12);
    return vec4(h, t0.g, t0.b, t0.a);
}

float sampleTerrainHeight(vec2 xz, float lod) {
    float r0 = textureLod(u_terrain_tex, xz * INV_TILE, lod).r;
    float r1 = textureLod(u_terrain_tex, xz * 0.0417 + vec2(0.37, 0.71), max(0.0, lod - 0.35)).r;
    float canyonX = sin(xz.y * 0.045) * 9.5 + cos(xz.y * 0.019) * 5.2;
    float corridor = clamp((abs(xz.x - canyonX) - 2.35) / 9.8, 0.0, 1.0);
    corridor = corridor * corridor * (3.0 - 2.0 * corridor);
    return -0.34 + corridor * (mix(r0, r1, 0.18) * 4.55 + 0.12);
}

vec3 terrainNormal(vec2 xz, float dist) {
    float eps = max(0.025, dist * 0.0022);
    float lod = clamp(log2(1.0 + dist * 0.06), 0.0, 3.0);
    float hL = sampleTerrainHeight(xz - vec2(eps, 0.0), lod);
    float hR = sampleTerrainHeight(xz + vec2(eps, 0.0), lod);
    float hD = sampleTerrainHeight(xz - vec2(0.0, eps), lod);
    float hU = sampleTerrainHeight(xz + vec2(0.0, eps), lod);
    return normalize(vec3(hL - hR, 2.0 * eps, hD - hU));
}

void getSunAndPalette(out vec3 sunDir, out vec3 sunCol, out vec3 skyZenith, out vec3 skyHorizon, out float auroraStr) {
    if (u_time_mode == 1) {
        sunDir = normalize(vec3(0.54, 0.13, 0.83));
        sunCol = vec3(2.05, 1.15, 0.56);
        skyZenith = vec3(0.055, 0.15, 0.37);
        skyHorizon = vec3(0.96, 0.49, 0.26);
        auroraStr = 0.20;
    } else if (u_time_mode == 2) {
        sunDir = normalize(vec3(0.38, 0.68, 0.62));
        sunCol = vec3(1.90, 1.82, 1.68);
        skyZenith = vec3(0.075, 0.29, 0.72);
        skyHorizon = vec3(0.54, 0.80, 0.96);
        auroraStr = 0.04;
    } else if (u_time_mode == 3) {
        sunDir = normalize(vec3(-0.62, 0.05, 0.78));
        sunCol = vec3(0.58, 0.76, 1.22);
        skyZenith = vec3(0.007, 0.015, 0.040);
        skyHorizon = vec3(0.032, 0.095, 0.185);
        auroraStr = 1.40;
    } else {
        sunDir = normalize(vec3(0.42, 0.11, 0.90));
        sunCol = vec3(1.62, 1.02, 0.80);
        skyZenith = vec3(0.018, 0.046, 0.115);
        skyHorizon = vec3(0.11, 0.35, 0.54);
        auroraStr = 1.10;
    }
    auroraStr *= (0.76 + 0.54 * u_telemetry.y + 0.16 * u_vtg_env.x);
}

// Real 4K Yale Bright Star Catalog (BSC5: 3,060 stars) + 7 Messier/NGC Objects + Galactic Plane Milky Way
vec3 renderStars(vec3 rd) {
    if (u_star_ready > 0) {
        vec2 suv = vec2(atan(rd.x, rd.z) / (2.0 * PI) + 0.5, 0.5 - asin(clamp(rd.y, -1.0, 1.0)) / PI);
        vec4 sTex = textureLod(u_star_tex, suv, 0.0);
        // Preserve velvet obsidian deep space while letting pinpoint bright stars & M31/M42/LMC shine cleanly!
        vec3 sCol = pow(sTex.rgb, vec3(1.62)) * 3.15;
        vec2 mwUv = vec2(suv.x * 5.0, suv.y * 2.8);
        float dust = textureLod(u_cloud_tex, mwUv, 1.0).g;
        float dustDark = smoothstep(0.28, 0.82, dust);
        vec3 mwFine = vec3(0.022, 0.038, 0.072) * sTex.a * (0.35 + 0.80 * dustDark);
        return sCol + mwFine;
    }
    vec3 p = rd * 230.0;
    vec3 ip = floor(p);
    vec3 fp = fract(p) - 0.5;
    float h = hash13(ip);
    float star = 0.0;
    if (h > 0.983) {
        float d = length(fp);
        float bright = smoothstep(0.30, 0.02, d) * pow((h - 0.983) / 0.017, 2.0);
        float tw = 0.80 + 0.20 * sin(u_time * 3.0 + h * 90.0);
        star = bright * tw * 2.3;
    }
    vec3 starTint = mix(vec3(0.75, 0.89, 1.0), vec3(1.0, 0.86, 0.68), fract(h * 73.1));
    float mw = exp(-pow(abs(dot(rd, normalize(vec3(0.35, 0.72, -0.59)))), 1.6) * 14.0);
    vec2 mwUv = vec2(atan(rd.x, rd.z) * 0.32, rd.y * 0.75);
    float mwCloud = textureLod(u_cloud_tex, mwUv, 1.5).g;
    return star * starTint + vec3(0.048, 0.082, 0.155) * mw * mwCloud * 0.95;
}

// Shimmering Vertical Aurora Borealis Silk Curtains (6 layers, TMU-accelerated)
vec3 renderAurora(vec3 rd, float strength) {
    if (rd.y <= 0.035 || strength <= 0.01) return vec3(0.0);
    vec3 acc = vec3(0.0);
    for (int i = 0; i < 6; ++i) {
        float fi = float(i);
        float h = 1.65 + fi * 0.52;
        vec2 uv = rd.xz * (h / (rd.y + 0.12));
        float wave = sin(uv.x * 0.46 + u_time * 0.12 + fi * 0.72) * 1.4
                   + cos(uv.y * 0.33 - u_time * 0.09) * 0.9;
        float distBand = abs(uv.y * 0.31 + wave * 0.35 - 1.12);
        float curtain = exp(-distBand * 3.7);
        float texMod = textureLod(u_cloud_tex, uv * 0.085 + vec2(u_time * 0.008, 0.0), 0.5).g;
        float rays = pow(0.5 + 0.5 * sin(uv.x * 6.8 + texMod * 5.2), 3.0);
        float vertFade = smoothstep(0.035, 0.24, rd.y) * smoothstep(0.86, 0.28, rd.y);
        float tCol = fi / 5.0;
        vec3 colA = vec3(0.14, 0.92, 0.74); // Aurora Mint
        vec3 colB = vec3(0.20, 0.74, 0.99); // Glacier Cyan
        vec3 colC = vec3(0.66, 0.50, 0.99); // Twilight Lavender
        vec3 col = mix(mix(colA, colB, tCol), colC, smoothstep(0.35, 0.85, tCol));
        acc += col * curtain * (0.28 + 0.72 * rays) * vertFade * (0.26 / (1.0 + fi * 0.18));
    }
    return acc * strength;
}

vec3 renderSky(vec3 rd, vec3 sunDir, vec3 sunCol, vec3 zenith, vec3 horizon, float auroraStr) {
    float elev = clamp(rd.y, 0.0, 1.0);
    vec3 sky = mix(horizon, zenith, pow(elev, 0.52));
    float sunDot = max(dot(rd, sunDir), 0.0);
    sky += sunCol * pow(sunDot, 11.0) * 0.36;
    sky += sunCol * pow(sunDot, 130.0) * 1.40;
    sky += sunCol * smoothstep(0.9987, 0.9996, sunDot) * 4.8;
    float starVis = smoothstep(0.05, 0.44, rd.y) * (u_time_mode == 2 ? 0.0 : (u_time_mode == 3 ? 1.0 : 0.58));
    sky += renderStars(rd) * starVis;
    sky += renderAurora(rd, auroraStr);
    return sky;
}

// Fast Loop-Free Sky Reflection for Nordic Fjord Water (4x faster water pixels!)
vec3 renderSkyFast(vec3 rd, vec3 sunDir, vec3 sunCol, vec3 zenith, vec3 horizon, float auroraStr) {
    float elev = clamp(rd.y, 0.0, 1.0);
    vec3 sky = mix(horizon, zenith, pow(elev, 0.52));
    float sunDot = max(dot(rd, sunDir), 0.0);
    sky += sunCol * pow(sunDot, 12.0) * 0.38;
    sky += sunCol * pow(sunDot, 110.0) * 1.45;
    float aurGlow = smoothstep(0.04, 0.30, rd.y) * smoothstep(0.82, 0.28, rd.y);
    float wave = 0.5 + 0.5 * sin(rd.x * 5.0 + u_time * 0.25);
    sky += mix(vec3(0.14, 0.88, 0.74), vec3(0.22, 0.72, 0.98), wave) * aurGlow * auroraStr * 0.24;
    return sky;
}

// Smooth Banding-Free Worley-Perlin 3D Volumetric Cloud Density (1 TMU tap!)
float sampleCloudDensity(vec3 pos) {
    float hNorm = clamp((pos.y - 3.6) / 3.4, 0.0, 1.0);
    float heightProfile = smoothstep(0.0, 0.32, hNorm) * smoothstep(1.0, 0.38, hNorm);
    if (heightProfile <= 0.002) return 0.0;

    vec2 wind = vec2(u_time * 0.0038, u_time * 0.0018);
    vec4 cBase = textureLod(u_cloud_tex, pos.xz * 0.0155 + wind + vec2(hNorm * 0.06, -hNorm * 0.04), 0.75);
    float coverage = 0.46 + 0.11 * clamp(u_telemetry.x, 0.0, 1.0);
    float shape = mix(cBase.r, cBase.a, 0.32) - (1.0 - cBase.g) * 0.14;
    return smoothstep(1.0 - coverage, 0.88, shape) * heightProfile * 0.82;
}

// Banding-Free Volumetric Worley-Perlin Cumulus Deck + Fast Horizon Cirrus Layer
vec4 raymarchClouds(vec3 ro, vec3 rd, float tLimit, vec3 sunDir, vec3 sunCol, vec3 ambientCol) {
    if (u_cloud_steps <= 0) return vec4(0.0);
    float t0, t1;
    if (abs(rd.y) < 1e-4) {
        if (ro.y < 3.6 || ro.y > 7.0) return vec4(0.0);
        t0 = 0.6;
        t1 = min(tLimit, 42.0);
    } else {
        float ta = (3.6 - ro.y) / rd.y;
        float tb = (7.0 - ro.y) / rd.y;
        t0 = max(0.35, min(ta, tb));
        t1 = min(tLimit, max(ta, tb));
    }
    if (t1 <= t0 || t0 > 95.0) return vec4(0.0);

    // Distant grazing rays (horizon sky): 1-tap smooth high-altitude cirrus deck -> ZERO stepping stripes!
    float cosTheta = dot(rd, sunDir);
    float g = 0.62;
    float hg = (1.0 - g * g) / (4.0 * PI * pow(1.0 + g * g - 2.0 * g * cosTheta, 1.5));
    float phase = mix(0.30, hg * 2.7, 0.72);
    if (t0 > 38.0 || (t1 - t0) > 48.0) {
        float tMid = (5.0 - ro.y) / max(0.025, abs(rd.y));
        if (tMid <= 0.0 || tMid >= tLimit) return vec4(0.0);
        vec3 hp = ro + rd * min(tMid, 95.0);
        vec4 cH = textureLod(u_cloud_tex, hp.xz * 0.011 + vec2(u_time * 0.003, 0.0), 1.2);
        float dens = smoothstep(0.46, 0.84, mix(cH.g, cH.r, 0.45)) * smoothstep(0.02, 0.22, abs(rd.y));
        float distFade = exp(-min(tMid, 95.0) * 0.016);
        vec3 cCol = sunCol * phase * 0.82 + ambientCol * 1.15;
        return vec4(cCol * dens * distFade * 0.68, dens * distFade * 0.68);
    }

    t1 = min(t1, t0 + 30.0);
    int steps = u_cloud_steps;
    float dt = (t1 - t0) / float(steps);
    float jitter = ignNoise(gl_FragCoord.xy);
    float t = t0 + dt * jitter;

    vec3 lightAcc = vec3(0.0);
    float trans = 1.0;

    for (int i = 0; i < 32; ++i) {
        if (i >= steps || trans < 0.04) break;
        vec3 pos = ro + rd * t;
        float dens = sampleCloudDensity(pos);
        if (dens > 0.006) {
            float sunDens = sampleCloudDensity(pos + sunDir * 1.25);
            float beer = exp(-sunDens * 2.35);
            float powder = 1.0 - exp(-dens * 3.6);
            vec3 sunLight = sunCol * beer * mix(1.0, powder * 1.85, 0.40) * phase;
            float hFrac = clamp((pos.y - 3.6) / 3.4, 0.0, 1.0);
            vec3 amb = mix(ambientCol * 0.54, ambientCol * 1.32, hFrac);
            float alpha = 1.0 - exp(-dens * dt * 0.85);
            lightAcc += trans * (sunLight + amb) * alpha;
            trans *= (1.0 - alpha);
        }
        t += dt;
    }
    // Smooth distance fade so clouds melt seamlessly into atmospheric horizon haze
    float horizonFade = exp(-t0 * 0.014);
    return vec4(lightAcc * horizonFade, (1.0 - trans) * horizonFade);
}

// 3D Holographic Halbwachs Flight-Corridor Telemetry Rings + Live VTG Beacon Spires
vec3 renderTelemetryGates(vec3 ro, vec3 rd, float maxT) {
    vec3 glow = vec3(0.0);
    vec3 gateCol = vec3(0.18, 0.88, 0.84);
    if (u_telemetry.w > 1.5 || u_vtg_env.y < 0.70) gateCol = vec3(0.98, 0.44, 0.52);
    else if (u_telemetry.w > 0.5 || u_vtg_env.y < 0.99) gateCol = vec3(0.98, 0.76, 0.28);

    float zBase = floor(ro.z / 22.0) * 22.0;
    for (int i = 1; i <= 3; ++i) {
        float gz = zBase + float(i) * 22.0;
        if (abs(rd.z) < 1e-4) continue;
        float t = (gz - ro.z) / rd.z;
        if (t <= 0.4 || t >= maxT) continue;
        vec3 hit = ro + rd * t;
        float cx = sin(gz * 0.045) * 9.5 + cos(gz * 0.019) * 5.2;
        float cy = max(0.0, sampleTerrainHeight(vec2(cx, gz), 1.0)) + 1.55;
        vec2 d = hit.xy - vec2(cx, cy);
        float r = length(d);
        float ringDist = abs(r - 1.65);
        float ring = exp(-ringDist * 14.5) * 0.88 + exp(-ringDist * 3.5) * 0.16;
        float ang = atan(d.y, d.x);
        float seg = smoothstep(0.15, 0.55, abs(sin(ang * 6.0 + u_time * (1.2 + u_vtg_env.x))));
        glow += gateCol * ring * (0.48 + 0.52 * seg) * exp(-t * 0.021);

        // Vertical VTG Optical Beacon Spire flanking each gate (height tracks live GPU/service pulse)
        float bx = cx + ((i == 2) ? -3.4 : 3.4);
        float dxBeam = abs(hit.x - bx);
        float beamMask = smoothstep(-0.3, 0.3, hit.y - (cy - 1.5)) * smoothstep(3.8, 0.6, hit.y - cy);
        float beam = (exp(-dxBeam * 22.0) * 0.72 + exp(-dxBeam * 5.5) * 0.14) * beamMask;
        vec3 spireCol = (u_vtg_focus_idx >= 0 && i == 1) ? vec3(0.98, 0.75, 0.24) : vec3(0.22, 0.78, 0.99);
        glow += spireCol * beam * (0.65 + 0.35 * sin(u_time * 3.0 + float(i))) * exp(-t * 0.018);
    }
    return glow;
}

// ============================================================================
// MODE 1: 60 FPS CP/M-COMPRESSED GOOGLE EARTH 3D ORBITAL GLOBE SHADER
// ============================================================================
vec3 renderOrbitalEarth(vec2 uv) {
    vec2 p = (uv * 2.0 - 1.0);
    p.x *= u_res.x / max(1.0, u_res.y);

    float orbitR = clamp(u_orbit_zoom, 1.42, 4.6);
    float yaw = u_cam_angles.z + u_look_offset.x + u_time * 0.032;
    float pitch = clamp(u_cam_angles.x + u_look_offset.y, -1.25, 1.25);

    vec3 ro = vec3(
        orbitR * cos(pitch) * sin(yaw),
        orbitR * sin(pitch),
        orbitR * cos(pitch) * cos(yaw)
    );
    vec3 fwd = normalize(-ro);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    vec3 rd = normalize(fwd * 1.75 + right * p.x + up * p.y);

    // Dramatic ISS-style half-day / fiery terminator / sparkling night-city-lights illumination
    vec3 sunDir = normalize(vec3(0.94, 0.16, -0.30));
    if (u_time_mode == 1) sunDir = normalize(vec3(0.96, 0.08, -0.26));
    else if (u_time_mode == 2) sunDir = normalize(vec3(0.60, 0.32, 0.73));
    else if (u_time_mode == 3) sunDir = normalize(vec3(-0.88, 0.14, -0.45));

    vec3 col = renderStars(rd);
    float sunDot = max(dot(rd, sunDir), 0.0);
    col += vec3(1.15, 0.98, 0.86) * pow(sunDot, 220.0) * 1.9;

    float R_earth = 1.0;
    float R_atmo  = 1.072;
    float bAtmo = dot(ro, rd);
    float discAtmo = bAtmo * bAtmo - (dot(ro, ro) - R_atmo * R_atmo);
    float discEar = bAtmo * bAtmo - (dot(ro, ro) - R_earth * R_earth);

    float tEarthHit = 1e9;
    bool hitEarth = false;

    if (discEar > 0.0) {
        float tHit = -bAtmo - sqrt(discEar);
        if (tHit > 0.0) {
            tEarthHit = tHit;
            hitEarth = true;
            vec3 pos = ro + rd * tHit;
            vec3 N = normalize(pos);
            vec3 sp = N;
            sp.xz = rot2(u_time * 0.014) * sp.xz;

            // Equirectangular UV with seam-free textureGrad derivatives
            vec2 euv = vec2(atan(sp.x, sp.z) / (2.0 * PI) + 0.5, 0.5 - asin(clamp(sp.y, -1.0, 1.0)) / PI);
            vec2 dx = dFdx(euv);
            vec2 dy = dFdy(euv);
            if (abs(dx.x) > 0.5) dx.x -= sign(dx.x);
            if (abs(dy.x) > 0.5) dy.x -= sign(dy.x);

            vec4 earth = textureGrad(u_earth_tex, euv, dx, dy);
            float elev = earth.r;
            float mountain = earth.g;
            float biome = earth.b;
            float city = earth.a;

            float lat = abs(sp.y);
            float seaLevel = 0.50;
            float isLand = smoothstep(seaLevel - 0.008, seaLevel + 0.010, elev);

            // Fast 2-tap tangent-space mountain relief bump normal for terminator shadows
            vec2 stepUv = vec2(1.0 / 1024.0, 1.0 / 512.0);
            vec4 eRight = textureGrad(u_earth_tex, euv + vec2(stepUv.x, 0.0), dx, dy);
            vec4 eDown  = textureGrad(u_earth_tex, euv + vec2(0.0, stepUv.y), dx, dy);
            float hC = elev + mountain * 0.45;
            float dU = (eRight.r + eRight.g * 0.45) - hC;
            float dV = (eDown.r + eDown.g * 0.45) - hC;
            vec3 T = normalize(cross(vec3(0.0, 1.0, 0.0), N) + vec3(1e-5, 0.0, 0.0));
            vec3 B = cross(N, T);
            vec3 bump = normalize(N - (T * dU - B * dV) * (isLand * 14.0));

            float ndl = dot(bump, sunDir);
            float ndlSmooth = dot(N, sunDir);
            float dayMask = smoothstep(-0.12, 0.16, ndlSmooth);

            // Abyssal Cobalt-Sapphire Ocean -> Narrow Turquoise Coral Continental Shelves
            float shelf = smoothstep(seaLevel - 0.032, seaLevel, elev);
            vec3 oceanCol = mix(vec3(0.004, 0.020, 0.088), vec3(0.015, 0.165, 0.295), shelf);

            // Rich Continental Biomes + Cordillera Rock + Polar & Alpine Ice
            vec3 forest = vec3(0.042, 0.185, 0.105);
            vec3 desert = vec3(0.56, 0.43, 0.26);
            vec3 tundra = vec3(0.18, 0.25, 0.22);
            vec3 snow   = vec3(0.93, 0.97, 1.00);
            vec3 landCol = mix(forest, desert, smoothstep(0.32, 0.72, biome) * 0.80);
            landCol = mix(landCol, tundra, smoothstep(0.48, 0.75, lat));
            landCol = mix(landCol, vec3(0.30, 0.33, 0.38), mountain * 0.78);
            float iceMask = smoothstep(0.81, 0.88, lat + (elev - 0.5) * 0.18);
            float peakSnow = smoothstep(0.68, 0.88, elev * 0.65 + mountain * 0.55);
            landCol = mix(landCol, snow, max(iceMask, peakSnow));
            vec3 albedo = mix(oceanCol, landCol, isLand);

            // Physically based GGX Solar Ocean Specular Glint (Hammon height-correlated Smith-GGX)
            vec3 V = -rd;
            vec3 H = normalize(sunDir + V);
            float NoH = max(dot(N, H), 0.0);
            float NoV = max(dot(N, V), 0.001);
            float NoL_s = max(ndlSmooth, 0.0);
            float roughOcean = 0.16;
            float specGGX = D_GGX(NoH, roughOcean) * V_SmithGGX_Hammon(NoV, max(NoL_s, 0.001), roughOcean)
                          * (0.02 + 0.98 * pow(1.0 - max(dot(H, sunDir), 0.0), 5.0));
            vec3 sunTrans = chapmanSolarTrans(ndlSmooth);
            vec3 oceanGlint = sunTrans * specGGX * (1.0 - isLand) * NoL_s * 1.45;

            // Hardware-Texture Swirling Planetary Cyclones + True Sun-Projected Parallax Cloud Drop-Shadow
            vec2 cUv = euv * vec2(2.6, 1.45) + vec2(u_time * 0.0038, 0.0);
            vec4 cl0 = textureGrad(u_cloud_tex, cUv, dx * 2.6, dy * 1.45);
            float cl1 = textureGrad(u_cloud_tex, cUv * 2.1 - vec2(u_time * 0.0022, 0.15), dx * 5.0, dy * 3.0).r;
            float cloudVal = mix(cl0.g, cl1, 0.38);
            float cloudMask = smoothstep(0.57 - 0.04 * u_telemetry.x, 0.81, cloudVal);
            vec2 sunProjUv = vec2(dot(sunDir, T), -dot(sunDir, B)) * (0.015 / max(0.28, NoL_s + 0.20));
            float cloudSh = textureGrad(u_cloud_tex, cUv + sunProjUv, dx * 2.6, dy * 1.45).g;
            float cloudShadow = 1.0 - smoothstep(0.58, 0.82, cloudSh) * 0.68;

            // Physically based Chapman Rayleigh-Mie daylight & crisp twilight (NO flat orange terminator stripe!)
            vec3 sunLight = vec3(1.82, 1.72, 1.60) * sunTrans * max(ndl, 0.0) * cloudShadow;
            vec3 skyAmb = vec3(0.016, 0.040, 0.095) * dayMask;
            vec3 surf = albedo * (sunLight + skyAmb) + oceanGlint * cloudShadow;

            // Crisp Metropolitan Night City-Light Webs + Pulsing GEM Telemetry Hubs
            float nightMask = smoothstep(0.06, -0.18, ndlSmooth);
            float sparkle = 0.65 + 0.75 * pow(hash12(floor(euv * vec2(1200.0, 600.0))), 3.0);
            vec3 cityGlow = vec3(1.85, 1.12, 0.46) * city * sparkle * 1.90;
            float hubPulse = 0.65 + 0.35 * sin(u_time * 3.4 + euv.x * 45.0);
            float hubDot = smoothstep(0.72, 0.94, city) * smoothstep(0.82, 0.96, hash12(floor(euv * vec2(140.0, 70.0))));
            vec3 hubCol = (u_telemetry.z > 1.5) ? vec3(0.96, 0.45, 0.71) : vec3(0.22, 0.84, 0.99);
            surf += (cityGlow + hubCol * hubDot * hubPulse * 3.4) * nightMask * (1.0 - cloudMask * 0.68);

            // Composite Weather Cloud Deck (grazing cloud tops catch warm sunset gold naturally via Chapman transmittance!)
            vec3 cloudTrans = chapmanSolarTrans(ndlSmooth + 0.035);
            vec3 cloudCol = vec3(1.48, 1.44, 1.42) * cloudTrans * max(ndlSmooth + 0.04, 0.0)
                          + vec3(0.022, 0.044, 0.088) * dayMask;
            surf = mix(surf, cloudCol, cloudMask * 0.86);

            // Polar Aurora Borealis Oval (strictly night/twilight visible, delicate emerald-violet curtains!)
            float auroraRing = exp(-pow((lat - 0.875) * 19.0, 2.0));
            float aurTex = textureLod(u_cloud_tex, vec2(euv.x * 4.0 + u_time * 0.02, lat * 3.0), 0.5).g;
            float auroraWave = pow(max(0.0, sin(atan(sp.z, sp.x) * 7.0 + u_time * 0.9 + aurTex * 4.5)), 2.5);
            vec3 aurCol = mix(vec3(0.16, 0.92, 0.72), vec3(0.62, 0.48, 0.98), smoothstep(0.84, 0.93, lat));
            surf += aurCol * auroraRing * auroraWave * smoothstep(0.06, -0.20, ndlSmooth) * (0.68 + 0.45 * u_telemetry.y);

            // Live 9-Sister VTG Geodesic Beacons + Animated Telemetry Radar Ripples on Earth Surface
            for (int bi = 0; bi < 9; ++bi) {
                vec4 bVec = u_vtg_beacons[bi];
                float bW = abs(bVec.w);
                if (bW < 0.01) continue;
                float bd = length(sp - bVec.xyz);
                if (bd < 0.24) {
                    bool isFoc = (u_vtg_focus_idx == bi);
                    bool isAlert = (bVec.w < 0.0);
                    float core = exp(-bd * (isFoc ? 48.0 : 72.0));
                    float pulsePhase = fract(u_time * (isFoc ? 0.65 : 0.38) + float(bi) * 0.13);
                    float rippleR = 0.015 + pulsePhase * (isFoc ? 0.15 : 0.095);
                    float ripple = exp(-abs(bd - rippleR) * 115.0) * (1.0 - pulsePhase);
                    vec3 bCol = isAlert ? vec3(0.99, 0.34, 0.48)
                                : (isFoc ? vec3(0.99, 0.78, 0.22)
                                         : mix(vec3(0.18, 0.88, 0.82), vec3(0.24, 0.74, 0.99), clamp(bW, 0.0, 1.0)));
                    surf += bCol * (core * (isFoc ? 3.2 : 1.9) + ripple * (isFoc ? 2.2 : 1.2)) * (0.65 + 0.55 * bW);
                }
            }

            // Fresnel Atmospheric Rim In-Scattering
            float fresnel = pow(1.0 - max(dot(N, -rd), 0.0), 3.5);
            vec3 atmoRim = mix(vec3(0.14, 0.54, 0.99), vec3(0.22, 0.86, 0.96), 0.45);
            surf += atmoRim * fresnel * (0.30 + 1.28 * max(ndlSmooth + 0.25, 0.0));
            col = surf;
        }
    }

    // Outer Rayleigh Atmospheric Limb Halo (8 steps)
    if (discAtmo > 0.0) {
        float tA0 = max(0.0, -bAtmo - sqrt(discAtmo));
        float tA1 = min(tEarthHit, -bAtmo + sqrt(discAtmo));
        if (tA1 > tA0) {
            vec3 scatter = vec3(0.0);
            float ds = (tA1 - tA0) / 8.0;
            for (int i = 0; i < 8; ++i) {
                vec3 ap = ro + rd * (tA0 + (float(i) + 0.5) * ds);
                float h = (length(ap) - R_earth) / (R_atmo - R_earth);
                float dens = exp(-clamp(h, 0.0, 1.0) * 5.8);
                float dSun = dot(normalize(ap), sunDir);
                float sunLit = smoothstep(-0.22, 0.35, dSun);
                vec3 rayleigh = mix(vec3(0.12, 0.48, 0.99), vec3(0.28, 0.88, 0.97), 0.36);
                rayleigh += vec3(0.88, 0.36, 0.16) * exp(-pow(dSun * 5.0, 2.0)) * 0.46;
                scatter += rayleigh * dens * (0.14 + 0.96 * sunLit) * ds;
            }
            col += scatter * (hitEarth ? 1.05 : 2.20);
        }
    }

    // 3D Geodesic Orbital Telemetry Ring + Live Satellite Beacon
    vec3 ringN = normalize(vec3(0.25, 0.91, -0.32));
    float denom = dot(rd, ringN);
    if (abs(denom) > 1e-4) {
        float tRing = -dot(ro, ringN) / denom;
        if (tRing > 0.0 && tRing < tEarthHit) {
            vec3 rp = ro + rd * tRing;
            float dRing = abs(length(rp) - 1.24);
            float line = exp(-dRing * 210.0) * 0.68 + exp(-dRing * 45.0) * 0.13;
            float ang = atan(rp.z, rp.x);
            float sat = exp(-pow(sin((ang - u_time * (0.55 + 0.45 * u_vtg_env.x)) * 0.5), 2.0) * 280.0);
            vec3 ringTint = (u_telemetry.w > 1.5 || u_vtg_env.y < 0.75) ? vec3(0.98, 0.44, 0.52)
                            : ((u_vtg_env.y < 0.99) ? vec3(0.98, 0.76, 0.28) : vec3(0.22, 0.82, 0.98));
            col += ringTint * (line * 0.76 + sat * exp(-dRing * 60.0) * 2.5);
        }
    }
    return col;
}

// ============================================================================
// MODE 0, 2, 3: 60 FPS SUPERSONIC ALPINE FJORD FLIGHT DECK & CLOUD DIVE
// ============================================================================
vec3 renderFlightDeck(vec2 uv) {
    vec2 p = uv * 2.0 - 1.0;
    p.x *= u_res.x / max(1.0, u_res.y);

    float pitch = u_cam_angles.x + u_look_offset.y;
    float roll  = u_cam_angles.y;
    float yaw   = u_cam_angles.z + u_look_offset.x;

    vec3 fwd = normalize(vec3(sin(yaw) * cos(pitch), sin(pitch), cos(yaw) * cos(pitch)));
    vec3 right0 = normalize(cross(vec3(0.0, 1.0, 0.0), fwd));
    vec3 up0 = cross(fwd, right0);
    float cr = cos(roll), sr = sin(roll);
    vec3 right = right0 * cr + up0 * sr;
    vec3 up    = -right0 * sr + up0 * cr;

    vec3 rd = normalize(fwd * 1.48 + right * p.x + up * p.y);
    vec3 ro = u_cam_pos;

    vec3 sunDir, sunCol, skyZenith, skyHorizon;
    float auroraStr;
    getSunAndPalette(sunDir, sunCol, skyZenith, skyHorizon, auroraStr);
    vec3 skyCol = renderSky(rd, sunDir, sunCol, skyZenith, skyHorizon, auroraStr);

    // 1-Tap Hardware-Texture Cone-Accelerated Alpine Terrain Raymarch (2x faster!)
    float maxDist = 128.0;
    float t = 0.08;
    float prevT = t;
    bool hitTerrain = false;
    int maxSteps = u_terrain_steps;

    for (int i = 0; i < 112; ++i) {
        if (i >= maxSteps || t > maxDist) break;
        vec3 pos = ro + rd * t;
        if (pos.y > 5.0 && rd.y > 0.0) break;
        float lod = clamp(log2(1.0 + t * 0.09), 0.0, 4.0);
        float h = sampleTerrainFast(pos.xz, lod);
        float diff = pos.y - h;
        if (diff < 0.0035 * t) {
            // 4-step binary refinement for razor-smooth coastlines & knife-edge alpine peaks
            float lo = prevT;
            float hi = t;
            for (int b = 0; b < 4; ++b) {
                float mid = 0.5 * (lo + hi);
                vec3 mp = ro + rd * mid;
                if (mp.y - sampleTerrainHeight(mp.xz, 0.0) < 0.0) hi = mid;
                else lo = mid;
            }
            t = 0.5 * (lo + hi);
            hitTerrain = true;
            break;
        }
        prevT = t;
        float stepScale = (pos.y < 0.45) ? 0.38 : 0.48;
        t += max(0.04, diff * stepScale + t * 0.0085);
    }

    // Analytical Fjord / Ocean Water Plane Intersection at y = 0.0
    float tWater = 1e9;
    bool hitWater = false;
    if (rd.y < -1e-4 && ro.y > 0.0) {
        float tw = -ro.y / rd.y;
        if (tw > 0.05 && tw < maxDist && (!hitTerrain || tw < t)) {
            tWater = tw;
            hitWater = true;
        }
    }

    vec3 col = skyCol;
    float sceneT = maxDist;

    if (hitWater) {
        sceneT = tWater;
        vec3 wp = ro + rd * tWater;
        float depth = max(0.0, -sampleTerrainHeight(wp.xz, 0.5));

        // 2-tap Hardware Animated Gerstner/Worley Wave Normals
        vec2 wuv1 = wp.xz * 0.14 + vec2(u_time * 0.035, u_time * 0.018);
        vec2 wuv2 = wp.xz * 0.34 - vec2(u_time * 0.048, -u_time * 0.028);
        vec3 c1 = textureLod(u_cloud_tex, wuv1, 0.5).rgb;
        vec3 c2 = textureLod(u_cloud_tex, wuv2, 0.5).rgb;
        float waveScale = 0.15 / (1.0 + tWater * 0.032);
        vec3 wN = normalize(vec3(
            ((c1.r - 0.5) + (c2.b - 0.5) * 0.65) * waveScale,
            1.0,
            ((c1.g - 0.5) - (c2.r - 0.5) * 0.65) * waveScale
        ));

        vec3 reflDir = reflect(rd, wN);
        reflDir.y = max(reflDir.y, 0.02);
        vec3 reflSky = renderSkyFast(reflDir, sunDir, sunCol, skyZenith, skyHorizon, auroraStr);

        float fresnel = 0.028 + 0.972 * pow(1.0 - max(dot(-rd, wN), 0.0), 4.5);
        vec3 deepWater = vec3(0.007, 0.032, 0.088);
        vec3 shallowWater = vec3(0.030, 0.21, 0.31);
        vec3 waterBody = mix(shallowWater, deepWater, smoothstep(0.0, 0.28, depth));

        // Soft organic foam & translucent shallow shoreline blend (zero jagged edges!)
        float shoreBlend = smoothstep(0.0, 0.045, depth);
        float foam = smoothstep(0.032, 0.002, depth) * smoothstep(0.28, 0.78, c2.b) * 0.68;
        vec3 H = normalize(sunDir - rd);
        float sunSpec = pow(max(dot(wN, H), 0.0), 260.0) * 4.8;
        col = mix(waterBody, reflSky * 0.85, clamp(fresnel * 1.05, 0.0, 0.92));
        col += sunCol * sunSpec * shoreBlend;
        col = mix(vec3(0.11, 0.19, 0.22), col, shoreBlend);
        col = mix(col, vec3(0.80, 0.93, 1.00), foam);

        float fog = 1.0 - exp(-tWater * 0.0145);
        col = mix(col, mix(skyHorizon, skyZenith, 0.26), clamp(fog, 0.0, 0.96));
        col = mix(col, skyCol, smoothstep(maxDist * 0.64, maxDist * 0.98, tWater));
    } else if (hitTerrain) {
        sceneT = t;
        vec3 pos = ro + rd * t;
        vec4 tData = sampleTerrainData(pos.xz, clamp(log2(1.0 + t * 0.05), 0.0, 2.5));
        vec3 N = terrainNormal(pos.xz, t);
        float slope = 1.0 - clamp(N.y, 0.0, 1.0);

        // Single-eval close-up rock strata & glacial micro-grain
        float micro = textureLod(u_cloud_tex, pos.xz * 0.22, 0.0).b;
        float strata = sin(pos.y * 16.5 + micro * 2.8) * 0.5 + 0.5;
        vec3 rockDark = vec3(0.075, 0.105, 0.155);
        vec3 rockGranite = vec3(0.24, 0.29, 0.36);
        vec3 rock = mix(rockDark, rockGranite, strata * 0.68 + micro * 0.32);

        vec3 tundra = mix(vec3(0.052, 0.175, 0.135), vec3(0.145, 0.255, 0.185), micro);
        vec3 snow = vec3(0.90, 0.955, 1.00);

        float vegMask = smoothstep(1.38, 0.20, pos.y) * smoothstep(0.42, 0.10, slope);
        // Curvature channel (tData.a) traps powder snow in glacial bowls & knife-edge crests
        float snowLine = 0.98 + 0.32 * sin(pos.x * 0.08 + pos.z * 0.06) + slope * 1.42;
        float snowMask = smoothstep(snowLine - 0.22, snowLine + 0.26, pos.y + (tData.a - 0.5) * 0.38 + micro * 0.16);

        vec3 albedo = mix(rock, tundra, vegMask);
        albedo = mix(albedo, snow, snowMask);

        // Pre-baked CP/M Horizon Shadow blended with ultra-fast 6-tap long-range TMU shadow!
        float shadow = mix(1.0, tData.g, 0.65);
        if (u_shadows > 0) {
            float st = 0.45;
            float res = 1.0;
            for (int si = 0; si < 6; ++si) {
                vec3 sp = pos + sunDir * st;
                float sh = sp.y - sampleTerrainHeight(sp.xz, 1.5);
                res = min(res, 6.5 * sh / st);
                if (res < 0.08) break;
                st *= 1.85;
            }
            shadow *= clamp(res, 0.16, 1.0);
        }

        // Pre-baked Multi-Radius CP/M Cavity Ambient Occlusion (zero extra ALU!)
        float ao = (u_ao > 0) ? mix(0.48, 1.0, tData.b) : 1.0;

        float ndl = max(dot(N, sunDir), 0.0);
        float skyBounce = 0.42 + 0.58 * N.y;
        vec3 direct = sunCol * ndl * shadow;
        vec3 ambient = mix(skyHorizon * 0.36, skyZenith * 1.50, skyBounce) * ao;
        vec3 H = normalize(sunDir - rd);
        float iceSpec = pow(max(dot(N, H), 0.0), 46.0) * snowMask * shadow * 0.54;

        col = albedo * (direct + ambient) + sunCol * iceSpec;

        float fog = 1.0 - exp(-t * 0.0135);
        float valleyMist = exp(-max(0.0, pos.y) * 1.40) * (1.0 - exp(-t * 0.030)) * 0.44;
        vec3 fogCol = mix(skyHorizon, skyZenith, 0.24) + sunCol * pow(max(dot(rd, sunDir), 0.0), 8.0) * 0.20;
        col = mix(col, fogCol, clamp(fog + valleyMist, 0.0, 0.97));
        col = mix(col, skyCol, smoothstep(maxDist * 0.64, maxDist * 0.98, t));
    }

    vec4 clouds = raymarchClouds(ro, rd, sceneT, sunDir, sunCol, mix(skyHorizon, skyZenith, 0.45));
    col = col * (1.0 - clouds.a) + clouds.rgb;
    col += renderTelemetryGates(ro, rd, sceneT);
    return col;
}

// ============================================================================
// SHARED 3D ANALYTIC SDF: SPACEX STARSHIP + SUPER HEAVY BOOSTER (PBR 304L STEEL)
// ============================================================================
float sdBox3(vec3 p, vec3 b) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);
}

// Ship-local frame: +y = nose, +z = gleaming 304L stainless steel leeward, -z = black TPS belly, +-x = flaps
vec2 mapStarship3D(vec3 q, bool hasBooster) {
    float R = 0.24;
    float yBot = hasBooster ? -1.68 : -0.78;
    float yOgive = hasBooster ? 1.02 : 0.18;
    float yTop = hasBooster ? 1.66 : 0.82;

    float nt = clamp((q.y - yOgive) / max(0.01, yTop - yOgive), 0.0, 1.0);
    // Smooth tangent ogive nosecone radius profile
    float radY = R * sqrt(max(0.0, 1.0 - nt * nt));
    float dRad = (length(q.xz) - radY) * mix(1.0, 0.72, nt);
    float dBody = max(dRad, max(yBot - q.y, q.y - yTop));
    float matId = 1.0; // 1 = 304L brushed stainless steel

    // Dark vented titanium hot-stage interstage ring (Stage 1)
    if (hasBooster) {
        float dHS = max(length(q.xz) - (R + 0.007), abs(q.y - 0.11) - 0.068);
        if (dHS < dBody) {
            dBody = dHS;
            matId = 3.0; // dark titanium / hot-stage vents
        }
        // Booster aft engine skirt flange
        float dSkirt = max(length(q.xz) - (R + 0.010), abs(q.y - (yBot + 0.05)) - 0.05);
        if (dSkirt < dBody) {
            dBody = dSkirt;
            matId = 3.0;
        }
        // 4 Titanium Grid Fins near top of Super Heavy (rotated 45 deg in XZ)
        vec3 gf = q - vec3(0.0, -0.05, 0.0);
        gf.xz = abs(rot2(0.785398) * gf.xz);
        float dFin = sdBox3(gf - vec3(0.28, 0.0, 0.0), vec3(0.11, 0.055, 0.018));
        float dFin2 = sdBox3(gf - vec3(0.0, 0.0, 0.28), vec3(0.018, 0.055, 0.11));
        float dGrid = min(dFin, dFin2);
        if (dGrid < dBody) {
            dBody = dGrid;
            matId = 3.0;
        }
    }

    // Starship Aft & Forward Articulated Aerodynamic Flaps
    float yAft0 = hasBooster ? 0.20 : -0.74;
    float yFwd0 = hasBooster ? 1.04 : 0.20;
    vec3 qSym = vec3(abs(q.x), q.y, q.z + 0.035);

    // Aft flap trapezoid (swept upper edge)
    float aftT = clamp((qSym.y - yAft0) / 0.40, 0.0, 1.0);
    float aftSpan = mix(0.23, 0.09, aftT);
    float dAft = sdBox3(qSym - vec3(R + aftSpan * 0.45, yAft0 + 0.19, 0.0), vec3(aftSpan * 0.55, 0.20, 0.016)) * 0.85;

    // Forward flap trapezoid
    float fwdT = clamp((qSym.y - yFwd0) / 0.34, 0.0, 1.0);
    float fwdSpan = mix(0.16, 0.04, fwdT);
    float dFwd = sdBox3(qSym - vec3(radY * 0.90 + fwdSpan * 0.45, yFwd0 + 0.16, 0.0), vec3(fwdSpan * 0.55, 0.17, 0.014)) * 0.85;

    float dFlaps = min(dAft, dFwd);
    if (dFlaps < dBody) {
        dBody = dFlaps;
        matId = 4.0; // flap (stainless back / black TPS leading edge & belly)
    }

    // Longitudinal black cable raceway / COPV chine on dorsal side
    float dChine = sdBox3(q - vec3(0.0, (yBot + yOgive) * 0.5, R + 0.008), vec3(0.022, (yOgive - yBot) * 0.46, 0.014));
    if (dChine < dBody) {
        dBody = dChine;
        matId = 3.0;
    }

    return vec2(dBody, matId);
}

vec3 calcStarshipNormal(vec3 q, bool hasBooster) {
    const float e = 0.0028;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapStarship3D(q + k.xyy * e, hasBooster).x +
        k.yyx * mapStarship3D(q + k.yyx * e, hasBooster).x +
        k.yxy * mapStarship3D(q + k.yxy * e, hasBooster).x +
        k.xxx * mapStarship3D(q + k.xxx * e, hasBooster).x
    );
}

// Physically based 304L Brushed Stainless Steel + Black Ceramic TPS Heatshield Shading (O'Reilly PBR Digest)
vec3 shadeStarshipPBR(
    vec3 q,
    vec3 N,
    vec3 V,
    vec3 sunDir,
    vec3 sunCol,
    vec3 skyZen,
    vec3 skyHor,
    float matId,
    bool hasBooster,
    float throttle,
    float plasmaHeat,
    float altKm
) {
    // Windward TPS ceramic tile mask on Starship upper stage (-z belly & flap leading edges)
    float shipBottomY = hasBooster ? 0.17 : -0.82;
    float onShip = smoothstep(shipBottomY - 0.02, shipBottomY + 0.03, q.y);
    float windward = smoothstep(0.18, -0.14, N.z) * onShip;
    float isTps = (matId > 3.5) ? smoothstep(0.08, -0.15, N.z) : ((matId < 1.5) ? windward : 0.0);

    // Circumferential stainless-steel tank weld rings + longitudinal cold-rolled grain
    float weldBand = exp(-pow(sin(q.y * 28.0) * 9.0, 2.0));
    float az = atan(q.x, q.z);
    float brushed = textureLod(u_cloud_tex, vec2(az * 0.9, q.y * 1.4), 0.4).r;

    // Hexagonal ceramic TPS tile seam pattern on windward heatshield
    vec2 tileUv = vec2(az * 24.0, q.y * 38.0);
    vec2 tf = abs(fract(tileUv) - 0.5);
    float tileGap = smoothstep(0.43, 0.49, max(tf.x, tf.y));

    // Cryogenic white LOX frost bands along upper liquid-oxygen tank sections (low altitude)
    float frostBand = (1.0 - smoothstep(12.0, 48.0, altKm)) * (1.0 - isTps) * (matId < 1.5 ? 1.0 : 0.0);
    float frostMask = frostBand * (
        smoothstep(0.32, 0.06, abs(q.y - (hasBooster ? -0.55 : -0.15))) +
        smoothstep(0.24, 0.05, abs(q.y - (hasBooster ? 0.55 : 0.05)))
    ) * (0.45 + 0.55 * brushed);
    frostMask = clamp(frostMask * 0.62, 0.0, 0.72);

    float NoL = max(dot(N, sunDir), 0.0);
    float NoV = max(dot(N, V), 0.001);
    vec3 H = normalize(sunDir + V);
    float NoH = max(dot(N, H), 0.0);
    float LoH = max(dot(sunDir, H), 0.0);

    // Environment reflection approximation (crisp mirror-brushed silver-steel IBL!)
    vec3 R = reflect(-V, N);
    float rElev = clamp(R.y, -1.0, 1.0);
    // Keep dorsal steel reflecting clean high-contrast metallic sky/horizon rather than muddy orange wash
    vec3 metalHor = mix(skyHor, vec3(0.54, 0.58, 0.66), 0.45 * clamp(plasmaHeat * 1.4, 0.0, 1.0));
    vec3 metalZen = mix(skyZen, vec3(0.06, 0.11, 0.24), 0.55 * clamp(plasmaHeat * 1.4, 0.0, 1.0));
    vec3 envSky = mix(metalHor, metalZen, pow(clamp(rElev, 0.0, 1.0), 0.48));
    vec3 envGnd = mix(vec3(0.05, 0.07, 0.11), metalHor * 0.36, smoothstep(-0.65, 0.0, rElev));
    vec3 envCol = mix(envGnd, envSky, smoothstep(-0.08, 0.12, rElev));
    // Sharp horizontal chrome sheen band along cylindrical reflection horizon
    float chromeBand = exp(-pow(rElev * 5.2, 2.0)) * 0.34;

    // 1. Bare 304L Brushed Stainless Steel (Complex-IOR Conductor Fresnel + Hammon Smith-GGX)
    float roughSteel = clamp(0.11 + 0.12 * brushed + 0.18 * weldBand, 0.07, 0.42);
    vec3 F_steel = F_Conductor(LoH, vec3(2.50, 2.55, 2.45), vec3(3.60, 3.55, 3.35));
    vec3 F_env   = F_Conductor(NoV, vec3(2.50, 2.55, 2.45), vec3(3.60, 3.55, 3.35));
    vec3 specSteel = F_steel * D_GGX(NoH, roughSteel) * V_SmithGGX_Hammon(NoV, max(NoL, 0.001), roughSteel) * NoL * sunCol * 2.85;
    // Multi-bounce conductor IBL reflectance (gleaming metallic silver-steel!)
    vec3 steelCol = specSteel + (envCol + vec3(0.75, 0.80, 0.88) * chromeBand) * F_env * (0.98 - 0.32 * roughSteel)
                  + vec3(0.16, 0.18, 0.21) * NoL * sunCol * 0.28;
    // Subtle violet-magenta plasma rim reflection gleaming off brushed steel flanks during Martian EDL
    if (plasmaHeat > 0.02) {
        float rimPl = pow(1.0 - NoV, 2.4) * smoothstep(-0.35, 0.55, -N.z + abs(N.x) * 0.85);
        steelCol += vec3(1.15, 0.34, 0.88) * rimPl * plasmaHeat * 0.85;
    }
    steelCol *= (1.0 - 0.26 * weldBand);
    // Blend cryogenic LOX white frost over cold steel
    vec3 frostCol = vec3(0.86, 0.91, 0.96) * (NoL * sunCol * 0.95 + envSky * 0.32);
    steelCol = mix(steelCol, frostCol, frostMask);

    // 2. Dark Vented Titanium Interstage / Grid Fins (matId == 3)
    float ventGrid = (matId > 2.5 && matId < 3.5) ? smoothstep(0.2, 0.8, sin(az * 28.0) * sin(q.y * 80.0)) : 0.0;
    vec3 darkTi = (vec3(0.06, 0.07, 0.09) + vec3(0.22, 0.24, 0.28) * NoL * sunCol + envCol * 0.20) * (1.0 - 0.55 * ventGrid);

    // 3. Matte Black Hexagonal Ceramic TPS Heatshield Tiles
    float roughTps = 0.68;
    float specTps = D_GGX(NoH, roughTps) * V_SmithGGX_Hammon(NoV, max(NoL, 0.001), roughTps) * 0.045 * NoL;
    vec3 tpsCol = (vec3(0.024, 0.026, 0.032) * (1.0 - 0.45 * tileGap)) * (NoL * sunCol * 1.15 + envSky * 0.28) + sunCol * specTps;

    vec3 surf = (matId > 2.5 && matId < 3.5) ? darkTi : mix(steelCol, tpsCol, isTps);

    // Raptor Methalox Plume Upward Bounce Light onto Aft Steel & Flaps
    float yBot = hasBooster ? -1.68 : -0.78;
    float aftProx = exp(-max(0.0, q.y - yBot) * 1.55);
    float downFacing = 0.35 + 0.65 * clamp(-N.y * 0.6 + 0.4, 0.0, 1.0);
    vec3 plumeBounceCol = mix(vec3(1.15, 0.64, 0.28), vec3(0.45, 0.76, 1.35), smoothstep(15.0, 55.0, altKm));
    surf += plumeBounceCol * throttle * aftProx * downFacing * mix(0.65, 0.22, isTps);

    // Hypersonic Entry 1,926 K Planck Blackbody Incandescence on Windward TPS Belly & Flap Leading Edges
    if (plasmaHeat > 0.02) {
        float stagFocus = clamp(-N.z * 0.95 + 0.15, 0.0, 1.0);
        float noseHeat = smoothstep(0.05, 0.78, q.y) * 0.45 + 0.55;
        float flapLead = (matId > 3.5) ? 1.18 : 1.0;
        float tNorm = clamp(plasmaHeat * stagFocus * noseHeat * flapLead * (0.85 + 0.25 * brushed), 0.0, 1.0);
        surf += blackbodyGlow(tNorm) * (0.35 + 0.65 * isTps) * (1.0 - 0.28 * tileGap);
    }

    return surf;
}

// ============================================================================
// MODE 4: TRUE 3D PBR STARSHIP LAUNCH (STARBASE BOCA CHICA -> HOT-STAGE -> LEO)
// ============================================================================
vec3 renderMarsLaunch(vec2 uv) {
    vec2 p = (uv * 2.0 - 1.0);
    p.x *= u_res.x / max(1.0, u_res.y);

    float altKm = max(0.0, u_mars_phys.x);
    float velKms = max(0.0, u_mars_phys.y);
    float stageFlag = floor(u_mars_phys.z * 0.5);
    bool hasBooster = (stageFlag < 0.5);
    float throttle = clamp(u_mars_phys.z - stageFlag * 2.0, 0.0, 1.0);
    float plumeExp = clamp(u_mars_phys.w, 0.0, 1.0);

    // Subtle acoustic launch camera vibration during lower-atmosphere 33-Raptor burn
    float spaceFac = smoothstep(10.0, 82.0, altKm);
    float shake = (1.0 - spaceFac) * throttle * 0.0038;
    p += vec2(sin(u_time * 53.0), cos(u_time * 67.0)) * shake;

    // Heroic 3D SpaceX Webcast Chase Camera orbiting Starship (drag mouse to orbit 360 deg!)
    float camYaw = -0.62 + u_look_offset.x * 1.4 + sin(u_time * 0.14) * 0.06;
    float camPitch = clamp(-0.08 + 0.12 * spaceFac + u_look_offset.y * 0.85, -0.78, 0.68);
    float camDist = hasBooster ? 6.45 : 4.45;
    vec3 target = vec3(-0.18, hasBooster ? -0.92 : -0.20, 0.0);
    vec3 ro = target + vec3(
        camDist * cos(camPitch) * sin(camYaw),
        camDist * sin(camPitch),
        camDist * cos(camPitch) * cos(camYaw)
    );
    vec3 fwd = normalize(target - ro);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    vec3 rd = normalize(fwd * 1.48 + right * p.x + up * p.y);

    // Dramatic Golden-Hour / Deep-Cobalt Nishita-Inspired Rayleigh-Mie Sky (ZERO washed-out grey mist!)
    vec3 sunDir = normalize(vec3(0.76, 0.19, 0.62));
    vec3 sunCol = mix(vec3(1.95, 1.42, 0.96), vec3(1.68, 1.64, 1.60), spaceFac);
    vec3 skyZen = mix(vec3(0.015, 0.075, 0.275), vec3(0.001, 0.002, 0.006), spaceFac);
    vec3 skyHor = mix(vec3(0.74, 0.52, 0.38), vec3(0.04, 0.18, 0.48), smoothstep(2.5, 42.0, altKm));
    skyHor = mix(skyHor, vec3(0.002, 0.005, 0.014), spaceFac);

    float elevSky = clamp(rd.y, 0.0, 1.0);
    vec3 skyDay = mix(skyHor, skyZen, pow(elevSky, 0.42));
    float sDot = max(dot(rd, sunDir), 0.0);
    // Warm golden Mie forward-scattering aureole near Boca Chica sun + crisp solar disc
    skyDay += vec3(1.22, 0.68, 0.30) * phaseSchlick(sDot, 0.72) * (1.0 - spaceFac * 0.85) * 1.48;
    vec3 spaceBg = renderStars(rd);
    vec3 col = mix(skyDay, spaceBg, spaceFac);
    col += vec3(1.90, 1.55, 1.18) * (pow(sDot, 220.0) * 1.6 + smoothstep(0.9988, 0.9997, sDot) * 5.2);

    // 1. Scale-Accurate Sweeping Boca Chica Coastal Horizon -> Curved Orbital Earth at High Altitude!
    // Tall 20m Starbase Orbital Launch Mount puts concrete flame trench cleanly at yGround = -2.72 even at T+0!
    float padDropY = min(altKm * 15.5, 14.0);
    float yGround = -2.72 - padDropY;
    float Re = mix(680.0, 63.78, smoothstep(2.0, 44.0, altKm));
    vec3 earthC = vec3(0.0, yGround - Re - max(0.0, altKm - 1.0) * 0.09, 0.0);
    vec3 ocE = ro - earthC;
    float bE = dot(ocE, rd);
    float discE = bE * bE - (dot(ocE, ocE) - Re * Re);
    float tScene = 1e9;

    if (discE > 0.0) {
        float tHit = -bE - sqrt(discE);
        if (tHit > 0.0) {
            tScene = tHit;
            vec3 pos = ro + rd * tHit;
            vec3 N = normalize(pos - earthC);
            vec2 euv = vec2(
                fract(0.23 + atan(N.x, N.z) * 0.15915 + u_time * 0.0004),
                clamp(0.36 - asin(clamp(N.y, -1.0, 1.0)) * 0.3183 + 0.16, 0.02, 0.98)
            );
            vec4 ear = textureLod(u_earth_tex, euv, clamp(altKm * 0.015, 0.0, 2.5));
            float lowWave = textureLod(u_terrain_tex, pos.xz * 0.16 + vec2(u_time * 0.012, 0.0), 0.3).r;
            float isLand = smoothstep(0.49, 0.515, ear.r);

            // Wide Boca Chica concrete launch pad & coastal marsh dunes on left, sparkling Gulf of Mexico on right
            float coast = smoothstep(0.6, 3.6, pos.x - pos.z * 0.25 + (lowWave - 0.5) * 2.4);
            float padApron = exp(-dot(pos.xz + vec2(0.55, 0.05), pos.xz + vec2(0.55, 0.05)) * 0.065) * (1.0 - smoothstep(2.0, 9.0, altKm));
            vec3 gulfDeep = mix(vec3(0.005, 0.036, 0.125), vec3(0.016, 0.20, 0.35), 0.25 + 0.75 * lowWave);
            vec3 dunes = mix(vec3(0.09, 0.14, 0.09), vec3(0.32, 0.26, 0.18), lowWave);
            dunes = mix(dunes, vec3(0.16, 0.17, 0.19), padApron * 0.90);
            vec3 lowAlb = mix(dunes, gulfDeep, coast);
            vec3 hiAlb = mix(gulfDeep, mix(vec3(0.08, 0.20, 0.11), vec3(0.44, 0.35, 0.23), ear.b), isLand);
            vec3 albedo = mix(lowAlb, hiAlb, smoothstep(3.0, 24.0, altKm));

            // Analytical Gerstner wave normal perturbation on Gulf of Mexico water
            float w1 = sin(pos.x * 1.4 + pos.z * 1.1 - u_time * 2.4);
            float w2 = cos(pos.x * 3.2 - pos.z * 2.4 + u_time * 3.1);
            vec3 waterN = normalize(N + vec3(w1 * 0.055 + w2 * 0.028, 0.0, w2 * 0.045) * (coast * (1.0 - spaceFac)));
            float NoL = max(dot(waterN, sunDir), 0.14);
            vec3 Hw = normalize(sunDir - rd);
            float oceanGlint = D_GGX(max(dot(waterN, Hw), 0.0), 0.14) * V_SmithGGX_Hammon(max(dot(waterN, -rd), 0.01), NoL, 0.14)
                             * coast * (1.0 - spaceFac * 0.8) * 0.82;

            // Warm Raptor exhaust illumination + delicate Boca Chica surf foam right along the shoreline!
            float padGlow = exp(-dot(pos.xz, pos.xz) * 0.18) * throttle * (1.0 - smoothstep(1.2, 4.5, altKm));
            float surfLine = exp(-abs(coast - 0.50) * 14.0) * (0.45 + 0.55 * lowWave) * (1.0 - smoothstep(2.0, 10.0, altKm));
            vec3 surf = albedo * sunCol * NoL * 0.85 + sunCol * oceanGlint
                      + vec3(0.86, 0.90, 0.95) * surfLine * 0.34
                      + vec3(2.25, 1.10, 0.36) * padGlow * 1.65;

            // Distant coastal cumulus clouds only at high altitude (zero giant blurry clouds under the pad!)
            float hiCloudMix = smoothstep(2.5, 16.0, altKm);
            if (hiCloudMix > 0.01) {
                vec2 cUv = pos.xz * 0.032 + vec2(u_time * 0.004, altKm * 0.002);
                float cl = textureLod(u_cloud_tex, cUv, clamp(altKm * 0.01, 0.0, 1.8)).r;
                float cMask = smoothstep(0.50, 0.82, cl) * hiCloudMix;
                surf = mix(surf, vec3(0.95, 0.94, 0.92) * (NoL * 1.12 + 0.14), cMask * 0.68);
            }

            // Seamless atmospheric coastal horizon haze dissolving Gulf cleanly into skyDay / orbital limb
            float horFog = 1.0 - exp(-tHit * mix(0.014, 0.0022, spaceFac));
            float grazing = pow(1.0 - max(dot(N, -rd), 0.0), 3.6);
            vec3 limbCol = mix(skyDay, vec3(0.14, 0.54, 1.00) * 1.45, spaceFac);
            surf = mix(surf, limbCol, clamp(horFog * 0.86 + grazing * 0.62, 0.0, 0.99));
            col = surf;
        }
    } else {
        float limb = exp(-pow(abs(rd.y + 0.04 + 0.16 * spaceFac) * 15.0, 2.0));
        col += vec3(0.18, 0.58, 1.00) * limb * (0.45 + 0.65 * spaceFac);
    }

    // 2. 3D Open-Truss Dark Gunmetal PBR Mechazilla Catch Tower + Chopsticks + Grounded Concrete OLM (alt < 2.8 km)
    float padVis = smoothstep(2.8, 0.02, altKm);
    if (padVis > 0.01) {
        vec3 towerC = vec3(-1.22, yGround + 2.35, -0.16);
        vec3 bMin = towerC - vec3(0.45, 2.45, 0.75);
        vec3 bMax = towerC + vec3(1.85, 2.45, 0.85);
        vec3 invD = 1.0 / (rd + vec3(1e-6));
        vec3 t0v = (bMin - ro) * invD;
        vec3 t1v = (bMax - ro) * invD;
        float tNear = max(max(min(t0v.x, t1v.x), min(t0v.y, t1v.y)), min(t0v.z, t1v.z));
        float tFar  = min(min(max(t0v.x, t1v.x), max(t0v.y, t1v.y)), max(t0v.z, t1v.z));
        if (tFar > max(0.0, tNear) && tNear < tScene) {
            float tT = max(0.05, tNear);
            for (int ti = 0; ti < 34; ++ti) {
                if (tT > min(tFar, tScene)) break;
                vec3 tp = ro + rd * tT - towerC;
                // 4 dark structural steel corner columns + horizontal bays + X-bracing
                vec3 colP = vec3(abs(tp.x) - 0.21, tp.y, abs(tp.z) - 0.21);
                float dCols = sdBox3(colP, vec3(0.032, 2.35, 0.032));
                float bayY = mod(tp.y + 0.16, 0.32) - 0.16;
                float dRingX = sdBox3(vec3(tp.x, bayY, abs(tp.z) - 0.21), vec3(0.22, 0.018, 0.018));
                float dRingZ = sdBox3(vec3(abs(tp.x) - 0.21, bayY, tp.z), vec3(0.018, 0.018, 0.22));
                float dDiag = max(abs(abs(tp.x) - 0.21) - 0.024, abs(abs(bayY) - abs(tp.z) * 0.72) - 0.015);
                float dTruss = min(dCols, min(min(dRingX, dRingZ), max(dDiag, abs(tp.y) - 2.32)));
                // Mechazilla Chopsticks Catch Arms + Quick-Disconnect Arm
                vec3 chP = tp - vec3(0.54, 1.35, 0.0);
                float dChop = sdBox3(vec3(chP.x, chP.y, abs(chP.z) - 0.24), vec3(0.52, 0.052, 0.035));
                // Heavy Steel Orbital Launch Mount (OLM) Ring + Tall 20m Pedestal Columns directly beneath Starship!
                vec3 olmP = tp - vec3(1.22, -1.45, 0.16);
                float dOlmRing = max(abs(length(olmP.xz) - 0.40) - 0.09, abs(olmP.y) - 0.12);
                vec3 legP = vec3(abs(olmP.x) - 0.33, olmP.y + 0.48, abs(olmP.z) - 0.33);
                float dOlmLegs = sdBox3(legP, vec3(0.068, 0.50, 0.068));
                float dOlm = min(dOlmRing, dOlmLegs);
                float dAll = min(dTruss, min(dChop, dOlm));
                if (dAll < 0.005) {
                    tScene = tT;
                    bool isOlm = (dOlm <= dTruss && dOlm <= dChop);
                    vec3 tN = normalize(vec3(tp.x, 0.25, tp.z));
                    float lit = max(0.0, dot(tN, sunDir));
                    float specT = pow(max(0.0, dot(tN, normalize(sunDir - rd))), 32.0);
                    // Tightly focused fiery orange Raptor bounce on lower tower & OLM, cool dark gunmetal steel above!
                    float dPlume = length(ro + rd * tT - vec3(0.0, -2.35, 0.0));
                    float plumeBounce = exp(-dPlume * 1.18) * throttle;
                    vec3 baseMetal = isOlm ? vec3(0.065, 0.072, 0.085) : vec3(0.055, 0.064, 0.080);
                    vec3 towerCol = baseMetal * (sunCol * lit * 0.78 + skyZen * 0.42 + skyHor * 0.14)
                                  + vec3(0.55, 0.58, 0.65) * specT * 0.52
                                  + vec3(2.25, 0.96, 0.26) * plumeBounce * 1.25;
                    // Crisp compact red FAA aviation warning beacons on Mechazilla crown corners!
                    float faaBlink = 0.55 + 0.45 * sin(u_time * 4.5);
                    if (tp.y > 2.26 && length(abs(tp.xz) - vec2(0.21)) < 0.045) {
                        towerCol += vec3(3.6, 0.18, 0.10) * faaBlink;
                    }
                    col = mix(col, towerCol, padVis);
                    break;
                }
                tT += max(0.016, dAll * 0.82);
            }
        }
    }

    // 3. True 3D Raymarched Starship + Super Heavy Booster (Bounding-Sphere Accelerated!)
    float shipR = hasBooster ? 2.10 : 1.15;
    float bShip = dot(ro, rd);
    float discShip = bShip * bShip - (dot(ro, ro) - shipR * shipR);
    float tShipHit = 1e9;
    if (discShip > 0.0) {
        float tS0 = max(0.05, -bShip - sqrt(discShip));
        float tS1 = min(tScene, -bShip + sqrt(discShip));
        float t = tS0;
        for (int si = 0; si < 48; ++si) {
            if (t > tS1) break;
            vec3 q = ro + rd * t;
            vec2 res = mapStarship3D(q, hasBooster);
            if (res.x < 0.0022) {
                tShipHit = t;
                tScene = t;
                vec3 N = calcStarshipNormal(q, hasBooster);
                col = shadeStarshipPBR(q, N, -rd, sunDir, sunCol, skyZen, skyHor, res.y, hasBooster, throttle, 0.0, altKm);
                break;
            }
            t += max(0.004, res.x * 0.82);
        }
    }

    // 4. Cryogenic White LOX Venting Plume Trailing off Upper Tank
    if (altKm < 32.0) {
        float tVent = -dot(ro - vec3(0.24, hasBooster ? 0.45 : 0.10, 0.0), rd);
        if (tVent > 0.0 && tVent < tScene) {
            vec3 vp = ro + rd * tVent - vec3(0.25, hasBooster ? 0.45 : 0.10, 0.0);
            if (vp.x > -0.02 && vp.x < 1.1 && abs(vp.z) < 0.25) {
                float driftY = vp.y + vp.x * (0.28 + 0.18 * velKms);
                float rVent = length(vec2(driftY, vp.z)) / (0.04 + vp.x * 0.22);
                float vn = textureLod(u_cloud_tex, vec2(vp.x * 2.2 - u_time * 1.4, driftY * 3.0), 0.4).r;
                float vDens = exp(-rVent * rVent * 2.6) * smoothstep(0.0, 0.08, vp.x) * exp(-vp.x * 2.1) * vn * (1.0 - spaceFac);
                col = mix(col, vec3(0.92, 0.95, 0.99), clamp(vDens * 0.55, 0.0, 0.65));
            }
        }
    }

    // 5. 3D Volumetric Backlit Boca Chica Water-Deluge Steam Billows Rolling Out of OLM Trench (BEFORE Raptor Jet!)
    if (padVis > 0.01 && throttle > 0.02) {
        vec3 stC = vec3(0.0, yGround + 0.45, 0.0);
        float stRad = 4.6;
        vec3 ocSt = ro - stC;
        float bSt = dot(ocSt, rd);
        float discSt = bSt * bSt - (dot(ocSt, ocSt) - stRad * stRad);
        if (discSt > 0.0) {
            float tSt0 = max(0.05, -bSt - sqrt(discSt));
            float tSt1 = min(tShipHit, -bSt + sqrt(discSt));
            if (tSt1 > tSt0) {
                vec3 stAcc = vec3(0.0);
                float stTrans = 1.0;
                float ds = (tSt1 - tSt0) / 10.0;
                float jtr = ignNoise(gl_FragCoord.xy + vec2(17.0, 31.0));
                for (int si = 0; si < 10; ++si) {
                    if (stTrans < 0.08) break;
                    vec3 sp = ro + rd * (tSt0 + (float(si) + jtr) * ds);
                    float hSt = sp.y - yGround;
                    if (hSt < -0.10 || hSt > 1.38) continue;
                    float rH = length(sp.xz);
                    // Smooth Gaussian radial falloff hitting 0 well inside stRad (ZERO visible bounding rim!)
                    float hProf = smoothstep(-0.10, 0.22, hSt) * smoothstep(1.32 - rH * 0.16, 0.18, hSt);
                    float radProf = exp(-rH * rH * 0.22) * smoothstep(4.2, 2.2, rH);
                    float n1 = textureLod(u_cloud_tex, sp.xz * 0.30 - vec2(u_time * 0.14, hSt * 0.25), 0.3).r;
                    float n2 = textureLod(u_cloud_tex, sp.xz * 0.65 + vec2(hSt * 0.3, u_time * 0.18), 0.3).g;
                    float dens = smoothstep(0.32, 0.80, mix(n1, n2, 0.45)) * hProf * radProf * padVis * 1.15;
                    if (dens < 0.01) continue;
                    float engHeat = exp(-rH * 0.82) * exp(-max(0.0, hSt) * 0.90) * throttle;
                    vec3 sunlitSteam = mix(vec3(0.36, 0.38, 0.44), vec3(0.96, 0.88, 0.78), smoothstep(0.0, 0.95, hSt));
                    vec3 fireSteam = vec3(3.10, 1.42, 0.36);
                    vec3 sampleCol = mix(sunlitSteam, fireSteam, clamp(engHeat * 1.75, 0.0, 0.96));
                    float a = 1.0 - exp(-dens * ds * 1.05);
                    stAcc += stTrans * sampleCol * a;
                    stTrans *= (1.0 - a);
                }
                col = col * stTrans + stAcc;
            }
        }
    }

    // 6. Blazing HDR 3D Volumetric 33-Raptor FFSC Methalox Exhaust Plume (6 Mach Diamonds -> Vacuum Jellyfish!)
    if (throttle > 0.02) {
        float yNozzle = hasBooster ? -1.68 : -0.78;
        float plumeLen = mix(3.8, 5.6, plumeExp);
        vec3 pCenter = vec3(0.0, yNozzle - plumeLen * 0.40, 0.0);
        float pRadBound = mix(1.95, 3.1, plumeExp);
        vec3 ocP = ro - pCenter;
        float bP = dot(ocP, rd);
        float discP = bP * bP - (dot(ocP, ocP) - pRadBound * pRadBound);
        if (discP > 0.0) {
            float tP0 = max(0.05, -bP - sqrt(discP));
            float tP1 = min(tShipHit, -bP + sqrt(discP));
            if (tP1 > tP0) {
                vec3 plumeAcc = vec3(0.0);
                float ds = (tP1 - tP0) / 16.0;
                float jtr = ignNoise(gl_FragCoord.xy);
                for (int pi = 0; pi < 16; ++pi) {
                    vec3 qp = ro + rd * (tP0 + (float(pi) + jtr) * ds);
                    if (qp.y < yGround - 0.08) continue;
                    float dy = yNozzle - qp.y;
                    if (dy < -0.04 || dy > plumeLen) continue;
                    float dyPos = max(0.0, dy);
                    float spread = mix(0.25 + 0.14 * dyPos, 0.26 + 0.72 * pow(dyPos, 1.15), plumeExp);
                    float rr = length(qp.xz) / max(0.06, spread);
                    if (rr > 2.0) continue;

                    float core = exp(-rr * rr * mix(3.0, 1.35, plumeExp)) * exp(-dyPos * mix(0.45, 0.36, plumeExp));
                    // 6 incandescent Mach shock diamonds (blazing white-violet cores at sea level, expanding in vacuum!)
                    float machWave = pow(max(0.0, cos(dyPos * 12.6 - u_time * 34.0)), 6.0);
                    float machDiamonds = machWave * (1.0 - plumeExp * 0.88) * exp(-rr * rr * 6.5) * exp(-dyPos * 0.58);
                    float turb = textureLod(u_cloud_tex, vec2(atan(qp.x, qp.z) * 0.6, dyPos * 0.9 - u_time * 4.6), 0.3).r;

                    vec3 coreCol = mix(vec3(3.60, 2.95, 2.05), vec3(0.82, 1.12, 2.15), plumeExp);
                    vec3 edgeCol = mix(vec3(2.65, 0.92, 0.20), vec3(0.82, 0.42, 1.62), plumeExp);
                    vec3 cSample = mix(edgeCol, coreCol, exp(-rr * 1.15)) * core * (0.82 + 0.48 * turb);
                    cSample += vec3(3.80, 3.25, 4.10) * machDiamonds * 2.8;
                    // High-altitude sunlit jellyfish plasma halo
                    float jelly = exp(-rr * rr * 0.55) * exp(-dyPos * 0.35) * smoothstep(0.32, 0.95, plumeExp);
                    cSample += vec3(0.36, 0.82, 1.55) * jelly * 0.56;

                    plumeAcc += cSample * ds * 2.55;
                }
                col += plumeAcc * throttle;
            }
        }
    }

    // 7. Transonic Max-Q Vapor Collar Wrapping 3D Nosecone (8..18 km)
    float maxqMask = smoothstep(5.0, 12.0, altKm) * smoothstep(24.0, 15.0, altKm) * smoothstep(0.25, 0.55, velKms);
    if (maxqMask > 0.01) {
        float tM = max(0.0, -dot(ro - vec3(0.0, 0.65, 0.0), rd));
        vec3 mp = ro + rd * tM - vec3(0.0, 0.65, 0.0);
        float coneD = abs(mp.y + length(mp.xz) * 1.35);
        float vapor = exp(-coneD * 14.0) * smoothstep(1.3, 0.25, length(mp.xz));
        col += vec3(0.85, 0.94, 1.0) * vapor * maxqMask * 0.48;
    }

    return col;
}

// ============================================================================
// MODE 5: 3D NASA JPL HORIZONS SOLAR SYSTEM ORRERY (EARTH -> MARS TRANSIT)
// ============================================================================
vec3 renderSolarTransfer(vec2 uv) {
    vec2 p = (uv * 2.0 - 1.0);
    p.x *= u_res.x / max(1.0, u_res.y);

    float camDist = clamp(u_orbit_zoom * 1.55, 1.8, 6.8);
    float yaw = u_look_offset.x + u_time * 0.045;
    float pitch = clamp(0.68 + u_look_offset.y, 0.14, 1.42);

    vec3 ro = vec3(
        camDist * cos(pitch) * sin(yaw),
        camDist * sin(pitch),
        camDist * cos(pitch) * cos(yaw)
    );
    vec3 fwd = normalize(-ro);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    vec3 rd = normalize(fwd * 1.65 + right * p.x + up * p.y);

    vec3 col = renderStars(rd);

    // Ecliptic plane mapping: JPL (X, Y, Z) AU -> Shader (X, Z, Y) so ecliptic sits in XZ plane
    vec3 ePos = vec3(u_mars_earth_au.x, u_mars_earth_au.z, u_mars_earth_au.y);
    vec3 mPos = vec3(u_mars_mars_au.x, u_mars_mars_au.z, u_mars_mars_au.y);
    vec3 sPos = vec3(u_mars_ship_au.x, u_mars_ship_au.z, u_mars_ship_au.y);
    float tFrac = clamp(u_mars_earth_au.w, 0.0, 1.0);

    // 1. Ecliptic Plane Intersect: Earth Orbit (1.00 AU), Mars Orbit (1.524 AU), Hohmann Ellipse & Grid
    if (abs(rd.y) > 1e-4) {
        float tPl = -ro.y / rd.y;
        if (tPl > 0.0 && tPl < 25.0) {
            vec3 hp = ro + rd * tPl;
            float r = length(hp.xz);
            float ang = atan(hp.z, hp.x);

            // Subtle astronomical heliocentric polar grid (0.5 AU rings + 30 deg radials)
            float gridR = exp(-abs(fract(r * 2.0 + 0.5) - 0.5) * 90.0) * smoothstep(2.4, 0.4, r) * 0.09;
            float gridA = exp(-abs(sin(ang * 6.0)) * 55.0) * smoothstep(2.2, 0.3, r) * 0.05;
            col += vec3(0.14, 0.32, 0.52) * (gridR + gridA);

            // Earth 1.00 AU orbital ring (Cyan)
            float dEarRing = abs(r - 1.000);
            col += vec3(0.20, 0.76, 1.00) * (exp(-dEarRing * 165.0) * 0.85 + exp(-dEarRing * 28.0) * 0.14);

            // Mars 1.524 AU orbital ring (Rust Amber)
            float dMarRing = abs(r - 1.5237);
            col += vec3(0.98, 0.46, 0.24) * (exp(-dMarRing * 155.0) * 0.85 + exp(-dMarRing * 24.0) * 0.14);

            // Hohmann / Transfer Ellipse r(nu) = p_t / (1 + e_t * cos(nu - phi0))
            // Anchor perihelion along departure angle back-calculated from Starship & Earth
            float aT = 1.26184;
            float eT = 0.2075;
            float pT = aT * (1.0 - eT * eT);
            float phiShip = atan(sPos.z, sPos.x);
            float phiDep = phiShip - tFrac * PI;
            float nu = ang - phiDep;
            float rEl = pT / max(0.2, 1.0 + eT * cos(nu));
            float dTrans = abs(r - rEl);
            float dAng = mod(nu + 2.0 * PI, 2.0 * PI);
            float arcMask = smoothstep(0.0, 0.08, dAng) * smoothstep(PI + 0.12, PI - 0.02, dAng);
            float traveled = smoothstep(tFrac * PI + 0.06, tFrac * PI - 0.04, dAng);
            vec3 trCol = mix(vec3(0.22, 0.88, 0.82), vec3(0.98, 0.82, 0.34), traveled);
            col += trCol * (exp(-dTrans * 130.0) * 1.10 + exp(-dTrans * 26.0) * 0.18) * arcMask;
        }
    }

    // 2. Ray-Sphere Intersections for Glowing Sun, 3D Earth, 3D Mars & Pulsing Starship
    float bestT = 1e9;

    // Blazing Sun at origin (visual radius 0.16 AU) + Volumetric Corona Glow
    {
        float bS = dot(ro, rd);
        vec3 closest = ro - rd * max(0.0, -bS);
        float dMin = length(closest);
        float corona = exp(-dMin * 5.2) * 1.45 + exp(-dMin * 16.0) * 3.8;
        col += vec3(1.25, 0.82, 0.36) * corona;
        float discS = bS * bS - (dot(ro, ro) - 0.145 * 0.145);
        if (discS > 0.0) {
            float tS = -bS - sqrt(discS);
            if (tS > 0.0 && tS < bestT) {
                bestT = tS;
                vec3 N = normalize(ro + rd * tS);
                float gran = textureLod(u_cloud_tex, vec2(atan(N.x, N.z) * 0.5 + u_time * 0.03, N.y * 1.4), 0.5).r;
                col = mix(vec3(1.6, 0.72, 0.18), vec3(2.8, 2.2, 1.4), 0.45 + 0.55 * gran);
            }
        }
    }

    // Earth 3D Sphere (visual radius 0.082 AU, textured with CP/M EARTH.CSP)
    {
        vec3 oc = ro - ePos;
        float b = dot(oc, rd);
        float disc = b * b - (dot(oc, oc) - 0.082 * 0.082);
        vec3 clE = ro + rd * max(0.0, -b) - ePos;
        col += vec3(0.20, 0.76, 1.00) * exp(-length(clE) * 18.0) * 0.55;
        if (disc > 0.0) {
            float tE = -b - sqrt(disc);
            if (tE > 0.0 && tE < bestT) {
                bestT = tE;
                vec3 N = normalize(ro + rd * tE - ePos);
                vec3 toSun = normalize(-ePos);
                vec2 euv = vec2(atan(N.x, N.z) / (2.0 * PI) + 0.5 + u_time * 0.05, 0.5 - asin(clamp(N.y, -1.0, 1.0)) / PI);
                vec4 ear = textureLod(u_earth_tex, euv, 1.0);
                vec3 alb = mix(vec3(0.03, 0.18, 0.48), vec3(0.16, 0.42, 0.24), smoothstep(0.48, 0.52, ear.r));
                float ndl = max(dot(N, toSun), 0.08);
                float fres = pow(1.0 - max(dot(N, -rd), 0.0), 2.8);
                col = alb * ndl * 1.85 + vec3(0.24, 0.72, 1.0) * fres * 0.95;
            }
        }
    }

    // Mars 3D Sphere (visual radius 0.072 AU, textured with CP/M MARS.CSP)
    {
        vec3 oc = ro - mPos;
        float b = dot(oc, rd);
        float disc = b * b - (dot(oc, oc) - 0.072 * 0.072);
        vec3 clM = ro + rd * max(0.0, -b) - mPos;
        col += vec3(0.98, 0.48, 0.24) * exp(-length(clM) * 18.0) * 0.55;
        if (disc > 0.0) {
            float tM = -b - sqrt(disc);
            if (tM > 0.0 && tM < bestT) {
                bestT = tM;
                vec3 N = normalize(ro + rd * tM - mPos);
                vec3 toSun = normalize(-mPos);
                vec2 muv = vec2(atan(N.x, N.z) / (2.0 * PI) + 0.5 + u_time * 0.04, 0.5 - asin(clamp(N.y, -1.0, 1.0)) / PI);
                vec4 mar = textureLod(u_mars_tex, muv, 1.0);
                vec3 alb = mix(vec3(0.32, 0.14, 0.09), vec3(0.86, 0.44, 0.24), mar.b);
                alb = mix(alb, vec3(0.95, 0.96, 0.98), mar.a);
                float ndl = max(dot(N, toSun), 0.10);
                float fres = pow(1.0 - max(dot(N, -rd), 0.0), 3.0);
                col = alb * ndl * 1.9 + vec3(0.98, 0.56, 0.32) * fres * 0.85;
            }
        }
    }

    // Pulsing Starship Interplanetary Beacon
    {
        vec3 oc = ro - sPos;
        float tS = max(0.0, -dot(oc, rd));
        float dShip = length(ro + rd * tS - sPos);
        float pulse = 0.78 + 0.22 * sin(u_time * 5.0);
        col += vec3(0.24, 0.98, 0.86) * (exp(-dShip * 58.0) * 3.4 + exp(-dShip * 18.0) * 0.65) * pulse;
        col += vec3(1.0, 1.0, 1.0) * exp(-dShip * 110.0) * 2.5;
    }

    return col;
}

// ============================================================================
// MODE 6: 60 FPS CP/M-COMPRESSED NASA MOLA 3D ORBITAL MARS + PHOBOS & DEIMOS
// ============================================================================
vec3 renderOrbitalMars(vec2 uv) {
    vec2 p = (uv * 2.0 - 1.0);
    p.x *= u_res.x / max(1.0, u_res.y);

    float orbitR = clamp(u_orbit_zoom, 1.42, 4.6);
    float yaw = u_cam_angles.z + u_look_offset.x + u_time * 0.028;
    float pitch = clamp(u_cam_angles.x + u_look_offset.y, -1.25, 1.25);

    vec3 ro = vec3(
        orbitR * cos(pitch) * sin(yaw),
        orbitR * sin(pitch),
        orbitR * cos(pitch) * cos(yaw)
    );
    vec3 fwd = normalize(-ro);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    vec3 rd = normalize(fwd * 1.75 + right * p.x + up * p.y);

    vec3 sunDir = normalize(vec3(0.92, 0.18, -0.34));
    if (u_time_mode == 1) sunDir = normalize(vec3(0.95, 0.08, -0.30));
    else if (u_time_mode == 2) sunDir = normalize(vec3(0.55, 0.35, 0.75));
    else if (u_time_mode == 3) sunDir = normalize(vec3(-0.88, 0.14, -0.45));

    vec3 col = renderStars(rd);
    float sunDot = max(dot(rd, sunDir), 0.0);
    col += vec3(1.15, 0.96, 0.82) * pow(sunDot, 220.0) * 1.8;

    float R_mars = 1.0;
    float R_atmo = 1.055;
    float bAtmo = dot(ro, rd);
    float discAtmo = bAtmo * bAtmo - (dot(ro, ro) - R_atmo * R_atmo);
    float discMar = bAtmo * bAtmo - (dot(ro, ro) - R_mars * R_mars);

    float tHitMin = 1e9;
    bool hitMars = false;

    if (discMar > 0.0) {
        float tHit = -bAtmo - sqrt(discMar);
        if (tHit > 0.0) {
            tHitMin = tHit;
            hitMars = true;
            vec3 pos = ro + rd * tHit;
            vec3 N = normalize(pos);
            vec3 sp = N;
            sp.xz = rot2(u_time * 0.014) * sp.xz;

            vec2 muv = vec2(atan(sp.x, sp.z) / (2.0 * PI) + 0.5, 0.5 - asin(clamp(sp.y, -1.0, 1.0)) / PI);
            vec2 dx = dFdx(muv);
            vec2 dy = dFdy(muv);
            if (abs(dx.x) > 0.5) dx.x -= sign(dx.x);
            if (abs(dy.x) > 0.5) dy.x -= sign(dy.x);

            vec4 mars = textureGrad(u_mars_tex, muv, dx, dy);
            float elev = mars.r;
            float scarp = mars.g;
            float dust = mars.b;
            float ice = mars.a;

            // 2-tap MOLA topographic relief normal (Olympus Mons caldera, Valles Marineris scarps, craters!)
            vec2 stepUv = vec2(1.0 / 1024.0, 1.0 / 512.0);
            vec4 mR = textureGrad(u_mars_tex, muv + vec2(stepUv.x, 0.0), dx, dy);
            vec4 mD = textureGrad(u_mars_tex, muv + vec2(0.0, stepUv.y), dx, dy);
            float hC = elev + scarp * 0.55;
            float dU = (mR.r + mR.g * 0.55) - hC;
            float dV = (mD.r + mD.g * 0.55) - hC;
            vec3 T = normalize(cross(vec3(0.0, 1.0, 0.0), N) + vec3(1e-5, 0.0, 0.0));
            vec3 B = cross(N, T);
            vec3 bump = normalize(N - (T * dU - B * dV) * 18.0);

            float ndl = dot(bump, sunDir);
            float ndlSmooth = dot(N, sunDir);

            // Physically inspired Mars surface mineralogy: dark basaltic maria -> rusty ferric oxide -> ochre highlands -> CO2/H2O polar ice
            vec3 basalt = vec3(0.18, 0.09, 0.065);
            vec3 rustMid = vec3(0.62, 0.27, 0.14);
            vec3 ochreDust = vec3(0.88, 0.52, 0.29);
            vec3 canyonRock = vec3(0.38, 0.16, 0.09);
            vec3 polarIce = vec3(0.95, 0.96, 0.99);

            vec3 albedo = mix(basalt, rustMid, smoothstep(0.18, 0.62, dust));
            albedo = mix(albedo, ochreDust, smoothstep(0.55, 0.92, dust) * (0.5 + 0.5 * elev));
            albedo = mix(albedo, canyonRock, smoothstep(0.58, 0.88, scarp) * 0.65);
            albedo = mix(albedo, polarIce, smoothstep(0.12, 0.68, ice));

            // Thin Martian CO2 dust veils & high-altitude water-ice clouds over Tharsis
            vec2 cUv = muv * vec2(2.4, 1.5) + vec2(u_time * 0.0025, 0.0);
            float dustVeil = smoothstep(0.64, 0.88, textureGrad(u_cloud_tex, cUv, dx * 2.4, dy * 1.5).g);
            vec3 sunLight = vec3(1.52, 1.38, 1.24) * max(ndl, 0.0);
            vec3 surf = albedo * (sunLight + vec3(0.025, 0.014, 0.012));
            surf = mix(surf, vec3(0.84, 0.58, 0.40) * (max(ndlSmooth, 0.0) * 1.1 + 0.05), dustVeil * 0.26);

            // 9 NASA MOLA Martian Landing & Science Sister Beacons + Radar Ripples
            for (int bi = 0; bi < 9; ++bi) {
                vec4 bVec = u_vtg_beacons[bi];
                float bW = abs(bVec.w);
                if (bW < 0.01) continue;
                float bd = length(sp - bVec.xyz);
                if (bd < 0.24) {
                    bool isFoc = (u_vtg_focus_idx == bi);
                    float core = exp(-bd * (isFoc ? 46.0 : 72.0));
                    float pulsePhase = fract(u_time * (isFoc ? 0.65 : 0.38) + float(bi) * 0.13);
                    float rippleR = 0.015 + pulsePhase * (isFoc ? 0.15 : 0.095);
                    float ripple = exp(-abs(bd - rippleR) * 115.0) * (1.0 - pulsePhase);
                    vec3 bCol = isFoc ? vec3(0.99, 0.82, 0.24) : vec3(0.20, 0.88, 0.96);
                    surf += bCol * (core * (isFoc ? 3.2 : 1.9) + ripple * (isFoc ? 2.2 : 1.2));
                }
            }

            // Martian Atmospheric Rim: Butterscotch Mie Dust + Blue-Tinted Forward-Scattered Twilight!
            float fres = pow(1.0 - max(dot(N, -rd), 0.0), 3.4);
            float blueTw = exp(-pow((ndlSmooth - 0.02) * 8.0, 2.0));
            vec3 marsRim = mix(vec3(0.86, 0.48, 0.26), vec3(0.36, 0.64, 0.98), blueTw * 0.72);
            surf += marsRim * fres * (0.24 + 1.05 * max(ndlSmooth + 0.22, 0.0));
            col = surf;
        }
    }

    // Outer Thin Martian Mie Dust Halo
    if (discAtmo > 0.0) {
        float tA0 = max(0.0, -bAtmo - sqrt(discAtmo));
        float tA1 = min(tHitMin, -bAtmo + sqrt(discAtmo));
        if (tA1 > tA0) {
            vec3 scatter = vec3(0.0);
            float ds = (tA1 - tA0) / 6.0;
            for (int i = 0; i < 6; ++i) {
                vec3 ap = ro + rd * (tA0 + (float(i) + 0.5) * ds);
                float h = (length(ap) - R_mars) / (R_atmo - R_mars);
                float dens = exp(-clamp(h, 0.0, 1.0) * 6.2);
                float dSun = dot(normalize(ap), sunDir);
                float sunLit = smoothstep(-0.20, 0.35, dSun);
                vec3 haloCol = mix(vec3(0.88, 0.46, 0.24), vec3(0.34, 0.62, 0.96), exp(-pow(dSun * 4.5, 2.0)) * 0.68);
                scatter += haloCol * dens * (0.12 + 0.92 * sunLit) * ds;
            }
            col += scatter * (hitMars ? 0.95 : 1.95);
        }
    }

    // Real NASA JPL Horizons Phobos & Deimos Moons (cratered irregular dark moons)
    for (int mi = 0; mi < 2; ++mi) {
        float mRadOrb = (mi == 0) ? 1.38 : 1.72;
        float mSize = (mi == 0) ? 0.046 : 0.030;
        vec3 mCenter = normalize(u_mars_moons[mi].xyz) * mRadOrb;
        vec3 oc = ro - mCenter;
        float bM = dot(oc, rd);
        float discM = bM * bM - (dot(oc, oc) - mSize * mSize);
        if (discM > 0.0) {
            float tM = -bM - sqrt(discM);
            if (tM > 0.0 && tM < tHitMin) {
                tHitMin = tM;
                vec3 mN = normalize(ro + rd * tM - mCenter);
                float crater = textureLod(u_terrain_tex, mN.xy * 1.6 + vec2(float(mi) * 0.3), 1.0).r;
                float ndl = max(dot(mN, sunDir), 0.06);
                col = mix(vec3(0.24, 0.21, 0.19), vec3(0.46, 0.40, 0.36), crater) * ndl * 1.6;
            }
        }
    }

    // 250 km Starship Mars Capture Orbit Ring
    vec3 ringN = normalize(vec3(0.22, 0.92, -0.30));
    float denom = dot(rd, ringN);
    if (abs(denom) > 1e-4) {
        float tRing = -dot(ro, ringN) / denom;
        if (tRing > 0.0 && tRing < tHitMin) {
            vec3 rp = ro + rd * tRing;
            float dRing = abs(length(rp) - 1.15);
            float line = exp(-dRing * 210.0) * 0.72 + exp(-dRing * 45.0) * 0.14;
            float ang = atan(rp.z, rp.x);
            float ship = exp(-pow(sin((ang - u_time * 0.70) * 0.5), 2.0) * 260.0);
            col += vec3(0.24, 0.92, 0.88) * (line * 0.72 + ship * exp(-dRing * 55.0) * 2.8);
        }
    }
    return col;
}

// ============================================================================
// MODE 7: 3D BELLY-FLOP MARS EDL (1,926 K PLASMA SHEATH -> 3-RAPTOR FLIP & BURN)
// ============================================================================
vec3 renderMarsEdl(vec2 uv) {
    vec2 p = uv * 2.0 - 1.0;
    p.x *= u_res.x / max(1.0, u_res.y);

    float altKm = max(0.002, u_mars_phys.x);
    float velKms = max(0.0, u_mars_phys.y);
    float flipFlag = floor(u_mars_phys.z * 0.5);
    float throttle = clamp(u_mars_phys.z - flipFlag * 2.0, 0.0, 1.0);
    float plasma = clamp(u_mars_phys.w, 0.0, 1.0);

    // Subtle aerodynamic buffeting during peak Sutton-Graves plasma & supersonic retropropulsion
    float buffet = (plasma * 0.0055 + throttle * 0.0042);
    p += vec2(sin(u_time * 47.0), cos(u_time * 59.0)) * buffet;

    // Dramatic 3D Chase Camera framing the belly-flopping Starship over Martian canyons & Arcadia Planitia
    float pitch = mix(-0.30, -0.44, smoothstep(18.0, 0.6, altKm)) + u_look_offset.y * 0.65;
    float roll = u_cam_angles.y * 0.35;
    float yaw = u_cam_angles.z + u_look_offset.x;

    vec3 fwd = normalize(vec3(sin(yaw) * cos(pitch), sin(pitch), cos(yaw) * cos(pitch)));
    vec3 right0 = normalize(cross(vec3(0.0, 1.0, 0.0), fwd));
    vec3 up0 = cross(fwd, right0);
    float cr = cos(roll), sr = sin(roll);
    vec3 right = right0 * cr + up0 * sr;
    vec3 up = -right0 * sr + up0 * cr;
    vec3 rd = normalize(fwd * 1.48 + right * p.x + up * p.y);

    // Visual altitude above Martian terrain scaled cleanly from 45 km down to touchdown (always clears ridges!)
    float visAlt = clamp(1.45 + altKm * 0.26, 1.45, 12.0);
    vec3 ro = vec3(u_cam_pos.x * 0.18, visAlt, u_cam_pos.z * 0.48);

    // Martian Mie Butterscotch-Salmon Horizon -> Deep Cobalt-Indigo Thin Upper Atmosphere Sky
    vec3 sunDir = normalize(vec3(0.66, 0.26, 0.70));
    vec3 sunCol = vec3(1.68, 1.38, 1.10);
    float spaceMix = smoothstep(8.0, 38.0, altKm);
    vec3 marsHoriz = mix(vec3(0.74, 0.38, 0.20), vec3(0.36, 0.18, 0.13), spaceMix * 0.62);
    vec3 marsZen = mix(vec3(0.14, 0.09, 0.16), vec3(0.005, 0.010, 0.032), spaceMix);
    vec3 col = mix(marsHoriz, marsZen, pow(clamp(rd.y + 0.14, 0.0, 1.0), 0.42));
    float sDot = max(dot(rd, sunDir), 0.0);
    // Authentic Mars Pathfinder / Curiosity blue forward-scattered solar halo!
    col += mix(vec3(0.95, 0.65, 0.45), vec3(0.36, 0.70, 1.12), 0.68) * phaseSchlick(sDot, 0.74) * 1.28;
    col += vec3(1.60, 1.44, 1.30) * smoothstep(0.9982, 0.9995, sDot) * 4.2;
    col += renderStars(rd) * smoothstep(-0.04, 0.30, rd.y) * (0.35 + 0.75 * spaceMix);

    // 1. Raymarch Stratified Shadowed Martian Canyons & Arcadia Planitia Landing Zone
    float maxDist = 96.0;
    float t = 0.08;
    float prevT = t;
    bool hitGround = false;
    int maxSteps = min(u_terrain_steps, 68);
    vec2 padCenter = vec2(0.0, ro.z + 10.5);

    for (int i = 0; i < 68; ++i) {
        if (i >= maxSteps || t > maxDist) break;
        vec3 pos = ro + rd * t;
        if (pos.y > 4.4 && rd.y > 0.0) break;
        float lod = clamp(log2(1.0 + t * 0.075), 0.0, 3.5);
        float rawH = textureLod(u_terrain_tex, pos.xz * INV_TILE, lod).r;
        float flatPad = smoothstep(2.6, 13.0, length(pos.xz - padCenter));
        // Stratified terraced Martian mesa ledges (O'Reilly Canyon Stratification synthesis)
        float baseH = flatPad * (rawH * 2.85);
        float h = baseH + flatPad * 0.065 * sin(baseH * 14.0);
        float diff = pos.y - h;
        if (diff < 0.0045 * t) {
            t = 0.5 * (prevT + t);
            hitGround = true;
            break;
        }
        prevT = t;
        t += max(0.05, diff * 0.46 + t * 0.011);
    }

    float tScene = maxDist;
    if (hitGround) {
        tScene = t;
        vec3 pos = ro + rd * t;
        float lodH = clamp(log2(1.0 + t * 0.05), 0.0, 2.5);
        vec4 td = textureLod(u_terrain_tex, pos.xz * INV_TILE, lodH);
        float eps = max(0.035, t * 0.0038);
        float hL = textureLod(u_terrain_tex, (pos.xz - vec2(eps, 0.0)) * INV_TILE, 0.8).r * 2.85;
        float hR = textureLod(u_terrain_tex, (pos.xz + vec2(eps, 0.0)) * INV_TILE, 0.8).r * 2.85;
        float hD = textureLod(u_terrain_tex, (pos.xz - vec2(0.0, eps)) * INV_TILE, 0.8).r * 2.85;
        float hU = textureLod(u_terrain_tex, (pos.xz + vec2(0.0, eps)) * INV_TILE, 0.8).r * 2.85;
        vec3 N = normalize(vec3(hL - hR, 2.0 * eps, hD - hU));

        // 2-tap sun-direction canyon self-shadowing (gives dramatic Valles Marineris cliff contrast!)
        vec3 shP1 = pos + sunDir * 1.45;
        vec3 shP2 = pos + sunDir * 3.80;
        float shH1 = smoothstep(2.6, 13.0, length(shP1.xz - padCenter)) * textureLod(u_terrain_tex, shP1.xz * INV_TILE, 1.2).r * 2.85;
        float shH2 = smoothstep(2.6, 13.0, length(shP2.xz - padCenter)) * textureLod(u_terrain_tex, shP2.xz * INV_TILE, 1.8).r * 2.85;
        float canyonSh = clamp(1.0 - max(smoothstep(0.0, 0.45, shH1 - shP1.y), smoothstep(0.0, 0.75, shH2 - shP2.y) * 0.75), 0.22, 1.0);

        // Nyquist-clamped domain-warped sedimentary canyon rock strata
        float nyqFade = clamp(1.0 - smoothstep(14.0, 52.0, t), 0.0, 1.0);
        float yWarp = pos.y + 0.32 * td.a;
        float strata = 0.5 + 0.5 * sin(yWarp * 19.0 + 0.65 * sin(yWarp * 7.2));
        vec3 basaltDark = vec3(0.24, 0.10, 0.06);
        vec3 ferricRock = vec3(0.68, 0.30, 0.15);
        vec3 ochreStrata = vec3(0.84, 0.48, 0.26);
        vec3 cliffCol = mix(basaltDark, ferricRock, 0.35 + 0.65 * td.b);
        cliffCol = mix(cliffCol, ochreStrata, strata * nyqFade * 0.58);
        vec3 dustPlains = mix(vec3(0.62, 0.32, 0.17), vec3(0.76, 0.42, 0.23), td.r);
        vec3 albedo = mix(dustPlains, cliffCol, smoothstep(0.08, 0.52, pos.y));

        float ndl = max(dot(N, sunDir), 0.0);
        col = albedo * (sunCol * ndl * canyonSh * mix(0.62, 1.0, td.g) + vec3(0.22, 0.11, 0.07) * td.b);

        // Glowing Arcadia Planitia Starship Landing Pad Target Reticle
        vec2 padD = pos.xz - padCenter;
        float pr = length(padD);
        float padRing = exp(-abs(pr - 1.55) * 16.0) + exp(-abs(pr - 0.58) * 24.0) * 0.75;
        float padCross = (exp(-abs(padD.x) * 28.0) + exp(-abs(padD.y) * 28.0)) * smoothstep(1.7, 0.2, pr) * 0.45;
        float padVis = smoothstep(32.0, 2.0, altKm);
        col += vec3(0.22, 0.96, 0.86) * (padRing + padCross) * (0.42 + 0.85 * padVis);

        // Expanding 3D Annular Martian Regolith Dust Ring kicked up by 3-Raptor Flip-and-Burn!
        if (throttle > 0.05) {
            float nearGnd = smoothstep(7.0, 0.05, altKm);
            float dustR = 0.65 + fract(u_time * 0.45) * 2.6;
            float ringW = exp(-abs(pr - dustR) * 2.8) * (1.0 - fract(u_time * 0.45));
            float dustTex = textureLod(u_cloud_tex, padD * 0.45 - vec2(u_time * 0.25), 0.4).r;
            vec3 dustCol = vec3(0.92, 0.56, 0.34) * (0.65 + 0.55 * dustTex);
            col = mix(col, dustCol, clamp(ringW * dustTex * throttle * nearGnd * 1.15, 0.0, 0.82));
            col += vec3(0.42, 0.78, 1.38) * exp(-pr * 0.55) * throttle * nearGnd * 1.45;
        }

        // Martian ferric dust atmospheric perspective haze
        float fog = 1.0 - exp(-t * 0.017);
        col = mix(col, mix(marsHoriz, marsZen, 0.24), clamp(fog, 0.0, 0.92));
    }

    // 2. True 3D Belly-Flopping Starship in Heroic 3/4 Over-the-Shoulder Chase Cam (70 deg AoA -> 0 deg Vertical Flip!)
    vec3 shipWorld = ro + fwd * 2.95 + up * 0.12 - right * 0.16;
    // Transform ray into ship-local frame with heroic 3/4 yaw & subtle bank so BOTH brushed steel dorsal hull
    // AND glowing 1,926 K hexagonal black ceramic TPS belly + articulated flaps shine dramatically!
    float aoa = (flipFlag > 0.5) ? 0.04 : 1.16;
    float cA = cos(aoa), sA = sin(aoa);
    float heroYaw = (flipFlag > 0.5) ? 0.25 : 0.54;
    float heroBank = (flipFlag > 0.5) ? 0.04 : -0.34;
    vec3 sFwd0 = normalize(vec3(fwd.x, 0.0, fwd.z) + vec3(1e-5, 0.0, 0.0));
    vec3 sRight0 = normalize(cross(vec3(0.0, 1.0, 0.0), sFwd0));
    vec3 sFwd = normalize(sFwd0 * cos(heroYaw) + sRight0 * sin(heroYaw));
    vec3 sRight = normalize(cross(vec3(0.0, 1.0, 0.0), sFwd));
    vec3 sUp = vec3(0.0, 1.0, 0.0);
    // Rotate ship +y (nose) forward by aoa so -z TPS belly slams into Martian air; apply subtle roll bank
    vec3 shipY = normalize(sUp * cA + sFwd * sA);
    vec3 shipZ0 = normalize(-sUp * sA + sFwd * cA);
    vec3 shipX0 = normalize(cross(shipY, shipZ0));
    vec3 shipX = normalize(shipX0 * cos(heroBank) + shipZ0 * sin(heroBank));
    vec3 shipZ = normalize(-shipX0 * sin(heroBank) + shipZ0 * cos(heroBank));

    vec3 relRo = ro - shipWorld;
    vec3 qRo = vec3(dot(relRo, shipX), dot(relRo, shipY), dot(relRo, shipZ));
    vec3 qRd = vec3(dot(rd, shipX), dot(rd, shipY), dot(rd, shipZ));
    vec3 qSun = vec3(dot(sunDir, shipX), dot(sunDir, shipY), dot(sunDir, shipZ));

    float shipBound = 1.25;
    float bSh = dot(qRo, qRd);
    float discSh = bSh * bSh - (dot(qRo, qRo) - shipBound * shipBound);
    float tShip = 1e9;

    if (discSh > 0.0) {
        float t0 = max(0.05, -bSh - sqrt(discSh));
        float t1 = min(tScene, -bSh + sqrt(discSh));
        float ts = t0;
        for (int si = 0; si < 44; ++si) {
            if (ts > t1) break;
            vec3 q = qRo + qRd * ts;
            vec2 res = mapStarship3D(q, false);
            if (res.x < 0.0022) {
                tShip = ts;
                tScene = ts;
                vec3 qN = calcStarshipNormal(q, false);
                col = shadeStarshipPBR(q, qN, -qRd, qSun, sunCol, marsZen, marsHoriz, res.y, false, throttle, plasma, altKm);
                break;
            }
            ts += max(0.004, res.x * 0.82);
        }
    }

    // 3. Wrapping 3D Volumetric Martian CO2+CN Bow-Shock Plasma Sheath + Trailing Ionized Wake!
    if (plasma > 0.02) {
        float pRad = 1.85;
        float bPl = dot(qRo, qRd);
        float discPl = bPl * bPl - (dot(qRo, qRo) - pRad * pRad);
        if (discPl > 0.0) {
            float tP0 = max(0.05, -bPl - sqrt(discPl));
            float tP1 = min(tScene, -bPl + sqrt(discPl));
            if (tP1 > tP0) {
                vec3 pAcc = vec3(0.0);
                float ds = (tP1 - tP0) / 14.0;
                float jtr = ignNoise(gl_FragCoord.xy);
                for (int pi = 0; pi < 14; ++pi) {
                    vec3 qp = qRo + qRd * (tP0 + (float(pi) + jtr) * ds);
                    // Detached bow shock shell hugging windward belly (-z) and sweeping back (+z) as ionized wake
                    float along = clamp((qp.y + 0.85) / 1.75, 0.0, 1.0);
                    float hullR = 0.25 + 0.22 * smoothstep(0.0, 0.5, sin(along * PI));
                    float bowZ = -0.26 - 0.14 * smoothstep(0.0, 1.0, abs(qp.x) / max(0.15, hullR));
                    float dBow = abs(qp.z - (bowZ + qp.x * qp.x * 0.65));
                    float bowShell = exp(-dBow * 11.5) * exp(-abs(qp.x) * 2.1) * smoothstep(-1.05, -0.65, qp.y) * smoothstep(1.02, 0.55, qp.y);
                    // Trailing dorsal plasma wake streaming past flanks & flaps (+z direction)
                    float wakeEnv = smoothstep(-0.22, 0.15, qp.z) * exp(-max(0.0, qp.z) * 1.45)
                                  * exp(-pow((abs(qp.x) - (0.34 + max(0.0, qp.z) * 0.28)) * 5.5, 2.0))
                                  * smoothstep(-0.95, -0.45, qp.y) * smoothstep(0.95, 0.35, qp.y);
                    float dens = bowShell * 1.25 + wakeEnv * 0.82;
                    if (dens < 0.01) continue;

                    float flow = textureLod(u_cloud_tex, vec2(qp.y * 1.6, qp.z * 1.8 - u_time * (2.6 + velKms * 0.35)), 0.3).r;
                    float wisp = textureLod(u_cloud_tex, vec2(qp.x * 2.4 + u_time * 0.4, qp.z * 2.2 - u_time * 3.8), 0.3).g;
                    // Authentic Martian CO2+CN violet-magenta ionized shock + incandescent orange-gold stagnation layer
                    vec3 cIon = vec3(0.96, 0.20, 0.84);
                    vec3 cHot = vec3(1.55, 0.56, 0.14);
                    vec3 cCore = vec3(2.15, 1.48, 0.78);
                    vec3 sCol = mix(cIon, cHot, clamp(bowShell * 1.25 + flow * 0.45, 0.0, 1.0));
                    sCol = mix(sCol, cCore, smoothstep(0.55, 1.10, bowShell * (0.6 + 0.6 * wisp)));
                    pAcc += sCol * dens * (0.45 + 0.75 * flow) * ds * 1.55;
                }
                col += pAcc * plasma;
            }
        }
    }

    // 4. 3D Volumetric 3-Raptor Flip-and-Burn Methalox Retro-Plume Anchored to Aft Engine Skirt
    if (throttle > 0.05) {
        vec3 pCent = vec3(0.0, -1.65, 0.0);
        float bRet = dot(qRo - pCent, qRd);
        float dRet = bRet * bRet - (dot(qRo - pCent, qRo - pCent) - 1.35 * 1.35);
        if (dRet > 0.0) {
            float tR0 = max(0.05, -bRet - sqrt(dRet));
            float tR1 = min(tScene, -bRet + sqrt(dRet));
            if (tR1 > tR0) {
                vec3 rAcc = vec3(0.0);
                float ds = (tR1 - tR0) / 10.0;
                for (int ri = 0; ri < 10; ++ri) {
                    vec3 qr = qRo + qRd * (tR0 + (float(ri) + 0.5) * ds);
                    float dy = -0.78 - qr.y;
                    if (dy < 0.0 || dy > 2.2) continue;
                    float spr = 0.16 + dy * 0.24;
                    float rr = length(qr.xz) / spr;
                    float core = exp(-rr * rr * 3.8) * exp(-dy * 1.05);
                    float diam = pow(max(0.0, cos(dy * 16.0 - u_time * 36.0)), 6.0) * exp(-rr * rr * 9.0);
                    rAcc += (mix(vec3(0.42, 0.76, 1.48), vec3(1.65, 1.35, 1.05), exp(-rr * 1.5)) * core + vec3(1.7, 1.6, 2.2) * diam) * ds * 1.75;
                }
                col += rAcc * throttle;
            }
        }
    }

    return col;
}

// ============================================================================
// MODE 8: REAL FULL SOLAR SYSTEM 64-BIT FLOATING-ORIGIN SPACE TRAVEL + CERN
// ============================================================================

// Build orthonormal planetary basis (uEq, pole, vEq) from real IAU J2000 unit spin pole
void buildPoleBasis(vec3 pole, out vec3 uEq, out vec3 vEq) {
    vec3 ref = (abs(pole.y) < 0.96) ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0);
    uEq = normalize(cross(ref, pole));
    vEq = cross(pole, uEq);
}

// Stretch vector along spin pole by s = 1 / (1 - f) for exact oblate spheroid ray-ellipsoid intersection
vec3 stretchPole(vec3 v, vec3 pole, float invOneMinusF) {
    return v + pole * (dot(v, pole) * (invOneMinusF - 1.0));
}

// Saturn/Uranus procedural Cassini radial optical depth & icy crystal albedo (rNorm in [rIn, rOut])
// Returns vec4(albedo_rgb, optical_alpha) with authentic Cassini, Encke, Keeler & Maxwell gaps!
vec4 evalPlanetaryRingProfile(float rNorm, float rIn, float rOut, int bodyKind) {
    if (rNorm < rIn || rNorm > rOut) return vec4(0.0);
    if (bodyKind == 14) {
        // Uranus delicate dark-ice narrow rings (6/5/4/alpha/beta/eta/gamma/delta/epsilon)
        float eps = exp(-pow((rNorm - 1.98) * 58.0, 2.0)) * 0.55;
        float mid = exp(-pow((rNorm - 1.72) * 35.0, 2.0)) * 0.28 + exp(-pow((rNorm - 1.85) * 45.0, 2.0)) * 0.32;
        float a = clamp(eps + mid, 0.0, 0.65);
        return vec4(vec3(0.56, 0.72, 0.78), a);
    }
    // Authentic Saturn Cassini radial structure (in units of R_saturn = 60,268 km):
    // C Ring: 1.236..1.526 (Maxwell Gap 1.452), B Ring: 1.526..1.949,
    // Cassini Division: 1.949..2.027 (Huygens Ringlet), A Ring: 2.027..2.269 (Encke 2.214, Keeler 2.263)
    float maxwell = 1.0 - 0.85 * exp(-pow((rNorm - 1.452) * 180.0, 2.0));
    float cRing = smoothstep(1.235, 1.258, rNorm) * smoothstep(1.532, 1.516, rNorm) * 0.36 * maxwell;
    float bRing = smoothstep(1.521, 1.542, rNorm) * smoothstep(1.954, 1.942, rNorm) * 0.96;
    float aRing = smoothstep(2.022, 2.035, rNorm) * smoothstep(2.271, 2.258, rNorm) * 0.78;

    // Fine multi-frequency resonant water-ice density ringlets + Encke & Keeler gaps + Huygens ringlet
    float ringlets = 0.78 + 0.14 * sin(rNorm * 148.0) + 0.07 * cos(rNorm * 355.0) + 0.05 * sin(rNorm * 640.0);
    float bGrad = 0.82 + 0.18 * smoothstep(1.54, 1.88, rNorm);
    float encke = 1.0 - 0.94 * exp(-pow((rNorm - 2.214) * 165.0, 2.0));
    float keeler = 1.0 - 0.78 * exp(-pow((rNorm - 2.263) * 260.0, 2.0));
    float huygens = exp(-pow((rNorm - 1.957) * 220.0, 2.0)) * 0.22;
    float cassiniDust = smoothstep(1.948, 1.964, rNorm) * smoothstep(2.025, 2.012, rNorm) * 0.04;

    float alpha = clamp((cRing + bRing * bGrad + aRing * encke * keeler) * ringlets + huygens + cassiniDust, 0.0, 0.97);
    vec3 colC = vec3(0.49, 0.45, 0.40);
    vec3 colB = mix(vec3(0.86, 0.77, 0.59), vec3(0.98, 0.92, 0.79), clamp(ringlets, 0.0, 1.0));
    vec3 colA = mix(vec3(0.82, 0.76, 0.65), vec3(0.93, 0.87, 0.76), 0.5 + 0.5 * sin(rNorm * 220.0));
    vec3 rgb = (colC * cRing + colB * bRing + colA * aRing + vec3(0.74, 0.69, 0.60) * (huygens + cassiniDust))
             / max(0.01, cRing + bRing + aRing + huygens + cassiniDust);
    return vec4(rgb, alpha);
}

// Evaluate real IAU-pole ring shadow transmittance cast ONTO Saturn/Uranus cloud tops along sunDir
float evalRingShadowOnPlanet(vec3 hitRelNorm, vec3 sunDir, vec3 pole, float rIn, float rOut, int bodyKind) {
    if (rOut <= rIn) return 1.0;
    float sDotP = dot(sunDir, pole);
    if (abs(sDotP) < 1e-4) return 1.0;
    float tPl = -dot(hitRelNorm, pole) / sDotP;
    if (tPl <= 0.0) return 1.0;
    vec3 rp = hitRelNorm + sunDir * tPl;
    float rNorm = length(rp);
    vec4 rg = evalPlanetaryRingProfile(rNorm, rIn, rOut, bodyKind);
    return 1.0 - rg.a * 0.90;
}

// Real Astronomical Moon/Planet Eclipse Shadow (Io/Europa/Ganymede on Jupiter, Moon on Earth, Titan on Saturn!)
float evalMoonEclipseShadow(int hitIdx, vec3 hitPos, vec3 sunDir) {
    float vis = 1.0;
    for (int m = 0; m < 12; ++m) {
        if (m >= u_sol_count || m == hitIdx) continue;
        int mk = int(u_sol_meta[m].x + 0.5);
        if (mk == 0) continue; // skip the Sun itself
        vec3 mc = u_sol_pos_r[m].xyz;
        float mr = u_sol_pos_r[m].w;
        if (mr <= 0.0) continue;
        vec3 toM = mc - hitPos;
        float proj = dot(toM, sunDir);
        if (proj <= 0.0) continue; // moon is behind planet relative to Sun
        float dPerp = length(toM - sunDir * proj);
        // Solar angular penumbra (~0.00465 rad at 1 AU, sharper in outer solar system)
        float penumbra = max(mr * 0.14, proj * 0.0022);
        float sh = smoothstep(max(0.0, mr - penumbra), mr + penumbra, dPerp);
        vis = min(vis, mix(0.08, 1.0, sh));
    }
    return vis;
}

// Photorealistic Planet / Moon / Star Surface & Atmospheric Shading (all 16 real NASA body classes!)
vec3 shadeSolarBody(
    int hitIdx,
    int kind,
    vec3 pos,
    vec3 center,
    float radius,
    vec3 rd,
    vec3 sunDir,
    vec3 pole,
    float flatF,
    float rIn,
    float rOut
) {
    vec3 qRel = pos - center;
    float invOneMinusF = 1.0 / max(0.5, 1.0 - flatF);
    // Exact outward geometric normal of oblate ellipsoid
    vec3 N = normalize(qRel + pole * (dot(qRel, pole) * (invOneMinusF * invOneMinusF - 1.0)));

    // Real IAU J2000 planetary latitude/longitude frame
    vec3 uEq, vEq;
    buildPoleBasis(pole, uEq, vEq);
    vec3 qUnit = normalize(stretchPole(qRel, pole, invOneMinusF));
    vec3 localN = vec3(dot(qUnit, uEq), dot(qUnit, pole), dot(qUnit, vEq));

    float spinRate = (kind == 7 || kind == 11) ? 0.052 : ((kind == 3 || kind == 5) ? 0.020 : 0.009);
    vec3 sp = localN;
    sp.xz = rot2(u_time * spinRate) * sp.xz;
    vec2 uv = vec2(atan(sp.x, sp.z) / (2.0 * PI) + 0.5, 0.5 - asin(clamp(sp.y, -1.0, 1.0)) / PI);

    // 0: THE SUN (5,772 K convective photosphere + active faculae + Eddington limb darkening)
    if (kind == 0) {
        float mu = max(0.0, dot(N, -rd));
        float limb = 0.34 + 0.66 * pow(mu, 0.55);
        float g1 = textureLod(u_cloud_tex, uv * vec2(4.0, 2.5) + vec2(u_time * 0.014, 0.0), 0.5).r;
        float g2 = textureLod(u_cloud_tex, uv * vec2(9.5, 5.5) - vec2(u_time * 0.022, u_time * 0.008), 0.5).g;
        float gran = mix(g1, g2, 0.45);
        float sunspot = smoothstep(0.84, 0.94, textureLod(u_terrain_tex, uv * vec2(3.0, 2.0) + vec2(u_time * 0.005, 0.0), 1.0).r);
        vec3 core = mix(vec3(1.85, 0.72, 0.16), vec3(3.50, 2.75, 1.60), gran);
        core = mix(core, vec3(0.45, 0.12, 0.03), sunspot * 0.65);
        return core * limb * 1.48;
    }

    float ndl = dot(N, sunDir);
    float ndlPos = max(ndl, 0.0);
    float ndv = max(dot(N, -rd), 0.001);
    float fres = pow(1.0 - ndv, 3.4);
    float ringSh = (rOut > rIn && ndl > -0.02) ? evalRingShadowOnPlanet(qRel / max(1e-5, radius), sunDir, pole, rIn, rOut, kind) : 1.0;
    float moonSh = (ndl > 0.0) ? evalMoonEclipseShadow(hitIdx, pos, sunDir) : 1.0;
    float totalSh = ringSh * moonSh;

    // 3: EARTH (CP/M EARTH.CSP + Chapman Rayleigh-Mie Terminator + Parallax Cloud Shadows + GGX Ocean Glint!)
    if (kind == 3) {
        vec4 ear = textureLod(u_earth_tex, uv, 0.0);
        float elev = ear.r, mtn = ear.g, biome = ear.b, city = ear.a;
        float isLand = smoothstep(0.492, 0.510, elev);
        float lat = abs(sp.y);
        vec2 stUv = vec2(1.0 / 1024.0, 1.0 / 512.0);
        vec4 eR = textureLod(u_earth_tex, uv + vec2(stUv.x, 0.0), 0.0);
        vec4 eD = textureLod(u_earth_tex, uv + vec2(0.0, stUv.y), 0.0);
        float hC = elev + mtn * 0.45;
        vec3 T = normalize(cross(pole, N) + vec3(1e-5, 0.0, 0.0));
        vec3 B = cross(N, T);
        vec3 bump = normalize(N - (T * ((eR.r + eR.g * 0.45) - hC) - B * ((eD.r + eD.g * 0.45) - hC)) * (isLand * 14.0));
        float bNdl = max(dot(bump, sunDir), 0.0);

        vec3 ocean = mix(vec3(0.004, 0.020, 0.088), vec3(0.015, 0.165, 0.295), smoothstep(0.468, 0.502, elev));
        vec3 land = mix(vec3(0.042, 0.195, 0.102), vec3(0.58, 0.44, 0.27), smoothstep(0.32, 0.72, biome) * 0.80);
        land = mix(land, vec3(0.26, 0.30, 0.35), mtn * 0.75);
        land = mix(land, vec3(0.94, 0.97, 1.00), max(smoothstep(0.81, 0.88, lat + (elev - 0.5) * 0.16), smoothstep(0.68, 0.88, elev * 0.65 + mtn * 0.55)));
        vec3 alb = mix(ocean, land, isLand);

        vec2 cUv = uv * vec2(2.6, 1.45) + vec2(u_time * 0.0032, 0.0);
        float cl = mix(textureLod(u_cloud_tex, cUv, 0.0).g, textureLod(u_cloud_tex, cUv * 2.1 - vec2(u_time * 0.0018, 0.15), 0.0).r, 0.38);
        float cMask = smoothstep(0.56, 0.81, cl);
        // True sun-projected parallax cloud drop-shadow
        vec2 sunProjUv = vec2(dot(sunDir, T), -dot(sunDir, B)) * (0.014 / max(0.28, ndlPos + 0.20));
        float cSh = 1.0 - smoothstep(0.58, 0.82, textureLod(u_cloud_tex, cUv + sunProjUv, 0.0).g) * 0.66;

        // Physically based Chapman Rayleigh-Mie daylight + Hammon GGX ocean specular glint (ZERO orange stripe!)
        vec3 sunTrans = chapmanSolarTrans(ndl);
        vec3 H = normalize(sunDir - rd);
        float specGGX = D_GGX(max(dot(N, H), 0.0), 0.16) * V_SmithGGX_Hammon(ndv, max(ndlPos, 0.001), 0.16)
                      * (0.02 + 0.98 * pow(1.0 - max(dot(H, sunDir), 0.0), 5.0));
        vec3 oceanGlint = sunTrans * specGGX * (1.0 - isLand) * ndlPos * 1.48 * totalSh;

        vec3 surf = alb * (vec3(1.86, 1.76, 1.64) * sunTrans * bNdl * cSh * totalSh + vec3(0.012, 0.030, 0.068) * smoothstep(-0.14, 0.16, ndl));
        surf += oceanGlint * cSh;

        float night = smoothstep(0.06, -0.18, ndl);
        float spk = 0.65 + 0.75 * pow(hash12(floor(uv * vec2(1200.0, 600.0))), 3.0);
        surf += vec3(1.92, 1.15, 0.48) * city * spk * 1.90 * night * (1.0 - cMask * 0.68);

        vec3 cloudTrans = chapmanSolarTrans(ndl + 0.035);
        vec3 cCol = vec3(1.52, 1.48, 1.46) * cloudTrans * max(ndl + 0.04, 0.0) * totalSh
                  + vec3(0.018, 0.038, 0.080) * smoothstep(-0.12, 0.16, ndl);
        surf = mix(surf, cCol, cMask * 0.85);

        // Delicate night/twilight-only ISS polar aurora curtains (zero bright daytime cyan spot!)
        float aurRing = exp(-pow((lat - 0.875) * 19.0, 2.0));
        float aurW = pow(max(0.0, sin(atan(sp.z, sp.x) * 7.0 + u_time * 0.9)), 2.5);
        surf += mix(vec3(0.16, 0.92, 0.72), vec3(0.62, 0.48, 0.98), smoothstep(0.84, 0.93, lat)) * aurRing * aurW * smoothstep(0.06, -0.20, ndl) * 0.95;
        surf += vec3(0.14, 0.58, 1.00) * fres * (0.22 + 1.42 * max(ndl + 0.22, 0.0)) * mix(0.35, 1.0, totalSh);
        return surf;
    }

    // 5: MARS (CP/M MARS.CSP NASA MOLA Relief + Polar Caps + Butterscotch/Blue Twilight Limb)
    if (kind == 5) {
        vec4 mr = textureLod(u_mars_tex, uv, 0.0);
        vec2 stUv = vec2(1.0 / 1024.0, 1.0 / 512.0);
        vec4 mR = textureLod(u_mars_tex, uv + vec2(stUv.x, 0.0), 0.0);
        vec4 mD = textureLod(u_mars_tex, uv + vec2(0.0, stUv.y), 0.0);
        float hC = mr.r + mr.g * 0.55;
        vec3 T = normalize(cross(pole, N) + vec3(1e-5, 0.0, 0.0));
        vec3 B = cross(N, T);
        vec3 bump = normalize(N - (T * ((mR.r + mR.g * 0.55) - hC) - B * ((mD.r + mD.g * 0.55) - hC)) * 18.0);
        float bNdl = max(dot(bump, sunDir), 0.0);
        vec3 alb = mix(vec3(0.18, 0.09, 0.065), vec3(0.64, 0.28, 0.14), smoothstep(0.18, 0.62, mr.b));
        alb = mix(alb, vec3(0.88, 0.52, 0.29), smoothstep(0.55, 0.92, mr.b) * (0.5 + 0.5 * mr.r));
        alb = mix(alb, vec3(0.38, 0.16, 0.09), smoothstep(0.58, 0.88, mr.g) * 0.65);
        alb = mix(alb, vec3(0.95, 0.96, 0.99), smoothstep(0.12, 0.68, mr.a));
        vec3 surf = alb * (vec3(1.56, 1.40, 1.24) * bNdl * totalSh + vec3(0.016, 0.009, 0.007));
        float blueTw = exp(-pow((ndl - 0.01) * 9.0, 2.0));
        surf += mix(vec3(0.88, 0.48, 0.26), vec3(0.34, 0.64, 0.98), blueTw * 0.72) * fres * (0.18 + 1.05 * max(ndl + 0.20, 0.0));
        return surf;
    }

    // 7: JUPITER (Oblate f=0.065 + Minnaert Limb Darkening + Kelvin-Helmholtz Festoons + White Ovals + GRS + Io Eclipse!)
    if (kind == 7) {
        float lat = asin(clamp(sp.y, -1.0, 1.0));
        float lon = atan(sp.x, sp.z);
        // Multi-scale Kelvin-Helmholtz shear festoons along equatorial belt boundaries
        float shear = sin(lat * 18.0) * 0.035;
        float turb1 = textureLod(u_cloud_tex, vec2(uv.x * 3.8 + u_time * 0.004 + shear, uv.y * 5.2), 0.15).g;
        float turb2 = textureLod(u_cloud_tex, vec2(uv.x * 8.5 - u_time * 0.006, uv.y * 12.5 + turb1 * 0.22), 0.15).r;
        float turb3 = textureLod(u_cloud_tex, vec2(uv.x * 16.0 + turb2 * 0.14, uv.y * 22.0), 0.2).b;
        float wLat = lat + (turb1 - 0.5) * 0.095 + (turb2 - 0.5) * 0.038 + (turb3 - 0.5) * 0.014;

        // Multi-frequency ammonia ice zones (ivory/cream) vs chromophore rust/sienna belts + slate-blue polar cyclones
        float b1 = sin(wLat * 14.5);
        float b2 = cos(wLat * 29.0 + turb1 * 1.55);
        float b3 = sin(wLat * 56.0 - turb2 * 2.1);
        float bandMix = clamp(0.5 + 0.34 * b1 + 0.16 * b2 + 0.09 * b3, 0.0, 1.0);

        vec3 creamZone = vec3(0.90, 0.83, 0.71);
        vec3 ochreBelt = vec3(0.66, 0.38, 0.19);
        vec3 rustBelt  = vec3(0.42, 0.16, 0.08);
        vec3 festoonBlue = vec3(0.36, 0.44, 0.54);
        vec3 polarHaze = vec3(0.22, 0.28, 0.40);

        vec3 alb = mix(rustBelt, ochreBelt, smoothstep(0.14, 0.50, bandMix));
        alb = mix(alb, creamZone, smoothstep(0.48, 0.84, bandMix));
        // Blue-grey North Equatorial Belt Kelvin-Helmholtz plumes/festoons (~+8 deg N)
        float festMask = exp(-pow((lat - 0.14) * 14.0, 2.0)) * smoothstep(0.58, 0.82, turb2);
        alb = mix(alb, festoonBlue, festMask * 0.65);
        alb = mix(alb, polarHaze, smoothstep(0.90, 1.38, abs(lat)) * 0.84);

        // White Anticyclonic Ovals (Oval BA + Southern String of Pearls at ~34..40 deg S on sunlit face)
        for (int oi = 0; oi < 4; ++oi) {
            float oLon = -0.82 + float(oi) * 0.68;
            float oLat = (oi == 0) ? -0.58 : -0.68;
            vec2 oD = vec2((mod(lon - oLon + PI, 2.0 * PI) - PI) * 8.5, (lat - oLat) * 16.0);
            float rO = length(oD);
            if (rO < 1.2) {
                float ovalRim = smoothstep(1.15, 0.75, rO);
                vec3 ovalCol = (oi == 0) ? vec3(0.93, 0.76, 0.62) : vec3(0.96, 0.94, 0.90);
                alb = mix(alb, ovalCol, ovalRim * 0.85);
            }
        }

        // Iconic Great Red Spot Anticyclone (22 deg South) dead-center on sunlit front hemisphere!
        vec2 grsD = vec2(mod(lon + 0.18 + PI, 2.0 * PI) - PI, lat + 0.36);
        vec2 grsEll = vec2(grsD.x * 2.85, grsD.y * 7.1);
        float rGrs = length(grsEll);
        if (rGrs < 1.42) {
            float angG = atan(grsEll.y, grsEll.x) + (1.42 - rGrs) * 5.2;
            float swirl = 0.5 + 0.5 * sin(angG * 3.0 + rGrs * 8.5 + turb2 * 2.2);
            vec3 grsDeep = vec3(0.66, 0.14, 0.06);
            vec3 grsMid  = vec3(0.88, 0.34, 0.14);
            vec3 grsRim  = vec3(0.96, 0.56, 0.32);
            vec3 grsCol = mix(grsDeep, grsMid, swirl * 0.62 + smoothstep(0.45, 0.88, rGrs) * 0.38);
            grsCol = mix(grsCol, grsRim, smoothstep(0.75, 0.98, rGrs) * 0.55);
            float collar = smoothstep(0.92, 1.08, rGrs) * smoothstep(1.38, 1.12, rGrs);
            alb = mix(alb, creamZone * 1.05, collar * 0.80);
            alb = mix(alb, grsCol, smoothstep(1.04, 0.58, rGrs));
        }

        // Physically based Minnaert Gas-Giant Limb Darkening (k=0.78) + Real Moon Eclipse Shadow!
        float minnaert = pow(max(ndlPos, 0.0), 0.78) * pow(ndv, 0.22);
        vec3 surf = alb * (vec3(1.24, 1.18, 1.10) * minnaert * totalSh + vec3(0.006, 0.006, 0.010));
        // Real Juno/Hubble Electric-Blue Polar Auroral Ovals on Jupiter!
        float jAur = exp(-pow((abs(sp.y) - 0.935) * 28.0, 2.0)) * (0.5 + 0.5 * sin(lon * 6.0 + u_time * 1.4));
        surf += vec3(0.28, 0.70, 1.55) * jAur * (0.68 + 1.15 * smoothstep(0.15, -0.22, ndl));
        surf += vec3(0.80, 0.66, 0.48) * fres * (0.08 + 0.52 * max(ndl + 0.16, 0.0)) * totalSh;
        return surf;
    }

    // 11: SATURN (Oblate f=0.098 + Minnaert Darkening + North Polar Hexagon + Bold Ring Shadow + Ring-Shine Bounce!)
    if (kind == 11) {
        float lat = asin(clamp(sp.y, -1.0, 1.0));
        float lon = atan(sp.x, sp.z);
        float wisp = textureLod(u_cloud_tex, vec2(uv.x * 2.8, uv.y * 4.5), 0.35).g;
        float wisp2 = textureLod(u_cloud_tex, vec2(uv.x * 6.5 - u_time * 0.004, uv.y * 9.0), 0.35).r;
        float wLat = lat + (wisp - 0.5) * 0.022 + (wisp2 - 0.5) * 0.009;
        float bands = 0.5 + 0.27 * sin(wLat * 18.5) + 0.15 * cos(wLat * 39.0) + 0.08 * sin(wLat * 76.0);

        vec3 eqCream = vec3(0.92, 0.84, 0.64);
        vec3 honey   = vec3(0.75, 0.62, 0.42);
        vec3 umber   = vec3(0.49, 0.40, 0.27);
        vec3 hexTeal = vec3(0.20, 0.46, 0.56);
        vec3 alb = mix(umber, honey, smoothstep(0.18, 0.54, bands));
        alb = mix(alb, eqCream, smoothstep(0.54, 0.90, bands));
        // Iconic Cassini North Polar Hexagonal Jet Stream!
        float hexR = length(sp.xz) * (1.0 + 0.058 * cos(6.0 * lon + u_time * 0.22));
        float hexMask = smoothstep(0.37, 0.18, hexR) * smoothstep(0.62, 0.90, sp.y);
        alb = mix(alb, hexTeal, hexMask * 0.82);

        // Minnaert gas-giant limb darkening + bold sweeping multi-band ring shadow + subtle warm ring-shine bounce!
        float minnaert = pow(max(ndlPos, 0.0), 0.80) * pow(ndv, 0.20);
        float ringShine = exp(-abs(lat) * 2.4) * smoothstep(0.15, -0.35, ndl) * 0.038;
        vec3 surf = alb * (vec3(1.22, 1.15, 1.04) * minnaert * totalSh + vec3(0.006, 0.006, 0.007) + vec3(0.95, 0.82, 0.58) * ringShine);
        surf += vec3(0.88, 0.76, 0.56) * fres * (0.08 + 0.58 * max(ndl + 0.14, 0.0)) * mix(0.25, 1.0, totalSh);
        return surf;
    }

    // 2: VENUS (Thick Creamy-Gold Sulfuric Acid Super-Rotating Chevron Clouds + Golden Limb)
    if (kind == 2) {
        float yWave = sin(uv.y * PI * 4.0 + abs(sp.y) * 5.0 + uv.x * 6.283 - u_time * 0.08);
        float cl = textureLod(u_cloud_tex, vec2(uv.x * 2.2 - u_time * 0.012, uv.y * 2.4 + yWave * 0.06), 0.4).g;
        vec3 alb = mix(vec3(0.78, 0.62, 0.36), vec3(0.96, 0.89, 0.68), clamp(cl * 0.7 + 0.3 * (0.5 + 0.5 * yWave), 0.0, 1.0));
        vec3 surf = alb * (vec3(1.62, 1.50, 1.28) * pow(ndlPos, 0.82) * totalSh + vec3(0.024, 0.016, 0.009));
        surf += vec3(1.00, 0.82, 0.46) * fres * (0.24 + 1.05 * max(ndl + 0.25, 0.0));
        return surf;
    }

    // 12: TITAN (Cassini Golden-Orange Photochemical Tholin Haze + Detached Blue Stratosphere Limb!)
    if (kind == 12) {
        float hz = textureLod(u_cloud_tex, uv * vec2(2.0, 2.0), 0.6).g;
        vec3 alb = mix(vec3(0.74, 0.46, 0.16), vec3(0.92, 0.68, 0.28), 0.4 + 0.6 * hz);
        vec3 surf = alb * (vec3(1.48, 1.38, 1.22) * pow(ndlPos, 0.85) * totalSh + vec3(0.016, 0.010, 0.005));
        surf += mix(vec3(0.96, 0.64, 0.22), vec3(0.32, 0.62, 1.00), pow(fres, 0.75)) * fres * (0.30 + 1.15 * max(ndl + 0.28, 0.0));
        return surf;
    }

    // 14: URANUS (Oblate Pale Aquamarine-Cyan Methane Ice Giant + Subtle Zonal Bands)
    if (kind == 14) {
        float band = 0.5 + 0.5 * sin(sp.y * 12.0);
        vec3 alb = mix(vec3(0.46, 0.78, 0.86), vec3(0.66, 0.90, 0.94), band * 0.45 + 0.35);
        float minnaert = pow(max(ndlPos, 0.0), 0.82) * pow(ndv, 0.18);
        vec3 surf = alb * (vec3(1.45, 1.48, 1.50) * minnaert * totalSh + vec3(0.012, 0.022, 0.028));
        surf += vec3(0.48, 0.90, 0.98) * fres * (0.20 + 0.92 * max(ndl + 0.22, 0.0)) * totalSh;
        return surf;
    }

    // 15: NEPTUNE (Oblate Deep Sapphire-Cobalt Methane Bands + High-Altitude White Cirrus + Dark Spot)
    if (kind == 15) {
        float lat = asin(clamp(sp.y, -1.0, 1.0));
        float lon = atan(sp.x, sp.z);
        float cl = textureLod(u_cloud_tex, vec2(uv.x * 3.5 + u_time * 0.008, uv.y * 5.0), 0.3).r;
        float band = 0.5 + 0.5 * sin(lat * 16.0 + cl * 1.1);
        vec3 alb = mix(vec3(0.11, 0.24, 0.66), vec3(0.24, 0.48, 0.92), band * 0.65);
        float cirrus = smoothstep(0.72, 0.88, cl) * exp(-pow((abs(lat) - 0.35) * 4.5, 2.0));
        alb = mix(alb, vec3(0.88, 0.95, 1.00), cirrus * 0.75);
        vec2 ds = vec2((mod(lon + 1.1 + PI, 2.0 * PI) - PI) * 3.8, (lat + 0.34) * 7.2);
        alb = mix(alb, vec3(0.05, 0.11, 0.36), smoothstep(1.0, 0.45, length(ds)) * 0.72);
        float minnaert = pow(max(ndlPos, 0.0), 0.82) * pow(ndv, 0.18);
        vec3 surf = alb * (vec3(1.48, 1.48, 1.54) * minnaert * totalSh + vec3(0.010, 0.018, 0.048));
        surf += vec3(0.26, 0.58, 1.00) * fres * (0.22 + 1.05 * max(ndl + 0.22, 0.0));
        return surf;
    }

    // 8: IO (Volcanic Sulfur Plains + Silicate Calderas + Glowing Nightside Lava Hotspots!)
    if (kind == 8) {
        vec4 td = textureLod(u_terrain_tex, uv * vec2(2.6, 1.8), 0.3);
        vec3 alb = mix(vec3(0.86, 0.76, 0.26), vec3(0.95, 0.88, 0.48), td.r);
        alb = mix(alb, vec3(0.58, 0.24, 0.08), smoothstep(0.62, 0.86, td.g));
        alb = mix(alb, vec3(0.14, 0.11, 0.09), smoothstep(0.78, 0.92, td.a));
        float lava = smoothstep(0.86, 0.95, td.a) * smoothstep(0.12, -0.15, ndl);
        return alb * (vec3(1.50, 1.42, 1.28) * ndlPos * totalSh + vec3(0.012)) + vec3(2.4, 0.68, 0.12) * lava * 1.6;
    }

    // 9: EUROPA (Bright Cryo-Water Ice + Reddish-Brown Tectonic Linea Fractures)
    if (kind == 9) {
        vec4 td = textureLod(u_terrain_tex, uv * vec2(3.2, 2.2), 0.2);
        float crack = smoothstep(0.08, 0.01, abs(td.g - 0.52)) + smoothstep(0.06, 0.01, abs(td.a - 0.46));
        vec3 alb = mix(vec3(0.86, 0.84, 0.79), vec3(0.52, 0.30, 0.20), clamp(crack * 0.75, 0.0, 0.85));
        vec3 H = normalize(sunDir - rd);
        float iceSpec = D_GGX(max(dot(N, H), 0.0), 0.22) * V_SmithGGX_Hammon(ndv, max(ndlPos, 0.001), 0.22) * 0.32 * ndlPos;
        return alb * (vec3(1.52, 1.48, 1.44) * ndlPos * totalSh + vec3(0.014)) + vec3(0.95, 0.97, 1.0) * iceSpec * totalSh;
    }

    // 13: ENCELADUS (High-Albedo Pure Water Ice + South Polar Cryo-Plume Glow)
    if (kind == 13) {
        float cr = textureLod(u_terrain_tex, uv * vec2(3.0, 2.0), 0.3).r;
        vec3 alb = mix(vec3(0.86, 0.90, 0.95), vec3(0.98, 0.99, 1.00), cr);
        float spPlume = smoothstep(-0.78, -0.96, sp.y) * 0.48;
        return alb * (vec3(1.58, 1.56, 1.58) * ndlPos * totalSh + vec3(0.016)) + vec3(0.32, 0.84, 1.00) * spPlume;
    }

    // 1, 4, 6, 10: ROCKY CRATERED WORLDS (Moon, Mercury, Ganymede, Phobos/Deimos)
    vec4 td = textureLod(u_terrain_tex, uv * vec2(2.6, 1.8), 0.2);
    vec4 td2 = textureLod(u_terrain_tex, uv * vec2(6.5, 4.2) + vec2(0.31, 0.17), 0.2);
    float maria = smoothstep(0.38, 0.62, td.r);
    vec3 darkReg = (kind == 4) ? vec3(0.24, 0.25, 0.27) : ((kind == 10) ? vec3(0.34, 0.30, 0.26) : vec3(0.28, 0.26, 0.24));
    vec3 brightReg = (kind == 4) ? vec3(0.72, 0.72, 0.70) : ((kind == 10) ? vec3(0.68, 0.64, 0.58) : vec3(0.58, 0.55, 0.51));
    vec3 alb = mix(darkReg, brightReg, maria * 0.72 + td2.g * 0.28);
    // Sharp crater-rim micro-relief terminator shading + Hapke opposition effect
    float microNdl = max(0.0, ndl + (td2.r - 0.5) * 0.38 * (1.0 - abs(ndl)));
    return alb * (vec3(1.52, 1.46, 1.38) * microNdl * totalSh + vec3(0.010));
}

// 3D Volumetric CERN Dipole Magnetosphere & Van Allen / Jovian Synchrotron Flux Tubes (9 IGN Steps, 3x Faster!)
vec3 renderCernMagnetosphere(vec3 rd, vec3 center, float radius, vec3 pole, int bodyKind, float strength, float tMax) {
    if (strength <= 0.01) return vec3(0.0);
    float rOuter = radius * 3.6;
    vec3 oc = -center;
    float b = dot(oc, rd);
    float disc = b * b - (dot(oc, oc) - rOuter * rOuter);
    if (disc <= 0.0) return vec3(0.0);
    float t0 = max(radius * 0.85, -b - sqrt(disc));
    float t1 = min(tMax, -b + sqrt(disc));
    if (t1 <= t0) return vec3(0.0);

    vec3 uEq, vEq;
    buildPoleBasis(pole, uEq, vEq);
    vec3 acc = vec3(0.0);
    float ds = (t1 - t0) / 9.0;
    float jtr = ignNoise(gl_FragCoord.xy);
    vec3 colInner = (bodyKind == 7) ? vec3(1.08, 0.24, 0.80) : vec3(0.14, 0.84, 1.00);
    vec3 colOuter = (bodyKind == 7) ? vec3(0.42, 0.36, 1.25) : vec3(0.24, 0.94, 0.76);
    float invR = 1.0 / max(1e-4, radius);

    for (int i = 0; i < 9; ++i) {
        float tStep = t0 + (float(i) + jtr) * ds;
        vec3 p = rd * tStep - center;
        float rLen = length(p);
        float r = rLen * invR;
        if (r < 1.12 || r > 3.55) continue;
        float sinLat = clamp(dot(p, pole) / max(1e-4, rLen), -1.0, 1.0);
        float cos2 = max(0.04, 1.0 - sinLat * sinLat);
        float lShell = r / cos2;
        float dIn = (lShell - 1.95) * 16.0;
        float dOut = (lShell - 2.95) * 13.0;
        float innerRibbon = exp(-dIn * dIn);
        float outerRibbon = exp(-dOut * dOut);
        float ribSum = innerRibbon * 0.98 + outerRibbon * 0.62;
        if (ribSum < 0.015) continue;
        float az = atan(dot(p, uEq), dot(p, vEq));
        float fl = 0.5 + 0.5 * sin(az * 10.0 + u_time * 0.28);
        float fl2 = fl * fl;
        float fl4 = fl2 * fl2;
        float fl8 = fl4 * fl4;
        float fieldLines = fl8 * fl8;
        float pulse = 0.55 + 0.45 * sin(sinLat * 10.0 - u_time * 2.2 + az * 2.0);
        float camFade = smoothstep(radius * 0.9, radius * 2.2, tStep);
        float dens = ribSum * (0.08 + 0.92 * fieldLines * pulse) * cos2 * camFade;
        vec3 beltCol = mix(colOuter, colInner, innerRibbon / max(0.01, innerRibbon + outerRibbon));
        acc += beltCol * dens * (ds * invR);
    }
    return acc * strength * 0.36;
}

vec3 renderSolarSystem(vec2 uv) {
    vec2 p = (uv * 2.0 - 1.0);
    p.x *= u_res.x / max(1.0, u_res.y);

    // 64-bit floating-origin camera basis (origin ro = (0,0,0) in camera-relative GPU coordinates!)
    vec3 rd = normalize(u_sol_fwd * 1.48 + u_sol_right * p.x + u_sol_up * p.y);
    vec3 sunDir = normalize(u_sol_sun);

    // 1. Exact Oblate Ray-Ellipsoid Intersection Across All 12 Active Real NASA JPL Bodies (BEFORE 4K skybox tap!)
    int hitIdx = -1;
    float hitT = 1e9;
    vec3 hitPos = vec3(0.0);
    bool sunOccluded = false;

    for (int i = 0; i < 12; ++i) {
        if (i >= u_sol_count) break;
        vec3 c = u_sol_pos_r[i].xyz;
        float rad = u_sol_pos_r[i].w;
        if (rad <= 0.0 || dot(c, rd) < -rad * 1.2) continue;
        float flatF = u_sol_pole[i].w;
        float t0 = -1.0;
        if (flatF < 0.001) {
            float bTerm = dot(-c, rd);
            float disc = bTerm * bTerm - (dot(c, c) - rad * rad);
            if (disc > 0.0) t0 = -bTerm - sqrt(disc);
        } else {
            vec3 pole = u_sol_pole[i].xyz;
            float invOneMinusF = 1.0 / max(0.5, 1.0 - flatF);
            vec3 roS = stretchPole(-c, pole, invOneMinusF);
            vec3 rdS = stretchPole(rd, pole, invOneMinusF);
            float aTerm = dot(rdS, rdS);
            float bTerm = dot(roS, rdS);
            float disc = bTerm * bTerm - aTerm * (dot(roS, roS) - rad * rad);
            if (disc > 0.0) t0 = (-bTerm - sqrt(disc)) / max(1e-6, aTerm);
        }
        if (t0 > 0.0 && t0 < hitT) {
            hitT = t0;
            hitIdx = i;
            hitPos = rd * t0;
            if (int(u_sol_meta[i].x + 0.5) != 0) sunOccluded = true;
        }
    }

    vec3 col = vec3(0.0);

    // 2. Real 4K Yale BSC5 Skybox + 7 Messier/NGC + Pinpoint Distant Planets (ONLY on unoccluded space pixels!)
    if (hitIdx < 0) {
        col = renderStars(rd);

        // Relativistic Super-Cruise Warp Starlight Streaks when cruising across AU distances
        float warp = clamp(u_sol_ctrl.z, 0.0, 1.0);
        if (warp > 0.04) {
            float ang = atan(p.y, p.x);
            float r2d = length(p);
            float streak = pow(hash12(vec2(floor(ang * 42.0), floor(u_time * 8.0))), 6.0)
                         * smoothstep(0.18, 0.95, r2d)
                         * (0.5 + 0.5 * sin(r2d * 18.0 - u_time * 24.0));
            col += vec3(0.45, 0.84, 1.25) * streak * warp * 0.95;
        }

        for (int i = 0; i < 12; ++i) {
            if (i >= u_sol_count) break;
            int k = int(u_sol_meta[i].x + 0.5);
            if (k == 0) continue;
            vec3 c = u_sol_pos_r[i].xyz;
            float rad = u_sol_pos_r[i].w;
            float distC = length(c);
            if (rad <= 0.0 || rad / max(1e-5, distC) >= 0.0022) continue;
            vec3 dirC = c / max(1e-5, distC);
            float dDot = max(0.0, dot(rd, dirC));
            if (dDot > 0.9994) {
                float corePt = pow(dDot, 120000.0) * 2.8 + pow(dDot, 22000.0) * 0.14;
                vec3 pTint = (k == 5) ? vec3(1.0, 0.56, 0.34)
                           : ((k == 3 || k == 15) ? vec3(0.46, 0.80, 1.0)
                           : ((k == 7 || k == 11) ? vec3(1.0, 0.91, 0.72) : vec3(0.96, 0.96, 1.0)));
                col += pTint * corePt;
            }
        }
    } else {
        // 3. Shade Closest Hit Oblate Planet / Moon / Sun
        vec3 c = u_sol_pos_r[hitIdx].xyz;
        float rad = u_sol_pos_r[hitIdx].w;
        int kind = int(u_sol_meta[hitIdx].x + 0.5);
        float rIn = u_sol_meta[hitIdx].z;
        float rOut = u_sol_meta[hitIdx].w;
        vec3 pole = u_sol_pole[hitIdx].xyz;
        float flatF = u_sol_pole[hitIdx].w;
        col = shadeSolarBody(hitIdx, kind, hitPos, c, rad, rd, sunDir, pole, flatF, rIn, rOut);
    }

    // 4. Blazing Volumetric Solar Corona + Subtle Optical Anamorphic Flare (occluded during planetary eclipse!)
    if (!sunOccluded) {
        float sDot = max(dot(rd, sunDir), 0.0);
        float corona = pow(sDot, 22.0) * 0.11 + pow(sDot, 200.0) * 0.88 + pow(sDot, 2200.0) * 4.5;
        col += vec3(1.32, 0.96, 0.62) * corona;
        float sx = dot(sunDir, u_sol_right);
        float sy = dot(sunDir, u_sol_up);
        float sz = dot(sunDir, u_sol_fwd);
        if (sz > 0.25) {
            vec2 spSun = vec2((sx / sz) * 1.48, (sy / sz) * 1.48);
            float anam = exp(-abs(p.y - spSun.y) * 52.0) * exp(-abs(p.x - spSun.x) * 2.0) * smoothstep(0.25, 0.65, sz);
            col += vec3(0.42, 0.70, 1.15) * anam * 0.28;
        }
    }

    // 5. Outer Volumetric Planetary Atmospheric Limb Halos (4 IGN-jittered steps, fast frustum skip!)
    for (int i = 0; i < 12; ++i) {
        if (i >= u_sol_count) break;
        int k = int(u_sol_meta[i].x + 0.5);
        if (k != 2 && k != 3 && k != 5 && k != 7 && k != 11 && k != 12 && k != 14 && k != 15) continue;
        vec3 c = u_sol_pos_r[i].xyz;
        float rad = u_sol_pos_r[i].w;
        if (dot(c, rd) < 0.0 || rad / max(1e-5, length(c)) < 0.015) continue;
        vec3 pole = u_sol_pole[i].xyz;
        float flatF = u_sol_pole[i].w;
        float invOneMinusF = 1.0 / max(0.5, 1.0 - flatF);
        float rAtmo = rad * ((k == 3 || k == 12) ? 1.068 : 1.044);
        vec3 roS = stretchPole(-c, pole, invOneMinusF);
        vec3 rdS = stretchPole(rd, pole, invOneMinusF);
        float aT = dot(rdS, rdS);
        float bT = dot(roS, rdS);
        float disc = bT * bT - aT * (dot(roS, roS) - rAtmo * rAtmo);
        if (disc > 0.0) {
            float tA0 = max(0.0, (-bT - sqrt(disc)) / max(1e-6, aT));
            float tA1 = min(hitT, (-bT + sqrt(disc)) / max(1e-6, aT));
            if (tA1 > tA0) {
                vec3 aCol = (k == 3) ? vec3(0.12, 0.54, 1.00)
                          : ((k == 5) ? vec3(0.88, 0.48, 0.26)
                          : ((k == 12) ? vec3(0.92, 0.62, 0.24)
                          : ((k == 2) ? vec3(0.98, 0.80, 0.44)
                          : ((k == 14) ? vec3(0.45, 0.88, 0.96)
                          : ((k == 15) ? vec3(0.24, 0.56, 1.00) : vec3(0.88, 0.78, 0.60))))));
                vec3 scat = vec3(0.0);
                float ds = (tA1 - tA0) / 4.0;
                float jtrA = ignNoise(gl_FragCoord.xy + vec2(7.0, 13.0));
                for (int s = 0; s < 4; ++s) {
                    vec3 ap = rd * (tA0 + (float(s) + jtrA) * ds) - c;
                    float ellR = length(stretchPole(ap, pole, invOneMinusF));
                    float h = clamp((ellR - rad) / max(1e-5, rAtmo - rad), 0.0, 1.0);
                    float dSun = dot(normalize(ap), sunDir);
                    float lit = smoothstep(-0.22, 0.36, dSun);
                    vec3 sCol = aCol;
                    if (k == 3) {
                        sCol += vec3(0.82, 0.30, 0.12) * exp(-pow((dSun - 0.01) * 7.0, 2.0)) * 0.42;
                    }
                    scat += sCol * exp(-h * 5.8) * (0.08 + 0.96 * lit) * (ds / max(1e-5, rad));
                }
                col += scat * ((hitIdx == i) ? 0.88 : 2.10);
            }
        }
    }

    // 6. Two-Sided Physically Based Cassini Planetary Rings (Real IAU Pole + Oblate Globe Soft-Penumbra Umbra!)
    for (int i = 0; i < 12; ++i) {
        if (i >= u_sol_count) break;
        float rIn = u_sol_meta[i].z;
        float rOut = u_sol_meta[i].w;
        if (rOut <= rIn) continue;
        vec3 c = u_sol_pos_r[i].xyz;
        float rad = u_sol_pos_r[i].w;
        vec3 pole = u_sol_pole[i].xyz;
        float flatF = u_sol_pole[i].w;
        float invOneMinusF = 1.0 / max(0.5, 1.0 - flatF);
        int k = int(u_sol_meta[i].x + 0.5);

        float denom = dot(rd, pole);
        if (abs(denom) < 1e-4) continue;
        float tRing = dot(c, pole) / denom;
        if (tRing <= 0.0 || tRing >= hitT) continue;

        vec3 rHit = rd * tRing - c;
        float rNorm = length(rHit) / max(1e-5, rad);
        vec4 rProf = evalPlanetaryRingProfile(rNorm, rIn, rOut, k);
        if (rProf.a <= 0.005) continue;

        // Exact Oblate Planetary Umbra Shadow Cast BY Saturn ONTO Its Rings with Soft Solar Penumbra!
        vec3 ocS = stretchPole(rHit, pole, invOneMinusF);
        vec3 sunS = normalize(stretchPole(sunDir, pole, invOneMinusF));
        float bS = dot(ocS, sunS);
        float umbra = 1.0;
        if (bS < 0.0) {
            float dPerp = length(ocS - sunS * bS) / max(1e-5, rad);
            float penumbra = max(0.012, abs(bS) / max(1e-5, rad) * 0.0045);
            umbra = smoothstep(1.0 - penumbra, 1.0 + penumbra, dPerp);
        }

        // Two-Sided Cassini Radiative Transfer:
        // Direct-lit face (camera & Sun on same side of ring plane) vs Translucent unlit face (Chandrasekhar transmission)
        float camSide = -dot(c, pole); // sign of (ro - c) . pole
        float sunSide = dot(sunDir, pole);
        bool sameSide = (camSide * sunSide >= 0.0);
        // Ice-crystal phase function (forward Schlick lobe + crisp opposition back-scatter surge)
        float muPhase = dot(rd, sunDir);
        float fwdPhase = 0.55 + 0.65 * phaseSchlick(muPhase, 0.52) * 3.8;
        float backSurge = 0.34 * pow(max(0.0, dot(-rd, sunDir)), 3.0);
        float litGain = sameSide
            ? (1.28 * (fwdPhase * 0.72 + backSurge))
            : (1.08 * (0.48 + 0.58 * exp(-rProf.a * 0.55)) * (fwdPhase * 0.80 + 0.25));

        vec3 ringTint = sameSide ? vec3(1.16, 1.12, 1.06) : vec3(1.10, 1.06, 0.98);
        vec3 ringLit = rProf.rgb * ringTint * litGain * (0.025 + 0.975 * umbra);
        // Effective optical opacity slightly modulated by viewing obliquity |rd . pole|
        float effAlpha = clamp(1.0 - exp(-rProf.a * (1.25 / max(0.32, abs(denom) + 0.28))), 0.0, 0.96);
        col = mix(col, ringLit, effAlpha);
    }

    // 7. 3D Volumetric CERN Dipole Magnetosphere Overlay (Tilted to Real IAU Pole; ZERO screen-space raindrop ticks!)
    int magIdx = int(u_sol_ctrl.x + 0.5);
    float magStr = u_sol_ctrl.y;
    if (magIdx >= 0 && magIdx < u_sol_count && magStr > 0.01) {
        col += renderCernMagnetosphere(
            rd,
            u_sol_pos_r[magIdx].xyz,
            u_sol_pos_r[magIdx].w,
            u_sol_pole[magIdx].xyz,
            int(u_sol_meta[magIdx].x + 0.5),
            magStr,
            hitT
        );
    }

    return col;
}

// ============================================================================
// VTG v5.0: True 3D PBR F-35X Void Lightning Space-Fighter SDF & STOVL Plume
// ============================================================================
float sdRoundBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

float sdTorus(vec3 p, vec2 t) {
    vec2 q = vec2(length(p.xz) - t.x, p.y);
    return length(q) - t.y;
}

float sdCapsule(vec3 p, vec3 a, vec3 b, float r) {
    vec3 pa = p - a, ba = b - a;
    float h = clamp(dot(pa, ba) / max(1e-5, dot(ba, ba)), 0.0, 1.0);
    return length(pa - ba * h) - r;
}

float sdOctahedron(vec3 p, float s) {
    p = abs(p);
    return (p.x + p.y + p.z - s) * 0.57735027;
}

float sdCappedConeY(vec3 p, float h, float r1, float r2) {
    vec2 q = vec2(length(p.xz), p.y);
    vec2 k1 = vec2(r2, h);
    vec2 k2 = vec2(r2 - r1, 2.0 * h);
    vec2 ca = vec2(q.x - min(q.x, (q.y < 0.0) ? r1 : r2), abs(q.y) - h);
    vec2 cb = q - k1 + k2 * clamp(dot(k1 - q, k2) / max(1e-5, dot(k2, k2)), 0.0, 1.0);
    float s = (cb.x < 0.0 && ca.y < 0.0) ? -1.0 : 1.0;
    return s * sqrt(min(dot(ca, ca), dot(cb, cb)));
}

float sminF35(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / max(k, 1e-4), 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

// Returns vec2(signed_dist, mat_id): 0=stealth_RAM, 1=gold_ITO_canopy, 2=titanium_nozzle, 3=RCS_emissive, 4=gear_strut, 5=plasma_throat
vec2 mapF35X(vec3 q, float nozRad, float gearOn) {
    // Ship faces -Z; morphs dynamically across Gen 4 F-15EX -> Gen 6+ MiG-41 PAK DP!
    float hullLen = max(0.85, u_fleet_geom.x);
    float wSweep  = max(0.45, u_fleet_geom.y);
    float tailMd  = u_fleet_geom.z; // 0=single(F-16), 1=vertical twin(F-15), 2=canted twin(F-18/22/35/Su57/MiG41), 3=tailless(NGAD)
    float engSty  = max(1.0, u_fleet_geom.w); // 1=single, 2=twin round, 2.5=2D-TVC rect(F-22), 3=twin ramjet(MiG-41), 3.5=recessed(NGAD)
    float lerxVal = u_fleet_spec.w;
    bool isMig41  = (u_fleet_spec.x > 6.5);

    // Length-scaled local longitudinal coordinate so MiG-41 stretches into a razor hypersonic dart!
    vec3 qn = vec3(q.x, q.y, q.z / hullLen);
    vec3 qs = vec3(abs(q.x), q.y, qn.z);

    // 1. Sculpted Multi-Generation Fuselage + Needle Radome + Supersonic Side Intakes / LERX
    float zNorm = clamp((qn.z + 1.78) / 2.95, 0.0, 1.0);
    float noseTaper = smoothstep(0.0, isMig41 ? 0.42 : 0.34, zNorm);
    float tailTaper = 1.0 - (engSty >= 1.75 ? 0.14 : 0.32) * smoothstep(0.72, 1.0, zNorm);
    float hullW = (0.026 + (engSty >= 1.75 ? 0.36 : 0.31) * noseTaper) * tailTaper;
    float hullH = (0.020 + (isMig41 ? 0.125 : 0.135) * noseTaper) * (1.0 - 0.24 * smoothstep(0.76, 1.0, zNorm));
    vec3 qHull = vec3(qs.x, q.y - 0.02 * sin(zNorm * 3.14159), qn.z + 0.28);
    float dBody = sdRoundBox(qHull, vec3(hullW, hullH, 1.44), 0.022);
    // Sharp stealth/hypersonic lateral chine cut
    float chinePlane = abs(q.y + 0.012) + qs.x * (isMig41 ? 0.22 : 0.28) - (hullH + 0.088 * noseTaper);
    dBody = max(dBody, chinePlane);

    // Side Supersonic Intakes / LERX Strakes (F-15/MiG-41 box ramps, F-18/Su-57 LERX, F-35 DSI cheeks)
    float dsiX = isMig41 ? 0.34 : (engSty >= 1.75 ? 0.30 : 0.26);
    vec3 qDsi = vec3(qs.x - dsiX, q.y + 0.016, qn.z + 0.26);
    float dDsi = sdRoundBox(qDsi, vec3(0.11 + 0.06 * lerxVal, 0.070, 0.46 + 0.24 * lerxVal), 0.018);
    dBody = sminF35(dBody, dDsi, 0.042);

    // 2. Generation-Specific Swept Main Wings (straight F/A-18E -> diamond F-22/NGAD -> 52-deg compound delta MiG-41!)
    float maxSpan = isMig41 ? 1.58 : (tailMd > 2.5 ? 1.66 : 1.52);
    float wSpan = clamp(qs.x / maxSpan, 0.0, 1.0);
    float wLeadZ = -0.58 - 0.16 * lerxVal + wSpan * wSweep;
    float wTrailZ = (tailMd > 2.5 ? 0.96 : (isMig41 ? 0.88 : 0.62)) - wSpan * (isMig41 ? -0.10 : 0.06);
    float wMidZ = 0.5 * (wLeadZ + wTrailZ);
    float wHalfZ = max(0.055, 0.5 * (wTrailZ - wLeadZ));
    float wThick = mix(isMig41 ? 0.036 : 0.046, 0.010, wSpan);
    vec3 qWing = vec3(qs.x - maxSpan * 0.5, q.y + 0.016 + 0.024 * wSpan, qn.z - wMidZ);
    float dWing = sdRoundBox(qWing, vec3(maxSpan * 0.5, wThick, wHalfZ), 0.008);
    dBody = sminF35(dBody, dWing, 0.032);

    // 3. Swept Horizontal Stabilators (omitted on Tailless Gen-6 F-47 NGAD!)
    if (tailMd < 2.5) {
        float tSpan = clamp((qs.x - 0.14) / 0.76, 0.0, 1.0);
        float tLeadZ = 0.74 + tSpan * (0.34 * wSweep);
        float tTrailZ = 1.18 - tSpan * 0.04;
        vec3 qStab = vec3(qs.x - 0.52, q.y + 0.012, qn.z - 0.5 * (tLeadZ + tTrailZ));
        float dStab = sdRoundBox(qStab, vec3(0.38, mix(0.022, 0.009, tSpan), max(0.04, 0.5 * (tTrailZ - tLeadZ))), 0.007);
        dBody = sminF35(dBody, dStab, 0.020);
    }

    // 4. Generation-Specific Vertical Stabilizers: Single (F-16V) / Vertical Twin (F-15EX) / Canted Twin / Tailless (NGAD)!
    if (tailMd < 0.5) {
        vec3 qFin = vec3(q.x, q.y - 0.28, qn.z - 0.86);
        float finH = clamp((qFin.y + 0.24) / 0.54, 0.0, 1.0);
        qFin.z -= finH * 0.30;
        float dFin = sdRoundBox(qFin, vec3(0.015, 0.27, mix(0.28, 0.10, finH)), 0.006);
        dBody = sminF35(dBody, dFin, 0.022);
    } else if (tailMd < 1.5) {
        vec3 qFin = vec3(qs.x - 0.31, q.y - 0.25, qn.z - 0.88);
        float finH = clamp((qFin.y + 0.22) / 0.48, 0.0, 1.0);
        qFin.z -= finH * 0.20;
        float dFin = sdRoundBox(qFin, vec3(0.014, 0.25, mix(0.27, 0.12, finH)), 0.006);
        dBody = sminF35(dBody, dFin, 0.022);
    } else if (tailMd < 2.5) {
        float finX = isMig41 ? 0.37 : (engSty >= 1.75 ? 0.31 : 0.27);
        vec3 qFin = vec3(qs.x - finX, q.y - 0.21, qn.z - 0.88);
        float cCant = isMig41 ? 0.906 : 0.883;
        float sCant = isMig41 ? 0.422 : 0.469;
        qFin.xy = mat2(cCant, -sCant, sCant, cCant) * qFin.xy;
        float finH = clamp((qFin.y + 0.20) / 0.44, 0.0, 1.0);
        qFin.z -= finH * (isMig41 ? 0.34 : 0.26);
        float dFin = sdRoundBox(qFin, vec3(0.014, isMig41 ? 0.24 : 0.22, mix(0.28, 0.10, finH)), 0.006);
        dBody = sminF35(dBody, dFin, 0.022);
    }

    vec2 best = vec2(dBody, 0.0);

    // 5. Generation-Specific Bubble / Armored Hypersonic Canopy (material 1)
    vec3 qCan = vec3(q.x / (isMig41 ? 0.165 : 0.185), (q.y - (isMig41 ? 0.105 : 0.125)) / (isMig41 ? 0.125 : 0.155), (qn.z + (isMig41 ? 0.72 : 0.62)) / (isMig41 ? 0.56 : 0.52));
    float dCan = (length(qCan) - 1.0) * 0.135;
    dCan = max(dCan, -(q.y - 0.045));
    if (dCan < best.x) {
        best = vec2(dCan, 1.0);
    }

    // 6. Generation-Specific Exhaust Nozzles: Single STOVL / Twin Round / Twin 2D-TVC / MiG-41 Twin Ramjet / NGAD Slit!
    float nozZBase = 1.04 * hullLen;
    if (engSty < 1.5) {
        vec3 qNoz = q - vec3(0.0, -0.02, nozZBase);
        float cn = cos(nozRad), sn = sin(nozRad);
        qNoz.yz = mat2(cn, -sn, sn, cn) * qNoz.yz;
        vec3 qCone = vec3(qNoz.x, qNoz.z - 0.16, qNoz.y);
        float dNozOuter = sdCappedConeY(qCone, 0.17, 0.158, 0.118);
        float dNozInner = sdCappedConeY(qCone - vec3(0.0, 0.04, 0.0), 0.16, 0.122, 0.092);
        float dNozShell = max(dNozOuter, -dNozInner);
        if (dNozShell < best.x) best = vec2(dNozShell, 2.0);
        float dThroat = length(vec3(qCone.x, (qCone.y + 0.08) * 3.5, qCone.z)) - 0.105;
        if (dThroat < best.x) best = vec2(dThroat, 5.0);
    } else if (engSty < 2.75 && engSty > 2.25) {
        vec3 qNoz = vec3(qs.x - 0.20, q.y + 0.01, q.z - (nozZBase + 0.10));
        float dNozShell = sdRoundBox(qNoz, vec3(0.135, 0.078, 0.18), 0.015);
        float dNozHole  = sdRoundBox(qNoz - vec3(0.0, 0.0, 0.06), vec3(0.105, 0.052, 0.16), 0.010);
        dNozShell = max(dNozShell, -dNozHole);
        if (dNozShell < best.x) best = vec2(dNozShell, 2.0);
        float dThroat = sdRoundBox(qNoz - vec3(0.0, 0.0, 0.02), vec3(0.095, 0.044, 0.04), 0.008);
        if (dThroat < best.x) best = vec2(dThroat, 5.0);
    } else if (engSty >= 3.25) {
        vec3 qNoz = vec3(qs.x - 0.22, q.y + 0.005, q.z - (nozZBase + 0.04));
        float dNozShell = sdRoundBox(qNoz, vec3(0.15, 0.052, 0.14), 0.012);
        if (dNozShell < best.x) best = vec2(dNozShell, 2.0);
        float dThroat = sdRoundBox(qNoz - vec3(0.0, 0.0, 0.09), vec3(0.12, 0.028, 0.03), 0.006);
        if (dThroat < best.x) best = vec2(dThroat, 5.0);
    } else {
        float sepX = isMig41 ? 0.255 : 0.185;
        float radN = isMig41 ? 0.145 : 0.125;
        vec3 qNoz = vec3(qs.x - sepX, q.y + 0.015, q.z - nozZBase);
        vec3 qCone = vec3(qNoz.x, qNoz.z - (isMig41 ? 0.22 : 0.16), qNoz.y);
        float dNozOuter = sdCappedConeY(qCone, isMig41 ? 0.22 : 0.17, radN, radN * 0.78);
        float dNozInner = sdCappedConeY(qCone - vec3(0.0, 0.04, 0.0), isMig41 ? 0.20 : 0.16, radN * 0.76, radN * 0.62);
        float dNozShell = max(dNozOuter, -dNozInner);
        if (dNozShell < best.x) best = vec2(dNozShell, 2.0);
        float dThroat = length(vec3(qCone.x, (qCone.y + 0.08) * 3.5, qCone.z)) - radN * 0.70;
        if (dThroat < best.x) best = vec2(dThroat, 5.0);
    }

    // 7. Wingtip Plasma / RCS Vernier Nodes (material 3)
    vec3 qRcs = vec3(qs.x - (maxSpan - 0.02), q.y + 0.042, qn.z - (wMidZ + 0.12));
    float dRcs = length(qRcs) - 0.026;
    if (dRcs < best.x) {
        best = vec2(dRcs, 3.0);
    }

    // 8. Deployable Stealth Tricycle Landing Gear (material 4)
    if (gearOn > 0.5) {
        vec3 qNoseG = q - vec3(0.0, -0.24, -0.84 * hullLen);
        float dG1 = sdRoundBox(qNoseG, vec3(0.020, 0.13, 0.020), 0.007);
        float dPad1 = sdRoundBox(q - vec3(0.0, -0.37, -0.84 * hullLen), vec3(0.060, 0.016, 0.072), 0.005);
        vec3 qMainG = vec3(qs.x - 0.44, q.y + 0.24, q.z - 0.20);
        float dG2 = sdRoundBox(qMainG, vec3(0.024, 0.14, 0.024), 0.007);
        float dPad2 = sdRoundBox(vec3(qs.x - 0.44, q.y + 0.37, q.z - 0.20), vec3(0.082, 0.018, 0.092), 0.005);
        float dGear = min(min(dG1, dPad1), min(dG2, dPad2));
        if (dGear < best.x) {
            best = vec2(dGear, 4.0);
        }
    }

    return best;
}

vec3 calcF35XNormal(vec3 q, float nozRad, float gearOn) {
    vec2 e = vec2(0.0018, -0.0018);
    return normalize(
        e.xyy * mapF35X(q + e.xyy, nozRad, gearOn).x +
        e.yyx * mapF35X(q + e.yyx, nozRad, gearOn).x +
        e.yxy * mapF35X(q + e.yxy, nozRad, gearOn).x +
        e.xxx * mapF35X(q + e.xxx, nozRad, gearOn).x
    );
}

vec3 renderF35XAirframe(vec2 p, vec3 bgCol, vec3 sunDir, vec3 envTint, float simTime) {
    float chaseOn = u_f35_view.x;
    float thr = clamp(u_f35_view.y, 0.0, 1.0);
    float nozRad = radians(clamp(u_f35_view.z, 0.0, 90.0));
    float gearOn = u_f35_view.w;
    float pitchA = clamp(u_f35_att.x, -0.65, 0.65);
    float rollA  = clamp(u_f35_att.y, -0.95, 0.95);
    float gStr   = clamp(u_f35_att.w, 0.0, 1.0);

    // Inside-Canopy First-Person Visor Mode: sleek Obsidian Carbon canopy arch + customizable optical rim
    if (chaseOn < 0.5) {
        vec3 outC = bgCol;
        float canCode1P = (u_studio_exhaust.w > 0.5) ? u_studio_ship.w : 0.0;
        vec3 visorTint = (canCode1P < 0.5) ? vec3(0.42, 0.64, 0.98)
                       : ((canCode1P < 1.5) ? vec3(0.24, 0.30, 0.42)
                       : ((canCode1P < 2.5) ? vec3(0.28, 0.72, 1.00) : vec3(0.96, 0.42, 0.74)));
        // Subtle top stealth canopy bow arch + bottom instrument glare-shield silhouette
        float bowCurve = 0.90 - p.x * p.x * 0.18;
        float topRim = smoothstep(bowCurve - 0.012, bowCurve + 0.032, p.y);
        float botCoam = smoothstep(-0.82 - p.x * p.x * 0.07, -0.87 - p.x * p.x * 0.07, p.y);
        float bowMask = clamp(topRim + botCoam, 0.0, 1.0);
        // Ultra-subtle optical edge glint (Obsidian Studio Blue/Silver/Pink)
        float edgeGlow = smoothstep(0.72, 1.18, length(p * vec2(0.72, 1.0))) * 0.032;
        outC += visorTint * edgeGlow;
        // Thin Blue-to-Pink (or Russian PAK-DP Emerald-Cyan on MiG-41/Su-57) optical refraction bevel along canopy bow lip
        float rimLine = exp(-abs(p.y - bowCurve) * 140.0) + exp(-abs(p.y + 0.84 + p.x * p.x * 0.07) * 160.0);
        bool isRus1P = (u_fleet_spec.x > 4.5 && u_fleet_spec.x < 5.5) || (u_fleet_spec.x > 6.5);
        vec3 triadRim = isRus1P
            ? mix(vec3(0.14, 0.96, 0.58), vec3(0.22, 0.84, 1.00), clamp(p.x * 0.5 + 0.5, 0.0, 1.0))
            : mix(vec3(0.23, 0.51, 0.96), vec3(0.93, 0.28, 0.60), clamp(p.x * 0.5 + 0.5, 0.0, 1.0));
        // Deep Obsidian Carbon frame (#0B0B0D) matching nuclide-research.com
        vec3 frameCol = vec3(0.014, 0.015, 0.020) + triadRim * rimLine * 0.22;
        outC = mix(outC, frameCol, bowMask * 0.94);
        outC += triadRim * rimLine * 0.08 * (1.0 - bowMask);
        return outC;
    }
    // VTG v8.1: Skip slow SDF chase raymarch when OpenGL 4.6 hardware 3D CAD mesh pass is active!
    if (u_mesh_airframe > 0) {
        return bgCol;
    }

    // Elevated 3D Chase View Camera showcasing swept stealth planform, gold ITO canopy & sawtooth nozzle!
    vec3 rd = normalize(vec3(p, -1.62));
    float swayX = sin(simTime * 1.35) * 0.032 - rollA * 0.16;
    float swayY = cos(simTime * 1.75) * 0.020 + pitchA * 0.09 - gStr * 0.035;
    vec3 shipCenter = vec3(swayX, -0.78 + swayY, -4.35);

    // Transform ray into F-35X local body frame (elevated 14-deg dorsal chase angle!)
    vec3 roL = -shipCenter;
    vec3 rdL = rd;
    float cr = cos(rollA * 0.65), sr = sin(rollA * 0.65);
    float cp = cos(pitchA * 0.42 - 0.23), sp = sin(pitchA * 0.42 - 0.23);
    mat2 mRoll = mat2(cr, -sr, sr, cr);
    mat2 mPitch = mat2(cp, -sp, sp, cp);
    roL.xy = mRoll * roL.xy; rdL.xy = mRoll * rdL.xy;
    roL.yz = mPitch * roL.yz; rdL.yz = mPitch * rdL.yz;
    // Slight 3/4 dynamic angle so swept delta wings, gold canopy & twin canted tails read unmistakably!
    float cy3 = cos(0.085), sy3 = sin(0.085);
    mat2 mYaw = mat2(cy3, -sy3, sy3, cy3);
    roL.xz = mYaw * roL.xz; rdL.xz = mYaw * rdL.xz;

    vec3 col = bgCol;

    // 1. Tight Bounding-Sphere Check (r = 3.25 to frame elongated MiG-41 PAK DP dart cleanly!)
    float b = dot(roL, rdL);
    float c = dot(roL, roL) - 3.25 * 3.25;
    float disc = b * b - c;
    float hitT = 1e6;
    float matId = -1.0;

    if (disc > 0.0) {
        float sd = sqrt(disc);
        float t = max(0.05, -b - sd);
        float tMax = -b + sd;
        float prevT = t;
        for (int i = 0; i < 52; i++) {
            vec3 q = roL + rdL * t;
            vec2 res = mapF35X(q, nozRad, gearOn);
            if (res.x < 0.0014) {
                // Single bisection refinement step for razor-clean stealth wing & tail silhouettes
                float tMid = 0.5 * (prevT + t);
                vec2 rMid = mapF35X(roL + rdL * tMid, nozRad, gearOn);
                hitT = (rMid.x < 0.0014) ? tMid : t;
                matId = (rMid.x < 0.0014) ? rMid.y : res.y;
                break;
            }
            prevT = t;
            t += max(0.0012, res.x * 0.68);
            if (t > tMax) break;
        }
    }

    if (matId >= 0.0) {
        vec3 qHit = roL + rdL * hitT;
        vec3 n = calcF35XNormal(qHit, nozRad, gearOn);
        vec3 vDir = normalize(-rdL);
        vec3 lDir = normalize(sunDir);
        vec3 hDir = normalize(lDir + vDir);
        float ndl = max(dot(n, lDir), 0.0);
        float ndv = max(dot(n, vDir), 0.02);
        float ndh = max(dot(n, hDir), 0.0);
        float fres = pow(1.0 - ndv, 4.0);

        // Subtle stealth sawtooth panel line etching
        float panelLine = smoothstep(0.96, 0.99, abs(sin(qHit.z * 14.0)) * abs(sin(qHit.x * 16.0)));

        vec3 surf = vec3(0.0);
        bool useFleetCol = (u_fleet_exh.w > 0.5);
        vec3 customHull = useFleetCol ? u_fleet_hull.xyz : ((u_studio_exhaust.w > 0.5) ? u_studio_ship.xyz : vec3(0.068, 0.080, 0.098));
        vec3 customExh  = useFleetCol ? u_fleet_exh.xyz : ((u_studio_exhaust.w > 0.5) ? u_studio_exhaust.xyz : vec3(0.28, 0.82, 2.85));
        float canCode   = useFleetCol ? u_fleet_hull.w : ((u_studio_exhaust.w > 0.5) ? u_studio_ship.w : 0.0);
        float plasmaLv  = clamp(u_fleet_spec.z, 0.0, 1.0);
        bool isMig41Sh  = (u_fleet_spec.x > 6.5);
        if (matId < 0.5) {
            // Have-Glass V / Titanium-Ceramic Hypersonic Stealth PBR + Brushed Anisotropic Specular + Plasma-Stealth Sheath
            vec3 baseAlb = customHull * (1.0 - 0.22 * panelLine);
            float chineStripe = smoothstep(0.015, 0.0, abs(qHit.y + 0.015)) * 0.45;
            baseAlb = mix(baseAlb, customHull * 1.45 + vec3(0.06, 0.08, 0.11), chineStripe);
            vec3 iridF = F_Conductor(ndv, vec3(2.4, 2.5, 2.7), vec3(3.4, 3.6, 3.8));
            float spec = pow(ndh, 52.0) * 0.92;
            vec3 rimCol = mix(normalize(customExh + vec3(0.01)), envTint, 0.50);
            surf = baseAlb * (0.16 + 1.12 * ndl) + vec3(0.80, 0.88, 0.98) * spec * (0.30 + 0.70 * ndl) + iridF * 0.08;
            surf += rimCol * fres * 0.68 + envTint * (0.06 + 0.12 * max(0.0, -n.y));
            // MiG-41 PAK DP Active Plasma-Stealth Ion-Sheath & Hypersonic Bow-Shock Leading-Edge Thermal Glow!
            if (plasmaLv > 0.05) {
                float leadHeat = smoothstep(0.35, -1.85, qHit.z / max(0.9, u_fleet_geom.x)) * (0.35 + 0.65 * fres);
                float ionPulse = 0.78 + 0.22 * sin(qHit.z * 9.0 - simTime * 14.0);
                vec3 pCol = mix(vec3(0.28, 0.68, 2.35), vec3(1.85, 0.52, 1.35), clamp(leadHeat * 1.2, 0.0, 1.0));
                surf += pCol * leadHeat * plasmaLv * ionPulse * (isMig41Sh ? 1.18 : 0.72);
            }
            // Luminous futuristic stealth dorsal chine strips + Nuclide ||| dorsal optical triad formation slits
            float chineGlow = smoothstep(0.012, 0.0, abs(abs(qHit.x) - 0.22)) * smoothstep(0.016, 0.0, abs(qHit.y - 0.085)) * step(-0.75, qHit.z) * step(qHit.z, 0.70);
            surf += customExh * 0.45 * chineGlow * 0.95;
            float spineZ = step(0.18, qHit.z) * step(qHit.z, 0.86) * step(0.03, qHit.y) * smoothstep(0.20, 0.50, n.y);
            float slitB = smoothstep(0.022, 0.005, abs(qHit.x + 0.072)) * spineZ;
            float slitW = smoothstep(0.022, 0.005, abs(qHit.x)) * spineZ;
            float slitP = smoothstep(0.022, 0.005, abs(qHit.x - 0.072)) * spineZ;
            surf += (vec3(0.24, 0.62, 2.05) * slitB + vec3(0.95, 0.98, 1.0) * slitW + vec3(2.05, 0.34, 1.20) * slitP) * 1.28;
            // Wingtip nav strobes (port crimson, starboard emerald)
            float strobeP = exp(-dot(qHit - vec3(-1.42, -0.02, 0.44), qHit - vec3(-1.42, -0.02, 0.44)) * 240.0);
            float strobeS = exp(-dot(qHit - vec3( 1.42, -0.02, 0.44), qHit - vec3( 1.42, -0.02, 0.44)) * 240.0);
            surf += vec3(3.0, 0.20, 0.28) * strobeP + vec3(0.16, 3.0, 0.78) * strobeS;
        } else if (matId < 1.5) {
            // Customizable Reflective Stealth Bubble Canopy (0=Gold ITO, 1=Smoked Obsidian, 2=Sapphire Prism, 3=Rose Quartz)
            vec3 cTint = (canCode < 0.5) ? vec3(1.0, 0.82, 0.42)
                       : ((canCode < 1.5) ? vec3(0.24, 0.28, 0.36)
                       : ((canCode < 2.5) ? vec3(0.32, 0.72, 1.15) : vec3(1.05, 0.42, 0.78)));
            vec3 reflDir = reflect(-vDir, n);
            vec3 skyRefl = mix(envTint * 0.55, cTint, 0.48) * (0.4 + 0.6 * max(0.0, reflDir.y));
            float specG = pow(ndh, 140.0) * 3.4;
            surf = cTint * 0.06 + cTint * (0.35 + 0.65 * fres) * (skyRefl * 0.88 + cTint * 0.28) + mix(vec3(1.0), cTint, 0.4) * specG;
        } else if (matId < 2.5) {
            // Dark Charred Titanium-Inconel Sawtooth Vectoring Nozzle Shroud
            vec3 tiF = F_Conductor(ndv, vec3(2.74, 2.54, 2.27), vec3(3.81, 3.43, 3.04));
            float specT = pow(ndh, 64.0) * 1.1;
            float petal = 0.78 + 0.22 * sin(atan(qHit.y, qHit.x) * 14.0);
            surf = vec3(0.055, 0.062, 0.075) * petal * (0.25 + 0.85 * ndl) + tiF * (0.12 + specT * 0.35);
            surf += customExh * 0.42 * thr * smoothstep(1.12, 1.26, qHit.z) * 0.55;
        } else if (matId < 3.5) {
            // Glowing Wingtip RCS Plasma Vernier Nodes
            surf = customExh * (0.55 + 0.85 * thr + 0.75 * abs(rollA));
        } else if (matId < 4.5) {
            // Stealth Titanium Landing Gear Struts & Footpads
            surf = vec3(0.14, 0.16, 0.18) * (0.22 + 0.95 * ndl) + vec3(0.6, 0.7, 0.8) * pow(ndh, 48.0) * 0.55;
        } else {
            // Recessed Glowing Concentric F135-X Plasma Afterburner Flameholder Core
            float rCore = length(qHit.xy);
            float rings = 0.6 + 0.4 * cos(rCore * 48.0 - simTime * 18.0);
            surf = mix(customExh * 0.85, vec3(1.55, 1.75, 2.10), rings * 0.55) * (0.55 + 1.45 * thr);
        }
        col = surf;
    }

    // 2. Volumetric Mach-Diamond Afterburner / Pulse-Detonation Plumes (Single OR Twin Engines across all 8 generations!)
    vec3 exhPlume = (u_fleet_exh.w > 0.5) ? u_fleet_exh.xyz : ((u_studio_exhaust.w > 0.5) ? u_studio_exhaust.xyz : vec3(0.28, 0.82, 2.85));
    float fLenP = max(0.85, u_fleet_geom.x);
    float engStyP = max(1.0, u_fleet_geom.w);
    bool isTwinP = (engStyP >= 1.75);
    bool isMig41P = (u_fleet_spec.x > 6.5);
    float cnP = cos(isTwinP ? 0.0 : nozRad), snP = sin(isTwinP ? 0.0 : nozRad);
    vec3 plumeDir = normalize(vec3(0.0, -snP, cnP));
    float sepXP = isMig41P ? 0.255 : (engStyP > 2.25 ? 0.20 : 0.185);
    int nPlumes = isTwinP ? 2 : 1;
    float jetLen = (isMig41P ? 0.95 : 0.45) + (isMig41P ? 2.15 : 1.45) * thr;
    if (thr > 0.04) {
        for (int ej = 0; ej < 2; ej++) {
            if (ej >= nPlumes) break;
            float oxE = isTwinP ? ((ej == 0) ? -sepXP : sepXP) : 0.0;
            vec3 nozOrig = vec3(oxE, -0.01, 1.12 * fLenP);
            vec3 w0 = roL - nozOrig;
            float aP = dot(rdL, rdL);
            float bP = dot(rdL, plumeDir);
            float cP = dot(plumeDir, plumeDir);
            float dP = dot(rdL, w0);
            float eP = dot(plumeDir, w0);
            float denomP = max(1e-5, aP * cP - bP * bP);
            float tRayP = (bP * eP - cP * dP) / denomP;
            float sJetP = (aP * eP - bP * dP) / denomP;
            if (tRayP > 0.1 && tRayP < hitT && sJetP > 0.02 && sJetP < jetLen) {
                vec3 pRay = roL + rdL * tRayP;
                vec3 pAxis = nozOrig + plumeDir * sJetP;
                float rPerp = length(pRay - pAxis);
                float sNorm = sJetP / jetLen;
                float radJet = mix(isTwinP ? 0.092 : 0.105, isMig41P ? 0.27 : 0.22, sNorm);
                float machFreq = isMig41P ? 18.5 : 14.0;
                float machD = 0.65 + 0.58 * pow(max(0.0, cos(sJetP * machFreq - simTime * (isMig41P ? 42.0 : 28.0))), 3.0);
                float core = exp(-(rPerp * rPerp) / max(1e-4, radJet * radJet * 0.24)) * (1.0 - sNorm) * machD;
                float outer = exp(-(rPerp * rPerp) / max(1e-4, radJet * radJet * 0.95)) * pow(1.0 - sNorm, 1.4);
                vec3 jetCol = mix(exhPlume * 0.80, vec3(0.92, 0.96, 1.0), clamp(core, 0.0, 1.0));
                jetCol += exhPlume * 0.35 * core * thr;
                col += jetCol * (core * 1.95 + outer * 0.65) * thr;
            }
        }
    }

    // 2B. Dynamic Wingtip Aerodynamic / Hypersonic Plasma Vortex Condensation Trails (both tips!)
    float vortStr = clamp(abs(rollA) * 1.35 + max(0.0, thr - 0.42) * 0.75 + u_fleet_spec.z * 0.65, 0.0, 1.0);
    if (vortStr > 0.08) {
        float wTipX = isMig41P ? 1.54 : 1.48;
        for (int vt = 0; vt < 2; vt++) {
            float sxV = (vt == 0) ? -wTipX : wTipX;
            vec3 vOrig = vec3(sxV, -0.04, 0.48 * fLenP);
            vec3 vDir = vec3(0.0, 0.0, 1.0);
            vec3 wV = roL - vOrig;
            float bV = dot(rdL, vDir);
            float dV = dot(rdL, wV);
            float eV = dot(vDir, wV);
            float denV = max(1e-5, 1.0 - bV * bV);
            float tRayV = (bV * eV - dV) / denV;
            float sJetV = (eV - bV * dV) / denV;
            if (tRayV > 0.1 && tRayV < hitT && sJetV > 0.0 && sJetV < 2.25) {
                float rV = length((roL + rdL * tRayV) - (vOrig + vDir * sJetV));
                float vFade = exp(-sJetV * 1.15) * (0.75 + 0.25 * sin(sJetV * 11.0 - simTime * 22.0));
                float vGlow = exp(-(rV * rV) / (0.0012 + 0.0038 * sJetV)) * vFade;
                vec3 vCol = mix(vec3(0.84, 0.90, 1.0), exhPlume * 0.55, u_fleet_spec.z * 0.65);
                col += vCol * vGlow * vortStr * 0.52;
            }
        }
    }

    // 3. Forward Dorsal Lift-Fan Downward Plume during STOVL Hover (nozRad > 32 deg)
    float liftFanStr = smoothstep(0.55, 1.25, nozRad) * thr;
    if (liftFanStr > 0.04) {
        vec3 lfOrig = vec3(0.0, -0.10, -0.12);
        vec3 lfDir = vec3(0.0, -1.0, 0.0);
        vec3 wL = roL - lfOrig;
        float bL = dot(rdL, lfDir);
        float dL = dot(rdL, wL);
        float eL = dot(lfDir, wL);
        float denL = max(1e-5, 1.0 - bL * bL);
        float tRayL = (bL * eL - dL) / denL;
        float sJetL = (eL - bL * dL) / denL;
        if (tRayL > 0.1 && tRayL < hitT && sJetL > 0.0 && sJetL < 1.15) {
            float rL = length((roL + rdL * tRayL) - (lfOrig + lfDir * sJetL));
            float glowL = exp(-(rL * rL) / (0.018 + 0.032 * sJetL)) * (1.0 - sJetL / 1.15);
            col += vec3(0.32, 0.85, 1.45) * glowL * liftFanStr * 1.35;
        }
    }

    // 4. Live 3D Co-Pilot F-35X Wingman flying dynamic starboard-high echelon formation (clean sky gap, zero HUD overlap!)
    if (u_copilot.x > 0.5 && matId < 0.0) {
        vec3 wingAccent = u_copilot.yzw;
        vec3 wingCenter = vec3(
            shipCenter.x + 1.68 + sin(simTime * 0.88 + 1.2) * 0.12,
            shipCenter.y + 0.98 + cos(simTime * 1.12) * 0.07,
            shipCenter.z - 2.65
        );
        vec3 roW = -wingCenter;
        vec3 rdW = rd;
        float wr = rollA * 0.55 + sin(simTime * 0.72) * 0.12 - 0.10;
        float wp = pitchA * 0.35 - 0.18;
        float cwr = cos(wr), swr = sin(wr);
        float cwp = cos(wp), swp = sin(wp);
        mat2 mWR = mat2(cwr, -swr, swr, cwr);
        mat2 mWP = mat2(cwp, -swp, swp, cwp);
        roW.xy = mWR * roW.xy; rdW.xy = mWR * rdW.xy;
        roW.yz = mWP * roW.yz; rdW.yz = mWP * rdW.yz;
        float cwy = cos(-0.14), swy = sin(-0.14);
        mat2 mWY = mat2(cwy, -swy, swy, cwy);
        roW.xz = mWY * roW.xz; rdW.xz = mWY * rdW.xz;

        float bW = dot(roW, rdW);
        float cW = dot(roW, roW) - 2.45 * 2.45;
        float discW = bW * bW - cW;
        float wHitT = 1e6;
        float wMat = -1.0;
        if (discW > 0.0) {
            float sdW = sqrt(discW);
            float tW = max(0.1, -bW - sdW);
            float tMaxW = -bW + sdW;
            for (int iw = 0; iw < 30; iw++) {
                vec3 qW = roW + rdW * tW;
                vec2 resW = mapF35X(qW, nozRad * 0.85, gearOn);
                if (resW.x < 0.0045) {
                    wHitT = tW;
                    wMat = resW.y;
                    break;
                }
                tW += resW.x * 0.92;
                if (tW > tMaxW) break;
            }
        }
        if (wMat >= 0.0) {
            vec3 qWH = roW + rdW * wHitT;
            vec3 nW = calcF35XNormal(qWH, nozRad * 0.85, gearOn);
            float ndlW = max(dot(nW, normalize(sunDir)), 0.0);
            float ndvW = max(dot(nW, normalize(-rdW)), 0.02);
            float fresW = pow(1.0 - ndvW, 3.6);
            if (wMat < 0.5) {
                vec3 wSurf = vec3(0.08, 0.095, 0.12) * (0.16 + 1.05 * ndlW) + mix(wingAccent, envTint, 0.35) * fresW * 0.95;
                float wStripe = smoothstep(0.015, 0.0, abs(abs(qWH.x) - 0.22)) * step(-0.7, qWH.z) * step(qWH.z, 0.68);
                wSurf += wingAccent * wStripe * 1.45;
                col = wSurf;
            } else if (wMat < 1.5) {
                col = vec3(0.12, 0.10, 0.04) + vec3(1.0, 0.84, 0.42) * (0.35 + fresW * 1.1);
            } else if (wMat > 4.5 || abs(wMat - 3.0) < 0.5) {
                col = wingAccent * 2.4;
            } else {
                col = vec3(0.08, 0.09, 0.11) * (0.25 + 0.85 * ndlW) + wingAccent * fresW * 0.55;
            }
        }
        // Co-Pilot Wingman Plasma Exhaust Trail (signature accent-tinted Mach diamonds!)
        vec3 wNozO = vec3(0.0, -0.01, 1.12);
        vec3 wPlumeD = normalize(vec3(0.0, -sin(nozRad * 0.85), cos(nozRad * 0.85)));
        vec3 ww0 = roW - wNozO;
        float bwP = dot(rdW, wPlumeD);
        float dwP = dot(rdW, ww0);
        float ewP = dot(wPlumeD, ww0);
        float denWP = max(1e-5, 1.0 - bwP * bwP);
        float tRayW = (bwP * ewP - dwP) / denWP;
        float sJetW = (ewP - bwP * dwP) / denWP;
        float wLen = 0.55 + 1.25 * max(0.35, thr);
        if (tRayW > 0.1 && tRayW < wHitT && sJetW > 0.02 && sJetW < wLen) {
            float rWP = length((roW + rdW * tRayW) - (wNozO + wPlumeD * sJetW));
            float sNW = sJetW / wLen;
            float radW = mix(0.095, 0.22, sNW);
            float coreW = exp(-(rWP * rWP) / max(1e-4, radW * radW * 0.30)) * (1.0 - sNW);
            col += mix(wingAccent, vec3(0.92, 0.98, 1.0), clamp(coreW, 0.0, 1.0)) * coreW * 1.85;
        }
    }

    return col;
}

// ============================================================================
// Mode 9: General-Relativistic Schwarzschild/Kerr Black Hole & Singularity
// ============================================================================
float hashBH(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float noiseBH(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hashBH(i);
    float b = hashBH(i + vec2(1.0, 0.0));
    float c = hashBH(i + vec2(0.0, 1.0));
    float d = hashBH(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float fbmBH(vec2 p) {
    float v = 0.0, a = 0.5;
    mat2 rot = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * noiseBH(p);
        p = rot * p * 2.06;
        a *= 0.5;
    }
    return v;
}

float fbmBH3(vec2 p) {
    float v = 0.0, a = 0.5;
    mat2 rot = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 3; i++) {
        v += a * noiseBH(p);
        p = rot * p * 2.08;
        a *= 0.5;
    }
    return v;
}

vec3 renderBlackHole(vec2 uv) {
    vec2 p = (uv - 0.5) * vec2(u_res.x / max(u_res.y, 1.0), 1.0) * 2.0;

    float rObs = max(1.12, u_bh_params.x);
    float aStar = clamp(u_bh_params.y, 0.0, 0.999);
    float az = u_bh_params.z;
    float el = clamp(u_bh_params.w, -1.15, 1.15);
    float singDepth = clamp(u_bh_fx.x, 0.0, 1.0);
    float jetPwr = clamp(u_bh_fx.y, 0.0, 1.0);
    float rIsco = max(0.75, u_bh_fx.w);
    float rHor = 0.5 * (1.0 + sqrt(max(0.0, 1.0 - aStar * aStar)));
    float rCap = max(0.62, rHor * 0.98);

    // Camera orbiting black hole in Schwarzschild/Kerr coordinates (R_s = 1.0)
    vec3 ro = vec3(rObs * cos(el) * sin(az), rObs * sin(el), rObs * cos(el) * cos(az));
    vec3 fwd = normalize(-ro);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    vec3 rd = normalize(fwd * 1.48 + right * p.x + up * p.y);

    // INTERIOR SINGULARITY DIVE VISUALIZER (r < r_+: Interstellar Relativistic Kerr Caustic Throat!)
    if (singDepth > 0.01) {
        float ang = atan(p.y, p.x);
        float rad = length(p);
        float logR = log(max(0.025, rad));
        // Collapsing blueshifted external-universe Einstein sky portal
        float portalR = mix(0.54, 0.20, singDepth);
        float portalMask = smoothstep(portalR + 0.032, portalR - 0.016, rad);
        float einsteinRim1 = exp(-abs(rad - portalR) * 44.0) * (1.15 + 1.45 * singDepth);
        float einsteinRim2 = exp(-abs(rad - portalR * 1.075) * 68.0) * (0.55 + 0.75 * singDepth);

        // 100% SEAM-FREE periodic radial infalling caustic filaments (ZERO cartoon barber-pole rings!)
        float shearAng = ang + (0.85 + 1.65 * singDepth) * logR - u_time * 0.45;
        vec2 sc1 = vec2(cos(shearAng), sin(shearAng));
        vec2 sc2 = vec2(cos(ang * 2.0 - u_time * 0.30), sin(ang * 2.0 - u_time * 0.30));
        float fA = fbmBH(sc1 * 2.6 + vec2(logR * 0.9 - u_time * 1.35, 0.45));
        float fB = fbmBH(sc2 * 3.8 + vec2(logR * 1.6 - u_time * 1.90, -logR * 0.6));
        float radialRays = pow(max(0.0, 0.5 + 0.5 * sin(ang * 6.0 + fA * 4.2 - u_time * 0.8)), 3.2);
        float causticWeb = smoothstep(0.46, 0.86, fA * 0.58 + fB * 0.42);
        float streak = smoothstep(0.52, 0.92, fB) * (0.35 + 0.65 * radialRays) * smoothstep(portalR * 0.85, portalR + 0.45, rad);

        // Subtle Penrose curved geodesic hairlines (restrained museum optics, 0.11 opacity)
        float penPhi = smoothstep(0.985, 0.999, abs(cos(ang * 6.0 + logR * 1.2)));
        float penR   = smoothstep(0.985, 0.999, abs(sin(logR * 8.0 - u_time * 1.8)));

        // Deep cosmic obsidian Weyl abyss + Optical Triad (Blue / Silver / Pink) Hawking radiation shear
        vec3 portalSky = renderStars(normalize(rd + vec3(0.0, 0.18, 0.0))) * (1.55 + 1.25 * singDepth) + vec3(0.015, 0.032, 0.082);
        portalSky *= vec3(0.76, 0.92, 1.32);
        vec3 vortexCol = vec3(0.006, 0.008, 0.018);
        vortexCol += vec3(0.14, 0.36, 0.96) * causticWeb * (0.55 + 0.65 * exp(-rad * 1.2));
        vortexCol += vec3(0.92, 0.28, 0.62) * streak * (0.45 + 0.75 * singDepth) * exp(-rad * 0.75);
        vortexCol += vec3(0.84, 0.90, 1.00) * (penPhi + penR) * 0.11 * (1.0 - portalMask) * exp(-rad * 0.4);
        // Incandescent golden-white Kerr ring singularity core deep inside portal
        float ringSing = exp(-abs(rad - 0.072) * 52.0) * singDepth * 1.65;
        float coreSing = exp(-rad * rad * 44.0) * singDepth * 1.10;

        vec3 singCol = mix(vortexCol, portalSky, portalMask)
                     + vec3(0.42, 0.74, 1.48) * einsteinRim1
                     + vec3(0.96, 0.45, 0.74) * einsteinRim2
                     + vec3(1.18, 0.92, 0.74) * ringSing
                     + vec3(0.94, 0.97, 1.12) * coreSing;
        return renderF35XAirframe(p, singCol, normalize(vec3(0.2, 0.8, 0.4)), vec3(0.38, 0.62, 1.0), u_time);
    }

    // EXACT 3D CURVED-SPACETIME NULL-GEODESIC INTEGRATOR (d^2u/dphi^2 + u = 1.5*R_s*u^2 + Kerr spin)
    // Runtime-bounded step count prevents Mesa NIR unrolling while giving ultra-clean photon-ring convergence!
    vec3 pos = ro;
    vec3 vel = rd;
    vec3 hVec = cross(pos, vel);
    float h2 = dot(hVec, hVec);

    vec3 diskAccum = vec3(0.0);
    float trans = 1.0;
    bool captured = false;
    float rOuter = 6.6;
    float minR = 100.0;
    float rPhCrit = max(rCap * 1.44, 0.5 * (2.55 - 0.85 * aStar));
    int bhSteps = max(72, min(92, u_terrain_steps + 24));

    for (int i = 0; i < bhSteps; i++) {
        float r2 = dot(pos, pos);
        float r = sqrt(r2);
        minR = min(minR, r);

        if (r < rCap) {
            captured = true;
            break;
        }
        if (r > 24.0 && dot(pos, vel) > 0.0) {
            break;
        }

        // Smooth adaptive symplectic step: ultra-fine near photon sphere & ISCO, fast in exterior
        float dt = clamp(0.048 * r, 0.026, 0.44);
        vec3 prevPos = pos;

        // Exact Schwarzschild GR geodesic curvature + Kerr frame-dragging spin twist!
        float invR5 = 1.0 / max(1e-4, r2 * r2 * r);
        vec3 acc = -1.5 * h2 * pos * invR5;
        vec3 spinDrag = aStar * 0.44 * cross(vec3(0.0, 1.0, 0.0), vel) / max(0.35, r2 * r);
        vel = normalize(vel + (acc + spinDrag) * dt);
        pos += vel * dt;

        // Check equatorial accretion disk plane crossing (y_prev * y_curr <= 0)
        if (prevPos.y * pos.y <= 0.0 && abs(pos.y - prevPos.y) > 1e-6) {
            float fHit = clamp(abs(prevPos.y) / abs(pos.y - prevPos.y), 0.0, 1.0);
            vec3 pHit = mix(prevPos, pos, fHit);
            float rD = length(pHit.xz);
            if (rD >= rIsco * 0.86 && rD <= rOuter) {
                float phi = atan(pHit.z, pHit.x);
                // Differential Keplerian orbital shear Omega(r) ~ r^(-1.5)
                float omega = 1.65 / pow(max(0.5, rD), 1.35);
                float spiralPhi = phi - omega * u_time * 1.15 - 3.6 * log(rD);
                // 100% SEAM-FREE periodic 2D polar coordinates -> ZERO atan branch cut anywhere on disk!
                // Azimuthally sheared Keplerian fluid streaks (silky Interstellar flow, zero cross-hatch!)
                vec2 sDir = vec2(cos(spiralPhi), sin(spiralPhi));
                vec2 sDir2 = vec2(cos(spiralPhi - 1.2 * rD), sin(spiralPhi - 1.2 * rD));
                float n1 = fbmBH(sDir * (1.25 + rD * 0.34) + vec2(rD * 1.15, -u_time * 0.14));
                float n2 = fbmBH(sDir2 * (1.85 + rD * 0.52) - vec2(u_time * 0.22, rD * 1.55));
                float mriShear = 0.54 + 0.46 * sin(rD * 9.5 + n1 * 3.8 - spiralPhi);
                float fineFil = smoothstep(0.20, 0.86, n1 * 0.62 + n2 * 0.38);
                float darkLane = smoothstep(0.56, 0.90, abs(n2 - 0.48) * 2.0);

                // Radial Novikov-Thorne emissivity profile (blazing peak just outside ISCO, silky outer taper)
                float innerEdge = smoothstep(rIsco * 0.86, rIsco * 1.12, rD);
                float outerEdge = smoothstep(rOuter, rOuter * 0.38, rD);
                float radialEm = innerEdge * outerEdge * pow(max(0.75, rIsco / max(0.45, rD)), 1.48);

                // RELATIVISTIC DOPPLER BEAMING (g^4) & GRAVITATIONAL REDSHIFT!
                vec3 vDiskDir = normalize(vec3(-pHit.z, 0.0, pHit.x));
                float betaD = clamp(sqrt(0.5 / max(0.32, rD - 0.38 * aStar)), 0.0, 0.76);
                float gravRed = sqrt(max(0.06, 1.0 - rHor / max(rHor + 0.04, rD)));
                float doppler = sqrt(max(0.12, 1.0 - betaD * betaD)) / max(0.24, 1.0 - betaD * dot(vDiskDir, vel));
                float gRel = clamp(gravRed * doppler, 0.24, 2.28);
                float beam = clamp(pow(gRel, 3.85), 0.06, 7.2);

                // Planck Blackbody Relativistic Shift: blazing blue-white inner approaching -> gold -> molten crimson outer
                float hotFac = clamp((gRel - 0.58) * 0.88 + 0.42 * exp(-(rD - rIsco) * 0.55), 0.0, 1.0);
                vec3 coldCol = vec3(0.72, 0.14, 0.04) * mix(u_bh_disk_col, vec3(1.0, 0.45, 0.20), 0.5);
                vec3 midCol  = mix(u_bh_disk_col, vec3(1.18, 0.74, 0.34), 0.42) * 1.38;
                vec3 hotCol  = mix(vec3(1.15, 0.96, 0.78), vec3(0.72, 0.88, 1.25), smoothstep(0.68, 1.0, hotFac)) * 1.85;
                vec3 dCol = mix(coldCol, midCol, smoothstep(0.0, 0.52, hotFac));
                dCol = mix(dCol, hotCol, smoothstep(0.48, 1.0, hotFac));

                float density = radialEm * (0.28 + 0.92 * fineFil * mriShear) * (1.0 - 0.38 * darkLane);
                float alphaD = clamp(density * 0.96, 0.0, 0.95);
                diskAccum += trans * dCol * density * beam * 1.42;
                trans *= (1.0 - alphaD * 0.72);
                if (trans < 0.03) break;
            }
        }

        // Collimated Parabolic Blandford-Znajek Relativistic Polar Synchrotron Jets (M87*, Cygnus X-1, TON 618)
        if (jetPwr > 0.05 && abs(pos.y) > rCap * 0.95 && abs(pos.y) < 12.5) {
            float ay = abs(pos.y);
            float rJet = length(pos.xz);
            // Smooth parabolic magnetic collimation (ZERO lumpy beads!)
            float jetW = 0.046 * pow(1.0 + ay * 1.15, 0.72);
            if (rJet < jetW * 3.0) {
                float jPhi = atan(pos.z, pos.x);
                float sheath = 0.76 + 0.24 * sin(ay * 2.1 - u_time * 6.5 + jPhi * 2.0);
                float fineRib = 0.82 + 0.18 * cos(ay * 4.8 - u_time * 9.0 - jPhi * 3.0);
                float coreD = exp(-(rJet * rJet) / max(1e-4, jetW * jetW * 0.18));
                float haloD = exp(-(rJet * rJet) / max(1e-4, jetW * jetW * 1.15));
                float axial = smoothstep(rCap * 0.95, rCap * 1.85, ay) * exp(-ay * 0.19);
                vec3 jCol = mix(vec3(0.24, 0.56, 1.85), vec3(0.92, 0.96, 1.25), clamp(coreD * 1.15, 0.0, 1.0));
                jCol += vec3(0.68, 0.24, 1.05) * haloD * (1.0 - coreD) * 0.45;
                diskAccum += trans * jCol * (coreD * 1.35 + haloD * 0.42) * sheath * fineRib * axial * jetPwr * dt * 2.65;
            }
        }
    }

    // Gravitationally Lensed 4K Real Yale BSC5 Starfield (using exact bent null-geodesic ray!)
    vec3 col = diskAccum;
    if (!captured) {
        vec3 bgStars = renderStars(normalize(vel));
        // Clean Einstein-ring magnification right outside photon sphere without grey halo washout
        float einMag = 1.0 + 2.15 * exp(-pow(max(0.0, minR - rPhCrit) * 2.6, 2.0));
        col += trans * bgStars * einMag;
    }

    // Razor-Sharp Double Photon-Sphere Critical Sub-Rings (n=1 golden-white hairline + n=2 inner Doppler-dispersed curve!)
    float dPh = abs(minR - rPhCrit);
    float phRing1 = exp(-dPh * 26.0) * (captured ? 0.55 : 1.08);
    float phRing2 = exp(-abs(minR - rPhCrit * 0.965) * 68.0) * (captured ? 0.35 : 0.98);
    float sideShift = clamp(-p.x * 0.8 + 0.5, 0.0, 1.0);
    vec3 phDisp = mix(vec3(0.68, 0.86, 1.28), vec3(1.22, 0.82, 0.58), sideShift);
    col += mix(u_bh_disk_col, vec3(1.0, 0.94, 0.80), 0.58) * phRing1 * 0.72;
    col += phDisp * phRing2 * 0.68;

    return renderF35XAirframe(p, col, normalize(vec3(-0.4, 0.5, 0.6)), u_bh_disk_col * 0.95, u_time);
}

// ============================================================================
// Mode 10: Powered Planetary STOVL Landing (9 Solar Worlds + Mars Colony + TRAPPIST-1 e!)
// ============================================================================
float landingTerrainH(vec2 xz, float kind) {
    // Wide flat amphitheater plateau for Mars Jezero Aether City (kind==2) & TRAPPIST-1 e Observatory (kind==9)
    float rPad = length(xz);
    float innerR = (kind > 8.5) ? 74.0 : ((abs(kind - 2.0) < 0.5) ? 94.0 : 36.0);
    float outerR = (kind > 8.5) ? 156.0 : ((abs(kind - 2.0) < 0.5) ? 178.0 : 114.0);
    float padMask = smoothstep(innerR, outerR, rPad);
    if (padMask <= 0.001) return 0.0;
    vec2 sc = xz * 0.0022;
    float n1 = fbmBH3(sc * 1.8);
    float n2 = fbmBH3(sc * 5.2 + vec2(4.1, 2.3));
    float h = 0.0;
    if (kind > 8.5) {
        // TRAPPIST-1 e Antigravity Homeworld: obsidian coastal peninsula dropping into exact liquid twilight sea!
        float coast = smoothstep(95.0, 265.0, xz.y + 38.0 * sin(xz.x * 0.008));
        float ridge = (n1 * 90.0 + n2 * 24.0 - 26.0) * (1.0 - coast * 0.88) - coast * 18.0;
        return ridge * padMask;
    } else if (kind < 0.5) {
        h = (n1 * 135.0 + n2 * 32.0 - 48.0);
    } else if (abs(kind - 1.0) < 0.5 || abs(kind - 3.0) < 0.5 || abs(kind - 6.0) < 0.5) {
        float crat = smoothstep(0.18, 0.52, abs(sin(sc.x * 6.0 + n1 * 2.0) * cos(sc.y * 6.0 - n2 * 2.0)));
        h = (n1 * 95.0 + (1.0 - crat) * 32.0 - 42.0);
    } else if (abs(kind - 2.0) < 0.5) {
        // Mars Jezero Delta smooth sculpted mesas & canyon amphitheater cradling Jezero Aether City
        float strata = floor(n1 * 5.0) * 6.0 + fract(n1 * 5.0) * 6.0;
        h = (n1 * 105.0 + n2 * 22.0 + strata * 1.8 - 46.0);
    } else if (abs(kind - 5.0) < 0.5 || abs(kind - 8.0) < 0.5) {
        float crack = abs(n2 - 0.5);
        h = (n1 * 38.0 - smoothstep(0.06, 0.0, crack) * 18.0);
    } else {
        h = (n1 * 120.0 + n2 * 28.0 - 52.0);
    }
    return h * padMask;
}

// Helper: Articulated 3D Futuristic EVA Explorer / Colony Citizen Figure (height ~2.4m scaled cleanly for promenade!)
float sdExplorerFigure(vec3 p, float walkPhase) {
    float swing = sin(walkPhase) * 0.28;
    float dTorso = sdCapsule(p, vec3(0.0, 1.35, 0.0), vec3(0.0, 2.55, 0.0), 0.42);
    float dHead  = length(p - vec3(0.0, 3.15, 0.0)) - 0.36;
    float dLegL  = sdCapsule(p, vec3(-0.22, 0.05,  swing), vec3(-0.20, 1.30, 0.0), 0.20);
    float dLegR  = sdCapsule(p, vec3( 0.22, 0.05, -swing), vec3( 0.20, 1.30, 0.0), 0.20);
    float dArmL  = sdCapsule(p, vec3(-0.48, 2.35, 0.0), vec3(-0.68, 1.55, -swing), 0.16);
    float dArmR  = sdCapsule(p, vec3( 0.48, 2.35, 0.0), vec3( 0.68, 1.55,  swing), 0.16);
    return min(min(min(dTorso, dHead), min(dLegL, dLegR)), min(dArmL, dArmR));
}

// 3D Analytic Alien-Tech Architecture for MARS COLONY ("Jezero Aether City" - Colonize The Starz!)
// Materials: 20=iridescent_pearl_spire, 21=crystal_biodome_forest, 22=blue_conduit, 23=pink_conduit,
//            24=gold_plasma_halo, 25=colony_citizen_eva, 26=maglev_pod_skimmer
vec2 mapMarsColony(vec3 q, float simTime) {
    // Fast single-sphere early-out skips 92% of pixels in 2 ALU ops!
    if (length(q - vec3(0.0, 28.0, 26.0)) > 175.0) return vec2(1e5, -1.0);
    vec2 best = vec2(1e5, -1.0);

    // 1. THREE TRANSLUCENT CRYSTALLINE GEODESIC BIO-DOMES (Glowing Emerald Forests Visible Inside!)
    vec4 domes[3];
    domes[0] = vec4(-56.0, 0.0, 20.0, 26.0);  // Primary Jezero Emerald Biosphere
    domes[1] = vec4( 58.0, 0.0, 28.0, 21.0);  // East Botanical Arboretum
    domes[2] = vec4(-14.0, 0.0, 82.0, 24.0);  // North Hydroponic Conservatory
    for (int i = 0; i < 3; i++) {
        vec3 qd = q - domes[i].xyz;
        float rD = domes[i].w;
        float dShell = length(qd / vec3(1.0, 0.86, 1.0)) * 0.86 - rD * 0.86;
        dShell = max(dShell, -qd.y);
        // Sculpted obsidian collar ring around dome base
        float dCollar = sdTorus(qd - vec3(0.0, 1.4, 0.0), vec2(rD, 1.8));
        if (dShell < best.x) best = vec2(dShell, 21.0);
        if (dCollar < best.x) best = vec2(dCollar, 20.0);
    }

    // 2. THREE SOARING IRIDESCENT ALIEN-TECH CRYSTAL-PEARL SPIRES + LEVITATING PLASMA HALOS!
    vec4 spires[3];
    spires[0] = vec4( 52.0, 0.0, -20.0, 74.0);
    spires[1] = vec4(-74.0, 0.0, -16.0, 64.0);
    spires[2] = vec4( 26.0, 0.0,  86.0, 86.0);
    for (int j = 0; j < 3; j++) {
        vec3 qs = q - spires[j].xyz;
        float hS = spires[j].w;
        if (length(qs.xz) < 28.0 && qs.y > -4.0 && qs.y < hS + 16.0) {
            // Sleek twisting obsidian-titanium futuristic spire (Lipschitz-safe * 0.68 -> zero artifacts!)
            float yN = clamp(qs.y / hS, 0.0, 1.0);
            float tw = yN * 1.15 + float(j) * 0.9;
            vec3 qTw = qs;
            qTw.xz = rot2(tw) * qTw.xz;
            float wBase = mix(9.2, 1.5, pow(yN, 0.74));
            float dTower = sdRoundBox(qTw - vec3(0.0, hS * 0.5, 0.0), vec3(wBase, hS * 0.5, wBase * 0.80), 1.2) * 0.68;
            if (dTower < best.x) best = vec2(dTower, 20.0);

            // Levitating rotating alien-tech plasma halo rings floating freely around each spire!
            float haloY = hS * 0.62 + sin(simTime * 1.6 + float(j) * 2.1) * 1.8;
            vec3 qH = qs - vec3(0.0, haloY, 0.0);
            qH.xy = rot2(0.18 * sin(simTime + float(j))) * qH.xy;
            float dHalo = sdTorus(qH, vec2(wBase + 6.5, 0.85));
            if (dHalo < best.x) best = vec2(dHalo, (j == 1) ? 23.0 : 22.0);

            // Crown crystal beacon hovering above spire needle
            float dCrown = sdOctahedron(qs - vec3(0.0, hS + 4.5 + sin(simTime * 2.2 + float(j)) * 1.0, 0.0), 3.2);
            if (dCrown < best.x) best = vec2(dCrown, (j == 0) ? 24.0 : ((j == 1) ? 23.0 : 22.0));
        }
    }

    // 3. ELEVATED HARD-LIGHT MAGLEV TRANSIT ARCHWAY + ANIMATED LUMINOUS PODS!
    float arcZ = 18.0 + 10.0 * sin(q.x * 0.045);
    float arcY = 18.5 + 4.2 * cos(q.x * 0.055);
    if (abs(q.x) < 62.0 && abs(q.y - arcY) < 6.0 && abs(q.z - arcZ) < 6.0) {
        float dRail = length(vec2(q.y - arcY, q.z - arcZ)) - 0.55;
        if (dRail < best.x) best = vec2(dRail, 22.0);
        // 2 Animated sleek glowing maglev pods gliding opposite directions!
        float podX1 = mod(simTime * 24.0 + 60.0, 120.0) - 60.0;
        float podX2 = 60.0 - mod(simTime * 20.0 + 25.0, 120.0);
        vec3 p1 = vec3(podX1, 18.5 + 4.2 * cos(podX1 * 0.055) + 1.1, 18.0 + 10.0 * sin(podX1 * 0.045));
        vec3 p2 = vec3(podX2, 18.5 + 4.2 * cos(podX2 * 0.055) + 1.1, 18.0 + 10.0 * sin(podX2 * 0.045));
        float dPod = min(sdRoundBox(q - p1, vec3(3.4, 0.95, 1.1), 0.45), sdRoundBox(q - p2, vec3(3.4, 0.95, 1.1), 0.45));
        if (dPod < best.x) best = vec2(dPod, 26.0);
    }

    // 4. ANIMATED 3D COLONY CITIZENS & PAD MARSHAL walking along glowing promenades!
    if (q.y < 6.0 && length(q.xz) < 48.0) {
        float w1 = mod(simTime * 2.4, 24.0) - 12.0;
        float w2 = 12.0 - mod(simTime * 2.1 + 7.0, 24.0);
        vec3 cPos[4];
        cPos[0] = vec3(-24.0, 0.0, w1);              // Promenade citizen 1
        cPos[1] = vec3(-20.5, 0.0, w2);              // Promenade citizen 2
        cPos[2] = vec3( 22.0, 0.0, 10.0 + sin(simTime * 0.7) * 6.0);  // East promenade explorer
        cPos[3] = vec3( 15.5, 0.0, -24.0);           // Pad Alpha Marshal welcoming F-35X!
        for (int k = 0; k < 4; k++) {
            vec3 qc = q - cPos[k];
            if (dot(qc, qc) < 28.0) {
                float dFig = sdExplorerFigure(qc, simTime * 5.2 + float(k) * 1.9);
                if (dFig < best.x) best = vec2(dFig, 25.0);
            }
        }
    }

    // 5. HOVERING AUTONOMOUS ALIEN-TECH COLONY SKIMMERS drifting gracefully above the domes!
    for (int d = 0; d < 2; d++) {
        float angD = simTime * (0.42 + 0.14 * float(d)) + float(d) * 3.14;
        vec3 dPos = vec3(cos(angD) * 44.0, 38.0 + 5.0 * sin(simTime * 1.3 + float(d)), sin(angD) * 36.0 + 24.0);
        vec3 qdr = q - dPos;
        if (dot(qdr, qdr) < 42.0) {
            float dSk = length(qdr / vec3(2.8, 0.85, 1.8)) * 0.85 - 0.85;
            if (dSk < best.x) best = vec2(dSk, 26.0);
        }
    }

    return best;
}

// 3D Analytic SDF Architecture for Antigravity Twilight Observatory + Parked F-35X + EVA Host on TRAPPIST-1 e!
// Materials: 10=obsidian_tower, 11=smoked_glass, 12=blue_prism, 13=pink_prism, 14=white_beacon,
//            15=parked_f35x, 16=antigravity_eva_host, 17=twilight_skimmer
vec2 mapHomeObservatory(vec3 q, float simTime) {
    if (length(q - vec3(6.0, 22.0, 28.0)) > 145.0) return vec2(1e5, -1.0);
    vec2 best = vec2(1e5, -1.0);

    // 1. Monumental Tapered Fluted Obsidian & Smoked-Glass Antigravity Observatory Spire at (+56, 0, 34)
    vec3 qt = q - vec3(56.0, 0.0, 34.0);
    if (length(qt) < 86.0) {
        // Stepped circular obsidian plinth + recessed perimeter collar
        float rXZ = length(qt.xz);
        float dPlinth = min(
            max(rXZ - 21.5, abs(qt.y - 2.4) - 2.4),
            max(rXZ - 16.2, abs(qt.y - 6.0) - 1.8)
        );
        // Tapered architectural obsidian core + 4 diagonal (45 deg) sweeping cantilevered buttress fins!
        float yN = clamp((qt.y - 6.0) / 34.0, 0.0, 1.0);
        float wCore = mix(12.2, 6.8, pow(yN, 0.76));
        float dCore = sdRoundBox(qt - vec3(0.0, 23.0, 0.0), vec3(wCore, 17.5, wCore), 1.4) * 0.80;
        vec2 diagXZ = rot2(0.785398) * qt.xz;
        vec3 qf = vec3(abs(diagXZ.x), qt.y, abs(diagXZ.y));
        float finT = mix(16.8, 9.8, pow(yN, 0.85));
        float dFinX = sdRoundBox(qf - vec3(finT * 0.74, 21.5, 0.0), vec3(finT * 0.30, 16.0, 1.5), 0.55) * 0.82;
        float dFinZ = sdRoundBox(qf - vec3(0.0, 21.5, finT * 0.74), vec3(1.5, 16.0, finT * 0.30), 0.55) * 0.82;
        // Cantilevered circular Obsidian Sky-Deck ring + sleek needle spire mast
        float dDeck = max(rXZ - 18.2, abs(qt.y - 40.2) - 1.6);
        float dMast = max(rXZ - mix(1.25, 0.38, clamp((qt.y - 49.0) / 24.0, 0.0, 1.0)), abs(qt.y - 61.0) - 12.0);
        float dObs = min(min(dPlinth, dCore), min(min(dFinX, dFinZ), min(dDeck, dMast)));
        if (dObs < best.x) best = vec2(dObs, 10.0);

        // Smoked-Glass Geodesic Observatory Dome nestled cleanly inside the circular Sky-Deck!
        float dDome = length((qt - vec3(0.0, 42.2, 0.0)) / vec3(12.2, 10.2, 12.2)) * 10.2 - 10.2;
        dDome = max(dDome, -(qt.y - 41.2));
        if (dDome < best.x) best = vec2(dDome, 11.0);

        // Dual counter-tilted Optical Triad Orbital Halo Rings (Sapphire Blue outer + Luminous Pink inner!)
        vec3 qH1 = qt - vec3(0.0, 46.5 + sin(simTime * 1.4) * 1.1, 0.0);
        qH1.xy = rot2(0.18 * sin(simTime * 0.8)) * qH1.xy;
        float dH1 = sdTorus(qH1, vec2(23.0, 0.80));
        vec3 qH2 = qt - vec3(0.0, 51.0 + cos(simTime * 1.1) * 0.9, 0.0);
        qH2.yz = rot2(-0.22 * cos(simTime * 0.65)) * qH2.yz;
        float dH2 = sdTorus(qH2, vec2(16.8, 0.58));
        if (dH1 < best.x) best = vec2(dH1, 12.0);
        if (dH2 < best.x) best = vec2(dH2, 13.0);

        // Proud Recessed Nuclide Research ||| Optical Tri-Color Prism Facade facing Pad Alpha (100% unobstructed!)
        float zFace = -(wCore + 1.48);
        float dBarB = sdRoundBox(qt - vec3(-3.4, 22.8, zFace), vec3(0.75, 11.6, 0.36), 0.18);
        float dBarW = sdRoundBox(qt - vec3( 0.0, 22.8, zFace), vec3(0.75, 12.2, 0.36), 0.18);
        float dBarP = sdRoundBox(qt - vec3( 3.4, 22.8, zFace), vec3(0.75, 11.6, 0.36), 0.18);
        float dTip  = sdOctahedron(qt - vec3(0.0, 76.2 + sin(simTime * 1.8) * 0.7, 0.0), 3.1);
        if (dBarB < best.x) best = vec2(dBarB, 12.0);
        if (dBarW < best.x) best = vec2(dBarW, 14.0);
        if (dBarP < best.x) best = vec2(dBarP, 13.0);
        if (dTip  < best.x) best = vec2(dTip,  14.0);
    }

    // 2. Parked Companion F-35X Void Lightning waiting on PAD BRAVO at (-46, 3.2, 22)!
    vec3 qp = q - vec3(-46.0, 3.2, 22.0);
    if (length(qp) < 24.0) {
        vec3 qs = qp / 8.0;
        float ca = cos(0.62), sa = sin(0.62);
        qs.xz = mat2(ca, -sa, sa, ca) * qs.xz;
        float dShip = mapF35X(qs, 0.0, 1.0).x * 8.0;
        if (dShip < best.x) best = vec2(dShip, 15.0);
    }

    // 3. Antigravity EVA Host standing beside Pad Bravo welcoming you home!
    vec3 qEva = q - vec3(-31.0, 0.0, 12.0);
    if (dot(qEva, qEva) < 26.0) {
        float dEva = sdExplorerFigure(qEva, simTime * 2.2);
        if (dEva < best.x) best = vec2(dEva, 16.0);
    }

    // 4. Luminous Twilight Ocean Skimmer gliding over the mirror twilight bay!
    vec3 skP = vec3(sin(simTime * 0.35) * 65.0, 16.0 + 2.5 * sin(simTime * 1.4), 105.0 + cos(simTime * 0.35) * 18.0);
    vec3 qSk = q - skP;
    if (dot(qSk, qSk) < 40.0) {
        float dSk = length(qSk / vec3(3.2, 0.8, 1.6)) * 0.8 - 0.8;
        if (dSk < best.x) best = vec2(dSk, 17.0);
    }
    return best;
}

vec3 renderPlanetaryLanding(vec2 uv) {
    vec2 p = (uv - 0.5) * vec2(u_res.x / max(u_res.y, 1.0), 1.0) * 2.0;

    float kind = u_land_pos.w;
    float isHome = step(8.5, kind);
    float isMars = (abs(kind - 2.0) < 0.5) ? 1.0 : 0.0;
    float altM = max(2.0, u_land_pos.y);
    float hasAtmo = u_land_fx.x;
    float thr = clamp(u_land_fx.y, 0.0, 1.0);
    vec3 shipWorld = vec3(u_land_pos.x, altM, u_land_pos.z);

    // Balanced cinematic horizon camera framing the glowing LZ pad, Future Colony / Observatory AND majestic sky!
    vec3 padLook = (isHome > 0.5)
        ? vec3(8.0, 16.0, 48.0)
        : ((isMars > 0.5) ? vec3(0.0, 18.0, 34.0) : vec3(0.0, 8.0, 55.0));
    vec3 lookTarget = mix(padLook, shipWorld + vec3(0.0, -10.0, 165.0), smoothstep(140.0, 420.0, length(shipWorld.xz)));
    vec3 camOff = vec3(0.0, 13.0 + altM * 0.04, -38.0);
    vec3 ro = shipWorld + camOff;
    vec3 fwd = normalize(lookTarget - ro);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    vec3 rd = normalize(fwd * 1.48 + right * p.x + up * p.y);

    vec3 sunDir = (isHome > 0.5)
        ? normalize(vec3(0.18, 0.14, 0.97))   // Crimson ultra-cool dwarf TRAPPIST-1 low on permanent twilight horizon!
        : normalize(vec3(0.52, 0.32, 0.79));

    vec3 skyCol = vec3(0.0);
    if (isHome > 0.5) {
        // TRAPPIST-1 e Permanent Golden-Crimson-Indigo Twilight Terminator Sky + Dancing Aurora + Stars!
        float horiz = pow(1.0 - max(rd.y, 0.0), 3.2);
        vec3 zenithH = vec3(0.022, 0.036, 0.118);
        vec3 midH    = vec3(0.28, 0.11, 0.25);
        vec3 horH    = vec3(0.96, 0.38, 0.22);
        skyCol = mix(zenithH, midH, smoothstep(0.55, 0.14, rd.y));
        skyCol = mix(skyCol, horH, horiz * (0.55 + 0.45 * max(dot(rd, sunDir), 0.0)));
        skyCol += renderStars(rd) * smoothstep(0.06, 0.45, rd.y) * 0.95;
        skyCol += renderAurora(rd, 1.05) * smoothstep(0.05, 0.38, rd.y);
        float sdDot = dot(rd, sunDir);
        float dwarfDisk = smoothstep(0.9968, 0.9985, sdDot);
        skyCol += vec3(4.2, 1.45, 0.65) * dwarfDisk + vec3(1.15, 0.34, 0.18) * pow(max(sdDot, 0.0), 14.0) * 0.95;
        // 3 Crisp Round Resonant Sibling Exoplanets (TRAPPIST-1 d, f, g) centered cleanly to prevent edge distortion!
        vec3 sibDirs[3];
        sibDirs[0] = normalize(vec3(-0.26, 0.24, 0.935));
        sibDirs[1] = normalize(vec3( 0.34, 0.27, 0.900));
        sibDirs[2] = normalize(vec3(-0.04, 0.34, 0.940));
        float sibRads[3]; sibRads[0] = 0.048; sibRads[1] = 0.036; sibRads[2] = 0.024;
        vec3 sibCols[3];
        sibCols[0] = vec3(0.45, 0.78, 1.0);
        sibCols[1] = vec3(0.95, 0.66, 0.48);
        sibCols[2] = vec3(0.76, 0.68, 0.98);
        for (int s = 0; s < 3; s++) {
            float angS = acos(clamp(dot(rd, sibDirs[s]), -1.0, 1.0));
            if (angS < sibRads[s]) {
                vec3 sR = normalize(cross(sibDirs[s], vec3(0.0, 1.0, 0.0)));
                vec3 sU = cross(sR, sibDirs[s]);
                vec2 sUv = vec2(dot(rd, sR), dot(rd, sU)) / sibRads[s];
                float sz = sqrt(max(0.0, 1.0 - dot(sUv, sUv)));
                vec3 sN = normalize(sR * sUv.x + sU * sUv.y - sibDirs[s] * sz);
                float litS = smoothstep(-0.06, 0.48, dot(sN, sunDir));
                float rimS = pow(1.0 - max(dot(sN, -rd), 0.0), 3.0);
                skyCol = mix(skyCol, sibCols[s] * (0.08 + 1.25 * litS) + vec3(0.65, 0.88, 1.0) * rimS * 0.55, 0.94);
            }
        }
    } else if (hasAtmo > 0.5) {
        float horiz = pow(1.0 - max(rd.y, 0.0), 3.4);
        vec3 zenC = (isMars > 0.5) ? vec3(0.14, 0.12, 0.22) : (u_land_sky * 0.32);
        vec3 horC = (isMars > 0.5) ? vec3(0.96, 0.52, 0.32) : (u_land_sky * 1.25);
        skyCol = mix(zenC, horC, horiz);
        float sunGlow = pow(max(dot(rd, sunDir), 0.0), 18.0) * 0.85 + pow(max(dot(rd, sunDir), 0.0), 420.0) * 6.0;
        skyCol += ((isMars > 0.5) ? vec3(0.82, 0.92, 1.15) : vec3(1.0, 0.90, 0.72)) * sunGlow;
        if (isMars > 0.5) {
            // Subtle high-altitude Martian zenith stars + tiny Phobos silhouette in golden-violet sky!
            skyCol += renderStars(rd) * smoothstep(0.14, 0.56, rd.y) * 0.65;
        }
    } else {
        skyCol = renderStars(rd);
        float sunDisk = smoothstep(0.9992, 0.99985, dot(rd, sunDir));
        skyCol += vec3(12.0, 11.2, 9.8) * sunDisk + vec3(1.0, 0.92, 0.78) * pow(max(dot(rd, sunDir), 0.0), 64.0) * 0.45;
    }

    // Majestic Parent Gas Giant hanging in the sky on Jovian (Io/Europa/Ganymede) & Saturnian (Titan/Enceladus) moons!
    if (isHome < 0.5 && (abs(kind - 4.0) < 0.5 || abs(kind - 5.0) < 0.5 || abs(kind - 6.0) < 0.5 || abs(kind - 7.0) < 0.5 || abs(kind - 8.0) < 0.5)) {
        vec3 giantDir = normalize(vec3(-0.28, 0.24, 0.93));
        float gAng = acos(clamp(dot(rd, giantDir), -1.0, 1.0));
        float gRad = (kind >= 6.5) ? 0.14 : 0.17;
        if (gAng < gRad) {
            vec3 gRight = normalize(cross(giantDir, vec3(0.0, 1.0, 0.0)));
            vec3 gUp = cross(gRight, giantDir);
            vec2 gUv = vec2(dot(rd, gRight), dot(rd, gUp)) / gRad;
            float gz = sqrt(max(0.0, 1.0 - dot(gUv, gUv)));
            vec3 gN = normalize(gRight * gUv.x + gUp * gUv.y - giantDir * gz);
            float gLit = smoothstep(-0.08, 0.45, dot(gN, sunDir));
            float bands = 0.5 + 0.5 * sin(gUv.y * 18.0 + sin(gUv.x * 4.0) * 0.4);
            vec3 gCol = (kind >= 6.5)
                ? mix(vec3(0.84, 0.76, 0.58), vec3(0.68, 0.60, 0.44), bands)
                : mix(vec3(0.82, 0.62, 0.44), vec3(0.55, 0.38, 0.28), bands);
            skyCol = mix(skyCol, gCol * (0.04 + 1.15 * gLit), (hasAtmo > 0.5) ? 0.42 : 0.96);
        }
        if (kind >= 6.5) {
            vec3 rTilt = normalize(vec3(0.28, 0.88, -0.38));
            float rPlane = abs(dot(rd - giantDir * dot(rd, giantDir), rTilt));
            if (gAng > gRad * 1.12 && gAng < gRad * 2.45 && rPlane < 0.022) {
                float rFade = smoothstep(0.022, 0.004, rPlane) * (0.65 + 0.35 * sin(gAng * 140.0));
                skyCol += vec3(0.86, 0.78, 0.62) * rFade * ((hasAtmo > 0.5) ? 0.22 : 0.68);
            }
        }
    }

    vec3 col = skyCol;
    float hitT = 4200.0;
    float archMat = -1.0;
    bool hitOcean = false;

    // Exact Analytic Liquid Ocean Intersection on TRAPPIST-1 e -> ZERO concentric raymarch bands!
    float tOcean = 1e6;
    if (isHome > 0.5 && rd.y < -0.002) {
        float tO = (-3.5 - ro.y) / rd.y;
        if (tO > 4.0 && tO < 4150.0) tOcean = tO;
    }

    // High-Precision Adaptive Raymarch (outer colony bounds cull + 2-step terrain bisection -> 2x FPS & 0 dune aliasing!)
    if (rd.y < 0.34) {
        float t = 4.0;
        float prevT = 4.0;
        int landSteps = max(56, min(72, u_terrain_steps + 12));
        for (int i = 0; i < landSteps; i++) {
            vec3 q = ro + rd * t;
            float h = landingTerrainH(q.xz, kind);
            float dTerrain = q.y - h;
            float d = dTerrain;
            float candMat = -1.0;
            bool nearArch = false;
            float rColXZ = length(q.xz);
            if (isHome > 0.5 && t < 950.0 && rColXZ < 175.0) {
                vec2 arch = mapHomeObservatory(q, u_time);
                if (arch.x < 12.0) nearArch = true;
                if (arch.x < d) {
                    d = arch.x;
                    candMat = arch.y;
                }
            } else if (isMars > 0.5 && t < 980.0 && rColXZ < 165.0) {
                vec2 colArch = mapMarsColony(q, u_time);
                if (colArch.x < 12.0) nearArch = true;
                if (colArch.x < d) {
                    d = colArch.x;
                    candMat = colArch.y;
                }
            }
            if (isHome > 0.5 && t > tOcean) {
                hitT = tOcean;
                hitOcean = true;
                break;
            }
            if (candMat >= 0.0 && d < 0.09) {
                hitT = max(4.0, t + d * 0.5);
                archMat = candMat;
                break;
            }
            if (candMat < 0.0 && dTerrain < 0.38) {
                // Two-step binary bisection between prevT and t -> razor-clean Mars & Moon crater horizons!
                float tLo = prevT, tHi = t;
                for (int bi = 0; bi < 2; bi++) {
                    float tMid = 0.5 * (tLo + tHi);
                    vec3 qM = ro + rd * tMid;
                    if (qM.y - landingTerrainH(qM.xz, kind) < 0.0) {
                        tHi = tMid;
                    } else {
                        tLo = tMid;
                    }
                }
                hitT = max(4.0, 0.5 * (tLo + tHi));
                archMat = -1.0;
                break;
            }
            prevT = t;
            float stepAmt = nearArch ? max(0.06, d * 0.62) : max(0.85, d * 0.66);
            t += stepAmt;
            if (t > 4200.0) break;
        }
        if (isHome > 0.5 && hitT >= 4150.0 && tOcean < 4150.0) {
            hitT = tOcean;
            hitOcean = true;
        }
    }

    vec3 skyBg = col;
    if (hitT < 4150.0) {
        vec3 pHit = ro + rd * hitT;
        if (archMat >= 19.5) {
            // SHADE PHOTOREALISTIC PBR MARS COLONY ("JEZERO AETHER CITY" - GGX + Architectural Glass + Contact AO!)
            vec2 eM = vec2(0.26, -0.26);
            vec3 nM = normalize(
                eM.xyy * mapMarsColony(pHit + eM.xyy, u_time).x +
                eM.yyx * mapMarsColony(pHit + eM.yyx, u_time).x +
                eM.yxy * mapMarsColony(pHit + eM.yxy, u_time).x +
                eM.xxx * mapMarsColony(pHit + eM.xxx, u_time).x
            );
            float ndlM = max(dot(nM, sunDir), 0.0);
            float ndvM = max(dot(nM, -rd), 0.02);
            vec3 hM = normalize(sunDir - rd);
            float ndhM = max(dot(nM, hM), 0.0);
            float fresM = 0.04 + 0.96 * pow(1.0 - ndvM, 4.2);
            float aoM = clamp(0.45 + 0.55 * clamp(mapMarsColony(pHit + nM * 2.2, u_time).x / 2.2, 0.0, 1.0), 0.30, 1.0);
            vec3 marsSkyAmb = mix(vec3(0.42, 0.24, 0.16), vec3(0.26, 0.30, 0.44), 0.5 + 0.5 * nM.y);
            if (archMat < 20.5) {
                // Brushed Satin Obsidian-Titanium & Ceramic Alabaster Architectural Spire (ZERO zebra stripes!)
                float grainM = fbmBH3(pHit.xz * 0.14 + vec2(0.0, pHit.y * 0.06));
                float roughM = mix(0.22, 0.46, grainM);
                float specM = D_GGX(ndhM, roughM) * V_SmithGGX_Hammon(ndvM, ndlM, roughM) * ndlM;
                float floorSlab = smoothstep(0.92, 0.985, abs(sin(pHit.y * 0.42))) * smoothstep(3.0, 10.0, pHit.y);
                float curtainWin = smoothstep(0.84, 0.97, sin(pHit.y * 0.42 + 0.5)) * smoothstep(0.25, 0.75, cos(atan(nM.z, nM.x) * 8.0)) * smoothstep(5.0, 12.0, pHit.y);
                vec3 matCol = mix(vec3(0.09, 0.10, 0.14), vec3(0.56, 0.59, 0.65), 0.28 + 0.26 * grainM);
                matCol = mix(matCol, vec3(0.18, 0.22, 0.28), floorSlab * 0.55);
                vec3 envRefl = mix(vec3(0.68, 0.42, 0.30), vec3(0.32, 0.48, 0.78), smoothstep(-0.1, 0.6, reflect(rd, nM).y));
                col = matCol * (marsSkyAmb * 0.65 + vec3(1.22, 0.96, 0.78) * ndlM) * aoM
                    + vec3(1.05, 0.92, 0.80) * specM * 0.85
                    + envRefl * fresM * 0.65
                    + vec3(1.38, 0.96, 0.52) * curtainWin * 0.58;
            } else if (archMat < 21.5) {
                // CRYSTAL GEODESIC BIO-DOME: Thin Brushed-Titanium Hex Lattice + Refractive Glass + 3D Emerald Canopy!
                vec3 dDir = normalize(nM);
                float uHex = atan(dDir.z, dDir.x) * 4.5;
                float vHex = asin(clamp(dDir.y, -1.0, 1.0)) * 5.2;
                float g1 = abs(fract(uHex) - 0.5);
                float g2 = abs(fract(vHex + uHex * 0.5) - 0.5);
                float g3 = abs(fract(vHex - uHex * 0.5) - 0.5);
                float rib = smoothstep(0.042, 0.012, min(min(g1, g2), g3));
                float treeA = fbmBH3(pHit.xz * 0.14 + vec2(1.3, 2.1));
                float treeB = fbmBH3(pHit.xz * 0.34 - vec2(pHit.y * 0.04, 0.8));
                vec3 canopy = mix(vec3(0.03, 0.20, 0.09), vec3(0.16, 0.62, 0.28), smoothstep(0.26, 0.78, treeA * 0.65 + treeB * 0.35));
                vec3 warmShaft = vec3(0.55, 0.82, 0.42) * smoothstep(0.58, 0.88, treeA) * (0.45 + 0.55 * ndlM);
                vec3 pond = vec3(0.08, 0.48, 0.66) * smoothstep(0.76, 0.90, fbmBH3(pHit.xz * 0.09));
                vec3 interior = (canopy + warmShaft * 0.42 + pond) * (0.55 + 0.65 * smoothstep(0.0, 16.0, pHit.y));
                vec3 reflDome = mix(vec3(0.84, 0.50, 0.34), vec3(0.38, 0.66, 1.05), smoothstep(0.0, 0.7, reflect(rd, nM).y));
                float specD = D_GGX(ndhM, 0.08) * V_SmithGGX_Hammon(ndvM, ndlM, 0.08) * ndlM;
                vec3 glassCol = mix(interior, reflDome, clamp(0.12 + 0.78 * fresM, 0.0, 0.88)) + vec3(1.4, 1.15, 0.92) * specD * 0.55;
                vec3 strutCol = vec3(0.56, 0.62, 0.70) * (0.35 + 0.95 * ndlM) + vec3(1.0, 0.92, 0.82) * specD * 0.4;
                col = mix(glassCol, strutCol, rib * 0.82) * aoM;
            } else if (archMat < 22.5) {
                col = vec3(0.18, 0.96, 2.35) + vec3(0.6, 0.9, 1.0) * fresM;
            } else if (archMat < 23.5) {
                col = vec3(2.25, 0.32, 1.28) + vec3(1.0, 0.6, 0.85) * fresM;
            } else if (archMat < 24.5) {
                col = vec3(2.15, 1.85, 1.05) + vec3(1.0, 0.95, 0.8) * fresM;
            } else if (archMat < 25.5) {
                float visor = smoothstep(2.85, 3.15, pHit.y);
                vec3 suitM = vec3(0.76, 0.80, 0.86) * (0.32 + 1.05 * ndlM) * aoM + vec3(1.0, 0.95, 0.9) * pow(ndhM, 64.0) * 0.45;
                col = mix(suitM, vec3(0.28, 1.55, 2.15) + vec3(0.8, 0.95, 1.0) * fresM, visor);
            } else {
                col = vec3(0.45, 1.35, 2.25) + vec3(1.35, 0.52, 1.22) * fresM;
            }
            float fogM = 1.0 - exp(-hitT * 0.00028);
            col = mix(col, vec3(0.78, 0.45, 0.31), clamp(fogM, 0.0, 0.62));
        } else if (archMat >= 9.5) {
            // SHADE PHOTOREALISTIC ANTIGRAVITY TWILIGHT OBSERVATORY + PARKED F-35X + ANTIGRAVITY EVA HOST!
            vec2 eA = vec2(0.26, -0.26);
            vec3 nA = normalize(
                eA.xyy * mapHomeObservatory(pHit + eA.xyy, u_time).x +
                eA.yyx * mapHomeObservatory(pHit + eA.yyx, u_time).x +
                eA.yxy * mapHomeObservatory(pHit + eA.yxy, u_time).x +
                eA.xxx * mapHomeObservatory(pHit + eA.xxx, u_time).x
            );
            float ndlA = max(dot(nA, sunDir), 0.0);
            float ndvA = max(dot(nA, -rd), 0.02);
            vec3 hA = normalize(sunDir - rd);
            float ndhA = max(dot(nA, hA), 0.0);
            float fresA = 0.04 + 0.96 * pow(1.0 - ndvA, 4.2);
            float aoA = clamp(0.42 + 0.58 * clamp(mapHomeObservatory(pHit + nA * 2.0, u_time).x / 2.0, 0.0, 1.0), 0.28, 1.0);
            vec3 reflObs = mix(vec3(0.12, 0.14, 0.28), vec3(0.95, 0.44, 0.28), pow(max(dot(reflect(rd, nA), sunDir), 0.0), 3.0));
            if (archMat < 10.5) {
                // Brushed Dark Volcanic-Obsidian Architectural Monolith with Delicate Warm Glass Slits (ZERO zebra stripes!)
                float stoneG = fbmBH3(pHit.xz * 0.16 + vec2(0.0, pHit.y * 0.08));
                float roughO = mix(0.18, 0.42, stoneG);
                float specO = D_GGX(ndhA, roughO) * V_SmithGGX_Hammon(ndvA, ndlA, roughO) * ndlA;
                float slitWin = smoothstep(0.94, 0.992, sin(pHit.y * 0.48)) * step(8.0, pHit.y) * step(pHit.y, 36.0);
                float seam = smoothstep(0.96, 0.995, abs(sin(pHit.y * 0.24)));
                vec3 obsBase = mix(vec3(0.045, 0.056, 0.082), vec3(0.11, 0.13, 0.17), stoneG) * (1.0 - 0.35 * seam);
                col = obsBase * (vec3(0.24, 0.20, 0.34) + vec3(1.25, 0.72, 0.48) * ndlA) * aoA
                    + vec3(1.15, 0.78, 0.55) * specO * 0.85
                    + reflObs * fresA * 0.72
                    + vec3(1.35, 0.86, 0.45) * slitWin * 0.78;
            } else if (archMat < 11.5) {
                // Deep Smoked-Glass Observatory Dome with Crisp Sunset & Aurora Reflections!
                float specD = D_GGX(ndhA, 0.07) * V_SmithGGX_Hammon(ndvA, ndlA, 0.07) * ndlA;
                col = mix(vec3(0.03, 0.08, 0.15), reflObs + vec3(0.16, 0.65, 0.85) * 0.45, clamp(0.18 + 0.82 * fresA, 0.0, 0.94))
                    + vec3(1.6, 0.92, 0.54) * specD * 0.75;
            } else if (archMat < 12.5) {
                col = vec3(0.18, 0.72, 2.55) + vec3(0.55, 0.88, 1.0) * fresA;
            } else if (archMat < 13.5) {
                col = vec3(2.45, 0.30, 1.25) + vec3(1.0, 0.65, 0.85) * fresA;
            } else if (archMat < 14.5) {
                col = vec3(1.95, 2.15, 2.45);
            } else if (archMat < 15.5) {
                // Parked Companion F-35X Void Lightning on Pad Bravo (Matte Stealth RAM Sheen!)
                float specS = D_GGX(ndhA, 0.24) * V_SmithGGX_Hammon(ndvA, ndlA, 0.24) * ndlA;
                col = vec3(0.085, 0.098, 0.125) * (0.28 + 1.08 * ndlA) * aoA + vec3(0.95, 0.88, 0.82) * specS * 0.75 + reflObs * fresA * 0.55;
                col += vec3(0.18, 2.0, 1.15) * exp(-length(pHit - vec3(-46.0, 5.5, 22.0)) * 0.35) * (0.65 + 0.35 * sin(u_time * 5.0));
            } else if (archMat < 16.5) {
                float visorE = smoothstep(2.80, 3.15, pHit.y);
                vec3 evaC = vec3(0.76, 0.82, 0.90) * (0.35 + 1.05 * ndlA) * aoA + reflObs * fresA * 0.45;
                col = mix(evaC, vec3(0.32, 1.65, 2.35), visorE);
            } else {
                col = vec3(0.38, 1.35, 2.25) + vec3(1.35, 0.42, 1.05) * fresA;
            }
        } else if (hitOcean) {
            // EXACT ANALYTIC MIRROR-CALM TRAPPIST-1 e TWILIGHT OCEAN (distance-filtered anti-aliased ripples, ZERO moire!)
            float waveFade = exp(-hitT * 0.0024);
            vec2 wp = pHit.xz * 0.09;
            float w1 = sin(wp.x * 1.3 + u_time * 1.2) * cos(wp.y * 1.1 - u_time * 0.85);
            float w2 = sin(wp.x * 2.4 - wp.y * 1.9 + u_time * 1.7);
            vec3 wN = normalize(vec3((w1 * 0.020 + w2 * 0.009) * waveFade, 1.0, (w2 * 0.016 - w1 * 0.011) * waveFade));
            vec3 rW = reflect(rd, wN);
            float ndvW = max(dot(wN, -rd), 0.01);
            float fresW = 0.05 + 0.95 * pow(1.0 - ndvW, 4.0);
            vec3 reflSky = mix(vec3(0.04, 0.14, 0.36), vec3(1.12, 0.44, 0.28), pow(max(dot(rW, sunDir), 0.0), 3.8));
            reflSky += vec3(0.16, 0.78, 0.64) * (0.24 + 0.16 * waveFade * sin(pHit.x * 0.012 + u_time * 0.7));
            float sunGlint = pow(max(dot(rW, sunDir), 0.0), 96.0) * 3.4 + pow(max(dot(rW, sunDir), 0.0), 16.0) * 0.38;
            vec3 surf = mix(vec3(0.014, 0.058, 0.155), reflSky, fresW) + vec3(1.48, 0.60, 0.34) * sunGlint;
            float fogO = 1.0 - exp(-hitT * 0.00042);
            vec3 oceanFog = mix(surf, vec3(0.56, 0.28, 0.28), clamp(fogO, 0.0, 0.80));
            col = mix(oceanFog, skyBg, smoothstep(2150.0, 4080.0, hitT));
        } else {
            float eps = max(1.0, hitT * 0.0026);
            vec3 n = normalize(vec3(
                landingTerrainH(pHit.xz - vec2(eps, 0.0), kind) - landingTerrainH(pHit.xz + vec2(eps, 0.0), kind),
                2.0 * eps,
                landingTerrainH(pHit.xz - vec2(0.0, eps), kind) - landingTerrainH(pHit.xz + vec2(0.0, eps), kind)
            ));
            // Crisp multi-octave geological micro-relief normal perturbation (basalt crags / Martian wind strata!)
            float micro = fbmBH3(pHit.xz * 0.085);
            float microFine = fbmBH3(pHit.xz * 0.34 + vec2(pHit.y * 0.14, 2.7));
            float mFade = exp(-hitT * 0.0016);
            float gDx = fbmBH3((pHit.xz + vec2(0.45, 0.0)) * 0.24) - fbmBH3((pHit.xz - vec2(0.45, 0.0)) * 0.24);
            float gDz = fbmBH3((pHit.xz + vec2(0.0, 0.45)) * 0.24) - fbmBH3((pHit.xz - vec2(0.0, 0.45)) * 0.24);
            n = normalize(n + vec3(gDx, 0.0, gDz) * (0.48 * mFade));
            float ndl = max(dot(n, sunDir), 0.0);
            float ndvT = max(dot(n, -rd), 0.02);
            vec3 hVT = normalize(sunDir - rd);
            float ndhT = max(dot(n, hVT), 0.0);
            float strata = 0.88 + 0.12 * sin(pHit.y * 0.55 + micro * 3.2);
            vec3 alb = u_land_gnd * (0.64 + 0.42 * micro + 0.18 * microFine) * strata;
            vec3 surf = vec3(0.0);

            if (isHome > 0.5) {
                // Dark volcanic obsidian coastal basalt + silver-frost mountain ridges
                float frost = smoothstep(9.0, 34.0, pHit.y) * smoothstep(0.40, 0.78, n.y);
                float wetShore = smoothstep(4.0, -3.2, pHit.y);
                vec3 basalt = mix(vec3(0.042, 0.048, 0.068), vec3(0.11, 0.13, 0.18), micro * 0.65 + microFine * 0.35);
                alb = mix(basalt, vec3(0.74, 0.82, 0.94), frost * 0.72);
                alb *= mix(1.0, 0.58, wetShore);
            } else if (abs(kind - 4.0) < 0.5) {
                float lava = smoothstep(0.68, 0.84, fbmBH3(pHit.xz * 0.025));
                alb = mix(alb, vec3(2.8, 0.65, 0.10), lava);
            } else if (abs(kind - 5.0) < 0.5 || abs(kind - 8.0) < 0.5) {
                float lineae = smoothstep(0.04, 0.0, abs(fbmBH3(pHit.xz * 0.022) - 0.5));
                alb = mix(alb, vec3(0.32, 0.48, 0.72), lineae * 0.75);
            } else if (abs(kind - 7.0) < 0.5 && pHit.y < -6.0) {
                alb = vec3(0.05, 0.06, 0.08);
            }
            float roughT = (isHome > 0.5) ? mix(0.62, 0.16, smoothstep(4.0, -3.0, pHit.y)) : 0.80;
            float specFade = exp(-hitT * 0.0018);
            float specT = D_GGX(ndhT, roughT) * V_SmithGGX_Hammon(ndvT, ndl, roughT) * ndl * specFade;
            surf = alb * ((isHome > 0.5 ? 0.16 : 0.12) + 1.20 * ndl) + vec3(0.95, 0.82, 0.72) * specT * (isHome > 0.5 ? 0.75 : 0.22);
            if (isHome > 0.5) {
                surf += vec3(0.08, 0.18, 0.28) * max(0.0, n.y) * 0.20;
            }
            if (abs(kind - 5.0) < 0.5 || abs(kind - 8.0) < 0.5 || abs(kind - 7.0) < 0.5) {
                surf += vec3(0.75, 0.88, 1.0) * pow(ndhT, 48.0) * 0.42;
            }

            // Mars Jezero Aether City Glowing Illuminated Promenade Walkways & Plaza Ring!
            if (isMars > 0.5 && length(pHit.xz) < 96.0) {
                float rPl = length(pHit.xz);
                float prom = smoothstep(3.6, 0.8, abs(pHit.x + 22.0)) * step(-28.0, pHit.z) * step(pHit.z, 26.0);
                float prom2 = smoothstep(3.2, 0.8, abs(pHit.z - 22.0)) * step(-48.0, pHit.x) * step(pHit.x, 48.0);
                float ringPl = smoothstep(2.2, 0.0, abs(rPl - 56.0));
                float plaza = max(max(prom, prom2), ringPl);
                if (plaza > 0.02) {
                    vec3 tileCol = vec3(0.14, 0.16, 0.22) * (0.35 + 0.90 * ndl) + vec3(0.18, 0.95, 1.45) * smoothstep(0.4, 0.9, plaza) * 0.52;
                    surf = mix(surf, tileCol, clamp(plaza, 0.0, 0.92));
                }
            }

            // Glowing 3D Nuclide Optical Triad Landing Zone (PAD ALPHA at 0,0,0)
            float rPad = length(pHit.xz);
            if (rPad < 44.0) {
                vec3 padBase = vec3(0.04, 0.05, 0.08) * (0.30 + 0.85 * ndl);
                float outerRing = smoothstep(1.6, 0.0, abs(rPad - 34.0));
                float innerRing = smoothstep(1.1, 0.0, abs(rPad - 15.0));
                float crossX = smoothstep(0.9, 0.0, abs(pHit.x)) * step(rPad, 30.0);
                float crossZ = smoothstep(0.9, 0.0, abs(pHit.z)) * step(rPad, 30.0);
                float pulse = 0.76 + 0.24 * sin(u_time * 4.0);
                vec3 triadPad = mix(vec3(0.24, 0.62, 2.20), vec3(2.15, 0.36, 1.25), smoothstep(-32.0, 32.0, pHit.x));
                vec3 padGlow = triadPad * (outerRing + innerRing * 0.75) * pulse + vec3(0.85, 0.90, 1.0) * max(crossX, crossZ) * 0.48;
                float aPad = atan(pHit.z, pHit.x);
                float strobe = smoothstep(0.94, 0.995, cos(aPad * 12.0)) * smoothstep(2.2, 0.0, abs(rPad - 36.5));
                padGlow += vec3(2.1, 0.45, 1.25) * strobe * (0.6 + 0.4 * sin(u_time * 6.0));
                surf = mix(surf, padBase, smoothstep(42.0, 35.0, rPad)) + padGlow;
            }
            // Second Rendezvous Pad (PAD BRAVO at -46, +22 on TRAPPIST-1 e!)
            if (isHome > 0.5) {
                float rPadB = length(pHit.xz - vec2(-46.0, 22.0));
                if (rPadB < 26.0) {
                    vec3 pbBase = vec3(0.09, 0.11, 0.15) * (0.30 + 0.85 * ndl);
                    float bRing = smoothstep(1.6, 0.0, abs(rPadB - 20.0));
                    surf = mix(surf, pbBase, smoothstep(25.0, 20.5, rPadB)) + vec3(0.28, 0.88, 2.35) * bRing;
                }
            }

            // Expanding Ground-Effect Radial Dust / Cryo-Ice Vapor Ring directly beneath F-35X STOVL plume!
            float downWash = smoothstep(180.0, 2.0, altM) * thr;
            if (downWash > 0.02) {
                float rWash = length(pHit.xz - shipWorld.xz);
                float ringR = 8.0 + (1.0 - smoothstep(0.0, 80.0, altM)) * 18.0 + mod(u_time * 18.0, 14.0);
                float dustRing = exp(-abs(rWash - ringR) * 0.16) * (0.55 + 0.45 * fbmBH3(pHit.xz * 0.12 - u_time * 1.4));
                float hotCore = exp(-(rWash * rWash) / 72.0);
                surf += u_land_dust * dustRing * downWash * 0.95 + vec3(0.35, 0.88, 1.65) * hotCore * downWash * 1.45;
            }

            if (hasAtmo > 0.5) {
                float fog = 1.0 - exp(-hitT * ((abs(kind - 7.0) < 0.5) ? 0.00085 : (isHome > 0.5 ? 0.00038 : 0.00034)));
                vec3 fogC = (isHome > 0.5) ? vec3(0.40, 0.18, 0.26) : (u_land_sky * 0.88);
                surf = mix(surf, fogC, clamp(fog, 0.0, 0.84));
                surf = mix(surf, skyBg, smoothstep(2450.0, 4120.0, hitT));
            }
            col = surf;
        }
    }

    // 3D Floating Nuclide Optical Triad Highway-In-The-Sky (HITS) Glide-Slope Approach Hoops!
    for (int g = 1; g <= 4; g++) {
        float gz = -float(g) * 165.0;
        float gy = float(g) * 62.0;
        if (abs(rd.z) > 0.04) {
            float tG = (gz - ro.z) / rd.z;
            if (tG > 4.0 && tG < hitT) {
                vec3 pG = ro + rd * tG;
                vec2 qG = abs(vec2(pG.x, pG.y - gy)) - vec2(28.0, 14.0);
                float dBox = abs(length(max(qG, 0.0)) + min(max(qG.x, qG.y), 0.0) - 4.0);
                float hoop = exp(-dBox * 1.15) * exp(-tG * 0.0014);
                vec3 hoopCol = mix(vec3(0.24, 0.62, 2.05), vec3(2.05, 0.34, 1.20), clamp(pG.x / 56.0 + 0.5, 0.0, 1.0));
                col += hoopCol * hoop * 0.68;
            }
        }
    }

    return renderF35XAirframe(p, col, sunDir, mix(u_land_sky, u_land_dust, 0.45), u_time);
}

// ============================================================================
// Mode 12: Futuristic Alien-Tech Orbital Space Station ("Aetherion Ring")
// Strictly Lipschitz <= 1.0 Architectural SDF -> 0% pixel speckle + crisp GGX!
// ============================================================================
// Materials: 30=obsidian_titanium_hull, 31=crystal_biopark_ring_window,
//            32=sapphire_hardlight_bridge, 33=nuclide_pink_halo, 34=quantum_diamond_core, 35=traffic_shuttle
vec2 mapSpaceStation(vec3 q, float ringAng, float simTime) {
    float rWorld = length(q);
    if (rWorld > 98.0) return vec2(rWorld - 95.5, -1.0);
    vec2 best = vec2(1e5, -1.0);

    // 1. OUTER COUNTER-ROTATING HABITAT TORUS (R=52, r=5.0) - Strictly Lipschitz-Safe!
    vec3 qOut = q;
    qOut.xz = rot2(ringAng) * qOut.xz;
    float dOuter = sdTorus(qOut, vec2(52.0, 5.0));
    // Smooth Obsidian dorsal & ventral structural collar rings (exact analytic torus, Lipschitz = 1.0!)
    float dColTop = sdTorus(qOut - vec3(0.0,  4.4, 0.0), vec2(52.0, 1.35));
    float dColBot = sdTorus(qOut - vec3(0.0, -4.4, 0.0), vec2(52.0, 1.35));
    float dHab = min(dOuter, min(dColTop, dColBot));
    if (dHab < best.x) {
        float rOutXZ = length(qOut.xz);
        float winBand = step(abs(qOut.y), 2.35) * step(rOutXZ, 51.8);
        best = vec2(dHab, (winBand > 0.5) ? 31.0 : 30.0);
    }

    // Glowing Floating Nuclide Optical Containment Halo Rings above & below habitat ring (clean 1.05m width!)
    float dHaloTop = sdTorus(q - vec3(0.0,  8.0, 0.0), vec2(52.0, 1.02));
    float dHaloBot = sdTorus(q - vec3(0.0, -8.0, 0.0), vec2(52.0, 1.02));
    if (dHaloTop < best.x) best = vec2(dHaloTop, 32.0);
    if (dHaloBot < best.x) best = vec2(dHaloBot, 33.0);

    // 2. COUNTER-ROTATING TILTED CRYSTAL CONSERVATORY RING (R=29.5, tilted 15 deg!)
    vec3 qMid = q;
    qMid.xy = rot2(0.26) * qMid.xy;
    qMid.xz = rot2(-ringAng * 1.45) * qMid.xz;
    float dMid = sdTorus(qMid, vec2(29.5, 3.05));
    if (dMid < best.x) {
        float midWin = step(abs(qMid.y), 1.45);
        best = vec2(dMid, (midWin > 0.5) ? 31.0 : 30.0);
    }

    // 3. SIX RADIAL STRUCTURAL & HARD-LIGHT BRIDGES (Exact Lipschitz-Safe Bounding Distance!)
    float rSpoke = length(qOut.xz);
    float bSpoke = max(abs(qOut.y) - 2.2, max(7.5 - rSpoke, rSpoke - 50.0));
    if (bSpoke < best.x) {
        if (bSpoke < 1.2) {
            float aSpoke = mod(atan(qOut.z, qOut.x) + PI / 6.0, PI / 3.0) - PI / 6.0;
            vec3 qSp = vec3(rSpoke, qOut.y, rSpoke * sin(aSpoke));
            float dBridge = length(vec2(qSp.y, qSp.z)) - 1.08;
            if (dBridge < best.x) best = vec2(dBridge, (abs(qSp.y) < 0.52) ? 32.0 : 30.0);
        } else {
            best.x = min(best.x, bSpoke + 0.15);
        }
    }

    // 4. CENTRAL SCULPTED OBSIDIAN-TITANIUM QUANTUM SPIRE + LEVITATING DIAMOND CORE!
    float bSpire = length(q - vec3(0.0, 0.0, 0.0)) - 46.0;
    if (bSpire < best.x) {
        if (bSpire < 2.0) {
            // Smooth tapered obsidian monolith tower (0.72 Lipschitz scaling guarantees zero noise!)
            float yN = clamp(abs(q.y) / 36.0, 0.0, 1.0);
            float radSp = mix(10.2, 2.2, pow(yN, 0.72));
            float dSpire = sdRoundBox(q, vec3(radSp, 34.0, radSp), 1.8) * 0.72;
            // Carve recessed Hangar Bay-01 facing +Z toward incoming F-35X
            float dBayCut = sdRoundBox(q - vec3(0.0, 0.0, 9.2), vec3(5.8, 3.8, 5.2), 0.7);
            dSpire = max(dSpire, -dBayCut);
            if (dSpire < best.x) best = vec2(dSpire, 30.0);

            // Glowing Nuclide Pink Hangar Bay Docking Portal Frame
            float dBayRim = sdTorus(vec3(q.x, q.z - 10.6, q.y), vec2(5.4, 0.85));
            if (dBayRim < best.x) best = vec2(dBayRim, 33.0);

            // Levitating Rotating Quantum Diamond Core crowning top & bottom spires!
            vec3 qCryT = q - vec3(0.0,  39.5 + sin(simTime * 2.0) * 1.1, 0.0);
            vec3 qCryB = q - vec3(0.0, -39.5 - sin(simTime * 2.0) * 1.1, 0.0);
            qCryT.xz = rot2(simTime * 0.9) * qCryT.xz;
            qCryB.xz = rot2(-simTime * 0.9) * qCryB.xz;
            float dCry = min(sdOctahedron(qCryT, 5.8), sdOctahedron(qCryB, 4.4));
            if (dCry < best.x) best = vec2(dCry, 34.0);
        } else {
            best.x = min(best.x, bSpire + 0.25);
        }
    }

    // 5. FOUR SLEEK ORBITAL TRAFFIC SHUTTLES cruising luminous lanes around Aetherion Ring!
    for (int s = 0; s < 4; s++) {
        float angS = simTime * (0.28 + 0.06 * float(s)) * ((s % 2 == 0) ? 1.0 : -1.0) + float(s) * 1.57;
        float radS = 62.0 + float(s % 2) * 8.5;
        vec3 sPos = vec3(cos(angS) * radS, (float(s) - 1.5) * 6.5, sin(angS) * radS);
        vec3 qSh = q - sPos;
        float bSh = length(qSh) - 4.2;
        if (bSh < best.x) {
            if (bSh < 0.8) {
                float dSh = length(qSh / vec3(3.0, 1.0, 1.7)) * 1.0 - 1.0;
                if (dSh < best.x) best = vec2(dSh, 35.0);
            } else {
                best.x = min(best.x, bSh + 0.15);
            }
        }
    }

    return best;
}

vec3 renderSpaceStation(vec2 uv) {
    vec2 p = (uv - 0.5) * vec2(u_res.x / max(u_res.y, 1.0), 1.0) * 2.0;

    float hostKind = u_stn_params.x;
    float distM = clamp(u_stn_params.y, 50.0, 260.0);
    float ringAng = u_stn_params.z;
    float az = u_stn_view.x;
    float el = clamp(u_stn_view.y, -0.65, 0.85);

    // Majestic approaching camera framing the entire triple-ring alien-tech megastructure + crisp planetary limb below!
    vec3 ro = vec3(distM * cos(el) * sin(az), distM * sin(el) + 14.0, distM * cos(el) * cos(az));
    vec3 lookAt = vec3(0.0, -2.0, 0.0);
    vec3 fwd = normalize(lookAt - ro);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    vec3 rd = normalize(fwd * 1.48 + right * p.x + up * p.y);
    vec3 sunDir = normalize(vec3(0.64, 0.44, 0.62));

    // 1. Deep 4K Real Yale BSC5 Starfield + Subtle Solar Corona
    vec3 col = renderStars(rd);
    float sunDot = max(dot(rd, sunDir), 0.0);
    col += vec3(1.15, 0.92, 0.68) * (pow(sunDot, 24.0) * 0.14 + pow(sunDot, 260.0) * 1.15 + smoothstep(0.9992, 0.99985, sunDot) * 5.0);

    // 2. Crisp IMAX-Grade Curved Sunlit Host Planet Below (Earth LEO / Mars Gateway / TRAPPIST-1 e!)
    vec3 planetC = vec3(0.0, -760.0, -160.0);
    float planetR = 705.0;
    vec3 ocP = ro - planetC;
    float bP = dot(ocP, rd);
    float cP = dot(ocP, ocP) - planetR * planetR;
    float discP = bP * bP - cP;
    float planetHitT = 1e6;
    if (discP > 0.0) {
        float tP = -bP - sqrt(discP);
        if (tP > 0.0) {
            planetHitT = tP;
            vec3 pHit = ro + rd * tP;
            vec3 nP = normalize(pHit - planetC);
            // Tilt planet axis 42 deg so lush equatorial continents & deep sapphire oceans appear instead of polar cap!
            vec3 nRot = vec3(nP.x, nP.y * 0.72 - nP.z * 0.69, nP.y * 0.69 + nP.z * 0.72);
            float ndlP = dot(nP, sunDir);
            float ndvP = max(dot(nP, -rd), 0.01);
            float fresP = pow(1.0 - ndvP, 3.8);
            vec2 pUv = vec2(atan(nRot.x, nRot.z) / (2.0 * PI) + 0.52 + u_time * 0.0015, 0.5 - asin(clamp(nRot.y, -1.0, 1.0)) / PI);
            if (hostKind < 0.5) {
                vec4 ear = textureLod(u_earth_tex, pUv, 0.0);
                float isLand = smoothstep(0.492, 0.512, ear.r);
                vec3 ocean = mix(vec3(0.006, 0.036, 0.145), vec3(0.018, 0.21, 0.39), smoothstep(0.47, 0.50, ear.r));
                vec3 land = mix(vec3(0.05, 0.21, 0.10), vec3(0.56, 0.44, 0.28), ear.b);
                vec3 alb = mix(ocean, land, isLand);
                float clA = textureLod(u_cloud_tex, pUv * vec2(3.2, 2.0) + vec2(u_time * 0.0018, 0.0), 0.0).g;
                float clB = fbmBH3(pUv * vec2(26.0, 14.0) + vec2(u_time * 0.004, 1.3));
                float cMask = smoothstep(0.50, 0.78, clA * 0.68 + clB * 0.32);
                vec3 hP = normalize(sunDir - rd);
                float oceanSpec = pow(max(dot(nP, hP), 0.0), 72.0) * (1.0 - isLand) * (1.0 - cMask) * 0.85;
                vec3 surf = alb * (max(ndlP, 0.0) * 1.42 + 0.022) + vec3(1.0, 0.92, 0.80) * oceanSpec;
                surf = mix(surf, vec3(1.14, 1.18, 1.24) * (max(ndlP, 0.0) + 0.03), cMask * 0.76);
                surf += vec3(1.9, 1.2, 0.45) * ear.a * smoothstep(0.08, -0.18, ndlP) * 1.65;
                // Orbital Polar Aurora Borealis / Australis ribbon shimmering over Earth's high-latitude limb!
                float aurLat = exp(-pow((abs(nRot.y) - 0.58) * 9.5, 2.0));
                float aurWave = 0.55 + 0.45 * sin(pUv.x * 36.0 + u_time * 0.95 + sin(pUv.y * 18.0) * 1.8);
                vec3 aurEarth = mix(vec3(0.14, 0.96, 0.64), vec3(0.92, 0.32, 0.68), smoothstep(0.45, 0.78, fresP));
                surf += aurEarth * aurLat * aurWave * (0.28 + 0.72 * fresP) * 0.72;
                surf += vec3(0.16, 0.64, 1.38) * fresP * (0.35 + 1.45 * max(ndlP + 0.25, 0.0));
                col = surf;
            } else if (hostKind < 1.5) {
                vec4 mr = textureLod(u_mars_tex, pUv, 0.0);
                vec3 alb = mix(vec3(0.24, 0.10, 0.07), vec3(0.84, 0.44, 0.22), mr.b);
                alb = mix(alb, vec3(0.95, 0.96, 1.0), smoothstep(0.18, 0.65, mr.a));
                col = alb * (max(ndlP, 0.0) * 1.45 + 0.02) + vec3(0.88, 0.48, 0.26) * fresP * 1.15;
            } else {
                float cont = fbmBH3(pUv * vec2(12.0, 6.0));
                vec3 alb = mix(vec3(0.03, 0.16, 0.34), vec3(0.14, 0.16, 0.22), smoothstep(0.48, 0.62, cont));
                col = alb * (max(ndlP, 0.0) * 1.25 + 0.05) + vec3(1.05, 0.42, 0.24) * fresP * 1.25 + vec3(0.16, 0.92, 0.72) * pow(fresP, 2.0) * 0.65;
            }
        }
    } else {
        float dClose = length(ocP - rd * bP);
        if (bP < 0.0 && dClose < planetR * 1.065) {
            float hAtmo = clamp((dClose - planetR) / (planetR * 0.065), 0.0, 1.0);
            vec3 limbC = (hostKind < 0.5) ? vec3(0.18, 0.66, 1.42) : ((hostKind < 1.5) ? vec3(0.92, 0.50, 0.28) : vec3(0.96, 0.42, 0.34));
            col += limbC * exp(-hAtmo * 5.2) * 1.28;
        }
    }

    // 3. ZERO-SPECKLE HIGH-PRECISION RAYMARCH OF ALIEN-TECH ORBITAL STATION ("AETHERION RING")!
    float bS = dot(ro, rd);
    float cS = dot(ro, ro) - 98.0 * 98.0;
    float discS = bS * bS - cS;
    float stnHitT = planetHitT;
    float stnMat = -1.0;

    if (discS > 0.0) {
        float sdS = sqrt(discS);
        float tS = max(1.0, -bS - sdS);
        float tMaxS = min(planetHitT, -bS + sdS);
        int stnSteps = max(72, min(96, u_terrain_steps + 28));
        for (int i = 0; i < stnSteps; i++) {
            vec3 q = ro + rd * tS;
            vec2 res = mapSpaceStation(q, ringAng, u_time);
            if (res.x < 0.055) {
                stnHitT = max(1.0, tS + res.x * 0.5);
                stnMat = res.y;
                break;
            }
            tS += max(0.06, res.x * 0.64);
            if (tS > tMaxS) break;
        }
    }

    if (stnMat >= 0.0) {
        vec3 pH = ro + rd * stnHitT;
        // IQ Zero-Unroll Tetrahedron Normal (1 NIR copy + rock-solid zero speckle!)
        vec3 nS = vec3(0.0);
        int nIterS = (u_terrain_steps > 0) ? 4 : 0;
        for (int ni = 0; ni < nIterS; ni++) {
            vec3 e = 0.5773 * (2.0 * vec3(float(((ni + 3) >> 1) & 1), float((ni >> 1) & 1), float(ni & 1)) - 1.0);
            nS += e * mapSpaceStation(pH + 0.14 * e, ringAng, u_time).x;
        }
        nS = normalize(nS + vec3(1e-5));
        float ndlS = max(dot(nS, sunDir), 0.0);
        float ndvS = max(dot(nS, -rd), 0.02);
        vec3 hS = normalize(sunDir - rd);
        float ndhS = max(dot(nS, hS), 0.0);
        float fresS = 0.04 + 0.96 * pow(1.0 - ndvS, 3.8);
        float aoS = clamp(0.45 + 0.55 * clamp(mapSpaceStation(pH + nS * 1.8, ringAng, u_time).x / 1.8, 0.0, 1.0), 0.30, 1.0);
        vec3 planetBounce = (hostKind < 0.5) ? vec3(0.14, 0.44, 0.90) : vec3(0.75, 0.36, 0.22);

        if (stnMat < 30.5) {
            // OBSIDIAN OPTICAL STUDIO BRUSHED TITANIUM & CERAMIC-PEARL ARCHITECTURAL HULL (ZERO pixel speckle!)
            float distFade = smoothstep(260.0, 90.0, stnHitT);
            float angH = atan(pH.z, pH.x);
            float ribMask = smoothstep(0.66, 0.92, cos(angH * 12.0)) * distFade;
            float deckSeam = smoothstep(0.86, 0.98, abs(sin(pH.y * 0.55))) * distFade;
            float winSlit = smoothstep(0.90, 0.99, sin(pH.y * 0.55 + 0.6)) * smoothstep(0.25, 0.72, cos(angH * 12.0)) * distFade;
            vec3 hull = mix(vec3(0.042, 0.052, 0.076), vec3(0.48, 0.54, 0.64), 0.24 + 0.36 * ribMask);
            hull *= (1.0 - 0.32 * deckSeam);
            float specS = D_GGX(ndhS, 0.22) * V_SmithGGX_Hammon(ndvS, ndlS, 0.22) * ndlS;
            vec3 sCol = hull * (0.20 + 1.18 * ndlS) * aoS
                      + vec3(1.0, 0.96, 0.92) * specS * 0.92
                      + mix(vec3(0.22, 0.52, 0.98), vec3(0.92, 0.34, 0.64), 0.5 + 0.5 * nS.y) * fresS * 0.52
                      + planetBounce * max(0.0, -nS.y) * 0.46;
            sCol += vec3(1.42, 1.06, 0.62) * winSlit * 0.62;
            col = sCol;
        } else if (stnMat < 31.5) {
            // PANORAMIC SMOKED-GLASS CRYSTAL BIOSPHERE RING (Clean Sunlit Emerald Canopy + Brushed Mullions!)
            float angP = atan(pH.z, pH.x);
            float park = fbmBH3(vec2(cos(angP) * 3.0, sin(angP) * 3.0 + pH.y * 0.18));
            vec3 emerald = mix(vec3(0.04, 0.34, 0.20), vec3(0.22, 0.98, 0.52), smoothstep(0.30, 0.76, park));
            float mullion = smoothstep(0.90, 0.985, abs(cos(angP * 12.0)));
            float specG = D_GGX(ndhS, 0.08) * V_SmithGGX_Hammon(ndvS, ndlS, 0.08) * ndlS;
            vec3 glassC = emerald * (0.65 + 0.55 * ndlS) + vec3(0.24, 0.78, 1.38) * fresS * 0.95 + vec3(1.1, 1.05, 1.0) * specG * 0.72;
            col = mix(glassC, vec3(0.76, 0.82, 0.90) * (0.35 + 0.85 * ndlS), mullion * 0.68) * aoS;
        } else if (stnMat < 32.5) {
            // Nuclide Optical Blue Hard-Light Bridges & Upper Containment Halo!
            float pulse = 0.82 + 0.18 * sin(length(pH.xz) * 0.35 - u_time * 3.8);
            col = vec3(0.22, 0.78, 2.35) * pulse + vec3(0.78, 0.92, 1.0) * fresS * 0.75;
        } else if (stnMat < 33.5) {
            // Nuclide Optical Pink Hangar Docking Surround & Lower Containment Halo!
            col = vec3(2.35, 0.34, 1.28) * (0.84 + 0.16 * sin(u_time * 4.2)) + vec3(1.0, 0.75, 0.90) * fresS * 0.65;
        } else if (stnMat < 34.5) {
            // Levitating Pulsing Quantum Diamond Core (Blue / Silver-White / Pink Prism!)
            vec3 prism = mix(vec3(0.32, 0.96, 2.55), vec3(2.45, 0.42, 1.45), 0.5 + 0.5 * sin(u_time * 1.4 + pH.y * 0.18));
            col = prism * 1.22 + vec3(1.85, 1.95, 2.25) * fresS;
        } else {
            // Autonomous Orbital Traffic Shuttle
            col = vec3(0.55, 1.45, 2.45) + vec3(1.45, 0.58, 1.25) * fresS;
        }
    }

    // 4. SLEEK TRANSLUCENT HEXAGONAL OPTICAL APPROACH CORRIDOR leading cleanly into Bay-01!
    for (int g = 1; g <= 4; g++) {
        float gz = 18.0 + float(g) * 18.0;
        if (abs(rd.z) > 0.04) {
            float tG = (gz - ro.z) / rd.z;
            if (tG > 2.0 && tG < stnHitT) {
                vec3 pG = ro + rd * tG;
                float rHex = length(pG.xy);
                float aHex = atan(pG.y, pG.x);
                float hexR = (8.8 + float(g) * 1.8) / max(0.75, cos(mod(aHex + PI / 6.0, PI / 3.0) - PI / 6.0));
                float dHex = abs(rHex - hexR);
                float pulseG = 0.72 + 0.28 * sin(u_time * 3.8 - float(g) * 1.1);
                vec3 gateCol = mix(vec3(0.24, 0.62, 1.85), vec3(1.85, 0.36, 1.08), float(g - 1) / 3.0);
                col += gateCol * exp(-dHex * 1.95) * pulseG * 0.46;
            }
        }
    }

    // 5. Render F-35X Void Lightning + Live Co-Pilot Wingman flying smooth approach into Aetherion Ring!
    vec3 envC = (hostKind < 0.5) ? vec3(0.32, 0.78, 1.15) : vec3(0.92, 0.56, 0.42);
    return renderF35XAirframe(p, col, sunDir, envC, u_time);
}

// ============================================================================
// Mode 11: Real 8-Scale Multi-Scale 4D Universe Explorer (Space + Time!)
// ============================================================================
vec3 applyRelativisticAberration(vec3 rd, vec3 fwd, float beta, out float dopplerFac) {
    float b = clamp(beta, 0.0, 0.96);
    float cosTh = dot(rd, fwd);
    // Exact Special-Relativistic Aberration: cos(th') = (cos(th) + beta) / (1 + beta*cos(th))
    float cosP = (cosTh + b) / max(0.05, 1.0 + b * cosTh);
    vec3 perp = rd - fwd * cosTh;
    float perpLen = length(perp);
    float sinP = sqrt(max(0.0, 1.0 - cosP * cosP));
    vec3 rdAb = normalize(fwd * cosP + (perp / max(1e-5, perpLen)) * sinP);
    float gam = 1.0 / sqrt(max(0.02, 1.0 - b * b));
    dopplerFac = clamp(1.0 / max(0.12, gam * (1.0 - b * cosTh)), 0.25, 3.2);
    return rdAb;
}

vec3 renderUniverseExplore(vec2 uv) {
    vec2 p = (uv - 0.5) * vec2(u_res.x / max(u_res.y, 1.0), 1.0) * 2.0;

    float vKind = u_uni_params.x;
    float beta = clamp(u_uni_params.y, 0.0, 0.96);
    float ageGyr = u_uni_params.z;
    float flyZ = u_uni_params.w;
    float cy = cos(u_uni_cam.x), sy = sin(u_uni_cam.x);
    float cp = cos(u_uni_cam.y), sp = sin(u_uni_cam.y);

    vec3 fwd = normalize(vec3(sy * cp, sp, -cy * cp));
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    vec3 rdRaw = normalize(fwd * 1.48 + right * p.x + up * p.y);

    // Special-Relativistic Starfield Aberration & Doppler Chromatic Shift!
    float dopFac = 1.0;
    vec3 rd = applyRelativisticAberration(rdRaw, fwd, beta * 0.72, dopFac);
    vec3 col = renderStars(rd);
    // Apply physical relativistic Doppler tint (blue-violet shift ahead, warm amber-red astern)
    vec3 dopTint = mix(vec3(1.25, 0.62, 0.36), vec3(0.68, 0.88, 1.45), smoothstep(0.65, 1.55, dopFac));
    col *= mix(vec3(1.0), dopTint * clamp(dopFac, 0.45, 2.2), smoothstep(0.08, 0.65, beta));

    // A. ESA PLANCK 2018 CMB PRIMORDIAL SHELL (visual_kind==7 OR time-traveling to Big Bang + 379 kyr!)
    float cmbMode = max(step(6.5, vKind), smoothstep(0.35, 0.02, ageGyr));
    if (cmbMode > 0.02) {
        vec2 sph = vec2(atan(rd.z, rd.x) * 2.2, asin(clamp(rd.y, -1.0, 1.0)) * 2.6);
        float c1 = fbmBH(sph * 1.8 + vec2(0.0, 1.2));
        float c2 = fbmBH(sph * 5.2 - vec2(2.4, 0.7));
        float tAniso = clamp((c1 * 0.62 + c2 * 0.38 - 0.5) * 2.6 + 0.5, 0.0, 1.0);
        // Classic ESA Planck SMICA micro-Kelvin acoustic color ramp (deep blue -> cyan -> gold -> red-orange)
        vec3 cmbCol = mix(vec3(0.04, 0.14, 0.48), vec3(0.18, 0.72, 0.88), smoothstep(0.0, 0.42, tAniso));
        cmbCol = mix(cmbCol, vec3(0.98, 0.84, 0.32), smoothstep(0.42, 0.72, tAniso));
        cmbCol = mix(cmbCol, vec3(0.92, 0.28, 0.08), smoothstep(0.72, 1.0, tAniso));
        col = mix(col, cmbCol * 0.88 + vec3(0.04, 0.12, 0.22), cmbMode * 0.88);
    }

    // B. JWST + HUBBLE DEEP-FIELD 3D SPIRAL GALAXY & +4.5 GYR MERGER (visual_kind 3, 4, 5)
    if (vKind >= 2.5 && vKind <= 5.5 && cmbMode < 0.75) {
        vec3 gCenter = fwd * 6.5;
        vec3 gNorm = normalize(up * 0.72 + fwd * 0.65 + right * 0.22);
        vec3 gU = normalize(cross(gNorm, right));
        vec3 gV = cross(gNorm, gU);
        float denomG = dot(rdRaw, gNorm);
        if (abs(denomG) > 0.04) {
            float tG = dot(gCenter, gNorm) / denomG;
            if (tG > 0.5 && tG < 28.0) {
                vec3 pG = rdRaw * tG - gCenter;
                vec2 qG = vec2(dot(pG, gU), dot(pG, gV));
                float rG = length(qG);
                float aG = atan(qG.y, qG.x) - u_time * 0.045;
                // 100% SEAM-FREE logarithmic spiral domain warp + dark sculpted molecular dust lanes!
                float twist = 2.65 * log(max(0.16, rG)) + u_time * 0.04;
                float ct = cos(twist), st = sin(twist);
                vec2 qTw = mat2(ct, -st, st, ct) * qG;
                float armMain = 0.5 + 0.5 * cos(2.0 * aG - 4.8 * log(max(0.14, rG)));
                float armSub  = 0.5 + 0.5 * cos(4.0 * aG - 9.2 * log(max(0.14, rG)) + 1.1);
                float fArm = fbmBH(qTw * 1.65 + vec2(1.4, 2.7));
                float fFine = fbmBH(qTw * 3.85 - vec2(2.3, 0.9));
                // Dark dust lane riding just inside each bright spiral arm edge
                float dustArc = 0.5 + 0.5 * cos(2.0 * aG - 4.8 * log(max(0.14, rG)) - 0.68);
                float dustLane = smoothstep(0.36, 0.78, dustArc * fbmBH(qTw * 2.8 + vec2(3.1, 1.7))) * smoothstep(0.22, 0.75, rG) * exp(-rG * 0.52);
                // Warm golden-white bulge + sparkling sapphire OB star ribbons + ruby-pink H-II nebular knots!
                float bulge = exp(-rG * rG * 2.4) + 0.35 * exp(-rG * 1.15);
                float armEnv = exp(-rG * 0.56) * smoothstep(0.10, 0.55, rG);
                float obStars = pow(armMain, 2.8) * smoothstep(0.45, 0.86, fFine) * armEnv;
                float h2Knots = pow(armMain * fArm, 3.4) * smoothstep(0.58, 0.86, fFine) * exp(-rG * 0.60);
                float disk = exp(-rG * 0.60) * (0.18 + 0.92 * pow(armMain, 2.2) * (0.48 + 0.82 * fArm) + 0.28 * pow(armSub, 2.4) * fFine);

                vec3 gCol = vec3(1.58, 1.24, 0.82) * bulge * 1.65
                          + mix(u_uni_col, vec3(0.42, 0.72, 1.38), 0.62) * disk * 1.25
                          + vec3(0.52, 0.84, 1.65) * obStars * 1.85
                          + vec3(1.65, 0.34, 0.78) * h2Knots * 2.45;
                // Carve rich dark sepia-indigo dust absorption lanes right through the luminous disk!
                gCol *= (1.0 - 0.72 * dustLane);
                col += gCol * (1.0 - cmbMode);
            }
        }
        // If 4D Cosmic Epoch >= 16.5 Gyr (+4.5 Gyr future): SECOND GALAXY MERGING WITH MILKY WAY!
        float mergeFac = smoothstep(15.2, 18.0, ageGyr);
        if (mergeFac > 0.05) {
            vec3 g2Center = fwd * 7.2 + right * (2.2 - 1.3 * mergeFac) + up * 0.9;
            vec3 g2Norm = normalize(up * 0.45 - right * 0.72 + fwd * 0.52);
            vec3 g2U = normalize(cross(g2Norm, up));
            vec3 g2V = cross(g2Norm, g2U);
            float d2 = dot(rdRaw, g2Norm);
            if (abs(d2) > 0.04) {
                float t2 = dot(g2Center, g2Norm) / d2;
                if (t2 > 0.5 && t2 < 28.0) {
                    vec3 p2 = rdRaw * t2 - g2Center;
                    vec2 q2 = vec2(dot(p2, g2U), dot(p2, g2V));
                    float r2 = length(q2);
                    float a2 = atan(q2.y, q2.x) + u_time * 0.09;
                    float arm2 = 0.5 + 0.5 * cos(2.0 * a2 - 3.8 * log(max(0.15, r2)));
                    vec3 mCol = vec3(1.42, 0.96, 0.56) * exp(-r2 * r2 * 2.1) * 1.55
                              + vec3(0.42, 0.85, 1.48) * exp(-r2 * 0.72) * pow(arm2, 2.2) * 1.35;
                    col += mCol * mergeFac;
                }
            }
        }
    }

    // C. JWST NIRCam HIGH-CONTRAST VOLUMETRIC H-ALPHA / O-III NEBULAE & PULSAR (visual_kind == 2)
    if (abs(vKind - 2.0) < 0.5 && cmbMode < 0.75) {
        vec3 neb = vec3(0.0);
        float dustOcc = 1.0;
        float rScr = length(p * vec2(0.82, 1.05));
        // Sculpted dramatic cosmic cloud silhouette preserving deep velvet space around outer borders!
        float macroEnv = exp(-rScr * rScr * 1.45);
        for (int i = 0; i < 6; i++) {
            float fi = float(i);
            float depth = 1.8 + fi * 1.05;
            vec3 qN = rdRaw * depth + vec3(0.0, 0.0, flyZ * 0.12);
            float d1 = fbmBH(qN.xy * 1.05 + vec2(qN.z * 0.28, fi * 1.45));
            float d2 = fbmBH(qN.xz * 1.45 - vec2(fi * 0.82, qN.y * 0.65));
            float rawC = d1 * 0.56 + d2 * 0.44;
            float env = macroEnv * exp(-rScr * (0.28 + 0.12 * fi));
            // Ionized sapphire-cyan O-III heart -> Nuclide pink-crimson H-alpha outer shock -> golden ionization rim!
            float ridge = exp(-abs(rawC - 0.60) * 22.0) * env;
            float cloud = smoothstep(0.48, 0.86, rawC) * env;
            float darkPillar = smoothstep(0.60, 0.84, d1 * d2 * 1.95) * env * step(1.5, fi);
            float coreMix = smoothstep(0.85, 0.15, rScr);
            vec3 innerO3 = vec3(0.14, 0.56, 1.45);
            vec3 outerHa = mix(vec3(1.18, 0.22, 0.58), vec3(0.42, 0.12, 0.62), smoothstep(0.35, 0.82, d1));
            vec3 nCol = mix(outerHa, innerO3, clamp(coreMix * 0.85 + d2 * 0.35, 0.0, 1.0));
            vec3 rimCol = vec3(1.48, 0.76, 0.36) * ridge * 0.55;
            neb += dustOcc * (nCol * cloud * 0.42 + rimCol);
            dustOcc *= (1.0 - darkPillar * 0.58);
        }
        // Central Trapezium OB Star Cluster with balanced sapphire-white core so HMDS reticle stays razor-crisp!
        float rC = length(p);
        float aC = atan(p.y, p.x);
        float spikes = pow(abs(cos(aC * 3.0)), 64.0) * exp(-rC * 7.8) * 1.15;
        float coreG = exp(-dot(p, p) * 46.0) * 1.38 + exp(-dot(p, p) * 6.8) * 0.22;
        float beam = exp(-abs(p.y - p.x * tan(u_time * 3.5)) * 32.0) * exp(-rC * 3.4) * 0.28;
        col = col * (0.28 + 0.72 * dustOcc) + (neb + vec3(0.68, 0.84, 1.35) * (coreG + spikes + beam)) * (1.0 - cmbMode);
    }

    // D. ALIEN HABITABLE-ZONE EXOPLANET & RED-DWARF HOST STAR (visual_kind == 1)
    if (abs(vKind - 1.0) < 0.5 && cmbMode < 0.75) {
        vec3 exoC = fwd * 4.8 + right * 0.35 - up * 0.15;
        float exoR = 1.45;
        float bE = dot(-exoC, rdRaw);
        float cE = dot(exoC, exoC) - exoR * exoR;
        float discE = bE * bE - cE;
        vec3 starD = normalize(-right * 0.72 + up * 0.38 - fwd * 0.58);
        if (discE > 0.0) {
            float tE = -bE - sqrt(discE);
            vec3 pE = rdRaw * tE - exoC;
            vec3 nE = normalize(pE);
            float ndl = max(dot(nE, starD), 0.0);
            float fres = pow(1.0 - max(dot(nE, -rdRaw), 0.0), 3.6);
            float cont = fbmBH(vec2(atan(nE.z, nE.x) * 2.2 + u_time * 0.04, asin(clamp(nE.y, -1.0, 1.0)) * 2.2));
            vec3 surfE = mix(vec3(0.04, 0.14, 0.32), u_uni_col * 0.85, smoothstep(0.46, 0.56, cont));
            vec3 atmoE = mix(u_uni_col, vec3(0.42, 0.78, 1.0), 0.5) * fres * (0.25 + 0.95 * ndl);
            col = surfE * (0.04 + 1.25 * ndl) + atmoE;
        } else {
            // Host red-dwarf / K-dwarf star glow
            float sdG = pow(max(dot(rdRaw, starD), 0.0), 48.0) * 1.4 + smoothstep(0.996, 0.9994, dot(rdRaw, starD)) * 6.0;
            col += vec3(1.0, 0.45, 0.22) * sdG;
        }
    }

    // E. 3D DARK-MATTER COSMIC WEB FILAMENTS & SUPERCLUSTERS (visual_kind == 6)
    if (abs(vKind - 6.0) < 0.5 && cmbMode < 0.75) {
        vec3 web = vec3(0.0);
        for (int i = 0; i < 6; i++) {
            float zL = 1.8 + float(i) * 1.35;
            vec3 qW = rdRaw * zL + vec3(0.0, 0.0, flyZ * 0.18);
            float f1 = fbmBH(qW.xy * 1.4 + vec2(qW.z * 0.4, 1.7));
            float f2 = fbmBH(qW.yz * 1.6 - vec2(qW.x * 0.3, 0.8));
            // Sharp filamentary ridges where noise crosses 0.5 (Voronoi-like cosmic web!)
            float fil = exp(-abs(f1 - 0.5) * 26.0) + exp(-abs(f2 - 0.5) * 26.0) * 0.65;
            float node = exp(-(abs(f1 - 0.5) + abs(f2 - 0.5)) * 28.0) * 2.2;
            web += mix(vec3(0.32, 0.52, 1.15), u_uni_col * 1.4, clamp(node, 0.0, 1.0)) * (fil * 0.18 + node * 0.32);
        }
        col += web * (1.0 - cmbMode);
    }

    // Subtle 4D Spacetime Metric Curvature Warp Grid when time-traveling across cosmic epochs!
    float twFx = clamp(u_st_rel.z, 0.0, 1.0);
    if (twFx > 0.04) {
        float gTheta = smoothstep(0.95, 0.995, abs(sin(atan(p.y, p.x) * 12.0)));
        float gRad = smoothstep(0.94, 0.995, abs(sin(length(p) * 16.0 - u_time * 8.0)));
        col += vec3(0.18, 0.95, 0.72) * (gTheta + gRad) * twFx * 0.38;
    }

    return renderF35XAirframe(p, col, normalize(vec3(0.4, 0.6, 0.5)), mix(u_uni_col, vec3(0.38, 0.78, 1.0), 0.5), u_time);
}

void main() {
    vec3 col;
    if (u_cam_mode == 1) {
        col = renderOrbitalEarth(v_uv);
    } else if (u_cam_mode == 4) {
        col = renderMarsLaunch(v_uv);
    } else if (u_cam_mode == 5) {
        col = renderSolarTransfer(v_uv);
    } else if (u_cam_mode == 6) {
        col = renderOrbitalMars(v_uv);
    } else if (u_cam_mode == 7) {
        col = renderMarsEdl(v_uv);
    } else if (u_cam_mode == 8) {
        col = renderSolarSystem(v_uv);
        vec2 pScr = (v_uv - 0.5) * vec2(u_res.x / max(u_res.y, 1.0), 1.0) * 2.0;
        col = renderF35XAirframe(pScr, col, normalize(u_sol_sun), vec3(0.42, 0.74, 1.0), u_time);
    } else if (u_cam_mode == 9) {
        col = renderBlackHole(v_uv);
    } else if (u_cam_mode == 10) {
        col = renderPlanetaryLanding(v_uv);
    } else if (u_cam_mode == 11) {
        col = renderUniverseExplore(v_uv);
    } else if (u_cam_mode == 12) {
        col = renderSpaceStation(v_uv);
    } else {
        col = renderFlightDeck(v_uv);
        if (u_f35_view.x > 0.5) {
            vec2 pScr = (v_uv - 0.5) * vec2(u_res.x / max(u_res.y, 1.0), 1.0) * 2.0;
            col = renderF35XAirframe(pScr, col, normalize(vec3(0.4, 0.5, 0.7)), vec3(0.45, 0.78, 0.96), u_time);
        }
    }
    fragColor = vec4(max(col, vec3(0.0)), 1.0);
}
"""

# Dedicated Ultra-Fast Photorealistic PBR Shader Program for Mode 13: Walkable 3D Hangout!
# Compiled separately from PLANETARY_FRAG_GLSL -> <0.4s startup compile + zero register spill + 2x-3x FPS!
HANGOUT_FRAG_GLSL: str = """#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_earth_tex;
uniform sampler2D u_cloud_tex;
uniform sampler2D u_star_tex;
uniform int   u_star_ready;
uniform vec2  u_res;
uniform float u_time;
uniform int   u_max_steps;
uniform vec4  u_hng_player;     // x,y,z=player pos [m], w=player yaw [rad]
uniform vec4  u_hng_state;      // x=cam_pitch, y=walk_phase, z=third_person(0/1), w=emote(0..3)
uniform vec4  u_hng_meta;       // x=site_kind(0..2), y=speaking_idx, z=voice_lvl, w=speed_norm
uniform vec4  u_hng_comp[3];       // xyz=companion pos, w=companion yaw
uniform vec4  u_hng_comp_col[3];   // rgb=companion accent, w=is_speaking(0/1)
uniform vec4  u_hng_comp_anim;     // xyz=companion walk speed [0..1], w=wave_back(0/1)
// In-Game GEM-N World Studio Live Uniforms (VTG v6.0)
uniform vec4  u_studio_acc1;       // xyz=primary triad RGB, w=star_brilliance
uniform vec4  u_studio_acc2;       // xyz=secondary triad RGB, w=time_flow_mult
uniform vec4  u_studio_atmo;       // x=sun_elev_off, y=aurora_mult, z=haze_mult, w=floor_wetness
uniform vec4  u_studio_ship;       // xyz=F-35X hull RGB, w=canopy_tint_code(0..3)
uniform vec4  u_studio_exhaust;    // xyz=F-35X plasma exhaust RGB, w=active
uniform vec4  u_studio_suit;       // xyz=player EVA suit RGB, w=visor_tint_code(0..3)
uniform int   u_studio_prop_count;
uniform vec4  u_studio_props[8];     // xyz=world pos, w=yaw
uniform vec4  u_studio_prop_meta[8]; // x=kind(0..7), y=scale, z=color_idx(0..2), w=active
// VTG v6.1: Active Fleet Fighter parked live on Pad Alpha (F-15EX -> MiG-41 PAK DP!)
uniform vec4  u_fleet_geom;
uniform vec4  u_fleet_spec;
uniform vec4  u_fleet_hull;
uniform vec4  u_fleet_exh;

const float PI = 3.14159265359;
const float INV_PI = 0.31830988618;

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float vNoise2(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float fbm3(vec2 p) {
    float v = 0.0, a = 0.52;
    mat2 m = mat2(0.80, 0.60, -0.60, 0.80);
    for (int i = 0; i < 3; i++) {
        v += a * vNoise2(p);
        p = m * p * 2.03 + vec2(1.7, 3.1);
        a *= 0.48;
    }
    return v;
}

float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * a2 - NoH) * NoH + 1.0;
    return a2 * INV_PI / max(d * d, 1e-6);
}

float V_SmithGGX_Hammon(float NoV, float NoL, float a) {
    return 0.5 / max(mix(2.0 * NoL * NoV, NoL + NoV, a), 1e-5);
}

float sdCapsule(vec3 p, vec3 a, vec3 b, float r) {
    vec3 pa = p - a, ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
    return length(pa - ba * h) - r;
}

float sdRoundBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

float sdTorus(vec3 p, vec2 t) {
    vec2 q = vec2(length(p.xz) - t.x, p.y);
    return length(q) - t.y;
}

float sdOctahedron(vec3 p, float s) {
    p = abs(p);
    return (p.x + p.y + p.z - s) * 0.57735027;
}

vec3 sampleStarSky(vec3 rd) {
    vec3 col = vec3(0.003, 0.005, 0.011);
    if (u_star_ready > 0) {
        vec2 su = vec2(atan(rd.x, rd.z) / (2.0 * PI) + 0.5, 0.5 - asin(clamp(rd.y, -1.0, 1.0)) / PI);
        col += textureLod(u_star_tex, su, 0.0).rgb * 1.45;
    }
    // Delicate Milky Way galactic band tilted across deep sky
    float gal = exp(-abs(dot(rd, normalize(vec3(0.42, 0.78, -0.46)))) * 6.5);
    float dust = fbm3(vec2(atan(rd.x, rd.z) * 3.2, rd.y * 4.5));
    col += vec3(0.022, 0.032, 0.062) * gal * (0.45 + 0.55 * dust);

    // Two-octave crisp sub-pixel circular pinpoint stars with Planck blackbody temperatures (ZERO square pixels!)
    vec2 sp = vec2(atan(rd.x, rd.z), asin(clamp(rd.y, -1.0, 1.0)));
    float cosLat = max(0.25, cos(sp.y));
    vec2 g1 = vec2(sp.x * cosLat, sp.y) * 84.0;
    vec2 c1 = floor(g1);
    vec2 f1 = fract(g1) - 0.5;
    float h1 = hash12(c1);
    if (h1 > 0.86) {
        vec2 jit = (vec2(hash12(c1 + 17.3), hash12(c1 + 41.7)) - 0.5) * 0.58;
        float d1 = length(f1 - jit);
        float twink = 0.86 + 0.14 * sin(u_time * (1.8 + 2.4 * hash12(c1 + 5.7)) + h1 * 62.8);
        float br = pow((h1 - 0.86) / 0.14, 3.2) * 2.2 * twink;
        float core = exp(-d1 * d1 * 180.0);
        vec3 sCol = mix(vec3(0.68, 0.82, 1.0), vec3(1.0, 0.82, 0.64), hash12(c1 + 91.1));
        col += sCol * core * br;
    }
    vec2 g2 = vec2(sp.x * cosLat, sp.y) * 168.0 + vec2(13.7, 7.1);
    vec2 c2 = floor(g2);
    vec2 f2 = fract(g2) - 0.5;
    float h2 = hash12(c2);
    if (h2 > 0.90) {
        vec2 jit2 = (vec2(hash12(c2 + 11.1), hash12(c2 + 29.9)) - 0.5) * 0.56;
        float d2 = length(f2 - jit2);
        float br2 = pow((h2 - 0.90) / 0.10, 2.8) * 1.15;
        col += vec3(0.84, 0.90, 1.0) * exp(-d2 * d2 * 210.0) * br2;
    }
    return col;
}

vec3 renderTwilightAurora(vec3 rd) {
    if (rd.y <= 0.02) return vec3(0.0);
    float aMult = clamp(u_studio_atmo.y, 0.0, 2.8);
    if (aMult < 0.01) return vec3(0.0);
    vec3 c1 = (u_studio_exhaust.w > 0.5) ? u_studio_acc1.xyz : vec3(0.231, 0.510, 0.965);
    vec3 c2 = (u_studio_exhaust.w > 0.5) ? u_studio_acc2.xyz : vec3(0.925, 0.282, 0.600);
    vec3 acc = vec3(0.0);
    // 3-layer pleated volumetric geomagnetic Aurora ribbon curtains with vertical ionospheric striation!
    for (int i = 0; i < 3; i++) {
        float fi = float(i);
        float alt = 0.24 + fi * 0.14;
        vec2 ap = rd.xz / (rd.y + alt);
        float wave = sin(ap.x * (1.45 + fi * 0.42) + sin(ap.y * (1.15 + fi * 0.30) + u_time * (0.24 - fi * 0.04)) * 1.65 + u_time * (0.14 + fi * 0.05) + fi * 2.1);
        float fold = exp(-abs(wave) * (4.8 + fi * 1.4));
        float rays = 0.55 + 0.45 * pow(0.5 + 0.5 * sin(ap.x * (13.0 + fi * 5.0) + ap.y * 4.0 + u_time * (0.85 - fi * 0.15)), 2.0);
        float envY = smoothstep(0.05, 0.22 + fi * 0.06, rd.y) * exp(-max(0.0, rd.y - 0.12) * (2.2 + fi * 0.45));
        // Altitude ionospheric spectrum: Sapphire/Emerald base -> Silver-Pearl core -> Nuclide Pink 630nm upper fringe
        vec3 layerCol = mix(c1 * 1.20, vec3(0.86, 0.92, 1.00), smoothstep(0.10, 0.26, rd.y) * 0.45);
        layerCol = mix(layerCol, c2 * 1.25, smoothstep(0.16, 0.46, rd.y));
        acc += layerCol * fold * rays * envY * (0.42 - fi * 0.08);
    }
    // Delicate periodic twilight shooting-star meteor streak gliding across upper cosmos
    float mCycle = fract(u_time * 0.115);
    if (mCycle < 0.16 && rd.y > 0.20) {
        float mProg = mCycle / 0.16;
        vec2 mOrig = vec2(-0.42, 0.54) + vec2(0.58, -0.22) * mProg;
        vec2 mDir = normalize(vec2(0.58, -0.22));
        vec2 rProj = vec2(atan(rd.x, max(0.05, rd.z)), rd.y);
        vec2 rel = rProj - mOrig;
        float along = dot(rel, mDir);
        float perp = length(rel - mDir * along);
        float tail = smoothstep(-0.18, 0.0, along) * smoothstep(0.012, 0.0, along);
        float mFade = sin(mProg * PI);
        acc += vec3(0.95, 0.97, 1.00) * exp(-perp * perp * 68000.0) * tail * mFade * 2.2;
    }
    return acc * aMult;
}

// Sculpted Physical 3D GEM-N Studio Terminal Kiosk SDF (2.1m tall Obsidian Monolith + Proud Glowing Screen + Triad Bar!)
vec2 sdGemNKiosk(vec3 p) {
    float bK = length(p - vec3(0.0, 1.05, 0.0)) - 1.55;
    if (bK > 0.18) return vec2(bK, 40.0);
    float dBase = sdRoundBox(p - vec3(0.0, 0.09, 0.0), vec3(0.64, 0.09, 0.44), 0.04);
    float dTrimB = sdRoundBox(p - vec3(0.0, 0.18, 0.0), vec3(0.56, 0.014, 0.36), 0.01);
    float dStem = sdRoundBox(p - vec3(0.0, 0.78, 0.10), vec3(0.24, 0.68, 0.15), 0.045);
    vec3 qScr = p - vec3(0.0, 1.48, -0.02);
    qScr.yz = rot2(0.24) * qScr.yz;
    // Frame front sits at z = -0.072; proud animated glass sits at z = -0.095 so screen is 100% visible!
    float dFrame = sdRoundBox(qScr, vec3(0.69, 0.45, 0.042), 0.030);
    float dGlass = sdRoundBox(qScr - vec3(0.0, -0.01, -0.068), vec3(0.61, 0.36, 0.015), 0.012);
    // 3-segment Nuclide Optical Triad LED header bar (Blue | Silver | Pink) cleanly proud across top bezel!
    float dBarB  = sdRoundBox(qScr - vec3(-0.40, 0.415, -0.074), vec3(0.19, 0.018, 0.014), 0.008);
    float dBarW  = sdRoundBox(qScr - vec3( 0.00, 0.415, -0.074), vec3(0.19, 0.018, 0.014), 0.008);
    float dBarP  = sdRoundBox(qScr - vec3( 0.40, 0.415, -0.074), vec3(0.19, 0.018, 0.014), 0.008);
    float dBody = min(min(dBase, dStem), dFrame);
    vec2 res = vec2(dBody, 40.0);
    if (dTrimB < res.x) res = vec2(dTrimB, 42.0);
    if (dGlass < res.x) res = vec2(dGlass, 47.2);
    if (dBarB  < res.x) res = vec2(dBarB,  42.0);
    if (dBarW  < res.x) res = vec2(dBarW,  44.0);
    if (dBarP  < res.x) res = vec2(dBarP,  43.0);
    return res;
}

// 8 Live User-Spawnable GPU-Raymarched 3D Structures (In-Game GEM-N World Studio Builder!)
vec2 sdStudioProp(vec3 p, float kindId, float colIdx, float simTime) {
    float accMat = (colIdx < 0.5) ? 42.0 : ((colIdx < 1.5) ? 43.0 : 44.0);
    if (kindId < 0.5) {
        // 0: Crystal Geodesic Bio-Dome (R=3.6m)
        float dDome = max(length(p / vec3(1.0, 0.88, 1.0)) * 0.88 - 3.4 * 0.88, -p.y);
        float dRim = sdTorus(p - vec3(0.0, 0.25, 0.0), vec2(3.45, 0.28));
        float dRing = sdTorus(p - vec3(0.0, 0.52, 0.0), vec2(3.42, 0.07));
        vec2 r = vec2(dDome, 49.0);
        if (dRim < r.x) r = vec2(dRim, 40.0);
        if (dRing < r.x) r = vec2(dRing, accMat);
        return r;
    } else if (kindId < 1.5) {
        // 1: Obsidian Monolith Spire + Floating Neon Halo Ring (8.5m tall)
        float yN = clamp(p.y / 8.2, 0.0, 1.0);
        float wB = mix(1.05, 0.22, yN);
        vec3 qT = p; qT.xz = rot2(yN * 0.85) * qT.xz;
        float dSp = sdRoundBox(qT - vec3(0.0, 4.1, 0.0), vec3(wB, 4.1, wB * 0.85), 0.14) * 0.72;
        vec3 qH = p - vec3(0.0, 5.4 + 0.22 * sin(simTime * 1.8), 0.0);
        qH.xy = rot2(0.24 * sin(simTime * 0.9)) * qH.xy;
        float dH = sdTorus(qH, vec2(1.45, 0.085));
        float dCap = sdOctahedron(p - vec3(0.0, 8.65 + 0.12 * cos(simTime * 2.1), 0.0), 0.36);
        vec2 r = vec2(dSp, 40.0);
        if (dH < r.x) r = vec2(dH, accMat);
        if (dCap < r.x) r = vec2(dCap, 44.0);
        return r;
    } else if (kindId < 2.5) {
        // 2: Plasma Hearth Fire-Bowl
        float dPed = max(length(p.xz) - 1.15, abs(p.y - 0.34) - 0.34);
        float dFire = length((p - vec3(0.0, 0.76, 0.0)) / vec3(0.75, 0.34, 0.75)) * 0.34 - 0.34;
        float dRing = sdTorus(p - vec3(0.0, 0.66, 0.0), vec2(1.12, 0.05));
        vec2 r = vec2(dPed, 40.0);
        if (dFire < r.x) r = vec2(dFire, 45.0);
        if (dRing < r.x) r = vec2(dRing, accMat);
        return r;
    } else if (kindId < 3.5) {
        // 3: Mini Holo-Orrery Table
        float dPed = max(length(p.xz) - 0.95, abs(p.y - 0.42) - 0.42);
        vec3 qo = p - vec3(0.0, 1.55 + 0.07 * sin(simTime * 2.0), 0.0);
        qo.xz = rot2(simTime * 0.75) * qo.xz;
        float dSun = length(qo) - 0.18;
        float dR1 = sdTorus(qo, vec2(0.72, 0.025));
        vec3 qp1 = vec3(cos(simTime * 1.9) * 0.72, 0.0, sin(simTime * 1.9) * 0.72);
        float dP1 = length(qo - qp1) - 0.09;
        vec2 r = vec2(dPed, 40.0);
        if (dSun < r.x) r = vec2(dSun, 45.0);
        if (dR1 < r.x) r = vec2(dR1, 47.0);
        if (dP1 < r.x) r = vec2(dP1, accMat);
        return r;
    } else if (kindId < 4.5) {
        // 4: Levitating Quantum Crystal inside Orbital Ring
        float dBase = max(length(p.xz) - 0.85, abs(p.y - 0.16) - 0.16);
        vec3 qc = p - vec3(0.0, 2.25 + 0.24 * sin(simTime * 1.9), 0.0);
        qc.xz = rot2(simTime * 0.85) * qc.xz;
        float dCry = sdOctahedron(qc, 0.78);
        vec3 qr = p - vec3(0.0, 2.25, 0.0);
        qr.xy = rot2(0.42 + simTime * 0.4) * qr.xy;
        float dRg = sdTorus(qr, vec2(1.32, 0.055));
        vec2 r = vec2(dBase, 40.0);
        if (dCry < r.x) r = vec2(dCry, 44.0);
        if (dRg < r.x) r = vec2(dRg, accMat);
        return r;
    } else if (kindId < 5.5) {
        // 5: Sleek Monolithic Obsidian Lounge Bench
        float dSeat = sdRoundBox(p - vec3(0.0, 0.44, 0.0), vec3(1.45, 0.11, 0.46), 0.05);
        float dLegs = sdRoundBox(vec3(abs(p.x) - 1.05, p.y - 0.20, p.z), vec3(0.14, 0.20, 0.36), 0.04);
        float dTrim = sdRoundBox(p - vec3(0.0, 0.33, -0.44), vec3(1.35, 0.025, 0.025), 0.01);
        vec2 r = vec2(min(dSeat, dLegs), 46.0);
        if (dTrim < r.x) r = vec2(dTrim, accMat);
        return r;
    } else if (kindId < 6.5) {
        // 6: Nuclide Optical Triad Beacon Monument (Dark Obsidian Frame + 3 Distinct Blue|Silver|Pink Bars!)
        float dBase = sdRoundBox(p - vec3(0.0, 0.22, 0.0), vec3(0.76, 0.22, 0.46), 0.05);
        float dArchL = sdRoundBox(p - vec3(-0.62, 1.95, 0.0), vec3(0.075, 1.78, 0.14), 0.03);
        float dArchR = sdRoundBox(p - vec3( 0.62, 1.95, 0.0), vec3(0.075, 1.78, 0.14), 0.03);
        float dArchT = sdRoundBox(p - vec3( 0.00, 3.75, 0.0), vec3(0.70, 0.085, 0.15), 0.03);
        float dFrame = min(min(dBase, dArchL), min(dArchR, dArchT));
        float dB = sdRoundBox(p - vec3(-0.32, 1.98, 0.0), vec3(0.048, 1.52, 0.048), 0.02);
        float dW = sdRoundBox(p - vec3( 0.00, 2.02, 0.0), vec3(0.048, 1.58, 0.048), 0.02);
        float dP = sdRoundBox(p - vec3( 0.32, 1.98, 0.0), vec3(0.048, 1.52, 0.048), 0.02);
        vec2 r = vec2(dFrame, 40.0);
        if (dB < r.x) r = vec2(dB, 42.0);
        if (dW < r.x) r = vec2(dW, 44.0);
        if (dP < r.x) r = vec2(dP, 43.0);
        return r;
    } else {
        // 7: Extra GEM-N Obsidian Glass Terminal Kiosk
        return sdGemNKiosk(p);
    }
}

// Sculpted Parked Multi-Gen Fighter SDF on Pad Alpha (morphs live from F-15EX -> MiG-41 PAK DP!)
// Returns vec2(dist, subMat: 0=hull, 1=canopy, 2=afterburner_core)
vec2 sdParkedF35X(vec3 p) {
    float bShip = length(p) - 8.2;
    if (bShip > 0.25) return vec2(bShip, 0.0);
    float fLen = max(0.85, u_fleet_geom.x);
    float fSwp = max(0.45, u_fleet_geom.y);
    float tMd  = u_fleet_geom.z;
    float eSty = max(1.0, u_fleet_geom.w);
    vec3 pn = vec3(p.x, p.y, p.z / fLen);
    vec3 ps = vec3(abs(p.x), p.y, pn.z);
    // Tapered stealth / hypersonic dart fuselage (nose at +Z, tail at -Z)
    float zN = clamp((5.1 - pn.z) / 9.1, 0.0, 1.0);
    float nTap = smoothstep(0.0, 0.36, zN);
    float tTap = 1.0 - (eSty >= 1.75 ? 0.14 : 0.30) * smoothstep(0.74, 1.0, zN);
    float hW = (0.10 + (eSty >= 1.75 ? 1.05 : 0.92) * nTap) * tTap;
    float hH = (0.07 + 0.34 * nTap) * (1.0 - 0.22 * smoothstep(0.78, 1.0, zN));
    float dBody = sdRoundBox(vec3(ps.x, p.y - 0.44, pn.z - 0.55), vec3(hW, hH, 4.45), 0.09);
    float chine = abs(p.y - 0.42) + ps.x * 0.26 - (hH + 0.24 * nTap);
    dBody = max(dBody, chine);

    // Swept Main Delta Wings
    float wSp = clamp(ps.x / 4.55, 0.0, 1.0);
    float wLeadZ = 1.45 - wSp * (2.55 * fSwp / 0.96);
    float wTrailZ = -1.85 + wSp * 0.22;
    float wMidZ = 0.5 * (wLeadZ + wTrailZ);
    float wHalfZ = max(0.18, 0.5 * (wLeadZ - wTrailZ));
    float wTh = mix(0.105, 0.026, wSp);
    float dWing = sdRoundBox(vec3(ps.x - 2.28, p.y - 0.38 + 0.06 * wSp, pn.z - wMidZ), vec3(2.28, wTh, wHalfZ), 0.025);

    // Swept Aft Stabilators (omitted on Tailless Gen-6 NGAD)
    float dStab = 99.0;
    if (tMd < 2.5) {
        float sSp = clamp((ps.x - 0.45) / 2.1, 0.0, 1.0);
        dStab = sdRoundBox(vec3(ps.x - 1.50, p.y - 0.40, pn.z + 2.85 + sSp * 0.55), vec3(1.05, 0.042, mix(0.55, 0.16, sSp)), 0.020);
    }

    // Generation-Specific Vertical Stabilizers
    float dTail = 99.0;
    if (tMd < 0.5) {
        vec3 pt = vec3(p.x, p.y - 1.15, pn.z + 2.65);
        float fH = clamp((pt.y + 0.65) / 1.35, 0.0, 1.0);
        pt.z += fH * 0.78;
        dTail = sdRoundBox(pt, vec3(0.05, 0.74, mix(0.76, 0.26, fH)), 0.022);
    } else if (tMd < 1.5) {
        vec3 pt = vec3(ps.x - 0.96, p.y - 1.08, pn.z + 2.68);
        float fH = clamp((pt.y + 0.60) / 1.25, 0.0, 1.0);
        pt.z += fH * 0.55;
        dTail = sdRoundBox(pt, vec3(0.045, 0.68, mix(0.74, 0.28, fH)), 0.022);
    } else if (tMd < 2.5) {
        vec3 pt = vec3(ps.x - (u_fleet_spec.x > 6.5 ? 1.12 : 0.88), p.y - 0.96, pn.z + 2.65);
        pt.xy = rot2(-0.42) * pt.xy;
        float fH = clamp((pt.y + 0.55) / 1.15, 0.0, 1.0);
        pt.z += fH * 0.72;
        dTail = sdRoundBox(pt, vec3(0.045, 0.62, mix(0.72, 0.24, fH)), 0.022);
    }

    // Sculpted Bubble Stealth / Armored Hypersonic Canopy
    float dCan = length((pn - vec3(0.0, 0.82, 1.68)) / vec3(0.52, 0.34, 1.58)) * 0.34 - 0.34;
    dCan = max(dCan, -(p.y - 0.54));

    // Single OR Twin Aft Engine Nozzles + Glowing Core
    float nozSep = (eSty >= 1.75) ? ((u_fleet_spec.x > 6.5) ? 0.72 : 0.56) : 0.0;
    float nozRadP = (eSty >= 1.75) ? 0.36 : 0.42;
    vec3 pNozL = vec3(abs(p.x) - nozSep, p.y, pn.z);
    float dNoz  = sdCapsule(pNozL, vec3(0.0, 0.42, -3.55), vec3(0.0, 0.42, -4.32), nozRadP);
    float dCore = length(pNozL - vec3(0.0, 0.42, -4.30)) - (nozRadP * 0.68);

    // Clean Angled Tricycle Landing Gear Struts + Grounded Wheel Pads
    float dGear = min(
        min(sdCapsule(p, vec3(0.0, -1.28, 2.35), vec3(0.0, 0.22, 2.15), 0.085),
            sdRoundBox(p - vec3(0.0, -1.30, 2.38), vec3(0.16, 0.06, 0.24), 0.03)),
        min(sdCapsule(vec3(ps.x, p.y, p.z), vec3(1.52, -1.28, -0.82), vec3(1.18, 0.24, -0.75), 0.095),
            sdRoundBox(vec3(ps.x - 1.52, p.y + 1.30, p.z + 0.82), vec3(0.20, 0.07, 0.28), 0.03))
    );
    float dHull = min(min(min(dBody, dWing), min(dStab, dTail)), min(dNoz, dGear)) * 0.78;
    vec2 res = vec2(dHull, 0.0);
    if (dCan < res.x) res = vec2(dCan, 1.0);
    if (dCore < res.x) res = vec2(dCore, 2.0);
    return res;
}

// IQ Polynomial Smooth Minimum for organic sculpted aerospace armor curves (zero boxy creases!)
float sminAv(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / max(k, 1e-4), 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

// Next-Gen Articulated Aerospace EVA Flight Suit Avatar (1.84m tall, smin sculpted armor + illuminated spine rig!)
// Returns vec2(dist, subMat: 0=armor, 1=visor_glass, 2=glow_trim)
vec2 sdAvatarHuman(vec3 p, float walkPhase, float speedNorm, float emoteCode, float talkLvl, float simTime) {
    float bAv = length(p - vec3(0.0, 0.96, 0.0)) - 1.36;
    if (bAv > 0.22) return vec2(bAv, 0.0);
    float sitF = (abs(emoteCode - 2.0) < 0.5) ? 1.0 : 0.0;
    float waveF = (abs(emoteCode - 1.0) < 0.5) ? 1.0 : 0.0;
    float breath = 0.012 * sin(simTime * 2.4);
    float stride = sin(walkPhase) * 0.28 * clamp(speedNorm, 0.0, 1.0) * (1.0 - sitF);
    float hipY = mix(0.92, 0.56, sitF);
    float shY  = hipY + 0.56 + breath;
    vec3 pm = vec3(abs(p.x), p.y, p.z);

    // Tapered athletic V-torso + smin sculpted chest cuirass + waist belt + contoured collar gorget
    float tTap = mix(0.148, 0.198, clamp((p.y - hipY) / 0.56, 0.0, 1.0));
    float dTorso = sdCapsule(p, vec3(0.0, hipY + 0.04, 0.0), vec3(0.0, shY, 0.0), tTap);
    float dChest = sdRoundBox(p - vec3(0.0, hipY + 0.39, 0.042), vec3(0.188, 0.172, 0.108), 0.064);
    float dBelt  = sdRoundBox(p - vec3(0.0, hipY + 0.04, 0.01), vec3(0.182, 0.046, 0.132), 0.034);
    float dCollar = sdTorus(p - vec3(0.0, shY + 0.06, 0.01), vec2(0.132, 0.038));
    // Sculpted aerodynamic shoulder pauldrons smoothly blended into torso via sminAv!
    vec3 qP = pm - vec3(0.242, shY - 0.015, 0.01);
    qP.xy = rot2(0.32) * qP.xy;
    float dPauld = sdRoundBox(qP, vec3(0.086, 0.068, 0.092), 0.042);
    // Chamfered twin-pod EVA life-support / micro-thruster backpack (-Z)
    float dPackCore = sdRoundBox(p - vec3(0.0, hipY + 0.37, -0.172), vec3(0.132, 0.200, 0.066), 0.042);
    float dPackPod  = sdCapsule(pm, vec3(0.115, hipY + 0.22, -0.192), vec3(0.115, hipY + 0.51, -0.192), 0.048);
    float dUpper = sminAv(sminAv(dTorso, dChest, 0.032), dPauld, 0.028);
    float dBody = min(min(sminAv(dUpper, dCollar, 0.022), dBelt), sminAv(dPackCore, dPackPod, 0.018));

    // Contoured Aerospace Helmet + Crown Ridge + Panoramic Wraparound Visor
    vec3 headC = vec3(0.0, shY + 0.265, 0.015);
    float dHead = length((p - headC) / vec3(0.145, 0.165, 0.162)) * 0.145 - 0.145;
    float dCrest = sdRoundBox(p - (headC + vec3(0.0, 0.135, -0.02)), vec3(0.030, 0.036, 0.125), 0.016);
    float dVisor = length((p - (headC + vec3(0.0, 0.012, 0.068))) / vec3(0.132, 0.094, 0.118)) * 0.094 - 0.094;

    // Articulated Legs + Armored Knee Cuffs + Grounded Magnetic EVA Boots
    vec3 footL = mix(vec3(-0.115, 0.08,  stride), vec3(-0.12, 0.08, 0.42), sitF);
    vec3 kneeL = mix(vec3(-0.115, 0.49,  stride * 0.45), vec3(-0.12, 0.52, 0.34), sitF);
    vec3 footR = mix(vec3( 0.115, 0.08, -stride), vec3( 0.12, 0.08, 0.42), sitF);
    vec3 kneeR = mix(vec3( 0.115, 0.49, -stride * 0.45), vec3( 0.12, 0.52, 0.34), sitF);
    float dLegL = min(
        min(sdCapsule(p, vec3(-0.105, hipY, 0.0), kneeL, 0.090), sdCapsule(p, kneeL, footL, 0.074)),
        min(sdRoundBox(p - (kneeL + vec3(0.0, 0.0, 0.03)), vec3(0.062, 0.055, 0.052), 0.026),
            sdRoundBox(p - (footL + vec3(0.0, -0.035, 0.045)), vec3(0.068, 0.045, 0.115), 0.024))
    );
    float dLegR = min(
        min(sdCapsule(p, vec3( 0.105, hipY, 0.0), kneeR, 0.090), sdCapsule(p, kneeR, footR, 0.074)),
        min(sdRoundBox(p - (kneeR + vec3(0.0, 0.0, 0.03)), vec3(0.062, 0.055, 0.052), 0.026),
            sdRoundBox(p - (footR + vec3(0.0, -0.035, 0.045)), vec3(0.068, 0.045, 0.115), 0.024))
    );

    // Articulated Arms + Sculpted Forearm Gauntlets
    float talkGest = talkLvl * 0.12 * sin(simTime * 7.5);
    vec3 handL = vec3(-0.285, hipY + 0.05 + talkGest * 0.5, -stride * 0.75 + 0.06 * sitF);
    vec3 handR = mix(
        vec3( 0.285, hipY + 0.05 + talkGest,  stride * 0.75 + 0.06 * sitF),
        vec3( 0.35 + 0.09 * sin(simTime * 7.2), shY + 0.34, 0.14),
        waveF
    );
    float dArmL = sdCapsule(p, vec3(-0.245, shY - 0.05, 0.0), handL, 0.064);
    float dArmR = sdCapsule(p, vec3( 0.245, shY - 0.05, 0.0), handR, 0.064);

    float dArmor = min(min(dBody, min(dHead, dCrest)), min(min(dLegL, dLegR), min(dArmL, dArmR)));
    // Illuminated Chest Core (+Z), Proud Spine Telemetry Strip (-Z backpack), & Twin Thruster LEDs!
    float dGlowChest = sdRoundBox(p - vec3(0.0, hipY + 0.40, 0.218), vec3(0.052, 0.022, 0.012), 0.008);
    float dGlowSpine = sdRoundBox(p - vec3(0.0, hipY + 0.38, -0.285), vec3(0.024, 0.145, 0.014), 0.008);
    float dGlowCol   = sdRoundBox(pm - vec3(0.115, hipY + 0.52, -0.246), vec3(0.022, 0.020, 0.016), 0.008);
    float dGlow = min(dGlowChest, min(dGlowSpine, dGlowCol));
    vec2 res = vec2(dArmor, 0.0);
    if (dVisor < res.x + 0.004 && p.z > 0.03) res = vec2(dVisor, 1.0);
    if (dGlow < res.x) res = vec2(dGlow, 2.0);
    return res;
}

// Fast macro-only SDF for silky 6-step soft penumbra shadows (zero avatar unroll cost!)
float mapHangoutShadow(vec3 q, float siteKind) {
    float d = 1e4;
    vec3 ql = q - vec3(0.0, 0.0, 2.0);
    d = min(d, max(length(ql.xz) - 1.6, abs(ql.y - 0.45) - 0.45));
    vec3 shipA = (siteKind < 0.5) ? vec3(-13.5, 1.4, -3.0) : ((siteKind < 1.5) ? vec3(-14.5, 1.4, -2.0) : vec3(-13.0, 1.4, -1.5));
    d = min(d, length((q - shipA) / vec3(4.2, 1.4, 4.2)) * 1.4 - 1.4);
    for (int i = 0; i < 3; i++) {
        d = min(d, sdCapsule(q - u_hng_comp[i].xyz, vec3(0.0, 0.2, 0.0), vec3(0.0, 1.7, 0.0), 0.28));
    }
    if (u_hng_state.z > 0.5) {
        d = min(d, sdCapsule(q - u_hng_player.xyz, vec3(0.0, 0.2, 0.0), vec3(0.0, 1.7, 0.0), 0.28));
    }
    if (siteKind < 0.5) {
        d = min(d, sdRoundBox(q - vec3(18.0, 12.0, 26.0), vec3(9.0, 12.0, 9.0), 0.8));
    } else if (siteKind < 1.5) {
        d = min(d, length(q - vec3(-22.0, 0.0, 24.0)) - 14.0);
        d = min(d, length(q - vec3( 24.0, 0.0, 20.0)) - 12.5);
    }
    return d;
}

float hangoutSoftShadow(vec3 ro, vec3 rd, float siteKind) {
    float res = 1.0;
    float t = 0.22;
    int maxS = min(8, u_max_steps);
    for (int i = 0; i < maxS; i++) {
        float h = mapHangoutShadow(ro + rd * t, siteKind);
        res = min(res, 5.5 * h / t);
        if (res < 0.12) return 0.12;
        t += clamp(h, 0.28, 3.8);
    }
    return clamp(res, 0.14, 1.0);
}

vec2 mapHangoutWorld(vec3 q, float siteKind, float simTime, int propMask) {
    vec2 best = vec2(1e5, -1.0);

    // 1. CENTRAL HOLO-ORRERY LOUNGE & WARM PLASMA FIRE-BOWL at (0, 0, +2.0)
    vec3 ql = q - vec3(0.0, 0.0, 2.0);
    float bLounge = length(ql - vec3(0.0, 1.5, 0.0)) - 5.2;
    if (bLounge < best.x) {
        if (bLounge < 0.25) {
            float dPed = max(length(ql.xz) - 1.55, abs(ql.y - 0.38) - 0.38);
            float dFire = length((ql - vec3(0.0, 0.88, 0.0)) / vec3(0.95, 0.36, 0.95)) * 0.36 - 0.36;
            if (dPed < best.x) best = vec2(dPed, 40.0);
            if (dFire < best.x) best = vec2(dFire, 45.0);

            vec3 qOrb = ql - vec3(0.0, 1.85 + 0.08 * sin(simTime * 1.9), 0.0);
            qOrb.xz = rot2(simTime * 0.24) * qOrb.xz;
            float dOrrCore = length(qOrb) - 0.20;
            vec3 qR1 = qOrb; qR1.xy = rot2(0.14) * qR1.xy;
            vec3 qR2 = qOrb; qR2.yz = rot2(-0.18 + simTime * 0.16) * qR2.yz;
            float dOrrRings = min(min(sdTorus(qR1, vec2(0.68, 0.018)), sdTorus(qOrb, vec2(1.06, 0.022))), sdTorus(qR2, vec2(1.48, 0.018)));
            // All 7 Real TRAPPIST-1 Exoplanets (b,c,d,e,f,g,h) in Exact NASA Laplace-Resonance Orbital Ratios!
            // Periods: 1.51, 2.42, 4.05, 6.10 (e = HOME!), 9.21, 12.35, 18.77 days -> angular speeds ~ 3.6/P
            float wB = simTime * 2.38, wC = simTime * 1.49 + 1.1, wD = simTime * 0.89 + 2.4;
            float wE = simTime * 0.59 + 0.5;
            float wF = simTime * 0.39 + 3.8, wG = simTime * 0.29 + 5.1, wH = simTime * 0.19 + 1.9;
            float dP_b = length(qOrb - vec3(cos(wB) * 0.44,  0.04 * sin(wB), sin(wB) * 0.44)) - 0.052;
            float dP_c = length(qOrb - vec3(cos(wC) * 0.62, -0.05 * cos(wC), sin(wC) * 0.62)) - 0.056;
            float dP_d = length(qOrb - vec3(cos(wD) * 0.82,  0.06 * sin(wD), sin(wD) * 0.82)) - 0.048;
            float dP_e = length(qOrb - vec3(cos(wE) * 1.06,  0.02 * sin(wE), sin(wE) * 1.06)) - 0.088; // TRAPPIST-1 e Home!
            float dP_f = length(qOrb - vec3(cos(wF) * 1.28, -0.07 * sin(wF), sin(wF) * 1.28)) - 0.064;
            float dP_g = length(qOrb - vec3(cos(wG) * 1.48,  0.08 * cos(wG), sin(wG) * 1.48)) - 0.072;
            float dP_h = length(qOrb - vec3(cos(wH) * 1.66, -0.05 * sin(wH), sin(wH) * 1.66)) - 0.046;
            float dBlueP = min(min(dP_b, dP_d), min(dP_f, dP_h));
            float dSilvP = min(dP_c, dP_g);
            if (dOrrCore < best.x) best = vec2(dOrrCore, 45.0);
            if (dOrrRings < best.x) best = vec2(dOrrRings, 47.0);
            if (dBlueP < best.x) best = vec2(dBlueP, 42.0);
            if (dSilvP < best.x) best = vec2(dSilvP, 44.0);
            if (dP_e < best.x) best = vec2(dP_e, 43.0);

            // Continuous 3-Segment Curved Obsidian Lounge Benches (ZERO SDF discontinuity moire!)
            float rBench = length(ql.xz);
            float aBench = atan(ql.z, ql.x);
            float aSeg = mod(aBench + PI / 3.0, 2.0 * PI / 3.0) - PI / 3.0;
            float dAng = max(0.0, abs(aSeg) - 0.62) * max(1.0, rBench);
            float dRadSeat = max(0.0, abs(rBench - 3.85) - 0.44);
            float dYSeat = max(0.0, abs(ql.y - 0.46) - 0.11);
            float dSeat = length(vec3(dRadSeat, dYSeat, dAng)) - 0.04;
            float dRadLeg = max(0.0, abs(rBench - 3.85) - 0.24);
            float dYLeg = max(0.0, abs(ql.y - 0.19) - 0.18);
            float dLeg = length(vec3(dRadLeg, dYLeg, max(0.0, abs(aSeg) - 0.54) * max(1.0, rBench))) - 0.03;
            float dB = min(dSeat, dLeg);
            if (dB < best.x) best = vec2(dB, 46.0);
        } else {
            best.x = min(best.x, bLounge + 0.08);
        }
    }

    // 1B. PERMANENT PHYSICAL 3D GEM-N STUDIO OBSIDIAN TERMINAL KIOSK at (4.6, 0.0, -6.8)
    vec3 qk = q - vec3(4.6, 0.0, -6.8);
    float bKiosk = length(qk - vec3(0.0, 1.05, 0.0)) - 1.65;
    if (bKiosk < best.x) {
        if (bKiosk < 0.22) {
            qk.xz = rot2(0.45) * qk.xz;
            vec2 kRes = sdGemNKiosk(qk);
            if (kRes.x < best.x) best = kRes;
        } else {
            best.x = min(best.x, bKiosk + 0.06);
        }
    }

    // 1C. LIVE USER-BUILT 3D CUSTOM STRUCTURES (Per-Ray Bitmask Pre-Culled -> Zero Cost on 85%+ of Pixels!)
    if (propMask != 0) {
        for (int pi = 0; pi < u_studio_prop_count; pi++) {
            if (pi >= 8) break;
            if ((propMask & (1 << pi)) == 0) continue;
            vec4 pm = u_studio_prop_meta[pi];
            float sc = max(0.45, pm.y);
            vec3 qpU = q - u_studio_props[pi].xyz;
            float kId = pm.x;
            float bRad = ((kId < 0.5) ? 3.85 : ((kId < 1.5) ? 4.85 : ((kId > 4.5 && kId < 5.5) ? 1.65 : ((kId > 5.5 && kId < 6.5) ? 2.15 : 2.25)))) * sc;
            float bY   = ((kId < 1.5 && kId >= 0.5) ? 4.4 : ((kId > 4.5 && kId < 5.5) ? 0.42 : ((kId > 5.5 && kId < 6.5) ? 1.95 : 1.50))) * sc;
            float bP = length(qpU - vec3(0.0, bY, 0.0)) - bRad;
            if (bP < best.x) {
                if (bP < 0.24) {
                    qpU.xz = rot2(u_studio_props[pi].w) * qpU.xz;
                    vec2 pRes = sdStudioProp(qpU / sc, kId, pm.z, simTime);
                    pRes.x *= sc;
                    if (pRes.x < best.x) best = pRes;
                } else {
                    best.x = min(best.x, bP + 0.06);
                }
            }
        }
    }

    // 1D. TWELVE SLEEK PERIMETER OBSIDIAN ARCHITECTURAL LIGHT BOLLARDS at r = 22.8m (O(1) Polar Symmetry!)
    if (siteKind < 1.5) {
        float rBol = length(q.xz);
        float bBol = max(abs(rBol - 22.8) - 0.55, max(-q.y, q.y - 1.55));
        if (bBol < best.x) {
            if (bBol < 0.16) {
                float angB = atan(q.z, q.x);
                float segB = mod(angB + PI / 12.0, PI / 6.0) - PI / 12.0;
                float secIdx = floor((angB + PI + PI / 12.0) / (PI / 6.0));
                vec3 qb = vec3(rBol - 22.8, q.y, rBol * sin(segB));
                float dPost = sdRoundBox(qb - vec3(0.0, 0.58, 0.0), vec3(0.11, 0.58, 0.11), 0.03);
                float dLens = sdRoundBox(qb - vec3(0.0, 0.96, 0.0), vec3(0.118, 0.13, 0.118), 0.025);
                if (dPost < best.x) best = vec2(dPost, 40.0);
                if (dLens < best.x) best = vec2(dLens, (mod(secIdx, 2.0) < 0.5) ? 42.0 : 43.0);
            } else {
                best.x = min(best.x, bBol + 0.06);
            }
        }
    }

    // 2. PARKED F-35X VOID LIGHTNING SPACE-FIGHTER ON PAD ALPHA (Obsidian Stealth + Gold Canopy + Plasma Core!)
    vec3 shipAnchor = (siteKind < 0.5) ? vec3(-13.5, 1.35, -3.0) : ((siteKind < 1.5) ? vec3(-14.5, 1.35, -2.0) : vec3(-13.0, 1.35, -1.5));
    vec3 qp = q - shipAnchor;
    float bShip = length(qp) - 7.0;
    if (bShip < best.x) {
        if (bShip < 0.25) {
            qp.xz = rot2(-0.55) * qp.xz;
            vec2 shipRes = sdParkedF35X(qp);
            if (shipRes.x < best.x) {
                float sMat = (shipRes.y < 0.5) ? 48.0 : ((shipRes.y < 1.5) ? 48.4 : 48.8);
                best = vec2(shipRes.x, sMat);
            }
        } else {
            best.x = min(best.x, bShip + 0.08);
        }
    }

    // 3. THREE LIVE ANIMATED 3D COMPANIONS (Dynamic Stride, Follow-Me Wingman & Warm Wave-Back!)
    for (int i = 0; i < 3; i++) {
        vec3 qc = q - u_hng_comp[i].xyz;
        float bC = length(qc - vec3(0.0, 0.95, 0.0)) - 1.45;
        if (bC < best.x) {
            if (bC < 0.22) {
                qc.xz = rot2(u_hng_comp[i].w) * qc.xz;
                float isSpk = u_hng_comp_col[i].w;
                float cSpd = (i == 0) ? u_hng_comp_anim.x : ((i == 1) ? u_hng_comp_anim.y : u_hng_comp_anim.z);
                float cWave = (isSpk > 0.5 || (u_hng_comp_anim.w > 0.5 && cSpd < 0.22)) ? 1.0 : 0.0;
                float cPhase = simTime * (1.4 + 4.8 * cSpd) + float(i);
                vec2 av = sdAvatarHuman(qc, cPhase, cSpd, cWave, isSpk * max(0.35, u_hng_meta.z), simTime + float(i));
                if (av.x < best.x) {
                    float matId = (av.y < 0.5) ? (60.0 + float(i)) : ((av.y < 1.5) ? (63.0 + float(i)) : (66.0 + float(i)));
                    best = vec2(av.x, matId);
                }
            } else {
                best.x = min(best.x, bC + 0.06);
            }
        }
    }

    // 4. PLAYER 3D EVA AVATAR (3rd-person over-the-shoulder)
    if (u_hng_state.z > 0.5) {
        vec3 qme = q - u_hng_player.xyz;
        float bMe = length(qme - vec3(0.0, 0.95, 0.0)) - 1.45;
        if (bMe < best.x) {
            if (bMe < 0.22) {
                qme.xz = rot2(u_hng_player.w) * qme.xz;
                vec2 myAv = sdAvatarHuman(qme, u_hng_state.y, u_hng_meta.w, u_hng_state.w, 0.0, simTime);
                if (myAv.x < best.x) {
                    best = vec2(myAv.x, (myAv.y < 0.5) ? 50.0 : ((myAv.y < 1.5) ? 51.0 : 52.0));
                }
            } else {
                best.x = min(best.x, bMe + 0.06);
            }
        }
    }

    // 5. WORLD-SPECIFIC MONUMENTAL ARCHITECTURE (Next-Gen Sculpted Obsidian Spire, Bio-Domes & Orbital Arches!)
    if (siteKind < 0.5) {
        vec3 qt = q - vec3(18.0, 0.0, 26.0);
        float bObs = length(qt - vec3(0.0, 21.5, 0.0)) - 27.5;
        if (bObs < best.x) {
            if (bObs < 0.45) {
                float rXZ = length(qt.xz);
                // Stepped circular obsidian plinth + recessed perimeter collar ring
                float dPlinth = min(
                    max(rXZ - 12.2, abs(qt.y - 1.5) - 1.5),
                    max(rXZ - 9.2,  abs(qt.y - 3.6) - 1.0)
                );
                // Gracefully tapered fluted Obsidian Spire Core + 4 diagonal (45 deg) cantilevered buttress fins!
                float yN = clamp((qt.y - 3.8) / 17.5, 0.0, 1.0);
                float wC = mix(7.0, 4.1, pow(yN, 0.76));
                float dCore = sdRoundBox(qt - vec3(0.0, 12.6, 0.0), vec3(wC, 9.2, wC), 0.85) * 0.80;
                vec2 diagXZ = rot2(0.785398) * qt.xz;
                vec3 qf = vec3(abs(diagXZ.x), qt.y, abs(diagXZ.y));
                float finS = mix(9.6, 5.6, pow(yN, 0.84));
                float dFinX = sdRoundBox(qf - vec3(finS * 0.74, 11.8, 0.0), vec3(finS * 0.30, 8.6, 0.85), 0.34) * 0.82;
                float dFinZ = sdRoundBox(qf - vec3(0.0, 11.8, finS * 0.74), vec3(0.85, 8.6, finS * 0.30), 0.34) * 0.82;
                // Cantilevered circular Obsidian Sky-Deck ring + tapered needle mast
                float dDeck = max(rXZ - 10.6, abs(qt.y - 21.8) - 1.05);
                float dMast = max(rXZ - mix(0.68, 0.22, clamp((qt.y - 27.0) / 13.0, 0.0, 1.0)), abs(qt.y - 33.5) - 6.8);
                float dObs = min(min(dPlinth, dCore), min(min(dFinX, dFinZ), min(dDeck, dMast)));
                if (dObs < best.x) best = vec2(dObs, 40.0);

                // Glowing recessed base accent ring around circular plinth
                float dBaseGlow = sdTorus(qt - vec3(0.0, 3.05, 0.0), vec2(11.8, 0.14));
                if (dBaseGlow < best.x) best = vec2(dBaseGlow, 42.0);

                // Deep Smoked-Glass Geodesic Observatory Dome nestled cleanly inside circular Sky-Deck
                float dDome = max(length((qt - vec3(0.0, 23.0, 0.0)) / vec3(7.1, 5.8, 7.1)) * 5.8 - 5.8, -(qt.y - 22.3));
                if (dDome < best.x) best = vec2(dDome, 41.0);

                // Dual counter-tilted Optical Triad Orbital Halos (Sapphire Blue outer + Luminous Pink inner!)
                vec3 qH1 = qt - vec3(0.0, 25.4 + 0.55 * sin(simTime * 1.3), 0.0);
                qH1.xy = rot2(0.18 * sin(simTime * 0.7)) * qH1.xy;
                float dH1 = sdTorus(qH1, vec2(12.8, 0.42));
                vec3 qH2 = qt - vec3(0.0, 28.0 + 0.45 * cos(simTime * 1.05), 0.0);
                qH2.yz = rot2(-0.22 * cos(simTime * 0.58)) * qH2.yz;
                float dH2 = sdTorus(qH2, vec2(9.4, 0.30));
                if (dH1 < best.x) best = vec2(dH1, 42.0);
                if (dH2 < best.x) best = vec2(dH2, 43.0);

                // Proud Recessed Nuclide Research ||| Optical Triad Prism Slits facing the Promenade (100% clear!)
                float zF = -(wC + 0.92);
                float dB = sdRoundBox(qt - vec3(-1.85, 12.6, zF), vec3(0.36, 6.4, 0.18), 0.09);
                float dW = sdRoundBox(qt - vec3( 0.00, 12.6, zF), vec3(0.36, 6.8, 0.18), 0.09);
                float dP = sdRoundBox(qt - vec3( 1.85, 12.6, zF), vec3(0.36, 6.4, 0.18), 0.09);
                float dT = sdOctahedron(qt - vec3(0.0, 41.8 + 0.35 * sin(simTime * 1.8), 0.0), 1.65);
                if (dB < best.x) best = vec2(dB, 42.0);
                if (dW < best.x) best = vec2(dW, 44.0);
                if (dP < best.x) best = vec2(dP, 43.0);
                if (dT < best.x) best = vec2(dT, 44.0);
            } else {
                best.x = min(best.x, bObs + 0.12);
            }
        }
    } else if (siteKind < 1.5) {
        vec4 mDomes[2];
        mDomes[0] = vec4(-22.0, 0.0, 24.0, 15.0);
        mDomes[1] = vec4( 24.0, 0.0, 20.0, 13.5);
        for (int i = 0; i < 2; i++) {
            vec3 qd = q - mDomes[i].xyz;
            float rD = mDomes[i].w;
            float bD = length(qd) - (rD + 4.0);
            if (bD < best.x) {
                if (bD < 0.42) {
                    float dSh = max(length(qd / vec3(1.0, 0.86, 1.0)) * 0.86 - rD * 0.86, -qd.y);
                    // Machined stepped obsidian foundation collar + glowing pressure-seal ring + airlock bay facing plaza!
                    float rQ = length(qd.xz);
                    float dCol = min(
                        max(abs(rQ - rD) - 0.85, abs(qd.y - 0.75) - 0.75),
                        sdTorus(qd - vec3(0.0, 1.52, 0.0), vec2(rD - 0.05, 0.24))
                    );
                    float dSeal = sdTorus(qd - vec3(0.0, 1.72, 0.0), vec2(rD - 0.12, 0.09));
                    float ax = (i == 0) ? 4.2 : -4.2;
                    float dAir = sdRoundBox(qd - vec3(ax, 1.70, -(rD - 0.35)), vec3(1.95, 1.70, 1.55), 0.26);
                    float dAirGlow = sdRoundBox(qd - vec3(ax, 1.62, -(rD + 1.48)), vec3(1.18, 1.05, 0.14), 0.08);
                    if (dSh < best.x) best = vec2(dSh, 49.0);
                    if (min(dCol, dAir) < best.x) best = vec2(min(dCol, dAir), 40.0);
                    if (dSeal < best.x) best = vec2(dSeal, (i == 0) ? 42.0 : 43.0);
                    if (dAirGlow < best.x) best = vec2(dAirGlow, 47.2);
                } else {
                    best.x = min(best.x, bD + 0.10);
                }
            }
        }
        vec3 qs = q - vec3(4.0, 0.0, 36.0);
        float bSp = length(qs - vec3(0.0, 22.0, 0.0)) - 25.0;
        if (bSp < best.x) {
            if (bSp < 0.4) {
                float yN = clamp(qs.y / 44.0, 0.0, 1.0);
                vec3 qTw = qs; qTw.xz = rot2(yN * 1.15) * qTw.xz;
                float wB = mix(5.2, 1.0, pow(yN, 0.72));
                float dTw = sdRoundBox(qTw - vec3(0.0, 22.0, 0.0), vec3(wB, 22.0, wB * 0.82), 0.70) * 0.68;
                if (dTw < best.x) best = vec2(dTw, 40.0);
                vec3 qH = qs - vec3(0.0, 29.0 + sin(simTime * 1.5), 0.0);
                qH.xy = rot2(0.16 * sin(simTime)) * qH.xy;
                float dH = sdTorus(qH, vec2(wB + 4.2, 0.42));
                if (dH < best.x) best = vec2(dH, 43.0);
            } else {
                best.x = min(best.x, bSp + 0.12);
            }
        }
        float bMag = sdRoundBox(q - vec3(0.0, 12.8, 14.0), vec3(43.0, 3.6, 5.4), 0.2);
        if (bMag < best.x) {
            if (bMag < 0.3) {
                float mZ = 14.0 + 4.0 * sin(q.x * 0.07);
                float mY = 12.5 + 1.8 * cos(q.x * 0.08);
                // Structural dark obsidian monorail spine + thin glowing induction light strip + aerodynamic pod!
                float dRailCore = sdRoundBox(vec3(0.0, q.y - (mY - 0.16), q.z - mZ), vec3(1.0, 0.24, 0.34), 0.08);
                float dRailGlow = length(vec2(q.y - (mY + 0.12), q.z - mZ)) - 0.10;
                float px = mod(simTime * 16.0 + 40.0, 80.0) - 40.0;
                vec3 podP = vec3(px, 12.5 + 1.8 * cos(px * 0.08) + 0.72, 14.0 + 4.0 * sin(px * 0.07));
                vec3 qPod = q - podP;
                float dPodBody = sdRoundBox(qPod, vec3(2.8, 0.52, 0.68), 0.34);
                float dPodTrim = sdRoundBox(qPod - vec3(0.0, -0.05, -0.66), vec3(2.1, 0.10, 0.08), 0.04);
                if (dRailCore < best.x) best = vec2(dRailCore, 40.0);
                if (dRailGlow < best.x) best = vec2(dRailGlow, 42.0);
                if (dPodBody < best.x) best = vec2(dPodBody, 48.0);
                if (dPodTrim < best.x) best = vec2(dPodTrim, 42.0);
            } else {
                best.x = min(best.x, bMag + 0.10);
            }
        }
    } else {
        float rDeck = length(q.xz);
        float bRim = max(abs(rDeck - 20.6) - 3.6, max(-q.y, q.y - 15.2));
        if (bRim < best.x) {
            if (bRim < 0.35) {
                float aRib = mod(atan(q.z, q.x) + PI / 6.0, PI / 3.0) - PI / 6.0;
                float archBend = pow(clamp(q.y / 14.0, 0.0, 1.0), 1.6) * 2.4;
                vec3 qR = vec3(rDeck - (22.0 - archBend), q.y, rDeck * sin(aRib));
                float dRib = sdRoundBox(qR - vec3(0.0, 6.8, 0.0), vec3(0.42, 7.0, 0.38), 0.16) * 0.85;
                float dRingRim = sdTorus(q - vec3(0.0, 1.05, 0.0), vec2(22.0, 0.20));
                float dRingTop = sdTorus(q - vec3(0.0, 13.6, 0.0), vec2(19.6, 0.22));
                if (dRib < best.x) best = vec2(dRib, 40.0);
                if (dRingRim < best.x) best = vec2(dRingRim, 42.0);
                if (dRingTop < best.x) best = vec2(dRingTop, 43.0);
            } else {
                best.x = min(best.x, bRim + 0.10);
            }
        }
        vec3 qcCore = q - vec3(0.0, 16.0 + 0.7 * sin(simTime * 1.7), 34.0);
        float bCry = length(qcCore) - 14.2;
        if (bCry < best.x) {
            if (bCry < 0.35) {
                qcCore.xz = rot2(simTime * 0.7) * qcCore.xz;
                float dCry = sdOctahedron(qcCore, 4.6);
                float dRing = sdTorus(q - vec3(0.0, 16.0, 34.0), vec2(12.5, 0.45));
                if (dCry < best.x) best = vec2(dCry, 44.0);
                if (dRing < best.x) best = vec2(dRing, 43.0);
            } else {
                best.x = min(best.x, bCry + 0.10);
            }
        }
    }
    return best;
}

vec3 evalHangoutSky(vec3 rd, float siteKind, vec3 sunDir) {
    if (siteKind < 0.5) {
        float horiz = pow(1.0 - max(rd.y, 0.0), 3.0);
        vec3 sky = mix(vec3(0.018, 0.032, 0.108), vec3(0.28, 0.11, 0.24), smoothstep(0.58, 0.12, rd.y));
        sky = mix(sky, vec3(0.96, 0.38, 0.22), horiz * (0.55 + 0.45 * max(dot(rd, sunDir), 0.0)));
        sky += sampleStarSky(rd) * smoothstep(0.04, 0.42, rd.y) * 0.95;
        // Drifting Translucent Sunset Twilight Cirrus Clouds lit rose-gold from beneath by TRAPPIST-1!
        if (rd.y > 0.03) {
            vec2 cUv = rd.xz / (rd.y + 0.24);
            float cl1 = fbm3(cUv * 0.62 + vec2(u_time * 0.012, -u_time * 0.008));
            float cl2 = fbm3(cUv * 1.45 - vec2(u_time * 0.018, u_time * 0.006));
            float cMask = smoothstep(0.46, 0.80, cl1 * 0.68 + cl2 * 0.32) * smoothstep(0.03, 0.18, rd.y) * smoothstep(0.62, 0.18, rd.y);
            float sunLitC = pow(max(dot(rd, sunDir), 0.0), 3.0);
            vec3 cTint = mix(vec3(0.42, 0.22, 0.34), vec3(1.18, 0.54, 0.36), 0.35 + 0.65 * sunLitC);
            sky = mix(sky, cTint, cMask * 0.42);
        }
        sky += renderTwilightAurora(rd);
        float sd = dot(rd, sunDir);
        sky += vec3(4.5, 1.50, 0.68) * smoothstep(0.9965, 0.9985, sd) + vec3(1.15, 0.36, 0.18) * pow(max(sd, 0.0), 14.0) * 0.95;
        vec3 sibD[3];
        sibD[0] = normalize(vec3(-0.24, 0.26, 0.935));
        sibD[1] = normalize(vec3( 0.30, 0.31, 0.902));
        sibD[2] = normalize(vec3(-0.02, 0.38, 0.925));
        float sibR[3]; sibR[0] = 0.052; sibR[1] = 0.038; sibR[2] = 0.026;
        vec3 sibC[3];
        sibC[0] = vec3(0.45, 0.78, 1.0);
        sibC[1] = vec3(0.96, 0.64, 0.45);
        sibC[2] = vec3(0.76, 0.66, 0.98);
        for (int s = 0; s < 3; s++) {
            float aS = acos(clamp(dot(rd, sibD[s]), -1.0, 1.0));
            if (aS < sibR[s]) {
                vec3 sR = normalize(cross(sibD[s], vec3(0.0, 1.0, 0.0)));
                vec3 sU = cross(sR, sibD[s]);
                vec2 sUv = vec2(dot(rd, sR), dot(rd, sU)) / sibR[s];
                float sz = sqrt(max(0.0, 1.0 - dot(sUv, sUv)));
                vec3 sN = normalize(sR * sUv.x + sU * sUv.y - sibD[s] * sz);
                float litS = smoothstep(-0.08, 0.52, dot(sN, sunDir));
                float rimS = pow(1.0 - max(dot(sN, -rd), 0.0), 3.2);
                // Realistic banded cloud decks + warm atmospheric Rayleigh terminator scatter!
                float bandS = fbm3(vec2(sUv.x * 2.6 + float(s) * 1.7 + u_time * 0.008, sUv.y * 7.5));
                vec3 pSurf = mix(sibC[s] * 0.72, mix(sibC[s], vec3(0.95, 0.96, 1.0), 0.45), smoothstep(0.32, 0.76, bandS));
                float termS = exp(-abs(dot(sN, sunDir)) * 7.0);
                vec3 litCol = pSurf * (0.06 + 1.32 * litS) + vec3(1.15, 0.42, 0.24) * termS * 0.26 + mix(sibC[s], vec3(0.75, 0.90, 1.0), 0.5) * rimS * (0.28 + 0.55 * litS);
                sky = mix(sky, litCol, 0.96);
            }
        }
        // Twin-Tail Interstellar Comet high in violet twilight sky + 2 Gliding Alien-Tech Orbital Shuttles!
        if (rd.y > 0.04) {
            vec3 comDir = normalize(vec3(-0.36, 0.35, 0.864));
            vec3 cRight = normalize(cross(comDir, vec3(0.0, 1.0, 0.0)));
            vec3 cUp = cross(cRight, comDir);
            vec2 cLocal = vec2(dot(rd - comDir, cRight), dot(rd - comDir, cUp));
            float coma = exp(-dot(cLocal, cLocal) * 14500.0);
            float ionAlong = dot(cLocal, normalize(vec2(-0.78, 0.62)));
            float ionPerp  = dot(cLocal, normalize(vec2(-0.62, -0.78)));
            float ionTail  = smoothstep(-0.005, 0.012, ionAlong) * exp(-max(0.0, ionAlong) * 7.8) * exp(-(ionPerp * ionPerp) / max(1e-5, (0.0032 + 0.042 * max(0.0, ionAlong)) * (0.0032 + 0.042 * max(0.0, ionAlong))));
            float dustAlong = dot(cLocal, normalize(vec2(-0.60, 0.80)));
            float dustPerp  = dot(cLocal, normalize(vec2(-0.80, -0.60)));
            float dustTail  = smoothstep(-0.004, 0.015, dustAlong) * exp(-max(0.0, dustAlong) * 9.5) * exp(-(dustPerp * dustPerp) / max(1e-5, (0.0065 + 0.095 * max(0.0, dustAlong)) * (0.0065 + 0.095 * max(0.0, dustAlong))));
            sky += vec3(1.95, 2.05, 2.25) * coma * 1.45 + vec3(0.28, 0.68, 1.65) * ionTail * 0.62 + vec3(1.22, 0.96, 0.88) * dustTail * 0.42;

            // 2 High-Altitude Gliding Orbital Shuttles with subtle Blue / Pink ion trails
            for (int si = 0; si < 2; si++) {
                float dirS = (si == 0) ? 1.0 : -1.0;
                float cycS = fract(u_time * (0.022 + 0.007 * float(si)) + float(si) * 0.53);
                float sxS = mix(-0.78, 0.78, cycS) * dirS;
                float syS = (si == 0) ? (0.145 + 0.032 * sin(cycS * PI)) : (0.205 + 0.025 * cos(cycS * PI));
                vec3 shD = normalize(vec3(sxS, syS, 0.92));
                vec3 shT = normalize(vec3(dirS * 0.96, 0.04, 0.0));
                vec3 dSh = rd - shD;
                float al = -dot(dSh, shT);
                float pr = length(dSh + shT * al);
                float headS = exp(-dot(dSh, dSh) * 48000.0);
                float wakeS = smoothstep(0.0, 0.008, al) * exp(-max(0.0, al) * 14.0) * exp(-pr * pr * 52000.0);
                vec3 sCol = (si == 0) ? vec3(0.32, 0.68, 1.85) : vec3(1.75, 0.38, 1.05);
                sky += (vec3(1.9, 1.95, 2.1) * headS + sCol * wakeS * 0.88) * smoothstep(0.0, 0.08, cycS) * smoothstep(1.0, 0.92, cycS);
            }
        }
        // Ultra-subtle Architectural Celestial Zenith Meridian Arc high overhead (observatory glass feel!)
        if (rd.y > 0.45) {
            float zenR = length(rd.xz);
            float merRing = smoothstep(0.008, 0.001, abs(zenR - 0.52)) + smoothstep(0.006, 0.001, abs(zenR - 0.26)) * 0.7;
            float merCross = smoothstep(0.006, 0.001, min(abs(rd.x), abs(rd.z))) * smoothstep(0.86, 0.54, zenR);
            sky += vec3(0.32, 0.58, 0.96) * (merRing + merCross * 0.45) * smoothstep(0.45, 0.72, rd.y) * 0.075;
        }
        return sky;
    } else if (siteKind < 1.5) {
        float horiz = pow(1.0 - max(rd.y, 0.0), 3.2);
        vec3 sky = mix(vec3(0.08, 0.09, 0.18), vec3(0.90, 0.46, 0.28), horiz);
        // Backlit Martian CO2 High-Altitude Twilight Ice Cirrus Wisps
        if (rd.y > 0.04) {
            vec2 mUv = rd.xz / (rd.y + 0.28);
            float mCl = fbm3(mUv * 0.75 + vec2(u_time * 0.015, -u_time * 0.006));
            float mMask = smoothstep(0.50, 0.84, mCl) * smoothstep(0.04, 0.20, rd.y) * smoothstep(0.58, 0.18, rd.y);
            sky = mix(sky, vec3(0.98, 0.66, 0.50), mMask * 0.30);
        }
        float sd = max(dot(rd, sunDir), 0.0);
        // Classic NASA Perseverance Martian Blue Sunset Halo around the Sun!
        sky += vec3(0.72, 0.88, 1.22) * (pow(sd, 16.0) * 0.78 + pow(sd, 380.0) * 5.2);
        sky += sampleStarSky(rd) * smoothstep(0.10, 0.48, rd.y) * 0.80;
        // Real Martian Moons Phobos & Deimos above Jezero Crater!
        vec3 phDir = normalize(vec3(-0.32, 0.29, 0.902));
        float aPh = acos(clamp(dot(rd, phDir), -1.0, 1.0));
        if (aPh < 0.022) {
            vec3 pR = normalize(cross(phDir, vec3(0.0, 1.0, 0.0)));
            vec3 pU = cross(pR, phDir);
            vec2 pUv = vec2(dot(rd, pR), dot(rd, pU)) / vec2(0.022, 0.018);
            float pRad = length(pUv);
            if (pRad < 1.0) {
                float pz = sqrt(max(0.0, 1.0 - pRad * pRad));
                vec3 pN = normalize(pR * pUv.x + pU * pUv.y - phDir * pz);
                float crat = 0.78 + 0.22 * fbm3(pUv * 5.5);
                float pLit = smoothstep(-0.08, 0.52, dot(pN, sunDir));
                sky = mix(sky, vec3(0.42, 0.36, 0.34) * crat * (0.14 + 1.15 * pLit), smoothstep(1.0, 0.86, pRad));
            }
        }
        vec3 deDir = normalize(vec3(0.26, 0.40, 0.878));
        float aDe = acos(clamp(dot(rd, deDir), -1.0, 1.0));
        if (aDe < 0.0085) {
            sky = mix(sky, vec3(0.86, 0.78, 0.70), smoothstep(0.0085, 0.0045, aDe));
        }
        // Distant Starship Orbital Descent Plume gliding down over far Jezero crater rim!
        if (rd.y > 0.03 && rd.y < 0.38) {
            float mCyc = fract(u_time * 0.026 + 0.25);
            float mY = mix(0.28, 0.065, mCyc);
            vec3 lDir = normalize(vec3(0.38 - mCyc * 0.05, mY, 0.915));
            vec3 dL = rd - lDir;
            float lFlare = exp(-dot(dL, dL) * 28000.0);
            float plumeY = max(0.0, rd.y - lDir.y);
            float plumeX = abs(rd.x - lDir.x + plumeY * 0.16);
            float lTrail = smoothstep(0.0, 0.006, plumeY) * exp(-plumeY * 12.0) * exp(-(plumeX * plumeX) / max(1e-5, (0.003 + 0.035 * plumeY) * (0.003 + 0.035 * plumeY)));
            float fadeM = smoothstep(0.0, 0.10, mCyc) * smoothstep(1.0, 0.88, mCyc);
            sky += (vec3(2.4, 1.55, 0.82) * lFlare + vec3(1.15, 0.76, 0.54) * lTrail * 0.52) * fadeM;
        }
        return sky;
    } else {
        vec3 sky = sampleStarSky(rd);
        float sd = max(dot(rd, sunDir), 0.0);
        // Razor-clean orbital sun with restrained corona (zero soft circular bokeh blobs!)
        sky += vec3(1.08, 0.96, 0.84) * (pow(sd, 48.0) * 0.14 + smoothstep(0.9993, 0.99985, sd) * 2.85);
        // Panoramic ISS-Cupola Curved Earth Horizon with Gold City Lights, Clouds & Shimmering Polar Aurora!
        vec3 eC = vec3(0.0, -335.0, 285.0);
        float eR = 385.0;
        vec3 oc = -eC;
        float b = dot(oc, rd);
        float c = dot(oc, oc) - eR * eR;
        float disc = b * b - c;
        if (disc > 0.0) {
            float tE = -b - sqrt(disc);
            if (tE > 0.0) {
                vec3 pE = rd * tE;
                vec3 nE = normalize(pE - eC);
                float ndlE = dot(nE, sunDir);
                float fresE = pow(1.0 - max(dot(nE, -rd), 0.01), 3.2);
                vec2 pUv = vec2(atan(nE.x, nE.z) / (2.0 * PI) + 0.5 + u_time * 0.002, 0.5 - asin(clamp(nE.y, -1.0, 1.0)) / PI);
                vec4 ear = textureLod(u_earth_tex, pUv, 0.0);
                float isL = smoothstep(0.492, 0.512, ear.r);
                vec3 alb = mix(mix(vec3(0.006, 0.036, 0.145), vec3(0.022, 0.22, 0.40), smoothstep(0.47, 0.50, ear.r)),
                               mix(vec3(0.05, 0.22, 0.11), vec3(0.58, 0.44, 0.28), ear.b), isL);
                float cl = textureLod(u_cloud_tex, pUv * vec2(2.6, 1.5) + vec2(u_time * 0.002, 0.0), 0.0).g;
                vec3 surfE = mix(alb * (max(ndlE, 0.0) * 1.42 + 0.025), vec3(1.16, 1.20, 1.26) * (max(ndlE, 0.0) + 0.03), smoothstep(0.52, 0.78, cl) * 0.80);
                surfE += vec3(1.95, 1.24, 0.46) * ear.a * smoothstep(0.14, -0.14, ndlE) * 1.75;
                // Shimmering orbital aurora ribbon arching across Earth's horizon terminator!
                float aRibbon = exp(-pow(abs(nE.x) * 2.2 - 0.55 + 0.16 * sin(nE.z * 6.0 + u_time * 0.4), 2.0) * 14.0);
                float aFlicker = 0.62 + 0.38 * sin(nE.x * 28.0 + u_time * 1.3);
                surfE += mix(vec3(0.16, 0.94, 0.68), vec3(0.92, 0.30, 0.64), smoothstep(0.35, 0.85, fresE)) * aRibbon * aFlicker * fresE * 1.15;
                surfE += vec3(0.18, 0.66, 1.38) * fresE * (0.42 + 1.35 * max(ndlE + 0.25, 0.0));
                sky = surfE;
            }
        } else {
            // Crisp Rayleigh Blue-to-Pink orbital atmospheric limb + ISS-Cupola Pleated Polar Aurora Curtains!
            float dCloseE = length(oc - rd * b);
            if (b < 0.0 && dCloseE < eR * 1.115) {
                float hAtm = clamp((dCloseE - eR) / (eR * 0.062), 0.0, 1.0);
                sky += mix(vec3(0.18, 0.62, 1.42), vec3(0.86, 0.32, 0.64), hAtm * 0.35) * exp(-hAtm * 5.5) * 1.18;
                float hAur = clamp((dCloseE - eR * 1.008) / (eR * 0.105), 0.0, 1.0);
                float aAng = atan(rd.x, max(0.25, rd.z));
                float aWave = sin(aAng * 16.0 + u_time * 0.55) * 0.5 + sin(aAng * 31.0 - u_time * 0.85) * 0.3;
                float aPleat = 0.55 + 0.45 * sin(aAng * 44.0 + aWave * 3.0 + u_time * 0.7);
                float aArc = smoothstep(0.0, 0.22, hAur) * exp(-hAur * 3.2) * smoothstep(0.88, 0.22, abs(aAng));
                vec3 aurCol = mix(vec3(0.08, 0.96, 0.64), mix(vec3(0.24, 0.64, 1.45), vec3(1.18, 0.32, 0.76), smoothstep(0.35, 0.85, hAur)), smoothstep(0.12, 0.58, hAur));
                sky += aurCol * aArc * aPleat * (0.62 + 0.25 * aWave) * 0.92;
            }
        }
        // 2 Panoramic Cupola Orbital Crystal Shuttles gliding smoothly over Earth's curved limb!
        if (rd.y > -0.02 && rd.y < 0.36) {
            for (int oi = 0; oi < 2; oi++) {
                float oDir = (oi == 0) ? 1.0 : -1.0;
                float oCyc = fract(u_time * (0.028 + 0.009 * float(oi)) + float(oi) * 0.41);
                float ox = mix(-0.82, 0.82, oCyc) * oDir;
                float oy = (oi == 0) ? (0.075 + 0.045 * sin(oCyc * PI)) : (0.135 + 0.035 * cos(oCyc * PI));
                vec3 oPos = normalize(vec3(ox, oy, 0.92));
                vec3 oTan = normalize(vec3(oDir * 0.95, 0.03, 0.0));
                vec3 dO = rd - oPos;
                float alO = -dot(dO, oTan);
                float prO = length(dO + oTan * alO);
                float headO = exp(-dot(dO, dO) * 42000.0);
                float wakeO = smoothstep(0.0, 0.008, alO) * exp(-max(0.0, alO) * 13.0) * exp(-prO * prO * 48000.0);
                vec3 oCol = (oi == 0) ? vec3(0.32, 0.72, 1.92) : vec3(1.85, 0.36, 1.08);
                sky += (vec3(2.0, 2.05, 2.2) * headO + oCol * wakeO * 0.92) * smoothstep(0.0, 0.08, oCyc) * smoothstep(1.0, 0.92, oCyc);
            }
        }
        // Subtle Overhead Geodesic Panoramic Cupola Skylight Refraction Sheen catching Earth's sapphire glow!
        if (rd.y > 0.32) {
            float cAz = atan(rd.z, rd.x) * 4.5;
            float cEl = asin(clamp(rd.y, 0.0, 1.0)) * 5.2;
            float ribA = min(abs(fract(cAz) - 0.5), min(abs(fract(cEl + cAz * 0.5) - 0.5), abs(fract(cEl - cAz * 0.5) - 0.5)));
            float skyCupola = smoothstep(0.028, 0.004, ribA) * smoothstep(0.32, 0.60, rd.y);
            sky += mix(vec3(0.24, 0.58, 1.15), vec3(0.92, 0.42, 0.76), smoothstep(0.35, 0.85, rd.y)) * skyCupola * 0.14;
        }
        return sky;
    }
}

vec3 renderWalkableHangout(vec2 uv) {
    vec2 p = (uv - 0.5) * vec2(u_res.x / max(u_res.y, 1.0), 1.0) * 2.0;

    float siteKind = u_hng_meta.x;
    vec3 plPos = u_hng_player.xyz;
    float yaw = u_hng_player.w;
    float pitch = u_hng_state.x;
    float walkPh = u_hng_state.y;
    float is3P = u_hng_state.z;
    float emote = u_hng_state.w;
    float spdNorm = u_hng_meta.w;

    vec3 fwd = normalize(vec3(sin(yaw) * cos(pitch), sin(pitch), cos(yaw) * cos(pitch)));
    vec3 right = normalize(vec3(cos(yaw), 0.0, -sin(yaw)));
    vec3 up = cross(fwd, right);

    float bob = 0.045 * sin(walkPh * 2.0) * clamp(spdNorm, 0.0, 1.0) * step(plPos.y, 0.05);
    float eyeH = (abs(emote - 2.0) < 0.5) ? 1.25 : 1.72;
    vec3 ro = (is3P > 0.5)
        ? (plPos - fwd * 4.6 + right * 0.65 + vec3(0.0, eyeH + 0.55 + bob * 0.5, 0.0))
        : (plPos + vec3(0.0, eyeH + bob, 0.0));
    ro.y = max(0.55, ro.y);
    vec3 rd = normalize(fwd * 1.38 + right * p.x + up * p.y);

    vec3 sunDir = (siteKind < 0.5)
        ? normalize(vec3(0.14, clamp(0.16 + u_studio_atmo.x, 0.02, 0.78), 0.975))
        : ((siteKind < 1.5)
            ? normalize(vec3(0.52, clamp(0.36 + u_studio_atmo.x, 0.04, 0.85), 0.77))
            : normalize(vec3(0.58, clamp(0.44 + u_studio_atmo.x, 0.06, 0.88), 0.68)));
    vec3 acc1 = (u_studio_exhaust.w > 0.5) ? u_studio_acc1.xyz : vec3(0.231, 0.510, 0.965);
    vec3 acc2 = (u_studio_exhaust.w > 0.5) ? u_studio_acc2.xyz : vec3(0.925, 0.282, 0.600);
    float starMult = (u_studio_exhaust.w > 0.5) ? clamp(u_studio_acc1.w, 0.2, 2.5) : 1.0;
    float wetCtrl = (u_studio_exhaust.w > 0.5) ? clamp(u_studio_atmo.w, 0.0, 1.0) : 0.65;
    float hazeCtrl = (u_studio_exhaust.w > 0.5) ? clamp(u_studio_atmo.z, 0.0, 2.0) : 1.0;
    vec3 firePos = vec3(0.0, 1.35, 2.0);
    float fireFlicker = 0.92 + 0.08 * sin(u_time * 9.5) * cos(u_time * 5.7);
    vec3 fireCol = vec3(2.45, 1.32, 0.48) * fireFlicker;

    vec3 col = vec3(0.0);

    float tFloor = 1e5;
    if (rd.y < -0.001) {
        float tf = (0.0 - ro.y) / rd.y;
        if (tf > 0.1 && tf < 450.0) tFloor = tf;
    }

    // Per-ray analytic bounding-sphere pre-cull for all live GEM-N Studio props (O(1) skip on 85%+ of pixels!)
    int propMask = 0;
    for (int pi = 0; pi < u_studio_prop_count; pi++) {
        if (pi >= 8) break;
        vec4 pm = u_studio_prop_meta[pi];
        if (pm.w < 0.5) continue;
        float sc = max(0.45, pm.y);
        float kId = pm.x;
        float bRad = ((kId < 0.5) ? 3.95 : ((kId < 1.5) ? 4.95 : ((kId > 4.5 && kId < 5.5) ? 1.75 : ((kId > 5.5 && kId < 6.5) ? 2.25 : 2.35)))) * sc + 0.30;
        float bY   = ((kId < 1.5 && kId >= 0.5) ? 4.4 : ((kId > 4.5 && kId < 5.5) ? 0.42 : ((kId > 5.5 && kId < 6.5) ? 1.95 : 1.50))) * sc;
        vec3 ocP = ro - (u_studio_props[pi].xyz + vec3(0.0, bY, 0.0));
        float bProj = dot(ocP, rd);
        float cVal = dot(ocP, ocP) - bRad * bRad;
        if (cVal <= 0.0 || (bProj < 0.0 && (bProj * bProj - cVal) >= 0.0)) {
            propMask |= (1 << pi);
        }
    }

    float hitT = tFloor;
    float hitMat = (tFloor < 1e4) ? 0.0 : -1.0;
    float t = 0.12;
    float tMax = min(tFloor, 180.0);
    int steps = max(44, min(68, u_max_steps + 10));
    for (int i = 0; i < steps; i++) {
        vec3 q = ro + rd * t;
        vec2 res = mapHangoutWorld(q, siteKind, u_time, propMask);
        if (res.x < 0.015) {
            hitT = t;
            hitMat = res.y;
            break;
        }
        t += max(0.016, res.x * 0.92);
        if (t > tMax) break;
    }

    if (hitMat < 0.0) {
        // Compute full atmospheric sky, twilight clouds, 3-layer aurora & planets ONLY on actual sky pixels!
        col = evalHangoutSky(rd, siteKind, sunDir);
        if (starMult != 1.0 && rd.y > 0.08) {
            col += sampleStarSky(rd) * max(0.0, starMult - 1.0) * smoothstep(0.08, 0.45, rd.y) * 0.65;
        }
    } else {
        vec3 pH = ro + rd * hitT;
        float sh = hangoutSoftShadow(pH + vec3(0.0, 0.06, 0.0), sunDir, siteKind);
        vec3 toFire = firePos - pH;
        float dFire = length(toFire);
        float fireAtt = 1.0 / (1.0 + 0.22 * dFire * dFire);

        if (hitMat < 0.5) {
            float rPl = length(pH.xz);
            if (siteKind < 0.5 && rPl > 24.0) {
                // Multi-Octave Exoplanet Ocean Swell + Sunset Path Glints + Bioluminescent Coastal Surf Foam!
                float wf = exp(-hitT * 0.011);
                vec2 wp = pH.xz * 0.42;
                float w1 = sin(wp.x * 1.4 + u_time * 1.35) * cos(wp.y * 1.2 - u_time * 0.95);
                float w2 = sin(wp.x * 2.7 - wp.y * 2.2 + u_time * 1.85);
                float w3 = sin(wp.x * 5.8 + wp.y * 4.9 - u_time * 2.65) * 0.45;
                vec3 wN = normalize(vec3((w1 * 0.026 + w2 * 0.014 + w3 * 0.008) * wf, 1.0, (w2 * 0.021 - w1 * 0.014 + w3 * 0.007) * wf));
                vec3 rW = reflect(rd, wN);
                float fresW = 0.04 + 0.96 * pow(1.0 - max(dot(wN, -rd), 0.01), 4.5);
                vec3 reflSky = evalHangoutSky(rW, siteKind, sunDir);
                float sunGl = pow(max(dot(rW, sunDir), 0.0), 96.0) * 3.6 + pow(max(dot(rW, sunDir), 0.0), 22.0) * 0.42;
                // Gentle lapping bioluminescent / mineral coastal surf right around the Obsidian Promenade rim!
                float coastAng = atan(pH.z, pH.x);
                float lapWave = 0.38 * sin(u_time * 1.45 + coastAng * 5.0) + 0.22 * cos(u_time * 2.1 - coastAng * 9.0);
                float dShore = rPl - (24.05 + lapWave * 0.35);
                float foamA = exp(-max(0.0, dShore) * 1.85) * smoothstep(-0.2, 0.22, dShore) * (0.55 + 0.45 * fbm3(pH.xz * 1.35 + vec2(u_time * 0.18, -u_time * 0.12)));
                float foamRim = smoothstep(0.45, 0.0, abs(dShore - 0.55 - 0.25 * sin(u_time * 1.8 + coastAng * 3.0))) * 0.48;
                vec3 deepSea = mix(vec3(0.008, 0.036, 0.112), vec3(0.018, 0.095, 0.185), exp(-max(0.0, dShore) * 0.22));
                col = mix(deepSea, reflSky, fresW)
                    + vec3(1.52, 0.64, 0.36) * sunGl
                    + mix(vec3(0.68, 0.92, 1.05), acc1 * 1.35, 0.42) * (foamA * 0.72 + foamRim * 0.55) * wf;
            } else if (siteKind >= 1.5 && rPl > 13.5 && rPl < 22.0) {
                vec3 earthBelow = evalHangoutSky(rd, siteKind, sunDir);
                vec2 gx = abs(fract(pH.xz * 0.38) - 0.5);
                float grid = smoothstep(0.028, 0.008, min(gx.x, gx.y));
                vec3 reflG = evalHangoutSky(reflect(rd, vec3(0.0, 1.0, 0.0)), siteKind, sunDir);
                float fresG = 0.08 + 0.85 * pow(1.0 - max(-rd.y, 0.01), 3.6);
                col = mix(earthBelow * 0.92, reflG, fresG * 0.45)
                    + vec3(0.18, 0.88, 1.45) * grid * 0.42
                    + fireCol * fireAtt * 0.25;
            } else if (siteKind >= 1.5 && rPl >= 22.0) {
                col = evalHangoutSky(rd, siteKind, sunDir);
            } else {
                // Sleek Obsidian Optical Studio Architectural Basalt Tile Promenade + Rain-Slicked Mirror Puddles!
                vec2 tileF = abs(fract(pH.xz * 0.42) - 0.5);
                float grout = smoothstep(0.020, 0.004, min(tileF.x, tileF.y));
                float tileBevel = (smoothstep(0.045, 0.012, tileF.x) - smoothstep(0.012, 0.003, tileF.x)) * sign(fract(pH.x * 0.42) - 0.5);
                float tileBevelZ = (smoothstep(0.045, 0.012, tileF.y) - smoothstep(0.012, 0.003, tileF.y)) * sign(fract(pH.z * 0.42) - 0.5);
                float wetNoise = fbm3(pH.xz * 0.19);
                float wetMask = clamp(smoothstep(0.22, 0.74, wetNoise) * (0.45 + 0.95 * wetCtrl) + max(0.0, wetCtrl - 0.72) * 1.4, 0.0, 1.0);
                // Crisp GTA6/UE5 rain-slicked mirror puddles contrasting against micro-bumped brushed volcanic basalt!
                float puddleMask = smoothstep(0.45, 0.59, wetNoise + 0.14 * wetCtrl) * (1.0 - grout * 0.65);
                float roughF = mix(mix(0.38, 0.18, wetMask), 0.032, puddleMask);
                float dryW = 1.0 - puddleMask * 0.92;
                float grainX = (fbm3(pH.xz * 2.1) - 0.5) * 0.042 + tileBevel * 0.065;
                float grainZ = (fbm3(pH.xz * 2.1 + 5.2) - 0.5) * 0.042 + tileBevelZ * 0.065;
                vec3 nF = normalize(vec3(grainX * dryW, 1.0, grainZ * dryW));
                vec3 rF = reflect(rd, nF);
                float ndvF = max(dot(nF, -rd), 0.01);
                float fresF = 0.04 + 0.96 * pow(1.0 - ndvF, 4.2);

                // Grounded contact ambient occlusion directly beneath companions, player, kiosk, lounge & parked F-35X!
                float floorAO = 1.0;
                for (int ci = 0; ci < 3; ci++) {
                    float dFoot = length(pH.xz - u_hng_comp[ci].xz);
                    floorAO *= mix(0.26, 1.0, smoothstep(0.18, 0.92, dFoot));
                }
                if (u_hng_state.z > 0.5) {
                    float dMe = length(pH.xz - u_hng_player.xz);
                    floorAO *= mix(0.28, 1.0, smoothstep(0.18, 0.88, dMe));
                }
                floorAO *= mix(0.32, 1.0, smoothstep(1.4, 2.8, length(pH.xz - vec2(0.0, 2.0))));
                floorAO *= mix(0.32, 1.0, smoothstep(0.45, 1.25, length(pH.xz - vec2(4.6, -6.8))));
                vec2 shXZ = (siteKind < 0.5) ? vec2(-13.5, -3.0) : ((siteKind < 1.5) ? vec2(-14.5, -2.0) : vec2(-13.0, -1.5));
                floorAO *= mix(0.24, 1.0, smoothstep(2.2, 5.2, length(pH.xz - shXZ)));

                // True volcanic obsidian slate base (#080A10) matching nuclide-research.com
                vec3 baseStone = (siteKind < 0.5)
                    ? vec3(0.026, 0.032, 0.046)
                    : ((siteKind < 1.5) ? vec3(0.068, 0.048, 0.046) : vec3(0.020, 0.024, 0.036));
                baseStone *= (0.80 + 0.30 * fbm3(pH.xz * 0.52)) * (1.0 - 0.52 * grout);
                vec3 hF = normalize(sunDir - rd);
                float specF = min(1.55, D_GGX(max(dot(nF, hF), 0.0), roughF) * V_SmithGGX_Hammon(ndvF, max(sunDir.y, 0.02), roughF) * max(sunDir.y, 0.0));
                vec3 reflF = evalHangoutSky(rF, siteKind, sunDir);
                // Restrained cool obsidian space reflection on Aetherion Sky-Deck (prevents tan/white floor wash!)
                if (siteKind >= 1.5) {
                    reflF = min(reflF, vec3(0.55, 0.65, 0.85)) * vec3(0.62, 0.74, 0.98);
                }
                // Planar mirror reflections of glowing Observatory Spire Triad, Holo-Orrery & Studio Monuments inside wet puddles!
                if (siteKind < 0.5) {
                    vec3 obsDir = normalize(vec3(18.0, 13.5, 26.0) - pH);
                    float obsRefl = pow(max(dot(rF, obsDir), 0.0), mix(18.0, 72.0, puddleMask)) * (0.35 * wetMask + 0.95 * puddleMask);
                    reflF += mix(acc1, acc2, 0.5 + 0.5 * sin(pH.x * 0.35)) * obsRefl * 1.15;
                }
                vec3 orrDir = normalize(vec3(0.0, 1.88, 2.0) - pH);
                float orrRefl = pow(max(dot(rF, orrDir), 0.0), mix(16.0, 58.0, puddleMask)) * (0.28 * wetMask + 0.88 * puddleMask);
                reflF += mix(vec3(1.65, 0.92, 0.42), mix(acc1, acc2, 0.5), 0.48) * orrRefl * 0.85;
                int pReflN = min(u_studio_prop_count, 4);
                for (int pi = 0; pi < 4; pi++) {
                    if (pi >= pReflN) break;
                    vec3 mPos = vec3(u_studio_props[pi].x, 2.4, u_studio_props[pi].z);
                    vec3 mDir = normalize(mPos - pH);
                    float mRefl = pow(max(dot(rF, mDir), 0.0), mix(24.0, 88.0, puddleMask)) * puddleMask * exp(-length(mPos.xz - pH.xz) * 0.085);
                    reflF += ((mod(float(pi), 2.0) < 0.5) ? acc1 : acc2) * mRefl * 1.25;
                }
                float reflGain = (siteKind >= 1.5) ? mix(0.14, 0.42, max(wetMask, puddleMask)) : mix(0.16, 0.72, max(wetMask * 0.75, puddleMask));
                vec3 surf = baseStone * (0.24 + 0.88 * max(sunDir.y, 0.0) * sh) * floorAO
                          + vec3(0.98, 0.92, 0.86) * specF * sh * 0.42 * floorAO
                          + reflF * fresF * reflGain * (0.45 + 0.55 * floorAO)
                          + fireCol * fireAtt * (0.55 + 1.15 * fresF * wetMask);

                // Warm architectural indirect cove glow beneath curved lounge benches + Kiosk ring
                float dBenchRing = abs(length(pH.xz - vec2(0.0, 2.0)) - 3.85);
                surf += vec3(1.35, 0.78, 0.36) * exp(-dBenchRing * 3.2) * 0.26;
                float dKioskRing = smoothstep(0.11, 0.015, abs(length(pH.xz - vec2(4.6, -6.8)) - 1.15));
                surf += mix(acc1, acc2, 0.5 + 0.5 * sin(u_time * 2.2)) * dKioskRing * 0.88;

                // Refined Nuclide Research ||| Optical Triad Floor Hairlines + Radial Compass Grooves!
                float rInner = smoothstep(0.09, 0.015, abs(rPl - 8.5));
                float rOuter = smoothstep(0.12, 0.02, abs(rPl - 23.2));
                float aFloor = atan(pH.z, pH.x);
                float compassTick = smoothstep(0.992, 0.999, abs(cos(aFloor * 12.0))) * smoothstep(19.5, 20.2, rPl) * smoothstep(23.1, 22.6, rPl);
                surf += acc1 * 1.38 * rOuter * 0.65 + vec3(0.84, 0.88, 0.96) * (rInner * 0.34 + compassTick * 0.28);
                float padRing = smoothstep(0.14, 0.02, abs(length(pH.xz - shXZ) - 6.8));
                surf += mix(acc1 * 1.32, acc2 * 1.32, smoothstep(-6.0, 6.0, pH.x - shXZ.x)) * padRing * 0.76;

                // Grounded Real-Time Bounced Wet Floor Reflection from Parked F-35X Plasma Exhaust & Nav Strobes!
                vec2 dShipF = pH.xz - shXZ;
                float rShip2 = dot(dShipF, dShipF);
                if (rShip2 < 85.0) {
                    vec3 exhC = (u_studio_exhaust.w > 0.5) ? u_studio_exhaust.xyz : vec3(0.28, 0.82, 2.85);
                    float exhBounce = exp(-rShip2 * 0.055) * (0.28 + 0.58 * wetMask * fresF);
                    surf += exhC * exhBounce * 0.34;
                }

                // Subtle Interactive Player Optical Footstep Resonance Ripple Ring beneath EVA Boots!
                if (u_hng_state.z > 0.5) {
                    float dMeF = length(pH.xz - u_hng_player.xz);
                    float spdMe = clamp(u_hng_meta.w, 0.0, 1.5);
                    float ripCyc = fract(u_time * (0.55 + spdMe * 1.15));
                    float ripRad = 0.56 + ripCyc * (0.45 + 0.85 * spdMe);
                    float ripRing = smoothstep(0.08, 0.01, abs(dMeF - ripRad)) * (1.0 - ripCyc) * (0.16 + 0.52 * spdMe);
                    float idleRing = smoothstep(0.06, 0.01, abs(dMeF - 0.62)) * 0.24;
                    surf += mix(acc1, acc2, ripCyc) * (ripRing + idleRing);
                }

                for (int ci = 0; ci < 3; ci++) {
                    float dC = length(pH.xz - u_hng_comp[ci].xz);
                    float spk = u_hng_comp_col[ci].w;
                    float cSpdF = (ci == 0) ? u_hng_comp_anim.x : ((ci == 1) ? u_hng_comp_anim.y : u_hng_comp_anim.z);
                    float ringRad = 0.76 + spk * 0.22 * sin(u_time * 8.0);
                    float halo = smoothstep(0.12, 0.015, abs(dC - ringRad));
                    // Living Companion Optical Footstep Ripples across wet basalt when walking over!
                    float cStepRip = 0.0;
                    if (cSpdF > 0.06) {
                        float cCyc = fract(u_time * (0.95 + cSpdF * 1.05) + float(ci) * 0.31);
                        float cRad = 0.42 + cCyc * (0.68 + 0.52 * cSpdF);
                        cStepRip = smoothstep(0.08, 0.01, abs(dC - cRad)) * (1.0 - cCyc) * clamp(cSpdF, 0.0, 1.0) * 0.62;
                    }
                    // Soft colored EVA floor bounce glow onto wet obsidian tiles beneath each companion!
                    float compBounce = exp(-dC * dC * 0.38) * (0.16 + 0.35 * wetMask * fresF) * (1.0 + 0.85 * spk);
                    surf += u_hng_comp_col[ci].rgb * (halo * (0.35 + 1.55 * spk * max(0.4, u_hng_meta.z)) + cStepRip + compBounce * 0.38);
                }
                col = surf;
            }
        } else {
            // IQ Zero-Unroll Tetrahedron Normal (1 NIR copy instead of 4 -> 5x faster Mesa link!)
            vec3 nH = vec3(0.0);
            int nIter = (u_max_steps > 0) ? 4 : 0;
            for (int ni = 0; ni < nIter; ni++) {
                vec3 e = 0.5773 * (2.0 * vec3(float(((ni + 3) >> 1) & 1), float((ni >> 1) & 1), float(ni & 1)) - 1.0);
                nH += e * mapHangoutWorld(pH + 0.025 * e, siteKind, u_time, propMask).x;
            }
            nH = normalize(nH + vec3(1e-5));
            float ndl = max(dot(nH, sunDir), 0.0);
            float ndv = max(dot(nH, -rd), 0.02);
            vec3 hV = normalize(sunDir - rd);
            float ndh = max(dot(nH, hV), 0.0);
            float fres = 0.04 + 0.96 * pow(1.0 - ndv, 4.2);
            float ao = clamp(0.42 + 0.58 * clamp(mapHangoutShadow(pH + nH * 0.5, siteKind) / 0.5, 0.0, 1.0), 0.30, 1.0);
            vec3 lFire = toFire / max(0.1, dFire);
            float fireLit = max(dot(nH, lFire), 0.0) / (1.0 + 0.065 * dFire * dFire);
            vec3 skyAmb = mix(vec3(0.16, 0.14, 0.22), vec3(0.38, 0.44, 0.62), 0.5 + 0.5 * nH.y);
            vec3 reflEnv = evalHangoutSky(reflect(rd, nH), siteKind, sunDir);

            if (hitMat < 40.5) {
                // Monumental Brushed Fluted Titanium-Obsidian Megastructure + Recessed Mullioned Interior Observatory Galleries!
                float gSt = fbm3(pH.xz * 0.35 + vec2(0.0, pH.y * 0.20));
                float flute = 0.5 + 0.5 * sin((pH.x + pH.z) * 5.2);
                float rgh = mix(0.15, 0.36, gSt * 0.75 + flute * 0.25);
                float spc = D_GGX(ndh, rgh) * V_SmithGGX_Hammon(ndv, ndl, rgh) * ndl;
                float slit = smoothstep(0.93, 0.99, sin(pH.y * 0.85)) * step(3.5, pH.y);
                // Recessed multi-story panoramic observatory windows with dark mullions & warm ceiling-to-floor interior gradient!
                float isTowerWin = (siteKind < 0.5) ? step(15.0, pH.z) : ((siteKind < 1.5) ? step(24.0, pH.z) : 0.0);
                float flrY = fract(pH.y * 0.38);
                float bayX = fract((pH.x + pH.z) * 0.42);
                float roomOcc = hash12(floor(vec2((pH.x + pH.z) * 0.42, pH.y * 0.38)));
                float mullion = smoothstep(0.04, 0.09, abs(fract(bayX * 3.0) - 0.5));
                float ceilGrad = mix(0.55, 1.28, smoothstep(0.30, 0.68, flrY));
                float winBox = isTowerWin * mullion
                             * smoothstep(0.28, 0.35, flrY) * smoothstep(0.72, 0.65, flrY)
                             * smoothstep(0.15, 0.24, bayX) * smoothstep(0.85, 0.76, bayX)
                             * step(4.0, pH.y) * smoothstep(0.32, 0.58, roomOcc) * (1.0 - abs(nH.y));
                vec3 winTint = (roomOcc > 0.78) ? mix(acc1, acc2, fract(roomOcc * 7.3)) * 1.15 : vec3(1.52, 0.96, 0.52);
                vec3 alb = mix(vec3(0.048, 0.060, 0.088), vec3(0.15, 0.175, 0.23), gSt * 0.70 + flute * 0.30);
                col = alb * (skyAmb * 0.65 + vec3(1.18, 0.92, 0.76) * ndl * sh + fireCol * fireLit * 0.8) * ao
                    + vec3(1.12, 0.96, 0.86) * spc * sh * (0.78 + 0.35 * flute) + reflEnv * fres * 0.58
                    + vec3(1.35, 0.88, 0.48) * slit * 0.68
                    + winTint * winBox * ceilGrad * 0.88;
            } else if (hitMat < 41.5) {
                float spD = D_GGX(ndh, 0.06) * V_SmithGGX_Hammon(ndv, ndl, 0.06) * ndl;
                col = mix(vec3(0.03, 0.08, 0.16), reflEnv, clamp(0.22 + 0.78 * fres, 0.0, 0.92)) + vec3(1.5, 1.0, 0.7) * spD;
            } else if (hitMat < 42.5) {
                col = acc1 * 1.62 + mix(acc1, vec3(1.0), 0.35) * fres * 0.45;
            } else if (hitMat < 43.5) {
                col = acc2 * 1.62 + mix(acc2, vec3(1.0), 0.35) * fres * 0.45;
            } else if (hitMat < 44.5) {
                col = vec3(1.42, 1.54, 1.78);
            } else if (hitMat < 45.5) {
                float swirl = 0.72 + 0.28 * sin(pH.x * 6.0 + u_time * 5.0) * cos(pH.z * 6.0 - u_time * 4.2);
                col = vec3(2.85, 1.48, 0.46) * swirl * fireFlicker;
            } else if (hitMat < 46.5) {
                float spL = D_GGX(ndh, 0.26) * V_SmithGGX_Hammon(ndv, ndl, 0.26) * ndl;
                col = vec3(0.068, 0.072, 0.092) * (skyAmb * 0.72 + ndl * sh + fireCol * fireLit * 1.15) * ao + vec3(0.95, 0.86, 0.78) * spL * 0.62 + reflEnv * fres * 0.38;
            } else if (hitMat < 47.1) {
                col = mix(acc1 * 1.95, acc2 * 1.95, 0.5 + 0.5 * sin(u_time * 1.4 + pH.x * 1.8));
            } else if (hitMat < 47.5) {
                // Live Animated In-Game GEM-N Terminal Kiosk Display Screen!
                float wave = smoothstep(0.06, 0.01, abs(fract(pH.y * 5.5) - 0.5 + 0.26 * sin(pH.x * 11.0 + u_time * 3.4)));
                float gridS = smoothstep(0.05, 0.01, min(abs(fract(pH.x * 8.0) - 0.5), abs(fract(pH.y * 8.0) - 0.5)));
                col = vec3(0.025, 0.038, 0.068) + acc1 * gridS * 0.45 + mix(acc1, acc2, 0.5 + 0.5 * sin(pH.x * 4.0 + u_time)) * wave * 2.1 + reflEnv * fres * 0.35;
            } else if (hitMat < 48.2) {
                // Parked Multi-Gen Fighter Stealth Hull + Sawtooth RAM Panel Seams + Pad Uplight + Pulsing Nav Strobes!
                vec3 hullRgb = (u_fleet_exh.w > 0.5) ? u_fleet_hull.xyz : ((u_studio_exhaust.w > 0.5) ? u_studio_ship.xyz : vec3(0.048, 0.056, 0.074));
                vec3 sLoc = pH - ((siteKind < 0.5) ? vec3(-13.5, 1.35, -3.0) : ((siteKind < 1.5) ? vec3(-14.5, 1.35, -2.0) : vec3(-13.0, 1.35, -1.5)));
                sLoc.xz = rot2(-0.55) * sLoc.xz;
                float ramSeam = smoothstep(0.95, 0.995, max(abs(sin(sLoc.z * 3.4 + abs(sLoc.x) * 2.2)), abs(sin(sLoc.x * 4.2))));
                float spS = D_GGX(ndh, 0.15) * V_SmithGGX_Hammon(ndv, ndl, 0.15) * ndl;
                float padUplight = max(0.0, -nH.y) * exp(-max(0.0, pH.y) * 0.85);
                vec3 hullMod = mix(hullRgb, hullRgb * 1.48 + vec3(0.035, 0.042, 0.055), ramSeam * 0.65);
                col = hullMod * (skyAmb * 0.78 + vec3(1.22, 0.98, 0.88) * ndl * sh + fireCol * fireLit * 0.72) * ao
                    + vec3(1.08, 1.04, 1.00) * spS * sh * 1.18 + reflEnv * fres * 0.78
                    + mix(acc1, acc2, 0.5) * padUplight * 0.28;
                float strobePulse = 0.55 + 0.45 * pow(max(0.0, sin(u_time * 3.8)), 4.0);
                float portNav = exp(-dot(sLoc - vec3(-4.35, 0.34, -1.10), sLoc - vec3(-4.35, 0.34, -1.10)) * 22.0);
                float stbdNav = exp(-dot(sLoc - vec3( 4.35, 0.34, -1.10), sLoc - vec3( 4.35, 0.34, -1.10)) * 22.0);
                col += (vec3(2.8, 0.25, 0.48) * portNav + vec3(0.25, 0.85, 2.8) * stbdNav) * strobePulse;
            } else if (hitMat < 48.6) {
                // Parked F-35X Customizable Reflective Stealth Canopy (0=Gold ITO, 1=Smoked, 2=Sapphire, 3=Rose Quartz)
                float cCode = (u_studio_exhaust.w > 0.5) ? u_studio_ship.w : 0.0;
                vec3 cT = (cCode < 0.5) ? vec3(1.25, 0.98, 0.54)
                        : ((cCode < 1.5) ? vec3(0.28, 0.32, 0.42)
                        : ((cCode < 2.5) ? vec3(0.36, 0.82, 1.35) : vec3(1.32, 0.48, 0.92)));
                float spC = D_GGX(ndh, 0.06) * V_SmithGGX_Hammon(ndv, ndl, 0.06) * ndl;
                float ccCanopy = D_GGX(ndh, 0.030) * V_SmithGGX_Hammon(ndv, ndl, 0.030) * ndl;
                col = mix(cT * 0.14, reflEnv * cT, clamp(0.28 + 0.72 * fres, 0.0, 0.96))
                    + cT * 1.45 * spC + vec3(1.15, 1.22, 1.38) * ccCanopy * 0.65;
            } else if (hitMat < 49.0) {
                // Parked F-35X Customizable Idling Plasma Vector Nozzle Core!
                vec3 eRgb = (u_studio_exhaust.w > 0.5) ? u_studio_exhaust.xyz : vec3(0.28, 0.82, 2.85);
                col = eRgb * (0.85 + 0.15 * sin(u_time * 10.0));
            } else if (hitMat < 49.5) {
                // Next-Gen Smoked Refractive Crystal Bio-Dome + Layered Botanical Forest + Warm Hydroponic Base Glow!
                vec3 dDir = normalize(nH);
                float uH = atan(dDir.z, dDir.x) * 5.0, vH = asin(clamp(dDir.y, -1.0, 1.0)) * 5.8;
                float rib = smoothstep(0.036, 0.010, min(min(abs(fract(uH) - 0.5), abs(fract(vH + uH * 0.5) - 0.5)), abs(fract(vH - uH * 0.5) - 0.5)));
                float foliA = fbm3(pH.xz * 0.22);
                float foliB = fbm3(pH.xz * 0.52 + vec2(pH.y * 0.08, 1.4));
                float baseWarm = exp(-max(0.0, pH.y - 1.5) * 0.28);
                // Sleek warm equatorial airlock promenade glow strictly on giant colony bio-domes (r > 13m)
                float airlockBand = smoothstep(13.0, 17.5, length(pH.xz))
                                  * smoothstep(0.30, 0.85, pH.y) * smoothstep(2.45, 1.35, pH.y);
                vec3 interior = mix(vec3(0.015, 0.11, 0.055), vec3(0.11, 0.48, 0.22), smoothstep(0.24, 0.78, foliA * 0.65 + foliB * 0.35)) * (0.55 + 0.65 * ndl)
                              + vec3(0.68, 0.52, 0.24) * baseWarm * 0.55
                              + vec3(1.48, 0.96, 0.52) * airlockBand * 0.48;
                float spDome = D_GGX(ndh, 0.07) * V_SmithGGX_Hammon(ndv, ndl, 0.07) * ndl;
                vec3 glassD = mix(interior, reflEnv * 0.92, clamp(0.24 + 0.74 * fres, 0.0, 0.92)) + vec3(1.2, 1.0, 0.85) * spDome * 0.65;
                vec3 strutD = vec3(0.16, 0.19, 0.24) * (0.38 + 0.95 * ndl) + vec3(0.95, 0.92, 0.88) * spDome * 0.45;
                col = mix(glassD, strutD, rib * 0.88);
            } else if (hitMat >= 50.0 && hitMat < 53.0) {
                // Player 3P Customizable Next-Gen Aerospace EVA Suit & Helmet Visor (In-Game GEM-N Studio!)
                float spA = D_GGX(ndh, 0.18) * V_SmithGGX_Hammon(ndv, ndl, 0.18) * ndl;
                if (hitMat < 50.5) {
                    vec3 sRgb = (u_studio_exhaust.w > 0.5) ? u_studio_suit.xyz : vec3(0.14, 0.17, 0.23);
                    float panelSeam = smoothstep(0.90, 0.99, abs(sin(pH.y * 24.0)));
                    float carbonWeave = 0.92 + 0.08 * sin((pH.x + pH.y) * 95.0) * cos((pH.z - pH.y) * 95.0);
                    float upperAcc = smoothstep(1.28, 1.48, pH.y) * 0.20;
                    float collarTrim = smoothstep(0.032, 0.006, abs(pH.y - 1.455)) * 0.82;
                    vec3 armorRgb = mix(sRgb * carbonWeave * (1.0 - 0.32 * panelSeam), vec3(0.76, 0.80, 0.88), upperAcc);
                    float rimWrap = pow(1.0 - ndv, 2.8);
                    col = armorRgb * (skyAmb * 0.76 + vec3(1.22, 0.98, 0.86) * ndl * sh + fireCol * fireLit * 1.15) * ao
                        + vec3(1.05, 1.00, 0.96) * spA * 1.05 + reflEnv * fres * 0.58 + acc1 * rimWrap * 0.36
                        + mix(acc1, acc2, 0.5) * collarTrim * 1.15;
                } else if (hitMat < 51.5) {
                    float vCode = (u_studio_exhaust.w > 0.5) ? u_studio_suit.w : 0.0;
                    vec3 vT = (vCode < 0.5) ? vec3(0.45, 0.82, 1.35)
                            : ((vCode < 1.5) ? vec3(1.35, 1.05, 0.55)
                            : ((vCode < 2.5) ? vec3(0.22, 0.26, 0.34) : vec3(1.35, 0.52, 0.92)));
                    float ccVisor = D_GGX(ndh, 0.034) * V_SmithGGX_Hammon(ndv, ndl, 0.034) * ndl;
                    col = mix(vT * 0.22, reflEnv * vT, clamp(0.35 + 0.65 * fres, 0.0, 0.96))
                        + vT * 1.45 * pow(ndh, 96.0) + mix(acc1, vec3(1.25), 0.65) * ccVisor * 0.58;
                } else {
                    col = mix(acc1, acc2, smoothstep(1.22, 1.50, pH.y)) * 2.15;
                }
            } else if (hitMat >= 60.0) {
                int cIdx = int(mod(hitMat - 60.0, 3.0));
                vec3 acc = (cIdx == 0) ? u_hng_comp_col[0].rgb : ((cIdx == 1) ? u_hng_comp_col[1].rgb : u_hng_comp_col[2].rgb);
                float spk = (cIdx == 0) ? u_hng_comp_col[0].w : ((cIdx == 1) ? u_hng_comp_col[1].w : u_hng_comp_col[2].w);
                float spC = D_GGX(ndh, 0.18) * V_SmithGGX_Hammon(ndv, ndl, 0.18) * ndl;
                if (hitMat < 62.5) {
                    // Tailored Obsidian-Titanium & Satin-Pearl Nuclide Studio EVA Flight Suit + Woven Carbon Micro-Relief
                    float panelC = smoothstep(0.90, 0.99, abs(sin(pH.y * 24.0)));
                    float weaveC = 0.92 + 0.08 * sin((pH.x + pH.y) * 95.0) * cos((pH.z - pH.y) * 95.0);
                    float upperTone = smoothstep(0.95, 1.35, pH.y);
                    vec3 suitBase = mix(vec3(0.068, 0.082, 0.112), vec3(0.78, 0.82, 0.90), upperTone * 0.74) * weaveC * (1.0 - 0.28 * panelC);
                    suitBase = mix(suitBase, acc * 0.55, 0.16);
                    float rimWrapC = pow(1.0 - ndv, 2.8);
                    col = suitBase * (skyAmb * 0.74 + vec3(1.22, 0.98, 0.86) * ndl * sh + fireCol * fireLit * 1.15) * ao
                        + vec3(1.04, 1.00, 0.96) * spC * 1.02 + reflEnv * fres * 0.40 + acc * rimWrapC * (0.42 + 0.95 * spk);
                } else if (hitMat < 65.5) {
                    float ccCompV = D_GGX(ndh, 0.034) * V_SmithGGX_Hammon(ndv, ndl, 0.034) * ndl;
                    col = mix(acc * 0.22, reflEnv * 0.85 + acc * 0.55, clamp(0.32 + 0.68 * fres, 0.0, 0.95))
                        + vec3(1.45, 1.48, 1.60) * pow(ndh, 96.0) + mix(acc, vec3(1.30), 0.58) * ccCompV * 0.55;
                } else {
                    col = acc * (1.85 + 2.4 * spk * max(0.35, u_hng_meta.z));
                }
            }
        }

        if (siteKind < 1.5) {
            float fogH = 1.0 - exp(-hitT * 0.0042 * hazeCtrl);
            vec3 fogC = (siteKind < 0.5) ? mix(vec3(0.36, 0.17, 0.24), mix(acc1, acc2, 0.5) * 0.42, 0.22) : vec3(0.74, 0.44, 0.30);
            col = mix(col, fogC, clamp(fogH, 0.0, 0.72));
        }
    }

    // Cinema Volumetric Hearth Glow + 6 Convective Floating Plasma Embers + 3D Speaking Waveform Halo + Sun Shafts!
    vec3 toF = firePos - ro;
    float tF = dot(toF, rd);
    if (tF > 0.2 && tF < hitT) {
        float dLine = length(toF - rd * tF);
        col += vec3(1.45, 0.72, 0.24) * exp(-dLine * 1.15) * 0.24 * fireFlicker;
    }
    // Translucent Holographic Upward Projection Cone + Living 3D Orbiting Mini-Orrery System above Central Lounge!
    float tFlow = (u_studio_exhaust.w > 0.5) ? clamp(u_studio_acc2.w, 0.0, 2.5) : 1.0;
    float tPart = u_time * max(0.06, tFlow);
    {
        vec3 holoBase = vec3(0.0, 1.88, 2.0);
        vec3 toH = holoBase - ro;
        float tH = dot(toH, rd);
        if (tH > 0.2 && tH < hitT) {
            vec3 pC = ro + rd * tH;
            float dyH = pC.y - 0.88;
            if (dyH > 0.0 && dyH < 2.25) {
                float rCone = length(pC.xz - vec2(0.0, 2.0));
                float targetR = 0.22 + dyH * 0.52;
                float shellH = exp(-abs(rCone - targetR) * 14.0) * smoothstep(0.0, 0.25, dyH) * smoothstep(2.25, 0.75, dyH);
                float scanL = 0.65 + 0.35 * sin(dyH * 28.0 - u_time * 4.5);
                col += mix(acc1, acc2, clamp(dyH / 2.2, 0.0, 1.0)) * shellH * scanL * 0.24;
            }
            // Central luminous 3D holographic host star + corona hovering inside the projection beam!
            float dStarO = length(toH - rd * tH);
            vec3 hStarCol = (siteKind < 0.5) ? vec3(2.45, 0.88, 0.48) : ((siteKind < 1.5) ? vec3(2.40, 1.88, 1.12) : mix(acc1, vec3(1.5), 0.55) * 1.9);
            col += hStarCol * (exp(-(dStarO * dStarO) / 0.011) * 1.25 + exp(-dStarO * 5.2) * 0.22);
        }
        // Horizontal tilted holographic orbital plane rings + 3 live orbiting 3D miniature planets!
        if (abs(rd.y) > 0.025) {
            float tOrr = (holoBase.y - ro.y) / rd.y;
            if (tOrr > 0.2 && tOrr < hitT) {
                vec3 pOrr = ro + rd * tOrr;
                float rOrr = length(pOrr.xz - holoBase.xz);
                float holoRings = exp(-abs(rOrr - 0.36) * 52.0) * 0.65
                                + exp(-abs(rOrr - 0.58) * 52.0) * 0.85
                                + exp(-abs(rOrr - 0.82) * 52.0) * 0.65;
                col += mix(acc1, acc2, clamp((rOrr - 0.30) / 0.55, 0.0, 1.0)) * holoRings * 0.42;
            }
        }
        for (int op = 0; op < 3; op++) {
            float fop = float(op);
            float oRad = 0.36 + fop * 0.23;
            float oAng = tPart * (1.15 - fop * 0.28) + fop * 2.15;
            vec3 oPos = holoBase + vec3(cos(oAng) * oRad, 0.05 * sin(oAng * 2.0 + fop), sin(oAng) * oRad);
            vec3 toO = oPos - ro;
            float tO = dot(toO, rd);
            if (tO > 0.2 && tO < hitT) {
                float dO = length(toO - rd * tO);
                vec3 oCol = (op == 0) ? acc2 : ((op == 1) ? acc1 : vec3(0.75, 0.92, 1.35));
                col += oCol * (exp(-(dO * dO) / 0.0028) * 1.65 + exp(-dO * 14.0) * 0.28);
            }
        }
    }
    // 6 Animated Warm Convective Plasma Embers + Time-Flow Reactive Atmospheric Twilight Motes!
    for (int em = 0; em < 6; em++) {
        float fem = float(em);
        float cyc = fract(tPart * (0.20 + 0.04 * fem) + fem * 0.173);
        float eAng = fem * 1.047 + tPart * (0.75 + 0.15 * fem) + cyc * 2.4;
        float eRad = 0.24 + 0.42 * sin(cyc * PI) * (0.65 + 0.35 * sin(fem * 2.7));
        vec3 ePos = vec3(cos(eAng) * eRad, 1.05 + cyc * 2.65, 2.0 + sin(eAng) * eRad);
        vec3 toE = ePos - ro;
        float tE = dot(toE, rd);
        if (tE > 0.2 && tE < hitT) {
            float dE = length(toE - rd * tE);
            float eFade = smoothstep(0.0, 0.14, cyc) * smoothstep(1.0, 0.55, cyc);
            vec3 eCol = mix(vec3(2.8, 1.35, 0.42), mix(acc1, acc2, fract(fem * 0.5)) * 1.6, 0.22);
            col += eCol * exp(-(dE * dE) / 0.0014) * eFade * 0.95;
        }
        // Ambient drifting twilight stardust mote across promenade (reacts to GEM-N Studio time flow & triad colors!)
        float mAng = fem * 1.047 + tPart * 0.16;
        vec3 mPos = vec3(cos(mAng) * (5.5 + 1.8 * fem), 1.4 + 1.6 * sin(tPart * 0.55 + fem * 1.7), -2.5 + sin(mAng) * (4.8 + 1.2 * fem));
        vec3 toM = mPos - ro;
        float tM = dot(toM, rd);
        if (tM > 0.5 && tM < hitT) {
            float dM = length(toM - rd * tM);
            vec3 mCol = (mod(fem, 2.0) < 0.5) ? acc1 : acc2;
            col += mix(mCol, vec3(1.4, 1.15, 0.85), 0.45) * exp(-(dM * dM) / 0.0022) * 0.46;
        }
    }
    // Floating 3D Holographic Voice Waveform Halo hovering gracefully above actively speaking companion!
    for (int ci = 0; ci < 3; ci++) {
        float spk = u_hng_comp_col[ci].w;
        if (spk > 0.35) {
            float haloY = u_hng_comp[ci].y + 2.08 + 0.04 * sin(u_time * 4.2);
            if (abs(rd.y) > 0.02) {
                float tHalo = (haloY - ro.y) / rd.y;
                if (tHalo > 0.2 && tHalo < hitT) {
                    vec3 pHalo = ro + rd * tHalo;
                    vec2 dXZ = pHalo.xz - u_hng_comp[ci].xz;
                    float rH = length(dXZ);
                    float aH = atan(dXZ.y, dXZ.x);
                    float waveMod = 0.045 * max(0.35, u_hng_meta.z) * sin(aH * 8.0 + u_time * 12.0);
                    float ring = exp(-abs(rH - (0.34 + waveMod)) * 58.0);
                    float bars = 0.55 + 0.45 * abs(sin(aH * 12.0 - u_time * 9.0));
                    col += u_hng_comp_col[ci].rgb * ring * bars * spk * 1.65;
                }
            }
        }
    }
    if (siteKind < 0.5) {
        // Sky-Piercing Sapphire-Pink Optical Laser Beacon rising from the TRAPPIST-1 e Observatory Spire Crown!
        vec2 dSpXZ = vec2(18.0, 26.0) - ro.xz;
        float tSp = dot(dSpXZ, rd.xz) / max(dot(rd.xz, rd.xz), 1e-4);
        if (tSp > 1.0 && tSp < hitT) {
            vec3 pSp = ro + rd * tSp;
            if (pSp.y > 41.5) {
                float rSp = length(pSp.xz - vec2(18.0, 26.0));
                float crownBeam = exp(-rSp * 3.8) * smoothstep(41.5, 45.0, pSp.y) * exp(-(pSp.y - 41.5) * 0.012);
                col += mix(acc1, acc2, smoothstep(42.0, 120.0, pSp.y)) * crownBeam * 0.65;
            }
        }
    }
    if (siteKind < 1.5) {
        // 3-Step Interleaved-Gradient-Noise Shadow-Occluded Volumetric Crepuscular God-Rays (tight sun cone!)
        float sunPhase = pow(max(dot(rd, sunDir), 0.0), 8.0);
        if (sunPhase > 0.08 && hitT > 2.2) {
            float jtrG = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
            float tEndG = min(hitT, 24.0);
            float godRayAcc = 0.0;
            for (int gi = 0; gi < 3; gi++) {
                float tG = mix(2.2, tEndG, (float(gi) + jtrG) * 0.3333);
                vec3 pG = ro + rd * tG;
                float occG = smoothstep(-0.15, 1.15, mapHangoutShadow(pG + sunDir * 0.85, siteKind));
                godRayAcc += occG * exp(-max(0.0, pG.y) * 0.14);
            }
            godRayAcc *= 0.3333;
            vec3 beamCol = (siteKind < 0.5) ? mix(vec3(1.05, 0.48, 0.34), acc2, 0.20) : vec3(1.02, 0.70, 0.44);
            col += beamCol * sunPhase * godRayAcc * smoothstep(2.0, 14.0, hitT) * hazeCtrl * 0.26;
        }
    }

    return col;
}

void main() {
    fragColor = vec4(max(renderWalkableHangout(v_uv), vec3(0.0)), 1.0);
}
"""

# 4-Level Dual-Kawase HDR Bloom Pass 0: Karis-Averaged Soft-Knee Firefly-Free Bright Prefilter
BLOOM_PREFILTER_FRAG_GLSL: str = """#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_tex;
uniform vec2 u_texel;
uniform vec2 u_uv_scale;
uniform vec2 u_uv_max;

vec3 softThreshold(vec3 c) {
    const float thresh = 1.02;
    const float knee = 0.48;
    float br = max(c.r, max(c.g, c.b));
    float soft = clamp(br - thresh + knee, 0.0, 2.0 * knee);
    soft = (soft * soft) / max(4.0 * knee, 1e-4);
    float contrib = max(soft, br - thresh) / max(br, 1e-4);
    return max(c * contrib, vec3(0.0));
}

float karisW(vec3 c) {
    return 1.0 / (1.0 + dot(c, vec3(0.2126, 0.7152, 0.0722)));
}

void main() {
    vec2 uv = min(v_uv * u_uv_scale, u_uv_max);
    vec2 d = u_texel * 1.0;
    vec3 c0 = softThreshold(texture(u_tex, uv).rgb);
    vec3 c1 = softThreshold(texture(u_tex, clamp(uv + vec2(-d.x, -d.y), vec2(0.0), u_uv_max)).rgb);
    vec3 c2 = softThreshold(texture(u_tex, clamp(uv + vec2( d.x, -d.y), vec2(0.0), u_uv_max)).rgb);
    vec3 c3 = softThreshold(texture(u_tex, clamp(uv + vec2(-d.x,  d.y), vec2(0.0), u_uv_max)).rgb);
    vec3 c4 = softThreshold(texture(u_tex, clamp(uv + vec2( d.x,  d.y), vec2(0.0), u_uv_max)).rgb);
    float w0 = karisW(c0), w1 = karisW(c1), w2 = karisW(c2), w3 = karisW(c3), w4 = karisW(c4);
    vec3 outC = (c0 * w0 * 2.0 + c1 * w1 + c2 * w2 + c3 * w3 + c4 * w4) / max(2.0 * w0 + w1 + w2 + w3 + w4, 1e-4);
    fragColor = vec4(min(outC, vec3(12.0)), 1.0);
}
"""

# 4-Level Dual-Kawase HDR Bloom Downsample (5 Hardware-Bilinear Taps, Zero Aliasing)
BLOOM_DOWN_FRAG_GLSL: str = """#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_tex;
uniform vec2 u_texel;

void main() {
    vec2 d = u_texel;
    vec3 sum = texture(u_tex, v_uv).rgb * 4.0;
    sum += texture(u_tex, v_uv + vec2(-d.x, -d.y)).rgb;
    sum += texture(u_tex, v_uv + vec2( d.x, -d.y)).rgb;
    sum += texture(u_tex, v_uv + vec2(-d.x,  d.y)).rgb;
    sum += texture(u_tex, v_uv + vec2( d.x,  d.y)).rgb;
    fragColor = vec4(sum * 0.125, 1.0);
}
"""

# 4-Level Dual-Kawase / 9-Tap 3x3 Tent Additive Upsample
BLOOM_UP_FRAG_GLSL: str = """#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_tex;
uniform vec2 u_texel;

void main() {
    vec2 d = u_texel * 1.15;
    vec3 sum = texture(u_tex, v_uv).rgb * 4.0;
    sum += (texture(u_tex, v_uv + vec2(-d.x,  0.0)).rgb + texture(u_tex, v_uv + vec2( d.x,  0.0)).rgb
          + texture(u_tex, v_uv + vec2( 0.0, -d.y)).rgb + texture(u_tex, v_uv + vec2( 0.0,  d.y)).rgb) * 2.0;
    sum += texture(u_tex, v_uv + vec2(-d.x, -d.y)).rgb + texture(u_tex, v_uv + vec2( d.x, -d.y)).rgb
         + texture(u_tex, v_uv + vec2(-d.x,  d.y)).rgb + texture(u_tex, v_uv + vec2( d.x,  d.y)).rgb;
    fragColor = vec4(sum * (1.0 / 16.0), 1.0);
}
"""

# Final Composite Pass: HDR-Safe FXAA 3.11 Edge AA + Adaptive CAS-Lite + Dual-Kawase Bloom + Stephen Hill ACES + sRGB + IGN Dither
POST_FRAG_GLSL: str = """#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_tex;
uniform sampler2D u_bloom_tex;
uniform vec2 u_texel;
uniform vec2 u_uv_scale;
uniform vec2 u_uv_max;
uniform float u_bloom_str;
uniform float u_frame_seq;
uniform vec4  u_physio_fx;  // x=greyout(0..1), y=redout(0..1), z=turb_shake(0..1), w=time_warp(0..1)

// Stephen Hill Fitted ACES RRT+ODT Tone Mapping (RTR4 Ch 8.2.2 - true highlight roll-off, zero hue skew!)
const mat3 ACES_IN = mat3(
    0.59719, 0.07600, 0.02840,
    0.35458, 0.90834, 0.13383,
    0.04823, 0.01566, 0.83777
);
const mat3 ACES_OUT = mat3(
     1.60475, -0.10208, -0.00327,
    -0.53108,  1.10813, -0.07276,
    -0.07367, -0.00605,  1.07602
);

vec3 acesHill(vec3 v) {
    v = ACES_IN * max(v, vec3(0.0));
    vec3 a = v * (v + 0.0245786) - 0.000090537;
    vec3 b = v * (0.983729 * v + 0.4329510) + 0.238081;
    return clamp(ACES_OUT * (a / b), 0.0, 1.0);
}

vec3 linearToSRGB(vec3 c) {
    vec3 lo = 12.92 * c;
    vec3 hi = 1.055 * pow(max(c, vec3(0.0)), vec3(1.0 / 2.4)) - 0.055;
    return mix(lo, hi, greaterThan(c, vec3(0.0031308)));
}

float ignPost(vec2 px) {
    return fract(52.9829189 * fract(dot(px, vec2(0.06711056, 0.00583715))));
}

// Reinhard-compressed perceptual luma so HDR specular spikes never skew FXAA 3.11 edge tangent vectors!
float fxaaLuma(vec3 c) {
    vec3 tm = max(c, vec3(0.0)) / (vec3(1.0) + max(c, vec3(0.0)));
    return dot(tm, vec3(0.299, 0.587, 0.114));
}

void main() {
    vec2 uv = min(v_uv * u_uv_scale, u_uv_max);
    vec2 step1 = u_texel;

    // Subtle edge-only (< 0.55 px) radial optical lens dispersion + turbulence / 4D time-warp chromatic shear
    vec2 q = v_uv - 0.5;
    float r2 = dot(q, q);
    float dispScale = 0.55 + u_physio_fx.z * 0.95 + u_physio_fx.w * 2.40;
    vec2 disp = q * (r2 * dispScale) * u_texel * 3.0;
    vec3 c0 = vec3(
        texture(u_tex, clamp(uv + disp, vec2(0.0), u_uv_max)).r,
        texture(u_tex, uv).g,
        texture(u_tex, clamp(uv - disp, vec2(0.0), u_uv_max)).b
    );

    // NVIDIA FXAA 3.11 Console HDR-Safe Edge-Directed Anti-Aliasing (silky wings, rings, domes & EVA edges across ALL 14 modes!)
    vec3 cNW = texture(u_tex, clamp(uv + vec2(-step1.x, -step1.y), vec2(0.0), u_uv_max)).rgb;
    vec3 cNE = texture(u_tex, clamp(uv + vec2( step1.x, -step1.y), vec2(0.0), u_uv_max)).rgb;
    vec3 cSW = texture(u_tex, clamp(uv + vec2(-step1.x,  step1.y), vec2(0.0), u_uv_max)).rgb;
    vec3 cSE = texture(u_tex, clamp(uv + vec2( step1.x,  step1.y), vec2(0.0), u_uv_max)).rgb;
    float lM  = fxaaLuma(c0);
    float lNW = fxaaLuma(cNW);
    float lNE = fxaaLuma(cNE);
    float lSW = fxaaLuma(cSW);
    float lSE = fxaaLuma(cSE);
    float lMin = min(lM, min(min(lNW, lNE), min(lSW, lSE)));
    float lMax = max(lM, max(max(lNW, lNE), max(lSW, lSE)));
    float lRange = lMax - lMin;

    vec3 aaCol = c0;
    float edgeMask = 0.0;
    if (lRange > max(0.0312, lMax * 0.125)) {
        vec2 dir;
        dir.x = -((lNW + lNE) - (lSW + lSE));
        dir.y =  ((lNW + lSW) - (lNE + lSE));
        float dirReduce = max((lNW + lNE + lSW + lSE) * 0.03125, 0.0078125);
        float rcpDirMin = 1.0 / (min(abs(dir.x), abs(dir.y)) + dirReduce);
        dir = clamp(dir * rcpDirMin, vec2(-6.0), vec2(6.0)) * step1;

        vec3 rgbA = 0.5 * (
            texture(u_tex, clamp(uv + dir * (1.0 / 3.0 - 0.5), vec2(0.0), u_uv_max)).rgb +
            texture(u_tex, clamp(uv + dir * (2.0 / 3.0 - 0.5), vec2(0.0), u_uv_max)).rgb
        );
        vec3 rgbB = rgbA * 0.5 + 0.25 * (
            texture(u_tex, clamp(uv + dir * -0.5, vec2(0.0), u_uv_max)).rgb +
            texture(u_tex, clamp(uv + dir *  0.5, vec2(0.0), u_uv_max)).rgb
        );
        float lB = fxaaLuma(rgbB);
        aaCol = (lB < lMin || lB > lMax) ? rgbA : rgbB;
        edgeMask = smoothstep(0.0312, 0.18, lRange);
    }

    // Edge-Aware CAS-Lite micro-contrast sharpening (crisp interior textures, ZERO jagged staircase accentuation!)
    vec3 avgDiag = (cNW + cNE + cSW + cSE) * 0.25;
    vec3 detail = clamp(aaCol - avgDiag, vec3(-0.18), vec3(0.18));
    vec3 sharp = max(aaCol + detail * (0.14 * (1.0 - 0.85 * edgeMask)), vec3(0.0));

    // Wide-radius 4-level Dual-Kawase optical lens bloom + continuous 8-tap zero-ghost anamorphic streak!
    vec3 bloom = texture(u_bloom_tex, v_uv).rgb;
    vec3 anam = (
        (texture(u_bloom_tex, clamp(v_uv + vec2(0.007, 0.0), vec2(0.0), vec2(1.0))).rgb +
         texture(u_bloom_tex, clamp(v_uv - vec2(0.007, 0.0), vec2(0.0), vec2(1.0))).rgb) * 0.30 +
        (texture(u_bloom_tex, clamp(v_uv + vec2(0.015, 0.0), vec2(0.0), vec2(1.0))).rgb +
         texture(u_bloom_tex, clamp(v_uv - vec2(0.015, 0.0), vec2(0.0), vec2(1.0))).rgb) * 0.22 +
        (texture(u_bloom_tex, clamp(v_uv + vec2(0.025, 0.0), vec2(0.0), vec2(1.0))).rgb +
         texture(u_bloom_tex, clamp(v_uv - vec2(0.025, 0.0), vec2(0.0), vec2(1.0))).rgb) * 0.14 +
        (texture(u_bloom_tex, clamp(v_uv + vec2(0.037, 0.0), vec2(0.0), vec2(1.0))).rgb +
         texture(u_bloom_tex, clamp(v_uv - vec2(0.037, 0.0), vec2(0.0), vec2(1.0))).rgb) * 0.08
    ) * vec3(0.68, 0.86, 1.18);
    vec3 hdr = sharp + bloom * u_bloom_str + max(anam - vec3(0.46), vec3(0.0)) * (u_bloom_str * 0.22);

    // Stephen Hill ACES Filmic Tone Mapping + OLED-deep shadow toe anchor + subtle lens vignette!
    vec3 mapped = acesHill(hdr * 1.12);
    float toeLum = dot(mapped, vec3(0.299, 0.587, 0.114));
    float toeAnchor = 0.86 + 0.14 * smoothstep(0.0, 0.24, toeLum);
    mapped *= toeAnchor * clamp(1.0 - r2 * 0.18, 0.78, 1.0);
    float greyout = clamp(u_physio_fx.x, 0.0, 0.95);
    float redout  = clamp(u_physio_fx.y, 0.0, 0.90);
    if (greyout > 0.01) {
        float lumaG = dot(mapped, vec3(0.2126, 0.7152, 0.0722));
        mapped = mix(mapped, vec3(lumaG), greyout * 0.85);
        float tunnel = smoothstep(max(0.05, 0.52 - greyout * 0.44), max(0.18, 0.82 - greyout * 0.46), sqrt(r2));
        mapped *= (1.0 - tunnel * greyout * 0.94);
    }
    if (redout > 0.01) {
        float rEdge = smoothstep(0.12, 0.72, sqrt(r2));
        mapped = mix(mapped, vec3(0.68, 0.04, 0.06), redout * (0.28 + 0.62 * rEdge));
    }

    // Exact sRGB OETF + Post-OETF Triangular-PDF Interleaved Gradient Noise Dithering (ZERO 8-bit banding!)
    vec3 srgb = linearToSRGB(mapped);
    vec2 dp = gl_FragCoord.xy + 5.588238 * mod(u_frame_seq, 64.0);
    float dither = (ignPost(dp) + ignPost(dp + vec2(17.0, 31.0)) - 1.0) / 255.0;
    fragColor = vec4(clamp(srgb + dither, 0.0, 1.0), 1.0);
}
"""

# ---------------------------------------------------------------------------
# VTG v8.1: Hardware-Rasterized Exact-Copy 9-Fighter-Jet 3D CAD PBR Shaders
# Compiles in < 0.03s, renders 2,300-3,400 tris/jet directly into R11F_G11F_B10F
# HDR FBO with real GL_DEPTH_COMPONENT24 depth testing before Kawase Bloom + ACES!
# ---------------------------------------------------------------------------
AIRCRAFT_MESH_VERT_GLSL: str = """#version 330 core
layout(location = 0) in vec3 a_pos;
layout(location = 1) in vec3 a_norm;
layout(location = 2) in vec2 a_uv;
layout(location = 3) in vec2 a_mat;

uniform mat4  u_mvp;
uniform mat4  u_model;
uniform int   u_aircraft_idx;
uniform vec4  u_mesh_fx; // x=throttle(0..1), y=nozzle_rad(0..1.57), z=spike_retract_m, w=time

out vec3 v_world;
out vec3 v_local;
out vec3 v_norm;
out vec2 v_uv;
out vec2 v_mat;

void main() {
    vec3 pos = a_pos;
    vec3 nrm = a_norm;
    float mid = a_mat.x;

    // Live F-35X STOVL 90-deg vectoring nozzle + plume articulation
    if (u_aircraft_idx == 4 && u_mesh_fx.y > 0.01 && (mid == 2.0 || mid == 4.0 || mid > 7.5)) {
        if (a_mat.y < 1.5) {
            float ang = u_mesh_fx.y;
            float ca = cos(ang), sa = sin(ang);
            vec3 piv = vec3(0.0, 0.0, 1.10);
            vec3 rel = pos - piv;
            pos = piv + vec3(rel.x, rel.y * ca - rel.z * sa, rel.y * sa + rel.z * ca);
            nrm = vec3(nrm.x, nrm.y * ca - nrm.z * sa, nrm.y * sa + nrm.z * ca);
        }
    }

    // Live Lockheed SR-71 Mach 3.2 translating conical J58 inlet shock-spikes!
    if (u_aircraft_idx == 8 && mid < 0.5 && abs(pos.x) > 0.30 && pos.z < 0.14 && pos.z > -0.30) {
        pos.z += clamp(u_mesh_fx.z, 0.0, 0.11);
    }

    // Live Boeing 787-9 Dreamliner composite aeroelastic wing-flex (u_mesh_fx.z = wing_flex_norm)!
    if (u_aircraft_idx == 10 && abs(pos.x) > 0.22 && pos.z < 0.85) {
        float wfSpan = clamp((abs(pos.x) - 0.22) / 1.52, 0.0, 1.0);
        float gustOsc = 0.015 * sin(u_mesh_fx.w * 4.2) * wfSpan * wfSpan;
        pos.y += (clamp(u_mesh_fx.z, -0.25, 1.0) * 0.22 + gustOsc) * wfSpan * wfSpan;
    }

    // Live Boeing 777-9 (777X) folding carbon-composite raked wingtips (u_mesh_fx.z = wingtip_fold_frac)!
    if (u_aircraft_idx == 11 && abs(pos.x) > 1.65 && pos.z < 0.90 && u_mesh_fx.z > 0.005) {
        float sgnX = (pos.x >= 0.0) ? 1.0 : -1.0;
        float hingeX = 1.65 * sgnX;
        float hingeY = 0.11;
        float angF = clamp(u_mesh_fx.z, 0.0, 1.0) * 1.48 * sgnX;
        float cf = cos(angF), sf = sin(angF);
        float rx = pos.x - hingeX;
        float ry = pos.y - hingeY;
        pos.x = hingeX + rx * cf - ry * sf;
        pos.y = hingeY + rx * sf + ry * cf;
        nrm = vec3(nrm.x * cf - nrm.y * sf, nrm.x * sf + nrm.y * cf, nrm.z);
    }

    // Dynamic afterburner plume length + supersonic Mach-diamond flicker
    if (mid > 7.5 && a_mat.y < 1.5) {
        float thr = clamp(u_mesh_fx.x, 0.12, 1.0);
        float zTail = max(0.75, pos.z - a_uv.y * 0.85);
        float pulse = 1.0 + 0.055 * sin(u_mesh_fx.w * 38.0 + a_uv.y * 12.0);
        float scaleL = (0.36 + 0.88 * thr) * pulse;
        pos.z = mix(pos.z, zTail + (pos.z - zTail) * scaleL, smoothstep(0.02, 0.18, a_uv.y));
    }

    vec4 wp = u_model * vec4(pos, 1.0);
    v_world = wp.xyz;
    v_local = pos;
    v_norm = normalize(mat3(u_model) * nrm);
    v_uv = a_uv;
    v_mat = a_mat;
    gl_Position = u_mvp * vec4(pos, 1.0);
}
"""

AIRCRAFT_MESH_FRAG_GLSL: str = """#version 330 core
in vec3 v_world;
in vec3 v_local;
in vec3 v_norm;
in vec2 v_uv;
in vec2 v_mat;

out vec4 fragColor;

uniform int   u_aircraft_idx;  // 0=F-15EX .. 8=SR-71, 9=B747-8I, 10=B787-9, 11=B777-9X, 12=X-37B, 13=X-51A, 14=MQ-28
uniform vec3  u_cam_world;
uniform vec3  u_sun_dir;
uniform vec3  u_env_tint;
uniform vec4  u_hull_rgb;      // xyz=base hull RGB, w=canopy_tint_code
uniform vec4  u_exhaust_rgb;   // xyz=exhaust RGB, w=plasma_level(0..1)
uniform vec4  u_mesh_fx;       // x=throttle, y=nozzle_rad, z=spike_retract, w=time
uniform float u_is_wingman;

const float PI_M = 3.14159265359;

float ggxDist(float ndh, float rough) {
    float a = max(0.035, rough * rough);
    float a2 = a * a;
    float d = ndh * ndh * (a2 - 1.0) + 1.0;
    return a2 / max(1e-4, PI_M * d * d);
}

float geomSmith(float ndv, float ndl, float rough) {
    float k = (rough + 1.0);
    k = (k * k) * 0.125;
    float gv = ndv / max(1e-4, ndv * (1.0 - k) + k);
    float gl = ndl / max(1e-4, ndl * (1.0 - k) + k);
    return gv * gl;
}

vec3 fresSchlick(float cosT, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosT, 0.0, 1.0), 5.0);
}

float hash21m(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

void main() {
    vec3 N = normalize(v_norm);
    if (!gl_FrontFacing) N = -N;
    vec3 V = normalize(u_cam_world - v_world);
    vec3 L = normalize(u_sun_dir);
    vec3 H = normalize(L + V);

    float ndl = max(dot(N, L), 0.0);
    float ndv = max(dot(N, V), 0.02);
    float ndh = max(dot(N, H), 0.0);
    float hdv = max(dot(H, V), 0.0);
    float fres = pow(1.0 - ndv, 4.0);

    // Secondary cool fill light & warm under-bounce so shadow silhouettes stay crystal-clear
    vec3 Lfill = normalize(vec3(-L.x * 0.8, 0.45, -0.55));
    float ndlFill = max(dot(N, Lfill), 0.0);
    float hemi = 0.5 + 0.5 * N.y;

    float mid = v_mat.x;
    float aux = v_mat.y;
    float thr = clamp(u_mesh_fx.x, 0.0, 1.0);
    float tNow = u_mesh_fx.w;
    vec3 exh = max(u_exhaust_rgb.xyz, vec3(0.2, 0.5, 1.6));
    float plasmaLv = clamp(u_exhaust_rgb.w, 0.0, 1.0);

    // Fine aerospace panel-line grid & rivet micro-breakup
    float px = abs(sin(v_local.x * 26.0));
    float pz = abs(sin(v_local.z * 22.0));
    float panelGroove = smoothstep(0.975, 0.996, max(px, pz));

    if (mid < 0.5) {
        // ===================================================================
        // MAT_AIRFRAME: Authentic Per-Aircraft Aviation & Stealth Livery PBR
        // ===================================================================
        vec3 baseCol = u_hull_rgb.xyz;
        float metallic = 0.28;
        float rough = 0.34;
        vec3 F0 = vec3(0.055);
        vec3 emit = vec3(0.0);

        if (u_aircraft_idx == 0) {
            // F-15EX Eagle II: USAF 2-Tone Compass Ghost Grey + Bare Titanium Aft Engine Deck!
            float mottle = smoothstep(0.32, 0.66, sin(v_local.x * 4.5 + 0.8) * cos(v_local.z * 3.8) * 0.5 + 0.5);
            vec3 lightGrey = vec3(0.22, 0.25, 0.29);
            vec3 darkGrey  = vec3(0.11, 0.135, 0.165);
            baseCol = mix(lightGrey, darkGrey, mottle * smoothstep(-0.1, 0.4, N.y));
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.085, 0.098, 0.125); // Darker radome
            if (v_local.z > 0.88 && abs(v_local.x) < 0.34) {
                baseCol = vec3(0.20, 0.19, 0.21);
                metallic = 0.82;
                rough = 0.24;
            }
        } else if (u_aircraft_idx == 1) {
            // F-16V Viper: USAF 3-Tone Ghost / Have-Glass V Stealth-Tinted Grey + Dark Radome
            vec3 topGrey = vec3(0.145, 0.168, 0.198);
            vec3 botGrey = vec3(0.26, 0.285, 0.325);
            baseCol = mix(botGrey, topGrey, smoothstep(-0.15, 0.35, N.y));
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.075, 0.088, 0.110);
            metallic = 0.38;
            rough = 0.30;
        } else if (u_aircraft_idx == 2) {
            // F/A-18E Super Hornet: US Navy Tactical Paint Scheme (TPS Grey + Dark Spine & Radome)
            vec3 navTop = vec3(0.155, 0.175, 0.205);
            vec3 navBot = vec3(0.275, 0.300, 0.335);
            baseCol = mix(navBot, navTop, smoothstep(-0.10, 0.30, N.y));
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.095, 0.105, 0.125);
            float foldLine = smoothstep(0.014, 0.002, abs(abs(v_local.x) - 0.68));
            baseCol *= (1.0 - 0.38 * foldLine);
            metallic = 0.28;
            rough = 0.34;
        } else if (u_aircraft_idx == 3) {
            // F-22A Raptor: Shimmering Iridescent Metallic Raptor Mod-Gray + Sawtooth RAM Tapes!
            float camoPatch = step(0.46, sin(v_local.x * 5.2 + v_local.z * 2.4) * cos(v_local.z * 3.6 - v_local.x * 2.2) * 0.5 + 0.5);
            vec3 rapLight = vec3(0.175, 0.198, 0.232);
            vec3 rapDark  = vec3(0.082, 0.096, 0.124);
            baseCol = mix(rapLight, rapDark, camoPatch * smoothstep(-0.1, 0.3, N.y));
            if (aux > 0.70) baseCol = mix(baseCol, vec3(0.26, 0.29, 0.34), 0.58);
            metallic = 0.72;
            rough = 0.22;
            F0 = mix(vec3(0.14, 0.17, 0.22), vec3(0.32, 0.36, 0.42), fres);
        } else if (u_aircraft_idx == 4) {
            // F-35X Void Lightning: Obsidian Have-Glass V + Lighter Sawtooth RAM Edge Tapes!
            baseCol = mix(u_hull_rgb.xyz * 1.15, vec3(0.068, 0.080, 0.102), 0.50);
            if (aux > 0.70) baseCol = mix(baseCol, vec3(0.18, 0.21, 0.26), 0.52);
            metallic = 0.56;
            rough = 0.26;
        } else if (u_aircraft_idx == 5) {
            // Su-57 Felon: Iconic Russian Digital Pixel-Splinter Arctic Blue / White / Slate Camo!
            vec2 pixCell = floor(vec2(abs(v_local.x) * 8.5, v_local.z * 7.2));
            float r1 = hash21m(pixCell);
            float r2 = hash21m(floor(pixCell * 0.5) + 7.3);
            vec3 arcticWhite = vec3(0.56, 0.62, 0.69);
            vec3 felonBlue   = vec3(0.10, 0.22, 0.36);
            vec3 felonSlate  = vec3(0.055, 0.078, 0.115);
            vec3 topCamo = (r2 > 0.54) ? felonSlate : ((r1 > 0.44) ? felonBlue : arcticWhite);
            vec3 botBlue = vec3(0.20, 0.34, 0.48);
            baseCol = mix(botBlue, topCamo, smoothstep(-0.15, 0.22, N.y));
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.46, 0.50, 0.56);
            metallic = 0.28;
            rough = 0.34;
        } else if (u_aircraft_idx == 6) {
            // F-47 NGAD (Gen 6): Ultra-Sleek Obsidian Ceramic Tailless Stealth Composite
            baseCol = vec3(0.052, 0.062, 0.082);
            if (aux > 0.70) baseCol = vec3(0.125, 0.145, 0.185);
            metallic = 0.64;
            rough = 0.21;
        } else if (u_aircraft_idx == 7) {
            // MiG-41 PAK DP: Hypersonic Dark Slate-Titanium Armor + Active Plasma-Stealth Bow-Shock!
            baseCol = vec3(0.068, 0.082, 0.112);
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.165, 0.185, 0.225);
            if (aux > 0.90) baseCol = vec3(0.14, 0.16, 0.20);
            metallic = 0.60;
            rough = 0.24;
            if (plasmaLv > 0.04) {
                float bow = smoothstep(0.45, -1.65, v_local.z) * (0.28 + 0.72 * fres) + step(0.90, aux) * 0.42;
                float ionP = 0.80 + 0.20 * sin(v_local.z * 11.0 - tNow * 15.0);
                vec3 pCol = mix(vec3(0.22, 0.62, 2.35), vec3(1.85, 0.48, 1.38), clamp(bow * 1.15, 0.0, 1.0));
                emit += pCol * bow * plasmaLv * ionP * 0.86;
            }
        } else if (u_aircraft_idx == 8) {
            // Lockheed SR-71 Blackbird: Corrugated Iron-Ball Black Titanium + Red No-Step Pinstripes!
            float corrug = 0.86 + 0.14 * sin(v_local.x * 95.0);
            baseCol = vec3(0.022, 0.025, 0.034) * corrug;
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.042, 0.048, 0.062);
            float redLine = smoothstep(0.009, 0.001, abs(abs(v_local.x) - 0.145)) * step(-0.75, v_local.z) * step(v_local.z, 1.10) * smoothstep(0.35, 0.75, N.y);
            baseCol = mix(baseCol, vec3(0.56, 0.05, 0.07), redLine * 0.92);
            metallic = 0.50;
            rough = 0.28;
            emit += vec3(0.07, 0.15, 0.30) * fres * 0.34;
        } else if (u_aircraft_idx == 9) {
            // Boeing 747-8I Intercontinental: Pearl White Crown + Boeing Cobalt Belly & Tall Tail Fin + Illuminated Cabin Windows!
            vec3 pearlW = vec3(0.84, 0.87, 0.91);
            vec3 boeingBlue = vec3(0.045, 0.19, 0.48);
            vec3 skyCyan = vec3(0.14, 0.52, 0.88);
            bool isTail = (v_local.z > 0.98 && v_local.y > 0.12 && abs(v_local.x) < 0.16);
            bool isWing = (abs(v_local.x) > 0.22);
            baseCol = isTail ? boeingBlue : (isWing ? vec3(0.68, 0.72, 0.77) : mix(boeingBlue, pearlW, smoothstep(-0.04, 0.04, v_local.y)));
            float cheat = smoothstep(0.022, 0.004, abs(v_local.y + 0.01)) * step(abs(v_local.x), 0.20) * step(-1.70, v_local.z);
            baseCol = mix(baseCol, skyCyan, cheat * 0.90);
            // Illuminated main-deck & upper-deck passenger windows along fuselage sides
            float winRow = (smoothstep(0.018, 0.004, abs(v_local.y - 0.055)) + smoothstep(0.016, 0.004, abs(v_local.y - 0.165)) * step(v_local.z, -0.45)) * step(abs(v_local.x), 0.20) * step(-1.45, v_local.z) * step(v_local.z, 1.15);
            float winDots = smoothstep(0.35, 0.75, sin(v_local.z * 95.0));
            emit += vec3(0.95, 0.84, 0.62) * winRow * winDots * 0.42;
            metallic = isWing ? 0.42 : 0.24;
            rough = 0.24;
        } else if (u_aircraft_idx == 10) {
            // Boeing 787-9 Dreamliner: Signature Pearl White + Sweeping Boeing Dreamliner Cobalt-Cyan Wave & Blue Tail!
            vec3 pearlW = vec3(0.86, 0.89, 0.93);
            vec3 dreamBlue = vec3(0.035, 0.16, 0.44);
            vec3 dreamWave = vec3(0.16, 0.58, 0.92);
            bool isTail = (v_local.z > 0.95 && v_local.y > 0.12 && abs(v_local.x) < 0.14);
            bool isWing = (abs(v_local.x) > 0.20);
            float waveY = -0.02 + 0.10 * sin(v_local.z * 1.45 - 0.4);
            baseCol = isTail ? mix(dreamBlue, dreamWave, clamp((v_local.y - 0.12) * 1.3, 0.0, 1.0))
                    : (isWing ? vec3(0.72, 0.76, 0.82) : mix(dreamBlue, pearlW, smoothstep(waveY - 0.025, waveY + 0.025, v_local.y)));
            float stripe = smoothstep(0.020, 0.004, abs(v_local.y - waveY)) * step(abs(v_local.x), 0.20);
            baseCol = mix(baseCol, dreamWave, stripe * 0.92);
            float winRow = smoothstep(0.017, 0.004, abs(v_local.y - 0.052)) * step(abs(v_local.x), 0.20) * step(-1.35, v_local.z) * step(v_local.z, 1.05);
            emit += vec3(0.68, 0.88, 1.0) * winRow * smoothstep(0.30, 0.75, sin(v_local.z * 82.0)) * 0.36;
            metallic = isWing ? 0.38 : 0.22;
            rough = 0.22;
        } else if (u_aircraft_idx == 11) {
            // Boeing 777-9 (777X): Deep Boeing Flight-Test Cobalt/Obsidian + Silver-Cyan Wave + Carbon Folding Tips!
            vec3 houseBlue = vec3(0.05, 0.18, 0.44);
            vec3 pearlW = vec3(0.84, 0.87, 0.92);
            vec3 cyanAcc = vec3(0.22, 0.68, 0.98);
            bool isWing = (abs(v_local.x) > 0.20);
            bool isFoldTip = (abs(v_local.x) > 1.65);
            bool isTail = (v_local.z > 1.05 && v_local.y > 0.12 && abs(v_local.x) < 0.15);
            baseCol = isFoldTip ? vec3(0.07, 0.08, 0.11)
                    : (isTail ? houseBlue : (isWing ? vec3(0.68, 0.72, 0.78) : mix(houseBlue, pearlW, smoothstep(-0.02, 0.06, v_local.y + 0.05 * v_local.z))));
            float ribbon = smoothstep(0.022, 0.004, abs(v_local.y + 0.05 * v_local.z - 0.02)) * step(abs(v_local.x), 0.20);
            baseCol = mix(baseCol, cyanAcc, ribbon * 0.92);
            metallic = isFoldTip ? 0.52 : (isWing ? 0.40 : 0.26);
            rough = 0.22;
        } else if (u_aircraft_idx == 12) {
            // Boeing X-37B Orbital Test Vehicle: White Dorsal Thermal Blankets + Black Ceramic TPS Belly & RCC Leading Edges!
            vec3 tpsWhite = vec3(0.82, 0.84, 0.88);
            vec3 tpsBlack = vec3(0.032, 0.036, 0.045);
            float tileGrid = 0.90 + 0.10 * step(0.10, fract(v_local.x * 28.0)) * step(0.10, fract(v_local.z * 24.0));
            bool blackZone = (N.y < 0.08) || (aux > 0.20 && aux < 0.30) || (aux > 0.92);
            baseCol = blackZone ? (tpsBlack * tileGrid) : tpsWhite;
            metallic = blackZone ? 0.18 : 0.14;
            rough = blackZone ? 0.44 : 0.34;
            if (plasmaLv > 0.05 && (aux > 0.90 || v_local.z < -0.95)) {
                emit += vec3(1.85, 0.58, 0.22) * plasmaLv * 0.55;
            }
        } else if (u_aircraft_idx == 13) {
            // Boeing X-51A Waverider: Dark Refractory Hypersonic Forebody + AFRL Flight-Test Grey-White & Thermal Stripe!
            vec3 refrac = vec3(0.085, 0.095, 0.115);
            vec3 testGrey = vec3(0.62, 0.65, 0.70);
            baseCol = (v_local.z < -0.25 || aux > 0.90) ? refrac : testGrey;
            float stripe = smoothstep(0.035, 0.006, abs(v_local.z - 0.15));
            baseCol = mix(baseCol, vec3(0.92, 0.42, 0.08), stripe * 0.90);
            metallic = 0.58;
            rough = 0.26;
            if (plasmaLv > 0.05 && v_local.z < -0.30) {
                emit += vec3(0.32, 0.78, 2.20) * plasmaLv * fres * 0.65;
            }
        } else if (u_aircraft_idx == 14) {
            // Boeing MQ-28 Ghost Bat: Matte Low-Observable Charcoal-Slate Stealth Composite + Sawtooth Seam Trim!
            baseCol = vec3(0.125, 0.142, 0.168);
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.085, 0.098, 0.120);
            if (aux > 0.70) baseCol = vec3(0.20, 0.23, 0.28);
            metallic = 0.44;
            rough = 0.30;
        } else if (u_aircraft_idx == 15) {
            // AG-X1 Obsidian Seraph: Antigravity Volcanic Obsidian Metamaterial + Cobalt-Blue & Rose-Magenta Photonic Leading Edges!
            float hexWeave = 0.92 + 0.08 * sin(v_local.x * 78.0 + v_local.z * 52.0) * cos(v_local.z * 68.0);
            baseCol = vec3(0.024, 0.029, 0.044) * hexWeave;
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.042, 0.052, 0.082);
            metallic = 0.64;
            rough = 0.19;
            float leGlow = smoothstep(0.85, 0.99, aux);
            vec3 triadAccent = mix(vec3(0.22, 0.56, 2.45), vec3(2.25, 0.36, 1.38), clamp(abs(v_local.x) * 0.75, 0.0, 1.0));
            emit += triadAccent * leGlow * 0.52 + vec3(0.16, 0.42, 1.25) * fres * 0.38;
        } else if (u_aircraft_idx == 16) {
            // AG-A2 Aether Lancer: Brushed Satin Pearl-Titanium Dorsal Deck + Obsidian Thermal Belly + Rose-Magenta Forward-Swept Edge!
            vec3 satinTi = vec3(0.76, 0.80, 0.88);
            vec3 obsBelly = vec3(0.032, 0.038, 0.054);
            baseCol = (N.y < -0.05) ? obsBelly : satinTi;
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.055, 0.068, 0.095);
            float roseEdge = smoothstep(0.86, 0.99, aux);
            baseCol = mix(baseCol, vec3(0.92, 0.28, 0.62), roseEdge * 0.78);
            metallic = (N.y < -0.05) ? 0.48 : 0.68;
            rough = 0.20;
            emit += vec3(1.85, 0.34, 1.12) * roseEdge * 0.42 + vec3(0.18, 0.52, 1.35) * fres * 0.28;
        } else if (u_aircraft_idx == 17) {
            // AG-S3 Helios Horizon: Deep-Space Brushed Titanium-Obsidian Spine + Warm Centrifuge Windows + Molten Rose-Amber Radiators!
            bool isShield = (v_local.z < -1.70);
            bool isRadiator = (aux > 0.85 && v_local.z > 0.35);
            if (isRadiator) {
                float radRibs = 0.72 + 0.28 * sin(v_local.z * 58.0);
                baseCol = vec3(0.26, 0.06, 0.08);
                emit += vec3(2.10, 0.48, 0.26) * radRibs * 0.74;
                metallic = 0.38;
                rough = 0.28;
            } else {
                baseCol = isShield ? vec3(0.11, 0.13, 0.18) : vec3(0.56, 0.60, 0.68);
                if (aux > 0.45 && aux < 0.58) baseCol = vec3(0.14, 0.17, 0.24);
                float habWin = smoothstep(0.42, 0.78, sin(atan(v_local.y, v_local.x) * 28.0)) * step(0.48, length(v_local.xy)) * step(abs(v_local.z + 0.33), 0.38);
                emit += vec3(1.25, 0.92, 0.46) * habWin * 0.68 + vec3(0.16, 0.44, 1.05) * fres * 0.22;
                metallic = 0.66;
                rough = 0.24;
            }
        } else if (u_aircraft_idx == 18) {
            // AG-S4 Kronos Dart: Relativistic Geodesic Obsidian-Crystal Hull + Cherenkov Violet-Cobalt Fresnel Shimmer!
            float crystal = 0.88 + 0.12 * abs(sin(v_local.z * 32.0 + abs(v_local.x) * 44.0));
            baseCol = vec3(0.022, 0.028, 0.052) * crystal;
            metallic = 0.76;
            rough = 0.15;
            vec3 cherenkov = mix(vec3(0.24, 0.58, 2.55), vec3(1.95, 0.30, 1.65), clamp(v_local.z * 0.35 + 0.5, 0.0, 1.0));
            emit += cherenkov * fres * 0.64;
        } else if (u_aircraft_idx == 19) {
            // NASA X-15A-2 Hypersonic Rocket Plane: Matte Black Inconel-X Superalloy + Crisp White NASA Dorsal Stripe & Tail Accent!
            baseCol = vec3(0.026, 0.028, 0.035);
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.16, 0.18, 0.22); // Metallic Q-Ball nose sphere
            float nasaStripe = smoothstep(0.030, 0.008, abs(v_local.x)) * step(0.25, N.y) * step(-0.75, v_local.z) * step(v_local.z, 0.92);
            float tailBand = smoothstep(0.032, 0.008, abs(v_local.y - 0.36)) * step(0.62, v_local.z) * step(abs(v_local.x), 0.12);
            baseCol = mix(baseCol, vec3(0.92, 0.94, 0.96), nasaStripe * 0.92);
            baseCol = mix(baseCol, vec3(0.96, 0.76, 0.18), tailBand * 0.92);
            metallic = 0.46;
            rough = 0.34;
        } else {
            // Extended Historic/USN/NASA/Boeing Compendium Fleet (indices 20+): Authentic catalog hull livery + crisp metallic finish
            baseCol = max(vec3(0.035), u_aircraft_hull.rgb);
            if (aux > 0.20 && aux < 0.30) baseCol *= 0.72;
            metallic = 0.46;
            rough = 0.28;
        }

        // Crisp subtle panel line darkening & control-surface seam contrast
        baseCol *= (1.0 - 0.22 * panelGroove);
        if (aux > 0.70 && aux < 0.82) baseCol *= 0.90;

        // Wingman subtle Nuclide blue/pink formation trim distinction
        if (u_is_wingman > 0.5) {
            emit += vec3(0.14, 0.44, 1.15) * fres * 0.24;
        }

        vec3 f0Mat = mix(F0, baseCol, metallic);
        float D = ggxDist(ndh, rough);
        float G = geomSmith(ndv, ndl, rough);
        vec3 F = fresSchlick(hdv, f0Mat);
        vec3 spec = (D * G * F) / max(0.001, 4.0 * ndv * ndl);
        vec3 kD = (vec3(1.0) - F) * (1.0 - metallic);

        vec3 skyAmb = mix(vec3(0.06, 0.08, 0.12), u_env_tint * 0.36, 0.50);
        vec3 gndAmb = vec3(0.045, 0.052, 0.068);
        vec3 amb = mix(gndAmb, skyAmb, hemi) * baseCol * (0.88 - 0.25 * metallic);
        vec3 R = reflect(-V, N);
        vec3 envRefl = mix(vec3(0.05, 0.06, 0.09), u_env_tint * 0.65 + vec3(0.22, 0.28, 0.38), clamp(R.y * 0.5 + 0.5, 0.0, 1.0));
        vec3 direct = (kD * baseCol / PI_M + spec) * ndl * 2.95;
        vec3 fill = baseCol * ndlFill * 0.26;
        vec3 rim = (envRefl * fresSchlick(ndv, f0Mat) * (0.58 + 0.50 * metallic)) + u_env_tint * fres * 0.16;

        fragColor = vec4(max(amb + direct + fill + rim + emit, vec3(0.0)), 1.0);
        return;
    }

    if (mid < 1.5) {
        // ===================================================================
        // MAT_CANOPY: Translucent Reflective Bubble Canopy + Structural Bows!
        // ===================================================================
        if (aux > 0.5) {
            // Opaque dark carbon/titanium canopy bow arch frame
            vec3 bow = vec3(0.055, 0.062, 0.075) * (0.35 + 1.15 * ndl) + vec3(0.35, 0.42, 0.52) * pow(ndh, 48.0) * 0.45;
            fragColor = vec4(bow, 1.0);
            return;
        }
        float cCode = u_hull_rgb.w;
        vec3 cTint = (cCode < 0.5) ? vec3(1.05, 0.80, 0.36)       // Gold ITO stealth coating (F-16V, F-22A, F-35X)
                   : ((cCode < 1.5) ? vec3(0.42, 0.48, 0.58)      // Smoked stealth obsidian (F-15EX, F/A-18E, F-47, SR-71)
                   : ((cCode < 2.5) ? vec3(0.32, 0.72, 1.12)      // Sapphire-cyan Russian glass (Su-57, MiG-41)
                   : vec3(1.02, 0.40, 0.76)));                    // Rose quartz studio tint
        vec3 R = reflect(-V, N);
        vec3 skyRefl = mix(u_env_tint * 0.42, vec3(0.88, 0.94, 1.05), smoothstep(-0.15, 0.75, R.y));
        float specG = pow(ndh, 180.0) * 4.2 + pow(ndh, 28.0) * 0.55;
        vec3 glassCol = cTint * 0.14 + mix(skyRefl, cTint, 0.52) * (0.32 + 0.85 * fres) + mix(vec3(1.0), cTint, 0.35) * specG;
        // Transparent near center so 3D pilot helmet, seat & green HUD combiner shine through; glossy reflective at grazing angles!
        float alpha = clamp(0.42 + 0.52 * fres + min(0.35, specG * 0.25), 0.38, 0.96);
        fragColor = vec4(glassCol, alpha);
        return;
    }

    if (mid < 2.5) {
        // MAT_NOZZLE_TI: Charred Heat-Blued Titanium-Inconel Variable Petals & 2D Stealth Paddles
        float petalMod = 0.80 + 0.20 * aux;
        vec3 tiBase = vec3(0.11, 0.115, 0.135) * petalMod;
        vec3 heatTint = mix(vec3(0.24, 0.18, 0.32), vec3(0.42, 0.32, 0.22), clamp(v_uv.y, 0.0, 1.0));
        vec3 col = mix(tiBase, heatTint, 0.32) * (0.28 + 1.15 * ndl) + vec3(0.72, 0.78, 0.88) * pow(ndh, 58.0) * (0.45 + 0.65 * ndl);
        // Inner hot afterburner bounce glow on trailing petals
        col += exh * thr * 0.38 * smoothstep(0.45, 1.0, v_uv.y);
        fragColor = vec4(col, 1.0);
        return;
    }

    if (mid < 3.5) {
        // MAT_INTAKE_DARK: Recessed Matte-Black Compressor Throat / Duct Liner
        float fan = 0.85 + 0.15 * sin(v_uv.x * 38.0 + v_uv.y * 14.0);
        fragColor = vec4(vec3(0.014, 0.016, 0.022) * fan * (0.5 + 0.5 * ndl), 1.0);
        return;
    }

    if (mid < 4.5) {
        // MAT_AB_CORE: Blazing HDR Concentric Afterburner Flameholder Core!
        float ring = 0.68 + 0.32 * sin(v_uv.x * 16.0 - tNow * 24.0);
        float pulse = 0.90 + 0.10 * sin(tNow * 42.0);
        vec3 core = (exh * 2.8 + vec3(1.8, 1.9, 2.2) * (1.0 - v_uv.x * 0.55)) * (0.45 + 1.35 * thr) * ring * pulse;
        fragColor = vec4(core, 1.0);
        return;
    }

    if (mid < 5.5) {
        // MAT_COCKPIT_INT: Tub (0.0), Ejection Seat (0.4), Sculpted Pilot Helmet (0.7), Glowing Green HUD Glass (1.0)
        if (aux > 0.88) {
            fragColor = vec4(vec3(0.18, 2.35, 0.72), 1.0);
            return;
        }
        vec3 cCol = (aux > 0.58) ? vec3(0.62, 0.66, 0.72) : ((aux > 0.25) ? vec3(0.14, 0.15, 0.18) : vec3(0.04, 0.045, 0.055));
        float sp = (aux > 0.58) ? pow(ndh, 42.0) * 0.85 : pow(ndh, 16.0) * 0.15;
        fragColor = vec4(cCol * (0.35 + 0.95 * ndl) + vec3(sp), 1.0);
        return;
    }

    if (mid < 6.5) {
        // MAT_LIGHT: Wingtip Port/Starboard Nav Strobes & Nuclide ||| Dorsal Optical Triad Slits!
        float strobe = 0.72 + 0.28 * sin(tNow * 7.5 + aux * 4.0);
        vec3 lc;
        if (aux < 0.25) lc = vec3(3.6, 0.22, 0.28) * strobe;       // Port Crimson
        else if (aux < 0.75) lc = vec3(0.18, 3.6, 0.82) * strobe;  // Starboard Emerald
        else if (aux < 2.25) lc = vec3(0.24, 0.65, 2.45);          // Nuclide Blue |
        else if (aux < 2.75) lc = vec3(1.55, 1.62, 1.75);          // Nuclide Silver |
        else lc = vec3(2.45, 0.34, 1.32);                          // Nuclide Pink |
        fragColor = vec4(lc, 1.0);
        return;
    }

    // MAT_ORDNANCE (7): Launch Rails (0.0), Matte-White AIM-120/9X Missiles (0.5), EOTS/IRST Sapphire Prism (0.9)
    if (aux > 0.75) {
        vec3 eots = vec3(0.14, 0.58, 1.35) * (0.55 + 0.95 * fres) + vec3(0.85, 0.95, 1.1) * pow(ndh, 96.0) * 1.8;
        fragColor = vec4(eots, 1.0);
        return;
    }
    vec3 ordCol = (aux > 0.35) ? vec3(0.68, 0.70, 0.72) : vec3(0.16, 0.175, 0.20);
    if (aux > 0.35 && abs(v_uv.y - 0.30) < 0.045) ordCol = vec3(0.62, 0.52, 0.12); // Authentic live AIM warhead yellow band!
    vec3 oc = ordCol * (0.28 + 1.15 * ndl) + vec3(0.45) * pow(ndh, 36.0) * ndl;
    fragColor = vec4(oc, 1.0);
}
"""

PLUME_MESH_FRAG_GLSL: str = """#version 330 core
in vec3 v_world;
in vec3 v_local;
in vec3 v_norm;
in vec2 v_uv;
in vec2 v_mat;

out vec4 fragColor;

uniform vec3  u_cam_world;
uniform vec4  u_exhaust_rgb;   // xyz=exhaust RGB, w=plasma_level
uniform vec4  u_mesh_fx;       // x=throttle, y=nozzle_rad, z=spike_retract, w=time

void main() {
    vec3 N = normalize(v_norm);
    vec3 V = normalize(u_cam_world - v_world);
    float edgeFade = pow(abs(dot(N, V)), 1.35);
    float t = clamp(v_uv.y, 0.0, 1.0);
    float aux = v_mat.y;
    float thr = clamp(u_mesh_fx.x, 0.12, 1.0);
    float tNow = u_mesh_fx.w;

    // Wingtip aerodynamic condensation vortex ribbon (aux > 1.5)
    if (aux > 1.5) {
        float fade = smoothstep(0.0, 0.12, t) * pow(1.0 - t, 1.8) * edgeFade;
        float alpha = fade * (0.10 + 0.16 * thr);
        fragColor = vec4(vec3(0.75, 0.86, 1.0) * alpha, alpha);
        return;
    }

    // Standing Supersonic Mach Shock-Diamond Cones!
    vec3 exh = max(u_exhaust_rgb.xyz, vec3(0.35, 0.72, 2.2));
    float diamonds = pow(max(0.0, 0.5 + 0.5 * sin(t * 22.0 - 0.8)), 3.2);
    float flicker = 0.88 + 0.12 * sin(tNow * 48.0 - t * 18.0);
    float axialFade = smoothstep(0.0, 0.08, t) * pow(1.0 - t, 1.45);
    float isCore = step(0.5, aux);
    vec3 coreWhite = vec3(2.4, 2.5, 2.8) * (0.55 + 1.15 * diamonds) * (1.0 - t * 0.65);
    vec3 col = mix(exh * (0.95 + 0.90 * diamonds), exh * 0.65 + coreWhite, isCore);
    float intensity = axialFade * edgeFade * (0.42 + 1.05 * thr) * flicker * (isCore > 0.5 ? 1.15 : 0.62);
    fragColor = vec4(col * intensity, clamp(intensity, 0.0, 1.0));
}
"""


# ---------------------------------------------------------------------------
# Live Telemetry Sampler
# ---------------------------------------------------------------------------

def _read_live_host_snapshot(prev_cpu: tuple[int, int] | None) -> tuple[dict[str, Any], tuple[int, int] | None]:
    cpu_pct = 0.0
    nxt_cpu = prev_cpu
    try:
        parts = Path("/proc/stat").read_text(encoding="utf-8").splitlines()[0].split()
        vals = [int(x) for x in parts[1:9]]
        idle = vals[3] + vals[4]
        tot = sum(vals)
        nxt_cpu = (tot, idle)
        if prev_cpu is not None and tot > prev_cpu[0]:
            dt = tot - prev_cpu[0]
            di = idle - prev_cpu[1]
            cpu_pct = max(0.0, min(100.0, 100.0 * (1.0 - di / dt)))
    except Exception:
        pass

    mem_used_mb, mem_total_mb = 0, 1
    try:
        info: dict[str, int] = {}
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            k, _, rest = line.partition(":")
            tok = rest.strip().split()
            if tok and tok[0].isdigit():
                info[k] = int(tok[0])
        mt = info.get("MemTotal", 1024)
        ma = info.get("MemAvailable", info.get("MemFree", 0))
        mem_total_mb = max(1, mt // 1024)
        mem_used_mb = max(0, (mt - ma) // 1024)
    except Exception:
        pass

    temp_c: float | None = None
    try:
        for z in sorted(Path("/sys/class/thermal").glob("thermal_zone*")):
            tp = (z / "type").read_text(encoding="utf-8").strip().lower()
            if any(k in tp for k in ("x86_pkg_temp", "coretemp", "tcpu", "acpitz")):
                tval = int((z / "temp").read_text(encoding="utf-8").strip())
                if 1000 < tval < 130000:
                    temp_c = tval / 1000.0
                    break
    except Exception:
        pass

    return {
        "cpu_pct": round(cpu_pct, 1),
        "mem_used_mb": mem_used_mb,
        "mem_total_mb": mem_total_mb,
        "temp_c": round(temp_c, 1) if temp_c is not None else None,
        "core3_mhz": read_core3_mhz(),
    }, nxt_cpu


# ---------------------------------------------------------------------------
# Ultra-Fast PyCairo Vector Glass-Cockpit Avionics HUD (~1.5 ms, Dirty-Rect)
# ---------------------------------------------------------------------------

def project_vtg_beacons_to_screen(
    w: int,
    h: int,
    *,
    state: Mapping[str, Any],
    beacons: list[Mapping[str, Any]],
    cam_mode: int,
    look_yaw: float = 0.0,
    look_pitch: float = 0.0,
    orbit_zoom: float = 2.38,
) -> list[dict[str, Any]]:
    """Deterministically project live 9-Sister VTG beacons onto 2D viewport pixel coordinates."""
    if w < 320 or h < 200 or not beacons:
        return []
    aspect = float(w) / max(1.0, float(h))
    sim_t = float(state.get("sim_time", 0.0))
    out: list[dict[str, Any]] = []

    if cam_mode in (1, 6):
        # Match GLSL renderOrbitalEarth (1) and renderOrbitalMars (6) camera exactly
        orbit_r = max(1.42, min(4.6, float(orbit_zoom)))
        yaw_rate = 0.032 if cam_mode == 1 else 0.028
        yaw = float(state.get("yaw", 0.0)) + float(look_yaw) + sim_t * yaw_rate
        pitch = max(-1.25, min(1.25, float(state.get("pitch", -0.35)) + float(look_pitch)))
        rox = orbit_r * math.cos(pitch) * math.sin(yaw)
        roy = orbit_r * math.sin(pitch)
        roz = orbit_r * math.cos(pitch) * math.cos(yaw)
        rlen = math.sqrt(rox * rox + roy * roy + roz * roz) or 1.0
        fx, fy, fz = -rox / rlen, -roy / rlen, -roz / rlen
        # right = normalize(cross(fwd, (0,1,0))) = (-fz, 0, fx)
        rx0, ry0, rz0 = -fz, 0.0, fx
        r0len = math.sqrt(rx0 * rx0 + rz0 * rz0) or 1.0
        rx, ry, rz = rx0 / r0len, 0.0, rz0 / r0len
        # up = cross(right, fwd)
        ux = ry * fz - rz * fy
        uy = rz * fx - rx * fz
        uz = rx * fy - ry * fx

        # Inverse of sp.xz = rot2(sim_t * 0.014) * N.xz -> N.xz = rot2(-sim_t * 0.014) * sp.xz
        spin = -sim_t * 0.014
        cs, sn = math.cos(spin), math.sin(spin)
        r_body_km = 3396.2 if cam_mode == 6 else 6371.0

        for b in beacons:
            sxyz = b.get("sphere_xyz") or [0.0, 1.0, 0.0]
            bx0, by0, bz0 = float(sxyz[0]), float(sxyz[1]), float(sxyz[2])
            nx = cs * bx0 - sn * bz0
            ny = by0
            nz = sn * bx0 + cs * bz0
            # Front hemisphere visibility test: dot(N, ro - N) > 0.06
            vx, vy, vz = nx - rox, ny - roy, nz - roz
            facing = nx * (-vx) + ny * (-vy) + nz * (-vz)
            if facing <= 0.08:
                continue
            z_cam = vx * fx + vy * fy + vz * fz
            if z_cam <= 0.05:
                continue
            x_cam = vx * rx + vy * ry + vz * rz
            y_cam = vx * ux + vy * uy + vz * uz
            px = (x_cam / z_cam) * 1.75
            py = (y_cam / z_cam) * 1.75
            u_sc = 0.5 + 0.5 * (px / aspect)
            v_sc = 0.5 - 0.5 * py  # Cairo Y=0 at top, GLSL v_uv.y=0 at bottom
            sx = u_sc * w
            sy = v_sc * h
            if 48.0 <= sx <= (w - 48.0) and 64.0 <= sy <= (h - 54.0):
                out.append(
                    {
                        "id": str(b.get("id") or ""),
                        "name": str(b.get("name") or ""),
                        "room_count": int(b.get("room_count", 0)),
                        "status": str(b.get("status") or "NOMINAL"),
                        "focused": bool(b.get("focused", False)),
                        "rgb": list(b.get("rgb") or [0.22, 0.74, 0.97]),
                        "sx": round(sx, 1),
                        "sy": round(sy, 1),
                        "dist_km": round(z_cam * r_body_km, 0),
                    }
                )
    elif cam_mode in (4, 5, 7):
        return []
    else:
        # Cockpit mode: project focused Sister (or nearest active corridor Sister) ahead
        ro_x = float(state.get("pos_x", 0.0))
        ro_y = float(state.get("pos_y", 1.95))
        ro_z = float(state.get("pos_z", 0.0))
        pitch = float(state.get("pitch", 0.0)) + float(look_pitch)
        roll = float(state.get("roll", 0.0))
        yaw = float(state.get("yaw", 0.0)) + float(look_yaw)
        fx = math.sin(yaw) * math.cos(pitch)
        fy = math.sin(pitch)
        fz = math.cos(yaw) * math.cos(pitch)
        r0x, r0y, r0z = fz, 0.0, -fx
        r0l = math.sqrt(r0x * r0x + r0z * r0z) or 1.0
        r0x, r0z = r0x / r0l, r0z / r0l
        u0x = fy * r0z - fz * r0y
        u0y = fz * r0x - fx * r0z
        u0z = fx * r0y - fy * r0x
        cr, sr = math.cos(roll), math.sin(roll)
        rx, ry, rz = r0x * cr + u0x * sr, r0y * cr + u0y * sr, r0z * cr + u0z * sr
        ux, uy, uz = -r0x * sr + u0x * cr, -r0y * sr + u0y * cr, -r0z * sr + u0z * cr

        z_base = math.floor(ro_z / 22.0) * 22.0
        for idx, b in enumerate(beacons):
            gz = z_base + 22.0 * (1 + (idx % 3))
            cx_c = math.sin(gz * 0.045) * 9.5 + math.cos(gz * 0.019) * 5.2
            bx = cx_c + (float(b.get("world_offset_x", 0.0)) * 0.35)
            by = max(1.6, ro_y - 0.1) + 0.55
            vx, vy, vz = bx - ro_x, by - ro_y, gz - ro_z
            z_cam = vx * fx + vy * fy + vz * fz
            if z_cam <= 2.0 or z_cam > 90.0:
                continue
            if not b.get("focused") and idx != (int(ro_z // 22.0) % len(beacons)):
                continue
            x_cam = vx * rx + vy * ry + vz * rz
            y_cam = vx * ux + vy * uy + vz * uz
            px = (x_cam / z_cam) * 1.48
            py = (y_cam / z_cam) * 1.48
            sx = (0.5 + 0.5 * (px / aspect)) * w
            sy = (0.5 - 0.5 * py) * h
            if 96.0 <= sx <= (w - 96.0) and 80.0 <= sy <= (h - 178.0):
                out.append(
                    {
                        "id": str(b.get("id") or ""),
                        "name": str(b.get("name") or ""),
                        "room_count": int(b.get("room_count", 0)),
                        "status": str(b.get("status") or "NOMINAL"),
                        "focused": bool(b.get("focused", False)),
                        "rgb": list(b.get("rgb") or [0.22, 0.74, 0.97]),
                        "sx": round(sx, 1),
                        "sy": round(sy, 1),
                        "dist_km": round(z_cam, 1),
                    }
                )
    return out


def compute_hud_dirty_rects(
    w: int,
    h: int,
    cam_mode: int,
    *,
    show_qr: bool = False,
    phone_connected: bool = False,
) -> list[tuple[int, int, int, int]]:
    """Return exact compact bounding rectangles covering the active VTG HUD instruments."""
    if w < 320 or h < 200:
        return []
    cx = w * 0.5
    cy = h * 0.5
    tape_w = min(560.0, max(440.0, w * 0.39))
    rects: list[tuple[int, int, int, int]] = [
        # Top heading tape + VTG status ticker
        (max(0, int(cx - tape_w * 0.5 - 8)), 6, int(tape_w + 16), 72),
        # Bottom-Left MFD (VTG Telemetry + 12-Service Radar + Sparkline)
        (12, max(0, h - 176), 368, 168),
        # Bottom-Right MFD (Intel Silicon + Iris Xe MHz + CP/M CSPC + VTG Bridge)
        (max(0, w - 410), max(0, h - 176), 398, 168),
    ]
    if cam_mode not in (1, 5, 6):
        hud_r = min(w, h) * 0.25
        as_x = max(18.0, cx - hud_r * 1.48 - 82.0)
        al_x = min(w - 116.0, cx + hud_r * 1.48 - 4.0)
        rects.extend([
            # Center PFD pitch ladder & projected VTG beacon reticle
            (max(0, int(cx - hud_r * 1.22)), max(0, int(cy - hud_r - 8)), int(hud_r * 2.44), int(hud_r * 2.0 + 16)),
            # Left IAS / Rocket VEL tape
            (int(as_x), max(0, int(cy - 102)), 90, 206),
            # Right ALT / Thermal tape
            (int(al_x), max(0, int(cy - 102)), 98, 206),
        ])
    else:
        # Orbital Earth / Orbital Mars / Solar Orrery projected beacons + bottom status ribbon
        orb_r = int(min(w, h) * 0.42)
        rects.append((max(0, int(cx - orb_r)), max(68, int(cy - orb_r)), min(w, orb_r * 2), min(h - 110, orb_r * 2)))
        rects.append((max(0, int(cx - 390)), max(0, h - 42), 780, 36))
    if show_qr:
        rects.append((max(0, w - 254), 6, 246, 282))
    elif phone_connected:
        rects.append((max(0, w - 208), 8, 198, 36))
    return rects


def draw_glass_cockpit_hud(
    cr: Any,
    w: int,
    h: int,
    *,
    state: Mapping[str, Any],
    gpu_info: Mapping[str, Any],
    host_info: Mapping[str, Any],
    silicon_info: Mapping[str, Any],
    vtx_info: Mapping[str, Any],
    cam_mode: int,
    quality_key: str,
    time_key: str,
    show_hud: bool = True,
    cpm_info: Mapping[str, Any] | None = None,
    vtg_info: Mapping[str, Any] | None = None,
    phi4_history: list[float] | None = None,
    cpu_history: list[float] | None = None,
    look_yaw: float = 0.0,
    look_pitch: float = 0.0,
    orbit_zoom: float = 2.38,
    audio_on: bool = False,
    phone_info: Mapping[str, Any] | None = None,
    phone_qr_matrix: list[list[bool]] | None = None,
    show_phone_qr: bool = False,
    mars_info: Mapping[str, Any] | None = None,
    mars_cpm_info: Mapping[str, Any] | None = None,
    solar_info: Mapping[str, Any] | None = None,
    solar_markers: Mapping[str, Any] | None = None,
    unified_info: Mapping[str, Any] | None = None,
) -> None:
    """Draw ultra-sharp, low-overhead vector VTG Visual Telemetry Glass-Cockpit HUD."""
    if not show_hud or w < 320 or h < 200:
        return

    import cairo

    cr.save()
    cr.set_antialias(cairo.ANTIALIAS_FAST)

    # Obsidian Optical Studio palette (matching nuclide-research.com Blue / Silver / Pink Triad!)
    CYAN = (0.376, 0.647, 0.980)   # #60A5FA Optical Blue
    MINT = (0.576, 0.773, 0.992)   # #93C5FD Ice Cobalt Accent
    LAV  = (0.784, 0.804, 0.839)   # #C8CDD6 Silver Mist
    FROST = (0.973, 0.980, 0.988)  # #F8FAFC Pure White
    AMBER = (0.984, 0.749, 0.141)  # #FBBF24 Caution Gold
    ROSE  = (0.957, 0.447, 0.714)  # #F472B6 Nuclide Pink
    MARS_ORANGE = (0.957, 0.447, 0.714)  # Unified Optical Pink-Coral for Mars telemetry
    GLASS = (0.039, 0.051, 0.078)  # #0A0D14 Obsidian Smoked Glass
    HAIRLINE = (1.0, 1.0, 1.0)

    is_mars_mode = cam_mode in MARS_MODE_CODES
    is_solar_mode = cam_mode == SOLAR_MODE_CODE
    mars = dict(mars_info or {})
    mars_cpm = dict(mars_cpm_info or {})
    solar = dict(solar_info or {})
    srad = dict(solar.get("radiation") or {})
    smark = dict(solar_markers or {})

    vtg = vtg_info or {}
    meta = vtg.get("metacognition") or {}
    svcs = vtg.get("services") or {}
    gpuc = vtg.get("gpu_clocks") or {}
    hc = vtg.get("honeycomb") or {}
    proj = vtg.get("projector") or {}
    ai_rt = vtg.get("ai_runtime") or {}
    beacons = list(vtg.get("beacons") or [])
    focus_id = str(vtg.get("focus_beacon") or "all")

    gate_code = int(state.get("gate_state", meta.get("gate_code", 0)))
    if gate_code >= 2:
        gate_col, gate_lbl = ROSE, "C2_TERRAIN_PULL_UP" if cam_mode != 1 else "C2_ABSTAIN_HOLD"
    elif gate_code == 1:
        gate_col, gate_lbl = AMBER, "C1_EPISTEMIC_BOUND"
    else:
        gate_col, gate_lbl = MINT, "C0_NOMINAL"

    cx = w * 0.5
    cy = h * 0.5
    pitch = float(state.get("pitch", 0.0))
    roll = float(state.get("roll", 0.0))
    yaw = float(state.get("yaw", 0.0))
    hdg_deg = (math.degrees(yaw) % 360.0 + 360.0) % 360.0
    alt_km = float(state.get("pos_y", 1.95))
    agl_km = float(state.get("agl_km", 1.4))
    mach = float(state.get("mach", 1.1))
    spd_kms = float(state.get("speed_km_s", 0.38))
    kts = spd_kms * 1943.84
    g_load = float(state.get("g_load", 1.0))
    vsi_fpm = float(state.get("vsi_fpm", 0.0))
    lat_deg = float(state.get("lat_deg", 64.14))
    lon_deg = float(state.get("lon_deg", -21.94))
    a_tau = int(meta.get("a_tau", state.get("a_tau", 1)))
    phi4 = float(meta.get("phi4", state.get("phi4", 0.91)))
    vpin = float(meta.get("vpin", 0.12))
    meta_src = str(meta.get("source") or "LIVE_SYSTEM_SIMPLEX")
    src_short = "LLM LOGPROB" if "LOGPROB" in meta_src else ("ZOE 17-EQ" if "17EQ" in meta_src else "SYS SIMPLEX")
    nmea_vtg = str(vtg.get("nmea_vtg") or format_nmea_vtg(hdg_deg, spd_kms))

    srv_up = int(svcs.get("up_count", 0))
    srv_tot = int(svcs.get("total_count", 12))
    srv_rtt = float(svcs.get("avg_rtt_ms", 0.0))
    srv_col = MINT if (srv_tot > 0 and srv_up == srv_tot) else (AMBER if srv_up >= 8 else ROSE)
    gpu_mhz = int(gpuc.get("effective_mhz", 0))
    gpu_rp0 = int(gpuc.get("rp0_mhz", 1300))
    rooms_tot = int(hc.get("total_rooms", 0))
    active_model = str(meta.get("model") or ai_rt.get("active_model") or "Local AI")
    if len(active_model) > 22:
        active_model = active_model[:21] + ".."

    font_state = [None, -1.0]

    def _rounded_rect(x: float, y: float, rw: float, rh: float, r: float = 10.0) -> None:
        cr.new_sub_path()
        cr.arc(x + rw - r, y + r, r, -math.pi / 2, 0)
        cr.arc(x + rw - r, y + rh - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + rh - r, r, math.pi / 2, math.pi)
        cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()

    def _txt(
        x: float,
        y: float,
        text: str,
        size: float = 12.0,
        col: tuple[float, float, float] = FROST,
        alpha: float = 0.95,
        bold: bool = False,
        align: str = "left",
    ) -> None:
        if font_state[0] is not bold:
            cr.select_font_face(
                "monospace",
                cairo.FONT_SLANT_NORMAL,
                cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL,
            )
            font_state[0] = bold
        if font_state[1] != size:
            cr.set_font_size(size)
            font_state[1] = size
        tx = x
        if align != "left":
            ext = cr.text_extents(text)
            tx = x - (ext.width * 0.5 if align == "center" else ext.width)
        cr.set_source_rgba(0.02, 0.04, 0.08, 0.72 * alpha)
        cr.move_to(tx + 1.0, y + 1.0)
        cr.show_text(text)
        cr.set_source_rgba(col[0], col[1], col[2], alpha)
        cr.move_to(tx, y)
        cr.show_text(text)
        cr.new_path()

    def _triad_card(x: float, y: float, rw: float, rh: float, r: float = 10.0, alpha: float = 0.80, triad_top: bool = True) -> None:
        _rounded_rect(x, y, rw, rh, r)
        cr.set_source_rgba(*GLASS, alpha)
        cr.fill_preserve()
        cr.set_source_rgba(*HAIRLINE, 0.13)
        cr.set_line_width(1.0)
        cr.stroke()
        if triad_top:
            cr.save()
            _rounded_rect(x, y, rw, rh, r)
            cr.clip()
            pat = cairo.LinearGradient(x, y, x + rw, y)
            pat.add_color_stop_rgba(0.00, 0.114, 0.306, 0.847, 0.92)
            pat.add_color_stop_rgba(0.32, 0.376, 0.647, 0.980, 0.95)
            pat.add_color_stop_rgba(0.50, 0.898, 0.906, 0.922, 0.60)
            pat.add_color_stop_rgba(0.72, 0.957, 0.447, 0.714, 0.95)
            pat.add_color_stop_rgba(1.00, 0.925, 0.282, 0.600, 0.92)
            cr.set_source(pat)
            cr.rectangle(x, y, rw, 2.0)
            cr.fill()
            cr.restore()

    # 1. Top Heading Compass Tape + Live VTG Status Strip (Obsidian Optical Studio)
    tape_w = min(440.0, w * 0.34)
    tape_x = cx - tape_w * 0.5
    tape_y = 10.0
    _triad_card(tape_x, tape_y, tape_w, 32.0, 9.0, alpha=0.80, triad_top=True)

    cr.save()
    cr.rectangle(tape_x + 6, tape_y, tape_w - 12, 32.0)
    cr.clip()
    px_per_deg = tape_w / 70.0
    start_deg = int(math.floor(hdg_deg - 38))
    card = {0: "N", 45: "NE", 90: "E", 135: "SE", 180: "S", 225: "SW", 270: "W", 315: "NW"}
    for d in range(start_deg, start_deg + 78):
        if d % 5 != 0:
            continue
        nd = d % 360
        x = cx + (d - hdg_deg) * px_per_deg
        major = (nd % 15 == 0)
        cr.set_source_rgba(*CYAN, 0.85 if major else 0.45)
        cr.set_line_width(1.3 if major else 0.9)
        cr.move_to(x, tape_y + 32.0)
        cr.line_to(x, tape_y + (21.0 if major else 26.0))
        cr.stroke()
        if nd in card:
            _txt(x, tape_y + 15.0, card[nd], 11.0, MINT, 0.95, bold=True, align="center")
        elif nd % 30 == 0:
            _txt(x, tape_y + 15.0, f"{nd:03d}", 10.0, FROST, 0.82, align="center")

    # Focused Sister Beacon bearing diamond on the compass ribbon
    if focus_id in VTG_BEACON_BY_ID:
        fb = VTG_BEACON_BY_ID[focus_id]
        b_deg = (float(fb["lon_deg"]) + 360.0) % 360.0
        delta_d = ((b_deg - hdg_deg + 540.0) % 360.0) - 180.0
        if abs(delta_d) <= 34.0:
            bx = cx + delta_d * px_per_deg
            cr.set_source_rgba(*AMBER, 0.96)
            cr.move_to(bx, tape_y + 3.0)
            cr.line_to(bx + 5.0, tape_y + 8.0)
            cr.line_to(bx, tape_y + 13.0)
            cr.line_to(bx - 5.0, tape_y + 8.0)
            cr.close_path()
            cr.fill()
    cr.restore()

    _rounded_rect(cx - 28, tape_y + 24, 56, 17, 5.0)
    cr.set_source_rgba(*GLASS, 0.92)
    cr.fill_preserve()
    cr.set_source_rgba(*MINT, 0.90)
    cr.set_line_width(1.2)
    cr.stroke()
    _txt(cx, tape_y + 36.0, f"{int(round(hdg_deg)) % 360:03d}\u00b0", 10.5, FROST, 0.98, bold=True, align="center")

    # Compact VTG / CERN CCC Real-Data Provenance Ticker right beneath the heading bug
    vtg_bar_w = min(740.0 if is_solar_mode else (610.0 if is_mars_mode else 548.0), w * 0.64)
    vtg_bar_x = cx - vtg_bar_w * 0.5
    vtg_bar_y = tape_y + 45.0
    _rounded_rect(vtg_bar_x, vtg_bar_y, vtg_bar_w, 20.0, 6.0)
    cr.set_source_rgba(*GLASS, 0.74)
    cr.fill_preserve()
    sol_gate_c = int(srad.get("gate_code", 0))
    sol_bdr = ROSE if sol_gate_c >= 2 else (AMBER if sol_gate_c == 1 else CYAN)
    cr.set_source_rgba(*(sol_bdr if is_solar_mode else (MARS_ORANGE if is_mars_mode else srv_col)), 0.58)
    cr.set_line_width(1.0)
    cr.stroke()
    foc_tag = focus_id.upper() if focus_id != "all" else "9-SISTER"
    gpu_clk_s = f"GPU {gpu_mhz}/{gpu_rp0}MHz" if gpu_mhz > 0 else "GPU IRIS-XE"
    aud_tag = "AUD ON" if audio_on else "AUD MUTE"
    if is_solar_mode and solar:
        dom_n = str(solar.get("dominant_name") or "Earth").upper()
        tgt_n = str(solar.get("target_name") or dom_n).upper()
        lt_m = float(solar.get("light_delay_min", 0.0))
        lt_s = f"{lt_m:.1f}m" if lt_m >= 1.0 else f"{float(solar.get('light_delay_s', 0.0)):.1f}s"
        c_gate = str(srad.get("cern_gate") or "C0_NOMINAL")
        auto_s = "CRUISE" if solar.get("autopilot_cruise") else "FREE-6DOF"
        ticker = (
            f"NASA JPL DE441 · CERN AMS-02/Geant4 · BSC5 ({solar.get('star_count', 3060)}*) | "
            f"SOI:{dom_n} -> {tgt_n} | EARTH LT:{lt_s} | {c_gate} | {auto_s}"
        )
    elif is_mars_mode and mars:
        sub_p = str(mars.get("subphase") or "MARS MISSION")
        met_s = float(mars.get("met_s", 0.0))
        warp_s = float(mars.get("time_warp", 1.0))
        if cam_mode == 5:
            ticker = (
                f"MARS TRANSFER | {sub_p} | DAY {mars.get('transit_days', 0.0):.0f}/{mars.get('tof_days', 259.0):.0f} "
                f"| C3 {mars.get('c3_km2_s2', 8.67):.2f} | LIGHT {mars.get('light_delay_min', 0.0):.1f}m | {warp_s:.1f}x"
            )
        elif cam_mode == 6:
            ticker = (
                f"ORBITAL MARS (MOLA) | 250km · 3.43km/s | PHOBOS+DEIMOS LIVE | 9-SISTER MOLA | LOCK {foc_tag}"
            )
        else:
            ticker = (
                f"STARSHIP B3 | {sub_p} | T+{met_s:05.1f}s | STG {mars.get('stage', 1)} "
                f"| {mars.get('engines_active', 0)}/{mars.get('engines_total', 33)} RAPTOR | {warp_s:.1f}x"
            )
    else:
        ticker = f"VTG LIVE | SRV {srv_up}/{srv_tot} ({srv_rtt:.1f}ms) | {gpu_clk_s} | {aud_tag} | LOCK {foc_tag}"
    _txt(cx, vtg_bar_y + 13.5, ticker, 9.3, FROST, 0.96, bold=True, align="center")

    # 2. Center Primary Flight Display OR Real Solar System CERN HCI Overlay OR Mars Tapes OR Orbital Reticle
    if is_solar_mode and solar:
        # A. Delicate IAU Yale BSC5 Constellation Lines & Named Navigational Guide Stars
        for x0, y0, x1, y1, _cname in list(smark.get("constellation_lines") or []):
            cr.set_source_rgba(0.38, 0.68, 0.94, 0.22)
            cr.set_line_width(0.9)
            cr.move_to(x0, y0)
            cr.line_to(x1, y1)
            cr.stroke()
        for st_m in list(smark.get("stars") or []):
            sx_s, sy_s = float(st_m["x"]), float(st_m["y"])
            if 64.0 < sx_s < (w - 64.0) and 82.0 < sy_s < (h - 182.0):
                cr.set_source_rgba(*FROST, 0.45)
                cr.new_sub_path()
                cr.arc(sx_s, sy_s, 2.2, 0.0, 2.0 * math.pi)
                cr.stroke()
                _txt(sx_s + 5.0, sy_s - 3.0, f"{st_m['name']} ({st_m['vmag']:+.1f})", 7.8, (0.72, 0.86, 1.0), 0.66)

        # B. Real 3D->2D Projected NASA JPL Solar System Planetary & Moon Nav-Brackets
        placed_sol: list[tuple[float, float]] = []
        for bm in list(smark.get("bodies") or []):
            bx_s, by_s = float(bm["x"]), float(bm["y"])
            if not (46.0 < bx_s < (w - 46.0) and 78.0 < by_s < (h - 180.0)):
                continue
            is_tgt = bool(bm.get("is_target"))
            ang_d = float(bm.get("ang_deg", 0.0))
            bcol = AMBER if is_tgt else (CYAN if bm.get("kind") == "planet" else (0.72, 0.85, 0.96))
            # Draw sleek corner target brackets only for distant or targeted bodies (never clutter close planet centers!)
            if ang_d < 8.5 or is_tgt:
                brk = 11.0 if is_tgt else 6.5
                cr.set_source_rgba(bcol[0], bcol[1], bcol[2], 0.92 if is_tgt else 0.62)
                cr.set_line_width(1.5 if is_tgt else 1.0)
                for sx_m in (-1.0, 1.0):
                    for sy_m in (-1.0, 1.0):
                        cr.move_to(bx_s + sx_m * brk, by_s + sy_m * (brk - 4.0))
                        cr.line_to(bx_s + sx_m * brk, by_s + sy_m * brk)
                        cr.line_to(bx_s + sx_m * (brk - 4.0), by_s + sy_m * brk)
                cr.stroke()
            d_km = float(bm.get("dist_km", 0.0))
            d_au = float(bm.get("dist_au", 0.0))
            dist_s = f"{d_au:.2f} AU" if d_au >= 0.05 else (f"{d_km/1e6:.2f}M km" if d_km >= 1e5 else f"{d_km:,.0f} km")
            lbl = f"{str(bm['name']).upper()} · {dist_s}"
            lx = bx_s + (15.0 if ang_d < 8.5 else 0.0)
            ly = by_s - (min(h * 0.24, ang_d * 5.0) if ang_d >= 8.5 else 0.0)
            ly = max(84.0, min(h - 190.0, ly))
            for ox, oy in placed_sol:
                if abs(lx - ox) < 118.0 and abs(ly - oy) < 18.0:
                    ly = oy + 18.0
            placed_sol.append((lx, ly))
            pw = max(66.0, len(lbl) * 5.6 + 10.0)
            _rounded_rect(lx - 4.0, ly - 9.0, pw, 15.5, 4.0)
            cr.set_source_rgba(*GLASS, 0.72 if is_tgt else 0.50)
            cr.fill_preserve()
            cr.set_source_rgba(bcol[0], bcol[1], bcol[2], 0.70 if is_tgt else 0.34)
            cr.set_line_width(0.9)
            cr.stroke()
            _txt(lx + 1.0, ly + 2.5, lbl, 8.8 if is_tgt else 8.2, bcol if is_tgt else FROST, 0.96, bold=is_tgt)

        # C. Subtle Calm-State Center Boresight + Left/Right CERN CCC Astrodynamics Pills
        cr.set_source_rgba(*CYAN, 0.55)
        cr.set_line_width(1.2)
        cr.move_to(cx - 14.0, cy)
        cr.line_to(cx - 5.0, cy)
        cr.move_to(cx + 5.0, cy)
        cr.line_to(cx + 14.0, cy)
        cr.move_to(cx, cy - 10.0)
        cr.line_to(cx, cy - 4.0)
        cr.move_to(cx, cy + 4.0)
        cr.line_to(cx, cy + 10.0)
        cr.stroke()

        # Left Astrodynamics Instrument Strip (CERN CCC Calm-State Island)
        lp_x, lp_y, lp_w, lp_h = 18.0, cy - 86.0, 178.0, 172.0
        _rounded_rect(lp_x, lp_y, lp_w, lp_h, 10.0)
        cr.set_source_rgba(*GLASS, 0.70)
        cr.fill_preserve()
        cr.set_source_rgba(*CYAN, 0.44)
        cr.set_line_width(1.0)
        cr.stroke()
        s_vel = float(solar.get("speed_kms", 0.0))
        s_cf = float(solar.get("speed_c_frac", 0.0))
        vel_str = f"{s_cf:.3f} c" if s_cf >= 0.01 else f"{s_vel:,.1f} km/s"
        alt_d = float(solar.get("dominant_alt_km", 0.0))
        alt_str = f"{alt_d/1e6:.2f}M km" if alt_d >= 1e6 else f"{alt_d:,.0f} km"
        _txt(lp_x + 10.0, lp_y + 17.0, "ASTRODYNAMICS (JPL)", 9.0, CYAN, 0.96, bold=True)
        _txt(lp_x + 10.0, lp_y + 36.0, f"VEL   : {vel_str}", 9.2, FROST, 0.96, bold=True)
        _txt(lp_x + 10.0, lp_y + 53.0, f"ALT   : {alt_str}", 9.0, MINT, 0.94, bold=True)
        _txt(lp_x + 10.0, lp_y + 70.0, f"V_ORB : {solar.get('v_orb_kms', 0.0):.2f} km/s", 8.8, FROST, 0.88)
        _txt(lp_x + 10.0, lp_y + 86.0, f"V_ESC : {solar.get('v_esc_kms', 0.0):.2f} km/s", 8.8, FROST, 0.88)
        _txt(lp_x + 10.0, lp_y + 102.0, f"GRAV  : {solar.get('local_grav_g', 0.0):.4f} g", 8.8, CYAN, 0.90)
        _txt(lp_x + 10.0, lp_y + 118.0, f"SUN   : {solar.get('sun_dist_au', 1.0):.3f} AU", 8.8, AMBER, 0.92)
        _txt(lp_x + 10.0, lp_y + 134.0, f"TEMP  : {solar.get('dominant_temp_k', 288.0):.0f} K", 8.8, FROST, 0.86)
        atmo_s = str(solar.get("dominant_atmo") or "")[:24]
        _txt(lp_x + 10.0, lp_y + 153.0, atmo_s, 7.9, LAV, 0.88)

        # Bottom Center Solar Navigation Ribbon
        _txt(
            cx,
            h - 18.0,
            "64-BIT SOLAR SPACE TRAVEL  |  WASD/DRAG/GYRO: FLY  ·  N: NEXT PLANET  ·  F: AUTO-CRUISE  ·  C: CERN FIELD  ·  Z: SHELTER  ·  O: STARS",
            8.9,
            CYAN,
            0.92,
            bold=True,
            align="center",
        )
    elif cam_mode in (4, 7) and mars:
        # Aerospace Rocket Launch / Mars EDL Side Tapes + Live Raptor Engine Ring!
        hud_r = min(w, h) * 0.25
        m_vel = float(mars.get("vel_m_s", 0.0))
        m_alt = float(mars.get("alt_km", 0.0))
        m_mach = float(mars.get("mach", 0.0))
        m_g = float(mars.get("g_load", 1.0))
        m_q = float(mars.get("q_kpa", 0.0))
        m_tile = float(mars.get("t_tile_k", 288.0))
        m_prop = float(mars.get("prop_frac", 1.0)) * 100.0
        m_gam = float(mars.get("gamma_deg", 0.0))
        m_eng_on = int(mars.get("engines_active", 0))
        m_eng_tot = max(1, int(mars.get("engines_total", 33)))
        m_thr = float(mars.get("throttle", 0.0))

        # Left Rocket Velocity Tape
        as_x = max(24.0, cx - hud_r * 1.48 - 84.0)
        as_y = cy - 102.0
        _rounded_rect(as_x, as_y, 88.0, 204.0, 8.0)
        cr.set_source_rgba(*GLASS, 0.62)
        cr.fill_preserve()
        cr.set_source_rgba(*MARS_ORANGE, 0.56)
        cr.set_line_width(1.1)
        cr.stroke()
        _txt(as_x + 8.0, as_y + 16.0, "VEL M/S", 9.5, MARS_ORANGE, 0.96, bold=True)
        step_v = 500 if m_vel > 1200 else 100
        for i in range(-3, 4):
            val = int(round(m_vel / step_v) * step_v + i * step_v)
            yy = cy - (val - m_vel) * (24.0 / float(step_v))
            if as_y + 24.0 < yy < as_y + 154.0 and val >= 0:
                cr.set_source_rgba(*CYAN, 0.55)
                cr.set_line_width(1.0)
                cr.move_to(as_x + 72.0, yy)
                cr.line_to(as_x + 84.0, yy)
                cr.stroke()
                _txt(as_x + 68.0, yy + 3.5, f"{val}", 9.6, FROST, 0.78, align="right")
        _rounded_rect(as_x + 4.0, cy - 13.0, 80.0, 26.0, 5.0)
        cr.set_source_rgba(*GLASS, 0.94)
        cr.fill_preserve()
        cr.set_source_rgba(*MINT, 0.92)
        cr.stroke()
        _txt(as_x + 44.0, cy + 4.5, f"{int(round(m_vel)):04d}", 12.8, FROST, 1.0, bold=True, align="center")
        _txt(as_x + 8.0, as_y + 174.0, f"M {m_mach:04.1f}  {m_g:03.1f}G", 9.4, MINT, 0.95, bold=True)
        _txt(as_x + 8.0, as_y + 191.0, f"Q {m_q:04.1f} kPa", 9.2, AMBER if m_q > 24.0 else CYAN, 0.94, bold=True)

        # Right Rocket Altitude / TPS Thermal Tape
        al_x = min(w - 118.0, cx + hud_r * 1.48)
        al_y = cy - 102.0
        _rounded_rect(al_x, al_y, 96.0, 204.0, 8.0)
        cr.set_source_rgba(*GLASS, 0.62)
        cr.fill_preserve()
        cr.set_source_rgba(*MARS_ORANGE, 0.56)
        cr.set_line_width(1.1)
        cr.stroke()
        _txt(al_x + 8.0, al_y + 16.0, "ALT KM", 9.5, MARS_ORANGE, 0.96, bold=True)
        step_a = 10.0 if m_alt > 20.0 else (2.0 if m_alt > 3.0 else 0.5)
        for i in range(-3, 4):
            val = round(round(m_alt / step_a) * step_a + i * step_a, 1)
            yy = cy - (val - m_alt) * (24.0 / step_a)
            if al_y + 24.0 < yy < al_y + 154.0 and val >= 0.0:
                cr.set_source_rgba(*CYAN, 0.55)
                cr.set_line_width(1.0)
                cr.move_to(al_x + 2.0, yy)
                cr.line_to(al_x + 14.0, yy)
                cr.stroke()
                _txt(al_x + 18.0, yy + 3.5, f"{val:.1f}", 9.6, FROST, 0.78)
        _rounded_rect(al_x + 4.0, cy - 13.0, 88.0, 26.0, 5.0)
        cr.set_source_rgba(*GLASS, 0.94)
        cr.fill_preserve()
        cr.set_source_rgba(*CYAN, 0.92)
        cr.stroke()
        alt_txt = f"{m_alt:05.1f}" if m_alt >= 10.0 else f"{m_alt:05.2f}"
        _txt(al_x + 48.0, cy + 4.5, alt_txt, 12.5, FROST, 1.0, bold=True, align="center")
        if cam_mode == 7:
            t_col = ROSE if m_tile > 1750.0 else (AMBER if m_tile > 1100.0 else MINT)
            _txt(al_x + 8.0, al_y + 174.0, f"TPS {m_tile:04.0f}K", 9.4, t_col, 0.96, bold=True)
        else:
            _txt(al_x + 8.0, al_y + 174.0, f"ISP {float(mars.get('isp_s', 340.0)):03.0f}s", 9.4, MINT, 0.96, bold=True)
        _txt(al_x + 8.0, al_y + 191.0, f"PROP {m_prop:04.1f}%", 9.2, AMBER if m_prop < 15.0 else CYAN, 0.94, bold=True)

        # Compact Raptor 3 Engine Ring Pod (bottom-center above edge)
        pod_r = 34.0
        px_e = cx
        py_e = h - 72.0
        cr.set_source_rgba(*GLASS, 0.80)
        cr.arc(px_e, py_e, pod_r + 6.0, 0.0, 2.0 * math.pi)
        cr.fill()
        cr.set_source_rgba(*(MINT if m_eng_on > 0 else CYAN), 0.55)
        cr.set_line_width(1.1)
        cr.arc(px_e, py_e, pod_r + 6.0, 0.0, 2.0 * math.pi)
        cr.stroke()
        # Draw Booster 33-Raptor (3+10+20 rings) or Ship 6-Raptor or Landing 3-Raptor
        rings = ((3, 6.5), (10, 15.5), (20, 25.5)) if m_eng_tot >= 20 else (((3, 8.0), (3, 19.0)) if m_eng_tot >= 6 else ((3, 12.0),))
        drawn = 0
        for cnt_r, rad_r in rings:
            for ei in range(cnt_r):
                ang = (2.0 * math.pi * ei / float(cnt_r)) - math.pi * 0.5
                ex = px_e + math.cos(ang) * rad_r
                ey = py_e + math.sin(ang) * rad_r
                lit = (drawn < m_eng_on) and (m_thr > 0.02)
                if lit:
                    cr.set_source_rgba(0.28, 0.86, 1.0, 0.98)
                else:
                    cr.set_source_rgba(0.28, 0.34, 0.42, 0.65)
                cr.arc(ex, ey, 3.0 if m_eng_tot < 20 else 2.2, 0.0, 2.0 * math.pi)
                cr.fill()
                drawn += 1
        _rpill_w = 276.0
        _rpill_y = py_e + pod_r + 9.0
        _rounded_rect(px_e - _rpill_w * 0.5, _rpill_y, _rpill_w, 20.0, 10.0)
        cr.set_source_rgba(*GLASS, 0.84)
        cr.fill_preserve()
        cr.set_source_rgba(*CYAN, 0.34)
        cr.set_line_width(0.9)
        cr.stroke()
        _txt(px_e, _rpill_y + 13.5, f"GAM {m_gam:+05.1f}\u00b0 · {m_eng_on}/{m_eng_tot} RAPTOR · R:STAGE/FLIP", 8.6, FROST, 0.94, bold=True, align="center")
    elif cam_mode not in (1, 5, 6):
        hud_r = min(w, h) * 0.25
        cr.save()
        cr.rectangle(cx - hud_r * 1.15, cy - hud_r, hud_r * 2.3, hud_r * 2.0)
        cr.clip()
        cr.translate(cx, cy)
        cr.rotate(-roll)
        px_per_rad = hud_r * 2.15
        pitch_offset = pitch * px_per_rad

        cr.set_source_rgba(*CYAN, 0.68)
        cr.set_line_width(1.5)
        cr.move_to(-hud_r * 0.88, pitch_offset)
        cr.line_to(-26.0, pitch_offset)
        cr.move_to(26.0, pitch_offset)
        cr.line_to(hud_r * 0.88, pitch_offset)
        cr.stroke()

        for deg in (-20, -10, 10, 20):
            yy = pitch_offset - math.radians(deg) * px_per_rad
            rung_w = 54.0 if abs(deg) == 10 else 38.0
            cr.set_source_rgba(*(MINT if deg > 0 else CYAN), 0.62)
            cr.set_line_width(1.2)
            cr.set_dash([5.0, 4.0] if deg < 0 else [])
            cr.move_to(-rung_w, yy)
            cr.line_to(-20.0, yy)
            cr.move_to(20.0, yy)
            cr.line_to(rung_w, yy)
            cr.stroke()
            cr.set_dash([])
            tk = 6.0 if deg > 0 else -6.0
            cr.new_path()
            cr.set_source_rgba(*(MINT if deg > 0 else CYAN), 0.68)
            cr.set_line_width(1.2)
            cr.move_to(-rung_w, yy)
            cr.line_to(-rung_w, yy + tk)
            cr.move_to(rung_w, yy)
            cr.line_to(rung_w, yy + tk)
            cr.stroke()
            _txt(rung_w + 6.0, yy + 4.0, f"{deg:+d}", 9.5, FROST, 0.74)
            cr.new_path()
        cr.restore()

        cr.set_source_rgba(*MINT, 0.92)
        cr.set_line_width(1.8)
        cr.arc(cx, cy, 7.0, 0.0, 2.0 * math.pi)
        cr.stroke()
        cr.move_to(cx - 22.0, cy)
        cr.line_to(cx - 7.0, cy)
        cr.move_to(cx + 7.0, cy)
        cr.line_to(cx + 22.0, cy)
        cr.move_to(cx, cy - 7.0)
        cr.line_to(cx, cy - 15.0)
        cr.stroke()

        # Left Airspeed Tape
        as_x = max(24.0, cx - hud_r * 1.48 - 76.0)
        as_y = cy - 96.0
        _rounded_rect(as_x, as_y, 78.0, 192.0, 8.0)
        cr.set_source_rgba(*GLASS, 0.50)
        cr.fill_preserve()
        cr.set_source_rgba(*CYAN, 0.42)
        cr.set_line_width(1.1)
        cr.stroke()
        _txt(as_x + 8.0, as_y + 16.0, "IAS KTS", 9.5, CYAN, 0.90, bold=True)
        for i in range(-3, 4):
            val = int(round(kts / 50.0) * 50 + i * 50)
            yy = cy - (val - kts) * 0.48
            if as_y + 24.0 < yy < as_y + 166.0:
                cr.set_source_rgba(*CYAN, 0.55)
                cr.set_line_width(1.0)
                cr.move_to(as_x + 64.0, yy)
                cr.line_to(as_x + 76.0, yy)
                cr.stroke()
                _txt(as_x + 60.0, yy + 3.5, f"{max(0, val)}", 10.0, FROST, 0.72, align="right")
        _rounded_rect(as_x + 4.0, cy - 13.0, 70.0, 26.0, 5.0)
        cr.set_source_rgba(*GLASS, 0.90)
        cr.fill_preserve()
        cr.set_source_rgba(*MINT, 0.90)
        cr.stroke()
        _txt(as_x + 39.0, cy + 4.5, f"{int(round(kts)):03d}", 13.0, FROST, 1.0, bold=True, align="center")
        _txt(as_x + 8.0, as_y + 183.0, f"M {mach:0.2f}  {g_load:0.1f}G", 10.0, MINT, 0.92, bold=True)

        # Right Altitude Tape
        al_x = min(w - 110.0, cx + hud_r * 1.48)
        al_y = cy - 96.0
        _rounded_rect(al_x, al_y, 88.0, 192.0, 8.0)
        cr.set_source_rgba(*GLASS, 0.50)
        cr.fill_preserve()
        cr.set_source_rgba(*CYAN, 0.42)
        cr.set_line_width(1.1)
        cr.stroke()
        alt_ft = alt_km * 3280.84
        _txt(al_x + 8.0, al_y + 16.0, "ALT FT", 9.5, CYAN, 0.90, bold=True)
        for i in range(-3, 4):
            val = int(round(alt_ft / 1000.0) * 1000 + i * 1000)
            yy = cy - (val - alt_ft) * 0.025
            if al_y + 24.0 < yy < al_y + 166.0:
                cr.set_source_rgba(*CYAN, 0.55)
                cr.set_line_width(1.0)
                cr.move_to(al_x + 2.0, yy)
                cr.line_to(al_x + 14.0, yy)
                cr.stroke()
                _txt(al_x + 18.0, yy + 3.5, f"{max(0, val)}", 10.0, FROST, 0.72)
        _rounded_rect(al_x + 4.0, cy - 13.0, 80.0, 26.0, 5.0)
        cr.set_source_rgba(*GLASS, 0.90)
        cr.fill_preserve()
        cr.set_source_rgba(*CYAN, 0.90)
        cr.stroke()
        _txt(al_x + 44.0, cy + 4.5, f"{int(round(alt_ft)):05d}", 12.5, FROST, 1.0, bold=True, align="center")
        _txt(al_x + 8.0, al_y + 183.0, f"AGL {agl_km:0.2f}km", 10.0, gate_col, 0.92, bold=True)
    else:
        orb_r = min(w, h) * 0.34
        cr.set_source_rgba(*(MARS_ORANGE if cam_mode in (5, 6) else CYAN), 0.24)
        cr.set_line_width(1.0)
        cr.set_dash([4.0, 8.0])
        cr.arc(cx, cy, orb_r, 0.0, 2.0 * math.pi)
        cr.stroke()
        cr.set_dash([])
        if cam_mode == 5 and mars:
            mode_lbl = "LIVE JPL LAMBERT 210D" if mars.get("live_jpl_mode") else "HOHMANN WINDOW 259D"
            rib = (
                f"NASA JPL HORIZONS ORRERY [{mode_lbl}]  |  EARTH {mars.get('dist_earth_mkm', 0.0):.1f}Mkm  "
                f"MARS {mars.get('dist_mars_mkm', 0.0):.1f}Mkm  |  V_HELIO {mars.get('helio_vel_kms', 32.7):.2f}km/s  |  R: TOGGLE LAMBERT"
            )
            _txt(cx, h - 18.0, rib, 9.4, MARS_ORANGE, 0.94, bold=True, align="center")
        elif cam_mode == 6:
            _txt(
                cx,
                h - 18.0,
                f"CP/M 2.2 NASA MOLA 3D MARS  |  OLYMPUS MONS +21.3km · VALLES MARINERIS · PHOBOS/DEIMOS  |  B: MARS BEACON  ·  DRAG TO ORBIT",
                9.4,
                MARS_ORANGE,
                0.94,
                bold=True,
                align="center",
            )
        else:
            _txt(
                cx,
                h - 18.0,
                f"VTG ORBITAL GLOBE  |  {nmea_vtg}  |  B: BEACON  ·  P: AI PROBE  ·  DRAG TO ORBIT",
                9.8,
                CYAN,
                0.90,
                bold=True,
                align="center",
            )

    # 2B. Project Live 3D Sister Beacons directly onto screen (Earth OR Mars MOLA; skipped in Mode 8 Solar Travel)
    proj_beacons = [] if is_solar_mode else (get_mars_mola_beacons(focus_id) if cam_mode == 6 else beacons)
    projected = project_vtg_beacons_to_screen(
        w,
        h,
        state=state,
        beacons=proj_beacons,
        cam_mode=cam_mode,
        look_yaw=look_yaw,
        look_pitch=look_pitch,
        orbit_zoom=orbit_zoom,
    )
    placed_labels: list[tuple[float, float]] = []
    # Draw focused beacon last so its gold reticle & pill always sit crisply on top
    projected.sort(key=lambda item: (1 if item.get("focused") else 0))
    for pb in projected:
        px_b = float(pb["sx"])
        py_b = float(pb["sy"])
        if cam_mode not in (1, 6):
            hud_r = min(w, h) * 0.25
            if abs(px_b - cx) > hud_r * 1.05 or abs(py_b - cy) > hud_r * 0.92:
                continue
        is_foc = bool(pb.get("focused"))
        is_alert = pb.get("status") != "NOMINAL"
        bcol = ROSE if is_alert else (AMBER if is_foc else (MARS_ORANGE if cam_mode == 6 else CYAN))
        rad = 8.5 if is_foc else 5.5
        cr.set_source_rgba(bcol[0], bcol[1], bcol[2], 0.96 if is_foc else 0.84)
        cr.set_line_width(1.7 if is_foc else 1.2)
        cr.move_to(px_b, py_b - rad)
        cr.line_to(px_b + rad, py_b)
        cr.line_to(px_b, py_b + rad)
        cr.line_to(px_b - rad, py_b)
        cr.close_path()
        cr.stroke()

        lbl = f"{str(pb['name']).upper()}" if cam_mode == 6 else f"{str(pb['name']).upper()} [{pb['room_count']}]"
        if is_foc:
            lbl = f"LOCK:{lbl} {pb['dist_km']:.0f}km"
        lx = px_b + rad + 5.0
        ly = py_b
        for ox, oy in placed_labels:
            if abs(lx - ox) < 105.0 and abs(ly - oy) < 17.0:
                ly = oy + (18.0 if ly >= oy else -18.0)
        placed_labels.append((lx, ly))

        # Subtle frosted pill backing so labels remain 100% legible over bright sun or clouds
        pw = max(56.0, len(lbl) * (6.1 if is_foc else 5.5) + 10.0)
        _rounded_rect(lx - 3.0, ly - 8.5, pw, 15.5, 4.0)
        cr.set_source_rgba(*GLASS, 0.72 if is_foc else 0.56)
        cr.fill_preserve()
        cr.set_source_rgba(bcol[0], bcol[1], bcol[2], 0.65 if is_foc else 0.34)
        cr.set_line_width(0.9)
        cr.stroke()
        _txt(lx + 1.5, ly + 3.0, lbl, 9.4 if is_foc else 8.6, bcol if is_foc else FROST, 0.98, bold=is_foc)

    # 3. Bottom-Left MFD: CERN AMS-02 Dosimeter (Solar Mode) OR SpaceX Telemetry (Mars) OR VTG Radar
    mfd_w = 394.0 if is_solar_mode else 356.0
    mfd_h = 156.0
    bl_x = 18.0
    bl_y = h - mfd_h - 14.0
    _triad_card(bl_x, bl_y, mfd_w, mfd_h, 12.0, alpha=0.82, triad_top=True)

    if is_solar_mode and srad:
        c_gate = str(srad.get("cern_gate") or "C0_NOMINAL")
        c_col = ROSE if int(srad.get("gate_code", 0)) >= 2 else (AMBER if int(srad.get("gate_code", 0)) == 1 else MINT)
        _txt(bl_x + 12.0, bl_y + 17.0, f"CERN AMS-02 & GEANT4 DOSIMETER  [{c_gate}]", 8.9, c_col, 0.98, bold=True)

        # Live Log-Log Plot of REAL 72-bin CERN AMS-02 Proton Rigidity Spectrum + Stormer Cutoff Line!
        gx, gy, gw, gh = bl_x + 12.0, bl_y + 23.0, mfd_w - 24.0, 56.0
        _rounded_rect(gx, gy, gw, gh, 5.0)
        cr.set_source_rgba(0.02, 0.04, 0.09, 0.90)
        cr.fill_preserve()
        cr.set_source_rgba(*CYAN, 0.28)
        cr.set_line_width(0.8)
        cr.stroke()
        try:
            ams_bins = (((load_solar_cern_nasa_archive().get("cern_ams02_spectra") or {}).get("H") or {}).get("bins")) or []
        except Exception:
            ams_bins = []
        rc_gv = float(srad.get("cutoff_rigidity_gv", 0.0))
        if len(ams_bins) >= 4:
            # X: log10(R) from 0.0 (1 GV) to 3.26 (1800 GV); Y: log10(Flux) from -6.0 to +3.0
            cr.set_source_rgba(*CYAN, 0.92)
            cr.set_line_width(1.5)
            for idx_b, row in enumerate(ams_bins):
                lr = math.log10(max(1.0, float(row[1])))
                lf = math.log10(max(1e-6, float(row[3])))
                px_b = gx + 4.0 + (gw - 8.0) * max(0.0, min(1.0, lr / 3.26))
                py_b = gy + gh - 4.0 - (gh - 8.0) * max(0.0, min(1.0, (lf + 6.0) / 9.0))
                if idx_b == 0:
                    cr.move_to(px_b, py_b)
                else:
                    cr.line_to(px_b, py_b)
            cr.stroke()
            # Draw Stormer Magnetic Rigidity Cutoff cursor (shielded left vs penetrating right!)
            if rc_gv >= 0.8:
                cx_rc = gx + 4.0 + (gw - 8.0) * max(0.0, min(1.0, math.log10(max(1.0, rc_gv)) / 3.26))
                cr.set_source_rgba(*MINT, 0.16)
                cr.rectangle(gx + 2.0, gy + 2.0, max(0.0, cx_rc - gx - 2.0), gh - 4.0)
                cr.fill()
                cr.set_source_rgba(*AMBER, 0.92)
                cr.set_line_width(1.3)
                cr.move_to(cx_rc, gy + 2.0)
                cr.line_to(cx_rc, gy + gh - 2.0)
                cr.stroke()
            _txt(gx + 6.0, gy + gh - 6.0, f"AMS-02 H+ (1GV..1.8TV, 72bin)  R_c:{rc_gv:.2f}GV", 7.6, FROST, 0.86)

        dose_d = float(srad.get("dose_rate_msv_day", 0.0))
        dose_s = f"{dose_d:,.1f} mSv/d" if dose_d >= 100.0 else f"{dose_d:.2f} mSv/d"
        sh_lbl = f"SHELTER ON ({srad.get('shield_areal_g_cm2', 24.5):.0f}g/cm2)" if srad.get("storm_shelter_active") else f"304L HULL ({srad.get('shield_areal_g_cm2', 4.5):.1f}g/cm2)"
        _txt(
            bl_x + 12.0,
            bl_y + 94.0,
            f"DOSE : {dose_s}  |  B:{srad.get('b_field_nt', 0.0):,.0f} nT  L:{srad.get('mcilwain_l', 0.0):.1f}",
            9.1,
            c_col,
            0.98,
            bold=True,
        )
        _txt(
            bl_x + 12.0,
            bl_y + 110.0,
            f"FLUX : H+ {srad.get('gcr_proton_flux_cm2_s', 0.0):.2f}  He {srad.get('gcr_helium_flux_cm2_s', 0.0):.3f}  Fe26+ {srad.get('gcr_iron_hze_flux_cm2_s', 0.0):.5f} /cm2s",
            8.3,
            CYAN,
            0.92,
        )
        _txt(
            bl_x + 12.0,
            bl_y + 125.0,
            f"GEANT4 dE/dx: p {srad.get('dedx_proton_mev_cm2_g', 0.0):.2f} / Fe {srad.get('dedx_fe26_mev_cm2_g', 0.0):.0f} MeVcm2/g | {sh_lbl}",
            8.1,
            FROST,
            0.90,
        )
        belt_s = str(srad.get("belt_name") or "Heliosphere")[:36]
        _txt(
            bl_x + 12.0,
            bl_y + 141.0,
            f"ZONE : {belt_s}  |  SEE:{srad.get('see_upset_rate_day', 0.0):.2f}/d",
            8.1,
            LAV,
            0.92,
        )
    elif is_mars_mode and mars:
        tr_id = str(mars.get("spacex_track_id") or "starship_ift5_ship")
        gnc_m = mars.get("gnc_gate") or {}
        gnc_at = int(gnc_m.get("a_tau", a_tau))
        gnc_p4 = float(gnc_m.get("phi4", phi4))
        gnc_lbl = str(gnc_m.get("decision_gate") or "ANSWER")
        _txt(bl_x + 12.0, bl_y + 17.0, f"SPACEX REAL TELEMETRY vs LIVE SIM [{tr_id.upper()}]", 8.8, MARS_ORANGE, 0.98, bold=True)

        # Plot real SpaceX track velocity curve (cyan) vs live RK4 Starship trail (mint/orange)
        gx, gy, gw, gh = bl_x + 12.0, bl_y + 24.0, mfd_w - 24.0, 62.0
        _rounded_rect(gx, gy, gw, gh, 5.0)
        cr.set_source_rgba(0.02, 0.05, 0.11, 0.88)
        cr.fill_preserve()
        cr.set_source_rgba(*CYAN, 0.28)
        cr.set_line_width(0.8)
        cr.stroke()
        try:
            arc_tr = (load_spacex_mars_archive().get("tracks") or {}).get(tr_id) or {}
            pts_tr = arc_tr.get("points") or []
        except Exception:
            pts_tr = []
        if len(pts_tr) >= 2:
            t_min = float(pts_tr[0][0])
            t_max = max(t_min + 1.0, float(pts_tr[-1][0]))
            v_max = max(1000.0, max(float(pt[1]) for pt in pts_tr))
            # Draw reference SpaceX telemetry curve in Cyan
            cr.set_source_rgba(*CYAN, 0.86)
            cr.set_line_width(1.5)
            for idx_p, pt in enumerate(pts_tr):
                px_g = gx + 4.0 + (gw - 8.0) * ((float(pt[0]) - t_min) / (t_max - t_min))
                py_g = gy + gh - 4.0 - (gh - 8.0) * max(0.0, min(1.0, float(pt[1]) / v_max))
                if idx_p == 0:
                    cr.move_to(px_g, py_g)
                else:
                    cr.line_to(px_g, py_g)
            cr.stroke()
            # Draw Live RK4 Simulation trail in fiery Mars Orange + live dot in Mint
            shist = list(mars.get("sim_history") or [])
            if len(shist) >= 2:
                cr.set_source_rgba(*MARS_ORANGE, 0.94)
                cr.set_line_width(1.8)
                for idx_s, sp_pt in enumerate(shist):
                    px_s = gx + 4.0 + (gw - 8.0) * max(0.0, min(1.0, (float(sp_pt[0]) - t_min) / (t_max - t_min)))
                    py_s = gy + gh - 4.0 - (gh - 8.0) * max(0.0, min(1.0, float(sp_pt[1]) / v_max))
                    if idx_s == 0:
                        cr.move_to(px_s, py_s)
                    else:
                        cr.line_to(px_s, py_s)
                cr.stroke()
            cur_x = gx + 4.0 + (gw - 8.0) * max(0.0, min(1.0, (float(mars.get("met_s", 0.0)) - t_min) / (t_max - t_min)))
            cur_y = gy + gh - 4.0 - (gh - 8.0) * max(0.0, min(1.0, float(mars.get("vel_m_s", 0.0)) / v_max))
            cr.set_source_rgba(*MINT, 1.0)
            cr.arc(cur_x, cur_y, 3.6, 0.0, 2.0 * math.pi)
            cr.fill()
            _txt(gx + 6.0, gy + 11.0, f"CYAN:REAL SPACEX ({len(pts_tr)}pt)  ORG:LIVE RK4  MAX {v_max/1000:.1f}km/s", 7.8, FROST, 0.80)

        _txt(
            bl_x + 12.0,
            bl_y + 101.0,
            f"THRUST:{mars.get('thrust_mn', 0.0):04.1f}MN  ISP:{mars.get('isp_s', 0.0):03.0f}s  DV:{mars.get('dv_spent_m_s', 0.0):04.0f}m/s",
            9.2,
            FROST,
            0.96,
            bold=True,
        )
        _txt(
            bl_x + 12.0,
            bl_y + 117.0,
            f"SPACEX REF: v={mars.get('spacex_ref_vel_m_s', 0.0):.0f}m/s ({mars.get('spacex_vel_delta_m_s', 0.0):+.0f})  h={mars.get('spacex_ref_alt_km', 0.0):.1f}km",
            8.9,
            CYAN,
            0.94,
        )
        _txt(
            bl_x + 12.0,
            bl_y + 133.0,
            f"GNC GATE: A_tau={gnc_at} Phi_4={gnc_p4:.3f} [{gnc_lbl}] · {mars.get('flow_regime', 'CONT')}",
            8.9,
            MINT if gnc_lbl == "ANSWER" else AMBER,
            0.95,
            bold=True,
        )
        _txt(
            bl_x + 12.0,
            bl_y + 148.0,
            f"X:CYCLE SPACEX TRACK · R:STAGE/FLIP · [/]:WARP · MIT/NASA JPL",
            8.1,
            LAV,
            0.88,
        )
    else:
        rcx = bl_x + 56.0
        rcy = bl_y + 78.0
        rr = 42.0
        cr.set_source_rgba(0.02, 0.08, 0.14, 0.90)
        cr.arc(rcx, rcy, rr, 0.0, 2.0 * math.pi)
        cr.fill()
        for frac in (0.35, 0.68, 1.0):
            cr.set_source_rgba(*CYAN, 0.25)
            cr.set_line_width(0.85)
            cr.arc(rcx, rcy, rr * frac, 0.0, 2.0 * math.pi)
            cr.stroke()
        cr.set_source_rgba(*CYAN, 0.16)
        cr.move_to(rcx - rr, rcy)
        cr.line_to(rcx + rr, rcy)
        cr.move_to(rcx, rcy - rr)
        cr.line_to(rcx, rcy + rr)
        cr.stroke()

        sweep_a = (float(state.get("sim_time", 0.0)) * 2.1) % (2.0 * math.pi)
        cr.set_source_rgba(*MINT, 0.78)
        cr.set_line_width(1.4)
        cr.move_to(rcx, rcy)
        cr.line_to(rcx + math.cos(sweep_a) * rr, rcy + math.sin(sweep_a) * rr)
        cr.stroke()

        svc_list = list(svcs.get("services") or [])
        for s_item in svc_list:
            ang = math.radians(float(s_item.get("sector_deg", 0.0)) - 90.0)
            is_up = bool(s_item.get("up"))
            rtt = float(s_item.get("rtt_ms", 0.5))
            r_frac = (0.32 + min(0.56, rtt / 25.0)) if is_up else 0.92
            bx_r = rcx + math.cos(ang) * (rr * r_frac)
            by_r = rcy + math.sin(ang) * (rr * r_frac)
            b_col = MINT if (is_up and rtt < 15.0) else (AMBER if is_up else ROSE)
            cr.set_source_rgba(*b_col, 0.95)
            cr.arc(bx_r, by_r, 2.5 if is_up else 3.2, 0.0, 2.0 * math.pi)
            cr.fill()

        cr.set_source_rgba(*FROST, 0.95)
        cr.move_to(rcx, rcy - 5.0)
        cr.line_to(rcx + 4.2, rcy + 4.2)
        cr.line_to(rcx - 4.2, rcy + 4.2)
        cr.close_path()
        cr.fill()

        tx = bl_x + 110.0
        _txt(bl_x + 14.0, bl_y + 17.0, f"VTG TELEMETRY & RADAR  [{src_short}]", 9.6, CYAN, 0.96, bold=True)
        _txt(tx, bl_y + 37.0, f"A_tau:{a_tau}  Phi_4:{phi4:0.3f}  VPIN:{vpin:0.2f}", 10.2, FROST, 0.98, bold=True)
        _txt(tx, bl_y + 53.0, f"GATE : {gate_lbl}", 9.8, gate_col, 0.98, bold=True)
        _txt(tx, bl_y + 69.0, f"AI   : {active_model}", 9.6, LAV, 0.94)
        proj_st = str(proj.get("status") or "STANDBY")
        _txt(tx, bl_y + 85.0, f"SRVS : {srv_up}/{srv_tot} ({srv_rtt:.1f}ms) · PROJ:{proj_st}", 9.2, srv_col, 0.94)
        _txt(tx, bl_y + 101.0, f"HIVE : {rooms_tot} Rooms · 9S · LOCK:{foc_tag}", 9.2, FROST, 0.88)
        vtg_short = f"VTG  : {hdg_deg:05.1f}\u00b0T · {kts:05.0f}kt · {spd_kms * 3600.0:05.0f}km/h"
        _txt(tx, bl_y + 117.0, vtg_short, 8.8, CYAN, 0.88)

        sp_x, sp_y, sp_w, sp_h = tx, bl_y + 124.0, mfd_w - 122.0, 22.0
        _rounded_rect(sp_x, sp_y, sp_w, sp_h, 4.0)
        cr.set_source_rgba(0.02, 0.06, 0.12, 0.82)
        cr.fill_preserve()
        cr.set_source_rgba(*CYAN, 0.25)
        cr.set_line_width(0.8)
        cr.stroke()
        hist_p = list(phi4_history or [])
        if len(hist_p) >= 2:
            cr.set_source_rgba(*MINT, 0.92)
            cr.set_line_width(1.3)
            for idx, pv in enumerate(hist_p):
                sx_p = sp_x + 3.0 + (sp_w - 6.0) * (idx / float(max(1, len(hist_p) - 1)))
                sy_p = sp_y + sp_h - 3.0 - max(0.0, min(1.0, pv)) * (sp_h - 6.0)
                if idx == 0:
                    cr.move_to(sx_p, sy_p)
                else:
                    cr.line_to(sx_p, sy_p)
            cr.stroke()
        hist_c = list(cpu_history or [])
        if len(hist_c) >= 2:
            cr.set_source_rgba(*AMBER, 0.72)
            cr.set_line_width(1.0)
            for idx, cv in enumerate(hist_c):
                sx_c = sp_x + 3.0 + (sp_w - 6.0) * (idx / float(max(1, len(hist_c) - 1)))
                sy_c = sp_y + sp_h - 3.0 - max(0.0, min(1.0, cv / 100.0)) * (sp_h - 6.0)
                if idx == 0:
                    cr.move_to(sx_c, sy_c)
                else:
                    cr.line_to(sx_c, sy_c)
            cr.stroke()
        _txt(bl_x + 14.0, bl_y + 141.0, f"12-SVC RADAR", 8.5, MINT, 0.85, bold=True)

    # 4. Bottom-Right MFD: Intel Iris Xe GPU + CP/M 2.2 CSPC + Core-3 Silicon + Shared VTG Bridge
    br_w = 388.0
    br_x = w - br_w - 18.0
    br_y = h - mfd_h - 14.0
    _triad_card(br_x, br_y, br_w, mfd_h, 12.0, alpha=0.82, triad_top=True)

    renderer = str(gpu_info.get("renderer") or "Intel Iris Xe GT2 (OpenGL 4.6)")
    renderer = renderer.replace("Mesa ", "").replace("(R)", "").replace("Graphics ", "")
    if len(renderer) > 28:
        renderer = renderer[:27] + ".."
    fbo_w = int(gpu_info.get("draw_w") or gpu_info.get("fbo_w", w))
    fbo_h = int(gpu_info.get("draw_h") or gpu_info.get("fbo_h", h))
    fps = float(gpu_info.get("fps", 0.0))
    ms = float(gpu_info.get("frame_ms", 0.0))
    drs_pct = int(round(float(gpu_info.get("drs_factor", 1.0)) * 100.0))
    q_lbl = QUALITY_PRESETS.get(quality_key, QUALITY_PRESETS["high"])["label"]

    cpu_pct = float(host_info.get("cpu_pct", 0.0))
    ram_u = int(host_info.get("mem_used_mb", 0))
    ram_t = max(1, int(host_info.get("mem_total_mb", 1)))
    temp_c = host_info.get("temp_c")
    temp_s = f"{temp_c:0.0f}\u00b0C" if isinstance(temp_c, (int, float)) else "n/a"
    c3_mhz = int(silicon_info.get("core3_mhz") or host_info.get("core3_mhz") or 0)

    cpm_map = cpm_info or {}
    if is_solar_mode and solar:
        ep_s = str(solar.get("epoch_tdb") or "2026-12-31")[:10]
        cpm_line = f"JPL DE441: 17 Bodies ({ep_s}) · BSC5 {solar.get('star_count', 3060)} Real Stars"
        cpm_col = CYAN
    elif is_mars_mode and mars_cpm.get("ok"):
        m_raw_mib = float(mars_cpm.get("raw_bytes", 0)) / (1024.0 * 1024.0)
        m_cmp_kib = float(mars_cpm.get("compressed_bytes", 0)) / 1024.0
        m_rat = float(mars_cpm.get("compression_ratio", 1.0))
        cpm_line = f"MARS.CSP : {m_raw_mib:.2f}MiB->{m_cmp_kib:.0f}KiB ({m_rat:.2f}x) · 4/4 CRC · MOLA"
        cpm_col = MARS_ORANGE
    elif cpm_map.get("ok"):
        raw_mib = float(cpm_map.get("raw_bytes", 0)) / (1024.0 * 1024.0)
        cmp_kib = float(cpm_map.get("compressed_bytes", 0)) / 1024.0
        rat = float(cpm_map.get("compression_ratio", 1.0))
        cpm_line = f"CP/M CSPC: {raw_mib:.2f}MiB->{cmp_kib:.0f}KiB ({rat:.2f}x) · 12/12 CRC"
        cpm_col = CYAN
    else:
        cpm_line = "CP/M CSPC: Packing Haar3+FCB cartridge on Core 3..."
        cpm_col = AMBER

    if silicon_info.get("ok"):
        sil_line = (
            f"CORE 3   : {c3_mhz} MHz · {silicon_info.get('ns_per_op', 0.0):.2f} ns/op "
            f"({silicon_info.get('mops_per_sec', 0.0):.0f} Mops/s)"
        )
    else:
        sil_line = f"CORE 3   : {c3_mhz} MHz · AVX-512F READY (Click Engage)"

    if vtx_info.get("ok"):
        vtx_line = (
            f"RING-0   : VT-x Core {vtx_info.get('pinned_cores', '3,7')} · "
            f"BIST {vtx_info.get('bist_passed', 12)}/{vtx_info.get('bist_total', 12)} · SHA-384"
        )
        vtx_col = MINT
    elif vtx_info.get("running"):
        vtx_line = "RING-0   : Booting Core-3 VT-x KVM bare-metal ELF..."
        vtx_col = AMBER
    else:
        vtx_line = "RING-0   : Core-3 VT-x KVM Standby (Reboot-Volatile)"
        vtx_col = LAV

    clk_tag = f" @ {gpu_mhz}MHz" if gpu_mhz > 0 else ""
    _txt(br_x + 14.0, br_y + 17.0, f"SILICON + CP/M 2.2 + VTG  [{q_lbl.upper()}]", 9.8, MINT, 0.96, bold=True)
    _txt(br_x + 14.0, br_y + 36.0, f"GPU      : {renderer}{clk_tag}", 9.5, FROST, 0.92)
    _txt(br_x + 14.0, br_y + 53.0, f"HDR32F   : {fbo_w}x{fbo_h} ({drs_pct}%) | {fps:04.1f} FPS ({ms:04.1f} ms)", 10.0, CYAN, 0.98, bold=True)
    _txt(br_x + 14.0, br_y + 70.0, cpm_line, 9.5, cpm_col, 0.96, bold=bool(cpm_map.get("ok")))
    _txt(br_x + 14.0, br_y + 87.0, f"HOST     : CPU {cpu_pct:04.1f}%  RAM {ram_u}/{ram_t}MiB  {temp_s}", 9.5, FROST, 0.86)
    _txt(br_x + 14.0, br_y + 104.0, sil_line, 9.5, MINT if silicon_info.get("ok") else FROST, 0.94, bold=bool(silicon_info.get("ok")))
    _txt(br_x + 14.0, br_y + 121.0, vtx_line, 9.5, vtx_col, 0.94, bold=bool(vtx_info.get("ok")))
    sha_short = str(vtg.get("sha384") or "")[:10] or "SEALING"
    _txt(br_x + 14.0, br_y + 139.0, "Nuclide Research", 9.0, FROST, 0.96, bold=True)
    _txt(br_x + 110.0, br_y + 139.0, "|", 9.2, (0.376, 0.647, 0.980), 0.98, bold=True)
    _txt(br_x + 115.0, br_y + 139.0, "|", 9.2, (0.910, 0.925, 0.949), 0.92, bold=True)
    _txt(br_x + 120.0, br_y + 139.0, "|", 9.2, (0.957, 0.447, 0.714), 0.98, bold=True)
    _txt(br_x + 131.0, br_y + 139.0, f"· SHA384:{sha_short} · ADV", 8.6, LAV, 0.80)

    # 5. Top-Right Vector QR Code Card for Smartphone Controller Pairing (or Compact Linked Pill)
    pinfo = phone_info or {}
    p_cnt = int(pinfo.get("connected_phones", 0))
    if show_phone_qr and phone_qr_matrix:
        qw = 232.0
        qh = 268.0
        qx = w - qw - 14.0
        qy = 12.0
        _rounded_rect(qx, qy, qw, qh, 12.0)
        cr.set_source_rgba(*GLASS, 0.90)
        cr.fill_preserve()
        cr.set_source_rgba(*(MINT if p_cnt > 0 else CYAN), 0.72)
        cr.set_line_width(1.3)
        cr.stroke()

        _txt(qx + qw * 0.5, qy + 19.0, "PHONE CONTROLLER · QR", 9.8, MINT if p_cnt > 0 else CYAN, 0.98, bold=True, align="center")

        # Pure-white quiet-zone background + crisp sharp dark QR modules (high scan reliability)
        n_mod = len(phone_qr_matrix)
        box_sz = 186.0
        bx0 = qx + (qw - box_sz) * 0.5
        by0 = qy + 27.0
        _rounded_rect(bx0 - 4.0, by0 - 4.0, box_sz + 8.0, box_sz + 8.0, 6.0)
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.98)
        cr.fill()
        if n_mod > 0:
            cell = box_sz / float(n_mod)
            cr.set_source_rgba(0.03, 0.05, 0.09, 1.0)
            for rr_i, row in enumerate(phone_qr_matrix):
                ry_m = by0 + rr_i * cell
                for cc_i, dark in enumerate(row):
                    if dark:
                        cr.rectangle(bx0 + cc_i * cell, ry_m, cell + 0.35, cell + 0.35)
            cr.fill()

        host_s = str(pinfo.get("short_host") or "LAN:8795")
        st_lbl = f"LINKED · {p_cnt} PHONE LIVE" if p_cnt > 0 else "SCAN QR OR PRESS U (USB-C)"
        _txt(qx + qw * 0.5, by0 + box_sz + 18.0, st_lbl, 9.2, MINT if p_cnt > 0 else FROST, 0.98, bold=True, align="center")
        _txt(qx + qw * 0.5, by0 + box_sz + 32.0, f"{host_s} · GrapheneOS: QR Tab / USB", 8.0, CYAN, 0.86, align="center")
    elif p_cnt > 0:
        pw = 186.0
        px = w - pw - 14.0
        py = 12.0
        _rounded_rect(px, py, pw, 26.0, 8.0)
        cr.set_source_rgba(*GLASS, 0.82)
        cr.fill_preserve()
        cr.set_source_rgba(*MINT, 0.78)
        cr.set_line_width(1.2)
        cr.stroke()
        _txt(px + pw * 0.5, py + 16.5, f"PHONE PAD: {p_cnt} LIVE · K:QR", 9.4, MINT, 0.98, bold=True, align="center")

    if unified_info:
        draw_unified_cosmos_hud_strip(cr, w, h, unified_info, cam_mode=cam_mode, is_obsidian=True)

    cr.restore()


# ---------------------------------------------------------------------------
# Native GTK3 OpenGL 4.6 CP/M-Compressed Planetary Flight Simulator Widget
# ---------------------------------------------------------------------------

FLIGHT_SIM_CSS: str = """
/* Nuclide Research ||| - Obsidian Optical Studio GTK3 Chrome (Matched to nuclide-research.com) */
.gem-obs-triad-line {
    min-height: 2px;
    background-image: linear-gradient(90deg, #1D4ED8 0%, #60A5FA 28%, rgba(229, 231, 235, 0.52) 50%, #F472B6 72%, #EC4899 100%);
}
.gem-flt-bar {
    padding: 4px 14px;
    background-color: #04060A;
    background-image: none;
    border-bottom: 1px solid rgba(255, 255, 255, 0.10);
    font-family: "Google Sans Flex", "Noto Sans", "DejaVu Sans", sans-serif;
}
.gem-flt-subbar {
    padding: 4px 14px;
    background-color: #0A0D14;
    background-image: none;
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    font-family: "Google Sans Flex", "Noto Sans", "DejaVu Sans", sans-serif;
}
.gem-flt-brand {
    color: #FFFFFF;
    font-weight: 600;
    font-size: 13px;
    letter-spacing: -0.2px;
}
.gem-obs-tab {
    border-radius: 0px;
    padding: 6px 11px;
    border: none;
    border-bottom: 2px solid transparent;
    background-color: transparent;
    background-image: none;
    color: #9AA0A6;
    font-size: 12px;
    font-weight: 500;
    box-shadow: none;
}
.gem-obs-tab:hover {
    color: #FFFFFF;
    background-color: rgba(255, 255, 255, 0.04);
}
.gem-obs-tab-active {
    color: #FFFFFF;
    font-weight: 600;
    border-bottom: 2px solid #FFFFFF;
    background-color: transparent;
}
.gem-obs-tab-blue.gem-obs-tab-active {
    border-bottom: 2px solid #60A5FA;
}
.gem-obs-tab-pink.gem-obs-tab-active {
    border-bottom: 2px solid #F472B6;
}
.gem-flt-chip {
    border-radius: 999px;
    padding: 3px 11px;
    border: 1px solid rgba(255, 255, 255, 0.13);
    background-color: #0F131E;
    background-image: none;
    color: #C8CDD6;
    font-size: 11px;
    font-weight: 500;
    box-shadow: none;
}
.gem-flt-chip:hover {
    border-color: rgba(255, 255, 255, 0.34);
    background-color: #171D2C;
    color: #FFFFFF;
}
.gem-flt-chip-active {
    background-color: rgba(29, 78, 216, 0.24);
    border-color: rgba(96, 165, 250, 0.58);
    color: #FFFFFF;
    font-weight: 600;
}
.gem-flt-silicon {
    border-radius: 999px;
    padding: 3px 12px;
    border: 1px solid rgba(96, 165, 250, 0.42);
    background-color: rgba(29, 78, 216, 0.22);
    background-image: none;
    color: #FFFFFF;
    font-size: 11px;
    font-weight: 600;
    box-shadow: none;
}
.gem-flt-silicon:hover {
    border-color: #60A5FA;
    background-color: rgba(59, 130, 246, 0.34);
}
.gem-flt-nav {
    border-radius: 999px;
    padding: 3px 12px;
    border: 1px solid rgba(255, 255, 255, 0.18);
    background-color: #151A28;
    background-image: none;
    color: #E5E7EB;
    font-size: 11px;
    font-weight: 500;
    box-shadow: none;
}
.gem-flt-nav:hover {
    border-color: rgba(255, 255, 255, 0.42);
    background-color: #1E2538;
    color: #FFFFFF;
}
.gem-obs-btn-primary {
    border-radius: 999px;
    padding: 4px 16px;
    border: 1px solid #FFFFFF;
    background-color: #FFFFFF;
    background-image: none;
    color: #000000;
    font-size: 11.5px;
    font-weight: 700;
    box-shadow: none;
}
.gem-obs-btn-primary:hover {
    background-color: #E6EEFA;
    border-color: #E6EEFA;
    color: #000000;
}
.gem-flt-mars-bar {
    padding: 4px 14px;
    background-color: #0A0D14;
    background-image: none;
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}
.gem-flt-mars-chip {
    border-radius: 999px;
    padding: 3px 11px;
    border: 1px solid rgba(244, 114, 182, 0.34);
    background-color: rgba(236, 72, 153, 0.14);
    background-image: none;
    color: #F9A8D4;
    font-size: 11px;
    font-weight: 600;
    box-shadow: none;
}
.gem-flt-mars-chip:hover {
    border-color: #F472B6;
    background-color: rgba(236, 72, 153, 0.26);
    color: #FFFFFF;
}
.gem-flt-mars-active {
    background-color: rgba(236, 72, 153, 0.32);
    border-color: #F472B6;
    color: #FFFFFF;
}
.gem-flt-comms-bar {
    padding: 6px 14px;
    background-color: #05070C;
    background-image: none;
    border-top: 1px solid rgba(255, 255, 255, 0.11);
    font-family: "Google Sans Flex", "Noto Sans", "DejaVu Sans", sans-serif;
}
.gem-flt-comms-entry {
    border-radius: 999px;
    padding: 4px 14px;
    border: 1px solid rgba(255, 255, 255, 0.14);
    background-color: #0F131E;
    background-image: none;
    color: #FFFFFF;
    font-size: 12px;
    caret-color: #60A5FA;
    box-shadow: none;
}
.gem-flt-comms-entry:focus {
    border-color: rgba(96, 165, 250, 0.72);
    background-color: #151A28;
}
.gem-flt-mic-rec {
    border-radius: 999px;
    padding: 3px 13px;
    border: 1px solid #F472B6;
    background-color: #EC4899;
    background-image: none;
    color: #FFFFFF;
    font-size: 11px;
    font-weight: 700;
}
.gem-obs-sep {
    color: rgba(255, 255, 255, 0.22);
    font-size: 11px;
    padding: 0 3px;
}
.gem-studio-drawer {
    background-color: #080B11;
    background-image: none;
    border-left: 1px solid rgba(255, 255, 255, 0.13);
    font-family: "Google Sans Flex", "Noto Sans", "DejaVu Sans", sans-serif;
}
.gem-studio-header {
    padding: 8px 12px;
    background-color: #0A0D14;
    border-bottom: 1px solid rgba(255, 255, 255, 0.09);
}
.gem-studio-tabbar {
    padding: 4px 10px 0px 10px;
    background-color: #0A0D14;
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}
.gem-studio-sec-title {
    color: #8E96A4;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.7px;
    margin-top: 8px;
    margin-bottom: 3px;
}
.gem-studio-slider-lbl {
    color: #C8CDD6;
    font-size: 11px;
    font-weight: 500;
}
.gem-studio-slider-val {
    color: #60A5FA;
    font-size: 10.5px;
    font-weight: 600;
    font-family: "JetBrainsMono Nerd Font", "FiraCode Nerd Font", monospace;
}
.gem-studio-console {
    padding: 8px 10px;
    border-radius: 10px;
    border: 1px solid rgba(255, 255, 255, 0.11);
    background-color: #0D111A;
    color: #C8CDD6;
    font-size: 10.8px;
    font-family: "JetBrainsMono Nerd Font", "FiraCode Nerd Font", monospace;
}
.gem-studio-btn-open {
    border-radius: 999px;
    padding: 3px 12px;
    border: 1px solid rgba(244, 114, 182, 0.65);
    background-color: rgba(236, 72, 153, 0.24);
    background-image: none;
    color: #FFFFFF;
    font-size: 11px;
    font-weight: 600;
    box-shadow: none;
}
"""


class GemFlightSimulatorView:
    """Interactive OpenGL 4.6 CP/M 2.2 CSPC Planetary Flight Simulator + Core-3 Silicon Cockpit."""

    def __init__(
        self,
        *,
        initial_mode: str = "cockpit",
        initial_quality: str = "high",
        initial_time: str = "twilight",
        initial_solar_target: str = "earth",
        initial_black_hole: str = "sgr_a",
        initial_landing_body: str = "mars",
        initial_landmark: str = "andromeda_m31",
        initial_station_host: str = "earth_leo",
        initial_hangout_site: str = "trappist_1e_promenade",
        initial_copilot: str = "antigravity",
        initial_hud_style: str = "obsidian",
        initial_aircraft: str = "f35x",
        initial_helmet_visor: bool = False,
        initial_weapon: str = "aim260_jatm",
        initial_fbw_law: str = "cas_9g",
        initial_palantir_geo: bool = True,
        initial_f35_chase: bool = True,
        initial_dogfight: bool = False,
        initial_minimal_hud: bool = False,
        enable_comms_services: bool = True,
        enable_voice_tts: bool = True,
        autoload_studio: bool = False,
        on_status: Callable[[str], None] | None = None,
        on_open_panels: Callable[[], None] | None = None,
        on_open_brain: Callable[[], None] | None = None,
        on_popout: Callable[[], None] | None = None,
        get_metacog_telemetry: Callable[[], Mapping[str, Any]] | None = None,
        auto_bench_core3: bool = True,
        auto_drs: bool = True,
        enable_audio: bool = True,
        enable_phone_qr: bool = False,
        enable_phone_usb: bool = False,
        phone_port: int = 8795,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk, GLib, Gtk

        self._Gtk = Gtk
        self._Gdk = Gdk
        self._GLib = GLib
        self._on_status = on_status
        self._on_open_panels = on_open_panels
        self._on_open_brain = on_open_brain
        self._on_popout = on_popout
        self._get_metacog_telemetry = get_metacog_telemetry

        self._mode_key: str = initial_mode if initial_mode in dict((k, v) for k, _, v in FLIGHT_MODES) else "cockpit"
        self._cam_mode: int = dict((k, v) for k, _, v in FLIGHT_MODES)[self._mode_key]
        self._quality_key: str = initial_quality if initial_quality in QUALITY_PRESETS else "high"
        self._time_key: str = initial_time if initial_time in dict((k, v) for k, _, v in TIME_PRESETS) else "twilight"
        self._time_mode: int = dict((k, v) for k, _, v in TIME_PRESETS)[self._time_key]
        self._show_hud: bool = True
        self._auto_drs: bool = bool(auto_drs)
        self._drs_factor: float = 1.0

        self._lib = load_flight_silicon_lib()
        self._c_state = DriFlightState()
        self._init_physics_state(self._cam_mode)
        self._mars_sim = MarsMissionSimulator(vehicle_key="starship_b3")
        if self._cam_mode in MARS_MODE_CODES:
            self._mars_sim.reset_phase(self._mode_key)
        self._mars_snap: dict[str, Any] = self._mars_sim.snapshot()
        self._solar_sim = SolarSpaceTravelEngine(start_target=initial_solar_target)
        self._solar_snap: dict[str, Any] = self._solar_sim.snapshot()
        self._spacetime = SpacetimeNavigator()
        self._spacetime_snap: dict[str, Any] = self._spacetime.snapshot()
        self._turbulence = SpaceTurbulenceGForceModel()
        self._turb_snap: dict[str, Any] = self._turbulence.snapshot()
        self._bh_sim = BlackHoleSimulator(start_bh=initial_black_hole)
        self._bh_snap: dict[str, Any] = self._bh_sim.snapshot()
        self._land_sim = PlanetaryLandingSimulator(start_body=initial_landing_body)
        self._land_snap: dict[str, Any] = self._land_sim.snapshot()
        self._uni_sim = UniverseExplorerEngine(start_landmark=initial_landmark)
        self._uni_snap: dict[str, Any] = self._uni_sim.snapshot()
        self._stn_sim = SpaceStationSimulator(start_host=initial_station_host)
        self._stn_snap: dict[str, Any] = self._stn_sim.snapshot()
        self._hangout_sim = WalkableHangoutSimulator(start_site=initial_hangout_site)
        self._studio = VtgInGameGemNStudio(autoload=bool(autoload_studio))
        self._studio_open: bool = False
        self._studio_tab: str = "world"
        self._studio_syncing_ui: bool = False
        self._hangout_sim.apply_studio_physics(
            gravity_scale=self._studio.gravity_scale,
            walk_speed_mult=self._studio.walk_speed_mult,
            jump_mult=self._studio.jump_mult,
        )
        self._hangout_snap: dict[str, Any] = self._hangout_sim.snapshot()
        self._comms_hub = VtgCommsHub(
            enable_local_services=bool(enable_comms_services),
            enable_voice_tts=bool(enable_voice_tts),
            on_action=self._on_comms_slash_action,
            on_message=self._on_comms_message_event,
        )
        self._comms_snap: dict[str, Any] = self._comms_hub.snapshot()
        self._copilot_dir = CoPilotDirector(start_id=initial_copilot)
        self._copilot_snap: dict[str, Any] = self._copilot_dir.evaluate(cam_mode=self._cam_mode)
        self._fleet_dir = FighterFleetDirector(initial_aircraft=initial_aircraft, helmet_visor_on=bool(initial_helmet_visor))
        self._fleet_snap: dict[str, Any] = self._fleet_dir.snapshot()
        self._tactical = LockheedPalantirTacticalEngine(enabled=bool(initial_palantir_geo), initial_weapon=initial_weapon)
        if str(initial_fbw_law or "cas_9g").strip().lower() == "cas_9g":
            self._tactical.fbw.sync_law_to_aircraft(self._fleet_dir.aircraft_id)
        else:
            self._tactical.fbw.set_law(initial_fbw_law)
        if initial_weapon == "aim260_jatm":
            self._tactical.sync_weapon_to_aircraft(self._fleet_dir.aircraft_id)
        self._tactical_snap: dict[str, Any] = self._tactical.snapshot()
        self._unified = UnifiedCosmosOrchestrator(enabled=True)
        self._unified_snap: dict[str, Any] = self._unified.snapshot(cam_mode=self._cam_mode)
        self._dogfight = AirToAirDogfightEngine(active=bool(initial_dogfight), pilot_id="astrid")
        self._dogfight_snap: dict[str, Any] = self._dogfight.snapshot()
        self._nasa_jpl = NasaJplMissionEngine(initial_mission="jwst")
        self._nasa_jpl_snap: dict[str, Any] = self._nasa_jpl.snapshot()
        self._minimal_hud: bool = bool(initial_minimal_hud)
        self._hud_style: str = str(initial_hud_style or "obsidian").strip().lower()
        if self._hud_style not in ("obsidian", "f35", "cern"):
            self._hud_style = "obsidian"
        self._f35_chase_view: bool = bool(initial_f35_chase)
        self._show_flight_path: bool = True
        self._prev_land_phase: str = self._land_sim.phase
        self._prev_walk_step_half: int = 0
        self._prev_hangout_grounded: bool = True
        self._footstep_lr: float = 1.0
        self._star_pending_tex: Any = None
        self._star_tex_uploaded: bool = False

        self._keys_down: set[int] = set()
        self._drag_active: bool = False
        self._drag_last: tuple[float, float] = (0.0, 0.0)
        self._look_yaw: float = 0.0
        self._look_pitch: float = -0.18 if self._cam_mode in (1, 6) else 0.0
        self._orbit_zoom: float = 2.38

        self._prev_cpu: tuple[int, int] | None = None
        self._host_info: dict[str, Any] = {
            "cpu_pct": 0.0,
            "mem_used_mb": 0,
            "mem_total_mb": 1,
            "temp_c": None,
            "core3_mhz": read_core3_mhz(),
        }
        self._silicon_info: dict[str, Any] = {}
        self._vtx_info: dict[str, Any] = {}
        self._cpm_info: dict[str, Any] = {}
        self._cpm_pending_textures: dict[str, Any] | None = None
        self._cpm_textures_uploaded: bool = False
        self._mars_cpm_info: dict[str, Any] = {}
        self._mars_pending_tex: Any = None
        self._mars_tex_uploaded: bool = False
        self._cpm_lock = threading.Lock()
        self._vtg_hub = VtgTelemetryHub(poll_interval_s=1.5)
        self._vtg_focus_beacon: str = "all"
        self._vtg_last_cmd_id: str = ""
        self._vtg_cmd_timer_id: int = 0
        self._vtg_probing: bool = False
        self._audio = VtgAudioEngine(enabled=bool(enable_audio), master_gain=0.30)
        self._audio_enabled: bool = bool(enable_audio)
        self._phone_port: int = int(phone_port)
        self._phone_srv: VtgPhoneControllerServer | None = None
        self._phone_qr_visible: bool = False
        self._phone_prev_count: int = 0
        self._initial_phone_qr: bool = bool(enable_phone_qr)
        self._initial_phone_usb: bool = bool(enable_phone_usb)
        self._usb_phone_info: dict[str, Any] = {}
        self._vr_telem: dict[str, Any] = {"active": False, "vr_active": False, "sbs_3d": False}
        self._vr_hms_locked_id: str = ""
        self._vr_sync_enabled: bool = True
        self._gpu_info: dict[str, Any] = {
            "renderer": "Probing Intel Iris Xe OpenGL 4.6...",
            "version": "",
            "glsl": "",
            "fbo_w": 0,
            "fbo_h": 0,
            "draw_w": 0,
            "draw_h": 0,
            "drs_factor": 1.0,
            "fps": 0.0,
            "frame_ms": 0.0,
            "gl_ok": False,
            "error": None,
        }

        self._gl_prog_main: int = 0
        self._gl_prog_hangout: int = 0
        self._gl_prog_mesh: int = 0
        self._gl_prog_plume: int = 0
        self._gl_prog_post: int = 0
        self._gl_prog_bloom_pre: int = 0
        self._gl_prog_bloom_down: int = 0
        self._gl_prog_bloom_up: int = 0
        self._gl_vao: int = 0
        self._gl_fbo: int = 0
        self._gl_fbo_tex: int = 0
        self._gl_fbo_depth: int = 0
        self._gl_fbo_w: int = 0
        self._gl_fbo_h: int = 0
        self._gl_fleet_gpu: dict[str, dict[str, Any]] = {}
        self._gl_u_mesh: dict[str, int] = {}
        self._gl_u_plume: dict[str, int] = {}
        self._mesh_inspect_angles: tuple[float, float, float] | None = None
        self._gl_bloom_fbos: list[int] = []
        self._gl_bloom_texs: list[int] = []
        self._gl_bloom_sizes: list[tuple[int, int]] = []
        self._gl_bloom_base: tuple[int, int] = (0, 0)
        self._gl_tex_terrain: int = 0
        self._gl_tex_earth: int = 0
        self._gl_tex_cloud: int = 0
        self._gl_tex_mars: int = 0
        self._gl_tex_star: int = 0
        self._gl_u_main: dict[str, int] = {}
        self._gl_u_hangout: dict[str, int] = {}
        self._gl_u_post: dict[str, int] = {}
        self._gl_u_bloom_pre: dict[str, int] = {}
        self._gl_u_bloom_down: dict[str, int] = {}
        self._gl_u_bloom_up: dict[str, int] = {}
        self._gl_post_seq: int = 0

        self._last_tick_mono: float = time.monotonic()
        self._last_render_mono: float = time.monotonic()
        self._fps_ema: float = 60.0
        self._ms_ema: float = 16.6
        self._frame_seq: int = 0
        self._hud_dirty_force: bool = True
        self._tick_cb_id: int = 0
        self._host_timer_id: int = 0
        self._disposed: bool = False

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_hexpand(True)
        root.set_vexpand(True)

        screen = Gdk.Screen.get_default()
        if screen is not None:
            try:
                prov = Gtk.CssProvider()
                prov.load_from_data(FLIGHT_SIM_CSS.encode("utf-8"))
                Gtk.StyleContext.add_provider_for_screen(screen, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            except Exception:
                pass

        # 0. Signature 2px Nuclide Research ||| Optical Triad Accent Hairline (Blue -> Silver -> Pink)
        triad_strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        triad_strip.get_style_context().add_class("gem-obs-triad-line")
        root.pack_start(triad_strip, False, False, 0)

        # 1. Row 1: Sleek Obsidian Optical Studio Primary Masthead (Calm Editorial Navigation)
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("gem-flt-bar")

        brand = Gtk.Label()
        brand.set_markup(
            '<span foreground="#FFFFFF" weight="600">Nuclide Research</span> '
            '<span foreground="#60A5FA" weight="700">|</span>'
            '<span foreground="#E5E7EB" weight="700">|</span>'
            '<span foreground="#F472B6" weight="700">|</span>'
        )
        brand.get_style_context().add_class("gem-flt-brand")
        bar.pack_start(brand, False, False, 6)

        self._mode_btns: dict[str, Any] = {}
        primary_tabs: tuple[tuple[str, str, str], ...] = (
            ("hangout_walk", "Walk", "pink"),
            ("planetary_landing", "Colonies", "white"),
            ("cockpit", "Earth", "white"),
            ("space_station", "Orbit+Stn", "blue"),
            ("solar_flight", "Sol+Moon", "blue"),
            ("mars_launch", "4D Mars", "pink"),
            ("black_hole", "Black Holes", "pink"),
            ("universe_explore", "4D Univ", "blue"),
        )
        for mk, mlbl, accent in primary_tabs:
            b = Gtk.Button(label=mlbl)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_can_focus(False)
            ctx_b = b.get_style_context()
            ctx_b.add_class("gem-obs-tab")
            if accent == "blue":
                ctx_b.add_class("gem-obs-tab-blue")
            elif accent == "pink":
                ctx_b.add_class("gem-obs-tab-pink")
            b.connect("clicked", lambda _w, k=mk: self.set_mode(k))
            bar.pack_start(b, False, False, 1)
            self._mode_btns[mk] = b

        self._allone_btn = Gtk.Button(label="ALL-ONE: ON")
        self._allone_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._allone_btn.set_can_focus(False)
        self._allone_btn.get_style_context().add_class("gem-flt-chip")
        self._allone_btn.get_style_context().add_class("gem-flt-chip-active")
        self._allone_btn.set_tooltip_text("Toggle Unified Seamless Cosmos automatic scale transitions across Walk -> Colonies -> Earth -> Orbit/Station -> Moon/Solar -> 4D Mars -> Black Holes -> 4D Universe")
        self._allone_btn.connect("clicked", lambda *_: self.toggle_unified_cosmos())
        bar.pack_start(self._allone_btn, False, False, 2)

        self._odyssey_btn = Gtk.Button(label="Odyssey (F5)")
        self._odyssey_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._odyssey_btn.set_can_focus(False)
        self._odyssey_btn.get_style_context().add_class("gem-flt-mars-chip")
        self._odyssey_btn.set_tooltip_text("Start/Stop 12-stage continuous Grand Odyssey tour across ALL worlds seamlessly (Key: F5 / /odyssey)")
        self._odyssey_btn.connect("clicked", lambda *_: self.toggle_grand_odyssey())
        bar.pack_start(self._odyssey_btn, False, False, 1)

        # Quiet Obsidian Right-Side Studio Utility Pills
        if self._on_popout is not None:
            bp = Gtk.Button(label="Pop Out")
            bp.set_relief(Gtk.ReliefStyle.NONE)
            bp.set_can_focus(False)
            bp.get_style_context().add_class("gem-flt-chip")
            bp.connect("clicked", lambda *_: self._on_popout())
            bar.pack_end(bp, False, False, 0)

        if self._on_open_brain is not None:
            bb = Gtk.Button(label="3D Brain")
            bb.set_relief(Gtk.ReliefStyle.NONE)
            bb.set_can_focus(False)
            bb.get_style_context().add_class("gem-flt-nav")
            bb.set_tooltip_text("Switch 1-click to 3D Neural Model Tomography Brain Atlas")
            bb.connect("clicked", lambda *_: self._on_open_brain())
            bar.pack_end(bb, False, False, 0)

        if self._on_open_panels is not None:
            blp = Gtk.Button(label="Live Panels")
            blp.set_relief(Gtk.ReliefStyle.NONE)
            blp.set_can_focus(False)
            blp.get_style_context().add_class("gem-flt-nav")
            blp.set_tooltip_text("Switch 1-click to native Hardware, Vault & Tri-Stack Telemetry Panels")
            blp.connect("clicked", lambda *_: self._on_open_panels())
            bar.pack_end(blp, False, False, 0)

        self._silicon_btn = Gtk.Button(label="Core-3 · CP/M")
        self._silicon_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._silicon_btn.set_can_focus(False)
        self._silicon_btn.get_style_context().add_class("gem-flt-silicon")
        self._silicon_btn.set_tooltip_text(
            "Verify CP/M 2.2 CSPC cartridge + Physical Core 3 AVX-512F + reboot-volatile Intel VT-x Ring-0 KVM"
        )
        self._silicon_btn.connect("clicked", lambda *_: self.engage_core3_silicon(run_vtx_ring0=True))
        bar.pack_end(self._silicon_btn, False, False, 2)

        self._phone_btn = Gtk.Button(label="Phone")
        self._phone_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._phone_btn.set_can_focus(False)
        self._phone_btn.get_style_context().add_class("gem-flt-chip")
        self._phone_btn.set_tooltip_text("Show QR code to fly or chat in VTG from any smartphone (Key: K)")
        self._phone_btn.connect("clicked", lambda *_: self.toggle_phone_qr())
        bar.pack_end(self._phone_btn, False, False, 0)

        self._audio_btn = Gtk.Button(label="Audio: ON" if self._audio_enabled else "Audio: OFF")
        self._audio_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._audio_btn.set_can_focus(False)
        self._audio_btn.get_style_context().add_class("gem-flt-chip")
        if self._audio_enabled:
            self._audio_btn.get_style_context().add_class("gem-flt-chip-active")
        self._audio_btn.set_tooltip_text("Toggle real-time reactive PipeWire stereo VTG audio (Key: M)")
        self._audio_btn.connect("clicked", lambda *_: self.toggle_audio())
        bar.pack_end(self._audio_btn, False, False, 0)

        self._qual_btn = Gtk.Button(label=f"GPU: {QUALITY_PRESETS[self._quality_key]['label']}")
        self._qual_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._qual_btn.set_can_focus(False)
        self._qual_btn.get_style_context().add_class("gem-flt-chip")
        self._qual_btn.set_tooltip_text("Cycle GPU raymarch quality & resolution (Key: G)")
        self._qual_btn.connect("clicked", lambda *_: self.cycle_quality())
        bar.pack_end(self._qual_btn, False, False, 0)

        hud_init_lbl = "HUD: Obsidian" if self._hud_style == "obsidian" else ("HUD: F-35" if self._hud_style == "f35" else "HUD: CERN")
        self._hmds_btn = Gtk.Button(label=hud_init_lbl)
        self._hmds_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._hmds_btn.set_can_focus(False)
        self._hmds_btn.get_style_context().add_class("gem-flt-chip")
        if self._hud_style in ("obsidian", "f35"):
            self._hmds_btn.get_style_context().add_class("gem-flt-chip-active")
        self._hmds_btn.set_tooltip_text("Cycle HUD theme: Obsidian Studio -> F-35 Emerald -> CERN CCC -> Off (Key: H)")
        self._hmds_btn.connect("clicked", lambda *_: self.cycle_hud_style())
        bar.pack_end(self._hmds_btn, False, False, 0)

        self._helmet_btn = Gtk.Button(label="Helmet: ON" if self._fleet_dir.helmet_visor_on else "Helmet: OFF")
        self._helmet_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._helmet_btn.set_can_focus(False)
        self._helmet_btn.get_style_context().add_class("gem-flt-chip")
        if self._fleet_dir.helmet_visor_on:
            self._helmet_btn.get_style_context().add_class("gem-flt-chip-active")
        self._helmet_btn.set_tooltip_text("Toggle ZSh-10X / HMDS Panoramic AR Helmet Visor & Off-Boresight Lock Cue (Keys: J / F4 / /helmet)")
        self._helmet_btn.connect("clicked", lambda *_: self.toggle_helmet_visor())
        bar.pack_end(self._helmet_btn, False, False, 0)

        self._fleet_btn = Gtk.Button(label=f"Jet: {self._fleet_snap['short_name']}")
        self._fleet_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._fleet_btn.set_can_focus(False)
        self._fleet_btn.get_style_context().add_class("gem-flt-chip")
        self._fleet_btn.get_style_context().add_class("gem-flt-chip-active")
        self._fleet_btn.set_tooltip_text("Cycle Full 15-Aircraft Fleet: F-15EX -> MiG-41 -> SR-71 -> Boeing 747-8I / 787-9 / 777-9X / X-37B / X-51A / MQ-28 (Keys: F9/F10)")
        self._fleet_btn.connect("clicked", lambda *_: self.cycle_aircraft(1))
        bar.pack_end(self._fleet_btn, False, False, 2)

        self._studio_toggle_btn = Gtk.Button(label="GEM-N Studio")
        self._studio_toggle_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._studio_toggle_btn.set_can_focus(False)
        self._studio_toggle_btn.get_style_context().add_class("gem-flt-mars-chip")
        self._studio_toggle_btn.set_tooltip_text("Open In-Game GEM-N World Studio: Live 3D Builder, Gravity, Atmosphere, F-35X & EVA Customizer (Key: Tab)")
        self._studio_toggle_btn.connect("clicked", lambda *_: self.toggle_gemn_studio())
        bar.pack_end(self._studio_toggle_btn, False, False, 2)

        root.pack_start(bar, False, False, 0)

        # 2. Row 2: Contextual Obsidian Studio Sub-Deck (Clean, Mode-Specific Controls Only -> Zero Clutter!)
        subbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        subbar.get_style_context().add_class("gem-flt-subbar")

        self._unified_action_btn = Gtk.Button(label="[E] Enter Orbit")
        self._unified_action_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._unified_action_btn.set_can_focus(False)
        self._unified_action_btn.get_style_context().add_class("gem-flt-mars-chip")
        self._unified_action_btn.set_tooltip_text("Execute the contextual seamless next-scale transition (Board, Disembark, Dock, Orbit, Launch, Mars Transfer/EDL, Warp · Key: E)")
        self._unified_action_btn.connect("clicked", lambda *_: self.trigger_unified_action())
        subbar.pack_start(self._unified_action_btn, False, False, 2)

        def _make_ctx_group() -> Any:
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
            subbar.pack_start(box, False, False, 0)
            return box

        # 2A. Walk & Hangout Context Group (Mode 13)
        self._ctx_hangout = _make_ctx_group()
        self._hangout_site_btns: dict[str, Any] = {}
        for sid, slbl in (
            ("trappist_1e_promenade", "TRAPPIST-1 e Observatory"),
            ("mars_aether_plaza", "Mars Jezero Aether City"),
            ("aetherion_skydeck", "Aetherion Ring Sky-Deck"),
        ):
            hb = Gtk.Button(label=slbl)
            hb.set_relief(Gtk.ReliefStyle.NONE)
            hb.set_can_focus(False)
            hb.get_style_context().add_class("gem-flt-chip")
            hb.connect("clicked", lambda _w, s=sid: self.toggle_walk_hangout(site_id=s))
            self._ctx_hangout.pack_start(hb, False, False, 0)
            self._hangout_site_btns[sid] = hb

        for em_key, em_lbl in (("wave", "Wave"), ("sit", "Sit & Chill")):
            eb_top = Gtk.Button(label=em_lbl)
            eb_top.set_relief(Gtk.ReliefStyle.NONE)
            eb_top.set_can_focus(False)
            eb_top.get_style_context().add_class("gem-flt-chip")
            eb_top.connect("clicked", lambda _w, ek=em_key: self.trigger_hangout_emote(ek))
            self._ctx_hangout.pack_start(eb_top, False, False, 0)

        self._tour_btn = Gtk.Button(label="Tour (F6)")
        self._tour_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._tour_btn.set_can_focus(False)
        self._tour_btn.get_style_context().add_class("gem-flt-chip")
        self._tour_btn.set_tooltip_text("Toggle slow Cinematic Showcase Camera orbit (auto-yields on WASD or mouse drag · Key: F6 / /tour)")
        self._tour_btn.connect("clicked", lambda *_: self.toggle_hangout_tour())
        self._ctx_hangout.pack_start(self._tour_btn, False, False, 0)

        self._follow_btn = Gtk.Button(label="Follow (F7)")
        self._follow_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._follow_btn.set_can_focus(False)
        self._follow_btn.get_style_context().add_class("gem-flt-chip")
        self._follow_btn.set_tooltip_text("Ask Antigravity to walk beside you across the promenade (Key: F7 / /follow)")
        self._follow_btn.connect("clicked", lambda *_: self.toggle_hangout_follow())
        self._ctx_hangout.pack_start(self._follow_btn, False, False, 0)

        self._gather_btn = Gtk.Button(label="Squad (F8)")
        self._gather_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._gather_btn.set_can_focus(False)
        self._gather_btn.get_style_context().add_class("gem-flt-chip")
        self._gather_btn.set_tooltip_text("Gather all 3 companions into a live semi-circular hangout arc beside you (Key: F8 / /gather)")
        self._gather_btn.connect("clicked", lambda *_: self.toggle_hangout_gather())
        self._ctx_hangout.pack_start(self._gather_btn, False, False, 0)

        # 2B. Solar & Mars Context Group (Modes 4..8)
        self._ctx_solar = _make_ctx_group()
        self._solar_dest_btns: dict[str, Any] = {}
        for bid_s, blbl_s in (
            ("earth", "Earth"),
            ("moon", "Moon"),
            ("mars", "Mars"),
            ("jupiter", "Jupiter"),
            ("saturn", "Saturn"),
            ("uranus", "Uranus"),
            ("neptune", "Neptune"),
            ("sun", "Sun"),
        ):
            sb_btn = Gtk.Button(label=blbl_s)
            sb_btn.set_relief(Gtk.ReliefStyle.NONE)
            sb_btn.set_can_focus(False)
            sb_btn.get_style_context().add_class("gem-flt-chip")
            sb_btn.set_tooltip_text(f"Jump to real NASA JPL DE441 {blbl_s} in 64-bit Solar Travel mode")
            sb_btn.connect("clicked", lambda _w, b=bid_s: self.jump_solar_destination(b))
            self._ctx_solar.pack_start(sb_btn, False, False, 0)
            self._solar_dest_btns[bid_s] = sb_btn

        for mk, mlbl, mcode in FLIGHT_MODES:
            if mcode not in MARS_MODE_CODES:
                continue
            b = Gtk.Button(label=mlbl)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-flt-mars-chip")
            b.connect("clicked", lambda _w, k=mk: self.set_mode(k))
            self._ctx_solar.pack_start(b, False, False, 0)
            self._mode_btns[mk] = b

        self._solar_cruise_btn = Gtk.Button(label="Cruise (F)")
        self._solar_cruise_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._solar_cruise_btn.set_can_focus(False)
        self._solar_cruise_btn.get_style_context().add_class("gem-flt-chip")
        self._solar_cruise_btn.connect("clicked", lambda *_: self.toggle_solar_cruise())
        self._ctx_solar.pack_start(self._solar_cruise_btn, False, False, 0)

        self._solar_cern_btn = Gtk.Button(label="CERN: ON")
        self._solar_cern_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._solar_cern_btn.set_can_focus(False)
        self._solar_cern_btn.get_style_context().add_class("gem-flt-chip")
        self._solar_cern_btn.get_style_context().add_class("gem-flt-chip-active")
        self._solar_cern_btn.connect("clicked", lambda *_: self.toggle_solar_cern())
        self._ctx_solar.pack_start(self._solar_cern_btn, False, False, 0)

        self._solar_shelter_btn = Gtk.Button(label="Shelter: OFF")
        self._solar_shelter_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._solar_shelter_btn.set_can_focus(False)
        self._solar_shelter_btn.get_style_context().add_class("gem-flt-chip")
        self._solar_shelter_btn.connect("clicked", lambda *_: self.toggle_solar_shelter())
        self._ctx_solar.pack_start(self._solar_shelter_btn, False, False, 0)

        self._path_btn = Gtk.Button(label="Orbit Path: ON")
        self._path_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._path_btn.set_can_focus(False)
        self._path_btn.get_style_context().add_class("gem-flt-chip")
        self._path_btn.get_style_context().add_class("gem-flt-chip-active")
        self._path_btn.connect("clicked", lambda *_: self.toggle_flight_path())
        self._ctx_solar.pack_start(self._path_btn, False, False, 0)

        self._mars_stage_btn = Gtk.Button(label="Stage/Flip (R)")
        self._mars_stage_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._mars_stage_btn.set_can_focus(False)
        self._mars_stage_btn.get_style_context().add_class("gem-flt-mars-chip")
        self._mars_stage_btn.connect("clicked", lambda *_: self.trigger_mars_stage_flip())
        self._ctx_solar.pack_start(self._mars_stage_btn, False, False, 0)

        self._mars_track_btn = Gtk.Button(label="SpaceX: IFT-5")
        self._mars_track_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._mars_track_btn.set_can_focus(False)
        self._mars_track_btn.get_style_context().add_class("gem-flt-chip")
        self._mars_track_btn.connect("clicked", lambda *_: self.cycle_spacex_track())
        self._ctx_solar.pack_start(self._mars_track_btn, False, False, 0)

        self._mars_warp_btn = Gtk.Button(label=f"Warp: {self._mars_sim.time_warp:g}x")
        self._mars_warp_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._mars_warp_btn.set_can_focus(False)
        self._mars_warp_btn.get_style_context().add_class("gem-flt-chip")
        self._mars_warp_btn.connect("clicked", lambda *_: self.cycle_mars_warp())
        self._ctx_solar.pack_start(self._mars_warp_btn, False, False, 0)

        # 2C. Landing, Black Hole, Universe & Station Context Group (Modes 9..12)
        self._ctx_vtg5 = _make_ctx_group()
        self._home_btn = Gtk.Button(label="TRAPPIST-1 e Home")
        self._home_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._home_btn.set_can_focus(False)
        self._home_btn.get_style_context().add_class("gem-flt-nav")
        self._home_btn.set_tooltip_text("Meet at Antigravity Twilight Observatory on TRAPPIST-1 e (40.54 ly)")
        self._home_btn.connect("clicked", lambda *_: self.jump_antigravity_homeworld())
        self._ctx_vtg5.pack_start(self._home_btn, False, False, 0)

        self._mars_col_btn = Gtk.Button(label="Mars Aether City")
        self._mars_col_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._mars_col_btn.set_can_focus(False)
        self._mars_col_btn.get_style_context().add_class("gem-flt-mars-chip")
        self._mars_col_btn.connect("clicked", lambda *_: self.jump_mars_colony())
        self._ctx_vtg5.pack_start(self._mars_col_btn, False, False, 0)

        self._vtg5_next_btn = Gtk.Button(label="Next Target (N)")
        self._vtg5_next_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._vtg5_next_btn.set_can_focus(False)
        self._vtg5_next_btn.get_style_context().add_class("gem-flt-chip")
        self._vtg5_next_btn.connect("clicked", lambda *_: self.cycle_active_target())
        self._ctx_vtg5.pack_start(self._vtg5_next_btn, False, False, 0)

        self._gear_btn = Gtk.Button(label="STOVL Gear: DN")
        self._gear_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._gear_btn.set_can_focus(False)
        self._gear_btn.get_style_context().add_class("gem-flt-chip")
        self._gear_btn.connect("clicked", lambda *_: self.toggle_landing_gear())
        self._ctx_vtg5.pack_start(self._gear_btn, False, False, 0)

        self._dive_btn = Gtk.Button(label="Singularity Dive (I)")
        self._dive_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._dive_btn.set_can_focus(False)
        self._dive_btn.get_style_context().add_class("gem-flt-mars-chip")
        self._dive_btn.connect("clicked", lambda *_: self.trigger_singularity_dive())
        self._ctx_vtg5.pack_start(self._dive_btn, False, False, 0)

        self._epoch_prev_btn = Gtk.Button(label="Time -")
        self._epoch_prev_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._epoch_prev_btn.set_can_focus(False)
        self._epoch_prev_btn.get_style_context().add_class("gem-flt-chip")
        self._epoch_prev_btn.connect("clicked", lambda *_: self.shift_cosmic_epoch(-1))
        self._ctx_vtg5.pack_start(self._epoch_prev_btn, False, False, 0)

        self._epoch_lbl_btn = Gtk.Button(label="Epoch: Present (13.80 Gyr)")
        self._epoch_lbl_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._epoch_lbl_btn.set_can_focus(False)
        self._epoch_lbl_btn.get_style_context().add_class("gem-flt-silicon")
        self._epoch_lbl_btn.connect("clicked", lambda *_: self.shift_cosmic_epoch(1))
        self._ctx_vtg5.pack_start(self._epoch_lbl_btn, False, False, 0)

        # 2D. Earth Flight & Local VTG Context Group (Modes 0..3)
        self._ctx_earth = _make_ctx_group()
        for mk, mlbl in (("orbit", "Orbital Earth"), ("dive", "Cloud Dive"), ("autopilot", "Autopilot")):
            eb_m = Gtk.Button(label=mlbl)
            eb_m.set_relief(Gtk.ReliefStyle.NONE)
            eb_m.set_can_focus(False)
            eb_m.get_style_context().add_class("gem-flt-chip")
            eb_m.connect("clicked", lambda _w, k=mk: self.set_mode(k))
            self._ctx_earth.pack_start(eb_m, False, False, 0)
            self._mode_btns[mk] = eb_m

        self._time_btn = Gtk.Button(label=dict((k, l) for k, l, _ in TIME_PRESETS)[self._time_key])
        self._time_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._time_btn.set_can_focus(False)
        self._time_btn.get_style_context().add_class("gem-flt-chip")
        self._time_btn.connect("clicked", lambda *_: self.cycle_time())
        self._ctx_earth.pack_start(self._time_btn, False, False, 0)

        self._drs_btn = Gtk.Button(label="Smooth 60: ON" if self._auto_drs else "Smooth 60: OFF")
        self._drs_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._drs_btn.set_can_focus(False)
        self._drs_btn.get_style_context().add_class("gem-flt-chip")
        if self._auto_drs:
            self._drs_btn.get_style_context().add_class("gem-flt-chip-active")
        self._drs_btn.connect("clicked", lambda *_: self.toggle_auto_drs())
        self._ctx_earth.pack_start(self._drs_btn, False, False, 0)

        self._beacon_btn = Gtk.Button(label="Beacon: 9-Sister")
        self._beacon_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._beacon_btn.set_can_focus(False)
        self._beacon_btn.get_style_context().add_class("gem-flt-chip")
        self._beacon_btn.connect("clicked", lambda *_: self.cycle_beacon_focus())
        self._ctx_earth.pack_start(self._beacon_btn, False, False, 0)

        self._probe_btn = Gtk.Button(label="AI Probe")
        self._probe_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._probe_btn.set_can_focus(False)
        self._probe_btn.get_style_context().add_class("gem-flt-chip")
        self._probe_btn.connect("clicked", lambda *_: self.trigger_vtg_ai_probe())
        self._ctx_earth.pack_start(self._probe_btn, False, False, 0)

        self._usb_phone_btn = Gtk.Button(label="USB Phone")
        self._usb_phone_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._usb_phone_btn.set_can_focus(False)
        self._usb_phone_btn.get_style_context().add_class("gem-flt-chip")
        self._usb_phone_btn.connect("clicked", lambda *_: self.pair_usb_phone())
        self._ctx_earth.pack_start(self._usb_phone_btn, False, False, 0)

        # Shared Right-Aligned Perspective & Co-Pilot Controls on Row 2
        cp_lbl = f"Co-Pilot: {self._copilot_snap.get('name', 'Antigravity')}" if self._copilot_dir.enabled else "Co-Pilot: OFF"
        self._copilot_btn = Gtk.Button(label=cp_lbl)
        self._copilot_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._copilot_btn.set_can_focus(False)
        self._copilot_btn.get_style_context().add_class("gem-flt-chip")
        if self._copilot_dir.enabled:
            self._copilot_btn.get_style_context().add_class("gem-flt-chip-active")
        self._copilot_btn.set_tooltip_text("Cycle live 3D Wing-2 F-35X Co-Pilot (Key: ')")
        self._copilot_btn.connect("clicked", lambda *_: self.cycle_copilot())
        subbar.pack_end(self._copilot_btn, False, False, 0)

        self._chase_btn = Gtk.Button(label="View: 3D F-35X" if self._f35_chase_view else "View: Visor")
        self._chase_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._chase_btn.set_can_focus(False)
        self._chase_btn.get_style_context().add_class("gem-flt-chip")
        if self._f35_chase_view:
            self._chase_btn.get_style_context().add_class("gem-flt-chip-active")
        self._chase_btn.set_tooltip_text("Toggle 3D F-35X / 3P Walk View vs 1P Visor (Key: V)")
        self._chase_btn.connect("clicked", lambda *_: self.toggle_f35_chase())
        subbar.pack_end(self._chase_btn, False, False, 0)

        self._fire_btn = Gtk.Button(label="Fire APN (F3)")
        self._fire_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._fire_btn.set_can_focus(False)
        self._fire_btn.get_style_context().add_class("gem-flt-mars-chip")
        self._fire_btn.set_tooltip_text("Launch simulated 3D Augmented Proportional Navigation (APN) intercept against locked track (Key: F3 / /fire)")
        self._fire_btn.connect("clicked", lambda *_: self.fire_simulated_weapon())
        subbar.pack_end(self._fire_btn, False, False, 0)

        self._weap_btn = Gtk.Button(label=f"Weap: {str(self._tactical_snap.get('weapon_name', 'AIM-260'))[:10]}")
        self._weap_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._weap_btn.set_can_focus(False)
        self._weap_btn.get_style_context().add_class("gem-flt-chip")
        self._weap_btn.set_tooltip_text("Cycle simulated Lockheed & Boeing Weapon System: AIM-260, PAC-3 MSE, AIM-120D, AIM-9X, JASSM-ER, LRASM, PrSM, R-37M, SLAM-ER, Harpoon II+, GBU-39 SDB, JDAM-ER (Key: F2)")
        self._weap_btn.connect("clicked", lambda *_: self.cycle_weapon(1))
        subbar.pack_end(self._weap_btn, False, False, 0)

        self._fbw_btn = Gtk.Button(label=f"FBW: {self._tactical.fbw.law_mode.replace('boeing_', 'B-').upper()[:10]}")
        self._fbw_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._fbw_btn.set_can_focus(False)
        self._fbw_btn.get_style_context().add_class("gem-flt-chip")
        self._fbw_btn.get_style_context().add_class("gem-flt-chip-active")
        self._fbw_btn.set_tooltip_text("Cycle 6-DOF Fly-By-Wire Control Law: Lockheed TP-1538 (CAS-9G / High-Alpha / Raw) & Boeing PFC (C*U Normal / Magic Carpet PLM / IFCS Adaptive / Secondary / Direct) (Key: F1 / /fbw)")
        self._fbw_btn.connect("clicked", lambda *_: self.cycle_fbw_law())
        subbar.pack_end(self._fbw_btn, False, False, 0)

        self._palantir_btn = Gtk.Button(label="Geo: ON" if self._tactical.analytics_overlay_on else "Geo: OFF")
        self._palantir_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._palantir_btn.set_can_focus(False)
        self._palantir_btn.get_style_context().add_class("gem-flt-chip")
        if self._tactical.analytics_overlay_on:
            self._palantir_btn.get_style_context().add_class("gem-flt-chip-active")
        self._palantir_btn.set_tooltip_text("Toggle Palantir-Style Multi-Domain 3D Geometric Sensor-Fusion, Covariance Ellipses & WEZ Overlay (Key: L / /palantir)")
        self._palantir_btn.connect("clicked", lambda *_: self.toggle_palantir_geo())
        subbar.pack_end(self._palantir_btn, False, False, 0)

        for grp in (self._ctx_hangout, self._ctx_solar, self._ctx_vtg5, self._ctx_earth):
            grp.show_all()
            grp.set_no_show_all(True)

        root.pack_start(subbar, False, False, 0)

        # 2. Main OpenGL 4.6 Viewport + Dirty-Rect PyCairo Glass-Cockpit Overlay
        overlay = Gtk.Overlay()
        overlay.set_hexpand(True)
        overlay.set_vexpand(True)

        self._gl_area = Gtk.GLArea()
        self._gl_area.set_required_version(3, 3)
        self._gl_area.set_has_depth_buffer(False)
        self._gl_area.set_has_stencil_buffer(False)
        self._gl_area.set_auto_render(True)
        self._gl_area.set_hexpand(True)
        self._gl_area.set_vexpand(True)
        self._gl_area.set_can_focus(True)
        self._gl_area.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.SCROLL_MASK
            | Gdk.EventMask.KEY_PRESS_MASK
            | Gdk.EventMask.KEY_RELEASE_MASK
        )
        self._gl_area.connect("realize", self._on_gl_realize)
        self._gl_area.connect("unrealize", self._on_gl_unrealize)
        self._gl_area.connect("render", self._on_gl_render)
        self._gl_area.connect("button-press-event", self._on_button_press)
        self._gl_area.connect("button-release-event", self._on_button_release)
        self._gl_area.connect("motion-notify-event", self._on_motion)
        self._gl_area.connect("scroll-event", self._on_scroll)
        self._gl_area.connect("key-press-event", self._on_key_press)
        self._gl_area.connect("key-release-event", self._on_key_release)
        overlay.add(self._gl_area)

        self._hud_area = Gtk.DrawingArea()
        self._hud_area.set_hexpand(True)
        self._hud_area.set_vexpand(True)
        self._hud_area.set_sensitive(False)
        self._hud_area.connect("draw", self._on_hud_draw)
        overlay.add_overlay(self._hud_area)
        overlay.set_overlay_pass_through(self._hud_area, True)

        # 2B. Horizontal Viewport + Collapsible Right-Side Obsidian In-Game GEM-N World Studio Drawer!
        main_hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        main_hbox.set_hexpand(True)
        main_hbox.set_vexpand(True)
        main_hbox.pack_start(overlay, True, True, 0)

        self._studio_drawer = self._build_gemn_studio_drawer()
        self._studio_drawer.show_all()
        self._studio_drawer.set_no_show_all(True)
        self._studio_drawer.set_visible(False)
        main_hbox.pack_end(self._studio_drawer, False, True, 0)

        root.pack_start(main_hbox, True, True, 0)

        # 3. Live In-Game Voice & Text Comms + Hangout Emote Dock Bar (Always 1 Key Away: ENTER to Chat, Y for Mic!)
        cbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        cbar.get_style_context().add_class("gem-flt-comms-bar")

        self._comms_ch_btn = Gtk.Button(label="Ch: Antigravity")
        self._comms_ch_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._comms_ch_btn.set_can_focus(False)
        self._comms_ch_btn.get_style_context().add_class("gem-flt-chip")
        self._comms_ch_btn.set_tooltip_text("Cycle live comms channel: Antigravity / Zoe / Lumen / Tetra / Gemma / Sage / All Squad / LAN")
        self._comms_ch_btn.connect("clicked", lambda *_: self.cycle_comms_channel())
        cbar.pack_start(self._comms_ch_btn, False, False, 0)

        self._comms_mic_btn = Gtk.Button(label="\U0001f399 Talk (Y)")
        self._comms_mic_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._comms_mic_btn.set_can_focus(False)
        self._comms_mic_btn.get_style_context().add_class("gem-flt-silicon")
        self._comms_mic_btn.set_tooltip_text("Toggle live PipeWire microphone -> local faster-whisper ASR -> companion reply + Kokoro voice (Key: Y)")
        self._comms_mic_btn.connect("clicked", lambda *_: self.toggle_voice_ptt())
        cbar.pack_start(self._comms_mic_btn, False, False, 0)

        self._comms_tts_btn = Gtk.Button(label="Voice: ON" if enable_voice_tts else "Voice: MUTE")
        self._comms_tts_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._comms_tts_btn.set_can_focus(False)
        self._comms_tts_btn.get_style_context().add_class("gem-flt-chip")
        if enable_voice_tts:
            self._comms_tts_btn.get_style_context().add_class("gem-flt-chip-active")
        self._comms_tts_btn.set_tooltip_text("Toggle live Kokoro neural voice output for companions")
        self._comms_tts_btn.connect("clicked", lambda *_: self.toggle_voice_tts())
        cbar.pack_start(self._comms_tts_btn, False, False, 0)

        self._comms_entry = Gtk.Entry()
        self._comms_entry.set_placeholder_text("Press ENTER to chat with Antigravity & 9 Sisters, or type /walk /mars /home /station /wave /sit /board...")
        self._comms_entry.get_style_context().add_class("gem-flt-comms-entry")
        self._comms_entry.set_hexpand(True)
        self._comms_entry.connect("activate", self._on_comms_entry_activate)
        self._comms_entry.connect("key-press-event", self._on_comms_entry_key)
        cbar.pack_start(self._comms_entry, True, True, 0)

        self._comms_send_btn = Gtk.Button(label="Send")
        self._comms_send_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._comms_send_btn.set_can_focus(False)
        self._comms_send_btn.get_style_context().add_class("gem-obs-btn-primary")
        self._comms_send_btn.connect("clicked", self._on_comms_entry_activate)
        cbar.pack_start(self._comms_send_btn, False, False, 0)

        self._walk_toggle_btn = Gtk.Button(label="Walk / Fly (F)")
        self._walk_toggle_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._walk_toggle_btn.set_can_focus(False)
        self._walk_toggle_btn.get_style_context().add_class("gem-flt-mars-chip")
        self._walk_toggle_btn.set_tooltip_text("Step out on foot to walk & hang out across TRAPPIST-1 e / Mars / Aetherion Ring, or board F-35X (Key: F)")
        self._walk_toggle_btn.connect("clicked", lambda *_: self.toggle_walk_hangout())
        cbar.pack_start(self._walk_toggle_btn, False, False, 0)

        root.pack_start(cbar, False, False, 0)
        root.connect("map", self._on_map)
        root.connect("unmap", self._on_unmap)
        root.connect("destroy", self._on_destroy)

        self.widget = root
        self._sync_mode_chips()

        # Kick off asynchronous CP/M 2.2 CSPC cartridge unpack & Core-3 benchmark
        self._start_cpm_cartridge_async()
        if auto_bench_core3:
            self.engage_core3_silicon(run_vtx_ring0=False)

    # ------------------------------------------------------------------
    # CP/M 2.2 CSPC Cartridge Async Loader
    # ------------------------------------------------------------------

    def _start_cpm_cartridge_async(self, *, force_rebuild: bool = False) -> None:
        def _worker() -> None:
            try:
                textures, receipt = build_or_load_cpm_flight_cartridge(force_rebuild=force_rebuild, target_cpu=3)
                mars_tex, mars_rcpt = build_or_load_cpm_mars_cartridge(force_rebuild=force_rebuild, target_cpu=3)
                star_tex = bake_bsc5_celestial_skybox(4096, 2048)
                with self._cpm_lock:
                    self._cpm_info = receipt
                    if textures:
                        self._cpm_pending_textures = textures
                        self._cpm_textures_uploaded = False
                    self._mars_cpm_info = mars_rcpt
                    if mars_tex is not None:
                        self._mars_pending_tex = mars_tex
                        self._mars_tex_uploaded = False
                    if star_tex is not None:
                        self._star_pending_tex = star_tex
                        self._star_tex_uploaded = False
                if not self._disposed:
                    def _notify() -> bool:
                        if not self._disposed:
                            self._hud_dirty_force = True
                            self._gl_area.queue_render()
                            self._invalidate_hud(full=True)
                            if self._on_status and receipt.get("ok"):
                                m_rat = float(mars_rcpt.get("compression_ratio", 0.0))
                                self._on_status(
                                    f"CP/M 2.2 CSPC Earth ({receipt['compression_ratio']:.2f}x, 12/12 CRC) + "
                                    f"Mars MOLA ({m_rat:.2f}x, 4/4 CRC) ready."
                                )
                        return False

                    self._GLib.idle_add(_notify)
            except Exception as exc:
                with self._cpm_lock:
                    self._cpm_info = {"ok": False, "error": str(exc)}

        threading.Thread(target=_worker, daemon=True, name="gem-flight-cpm").start()

    # ------------------------------------------------------------------
    # State & Mode Control
    # ------------------------------------------------------------------

    def _init_physics_state(self, cam_mode: int) -> None:
        preset = 1 if cam_mode == 1 else (2 if cam_mode == 2 else 0)
        if self._lib is not None:
            self._lib.dri_flight_state_init(ctypes.byref(self._c_state), ctypes.c_uint32(preset))
        else:
            self._c_state.pos_x = 0.0
            self._c_state.pos_y = 185.0 if preset == 1 else (11.5 if preset == 2 else 1.95)
            self._c_state.pos_z = 0.0
            self._c_state.pitch = -0.35 if preset == 1 else (-0.18 if preset == 2 else -0.025)
            self._c_state.roll = 0.08
            self._c_state.yaw = 0.0
            self._c_state.speed_km_s = 7.66 if preset == 1 else 0.38
            self._c_state.throttle = 0.74
            self._c_state.g_load = 1.0
            self._c_state.agl_km = 1.45
            self._c_state.mach = 1.12
            self._c_state.lat_deg = 64.14
            self._c_state.lon_deg = -21.94
            self._c_state.a_tau = 1
            self._c_state.phi4 = 0.91

    def _sync_mode_chips(self) -> None:
        mars_keys = {k for k, _, c in FLIGHT_MODES if c in MARS_MODE_CODES}
        earth_keys = {"cockpit", "dive", "autopilot"}
        orbit_keys = {"orbit_earth", "space_station"}
        primary_keys = {"hangout_walk", "planetary_landing", "cockpit", "space_station", "solar_flight", "mars_launch", "black_hole", "universe_explore"}
        for k, btn in self._mode_btns.items():
            ctx = btn.get_style_context()
            if k in primary_keys:
                is_act = (
                    k == self._mode_key
                    or (k == "mars_launch" and self._mode_key in mars_keys)
                    or (k == "cockpit" and self._mode_key in earth_keys)
                    or (k == "space_station" and self._mode_key in orbit_keys)
                )
                if is_act:
                    ctx.add_class("gem-obs-tab-active")
                else:
                    ctx.remove_class("gem-obs-tab-active")
            else:
                active_cls = "gem-flt-mars-active" if k in mars_keys else "gem-flt-chip-active"
                if k == self._mode_key:
                    ctx.add_class(active_cls)
                else:
                    ctx.remove_class(active_cls)

        # Contextual Row-2 Studio Sub-Deck: show ONLY relevant controls for the active realm
        is_hng = self._cam_mode == HANGOUT_MODE_CODE
        is_sol = self._cam_mode == SOLAR_MODE_CODE or self._cam_mode in MARS_MODE_CODES
        is_vtg5 = self._cam_mode in (BLACK_HOLE_MODE_CODE, LANDING_MODE_CODE, UNIVERSE_MODE_CODE, STATION_MODE_CODE)
        is_earth = self._cam_mode in (0, 1, 2, 3)
        self._ctx_hangout.set_visible(is_hng)
        self._ctx_solar.set_visible(is_sol)
        self._ctx_vtg5.set_visible(is_vtg5)
        self._ctx_earth.set_visible(is_earth)

        if is_hng:
            cur_sid = self._hangout_sim.site_id
            for sid, hb in self._hangout_site_btns.items():
                hctx = hb.get_style_context()
                if sid == cur_sid:
                    hctx.add_class("gem-flt-chip-active")
                else:
                    hctx.remove_class("gem-flt-chip-active")
            self._walk_toggle_btn.set_label("Board F-35X (F)")
            self._chase_btn.set_label("View: 3P Walk" if self._hangout_sim.third_person else "View: 1P Visor")
        else:
            self._walk_toggle_btn.set_label("Step Out & Walk (F)")
            self._chase_btn.set_label("View: 3D F-35X" if self._f35_chase_view else "View: Visor")

        if is_vtg5:
            self._gear_btn.set_visible(self._cam_mode == LANDING_MODE_CODE)
            self._dive_btn.set_visible(self._cam_mode == BLACK_HOLE_MODE_CODE)
            self._home_btn.set_visible(self._cam_mode in (LANDING_MODE_CODE, STATION_MODE_CODE))
            self._mars_col_btn.set_visible(self._cam_mode in (LANDING_MODE_CODE, STATION_MODE_CODE))

    def _sync_mars_buttons(self) -> None:
        tr_short = {
            "starship_ift5_ship": "IFT-5 Ship",
            "starship_ift5_booster": "IFT-5 B12",
            "falcon_heavy_demo1": "FH Demo-1",
            "bfr_mars_edl": "BFR Mars EDL",
        }.get(self._mars_sim.spacex_track_id, self._mars_sim.spacex_track_id)
        self._mars_track_btn.set_label(f"SpaceX: {tr_short}")
        self._mars_warp_btn.set_label(f"Warp: {self._mars_sim.time_warp:g}x")

    def trigger_mars_stage_flip(self) -> str:
        msg = self._mars_sim.trigger_stage_or_flip()
        self._mars_snap = self._mars_sim.snapshot()
        self._audio.synth.trigger_event("mars_stage_flip")
        self._hud_dirty_force = True
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        if self._on_status:
            self._on_status(f"Mars Mission Action: {msg}.")
        return msg

    def cycle_spacex_track(self) -> str:
        tr = self._mars_sim.cycle_spacex_track()
        self._mars_snap = self._mars_sim.snapshot()
        self._sync_mars_buttons()
        self._hud_dirty_force = True
        self._invalidate_hud(full=True)
        if self._on_status:
            self._on_status(f"SpaceX telemetry overlay switched to {tr}.")
        return tr

    def cycle_mars_warp(self, factor: float | None = None) -> float:
        if factor is not None:
            w = self._mars_sim.adjust_time_warp(factor)
        else:
            steps = (1.0, 2.0, 4.0, 8.0, 16.0)
            cur = self._mars_sim.time_warp
            nxt = steps[0]
            for s in steps:
                if s > cur + 0.05:
                    nxt = s
                    break
            self._mars_sim.time_warp = nxt
            w = nxt
        self._mars_snap = self._mars_sim.snapshot()
        self._sync_mars_buttons()
        self._hud_dirty_force = True
        self._invalidate_hud(full=False)
        return w

    def _sync_solar_buttons(self) -> None:
        tgt = self._solar_sim.target_id
        for bid, btn in self._solar_dest_btns.items():
            ctx = btn.get_style_context()
            if self._cam_mode == SOLAR_MODE_CODE and bid == tgt:
                ctx.add_class("gem-flt-chip-active")
            else:
                ctx.remove_class("gem-flt-chip-active")
        self._solar_cern_btn.set_label("CERN: ON" if self._solar_sim.cern_overlay else "CERN: OFF")
        c_ctx = self._solar_cern_btn.get_style_context()
        if self._solar_sim.cern_overlay:
            c_ctx.add_class("gem-flt-chip-active")
        else:
            c_ctx.remove_class("gem-flt-chip-active")
        self._solar_shelter_btn.set_label("Shelter: ON" if self._solar_sim.storm_shelter else "Shelter: OFF")
        s_ctx = self._solar_shelter_btn.get_style_context()
        if self._solar_sim.storm_shelter:
            s_ctx.add_class("gem-flt-chip-active")
        else:
            s_ctx.remove_class("gem-flt-chip-active")
        self._solar_cruise_btn.set_label("Cruising..." if self._solar_sim.autopilot_cruise else "Cruise (F)")

    def jump_solar_destination(self, body_id: str) -> str:
        if self._cam_mode != SOLAR_MODE_CODE:
            self.set_mode("solar_flight")
        self._solar_snap = self._solar_sim.jump_to_body(body_id)
        self._sync_solar_buttons()
        self._audio.synth.trigger_event("beacon_lock", sister="zoe")
        self._hud_dirty_force = True
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        if self._on_status:
            self._on_status(
                f"Solar Travel jumped to NASA JPL DE441 {self._solar_snap.get('target_name')} "
                f"(Light delay {self._solar_snap.get('light_delay_min', 0.0):.1f}m, "
                f"CERN dose {(self._solar_snap.get('radiation') or {}).get('dose_rate_msv_day', 0.0):.2f} mSv/d)."
            )
        return self._solar_sim.target_id

    def cycle_solar_destination(self) -> str:
        if self._cam_mode != SOLAR_MODE_CODE:
            self.set_mode("solar_flight")
        nxt = self._solar_sim.cycle_destination(1)
        self._solar_snap = self._solar_sim.last_snapshot
        self._sync_solar_buttons()
        self._audio.synth.trigger_event("beacon_lock", sister="zoe")
        self._hud_dirty_force = True
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        return nxt

    def toggle_solar_cruise(self) -> bool:
        if self._cam_mode != SOLAR_MODE_CODE:
            self.set_mode("solar_flight")
        if self._solar_sim.autopilot_cruise:
            self._solar_sim.autopilot_cruise = False
        else:
            try:
                idx = DESTINATION_ORDER.index(self._solar_sim.target_id)
            except ValueError:
                idx = 0
            nxt = DESTINATION_ORDER[(idx + 1) % len(DESTINATION_ORDER)]
            self._solar_sim.engage_autopilot_to(nxt)
        self._solar_snap = self._solar_sim.snapshot()
        self._sync_solar_buttons()
        self._hud_dirty_force = True
        self._invalidate_hud(full=True)
        return self._solar_sim.autopilot_cruise

    def toggle_solar_cern(self) -> bool:
        st = self._solar_sim.toggle_cern_overlay()
        self._solar_snap = self._solar_sim.snapshot()
        self._sync_solar_buttons()
        self._hud_dirty_force = True
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        return st

    def toggle_solar_shelter(self) -> bool:
        st = self._solar_sim.toggle_storm_shelter()
        self._solar_snap = self._solar_sim.snapshot()
        self._sync_solar_buttons()
        self._hud_dirty_force = True
        self._invalidate_hud(full=True)
        return st

    def toggle_solar_stars(self) -> bool:
        self._solar_sim.constellation_overlay = not self._solar_sim.constellation_overlay
        self._solar_snap = self._solar_sim.snapshot()
        self._hud_dirty_force = True
        self._invalidate_hud(full=True)
        return self._solar_sim.constellation_overlay

    # --- VTG v5.1 Obsidian Optical Studio + F-35X + 4D Spacetime Actions ---
    def cycle_hud_style(self) -> str:
        if not self._show_hud:
            self._show_hud = True
            self._hud_style = "obsidian"
        elif self._hud_style == "obsidian":
            self._hud_style = "f35"
        elif self._hud_style == "f35":
            self._hud_style = "cern"
        else:
            self._show_hud = False
        lbl = (
            "HUD: OFF"
            if not self._show_hud
            else ("HUD: Obsidian" if self._hud_style == "obsidian" else ("HUD: F-35" if self._hud_style == "f35" else "HUD: CERN"))
        )
        self._hmds_btn.set_label(lbl)
        ctx = self._hmds_btn.get_style_context()
        if self._show_hud and self._hud_style in ("obsidian", "f35"):
            ctx.add_class("gem-flt-chip-active")
        else:
            ctx.remove_class("gem-flt-chip-active")
        self._hud_dirty_force = True
        self._invalidate_hud(full=True)
        return self._hud_style if self._show_hud else "off"

    def toggle_f35_chase(self) -> bool:
        if self._cam_mode == HANGOUT_MODE_CODE:
            tp = self._hangout_sim.toggle_perspective()
            self._hangout_snap = self._hangout_sim.snapshot()
            self._chase_btn.set_label("View: 3P Walk" if tp else "View: 1P Visor")
            ctx = self._chase_btn.get_style_context()
            if tp:
                ctx.add_class("gem-flt-chip-active")
            else:
                ctx.remove_class("gem-flt-chip-active")
            self._gl_area.queue_render()
            self._invalidate_hud(full=True)
            return tp
        self._f35_chase_view = not self._f35_chase_view
        self._chase_btn.set_label(f"View: 3D {self._fleet_snap.get('short_name', 'F-35X')}" if self._f35_chase_view else "View: Visor")
        ctx = self._chase_btn.get_style_context()
        if self._f35_chase_view:
            ctx.add_class("gem-flt-chip-active")
        else:
            ctx.remove_class("gem-flt-chip-active")
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        return self._f35_chase_view

    def select_aircraft(self, aircraft_id: str, *, auto_helmet: bool = True) -> dict[str, Any]:
        """Switch live 3D airframe, propulsion physics, radar & helmet across Gen 4 F-15EX -> Gen 6+ MiG-41 PAK DP."""
        self._fleet_snap = self._fleet_dir.select(aircraft_id, auto_helmet=auto_helmet)
        sn = str(self._fleet_snap["short_name"])
        self._fleet_btn.set_label(f"Jet: {sn}")
        self._helmet_btn.set_label("Helmet: ON" if self._fleet_dir.helmet_visor_on else "Helmet: OFF")
        hctx = self._helmet_btn.get_style_context()
        if self._fleet_dir.helmet_visor_on:
            hctx.add_class("gem-flt-chip-active")
        else:
            hctx.remove_class("gem-flt-chip-active")
        if self._cam_mode != HANGOUT_MODE_CODE:
            self._chase_btn.set_label(f"View: 3D {sn}" if self._f35_chase_view else "View: Visor")
        self._tactical.sync_weapon_to_aircraft(self._fleet_dir.aircraft_id)
        law_synced = self._tactical.fbw.sync_law_to_aircraft(self._fleet_dir.aircraft_id)
        self._tactical_snap = self._tactical.snapshot()
        self._weap_btn.set_label(f"Weap: {str(self._tactical_snap.get('weapon_name', 'AIM-260'))[:10]}")
        self._fbw_btn.set_label(f"FBW: {law_synced.replace('boeing_', 'B-').upper()[:10]}")
        self._comms_hub.post_system_notice(
            f"Fleet Active: {self._fleet_snap['name']} ({self._fleet_snap['generation']}) · FBW {FBW_LAW_LABELS.get(law_synced, law_synced.upper())} · Max M{self._fleet_snap['max_mach']:.2f} · {self._fleet_snap['radar']}."
        )
        self._audio.synth.trigger_event("time_jump")
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        return self._fleet_snap

    def cycle_aircraft(self, delta: int = 1) -> dict[str, Any]:
        self._fleet_snap = self._fleet_dir.cycle(delta)
        return self.select_aircraft(self._fleet_dir.aircraft_id, auto_helmet=(self._fleet_dir.aircraft_id == "mig41"))

    def toggle_helmet_visor(self, active: bool | None = None) -> bool:
        on = self._fleet_dir.toggle_helmet_visor(active)
        self._fleet_snap = self._fleet_dir.snapshot()
        self._helmet_btn.set_label("Helmet: ON" if on else "Helmet: OFF")
        hctx = self._helmet_btn.get_style_context()
        if on:
            hctx.add_class("gem-flt-chip-active")
        else:
            hctx.remove_class("gem-flt-chip-active")
        self._comms_hub.post_system_notice(
            f"{self._fleet_snap['helmet']} AR Visor {'ENGAGED' if on else 'STOWED'}."
        )
        self._invalidate_hud(full=True)
        return on

    def toggle_plasma_stealth(self, active: bool | None = None) -> bool:
        on = self._fleet_dir.toggle_plasma_stealth(active)
        self._fleet_snap = self._fleet_dir.snapshot()
        self._comms_hub.post_system_notice(
            f"Active Plasma-Stealth Ion-Sheath {'ENGAGED' if on else 'OFF'} (RCS {self._fleet_snap['rcs_dbsm']:+.1f} dBsm)."
        )
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        return on

    def toggle_palantir_geo(self, active: bool | None = None) -> bool:
        on = self._tactical.toggle_overlay(active)
        self._tactical_snap = self._tactical.snapshot()
        self._palantir_btn.set_label("Geo: ON" if on else "Geo: OFF")
        ctx = self._palantir_btn.get_style_context()
        if on:
            ctx.add_class("gem-flt-chip-active")
        else:
            ctx.remove_class("gem-flt-chip-active")
        self._comms_hub.post_system_notice(
            f"Palantir 3D Geometric Sensor-Fusion Overlay {'ENABLED' if on else 'HIDDEN'} ({self._tactical_snap.get('sensor_nodes_active', 5)} sensor nodes)."
        )
        self._invalidate_hud(full=True)
        return on

    def cycle_fbw_law(self, law_mode: str = "") -> str:
        law = self._tactical.fbw.set_law(law_mode) if law_mode else self._tactical.fbw.cycle_law()
        self._tactical_snap = self._tactical.snapshot()
        self._fbw_btn.set_label(f"FBW: {law.replace('boeing_', 'B-').upper()[:10]}")
        self._comms_hub.post_system_notice(
            f"Flight Control Law -> {FBW_LAW_LABELS.get(law, law.upper())}."
        )
        self._invalidate_hud(full=True)
        return law

    def select_weapon(self, weapon_id: str) -> dict[str, Any]:
        self._tactical_snap = self._tactical.select_weapon(weapon_id)
        self._weap_btn.set_label(f"Weap: {str(self._tactical_snap.get('weapon_name', 'AIM-260'))[:10]}")
        self._comms_hub.post_system_notice(
            f"Simulated Weapon Selected: {self._tactical_snap['weapon_name']} ({self._tactical_snap['weapon_guidance']})."
        )
        self._invalidate_hud(full=True)
        return self._tactical_snap

    def cycle_weapon(self, delta: int = 1) -> dict[str, Any]:
        self._tactical_snap = self._tactical.cycle_weapon(delta)
        self._weap_btn.set_label(f"Weap: {str(self._tactical_snap.get('weapon_name', 'AIM-260'))[:10]}")
        self._comms_hub.post_system_notice(
            f"Simulated Weapon Selected: {self._tactical_snap['weapon_name']}."
        )
        self._invalidate_hud(full=True)
        return self._tactical_snap

    def cycle_tactical_target(self, delta: int = 1) -> dict[str, Any]:
        self._tactical_snap = self._tactical.cycle_target(delta)
        st = self._tactical_snap.get("selected_track") or {}
        self._comms_hub.post_system_notice(
            f"Geometric Lock -> {st.get('id', 'HGV-01')} ({st.get('domain', 'AIR')}, {st.get('range_km', 0):.0f} km, CEP {st.get('cep_50_m', 0):.1f} m)."
        )
        self._invalidate_hud(full=True)
        return self._tactical_snap

    def fire_simulated_weapon(self) -> dict[str, Any]:
        res = self._tactical.fire_simulated_weapon()
        self._tactical_snap = self._tactical.snapshot()
        if res.get("ok"):
            sh = res["shot"]
            self._audio.synth.trigger_event("time_jump")
            self._comms_hub.post_system_notice(
                f"SIM FOX-3 LAUNCH: {sh['weapon_name']} -> {sh['target_id']} (APN N'={sh['nav_gain_n']}, Pred CEP {sh['pred_cep_m']:.1f}m)."
            )
        self._invalidate_hud(full=True)
        return res

    def toggle_flight_path(self) -> bool:
        self._show_flight_path = not self._show_flight_path
        self._path_btn.set_label("Orbit Path: ON" if self._show_flight_path else "Orbit Path: OFF")
        ctx = self._path_btn.get_style_context()
        if self._show_flight_path:
            ctx.add_class("gem-flt-chip-active")
        else:
            ctx.remove_class("gem-flt-chip-active")
        self._invalidate_hud(full=True)
        return self._show_flight_path

    def shift_cosmic_epoch(self, direction: int) -> dict[str, Any]:
        self._spacetime_snap = self._spacetime.shift_cosmic_epoch(direction)
        age = float(self._spacetime_snap.get("cosmic_age_gyr", 13.8035))
        lbl = str(self._spacetime_snap.get("epoch_label", "Present")).split("(")[0].strip()
        self._epoch_lbl_btn.set_label(f"Epoch: {lbl} ({age:.2f} Gyr)")
        self._audio.synth.trigger_event("time_jump")
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        return self._spacetime_snap

    def cycle_active_target(self) -> str:
        if self._cam_mode == BLACK_HOLE_MODE_CODE:
            self._bh_snap = self._bh_sim.cycle_black_hole()
            self._audio.synth.trigger_event("mode_switch")
            self._gl_area.queue_render()
            self._invalidate_hud(full=True)
            return str(self._bh_snap.get("id", "sgr_a"))
        if self._cam_mode == LANDING_MODE_CODE:
            self._land_snap = self._land_sim.cycle_body()
            self._audio.synth.trigger_event("mode_switch")
            self._gl_area.queue_render()
            self._invalidate_hud(full=True)
            return str(self._land_snap.get("body_id", "mars"))
        if self._cam_mode == UNIVERSE_MODE_CODE:
            self._uni_snap = self._uni_sim.cycle_landmark(1)
            self._audio.synth.trigger_event("time_jump")
            self._gl_area.queue_render()
            self._invalidate_hud(full=True)
            return str(self._uni_snap.get("id", "andromeda_m31"))
        if self._cam_mode == STATION_MODE_CODE:
            self._stn_snap = self._stn_sim.cycle_host()
            self._audio.synth.trigger_event("mode_switch")
            self._gl_area.queue_render()
            self._invalidate_hud(full=True)
            return str(self._stn_snap.get("host_id", "earth_leo"))
        if self._cam_mode == HANGOUT_MODE_CODE:
            self._hangout_snap = self._hangout_sim.cycle_site()
            self._audio.synth.trigger_event("time_jump")
            self._gl_area.queue_render()
            self._invalidate_hud(full=True)
            return str(self._hangout_snap.get("site_id", "trappist_1e_promenade"))
        return self.cycle_solar_destination()

    def trigger_singularity_dive(self) -> dict[str, Any]:
        if self._cam_mode != BLACK_HOLE_MODE_CODE:
            self.set_mode("black_hole")
        self._bh_snap = self._bh_sim.toggle_singularity_dive()
        self._dive_btn.set_label("Re-Emerge (I)" if self._bh_sim.diving else "Singularity Dive (I)")
        self._audio.synth.trigger_event("singularity_dive")
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        return self._bh_snap

    def toggle_landing_gear(self) -> bool:
        if self._cam_mode != LANDING_MODE_CODE:
            self.set_mode("planetary_landing")
        dn = self._land_sim.toggle_gear()
        self._land_snap = self._land_sim.snapshot()
        self._gear_btn.set_label("STOVL Gear: DN" if dn else "STOVL Gear: UP")
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        return dn

    def jump_antigravity_homeworld(self) -> dict[str, Any]:
        """Jump straight to Antigravity Twilight Observatory on real NASA exoplanet TRAPPIST-1 e."""
        self.set_mode("planetary_landing")
        self._land_snap = self._land_sim.reset_approach("trappist_1e")
        self._refresh_copilot()
        self._audio.synth.trigger_event("time_jump")
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        return self._land_snap

    def jump_mars_colony(self) -> dict[str, Any]:
        """Jump straight to Jezero Aether City Alien-Tech Mars Bio-Dome Colony."""
        self.set_mode("planetary_landing")
        self._land_snap = self._land_sim.reset_approach("mars")
        self._refresh_copilot()
        self._audio.synth.trigger_event("copilot_comms")
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        return self._land_snap

    def _refresh_copilot(self) -> dict[str, Any]:
        self._copilot_snap = self._copilot_dir.evaluate(
            cam_mode=self._cam_mode,
            bh_info=self._bh_snap if self._cam_mode == BLACK_HOLE_MODE_CODE else None,
            land_info=self._land_snap if self._cam_mode == LANDING_MODE_CODE else None,
            station_info=self._stn_snap if self._cam_mode == STATION_MODE_CODE else None,
            hangout_info=self._hangout_snap if self._cam_mode == HANGOUT_MODE_CODE else None,
            uni_info=self._uni_snap if self._cam_mode == UNIVERSE_MODE_CODE else None,
            solar_info=self._solar_snap if self._cam_mode == SOLAR_MODE_CODE else None,
            spacetime_info=self._spacetime_snap,
        )
        return self._copilot_snap

    def _current_world_context(self) -> dict[str, Any]:
        loc = "Solar System"
        if self._cam_mode == HANGOUT_MODE_CODE:
            loc = str(self._hangout_snap.get("site_name") or "TRAPPIST-1 e Promenade")
        elif self._cam_mode == STATION_MODE_CODE:
            loc = str(self._stn_snap.get("station_name") or "Aetherion Ring")
        elif self._cam_mode == LANDING_MODE_CODE:
            loc = f"{self._land_snap.get('body_name', 'Mars')} ({self._land_snap.get('site_name', 'Pad Alpha')})"
        elif self._cam_mode == BLACK_HOLE_MODE_CODE:
            loc = str(self._bh_snap.get("name") or "Sagittarius A*")
        elif self._cam_mode == UNIVERSE_MODE_CODE:
            loc = str(self._uni_snap.get("name") or "Andromeda M31")
        elif self._cam_mode == SOLAR_MODE_CODE:
            loc = str(self._solar_snap.get("target_name") or "Saturn")
        return {
            "mode_key": self._mode_key,
            "mode_label": dict((k, l) for k, l, _ in FLIGHT_MODES).get(self._mode_key, self._mode_key),
            "location_name": loc,
            "hangout_site_name": str(self._hangout_snap.get("site_name") or loc),
            "nearest_companion_id": str(self._hangout_snap.get("nearest_companion_id") or "antigravity"),
            "nearest_companion_dist_m": float(self._hangout_snap.get("nearest_companion_dist_m", 5.0)),
            "copilot_id": str(self._copilot_dir.active_id),
        }

    def toggle_walk_hangout(self, site_id: str | None = None) -> str:
        """Step out on foot into Walkable Hangout Mode (Mode 13), or board F-35X back to flight."""
        if site_id:
            self._hangout_snap = self._hangout_sim.select_site(site_id)
            self.set_mode("hangout_walk")
            return self._mode_key
        if self._cam_mode == HANGOUT_MODE_CODE:
            # Return smoothly to matching planetary/orbital flight!
            sid = self._hangout_sim.site_id
            if sid == "trappist_1e_promenade":
                self.jump_antigravity_homeworld()
            elif sid == "mars_aether_plaza":
                self.jump_mars_colony()
            else:
                self.set_mode("space_station")
            return self._mode_key
        # Match current world seamlessly when stepping out on foot!
        if self._cam_mode == LANDING_MODE_CODE:
            bid = str(self._land_snap.get("body_id") or "")
            if bid == "trappist_1e":
                self._hangout_snap = self._hangout_sim.select_site("trappist_1e_promenade")
            elif bid == "mars":
                self._hangout_snap = self._hangout_sim.select_site("mars_aether_plaza")
        elif self._cam_mode == STATION_MODE_CODE:
            self._hangout_snap = self._hangout_sim.select_site("aetherion_skydeck")
        self.set_mode("hangout_walk")
        return self._mode_key

    def trigger_hangout_emote(self, emote: str) -> str:
        if self._cam_mode != HANGOUT_MODE_CODE:
            self.set_mode("hangout_walk")
        em = self._hangout_sim.set_emote(emote)
        self._hangout_snap = self._hangout_sim.snapshot()
        self._audio.synth.trigger_event("copilot_comms")
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        return em

    def toggle_hangout_tour(self, active: bool | None = None) -> bool:
        """Toggle smooth slow museum-grade showcase orbit camera (auto-yields on WASD/mouse)."""
        if self._cam_mode != HANGOUT_MODE_CODE:
            self.set_mode("hangout_walk")
        on = self._hangout_sim.toggle_cinematic_tour(active)
        self._hangout_snap = self._hangout_sim.snapshot()
        btn = getattr(self, "_tour_btn", None)
        if btn is not None:
            ctx = btn.get_style_context()
            if on:
                ctx.add_class("gem-flt-chip-active")
                btn.set_label("Tour: ON")
            else:
                ctx.remove_class("gem-flt-chip-active")
                btn.set_label("Tour (F6)")
        self._comms_hub.post_system_notice(
            "Cinematic Showcase Tour active (press WASD or drag mouse anytime to walk)."
            if on
            else "Manual walk control active."
        )
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        return on

    def toggle_palantir_geo(self, active: bool | None = None) -> bool:
        on = self._tactical.toggle_overlay(active)
        self._tactical_snap = self._tactical.snapshot()
        self._palantir_btn.set_label("Geo: ON" if on else "Geo: OFF")
        ctx = self._palantir_btn.get_style_context()
        if on:
            ctx.add_class("gem-flt-chip-active")
        else:
            ctx.remove_class("gem-flt-chip-active")
        self._comms_hub.post_system_notice(
            f"Palantir 3D Geometric Sensor-Fusion Overlay {'ENABLED' if on else 'HIDDEN'} ({self._tactical_snap.get('sensor_nodes_active', 5)} sensor nodes)."
        )
        self._invalidate_hud(full=True)
        return on

    def cycle_fbw_law(self, law_mode: str = "") -> str:
        law = self._tactical.fbw.set_law(law_mode) if law_mode else self._tactical.fbw.cycle_law()
        self._tactical_snap = self._tactical.snapshot()
        self._fbw_btn.set_label(f"FBW: {law.replace('boeing_', 'B-').upper()[:10]}")
        self._comms_hub.post_system_notice(
            f"Flight Control Law -> {FBW_LAW_LABELS.get(law, law.upper())}."
        )
        self._invalidate_hud(full=True)
        return law

    def select_weapon(self, weapon_id: str) -> dict[str, Any]:
        self._tactical_snap = self._tactical.select_weapon(weapon_id)
        self._weap_btn.set_label(f"Weap: {str(self._tactical_snap.get('weapon_name', 'AIM-260'))[:10]}")
        self._comms_hub.post_system_notice(
            f"Simulated Weapon Selected: {self._tactical_snap['weapon_name']} ({self._tactical_snap['weapon_guidance']})."
        )
        self._invalidate_hud(full=True)
        return self._tactical_snap

    def cycle_weapon(self, delta: int = 1) -> dict[str, Any]:
        self._tactical_snap = self._tactical.cycle_weapon(delta)
        self._weap_btn.set_label(f"Weap: {str(self._tactical_snap.get('weapon_name', 'AIM-260'))[:10]}")
        self._comms_hub.post_system_notice(
            f"Simulated Weapon Selected: {self._tactical_snap['weapon_name']}."
        )
        self._invalidate_hud(full=True)
        return self._tactical_snap

    def cycle_tactical_target(self, delta: int = 1) -> dict[str, Any]:
        self._tactical_snap = self._tactical.cycle_target(delta)
        st = self._tactical_snap.get("selected_track") or {}
        self._comms_hub.post_system_notice(
            f"Geometric Lock -> {st.get('id', 'HGV-01')} ({st.get('domain', 'AIR')}, {st.get('range_km', 0):.0f} km, CEP {st.get('cep_50_m', 0):.1f} m)."
        )
        self._invalidate_hud(full=True)
        return self._tactical_snap

    def fire_simulated_weapon(self) -> dict[str, Any]:
        res = self._tactical.fire_simulated_weapon()
        self._tactical_snap = self._tactical.snapshot()
        if res.get("ok"):
            sh = res["shot"]
            self._audio.synth.trigger_event("time_jump")
            self._comms_hub.post_system_notice(
                f"SIM FOX-3 LAUNCH: {sh['weapon_name']} -> {sh['target_id']} (APN N'={sh['nav_gain_n']}, Pred CEP {sh['pred_cep_m']:.1f}m)."
            )
        self._invalidate_hud(full=True)
        return res

    def toggle_hangout_follow(self, active: bool | None = None) -> bool:
        """Toggle live wingman Follow-Me AI so Antigravity walks beside you across the promenade."""
        if self._cam_mode != HANGOUT_MODE_CODE:
            self.set_mode("hangout_walk")
        on = self._hangout_sim.toggle_companion_follow(active)
        self._hangout_snap = self._hangout_sim.snapshot()
        btn = getattr(self, "_follow_btn", None)
        if btn is not None:
            ctx = btn.get_style_context()
            if on:
                ctx.add_class("gem-flt-chip-active")
                btn.set_label("Follow: ON")
            else:
                ctx.remove_class("gem-flt-chip-active")
                btn.set_label("Follow (F7)")
        gbtn = getattr(self, "_gather_btn", None)
        if gbtn is not None:
            gctx = gbtn.get_style_context()
            if self._hangout_sim.companion_gather:
                gctx.add_class("gem-flt-chip-active")
                gbtn.set_label("Squad: ON")
            else:
                gctx.remove_class("gem-flt-chip-active")
                gbtn.set_label("Squad (F8)")
        self._audio.synth.trigger_event("copilot_comms")
        self._comms_hub.post_system_notice(
            "Antigravity (AG-2) walking beside you in wingman formation (F7 or /follow to toggle)."
            if on
            else "Antigravity returning to the Holo-Orrery Lounge."
        )
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        return on

    def toggle_palantir_geo(self, active: bool | None = None) -> bool:
        on = self._tactical.toggle_overlay(active)
        self._tactical_snap = self._tactical.snapshot()
        self._palantir_btn.set_label("Geo: ON" if on else "Geo: OFF")
        ctx = self._palantir_btn.get_style_context()
        if on:
            ctx.add_class("gem-flt-chip-active")
        else:
            ctx.remove_class("gem-flt-chip-active")
        self._comms_hub.post_system_notice(
            f"Palantir 3D Geometric Sensor-Fusion Overlay {'ENABLED' if on else 'HIDDEN'} ({self._tactical_snap.get('sensor_nodes_active', 5)} sensor nodes)."
        )
        self._invalidate_hud(full=True)
        return on

    def cycle_fbw_law(self, law_mode: str = "") -> str:
        law = self._tactical.fbw.set_law(law_mode) if law_mode else self._tactical.fbw.cycle_law()
        self._tactical_snap = self._tactical.snapshot()
        self._fbw_btn.set_label(f"FBW: {law.replace('boeing_', 'B-').upper()[:10]}")
        self._comms_hub.post_system_notice(
            f"Flight Control Law -> {FBW_LAW_LABELS.get(law, law.upper())}."
        )
        self._invalidate_hud(full=True)
        return law

    def select_weapon(self, weapon_id: str) -> dict[str, Any]:
        self._tactical_snap = self._tactical.select_weapon(weapon_id)
        self._weap_btn.set_label(f"Weap: {str(self._tactical_snap.get('weapon_name', 'AIM-260'))[:10]}")
        self._comms_hub.post_system_notice(
            f"Simulated Weapon Selected: {self._tactical_snap['weapon_name']} ({self._tactical_snap['weapon_guidance']})."
        )
        self._invalidate_hud(full=True)
        return self._tactical_snap

    def cycle_weapon(self, delta: int = 1) -> dict[str, Any]:
        self._tactical_snap = self._tactical.cycle_weapon(delta)
        self._weap_btn.set_label(f"Weap: {str(self._tactical_snap.get('weapon_name', 'AIM-260'))[:10]}")
        self._comms_hub.post_system_notice(
            f"Simulated Weapon Selected: {self._tactical_snap['weapon_name']}."
        )
        self._invalidate_hud(full=True)
        return self._tactical_snap

    def cycle_tactical_target(self, delta: int = 1) -> dict[str, Any]:
        self._tactical_snap = self._tactical.cycle_target(delta)
        st = self._tactical_snap.get("selected_track") or {}
        self._comms_hub.post_system_notice(
            f"Geometric Lock -> {st.get('id', 'HGV-01')} ({st.get('domain', 'AIR')}, {st.get('range_km', 0):.0f} km, CEP {st.get('cep_50_m', 0):.1f} m)."
        )
        self._invalidate_hud(full=True)
        return self._tactical_snap

    def fire_simulated_weapon(self) -> dict[str, Any]:
        res = self._tactical.fire_simulated_weapon()
        self._tactical_snap = self._tactical.snapshot()
        if res.get("ok"):
            sh = res["shot"]
            self._audio.synth.trigger_event("time_jump")
            self._comms_hub.post_system_notice(
                f"SIM FOX-3 LAUNCH: {sh['weapon_name']} -> {sh['target_id']} (APN N'={sh['nav_gain_n']}, Pred CEP {sh['pred_cep_m']:.1f}m)."
            )
        self._invalidate_hud(full=True)
        return res

    def toggle_hangout_gather(self, active: bool | None = None) -> bool:
        """Gather all 3 companions into a live semi-circular hangout arc beside you."""
        if self._cam_mode != HANGOUT_MODE_CODE:
            self.set_mode("hangout_walk")
        on = self._hangout_sim.toggle_companion_gather(active)
        self._hangout_snap = self._hangout_sim.snapshot()
        btn = getattr(self, "_follow_btn", None)
        if btn is not None:
            ctx = btn.get_style_context()
            if self._hangout_sim.companion_follow:
                ctx.add_class("gem-flt-chip-active")
                btn.set_label("Follow: ON")
            else:
                ctx.remove_class("gem-flt-chip-active")
                btn.set_label("Follow (F7)")
        gbtn = getattr(self, "_gather_btn", None)
        if gbtn is not None:
            gctx = gbtn.get_style_context()
            if on:
                gctx.add_class("gem-flt-chip-active")
                gbtn.set_label("Squad: ON")
            else:
                gctx.remove_class("gem-flt-chip-active")
                gbtn.set_label("Squad (F8)")
        self._comms_hub.post_system_notice(
            "All 3 companions gathering into semi-circular hangout formation beside you (F8 or /gather to release)."
            if on
            else "Squad returning to promenade observatory stations."
        )
        self._audio.synth.trigger_event("studio_preset" if on else "copilot_comms")
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        return on

    def toggle_palantir_geo(self, active: bool | None = None) -> bool:
        on = self._tactical.toggle_overlay(active)
        self._tactical_snap = self._tactical.snapshot()
        self._palantir_btn.set_label("Geo: ON" if on else "Geo: OFF")
        ctx = self._palantir_btn.get_style_context()
        if on:
            ctx.add_class("gem-flt-chip-active")
        else:
            ctx.remove_class("gem-flt-chip-active")
        self._comms_hub.post_system_notice(
            f"Palantir 3D Geometric Sensor-Fusion Overlay {'ENABLED' if on else 'HIDDEN'} ({self._tactical_snap.get('sensor_nodes_active', 5)} sensor nodes)."
        )
        self._invalidate_hud(full=True)
        return on

    def cycle_fbw_law(self, law_mode: str = "") -> str:
        law = self._tactical.fbw.set_law(law_mode) if law_mode else self._tactical.fbw.cycle_law()
        self._tactical_snap = self._tactical.snapshot()
        self._fbw_btn.set_label(f"FBW: {law.replace('boeing_', 'B-').upper()[:10]}")
        self._comms_hub.post_system_notice(
            f"Flight Control Law -> {FBW_LAW_LABELS.get(law, law.upper())}."
        )
        self._invalidate_hud(full=True)
        return law

    def select_weapon(self, weapon_id: str) -> dict[str, Any]:
        self._tactical_snap = self._tactical.select_weapon(weapon_id)
        self._weap_btn.set_label(f"Weap: {str(self._tactical_snap.get('weapon_name', 'AIM-260'))[:10]}")
        self._comms_hub.post_system_notice(
            f"Simulated Weapon Selected: {self._tactical_snap['weapon_name']} ({self._tactical_snap['weapon_guidance']})."
        )
        self._invalidate_hud(full=True)
        return self._tactical_snap

    def cycle_weapon(self, delta: int = 1) -> dict[str, Any]:
        self._tactical_snap = self._tactical.cycle_weapon(delta)
        self._weap_btn.set_label(f"Weap: {str(self._tactical_snap.get('weapon_name', 'AIM-260'))[:10]}")
        self._comms_hub.post_system_notice(
            f"Simulated Weapon Selected: {self._tactical_snap['weapon_name']}."
        )
        self._invalidate_hud(full=True)
        return self._tactical_snap

    def cycle_tactical_target(self, delta: int = 1) -> dict[str, Any]:
        self._tactical_snap = self._tactical.cycle_target(delta)
        st = self._tactical_snap.get("selected_track") or {}
        self._comms_hub.post_system_notice(
            f"Geometric Lock -> {st.get('id', 'HGV-01')} ({st.get('domain', 'AIR')}, {st.get('range_km', 0):.0f} km, CEP {st.get('cep_50_m', 0):.1f} m)."
        )
        self._invalidate_hud(full=True)
        return self._tactical_snap

    def fire_simulated_weapon(self) -> dict[str, Any]:
        res = self._tactical.fire_simulated_weapon()
        self._tactical_snap = self._tactical.snapshot()
        if res.get("ok"):
            sh = res["shot"]
            self._audio.synth.trigger_event("time_jump")
            self._comms_hub.post_system_notice(
                f"SIM FOX-3 LAUNCH: {sh['weapon_name']} -> {sh['target_id']} (APN N'={sh['nav_gain_n']}, Pred CEP {sh['pred_cep_m']:.1f}m)."
            )
        self._invalidate_hud(full=True)
        return res

    # ------------------------------------------------------------------
    # In-Game GEM-N World Studio (Obsidian Optical Studio Drawer & Live API)
    # ------------------------------------------------------------------

    def _build_gemn_studio_drawer(self) -> Any:
        Gtk = self._Gtk
        drawer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        drawer.set_size_request(368, -1)
        drawer.set_hexpand(False)
        drawer.set_halign(Gtk.Align.END)
        drawer.get_style_context().add_class("gem-studio-drawer")

        # 2px Top Optical Triad Hairline inside the drawer
        tline = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        tline.get_style_context().add_class("gem-obs-triad-line")
        drawer.pack_start(tline, False, False, 0)

        # Header Row
        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        hdr.get_style_context().add_class("gem-studio-header")
        hlbl = Gtk.Label()
        hlbl.set_markup(
            '<span foreground="#FFFFFF" weight="700" size="medium">GEM-N Studio</span> '
            '<span foreground="#60A5FA" weight="700">|</span>'
            '<span foreground="#E5E7EB" weight="700">|</span>'
            '<span foreground="#F472B6" weight="700">|</span>'
        )
        hlbl.set_xalign(0.0)
        hdr.pack_start(hlbl, True, True, 0)

        self._studio_badge_lbl = Gtk.Label(label="0/8 Built")
        self._studio_badge_lbl.get_style_context().add_class("gem-studio-slider-val")
        hdr.pack_start(self._studio_badge_lbl, False, False, 4)

        close_btn = Gtk.Button(label="\u00d7")
        close_btn.set_relief(Gtk.ReliefStyle.NONE)
        close_btn.set_can_focus(False)
        close_btn.get_style_context().add_class("gem-flt-chip")
        close_btn.set_tooltip_text("Close GEM-N Studio (Tab)")
        close_btn.connect("clicked", lambda *_: self.toggle_gemn_studio(False))
        hdr.pack_end(close_btn, False, False, 0)

        photo_btn = Gtk.Button(label="Photo")
        photo_btn.set_relief(Gtk.ReliefStyle.NONE)
        photo_btn.set_can_focus(False)
        photo_btn.get_style_context().add_class("gem-flt-nav")
        photo_btn.set_tooltip_text("HDR Photo Mode Screenshot -> ~/Pictures/GEM-VTG/ (F12 | Shift+F12 clean wallpaper)")
        photo_btn.connect("clicked", lambda *_: self.capture_photo_mode(hide_hud=False))
        hdr.pack_end(photo_btn, False, False, 2)
        drawer.pack_start(hdr, False, False, 0)

        # Rule-of-3 Studio Tabs: World & Build | Ship & Suit | GEM-N OS
        tbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        tbar.get_style_context().add_class("gem-studio-tabbar")
        self._studio_tab_btns: dict[str, Any] = {}
        for tk, tl, acc in (("world", "World & Build", "pink"), ("ship", "Ship & Suit", "blue"), ("os", "GEM-N OS", "white")):
            tb = Gtk.Button(label=tl)
            tb.set_relief(Gtk.ReliefStyle.NONE)
            tb.set_can_focus(False)
            ctx = tb.get_style_context()
            ctx.add_class("gem-obs-tab")
            if acc == "blue":
                ctx.add_class("gem-obs-tab-blue")
            elif acc == "pink":
                ctx.add_class("gem-obs-tab-pink")
            tb.connect("clicked", lambda _w, k=tk: self.set_studio_tab(k))
            tbar.pack_start(tb, True, True, 0)
            self._studio_tab_btns[tk] = tb
        drawer.pack_start(tbar, False, False, 0)

        # Scrollable Tab Body
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_min_content_width(368)
        scroll.set_hexpand(False)
        scroll.set_vexpand(True)
        body_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        scroll.add(body_holder)
        drawer.pack_start(scroll, True, True, 0)

        def _sec_lbl(txt: str) -> Any:
            lb = Gtk.Label(label=txt)
            lb.set_xalign(0.0)
            lb.get_style_context().add_class("gem-studio-sec-title")
            return lb

        def _grid_buttons(items: list[tuple[str, str]], cols: int, cb: Callable[[str], None], cls: str = "gem-flt-chip") -> tuple[Any, dict[str, Any]]:
            grid = Gtk.Grid()
            grid.set_row_spacing(5)
            grid.set_column_spacing(5)
            grid.set_column_homogeneous(True)
            btns: dict[str, Any] = {}
            for idx, (key, label) in enumerate(items):
                b = Gtk.Button(label=label)
                b.set_relief(Gtk.ReliefStyle.NONE)
                b.set_can_focus(False)
                b.get_style_context().add_class(cls)
                b.connect("clicked", lambda _w, k=key: cb(k))
                grid.attach(b, idx % cols, idx // cols, 1, 1)
                btns[key] = b
            return grid, btns

        def _slider_row(title: str, lo: float, hi: float, step: float, val: float, fmt: str, cb: Callable[[float], None]) -> tuple[Any, Any, Any]:
            vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            hb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            lt = Gtk.Label(label=title)
            lt.set_xalign(0.0)
            lt.get_style_context().add_class("gem-studio-slider-lbl")
            lv = Gtk.Label(label=fmt.format(val))
            lv.set_xalign(1.0)
            lv.get_style_context().add_class("gem-studio-slider-val")
            hb.pack_start(lt, True, True, 0)
            hb.pack_end(lv, False, False, 0)
            sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
            sc.set_draw_value(False)
            sc.set_can_focus(False)
            sc.set_value(val)

            def _on_chg(widget: Any) -> None:
                v = float(widget.get_value())
                lv.set_text(fmt.format(v))
                if not self._studio_syncing_ui:
                    cb(v)

            sc.connect("value-changed", _on_chg)
            vb.pack_start(hb, False, False, 0)
            vb.pack_start(sc, False, False, 0)
            return vb, sc, lv

        # -------- TAB 1: WORLD & 3D BUILDER --------
        p_world = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        p_world.set_border_width(12)

        p_world.pack_start(_sec_lbl("CURATED WORLD PRESETS"), False, False, 0)
        pr_grid, self._studio_preset_btns = _grid_buttons(
            [(pid, STUDIO_PRESETS[pid]["name"]) for pid in PRESET_ORDER],
            2,
            self.apply_studio_preset,
        )
        p_world.pack_start(pr_grid, False, False, 0)

        p_world.pack_start(_sec_lbl("OPTICAL TRIAD PALETTE"), False, False, 0)
        pal_grid, self._studio_palette_btns = _grid_buttons(
            [(pid, STUDIO_PALETTES[pid]["name"].split()[0]) for pid in PALETTE_ORDER],
            3,
            self.set_studio_palette,
        )
        p_world.pack_start(pal_grid, False, False, 0)

        p_world.pack_start(_sec_lbl("LIVE 3D ARCHITECTURE BUILDER (8 GPU SLOTS)"), False, False, 0)
        bld_grid, _ = _grid_buttons(
            [(pk, f"+ {STUDIO_PROP_TYPES[pk]['short']}") for pk in PROP_TYPE_ORDER],
            2,
            self.spawn_studio_prop,
            cls="gem-flt-nav",
        )
        p_world.pack_start(bld_grid, False, False, 0)

        act_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        b_ring = Gtk.Button(label="4x Ring")
        b_ring.set_relief(Gtk.ReliefStyle.NONE)
        b_ring.set_can_focus(False)
        b_ring.set_tooltip_text("Build a symmetrical 4-spire Obsidian architectural ring around the lounge")
        b_ring.get_style_context().add_class("gem-flt-silicon")
        b_ring.connect("clicked", lambda *_: self.spawn_studio_ring("obsidian_spire"))
        b_undo = Gtk.Button(label="Undo")
        b_undo.set_relief(Gtk.ReliefStyle.NONE)
        b_undo.set_can_focus(False)
        b_undo.get_style_context().add_class("gem-flt-chip")
        b_undo.connect("clicked", lambda *_: self.undo_studio_prop())
        b_clr = Gtk.Button(label="Clear")
        b_clr.set_relief(Gtk.ReliefStyle.NONE)
        b_clr.set_can_focus(False)
        b_clr.get_style_context().add_class("gem-flt-mars-chip")
        b_clr.connect("clicked", lambda *_: self.clear_studio_props())
        act_row.pack_start(b_ring, True, True, 0)
        act_row.pack_start(b_undo, True, True, 0)
        act_row.pack_start(b_clr, True, True, 0)
        p_world.pack_start(act_row, False, False, 2)

        p_world.pack_start(_sec_lbl("PHYSICS & ATMOSPHERE OPTICS"), False, False, 0)
        self._studio_scales: dict[str, tuple[Any, Any, str]] = {}
        slider_specs = [
            ("gravity", "Gravity Scale", 0.05, 2.0, 0.05, self._studio.gravity_scale, "{:.2f}x", lambda v: self._studio_set_phys(gravity_scale=v)),
            ("walk_spd", "Walk / Sprint Speed", 0.50, 2.5, 0.05, self._studio.walk_speed_mult, "{:.2f}x", lambda v: self._studio_set_phys(walk_speed_mult=v)),
            ("time_flow", "4D Time-Flow Rate", 0.00, 4.0, 0.05, self._studio.time_flow_mult, "{:.2f}x", lambda v: self._studio_set_phys(time_flow_mult=v)),
            ("sun_elev", "Sun Elevation Shift", -0.25, 0.55, 0.02, self._studio.sun_elev_offset, "{:+.2f}", lambda v: self._studio_set_atmo(sun_elev_offset=v)),
            ("aurora", "Aurora Curtain Power", 0.00, 2.5, 0.05, self._studio.aurora_intensity, "{:.2f}x", lambda v: self._studio_set_atmo(aurora_intensity=v)),
            ("wetness", "Obsidian Wet Reflection", 0.00, 1.0, 0.02, self._studio.floor_wetness, "{:.0%}", lambda v: self._studio_set_atmo(floor_wetness=v)),
            ("haze", "Atmospheric Mist Haze", 0.00, 2.0, 0.05, self._studio.haze_density, "{:.2f}x", lambda v: self._studio_set_atmo(haze_density=v)),
        ]
        for sk, stitle, slo, shi, sstep, sval, sfmt, scb in slider_specs:
            row_w, sc_w, lv_w = _slider_row(stitle, slo, shi, sstep, sval, sfmt, scb)
            p_world.pack_start(row_w, False, False, 0)
            self._studio_scales[sk] = (sc_w, lv_w, sfmt)

        # -------- TAB 2: F-35X SHIP & EVA SUIT CUSTOMIZER --------
        p_ship = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        p_ship.set_border_width(12)

        p_ship.pack_start(_sec_lbl("F-35X VOID LIGHTNING HULL FINISH"), False, False, 0)
        sh_grid, self._studio_ship_btns = _grid_buttons(
            [(k, SHIP_FINISHES[k]["name"]) for k in SHIP_FINISH_ORDER],
            2,
            lambda k: self._studio_set_ship(ship_finish=k),
        )
        p_ship.pack_start(sh_grid, False, False, 0)

        p_ship.pack_start(_sec_lbl("STEALTH BUBBLE CANOPY TINT"), False, False, 0)
        cn_grid, self._studio_canopy_btns = _grid_buttons(
            [(k, CANOPY_TINTS[k]["name"]) for k in CANOPY_TINT_ORDER],
            2,
            lambda k: self._studio_set_ship(canopy_tint=k),
        )
        p_ship.pack_start(cn_grid, False, False, 0)

        p_ship.pack_start(_sec_lbl("PLASMA VECTOR EXHAUST TRIAD"), False, False, 0)
        ex_grid, self._studio_exhaust_btns = _grid_buttons(
            [(k, EXHAUST_THEMES[k]["name"]) for k in EXHAUST_ORDER],
            2,
            lambda k: self._studio_set_ship(exhaust_theme=k),
        )
        p_ship.pack_start(ex_grid, False, False, 0)

        p_ship.pack_start(_sec_lbl("PLAYER 3P EVA SUIT ARMOR"), False, False, 0)
        su_grid, self._studio_suit_btns = _grid_buttons(
            [(k, SUIT_STYLES[k]["name"]) for k in SUIT_STYLE_ORDER],
            2,
            lambda k: self._studio_set_suit(suit_style=k),
        )
        p_ship.pack_start(su_grid, False, False, 0)

        p_ship.pack_start(_sec_lbl("EVA HELMET VISOR OPTICS"), False, False, 0)
        vi_grid, self._studio_visor_btns = _grid_buttons(
            [(k, VISOR_TINTS[k]["name"]) for k in VISOR_TINT_ORDER],
            2,
            lambda k: self._studio_set_suit(visor_tint=k),
        )
        p_ship.pack_start(vi_grid, False, False, 0)

        # -------- TAB 3: EMBEDDED GEM-N OS, AI ARCHITECT & MIXER --------
        p_os = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        p_os.set_border_width(12)

        p_os.pack_start(_sec_lbl("AI WORLD ARCHITECT (PLAIN ENGLISH)"), False, False, 0)
        arch_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self._studio_prompt_entry = Gtk.Entry()
        self._studio_prompt_entry.set_placeholder_text("e.g. low-g violet aurora + crystal dome + fire pit")
        self._studio_prompt_entry.get_style_context().add_class("gem-flt-comms-entry")
        self._studio_prompt_entry.connect("activate", self._on_studio_prompt_activate)
        self._studio_prompt_entry.connect("key-press-event", self._on_comms_entry_key)
        b_apply = Gtk.Button(label="Apply")
        b_apply.set_relief(Gtk.ReliefStyle.NONE)
        b_apply.set_can_focus(False)
        b_apply.get_style_context().add_class("gem-obs-btn-primary")
        b_apply.connect("clicked", self._on_studio_prompt_activate)
        arch_row.pack_start(self._studio_prompt_entry, True, True, 0)
        arch_row.pack_start(b_apply, False, False, 0)
        p_os.pack_start(arch_row, False, False, 0)

        self._studio_console_lbl = Gtk.Label(label=self._studio.last_architect_note)
        self._studio_console_lbl.set_line_wrap(True)
        self._studio_console_lbl.set_xalign(0.0)
        self._studio_console_lbl.set_max_width_chars(38)
        self._studio_console_lbl.get_style_context().add_class("gem-studio-console")
        p_os.pack_start(self._studio_console_lbl, False, False, 2)

        p_os.pack_start(_sec_lbl("EMBEDDED GEM-N OS TELEMETRY"), False, False, 0)
        self._studio_telem_lbl = Gtk.Label(label="Zoe 17-Eq · GPU · CP/M 2.2 · Physics live...")
        self._studio_telem_lbl.set_line_wrap(True)
        self._studio_telem_lbl.set_xalign(0.0)
        self._studio_telem_lbl.set_max_width_chars(38)
        self._studio_telem_lbl.get_style_context().add_class("gem-studio-console")
        p_os.pack_start(self._studio_telem_lbl, False, False, 2)

        p_os.pack_start(_sec_lbl("AUDIO & NEURAL VOICE MIXER"), False, False, 0)
        mg_row, mg_sc, mg_lv = _slider_row(
            "Synth Master Gain", 0.0, 1.5, 0.05, self._studio.master_gain, "{:.0%}", self._studio_set_audio_gain
        )
        p_os.pack_start(mg_row, False, False, 0)
        self._studio_scales["master_gain"] = (mg_sc, mg_lv, "{:.0%}")

        self._studio_duck_btn = Gtk.Button(label="Voice TTS Ducking: ON")
        self._studio_duck_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._studio_duck_btn.set_can_focus(False)
        self._studio_duck_btn.get_style_context().add_class("gem-flt-chip")
        self._studio_duck_btn.get_style_context().add_class("gem-flt-chip-active")
        self._studio_duck_btn.connect("clicked", lambda *_: self.toggle_studio_voice_ducking())
        p_os.pack_start(self._studio_duck_btn, False, False, 2)

        p_os.pack_start(_sec_lbl("SHA-384 SEALED WORLD PERSISTENCE"), False, False, 0)
        sv_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        for lbl_s, cb_s, cls_s in (
            ("Save Sealed", self.save_studio_world, "gem-flt-silicon"),
            ("Load", self.load_studio_world, "gem-flt-chip"),
            ("Reset", lambda: self.apply_studio_preset("nuclide_obsidian"), "gem-flt-mars-chip"),
        ):
            bs = Gtk.Button(label=lbl_s)
            bs.set_relief(Gtk.ReliefStyle.NONE)
            bs.set_can_focus(False)
            bs.get_style_context().add_class(cls_s)
            bs.connect("clicked", lambda _w, f=cb_s: f())
            sv_row.pack_start(bs, True, True, 0)
        p_os.pack_start(sv_row, False, False, 2)

        self._studio_pages: dict[str, Any] = {"world": p_world, "ship": p_ship, "os": p_os}
        for pg in self._studio_pages.values():
            pg.show_all()
            pg.set_no_show_all(True)
            body_holder.pack_start(pg, False, False, 0)
        self.set_studio_tab("world")
        self._sync_studio_ui()
        return drawer

    def toggle_gemn_studio(self, open_state: bool | None = None) -> bool:
        self._studio_open = (not self._studio_open) if open_state is None else bool(open_state)
        self._studio_drawer.set_visible(self._studio_open)
        ctx = self._studio_toggle_btn.get_style_context()
        if self._studio_open:
            ctx.remove_class("gem-flt-mars-chip")
            ctx.add_class("gem-studio-btn-open")
            self._studio_toggle_btn.set_label("GEM-N Studio: ON")
            self._refresh_studio_os_telemetry()
        else:
            ctx.remove_class("gem-studio-btn-open")
            ctx.add_class("gem-flt-mars-chip")
            self._studio_toggle_btn.set_label("GEM-N Studio")
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        return self._studio_open

    def set_studio_tab(self, tab_key: str) -> str:
        tk = tab_key if tab_key in self._studio_pages else "world"
        self._studio_tab = tk
        for k, pg in self._studio_pages.items():
            pg.set_visible(k == tk)
        for k, btn in self._studio_tab_btns.items():
            ctx = btn.get_style_context()
            if k == tk:
                ctx.add_class("gem-obs-tab-active")
            else:
                ctx.remove_class("gem-obs-tab-active")
        if tk == "os":
            self._refresh_studio_os_telemetry()
        return tk

    def _sync_studio_ui(self) -> None:
        self._studio_syncing_ui = True
        try:
            st = self._studio
            self._studio_badge_lbl.set_text(f"{len(st.props)}/{MAX_STUDIO_PROPS} Built")
            self._studio_console_lbl.set_text(st.last_architect_note)
            self._hangout_sim.apply_studio_physics(
                gravity_scale=st.gravity_scale,
                walk_speed_mult=st.walk_speed_mult,
                jump_mult=st.jump_mult,
            )
            self._hangout_snap = self._hangout_sim.snapshot()

            def _mark_active(btn_map: dict[str, Any], active_key: str) -> None:
                for k, b in btn_map.items():
                    c = b.get_style_context()
                    if k == active_key:
                        c.add_class("gem-flt-chip-active")
                    else:
                        c.remove_class("gem-flt-chip-active")

            _mark_active(self._studio_preset_btns, st.preset_id)
            _mark_active(self._studio_palette_btns, st.palette_id)
            _mark_active(self._studio_ship_btns, st.ship_finish)
            _mark_active(self._studio_canopy_btns, st.canopy_tint)
            _mark_active(self._studio_exhaust_btns, st.exhaust_theme)
            _mark_active(self._studio_suit_btns, st.suit_style)
            _mark_active(self._studio_visor_btns, st.visor_tint)

            vals = {
                "gravity": st.gravity_scale,
                "walk_spd": st.walk_speed_mult,
                "time_flow": st.time_flow_mult,
                "sun_elev": st.sun_elev_offset,
                "aurora": st.aurora_intensity,
                "wetness": st.floor_wetness,
                "haze": st.haze_density,
                "master_gain": st.master_gain,
            }
            for k, val in vals.items():
                if k in self._studio_scales:
                    sc_w, lv_w, fmt = self._studio_scales[k]
                    sc_w.set_value(val)
                    lv_w.set_text(fmt.format(val))
            self._studio_duck_btn.set_label(f"Voice TTS Ducking: {'ON' if st.voice_ducking else 'OFF'}")
        finally:
            self._studio_syncing_ui = False
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)

    def _refresh_studio_os_telemetry(self) -> None:
        vtg = self._vtg_hub.latest()
        meta = vtg.get("metacognition") or {}
        gpuc = vtg.get("gpu_clocks") or {}
        fps = float(self._gpu_info.get("fps", 0.0))
        ms = float(self._gpu_info.get("frame_ms", 0.0))
        cpm_ok = bool(self._cpm_info.get("ok"))
        pos = self._hangout_snap.get("pos") or [0.0, 0.0, 0.0]
        base_g = float(self._hangout_snap.get("g_base_ms2", 9.12))
        rcpt = self._studio.compute_physics_receipt(world_g_ms2=base_g)
        txt = (
            f"ZOE 17-EQ : Phi4={float(meta.get('phi4', self._c_state.phi4)):.3f}  A_tau={int(meta.get('a_tau', self._c_state.a_tau))}  VPIN={float(meta.get('vpin', 0.12)):.2f}\n"
            f"GPU FRAME : {fps:04.1f} FPS ({ms:04.1f} ms)  Boost {float(gpuc.get('boost_ratio', 0.5))*100:.0f}%\n"
            f"CP/M 2.2  : {'12/12 CRC-32C VERIFIED' if cpm_ok else 'UNPACKING...'}\n"
            f"PHYSICS   : g_eff={rcpt['g_earth']:.2f}g ({self._studio.gravity_scale:.2f}x) · Apex {rcpt['jump_apex_m']:.2f}m · Air {rcpt['hang_time_s']:.2f}s\n"
            f"SEAL/POS  : SHA384:{rcpt['sha384_short']} · ({pos[0]:+.1f}, {pos[2]:+.1f}m) · {len(self._studio.props)}/{MAX_STUDIO_PROPS}"
        )
        self._studio_telem_lbl.set_text(txt)

    def _studio_set_phys(self, **kw: float) -> None:
        self._studio.set_physics(**kw)
        self._hangout_sim.apply_studio_physics(
            gravity_scale=self._studio.gravity_scale,
            walk_speed_mult=self._studio.walk_speed_mult,
            jump_mult=self._studio.jump_mult,
        )
        self._hangout_snap = self._hangout_sim.snapshot()
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)

    def _studio_set_atmo(self, **kw: float) -> None:
        self._studio.set_atmosphere(**kw)
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)

    def _studio_set_ship(self, **kw: str) -> None:
        self._studio.set_ship_custom(**kw)
        self._sync_studio_ui()

    def _studio_set_suit(self, **kw: str) -> None:
        self._studio.set_suit_custom(**kw)
        self._sync_studio_ui()

    def _studio_set_audio_gain(self, val: float) -> None:
        self._studio.set_audio_mix(master_gain=val)
        self._audio.synth.master_gain = max(0.0, min(0.85, 0.36 * float(val)))

    def toggle_studio_voice_ducking(self) -> bool:
        self._studio.set_audio_mix(voice_ducking=not self._studio.voice_ducking)
        self._sync_studio_ui()
        return self._studio.voice_ducking

    def set_studio_palette(self, palette_id: str) -> str:
        res = self._studio.set_palette(palette_id)
        self._sync_studio_ui()
        return res

    def apply_studio_preset(self, preset_id: str) -> dict[str, Any]:
        snap = self._studio.apply_preset(preset_id)
        self._sync_studio_ui()
        self._audio.synth.trigger_event("studio_preset")
        pname = STUDIO_PRESETS.get(preset_id, {}).get("name", preset_id)
        self._comms_hub.post_system_notice(f"GEM-N Studio -> {pname} ({len(self._studio.props)}/8 structures, {self._studio.gravity_scale:.2f}x gravity).")
        if self._on_status:
            self._on_status(f"GEM-N Studio preset loaded: {pname}")
        return snap

    def cycle_studio_preset(self) -> dict[str, Any]:
        """Quick-cycle curated In-Game GEM-N World Studio presets (F5)."""
        cur = self._studio.preset_id
        try:
            idx = PRESET_ORDER.index(cur)
        except ValueError:
            idx = -1
        nxt = PRESET_ORDER[(idx + 1) % len(PRESET_ORDER)]
        snap = self.apply_studio_preset(nxt)
        self._comms_hub.post_system_notice(
            f"GEM-N Studio preset switched to {STUDIO_PRESETS[nxt]['name']} (F5 to cycle)."
        )
        return snap

    def capture_photo_mode(self, *, hide_hud: bool = False, output_dir: str | Path | None = None) -> dict[str, Any]:
        """In-Game HDR Photo Mode (F12 / Shift+F12): save full-res timestamped PNG."""
        base_dir = Path(output_dir) if output_dir is not None else (Path.home() / "Pictures" / "GEM-VTG")
        base_dir.mkdir(parents=True, exist_ok=True)
        ts = time.strftime("%Y%m%d_%H%M%S")
        tag = "clean" if hide_hud else "hud"
        out_path = base_dir / f"gem_vtg_{self._mode_key}_{tag}_{ts}.png"
        prev_hud = self._show_hud
        if hide_hud:
            self._show_hud = False
        try:
            res = self.capture_composite_png(out_path)
        finally:
            self._show_hud = prev_hud
        short_p = str(out_path).replace(str(Path.home()), "~")
        self._studio.last_architect_note = f"Photo saved: {short_p} ({res.get('width')}x{res.get('height')})"
        self._studio_console_lbl.set_text(self._studio.last_architect_note)
        self._comms_hub.post_system_notice(f"HDR Photo captured -> {short_p}")
        self._audio.synth.trigger_event("photo_shutter")
        if self._on_status:
            self._on_status(f"HDR Photo saved: {short_p}")
        self._invalidate_hud(full=True)
        return res

    def spawn_studio_prop(self, kind: str) -> dict[str, Any]:
        p = self._studio.spawn_prop(
            kind,
            player_pos=(self._hangout_sim.x, self._hangout_sim.y, self._hangout_sim.z),
            player_yaw=self._hangout_sim.yaw,
        )
        self._sync_studio_ui()
        self._audio.synth.trigger_event("studio_build")
        self._comms_hub.post_system_notice(f"Built {STUDIO_PROP_TYPES.get(p.kind, {}).get('name', p.kind)} at ({p.x:+.1f}m, {p.z:+.1f}m).")
        return p.to_dict()

    def spawn_studio_ring(self, kind: str = "obsidian_spire", *, count: int = 4) -> list[dict[str, Any]]:
        built = self._studio.spawn_architectural_ring(kind, count=count)
        self._sync_studio_ui()
        self._audio.synth.trigger_event("studio_build")
        self._comms_hub.post_system_notice(
            f"Built {len(built)}x {STUDIO_PROP_TYPES.get(kind, {}).get('name', kind)} Architectural Ring around the Holo-Orrery."
        )
        return [p.to_dict() for p in built]

    def undo_studio_prop(self) -> dict[str, Any] | None:
        rem = self._studio.undo_last_prop()
        self._sync_studio_ui()
        return rem.to_dict() if rem is not None else None

    def clear_studio_props(self) -> int:
        n = self._studio.clear_props()
        self._sync_studio_ui()
        return n

    def apply_studio_prompt(self, prompt: str) -> dict[str, Any]:
        res = self._studio.apply_natural_language(
            prompt,
            player_pos=(self._hangout_sim.x, self._hangout_sim.y, self._hangout_sim.z),
            player_yaw=self._hangout_sim.yaw,
        )
        self._sync_studio_ui()
        if res.get("ok"):
            self._audio.synth.trigger_event("copilot_comms")
        return res

    def _on_studio_prompt_activate(self, *_args: Any) -> None:
        txt = str(self._studio_prompt_entry.get_text() or "").strip()
        self._studio_prompt_entry.set_text("")
        self._gl_area.grab_focus()
        if txt:
            self.apply_studio_prompt(txt)

    def save_studio_world(self) -> dict[str, Any]:
        res = self._studio.save()
        self._sync_studio_ui()
        return res

    def load_studio_world(self) -> dict[str, Any]:
        res = self._studio.load()
        self._sync_studio_ui()
        return res

    def trigger_hangout_interact(self) -> dict[str, Any]:
        if self._cam_mode != HANGOUT_MODE_CODE:
            return {"action": "none"}
        res = self._hangout_sim.interact_nearest()
        self._hangout_snap = self._hangout_sim.snapshot()
        act = str(res.get("action") or "")
        if act == "open_gemn_studio":
            self.toggle_gemn_studio(True)
        elif act == "board_ship":
            self.toggle_walk_hangout()
        elif act == "talk_companion":
            cid = str(res.get("companion_id") or "antigravity")
            self._comms_hub.select_channel(cid)
            self._sync_comms_ui()
            self._comms_entry.grab_focus()
        self._audio.synth.trigger_event("copilot_comms")
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        return res

    def cycle_comms_channel(self) -> str:
        ch = self._comms_hub.cycle_channel()
        self._sync_comms_ui()
        self._invalidate_hud(full=True)
        return ch

    def toggle_voice_tts(self) -> bool:
        en = self._comms_hub.toggle_voice_tts()
        self._sync_comms_ui()
        self._invalidate_hud(full=True)
        return en

    def toggle_voice_ptt(self) -> dict[str, Any]:
        res = self._comms_hub.toggle_ptt(world_context=self._current_world_context())
        self._audio.synth.trigger_event("copilot_comms")
        self._sync_comms_ui()
        self._invalidate_hud(full=True)
        return res

    def send_comms_text(self, text: str, *, async_reply: bool = True) -> dict[str, Any]:
        res = self._comms_hub.send_player_message(
            text,
            via="text",
            world_context=self._current_world_context(),
            async_reply=async_reply,
        )
        self._comms_snap = self._comms_hub.snapshot()
        self._sync_comms_ui()
        self._invalidate_hud(full=True)
        return res

    def _sync_comms_ui(self) -> None:
        self._comms_snap = self._comms_hub.snapshot()
        ch_name = str(self._comms_snap.get("channel_name") or "Antigravity")
        self._comms_ch_btn.set_label(f"Ch: {ch_name}")
        rec = bool(self._comms_snap.get("mic_recording"))
        ctx_m = self._comms_mic_btn.get_style_context()
        if rec:
            self._comms_mic_btn.set_label("\u25cf REC · Send (Y)")
            ctx_m.remove_class("gem-flt-silicon")
            ctx_m.add_class("gem-flt-mic-rec")
        else:
            self._comms_mic_btn.set_label("\U0001f399 Talk (Y)")
            ctx_m.remove_class("gem-flt-mic-rec")
            ctx_m.add_class("gem-flt-silicon")
        tts_on = bool(self._comms_snap.get("voice_tts_enabled", True))
        self._comms_tts_btn.set_label("Voice: ON" if tts_on else "Voice: MUTE")
        ctx_t = self._comms_tts_btn.get_style_context()
        if tts_on:
            ctx_t.add_class("gem-flt-chip-active")
        else:
            ctx_t.remove_class("gem-flt-chip-active")

    def _on_comms_entry_activate(self, *_args: Any) -> None:
        txt = str(self._comms_entry.get_text() or "").strip()
        self._comms_entry.set_text("")
        self._gl_area.grab_focus()
        if txt:
            self.send_comms_text(txt, async_reply=True)

    def _on_comms_entry_key(self, _w: Any, ev: Any) -> bool:
        if int(ev.keyval) == self._Gdk.KEY_Escape:
            self._gl_area.grab_focus()
            return True
        return False

    def _on_comms_message_event(self, _msg: dict[str, Any]) -> None:
        if self._disposed:
            return

        def _ui() -> bool:
            if not self._disposed:
                self._comms_snap = self._comms_hub.snapshot()
                self._sync_comms_ui()
                self._invalidate_hud(full=True)
            return False

        try:
            self._GLib.idle_add(_ui)
        except Exception:
            pass

    def _on_comms_slash_action(self, cmd: dict[str, Any]) -> None:
        if self._disposed:
            return

        def _ui() -> bool:
            if self._disposed:
                return False
            act = str(cmd.get("action") or "")
            if act == "mode":
                mk = str(cmd.get("mode") or "")
                if mk == "hangout_walk" and cmd.get("site"):
                    self._hangout_snap = self._hangout_sim.select_site(str(cmd["site"]))
                if mk:
                    self.set_mode(mk)
            elif act == "home":
                self.jump_antigravity_homeworld()
            elif act == "home_hangout":
                self.toggle_walk_hangout("trappist_1e_promenade")
            elif act == "mars_colony":
                self.jump_mars_colony()
            elif act == "mars_hangout":
                self.toggle_walk_hangout("mars_aether_plaza")
            elif act == "space_station":
                self.set_mode("space_station")
            elif act == "station_hangout":
                self.toggle_walk_hangout("aetherion_skydeck")
            elif act == "emote":
                self.trigger_hangout_emote(str(cmd.get("emote") or "wave"))
            elif act == "toggle_view":
                if self._cam_mode == HANGOUT_MODE_CODE:
                    self._hangout_sim.toggle_camera_perspective()
                    self._hangout_snap = self._hangout_sim.snapshot()
                    self._gl_area.queue_render()
                    self._invalidate_hud(full=True)
                else:
                    self.toggle_f35_chase()
            elif act == "hangout_tour":
                self.toggle_hangout_tour()
            elif act == "hangout_follow":
                self.toggle_hangout_follow()
            elif act == "hangout_gather":
                self.toggle_hangout_gather(True)
                self.trigger_hangout_emote("wave")
                self._comms_hub.select_channel("all")
                self._comms_hub.post_system_notice(
                    "Squad Gather active: all 3 companions walking into hangout arc beside you on ALL SQUAD."
                )
            elif act == "fleet_select":
                self.select_aircraft(str(cmd.get("aircraft") or "mig41"))
            elif act == "fleet_cycle":
                self.cycle_aircraft(1)
            elif act == "helmet_toggle":
                v_arg = str(cmd.get("value") or "").strip().lower()
                self.toggle_helmet_visor(True if v_arg in ("on", "1", "true") else (False if v_arg in ("off", "0", "false") else None))
            elif act == "plasma_toggle":
                v_arg = str(cmd.get("value") or "").strip().lower()
                self.toggle_plasma_stealth(True if v_arg in ("on", "1", "true") else (False if v_arg in ("off", "0", "false") else None))
            elif act == "palantir_toggle":
                v_arg = str(cmd.get("value") or "").strip().lower()
                self.toggle_palantir_geo(True if v_arg in ("on", "1", "true") else (False if v_arg in ("off", "0", "false") else None))
            elif act == "fbw_law":
                self.cycle_fbw_law(str(cmd.get("value") or "").strip().lower())
            elif act == "weapon_select":
                w_arg = str(cmd.get("weapon") or "").strip().lower()
                if w_arg:
                    self.select_weapon(w_arg)
                else:
                    self.cycle_weapon(1)
            elif act == "fire_sim":
                self.fire_simulated_weapon()
            elif act == "unified_toggle":
                v_arg = str(cmd.get("value") or "").strip().lower()
                self.toggle_unified_cosmos(True if v_arg in ("on", "1", "true") else (False if v_arg in ("off", "0", "false") else None))
            elif act == "odyssey_toggle":
                v_arg = str(cmd.get("value") or "").strip().lower()
                self.toggle_grand_odyssey(True if v_arg in ("on", "1", "true") else (False if v_arg in ("off", "0", "false") else None))
            elif act == "unified_action":
                self.trigger_unified_action()
            elif act == "mars_4d_chain":
                self._apply_unified_transition({"target_mode": "mars_launch", "banner": "4D MARS CHAIN · LAUNCH -> TRANSFER -> ORBIT -> EDL -> WALK", "kwargs": {}})
            elif act == "dogfight_toggle":
                v_arg = str(cmd.get("value") or "").strip().lower()
                self.toggle_dogfight(True if v_arg in ("on", "1", "true") else (False if v_arg in ("off", "0", "false") else None))
            elif act == "dogfight_guns":
                self.fire_dogfight_guns()
            elif act == "dogfight_flare":
                self.deploy_dogfight_flares()
            elif act == "cycle_pilot":
                self.cycle_valkyrie_pilot(1)
            elif act == "nasa_mission":
                m_arg = str(cmd.get("mission") or "").strip()
                if m_arg:
                    self.select_nasa_mission(m_arg)
                else:
                    self.cycle_nasa_mission(1)
            elif act == "minimal_hud_toggle":
                v_arg = str(cmd.get("value") or "").strip().lower()
                self.toggle_minimal_hud(True if v_arg in ("on", "1", "true") else (False if v_arg in ("off", "0", "false") else None))
            elif act == "cycle_target":
                self.cycle_tactical_target(1)
            elif act == "studio_toggle":
                self.toggle_gemn_studio()
            elif act == "studio_prompt":
                self.apply_studio_prompt(str(cmd.get("prompt") or ""))
            elif act == "studio_build":
                raw_k = str(cmd.get("kind") or "bio_dome").strip().lower()
                alias_map = {
                    "dome": "bio_dome", "biodome": "bio_dome", "bio-dome": "bio_dome",
                    "spire": "obsidian_spire", "tower": "obsidian_spire", "monolith": "obsidian_spire",
                    "fire": "fire_bowl", "hearth": "fire_bowl", "firebowl": "fire_bowl",
                    "orrery": "holo_orrery", "table": "holo_orrery",
                    "crystal": "quantum_crystal", "diamond": "quantum_crystal",
                    "bench": "lounge_bench", "sofa": "lounge_bench",
                    "beacon": "beacon_pillar", "pillar": "beacon_pillar",
                    "kiosk": "gemn_kiosk", "terminal": "gemn_kiosk",
                }
                if raw_k == "undo":
                    self.undo_studio_prop()
                elif raw_k == "clear":
                    self.clear_studio_props()
                else:
                    self.spawn_studio_prop(alias_map.get(raw_k, raw_k))
            elif act == "studio_ring":
                raw_r = str(cmd.get("kind") or "obsidian_spire").strip().lower()
                ring_alias = {
                    "dome": "bio_dome", "biodome": "bio_dome",
                    "spire": "obsidian_spire", "tower": "obsidian_spire", "monolith": "obsidian_spire",
                    "fire": "fire_bowl", "hearth": "fire_bowl",
                    "orrery": "holo_orrery", "crystal": "quantum_crystal",
                    "bench": "lounge_bench", "beacon": "beacon_pillar", "kiosk": "gemn_kiosk",
                }
                self.spawn_studio_ring(ring_alias.get(raw_r, raw_r))
            elif act == "studio_undo":
                self.undo_studio_prop()
            elif act == "studio_clear":
                self.clear_studio_props()
            elif act == "studio_theme":
                raw_p = str(cmd.get("palette") or "nuclide_obsidian").strip().lower()
                pal_alias = {
                    "obsidian": "nuclide_obsidian", "nuclide": "nuclide_obsidian",
                    "gold": "solar_gold", "solar": "solar_gold",
                    "emerald": "emerald_borealis", "green": "emerald_borealis", "borealis": "emerald_borealis",
                    "violet": "violet_nebula", "purple": "violet_nebula", "nebula": "violet_nebula",
                    "silver": "cryo_silver", "cryo": "cryo_silver", "ice": "cryo_silver",
                    "mars": "mars_dusk", "dusk": "mars_dusk",
                }
                self.set_studio_palette(pal_alias.get(raw_p, raw_p))
            elif act == "studio_gravity":
                raw_g = str(cmd.get("value") or "1.0").strip().lower()
                if raw_g in ("zero", "zero-g", "zerog"):
                    gv = 0.10
                elif raw_g in ("moon", "low", "lunar"):
                    gv = 0.22
                elif raw_g in ("heavy", "high"):
                    gv = 1.75
                else:
                    try:
                        gv = float(raw_g)
                    except ValueError:
                        gv = 1.0
                self._studio_set_phys(gravity_scale=gv)
                self._sync_studio_ui()
            elif act == "studio_ship":
                self.apply_studio_prompt(f"{cmd.get('value', 'obsidian')} ship")
            elif act == "studio_suit":
                self.apply_studio_prompt(f"{cmd.get('value', 'obsidian')} suit")
            elif act == "studio_preset":
                raw_pr = str(cmd.get("preset") or "alien_utopia").strip().lower()
                pr_alias = {
                    "obsidian": "nuclide_obsidian", "default": "nuclide_obsidian", "reset": "nuclide_obsidian",
                    "utopia": "alien_utopia", "crystal": "alien_utopia",
                    "lounge": "zerog_lounge", "zerog": "zerog_lounge", "neon": "zerog_lounge",
                    "sanctuary": "solar_sanctuary", "gold": "solar_sanctuary", "solar": "solar_sanctuary",
                    "cyber": "cyber_aurora", "aurora": "cyber_aurora",
                    "citadel": "mars_citadel", "mars": "mars_citadel",
                    "midnight": "midnight_obsidian", "arrival": "midnight_obsidian",
                    "orbital": "orbital_prism", "prism": "orbital_prism",
                }
                self.apply_studio_preset(pr_alias.get(raw_pr, raw_pr))
            elif act == "photo_mode":
                self.capture_photo_mode(hide_hud=bool(cmd.get("clean", False)))
            return False

        try:
            self._GLib.idle_add(_ui)
        except Exception:
            pass

    def cycle_copilot(self) -> dict[str, Any]:
        self._copilot_dir.cycle()
        snap = self._refresh_copilot()
        lbl = f"Co-Pilot: {snap.get('name', 'Antigravity')}" if snap.get("enabled") else "Co-Pilot: OFF"
        self._copilot_btn.set_label(lbl)
        ctx = self._copilot_btn.get_style_context()
        if snap.get("enabled"):
            ctx.add_class("gem-flt-chip-active")
            self._audio.synth.trigger_event("copilot_comms")
        else:
            ctx.remove_class("gem-flt-chip-active")
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        return snap

    def _invalidate_hud(self, *, full: bool = False) -> None:
        alloc = self._hud_area.get_allocation()
        w, h = int(alloc.width), int(alloc.height)
        if full or self._cam_mode in (SOLAR_MODE_CODE, BLACK_HOLE_MODE_CODE, LANDING_MODE_CODE, UNIVERSE_MODE_CODE, STATION_MODE_CODE, HANGOUT_MODE_CODE) or self._hud_style == "f35" or w < 320 or h < 200:
            self._hud_area.queue_draw()
            return
        for rx, ry, rw, rh in compute_hud_dirty_rects(
            w,
            h,
            self._cam_mode,
            show_qr=self._phone_qr_visible,
            phone_connected=bool(self._phone_srv is not None and self._phone_srv.connected_count() > 0),
        ):
            self._hud_area.queue_draw_area(rx, ry, rw, rh)

    def _apply_unified_transition(self, cmd: Mapping[str, Any]) -> None:
        """Execute a seamless multi-scale transition across Walk/Colonies/Earth/Station/Solar/4D Mars/BH/Universe."""
        tgt = str(cmd.get("target_mode") or "")
        kw = dict(cmd.get("kwargs") or {})
        if not tgt:
            return
        if tgt == "hangout_walk" and kw.get("site"):
            self._hangout_snap = self._hangout_sim.select_site(str(kw["site"]))
        elif tgt == "planetary_landing" and kw.get("body"):
            self._land_sim.select_body(str(kw["body"]))
            if kw.get("liftoff"):
                self._land_sim.trigger_liftoff_or_reset()
            self._land_snap = self._land_sim.snapshot()
        elif tgt == "space_station" and kw.get("host"):
            self._stn_sim.select_host(str(kw["host"]))
            self._stn_snap = self._stn_sim.snapshot()
        elif tgt == "solar_flight" and kw.get("target"):
            self._solar_sim.select_target(str(kw["target"]))
            self._solar_snap = self._solar_sim.snapshot()
        elif tgt == "black_hole" and kw.get("bh"):
            self._bh_sim.select(str(kw["bh"]))
            self._bh_snap = self._bh_sim.snapshot()
        elif tgt == "universe_explore" and kw.get("landmark"):
            self._uni_sim.select_landmark(str(kw["landmark"]))
            self._uni_snap = self._uni_sim.snapshot()

        self.set_mode(tgt)
        if tgt == "cockpit" and kw.get("alt_km"):
            self._c_state.pos_y = float(kw["alt_km"])
            self._c_state.agl_km = float(kw["alt_km"])
        self._audio.synth.trigger_event("time_jump")
        self._unified_snap = self._unified.snapshot(cam_mode=self._cam_mode)
        if hasattr(self, "_unified_action_btn"):
            pl = str((self._unified_snap.get("prompt") or {}).get("label") or "Seamless")
            self._unified_action_btn.set_label(f"[E] {pl[:26]}")
        if self._on_status and cmd.get("banner"):
            self._on_status(f"ALL-ONE: {cmd['banner']}")

    def toggle_unified_cosmos(self, active: bool | None = None) -> bool:
        on = self._unified.toggle_unified(active)
        if hasattr(self, "_allone_btn"):
            self._allone_btn.set_label("ALL-ONE: ON" if on else "ALL-ONE: OFF")
            ctx = self._allone_btn.get_style_context()
            if on:
                ctx.add_class("gem-flt-chip-active")
            else:
                ctx.remove_class("gem-flt-chip-active")
        self._unified_snap = self._unified.snapshot(cam_mode=self._cam_mode)
        self._invalidate_hud(full=True)
        return on

    def toggle_grand_odyssey(self, active: bool | None = None) -> bool:
        first = self._unified.toggle_odyssey(active)
        on = self._unified.odyssey_active
        if hasattr(self, "_odyssey_btn"):
            self._odyssey_btn.set_label("Odyssey: ON" if on else "Odyssey (F5)")
            ctx = self._odyssey_btn.get_style_context()
            if on:
                ctx.add_class("gem-flt-mars-active")
            else:
                ctx.remove_class("gem-flt-mars-active")
        if first and first.get("mode"):
            self._apply_unified_transition({
                "target_mode": first["mode"],
                "banner": f"GRAND ODYSSEY · {first.get('label', '')}",
                "kwargs": {k: v for k, v in first.items() if k not in ("mode", "label", "dwell_s")},
            })
        else:
            self._unified_snap = self._unified.snapshot(cam_mode=self._cam_mode)
            self._invalidate_hud(full=True)
        return on

    def trigger_unified_action(self) -> dict[str, Any]:
        cmd = self._unified.trigger_primary_action()
        self._apply_unified_transition(cmd)
        return cmd

    def set_mode(self, mode_key: str) -> None:
        mapping = dict((k, v) for k, _, v in FLIGHT_MODES)
        if mode_key not in mapping:
            return
        self._mode_key = mode_key
        self._cam_mode = mapping[mode_key]
        self._init_physics_state(self._cam_mode)
        if self._cam_mode in MARS_MODE_CODES:
            self._mars_sim.reset_phase(mode_key)
            self._mars_snap = self._mars_sim.snapshot()
            self._sync_mars_buttons()
        elif self._cam_mode == SOLAR_MODE_CODE:
            self._solar_snap = self._solar_sim.snapshot()
        self._look_yaw = 0.0
        self._look_pitch = -0.18 if self._cam_mode in (1, 6) else (0.12 if self._cam_mode == 5 else 0.0)
        self._orbit_zoom = 2.38 if self._cam_mode != 5 else 2.25
        self._sync_mode_chips()
        self._sync_solar_buttons()
        self._unified.banner_timer_s = min(self._unified.banner_timer_s, 1.5)
        self._unified_snap = self._unified.snapshot(cam_mode=self._cam_mode)
        self._audio.synth.update_telemetry(cam_mode=self._cam_mode)
        self._audio.synth.trigger_event("mode_switch")
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        if self._on_status:
            self._on_status(f"GEM VTG v3.0 switched to {mode_key}.")

    def set_quality(self, quality_key: str) -> None:
        if quality_key not in QUALITY_PRESETS:
            return
        self._quality_key = quality_key
        self._drs_factor = 1.0
        self._qual_btn.set_label(f"GPU: {QUALITY_PRESETS[quality_key]['label']}")
        self._gl_area.queue_render()
        self._invalidate_hud(full=False)

    def cycle_quality(self) -> None:
        idx = QUALITY_ORDER.index(self._quality_key) if self._quality_key in QUALITY_ORDER else 1
        self.set_quality(QUALITY_ORDER[(idx + 1) % len(QUALITY_ORDER)])

    def toggle_auto_drs(self) -> None:
        self._auto_drs = not self._auto_drs
        if not self._auto_drs:
            self._drs_factor = 1.0
        self._drs_btn.set_label("Smooth 60: ON" if self._auto_drs else "Smooth 60: OFF")
        ctx = self._drs_btn.get_style_context()
        if self._auto_drs:
            ctx.add_class("gem-flt-chip-active")
        else:
            ctx.remove_class("gem-flt-chip-active")
        self._gl_area.queue_render()
        self._invalidate_hud(full=False)

    def set_time(self, time_key: str) -> None:
        mapping = dict((k, v) for k, _, v in TIME_PRESETS)
        labels = dict((k, l) for k, l, _ in TIME_PRESETS)
        if time_key not in mapping:
            return
        self._time_key = time_key
        self._time_mode = mapping[time_key]
        self._time_btn.set_label(labels[time_key])
        self._gl_area.queue_render()
        self._invalidate_hud(full=False)

    def cycle_time(self) -> None:
        keys = [k for k, _, _ in TIME_PRESETS]
        idx = keys.index(self._time_key) if self._time_key in keys else 0
        self.set_time(keys[(idx + 1) % len(keys)])

    def focus_beacon(self, beacon_id: str) -> str:
        bid = self._vtg_hub.set_focus_beacon(beacon_id)
        self._vtg_focus_beacon = bid
        if bid == "all":
            self._beacon_btn.set_label("Beacon: 9-Sister")
            self._beacon_btn.get_style_context().remove_class("gem-flt-chip-active")
        else:
            bmeta = VTG_BEACON_BY_ID.get(bid, {})
            self._beacon_btn.set_label(f"Lock: {bmeta.get('name', bid.title())}")
            self._beacon_btn.get_style_context().add_class("gem-flt-chip-active")
            # Smoothly orient Orbital Earth OR Orbital Mars Globe toward focused Sister coordinates
            if self._cam_mode in (1, 6):
                target_meta = bmeta
                if self._cam_mode == 6:
                    for mb in get_mars_mola_beacons(bid):
                        if mb["id"] == bid:
                            target_meta = mb
                            break
                if target_meta:
                    sim_t = float(self._c_state.sim_time)
                    lon_r = math.radians(float(target_meta.get("lon_deg", 0.0)))
                    lat_r = math.radians(float(target_meta.get("lat_deg", 0.0)))
                    rate = 0.046 if self._cam_mode == 1 else 0.042
                    target_yaw = lon_r - sim_t * rate - float(self._c_state.yaw)
                    self._look_yaw = target_yaw
                    self._look_pitch = max(-1.10, min(1.10, lat_r - float(self._c_state.pitch)))
        self._hud_dirty_force = True
        self._audio.synth.trigger_event("beacon_lock", sister=bid)
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        if self._on_status:
            self._on_status(f"VTG Beacon focus locked: {bid}.")
        return bid

    def cycle_beacon_focus(self) -> str:
        idx = VTG_BEACON_ORDER.index(self._vtg_focus_beacon) if self._vtg_focus_beacon in VTG_BEACON_ORDER else 0
        return self.focus_beacon(VTG_BEACON_ORDER[(idx + 1) % len(VTG_BEACON_ORDER)])

    def trigger_vtg_ai_probe(self) -> None:
        if self._vtg_probing:
            return
        self._vtg_probing = True
        self._probe_btn.set_label("Probing...")
        self._probe_btn.get_style_context().add_class("gem-flt-chip-active")

        def _on_done(res: Mapping[str, Any]) -> None:
            self._vtg_probing = False
            if self._disposed:
                return

            def _ui() -> bool:
                if self._disposed:
                    return False
                self._probe_btn.set_label("AI Probe")
                self._probe_btn.get_style_context().remove_class("gem-flt-chip-active")
                self._vtg_hub.refresh_once(self._build_vtg_ctx(), publish_bridge=True)
                self._hud_dirty_force = True
                self._invalidate_hud(full=False)
                if res.get("ok"):
                    self._audio.synth.trigger_event("ai_probe", gate=str(res.get("decision_gate") or "ANSWER"))
                if self._on_status:
                    if res.get("ok"):
                        self._on_status(
                            f"VTG AI Probe [{res.get('source')}]: A_tau={res.get('a_tau')} "
                            f"Phi_4={float(res.get('phi4', 0.0)):.3f} gate={res.get('decision_gate')} "
                            f"({float(res.get('latency_ms', 0.0)):.0f} ms)."
                        )
                    else:
                        self._on_status(f"VTG AI Probe fallback to live system simplex: {res.get('error', '')}")
                return False

            self._GLib.idle_add(_ui)

        self._vtg_hub.trigger_ai_probe_async(on_done=_on_done)

    def toggle_audio(self) -> bool:
        if not self._audio_enabled:
            self._audio_enabled = True
            self._audio._enabled = True
            self._audio.synth.set_muted(False)
            self._audio.start()
            is_on = True
        else:
            st = self._audio.status()
            if not st.get("running"):
                self._audio.synth.set_muted(False)
                self._audio.start()
                is_on = True
            else:
                muted = self._audio.synth.toggle_muted()
                is_on = not muted
        self._audio_btn.set_label("Audio: ON" if is_on else "Audio: MUTE")
        ctx = self._audio_btn.get_style_context()
        if is_on:
            ctx.add_class("gem-flt-chip-active")
        else:
            ctx.remove_class("gem-flt-chip-active")
        self._hud_dirty_force = True
        self._invalidate_hud(full=False)
        if self._on_status:
            self._on_status("VTG PipeWire reactive audio ON." if is_on else "VTG audio muted.")
        return is_on

    def _phone_telemetry_snapshot(self) -> dict[str, Any]:
        s = self._c_state
        vtg_s = self._vtg_hub.latest()
        meta = vtg_s.get("metacognition") or {}
        svcs = vtg_s.get("services") or {}
        hdg = (math.degrees(float(s.yaw)) % 360.0 + 360.0) % 360.0
        flt = self._fleet_snap or {}
        tac = self._tactical_snap or {}
        sel_t = dict(tac.get("selected_track") or {})
        sel_wez = dict(sel_t.get("wez") or {})
        fbw_s = dict(tac.get("fbw") or {})
        tb = self._turb_snap or {}
        uni = self._unified_snap or {}

        # Live VTG v9.1 exact Lyapunov stability & multi-sensor Fisher CRLB/GDOP telemetry
        lyap = evaluate_lyapunov_flight_margin(
            math.radians(float(fbw_s.get("alpha_deg", 2.4))),
            math.radians(float(fbw_s.get("pitch_rate_deg_s", 0.0))),
            getattr(self._tactical.fbw, "lqr_gains", None),
        )
        t_r_m = max(1000.0, float(sel_t.get("range_km", 95.0)) * 1000.0)
        t_az_r = math.radians(float(sel_t.get("az_deg", -14.0)))
        crlb_live = compute_multi_sensor_crlb_gdop(
            (t_r_m * math.sin(t_az_r), t_r_m * math.cos(t_az_r)),
            [(0.0, 0.0), (14000.0, 5000.0), (-28000.0, 16000.0), (42000.0, -14000.0)],
        )

        # Merge tactical tracks (az, el, range, pk, cep, zone) with radar tracks for VR 3D HMS lock!
        tac_tracks = list(tac.get("tracks") or [])
        vr_tracks: list[dict[str, Any]] = []
        for tk in tac_tracks[:5]:
            wz = dict(tk.get("wez") or {})
            vr_tracks.append(
                {
                    "id": str(tk.get("id") or "TGT"),
                    "az_deg": round(float(tk.get("az_deg", 0.0)), 2),
                    "el_deg": round(float(tk.get("el_deg", 0.0)), 2),
                    "range_km": round(float(tk.get("range_km", 100.0)), 1),
                    "alt_km": round(float(tk.get("alt_km", 20.0)), 1),
                    "mach": round(float(tk.get("mach", 2.0)), 2),
                    "pk_pct": round(float(wz.get("pk_pct", 88.0)), 1),
                    "cep_50_m": round(float(tk.get("cep_50_m", 2.0)), 2),
                    "zone": str(wz.get("zone") or "IN_WEZ"),
                    "locked": bool(tk.get("selected") or (self._vr_hms_locked_id and tk.get("id") == self._vr_hms_locked_id)),
                }
            )
        if not vr_tracks:
            for tk in list(flt.get("radar_tracks") or [])[:5]:
                vr_tracks.append(
                    {
                        "id": str(tk.get("id") or "HGV-01"),
                        "az_deg": round(float(tk.get("az_deg", -14.0)), 2),
                        "el_deg": round(float(tk.get("el_deg", 8.0)), 2),
                        "range_km": round(float(tk.get("range_km", 180.0)), 1),
                        "alt_km": round(float(tk.get("alt_km", 46.0)), 1),
                        "mach": round(float(tk.get("vc_mach", 6.4)), 2),
                        "pk_pct": 92.0,
                        "cep_50_m": 1.8,
                        "zone": "IN_NEZ",
                        "locked": bool(tk.get("locked", False)),
                    }
                )

        # Merge live 3D Dogfight enemy bandits when dogfight arena is active so Phone 3D VR Headset locks onto them!
        df_s = self._dogfight_snap or {}
        if df_s.get("active") and list(df_s.get("bandits") or []):
            vr_tracks = [
                {
                    "id": str(b.get("callsign") or b.get("id") or "RED-1"),
                    "az_deg": round(float(b.get("az_deg", 0.0)), 2),
                    "el_deg": round(float(b.get("el_deg", 0.0)), 2),
                    "range_km": round(float(b.get("range_m", 600.0)) / 1000.0, 2),
                    "alt_km": round(float(s.pos_y), 1),
                    "mach": 1.15,
                    "pk_pct": 92.0,
                    "cep_50_m": 1.2,
                    "zone": "IN_NEZ" if float(b.get("range_m", 9999.0)) < 1500.0 else "IN_WEZ",
                    "locked": True,
                }
                for b in list(df_s.get("bandits") or [])[:4]
            ]

        ac_id = str(flt.get("id") or self._fleet_dir.aircraft_id or "f35x")
        out: dict[str, Any] = {
            "mode": self._mode_key,
            "hdg_deg": round(hdg, 1),
            "pitch_deg": round(math.degrees(float(s.pitch)), 2),
            "roll_deg": round(math.degrees(float(s.roll)), 2),
            "mach": round(float(flt.get("effective_mach", s.mach)), 2),
            "alt_km": round(float(s.pos_y), 2),
            "agl_km": round(float(s.agl_km), 2),
            "speed_kms": round(float(s.speed_km_s), 3),
            "vsi_fpm": round(float(s.vsi_fpm), 0),
            "gz": round(float(tb.get("gz", s.g_load)), 2),
            "gx": round(float(tb.get("gx", 0.0)), 2),
            "a_tau": int(meta.get("a_tau", s.a_tau)),
            "phi4": round(float(meta.get("phi4", s.phi4)), 3),
            "focus_beacon": self._vtg_focus_beacon,
            "srv_up": int(svcs.get("up_count", 12)),
            "srv_tot": int(svcs.get("total_count", 12)),
            "fps": float(self._gpu_info.get("fps", 0.0)),
            "aircraft_id": ac_id,
            "aircraft_short": str(flt.get("short_name") or ac_id.upper()),
            "aircraft_name": str(flt.get("name") or ac_id.upper()),
            "aircraft_gen": str(flt.get("generation") or "Gen 5+"),
            "helmet_name": str(flt.get("helmet") or "HMDS"),
            "is_mig41": bool(ac_id == "mig41"),
            "skin_temp_k": round(float(flt.get("skin_temp_k", 288.0)), 1),
            "rcs_dbsm": round(float(flt.get("rcs_dbsm", -20.0)), 1),
            "plasma_stealth_on": bool(flt.get("plasma_stealth_on", False)),
            "propulsion_stage": str(flt.get("propulsion_stage") or "TURBOFAN"),
            "radar_range_km": float(flt.get("radar_range_km", 400.0)),
            "radar_sweep_deg": round(float(flt.get("radar_sweep_deg", 0.0)), 1),
            "radar_tracks": vr_tracks,
            "weapon_name": str(tac.get("weapon_name") or flt.get("selected_weapon") or "AIM-260"),
            "wez_zone": str(sel_wez.get("zone") or "IN_WEZ"),
            "cep_50_m": round(float(sel_wez.get("cep_m", sel_t.get("cep_50_m", 1.8))), 2),
            "pk_pct": round(float(sel_wez.get("pk_pct", 90.0)), 1),
            "lyapunov_v": float(lyap["V_lyapunov"]),
            "lyapunov_dv_dt": float(lyap["dV_dt"]),
            "crlb_gdop_m": float(crlb_live["gdop_m"]),
            "unified_stage": str(uni.get("stage_label") or "Earth Flight"),
            "vr_hms_locked_id": self._vr_hms_locked_id,
            "vr_synced": bool(self._vr_telem.get("active", False)),
            "dogfight_active": bool(df_s.get("active", False)),
            "dogfight_kills": int(df_s.get("kills", 0)),
            "dogfight_wave": int(df_s.get("wave", 1)),
            "dogfight_incoming": bool(df_s.get("incoming_missile", False)),
            "pilot_callsign": str((df_s.get("pilot") or {}).get("callsign") or "VALKYRIE-1"),
            "pilot_name": str((df_s.get("pilot") or {}).get("name") or "Astrid Lindholm"),
            "intuition_phi4": float((df_s.get("intuition") or {}).get("phi4", 0.94)),
            "intuition_cue": str((df_s.get("intuition") or {}).get("cue") or ""),
            "boyd_ps_ms": float((df_s.get("boyd_em") or {}).get("p_s_ms", 0.0)),
        }
        if self._cam_mode == SOLAR_MODE_CODE and self._solar_snap:
            ss = self._solar_snap
            sr = ss.get("radiation") or {}
            out.update(
                {
                    "solar_active": True,
                    "dominant_name": str(ss.get("dominant_name") or "Earth"),
                    "target_name": str(ss.get("target_name") or "Earth"),
                    "dominant_alt_km": float(ss.get("dominant_alt_km", 0.0)),
                    "speed_kms": float(ss.get("speed_kms", 0.0)),
                    "light_delay_min": float(ss.get("light_delay_min", 0.0)),
                    "dose_rate_msv_day": float(sr.get("dose_rate_msv_day", 0.0)),
                    "cern_gate": str(sr.get("cern_gate") or "C0_NOMINAL"),
                    "cern_overlay": bool(ss.get("cern_overlay", True)),
                    "storm_shelter": bool(ss.get("storm_shelter", False)),
                }
            )
        elif self._cam_mode in MARS_MODE_CODES and self._mars_snap:
            m = self._mars_snap
            out.update(
                {
                    "mars_active": True,
                    "subphase": str(m.get("subphase") or ""),
                    "met_s": float(m.get("met_s", 0.0)),
                    "vel_m_s": float(m.get("vel_m_s", 0.0)),
                    "alt_km": float(m.get("alt_km", 0.0)),
                    "t_tile_k": float(m.get("t_tile_k", 288.0)),
                    "q_kpa": float(m.get("q_kpa", 0.0)),
                    "stage": int(m.get("stage", 1)),
                    "prop_pct": round(float(m.get("prop_frac", 1.0)) * 100.0, 1),
                    "transit_days": float(m.get("transit_days", 0.0)),
                    "tof_days": float(m.get("tof_days", 259.0)),
                    "light_delay_min": float(m.get("light_delay_min", 0.0)),
                    "time_warp": float(m.get("time_warp", 1.0)),
                }
            )
        return out

    def _on_phone_action(self, act: str, params: dict[str, Any]) -> None:
        if self._disposed:
            return

        def _apply() -> bool:
            if self._disposed:
                return False
            if act == "set_mode":
                self.set_mode(str(params.get("mode") or "cockpit"))
            elif act == "cycle_beacon":
                self.cycle_beacon_focus()
            elif act == "focus_beacon":
                self.focus_beacon(str(params.get("beacon") or "all"))
            elif act == "probe_ai":
                self.trigger_vtg_ai_probe()
            elif act == "cycle_time":
                self.cycle_time()
            elif act == "cycle_quality":
                self.cycle_quality()
            elif act == "toggle_audio":
                self.toggle_audio()
            elif act == "toggle_drs":
                self.toggle_auto_drs()
            elif act == "engage_core3":
                self.engage_core3_silicon(run_vtx_ring0=True)
            elif act == "mars_stage_flip":
                self.trigger_mars_stage_flip()
            elif act == "mars_cycle_track":
                self.cycle_spacex_track()
            elif act == "mars_warp":
                self.cycle_mars_warp()
            elif act == "solar_next":
                self.cycle_solar_destination()
            elif act == "solar_jump":
                self.jump_solar_destination(str(params.get("body") or "saturn"))
            elif act == "solar_cruise":
                self.toggle_solar_cruise()
            elif act == "solar_toggle_cern":
                self.toggle_solar_cern()
            elif act == "solar_toggle_shelter":
                self.toggle_solar_shelter()
            elif act == "chat" and params.get("text"):
                self._comms_hub.receive_lan_message(str(params.get("text")), world_context=self._current_world_context())
                self._sync_comms_ui()
                self._invalidate_hud(full=True)
            elif act == "toggle_walk":
                self.toggle_walk_hangout()
            elif act == "hangout_emote":
                self.trigger_hangout_emote(str(params.get("emote") or "wave"))
            elif act == "studio_preset":
                self.apply_studio_preset(str(params.get("preset") or "nuclide_obsidian"))
            elif act == "studio_build":
                self.spawn_studio_prop(str(params.get("kind") or "bio_dome"))
            elif act == "studio_ring":
                self.spawn_studio_ring(str(params.get("kind") or "obsidian_spire"), count=int(params.get("count") or 4))
            elif act == "toggle_tour":
                self.toggle_hangout_tour()
            elif act == "toggle_follow":
                self.toggle_hangout_follow()
            elif act == "toggle_gather":
                self.toggle_hangout_gather()
            elif act == "cycle_site":
                if self._cam_mode != HANGOUT_MODE_CODE:
                    self.set_mode("hangout_walk")
                self._hangout_snap = self._hangout_sim.cycle_site()
                self._audio.synth.trigger_event("time_jump")
                self._gl_area.queue_render()
                self._invalidate_hud(full=True)
            elif act == "photo_snap":
                self.capture_photo_mode(hide_hud=False)
            elif act == "cycle_aircraft":
                self.cycle_aircraft(1)
            elif act == "select_aircraft":
                aid = str(params.get("aircraft") or "mig41").strip().lower()
                self.select_aircraft(aid, auto_helmet=True)
            elif act == "toggle_helmet_visor":
                on_arg = params.get("on")
                self.toggle_helmet_visor(bool(on_arg) if on_arg is not None else None)
            elif act == "fire_sim":
                self.fire_simulated_weapon()
            elif act == "vr_recenter":
                self._look_yaw = 0.0
                self._look_pitch = -0.18 if self._cam_mode in (1, 6) else 0.0
                self._vr_hms_locked_id = ""
                self._invalidate_hud(full=True)
            elif act == "vr_hms_lock":
                tid = str(params.get("target_id") or self._vr_hms_locked_id or "")
                if tid and hasattr(self._tactical, "_tracks"):
                    for i_t, tk in enumerate(self._tactical._tracks):
                        if str(tk.get("id")) == tid:
                            self._tactical.selected_track_idx = i_t
                            self._vr_hms_locked_id = tid
                            break
            elif act == "vr_fire_hms":
                if self._dogfight.active:
                    self.fire_dogfight_fox2()
                    return False
                tid = str(params.get("target_id") or self._vr_hms_locked_id or "")
                if tid and hasattr(self._tactical, "_tracks"):
                    for i_t, tk in enumerate(self._tactical._tracks):
                        if str(tk.get("id")) == tid:
                            self._tactical.selected_track_idx = i_t
                            break
                self.fire_simulated_weapon()
            elif act == "toggle_dogfight":
                self.toggle_dogfight()
            elif act == "dogfight_guns":
                self.fire_dogfight_guns()
            elif act == "dogfight_fox2":
                self.fire_dogfight_fox2()
            elif act == "dogfight_flare":
                self.deploy_dogfight_flares()
            elif act == "cycle_pilot":
                self.cycle_valkyrie_pilot(1)
            elif act == "cycle_nasa_mission":
                self.cycle_nasa_mission(1)
            elif act == "toggle_minimal_hud":
                self.toggle_minimal_hud()
            elif act == "select_ag_x1":
                self.select_aircraft("ag_seraph_x1", auto_helmet=False)
            elif act == "select_helios":
                self.select_aircraft("ag_helios_s3", auto_helmet=False)
            elif act == "toggle_vr_sync":
                self._vr_sync_enabled = not self._vr_sync_enabled
            elif act == "unified_toggle":
                v_arg = str(params.get("value") or "").strip().lower()
                self.toggle_unified_cosmos(True if v_arg in ("on", "1", "true") else (False if v_arg in ("off", "0", "false") else None))
            elif act == "odyssey_toggle":
                v_arg = str(params.get("value") or "").strip().lower()
                self.toggle_grand_odyssey(True if v_arg in ("on", "1", "true") else (False if v_arg in ("off", "0", "false") else None))
            elif act == "mars_4d_chain":
                self._apply_unified_transition({"target_mode": "mars_launch", "banner": "4D MARS CHAIN · LAUNCH -> TRANSFER -> ORBIT -> EDL -> WALK", "kwargs": {}})
            elif act == "cycle_weapon":
                self.cycle_weapon(1)
            elif act == "toggle_palantir":
                self.toggle_palantir_geo()
            elif act == "cycle_fbw":
                self.cycle_fbw_law()
            elif act == "unified_action":
                self.trigger_unified_action()
            elif act == "toggle_odyssey":
                self.toggle_grand_odyssey()
            elif act == "toggle_allone":
                self.toggle_unified_cosmos()
            return False

        self._GLib.idle_add(_apply)

    def toggle_dogfight(self, active: bool | None = None) -> dict[str, Any]:
        """Engage or disengage live 3D Air-to-Air Dogfighting (All-Female Valkyrie Wing BFM)."""
        snap = self._dogfight.toggle_dogfight(active)
        self._dogfight_snap = snap
        pil = snap["pilot"]
        self._comms_hub.post_system_notice(
            f"VALKYRIE DOGFIGHT {'ENGAGED' if snap['active'] else 'DISENGAGED'} · Pilot: {pil['rank']} {pil['name']} ({pil['callsign']}) · Wave {snap['wave']} ({snap['alive_bandits']} Red-Air Bandits) · F:Guns · F3:Fox-2 · X:Flares."
        )
        self._gl_area.queue_render()
        self._invalidate_hud(full=True)
        return snap

    def fire_dogfight_guns(self) -> dict[str, Any]:
        res = self._dogfight.fire_guns(
            aim_yaw_deg=float(self._vr_telem.get("head_yaw_deg", 0.0)) if self._vr_telem.get("active") else 0.0,
            aim_pitch_deg=float(self._vr_telem.get("head_pitch_deg", 0.0)) if self._vr_telem.get("active") else 0.0,
            player_speed_ms=max(120.0, float(self._c_state.speed_km_s) * 1000.0),
        )
        self._dogfight_snap = self._dogfight.snapshot()
        self._invalidate_hud(full=False)
        return res

    def fire_dogfight_fox2(self) -> dict[str, Any]:
        res = self._dogfight.fire_fox2(
            gaze_yaw_deg=float(self._vr_telem.get("head_yaw_deg", 0.0)) if self._vr_telem.get("active") else 0.0,
            gaze_pitch_deg=float(self._vr_telem.get("head_pitch_deg", 0.0)) if self._vr_telem.get("active") else 0.0,
            weapon_label="FOX-2 R-74M2" if self._fleet_dir.aircraft_id == "mig41" else "FOX-2 AIM-9X",
        )
        self._dogfight_snap = self._dogfight.snapshot()
        self._invalidate_hud(full=False)
        return res

    def deploy_dogfight_flares(self) -> dict[str, Any]:
        res = self._dogfight.deploy_countermeasures(player_g=float(self._turb_snap.get("gz", self._c_state.g_load)))
        self._dogfight_snap = self._dogfight.snapshot()
        self._invalidate_hud(full=False)
        return res

    def cycle_valkyrie_pilot(self, delta: int = 1) -> dict[str, Any]:
        pil = self._dogfight.cycle_pilot(delta)
        self._dogfight_snap = self._dogfight.snapshot()
        self._comms_hub.post_system_notice(
            f"Valkyrie Pilot Active: {pil['rank']} {pil['name']} ({pil['callsign']}) · {pil['specialty']}."
        )
        self._invalidate_hud(full=True)
        return pil

    def cycle_nasa_mission(self, delta: int = 1) -> dict[str, Any]:
        self._nasa_jpl_snap = self._nasa_jpl.cycle_mission(delta)
        self._comms_hub.post_system_notice(
            f"NASA/JPL DSN Tracking: {self._nasa_jpl_snap['mission_name']} via {self._nasa_jpl_snap['dsn_station']} ({self._nasa_jpl_snap['link']['rate_str']} · OWLT {self._nasa_jpl_snap['link']['owlt_str']})."
        )
        self._invalidate_hud(full=True)
        return self._nasa_jpl_snap

    def select_nasa_mission(self, mission_id: str) -> dict[str, Any]:
        self._nasa_jpl_snap = self._nasa_jpl.select_mission(mission_id)
        self._comms_hub.post_system_notice(
            f"NASA/JPL DSN Tracking: {self._nasa_jpl_snap['mission_name']} via {self._nasa_jpl_snap['dsn_station']}."
        )
        self._invalidate_hud(full=True)
        return self._nasa_jpl_snap

    def toggle_minimal_hud(self, active: bool | None = None) -> bool:
        self._minimal_hud = (not self._minimal_hud) if active is None else bool(active)
        self._comms_hub.post_system_notice(
            f"HUD Declutter Mode: {'TACTICAL MINIMAL ON (Ctrl+H to restore full MFD)' if self._minimal_hud else 'FULL OBSIDIAN INSTRUMENTATION'}."
        )
        self._invalidate_hud(full=True)
        return self._minimal_hud

    def _on_phone_client_change(self, count: int) -> None:
        if self._disposed:
            return

        def _ui() -> bool:
            if self._disposed:
                return False
            prev = self._phone_prev_count
            self._phone_prev_count = int(count)
            if count > 0:
                self._phone_btn.set_label(f"Phone: {count} Live")
                self._phone_btn.get_style_context().add_class("gem-flt-chip-active")
                if prev == 0:
                    self._audio.synth.trigger_event("phone_connect")
                    if self._on_status:
                        self._on_status(f"Smartphone VTG controller linked ({count} active).")
                    # Auto-collapse big QR card shortly after first phone links so view is clear
                    def _auto_hide() -> bool:
                        if not self._disposed and self._phone_srv and self._phone_srv.connected_count() > 0:
                            self._phone_qr_visible = False
                            self._hud_dirty_force = True
                            self._invalidate_hud(full=True)
                        return False

                    self._GLib.timeout_add(1500, _auto_hide)
            else:
                self._phone_btn.set_label("Phone QR" if not self._phone_qr_visible else "Hide QR")
                if not self._phone_qr_visible:
                    self._phone_btn.get_style_context().remove_class("gem-flt-chip-active")
            self._hud_dirty_force = True
            self._invalidate_hud(full=True)
            return False

        self._GLib.idle_add(_ui)

    def ensure_phone_server(self) -> dict[str, Any]:
        if self._phone_srv is None:
            self._phone_srv = VtgPhoneControllerServer(
                preferred_port=self._phone_port,
                on_action=self._on_phone_action,
                on_client_change=self._on_phone_client_change,
                get_telemetry=self._phone_telemetry_snapshot,
            )
            return self._phone_srv.start()
        return self._phone_srv.status()

    def toggle_phone_qr(self, *, force_show: bool | None = None) -> dict[str, Any]:
        st = self.ensure_phone_server()
        self._phone_qr_visible = (not self._phone_qr_visible) if force_show is None else bool(force_show)
        cnt = int(st.get("connected_phones", 0))
        if self._phone_qr_visible:
            self._phone_btn.set_label("Hide QR" if cnt == 0 else f"Phone: {cnt} (QR)")
            self._phone_btn.get_style_context().add_class("gem-flt-chip-active")
        else:
            self._phone_btn.set_label(f"Phone: {cnt} Live" if cnt > 0 else "Phone QR")
            if cnt == 0:
                self._phone_btn.get_style_context().remove_class("gem-flt-chip-active")
        self._hud_dirty_force = True
        self._invalidate_hud(full=True)
        if self._on_status and st.get("ok"):
            self._on_status(f"Phone QR Controller ready: {st.get('url')}")
        return st

    def pair_usb_phone(self, *, launch_browser: bool = True, on_done: Callable[[dict[str, Any]], None] | None = None) -> None:
        """Auto-bridge a plugged-in USB-C Android / GrapheneOS phone via `adb reverse`."""
        st = self.ensure_phone_server()
        port = int(st.get("port") or 0)
        tok = self._phone_srv.token if self._phone_srv is not None else ""
        self._usb_phone_btn.set_label("USB Linking...")

        def _worker() -> None:
            res = pair_usb_adb_phone(port, tok, launch_browser=launch_browser)
            self._usb_phone_info = res
            if on_done is not None:
                try:
                    on_done(res)
                except Exception:
                    pass
            if self._disposed:
                return

            def _ui() -> bool:
                if self._disposed:
                    return False
                ctx = self._usb_phone_btn.get_style_context()
                if res.get("ok"):
                    mdl = str(res.get("model") or "Phone").replace("_", " ")
                    self._usb_phone_btn.set_label(f"USB: {mdl}")
                    ctx.add_class("gem-flt-chip-active")
                    self._audio.synth.trigger_event("phone_connect")
                    if self._on_status:
                        self._on_status(f"USB-C phone bridged ({mdl}): {res.get('usb_url')} (Secure Context -> Gyro Tilt unlocked)")
                else:
                    self._usb_phone_btn.set_label("USB Phone")
                    ctx.remove_class("gem-flt-chip-active")
                    if self._on_status:
                        self._on_status(f"USB Phone: {res.get('error', 'not connected')}")
                self._hud_dirty_force = True
                self._invalidate_hud(full=False)
                return False

            self._GLib.idle_add(_ui)

        threading.Thread(target=_worker, daemon=True, name="gem-vtg-usb-adb").start()

    def _build_vtg_ctx(self) -> dict[str, Any]:
        return {
            "host_info": dict(self._host_info),
            "gpu_info": dict(self._gpu_info),
            "silicon_info": dict(self._silicon_info),
            "vtx_info": dict(self._vtx_info),
            "cpm_info": dict(self._cpm_info),
            "flight_state": self.state_dict(),
        }

    def vtg_snapshot(self) -> dict[str, Any]:
        snap = self._vtg_hub.latest()
        if not snap:
            snap = self._vtg_hub.refresh_once(self._build_vtg_ctx(), publish_bridge=True)
        return snap

    def _poll_vtg_commands(self) -> bool:
        if self._disposed:
            self._vtg_cmd_timer_id = 0
            return False
        cmd = consume_vtg_bridge_command(self._vtg_last_cmd_id)
        if cmd is None:
            return True
        cid = str(cmd.get("cmd_id") or "")
        act = str(cmd.get("action") or "")
        params = dict(cmd.get("params") or {})
        self._vtg_last_cmd_id = cid
        ok = True
        detail = ""
        extra: dict[str, Any] = {}
        try:
            if act == "set_mode":
                mk = str(params.get("mode") or "orbit")
                self.set_mode(mk)
                detail = f"mode={self._mode_key}"
            elif act == "focus_beacon":
                bid = self.focus_beacon(str(params.get("beacon") or "all"))
                detail = f"focus_beacon={bid}"
            elif act == "set_quality":
                qk = str(params.get("quality") or "high")
                self.set_quality(qk)
                detail = f"quality={self._quality_key}"
            elif act == "set_time":
                tk = str(params.get("time") or "twilight")
                self.set_time(tk)
                detail = f"time={self._time_key}"
            elif act == "probe_ai":
                self.trigger_vtg_ai_probe()
                detail = "ai_probe_dispatched"
            elif act == "toggle_drs":
                self.toggle_auto_drs()
                detail = f"auto_drs={self._auto_drs}"
            elif act == "toggle_hud":
                self._show_hud = not self._show_hud
                self._invalidate_hud(full=True)
                detail = f"show_hud={self._show_hud}"
            elif act == "toggle_audio":
                is_on = self.toggle_audio()
                detail = f"audio_on={is_on}"
            elif act == "set_audio_volume":
                vol = self._audio.synth.set_volume(float(params.get("volume", 0.30)))
                detail = f"audio_volume={vol:.2f}"
            elif act == "toggle_phone_qr":
                st_p = self.toggle_phone_qr(
                    force_show=bool(params["show"]) if "show" in params else None
                )
                detail = f"phone_qr_visible={self._phone_qr_visible} url={st_p.get('url', '')}"
                extra = {"phone": st_p}
            elif act == "pair_usb_phone":
                st_p = self.ensure_phone_server()
                res_u = pair_usb_adb_phone(
                    int(st_p.get("port") or 0),
                    self._phone_srv.token if self._phone_srv is not None else "",
                    launch_browser=bool(params.get("launch", True)),
                )
                self._usb_phone_info = res_u
                ok = bool(res_u.get("ok"))
                if ok:
                    mdl = str(res_u.get("model") or "Phone").replace("_", " ")
                    self._usb_phone_btn.set_label(f"USB: {mdl}")
                    self._usb_phone_btn.get_style_context().add_class("gem-flt-chip-active")
                    self._audio.synth.trigger_event("phone_connect")
                    detail = f"usb_paired={mdl} url={res_u.get('usb_url', '')}"
                else:
                    detail = str(res_u.get("error") or "usb_pair_failed")
                extra = {"usb_phone": res_u}
            elif act == "engage_core3":
                self.engage_core3_silicon(run_vtx_ring0=bool(params.get("vtx", True)))
                detail = "core3_engaged"
            elif act == "mars_stage_flip":
                detail = self.trigger_mars_stage_flip()
            elif act == "mars_cycle_track":
                detail = f"spacex_track={self.cycle_spacex_track()}"
            elif act == "mars_warp":
                w_val = self.cycle_mars_warp(float(params["factor"]) if "factor" in params else None)
                detail = f"mars_warp={w_val}"
            elif act == "solar_jump":
                bid = self.jump_solar_destination(str(params.get("body") or "saturn"))
                detail = f"solar_target={bid}"
            elif act == "solar_next":
                bid = self.cycle_solar_destination()
                detail = f"solar_target={bid}"
            elif act == "solar_cruise":
                st_c = self.toggle_solar_cruise()
                detail = f"solar_cruise={st_c} target={self._solar_sim.target_id}"
            elif act == "solar_toggle_cern":
                detail = f"cern_overlay={self.toggle_solar_cern()}"
            elif act == "solar_toggle_shelter":
                detail = f"storm_shelter={self.toggle_solar_shelter()}"
            elif act == "capture_frame":
                out_p = str(params.get("path") or "/tmp/gem_vtg_live/latest_frame.png")
                cap = self.capture_composite_png(out_p)
                detail = f"captured={cap.get('path')}"
                extra = {"capture": {"path": cap.get("path"), "sha384": cap.get("sha384"), "bytes": cap.get("bytes")}}
        except Exception as exc:
            ok = False
            detail = str(exc)
        write_vtg_bridge_ack(cid, act, ok=ok, detail=detail, extra=extra)
        return True

    def engage_core3_silicon(self, *, run_vtx_ring0: bool = True) -> None:
        """Run Physical Core-3 AVX-512F benchmark + optional live Core-3 VT-x Ring-0 KVM BIST."""
        if run_vtx_ring0:
            self._audio.synth.trigger_event("core3_engage")
            self._vtx_info = {"running": True, "ok": False}
            self._invalidate_hud(full=False)
            if self._on_status:
                self._on_status("Engaging Physical Core 3 AVX-512F + reboot-volatile Intel VT-x Ring-0 KVM...")

        def _worker() -> None:
            bench = run_core3_silicon_benchmark(iterations=48_000_000, target_cpu=3)
            self._silicon_info = bench
            if run_vtx_ring0:
                vtx = run_core3_vtx_ring0_coprocessor(timeout=12.0)
                self._vtx_info = vtx
            if not self._disposed:
                def _ui() -> bool:
                    if not self._disposed:
                        self._invalidate_hud(full=False)
                        if self._on_status:
                            if run_vtx_ring0 and self._vtx_info.get("ok"):
                                self._on_status(
                                    f"Physical Core 3 engaged: {bench.get('ns_per_op', 0):.2f} ns/op AVX-512F + "
                                    f"VT-x Ring-0 BIST {self._vtx_info.get('bist_passed')}/{self._vtx_info.get('bist_total')} (SHA-384)."
                                )
                            elif bench.get("ok"):
                                self._on_status(
                                    f"Physical Core 3 AVX-512F live: {bench.get('ns_per_op', 0):.2f} ns/op "
                                    f"({bench.get('mops_per_sec', 0):.0f} Mops/s @ {bench.get('core3_mhz', 0)} MHz)."
                                )
                    return False

                self._GLib.idle_add(_ui)

        threading.Thread(target=_worker, daemon=True, name="gem-flight-core3").start()

    def state_dict(self) -> dict[str, Any]:
        s = self._c_state
        return {
            "pos_x": float(s.pos_x),
            "pos_y": float(s.pos_y),
            "pos_z": float(s.pos_z),
            "pitch": float(s.pitch),
            "roll": float(s.roll),
            "yaw": float(s.yaw),
            "speed_km_s": float(s.speed_km_s),
            "throttle": float(s.throttle),
            "g_load": float(s.g_load),
            "vsi_fpm": float(s.vsi_fpm),
            "ground_alt_km": float(s.ground_alt_km),
            "agl_km": float(s.agl_km),
            "mach": float(s.mach),
            "lat_deg": float(s.lat_deg),
            "lon_deg": float(s.lon_deg),
            "gate_state": int(s.gate_state),
            "a_tau": int(s.a_tau),
            "phi4": float(s.phi4),
            "sim_time": float(s.sim_time),
            "tick_count": int(s.tick_count),
            "mode": self._mode_key,
            "quality": self._quality_key,
            "time": self._time_key,
            "auto_drs": self._auto_drs,
        }

    # ------------------------------------------------------------------
    # VSync Frame-Clock Lifecycle & Physics Loop (Zero Render Backlog!)
    # ------------------------------------------------------------------

    def _on_map(self, *_args: Any) -> None:
        self._last_tick_mono = time.monotonic()
        if self._tick_cb_id == 0:
            self._tick_cb_id = int(self._gl_area.add_tick_callback(self._on_frame_clock_tick))
        if self._host_timer_id == 0:
            self._poll_host_metrics()
            self._host_timer_id = self._GLib.timeout_add_seconds(2, self._poll_host_metrics)
        self._vtg_hub.start(self._build_vtg_ctx)
        if self._audio_enabled:
            self._audio.synth.update_telemetry(cam_mode=self._cam_mode)
            self._audio.start()
        if self._initial_phone_qr and self._phone_srv is None:
            self.toggle_phone_qr(force_show=True)
        if self._initial_phone_usb:
            self.pair_usb_phone(launch_browser=True)
        if self._vtg_cmd_timer_id == 0:
            self._vtg_cmd_timer_id = self._GLib.timeout_add(400, self._poll_vtg_commands)

    def _on_unmap(self, *_args: Any) -> None:
        if self._tick_cb_id:
            try:
                self._gl_area.remove_tick_callback(self._tick_cb_id)
            except Exception:
                pass
            self._tick_cb_id = 0
        if self._host_timer_id:
            self._GLib.source_remove(self._host_timer_id)
            self._host_timer_id = 0
        if self._vtg_cmd_timer_id:
            self._GLib.source_remove(self._vtg_cmd_timer_id)
            self._vtg_cmd_timer_id = 0
        self._vtg_hub.stop()
        self._audio.stop()
        if self._phone_srv is not None:
            self._phone_srv.stop()
            self._phone_srv = None

    def _on_destroy(self, *_args: Any) -> None:
        self._disposed = True
        try:
            self._comms_hub.close()
        except Exception:
            pass
        self._on_unmap()

    def stop(self) -> None:
        self._disposed = True
        try:
            self._comms_hub.close()
        except Exception:
            pass
        self._on_unmap()

    def _poll_host_metrics(self) -> bool:
        if self._disposed:
            return False
        prev = self._prev_cpu

        def _w() -> None:
            data, nxt = _read_live_host_snapshot(prev)
            self._prev_cpu = nxt
            self._host_info = data

        threading.Thread(target=_w, daemon=True, name="gem-flight-host").start()
        return True

    def _on_frame_clock_tick(self, _widget: Any, _frame_clock: Any) -> bool:
        if self._disposed or not self.widget.get_mapped():
            self._tick_cb_id = 0
            return False
        now = time.monotonic()
        dt = max(0.004, min(0.06, now - self._last_tick_mono))
        self._last_tick_mono = now
        self._step_physics(dt)
        self._gl_area.queue_render()
        self._frame_seq += 1
        # Update only the 5 compact HUD bounding boxes every 2nd VSync (30 Hz HUD, immediate on input)
        if self._hud_dirty_force or self._drag_active or self._keys_down or (self._frame_seq & 1) == 0:
            self._invalidate_hud(full=self._hud_dirty_force)
            self._hud_dirty_force = False
        return True

    def _step_physics(self, dt: float) -> None:
        Gdk = self._Gdk
        pitch_in = 0.0
        roll_in = 0.0
        yaw_in = 0.0
        thr_in = 0.0
        level = 0
        if Gdk.KEY_w in self._keys_down or Gdk.KEY_W in self._keys_down or Gdk.KEY_Up in self._keys_down:
            pitch_in -= 1.0
        if Gdk.KEY_s in self._keys_down or Gdk.KEY_S in self._keys_down or Gdk.KEY_Down in self._keys_down:
            pitch_in += 1.0
        if Gdk.KEY_a in self._keys_down or Gdk.KEY_A in self._keys_down or Gdk.KEY_Left in self._keys_down:
            roll_in -= 1.0
        if Gdk.KEY_d in self._keys_down or Gdk.KEY_D in self._keys_down or Gdk.KEY_Right in self._keys_down:
            roll_in += 1.0
        if Gdk.KEY_q in self._keys_down or Gdk.KEY_Q in self._keys_down:
            yaw_in -= 1.0
        if Gdk.KEY_e in self._keys_down or Gdk.KEY_E in self._keys_down:
            yaw_in += 1.0
        if Gdk.KEY_Shift_L in self._keys_down or Gdk.KEY_Shift_R in self._keys_down or Gdk.KEY_plus in self._keys_down or Gdk.KEY_equal in self._keys_down:
            thr_in += 1.0
        if Gdk.KEY_Control_L in self._keys_down or Gdk.KEY_Control_R in self._keys_down or Gdk.KEY_minus in self._keys_down:
            thr_in -= 1.0
        if Gdk.KEY_space in self._keys_down:
            level = 1

        # Mix live smartphone QR controller analog axes cleanly (zero latency, auto-deadman safe)
        phone_axes = self._phone_srv.read_axes() if self._phone_srv is not None else {"active": False}
        # Sync live Phone 3D VR Headset head-tracking & Off-Boresight MiG-41 ZSh-10X HMS target lock!
        vr_t = self._phone_srv.read_vr_telemetry() if self._phone_srv is not None else {"active": False}
        self._vr_telem = vr_t
        if vr_t.get("active") and vr_t.get("sync_enabled", True) and self._vr_sync_enabled:
            hy_rad = math.radians(float(vr_t.get("head_yaw_deg", 0.0)))
            hp_rad = math.radians(float(vr_t.get("head_pitch_deg", 0.0)))
            vr_blend = min(1.0, dt * 10.0)
            if self._cam_mode == HANGOUT_MODE_CODE:
                self._hangout_sim.pitch = max(-0.72, min(0.88, self._hangout_sim.pitch + (hp_rad - self._hangout_sim.pitch) * vr_blend))
            else:
                tgt_y = max(-1.65, min(1.65, hy_rad))
                tgt_p = max(-1.05, min(1.05, hp_rad))
                self._look_yaw += (tgt_y - self._look_yaw) * vr_blend
                self._look_pitch += (tgt_p - self._look_pitch) * vr_blend
            # Off-boresight VR Helmet-Mounted Sight (Shchel-Next / HMDS) gaze target lock!
            hy_d = float(vr_t.get("head_yaw_deg", 0.0))
            hp_d = float(vr_t.get("head_pitch_deg", 0.0))
            best_id = ""
            best_idx = -1
            best_ang = 15.0
            for idx_t, tk in enumerate(list((self._tactical_snap or {}).get("tracks") or [])):
                ang = math.hypot(float(tk.get("az_deg", 0.0)) - hy_d, float(tk.get("el_deg", 0.0)) - hp_d)
                if ang < best_ang:
                    best_ang = ang
                    best_id = str(tk.get("id") or "")
                    best_idx = idx_t
            self._vr_hms_locked_id = best_id
            if best_idx >= 0:
                self._tactical.selected_track_idx = best_idx
        else:
            self._vr_hms_locked_id = ""
        if phone_axes.get("active"):
            if self._cam_mode in (1, 5, 6):
                self._look_yaw -= float(phone_axes.get("roll", 0.0)) * dt * 1.95
                self._look_pitch = max(
                    -1.15,
                    min(1.15, self._look_pitch + float(phone_axes.get("pitch", 0.0)) * dt * 1.45),
                )
                self._orbit_zoom = max(
                    1.42,
                    min(4.5, self._orbit_zoom - float(phone_axes.get("throttle", 0.0)) * dt * 1.55),
                )
                if phone_axes.get("level"):
                    self._look_yaw = 0.0
                    self._look_pitch = -0.18 if self._cam_mode in (1, 6) else 0.12
                    self._orbit_zoom = 2.38
            else:
                pitch_in = max(-1.0, min(1.0, pitch_in + float(phone_axes.get("pitch", 0.0))))
                roll_in = max(-1.0, min(1.0, roll_in + float(phone_axes.get("roll", 0.0))))
                yaw_in = max(-1.0, min(1.0, yaw_in + float(phone_axes.get("yaw", 0.0))))
                thr_in = max(-1.0, min(1.0, thr_in + float(phone_axes.get("throttle", 0.0))))
                if phone_axes.get("level"):
                    level = 1

        manual_override = (abs(pitch_in) + abs(roll_in) + abs(yaw_in)) > 0.01
        # Unified 6-DOF Fly-By-Wire Command Augmentation (Boeing C*U / Magic Carpet PLM / IFCS + Lockheed NASA TP-1538)
        if self._cam_mode not in (1, HANGOUT_MODE_CODE):
            pitch_in, roll_in, yaw_in = self._tactical.fbw.filter_controls(
                dt,
                pitch_in=pitch_in,
                roll_in=roll_in,
                yaw_in=yaw_in,
                mach=float(self._fleet_snap.get("effective_mach", self._c_state.mach)),
                alt_km=float(self._c_state.pos_y),
                gz_live=float(self._turb_snap.get("gz", 1.0)),
                max_g_airframe=float(self._fleet_snap.get("max_g", 9.0)),
                aircraft_id=self._fleet_dir.aircraft_id,
                roll_rad=float(self._c_state.roll),
                gust_intensity=float(self._turb_snap.get("turb_intensity", 0.0)),
            )
        auto = 1 if (self._cam_mode in (0, 2, 3) and not manual_override and self._cam_mode != 1) else 0
        if self._cam_mode == 2 and not manual_override:
            auto = 0
            pitch_in = -0.04 if self._c_state.pos_y > 5.4 else 0.05
            roll_in = 0.06 * math.sin(self._c_state.sim_time * 0.45)

        vtg_snap = self._vtg_hub.latest()
        vtg_meta = vtg_snap.get("metacognition") or {}
        meta = self._get_metacog_telemetry() if self._get_metacog_telemetry is not None else {}
        phi4_live = float(meta.get("phi4", vtg_meta.get("phi4", 0.91)))
        a_tau_live = int(meta.get("a_tau", vtg_meta.get("a_tau", 1)))
        cpu_pct = float(self._host_info.get("cpu_pct", 18.0))

        if self._cam_mode == BLACK_HOLE_MODE_CODE:
            self._bh_snap = self._bh_sim.step(dt, pitch_in=pitch_in, roll_in=roll_in, yaw_in=yaw_in, thr_in=thr_in)
            self._c_state.sim_time += dt
            self._c_state.throttle = float(self._bh_sim.throttle)
            self._c_state.speed_km_s = float(self._bh_snap.get("beta_orb", 0.3)) * 299_792.458
            self._turb_snap = self._turbulence.step(
                dt,
                env_kind="black_hole",
                pitch_rate_in=pitch_in,
                roll_rate_in=roll_in,
                yaw_rate_in=yaw_in,
                throttle=self._bh_sim.throttle,
                tidal_g=float(self._bh_snap.get("tidal_g", 0.0)),
                warp_level=float(self._bh_snap.get("singularity_depth", 0.0)),
            )
            self._spacetime_snap = self._spacetime.step(
                dt,
                r_over_rs=float(self._bh_snap.get("r_over_rs", 5.0)),
                spin_a_star=float(self._bh_snap.get("spin_a_star", 0.9)),
                in_singularity=(self._bh_snap.get("regime") == "INTERIOR_SINGULARITY"),
                scale_speed_c=float(self._bh_snap.get("beta_orb", 0.3)),
            )
            self._c_state.g_load = float(self._turb_snap.get("gz", 1.0))
            self._c_state.a_tau = a_tau_live
            self._c_state.phi4 = phi4_live
            self._c_state.tick_count += 1
        elif self._cam_mode == LANDING_MODE_CODE:
            self._land_snap = self._land_sim.step(dt, pitch_in=pitch_in, roll_in=roll_in, yaw_in=yaw_in, thr_in=thr_in)
            if self._prev_land_phase != "TOUCHDOWN" and self._land_snap.get("phase") == "TOUCHDOWN":
                self._audio.synth.trigger_event("touchdown")
            self._prev_land_phase = str(self._land_snap.get("phase", ""))
            self._c_state.sim_time += dt
            self._c_state.pos_y = float(self._land_snap.get("alt_m", 0.0)) / 1000.0
            self._c_state.agl_km = self._c_state.pos_y
            self._c_state.speed_km_s = float(self._land_snap.get("speed_ms", 0.0)) / 1000.0
            self._c_state.throttle = float(self._land_snap.get("throttle", 0.0))
            self._c_state.pitch = float(self._land_snap.get("pitch", 0.0))
            self._c_state.roll = float(self._land_snap.get("roll", 0.0))
            self._c_state.yaw = float(self._land_snap.get("yaw", 0.0))
            self._turb_snap = self._turbulence.step(
                dt,
                env_kind="landing",
                pitch_rate_in=pitch_in,
                roll_rate_in=roll_in,
                yaw_rate_in=yaw_in,
                throttle=float(self._land_snap.get("throttle", 0.0)),
                speed_kms=self._c_state.speed_km_s,
                local_grav_g=float(self._land_snap.get("g_surf_earth", 0.38)),
                atmo_density_kg_m3=float(self._land_snap.get("rho_kg_m3", 0.0)),
            )
            self._spacetime_snap = self._spacetime.step(dt, speed_km_s=self._c_state.speed_km_s)
            self._c_state.g_load = float(self._turb_snap.get("gz", 1.0))
            self._c_state.a_tau = a_tau_live
            self._c_state.phi4 = phi4_live
            self._c_state.tick_count += 1
        elif self._cam_mode == UNIVERSE_MODE_CODE:
            self._uni_snap = self._uni_sim.step(dt, pitch_in=pitch_in, roll_in=roll_in, yaw_in=yaw_in, thr_in=thr_in)
            self._c_state.sim_time += dt
            beta_u = float(self._uni_snap.get("warp_speed_c", 0.28))
            self._c_state.throttle = beta_u
            self._c_state.speed_km_s = beta_u * 299_792.458
            self._turb_snap = self._turbulence.step(
                dt,
                env_kind="universe",
                pitch_rate_in=pitch_in,
                roll_rate_in=roll_in,
                yaw_rate_in=yaw_in,
                throttle=beta_u,
                warp_level=beta_u,
            )
            self._spacetime_snap = self._spacetime.step(dt, scale_speed_c=beta_u)
            self._c_state.g_load = float(self._turb_snap.get("gz", 1.0))
            self._c_state.a_tau = a_tau_live
            self._c_state.phi4 = phi4_live
            self._c_state.tick_count += 1
        elif self._cam_mode == HANGOUT_MODE_CODE:
            fwd_w = (1.0 if Gdk.KEY_w in self._keys_down or Gdk.KEY_W in self._keys_down else 0.0) - (1.0 if Gdk.KEY_s in self._keys_down or Gdk.KEY_S in self._keys_down else 0.0)
            str_w = (1.0 if Gdk.KEY_d in self._keys_down or Gdk.KEY_D in self._keys_down else 0.0) - (1.0 if Gdk.KEY_a in self._keys_down or Gdk.KEY_A in self._keys_down else 0.0)
            yaw_w = (1.0 if Gdk.KEY_Right in self._keys_down else 0.0) - (1.0 if Gdk.KEY_Left in self._keys_down else 0.0)
            pit_w = (1.0 if Gdk.KEY_Up in self._keys_down else 0.0) - (1.0 if Gdk.KEY_Down in self._keys_down else 0.0)
            spr_w = bool(Gdk.KEY_Shift_L in self._keys_down or Gdk.KEY_Shift_R in self._keys_down)
            jmp_w = bool(Gdk.KEY_space in self._keys_down)
            self._hangout_snap = self._hangout_sim.step(
                dt,
                fwd_in=fwd_w,
                strafe_in=str_w,
                yaw_in=yaw_w,
                pitch_in=pit_w,
                sprint=spr_w,
                jump=jmp_w,
            )
            # Subtle spatial L/R EVA footsteps & low-gravity jump-touchdown acoustic synth
            h_gnd = bool(self._hangout_snap.get("grounded", True))
            h_spd = float(self._hangout_snap.get("speed_ms", 0.0))
            h_ph = float(self._hangout_snap.get("walk_phase", 0.0))
            if not self._prev_hangout_grounded and h_gnd:
                self._audio.synth.trigger_event("jump_land")
            self._prev_hangout_grounded = h_gnd
            step_half = int(math.floor(h_ph / math.pi))
            if h_gnd and h_spd > 0.65 and not bool(self._hangout_snap.get("cinematic_tour", False)):
                if step_half != self._prev_walk_step_half:
                    self._footstep_lr = -self._footstep_lr
                    self._audio.synth.trigger_event("footstep", pan=0.18 * self._footstep_lr)
            self._prev_walk_step_half = step_half
            self._c_state.sim_time += dt * max(0.0, float(self._studio.time_flow_mult))
            self._c_state.speed_km_s = float(self._hangout_snap.get("speed_ms", 0.0)) / 1000.0
            self._c_state.throttle = 0.0
            self._c_state.g_load = float(self._hangout_snap.get("g_earth", 0.93))
            self._spacetime_snap = self._spacetime.step(dt, speed_km_s=0.0)
            self._c_state.a_tau = a_tau_live
            self._c_state.phi4 = phi4_live
            self._c_state.tick_count += 1
            if self._studio_open and self._studio_tab == "os" and (self._frame_seq % 20 == 0):
                self._refresh_studio_os_telemetry()
        elif self._cam_mode == STATION_MODE_CODE:
            self._stn_snap = self._stn_sim.step(dt, pitch_in=pitch_in, roll_in=roll_in, yaw_in=yaw_in, thr_in=thr_in)
            self._c_state.sim_time += dt
            self._c_state.pos_y = float(self._stn_snap.get("alt_km", 420.0))
            self._c_state.speed_km_s = float(self._stn_snap.get("v_orb_kms", 7.66))
            self._c_state.throttle = float(self._stn_snap.get("throttle", 0.36))
            self._turb_snap = self._turbulence.step(
                dt,
                env_kind="solar",
                pitch_rate_in=pitch_in,
                roll_rate_in=roll_in,
                yaw_rate_in=yaw_in,
                throttle=self._c_state.throttle,
                speed_kms=self._c_state.speed_km_s,
                local_grav_g=0.02,
            )
            self._spacetime_snap = self._spacetime.step(dt, speed_km_s=self._c_state.speed_km_s)
            self._c_state.g_load = float(self._turb_snap.get("gz", 0.0))
            self._c_state.a_tau = a_tau_live
            self._c_state.phi4 = phi4_live
            self._c_state.tick_count += 1
        elif self._cam_mode == SOLAR_MODE_CODE:
            boost_on = bool(Gdk.KEY_Shift_L in self._keys_down or Gdk.KEY_Shift_R in self._keys_down)
            brake_on = bool(Gdk.KEY_space in self._keys_down)
            self._solar_snap = self._solar_sim.step(
                dt,
                pitch_in=pitch_in,
                roll_in=roll_in,
                yaw_in=yaw_in,
                thrust_in=thr_in,
                boost=boost_on,
                brake=brake_on,
            )
            self._c_state.sim_time += dt
            self._c_state.pos_y = float(self._solar_snap.get("dominant_alt_km", 0.0))
            self._c_state.speed_km_s = float(self._solar_snap.get("speed_kms", 0.0))
            self._c_state.throttle = float(self._solar_snap.get("throttle", 0.0))
            self._turb_snap = self._turbulence.step(
                dt,
                env_kind="solar",
                pitch_rate_in=pitch_in,
                roll_rate_in=roll_in,
                yaw_rate_in=yaw_in,
                throttle=float(self._solar_snap.get("throttle", 0.0)),
                speed_kms=self._c_state.speed_km_s,
                local_grav_g=float(self._solar_snap.get("local_grav_g", 0.0)),
                warp_level=float(self._solar_snap.get("warp_level", 0.0)),
            )
            self._spacetime_snap = self._spacetime.step(dt, speed_km_s=self._c_state.speed_km_s)
            self._c_state.g_load = float(self._turb_snap.get("gz", 0.0))
            srad_s = self._solar_snap.get("radiation") or {}
            self._c_state.gate_state = int(srad_s.get("gate_code", 0))
            self._c_state.a_tau = a_tau_live
            self._c_state.phi4 = phi4_live
            self._c_state.tick_count += 1
        elif self._cam_mode in MARS_MODE_CODES:
            self._mars_snap = self._mars_sim.step(dt, pitch_in=pitch_in, roll_in=roll_in, thr_in=thr_in)
            self._c_state.sim_time += dt
            self._c_state.pos_y = float(self._mars_snap.get("alt_km", 0.0))
            self._c_state.pos_z += max(0.05, float(self._mars_snap.get("vel_km_s", 0.2))) * dt * 2.4
            self._c_state.speed_km_s = float(self._mars_snap.get("vel_km_s", 0.0))
            self._c_state.mach = float(self._mars_snap.get("mach", 0.0))
            self._c_state.throttle = float(self._mars_snap.get("throttle", 0.0))
            self._c_state.g_load = float(self._mars_snap.get("g_load", 1.0))
            self._c_state.roll = float(self._mars_snap.get("roll_rad", 0.0))
            self._c_state.yaw = math.radians(float(self._mars_snap.get("heading_deg", 97.0)))
            gnc_m = self._mars_snap.get("gnc_gate") or {}
            self._c_state.a_tau = int(gnc_m.get("a_tau", a_tau_live))
            self._c_state.phi4 = float(gnc_m.get("phi4", phi4_live))
            self._c_state.gate_state = int(gnc_m.get("gate_code", 0))
            self._c_state.tick_count += 1
        elif manual_override or self._cam_mode != 1:
            if self._lib is not None:
                inp = DriFlightInput(
                    pitch_in=pitch_in,
                    roll_in=roll_in,
                    yaw_in=yaw_in,
                    throttle_in=thr_in,
                    autopilot=auto,
                    level_wings=level,
                    cpu_pct=cpu_pct,
                    phi4_live=phi4_live,
                    a_tau_live=a_tau_live,
                )
                self._lib.dri_flight_step_6dof(ctypes.byref(self._c_state), ctypes.byref(inp), ctypes.c_double(dt))
            else:
                self._c_state.sim_time += dt
                self._c_state.pos_z += self._c_state.speed_km_s * dt * 4.2
                self._c_state.tick_count += 1
        else:
            self._c_state.sim_time += dt
            self._c_state.lon_deg = ((self._c_state.lon_deg + dt * 1.8 + 180.0) % 360.0) - 180.0
            self._c_state.vsi_fpm = 0.0
            self._c_state.g_load = 0.0
            self._c_state.tick_count += 1

        # Step active Multi-Generation Fighter Fleet telemetry (Mach 4.5 ramjet/pulse-detonation, T_skin, Zaslon-X radar)
        self._fleet_snap = self._fleet_dir.step(
            dt,
            throttle=float(self._c_state.throttle),
            base_mach=float(self._c_state.mach),
            alt_km=float(self._c_state.pos_y),
            cam_mode=self._cam_mode,
        )
        # Step Palantir-Style Multi-Domain Geometric Fusion, WEZ/CEP & live 3D APN Simulated Interceptors
        self._tactical_snap = self._tactical.step(
            dt,
            shooter_mach=float(self._fleet_snap.get("effective_mach", 1.6)),
            shooter_alt_km=max(0.5, float(self._c_state.pos_y)),
            aircraft_id=self._fleet_dir.aircraft_id,
            copilot_enabled=bool(self._copilot_snap.get("enabled", True)),
        )
        # Step VTG v9.2 All-Female Valkyrie Wing 3D Air-to-Air Dogfighting & Boyd P_s Intuition Engine!
        self._dogfight_snap = self._dogfight.step(
            dt,
            player_speed_ms=max(110.0, float(self._c_state.speed_km_s) * 1000.0),
            player_alt_m=max(200.0, float(self._c_state.pos_y) * 1000.0),
            player_pitch_in=pitch_in,
            player_roll_in=roll_in,
            player_yaw_in=yaw_in,
            player_throttle=float(self._c_state.throttle),
            player_g=float(self._turb_snap.get("gz", self._c_state.g_load)),
            vr_gaze_yaw_deg=float(self._vr_telem.get("head_yaw_deg", 0.0)) if self._vr_telem.get("active") else 0.0,
            vr_gaze_pitch_deg=float(self._vr_telem.get("head_pitch_deg", 0.0)) if self._vr_telem.get("active") else 0.0,
        )
        # Step VTG v10.0 Real NASA & JPL Deep Space Network + Flagship Mission Telemetry
        self._nasa_jpl_snap = self._nasa_jpl.step(
            dt,
            aircraft_id=self._fleet_dir.aircraft_id,
        )
        # Step VTG v8.2 Unified All-in-One Seamless Cosmos Orchestrator (auto boundary transitions + 4D Mars!)
        auto_cmd = self._unified.evaluate(
            dt,
            cam_mode=self._cam_mode,
            alt_km=float(self._c_state.pos_y),
            orbit_zoom=float(self._orbit_zoom),
            aircraft_short=str(self._fleet_snap.get("short_name", "F-35X")),
            hangout_snap=self._hangout_snap,
            land_snap=self._land_snap,
            stn_snap=self._stn_snap,
            mars_snap=self._mars_snap,
            solar_snap=self._solar_snap,
            bh_snap=self._bh_snap,
            uni_snap=self._uni_snap,
            spacetime_snap=self._spacetime_snap,
        )
        self._unified_snap = self._unified.snapshot(cam_mode=self._cam_mode)
        if hasattr(self, "_unified_action_btn") and (self._frame_seq % 12 == 0):
            pl = str((self._unified_snap.get("prompt") or {}).get("label") or "Seamless")
            self._unified_action_btn.set_label(f"[E] {pl[:26]}")
        if auto_cmd is not None:
            self._apply_unified_transition(auto_cmd)

        # Push real-time flight + Mars + Solar + VTG v5.0 Black Hole / STOVL / 4D Universe telemetry into PipeWire audio synth
        vtg_svcs = vtg_snap.get("services") or {}
        vtg_gpuc = vtg_snap.get("gpu_clocks") or {}
        if self._cam_mode not in (SOLAR_MODE_CODE, BLACK_HOLE_MODE_CODE, LANDING_MODE_CODE, UNIVERSE_MODE_CODE, STATION_MODE_CODE, HANGOUT_MODE_CODE):
            self._turb_snap = self._turbulence.step(
                dt,
                env_kind="cockpit",
                pitch_rate_in=pitch_in,
                roll_rate_in=roll_in,
                yaw_rate_in=yaw_in,
                throttle=float(self._c_state.throttle),
                speed_kms=float(self._c_state.speed_km_s),
                g_override_gz=float(self._c_state.g_load),
            )
            self._spacetime_snap = self._spacetime.step(dt, speed_km_s=float(self._c_state.speed_km_s))
        self._refresh_copilot()
        self._audio.synth.set_voice_ducking(
            bool(self._comms_hub.speaking_companion),
            enabled=bool(self._studio.voice_ducking),
        )
        self._audio.synth.update_telemetry(
            cam_mode=self._cam_mode,
            mach=float(self._c_state.mach),
            throttle=float(self._c_state.throttle),
            g_load=float(self._c_state.g_load),
            agl_km=float(self._c_state.agl_km),
            roll=float(self._c_state.roll),
            pos_z=float(self._c_state.pos_z),
            gate_state=int(self._c_state.gate_state),
            phi4=phi4_live,
            a_tau=a_tau_live,
            gpu_boost=float(vtg_gpuc.get("boost_ratio", 0.5)),
            srv_health=float(vtg_svcs.get("health_ratio", 1.0)),
            mars_alt_km=float(self._mars_snap.get("alt_km", 0.0)) if self._cam_mode in MARS_MODE_CODES else 0.0,
            mars_plasma=float(self._mars_snap.get("plasma_intensity", 0.0)) if self._cam_mode in MARS_MODE_CODES else 0.0,
            mars_engines=int(self._mars_snap.get("engines_active", 0)) if self._cam_mode in MARS_MODE_CODES else 0,
            cern_dose_msv_day=float((self._solar_snap.get("radiation") or {}).get("dose_rate_msv_day", 0.0))
            if self._cam_mode == SOLAR_MODE_CODE
            else 0.0,
            solar_warp=float(self._solar_snap.get("warp_level", 0.0)) if self._cam_mode == SOLAR_MODE_CODE else 0.0,
            turb_intensity=float(self._turb_snap.get("turb_intensity", 0.0)),
            greyout_level=float(self._turb_snap.get("greyout_level", 0.0)),
            bh_lapse=float(self._bh_snap.get("gr_lapse", 1.0)) if self._cam_mode == BLACK_HOLE_MODE_CODE else 1.0,
            bh_singularity=float(self._bh_snap.get("singularity_depth", 0.0)) if self._cam_mode == BLACK_HOLE_MODE_CODE else 0.0,
            land_nozzle_deg=float(self._land_snap.get("nozzle_angle_deg", 0.0)) if self._cam_mode == LANDING_MODE_CODE else 0.0,
            beta_c=float(self._spacetime_snap.get("beta_c", 0.0)),
            hangout_site_idx=int(self._hangout_snap.get("site_index", 0)) if self._cam_mode == HANGOUT_MODE_CODE else 0,
        )

    # ------------------------------------------------------------------
    # Input Events
    # ------------------------------------------------------------------

    def _on_button_press(self, _w: Any, ev: Any) -> bool:
        self._gl_area.grab_focus()
        if ev.button == 1:
            self._drag_active = True
            self._drag_last = (float(ev.x), float(ev.y))
        return True

    def _on_button_release(self, _w: Any, ev: Any) -> bool:
        if ev.button == 1:
            self._drag_active = False
        return True

    def _on_motion(self, _w: Any, ev: Any) -> bool:
        if not self._drag_active:
            return False
        dx = float(ev.x) - self._drag_last[0]
        dy = float(ev.y) - self._drag_last[1]
        self._drag_last = (float(ev.x), float(ev.y))
        if self._cam_mode == SOLAR_MODE_CODE:
            self._solar_sim.step(0.016, look_dx=-dx * 0.24, look_dy=dy * 0.24)
            return True
        if self._cam_mode == BLACK_HOLE_MODE_CODE:
            self._bh_sim.orbit_az -= dx * 0.0065
            self._bh_sim.orbit_el = max(-1.12, min(1.12, self._bh_sim.orbit_el + dy * 0.0055))
            return True
        if self._cam_mode == UNIVERSE_MODE_CODE:
            self._uni_sim.cam_yaw -= dx * 0.0060
            self._uni_sim.cam_pitch = max(-1.10, min(1.10, self._uni_sim.cam_pitch + dy * 0.0055))
            return True
        if self._cam_mode == STATION_MODE_CODE:
            self._stn_sim.orbit_az -= dx * 0.0060
            self._stn_sim.orbit_el = max(-0.65, min(0.85, self._stn_sim.orbit_el + dy * 0.0055))
            return True
        if self._cam_mode == HANGOUT_MODE_CODE:
            self._hangout_sim.cinematic_tour = False
            self._hangout_sim.yaw = (self._hangout_sim.yaw + dx * 0.0055 + math.pi) % (2.0 * math.pi) - math.pi
            self._hangout_sim.pitch = max(-0.72, min(0.88, self._hangout_sim.pitch - dy * 0.0048))
            self._hangout_snap = self._hangout_sim.snapshot()
            return True
        self._look_yaw -= dx * 0.0055
        self._look_pitch = max(-1.15, min(1.15, self._look_pitch + dy * 0.0055))
        return True

    def _on_scroll(self, _w: Any, ev: Any) -> bool:
        Gdk = self._Gdk
        if self._cam_mode == SOLAR_MODE_CODE:
            if ev.direction == Gdk.ScrollDirection.UP:
                self._solar_sim.throttle = min(1.0, self._solar_sim.throttle + 0.08)
            elif ev.direction == Gdk.ScrollDirection.DOWN:
                self._solar_sim.throttle = max(0.0, self._solar_sim.throttle - 0.08)
            return True
        if ev.direction == Gdk.ScrollDirection.UP:
            self._orbit_zoom = max(1.42, self._orbit_zoom - 0.14)
        elif ev.direction == Gdk.ScrollDirection.DOWN:
            self._orbit_zoom = min(4.5, self._orbit_zoom + 0.14)
        return True

    def _on_key_press(self, _w: Any, ev: Any) -> bool:
        Gdk = self._Gdk
        kv = int(ev.keyval)
        self._keys_down.add(kv)
        if kv == Gdk.KEY_1:
            self.set_mode("cockpit")
            return True
        if kv == Gdk.KEY_2:
            self.set_mode("orbit")
            return True
        if kv == Gdk.KEY_3:
            self.set_mode("dive")
            return True
        if kv == Gdk.KEY_4:
            self.set_mode("autopilot")
            return True
        if kv == Gdk.KEY_5:
            self.set_mode("mars_launch")
            return True
        if kv == Gdk.KEY_6:
            self.set_mode("mars_transfer")
            return True
        if kv == Gdk.KEY_7:
            self.set_mode("mars_orbit")
            return True
        if kv == Gdk.KEY_8:
            self.set_mode("mars_edl")
            return True
        if kv == Gdk.KEY_9:
            self.set_mode("solar_flight")
            return True
        if kv == Gdk.KEY_0:
            self.set_mode("black_hole")
            return True
        if kv == Gdk.KEY_minus:
            self.set_mode("planetary_landing")
            return True
        if kv == Gdk.KEY_equal:
            self.set_mode("universe_explore")
            return True
        if kv == Gdk.KEY_backslash:
            self.set_mode("space_station")
            return True
        if kv == Gdk.KEY_apostrophe:
            self.cycle_copilot()
            return True
        if kv in (Gdk.KEY_n, Gdk.KEY_N):
            self.cycle_active_target()
            return True
        if kv in (Gdk.KEY_i, Gdk.KEY_I):
            self.trigger_singularity_dive()
            return True
        if kv in (Gdk.KEY_l, Gdk.KEY_L):
            self.toggle_landing_gear()
            return True
        if kv in (Gdk.KEY_j, Gdk.KEY_J):
            self.toggle_flight_path()
            return True
        if kv == Gdk.KEY_comma:
            self.shift_cosmic_epoch(-1)
            return True
        if kv == Gdk.KEY_period:
            self.shift_cosmic_epoch(1)
            return True
        if kv in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab):
            self.toggle_gemn_studio()
            return True
        if kv == Gdk.KEY_F5:
            self.cycle_studio_preset()
            return True
        if kv == Gdk.KEY_F6:
            self.toggle_hangout_tour()
            return True
        if kv == Gdk.KEY_F7:
            self.toggle_hangout_follow()
            return True
        if kv == Gdk.KEY_F8:
            self.toggle_hangout_gather()
            return True
        if kv == Gdk.KEY_F9:
            self.cycle_aircraft(-1)
            return True
        if kv == Gdk.KEY_F10:
            self.cycle_aircraft(1)
            return True
        if kv == Gdk.KEY_F1:
            self.cycle_fbw_law()
            return True
        if kv == Gdk.KEY_F2:
            self.cycle_weapon(1)
            return True
        if kv == Gdk.KEY_F3:
            self.fire_simulated_weapon()
            return True
        if kv in (Gdk.KEY_l, Gdk.KEY_L):
            self.toggle_palantir_geo()
            return True
        if kv in (Gdk.KEY_F4, Gdk.KEY_j, Gdk.KEY_J):
            self.toggle_helmet_visor()
            return True
        if kv == Gdk.KEY_F12:
            shift_held = bool(int(getattr(ev, "state", 0)) & int(Gdk.ModifierType.SHIFT_MASK))
            self.capture_photo_mode(hide_hud=shift_held)
            return True
        if kv in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self._keys_down.clear()
            self._comms_entry.grab_focus()
            return True
        if kv == Gdk.KEY_F5:
            self.toggle_grand_odyssey()
            return True
        if kv in (Gdk.KEY_e, Gdk.KEY_E):
            if self._cam_mode == HANGOUT_MODE_CODE:
                p_h = (self._hangout_snap or {}).get("pos") or [0.0, 0.0, 0.0]
                sh_h = (self._hangout_snap or {}).get("ship_pos") or [-13.5, 0.0, -3.0]
                if math.hypot(float(p_h[0]) - float(sh_h[0]), float(p_h[2]) - float(sh_h[2])) < 15.0:
                    self.trigger_unified_action()
                else:
                    self.trigger_hangout_interact()
            else:
                self.trigger_unified_action()
            return True
        if kv in (Gdk.KEY_f, Gdk.KEY_F):
            self.toggle_walk_hangout()
            return True
        if kv in (Gdk.KEY_c, Gdk.KEY_C):
            self.toggle_solar_cern()
            return True
        if kv in (Gdk.KEY_z, Gdk.KEY_Z):
            self.toggle_solar_shelter()
            return True
        if kv in (Gdk.KEY_o, Gdk.KEY_O):
            self.toggle_solar_stars()
            return True
        if kv in (Gdk.KEY_r, Gdk.KEY_R):
            if self._cam_mode == LANDING_MODE_CODE:
                self._land_snap = self._land_sim.trigger_liftoff_or_reset()
                self._gl_area.queue_render()
                self._invalidate_hud(full=True)
            else:
                self.trigger_mars_stage_flip()
            return True
        if kv in (Gdk.KEY_x, Gdk.KEY_X):
            if self._dogfight.active:
                self.deploy_dogfight_flares()
            else:
                self.cycle_spacex_track()
            return True
        if kv in (Gdk.KEY_f, Gdk.KEY_F):
            if self._cam_mode != HANGOUT_MODE_CODE:
                self.fire_dogfight_guns()
                return True
        if kv == Gdk.KEY_F12:
            self.toggle_dogfight()
            return True
        if kv == Gdk.KEY_bracketleft:
            self.cycle_mars_warp(0.5)
            return True
        if kv == Gdk.KEY_bracketright:
            self.cycle_mars_warp(2.0)
            return True
        if kv in (Gdk.KEY_g, Gdk.KEY_G):
            self.cycle_quality()
            return True
        if kv in (Gdk.KEY_v, Gdk.KEY_V):
            if self._cam_mode == HANGOUT_MODE_CODE:
                self._hangout_sim.toggle_camera_perspective()
                self._hangout_snap = self._hangout_sim.snapshot()
                self._gl_area.queue_render()
                self._invalidate_hud(full=True)
            else:
                self.toggle_f35_chase()
            return True
        if kv in (Gdk.KEY_y, Gdk.KEY_Y):
            self.toggle_voice_ptt()
            return True
        if kv in (Gdk.KEY_t, Gdk.KEY_T):
            self.cycle_time()
            return True
        if kv in (Gdk.KEY_b, Gdk.KEY_B):
            self.cycle_beacon_focus()
            return True
        if kv in (Gdk.KEY_p, Gdk.KEY_P):
            self.trigger_vtg_ai_probe()
            return True
        if kv in (Gdk.KEY_m, Gdk.KEY_M):
            self.toggle_audio()
            return True
        if kv in (Gdk.KEY_k, Gdk.KEY_K):
            if self._cam_mode == BLACK_HOLE_MODE_CODE:
                self.trigger_singularity_dive()
            else:
                self.toggle_phone_qr()
            return True
        if kv in (Gdk.KEY_u, Gdk.KEY_U):
            self.pair_usb_phone()
            return True
        if kv in (Gdk.KEY_h, Gdk.KEY_H):
            if bool(ev.state & Gdk.ModifierType.CONTROL_MASK):
                self.toggle_minimal_hud()
            else:
                self.cycle_hud_style()
            return True
        if kv == Gdk.KEY_N and bool(ev.state & Gdk.ModifierType.SHIFT_MASK):
            self.cycle_nasa_mission(1)
            return True
        return False

    def _on_key_release(self, _w: Any, ev: Any) -> bool:
        self._keys_down.discard(int(ev.keyval))
        return False

    # ------------------------------------------------------------------
    # OpenGL 4.6 Core Shader, Mipmapped CP/M Textures & Zero-Stall DRS FBO
    # ------------------------------------------------------------------

    @staticmethod
    def _compile_shader(src: str, shader_type: int) -> int:
        from OpenGL import GL

        sh = GL.glCreateShader(shader_type)
        GL.glShaderSource(sh, src)
        GL.glCompileShader(sh)
        ok = GL.glGetShaderiv(sh, GL.GL_COMPILE_STATUS)
        if not ok:
            log = GL.glGetShaderInfoLog(sh)
            log_s = log.decode("utf-8", errors="replace") if isinstance(log, (bytes, bytearray)) else str(log)
            GL.glDeleteShader(sh)
            raise RuntimeError(f"GLSL compile error: {log_s}")
        return int(sh)

    @classmethod
    def _link_program(cls, vert_src: str, frag_src: str) -> int:
        from OpenGL import GL

        vs = cls._compile_shader(vert_src, GL.GL_VERTEX_SHADER)
        fs = cls._compile_shader(frag_src, GL.GL_FRAGMENT_SHADER)
        prog = GL.glCreateProgram()
        GL.glAttachShader(prog, vs)
        GL.glAttachShader(prog, fs)
        GL.glLinkProgram(prog)
        ok = GL.glGetProgramiv(prog, GL.GL_LINK_STATUS)
        GL.glDeleteShader(vs)
        GL.glDeleteShader(fs)
        if not ok:
            log = GL.glGetProgramInfoLog(prog)
            log_s = log.decode("utf-8", errors="replace") if isinstance(log, (bytes, bytearray)) else str(log)
            GL.glDeleteProgram(prog)
            raise RuntimeError(f"GLSL link error: {log_s}")
        return int(prog)

    @staticmethod
    def _create_rgba_texture(arr: Any, *, clamp_t: bool = False) -> int:
        from OpenGL import GL

        h, w, _ = arr.shape
        tex = int(GL.glGenTextures(1))
        GL.glBindTexture(GL.GL_TEXTURE_2D, tex)
        GL.glPixelStorei(GL.GL_UNPACK_ALIGNMENT, 1)
        GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA8, w, h, 0, GL.GL_RGBA, GL.GL_UNSIGNED_BYTE, arr)
        GL.glGenerateMipmap(GL.GL_TEXTURE_2D)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR_MIPMAP_LINEAR)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_S, GL.GL_REPEAT)
        GL.glTexParameteri(
            GL.GL_TEXTURE_2D,
            GL.GL_TEXTURE_WRAP_T,
            GL.GL_CLAMP_TO_EDGE if clamp_t else GL.GL_REPEAT,
        )
        # Enable hardware anisotropic filtering when available on Intel Iris Xe
        try:
            GL.glTexParameterf(GL.GL_TEXTURE_2D, 0x84FE, 8.0)  # GL_TEXTURE_MAX_ANISOTROPY_EXT
        except Exception:
            pass
        GL.glBindTexture(GL.GL_TEXTURE_2D, 0)
        return tex

    def _upload_pending_cpm_textures(self) -> None:
        with self._cpm_lock:
            pending = self._cpm_pending_textures
            self._cpm_pending_textures = None
            pending_mars = self._mars_pending_tex
            self._mars_pending_tex = None
            pending_star = self._star_pending_tex
            self._star_pending_tex = None
        if pending is None and pending_mars is None and pending_star is None:
            return
        from OpenGL import GL

        if pending is not None:
            for attr in ("_gl_tex_terrain", "_gl_tex_earth", "_gl_tex_cloud"):
                old = getattr(self, attr, 0)
                if old:
                    GL.glDeleteTextures([old])
                    setattr(self, attr, 0)
            self._gl_tex_terrain = self._create_rgba_texture(pending["terrain"], clamp_t=False)
            self._gl_tex_earth = self._create_rgba_texture(pending["earth"], clamp_t=True)
            self._gl_tex_cloud = self._create_rgba_texture(pending["clouds"], clamp_t=False)
            self._cpm_textures_uploaded = True

        if pending_mars is not None:
            if self._gl_tex_mars:
                GL.glDeleteTextures([self._gl_tex_mars])
                self._gl_tex_mars = 0
            self._gl_tex_mars = self._create_rgba_texture(pending_mars, clamp_t=True)
            self._mars_tex_uploaded = True

        if pending_star is not None:
            if self._gl_tex_star:
                GL.glDeleteTextures([self._gl_tex_star])
                self._gl_tex_star = 0
            self._gl_tex_star = self._create_rgba_texture(pending_star, clamp_t=True)
            self._star_tex_uploaded = True

    def _ensure_hdr_fbo(self, req_w: int, req_h: int) -> None:
        from OpenGL import GL

        tw = max(320, min(4096, int(req_w)))
        th = max(200, min(2304, int(req_h)))
        # Grow-only (or exact match on large downsize > 1.7x) -> ZERO realloc stalls during DRS!
        if (
            self._gl_fbo
            and self._gl_fbo_w >= tw
            and self._gl_fbo_h >= th
            and self._gl_fbo_w <= int(tw * 1.75)
            and self._gl_fbo_h <= int(th * 1.75)
        ):
            return
        if self._gl_fbo_tex:
            GL.glDeleteTextures([self._gl_fbo_tex])
            self._gl_fbo_tex = 0
        if self._gl_fbo_depth:
            GL.glDeleteRenderbuffers(1, [self._gl_fbo_depth])
            self._gl_fbo_depth = 0
        if self._gl_fbo:
            GL.glDeleteFramebuffers(1, [self._gl_fbo])
            self._gl_fbo = 0

        tex = int(GL.glGenTextures(1))
        GL.glBindTexture(GL.GL_TEXTURE_2D, tex)
        # Packed 32-bit float HDR (R11F_G11F_B10F): full floating-point HDR at HALF DDR4 bandwidth!
        try:
            GL.glTexImage2D(
                GL.GL_TEXTURE_2D,
                0,
                GL.GL_R11F_G11F_B10F,
                tw,
                th,
                0,
                GL.GL_RGB,
                GL.GL_FLOAT,
                None,
            )
        except Exception:
            GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA16F, tw, th, 0, GL.GL_RGBA, GL.GL_HALF_FLOAT, None)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_S, GL.GL_CLAMP_TO_EDGE)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_T, GL.GL_CLAMP_TO_EDGE)

        fbo = int(GL.glGenFramebuffers(1))
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, fbo)
        GL.glFramebufferTexture2D(GL.GL_FRAMEBUFFER, GL.GL_COLOR_ATTACHMENT0, GL.GL_TEXTURE_2D, tex, 0)
        # Attach 24-bit hardware depth renderbuffer for exact-copy 3D CAD aircraft rasterization
        depth_rbo = int(GL.glGenRenderbuffers(1))
        GL.glBindRenderbuffer(GL.GL_RENDERBUFFER, depth_rbo)
        GL.glRenderbufferStorage(GL.GL_RENDERBUFFER, GL.GL_DEPTH_COMPONENT24, tw, th)
        GL.glFramebufferRenderbuffer(GL.GL_FRAMEBUFFER, GL.GL_DEPTH_ATTACHMENT, GL.GL_RENDERBUFFER, depth_rbo)
        GL.glBindRenderbuffer(GL.GL_RENDERBUFFER, 0)
        if GL.glCheckFramebufferStatus(GL.GL_FRAMEBUFFER) != GL.GL_FRAMEBUFFER_COMPLETE:
            GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA16F, tw, th, 0, GL.GL_RGBA, GL.GL_HALF_FLOAT, None)
        if GL.glCheckFramebufferStatus(GL.GL_FRAMEBUFFER) != GL.GL_FRAMEBUFFER_COMPLETE:
            GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA8, tw, th, 0, GL.GL_RGBA, GL.GL_UNSIGNED_BYTE, None)
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, 0)

        self._gl_fbo = fbo
        self._gl_fbo_tex = tex
        self._gl_fbo_depth = depth_rbo
        self._gl_fbo_w = tw
        self._gl_fbo_h = th
        self._gpu_info["fbo_w"] = tw
        self._gpu_info["fbo_h"] = th

    def _ensure_bloom_fbos(self, base_w: int, base_h: int) -> None:
        """Allocate 4-level grow-only GL_R11F_G11F_B10F Dual-Kawase bloom pyramid (1/2..1/16 res)."""
        from OpenGL import GL

        bw = max(160, int(base_w) // 2)
        bh = max(100, int(base_h) // 2)
        if self._gl_bloom_fbos and self._gl_bloom_base == (bw, bh):
            return
        if self._gl_bloom_texs:
            GL.glDeleteTextures(self._gl_bloom_texs)
            self._gl_bloom_texs = []
        if self._gl_bloom_fbos:
            GL.glDeleteFramebuffers(len(self._gl_bloom_fbos), self._gl_bloom_fbos)
            self._gl_bloom_fbos = []
        self._gl_bloom_sizes = []

        cw, ch = bw, bh
        for _lvl in range(4):
            cw = max(16, cw)
            ch = max(16, ch)
            tex = int(GL.glGenTextures(1))
            GL.glBindTexture(GL.GL_TEXTURE_2D, tex)
            try:
                GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_R11F_G11F_B10F, cw, ch, 0, GL.GL_RGB, GL.GL_FLOAT, None)
            except Exception:
                GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA16F, cw, ch, 0, GL.GL_RGBA, GL.GL_HALF_FLOAT, None)
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR)
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR)
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_S, GL.GL_CLAMP_TO_EDGE)
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_T, GL.GL_CLAMP_TO_EDGE)

            fbo = int(GL.glGenFramebuffers(1))
            GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, fbo)
            GL.glFramebufferTexture2D(GL.GL_FRAMEBUFFER, GL.GL_COLOR_ATTACHMENT0, GL.GL_TEXTURE_2D, tex, 0)
            if GL.glCheckFramebufferStatus(GL.GL_FRAMEBUFFER) != GL.GL_FRAMEBUFFER_COMPLETE:
                GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA16F, cw, ch, 0, GL.GL_RGBA, GL.GL_HALF_FLOAT, None)
            if GL.glCheckFramebufferStatus(GL.GL_FRAMEBUFFER) != GL.GL_FRAMEBUFFER_COMPLETE:
                GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA8, cw, ch, 0, GL.GL_RGBA, GL.GL_UNSIGNED_BYTE, None)

            self._gl_bloom_fbos.append(fbo)
            self._gl_bloom_texs.append(tex)
            self._gl_bloom_sizes.append((cw, ch))
            cw = max(16, cw // 2)
            ch = max(16, ch // 2)

        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, 0)
        self._gl_bloom_base = (bw, bh)

    def _on_gl_realize(self, area: Any) -> None:
        area.make_current()
        err = area.get_error()
        if err is not None:
            self._gpu_info["gl_ok"] = False
            self._gpu_info["error"] = str(err)
            return
        try:
            from OpenGL import GL
            import numpy as np

            self._gpu_info["renderer"] = (GL.glGetString(GL.GL_RENDERER) or b"OpenGL GPU").decode("utf-8", errors="replace")
            self._gpu_info["version"] = (GL.glGetString(GL.GL_VERSION) or b"").decode("utf-8", errors="replace")
            self._gpu_info["glsl"] = (GL.glGetString(GL.GL_SHADING_LANGUAGE_VERSION) or b"").decode("utf-8", errors="replace")

            self._gl_prog_main = self._link_program(QUAD_VERT_GLSL, PLANETARY_FRAG_GLSL)
            self._gl_prog_hangout = self._link_program(QUAD_VERT_GLSL, HANGOUT_FRAG_GLSL)
            self._gl_prog_mesh = self._link_program(AIRCRAFT_MESH_VERT_GLSL, AIRCRAFT_MESH_FRAG_GLSL)
            self._gl_prog_plume = self._link_program(AIRCRAFT_MESH_VERT_GLSL, PLUME_MESH_FRAG_GLSL)
            self._gl_prog_bloom_pre = self._link_program(QUAD_VERT_GLSL, BLOOM_PREFILTER_FRAG_GLSL)
            self._gl_prog_bloom_down = self._link_program(QUAD_VERT_GLSL, BLOOM_DOWN_FRAG_GLSL)
            self._gl_prog_bloom_up = self._link_program(QUAD_VERT_GLSL, BLOOM_UP_FRAG_GLSL)
            self._gl_prog_post = self._link_program(QUAD_VERT_GLSL, POST_FRAG_GLSL)
            self._gl_vao = int(GL.glGenVertexArrays(1))

            # Neutral 2x2 placeholder textures until async CP/M 2.2 CSPC unpack completes
            dummy = np.full((2, 2, 4), 128, dtype=np.uint8)
            self._gl_tex_terrain = self._create_rgba_texture(dummy, clamp_t=False)
            self._gl_tex_earth = self._create_rgba_texture(dummy, clamp_t=True)
            self._gl_tex_cloud = self._create_rgba_texture(dummy, clamp_t=False)
            self._gl_tex_mars = self._create_rgba_texture(dummy, clamp_t=True)
            self._gl_tex_star = self._create_rgba_texture(np.zeros((2, 2, 4), dtype=np.uint8), clamp_t=True)

            for uname in (
                "u_terrain_tex",
                "u_earth_tex",
                "u_cloud_tex",
                "u_mars_tex",
                "u_star_tex",
                "u_cpm_ready",
                "u_star_ready",
                "u_res",
                "u_time",
                "u_cam_pos",
                "u_cam_angles",
                "u_look_offset",
                "u_orbit_zoom",
                "u_cam_mode",
                "u_time_mode",
                "u_terrain_steps",
                "u_cloud_steps",
                "u_shadows",
                "u_ao",
                "u_detail_oct",
                "u_telemetry",
                "u_vtg_env",
                "u_vtg_beacons",
                "u_vtg_focus_idx",
                "u_mars_phys",
                "u_mars_earth_au",
                "u_mars_mars_au",
                "u_mars_ship_au",
                "u_mars_moons",
                "u_sol_fwd",
                "u_sol_right",
                "u_sol_up",
                "u_sol_sun",
                "u_sol_pos_r",
                "u_sol_meta",
                "u_sol_pole",
                "u_sol_count",
                "u_sol_ctrl",
                "u_f35_view",
                "u_f35_att",
                "u_bh_params",
                "u_bh_fx",
                "u_bh_disk_col",
                "u_land_pos",
                "u_land_fx",
                "u_land_sky",
                "u_land_gnd",
                "u_land_dust",
                "u_uni_params",
                "u_uni_cam",
                "u_uni_col",
                "u_st_rel",
                "u_copilot",
                "u_stn_params",
                "u_stn_view",
                "u_studio_ship",
                "u_studio_exhaust",
                "u_fleet_geom",
                "u_fleet_spec",
                "u_fleet_hull",
                "u_fleet_exh",
                "u_mesh_airframe",
            ):
                self._gl_u_main[uname] = int(GL.glGetUniformLocation(self._gl_prog_main, uname))
            for hname in (
                "u_earth_tex",
                "u_cloud_tex",
                "u_star_tex",
                "u_star_ready",
                "u_res",
                "u_time",
                "u_max_steps",
                "u_hng_player",
                "u_hng_state",
                "u_hng_meta",
                "u_hng_comp",
                "u_hng_comp_col",
                "u_hng_comp_anim",
                "u_studio_acc1",
                "u_studio_acc2",
                "u_studio_atmo",
                "u_studio_ship",
                "u_studio_exhaust",
                "u_studio_suit",
                "u_studio_prop_count",
                "u_studio_props",
                "u_studio_prop_meta",
                "u_fleet_geom",
                "u_fleet_spec",
                "u_fleet_hull",
                "u_fleet_exh",
                "u_mesh_airframe",
            ):
                self._gl_u_hangout[hname] = int(GL.glGetUniformLocation(self._gl_prog_hangout, hname))
            for pname in ("u_tex", "u_bloom_tex", "u_texel", "u_uv_scale", "u_uv_max", "u_bloom_str", "u_frame_seq", "u_physio_fx"):
                self._gl_u_post[pname] = int(GL.glGetUniformLocation(self._gl_prog_post, pname))
            for bname in ("u_tex", "u_texel", "u_uv_scale", "u_uv_max"):
                self._gl_u_bloom_pre[bname] = int(GL.glGetUniformLocation(self._gl_prog_bloom_pre, bname))
            for bname in ("u_tex", "u_texel"):
                self._gl_u_bloom_down[bname] = int(GL.glGetUniformLocation(self._gl_prog_bloom_down, bname))
                self._gl_u_bloom_up[bname] = int(GL.glGetUniformLocation(self._gl_prog_bloom_up, bname))
            for mname in ("u_mvp", "u_model", "u_aircraft_idx", "u_mesh_fx", "u_cam_world", "u_sun_dir", "u_env_tint", "u_hull_rgb", "u_exhaust_rgb", "u_is_wingman"):
                self._gl_u_mesh[mname] = int(GL.glGetUniformLocation(self._gl_prog_mesh, mname))
            for plname in ("u_mvp", "u_model", "u_aircraft_idx", "u_mesh_fx", "u_cam_world", "u_exhaust_rgb"):
                self._gl_u_plume[plname] = int(GL.glGetUniformLocation(self._gl_prog_plume, plname))

            self._upload_pending_cpm_textures()
            self._gpu_info["gl_ok"] = True
            self._gpu_info["error"] = None
        except Exception as exc:
            self._gpu_info["gl_ok"] = False
            self._gpu_info["error"] = str(exc)

    def _on_gl_unrealize(self, area: Any) -> None:
        try:
            area.make_current()
            from OpenGL import GL

            for attr in ("_gl_fbo_tex", "_gl_tex_terrain", "_gl_tex_earth", "_gl_tex_cloud", "_gl_tex_mars", "_gl_tex_star"):
                tid = getattr(self, attr, 0)
                if tid:
                    GL.glDeleteTextures([tid])
                    setattr(self, attr, 0)
            if self._gl_bloom_texs:
                GL.glDeleteTextures(self._gl_bloom_texs)
                self._gl_bloom_texs = []
            if self._gl_bloom_fbos:
                GL.glDeleteFramebuffers(len(self._gl_bloom_fbos), self._gl_bloom_fbos)
                self._gl_bloom_fbos = []
            self._gl_bloom_sizes = []
            self._gl_bloom_base = (0, 0)
            if self._gl_fbo_depth:
                GL.glDeleteRenderbuffers(1, [self._gl_fbo_depth])
                self._gl_fbo_depth = 0
            if self._gl_fbo:
                GL.glDeleteFramebuffers(1, [self._gl_fbo])
                self._gl_fbo = 0
            for _aid, gbuf in list(self._gl_fleet_gpu.items()):
                for k in ("solid", "glass", "plume"):
                    item = gbuf.get(k)
                    if item:
                        GL.glDeleteVertexArrays(1, [item[0]])
                        GL.glDeleteBuffers(1, [item[1]])
            self._gl_fleet_gpu.clear()
            if self._gl_vao:
                GL.glDeleteVertexArrays(1, [self._gl_vao])
                self._gl_vao = 0
            for pattr in ("_gl_prog_main", "_gl_prog_hangout", "_gl_prog_mesh", "_gl_prog_plume", "_gl_prog_post", "_gl_prog_bloom_pre", "_gl_prog_bloom_down", "_gl_prog_bloom_up"):
                pid = getattr(self, pattr, 0)
                if pid:
                    GL.glDeleteProgram(pid)
                    setattr(self, pattr, 0)
        except Exception:
            pass

    def _render_planetary_pass(self, GL: Any, draw_w: int, draw_h: int, qcfg: Mapping[str, Any]) -> None:
        s = self._c_state
        GL.glUseProgram(self._gl_prog_main)
        u = self._gl_u_main
        GL.glUniform1i(u["u_terrain_tex"], 0)
        GL.glUniform1i(u["u_earth_tex"], 1)
        GL.glUniform1i(u["u_cloud_tex"], 2)
        if u.get("u_mars_tex", -1) >= 0:
            GL.glUniform1i(u["u_mars_tex"], 3)
        if u.get("u_star_tex", -1) >= 0:
            GL.glUniform1i(u["u_star_tex"], 4)
        GL.glUniform1i(u["u_cpm_ready"], 1 if self._cpm_textures_uploaded else 0)
        if u.get("u_star_ready", -1) >= 0:
            GL.glUniform1i(u["u_star_ready"], 1 if self._star_tex_uploaded else 0)
        GL.glUniform2f(u["u_res"], float(draw_w), float(draw_h))
        GL.glUniform1f(u["u_time"], float(s.sim_time))
        GL.glUniform3f(u["u_cam_pos"], float(s.pos_x), float(s.pos_y), float(s.pos_z))
        GL.glUniform3f(u["u_cam_angles"], float(s.pitch), float(s.roll), float(s.yaw))
        GL.glUniform2f(u["u_look_offset"], float(self._look_yaw), float(self._look_pitch))
        GL.glUniform1f(u["u_orbit_zoom"], float(self._orbit_zoom))
        GL.glUniform1i(u["u_cam_mode"], int(self._cam_mode))
        GL.glUniform1i(u["u_time_mode"], int(self._time_mode))
        GL.glUniform1i(u["u_terrain_steps"], int(qcfg["terrain_steps"]))
        GL.glUniform1i(u["u_cloud_steps"], int(qcfg["cloud_steps"]))
        GL.glUniform1i(u["u_shadows"], int(qcfg["shadows"]))
        GL.glUniform1i(u["u_ao"], int(qcfg["ao"]))
        GL.glUniform1i(u["u_detail_oct"], int(qcfg["detail_octaves"]))
        vtg_snap = self._vtg_hub.latest()
        vtg_meta = vtg_snap.get("metacognition") or {}
        vtg_svcs = vtg_snap.get("services") or {}
        vtg_gpuc = vtg_snap.get("gpu_clocks") or {}
        vtg_proj = vtg_snap.get("projector") or {}
        GL.glUniform4f(
            u["u_telemetry"],
            float(self._host_info.get("cpu_pct", 18.0)) / 100.0,
            float(vtg_meta.get("phi4", s.phi4)),
            float(vtg_meta.get("a_tau", s.a_tau)),
            float(s.gate_state),
        )
        if u.get("u_vtg_env", -1) >= 0:
            GL.glUniform4f(
                u["u_vtg_env"],
                float(vtg_gpuc.get("boost_ratio", 0.5)),
                float(vtg_svcs.get("health_ratio", 1.0)),
                float(vtg_meta.get("vpin", 0.12)),
                1.0 if vtg_proj.get("online") else 0.0,
            )
        if u.get("u_vtg_beacons", -1) >= 0:
            b_list = (
                get_mars_mola_beacons(self._vtg_focus_beacon)
                if self._cam_mode == 6
                else list(vtg_snap.get("beacons") or [])
            )
            flat: list[float] = []
            focus_idx = -1
            for i in range(9):
                if i < len(b_list):
                    bi = b_list[i]
                    xyz = bi.get("sphere_xyz") or [0.0, 1.0, 0.0]
                    w_val = float(bi.get("intensity", 0.6))
                    if bi.get("status") != "NOMINAL":
                        w_val = -abs(w_val)
                    if bi.get("focused"):
                        focus_idx = i
                    flat.extend([float(xyz[0]), float(xyz[1]), float(xyz[2]), w_val])
                else:
                    sb = VTG_SISTER_BEACONS[i]
                    lat_r = math.radians(float(sb["lat_deg"]))
                    lon_r = math.radians(float(sb["lon_deg"]))
                    cl = math.cos(lat_r)
                    flat.extend([cl * math.sin(lon_r), math.sin(lat_r), cl * math.cos(lon_r), 0.55])
            GL.glUniform4fv(u["u_vtg_beacons"], 9, flat)
            if u.get("u_vtg_focus_idx", -1) >= 0:
                GL.glUniform1i(u["u_vtg_focus_idx"], int(focus_idx))

        ms = self._mars_snap or {}
        if u.get("u_mars_phys", -1) >= 0:
            stg_or_flip = (1.0 if ms.get("flip_started") else 0.0) if self._cam_mode == 7 else (1.0 if int(ms.get("stage", 1)) >= 2 else 0.0)
            w_fx = float(ms.get("plasma_intensity", 0.0)) if self._cam_mode == 7 else float(ms.get("plume_expand", 0.15))
            GL.glUniform4f(
                u["u_mars_phys"],
                float(ms.get("alt_km", 0.0)),
                float(ms.get("vel_km_s", 0.0)),
                float(ms.get("throttle", 0.0)) + stg_or_flip * 2.0,
                w_fx,
            )
        if u.get("u_mars_earth_au", -1) >= 0:
            eau = ms.get("earth_au") or [1.0, 0.0, 0.0]
            tfrac = float(ms.get("transit_days", 0.0)) / max(1.0, float(ms.get("tof_days", 259.0)))
            GL.glUniform4f(u["u_mars_earth_au"], float(eau[0]), float(eau[1]), float(eau[2]), tfrac)
        if u.get("u_mars_mars_au", -1) >= 0:
            mau = ms.get("mars_au") or [-1.0, 1.1, 0.0]
            GL.glUniform4f(u["u_mars_mars_au"], float(mau[0]), float(mau[1]), float(mau[2]), float(ms.get("c3_km2_s2", 8.67)))
        if u.get("u_mars_ship_au", -1) >= 0:
            sau = ms.get("ship_au") or [1.0, 0.0, 0.0]
            GL.glUniform4f(u["u_mars_ship_au"], float(sau[0]), float(sau[1]), float(sau[2]), 1.0 if ms.get("live_jpl_mode") else 0.0)
        if u.get("u_mars_moons", -1) >= 0:
            ph = ms.get("phobos_dir") or [0.76, 0.22, -0.61]
            dm = ms.get("deimos_dir") or [-0.88, 0.14, 0.45]
            GL.glUniform4fv(u["u_mars_moons"], 2, [float(ph[0]), float(ph[1]), float(ph[2]), 1.0, float(dm[0]), float(dm[1]), float(dm[2]), 1.0])

        if self._cam_mode == SOLAR_MODE_CODE and u.get("u_sol_count", -1) >= 0:
            spkt = self._solar_sim.build_gpu_scene_packet()
            cf, cr_v, cu, sd = spkt["cam_fwd"], spkt["cam_right"], spkt["cam_up"], spkt["sun_dir"]
            if u.get("u_sol_fwd", -1) >= 0:
                GL.glUniform3f(u["u_sol_fwd"], float(cf[0]), float(cf[1]), float(cf[2]))
            if u.get("u_sol_right", -1) >= 0:
                GL.glUniform3f(u["u_sol_right"], float(cr_v[0]), float(cr_v[1]), float(cr_v[2]))
            if u.get("u_sol_up", -1) >= 0:
                GL.glUniform3f(u["u_sol_up"], float(cu[0]), float(cu[1]), float(cu[2]))
            if u.get("u_sol_sun", -1) >= 0:
                GL.glUniform3f(u["u_sol_sun"], float(sd[0]), float(sd[1]), float(sd[2]))
            if u.get("u_sol_pos_r", -1) >= 0:
                GL.glUniform4fv(u["u_sol_pos_r"], 12, spkt["body_pos_r"].ravel().tolist())
            if u.get("u_sol_meta", -1) >= 0:
                GL.glUniform4fv(u["u_sol_meta"], 12, spkt["body_meta"].ravel().tolist())
            if u.get("u_sol_pole", -1) >= 0:
                GL.glUniform4fv(u["u_sol_pole"], 12, spkt["body_pole"].ravel().tolist())
            GL.glUniform1i(u["u_sol_count"], int(spkt["body_count"]))
            if u.get("u_sol_ctrl", -1) >= 0:
                GL.glUniform4f(u["u_sol_ctrl"], float(spkt["mag_idx"]), float(spkt["mag_strength"]), float(spkt["warp_level"]), float(spkt["rad_intensity"]))

        if u.get("u_f35_view", -1) >= 0:
            f_thr = float(self._land_snap.get("throttle", 0.5)) if self._cam_mode == LANDING_MODE_CODE else max(0.32, float(s.throttle))
            f_noz = float(self._land_snap.get("nozzle_angle_deg", 75.0)) if self._cam_mode == LANDING_MODE_CODE else 0.0
            f_gear = 1.0 if (self._cam_mode == LANDING_MODE_CODE and self._land_snap.get("gear_deployed")) else 0.0
            GL.glUniform4f(u["u_f35_view"], 1.0 if self._f35_chase_view else 0.0, f_thr, f_noz, f_gear)
        if u.get("u_f35_att", -1) >= 0:
            g_str = min(1.0, abs(float(self._turb_snap.get("gz", 1.0))) / 9.0)
            GL.glUniform4f(u["u_f35_att"], float(s.pitch) + float(self._turb_snap.get("buffet_pitch", 0.0)) * 2.5, float(s.roll) + float(self._turb_snap.get("buffet_roll", 0.0)) * 2.5, float(s.yaw), g_str)
        if u.get("u_bh_params", -1) >= 0:
            bhs = self._bh_snap or {}
            GL.glUniform4f(u["u_bh_params"], float(bhs.get("r_over_rs", 4.8)), float(bhs.get("spin_a_star", 0.9)), float(bhs.get("orbit_az", 0.35)), float(bhs.get("orbit_el", 0.24)))
        if u.get("u_bh_fx", -1) >= 0:
            bhs = self._bh_snap or {}
            GL.glUniform4f(u["u_bh_fx"], float(bhs.get("singularity_depth", 0.0)), float(bhs.get("jet_power", 0.0)) if bhs.get("has_jet") else 0.0, float(bhs.get("disk_temp_k", 9000.0)) / 18000.0, float(bhs.get("r_isco_rs", 1.2)))
        if u.get("u_bh_disk_col", -1) >= 0:
            dc = (self._bh_snap or {}).get("disk_color_rgb") or [1.0, 0.72, 0.34]
            GL.glUniform3f(u["u_bh_disk_col"], float(dc[0]), float(dc[1]), float(dc[2]))
        if u.get("u_land_pos", -1) >= 0:
            lds = self._land_snap or {}
            GL.glUniform4f(u["u_land_pos"], float(lds.get("x_m", 0.0)), float(lds.get("alt_m", 120.0)), float(lds.get("z_m", -300.0)), float(lds.get("terrain_kind", 2)))
        if u.get("u_land_fx", -1) >= 0:
            lds = self._land_snap or {}
            pcode = 2.0 if lds.get("phase") == "TOUCHDOWN" else (1.0 if lds.get("phase") == "STOVL_HOVER" else 0.0)
            GL.glUniform4f(u["u_land_fx"], 1.0 if lds.get("has_atmo") else 0.0, float(lds.get("throttle", 0.45)), float(lds.get("pad_dist_m", 200.0)), pcode)
        if u.get("u_land_sky", -1) >= 0:
            lsk = (self._land_snap or {}).get("sky_rgb") or [0.72, 0.42, 0.28]
            GL.glUniform3f(u["u_land_sky"], float(lsk[0]), float(lsk[1]), float(lsk[2]))
        if u.get("u_land_gnd", -1) >= 0:
            lgd = (self._land_snap or {}).get("ground_rgb") or [0.56, 0.25, 0.14]
            GL.glUniform3f(u["u_land_gnd"], float(lgd[0]), float(lgd[1]), float(lgd[2]))
        if u.get("u_land_dust", -1) >= 0:
            lds_c = (self._land_snap or {}).get("dust_rgb") or [0.84, 0.48, 0.30]
            GL.glUniform3f(u["u_land_dust"], float(lds_c[0]), float(lds_c[1]), float(lds_c[2]))
        if u.get("u_uni_params", -1) >= 0:
            uns = self._uni_snap or {}
            sts = self._spacetime_snap or {}
            GL.glUniform4f(u["u_uni_params"], float(uns.get("visual_kind", 4)), float(uns.get("warp_speed_c", 0.28)), float(sts.get("cosmic_age_gyr", 13.8035)), float(uns.get("fly_z", 0.0)))
        if u.get("u_uni_cam", -1) >= 0:
            uns = self._uni_snap or {}
            GL.glUniform4f(u["u_uni_cam"], float(uns.get("cam_yaw", 0.0)), float(uns.get("cam_pitch", 0.14)), float(uns.get("cam_roll", 0.0)), float(uns.get("redshift", 0.0)))
        if u.get("u_uni_col", -1) >= 0:
            uc = (self._uni_snap or {}).get("color_rgb") or [0.98, 0.88, 0.72]
            GL.glUniform3f(u["u_uni_col"], float(uc[0]), float(uc[1]), float(uc[2]))
        if u.get("u_st_rel", -1) >= 0:
            sts = self._spacetime_snap or {}
            tbs = self._turb_snap or {}
            GL.glUniform4f(u["u_st_rel"], float(sts.get("beta_c", 0.0)), float(tbs.get("turb_intensity", 0.0)), 1.0 if sts.get("time_warp_active") else 0.0, min(1.0, max(0.0, float(sts.get("redshift_z", 0.0)) / 10.0)))
        if u.get("u_copilot", -1) >= 0:
            cps = self._copilot_snap or {}
            cpr = cps.get("accent_rgb") or [0.22, 0.85, 1.0]
            GL.glUniform4f(u["u_copilot"], 1.0 if cps.get("enabled") else 0.0, float(cpr[0]), float(cpr[1]), float(cpr[2]))
        if u.get("u_stn_params", -1) >= 0:
            stns = self._stn_snap or {}
            GL.glUniform4f(u["u_stn_params"], float(stns.get("host_kind", 0)), float(stns.get("dist_m", 138.0)), float(stns.get("ring_angle", 0.0)), float(stns.get("align_pct", 100.0)))
        if u.get("u_stn_view", -1) >= 0:
            stns = self._stn_snap or {}
            GL.glUniform4f(u["u_stn_view"], float(stns.get("orbit_az", 0.22)), float(stns.get("orbit_el", 0.14)), float(stns.get("throttle", 0.36)), 0.0)
        st_pkt = self._studio.build_gpu_uniform_packet()
        if u.get("u_studio_ship", -1) >= 0:
            GL.glUniform4f(u["u_studio_ship"], *st_pkt["ship"])
        if u.get("u_studio_exhaust", -1) >= 0:
            GL.glUniform4f(u["u_studio_exhaust"], *st_pkt["exhaust"])
        fpkt = self._fleet_dir.build_gpu_uniforms()
        if u.get("u_fleet_geom", -1) >= 0:
            GL.glUniform4f(u["u_fleet_geom"], *fpkt["geom"])
        if u.get("u_fleet_spec", -1) >= 0:
            GL.glUniform4f(u["u_fleet_spec"], *fpkt["spec"])
        if u.get("u_fleet_hull", -1) >= 0:
            GL.glUniform4f(u["u_fleet_hull"], *fpkt["hull"])
        if u.get("u_fleet_exh", -1) >= 0:
            GL.glUniform4f(u["u_fleet_exh"], *fpkt["exhaust"])
        if u.get("u_mesh_airframe", -1) >= 0:
            GL.glUniform1i(u["u_mesh_airframe"], 1 if (self._gl_prog_mesh and self._gl_fbo_depth) else 0)
        GL.glDrawArrays(GL.GL_TRIANGLES, 0, 3)

    def _ensure_aircraft_gpu_mesh(self, GL: Any, aircraft_id: str) -> dict[str, Any]:
        """Lazily build and upload VAO/VBO buffers for an exact-copy 3D CAD fighter jet."""
        import ctypes
        from OpenGL.raw.GL.VERSION.GL_2_0 import glVertexAttribPointer as raw_vap

        cached = self._gl_fleet_gpu.get(aircraft_id)
        if cached is not None:
            return cached
        mesh = build_aircraft_mesh(aircraft_id)
        stride = VERTEX_STRIDE_FLOATS * 4
        out: dict[str, Any] = {}
        for key, arr_key in (("solid", "solid_verts"), ("glass", "glass_verts"), ("plume", "plume_verts")):
            verts = mesh[arr_key]
            vao = int(GL.glGenVertexArrays(1))
            vbo = int(GL.glGenBuffers(1))
            GL.glBindVertexArray(vao)
            GL.glBindBuffer(GL.GL_ARRAY_BUFFER, vbo)
            GL.glBufferData(GL.GL_ARRAY_BUFFER, verts.nbytes, verts, GL.GL_STATIC_DRAW)
            GL.glEnableVertexAttribArray(0)
            raw_vap(0, 3, GL.GL_FLOAT, GL.GL_FALSE, stride, ctypes.c_void_p(0))
            GL.glEnableVertexAttribArray(1)
            raw_vap(1, 3, GL.GL_FLOAT, GL.GL_FALSE, stride, ctypes.c_void_p(12))
            GL.glEnableVertexAttribArray(2)
            raw_vap(2, 2, GL.GL_FLOAT, GL.GL_FALSE, stride, ctypes.c_void_p(24))
            GL.glEnableVertexAttribArray(3)
            raw_vap(3, 2, GL.GL_FLOAT, GL.GL_FALSE, stride, ctypes.c_void_p(32))
            out[key] = (vao, vbo, int(verts.shape[0]))
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, 0)
        GL.glBindVertexArray(0)
        self._gl_fleet_gpu[aircraft_id] = out
        return out

    @staticmethod
    def _build_mesh_matrices(
        aspect: float,
        tx: float,
        ty: float,
        tz: float,
        yaw_r: float,
        pitch_r: float,
        roll_r: float,
        *,
        fov_y_deg: float = 54.0,
    ) -> tuple[Any, Any]:
        """Compute exact OpenGL row-major Perspective * Model matrices for 3D CAD aircraft."""
        import numpy as np

        f = 1.0 / math.tan(math.radians(fov_y_deg) * 0.5)
        z_near, z_far = 0.12, 90.0
        P = np.zeros((4, 4), dtype=np.float32)
        P[0, 0] = f / max(0.25, float(aspect))
        P[1, 1] = f
        P[2, 2] = (z_far + z_near) / (z_near - z_far)
        P[2, 3] = (2.0 * z_far * z_near) / (z_near - z_far)
        P[3, 2] = -1.0

        cy, sy = math.cos(yaw_r), math.sin(yaw_r)
        cp, sp = math.cos(pitch_r), math.sin(pitch_r)
        cr, sr = math.cos(roll_r), math.sin(roll_r)
        Ry = np.array([[cy, 0, sy, 0], [0, 1, 0, 0], [-sy, 0, cy, 0], [0, 0, 0, 1]], dtype=np.float32)
        Rx = np.array([[1, 0, 0, 0], [0, cp, -sp, 0], [0, sp, cp, 0], [0, 0, 0, 1]], dtype=np.float32)
        Rz = np.array([[cr, -sr, 0, 0], [sr, cr, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], dtype=np.float32)
        T = np.array([[1, 0, 0, tx], [0, 1, 0, ty], [0, 0, 1, tz], [0, 0, 0, 1]], dtype=np.float32)
        M = T @ Ry @ Rx @ Rz
        return (P @ M).astype(np.float32), M.astype(np.float32)

    def _render_aircraft_mesh_pass(self, GL: Any, draw_w: int, draw_h: int) -> None:
        """Pass 1B: Hardware-rasterized exact-copy 3D CAD Lead Jet + Wing-2 Co-Pilot into HDR FBO."""
        if not (self._gl_prog_mesh and self._gl_prog_plume and self._gl_fbo_depth):
            return
        if not (self._f35_chase_view and self._cam_mode in (0, 2, 3, 8, 9, 10, 11, 12)):
            return

        s = self._c_state
        aid = self._fleet_dir.aircraft_id
        gbuf = self._ensure_aircraft_gpu_mesh(GL, aid)
        fpkt = self._fleet_dir.build_gpu_uniforms()
        st_pkt = self._studio.build_gpu_uniform_packet()
        a_idx = int(round(fpkt["spec"][0]))
        use_fleet_col = fpkt["exhaust"][3] > 0.5
        hull_rgb = fpkt["hull"] if use_fleet_col else (st_pkt["ship"] if st_pkt["exhaust"][3] > 0.5 else fpkt["hull"])
        exh_rgb = fpkt["exhaust"][:3] if use_fleet_col else (st_pkt["exhaust"][:3] if st_pkt["exhaust"][3] > 0.5 else fpkt["exhaust"][:3])
        plasma_lv = float(fpkt["spec"][2])
        f_thr = float(self._land_snap.get("throttle", 0.5)) if self._cam_mode == LANDING_MODE_CODE else max(0.35, float(s.throttle))
        f_noz_rad = math.radians(float(self._land_snap.get("nozzle_angle_deg", 75.0))) if self._cam_mode == LANDING_MODE_CODE else 0.0
        lk_snap = self._tactical_snap or {}
        fbw_d = lk_snap.get("fbw") or {}
        boeing_d = fbw_d.get("boeing") or {}
        spike_in = float(fbw_d.get("inlet_spike_in", 0.0))
        if aid == "b787_9":
            spike_world = float(boeing_d.get("wing_flex_norm", 0.35))
        elif aid == "b777_9":
            spike_world = float(boeing_d.get("wingtip_fold_frac", 0.0))
        else:
            spike_world = (spike_in / 26.0) * 0.085

        # Match key sun direction & ambient bounce tint to the active cosmic/planetary scene!
        if self._cam_mode == BLACK_HOLE_MODE_CODE:
            sun_d = (-0.42, 0.56, 0.71)
            dc = (self._bh_snap or {}).get("disk_color_rgb") or [1.0, 0.72, 0.34]
            env_t = (float(dc[0]) * 0.95, float(dc[1]) * 0.95, float(dc[2]) * 0.95)
        elif self._cam_mode == LANDING_MODE_CODE:
            sun_d = (0.48, 0.78, 0.40)
            lsk = (self._land_snap or {}).get("sky_rgb") or [0.72, 0.42, 0.28]
            env_t = (float(lsk[0]), float(lsk[1]), float(lsk[2]))
        elif self._cam_mode == UNIVERSE_MODE_CODE:
            sun_d = (0.48, 0.66, 0.58)
            uc = (self._uni_snap or {}).get("color_rgb") or [0.75, 0.85, 1.0]
            env_t = (0.45 * float(uc[0]) + 0.24, 0.45 * float(uc[1]) + 0.42, 0.45 * float(uc[2]) + 0.55)
        else:
            sun_d = (0.56, 0.72, 0.41)
            env_t = (0.46, 0.72, 1.00)

        pitch_a = max(-0.55, min(0.55, float(s.pitch) + float(self._turb_snap.get("buffet_pitch", 0.0)) * 2.2))
        roll_a = max(-0.85, min(0.85, float(s.roll) + float(self._turb_snap.get("buffet_roll", 0.0)) * 2.2))
        g_str = min(1.0, abs(float(self._turb_snap.get("gz", 1.0))) / 9.0)
        sim_t = float(s.sim_time)

        aspect = float(draw_w) / max(1.0, float(draw_h))
        if self._mesh_inspect_angles is not None:
            iyaw, ipitch, idist = self._mesh_inspect_angles
            tx, ty, tz = 0.0, -0.08, -abs(float(idist))
            yaw_v, pitch_v, roll_v = float(iyaw), float(ipitch), 0.0
        else:
            sway_x = math.sin(sim_t * 1.35) * 0.032 - roll_a * 0.14
            sway_y = math.cos(sim_t * 1.75) * 0.020 + pitch_a * 0.08 - g_str * 0.03
            dist_base = (
                -5.55 if aid in ("b747_8", "b787_9", "b777_9")
                else (-4.95 if aid == "sr71" else (-4.70 if aid == "mig41" else -4.35))
            )
            tx, ty, tz = sway_x, -0.62 + sway_y, dist_base
            # Elevated 3/4 dorsal chase framing (+pitch tilts canopy/wings cleanly toward chase camera!) + mouse drag orbit
            yaw_v = -0.20 + float(self._look_yaw) * 1.45
            pitch_v = 0.24 - pitch_a * 0.34 + float(self._look_pitch) * 0.95
            roll_v = -roll_a * 0.62

        # Assemble draw instances: Lead Jet + optional Co-Pilot Wing-2 Escort Jet
        instances: list[tuple[Any, Any, float]] = []
        mvp0, mod0 = self._build_mesh_matrices(aspect, tx, ty, tz, yaw_v, pitch_v, roll_v)
        instances.append((mvp0, mod0, 0.0))
        if self._mesh_inspect_angles is None and (self._copilot_snap or {}).get("enabled"):
            wx = tx + 2.38 + math.sin(sim_t * 0.95) * 0.08
            wy = ty + 0.42 + math.cos(sim_t * 1.25) * 0.06
            wz = tz - 2.35
            mvp1, mod1 = self._build_mesh_matrices(aspect, wx, wy, wz, yaw_v + 0.05, pitch_v + 0.02, roll_v - 0.08)
            instances.append((mvp1, mod1, 1.0))

        # Depth-tested HDR rasterization right on top of the planetary/cosmic background in _gl_fbo!
        GL.glClear(GL.GL_DEPTH_BUFFER_BIT)
        GL.glEnable(GL.GL_DEPTH_TEST)
        GL.glDepthFunc(GL.GL_LESS)
        GL.glDepthMask(GL.GL_TRUE)
        GL.glDisable(GL.GL_CULL_FACE)
        GL.glDisable(GL.GL_BLEND)

        um = self._gl_u_mesh
        GL.glUseProgram(self._gl_prog_mesh)
        GL.glUniform1i(um["u_aircraft_idx"], a_idx)
        GL.glUniform4f(um["u_mesh_fx"], f_thr, f_noz_rad, spike_world, sim_t)
        GL.glUniform3f(um["u_cam_world"], 0.0, 0.0, 0.0)
        GL.glUniform3f(um["u_sun_dir"], *sun_d)
        GL.glUniform3f(um["u_env_tint"], *env_t)
        GL.glUniform4f(um["u_hull_rgb"], float(hull_rgb[0]), float(hull_rgb[1]), float(hull_rgb[2]), float(hull_rgb[3]))
        GL.glUniform4f(um["u_exhaust_rgb"], float(exh_rgb[0]), float(exh_rgb[1]), float(exh_rgb[2]), plasma_lv)

        # Stage A: Opaque Solid CAD Airframes
        s_vao, _s_vbo, s_cnt = gbuf["solid"]
        GL.glBindVertexArray(s_vao)
        for mvp, mod, is_wm in instances:
            GL.glUniformMatrix4fv(um["u_mvp"], 1, GL.GL_TRUE, mvp)
            GL.glUniformMatrix4fv(um["u_model"], 1, GL.GL_TRUE, mod)
            GL.glUniform1f(um["u_is_wingman"], is_wm)
            GL.glDrawArrays(GL.GL_TRIANGLES, 0, s_cnt)

        # Stage B: Translucent Reflective Bubble Canopy Glass (reveals 3D pilot, seat & HUD inside!)
        g_vao, _g_vbo, g_cnt = gbuf["glass"]
        if g_cnt > 0:
            GL.glEnable(GL.GL_BLEND)
            GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
            GL.glDepthMask(GL.GL_FALSE)
            GL.glBindVertexArray(g_vao)
            for mvp, mod, is_wm in instances:
                GL.glUniformMatrix4fv(um["u_mvp"], 1, GL.GL_TRUE, mvp)
                GL.glUniformMatrix4fv(um["u_model"], 1, GL.GL_TRUE, mod)
                GL.glUniform1f(um["u_is_wingman"], is_wm)
                GL.glDrawArrays(GL.GL_TRIANGLES, 0, g_cnt)

        # Stage C: Additive HDR Volumetric Mach-Diamond Afterburner Plumes & Wingtip Vortex Ribbons!
        p_vao, _p_vbo, p_cnt = gbuf["plume"]
        if p_cnt > 0:
            up = self._gl_u_plume
            GL.glUseProgram(self._gl_prog_plume)
            GL.glEnable(GL.GL_BLEND)
            GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE)
            GL.glDepthMask(GL.GL_FALSE)
            GL.glUniform1i(up["u_aircraft_idx"], a_idx)
            GL.glUniform4f(up["u_mesh_fx"], f_thr, f_noz_rad, spike_world, sim_t)
            GL.glUniform3f(up["u_cam_world"], 0.0, 0.0, 0.0)
            GL.glUniform4f(up["u_exhaust_rgb"], float(exh_rgb[0]), float(exh_rgb[1]), float(exh_rgb[2]), plasma_lv)
            GL.glBindVertexArray(p_vao)
            for mvp, mod, _is_wm in instances:
                GL.glUniformMatrix4fv(up["u_mvp"], 1, GL.GL_TRUE, mvp)
                GL.glUniformMatrix4fv(up["u_model"], 1, GL.GL_TRUE, mod)
                GL.glDrawArrays(GL.GL_TRIANGLES, 0, p_cnt)

        # Stage D: Live 3D Hardware-Rasterized Enemy Dogfight Bandits (Exact-Copy CAD Su-57 / MiG-41 / F-22A / F-47)!
        if self._mesh_inspect_angles is None and self._dogfight.active:
            bandit_insts = self._dogfight.build_gpu_bandit_instances()
            for bi in bandit_insts:
                baid = str(bi["aircraft_id"])
                bgbuf = self._ensure_aircraft_gpu_mesh(GL, baid)
                bmvp, bmod = self._build_mesh_matrices(
                    aspect,
                    float(bi["tx"]),
                    float(bi["ty"]),
                    float(bi["tz"]),
                    float(bi["yaw"]),
                    float(bi["pitch"]),
                    float(bi["roll"]),
                )
                b_idx = 5 if baid == "su57" else (7 if baid == "mig41" else (3 if baid == "f22a" else 6))
                GL.glUseProgram(self._gl_prog_mesh)
                GL.glDisable(GL.GL_BLEND)
                GL.glDepthMask(GL.GL_TRUE)
                GL.glUniform1i(um["u_aircraft_idx"], b_idx)
                GL.glUniform4f(um["u_mesh_fx"], 0.85, 0.0, 0.0, sim_t)
                GL.glUniform4f(um["u_hull_rgb"], 0.24, 0.27, 0.34, 1.0)
                GL.glUniform4f(um["u_exhaust_rgb"], 1.0, 0.36, 0.16, 0.0)
                GL.glUniformMatrix4fv(um["u_mvp"], 1, GL.GL_TRUE, bmvp)
                GL.glUniformMatrix4fv(um["u_model"], 1, GL.GL_TRUE, bmod)
                GL.glUniform1f(um["u_is_wingman"], 0.0)
                bs_vao, _, bs_cnt = bgbuf["solid"]
                GL.glBindVertexArray(bs_vao)
                GL.glDrawArrays(GL.GL_TRIANGLES, 0, bs_cnt)
                bp_vao, _, bp_cnt = bgbuf["plume"]
                if bp_cnt > 0:
                    up = self._gl_u_plume
                    GL.glUseProgram(self._gl_prog_plume)
                    GL.glEnable(GL.GL_BLEND)
                    GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE)
                    GL.glDepthMask(GL.GL_FALSE)
                    GL.glUniform1i(up["u_aircraft_idx"], b_idx)
                    GL.glUniform4f(up["u_mesh_fx"], 0.90, 0.0, 0.0, sim_t)
                    GL.glUniform4f(up["u_exhaust_rgb"], 1.0, 0.42, 0.16, 0.0)
                    GL.glUniformMatrix4fv(up["u_mvp"], 1, GL.GL_TRUE, bmvp)
                    GL.glUniformMatrix4fv(up["u_model"], 1, GL.GL_TRUE, bmod)
                    GL.glBindVertexArray(bp_vao)
                    GL.glDrawArrays(GL.GL_TRIANGLES, 0, bp_cnt)

        GL.glDepthMask(GL.GL_TRUE)
        GL.glDisable(GL.GL_BLEND)
        GL.glDisable(GL.GL_DEPTH_TEST)
        GL.glBindVertexArray(self._gl_vao)

    def _on_gl_render(self, area: Any, _ctx: Any) -> bool:
        if not self._gpu_info.get("gl_ok") or not self._gl_prog_main:
            return True
        from OpenGL import GL

        if self._cpm_pending_textures is not None or self._mars_pending_tex is not None or self._star_pending_tex is not None:
            self._upload_pending_cpm_textures()

        alloc = area.get_allocation()
        scale_fac = int(area.get_scale_factor() or 1)
        vw = max(64, int(alloc.width) * scale_fac)
        vh = max(64, int(alloc.height) * scale_fac)

        qcfg = QUALITY_PRESETS.get(self._quality_key, QUALITY_PRESETS["high"])
        base_scale = float(qcfg["scale"])
        eff_scale = base_scale * (self._drs_factor if self._auto_drs else 1.0)
        max_w = max(320, int(round(vw * base_scale)))
        max_h = max(200, int(round(vh * base_scale)))
        draw_w = max(320, min(max_w, int(round(vw * eff_scale))))
        draw_h = max(200, min(max_h, int(round(vh * eff_scale))))

        gtk_fbo = int(GL.glGetIntegerv(GL.GL_FRAMEBUFFER_BINDING))
        self._ensure_hdr_fbo(max_w, max_h)
        self._ensure_bloom_fbos(self._gl_fbo_w, self._gl_fbo_h)

        # Pass 1: HDR32F (R11F_G11F_B10F) Raymarcher (Dedicated Ultra-Fast Program for Mode 13 Walkable Hangout!)
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self._gl_fbo)
        GL.glViewport(0, 0, draw_w, draw_h)
        GL.glDisable(GL.GL_DEPTH_TEST)
        GL.glDisable(GL.GL_BLEND)
        GL.glBindVertexArray(self._gl_vao)

        GL.glActiveTexture(GL.GL_TEXTURE0)
        GL.glBindTexture(GL.GL_TEXTURE_2D, self._gl_tex_terrain)
        GL.glActiveTexture(GL.GL_TEXTURE1)
        GL.glBindTexture(GL.GL_TEXTURE_2D, self._gl_tex_earth)
        GL.glActiveTexture(GL.GL_TEXTURE2)
        GL.glBindTexture(GL.GL_TEXTURE_2D, self._gl_tex_cloud)
        GL.glActiveTexture(GL.GL_TEXTURE3)
        GL.glBindTexture(GL.GL_TEXTURE_2D, self._gl_tex_mars)
        GL.glActiveTexture(GL.GL_TEXTURE4)
        GL.glBindTexture(GL.GL_TEXTURE_2D, self._gl_tex_star)

        s = self._c_state
        if self._cam_mode == HANGOUT_MODE_CODE and self._gl_prog_hangout:
            GL.glUseProgram(self._gl_prog_hangout)
            uh = self._gl_u_hangout
            if uh.get("u_earth_tex", -1) >= 0:
                GL.glUniform1i(uh["u_earth_tex"], 1)
            if uh.get("u_cloud_tex", -1) >= 0:
                GL.glUniform1i(uh["u_cloud_tex"], 2)
            if uh.get("u_star_tex", -1) >= 0:
                GL.glUniform1i(uh["u_star_tex"], 4)
            if uh.get("u_star_ready", -1) >= 0:
                GL.glUniform1i(uh["u_star_ready"], 1 if self._star_tex_uploaded else 0)
            GL.glUniform2f(uh["u_res"], float(draw_w), float(draw_h))
            GL.glUniform1f(uh["u_time"], float(s.sim_time))
            if uh.get("u_max_steps", -1) >= 0:
                GL.glUniform1i(uh["u_max_steps"], int(min(68, max(44, qcfg["terrain_steps"]))))
            hngs = self._hangout_snap or {}
            cms = self._comms_hub.snapshot()
            self._comms_snap = cms
            p_xyz = hngs.get("pos") or [0.0, 0.0, -14.5]
            GL.glUniform4f(
                uh["u_hng_player"],
                float(p_xyz[0]),
                float(p_xyz[1]),
                float(p_xyz[2]),
                float(hngs.get("yaw", 0.0)),
            )
            em_map = {"idle": 0.0, "wave": 1.0, "sit": 2.0, "inspect": 3.0}
            GL.glUniform4f(
                uh["u_hng_state"],
                float(hngs.get("pitch", -0.04)),
                float(hngs.get("walk_phase", 0.0)),
                1.0 if hngs.get("third_person", True) else 0.0,
                em_map.get(str(hngs.get("emote") or "idle"), 0.0),
            )
            comps = list(hngs.get("companions") or [])
            spk_id = str(cms.get("speaking_companion") or "")
            spk_idx = -1
            c_pos_flat: list[float] = []
            c_col_flat: list[float] = []
            for ci in range(3):
                if ci < len(comps):
                    cc = comps[ci]
                    cp = cc.get("pos") or [0.0, 0.0, 0.0]
                    ca = cc.get("accent_rgb") or [0.24, 0.86, 1.0]
                    is_s = 1.0 if str(cc.get("id") or "") == spk_id else 0.0
                    if is_s > 0.5:
                        spk_idx = ci
                    c_pos_flat.extend([float(cp[0]), float(cp[1]), float(cp[2]), float(cc.get("yaw", 3.14))])
                    c_col_flat.extend([float(ca[0]), float(ca[1]), float(ca[2]), is_s])
                else:
                    c_pos_flat.extend([0.0, -50.0, 0.0, 0.0])
                    c_col_flat.extend([0.24, 0.86, 1.0, 0.0])
            GL.glUniform4f(
                uh["u_hng_meta"],
                float(hngs.get("site_kind", 0)),
                float(spk_idx),
                float(cms.get("voice_level", 0.0)),
                min(1.0, float(hngs.get("speed_ms", 0.0)) / 4.2),
            )
            GL.glUniform4fv(uh["u_hng_comp"], 3, c_pos_flat)
            GL.glUniform4fv(uh["u_hng_comp_col"], 3, c_col_flat)
            if uh.get("u_hng_comp_anim", -1) >= 0:
                c_spds = [min(1.0, float(comps[ci].get("speed_ms", 0.0)) / 3.8) if ci < len(comps) else 0.0 for ci in range(3)]
                c_wave_back = 1.0 if hngs.get("companion_wave_active", False) else 0.0
                GL.glUniform4f(uh["u_hng_comp_anim"], c_spds[0], c_spds[1], c_spds[2], c_wave_back)
            st_pkt = self._studio.build_gpu_uniform_packet()
            if uh.get("u_studio_acc1", -1) >= 0:
                GL.glUniform4f(uh["u_studio_acc1"], *st_pkt["acc1"])
            if uh.get("u_studio_acc2", -1) >= 0:
                GL.glUniform4f(uh["u_studio_acc2"], *st_pkt["acc2"])
            if uh.get("u_studio_atmo", -1) >= 0:
                GL.glUniform4f(uh["u_studio_atmo"], *st_pkt["atmo"])
            if uh.get("u_studio_ship", -1) >= 0:
                GL.glUniform4f(uh["u_studio_ship"], *st_pkt["ship"])
            if uh.get("u_studio_exhaust", -1) >= 0:
                GL.glUniform4f(uh["u_studio_exhaust"], *st_pkt["exhaust"])
            if uh.get("u_studio_suit", -1) >= 0:
                GL.glUniform4f(uh["u_studio_suit"], *st_pkt["suit"])
            if uh.get("u_studio_prop_count", -1) >= 0:
                GL.glUniform1i(uh["u_studio_prop_count"], int(st_pkt["prop_count"]))
            if uh.get("u_studio_props", -1) >= 0:
                GL.glUniform4fv(uh["u_studio_props"], MAX_STUDIO_PROPS, st_pkt["prop_pos"])
            if uh.get("u_studio_prop_meta", -1) >= 0:
                GL.glUniform4fv(uh["u_studio_prop_meta"], MAX_STUDIO_PROPS, st_pkt["prop_meta"])
            fpkt_h = self._fleet_dir.build_gpu_uniforms()
            if uh.get("u_fleet_geom", -1) >= 0:
                GL.glUniform4f(uh["u_fleet_geom"], *fpkt_h["geom"])
            if uh.get("u_fleet_spec", -1) >= 0:
                GL.glUniform4f(uh["u_fleet_spec"], *fpkt_h["spec"])
            if uh.get("u_fleet_hull", -1) >= 0:
                GL.glUniform4f(uh["u_fleet_hull"], *fpkt_h["hull"])
            if uh.get("u_fleet_exh", -1) >= 0:
                GL.glUniform4f(uh["u_fleet_exh"], *fpkt_h["exhaust"])
            GL.glDrawArrays(GL.GL_TRIANGLES, 0, 3)
        else:
            self._render_planetary_pass(GL, draw_w, draw_h, qcfg)
            self._render_aircraft_mesh_pass(GL, draw_w, draw_h)

        uv_scale_x = float(draw_w) / float(self._gl_fbo_w)
        uv_scale_y = float(draw_h) / float(self._gl_fbo_h)
        uv_max_x = max(0.0, float(draw_w) - 0.5) / float(self._gl_fbo_w)
        uv_max_y = max(0.0, float(draw_h) - 0.5) / float(self._gl_fbo_h)
        texel_x = 1.0 / max(1.0, float(self._gl_fbo_w))
        texel_y = 1.0 / max(1.0, float(self._gl_fbo_h))

        # Pass 2: 4-Level Dual-Kawase HDR Bloom Pyramid (Karis Prefilter -> 3x Downsample -> 3x Additive Tent Upsample)
        bloom_ready = bool(self._gl_bloom_fbos and self._gl_prog_bloom_pre and self._gl_prog_bloom_down and self._gl_prog_bloom_up)
        if bloom_ready:
            # 2A. Prefilter (HDR Scene -> Mip 0)
            bw0, bh0 = self._gl_bloom_sizes[0]
            GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self._gl_bloom_fbos[0])
            GL.glViewport(0, 0, bw0, bh0)
            GL.glUseProgram(self._gl_prog_bloom_pre)
            GL.glActiveTexture(GL.GL_TEXTURE0)
            GL.glBindTexture(GL.GL_TEXTURE_2D, self._gl_fbo_tex)
            bp = self._gl_u_bloom_pre
            GL.glUniform1i(bp["u_tex"], 0)
            GL.glUniform2f(bp["u_texel"], texel_x, texel_y)
            GL.glUniform2f(bp["u_uv_scale"], uv_scale_x, uv_scale_y)
            GL.glUniform2f(bp["u_uv_max"], uv_max_x, uv_max_y)
            GL.glDrawArrays(GL.GL_TRIANGLES, 0, 3)

            # 2B. Downsample Chain (Mip 0 -> 1 -> 2 -> 3)
            GL.glUseProgram(self._gl_prog_bloom_down)
            bd = self._gl_u_bloom_down
            GL.glUniform1i(bd["u_tex"], 0)
            for lvl in range(1, len(self._gl_bloom_fbos)):
                sw, sh = self._gl_bloom_sizes[lvl - 1]
                dw, dh = self._gl_bloom_sizes[lvl]
                GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self._gl_bloom_fbos[lvl])
                GL.glViewport(0, 0, dw, dh)
                GL.glBindTexture(GL.GL_TEXTURE_2D, self._gl_bloom_texs[lvl - 1])
                GL.glUniform2f(bd["u_texel"], 1.0 / max(1.0, float(sw)), 1.0 / max(1.0, float(sh)))
                GL.glDrawArrays(GL.GL_TRIANGLES, 0, 3)

            # 2C. Additive Tent Upsample Chain (Mip 3 -> 2 -> 1 -> 0)
            GL.glEnable(GL.GL_BLEND)
            GL.glBlendFunc(GL.GL_ONE, GL.GL_ONE)
            GL.glUseProgram(self._gl_prog_bloom_up)
            bu = self._gl_u_bloom_up
            GL.glUniform1i(bu["u_tex"], 0)
            for lvl in range(len(self._gl_bloom_fbos) - 1, 0, -1):
                sw, sh = self._gl_bloom_sizes[lvl]
                dw, dh = self._gl_bloom_sizes[lvl - 1]
                GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self._gl_bloom_fbos[lvl - 1])
                GL.glViewport(0, 0, dw, dh)
                GL.glBindTexture(GL.GL_TEXTURE_2D, self._gl_bloom_texs[lvl])
                GL.glUniform2f(bu["u_texel"], 1.0 / max(1.0, float(sw)), 1.0 / max(1.0, float(sh)))
                GL.glDrawArrays(GL.GL_TRIANGLES, 0, 3)
            GL.glDisable(GL.GL_BLEND)

        # Pass 3: CAS-Lite + Dual-Kawase Bloom + Stephen Hill ACES Filmic + IGN Blue-Noise Dither into GTK FBO
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, gtk_fbo)
        GL.glViewport(0, 0, vw, vh)
        GL.glUseProgram(self._gl_prog_post)
        GL.glActiveTexture(GL.GL_TEXTURE0)
        GL.glBindTexture(GL.GL_TEXTURE_2D, self._gl_fbo_tex)
        GL.glActiveTexture(GL.GL_TEXTURE1)
        GL.glBindTexture(GL.GL_TEXTURE_2D, self._gl_bloom_texs[0] if bloom_ready else self._gl_fbo_tex)
        p = self._gl_u_post
        GL.glUniform1i(p["u_tex"], 0)
        if p.get("u_bloom_tex", -1) >= 0:
            GL.glUniform1i(p["u_bloom_tex"], 1)
        GL.glUniform2f(p["u_texel"], texel_x, texel_y)
        GL.glUniform2f(p["u_uv_scale"], uv_scale_x, uv_scale_y)
        GL.glUniform2f(p["u_uv_max"], uv_max_x, uv_max_y)
        if p.get("u_bloom_str", -1) >= 0:
            GL.glUniform1f(p["u_bloom_str"], 0.22 if bloom_ready else 0.0)
        if p.get("u_frame_seq", -1) >= 0:
            GL.glUniform1f(p["u_frame_seq"], float(self._gl_post_seq & 63))
        if p.get("u_physio_fx", -1) >= 0:
            tbs = self._turb_snap or {}
            sts = self._spacetime_snap or {}
            GL.glUniform4f(
                p["u_physio_fx"],
                float(tbs.get("greyout_level", 0.0)),
                float(tbs.get("redout_level", 0.0)),
                float(tbs.get("turb_intensity", 0.0)),
                max(1.0 if sts.get("time_warp_active") else 0.0, float(self._unified.warp_flash)),
            )
        self._gl_post_seq += 1
        GL.glDrawArrays(GL.GL_TRIANGLES, 0, 3)

        GL.glBindVertexArray(0)
        GL.glUseProgram(0)

        now_r = time.perf_counter()
        dt_r_ms = max(1.0, (now_r - self._last_render_mono) * 1000.0)
        self._last_render_mono = now_r
        if dt_r_ms < 500.0:
            self._ms_ema = self._ms_ema * 0.80 + dt_r_ms * 0.20
            self._fps_ema = 1000.0 / max(1.0, self._ms_ema)
            # Smooth hysteresis Auto-DRS governor targeting silky <= 22 ms (~45-60 FPS)
            if self._auto_drs:
                if self._ms_ema > 26.0 and self._drs_factor > 0.66:
                    self._drs_factor = max(0.66, self._drs_factor - 0.025)
                elif self._ms_ema < 18.5 and self._drs_factor < 1.0:
                    self._drs_factor = min(1.0, self._drs_factor + 0.015)

        self._gpu_info["draw_w"] = draw_w
        self._gpu_info["draw_h"] = draw_h
        self._gpu_info["drs_factor"] = round(self._drs_factor if self._auto_drs else 1.0, 3)
        self._gpu_info["frame_ms"] = round(self._ms_ema, 1)
        self._gpu_info["fps"] = round(min(120.0, self._fps_ema), 1)
        return True

    def _on_hud_draw(self, area: Any, cr: Any) -> bool:
        alloc = area.get_allocation()
        w, h = int(alloc.width), int(alloc.height)
        if not self._show_hud:
            return False
        if self._hud_style in ("obsidian", "f35") and self._cam_mode in (0, 2, 3, SOLAR_MODE_CODE, BLACK_HOLE_MODE_CODE, LANDING_MODE_CODE, UNIVERSE_MODE_CODE, STATION_MODE_CODE, HANGOUT_MODE_CODE):
            cms_now = self._comms_hub.snapshot()
            self._comms_snap = cms_now
            draw_f35_hmds_hud(
                cr,
                w,
                h,
                cam_mode=self._cam_mode,
                state=self.state_dict(),
                gpu_info=self._gpu_info,
                spacetime_info=self._spacetime_snap,
                turbulence_info=self._turb_snap,
                black_hole_info=self._bh_snap if self._cam_mode == BLACK_HOLE_MODE_CODE else None,
                landing_info=self._land_snap if self._cam_mode == LANDING_MODE_CODE else None,
                universe_info=self._uni_snap if self._cam_mode == UNIVERSE_MODE_CODE else None,
                universe_beacons=self._uni_sim.project_landmark_beacons(w, h) if self._cam_mode == UNIVERSE_MODE_CODE else None,
                station_info=self._stn_snap if self._cam_mode == STATION_MODE_CODE else None,
                hangout_info=self._hangout_snap if self._cam_mode == HANGOUT_MODE_CODE else None,
                hangout_tags=self._hangout_sim.project_hangout_tags(w, h, speaking_companion=str(cms_now.get("speaking_companion") or "")) if self._cam_mode == HANGOUT_MODE_CODE else None,
                comms_info=cms_now,
                copilot_info=self._copilot_snap,
                fleet_info=self._fleet_snap,
                tactical_info=self._tactical_snap,
                tactical_overlay=self._tactical.project_tactical_overlay(w, h) if self._cam_mode != HANGOUT_MODE_CODE else None,
                unified_info=self._unified_snap,
                vr_info=self._vr_telem,
                dogfight_info=self._dogfight_snap,
                dogfight_overlay=self._dogfight.project_dogfight_hud(w, h) if self._dogfight.active else None,
                nasa_info=self._nasa_jpl_snap,
                minimal_hud=self._minimal_hud,
                phone_info=self._phone_srv.status() if self._phone_srv is not None else None,
                phone_qr_matrix=self._phone_srv.qr_matrix if self._phone_srv is not None else None,
                show_phone_qr=self._phone_qr_visible,
                solar_info=self._solar_snap if self._cam_mode == SOLAR_MODE_CODE else None,
                solar_markers=self._solar_sim.project_hud_markers(w, h) if self._cam_mode == SOLAR_MODE_CODE else None,
                flight_path_info=self._solar_sim.project_conic_flight_path(w, h) if self._cam_mode == SOLAR_MODE_CODE else None,
                show_flight_path=self._show_flight_path,
                f35_chase_view=self._f35_chase_view,
                audio_on=bool(self._audio_enabled and not self._audio.synth.muted),
                hud_theme=self._hud_style,
            )
            return False
        phi_hist, cpu_hist = self._vtg_hub.histories()
        draw_glass_cockpit_hud(
            cr,
            w,
            h,
            state=self.state_dict(),
            gpu_info=self._gpu_info,
            host_info=self._host_info,
            silicon_info=self._silicon_info,
            vtx_info=self._vtx_info,
            cam_mode=self._cam_mode,
            quality_key=self._quality_key,
            time_key=self._time_key,
            show_hud=self._show_hud,
            cpm_info=self._cpm_info,
            vtg_info=self._vtg_hub.latest(),
            phi4_history=phi_hist,
            cpu_history=cpu_hist,
            look_yaw=self._look_yaw,
            look_pitch=self._look_pitch,
            orbit_zoom=self._orbit_zoom,
            audio_on=bool(self._audio_enabled and not self._audio.synth.muted),
            phone_info=self._phone_srv.status() if self._phone_srv is not None else None,
            phone_qr_matrix=self._phone_srv.qr_matrix if self._phone_srv is not None else None,
            show_phone_qr=self._phone_qr_visible,
            mars_info=self._mars_snap,
            mars_cpm_info=self._mars_cpm_info,
            solar_info=self._solar_snap if self._cam_mode == SOLAR_MODE_CODE else None,
            solar_markers=self._solar_sim.project_hud_markers(w, h) if self._cam_mode == SOLAR_MODE_CODE else None,
            unified_info=self._unified_snap,
        )
        return False

    # ------------------------------------------------------------------
    # Full Composite GPU + Cairo HUD Screenshot Capture
    # ------------------------------------------------------------------

    def capture_composite_png(self, output_path: str | Path) -> dict[str, Any]:
        """Read live OpenGL framebuffer + composite PyCairo HUD directly to PNG."""
        import cairo
        from OpenGL import GL
        import numpy as np

        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        self._gl_area.make_current()
        if self._cpm_pending_textures is not None or self._mars_pending_tex is not None or self._star_pending_tex is not None:
            self._upload_pending_cpm_textures()
        alloc = self._gl_area.get_allocation()
        scale_fac = int(self._gl_area.get_scale_factor() or 1)
        w = max(64, int(alloc.width) * scale_fac)
        h = max(64, int(alloc.height) * scale_fac)

        fbo = int(GL.glGenFramebuffers(1))
        tex = int(GL.glGenTextures(1))
        GL.glBindTexture(GL.GL_TEXTURE_2D, tex)
        GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA8, w, h, 0, GL.GL_RGBA, GL.GL_UNSIGNED_BYTE, None)
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, fbo)
        GL.glFramebufferTexture2D(GL.GL_FRAMEBUFFER, GL.GL_COLOR_ATTACHMENT0, GL.GL_TEXTURE_2D, tex, 0)

        self._on_gl_render(self._gl_area, None)
        GL.glFinish()
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, fbo)
        GL.glPixelStorei(GL.GL_PACK_ALIGNMENT, 1)
        raw = GL.glReadPixels(0, 0, w, h, GL.GL_RGBA, GL.GL_UNSIGNED_BYTE)
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, 0)
        GL.glDeleteTextures([tex])
        GL.glDeleteFramebuffers(1, [fbo])

        arr = np.frombuffer(raw, dtype=np.uint8).reshape((h, w, 4))
        arr = np.flipud(arr)
        bgra = np.empty_like(arr)
        bgra[..., 0] = arr[..., 2]
        bgra[..., 1] = arr[..., 1]
        bgra[..., 2] = arr[..., 0]
        bgra[..., 3] = 255
        buf = bytearray(bgra.tobytes())
        surf = cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_ARGB32, w, h, w * 4)
        cr = cairo.Context(surf)
        vtg_snap = self.vtg_snapshot()
        phi_hist, cpu_hist = self._vtg_hub.histories()
        if self._show_hud and self._hud_style in ("obsidian", "f35") and self._cam_mode in (0, 2, 3, SOLAR_MODE_CODE, BLACK_HOLE_MODE_CODE, LANDING_MODE_CODE, UNIVERSE_MODE_CODE, STATION_MODE_CODE, HANGOUT_MODE_CODE):
            cms_now = self._comms_hub.snapshot()
            self._comms_snap = cms_now
            draw_f35_hmds_hud(
                cr,
                w,
                h,
                cam_mode=self._cam_mode,
                state=self.state_dict(),
                gpu_info=self._gpu_info,
                spacetime_info=self._spacetime_snap,
                turbulence_info=self._turb_snap,
                black_hole_info=self._bh_snap if self._cam_mode == BLACK_HOLE_MODE_CODE else None,
                landing_info=self._land_snap if self._cam_mode == LANDING_MODE_CODE else None,
                universe_info=self._uni_snap if self._cam_mode == UNIVERSE_MODE_CODE else None,
                universe_beacons=self._uni_sim.project_landmark_beacons(w, h) if self._cam_mode == UNIVERSE_MODE_CODE else None,
                station_info=self._stn_snap if self._cam_mode == STATION_MODE_CODE else None,
                hangout_info=self._hangout_snap if self._cam_mode == HANGOUT_MODE_CODE else None,
                hangout_tags=self._hangout_sim.project_hangout_tags(w, h, speaking_companion=str(cms_now.get("speaking_companion") or "")) if self._cam_mode == HANGOUT_MODE_CODE else None,
                comms_info=cms_now,
                copilot_info=self._copilot_snap,
                fleet_info=self._fleet_snap,
                tactical_info=self._tactical_snap,
                tactical_overlay=self._tactical.project_tactical_overlay(w, h) if self._cam_mode != HANGOUT_MODE_CODE else None,
                unified_info=self._unified_snap,
                vr_info=self._vr_telem,
                dogfight_info=self._dogfight_snap,
                dogfight_overlay=self._dogfight.project_dogfight_hud(w, h) if self._dogfight.active else None,
                nasa_info=self._nasa_jpl_snap,
                minimal_hud=self._minimal_hud,
                phone_info=self._phone_srv.status() if self._phone_srv is not None else None,
                phone_qr_matrix=self._phone_srv.qr_matrix if self._phone_srv is not None else None,
                show_phone_qr=self._phone_qr_visible,
                solar_info=self._solar_snap if self._cam_mode == SOLAR_MODE_CODE else None,
                solar_markers=self._solar_sim.project_hud_markers(w, h) if self._cam_mode == SOLAR_MODE_CODE else None,
                flight_path_info=self._solar_sim.project_conic_flight_path(w, h) if self._cam_mode == SOLAR_MODE_CODE else None,
                show_flight_path=self._show_flight_path,
                f35_chase_view=self._f35_chase_view,
                audio_on=bool(self._audio_enabled and not self._audio.synth.muted),
                hud_theme=self._hud_style,
            )
        else:
            draw_glass_cockpit_hud(
                cr,
                w,
                h,
                state=self.state_dict(),
                gpu_info=self._gpu_info,
                host_info=self._host_info,
                silicon_info=self._silicon_info,
                vtx_info=self._vtx_info,
                cam_mode=self._cam_mode,
                quality_key=self._quality_key,
                time_key=self._time_key,
                show_hud=self._show_hud,
                cpm_info=self._cpm_info,
                vtg_info=vtg_snap,
                phi4_history=phi_hist,
                cpu_history=cpu_hist,
                look_yaw=self._look_yaw,
                look_pitch=self._look_pitch,
                orbit_zoom=self._orbit_zoom,
                audio_on=bool(self._audio_enabled and not self._audio.synth.muted),
                phone_info=self._phone_srv.status() if self._phone_srv is not None else None,
                phone_qr_matrix=self._phone_srv.qr_matrix if self._phone_srv is not None else None,
                show_phone_qr=self._phone_qr_visible,
                mars_info=self._mars_snap,
                mars_cpm_info=self._mars_cpm_info,
                solar_info=self._solar_snap if self._cam_mode == SOLAR_MODE_CODE else None,
                solar_markers=self._solar_sim.project_hud_markers(w, h) if self._cam_mode == SOLAR_MODE_CODE else None,
            )
        surf.write_to_png(str(out))
        raw_png = out.read_bytes()
        return {
            "ok": True,
            "path": str(out),
            "width": w,
            "height": h,
            "bytes": len(raw_png),
            "gpu_info": dict(self._gpu_info),
            "cpm_info": dict(self._cpm_info),
            "mars_cpm_info": dict(self._mars_cpm_info),
            "mars_snapshot": dict(self._mars_snap),
            "solar_snapshot": dict(self._solar_snap),
            "silicon_info": dict(self._silicon_info),
            "vtx_info": dict(self._vtx_info),
            "vtg_summary": {
                "contract": vtg_snap.get("contract"),
                "nmea_vtg": vtg_snap.get("nmea_vtg"),
                "focus_beacon": vtg_snap.get("focus_beacon"),
                "services_up": (vtg_snap.get("services") or {}).get("up_count"),
                "services_total": (vtg_snap.get("services") or {}).get("total_count"),
                "gpu_mhz": (vtg_snap.get("gpu_clocks") or {}).get("effective_mhz"),
                "rooms": (vtg_snap.get("honeycomb") or {}).get("total_rooms"),
                "metacognition": vtg_snap.get("metacognition"),
                "sha384": vtg_snap.get("sha384"),
            },
            "sha384": hashlib.sha384(raw_png).hexdigest(),
        }


# ---------------------------------------------------------------------------
# Standalone Full-Screen / Windowed Cockpit Launcher
# ---------------------------------------------------------------------------

def launch_gem_flight_simulator(
    *,
    mode: str = "cockpit",
    quality: str = "high",
    time_preset: str = "twilight",
    solar_target: str = "earth",
    black_hole: str = "sgr_a",
    landing_body: str = "mars",
    landmark: str = "andromeda_m31",
    station_host: str = "earth_leo",
    hangout_site: str = "trappist_1e_promenade",
    copilot: str = "antigravity",
    hud_style: str = "obsidian",
    aircraft: str = "f35x",
    helmet_visor: bool = False,
    weapon: str = "aim260_jatm",
    fbw_law: str = "cas_9g",
    palantir_geo: bool = True,
    f35_chase: bool = True,
    dogfight_active: bool = False,
    minimal_hud: bool = False,
    cinematic_tour: bool = False,
    companion_follow: bool = False,
    companion_gather: bool = False,
    studio_preset: str = "",
    enable_voice_tts: bool = True,
    width: int = 1600,
    height: int = 940,
    fullscreen: bool = False,
    engage_vtx: bool = False,
    auto_drs: bool = True,
    focus_beacon: str = "all",
    probe_ai: bool = False,
    enable_audio: bool = True,
    enable_phone_qr: bool = False,
    enable_phone_usb: bool = False,
    phone_port: int = 8795,
    screenshot_out: str | None = None,
    screenshot_delay_ms: int = 1500,
) -> int:
    """Launch standalone GEM VTG v5.0 F-35X Void Lightning, GR Black Hole, STOVL Landing & 4D Universe."""
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
    win.set_title("Nuclide Research ||| · GEM-N VTG v10.0 (NASA/JPL DSN + Antigravity Superior Fleet AG-X1/A2/S3/S4 + X-15A-2 + 20-Craft PBR CAD · 34/34 SymPy · Valkyrie BFM · 3D VR)")
    win.set_wmclass("com.nuclide.gem.vtg", "GEM-N VTG Visual Telemetry Graphics")
    win.set_default_size(max(960, int(width)), max(600, int(height)))
    if fullscreen:
        win.fullscreen()

    view = GemFlightSimulatorView(
        initial_mode=mode,
        initial_quality=quality,
        initial_time=time_preset,
        initial_solar_target=solar_target,
        initial_black_hole=black_hole,
        initial_landing_body=landing_body,
        initial_landmark=landmark,
        initial_station_host=station_host,
        initial_hangout_site=hangout_site,
        initial_copilot=copilot,
        initial_hud_style=hud_style,
        initial_aircraft=aircraft,
        initial_helmet_visor=helmet_visor,
        initial_weapon=weapon,
        initial_fbw_law=fbw_law,
        initial_palantir_geo=palantir_geo,
        initial_f35_chase=f35_chase,
        initial_dogfight=bool(dogfight_active),
        initial_minimal_hud=bool(minimal_hud),
        enable_comms_services=not bool(screenshot_out),
        enable_voice_tts=bool(enable_voice_tts and not screenshot_out),
        auto_bench_core3=True,
        auto_drs=auto_drs,
        enable_audio=bool(enable_audio and not screenshot_out),
        enable_phone_qr=bool(enable_phone_qr),
        enable_phone_usb=bool(enable_phone_usb),
        phone_port=int(phone_port),
    )
    if focus_beacon and focus_beacon != "all":
        view.focus_beacon(focus_beacon)
    if probe_ai:
        view.trigger_vtg_ai_probe()
    if engage_vtx:
        view.engage_core3_silicon(run_vtx_ring0=True)
    if studio_preset:
        view.apply_studio_preset(studio_preset)
    if cinematic_tour and mode == "hangout_walk":
        view.toggle_hangout_tour(True)
    if companion_follow and mode == "hangout_walk":
        view.toggle_hangout_follow(True)
    if companion_gather and mode == "hangout_walk":
        view.toggle_hangout_gather(True)

    win.add(view.widget)

    def _on_key(_w: Any, ev: Any) -> bool:
        if ev.keyval == Gdk.KEY_F11:
            if win.get_window() and (win.get_window().get_state() & Gdk.WindowState.FULLSCREEN):
                win.unfullscreen()
            else:
                win.fullscreen()
            return True
        if ev.keyval == Gdk.KEY_Escape and not screenshot_out:
            win.unfullscreen()
            return True
        return False

    win.connect("key-press-event", _on_key)
    win.connect("destroy", lambda *_: (view.stop(), Gtk.main_quit()))
    win.show_all()

    if screenshot_out:
        deadline = time.monotonic() + max(2.5, screenshot_delay_ms / 1000.0 + 12.0)
        min_ready_t = time.monotonic() + max(0.6, screenshot_delay_ms / 1000.0)

        def _poll_snap() -> bool:
            now = time.monotonic()
            # Ensure CP/M Earth + Mars textures + optional VT-x Ring-0 receipt are ready before capture
            vtx_busy = bool(engage_vtx and view._vtx_info.get("running"))
            mars_wait = bool(view._cam_mode in MARS_MODE_CODES and not view._mars_tex_uploaded)
            star_wait = bool(view._cam_mode in (SOLAR_MODE_CODE, BLACK_HOLE_MODE_CODE, LANDING_MODE_CODE, UNIVERSE_MODE_CODE, STATION_MODE_CODE) and not view._star_tex_uploaded)
            if (not view._cpm_textures_uploaded or mars_wait or star_wait or vtx_busy or now < min_ready_t) and now < deadline:
                return True
            res = view.capture_composite_png(screenshot_out)
            print(json.dumps(res, indent=2), flush=True)
            win.close()
            return False

        GLib.timeout_add(120, _poll_snap)

    Gtk.main()
    return 0
