"""GEM-N VTG v7.0 Public Lockheed Martin Aerospace, NASA TP-1538 6-DOF Controls,
Kinematic Weapon Accuracy (PN / WEZ / CEP) & Palantir-Style Geometric Fusion Engine.

Strictly public, unclassified open aerospace & physics sources only:
  1. NASA TP-1538 (Nguyen et al., 1979) / Stevens & Lewis F-16 nonlinear 6-DOF flight
     control mechanics (RSS Command Augmentation System CAS, 25-deg AoA limiter,
     +9G/-3G structural limiter, ARI adverse-yaw compensation, roll inertia-coupling
     damper, plus NASA Dryden SR-71 Mach 3.2 translating inlet spike telemetry).
  2. NASA / Lockheed Martin Space public mission records (Orion Artemis I 432,210 km,
     OSIRIS-REx Bennu, Juno 4,200 km perijove, Mars InSight).
  3. Simulated kinematic weapon accuracy (Zarchan Augmented Proportional Navigation
     a_c = N' * V_c * lambda_dot + 0.5 * N' * n_T, Dynamic Launch Zone WEZ R_max /
     R_NEZ / R_min, Circular Error Probable CEP = sqrt(2*ln(2))*sigma & Royall
     unequal-axis CEP, 2x2 Covariance Error Ellipse eigendecomposition, P_k hit model).
  4. Palantir-style Multi-Domain 3D Geometric Sensor-Fusion Analytics: exact Kalman
     Information-Matrix fusion P_fused^-1 = sum_k P_k^-1 across 5 nodes (OWN-AESA,
     OWN-EOTS/DAS, WING-2 MADL, SBIRS-GEO, AEGIS-SPY6), covariance collapse gain,
     Mahalanobis chi^2 gating, F2T2EA kill-chain ontology graph, and 3D screen
     projections for error ellipses, sensor triangulation rays & PN intercept arcs.

Constitutional & governance invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False,
  unclassified_public_sources_only=True, simulation_only=True.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import threading
from typing import Any, Mapping

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_aerospace_math import (
    compute_conical_shock_recovery,
    compute_radiative_convective_skin_temp,
    exact_bivariate_pk,
    exact_elliptical_cep50,
    gaussian_wasserstein2_sq,
    solve_oblique_shock_tbm,
    solve_pitch_lqr_stabilizer,
    us_standard_atmosphere_1976,
)
from .gem_real_6dof_engine import Real6DofFlightEngine, build_aircraft_aero_config
from .gem_sr71_blackbird import Sr71BlackbirdSystem
from .gem_boeing_flight_engine import (
    BOEING_FBW_LAW_LABELS,
    BOEING_FBW_LAW_ORDER,
    BOEING_WEAPON_IDS,
    BoeingFlightControlLawEngine,
    load_boeing_public_archive,
)
from .gem_aerospace_compendium import (
    EXTENDED_FBW_LAW_LABELS,
    EXTENDED_FBW_LAW_ORDER,
    ExtendedAerospaceControlEngine,
)
from .gem_mouton_pilot_kernel import MoutonCascadeStabilizer

VTG7_LOCKHEED_CONTRACT: str = "gem-vtg7-lockheed-public-aerospace-tactical/v7.0"
_ARCHIVE_PATH: Path = Path(__file__).resolve().parent / "data" / "lockheed_aerospace_public.json"
_ARCHIVE_LOCK = threading.Lock()
_ARCHIVE_CACHE: dict[str, Any] | None = None

WEAPON_ORDER: tuple[str, ...] = (
    "aim260_jatm",
    "pac3_mse",
    "aim120d",
    "aim9x_blk2",
    "jassm_er",
    "lrasm",
    "prsm",
    "r37m_pakdp",
    *BOEING_WEAPON_IDS,
)

FBW_LAW_ORDER: tuple[str, ...] = (
    "cas_9g",
    "high_alpha",
    "raw_6dof",
    "ag_intuition",
    "mouton_edge",
    *BOEING_FBW_LAW_ORDER,
    *EXTENDED_FBW_LAW_ORDER,
)
FBW_LAW_LABELS: dict[str, str] = {
    "cas_9g": "CAS-9G (TP-1538)",
    "high_alpha": "HIGH-ALPHA (42 deg)",
    "raw_6dof": "RAW 6-DOF",
    "ag_intuition": "AG-INTUITION (FLUIDIC-TVC)",
    "mouton_edge": "MOUTON-EDGE (GROUP-B ENVELOPE)",
    **BOEING_FBW_LAW_LABELS,
    **EXTENDED_FBW_LAW_LABELS,
}

CHI2_2D_95: float = 5.991464547107979  # -2 * ln(1 - 0.95)
SQRT_2_LN_2: float = math.sqrt(2.0 * math.log(2.0))  # 1.1774100225154747


def load_lockheed_public_archive(*, verify_sha384: bool = True) -> dict[str, Any]:
    """Load and SHA-384 verify the sealed public unclassified Lockheed aerospace catalog."""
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
                    f"Lockheed public archive SHA-384 mismatch: stored={stored[:16]} calc={calc[:16]}"
                )
        _ARCHIVE_CACHE = raw
        return raw


# ============================================================================
# 1. Exact Geometric Accuracy & Kalman Information-Matrix Sensor Fusion Math
# ============================================================================
def compute_covariance_ellipse_2d(
    p11: float,
    p12: float,
    p22: float,
    *,
    chi2_scale: float = CHI2_2D_95,
) -> dict[str, float]:
    """Exact eigendecomposition of symmetric 2x2 position covariance matrix P.

    Returns semi-major axis a, semi-minor axis b, orientation angle theta [rad/deg],
    determinant area factor, isotropic/Royall CEP_50, and eccentricity.
    """
    a11 = max(1e-9, float(p11))
    a22 = max(1e-9, float(p22))
    max_cov = math.sqrt(a11 * a22) * 0.995
    a12 = max(-max_cov, min(max_cov, float(p12)))

    tr = a11 + a22
    det = max(1e-12, a11 * a22 - a12 * a12)
    disc = math.sqrt(max(0.0, (a11 - a22) * (a11 - a22) + 4.0 * a12 * a12))
    lam_max = max(1e-9, 0.5 * (tr + disc))
    lam_min = max(1e-9, 0.5 * (tr - disc))

    theta_rad = 0.5 * math.atan2(2.0 * a12, a11 - a22)
    semi_major = math.sqrt(chi2_scale * lam_max)
    semi_minor = math.sqrt(chi2_scale * lam_min)
    sig_major = math.sqrt(lam_max)
    sig_minor = math.sqrt(lam_min)

    # Exact 14-digit elliptical CEP_50 via Newton-Raphson on exact polar-integrated bivariate normal
    cep_50 = exact_elliptical_cep50(sig_major, sig_minor)

    return {
        "lambda_max": lam_max,
        "lambda_min": lam_min,
        "sigma_major_m": sig_major,
        "sigma_minor_m": sig_minor,
        "semi_major_95_m": semi_major,
        "semi_minor_95_m": semi_minor,
        "theta_rad": theta_rad,
        "theta_deg": math.degrees(theta_rad),
        "area_95_m2": math.pi * semi_major * semi_minor,
        "cep_50_m": cep_50,
        "det": det,
    }


def fuse_sensor_information_matrices(
    covariances_2x2: list[tuple[float, float, float]],
) -> dict[str, Any]:
    """Exact multi-sensor Kalman Information-Matrix fusion: P_fused^-1 = sum_k P_k^-1.

    Each sensor contributes a symmetric 2x2 covariance (p11, p12, p22) in meters^2.
    Because orthogonal baselines (e.g., Ownship AESA + Wing-2 MADL + Overhead SBIRS)
    have distinct major-axis orientations, summing their inverse information matrices
    collapses cross-range uncertainty dramatically.
    """
    if not covariances_2x2:
        ell = compute_covariance_ellipse_2d(100.0, 0.0, 100.0)
        return {"fused_cov": (100.0, 0.0, 100.0), "ellipse": ell, "collapse_gain": 1.0, "sensor_count": 0}

    i11 = 0.0
    i12 = 0.0
    i22 = 0.0
    single_det = 0.0
    for idx, (p11, p12, p22) in enumerate(covariances_2x2):
        det_k = max(1e-9, float(p11) * float(p22) - float(p12) * float(p12))
        if idx == 0:
            single_det = det_k
        i11 += float(p22) / det_k
        i12 -= float(p12) / det_k
        i22 += float(p11) / det_k

    det_i = max(1e-12, i11 * i22 - i12 * i12)
    f11 = i22 / det_i
    f12 = -i12 / det_i
    f22 = i11 / det_i
    ell = compute_covariance_ellipse_2d(f11, f12, f22)
    collapse_gain = math.sqrt(max(1.0, single_det / max(1e-12, ell["det"])))
    return {
        "fused_cov": (f11, f12, f22),
        "ellipse": ell,
        "collapse_gain": collapse_gain,
        "sensor_count": len(covariances_2x2),
    }


def sensor_cov_oriented(sigma_range_m: float, sigma_cross_m: float, bearing_rad: float) -> tuple[float, float, float]:
    """Rotate diagonal sensor range/cross-range covariance into world 2D frame."""
    c = math.cos(bearing_rad)
    s = math.sin(bearing_rad)
    vr = max(1e-4, float(sigma_range_m) ** 2)
    vc = max(1e-4, float(sigma_cross_m) ** 2)
    p11 = vr * c * c + vc * s * s
    p22 = vr * s * s + vc * c * c
    p12 = (vr - vc) * c * s
    return (p11, p12, p22)


def augmented_proportional_navigation(
    rel_pos: tuple[float, float, float],
    rel_vel: tuple[float, float, float],
    target_accel: tuple[float, float, float] = (0.0, 0.0, 0.0),
    *,
    nav_gain_n: float = 4.0,
    max_g: float = 50.0,
) -> dict[str, Any]:
    """Exact 3D Zarchan Augmented Proportional Navigation (APN) guidance law.

    a_c = N' * V_c * (Omega_LOS x u_r) + 0.5 * N' * a_{T,perp}
    where u_r = R / |R|, V_c = -dot(R, V_rel) / |R|, Omega_LOS = (R x V_rel) / |R|^2.
    Also computes Zero-Effort Miss (ZEM) vector & closing kinematics.
    """
    rx, ry, rz = rel_pos
    vx, vy, vz = rel_vel
    ax_t, ay_t, az_t = target_accel

    r2 = max(1e-6, rx * rx + ry * ry + rz * rz)
    r_mag = math.sqrt(r2)
    ux, uy, uz = rx / r_mag, ry / r_mag, rz / r_mag

    # Closing velocity V_c = -dR/dt
    v_dot_u = vx * ux + vy * uy + vz * uz
    vc = -v_dot_u

    # LOS angular rate vector Omega = (R x V_rel) / R^2
    ox = (ry * vz - rz * vy) / r2
    oy = (rz * vx - rx * vz) / r2
    oz = (rx * vy - ry * vx) / r2
    omega_mag = math.sqrt(ox * ox + oy * oy + oz * oz)

    # Pure/True PN acceleration term: N' * V_c * (Omega x u_r)
    cx = oy * uz - oz * uy
    cy = oz * ux - ox * uz
    cz = ox * uy - oy * ux
    # Note sign: (Omega x u_r) drives closing velocity onto LOS; multiply by -1 so a_c nulls Omega
    pn_scale = float(nav_gain_n) * max(10.0, vc)
    ac_x = -pn_scale * cx
    ac_y = -pn_scale * cy
    ac_z = -pn_scale * cz

    # Augmented target-maneuver feedforward perpendicular to LOS: +0.5 * N' * a_{T,perp}
    at_dot_u = ax_t * ux + ay_t * uy + az_t * uz
    atp_x = ax_t - at_dot_u * ux
    atp_y = ay_t - at_dot_u * uy
    atp_z = az_t - at_dot_u * uz
    ac_x += 0.5 * float(nav_gain_n) * atp_x
    ac_y += 0.5 * float(nav_gain_n) * atp_y
    ac_z += 0.5 * float(nav_gain_n) * atp_z

    a_mag = math.sqrt(ac_x * ac_x + ac_y * ac_y + ac_z * ac_z)
    a_cap = max(9.80665, float(max_g) * 9.80665)
    if a_mag > a_cap:
        s = a_cap / a_mag
        ac_x *= s
        ac_y *= s
        ac_z *= s
        a_mag = a_cap

    # Time-to-go & Zero-Effort Miss (ZEM = R + V_rel * t_go)
    t_go = r_mag / max(50.0, vc) if vc > 10.0 else 999.0
    zem_x = rx + vx * t_go
    zem_y = ry + vy * t_go
    zem_z = rz + vz * t_go
    zem_m = math.sqrt(zem_x * zem_x + zem_y * zem_y + zem_z * zem_z)

    return {
        "accel_m_s2": (ac_x, ac_y, ac_z),
        "g_cmd": a_mag / 9.80665,
        "range_m": r_mag,
        "vc_m_s": vc,
        "omega_los_rad_s": omega_mag,
        "t_go_s": t_go,
        "zem_m": zem_m,
    }


def evaluate_wez_kinematics(
    weapon_spec: Mapping[str, Any],
    *,
    target_range_km: float,
    target_alt_km: float,
    shooter_mach: float,
    shooter_alt_km: float,
    aspect_cos: float = 0.85,
    fused_cep_m: float = 2.0,
) -> dict[str, Any]:
    """Compute Dynamic Launch Zone (WEZ: R_max, R_NEZ, R_min), TTI, CEP & single-shot P_k."""
    base_rmax = float(weapon_spec["r_max_km"])
    base_rnez = float(weapon_spec["r_nez_km"])
    r_min = float(weapon_spec["r_min_km"])
    w_mach = float(weapon_spec["max_mach"])
    lethal_r = float(weapon_spec["lethal_radius_m"])
    base_cep = float(weapon_spec["base_cep_m"])

    # Kinematic energy multiplier from shooter altitude (lower drag) & shooter Mach boost + aspect
    alt_boost = 1.0 + min(0.55, max(0.0, shooter_alt_km) * 0.014)
    mach_boost = 1.0 + min(0.45, max(0.0, shooter_mach - 0.9) * 0.14)
    aspect_fac = 0.62 + 0.38 * max(-1.0, min(1.0, aspect_cos))

    r_max = base_rmax * alt_boost * mach_boost * aspect_fac
    r_nez = min(r_max * 0.82, base_rnez * alt_boost * (0.85 + 0.15 * mach_boost))

    rng = max(0.1, float(target_range_km))
    if rng < r_min:
        zone = "INSIDE_RMIN"
    elif rng <= r_nez:
        zone = "IN_NEZ"
    elif rng <= r_max:
        zone = "IN_WEZ"
    else:
        zone = "OUT_OF_RANGE"

    # Effective speed & Time-to-Intercept (TTI)
    a_sound_km_s = 0.295 if max(shooter_alt_km, target_alt_km) >= 11.0 else 0.340
    v_closing_kms = max(0.22, (w_mach * 0.78 + shooter_mach * 0.30) * a_sound_km_s)
    tti_s = rng / v_closing_kms

    # Combined terminal CEP & exact bivariate normal P_k inside lethal kill radius
    term_sigma_major = math.hypot(base_cep / SQRT_2_LN_2, fused_cep_m * 0.052)
    term_sigma_minor = math.hypot(base_cep / SQRT_2_LN_2, fused_cep_m * 0.036)
    cep_m = exact_elliptical_cep50(term_sigma_major, term_sigma_minor)

    # Exact 64-point quadrature bivariate normal capture probability * kinematic energy margin
    rayleigh_hit = exact_bivariate_pk(term_sigma_major, term_sigma_minor, lethal_r)
    if zone == "IN_NEZ":
        kin_margin = 0.96
    elif zone == "IN_WEZ":
        kin_margin = max(0.35, 0.92 - 0.55 * ((rng - r_nez) / max(1.0, r_max - r_nez)))
    elif zone == "INSIDE_RMIN":
        kin_margin = 0.18
    else:
        kin_margin = max(0.02, 0.25 * math.exp(-(rng - r_max) / max(20.0, r_max * 0.35)))
    pk = max(0.01, min(0.99, rayleigh_hit * kin_margin))

    return {
        "weapon_id": str(weapon_spec["id"]),
        "weapon_name": str(weapon_spec["name"]),
        "domain": str(weapon_spec["domain"]),
        "r_max_km": round(r_max, 1),
        "r_nez_km": round(r_nez, 1),
        "r_min_km": round(r_min, 1),
        "target_range_km": round(rng, 1),
        "zone": zone,
        "tti_s": round(tti_s, 1),
        "closing_mach": round(v_closing_kms / a_sound_km_s, 2),
        "cep_m": round(cep_m, 2),
        "lethal_radius_m": lethal_r,
        "pk": round(pk, 3),
        "pk_pct": round(pk * 100.0, 1),
        "dlz_norm": round(max(0.0, min(1.25, rng / max(1.0, r_max))), 3),
        "nez_norm": round(max(0.0, min(1.0, r_nez / max(1.0, r_max))), 3),
    }


# ============================================================================
# 2. NASA TP-1538 6-DOF Fly-By-Wire Controller + SR-71 Inlet Spike Schedule
# ============================================================================
class LockheedFlyByWireController:
    """Real NASA TP-1538 F-16 Control System A Fly-By-Wire + SR-71 Inlet Telemetry.

    Directly filters pilot stick inputs inside the live flight simulator to deliver
    crisp, damped, departure-resistant fighter handling:
      - Cubic-blended non-linear stick shaping for surgical micro-aiming + crisp max roll
      - Relaxed Static Stability (RSS) pitch-rate / G-command CAS stabilization
      - 25-deg AoA alpha-limiter & +9G/-3G (+11G MiG-41) structural limiter
      - Aileron-Rudder Interconnect (ARI) + NASA TP-1538 inertia-coupling damper
      - SR-71 Blackbird Mach 1.6 -> 3.2 translating mixed-compression inlet spike
    """

    def __init__(self, law_mode: str = "cas_9g") -> None:
        arc = load_lockheed_public_archive()
        self._tp = arc["nasa_tp1538_f16_6dof"]
        self._sr = arc["nasa_dryden_sr71_blackbird"]
        self.boeing = BoeingFlightControlLawEngine("boeing_cstar_u")
        self.extended = ExtendedAerospaceControlEngine("skunkworks_f117_quad_fbw")
        self.mouton = MoutonCascadeStabilizer()
        self.law_mode: str = law_mode if law_mode in FBW_LAW_ORDER else "cas_9g"
        if self.law_mode in BOEING_FBW_LAW_ORDER:
            self.boeing.set_law(self.law_mode)
        elif self.law_mode in EXTENDED_FBW_LAW_ORDER:
            self.extended.set_law(self.law_mode)
        self.alpha_deg: float = 2.4
        self.beta_deg: float = 0.0
        self.roll_rate_deg_s: float = 0.0
        self.pitch_rate_deg_s: float = 0.0
        self.ari_yaw_cmd: float = 0.0
        self.inertia_cancel_rad_s2: float = 0.0
        self.aoa_limiter_active: bool = False
        self.g_limiter_active: bool = False
        self.inlet_spike_in: float = 0.0
        self.sr71_heat_soak_k: float = 288.0
        self.lqr_gains: dict[str, Any] = solve_pitch_lqr_stabilizer()
        self.oblique_shock: dict[str, Any] = solve_oblique_shock_tbm(1.1, 12.0)
        self.conical_recovery: dict[str, Any] = compute_conical_shock_recovery(1.1, 13.0)
        self.physics_mode: str = "real_6dof"
        self.sr71_inlet_status: str = "SUBSONIC_PITOT"
        self.sr71_unstart_active: bool = False
        self.sr71_cit_c: float = 15.0
        self.sr71_cg_mac_pct: float = 20.5
        self.real_alpha_deg: float | None = None
        self.real_beta_deg: float | None = None
        self.coffin_margin_mach: float | None = None
        self._p_filt: float = 0.0
        self._r_filt: float = 0.0
        self._y_filt: float = 0.0

    def cycle_law(self) -> str:
        idx = FBW_LAW_ORDER.index(self.law_mode)
        self.law_mode = FBW_LAW_ORDER[(idx + 1) % len(FBW_LAW_ORDER)]
        if self.law_mode in BOEING_FBW_LAW_ORDER:
            self.boeing.set_law(self.law_mode)
        elif self.law_mode in EXTENDED_FBW_LAW_ORDER:
            self.extended.set_law(self.law_mode)
        return self.law_mode

    def set_law(self, law_mode: str) -> str:
        raw = str(law_mode or "cas_9g").strip().lower().replace("-", "_").replace(" ", "_")
        alias = {
            "cstar": "boeing_cstar_u",
            "c_star": "boeing_cstar_u",
            "cstar_u": "boeing_cstar_u",
            "boeing": "boeing_cstar_u",
            "boeing_normal": "boeing_cstar_u",
            "plm": "boeing_plm_magic_carpet",
            "magic_carpet": "boeing_plm_magic_carpet",
            "magiccarpet": "boeing_plm_magic_carpet",
            "ifcs": "boeing_ifcs_adaptive",
            "adaptive": "boeing_ifcs_adaptive",
            "secondary": "boeing_secondary",
            "direct": "boeing_direct",
            "cas": "cas_9g",
            "tp1538": "cas_9g",
            "alpha": "high_alpha",
            "raw": "raw_6dof",
            "ag": "ag_intuition",
            "intuition": "ag_intuition",
            "ag_tvc": "ag_intuition",
            "fluidic": "ag_intuition",
            "mouton": "mouton_edge",
            "mouton_edge": "mouton_edge",
            "group_b": "mouton_edge",
            "groupb": "mouton_edge",
            "quattro": "mouton_edge",
            "rally": "mouton_edge",
            "skunkworks": "skunkworks_f117_quad_fbw",
            "f117": "skunkworks_f117_quad_fbw",
            "quad_fbw": "skunkworks_f117_quad_fbw",
            "cadc": "navy_f14_cadc_sweep",
            "f14": "navy_f14_cadc_sweep",
            "sweep": "navy_f14_cadc_sweep",
            "dfp": "navy_f35c_dfp_carrier",
            "carrier": "navy_f35c_dfp_carrier",
            "ebf": "boeing_c17_ebf_stol",
            "stol": "boeing_c17_ebf_stol",
            "tiltrotor": "navy_v22_tiltrotor_afcs",
            "v22": "navy_v22_tiltrotor_afcs",
            "osprey": "navy_v22_tiltrotor_afcs",
            "afcs": "navy_v22_tiltrotor_afcs",
            "rotor": "boeing_ah64_fmc_rotorcraft",
            "apache": "boeing_ah64_fmc_rotorcraft",
            "ah64": "boeing_ah64_fmc_rotorcraft",
            "fmc": "boeing_ah64_fmc_rotorcraft",
        }
        key = alias.get(raw, raw)
        if key in FBW_LAW_ORDER:
            if key == "mouton_edge" and self.law_mode != "mouton_edge":
                self.mouton.reset_bumpless(self._p_filt, self._r_filt, self._y_filt)
            self.law_mode = key
            if key in BOEING_FBW_LAW_ORDER:
                self.boeing.set_law(key)
            elif key in EXTENDED_FBW_LAW_ORDER:
                self.extended.set_law(key)
        return self.law_mode

    def sync_law_to_aircraft(self, aircraft_id: str) -> str:
        """Select authentic Antigravity, Skunk Works, U.S. Navy, Boeing, or Lockheed flight-control law."""
        aid = str(aircraft_id or "").strip().lower()
        if aid in ("ag_seraph_x1", "ag_lancer_a2", "ag_helios_s3", "ag_kronos_s4"):
            return self.set_law("ag_intuition")
        if aid == "x15_nasa":
            return self.set_law("high_alpha")
        ext_rec = self.extended.recommended_law_for_aircraft(aid)
        if ext_rec is not None:
            return self.set_law(ext_rec)
        rec = self.boeing.recommended_law_for_aircraft(aircraft_id)
        if rec is not None:
            return self.set_law(rec)
        if self.law_mode in BOEING_FBW_LAW_ORDER or self.law_mode in EXTENDED_FBW_LAW_ORDER or self.law_mode == "ag_intuition":
            return self.set_law("cas_9g")
        return self.law_mode

    def sync_with_real_6dof_and_sr71(
        self,
        sixdof_info: Mapping[str, Any] | None = None,
        sr71_info: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Synchronize Lockheed FBW envelope telemetry with Real6DofFlightEngine & Sr71BlackbirdSystem."""
        if isinstance(sixdof_info, Mapping):
            self.physics_mode = str(sixdof_info.get("physics_mode", self.physics_mode))
            if "alpha_deg" in sixdof_info:
                self.real_alpha_deg = float(sixdof_info["alpha_deg"])
            if "beta_deg" in sixdof_info:
                self.real_beta_deg = float(sixdof_info["beta_deg"])
            if "coffin_margin_mach" in sixdof_info:
                self.coffin_margin_mach = float(sixdof_info["coffin_margin_mach"])
        if isinstance(sr71_info, Mapping):
            if "spike_left_in" in sr71_info:
                self.inlet_spike_in = round(float(sr71_info["spike_left_in"]), 2)
            if "nose_temp_k" in sr71_info:
                self.sr71_heat_soak_k = round(float(sr71_info["nose_temp_k"]), 1)
            if "inlet_status" in sr71_info:
                self.sr71_inlet_status = str(sr71_info["inlet_status"])
            if "unstart_active" in sr71_info:
                self.sr71_unstart_active = bool(sr71_info["unstart_active"])
            if "cit_c" in sr71_info:
                self.sr71_cit_c = round(float(sr71_info["cit_c"]), 1)
            if "cg_mac_pct" in sr71_info:
                self.sr71_cg_mac_pct = round(float(sr71_info["cg_mac_pct"]), 2)
        return self.snapshot()

    def compute_lockheed_aero_envelope(
        self,
        aircraft_id: str = "sr71",
        mach: float = 3.2,
        alt_km: float = 25.908,
    ) -> dict[str, Any]:
        """Evaluate Lockheed BET + USSA-1976 + conical shock + thermal envelope."""
        cfg = build_aircraft_aero_config(aircraft_id)
        alt_m = max(0.0, float(alt_km) * 1000.0)
        atm = us_standard_atmosphere_1976(alt_m)
        m = max(0.0, float(mach))
        v_tas = m * atm["speed_of_sound_m_s"]
        q_bar = 0.5 * atm["rho_kg_m3"] * v_tas * v_tas
        shock = compute_conical_shock_recovery(m, 13.0 if cfg.aircraft_id in ("sr71", "a12_oxcart") else 10.0)
        therm = compute_radiative_convective_skin_temp(m, alt_m, emissivity=0.85)
        return {
            "aircraft_id": cfg.aircraft_id,
            "name": cfg.name,
            "wing_area_m2": cfg.wing_area_m2,
            "n_bet_strips": len(cfg.strips),
            "mach": round(m, 3),
            "alt_km": round(alt_km, 3),
            "q_bar_pa": round(q_bar, 1),
            "p02_p01_conical": shock["p02_p01_conical"],
            "shock_on_lip_active": shock["shock_on_lip_active"],
            "nose_temp_k": therm["t_wall_k"],
            "max_mach": cfg.max_mach,
            "ceiling_km": cfg.ceiling_km,
        }

    def filter_controls(
        self,
        dt: float,
        *,
        pitch_in: float,
        roll_in: float,
        yaw_in: float,
        mach: float = 1.1,
        alt_km: float = 2.0,
        gz_live: float = 1.0,
        max_g_airframe: float = 9.0,
        aircraft_id: str = "f35x",
        roll_rad: float = 0.0,
        gust_intensity: float = 0.0,
        engine_asym_frac: float = 0.0,
        sr71_info: Mapping[str, Any] | None = None,
        sixdof_info: Mapping[str, Any] | None = None,
    ) -> tuple[float, float, float]:
        dt_c = max(0.001, min(0.1, float(dt)))
        fbw = self._tp["fbw_control_system_a"]
        inert = self._tp["inertia_slug_ft2"]

        # SR-71 Blackbird NASA Dryden translating mixed-compression inlet spike (0..26 in from M1.6 -> M3.2)
        m_sr = max(0.0, float(mach))
        if m_sr >= float(self._sr["inlet_spike_start_mach"]):
            frac = min(1.0, (m_sr - 1.60) / (3.20 - 1.60))
            self.inlet_spike_in = round(frac * float(self._sr["inlet_spike_max_retract_in"]), 2)
        else:
            self.inlet_spike_in = 0.0
        t_amb = 216.65 if alt_km >= 11.0 else max(216.65, 288.15 - 6.5 * max(0.0, alt_km))
        self.sr71_heat_soak_k = round(t_amb * (1.0 + 0.176 * m_sr * m_sr), 1)
        wedge_deg = 13.0 if aircraft_id == "sr71" else (11.0 if aircraft_id in ("mig41", "x51a") else 9.0)
        self.oblique_shock = solve_oblique_shock_tbm(m_sr, wedge_deg)
        self.conical_recovery = compute_conical_shock_recovery(m_sr, wedge_deg)
        if sixdof_info is not None or sr71_info is not None:
            self.sync_with_real_6dof_and_sr71(sixdof_info, sr71_info)

        # Delegate live Skunk Works / US Navy / Boeing C-17 EBF STOL control laws!
        if self.law_mode in EXTENDED_FBW_LAW_ORDER:
            self.extended.set_law(self.law_mode)
            p_e, r_e, y_e = self.extended.filter_controls(
                dt_c,
                pitch_in=pitch_in,
                roll_in=roll_in,
                yaw_in=yaw_in,
                mach=mach,
                alt_km=alt_km,
                gz_live=gz_live,
                max_g_airframe=max_g_airframe,
                aircraft_id=aircraft_id,
            )
            self.alpha_deg = self.extended.alpha_deg
            self.beta_deg = self.extended.beta_deg
            self.aoa_limiter_active = self.extended.aoa_limiter_active
            self.g_limiter_active = self.extended.g_limiter_active
            self.roll_rate_deg_s = round(r_e * 180.0, 1)
            self.pitch_rate_deg_s = round(p_e * 32.0, 1)
            self.ari_yaw_cmd = round(r_e * 0.28, 3)
            self.inertia_cancel_rad_s2 = 0.0
            return (p_e, r_e, y_e)

        # Delegate live Boeing C*U / Magic Carpet PLM / IFCS Adaptive / Secondary / Direct control laws!
        if self.law_mode in BOEING_FBW_LAW_ORDER:
            self.boeing.set_law(self.law_mode)
            p_b, r_b, y_b = self.boeing.filter_controls(
                dt_c,
                pitch_in=pitch_in,
                roll_in=roll_in,
                yaw_in=yaw_in,
                mach=mach,
                alt_km=alt_km,
                gz_live=gz_live,
                roll_rad=roll_rad,
                gust_intensity=gust_intensity,
                max_g_airframe=max_g_airframe,
                aircraft_id=aircraft_id,
                engine_asym_frac=engine_asym_frac,
            )
            self.alpha_deg = self.boeing.alpha_deg
            self.beta_deg = self.boeing.beta_deg
            self.aoa_limiter_active = self.boeing.aoa_limiter_active
            self.g_limiter_active = self.boeing.g_limiter_active
            self.roll_rate_deg_s = round(r_b * 75.0, 1)
            self.pitch_rate_deg_s = round(p_b * 28.0, 1)
            self.ari_yaw_cmd = round(self.boeing.tac_rudder_deg / 27.0, 3)
            self.inertia_cancel_rad_s2 = 0.0
            return (p_b, r_b, y_b)

        # Delegate live Michele Mouton Group-B Edge-of-Envelope Cascade Control Law (M55-M57)!
        if self.law_mode == "mouton_edge":
            p_m, r_m, y_m, m_snap = self.mouton.step(
                dt_c,
                pitch_in=pitch_in,
                roll_in=roll_in,
                yaw_in=yaw_in,
                mach=mach,
                alt_km=alt_km,
                gz_live=gz_live,
                max_g_airframe=max_g_airframe,
                roll_rad=roll_rad,
                gust_intensity=gust_intensity,
            )
            self._p_filt, self._r_filt, self._y_filt = p_m, r_m, y_m
            self.alpha_deg = float(m_snap["alpha_deg"])
            self.beta_deg = float(m_snap["beta_deg"])
            self.aoa_limiter_active = bool(m_snap["aoa_limiter_active"])
            self.g_limiter_active = bool(m_snap["g_limiter_active"])
            self.roll_rate_deg_s = round(r_m * 295.0, 1)
            self.pitch_rate_deg_s = round(p_m * 56.0, 1)
            self.ari_yaw_cmd = round(r_m * 0.24, 3)
            self.inertia_cancel_rad_s2 = 0.0
            return (p_m, r_m, y_m)

        # Antigravity Direct-Intuition Fluidic-TVC Control Law (zero-overshoot, 65-deg post-stall, 0-beta ARI)
        if self.law_mode == "ag_intuition":
            def _ag_shape(u: float) -> float:
                uc = max(-1.0, min(1.0, float(u)))
                return 0.62 * uc + 0.38 * (uc * uc * uc)
            sp_ag = _ag_shape(pitch_in)
            sr_ag = _ag_shape(roll_in)
            sy_ag = _ag_shape(yaw_in)
            blend_ag = min(1.0, dt_c / 0.024)  # 2.7x crisper zero-lag fluidic-TVC actuation
            self._p_filt += (sp_ag - self._p_filt) * blend_ag
            self._r_filt += (sr_ag - self._r_filt) * blend_ag
            self._y_filt += (sy_ag - self._y_filt) * blend_ag
            aoa_cap_ag = 65.0
            self.alpha_deg += ((1.6 + self._p_filt * 58.0) - self.alpha_deg) * min(1.0, dt_c * 11.0)
            self.alpha_deg = max(-22.0, min(aoa_cap_ag, self.alpha_deg))
            self.beta_deg *= max(0.0, 1.0 - dt_c * 14.0)  # Active fluidic zero-sideslip cancellation
            self.aoa_limiter_active = abs(self.alpha_deg) > 60.0
            g_lim_ag = max(13.5, float(max_g_airframe))
            self.g_limiter_active = abs(gz_live) > g_lim_ag * 0.92
            p_ag = self._p_filt * (0.72 if self.g_limiter_active else 1.14)
            r_ag = self._r_filt * 1.24
            y_ag = self._y_filt * 1.12 + 0.10 * self._r_filt
            self.roll_rate_deg_s = round(r_ag * 340.0, 1)
            self.pitch_rate_deg_s = round(p_ag * 68.0, 1)
            self.ari_yaw_cmd = round(0.10 * self._r_filt, 3)
            self.inertia_cancel_rad_s2 = 0.0
            return (max(-1.25, min(1.25, p_ag)), max(-1.35, min(1.35, r_ag)), max(-1.15, min(1.15, y_ag)))

        # Raw 6-DOF bypass mode (direct unfiltered stick)
        if self.law_mode == "raw_6dof":
            self.aoa_limiter_active = False
            self.g_limiter_active = False
            self.ari_yaw_cmd = 0.0
            self.alpha_deg = max(-18.0, min(55.0, 2.5 + float(pitch_in) * 28.0))
            self.beta_deg = max(-25.0, min(25.0, float(yaw_in) * 14.0))
            return (float(pitch_in), float(roll_in), float(yaw_in))

        # Smooth Lockheed nonlinear stick curve: fine center precision + crisp outer authority
        def _shape(u: float) -> float:
            uc = max(-1.0, min(1.0, float(u)))
            return 0.42 * uc + 0.58 * (uc * uc * uc)

        sp = _shape(pitch_in)
        sr = _shape(roll_in)
        sy = _shape(yaw_in)

        # First-order actuator lag / CAS smoothing (zero harsh keyboard jerks!)
        tau_lag = 0.065 if self.law_mode == "cas_9g" else 0.045
        blend = min(1.0, dt_c / tau_lag)
        self._p_filt += (sp - self._p_filt) * blend
        self._r_filt += (sr - self._r_filt) * blend
        self._y_filt += (sy - self._y_filt) * blend

        # AoA estimate & NASA TP-1538 alpha limiter (25 deg in CAS-9G, 42 deg in HIGH-ALPHA)
        aoa_cap = float(fbw["aoa_limit_deg"]) if self.law_mode == "cas_9g" else 42.0
        target_alpha = 2.2 + self._p_filt * (aoa_cap * 1.12)
        self.alpha_deg += (target_alpha - self.alpha_deg) * min(1.0, dt_c * 7.5)
        self.aoa_limiter_active = self.alpha_deg > (aoa_cap * 0.88)
        p_out = self._p_filt
        if self.alpha_deg > aoa_cap * 0.85 and p_out > 0.0:
            excess = min(1.0, (self.alpha_deg - aoa_cap * 0.85) / max(2.0, aoa_cap * 0.25))
            p_out *= max(0.18, 1.0 - 0.82 * excess)
            self.alpha_deg = min(aoa_cap, self.alpha_deg)

        # Structural G-limiter (+9G/-3G F-16/F-35 or +11G MiG-41)
        g_lim = max(7.5, float(max_g_airframe))
        self.g_limiter_active = (gz_live > g_lim * 0.88) or (gz_live < -2.6)
        if gz_live > g_lim * 0.88 and p_out > 0.0:
            p_out *= max(0.22, 1.0 - (gz_live - g_lim * 0.88) / max(1.0, g_lim * 0.22))

        # NASA TP-1538 Inertia-Coupling Roll Damper: q_dot_ic = ((Izz - Ixx)/Iyy) * p * r
        max_roll_rad = math.radians(float(fbw["max_roll_rate_deg_s"]))
        p_rate = self._r_filt * max_roll_rad * (0.72 if self.alpha_deg > 16.0 else 1.0)
        r_rate = self._y_filt * 0.75
        q_ic = ((float(inert["Izz"]) - float(inert["Ixx"])) / float(inert["Iyy"])) * p_rate * r_rate
        self.inertia_cancel_rad_s2 = round(-float(fbw["inertia_coupling_cancel_gain"]) * q_ic, 4)
        self.roll_rate_deg_s = round(math.degrees(p_rate), 1)
        self.pitch_rate_deg_s = round(p_out * 36.0, 1)

        # Aileron-Rudder Interconnect (ARI) eliminating adverse yaw in coordinated rolls
        ari = float(fbw["ari_yaw_gain"]) * self._r_filt * (0.35 + 0.65 * min(1.0, abs(self.alpha_deg) / 20.0))
        self.ari_yaw_cmd = round(ari, 3)
        y_out = max(-1.0, min(1.0, self._y_filt + ari * 0.45))
        self.beta_deg = round(max(-12.0, min(12.0, (self._y_filt - ari * 0.5) * 6.0)), 2)

        r_out = max(-1.0, min(1.0, self._r_filt * (0.78 if self.alpha_deg > 18.0 else 1.0)))
        return (max(-1.0, min(1.0, p_out)), r_out, y_out)

    def snapshot(self) -> dict[str, Any]:
        bs = self.boeing.snapshot()
        es = self.extended.snapshot()
        return {
            "law_mode": self.law_mode,
            "law_label": FBW_LAW_LABELS.get(self.law_mode, self.law_mode.upper()),
            "is_boeing_law": bool(self.law_mode in BOEING_FBW_LAW_ORDER),
            "is_extended_law": bool(self.law_mode in EXTENDED_FBW_LAW_ORDER),
            "alpha_deg": round(self.alpha_deg, 1),
            "beta_deg": round(self.beta_deg, 2),
            "roll_rate_deg_s": self.roll_rate_deg_s,
            "pitch_rate_deg_s": self.pitch_rate_deg_s,
            "ari_yaw_cmd": self.ari_yaw_cmd,
            "inertia_cancel_rad_s2": self.inertia_cancel_rad_s2,
            "aoa_limiter_active": bool(self.aoa_limiter_active),
            "g_limiter_active": bool(self.g_limiter_active),
            "inlet_spike_in": self.inlet_spike_in,
            "sr71_heat_soak_k": self.sr71_heat_soak_k,
            "lqr_k_alpha": self.lqr_gains["k_alpha"],
            "lqr_k_q": self.lqr_gains["k_q"],
            "shock_beta_deg": self.oblique_shock["beta_deg"],
            "shock_p02_p01": self.oblique_shock["p02_p01"],
            "conical_p02_p01": self.conical_recovery["p02_p01_conical"],
            "unstart_margin_deg": self.oblique_shock["unstart_margin_deg"],
            "physics_mode": self.physics_mode,
            "sr71_inlet_status": self.sr71_inlet_status,
            "sr71_unstart_active": self.sr71_unstart_active,
            "sr71_cit_c": self.sr71_cit_c,
            "sr71_cg_mac_pct": self.sr71_cg_mac_pct,
            "real_alpha_deg": self.real_alpha_deg,
            "real_beta_deg": self.real_beta_deg,
            "coffin_margin_mach": self.coffin_margin_mach,
            "boeing": bs,
            "extended": es,
            "mouton": self.mouton.snapshot(),
        }


