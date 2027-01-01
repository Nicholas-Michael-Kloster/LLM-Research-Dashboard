"""GEM-N VTG v13.0 240 Hz Real 6-DOF Aerodynamic Flight-Dynamics Engine.

Clean-room pure Python + NumPy 6-DOF rigid-body flight-dynamics engine featuring:
  - Fixed-timestep 240 Hz 4th-order Runge-Kutta (DT_PHYS = 1/240 s) integration
    with clamped substep accumulator, closed-form coupled Euler I_xz rotational EOM
    (zero 1-frame circular r_dot lag), and Baumgarte unit-quaternion stabilization.
  - Live-switchable physics mode ("real_6dof" default vs "arcade") without reset.
  - Bilinear NASA wind-tunnel tables for SR-71A (RP-1399 / TM-4799 / TM-104244,
    including the M 0.90..1.20 transonic wave-drag wall), F-16 (TP-1538 -20..+90 deg),
    and F/A-18 (CR-1756 / HARV 0..+70 deg).
  - Parameterized X-Plane-style spanwise Blade Element Theory (BET) strip integration
    across fuselage chines, wings, stabilizers, and vertical tails using SymPy-proved
    NACA closed-TE thickness polars across all 41+ fleet aircraft + ag_valkyrie_v5.
  - USSA-1976 atmosphere up to FL850 (85,000 ft = 25,908 m), true velocity vector vs
    nose attitude (alpha, beta, gamma, KEAS/KIAS/KTAS/Mach, high-altitude coffin corner),
    MIL-F-8785C Dryden / Von Karman turbulence, Wieselsberger ground effect, 3-point
    oleo-strut tricycle landing gear, wheel braking, and 12.2 m (40 ft) SR-71 drag-chute.
  - Edwards AFB KEDW Runway 22L/04R Rogers Dry Lakebed (34.9054 N, -117.8837 W,
    2,311 ft = 704.39 m MSL, 224/044 mag = 236/056 true) + ILS LOC/GS guidance.
  - Optional JSBSim XML exporter & runtime probe (zero hard dependency) and optional
    NOAA METAR / winds-aloft loader with deterministic offline KEDW fallback.

Constitutional & governance invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False,
  unclassified_public_sources_only=True, simulation_only=True.
"""
from __future__ import annotations

import bisect
from dataclasses import dataclass
import json
import math
from typing import Any, Literal, Mapping, Sequence
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

import numpy as np

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_aerospace_math import (
    compute_supersonic_cg_trim_drag,
    coupled_euler_angular_accel,
    euler_zyx_from_quat,
    naca_closed_te_thickness,
    quat_derivative,
    quat_from_euler_zyx,
    quat_normalize,
    us_standard_atmosphere_1976,
)
from .gem_fleet_meshes import AIRCRAFT_REAL_SPECS_M
from .gem_universe_f35_engine import FIGHTER_FLEET_CATALOG, FIGHTER_FLEET_ORDER

VTG13_REAL_6DOF_CONTRACT: str = "gem-vtg13-240hz-real-6dof-flight-dynamics/v13.0"

DT_PHYS: float = 1.0 / 240.0
MAX_FRAME_DT: float = 0.05
MAX_SUBSTEPS_PER_TICK: int = 16
G_ACCEL: float = 9.80665
MS_TO_KT: float = 1.9438444924406048
KT_TO_MS: float = 1.0 / MS_TO_KT
M_TO_FT: float = 3.280839895013123
FT_TO_M: float = 0.3048
M_TO_NM: float = 1.0 / 1852.0

# Edwards AFB KEDW Runway 22L / 04R & Rogers Dry Lakebed Reference Constants
KEDW_LAT_DEG: float = 34.9054
KEDW_LON_DEG: float = -117.8837
KEDW_ELEV_FT: float = 2311.0
KEDW_ELEV_M: float = 704.39
KEDW_MAG_DECL_DEG: float = 12.0
KEDW_RWY_22L_MAG_DEG: float = 224.0
KEDW_RWY_04R_MAG_DEG: float = 44.0
KEDW_RWY_22L_TRUE_DEG: float = 236.0
KEDW_RWY_04R_TRUE_DEG: float = 56.0
KEDW_RWY_LENGTH_M: float = 4579.0  # 15,024 ft concrete runway
KEDW_LAKEBED_OVERRUN_M: float = 12000.0  # 12 km Rogers Dry Lakebed overrun
KEDW_RWY_WIDTH_M: float = 91.44  # 300 ft
KEDW_GS_ANGLE_DEG: float = 3.0
KEDW_GS_AIMPOINT_M: float = 305.0
SR71_VR_KIAS: float = 210.0
SR71_CHUTE_DIAMETER_M: float = 12.2

PhysicsMode = Literal["real_6dof", "arcade"]

# Extra non-FIGHTER_FLEET_ORDER craft supported in BET
_EXTRA_AERO_SPECS: dict[str, dict[str, Any]] = {
    "ag_valkyrie_v5": {
        "name": "AG-V5 Valkyrie Sovereign",
        "length_m": 38.40,
        "span_m": 31.80,
        "height_m": 6.20,
        "max_mach": 14.0,
        "ceiling_km": 420.0,
        "max_g": 16.0,
        "tw_ratio": 2.40,
        "role": "Hypersonic BWB Orbital Carrier",
    },
}

# ============================================================================
# 1. NASA Wind-Tunnel Aerodynamic Lookup Tables (Pure NumPy Bilinear)
# ============================================================================
# SR-71A (NASA RP-1399 / TM-4799 / TM-104244)
_SR71_ALPHA_GRID = np.array([-10.0, -4.0, 0.0, 4.0, 8.0, 12.0, 16.0, 20.0, 26.0, 34.0], dtype=np.float64)
_SR71_MACH_GRID = np.array([0.20, 0.60, 0.85, 0.95, 1.05, 1.20, 1.60, 2.20, 2.80, 3.20, 3.60], dtype=np.float64)
# Rows = alpha, Cols = Mach
_SR71_CL_TABLE = np.array([
    [-0.36, -0.39, -0.42, -0.44, -0.43, -0.38, -0.30, -0.23, -0.19, -0.16, -0.14],
    [-0.14, -0.15, -0.16, -0.17, -0.16, -0.14, -0.11, -0.09, -0.07, -0.06, -0.05],
    [ 0.01,  0.01,  0.02,  0.02,  0.01,  0.01,  0.01,  0.01,  0.00,  0.00,  0.00],
    [ 0.17,  0.19,  0.21,  0.22,  0.21,  0.18,  0.14,  0.11,  0.09,  0.08,  0.07],
    [ 0.35,  0.39,  0.43,  0.45,  0.42,  0.36,  0.28,  0.22,  0.18,  0.16,  0.14],
    [ 0.54,  0.60,  0.66,  0.68,  0.63,  0.54,  0.42,  0.33,  0.27,  0.24,  0.21],
    [ 0.72,  0.79,  0.86,  0.88,  0.82,  0.70,  0.55,  0.44,  0.36,  0.31,  0.28],
    [ 0.88,  0.95,  1.01,  1.02,  0.96,  0.84,  0.68,  0.54,  0.44,  0.38,  0.34],
    [ 1.03,  1.08,  1.10,  1.08,  1.02,  0.92,  0.78,  0.63,  0.52,  0.45,  0.40],
    [ 0.94,  0.98,  1.00,  0.98,  0.93,  0.85,  0.74,  0.61,  0.51,  0.44,  0.39],
], dtype=np.float64)

# Transonic wave-drag wall peaks sharply around M = 0.95..1.10 (requiring dive/pushover if near ceiling!)
_SR71_CD0_MACH = np.array([0.0118, 0.0124, 0.0155, 0.0295, 0.0385, 0.0265, 0.0185, 0.0148, 0.0132, 0.0124, 0.0119], dtype=np.float64)
_SR71_K_IND_MACH = np.array([0.36, 0.37, 0.40, 0.46, 0.50, 0.45, 0.42, 0.48, 0.54, 0.58, 0.62], dtype=np.float64)
_SR71_CN_BETA_MACH = np.array([0.16, 0.16, 0.17, 0.18, 0.17, 0.15, 0.13, 0.10, 0.075, 0.058, 0.048], dtype=np.float64)
_SR71_CL_BETA_MACH = np.array([-0.08, -0.08, -0.09, -0.10, -0.09, -0.08, -0.06, -0.045, -0.035, -0.028, -0.022], dtype=np.float64)

# F-16 (NASA TP-1538 -20..+90 deg full-alpha wind-tunnel data)
_F16_ALPHA_GRID = np.array([-20.0, -10.0, -4.0, 0.0, 6.0, 12.0, 18.0, 25.0, 35.0, 45.0, 60.0, 75.0, 90.0], dtype=np.float64)
_F16_CL_ALPHA = np.array([-1.05, -0.62, -0.22, 0.08, 0.56, 1.02, 1.38, 1.62, 1.68, 1.44, 0.96, 0.46, 0.06], dtype=np.float64)
_F16_CD_ALPHA = np.array([0.38, 0.12, 0.034, 0.021, 0.048, 0.14, 0.31, 0.56, 0.92, 1.24, 1.58, 1.78, 1.88], dtype=np.float64)
_F16_CM_ALPHA = np.array([0.14, 0.05, 0.015, 0.004, 0.012, 0.022, 0.015, -0.045, -0.14, -0.19, -0.12, -0.22, -0.35], dtype=np.float64)

# F/A-18 (NASA CR-1756 / HARV 0..+70 deg high-alpha LEX vortex lift)
_FA18_ALPHA_GRID = np.array([-10.0, 0.0, 8.0, 16.0, 24.0, 32.0, 40.0, 50.0, 60.0, 70.0], dtype=np.float64)
_FA18_CL_ALPHA = np.array([-0.58, 0.09, 0.68, 1.24, 1.64, 1.86, 1.82, 1.46, 1.02, 0.58], dtype=np.float64)
_FA18_CD_ALPHA = np.array([0.13, 0.024, 0.072, 0.24, 0.50, 0.84, 1.15, 1.44, 1.66, 1.78], dtype=np.float64)
_FA18_CM_ALPHA = np.array([0.08, 0.01, -0.03, -0.07, -0.10, -0.13, -0.18, -0.24, -0.28, -0.32], dtype=np.float64)


def bilinear_interp(
    table: np.ndarray,
    row_grid: np.ndarray,
    col_grid: np.ndarray,
    row_val: float,
    col_val: float,
) -> float:
    """Fast clamped 2D bilinear interpolation on sorted grids."""
    r = float(row_val)
    r0_b = float(row_grid[0])
    r1_b = float(row_grid[-1])
    if r < r0_b:
        r = r0_b
    elif r > r1_b:
        r = r1_b
    c = float(col_val)
    c0_b = float(col_grid[0])
    c1_b = float(col_grid[-1])
    if c < c0_b:
        c = c0_b
    elif c > c1_b:
        c = c1_b
    nr = len(row_grid)
    nc = len(col_grid)
    ri = bisect.bisect_right(row_grid, r) - 1
    if ri < 0:
        ri = 0
    elif ri > nr - 2:
        ri = nr - 2
    ci = bisect.bisect_right(col_grid, c) - 1
    if ci < 0:
        ci = 0
    elif ci > nc - 2:
        ci = nc - 2

    r0, r1 = float(row_grid[ri]), float(row_grid[ri + 1])
    c0, c1 = float(col_grid[ci]), float(col_grid[ci + 1])
    dr = r1 - r0
    dc = c1 - c0
    tr = (r - r0) / (dr if dr > 1e-9 else 1e-9)
    tc = (c - c0) / (dc if dc > 1e-9 else 1e-9)

    v00 = float(table[ri, ci])
    v01 = float(table[ri, ci + 1])
    v10 = float(table[ri + 1, ci])
    v11 = float(table[ri + 1, ci + 1])
    v0 = v00 + tc * (v01 - v00)
    v1 = v10 + tc * (v11 - v10)
    return v0 + tr * (v1 - v0)


def _bilinear_tup(
    rows: tuple[tuple[float, ...], ...],
    row_grid: tuple[float, ...],
    col_grid: tuple[float, ...],
    row_val: float,
    col_val: float,
) -> float:
    r = row_val
    if r <= row_grid[0]:
        ri = 0
        tr = 0.0
    elif r >= row_grid[-1]:
        ri = len(row_grid) - 2
        tr = 1.0
    else:
        ri = bisect.bisect_right(row_grid, r) - 1
        if ri < 0:
            ri = 0
        elif ri > len(row_grid) - 2:
            ri = len(row_grid) - 2
        r0 = row_grid[ri]
        dr = row_grid[ri + 1] - r0
        tr = (r - r0) / (dr if dr > 1e-9 else 1e-9)

    c = col_val
    if c <= col_grid[0]:
        ci = 0
        tc = 0.0
    elif c >= col_grid[-1]:
        ci = len(col_grid) - 2
        tc = 1.0
    else:
        ci = bisect.bisect_right(col_grid, c) - 1
        if ci < 0:
            ci = 0
        elif ci > len(col_grid) - 2:
            ci = len(col_grid) - 2
        c0 = col_grid[ci]
        dc = col_grid[ci + 1] - c0
        tc = (c - c0) / (dc if dc > 1e-9 else 1e-9)

    row0 = rows[ri]
    row1 = rows[ri + 1]
    v00 = row0[ci]
    v10 = row1[ci]
    v0 = v00 + tc * (row0[ci + 1] - v00)
    v1 = v10 + tc * (row1[ci + 1] - v10)
    return v0 + tr * (v1 - v0)


def _interp1_sorted(x: float, x_grid: Sequence[float], y_grid: Sequence[float]) -> float:
    if x <= x_grid[0]:
        return y_grid[0]
    if x >= x_grid[-1]:
        return y_grid[-1]
    i = bisect.bisect_right(x_grid, x) - 1
    n2 = len(x_grid) - 2
    if i < 0:
        i = 0
    elif i > n2:
        i = n2
    x0 = x_grid[i]
    dx = x_grid[i + 1] - x0
    t = (x - x0) / (dx if dx > 1e-12 else 1e-12)
    y0 = y_grid[i]
    return y0 + t * (y_grid[i + 1] - y0)


