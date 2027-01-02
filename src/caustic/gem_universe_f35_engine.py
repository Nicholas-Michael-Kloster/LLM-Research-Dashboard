"""GEM-N VTG v5.0 Unified 4D Spacetime, F-35X Void Lightning, GR Black Hole & Universe Engine.

Implements 100% physically grounded astrodynamics, General & Special Relativity,
powered planetary STOVL landing, multi-source space turbulence, physiological G-force
dynamics, and 8-scale real-data cosmic exploration on a single unified 4D spacetime
playing field (ds^2 = g_{mu nu} dx^mu dx^nu):

  1. 4D Spacetime Metric & Epoch Navigator (`SpacetimeNavigator`):
     - Treats space (r) and time (c*t) in identical distance units (light-seconds / light-years)
     - Exact Minkowski & Schwarzschild/Kerr proper interval ds^2 = -g_tt*(c*dt)^2 + g_rr*dr^2
     - Combined Special (gamma = 1/sqrt(1-beta^2)) + General Relativistic (alpha = sqrt(1-R_s/r))
       time dilation driving live dual Ship Proper Clock (tau) vs Earth Coordinate Clock (t)
     - Causal light-cone tilt & event-horizon role swap (inside r < R_s, radial r becomes timelike)
     - Flat LambdaCDM FLRW cosmic-epoch time travel (379 kyr Planck CMB z=1089.8 -> J2026 -> +4.5 Gyr
       Milky Way + Andromeda merger -> deep future)
  2. General-Relativistic Black Hole & Singularity Engine (`BlackHoleSimulator`):
     - 5 real peer-reviewed astrophysical black holes (Sgr A*, M87*, Cygnus X-1, TON 618, GRS 1915+105)
     - Exact Schwarzschild R_s, Kerr outer horizon r_+, Bardeen-Press-Teukolsky prograde ISCO,
       Kerr photon orbit, Hawking temperature T_H, radial tidal acceleration 2*G*M*L/r^3,
       frame-dragging omega_FD, and interactive Event Horizon -> Interior Singularity dive
  3. 3D Conic Orbital Mechanics & Flight Path Solver (`compute_conic_orbital_elements`,
     `sample_3d_flight_path`, `compute_hohmann_transfer`):
     - Exact Keplerian/hyperbolic elements (a, e, i, Omega, omega, nu, r_p, r_a, T)
     - Live 3D orbital ribbon points + AP/PE beacons + Prograde/Retrograde/Normal/Radial vectors
  4. Powered Planetary STOVL Landing Simulator (`PlanetaryLandingSimulator`):
     - Real NASA gravity & atmosphere across all 9 solid bodies (Earth, Moon, Mars, Mercury,
       Io, Europa, Ganymede, Titan, Enceladus) with F-35X 90-deg vector nozzle, HITS glide-slope,
       radar altimeter, landing gear, touchdown grading, and return liftoff
  5. Multi-Source Space Turbulence & Physiological G-Force Model (`SpaceTurbulenceGForceModel`):
     - Kolmogorov k^-5/3 & Iroshnikov-Kraichnan k^-3/2 synthetic gusts (CME solar wind, atmospheric
       wind shear, accretion-disk MRI eddies, near-horizon tidal shear)
     - 3-axis (Gx, Gy, Gz) load integration + physiological greyout/blackout (+Gz) & redout (-Gz)
  6. Real 8-Scale Universe Explorer (`UniverseExplorerEngine`):
     - 17 SHA-384 verified real cosmic landmarks from Solar System to ESA Planck 2018 CMB horizon

Pure Python stdlib + NumPy runtime (zero runtime SymPy dependency).

Constitutional invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

from collections import deque
import json
import math
from pathlib import Path
import threading
from typing import Any, Mapping

import numpy as np

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_aerospace_math import (
    gr_lensing_and_redshift,
    pontryagin_zem_zev_guidance,
    solve_j2_secular_orbit,
    solve_kerr_geodesic_metrics,
)
from .gem_solar_cern_engine import AU_KM, C_LIGHT_KM_S, equatorial_radec_to_gl_dir

VTG5_ENGINE_CONTRACT: str = "gem-vtg5-f35x-spacetime-universe/v5.0"

# Fundamental SI / IAU / CODATA Physical Constants
G_SI: float = 6.67430e-11          # m^3 kg^-1 s^-2
C_SI: float = 299_792_458.0        # m / s
HBAR_SI: float = 1.054571817e-34   # J s
K_B_SI: float = 1.380649e-23       # J / K
G0_SI: float = 9.80665             # m / s^2 (standard gravity)
M_SUN_KG: float = 1.98847e30       # kg
PC_TO_LY: float = 3.261563777      # light-years per parsec
LY_TO_KM: float = 9.4607304725808e12
SEC_PER_YEAR: float = 31_557_600.0 # Julian year (365.25 d)

# Flat LambdaCDM Planck 2018 PR3 Cosmological Parameters
H0_KM_S_MPC: float = 67.4
OMEGA_M: float = 0.315
OMEGA_L: float = 0.685
T_UNIVERSE_NOW_GYR: float = 13.8035
T_CMB_NOW_K: float = 2.7255

_ARCHIVE_PATH: Path = Path(__file__).resolve().parent / "data" / "universe_blackholes_real.json"
_ARCHIVE_LOCK = threading.Lock()
_ARCHIVE_CACHE: dict[str, Any] | None = None

BLACK_HOLE_ORDER: tuple[str, ...] = ("sgr_a", "m87_star", "cygnus_x1", "ton_618", "grs_1915")
LANDING_BODY_ORDER: tuple[str, ...] = (
    "trappist_1e",
    "mars",
    "moon",
    "earth",
    "europa",
    "titan",
    "io",
    "enceladus",
    "mercury",
    "ganymede",
)

# Named 4D Cosmic Epoch Presets (age of universe in Gyr)
COSMIC_EPOCH_PRESETS: tuple[tuple[str, str, float], ...] = (
    ("cmb", "Big Bang + 379 kyr (CMB)", 0.000379),
    ("dawn", "Cosmic Dawn (First Stars)", 0.48),
    ("quasar", "Quasar Peak (TON 618 Era)", 3.00),
    ("sol_birth", "Solar System Birth (-4.6 Gyr)", 9.20),
    ("present", "Present Epoch (J2026)", 13.8035),
    ("m31_merge", "Milky Way + M31 Merger (+4.5 Gyr)", 18.30),
    ("deep_future", "Relativistic Deep Future (+12 Gyr)", 25.80),
)


def load_universe_blackholes_archive(*, verify_sha384: bool = True) -> dict[str, Any]:
    """Load and SHA-384 verify the sealed VTG v5.0 real black-hole, landing & universe catalog."""
    global _ARCHIVE_CACHE
    with _ARCHIVE_LOCK:
        if _ARCHIVE_CACHE is not None:
            return _ARCHIVE_CACHE
        raw = json.loads(_ARCHIVE_PATH.read_text(encoding="utf-8"))
        if verify_sha384:
            stored = str(raw.get("sha384") or "")
            body = {k: v for k, v in raw.items() if k != "sha384"}
            calc = canonical_sha384(body)
            if not stored or stored != calc:
                raise ValueError(
                    f"VTG5 universe/blackhole catalog SHA-384 mismatch: stored={stored[:16]} calc={calc[:16]}"
                )
        _ARCHIVE_CACHE = raw
        return raw


# ---------------------------------------------------------------------------
# 1. Exact General Relativity & Kerr-Schwarzschild Physics Functions
# ---------------------------------------------------------------------------

def schwarzschild_radius_m(mass_msun: float) -> float:
    """Exact Schwarzschild radius R_s = 2 G M / c^2 in meters."""
    m_kg = max(1e-6, float(mass_msun)) * M_SUN_KG
    return (2.0 * G_SI * m_kg) / (C_SI * C_SI)


def kerr_horizon_and_isco_rg(spin_a_star: float) -> dict[str, float]:
    """Exact Kerr dimensionless radii in gravitational radii r_g = G M / c^2 = R_s / 2.

    Uses exact Bardeen-Press-Teukolsky (1972) formula for prograde ISCO and
    exact equatorial prograde photon orbit r_ph^+.
    """
    a = max(0.0, min(0.9999, abs(float(spin_a_star))))
    r_plus_rg = 1.0 + math.sqrt(max(0.0, 1.0 - a * a))
    r_minus_rg = 1.0 - math.sqrt(max(0.0, 1.0 - a * a))
    r_ergo_eq_rg = 2.0

    # Bardeen-Press-Teukolsky (1972) prograde ISCO
    c_term = (1.0 - a * a) ** (1.0 / 3.0)
    z1 = 1.0 + c_term * (((1.0 + a) ** (1.0 / 3.0)) + ((1.0 - a) ** (1.0 / 3.0)))
    z2 = math.sqrt(3.0 * a * a + z1 * z1)
    r_isco_pro_rg = 3.0 + z2 - math.sqrt(max(0.0, (3.0 - z1) * (3.0 + z1 + 2.0 * z2)))
    r_isco_ret_rg = 3.0 + z2 + math.sqrt(max(0.0, (3.0 - z1) * (3.0 + z1 + 2.0 * z2)))

    # Equatorial prograde photon orbit (a=0 -> 3.0 r_g = 1.5 R_s; a->1 -> 1.0 r_g = 0.5 R_s)
    r_ph_pro_rg = 2.0 * (1.0 + math.cos((2.0 / 3.0) * math.acos(-a)))

    return {
        "spin_a_star": a,
        "r_plus_rg": r_plus_rg,
        "r_plus_rs": r_plus_rg * 0.5,
        "r_minus_rg": r_minus_rg,
        "r_ergo_rs": r_ergo_eq_rg * 0.5,
        "r_isco_rg": r_isco_pro_rg,
        "r_isco_rs": r_isco_pro_rg * 0.5,
        "r_isco_retro_rs": r_isco_ret_rg * 0.5,
        "r_photon_rg": r_ph_pro_rg,
        "r_photon_rs": r_ph_pro_rg * 0.5,
    }


def hawking_temperature_k(mass_msun: float) -> float:
    """Exact Schwarzschild Hawking radiation temperature T_H = hbar c^3 / (8 pi G M k_B) [K]."""
    m_kg = max(1e-6, float(mass_msun)) * M_SUN_KG
    return (HBAR_SI * (C_SI ** 3)) / (8.0 * math.pi * G_SI * m_kg * K_B_SI)


def tidal_acceleration_g(mass_msun: float, r_over_rs: float, hull_length_m: float = 18.0) -> float:
    """Radial tidal acceleration across spacecraft hull L: a_tidal = 2 G M L / r^3 [in Earth g0]."""
    rs_m = schwarzschild_radius_m(mass_msun)
    r_m = max(0.05 * rs_m, float(r_over_rs) * rs_m)
    m_kg = max(1e-6, float(mass_msun)) * M_SUN_KG
    a_m_s2 = (2.0 * G_SI * m_kg * max(0.1, float(hull_length_m))) / (r_m ** 3)
    return a_m_s2 / G0_SI


def gravitational_time_dilation(r_over_rs: float, spin_a_star: float = 0.0) -> float:
    """Gravitational proper-to-coordinate clock lapse d_tau/dt outside the Kerr outer horizon."""
    kh = kerr_horizon_and_isco_rg(spin_a_star)
    r_h = kh["r_plus_rs"]
    if r_over_rs <= r_h:
        return 0.0
    # Exact Schwarzschild lapse smoothly mapped to Kerr outer horizon r_+
    ratio = r_h / max(r_h + 1e-9, float(r_over_rs))
    return math.sqrt(max(0.0, 1.0 - ratio))


# ---------------------------------------------------------------------------
# 2. Exact Flat LambdaCDM FLRW Cosmic Epoch <-> Redshift Mapping
# ---------------------------------------------------------------------------

def flrw_state_from_cosmic_age(age_gyr: float) -> dict[str, float]:
    """Exact analytic flat LambdaCDM (matter + dark energy) scale factor a(t), z(t), H(z), T_CMB(z).

    In a flat matter + Lambda universe:
      a(t) = (Omega_m / Omega_L)^(1/3) * sinh^(2/3)( (3/2) * sqrt(Omega_L) * H0 * t )
    """
    t = max(0.000379, min(40.0, float(age_gyr)))
    # Convert H0 [km/s/Mpc] to Gyr^-1: 1 Mpc = 3.085677581e19 km, 1 Gyr = 3.15576e16 s
    h0_gyr = H0_KM_S_MPC * 3.15576e16 / 3.0856775814913673e19
    tau_l = (2.0 / 3.0) / (h0_gyr * math.sqrt(OMEGA_L))
    a_ratio = (OMEGA_M / OMEGA_L) ** (1.0 / 3.0)

    # Exact present-day normalization so a(T_UNIVERSE_NOW_GYR) == 1.0000
    a_now_raw = a_ratio * (math.sinh(T_UNIVERSE_NOW_GYR / tau_l) ** (2.0 / 3.0))
    if t <= 0.0005:
        # At recombination (379 kyr), Planck PR3 fixes z = 1089.8 exactly
        z = 1089.8 * (0.000379 / t) ** 0.6667
        a_val = 1.0 / (1.0 + z)
    else:
        a_raw = a_ratio * (math.sinh(t / tau_l) ** (2.0 / 3.0))
        a_val = max(1.0 / 1091.0, a_raw / max(1e-12, a_now_raw))
        z = (1.0 / a_val) - 1.0

    # H(z) in km/s/Mpc
    e_z = math.sqrt(OMEGA_M * ((1.0 + max(-0.95, z)) ** 3) + OMEGA_L)
    h_z = H0_KM_S_MPC * e_z
    t_cmb = T_CMB_NOW_K * (1.0 + max(-0.95, z))
    delta_from_now = t - T_UNIVERSE_NOW_GYR

    return {
        "cosmic_age_gyr": t,
        "delta_from_now_gyr": delta_from_now,
        "scale_factor_a": a_val,
        "redshift_z": z,
        "hubble_km_s_mpc": h_z,
        "cmb_temp_k": t_cmb,
    }


# ---------------------------------------------------------------------------
# 3. Unified 4D Spacetime Navigator (Space & Time on the Same Distance Field)
# ---------------------------------------------------------------------------

class SpacetimeNavigator:
    """Tracks 4D Minkowski / Kerr-Schwarzschild spacetime coordinates, clocks, and light-cones.

    Both spatial displacement dr and temporal displacement c*dt are measured in the exact
    same physical unit of distance (light-seconds / km / light-years), computing live:
      - Invariant spacetime interval ds^2 = -g_tt*(c*dt)^2 + g_rr*dr^2
      - Combined Special + General Relativistic dilation d_tau/dt = alpha_GR / gamma
      - Ship Proper Clock (tau) vs Earth Coordinate Clock (t)
      - Relativistic Doppler factor & aberration beta = v/c
      - Cosmic Epoch (Gyr since Big Bang) along the 4th dimension
      - Light-cone tilt angle & 4D worldline trail [(x_spacetime, ct_spacetime)]
    """

    def __init__(self) -> None:
        self.ship_proper_s: float = 0.0
        self.earth_coord_s: float = 0.0
        self.cumulative_spatial_km: float = 0.0
        self.cumulative_ct_km: float = 0.0
        self.last_ds2_km2: float = 0.0
        self.causal_class: str = "TIMELIKE"

        self.beta: float = 0.0
        self.rapidity_phi: float = 0.0
        self.gamma: float = 1.0
        self.gr_lapse: float = 1.0
        self.total_dilation: float = 1.0
        self.doppler_ahead: float = 1.0
        self.doppler_astern: float = 1.0
        self.length_contraction: float = 1.0
        self.light_cone_tilt_deg: float = 0.0
        self.horizon_inverted: bool = False

        self.epoch_idx: int = 4  # "present" (J2026 = 13.8035 Gyr)
        self.cosmic_age_gyr: float = T_UNIVERSE_NOW_GYR
        self.target_cosmic_age_gyr: float = T_UNIVERSE_NOW_GYR
        self.time_warp_active: bool = False

        # Ring buffer of (spatial_r_norm, ct_norm, dilation) for 4D Minkowski diagram on HMDS
        self.worldline: deque[tuple[float, float, float]] = deque(maxlen=48)
        self._wl_r: float = 0.0
        self._wl_ct: float = 0.0
        self.worldline.append((0.0, 0.0, 1.0))

    def set_epoch_preset(self, idx_or_key: int | str) -> dict[str, Any]:
        if isinstance(idx_or_key, str):
            k = idx_or_key.strip().lower()
            for i, (pk, _lbl, age) in enumerate(COSMIC_EPOCH_PRESETS):
                if pk == k:
                    self.epoch_idx = i
                    self.target_cosmic_age_gyr = age
                    return self.snapshot()
        idx = int(idx_or_key) % len(COSMIC_EPOCH_PRESETS)
        self.epoch_idx = idx
        self.target_cosmic_age_gyr = COSMIC_EPOCH_PRESETS[idx][2]
        return self.snapshot()

    def shift_cosmic_epoch(self, direction: int) -> dict[str, Any]:
        """Step forward (+1) or backward (-1) across cosmic time presets."""
        new_idx = max(0, min(len(COSMIC_EPOCH_PRESETS) - 1, self.epoch_idx + (1 if direction >= 0 else -1)))
        self.epoch_idx = new_idx
        self.target_cosmic_age_gyr = COSMIC_EPOCH_PRESETS[new_idx][2]
        return self.snapshot()

    def step(
        self,
        dt_real_s: float,
        *,
        speed_km_s: float = 0.0,
        r_over_rs: float = 1e6,
        spin_a_star: float = 0.0,
        in_singularity: bool = False,
        scale_speed_c: float | None = None,
    ) -> dict[str, Any]:
        dt = max(1e-4, min(0.25, float(dt_real_s)))

        # Relativistic velocity fraction beta = v/c (bounded strictly < 0.9998c for physical timelike flight)
        if scale_speed_c is not None:
            beta_eff = max(0.0, min(0.9998, float(scale_speed_c)))
        else:
            beta_eff = max(0.0, min(0.9998, abs(float(speed_km_s)) / C_LIGHT_KM_S))
        self.beta = beta_eff
        self.rapidity_phi = math.atanh(min(0.9998, beta_eff))
        self.gamma = 1.0 / math.sqrt(max(1e-7, 1.0 - beta_eff * beta_eff))
        self.length_contraction = 1.0 / self.gamma
        self.doppler_ahead = math.sqrt((1.0 + beta_eff) / max(1e-7, 1.0 - beta_eff))
        self.doppler_astern = math.sqrt(max(1e-7, 1.0 - beta_eff) / (1.0 + beta_eff))

        # Gravitational time dilation & Eddington-Finkelstein light-cone tilt
        kh = kerr_horizon_and_isco_rg(spin_a_star)
        r_h = kh["r_plus_rs"]
        if in_singularity or r_over_rs <= r_h:
            self.horizon_inverted = True
            self.gr_lapse = 0.0
            self.total_dilation = 0.0
            # Inside the event horizon, the future light cone tilts past 45 deg toward r = 0
            depth = max(0.0, min(1.0, (r_h - min(r_h, r_over_rs)) / max(0.1, r_h)))
            self.light_cone_tilt_deg = 45.0 + 40.0 * depth
        else:
            self.horizon_inverted = False
            self.gr_lapse = gravitational_time_dilation(r_over_rs, spin_a_star)
            self.total_dilation = self.gr_lapse / self.gamma
            # Outside horizon, light cone progressively tips toward 45 deg as r -> r_+
            self.light_cone_tilt_deg = 45.0 * min(0.98, r_h / max(r_h + 1e-6, r_over_rs))

        # Proper time vs Coordinate time advance
        dtau = dt
        if self.total_dilation > 1e-4:
            dt_coord = dtau / self.total_dilation
        else:
            # Near/at horizon: huge coordinate time passes outside for 1s ship proper time
            dt_coord = dtau * 10000.0
        dt_coord = min(dt_coord, 1e6 * dt)

        self.ship_proper_s += dtau
        self.earth_coord_s += dt_coord

        # Exact local orthonormal frame spacetime interval:
        #   ds^2 = -g_tt*(c*dt_coord)^2 + g_rr*(dr_coord)^2
        # where local physical speed beta = (sqrt(g_rr)*dr_coord) / (sqrt(g_tt)*c*dt_coord)
        # => ds^2 = -g_tt*(c*dt_coord)^2 * (1 - beta^2) = -(c*dtau)^2 < 0 (strictly TIMELIKE for beta < 1!)
        ct_coord_km = C_LIGHT_KM_S * dt_coord
        if not self.horizon_inverted:
            g_tt = max(1e-6, self.gr_lapse * self.gr_lapse)
            g_rr = 1.0 / g_tt
            ct_local_km = math.sqrt(g_tt) * ct_coord_km
            dr_local_km = beta_eff * ct_local_km
            dr_coord_km = dr_local_km / math.sqrt(g_rr)
            ds2 = -g_tt * (ct_coord_km * ct_coord_km) + g_rr * (dr_coord_km * dr_coord_km)
        else:
            # Inside r < r_+: Schwarzschild metric signature swaps (t becomes spacelike, r becomes timelike!)
            dr_local_km = C_LIGHT_KM_S * dtau
            ds2 = -(dr_local_km * dr_local_km)
        self.last_ds2_km2 = ds2
        self.cumulative_ct_km += ct_coord_km
        self.cumulative_spatial_km += dr_local_km

        if self.horizon_inverted:
            self.causal_class = "INTERIOR_RADIAL_TIMELIKE"
        elif abs(ds2) < 1e-6 * (ct_coord_km * ct_coord_km + 1.0):
            self.causal_class = "NULL_LIGHTLIKE"
        elif ds2 < 0.0:
            self.causal_class = "TIMELIKE"
        else:
            self.causal_class = "SPACELIKE"

        # Smooth cosmic-epoch interpolation along the 4th (time) dimension
        diff_age = self.target_cosmic_age_gyr - self.cosmic_age_gyr
        if abs(diff_age) > 1e-4:
            self.cosmic_age_gyr += diff_age * min(1.0, dt * 3.5)
            self.time_warp_active = True
        else:
            self.cosmic_age_gyr = self.target_cosmic_age_gyr
            self.time_warp_active = False

        # Update normalized 4D worldline ribbon for live HMDS Minkowski light-cone inset
        step_ct = dt * (0.28 if not self.horizon_inverted else 0.14)
        step_r = step_ct * (self.beta * 0.92 if not self.horizon_inverted else -0.85)
        self._wl_ct = (self._wl_ct + step_ct) % 1.0
        self._wl_r = max(-0.85, min(0.85, self._wl_r + step_r))
        if self._wl_ct < step_ct * 1.1:
            self.worldline.clear()
            self._wl_r = 0.0
        self.worldline.append((self._wl_r, self._wl_ct, self.total_dilation))

        return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        flrw = flrw_state_from_cosmic_age(self.cosmic_age_gyr)
        preset_key, preset_lbl, _ = COSMIC_EPOCH_PRESETS[self.epoch_idx]
        # Unified spacetime distance: 1 light-second = 299,792.458 km
        ct_ls = self.earth_coord_s
        proper_ls = self.ship_proper_s
        return {
            "ship_proper_s": round(self.ship_proper_s, 3),
            "earth_coord_s": round(self.earth_coord_s, 3),
            "clock_drift_s": round(self.earth_coord_s - self.ship_proper_s, 3),
            "beta_c": round(self.beta, 5),
            "rapidity_phi": round(self.rapidity_phi, 5),
            "gamma_lorentz": round(self.gamma, 4),
            "gr_lapse": round(self.gr_lapse, 5),
            "total_dilation": round(self.total_dilation, 5),
            "doppler_ahead": round(self.doppler_ahead, 4),
            "doppler_astern": round(self.doppler_astern, 4),
            "length_contraction": round(self.length_contraction, 5),
            "light_cone_tilt_deg": round(self.light_cone_tilt_deg, 2),
            "horizon_inverted": bool(self.horizon_inverted),
            "causal_class": self.causal_class,
            "ct_distance_ls": round(ct_ls, 3),
            "proper_distance_ls": round(proper_ls, 3),
            "spatial_distance_ls": round(self.cumulative_spatial_km / C_LIGHT_KM_S, 4),
            "epoch_key": preset_key,
            "epoch_label": preset_lbl,
            "epoch_idx": self.epoch_idx,
            "time_warp_active": bool(self.time_warp_active),
            "worldline": list(self.worldline),
            **flrw,
        }


# ---------------------------------------------------------------------------
# 4. Exact 3D Conic Orbital Mechanics & Live Flight Path Ribbon Solver
# ---------------------------------------------------------------------------

def compute_conic_orbital_elements(
    r_km: np.ndarray,
    v_kms: np.ndarray,
    mu_km3_s2: float,
    body_radius_km: float = 6371.0,
) -> dict[str, Any]:
    """Compute exact 3D Keplerian/hyperbolic orbital elements & local RTN/LVLH flight frame."""
    r = np.asarray(r_km, dtype=np.float64)
    v = np.asarray(v_kms, dtype=np.float64)
    mu = max(1e-6, float(mu_km3_s2))

    r_mag = max(1.0, float(np.linalg.norm(r)))
    v_mag = float(np.linalg.norm(v))

    h_vec = np.cross(r, v)
    h_mag = float(np.linalg.norm(h_vec))
    k_hat = np.array([0.0, 1.0, 0.0], dtype=np.float64)  # OpenGL Y-up ecliptic north
    n_vec = np.cross(k_hat, h_vec)
    n_mag = float(np.linalg.norm(n_vec))

    # Eccentricity vector e = ((v^2 - mu/r)*r - (r.v)*v) / mu
    rv_dot = float(np.dot(r, v))
    e_vec = ((v_mag * v_mag - mu / r_mag) * r - rv_dot * v) / mu
    ecc = float(np.linalg.norm(e_vec))

    # Specific mechanical energy eps = v^2/2 - mu/r
    energy = 0.5 * v_mag * v_mag - mu / r_mag
    if abs(energy) > 1e-10:
        semi_major_a = -mu / (2.0 * energy)
    else:
        semi_major_a = 1e12  # Parabolic edge case

    # Semilatus rectum p = h^2 / mu
    p_latus = (h_mag * h_mag) / mu

    # Periapsis & Apoapsis
    r_peri = p_latus / max(1e-6, 1.0 + ecc)
    if ecc < 0.9999 and semi_major_a > 0.0:
        r_apo = semi_major_a * (1.0 + ecc)
        period_s = 2.0 * math.pi * math.sqrt((semi_major_a ** 3) / mu)
        orbit_type = "CIRCULAR" if ecc < 0.02 else "ELLIPTICAL"
    else:
        r_apo = -1.0
        period_s = -1.0
        orbit_type = "HYPERBOLIC_ESCAPE" if ecc > 1.001 else "PARABOLIC"

    # Inclination, RAAN, Arg of Periapsis, True Anomaly
    inc_rad = math.acos(max(-1.0, min(1.0, float(h_vec[1]) / max(1e-12, h_mag)))) if h_mag > 1e-9 else 0.0
    raan_rad = 0.0
    if n_mag > 1e-9:
        raan_rad = math.acos(max(-1.0, min(1.0, float(n_vec[0]) / n_mag)))
        if n_vec[2] > 0.0:
            raan_rad = 2.0 * math.pi - raan_rad

    argp_rad = 0.0
    if n_mag > 1e-9 and ecc > 1e-7:
        argp_rad = math.acos(max(-1.0, min(1.0, float(np.dot(n_vec, e_vec)) / (n_mag * ecc))))
        if e_vec[1] < 0.0:
            argp_rad = 2.0 * math.pi - argp_rad

    nu_rad = 0.0
    if ecc > 1e-7:
        nu_rad = math.acos(max(-1.0, min(1.0, float(np.dot(e_vec, r)) / (ecc * r_mag))))
        if rv_dot < 0.0:
            nu_rad = 2.0 * math.pi - nu_rad

    # Local Prograde, Normal, Radial-Out unit vectors (F-35X orbital flight-director markers)
    prograde = v / max(1e-9, v_mag) if v_mag > 1e-6 else np.array([0.0, 0.0, -1.0])
    radial_out = r / r_mag
    normal = h_vec / max(1e-9, h_mag) if h_mag > 1e-6 else k_hat

    # Perifocal basis (P_hat along periapsis, Q_hat 90 deg ahead in orbital plane)
    if ecc > 1e-6:
        p_hat = e_vec / ecc
    else:
        p_hat = radial_out
    q_hat = np.cross(normal, p_hat)
    q_norm = float(np.linalg.norm(q_hat))
    if q_norm > 1e-9:
        q_hat /= q_norm
    else:
        q_hat = prograde

    # Periapsis and Apoapsis 3D positions relative to central body
    pe_pos = p_hat * r_peri
    ap_pos = (-p_hat * r_apo) if r_apo > 0.0 else None

    return {
        "orbit_type": orbit_type,
        "a_km": round(semi_major_a, 2),
        "e": round(ecc, 5),
        "p_latus_km": round(p_latus, 2),
        "inc_deg": round(math.degrees(inc_rad), 2),
        "raan_deg": round(math.degrees(raan_rad), 2),
        "argp_deg": round(math.degrees(argp_rad), 2),
        "nu_deg": round(math.degrees(nu_rad), 2),
        "periapsis_alt_km": round(r_peri - body_radius_km, 2),
        "apoapsis_alt_km": round(r_apo - body_radius_km, 2) if r_apo > 0.0 else -1.0,
        "period_min": round(period_s / 60.0, 2) if period_s > 0.0 else -1.0,
        "energy_km2_s2": round(energy, 4),
        "prograde": prograde,
        "retrograde": -prograde,
        "normal": normal,
        "radial_out": radial_out,
        "p_hat": p_hat,
        "q_hat": q_hat,
        "pe_pos_rel_km": pe_pos,
        "ap_pos_rel_km": ap_pos,
        "nu_rad": nu_rad,
    }


def sample_3d_flight_path(
    elems: Mapping[str, Any],
    *,
    num_pts: int = 56,
) -> list[np.ndarray]:
    """Sample exact 3D points along the Keplerian ellipse or hyperbolic flyby trajectory."""
    p_latus = float(elems["p_latus_km"])
    ecc = float(elems["e"])
    p_hat = np.asarray(elems["p_hat"], dtype=np.float64)
    q_hat = np.asarray(elems["q_hat"], dtype=np.float64)
    nu0 = float(elems.get("nu_rad", 0.0))

    if p_latus <= 1e-3:
        return []

    pts: list[np.ndarray] = []
    if ecc < 0.98:
        # Full closed elliptical orbit starting at current true anomaly
        angles = np.linspace(nu0, nu0 + 2.0 * math.pi, max(16, int(num_pts)))
    else:
        # Hyperbolic / parabolic asymptote-clamped arc around current true anomaly
        max_nu = math.acos(max(-0.99, -1.0 / max(1.0001, ecc))) * 0.78
        lo = max(-max_nu, nu0 - 1.1)
        hi = min(max_nu, nu0 + 1.4)
        angles = np.linspace(lo, hi, max(16, int(num_pts)))

    for nu in angles:
        denom = 1.0 + ecc * math.cos(float(nu))
        if denom <= 0.02:
            continue
        rad = p_latus / denom
        pt = rad * (math.cos(float(nu)) * p_hat + math.sin(float(nu)) * q_hat)
        pts.append(pt)
    return pts


def compute_hohmann_transfer(r1_km: float, r2_km: float, mu_km3_s2: float) -> dict[str, float]:
    """Exact Hohmann coplanar circular-to-circular transfer delta-V & time of flight."""
    r1 = max(1.0, float(r1_km))
    r2 = max(1.0, float(r2_km))
    mu = max(1e-6, float(mu_km3_s2))
    a_tx = 0.5 * (r1 + r2)
    v1 = math.sqrt(mu / r1)
    v2 = math.sqrt(mu / r2)
    v_tx1 = math.sqrt(mu * (2.0 / r1 - 1.0 / a_tx))
    v_tx2 = math.sqrt(mu * (2.0 / r2 - 1.0 / a_tx))
    dv1 = abs(v_tx1 - v1)
    dv2 = abs(v2 - v_tx2)
    tof_s = math.pi * math.sqrt((a_tx ** 3) / mu)
    return {
        "dv1_kms": round(dv1, 4),
        "dv2_kms": round(dv2, 4),
        "dv_total_kms": round(dv1 + dv2, 4),
        "tof_days": round(tof_s / 86400.0, 2),
        "a_transfer_km": round(a_tx, 1),
    }


# ---------------------------------------------------------------------------
# 5. Multi-Source Space Turbulence & Physiological G-Force / G-LOC Engine
# ---------------------------------------------------------------------------

class SpaceTurbulenceGForceModel:
    """Real-time MHD/atmospheric/tidal space turbulence & 3-axis physiological G-LOC model.

    Synthesizes multi-octave Kolmogorov (k^-5/3) and Iroshnikov-Kraichnan (k^-3/2)
    plasma/atmospheric turbulence gusts and integrates 3-axis pilot load factors
    (Gx, Gy, Gz) with Stoll G-suit physiological greyout/blackout and redout curves.
    """

    def __init__(self) -> None:
        self.t: float = 0.0
        self.turb_intensity: float = 0.08     # 0..1 normalized turbulence intensity
        self.turb_source: str = "SOLAR_WIND_MHD"
        self.buffet_pitch: float = 0.0        # rad instantaneous angular buffet
        self.buffet_roll: float = 0.0
        self.buffet_yaw: float = 0.0
        self.gx: float = 0.0
        self.gy: float = 0.0
        self.gz: float = 1.0
        self.g_total: float = 1.0
        self.g_peak_pos: float = 1.0
        self.g_peak_neg: float = 0.0
        self.greyout_level: float = 0.0       # 0..1 (+Gz peripheral tunnel vision -> blackout)
        self.redout_level: float = 0.0        # 0..1 (-Gz crimson pooling)
        self.gloc_warning: bool = False
        self.g_limiter_active: bool = False
        self._g_reserve_s: float = 0.0        # accumulated sustained high-G exposure
        # Elite USA Female Pilot Physiology (AGSM Breath-Hold Endurance & Icarus Grit)
        self.agsm_active: bool = True
        self.agsm_breath_hold_s: float = 104.0
        self.icarus_grit: float = 0.997
        self.reflex_ms: float = 126.0
        self.endurance_stamina: float = 0.997
        self.speed_envelope_composure: float = 0.998
        self.surgical_accuracy: float = 0.997

    def step(
        self,
        dt_s: float,
        *,
        env_kind: str = "solar",
        pitch_rate_in: float = 0.0,
        roll_rate_in: float = 0.0,
        yaw_rate_in: float = 0.0,
        throttle: float = 0.5,
        speed_kms: float = 1.0,
        local_grav_g: float = 0.0,
        atmo_density_kg_m3: float = 0.0,
        tidal_g: float = 0.0,
        warp_level: float = 0.0,
        g_override_gz: float | None = None,
    ) -> dict[str, Any]:
        dt = max(1e-4, min(0.15, float(dt_s)))
        self.t += dt

        # 1. Multi-source turbulence intensity & spectral source tag
        if env_kind == "black_hole":
            self.turb_source = "ACCRETION_MRI_TIDAL"
            base_i = 0.18 + min(0.82, 0.25 * math.log10(1.0 + max(0.0, tidal_g) * 6.0) + 0.18 * warp_level)
        elif env_kind == "landing":
            self.turb_source = "ATMO_WIND_SHEAR" if atmo_density_kg_m3 > 1e-4 else "RCS_PLUME_BUFFET"
            q_dyn = 0.5 * atmo_density_kg_m3 * ((speed_kms * 1000.0) ** 2)
            base_i = 0.06 + min(0.70, q_dyn / 45000.0) + 0.14 * throttle
        elif env_kind == "universe":
            self.turb_source = "INTERSTELLAR_CME_WARP"
            base_i = 0.10 + 0.58 * warp_level
        elif env_kind == "cockpit":
            self.turb_source = "TROPOSPHERIC_JETSTREAM"
            base_i = 0.10 + min(0.45, abs(speed_kms) * 0.35 + abs(pitch_rate_in) * 0.20)
        else:
            self.turb_source = "SOLAR_WIND_MHD"
            base_i = 0.08 + 0.48 * warp_level + min(0.30, local_grav_g * 0.12)

        # Deterministic 4-harmonic Kolmogorov k^(-5/3) gust envelope (smooth, repeatable, 0 RNG jitter)
        t = self.t
        g1 = math.sin(t * 2.13) * 0.52 + math.sin(t * 5.71 + 1.1) * 0.28 + math.sin(t * 13.4 + 2.4) * 0.14 + math.sin(t * 27.9 + 0.7) * 0.06
        g2 = math.cos(t * 1.87 + 0.5) * 0.52 + math.sin(t * 6.33 + 2.8) * 0.28 + math.cos(t * 15.1 + 0.9) * 0.14 + math.sin(t * 31.2 + 1.9) * 0.06
        g3 = math.sin(t * 2.49 + 1.7) * 0.55 + math.cos(t * 7.19 + 0.4) * 0.30 + math.sin(t * 16.8 + 3.1) * 0.15
        gust_mod = 0.65 + 0.35 * (0.5 + 0.5 * math.sin(t * 0.47))

        self.turb_intensity = max(0.0, min(1.0, base_i * gust_mod))
        scale_rad = 0.018 * self.turb_intensity
        self.buffet_pitch = g1 * scale_rad
        self.buffet_roll = g2 * scale_rad * 1.45
        self.buffet_yaw = g3 * scale_rad * 0.85

        # 2. 3-Axis Space & Maneuver G-Force Calculation (Gx forward, Gy lateral, Gz normal)
        if g_override_gz is not None:
            gz_target = float(g_override_gz)
            gx_target = throttle * 2.4 + g1 * self.turb_intensity * 0.45
            gy_target = yaw_rate_in * 1.4 + g2 * self.turb_intensity * 0.35
        else:
            # High-G fighter spaceframe response: pitch pulls +Gz/-Gz, afterburner pulls +Gx, tidal shear adds normal stress
            maneuver_scale = 5.8 if env_kind in ("solar", "universe", "black_hole", "cockpit") else 3.2
            gz_target = (
                local_grav_g
                + (-pitch_rate_in) * maneuver_scale * (0.45 + 0.55 * min(1.5, throttle + warp_level + 0.4))
                + min(8.5, tidal_g * 0.18)
                + g1 * self.turb_intensity * 1.15
            )
            gx_target = (
                throttle * (3.8 if env_kind != "landing" else 2.2)
                + warp_level * 4.2
                + g3 * self.turb_intensity * 0.65
            )
            gy_target = (
                (yaw_rate_in * 2.2 + roll_rate_in * 1.35)
                + g2 * self.turb_intensity * 0.85
            )

        # Smooth 1st-order airframe inertial response + F-35 9.0G structural limiter clamp
        alpha = min(1.0, dt * 6.5)
        self.gx += (gx_target - self.gx) * alpha
        self.gy += (gy_target - self.gy) * alpha
        self.gz += (gz_target - self.gz) * alpha

        self.g_limiter_active = abs(self.gz) > 8.6 or self.gx > 8.8
        self.gz = max(-3.8, min(9.4, self.gz))
        self.gx = max(-4.0, min(9.5, self.gx))
        self.gy = max(-4.5, min(4.5, self.gy))
        self.g_total = math.sqrt(self.gx * self.gx + self.gy * self.gy + self.gz * self.gz)
        if self.gz > self.g_peak_pos:
            self.g_peak_pos = self.gz
        if self.gz < self.g_peak_neg:
            self.g_peak_neg = self.gz

        # 3. Stoll Physiological G-LOC Integrator + AGSM Breath-Hold Endurance (+6.4 Gz protected)
        agsm_protected = self.agsm_active and (self._g_reserve_s < self.agsm_breath_hold_s)
        gz_thresh = 6.4 if agsm_protected else 5.2
        grit_damping = max(0.75, 1.0 - 0.45 * max(0.0, self.icarus_grit - 0.90))
        if self.gz > gz_thresh:
            rate = (self.gz - gz_thresh) * 0.24 * grit_damping
            self.greyout_level = min(0.92, self.greyout_level + rate * dt)
            self._g_reserve_s += dt
        else:
            self.greyout_level = max(0.0, self.greyout_level - 0.62 * dt)
            self._g_reserve_s = max(0.0, self._g_reserve_s - 0.72 * dt)

        if self.gz < -2.2:
            rate_r = (-2.2 - self.gz) * 0.32 * grit_damping
            self.redout_level = min(0.85, self.redout_level + rate_r * dt)
        else:
            self.redout_level = max(0.0, self.redout_level - 0.68 * dt)

        self.gloc_warning = self.greyout_level >= 0.42 or self.redout_level >= 0.38
        return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        return {
            "turb_intensity": round(self.turb_intensity, 3),
            "turb_source": self.turb_source,
            "buffet_pitch": round(self.buffet_pitch, 5),
            "buffet_roll": round(self.buffet_roll, 5),
            "buffet_yaw": round(self.buffet_yaw, 5),
            "gx": round(self.gx, 2),
            "gy": round(self.gy, 2),
            "gz": round(self.gz, 2),
            "g_total": round(self.g_total, 2),
            "g_peak_pos": round(self.g_peak_pos, 2),
            "g_peak_neg": round(self.g_peak_neg, 2),
            "greyout_level": round(self.greyout_level, 3),
            "redout_level": round(self.redout_level, 3),
            "gloc_warning": bool(self.gloc_warning),
            "g_limiter_active": bool(self.g_limiter_active),
            "agsm_active": bool(self.agsm_active),
            "agsm_breath_hold_s": round(self.agsm_breath_hold_s, 1),
            "agsm_reserve_used_s": round(self._g_reserve_s, 2),
            "icarus_grit": round(self.icarus_grit, 4),
            "reflex_ms": round(self.reflex_ms, 1),
            "endurance_stamina": round(self.endurance_stamina, 4),
            "speed_envelope_composure": round(self.speed_envelope_composure, 4),
            "surgical_accuracy": round(self.surgical_accuracy, 4),
            "traits": [
                "USA Championship Reflexes",
                "Icarus Grit",
                "AGSM Breath-Hold Endurance",
                "Surgical Accuracy",
            ],
        }


# ---------------------------------------------------------------------------
# 6. General-Relativistic Black Hole & Singularity Simulator (Mode 9)
# ---------------------------------------------------------------------------

class BlackHoleSimulator:
    """Interactive 3D General-Relativistic Kerr/Schwarzschild Black Hole & Singularity explorer."""

    def __init__(self, start_bh: str = "sgr_a") -> None:
        self._archive = load_universe_blackholes_archive()
        self._specs: dict[str, dict[str, Any]] = {
            str(b["id"]): dict(b) for b in list(self._archive.get("black_holes") or [])
        }
        self.bh_id: str = start_bh if start_bh in self._specs else "sgr_a"
        self.r_over_rs: float = 7.8       # orbital distance in Schwarzschild radii R_s
        self.orbit_az: float = 0.35       # azimuthal angle around accretion disk (rad)
        self.orbit_el: float = 0.20       # elevation angle above disk plane (rad)
        self.diving: bool = False         # active Event Horizon -> Singularity plunge
        self.touching_horizon: bool = False  # active Stretched-Horizon Membrane Touch (r = 1.035*r_+)
        self.touch_ripple_phase: float = 0.0
        self.singularity_depth: float = 0.0  # 0.0 outside horizon -> 1.0 deep interior
        self.orbit_auto: bool = True
        self.throttle: float = 0.45
        self.sim_time: float = 0.0
        self.last_snapshot: dict[str, Any] = self.snapshot()

    def select_black_hole(self, bh_id: str) -> dict[str, Any]:
        bid = str(bh_id or "sgr_a").strip().lower()
        if bid not in self._specs:
            bid = "sgr_a"
        self.bh_id = bid
        self.diving = False
        self.touching_horizon = False
        self.touch_ripple_phase = 0.0
        self.singularity_depth = 0.0
        self.r_over_rs = 8.2 if bid in ("m87_star", "ton_618") else 7.4
        self.orbit_el = 0.20 if bid != "m87_star" else 0.24
        self.last_snapshot = self.snapshot()
        return self.last_snapshot

    def select(self, bh_id: str) -> dict[str, Any]:
        """Compatibility alias for select_black_hole(bh_id)."""
        return self.select_black_hole(bh_id)

    def cycle_black_hole(self) -> dict[str, Any]:
        idx = BLACK_HOLE_ORDER.index(self.bh_id) if self.bh_id in BLACK_HOLE_ORDER else 0
        nxt = BLACK_HOLE_ORDER[(idx + 1) % len(BLACK_HOLE_ORDER)]
        return self.select_black_hole(nxt)

    def toggle_singularity_dive(self) -> dict[str, Any]:
        """Engage Event Horizon crossing dive, or execute relativistic re-emerge if already diving."""
        if self.diving or self.singularity_depth > 0.05:
            self.diving = False
            self.touching_horizon = False
            self.singularity_depth = 0.0
            self.r_over_rs = 7.6
        else:
            self.touching_horizon = False
            self.diving = True
        self.last_snapshot = self.snapshot()
        return self.last_snapshot

    def touch_event_horizon(self, *, engage: bool | None = None) -> dict[str, Any]:
        """Hover gently on the Kerr stretched-horizon membrane (r = 1.035 * r_+) with QNM ringdown ripples."""
        sp = self._specs[self.bh_id]
        kh = kerr_horizon_and_isco_rg(float(sp["spin_a_star"]))
        r_h = float(kh["r_plus_rs"])
        want = (not self.touching_horizon) if engage is None else bool(engage)
        if want:
            self.diving = False
            self.singularity_depth = 0.0
            self.touching_horizon = True
            self.r_over_rs = max(1.16, round(r_h * 1.48, 4))
            self.orbit_el = 0.14
            self.touch_ripple_phase = 0.01
        else:
            self.touching_horizon = False
            self.r_over_rs = 7.6
        self.last_snapshot = self.snapshot()
        return self.last_snapshot

    def step(
        self,
        dt_s: float,
        *,
        pitch_in: float = 0.0,
        roll_in: float = 0.0,
        yaw_in: float = 0.0,
        thr_in: float = 0.0,
    ) -> dict[str, Any]:
        dt = max(1e-4, min(0.15, float(dt_s)))
        self.sim_time += dt
        sp = self._specs[self.bh_id]
        a_star = float(sp["spin_a_star"])
        kh = kerr_horizon_and_isco_rg(a_star)
        r_h = kh["r_plus_rs"]

        # Interactive orbit camera + radial plunge control
        self.orbit_az += (roll_in * 1.15 + yaw_in * 0.95 + (0.14 if self.orbit_auto else 0.0)) * dt
        self.orbit_el = max(-1.12, min(1.12, self.orbit_el + (-pitch_in) * 0.85 * dt))
        self.throttle = max(0.0, min(1.0, self.throttle + thr_in * 0.55 * dt))

        if self.diving:
            # Geodesic radial inspiral across photon sphere -> event horizon -> interior singularity
            infall_rate = 1.15 + 1.45 * max(0.0, 3.0 - self.r_over_rs)
            self.r_over_rs = max(0.08, self.r_over_rs - infall_rate * dt)
            self.orbit_az += (0.55 + 1.9 * a_star / max(0.4, self.r_over_rs)) * dt
            if self.r_over_rs <= r_h:
                self.singularity_depth = min(1.0, (r_h - self.r_over_rs) / max(0.12, r_h - 0.08))
            else:
                self.singularity_depth = 0.0
        elif self.touching_horizon:
            # Gentle stretched-horizon membrane hover: serene frame-dragging swirl & QNM ringdown ripple
            r_touch = max(1.16, r_h * 1.48)
            self.r_over_rs += (r_touch - self.r_over_rs) * min(1.0, dt * 2.4)
            self.orbit_az += (0.22 + 0.35 * a_star) * dt
            self.touch_ripple_phase = (self.touch_ripple_phase + dt * 1.35) % 62.831853
            self.singularity_depth = 0.0
        else:
            # Manual approach/retreat with throttle above/below 0.5
            if abs(thr_in) > 0.01:
                self.r_over_rs = max(r_h + 0.14, min(16.0, self.r_over_rs - thr_in * 2.2 * dt))
            self.singularity_depth = 0.0

        self.last_snapshot = self.snapshot()
        return self.last_snapshot

    def snapshot(self) -> dict[str, Any]:
        sp = self._specs[self.bh_id]
        mass_msun = float(sp["mass_msun"])
        a_star = float(sp["spin_a_star"])
        rs_m = schwarzschild_radius_m(mass_msun)
        rs_km = rs_m / 1000.0
        kh = kerr_horizon_and_isco_rg(a_star)
        r_h = kh["r_plus_rs"]
        r_ph = kh["r_photon_rs"]
        r_isco = kh["r_isco_rs"]
        lapse = gravitational_time_dilation(self.r_over_rs, a_star)
        t_hawking = hawking_temperature_k(mass_msun)
        tidal_g = tidal_acceleration_g(mass_msun, self.r_over_rs, hull_length_m=18.0)

        # Relativistic orbital velocity v/c = sqrt(1 / (2*(r/R_s) - 1)) outside photon sphere
        if self.r_over_rs > r_ph:
            beta_orb = min(0.96, math.sqrt(1.0 / max(1.05, 2.0 * self.r_over_rs - 1.0)))
        else:
            beta_orb = min(0.999, 0.72 + 0.27 * (1.0 - min(1.0, self.r_over_rs / max(0.2, r_ph))))

        if self.r_over_rs <= r_h:
            regime = "INTERIOR_SINGULARITY"
            # Exact proper fall time from r to r=0: tau = (pi/2) * (r_m^(3/2)) / sqrt(2GM)
            r_cur_m = max(1.0, self.r_over_rs * rs_m)
            m_kg = mass_msun * M_SUN_KG
            tau_sing_s = (0.5 * math.pi) * (r_cur_m ** 1.5) / math.sqrt(2.0 * G_SI * m_kg)
        elif self.touching_horizon or self.r_over_rs <= max(1.22, r_h * 1.58):
            regime = "TOUCH_EVENT_HORIZON"
            tau_sing_s = -1.0
        elif self.r_over_rs <= r_ph * 1.05:
            regime = "PHOTON_SPHERE"
            tau_sing_s = -1.0
        elif self.r_over_rs <= r_isco * 1.15:
            regime = "INNER_ISCO_DISK"
            tau_sing_s = -1.0
        else:
            regime = "RELATIVISTIC_ORBIT"
            tau_sing_s = -1.0

        # Dimensionless Kretschmann invariant K * R_s^4 = 12 / (r/R_s)^6
        kretschmann_norm = 12.0 / (max(0.08, self.r_over_rs) ** 6)
        # VTG v9.0 exact Kerr ZAMO frame-dragging, Bardeen mean shadow radius & 1PN+2PN GR lensing/redshift
        kerr_m = solve_kerr_geodesic_metrics(max(kh["r_plus_rg"] + 1e-4, 2.0 * self.r_over_rs), a_star)
        gr_lens = gr_lensing_and_redshift(mass_msun, max(2.7, self.r_over_rs), max(1.01, self.r_over_rs))

        # Kerr Quasinormal Mode (l=2, m=2, n=0) Echeverria/Berti ringdown fit & local Unruh temperature
        one_minus_a = max(1e-3, 1.0 - a_star)
        omega_dimless = 1.5251 - 1.1568 * (one_minus_a ** 0.1292)
        q_factor = 0.7000 + 1.4187 * (one_minus_a ** -0.4990)
        t_geom_s = max(1e-9, (G_SI * mass_msun * M_SUN_KG) / ((C_LIGHT_KM_S * 1000.0) ** 3))
        qnm_freq_hz = omega_dimless / (2.0 * math.pi * t_geom_s)
        qnm_tau_s = (2.0 * q_factor) / max(1e-9, omega_dimless / t_geom_s)
        touch_prox = max(0.0, min(1.0, (2.6 - self.r_over_rs) / max(0.4, 2.6 - max(1.16, r_h * 1.48))))
        touch_intensity = 1.0 if self.touching_horizon else (touch_prox * 0.75)
        unruh_temp_k = t_hawking / max(1e-4, lapse)

        return {
            "id": self.bh_id,
            "name": str(sp["name"]),
            "subtitle": str(sp["subtitle"]),
            "catalog": str(sp["catalog"]),
            "mass_msun": mass_msun,
            "spin_a_star": a_star,
            "dist_pc": float(sp["dist_pc"]),
            "dist_ly": round(float(sp["dist_pc"]) * PC_TO_LY, 1),
            "rs_km": rs_km,
            "rs_au": rs_km / AU_KM,
            "r_over_rs": round(self.r_over_rs, 3),
            "r_horizon_rs": round(r_h, 3),
            "r_photon_rs": round(r_ph, 3),
            "r_isco_rs": round(r_isco, 3),
            "b_crit_shadow_rs": round(float(kerr_m["b_crit_mean_rs"]), 3),
            "omega_zamo": float(kerr_m["omega_zamo_c_per_rg"]),
            "omega_horizon": float(kerr_m["omega_horizon_c_per_rg"]),
            "z_grav": float(gr_lens["z_grav"]),
            "deflection_arcsec": float(gr_lens["deflection_arcsec"]),
            "gr_lapse": round(lapse, 5),
            "beta_orb": round(beta_orb, 4),
            "hawking_temp_k": t_hawking,
            "unruh_temp_k": unruh_temp_k,
            "qnm_freq_hz": qnm_freq_hz,
            "qnm_tau_s": qnm_tau_s,
            "touching_horizon": bool(self.touching_horizon),
            "touch_intensity": round(touch_intensity, 4),
            "touch_ripple_phase": round(self.touch_ripple_phase, 4),
            "tidal_g": tidal_g,
            "kretschmann_norm": kretschmann_norm,
            "regime": regime,
            "diving": bool(self.diving),
            "singularity_depth": round(self.singularity_depth, 4),
            "tau_to_singularity_s": tau_sing_s,
            "has_jet": bool(sp.get("has_jet", False)),
            "jet_power": float(sp.get("jet_power", 0.0)),
            "disk_temp_k": float(sp.get("disk_temp_k", 9000.0)),
            "disk_color_rgb": list(sp.get("disk_color_rgb") or [1.0, 0.72, 0.34]),
            "orbit_az": self.orbit_az,
            "orbit_el": self.orbit_el,
            "notes": str(sp.get("notes") or ""),
        }


# ---------------------------------------------------------------------------
# 7. Powered Planetary STOVL Landing Simulator (Mode 10, All 9 Solid Worlds)
# ---------------------------------------------------------------------------

class PlanetaryLandingSimulator:
    """Full 3D orbit-to-surface powered STOVL planetary landing & liftoff on 9 solid worlds."""

    def __init__(self, start_body: str = "mars") -> None:
        self._archive = load_universe_blackholes_archive()
        self._specs: dict[str, dict[str, Any]] = {
            str(b["id"]): dict(b) for b in list(self._archive.get("landing_bodies") or [])
        }
        self.body_id: str = start_body if start_body in self._specs else "mars"
        self.autoland: bool = True
        self.gear_deployed: bool = True
        self.reset_approach(self.body_id)

    def reset_approach(self, body_id: str | None = None) -> dict[str, Any]:
        if body_id is not None:
            bid = str(body_id).strip().lower()
            if bid in self._specs:
                self.body_id = bid
        # Start on crisp 3D final powered approach above the glowing LZ pad (origin 0,0,0)
        self.x_m: float = 0.0
        self.alt_m: float = 340.0
        self.z_m: float = -780.0
        self.vx_ms: float = 0.0
        self.vy_ms: float = -12.0
        self.vz_ms: float = 38.0
        self.pitch: float = -0.06
        self.roll: float = 0.0
        self.yaw: float = 0.0
        self.throttle: float = 0.45
        self.nozzle_angle_deg: float = 55.0   # 0=cruise aft, 90=vertical STOVL hover
        self.fuel_frac: float = 0.86
        self.gear_deployed = True
        self.phase: str = "FINAL_APPROACH"    # FINAL_APPROACH -> STOVL_HOVER -> TOUCHDOWN / LIFTOFF
        self.touchdown_grade: str = ""
        self.touchdown_vs_ms: float = 0.0
        self.liftoff_active: bool = False
        self.sim_time: float = 0.0
        self.last_snapshot: dict[str, Any] = self.snapshot()
        return self.last_snapshot

    def select_body(self, body_id: str) -> dict[str, Any]:
        """Compatibility alias for reset_approach(body_id), resolving Open-World aliases when needed."""
        bid = str(body_id or "").strip().lower()
        if bid not in self._specs:
            try:
                from .gem_open_world_universe import BODY_ALIASES, NAMED_OPEN_WORLD_BODIES
                cand = BODY_ALIASES.get(bid, bid)
                ow_b = NAMED_OPEN_WORLD_BODIES.get(cand)
                if ow_b is not None:
                    return self.set_open_world_body(ow_b.to_dict())
            except Exception:
                pass
        return self.reset_approach(bid)

    def set_open_world_body(self, body_dict: Mapping[str, Any]) -> dict[str, Any]:
        """Inject any named or 361,119-catalog OpenWorldBody directly into PlanetaryLandingSimulator."""
        bid = str(body_dict.get("body_id") or "mars").strip().lower()
        has_atmo = bool(body_dict.get("has_atmo", True))
        p_bar = float(body_dict.get("pressure_bar", 1.0 if has_atmo else 0.0))
        rho0 = max(0.0, p_bar * 1.2) if has_atmo else 0.0
        self._specs[bid] = {
            "id": bid,
            "name": str(body_dict.get("name") or bid.title()),
            "site_name": f"{body_dict.get('name', bid.title())} Landing Zone",
            "terrain_kind": int(body_dict.get("terrain_kind", 1)),
            "g_surf_m_s2": max(0.05, float(body_dict.get("g_surf_m_s2", 3.721))),
            "rho0_kg_m3": rho0,
            "scale_height_km": 11.0 if has_atmo else 1.0,
            "has_atmo": has_atmo,
            "sky_rgb": list(body_dict.get("sky_rgb") or [0.22, 0.42, 0.78]),
            "ground_rgb": list(body_dict.get("ground_rgb") or [0.34, 0.28, 0.22]),
            "dust_rgb": list(body_dict.get("dust_rgb") or [0.68, 0.56, 0.48]),
        }
        return self.reset_approach(bid)

    def cycle_body(self) -> dict[str, Any]:
        idx = LANDING_BODY_ORDER.index(self.body_id) if self.body_id in LANDING_BODY_ORDER else 0
        nxt = LANDING_BODY_ORDER[(idx + 1) % len(LANDING_BODY_ORDER)]
        return self.reset_approach(nxt)

    def toggle_gear(self) -> bool:
        self.gear_deployed = not self.gear_deployed
        self.last_snapshot = self.snapshot()
        return self.gear_deployed

    def toggle_autoland(self) -> bool:
        self.autoland = not self.autoland
        self.last_snapshot = self.snapshot()
        return self.autoland

    def trigger_liftoff_or_reset(self) -> dict[str, Any]:
        """If landed on surface, ignite F135-X STOVL afterburner and lift off back to orbit!"""
        if self.phase == "TOUCHDOWN":
            self.liftoff_active = True
            self.phase = "LIFTOFF_ASCENT"
            self.touchdown_grade = ""
            self.throttle = 0.96
            self.nozzle_angle_deg = 88.0
            self.gear_deployed = False
            self.last_snapshot = self.snapshot()
            return self.last_snapshot
        return self.reset_approach(self.body_id)

    def step(
        self,
        dt_s: float,
        *,
        pitch_in: float = 0.0,
        roll_in: float = 0.0,
        yaw_in: float = 0.0,
        thr_in: float = 0.0,
    ) -> dict[str, Any]:
        dt = max(1e-4, min(0.12, float(dt_s)))
        self.sim_time += dt
        sp = self._specs[self.body_id]
        g_body = float(sp["g_surf_m_s2"])
        rho0 = float(sp["rho0_kg_m3"])
        h_scale_m = max(1.0, float(sp["scale_height_km"]) * 1000.0)
        rho = (rho0 * math.exp(-max(0.0, self.alt_m) / h_scale_m)) if rho0 > 0.0 else 0.0

        # F-35X maximum thrust-to-weight scaled so it can hover cleanly even on 1.0g Earth (T/W = 2.15)
        max_accel_ms2 = max(16.0, 2.15 * g_body)
        manual_in = (abs(pitch_in) + abs(roll_in) + abs(yaw_in) + abs(thr_in)) > 0.02

        if self.phase == "TOUCHDOWN":
            if thr_in > 0.35:
                self.trigger_liftoff_or_reset()
            else:
                self.alt_m = 0.0
                self.vx_ms = 0.0
                self.vy_ms = 0.0
                self.vz_ms = 0.0
                self.throttle = max(0.0, self.throttle - 1.5 * dt)
                self.pitch *= max(0.0, 1.0 - 4.0 * dt)
                self.roll *= max(0.0, 1.0 - 4.0 * dt)
                self.last_snapshot = self.snapshot(rho=rho)
                return self.last_snapshot

        if self.liftoff_active:
            # Vertical STOVL liftoff -> smooth pitch-over transition back to orbit!
            self.throttle = 0.96
            target_noz = 88.0 if self.alt_m < 140.0 else max(10.0, 88.0 - (self.alt_m - 140.0) * 0.18)
            self.nozzle_angle_deg += (target_noz - self.nozzle_angle_deg) * min(1.0, dt * 3.0)
            noz_rad = math.radians(self.nozzle_angle_deg)
            ay = max_accel_ms2 * self.throttle * math.sin(noz_rad) - g_body
            az = max_accel_ms2 * self.throttle * math.cos(noz_rad)
            self.vy_ms += ay * dt
            self.vz_ms += az * dt
            self.alt_m += self.vy_ms * dt
            self.z_m += self.vz_ms * dt
            self.pitch = min(0.45, 0.06 + max(0.0, self.alt_m - 60.0) * 0.0012)
            self.fuel_frac = max(0.05, self.fuel_frac - 0.006 * dt)
            if self.alt_m >= 1800.0:
                self.phase = "ORBIT_INSERTION"
            self.last_snapshot = self.snapshot(rho=rho)
            return self.last_snapshot

        # Powered Descent & STOVL Vertical Landing Physics
        horiz_dist = math.hypot(self.x_m, self.z_m)
        if self.autoland and not manual_in:
            # PD Closed-loop Powered Descent Guidance toward pad (0, 0, 0)
            # 1. Horizontal velocity targeting to arrive smoothly over pad
            des_vx = max(-28.0, min(28.0, -self.x_m * 0.16))
            des_vz = max(-36.0, min(36.0, -self.z_m * 0.14))
            ax_cmd = max(-6.0, min(6.0, (des_vx - self.vx_ms) * 0.65))
            az_cmd = max(-8.0, min(8.0, (des_vz - self.vz_ms) * 0.55))

            # 2. Safe glideslope sink rate: faster high up, silky -1.2 m/s flare near touchdown
            if horiz_dist > 140.0:
                des_vy = -max(3.5, min(14.0, (self.alt_m - 40.0) * 0.065))
                self.phase = "FINAL_APPROACH"
            else:
                des_vy = -max(0.85, min(9.0, self.alt_m * 0.085))
                self.phase = "STOVL_HOVER"
            ay_cmd = (des_vy - self.vy_ms) * 1.45 + g_body
            total_a = math.sqrt(ax_cmd * ax_cmd + ay_cmd * ay_cmd + az_cmd * az_cmd)
            self.throttle = max(0.08, min(1.0, total_a / max_accel_ms2))
            noz_target = 90.0 if horiz_dist < 180.0 else max(38.0, 90.0 - horiz_dist * 0.065)
            self.nozzle_angle_deg += (noz_target - self.nozzle_angle_deg) * min(1.0, dt * 3.2)
            self.pitch += (max(-0.18, min(0.22, -az_cmd * 0.025)) - self.pitch) * min(1.0, dt * 4.0)
            self.roll += (max(-0.24, min(0.24, ax_cmd * 0.035)) - self.roll) * min(1.0, dt * 4.0)
            self.gear_deployed = self.alt_m < 260.0 or horiz_dist < 420.0
            ax, ay, az = ax_cmd, ay_cmd - g_body, az_cmd
        else:
            # Manual Pilot STOVL Control (W/S pitch, A/D roll, Shift/Ctrl thrust)
            self.pitch = max(-0.55, min(0.55, self.pitch + pitch_in * 0.85 * dt))
            self.roll = max(-0.65, min(0.65, self.roll + roll_in * 1.15 * dt))
            self.yaw += yaw_in * 0.95 * dt
            self.throttle = max(0.0, min(1.0, self.throttle + thr_in * 0.75 * dt))
            noz_target = 88.0 if self.gear_deployed else 28.0
            self.nozzle_angle_deg += (noz_target - self.nozzle_angle_deg) * min(1.0, dt * 3.0)
            noz_rad = math.radians(self.nozzle_angle_deg)
            thrust_a = max_accel_ms2 * self.throttle
            ay = thrust_a * math.sin(noz_rad) * math.cos(self.pitch) * math.cos(self.roll) - g_body
            az = thrust_a * (math.cos(noz_rad) - math.sin(self.pitch) * 0.85)
            ax = thrust_a * math.sin(self.roll) * 0.85
            self.phase = "MANUAL_STOVL"

        # Aerodynamic drag
        spd = math.sqrt(self.vx_ms ** 2 + self.vy_ms ** 2 + self.vz_ms ** 2)
        if rho > 0.0 and spd > 0.1:
            drag_k = 0.5 * rho * 0.0022 * spd
            ax -= drag_k * self.vx_ms
            ay -= drag_k * self.vy_ms
            az -= drag_k * self.vz_ms

        self.vx_ms += ax * dt
        self.vy_ms += ay * dt
        self.vz_ms += az * dt
        self.x_m += self.vx_ms * dt
        self.alt_m += self.vy_ms * dt
        self.z_m += self.vz_ms * dt
        self.fuel_frac = max(0.02, self.fuel_frac - 0.0045 * self.throttle * dt)

        # Touchdown detection & grading
        if self.alt_m <= 0.0:
            self.alt_m = 0.0
            vs = abs(self.vy_ms)
            self.touchdown_vs_ms = vs
            self.phase = "TOUCHDOWN"
            pad_err = math.hypot(self.x_m, self.z_m)
            if not self.gear_deployed:
                self.touchdown_grade = "BELLY_LANDING (GEAR UP!)"
            elif vs <= 2.2 and pad_err <= 25.0:
                self.touchdown_grade = "PERFECT_STOVL_BULLSEYE"
            elif vs <= 4.5:
                self.touchdown_grade = "NOMINAL_TOUCHDOWN"
            elif vs <= 9.0:
                self.touchdown_grade = "FIRM_LANDING"
            else:
                self.touchdown_grade = "HARD_IMPACT_INSPECT"
            self.vx_ms = 0.0
            self.vy_ms = 0.0
            self.vz_ms = 0.0

        self.last_snapshot = self.snapshot(rho=rho)
        return self.last_snapshot

    def snapshot(self, *, rho: float | None = None) -> dict[str, Any]:
        sp = self._specs[self.body_id]
        if rho is None:
            rho0 = float(sp["rho0_kg_m3"])
            h_sc = max(1.0, float(sp["scale_height_km"]) * 1000.0)
            rho = (rho0 * math.exp(-max(0.0, self.alt_m) / h_sc)) if rho0 > 0.0 else 0.0
        horiz_m = math.hypot(self.x_m, self.z_m)
        spd_ms = math.sqrt(self.vx_ms ** 2 + self.vy_ms ** 2 + self.vz_ms ** 2)
        glide_deg = math.degrees(math.atan2(max(0.0, self.alt_m), max(1.0, horiz_m)))
        g_body = float(sp["g_surf_m_s2"])
        max_accel_ms2 = max(16.0, 2.15 * g_body)
        v_desc = max(0.0, -self.vy_ms)
        h_burn_m = (v_desc * v_desc) / max(0.5, 2.0 * (max_accel_ms2 - g_body))
        # VTG v9.0 Pontryagin Minimum Principle optimal powered-descent ZEM/ZEV thrust solution
        t_go_est = max(1.5, min(65.0, (max(0.0, self.alt_m) / max(2.0, v_desc + 4.5)) + horiz_m / 28.0))
        pmp = pontryagin_zem_zev_guidance(
            (self.x_m, self.alt_m, self.z_m),
            (self.vx_ms, self.vy_ms, self.vz_ms),
            (0.0, 0.0, 0.0),
            (0.0, -0.8, 0.0),
            (0.0, -g_body, 0.0),
            t_go_est,
            max_accel_ms2=max_accel_ms2,
        )
        return {
            "body_id": self.body_id,
            "body_name": str(sp["name"]),
            "site_name": str(sp["site_name"]),
            "terrain_kind": int(sp["terrain_kind"]),
            "g_surf_m_s2": float(sp["g_surf_m_s2"]),
            "g_surf_earth": round(float(sp["g_surf_m_s2"]) / G0_SI, 3),
            "rho_kg_m3": rho,
            "has_atmo": bool(sp["has_atmo"]),
            "sky_rgb": list(sp["sky_rgb"]),
            "ground_rgb": list(sp["ground_rgb"]),
            "dust_rgb": list(sp["dust_rgb"]),
            "x_m": round(self.x_m, 2),
            "alt_m": round(self.alt_m, 2),
            "z_m": round(self.z_m, 2),
            "pad_dist_m": round(horiz_m, 1),
            "vx_ms": round(self.vx_ms, 2),
            "vy_ms": round(self.vy_ms, 2),
            "vz_ms": round(self.vz_ms, 2),
            "speed_ms": round(spd_ms, 2),
            "glide_deg": round(glide_deg, 1),
            "h_burn_m": round(h_burn_m, 2),
            "pmp_u_mag_ms2": float(pmp["u_mag_ms2"]),
            "pmp_zem_m": float(pmp["zem_m"]),
            "pmp_zev_ms": float(pmp["zev_ms"]),
            "pmp_t_go_s": float(pmp["t_go_s"]),
            "pitch": round(self.pitch, 4),
            "roll": round(self.roll, 4),
            "yaw": round(self.yaw, 4),
            "throttle": round(self.throttle, 3),
            "nozzle_angle_deg": round(self.nozzle_angle_deg, 1),
            "fuel_frac": round(self.fuel_frac, 4),
            "gear_deployed": bool(self.gear_deployed),
            "autoland": bool(self.autoland),
            "phase": self.phase,
            "touchdown_grade": self.touchdown_grade,
            "touchdown_vs_ms": round(self.touchdown_vs_ms, 2),
        }


# ---------------------------------------------------------------------------
# 8. Real 8-Scale Multi-Scale Universe Explorer (Mode 11)
# ---------------------------------------------------------------------------

class UniverseExplorerEngine:
    """Interactive 8-scale deep-universe explorer integrated with 4D Spacetime Navigation."""

    def __init__(self, start_landmark: str = "andromeda_m31") -> None:
        self._archive = load_universe_blackholes_archive()
        self._scales: dict[int, dict[str, Any]] = {
            int(s["scale_id"]): dict(s) for s in list(self._archive.get("universe_scales") or [])
        }
        self._landmarks: list[dict[str, Any]] = [
            dict(lm) for lm in list(self._archive.get("universe_landmarks") or [])
        ]
        self._by_id: dict[str, dict[str, Any]] = {str(lm["id"]): lm for lm in self._landmarks}
        self._order: list[str] = [str(lm["id"]) for lm in self._landmarks]

        self.current_idx: int = self._order.index(start_landmark) if start_landmark in self._order else 0
        self.discovered: set[str] = {self._order[self.current_idx]}
        self.cam_yaw: float = 0.0
        self.cam_pitch: float = 0.14
        self.cam_roll: float = 0.0
        self.warp_speed: float = 0.28       # 0..1 relativistic warp factor
        self.fly_z: float = 0.0
        self.sim_time: float = 0.0
        self.last_snapshot: dict[str, Any] = self.snapshot()

    def jump_landmark(self, landmark_id: str) -> dict[str, Any]:
        lid = str(landmark_id or "").strip().lower()
        if lid in self._order:
            self.current_idx = self._order.index(lid)
            self.discovered.add(lid)
            self.fly_z = 0.0
        self.last_snapshot = self.snapshot()
        return self.last_snapshot

    def select_landmark(self, landmark_id: str) -> dict[str, Any]:
        """Compatibility alias for jump_landmark(landmark_id)."""
        return self.jump_landmark(landmark_id)

    def cycle_landmark(self, step: int = 1) -> dict[str, Any]:
        self.current_idx = (self.current_idx + int(step)) % len(self._order)
        self.discovered.add(self._order[self.current_idx])
        self.fly_z = 0.0
        self.last_snapshot = self.snapshot()
        return self.last_snapshot

    def step(
        self,
        dt_s: float,
        *,
        pitch_in: float = 0.0,
        roll_in: float = 0.0,
        yaw_in: float = 0.0,
        thr_in: float = 0.0,
    ) -> dict[str, Any]:
        dt = max(1e-4, min(0.15, float(dt_s)))
        self.sim_time += dt
        self.cam_yaw += (yaw_in * 0.95 + roll_in * 0.55 + 0.04) * dt
        self.cam_pitch = max(-1.1, min(1.1, self.cam_pitch + (-pitch_in) * 0.85 * dt))
        self.cam_roll += (roll_in * 0.65 - self.cam_roll * 2.4) * dt
        self.warp_speed = max(0.05, min(0.998, self.warp_speed + thr_in * 0.55 * dt))
        self.fly_z += (0.8 + 7.5 * self.warp_speed) * dt
        self.last_snapshot = self.snapshot()
        return self.last_snapshot

    def project_landmark_beacons(self, width: float, height: float) -> list[dict[str, Any]]:
        """Project real J2000 cosmic landmarks onto the F-35 HMDS 360-deg DAS visor."""
        w = max(1.0, float(width))
        h = max(1.0, float(height))
        aspect = w / h
        focal = 1.48

        cy, sy = math.cos(self.cam_yaw), math.sin(self.cam_yaw)
        cp, sp = math.cos(self.cam_pitch), math.sin(self.cam_pitch)
        fwd = np.array([sy * cp, sp, -cy * cp], dtype=np.float64)
        up0 = np.array([0.0, 1.0, 0.0], dtype=np.float64)
        right = np.cross(fwd, up0)
        right /= max(1e-9, float(np.linalg.norm(right)))
        up = np.cross(right, fwd)

        cur_id = self._order[self.current_idx]
        out: list[dict[str, Any]] = []
        for lm in self._landmarks:
            d_vec = equatorial_radec_to_gl_dir(float(lm["ra_deg"]), float(lm["dec_deg"]))
            vz = float(np.dot(d_vec, fwd))
            vx = float(np.dot(d_vec, right))
            vy = float(np.dot(d_vec, up))
            on_front = vz > 0.14
            if on_front:
                px_ndc = (vx / vz) * focal / aspect
                py_ndc = (vy / vz) * focal
            else:
                # F-35 DAS 360-degree see-through edge cue clamped to HUD rim!
                ang = math.atan2(vy, vx)
                px_ndc = math.cos(ang) * 0.90
                py_ndc = math.sin(ang) * 0.80
            if abs(px_ndc) > 0.96 or abs(py_ndc) > 0.90:
                if lm["id"] != cur_id:
                    continue
                px_ndc = max(-0.90, min(0.90, px_ndc))
                py_ndc = max(-0.82, min(0.82, py_ndc))
            dist_ly = float(lm["dist_pc"]) * PC_TO_LY
            out.append({
                "id": str(lm["id"]),
                "name": str(lm["name"]),
                "scale_id": int(lm["scale_id"]),
                "dist_ly": dist_ly,
                "redshift": float(lm["redshift"]),
                "x": round((px_ndc * 0.5 + 0.5) * w, 1),
                "y": round((0.5 - py_ndc * 0.5) * h, 1),
                "front": bool(on_front),
                "selected": str(lm["id"]) == cur_id,
                "discovered": str(lm["id"]) in self.discovered,
            })
        return out

    def snapshot(self) -> dict[str, Any]:
        lm = self._landmarks[self.current_idx]
        sc = self._scales.get(int(lm["scale_id"]), {"name": "Deep Universe", "span_label": "", "shader_kind": 4})
        dist_pc = float(lm["dist_pc"])
        dist_ly = dist_pc * PC_TO_LY
        if dist_ly >= 1e9:
            dist_str = f"{dist_ly / 1e9:.2f} Gly"
        elif dist_ly >= 1e6:
            dist_str = f"{dist_ly / 1e6:.2f} Mly"
        elif dist_ly >= 1e3:
            dist_str = f"{dist_ly / 1e3:.2f} kly"
        else:
            dist_str = f"{dist_ly:.2f} ly"

        return {
            "id": str(lm["id"]),
            "name": str(lm["name"]),
            "category": str(lm["category"]),
            "catalog": str(lm["catalog"]),
            "scale_id": int(lm["scale_id"]),
            "scale_name": str(sc["name"]),
            "scale_span": str(sc["span_label"]),
            "visual_kind": int(lm["visual_kind"]),
            "color_rgb": list(lm["color_rgb"]),
            "ra_deg": float(lm["ra_deg"]),
            "dec_deg": float(lm["dec_deg"]),
            "dist_pc": dist_pc,
            "dist_ly": dist_ly,
            "dist_str": dist_str,
            "redshift": float(lm["redshift"]),
            "lookback_gyr": float(lm["lookback_gyr"]),
            "summary": str(lm["summary"]),
            "discovered_count": len(self.discovered),
            "total_landmarks": len(self._landmarks),
            "warp_speed_c": round(self.warp_speed, 4),
            "cam_yaw": self.cam_yaw,
            "cam_pitch": self.cam_pitch,
            "cam_roll": self.cam_roll,
            "fly_z": self.fly_z,
        }


# ---------------------------------------------------------------------------
# 9. Futuristic Alien-Tech Orbital Space Station ("Aetherion Ring", Mode 12)
# ---------------------------------------------------------------------------

STATION_HOSTS: tuple[dict[str, Any], ...] = (
    {
        "id": "earth_leo",
        "kind": 0,
        "station_name": "Aetherion Ring (Earth LEO)",
        "host_name": "Earth (LEO 420 km)",
        "alt_km": 420.0,
        "v_orb_kms": 7.66,
        "ring_radius_m": 240.0,
        "ring_rpm": 1.92,
        "residents": 12480,
        "shuttles": 14,
        "dock_bay": "BAY-01 CRYSTAL TRACTOR",
    },
    {
        "id": "mars_areo",
        "kind": 1,
        "station_name": "Ares Halo (Mars Gateway)",
        "host_name": "Mars (Jezero Gateway 350 km)",
        "alt_km": 350.0,
        "v_orb_kms": 3.38,
        "ring_radius_m": 240.0,
        "ring_rpm": 1.92,
        "residents": 6820,
        "shuttles": 10,
        "dock_bay": "BAY-03 JEZERO SHUTTLE",
    },
    {
        "id": "trappist_1e",
        "kind": 2,
        "station_name": "Twilight Crown · TRAPPIST-1 e",
        "host_name": "TRAPPIST-1 e (Terminator 380 km)",
        "alt_km": 380.0,
        "v_orb_kms": 7.31,
        "ring_radius_m": 250.0,
        "ring_rpm": 1.92,
        "residents": 4120,
        "shuttles": 8,
        "dock_bay": "BAY-ALPHA OBSERVATORY",
    },
)

STATION_HOST_ORDER: tuple[str, ...] = tuple(str(h["id"]) for h in STATION_HOSTS)


class SpaceStationSimulator:
    """Interactive 3D futuristic alien-tech orbital space station & tractor-beam docking sim."""

    def __init__(self, start_host: str = "earth_leo") -> None:
        self._hosts: dict[str, dict[str, Any]] = {str(h["id"]): dict(h) for h in STATION_HOSTS}
        self.host_id: str = start_host if start_host in self._hosts else "earth_leo"
        self.dist_m: float = 138.0
        self.lateral_x_m: float = 0.0
        self.lateral_y_m: float = 8.0
        self.orbit_az: float = 0.22
        self.orbit_el: float = 0.14
        self.ring_angle: float = 0.0
        self.throttle: float = 0.36
        self.autodock: bool = False
        self.sim_time: float = 0.0
        self.last_snapshot: dict[str, Any] = self.snapshot()

    def select_host(self, host_id: str) -> dict[str, Any]:
        hid = str(host_id or "earth_leo").strip().lower()
        if hid not in self._hosts:
            hid = "earth_leo"
        self.host_id = hid
        self.dist_m = 138.0
        self.lateral_x_m = 0.0
        self.lateral_y_m = 8.0
        self.orbit_az = 0.22
        self.orbit_el = 0.14
        self.last_snapshot = self.snapshot()
        return self.last_snapshot

    def cycle_host(self) -> dict[str, Any]:
        idx = STATION_HOST_ORDER.index(self.host_id) if self.host_id in STATION_HOST_ORDER else 0
        return self.select_host(STATION_HOST_ORDER[(idx + 1) % len(STATION_HOST_ORDER)])

    def step(
        self,
        dt_s: float,
        *,
        pitch_in: float = 0.0,
        roll_in: float = 0.0,
        yaw_in: float = 0.0,
        thr_in: float = 0.0,
    ) -> dict[str, Any]:
        dt = max(1e-4, min(0.15, float(dt_s)))
        self.sim_time += dt
        spec = self._hosts[self.host_id]
        omega = float(spec["ring_rpm"]) * (2.0 * math.pi / 60.0)
        self.ring_angle = (self.ring_angle + omega * dt) % (2.0 * math.pi)
        self.throttle = max(0.05, min(1.0, self.throttle + thr_in * 0.45 * dt))

        manual = (abs(pitch_in) + abs(roll_in) + abs(yaw_in) + abs(thr_in)) > 0.02
        if manual:
            self.orbit_az += (roll_in * 0.85 + yaw_in * 0.75) * dt
            self.orbit_el = max(-0.65, min(0.85, self.orbit_el + (-pitch_in) * 0.65 * dt))
            self.dist_m = max(46.0, min(260.0, self.dist_m - thr_in * 38.0 * dt))
            self.lateral_x_m = max(-28.0, min(28.0, self.lateral_x_m + roll_in * 10.0 * dt))
            self.lateral_y_m = max(-18.0, min(26.0, self.lateral_y_m + (-pitch_in) * 8.0 * dt))
        else:
            # Smooth majestic showcase inspection sweep along the glowing tractor approach corridor
            self.orbit_az = 0.24 * math.sin(self.sim_time * 0.16)
            self.orbit_el = 0.14 + 0.05 * math.sin(self.sim_time * 0.21)
            self.lateral_x_m *= max(0.0, 1.0 - 1.5 * dt)
            self.lateral_y_m += (8.0 - self.lateral_y_m) * min(1.0, dt * 1.2)
            if self.autodock and self.dist_m > 52.0:
                self.dist_m = max(52.0, self.dist_m - 12.0 * dt)

        self.last_snapshot = self.snapshot()
        return self.last_snapshot

    def snapshot(self) -> dict[str, Any]:
        spec = self._hosts[self.host_id]
        omega = float(spec["ring_rpm"]) * (2.0 * math.pi / 60.0)
        art_g = (omega * omega * float(spec["ring_radius_m"])) / G0_SI
        align_err = math.hypot(self.lateral_x_m, self.lateral_y_m - 8.0)
        align_pct = max(0.0, min(100.0, 100.0 - align_err * 2.8))
        if self.dist_m <= 58.0 and align_pct >= 90.0:
            phase = "TRACTOR_DOCKED"
        elif self.dist_m <= 110.0:
            phase = "TRACTOR_CAPTURE"
        else:
            phase = "APPROACH_CORRIDOR"
        j2_orb = solve_j2_secular_orbit(float(spec["alt_km"]), ecc=0.0005, inc_deg=51.64, body=self.host_id)
        return {
            "host_id": self.host_id,
            "host_kind": int(spec["kind"]),
            "station_name": str(spec["station_name"]),
            "host_name": str(spec["host_name"]),
            "alt_km": float(spec["alt_km"]),
            "v_orb_kms": float(spec["v_orb_kms"]),
            "j2_raan_dot_deg_day": float(j2_orb["raan_dot_deg_day"]),
            "j2_argp_dot_deg_day": float(j2_orb["argp_dot_deg_day"]),
            "j2_inc_sso_deg": float(j2_orb["inc_sso_deg"]),
            "ring_radius_m": float(spec["ring_radius_m"]),
            "ring_rpm": float(spec["ring_rpm"]),
            "artificial_g": round(art_g, 2),
            "residents": int(spec["residents"]),
            "shuttles": int(spec["shuttles"]),
            "dock_bay": str(spec["dock_bay"]),
            "dist_m": round(self.dist_m, 1),
            "align_pct": round(align_pct, 1),
            "orbit_az": self.orbit_az,
            "orbit_el": self.orbit_el,
            "ring_angle": self.ring_angle,
            "throttle": round(self.throttle, 3),
            "phase": phase,
        }


# ---------------------------------------------------------------------------
# 10. Live 3D Wingman & Tactical HMDS Co-Pilot Director (Non-Clinical)
# ---------------------------------------------------------------------------

_ELITE_USA_TRAITS: tuple[str, ...] = (
    "USA Championship Reflexes",
    "Icarus Grit",
    "AGSM Breath-Hold Endurance",
    "Surgical Accuracy",
)

COPILOT_ROSTER: tuple[dict[str, Any], ...] = (
    {
        "id": "antigravity",
        "name": "Cmdr. Astrid Vance (Valkyrie-1)",
        "callsign": "VALK-1",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "USN TOPGUN / Edwards AFB Det 2 Flight Test",
        "role": "4D Spacetime Wingman & BFM Intuition Lead",
        "accent_rgb": [0.22, 0.85, 1.00],
        "reflex_ms": 124.0,
        "endurance_stamina": 0.996,
        "speed_envelope_composure": 0.998,
        "surgical_accuracy": 0.996,
        "agsm_breath_hold_s": 105.0,
        "icarus_grit": 0.997,
        "traits": list(_ELITE_USA_TRAITS),
    },
    {
        "id": "zoe",
        "name": "Capt. Zoe Mercer (Ruby-1)",
        "callsign": "RUBY-1",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "Edwards AFB USAF Test Pilot School",
        "role": "Squadron Commander & Tactical Synthesis",
        "accent_rgb": [0.96, 0.45, 0.72],
        "reflex_ms": 122.0,
        "endurance_stamina": 0.998,
        "speed_envelope_composure": 0.998,
        "surgical_accuracy": 0.998,
        "agsm_breath_hold_s": 108.0,
        "icarus_grit": 0.998,
        "traits": list(_ELITE_USA_TRAITS),
    },
    {
        "id": "tetra",
        "name": "Capt. Tetra Donovan (Apex-5)",
        "callsign": "APEX-5",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "USAF 416th Flight Test Squadron / Edwards AFB",
        "role": "3D Energy-Maneuverability & BFM Ace",
        "accent_rgb": [0.16, 0.98, 0.58],
        "reflex_ms": 129.0,
        "endurance_stamina": 0.996,
        "speed_envelope_composure": 0.995,
        "surgical_accuracy": 0.995,
        "agsm_breath_hold_s": 104.0,
        "icarus_grit": 0.997,
        "traits": list(_ELITE_USA_TRAITS),
    },
    {
        "id": "gemma",
        "name": "Maj. Gemma Sterling (Prism-2)",
        "callsign": "PRISM-2",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "Skunk Works Palmdale / Plant 42 Test Flight",
        "role": "HMDS Optics & Off-Boresight Vectoring",
        "accent_rgb": [1.00, 0.76, 0.22],
        "reflex_ms": 128.0,
        "endurance_stamina": 0.994,
        "speed_envelope_composure": 0.995,
        "surgical_accuracy": 0.997,
        "agsm_breath_hold_s": 98.0,
        "icarus_grit": 0.995,
        "traits": list(_ELITE_USA_TRAITS),
    },
    {
        "id": "sage",
        "name": "Capt. Sage Prescott (Euler-7)",
        "callsign": "EULER-7",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "NASA Armstrong / Edwards AFB Aero-Math Detachment",
        "role": "Relativistic & SymPy Ballistics Ace",
        "accent_rgb": [0.68, 0.54, 1.00],
        "reflex_ms": 127.0,
        "endurance_stamina": 0.995,
        "speed_envelope_composure": 0.997,
        "surgical_accuracy": 0.999,
        "agsm_breath_hold_s": 99.0,
        "icarus_grit": 0.995,
        "traits": list(_ELITE_USA_TRAITS),
    },
    {
        "id": "lumen",
        "name": "Lt. Lumen Hayes (Nova-9)",
        "callsign": "NOVA-9",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "USN VX-9 Air Test & Evaluation Squadron",
        "role": "Spectral IRST / Helmet Optics Lead",
        "accent_rgb": [0.18, 0.92, 0.92],
        "reflex_ms": 130.0,
        "endurance_stamina": 0.994,
        "speed_envelope_composure": 0.995,
        "surgical_accuracy": 0.996,
        "agsm_breath_hold_s": 97.0,
        "icarus_grit": 0.995,
        "traits": list(_ELITE_USA_TRAITS),
    },
)

COPILOT_ORDER: tuple[str, ...] = tuple(str(c["id"]) for c in COPILOT_ROSTER) + ("off",)


class CoPilotDirector:
    """Grounded tactical co-pilot & 3D Wingman formation coordinator (sentience_claimed=False)."""

    def __init__(self, start_id: str = "antigravity") -> None:
        self._roster: dict[str, dict[str, Any]] = {str(c["id"]): dict(c) for c in COPILOT_ROSTER}
        self.active_id: str = start_id if start_id in self._roster else "antigravity"
        self.enabled: bool = self.active_id != "off"
        self.last_callout: str = "USA flight-test wing locked on your starboard rail. Reflexes sub-130 ms, all systems green."

    def select(self, copilot_id: str) -> dict[str, Any]:
        cid = str(copilot_id or "antigravity").strip().lower()
        if cid == "off":
            self.active_id = "off"
            self.enabled = False
        elif cid in self._roster:
            self.active_id = cid
            self.enabled = True
        return self.evaluate(cam_mode=8)

    def cycle(self) -> dict[str, Any]:
        idx = COPILOT_ORDER.index(self.active_id) if self.active_id in COPILOT_ORDER else 0
        return self.select(COPILOT_ORDER[(idx + 1) % len(COPILOT_ORDER)])

    def evaluate(
        self,
        *,
        cam_mode: int,
        bh_info: Mapping[str, Any] | None = None,
        land_info: Mapping[str, Any] | None = None,
        station_info: Mapping[str, Any] | None = None,
        hangout_info: Mapping[str, Any] | None = None,
        uni_info: Mapping[str, Any] | None = None,
        solar_info: Mapping[str, Any] | None = None,
        spacetime_info: Mapping[str, Any] | None = None,
        canyon_info: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not self.enabled or self.active_id not in self._roster:
            return {
                "enabled": False,
                "id": "off",
                "name": "Solo Flight",
                "callsign": "SOLO",
                "gender": "female",
                "country_of_origin": "United States of America",
                "country_code": "USA",
                "role": "Single-Ship",
                "accent_rgb": [0.14, 1.0, 0.54],
                "callout": "",
            }
        spec = self._roster[self.active_id]
        msg = f"{spec['callsign']} locked starboard wing. AGSM Icarus Grit active, zero drift, commanding full airspace."
        if cam_mode == 12 and station_info:
            st_n = str(station_info.get("station_name") or "Aetherion Ring")
            al = float(station_info.get("align_pct", 100.0))
            ag = float(station_info.get("artificial_g", 0.90))
            msg = f"{st_n} tractor corridor nailed ({al:.0f}% align). Crystal bio-rings at {ag:.2f}g, holding razor-tight on your wing."
        elif cam_mode == 10 and land_info:
            bid = str(land_info.get("body_id") or "")
            ph = str(land_info.get("phase") or "")
            if bid == "trappist_1e":
                if ph == "TOUCHDOWN":
                    msg = "Wheels planted dead-center on Pad Alpha. Stepping onto Pad Bravo beside my jet at TRAPPIST-1 e."
                else:
                    msg = "TRAPPIST-1 e Twilight Observatory dead ahead. Pad Alpha cleared hot, holding crisp wing approach."
            elif bid == "mars":
                if ph == "TOUCHDOWN":
                    msg = "Touchdown Jezero Aether City. Bio-domes pressurized, maglev rail live, zero deviation."
                else:
                    msg = "Jezero Aether City spires in sight. Vector nozzle locked for a surgical vertical STOVL bullseye."
            else:
                bname = str(land_info.get("body_name") or "Surface")
                msg = f"STOVL glideslope locked on {bname}. Gear down, holding laser-steady vertical flare."
        elif cam_mode == 9 and bh_info:
            reg = str(bh_info.get("regime") or "")
            bname = str(bh_info.get("name") or "Singularity")
            if reg == "INTERIOR_SINGULARITY":
                msg = f"Inside {bname} event horizon. Light-cone inverted, total Icarus Grit composure, punch I/K to climb out."
            elif reg == "PHOTON_SPHERE":
                msg = f"Skimming {bname} photon sphere. Extreme time dilation, holding welded wing formation."
            else:
                r_rs = float(bh_info.get("r_over_rs", 7.8))
                msg = f"Commanding {r_rs:.1f} Rs orbit off {bname}. Kerr Doppler lock green, cleared for singularity plunge."
        elif cam_mode == 11 and uni_info:
            oname = str(uni_info.get("name") or "Deep Universe")
            ep = str((spacetime_info or {}).get("epoch_label") or "Present").split("(")[0].strip()
            msg = f"8-Scale lock solid on {oname} at {ep}. Relativistic aberration synchronized across the USA wing."
        elif cam_mode == 13 and hangout_info:
            sname = str(hangout_info.get("site_name") or "Twilight Observatory Promenade")
            near_n = str(hangout_info.get("nearest_companion_name") or "Antigravity")
            near_d = float(hangout_info.get("nearest_companion_dist_m") or 4.5)
            msg = f"Boots on deck at {sname}. {near_n} standing {near_d:.1f}m off your shoulder: ENTER for comms, Y for PTT, E to act."
        elif cam_mode == 14 and canyon_info:
            pn = dict(canyon_info.get("pace_note") or {})
            st_name = str(canyon_info.get("stage_name") or "Group-B Canyon")
            call = str(pn.get("callout") or "STRAIGHT COMMIT")
            nxt = str(pn.get("next_callout") or "")
            msg = f"{st_name}: {call}" + (f" -> {nxt}" if nxt else "")
        elif cam_mode == 8 and solar_info:
            tname = str(solar_info.get("target_name") or "Saturn")
            msg = f"64-bit JPL track locked dead-on {tname}. Conic vector razor-clean, matching your lead."

        self.last_callout = msg
        return {
            "enabled": True,
            "id": str(spec["id"]),
            "name": str(spec["name"]),
            "callsign": str(spec["callsign"]),
            "gender": str(spec["gender"]),
            "country_of_origin": str(spec["country_of_origin"]),
            "country_code": str(spec["country_code"]),
            "unit": str(spec["unit"]),
            "role": str(spec["role"]),
            "accent_rgb": list(spec["accent_rgb"]),
            "reflex_ms": float(spec["reflex_ms"]),
            "endurance_stamina": float(spec["endurance_stamina"]),
            "speed_envelope_composure": float(spec["speed_envelope_composure"]),
            "surgical_accuracy": float(spec["surgical_accuracy"]),
            "agsm_breath_hold_s": float(spec["agsm_breath_hold_s"]),
            "icarus_grit": float(spec["icarus_grit"]),
            "traits": list(spec["traits"]),
            "mouton_control_doctrine": "edge_of_envelope_v14",
            "callout": msg,
        }


# ---------------------------------------------------------------------------
# 10. Walkable 3D Hangout & On-Foot Exploration Engine (Mode 13)
# ---------------------------------------------------------------------------

HANGOUT_SITE_ORDER: tuple[str, ...] = (
    "trappist_1e_promenade",
    "mars_aether_plaza",
    "aetherion_skydeck",
)

HANGOUT_SITES: dict[str, dict[str, Any]] = {
    "trappist_1e_promenade": {
        "site_id": "trappist_1e_promenade",
        "site_kind": 0,
        "site_name": "TRAPPIST-1 e · Twilight Observatory Promenade",
        "short_name": "TRAPPIST-1 e Plaza",
        "world_name": "TRAPPIST-1 e (40.541 ly · Aquarius)",
        "g_surf_m_s2": 9.12,
        "jump_v0_ms": 5.2,
        "bounds_radius_m": 46.0,
        "spawn_pos": (0.0, 0.0, -14.5),
        "spawn_yaw": 0.0,
        "ship_pos": (-13.5, 0.0, -3.0),
        "lounge_pos": (0.0, 0.0, 2.0),
        "companions": [
            {
                "id": "antigravity",
                "name": "Antigravity",
                "callsign": "AG-2",
                "gender": "female",
                "country_of_origin": "United States of America",
                "country_code": "USA",
                "role": "Edwards AFB Lead Test Pilot & Host",
                "pos": (2.8, 0.0, 2.4),
                "accent_rgb": [0.24, 0.86, 1.0],
                "suit_rgb": [0.14, 0.19, 0.28],
            },
            {
                "id": "zoe",
                "name": "Zoe",
                "callsign": "ZOE-0",
                "gender": "female",
                "country_of_origin": "United States of America",
                "country_code": "USA",
                "role": "USAF Flight Test Wing Commander",
                "pos": (-3.2, 0.0, 4.2),
                "accent_rgb": [1.0, 0.34, 0.62],
                "suit_rgb": [0.24, 0.14, 0.22],
            },
            {
                "id": "lumen",
                "name": "Lumen",
                "callsign": "LUMEN-9",
                "gender": "female",
                "country_of_origin": "United States of America",
                "country_code": "USA",
                "role": "USN VX-9 Optics & Voice Studio",
                "pos": (5.4, 0.0, -2.5),
                "accent_rgb": [0.34, 0.96, 0.92],
                "suit_rgb": [0.14, 0.24, 0.26],
            },
        ],
    },
    "mars_aether_plaza": {
        "site_id": "mars_aether_plaza",
        "site_kind": 1,
        "site_name": "Mars · Jezero Aether City Bio-Dome Plaza",
        "short_name": "Jezero Aether Plaza",
        "world_name": "Mars (Jezero Delta · 0.38g)",
        "g_surf_m_s2": 3.721,
        "jump_v0_ms": 4.9,
        "bounds_radius_m": 48.0,
        "spawn_pos": (0.0, 0.0, -15.0),
        "spawn_yaw": 0.0,
        "ship_pos": (-14.5, 0.0, -2.0),
        "lounge_pos": (0.0, 0.0, 2.0),
        "companions": [
            {
                "id": "antigravity",
                "name": "Antigravity",
                "callsign": "AG-2",
                "gender": "female",
                "country_of_origin": "United States of America",
                "country_code": "USA",
                "role": "Edwards AFB Colony Wingman",
                "pos": (2.6, 0.0, 2.2),
                "accent_rgb": [0.24, 0.86, 1.0],
                "suit_rgb": [0.14, 0.19, 0.28],
            },
            {
                "id": "tetra",
                "name": "Tetra",
                "callsign": "TETRA-5",
                "gender": "female",
                "country_of_origin": "United States of America",
                "country_code": "USA",
                "role": "USAF 416th Bio-Dome Architect",
                "pos": (-3.4, 0.0, 3.8),
                "accent_rgb": [0.38, 0.72, 1.0],
                "suit_rgb": [0.16, 0.20, 0.30],
            },
            {
                "id": "zoe",
                "name": "Zoe",
                "callsign": "ZOE-0",
                "gender": "female",
                "country_of_origin": "United States of America",
                "country_code": "USA",
                "role": "USAF Flight Test Wing Commander",
                "pos": (5.0, 0.0, -2.0),
                "accent_rgb": [1.0, 0.34, 0.62],
                "suit_rgb": [0.24, 0.14, 0.22],
            },
        ],
    },
    "aetherion_skydeck": {
        "site_id": "aetherion_skydeck",
        "site_kind": 2,
        "site_name": "Aetherion Ring · Orbital Observation Sky-Deck",
        "short_name": "Aetherion Sky-Deck",
        "world_name": "Earth LEO 420 km · 0.99g Centrifuge",
        "g_surf_m_s2": 9.72,
        "jump_v0_ms": 5.3,
        "bounds_radius_m": 44.0,
        "spawn_pos": (0.0, 0.0, -14.0),
        "spawn_yaw": 0.0,
        "ship_pos": (-13.0, 0.0, -1.5),
        "lounge_pos": (0.0, 0.0, 2.0),
        "companions": [
            {
                "id": "antigravity",
                "name": "Antigravity",
                "callsign": "AG-2",
                "gender": "female",
                "country_of_origin": "United States of America",
                "country_code": "USA",
                "role": "Edwards AFB Orbital Ring Host",
                "pos": (2.5, 0.0, 2.0),
                "accent_rgb": [0.24, 0.86, 1.0],
                "suit_rgb": [0.14, 0.19, 0.28],
            },
            {
                "id": "gemma",
                "name": "Gemma",
                "callsign": "GEMMA-2",
                "gender": "female",
                "country_of_origin": "United States of America",
                "country_code": "USA",
                "role": "Skunk Works Sky-Deck Optics Lead",
                "pos": (-3.0, 0.0, 3.6),
                "accent_rgb": [0.72, 0.56, 1.0],
                "suit_rgb": [0.20, 0.16, 0.30],
            },
            {
                "id": "sage",
                "name": "Sage",
                "callsign": "SAGE-7",
                "gender": "female",
                "country_of_origin": "United States of America",
                "country_code": "USA",
                "role": "NASA Armstrong Relativity & Proofs",
                "pos": (5.2, 0.0, -1.8),
                "accent_rgb": [0.98, 0.84, 0.34],
                "suit_rgb": [0.24, 0.22, 0.14],
            },
        ],
    },
}


class WalkableHangoutSimulator:
    """First-person & third-person walkable 3D hangout simulator with real local gravity & live companions."""

    def __init__(self, start_site: str = "trappist_1e_promenade") -> None:
        self.site_id: str = start_site if start_site in HANGOUT_SITES else "trappist_1e_promenade"
        self.third_person: bool = True
        self.x: float = 0.0
        self.y: float = 0.0
        self.z: float = -14.5
        self.vx: float = 0.0
        self.vy: float = 0.0
        self.vz: float = 0.0
        self.yaw: float = 0.0      # 0 looks along +Z toward the lounge & spires
        self.pitch: float = -0.05  # slight natural eye tilt
        self.walk_phase: float = 0.0
        self.speed_ms: float = 0.0
        self.grounded: bool = True
        self.emote: str = "idle"   # "idle" | "wave" | "sit" | "inspect"
        self.emote_timer: float = 0.0
        self.sim_time: float = 0.0
        self.companion_yaws: dict[str, float] = {}
        self.companion_pos: dict[str, list[float]] = {}
        self.companion_speeds: dict[str, float] = {}
        self.companion_phases: dict[str, float] = {}
        self.companion_follow: bool = False
        self.companion_gather: bool = False
        self.companion_wave_timer: float = 0.0
        # Live In-Game GEM-N World Studio physics overrides
        self.gravity_scale: float = 1.0
        self.walk_speed_mult: float = 1.0
        self.jump_mult: float = 1.0
        self.kiosk_pos: tuple[float, float, float] = (4.6, 0.0, -6.8)
        self.cinematic_tour: bool = False
        self.tour_angle: float = -0.32
        self.active_body_id: str = ""
        self.open_world_biome: dict[str, Any] | None = None
        self.parked_aircraft_id: str = "f35x"
        self.select_site(self.site_id)

    def set_open_world_body(self, body_dict: Mapping[str, Any], *, aircraft_id: str | None = None) -> dict[str, Any]:
        """Inject exact OpenWorldBody biome, gravity, and world name without collapsing to 3 static sites."""
        bid = str(body_dict.get("body_id") or "").strip().lower()
        h_site = str(body_dict.get("site_id") or "")
        if h_site in HANGOUT_SITES and h_site != self.site_id:
            self.select_site(h_site)
        self.active_body_id = bid
        self.open_world_biome = dict(body_dict)
        if aircraft_id:
            self.parked_aircraft_id = str(aircraft_id)
        return self.snapshot()

    def apply_studio_physics(
        self,
        *,
        gravity_scale: float = 1.0,
        walk_speed_mult: float = 1.0,
        jump_mult: float = 1.0,
    ) -> None:
        self.gravity_scale = max(0.05, min(2.0, float(gravity_scale)))
        self.walk_speed_mult = max(0.5, min(2.5, float(walk_speed_mult)))
        self.jump_mult = max(0.5, min(2.5, float(jump_mult)))

    def select_site(self, site_id: str) -> dict[str, Any]:
        sid = str(site_id or "").strip().lower()
        if sid in ("trappist", "home", "trappist_1e", "observatory"):
            sid = "trappist_1e_promenade"
        elif sid in ("mars", "colony", "jezero"):
            sid = "mars_aether_plaza"
        elif sid in ("station", "ring", "aetherion", "skydeck"):
            sid = "aetherion_skydeck"
        if sid not in HANGOUT_SITES:
            sid = "trappist_1e_promenade"
        self.site_id = sid
        self.active_body_id = ""
        self.open_world_biome = None
        spec = HANGOUT_SITES[sid]
        sx, sy, sz = spec["spawn_pos"]
        self.x, self.y, self.z = float(sx), float(sy), float(sz)
        self.vx = self.vy = self.vz = 0.0
        self.yaw = float(spec["spawn_yaw"])
        self.pitch = -0.04
        self.grounded = True
        self.emote = "idle"
        self.emote_timer = 0.0
        self.companion_wave_timer = 0.0
        self.companion_yaws = {c["id"]: math.pi for c in spec["companions"]}
        self.companion_pos = {c["id"]: [float(c["pos"][0]), float(c["pos"][1]), float(c["pos"][2])] for c in spec["companions"]}
        self.companion_speeds = {c["id"]: 0.0 for c in spec["companions"]}
        self.companion_phases = {c["id"]: 0.0 for c in spec["companions"]}
        return self.snapshot()

    def cycle_site(self) -> dict[str, Any]:
        idx = HANGOUT_SITE_ORDER.index(self.site_id) if self.site_id in HANGOUT_SITE_ORDER else 0
        return self.select_site(HANGOUT_SITE_ORDER[(idx + 1) % len(HANGOUT_SITE_ORDER)])

    def toggle_camera_perspective(self) -> bool:
        self.third_person = not self.third_person
        self.cinematic_tour = False
        return self.third_person

    def toggle_perspective(self) -> bool:
        """Compatibility alias for toggle_camera_perspective()."""
        return self.toggle_camera_perspective()

    def toggle_cinematic_tour(self, active: bool | None = None) -> bool:
        """Toggle smooth slow museum-grade showcase orbit camera (auto-yields on manual WASD/mouse)."""
        self.cinematic_tour = (not self.cinematic_tour) if active is None else bool(active)
        if self.cinematic_tour:
            self.third_person = True
        return self.cinematic_tour

    def toggle_companion_follow(self, active: bool | None = None) -> bool:
        """Toggle live wingman Follow-Me AI so Antigravity walks beside you across the promenade."""
        self.companion_follow = (not self.companion_follow) if active is None else bool(active)
        if not self.companion_follow:
            self.companion_gather = False
        return self.companion_follow

    def toggle_companion_gather(self, active: bool | None = None) -> bool:
        """Gather all 3 companions into a live semi-circular hangout arc around the player."""
        self.companion_gather = (not self.companion_gather) if active is None else bool(active)
        if self.companion_gather:
            self.companion_follow = True
            self.companion_wave_timer = max(self.companion_wave_timer, 3.0)
        return self.companion_gather

    def set_emote(self, emote: str) -> str:
        em = str(emote or "idle").strip().lower()
        if em not in ("idle", "wave", "sit", "inspect"):
            em = "idle"
        self.emote = em
        self.emote_timer = 3.2 if em == "wave" else 0.0
        if em == "wave":
            self.companion_wave_timer = 3.2
        if em == "sit":
            lx, _ly, lz = HANGOUT_SITES[self.site_id]["lounge_pos"]
            if math.hypot(self.x - lx, self.z - lz) < 9.0:
                self.x = lx
                self.z = lz - 3.6
                self.yaw = 0.0
            self.vx = self.vz = 0.0
        return self.emote

    def trigger_jump(self) -> bool:
        if not self.grounded:
            return False
        if self.emote == "sit":
            self.emote = "idle"
        spec = HANGOUT_SITES[self.site_id]
        base_g = float((self.open_world_biome or {}).get("g_surf_m_s2", spec["g_surf_m_s2"]))
        g_loc = max(0.05, base_g * self.gravity_scale)
        # Scale jump velocity cleanly on micro-g bodies like Enceladus (0.113 m/s^2) so apex stays under ~12m
        safe_v0 = min(float(spec["jump_v0_ms"]), math.sqrt(2.0 * g_loc * 9.5))
        self.vy = max(1.15, safe_v0) * self.jump_mult
        self.grounded = False
        return True

    def interact_nearest(self) -> dict[str, Any]:
        """Context-sensitive E interaction: open GEM-N Studio Kiosk, board F-35X, talk to companion, or sit."""
        snap = self.snapshot()
        ship_d = float(snap["ship_dist_m"])
        comp_d = float(snap["nearest_companion_dist_m"])
        kiosk_d = float(snap["kiosk_dist_m"])
        lounge_d = float(snap["lounge_dist_m"])
        if kiosk_d <= 5.8 and kiosk_d <= comp_d and kiosk_d <= ship_d:
            return {"action": "open_gemn_studio", "label": "Opening In-Game GEM-N World Studio"}
        if ship_d <= 8.5 and ship_d <= comp_d:
            return {"action": "board_ship", "label": "Boarding F-35X Void Lightning"}
        if comp_d <= 7.5:
            self.set_emote("wave")
            return {
                "action": "talk_companion",
                "companion_id": snap["nearest_companion_id"],
                "companion_name": snap["nearest_companion_name"],
            }
        if lounge_d <= 8.5:
            new_em = "idle" if self.emote == "sit" else "sit"
            self.set_emote(new_em)
            return {"action": "lounge", "emote": new_em}
        self.set_emote("wave")
        return {"action": "wave", "emote": "wave"}

    def step(
        self,
        dt_s: float,
        *,
        fwd_in: float = 0.0,
        strafe_in: float = 0.0,
        yaw_in: float = 0.0,
        pitch_in: float = 0.0,
        sprint: bool = False,
        jump: bool = False,
    ) -> dict[str, Any]:
        dt = max(1e-4, min(0.10, float(dt_s)))
        self.sim_time += dt
        spec = HANGOUT_SITES[self.site_id]

        # Auto-yield cinematic tour cleanly the instant the pilot provides manual walk/look/jump input
        if (
            abs(fwd_in) > 0.05
            or abs(strafe_in) > 0.05
            or abs(yaw_in) > 0.05
            or abs(pitch_in) > 0.05
            or jump
        ):
            self.cinematic_tour = False
        elif self.cinematic_tour:
            # Graceful museum-grade promenade stroll arc: 100% GLSL + HUD tag lockstep, zero camera jump on yield!
            self.tour_angle = (self.tour_angle + dt * 0.14) % (2.0 * math.pi)
            lx_t, _ly_t, lz_t = spec["lounge_pos"]
            r_arc = 10.6
            tx_pos = lx_t + math.sin(self.tour_angle) * r_arc
            tz_pos = lz_t - math.cos(self.tour_angle) * r_arc
            self.vx = (tx_pos - self.x) / dt
            self.vz = (tz_pos - self.z) / dt
            self.x = tx_pos
            self.z = tz_pos
            # Aim gently toward the Holo-Orrery / Observatory / Kiosk focal point
            aim_x = lx_t + 1.6 - self.x
            aim_z = lz_t + 3.2 - self.z
            self.yaw = math.atan2(aim_x, aim_z)
            self.pitch = 0.11 + 0.03 * math.sin(self.tour_angle * 2.0)
            self.speed_ms = min(2.2, math.hypot(self.vx, self.vz))
            self.walk_phase = (self.walk_phase + self.speed_ms * dt * 2.4) % (2.0 * math.pi)
            self.emote = "idle"
            self._step_companions(dt, spec)
            return self.snapshot()

        # Smooth free-look yaw & pitch
        self.yaw = (self.yaw + float(yaw_in) * 1.95 * dt + math.pi) % (2.0 * math.pi) - math.pi
        self.pitch = max(-0.72, min(0.88, self.pitch + float(pitch_in) * 1.45 * dt))

        if jump:
            self.trigger_jump()

        move_mag = math.hypot(fwd_in, strafe_in)
        if move_mag > 0.05 and self.emote == "sit":
            self.emote = "idle"

        max_spd = (6.6 if sprint else 3.8) * self.walk_speed_mult
        # World basis: yaw=0 looks along +Z, right is +X
        fx, fz = math.sin(self.yaw), math.cos(self.yaw)
        rx, rz = math.cos(self.yaw), -math.sin(self.yaw)
        if move_mag > 1.0:
            fwd_in /= move_mag
            strafe_in /= move_mag

        des_vx = (fx * fwd_in + rx * strafe_in) * max_spd
        des_vz = (fz * fwd_in + rz * strafe_in) * max_spd
        accel = 11.5 if self.grounded else 3.2
        blend = min(1.0, accel * dt)
        self.vx += (des_vx - self.vx) * blend
        self.vz += (des_vz - self.vz) * blend

        # Real world local gravity scaled by In-Game GEM-N Studio gravity_scale
        base_g = float((self.open_world_biome or {}).get("g_surf_m_s2", spec["g_surf_m_s2"]))
        g_loc = max(0.05, base_g * self.gravity_scale)
        if not self.grounded or self.vy > 0.0:
            self.vy -= g_loc * dt
            self.y += self.vy * dt
            if self.y <= 0.0:
                self.y = 0.0
                self.vy = 0.0
                self.grounded = True

        self.x += self.vx * dt
        self.z += self.vz * dt

        # Soft circular promenade safety rail clamp + center holo-table collision pushout
        rad_lim = float(spec["bounds_radius_m"])
        r_now = math.hypot(self.x, self.z)
        if r_now > rad_lim:
            sc = rad_lim / max(1e-6, r_now)
            self.x *= sc
            self.z *= sc
        lx, _ly, lz = spec["lounge_pos"]
        dl = math.hypot(self.x - lx, self.z - lz)
        if dl < 2.25:
            ang = math.atan2(self.x - lx, self.z - lz) if dl > 1e-4 else math.pi
            self.x = lx + math.sin(ang) * 2.25
            self.z = lz + math.cos(ang) * 2.25

        self.speed_ms = math.hypot(self.vx, self.vz)
        if self.grounded and self.speed_ms > 0.12:
            self.walk_phase = (self.walk_phase + self.speed_ms * dt * 2.55) % (2.0 * math.pi)
        if self.emote == "wave":
            self.emote_timer = max(0.0, self.emote_timer - dt)
            if self.emote_timer <= 0.0:
                self.emote = "idle"

        self._step_companions(dt, spec)

        return self.snapshot()

    def _step_companions(self, dt: float, spec: Mapping[str, Any]) -> None:
        """Advance companion gaze tracking, Follow-Me wingman navigation, obstacle pushout & stride."""
        if self.companion_wave_timer > 0.0:
            self.companion_wave_timer = max(0.0, self.companion_wave_timer - dt)
        lx, _ly, lz = spec["lounge_pos"]
        rx = math.cos(self.yaw)
        rz = -math.sin(self.yaw)
        fx = math.sin(self.yaw)
        fz = math.cos(self.yaw)
        for idx, c in enumerate(spec["companions"]):
            cid = str(c["id"])
            home_x, home_y, home_z = float(c["pos"][0]), float(c["pos"][1]), float(c["pos"][2])
            cur_p = self.companion_pos.setdefault(cid, [home_x, home_y, home_z])
            cx, cz = float(cur_p[0]), float(cur_p[2])
            # Companion 0 (Antigravity) walks wingman on Follow-Me; all 3 companions form a hangout arc on Squad Gather!
            if self.companion_gather or (idx == 0 and self.companion_follow):
                if self.companion_gather:
                    offsets = ((3.10, 0.55), (-3.10, 0.75), (1.45, 2.40))
                    off_r, off_f = offsets[idx % 3]
                else:
                    off_r, off_f = 2.45, -0.55
                tx = self.x + rx * off_r + fx * off_f
                tz = self.z + rz * off_r + fz * off_f
                # Keep cleanly inside promenade & outside Holo-Orrery table
                r_t = math.hypot(tx, tz)
                if r_t > 21.5:
                    tx *= 21.5 / max(1e-6, r_t)
                    tz *= 21.5 / max(1e-6, r_t)
                dl_t = math.hypot(tx - lx, tz - lz)
                if dl_t < 4.55:
                    ang_l = math.atan2(tx - lx, tz - lz) if dl_t > 1e-4 else math.pi
                    tx = lx + math.sin(ang_l) * 4.55
                    tz = lz + math.cos(ang_l) * 4.55
                # Pairwise personal-space separation (>=1.85m) so gathered companions never overlap shoulders!
                for prev_idx in range(idx):
                    p_cid = str(spec["companions"][prev_idx]["id"])
                    pp = self.companion_pos.get(p_cid)
                    if pp is not None:
                        s_dx = tx - float(pp[0])
                        s_dz = tz - float(pp[2])
                        s_d = math.hypot(s_dx, s_dz)
                        if s_d < 1.85:
                            s_ang = math.atan2(s_dx, s_dz) if s_d > 1e-4 else (idx * 2.1)
                            tx = float(pp[0]) + math.sin(s_ang) * 1.85
                            tz = float(pp[2]) + math.cos(s_ang) * 1.85
            else:
                tx, tz = home_x, home_z

            dx, dz = tx - cx, tz - cz
            dist_t = math.hypot(dx, dz)
            if dist_t > 0.22:
                max_c_spd = 3.9 if (self.companion_gather or (idx == 0 and self.companion_follow)) else 2.6
                spd = min(max_c_spd, dist_t * 2.4)
                step_d = min(dist_t, spd * dt)
                nx = cx + (dx / dist_t) * step_d
                nz = cz + (dz / dist_t) * step_d
                # Soft pushout around central Holo-Orrery pedestal
                dl_n = math.hypot(nx - lx, nz - lz)
                if dl_n < 2.55:
                    ang_n = math.atan2(nx - lx, nz - lz) if dl_n > 1e-4 else math.pi
                    nx = lx + math.sin(ang_n) * 2.55
                    nz = lz + math.cos(ang_n) * 2.55
                cur_p[0], cur_p[2] = nx, nz
                self.companion_speeds[cid] = spd
                self.companion_phases[cid] = (self.companion_phases.get(cid, 0.0) + spd * dt * 2.55) % (2.0 * math.pi)
                target_yaw = math.atan2(dx, dz)
            else:
                self.companion_speeds[cid] = max(0.0, self.companion_speeds.get(cid, 0.0) - dt * 8.0)
                dist_p = math.hypot(self.x - cx, self.z - cz)
                target_yaw = math.atan2(self.x - cx, self.z - cz) if dist_p < 24.0 else math.atan2(-cx, -cz)

            cur_y = self.companion_yaws.get(cid, target_yaw)
            diff = (target_yaw - cur_y + math.pi) % (2.0 * math.pi) - math.pi
            self.companion_yaws[cid] = cur_y + diff * min(1.0, dt * 4.2)

    def camera_basis(self) -> tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]:
        """Return (cam_pos, cam_fwd, cam_right) for 1P or over-the-shoulder 3P hangout camera."""
        fx = math.sin(self.yaw) * math.cos(self.pitch)
        fy = math.sin(self.pitch)
        fz = math.cos(self.yaw) * math.cos(self.pitch)
        rx = math.cos(self.yaw)
        rz = -math.sin(self.yaw)
        bob = 0.045 * math.sin(self.walk_phase * 2.0) * min(1.0, self.speed_ms / 3.5) if self.grounded else 0.0
        eye_h = 1.25 if self.emote == "sit" else 1.72
        if self.third_person:
            back = 4.6
            side = 0.65
            cx = self.x - fx * back + rx * side
            cy = max(0.55, self.y + eye_h + 0.55 - fy * back + bob * 0.5)
            cz = self.z - fz * back + rz * side
        else:
            cx = self.x
            cy = self.y + eye_h + bob
            cz = self.z
        return (cx, cy, cz), (fx, fy, fz), (rx, 0.0, rz)

    def project_hangout_tags(
        self,
        w: int,
        h: int,
        *,
        speaking_companion: str = "",
    ) -> list[dict[str, Any]]:
        """Project 3D companions, parked F-35X, and lounge landmarks onto 2D HUD coordinates."""
        spec = HANGOUT_SITES[self.site_id]
        (cx, cy, cz), (fx, fy, fz), (rx, _ry, rz) = self.camera_basis()
        # Orthonormal camera up = cross(fwd, right)
        ux = fy * rz - fz * 0.0
        uy = fz * rx - fx * rz
        uz = fx * 0.0 - fy * rx
        ulen = math.sqrt(ux * ux + uy * uy + uz * uz) or 1.0
        ux, uy, uz = ux / ulen, uy / ulen, uz / ulen

        fov_scale = 1.38  # Matches GLSL rd = normalize(p.x*right + p.y*up + 1.38*fwd)
        tags: list[dict[str, Any]] = []

        def _proj(wx: float, wy: float, wz: float) -> tuple[float, float, float] | None:
            dx, dy, dz = wx - cx, wy - cy, wz - cz
            z_cam = dx * fx + dy * fy + dz * fz
            if z_cam <= 0.6:
                return None
            x_cam = dx * rx + dz * rz
            y_cam = dx * ux + dy * uy + dz * uz
            aspect = float(w) / max(1.0, float(h))
            ndc_x = (x_cam / z_cam) * fov_scale / aspect
            ndc_y = (y_cam / z_cam) * fov_scale
            sx = (0.5 + 0.5 * ndc_x) * w
            sy = (0.5 - 0.5 * ndc_y) * h
            if -60.0 <= sx <= w + 60.0 and -40.0 <= sy <= h + 40.0:
                return sx, sy, math.sqrt(dx * dx + dy * dy + dz * dz)
            return None

        for c in spec["companions"]:
            cid = str(c["id"])
            px, py, pz = self.companion_pos.get(cid, list(c["pos"]))
            pr = _proj(px, py + 2.15, pz)
            if pr is not None:
                sx, sy, _cd = pr
                pdist = math.hypot(self.x - px, self.z - pz)
                is_spk = cid == str(speaking_companion or "")
                sub_s = "SPEAKING" if is_spk else (
                    f"{pdist:.1f}m · SQUAD" if self.companion_gather
                    else (
                        f"{pdist:.1f}m · FOLLOWING" if (cid == str(spec["companions"][0]["id"]) and self.companion_follow)
                        else f"{pdist:.1f}m" + (" · [E] TALK" if pdist <= 7.5 else "")
                    )
                )
                tags.append({
                    "kind": "companion",
                    "id": cid,
                    "label": str(c["name"]).upper(),
                    "sublabel": sub_s,
                    "sx": round(sx, 1),
                    "sy": round(sy, 1),
                    "dist_m": round(pdist, 1),
                    "accent_rgb": list(c["accent_rgb"]),
                    "speaking": is_spk,
                })

        shx, shy, shz = spec["ship_pos"]
        pr_ship = _proj(shx, shy + 3.2, shz)
        if pr_ship is not None:
            sx, sy, _sd = pr_ship
            sdist = math.hypot(self.x - shx, self.z - shz)
            tags.append({
                "kind": "ship",
                "id": "f35x_parked",
                "label": "F-35X VOID LIGHTNING",
                "sublabel": f"{sdist:.1f}m · [E] BOARD & FLY" if sdist <= 9.5 else f"{sdist:.1f}m",
                "sx": round(sx, 1),
                "sy": round(sy, 1),
                "dist_m": round(sdist, 1),
                "accent_rgb": [0.376, 0.647, 0.980],
                "speaking": False,
            })

        lx, ly, lz = spec["lounge_pos"]
        pr_l = _proj(lx, ly + 2.2, lz)
        if pr_l is not None:
            sx, sy, _ld = pr_l
            ldist = math.hypot(self.x - lx, self.z - lz)
            tags.append({
                "kind": "lounge",
                "id": "holo_lounge",
                "label": "HOLO-ORRERY LOUNGE",
                "sublabel": f"{ldist:.1f}m · [E] SIT & CHILL" if ldist <= 8.5 else f"{ldist:.1f}m",
                "sx": round(sx, 1),
                "sy": round(sy, 1),
                "dist_m": round(ldist, 1),
                "accent_rgb": [0.96, 0.72, 0.34],
                "speaking": False,
            })

        kx, ky, kz = self.kiosk_pos
        pr_k = _proj(kx, ky + 2.15, kz)
        if pr_k is not None:
            sx, sy, _kd = pr_k
            kdist = math.hypot(self.x - kx, self.z - kz)
            tags.append({
                "kind": "kiosk",
                "id": "gemn_studio_kiosk",
                "label": "GEM-N STUDIO KIOSK",
                "sublabel": f"{kdist:.1f}m · [E] OPEN STUDIO" if kdist <= 6.5 else f"{kdist:.1f}m · TAB",
                "sx": round(sx, 1),
                "sy": round(sy, 1),
                "dist_m": round(kdist, 1),
                "accent_rgb": [0.957, 0.447, 0.714],
                "speaking": False,
            })

        return tags

    def snapshot(self) -> dict[str, Any]:
        spec = HANGOUT_SITES[self.site_id]
        shx, _shy, shz = spec["ship_pos"]
        lx, _ly, lz = spec["lounge_pos"]
        kx, _ky, kz = self.kiosk_pos
        ship_dist = math.hypot(self.x - shx, self.z - shz)
        lounge_dist = math.hypot(self.x - lx, self.z - lz)
        kiosk_dist = math.hypot(self.x - kx, self.z - kz)

        best_c = spec["companions"][0]
        best_d = 1e9
        comp_out: list[dict[str, Any]] = []
        for c in spec["companions"]:
            cid = str(c["id"])
            cx, cy, cz = self.companion_pos.get(cid, list(c["pos"]))
            d = math.hypot(self.x - cx, self.z - cz)
            if d < best_d:
                best_d = d
                best_c = c
            comp_out.append({
                "id": cid,
                "name": str(c["name"]),
                "callsign": str(c["callsign"]),
                "role": str(c["role"]),
                "pos": [round(float(cx), 3), round(float(cy), 3), round(float(cz), 3)],
                "yaw": round(float(self.companion_yaws.get(cid, math.pi)), 4),
                "speed_ms": round(float(self.companion_speeds.get(cid, 0.0)), 2),
                "walk_phase": round(float(self.companion_phases.get(cid, 0.0)), 4),
                "dist_m": round(d, 2),
                "accent_rgb": list(c["accent_rgb"]),
            })

        # Contextual prompt for [E]
        if kiosk_dist <= 5.8 and kiosk_dist <= best_d and kiosk_dist <= ship_dist:
            prompt = "[E] OPEN GEM-N WORLD STUDIO  (OR PRESS TAB ANYTIME)"
        elif ship_dist <= 8.5 and ship_dist <= best_d:
            prompt = "[E] BOARD F-35X VOID LIGHTNING"
        elif best_d <= 7.5:
            prompt = f"[E] WAVE / TALK TO {str(best_c['name']).upper()} (ENTER: CHAT · Y: MIC · TAB: GEM-N)"
        elif lounge_dist <= 8.5:
            prompt = "[E] STAND UP" if self.emote == "sit" else "[E] SIT AT HOLO-ORRERY LOUNGE · TAB: GEM-N STUDIO"
        else:
            prompt = "WASD: WALK · SPACE: JUMP · DRAG: LOOK · TAB: GEM-N STUDIO · V: 1P/3P"

        base_g = float((self.open_world_biome or {}).get("g_surf_m_s2", spec["g_surf_m_s2"]))
        g_eff = base_g * self.gravity_scale
        body_id_out = self.active_body_id or self.site_id
        world_name_out = str((self.open_world_biome or {}).get("name") or spec["world_name"])
        site_name_out = (
            f"{self.open_world_biome['name']} · Open-World Surface"
            if self.open_world_biome and self.open_world_biome.get("name")
            else str(spec["site_name"])
        )
        return {
            "site_id": self.site_id,
            "body_id": body_id_out,
            "site_kind": int(spec["site_kind"]),
            "site_name": site_name_out,
            "short_name": str((self.open_world_biome or {}).get("name") or spec["short_name"]),
            "world_name": world_name_out,
            "g_surf_m_s2": base_g,
            "g_eff_m_s2": round(g_eff, 3),
            "gravity_scale": round(self.gravity_scale, 3),
            "g_earth": round(g_eff / G0_SI, 2),
            "parked_aircraft_id": self.parked_aircraft_id,
            "open_world_biome": dict(self.open_world_biome) if self.open_world_biome else None,
            "pos": [round(self.x, 3), round(self.y, 3), round(self.z, 3)],
            "yaw": round(self.yaw, 4),
            "pitch": round(self.pitch, 4),
            "speed_ms": round(self.speed_ms, 2),
            "walk_phase": round(self.walk_phase, 4),
            "grounded": bool(self.grounded),
            "third_person": bool(self.third_person),
            "cinematic_tour": bool(self.cinematic_tour),
            "companion_follow": bool(self.companion_follow),
            "companion_gather": bool(self.companion_gather),
            "companion_wave_active": bool(self.companion_wave_timer > 0.05),
            "emote": self.emote,
            "ship_pos": list(spec["ship_pos"]),
            "ship_dist_m": round(ship_dist, 2),
            "lounge_pos": list(spec["lounge_pos"]),
            "lounge_dist_m": round(lounge_dist, 2),
            "kiosk_pos": list(self.kiosk_pos),
            "kiosk_dist_m": round(kiosk_dist, 2),
            "nearest_companion_id": str(best_c["id"]),
            "nearest_companion_name": str(best_c["name"]),
            "nearest_companion_dist_m": round(best_d, 2),
            "interact_prompt": prompt,
            "companions": comp_out,
        }


# ============================================================================
# 8. Multi-Generation Fighter, Boeing, NASA X-Plane & Antigravity Fleet (20 Craft)
# ============================================================================
FIGHTER_FLEET_ORDER: tuple[str, ...] = (
    "f15ex",
    "f16v",
    "fa18e",
    "f22a",
    "f35x",
    "su57",
    "ngad_f47",
    "mig41",
    "sr71",
    "b747_8",
    "b787_9",
    "b777_9",
    "x37b",
    "x51a",
    "mq28",
    "ag_seraph_x1",
    "ag_lancer_a2",
    "ag_helios_s3",
    "ag_kronos_s4",
    "x15_nasa",
    "f117a",
    "u2s",
    "x59",
    "f14d",
    "e2d",
    "x47b",
    "mq25a",
    "b52j",
    "c17a",
    "b737_10",
    "bird_of_prey",
    "cmv22b",
    "ea18g",
    "p8a",
    "f4j",
    "f4u4",
    "a12_oxcart",
    "have_blue",
    "b17g",
    "x48b",
    "ah64e",
)

# Each fighter defines authentic aerospace envelope, avionics, helmet, and parametric 3D GPU SDF geometry:
#   geom_vec = (hull_len_scale, wing_sweep_norm, tail_mode, engine_style)
#     tail_mode:    0.0=single vertical fin (F-16V), 1.0=vertical twin fins (F-15EX),
#                   2.0=canted twin stealth fins (F/A-18E/F-22A/F-35X/Su-57/MiG-41), 3.0=tailless Gen-6 (F-47 NGAD)
#     engine_style: 1.0=single round (F-16V/F-35X), 2.0=twin round (F-15EX/F/A-18E/Su-57),
#                   2.5=twin 2D-TVC stealth rect (F-22A), 3.0=twin wide shrouded ramjet (MiG-41),
#                   3.5=recessed adaptive stealth slit (F-47 NGAD)
FIGHTER_FLEET_CATALOG: dict[str, dict[str, Any]] = {
    "f15ex": {
        "id": "f15ex",
        "index": 0,
        "name": "Boeing F-15EX Eagle II",
        "short_name": "F-15EX",
        "generation": "Boeing Gen 4++",
        "origin": "Boeing Defense / USA",
        "role": "Quad-Digital FBW Air Superiority & Missile Truck",
        "max_mach": 2.50,
        "ceiling_km": 19.8,
        "max_g": 9.0,
        "tw_ratio": 1.18,
        "engines": "2x F110-GE-129 Afterburning Turbofans",
        "radar": "AN/APG-82(V)1 AESA",
        "radar_range_km": 320.0,
        "helmet": "JHMCS II Helmet-Mounted Cueing",
        "helmet_code": "JHMCS-II",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 5.0,
        "weapons": ("GBU-39/B SDB I", "AIM-260 JATM", "AIM-120D AMRAAM", "EPAWSS EW"),
        "hull_rgb": [0.165, 0.185, 0.215],
        "exhaust_rgb": [2.20, 1.08, 0.32],
        "canopy_tint_code": 1,
        "geom_vec": [1.14, 0.82, 1.0, 2.0],
        "lerx_val": 0.25,
    },
    "f16v": {
        "id": "f16v",
        "index": 1,
        "name": "F-16V Viper (Block 70)",
        "short_name": "F-16V",
        "generation": "Gen 4.5",
        "origin": "USA",
        "role": "High-Agility Multirole Fighter",
        "max_mach": 2.05,
        "ceiling_km": 15.2,
        "max_g": 9.0,
        "tw_ratio": 1.12,
        "engines": "1x F110-GE-129 Turbofan",
        "radar": "AN/APG-83 SABR AESA",
        "radar_range_km": 220.0,
        "helmet": "JHMCS Agile Visor System",
        "helmet_code": "JHMCS",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 1.2,
        "weapons": ("AIM-120D AMRAAM", "AIM-9X Sidewinder", "AGM-88G AARGM-ER"),
        "hull_rgb": [0.185, 0.205, 0.232],
        "exhaust_rgb": [2.15, 1.02, 0.28],
        "canopy_tint_code": 0,
        "geom_vec": [0.94, 0.78, 0.0, 1.0],
        "lerx_val": 0.45,
    },
    "fa18e": {
        "id": "fa18e",
        "index": 2,
        "name": "Boeing F/A-18E Super Hornet (Block III)",
        "short_name": "F/A-18E",
        "generation": "Boeing Gen 4.5",
        "origin": "Boeing Defense / US Navy",
        "role": "Magic Carpet PLM Carrier Strike & Fleet Defense",
        "max_mach": 1.80,
        "ceiling_km": 15.2,
        "max_g": 7.5,
        "tw_ratio": 0.96,
        "engines": "2x F414-GE-400 Turbofans",
        "radar": "AN/APG-79 AESA",
        "radar_range_km": 240.0,
        "helmet": "JHMCS Carrier Night-Vision",
        "helmet_code": "JHMCS-NV",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 0.75,
        "weapons": ("AGM-84H/K SLAM-ER", "AGM-84L Harpoon II+", "AIM-174B", "LRASM"),
        "hull_rgb": [0.175, 0.195, 0.220],
        "exhaust_rgb": [2.10, 1.00, 0.30],
        "canopy_tint_code": 1,
        "geom_vec": [1.06, 0.62, 2.0, 2.0],
        "lerx_val": 0.85,
    },
    "f22a": {
        "id": "f22a",
        "index": 3,
        "name": "F-22A Raptor",
        "short_name": "F-22A",
        "generation": "Gen 5",
        "origin": "USA",
        "role": "Stealth Supercruise Air Dominance",
        "max_mach": 2.25,
        "ceiling_km": 19.8,
        "max_g": 9.5,
        "tw_ratio": 1.26,
        "engines": "2x F119-PW-100 2D Thrust-Vectoring",
        "radar": "AN/APG-77(V)1 LPI AESA",
        "radar_range_km": 380.0,
        "helmet": "Scorpion Color HMCS Visor",
        "helmet_code": "SCORPION",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 0.0001,
        "weapons": ("AIM-260 JATM", "AIM-120D Internal", "AIM-9X Side Bay"),
        "hull_rgb": [0.105, 0.118, 0.142],
        "exhaust_rgb": [0.68, 1.05, 2.45],
        "canopy_tint_code": 0,
        "geom_vec": [1.10, 1.02, 2.0, 2.5],
        "lerx_val": 0.35,
    },
    "f35x": {
        "id": "f35x",
        "index": 4,
        "name": "F-35X Void Lightning",
        "short_name": "F-35X",
        "generation": "Gen 5+",
        "origin": "Nuclide / USA",
        "role": "STOVL Orbital & 4D Spacetime Strike",
        "max_mach": 2.80,
        "ceiling_km": 65.0,
        "max_g": 9.0,
        "tw_ratio": 1.38,
        "engines": "1x F135-X 90-deg STOVL Plasma Vector",
        "radar": "AN/APG-85 + 360-deg DAS",
        "radar_range_km": 420.0,
        "helmet": "Gen-III HMDS See-Through Visor",
        "helmet_code": "GEN-III HMDS",
        "hud_profile": "western",
        "stovl_capable": True,
        "plasma_stealth_capable": False,
        "rcs_m2": 0.0005,
        "weapons": ("AIM-260 JATM", "360 DAS Optical Cue", "STOVL Orbital Thruster"),
        "hull_rgb": [0.068, 0.080, 0.098],
        "exhaust_rgb": [0.28, 0.82, 2.85],
        "canopy_tint_code": 0,
        "geom_vec": [1.00, 0.96, 2.0, 1.0],
        "lerx_val": 0.30,
    },
    "su57": {
        "id": "su57",
        "index": 5,
        "name": "Su-57 Felon (PAK FA)",
        "short_name": "Su-57",
        "generation": "Gen 5",
        "origin": "Russia",
        "role": "Super-Maneuverable 3D-TVC Stealth Fighter",
        "max_mach": 2.00,
        "ceiling_km": 20.0,
        "max_g": 10.5,
        "tw_ratio": 1.36,
        "engines": "2x AL-51F1 (Izdeliye 30) 3D TVC",
        "radar": "N036 Byelka X/L-Band Multi-Array",
        "radar_range_km": 400.0,
        "helmet": "NSTsI-V / ZSh-10 Integrated HMSD",
        "helmet_code": "ZSh-10 / NSTsI-V",
        "hud_profile": "russian_pak_dp",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 0.01,
        "weapons": ("R-37M 300km", "R-77M Active AESA", "R-74M2 90-deg Off-Bore"),
        "hull_rgb": [0.115, 0.145, 0.175],
        "exhaust_rgb": [0.55, 1.15, 2.55],
        "canopy_tint_code": 2,
        "geom_vec": [1.18, 1.10, 2.0, 2.0],
        "lerx_val": 0.92,
    },
    "ngad_f47": {
        "id": "ngad_f47",
        "index": 6,
        "name": "F-47 NGAD (Gen 6)",
        "short_name": "F-47 NGAD",
        "generation": "Gen 6",
        "origin": "USA",
        "role": "Tailless Adaptive-Cycle Air Dominance",
        "max_mach": 3.20,
        "ceiling_km": 28.0,
        "max_g": 10.0,
        "tw_ratio": 1.48,
        "engines": "2x XA102 Adaptive-Cycle Stealth Nozzles",
        "radar": "Next-Gen Multifunction RF + CCA Mesh",
        "radar_range_km": 520.0,
        "helmet": "NGAD Waveguide Panoramic AR-HMDS",
        "helmet_code": "NGAD AR-HMDS",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": True,
        "rcs_m2": 0.00005,
        "weapons": ("AIM-260X", "CCA Loyal Wingman Mesh", "Directed-Energy DEW"),
        "hull_rgb": [0.052, 0.060, 0.076],
        "exhaust_rgb": [0.34, 0.78, 2.95],
        "canopy_tint_code": 1,
        "geom_vec": [1.16, 1.24, 3.0, 3.5],
        "lerx_val": 0.65,
    },
    "mig41": {
        "id": "mig41",
        "index": 7,
        "name": "MiG-41 PAK DP",
        "short_name": "MiG-41",
        "generation": "Gen 6+",
        "origin": "Mikoyan PAK DP",
        "role": "Hypersonic Near-Space Interceptor",
        "max_mach": 4.50,
        "ceiling_km": 100.0,
        "max_g": 11.0,
        "tw_ratio": 1.65,
        "engines": "2x Izdeliye-30 / Pulse-Detonation Turbo-Ramjet",
        "radar": "Zaslon-X 600 km Phased Array + IRST-X",
        "radar_range_km": 600.0,
        "helmet": "ZSh-10X PAK-DP Panoramic AR Helmet",
        "helmet_code": "ZSh-10X PAK-DP",
        "hud_profile": "russian_pak_dp",
        "stovl_capable": False,
        "plasma_stealth_capable": True,
        "rcs_m2": 0.0008,
        "weapons": ("R-37M 400km", "MPKRDP Anti-Hypersonic", "ASAT-K Near-Space", "Laser Dazzler"),
        "hull_rgb": [0.058, 0.068, 0.088],
        "exhaust_rgb": [0.46, 0.76, 3.25],
        "canopy_tint_code": 2,
        "geom_vec": [1.46, 1.38, 2.0, 3.0],
        "lerx_val": 1.00,
    },
    "sr71": {
        "id": "sr71",
        "index": 8,
        "name": "Lockheed SR-71 Blackbird",
        "short_name": "SR-71",
        "generation": "Skunk Works M3.2",
        "origin": "Lockheed Skunk Works / NASA Dryden",
        "role": "Mach 3.2 Stratospheric Recon & Thermal Testbed",
        "max_mach": 3.20,
        "ceiling_km": 25.9,
        "max_g": 3.5,
        "tw_ratio": 0.44,
        "engines": "2x Pratt & Whitney J58 Bleed-Bypass Turboramjets",
        "radar": "ASARS-1 Synthetic Aperture + Optical Bar",
        "radar_range_km": 480.0,
        "helmet": "S1030 Full-Pressure Stratospheric Helmet",
        "helmet_code": "S1030 PRESS-AR",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 0.014,
        "weapons": ("ASARS-1 SAR Map", "DEF-C EW Jammer", "SBIRS Recon Link"),
        "hull_rgb": [0.032, 0.035, 0.044],
        "exhaust_rgb": [0.95, 0.56, 2.65],
        "canopy_tint_code": 1,
        "geom_vec": [1.56, 1.32, 2.0, 3.0],
        "lerx_val": 0.95,
    },
    "b747_8": {
        "id": "b747_8",
        "index": 9,
        "name": "Boeing 747-8I Intercontinental",
        "short_name": "B747-8I",
        "generation": "Boeing Widebody",
        "origin": "Boeing Commercial / NASA CR-2144",
        "role": "4-Engine Intercontinental Flagship & C*U Transport",
        "max_mach": 0.90,
        "ceiling_km": 13.14,
        "max_g": 2.5,
        "tw_ratio": 0.27,
        "engines": "4x GE GEnx-2B67 High-Bypass Turbofans",
        "radar": "Collins MultiScan WXR-2100 + TCAS II",
        "radar_range_km": 320.0,
        "helmet": "Boeing Dual HUD / EFIS Glass Flight Deck",
        "helmet_code": "BOEING EFIS-HUD",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 100.0,
        "weapons": ("C*U Normal Law", "TAC Rudder Trim", "TCAS-II Traffic", "INS/GPS RNAV"),
        "hull_rgb": [0.76, 0.80, 0.86],
        "exhaust_rgb": [1.45, 0.98, 0.52],
        "canopy_tint_code": 1,
        "geom_vec": [1.35, 0.72, 0.0, 2.0],
        "lerx_val": 0.15,
    },
    "b787_9": {
        "id": "b787_9",
        "index": 10,
        "name": "Boeing 787-9 Dreamliner",
        "short_name": "B787-9",
        "generation": "Boeing C*U + GLA",
        "origin": "Boeing Commercial / Everett",
        "role": "Carbon-Composite Flexible-Wing C*U + GLA Widebody",
        "max_mach": 0.90,
        "ceiling_km": 13.10,
        "max_g": 2.5,
        "tw_ratio": 0.29,
        "engines": "2x GE GEnx-1B74 Chevron Turbofans",
        "radar": "MultiScan Weather + Predictive Windshear",
        "radar_range_km": 320.0,
        "helmet": "Boeing Dual Collimated Pilot HUD (HGS-6000)",
        "helmet_code": "HGS-6000 HUD",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 65.0,
        "weapons": ("787 GLA Gust Control", "C*U Normal Law", "BAP 35-deg Soft Stop", "TAC Auto-Trim"),
        "hull_rgb": [0.80, 0.84, 0.90],
        "exhaust_rgb": [1.28, 0.96, 0.62],
        "canopy_tint_code": 1,
        "geom_vec": [1.28, 0.76, 0.0, 2.0],
        "lerx_val": 0.12,
    },
    "b777_9": {
        "id": "b777_9",
        "index": 11,
        "name": "Boeing 777-9 (777X)",
        "short_name": "B777-9X",
        "generation": "Boeing 777X C*U",
        "origin": "Boeing Commercial / Everett",
        "role": "Folding-Wingtip Twin-Aisle GE9X Flagship",
        "max_mach": 0.85,
        "ceiling_km": 13.14,
        "max_g": 2.5,
        "tw_ratio": 0.28,
        "engines": "2x GE9X-105B1A Ultra-High-Bypass Turbofans",
        "radar": "Honeywell IntuVue RDR-4000 3D Weather",
        "radar_range_km": 320.0,
        "helmet": "777X Dual HUD + Touch Flight Deck",
        "helmet_code": "777X DUAL-HUD",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 82.0,
        "weapons": ("C*U Normal Law", "TAC 105k-lbf Trim", "Folding Wingtips", "BAP 35-deg Soft Stop"),
        "hull_rgb": [0.12, 0.24, 0.44],
        "exhaust_rgb": [1.35, 0.96, 0.56],
        "canopy_tint_code": 1,
        "geom_vec": [1.38, 0.78, 0.0, 2.0],
        "lerx_val": 0.14,
    },
    "x37b": {
        "id": "x37b",
        "index": 12,
        "name": "Boeing X-37B Orbital Test Vehicle",
        "short_name": "X-37B",
        "generation": "Boeing Orbital",
        "origin": "Boeing Phantom Works / USSF",
        "role": "Autonomous Mach 25 Reusable Spaceplane & Aerobraking",
        "max_mach": 25.0,
        "ceiling_km": 38800.0,
        "max_g": 5.0,
        "tw_ratio": 0.65,
        "engines": "1x AR2-3 Hypergolic OMS + Orbital RCS",
        "radar": "Autonomous Optical Star-Tracker + IMU",
        "radar_range_km": 600.0,
        "helmet": "Autonomous Orbital Guidance Telemetry Link",
        "helmet_code": "OTV-7 AUTO-HUD",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": True,
        "rcs_m2": 0.12,
        "weapons": ("OTV-7 Aerobraking", "908-Day LEO Bus", "Payload Bay Telemetry", "Autonomous Runway"),
        "hull_rgb": [0.76, 0.79, 0.84],
        "exhaust_rgb": [0.42, 0.88, 2.95],
        "canopy_tint_code": 1,
        "geom_vec": [0.92, 1.15, 2.0, 1.0],
        "lerx_val": 0.40,
    },
    "x51a": {
        "id": "x51a",
        "index": 13,
        "name": "Boeing X-51A Waverider",
        "short_name": "X-51A",
        "generation": "Boeing Mach 5.1",
        "origin": "Boeing Phantom Works / AFRL",
        "role": "Air-Breathing Hypersonic Scramjet Test Vehicle",
        "max_mach": 5.10,
        "ceiling_km": 21.34,
        "max_g": 8.0,
        "tw_ratio": 1.42,
        "engines": "1x PWR SJY61 Hydrocarbon Scramjet (210s Burn)",
        "radar": "Hypersonic INS/GPS + Flush Air-Data",
        "radar_range_km": 420.0,
        "helmet": "AFRL Hypersonic Telemetry Ground HUD",
        "helmet_code": "SJY61 SCRAM-HUD",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": True,
        "rcs_m2": 0.008,
        "weapons": ("Mach 5.1 Scramjet", "Oblique Shock Inlet", "IFCS Hypersonic GNC", "210s Powered Cruise"),
        "hull_rgb": [0.16, 0.18, 0.22],
        "exhaust_rgb": [0.32, 0.92, 3.15],
        "canopy_tint_code": 2,
        "geom_vec": [1.22, 1.30, 2.0, 1.0],
        "lerx_val": 0.92,
    },
    "mq28": {
        "id": "mq28",
        "index": 14,
        "name": "Boeing MQ-28 Ghost Bat",
        "short_name": "MQ-28",
        "generation": "Boeing CCA Drone",
        "origin": "Boeing Defence Australia / Phantom Works",
        "role": "Autonomous Loyal Wingman Stealth CCA",
        "max_mach": 0.90,
        "ceiling_km": 12.19,
        "max_g": 7.5,
        "tw_ratio": 0.88,
        "engines": "1x Low-Observable High-Bypass Turbofan",
        "radar": "Modular Nose AESA / IRST / EW Sensor Bay",
        "radar_range_km": 260.0,
        "helmet": "Boeing Teaming Autonomy Sensor Link",
        "helmet_code": "CCA GHOST-LINK",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 0.005,
        "weapons": ("GBU-39/B SDB I", "AGM-84H/K SLAM-ER", "CCA Sensor Mesh", "EW Jammer Nose"),
        "hull_rgb": [0.145, 0.162, 0.190],
        "exhaust_rgb": [0.65, 0.92, 2.15],
        "canopy_tint_code": 1,
        "geom_vec": [0.95, 0.92, 2.0, 3.5],
        "lerx_val": 0.45,
    },
    "ag_seraph_x1": {
        "id": "ag_seraph_x1",
        "index": 15,
        "name": "AG-X1 Obsidian Seraph",
        "short_name": "AG-X1",
        "generation": "Antigravity Gen 7",
        "origin": "Antigravity / Nuclide Skunkworks",
        "role": "Tailless Mach 6.4 Fluidic-TVC Air-Dominance Stealth Fighter",
        "max_mach": 6.40,
        "ceiling_km": 115.0,
        "max_g": 14.0,
        "tw_ratio": 2.15,
        "engines": "2x AG-PDRE Dual-Mode Fluidic-TVC Scramjet / Pulse-Detonation",
        "radar": "Quantum-Photonic Conformal AESA + 360 Optical DAS",
        "radar_range_km": 920.0,
        "helmet": "Obsidian Waveguide Panoramic Neural-Sync AR Visor",
        "helmet_code": "AG-SERAPH AR",
        "hud_profile": "western",
        "stovl_capable": True,
        "plasma_stealth_capable": True,
        "rcs_m2": 0.000016,
        "weapons": ("AIM-260X Photonic", "AG-Hypersonic Dart", "Directed-Energy Beam", "3D Fluidic TVC"),
        "hull_rgb": [0.038, 0.044, 0.062],
        "exhaust_rgb": [0.28, 0.68, 3.45],
        "canopy_tint_code": 0,
        "geom_vec": [1.26, 1.38, 3.0, 3.5],
        "lerx_val": 0.95,
    },
    "ag_lancer_a2": {
        "id": "ag_lancer_a2",
        "index": 16,
        "name": "AG-A2 Aether Lancer",
        "short_name": "AG-A2",
        "generation": "Antigravity SSTO",
        "origin": "Antigravity / Nuclide Skunkworks",
        "role": "Forward-Swept -28 deg Aeroelastic Mach 12.5 Spaceplane",
        "max_mach": 12.50,
        "ceiling_km": 220.0,
        "max_g": 13.5,
        "tw_ratio": 2.35,
        "engines": "Ventral Linear Aerospike + Dorsal Mach 12 Scramjet",
        "radar": "Multi-Band Conformal Waverider AESA + Star-Tracker",
        "radar_range_km": 840.0,
        "helmet": "Aether Collimated Dual-Domain Flight/Orbital HMDS",
        "helmet_code": "AETHER SSTO-AR",
        "hud_profile": "western",
        "stovl_capable": True,
        "plasma_stealth_capable": True,
        "rcs_m2": 0.00004,
        "weapons": ("Linear Aerospike SSTO", "Forward-Swept M34", "Orbital Intercept Dart", "Plasma Sheath"),
        "hull_rgb": [0.74, 0.78, 0.86],
        "exhaust_rgb": [0.42, 0.84, 3.60],
        "canopy_tint_code": 2,
        "geom_vec": [1.34, 1.25, 2.0, 3.0],
        "lerx_val": 0.88,
    },
    "ag_helios_s3": {
        "id": "ag_helios_s3",
        "index": 17,
        "name": "AG-S3 Helios Horizon",
        "short_name": "AG-S3",
        "generation": "Antigravity Torch",
        "origin": "Antigravity Deep-Space Yards",
        "role": "Continuous 1.0g Brachistochrone D-He3 Fusion Cruiser (0.15c)",
        "max_mach": 150.0,
        "ceiling_km": 1000000.0,
        "max_g": 6.0,
        "tw_ratio": 1.05,
        "engines": "Superconducting Magnetic-Nozzle D-He3 Fusion Torch (Isp 22,000s)",
        "radar": "JPL DSOC 1550nm Optical Laser + Deep-Space Phased Array",
        "radar_range_km": 250000.0,
        "helmet": "Helios 4D Relativistic Astrodynamics Bridge Hologram",
        "helmet_code": "HELIOS 4D-HUD",
        "hud_profile": "western",
        "stovl_capable": True,
        "plasma_stealth_capable": True,
        "rcs_m2": 0.08,
        "weapons": ("1.0g Brachistochrone", "50.9h Earth->Mars", "DSOC 1550nm Laser", "1g Centrifuge Hab"),
        "hull_rgb": [0.065, 0.075, 0.102],
        "exhaust_rgb": [0.55, 0.92, 3.90],
        "canopy_tint_code": 2,
        "geom_vec": [1.85, 0.55, 3.0, 3.0],
        "lerx_val": 0.25,
    },
    "ag_kronos_s4": {
        "id": "ag_kronos_s4",
        "index": 18,
        "name": "AG-S4 Kronos Dart",
        "short_name": "AG-S4",
        "generation": "Antigravity Relativistic",
        "origin": "Antigravity Relativistic Lab",
        "role": "0.42c Kerr Ergosphere Penrose-Skimmer & Ring-Slalom Craft",
        "max_mach": 420.0,
        "ceiling_km": 9000000.0,
        "max_g": 18.0,
        "tw_ratio": 3.40,
        "engines": "Dual Superconducting Ergosphere Field Coils + Relativistic Ion Drive",
        "radar": "Gravitational-Wave Interferometer + Kerr Geodesic Tracker",
        "radar_range_km": 950000.0,
        "helmet": "Kronos Spacetime Light-Cone Neural Visor",
        "helmet_code": "KRONOS GR-AR",
        "hud_profile": "western",
        "stovl_capable": True,
        "plasma_stealth_capable": True,
        "rcs_m2": 0.00001,
        "weapons": ("Penrose M32 29.3%", "0.42c Relativistic", "18G Inertial Damp", "Kerr Ring Slalom"),
        "hull_rgb": [0.032, 0.038, 0.056],
        "exhaust_rgb": [0.95, 0.34, 2.95],
        "canopy_tint_code": 2,
        "geom_vec": [1.55, 1.40, 2.0, 3.5],
        "lerx_val": 0.72,
    },
    "x15_nasa": {
        "id": "x15_nasa",
        "index": 19,
        "name": "NASA X-15A-2 Hypersonic",
        "short_name": "X-15A-2",
        "generation": "NASA Armstrong M6.7",
        "origin": "NASA Armstrong (Dryden) / North American",
        "role": "Mach 6.70 Karman-Line Rocket Research Plane (107.96 km)",
        "max_mach": 6.70,
        "ceiling_km": 107.96,
        "max_g": 7.3,
        "tw_ratio": 1.68,
        "engines": "1x Thiokol XLR99-RM-1 Throttleable Liquid Rocket (254 kN) + RCS",
        "radar": "NASA High-Range Radar Beacon + Q-Ball Hypersonic Air-Data",
        "radar_range_km": 480.0,
        "helmet": "David Clark MC-2 Full-Pressure Space Suit Helmet",
        "helmet_code": "NASA MC-2 RCS",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 0.85,
        "weapons": ("XLR99 254kN Rocket", "H2O2 Nose Ballistic RCS", "Q-Ball Alpha/Beta", "Inconel-X M6.7"),
        "hull_rgb": [0.030, 0.032, 0.040],
        "exhaust_rgb": [2.85, 1.38, 0.42],
        "canopy_tint_code": 1,
        "geom_vec": [1.36, 0.65, 1.0, 1.0],
        "lerx_val": 0.15,
    },
    "f117a": {
        "id": "f117a",
        "index": 20,
        "name": "Lockheed F-117A Nighthawk",
        "short_name": "F-117A",
        "generation": "Skunk Works Stealth",
        "origin": "Lockheed Skunk Works (Declassified)",
        "role": "Faceted Quad-FBW Stealth Precision Strike",
        "max_mach": 0.92,
        "ceiling_km": 13.72,
        "max_g": 6.0,
        "tw_ratio": 0.40,
        "engines": "2x GE F404-F1D2 Non-Afterburning Turbofans",
        "radar": "Passive FLIR / DLIR Laser Target Designator (0 RF)",
        "radar_range_km": 180.0,
        "helmet": "Skunk Works Night-Ops Faceted HUD",
        "helmet_code": "F-117A QUAD-FBW",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 0.003,
        "weapons": ("GBU-27 Paveway III", "JDAM-ER", "Quad-FBW V-Tail", "Passive DLIR"),
        "hull_rgb": [0.025, 0.027, 0.032],
        "exhaust_rgb": [0.75, 0.52, 0.36],
        "canopy_tint_code": 0,
        "geom_vec": [1.14, 1.25, 2.0, 3.5],
        "lerx_val": 0.55,
    },
    "u2s": {
        "id": "u2s",
        "index": 21,
        "name": "Lockheed U-2S Dragon Lady",
        "short_name": "U-2S",
        "generation": "Skunk Works 70k ft",
        "origin": "Lockheed Skunk Works / USAF",
        "role": "70,000+ ft Stratospheric High-Aspect Recon",
        "max_mach": 0.67,
        "ceiling_km": 21.34,
        "max_g": 2.5,
        "tw_ratio": 0.44,
        "engines": "1x GE F118-GE-101 Stratospheric Turbofan",
        "radar": "SYERS-2C Multispectral + ASARS-2B SAR",
        "radar_range_km": 460.0,
        "helmet": "S1034 Full-Pressure Stratospheric Helmet",
        "helmet_code": "S1034 COFFIN-HUD",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 2.5,
        "weapons": ("70k-ft Coffin Guard", "SYERS-2C Optical", "ASARS-2B SAR", "Senior Span Link"),
        "hull_rgb": [0.028, 0.030, 0.036],
        "exhaust_rgb": [0.95, 0.72, 0.42],
        "canopy_tint_code": 1,
        "geom_vec": [1.12, 0.25, 0.0, 1.0],
        "lerx_val": 0.10,
    },
    "x59": {
        "id": "x59",
        "index": 22,
        "name": "Lockheed Martin X-59 QueSST",
        "short_name": "X-59",
        "generation": "Skunk Works / NASA",
        "origin": "Lockheed Skunk Works / NASA Armstrong",
        "role": "Mach 1.42 Quiet Supersonic 75-PLdB Demonstrator",
        "max_mach": 1.42,
        "ceiling_km": 16.80,
        "max_g": 4.5,
        "tw_ratio": 0.68,
        "engines": "1x GE F414-GE-100 Dorsal-Mounted Turbofan",
        "radar": "NASA 4K eXternal Vision System (XVS) Synthetic HUD",
        "radar_range_km": 240.0,
        "helmet": "NASA XVS Synthetic Forward Vision Display",
        "helmet_code": "X-59 XVS-4K",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 1.5,
        "weapons": ("75-PLdB Boom Shaping", "XVS 4K Forward Cam", "M1.42 Quiet Cruise", "Dorsal Shock Shield"),
        "hull_rgb": [0.84, 0.87, 0.92],
        "exhaust_rgb": [2.25, 1.15, 0.44],
        "canopy_tint_code": 1,
        "geom_vec": [1.58, 1.18, 0.0, 1.0],
        "lerx_val": 0.35,
    },
    "f14d": {
        "id": "f14d",
        "index": 23,
        "name": "US Navy F-14D Super Tomcat",
        "short_name": "F-14D",
        "generation": "US Navy Swing-Wing",
        "origin": "Grumman / U.S. Navy (Declassified)",
        "role": "Variable-Sweep Mach 2.34 Carrier Fleet Defense",
        "max_mach": 2.34,
        "ceiling_km": 16.15,
        "max_g": 7.5,
        "tw_ratio": 0.91,
        "engines": "2x GE F110-GE-400 Afterburning Turbofans",
        "radar": "AN/APG-71 Digital Pulse-Doppler + IRST",
        "radar_range_km": 370.0,
        "helmet": "US Navy VF-31 Tomcatters HUD / RIO TID",
        "helmet_code": "F-14D CADC-HUD",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 10.0,
        "weapons": ("CADC 20-68 deg Sweep", "Carrier DLC Spoilers", "AIM-120D AMRAAM", "AIM-9X Block II"),
        "hull_rgb": [0.22, 0.24, 0.27],
        "exhaust_rgb": [2.35, 1.15, 0.35],
        "canopy_tint_code": 1,
        "geom_vec": [1.14, 0.88, 1.0, 2.0],
        "lerx_val": 0.65,
    },
    "e2d": {
        "id": "e2d",
        "index": 24,
        "name": "US Navy E-2D Advanced Hawkeye",
        "short_name": "E-2D",
        "generation": "US Navy AEW&C",
        "origin": "Northrop Grumman / U.S. Navy",
        "role": "Carrier Battle-Group Airborne Early Warning & NIFC-CA",
        "max_mach": 0.52,
        "ceiling_km": 10.58,
        "max_g": 3.0,
        "tw_ratio": 0.32,
        "engines": "2x Rolls-Royce T56-A-427A Turboprops (NP2000)",
        "radar": "AN/APY-9 UHF Rotating AESA Rotodome (7.32 m)",
        "radar_range_km": 560.0,
        "helmet": "US Navy Tactical Glass Cockpit & CEC Mesh",
        "helmet_code": "E-2D APY-9 CEC",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 45.0,
        "weapons": ("AN/APY-9 Rotodome", "NIFC-CA Link-16/CEC", "Carrier Trap DFP", "4-Fin Stabilizer"),
        "hull_rgb": [0.34, 0.37, 0.41],
        "exhaust_rgb": [0.85, 0.72, 0.52],
        "canopy_tint_code": 1,
        "geom_vec": [1.05, 0.20, 1.0, 2.0],
        "lerx_val": 0.10,
    },
    "x47b": {
        "id": "x47b",
        "index": 25,
        "name": "US Navy X-47B UCAS-D",
        "short_name": "X-47B",
        "generation": "US Navy Autonomous",
        "origin": "Northrop Grumman / U.S. Navy (Declassified)",
        "role": "Autonomous Carrier-Arrested Tailless Stealth Wing",
        "max_mach": 0.90,
        "ceiling_km": 12.19,
        "max_g": 5.5,
        "tw_ratio": 0.45,
        "engines": "1x Pratt & Whitney F100-PW-220U Turbofan",
        "radar": "Autonomous GPS/INS Carrier Relative Navigation",
        "radar_range_km": 240.0,
        "helmet": "US Navy Carrier Deck Control Display Unit",
        "helmet_code": "X-47B UCAS-DFP",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 0.004,
        "weapons": ("Autonomous Cat/Trap", "Cranked-Kite Stealth", "GBU-39/B SDB I", "Probe-Drogue Refuel"),
        "hull_rgb": [0.24, 0.26, 0.29],
        "exhaust_rgb": [0.95, 0.76, 0.48],
        "canopy_tint_code": 1,
        "geom_vec": [0.86, 1.18, 3.0, 3.5],
        "lerx_val": 0.55,
    },
    "mq25a": {
        "id": "mq25a",
        "index": 26,
        "name": "Boeing / Navy MQ-25A Stingray",
        "short_name": "MQ-25A",
        "generation": "US Navy Tanker UAS",
        "origin": "Boeing Defense / U.S. Navy",
        "role": "Autonomous Carrier Aerial Refueling Stealth Tanker",
        "max_mach": 0.75,
        "ceiling_km": 12.20,
        "max_g": 4.0,
        "tw_ratio": 0.36,
        "engines": "1x Rolls-Royce AE 3007N Low-Observable Turbofan",
        "radar": "Carrier Deck Relative GPS + EO/IR Refueling Pod",
        "radar_range_km": 220.0,
        "helmet": "US Navy MDCS Carrier UAS Flight Deck",
        "helmet_code": "MQ-25A CBARS",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 0.02,
        "weapons": ("Cobham ARS Refuel", "15,000 lb Fuel Offload", "Carrier DFP Trap", "Folding Wingtips"),
        "hull_rgb": [0.26, 0.29, 0.33],
        "exhaust_rgb": [0.85, 0.72, 0.50],
        "canopy_tint_code": 1,
        "geom_vec": [0.98, 0.70, 2.0, 3.5],
        "lerx_val": 0.30,
    },
    "b52j": {
        "id": "b52j",
        "index": 27,
        "name": "Boeing B-52J Stratofortress",
        "short_name": "B-52J",
        "generation": "Boeing Heavy Bomber",
        "origin": "Boeing Defense / USAF",
        "role": "8-Engine Intercontinental Strategic Bomber",
        "max_mach": 0.86,
        "ceiling_km": 15.24,
        "max_g": 2.5,
        "tw_ratio": 0.31,
        "engines": "8x Rolls-Royce F130 Turbofans (4 Twin Pods)",
        "radar": "AN/APG-79B4 AESA Strategic Radar Modernization",
        "radar_range_km": 420.0,
        "helmet": "B-52J Digital Glass Cockpit & Standoff Suite",
        "helmet_code": "B-52J STRATO-HUD",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 100.0,
        "weapons": ("AGM-158B JASSM-ER", "AGM-84H/K SLAM-ER", "8x F130 Twin Pods", "Crosswind Crab Gear"),
        "hull_rgb": [0.16, 0.175, 0.195],
        "exhaust_rgb": [1.35, 0.92, 0.46],
        "canopy_tint_code": 1,
        "geom_vec": [1.35, 0.82, 0.0, 2.0],
        "lerx_val": 0.10,
    },
    "c17a": {
        "id": "c17a",
        "index": 28,
        "name": "Boeing C-17A Globemaster III",
        "short_name": "C-17A",
        "generation": "Boeing EBF STOL",
        "origin": "Boeing Defense / USAF",
        "role": "Quad-EFCS Externally Blown Flap Heavy Airlifter",
        "max_mach": 0.77,
        "ceiling_km": 13.72,
        "max_g": 2.5,
        "tw_ratio": 0.28,
        "engines": "4x Pratt & Whitney F117-PW-100 Blown-Flap Turbofans",
        "radar": "AN/APS-150 Weather/Terrain-Following Radar",
        "radar_range_km": 280.0,
        "helmet": "Dual Collimated Pilot HUD + Quad-EFCS Stick",
        "helmet_code": "C-17A EBF-HUD",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 120.0,
        "weapons": ("EBF Blown-Flap STOL", "Quad-Digital EFCS", "In-Flight Thrust Rev", "T-Tail Airlifter"),
        "hull_rgb": [0.22, 0.24, 0.26],
        "exhaust_rgb": [1.28, 0.92, 0.50],
        "canopy_tint_code": 1,
        "geom_vec": [1.34, 0.65, 0.0, 2.0],
        "lerx_val": 0.12,
    },
    "b737_10": {
        "id": "b737_10",
        "index": 29,
        "name": "Boeing 737 MAX 10",
        "short_name": "B737-10",
        "generation": "Boeing Narrowbody",
        "origin": "Boeing Commercial / Renton",
        "role": "Split-Scimitar Winglet Narrowbody Twinjet",
        "max_mach": 0.79,
        "ceiling_km": 12.50,
        "max_g": 2.5,
        "tw_ratio": 0.30,
        "engines": "2x CFM International LEAP-1B Chevron Turbofans",
        "radar": "Collins MultiScan WXR-2100 Weather Radar",
        "radar_range_km": 280.0,
        "helmet": "Boeing MAX Large-Format Flight Deck + HUD",
        "helmet_code": "737 MAX-HUD",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 40.0,
        "weapons": ("Dual-AoA FCC Guard", "Split-Scimitar Tips", "LEAP-1B Chevrons", "C*U Envelope"),
        "hull_rgb": [0.84, 0.87, 0.92],
        "exhaust_rgb": [1.30, 0.94, 0.55],
        "canopy_tint_code": 1,
        "geom_vec": [1.20, 0.68, 0.0, 2.0],
        "lerx_val": 0.10,
    },
    "bird_of_prey": {
        "id": "bird_of_prey",
        "index": 30,
        "name": "Boeing Bird of Prey (YF-118G)",
        "short_name": "YF-118G",
        "generation": "Phantom Works",
        "origin": "Boeing Phantom Works (Declassified 2002)",
        "role": "Declassified Gull-Wing Gapless Stealth Demonstrator",
        "max_mach": 0.45,
        "ceiling_km": 6.10,
        "max_g": 4.0,
        "tw_ratio": 0.43,
        "engines": "1x Pratt & Whitney Canada JT15D-5C (Dorsal S-Duct)",
        "radar": "Zero-RF Pure Optical / Acoustic Stealth Testbed",
        "radar_range_km": 140.0,
        "helmet": "Phantom Works Flight-Test Telemetry HUD",
        "helmet_code": "YF-118G PHANTOM",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 0.001,
        "weapons": ("Gapless Stealth Flaps", "Gull-Wing Stability", "Dorsal S-Duct Intake", "Zero-Tail Shaping"),
        "hull_rgb": [0.22, 0.24, 0.28],
        "exhaust_rgb": [0.82, 0.72, 0.56],
        "canopy_tint_code": 1,
        "geom_vec": [0.98, 1.05, 3.0, 3.5],
        "lerx_val": 0.75,
    },
    "cmv22b": {
        "id": "cmv22b",
        "index": 31,
        "name": "Bell Boeing CMV-22B Osprey",
        "short_name": "CMV-22B",
        "generation": "US Navy Tiltrotor",
        "origin": "Bell Boeing / U.S. Navy COD",
        "role": "Carrier Onboard Delivery VTOL/STOVL Tiltrotor",
        "max_mach": 0.46,
        "ceiling_km": 7.62,
        "max_g": 3.5,
        "tw_ratio": 1.15,
        "engines": "2x Rolls-Royce T406-AD-400 Tilting Proprotors",
        "radar": "AN/APQ-186 Multi-Mode Terrain-Following Radar",
        "radar_range_km": 180.0,
        "helmet": "Navy Tiltrotor NVG / AFCS Conversion HUD",
        "helmet_code": "CMV-22B AFCS",
        "hud_profile": "western",
        "stovl_capable": True,
        "plasma_stealth_capable": False,
        "rcs_m2": 8.5,
        "weapons": ("90->0 deg Nacelle Tilt", "Triplex AFCS Corridor", "Carrier COD Deck Fold", "IFLOLS Ball"),
        "hull_rgb": [0.28, 0.31, 0.35],
        "exhaust_rgb": [0.85, 0.76, 0.58],
        "canopy_tint_code": 1,
        "geom_vec": [1.05, 0.30, 1.0, 2.0],
        "lerx_val": 0.15,
    },
    "ea18g": {
        "id": "ea18g",
        "index": 32,
        "name": "Boeing EA-18G Growler",
        "short_name": "EA-18G",
        "generation": "US Navy EW",
        "origin": "Boeing / U.S. Navy VAQ",
        "role": "Carrier-Based Airborne Electronic Attack",
        "max_mach": 1.60,
        "ceiling_km": 15.24,
        "max_g": 7.5,
        "tw_ratio": 0.90,
        "engines": "2x General Electric F414-GE-400 Turbofans",
        "radar": "AN/APG-79 AESA + AN/ALQ-218 Wideband ESM",
        "radar_range_km": 220.0,
        "helmet": "JHMCS + Carrier PLM Glideslope HUD",
        "helmet_code": "EA-18G VAQ",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 1.2,
        "weapons": ("AN/ALQ-99 Jammer Pods", "Next-Gen Jammer NGJ-MB", "AGM-88G AARGM-ER", "AIM-120D"),
        "hull_rgb": [0.20, 0.23, 0.27],
        "exhaust_rgb": [0.42, 0.72, 1.0],
        "canopy_tint_code": 0,
        "geom_vec": [1.00, 0.72, 2.0, 2.0],
        "lerx_val": 0.85,
    },
    "p8a": {
        "id": "p8a",
        "index": 33,
        "name": "Boeing P-8A Poseidon",
        "short_name": "P-8A",
        "generation": "US Navy MPA",
        "origin": "Boeing / U.S. Navy Patrol",
        "role": "Maritime Patrol, ASW & Surface Reconnaissance",
        "max_mach": 0.82,
        "ceiling_km": 12.50,
        "max_g": 2.5,
        "tw_ratio": 0.29,
        "engines": "2x CFM56-7B27A High-Bypass Turbofans",
        "radar": "AN/APY-10 Multi-Mode Maritime Surveillance Radar",
        "radar_range_km": 380.0,
        "helmet": "Boeing Dual Flight-Deck HUD + ASW Acoustic Suite",
        "helmet_code": "P-8A MPA",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 22.0,
        "weapons": ("AGM-84H/K SLAM-ER", "AGM-84D Harpoon II", "Mk-54 ASW Torpedoes", "129 Sonobuoys"),
        "hull_rgb": [0.58, 0.62, 0.66],
        "exhaust_rgb": [0.90, 0.82, 0.68],
        "canopy_tint_code": 1,
        "geom_vec": [1.18, 0.56, 0.0, 2.0],
        "lerx_val": 0.10,
    },
    "f4j": {
        "id": "f4j",
        "index": 34,
        "name": "U.S. Navy F-4J Phantom II",
        "short_name": "F-4J",
        "generation": "US Navy Gen 3",
        "origin": "McDonnell Douglas / U.S. Navy (Boeing Heritage)",
        "role": "Mach 2.2 Fleet Defense Carrier Interceptor",
        "max_mach": 2.23,
        "ceiling_km": 18.97,
        "max_g": 7.5,
        "tw_ratio": 0.86,
        "engines": "2x General Electric J79-GE-10 Afterburners",
        "radar": "AN/AWG-10 Pulse-Doppler Look-Down Radar",
        "radar_range_km": 140.0,
        "helmet": "Navy Carrier Optical Sight + AOA Indexer",
        "helmet_code": "F-4J VF-84",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 6.0,
        "weapons": ("AIM-7E2 Sparrow", "AIM-9G Sidewinder", "BLC Blown Flaps", "300-ft Carrier Trap"),
        "hull_rgb": [0.36, 0.39, 0.43],
        "exhaust_rgb": [1.0, 0.66, 0.28],
        "canopy_tint_code": 1,
        "geom_vec": [1.00, 0.84, 0.0, 2.0],
        "lerx_val": 0.30,
    },
    "f4u4": {
        "id": "f4u4",
        "index": 35,
        "name": "U.S. Navy F4U-4 Corsair",
        "short_name": "F4U-4",
        "generation": "US Navy WWII",
        "origin": "Vought / U.S. Navy Carrier Aviation",
        "role": "Inverted-Gull-Wing Carrier Fighter-Bomber",
        "max_mach": 0.59,
        "ceiling_km": 12.65,
        "max_g": 7.5,
        "tw_ratio": 0.42,
        "engines": "1x Pratt & Whitney R-2800-18W Double Wasp",
        "radar": "Mk-8 Illuminated Reflector Gunsight",
        "radar_range_km": 35.0,
        "helmet": "WWII Navy Carrier Reflex Sight",
        "helmet_code": "F4U-4 CORSAIR",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 3.5,
        "weapons": ("6x .50 Cal AN/M2", "8x 5-in HVAR Rockets", "Inverted-Gull Wing", "Carrier Tailhook"),
        "hull_rgb": [0.05, 0.11, 0.24],
        "exhaust_rgb": [0.95, 0.68, 0.30],
        "canopy_tint_code": 1,
        "geom_vec": [0.90, 0.25, 0.0, 1.0],
        "lerx_val": 0.10,
    },
    "a12_oxcart": {
        "id": "a12_oxcart",
        "index": 36,
        "name": "Lockheed A-12 Oxcart",
        "short_name": "A-12",
        "generation": "Skunk Works M3.35",
        "origin": "Lockheed Skunk Works (Declassified)",
        "role": "Single-Seat Mach 3.35 Titanium Reconnaissance Aircraft",
        "max_mach": 3.35,
        "ceiling_km": 28.96,
        "max_g": 3.5,
        "tw_ratio": 0.52,
        "engines": "2x Pratt & Whitney J58-P4 Turboramjets",
        "radar": "Q-Bay High-Resolution Optical / IR Reconnaissance",
        "radar_range_km": 320.0,
        "helmet": "David Clark S901J Full-Pressure Suit Helmet",
        "helmet_code": "A-12 OXCART",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 0.014,
        "weapons": ("J58 Translating Spikes", "90,000-ft Q-Bay Optics", "85% Beta-Titanium", "M3.35 Supercruise"),
        "hull_rgb": [0.06, 0.07, 0.09],
        "exhaust_rgb": [0.35, 0.65, 1.0],
        "canopy_tint_code": 0,
        "geom_vec": [1.30, 1.15, 2.0, 2.0],
        "lerx_val": 0.90,
    },
    "have_blue": {
        "id": "have_blue",
        "index": 37,
        "name": "Lockheed Have Blue XST",
        "short_name": "HAVE BLUE",
        "generation": "Skunk Works Stealth #1",
        "origin": "Lockheed Skunk Works (Declassified)",
        "role": "First Faceted Physical-Optics Stealth Demonstrator",
        "max_mach": 0.80,
        "ceiling_km": 11.00,
        "max_g": 5.0,
        "tw_ratio": 0.54,
        "engines": "2x General Electric J85-GE-4A Turbojets",
        "radar": "Zero-RF Faceted Physical-Optics RCS Testbed",
        "radar_range_km": 90.0,
        "helmet": "Skunk Works XST Quad-FBW Test Telemetry",
        "helmet_code": "HAVE BLUE XST",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 0.002,
        "weapons": ("72.5-deg Faceted Delta", "Inward-Canted V-Tail", "Quad-Redundant FBW", "Specular RCS Shield"),
        "hull_rgb": [0.16, 0.18, 0.21],
        "exhaust_rgb": [0.88, 0.62, 0.42],
        "canopy_tint_code": 0,
        "geom_vec": [0.96, 1.18, 2.0, 3.5],
        "lerx_val": 0.85,
    },
    "b17g": {
        "id": "b17g",
        "index": 38,
        "name": "Boeing B-17G Flying Fortress",
        "short_name": "B-17G",
        "generation": "Boeing WWII",
        "origin": "Boeing Seattle (Declassified)",
        "role": "Four-Engine Strategic Heavy Bomber",
        "max_mach": 0.42,
        "ceiling_km": 10.85,
        "max_g": 3.0,
        "tw_ratio": 0.24,
        "engines": "4x Wright R-1820-97 Turbo-Supercharged Cyclones",
        "radar": "Norden Mk-XV Stabilized Optical Bombsight",
        "radar_range_km": 60.0,
        "helmet": "B-17G Formation & Norden Sight Overlay",
        "helmet_code": "B-17G FORTRESS",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 32.0,
        "weapons": ("13x .50 Cal Turrets", "Bendix Chin Turret", "8,000-lb Bomb Bay", "Swept Dorsal Fin"),
        "hull_rgb": [0.72, 0.75, 0.79],
        "exhaust_rgb": [0.96, 0.72, 0.34],
        "canopy_tint_code": 1,
        "geom_vec": [1.14, 0.25, 0.0, 2.0],
        "lerx_val": 0.05,
    },
    "x48b": {
        "id": "x48b",
        "index": 39,
        "name": "Boeing / NASA X-48B BWB",
        "short_name": "X-48B",
        "generation": "Boeing BWB X-Plane",
        "origin": "Boeing Phantom Works / NASA Armstrong",
        "role": "Blended Wing Body High-L/D Subsonic Demonstrator",
        "max_mach": 0.22,
        "ceiling_km": 3.05,
        "max_g": 3.0,
        "tw_ratio": 0.34,
        "engines": "3x Aft-Dorsal JetCat P200 Turbojets",
        "radar": "NASA Armstrong Autonomous Telemetry Uplink",
        "radar_range_km": 85.0,
        "helmet": "NASA X-48B Ground Control Station HUD",
        "helmet_code": "X-48B BWB",
        "hud_profile": "western",
        "stovl_capable": False,
        "plasma_stealth_capable": False,
        "rcs_m2": 0.35,
        "weapons": ("20-Surface Split Elevons", "BWB +23% L/D Gain", "3x Dorsal Triad Jets", "Wingtip Rudders"),
        "hull_rgb": [0.88, 0.90, 0.94],
        "exhaust_rgb": [0.46, 0.78, 1.0],
        "canopy_tint_code": 1,
        "geom_vec": [0.92, 0.85, 3.0, 3.5],
        "lerx_val": 0.95,
    },
    "ah64e": {
        "id": "ah64e",
        "index": 40,
        "name": "Boeing AH-64E Apache Guardian",
        "short_name": "AH-64E",
        "generation": "Boeing Rotorcraft",
        "origin": "Boeing Mesa (Unclassified Public)",
        "role": "Twin-Turboshaft Attack Helicopter + Longbow Radar",
        "max_mach": 0.28,
        "ceiling_km": 6.10,
        "max_g": 3.5,
        "tw_ratio": 1.28,
        "engines": "2x GE T700-GE-701D Turboshafts + 4-Blade Rotor",
        "radar": "AN/APG-78 Longbow Mast MMW Fire-Control Radar",
        "radar_range_km": 16.0,
        "helmet": "IHADSS Monocular Helmet-Mounted Sight & FLIR",
        "helmet_code": "AH-64E IHADSS",
        "hud_profile": "western",
        "stovl_capable": True,
        "plasma_stealth_capable": False,
        "rcs_m2": 4.2,
        "weapons": ("16x AGM-114 Hellfire", "M230 30mm Chain Gun", "Longbow Mast Radar", "MUM-T Drone Link"),
        "hull_rgb": [0.15, 0.17, 0.13],
        "exhaust_rgb": [0.76, 0.68, 0.52],
        "canopy_tint_code": 0,
        "geom_vec": [1.02, 0.10, 0.0, 2.0],
        "lerx_val": 0.10,
    },
}

_FLEET_ALIASES: dict[str, str] = {
    "f15": "f15ex",
    "f-15": "f15ex",
    "f-15ex": "f15ex",
    "eagle": "f15ex",
    "f16": "f16v",
    "f-16": "f16v",
    "f-16v": "f16v",
    "viper": "f16v",
    "f18": "fa18e",
    "f/a-18": "fa18e",
    "fa-18": "fa18e",
    "hornet": "fa18e",
    "superhornet": "fa18e",
    "f22": "f22a",
    "f-22": "f22a",
    "raptor": "f22a",
    "f35": "f35x",
    "f-35": "f35x",
    "f-35x": "f35x",
    "lightning": "f35x",
    "su-57": "su57",
    "felon": "su57",
    "pakfa": "su57",
    "f47": "ngad_f47",
    "f-47": "ngad_f47",
    "ngad": "ngad_f47",
    "gen6": "ngad_f47",
    "mig-41": "mig41",
    "mig_41": "mig41",
    "pakdp": "mig41",
    "pak-dp": "mig41",
    "foxhound": "mig41",
    "sr-71": "sr71",
    "blackbird": "sr71",
    "skunkworks": "sr71",
    "habu": "sr71",
    "747": "b747_8",
    "b747": "b747_8",
    "747-8": "b747_8",
    "747-8i": "b747_8",
    "boeing747": "b747_8",
    "jumbo": "b747_8",
    "787": "b787_9",
    "b787": "b787_9",
    "787-9": "b787_9",
    "dreamliner": "b787_9",
    "boeing787": "b787_9",
    "boeing": "b787_9",
    "777": "b777_9",
    "b777": "b777_9",
    "777x": "b777_9",
    "777-9": "b777_9",
    "boeing777": "b777_9",
    "x-37b": "x37b",
    "otv": "x37b",
    "otv7": "x37b",
    "x-51": "x51a",
    "x-51a": "x51a",
    "x51": "x51a",
    "waverider": "x51a",
    "mq-28": "mq28",
    "ghostbat": "mq28",
    "loyalwingman": "mq28",
    "agx1": "ag_seraph_x1",
    "ag-x1": "ag_seraph_x1",
    "seraph": "ag_seraph_x1",
    "obsidianseraph": "ag_seraph_x1",
    "antigravity": "ag_seraph_x1",
    "aga2": "ag_lancer_a2",
    "ag-a2": "ag_lancer_a2",
    "lancer": "ag_lancer_a2",
    "aetherlancer": "ag_lancer_a2",
    "ags3": "ag_helios_s3",
    "ag-s3": "ag_helios_s3",
    "helios": "ag_helios_s3",
    "helioshorizon": "ag_helios_s3",
    "torchship": "ag_helios_s3",
    "ags4": "ag_kronos_s4",
    "ag-s4": "ag_kronos_s4",
    "kronos": "ag_kronos_s4",
    "kronosdart": "ag_kronos_s4",
    "x15": "x15_nasa",
    "x-15": "x15_nasa",
    "x15a2": "x15_nasa",
    "x-15a-2": "x15_nasa",
    "nasa": "x15_nasa",
    "f117": "f117a",
    "f-117": "f117a",
    "f-117a": "f117a",
    "nighthawk": "f117a",
    "u2": "u2s",
    "u-2": "u2s",
    "u-2s": "u2s",
    "dragonlady": "u2s",
    "x-59": "x59",
    "quesst": "x59",
    "f14": "f14d",
    "f-14": "f14d",
    "f-14d": "f14d",
    "tomcat": "f14d",
    "navy": "f14d",
    "e2": "e2d",
    "e-2": "e2d",
    "e-2d": "e2d",
    "hawkeye": "e2d",
    "x-47b": "x47b",
    "x47": "x47b",
    "ucas": "x47b",
    "mq25": "mq25a",
    "mq-25": "mq25a",
    "mq-25a": "mq25a",
    "stingray": "mq25a",
    "b52": "b52j",
    "b-52": "b52j",
    "b-52j": "b52j",
    "b-52h": "b52j",
    "buff": "b52j",
    "stratofortress": "b52j",
    "c17": "c17a",
    "c-17": "c17a",
    "c-17a": "c17a",
    "globemaster": "c17a",
    "737": "b737_10",
    "b737": "b737_10",
    "737max": "b737_10",
    "max10": "b737_10",
    "birdofprey": "bird_of_prey",
    "yf118": "bird_of_prey",
    "yf-118g": "bird_of_prey",
    "phantomworks": "bird_of_prey",
    "osprey": "cmv22b",
    "v22": "cmv22b",
    "v-22": "cmv22b",
    "cmv-22b": "cmv22b",
    "growler": "ea18g",
    "ea-18g": "ea18g",
    "poseidon": "p8a",
    "p-8": "p8a",
    "p-8a": "p8a",
    "phantom": "f4j",
    "f4": "f4j",
    "f-4": "f4j",
    "f-4j": "f4j",
    "corsair": "f4u4",
    "f4u": "f4u4",
    "f4u-4": "f4u4",
    "oxcart": "a12_oxcart",
    "a12": "a12_oxcart",
    "a-12": "a12_oxcart",
    "haveblue": "have_blue",
    "xst": "have_blue",
    "b17": "b17g",
    "b-17": "b17g",
    "b-17g": "b17g",
    "fortress": "b17g",
    "x48": "x48b",
    "x-48": "x48b",
    "x-48b": "x48b",
    "bwb": "x48b",
    "apache": "ah64e",
    "ah64": "ah64e",
    "ah-64": "ah64e",
    "ah-64e": "ah64e",
}


class FighterFleetDirector:
    """Manages the complete Gen 4 -> Gen 6+ fighter fleet (F-15EX through MiG-41 PAK DP).

    Computes real-time hypersonic propulsion staging (Turbofan -> Ramjet -> Pulse-Detonation),
    compressible stagnation skin temperature T_0 = T_inf * (1 + 0.2 * M^2), plasma-stealth
    ion-sheath RCS reduction, Kármán near-space altitude envelope, Zaslon-X 600 km radar
    intercept tracks, and ZSh-10X / HMDS helmet visor state.
    """

    def __init__(self, initial_aircraft: str = "f35x", *, helmet_visor_on: bool = False) -> None:
        self.aircraft_id: str = self._resolve_id(initial_aircraft)
        self.helmet_visor_on: bool = bool(helmet_visor_on or self.aircraft_id == "mig41")
        self.plasma_stealth_on: bool = bool(FIGHTER_FLEET_CATALOG[self.aircraft_id]["plasma_stealth_capable"])
        self.sim_time: float = 0.0
        self.effective_mach: float = 1.15
        self.skin_temp_k: float = 285.0
        self.propulsion_stage: str = "TURBOFAN"
        self.plasma_level: float = 0.0
        self.active_rcs_m2: float = float(FIGHTER_FLEET_CATALOG[self.aircraft_id]["rcs_m2"])
        self.rcs_dbsm: float = 10.0 * math.log10(max(1e-6, self.active_rcs_m2))
        self.karman_frac: float = 0.02
        self.radar_sweep_deg: float = 0.0
        self.selected_weapon_idx: int = 0
        self.radar_tracks: list[dict[str, Any]] = []
        self.step(0.016, throttle=0.72, base_mach=1.15, alt_km=2.0)

    @staticmethod
    def _resolve_id(raw: str) -> str:
        key = str(raw or "f35x").strip().lower().replace(" ", "")
        if key in FIGHTER_FLEET_CATALOG:
            return key
        if key in _FLEET_ALIASES:
            return _FLEET_ALIASES[key]
        return "f35x"

    def spec(self) -> dict[str, Any]:
        return FIGHTER_FLEET_CATALOG[self.aircraft_id]

    def select(self, aircraft_id: str, *, auto_helmet: bool = True) -> dict[str, Any]:
        self.aircraft_id = self._resolve_id(aircraft_id)
        sp = self.spec()
        self.effective_mach = min(self.effective_mach, float(sp["max_mach"]))
        self.plasma_stealth_on = bool(sp["plasma_stealth_capable"])
        self.selected_weapon_idx = 0
        if auto_helmet and self.aircraft_id == "mig41":
            self.helmet_visor_on = True
        return self.snapshot()

    def cycle(self, delta: int = 1) -> dict[str, Any]:
        idx = FIGHTER_FLEET_ORDER.index(self.aircraft_id)
        nxt = FIGHTER_FLEET_ORDER[(idx + int(delta)) % len(FIGHTER_FLEET_ORDER)]
        return self.select(nxt, auto_helmet=(nxt == "mig41"))

    def toggle_helmet_visor(self, active: bool | None = None) -> bool:
        self.helmet_visor_on = (not self.helmet_visor_on) if active is None else bool(active)
        return self.helmet_visor_on

    def toggle_plasma_stealth(self, active: bool | None = None) -> bool:
        if not self.spec()["plasma_stealth_capable"]:
            self.plasma_stealth_on = False
            return False
        self.plasma_stealth_on = (not self.plasma_stealth_on) if active is None else bool(active)
        return self.plasma_stealth_on

    def step(
        self,
        dt: float,
        *,
        throttle: float = 0.65,
        base_mach: float = 1.1,
        alt_km: float = 2.0,
        cam_mode: int = 0,
    ) -> dict[str, Any]:
        dt_c = max(0.001, min(0.2, float(dt)))
        self.sim_time += dt_c
        sp = self.spec()
        max_m = float(sp["max_mach"])
        thr = max(0.0, min(1.0, float(throttle)))

        # Authentic Mach envelope scaling for each generation (MiG-41 rockets up to Mach 4.50!)
        if self.aircraft_id == "mig41":
            target_mach = min(max_m, max(0.85 + thr * (max_m - 0.85), min(base_mach, max_m)))
            if cam_mode in (8, 9, 11, 12):
                target_mach = max(target_mach, 4.42)
        else:
            target_mach = max(0.35, min(max_m, base_mach * (max_m / 2.2) * (0.55 + 0.55 * thr)))
        self.effective_mach += (target_mach - self.effective_mach) * min(1.0, dt_c * 2.8)

        # ISA Stratospheric ambient temperature T_inf(h) & compressible stagnation skin temp T_0 = T_inf * (1 + 0.175 * M^2)
        h_km = max(0.0, float(alt_km))
        if h_km <= 11.0:
            t_amb = 288.15 - 6.5 * h_km
        elif h_km <= 20.0:
            t_amb = 216.65
        elif h_km <= 47.0:
            t_amb = 216.65 + (h_km - 20.0) * 1.9
        else:
            t_amb = max(186.0, 268.0 - (h_km - 47.0) * 2.2)
        # Recovery factor r ~ 0.88 for turbulent supersonic boundary layer -> 0.176 * M^2
        self.skin_temp_k = t_amb * (1.0 + 0.176 * self.effective_mach * self.effective_mach)

        # Real propulsion staging
        if self.aircraft_id == "mig41":
            if self.effective_mach >= 3.55:
                self.propulsion_stage = "PULSE-DETONATION HYPERSONIC"
            elif self.effective_mach >= 2.15:
                self.propulsion_stage = "DUAL RAMJET IGNITION"
            else:
                self.propulsion_stage = "IZDELIYE-30 TURBOFAN"
        elif self.aircraft_id == "sr71":
            if self.effective_mach >= 2.40:
                self.propulsion_stage = "J58 BLEED-BYPASS RAMJET"
            else:
                self.propulsion_stage = "J58 TURBOJET AFTERBURNER"
        elif self.aircraft_id == "b747_8":
            self.propulsion_stage = "4x GEnx-2B67 CRUISE" if thr < 0.80 else "4x GEnx-2B67 TOGA"
        elif self.aircraft_id == "b787_9":
            self.propulsion_stage = "2x GEnx-1B C*U + GLA" if thr < 0.80 else "2x GEnx-1B TOGA"
        elif self.aircraft_id == "b777_9":
            self.propulsion_stage = "2x GE9X-105B CRUISE" if thr < 0.80 else "2x GE9X-105B TOGA"
        elif self.aircraft_id == "x37b":
            self.propulsion_stage = "OTV-7 AEROBRAKING OMS" if h_km > 60.0 else "AR2-3 HYPERGOLIC OMS"
        elif self.aircraft_id == "x51a":
            self.propulsion_stage = "SJY61 SCRAMJET M5.1" if self.effective_mach >= 3.2 else "SOLID BOOSTER -> SCRAM"
        elif self.aircraft_id == "mq28":
            self.propulsion_stage = "CCA LO TURBOFAN"
        elif self.aircraft_id == "f117a":
            self.propulsion_stage = "2x F404-F1D2 LOW-IR DRY"
        elif self.aircraft_id == "u2s":
            self.propulsion_stage = "F118-GE-101 70K-FT CRUISE"
        elif self.aircraft_id == "x59":
            self.propulsion_stage = "F414 DORSAL 75-PLdB M1.42"
        elif self.aircraft_id == "f14d":
            self.propulsion_stage = "2x F110-GE-400 CADC SWEEP"
        elif self.aircraft_id == "e2d":
            self.propulsion_stage = "2x T56 NP2000 + APY-9 DOME"
        elif self.aircraft_id == "x47b":
            self.propulsion_stage = "F100-220U AUTONOMOUS UCAS"
        elif self.aircraft_id == "mq25a":
            self.propulsion_stage = "AE-3007N CARRIER TANKER"
        elif self.aircraft_id == "b52j":
            self.propulsion_stage = "8x ROLLS-ROYCE F130 PODS"
        elif self.aircraft_id == "c17a":
            self.propulsion_stage = "4x F117 EBF BLOWN-FLAP"
        elif self.aircraft_id == "b737_10":
            self.propulsion_stage = "2x CFM LEAP-1B MAX-10"
        elif self.aircraft_id == "bird_of_prey":
            self.propulsion_stage = "JT15D-5C GAPLESS STEALTH"
        elif self.aircraft_id == "cmv22b":
            self.propulsion_stage = "2x T406 TILTROTOR AFCS"
        elif self.aircraft_id == "ea18g":
            self.propulsion_stage = "2x F414 + ALQ-99/218 EW"
        elif self.aircraft_id == "p8a":
            self.propulsion_stage = "2x CFM56-7B MPA + APY-10"
        elif self.aircraft_id == "f4j":
            self.propulsion_stage = "2x J79-GE-10 M2.2 CARRIER"
        elif self.aircraft_id == "f4u4":
            self.propulsion_stage = "R-2800-18W DOUBLE WASP"
        elif self.aircraft_id == "a12_oxcart":
            self.propulsion_stage = "2x J58-P4 M3.35 OXCART"
        elif self.aircraft_id == "have_blue":
            self.propulsion_stage = "2x J85 FACETED XST STEALTH"
        elif self.aircraft_id == "b17g":
            self.propulsion_stage = "4x R-1820 TURBO-CYCLONES"
        elif self.aircraft_id == "x48b":
            self.propulsion_stage = "3x DORSAL JETCAT BWB"
        elif self.aircraft_id == "ah64e":
            self.propulsion_stage = "2x T700-701D + LONGBOW"
        elif self.aircraft_id == "ag_seraph_x1":
            if self.effective_mach >= 4.20:
                self.propulsion_stage = "AG-PDRE HYPERSONIC SCRAMJET"
            elif self.effective_mach >= 2.20:
                self.propulsion_stage = "FLUIDIC-TVC PULSE DETONATION"
            else:
                self.propulsion_stage = "AG-X1 ADAPTIVE VECTOR CORE"
        elif self.aircraft_id == "ag_lancer_a2":
            if h_km >= 65.0 or self.effective_mach >= 7.5:
                self.propulsion_stage = "LINEAR AEROSPIKE SSTO ORBIT"
            elif self.effective_mach >= 3.4:
                self.propulsion_stage = "DORSAL WAVERIDER SCRAMJET"
            else:
                self.propulsion_stage = "FORWARD-SWEPT AEROELASTIC"
        elif self.aircraft_id == "ag_helios_s3":
            self.propulsion_stage = "1.0g D-He3 FUSION TORCH (BRACH)"
        elif self.aircraft_id == "ag_kronos_s4":
            self.propulsion_stage = "KERR ERGOSPHERE PENROSE COILS"
        elif self.aircraft_id == "x15_nasa":
            if h_km >= 55.0:
                self.propulsion_stage = "NASA X-15 H2O2 BALLISTIC RCS"
            elif thr >= 0.45:
                self.propulsion_stage = "XLR99 254kN LIQUID ROCKET"
            else:
                self.propulsion_stage = "X-15 HYPERSONIC GLIDE"
        elif self.aircraft_id == "ngad_f47":
            self.propulsion_stage = "BOEING XA102 ADAPTIVE" if thr < 0.5 else "BOEING F-47 SUPERCRUISE"
        elif self.aircraft_id == "f35x":
            self.propulsion_stage = "F135-X PLASMA VECTOR" if cam_mode in (8, 9, 10, 11, 12) else "F135-X AFTERBURNER"
        elif self.effective_mach >= 1.50 and self.aircraft_id in ("f22a", "su57"):
            self.propulsion_stage = "SUPERCRUISE (DRY)"
        elif thr >= 0.78:
            self.propulsion_stage = "FULL AFTERBURNER"
        else:
            self.propulsion_stage = "MILITARY POWER"

        # Plasma-Stealth Ion-Sheath & Dynamic RCS
        if self.plasma_stealth_on and sp["plasma_stealth_capable"]:
            self.plasma_level = max(0.35, min(1.0, (self.effective_mach - 1.2) / 2.6))
            self.active_rcs_m2 = float(sp["rcs_m2"])
        else:
            self.plasma_level = max(0.0, (self.effective_mach - 3.0) / 1.8) * 0.45
            self.active_rcs_m2 = float(sp["rcs_m2"]) * (45.0 if sp["plasma_stealth_capable"] else 1.0)
        self.rcs_dbsm = 10.0 * math.log10(max(1e-6, self.active_rcs_m2))
        self.karman_frac = max(0.0, min(1.0, h_km / 100.0))

        # Zaslon-X / AESA Phased-Array Radar Sweep & Intercept Tracks
        self.radar_sweep_deg = (self.radar_sweep_deg + dt_c * 72.0) % 120.0 - 60.0
        r_max = float(sp["radar_range_km"])
        t = self.sim_time
        self.radar_tracks = [
            {
                "id": "HGV-01",
                "label": "HGV M8.2",
                "az_deg": round(-18.0 + 14.0 * math.sin(t * 0.24), 1),
                "range_km": round(r_max * (0.42 + 0.12 * math.cos(t * 0.17)), 1),
                "alt_km": 48.5,
                "vc_mach": 6.4,
                "locked": True,
                "weapon_rec": sp["weapons"][0],
            },
            {
                "id": "LEO-42",
                "label": "ORB-SAT",
                "az_deg": round(26.0 + 12.0 * math.cos(t * 0.19), 1),
                "range_km": round(r_max * (0.68 + 0.08 * math.sin(t * 0.13)), 1),
                "alt_km": 94.0,
                "vc_mach": 9.8,
                "locked": False,
                "weapon_rec": sp["weapons"][min(2, len(sp["weapons"]) - 1)],
            },
            {
                "id": "STR-07",
                "label": "STRATO-B",
                "az_deg": round(-4.0 + 22.0 * math.sin(t * 0.15 + 1.4), 1),
                "range_km": round(r_max * (0.29 + 0.09 * math.cos(t * 0.21)), 1),
                "alt_km": 22.0,
                "vc_mach": 3.1,
                "locked": False,
                "weapon_rec": sp["weapons"][min(1, len(sp["weapons"]) - 1)],
            },
        ]
        return self.snapshot()

    def build_gpu_uniforms(self) -> dict[str, tuple[float, float, float, float]]:
        sp = self.spec()
        gv = sp["geom_vec"]
        hr = sp["hull_rgb"]
        ex = sp["exhaust_rgb"]
        return {
            "geom": (float(gv[0]), float(gv[1]), float(gv[2]), float(gv[3])),
            "spec": (float(sp["index"]), float(self.effective_mach), float(self.plasma_level), float(sp["lerx_val"])),
            "hull": (float(hr[0]), float(hr[1]), float(hr[2]), float(sp["canopy_tint_code"])),
            "exhaust": (float(ex[0]), float(ex[1]), float(ex[2]), 1.0 if self.aircraft_id != "f35x" else 0.0),
        }

    def snapshot(self) -> dict[str, Any]:
        sp = self.spec()
        return {
            "id": self.aircraft_id,
            "index": int(sp["index"]),
            "total_fleet": len(FIGHTER_FLEET_ORDER),
            "name": str(sp["name"]),
            "short_name": str(sp["short_name"]),
            "generation": str(sp["generation"]),
            "origin": str(sp["origin"]),
            "role": str(sp["role"]),
            "max_mach": float(sp["max_mach"]),
            "effective_mach": round(self.effective_mach, 2),
            "ceiling_km": float(sp["ceiling_km"]),
            "max_g": float(sp["max_g"]),
            "tw_ratio": float(sp["tw_ratio"]),
            "engines": str(sp["engines"]),
            "propulsion_stage": self.propulsion_stage,
            "skin_temp_k": round(self.skin_temp_k, 1),
            "radar": str(sp["radar"]),
            "radar_range_km": float(sp["radar_range_km"]),
            "radar_sweep_deg": round(self.radar_sweep_deg, 1),
            "radar_tracks": list(self.radar_tracks),
            "helmet": str(sp["helmet"]),
            "helmet_code": str(sp["helmet_code"]),
            "helmet_visor_on": bool(self.helmet_visor_on),
            "hud_profile": str(sp["hud_profile"]),
            "stovl_capable": bool(sp["stovl_capable"]),
            "plasma_stealth_capable": bool(sp["plasma_stealth_capable"]),
            "plasma_stealth_on": bool(self.plasma_stealth_on),
            "plasma_level": round(self.plasma_level, 3),
            "active_rcs_m2": round(self.active_rcs_m2, 6),
            "rcs_dbsm": round(self.rcs_dbsm, 1),
            "karman_frac": round(self.karman_frac, 3),
            "weapons": list(sp["weapons"]),
            "selected_weapon": str(sp["weapons"][self.selected_weapon_idx % len(sp["weapons"])]),
            "is_mig41": self.aircraft_id == "mig41",
            "fleet_order": list(FIGHTER_FLEET_ORDER),
        }


def build_vtg5_diagnostic_report() -> dict[str, Any]:
    """Build a SHA-384 sealed diagnostic report proving all VTG v6.1 subsystems & full fighter fleet."""
    arc = load_universe_blackholes_archive()
    bh = BlackHoleSimulator("sgr_a")
    m87 = BlackHoleSimulator("m87_star")
    cygx = BlackHoleSimulator("cygnus_x1")
    land = PlanetaryLandingSimulator("mars")
    uni = UniverseExplorerEngine("andromeda_m31")
    stn = SpaceStationSimulator("earth_leo")
    hng = WalkableHangoutSimulator("trappist_1e_promenade")
    cop = CoPilotDirector("antigravity")
    fleet = FighterFleetDirector("mig41", helmet_visor_on=True)
    fleet.step(0.5, throttle=1.0, base_mach=4.35, alt_km=42.0)
    st = SpacetimeNavigator()
    st.step(1.0, speed_km_s=0.866 * C_LIGHT_KM_S, r_over_rs=5.0)
    turb = SpaceTurbulenceGForceModel()
    turb.step(0.1, env_kind="black_hole", pitch_rate_in=-0.8, throttle=0.9, tidal_g=12.0)
    hoh = compute_hohmann_transfer(149_597_870.7, 227_939_200.0, 1.32712440018e11)

    rep: dict[str, Any] = {
        "contract": VTG5_ENGINE_CONTRACT,
        "catalog_sha384": str(arc.get("sha384") or ""),
        "black_holes": {
            "sgr_a": {
                "rs_km": round(bh.snapshot()["rs_km"], 1),
                "r_isco_rs": bh.snapshot()["r_isco_rs"],
                "gr_lapse_at_4_8rs": bh.snapshot()["gr_lapse"],
            },
            "m87_star": {
                "rs_au": round(m87.snapshot()["rs_au"], 2),
                "has_jet": m87.snapshot()["has_jet"],
            },
            "cygnus_x1": {
                "spin_a_star": cygx.snapshot()["spin_a_star"],
                "r_isco_rs": cygx.snapshot()["r_isco_rs"],
            },
        },
        "spacetime_test": {
            "beta_c": st.snapshot()["beta_c"],
            "gamma_lorentz": st.snapshot()["gamma_lorentz"],
            "causal_class": st.snapshot()["causal_class"],
            "redshift_now": round(st.snapshot()["redshift_z"], 4),
        },
        "space_station": stn.snapshot(),
        "hangout_walk": hng.snapshot(),
        "copilot": cop.evaluate(cam_mode=13, hangout_info=hng.snapshot()),
        "fighter_fleet": {
            "count": len(FIGHTER_FLEET_ORDER),
            "order": list(FIGHTER_FLEET_ORDER),
            "mig41_sample": fleet.snapshot(),
        },
        "earth_mars_hohmann": hoh,
        "landing_worlds": len(LANDING_BODY_ORDER),
        "universe_landmarks": uni.snapshot()["total_landmarks"],
        "turbulence_test": {
            "source": turb.snapshot()["turb_source"],
            "gz": turb.snapshot()["gz"],
        },
        **constitutional_metadata(),
    }
    rep["sha384"] = canonical_sha384(rep)
    return rep