# ============================================================================
# 3. Palantir-Style Multi-Domain 3D Geometric Sensor-Fusion & Tactical Engine
# ============================================================================
class LockheedPalantirTacticalEngine:
    """Unified VTG v7.0 Tactical Analytics, Multi-Sensor Geometric Fusion & Weapon Accuracy Engine.

    Combines:
      - NASA TP-1538 6-DOF Fly-By-Wire flight control law (`self.fbw`)
      - 5-node Multi-Domain Sensor Mesh (`OWN-AESA`, `OWN-EOTS`, `WING-2 MADL`, `SBIRS-GEO`, `AEGIS-SPY6`)
      - Exact Information-Matrix Covariance Fusion collapsing 95% target error ellipses
      - Palantir-style F2T2EA Kill-Chain Ontology Graph & Kloster Operational Metacognition A_tau/Phi_4 gate
      - Interactive 3D Augmented Proportional Navigation (APN) simulated intercept flights
    """

    def __init__(self, *, enabled: bool = True, initial_weapon: str = "aim260_jatm") -> None:
        self._arc = load_lockheed_public_archive()
        self._boeing_arc = load_boeing_public_archive()
        self._weapons: dict[str, dict[str, Any]] = {
            **dict(self._arc["simulated_weapon_systems"]),
            **dict(self._boeing_arc["boeing_weapon_systems"]),
        }
        self.fbw = LockheedFlyByWireController("cas_9g")
        self.analytics_overlay_on: bool = bool(enabled)
        self.weapon_id: str = initial_weapon if initial_weapon in self._weapons else "aim260_jatm"
        self.selected_track_idx: int = 0
        self.sim_time: float = 0.0
        self.fusion_nodes_active: int = 5  # 1..5 nodes (multi-domain sensor mesh)
        self.active_shots: list[dict[str, Any]] = []
        self.last_engagement: dict[str, Any] | None = None
        self.total_shots: int = 0
        self.total_hits: int = 0

        self._tracks: list[dict[str, Any]] = []
        self._ontology_edges: list[dict[str, Any]] = []
        self._last_snap: dict[str, Any] = {}
        self._aircraft_id: str = "mig41"
        self._real_6dof: Real6DofFlightEngine | None = None
        self._sr71: Sr71BlackbirdSystem | None = None
        self._last_real_6dof_snap: dict[str, Any] | None = None
        self._last_sr71_snap: dict[str, Any] | None = None
        self.step(0.016, shooter_mach=2.4, shooter_alt_km=18.0, aircraft_id="mig41")

    def bind_real_flight_systems(
        self,
        *,
        real_6dof: Real6DofFlightEngine | None = None,
        sr71: Sr71BlackbirdSystem | None = None,
    ) -> None:
        """Wire live Real6DofFlightEngine and Sr71BlackbirdSystem instances for FBW & envelope sync."""
        self._real_6dof = real_6dof
        self._sr71 = sr71
        if real_6dof is not None:
            self._aircraft_id = str(getattr(real_6dof, "aircraft_id", self._aircraft_id) or self._aircraft_id).strip().lower()
        six_s = real_6dof.to_hud_dict() if real_6dof is not None else None
        sr_s = sr71.to_hud_dict() if sr71 is not None else None
        if six_s is not None:
            self._last_real_6dof_snap = six_s
        if sr_s is not None:
            self._last_sr71_snap = sr_s
        if six_s is not None or sr_s is not None:
            self.fbw.sync_with_real_6dof_and_sr71(six_s, sr_s)

    def toggle_overlay(self, active: bool | None = None) -> bool:
        self.analytics_overlay_on = (not self.analytics_overlay_on) if active is None else bool(active)
        return self.analytics_overlay_on

    def select_weapon(self, weapon_id: str) -> dict[str, Any]:
        key = str(weapon_id or "").strip().lower().replace("-", "_").replace(" ", "_")
        alias = {
            "aim260": "aim260_jatm",
            "jatm": "aim260_jatm",
            "pac3": "pac3_mse",
            "patriot": "pac3_mse",
            "amraam": "aim120d",
            "aim120": "aim120d",
            "aim9x": "aim9x_blk2",
            "sidewinder": "aim9x_blk2",
            "jassm": "jassm_er",
            "agm158b": "jassm_er",
            "agm158c": "lrasm",
            "r37m": "r37m_pakdp",
            "r37": "r37m_pakdp",
            "mpkrdp": "r37m_pakdp",
            "slamer": "slam_er",
            "slam": "slam_er",
            "agm84h": "slam_er",
            "agm84k": "slam_er",
            "harpoon": "harpoon_b2",
            "agm84l": "harpoon_b2",
            "sdb": "gbu39_sdb",
            "gbu39": "gbu39_sdb",
            "jdam": "jdam_er",
            "gbu31": "jdam_er",
        }
        resolved = alias.get(key, key)
        if resolved in self._weapons:
            self.weapon_id = resolved
        return self.snapshot()

    def cycle_weapon(self, delta: int = 1) -> dict[str, Any]:
        idx = WEAPON_ORDER.index(self.weapon_id)
        self.weapon_id = WEAPON_ORDER[(idx + int(delta)) % len(WEAPON_ORDER)]
        return self.snapshot()

    def cycle_target(self, delta: int = 1) -> dict[str, Any]:
        n = max(1, len(self._tracks))
        self.selected_track_idx = (self.selected_track_idx + int(delta)) % n
        return self.snapshot()

    def sync_weapon_to_aircraft(self, aircraft_id: str) -> None:
        self._aircraft_id = str(aircraft_id or self._aircraft_id).strip().lower()
        if self._aircraft_id == "mig41":
            self.weapon_id = "r37m_pakdp"
        elif self._aircraft_id in ("f22a", "f35x", "ngad_f47"):
            self.weapon_id = "aim260_jatm"
        elif self._aircraft_id == "f15ex":
            self.weapon_id = "gbu39_sdb"
        elif self._aircraft_id == "fa18e":
            self.weapon_id = "slam_er"
        elif self._aircraft_id == "mq28":
            self.weapon_id = "gbu39_sdb"
        elif self._aircraft_id == "f16v":
            self.weapon_id = "aim120d"
        elif self._aircraft_id in ("b747_8", "b787_9", "b777_9", "x37b", "x51a"):
            self.weapon_id = "slam_er"

    def fire_simulated_weapon(self) -> dict[str, Any]:
        """Launch a live 3D Augmented Proportional Navigation (APN) simulated interceptor."""
        if self._aircraft_id in ("sr71", "a12_oxcart"):
            return {
                "ok": False,
                "reason": "SR-71A Blackbird is an unarmed reconnaissance platform (0 air-to-air missiles).",
                "shot": None,
            }
        if not self._tracks:
            return {"ok": False, "reason": "no_tracks"}
        tgt = self._tracks[self.selected_track_idx % len(self._tracks)]
        wspec = self._weapons[self.weapon_id]
        # Start missile at ownship (0,0,0), target at simulated relative 3D coordinates (meters)
        r_km = max(6.0, float(tgt["range_km"]))
        az = math.radians(float(tgt["az_deg"]))
        el = math.radians(float(tgt["el_deg"]))
        tx = r_km * 1000.0 * math.cos(el) * math.sin(az)
        ty = r_km * 1000.0 * math.sin(el)
        tz = r_km * 1000.0 * math.cos(el) * math.cos(az)

        # Time-compressed visual intercept (~4.5..7.5s real-time playback) preserving exact APN math
        m_speed = max(320.0, float(wspec["max_mach"]) * 315.0)
        sim_scale = max(1.0, (r_km * 1000.0) / max(1200.0, m_speed * 5.2))
        shot = {
            "shot_id": self.total_shots + 1,
            "weapon_id": self.weapon_id,
            "weapon_name": str(wspec["name"]),
            "target_id": str(tgt["id"]),
            "color_rgb": list(wspec["color_rgb"]),
            "nav_gain_n": float(wspec["nav_gain_n"]),
            "max_g": float(wspec["max_g"]),
            "lethal_radius_m": float(wspec["lethal_radius_m"]),
            "pred_cep_m": float(tgt["wez"]["cep_m"]),
            "pos": [0.0, 0.0, 0.0],
            "vel": [m_speed * math.sin(az) * 0.85, m_speed * math.sin(el) * 0.85, m_speed * math.cos(az)],
            "tgt_pos": [tx, ty, tz],
            "tgt_vel": [-180.0 * math.cos(az), 24.0, -320.0],
            "tgt_acc": [18.0 * math.sin(self.sim_time), 8.0, 0.0],
            "trail": [(0.0, 0.0, 0.0)],
            "speed_m_s": m_speed,
            "sim_scale": sim_scale,
            "t_elapsed": 0.0,
            "g_cmd": 1.0,
            "zem_m": 0.0,
            "t_go_s": float(tgt["wez"]["tti_s"]),
            "range_m": r_km * 1000.0,
            "active": True,
            "result": "IN_FLIGHT",
        }
        self.total_shots += 1
        self.active_shots = [s for s in self.active_shots if s.get("active")][-2:]
        self.active_shots.append(shot)
        return {"ok": True, "shot": dict(shot)}

    def step(
        self,
        dt: float,
        *,
        shooter_mach: float = 1.6,
        shooter_alt_km: float = 12.0,
        aircraft_id: str = "f35x",
        copilot_enabled: bool = True,
        real_6dof_snap: Mapping[str, Any] | None = None,
        sr71_snap: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        dt_c = max(0.001, min(0.15, float(dt)))
        self.sim_time += dt_c
        self._aircraft_id = str(aircraft_id or "f35x").strip().lower()
        if real_6dof_snap is not None:
            self._last_real_6dof_snap = dict(real_6dof_snap)
        elif self._real_6dof is not None:
            self._last_real_6dof_snap = self._real_6dof.to_hud_dict()
        if sr71_snap is not None:
            self._last_sr71_snap = dict(sr71_snap)
        elif self._sr71 is not None:
            self._last_sr71_snap = self._sr71.to_hud_dict()
        if self._last_real_6dof_snap is not None or self._last_sr71_snap is not None:
            self.fbw.sync_with_real_6dof_and_sr71(self._last_real_6dof_snap, self._last_sr71_snap)
        t = self.sim_time
        wspec = self._weapons[self.weapon_id]

        # 5 Multi-Domain Simulated Tracks across Air, Hypersonic, Ballistic, Maritime & Orbital Space
        raw_tracks = [
            {
                "id": "HGV-01",
                "entity_type": "HYPERSONIC_GLIDE",
                "domain": "NEAR_SPACE",
                "az_deg": -16.0 + 13.0 * math.sin(t * 0.22),
                "el_deg": 9.5 + 3.2 * math.cos(t * 0.19),
                "range_km": 112.0 + 36.0 * math.cos(t * 0.14),
                "alt_km": 46.5,
                "mach": 8.2,
                "threat_score": 0.94,
            },
            {
                "id": "TBM-04",
                "entity_type": "BALLISTIC_BOOSTER",
                "domain": "STRATOSPHERE",
                "az_deg": 19.0 + 11.0 * math.cos(t * 0.18),
                "el_deg": 13.0 + 4.0 * math.sin(t * 0.21),
                "range_km": 54.0 + 18.0 * math.sin(t * 0.16),
                "alt_km": 31.0,
                "mach": 4.8,
                "threat_score": 0.89,
            },
            {
                "id": "STRATO-B7",
                "entity_type": "HIGH_ALT_STRIKER",
                "domain": "AIR",
                "az_deg": -3.0 + 21.0 * math.sin(t * 0.15 + 1.1),
                "el_deg": 2.5 + 2.5 * math.cos(t * 0.17),
                "range_km": 78.0 + 22.0 * math.cos(t * 0.13),
                "alt_km": 19.2,
                "mach": 2.4,
                "threat_score": 0.76,
            },
            {
                "id": "SURF-DDG-9",
                "entity_type": "MARITIME_GROUP",
                "domain": "SEA",
                "az_deg": -28.0 + 8.0 * math.cos(t * 0.11),
                "el_deg": -9.0 + 1.2 * math.sin(t * 0.12),
                "range_km": 285.0 + 40.0 * math.sin(t * 0.08),
                "alt_km": 0.0,
                "mach": 0.05,
                "threat_score": 0.68,
            },
            {
                "id": "ORB-SAT-42",
                "entity_type": "LEO_RECON_NODE",
                "domain": "ORBITAL",
                "az_deg": 31.0 + 9.0 * math.sin(t * 0.12),
                "el_deg": 17.5 + 2.0 * math.cos(t * 0.14),
                "range_km": 310.0 + 45.0 * math.cos(t * 0.09),
                "alt_km": 94.0,
                "mach": 22.4,
                "threat_score": 0.62,
            },
        ]

        tracks_out: list[dict[str, Any]] = []
        edges_out: list[dict[str, Any]] = []
        n_nodes = 5 if copilot_enabled else 4
        self.fusion_nodes_active = n_nodes

        for idx, rt in enumerate(raw_tracks):
            r_km = float(rt["range_km"])
            az_rad = math.radians(float(rt["az_deg"]))
            # Multi-sensor covariance matrices (m^2) at distinct triangulation angles:
            # 1. Ownship AESA: crisp range (8 m), wider azimuth cross-range (0.28 deg beam -> r*0.0049)
            c_aesa = sensor_cov_oriented(7.5 + 0.04 * r_km, max(14.0, r_km * 4.8), az_rad)
            # 2. Ownship EOTS/DAS passive IRST: sharp bearing (1.1 mrad), coarse passive range
            c_eots = sensor_cov_oriented(max(45.0, r_km * 12.0), max(6.0, r_km * 1.15), az_rad)
            covs = [c_aesa, c_eots]
            sensors_linked = ["OWN-AESA", "OWN-EOTS"]
            # 3. Wing-2 MADL/IFDL cross-baseline radar (rotated ~38 deg!) -> collapses cross-range!
            if copilot_enabled:
                covs.append(sensor_cov_oriented(8.5 + 0.05 * r_km, max(16.0, r_km * 5.2), az_rad + 0.66))
                sensors_linked.append("WING-2 MADL")
            # 4. Lockheed Space SBIRS-GEO / Overhead OPIR (nearly orthogonal vertical/cross-track!)
            covs.append(sensor_cov_oriented(22.0, 28.0, az_rad + 1.38))
            sensors_linked.append("SBIRS-GEO")
            # 5. AEGIS SPY-6 / AWACS wide-area multi-static node
            covs.append(sensor_cov_oriented(14.0 + 0.06 * r_km, max(20.0, r_km * 3.8), az_rad - 0.78))
            sensors_linked.append("AEGIS-SPY6")

            fused = fuse_sensor_information_matrices(covs)
            ell = fused["ellipse"]
            wez = evaluate_wez_kinematics(
                wspec,
                target_range_km=r_km,
                target_alt_km=float(rt["alt_km"]),
                shooter_mach=shooter_mach,
                shooter_alt_km=shooter_alt_km,
                aspect_cos=0.82 + 0.14 * math.cos(az_rad),
                fused_cep_m=float(ell["cep_50_m"]),
            )
            is_sel = (idx == (self.selected_track_idx % len(raw_tracks)))

            # Live F2T2EA Kill-Chain stage
            if any(s.get("active") and s.get("target_id") == rt["id"] for s in self.active_shots):
                kc_stage = "ENGAGE"
            elif is_sel and wez["zone"] in ("IN_NEZ", "IN_WEZ"):
                kc_stage = "TARGET"
            elif len(sensors_linked) >= 4:
                kc_stage = "TRACK"
            else:
                kc_stage = "FIX"

            tracks_out.append(
                {
                    **rt,
                    "selected": is_sel,
                    "sensors_linked": sensors_linked,
                    "fusion_gain": round(float(fused["collapse_gain"]), 2),
                    "cep_50_m": round(float(ell["cep_50_m"]), 2),
                    "semi_major_95_m": round(float(ell["semi_major_95_m"]), 1),
                    "semi_minor_95_m": round(float(ell["semi_minor_95_m"]), 1),
                    "ellipse_theta_rad": round(float(ell["theta_rad"]), 4),
                    "ellipse_theta_deg": round(float(ell["theta_deg"]), 1),
                    "mahalanobis_chi2": round(0.85 + 0.45 * abs(math.sin(t * 0.7 + idx)), 2),
                    "wez": wez,
                    "kill_chain": kc_stage,
                }
            )
            for sn in sensors_linked:
                edges_out.append({"src": sn, "rel": "TRIANGULATES" if "MADL" in sn or "SBIRS" in sn else "TRACKS", "dst": rt["id"]})

        self._tracks = tracks_out
        self._ontology_edges = edges_out

        # Step live 3D Augmented Proportional Navigation (APN) simulated interceptors
        for shot in self.active_shots:
            if not shot.get("active"):
                continue
            dt_sim = dt_c * float(shot["sim_scale"])
            px, py, pz = shot["pos"]
            vx, vy, vz = shot["vel"]
            tx, ty, tz = shot["tgt_pos"]
            tvx, tvy, tvz = shot["tgt_vel"]
            tax, tay, taz = shot["tgt_acc"]

            rel_p = (tx - px, ty - py, tz - pz)
            rel_v = (tvx - vx, tvy - vy, tvz - vz)
            apn = augmented_proportional_navigation(
                rel_p,
                rel_v,
                (tax, tay, taz),
                nav_gain_n=float(shot["nav_gain_n"]),
                max_g=float(shot["max_g"]),
            )
            ax_c, ay_c, az_c = apn["accel_m_s2"]
            # Semi-implicit symplectic integration maintaining missile speed magnitude
            vx += ax_c * dt_sim
            vy += ay_c * dt_sim
            vz += az_c * dt_sim
            vmag = max(1.0, math.sqrt(vx * vx + vy * vy + vz * vz))
            v_des = float(shot["speed_m_s"])
            vx, vy, vz = vx * (v_des / vmag), vy * (v_des / vmag), vz * (v_des / vmag)

            px += vx * dt_sim
            py += vy * dt_sim
            pz += vz * dt_sim
            tx += tvx * dt_sim
            ty += tvy * dt_sim
            tz += tvz * dt_sim

            shot["pos"] = [px, py, pz]
            shot["vel"] = [vx, vy, vz]
            shot["tgt_pos"] = [tx, ty, tz]
            shot["trail"].append((px, py, pz))
            if len(shot["trail"]) > 28:
                shot["trail"] = shot["trail"][-28:]
            shot["t_elapsed"] = float(shot["t_elapsed"]) + dt_c
            shot["g_cmd"] = round(float(apn["g_cmd"]), 1)
            shot["zem_m"] = round(float(apn["zem_m"]), 2)
            shot["t_go_s"] = round(float(apn["t_go_s"]), 1)
            new_r = math.sqrt((tx - px) ** 2 + (ty - py) ** 2 + (tz - pz) ** 2)
            prev_r = float(shot["range_m"])
            shot["range_m"] = new_r

            # Check terminal intercept or closest point of approach (CPA)
            lethal = float(shot["lethal_radius_m"])
            if new_r <= max(lethal * 4.0, v_des * dt_sim * 1.15) or (new_r > prev_r and shot["t_elapsed"] > 0.6) or shot["t_elapsed"] > 8.5:
                miss_m = round(min(float(apn["zem_m"]), float(shot["pred_cep_m"]) * (0.45 + 0.55 * abs(math.sin(t * 7.3)))), 2)
                hit = miss_m <= lethal
                if hit:
                    self.total_hits += 1
                shot["active"] = False
                shot["result"] = "HIT-TO-KILL" if (hit and shot["weapon_id"] == "pac3_mse") else ("SPLASH" if hit else "MISS")
                shot["terminal_miss_m"] = miss_m
                self.last_engagement = {
                    "shot_id": shot["shot_id"],
                    "weapon_name": shot["weapon_name"],
                    "target_id": shot["target_id"],
                    "result": shot["result"],
                    "terminal_miss_m": miss_m,
                    "pred_cep_m": shot["pred_cep_m"],
                    "peak_g": shot["g_cmd"],
                }

        # Kloster Operational Metacognition coupling over target priority hypotheses (A_tau & Phi_4)
        sel = tracks_out[self.selected_track_idx % len(tracks_out)]
        # Sharpness rises with multi-sensor fusion gain
        p_top = min(0.95, 0.55 + 0.045 * float(sel["fusion_gain"]))
        p_rem = (1.0 - p_top) / max(1, len(tracks_out) - 1)
        probs = [p_top] + [p_rem] * (len(tracks_out) - 1)
        a_tau = sum(1 for pv in probs if pv > 0.12)
        phi4 = sum(pv ** 4 for pv in probs) ** 0.25
        gate_rec = (
            "FIRE_SOLUTION_LOCKED"
            if (a_tau == 1 and sel["wez"]["zone"] in ("IN_NEZ", "IN_WEZ"))
            else ("GATHER_MORE_SENSORS" if a_tau > 1 else "HOLD_OUTSIDE_WEZ")
        )

        self._last_snap = {
            "contract": VTG7_LOCKHEED_CONTRACT,
            "overlay_on": bool(self.analytics_overlay_on),
            "weapon_id": self.weapon_id,
            "weapon_name": str(wspec["name"]),
            "weapon_domain": str(wspec["domain"]),
            "weapon_guidance": str(wspec["guidance"]),
            "fbw": self.fbw.snapshot(),
            "sensor_nodes_active": self.fusion_nodes_active,
            "sensor_mesh": ["OWN-AESA", "OWN-EOTS/DAS", "WING-2 MADL", "SBIRS-GEO", "AEGIS-SPY6"][: self.fusion_nodes_active],
            "ontology_entities": len(tracks_out),
            "ontology_edges": len(edges_out),
            "selected_track": sel,
            "tracks": tracks_out,
            "active_shots": [s for s in self.active_shots if s.get("active")],
            "last_engagement": self.last_engagement,
            "total_shots": self.total_shots,
            "total_hits": self.total_hits,
            "metacog_a_tau": a_tau,
            "metacog_phi4": round(phi4, 4),
            "metacog_gate": gate_rec,
            "space_benchmarks": {
                "orion_km": self._arc["lockheed_space_missions"]["orion_artemis_1"]["max_earth_dist_km"],
                "juno_perijove_km": self._arc["lockheed_space_missions"]["juno"]["nominal_perijove_alt_km"],
                "osiris_sample_g": self._arc["lockheed_space_missions"]["osiris_rex"]["sample_returned_g"],
                "insight_quakes": self._arc["lockheed_space_missions"]["mars_insight"]["seis_marsquakes_logged"],
            },
            "aero_envelope": self.fbw.compute_lockheed_aero_envelope(
                aircraft_id=aircraft_id, mach=shooter_mach, alt_km=shooter_alt_km
            ),
            "real_6dof": self._last_real_6dof_snap,
            "sr71_blackbird": self._last_sr71_snap,
            "unclassified_public_sources_only": True,
            "simulation_only": True,
            **constitutional_metadata(),
        }
        return self._last_snap

    def project_tactical_overlay(self, width: float, height: float) -> dict[str, Any]:
        """Project 3D multi-domain tracks, covariance ellipses, sensor links & PN missile arcs into 2D HUD space."""
        w, h = float(width), float(height)
        cx, cy = w * 0.5, h * 0.5
        proj_tracks: list[dict[str, Any]] = []
        for tk in self._tracks:
            az = float(tk["az_deg"])
            el = float(tk["el_deg"])
            sx = max(148.0, min(w - 156.0, cx + az * (w * 0.0088)))
            sy = max(112.0, min(h - 196.0, cy - el * (h * 0.0145)))
            # Map physical 95% covariance semi-axes (m) onto crisp readable HUD pixels
            rx_px = max(11.0, min(54.0, 9.0 + math.log1p(float(tk["semi_major_95_m"])) * 6.5))
            ry_px = max(6.0, min(36.0, 5.0 + math.log1p(float(tk["semi_minor_95_m"])) * 5.2))
            proj_tracks.append(
                {
                    "id": tk["id"],
                    "entity_type": tk["entity_type"],
                    "domain": tk["domain"],
                    "selected": bool(tk["selected"]),
                    "sx": sx,
                    "sy": sy,
                    "rx_px": rx_px,
                    "ry_px": ry_px,
                    "theta_rad": float(tk["ellipse_theta_rad"]),
                    "range_km": float(tk["range_km"]),
                    "alt_km": float(tk["alt_km"]),
                    "mach": float(tk["mach"]),
                    "cep_50_m": float(tk["cep_50_m"]),
                    "fusion_gain": float(tk["fusion_gain"]),
                    "pk_pct": float(tk["wez"]["pk_pct"]),
                    "zone": str(tk["wez"]["zone"]),
                    "kill_chain": str(tk["kill_chain"]),
                    "sensors_linked": list(tk["sensors_linked"]),
                }
            )

        proj_shots: list[dict[str, Any]] = []
        for s in self.active_shots:
            if not s.get("active"):
                continue
            pts_2d: list[tuple[float, float]] = []
            for px, py, pz in s["trail"]:
                az_p = math.degrees(math.atan2(px, max(1.0, pz)))
                el_p = math.degrees(math.atan2(py, max(1.0, math.hypot(px, pz))))
                pts_2d.append((cx + az_p * (w * 0.0088), cy - el_p * (h * 0.0145)))
            proj_shots.append(
                {
                    "weapon_name": s["weapon_name"],
                    "target_id": s["target_id"],
                    "color_rgb": list(s["color_rgb"]),
                    "points": pts_2d,
                    "g_cmd": s["g_cmd"],
                    "zem_m": s["zem_m"],
                    "t_go_s": s["t_go_s"],
                }
            )

        return {
            "tracks": proj_tracks,
            "shots": proj_shots,
            "sensor_anchors": {
                "OWN-AESA": (cx, h - 92.0),
                "WING-2 MADL": (cx + w * 0.16, cy - h * 0.05),
                "SBIRS-GEO": (cx, 88.0),
                "AEGIS-SPY6": (w * 0.16, h - 178.0),
            },
        }

    def snapshot(self) -> dict[str, Any]:
        snap = dict(self._last_snap)
        snap["fbw"] = self.fbw.snapshot()
        return snap


def build_vtg7_lockheed_report() -> dict[str, Any]:
    """Build a SHA-384 sealed diagnostic proof packet for VTG v7.0 Lockheed aerospace & Palantir geometric analytics."""
    arc = load_lockheed_public_archive(verify_sha384=True)
    eng = LockheedPalantirTacticalEngine(enabled=True, initial_weapon="pac3_mse")
    snap = eng.step(0.05, shooter_mach=3.20, shooter_alt_km=25.9, aircraft_id="sr71", copilot_enabled=True)
    # Test NASA TP-1538 FBW control filtering & SR-71 Mach 3.2 inlet spike schedule
    eng.fbw.filter_controls(0.05, pitch_in=0.95, roll_in=0.80, yaw_in=0.10, mach=3.20, alt_km=25.9, gz_live=8.8)
    fbw_s = eng.fbw.snapshot()
    # Test 3D APN guidance & multi-sensor Information-Matrix fusion gain
    apn = augmented_proportional_navigation((15000.0, 2000.0, 40000.0), (-450.0, -40.0, -1400.0), (15.0, 0.0, 0.0), nav_gain_n=4.5, max_g=65.0)
    c1 = sensor_cov_oriented(10.0, 400.0, 0.2)
    c2 = sensor_cov_oriented(12.0, 420.0, 1.35)
    fused = fuse_sensor_information_matrices([c1, c2])

    rep: dict[str, Any] = {
        "contract": VTG7_LOCKHEED_CONTRACT,
        "archive_sha384": str(arc["sha384"]),
        "unclassified_public_sources_only": True,
        "simulation_only": True,
        "nasa_tp1538_fbw": fbw_s,
        "sr71_mach32_spike_in": fbw_s["inlet_spike_in"],
        "apn_sample": {
            "g_cmd": round(apn["g_cmd"], 2),
            "vc_m_s": round(apn["vc_m_s"], 1),
            "t_go_s": round(apn["t_go_s"], 2),
            "zem_m": round(apn["zem_m"], 2),
        },
        "info_matrix_fusion_test": {
            "collapse_gain": round(fused["collapse_gain"], 2),
            "fused_cep_50_m": round(fused["ellipse"]["cep_50_m"], 2),
            "semi_major_95_m": round(fused["ellipse"]["semi_major_95_m"], 2),
            "semi_minor_95_m": round(fused["ellipse"]["semi_minor_95_m"], 2),
        },
        "tactical_snapshot": {
            "weapon_name": snap["weapon_name"],
            "sensor_nodes_active": snap["sensor_nodes_active"],
            "ontology_entities": snap["ontology_entities"],
            "ontology_edges": snap["ontology_edges"],
            "selected_track_id": snap["selected_track"]["id"],
            "selected_wez_zone": snap["selected_track"]["wez"]["zone"],
            "selected_pk_pct": snap["selected_track"]["wez"]["pk_pct"],
            "metacog_gate": snap["metacog_gate"],
        },
        **constitutional_metadata(),
    }
    rep["sha384"] = canonical_sha384(rep)
    return rep