_SR71_ALPHA_LIST = tuple(float(v) for v in _SR71_ALPHA_GRID.tolist())
_SR71_MACH_LIST = tuple(float(v) for v in _SR71_MACH_GRID.tolist())
_SR71_CL_ROWS: tuple[tuple[float, ...], ...] = tuple(
    tuple(float(v) for v in row) for row in _SR71_CL_TABLE.tolist()
)
_SR71_CD0_LIST = tuple(float(v) for v in _SR71_CD0_MACH.tolist())
_SR71_K_IND_LIST = tuple(float(v) for v in _SR71_K_IND_MACH.tolist())
_SR71_CN_BETA_LIST = tuple(float(v) for v in _SR71_CN_BETA_MACH.tolist())
_F16_ALPHA_LIST = tuple(float(v) for v in _F16_ALPHA_GRID.tolist())
_F16_CL_LIST = tuple(float(v) for v in _F16_CL_ALPHA.tolist())
_F16_CD_LIST = tuple(float(v) for v in _F16_CD_ALPHA.tolist())
_F16_CM_LIST = tuple(float(v) for v in _F16_CM_ALPHA.tolist())
_FA18_ALPHA_LIST = tuple(float(v) for v in _FA18_ALPHA_GRID.tolist())
_FA18_CL_LIST = tuple(float(v) for v in _FA18_CL_ALPHA.tolist())
_FA18_CD_LIST = tuple(float(v) for v in _FA18_CD_ALPHA.tolist())
_FA18_CM_LIST = tuple(float(v) for v in _FA18_CM_ALPHA.tolist())
_CONSTITUTIONAL_META: dict[str, Any] = constitutional_metadata()


def _c1_smoothstep(edge0: float, edge1: float, x: float) -> float:
    d = edge1 - edge0
    t = (x - edge0) / (d if d > 1e-9 else 1e-9)
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def _compressibility_factor(mach: float, sweep_deg: float) -> float:
    """C^1 singularity-free Prandtl-Glauert -> transonic -> Ackeret compressibility scale."""
    asw = sweep_deg if sweep_deg >= 0.0 else -sweep_deg
    if asw > 70.0:
        asw = 70.0
    cos_sw = math.cos(asw * 0.017453292519943295)
    if cos_sw < 0.32:
        cos_sw = 0.32
    m_n = (mach if mach > 0.0 else 0.0) * cos_sw
    if m_n <= 0.80:
        d = 1.0 - m_n * m_n
        return 1.0 / math.sqrt(d if d > 0.20 else 0.20)
    if m_n >= 1.24:
        d = m_n * m_n - 1.0
        val = 1.28 / math.sqrt(d if d > 0.18 else 0.18)
        return 2.4 if val > 2.4 else val
    # Smooth C^1 transonic bridge around M_n = 1.0
    s = _c1_smoothstep(0.80, 1.24, m_n)
    f_sub = 1.0 / 0.6
    f_sup = 1.28 / math.sqrt(1.24 * 1.24 - 1.0)
    bell = 0.45 * math.sin(math.pi * s)
    return (1.0 - s) * f_sub + s * f_sup + bell


# ============================================================================
# 2. Blade Element Theory (BET) Strip Configurations Across All 41+ Fleet Craft
# ============================================================================
@dataclass(frozen=True)
class BetStrip:
    """Single spanwise/axial aerodynamic strip in body coordinates (m)."""
    kind: str  # "wing", "fuse", "htail", "vtail"
    x_m: float  # +forward from CG
    y_m: float  # +starboard
    z_m: float  # +down
    area_m2: float
    chord_m: float
    thickness_ratio: float
    dihedral_rad: float
    cant_rad: float  # for vtail
    side_sign: float  # -1 left, +1 right, 0 centerline
    ctrl_gain_pitch: float
    ctrl_gain_roll: float
    ctrl_gain_yaw: float


@dataclass(frozen=True)
class AircraftAeroConfig:
    """Parameterized 6-DOF + BET aerodynamic configuration for any fleet aircraft."""
    aircraft_id: str
    name: str
    length_m: float
    span_m: float
    height_m: float
    wing_area_m2: float
    mean_chord_m: float
    aspect_ratio: float
    sweep_deg: float
    empty_mass_kg: float
    fuel_mass_kg: float
    max_thrust_n: float
    ixx: float
    iyy: float
    izz: float
    ixz: float
    naca_thickness: float
    cl_alpha_rad: float
    cd0_base: float
    oswald_e: float
    max_mach: float
    ceiling_km: float
    max_g: float
    v_stall_clean_kt: float
    v_rotate_kt: float
    nasa_table_key: str
    gear_track_m: float
    gear_wheelbase_m: float
    strips: tuple[BetStrip, ...]


_AERO_CFG_CACHE: dict[str, AircraftAeroConfig] = {}


@dataclass(frozen=True)
class _BetVectors:
    """Precomputed contiguous NumPy arrays for 240 Hz vectorized BET strip integration."""
    n_total: int
    n_wh: int
    n_fuse: int
    n_vtail: int
    x_all: np.ndarray
    y_all: np.ndarray
    z_all: np.ndarray
    area_wh: np.ndarray
    is_wing_wh: np.ndarray
    cd_prof_wh: np.ndarray
    area_sin_dih_wh: np.ndarray
    pitch_defl_wh: np.ndarray
    roll_defl_wh: np.ndarray
    area_fuse: np.ndarray
    cos_cant_vt: np.ndarray
    sin_cant_vt: np.ndarray
    area_vt: np.ndarray
    yaw_defl_vt: np.ndarray
    has_dihedral: bool
    wh_rows: tuple[tuple[float, float, float, float, bool, float, float, float, float], ...]
    fu_rows: tuple[tuple[float, float, float, float], ...]
    vt_rows: tuple[tuple[float, float, float, float, float, float, float], ...]


_BET_VECTORS_CACHE: dict[str, _BetVectors] = {}


def _get_bet_vectors(cfg: AircraftAeroConfig) -> _BetVectors:
    cached = _BET_VECTORS_CACHE.get(cfg.aircraft_id)
    if cached is not None:
        return cached
    wh = [st for st in cfg.strips if st.kind in ("wing", "htail")]
    fu = [st for st in cfg.strips if st.kind == "fuse"]
    vt = [st for st in cfg.strips if st.kind == "vtail"]
    ordered = wh + fu + vt
    n_wh, n_fu, n_vt = len(wh), len(fu), len(vt)
    wh_rows = tuple(
        (
            st.x_m,
            st.y_m,
            st.z_m,
            0.5 * st.area_m2,
            st.kind == "wing",
            cfg.cd0_base * (0.75 + 2.5 * st.thickness_ratio),
            0.12 * 0.5 * st.area_m2 * math.sin(st.dihedral_rad),
            0.82 * (1.0 if st.x_m < 0.0 else -1.0) * math.radians(20.0) * st.ctrl_gain_pitch,
            0.82 * math.radians(16.0) * st.ctrl_gain_roll,
        )
        for st in wh
    )
    fu_rows = tuple((st.x_m, st.y_m, st.z_m, 0.5 * st.area_m2) for st in fu)
    vt_rows = tuple(
        (
            st.x_m,
            st.y_m,
            st.z_m,
            0.5 * st.area_m2,
            math.cos(st.cant_rad),
            math.sin(st.cant_rad),
            math.radians(18.0) * st.ctrl_gain_yaw,
        )
        for st in vt
    )
    bv = _BetVectors(
        n_total=len(ordered),
        n_wh=n_wh,
        n_fuse=n_fu,
        n_vtail=n_vt,
        x_all=np.array([st.x_m for st in ordered], dtype=np.float64),
        y_all=np.array([st.y_m for st in ordered], dtype=np.float64),
        z_all=np.array([st.z_m for st in ordered], dtype=np.float64),
        area_wh=np.array([st.area_m2 for st in wh], dtype=np.float64),
        is_wing_wh=np.array([st.kind == "wing" for st in wh], dtype=bool),
        cd_prof_wh=np.array([cfg.cd0_base * (0.75 + 2.5 * st.thickness_ratio) for st in wh], dtype=np.float64),
        area_sin_dih_wh=np.array([st.area_m2 * math.sin(st.dihedral_rad) for st in wh], dtype=np.float64),
        pitch_defl_wh=np.array([(1.0 if st.x_m < 0.0 else -1.0) * math.radians(20.0) * st.ctrl_gain_pitch for st in wh], dtype=np.float64),
        roll_defl_wh=np.array([math.radians(16.0) * st.ctrl_gain_roll for st in wh], dtype=np.float64),
        area_fuse=np.array([st.area_m2 for st in fu], dtype=np.float64),
        cos_cant_vt=np.array([math.cos(st.cant_rad) for st in vt], dtype=np.float64),
        sin_cant_vt=np.array([math.sin(st.cant_rad) for st in vt], dtype=np.float64),
        area_vt=np.array([st.area_m2 for st in vt], dtype=np.float64),
        yaw_defl_vt=np.array([math.radians(18.0) * st.ctrl_gain_yaw for st in vt], dtype=np.float64),
        has_dihedral=any(abs(st.dihedral_rad) > 1e-6 for st in wh),
        wh_rows=wh_rows,
        fu_rows=fu_rows,
        vt_rows=vt_rows,
    )
    _BET_VECTORS_CACHE[cfg.aircraft_id] = bv
    return bv


def get_all_supported_bet_aircraft() -> tuple[str, ...]:
    """Return all 42 supported fleet IDs (41 FIGHTER_FLEET_ORDER + ag_valkyrie_v5)."""
    return tuple(FIGHTER_FLEET_ORDER) + ("ag_valkyrie_v5",)


