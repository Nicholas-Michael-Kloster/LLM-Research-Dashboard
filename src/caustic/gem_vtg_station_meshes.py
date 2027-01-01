"""GEM-N VTG v11.0 3D Hardware-Rasterized Orbital Space Station & Flagship Carrier CAD Meshes.

Dedicated mesh module (zero collision with gem_fleet_meshes.py) producing watertight,
analytically-normaled OpenGL 4.6 CAD triangle buffers for:
  1. station_obsidian_gateway (shader_idx=90): Nuclide Obsidian Gateway rotating-ring Starport
  2. station_iss_harmony      (shader_idx=91): ISS Harmony Node-2 (IDA-2) 109m Truss + 8 Gold SAWs
  3. station_artemis_gateway  (shader_idx=92): NASA/ESA Artemis Lunar Gateway (PPE + HALO + i-Hab)
  4. ag_valkyrie_v5           (shader_idx=95): AG-V5 Valkyrie Sovereign Hypersonic BWB Orbital Carrier

Constitutional & governance invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False,
  unclassified_public_sources_only=True, simulation_only=True.
"""
from __future__ import annotations

import math
import threading
from typing import Any

import numpy as np

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_fleet_meshes import (
    MAT_AB_CORE,
    MAT_AIRFRAME,
    MAT_CANOPY,
    MAT_INTAKE_DARK,
    MAT_LIGHT,
    MAT_NOZZLE_TI,
    MAT_ORDNANCE,
    _MeshBuilder,
    _add_canopy_and_cockpit,
    _add_naca_vertical_tail,
    _add_naca_wing,
    _add_nav_strobes_and_triad,
    _add_nozzle_and_plume,
    _add_torus_ring,
    _add_vortex_ribbon,
    _loft_fuselage,
)

VTG11_STATION_MESH_CONTRACT: str = "gem-vtg11-station-and-carrier-cad-meshes/v11.0"

STATION_AND_FLAGSHIP_SPECS_M: dict[str, dict[str, float]] = {
    "station_obsidian_gateway": {"length_m": 74.0, "span_m": 78.0, "height_m": 46.0, "visual_len": 6.40},
    "station_iss_harmony":      {"length_m": 73.0, "span_m": 109.0, "height_m": 20.0, "visual_len": 6.60},
    "station_artemis_gateway":  {"length_m": 43.0, "span_m": 58.0, "height_m": 16.0, "visual_len": 5.80},
    "ag_valkyrie_v5":           {"length_m": 38.4, "span_m": 31.8, "height_m": 6.20, "visual_len": 4.25},
}

_V11_CACHE_LOCK = threading.Lock()
_V11_CACHE: dict[str, dict[str, Any]] = {}


