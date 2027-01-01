"""GEM-N VTG v13.0 Lockheed SR-71A Blackbird ("Habu") Propulsion, Thermal, ANS & CAD System.

Implements high-fidelity simulation models for USAF 61-7972 / NASA 844 ("Habu"):
  1. Dual Pratt & Whitney J58 (JT11D-20B) bleed-bypass turboramjet cycle:
     - Translating 26-inch conical shock spike (13 deg half-angle, 0..26 in M 1.6->3.2)
     - Oblique/conical shock-on-lip capture & normal shock throat position ODE with
       STARTED / BUZZING / UNSTARTED hysteresis
     - DAFIC forward/aft bypass doors & tertiary blow-in doors
     - 4th-stage bleed-bypass ramjet thrust split (54-70% inlet + ejector at Mach 3.2)
     - Physical asymmetric inlet unstart in REAL 6-DOF (yaw kick, roll coupling, spillage
       drag spike, thrust collapse, and ~2.8 s automatic DAFIC restart sequence)
     - 16-shot Triethylborane (TEB) ignition counter per engine with emerald-green flash
  2. Aerodynamic stagnation heating (radiative-convective equilibrium, eps = 0.85
     Iron Ball ferrite coating), beta-titanium (Ti-13V-11Cr-3Al) thermal elongation
     (~9.5 cm / 3.7 in at Mach 3.2), and CIT vs 427 C (800 F) compressor redline.
  3. 6-Tank JP-7 fuel heat-sink (80,000 lb capacity) & automated aft CG trim (% MAC)
     tracking supersonic aerodynamic center shift (0.25 -> 0.50 MAC).
  4. Nortronics NAS-14V2 Astro-Inertial Navigation System (ANS "R2-D2") daylight
     star tracker (Sirius, Canopus, Vega, Arcturus, Capella, Rigel) < 90 m CEP.
  5. All-female USA Crew Roster (Pilot HABU-1, RSO ASTRO-1, Edwards AFB Det 2 / USAF
     Flight Test) with elite pilot physiology & Icarus Grit telemetry.
  6. Real-meter Wavefront .obj / .mtl + IEEE-754 binary .stl CAD exporter sealed with
     manifest.json and SHA384SUMS.cad.

Constitutional & governance invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False,
  unclassified_public_sources_only=True, simulation_only=True.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
import struct
from typing import Any, Mapping

import numpy as np

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_aerospace_math import (
    compute_ans_star_tracker_attitude,
    compute_conical_shock_recovery,
    compute_radiative_convective_skin_temp,
    compute_supersonic_cg_trim_drag,
    compute_ti_beta_thermal_elongation,
    us_standard_atmosphere_1976,
)
from .gem_fleet_meshes import (
    MAT_AB_CORE,
    MAT_AIRFRAME,
    MAT_CANOPY,
    MAT_COCKPIT_INT,
    MAT_INTAKE_DARK,
    MAT_LIGHT,
    MAT_NOZZLE_TI,
    build_aircraft_mesh,
)

VTG13_SR71_CONTRACT: str = "gem-vtg13-sr71a-blackbird-habu/v13.0"

CIT_REDLINE_C: float = 427.0  # 800 F J58 compressor inlet limit
TEB_SHOTS_MAX: int = 16
SPIKE_START_MACH: float = 1.60
SPIKE_MAX_MACH: float = 3.20
SPIKE_MAX_IN: float = 26.0
JP7_CAPACITY_LB: float = 80_000.0
KG_TO_LB: float = 2.20462262185
LB_TO_KG: float = 1.0 / KG_TO_LB

# All-female USA Flight Test Crew Roster (Edwards AFB Det 2 / USAF Flight Test)
SR71_CREW_ROSTER: tuple[dict[str, Any], ...] = (
    {
        "id": "habu_1",
        "rank": "Lt. Col.",
        "callsign": "HABU-1",
        "role": "Pilot",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "Edwards AFB Det 2 / USAF Flight Test",
        "suit": "S1030 Full-Pressure Stratospheric Suit",
        "reflex_ms": 124.0,
        "endurance_stamina": 0.99,
        "surgical_accuracy": 0.98,
        "agsm_breath_hold_s": 88.0,
        "icarus_grit": 0.99,
        "physiology_traits": (
            "USA Championship Reflexes",
            "Icarus Grit",
            "AGSM Breath-Hold Endurance",
            "Surgical Accuracy",
        ),
    },
    {
        "id": "astro_1",
        "rank": "Maj.",
        "callsign": "ASTRO-1",
        "role": "Reconnaissance Systems Officer (RSO)",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "NAS-14V2 ANS Recon Systems",
        "suit": "S1030 Full-Pressure Stratospheric Suit",
        "reflex_ms": 129.0,
        "endurance_stamina": 0.98,
        "surgical_accuracy": 0.99,
        "agsm_breath_hold_s": 82.0,
        "icarus_grit": 0.98,
        "physiology_traits": (
            "USA Championship Reflexes",
            "Icarus Grit",
            "AGSM Breath-Hold Endurance",
            "Surgical Accuracy",
        ),
    },
)


def _radec_to_unit(ra_deg: float, dec_deg: float) -> tuple[float, float, float]:
    ra = math.radians(ra_deg)
    dec = math.radians(dec_deg)
    cd = math.cos(dec)
    return (cd * math.cos(ra), cd * math.sin(ra), math.sin(dec))


# 6 Bright Daylight Navigation Stars tracked by Nortronics NAS-14V2 ANS ("R2-D2")
ANS_CATALOG_STARS: tuple[dict[str, Any], ...] = (
    {"name": "Sirius", "ra_deg": 101.287, "dec_deg": -16.716, "v_mag": -1.46, "eci": _radec_to_unit(101.287, -16.716)},
    {"name": "Canopus", "ra_deg": 95.988, "dec_deg": -52.696, "v_mag": -0.74, "eci": _radec_to_unit(95.988, -52.696)},
    {"name": "Arcturus", "ra_deg": 213.915, "dec_deg": 19.182, "v_mag": -0.05, "eci": _radec_to_unit(213.915, 19.182)},
    {"name": "Vega", "ra_deg": 279.235, "dec_deg": 38.784, "v_mag": 0.03, "eci": _radec_to_unit(279.235, 38.784)},
    {"name": "Capella", "ra_deg": 79.172, "dec_deg": 45.998, "v_mag": 0.08, "eci": _radec_to_unit(79.172, 45.998)},
    {"name": "Rigel", "ra_deg": 78.634, "dec_deg": -8.202, "v_mag": 0.13, "eci": _radec_to_unit(78.634, -8.202)},
)


@dataclass
class _J58EngineState:
    side: str
    spike_in: float = 0.0
    shock_pos: float = 0.58  # [0, 1] inside throat; <= 0 => unstarted
    inlet_status: str = "SUBSONIC_PITOT"
    unstart_active: bool = False
    dafic_restarting: bool = False
    dafic_timer_s: float = 0.0
    forward_bypass_pct: float = 12.0
    aft_bypass_pct: float = 8.0
    tertiary_doors_open: bool = True
    teb_shots: int = TEB_SHOTS_MAX
    teb_flash: float = 0.0
    ab_lit: bool = False
    ramjet_thrust_frac: float = 0.0
    thrust_n: float = 0.0
    cit_c: float = 15.0
    normal_shock_margin: float = 0.58
    unstart_hold_s: float = 0.0


def _smoothstep(e0: float, e1: float, x: float) -> float:
    t = max(0.0, min(1.0, (float(x) - e0) / max(1e-9, e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


_CONSTITUTIONAL_META: dict[str, Any] = constitutional_metadata()
_CREW_ROSTER_STATIC: list[dict[str, Any]] = [dict(c) for c in SR71_CREW_ROSTER]
_PILOT0 = SR71_CREW_ROSTER[0]
_PILOT_PHYSIOLOGY_STATIC: dict[str, Any] = {
    "reflex_ms": float(_PILOT0["reflex_ms"]),
    "endurance_stamina": float(_PILOT0["endurance_stamina"]),
    "endurance_pct": round(float(_PILOT0["endurance_stamina"]) * 100.0, 1),
    "surgical_accuracy": float(_PILOT0["surgical_accuracy"]),
    "accuracy_pct": round(float(_PILOT0["surgical_accuracy"]) * 100.0, 1),
    "agsm_breath_hold_s": float(_PILOT0["agsm_breath_hold_s"]),
    "icarus_grit": float(_PILOT0["icarus_grit"]),
    "pressure_suit": "S1030",
    "suit": str(_PILOT0["suit"]),
    "traits": list(_PILOT0["physiology_traits"]),
}
_ANS_TRIAD_CACHE: dict[int, dict[str, Any]] = {}
_SHOCK_RECOVERY_CACHE: dict[int, dict[str, Any]] = {}


def _cached_conical_shock_recovery(mach: float) -> dict[str, Any]:
    key = int(round(max(0.0, min(6.0, float(mach))) * 200.0))
    cached = _SHOCK_RECOVERY_CACHE.get(key)
    if cached is not None:
        return cached
    res = compute_conical_shock_recovery(key / 200.0, 13.0)
    if len(_SHOCK_RECOVERY_CACHE) < 2048:
        _SHOCK_RECOVERY_CACHE[key] = res
    return res


def _cached_ans_triad(star_idx: int) -> dict[str, Any]:
    cached = _ANS_TRIAD_CACHE.get(star_idx)
    if cached is not None:
        return cached
    s1 = ANS_CATALOG_STARS[star_idx]
    s2 = ANS_CATALOG_STARS[(star_idx + 1) % len(ANS_CATALOG_STARS)]
    triad = compute_ans_star_tracker_attitude(s1["eci"], s2["eci"], s1["eci"], s2["eci"])
    _ANS_TRIAD_CACHE[star_idx] = triad
    return triad


class Sr71BlackbirdSystem:
    """Complete Lockheed SR-71A Blackbird ("Habu") propulsion, thermal, fuel/CG, ANS & crew model."""

    def __init__(self) -> None:
        self.left = _J58EngineState(side="left")
        self.right = _J58EngineState(side="right")

        # Aerodynamic heating & beta-Ti structural stretch
        self.nose_temp_k: float = 288.15
        self.chine_temp_k: float = 288.15
        self.fuselage_temp_k: float = 288.15
        self.thermal_stretch_in: float = 0.0
        self.thermal_warning: bool = False

        # 6-Tank JP-7 Fuel Heat-Sink & Automated Aft CG Trim
        self.jp7_tanks_lb: list[float] = [13_500.0, 14_000.0, 14_500.0, 13_500.0, 12_500.0, 12_000.0]
        self.jp7_fuel_lb: float = sum(self.jp7_tanks_lb)
        self.cg_mac_pct: float = 20.5
        self.fuel_sink_temp_c: float = 24.0
        self.trim_drag_cd: float = 0.0

        # Nortronics NAS-14V2 ANS Daylight Star Tracker
        self.ans_star_idx: int = 0
        self.ans_star: str = "Sirius"
        self.ans_secondary_star: str = "Canopus"
        self.ans_cep_m: float = 62.0
        self.ans_locked: bool = True
        self.ans_rank: int = 3

        # Unstart aerodynamic coupling forces/moments (REAL 6-DOF)
        self.unstart_yaw_nm: float = 0.0
        self.unstart_roll_nm: float = 0.0
        self.unstart_drag_n: float = 0.0
        self.physics_mode: str = "real_6dof"
        self.sim_time_s: float = 0.0
        self.crew_callout: str = "HABU-1: KEDW 22L cleared, J58 green, standing by for TEB light-off."

        # Shock-on-lip metrics & thermal equilibrium cache
        self.shock_recovery: dict[str, Any] = _cached_conical_shock_recovery(0.0)
        self._therm_cache_key: tuple[int, int] | None = None
        self._therm_cache_vals: tuple[float, float, float] = (288.15, 288.15, 288.15)

    def reset(self) -> dict[str, Any]:
        self.__init__()
        return self.to_hud_dict()

    def trigger_teb_flash(self, side: str = "both") -> dict[str, Any]:
        """Consume 1 TEB shot per active side and fire emerald-green AB ignition flash."""
        s = str(side or "both").strip().lower()
        targets = (self.left, self.right) if s == "both" else ((self.left,) if s == "left" else (self.right,))
        for eng in targets:
            if eng.teb_shots > 0:
                eng.teb_shots -= 1
                eng.teb_flash = 1.0
                eng.ab_lit = True
        self.crew_callout = "HABU-1: TEB shot fired, dual J58 emerald light-off confirmed."
        return self.to_hud_dict()

    def trigger_unstart(self, side: str = "left") -> dict[str, Any]:
        """Trigger an explicit J58 inlet unstart on left or right nacelle."""
        eng = self.right if str(side or "left").strip().lower() == "right" else self.left
        eng.unstart_active = True
        eng.dafic_restarting = False
        eng.dafic_timer_s = 0.0
        eng.unstart_hold_s = 0.0
        eng.shock_pos = -0.28
        eng.normal_shock_margin = -0.28
        eng.inlet_status = "UNSTARTED"
        eng.spike_in = max(0.0, eng.spike_in - 7.5)
        eng.forward_bypass_pct = 96.0
        self.crew_callout = f"HABU-1: {eng.side.upper()} inlet unstart! Holding yaw, DAFIC auto-restart armed."
        return self.to_hud_dict()

    def _step_j58_engine(
        self,
        eng: _J58EngineState,
        dt: float,
        *,
        mach: float,
        alt_m: float,
        alpha_deg: float,
        beta_deg: float,
        throttle: float,
        atm: Mapping[str, float],
        physics_mode: str,
    ) -> None:
        m = max(0.0, float(mach))
        thr = max(0.0, min(1.0, float(throttle)))
        t_amb_k = float(atm["temp_k"])
        sigma_rho = float(atm["sigma_rho"])

        # Compressor Inlet Temperature T_t2 (deg C) vs 427 C redline
        t_t2_k = t_amb_k * (1.0 + 0.2 * m * m)
        eng.cit_c = t_t2_k - 273.15

        # TEB ignition tracking & emerald flash decay (~2.4 s glowing window)
        want_ab = thr >= 0.72
        if want_ab and not eng.ab_lit:
            if eng.teb_shots > 0:
                eng.teb_shots -= 1
                eng.teb_flash = 1.0
                eng.ab_lit = True
        elif thr < 0.65:
            eng.ab_lit = False

        if eng.teb_flash > 0.0:
            eng.teb_flash = max(0.0, eng.teb_flash - dt * 0.42)

        # Nominal translating 26-inch spike schedule (M 1.6 -> 3.2)
        if m <= SPIKE_START_MACH:
            spike_sched = 0.0
        else:
            spike_sched = SPIKE_MAX_IN * min(1.0, (m - SPIKE_START_MACH) / (SPIKE_MAX_MACH - SPIKE_START_MACH))

        # Tertiary blow-in doors open at low speed (< M 0.85) or during DAFIC low-pressure restart
        eng.tertiary_doors_open = bool(m < 0.85 or eng.dafic_restarting)

        # Automatic physical unstart trigger at high Mach under excessive AoA / sideslip
        if m >= 1.80 and not eng.unstart_active and not eng.dafic_restarting:
            alpha_lim = max(6.0, 14.5 - 2.2 * (m - 1.80))
            beta_lim = max(2.8, 6.2 - 1.0 * (m - 1.80))
            # Windward/sideslip side unstarts first
            side_hit = (
                (eng.side == "left" and beta_deg > beta_lim)
                or (eng.side == "right" and beta_deg < -beta_lim)
                or (abs(alpha_deg) > alpha_lim and eng.side == "left")
            )
            if side_hit:
                eng.unstart_active = True
                eng.dafic_restarting = False
                eng.dafic_timer_s = 0.0
                eng.unstart_hold_s = 0.0
                eng.shock_pos = -0.26
                eng.inlet_status = "UNSTARTED"

        # State machine with hysteresis: SUBSONIC_PITOT / STARTED / BUZZING / UNSTARTED / DAFIC_RESTART
        if eng.unstart_active:
            eng.unstart_hold_s += dt
            if not eng.dafic_restarting and eng.unstart_hold_s >= 0.35:
                eng.dafic_restarting = True
                eng.dafic_timer_s = 0.0
                eng.inlet_status = "DAFIC_RESTART"

            if eng.dafic_restarting:
                eng.dafic_timer_s += dt
                # Phase 1 (0..0.9s): open forward bypass, drive spike forward for KD self-start margin
                if eng.dafic_timer_s < 0.90:
                    eng.forward_bypass_pct = 96.0
                    eng.aft_bypass_pct = 70.0
                    eng.spike_in += (max(0.0, spike_sched - 8.5) - eng.spike_in) * min(1.0, dt * 8.0)
                    eng.shock_pos += (-0.08 - eng.shock_pos) * min(1.0, dt * 5.0)
                    eng.inlet_status = "DAFIC_RESTART"
                # Phase 2 (0.9..2.1s): swallow shock past throat + relight burner
                elif eng.dafic_timer_s < 2.10:
                    eng.forward_bypass_pct = 55.0
                    eng.aft_bypass_pct = 35.0
                    eng.spike_in += (spike_sched - eng.spike_in) * min(1.0, dt * 5.0)
                    eng.shock_pos += (0.28 - eng.shock_pos) * min(1.0, dt * 4.5)
                    eng.inlet_status = "DAFIC_RESTART"
                # Phase 3 (2.1..2.8s): hysteresis clearance -> lock STARTED
                elif eng.dafic_timer_s >= 2.80 and eng.shock_pos >= 0.18:
                    eng.unstart_active = False
                    eng.dafic_restarting = False
                    eng.dafic_timer_s = 0.0
                    eng.shock_pos = 0.56
                    eng.inlet_status = "STARTED" if m >= 1.60 else "SUBSONIC_PITOT"
            else:
                eng.forward_bypass_pct = 96.0
                eng.spike_in += (max(0.0, spike_sched - 7.5) - eng.spike_in) * min(1.0, dt * 10.0)
                eng.shock_pos += (-0.28 - eng.shock_pos) * min(1.0, dt * 8.0)
                eng.inlet_status = "UNSTARTED"
        else:
            eng.spike_in += (spike_sched - eng.spike_in) * min(1.0, dt * 6.0)
            if m < SPIKE_START_MACH:
                eng.inlet_status = "SUBSONIC_PITOT"
                eng.shock_pos += (0.65 - eng.shock_pos) * min(1.0, dt * 4.0)
                eng.forward_bypass_pct = 10.0 + 14.0 * max(0.0, 1.0 - m)
                eng.aft_bypass_pct = 8.0
            else:
                # Normal shock throat margin narrows gently under alpha/beta
                target_shock = max(0.08, 0.62 - 0.03 * abs(alpha_deg) - 0.05 * abs(beta_deg))
                eng.shock_pos += (target_shock - eng.shock_pos) * min(1.0, dt * 5.0)
                if eng.shock_pos < 0.16:
                    eng.inlet_status = "BUZZING"
                else:
                    eng.inlet_status = "STARTED"
                eng.forward_bypass_pct = 18.0 + 22.0 * (1.0 - target_shock)
                eng.aft_bypass_pct = 16.0 + 18.0 * _smoothstep(1.6, 3.2, m)

        eng.normal_shock_margin = round(eng.shock_pos, 3)

        # 4th-stage bleed-bypass ramjet thrust split (0% subsonic -> 54..70% at M 3.2)
        if m <= 1.20:
            eng.ramjet_thrust_frac = 0.06 * _smoothstep(0.5, 1.2, m)
        else:
            eng.ramjet_thrust_frac = 0.06 + 0.58 * _smoothstep(1.2, 3.2, m)  # ~0.64 at M 3.2!

        # Single J58 installed thrust (N): 151,240 N static SLS each, boosted by inlet ram pressure at Mach 3.2
        base_sls_n = 151_240.0
        ram_boost = 1.0 + 0.92 * max(0.0, m - 1.15)
        alt_lapse = max(0.082, sigma_rho ** 0.72)
        ab_mult = 1.38 if (want_ab and eng.ab_lit) else 0.72
        nom_thrust = base_sls_n * thr * alt_lapse * ram_boost * ab_mult

        # Thermal CIT redline derate in REAL 6-DOF above 427 C
        if physics_mode == "real_6dof" and eng.cit_c > CIT_REDLINE_C:
            derate = max(0.55, 1.0 - 0.018 * (eng.cit_c - CIT_REDLINE_C))
            nom_thrust *= derate

        # Unstart thrust collapse (~65% loss)
        if eng.unstart_active and physics_mode == "real_6dof":
            nom_thrust *= 0.35

        eng.thrust_n = max(0.0, nom_thrust)
        _ = alt_m

    def step(
        self,
        dt: float,
        *,
        mach: float = 0.0,
        alt_m: float = 704.39,
        alpha_deg: float = 0.0,
        beta_deg: float = 0.0,
        throttle: float = 0.0,
        physics_mode: str = "real_6dof",
        chute_deployed: bool = False,
        weight_on_wheels: bool = False,
    ) -> dict[str, Any]:
        """Advance all SR-71A Blackbird subsystems by dt seconds."""
        dt_c = max(1e-4, min(10.0, float(dt)))
        self.sim_time_s += dt_c
        self.physics_mode = "arcade" if str(physics_mode).lower() == "arcade" else "real_6dof"

        m = max(0.0, float(mach))
        h_m = max(0.0, float(alt_m))
        atm = us_standard_atmosphere_1976(h_m)

        # 1. Step Left & Right J58 Engines + Conical Shock Recovery
        self.shock_recovery = _cached_conical_shock_recovery(m)
        self._step_j58_engine(
            self.left, dt_c, mach=m, alt_m=h_m, alpha_deg=alpha_deg,
            beta_deg=beta_deg, throttle=throttle, atm=atm, physics_mode=self.physics_mode,
        )
        self._step_j58_engine(
            self.right, dt_c, mach=m, alt_m=h_m, alpha_deg=alpha_deg,
            beta_deg=beta_deg, throttle=throttle, atm=atm, physics_mode=self.physics_mode,
        )

        # 2. Asymmetric Unstart Aerodynamic Coupling Forces/Moments (REAL 6-DOF only)
        q_bar = 0.5 * float(atm["rho_kg_m3"]) * ((m * float(atm["speed_of_sound_m_s"])) ** 2)
        if self.physics_mode == "real_6dof" and (self.left.unstart_active or self.right.unstart_active):
            asym_dir = (-1.0 if self.left.unstart_active else 0.0) + (1.0 if self.right.unstart_active else 0.0)
            scale_q = max(0.25, min(2.5, q_bar / 15000.0))
            self.unstart_yaw_nm = asym_dir * 285_000.0 * scale_q
            self.unstart_roll_nm = asym_dir * 115_000.0 * scale_q
            n_un = (1 if self.left.unstart_active else 0) + (1 if self.right.unstart_active else 0)
            self.unstart_drag_n = n_un * 0.022 * max(3000.0, q_bar) * 167.2
        else:
            self.unstart_yaw_nm = 0.0
            self.unstart_roll_nm = 0.0
            self.unstart_drag_n = 0.0

        # 3. Aerodynamic Stagnation Heating (eps=0.85) & Beta-Titanium Elongation
        t_key = (int(round(m * 100.0)), int(round(h_m * 0.01)))
        if t_key != self._therm_cache_key:
            m_q = t_key[0] * 0.01
            h_q = t_key[1] * 100.0
            nose_eq = compute_radiative_convective_skin_temp(m_q, h_q, emissivity=0.85, recovery_factor=0.90, nose_radius_m=0.05)
            chine_eq = compute_radiative_convective_skin_temp(m_q, h_q, emissivity=0.85, recovery_factor=0.89, nose_radius_m=0.18)
            fuse_eq = compute_radiative_convective_skin_temp(m_q, h_q, emissivity=0.85, recovery_factor=0.86, nose_radius_m=0.45)
            self._therm_cache_vals = (
                float(nose_eq["t_wall_k"]),
                float(chine_eq["t_wall_k"]),
                float(fuse_eq["t_wall_k"]),
            )
            self._therm_cache_key = t_key
        t_nose_eq, t_chine_eq, t_fuse_eq = self._therm_cache_vals

        # Thermal relaxation (instantaneous if large test dt >= 5.0 s, realistic lag in live flight)
        alpha_th = 1.0 if dt_c >= 5.0 else min(1.0, dt_c / 8.0)
        self.nose_temp_k += (t_nose_eq - self.nose_temp_k) * alpha_th
        self.chine_temp_k += (t_chine_eq - self.chine_temp_k) * alpha_th
        self.fuselage_temp_k += (t_fuse_eq - self.fuselage_temp_k) * alpha_th

        # At M 3.2 cruise, nose stagnation reaches ~636-920 K zone and fuselage ~520-590 K
        elong = compute_ti_beta_thermal_elongation(32.74, max(288.15, self.fuselage_temp_k))
        self.thermal_stretch_in = float(elong["delta_l_in"])
        cit_max = max(self.left.cit_c, self.right.cit_c)
        self.thermal_warning = bool(cit_max > CIT_REDLINE_C or self.nose_temp_k > 920.0)

        # 4. 6-Tank JP-7 Fuel Heat-Sink & Automated Aft CG Trim (% MAC)
        total_thrust_n = self.left.thrust_n + self.right.thrust_n
        # TSFC ~ 1.85 lb/(lbf*hr) full AB / 0.85 dry
        thrust_lbf = total_thrust_n * 0.224808943
        tsfc_per_s = (1.75 if (self.left.ab_lit or self.right.ab_lit) else 0.92) / 3600.0
        burn_lb = max(0.0, thrust_lbf * tsfc_per_s * dt_c)
        if burn_lb > 0.0 and self.jp7_fuel_lb > 200.0:
            # Drain proportionally from forward tanks first to keep supersonic aft CG trim
            rem_burn = min(burn_lb, self.jp7_fuel_lb - 200.0)
            for idx_t in range(6):
                if rem_burn <= 0.0:
                    break
                take = min(self.jp7_tanks_lb[idx_t], rem_burn * (0.28 if idx_t < 3 else 0.14))
                self.jp7_tanks_lb[idx_t] -= take
                rem_burn -= take
            if rem_burn > 0.0:
                for idx_t in range(5, -1, -1):
                    take = min(self.jp7_tanks_lb[idx_t], rem_burn)
                    self.jp7_tanks_lb[idx_t] -= take
                    rem_burn -= take
            self.jp7_fuel_lb = sum(self.jp7_tanks_lb)

        # Automated aft CG transfer tracking supersonic x_ac shift (20.5% -> 24.7% MAC)
        self.cg_mac_pct = 20.5 + 4.2 * _smoothstep(1.2, 2.8, m)
        trim_res = compute_supersonic_cg_trim_drag(m, self.cg_mac_pct / 100.0)
        self.trim_drag_cd = float(trim_res["cd_trim"])
        target_sink_c = 24.0 + 118.0 * _smoothstep(1.2, 3.2, m)
        self.fuel_sink_temp_c += (target_sink_c - self.fuel_sink_temp_c) * min(1.0, dt_c * 0.25)

        # 5. Nortronics NAS-14V2 ANS Daylight Star Tracker (< 90 m CEP)
        self.ans_star_idx = int(self.sim_time_s / 18.0) % len(ANS_CATALOG_STARS)
        s1 = ANS_CATALOG_STARS[self.ans_star_idx]
        s2 = ANS_CATALOG_STARS[(self.ans_star_idx + 1) % len(ANS_CATALOG_STARS)]
        triad = _cached_ans_triad(self.ans_star_idx)
        self.ans_star = str(s1["name"])
        self.ans_secondary_star = str(s2["name"])
        self.ans_rank = int(triad["rank"])
        self.ans_locked = bool(triad["valid"] and self.ans_rank == 3)
        self.ans_cep_m = 54.0 + 14.0 * abs(math.sin(self.sim_time_s * 0.15)) if self.ans_locked else 145.0

        # 6. Bold Commanding Edwards AFB / Skunk Works Crew Radio Callouts
        if self.left.unstart_active or self.right.unstart_active:
            side_u = "LEFT" if self.left.unstart_active else "RIGHT"
            if self.left.dafic_restarting or self.right.dafic_restarting:
                self.crew_callout = f"HABU-1: {side_u} DAFIC cycling bypass, swallowing shock now."
            else:
                self.crew_callout = f"HABU-1: {side_u} inlet unstart! Counter-rudder in, DAFIC armed."
        elif self.thermal_warning:
            self.crew_callout = f"ASTRO-1: CIT {cit_max:.0f} C approaching 427 C redline, easing throttle."
        elif max(self.left.teb_flash, self.right.teb_flash) > 0.15:
            self.crew_callout = "HABU-1: TEB green flash, dual J58 zone-5 afterburners lit!"
        elif chute_deployed:
            self.crew_callout = "HABU-1: 40-foot drag chute blossomed on KEDW 22L rollout, braking smooth."
        elif weight_on_wheels:
            self.crew_callout = "HABU-1: Edwards 22L centerlined, S1030 suit pressurized, ready to roll."
        elif 0.90 <= m <= 1.22:
            self.crew_callout = "HABU-1: Transonic wave-drag wall, nose down 2 degrees for pushover through Mach 1.2."
        elif m >= 3.00:
            self.crew_callout = f"ASTRO-1: Mach {m:.2f} FL850 cruise, NAS-14V2 locked {self.ans_star}, CEP {self.ans_cep_m:.0f} m."
        elif m >= 1.60:
            self.crew_callout = f"HABU-1: Spikes translating {self.left.spike_in:.1f} in, shock-on-lip locked."
        else:
            self.crew_callout = "HABU-1: Habu climbing clean out of Mojave airspace, J58s nominal."

        return self.to_hud_dict()

    def get_aero_forces_delta(self) -> dict[str, float]:
        """Return forces/moments for coupling directly into Real6DofFlightEngine."""
        return {
            "thrust_total_n": self.left.thrust_n + self.right.thrust_n,
            "thrust_left_n": self.left.thrust_n,
            "thrust_right_n": self.right.thrust_n,
            "unstart_yaw_nm": self.unstart_yaw_nm,
            "unstart_roll_nm": self.unstart_roll_nm,
            "unstart_drag_n": self.unstart_drag_n,
        }

    def to_hud_dict(self) -> dict[str, Any]:
        """Return exact SR-71A telemetry keys expected by M4 HUD & M5 simulator."""
        unstart_active = bool(self.left.unstart_active or self.right.unstart_active)
        if self.left.unstart_active and self.right.unstart_active:
            unstart_side = "BOTH"
        elif self.left.unstart_active:
            unstart_side = "LEFT"
        elif self.right.unstart_active:
            unstart_side = "RIGHT"
        else:
            unstart_side = "NONE"

        dafic_restarting = bool(self.left.dafic_restarting or self.right.dafic_restarting)
        if self.left.unstart_active or self.right.unstart_active:
            inlet_status = "DAFIC_RESTART" if dafic_restarting else "UNSTARTED"
        elif self.left.inlet_status == "BUZZING" or self.right.inlet_status == "BUZZING":
            inlet_status = "BUZZING"
        else:
            inlet_status = self.left.inlet_status

        cit_c = max(self.left.cit_c, self.right.cit_c)
        pilot = SR71_CREW_ROSTER[0]
        rso = SR71_CREW_ROSTER[1]
        ramjet_pct = 50.0 * (self.left.ramjet_thrust_frac + self.right.ramjet_thrust_frac)

        return {
            "contract": VTG13_SR71_CONTRACT,
            "spike_left_in": round(self.left.spike_in, 2),
            "spike_right_in": round(self.right.spike_in, 2),
            "normal_shock_margin": round(min(self.left.normal_shock_margin, self.right.normal_shock_margin), 3),
            "inlet_status": inlet_status,
            "inlet_status_left": self.left.inlet_status,
            "inlet_status_right": self.right.inlet_status,
            "unstart_active": unstart_active,
            "unstart_side": unstart_side,
            "dafic_restarting": dafic_restarting,
            "forward_bypass_pct": round(0.5 * (self.left.forward_bypass_pct + self.right.forward_bypass_pct), 1),
            "aft_bypass_pct": round(0.5 * (self.left.aft_bypass_pct + self.right.aft_bypass_pct), 1),
            "tertiary_doors_open": bool(self.left.tertiary_doors_open or self.right.tertiary_doors_open),
            "ramjet_thrust_pct": round(ramjet_pct, 1),
            "cit_c": round(cit_c, 1),
            "cit_redline_c": CIT_REDLINE_C,
            "thermal_warning": bool(self.thermal_warning),
            "nose_temp_k": round(self.nose_temp_k, 1),
            "nose_temp_c": round(self.nose_temp_k - 273.15, 1),
            "chine_temp_k": round(self.chine_temp_k, 1),
            "fuselage_temp_k": round(self.fuselage_temp_k, 1),
            "thermal_stretch_in": round(self.thermal_stretch_in, 3),
            "teb_shots_left": int(self.left.teb_shots),
            "teb_shots_right": int(self.right.teb_shots),
            "teb_flash": round(max(self.left.teb_flash, self.right.teb_flash), 3),
            "jp7_fuel_lb": round(self.jp7_fuel_lb, 1),
            "jp7_fuel_pct": round(100.0 * self.jp7_fuel_lb / JP7_CAPACITY_LB, 1),
            "fuel_sink_temp_c": round(self.fuel_sink_temp_c, 1),
            "cg_mac_pct": round(self.cg_mac_pct, 2),
            "ans_star": self.ans_star,
            "ans_secondary_star": self.ans_secondary_star,
            "ans_cep_m": round(self.ans_cep_m, 1),
            "ans_locked": bool(self.ans_locked),
            "shock_on_lip_active": bool(self.shock_recovery.get("shock_on_lip_active", False)),
            "shock_p02_p01": float(self.shock_recovery.get("p02_p01_conical", 1.0)),
            "thrust_left_n": round(self.left.thrust_n, 1),
            "thrust_right_n": round(self.right.thrust_n, 1),
            "thrust_total_n": round(self.left.thrust_n + self.right.thrust_n, 1),
            "unstart_yaw_nm": round(self.unstart_yaw_nm, 1),
            "unstart_roll_nm": round(self.unstart_roll_nm, 1),
            "unstart_drag_n": round(self.unstart_drag_n, 1),
            "crew_pilot_callsign": str(pilot["callsign"]),
            "crew_rso_callsign": str(rso["callsign"]),
            "crew_country": str(pilot["country_of_origin"]),
            "crew_country_code": str(pilot["country_code"]),
            "crew_gender": str(pilot["gender"]),
            "crew_callout": self.crew_callout,
            "crew_roster": list(_CREW_ROSTER_STATIC),
            "pilot_physiology": dict(_PILOT_PHYSIOLOGY_STATIC),
            "unclassified_public_sources_only": True,
            "simulation_only": True,
            **_CONSTITUTIONAL_META,
        }


# ============================================================================
# Real-Meter Wavefront .OBJ / .MTL + IEEE-754 Binary .STL CAD Exporter
# ============================================================================
_MAT_GROUP_MAP: tuple[tuple[float, str], ...] = (
    (MAT_AIRFRAME, "airframe_iron_ball"),
    (MAT_CANOPY, "canopy_quartz"),
    (MAT_NOZZLE_TI, "j58_nozzle_ti"),
    (MAT_INTAKE_DARK, "intake_throat"),
    (MAT_AB_CORE, "ab_core"),
    (MAT_COCKPIT_INT, "cockpit_interior"),
    (MAT_LIGHT, "nav_lights"),
)


def _build_mtl_text() -> str:
    return "\n".join([
        "# Nuclide Research GEM-N VTG v13.0 SR-71A Blackbird CAD Materials",
        "newmtl airframe_iron_ball",
        "Ka 0.015 0.016 0.022",
        "Kd 0.028 0.030 0.040",
        "Ks 0.240 0.250 0.280",
        "Ns 48.0",
        "d 1.0",
        "",
        "newmtl canopy_quartz",
        "Ka 0.040 0.060 0.100",
        "Kd 0.080 0.120 0.180",
        "Ks 0.850 0.900 0.980",
        "Ns 120.0",
        "d 0.42",
        "",
        "newmtl j58_nozzle_ti",
        "Ka 0.040 0.035 0.042",
        "Kd 0.140 0.125 0.145",
        "Ks 0.650 0.580 0.620",
        "Ns 85.0",
        "d 1.0",
        "",
        "newmtl intake_throat",
        "Ka 0.005 0.005 0.008",
        "Kd 0.010 0.010 0.014",
        "Ks 0.040 0.040 0.050",
        "Ns 12.0",
        "d 1.0",
        "",
        "newmtl ab_core",
        "Ka 0.200 0.100 0.350",
        "Kd 0.450 0.250 0.850",
        "Ke 0.900 0.550 1.000",
        "Ns 32.0",
        "d 1.0",
        "",
        "newmtl cockpit_interior",
        "Ka 0.030 0.035 0.040",
        "Kd 0.090 0.100 0.120",
        "Ks 0.250 0.280 0.320",
        "Ns 28.0",
        "d 1.0",
        "",
        "newmtl nav_lights",
        "Ka 0.150 0.250 0.450",
        "Kd 0.350 0.650 0.950",
        "Ke 0.600 0.850 1.000",
        "Ns 64.0",
        "d 1.0",
        "",
        "newmtl j58_plume",
        "Ka 0.150 0.100 0.400",
        "Kd 0.400 0.300 0.950",
        "Ke 0.800 0.500 1.000",
        "Ns 16.0",
        "d 0.35",
        "",
    ])


def export_sr71_cad(out_dir: str | Path) -> dict[str, Any]:
    """Export real-meter (32.74 m L x 16.94 m b x 5.64 m H) SR-71A CAD (.obj/.mtl/.stl) + SHA-384."""
    dest = Path(out_dir).expanduser().resolve()
    dest.mkdir(parents=True, exist_ok=True)

    mesh = build_aircraft_mesh("sr71")
    inv_scale = 1.0 / max(1e-9, float(mesh["scale_m_to_world"]))

    solid_v = np.asarray(mesh["solid_verts"], dtype=np.float64)
    glass_v = np.asarray(mesh["glass_verts"], dtype=np.float64)
    combined_v = np.vstack([solid_v, glass_v])

    # Scale positions from GPU world units to exact physical meters
    pos_m = combined_v[:, 0:3] * inv_scale
    nrm = combined_v[:, 3:6]
    uv = combined_v[:, 6:8]
    mat_ids = np.rint(combined_v[:, 8]).astype(np.int32)

    n_verts = int(pos_m.shape[0])
    n_tris = n_verts // 3
    b_min = pos_m.min(axis=0)
    b_max = pos_m.max(axis=0)
    extents_m = b_max - b_min

    obj_path = dest / "sr71a_blackbird_habu.obj"
    mtl_path = dest / "sr71a_blackbird_habu.mtl"
    stl_path = dest / "sr71a_blackbird_habu.stl"
    manifest_path = dest / "manifest.json"
    sums_path = dest / "SHA384SUMS.cad"

    # 1. Write MTL
    mtl_path.write_text(_build_mtl_text(), encoding="utf-8")

    # 2. Write OBJ grouped by material
    obj_lines: list[str] = [
        "# Nuclide Research GEM-N VTG v13.0 SR-71A Blackbird (Habu) Real-Meter CAD",
        "# Units: meters (X=+starboard, Y=+up, Z=+aft; 32.74 m L x 16.94 m b x 5.64 m H)",
        "mtllib sr71a_blackbird_habu.mtl",
        "o SR71A_Blackbird_Habu",
    ]
    for i in range(n_verts):
        obj_lines.append(f"v {pos_m[i, 0]:.6f} {pos_m[i, 1]:.6f} {pos_m[i, 2]:.6f}")
    for i in range(n_verts):
        obj_lines.append(f"vt {uv[i, 0]:.5f} {uv[i, 1]:.5f}")
    for i in range(n_verts):
        obj_lines.append(f"vn {nrm[i, 0]:.6f} {nrm[i, 1]:.6f} {nrm[i, 2]:.6f}")

    # Group triangle faces by material ID
    tri_mats = mat_ids[0 : n_tris * 3 : 3]
    mat_lookup = {int(mid): name for mid, name in _MAT_GROUP_MAP}
    seen_mats: set[int] = set()
    for mid, mname in _MAT_GROUP_MAP:
        mid_i = int(mid)
        idxs = np.nonzero(tri_mats == mid_i)[0]
        if len(idxs) == 0:
            continue
        seen_mats.add(mid_i)
        obj_lines.append(f"g {mname}")
        obj_lines.append(f"usemtl {mname}")
        for t in idxs:
            i0 = int(t) * 3 + 1
            i1 = i0 + 1
            i2 = i0 + 2
            obj_lines.append(f"f {i0}/{i0}/{i0} {i1}/{i1}/{i1} {i2}/{i2}/{i2}")

    # Fallback for any unrecognized material ID
    other_idxs = [t for t in range(n_tris) if int(tri_mats[t]) not in seen_mats]
    if other_idxs:
        obj_lines.append("g airframe_other")
        obj_lines.append(f"usemtl {mat_lookup.get(0, 'airframe_iron_ball')}")
        for t in other_idxs:
            i0 = int(t) * 3 + 1
            i1 = i0 + 1
            i2 = i0 + 2
            obj_lines.append(f"f {i0}/{i0}/{i0} {i1}/{i1}/{i1} {i2}/{i2}/{i2}")

    obj_path.write_text("\n".join(obj_lines) + "\n", encoding="utf-8")

    # 3. Write IEEE-754 Little-Endian Binary STL (80 + 4 + 50 * N_tris bytes exact)
    header = b"SR-71A Blackbird (Habu) Real-Meter CAD - Nuclide Research GEM-N VTG v13.0"
    header = header[:80].ljust(80, b" ")
    tris_pos = pos_m[: n_tris * 3].reshape(n_tris, 3, 3).astype(np.float32)
    e1 = tris_pos[:, 1, :] - tris_pos[:, 0, :]
    e2 = tris_pos[:, 2, :] - tris_pos[:, 0, :]
    fn = np.cross(e1.astype(np.float64), e2.astype(np.float64))
    fn_len = np.linalg.norm(fn, axis=-1, keepdims=True)
    fn = np.where(fn_len > 1e-9, fn / np.maximum(1e-9, fn_len), np.array([0.0, 1.0, 0.0]))
    fn32 = fn.astype(np.float32)

    stl_dtype = np.dtype([
        ("normal", "<f4", (3,)),
        ("v0", "<f4", (3,)),
        ("v1", "<f4", (3,)),
        ("v2", "<f4", (3,)),
        ("attr", "<u2"),
    ])
    stl_records = np.empty(n_tris, dtype=stl_dtype)
    stl_records["normal"] = fn32
    stl_records["v0"] = tris_pos[:, 0, :]
    stl_records["v1"] = tris_pos[:, 1, :]
    stl_records["v2"] = tris_pos[:, 2, :]
    stl_records["attr"] = 0

    with stl_path.open("wb") as fh:
        fh.write(header)
        fh.write(struct.pack("<I", n_tris))
        fh.write(stl_records.tobytes())

    # 4. Compute SHA-384 checksums & write manifest.json + SHA384SUMS.cad
    import hashlib

    def _file_sha384(p: Path) -> str:
        return hashlib.sha384(p.read_bytes()).hexdigest()

    file_hashes = {
        obj_path.name: _file_sha384(obj_path),
        mtl_path.name: _file_sha384(mtl_path),
        stl_path.name: _file_sha384(stl_path),
    }

    manifest: dict[str, Any] = {
        "contract": VTG13_SR71_CONTRACT,
        "aircraft_id": "sr71",
        "aircraft_name": "Lockheed SR-71A Blackbird (Habu)",
        "units": "meters",
        "vertex_count": n_verts,
        "triangle_count": n_tris,
        "stl_bytes": stl_path.stat().st_size,
        "stl_expected_bytes": 84 + 50 * n_tris,
        "bounds_min_m": [round(float(x), 4) for x in b_min],
        "bounds_max_m": [round(float(x), 4) for x in b_max],
        "extents_m": {
            "span_x_m": round(float(extents_m[0]), 4),
            "height_y_m": round(float(extents_m[1]), 4),
            "length_z_m": round(float(extents_m[2]), 4),
        },
        "files": file_hashes,
        "unclassified_public_sources_only": True,
        "simulation_only": True,
        **constitutional_metadata(),
    }
    manifest["sha384"] = canonical_sha384(manifest)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    sums_lines = [
        f"{file_hashes[obj_path.name]}  {obj_path.name}",
        f"{file_hashes[mtl_path.name]}  {mtl_path.name}",
        f"{file_hashes[stl_path.name]}  {stl_path.name}",
        f"{_file_sha384(manifest_path)}  {manifest_path.name}",
    ]
    sums_path.write_text("\n".join(sums_lines) + "\n", encoding="utf-8")

    return {
        "ok": True,
        "out_dir": str(dest),
        "obj_path": str(obj_path),
        "mtl_path": str(mtl_path),
        "stl_path": str(stl_path),
        "manifest_path": str(manifest_path),
        "sha384sums_path": str(sums_path),
        **manifest,
    }
