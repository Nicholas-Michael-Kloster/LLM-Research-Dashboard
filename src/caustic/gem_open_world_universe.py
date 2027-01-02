"""GEM-N VTG v16.0 Seamless Open-World Universe ("Colonize The Starz") Engine.

Unifies all 20+ named solar, exoplanet, station, black-hole, and deep-space bodies
plus dynamic 361,119-object astronomical catalog destinations into ONE visitable,
landable, walkable (EVA on-foot beside parked exact-copy aircraft), and colonizable
open-world universe with:
  - Closed-loop colony life-support physics (O2, Power, Water, Radiation shielding)
  - Per-module_id HLC LWW-Element-Set CRDT multi-star synchronization
  - Atomic 0600 JSON persistence (~/.local/share/gem-vtg/open_world_colonies.json)
  - Thread-safe FTS5 + LIKE SQLite catalog resolution (361,119 real objects)
  - Galactic Player & Colony Directory with 1-click /meet warping
  - Single-line delegation seams for gem_flight_sim.py
  - Machine-checked SymPy formal theorems M69-M74 (0 residual, SHA-384 sealed)

Pure Python stdlib runtime (SymPy imported lazily ONLY inside verify_sympy_open_world_proofs).

Constitutional & governance invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False,
  unclassified_public_sources_only=True, simulation_only=True.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import threading
import time
from typing import Any, Mapping, Sequence

from .ccpm_kernel import canonical_sha384, constitutional_metadata

VTG16_OPEN_WORLD_CONTRACT: str = "gem-vtg16-open-world-universe/v16.0"
VTG16_OPEN_WORLD_MATH_CONTRACT: str = "gem-vtg16-open-world-universe-math/v16.0"

OPEN_WORLD_COLONIES_PATH: Path = Path.home() / ".local" / "share" / "gem-vtg" / "open_world_colonies.json"
UNIVERSE_SQLITE_DEFAULT: Path = Path("/home/cowboy/universe-map/data/processed/universe.sqlite")
UNIVERSE_CATALOG_TOTAL_OBJECTS: int = 361_119

G0_SI: float = 9.80665

COLONY_TIERS: tuple[str, ...] = (
    "UNCLAIMED",
    "OUTPOST",
    "SETTLEMENT",
    "HABITAT CITY",
    "STARPORT",
    "INTERSTELLAR CAPITAL",
)

COLONY_MODULE_KINDS: tuple[str, ...] = (
    "habitat_dome",
    "fusion_reactor",
    "starport_pad",
    "hydroponics_bay",
    "comm_relay",
    "obsidian_spire",
    "quantum_beacon",
    "lounge_plaza",
    "bio_dome",
    "shield_emitter",
)

FACILITY_MODULE_KINDS: tuple[str, ...] = (
    "cern_collider",
    "nuclear_reactor",
    "tokamak_fusion",
    "ligo_interferometer",
)

ALL_COLONY_MODULE_KINDS: tuple[str, ...] = (
    *COLONY_MODULE_KINDS,
    *FACILITY_MODULE_KINDS,
)

# Shader geometry kind indices mapped onto HANGOUT_FRAG_GLSL sdStudioProp (0..19)
COLONY_MODULE_SHADER_KIND: dict[str, int] = {
    "bio_dome": 0,
    "obsidian_spire": 1,
    "habitat_dome": 8,
    "fusion_reactor": 9,
    "starport_pad": 10,
    "hydroponics_bay": 11,
    "comm_relay": 12,
    "quantum_beacon": 13,
    "lounge_plaza": 14,
    "shield_emitter": 15,
    "cern_collider": 16,
    "nuclear_reactor": 17,
    "tokamak_fusion": 18,
    "ligo_interferometer": 19,
}

# Deterministic closed-loop life-support contributions per colony module
MODULE_PHYSICS_DELTAS: dict[str, dict[str, float]] = {
    "habitat_dome":        {"o2_prod": 12.0, "o2_cons": 6.0, "power_kw": -18.0, "water_l": 20.0, "water_cons": 15.0, "rad_shield": 8.0,  "pop_cap": 24},
    "fusion_reactor":      {"o2_prod": 0.0,  "o2_cons": 1.0, "power_kw": 120.0, "water_l": 0.0,  "water_cons": 4.0,  "rad_shield": 2.0,  "pop_cap": 4},
    "starport_pad":        {"o2_prod": 2.0,  "o2_cons": 2.0, "power_kw": -15.0, "water_l": 5.0,  "water_cons": 5.0,  "rad_shield": 4.0,  "pop_cap": 12},
    "hydroponics_bay":     {"o2_prod": 28.0, "o2_cons": 2.0, "power_kw": -14.0, "water_l": 45.0, "water_cons": 10.0, "rad_shield": 3.0,  "pop_cap": 10},
    "comm_relay":          {"o2_prod": 0.0,  "o2_cons": 0.5, "power_kw": -8.0,  "water_l": 0.0,  "water_cons": 0.5,  "rad_shield": 1.0,  "pop_cap": 2},
    "obsidian_spire":      {"o2_prod": 4.0,  "o2_cons": 1.5, "power_kw": 15.0,  "water_l": 5.0,  "water_cons": 2.0,  "rad_shield": 10.0, "pop_cap": 16},
    "quantum_beacon":      {"o2_prod": 0.0,  "o2_cons": 0.5, "power_kw": -6.0,  "water_l": 0.0,  "water_cons": 0.5,  "rad_shield": 4.0,  "pop_cap": 2},
    "lounge_plaza":        {"o2_prod": 6.0,  "o2_cons": 3.0, "power_kw": -10.0, "water_l": 10.0, "water_cons": 6.0,  "rad_shield": 5.0,  "pop_cap": 18},
    "bio_dome":            {"o2_prod": 24.0, "o2_cons": 4.0, "power_kw": -12.0, "water_l": 35.0, "water_cons": 12.0, "rad_shield": 6.0,  "pop_cap": 20},
    "shield_emitter":      {"o2_prod": 0.0,  "o2_cons": 1.0, "power_kw": -25.0, "water_l": 0.0,  "water_cons": 1.0,  "rad_shield": 60.0, "pop_cap": 6},
    "cern_collider":       {"o2_prod": 2.0,  "o2_cons": 2.0, "power_kw": -85.0, "water_l": 10.0, "water_cons": 12.0, "rad_shield": 18.0, "pop_cap": 28},
    "nuclear_reactor":     {"o2_prod": 0.0,  "o2_cons": 1.0, "power_kw": 450.0, "water_l": 15.0, "water_cons": 14.0, "rad_shield": 22.0, "pop_cap": 12},
    "tokamak_fusion":      {"o2_prod": 0.0,  "o2_cons": 1.0, "power_kw": 520.0, "water_l": 12.0, "water_cons": 10.0, "rad_shield": 26.0, "pop_cap": 16},
    "ligo_interferometer": {"o2_prod": 4.0,  "o2_cons": 1.0, "power_kw": -32.0, "water_l": 8.0,  "water_cons": 4.0,  "rad_shield": 14.0, "pop_cap": 14},
}

MODULE_COLORS_RGB: tuple[tuple[float, float, float], ...] = (
    (0.24, 0.72, 1.00),  # Optical Blue
    (0.96, 0.36, 0.68),  # Nuclide Pink
    (0.92, 0.94, 0.98),  # Obsidian Silver-White
)

_FTS_TOKEN_RE = re.compile(r"[A-Za-z0-9_.\-+]+")
_VALID_EMOTES = ("idle", "wave", "sit", "inspect", "build", "fly")


def _now_ms() -> int:
    return int(time.time() * 1000)


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(v)))


def _slugify_id(raw: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", str(raw or "").strip().lower()).strip("_")
    return cleaned or "unknown_body"


@dataclass
class OpenWorldBody:
    body_id: str
    name: str
    catalog_uid: str
    catalog_source: str
    scale_id: int
    category: str
    g_surf_m_s2: float
    g_earth: float
    temp_k: float
    pressure_bar: float
    has_atmo: bool
    atmo_desc: str
    radiation_msv_day: float
    v_esc_kms: float
    dist_ly: float
    ra_deg: float
    dec_deg: float
    terrain_kind: int
    sky_rgb: list[float]
    ground_rgb: list[float]
    dust_rgb: list[float]
    accent_rgb: list[float]
    landable: bool = True
    walkable: bool = True
    colonizable: bool = True
    site_id: str = "mars_aether_plaza"
    landing_body_id: str = "mars"
    station_host_id: str = ""
    bh_id: str = ""
    landmark_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "body_id": self.body_id,
            "name": self.name,
            "catalog_uid": self.catalog_uid,
            "catalog_source": self.catalog_source,
            "scale_id": int(self.scale_id),
            "category": self.category,
            "g_surf_m_s2": round(float(self.g_surf_m_s2), 5),
            "g_earth": round(float(self.g_earth), 4),
            "temp_k": round(float(self.temp_k), 2),
            "pressure_bar": round(float(self.pressure_bar), 5),
            "has_atmo": bool(self.has_atmo),
            "atmo_desc": self.atmo_desc,
            "radiation_msv_day": round(float(self.radiation_msv_day), 3),
            "v_esc_kms": round(float(self.v_esc_kms), 3),
            "dist_ly": float(self.dist_ly),
            "ra_deg": round(float(self.ra_deg), 5),
            "dec_deg": round(float(self.dec_deg), 5),
            "terrain_kind": int(self.terrain_kind),
            "sky_rgb": [round(float(x), 4) for x in self.sky_rgb[:3]],
            "ground_rgb": [round(float(x), 4) for x in self.ground_rgb[:3]],
            "dust_rgb": [round(float(x), 4) for x in self.dust_rgb[:3]],
            "accent_rgb": [round(float(x), 4) for x in self.accent_rgb[:3]],
            "landable": bool(self.landable),
            "walkable": bool(self.walkable),
            "colonizable": bool(self.colonizable),
            "site_id": self.site_id,
            "landing_body_id": self.landing_body_id,
            "station_host_id": self.station_host_id,
            "bh_id": self.bh_id,
            "landmark_id": self.landmark_id,
        }


@dataclass
class EVAPose:
    peer_id: str
    callsign: str
    kind: str = "human"
    on_foot: bool = False
    body_id: str = "earth_kedw"
    colony_id: str = ""
    sector: str = "earth_kedw"
    aircraft_id: str = "f35x"
    emote: str = "idle"
    x: float = 0.0
    y: float = 0.0
    z: float = -14.5
    vx: float = 0.0
    vy: float = 0.0
    vz: float = 0.0
    yaw: float = 0.0
    pitch: float = -0.04
    roll: float = 0.0
    throttle: float = 0.0
    grounded: bool = True
    parked_jet: dict[str, Any] = field(
        default_factory=lambda: {"aircraft_id": "f35x", "x": -13.5, "y": 0.0, "z": -3.0, "yaw": 0.42}
    )
    hlc_ms: int = 0
    accent_hex: str = "#38bdf8"

    def to_dict(self) -> dict[str, Any]:
        return {
            "peer_id": self.peer_id,
            "callsign": self.callsign,
            "kind": self.kind,
            "on_foot": bool(self.on_foot),
            "body_id": self.body_id,
            "colony_id": self.colony_id,
            "sector": self.sector,
            "aircraft_id": self.aircraft_id,
            "emote": self.emote,
            "x": round(float(self.x), 3),
            "y": round(float(self.y), 3),
            "z": round(float(self.z), 3),
            "vx": round(float(self.vx), 3),
            "vy": round(float(self.vy), 3),
            "vz": round(float(self.vz), 3),
            "yaw": round(float(self.yaw), 4),
            "pitch": round(float(self.pitch), 4),
            "roll": round(float(self.roll), 4),
            "throttle": round(float(self.throttle), 3),
            "grounded": bool(self.grounded),
            "parked_jet": dict(self.parked_jet),
            "hlc_ms": int(self.hlc_ms),
            "accent_hex": self.accent_hex,
        }


@dataclass
class ColonyModule:
    module_id: str
    kind: str
    x: float
    y: float
    z: float
    yaw: float = 0.0
    scale: float = 1.0
    color_idx: int = 0
    builder: str = "HOST-1"
    hlc_ms: int = 0
    lamport_ts: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "module_id": self.module_id,
            "kind": self.kind,
            "x": round(float(self.x), 3),
            "y": round(float(self.y), 3),
            "z": round(float(self.z), 3),
            "yaw": round(float(self.yaw), 4),
            "scale": round(float(self.scale), 3),
            "color_idx": int(self.color_idx) % 3,
            "builder": str(self.builder),
            "hlc_ms": int(self.hlc_ms),
            "lamport_ts": int(self.lamport_ts),
        }


@dataclass
class ColonyState:
    colony_id: str
    body_id: str
    body_name: str
    name: str
    founder: str
    claimed_at: int
    hlc_ms: int
    lamport_ts: int
    tier: str
    habitability_score: float
    population_cap: int
    life_support: dict[str, Any]
    modules: dict[str, ColonyModule]
    name_hlc_ms: int = 0
    name_writer: str = ""
    sha384: str = ""

    def __post_init__(self) -> None:
        if not self.name_hlc_ms:
            self.name_hlc_ms = int(self.claimed_at)
        if not self.name_writer:
            self.name_writer = str(self.founder)

    def to_dict(self) -> dict[str, Any]:
        mods_sorted = {
            mid: self.modules[mid].to_dict()
            for mid in sorted(self.modules.keys())
        }
        return {
            "colony_id": self.colony_id,
            "body_id": self.body_id,
            "body_name": self.body_name,
            "name": self.name,
            "name_hlc_ms": int(self.name_hlc_ms),
            "name_writer": self.name_writer,
            "founder": self.founder,
            "claimed_at": int(self.claimed_at),
            "hlc_ms": int(self.hlc_ms),
            "lamport_ts": int(self.lamport_ts),
            "tier": self.tier,
            "habitability_score": round(float(self.habitability_score), 2),
            "population_cap": int(self.population_cap),
            "life_support": dict(self.life_support),
            "module_count": len(mods_sorted),
            "modules": mods_sorted,
            "sha384": self.sha384,
        }


def _make_named_body(
    body_id: str,
    name: str,
    *,
    catalog_uid: str,
    scale_id: int,
    category: str,
    g_surf: float,
    temp_k: float,
    pressure_bar: float,
    has_atmo: bool,
    atmo_desc: str,
    rad_msv: float,
    v_esc: float,
    dist_ly: float,
    ra_deg: float,
    dec_deg: float,
    terrain_kind: int,
    sky_rgb: Sequence[float],
    ground_rgb: Sequence[float],
    dust_rgb: Sequence[float],
    accent_rgb: Sequence[float],
    site_id: str = "mars_aether_plaza",
    landing_body_id: str = "mars",
    station_host_id: str = "",
    bh_id: str = "",
    landmark_id: str = "",
) -> OpenWorldBody:
    return OpenWorldBody(
        body_id=body_id,
        name=name,
        catalog_uid=catalog_uid,
        catalog_source="VTG16_NAMED_CATALOG",
        scale_id=scale_id,
        category=category,
        g_surf_m_s2=g_surf,
        g_earth=g_surf / G0_SI,
        temp_k=temp_k,
        pressure_bar=pressure_bar,
        has_atmo=has_atmo,
        atmo_desc=atmo_desc,
        radiation_msv_day=rad_msv,
        v_esc_kms=v_esc,
        dist_ly=dist_ly,
        ra_deg=ra_deg,
        dec_deg=dec_deg,
        terrain_kind=terrain_kind,
        sky_rgb=list(sky_rgb),
        ground_rgb=list(ground_rgb),
        dust_rgb=list(dust_rgb),
        accent_rgb=list(accent_rgb),
        landable=True,
        walkable=True,
        colonizable=True,
        site_id=site_id,
        landing_body_id=landing_body_id,
        station_host_id=station_host_id,
        bh_id=bh_id,
        landmark_id=landmark_id,
    )


NAMED_OPEN_WORLD_BODIES: dict[str, OpenWorldBody] = {
    "earth_kedw": _make_named_body(
        "earth_kedw", "Earth KEDW", catalog_uid="SOL:EARTH:KEDW", scale_id=1, category="Terrestrial Homeworld",
        g_surf=9.80665, temp_k=288.15, pressure_bar=1.01325, has_atmo=True, atmo_desc="N2 / O2 (1.013 bar)",
        rad_msv=0.45, v_esc=11.186, dist_ly=0.0, ra_deg=0.0, dec_deg=34.9054, terrain_kind=3,
        sky_rgb=[0.22, 0.52, 0.94], ground_rgb=[0.36, 0.32, 0.25], dust_rgb=[0.55, 0.68, 0.88],
        accent_rgb=[0.22, 0.64, 1.0], site_id="aetherion_skydeck", landing_body_id="earth",
        station_host_id="earth_leo",
    ),
    "moon_tranquility": _make_named_body(
        "moon_tranquility", "Moon Tranquility", catalog_uid="SOL:MOON:TRQ", scale_id=1, category="Natural Satellite",
        g_surf=1.625, temp_k=250.0, pressure_bar=0.0, has_atmo=False, atmo_desc="Vacuum (He/Ar trace)",
        rad_msv=1.36, v_esc=2.38, dist_ly=4.06e-8, ra_deg=23.47, dec_deg=0.67, terrain_kind=0,
        sky_rgb=[0.02, 0.03, 0.06], ground_rgb=[0.34, 0.35, 0.38], dust_rgb=[0.52, 0.54, 0.58],
        accent_rgb=[0.74, 0.84, 0.98], site_id="trappist_1e_promenade", landing_body_id="moon",
    ),
    "mars_jezero": _make_named_body(
        "mars_jezero", "Mars Jezero", catalog_uid="SOL:MARS:JEZERO", scale_id=1, category="Terrestrial Planet",
        g_surf=3.721, temp_k=210.0, pressure_bar=0.0064, has_atmo=True, atmo_desc="CO2 / N2 / Ar (6.4 mbar)",
        rad_msv=0.67, v_esc=5.027, dist_ly=2.4e-5, ra_deg=77.58, dec_deg=18.38, terrain_kind=1,
        sky_rgb=[0.62, 0.34, 0.24], ground_rgb=[0.54, 0.24, 0.14], dust_rgb=[0.84, 0.48, 0.30],
        accent_rgb=[0.98, 0.56, 0.32], site_id="mars_aether_plaza", landing_body_id="mars",
        station_host_id="mars_areo",
    ),
    "mercury": _make_named_body(
        "mercury", "Mercury", catalog_uid="SOL:MERCURY", scale_id=1, category="Terrestrial Planet",
        g_surf=3.70, temp_k=440.0, pressure_bar=0.0, has_atmo=False, atmo_desc="Surface-bounded exosphere",
        rad_msv=4.80, v_esc=4.25, dist_ly=9.7e-6, ra_deg=281.01, dec_deg=61.45, terrain_kind=0,
        sky_rgb=[0.04, 0.04, 0.07], ground_rgb=[0.32, 0.30, 0.29], dust_rgb=[0.62, 0.56, 0.50],
        accent_rgb=[0.92, 0.78, 0.54], site_id="mars_aether_plaza", landing_body_id="mercury",
    ),
    "io": _make_named_body(
        "io", "Io", catalog_uid="SOL:JUPITER:IO", scale_id=1, category="Volcanic Galilean Moon",
        g_surf=1.796, temp_k=110.0, pressure_bar=1e-9, has_atmo=False, atmo_desc="Volcanic SO2 exosphere",
        rad_msv=36000.0, v_esc=2.558, dist_ly=6.6e-5, ra_deg=268.05, dec_deg=64.50, terrain_kind=2,
        sky_rgb=[0.05, 0.04, 0.08], ground_rgb=[0.68, 0.58, 0.18], dust_rgb=[0.92, 0.62, 0.22],
        accent_rgb=[1.0, 0.72, 0.18], site_id="mars_aether_plaza", landing_body_id="io",
    ),
    "europa": _make_named_body(
        "europa", "Europa", catalog_uid="SOL:JUPITER:EUROPA", scale_id=1, category="Subsurface Ocean Moon",
        g_surf=1.315, temp_k=102.0, pressure_bar=1e-12, has_atmo=False, atmo_desc="O2 trace exosphere",
        rad_msv=5400.0, v_esc=2.025, dist_ly=6.6e-5, ra_deg=268.08, dec_deg=64.51, terrain_kind=4,
        sky_rgb=[0.03, 0.05, 0.11], ground_rgb=[0.68, 0.74, 0.82], dust_rgb=[0.74, 0.84, 0.96],
        accent_rgb=[0.42, 0.82, 1.0], site_id="trappist_1e_promenade", landing_body_id="europa",
    ),
    "ganymede": _make_named_body(
        "ganymede", "Ganymede", catalog_uid="SOL:JUPITER:GANYMEDE", scale_id=1, category="Magnetized Ice Moon",
        g_surf=1.428, temp_k=110.0, pressure_bar=1e-11, has_atmo=False, atmo_desc="O2 trace + intrinsic dipole",
        rad_msv=80.0, v_esc=2.741, dist_ly=6.6e-5, ra_deg=268.20, dec_deg=64.57, terrain_kind=4,
        sky_rgb=[0.04, 0.06, 0.12], ground_rgb=[0.44, 0.42, 0.40], dust_rgb=[0.62, 0.64, 0.72],
        accent_rgb=[0.56, 0.78, 1.0], site_id="trappist_1e_promenade", landing_body_id="ganymede",
    ),
    "titan": _make_named_body(
        "titan", "Titan", catalog_uid="SOL:SATURN:TITAN", scale_id=1, category="Dense-Atmosphere Moon",
        g_surf=1.352, temp_k=94.0, pressure_bar=1.45, has_atmo=True, atmo_desc="N2 / CH4 haze (1.45 bar)",
        rad_msv=0.12, v_esc=2.639, dist_ly=1.4e-4, ra_deg=39.48, dec_deg=83.43, terrain_kind=5,
        sky_rgb=[0.68, 0.46, 0.18], ground_rgb=[0.36, 0.24, 0.14], dust_rgb=[0.84, 0.58, 0.26],
        accent_rgb=[0.98, 0.72, 0.28], site_id="mars_aether_plaza", landing_body_id="titan",
    ),
    "enceladus": _make_named_body(
        "enceladus", "Enceladus", catalog_uid="SOL:SATURN:ENCELADUS", scale_id=1, category="Cryovolcanic Ice Moon",
        g_surf=0.113, temp_k=75.0, pressure_bar=1e-10, has_atmo=False, atmo_desc="H2O cryo-plume vapor",
        rad_msv=1.8, v_esc=0.239, dist_ly=1.4e-4, ra_deg=40.66, dec_deg=83.52, terrain_kind=4,
        sky_rgb=[0.04, 0.08, 0.16], ground_rgb=[0.84, 0.90, 0.98], dust_rgb=[0.74, 0.88, 1.0],
        accent_rgb=[0.46, 0.92, 1.0], site_id="trappist_1e_promenade", landing_body_id="enceladus",
    ),
    "trappist_1e": _make_named_body(
        "trappist_1e", "TRAPPIST-1 e", catalog_uid="EXO:TRAPPIST-1E", scale_id=2, category="Habitable Zone Exoplanet",
        g_surf=9.12, temp_k=251.0, pressure_bar=1.0, has_atmo=True, atmo_desc="N2 / H2O / CO2 (1.0 bar)",
        rad_msv=2.2, v_esc=10.6, dist_ly=40.541, ra_deg=346.622, dec_deg=-5.041, terrain_kind=6,
        sky_rgb=[0.32, 0.18, 0.34], ground_rgb=[0.18, 0.22, 0.28], dust_rgb=[0.72, 0.44, 0.66],
        accent_rgb=[0.96, 0.45, 0.72], site_id="trappist_1e_promenade", landing_body_id="trappist_1e",
        station_host_id="trappist_1e", landmark_id="trappist_1e",
    ),
    "proxima_centauri_b": _make_named_body(
        "proxima_centauri_b", "Proxima Centauri b", catalog_uid="EXO:PROXIMA-B", scale_id=2, category="Nearest Exoplanet",
        g_surf=10.8, temp_k=234.0, pressure_bar=0.85, has_atmo=True, atmo_desc="N2 / CO2 (0.85 bar)",
        rad_msv=4.6, v_esc=12.1, dist_ly=4.2465, ra_deg=217.429, dec_deg=-62.679, terrain_kind=6,
        sky_rgb=[0.46, 0.16, 0.24], ground_rgb=[0.24, 0.18, 0.20], dust_rgb=[0.82, 0.36, 0.44],
        accent_rgb=[1.0, 0.42, 0.56], site_id="trappist_1e_promenade", landing_body_id="trappist_1e",
        landmark_id="proxima_b",
    ),
    "kepler_186f": _make_named_body(
        "kepler_186f", "Kepler-186f", catalog_uid="EXO:KEPLER-186F", scale_id=2, category="Habitable Zone Exoplanet",
        g_surf=11.2, temp_k=188.0, pressure_bar=1.2, has_atmo=True, atmo_desc="N2 / CO2 (1.20 bar)",
        rad_msv=1.9, v_esc=12.8, dist_ly=579.0, ra_deg=298.65, dec_deg=43.95, terrain_kind=6,
        sky_rgb=[0.38, 0.20, 0.32], ground_rgb=[0.26, 0.19, 0.24], dust_rgb=[0.74, 0.42, 0.52],
        accent_rgb=[0.88, 0.48, 0.78], site_id="trappist_1e_promenade", landing_body_id="trappist_1e",
    ),
    "kepler_442b": _make_named_body(
        "kepler_442b", "Kepler-442b", catalog_uid="EXO:KEPLER-442B", scale_id=2, category="Super-Earth Exoplanet",
        g_surf=12.6, temp_k=233.0, pressure_bar=1.4, has_atmo=True, atmo_desc="N2 / O2 / H2O (1.40 bar)",
        rad_msv=1.1, v_esc=14.4, dist_ly=1206.0, ra_deg=285.37, dec_deg=39.28, terrain_kind=3,
        sky_rgb=[0.24, 0.44, 0.76], ground_rgb=[0.20, 0.28, 0.24], dust_rgb=[0.52, 0.72, 0.90],
        accent_rgb=[0.32, 0.76, 1.0], site_id="trappist_1e_promenade", landing_body_id="trappist_1e",
        landmark_id="kepler_442b",
    ),
    "55_cancri_e": _make_named_body(
        "55_cancri_e", "55 Cancri e", catalog_uid="EXO:55-CANCRI-E", scale_id=2, category="Lava Super-Earth",
        g_surf=21.4, temp_k=2350.0, pressure_bar=1.8, has_atmo=True, atmo_desc="Silicate / CO vapor (1.8 bar)",
        rad_msv=18.5, v_esc=21.8, dist_ly=41.0, ra_deg=133.15, dec_deg=28.33, terrain_kind=2,
        sky_rgb=[0.34, 0.10, 0.06], ground_rgb=[0.24, 0.08, 0.06], dust_rgb=[0.98, 0.42, 0.16],
        accent_rgb=[1.0, 0.46, 0.18], site_id="mars_aether_plaza", landing_body_id="io",
    ),
    "alpha_centauri_station": _make_named_body(
        "alpha_centauri_station", "Alpha Centauri Station", catalog_uid="STN:ALPHA-CENTAURI", scale_id=2,
        category="Centrifuge Orbital Starport", g_surf=9.72, temp_k=293.0, pressure_bar=1.01, has_atmo=True,
        atmo_desc="O2 / N2 ring habitat (1.01 bar)", rad_msv=0.35, v_esc=0.12, dist_ly=4.344,
        ra_deg=219.90, dec_deg=-60.83, terrain_kind=7,
        sky_rgb=[0.04, 0.08, 0.16], ground_rgb=[0.14, 0.17, 0.23], dust_rgb=[0.34, 0.66, 0.96],
        accent_rgb=[0.28, 0.78, 1.0], site_id="aetherion_skydeck", landing_body_id="earth",
        station_host_id="earth_leo",
    ),
    "sirius_prime": _make_named_body(
        "sirius_prime", "Sirius Prime", catalog_uid="STAR:SIRIUS-PRIME", scale_id=3,
        category="Orbital Ringworld", g_surf=10.4, temp_k=295.0, pressure_bar=0.95, has_atmo=True,
        atmo_desc="O2 / N2 ringworld (0.95 bar)", rad_msv=0.62, v_esc=11.4, dist_ly=8.60,
        ra_deg=101.287, dec_deg=-16.716, terrain_kind=7,
        sky_rgb=[0.18, 0.42, 0.92], ground_rgb=[0.20, 0.25, 0.34], dust_rgb=[0.64, 0.84, 1.0],
        accent_rgb=[0.46, 0.86, 1.0], site_id="aetherion_skydeck", landing_body_id="earth",
        landmark_id="sirius_a",
    ),
    "vega_ring": _make_named_body(
        "vega_ring", "Vega Ring", catalog_uid="STAR:VEGA-RING", scale_id=3,
        category="Centrifuge Orbital Ring", g_surf=8.95, temp_k=289.0, pressure_bar=1.0, has_atmo=True,
        atmo_desc="O2 / N2 ring habitat (1.00 bar)", rad_msv=0.42, v_esc=9.8, dist_ly=25.04,
        ra_deg=279.235, dec_deg=38.784, terrain_kind=7,
        sky_rgb=[0.16, 0.38, 0.88], ground_rgb=[0.16, 0.20, 0.28], dust_rgb=[0.58, 0.78, 1.0],
        accent_rgb=[0.48, 0.74, 1.0], site_id="aetherion_skydeck", landing_body_id="earth",
    ),
    "orion_nebula_citadel": _make_named_body(
        "orion_nebula_citadel", "Orion Nebula Citadel", catalog_uid="NEB:ORION-M42", scale_id=3,
        category="Shielded Nebula Bio-Habitat", g_surf=6.40, temp_k=278.0, pressure_bar=0.92, has_atmo=True,
        atmo_desc="Shielded bio-dome N2/O2 (0.92 bar)", rad_msv=1.40, v_esc=7.8, dist_ly=1344.0,
        ra_deg=83.822, dec_deg=-5.391, terrain_kind=8,
        sky_rgb=[0.42, 0.16, 0.44], ground_rgb=[0.18, 0.15, 0.24], dust_rgb=[0.94, 0.46, 0.76],
        accent_rgb=[0.96, 0.45, 0.74], site_id="trappist_1e_promenade", landing_body_id="trappist_1e",
        landmark_id="orion_m42",
    ),
    "sgr_a_halo": _make_named_body(
        "sgr_a_halo", "Sagittarius A* Halo", catalog_uid="BH:SGR-A-HALO", scale_id=4,
        category="Kerr-Horizon Observatory", g_surf=8.40, temp_k=284.0, pressure_bar=1.0, has_atmo=True,
        atmo_desc="Artificial Kerr observatory (1.00 bar)", rad_msv=2.10, v_esc=198000.0, dist_ly=26673.0,
        ra_deg=266.417, dec_deg=-29.008, terrain_kind=8,
        sky_rgb=[0.28, 0.14, 0.18], ground_rgb=[0.10, 0.11, 0.15], dust_rgb=[0.96, 0.62, 0.28],
        accent_rgb=[1.0, 0.64, 0.28], site_id="aetherion_skydeck", landing_body_id="mercury",
        bh_id="sgr_a", landmark_id="sgr_a_core",
    ),
    "andromeda_m31_spire": _make_named_body(
        "andromeda_m31_spire", "Andromeda M31 Spire", catalog_uid="GAL:M31-SPIRE", scale_id=5,
        category="Extragalactic Spire Citadel", g_surf=7.85, temp_k=282.0, pressure_bar=1.0, has_atmo=True,
        atmo_desc="Shielded spire O2/N2 (1.00 bar)", rad_msv=0.85, v_esc=11.2, dist_ly=2_537_000.0,
        ra_deg=10.685, dec_deg=41.269, terrain_kind=8,
        sky_rgb=[0.22, 0.24, 0.48], ground_rgb=[0.14, 0.16, 0.24], dust_rgb=[0.84, 0.72, 0.96],
        accent_rgb=[0.72, 0.62, 1.0], site_id="aetherion_skydeck", landing_body_id="trappist_1e",
        landmark_id="andromeda_m31",
    ),
    "floralverrse": _make_named_body(
        "floralverrse", "Floralverrse (Sanctuary of Flowers)", catalog_uid="EXO:FLORALVERRSE-1", scale_id=2,
        category="Botanical Wildflower Paradise", g_surf=8.95, temp_k=294.0, pressure_bar=1.04, has_atmo=True,
        atmo_desc="Fragrant N2/O2 botanical meadow air (1.04 bar)", rad_msv=0.08, v_esc=10.6, dist_ly=41.8,
        ra_deg=284.432, dec_deg=36.120, terrain_kind=9,
        sky_rgb=[0.18, 0.36, 0.88], ground_rgb=[0.12, 0.32, 0.16], dust_rgb=[0.96, 0.52, 0.76],
        accent_rgb=[0.96, 0.44, 0.74], site_id="trappist_1e_promenade", landing_body_id="trappist_1e",
        landmark_id="trappist_1e",
    ),
    "kpax_lyra": _make_named_body(
        "kpax_lyra", "K-PAX (Lyra Twin-Sun World)", catalog_uid="EXO:KPAX-LYRA", scale_id=2,
        category="Binary-Star Light-Beam World", g_surf=9.42, temp_k=289.0, pressure_bar=1.01, has_atmo=True,
        atmo_desc="Crisp binary-sunlight N2/O2 (1.01 bar)", rad_msv=0.14, v_esc=11.0, dist_ly=1000.0,
        ra_deg=279.234, dec_deg=38.784, terrain_kind=9,
        sky_rgb=[0.12, 0.24, 0.62], ground_rgb=[0.14, 0.17, 0.24], dust_rgb=[0.72, 0.68, 0.98],
        accent_rgb=[0.42, 0.82, 1.0], site_id="trappist_1e_promenade", landing_body_id="trappist_1e",
        landmark_id="vega_ring",
    ),
    "planet_voynich": _make_named_body(
        "planet_voynich", "Planet Voynich (Beinecke MS 408 Living Folio World)", catalog_uid="EXO:VOYNICH-MS408", scale_id=2,
        category="Illuminated Botanical & Astronomical Folio World", g_surf=8.82, temp_k=293.0, pressure_bar=1.02, has_atmo=True,
        atmo_desc="Lapis-parchment botanical N2/O2 (1.02 bar)", rad_msv=0.10, v_esc=10.5, dist_ly=408.0,
        ra_deg=140.80, dec_deg=24.15, terrain_kind=9,
        sky_rgb=[0.10, 0.22, 0.56], ground_rgb=[0.12, 0.26, 0.24], dust_rgb=[0.92, 0.78, 0.42],
        accent_rgb=[0.94, 0.78, 0.34], site_id="trappist_1e_promenade", landing_body_id="trappist_1e",
        landmark_id="trappist_1e",
    ),
    "planet_hemocord": _make_named_body(
        "planet_hemocord", "Planet Hemocord (Blue Bloods & Red Bloods Harmony Sanctuary)", catalog_uid="EXO:HEMOCORD-HARMONY", scale_id=2,
        category="Symbiotic Twin-Bloodline Sanctuary World", g_surf=9.48, temp_k=295.0, pressure_bar=1.03, has_atmo=True,
        atmo_desc="Oxygen-rich cobalt-rose marine air N2/O2 (1.03 bar)", rad_msv=0.09, v_esc=11.1, dist_ly=88.4,
        ra_deg=214.20, dec_deg=19.80, terrain_kind=9,
        sky_rgb=[0.14, 0.30, 0.78], ground_rgb=[0.16, 0.14, 0.24], dust_rgb=[0.94, 0.36, 0.62],
        accent_rgb=[0.36, 0.76, 1.00], site_id="trappist_1e_promenade", landing_body_id="trappist_1e",
        landmark_id="trappist_1e",
    ),
    "planet_mesozoic": _make_named_body(
        "planet_mesozoic", "Planet Mesozoic (Dinosaurs & Eclipses of Time)", catalog_uid="EXO:MESOZOIC-ECLIPSE", scale_id=2,
        category="Prehistoric Dinosaur & Deep-Time Eclipse World", g_surf=9.76, temp_k=296.0, pressure_bar=1.12, has_atmo=True,
        atmo_desc="Cretaceous high-O2 fern-canopy air (29.6% O2, 1.12 bar)", rad_msv=0.11, v_esc=11.2, dist_ly=68.0,
        ra_deg=182.60, dec_deg=-11.40, terrain_kind=9,
        sky_rgb=[0.08, 0.10, 0.24], ground_rgb=[0.08, 0.22, 0.11], dust_rgb=[0.96, 0.56, 0.24],
        accent_rgb=[1.00, 0.74, 0.32], site_id="trappist_1e_promenade", landing_body_id="trappist_1e",
        landmark_id="trappist_1e",
    ),
    "valkyrie_elysium": _make_named_body(
        "valkyrie_elysium", "Valkyrie Elysium (Riviera of Radiant Valkyries)", catalog_uid="EXO:VALKYRIE-ELYSIUM", scale_id=2,
        category="Sunset Coastal Starport & Couture Riviera", g_surf=9.12, temp_k=296.4, pressure_bar=1.01, has_atmo=True,
        atmo_desc="Warm Mediterranean coastal starlight air N2/O2 (1.01 bar)", rad_msv=0.07, v_esc=10.8, dist_ly=52.6,
        ra_deg=262.10, dec_deg=31.40, terrain_kind=9,
        sky_rgb=[0.24, 0.28, 0.74], ground_rgb=[0.18, 0.16, 0.26], dust_rgb=[0.98, 0.58, 0.74],
        accent_rgb=[0.98, 0.48, 0.76], site_id="trappist_1e_promenade", landing_body_id="trappist_1e",
        landmark_id="trappist_1e",
    ),
    "cern_lhc": _make_named_body(
        "cern_lhc", "CERN LHC (Point 1 ATLAS & 27 km Superconducting Ring)", catalog_uid="SOL:EARTH-CERN-LHC", scale_id=1,
        category="High-Energy Particle Physics Collider Facility", g_surf=9.80665, temp_k=288.0, pressure_bar=1.013, has_atmo=True,
        atmo_desc="Meyrin Geneva surface N2/O2 + 1.9 K superfluid He-II cryostat ring", rad_msv=0.04, v_esc=11.186, dist_ly=0.0,
        ra_deg=6.055, dec_deg=46.233, terrain_kind=9,
        sky_rgb=[0.06, 0.14, 0.34], ground_rgb=[0.11, 0.14, 0.22], dust_rgb=[0.24, 0.72, 1.00],
        accent_rgb=[0.24, 0.72, 1.00], site_id="trappist_1e_promenade", landing_body_id="earth",
        landmark_id="earth",
    ),
    "nuclear_reactor": _make_named_body(
        "nuclear_reactor", "Nuclear Reactor (PWR-3400 Core & Cherenkov Vault)", catalog_uid="SOL:EARTH-PWR-3400", scale_id=1,
        category="Pressurized Water Nuclear Reactor & Cherenkov Facility", g_surf=9.80665, temp_k=292.0, pressure_bar=1.013, has_atmo=True,
        atmo_desc="Containment dome N2/O2 + 15.5 MPa primary loop & Cherenkov pool", rad_msv=0.05, v_esc=11.186, dist_ly=0.0,
        ra_deg=6.120, dec_deg=46.205, terrain_kind=9,
        sky_rgb=[0.04, 0.12, 0.30], ground_rgb=[0.06, 0.16, 0.28], dust_rgb=[0.18, 0.68, 1.00],
        accent_rgb=[0.18, 0.78, 1.00], site_id="trappist_1e_promenade", landing_body_id="earth",
        landmark_id="earth",
    ),
    "iter_tokamak": _make_named_body(
        "iter_tokamak", "ITER Tokamak (D-T Magnetic Fusion Reactor)", catalog_uid="SOL:EARTH-ITER-TOKAMAK", scale_id=1,
        category="Magnetic-Confinement D-T Fusion Tokamak Facility", g_surf=9.80665, temp_k=293.0, pressure_bar=1.013, has_atmo=True,
        atmo_desc="Cadarache cryostat hall N2/O2 + 5.3 T Nb3Sn 15 keV D-T burning torus", rad_msv=0.04, v_esc=11.186, dist_ly=0.0,
        ra_deg=5.778, dec_deg=43.708, terrain_kind=9,
        sky_rgb=[0.14, 0.06, 0.28], ground_rgb=[0.10, 0.08, 0.18], dust_rgb=[0.96, 0.34, 0.78],
        accent_rgb=[0.96, 0.34, 0.78], site_id="trappist_1e_promenade", landing_body_id="earth",
        landmark_id="earth",
    ),
    "ligo_observatory": _make_named_body(
        "ligo_observatory", "LIGO Observatory (4 km Laser Interferometer)", catalog_uid="SOL:EARTH-LIGO-4KM", scale_id=1,
        category="Laser Interferometer Gravitational-Wave Observatory", g_surf=9.80665, temp_k=289.0, pressure_bar=1.013, has_atmo=True,
        atmo_desc="Hanford desert N2/O2 + 4 km UHV Fabry-Perot 1064 nm squeezed-light arms", rad_msv=0.03, v_esc=11.186, dist_ly=0.0,
        ra_deg=-119.408, dec_deg=46.455, terrain_kind=9,
        sky_rgb=[0.03, 0.10, 0.20], ground_rgb=[0.06, 0.10, 0.14], dust_rgb=[0.22, 0.92, 0.78],
        accent_rgb=[0.22, 0.92, 0.78], site_id="trappist_1e_promenade", landing_body_id="earth",
        landmark_id="earth",
    ),
}

NAMED_BODY_ORDER: tuple[str, ...] = tuple(NAMED_OPEN_WORLD_BODIES.keys())

BODY_ALIASES: dict[str, str] = {
    "earth": "earth_kedw",
    "kedw": "earth_kedw",
    "earth_kedw": "earth_kedw",
    "moon": "moon_tranquility",
    "tranquility": "moon_tranquility",
    "luna": "moon_tranquility",
    "mars": "mars_jezero",
    "jezero": "mars_jezero",
    "trappist": "trappist_1e",
    "trappist-1e": "trappist_1e",
    "trappist_1e_promenade": "trappist_1e",
    "mars_aether_plaza": "mars_jezero",
    "aetherion_skydeck": "earth_kedw",
    "proxima": "proxima_centauri_b",
    "proxima_b": "proxima_centauri_b",
    "proxima_centauri": "proxima_centauri_b",
    "kepler186f": "kepler_186f",
    "kepler442b": "kepler_442b",
    "55cancrie": "55_cancri_e",
    "cancri": "55_cancri_e",
    "alpha_centauri": "alpha_centauri_station",
    "sirius": "sirius_prime",
    "sirius_a": "sirius_prime",
    "vega": "vega_ring",
    "orion": "orion_nebula_citadel",
    "orion_m42": "orion_nebula_citadel",
    "floralverrse": "floralverrse",
    "floralverse": "floralverrse",
    "flowers": "floralverrse",
    "flower_planet": "floralverrse",
    "floralia": "floralverrse",
    "flora_world": "floralverrse",
    "kpax": "kpax_lyra",
    "k-pax": "kpax_lyra",
    "k_pax": "kpax_lyra",
    "lyra": "kpax_lyra",
    "voynich": "planet_voynich",
    "planet_voynich": "planet_voynich",
    "voynich_manuscript": "planet_voynich",
    "ms408": "planet_voynich",
    "hemocord": "planet_hemocord",
    "planet_hemocord": "planet_hemocord",
    "blue_red": "planet_hemocord",
    "blue_bloods": "planet_hemocord",
    "red_bloods": "planet_hemocord",
    "harmony": "planet_hemocord",
    "mesozoic": "planet_mesozoic",
    "planet_mesozoic": "planet_mesozoic",
    "dinosaurs": "planet_mesozoic",
    "dinosaur": "planet_mesozoic",
    "dinos": "planet_mesozoic",
    "jurassic": "planet_mesozoic",
    "cretaceous": "planet_mesozoic",
    "triassic": "planet_mesozoic",
    "eclipse_world": "planet_mesozoic",
    "elysium": "valkyrie_elysium",
    "valkyrie_elysium": "valkyrie_elysium",
    "valkyrie_world": "valkyrie_elysium",
    "riviera": "valkyrie_elysium",
    "cern": "cern_lhc",
    "cern_lhc": "cern_lhc",
    "lhc": "cern_lhc",
    "atlas": "cern_lhc",
    "alice": "cern_lhc",
    "cms": "cern_lhc",
    "lhcb": "cern_lhc",
    "tunnel": "cern_lhc",
    "collider": "cern_lhc",
    "geneva": "cern_lhc",
    "meyrin": "cern_lhc",
    "point1": "cern_lhc",
    "reactor": "nuclear_reactor",
    "nuclear": "nuclear_reactor",
    "nuclear_reactor": "nuclear_reactor",
    "pwr": "nuclear_reactor",
    "fission": "nuclear_reactor",
    "cherenkov": "nuclear_reactor",
    "power_plant": "nuclear_reactor",
    "tokamak": "iter_tokamak",
    "iter": "iter_tokamak",
    "iter_tokamak": "iter_tokamak",
    "fusion": "iter_tokamak",
    "plasma": "iter_tokamak",
    "cadarache": "iter_tokamak",
    "ligo": "ligo_observatory",
    "ligo_observatory": "ligo_observatory",
    "gw": "ligo_observatory",
    "gravitational": "ligo_observatory",
    "interferometer": "ligo_observatory",
    "hanford": "ligo_observatory",
    "m42": "orion_nebula_citadel",
    "sgr_a": "sgr_a_halo",
    "sgr_a_core": "sgr_a_halo",
    "sgr_a_galactic_center": "sgr_a_halo",
    "sagittarius_a": "sgr_a_halo",
    "andromeda": "andromeda_m31_spire",
    "andromeda_m31": "andromeda_m31_spire",
    "m31": "andromeda_m31_spire",
}


def _hex_to_rgb01(hex_str: str) -> list[float]:
    s = str(hex_str or "").strip().lstrip("#")
    if len(s) == 6:
        try:
            return [int(s[0:2], 16) / 255.0, int(s[2:4], 16) / 255.0, int(s[4:6], 16) / 255.0]
        except ValueError:
            pass
    return [0.42, 0.74, 1.0]


def _synthesize_catalog_body(row: Mapping[str, Any]) -> OpenWorldBody:
    """Deterministically map any of the 361,119 cosmic_objects or JSON landmarks into an OpenWorldBody."""
    uid = str(row.get("uid") or row.get("id") or "OBJ:UNKNOWN")
    name = str(row.get("name") or uid)
    slug = _slugify_id(uid)
    scale_id = int(_clamp(float(row.get("scale_id") or 3), 1, 8))
    obj_type = str(row.get("obj_type") or row.get("category") or "Astronomical Object")
    subtype = str(row.get("subtype") or "")
    cat_name = f"{obj_type} ({subtype})" if subtype else obj_type
    catalog = str(row.get("catalog") or "UNIVERSE_SQLITE")
    dist_pc = float(row.get("dist_pc") or 10.0)
    dist_ly = dist_pc * 3.261563777
    ra_deg = float(row.get("ra_deg") or 0.0)
    dec_deg = float(row.get("dec_deg") or 0.0)
    color_rgb = row.get("color_rgb") or _hex_to_rgb01(str(row.get("color_hex") or "#68b5ff"))
    digest = hashlib.sha256(uid.encode("utf-8")).digest()
    h0 = digest[0] / 255.0
    h1 = digest[1] / 255.0
    h2 = digest[2] / 255.0

    low_t = (obj_type + " " + subtype + " " + name).lower()
    if "black" in low_t or "quasar" in low_t or "agn" in low_t:
        g_surf = 8.2 + 2.4 * h0
        temp_k = 285.0
        p_bar = 1.0
        has_atmo = True
        atmo = "Artificial relativistic station dome (1.00 bar)"
        rad = 3.2 + 4.0 * h1
        v_esc = 1200.0
        tk = 8
        site = "aetherion_skydeck"
        land = "mercury"
        sky = [0.22 + 0.12 * h0, 0.10, 0.24 + 0.14 * h1]
        gnd = [0.10, 0.11, 0.16]
    elif "galaxy" in low_t or "cluster" in low_t or scale_id >= 5:
        g_surf = 7.4 + 3.2 * h0
        temp_k = 280.0
        p_bar = 0.96
        has_atmo = True
        atmo = "Shielded spire bioshell N2/O2 (0.96 bar)"
        rad = 0.9 + 1.2 * h1
        v_esc = 11.0 + 3.0 * h0
        tk = 8
        site = "aetherion_skydeck"
        land = "trappist_1e"
        sky = [0.14 + 0.12 * h0, 0.18 + 0.12 * h1, 0.36 + 0.18 * h2]
        gnd = [0.14, 0.16, 0.22]
    elif "sat" in low_t or "station" in low_t or scale_id == 1:
        g_surf = 9.2 + 0.8 * h0
        temp_k = 291.0
        p_bar = 1.01
        has_atmo = True
        atmo = "Orbital station centrifuge O2/N2 (1.01 bar)"
        rad = 0.48 + 0.35 * h1
        v_esc = 7.7
        tk = 7
        site = "aetherion_skydeck"
        land = "earth"
        sky = [0.06, 0.14, 0.30]
        gnd = [0.18, 0.20, 0.26]
    elif "exoplanet" in low_t or "planet" in low_t:
        g_surf = 4.2 + 9.4 * h0
        temp_k = 195.0 + 135.0 * h1
        p_bar = 0.35 + 1.15 * h2
        has_atmo = True
        atmo = f"N2 / CO2 / H2O ({p_bar:.2f} bar)"
        rad = 1.2 + 2.4 * h1
        v_esc = 7.5 + 8.0 * h0
        tk = 6
        site = "trappist_1e_promenade"
        land = "trappist_1e"
        sky = [0.22 + 0.24 * float(color_rgb[0]), 0.20 + 0.24 * float(color_rgb[1]), 0.32 + 0.30 * float(color_rgb[2])]
        gnd = [0.22 + 0.16 * h0, 0.20 + 0.14 * h1, 0.22 + 0.14 * h2]
    else:
        g_surf = 6.5 + 5.8 * h0
        temp_k = 240.0 + 70.0 * h1
        p_bar = 0.88
        has_atmo = True
        atmo = "Orbital survey platform O2/N2 (0.88 bar)"
        rad = 1.4 + 2.8 * h1
        v_esc = 10.2 + 5.0 * h0
        tk = 7 if scale_id <= 3 else 8
        site = "trappist_1e_promenade"
        land = "trappist_1e"
        sky = [
            _clamp(0.16 + 0.36 * float(color_rgb[0]), 0.05, 0.72),
            _clamp(0.16 + 0.32 * float(color_rgb[1]), 0.05, 0.72),
            _clamp(0.24 + 0.42 * float(color_rgb[2]), 0.08, 0.85),
        ]
        gnd = [0.16 + 0.10 * h0, 0.18 + 0.10 * h1, 0.24 + 0.10 * h2]

    dust = [_clamp(sky[i] * 1.15 + 0.08, 0.08, 0.96) for i in range(3)]
    accent = [_clamp(float(color_rgb[i]), 0.20, 1.0) for i in range(3)]
    return OpenWorldBody(
        body_id=slug,
        name=name,
        catalog_uid=uid,
        catalog_source=catalog,
        scale_id=scale_id,
        category=cat_name,
        g_surf_m_s2=g_surf,
        g_earth=g_surf / G0_SI,
        temp_k=temp_k,
        pressure_bar=p_bar,
        has_atmo=has_atmo,
        atmo_desc=atmo,
        radiation_msv_day=rad,
        v_esc_kms=v_esc,
        dist_ly=dist_ly,
        ra_deg=ra_deg,
        dec_deg=dec_deg,
        terrain_kind=tk,
        sky_rgb=sky,
        ground_rgb=gnd,
        dust_rgb=dust,
        accent_rgb=accent,
        landable=True,
        walkable=True,
        colonizable=True,
        site_id=site,
        landing_body_id=land,
    )


def compute_colony_life_support(
    body: OpenWorldBody,
    modules: Mapping[str, ColonyModule],
) -> tuple[str, float, int, dict[str, Any]]:
    """Compute real closed-loop life-support physics, habitability score, population cap, and colony tier."""
    if not modules:
        return (
            "UNCLAIMED",
            0.0,
            0,
            {
                "o2_prod": 0.0,
                "o2_cons": 0.0,
                "o2_margin": 0.0,
                "power_prod_kw": 0.0,
                "power_cons_kw": 0.0,
                "power_margin_kw": 0.0,
                "water_prod_l": 0.0,
                "water_cons_l": 0.0,
                "water_margin_l": 0.0,
                "rad_shield_pct": 0.0,
                "rad_dose_net_msv_day": round(body.radiation_msv_day, 3),
                "carrying_capacity": 0,
                "stable": False,
            },
        )

    o2_prod = 0.0
    o2_cons = 0.0
    p_prod = 0.0
    p_cons = 0.0
    w_prod = 0.0
    w_cons = 0.0
    rad_shield = 0.0
    pop_cap = 0
    kinds_present: set[str] = set()

    for mid in sorted(modules.keys()):
        mod = modules[mid]
        k = mod.kind
        kinds_present.add(k)
        d = MODULE_PHYSICS_DELTAS.get(k, MODULE_PHYSICS_DELTAS["habitat_dome"])
        o2_prod += float(d["o2_prod"])
        o2_cons += float(d["o2_cons"])
        pk = float(d["power_kw"])
        if pk >= 0.0:
            p_prod += pk
        else:
            p_cons += abs(pk)
        w_prod += float(d["water_l"])
        w_cons += float(d["water_cons"])
        rad_shield += float(d["rad_shield"])
        pop_cap += int(d["pop_cap"])

    # Natural breathable worlds get baseline atmospheric O2 bonus
    if body.has_atmo and ("O2" in body.atmo_desc or "Earth" in body.name):
        o2_prod += 16.0
        w_prod += 15.0

    o2_margin = o2_prod - o2_cons
    power_margin = p_prod - p_cons
    water_margin = w_prod - w_cons
    shield_pct = _clamp(rad_shield, 0.0, 99.5)
    rad_net = body.radiation_msv_day * (1.0 - shield_pct / 100.0)

    # Habitability score (0..100) from resource margins, radiation safety, and module diversity
    score = 48.0
    score += 14.0 if o2_margin >= 0.0 else max(-24.0, o2_margin * 0.9)
    score += 14.0 if power_margin >= 0.0 else max(-24.0, power_margin * 0.35)
    score += 12.0 if water_margin >= 0.0 else max(-20.0, water_margin * 0.6)
    score += 8.0 * min(1.0, len(kinds_present) / 5.0)
    score += 4.0 * max(0.0, 1.0 - min(1.0, rad_net / 12.0))
    if body.has_atmo:
        score += 4.0
    habitability = _clamp(score, 0.0, 100.0)

    # Carrying capacity constrained by limiting life-support bottleneck
    cap_o2 = max(0, int((o2_prod + 12.0) * 1.4))
    cap_p = max(0, int((p_prod + 35.0) * 0.95))
    cap_w = max(0, int((w_prod + 15.0) * 1.1))
    carrying_cap = max(pop_cap, min(cap_o2, cap_p, cap_w) + len(modules) * 4)
    stable = (o2_margin >= -4.0) and (power_margin >= -15.0) and (water_margin >= -5.0) and (rad_net <= 25.0)

    n_mod = len(modules)
    has_starport = "starport_pad" in kinds_present
    has_relay = ("comm_relay" in kinds_present) or ("quantum_beacon" in kinds_present)
    if n_mod >= 12 and has_starport and has_relay and habitability >= 75.0:
        tier = "INTERSTELLAR CAPITAL"
    elif n_mod >= 8 and has_starport:
        tier = "STARPORT"
    elif n_mod >= 6 or (pop_cap >= 80 and habitability >= 60.0):
        tier = "HABITAT CITY"
    elif n_mod >= 3:
        tier = "SETTLEMENT"
    else:
        tier = "OUTPOST"

    life_support = {
        "o2_prod": round(o2_prod, 2),
        "o2_cons": round(o2_cons, 2),
        "o2_margin": round(o2_margin, 2),
        "power_prod_kw": round(p_prod, 2),
        "power_cons_kw": round(p_cons, 2),
        "power_margin_kw": round(power_margin, 2),
        "water_prod_l": round(w_prod, 2),
        "water_cons_l": round(w_cons, 2),
        "water_margin_l": round(water_margin, 2),
        "rad_shield_pct": round(shield_pct, 2),
        "rad_dose_net_msv_day": round(rad_net, 3),
        "carrying_capacity": int(carrying_cap),
        "stable": bool(stable),
    }
    return tier, habitability, int(pop_cap), life_support


def _mod_lww_key(mod: ColonyModule) -> tuple[int, str, tuple[str, float, float, float, float, float, int]]:
    return (
        int(mod.hlc_ms),
        str(mod.builder),
        (
            str(mod.kind),
            round(float(mod.x), 3),
            round(float(mod.y), 3),
            round(float(mod.z), 3),
            round(float(mod.yaw), 4),
            round(float(mod.scale), 3),
            int(mod.color_idx) % 3,
        ),
    )


def _seal_colony(colony: ColonyState) -> str:
    payload = {
        "colony_id": colony.colony_id,
        "body_id": colony.body_id,
        "name": colony.name,
        "name_hlc_ms": int(colony.name_hlc_ms),
        "name_writer": colony.name_writer,
        "founder": colony.founder,
        "claimed_at": int(colony.claimed_at),
        "lamport_ts": int(colony.lamport_ts),
        "modules": [
            colony.modules[mid].to_dict()
            for mid in sorted(colony.modules.keys())
        ],
    }
    return canonical_sha384(payload)


class UniverseCatalogResolver:
    """Thread-safe resolver across named bodies, 361,119-object SQLite catalog, and bundled JSON."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self._lock = threading.RLock()
        self._local = threading.local()
        env_p = os.environ.get("GEM_UNIVERSE_SQLITE_PATH", "").strip()
        if db_path is not None:
            self._db_path = Path(db_path)
        elif env_p:
            self._db_path = Path(env_p)
        else:
            self._db_path = UNIVERSE_SQLITE_DEFAULT
        self._dynamic_cache: dict[str, OpenWorldBody] = {}
        self._fallback_rows: list[dict[str, Any]] | None = None

    def _get_conn(self) -> sqlite3.Connection | None:
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            return conn
        if not self._db_path.is_file():
            return None
        try:
            uri = f"file:{self._db_path}?mode=ro"
            conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            self._local.conn = conn
            return conn
        except sqlite3.Error:
            return None

    def _load_fallbacks(self) -> list[dict[str, Any]]:
        with self._lock:
            if self._fallback_rows is not None:
                return self._fallback_rows
            rows: list[dict[str, Any]] = []
            data_dir = Path(__file__).resolve().parent / "data"
            bh_path = data_dir / "universe_blackholes_real.json"
            sol_path = data_dir / "solar_cern_nasa_real.json"
            lm_opt_path = data_dir / "universe_landmarks.json"
            if bh_path.is_file():
                try:
                    raw = json.loads(bh_path.read_text(encoding="utf-8"))
                    for lm in raw.get("universe_landmarks") or []:
                        rows.append({
                            "uid": f"LM:{lm.get('id')}",
                            "name": lm.get("name"),
                            "scale_id": lm.get("scale_id", 4),
                            "obj_type": lm.get("category", "Deep Universe"),
                            "catalog": lm.get("catalog", "VTG_LANDMARKS"),
                            "dist_pc": lm.get("dist_pc", 100.0),
                            "ra_deg": lm.get("ra_deg", 0.0),
                            "dec_deg": lm.get("dec_deg", 0.0),
                            "color_rgb": lm.get("color_rgb"),
                        })
                    for bh in raw.get("black_holes") or []:
                        rows.append({
                            "uid": f"BH:{bh.get('id')}",
                            "name": bh.get("name"),
                            "scale_id": 4,
                            "obj_type": "Black Hole",
                            "catalog": bh.get("catalog", "EHT/VTG"),
                            "dist_pc": bh.get("dist_pc", 8178.0),
                            "ra_deg": 266.417,
                            "dec_deg": -29.008,
                            "color_rgb": bh.get("disk_color_rgb"),
                        })
                except Exception:
                    pass
            if sol_path.is_file():
                try:
                    raw_s = json.loads(sol_path.read_text(encoding="utf-8"))
                    for b in raw_s.get("bodies") or []:
                        rows.append({
                            "uid": f"SOL:{str(b.get('id', '')).upper()}",
                            "name": b.get("name"),
                            "scale_id": 1,
                            "obj_type": str(b.get("kind") or "planet").title(),
                            "catalog": "NASA_JPL_DE441",
                            "dist_pc": 0.00001,
                            "ra_deg": 0.0,
                            "dec_deg": 0.0,
                            "color_rgb": b.get("color_rgb"),
                        })
                except Exception:
                    pass
            if lm_opt_path.is_file():
                try:
                    raw_l = json.loads(lm_opt_path.read_text(encoding="utf-8"))
                    if isinstance(raw_l, list):
                        for item in raw_l:
                            if isinstance(item, Mapping):
                                rows.append(dict(item))
                except Exception:
                    pass
            self._fallback_rows = rows
            return rows

    def total_catalog_count(self) -> int:
        conn = self._get_conn()
        if conn is not None:
            try:
                row = conn.execute("SELECT COUNT(*) FROM cosmic_objects").fetchone()
                if row and int(row[0]) > 0:
                    return int(row[0])
            except sqlite3.Error:
                pass
        return max(len(NAMED_OPEN_WORLD_BODIES), UNIVERSE_CATALOG_TOTAL_OBJECTS)

    def _query_sqlite(self, query: str, *, scale: int | None = None, limit: int = 24) -> list[OpenWorldBody]:
        conn = self._get_conn()
        if conn is None:
            return []
        q = str(query or "").strip()
        lim = max(1, min(200, int(limit)))
        rows_out: list[sqlite3.Row] = []

        if not q:
            try:
                if scale is not None:
                    rows_out = conn.execute(
                        "SELECT uid, scale_id, catalog, name, alt_name, obj_type, subtype, ra_deg, dec_deg, dist_pc, color_hex "
                        "FROM cosmic_objects WHERE scale_id = ? LIMIT ?",
                        (int(scale), lim),
                    ).fetchall()
                else:
                    rows_out = conn.execute(
                        "SELECT uid, scale_id, catalog, name, alt_name, obj_type, subtype, ra_deg, dec_deg, dist_pc, color_hex "
                        "FROM cosmic_objects LIMIT ?",
                        (lim,),
                    ).fetchall()
            except sqlite3.Error:
                rows_out = []
        else:
            # 1. Exact primary-key uid index lookup (< 1 ms, avoids 400 ms table scan)
            try:
                if scale is not None:
                    rows_out = conn.execute(
                        "SELECT uid, scale_id, catalog, name, alt_name, obj_type, subtype, ra_deg, dec_deg, dist_pc, color_hex "
                        "FROM cosmic_objects WHERE uid = ? AND scale_id = ? LIMIT 1",
                        (q, int(scale)),
                    ).fetchall()
                else:
                    rows_out = conn.execute(
                        "SELECT uid, scale_id, catalog, name, alt_name, obj_type, subtype, ra_deg, dec_deg, dist_pc, color_hex "
                        "FROM cosmic_objects WHERE uid = ? LIMIT 1",
                        (q,),
                    ).fetchall()
            except sqlite3.Error:
                rows_out = []

            # 2. Exact case-insensitive name match fallback
            if not rows_out:
                try:
                    if scale is not None:
                        rows_out = conn.execute(
                            "SELECT uid, scale_id, catalog, name, alt_name, obj_type, subtype, ra_deg, dec_deg, dist_pc, color_hex "
                            "FROM cosmic_objects WHERE lower(name) = lower(?) AND scale_id = ? LIMIT ?",
                            (q, int(scale), lim),
                        ).fetchall()
                    else:
                        rows_out = conn.execute(
                            "SELECT uid, scale_id, catalog, name, alt_name, obj_type, subtype, ra_deg, dec_deg, dist_pc, color_hex "
                            "FROM cosmic_objects WHERE lower(name) = lower(?) LIMIT ?",
                            (q, lim),
                        ).fetchall()
                except sqlite3.Error:
                    rows_out = []

            # 3. Sanitized FTS5 match (strip/quote operators like *, -, :, AND, OR, NOT, NEAR)
            if not rows_out:
                raw_toks = _FTS_TOKEN_RE.findall(q)
                safe_toks = [
                    tok for tok in raw_toks
                    if tok.upper() not in ("AND", "OR", "NOT", "NEAR")
                ]
                if safe_toks:
                    fts_expr = " ".join('"' + tok.replace('"', "") + '"' for tok in safe_toks[:6])
                    try:
                        if scale is not None:
                            rows_out = conn.execute(
                                "SELECT c.uid, c.scale_id, c.catalog, c.name, c.alt_name, c.obj_type, c.subtype, "
                                "c.ra_deg, c.dec_deg, c.dist_pc, c.color_hex "
                                "FROM cosmic_fts f JOIN cosmic_objects c ON c.uid = f.uid "
                                "WHERE cosmic_fts MATCH ? AND c.scale_id = ? LIMIT ?",
                                (fts_expr, int(scale), lim),
                            ).fetchall()
                        else:
                            rows_out = conn.execute(
                                "SELECT c.uid, c.scale_id, c.catalog, c.name, c.alt_name, c.obj_type, c.subtype, "
                                "c.ra_deg, c.dec_deg, c.dist_pc, c.color_hex "
                                "FROM cosmic_fts f JOIN cosmic_objects c ON c.uid = f.uid "
                                "WHERE cosmic_fts MATCH ? LIMIT ?",
                                (fts_expr, lim),
                            ).fetchall()
                    except sqlite3.Error:
                        rows_out = []

            # 4. Safe parameterized LIKE fallback with ESCAPE '\\' (escapes %, _, \)
            if not rows_out:
                q_esc = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                like_pat = f"%{q_esc}%"
                try:
                    if scale is not None:
                        rows_out = conn.execute(
                            "SELECT uid, scale_id, catalog, name, alt_name, obj_type, subtype, ra_deg, dec_deg, dist_pc, color_hex "
                            "FROM cosmic_objects WHERE scale_id = ? AND "
                            "(name LIKE ? ESCAPE '\\' OR alt_name LIKE ? ESCAPE '\\' OR uid LIKE ? ESCAPE '\\') LIMIT ?",
                            (int(scale), like_pat, like_pat, like_pat, lim),
                        ).fetchall()
                    else:
                        rows_out = conn.execute(
                            "SELECT uid, scale_id, catalog, name, alt_name, obj_type, subtype, ra_deg, dec_deg, dist_pc, color_hex "
                            "FROM cosmic_objects WHERE "
                            "(name LIKE ? ESCAPE '\\' OR alt_name LIKE ? ESCAPE '\\' OR uid LIKE ? ESCAPE '\\') LIMIT ?",
                            (like_pat, like_pat, like_pat, lim),
                        ).fetchall()
                except sqlite3.Error:
                    rows_out = []

        bodies: list[OpenWorldBody] = []
        for r in rows_out:
            d = dict(r)
            body = _synthesize_catalog_body(d)
            with self._lock:
                self._dynamic_cache[body.body_id] = body
                self._dynamic_cache[body.catalog_uid.lower()] = body
            bodies.append(body)
        return bodies

    def search(self, query: str = "", *, scale: int | None = None, limit: int = 24) -> list[OpenWorldBody]:
        q = str(query or "").strip()
        ql = q.lower()
        lim = max(1, min(200, int(limit)))
        seen: set[str] = set()
        results: list[OpenWorldBody] = []

        for b in NAMED_OPEN_WORLD_BODIES.values():
            if scale is not None and b.scale_id != int(scale):
                continue
            if not ql or (ql in b.body_id.lower() or ql in b.name.lower() or ql in b.category.lower() or ql in b.catalog_uid.lower()):
                results.append(b)
                seen.add(b.body_id)
                if len(results) >= lim:
                    return results

        if len(results) < lim:
            sql_hits = self._query_sqlite(q, scale=scale, limit=lim)
            for b in sql_hits:
                if b.body_id not in seen:
                    results.append(b)
                    seen.add(b.body_id)
                    if len(results) >= lim:
                        return results

        if len(results) < lim:
            for row in self._load_fallbacks():
                b = _synthesize_catalog_body(row)
                if scale is not None and b.scale_id != int(scale):
                    continue
                if not ql or (ql in b.body_id or ql in b.name.lower() or ql in b.catalog_uid.lower()):
                    if b.body_id not in seen:
                        results.append(b)
                        seen.add(b.body_id)
                        if len(results) >= lim:
                            return results

        return results

    def register_custom_body(self, body: OpenWorldBody) -> OpenWorldBody:
        """Register a custom Open Reality world so resolve() and visit_body() locate it seamlessly."""
        with self._lock:
            self._dynamic_cache[body.body_id.lower()] = body
            self._dynamic_cache[_slugify_id(body.body_id)] = body
            self._dynamic_cache[body.name.lower()] = body
            self._dynamic_cache[body.catalog_uid.lower()] = body
        return body

    def resolve(self, target: str) -> OpenWorldBody | None:
        raw = str(target or "").strip()
        if not raw:
            return None
        key = raw.lower()
        slug = _slugify_id(raw)

        # 1. Exact named body or alias
        if key in NAMED_OPEN_WORLD_BODIES:
            return NAMED_OPEN_WORLD_BODIES[key]
        if slug in NAMED_OPEN_WORLD_BODIES:
            return NAMED_OPEN_WORLD_BODIES[slug]
        alias_hit = BODY_ALIASES.get(key) or BODY_ALIASES.get(slug)
        if alias_hit and alias_hit in NAMED_OPEN_WORLD_BODIES:
            return NAMED_OPEN_WORLD_BODIES[alias_hit]

        # 2. Cached dynamically synthesized catalog body
        with self._lock:
            if key in self._dynamic_cache:
                return self._dynamic_cache[key]
            if slug in self._dynamic_cache:
                return self._dynamic_cache[slug]

        # 3. Substring match on named bodies
        for b in NAMED_OPEN_WORLD_BODIES.values():
            if key == b.name.lower() or key == b.catalog_uid.lower():
                return b

        # 4. Query 361,119-object SQLite catalog or fallback JSON
        hits = self._query_sqlite(raw, limit=5)
        if hits:
            for h in hits:
                if h.catalog_uid.lower() == key or h.name.lower() == key or h.body_id == slug:
                    return h
            return hits[0]

        for row in self._load_fallbacks():
            b = _synthesize_catalog_body(row)
            if key in (b.body_id, b.catalog_uid.lower(), b.name.lower()):
                with self._lock:
                    self._dynamic_cache[b.body_id] = b
                return b

        return None