def _add_cylinder_axis(
    mb: _MeshBuilder,
    p_start: tuple[float, float, float],
    p_end: tuple[float, float, float],
    r_start: float,
    r_end: float,
    *,
    n_seg: int = 24,
    n_len: int = 4,
    mat_id: float = MAT_AIRFRAME,
    aux: float = 0.0,
    cap_ends: bool = True,
) -> None:
    """Build a smooth cylindrical/frustum tube between any two 3D points."""
    a = np.array(p_start, dtype=np.float64)
    b = np.array(p_end, dtype=np.float64)
    axis = b - a
    length = float(np.linalg.norm(axis))
    if length < 1e-6:
        return
    w = axis / length
    up = np.array([0.0, 1.0, 0.0]) if abs(w[1]) < 0.92 else np.array([1.0, 0.0, 0.0])
    u = np.cross(up, w)
    u /= max(1e-9, float(np.linalg.norm(u)))
    v = np.cross(w, u)

    ts = np.linspace(0.0, 1.0, max(2, n_len))
    angs = np.linspace(0.0, 2.0 * math.pi, n_seg, endpoint=False)
    grid = np.zeros((len(ts), n_seg, 3), dtype=np.float64)
    uvs = np.zeros((len(ts), n_seg, 2), dtype=np.float64)
    for i, t in enumerate(ts):
        c_pt = a * (1.0 - t) + b * t
        rr = r_start * (1.0 - t) + r_end * t
        for j, th in enumerate(angs):
            grid[i, j] = c_pt + rr * (math.cos(th) * u + math.sin(th) * v)
            uvs[i, j] = [j / float(n_seg), t]
    mb.add_grid_surface(grid, uvs, mat_id, aux, closed_u=True, flip=False)

    if cap_ends:
        # Front & back disc caps using tiny 2-ring radial grid
        for end_pt, rr, sgn in ((a, r_start, -1.0), (b, r_end, 1.0)):
            if rr < 1e-4:
                continue
            cap_g = np.zeros((2, n_seg, 3), dtype=np.float64)
            cap_uv = np.zeros((2, n_seg, 2), dtype=np.float64)
            for j, th in enumerate(angs):
                cap_g[0, j] = end_pt + 0.01 * rr * (math.cos(th) * u + math.sin(th) * v)
                cap_g[1, j] = end_pt + rr * (math.cos(th) * u + math.sin(th) * v)
                cap_uv[0, j] = [0.5, 0.5]
                cap_uv[1, j] = [0.5 + 0.5 * math.cos(th), 0.5 + 0.5 * math.sin(th)]
            mb.add_grid_surface(cap_g, cap_uv, mat_id, aux, closed_u=True, flip=(sgn > 0.0))


def _add_docking_idss_collar(
    mb: _MeshBuilder,
    glass: _MeshBuilder,
    z_port: float,
    *,
    radius: float = 2.6,
    facing_sign: float = 1.0,
) -> None:
    """Build International Docking System Standard (IDSS) collar with glowing Cobalt/Rose target rings."""
    z0 = z_port
    z1 = z_port + facing_sign * 2.8
    # Structural titanium collar & pressurized vestibule
    _add_cylinder_axis(mb, (0.0, 0.0, z0), (0.0, 0.0, z1), radius * 1.18, radius, n_seg=28, n_len=3, mat_id=MAT_NOZZLE_TI, aux=0.2, cap_ends=False)
    # Recessed matte-dark airlock throat
    _add_cylinder_axis(mb, (0.0, 0.0, z1 - facing_sign * 0.25), (0.0, 0.0, z1 + facing_sign * 0.10), radius * 0.72, radius * 0.68, n_seg=24, n_len=2, mat_id=MAT_INTAKE_DARK, aux=0.0, cap_ends=True)
    # Glowing Cobalt-Blue outer alignment guide ring (aux=1.50) + Rose-Pink inner soft-capture ring (aux=3.00)
    _add_torus_ring(mb, z1 + facing_sign * 0.08, radius * 1.02, 0.16, n_major=36, n_minor=10, mat_id=MAT_LIGHT, aux=1.50)
    _add_torus_ring(mb, z1 + facing_sign * 0.22, radius * 0.78, 0.11, n_major=32, n_minor=8, mat_id=MAT_LIGHT, aux=3.00)
    # 4 IDSS radial alignment capture petals + optical COAS target crosshair posts
    for k in range(4):
        ang = math.radians(45.0 + 90.0 * k)
        px = radius * 0.92 * math.cos(ang)
        py = radius * 0.92 * math.sin(ang)
        mb.add_box_oriented(
            (px, py, z1 + facing_sign * 0.35),
            (0.28, 0.14, 0.42),
            MAT_NOZZLE_TI,
            0.5,
            rot_z_deg=math.degrees(ang),
        )
    # Pressurized glass docking observation viewport beside collar
    glass.add_sphere((0.0, radius * 1.25, z0 + facing_sign * 1.0), (0.75, 0.45, 0.75), MAT_CANOPY, 0.0, n_lat=8, n_lon=14)


