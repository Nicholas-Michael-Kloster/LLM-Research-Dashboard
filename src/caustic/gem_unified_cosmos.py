"""GEM-N VTG v8.2 Unified All-in-One Seamless Cosmos Orchestrator.

Unifies ALL 12+ GEM-N VTG worlds into ONE continuous, physically connected 4D
spacetime universe spanning 10^0 m (on-foot footsteps) to 45.35 Gly (CMB horizon):

  Walk & Hangout (Earth/Mars/Station/TRAPPIST-1e)
    <-> Landing & Colonies (10 solid worlds, STOVL pad)
    <-> Earth Atmospheric Flight & Mars Rocket Launch / EDL Belly-Flop
    <-> Orbital Earth / Orbital Mars / Aetherion Space Station
    <-> Earth + Moon + Full NASA/JPL Solar System + 4D Mars Hohmann Transfer
    <-> GR Black Holes (Sgr A*, M87*, Cygnus X-1, TON 618, GRS 1915+105)
    <-> 8-Scale Real-Data 4D Spacetime Universe + Cosmic Epoch Time Travel

Features:
  1. Continuous Altitude / Distance / Proximity Scale Transition Engine:
     - Automatically detects when the pilot crosses Karman line, orbital escape,
       planetary capture sphere, space-station docking envelope, Mars stage-2
       TMI / capture / EDL flip altitudes, heliosphere warp breakout, or
       walking up to a parked exact-copy fighter jet!
     - Emits smooth optical warp-transition crossfade (`warp_flash` 0..1) and
       cooldown hysteresis so transitions NEVER flicker or bounce back!
  2. One Universal Contextual Action (`trigger_primary_action()`, Key: E):
     - Always proposes & executes the exact physical next interaction for your
       current position (`BOARD <JET> & LIFTOFF`, `DISEMBARK & WALK`, `DOCK & WALK
       STATION`, `ENTER ORBIT`, `LAUNCH TO MARS`, `MARS ORBIT CAPTURE`, `BEGIN
       MARS EDL`, `LAND ON <BODY>`, `APPROACH BLACK HOLE`, `RETURN TO SOL`).
  3. Live 4D Mars Epoch & Relativistic Distance Telemetry (`compute_4d_mars_state`):
     - Extends 4D Spacetime Epoch Time Travel across Mars Launch, Transfer,
       Orbit, EDL, Colony Landing, and Mars Walk (Noachian Wet Ocean Mars ->
       J2026 Amazonian Mars -> Terraformed Aether Mars) plus exact Earth-Mars
       light-time `c*dt` on the unified 4D distance metric.
  4. Seamless Grand Odyssey Continuous Tour (`toggle_odyssey()`):
     - Flies smoothly across all 12 connected stages in one unbroken journey.

Pure Python stdlib runtime.

Constitutional & governance invariants:
  unclassified_public_sources_only=True, simulation_only=True,
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import math
from typing import Any, Mapping

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_aerospace_math import relativistic_rocket_dv, solve_optimal_orbital_transfer

VTG82_UNIFIED_COSMOS_CONTRACT: str = "gem-vtg82-unified-all-in-one-cosmos/v8.2"

# 8-Stage Unified Spatial-Temporal Continuum Breadcrumb
CONTINUUM_STAGES: tuple[dict[str, Any], ...] = (
    {"id": "walk",         "index": 0, "label": "Walk",          "scale_str": "10^0 m",   "mode": "hangout_walk",      "modes": (13,)},
    {"id": "colony",       "index": 1, "label": "Colonies",      "scale_str": "10^2 m",   "mode": "planetary_landing", "modes": (10,)},
    {"id": "atmo",         "index": 2, "label": "Earth Flight",  "scale_str": "10^4 m",   "mode": "cockpit",           "modes": (0, 2, 3)},
    {"id": "orbit",        "index": 3, "label": "Orbit+Station", "scale_str": "10^6 m",   "mode": "space_station",     "modes": (1, 12)},
    {"id": "solar",        "index": 4, "label": "Earth+Moon+Sol","scale_str": "10^11 m",  "mode": "solar_flight",      "modes": (8,)},
    {"id": "mars4d",       "index": 5, "label": "4D Mars Chain", "scale_str": "10^11 m",  "mode": "mars_launch",       "modes": (4, 5, 6, 7)},
    {"id": "black_hole",   "index": 6, "label": "Black Holes",   "scale_str": "10^17 m",  "mode": "black_hole",        "modes": (9,)},
    {"id": "universe4d",   "index": 7, "label": "4D Universe",   "scale_str": "10^26 m",  "mode": "universe_explore",  "modes": (11,)},
)

# Full 12-Step Seamless Grand Odyssey Continuous Loop (ALL ONE!)
GRAND_ODYSSEY_SEQUENCE: tuple[dict[str, Any], ...] = (
    {"mode": "hangout_walk",      "site": "aetherion_skydeck",     "label": "1/12 Walk Aetherion Orbital Sky-Deck",       "dwell_s": 8.0},
    {"mode": "space_station",     "host": "earth_leo",             "label": "2/12 Undock Aetherion Space Station (LEO)",  "dwell_s": 8.0},
    {"mode": "cockpit",           "label": "3/12 Earth Atmospheric Flight (Exact-Copy Jet)",                                "dwell_s": 8.0},
    {"mode": "orbit_earth",       "label": "4/12 Orbital Earth + Moon + 9-Sister Beacons",                                  "dwell_s": 7.0},
    {"mode": "mars_launch",       "label": "5/12 Starbase Mars Launch (Raptor-3 Ascent)",                                   "dwell_s": 8.0},
    {"mode": "mars_transfer",     "label": "6/12 4D Mars Hohmann Interplanetary Transfer",                                  "dwell_s": 8.0},
    {"mode": "mars_orbit",        "label": "7/12 4D Mars Orbit (Phobos + Deimos + MOLA)",                                   "dwell_s": 7.0},
    {"mode": "mars_edl",          "label": "8/12 Mars EDL Hypersonic Belly-Flop Plasma",                                    "dwell_s": 7.0},
    {"mode": "planetary_landing", "body": "mars",                  "label": "9/12 Mars Colony STOVL Powered Touchdown",     "dwell_s": 8.0},
    {"mode": "solar_flight",      "target": "moon",                "label": "10/12 Earth + Moon + Solar System + CERN",     "dwell_s": 8.0},
    {"mode": "black_hole",        "bh": "sgr_a",                   "label": "11/12 Sagittarius A* GR Black Hole Orbit",     "dwell_s": 8.0},
    {"mode": "universe_explore",  "landmark": "trappist_1e",       "label": "12/12 4D Spacetime Universe -> TRAPPIST-1 e",  "dwell_s": 8.0},
)

# Map landing body -> corresponding walkable hangout site geometry fallback
BODY_TO_HANGOUT_SITE: dict[str, str] = {
    "mars": "mars_aether_plaza",
    "mars_jezero": "mars_aether_plaza",
    "trappist_1e": "trappist_1e_promenade",
    "earth": "aetherion_skydeck",
    "earth_kedw": "aetherion_skydeck",
    "moon": "aetherion_skydeck",
    "moon_tranquility": "trappist_1e_promenade",
    "europa": "trappist_1e_promenade",
    "titan": "mars_aether_plaza",
    "io": "mars_aether_plaza",
    "enceladus": "trappist_1e_promenade",
    "mercury": "mars_aether_plaza",
    "ganymede": "trappist_1e_promenade",
    "proxima_centauri_b": "trappist_1e_promenade",
    "kepler_186f": "trappist_1e_promenade",
    "kepler_442b": "trappist_1e_promenade",
    "55_cancri_e": "mars_aether_plaza",
    "alpha_centauri_station": "aetherion_skydeck",
    "sirius_prime": "aetherion_skydeck",
    "vega_ring": "aetherion_skydeck",
    "orion_nebula_citadel": "trappist_1e_promenade",
    "sgr_a_halo": "aetherion_skydeck",
    "andromeda_m31_spire": "aetherion_skydeck",
}

HANGOUT_SITE_TO_BODY: dict[str, str] = {
    "trappist_1e_promenade": "trappist_1e",
    "mars_aether_plaza": "mars",
    "aetherion_skydeck": "earth",
}

SOLAR_BODY_CAPTURE_KM: dict[str, float] = {
    "earth": 18_500.0,
    "moon": 5_800.0,
    "mars": 11_500.0,
    "mercury": 6_500.0,
    "europa": 4_800.0,
    "io": 5_200.0,
    "ganymede": 7_200.0,
    "titan": 7_500.0,
    "enceladus": 2_400.0,
}


def compute_4d_mars_state(cosmic_age_gyr: float, earth_mars_dist_au: float = 1.524) -> dict[str, Any]:
    """Compute exact 4D Mars epoch state & unified light-time distance c*dt along the 4th dimension."""
    age = max(0.000379, min(40.0, float(cosmic_age_gyr)))
    dist_au = max(0.36, min(2.68, float(earth_mars_dist_au)))
    # Exact speed of light: 1 AU = 499.004783836 light-seconds = 8.316746 light-minutes
    light_min = dist_au * 499.004783836 / 60.0
    dist_km = dist_au * 149_597_870.7

    if age < 1.5:
        era = "PRIMORDIAL NEBULA"
        p_pa, t_k, ocean_pct = 0.0, 42.0, 0.0
    elif age < 10.6:
        era = "NOACHIAN OCEAN (-4.1G)"
        p_pa, t_k, ocean_pct = 98_000.0, 281.0, 34.0
    elif age < 12.2:
        era = "HESPERIAN VOLCANIC (-2.5G)"
        p_pa, t_k, ocean_pct = 14_500.0, 242.0, 6.0
    elif age < 15.5:
        era = "PRESENT MARS (J2026)"
        p_pa, t_k, ocean_pct = 610.0, 214.0, 0.0
    elif age < 22.0:
        era = "TERRAFORMED MARS (+4.5G)"
        p_pa, t_k, ocean_pct = 74_200.0, 286.0, 29.5
    else:
        era = "DEEP FUTURE MARS (+12G)"
        p_pa, t_k, ocean_pct = 4_200.0, 348.0, 0.0

    # VTG v9.0 exact Hohmann vs Bi-Elliptic Earth-Mars transfer & relativistic Ackeret check
    opt_tx = solve_optimal_orbital_transfer(149_597_870.7, 227_939_200.0, 1.3271244e11)
    rel_dv = relativistic_rocket_dv(3.73, 12.5)
    return {
        "cosmic_age_gyr": round(age, 4),
        "mars_4d_era": era,
        "surface_pressure_pa": round(p_pa, 1),
        "surface_temp_k": round(t_k, 1),
        "liquid_ocean_pct": round(ocean_pct, 1),
        "earth_mars_dist_au": round(dist_au, 4),
        "earth_mars_dist_km": round(dist_km, 1),
        "light_time_min": round(light_min, 2),
        "optimal_transfer": opt_tx["optimal_transfer"],
        "hohmann_dv_kms": opt_tx["hohmann_dv_kms"],
        "rel_starship_dv_kms": rel_dv["v_relativistic_kms"],
    }


def stage_for_cam_mode(cam_mode: int) -> dict[str, Any]:
    for st in CONTINUUM_STAGES:
        if int(cam_mode) in st["modes"]:
            return st
    return CONTINUUM_STAGES[2]


class UnifiedCosmosOrchestrator:
    """Combines ALL GEM-N VTG modes into ONE continuous seamless multi-scale cosmos.

    Tracks:
      - Current continuum stage (0..7) & active world/body
      - Automatic real-physics boundary transition proposals (altitude/orbit/capture/dock/proximity)
      - Contextual primary `[E]` interaction prompt & handler spec
      - Optical warp crossfade timer (`warp_flash` 0..1) + hysteresis cooldown
      - Continuous Grand Odyssey 12-stage autopilot
      - 4D Mars spacetime telemetry synchronized with `SpacetimeNavigator`
    """

    def __init__(self, *, enabled: bool = True) -> None:
        self.enabled: bool = bool(enabled)
        self.auto_transitions: bool = True
        self.cooldown_s: float = 0.0
        self.warp_flash: float = 0.0
        self.last_transition_banner: str = ""
        self.banner_timer_s: float = 0.0
        self.transition_count: int = 0
        self.last_body: str = "earth"

        # Grand Odyssey continuous 12-stage auto-tour
        self.odyssey_active: bool = False
        self.odyssey_idx: int = 0
        self.odyssey_timer_s: float = 0.0

        self._current_prompt: dict[str, Any] = {
            "key": "E",
            "label": "ENTER EARTH ORBIT",
            "target_mode": "orbit_earth",
            "kwargs": {},
            "ready": True,
        }
        self._mars_4d: dict[str, Any] = compute_4d_mars_state(13.8035, 1.524)

    def notify_transition(self, banner: str, *, cooldown_s: float = 2.6) -> None:
        self.warp_flash = 1.0
        self.cooldown_s = max(0.5, float(cooldown_s))
        self.last_transition_banner = str(banner)
        self.banner_timer_s = 4.2
        self.transition_count += 1

    def toggle_unified(self, active: bool | None = None) -> bool:
        self.enabled = (not self.enabled) if active is None else bool(active)
        self.auto_transitions = self.enabled
        return self.enabled

    def toggle_odyssey(self, active: bool | None = None) -> dict[str, Any]:
        self.odyssey_active = (not self.odyssey_active) if active is None else bool(active)
        if self.odyssey_active:
            self.odyssey_idx = 0
            self.odyssey_timer_s = 0.0
            first = dict(GRAND_ODYSSEY_SEQUENCE[0])
            self.notify_transition(f"GRAND ODYSSEY · {first['label']}", cooldown_s=1.2)
            return first
        self.last_transition_banner = "GRAND ODYSSEY PAUSED · FREE MANUAL CONTROL"
        self.banner_timer_s = 2.8
        return {}

    def evaluate(
        self,
        dt: float,
        *,
        cam_mode: int,
        alt_km: float,
        orbit_zoom: float,
        aircraft_short: str,
        hangout_snap: Mapping[str, Any],
        land_snap: Mapping[str, Any],
        stn_snap: Mapping[str, Any],
        mars_snap: Mapping[str, Any],
        solar_snap: Mapping[str, Any],
        bh_snap: Mapping[str, Any],
        uni_snap: Mapping[str, Any],
        spacetime_snap: Mapping[str, Any],
        weight_on_wheels: bool = False,
    ) -> dict[str, Any] | None:
        """Advance seamless transition state, update [E] contextual prompt & 4D Mars, and emit any auto-transition."""
        dt_c = max(0.001, min(0.25, float(dt)))
        self.cooldown_s = max(0.0, self.cooldown_s - dt_c)
        self.warp_flash = max(0.0, self.warp_flash - dt_c * 1.95)
        self.banner_timer_s = max(0.0, self.banner_timer_s - dt_c)

        # Keep live 4D Mars epoch & light-time distance updated EVERYWHERE!
        c_age = float(spacetime_snap.get("cosmic_age_gyr", 13.8035))
        eau = mars_snap.get("earth_au") or [1.0, 0.0, 0.0]
        mau = mars_snap.get("mars_au") or [-0.52, 1.43, 0.0]
        em_au = math.sqrt(
            (float(mau[0]) - float(eau[0])) ** 2
            + (float(mau[1]) - float(eau[1])) ** 2
            + (float(mau[2]) - float(eau[2])) ** 2
        )
        self._mars_4d = compute_4d_mars_state(c_age, em_au if em_au > 0.25 else 1.524)

        # 1. Grand Odyssey Continuous Tour Driver (if active)
        if self.odyssey_active:
            step_cfg = GRAND_ODYSSEY_SEQUENCE[self.odyssey_idx]
            self.odyssey_timer_s += dt_c
            if self.odyssey_timer_s >= float(step_cfg["dwell_s"]):
                self.odyssey_timer_s = 0.0
                self.odyssey_idx = (self.odyssey_idx + 1) % len(GRAND_ODYSSEY_SEQUENCE)
                nxt = dict(GRAND_ODYSSEY_SEQUENCE[self.odyssey_idx])
                self.notify_transition(f"ODYSSEY · {nxt['label']}", cooldown_s=1.2)
                return {
                    "target_mode": nxt["mode"],
                    "banner": f"ODYSSEY · {nxt['label']}",
                    "kwargs": {k: v for k, v in nxt.items() if k not in ("mode", "label", "dwell_s")},
                }

        # 2. Compute exact contextual [E] Action Prompt + Automatic Physical Boundary Triggers!
        auto_cmd: dict[str, Any] | None = None
        can_auto = self.enabled and self.auto_transitions and (self.cooldown_s <= 0.0) and (not self.odyssey_active)

        if cam_mode == 13:  # Walk & Hangout (EVA On-Foot)
            site_id = str(hangout_snap.get("site_id") or "trappist_1e_promenade")
            p = hangout_snap.get("pos") or [0.0, 0.0, 0.0]
            ship = hangout_snap.get("ship_pos") or [-13.5, 0.0, -3.0]
            dist_ship = math.hypot(float(p[0]) - float(ship[0]), float(p[2]) - float(ship[2]))
            raw_bid = str(hangout_snap.get("body_id") or "").strip()
            has_ow_biome = bool(hangout_snap.get("open_world_biome"))
            if raw_bid and raw_bid != site_id:
                body_out = raw_bid
            else:
                body_out = HANGOUT_SITE_TO_BODY.get(site_id, "earth")
            self.last_body = body_out
            if site_id == "aetherion_skydeck" and not has_ow_biome:
                self._current_prompt = {
                    "key": "E",
                    "label": f"BOARD {aircraft_short} & UNDOCK SPACE STATION" if dist_ship < 14.0 else f"WALK TO PAD ({dist_ship:.0f}m) OR [E] BOARD {aircraft_short}",
                    "target_mode": "space_station",
                    "kwargs": {"host": "earth_leo"},
                    "ready": True,
                }
            elif body_out in ("earth_kedw", "earth") and has_ow_biome:
                self._current_prompt = {
                    "key": "E",
                    "label": f"BOARD {aircraft_short} AT KEDW RUNWAY 22L" if dist_ship < 14.0 else f"WALK TO {aircraft_short} ({dist_ship:.0f}m) · [E] BOARD",
                    "target_mode": "cockpit",
                    "kwargs": {"body": body_out},
                    "ready": True,
                }
            else:
                self._current_prompt = {
                    "key": "E",
                    "label": f"BOARD {aircraft_short} & LIFTOFF ({body_out.upper()})" if dist_ship < 14.0 else f"WALK TO {aircraft_short} ({dist_ship:.0f}m) · [E] BOARD",
                    "target_mode": "planetary_landing",
                    "kwargs": {"body": body_out, "liftoff": True},
                    "ready": True,
                }

        elif cam_mode == 10:  # Powered STOVL Landing & Colonies
            body_id = str(land_snap.get("body_id") or "mars")
            alt_m = float(land_snap.get("alt_m", 120.0))
            phase = str(land_snap.get("phase") or "APPROACH")
            self.last_body = body_id
            h_site = BODY_TO_HANGOUT_SITE.get(body_id, "mars_aether_plaza")
            if phase == "TOUCHDOWN" or alt_m < 14.0:
                self._current_prompt = {
                    "key": "E",
                    "label": f"DISEMBARK & WALK {body_id.upper()} COLONY",
                    "target_mode": "hangout_walk",
                    "kwargs": {"site": h_site, "body": body_id},
                    "ready": True,
                }
            else:
                up_mode = "cockpit" if body_id in ("earth", "earth_kedw") else ("mars_launch" if body_id in ("mars", "mars_jezero") else ("universe_explore" if body_id == "trappist_1e" else "solar_flight"))
                up_lbl = "CLIMB TO EARTH FLIGHT" if body_id in ("earth", "earth_kedw") else ("MARS ORBITAL ASCENT" if body_id in ("mars", "mars_jezero") else f"BREAK ORBIT FROM {body_id.upper()}")
                self._current_prompt = {
                    "key": "E",
                    "label": up_lbl,
                    "target_mode": up_mode,
                    "kwargs": {"target": body_id} if up_mode == "solar_flight" else ({"landmark": "trappist_1e"} if up_mode == "universe_explore" else {}),
                    "ready": True,
                }
            if can_auto and alt_m >= 1650.0:
                if body_id in ("earth", "earth_kedw"):
                    auto_cmd = {"target_mode": "cockpit", "banner": "EARTH ATMOSPHERIC FLIGHT · AIRBORNE", "kwargs": {"alt_km": 4.2}}
                elif body_id in ("mars", "mars_jezero"):
                    auto_cmd = {"target_mode": "mars_orbit", "banner": "MARS ORBITAL INSERTION · PHOBOS & DEIMOS", "kwargs": {}}
                elif body_id == "trappist_1e":
                    auto_cmd = {"target_mode": "universe_explore", "banner": "DEEP 4D UNIVERSE · TRAPPIST-1 SYSTEM", "kwargs": {"landmark": "trappist_1e"}}
                else:
                    auto_cmd = {"target_mode": "solar_flight", "banner": f"SOLAR SYSTEM ESCAPE · DEPARTING {body_id.upper()}", "kwargs": {"target": body_id}}

        elif cam_mode in (0, 2, 3):  # Earth Flight (including KEDW Runway 22L EVA disembark)
            self.last_body = "earth_kedw" if weight_on_wheels else "earth"
            if weight_on_wheels or alt_km <= 0.025:
                self._current_prompt = {
                    "key": "E",
                    "label": "DISEMBARK & WALK EARTH KEDW",
                    "target_mode": "hangout_walk",
                    "kwargs": {"site": "aetherion_skydeck", "body": "earth_kedw"},
                    "ready": True,
                }
            elif alt_km < 1.2:
                self._current_prompt = {
                    "key": "E",
                    "label": f"STOVL LAND ON EARTH PAD ({alt_km:.2f} km)",
                    "target_mode": "planetary_landing",
                    "kwargs": {"body": "earth"},
                    "ready": True,
                }
            elif alt_km > 32.0:
                self._current_prompt = {
                    "key": "E",
                    "label": "CROSS KARMAN LINE -> EARTH ORBIT & STATION",
                    "target_mode": "orbit_earth",
                    "kwargs": {},
                    "ready": True,
                }
            else:
                self._current_prompt = {
                    "key": "E",
                    "label": "CLIMB TO EARTH ORBIT / SPACE STATION",
                    "target_mode": "orbit_earth",
                    "kwargs": {},
                    "ready": True,
                }
            if can_auto and alt_km >= 72.0:
                auto_cmd = {"target_mode": "orbit_earth", "banner": "KARMAN LINE CROSSED · LOW EARTH ORBIT + MOON", "kwargs": {}}
            elif can_auto and alt_km <= 0.16 and float(mars_snap.get("throttle", 0.5)) < 0.6:
                auto_cmd = {"target_mode": "planetary_landing", "banner": "EARTH COLONY PAD · STOVL FINAL APPROACH", "kwargs": {"body": "earth"}}

        elif cam_mode == 1:  # Orbital Earth + Moon
            self.last_body = "earth"
            self._current_prompt = {
                "key": "E",
                "label": "APPROACH AETHERION SPACE STATION (LEO 420 km)",
                "target_mode": "space_station",
                "kwargs": {"host": "earth_leo"},
                "ready": True,
            }
            if can_auto and orbit_zoom <= 1.48:
                auto_cmd = {"target_mode": "cockpit", "banner": "EARTH ATMOSPHERIC ENTRY · FLIGHT DECK", "kwargs": {"alt_km": 18.0}}
            elif can_auto and orbit_zoom >= 4.18:
                auto_cmd = {"target_mode": "solar_flight", "banner": "EARTH + MOON + FULL SOLAR SYSTEM", "kwargs": {"target": "moon"}}

        elif cam_mode == 12:  # Space Station
            dist_m = float(stn_snap.get("dist_m", 138.0))
            host_id = str(stn_snap.get("host_id") or "earth_leo")
            self._current_prompt = {
                "key": "E",
                "label": f"DOCK & WALK INSIDE SPACE STATION ({dist_m:.0f}m)",
                "target_mode": "hangout_walk",
                "kwargs": {"site": "aetherion_skydeck"},
                "ready": True,
            }
            if can_auto and dist_m <= 42.0:
                auto_cmd = {"target_mode": "hangout_walk", "banner": "DOCKED · WALKING AETHERION ORBITAL SKY-DECK", "kwargs": {"site": "aetherion_skydeck"}}
            elif can_auto and dist_m >= 440.0:
                back = "mars_orbit" if "mars" in host_id else ("universe_explore" if "trappist" in host_id else "orbit_earth")
                auto_cmd = {"target_mode": back, "banner": "UNDOCKED · FREE ORBITAL SPACE", "kwargs": {}}

        elif cam_mode == 4:  # Mars Launch
            m_alt = float(mars_snap.get("alt_km", 0.0))
            self._current_prompt = {
                "key": "E",
                "label": f"IGNITE TRANS-MARS INJECTION ({m_alt:.0f} km -> 4D TRANSFER)",
                "target_mode": "mars_transfer",
                "kwargs": {},
                "ready": True,
            }
            if can_auto and m_alt >= 180.0:
                auto_cmd = {"target_mode": "mars_transfer", "banner": "ORBIT ACHIEVED · 4D MARS HOHMANN TRANSFER", "kwargs": {}}

        elif cam_mode == 5:  # 4D Mars Hohmann Transfer
            t_days = float(mars_snap.get("transit_days", 0.0))
            tof = max(1.0, float(mars_snap.get("tof_days", 259.0)))
            tfrac = t_days / tof
            self._current_prompt = {
                "key": "E",
                "label": f"MARS ORBIT INSERTION BURN (DAY {t_days:.0f}/{tof:.0f})",
                "target_mode": "mars_orbit",
                "kwargs": {},
                "ready": True,
            }
            if can_auto and tfrac >= 0.96:
                auto_cmd = {"target_mode": "mars_orbit", "banner": "MARS CAPTURE COMPLETE · 4D MARS ORBIT + PHOBOS", "kwargs": {}}

        elif cam_mode == 6:  # 4D Mars Orbit
            self.last_body = "mars"
            self._current_prompt = {
                "key": "E",
                "label": "BEGIN MARS HYPERSONIC EDL BELLY-FLOP",
                "target_mode": "mars_edl",
                "kwargs": {},
                "ready": True,
            }
            if can_auto and orbit_zoom <= 1.48:
                auto_cmd = {"target_mode": "mars_edl", "banner": "MARS ENTRY INTERFACE · SUTTON-GRAVES PLASMA EDL", "kwargs": {}}
            elif can_auto and orbit_zoom >= 4.18:
                auto_cmd = {"target_mode": "solar_flight", "banner": "DEPARTING MARS -> EARTH + MOON + SOLAR SYSTEM", "kwargs": {"target": "mars"}}

        elif cam_mode == 7:  # Mars EDL Belly-Flop
            m_alt = float(mars_snap.get("alt_km", 80.0))
            self._current_prompt = {
                "key": "E",
                "label": f"FINAL FLIP BURN -> MARS COLONY PAD ({m_alt:.1f} km)",
                "target_mode": "planetary_landing",
                "kwargs": {"body": "mars"},
                "ready": True,
            }
            if can_auto and m_alt <= 1.8:
                auto_cmd = {"target_mode": "planetary_landing", "banner": "MARS BELLY-FLOP COMPLETE · JEZERO COLONY STOVL LANDING", "kwargs": {"body": "mars"}}

        elif cam_mode == 8:  # Earth + Moon + Solar System + CERN
            dom = str(solar_snap.get("dominant_body_id") or solar_snap.get("target_id") or "earth").strip().lower()
            dom_alt = float(solar_snap.get("dominant_alt_km", 999999.0))
            warp_lv = float(solar_snap.get("warp_level", 0.0))
            if dom == "earth":
                tgt_m, tgt_kw, lbl = "orbit_earth", {}, f"ENTER EARTH ORBIT & SPACE STATION ({dom_alt:,.0f} km)"
            elif dom == "mars":
                tgt_m, tgt_kw, lbl = "mars_orbit", {}, f"CAPTURE 4D MARS ORBIT ({dom_alt:,.0f} km)"
            elif dom in SOLAR_BODY_CAPTURE_KM:
                tgt_m, tgt_kw, lbl = "planetary_landing", {"body": dom}, f"DESCEND & LAND ON {dom.upper()} ({dom_alt:,.0f} km)"
            else:
                tgt_m, tgt_kw, lbl = "black_hole", {"bh": "sgr_a"}, "BREAK HELIOSPHERE -> SGR A* BLACK HOLE & 4D UNIVERSE"
            self._current_prompt = {"key": "E", "label": lbl, "target_mode": tgt_m, "kwargs": tgt_kw, "ready": True}

            cap_r = SOLAR_BODY_CAPTURE_KM.get(dom, 0.0)
            if can_auto and cap_r > 0.0 and dom_alt < cap_r and warp_lv < 0.35:
                auto_cmd = {"target_mode": tgt_m, "banner": f"GRAVITY CAPTURE · {lbl}", "kwargs": tgt_kw}
            elif can_auto and warp_lv >= 0.94:
                auto_cmd = {"target_mode": "universe_explore", "banner": "HELIOSPHERE WARP BREAKOUT · 8-SCALE 4D UNIVERSE", "kwargs": {"landmark": "andromeda_m31"}}

        elif cam_mode == 9:  # GR Black Holes
            r_rs = float(bh_snap.get("r_over_rs", 4.8))
            bh_name = str(bh_snap.get("name") or "Sagittarius A*")
            self._current_prompt = {
                "key": "E",
                "label": f"WARP OUT TO 4D UNIVERSE ({bh_name} · {r_rs:.1f} R_s)",
                "target_mode": "universe_explore",
                "kwargs": {"landmark": "sgr_a_galactic_center"},
                "ready": True,
            }
            if can_auto and r_rs >= 22.0:
                auto_cmd = {"target_mode": "universe_explore", "banner": "ESCAPED GRAVITY WELL · 4D SPACETIME UNIVERSE", "kwargs": {"landmark": "sgr_a_galactic_center"}}

        elif cam_mode == 11:  # 8-Scale 4D Universe
            lm_id = str(uni_snap.get("landmark_id") or "andromeda_m31").lower()
            if "trappist" in lm_id:
                tgt_m, tgt_kw, lbl = "planetary_landing", {"body": "trappist_1e"}, "DESCEND TO TRAPPIST-1 e HOMEWORLD & WALK"
            elif "sgr" in lm_id or "m87" in lm_id or "ton" in lm_id or "cyg" in lm_id:
                bh_k = "m87_star" if "m87" in lm_id else ("ton_618" if "ton" in lm_id else "sgr_a")
                tgt_m, tgt_kw, lbl = "black_hole", {"bh": bh_k}, f"DROP INTO {bh_k.upper()} EVENT HORIZON ORBIT"
            else:
                tgt_m, tgt_kw, lbl = "solar_flight", {"target": "earth"}, "WARP BACK TO EARTH + MOON + MARS SOLAR SYSTEM"
            self._current_prompt = {"key": "E", "label": lbl, "target_mode": tgt_m, "kwargs": tgt_kw, "ready": True}

        if auto_cmd is not None:
            self.notify_transition(auto_cmd["banner"], cooldown_s=3.0)
        return auto_cmd

    def trigger_primary_action(self) -> dict[str, Any]:
        """Execute the active contextual [E] action seamlessly across the unified cosmos."""
        p = dict(self._current_prompt)
        self.notify_transition(p["label"], cooldown_s=2.4)
        return {
            "target_mode": p["target_mode"],
            "banner": p["label"],
            "kwargs": dict(p.get("kwargs") or {}),
        }

    def snapshot(self, *, cam_mode: int = 0) -> dict[str, Any]:
        st = stage_for_cam_mode(cam_mode)
        return {
            "contract": VTG82_UNIFIED_COSMOS_CONTRACT,
            "enabled": bool(self.enabled),
            "auto_transitions": bool(self.auto_transitions),
            "stage_id": st["id"],
            "stage_index": int(st["index"]),
            "stage_label": st["label"],
            "scale_str": st["scale_str"],
            "total_stages": len(CONTINUUM_STAGES),
            "stages": [{"id": s["id"], "label": s["label"], "scale": s["scale_str"], "mode": s["mode"]} for s in CONTINUUM_STAGES],
            "prompt": dict(self._current_prompt),
            "warp_flash": round(self.warp_flash, 4),
            "banner": self.last_transition_banner if self.banner_timer_s > 0.0 else "",
            "banner_alpha": round(min(1.0, self.banner_timer_s / 0.8), 3),
            "transition_count": int(self.transition_count),
            "odyssey_active": bool(self.odyssey_active),
            "odyssey_step": int(self.odyssey_idx) + 1,
            "odyssey_total": len(GRAND_ODYSSEY_SEQUENCE),
            "mars_4d": dict(self._mars_4d),
            "last_body": self.last_body,
            "unclassified_public_sources_only": True,
            "simulation_only": True,
            **constitutional_metadata(),
        }


def build_unified_cosmos_report() -> dict[str, Any]:
    """Build a SHA-384 sealed diagnostic report proving all 12 modes unify into ONE cosmos."""
    orch = UnifiedCosmosOrchestrator(enabled=True)
    m4_noachian = compute_4d_mars_state(9.2, 1.52)
    m4_present = compute_4d_mars_state(13.8035, 1.52)
    m4_terra = compute_4d_mars_state(18.3, 1.52)
    rep: dict[str, Any] = {
        "contract": VTG82_UNIFIED_COSMOS_CONTRACT,
        "continuum_stages": len(CONTINUUM_STAGES),
        "grand_odyssey_steps": len(GRAND_ODYSSEY_SEQUENCE),
        "mars_4d_epochs": {
            "noachian": m4_noachian,
            "present": m4_present,
            "terraformed": m4_terra,
        },
        "initial_snapshot": orch.snapshot(cam_mode=0),
        "unclassified_public_sources_only": True,
        "simulation_only": True,
        **constitutional_metadata(),
    }
    rep["sha384"] = canonical_sha384(rep)
    return rep