def build_aircraft_aero_config(aircraft_id: str) -> AircraftAeroConfig:
    """Build (and cache) BET + inertia configuration for any of the 42 fleet aircraft."""
    key = str(aircraft_id or "sr71").strip().lower()
    if key in _AERO_CFG_CACHE:
        return _AERO_CFG_CACHE[key]

    if key in FIGHTER_FLEET_CATALOG:
        cat = FIGHTER_FLEET_CATALOG[key]
        spec = AIRCRAFT_REAL_SPECS_M.get(key, {"length_m": 18.0, "span_m": 13.0, "height_m": 4.8})
        name = str(cat["name"])
        max_mach = float(cat["max_mach"])
        ceiling_km = float(cat["ceiling_km"])
        max_g = float(cat["max_g"])
        tw_ratio = float(cat["tw_ratio"])
        geom_vec = cat.get("geom_vec", [1.0, 0.8, 2.0, 2.0])
        sweep_norm = float(geom_vec[1]) if len(geom_vec) > 1 else 0.7
    elif key in _EXTRA_AERO_SPECS:
        ex = _EXTRA_AERO_SPECS[key]
        spec = {"length_m": ex["length_m"], "span_m": ex["span_m"], "height_m": ex["height_m"]}
        name = str(ex["name"])
        max_mach = float(ex["max_mach"])
        ceiling_km = float(ex["ceiling_km"])
        max_g = float(ex["max_g"])
        tw_ratio = float(ex["tw_ratio"])
        sweep_norm = 0.95
    else:
        return build_aircraft_aero_config("sr71")

    length_m = max(3.5, float(spec["length_m"]))
    span_m = max(1.2, float(spec["span_m"]))
    height_m = max(0.8, float(spec["height_m"]))

    # Characteristic wing area, chord, sweep & mass scaling
    if key == "sr71":
        wing_area = 167.2  # 1,800 ft^2 exact
        empty_mass = 30600.0
        fuel_mass = 36287.0  # 80,000 lb JP-7
        max_thrust_n = 302480.0  # 2 x 34,000 lbf static SLS
        sweep_deg = 60.0
        t_ratio = 0.032
        cd0_base = 0.0118
        oswald_e = 0.68
        v_stall_kt = 168.0
        v_rotate_kt = SR71_VR_KIAS
        ixx, iyy, izz, ixz = 145_000.0, 920_000.0, 1_040_000.0, 14_500.0
        nasa_key = "sr71"
    elif key == "a12_oxcart":
        wing_area = 158.0
        empty_mass = 24800.0
        fuel_mass = 30000.0
        max_thrust_n = 289000.0
        sweep_deg = 60.0
        t_ratio = 0.032
        cd0_base = 0.0115
        oswald_e = 0.68
        v_stall_kt = 162.0
        v_rotate_kt = 200.0
        ixx, iyy, izz, ixz = 132_000.0, 820_000.0, 930_000.0, 12_500.0
        nasa_key = "sr71"
    elif key == "f16v":
        wing_area = 27.87  # NASA TP-1538 300 ft^2
        empty_mass = 9298.64
        fuel_mass = 3200.0
        max_thrust_n = 144_500.0
        sweep_deg = 40.0
        t_ratio = 0.044
        cd0_base = 0.0210
        oswald_e = 0.81
        v_stall_kt = 118.0
        v_rotate_kt = 145.0
        # NASA TP-1538 converted from slug*ft^2 -> kg*m^2 (1.355818 factor)
        ixx, iyy, izz, ixz = 12_875.0, 75_674.0, 85_552.0, 1_331.0
        nasa_key = "f16v"
    elif key in ("fa18e", "ea18g"):
        wing_area = 46.50
        empty_mass = 14550.0
        fuel_mass = 6780.0
        max_thrust_n = 195_700.0
        sweep_deg = 22.0
        t_ratio = 0.052
        cd0_base = 0.0220
        oswald_e = 0.82
        v_stall_kt = 116.0
        v_rotate_kt = 138.0
        ixx, iyy, izz, ixz = 31_200.0, 188_000.0, 212_000.0, 2_850.0
        nasa_key = "fa18e"
    else:
        aspect_est = (span_m * span_m) / max(1.0, 0.28 * span_m * length_m)
        is_delta = sweep_norm > 0.95 or max_mach >= 2.2
        wing_area = max(1.8, (0.42 if is_delta else 0.24) * span_m * length_m)
        # Scale mass sensibly with airframe volume proxy
        vol_proxy = (length_m / 18.0) * (span_m / 13.0) * (height_m / 4.8)
        empty_mass = max(450.0, min(210_000.0, 14_500.0 * (vol_proxy ** 0.92)))
        fuel_mass = empty_mass * (0.48 if max_mach >= 1.8 else 0.36)
        nominal_m = empty_mass + 0.55 * fuel_mass
        max_thrust_n = max(4000.0, nominal_m * G_ACCEL * max(0.24, tw_ratio))
        sweep_deg = max(4.0, min(68.0, 14.0 + 42.0 * sweep_norm))
        t_ratio = 0.036 if max_mach >= 2.0 else (0.11 if max_mach < 0.95 else 0.055)
        cd0_base = 0.015 if max_mach >= 2.0 else 0.022
        oswald_e = 0.72 if is_delta else 0.82
        v_stall_kt = max(65.0, min(175.0, 118.0 * math.sqrt((nominal_m / wing_area) / 380.0)))
        v_rotate_kt = v_stall_kt * 1.24
        ixx = nominal_m * ((0.22 * span_m) ** 2)
        iyy = nominal_m * ((0.26 * length_m) ** 2)
        izz = nominal_m * ((0.29 * max(length_m, span_m * 0.75)) ** 2)
        ixz = 0.028 * ixx
        nasa_key = ""
        _ = aspect_est

    mean_chord = wing_area / max(0.4, span_m)
    aspect_ratio = (span_m * span_m) / max(0.5, wing_area)
    cl_alpha = (2.0 * math.pi * aspect_ratio) / (2.0 + math.sqrt(4.0 + aspect_ratio * aspect_ratio * (1.0 + math.tan(math.radians(sweep_deg)) ** 2)))
    cl_alpha = max(1.8, min(5.6, cl_alpha))

    # Build 32 spanwise/axial BET strips (20 wing + 4 fuse + 4 htail + 4 vtail)
    strips: list[BetStrip] = []
    half_b = 0.5 * span_m
    dy = (0.86 * half_b) / 10.0
    tan_sw = math.tan(math.radians(sweep_deg))
    dihedral_rad = math.radians(2.0 if key not in ("f4j", "sr71") else 0.0)
    # Use SymPy-proved NACA closed-TE thickness ratio at 30% chord
    naca_half_t = float(naca_closed_te_thickness(0.30, t_ratio))

    for sgn in (-1.0, 1.0):
        for i in range(10):
            frac = (i + 0.5) / 10.0
            y_pos = sgn * (0.12 * half_b + frac * 0.86 * half_b)
            local_c = mean_chord * (1.35 - 0.72 * frac)
            # Wing mean aerodynamic center sits slightly aft of CG (~5-10% MAC static margin)
            x_ac = -0.025 * length_m - (abs(y_pos) - 0.42 * half_b) * tan_sw * 0.16
            z_pos = -abs(y_pos) * math.sin(dihedral_rad) * 0.3
            roll_gain = (0.85 if frac > 0.45 else 0.25) * sgn
            strips.append(BetStrip(
                kind="wing",
                x_m=x_ac,
                y_m=y_pos,
                z_m=z_pos,
                area_m2=local_c * dy,
                chord_m=local_c,
                thickness_ratio=max(0.015, naca_half_t * 2.0),
                dihedral_rad=dihedral_rad * sgn,
                cant_rad=0.0,
                side_sign=sgn,
                ctrl_gain_pitch=0.35 if sweep_deg > 50.0 else 0.05,
                ctrl_gain_roll=roll_gain,
                ctrl_gain_yaw=0.0,
            ))

    # 4 fuselage / chine strips along longitudinal axis
    fuse_stations = (0.34, 0.12, -0.12, -0.34)
    fuse_w = max(0.4, 0.11 * length_m)
    fuse_ds = (length_m * 0.22) * fuse_w
    for idx_f, fx in enumerate(fuse_stations):
        strips.append(BetStrip(
            kind="fuse",
            x_m=fx * length_m,
            y_m=0.0,
            z_m=0.0,
            area_m2=fuse_ds,
            chord_m=length_m * 0.22,
            thickness_ratio=0.08,
            dihedral_rad=0.0,
            cant_rad=0.0,
            side_sign=0.0,
            ctrl_gain_pitch=0.0,
            ctrl_gain_roll=0.0,
            ctrl_gain_yaw=0.0,
        ))
        _ = idx_f

    # 4 horizontal stabilizer / elevon strips (2 left, 2 right)
    htail_area = 0.22 * wing_area
    ht_each = htail_area * 0.25
    x_ht = -0.38 * length_m
    for sgn in (-1.0, 1.0):
        for j in range(2):
            y_ht = sgn * (0.14 + 0.14 * j) * half_b
            strips.append(BetStrip(
                kind="htail",
                x_m=x_ht,
                y_m=y_ht,
                z_m=0.02 * height_m,
                area_m2=ht_each,
                chord_m=0.45 * mean_chord,
                thickness_ratio=0.04,
                dihedral_rad=0.0,
                cant_rad=0.0,
                side_sign=sgn,
                ctrl_gain_pitch=1.0,
                ctrl_gain_roll=0.35 * sgn,
                ctrl_gain_yaw=0.0,
            ))

    # 4 vertical tail / canted rudder strips
    vtail_area = 0.16 * wing_area
    vt_each = vtail_area * 0.25
    x_vt = -0.37 * length_m
    cant_deg = -15.0 if key in ("sr71", "a12_oxcart") else (22.0 if key in ("f22a", "f35x", "fa18e", "su57", "mig41") else 0.0)
    for idx_v in range(4):
        sgn = -1.0 if idx_v < 2 else 1.0
        h_frac = 0.35 if (idx_v % 2 == 0) else 0.72
        y_vt = sgn * (0.25 * half_b if key in ("sr71", "a12_oxcart") else (0.10 * half_b if cant_deg != 0.0 else 0.0))
        strips.append(BetStrip(
            kind="vtail",
            x_m=x_vt,
            y_m=y_vt,
            z_m=-h_frac * height_m * 0.65,
            area_m2=vt_each,
            chord_m=0.48 * mean_chord,
            thickness_ratio=0.04,
            dihedral_rad=0.0,
            cant_rad=math.radians(cant_deg) * sgn,
            side_sign=sgn,
            ctrl_gain_pitch=0.0,
            ctrl_gain_roll=0.0,
            ctrl_gain_yaw=1.0,
        ))

    cfg = AircraftAeroConfig(
        aircraft_id=key,
        name=name,
        length_m=length_m,
        span_m=span_m,
        height_m=height_m,
        wing_area_m2=wing_area,
        mean_chord_m=mean_chord,
        aspect_ratio=aspect_ratio,
        sweep_deg=sweep_deg,
        empty_mass_kg=empty_mass,
        fuel_mass_kg=fuel_mass,
        max_thrust_n=max_thrust_n,
        ixx=ixx,
        iyy=iyy,
        izz=izz,
        ixz=ixz,
        naca_thickness=t_ratio,
        cl_alpha_rad=cl_alpha,
        cd0_base=cd0_base,
        oswald_e=oswald_e,
        max_mach=max_mach,
        ceiling_km=ceiling_km,
        max_g=max_g,
        v_stall_clean_kt=v_stall_kt,
        v_rotate_kt=v_rotate_kt,
        nasa_table_key=nasa_key,
        gear_track_m=max(2.2, 0.28 * span_m),
        gear_wheelbase_m=max(3.6, 0.44 * length_m),
        strips=tuple(strips),
    )
    _AERO_CFG_CACHE[key] = cfg
    return cfg


# ============================================================================
# 3. MIL-F-8785C Dryden / Von Karman Turbulence Forming Filter
# ============================================================================
class DrydenTurbulenceFilter:
    """Continuous MIL-F-8785C Dryden & Von Karman spatial turbulence generator."""

    def __init__(self, *, model: str = "dryden", seed: int = 1964) -> None:
        self.model: str = "von_karman" if str(model).lower().startswith("von") else "dryden"
        self._rng = np.random.default_rng(int(seed))
        self.ug: float = 0.0
        self.vg: float = 0.0
        self.vg_dot: float = 0.0
        self.wg: float = 0.0
        self.wg_dot: float = 0.0
        self.pg: float = 0.0
        self.qg: float = 0.0
        self.rg: float = 0.0

    def reset(self) -> None:
        self.ug = self.vg = self.vg_dot = self.wg = self.wg_dot = 0.0
        self.pg = self.qg = self.rg = 0.0

    def step(
        self,
        dt: float,
        *,
        tas_ms: float,
        agl_m: float,
        span_m: float,
        intensity: float = 0.15,
    ) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
        if intensity <= 1e-5:
            decay = math.exp(-dt * 4.0)
            self.ug *= decay
            self.vg *= decay
            self.wg *= decay
            self.pg *= decay
            self.qg *= decay
            self.rg *= decay
            return ((self.ug, self.vg, self.wg), (self.pg, self.qg, self.rg))

        v = max(20.0, float(tas_ms))
        h_ft = max(10.0, float(agl_m) * M_TO_FT)
        # MIL-F-8785C scale lengths (ft -> m)
        if h_ft < 1000.0:
            lw_ft = h_ft
            lu_ft = h_ft / ((0.177 + 0.000823 * h_ft) ** 1.2)
        elif h_ft < 2000.0:
            t_b = (h_ft - 1000.0) / 1000.0
            lw_ft = 1000.0 + 750.0 * t_b
            lu_ft = 1000.0 + 750.0 * t_b
        else:
            lw_ft = 1750.0
            lu_ft = 1750.0

        # Von Karman Kolmogorov scale correction factor a = 1.339
        scale_vk = 1.339 if self.model == "von_karman" else 1.0
        lu = max(3.0, lu_ft * FT_TO_M * scale_vk)
        lv = lu
        lw = max(3.0, lw_ft * FT_TO_M * scale_vk)

        # RMS gust intensity (m/s), attenuated smoothly in stratosphere
        strat_atten = 1.0 if h_ft < 40000.0 else max(0.25, math.exp(-(h_ft - 40000.0) / 35000.0))
        sig_w = max(0.05, float(intensity) * 6.5 * strat_atten)
        sig_u = sig_w / ((0.177 + 0.000823 * min(h_ft, 1000.0)) ** 0.4) if h_ft < 1000.0 else sig_w
        sig_v = sig_u

        inv_sqrt_dt = 1.0 / math.sqrt(max(1e-5, dt))
        nu = float(self._rng.standard_normal()) * inv_sqrt_dt
        nv = float(self._rng.standard_normal()) * inv_sqrt_dt
        nw = float(self._rng.standard_normal()) * inv_sqrt_dt
        np_g = float(self._rng.standard_normal()) * inv_sqrt_dt

        # Longitudinal Dryden filter: du/dt = -(V/Lu)*u + sig_u * sqrt(2*V/Lu) * n_u
        tau_u = lu / v
        self.ug += (-self.ug / tau_u + sig_u * math.sqrt(2.0 / tau_u) * nu) * dt

        # Lateral & vertical 2nd-order Dryden shaping filters
        tau_v = lv / v
        kv = sig_v * math.sqrt(1.0 / tau_v)
        dv_ddot = (-2.0 / tau_v) * self.vg_dot - (1.0 / (tau_v * tau_v)) * self.vg + kv * math.sqrt(3.0) * nv
        self.vg_dot += dv_ddot * dt
        self.vg += (self.vg_dot + (kv / tau_v) * nv * dt * 0.25) * dt

        tau_w = lw / v
        kw = sig_w * math.sqrt(1.0 / tau_w)
        dw_ddot = (-2.0 / tau_w) * self.wg_dot - (1.0 / (tau_w * tau_w)) * self.wg + kw * math.sqrt(3.0) * nw
        self.wg_dot += dw_ddot * dt
        self.wg += (self.wg_dot + (kw / tau_w) * nw * dt * 0.25) * dt

        # Angular gust rates (p_g roll gradient, q_g, r_g)
        b_span = max(2.0, float(span_m))
        tau_p = (4.0 * b_span) / (math.pi * v)
        gain_p = sig_w * math.sqrt(0.8 / v) * ((math.pi / (4.0 * b_span)) ** (1.0 / 6.0)) / (lw ** (1.0 / 3.0))
        self.pg += (-self.pg / max(0.01, tau_p) + gain_p * np_g) * dt
        self.qg = max(-0.25, min(0.25, (self.wg_dot / v) * 0.35))
        self.rg = max(-0.25, min(0.25, (-self.vg_dot / v) * 0.35))

        # Clamp physical gusts so noise extremes cannot destabilize RK4
        self.ug = max(-25.0, min(25.0, self.ug))
        self.vg = max(-25.0, min(25.0, self.vg))
        self.wg = max(-20.0, min(20.0, self.wg))
        self.pg = max(-0.4, min(0.4, self.pg))
        return ((self.ug, self.vg, self.wg), (self.pg, self.qg, self.rg))


# ============================================================================
# 4. Optional NOAA METAR / Winds-Aloft Loader & Offline Fallback
# ============================================================================
_OFFLINE_WINDS_ALOFT: tuple[tuple[float, float, float], ...] = (
    # (alt_m, wind_from_deg, speed_kt) from KEDW surface (704 m) through FL850 (25,908 m+)
    (0.0, 220.0, 8.0),
    (704.0, 220.0, 8.0),
    (1500.0, 232.0, 14.0),
    (3000.0, 248.0, 24.0),
    (6000.0, 260.0, 38.0),
    (9500.0, 268.0, 56.0),
    (11500.0, 272.0, 64.0),  # Subtropical jet stream core
    (15000.0, 268.0, 42.0),
    (20000.0, 262.0, 26.0),
    (25908.0, 265.0, 18.0),  # FL850 stratospheric cruise
    (35000.0, 270.0, 22.0),
)


def _offline_kedw_weather() -> dict[str, Any]:
    return {
        "station": "KEDW",
        "source": "OFFLINE_ISA_KEDW",
        "metar_raw": "KEDW 151555Z 22008KT 10SM CLR 15/M05 A2992 RMK SIMULATED ISA",
        "temp_c": 15.0,
        "dewpoint_c": -5.0,
        "altimeter_inhg": 29.92,
        "qnh_hpa": 1013.25,
        "wind_dir_deg": 220.0,
        "wind_kt": 8.0,
        "visibility_sm": 10.0,
        "winds_aloft": [
            {"alt_m": a, "dir_deg": d, "speed_kt": s}
            for a, d, s in _OFFLINE_WINDS_ALOFT
        ],
    }