def _build_station_obsidian_gateway(mb: _MeshBuilder, glass: _MeshBuilder, plume: _MeshBuilder) -> None:
    """90. Nuclide Obsidian Gateway (74m L x 78m W): Twin-centrifuge Obsidian orbital starport with IDSS collar."""
    # Central armored obsidian-titanium zero-G pressure core along Z (-36m to +34m)
    _add_cylinder_axis(mb, (0.0, 0.0, -34.0), (0.0, 0.0, 32.0), 3.6, 3.6, n_seg=32, n_len=10, mat_id=MAT_AIRFRAME, aux=0.0)
    # Structural node hubs along spine
    for z_hub, rr in ((-26.0, 4.9), (-10.0, 5.4), (10.0, 5.4), (24.0, 4.6)):
        _add_cylinder_axis(mb, (0.0, 0.0, z_hub - 2.6), (0.0, 0.0, z_hub + 2.6), rr, rr, n_seg=28, n_len=3, mat_id=MAT_AIRFRAME, aux=0.35)
        _add_torus_ring(mb, z_hub, rr + 0.15, 0.22, n_major=28, n_minor=8, mat_id=MAT_LIGHT, aux=1.50)

    # Twin Giant Counter-Rotating 1.0g Habitation Centrifuge Rings (z=-10m R=21.5m, z=+10m R=17.5m!)
    # aux=0.72 triggers illuminated panoramic habitat viewport bands in AIRCRAFT_MESH_FRAG_GLSL (idx 90)!
    _add_torus_ring(mb, -10.0, 21.5, 2.35, z_squash=1.25, n_major=56, n_minor=14, mat_id=MAT_AIRFRAME, aux=0.72)
    _add_torus_ring(mb, -10.0, 23.9, 0.24, n_major=56, n_minor=8, mat_id=MAT_LIGHT, aux=1.50)
    _add_torus_ring(mb, 10.0, 17.5, 2.05, z_squash=1.20, n_major=48, n_minor=14, mat_id=MAT_AIRFRAME, aux=0.72)
    _add_torus_ring(mb, 10.0, 19.6, 0.20, n_major=48, n_minor=8, mat_id=MAT_LIGHT, aux=3.00)

    # 6 radial elevator transit spokes per centrifuge ring
    for z_ring, r_outer in ((-10.0, 20.6), (10.0, 16.8)):
        for k in range(6):
            th = math.radians(60.0 * k + (15.0 if z_ring > 0 else 0.0))
            ex = r_outer * math.cos(th)
            ey = r_outer * math.sin(th)
            _add_cylinder_axis(mb, (0.0, 0.0, z_ring), (ex, ey, z_ring), 0.72, 0.72, n_seg=12, n_len=2, mat_id=MAT_NOZZLE_TI, aux=0.4, cap_ends=False)

    # Giant Port & Starboard Structural Solar Trusses (+/- 39m span!) + 4 Photovoltaic Wings (aux=0.92!)
    _add_cylinder_axis(mb, (-38.5, 0.0, -26.0), (38.5, 0.0, -26.0), 0.65, 0.65, n_seg=12, n_len=4, mat_id=MAT_NOZZLE_TI, aux=0.3)
    for x_c in (14.5, 28.5):
        for y_off in (5.2, -5.2):
            mb.add_box_oriented((x_c, y_off, -26.0), (5.8, 3.9, 0.16), MAT_AIRFRAME, 0.92, mirror_x=True)
            mb.add_box_oriented((x_c, y_off, -26.0), (6.0, 0.18, 0.24), MAT_NOZZLE_TI, 0.2, mirror_x=True)

    # Panoramic Obsidian Observation Cupola Dome at aft (-Z) & Forward IDSS Docking Collar at +Z (+32m -> +35m!)
    glass.add_sphere((0.0, 0.0, -34.6), (3.1, 3.1, 2.2), MAT_CANOPY, 0.0, n_lat=10, n_lon=20)
    _add_docking_idss_collar(mb, glass, 32.0, radius=2.65, facing_sign=1.0)
    # Station-keeping plasma attitude-control glow rings at aft stern
    _add_torus_ring(plume, -35.8, 2.2, 0.28, n_major=24, n_minor=8, mat_id=MAT_AB_CORE, aux=1.0)


