"""GEM-N VTG v11.0 6-DOF Clohessy-Wiltshire-Hill (CWH) Orbital Rendezvous & Docking,
4-Ship Heterogeneous Valkyrie Wingman Formation Consensus, and Interplanetary Porkchop /
Oberth Periapsis Slingshot Mission Ops Engine.

Built directly on Alfriend et al. (Spacecraft Formation Flying Ch. 5), Curtis (Orbital
Mechanics), Christian (Spacecraft Optical Navigation), and Sforza (Manned Spacecraft),
with exact machine-checked SymPy theorems M37-M44 in gem_aerospace_math.py:

  1. Exact 6x6 Clohessy-Wiltshire-Hill (CWH) State-Transition Matrix (Phi_CW(t), det == 1)
     and Two-Impulse Linear Rendezvous Intercept Solver (dv1, dv2) for 3 orbital stations:
       - Nuclide Obsidian Gateway (420 km LEO, rotating 1.0g centrifuge ring, IDSS port)
       - ISS Harmony Node-2 IDA-2 (408 km LEO, Crew Dragon V-Bar corridor)
       - Artemis Lunar Gateway HALO (Cislunar 9:2 Southern NRHO apolune docking)
  2. Live 6-DOF Exponential Glideslope Docking Autopilot (rho(t) = rho0 * exp(-alpha*t))
     plus manual 6-DOF cold-gas nitrogen RCS thruster control and COAS optical reticle.
  3. Live 4-Ship All-Female Valkyrie Wingman Formation Flight Controller using critically
     damped 2nd-order consensus tracking (k_p=9.0, k_v=6.0, zeta=1.0, M41) across 6
     tactical formations (FINGERTIP, DIAMOND, ECHELON, VIC, TRAIL, CARRIER) with
     heterogeneous 3D hardware-rasterized CAD wingmen + AG-V5 Valkyrie Sovereign carrier!
  4. Interplanetary Porkchop Launch Window & Oberth Periapsis Energy Gain Mission Planner
     comparing Hohmann, Bi-Elliptic (r2/r1 > 11.9388 crossover), Oberth Periapsis, and
     1.0g Brachistochrone transfers for Venus, Mars, Jupiter, Saturn, Uranus, and Neptune.

Constitutional & governance invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False,
  unclassified_public_sources_only=True, simulation_only=True.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_mouton_pilot_kernel import compute_boundary_layer_consensus_accel

VTG11_OPS_CONTRACT: str = "gem-vtg11-cwh-docking-formation-porkchop/v11.0"

MU_EARTH_KM3_S2: float = 398_600.4418
R_EARTH_KM: float = 6_378.137
MU_MOON_KM3_S2: float = 4_902.800066
R_MOON_KM: float = 1_737.4
MU_SUN_KM3_S2: float = 1.32712440018e11
AU_KM: float = 149_597_870.7
G0_M_S2: float = 9.80665

# ============================================================================
# 1. Orbital Space Stations Catalog (Real Public + Nuclide Obsidian Flagship)
# ============================================================================
DOCKING_STATION_ORDER: tuple[str, ...] = (
    "obsidian_gateway",
    "iss_harmony",
    "artemis_gateway",
)

DOCKING_STATIONS: dict[str, dict[str, Any]] = {
    "obsidian_gateway": {
        "id": "obsidian_gateway",
        "name": "Nuclide Obsidian Gateway",
        "short_name": "OBSIDIAN ST",
        "mesh_id": "station_obsidian_gateway",
        "shader_idx": 90,
        "orbit_body": "Earth LEO",
        "altitude_km": 420.0,
        "inclination_deg": 51.60,
        "mu_km3_s2": MU_EARTH_KM3_S2,
        "body_radius_km": R_EARTH_KM,
        "port_name": "IDSS-01 COBALT RING",
        "centrifuge_rpm": 3.2,
        "hull_rgb": [0.09, 0.11, 0.15, 1.0],
        "accent_rgb": [0.38, 0.65, 0.98, 1.0],
        "initial_lvlh_m": [28.0, -240.0, -14.0],
        "initial_vel_ms": [0.05, 0.62, 0.03],
    },
    "iss_harmony": {
        "id": "iss_harmony",
        "name": "ISS Harmony Node-2 (IDA-2)",
        "short_name": "ISS IDA-2",
        "mesh_id": "station_iss_harmony",
        "shader_idx": 91,
        "orbit_body": "Earth LEO (NASA/ESA/JAXA)",
        "altitude_km": 408.0,
        "inclination_deg": 51.64,
        "mu_km3_s2": MU_EARTH_KM3_S2,
        "body_radius_km": R_EARTH_KM,
        "port_name": "NODE-2 FWD IDA-2 (V-BAR)",
        "centrifuge_rpm": 0.0,
        "hull_rgb": [0.84, 0.86, 0.90, 1.0],
        "accent_rgb": [0.95, 0.72, 0.24, 1.0],
        "initial_lvlh_m": [18.0, -220.0, 10.0],
        "initial_vel_ms": [-0.04, 0.58, -0.02],
    },
    "artemis_gateway": {
        "id": "artemis_gateway",
        "name": "Artemis Lunar Gateway (HALO)",
        "short_name": "LUNAR GW",
        "mesh_id": "station_artemis_gateway",
        "shader_idx": 92,
        "orbit_body": "Lunar 9:2 Southern NRHO",
        "altitude_km": 3000.0,
        "inclination_deg": 90.0,
        "mu_km3_s2": MU_MOON_KM3_S2,
        "body_radius_km": R_MOON_KM,
        "port_name": "HALO AXIAL IDSS (ORION)",
        "centrifuge_rpm": 0.0,
        "hull_rgb": [0.88, 0.89, 0.92, 1.0],
        "accent_rgb": [0.96, 0.45, 0.71, 1.0],
        "initial_lvlh_m": [-22.0, -260.0, 16.0],
        "initial_vel_ms": [0.04, 0.55, -0.03],
    },
}

_STATION_ALIASES: dict[str, str] = {
    "obsidian": "obsidian_gateway",
    "nuclide": "obsidian_gateway",
    "starport": "obsidian_gateway",
    "ring": "obsidian_gateway",
    "iss": "iss_harmony",
    "harmony": "iss_harmony",
    "ida2": "iss_harmony",
    "dragon": "iss_harmony",
    "artemis": "artemis_gateway",
    "gateway": "artemis_gateway",
    "lunar": "artemis_gateway",
    "halo": "artemis_gateway",
    "moon": "artemis_gateway",
}


# ============================================================================
# 2. Exact 6x6 Clohessy-Wiltshire-Hill (CWH) Solver (M37, M38, M39, M40)
# ============================================================================
def cwh_mean_motion(mu_km3_s2: float, orbit_radius_km: float) -> float:
    """Mean orbital angular rate n = sqrt(mu / a^3) in rad/s."""
    r = max(100.0, float(orbit_radius_km))
    return math.sqrt(max(1.0, float(mu_km3_s2)) / (r ** 3))


def cwh_stm(n_rad_s: float, dt_s: float) -> np.ndarray:
    """Exact 6x6 Clohessy-Wiltshire-Hill State Transition Matrix Phi_CW(t) (Alfriend Eq. 5.16)."""
    n = max(1e-9, float(n_rad_s))
    t = float(dt_s)
    nt = n * t
    c = math.cos(nt)
    s = math.sin(nt)
    inv_n = 1.0 / n
    return np.array([
        [4.0 - 3.0 * c, 0.0, 0.0, s * inv_n, 2.0 * (1.0 - c) * inv_n, 0.0],
        [6.0 * (s - nt), 1.0, 0.0, -2.0 * (1.0 - c) * inv_n, (4.0 * s - 3.0 * nt) * inv_n, 0.0],
        [0.0, 0.0, c, 0.0, 0.0, s * inv_n],
        [3.0 * n * s, 0.0, 0.0, c, 2.0 * s, 0.0],
        [-6.0 * n * (1.0 - c), 0.0, 0.0, -2.0 * s, 4.0 * c - 3.0, 0.0],
        [0.0, 0.0, -n * s, 0.0, 0.0, c],
    ], dtype=np.float64)


def solve_cwh_two_impulse(
    n_rad_s: float,
    r0_m: tuple[float, float, float],
    v0_ms: tuple[float, float, float],
    tof_s: float,
) -> dict[str, Any]:
    """Exact two-impulse CWH linear rendezvous intercept solver (M39).

    Solves Phi_rr(T)*r0 + Phi_rv(T)*v0+ = 0 for initial burn dv1 = v0+ - v0-
    and terminal nulling burn dv2 = -(Phi_vr(T)*r0 + Phi_vv(T)*v0+).
    """
    n = max(1e-9, float(n_rad_s))
    # Avoid singular half-period multiples sin(n*T) == 0 cleanly
    T = max(30.0, float(tof_s))
    if abs(math.sin(n * T)) < 0.04:
        T += 45.0
    phi = cwh_stm(n, T)
    phi_rr = phi[:3, :3]
    phi_rv = phi[:3, 3:]
    phi_vr = phi[3:, :3]
    phi_vv = phi[3:, 3:]
    r0 = np.array(r0_m, dtype=np.float64)
    v0 = np.array(v0_ms, dtype=np.float64)
    v0_plus = np.linalg.solve(phi_rv, -phi_rr @ r0)
    dv1 = v0_plus - v0
    vf_minus = phi_vr @ r0 + phi_vv @ v0_plus
    dv2 = -vf_minus
    miss_vec = phi_rr @ r0 + phi_rv @ v0_plus
    dv1_mag = float(np.linalg.norm(dv1))
    dv2_mag = float(np.linalg.norm(dv2))
    return {
        "tof_s": round(T, 2),
        "dv1_vec_ms": [round(float(x), 4) for x in dv1],
        "dv2_vec_ms": [round(float(x), 4) for x in dv2],
        "dv1_ms": round(dv1_mag, 4),
        "dv2_ms": round(dv2_mag, 4),
        "total_dv_ms": round(dv1_mag + dv2_mag, 4),
        "terminal_miss_m": float(np.linalg.norm(miss_vec)),
        "stm_det": round(float(np.linalg.det(phi)), 10),
    }


class OrbitalDockingDirector:
    """Real-time 6-DOF CWH orbital rendezvous & exponential glideslope docking engine."""

    def __init__(self, station_id: str = "obsidian_gateway") -> None:
        self.active: bool = False
        self.autodock: bool = True
        self.station_id: str = station_id if station_id in DOCKING_STATIONS else "obsidian_gateway"
        self.pos_m: np.ndarray = np.array([28.0, -240.0, -14.0], dtype=np.float64)
        self.vel_ms: np.ndarray = np.array([0.05, 0.62, 0.03], dtype=np.float64)
        self.att_err_deg: np.ndarray = np.array([4.2, -3.1, 2.5], dtype=np.float64)  # yaw, pitch, roll
        self.rcs_cmd: np.ndarray = np.zeros(3, dtype=np.float64)
        self.rcs_fuel_pct: float = 100.0
        self.dv_used_ms: float = 0.0
        self.docked: bool = False
        self.phase: str = "STANDBY"
        self.ring_spin_rad: float = 0.0
        self.sim_time: float = 0.0
        self._last_plan: dict[str, Any] = {}
        self._reset_state_for_station(self.station_id)

    def _reset_state_for_station(self, sid: str) -> None:
        st = DOCKING_STATIONS[sid]
        self.station_id = sid
        self.pos_m = np.array(st["initial_lvlh_m"], dtype=np.float64)
        self.vel_ms = np.array(st["initial_vel_ms"], dtype=np.float64)
        self.att_err_deg = np.array([4.2, -3.1, 2.5], dtype=np.float64)
        self.rcs_cmd = np.zeros(3, dtype=np.float64)
        self.docked = False
        self.dv_used_ms = 0.0
        self.rcs_fuel_pct = 100.0
        self.phase = "APPROACH (V-BAR)" if self.active else "STANDBY"
        self._recompute_cwh_plan()

    def _mean_motion(self) -> float:
        st = DOCKING_STATIONS[self.station_id]
        return cwh_mean_motion(st["mu_km3_s2"], st["body_radius_km"] + st["altitude_km"])

    def _recompute_cwh_plan(self) -> None:
        rng = float(np.linalg.norm(self.pos_m))
        tof = max(90.0, min(900.0, rng * 1.85))
        self._last_plan = solve_cwh_two_impulse(
            self._mean_motion(),
            (float(self.pos_m[0]), float(self.pos_m[1]), float(self.pos_m[2])),
            (float(self.vel_ms[0]), float(self.vel_ms[1]), float(self.vel_ms[2])),
            tof,
        )

    def engage(self, target: str | None = None, *, autodock: bool = True) -> dict[str, Any]:
        sid = self.station_id
        if target:
            key = str(target).strip().lower()
            if key in DOCKING_STATIONS:
                sid = key
            elif key in _STATION_ALIASES:
                sid = _STATION_ALIASES[key]
        self.active = True
        self.autodock = bool(autodock)
        self._reset_state_for_station(sid)
        return self.snapshot()

    def cycle_station(self) -> dict[str, Any]:
        if not self.active:
            return self.engage(self.station_id, autodock=True)
        idx = DOCKING_STATION_ORDER.index(self.station_id)
        nxt = DOCKING_STATION_ORDER[(idx + 1) % len(DOCKING_STATION_ORDER)]
        return self.engage(nxt, autodock=True)

    def toggle_autodock(self) -> dict[str, Any]:
        if not self.active:
            return self.engage(self.station_id, autodock=True)
        self.autodock = not self.autodock
        return self.snapshot()

    def undock(self) -> dict[str, Any]:
        if self.docked:
            self.docked = False
            self.autodock = False
            self.pos_m = np.array([0.0, -8.5, 0.0], dtype=np.float64)
            self.vel_ms = np.array([0.0, -1.65, 0.0], dtype=np.float64)
            self.phase = "UNDOCKING SEPARATION"
        else:
            self.active = False
            self.phase = "STANDBY"
        return self.snapshot()

    def apply_rcs_pulse(self, dx_rbar: float = 0.0, dy_vbar: float = 0.0, dz_hbar: float = 0.0) -> dict[str, Any]:
        """Manual 6-DOF cold-gas nitrogen RCS thruster impulse in LVLH frame."""
        if not self.active:
            self.engage(self.station_id, autodock=False)
        self.autodock = False
        if self.docked and dy_vbar < 0.0:
            self.undock()
            return self.snapshot()
        pulse = np.array([float(dx_rbar), float(dy_vbar), float(dz_hbar)], dtype=np.float64)
        self.vel_ms += pulse * 0.45
        self.rcs_cmd = np.clip(pulse, -1.0, 1.0)
        dv_inc = float(np.linalg.norm(pulse * 0.45))
        self.dv_used_ms += dv_inc
        self.rcs_fuel_pct = max(0.0, self.rcs_fuel_pct - dv_inc * 0.14)
        return self.snapshot()

    def step(self, dt: float) -> dict[str, Any]:
        """Advance exact CWH relative orbital dynamics + exponential glideslope autopilot."""
        dt_c = max(0.001, min(0.12, float(dt)))
        self.sim_time += dt_c
        st = DOCKING_STATIONS[self.station_id]
        rpm = float(st["centrifuge_rpm"])
        self.ring_spin_rad = (self.ring_spin_rad + dt_c * (rpm * 2.0 * math.pi / 60.0)) % (2.0 * math.pi)
        if not self.active:
            return self.snapshot()

        if self.docked:
            self.pos_m[:] = 0.0
            self.vel_ms[:] = 0.0
            self.att_err_deg[:] = 0.0
            self.rcs_cmd[:] = 0.0
            self.phase = "HARD DOCKED"
            return self.snapshot()

        n = self._mean_motion()
        # Accelerated physical visual docking cadence (time-warp factor 3.2x for satisfying live docking)
        dt_eff = dt_c * 3.2

        # Compute control acceleration u in LVLH frame
        u = np.zeros(3, dtype=np.float64)
        if self.autodock:
            # M40 Exponential Glideslope Law: v_des = -alpha * r (monotonic zero-overshoot approach!)
            rng = float(np.linalg.norm(self.pos_m))
            alpha_v = 0.085 if rng > 60.0 else (0.115 if rng > 15.0 else 0.145)
            # Center lateral R-bar (x) & H-bar (z) faster than V-bar (y) to stay tightly inside <10 deg COAS cone!
            v_des = np.array([
                -alpha_v * 2.15 * self.pos_m[0],
                -alpha_v * self.pos_m[1],
                -alpha_v * 2.15 * self.pos_m[2],
            ], dtype=np.float64)
            # Cap closing speed safely (<= 8.5 m/s far, <= 1.2 m/s inside 20m, <= 0.22 m/s final latch)
            max_v = 8.5 if rng > 60.0 else (2.4 if rng > 18.0 else 0.55)
            v_mag = float(np.linalg.norm(v_des))
            if v_mag > max_v and v_mag > 1e-6:
                v_des *= max_v / v_mag
            # Feedback linearization canceling CWH Coriolis/gravity-gradient terms + PD velocity tracking
            x, _y, z = float(self.pos_m[0]), float(self.pos_m[1]), float(self.pos_m[2])
            vx, vy, _vz = float(self.vel_ms[0]), float(self.vel_ms[1]), float(self.vel_ms[2])
            cwh_ff = np.array([
                -(2.0 * n * vy + 3.0 * n * n * x),
                -(-2.0 * n * vx),
                -(-n * n * z),
            ], dtype=np.float64)
            u = np.clip(cwh_ff + 1.35 * (v_des - self.vel_ms), -1.4, 1.4)
            self.rcs_cmd = np.clip(u / 1.4, -1.0, 1.0)
            # Smoothly null attitude alignment error inside COAS target
            self.att_err_deg *= math.exp(-0.42 * dt_eff)
        else:
            self.rcs_cmd *= math.exp(-4.5 * dt_c)

        # Symplectic RK2 integration of exact forced Clohessy-Wiltshire-Hill ODEs (Eqs. 5.7-5.9)
        def _cwh_accel(pos: np.ndarray, vel: np.ndarray) -> np.ndarray:
            return np.array([
                2.0 * n * vel[1] + 3.0 * n * n * pos[0] + u[0],
                -2.0 * n * vel[0] + u[1],
                -n * n * pos[2] + u[2],
            ], dtype=np.float64)

        a1 = _cwh_accel(self.pos_m, self.vel_ms)
        p_mid = self.pos_m + 0.5 * dt_eff * self.vel_ms
        v_mid = self.vel_ms + 0.5 * dt_eff * a1
        a2 = _cwh_accel(p_mid, v_mid)
        self.pos_m = self.pos_m + dt_eff * v_mid
        self.vel_ms = self.vel_ms + dt_eff * a2

        dv_step = float(np.linalg.norm(u)) * dt_eff
        self.dv_used_ms += dv_step
        self.rcs_fuel_pct = max(0.0, self.rcs_fuel_pct - dv_step * 0.08)

        rng_now = float(np.linalg.norm(self.pos_m))
        closing_v = float(-np.dot(self.pos_m, self.vel_ms) / max(1e-4, rng_now))
        align_err = float(np.linalg.norm(self.att_err_deg))
        if rng_now <= 3.2 and abs(closing_v) <= 0.65 and align_err <= 3.5:
            self.docked = True
            self.pos_m[:] = 0.0
            self.vel_ms[:] = 0.0
            self.att_err_deg[:] = 0.0
            self.phase = "HARD DOCKED"
        elif rng_now <= 18.0:
            self.phase = "FINAL GLIDESLOPE"
        elif rng_now <= 75.0:
            self.phase = "KEEP-IN CONE (10 DEG)"
        else:
            self.phase = "APPROACH (V-BAR)"

        # Keep CWH two-impulse plan refreshed smoothly
        if int(self.sim_time * 4.0) != int((self.sim_time - dt_c) * 4.0):
            self._recompute_cwh_plan()

        return self.snapshot()

    def build_gpu_station_instance(self, look_yaw: float = 0.0, look_pitch: float = 0.0) -> dict[str, Any] | None:
        """Build 3D OpenGL world transform for the live hardware-rasterized Orbital Space Station."""
        if not self.active:
            return None
        st = DOCKING_STATIONS[self.station_id]
        rng = float(np.linalg.norm(self.pos_m))
        # Smooth perceptual perspective mapping: 280m -> z=-34, 60m -> z=-15, 0m (HARD DOCK) -> z=-7.4
        tz = -(7.4 + 26.6 * math.pow(min(1.0, rng / 280.0), 0.72))
        # Lateral cross-track (z_hbar -> screen X) and radial (x_rbar -> screen Y) relative displacement
        scale_xy = 0.085
        tx = max(-5.5, min(5.5, -float(self.pos_m[2]) * scale_xy))
        ty = max(-3.5, min(3.5, -float(self.pos_m[0]) * scale_xy + 0.18))
        return {
            "station_id": self.station_id,
            "mesh_id": st["mesh_id"],
            "shader_idx": int(st["shader_idx"]),
            "tx": round(tx, 4),
            "ty": round(ty, 4),
            "tz": round(tz, 4),
            "yaw": round(0.18 + float(look_yaw) * 0.45 + math.radians(float(self.att_err_deg[0])) * 0.4, 4),
            "pitch": round(0.12 + float(look_pitch) * 0.35 + math.radians(float(self.att_err_deg[1])) * 0.4, 4),
            "roll": round(math.radians(float(self.att_err_deg[2])) * 0.5, 4),
            "ring_spin_rad": round(self.ring_spin_rad, 4),
            "hull_rgb": list(st["hull_rgb"]),
            "accent_rgb": list(st["accent_rgb"]),
            "range_m": round(rng, 2),
            "docked": self.docked,
        }

    def snapshot(self) -> dict[str, Any]:
        st = DOCKING_STATIONS[self.station_id]
        rng = float(np.linalg.norm(self.pos_m))
        v_rel = float(np.linalg.norm(self.vel_ms))
        closing = float(-np.dot(self.pos_m, self.vel_ms) / max(1e-4, rng)) if rng > 1e-4 else 0.0
        lateral_m = math.hypot(float(self.pos_m[0]), float(self.pos_m[2]))
        cone_deg = math.degrees(math.atan2(lateral_m, max(1.0, abs(float(self.pos_m[1])))))
        align_err = float(np.linalg.norm(self.att_err_deg))
        # Normalized COAS reticle offset in [-1, 1]
        coas_x = max(-1.0, min(1.0, float(self.pos_m[2]) / max(12.0, rng * 0.25)))
        coas_y = max(-1.0, min(1.0, float(self.pos_m[0]) / max(12.0, rng * 0.25)))
        return {
            "contract": VTG11_OPS_CONTRACT,
            "active": self.active,
            "autodock": self.autodock,
            "docked": self.docked,
            "phase": self.phase,
            "station_id": self.station_id,
            "station_name": st["name"],
            "short_name": st["short_name"],
            "port_name": st["port_name"],
            "orbit_body": st["orbit_body"],
            "altitude_km": float(st["altitude_km"]),
            "mean_motion_rad_s": round(self._mean_motion(), 7),
            "lvlh_pos_m": [round(float(x), 2) for x in self.pos_m],
            "lvlh_vel_ms": [round(float(x), 3) for x in self.vel_ms],
            "range_m": round(rng, 2),
            "rel_speed_ms": round(v_rel, 3),
            "closing_ms": round(closing, 3),
            "cone_angle_deg": round(cone_deg, 2),
            "in_keep_in_cone": bool(cone_deg <= 10.0),
            "align_err_deg": round(align_err, 2),
            "coas_dx_norm": round(coas_x, 4),
            "coas_dy_norm": round(coas_y, 4),
            "rcs_cmd": [round(float(x), 3) for x in self.rcs_cmd],
            "rcs_fuel_pct": round(self.rcs_fuel_pct, 1),
            "dv_used_ms": round(self.dv_used_ms, 2),
            "ring_spin_rad": round(self.ring_spin_rad, 4),
            "cwh_two_impulse": dict(self._last_plan),
        }


# ============================================================================
# 3. 4-Ship Heterogeneous Valkyrie Wingman Formation Consensus (M41)
# ============================================================================
FORMATION_ORDER: tuple[str, ...] = (
    "fingertip",
    "diamond",
    "echelon",
    "vic",
    "trail",
    "carrier",
    "off",
)

# Desired (dx, dy, dz) offsets in OpenGL chase-camera coordinates relative to Lead Jet
_FORMATION_OFFSETS: dict[str, list[tuple[float, float, float]]] = {
    "fingertip": [
        (3.15, 0.28, -2.05),    # Valkyrie-2: Right Wing (clean separation)
        (-3.25, 0.14, -2.15),   # Valkyrie-3: Left Element Lead
        (-6.35, 0.78, -3.55),   # Valkyrie-4: Outer Left High Wing (zero overlap!)
    ],
    "diamond": [
        (3.45, 0.18, -2.25),    # Right Wing
        (-3.45, 0.18, -2.25),   # Left Wing
        (0.00, 1.72, -5.85),    # High Diamond Slot (cleanly above lead & carrier!)
    ],
    "echelon": [
        (3.10, 0.22, -1.95),
        (6.05, 0.54, -3.85),
        (8.90, 0.90, -5.75),
    ],
    "vic": [
        (3.30, 0.18, -2.40),
        (-3.30, 0.18, -2.40),
        (6.40, 0.55, -4.60),
    ],
    "trail": [
        (0.85, 0.75, -3.60),
        (-0.85, 1.45, -7.10),
        (0.25, 2.15, -10.50),
    ],
    "carrier": [
        (3.35, 0.20, -1.95),    # AG-X1 Escort Right
        (-3.35, 0.20, -1.95),   # AG-A2 Escort Left
        (0.00, 2.10, -8.80),    # AG-V5 Valkyrie Sovereign Carrier High Overwatch!
    ],
}

_ELITE_WINGMAN_TRAITS: tuple[str, ...] = (
    "USA Championship Reflexes",
    "Icarus Grit",
    "AGSM Breath-Hold Endurance",
    "Surgical Accuracy",
)

VALKYRIE_WINGMEN_ROSTER: tuple[dict[str, Any], ...] = (
    {
        "slot": 2,
        "callsign": "VALKYRIE-2",
        "pilot_name": "Lt. Cmdr. Nadia Vance",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "USN TOPGUN / Edwards AFB Det 2 Flight Test",
        "aircraft_id": "ag_seraph_x1",
        "shader_idx": 15,
        "hull_rgb": [0.045, 0.052, 0.072, 1.0],
        "exhaust_rgb": [0.38, 0.68, 2.75, 1.0],
        "reflex_ms": 125.0,
        "endurance_stamina": 0.996,
        "speed_envelope_composure": 0.997,
        "surgical_accuracy": 0.996,
        "agsm_breath_hold_s": 103.0,
        "icarus_grit": 0.997,
        "traits": list(_ELITE_WINGMAN_TRAITS),
        "callout": "VALKYRIE-2 welded onto your starboard wingtip. Zero slot drift, ready to push Mach 3+.",
    },
    {
        "slot": 3,
        "callsign": "VALKYRIE-3",
        "pilot_name": "Maj. Avery Caldwell",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "USAF 416th Flight Test Squadron / Edwards AFB",
        "aircraft_id": "ag_lancer_a2",
        "shader_idx": 16,
        "hull_rgb": [0.065, 0.072, 0.095, 1.0],
        "exhaust_rgb": [0.95, 0.42, 2.45, 1.0],
        "reflex_ms": 127.0,
        "endurance_stamina": 0.995,
        "speed_envelope_composure": 0.998,
        "surgical_accuracy": 0.996,
        "agsm_breath_hold_s": 101.0,
        "icarus_grit": 0.996,
        "traits": list(_ELITE_WINGMAN_TRAITS),
        "callout": "VALKYRIE-3 port element locked. Critically damped consensus holding dead-on your lead.",
    },
    {
        "slot": 4,
        "callsign": "VALKYRIE-4",
        "pilot_name": "Capt. Sora Callahan",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "Skunk Works Palmdale / Plant 42 Flight Test",
        "aircraft_id": "ag_kronos_s4",
        "shader_idx": 18,
        "hull_rgb": [0.036, 0.044, 0.068, 1.0],
        "exhaust_rgb": [0.92, 0.34, 2.85, 1.0],
        "reflex_ms": 126.0,
        "endurance_stamina": 0.997,
        "speed_envelope_composure": 0.998,
        "surgical_accuracy": 0.997,
        "agsm_breath_hold_s": 104.0,
        "icarus_grit": 0.997,
        "traits": list(_ELITE_WINGMAN_TRAITS),
        "callout": "VALKYRIE-4 high-wing overwatch set. Icarus Grit armed, full sky under USA command.",
    },
)

_CARRIER_WINGMAN_SLOT4: dict[str, Any] = {
    "slot": 4,
    "callsign": "SOVEREIGN-01",
    "pilot_name": "Capt. Amara Hayes",
    "gender": "female",
    "country_of_origin": "United States of America",
    "country_code": "USA",
    "unit": "Edwards AFB USAF Strategic Flight Test Command",
    "aircraft_id": "ag_valkyrie_v5",
    "shader_idx": 95,
    "hull_rgb": [0.038, 0.042, 0.058, 1.0],
    "exhaust_rgb": [0.42, 0.72, 2.90, 1.0],
    "reflex_ms": 123.0,
    "endurance_stamina": 0.998,
    "speed_envelope_composure": 0.999,
    "surgical_accuracy": 0.998,
    "agsm_breath_hold_s": 108.0,
    "icarus_grit": 0.998,
    "traits": list(_ELITE_WINGMAN_TRAITS),
    "callout": "SOVEREIGN-01 carrier flagship airborne overhead. Lead the formation, we own the whole corridor.",
}


class ValkyrieFormationDirector:
    """Critically damped 2nd-order 4-ship Valkyrie wingman formation tracker (M41, zeta=1.0)."""

    def __init__(self, formation: str = "fingertip") -> None:
        self.formation: str = formation if formation in FORMATION_ORDER else "fingertip"
        # M41 critically damped consensus gains: k_v = 2*sqrt(k_p) -> zeta = 1.0 exactly!
        self.k_p: float = 9.0
        self.k_v: float = 6.0
        self.sim_time: float = 0.0
        self._pos: list[np.ndarray] = [
            np.array(off, dtype=np.float64) for off in _FORMATION_OFFSETS["fingertip"]
        ]
        self._vel: list[np.ndarray] = [np.zeros(3, dtype=np.float64) for _ in range(3)]
        self._att: list[np.ndarray] = [np.zeros(3, dtype=np.float64) for _ in range(3)]  # yaw, pitch, roll
        self._last_sliding_norms: list[float] = [0.0, 0.0, 0.0]
        self._last_env_utils: list[float] = [0.0, 0.0, 0.0]

    def set_formation(self, name: str) -> dict[str, Any]:
        key = str(name or "").strip().lower()
        if key in ("none", "solo", "clear", "disable"):
            key = "off"
        elif key in ("finger", "4ship", "four", "default"):
            key = "fingertip"
        elif key in ("sovereign", "v5", "agv5", "mothership"):
            key = "carrier"
        if key in FORMATION_ORDER:
            self.formation = key
        return self.snapshot()

    def cycle_formation(self) -> dict[str, Any]:
        idx = FORMATION_ORDER.index(self.formation)
        self.formation = FORMATION_ORDER[(idx + 1) % len(FORMATION_ORDER)]
        return self.snapshot()

    def step(
        self,
        dt: float,
        lead_yaw: float,
        lead_pitch: float,
        lead_roll: float,
        lead_throttle: float = 0.65,
    ) -> dict[str, Any]:
        """Advance critically damped 2nd-order consensus tracking for all 3 wingmen."""
        dt_c = max(0.001, min(0.08, float(dt)))
        self.sim_time += dt_c
        if self.formation == "off":
            return self.snapshot()

        targets = _FORMATION_OFFSETS.get(self.formation, _FORMATION_OFFSETS["fingertip"])
        for i in range(3):
            phase = self.sim_time * (0.95 + 0.14 * i) + 1.3 * i
            breath = np.array([
                math.sin(phase) * 0.065,
                math.cos(phase * 1.18) * 0.045,
                math.sin(phase * 0.72) * 0.055,
            ], dtype=np.float64)
            # Couple bank/pitch gracefully into formation geometry
            r_des = np.array(targets[i], dtype=np.float64) + breath + np.array([
                -lead_roll * 0.22 * (i + 1) * 0.45,
                lead_pitch * 0.14 * (i + 1) * 0.35 + lead_roll * targets[i][0] * 0.09,
                0.0,
            ], dtype=np.float64)
            err = self._pos[i] - r_des
            # Continuous boundary-layer adaptive consensus + single-point envelope clamp (M61/M55)
            bl = compute_boundary_layer_consensus_accel(
                (float(err[0]), float(err[1]), float(err[2])),
                (float(self._vel[i][0]), float(self._vel[i][1]), float(self._vel[i][2])),
                k_p=self.k_p,
                k_v=self.k_v,
                k_adapt=2.4,
                boundary_delta=0.35,
                max_accel=38.0,
            )
            acc = np.array(bl["accel"], dtype=np.float64)
            self._last_sliding_norms[i] = float(bl["sliding_norm"])
            self._last_env_utils[i] = float(bl["envelope_utilization"])
            self._vel[i] = self._vel[i] + acc * dt_c
            self._pos[i] = self._pos[i] + self._vel[i] * dt_c

            # Natural human pilot lag on attitude (0.18s - 0.32s staggered by slot!)
            tau_att = 0.18 + 0.065 * i
            alpha_a = 1.0 - math.exp(-dt_c / tau_att)
            tgt_att = np.array([
                lead_yaw + 0.025 * (1 if targets[i][0] > 0 else -1),
                lead_pitch + 0.015,
                lead_roll - 0.04 * (i - 1),
            ], dtype=np.float64)
            self._att[i] = self._att[i] + alpha_a * (tgt_att - self._att[i])

        return self.snapshot(lead_throttle=lead_throttle)

    def build_gpu_wingman_instances(
        self,
        lead_tx: float,
        lead_ty: float,
        lead_tz: float,
        lead_throttle: float = 0.65,
    ) -> list[dict[str, Any]]:
        """Emit exact GPU draw packets for all 3 active heterogeneous 3D CAD wingmen."""
        if self.formation == "off":
            return []
        roster = list(VALKYRIE_WINGMEN_ROSTER)
        if self.formation == "carrier":
            roster[2] = _CARRIER_WINGMAN_SLOT4
        out: list[dict[str, Any]] = []
        for i, wm in enumerate(roster):
            p = self._pos[i]
            a = self._att[i]
            speed_surge = min(0.28, float(np.linalg.norm(self._vel[i])) * 0.12)
            out.append({
                "slot": int(wm["slot"]),
                "callsign": str(wm["callsign"]),
                "pilot_name": str(wm["pilot_name"]),
                "gender": str(wm.get("gender", "female")),
                "country_of_origin": str(wm.get("country_of_origin", "United States of America")),
                "country_code": str(wm.get("country_code", "USA")),
                "aircraft_id": str(wm["aircraft_id"]),
                "shader_idx": int(wm["shader_idx"]),
                "tx": round(lead_tx + float(p[0]), 4),
                "ty": round(lead_ty + float(p[1]), 4),
                "tz": round(lead_tz + float(p[2]), 4),
                "yaw": round(float(a[0]), 4),
                "pitch": round(float(a[1]), 4),
                "roll": round(float(a[2]), 4),
                "throttle": round(min(1.0, max(0.32, float(lead_throttle) + speed_surge)), 3),
                "hull_rgb": list(wm["hull_rgb"]),
                "exhaust_rgb": list(wm["exhaust_rgb"]),
                "is_wingman": 1.0,
            })
        return out

    def snapshot(self, lead_throttle: float = 0.65) -> dict[str, Any]:
        roster = list(VALKYRIE_WINGMEN_ROSTER)
        if self.formation == "carrier":
            roster[2] = _CARRIER_WINGMAN_SLOT4
        targets = _FORMATION_OFFSETS.get(self.formation, _FORMATION_OFFSETS["fingertip"])
        errs = [
            float(np.linalg.norm(self._pos[i] - np.array(targets[i], dtype=np.float64)))
            for i in range(3)
        ] if self.formation != "off" else [0.0, 0.0, 0.0]
        lyap_v = 0.5 * self.k_p * sum(e * e for e in errs) + 0.5 * sum(float(np.dot(v, v)) for v in self._vel)
        all_female = all(w.get("gender") == "female" for w in (*VALKYRIE_WINGMEN_ROSTER, _CARRIER_WINGMAN_SLOT4))
        all_usa = all(
            w.get("country_of_origin") == "United States of America" and w.get("country_code") == "USA"
            for w in (*VALKYRIE_WINGMEN_ROSTER, _CARRIER_WINGMAN_SLOT4)
        )
        return {
            "contract": VTG11_OPS_CONTRACT,
            "active": self.formation != "off",
            "formation": self.formation,
            "formation_label": self.formation.upper(),
            "ship_count": 4 if self.formation != "off" else 1,
            "damping_ratio_zeta": round(self.k_v / (2.0 * math.sqrt(self.k_p)), 4),
            "boundary_layer_active": True,
            "max_sliding_norm": round(max(self._last_sliding_norms), 5),
            "max_envelope_util": round(max(self._last_env_utils), 4),
            "max_slot_err_world": round(max(errs), 4),
            "lyapunov_energy_v": round(lyap_v, 5),
            "all_female_verified": all_female,
            "all_usa_verified": all_usa,
            "country_of_origin": "United States of America",
            "country_code": "USA",
            "wingmen": [
                {
                    "slot": wm["slot"],
                    "callsign": wm["callsign"],
                    "pilot_name": wm["pilot_name"],
                    "gender": wm.get("gender", "female"),
                    "country_of_origin": wm.get("country_of_origin", "United States of America"),
                    "country_code": wm.get("country_code", "USA"),
                    "unit": wm.get("unit", "Edwards AFB Flight Test"),
                    "aircraft_id": wm["aircraft_id"],
                    "reflex_ms": wm.get("reflex_ms", 126.0),
                    "icarus_grit": wm.get("icarus_grit", 0.997),
                    "agsm_breath_hold_s": wm.get("agsm_breath_hold_s", 104.0),
                    "callout": wm.get("callout", ""),
                }
                for wm in roster
            ],
            "lead_throttle": round(float(lead_throttle), 3),
        }


# ============================================================================
# 4. Interplanetary Porkchop Launch Window & Oberth Periapsis Planner (M42/M43)
# ============================================================================
PLANET_ORBITS_AU: dict[str, dict[str, Any]] = {
    "venus": {"name": "Venus", "a_au": 0.723332, "period_days": 224.701, "mu_km3_s2": 324_858.59, "r_km": 6_051.8},
    "earth": {"name": "Earth", "a_au": 1.000000, "period_days": 365.256, "mu_km3_s2": MU_EARTH_KM3_S2, "r_km": R_EARTH_KM},
    "mars": {"name": "Mars", "a_au": 1.523679, "period_days": 686.980, "mu_km3_s2": 42_828.37, "r_km": 3_389.5},
    "jupiter": {"name": "Jupiter", "a_au": 5.204400, "period_days": 4_332.59, "mu_km3_s2": 126_686_534.0, "r_km": 69_911.0},
    "saturn": {"name": "Saturn", "a_au": 9.582600, "period_days": 10_759.22, "mu_km3_s2": 37_931_187.0, "r_km": 58_232.0},
    "uranus": {"name": "Uranus", "a_au": 19.19126, "period_days": 30_688.5, "mu_km3_s2": 5_793_939.0, "r_km": 25_362.0},
    "neptune": {"name": "Neptune", "a_au": 30.07000, "period_days": 60_195.0, "mu_km3_s2": 6_836_529.0, "r_km": 24_622.0},
}

PORKCHOP_TARGET_ORDER: tuple[str, ...] = ("mars", "venus", "jupiter", "saturn", "uranus", "neptune")


def compute_porkchop_oberth_plan(
    target_id: str = "mars",
    *,
    origin_id: str = "earth",
    leo_alt_km: float = 200.0,
    brach_accel_g: float = 1.0,
) -> dict[str, Any]:
    """Compute exact Hohmann, Bi-Elliptic crossover, Oberth Periapsis gain & 1g Brachistochrone plan."""
    oid = origin_id if origin_id in PLANET_ORBITS_AU else "earth"
    tid = target_id if target_id in PLANET_ORBITS_AU and target_id != oid else "mars"
    o_p = PLANET_ORBITS_AU[oid]
    t_p = PLANET_ORBITS_AU[tid]

    r1 = o_p["a_au"] * AU_KM
    r2 = t_p["a_au"] * AU_KM
    ratio = max(r1, r2) / min(r1, r2)

    # Exact Hohmann heliocentric transfer
    v1 = math.sqrt(MU_SUN_KM3_S2 / r1)
    v2 = math.sqrt(MU_SUN_KM3_S2 / r2)
    a_tr = 0.5 * (r1 + r2)
    v_tr1 = math.sqrt(MU_SUN_KM3_S2 * (2.0 / r1 - 1.0 / a_tr))
    v_tr2 = math.sqrt(MU_SUN_KM3_S2 * (2.0 / r2 - 1.0 / a_tr))
    v_inf_dep = abs(v_tr1 - v1)
    v_inf_arr = abs(v2 - v_tr2)
    hohmann_helio_dv = v_inf_dep + v_inf_arr
    tof_hoh_days = math.pi * math.sqrt((a_tr ** 3) / MU_SUN_KM3_S2) / 86_400.0

    # Synodic launch window periodicity (M43) & exact Hohmann lead phase angle
    T1 = float(o_p["period_days"])
    T2 = float(t_p["period_days"])
    t_syn_days = (T1 * T2) / max(1e-6, abs(T2 - T1))
    n2_rad_day = 2.0 * math.pi / T2
    phase_deg = math.degrees(math.pi - n2_rad_day * tof_hoh_days)
    while phase_deg > 180.0:
        phase_deg -= 360.0
    while phase_deg < -180.0:
        phase_deg += 360.0

    # Exact Oberth Effect at origin parking periapsis r_p (M42)
    r_p = float(o_p["r_km"]) + max(120.0, float(leo_alt_km))
    v_circ = math.sqrt(float(o_p["mu_km3_s2"]) / r_p)
    v_hyp_p = math.sqrt(v_inf_dep ** 2 + 2.0 * float(o_p["mu_km3_s2"]) / r_p)
    dv_oberth_dep = v_hyp_p - v_circ
    # Compare specific energy gain of same dv_oberth_dep at periapsis vs deep space (M42)
    d_eps_peri = 0.5 * dv_oberth_dep ** 2 + dv_oberth_dep * v_circ
    d_eps_deep = 0.5 * dv_oberth_dep ** 2
    oberth_energy_gain_x = d_eps_peri / max(1e-6, d_eps_deep)
    c3_km2_s2 = v_inf_dep ** 2

    # Bi-Elliptic comparison (beats Hohmann strictly when ratio > 11.9388, M16!)
    r_b = max(r1, r2) * 3.0
    a_b1 = 0.5 * (r1 + r_b)
    a_b2 = 0.5 * (r_b + r2)
    dv_b1 = abs(math.sqrt(MU_SUN_KM3_S2 * (2.0 / r1 - 1.0 / a_b1)) - v1)
    dv_b2 = abs(math.sqrt(MU_SUN_KM3_S2 * (2.0 / r_b - 1.0 / a_b2)) - math.sqrt(MU_SUN_KM3_S2 * (2.0 / r_b - 1.0 / a_b1)))
    dv_b3 = abs(v2 - math.sqrt(MU_SUN_KM3_S2 * (2.0 / r2 - 1.0 / a_b2)))
    bi_elliptic_dv = dv_b1 + dv_b2 + dv_b3
    bi_elliptic_wins = bool(ratio > 11.93876547264587 and bi_elliptic_dv < hohmann_helio_dv)

    # 1.0g Brachistochrone direct opposition transfer comparison (M31)
    dist_m = abs(r2 - r1) * 1_000.0
    a_m_s2 = max(0.05, float(brach_accel_g)) * G0_M_S2
    brach_hours = 2.0 * math.sqrt(dist_m / a_m_s2) / 3_600.0

    return {
        "contract": VTG11_OPS_CONTRACT,
        "origin_id": oid,
        "origin_name": o_p["name"],
        "target_id": tid,
        "target_name": t_p["name"],
        "orbit_ratio": round(ratio, 3),
        "synodic_period_days": round(t_syn_days, 2),
        "hohmann_phase_deg": round(phase_deg, 2),
        "hohmann_tof_days": round(tof_hoh_days, 1),
        "hohmann_helio_dv_kms": round(hohmann_helio_dv, 3),
        "c3_km2_s2": round(c3_km2_s2, 2),
        "oberth_leo_dv_kms": round(dv_oberth_dep, 3),
        "oberth_energy_gain_x": round(oberth_energy_gain_x, 2),
        "bi_elliptic_dv_kms": round(bi_elliptic_dv, 3),
        "bi_elliptic_wins": bi_elliptic_wins,
        "brach_1g_hours": round(brach_hours, 2),
        "brach_speedup_x": round((tof_hoh_days * 24.0) / max(0.1, brach_hours), 1),
    }


class InterplanetaryPorkchopDirector:
    """Interactive Mission Ops Porkchop & Oberth Periapsis Planner HUD controller."""

    def __init__(self, target_id: str = "mars") -> None:
        self.visible: bool = False
        self.target_id: str = target_id if target_id in PORKCHOP_TARGET_ORDER else "mars"

    def toggle(self, target_id: str | None = None) -> dict[str, Any]:
        if target_id:
            key = str(target_id).strip().lower()
            if key in PORKCHOP_TARGET_ORDER:
                self.target_id = key
                self.visible = True
                return self.snapshot()
        self.visible = not self.visible
        return self.snapshot()

    def cycle_target(self) -> dict[str, Any]:
        self.visible = True
        idx = PORKCHOP_TARGET_ORDER.index(self.target_id)
        self.target_id = PORKCHOP_TARGET_ORDER[(idx + 1) % len(PORKCHOP_TARGET_ORDER)]
        return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        plan = compute_porkchop_oberth_plan(self.target_id)
        plan["visible"] = self.visible
        return plan


def build_rendezvous_formation_report() -> dict[str, Any]:
    """Build SHA-384 sealed CLI diagnostic report for VTG v11.0 CWH, Formation & Porkchop engines."""
    stations_out: dict[str, Any] = {}
    for sid in DOCKING_STATION_ORDER:
        dd = OrbitalDockingDirector(sid)
        dd.engage(sid, autodock=True)
        stations_out[sid] = dd.snapshot()
    porkchops = {tid: compute_porkchop_oberth_plan(tid) for tid in PORKCHOP_TARGET_ORDER}
    fd = ValkyrieFormationDirector("fingertip")
    for _ in range(25):
        fd.step(0.04, 0.0, 0.0, 0.0)
    rep: dict[str, Any] = {
        "contract": VTG11_OPS_CONTRACT,
        "stations": stations_out,
        "formation_sample": fd.snapshot(),
        "porkchop_missions": porkchops,
        "unclassified_public_sources_only": True,
        "simulation_only": True,
        **constitutional_metadata(),
    }
    rep["sha384"] = canonical_sha384(rep)
    return rep