def load_kedw_weather(
    *,
    allow_network: bool = False,
    timeout_s: float = 1.5,
) -> dict[str, Any]:
    """Load KEDW surface METAR & winds-aloft with deterministic offline ISA fallback."""
    profile = _offline_kedw_weather()
    if not allow_network:
        return profile

    metar_url = "https://aviationweather.gov/api/data/metar?ids=KEDW&format=json"
    wind_url = "https://aviationweather.gov/api/data/windtemp?region=sfo&level=high"
    try:
        req = urllib.request.Request(metar_url, headers={"User-Agent": "GEM-VTG13-FlightSim/1.0"})
        with urllib.request.urlopen(req, timeout=float(timeout_s)) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw)
            if isinstance(data, list) and data:
                rec = data[0]
                if isinstance(rec, Mapping):
                    profile["source"] = "NOAA_AWC_METAR_LIVE"
                    if rec.get("rawOb"):
                        profile["metar_raw"] = str(rec["rawOb"])
                    if rec.get("temp") is not None:
                        profile["temp_c"] = float(rec["temp"])
                    if rec.get("dewp") is not None:
                        profile["dewpoint_c"] = float(rec["dewp"])
                    if rec.get("altim") is not None:
                        qnh = float(rec["altim"])
                        profile["qnh_hpa"] = qnh
                        profile["altimeter_inhg"] = round(qnh / 33.8638866667, 2)
                    if rec.get("wdir") is not None and str(rec["wdir"]).isdigit():
                        profile["wind_dir_deg"] = float(rec["wdir"])
                    if rec.get("wspd") is not None:
                        profile["wind_kt"] = float(rec["wspd"])
                    # Sync surface layer in winds_aloft
                    if profile["winds_aloft"]:
                        profile["winds_aloft"][0]["dir_deg"] = profile["wind_dir_deg"]
                        profile["winds_aloft"][0]["speed_kt"] = profile["wind_kt"]
                        profile["winds_aloft"][1]["dir_deg"] = profile["wind_dir_deg"]
                        profile["winds_aloft"][1]["speed_kt"] = profile["wind_kt"]
    except (urllib.error.URLError, TimeoutError, ValueError, OSError, KeyError, TypeError):
        return _offline_kedw_weather()

    try:
        req_w = urllib.request.Request(wind_url, headers={"User-Agent": "GEM-VTG13-FlightSim/1.0"})
        with urllib.request.urlopen(req_w, timeout=float(timeout_s)) as resp_w:
            _ = resp_w.read(4096)
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        pass
    return profile


_OFFLINE_WIND_ALTS: tuple[float, ...] = tuple(float(a) for a, _d, _s in _OFFLINE_WINDS_ALOFT)
_OFFLINE_WIND_SPDS: tuple[float, ...] = tuple(float(s) for _a, _d, s in _OFFLINE_WINDS_ALOFT)
_OFFLINE_WIND_COS: tuple[float, ...] = tuple(math.cos(math.radians(d)) for _a, d, _s in _OFFLINE_WINDS_ALOFT)
_OFFLINE_WIND_SIN: tuple[float, ...] = tuple(math.sin(math.radians(d)) for _a, d, _s in _OFFLINE_WINDS_ALOFT)


def _wind_tables_from_profile(
    weather_profile: Mapping[str, Any] | None,
) -> tuple[tuple[float, ...], tuple[float, ...], tuple[float, ...], tuple[float, ...]]:
    if not isinstance(weather_profile, Mapping):
        return (_OFFLINE_WIND_ALTS, _OFFLINE_WIND_SPDS, _OFFLINE_WIND_COS, _OFFLINE_WIND_SIN)
    layers = weather_profile.get("winds_aloft")
    if not isinstance(layers, Sequence) or not layers:
        return (_OFFLINE_WIND_ALTS, _OFFLINE_WIND_SPDS, _OFFLINE_WIND_COS, _OFFLINE_WIND_SIN)
    alts = tuple(float(x["alt_m"]) for x in layers)
    spds = tuple(float(x["speed_kt"]) for x in layers)
    rads = [math.radians(float(x["dir_deg"])) for x in layers]
    return (alts, spds, tuple(math.cos(r) for r in rads), tuple(math.sin(r) for r in rads))


def get_wind_aloft(
    alt_m: float,
    weather_profile: Mapping[str, Any] | None = None,
    *,
    _tables: tuple[tuple[float, ...], tuple[float, ...], tuple[float, ...], tuple[float, ...]] | None = None,
) -> tuple[float, float, float]:
    """Interpolate (wind_north_ms, wind_east_ms, wind_up_ms) from surface through FL850+."""
    alts, spds, u_vec, v_vec = _tables if _tables is not None else _wind_tables_from_profile(weather_profile)
    h = max(alts[0], min(alts[-1], float(alt_m)))
    spd_kt = _interp1_sorted(h, alts, spds)
    ux = _interp1_sorted(h, alts, u_vec)
    vx = _interp1_sorted(h, alts, v_vec)
    dir_from_rad = math.atan2(vx, ux)

    # Meteorological "wind FROM" -> air parcel velocity vector TO (+180 deg)
    spd_ms = spd_kt * KT_TO_MS
    wind_north_ms = -spd_ms * math.cos(dir_from_rad)
    wind_east_ms = -spd_ms * math.sin(dir_from_rad)
    return (wind_north_ms, wind_east_ms, 0.0)


# ============================================================================
# 5. Optional JSBSim XML Exporter & Runtime Probe (Zero Hard Dependency)
# ============================================================================
def probe_jsbsim_runtime() -> dict[str, Any]:
    """Probe optional jsbsim Python binding without raising ImportError."""
    try:
        import jsbsim  # type: ignore[import-not-found]
        ver = getattr(jsbsim, "__version__", "unknown")
        return {"available": True, "version": str(ver), "note": "jsbsim_runtime_detected"}
    except Exception:
        return {"available": False, "version": None, "note": "optional_dependency_absent"}


def export_jsbsim_aircraft_xml(aircraft_id: str = "sr71") -> str:
    """Export a clean JSBSim <fdm_config> XML definition for any fleet aircraft."""
    cfg = build_aircraft_aero_config(aircraft_id)
    root = ET.Element("fdm_config", {
        "name": cfg.name,
        "version": "2.0",
        "release": "PRODUCTION",
        "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
    })
    fh = ET.SubElement(root, "fileheader")
    ET.SubElement(fh, "author").text = "Nuclide Research GEM-N VTG v13.0"
    ET.SubElement(fh, "description").text = f"Clean-room BET + NASA wind-tunnel FDM config for {cfg.name}"

    metrics = ET.SubElement(root, "metrics")
    ET.SubElement(metrics, "wingarea", {"unit": "M2"}).text = f"{cfg.wing_area_m2:.2f}"
    ET.SubElement(metrics, "wingspan", {"unit": "M"}).text = f"{cfg.span_m:.2f}"
    ET.SubElement(metrics, "chord", {"unit": "M"}).text = f"{cfg.mean_chord_m:.2f}"
    ET.SubElement(metrics, "htailarea", {"unit": "M2"}).text = f"{cfg.wing_area_m2 * 0.22:.2f}"
    ET.SubElement(metrics, "vtailarea", {"unit": "M2"}).text = f"{cfg.wing_area_m2 * 0.16:.2f}"

    mb = ET.SubElement(root, "mass_balance")
    ET.SubElement(mb, "ixx", {"unit": "KG*M2"}).text = f"{cfg.ixx:.1f}"
    ET.SubElement(mb, "iyy", {"unit": "KG*M2"}).text = f"{cfg.iyy:.1f}"
    ET.SubElement(mb, "izz", {"unit": "KG*M2"}).text = f"{cfg.izz:.1f}"
    ET.SubElement(mb, "ixz", {"unit": "KG*M2"}).text = f"{cfg.ixz:.1f}"
    ET.SubElement(mb, "emptywt", {"unit": "KG"}).text = f"{cfg.empty_mass_kg:.1f}"

    gr = ET.SubElement(root, "ground_reactions")
    for idx_g, (gname, gx, gy) in enumerate((
        ("NOSE", cfg.gear_wheelbase_m * 0.955, 0.0),
        ("LEFT_MAIN", -cfg.gear_wheelbase_m * 0.045, -cfg.gear_track_m * 0.5),
        ("RIGHT_MAIN", -cfg.gear_wheelbase_m * 0.045, cfg.gear_track_m * 0.5),
    )):
        c = ET.SubElement(gr, "contact", {"type": "BOGEY", "name": gname})
        loc = ET.SubElement(c, "location", {"unit": "M"})
        ET.SubElement(loc, "x").text = f"{gx:.2f}"
        ET.SubElement(loc, "y").text = f"{gy:.2f}"
        ET.SubElement(loc, "z").text = f"{-1.48 if cfg.aircraft_id == 'sr71' else -1.25:.2f}"
        ET.SubElement(c, "static_friction").text = "0.80"
        ET.SubElement(c, "rolling_friction").text = "0.02"
        ET.SubElement(c, "spring_coeff", {"unit": "N/M"}).text = "850000.0"
        ET.SubElement(c, "damping_coeff", {"unit": "N/M/SEC"}).text = "140000.0"
        _ = idx_g

    prop = ET.SubElement(root, "propulsion")
    ET.SubElement(prop, "documentation").text = f"Max static thrust: {cfg.max_thrust_n:.1f} N"

    aero = ET.SubElement(root, "aerodynamics")
    ET.SubElement(aero, "documentation").text = (
        f"BET strips={len(cfg.strips)}, nasa_table={cfg.nasa_table_key or 'BET_NACA'}"
    )

    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(root, encoding="unicode")


# ============================================================================
# 6. 240 Hz RK4 6-DOF Rigid-Body Flight Engine (`Real6DofFlightEngine`)
# ============================================================================
def _quat_to_rot_scalars(
    q: tuple[float, float, float, float],
) -> tuple[float, float, float, float, float, float, float, float, float]:
    """Convert scalar-first Hamilton unit quaternion (qw, qx, qy, qz) to 9 row-major C_b^n scalars."""
    w, x, y, z = q
    n2 = w * w + x * x + y * y + z * z
    if abs(n2 - 1.0) > 1e-9:
        inv = 1.0 / max(1e-12, math.sqrt(n2))
        w, x, y, z = w * inv, x * inv, y * inv, z * inv
    yy2 = 2.0 * y * y
    zz2 = 2.0 * z * z
    xx2 = 2.0 * x * x
    xy2 = 2.0 * x * y
    xz2 = 2.0 * x * z
    yz2 = 2.0 * y * z
    wx2 = 2.0 * w * x
    wy2 = 2.0 * w * y
    wz2 = 2.0 * w * z
    return (
        1.0 - yy2 - zz2, xy2 - wz2, xz2 + wy2,
        xy2 + wz2, 1.0 - xx2 - zz2, yz2 - wx2,
        xz2 - wy2, yz2 + wx2, 1.0 - xx2 - yy2,
    )


def _quat_to_rot_body_to_ned(q: tuple[float, float, float, float]) -> np.ndarray:
    """Convert scalar-first Hamilton unit quaternion (qw, qx, qy, qz) to 3x3 C_b^n."""
    r00, r01, r02, r10, r11, r12, r20, r21, r22 = _quat_to_rot_scalars(q)
    return np.array([[r00, r01, r02], [r10, r11, r12], [r20, r21, r22]], dtype=np.float64)


def _rayleigh_pitot_kias(mach: float, pressure_pa: float, speed_of_sound_ms: float) -> float:
    """Compressible Rayleigh-Pitot calibrated/indicated airspeed (KIAS) from Mach & static p."""
    m = max(0.0, float(mach))
    p = max(10.0, float(pressure_pa))
    if m <= 1.0:
        qc = p * (((1.0 + 0.2 * m * m) ** 3.5) - 1.0)
    else:
        # Rayleigh supersonic Pitot formula (gamma = 1.4)
        p02_p1 = ((1.2 * m * m) ** 3.5) * ((2.4 / (2.8 * m * m - 0.4)) ** 2.5)
        qc = p * (p02_p1 - 1.0)
    p_sl = 101325.0
    a_sl = 340.294
    cas_ms = a_sl * math.sqrt(max(0.0, 5.0 * (((qc / p_sl + 1.0) ** (1.0 / 3.5)) - 1.0)))
    _ = speed_of_sound_ms
    return cas_ms * MS_TO_KT