def _build_station_iss_harmony(mb: _MeshBuilder, glass: _MeshBuilder, plume: _MeshBuilder) -> None:
    """91. ISS Harmony Node-2 (IDA-2) (73m L x 109m W): Real-proportion Integrated Truss, 8 Gold SAWs & Hab Stack."""
    # Main 109m Integrated Truss Segment (P6 -> S6 along X: -54.5m to +54.5m!)
    mb.add_box_oriented((0.0, 3.2, -2.0), (52.0, 0.95, 1.15), MAT_NOZZLE_TI, 0.35)
    # Cross-bracing truss ribs every 7.5m
    for x_rib in (-45.0, -36.0, -24.0, -12.0, 0.0, 12.0, 24.0, 36.0, 45.0):
        mb.add_box_oriented((x_rib, 3.2, -2.0), (0.55, 1.55, 1.65), MAT_AIRFRAME, 0.35)

    # 8 Giant Iconic Gold-Kapton Solar Array Wings (SAW: 4 pairs port/starboard, aux=0.90!)
    for x_saw in (30.5, 42.5, 49.0):
        for z_dir in (-1.0, 1.0):
            mb.add_box_oriented((x_saw, 3.2, -2.0 + z_dir * 16.2), (2.95, 0.14, 13.8), MAT_AIRFRAME, 0.90, mirror_x=True)
            mb.add_box_oriented((x_saw, 3.2, -2.0 + z_dir * 16.2), (0.18, 0.24, 14.2), MAT_NOZZLE_TI, 0.2, mirror_x=True)

    # White-silver Thermal Control Radiators (aux=0.60)
    for x_rad in (14.5, 20.5):
        mb.add_box_oriented((x_rad, 3.2, -11.5), (1.9, 0.12, 7.6), MAT_AIRFRAME, 0.60, mirror_x=True)

    # Pressurized Module Stack along Z: Zvezda (-34m) -> Zarya (-18m) -> Unity (-6m) -> Destiny (+6m) -> Harmony (+20m)
    _add_cylinder_axis(mb, (0.0, 0.0, -35.0), (0.0, 0.0, 23.0), 2.25, 2.25, n_seg=28, n_len=8, mat_id=MAT_AIRFRAME, aux=0.0)
    # ESA Columbus (+X) & JAXA Kibo (-X) Laboratory Modules attached to Harmony Node-2 (z=+15m)
    _add_cylinder_axis(mb, (2.2, 0.0, 15.0), (11.5, 0.0, 15.0), 2.2, 2.1, n_seg=22, n_len=3, mat_id=MAT_AIRFRAME, aux=0.0)
    _add_cylinder_axis(mb, (-2.2, 0.0, 15.0), (-14.5, 0.0, 15.0), 2.2, 2.2, n_seg=22, n_len=4, mat_id=MAT_AIRFRAME, aux=0.0)
    # Kibo Exposed Facility external porch
    mb.add_box_oriented((-17.8, -0.4, 15.0), (3.2, 0.45, 2.2), MAT_NOZZLE_TI, 0.4)
    # Gold MLI thermal-foil collar wraps on Node-1 & Node-2
    for z_n in (-6.0, 15.0):
        _add_cylinder_axis(mb, (0.0, 0.0, z_n - 2.4), (0.0, 0.0, z_n + 2.4), 2.65, 2.65, n_seg=24, n_len=2, mat_id=MAT_AIRFRAME, aux=0.35)
    # Panoramic 7-Window Cupola nadir viewport dome
    glass.add_sphere((0.0, -2.6, -6.0), (1.45, 1.05, 1.45), MAT_CANOPY, 0.0, n_lat=8, n_lon=14)
    # Forward Node-2 IDA-2 Crew Dragon Docking Adapter (+Z facing approaching player!)
    _add_docking_idss_collar(mb, glass, 23.0, radius=1.95, facing_sign=1.0)
    # Subtle Zvezda aft orientation strobe
    _add_torus_ring(plume, -35.6, 1.35, 0.14, n_major=18, n_minor=6, mat_id=MAT_AB_CORE, aux=0.6)