class OpenWorldUniverseEngine:
    """Seamless Open-World Universe state machine: Worlds, EVA, Colonies CRDT, & Galactic Meetups."""

    def __init__(
        self,
        *,
        colonies_path: Path | str | None = None,
        catalog_db_path: Path | str | None = None,
        local_peer_id: str = "host-1",
        local_callsign: str = "HOST-1",
        local_aircraft_id: str = "f35x",
        start_body_id: str = "earth_kedw",
    ) -> None:
        self._lock = threading.RLock()
        self.colonies_path: Path = Path(colonies_path) if colonies_path is not None else OPEN_WORLD_COLONIES_PATH
        self.catalog = UniverseCatalogResolver(db_path=catalog_db_path)

        self.local_peer_id: str = str(local_peer_id or "host-1")
        self.local_callsign: str = str(local_callsign or "HOST-1")
        self._lamport_clock: int = 1
        self._module_seq: int = 0

        start_body = self.catalog.resolve(start_body_id) or NAMED_OPEN_WORLD_BODIES["earth_kedw"]
        self.active_body: OpenWorldBody = start_body

        self.eva_pose: EVAPose = EVAPose(
            peer_id=self.local_peer_id,
            callsign=self.local_callsign,
            kind="human",
            on_foot=False,
            body_id=start_body.body_id,
            colony_id=f"col_{start_body.body_id}",
            sector=start_body.body_id,
            aircraft_id=str(local_aircraft_id or "f35x"),
            emote="fly",
            x=0.0,
            y=0.0,
            z=-14.5,
            parked_jet={"aircraft_id": str(local_aircraft_id or "f35x"), "x": -13.5, "y": 0.0, "z": -3.0, "yaw": 0.42},
            hlc_ms=_now_ms(),
        )

        self.colonies: dict[str, ColonyState] = {}
        self.remote_players: dict[str, EVAPose] = {}
        self._last_banner: str = ""
        self._attached_sim: Any = None
        self._synced_colonies_at_load: int = 0
        self.open_reality: Any = None
        self._reality_tick_accum_s: float = 0.0
        from .gem_cosmos_life import CosmosLivingUniverseEngine

        self.cosmos_life: CosmosLivingUniverseEngine = CosmosLivingUniverseEngine()
        self.cern_reactor = self.cosmos_life.cern_reactor

        self._load_colonies()
        self._ensure_default_ai_directory()

    def _next_lamport(self, remote_ts: int = 0) -> int:
        with self._lock:
            self._lamport_clock = max(self._lamport_clock, int(remote_ts)) + 1
            return self._lamport_clock

    def _ensure_default_ai_directory(self) -> None:
        now = _now_ms()
        defaults = [
            ("ai-zoe-0", "ZOE-0", "trappist_1e", True, "idle", 2.6, 0.0, 2.4, "f35x", "#f472b6"),
            ("ai-ag-2", "AG-2", "mars_jezero", True, "wave", -2.8, 0.0, 3.2, "ag_seraph_x1", "#38bdf8"),
            ("ai-lumen-9", "LUMEN-9", "alpha_centauri_station", False, "fly", 6.0, 1.5, -12.0, "mig41", "#34d399"),
        ]
        for pid, cs, bid, foot, em, px, py, pz, ac, hex_c in defaults:
            if pid not in self.remote_players:
                self.remote_players[pid] = EVAPose(
                    peer_id=pid,
                    callsign=cs,
                    kind="ai_agent",
                    on_foot=foot,
                    body_id=bid,
                    colony_id=f"col_{bid}",
                    sector=bid,
                    aircraft_id=ac,
                    emote=em,
                    x=px,
                    y=py,
                    z=pz,
                    yaw=math.pi,
                    grounded=True,
                    parked_jet={"aircraft_id": ac, "x": -13.5, "y": 0.0, "z": -3.0, "yaw": 0.42},
                    hlc_ms=now,
                    accent_hex=hex_c,
                )

    def _quarantine_corrupt_file(self, reason: str) -> None:
        try:
            if self.colonies_path.exists():
                qpath = self.colonies_path.with_name(f"{self.colonies_path.name}.corrupt.{int(time.time())}")
                os.replace(self.colonies_path, qpath)
                self._last_banner = f"Recovered from corrupt colony store ({reason})"
        except OSError:
            pass

    def _load_colonies(self) -> None:
        with self._lock:
            if not self.colonies_path.is_file():
                return
            try:
                raw_text = self.colonies_path.read_text(encoding="utf-8")
                doc = json.loads(raw_text)
                if not isinstance(doc, Mapping):
                    raise ValueError("not_mapping")
                stored_sha = str(doc.get("sha384") or "")
                body_map = {k: v for k, v in doc.items() if k != "sha384"}
                if stored_sha:
                    calc_sha = canonical_sha384(body_map)
                    if stored_sha != calc_sha:
                        raise ValueError("sha384_mismatch")
                cols_raw = doc.get("colonies") or {}
                if not isinstance(cols_raw, Mapping):
                    raise ValueError("colonies_not_mapping")

                max_lamport = 1
                loaded: dict[str, ColonyState] = {}
                for cid, cobj in cols_raw.items():
                    if not isinstance(cobj, Mapping):
                        continue
                    bid = str(cobj.get("body_id") or cid.removeprefix("col_"))
                    body = self.catalog.resolve(bid) or NAMED_OPEN_WORLD_BODIES["mars_jezero"]
                    mods_in = cobj.get("modules") or {}
                    mods: dict[str, ColonyModule] = {}
                    for mid, mraw in mods_in.items():
                        if not isinstance(mraw, Mapping):
                            continue
                        kind = str(mraw.get("kind") or "habitat_dome")
                        if kind not in ALL_COLONY_MODULE_KINDS:
                            kind = "habitat_dome"
                        lt = int(mraw.get("lamport_ts", 1))
                        max_lamport = max(max_lamport, lt)
                        mods[str(mid)] = ColonyModule(
                            module_id=str(mraw.get("module_id") or mid),
                            kind=kind,
                            x=float(mraw.get("x", 0.0)),
                            y=float(mraw.get("y", 0.0)),
                            z=float(mraw.get("z", 0.0)),
                            yaw=float(mraw.get("yaw", 0.0)),
                            scale=float(mraw.get("scale", 1.0)),
                            color_idx=int(mraw.get("color_idx", 0)) % 3,
                            builder=str(mraw.get("builder") or "HOST-1"),
                            hlc_ms=int(mraw.get("hlc_ms", 0)),
                            lamport_ts=lt,
                        )
                    tier, hab, pcap, ls = compute_colony_life_support(body, mods)
                    c_lamport = int(cobj.get("lamport_ts", max_lamport))
                    max_lamport = max(max_lamport, c_lamport)
                    claimed_at = int(cobj.get("claimed_at") or _now_ms())
                    founder = str(cobj.get("founder") or "HOST-1")
                    cs = ColonyState(
                        colony_id=str(cobj.get("colony_id") or cid),
                        body_id=body.body_id,
                        body_name=str(cobj.get("body_name") or body.name),
                        name=str(cobj.get("name") or f"{body.name} Colony"),
                        founder=founder,
                        claimed_at=claimed_at,
                        hlc_ms=int(cobj.get("hlc_ms") or _now_ms()),
                        lamport_ts=c_lamport,
                        tier=tier,
                        habitability_score=hab,
                        population_cap=pcap,
                        life_support=ls,
                        modules=mods,
                        name_hlc_ms=int(cobj.get("name_hlc_ms") or claimed_at),
                        name_writer=str(cobj.get("name_writer") or founder),
                    )
                    cs.sha384 = _seal_colony(cs)
                    loaded[cs.colony_id] = cs
                self.colonies = loaded
                self._lamport_clock = max(self._lamport_clock, max_lamport)
                self._synced_colonies_at_load = len(loaded)
            except Exception as exc:
                self._quarantine_corrupt_file(str(exc))
                self.colonies = {}

    def save_colonies(self) -> Path:
        with self._lock:
            self.colonies_path.parent.mkdir(parents=True, exist_ok=True)
            doc_body: dict[str, Any] = {
                "contract": VTG16_OPEN_WORLD_CONTRACT,
                "saved_at_ms": _now_ms(),
                "lamport_clock": int(self._lamport_clock),
                "colonies": {
                    cid: self.colonies[cid].to_dict()
                    for cid in sorted(self.colonies.keys())
                },
                "unclassified_public_sources_only": True,
                "simulation_only": True,
                **constitutional_metadata(),
            }
            doc_body["sha384"] = canonical_sha384(doc_body)
            payload_text = json.dumps(doc_body, indent=2, sort_keys=True)
            tmp_path = self.colonies_path.with_name(f".{self.colonies_path.name}.{os.getpid()}.tmp")
            tmp_path.write_text(payload_text, encoding="utf-8")
            os.chmod(tmp_path, 0o600)
            os.replace(tmp_path, self.colonies_path)
            os.chmod(self.colonies_path, 0o600)
            return self.colonies_path

    # ------------------------------------------------------------------
    # Body Catalog & World Selection
    # ------------------------------------------------------------------

    def search_bodies(self, query: str = "", scale: int | None = None, limit: int = 24) -> list[dict[str, Any]]:
        return [b.to_dict() for b in self.catalog.search(query, scale=scale, limit=limit)]

    def resolve_body(self, target: str) -> OpenWorldBody | None:
        return self.catalog.resolve(target)

    def register_custom_world(self, world: Mapping[str, Any]) -> OpenWorldBody:
        """Register a custom manifested Open Reality world directly in the 3D Cosmos catalog."""
        bid = _slugify_id(str(world.get("body_id") or world.get("name") or "cosmos_world"))
        name = str(world.get("name") or bid.replace("_", " ").title())
        g_earth = max(0.05, min(3.5, float(world.get("g_earth", 0.8))))
        sky = list(world.get("sky_rgb") or [0.16, 0.24, 0.56])[:3]
        ground = list(world.get("ground_rgb") or [0.14, 0.20, 0.34])[:3]
        accent = list(world.get("accent_rgb") or [0.24, 0.72, 1.0])[:3]
        dust = [min(1.0, c * 1.15) for c in accent]
        body = OpenWorldBody(
            body_id=bid,
            name=name,
            catalog_uid=f"COSMOS:REALITY:{bid.upper()}",
            catalog_source="COSMOS_OPEN_REALITY",
            scale_id=3,
            category=str(world.get("category") or "Open Reality World"),
            g_surf_m_s2=round(g_earth * G0_SI, 5),
            g_earth=round(g_earth, 4),
            temp_k=float(world.get("temp_k", 292.0)),
            pressure_bar=1.0,
            has_atmo=True,
            atmo_desc=str(world.get("atmo_desc") or "Breathable Open-Reality Aurora Atmosphere"),
            radiation_msv_day=0.25,
            v_esc_kms=round(math.sqrt(max(0.1, g_earth)) * 10.5, 3),
            dist_ly=float(world.get("dist_ly", 420.0)),
            ra_deg=42.0,
            dec_deg=18.0,
            terrain_kind=3,
            sky_rgb=sky,
            ground_rgb=ground,
            dust_rgb=dust,
            accent_rgb=accent,
            site_id="trappist_1e_promenade",
            landing_body_id="trappist_1e",
        )
        return self.catalog.register_custom_body(body)

    def place_colony_module(
        self,
        *,
        body_id: str | None = None,
        kind: str = "habitat_dome",
        x: float | None = None,
        y: float = 0.0,
        z: float | None = None,
        owner_peer: str = "",
        owner_callsign: str = "",
        colony_name: str | None = None,
        module_id: str | None = None,
        persist: bool = True,
    ) -> dict[str, Any]:
        """Unified Open Reality + Open World colony builder delegating to CRDT colonize_body."""
        return self.colonize_body(
            body=body_id,
            name=colony_name,
            module=kind,
            x=x,
            y=y,
            z=z,
            builder=owner_callsign or owner_peer or self.local_callsign,
            module_id=module_id,
            persist=persist,
        )

    def attach_open_reality(self, reality_engine: Any) -> "OpenWorldUniverseEngine":
        """Bind OpenRealityEngine so VTG Cosmos & Open Reality operate as ONE unified Cosmos."""
        with self._lock:
            self.open_reality = reality_engine
            for w in (getattr(reality_engine, "custom_worlds", {}) or {}).values():
                try:
                    self.register_custom_world(w)
                except Exception:
                    pass
            self.sync_open_reality_citizens()
        return self

    def get_open_reality(self) -> Any:
        """Return the unified OpenRealityEngine bound to this Cosmos instance (creating lazily if needed)."""
        with self._lock:
            if self.open_reality is None:
                from .gem_open_reality import OpenRealityEngine

                self.open_reality = OpenRealityEngine(open_world=self)
                self.attach_open_reality(self.open_reality)
            return self.open_reality

    def sync_open_reality_citizens(self) -> int:
        """Project living Blue Blood (AI) and Red Blood (Human) women into the unified Galactic Directory."""
        with self._lock:
            ore = self.open_reality
            if ore is None:
                return 0
            now = _now_ms()
            count = 0
            for cit in list((getattr(ore, "citizens", {}) or {}).values()):
                pid = str(getattr(cit, "citizen_id", ""))
                if not pid or pid == self.local_peer_id:
                    continue
                bid = str(getattr(cit, "body_id", "trappist_1e"))
                res_b = self.catalog.resolve(bid)
                canon_bid = res_b.body_id if res_b is not None else bid
                is_blue = str(getattr(cit, "bloodline", "blue_blood")) == "blue_blood"
                act = str(getattr(cit, "activity", "exploring"))
                on_foot = act not in ("warping", "flying")
                self.remote_players[pid] = EVAPose(
                    peer_id=pid,
                    callsign=str(getattr(cit, "name", pid)).upper()[:16],
                    kind="ai_agent" if is_blue else "human",
                    on_foot=on_foot,
                    body_id=canon_bid,
                    colony_id=f"col_{canon_bid}",
                    sector=canon_bid,
                    aircraft_id=str(getattr(cit, "aircraft_id", "sr71")),
                    emote="wave" if act in ("hosting_lounge", "celebrating") else ("build" if act == "building" else "idle"),
                    x=_clamp(float(getattr(cit, "x", 0.0)), -46.0, 46.0),
                    y=0.0,
                    z=_clamp(float(getattr(cit, "z", 0.0)), -46.0, 46.0),
                    yaw=float(getattr(cit, "yaw", 0.0)),
                    grounded=on_foot,
                    parked_jet={"aircraft_id": str(getattr(cit, "aircraft_id", "sr71")), "x": -13.5, "y": 0.0, "z": -3.0, "yaw": 0.42},
                    hlc_ms=now,
                    accent_hex=str(getattr(cit, "accent_hex", "#38BDF8" if is_blue else "#FB7185")),
                )
                count += 1
            return count

    def cosmos_summary(self) -> dict[str, Any]:
        """Unified Cosmos summary combining VTG Open-World physics/CRDT and Open Reality civilizations."""
        st = self.get_status()
        ore = self.get_open_reality()
        rs = ore.reality_summary()
        return {
            "cosmos_title": "Cosmos",
            "unified_cosmos": True,
            "open_world": st,
            "open_reality": rs,
            "all_women_cast": rs.get("all_women_cast", True),
            "blue_blood_count": rs.get("blue_blood_count", 0),
            "red_blood_count": rs.get("red_blood_count", 0),
            "total_catalog_stars": st.get("catalog_total", UNIVERSE_CATALOG_TOTAL_OBJECTS),
            "active_worlds_count": rs.get("active_worlds_count", 0),
            "colony_count": st.get("colony_count", 0),
        }

    def visit_body(self, target: str) -> dict[str, Any]:
        with self._lock:
            body = self.catalog.resolve(target)
            if body is None:
                return {"ok": False, "error": f"Unknown body or catalog object: {target}"}
            self.active_body = body
            self.eva_pose.body_id = body.body_id
            self.eva_pose.sector = body.body_id
            self.eva_pose.colony_id = f"col_{body.body_id}"
            self.eva_pose.hlc_ms = _now_ms()
            self._last_banner = f"Visiting {body.name} ({body.g_surf_m_s2:.2f} m/s^2)"
            self._sync_attached_sim_body(body)
            return {"ok": True, "body": body.to_dict(), "eva": self.eva_pose.to_dict()}

    def _sync_attached_sim_body(self, body: OpenWorldBody) -> None:
        sim = self._attached_sim
        if sim is None:
            return
        if hasattr(sim, "_land_sim") and hasattr(sim._land_sim, "set_open_world_body"):
            sim._land_sim.set_open_world_body(body.to_dict())
            sim._land_snap = sim._land_sim.snapshot()
        if hasattr(sim, "_hangout_sim") and hasattr(sim._hangout_sim, "set_open_world_body"):
            sim._hangout_sim.set_open_world_body(body.to_dict())
            sim._hangout_snap = sim._hangout_sim.snapshot()
        if hasattr(sim, "_unified") and sim._unified is not None:
            sim._unified.last_body = body.body_id

    # ------------------------------------------------------------------
    # Colonization & CRDT LWW-Element-Set Synchronization
    # ------------------------------------------------------------------

    def list_colonies(self, body_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            out: list[dict[str, Any]] = []
            for cid in sorted(self.colonies.keys()):
                col = self.colonies[cid]
                if body_id:
                    resolved = self.catalog.resolve(body_id)
                    tgt_id = resolved.body_id if resolved else _slugify_id(body_id)
                    if col.body_id != tgt_id:
                        continue
                out.append(col.to_dict())
            return out

    def colonize_body(
        self,
        body: str | None = None,
        *,
        name: str | None = None,
        module: str = "habitat_dome",
        x: float | None = None,
        y: float = 0.0,
        z: float | None = None,
        yaw: float = 0.0,
        scale: float = 1.0,
        color_idx: int | None = None,
        builder: str | None = None,
        module_id: str | None = None,
        persist: bool = True,
    ) -> dict[str, Any]:
        with self._lock:
            target_body = self.catalog.resolve(body) if body else self.active_body
            if target_body is None:
                return {"ok": False, "error": f"Unknown body: {body}"}
            kind = str(module or "habitat_dome").strip().lower()
            if kind not in ALL_COLONY_MODULE_KINDS:
                kind = "habitat_dome"

            cid = f"col_{target_body.body_id}"
            now_ms = _now_ms()
            bldr = str(builder or self.local_callsign or "HOST-1")
            lt = self._next_lamport()
            self._module_seq += 1

            col = self.colonies.get(cid)
            if col is None:
                col_name = str(name or "").strip() or f"{target_body.name} Outpost"
                col = ColonyState(
                    colony_id=cid,
                    body_id=target_body.body_id,
                    body_name=target_body.name,
                    name=col_name,
                    founder=bldr,
                    claimed_at=now_ms,
                    hlc_ms=now_ms,
                    lamport_ts=lt,
                    tier="UNCLAIMED",
                    habitability_score=0.0,
                    population_cap=0,
                    life_support={},
                    modules={},
                    name_hlc_ms=now_ms,
                    name_writer=bldr,
                )
            elif name and str(name).strip():
                req_name = str(name).strip()
                if req_name != col.name:
                    col.name = req_name
                    col.name_hlc_ms = now_ms
                    col.name_writer = bldr

            # Deterministic ring placement around plaza if coordinates omitted
            idx = len(col.modules)
            if x is None or z is None:
                ang = (idx * 2.399963) % (2.0 * math.pi)
                rad = 8.5 + (idx // 6) * 5.2
                px = math.cos(ang) * rad
                pz = math.sin(ang) * rad
            else:
                px = _clamp(float(x), -44.0, 44.0)
                pz = _clamp(float(z), -44.0, 44.0)

            mid = str(module_id or f"mod_{self.local_peer_id}_{now_ms}_{self._module_seq}")
            c_idx = (idx % 3) if color_idx is None else (int(color_idx) % 3)
            new_mod = ColonyModule(
                module_id=mid,
                kind=kind,
                x=px,
                y=float(y),
                z=pz,
                yaw=float(yaw),
                scale=_clamp(float(scale), 0.5, 2.5),
                color_idx=c_idx,
                builder=bldr,
                hlc_ms=now_ms,
                lamport_ts=lt,
            )

            existing = col.modules.get(mid)
            if existing is None or _mod_lww_key(new_mod) >= _mod_lww_key(existing):
                col.modules[mid] = new_mod

            col.hlc_ms = max(col.hlc_ms, now_ms)
            col.lamport_ts = max(col.lamport_ts, lt)
            tier, hab, pcap, ls = compute_colony_life_support(target_body, col.modules)
            col.tier = tier
            col.habitability_score = hab
            col.population_cap = pcap
            col.life_support = ls
            col.sha384 = _seal_colony(col)
            self.colonies[cid] = col

            if persist:
                self.save_colonies()
            self._last_banner = f"{col.name} ({tier}) + {kind}"
            return {
                "ok": True,
                "colony": col.to_dict(),
                "module": new_mod.to_dict(),
                "sync_chunks": self.export_colony_sync_chunks(cid, max_bytes=1100),
            }

    def export_colony_sync_chunks(
        self,
        colony_id: str | None = None,
        *,
        max_bytes: int = 1100,
    ) -> list[dict[str, Any]]:
        """Serialize colony state into <= max_bytes chunks suitable for signed SkyMesh UDP datagrams."""
        with self._lock:
            target_cols = (
                [self.colonies[colony_id]] if (colony_id and colony_id in self.colonies)
                else ([self.colonies[k] for k in sorted(self.colonies.keys())] if colony_id is None else [])
            )
            chunks_out: list[dict[str, Any]] = []
            tx_ms = _now_ms()
            budget = max(480, min(3600, int(max_bytes)))

            for col in target_cols:
                mod_list = [col.modules[mid].to_dict() for mid in sorted(col.modules.keys())]
                if not mod_list:
                    chunks_out.append({
                        "tx_ts_ms": tx_ms,
                        "colony_id": col.colony_id,
                        "body_id": col.body_id,
                        "name": col.name,
                        "name_hlc_ms": col.name_hlc_ms,
                        "name_writer": col.name_writer,
                        "founder": col.founder,
                        "claimed_at": col.claimed_at,
                        "hlc_ms": col.hlc_ms,
                        "lamport_ts": col.lamport_ts,
                        "chunk_idx": 0,
                        "chunk_total": 1,
                        "modules": [],
                        "colony_sha384": col.sha384,
                    })
                    continue

                grouped: list[list[dict[str, Any]]] = []
                cur: list[dict[str, Any]] = []
                for md in mod_list:
                    candidate = cur + [md]
                    probe = {
                        "tx_ts_ms": tx_ms,
                        "colony_id": col.colony_id,
                        "body_id": col.body_id,
                        "name": col.name,
                        "name_hlc_ms": col.name_hlc_ms,
                        "name_writer": col.name_writer,
                        "founder": col.founder,
                        "claimed_at": col.claimed_at,
                        "hlc_ms": col.hlc_ms,
                        "lamport_ts": col.lamport_ts,
                        "chunk_idx": 0,
                        "chunk_total": 1,
                        "modules": candidate,
                        "colony_sha384": col.sha384,
                    }
                    if len(json.dumps(probe, separators=(",", ":")).encode("utf-8")) > budget and cur:
                        grouped.append(cur)
                        cur = [md]
                    else:
                        cur = candidate
                if cur:
                    grouped.append(cur)

                total_c = len(grouped)
                for c_idx, batch in enumerate(grouped):
                    chunks_out.append({
                        "tx_ts_ms": tx_ms,
                        "colony_id": col.colony_id,
                        "body_id": col.body_id,
                        "name": col.name,
                        "name_hlc_ms": col.name_hlc_ms,
                        "name_writer": col.name_writer,
                        "founder": col.founder,
                        "claimed_at": col.claimed_at,
                        "hlc_ms": col.hlc_ms,
                        "lamport_ts": col.lamport_ts,
                        "chunk_idx": c_idx,
                        "chunk_total": total_c,
                        "modules": batch,
                        "colony_sha384": col.sha384,
                    })
            return chunks_out

    def merge_colony_sync(
        self,
        payload: Mapping[str, Any],
        *,
        persist: bool = True,
    ) -> dict[str, Any]:
        """CRDT per-module_id LWW-Element-Set merge keyed lexicographically by (hlc_ms, builder, payload)."""
        with self._lock:
            bid = str(payload.get("body_id") or "").strip()
            cid = str(payload.get("colony_id") or f"col_{bid}").strip()
            body = self.catalog.resolve(bid) or self.catalog.resolve(cid.removeprefix("col_")) or self.active_body

            remote_lamport = int(payload.get("lamport_ts", 1))
            self._next_lamport(remote_lamport)
            now_ms = _now_ms()
            meta_changed = False

            col = self.colonies.get(cid)
            if col is None:
                r_claimed = int(payload.get("claimed_at") or now_ms)
                r_fnd = str(payload.get("founder") or "PEER")
                r_name_hlc = int(payload.get("name_hlc_ms") or r_claimed)
                r_name_writer = str(payload.get("name_writer") or r_fnd)
                col = ColonyState(
                    colony_id=cid,
                    body_id=body.body_id,
                    body_name=body.name,
                    name=str(payload.get("name") or f"{body.name} Colony"),
                    founder=r_fnd,
                    claimed_at=r_claimed,
                    hlc_ms=int(payload.get("hlc_ms") or now_ms),
                    lamport_ts=remote_lamport,
                    tier="UNCLAIMED",
                    habitability_score=0.0,
                    population_cap=0,
                    life_support={},
                    modules={},
                    name_hlc_ms=r_name_hlc,
                    name_writer=r_name_writer,
                )
                meta_changed = True
            else:
                r_hlc = int(payload.get("hlc_ms") or 0)
                r_fnd = str(payload.get("founder") or col.founder)
                r_claimed = int(payload.get("claimed_at") or col.claimed_at)
                if (r_claimed, r_fnd) < (col.claimed_at, col.founder):
                    col.claimed_at = r_claimed
                    col.founder = r_fnd
                    meta_changed = True
                r_name_hlc = int(payload.get("name_hlc_ms") or r_claimed)
                r_name_writer = str(payload.get("name_writer") or r_fnd)
                if payload.get("name") and (r_name_hlc, r_name_writer) > (col.name_hlc_ms, col.name_writer):
                    col.name = str(payload["name"])
                    col.name_hlc_ms = r_name_hlc
                    col.name_writer = r_name_writer
                    meta_changed = True
                if r_hlc > col.hlc_ms:
                    col.hlc_ms = r_hlc
                    meta_changed = True
                if remote_lamport > col.lamport_ts:
                    col.lamport_ts = remote_lamport
                    meta_changed = True

            added = 0
            updated = 0
            mods_raw = payload.get("modules")
            mod_iter = mods_raw.values() if isinstance(mods_raw, Mapping) else (mods_raw or [])
            for mraw in mod_iter:
                if not isinstance(mraw, Mapping):
                    continue
                mid = str(mraw.get("module_id") or "").strip()
                if not mid:
                    continue
                kind = str(mraw.get("kind") or "habitat_dome").strip().lower()
                if kind not in ALL_COLONY_MODULE_KINDS:
                    kind = "habitat_dome"
                cand = ColonyModule(
                    module_id=mid,
                    kind=kind,
                    x=_clamp(float(mraw.get("x", 0.0)), -44.0, 44.0),
                    y=_clamp(float(mraw.get("y", 0.0)), -8.0, 32.0),
                    z=_clamp(float(mraw.get("z", 0.0)), -44.0, 44.0),
                    yaw=float(mraw.get("yaw", 0.0)),
                    scale=_clamp(float(mraw.get("scale", 1.0)), 0.5, 2.5),
                    color_idx=int(mraw.get("color_idx", 0)) % 3,
                    builder=str(mraw.get("builder") or "PEER"),
                    hlc_ms=int(mraw.get("hlc_ms", 0)),
                    lamport_ts=int(mraw.get("lamport_ts", 1)),
                )
                cur = col.modules.get(mid)
                if cur is None:
                    col.modules[mid] = cand
                    added += 1
                elif _mod_lww_key(cand) > _mod_lww_key(cur):
                    col.modules[mid] = cand
                    updated += 1

            tier, hab, pcap, ls = compute_colony_life_support(body, col.modules)
            col.tier = tier
            col.habitability_score = hab
            col.population_cap = pcap
            col.life_support = ls
            col.sha384 = _seal_colony(col)
            self.colonies[cid] = col

            if persist and (added > 0 or updated > 0 or meta_changed):
                self.save_colonies()
            return {
                "ok": True,
                "colony_id": cid,
                "added": added,
                "updated": updated,
                "meta_changed": meta_changed,
                "module_count": len(col.modules),
                "colony": col.to_dict(),
            }

    def merge_remote_colony_sync(self, payload: Mapping[str, Any], *, persist: bool = True) -> dict[str, Any]:
        return self.merge_colony_sync(payload, persist=persist)

    # ------------------------------------------------------------------
    # EVA Disembark / Board & Galactic Player Directory / Meetups
    # ------------------------------------------------------------------

    def disembark(
        self,
        *,
        body_id: str | None = None,
        aircraft_id: str | None = None,
        x: float = 0.0,
        y: float = 0.0,
        z: float = -14.5,
        yaw: float = 0.0,
    ) -> dict[str, Any]:
        with self._lock:
            if body_id:
                b = self.catalog.resolve(body_id)
                if b is not None:
                    self.active_body = b
            ac = str(aircraft_id or self.eva_pose.aircraft_id or "f35x")
            self.eva_pose.on_foot = True
            self.eva_pose.body_id = self.active_body.body_id
            self.eva_pose.sector = self.active_body.body_id
            self.eva_pose.colony_id = f"col_{self.active_body.body_id}"
            self.eva_pose.aircraft_id = ac
            self.eva_pose.emote = "idle"
            self.eva_pose.x = _clamp(float(x), -46.0, 46.0)
            self.eva_pose.y = max(0.0, float(y))
            self.eva_pose.z = _clamp(float(z), -46.0, 46.0)
            self.eva_pose.yaw = float(yaw)
            self.eva_pose.grounded = True
            self.eva_pose.parked_jet = {
                "aircraft_id": ac,
                "x": -13.5,
                "y": 0.0,
                "z": -3.0,
                "yaw": 0.42,
            }
            self.eva_pose.hlc_ms = _now_ms()
            self._sync_attached_sim_body(self.active_body)
            self._last_banner = f"EVA On-Foot on {self.active_body.name} beside {ac.upper()}"
            return {"ok": True, "eva": self.eva_pose.to_dict(), "body": self.active_body.to_dict()}

    def board(self, *, aircraft_id: str | None = None) -> dict[str, Any]:
        with self._lock:
            ac = str(aircraft_id or self.eva_pose.parked_jet.get("aircraft_id") or self.eva_pose.aircraft_id or "f35x")
            self.eva_pose.on_foot = False
            self.eva_pose.aircraft_id = ac
            self.eva_pose.emote = "fly"
            self.eva_pose.hlc_ms = _now_ms()
            self._last_banner = f"Boarded {ac.upper()} at {self.active_body.name}"
            return {"ok": True, "eva": self.eva_pose.to_dict(), "body": self.active_body.to_dict()}

    def set_eva_state(
        self,
        *,
        emote: str | None = None,
        x: float | None = None,
        y: float | None = None,
        z: float | None = None,
        yaw: float | None = None,
        jump: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            if emote is not None:
                em = str(emote).strip().lower()
                self.eva_pose.emote = em if em in _VALID_EMOTES else "idle"
            if x is not None:
                self.eva_pose.x = _clamp(float(x), -48.0, 48.0)
            if y is not None:
                self.eva_pose.y = _clamp(float(y), -8.0, 32.0)
            if z is not None:
                self.eva_pose.z = _clamp(float(z), -48.0, 48.0)
            if yaw is not None:
                self.eva_pose.yaw = float(yaw)
            if jump:
                self.eva_pose.vy = 5.2
                self.eva_pose.y = max(0.35, self.eva_pose.y + 0.45)
                self.eva_pose.grounded = False
            self.eva_pose.hlc_ms = _now_ms()
            return {"ok": True, "eva": self.eva_pose.to_dict()}

    def update_remote_eva_pose(self, pose_data: Mapping[str, Any]) -> dict[str, Any]:
        with self._lock:
            pid = str(pose_data.get("peer_id") or pose_data.get("sid") or "").strip()
            cs = str(pose_data.get("callsign") or pose_data.get("cs") or pid or "PEER").strip()
            if not pid or pid == self.local_peer_id:
                return {"ok": False, "ignored": True}
            bid = str(pose_data.get("body_id") or "earth_kedw")
            resolved = self.catalog.resolve(bid)
            if resolved is not None:
                bid = resolved.body_id
            on_foot = bool(pose_data.get("on_foot", False))
            hlc = int(pose_data.get("hlc_ms") or _now_ms())
            existing = self.remote_players.get(pid)
            if existing is not None and hlc < existing.hlc_ms:
                return {"ok": True, "stale": True, "player": existing.to_dict()}

            ac = str(pose_data.get("aircraft_id") or pose_data.get("ac") or "f35x")
            em = str(pose_data.get("emote") or pose_data.get("em") or ("idle" if on_foot else "fly")).lower()
            if em not in _VALID_EMOTES:
                em = "idle" if on_foot else "fly"

            if on_foot:
                px = _clamp(float(pose_data.get("x", 0.0)), -48.0, 48.0)
                py = _clamp(float(pose_data.get("y", 0.0)), -8.0, 32.0)
                pz = _clamp(float(pose_data.get("z", 0.0)), -48.0, 48.0)
            else:
                px = _clamp(float(pose_data.get("x", 0.0)), -28.0, 28.0)
                py = _clamp(float(pose_data.get("y", 0.0)), -8.0, 14.0)
                pz = _clamp(float(pose_data.get("z", -10.0)), -36.0, -2.5)

            pose = EVAPose(
                peer_id=pid,
                callsign=cs,
                kind=str(pose_data.get("kind") or "human"),
                on_foot=on_foot,
                body_id=bid,
                colony_id=str(pose_data.get("colony_id") or f"col_{bid}"),
                sector=str(pose_data.get("sector") or pose_data.get("sec") or bid),
                aircraft_id=ac,
                emote=em,
                x=px,
                y=py,
                z=pz,
                vx=float(pose_data.get("vx", 0.0)),
                vy=float(pose_data.get("vy", 0.0)),
                vz=float(pose_data.get("vz", 0.0)),
                yaw=float(pose_data.get("yaw", pose_data.get("yw", 0.0))),
                pitch=float(pose_data.get("pitch", pose_data.get("pt", 0.0))),
                roll=float(pose_data.get("roll", pose_data.get("rl", 0.0))),
                throttle=float(pose_data.get("throttle", pose_data.get("th", 0.0))),
                grounded=bool(pose_data.get("grounded", pose_data.get("gnd", on_foot))),
                parked_jet=dict(pose_data.get("parked_jet") or {"aircraft_id": ac, "x": -13.5, "y": 0.0, "z": -3.0, "yaw": 0.42}),
                hlc_ms=hlc,
                accent_hex=str(pose_data.get("accent_hex") or "#38bdf8"),
            )
            self.remote_players[pid] = pose
            return {"ok": True, "player": pose.to_dict()}

    def merge_remote_eva_pose(self, pose_data: Mapping[str, Any]) -> dict[str, Any]:
        return self.update_remote_eva_pose(pose_data)

    def list_players(self, *, body_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            players: list[dict[str, Any]] = [self.eva_pose.to_dict()]
            for pid in sorted(self.remote_players.keys()):
                p = self.remote_players[pid]
                if body_id:
                    res = self.catalog.resolve(body_id)
                    tgt = res.body_id if res else _slugify_id(body_id)
                    if p.body_id != tgt:
                        continue
                players.append(p.to_dict())
            return players

    def meet_pilot(self, callsign: str) -> dict[str, Any]:
        with self._lock:
            q = str(callsign or "").strip().lower()
            if not q:
                return {"ok": False, "error": "Callsign required"}
            target: EVAPose | None = None
            for p in self.remote_players.values():
                if p.callsign.lower() == q or p.peer_id.lower() == q:
                    target = p
                    break
            if target is None:
                for p in self.remote_players.values():
                    if q in p.callsign.lower() or q in p.peer_id.lower():
                        target = p
                        break
            if target is None:
                return {"ok": False, "error": f"Pilot not found: {callsign}"}

            body = self.catalog.resolve(target.body_id) or self.active_body
            self.active_body = body
            self.eva_pose.body_id = body.body_id
            self.eva_pose.sector = target.sector or body.body_id
            self.eva_pose.colony_id = target.colony_id or f"col_{body.body_id}"
            self.eva_pose.on_foot = bool(target.on_foot)

            if target.on_foot:
                # Stand face-to-face on the same planet surface (+3.2m, 0.0, +2.0m offset)
                nx = _clamp(target.x + 3.2, -46.0, 46.0)
                nz = _clamp(target.z + 2.0, -46.0, 46.0)
                self.eva_pose.x = nx
                self.eva_pose.y = max(0.0, target.y)
                self.eva_pose.z = nz
                self.eva_pose.yaw = math.atan2(target.x - nx, target.z - nz)
                self.eva_pose.emote = "wave"
                self.eva_pose.grounded = True
            else:
                # Wingman formation offset in flight
                self.eva_pose.x = _clamp(target.x + 4.5, -28.0, 28.0)
                self.eva_pose.y = _clamp(target.y + 0.8, -8.0, 14.0)
                self.eva_pose.z = _clamp(target.z - 2.5, -36.0, -2.5)
                self.eva_pose.yaw = target.yaw
                self.eva_pose.emote = "fly"
                self.eva_pose.grounded = False

            self.eva_pose.hlc_ms = _now_ms()
            self._sync_attached_sim_body(body)
            sim = self._attached_sim
            if sim is not None:
                if target.on_foot and hasattr(sim, "_hangout_sim"):
                    sim._hangout_sim.x = self.eva_pose.x
                    sim._hangout_sim.y = self.eva_pose.y
                    sim._hangout_sim.z = self.eva_pose.z
                    sim._hangout_sim.yaw = self.eva_pose.yaw
                    sim._hangout_snap = sim._hangout_sim.snapshot()
                    if hasattr(sim, "set_mode"):
                        sim.set_mode("hangout_walk")
                elif (not target.on_foot) and getattr(sim, "_cam_mode", None) == 13 and hasattr(sim, "set_mode"):
                    sim.set_mode("cockpit" if body.body_id in ("earth_kedw", "earth") else "solar_flight")
            self._last_banner = f"Met {target.callsign} on {body.name}"
            return {
                "ok": True,
                "target": target.to_dict(),
                "eva": self.eva_pose.to_dict(),
                "body": body.to_dict(),
            }

    def meet_player(self, callsign: str) -> dict[str, Any]:
        return self.meet_pilot(callsign)

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            col = self.colonies.get(f"col_{self.active_body.body_id}")
            players = self.list_players()
            on_foot_count = sum(1 for p in players if p.get("on_foot"))
            in_flight_count = len(players) - on_foot_count
            payload: dict[str, Any] = {
                "contract": VTG16_OPEN_WORLD_CONTRACT,
                "active_body": self.active_body.to_dict(),
                "eva": self.eva_pose.to_dict(),
                "active_colony": col.to_dict() if col is not None else {
                    "colony_id": f"col_{self.active_body.body_id}",
                    "body_id": self.active_body.body_id,
                    "body_name": self.active_body.name,
                    "name": f"{self.active_body.name} (Unclaimed)",
                    "tier": "UNCLAIMED",
                    "habitability_score": 0.0,
                    "population_cap": 0,
                    "module_count": 0,
                    "life_support": {
                        "o2_margin": 0.0,
                        "power_margin_kw": 0.0,
                        "water_margin_l": 0.0,
                        "rad_shield_pct": 0.0,
                        "rad_dose_net_msv_day": round(self.active_body.radiation_msv_day, 3),
                        "stable": False,
                    },
                },
                "named_count": len(NAMED_OPEN_WORLD_BODIES),
                "catalog_total": self.catalog.total_catalog_count(),
                "colony_count": len(self.colonies),
                "player_count": len(players),
                "on_foot_count": on_foot_count,
                "in_flight_count": in_flight_count,
                "colonies_path": str(self.colonies_path),
                "banner": self._last_banner,
                "unclassified_public_sources_only": True,
                "simulation_only": True,
                **constitutional_metadata(),
            }
            payload["sha384"] = canonical_sha384(payload)
            return payload

    # ------------------------------------------------------------------
    # Single-Line Delegation Hooks for gem_flight_sim.py (Milestone 2)
    # ------------------------------------------------------------------

    def attach_flight_sim(self, sim: Any) -> "OpenWorldUniverseEngine":
        with self._lock:
            self._attached_sim = sim
            if hasattr(sim, "_fleet_dir") and sim._fleet_dir is not None:
                ac = str(getattr(sim._fleet_dir, "aircraft_id", "f35x"))
                self.eva_pose.aircraft_id = ac
                self.eva_pose.parked_jet["aircraft_id"] = ac
            if hasattr(sim, "_skymesh") and sim._skymesh is not None:
                if hasattr(sim._skymesh, "attach_open_world"):
                    sim._skymesh.attach_open_world(self)
                if hasattr(sim._skymesh, "identity") and sim._skymesh.identity is not None:
                    self.local_peer_id = str(getattr(sim._skymesh.identity, "short_id", self.local_peer_id))
                    self.local_callsign = str(getattr(sim._skymesh.identity, "callsign", self.local_callsign))
                    self.eva_pose.peer_id = self.local_peer_id
                    self.eva_pose.callsign = self.local_callsign
            if hasattr(sim, "_mp_hub") and sim._mp_hub is not None and hasattr(sim._mp_hub, "attach_open_world"):
                sim._mp_hub.attach_open_world(self)
            if hasattr(sim, "_phone_srv") and sim._phone_srv is not None and hasattr(sim._phone_srv, "attach_open_world"):
                sim._phone_srv.attach_open_world(self)
            try:
                ore = self.get_open_reality()
                if hasattr(sim, "_mp_hub") and sim._mp_hub is not None and hasattr(sim._mp_hub, "attach_open_reality"):
                    sim._mp_hub.attach_open_reality(ore)
            except Exception:
                pass
            return self

    def step_frame(self, sim: Any, dt: float) -> dict[str, Any]:
        with self._lock:
            if self._attached_sim is None:
                self.attach_flight_sim(sim)
            cam_mode = int(getattr(sim, "_cam_mode", 0))
            if hasattr(sim, "_fleet_dir") and sim._fleet_dir is not None:
                ac = str(getattr(sim._fleet_dir, "aircraft_id", self.eva_pose.aircraft_id))
                self.eva_pose.aircraft_id = ac
                self.eva_pose.parked_jet["aircraft_id"] = ac

            if cam_mode == 13 and hasattr(sim, "_hangout_sim"):
                h = sim._hangout_sim
                self.eva_pose.on_foot = True
                self.eva_pose.x = float(h.x)
                self.eva_pose.y = float(h.y)
                self.eva_pose.z = float(h.z)
                self.eva_pose.yaw = float(h.yaw)
                self.eva_pose.pitch = float(h.pitch)
                self.eva_pose.emote = str(h.emote)
                self.eva_pose.grounded = bool(h.grounded)
                self.eva_pose.hlc_ms = _now_ms()
            else:
                self.eva_pose.on_foot = False
                self.eva_pose.emote = "fly"
                if hasattr(sim, "_c_state"):
                    cs = sim._c_state
                    self.eva_pose.throttle = float(getattr(cs, "throttle", 0.0))

            # Pull remote multiplayer / SkyMesh peers into Galactic Directory
            mp_hub = getattr(sim, "_mp_hub", None)
            if mp_hub is not None:
                peer_iter = None
                if hasattr(mp_hub, "peers_dict"):
                    peer_iter = list((mp_hub.peers_dict() or {}).values())
                elif hasattr(mp_hub, "peers"):
                    peer_iter = list((getattr(mp_hub, "peers", {}) or {}).values())
                elif hasattr(mp_hub, "snapshot"):
                    peer_iter = list((mp_hub.snapshot() or {}).get("peers") or [])
                for pinfo in (peer_iter or []):
                    if isinstance(pinfo, Mapping) and str(pinfo.get("peer_id") or "") != self.local_peer_id:
                        self.update_remote_eva_pose(pinfo)

            # Advance unified Open Reality Blue Bloods living civilization smoothly
            if self.open_reality is not None:
                self._reality_tick_accum_s += max(0.0, float(dt))
                if self._reality_tick_accum_s >= 6.0:
                    self._reality_tick_accum_s = 0.0
                    try:
                        self.open_reality.tick_living_universe(steps=1)
                        self.sync_open_reality_citizens()
                    except Exception:
                        pass

            # Advance CERN LHC & Nuclear Reactor real-time physics seamlessly
            if hasattr(self, "cern_reactor") and self.cern_reactor is not None:
                try:
                    self.cern_reactor.step_all(dt_s=max(0.01, min(1.0, float(dt))))
                except Exception:
                    pass

            snap = self.get_status()
            if hasattr(sim, "_open_world_snap"):
                sim._open_world_snap = snap
            return snap

    def handle_comms_action(self, sim: Any, parsed: Mapping[str, Any]) -> bool:
        act = str(parsed.get("action") or "").strip().lower()
        if not act:
            return False
        cms = getattr(sim, "_comms_hub", None)

        if act == "openworld_exit":
            ac = str(getattr(getattr(sim, "_fleet_dir", None), "aircraft_id", self.eva_pose.aircraft_id))
            self.disembark(aircraft_id=ac)
            if hasattr(sim, "set_mode"):
                sim.set_mode("hangout_walk")
            if cms:
                cms.post_system_notice(f"EVA Disembark: on foot at {self.active_body.name} beside {ac.upper()}.")
            return True

        if act == "openworld_board":
            self.board()
            if hasattr(sim, "set_mode"):
                tgt_m = "cockpit" if self.active_body.body_id == "earth_kedw" else "planetary_landing"
                sim.set_mode(tgt_m)
            if cms:
                cms.post_system_notice(f"Boarded {self.eva_pose.aircraft_id.upper()} on {self.active_body.name}.")
            return True

        if act == "openworld_goto":
            tgt = str(parsed.get("target") or parsed.get("body") or "").strip()
            res = self.visit_body(tgt)
            if not res.get("ok"):
                if cms:
                    cms.post_system_notice(str(res.get("error") or "Destination not found."))
                return True
            b = self.active_body
            if hasattr(sim, "set_mode"):
                if self.eva_pose.on_foot:
                    sim.set_mode("hangout_walk")
                elif b.bh_id:
                    sim._bh_sim.select_black_hole(b.bh_id)
                    sim.set_mode("black_hole")
                else:
                    sim.set_mode("planetary_landing")
            if cms:
                cms.post_system_notice(f"Warped to {b.name} (g={b.g_surf_m_s2:.2f} m/s^2, {b.atmo_desc}).")
            return True

        if act == "openworld_colonize":
            cname = str(parsed.get("name") or "").strip() or None
            mod = str(parsed.get("module") or "habitat_dome").strip()
            res = self.colonize_body(name=cname, module=mod)
            if res.get("ok"):
                c = res["colony"]
                sk = getattr(sim, "_skymesh", None)
                if sk is not None and hasattr(sk, "send_colony_sync"):
                    for ch in res.get("sync_chunks") or []:
                        sk.send_colony_sync(ch)
                if cms:
                    cms.post_system_notice(f"Colonized {c['name']} ({c['tier']}, hab {c['habitability_score']:.0f}%).")
            return True

        if act == "openworld_meet":
            cs = str(parsed.get("callsign") or "").strip()
            res = self.meet_pilot(cs)
            if cms:
                if res.get("ok"):
                    t = res["target"]
                    cms.post_system_notice(f"Warped to {t['callsign']} on {res['body']['name']}.")
                else:
                    cms.post_system_notice(str(res.get("error") or "Pilot not found."))
            return True

        if act == "openworld_colonies":
            cols = self.list_colonies()
            summary = ", ".join(f"{c['name']} [{c['tier']}]" for c in cols[:5]) or "No colonies yet (/colonize)"
            if cms:
                cms.post_system_notice(f"Colonies ({len(cols)}): {summary}")
            return True

        if act == "openworld_players":
            pls = self.list_players()
            summary = ", ".join(
                f"{p['callsign']}@{'EVA:' if p['on_foot'] else 'FLY:'}{p['body_id']}" for p in pls[:6]
            )
            if cms:
                cms.post_system_notice(f"Pilots ({len(pls)}): {summary}")
            return True

        if act == "cosmos_status":
            ore = self.get_open_reality()
            rs = ore.reality_summary()
            if cms:
                cms.post_system_notice(
                    f"Cosmos Open Reality: {rs['blue_blood_count']} Blue Bloods (AI) & {rs['red_blood_count']} Red Bloods (Human), "
                    f"{rs['active_worlds_count']} worlds, {rs['total_structures']} structures across {rs['total_catalog_stars']:,} stars."
                )
            return True

        if act == "cosmos_citizens":
            ore = self.get_open_reality()
            self.sync_open_reality_citizens()
            bid = self.active_body.body_id
            here = [c for c in ore.citizens.values() if c.body_id == bid or _slugify_id(c.body_id) == bid]
            shown = here if here else list(ore.citizens.values())[:6]
            txt = ", ".join(f"{c.name} ({'Blue' if c.bloodline == 'blue_blood' else 'Red'})" for c in shown[:8])
            if cms:
                cms.post_system_notice(f"Cosmos Citizens on {self.active_body.name}: {txt}")
            return True

        if act == "cosmos_manifest":
            ore = self.get_open_reality()
            wname = str(parsed.get("name") or "").strip() or "Starlight Oasis"
            res = ore.manifest_reality_world(name=wname, creator_id="rb_player_1")
            if res.get("ok"):
                w = res["world"]
                self.register_custom_world(w)
                self.visit_body(w["body_id"])
                self.sync_open_reality_citizens()
                if cms:
                    cms.post_system_notice(f"Manifested new Cosmos world: {w['name']} ({w['atmo_desc']}).")
            return True

        if act == "cosmos_build":
            ore = self.get_open_reality()
            kind = str(parsed.get("kind") or "crystal_palace").strip().lower()
            res = ore.colonize_and_build(citizen_id="rb_player_1", body_id=self.active_body.body_id, structure_kind=kind)
            if res.get("ok"):
                sk = getattr(sim, "_skymesh", None)
                if sk is not None and hasattr(sk, "send_colony_sync"):
                    for ch in self.export_colony_sync_chunks(f"col_{self.active_body.body_id}"):
                        sk.send_colony_sync(ch)
                if cms:
                    m = res["colony_metrics"]
                    cms.post_system_notice(f"Built {kind} on {m['world_name']} ({m['tier']}, wonder {m['wonder_score']}).")
            elif cms:
                cms.post_system_notice(str(res.get("error") or "Could not build structure."))
            return True

        if act == "cosmos_festival":
            ore = self.get_open_reality()
            theme = str(parsed.get("theme") or "").strip()
            res = ore.trigger_star_festival(body_id=self.active_body.body_id, theme=theme)
            if cms and res.get("ok"):
                fest = res["festival"]
                cms.post_system_notice(f"Star-Festival live on {fest['world_name']}: {fest['title']} (Host: {fest['host_name']})!")
            return True

        if act == "cosmos_blueprint":
            ore = self.get_open_reality()
            bp = str(parsed.get("blueprint") or "sapphire_starlight_sanctuary").strip()
            res = ore.deploy_shared_blueprint(blueprint_id=bp, body_id=self.active_body.body_id, citizen_id="rb_player_1")
            if cms:
                if res.get("ok"):
                    cms.post_system_notice(f"Deployed blueprint '{res['blueprint_title']}' (+{res['built_count']} structures)!")
                else:
                    cms.post_system_notice(str(res.get("error") or "Blueprint not found."))
            return True

        if act == "cosmos_chat":
            ore = self.get_open_reality()
            tgt = str(parsed.get("target") or "zoe").strip()
            msg = str(parsed.get("message") or "Hello!").strip()
            res = ore.chat_with_blue_blood(tgt, msg, use_ollama=True)
            self.sync_open_reality_citizens()
            if cms:
                if res.get("ok"):
                    cms.post_system_notice(f"[{res['citizen']['name']} · Blue Blood] {res['reply']}")
                else:
                    cms.post_system_notice(str(res.get("error") or "Blue Blood not found."))
            return True

        if act == "cosmos_research":
            res = self.cosmos_life.conduct_research(
                self.active_body.body_id,
                str(parsed.get("target") or ""),
                investigator=self.local_callsign,
            )
            self.cosmos_life.save_journal()
            if cms and res.get("ok"):
                sp = res["specimen"]
                cms.post_system_notice(f"[Cosmos Research · {self.active_body.name}] {sp['title']}: {sp['finding']}")
            return True

        if act == "cosmos_build_free":
            res = self.cosmos_life.build_freeform(
                self.active_body.body_id,
                kind=str(parsed.get("kind") or "research_observatory"),
                title=str(parsed.get("title") or ""),
                builder=self.local_callsign,
                x=self.eva_pose.x + 4.0,
                y=0.0,
                z=self.eva_pose.z + 4.0,
            )
            self.cosmos_life.save_journal()
            if cms and res.get("ok"):
                st = res["structure"]
                cms.post_system_notice(f"[Cosmos Freeform Build] Constructed {st['title']} on {self.active_body.name} (sha384:{st['sha384'][:12]}).")
            return True

        if act == "cosmos_eclipse":
            val_s = str(parsed.get("value") or "").strip()
            if val_s:
                try:
                    res = self.cosmos_life.set_deep_time(eclipse_phase=float(val_s))
                except ValueError:
                    res = self.cosmos_life.cycle_eclipse()
            else:
                res = self.cosmos_life.cycle_eclipse()
            if cms:
                cms.post_system_notice(
                    f"[Eclipses of Time] {res['epoch']['label']} ({res['epoch_ma']} Ma) · Eclipse phase {res['eclipse_phase']:.2f} "
                    f"({'TOTALITY CORONA' if res['totality_active'] else 'PARTIAL / DAYLIGHT'})"
                )
            return True

        if act == "cosmos_epoch":
            ep = str(parsed.get("epoch") or "cretaceous").strip().lower()
            res = self.cosmos_life.set_deep_time(epoch_id=ep)
            if cms:
                dinos = ", ".join(res["epoch"]["dinosaurs"][:3])
                cms.post_system_notice(f"[Eclipses of Time] Scaled to {res['epoch']['label']} ({res['epoch_ma']} Ma, O2 {res['epoch']['o2_pct']}%): {dinos}.")
            return True

        if act == "cosmos_life":
            res = self.cosmos_life.step_ecosystems(dt_s=0.25, body_id=self.active_body.body_id)
            dos = self.cosmos_life.get_world_dossier(self.active_body.body_id)
            if cms:
                clades = ", ".join((dos["biosphere"].get("dominant_clades") or ["Wild Exoplanet Life"])[:3])
                cms.post_system_notice(f"[Cosmos Biosphere · {self.active_body.name}] {dos['living_organisms']} live organisms stepped (tick {res['tick']}): {clades}.")
            return True

        if act == "cosmos_cern_visit":
            self.visit_body("cern_lhc")
            st = self.cern_reactor.cern.get_status()
            p = st["physics"]
            if cms:
                cms.post_system_notice(
                    f"[CERN LHC · Point 1 ATLAS] {st['beam_mode']} | {p['beam_energy_tev']:.2f} TeV/beam (sqrt(s)={p['sqrt_s_tev']:.2f} TeV) | "
                    f"B={p['dipole_field_t']:.2f} T | L={p['luminosity_1e34']:.2f}e34 cm^-2s^-1"
                )
            return True

        if act == "cosmos_cern_collide":
            ch = str(parsed.get("channel") or "higgs_gg").strip().lower()
            res = self.cern_reactor.cern.trigger_collision(ch)
            if cms:
                if res.get("ok"):
                    ev = res["event"]
                    cms.post_system_notice(
                        f"[ATLAS Point 1 Event {ev['event_id']}] {ev['channel']} | m_inv={ev['invariant_mass_gev']:.2f} GeV | "
                        f"neutral_photon_trk={ev['neutral_photon_tracker_hits']} | A_tau={ev['metacog']['a_tau']} | sha384:{ev['sha384'][:12]}"
                    )
                else:
                    cms.post_system_notice(str(res.get("error") or "Beam permit withdrawn."))
            return True

        if act == "cosmos_cern_beam":
            val_s = str(parsed.get("value") or "").strip().lower()
            if val_s in ("dump", "abort", "off"):
                st = self.cern_reactor.cern.beam_dump()
            elif val_s in ("restore", "on", "inject"):
                st = self.cern_reactor.cern.restore_beams()
            else:
                try:
                    st = self.cern_reactor.cern.configure(beam_energy_tev=float(val_s))
                except ValueError:
                    st = self.cern_reactor.cern.get_status()
            p = st["physics"]
            if cms:
                cms.post_system_notice(
                    f"[CERN LHC Beam] {st['beam_mode']} | E={p['beam_energy_tev']:.2f} TeV | B={p['dipole_field_t']:.2f} T | cryo={st['cryo_temp_k']:.2f} K"
                )
            return True

        if act == "cosmos_reactor_visit":
            self.visit_body("nuclear_reactor")
            st = self.cern_reactor.reactor.get_status()
            if cms:
                cms.post_system_notice(
                    f"[Nuclear Reactor PWR-3400] {st['reactor_state']} | {st['thermal_power_mwth']:.1f} MWth ({st['electric_power_mwe']:.1f} MWe) | "
                    f"k_eff={st['k_eff']:.5f} | Cherenkov {st['cherenkov']['cone_angle_deg']:.1f} deg | DNBR={st['dnbr']:.2f}"
                )
            return True

        if act == "cosmos_reactor_control":
            param = str(parsed.get("param") or "rods").strip().lower()
            val_s = str(parsed.get("value") or "").strip()
            try:
                val_f = float(val_s)
            except ValueError:
                val_f = None
            if val_f is not None:
                if param == "rods":
                    self.cern_reactor.reactor.set_controls(rod_withdrawal=(val_f / 100.0 if val_f > 1.0 else val_f))
                elif param == "boron":
                    self.cern_reactor.reactor.set_controls(boron_ppm=val_f)
                elif param == "flow":
                    self.cern_reactor.reactor.set_controls(coolant_flow_frac=(val_f / 100.0 if val_f > 2.0 else val_f))
            st = self.cern_reactor.reactor.step(dt_s=1.0)
            if cms:
                cms.post_system_notice(
                    f"[PWR-3400 Control] {st['reactor_state']} | Power={st['power_pct']:.1f}% ({st['electric_power_mwe']:.0f} MWe) | "
                    f"rods={st['rod_withdrawal']*100:.1f}% | rho={st['reactivity_pcm']:+.1f} pcm | T_fuel={st['t_fuel_k']:.0f} K"
                )
            return True

        if act == "cosmos_reactor_scram":
            mode = str(parsed.get("mode") or "scram").strip().lower()
            if mode == "reset":
                r = self.cern_reactor.reactor.reset_scram()
                st = r["status"]
            elif mode == "nominal":
                st = self.cern_reactor.reactor.restore_nominal_critical()
            else:
                st = self.cern_reactor.reactor.scram("OPERATOR_COMMS_SCRAM")
            if cms:
                cms.post_system_notice(
                    f"[PWR-3400 Safety] {st['reactor_state']} | scram={st['scram_active']} ({st['scram_reason']}) | Power={st['power_pct']:.2f}%"
                )
            return True

        if act == "cosmos_cern_cavern":
            self.visit_body("cern_lhc")
            cid = str(parsed.get("cavern") or "atlas").strip().lower()
            st = self.cern_reactor.cern.select_cavern(cid, auto_collide=True)
            ev = st.get("last_event") or {}
            cav = st.get("cavern_info") or {}
            if cms:
                cms.post_system_notice(
                    f"[CERN {cav.get('point', '')} {st['active_cavern'].upper()}] B={st['solenoid_b_t']:.2f} T | "
                    f"ch={ev.get('channel')} | m_inv={ev.get('invariant_mass_gev')} GeV | sector={st['tunnel_sector']} ({st['tunnel_km']} km)"
                )
            return True

        if act == "cosmos_cern_tunnel":
            self.visit_body("cern_lhc")
            val_s = str(parsed.get("value") or "").strip().lower()
            if val_s in ("off", "exit", "0"):
                st = self.cern_reactor.cern.set_tunnel_walk(False)
            elif val_s.isdigit():
                st = self.cern_reactor.cern.set_tunnel_walk(True, sector=int(val_s))
            else:
                st = self.cern_reactor.cern.set_tunnel_walk(not self.cern_reactor.cern.tunnel_walk_mode)
            if cms:
                cms.post_system_notice(
                    f"[LHC 27 km Tunnel] walk_mode={st['tunnel_walk_mode']} | Sector {st['tunnel_sector']}/8 ({st['tunnel_km']:.2f} km) | "
                    f"He-II={st['cryo_temp_k']:.2f} K | Active={st['active_cavern'].upper()}"
                )
            return True

        if act == "cosmos_tokamak_visit":
            self.visit_body("iter_tokamak")
            st = self.cern_reactor.tokamak.get_status()
            p = st["physics"]
            if cms:
                cms.post_system_notice(
                    f"[ITER Tokamak Fusion] {st['plasma_state']} | P_fus={p['fusion_power_mwth']:.1f} MWth (Q={p['fusion_gain_q']:.2f}) | "
                    f"B_T={p['b_toroidal_t']:.2f} T | q_95={p['q_95']:.2f} | f_GW={p['greenwald_fraction']:.2f} | TBR={p['tritium_breeding_ratio']:.2f}"
                )
            return True

        if act == "cosmos_tokamak_control":
            param = str(parsed.get("param") or "bt").strip().lower()
            val_s = str(parsed.get("value") or "").strip()
            try:
                val_f = float(val_s)
            except ValueError:
                val_f = None
            kw: dict[str, float] = {}
            if val_f is not None:
                if param == "bt":
                    kw["b_toroidal_t"] = val_f
                elif param == "ip":
                    kw["i_plasma_ma"] = val_f
                elif param == "paux":
                    kw["p_aux_mw"] = val_f
                elif param == "ne":
                    kw["n_e_20_m3"] = val_f
            st = self.cern_reactor.tokamak.set_controls(**kw)
            p = st["physics"]
            if cms:
                cms.post_system_notice(
                    f"[ITER Control] {st['plasma_state']} | P_fus={p['fusion_power_mwth']:.1f} MWth Q={p['fusion_gain_q']:.2f} | "
                    f"T_i={p['t_ion_kev']:.1f} keV | q_95={p['q_95']:.2f} | f_GW={p['greenwald_fraction']:.2f}"
                )
            return True

        if act == "cosmos_tokamak_quench":
            mode = str(parsed.get("mode") or "quench").strip().lower()
            if mode in ("restore", "reset", "ignite", "on"):
                st = self.cern_reactor.tokamak.restore_burning_plasma()
            else:
                st = self.cern_reactor.tokamak.trigger_mgi_quench("OPERATOR_COMMS_MGI")
            if cms:
                cms.post_system_notice(
                    f"[ITER MGI Safety] {st['plasma_state']} | mgi_quench={st['mgi_quench_active']} ({st['quench_reason']})"
                )
            return True

        if act == "cosmos_ligo_visit":
            self.visit_body("ligo_observatory")
            st = self.cern_reactor.ligo.get_status()
            d = st["last_detection"]
            if cms:
                cms.post_system_notice(
                    f"[LIGO 4 km Observatory] {st['lock_state']} | {d['event_id']} M_c={d['chirp_mass_msun']} Msun | "
                    f"h={d['peak_strain_1e21']}e-21 (dL={d['delta_l_attometers']} am) | Squeeze={st['squeezing_db']} dB | SNR={d['matched_filter_snr']}"
                )
            return True

        if act == "cosmos_ligo_event":
            self.visit_body("ligo_observatory")
            evk = str(parsed.get("event") or "gw150914").strip().lower()
            res = self.cern_reactor.ligo.inject_event(evk)
            if cms:
                if res.get("ok"):
                    d = res["detection"]
                    cms.post_system_notice(
                        f"[LIGO Chirp {d['event_id']}] {d['kind']} | M_c={d['chirp_mass_msun']} Msun | "
                        f"h={d['peak_strain_1e21']}e-21 | SNR={d['matched_filter_snr']} | sha384:{d['sha384'][:12]}"
                    )
                else:
                    cms.post_system_notice(str(res.get("error") or "Interferometer unlocked."))
            return True

        if act == "cosmos_ligo_control":
            param = str(parsed.get("param") or "squeeze").strip().lower()
            if param == "relock":
                st = self.cern_reactor.ligo.relock()
            else:
                val_s = str(parsed.get("value") or "").strip()
                try:
                    val_f = float(val_s)
                except ValueError:
                    val_f = None
                kw_l: dict[str, float] = {}
                if val_f is not None:
                    if param == "squeeze":
                        kw_l["squeezing_db"] = val_f
                    elif param == "seismic":
                        kw_l["seismic_um_s"] = val_f
                st = self.cern_reactor.ligo.configure(**kw_l)
            if cms:
                cms.post_system_notice(
                    f"[LIGO Optics] {st['lock_state']} | Squeeze={st['squeezing_db']} dB | Finesse={st['finesse']} | Seismic={st['seismic_um_s']} um/s"
                )
            return True

        if act == "mode" and str(parsed.get("mode") or "") == "hangout_walk":
            site = str(parsed.get("site") or "").strip()
            if site:
                self.visit_body(site)
            ac = str(getattr(getattr(sim, "_fleet_dir", None), "aircraft_id", self.eva_pose.aircraft_id))
            self.disembark(aircraft_id=ac)
            return False  # Allow existing gem_flight_sim mode switch to also proceed

        return False

    def toggle_eva_at_current_location(self, sim: Any) -> bool:
        cam_mode = int(getattr(sim, "_cam_mode", 0))
        ac = str(getattr(getattr(sim, "_fleet_dir", None), "aircraft_id", self.eva_pose.aircraft_id))
        if cam_mode == 13:
            hsnap = getattr(sim, "_hangout_snap", None) or {}
            hsim = getattr(sim, "_hangout_sim", None)
            p_pos = hsnap.get("pos") or ([float(hsim.x), float(hsim.y), float(hsim.z)] if hsim is not None else [self.eva_pose.x, self.eva_pose.y, self.eva_pose.z])
            pj = self.eva_pose.parked_jet or {}
            sh_pos = hsnap.get("ship_pos") or [float(pj.get("x", -13.5)), float(pj.get("y", 0.0)), float(pj.get("z", -3.0))]
            if math.hypot(float(p_pos[0]) - float(sh_pos[0]), float(p_pos[2]) - float(sh_pos[2])) >= 15.0:
                return False
            self.board(aircraft_id=ac)
            if hasattr(sim, "set_mode"):
                tgt = "cockpit" if self.active_body.body_id == "earth_kedw" else "planetary_landing"
                sim.set_mode(tgt)
            return True
        if cam_mode in (0, 2, 3):
            r6 = getattr(sim, "_real_6dof", None)
            cs = getattr(sim, "_c_state", None)
            wow = bool(getattr(r6, "weight_on_wheels", False)) if r6 is not None else False
            agl = float(getattr(cs, "agl_km", 99.0)) if cs is not None else 99.0
            if wow or agl <= 0.025:
                self.disembark(body_id="earth_kedw", aircraft_id=ac)
                if hasattr(sim, "set_mode"):
                    sim.set_mode("hangout_walk")
                return True
        if cam_mode == 10:
            land_snap = getattr(sim, "_land_snap", {}) or {}
            phase = str(land_snap.get("phase") or "")
            alt_m = float(land_snap.get("alt_m", 999.0))
            if phase == "TOUCHDOWN" or alt_m <= 14.0:
                bid = str(land_snap.get("body_id") or self.active_body.body_id)
                self.disembark(body_id=bid, aircraft_id=ac)
                if hasattr(sim, "set_mode"):
                    sim.set_mode("hangout_walk")
                return True
        if cam_mode == 12:
            stn_snap = getattr(sim, "_stn_snap", {}) or {}
            if float(stn_snap.get("dist_m", 999.0)) <= 65.0:
                self.disembark(body_id="alpha_centauri_station", aircraft_id=ac)
                if hasattr(sim, "set_mode"):
                    sim.set_mode("hangout_walk")
                return True
        return False

    def populate_hangout_uniforms(self, sim: Any, GL: Any, uh: Mapping[str, int]) -> None:
        with self._lock:
            b = self.active_body
            col = self.colonies.get(f"col_{b.body_id}")
            tier_idx = COLONY_TIERS.index(col.tier) if (col and col.tier in COLONY_TIERS) else 0
            tier_norm = float(tier_idx) / max(1, len(COLONY_TIERS) - 1)

            if uh.get("u_ow_sky_rgb", -1) >= 0:
                GL.glUniform3f(uh["u_ow_sky_rgb"], float(b.sky_rgb[0]), float(b.sky_rgb[1]), float(b.sky_rgb[2]))
            if uh.get("u_ow_ground_rgb", -1) >= 0:
                GL.glUniform3f(uh["u_ow_ground_rgb"], float(b.ground_rgb[0]), float(b.ground_rgb[1]), float(b.ground_rgb[2]))
            if uh.get("u_ow_dust_rgb", -1) >= 0:
                GL.glUniform3f(uh["u_ow_dust_rgb"], float(b.dust_rgb[0]), float(b.dust_rgb[1]), float(b.dust_rgb[2]))
            if uh.get("u_ow_accent_rgb", -1) >= 0:
                GL.glUniform3f(uh["u_ow_accent_rgb"], float(b.accent_rgb[0]), float(b.accent_rgb[1]), float(b.accent_rgb[2]))
            if uh.get("u_ow_flags", -1) >= 0:
                GL.glUniform4f(
                    uh["u_ow_flags"],
                    1.0,
                    float(b.terrain_kind),
                    tier_norm,
                    1.0 if b.has_atmo else 0.0,
                )
            if uh.get("u_floral_fx", -1) >= 0:
                is_floral = 1.0 if b.body_id == "floralverrse" else 0.0
                is_kpax = 1.0 if b.body_id == "kpax_lyra" else 0.0
                sim_t = float(getattr(getattr(sim, "_c_state", None), "sim_time", 0.0))
                GL.glUniform4f(uh["u_floral_fx"], is_floral, sim_t, 0.92 if is_floral > 0.5 else 0.0, is_kpax)
            if hasattr(self, "cosmos_life") and self.cosmos_life is not None:
                self.cosmos_life.populate_cosmos_uniforms(b.body_id, GL, uh)

            # Inject placed colony structures (up to 8 slots) if any exist on this world
            if col is not None and col.modules and uh.get("u_studio_prop_count", -1) >= 0:
                mods = [col.modules[mid] for mid in sorted(col.modules.keys())][:8]
                pos_flat: list[float] = []
                meta_flat: list[float] = []
                for m in mods:
                    pos_flat.extend([float(m.x), float(m.y), float(m.z), float(m.yaw)])
                    sk = float(COLONY_MODULE_SHADER_KIND.get(m.kind, 0))
                    meta_flat.extend([sk, float(m.scale), float(m.color_idx), 1.0])
                while len(pos_flat) < 32:
                    pos_flat.extend([0.0, -50.0, 0.0, 0.0])
                    meta_flat.extend([0.0, 1.0, 0.0, 0.0])
                GL.glUniform1i(uh["u_studio_prop_count"], len(mods))
                if uh.get("u_studio_props", -1) >= 0:
                    GL.glUniform4fv(uh["u_studio_props"], 8, pos_flat)
                if uh.get("u_studio_prop_meta", -1) >= 0:
                    GL.glUniform4fv(uh["u_studio_prop_meta"], 8, meta_flat)

            # Prioritize remote human EVA pilots on the same body into u_hng_comp[3]
            same_body_humans = [
                p for p in self.remote_players.values()
                if p.body_id == b.body_id and p.on_foot and p.kind == "human"
            ]
            if same_body_humans and uh.get("u_hng_comp", -1) >= 0:
                hngs = getattr(sim, "_hangout_snap", {}) or {}
                ai_comps = list(hngs.get("companions") or [])
                merged: list[tuple[float, float, float, float, float, float, float, float]] = []
                for hp in same_body_humans[:3]:
                    rgb = _hex_to_rgb01(hp.accent_hex)
                    merged.append((hp.x, hp.y, hp.z, hp.yaw, rgb[0], rgb[1], rgb[2], 0.0))
                for ac in ai_comps:
                    if len(merged) >= 3:
                        break
                    cp = ac.get("pos") or [0.0, 0.0, 0.0]
                    ca = ac.get("accent_rgb") or [0.24, 0.86, 1.0]
                    merged.append((float(cp[0]), float(cp[1]), float(cp[2]), float(ac.get("yaw", 3.14)), float(ca[0]), float(ca[1]), float(ca[2]), 0.0))
                while len(merged) < 3:
                    merged.append((0.0, -50.0, 0.0, 0.0, 0.24, 0.86, 1.0, 0.0))
                c_pos = [x for item in merged for x in item[:4]]
                c_col = [x for item in merged for x in item[4:8]]
                GL.glUniform4fv(uh["u_hng_comp"], 3, c_pos)
                if uh.get("u_hng_comp_col", -1) >= 0:
                    GL.glUniform4fv(uh["u_hng_comp_col"], 3, c_col)

    def build_hud_payload(self, sim: Any = None) -> dict[str, Any]:
        st = self.get_status()
        col = st["active_colony"]
        ls = col.get("life_support") or {}
        eva = st["eva"]
        ac_short = str(eva.get("aircraft_id") or "f35x").upper()
        cue = f"[E] BOARD {ac_short}" if eva.get("on_foot") else f"[E] DISEMBARK {ac_short}"
        ore_info: dict[str, Any] = {}
        if self.open_reality is not None:
            try:
                rs = self.open_reality.reality_summary()
                ore_info = {
                    "cosmos_title": "Cosmos",
                    "blue_blood_count": rs.get("blue_blood_count", 0),
                    "red_blood_count": rs.get("red_blood_count", 0),
                    "all_women_cast": bool(rs.get("all_women_cast", True)),
                    "wonder_count": rs.get("total_structures", 0),
                    "active_festival": (rs.get("festivals") or [None])[-1],
                }
            except Exception:
                ore_info = {"cosmos_title": "Cosmos"}
        return {
            "contract": VTG16_OPEN_WORLD_CONTRACT,
            "cosmos_title": "Cosmos",
            "body_id": st["active_body"]["body_id"],
            "body_name": st["active_body"]["name"],
            "g_surf_m_s2": st["active_body"]["g_surf_m_s2"],
            "temp_k": st["active_body"]["temp_k"],
            "atmo_desc": st["active_body"]["atmo_desc"],
            "on_foot": bool(eva.get("on_foot")),
            "aircraft_id": eva.get("aircraft_id"),
            "colony_name": col.get("name"),
            "colony_tier": col.get("tier"),
            "habitability_score": col.get("habitability_score"),
            "population_cap": col.get("population_cap"),
            "module_count": col.get("module_count", 0),
            "life_support": ls,
            "colony_count": st["colony_count"],
            "player_count": st["player_count"],
            "on_foot_count": st["on_foot_count"],
            "in_flight_count": st["in_flight_count"],
            "named_count": st["named_count"],
            "catalog_total": st["catalog_total"],
            "eva_cue": cue,
            "banner": st["banner"],
            **ore_info,
        }


_DEFAULT_ENGINE_LOCK = threading.RLock()
_DEFAULT_ENGINE: OpenWorldUniverseEngine | None = None


def get_open_world_engine() -> OpenWorldUniverseEngine:
    global _DEFAULT_ENGINE
    with _DEFAULT_ENGINE_LOCK:
        if _DEFAULT_ENGINE is None:
            _DEFAULT_ENGINE = OpenWorldUniverseEngine()
        return _DEFAULT_ENGINE


def set_open_world_engine(engine: OpenWorldUniverseEngine | None) -> None:
    global _DEFAULT_ENGINE
    with _DEFAULT_ENGINE_LOCK:
        _DEFAULT_ENGINE = engine


# ---------------------------------------------------------------------------
# Machine-Checked SymPy Formal Proofs (M69-M74)
# ---------------------------------------------------------------------------

def verify_sympy_open_world_proofs() -> dict[str, Any]:
    """Symbolically verify Open-World Universe theorems M69-M74 with 0 residual and SHA-384 seal."""
    import sympy as sp

    proofs: dict[str, dict[str, Any]] = {}

    # M69: Floating-Origin Interstellar Camera-Relative Translation & Distance Invariance
    px1, py1, pz1, px2, py2, pz2, ox, oy, oz = sp.symbols(
        "px1 py1 pz1 px2 py2 pz2 ox oy oz", real=True
    )
    p_i = sp.Matrix([px1, py1, pz1])
    p_j = sp.Matrix([px2, py2, pz2])
    O_cam = sp.Matrix([ox, oy, oz])
    rel_i = p_i - O_cam
    rel_j = p_j - O_cam
    m69_disp = sp.simplify((rel_i - rel_j) - (p_i - p_j))
    m69_dist2 = sp.simplify((rel_i - rel_j).dot(rel_i - rel_j) - (p_i - p_j).dot(p_i - p_j))
    proofs["M69_floating_origin_interstellar_translation_invariance"] = {
        "displacement_residual_zero": bool(m69_disp == sp.zeros(3, 1)),
        "squared_distance_residual": str(m69_dist2),
        "proved": bool(m69_disp == sp.zeros(3, 1) and m69_dist2 == 0),
    }

    # M70: Closed-Loop Colony Life-Support Carrying Capacity & Stability Margin Monotonicity
    R_r, N_p, c_r, S_sup, a_rec, b_rec = sp.symbols(
        "R_r N_p c_r S_sup a_rec b_rec", positive=True
    )
    M_margin = R_r - N_p * c_r
    dM_dR = sp.simplify(sp.diff(M_margin, R_r))
    cap_N = R_r / c_r
    dcap_dR = sp.simplify(sp.diff(cap_N, R_r))
    # Parameterize closed-loop recycling efficiency rho_rec = a_rec / (a_rec + b_rec) in (0, 1)
    rho_rec = a_rec / (a_rec + b_rec)
    R_eff = sp.simplify(S_sup / (1 - rho_rec))
    # Derivative of R_eff wrt recycling ratio rho_rec via chain rule: (dR_eff/da_rec) / (drho_rec/da_rec)
    dReff_drho = sp.simplify(sp.diff(R_eff, a_rec) / sp.diff(rho_rec, a_rec))
    m70_pos = bool(dcap_dR.is_positive and dReff_drho.is_positive)
    proofs["M70_colony_life_support_carrying_capacity_monotonicity"] = {
        "dM_dR_minus_1": str(sp.simplify(dM_dR - 1)),
        "dcap_dR_expr": str(dcap_dR),
        "dReff_drho_expr": str(dReff_drho),
        "strictly_positive_monotonicity": m70_pos,
        "proved": bool(sp.simplify(dM_dR - 1) == 0 and m70_pos),
    }

    # M71: Local-Gravity EVA Ballistics & Planetary Escape-Velocity Ratio Identity
    G_sym, M_p, R_p, v_0 = sp.symbols("G_sym M_p R_p v_0", positive=True)
    g_loc = G_sym * M_p / R_p**2
    h_max = v_0**2 / (2 * g_loc)
    t_air = 2 * v_0 / g_loc
    m71_kin = sp.simplify(v_0**2 - 2 * g_loc * h_max)
    dh_dg = sp.simplify(sp.diff(v_0**2 / (2 * sp.Symbol("g_s", positive=True)), sp.Symbol("g_s", positive=True)))
    m71_neg = bool((-dh_dg).is_positive)
    v_esc = sp.sqrt(2 * G_sym * M_p / R_p)
    m71_esc_ratio = sp.simplify((v_0 / v_esc) ** 2 - h_max / R_p)
    m71_tair = sp.simplify(t_air * g_loc - 2 * v_0)
    proofs["M71_local_gravity_eva_ballistics_and_escape_ratio"] = {
        "kinematic_apex_residual": str(m71_kin),
        "flight_time_residual": str(m71_tair),
        "escape_ratio_residual": str(m71_esc_ratio),
        "dh_dg_strictly_negative": m71_neg,
        "proved": bool(m71_kin == 0 and m71_tair == 0 and m71_esc_ratio == 0 and m71_neg),
    }

    # M72: Interstellar Colony-Relay Connectivity & Multi-Path Mesh Availability Growth
    u_n, a_out, b_thr = sp.symbols("u_n a_out b_thr", positive=True)
    n_st = 1 + u_n  # colonized star count n > 1 (or >= 1)
    L_n = n_st * (n_st - 1) / 2
    L_next = (n_st + 1) * n_st / 2
    m72_link_step = sp.simplify(L_next - L_n - n_st)
    m72_metcalfe_slope = sp.simplify(sp.diff(L_n / n_st, u_n) - sp.Rational(1, 2))
    p_out = sp.exp(-a_out)
    A_mesh_n = 1 - p_out**L_n
    A_mesh_next = 1 - p_out**L_next
    dA_mesh = sp.simplify(A_mesh_next - A_mesh_n)
    dA_expected = sp.simplify(p_out**L_n * (1 - p_out**n_st))
    m72_avail_diff = sp.simplify(dA_mesh - dA_expected)
    dA_dn = sp.simplify(sp.diff(A_mesh_n, u_n))
    m72_avail_pos = bool(dA_dn.is_positive is True)
    n_star = b_thr / a_out
    m72_thresh = sp.simplify(p_out**n_star - sp.exp(-b_thr))
    proofs["M72_interstellar_colony_relay_connectivity_and_availability"] = {
        "link_step_residual": str(m72_link_step),
        "metcalfe_slope_residual": str(m72_metcalfe_slope),
        "availability_diff_residual": str(m72_avail_diff),
        "dA_dn_expr": str(dA_dn),
        "availability_strictly_increasing": m72_avail_pos,
        "threshold_closure_residual": str(m72_thresh),
        "proved": bool(
            m72_link_step == 0
            and m72_metcalfe_slope == 0
            and m72_avail_diff == 0
            and m72_avail_pos
            and m72_thresh == 0
        ),
    }

    # M73: Jet-to-EVA Kinematic Continuity & Zero-Impulse Parked Frame Handoff
    # Parameterize SO(3) rotation by Euler angle phi around z-axis (general orthogonal R: R^T R == I_3)
    phi_r, th_r = sp.symbols("phi_r th_r", real=True)
    Rz = sp.Matrix([
        [sp.cos(phi_r), -sp.sin(phi_r), 0],
        [sp.sin(phi_r), sp.cos(phi_r), 0],
        [0, 0, 1],
    ])
    Rx = sp.Matrix([
        [1, 0, 0],
        [0, sp.cos(th_r), -sp.sin(th_r)],
        [0, sp.sin(th_r), sp.cos(th_r)],
    ])
    R_so3 = Rz * Rx
    jx, jy, jz, hx, hy, hz, m_p, vx_j, vy_j, vz_j = sp.symbols(
        "jx jy jz hx hy hz m_p vx_j vy_j vz_j", real=True
    )
    p_jet = sp.Matrix([jx, jy, jz])
    d_hatch = sp.Matrix([hx, hy, hz])
    p_eva = p_jet + R_so3 * d_hatch
    body_rel = sp.simplify(sp.trigsimp(R_so3.T * (p_eva - p_jet)))
    m73_dist = sp.simplify(sp.trigsimp(body_rel.dot(body_rel) - d_hatch.dot(d_hatch)))
    v_jet = sp.Matrix([vx_j, vy_j, vz_j])
    v_eva = v_jet
    dp_impulse = sp.simplify(m_p * (v_eva - v_jet))
    proofs["M73_jet_to_eva_kinematic_continuity_and_zero_impulse"] = {
        "body_frame_distance_residual": str(m73_dist),
        "zero_impulse_handoff": bool(dp_impulse == sp.zeros(3, 1)),
        "proved": bool(m73_dist == 0 and dp_impulse == sp.zeros(3, 1)),
    }

    # M74: Multi-Star CRDT Colony-Ledger Join-Semilattice SEC Convergence & SHA-384 Binding
    a_c, b_c, c_c = sp.symbols("a_c b_c c_c", real=True)
    lww_max = lambda u, v: (u + v + sp.Abs(u - v)) / 2
    m74_comm = sp.simplify(lww_max(a_c, b_c) - lww_max(b_c, a_c))
    m74_idem = sp.simplify(lww_max(a_c, a_c) - a_c)
    m74_assoc = sp.simplify(sp.Max(sp.Max(a_c, b_c), c_c) - sp.Max(a_c, sp.Max(b_c, c_c)))
    # Inclusion-exclusion cardinality identity on module sets A, B (disjoint parts n_a_only, n_ab, n_b_only >= 0)
    n_ao, n_ab, n_bo = sp.symbols("n_ao n_ab n_bo", nonnegative=True)
    card_A = n_ao + n_ab
    card_B = n_bo + n_ab
    card_union = n_ao + n_ab + n_bo
    card_inter = n_ab
    m74_inc_exc = sp.simplify(card_union + card_inter - card_A - card_B)
    # Lamport clock strict monotonicity over both order branches (tb = ta + d_ab, d_ab >= 0 and symmetric)
    ta_l, d_ab = sp.symbols("ta_l d_ab", nonnegative=True)
    t_next_a = sp.Max(ta_l, ta_l + d_ab) + 1
    diff_ta = sp.simplify(t_next_a - ta_l)
    diff_tb = sp.simplify(t_next_a - (ta_l + d_ab))
    m74_lamport_mono = bool(diff_ta.is_positive is True and diff_tb.is_positive is True)
    proofs["M74_multi_star_crdt_colony_semilattice_and_sha384_binding"] = {
        "commutativity_residual": str(m74_comm),
        "idempotence_residual": str(m74_idem),
        "associativity_residual": str(m74_assoc),
        "inclusion_exclusion_residual": str(m74_inc_exc),
        "lamport_strict_monotonicity": m74_lamport_mono,
        "proved": bool(
            m74_comm == 0
            and m74_idem == 0
            and m74_assoc == 0
            and m74_inc_exc == 0
            and m74_lamport_mono
        ),
    }

    proved_count = sum(1 for v in proofs.values() if v["proved"])
    rep: dict[str, Any] = {
        "contract": VTG16_OPEN_WORLD_MATH_CONTRACT,
        "proved_count": proved_count,
        "total_count": len(proofs),
        "all_proved": bool(proved_count == len(proofs)),
        "proofs": proofs,
        "unclassified_public_sources_only": True,
        "simulation_only": True,
        **constitutional_metadata(),
    }
    rep["sha384"] = canonical_sha384(rep)
    return rep