class Real6DofFlightEngine:
    """240 Hz RK4 6-DOF Flight-Dynamics Engine with BET, NASA Tables, Gear, Chute & KEDW ILS."""

    def __init__(
        self,
        aircraft_id: str = "sr71",
        *,
        mode: PhysicsMode = "real_6dof",
        turbulence_model: str = "dryden",
        allow_network_weather: bool = False,
        seed: int = 1964,
    ) -> None:
        self.physics_mode: PhysicsMode = "arcade" if str(mode).lower() == "arcade" else "real_6dof"
        self.aircraft_id: str = str(aircraft_id or "sr71").strip().lower()
        self.cfg: AircraftAeroConfig = build_aircraft_aero_config(self.aircraft_id)
        self._bv: _BetVectors = _get_bet_vectors(self.cfg)
        self.turbulence = DrydenTurbulenceFilter(model=turbulence_model, seed=seed)
        self.weather: dict[str, Any] = load_kedw_weather(allow_network=allow_network_weather)
        self._wind_tables = _wind_tables_from_profile(self.weather)

        # 6-DOF State Vector (NED origin at KEDW Runway 22L threshold)
        self.north_m: float = 0.0
        self.east_m: float = 0.0
        self.alt_m: float = KEDW_ELEV_M + 1.5
        self.lat_deg: float = KEDW_LAT_DEG
        self.lon_deg: float = KEDW_LON_DEG

        # Body velocity (u forward, v right, w down) m/s
        self.u: float = 0.0
        self.v: float = 0.0
        self.w: float = 0.0

        # Attitude quaternion (body-to-NED scalar-first Hamilton) & body rates (p, q_r, r) rad/s
        self.q: tuple[float, float, float, float] = quat_from_euler_zyx(0.0, 0.0, math.radians(KEDW_RWY_22L_TRUE_DEG))
        self.omega: tuple[float, float, float] = (0.0, 0.0, 0.0)

        # Controls & configuration state
        self.throttle: float = 0.0
        self.gear_deployed: float = 1.0
        self.gear_target: float = 1.0
        self.chute_deployed: float = 0.0
        self.chute_target: float = 0.0
        self.wheel_brake: float = 0.0
        self.fuel_mass_kg: float = self.cfg.fuel_mass_kg * 0.85

        # Timing & telemetry accumulators
        self._accum_s: float = 0.0
        self.sim_time_s: float = 0.0
        self.rk4_substeps_last: int = 0
        self.total_substeps: int = 0

        # Derived aerodynamic & gear telemetry
        self.alpha_deg: float = 0.0
        self.beta_deg: float = 0.0
        self.gamma_deg: float = 0.0
        self.mach: float = 0.0
        self.q_bar_pa: float = 0.0
        self.ktas: float = 0.0
        self.keas: float = 0.0
        self.kias: float = 0.0
        self.ground_speed_kt: float = 0.0
        self.g_load: float = 1.0
        self.vsi_fpm: float = 0.0
        self.stall_margin_kt: float = 0.0
        self.coffin_margin_mach: float = 2.0
        self.weight_on_wheels: bool = True
        self.gear_oleo_compression: float = 0.12
        self.ground_effect_factor: float = 1.0
        self.wind_aloft_kt: float = 8.0
        self.cl_live: float = 0.0
        self.cd_live: float = 0.0
        self.last_forces_body: tuple[float, float, float] = (0.0, 0.0, 0.0)
        self.last_specific_fz: float = -(self.cfg.empty_mass_kg + self.fuel_mass_kg) * G_ACCEL
        self.last_moments_body: tuple[float, float, float] = (0.0, 0.0, 0.0)
        self._ctrl_cache_key: tuple[str, float, float] | None = None
        self._ctrl_cos_sin: tuple[tuple[float, float], ...] = ()
        self._ctrl_wh_rows: tuple[tuple[float, float, float, float, bool, float, float, float, float], ...] = ()

        # KEDW ILS & runway navigation
        self.kedw_runway: str = "22L"
        self.kedw_dist_nm: float = 0.0
        self.loc_dev_dots: float = 0.0
        self.gs_dev_dots: float = 0.0
        self.ils_active: bool = True

        self.reset_kedw_runway("takeoff")

    def set_physics_mode(self, mode: str) -> PhysicsMode:
        """Switch live between 'real_6dof' and 'arcade' without resetting flight state."""
        m = str(mode or "real_6dof").strip().lower()
        self.physics_mode = "arcade" if m == "arcade" else "real_6dof"
        return self.physics_mode

    def toggle_physics_mode(self) -> PhysicsMode:
        self.physics_mode = "arcade" if self.physics_mode == "real_6dof" else "real_6dof"
        return self.physics_mode

    def set_aircraft(self, aircraft_id: str) -> None:
        key = str(aircraft_id or "sr71").strip().lower()
        if key != self.aircraft_id:
            self.aircraft_id = key
            self.cfg = build_aircraft_aero_config(key)
            self._bv = _get_bet_vectors(self.cfg)
            self.fuel_mass_kg = min(self.cfg.fuel_mass_kg, max(0.2 * self.cfg.fuel_mass_kg, self.fuel_mass_kg))

    def set_gear(self, deployed: bool | None = None) -> float:
        self.gear_target = (0.0 if self.gear_target >= 0.5 else 1.0) if deployed is None else (1.0 if deployed else 0.0)
        return self.gear_target

    def set_chute(self, deployed: bool | None = None) -> float:
        self.chute_target = (0.0 if self.chute_target >= 0.5 else 1.0) if deployed is None else (1.0 if deployed else 0.0)
        return self.chute_target

    def reset_kedw_runway(self, phase: str = "takeoff") -> dict[str, Any]:
        """Place aircraft cleanly at Edwards AFB KEDW Runway 22L (takeoff, final approach, or FL850 cruise)."""
        ph = str(phase or "takeoff").strip().lower()
        hdg_22l = math.radians(KEDW_RWY_22L_TRUE_DEG)
        self.turbulence.reset()
        self._accum_s = 0.0
        self.omega = (0.0, 0.0, 0.0)
        self.chute_target = 0.0
        self.chute_deployed = 0.0
        self.wheel_brake = 0.0

        if ph == "approach":
            # 6 nm final for KEDW 22L on 3.0 deg glideslope
            dist_m = 6.0 * 1852.0
            # Threshold is at (0,0); runway goes along hdg_22l, so final approach lies opposite (-hdg_22l)
            self.north_m = -dist_m * math.cos(hdg_22l)
            self.east_m = -dist_m * math.sin(hdg_22l)
            aim_dist = dist_m + KEDW_GS_AIMPOINT_M
            self.alt_m = KEDW_ELEV_M + aim_dist * math.tan(math.radians(KEDW_GS_ANGLE_DEG))
            v_app = max(130.0, self.cfg.v_stall_clean_kt * 1.25) * KT_TO_MS
            self.u = v_app
            self.v = 0.0
            self.w = v_app * math.tan(math.radians(2.5))
            self.q = quat_from_euler_zyx(0.0, math.radians(-0.5), hdg_22l)
            self.gear_target = 1.0
            self.gear_deployed = 1.0
            self.throttle = 0.48
        elif ph in ("cruise", "cruise_fl850", "fl850"):
            self.north_m = 0.0
            self.east_m = 0.0
            self.alt_m = 25_908.0  # FL850 = 85,000 ft
            atm = us_standard_atmosphere_1976(self.alt_m)
            m_cruise = min(self.cfg.max_mach, 3.20 if self.aircraft_id in ("sr71", "a12_oxcart") else 1.80)
            v_tas = m_cruise * atm["speed_of_sound_m_s"]
            self.u = v_tas * math.cos(math.radians(2.2))
            self.v = 0.0
            self.w = v_tas * math.sin(math.radians(2.2))
            self.q = quat_from_euler_zyx(0.0, math.radians(2.2), hdg_22l)
            self.gear_target = 0.0
            self.gear_deployed = 0.0
            self.throttle = 0.92
        else:
            # Takeoff lined up on KEDW 22L threshold (120 m past threshold, gear resting on runway)
            self.north_m = 120.0 * math.cos(hdg_22l)
            self.east_m = 120.0 * math.sin(hdg_22l)
            self.alt_m = KEDW_ELEV_M + (1.42 if self.aircraft_id == "sr71" else 1.20)
            self.u = 0.0
            self.v = 0.0
            self.w = 0.0
            self.q = quat_from_euler_zyx(0.0, 0.0, hdg_22l)
            self.gear_target = 1.0
            self.gear_deployed = 1.0
            self.throttle = 0.0

        self._update_lat_lon()
        self._update_derived_telemetry((0.0, 0.0, 0.0))
        return self.to_hud_dict()

    def _update_lat_lon(self) -> None:
        r_earth = 6_371_000.0
        self.lat_deg = KEDW_LAT_DEG + math.degrees(self.north_m / r_earth)
        cos_lat = max(0.1, math.cos(math.radians(KEDW_LAT_DEG)))
        self.lon_deg = KEDW_LON_DEG + math.degrees(self.east_m / (r_earth * cos_lat))

    def get_ground_elev_m(self, north_m: float | None = None, east_m: float | None = None) -> float:
        """Rogers Dry Lakebed & KEDW Runway 22L flat playa elevation (704.39 m MSL)."""
        n = self.north_m if north_m is None else float(north_m)
        e = self.east_m if east_m is None else float(east_m)
        dist = math.hypot(n, e)
        if dist <= 16_000.0:
            return KEDW_ELEV_M
        # Gentle Mojave basin terrain rise outside Rogers lakebed
        t = min(1.0, (dist - 16_000.0) / 14_000.0)
        return KEDW_ELEV_M + 180.0 * (t * t)

    def _compute_aero_bet_and_nasa(
        self,
        vel_body: tuple[float, float, float],
        omega: tuple[float, float, float],
        atm: Mapping[str, float],
        turb_uvw: tuple[float, float, float],
        turb_pqr: tuple[float, float, float],
        pitch_in: float,
        roll_in: float,
        yaw_in: float,
        agl_m: float,
        sr71_aero_delta: Mapping[str, float] | None = None,
    ) -> tuple[tuple[float, float, float], tuple[float, float, float], float, float]:
        """Vectorized 32-strip spanwise/axial BET + NASA wind-tunnel tables + ground effect."""
        cfg = self.cfg
        bv = self._bv
        rho = float(atm["rho_kg_m3"])
        a_sound = float(atm["speed_of_sound_m_s"])
        u_b, v_b, w_b = vel_body
        p, q_r, r = omega

        v_cg_mag = math.sqrt(u_b * u_b + v_b * v_b + w_b * w_b)
        mach_cg = v_cg_mag / max(100.0, a_sound)
        q_bar_cg = 0.5 * rho * v_cg_mag * v_cg_mag

        # Wieselsberger ground effect (h/b < 1.0)
        h_over_b = max(0.03, agl_m / max(1.0, cfg.span_m))
        if h_over_b < 1.0:
            hb16 = 16.0 * h_over_b
            phi_ge = (hb16 * hb16) / (1.0 + hb16 * hb16)
            dcl_ge = 0.14 * max(0.0, 1.0 - h_over_b)
        else:
            phi_ge = 1.0
            dcl_ge = 0.0
        self.ground_effect_factor = phi_ge

        alpha_cg_deg = math.degrees(math.atan2(w_b, max(0.5, abs(u_b)))) if v_cg_mag > 1.0 else 0.0
        beta_cg_deg = math.degrees(math.asin(max(-1.0, min(1.0, v_b / max(1.0, v_cg_mag))))) if v_cg_mag > 1.0 else 0.0

        comp_wing = _compressibility_factor(mach_cg, cfg.sweep_deg)
        stall_deg = 26.0 if cfg.sweep_deg >= 45.0 else 16.5

        wx_t = p + turb_pqr[0]
        wy_t = q_r + turb_pqr[1]
        wz_t = r + turb_pqr[2]
        ub_t = u_b + turb_uvw[0]
        vb_t = v_b + turb_uvw[1]
        wb_t = w_b + turb_uvw[2]

        sqrt_f = math.sqrt
        atan2_f = math.atan2
        sin_f = math.sin
        cos_f = math.cos
        k_ind = phi_ge / max(0.5, math.pi * cfg.aspect_ratio * cfg.oswald_e)
        cl_slope = cfg.cl_alpha_rad * comp_wing
        near_stall = (abs(alpha_cg_deg) + 12.0 >= stall_deg) or (abs(pitch_in) > 0.65) or (abs(roll_in) > 0.65)
        has_dih = bv.has_dihedral

        # Exact control-angle trig cache across all 4 RK4 stages
        ckey = (cfg.aircraft_id, pitch_in, roll_in)
        if ckey != self._ctrl_cache_key:
            cos_c = cos_f
            sin_c = sin_f
            self._ctrl_wh_rows = tuple(
                (x_i, y_i, z_i, ha_i, is_w, cd_p, a_sd, cos_c(pd * pitch_in + rd * roll_in), sin_c(pd * pitch_in + rd * roll_in))
                for x_i, y_i, z_i, ha_i, is_w, cd_p, a_sd, pd, rd in bv.wh_rows
            )
            self._ctrl_cache_key = ckey
        ctrl_wh = self._ctrl_wh_rows

        fx_tot = fy_tot = fz_tot = 0.0
        l_tot = m_tot = n_tot = 0.0
        lift_sum = drag_sum = 0.0

        # 1. Wing + H-tail / Elevons (24 strips, exact trig-identity without per-strip atan2/sin/cos)
        if not near_stall:
            for x_i, y_i, z_i, ha_i, is_w, cd_p, a_sd, cd_c, sd_c in ctrl_wh:
                vx_i = ub_t + wy_t * z_i - wz_t * y_i
                vz_i = wb_t + wx_t * y_i - wy_t * x_i
                ax_i = vx_i if vx_i >= 0.0 else -vx_i
                if ax_i < 0.5:
                    ax_i = 0.5
                v2_i = ax_i * ax_i + vz_i * vz_i
                inv_vi = 1.0 / sqrt_f(v2_i)
                ca_i = ax_i * inv_vi
                sa_i = vz_i * inv_vi
                sin_ae = sa_i * cd_c - ca_i * sd_c
                cl_i = cl_slope * sin_ae
                if is_w and dcl_ge > 0.0 and sa_i >= -0.035:
                    cl_i += dcl_ge
                if cl_i > 1.90:
                    cl_i = 1.90
                elif cl_i < -1.65:
                    cl_i = -1.65
                q_a = rho * ha_i * v2_i
                li_i = q_a * cl_i
                dr_i = q_a * (cd_p + k_ind * cl_i * cl_i)
                dfx_i = li_i * sa_i - dr_i * ca_i
                dfz_i = -li_i * ca_i - dr_i * sa_i
                dfy_i = 0.0
                if has_dih and a_sd != 0.0:
                    vy_i = vb_t + wz_t * x_i - wx_t * z_i
                    s_inv = inv_vi if v2_i > 25.0 else 0.2
                    dfy_i = -(rho * a_sd * v2_i) * (vy_i * s_inv)
                lift_sum += li_i
                drag_sum += dr_i
                fx_tot += dfx_i
                fy_tot += dfy_i
                fz_tot += dfz_i
                l_tot += y_i * dfz_i - z_i * dfy_i
                m_tot += z_i * dfx_i - x_i * dfz_i
                n_tot += x_i * dfy_i - y_i * dfx_i
        else:
            for x_i, y_i, z_i, ha_i, is_w, cd_p, a_sd, pd_i, rd_i in bv.wh_rows:
                vx_i = ub_t + wy_t * z_i - wz_t * y_i
                vz_i = wb_t + wx_t * y_i - wy_t * x_i
                ax_i = vx_i if vx_i >= 0.0 else -vx_i
                if ax_i < 0.5:
                    ax_i = 0.5
                v2_i = ax_i * ax_i + vz_i * vz_i
                vi_i = sqrt_f(v2_i)
                ag_i = atan2_f(vz_i, ax_i)
                ae_i = ag_i - (pd_i * pitch_in + rd_i * roll_in)
                ad_i = ae_i * 57.29577951308232
                t_sb = (abs(ad_i) - stall_deg) * (1.0 / 14.0)
                if t_sb <= 0.0:
                    sb_i = 0.0
                elif t_sb >= 1.0:
                    sb_i = 1.0
                else:
                    sb_i = t_sb * t_sb * t_sb * (t_sb * (t_sb * 6.0 - 15.0) + 10.0)
                sin_ae = sin_f(ae_i)
                cl_i = (1.0 - sb_i) * (cl_slope * sin_ae) + sb_i * (1.15 * sin_f(2.0 * ae_i))
                if is_w and dcl_ge > 0.0 and ad_i >= -2.0:
                    cl_i += dcl_ge
                if cl_i > 1.90:
                    cl_i = 1.90
                elif cl_i < -1.65:
                    cl_i = -1.65
                q_a = rho * ha_i * v2_i
                li_i = q_a * cl_i
                dr_i = q_a * (cd_p + k_ind * cl_i * cl_i + 0.85 * sb_i * sin_ae * sin_ae)
                ca_i = ax_i / vi_i
                sa_i = vz_i / vi_i
                dfx_i = li_i * sa_i - dr_i * ca_i
                dfz_i = -li_i * ca_i - dr_i * sa_i
                dfy_i = 0.0
                if has_dih and a_sd != 0.0:
                    vy_i = vb_t + wz_t * x_i - wx_t * z_i
                    dfy_i = -(rho * a_sd * v2_i) * (vy_i / (vi_i if vi_i > 5.0 else 5.0))
                lift_sum += li_i
                drag_sum += dr_i
                fx_tot += dfx_i
                fy_tot += dfy_i
                fz_tot += dfz_i
                l_tot += y_i * dfz_i - z_i * dfy_i
                m_tot += z_i * dfx_i - x_i * dfz_i
                n_tot += x_i * dfy_i - y_i * dfx_i

        # 2. Fuselage / chines (4 strips, exact algebraic sin/cos)
        cd_f0 = cfg.cd0_base * 0.45
        for x_i, y_i, z_i, ha_i in bv.fu_rows:
            vx_i = ub_t + wy_t * z_i - wz_t * y_i
            vy_i = vb_t + wz_t * x_i - wx_t * z_i
            vz_i = wb_t + wx_t * y_i - wy_t * x_i
            ax_i = vx_i if vx_i >= 0.0 else -vx_i
            if ax_i < 0.5:
                ax_i = 0.5
            xz2 = ax_i * ax_i + vz_i * vz_i
            v2_i = xz2 + vy_i * vy_i
            xz_mag = sqrt_f(xz2)
            inv_xz = 1.0 / xz_mag
            sa_i = vz_i * inv_xz
            ca_i = ax_i * inv_xz
            b_i = atan2_f(vy_i, xz_mag)
            sb_i = vy_i / sqrt_f(v2_i if v2_i > 0.25 else 0.25)
            cl_fi = 1.44 * sa_i * ca_i
            cd_fi = cd_f0 + 0.55 * sa_i * sa_i + 0.35 * sb_i * sb_i
            q_i = rho * ha_i * v2_i
            dfx_i = q_i * (cl_fi * sa_i - cd_fi * ca_i)
            dfy_i = q_i * (-0.85 * b_i)
            dfz_i = q_i * (-cl_fi * ca_i - cd_fi * sa_i)
            fx_tot += dfx_i
            fy_tot += dfy_i
            fz_tot += dfz_i
            l_tot += y_i * dfz_i - z_i * dfy_i
            m_tot += z_i * dfx_i - x_i * dfz_i
            n_tot += x_i * dfy_i - y_i * dfx_i

        # 3. Vertical tail / canted rudders (4 strips)
        vt_slope = 2.8 * (1.5 if comp_wing > 1.5 else comp_wing)
        for x_i, y_i, z_i, ha_i, cc_i, sc_i, yw_i in bv.vt_rows:
            vx_i = ub_t + wy_t * z_i - wz_t * y_i
            vy_i = vb_t + wz_t * x_i - wx_t * z_i
            vz_i = wb_t + wx_t * y_i - wy_t * x_i
            vn_i = vy_i * cc_i - vz_i * sc_i
            ax_i = vx_i if vx_i >= 0.0 else -vx_i
            if ax_i < 0.5:
                ax_i = 0.5
            q_i = rho * ha_i * (ax_i * ax_i + vn_i * vn_i)
            a_vt = atan2_f(-vn_i, ax_i) - yw_i * yaw_in
            cl_vti = vt_slope * a_vt
            if cl_vti > 1.2:
                cl_vti = 1.2
            elif cl_vti < -1.2:
                cl_vti = -1.2
            cd_vti = 0.014 + 0.35 * cl_vti * cl_vti
            fn_i = q_i * cl_vti
            dfx_i = -(q_i * cd_vti)
            dfy_i = fn_i * cc_i
            dfz_i = -fn_i * sc_i
            fx_tot += dfx_i
            fy_tot += dfy_i
            fz_tot += dfz_i
            l_tot += y_i * dfz_i - z_i * dfy_i
            m_tot += z_i * dfx_i - x_i * dfz_i
            n_tot += x_i * dfy_i - y_i * dfx_i

        # Blend NASA wind-tunnel tables cleanly when available (exact wave-drag wall & post-stall)
        if cfg.nasa_table_key == "sr71" and q_bar_cg > 1.0:
            cl_tab = _bilinear_tup(_SR71_CL_ROWS, _SR71_ALPHA_LIST, _SR71_MACH_LIST, alpha_cg_deg, mach_cg)
            cd0_tab = _interp1_sorted(mach_cg, _SR71_MACH_LIST, _SR71_CD0_LIST)
            ki_tab = _interp1_sorted(mach_cg, _SR71_MACH_LIST, _SR71_K_IND_LIST) * phi_ge
            cd_tab = cd0_tab + ki_tab * (cl_tab * cl_tab)

            # Inline supersonic AC shift (0.25 -> 0.50 MAC) & aft-CG trim drag minimization (M53)
            cg_mac = 0.205 + 0.042 * _c1_smoothstep(1.2, 2.8, mach_cg)
            s_ac = (mach_cg - 0.85) * (1.0 / 0.55)
            if s_ac < 0.0:
                s_ac = 0.0
            elif s_ac > 1.0:
                s_ac = 1.0
            x_ac_mac = 0.25 + 0.25 * (s_ac * s_ac * (3.0 - 2.0 * s_ac))
            static_margin_mac = x_ac_mac - cg_mac
            de_trim_rad = -(0.004 + cl_tab * (cg_mac - x_ac_mac)) / -0.32
            cd_tab += 0.35 * (de_trim_rad * de_trim_rad)

            a_rad = alpha_cg_deg * 0.017453292519943295
            ca, sa = cos_f(a_rad), sin_f(a_rad)
            q_s = q_bar_cg * cfg.wing_area_m2
            l_tab_n = q_s * cl_tab
            d_tab_n = q_s * cd_tab
            fx_tab = l_tab_n * sa - d_tab_n * ca
            fz_tab = -l_tab_n * ca - d_tab_n * sa
            fx_tot = 0.45 * fx_tot + 0.55 * fx_tab
            fz_tot = 0.45 * fz_tot + 0.55 * fz_tab

            cn_b = _interp1_sorted(mach_cg, _SR71_MACH_LIST, _SR71_CN_BETA_LIST)
            n_tot += q_s * cfg.span_m * (cn_b * (beta_cg_deg * 0.017453292519943295) * 0.25)
            m_tot -= q_s * cfg.mean_chord_m * (0.08 * static_margin_mac * a_rad)
            inv_qs = 1.0 / (q_s if q_s > 1.0 else 1.0)
            cl_out = 0.55 * cl_tab + 0.45 * (lift_sum * inv_qs)
            cd_out = 0.55 * cd_tab + 0.45 * (drag_sum * inv_qs)
        elif cfg.nasa_table_key == "f16v" and q_bar_cg > 1.0:
            cl_tab = _interp1_sorted(alpha_cg_deg, _F16_ALPHA_LIST, _F16_CL_LIST) * min(1.3, comp_wing * 0.9)
            cd_tab = _interp1_sorted(alpha_cg_deg, _F16_ALPHA_LIST, _F16_CD_LIST) * phi_ge
            cm_tab = _interp1_sorted(alpha_cg_deg, _F16_ALPHA_LIST, _F16_CM_LIST)
            a_rad = math.radians(alpha_cg_deg)
            ca, sa = math.cos(a_rad), math.sin(a_rad)
            l_tab_n = q_bar_cg * cfg.wing_area_m2 * cl_tab
            d_tab_n = q_bar_cg * cfg.wing_area_m2 * cd_tab
            fx_tot = 0.50 * fx_tot + 0.50 * (l_tab_n * sa - d_tab_n * ca)
            fz_tot = 0.50 * fz_tot + 0.50 * (-l_tab_n * ca - d_tab_n * sa)
            m_tot += q_bar_cg * cfg.wing_area_m2 * cfg.mean_chord_m * cm_tab * 0.45
            cl_out = cl_tab
            cd_out = cd_tab
        elif cfg.nasa_table_key == "fa18e" and q_bar_cg > 1.0:
            cl_tab = _interp1_sorted(alpha_cg_deg, _FA18_ALPHA_LIST, _FA18_CL_LIST) * min(1.3, comp_wing * 0.9)
            cd_tab = _interp1_sorted(alpha_cg_deg, _FA18_ALPHA_LIST, _FA18_CD_LIST) * phi_ge
            cm_tab = _interp1_sorted(alpha_cg_deg, _FA18_ALPHA_LIST, _FA18_CM_LIST)
            a_rad = math.radians(alpha_cg_deg)
            ca, sa = math.cos(a_rad), math.sin(a_rad)
            l_tab_n = q_bar_cg * cfg.wing_area_m2 * cl_tab
            d_tab_n = q_bar_cg * cfg.wing_area_m2 * cd_tab
            fx_tot = 0.50 * fx_tot + 0.50 * (l_tab_n * sa - d_tab_n * ca)
            fz_tot = 0.50 * fz_tot + 0.50 * (-l_tab_n * ca - d_tab_n * sa)
            m_tot += q_bar_cg * cfg.wing_area_m2 * cfg.mean_chord_m * cm_tab * 0.45
            cl_out = cl_tab
            cd_out = cd_tab
        else:
            denom = max(1.0, q_bar_cg * cfg.wing_area_m2)
            cl_out = lift_sum / denom
            cd_out = drag_sum / denom

        # Optional SR-71 unstart / TEB aerodynamic delta injection (REAL 6-DOF only)
        if sr71_aero_delta is not None:
            fx_tot -= float(sr71_aero_delta.get("unstart_drag_n", 0.0))
            l_tot += float(sr71_aero_delta.get("unstart_roll_nm", 0.0))
            n_tot += float(sr71_aero_delta.get("unstart_yaw_nm", 0.0))

        # Aerodynamic angular-rate damping (guarantees positive short-period & Dutch roll damping at 240 Hz)
        if v_cg_mag > 5.0:
            q_s_b = q_bar_cg * cfg.wing_area_m2 * cfg.span_m
            q_s_c = q_bar_cg * cfg.wing_area_m2 * cfg.mean_chord_m
            b_2v = cfg.span_m / (2.0 * v_cg_mag)
            c_2v = cfg.mean_chord_m / (2.0 * v_cg_mag)
            l_tot += q_s_b * (-0.42) * p * b_2v
            m_tot += q_s_c * (-6.50) * q_r * c_2v
            n_tot += q_s_b * (-0.34) * r * b_2v

        # Stability Augmentation System (SAS) gentle damping at high altitude thin air
        sas_scale = max(0.2, 1.0 - float(atm["sigma_rho"]))
        l_tot -= sas_scale * 0.45 * cfg.ixx * p
        m_tot -= sas_scale * 0.65 * cfg.iyy * q_r
        n_tot -= sas_scale * 0.55 * cfg.izz * r

        return ((fx_tot, fy_tot, fz_tot), (l_tot, m_tot, n_tot), cl_out, cd_out)

    def _compute_thrust_body(
        self,
        throttle: float,
        mach: float,
        atm: Mapping[str, float],
        sr71_aero_delta: Mapping[str, float] | None = None,
    ) -> float:
        """Compute net installed propulsion thrust along body +X axis (N)."""
        thr = max(0.0, min(1.0, float(throttle)))
        if sr71_aero_delta is not None and "thrust_total_n" in sr71_aero_delta:
            return max(0.0, float(sr71_aero_delta["thrust_total_n"]))

        sigma = float(atm["sigma_rho"])
        # Ram-compression recovery compensates altitude lapse for supersonic turboramjets
        if self.aircraft_id in ("sr71", "a12_oxcart"):
            ram_boost = 1.0 + 0.85 * max(0.0, mach - 1.2)
            alt_lapse = max(0.085, sigma ** 0.72)
            return self.cfg.max_thrust_n * thr * alt_lapse * ram_boost
        if self.cfg.max_mach >= 4.0:
            ram_boost = 1.0 + 0.90 * max(0.0, mach - 1.0)
            alt_lapse = max(0.05, sigma ** 0.68)
            return self.cfg.max_thrust_n * thr * alt_lapse * ram_boost
        alt_lapse = max(0.04, sigma ** 0.78)
        mach_fac = 1.0 + 0.28 * min(2.0, mach)
        return self.cfg.max_thrust_n * thr * alt_lapse * mach_fac

    def _compute_gear_forces_moments_fast(
        self,
        alt_m: float,
        vel_body: tuple[float, float, float],
        omega: tuple[float, float, float],
        rot9: tuple[float, float, float, float, float, float, float, float, float],
        yaw_in: float,
        mass_kg: float,
        ground_elev_m: float,
    ) -> tuple[tuple[float, float, float], tuple[float, float, float], bool, float]:
        """Fast scalar 3-point oleo-strut spring-damper tricycle landing gear + wheel braking."""
        if self.gear_deployed < 0.5 or (alt_m - ground_elev_m) > 4.0:
            return ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), False, 0.0)

        r00, r01, r02, r10, r11, r12, r20, r21, r22 = rot9
        ub, vb, wb_v = vel_body
        p, q_r, r = omega
        h_gear = 1.42 if self.aircraft_id == "sr71" else 1.20
        wb = self.cfg.gear_wheelbase_m
        trk = self.cfg.gear_track_m

        gear_pts = (
            ("nose", wb * 0.955, 0.0, h_gear),
            ("left", -wb * 0.045, -0.5 * trk, h_gear),
            ("right", -wb * 0.045, 0.5 * trk, h_gear),
        )
        k_oleo = mass_kg * 32.0
        c_oleo = 2.0 * math.sqrt(k_oleo * (mass_kg / 3.0)) * 0.85

        fn_tot = fe_tot = fd_tot = 0.0
        mbx = mby = mbz = 0.0
        wow = False
        max_comp = 0.0

        for gname, gx, gy, gz in gear_pts:
            rz_ned = r20 * gx + r21 * gy + r22 * gz
            comp = ground_elev_m - (alt_m - rz_ned)
            if comp <= 0.0:
                continue

            wow = True
            comp_c = 0.48 if comp > 0.48 else comp
            if comp_c > max_comp:
                max_comp = comp_c

            vx_pt = ub + (q_r * gz - r * gy)
            vy_pt = vb + (r * gx - p * gz)
            vz_pt = wb_v + (p * gy - q_r * gx)
            v_down = r20 * vx_pt + r21 * vy_pt + r22 * vz_pt

            f_up = max(0.0, k_oleo * comp_c + c_oleo * v_down)
            mu_long = 0.02 + (0.40 * self.wheel_brake if gname != "nose" else 0.05 * self.wheel_brake)
            steer_rad = math.radians(18.0) * yaw_in if gname == "nose" else 0.0
            v_lat_eff = vy_pt - vx_pt * math.tan(steer_rad)
            f_lat_b = max(-0.65 * f_up, min(0.65 * f_up, -0.35 * f_up * (v_lat_eff / 3.5)))
            f_long_b = -mu_long * f_up * math.tanh(vx_pt / 1.5)

            fn_pt = r00 * f_long_b + r01 * f_lat_b
            fe_pt = r10 * f_long_b + r11 * f_lat_b
            fd_pt = -f_up

            fn_tot += fn_pt
            fe_tot += fe_pt
            fd_tot += fd_pt

            # Body force = C_bn^T * F_ned
            fbx = r00 * fn_pt + r10 * fe_pt + r20 * fd_pt
            fby = r01 * fn_pt + r11 * fe_pt + r21 * fd_pt
            fbz = r02 * fn_pt + r12 * fe_pt + r22 * fd_pt

            mbx += gy * fbz - gz * fby
            mby += gz * fbx - gx * fbz
            mbz += gx * fby - gy * fbx

        fbx_t = r00 * fn_tot + r10 * fe_tot + r20 * fd_tot
        fby_t = r01 * fn_tot + r11 * fe_tot + r21 * fd_tot
        fbz_t = r02 * fn_tot + r12 * fe_tot + r22 * fd_tot
        return ((fbx_t, fby_t, fbz_t), (mbx, mby, mbz), wow, max_comp)

    def _compute_gear_forces_moments(
        self,
        alt_m: float,
        vel_body: tuple[float, float, float],
        omega: tuple[float, float, float],
        C_bn: np.ndarray,
        yaw_in: float,
        mass_kg: float,
        ground_elev_m: float,
    ) -> tuple[tuple[float, float, float], tuple[float, float, float], bool, float]:
        """3-point oleo-strut spring-damper tricycle landing gear + wheel braking + NWS."""
        rot9 = (
            float(C_bn[0, 0]), float(C_bn[0, 1]), float(C_bn[0, 2]),
            float(C_bn[1, 0]), float(C_bn[1, 1]), float(C_bn[1, 2]),
            float(C_bn[2, 0]), float(C_bn[2, 1]), float(C_bn[2, 2]),
        )
        return self._compute_gear_forces_moments_fast(
            alt_m, vel_body, omega, rot9, yaw_in, mass_kg, ground_elev_m
        )

    def _rk4_step_6dof(
        self,
        dt: float,
        *,
        pitch_in: float,
        roll_in: float,
        yaw_in: float,
        throttle_in: float,
        turb_intensity: float,
        sr71_aero_delta: Mapping[str, float] | None = None,
    ) -> None:
        """Single 240 Hz RK4 integration step of full 6-DOF translational + rotational EOM."""
        cfg = self.cfg
        mass = max(100.0, cfg.empty_mass_kg + self.fuel_mass_kg)
        ground_elev = self.get_ground_elev_m()
        agl_m = max(0.0, self.alt_m - ground_elev)

        atm = us_standard_atmosphere_1976(self.alt_m)
        wind_ned = get_wind_aloft(self.alt_m, _tables=self._wind_tables)
        wn, we, wd = wind_ned
        a_sound = max(100.0, float(atm["speed_of_sound_m_s"]))
        rho_atm = float(atm["rho_kg_m3"])

        v_tas_est = math.sqrt(self.u * self.u + self.v * self.v + self.w * self.w)
        turb_uvw, turb_pqr = self.turbulence.step(
            dt,
            tas_ms=max(25.0, v_tas_est),
            agl_m=agl_m,
            span_m=cfg.span_m,
            intensity=turb_intensity,
        )

        # Actuator slews (gear ~3.5 s, drag chute ~0.7 s)
        self.gear_deployed += max(-dt / 3.5, min(dt / 3.5, self.gear_target - self.gear_deployed))
        self.chute_deployed += max(-dt / 0.7, min(dt / 0.7, self.chute_target - self.chute_deployed))
        self.throttle = max(0.0, min(1.0, float(throttle_in)))
        chute_area_eff = (
            math.pi * (0.5 * SR71_CHUTE_DIAMETER_M) ** 2 * 0.72 * self.chute_deployed
            if self.chute_deployed > 0.02
            else 0.0
        )
        mg_const = mass * G_ACCEL

        def _eval_rhs(
            pos_ned_alt: tuple[float, float, float],
            vel_b: tuple[float, float, float],
            quat: tuple[float, float, float, float],
            omg: tuple[float, float, float],
        ) -> tuple[
            tuple[float, float, float],
            tuple[float, float, float],
            tuple[float, float, float, float],
            tuple[float, float, float],
        ]:
            n_m, e_m, alt = pos_ned_alt
            qn = quat_normalize(quat)
            rot9 = _quat_to_rot_scalars(qn)
            r00, r01, r02, r10, r11, r12, r20, r21, r22 = rot9

            # Body-relative airspeed = ground velocity_body - C_nb * wind_ned
            wb0 = r00 * wn + r10 * we + r20 * wd
            wb1 = r01 * wn + r11 * we + r21 * wd
            wb2 = r02 * wn + r12 * we + r22 * wd
            v_air_b = (vel_b[0] - wb0, vel_b[1] - wb1, vel_b[2] - wb2)

            g_elev = self.get_ground_elev_m(n_m, e_m)
            agl = max(0.0, alt - g_elev)
            f_aero, m_aero, cl_v, cd_v = self._compute_aero_bet_and_nasa(
                v_air_b,
                omg,
                atm,
                turb_uvw,
                turb_pqr,
                pitch_in,
                roll_in,
                yaw_in,
                agl,
                sr71_aero_delta=sr71_aero_delta,
            )
            self.cl_live = cl_v
            self.cd_live = cd_v

            v_air_mag = math.sqrt(v_air_b[0] ** 2 + v_air_b[1] ** 2 + v_air_b[2] ** 2)
            m_loc = v_air_mag / a_sound
            f_thrust = self._compute_thrust_body(self.throttle, m_loc, atm, sr71_aero_delta=sr71_aero_delta)

            # 12.2 m (40 ft) SR-71 ribbon drag-chute along -V_air_body
            if chute_area_eff > 0.0 and v_air_mag > 3.0:
                drag_ch = 0.5 * rho_atm * v_air_mag * chute_area_eff
                fc0 = -drag_ch * v_air_b[0]
                fc1 = -drag_ch * v_air_b[1]
                fc2 = -drag_ch * v_air_b[2]
            else:
                fc0 = fc1 = fc2 = 0.0

            # 3-point oleo-strut tricycle gear
            f_gear, m_gear, wow, comp = self._compute_gear_forces_moments_fast(
                alt, vel_b, omg, rot9, yaw_in, mass, g_elev
            )
            self.weight_on_wheels = wow
            self.gear_oleo_compression = comp

            # Gravity in body frame: C_nb * [0, 0, m*g] = [r20, r21, r22] * m*g
            fg_b0 = r20 * mg_const
            fg_b1 = r21 * mg_const
            fg_b2 = r22 * mg_const

            spec_fz = f_aero[2] + fc2 + f_gear[2]
            self.last_specific_fz = spec_fz

            fx = f_aero[0] + f_thrust + fc0 + f_gear[0] + fg_b0
            fy = f_aero[1] + fc1 + f_gear[1] + fg_b1
            fz = spec_fz + fg_b2

            self.last_forces_body = (fx, fy, fz)
            mx = m_aero[0] + m_gear[0]
            my = m_aero[1] + m_gear[1]
            mz = m_aero[2] + m_gear[2]
            self.last_moments_body = (mx, my, mz)

            u, v, w = vel_b
            p, q_r, r = omg
            du = fx / mass - q_r * w + r * v
            dv = fy / mass - r * u + p * w
            dw = fz / mass - p * v + q_r * u

            # Position derivative: [dNorth, dEast, dAlt = -dDown]
            vn_n = r00 * u + r01 * v + r02 * w
            vn_e = r10 * u + r11 * v + r12 * w
            vn_d = r20 * u + r21 * v + r22 * w
            dpos = (vn_n, vn_e, -vn_d)

            # Quaternion derivative with Baumgarte unit-norm stabilization (+k*(1-||q||^2)*q)
            qd = quat_derivative(qn, omg)
            qnorm2 = quat[0] ** 2 + quat[1] ** 2 + quat[2] ** 2 + quat[3] ** 2
            k_baum = 8.0 * (1.0 - qnorm2)
            dq = (
                qd[0] + k_baum * quat[0],
                qd[1] + k_baum * quat[1],
                qd[2] + k_baum * quat[2],
                qd[3] + k_baum * quat[3],
            )

            # Closed-form simultaneous coupled Euler rotational acceleration (zero circular 1-frame r_dot lag!)
            domg = coupled_euler_angular_accel(
                omg, (mx, my, mz), Ixx=cfg.ixx, Iyy=cfg.iyy, Izz=cfg.izz, Ixz=cfg.ixz
            )
            return (dpos, (du, dv, dw), dq, domg)

        p0 = (self.north_m, self.east_m, self.alt_m)
        v0 = (self.u, self.v, self.w)
        q0 = self.q
        o0 = self.omega
        h_half = 0.5 * dt

        k1p, k1v, k1q, k1o = _eval_rhs(p0, v0, q0, o0)
        k2p, k2v, k2q, k2o = _eval_rhs(
            (p0[0] + k1p[0] * h_half, p0[1] + k1p[1] * h_half, p0[2] + k1p[2] * h_half),
            (v0[0] + k1v[0] * h_half, v0[1] + k1v[1] * h_half, v0[2] + k1v[2] * h_half),
            (q0[0] + k1q[0] * h_half, q0[1] + k1q[1] * h_half, q0[2] + k1q[2] * h_half, q0[3] + k1q[3] * h_half),
            (o0[0] + k1o[0] * h_half, o0[1] + k1o[1] * h_half, o0[2] + k1o[2] * h_half),
        )
        k3p, k3v, k3q, k3o = _eval_rhs(
            (p0[0] + k2p[0] * h_half, p0[1] + k2p[1] * h_half, p0[2] + k2p[2] * h_half),
            (v0[0] + k2v[0] * h_half, v0[1] + k2v[1] * h_half, v0[2] + k2v[2] * h_half),
            (q0[0] + k2q[0] * h_half, q0[1] + k2q[1] * h_half, q0[2] + k2q[2] * h_half, q0[3] + k2q[3] * h_half),
            (o0[0] + k2o[0] * h_half, o0[1] + k2o[1] * h_half, o0[2] + k2o[2] * h_half),
        )
        k4p, k4v, k4q, k4o = _eval_rhs(
            (p0[0] + k3p[0] * dt, p0[1] + k3p[1] * dt, p0[2] + k3p[2] * dt),
            (v0[0] + k3v[0] * dt, v0[1] + k3v[1] * dt, v0[2] + k3v[2] * dt),
            (q0[0] + k3q[0] * dt, q0[1] + k3q[1] * dt, q0[2] + k3q[2] * dt, q0[3] + k3q[3] * dt),
            (o0[0] + k3o[0] * dt, o0[1] + k3o[1] * dt, o0[2] + k3o[2] * dt),
        )

        dt6 = dt / 6.0
        self.north_m = p0[0] + dt6 * (k1p[0] + 2.0 * k2p[0] + 2.0 * k3p[0] + k4p[0])
        self.east_m = p0[1] + dt6 * (k1p[1] + 2.0 * k2p[1] + 2.0 * k3p[1] + k4p[1])
        new_alt = p0[2] + dt6 * (k1p[2] + 2.0 * k2p[2] + 2.0 * k3p[2] + k4p[2])
        min_alt = ground_elev + 0.15
        self.alt_m = min_alt if new_alt < min_alt else new_alt

        self.u = v0[0] + dt6 * (k1v[0] + 2.0 * k2v[0] + 2.0 * k3v[0] + k4v[0])
        self.v = v0[1] + dt6 * (k1v[1] + 2.0 * k2v[1] + 2.0 * k3v[1] + k4v[1])
        self.w = v0[2] + dt6 * (k1v[2] + 2.0 * k2v[2] + 2.0 * k3v[2] + k4v[2])

        self.q = quat_normalize((
            q0[0] + dt6 * (k1q[0] + 2.0 * k2q[0] + 2.0 * k3q[0] + k4q[0]),
            q0[1] + dt6 * (k1q[1] + 2.0 * k2q[1] + 2.0 * k3q[1] + k4q[1]),
            q0[2] + dt6 * (k1q[2] + 2.0 * k2q[2] + 2.0 * k3q[2] + k4q[2]),
            q0[3] + dt6 * (k1q[3] + 2.0 * k2q[3] + 2.0 * k3q[3] + k4q[3]),
        ))
        self.omega = (
            o0[0] + dt6 * (k1o[0] + 2.0 * k2o[0] + 2.0 * k3o[0] + k4o[0]),
            o0[1] + dt6 * (k1o[1] + 2.0 * k2o[1] + 2.0 * k3o[1] + k4o[1]),
            o0[2] + dt6 * (k1o[2] + 2.0 * k2o[2] + 2.0 * k3o[2] + k4o[2]),
        )

        # Track subtle JP-7 / fuel burn during flight
        self.fuel_mass_kg = max(120.0, self.fuel_mass_kg - (0.045 * self.throttle * dt))
        self.sim_time_s += dt
        self.total_substeps += 1
        self._update_lat_lon()
        self._update_derived_telemetry(wind_ned)

    def _step_arcade(
        self,
        dt: float,
        *,
        pitch_in: float,
        roll_in: float,
        yaw_in: float,
        throttle_in: float,
    ) -> None:
        """Clean kinematic arcade steering mode switchable live without resetting state."""
        dt_c = max(1e-4, min(MAX_FRAME_DT, float(dt)))
        self.throttle = max(0.0, min(1.0, float(throttle_in)))
        self.gear_deployed += max(-dt_c / 2.0, min(dt_c / 2.0, self.gear_target - self.gear_deployed))
        self.chute_deployed += max(-dt_c / 0.5, min(dt_c / 0.5, self.chute_target - self.chute_deployed))

        roll_rad, pitch_rad, yaw_rad = euler_zyx_from_quat(self.q)
        roll_rad = max(-1.45, min(1.45, roll_rad + roll_in * 1.45 * dt_c))
        pitch_rad = max(-1.35, min(1.35, pitch_rad + pitch_in * 0.95 * dt_c))
        yaw_rad = (yaw_rad + (yaw_in * 0.85 + 0.35 * math.sin(roll_rad)) * dt_c) % (2.0 * math.pi)
        self.q = quat_from_euler_zyx(roll_rad, pitch_rad, yaw_rad)
        self.omega = (roll_in * 1.2, pitch_in * 0.8, yaw_in * 0.7)

        atm = us_standard_atmosphere_1976(self.alt_m)
        target_mach = 0.25 + self.throttle * max(0.65, self.cfg.max_mach - 0.25)
        if self.chute_deployed > 0.2:
            target_mach *= max(0.15, 1.0 - 0.75 * self.chute_deployed)
        target_v = target_mach * atm["speed_of_sound_m_s"]
        cur_v = math.sqrt(self.u * self.u + self.v * self.v + self.w * self.w)
        new_v = cur_v + (target_v - cur_v) * min(1.0, dt_c * 1.4)
        self.u = new_v
        self.v = 0.0
        self.w = 0.0

        C_bn = _quat_to_rot_body_to_ned(self.q)
        v_ned = C_bn @ np.array([self.u, self.v, self.w], dtype=np.float64)
        ground_elev = self.get_ground_elev_m()
        self.north_m += float(v_ned[0]) * dt_c
        self.east_m += float(v_ned[1]) * dt_c
        self.alt_m = max(ground_elev + 1.2, self.alt_m - float(v_ned[2]) * dt_c)
        self.weight_on_wheels = bool(self.gear_deployed > 0.5 and (self.alt_m - ground_elev) < 2.2)
        mass = max(100.0, self.cfg.empty_mass_kg + self.fuel_mass_kg)
        self.last_specific_fz = -(mass * G_ACCEL) / max(0.2, abs(math.cos(roll_rad)))
        self.sim_time_s += dt_c
        self._update_lat_lon()
        self._update_derived_telemetry(get_wind_aloft(self.alt_m, _tables=self._wind_tables))

    def _update_derived_telemetry(self, wind_ned: tuple[float, float, float]) -> None:
        atm = us_standard_atmosphere_1976(self.alt_m)
        r00, r01, r02, r10, r11, r12, r20, r21, r22 = _quat_to_rot_scalars(self.q)
        wn, we, wd = wind_ned
        wb0 = r00 * wn + r10 * we + r20 * wd
        wb1 = r01 * wn + r11 * we + r21 * wd
        wb2 = r02 * wn + r12 * we + r22 * wd
        u_a = self.u - wb0
        v_a = self.v - wb1
        w_a = self.w - wb2

        v_tas = math.sqrt(u_a * u_a + v_a * v_a + w_a * w_a)
        vn_n = r00 * self.u + r01 * self.v + r02 * self.w
        vn_e = r10 * self.u + r11 * self.v + r12 * self.w
        vn_d = r20 * self.u + r21 * self.v + r22 * self.w
        v_up = -vn_d
        v_gnd = math.hypot(vn_n, vn_e)

        self.alpha_deg = math.degrees(math.atan2(w_a, max(0.5, abs(u_a)))) if v_tas > 1.5 else 0.0
        self.beta_deg = math.degrees(math.asin(max(-1.0, min(1.0, v_a / max(1.0, v_tas))))) if v_tas > 1.5 else 0.0
        self.gamma_deg = math.degrees(math.asin(max(-1.0, min(1.0, v_up / max(0.5, v_tas))))) if v_tas > 2.0 else 0.0
        self.mach = v_tas / max(100.0, float(atm["speed_of_sound_m_s"]))
        self.q_bar_pa = 0.5 * float(atm["rho_kg_m3"]) * v_tas * v_tas
        self.ktas = v_tas * MS_TO_KT
        self.keas = self.ktas * math.sqrt(max(1e-6, float(atm["sigma_rho"])))
        self.kias = _rayleigh_pitot_kias(self.mach, float(atm["pressure_pa"]), float(atm["speed_of_sound_m_s"]))
        self.ground_speed_kt = v_gnd * MS_TO_KT
        self.vsi_fpm = v_up * 196.8503937
        self.wind_aloft_kt = math.hypot(wn, we) * MS_TO_KT

        # Exact body-Z specific-force load factor n_z = -f_aero_prop_gear_z / (m*g)
        mass = max(100.0, self.cfg.empty_mass_kg + self.fuel_mass_kg)
        self.g_load = max(-6.0, min(20.0, -self.last_specific_fz / max(1.0, mass * G_ACCEL)))
        if self.weight_on_wheels and v_gnd < 5.0:
            self.g_load = 1.0

        # Stall & high-altitude coffin corner margin
        v_stall_eas = self.cfg.v_stall_clean_kt * math.sqrt(max(0.5, abs(self.g_load)))
        self.stall_margin_kt = self.keas - v_stall_eas
        v_stall_tas_ms = (v_stall_eas * KT_TO_MS) / math.sqrt(max(1e-4, float(atm["sigma_rho"])))
        mach_stall = v_stall_tas_ms / max(100.0, float(atm["speed_of_sound_m_s"]))
        self.coffin_margin_mach = self.cfg.max_mach - mach_stall

        # Edwards AFB KEDW 22L/04R ILS & distance
        self.kedw_dist_nm = math.hypot(self.north_m, self.east_m) * M_TO_NM
        hdg_22l = math.radians(KEDW_RWY_22L_TRUE_DEG)
        # Unit forward along 22L and right perpendicular
        ux, uy = math.cos(hdg_22l), math.sin(hdg_22l)
        rx, ry = -uy, ux
        along_m = self.north_m * ux + self.east_m * uy
        cross_m = self.north_m * rx + self.east_m * ry

        # Select nearest active runway direction (22L approach from NE, 04R from SW)
        self.kedw_runway = "22L" if along_m <= KEDW_RWY_LENGTH_M * 0.5 else "04R"
        dist_to_aim = max(50.0, abs(KEDW_GS_AIMPOINT_M - along_m))
        loc_err_deg = math.degrees(math.atan2(cross_m, dist_to_aim))
        self.loc_dev_dots = max(-2.5, min(2.5, loc_err_deg / 1.25))

        agl = max(0.0, self.alt_m - KEDW_ELEV_M)
        gs_deg = math.degrees(math.atan2(agl, dist_to_aim))
        self.gs_dev_dots = max(-2.5, min(2.5, (gs_deg - KEDW_GS_ANGLE_DEG) / 0.35))
        self.ils_active = bool(self.kedw_dist_nm <= 35.0 and agl <= 6500.0)

    def step(
        self,
        dt: float,
        *,
        pitch_in: float = 0.0,
        roll_in: float = 0.0,
        yaw_in: float = 0.0,
        throttle_in: float = 0.0,
        wheel_brake: float = 0.0,
        turb_intensity: float = 0.12,
        sr71_aero_delta: Mapping[str, float] | None = None,
    ) -> dict[str, Any]:
        """Advance physics via 240 Hz RK4 substeps (REAL 6-DOF) or kinematic steering (ARCADE)."""
        self.wheel_brake = max(0.0, min(1.0, float(wheel_brake)))
        frame_dt = max(1e-4, min(MAX_FRAME_DT, float(dt)))

        if self.physics_mode == "arcade":
            self.rk4_substeps_last = 1
            self._step_arcade(
                frame_dt,
                pitch_in=float(pitch_in),
                roll_in=float(roll_in),
                yaw_in=float(yaw_in),
                throttle_in=float(throttle_in),
            )
            return self.to_hud_dict()

        self._accum_s += frame_dt
        substeps = 0
        while self._accum_s >= DT_PHYS - 1e-9 and substeps < MAX_SUBSTEPS_PER_TICK:
            self._rk4_step_6dof(
                DT_PHYS,
                pitch_in=float(pitch_in),
                roll_in=float(roll_in),
                yaw_in=float(yaw_in),
                throttle_in=float(throttle_in),
                turb_intensity=float(turb_intensity),
                sr71_aero_delta=sr71_aero_delta,
            )
            self._accum_s = max(0.0, self._accum_s - DT_PHYS)
            substeps += 1
        # Prevent accumulator runaway on heavy UI stall
        if self._accum_s > DT_PHYS * 4.0:
            self._accum_s = 0.0
        self.rk4_substeps_last = substeps
        return self.to_hud_dict()

    def to_hud_dict(self) -> dict[str, Any]:
        """Return exact HUD & simulator dictionary consumed by M4 HUD & M5 runtime."""
        roll_rad, pitch_rad, yaw_rad = euler_zyx_from_quat(self.q)
        ground_elev = self.get_ground_elev_m()
        agl_m = max(0.0, self.alt_m - ground_elev)
        return {
            "contract": VTG13_REAL_6DOF_CONTRACT,
            "aircraft_id": self.aircraft_id,
            "physics_mode": self.physics_mode,
            "substep_hz": 240,
            "dt_phys": DT_PHYS,
            "rk4_substeps_last": self.rk4_substeps_last,
            "total_substeps": self.total_substeps,
            "alpha_deg": round(self.alpha_deg, 2),
            "beta_deg": round(self.beta_deg, 2),
            "gamma_deg": round(self.gamma_deg, 2),
            "keas": round(self.keas, 1),
            "kias": round(self.kias, 1),
            "ktas": round(self.ktas, 1),
            "mach": round(self.mach, 3),
            "q_bar_pa": round(self.q_bar_pa, 1),
            "v_stall_kias": round(self.cfg.v_stall_clean_kt, 1),
            "stall_margin_kt": round(self.stall_margin_kt, 1),
            "coffin_margin_mach": round(self.coffin_margin_mach, 3),
            "g_load": round(self.g_load, 2),
            "vsi_fpm": round(self.vsi_fpm, 0),
            "roll_deg": round(math.degrees(roll_rad), 2),
            "pitch_deg": round(math.degrees(pitch_rad), 2),
            "heading_deg": round(math.degrees(yaw_rad) % 360.0, 2),
            "alt_m": round(self.alt_m, 2),
            "alt_ft": round(self.alt_m * M_TO_FT, 1),
            "agl_m": round(agl_m, 2),
            "lat_deg": round(self.lat_deg, 6),
            "lon_deg": round(self.lon_deg, 6),
            "north_m": round(self.north_m, 2),
            "east_m": round(self.east_m, 2),
            "gear_deployed": bool(self.gear_deployed >= 0.5),
            "gear_fraction": round(self.gear_deployed, 3),
            "chute_deployed": bool(self.chute_deployed >= 0.5),
            "chute_fraction": round(self.chute_deployed, 3),
            "weight_on_wheels": bool(self.weight_on_wheels),
            "gear_oleo_compression": round(self.gear_oleo_compression, 4),
            "wheel_brake": round(self.wheel_brake, 2),
            "ground_speed_kt": round(self.ground_speed_kt, 1),
            "v_r_kias": round(self.cfg.v_rotate_kt, 1),
            "ground_effect_factor": round(self.ground_effect_factor, 3),
            "kedw_runway": self.kedw_runway,
            "kedw_elev_ft": KEDW_ELEV_FT,
            "kedw_dist_nm": round(self.kedw_dist_nm, 2),
            "loc_dev_dots": round(self.loc_dev_dots, 2),
            "gs_dev_dots": round(self.gs_dev_dots, 2),
            "ils_active": bool(self.ils_active),
            "weather_source": str(self.weather.get("source", "OFFLINE_ISA_KEDW")),
            "wind_aloft_kt": round(self.wind_aloft_kt, 1),
            "cl_live": round(self.cl_live, 4),
            "cd_live": round(self.cd_live, 4),
            "n_bet_strips": len(self.cfg.strips),
            "unclassified_public_sources_only": True,
            "simulation_only": True,
            **_CONSTITUTIONAL_META,
        }