def _build_station_artemis_gateway(mb: _MeshBuilder, glass: _MeshBuilder, plume: _MeshBuilder) -> None:
    """92. Artemis Lunar Gateway (43m L x 58m W): NASA PPE Ion Stack, HALO, ESA i-Hab & Axial Orion IDSS."""
    # PPE (Power & Propulsion Element) hexagonal bus (-19m to -10m) wrapped in gold MLI (aux=0.35)
    _add_cylinder_axis(mb, (0.0, 0.0, -19.5), (0.0, 0.0, -9.5), 2.4, 2.6, n_seg=12, n_len=3, mat_id=MAT_AIRFRAME, aux=0.35)
    # Twin Giant 60 kW Roll-Out Solar Arrays (ROSA, +/- 29m span, aux=0.92!)
    for x_c in (15.5,):
        mb.add_box_oriented((x_c, 0.0, -14.5), (13.2, 0.12, 3.85), MAT_AIRFRAME, 0.92, mirror_x=True)
        mb.add_box_oriented((x_c, 0.0, -14.5), (13.5, 0.22, 0.22), MAT_NOZZLE_TI, 0.2, mirror_x=True)
    # NASA HALO (Habitation and Logistics Outpost, -9.5m to +4.5m) & ESA/JAXA i-Hab (+4.5m to +15.5m)
    _add_cylinder_axis(mb, (0.0, 0.0, -9.5), (0.0, 0.0, 4.5), 2.1, 2.1, n_seg=28, n_len=4, mat_id=MAT_AIRFRAME, aux=0.0)
    _add_cylinder_axis(mb, (0.0, 0.0, 4.5), (0.0, 0.0, 16.5), 2.35, 2.35, n_seg=28, n_len=4, mat_id=MAT_AIRFRAME, aux=0.72)
    # Radial Lunar Lander (HLS) & ESPRIT Refueling Module docked laterally
    _add_cylinder_axis(mb, (2.3, 0.0, 10.5), (9.2, 0.0, 10.5), 1.85, 1.85, n_seg=22, n_len=3, mat_id=MAT_AIRFRAME, aux=0.35)
    _add_cylinder_axis(mb, (-2.3, 0.0, 10.5), (-8.4, 0.0, 10.5), 1.65, 1.65, n_seg=22, n_len=3, mat_id=MAT_AIRFRAME, aux=0.0)
    # High-Gain Deep Space Ka-Band Dish Antenna mounted dorsally
    mb.add_sphere((0.0, 4.2, -13.0), (2.2, 0.45, 2.2), MAT_AIRFRAME, 0.60, n_lat=8, n_lon=18)
    _add_cylinder_axis(mb, (0.0, 2.4, -13.0), (0.0, 4.0, -13.0), 0.28, 0.28, n_seg=10, n_len=2, mat_id=MAT_NOZZLE_TI, aux=0.3)
    # Forward Orion / Valkyrie Axial IDSS Docking Collar at +Z (+16.5m -> +19.5m!)
    _add_docking_idss_collar(mb, glass, 16.5, radius=2.15, facing_sign=1.0)
    # Blazing 12 kW Xenon Hall-Effect Solar-Electric Propulsion (SEP) Thruster Ring at -Z!
    _add_torus_ring(mb, -19.8, 1.75, 0.34, n_major=28, n_minor=10, mat_id=MAT_NOZZLE_TI, aux=0.5)
    _add_torus_ring(plume, -20.5, 1.75, 0.42, n_major=28, n_minor=8, mat_id=MAT_AB_CORE, aux=1.0)


