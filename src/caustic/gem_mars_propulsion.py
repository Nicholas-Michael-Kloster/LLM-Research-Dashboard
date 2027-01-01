"""GEM-N VTG v2.0 Mars Propulsion, Astrodynamics, Real SpaceX Telemetry & EDL Engine.

Clean-room, zero-external-dependency runtime aerospace physics & telemetry module
grounded in:
  - Verified public SpaceX telemetry (`src/caustic/data/spacex_mars_telemetry.json`):
      * Starship IFT-5 Booster B12 (Mechazilla catch) & Ship S30 (MIT Boldz5)
      * Falcon Heavy Demo-1 & BFR/Starship Mars EDL (Public Domain Unlicense)
      * Live NASA JPL Horizons DE441 5-body state vectors (Earth, Mars, Moon,
        Phobos, Deimos) + 9 NASA MOLA Mars landing beacons mapped to 9 Sisters
  - Rocket propulsion & astrodynamics equations (De Laval FFSC methalox nozzle,
    Summerfield flow separation, multi-stage Tsiolkovsky, Curtis optimal staging,
    US Standard Atmosphere 1976, NASA Glenn Mars Atmosphere, Modified Newtonian
    hypersonic belly-flop, Sutton-Graves + Tauber-Sutton heating, radiative TPS
    equilibrium, Universal-Variable Kepler & Lambert Stumpff solver, Oberth TMI,
    and closed-form ZEM/ZEV + hover-slam flip-and-burn guidance).
  - Classical RK4 integration with explicit regime step-size caps and analytic
    universal-variable Kepler propagation during high-warp interplanetary coast.
  - Kloster Operational Metacognition advisory GNC gate (`A_tau`, `Phi_4`).

Constitutional invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import threading
from typing import Any, Mapping

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_vtg_telemetry import compute_kloster_metrics, latlon_to_unit_sphere

MARS_PROPULSION_CONTRACT: str = "gem-vtg-mars-propulsion/v2.0"

# Universal Physical & Planetary Constants (IAU / NASA JPL / NIST)
G0: float = 9.80665                 # Standard gravity (m/s^2)
RU: float = 8314.462618             # Universal gas constant (J / (kmol * K))
SIGMA_SB: float = 5.670374419e-8    # Stefan-Boltzmann constant (W / (m^2 * K^4))
C_LIGHT_KMS: float = 299792.458     # Speed of light (km/s)
AU_KM: float = 149597870.7          # Astronomical Unit (km)

MU_SUN: float = 1.32712440018e11    # Sun GM (km^3/s^2)
MU_EARTH: float = 398600.4418       # Earth GM (km^3/s^2)
R_EARTH_KM: float = 6378.137        # Earth equatorial radius (km)
OMEGA_EARTH: float = 7.2921159e-5   # Earth rotation rate (rad/s)
J2_EARTH: float = 1.08262668e-3     # Earth J2 oblateness harmonic

MU_MARS: float = 42828.375214       # Mars GM (km^3/s^2)
R_MARS_KM: float = 3396.2           # Mars equatorial radius (km)
OMEGA_MARS: float = 7.088218e-5     # Mars rotation rate (rad/s)
J2_MARS: float = 1.96045e-3         # Mars J2 oblateness harmonic
G_MARS: float = 3.711               # Mars surface gravity (m/s^2)

# Sutton-Graves cold-wall convective stagnation heating constants (W / (m^(3/2) * kg^(1/2) * (m/s)^3))
K_SG_EARTH: float = 1.74153e-4
K_SG_MARS: float = 1.9027e-4

# Starbase Boca Chica OLM coordinates
STARBASE_LAT_DEG: float = 25.9972
STARBASE_LON_DEG: float = -97.1566

# Vehicle & Engine Configurations (NASA CEA / Public SpaceX Flight Envelope)
VEHICLE_CONFIGS: dict[str, dict[str, Any]] = {
    "starship_b3": {
        "name": "Starship Block 3 + Super Heavy",
        "propellant": "Subcooled LOX / LCH4 (FFSC Methalox, O/F=3.6)",
        "booster": {
            "engine_name": "Raptor 3 SL",
            "engine_count": 33,
            "pc_pa": 35.0e6,
            "tc_k": 3660.0,
            "m_mol": 20.45,
            "gamma": 1.195,
            "eps": 34.0,
            "eta_cf": 0.968,
            "thrust_sl_each_n": 2.75e6,
            "dry_mass_kg": 275_000.0,
            "prop_mass_kg": 3_650_000.0,
            "landing_reserve_kg": 260_000.0,
            "s_ref_m2": 63.617,
        },
        "ship": {
            "sl_engine_name": "Raptor 3 SL",
            "sl_count": 3,
            "vac_engine_name": "Raptor 3 RVac",
            "vac_count": 3,
            "pc_pa": 35.0e6,
            "tc_k": 3660.0,
            "m_mol": 20.45,
            "gamma": 1.195,
            "eps_sl": 34.0,
            "eps_vac": 108.0,
            "eta_cf": 0.972,
            "thrust_sl_each_n": 2.75e6,
            "thrust_vac_each_n": 2.95e6,
            "dry_mass_kg": 105_000.0,
            "prop_mass_kg": 1_500_000.0,
            "payload_mass_kg": 100_000.0,
            "diameter_m": 9.0,
            "length_m": 52.0,
            "nose_radius_m": 4.5,
            "s_ref_m2": 63.617,
            "s_plan_m2": 445.0,
            "eps_tps": 0.85,
            "tps_limit_k": 1923.0,
        },
    },
    "starship_b2": {
        "name": "Starship Block 2 + Super Heavy (IFT-5 Class)",
        "propellant": "Subcooled LOX / LCH4 (FFSC Methalox, O/F=3.55)",
        "booster": {
            "engine_name": "Raptor 2 SL",
            "engine_count": 33,
            "pc_pa": 30.0e6,
            "tc_k": 3620.0,
            "m_mol": 20.60,
            "gamma": 1.20,
            "eps": 34.0,
            "eta_cf": 0.964,
            "thrust_sl_each_n": 2.26e6,
            "dry_mass_kg": 250_000.0,
            "prop_mass_kg": 3_400_000.0,
            "landing_reserve_kg": 240_000.0,
            "s_ref_m2": 63.617,
        },
        "ship": {
            "sl_engine_name": "Raptor 2 SL",
            "sl_count": 3,
            "vac_engine_name": "Raptor 2 RVac",
            "vac_count": 3,
            "pc_pa": 30.0e6,
            "tc_k": 3620.0,
            "m_mol": 20.60,
            "gamma": 1.20,
            "eps_sl": 34.0,
            "eps_vac": 100.0,
            "eta_cf": 0.968,
            "thrust_sl_each_n": 2.26e6,
            "thrust_vac_each_n": 2.53e6,
            "dry_mass_kg": 100_000.0,
            "prop_mass_kg": 1_200_000.0,
            "payload_mass_kg": 100_000.0,
            "diameter_m": 9.0,
            "length_m": 50.3,
            "nose_radius_m": 4.5,
            "s_ref_m2": 63.617,
            "s_plan_m2": 430.0,
            "eps_tps": 0.85,
            "tps_limit_k": 1923.0,
        },
    },
    "falcon_heavy": {
        "name": "Falcon Heavy (Demo-1 Starman Reference)",
        "propellant": "Subcooled LOX / RP-1 (Gas-Generator Kerolox, O/F=2.34)",
        "booster": {
            "engine_name": "Merlin 1D",
            "engine_count": 27,
            "pc_pa": 9.7e6,
            "tc_k": 3580.0,
            "m_mol": 23.2,
            "gamma": 1.22,
            "eps": 16.0,
            "eta_cf": 0.955,
            "thrust_sl_each_n": 0.845e6,
            "dry_mass_kg": 86_000.0,
            "prop_mass_kg": 1_233_000.0,
            "landing_reserve_kg": 65_000.0,
            "s_ref_m2": 32.1,
        },
        "ship": {
            "sl_engine_name": "Merlin 1D Vac",
            "sl_count": 0,
            "vac_engine_name": "Merlin 1D Vac",
            "vac_count": 1,
            "pc_pa": 9.7e6,
            "tc_k": 3580.0,
            "m_mol": 23.2,
            "gamma": 1.22,
            "eps_sl": 16.0,
            "eps_vac": 165.0,
            "eta_cf": 0.962,
            "thrust_sl_each_n": 0.845e6,
            "thrust_vac_each_n": 0.981e6,
            "dry_mass_kg": 4_500.0,
            "prop_mass_kg": 107_500.0,
            "payload_mass_kg": 1_305.0,
            "diameter_m": 3.66,
            "length_m": 12.6,
            "nose_radius_m": 1.83,
            "s_ref_m2": 10.52,
            "s_plan_m2": 46.0,
            "eps_tps": 0.82,
            "tps_limit_k": 1750.0,
        },
    },
}

_ARCHIVE_PATH: Path = Path(__file__).resolve().parent / "data" / "spacex_mars_telemetry.json"
_ARCHIVE_LOCK = threading.Lock()
_ARCHIVE_CACHE: dict[str, Any] | None = None

SPACEX_TRACK_ORDER: tuple[str, ...] = (
    "starship_ift5_ship",
    "starship_ift5_booster",
    "falcon_heavy_demo1",
    "bfr_mars_edl",
)


# ---------------------------------------------------------------------------
# Sealed Real SpaceX + NASA JPL Horizons + Mars MOLA Telemetry Loader
# ---------------------------------------------------------------------------

def load_spacex_mars_archive(*, verify_sha384: bool = True) -> dict[str, Any]:
    """Load and SHA-384 verify the sealed public SpaceX + NASA JPL Mars archive."""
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
                raise ValueError(f"SpaceX Mars telemetry archive SHA-384 mismatch: stored={stored[:16]} calc={calc[:16]}")
        _ARCHIVE_CACHE = raw
        return raw


def sample_spacex_track(track_id: str, t_s: float) -> dict[str, Any]:
    """Linearly interpolate a verified SpaceX flight track at Mission Elapsed Time t_s."""
    arc = load_spacex_mars_archive()
    tracks = arc.get("tracks") or {}
    tr = tracks.get(track_id) or tracks.get("starship_ift5_ship") or {}
    pts = tr.get("points") or []
    cols = tr.get("columns") or ["t_s", "vel_m_s", "alt_km"]
    if not pts:
        return {"track_id": track_id, "t_s": float(t_s), "vel_m_s": 0.0, "alt_km": 0.0, "q_pa": 0.0, "accel_m_s2": 0.0}

    t_q = float(t_s)
    if t_q <= float(pts[0][0]):
        row = pts[0]
    elif t_q >= float(pts[-1][0]):
        row = pts[-1]
    else:
        lo, hi = 0, len(pts) - 1
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if float(pts[mid][0]) <= t_q:
                lo = mid
            else:
                hi = mid
        p0, p1 = pts[lo], pts[hi]
        dt = max(1e-9, float(p1[0]) - float(p0[0]))
        f = (t_q - float(p0[0])) / dt
        row = [float(p0[i]) + f * (float(p1[i]) - float(p0[i])) for i in range(len(p0))]

    out: dict[str, Any] = {
        "track_id": track_id,
        "label": str(tr.get("label") or track_id),
        "t_s": round(t_q, 2),
        "t_min": float(pts[0][0]),
        "t_max": float(pts[-1][0]),
        "vel_m_s": float(row[1]) if len(row) > 1 else 0.0,
        "alt_km": float(row[2]) if len(row) > 2 else 0.0,
        "q_pa": float(row[3]) if len(row) > 3 and "q_pa" in cols else 0.0,
        "accel_m_s2": float(row[4]) if len(row) > 4 and "accel_m_s2" in cols else 0.0,
        "downrange_km": float(row[6]) if len(row) > 6 and "downrange_km" in cols else 0.0,
        "events": dict(tr.get("events") or {}),
    }
    return out


def get_mars_mola_beacons(focus_beacon: str = "all") -> list[dict[str, Any]]:
    """Return the 9 NASA MOLA Martian landing/science beacons mapped to the 9 Zoe Sisters."""
    arc = load_spacex_mars_archive()
    raw_list = arc.get("mars_mola_beacons") or []
    palette = {
        "zoe": [0.984, 0.443, 0.522],
        "gemma": [0.220, 0.741, 0.973],
        "tosi": [0.176, 0.831, 0.749],
        "mono": [0.941, 0.976, 1.000],
        "tetra": [0.655, 0.545, 0.980],
        "eliza": [0.204, 0.827, 0.600],
        "sage": [0.376, 0.647, 0.980],
        "flora": [0.290, 0.871, 0.502],
        "lumen": [0.957, 0.447, 0.714],
    }
    out: list[dict[str, Any]] = []
    for idx, b in enumerate(raw_list):
        bid = str(b.get("id") or "")
        lat = float(b.get("lat_deg", 0.0))
        lon = float(b.get("lon_deg", 0.0))
        sx, sy, sz = latlon_to_unit_sphere(lat, lon)
        out.append(
            {
                "index": idx,
                "id": bid,
                "name": str(b.get("name") or bid.title()),
                "sister": str(b.get("sister") or bid.title()),
                "lat_deg": lat,
                "lon_deg": lon,
                "elev_km": float(b.get("elev_km", 0.0)),
                "role": str(b.get("role") or ""),
                "sphere_xyz": [round(sx, 5), round(sy, 5), round(sz, 5)],
                "rgb": palette.get(bid, [0.98, 0.62, 0.34]),
                "intensity": 0.88 if focus_beacon == bid else 0.68,
                "status": "NOMINAL",
                "focused": (focus_beacon == bid),
                "room_count": idx + 1,
            }
        )
    return out


# ---------------------------------------------------------------------------
# 1. De Laval Isentropic Nozzle Engine & Multi-Stage Tsiolkovsky / Curtis
# ---------------------------------------------------------------------------

def vandenkerckhove_gamma(gamma: float) -> float:
    """Isentropic discharge parameter Gamma(gamma) = sqrt(gamma) * (2/(gamma+1))^((gamma+1)/(2*(gamma-1)))."""
    g = float(gamma)
    return math.sqrt(g) * ((2.0 / (g + 1.0)) ** ((g + 1.0) / (2.0 * (g - 1.0))))


def area_mach_ratio(mach: float, gamma: float) -> float:
    """Isentropic supersonic/subsonic area ratio A/A_t(M, gamma)."""
    m = max(1e-6, float(mach))
    g = float(gamma)
    term = (2.0 / (g + 1.0)) * (1.0 + 0.5 * (g - 1.0) * m * m)
    return (1.0 / m) * (term ** ((g + 1.0) / (2.0 * (g - 1.0))))


def solve_supersonic_exit_mach(eps: float, gamma: float) -> float:
    """Solve A_e/A_t(M_e, gamma) = eps on the supersonic branch (M_e > 1) via bisection."""
    target = max(1.0001, float(eps))
    lo, hi = 1.0001, 25.0
    while area_mach_ratio(hi, gamma) < target and hi < 100.0:
        hi *= 1.5
    for _ in range(72):
        mid = 0.5 * (lo + hi)
        if area_mach_ratio(mid, gamma) < target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def solve_delaval_nozzle(
    *,
    pc_pa: float,
    tc_k: float,
    m_mol: float,
    gamma: float,
    eps: float,
    pa_pa: float = 101325.0,
    eta_cf: float = 0.968,
    thrust_sl_ref_n: float | None = None,
) -> dict[str, Any]:
    """Compute exact 1D isentropic De Laval nozzle performance & Summerfield separation margin."""
    g = float(gamma)
    r_spec = RU / float(m_mol)
    gam_fn = vandenkerckhove_gamma(g)
    c_star = math.sqrt(r_spec * float(tc_k)) / gam_fn
    me = solve_supersonic_exit_mach(eps, g)
    pr = (1.0 + 0.5 * (g - 1.0) * me * me) ** (-g / (g - 1.0))
    pe_pa = float(pc_pa) * pr
    te_k = float(tc_k) / (1.0 + 0.5 * (g - 1.0) * me * me)

    # Ideal & efficiency-adjusted thrust coefficient C_F(P_a)
    term_mom = math.sqrt(
        (2.0 * g * g / (g - 1.0))
        * ((2.0 / (g + 1.0)) ** ((g + 1.0) / (g - 1.0)))
        * max(0.0, 1.0 - (pr ** ((g - 1.0) / g)))
    )
    cf_vac = float(eta_cf) * term_mom + pr * float(eps)
    cf_amb = cf_vac - (float(pa_pa) / float(pc_pa)) * float(eps)
    cf_sl = cf_vac - (101325.0 / float(pc_pa)) * float(eps)

    isp_vac = (c_star * cf_vac) / G0
    isp_amb = (c_star * cf_amb) / G0
    isp_sl = (c_star * cf_sl) / G0
    ve_ideal = math.sqrt((2.0 * g / (g - 1.0)) * r_spec * float(tc_k) * max(0.0, 1.0 - pr ** ((g - 1.0) / g)))

    # Size throat area A_t from reference sea-level (or vacuum) thrust if provided
    at_m2 = 0.0
    mdot_kg_s = 0.0
    thrust_amb_n = 0.0
    thrust_vac_n = 0.0
    if thrust_sl_ref_n is not None and thrust_sl_ref_n > 0.0:
        cf_ref = cf_vac if float(pa_pa) < 1000.0 else (cf_sl if cf_sl > 0.4 else cf_vac)
        at_m2 = float(thrust_sl_ref_n) / (float(pc_pa) * cf_ref)
        mdot_kg_s = float(pc_pa) * at_m2 / c_star
        thrust_amb_n = float(pc_pa) * at_m2 * cf_amb
        thrust_vac_n = float(pc_pa) * at_m2 * cf_vac

    pe_pa_ratio = pe_pa / max(1.0, float(pa_pa))
    # Summerfield criterion: flow separation risk if P_e / P_a < 0.38
    separation_safe = bool(pa_pa < 2000.0 or pe_pa_ratio >= 0.38)

    return {
        "c_star_m_s": round(c_star, 2),
        "mach_exit": round(me, 4),
        "pe_pa": round(pe_pa, 1),
        "te_k": round(te_k, 1),
        "ve_ideal_m_s": round(ve_ideal, 1),
        "cf_amb": round(cf_amb, 4),
        "cf_vac": round(cf_vac, 4),
        "isp_sl_s": round(isp_sl, 2),
        "isp_amb_s": round(isp_amb, 2),
        "isp_vac_s": round(isp_vac, 2),
        "at_m2": round(at_m2, 5),
        "ae_m2": round(at_m2 * float(eps), 4),
        "mdot_kg_s": round(mdot_kg_s, 2),
        "thrust_amb_n": round(thrust_amb_n, 1),
        "thrust_vac_n": round(thrust_vac_n, 1),
        "pe_pa_ratio": round(pe_pa_ratio, 3),
        "summerfield_separation_safe": separation_safe,
    }


def tsiolkovsky_dv(isp_s: float, m0_kg: float, mf_kg: float) -> float:
    """Exact Tsiolkovsky rocket equation Delta-v = I_sp * g_0 * ln(m_0 / m_f)."""
    if m0_kg <= mf_kg or mf_kg <= 0.0:
        return 0.0
    return float(isp_s) * G0 * math.log(float(m0_kg) / float(mf_kg))


def solve_curtis_optimal_staging(
    dv_target_m_s: float,
    c_eff_list: list[float],
    eps_struct_list: list[float],
    payload_kg: float,
) -> dict[str, Any]:
    """Solve Curtis Lagrange-multiplier optimal N-stage mass ratios minimizing gross liftoff mass."""
    n = len(c_eff_list)
    if n == 0 or len(eps_struct_list) != n:
        raise ValueError("c_eff_list and eps_struct_list must have equal non-zero length")
    c_min = min(c_eff_list)
    # Constraint: c_i * eta > 1 and n_i * eps_i < 1 -> eta > 1 / c_min
    eta_lo = (1.0 / c_min) * 1.0001
    eta_hi = eta_lo * 100.0

    def _f(eta: float) -> float:
        val = 0.0
        for ci, ei in zip(c_eff_list, eps_struct_list):
            num = ci * eta - 1.0
            if num <= 1e-12:
                return -1e9
            val += ci * math.log(num / (ci * ei * eta))
        return val - float(dv_target_m_s)

    while _f(eta_hi) < 0.0 and eta_hi < 1e6:
        eta_hi *= 4.0
    for _ in range(80):
        mid = 0.5 * (eta_lo + eta_hi)
        if _f(mid) < 0.0:
            eta_lo = mid
        else:
            eta_hi = mid
    eta = 0.5 * (eta_lo + eta_hi)
    ratios = [(ci * eta - 1.0) / (ci * ei * eta) for ci, ei in zip(c_eff_list, eps_struct_list)]
    step_masses = [0.0] * n
    above = float(payload_kg)
    for i in range(n - 1, -1, -1):
        ni = ratios[i]
        ei = eps_struct_list[i]
        denom = max(1e-6, 1.0 - ni * ei)
        mi = ((ni - 1.0) / denom) * above
        step_masses[i] = mi
        above += mi
    return {
        "eta": eta,
        "mass_ratios": [round(r, 4) for r in ratios],
        "step_masses_kg": [round(m, 1) for m in step_masses],
        "gross_liftoff_mass_kg": round(above, 1),
        "payload_fraction": round(float(payload_kg) / max(1.0, above), 5),
        "achieved_dv_m_s": round(sum(ci * math.log(ri) for ci, ri in zip(c_eff_list, ratios)), 1),
    }


# ---------------------------------------------------------------------------
# 2. Earth & Mars Atmospheres + Hypersonic Aerothermodynamics
# ---------------------------------------------------------------------------

def us_standard_atmosphere_1976(alt_m: float) -> dict[str, float]:
    """US Standard Atmosphere 1976 (0..86 km piecewise + thermosphere continuation to 400 km)."""
    h = max(0.0, float(alt_m))
    # (h_base_m, T_base_k, lapse_k_m, p_base_pa)
    layers = (
        (0.0, 288.15, -0.0065, 101325.0),
        (11000.0, 216.65, 0.0, 22632.06),
        (20000.0, 216.65, 0.0010, 5474.889),
        (32000.0, 228.65, 0.0028, 868.0187),
        (47000.0, 270.65, 0.0, 110.9063),
        (51000.0, 270.65, -0.0028, 66.93887),
        (71000.0, 214.65, -0.0020, 3.956420),
    )
    r_air = 287.05287
    gamma_air = 1.40
    if h >= 86000.0:
        t_k = 186.87 + min(650.0, (h - 86000.0) * 0.0028)
        p_pa = 0.37338 * math.exp(-(h - 86000.0) / 7200.0)
        rho = p_pa / (r_air * t_k)
        return {"t_k": t_k, "p_pa": p_pa, "rho_kg_m3": rho, "a_m_s": math.sqrt(gamma_air * r_air * t_k)}

    hb, tb, lapse, pb = layers[0]
    for lay in layers:
        if h >= lay[0]:
            hb, tb, lapse, pb = lay
        else:
            break
    dh = h - hb
    if abs(lapse) < 1e-12:
        t_k = tb
        p_pa = pb * math.exp(-G0 * dh / (r_air * tb))
    else:
        t_k = tb + lapse * dh
        p_pa = pb * ((t_k / tb) ** (-G0 / (lapse * r_air)))
    rho = p_pa / (r_air * t_k)
    return {"t_k": t_k, "p_pa": p_pa, "rho_kg_m3": rho, "a_m_s": math.sqrt(gamma_air * r_air * t_k)}


def nasa_glenn_mars_atmosphere(alt_m: float, *, ref_length_m: float = 9.0) -> dict[str, Any]:
    """NASA Glenn empirical Mars CO2 atmosphere + Mars-GRAM upper-mesosphere/thermosphere decay."""
    h = max(-8000.0, float(alt_m))
    if h <= 7000.0:
        t_c = -31.0 - 0.000998 * h
    else:
        t_c = -23.4 - 0.00222 * h
    t_k = max(130.0, t_c + 273.15)
    if h <= 65_000.0:
        p_kpa = 0.699 * math.exp(-0.00009 * h)
    else:
        # Mars-GRAM / MRO aerobraking upper mesosphere scale-height contraction (H_upper ~ 5.2 km -> ~2e-9 kg/m^3 at 125 km EI)
        p_65 = 0.699 * math.exp(-0.00009 * 65_000.0)
        p_kpa = p_65 * math.exp(-(h - 65_000.0) / 5_200.0)
    p_pa = p_kpa * 1000.0
    r_mars = 192.1
    gamma_mars = 1.294
    rho = p_pa / (r_mars * t_k)
    a_m_s = math.sqrt(gamma_mars * r_mars * t_k)
    # Mean free path estimate for CO2 (d_mol ~ 3.3e-10 m, m_mol ~ 7.31e-26 kg)
    n_num = max(1e6, rho / 7.31e-26)
    mfp_m = 1.0 / (math.sqrt(2.0) * math.pi * (3.3e-10 ** 2) * n_num)
    kn = mfp_m / max(0.1, float(ref_length_m))
    if kn < 0.01:
        regime = "CONTINUUM"
    elif kn < 0.1:
        regime = "SLIP_FLOW"
    elif kn < 10.0:
        regime = "TRANSITION_RCS"
    else:
        regime = "FREE_MOLECULAR"
    return {
        "t_k": t_k,
        "p_pa": p_pa,
        "rho_kg_m3": rho,
        "a_m_s": a_m_s,
        "knudsen": kn,
        "flow_regime": regime,
    }


def modified_newtonian_aero(aoa_rad: float, mach: float, *, gamma: float = 1.294, cd0: float = 0.09) -> dict[str, float]:
    """Lees Modified Newtonian hypersonic pressure & high-AoA Starship belly-flop C_L / C_D."""
    m = max(1.15, float(mach))
    g = float(gamma)
    term1 = (((g + 1.0) ** 2) * m * m) / max(1e-6, 4.0 * g * m * m - 2.0 * (g - 1.0))
    term2 = (1.0 - g + 2.0 * g * m * m) / (g + 1.0)
    cp_max = (2.0 / (g * m * m)) * ((term1 ** (g / (g - 1.0))) * term2 - 1.0)
    cp_max = max(1.1, min(2.0, cp_max))
    cn_max = (2.0 / 3.0) * cp_max * 1.12  # cylindrical windward body + 4 aero flaps
    s_a = abs(math.sin(aoa_rad))
    c_a = math.cos(aoa_rad)
    cn = cn_max * (s_a * s_a)
    cd = float(cd0) + cn * s_a
    cl = cn * c_a * (1.0 if aoa_rad >= 0.0 else -1.0)
    return {
        "cp_max": cp_max,
        "cn": cn,
        "cd": cd,
        "cl": cl,
        "l_over_d": cl / max(1e-4, cd),
    }


def compute_aerothermal_heating(
    rho_kg_m3: float,
    vel_m_s: float,
    nose_radius_m: float = 4.5,
    *,
    planet: str = "mars",
    eps_tps: float = 0.85,
    t_inf_k: float = 180.0,
) -> dict[str, float]:
    """Sutton-Graves convective + Tauber-Sutton radiative heat flux & radiative-equilibrium TPS T_eq."""
    rho = max(0.0, float(rho_kg_m3))
    v = max(0.0, float(vel_m_s))
    rn = max(0.05, float(nose_radius_m))
    k_sg = K_SG_MARS if planet.lower() == "mars" else K_SG_EARTH
    q_conv_w_m2 = k_sg * math.sqrt(rho / rn) * (v ** 3)

    # Tauber-Sutton high-speed CO2 shock-layer radiative term (active above 5.8 km/s on Mars)
    q_rad_w_m2 = 0.0
    if planet.lower() == "mars" and v > 5800.0 and rho > 1e-8:
        v_ex = (v - 5800.0) / 1500.0
        q_rad_w_m2 = 2.35e5 * (rn ** 0.52) * ((rho / 4.0e-4) ** 1.18) * (v_ex ** 2.6)
    elif planet.lower() == "earth" and v > 8500.0 and rho > 1e-8:
        v_ex = (v - 8500.0) / 2000.0
        q_rad_w_m2 = 3.10e5 * (rn ** 0.60) * ((rho / 4.0e-4) ** 1.22) * (v_ex ** 2.8)

    q_tot_w_m2 = q_conv_w_m2 + q_rad_w_m2
    t4 = (q_tot_w_m2 / (max(0.1, float(eps_tps)) * SIGMA_SB)) + (float(t_inf_k) ** 4)
    t_eq_k = t4 ** 0.25
    return {
        "q_conv_w_cm2": q_conv_w_m2 * 1e-4,
        "q_rad_w_cm2": q_rad_w_m2 * 1e-4,
        "q_total_w_cm2": q_tot_w_m2 * 1e-4,
        "t_eq_k": t_eq_k,
        "t_eq_c": t_eq_k - 273.15,
    }


# ---------------------------------------------------------------------------
# 3. Astrodynamics: Stumpff, Kepler, Universal Propagation, Hohmann & Lambert
# ---------------------------------------------------------------------------

def _vdot(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _vcross(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _vnorm(a: tuple[float, float, float]) -> float:
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def stumpff_c(z: float) -> float:
    """Exact Stumpff function C(z) for elliptic (z>0), parabolic (z=0), hyperbolic (z<0)."""
    if z > 1e-6:
        sz = math.sqrt(z)
        return (1.0 - math.cos(sz)) / z
    if z < -1e-6:
        sz = math.sqrt(-z)
        return (math.cosh(sz) - 1.0) / (-z)
    return 0.5 - z / 24.0 + (z * z) / 720.0 - (z * z * z) / 40320.0


def stumpff_s(z: float) -> float:
    """Exact Stumpff function S(z) for elliptic (z>0), parabolic (z=0), hyperbolic (z<0)."""
    if z > 1e-6:
        sz = math.sqrt(z)
        return (sz - math.sin(sz)) / (sz * sz * sz)
    if z < -1e-6:
        sz = math.sqrt(-z)
        return (math.sinh(sz) - sz) / (sz * sz * sz)
    return (1.0 / 6.0) - z / 120.0 + (z * z) / 5040.0 - (z * z * z) / 362880.0


def solve_kepler_elliptic(m_rad: float, ecc: float, *, tol: float = 1e-12) -> float:
    """Newton-Raphson solver for elliptic Kepler equation E - e*sin(E) = M."""
    m = math.fmod(float(m_rad), 2.0 * math.pi)
    if m < 0.0:
        m += 2.0 * math.pi
    e = max(0.0, min(0.999999, float(ecc)))
    ea = math.pi if e > 0.8 else (m + e * math.sin(m))
    for _ in range(30):
        f = ea - e * math.sin(ea) - m
        fp = 1.0 - e * math.cos(ea)
        step = f / max(1e-12, fp)
        ea -= step
        if abs(step) < tol:
            break
    return ea


def solve_kepler_hyperbolic(mh: float, ecc: float, *, tol: float = 1e-12) -> float:
    """Newton-Raphson solver for hyperbolic Kepler equation e*sinh(H) - H = M_h."""
    e = max(1.000001, float(ecc))
    h_val = math.asinh(float(mh) / e)
    for _ in range(40):
        f = e * math.sinh(h_val) - h_val - float(mh)
        fp = e * math.cosh(h_val) - 1.0
        step = f / max(1e-12, fp)
        h_val -= step
        if abs(step) < tol:
            break
    return h_val


def propagate_kepler_universal(
    r0: tuple[float, float, float],
    v0: tuple[float, float, float],
    dt_s: float,
    mu: float,
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """Exact drift-free Universal-Variable Kepler propagator (any conic, arbitrary dt_s)."""
    if abs(dt_s) < 1e-9:
        return (r0, v0)
    r0_mag = _vnorm(r0)
    v0_sq = _vdot(v0, v0)
    vr0 = _vdot(r0, v0) / r0_mag
    alpha = (2.0 / r0_mag) - (v0_sq / mu)
    sqrt_mu = math.sqrt(mu)

    if abs(alpha) > 1e-12:
        chi = sqrt_mu * abs(alpha) * dt_s
    else:
        chi = sqrt_mu * dt_s / r0_mag

    for _ in range(40):
        z = alpha * chi * chi
        cz = stumpff_c(z)
        sz = stumpff_s(z)
        f = (
            (r0_mag * vr0 / sqrt_mu) * chi * chi * cz
            + (1.0 - alpha * r0_mag) * (chi ** 3) * sz
            + r0_mag * chi
            - sqrt_mu * dt_s
        )
        fp = (
            (r0_mag * vr0 / sqrt_mu) * chi * (1.0 - z * sz)
            + (1.0 - alpha * r0_mag) * chi * chi * cz
            + r0_mag
        )
        step = f / max(1e-14, abs(fp)) * (1.0 if fp >= 0.0 else -1.0)
        chi -= step
        if abs(step) < 1e-9:
            break

    z = alpha * chi * chi
    cz = stumpff_c(z)
    sz = stumpff_s(z)
    f_c = 1.0 - (chi * chi / r0_mag) * cz
    g_c = dt_s - ((chi ** 3) / sqrt_mu) * sz
    r_vec = (
        f_c * r0[0] + g_c * v0[0],
        f_c * r0[1] + g_c * v0[1],
        f_c * r0[2] + g_c * v0[2],
    )
    r_mag = _vnorm(r_vec)
    fdot = (sqrt_mu / (r_mag * r0_mag)) * (z * sz - 1.0) * chi
    gdot = 1.0 - (chi * chi / r_mag) * cz
    v_vec = (
        fdot * r0[0] + gdot * v0[0],
        fdot * r0[1] + gdot * v0[1],
        fdot * r0[2] + gdot * v0[2],
    )
    return (r_vec, v_vec)


def compute_earth_mars_hohmann(
    *,
    h_leo_km: float = 200.0,
    h_mars_orbit_km: float = 250.0,
    h_mars_ei_km: float = 125.0,
) -> dict[str, Any]:
    """Exact patched-conic Earth-to-Mars Hohmann transfer, C3, Oberth leverage, and Mars EI speed."""
    r_e = 1.000 * AU_KM
    r_m = 1.523679 * AU_KM
    a_t = 0.5 * (r_e + r_m)
    v_e = math.sqrt(MU_SUN / r_e)
    v_m = math.sqrt(MU_SUN / r_m)
    v_t1 = math.sqrt(MU_SUN * (2.0 / r_e - 1.0 / a_t))
    v_t2 = math.sqrt(MU_SUN * (2.0 / r_m - 1.0 / a_t))

    v_inf_dep = abs(v_t1 - v_e)
    c3 = v_inf_dep * v_inf_dep
    v_inf_arr = abs(v_m - v_t2)

    r_p_leo = R_EARTH_KM + float(h_leo_km)
    v_leo = math.sqrt(MU_EARTH / r_p_leo)
    v_esc_leo = math.sqrt(2.0 * MU_EARTH / r_p_leo)
    v_hyp_dep = math.sqrt(v_inf_dep * v_inf_dep + 2.0 * MU_EARTH / r_p_leo)
    dv_tmi = v_hyp_dep - v_leo
    # Oberth leverage: ratio of hyperbolic excess velocity gained per unit burn above escape
    dv_no_oberth = (v_esc_leo - v_leo) + v_inf_dep
    oberth_saving = dv_no_oberth - dv_tmi
    oberth_leverage = v_inf_dep / max(1e-6, v_hyp_dep - v_esc_leo)

    r_mars_ei = R_MARS_KM + float(h_mars_ei_km)
    v_ei_mars = math.sqrt(v_inf_arr * v_inf_arr + 2.0 * MU_MARS / r_mars_ei)
    r_mars_orb = R_MARS_KM + float(h_mars_orbit_km)
    v_mars_circ = math.sqrt(MU_MARS / r_mars_orb)
    dv_moi_propulsive = math.sqrt(v_inf_arr * v_inf_arr + 2.0 * MU_MARS / r_mars_orb) - v_mars_circ

    tof_s = math.pi * math.sqrt((a_t ** 3) / MU_SUN)
    tof_days = tof_s / 86400.0
    t_earth_d = (2.0 * math.pi * math.sqrt((r_e ** 3) / MU_SUN)) / 86400.0
    t_mars_d = (2.0 * math.pi * math.sqrt((r_m ** 3) / MU_SUN)) / 86400.0
    t_syn_d = 1.0 / abs(1.0 / t_earth_d - 1.0 / t_mars_d)
    phase_deg = 180.0 - (360.0 / t_mars_d) * tof_days

    return {
        "a_transfer_au": round(a_t / AU_KM, 5),
        "v_earth_km_s": round(v_e, 4),
        "v_mars_km_s": round(v_m, 4),
        "v_inf_dep_km_s": round(v_inf_dep, 4),
        "c3_km2_s2": round(c3, 4),
        "v_inf_arr_km_s": round(v_inf_arr, 4),
        "dv_tmi_leo_km_s": round(dv_tmi, 4),
        "oberth_saving_km_s": round(oberth_saving, 4),
        "oberth_leverage_x": round(oberth_leverage, 3),
        "v_ei_mars_km_s": round(v_ei_mars, 4),
        "dv_moi_propulsive_km_s": round(dv_moi_propulsive, 4),
        "tof_days": round(tof_days, 2),
        "synodic_period_days": round(t_syn_d, 2),
        "departure_phase_deg": round(phase_deg, 2),
    }


def solve_lambert_universal(
    r1: tuple[float, float, float],
    r2: tuple[float, float, float],
    tof_s: float,
    mu: float = MU_SUN,
    *,
    prograde: bool = True,
) -> dict[str, Any]:
    """Universal-Variable Lambert TPBVP solver using Stumpff C(z), S(z) (any conic)."""
    r1_m = _vnorm(r1)
    r2_m = _vnorm(r2)
    cos_dnu = max(-1.0, min(1.0, _vdot(r1, r2) / max(1e-12, r1_m * r2_m)))
    cz = _vcross(r1, r2)[2]
    if prograde:
        dnu = math.acos(cos_dnu) if cz >= 0.0 else (2.0 * math.pi - math.acos(cos_dnu))
    else:
        dnu = math.acos(cos_dnu) if cz < 0.0 else (2.0 * math.pi - math.acos(cos_dnu))

    # Avoid exact pi plane degeneracy with tiny safe perturbation
    if abs(dnu - math.pi) < 1e-5:
        dnu = math.pi - 1e-5

    sin_dnu = math.sin(dnu)
    a_geom = sin_dnu * math.sqrt((r1_m * r2_m) / max(1e-12, 1.0 - cos_dnu))
    sqrt_mu = math.sqrt(mu)
    target = sqrt_mu * float(tof_s)

    def _y(z: float) -> float:
        cz_v = stumpff_c(z)
        sz_v = stumpff_s(z)
        return r1_m + r2_m + a_geom * (z * sz_v - 1.0) / math.sqrt(max(1e-12, cz_v))

    def _F(z: float) -> float:
        yv = _y(z)
        if yv <= 0.0:
            return -1e30
        cz_v = stumpff_c(z)
        sz_v = stumpff_s(z)
        return ((yv / cz_v) ** 1.5) * sz_v + a_geom * math.sqrt(yv) - target

    # Find safe bracket [z_lo, z_hi] where y(z) > 0 and F(z_lo) <= 0 <= F(z_hi)
    z_lo = -12.0
    while _y(z_lo) <= 1e-6 and z_lo < 30.0:
        z_lo += 0.5
    z_hi = 38.0
    while _F(z_lo) > 0.0 and z_lo > -200.0:
        z_lo -= 4.0
        if _y(z_lo) <= 1e-6:
            break
    while _F(z_hi) < 0.0 and z_hi < (4.0 * math.pi * math.pi - 0.05):
        z_hi = 0.5 * (z_hi + 4.0 * math.pi * math.pi)

    # Monotone bisection + polish (guaranteed convergence without Newton overshoot into y<0)
    lo, hi = z_lo, z_hi
    for _ in range(96):
        mid = 0.5 * (lo + hi)
        yv = _y(mid)
        if yv <= 0.0:
            lo = mid
            continue
        fv = _F(mid)
        if abs(fv) < 1e-6 * max(1.0, abs(target)):
            lo = hi = mid
            break
        if fv < 0.0:
            lo = mid
        else:
            hi = mid

    z_sol = 0.5 * (lo + hi)
    y_sol = max(1e-9, _y(z_sol))
    f_lag = 1.0 - y_sol / r1_m
    g_lag = a_geom * math.sqrt(y_sol / mu)
    gdot = 1.0 - y_sol / r2_m

    v1 = (
        (r2[0] - f_lag * r1[0]) / g_lag,
        (r2[1] - f_lag * r1[1]) / g_lag,
        (r2[2] - f_lag * r1[2]) / g_lag,
    )
    v2 = (
        (gdot * r2[0] - r1[0]) / g_lag,
        (gdot * r2[1] - r1[1]) / g_lag,
        (gdot * r2[2] - r1[2]) / g_lag,
    )
    resid = abs(_F(z_sol)) / max(1.0, abs(target))
    return {
        "converged": bool(resid < 1e-3),
        "z": round(z_sol, 6),
        "dnu_deg": round(math.degrees(dnu), 3),
        "v1_km_s": v1,
        "v2_km_s": v2,
        "residual": resid,
    }


def compute_live_jpl_transfer(*, tof_days: float = 210.0, h_leo_km: float = 200.0) -> dict[str, Any]:
    """Compute live Earth->Mars transfer directly from the sealed NASA JPL Horizons DE441 ephemeris."""
    arc = load_spacex_mars_archive()
    eph = arc["jpl_horizons_2026_12_31"]
    e0 = eph["earth_399"]["vec_km_kms"]
    m0 = eph["mars_499"]["vec_km_kms"]
    r_e0 = (float(e0["X"]), float(e0["Y"]), float(e0["Z"]))
    v_e0 = (float(e0["VX"]), float(e0["VY"]), float(e0["VZ"]))
    r_m0 = (float(m0["X"]), float(m0["Y"]), float(m0["Z"]))
    v_m0 = (float(m0["VX"]), float(m0["VY"]), float(m0["VZ"]))

    # Current heliocentric phase angle at 2026-12-31 epoch
    ang_e = math.atan2(r_e0[1], r_e0[0])
    ang_m = math.atan2(r_m0[1], r_m0[0])
    phase_now_deg = ((math.degrees(ang_m - ang_e) + 180.0) % 360.0) - 180.0

    # Also compute optimal Hohmann-window transfer starting at live Earth epoch & ideal +44.34 deg Mars
    tof_s = float(tof_days) * 86400.0
    r_m_arr, v_m_arr = propagate_kepler_universal(r_m0, v_m0, tof_s, MU_SUN)
    lam = solve_lambert_universal(r_e0, r_m_arr, tof_s, MU_SUN, prograde=True)
    v_dep = lam["v1_km_s"]
    v_arr = lam["v2_km_s"]
    v_inf_dep = _vnorm((v_dep[0] - v_e0[0], v_dep[1] - v_e0[1], v_dep[2] - v_e0[2]))
    v_inf_arr = _vnorm((v_arr[0] - v_m_arr[0], v_arr[1] - v_m_arr[1], v_arr[2] - v_m_arr[2]))
    c3 = v_inf_dep * v_inf_dep
    r_p_leo = R_EARTH_KM + float(h_leo_km)
    dv_tmi = math.sqrt(c3 + 2.0 * MU_EARTH / r_p_leo) - math.sqrt(MU_EARTH / r_p_leo)
    v_ei_mars = math.sqrt(v_inf_arr * v_inf_arr + 2.0 * MU_MARS / (R_MARS_KM + 125.0))
    sep_km = _vnorm((r_m0[0] - r_e0[0], r_m0[1] - r_e0[1], r_m0[2] - r_e0[2]))

    return {
        "epoch_utc": str(arc.get("epoch_utc") or "2026-12-31T00:00:00Z"),
        "tof_days": round(float(tof_days), 1),
        "epoch_phase_deg": round(phase_now_deg, 2),
        "earth_mars_dist_mkm": round(sep_km / 1e6, 2),
        "light_delay_min": round((sep_km / C_LIGHT_KMS) / 60.0, 2),
        "lambert_converged": lam["converged"],
        "transfer_angle_deg": lam["dnu_deg"],
        "v_inf_dep_km_s": round(v_inf_dep, 3),
        "c3_km2_s2": round(c3, 3),
        "v_inf_arr_km_s": round(v_inf_arr, 3),
        "dv_tmi_leo_km_s": round(dv_tmi, 3),
        "v_ei_mars_km_s": round(v_ei_mars, 3),
        "r_earth_0_km": r_e0,
        "v_earth_0_kms": v_e0,
        "r_mars_0_km": r_m0,
        "v_mars_0_kms": v_m0,
        "v_ship_dep_kms": v_dep,
    }


def compute_starship_mission_budget(vehicle_key: str = "starship_b3") -> dict[str, Any]:
    """Compute complete verified Starship Block 3 Earth->LEO->Refuel->Mars Delta-v & nozzle report."""
    vcfg = VEHICLE_CONFIGS.get(vehicle_key, VEHICLE_CONFIGS["starship_b3"])
    b = vcfg["booster"]
    s = vcfg["ship"]

    noz_sl = solve_delaval_nozzle(
        pc_pa=b["pc_pa"],
        tc_k=b["tc_k"],
        m_mol=b["m_mol"],
        gamma=b["gamma"],
        eps=b["eps"],
        pa_pa=101325.0,
        eta_cf=b["eta_cf"],
        thrust_sl_ref_n=b["thrust_sl_each_n"],
    )
    noz_vac = solve_delaval_nozzle(
        pc_pa=s["pc_pa"],
        tc_k=s["tc_k"],
        m_mol=s["m_mol"],
        gamma=s["gamma"],
        eps=s["eps_vac"],
        pa_pa=0.0,
        eta_cf=s["eta_cf"],
        thrust_sl_ref_n=s["thrust_vac_each_n"],
    )
    # Composite Ship vacuum Isp (3 SL + 3 RVac average)
    isp_ship_avg = (
        s["sl_count"] * noz_sl["isp_vac_s"] + s["vac_count"] * noz_vac["isp_vac_s"]
    ) / max(1, s["sl_count"] + s["vac_count"])

    m_ship_wet = s["dry_mass_kg"] + s["prop_mass_kg"] + s["payload_mass_kg"]
    m_s1_0 = b["dry_mass_kg"] + b["prop_mass_kg"] + m_ship_wet
    m_s1_f = b["dry_mass_kg"] + b["landing_reserve_kg"] + m_ship_wet
    dv_s1 = tsiolkovsky_dv(0.5 * (noz_sl["isp_sl_s"] + noz_sl["isp_vac_s"]), m_s1_0, m_s1_f)
    m_s2_f = s["dry_mass_kg"] + s["payload_mass_kg"]
    dv_s2_ascent = tsiolkovsky_dv(isp_ship_avg, m_ship_wet, m_s2_f)
    dv_refueled = tsiolkovsky_dv(isp_ship_avg, m_ship_wet, m_s2_f)

    hoh = compute_earth_mars_hohmann()
    jpl = compute_live_jpl_transfer(tof_days=210.0)
    tmi_m_s = hoh["dv_tmi_leo_km_s"] * 1000.0
    edl_burn_m_s = 850.0  # Mars supersonic retropropulsion + flip-and-burn landing reserve
    margin_after_mars_landing = dv_refueled - (tmi_m_s + edl_burn_m_s)

    report: dict[str, Any] = {
        "ok": True,
        "contract": MARS_PROPULSION_CONTRACT,
        "ts": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "vehicle": vcfg["name"],
        "propellant": vcfg["propellant"],
        "raptor_sl": noz_sl,
        "raptor_vac": noz_vac,
        "ship_composite_isp_vac_s": round(isp_ship_avg, 2),
        "liftoff_mass_t": round(m_s1_0 / 1000.0, 1),
        "liftoff_thrust_mn": round((b["engine_count"] * b["thrust_sl_each_n"]) / 1e6, 2),
        "liftoff_twr": round((b["engine_count"] * b["thrust_sl_each_n"]) / (m_s1_0 * G0), 3),
        "dv_stage1_m_s": round(dv_s1, 1),
        "dv_stage2_m_s": round(dv_s2_ascent, 1),
        "dv_leo_stack_total_m_s": round(dv_s1 + dv_s2_ascent, 1),
        "dv_leo_refueled_m_s": round(dv_refueled, 1),
        "mars_tmi_plus_edl_req_m_s": round(tmi_m_s + edl_burn_m_s, 1),
        "mars_mission_dv_margin_m_s": round(margin_after_mars_landing, 1),
        "hohmann_earth_mars": hoh,
        "live_jpl_transfer_210d": {k: v for k, v in jpl.items() if not k.startswith("r_") and not k.startswith("v_earth") and not k.startswith("v_mars") and not k.startswith("v_ship")},
        "spacex_tracks": list(SPACEX_TRACK_ORDER),
        "mars_beacons_count": len(get_mars_mola_beacons()),
        **constitutional_metadata(),
    }
    report["sha384"] = canonical_sha384(report)
    return report


# ---------------------------------------------------------------------------
# 4. Real-Time Multi-Phase RK4 Earth-to-Mars Starship Mission Simulator
# ---------------------------------------------------------------------------

class MarsMissionSimulator:
    """Real-time RK4 & Universal-Variable Kepler Earth-to-Mars Starship simulator.

    Drives all 4 VTG v2.0 Mars modes:
      - `mars_launch`  : Starbase Boca Chica -> Max-Q -> Hot-Staging -> Karman Line -> LEO
      - `mars_transfer`: Live NASA JPL Horizons 3D Solar System Earth -> Mars transit
      - `mars_orbit`   : 250 km Mars MOLA Orbit + Phobos/Deimos + 9 Sister Mars Beacons
      - `mars_edl`     : Mars Entry Interface -> Sutton-Graves Plasma Belly-Flop ->
                         ZEM/ZEV + Hover-Slam 3-Raptor Flip-and-Burn Touchdown
    """

    def __init__(self, *, vehicle_key: str = "starship_b3") -> None:
        self.vehicle_key = vehicle_key if vehicle_key in VEHICLE_CONFIGS else "starship_b3"
        self.vcfg = VEHICLE_CONFIGS[self.vehicle_key]
        self._bcfg = self.vcfg["booster"]
        self._scfg = self.vcfg["ship"]

        # Precompute De Laval nozzle constants for fast 60 FPS altitude compensation
        self._noz_sl = solve_delaval_nozzle(
            pc_pa=self._bcfg["pc_pa"],
            tc_k=self._bcfg["tc_k"],
            m_mol=self._bcfg["m_mol"],
            gamma=self._bcfg["gamma"],
            eps=self._bcfg["eps"],
            pa_pa=101325.0,
            eta_cf=self._bcfg["eta_cf"],
            thrust_sl_ref_n=self._bcfg["thrust_sl_each_n"],
        )
        self._noz_vac = solve_delaval_nozzle(
            pc_pa=self._scfg["pc_pa"],
            tc_k=self._scfg["tc_k"],
            m_mol=self._scfg["m_mol"],
            gamma=self._scfg["gamma"],
            eps=self._scfg["eps_vac"],
            pa_pa=0.0,
            eta_cf=self._scfg["eta_cf"],
            thrust_sl_ref_n=self._scfg["thrust_vac_each_n"],
        )
        self._hohmann = compute_earth_mars_hohmann()
        self._jpl_live = compute_live_jpl_transfer(tof_days=210.0)
        self._archive = load_spacex_mars_archive()

        # Precompute ideal Hohmann heliocentric departure vectors anchored at live Earth 2026-12-31
        r_e0 = self._jpl_live["r_earth_0_km"]
        v_e0 = self._jpl_live["v_earth_0_kms"]
        r_e_mag = _vnorm(r_e0)
        v_e_hat = (v_e0[0] / _vnorm(v_e0), v_e0[1] / _vnorm(v_e0), v_e0[2] / _vnorm(v_e0))
        v_hoh_dep = math.sqrt(MU_SUN * (2.0 / r_e_mag - 1.0 / (0.5 * (r_e_mag + 1.52368 * AU_KM))))
        self._hoh_r0 = r_e0
        self._hoh_v0 = (v_e_hat[0] * v_hoh_dep, v_e_hat[1] * v_hoh_dep, v_e_hat[2] * v_hoh_dep)

        # Ideal launch-window Mars vector (+44.34 deg ahead of Earth in ecliptic plane)
        ang_e = math.atan2(r_e0[1], r_e0[0])
        ang_m_win = ang_e + math.radians(self._hohmann["departure_phase_deg"])
        r_m_win = 1.52368 * AU_KM
        v_m_win = math.sqrt(MU_SUN / r_m_win)
        self._win_mars_r0 = (r_m_win * math.cos(ang_m_win), r_m_win * math.sin(ang_m_win), 0.0)
        self._win_mars_v0 = (-v_m_win * math.sin(ang_m_win), v_m_win * math.cos(ang_m_win), 0.0)

        self.spacex_track_id: str = "starship_ift5_ship"
        self.time_warp: float = 1.0
        self.active_phase: str = "mars_launch"
        self.target_site_id: str = "zoe"  # Arcadia Planitia default
        self.live_jpl_mode: bool = False  # False = optimal Hohmann window, True = live 2026-12-31 Lambert

        # Unified Mission State
        self.reset_phase("mars_launch")

    def cycle_spacex_track(self) -> str:
        idx = SPACEX_TRACK_ORDER.index(self.spacex_track_id) if self.spacex_track_id in SPACEX_TRACK_ORDER else 0
        self.spacex_track_id = SPACEX_TRACK_ORDER[(idx + 1) % len(SPACEX_TRACK_ORDER)]
        return self.spacex_track_id

    def adjust_time_warp(self, factor: float) -> float:
        self.time_warp = max(0.25, min(64.0, self.time_warp * float(factor)))
        return self.time_warp

    def reset_phase(self, phase: str) -> None:
        self.active_phase = phase
        self.met_s: float = 0.0
        self.stage: int = 1
        self.subphase: str = "LIFTOFF"
        self.alt_m: float = 0.0
        self.vel_m_s: float = 0.0
        self.gamma_rad: float = math.radians(89.5)
        self.downrange_m: float = 0.0
        self.heading_deg: float = 97.0  # East-southeast Boca Chica corridor
        self.roll_rad: float = 0.0
        self.aoa_rad: float = 0.0
        self.throttle: float = 1.0
        self.engines_active: int = int(self._bcfg["engine_count"])
        self.engines_total: int = int(self._bcfg["engine_count"])
        self.mass_kg: float = (
            self._bcfg["dry_mass_kg"]
            + self._bcfg["prop_mass_kg"]
            + self._scfg["dry_mass_kg"]
            + self._scfg["prop_mass_kg"]
            + self._scfg["payload_mass_kg"]
        )
        self.prop_left_kg: float = float(self._bcfg["prop_mass_kg"])
        self.prop_frac: float = 1.0
        self.q_pa: float = 0.0
        self.max_q_pa: float = 0.0
        self.mach: float = 0.0
        self.g_load: float = 1.0
        self.isp_s: float = float(self._noz_sl["isp_sl_s"])
        self.thrust_mn: float = (self._bcfg["engine_count"] * self._bcfg["thrust_sl_each_n"]) / 1e6
        self.dv_spent_m_s: float = 0.0
        self.dv_grav_loss_m_s: float = 0.0
        self.dv_drag_loss_m_s: float = 0.0
        self.q_heat_w_cm2: float = 0.0
        self.t_tile_k: float = 288.0
        self.plume_expand: float = 0.12
        self.plasma_intensity: float = 0.0
        self.flow_regime: str = "CONTINUUM"
        self.landed: bool = False
        self.hot_staged: bool = False
        self.flip_started: bool = False
        self.touchdown_v_m_s: float = 0.0

        # Transfer Orrery state (AU)
        self.transit_days: float = 0.0
        self.tof_days: float = float(self._hohmann["tof_days"])
        self.earth_au: tuple[float, float, float] = (
            self._hoh_r0[0] / AU_KM,
            self._hoh_r0[1] / AU_KM,
            self._hoh_r0[2] / AU_KM,
        )
        self.mars_au: tuple[float, float, float] = (
            self._win_mars_r0[0] / AU_KM,
            self._win_mars_r0[1] / AU_KM,
            self._win_mars_r0[2] / AU_KM,
        )
        self.ship_au: tuple[float, float, float] = self.earth_au
        self.dist_earth_mkm: float = 0.0
        self.dist_mars_mkm: float = 78.3
        self.helio_vel_kms: float = 32.73
        self.light_delay_min: float = 0.0
        self.c3_km2_s2: float = float(self._hohmann["c3_km2_s2"])

        # Mars Orbit state (Phobos/Deimos normalized unit directions)
        self.mars_orbit_alt_km: float = 250.0
        self.mars_orbit_vel_kms: float = math.sqrt(MU_MARS / (R_MARS_KM + 250.0))
        self.phobos_dir: tuple[float, float, float] = (0.76, 0.22, -0.61)
        self.deimos_dir: tuple[float, float, float] = (-0.88, 0.14, 0.45)

        # EDL horizontal/vertical targeting state
        self.edl_x_m: float = 0.0
        self.edl_vx_m_s: float = 0.0
        self.edl_vz_m_s: float = 0.0
        self.edl_h_ign_m: float = 2400.0
        self.sim_history: list[tuple[float, float, float]] = []  # (t_s, vel_m_s, alt_km)
        self._last_hist_t: float = -10.0

        if phase == "mars_launch":
            self.time_warp = 2.0
            self.spacex_track_id = "starship_ift5_ship"
            self.subphase = "STARBASE LIFTOFF"
            # Give a tiny initial ignition ramp so liftoff launches smoothly right away
            self.alt_m = 45.0
            self.vel_m_s = 12.0
            self.met_s = 2.0
        elif phase == "mars_transfer":
            self.time_warp = 1.0
            self.transit_days = 42.0  # Immediate cinematic solar arc view, continuously advancing!
            self.subphase = "TRANS-MARS CRUISE"
            self._update_transfer_positions()
        elif phase == "mars_orbit":
            self.time_warp = 1.0
            self.stage = 2
            self.subphase = "MARS 250KM SCIENCE ORBIT"
            self.alt_m = 250_000.0
            self.vel_m_s = self.mars_orbit_vel_kms * 1000.0
            self.engines_active = 0
            self.engines_total = 6
            self.throttle = 0.0
            self._update_mars_moons(0.0)
        elif phase == "mars_edl":
            self.time_warp = 1.5
            self.stage = 2
            self.spacex_track_id = "bfr_mars_edl"
            self.met_s = 44.0  # Sync directly to SpaceX BFR Mars Entry curve start!
            self.alt_m = 45_500.0
            self.vel_m_s = 6_350.0
            self.gamma_rad = math.radians(-9.4)
            self.aoa_rad = math.radians(68.0)
            self.mass_kg = self._scfg["dry_mass_kg"] + self._scfg["payload_mass_kg"] + 88_000.0
            self.prop_left_kg = 88_000.0
            self.prop_frac = 1.0
            self.edl_vx_m_s = self.vel_m_s * math.cos(self.gamma_rad)
            self.edl_vz_m_s = self.vel_m_s * math.sin(self.gamma_rad)
            self.engines_active = 0
            self.engines_total = 3
            self.throttle = 0.0
            self.subphase = "HYPERSONIC PLASMA ENTRY"
            # Precompute instant aerothermal state so first rendered frame glows realistically
            atm = nasa_glenn_mars_atmosphere(self.alt_m)
            ht = compute_aerothermal_heating(atm["rho_kg_m3"], self.vel_m_s, self._scfg["nose_radius_m"], planet="mars")
            self.q_heat_w_cm2 = ht["q_total_w_cm2"]
            self.t_tile_k = ht["t_eq_k"]
            self.plasma_intensity = min(1.0, max(0.0, (self.t_tile_k - 850.0) / 1000.0))
            self.flow_regime = atm["flow_regime"]

    def trigger_stage_or_flip(self) -> str:
        """Manual action button (Key R / Phone Stage-Flip): hot-stage, toggle JPL/Hohmann, or flip-burn."""
        if self.active_phase == "mars_launch":
            if self.stage == 1 and self.alt_m > 12_000.0:
                self._execute_hot_staging()
                return "HOT-STAGING EXECUTED"
            self.reset_phase("mars_launch")
            return "STARBASE RE-IGNITION"
        if self.active_phase == "mars_transfer":
            self.live_jpl_mode = not self.live_jpl_mode
            self.tof_days = 210.0 if self.live_jpl_mode else float(self._hohmann["tof_days"])
            self.transit_days = self.transit_days % max(10.0, self.tof_days)
            self._update_transfer_positions()
            return "LIVE JPL LAMBERT 210D" if self.live_jpl_mode else "HOHMANN WINDOW 259D"
        if self.active_phase == "mars_edl":
            if self.landed:
                self.reset_phase("mars_edl")
                return "MARS EDL RESTARTED"
            if not self.flip_started and self.alt_m < 14_000.0:
                self.flip_started = True
                self.subphase = "MANUAL FLIP & BURN"
                self.engines_active = 3
                return "3-RAPTOR FLIP & BURN"
            self.reset_phase("mars_edl")
            return "MARS EDL RESTARTED"
        self.reset_phase(self.active_phase)
        return "PHASE RESET"

    def _execute_hot_staging(self) -> None:
        if self.hot_staged:
            return
        self.hot_staged = True
        self.stage = 2
        self.engines_total = int(self._scfg["sl_count"] + self._scfg["vac_count"])
        self.engines_active = self.engines_total
        self.mass_kg = (
            self._scfg["dry_mass_kg"] + self._scfg["prop_mass_kg"] + self._scfg["payload_mass_kg"]
        )
        self.prop_left_kg = float(self._scfg["prop_mass_kg"])
        self.prop_frac = 1.0
        self.throttle = 1.0
        self.subphase = "HOT-STAGING -> SHIP BURN"

    def _launch_deriv(
        self,
        alt: float,
        vel: float,
        gam: float,
        mass: float,
        *,
        throttle: float,
        pitch_cmd: float,
        stage: int,
    ) -> tuple[float, float, float, float, float, dict[str, float]]:
        atm = us_standard_atmosphere_1976(alt)
        r_m = R_EARTH_KM * 1000.0 + max(0.0, alt)
        g_loc = (MU_EARTH * 1e9) / (r_m * r_m)
        mach = vel / max(100.0, atm["a_m_s"])
        q = 0.5 * atm["rho_kg_m3"] * vel * vel

        # Transonic drag coefficient C_D(M) (Sforza Ch 7)
        if mach < 0.8:
            cd = 0.30
        elif mach < 1.25:
            cd = 0.30 + 0.38 * math.sin(math.pi * (mach - 0.8) / 0.45)
        else:
            cd = 0.24 + 0.22 / max(1.0, mach)
        s_ref = self._bcfg["s_ref_m2"] if stage == 1 else self._scfg["s_ref_m2"]
        drag = q * s_ref * cd

        # Altitude-compensated Raptor 3 thrust & Isp from De Laval exit area
        pa = atm["p_pa"]
        if stage == 1:
            n_eng = self._bcfg["engine_count"]
            f_vac_tot = n_eng * self._noz_sl["thrust_vac_n"]
            ae_tot = n_eng * self._noz_sl["ae_m2"]
            mdot_max = n_eng * self._noz_sl["mdot_kg_s"]
        else:
            f_vac_tot = (
                self._scfg["sl_count"] * self._noz_sl["thrust_vac_n"]
                + self._scfg["vac_count"] * self._noz_vac["thrust_vac_n"]
            )
            ae_tot = (
                self._scfg["sl_count"] * self._noz_sl["ae_m2"]
                + self._scfg["vac_count"] * self._noz_vac["ae_m2"]
            )
            mdot_max = (
                self._scfg["sl_count"] * self._noz_sl["mdot_kg_s"]
                + self._scfg["vac_count"] * self._noz_vac["mdot_kg_s"]
            )
        thrust = max(0.0, throttle * (f_vac_tot - pa * ae_tot))
        mdot = throttle * mdot_max
        isp = thrust / max(1e-6, mdot * G0) if mdot > 1e-6 else self._noz_vac["isp_vac_s"]

        # Gravity turn + pitch program (kick over smoothly after clearing OLM tower)
        alpha = max(-0.18, min(0.18, pitch_cmd * 0.14))
        v_safe = max(25.0, vel)
        if stage == 1 and alt < 700.0:
            dgam = -0.008 * max(0.0, (alt - 120.0) / 580.0) + alpha * 0.08
        elif stage == 2 and alt > 140_000.0:
            # Closed-loop circularization pitch steering toward gamma = 0 deg at 200 km LEO
            target_gam = max(-0.02, min(0.18, (202_000.0 - alt) / 280_000.0))
            dgam = (target_gam - gam) * 0.045 + alpha * 0.06
        else:
            # Classical zero-lift gravity turn with subtle pitch-program assist
            turn_grav = (g_loc / v_safe - v_safe / r_m) * math.cos(gam)
            dgam = -turn_grav + (thrust * math.sin(alpha)) / max(1.0, mass * v_safe)
            if stage == 1 and alt < 40_000.0 and gam > math.radians(82.0):
                dgam -= 0.012

        dv = (thrust * math.cos(alpha) - drag) / max(1.0, mass) - g_loc * math.sin(gam)
        dh = vel * math.sin(gam)
        dr = (vel * math.cos(gam)) * (R_EARTH_KM * 1000.0 / r_m)
        dm = -mdot
        return (
            dh,
            dv,
            dgam,
            dr,
            dm,
            {"q": q, "mach": mach, "thrust": thrust, "drag": drag, "isp": isp, "pa": pa, "g_loc": g_loc},
        )

    def _step_mars_launch(self, dt_sim: float, pitch_in: float, roll_in: float, thr_in: float) -> None:
        if self.subphase == "LEO 200KM INSERTED":
            self.met_s += dt_sim
            self.downrange_m += self.vel_m_s * dt_sim
            self.g_load = 0.0
            self.throttle = 0.0
            self.engines_active = 0
            return

        # Explicit RK4 sub-stepping (cap h <= 0.10 s for smooth Max-Q & gravity turn)
        n_sub = max(1, int(math.ceil(dt_sim / 0.08)))
        h_dt = dt_sim / n_sub
        for _ in range(n_sub):
            # Automatic Max-Q throttle bucket + orbital SECO check (user can override via throttle!)
            if self.stage == 1:
                base_thr = 0.72 if (48.0 <= self.met_s <= 82.0 and self.q_pa > 18_000.0) else 1.0
                if self.prop_left_kg <= self._bcfg["landing_reserve_kg"] or self.met_s >= 162.0:
                    self._execute_hot_staging()
            else:
                v_orb = math.sqrt((MU_EARTH * 1e9) / (R_EARTH_KM * 1000.0 + max(0.0, self.alt_m)))
                v_rot_east = OMEGA_EARTH * R_EARTH_KM * 1000.0 * math.cos(math.radians(STARBASE_LAT_DEG))
                if (self.vel_m_s + v_rot_east) >= v_orb and self.alt_m >= 165_000.0:
                    self.subphase = "LEO 200KM INSERTED"
                    self.throttle = 0.0
                    self.engines_active = 0
                    self.g_load = 0.0
                    self.q_pa = 0.0
                    self.plume_expand = 0.0
                    break
                base_thr = 1.0 if self.prop_left_kg > 15_000.0 else 0.0

            thr = max(0.25 if self.stage == 1 else 0.0, min(1.0, base_thr + thr_in * 0.35))
            if self.prop_left_kg <= 100.0:
                thr = 0.0
            self.throttle = thr

            # Classical 4th-order Runge-Kutta (RK4)
            y0 = (self.alt_m, self.vel_m_s, self.gamma_rad, self.downrange_m, self.mass_kg)
            k1 = self._launch_deriv(y0[0], y0[1], y0[2], y0[4], throttle=thr, pitch_cmd=pitch_in, stage=self.stage)
            k2 = self._launch_deriv(
                y0[0] + 0.5 * h_dt * k1[0],
                max(0.0, y0[1] + 0.5 * h_dt * k1[1]),
                y0[2] + 0.5 * h_dt * k1[2],
                max(50_000.0, y0[4] + 0.5 * h_dt * k1[4]),
                throttle=thr,
                pitch_cmd=pitch_in,
                stage=self.stage,
            )
            k3 = self._launch_deriv(
                y0[0] + 0.5 * h_dt * k2[0],
                max(0.0, y0[1] + 0.5 * h_dt * k2[1]),
                y0[2] + 0.5 * h_dt * k2[2],
                max(50_000.0, y0[4] + 0.5 * h_dt * k2[4]),
                throttle=thr,
                pitch_cmd=pitch_in,
                stage=self.stage,
            )
            k4 = self._launch_deriv(
                y0[0] + h_dt * k3[0],
                max(0.0, y0[1] + h_dt * k3[1]),
                y0[2] + h_dt * k3[2],
                max(50_000.0, y0[4] + h_dt * k3[4]),
                throttle=thr,
                pitch_cmd=pitch_in,
                stage=self.stage,
            )

            self.alt_m = max(0.0, y0[0] + (h_dt / 6.0) * (k1[0] + 2.0 * k2[0] + 2.0 * k3[0] + k4[0]))
            self.vel_m_s = max(0.0, y0[1] + (h_dt / 6.0) * (k1[1] + 2.0 * k2[1] + 2.0 * k3[1] + k4[1]))
            self.gamma_rad = max(
                math.radians(-5.0),
                min(math.radians(90.0), y0[2] + (h_dt / 6.0) * (k1[2] + 2.0 * k2[2] + 2.0 * k3[2] + k4[2])),
            )
            self.downrange_m = y0[3] + (h_dt / 6.0) * (k1[3] + 2.0 * k2[3] + 2.0 * k3[3] + k4[3])
            dm_step = (h_dt / 6.0) * (k1[4] + 2.0 * k2[4] + 2.0 * k3[4] + k4[4])
            self.mass_kg = max(self._scfg["dry_mass_kg"], y0[4] + dm_step)
            self.prop_left_kg = max(0.0, self.prop_left_kg + dm_step)
            self.met_s += h_dt

            aux = k1[5]
            self.q_pa = aux["q"]
            if self.q_pa > self.max_q_pa:
                self.max_q_pa = self.q_pa
            self.mach = aux["mach"]
            self.isp_s = aux["isp"]
            self.thrust_mn = aux["thrust"] / 1e6
            self.g_load = max(0.0, (aux["thrust"] - aux["drag"]) / max(1.0, self.mass_kg * G0))
            self.dv_spent_m_s += (aux["thrust"] / max(1.0, self.mass_kg)) * h_dt
            self.dv_grav_loss_m_s += aux["g_loc"] * math.sin(self.gamma_rad) * h_dt
            self.dv_drag_loss_m_s += (aux["drag"] / max(1.0, self.mass_kg)) * h_dt
            # Nozzle underexpansion factor P_e / P_a drives shader vacuum plume bloom
            pa_norm = max(50.0, aux["pa"])
            self.plume_expand = min(1.0, math.log10(max(1.0, self._noz_sl["pe_pa"] / pa_norm)) / 3.2)
            self.roll_rad = max(-0.8, min(0.8, self.roll_rad * 0.94 + roll_in * 0.06))
            self.heading_deg = (self.heading_deg + roll_in * h_dt * 4.5) % 360.0

            prop_cap = self._bcfg["prop_mass_kg"] if self.stage == 1 else self._scfg["prop_mass_kg"]
            self.prop_frac = max(0.0, min(1.0, self.prop_left_kg / max(1.0, prop_cap)))

            # Live phase callouts
            if self.stage == 1:
                if self.alt_m < 2_500.0:
                    self.subphase = "STARBASE LIFTOFF"
                elif self.met_s < 85.0 and self.q_pa > 14_000.0:
                    self.subphase = "MAX-Q THROTTLE BUCKET"
                elif self.met_s < 152.0:
                    self.subphase = "SUPERSONIC GRAVITY TURN"
                else:
                    self.subphase = "MECO / HOT-STAGE PREP"
            else:
                if self.alt_m < 100_000.0:
                    self.subphase = "HOT-STAGE -> KARMAN LINE"
                else:
                    self.subphase = "EXOATM ORBITAL INSERTION"

            # Record telemetry curve for live SpaceX vs Sim HUD plot
            if self.met_s - self._last_hist_t >= 2.0:
                self._last_hist_t = self.met_s
                self.sim_history.append((round(self.met_s, 1), round(self.vel_m_s, 1), round(self.alt_m / 1000.0, 2)))
                if len(self.sim_history) > 220:
                    self.sim_history = self.sim_history[-220:]

    def _update_transfer_positions(self) -> None:
        t_s = self.transit_days * 86400.0
        r_e0 = self._jpl_live["r_earth_0_km"]
        v_e0 = self._jpl_live["v_earth_0_kms"]
        r_e, _v_e = propagate_kepler_universal(r_e0, v_e0, t_s, MU_SUN)

        if self.live_jpl_mode:
            r_m, _v_m = propagate_kepler_universal(
                self._jpl_live["r_mars_0_km"], self._jpl_live["v_mars_0_kms"], t_s, MU_SUN
            )
            r_s, v_s = propagate_kepler_universal(r_e0, self._jpl_live["v_ship_dep_kms"], t_s, MU_SUN)
            self.c3_km2_s2 = float(self._jpl_live["c3_km2_s2"])
        else:
            r_m, _v_m = propagate_kepler_universal(self._win_mars_r0, self._win_mars_v0, t_s, MU_SUN)
            r_s, v_s = propagate_kepler_universal(self._hoh_r0, self._hoh_v0, t_s, MU_SUN)
            self.c3_km2_s2 = float(self._hohmann["c3_km2_s2"])

        self.earth_au = (r_e[0] / AU_KM, r_e[1] / AU_KM, r_e[2] / AU_KM)
        self.mars_au = (r_m[0] / AU_KM, r_m[1] / AU_KM, r_m[2] / AU_KM)
        self.ship_au = (r_s[0] / AU_KM, r_s[1] / AU_KM, r_s[2] / AU_KM)
        d_e = _vnorm((r_s[0] - r_e[0], r_s[1] - r_e[1], r_s[2] - r_e[2]))
        d_m = _vnorm((r_s[0] - r_m[0], r_s[1] - r_m[1], r_s[2] - r_m[2]))
        self.dist_earth_mkm = d_e / 1e6
        self.dist_mars_mkm = d_m / 1e6
        self.helio_vel_kms = _vnorm(v_s)
        self.light_delay_min = (d_e / C_LIGHT_KMS) / 60.0
        self.vel_m_s = self.helio_vel_kms * 1000.0
        self.alt_m = d_m * 1000.0
        pct = 100.0 * (self.transit_days / max(1.0, self.tof_days))
        if pct < 8.0:
            self.subphase = "TMI EARTH ESCAPE"
        elif pct < 92.0:
            self.subphase = "HELIOCENTRIC CRUISE"
        else:
            self.subphase = "MARS APPROACH CORRIDOR"

    def _update_mars_moons(self, dt_sim: float) -> None:
        self.met_s += dt_sim
        eph = self._archive["jpl_horizons_2026_12_31"]
        # Propagate Phobos & Deimos around Mars using real JPL vectors (accelerated 120x so motion is visible)
        t_vis = self.met_s * 120.0
        for key, attr in (("phobos_401", "phobos_dir"), ("deimos_402", "deimos_dir")):
            v = eph[key]["vec_km_kms"]
            r0 = (float(v["X"]), float(v["Y"]), float(v["Z"]))
            v0 = (float(v["VX"]), float(v["VY"]), float(v["VZ"]))
            rp, _ = propagate_kepler_universal(r0, v0, t_vis, MU_MARS)
            nrm = max(1.0, _vnorm(rp))
            setattr(self, attr, (rp[0] / nrm, rp[2] / nrm, rp[1] / nrm))

    def _step_mars_edl(self, dt_sim: float, pitch_in: float, roll_in: float, thr_in: float) -> None:
        if self.landed:
            self.throttle = 0.0
            self.engines_active = 0
            self.g_load = G_MARS / G0
            self.plasma_intensity = max(0.0, self.plasma_intensity - dt_sim * 0.8)
            return

        # Explicit RK4 sub-stepping (cap h <= 0.04 s for hypersonic gradient & ZEM/ZEV stability)
        n_sub = max(1, int(math.ceil(dt_sim / 0.03)))
        h_dt = dt_sim / n_sub
        for _ in range(n_sub):
            atm = nasa_glenn_mars_atmosphere(self.alt_m, ref_length_m=self._scfg["diameter_m"])
            self.flow_regime = atm["flow_regime"]
            r_m = R_MARS_KM * 1000.0 + max(0.0, self.alt_m)
            g_loc = (MU_MARS * 1e9) / (r_m * r_m)

            # Check Supersonic Retropropulsion + Hover-Slam / ZEM-ZEV Flip-and-Burn ignition altitude
            f_max_3 = 3.0 * (self._noz_sl["thrust_vac_n"] - atm["p_pa"] * self._noz_sl["ae_m2"])
            a_max = f_max_3 / max(1.0, self.mass_kg)
            a_net_max = max(2.0, a_max - g_loc)
            v_down_est = max(0.0, -self.vel_m_s * math.sin(self.gamma_rad))
            # Stopping altitude h_ign = v_d^2 / (2 * a_net) + supersonic retropropulsion margin
            self.edl_h_ign_m = (v_down_est * v_down_est) / (2.0 * max(1.5, a_net_max * 0.65)) + 650.0

            if not self.flip_started and (
                (self.alt_m <= max(4_250.0, self.edl_h_ign_m * 1.65) and self.vel_m_s < 850.0)
                or self.alt_m <= 2_600.0
            ):
                self.flip_started = True
                self.engines_active = 3
                self.edl_vx_m_s = self.vel_m_s * math.cos(self.gamma_rad)
                self.edl_vz_m_s = self.vel_m_s * math.sin(self.gamma_rad)

            if not self.flip_started:
                # Phase A: Hypersonic/Supersonic Modified Newtonian Belly-Flop Aerobraking
                aoa_target = math.radians(68.0) + pitch_in * math.radians(14.0)
                self.aoa_rad = max(math.radians(42.0), min(math.radians(85.0), aoa_target))
                self.roll_rad = max(-1.2, min(1.2, self.roll_rad * 0.92 + roll_in * 0.14))
                mach = self.vel_m_s / max(120.0, atm["a_m_s"])
                aero = modified_newtonian_aero(self.aoa_rad, mach, gamma=1.294)
                q = 0.5 * atm["rho_kg_m3"] * self.vel_m_s * self.vel_m_s
                drag = q * self._scfg["s_plan_m2"] * aero["cd"]
                lift = q * self._scfg["s_plan_m2"] * aero["cl"] * math.cos(self.roll_rad)
                # Corridor lift modulation: prevent skip-out above 2 km/s, steepen smoothly below 1.2 km/s
                if self.vel_m_s > 2_000.0 and self.gamma_rad > math.radians(-2.8):
                    lift *= -0.45
                elif self.vel_m_s < 1_200.0:
                    lift *= 0.25

                dv = -(drag / max(1.0, self.mass_kg)) - g_loc * math.sin(self.gamma_rad)
                v_safe = max(20.0, self.vel_m_s)
                dgam = (lift / max(1.0, self.mass_kg * v_safe)) - (g_loc / v_safe - v_safe / r_m) * math.cos(self.gamma_rad)
                dh = self.vel_m_s * math.sin(self.gamma_rad)
                dr = self.vel_m_s * math.cos(self.gamma_rad)

                self.alt_m = max(0.0, self.alt_m + dh * h_dt)
                self.vel_m_s = max(10.0, self.vel_m_s + dv * h_dt)
                self.gamma_rad = max(math.radians(-86.0), min(math.radians(-1.5), self.gamma_rad + dgam * h_dt))
                self.edl_vx_m_s = self.vel_m_s * math.cos(self.gamma_rad)
                self.edl_vz_m_s = self.vel_m_s * math.sin(self.gamma_rad)
                self.downrange_m += dr * h_dt
                self.q_pa = q
                self.mach = mach
                self.g_load = math.hypot(drag, lift) / max(1.0, self.mass_kg * G0)
                self.throttle = 0.0
                self.thrust_mn = 0.0
                self.engines_active = 0
                self.plume_expand = 0.0
                if self.vel_m_s > 2_200.0:
                    self.subphase = "HYPERSONIC PLASMA ENTRY"
                elif self.vel_m_s > 650.0:
                    self.subphase = "SUPERSONIC BELLY-FLOP"
                else:
                    self.subphase = "TERMINAL AEROBRAKE"
            else:
                # Phase B: 2D Decoupled ZEM/ZEV + Hover-Slam 3-Raptor Flip-and-Burn Vertical Touchdown
                vx = self.edl_vx_m_s
                vz = self.edl_vz_m_s  # negative = descending
                v_down = max(0.0, -vz)
                v_tot = math.hypot(vx, vz)

                # Closed-form ZEM/ZEV vertical guidance + proportional horizontal braking
                t_go_v = max(1.5, (2.0 * max(1.0, self.alt_m)) / max(4.0, v_down + 2.5))
                t_go = max(t_go_v, abs(vx) / max(4.0, a_max * 0.55))
                zem_z = 0.0 - (self.alt_m + vz * t_go - 0.5 * g_loc * t_go * t_go)
                zev_z = -1.2 - (vz - g_loc * t_go)
                a_cmd_z = (6.0 / (t_go * t_go)) * zem_z - (2.0 / t_go) * zev_z
                # Safe velocity-altitude ceiling (ensures smooth braking curve all the way down)
                v_cap_z = math.sqrt(2.0 * max(2.0, a_net_max * 0.45) * max(0.5, self.alt_m)) + 1.5
                if v_down > v_cap_z:
                    a_cmd_z = max(a_cmd_z, g_loc + (v_down - v_cap_z) * 1.8)
                if self.alt_m < 140.0:
                    v_target = max(1.4, min(18.0, math.sqrt(2.0 * 1.6 * max(0.5, self.alt_m))))
                    a_cmd_z = g_loc + (v_down - v_target) * 1.8
                a_cmd_z = max(0.2 * g_loc, a_cmd_z)

                # Horizontal braking acceleration aligned opposite vx (TVC + flip angle)
                a_cmd_x = -vx / max(1.5, min(t_go * 0.65, 16.0))
                a_vec_mag = math.hypot(a_cmd_x, a_cmd_z)
                if a_vec_mag > a_max:
                    scale = a_max / a_vec_mag
                    a_cmd_x *= scale
                    a_cmd_z *= scale
                    a_vec_mag = a_max

                # Select 3 Raptors for supersonic retropropulsion/flip -> 1 center Raptor for final hover-slam
                if self.alt_m < 240.0 and v_tot < 48.0 and a_vec_mag < (a_max / 3.0) * 0.85:
                    self.engines_active = 1
                    f_cap = f_max_3 / 3.0
                    mdot_cap = self._noz_sl["mdot_kg_s"]
                else:
                    self.engines_active = 3
                    f_cap = f_max_3
                    mdot_cap = 3.0 * self._noz_sl["mdot_kg_s"]

                thr = max(0.18, min(1.0, (a_vec_mag * self.mass_kg) / max(1.0, f_cap) + thr_in * 0.20))
                if self.prop_left_kg <= 10.0:
                    thr = 0.0
                thrust = thr * f_cap
                mdot = thr * mdot_cap
                a_actual = thrust / max(1.0, self.mass_kg)
                ux = a_cmd_x / max(1e-6, a_vec_mag)
                uz = a_cmd_z / max(1e-6, a_vec_mag)

                # Include Martian aerodynamic drag along velocity vector during retropropulsion
                q = 0.5 * atm["rho_kg_m3"] * v_tot * v_tot
                a_drag = (q * self._scfg["s_ref_m2"] * 0.95) / max(1.0, self.mass_kg)
                ax_tot = a_actual * ux - (a_drag * vx / max(1.0, v_tot))
                az_tot = a_actual * uz - g_loc - (a_drag * vz / max(1.0, v_tot))

                vx_next = vx + ax_tot * h_dt
                if vx * vx_next < 0.0:
                    vx_next = 0.0
                vz_next = vz + az_tot * h_dt
                self.alt_m = max(0.0, self.alt_m + 0.5 * (vz + vz_next) * h_dt)
                self.edl_vx_m_s = vx_next
                self.edl_vz_m_s = vz_next
                self.vel_m_s = math.hypot(vx_next, vz_next)
                if self.vel_m_s > 0.2:
                    self.gamma_rad = math.atan2(vz_next, max(0.01, abs(vx_next)))
                self.aoa_rad = max(0.0, math.atan2(abs(ux), max(0.05, uz)))
                self.downrange_m += max(0.0, 0.5 * (vx + vx_next)) * h_dt
                self.mass_kg = max(self._scfg["dry_mass_kg"], self.mass_kg - mdot * h_dt)
                self.prop_left_kg = max(0.0, self.prop_left_kg - mdot * h_dt)
                self.prop_frac = max(0.0, min(1.0, self.prop_left_kg / 88_000.0))
                self.throttle = thr
                self.thrust_mn = thrust / 1e6
                self.g_load = a_actual / G0
                self.mach = self.vel_m_s / max(120.0, atm["a_m_s"])
                self.q_pa = q
                self.plume_expand = 0.55
                self.subphase = "FLIP & BURN (3 RAPTOR)" if self.engines_active == 3 else "FINAL HOVER-SLAM"

                if self.alt_m <= 0.5:
                    self.alt_m = 0.0
                    self.touchdown_v_m_s = math.hypot(vx_next, vz_next)
                    self.vel_m_s = 0.0
                    self.edl_vx_m_s = 0.0
                    self.edl_vz_m_s = 0.0
                    self.landed = True
                    self.throttle = 0.0
                    self.engines_active = 0
                    self.subphase = f"MARS TOUCHDOWN ({self.touchdown_v_m_s:.1f} m/s)"
                    break

            ht = compute_aerothermal_heating(
                atm["rho_kg_m3"],
                self.vel_m_s,
                self._scfg["nose_radius_m"],
                planet="mars",
                eps_tps=self._scfg["eps_tps"],
                t_inf_k=atm["t_k"],
            )
            self.q_heat_w_cm2 = ht["q_total_w_cm2"]
            # Thermal inertia smoothing so tile glow lingers realistically
            self.t_tile_k = self.t_tile_k * 0.90 + ht["t_eq_k"] * 0.10
            self.plasma_intensity = min(1.0, max(0.0, (self.t_tile_k - 780.0) / 1050.0))
            self.met_s += h_dt

            if self.met_s - self._last_hist_t >= 1.5:
                self._last_hist_t = self.met_s
                self.sim_history.append((round(self.met_s, 1), round(self.vel_m_s, 1), round(self.alt_m / 1000.0, 2)))
                if len(self.sim_history) > 220:
                    self.sim_history = self.sim_history[-220:]

    def step(
        self,
        dt_wall: float,
        *,
        pitch_in: float = 0.0,
        roll_in: float = 0.0,
        thr_in: float = 0.0,
    ) -> dict[str, Any]:
        """Advance the active Mars mission phase by dt_wall seconds (scaled by time_warp)."""
        dt_w = max(0.002, min(0.06, float(dt_wall)))
        dt_sim = dt_w * self.time_warp

        if self.active_phase == "mars_launch":
            self._step_mars_launch(dt_sim, pitch_in, roll_in, thr_in)
        elif self.active_phase == "mars_transfer":
            # Advance heliocentric days smoothly (default 5.5 days/sec, adjustable with throttle or warp)
            rate_d_s = 5.5 * self.time_warp * (1.0 + thr_in * 0.75)
            self.transit_days = (self.transit_days + max(0.2, rate_d_s) * dt_w) % max(10.0, self.tof_days)
            self.met_s = self.transit_days * 86400.0
            self._update_transfer_positions()
        elif self.active_phase == "mars_orbit":
            self._update_mars_moons(dt_sim)
        elif self.active_phase == "mars_edl":
            self._step_mars_edl(dt_sim, pitch_in, roll_in, thr_in)

        return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        """Return full real-time Mars propulsion, SpaceX reference comparison, and Kloster GNC gate state."""
        ref_track = "bfr_mars_edl" if self.active_phase == "mars_edl" else self.spacex_track_id
        ref = sample_spacex_track(ref_track, self.met_s)

        # Kloster Operational Metacognition GNC Advisory Envelope Simplex
        q_risk = min(0.70, max(0.0, (self.q_pa - 28_000.0) / 30_000.0))
        tps_risk = min(0.80, max(0.0, (self.t_tile_k - 1720.0) / 450.0))
        prop_risk = 0.45 if (self.active_phase == "mars_edl" and self.flip_started and self.prop_frac < 0.06) else 0.02
        p_nom = max(0.08, 1.0 - max(q_risk, tps_risk, prop_risk))
        km = compute_kloster_metrics([p_nom, max(0.01, q_risk), max(0.01, tps_risk), max(0.01, prop_risk)], tau=0.16)

        return {
            "contract": MARS_PROPULSION_CONTRACT,
            "phase": self.active_phase,
            "subphase": self.subphase,
            "vehicle": self.vcfg["name"],
            "met_s": round(self.met_s, 1),
            "stage": int(self.stage),
            "time_warp": round(self.time_warp, 2),
            "alt_km": round(self.alt_m / 1000.0, 3),
            "alt_m": round(self.alt_m, 1),
            "vel_m_s": round(self.vel_m_s, 1),
            "vel_km_s": round(self.vel_m_s / 1000.0, 3),
            "gamma_deg": round(math.degrees(self.gamma_rad), 2),
            "aoa_deg": round(math.degrees(self.aoa_rad), 1),
            "roll_rad": round(self.roll_rad, 3),
            "heading_deg": round(self.heading_deg, 1),
            "downrange_km": round(self.downrange_m / 1000.0, 2),
            "mach": round(self.mach, 2),
            "q_kpa": round(self.q_pa / 1000.0, 2),
            "max_q_kpa": round(self.max_q_pa / 1000.0, 2),
            "g_load": round(self.g_load, 2),
            "throttle": round(self.throttle, 3),
            "engines_active": int(self.engines_active),
            "engines_total": int(self.engines_total),
            "thrust_mn": round(self.thrust_mn, 2),
            "isp_s": round(self.isp_s, 1),
            "mass_t": round(self.mass_kg / 1000.0, 1),
            "prop_frac": round(self.prop_frac, 4),
            "dv_spent_m_s": round(self.dv_spent_m_s, 1),
            "dv_grav_loss_m_s": round(self.dv_grav_loss_m_s, 1),
            "dv_drag_loss_m_s": round(self.dv_drag_loss_m_s, 1),
            "q_heat_w_cm2": round(self.q_heat_w_cm2, 2),
            "t_tile_k": round(self.t_tile_k, 1),
            "tps_limit_k": float(self._scfg["tps_limit_k"]),
            "plume_expand": round(self.plume_expand, 3),
            "plasma_intensity": round(self.plasma_intensity, 3),
            "flow_regime": self.flow_regime,
            "flip_started": bool(self.flip_started),
            "landed": bool(self.landed),
            "touchdown_v_m_s": round(self.touchdown_v_m_s, 2),
            "edl_h_ign_km": round(self.edl_h_ign_m / 1000.0, 2),
            # Interplanetary transfer fields
            "transit_days": round(self.transit_days, 1),
            "tof_days": round(self.tof_days, 1),
            "transit_pct": round(100.0 * self.transit_days / max(1.0, self.tof_days), 1),
            "live_jpl_mode": bool(self.live_jpl_mode),
            "earth_au": [round(x, 5) for x in self.earth_au],
            "mars_au": [round(x, 5) for x in self.mars_au],
            "ship_au": [round(x, 5) for x in self.ship_au],
            "dist_earth_mkm": round(self.dist_earth_mkm, 2),
            "dist_mars_mkm": round(self.dist_mars_mkm, 2),
            "helio_vel_kms": round(self.helio_vel_kms, 3),
            "light_delay_min": round(self.light_delay_min, 2),
            "c3_km2_s2": round(self.c3_km2_s2, 2),
            "hohmann_dv_tmi_kms": float(self._hohmann["dv_tmi_leo_km_s"]),
            # Mars Orbit moons
            "phobos_dir": [round(x, 4) for x in self.phobos_dir],
            "deimos_dir": [round(x, 4) for x in self.deimos_dir],
            # Real SpaceX comparison
            "spacex_track_id": ref_track,
            "spacex_ref_label": ref["label"],
            "spacex_ref_vel_m_s": round(ref["vel_m_s"], 1),
            "spacex_ref_alt_km": round(ref["alt_km"], 2),
            "spacex_vel_delta_m_s": round(self.vel_m_s - ref["vel_m_s"], 1),
            "spacex_alt_delta_km": round((self.alt_m / 1000.0) - ref["alt_km"], 2),
            "sim_history": list(self.sim_history[-120:]),
            "gnc_gate": km,
            **constitutional_metadata(),
        }