def _build_ag_valkyrie_v5(mb: _MeshBuilder, glass: _MeshBuilder, plume: _MeshBuilder) -> None:
    """95. AG-V5 Valkyrie Sovereign (38.4m L x 31.8m b): Heavy Obsidian BWB Hypersonic Orbital Carrier."""
    # Wide stealth diamond-chined Blended-Wing-Body triple-spine hull (-19.2m nose to +18.2m stern)
    _loft_fuselage(mb, [
        (-19.20, 0.08, 0.05, 0.05, 1.5, 3.0, -0.08, 0.96, 0.25),
        (-15.50, 1.85, 0.72, 0.42, 1.6, 3.2, -0.04, 0.96, 0.25),
        (-10.20, 3.95, 1.35, 0.78, 1.7, 3.5,  0.00, 0.96, 0.0),
        ( -3.50, 6.10, 1.85, 1.05, 1.8, 3.8,  0.06, 0.96, 0.0),
        (  4.00, 7.20, 1.95, 1.15, 1.8, 3.8,  0.08, 0.96, 0.5),
        ( 11.50, 6.40, 1.65, 0.95, 1.9, 3.5,  0.05, 0.94, 0.5),
        ( 17.60, 4.60, 1.05, 0.65, 2.0, 3.2,  0.02, 0.90, 0.0),
    ], n_ring=44)

    # Swept cranked-arrow stealth carrier wings (exact span = 31.80 m -> +/- 15.90 m!)
    _add_naca_wing(mb, [
        ( 5.40, 0.08, -7.80, 16.50, 0.058),
        ( 9.80, 0.05, -1.60, 14.80, 0.046),
        (13.40, 0.02,  4.80, 13.40, 0.036),
        (15.90, 0.00,  9.20, 15.10, 0.028),
    ], mirror_x=True, aux=0.0, n_chord=16, supersonic_diamond=True)

    # Rose-gold plasma leading-edge thermal tiles along outer sweep (aux=1.0)
    mb.add_box_oriented((11.2, 0.08, 2.2), (0.35, 0.14, 7.6), MAT_AIRFRAME, 1.0, rot_y_deg=-38.0, mirror_x=True)

    # Twin canted outboard stealth stabilizer fins (28 deg outward cant)
    _add_naca_vertical_tail(
        mb, 7.20, 0.65, 8.80, 16.40, 3.85, 28.0, 11.60, 16.80,
        thick_root=0.044, thick_tip=0.026, mirror_x=True, n_chord=12, aux=0.5,
    )

    # Panoramic recessed Obsidian Command Bridge canopy forward + dorsal launch bay deck rails!
    _add_canopy_and_cockpit(mb, glass, -11.4, -4.6, 1.48, 1.25, 0.95, tandem=True, framed=False, peak_t=0.42)

    # Dorsal Fighter Launch Bay Trench + Glowing Cobalt-Blue (1.50) & Rose-Pink (3.00) EM Catapult Guide Rails!
    mb.add_box_oriented((0.0, 1.88, 3.5), (1.85, 0.18, 7.4), MAT_INTAKE_DARK, 0.0)
    mb.add_box_oriented((1.95, 1.98, 3.5), (0.14, 0.08, 7.5), MAT_LIGHT, 1.50, mirror_x=True)
    mb.add_box_oriented((0.0, 1.96, 3.5), (0.10, 0.06, 7.2), MAT_LIGHT, 3.00)
    # Recessed ventral orbital drop-bay door trim
    mb.add_box_oriented((0.0, -1.06, 2.0), (2.2, 0.12, 6.5), MAT_INTAKE_DARK, 0.0)

    # Quad wide rectangular Magnetoplasmadynamic (MPD) variable-cycle exhaust troughs (reach +19.2m!)
    _add_nozzle_and_plume(mb, plume, 1.45, 0.04, 17.40, 1.80, 0.78, style="rect_2d", mirror_x=True, plume_len=11.5, petals=20)
    _add_nozzle_and_plume(mb, plume, 3.85, 0.04, 17.20, 1.80, 0.72, style="rect_2d", mirror_x=True, plume_len=9.8, petals=18)

    _add_nav_strobes_and_triad(mb, 15.85, 0.04, 11.4, 2.02, 2.80)
    _add_vortex_ribbon(plume, 15.90, 0.02, 14.9, 10.5)


_V11_BUILDERS: dict[str, Any] = {
    "station_obsidian_gateway": _build_station_obsidian_gateway,
    "station_iss_harmony": _build_station_iss_harmony,
    "station_artemis_gateway": _build_station_artemis_gateway,
    "ag_valkyrie_v5": _build_ag_valkyrie_v5,
}


def is_v11_station_or_carrier_mesh(mesh_id: str) -> bool:
    return str(mesh_id or "").strip().lower() in _V11_BUILDERS


def build_v11_mesh(mesh_id: str) -> dict[str, Any]:
    """Build (or return cached) 3D CAD mesh buffers for VTG v11.0 stations & AG-V5 carrier."""
    key = str(mesh_id or "station_obsidian_gateway").strip().lower()
    if key not in _V11_BUILDERS:
        key = "station_obsidian_gateway"
    with _V11_CACHE_LOCK:
        cached = _V11_CACHE.get(key)
        if cached is not None:
            return cached

    spec = STATION_AND_FLAGSHIP_SPECS_M[key]
    scale = float(spec["visual_len"]) / float(spec["length_m"])
    mb_solid = _MeshBuilder()
    mb_glass = _MeshBuilder()
    mb_plume = _MeshBuilder()
    _V11_BUILDERS[key](mb_solid, mb_glass, mb_plume)

    solid_v = mb_solid.build_array(scale)
    glass_v = mb_glass.build_array(scale)
    plume_v = mb_plume.build_array(scale)

    p_min = solid_v[:, 0:3].min(axis=0)
    p_max = solid_v[:, 0:3].max(axis=0)
    ext_x = float(p_max[0] - p_min[0])
    ext_y = float(p_max[1] - p_min[1])
    ext_z = float(p_max[2] - p_min[2])

    solid_tris = int(solid_v.shape[0] // 3)
    glass_tris = int(glass_v.shape[0] // 3)
    plume_tris = int(plume_v.shape[0] // 3)
    total_tris = solid_tris + glass_tris + plume_tris

    pkt: dict[str, Any] = {
        "contract": VTG11_STATION_MESH_CONTRACT,
        "mesh_id": key,
        "solid_verts": solid_v,
        "glass_verts": glass_v,
        "plume_verts": plume_v,
        "solid_vertex_count": int(solid_v.shape[0]),
        "glass_vertex_count": int(glass_v.shape[0]),
        "plume_vertex_count": int(plume_v.shape[0]),
        "solid_tris": solid_tris,
        "glass_tris": glass_tris,
        "plume_tris": plume_tris,
        "total_tris": total_tris,
        "scale_m_to_world": round(scale, 6),
        "real_length_m": float(spec["length_m"]),
        "real_span_m": float(spec["span_m"]),
        "extent_world": [round(ext_x, 4), round(ext_y, 4), round(ext_z, 4)],
        "bbox_min": [round(float(v), 4) for v in p_min],
        "bbox_max": [round(float(v), 4) for v in p_max],
    }
    with _V11_CACHE_LOCK:
        _V11_CACHE[key] = pkt
    return pkt


def build_v11_mesh_manifest() -> dict[str, Any]:
    """Build and SHA-384 seal the VTG v11.0 orbital stations & AG-V5 carrier CAD manifest."""
    entries: dict[str, Any] = {}
    total_tris = 0
    for mid in STATION_AND_FLAGSHIP_SPECS_M:
        m = build_v11_mesh(mid)
        total_tris += int(m["total_tris"])
        entries[mid] = {
            "total_tris": m["total_tris"],
            "solid_tris": m["solid_tris"],
            "glass_tris": m["glass_tris"],
            "plume_tris": m["plume_tris"],
            "real_length_m": m["real_length_m"],
            "real_span_m": m["real_span_m"],
            "extent_world": m["extent_world"],
        }
    rep: dict[str, Any] = {
        "contract": VTG11_STATION_MESH_CONTRACT,
        "mesh_count": len(entries),
        "total_tris": total_tris,
        "meshes": entries,
        "unclassified_public_sources_only": True,
        "simulation_only": True,
        **constitutional_metadata(),
    }
    rep["sha384"] = canonical_sha384(rep)
    return rep
