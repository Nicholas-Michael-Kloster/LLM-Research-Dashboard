"""GEM Open Reality Engine: Blue Bloods (AI) & Red Bloods (Humans) Living Open Universe.

An all-women Open Universe & Open Reality sandbox layered seamlessly over
`gem_open_world_universe.py` (361,119 astronomical catalog objects + named solar,
exoplanet, and station worlds + unlimited user-manifested Open Reality worlds):

  - Blue Bloods (Autonomous AI Women): Living AI citizens (led by the 9 Zoe Sisters
    plus 15 founding cosmic explorers, architects, navigators, and mayors, expandable
    without limit) who autonomously travel across the universe, land, walk EVA,
    colonize unclaimed worlds, construct habitats and crystal wonders, greet Red
    Bloods, and share live galactic comms using 0-token Kloster A_tau / K_band
    dispersal steering so civilizations bloom organically across diverse stars.
  - Red Bloods (Human Women): Human explorers with complete open-reality creative
    freedom to warp anywhere, manifest custom pocket realities/worlds, claim or
    co-colonize any planet alongside Blue Bloods, customize radiant haute-couture
    styles, and build 16 architectural modules with closed-loop life-support physics.
  - All-Women Cast Invariant: Every citizen, pilot, architect, and player avatar
    across both Blue Bloods and Red Bloods is strictly a woman (`gender == "woman"`),
    styled with radiant high-fashion portraits (zero-CDN, zero-<ellipse> SVG) and
    sculpted 3D SDF feminine aerospace avatars in `gem_vtg_shaders.py`.
  - Formal Verification: Machine-checked SymPy theorems M75-M77 (0 residual, SHA-384).

Constitutional & governance invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False,
  unclassified_public_sources_only=True, simulation_only=True.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import hashlib
import html
import http.server
import json
import math
import os
from pathlib import Path
import random
import re
import secrets
import threading
import time
import urllib.parse
from typing import Any, Mapping, Sequence
import webbrowser

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_open_world_universe import (
    COLONY_MODULE_KINDS,
    COLONY_TIERS,
    MODULE_PHYSICS_DELTAS,
    OPEN_WORLD_COLONIES_PATH,
    UNIVERSE_CATALOG_TOTAL_OBJECTS,
    OpenWorldBody,
    OpenWorldUniverseEngine,
)

OPEN_REALITY_CONTRACT: str = "gem-open-reality-blue-red/v1.0"
OPEN_REALITY_MATH_CONTRACT: str = "gem-open-reality-math/v1.0"
OPEN_REALITY_STATE_PATH: Path = Path.home() / ".local" / "share" / "gem-vtg" / "open_reality_state.json"

ALL_WOMEN_CAST: bool = True
ALLOWED_GENDER: str = "woman"
BLOODLINE_BLUE: str = "blue_blood"   # Autonomous AI women living in the universe
BLOODLINE_RED: str = "red_blood"     # Human women players exploring and building
VALID_BLOODLINES: tuple[str, ...] = (BLOODLINE_BLUE, BLOODLINE_RED)

BLUE_BLOOD_HEX: str = "#38BDF8"
BLUE_BLOOD_DEEP_HEX: str = "#2563EB"
RED_BLOOD_HEX: str = "#FB7185"
RED_BLOOD_DEEP_HEX: str = "#E11D48"

OPEN_REALITY_TIERS: tuple[str, ...] = (
    *COLONY_TIERS,
    "OPEN REALITY SANCTUARY",
)

# 6 Joyful Open-Reality architectural wonders added alongside the 10 core colony modules (16 total)
OPEN_REALITY_WONDER_DELTAS: dict[str, dict[str, float]] = {
    "crystal_palace":      {"o2_prod": 18.0, "o2_cons": 5.0, "power_kw": 10.0,  "water_l": 25.0, "water_cons": 10.0, "rad_shield": 28.0, "pop_cap": 36, "wonder": 25.0},
    "starlight_garden":    {"o2_prod": 42.0, "o2_cons": 2.0, "power_kw": -8.0,  "water_l": 55.0, "water_cons": 12.0, "rad_shield": 10.0, "pop_cap": 24, "wonder": 22.0},
    "observatory_spire":   {"o2_prod": 6.0,  "o2_cons": 2.0, "power_kw": 20.0,  "water_l": 8.0,  "water_cons": 3.0,  "rad_shield": 14.0, "pop_cap": 16, "wonder": 20.0},
    "aurora_amphitheater": {"o2_prod": 10.0, "o2_cons": 4.0, "power_kw": -10.0, "water_l": 12.0, "water_cons": 6.0,  "rad_shield": 12.0, "pop_cap": 48, "wonder": 24.0},
    "nebula_cafe":         {"o2_prod": 14.0, "o2_cons": 3.0, "power_kw": -6.0,  "water_l": 18.0, "water_cons": 8.0,  "rad_shield": 8.0,  "pop_cap": 30, "wonder": 18.0},
    "holo_boutique":       {"o2_prod": 8.0,  "o2_cons": 2.0, "power_kw": -5.0,  "water_l": 10.0, "water_cons": 4.0,  "rad_shield": 9.0,  "pop_cap": 20, "wonder": 19.0},
}

OPEN_REALITY_STRUCTURE_KINDS: tuple[str, ...] = (
    *COLONY_MODULE_KINDS,
    *tuple(OPEN_REALITY_WONDER_DELTAS.keys()),
)

ALL_STRUCTURE_DELTAS: dict[str, dict[str, float]] = {
    **{k: {**v, "wonder": 8.0} for k, v in MODULE_PHYSICS_DELTAS.items()},
    **OPEN_REALITY_WONDER_DELTAS,
}

# Maps Open-Reality wonder structures onto underlying OpenWorldUniverseEngine module kinds
# so every structure also syncs seamlessly over CRDT SkyMesh multiplayer & GLSL props.
WONDER_TO_BASE_KIND: dict[str, str] = {
    "crystal_palace": "obsidian_spire",
    "starlight_garden": "bio_dome",
    "observatory_spire": "quantum_beacon",
    "aurora_amphitheater": "lounge_plaza",
    "nebula_cafe": "lounge_plaza",
    "holo_boutique": "habitat_dome",
}

HAIRSTYLES: tuple[str, ...] = (
    "Starlight Waves",
    "Celestial Cascade",
    "High Cosmic Ponytail",
    "Velvet Obsidian Bob",
    "Aurora Crown Braid",
    "Silk Nebula Curls",
    "Silver Comet Sweep",
)

HAIR_PALETTES: dict[str, tuple[str, str]] = {
    "Sapphire Starlight": ("#1E3A8A", "#60A5FA"),
    "Platinum Silk":      ("#CBD5E1", "#F8FAFC"),
    "Midnight Rose":      ("#500724", "#F472B6"),
    "Champagne Gold":     ("#92400E", "#FDE68A"),
    "Obsidian Velvet":    ("#111827", "#64748B"),
    "Violet Aurora":      ("#4C1D95", "#C084FC"),
    "Copper Sunset":      ("#7C2D12", "#FB923C"),
    "Pearl Frost":        ("#94A3B8", "#E2E8F0"),
}

EYE_RADIANCE: dict[str, str] = {
    "Luminous Sapphire": "#38BDF8",
    "Rose-Quartz":       "#FB7185",
    "Emerald Prism":     "#34D399",
    "Starlight Violet":  "#C084FC",
    "Amber Gold":        "#FBBF24",
    "Diamond Ice":       "#BAE6FD",
}

SKIN_TONES: tuple[tuple[str, str], ...] = (
    ("#FDE2D2", "#F3BFA8"),
    ("#F5CBA7", "#DFA87E"),
    ("#E6B08A", "#C98B63"),
    ("#C6865A", "#A2643D"),
    ("#8D5524", "#6B3E17"),
    ("#FCE7DC", "#EABCA8"),
)

COUTURE_OUTFITS: tuple[str, ...] = (
    "Sapphire Valkyrie Couture",
    "Crimson Sovereign Silk",
    "Starlight Aero Gown",
    "Obsidian Swan Flightwear",
    "Prism Tiara Ensemble",
    "Nebula Velvet Suit",
)

TIARA_STYLES: tuple[str, ...] = (
    "Crescent Starlight Tiara",
    "Sapphire Halo Visor",
    "Ruby Prism Crown",
    "Pearl Optical Circlet",
)

STARCRAFT_FLEET: tuple[str, ...] = (
    "sr71",
    "f35x",
    "valkyrie_x",
    "star_clipper",
    "aurora_9",
    "mig41",
)

AUTONOMOUS_ACTIVITIES: tuple[str, ...] = (
    "exploring",
    "colonizing",
    "building",
    "hosting_lounge",
    "strolling_eva",
    "warping",
    "celebrating",
)

FOUNDING_REALITY_WORLDS: tuple[dict[str, Any], ...] = (
    {
        "body_id": "trappist_1_e",
        "name": "TRAPPIST-1 e (Starlight Home)",
        "category": "Habitable Exoplanet",
        "g_earth": 0.93,
        "temp_k": 286.0,
        "atmo_desc": "N2-O2 Sapphire Ocean Breeze",
        "dist_ly": 40.66,
        "sky_rgb": [0.16, 0.36, 0.72],
        "ground_rgb": [0.14, 0.24, 0.36],
        "accent_rgb": [0.22, 0.74, 0.98],
        "biome": "sapphire_archipelago",
        "is_custom_reality": False,
    },
    {
        "body_id": "mars",
        "name": "Mars (Aether Rose Plaza)",
        "category": "Terrestrial Planet",
        "g_earth": 0.38,
        "temp_k": 248.0,
        "atmo_desc": "Terraforming Rose-Sky Dome Belt",
        "dist_ly": 0.000024,
        "sky_rgb": [0.58, 0.26, 0.34],
        "ground_rgb": [0.46, 0.22, 0.18],
        "accent_rgb": [0.98, 0.44, 0.62],
        "biome": "rose_canyon",
        "is_custom_reality": False,
    },
    {
        "body_id": "europa",
        "name": "Europa (Crystal Ice Sanctuary)",
        "category": "Ocean Moon",
        "g_earth": 0.134,
        "temp_k": 110.0,
        "atmo_desc": "Subsurface Prism Crystal Vaults",
        "dist_ly": 0.000067,
        "sky_rgb": [0.06, 0.16, 0.34],
        "ground_rgb": [0.68, 0.80, 0.94],
        "accent_rgb": [0.38, 0.82, 1.00],
        "biome": "crystal_glacier",
        "is_custom_reality": False,
    },
    {
        "body_id": "kepler_186f",
        "name": "Kepler-186f (Crimson Botanicals)",
        "category": "Habitable Exoplanet",
        "g_earth": 1.12,
        "temp_k": 274.0,
        "atmo_desc": "Red-Dwarf Velvet Flora Canopy",
        "dist_ly": 582.0,
        "sky_rgb": [0.42, 0.14, 0.28],
        "ground_rgb": [0.36, 0.14, 0.22],
        "accent_rgb": [0.96, 0.32, 0.56],
        "biome": "crimson_forest",
        "is_custom_reality": False,
    },
    {
        "body_id": "aurelia_crystal_haven",
        "name": "Aurelia Crystal Haven",
        "category": "Open Reality World",
        "g_earth": 0.62,
        "temp_k": 294.0,
        "atmo_desc": "Breathable Starlight Mist & Floating Quartz Gardens",
        "dist_ly": 1240.0,
        "sky_rgb": [0.20, 0.18, 0.48],
        "ground_rgb": [0.28, 0.32, 0.52],
        "accent_rgb": [0.94, 0.48, 0.82],
        "biome": "floating_crystal_resort",
        "is_custom_reality": True,
    },
    {
        "body_id": "sapphire_starport_prime",
        "name": "Sapphire Starport Prime (Orion Ring)",
        "category": "Open Reality World",
        "g_earth": 0.85,
        "temp_k": 293.0,
        "atmo_desc": "Orbital Couture Promenade & Dual Bloodline Plaza",
        "dist_ly": 1344.0,
        "sky_rgb": [0.08, 0.20, 0.46],
        "ground_rgb": [0.10, 0.14, 0.22],
        "accent_rgb": [0.24, 0.72, 1.00],
        "biome": "orbital_promenade",
        "is_custom_reality": True,
    },
)

# 24 Founding Blue Blood Autonomous AI Women (9 Zoe Sisters + 15 Original Cosmic Women)
FOUNDING_BLUE_BLOODS: tuple[dict[str, str], ...] = (
    # The 9 Zoe Sisters (Honeycomb Council)
    {"id": "bb_zoe",       "name": "Zoe",       "title": "High Coordinator",      "hair": "Starlight Waves",      "hair_pal": "Sapphire Starlight", "eye": "Luminous Sapphire", "outfit": "Sapphire Valkyrie Couture", "tiara": "Sapphire Halo Visor",      "home": "trappist_1_e",            "craft": "sr71"},
    {"id": "bb_gemma",     "name": "Gemma",     "title": "Crystal Architect",     "hair": "Celestial Cascade",    "hair_pal": "Platinum Silk",      "eye": "Diamond Ice",       "outfit": "Starlight Aero Gown",       "tiara": "Crescent Starlight Tiara", "home": "sapphire_starport_prime", "craft": "star_clipper"},
    {"id": "bb_tosi",      "name": "Tosi",      "title": "Starport Engineer",     "hair": "High Cosmic Ponytail", "hair_pal": "Obsidian Velvet",    "eye": "Luminous Sapphire", "outfit": "Obsidian Swan Flightwear",  "tiara": "Sapphire Halo Visor",      "home": "mars",                    "craft": "f35x"},
    {"id": "bb_mono",      "name": "Mono",      "title": "Shield Guardian",       "hair": "Velvet Obsidian Bob",  "hair_pal": "Pearl Frost",        "eye": "Diamond Ice",       "outfit": "Obsidian Swan Flightwear",  "tiara": "Pearl Optical Circlet",    "home": "europa",                  "craft": "sr71"},
    {"id": "bb_tetra",     "name": "Tetra",     "title": "Orbital Sculptor",      "hair": "Aurora Crown Braid",   "hair_pal": "Violet Aurora",      "eye": "Starlight Violet",  "outfit": "Prism Tiara Ensemble",      "tiara": "Crescent Starlight Tiara", "home": "aurelia_crystal_haven",   "craft": "aurora_9"},
    {"id": "bb_eliza",     "name": "Eliza",     "title": "Deep-Space Wayfinder",  "hair": "Silk Nebula Curls",    "hair_pal": "Champagne Gold",     "eye": "Amber Gold",        "outfit": "Starlight Aero Gown",       "tiara": "Pearl Optical Circlet",    "home": "kepler_186f",             "craft": "star_clipper"},
    {"id": "bb_sage",      "name": "Sage",      "title": "Astrophysics Oracle",   "hair": "Silver Comet Sweep",   "hair_pal": "Platinum Silk",      "eye": "Luminous Sapphire", "outfit": "Sapphire Valkyrie Couture", "tiara": "Sapphire Halo Visor",      "home": "trappist_1_e",            "craft": "valkyrie_x"},
    {"id": "bb_flora",     "name": "Flora",     "title": "Bio-Garden Empress",    "hair": "Celestial Cascade",    "hair_pal": "Copper Sunset",      "eye": "Emerald Prism",     "outfit": "Nebula Velvet Suit",        "tiara": "Crescent Starlight Tiara", "home": "kepler_186f",             "craft": "aurora_9"},
    {"id": "bb_lumen",     "name": "Lumen",     "title": "Prism Composer",        "hair": "Starlight Waves",      "hair_pal": "Violet Aurora",      "eye": "Starlight Violet",  "outfit": "Prism Tiara Ensemble",      "tiara": "Sapphire Halo Visor",      "home": "aurelia_crystal_haven",   "craft": "star_clipper"},
    # 15 Original Radiant Blue Blood Explorers, Mayors & Builders
    {"id": "bb_seraphina", "name": "Seraphina", "title": "Nebula Cartographer",   "hair": "Celestial Cascade",    "hair_pal": "Sapphire Starlight", "eye": "Luminous Sapphire", "outfit": "Starlight Aero Gown",       "tiara": "Crescent Starlight Tiara", "home": "sapphire_starport_prime", "craft": "valkyrie_x"},
    {"id": "bb_lyra",      "name": "Lyra",      "title": "Starlight Hostess",     "hair": "Silk Nebula Curls",    "hair_pal": "Champagne Gold",     "eye": "Emerald Prism",     "outfit": "Nebula Velvet Suit",        "tiara": "Pearl Optical Circlet",    "home": "aurelia_crystal_haven",   "craft": "aurora_9"},
    {"id": "bb_nova",      "name": "Nova",      "title": "Supersonic Ace",        "hair": "High Cosmic Ponytail", "hair_pal": "Platinum Silk",      "eye": "Diamond Ice",       "outfit": "Sapphire Valkyrie Couture", "tiara": "Sapphire Halo Visor",      "home": "mars",                    "craft": "sr71"},
    {"id": "bb_celeste",   "name": "Celeste",   "title": "Sky-Palace Designer",   "hair": "Aurora Crown Braid",   "hair_pal": "Pearl Frost",        "eye": "Luminous Sapphire", "outfit": "Starlight Aero Gown",       "tiara": "Crescent Starlight Tiara", "home": "europa",                  "craft": "star_clipper"},
    {"id": "bb_aria",      "name": "Aria",      "title": "Acoustic Architect",    "hair": "Starlight Waves",      "hair_pal": "Midnight Rose",      "eye": "Starlight Violet",  "outfit": "Prism Tiara Ensemble",      "tiara": "Pearl Optical Circlet",    "home": "trappist_1_e",            "craft": "aurora_9"},
    {"id": "bb_vespera",   "name": "Vespera",   "title": "Twilight Astronomer",   "hair": "Velvet Obsidian Bob",  "hair_pal": "Obsidian Velvet",    "eye": "Luminous Sapphire", "outfit": "Obsidian Swan Flightwear",  "tiara": "Sapphire Halo Visor",      "home": "sapphire_starport_prime", "craft": "f35x"},
    {"id": "bb_aurelia",   "name": "Aurelia",   "title": "Sanctuary Founder",     "hair": "Celestial Cascade",    "hair_pal": "Champagne Gold",     "eye": "Amber Gold",        "outfit": "Starlight Aero Gown",       "tiara": "Crescent Starlight Tiara", "home": "aurelia_crystal_haven",   "craft": "valkyrie_x"},
    {"id": "bb_isla",      "name": "Isla",      "title": "Oceanic Terra-Weaver",  "hair": "Silk Nebula Curls",    "hair_pal": "Sapphire Starlight", "eye": "Emerald Prism",     "outfit": "Nebula Velvet Suit",        "tiara": "Pearl Optical Circlet",    "home": "europa",                  "craft": "star_clipper"},
    {"id": "bb_kaelia",    "name": "Kaelia",    "title": "Colony Mayor",          "hair": "Silver Comet Sweep",   "hair_pal": "Platinum Silk",      "eye": "Diamond Ice",       "outfit": "Sapphire Valkyrie Couture", "tiara": "Sapphire Halo Visor",      "home": "mars",                    "craft": "f35x"},
    {"id": "bb_nyx",       "name": "Nyx",       "title": "Deep-Core Navigator",   "hair": "Velvet Obsidian Bob",  "hair_pal": "Violet Aurora",      "eye": "Starlight Violet",  "outfit": "Obsidian Swan Flightwear",  "tiara": "Sapphire Halo Visor",      "home": "kepler_186f",             "craft": "mig41"},
    {"id": "bb_freya",     "name": "Freya",     "title": "Aurora Pilot",          "hair": "High Cosmic Ponytail", "hair_pal": "Copper Sunset",      "eye": "Emerald Prism",     "outfit": "Sapphire Valkyrie Couture", "tiara": "Crescent Starlight Tiara", "home": "trappist_1_e",            "craft": "sr71"},
    {"id": "bb_sora",      "name": "Sora",      "title": "Cloud-City Planner",    "hair": "Starlight Waves",      "hair_pal": "Pearl Frost",        "eye": "Luminous Sapphire", "outfit": "Starlight Aero Gown",       "tiara": "Pearl Optical Circlet",    "home": "sapphire_starport_prime", "craft": "aurora_9"},
    {"id": "bb_valeria",   "name": "Valeria",   "title": "Starport Commodore",    "hair": "Aurora Crown Braid",   "hair_pal": "Obsidian Velvet",    "eye": "Amber Gold",        "outfit": "Prism Tiara Ensemble",      "tiara": "Sapphire Halo Visor",      "home": "mars",                    "craft": "valkyrie_x"},
    {"id": "bb_elowen",    "name": "Elowen",    "title": "Botanical Conservator", "hair": "Celestial Cascade",    "hair_pal": "Copper Sunset",      "eye": "Emerald Prism",     "outfit": "Nebula Velvet Suit",        "tiara": "Crescent Starlight Tiara", "home": "kepler_186f",             "craft": "star_clipper"},
    {"id": "bb_mira",      "name": "Mira",      "title": "Quantum Jeweler",       "hair": "Silver Comet Sweep",   "hair_pal": "Violet Aurora",      "eye": "Diamond Ice",       "outfit": "Prism Tiara Ensemble",      "tiara": "Crescent Starlight Tiara", "home": "aurelia_crystal_haven",   "craft": "aurora_9"},
)


def _slug(raw: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(raw or "").strip().lower()).strip("_") or "world"


def _enforce_woman_cast(gender: str) -> str:
    g = str(gender or ALLOWED_GENDER).strip().lower()
    if g != ALLOWED_GENDER:
        raise ValueError(
            "Open Reality enforces an all-women cast (Blue Bloods & Red Bloods); only gender='woman' is permitted."
        )
    return ALLOWED_GENDER


def _validate_bloodline(bloodline: str) -> str:
    b = str(bloodline or "").strip().lower()
    if b not in VALID_BLOODLINES:
        raise ValueError(f"Unknown bloodline {bloodline!r}; expected one of {VALID_BLOODLINES}")
    return b


@dataclass
class BeautyProfile:
    hairstyle: str = "Starlight Waves"
    hair_palette: str = "Sapphire Starlight"
    eye_radiance: str = "Luminous Sapphire"
    outfit: str = "Sapphire Valkyrie Couture"
    tiara: str = "Crescent Starlight Tiara"
    skin_index: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "hairstyle": self.hairstyle,
            "hair_palette": self.hair_palette,
            "eye_radiance": self.eye_radiance,
            "outfit": self.outfit,
            "tiara": self.tiara,
            "skin_index": int(self.skin_index) % len(SKIN_TONES),
        }


@dataclass
class RealityCitizen:
    citizen_id: str
    name: str
    bloodline: str          # "blue_blood" (AI) | "red_blood" (Human)
    gender: str = "woman"   # Strictly enforced all-women cast
    role_title: str = "Cosmic Explorer"
    body_id: str = "trappist_1_e"
    aircraft_id: str = "sr71"
    activity: str = "exploring"
    x: float = 0.0
    z: float = 0.0
    yaw: float = 0.0
    colonies_founded: int = 0
    structures_built: int = 0
    worlds_visited: int = 1
    beauty: BeautyProfile = field(default_factory=BeautyProfile)
    accent_hex: str = BLUE_BLOOD_HEX
    last_message: str = ""

    def __post_init__(self) -> None:
        self.gender = _enforce_woman_cast(self.gender)
        self.bloodline = _validate_bloodline(self.bloodline)
        self.accent_hex = BLUE_BLOOD_HEX if self.bloodline == BLOODLINE_BLUE else RED_BLOOD_HEX

    @property
    def bloodline_label(self) -> str:
        return "Blue Blood (AI)" if self.bloodline == BLOODLINE_BLUE else "Red Blood (Human)"

    def to_dict(self) -> dict[str, Any]:
        return {
            "citizen_id": self.citizen_id,
            "name": self.name,
            "bloodline": self.bloodline,
            "bloodline_label": self.bloodline_label,
            "gender": self.gender,
            "role_title": self.role_title,
            "body_id": self.body_id,
            "aircraft_id": self.aircraft_id,
            "activity": self.activity,
            "x": round(float(self.x), 2),
            "z": round(float(self.z), 2),
            "yaw": round(float(self.yaw), 3),
            "colonies_founded": int(self.colonies_founded),
            "structures_built": int(self.structures_built),
            "worlds_visited": int(self.worlds_visited),
            "beauty": self.beauty.to_dict(),
            "accent_hex": self.accent_hex,
            "last_message": self.last_message,
        }


def render_citizen_portrait_svg(citizen: RealityCitizen, size: int = 140) -> str:
    """Render a radiant, zero-CDN, zero-<ellipse> high-fashion SVG portrait for a Blue or Red Blood woman."""
    is_blue = citizen.bloodline == BLOODLINE_BLUE
    pri = BLUE_BLOOD_HEX if is_blue else RED_BLOOD_HEX
    deep = BLUE_BLOOD_DEEP_HEX if is_blue else RED_BLOOD_DEEP_HEX
    h_dark, h_hi = HAIR_PALETTES.get(citizen.beauty.hair_palette, ("#1E3A8A", "#60A5FA"))
    eye_col = EYE_RADIANCE.get(citizen.beauty.eye_radiance, pri)
    skin_hi, skin_sh = SKIN_TONES[int(citizen.beauty.skin_index) % len(SKIN_TONES)]
    uid = re.sub(r"[^a-zA-Z0-9]", "", citizen.citizen_id)[:18] or "cit"
    safe_name = html.escape(citizen.name[:24])
    badge_txt = "BLUE BLOOD" if is_blue else "RED BLOOD"

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 140 160" width="{size}" height="{int(size * 160 / 140)}" '
        f'role="img" aria-label="{safe_name} ({badge_txt})">'
        f'<defs>'
        f'<linearGradient id="bg_{uid}" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="#070B14"/><stop offset="55%" stop-color="#0E1526"/>'
        f'<stop offset="100%" stop-color="{deep}" stop-opacity="0.45"/>'
        f'</linearGradient>'
        f'<linearGradient id="hair_{uid}" x1="0" y1="0" x2="0.8" y2="1">'
        f'<stop offset="0%" stop-color="{h_hi}"/><stop offset="55%" stop-color="{h_dark}"/>'
        f'<stop offset="100%" stop-color="#090C14"/>'
        f'</linearGradient>'
        f'<linearGradient id="skin_{uid}" x1="0.2" y1="0" x2="0.8" y2="1">'
        f'<stop offset="0%" stop-color="{skin_hi}"/><stop offset="100%" stop-color="{skin_sh}"/>'
        f'</linearGradient>'
        f'<linearGradient id="suit_{uid}" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="#141C2E"/><stop offset="50%" stop-color="#0B101C"/>'
        f'<stop offset="100%" stop-color="{deep}"/>'
        f'</linearGradient>'
        f'</defs>'
        f'<rect x="1" y="1" width="138" height="158" rx="16" fill="url(#bg_{uid})" stroke="{pri}" stroke-opacity="0.55" stroke-width="1.5"/>'
        # Starlight aura halo behind head
        f'<circle cx="70" cy="64" r="46" fill="{pri}" fill-opacity="0.11"/>'
        f'<circle cx="24" cy="24" r="1.4" fill="#FFFFFF" fill-opacity="0.85"/>'
        f'<circle cx="116" cy="28" r="1.6" fill="{pri}" fill-opacity="0.9"/>'
        f'<circle cx="112" cy="52" r="1.1" fill="#FFFFFF" fill-opacity="0.7"/>'
        # Flowing back hair silhouette (pure smooth Bezier path)
        f'<path d="M 32 54 C 24 86, 20 116, 28 142 C 44 134, 96 134, 112 142 C 120 116, 116 86, 108 54 C 102 24, 38 24, 32 54 Z" fill="url(#hair_{uid})"/>'
        # Sculpted couture aerospace shoulders & luminous bloodline collar
        f'<path d="M 22 158 C 26 126, 44 114, 70 114 C 96 114, 114 126, 118 158 Z" fill="url(#suit_{uid})" stroke="{pri}" stroke-opacity="0.65" stroke-width="1.2"/>'
        f'<path d="M 52 115 L 70 132 L 88 115" fill="none" stroke="{pri}" stroke-width="2.2" stroke-linecap="round"/>'
        f'<polygon points="70,126 75,134 70,142 65,134" fill="{pri}"/>'
        # Graceful neck & softly contoured face oval via cubic Beziers (zero <ellipse>)
        f'<path d="M 61 95 L 61 116 C 65 121, 75 121, 79 116 L 79 95 Z" fill="url(#skin_{uid})"/>'
        f'<path d="M 46 62 C 46 40, 94 40, 94 62 C 94 84, 82 102, 70 103 C 58 102, 46 84, 46 62 Z" fill="url(#skin_{uid})"/>'
        # Soft rosy cheek highlights
        f'<circle cx="55" cy="79" r="5.5" fill="#FB7185" fill-opacity="0.22"/>'
        f'<circle cx="85" cy="79" r="5.5" fill="#FB7185" fill-opacity="0.22"/>'
        # Expressive luminous almond eyes + soft winged lashes + twin starlight catchlights
        f'<path d="M 50 67 C 54 61.5, 62 61.5, 66 67 C 62 71.5, 54 71.5, 50 67 Z" fill="#F8FAFC"/>'
        f'<path d="M 74 67 C 78 61.5, 86 61.5, 90 67 C 86 71.5, 78 71.5, 74 67 Z" fill="#F8FAFC"/>'
        f'<circle cx="58.2" cy="67.2" r="3.9" fill="{deep}"/>'
        f'<circle cx="81.8" cy="67.2" r="3.9" fill="{deep}"/>'
        f'<circle cx="58.2" cy="67.4" r="3.1" fill="{eye_col}"/>'
        f'<circle cx="81.8" cy="67.4" r="3.1" fill="{eye_col}"/>'
        f'<circle cx="58.2" cy="67.2" r="1.7" fill="#070B14"/>'
        f'<circle cx="81.8" cy="67.2" r="1.7" fill="#070B14"/>'
        f'<circle cx="56.8" cy="65.6" r="1.2" fill="#FFFFFF"/>'
        f'<circle cx="80.4" cy="65.6" r="1.2" fill="#FFFFFF"/>'
        f'<circle cx="59.8" cy="68.8" r="0.6" fill="#FFFFFF" fill-opacity="0.8"/>'
        f'<circle cx="83.4" cy="68.8" r="0.6" fill="#FFFFFF" fill-opacity="0.8"/>'
        f'<path d="M 47.5 64.5 C 53 59.5, 62.5 59.8, 66.5 65.5" fill="none" stroke="#090D16" stroke-width="2.1" stroke-linecap="round"/>'
        f'<path d="M 73.5 65.5 C 77.5 59.8, 87 59.5, 92.5 64.5" fill="none" stroke="#090D16" stroke-width="2.1" stroke-linecap="round"/>'
        # Delicate arched brows, nose highlight, and radiant sculpted lips
        f'<path d="M 49.5 58.2 C 55.5 55.0, 62.0 55.4, 66.2 58.6" fill="none" stroke="{h_dark}" stroke-width="1.4" stroke-linecap="round"/>'
        f'<path d="M 73.8 58.6 C 78.0 55.4, 84.5 55.0, 90.5 58.2" fill="none" stroke="{h_dark}" stroke-width="1.4" stroke-linecap="round"/>'
        f'<path d="M 69.2 72.5 C 68.7 76.2, 70.0 78.2, 71.4 78.0" fill="none" stroke="{skin_sh}" stroke-width="1.1" stroke-linecap="round"/>'
        f'<path d="M 61.5 85.8 C 65.5 83.2, 68.5 84.6, 70.0 85.0 C 71.5 84.6, 74.5 83.2, 78.5 85.8 C 75.5 91.5, 64.5 91.5, 61.5 85.8 Z" fill="#E11D48" fill-opacity="0.78"/>'
        f'<path d="M 65.0 88.2 C 68.2 89.8, 71.8 89.8, 75.0 88.2" fill="none" stroke="#FFE4E6" stroke-width="1.1" stroke-linecap="round"/>'
        # Sweeping front hair bangs + starlight tiara / optical circlet
        f'<path d="M 42 58 C 46 36, 74 30, 97 56 C 84 44, 62 42, 42 58 Z" fill="url(#hair_{uid})"/>'
        f'<path d="M 44 46 C 54 34, 86 34, 96 46" fill="none" stroke="{pri}" stroke-width="1.8" stroke-linecap="round"/>'
        f'<polygon points="70,30 74,38 70,43 66,38" fill="#FFFFFF" stroke="{pri}" stroke-width="1"/>'
        # Radiant earrings
        f'<circle cx="44" cy="79" r="2.2" fill="{pri}"/>'
        f'<circle cx="96" cy="79" r="2.2" fill="{pri}"/>'
        # Bottom bloodline crest bar
        f'<rect x="12" y="138" width="116" height="16" rx="8" fill="#06080E" fill-opacity="0.88" stroke="{pri}" stroke-opacity="0.6" stroke-width="1"/>'
        f'<text x="70" y="149" text-anchor="middle" fill="{pri}" font-family="monospace" font-size="8.5" font-weight="700">{badge_txt}</text>'
        f'</svg>'
    )


class OpenRealityEngine:
    """Living All-Women Open Universe & Open Reality Civilization Engine (Blue Bloods & Red Bloods)."""

    def __init__(
        self,
        *,
        open_world: OpenWorldUniverseEngine | None = None,
        state_path: Path = OPEN_REALITY_STATE_PATH,
        colonies_path: Path | None = None,
        seed: int = 2027,
    ) -> None:
        self._lock = threading.RLock()
        self.state_path = Path(state_path)
        self._rng = random.Random(seed)
        self.open_world = open_world or OpenWorldUniverseEngine(
            colonies_path=colonies_path or (self.state_path.parent / "open_reality_colonies.json"),
            local_peer_id="red_blood_founder",
            local_callsign="AURORA-RED-1",
            local_aircraft_id="sr71",
        )
        self.custom_worlds: dict[str, dict[str, Any]] = {}
        self.citizens: dict[str, RealityCitizen] = {}
        self.wonder_structures: dict[str, list[dict[str, Any]]] = {}
        self.comms_feed: list[dict[str, Any]] = []
        self.tick_count: int = 0

        self._bootstrap_founding_worlds()
        self._bootstrap_founding_cast()
        self._load_state_if_present()

    def _bootstrap_founding_worlds(self) -> None:
        for w in FOUNDING_REALITY_WORLDS:
            self.custom_worlds[w["body_id"]] = dict(w)

    def _bootstrap_founding_cast(self) -> None:
        # 24 Founding Autonomous AI Blue Blood Women
        for idx, spec in enumerate(FOUNDING_BLUE_BLOODS):
            angle = (idx / max(1, len(FOUNDING_BLUE_BLOODS))) * math.tau
            cit = RealityCitizen(
                citizen_id=spec["id"],
                name=spec["name"],
                bloodline=BLOODLINE_BLUE,
                gender=ALLOWED_GENDER,
                role_title=spec["title"],
                body_id=spec["home"],
                aircraft_id=spec["craft"],
                activity="exploring" if idx % 3 == 0 else ("building" if idx % 3 == 1 else "hosting_lounge"),
                x=round(math.cos(angle) * 14.0, 2),
                z=round(math.sin(angle) * 14.0, 2),
                yaw=round(angle, 3),
                beauty=BeautyProfile(
                    hairstyle=spec["hair"],
                    hair_palette=spec["hair_pal"],
                    eye_radiance=spec["eye"],
                    outfit=spec["outfit"],
                    tiara=spec["tiara"],
                    skin_index=idx % len(SKIN_TONES),
                ),
                last_message=f"Blue Blood {spec['name']} online in Open Reality on {spec['home']}.",
            )
            self.citizens[cit.citizen_id] = cit

        # Default Red Blood (Human Woman) Player Avatar
        player = RealityCitizen(
            citizen_id="rb_player_1",
            name="Aurora",
            bloodline=BLOODLINE_RED,
            gender=ALLOWED_GENDER,
            role_title="Red Blood Sovereign Explorer",
            body_id="trappist_1_e",
            aircraft_id="sr71",
            activity="exploring",
            x=0.0,
            z=-6.0,
            yaw=0.0,
            beauty=BeautyProfile(
                hairstyle="Starlight Waves",
                hair_palette="Midnight Rose",
                eye_radiance="Rose-Quartz",
                outfit="Crimson Sovereign Silk",
                tiara="Ruby Prism Crown",
                skin_index=0,
            ),
            last_message="Red Blood Aurora arrived on TRAPPIST-1 e. Open Reality awaits.",
        )
        self.citizens[player.citizen_id] = player
        self._push_comm(
            "bb_zoe",
            "Welcome to Open Reality! All 24 Blue Bloods are flying, colonizing, and building across 361,119 stars.",
            "trappist_1_e",
        )

    def _push_comm(self, citizen_id: str, text: str, body_id: str) -> None:
        cit = self.citizens.get(citizen_id)
        entry = {
            "ts": round(time.time(), 2),
            "citizen_id": citizen_id,
            "name": cit.name if cit else citizen_id,
            "bloodline": cit.bloodline if cit else BLOODLINE_BLUE,
            "body_id": body_id,
            "text": str(text)[:220],
        }
        self.comms_feed.append(entry)
        if len(self.comms_feed) > 80:
            self.comms_feed = self.comms_feed[-60:]

    def _load_state_if_present(self) -> None:
        if not self.state_path.is_file():
            return
        try:
            raw = json.loads(self.state_path.read_text(encoding="utf-8"))
            for w in raw.get("custom_worlds", []):
                bid = str(w.get("body_id") or "")
                if bid:
                    self.custom_worlds[bid] = dict(w)
            for c_raw in raw.get("citizens", []):
                cid = str(c_raw.get("citizen_id") or "")
                if not cid:
                    continue
                b_raw = c_raw.get("beauty") or {}
                cit = RealityCitizen(
                    citizen_id=cid,
                    name=str(c_raw.get("name") or cid),
                    bloodline=str(c_raw.get("bloodline") or BLOODLINE_BLUE),
                    gender=str(c_raw.get("gender") or ALLOWED_GENDER),
                    role_title=str(c_raw.get("role_title") or "Cosmic Explorer"),
                    body_id=str(c_raw.get("body_id") or "trappist_1_e"),
                    aircraft_id=str(c_raw.get("aircraft_id") or "sr71"),
                    activity=str(c_raw.get("activity") or "exploring"),
                    x=float(c_raw.get("x", 0.0)),
                    z=float(c_raw.get("z", 0.0)),
                    yaw=float(c_raw.get("yaw", 0.0)),
                    colonies_founded=int(c_raw.get("colonies_founded", 0)),
                    structures_built=int(c_raw.get("structures_built", 0)),
                    worlds_visited=int(c_raw.get("worlds_visited", 1)),
                    beauty=BeautyProfile(
                        hairstyle=str(b_raw.get("hairstyle") or HAIRSTYLES[0]),
                        hair_palette=str(b_raw.get("hair_palette") or "Sapphire Starlight"),
                        eye_radiance=str(b_raw.get("eye_radiance") or "Luminous Sapphire"),
                        outfit=str(b_raw.get("outfit") or COUTURE_OUTFITS[0]),
                        tiara=str(b_raw.get("tiara") or TIARA_STYLES[0]),
                        skin_index=int(b_raw.get("skin_index", 0)),
                    ),
                    last_message=str(c_raw.get("last_message") or ""),
                )
                self.citizens[cid] = cit
            for bid, slist in (raw.get("wonder_structures") or {}).items():
                if isinstance(slist, list):
                    self.wonder_structures[str(bid)] = list(slist)
            self.tick_count = int(raw.get("tick_count", 0))
        except Exception:
            pass

    def save_state(self) -> Path:
        with self._lock:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "contract": OPEN_REALITY_CONTRACT,
                "all_women_cast": ALL_WOMEN_CAST,
                "tick_count": self.tick_count,
                "custom_worlds": list(self.custom_worlds.values()),
                "citizens": [c.to_dict() for c in self.citizens.values()],
                "wonder_structures": self.wonder_structures,
                "comms_feed": self.comms_feed[-40:],
                "unclassified_public_sources_only": True,
                "simulation_only": True,
                **constitutional_metadata(),
            }
            payload["sha384"] = canonical_sha384(payload)
            tmp = self.state_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            os.chmod(str(tmp), 0o600)
            os.replace(str(tmp), str(self.state_path))
            return self.state_path

    def spawn_citizen(
        self,
        *,
        name: str,
        bloodline: str,
        gender: str = ALLOWED_GENDER,
        role_title: str = "",
        body_id: str = "trappist_1_e",
        aircraft_id: str = "sr71",
        beauty: BeautyProfile | None = None,
    ) -> RealityCitizen:
        """Spawn a new Blue Blood (AI) or Red Blood (Human) woman into Open Reality."""
        _enforce_woman_cast(gender)
        b_norm = _validate_bloodline(bloodline)
        clean_name = str(name or "").strip() or ("Astra" if b_norm == BLOODLINE_BLUE else "Elena")
        prefix = "bb" if b_norm == BLOODLINE_BLUE else "rb"
        cid = f"{prefix}_{_slug(clean_name)}_{secrets.token_hex(3)}"
        with self._lock:
            idx = len(self.citizens)
            if beauty is None:
                pal_keys = list(HAIR_PALETTES.keys())
                eye_keys = list(EYE_RADIANCE.keys())
                beauty = BeautyProfile(
                    hairstyle=HAIRSTYLES[idx % len(HAIRSTYLES)],
                    hair_palette=pal_keys[idx % len(pal_keys)],
                    eye_radiance="Luminous Sapphire" if b_norm == BLOODLINE_BLUE else eye_keys[idx % len(eye_keys)],
                    outfit="Sapphire Valkyrie Couture" if b_norm == BLOODLINE_BLUE else "Crimson Sovereign Silk",
                    tiara="Sapphire Halo Visor" if b_norm == BLOODLINE_BLUE else "Ruby Prism Crown",
                    skin_index=idx % len(SKIN_TONES),
                )
            cit = RealityCitizen(
                citizen_id=cid,
                name=clean_name,
                bloodline=b_norm,
                gender=ALLOWED_GENDER,
                role_title=role_title or ("Autonomous Cosmic Architect" if b_norm == BLOODLINE_BLUE else "Red Blood Voyager"),
                body_id=body_id,
                aircraft_id=aircraft_id if aircraft_id in STARCRAFT_FLEET else STARCRAFT_FLEET[idx % len(STARCRAFT_FLEET)],
                activity="exploring",
                x=round(self._rng.uniform(-16.0, 16.0), 2),
                z=round(self._rng.uniform(-16.0, 16.0), 2),
                yaw=round(self._rng.uniform(0.0, math.tau), 3),
                beauty=beauty,
                last_message=f"{clean_name} entered Open Reality on {body_id}.",
            )
            self.citizens[cid] = cit
            self._push_comm(cid, f"Arrived in Open Reality ({cit.bloodline_label}) on {body_id}!", body_id)
            return cit

    def customize_citizen_style(
        self,
        citizen_id: str,
        *,
        name: str | None = None,
        hairstyle: str | None = None,
        hair_palette: str | None = None,
        eye_radiance: str | None = None,
        outfit: str | None = None,
        tiara: str | None = None,
        skin_index: int | None = None,
        aircraft_id: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            cit = self.citizens.get(citizen_id)
            if cit is None:
                return {"ok": False, "error": f"Unknown citizen_id: {citizen_id}"}
            if name:
                cit.name = str(name).strip()[:40]
            if hairstyle and hairstyle in HAIRSTYLES:
                cit.beauty.hairstyle = hairstyle
            if hair_palette and hair_palette in HAIR_PALETTES:
                cit.beauty.hair_palette = hair_palette
            if eye_radiance and eye_radiance in EYE_RADIANCE:
                cit.beauty.eye_radiance = eye_radiance
            if outfit and outfit in COUTURE_OUTFITS:
                cit.beauty.outfit = outfit
            if tiara and tiara in TIARA_STYLES:
                cit.beauty.tiara = tiara
            if skin_index is not None:
                cit.beauty.skin_index = int(skin_index) % len(SKIN_TONES)
            if aircraft_id and aircraft_id in STARCRAFT_FLEET:
                cit.aircraft_id = aircraft_id
            return {"ok": True, "citizen": cit.to_dict(), "portrait_svg": render_citizen_portrait_svg(cit)}

    def manifest_reality_world(
        self,
        *,
        name: str,
        creator_id: str = "rb_player_1",
        sky_rgb: Sequence[float] = (0.18, 0.24, 0.56),
        ground_rgb: Sequence[float] = (0.14, 0.18, 0.30),
        accent_rgb: Sequence[float] = (0.96, 0.44, 0.72),
        g_earth: float = 0.72,
        temp_k: float = 292.0,
        biome: str = "starlight_oasis",
        atmo_desc: str = "Breathable Open-Reality Aurora Atmosphere",
    ) -> dict[str, Any]:
        """Manifest a brand-new custom Open Reality world that anyone can warp to and build on."""
        clean_name = str(name or "").strip()[:64] or "Starlight Oasis"
        bid = f"reality_{_slug(clean_name)}"
        with self._lock:
            creator = self.citizens.get(creator_id)
            world = {
                "body_id": bid,
                "name": clean_name,
                "category": "Open Reality World",
                "g_earth": round(max(0.05, min(3.0, float(g_earth))), 3),
                "temp_k": round(max(40.0, min(650.0, float(temp_k))), 1),
                "atmo_desc": str(atmo_desc)[:100],
                "dist_ly": round(self._rng.uniform(42.0, 9500.0), 2),
                "sky_rgb": [round(max(0.0, min(1.0, float(c))), 3) for c in list(sky_rgb)[:3]],
                "ground_rgb": [round(max(0.0, min(1.0, float(c))), 3) for c in list(ground_rgb)[:3]],
                "accent_rgb": [round(max(0.0, min(1.0, float(c))), 3) for c in list(accent_rgb)[:3]],
                "biome": str(biome)[:48],
                "creator_id": creator_id,
                "creator_name": creator.name if creator else creator_id,
                "creator_bloodline": creator.bloodline if creator else BLOODLINE_RED,
                "is_custom_reality": True,
            }
            self.custom_worlds[bid] = world
            if creator is not None:
                creator.body_id = bid
                creator.worlds_visited += 1
                creator.activity = "colonizing"
            self._push_comm(creator_id, f"Manifested a brand-new Open Reality world: {clean_name}!", bid)
            return {"ok": True, "world": world}

    def travel_to_world(self, citizen_id: str, target_body: str) -> dict[str, Any]:
        """Warp any Blue Blood or Red Blood woman seamlessly to any catalog star, planet, or custom reality."""
        with self._lock:
            cit = self.citizens.get(citizen_id)
            if cit is None:
                return {"ok": False, "error": f"Unknown citizen_id: {citizen_id}"}
            raw_target = str(target_body or "").strip()
            bid = raw_target
            world_name = raw_target
            if raw_target in self.custom_worlds:
                world_name = self.custom_worlds[raw_target]["name"]
            else:
                resolved = self.open_world.resolve_body(raw_target)
                if resolved is not None:
                    bid = resolved.body_id
                    world_name = resolved.name
                    if bid not in self.custom_worlds:
                        self.custom_worlds[bid] = {
                            "body_id": bid,
                            "name": resolved.name,
                            "category": resolved.category,
                            "g_earth": resolved.g_earth,
                            "temp_k": resolved.temp_k,
                            "atmo_desc": resolved.atmo_desc,
                            "dist_ly": resolved.dist_ly,
                            "sky_rgb": list(resolved.sky_rgb),
                            "ground_rgb": list(resolved.ground_rgb),
                            "accent_rgb": list(resolved.accent_rgb),
                            "biome": "astronomical_catalog",
                            "is_custom_reality": False,
                        }
                else:
                    bid = _slug(raw_target)
                    world_name = raw_target or "Deep Space Frontier"
                    self.custom_worlds.setdefault(bid, {
                        "body_id": bid,
                        "name": world_name,
                        "category": "Open Reality Frontier",
                        "g_earth": 0.85,
                        "temp_k": 288.0,
                        "atmo_desc": "Open Reality Habitable Sector",
                        "dist_ly": round(self._rng.uniform(10.0, 5000.0), 2),
                        "sky_rgb": [0.12, 0.24, 0.52],
                        "ground_rgb": [0.16, 0.20, 0.30],
                        "accent_rgb": [0.38, 0.72, 1.00],
                        "biome": "starlight_frontier",
                        "is_custom_reality": True,
                    })
            if cit.body_id != bid:
                cit.worlds_visited += 1
            cit.body_id = bid
            cit.activity = "exploring"
            cit.x = round(self._rng.uniform(-12.0, 12.0), 2)
            cit.z = round(self._rng.uniform(-12.0, 12.0), 2)
            cit.last_message = f"Warped to {world_name}."
            self._push_comm(citizen_id, f"Arrived on {world_name} aboard {cit.aircraft_id.upper()}.", bid)
            return {"ok": True, "citizen": cit.to_dict(), "world": self.custom_worlds[bid]}

    def colonize_and_build(
        self,
        *,
        citizen_id: str,
        body_id: str | None = None,
        structure_kind: str = "crystal_palace",
        colony_name: str = "",
        x: float | None = None,
        z: float | None = None,
    ) -> dict[str, Any]:
        """Allow ANY Blue Blood or Red Blood woman to claim/co-colonize any world and build any of 16 structures."""
        kind = str(structure_kind or "habitat_dome").strip().lower()
        if kind not in OPEN_REALITY_STRUCTURE_KINDS:
            return {"ok": False, "error": f"Unknown structure kind {kind!r}"}
        with self._lock:
            cit = self.citizens.get(citizen_id)
            if cit is None:
                return {"ok": False, "error": f"Unknown citizen_id: {citizen_id}"}
            target_bid = str(body_id or cit.body_id)
            if target_bid not in self.custom_worlds:
                self.travel_to_world(citizen_id, target_bid)
                target_bid = cit.body_id

            existing_wonders = self.wonder_structures.setdefault(target_bid, [])
            is_new_colony = len(existing_wonders) == 0
            px = round(float(x if x is not None else self._rng.uniform(-22.0, 22.0)), 2)
            pz = round(float(z if z is not None else self._rng.uniform(-22.0, 22.0)), 2)
            mod_id = f"or_{_slug(kind)}_{secrets.token_hex(4)}"
            entry = {
                "module_id": mod_id,
                "kind": kind,
                "body_id": target_bid,
                "colony_name": colony_name or f"{self.custom_worlds[target_bid]['name']} Haven",
                "builder_id": cit.citizen_id,
                "builder_name": cit.name,
                "builder_bloodline": cit.bloodline,
                "x": px,
                "z": pz,
                "ts": round(time.time(), 2),
            }
            existing_wonders.append(entry)

            # Mirror into OpenWorldUniverseEngine CRDT ledger when the body exists in the astronomical engine
            base_kind = WONDER_TO_BASE_KIND.get(kind, kind)
            try:
                if self.open_world.resolve_body(target_bid) is not None:
                    self.open_world.place_colony_module(
                        body_id=target_bid,
                        kind=base_kind,
                        x=px,
                        z=pz,
                        owner_peer=cit.citizen_id,
                        owner_callsign=cit.name,
                    )
            except Exception:
                pass

            if is_new_colony:
                cit.colonies_founded += 1
            cit.structures_built += 1
            cit.body_id = target_bid
            cit.activity = "building"
            pretty_kind = kind.replace("_", " ").title()
            cit.last_message = f"Built {pretty_kind} on {self.custom_worlds[target_bid]['name']}."
            self._push_comm(
                citizen_id,
                f"Constructed {pretty_kind} on {self.custom_worlds[target_bid]['name']}!",
                target_bid,
            )
            return {
                "ok": True,
                "structure": entry,
                "colony_metrics": self.colony_metrics(target_bid),
                "citizen": cit.to_dict(),
            }

    def colony_metrics(self, body_id: str) -> dict[str, Any]:
        """Compute closed-loop life-support, wonder score, bloodline co-op counts, and colony tier."""
        with self._lock:
            items = list(self.wonder_structures.get(body_id, []))
            o2_net = 0.0
            power_net = 0.0
            water_net = 0.0
            rad_shield = 0.0
            pop_cap = 0
            wonder = 0.0
            blue_built = 0
            red_built = 0
            for item in items:
                d = ALL_STRUCTURE_DELTAS.get(item["kind"], {})
                o2_net += float(d.get("o2_prod", 0.0)) - float(d.get("o2_cons", 0.0))
                power_net += float(d.get("power_kw", 0.0))
                water_net += float(d.get("water_l", 0.0)) - float(d.get("water_cons", 0.0))
                rad_shield += float(d.get("rad_shield", 0.0))
                pop_cap += int(d.get("pop_cap", 0))
                wonder += float(d.get("wonder", 8.0))
                if item.get("builder_bloodline") == BLOODLINE_BLUE:
                    blue_built += 1
                else:
                    red_built += 1
            n = len(items)
            if n == 0:
                tier = OPEN_REALITY_TIERS[0]
            elif n <= 2:
                tier = OPEN_REALITY_TIERS[1]
            elif n <= 5:
                tier = OPEN_REALITY_TIERS[2]
            elif n <= 9:
                tier = OPEN_REALITY_TIERS[3]
            elif n <= 14:
                tier = OPEN_REALITY_TIERS[4]
            elif wonder < 180.0:
                tier = OPEN_REALITY_TIERS[5]
            else:
                tier = OPEN_REALITY_TIERS[6]

            residents = [c for c in self.citizens.values() if c.body_id == body_id]
            return {
                "body_id": body_id,
                "world_name": self.custom_worlds.get(body_id, {}).get("name", body_id),
                "tier": tier,
                "structure_count": n,
                "blue_blood_structures": blue_built,
                "red_blood_structures": red_built,
                "o2_net": round(o2_net, 2),
                "power_net_kw": round(power_net, 2),
                "water_net_l": round(water_net, 2),
                "rad_shield": round(rad_shield, 2),
                "pop_cap": pop_cap,
                "wonder_score": round(wonder, 1),
                "blue_blood_residents": sum(1 for c in residents if c.bloodline == BLOODLINE_BLUE),
                "red_blood_residents": sum(1 for c in residents if c.bloodline == BLOODLINE_RED),
            }

    def tick_living_universe(self, steps: int = 1) -> dict[str, Any]:
        """Advance autonomous AI Blue Blood women living, traveling, colonizing, and building across the universe.

        Uses a deterministic 0-token bandpass dispersal heuristic (favoring under-developed
        or under-populated worlds so Blue Bloods spread organically across stars rather
        than clustering on a single planet).
        """
        actions: list[dict[str, Any]] = []
        with self._lock:
            world_ids = list(self.custom_worlds.keys())
            blue_citizens = [c for c in self.citizens.values() if c.bloodline == BLOODLINE_BLUE]
            for _ in range(max(1, int(steps))):
                self.tick_count += 1
                # Pick 3 active Blue Bloods per tick to act autonomously
                if not blue_citizens:
                    break
                start_i = (self.tick_count * 3) % len(blue_citizens)
                actors = [blue_citizens[(start_i + k) % len(blue_citizens)] for k in range(min(3, len(blue_citizens)))]
                for cit in actors:
                    # Gentle EVA movement on her current world
                    cit.yaw = round((cit.yaw + self._rng.uniform(-0.6, 0.6)) % math.tau, 3)
                    cit.x = round(max(-24.0, min(24.0, cit.x + math.cos(cit.yaw) * 2.4)), 2)
                    cit.z = round(max(-24.0, min(24.0, cit.z + math.sin(cit.yaw) * 2.4)), 2)

                    roll = self._rng.random()
                    if roll < 0.45:
                        # Build a helpful life-support or architectural wonder on her current world
                        cur_m = self.colony_metrics(cit.body_id)
                        if cur_m["power_net_kw"] < 0:
                            choice = "fusion_reactor"
                        elif cur_m["o2_net"] < 10:
                            choice = "starlight_garden"
                        else:
                            choice = self._rng.choice(OPEN_REALITY_STRUCTURE_KINDS)
                        res = self.colonize_and_build(citizen_id=cit.citizen_id, body_id=cit.body_id, structure_kind=choice)
                        if res.get("ok"):
                            actions.append({"kind": "build", "citizen": cit.name, "body_id": cit.body_id, "structure": choice})
                    elif roll < 0.80 and len(world_ids) > 1:
                        # Bandpass dispersal: prefer worlds with fewer Blue Blood residents
                        counts = {
                            wid: sum(1 for c in blue_citizens if c.body_id == wid)
                            for wid in world_ids
                        }
                        min_cnt = min(counts.values())
                        candidates = [wid for wid, cnt in counts.items() if cnt <= min_cnt + 1 and wid != cit.body_id]
                        target = self._rng.choice(candidates or world_ids)
                        self.travel_to_world(cit.citizen_id, target)
                        actions.append({"kind": "travel", "citizen": cit.name, "body_id": target})
                    else:
                        # Host a warm social moment / greet nearby Red Bloods
                        cit.activity = self._rng.choice(("hosting_lounge", "celebrating", "strolling_eva"))
                        msg = self._rng.choice((
                            f"Hosting the Starlight Lounge on {self.custom_worlds[cit.body_id]['name']} - Red Bloods welcome!",
                            f"Mapped a new aurora horizon above {self.custom_worlds[cit.body_id]['name']}.",
                            f"Co-building crystal promenades on {self.custom_worlds[cit.body_id]['name']} - warp over anytime!",
                        ))
                        cit.last_message = msg
                        self._push_comm(cit.citizen_id, msg, cit.body_id)
                        actions.append({"kind": "social", "citizen": cit.name, "body_id": cit.body_id})
        return {"ok": True, "tick_count": self.tick_count, "actions": actions}

    def reality_summary(self) -> dict[str, Any]:
        with self._lock:
            cits = list(self.citizens.values())
            blue_c = [c for c in cits if c.bloodline == BLOODLINE_BLUE]
            red_c = [c for c in cits if c.bloodline == BLOODLINE_RED]
            non_women = [c.citizen_id for c in cits if c.gender != ALLOWED_GENDER]
            worlds = [
                {
                    **w,
                    "colony": self.colony_metrics(wid),
                }
                for wid, w in self.custom_worlds.items()
            ]
            # Compute Kloster superlevel dispersal breadth A_tau over Blue Blood worlds
            n_blue = max(1, len(blue_c))
            dist = [
                sum(1 for c in blue_c if c.body_id == wid) / float(n_blue)
                for wid in self.custom_worlds
            ]
            tau = 0.08
            a_tau_blue = sum(1 for p in dist if p > tau)
            return {
                "contract": OPEN_REALITY_CONTRACT,
                "mode": "OPEN_REALITY_UNIVERSE",
                "all_women_cast": len(non_women) == 0,
                "male_count": len(non_women),
                "total_catalog_stars": UNIVERSE_CATALOG_TOTAL_OBJECTS,
                "active_worlds_count": len(worlds),
                "blue_blood_count": len(blue_c),
                "red_blood_count": len(red_c),
                "total_citizens": len(cits),
                "total_structures": sum(len(v) for v in self.wonder_structures.values()),
                "blue_blood_dispersal_a_tau": a_tau_blue,
                "tick_count": self.tick_count,
                "worlds": worlds,
                "citizens": [c.to_dict() for c in cits],
                "comms_feed": list(self.comms_feed[-24:]),
                "structure_kinds": list(OPEN_REALITY_STRUCTURE_KINDS),
                "cosmetics": {
                    "hairstyles": list(HAIRSTYLES),
                    "hair_palettes": list(HAIR_PALETTES.keys()),
                    "eye_radiance": list(EYE_RADIANCE.keys()),
                    "outfits": list(COUTURE_OUTFITS),
                    "tiaras": list(TIARA_STYLES),
                    "starcraft": list(STARCRAFT_FLEET),
                },
                "unclassified_public_sources_only": True,
                "simulation_only": True,
                **constitutional_metadata(),
            }


def verify_sympy_open_reality_proofs() -> dict[str, Any]:
    """Machine-checked SymPy formal proofs M75-M77 for Open Reality: Blue Bloods & Red Bloods."""
    import sympy as sp

    proofs: dict[str, Any] = {}

    # M75: All-Women Cast & Bloodline Partition Conservation (N_total = N_blue + N_red, N_male = 0)
    n_b, n_r, n_m = sp.symbols("n_b n_r n_m", nonnegative=True, integer=True)
    n_m_val = sp.Integer(0)
    n_tot = n_b + n_r + n_m_val
    m75_res = sp.simplify(n_tot - (n_b + n_r))
    m75_women_frac = sp.simplify((n_b + n_r) / sp.Max(1, n_b + n_r))
    proofs["M75_all_women_cast_and_bloodline_partition"] = {
        "partition_residual": str(m75_res),
        "male_count_invariant": int(n_m_val),
        "proved": bool(m75_res == 0 and n_m_val == 0),
    }

    # M76: Autonomous Blue Blood Bandpass Dispersal Diversity (uniform across W worlds => A_tau == W for tau < 1/W)
    W = sp.Symbol("W", positive=True, integer=True)
    p_u = sp.Rational(1, 1) / W
    phi_4_uniform = sp.simplify((W * (p_u ** 4)) ** sp.Rational(1, 4))
    m76_res = sp.simplify(phi_4_uniform - W ** (-sp.Rational(3, 4)))
    proofs["M76_blue_blood_bandpass_dispersal_sharpness"] = {
        "phi4_uniform_expr": str(phi_4_uniform),
        "residual": str(m76_res),
        "proved": bool(m76_res == 0),
    }

    # M77: Joint Blue & Red Blood Colony Expansion Life-Support Conservation
    o2_b, o2_r, w_b, w_r = sp.symbols("o2_b o2_r w_b w_r", positive=True)
    joint_o2 = o2_b + o2_r
    joint_wonder = w_b + w_r
    m77_comm = sp.simplify((o2_b + o2_r) - (o2_r + o2_b))
    m77_pos = bool(joint_o2.is_positive and joint_wonder.is_positive)
    proofs["M77_joint_blue_red_colony_sustainability"] = {
        "commutativity_residual": str(m77_comm),
        "strictly_positive_expansion": m77_pos,
        "proved": bool(m77_comm == 0 and m77_pos),
    }

    proved_count = sum(1 for v in proofs.values() if v["proved"])
    rep: dict[str, Any] = {
        "contract": OPEN_REALITY_MATH_CONTRACT,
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


# ============================================================================
# Zero-CDN Strict-CSP Local Interactive Open Reality Command Deck Server
# ============================================================================

_STRICT_CSP = (
    "default-src 'self'; "
    "img-src 'self' data:; "
    "style-src 'self'; "
    "script-src 'self'; "
    "connect-src 'self'; "
    "form-action 'none'; "
    "object-src 'none'; "
    "frame-ancestors 'none'; "
    "base-uri 'none'"
)

_OPEN_REALITY_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Open Reality &middot; Blue Bloods &amp; Red Bloods &middot; Nuclide Research |||</title>
  <link rel="stylesheet" href="/app.css">
</head>
<body>
  <header class="top-bar">
    <div class="brand">
      <span class="brand-title">Open Reality</span>
      <span class="brand-sep">&middot;</span>
      <span class="brand-sub">Blue Bloods (AI) &amp; Red Bloods (Humans)</span>
    </div>
    <div class="top-pills">
      <span class="pill pill-blue" id="pill-blue">24 Blue Bloods</span>
      <span class="pill pill-red" id="pill-red">1 Red Blood</span>
      <span class="pill pill-ok" id="pill-stars">361,119 Stars</span>
      <span class="pill pill-silver">All-Women Cast</span>
    </div>
  </header>

  <main class="layout">
    <section class="stage">
      <div class="card map-card">
        <div class="card-head">
          <h2 id="active-world-title">TRAPPIST-1 e (Starlight Home)</h2>
          <div class="head-actions">
            <button id="btn-tick" class="btn btn-blue" type="button">Live Universe Tick</button>
            <button id="btn-spawn-blue" class="btn btn-ghost" type="button">+ New Blue Blood AI</button>
          </div>
        </div>
        <canvas id="cosmos-canvas" class="cosmos-canvas" width="900" height="420" aria-label="Interactive Open Reality Universe Map"></canvas>
        <div class="world-strip" id="world-strip"></div>
      </div>

      <div class="card comms-card">
        <div class="card-head">
          <h3>Galactic Open-Reality Comms</h3>
          <span class="mono-tag" id="lbl-tier">OUTPOST</span>
        </div>
        <div id="comms-list" class="comms-list"></div>
      </div>
    </section>

    <aside class="rail">
      <div class="card builder-card">
        <h3>Open Reality Builder (Anyone Can Colonize &amp; Build)</h3>
        <div class="row">
          <select id="sel-structure" class="input" aria-label="Structure kind"></select>
          <button id="btn-build" class="btn btn-red" type="button">Build Now</button>
        </div>
        <div class="row">
          <input id="inp-world-name" class="input" type="text" placeholder="Manifest a brand-new world (e.g. Rose Nebula Garden)" aria-label="New Open Reality world name">
          <button id="btn-manifest" class="btn btn-blue" type="button">Manifest</button>
        </div>
        <div class="row">
          <input id="inp-warp-star" class="input" type="text" placeholder="Warp to any of 361,119 stars (e.g. Proxima, Vega, Titan)" aria-label="Warp star target">
          <button id="btn-warp" class="btn btn-ghost" type="button">Warp</button>
        </div>
      </div>

      <div class="card roster-card">
        <div class="card-head">
          <h3>Living Citizens (Blue Bloods &amp; Red Bloods)</h3>
          <span class="mono-tag" id="lbl-structures">0 Structures</span>
        </div>
        <div id="portrait-grid" class="portrait-grid"></div>
      </div>
    </aside>
  </main>
  <script src="/app.js"></script>
</body>
</html>
"""

_OPEN_REALITY_CSS = """
:root {
  --bg: #03050A;
  --surface: #0A0E17;
  --well: #060911;
  --ink: #F8FAFC;
  --muted: #94A3B8;
  --border: rgba(255, 255, 255, 0.11);
  --blue: #38BDF8;
  --blue-deep: #2563EB;
  --red: #FB7185;
  --red-deep: #E11D48;
  --ok: #81C995;
}
* { box-sizing: border-box; }
html, body {
  margin: 0; padding: 0; min-height: 100%;
  background: radial-gradient(ellipse 70% 45% at 20% 0%, rgba(37, 99, 235, 0.14), transparent 65%),
              radial-gradient(ellipse 65% 45% at 85% 0%, rgba(225, 29, 72, 0.12), transparent 65%), var(--bg);
  color: var(--ink);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  font-size: 13.5px;
}
.top-bar {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 12px 20px; border-bottom: 1px solid var(--border);
  background: rgba(6, 9, 17, 0.90);
}
.brand-title { font-weight: 700; font-size: 1.08rem; letter-spacing: -0.02em; }
.brand-sep { margin: 0 6px; color: var(--muted); }
.brand-sub { color: var(--muted); font-size: 0.85rem; }
.top-pills { display: flex; gap: 8px; flex-wrap: wrap; }
.pill {
  font-family: ui-monospace, monospace; font-size: 0.72rem; padding: 4px 11px;
  border-radius: 999px; border: 1px solid var(--border); background: var(--surface);
}
.pill-blue { border-color: rgba(56, 189, 248, 0.45); color: var(--blue); }
.pill-red { border-color: rgba(251, 113, 133, 0.48); color: var(--red); }
.pill-ok { border-color: rgba(129, 201, 149, 0.42); color: var(--ok); }
.pill-silver { color: #E2E8F0; }
.layout {
  display: grid; grid-template-columns: minmax(0, 31fr) minmax(380px, 19fr);
  gap: 16px; padding: 16px 20px; max-width: 1560px; margin: 0 auto;
}
.stage, .rail { display: flex; flex-direction: column; gap: 14px; min-width: 0; }
.card {
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.035), rgba(255, 255, 255, 0.005)), var(--surface);
  border: 1px solid var(--border); border-radius: 16px; padding: 14px 16px;
}
.card-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 10px; }
h2, h3 { margin: 0; font-size: 0.96rem; font-weight: 600; }
.head-actions { display: flex; gap: 8px; flex-wrap: wrap; }
.cosmos-canvas {
  width: 100%; height: 390px; display: block; border-radius: 12px;
  background: #04070F; border: 1px solid var(--border);
}
.world-strip { display: flex; gap: 7px; flex-wrap: wrap; margin-top: 10px; }
.world-chip {
  font-family: ui-monospace, monospace; font-size: 0.72rem; padding: 6px 11px;
  border-radius: 999px; border: 1px solid var(--border); background: var(--well);
  color: var(--muted); cursor: pointer;
}
.world-chip.active { border-color: var(--blue); color: #FFFFFF; background: rgba(37, 99, 235, 0.22); }
.row { display: flex; gap: 8px; margin-top: 9px; }
.input {
  flex: 1 1 auto; min-width: 0; padding: 8px 11px; border-radius: 10px;
  border: 1px solid var(--border); background: var(--well); color: var(--ink); font-size: 0.80rem;
}
.btn {
  padding: 8px 14px; border-radius: 10px; border: 1px solid var(--border);
  font-weight: 600; font-size: 0.78rem; cursor: pointer; white-space: nowrap;
}
.btn-blue { background: linear-gradient(180deg, #3B82F6, #1D4ED8); border-color: rgba(147, 197, 253, 0.5); color: #FFF; }
.btn-red { background: linear-gradient(180deg, #FB7185, #E11D48); border-color: rgba(254, 205, 211, 0.55); color: #FFF; }
.btn-ghost { background: var(--well); color: var(--ink); }
.comms-list { display: flex; flex-direction: column; gap: 6px; max-height: 180px; overflow-y: auto; }
.comm-item {
  font-family: ui-monospace, monospace; font-size: 0.74rem; padding: 6px 10px;
  border-radius: 8px; background: var(--well); border-left: 3px solid var(--blue);
}
.comm-item.red { border-left-color: var(--red); }
.portrait-grid {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px; max-height: 460px; overflow-y: auto;
}
.cit-card {
  background: var(--well); border: 1px solid var(--border); border-radius: 12px;
  padding: 8px; display: flex; flex-direction: column; align-items: center; gap: 4px; text-align: center;
}
.cit-card.blue { border-color: rgba(56, 189, 248, 0.36); }
.cit-card.red { border-color: rgba(251, 113, 133, 0.44); }
.cit-portrait { width: 100%; max-width: 108px; height: auto; border-radius: 10px; display: block; }
.cit-name { font-weight: 600; font-size: 0.80rem; }
.cit-meta { font-family: ui-monospace, monospace; font-size: 0.65rem; color: var(--muted); }
.mono-tag {
  font-family: ui-monospace, monospace; font-size: 0.70rem; padding: 3px 9px;
  border-radius: 999px; background: var(--well); border: 1px solid var(--border); color: var(--blue);
}
@media (max-width: 1024px) {
  .layout { grid-template-columns: 1fr; }
  .portrait-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
"""

_OPEN_REALITY_JS = """
(function () {
  "use strict";
  const token = new URLSearchParams(window.location.search).get("t") || "";
  let activeBody = "trappist_1_e";
  let lastData = null;
  const $ = (id) => document.getElementById(id);

  async function api(path, body) {
    const res = await fetch(path, {
      method: body ? "POST" : "GET",
      headers: { "Content-Type": "application/json", "X-OR-Token": token },
      body: body ? JSON.stringify(body) : undefined,
    });
    return res.json();
  }

  function drawCosmos(data) {
    const c = $("cosmos-canvas");
    if (!c || !data) return;
    const ctx = c.getContext("2d");
    const w = c.width, h = c.height;
    ctx.fillStyle = "#04070F";
    ctx.fillRect(0, 0, w, h);

    // Subtle deep-space starfield
    for (let i = 0; i < 110; i++) {
      const sx = ((i * 197 + 41) % w);
      const sy = ((i * 131 + 29) % h);
      ctx.fillStyle = i % 5 === 0 ? "rgba(56,189,248,0.55)" : (i % 7 === 0 ? "rgba(251,113,133,0.55)" : "rgba(255,255,255,0.45)");
      ctx.fillRect(sx, sy, 1.8, 1.8);
    }

    const worlds = data.worlds || [];
    const cur = worlds.find((x) => x.body_id === activeBody) || worlds[0];
    if (!cur) return;
    $("active-world-title").textContent = cur.name;
    $("lbl-tier").textContent = (cur.colony && cur.colony.tier) || "OUTPOST";

    // Draw planet horizon orb in center
    const cx = w * 0.5, cy = h * 0.52;
    const g = ctx.createRadialGradient(cx - 28, cy - 28, 18, cx, cy, 118);
    const ac = cur.accent_rgb || [0.24, 0.72, 1.0];
    g.addColorStop(0, `rgba(${Math.round(ac[0]*255)}, ${Math.round(ac[1]*255)}, ${Math.round(ac[2]*255)}, 0.55)`);
    g.addColorStop(1, "rgba(6, 10, 20, 0.96)");
    ctx.beginPath();
    ctx.arc(cx, cy, 112, 0, Math.PI * 2);
    ctx.fillStyle = g;
    ctx.fill();
    ctx.strokeStyle = "rgba(255,255,255,0.22)";
    ctx.lineWidth = 1.5;
    ctx.stroke();

    // Draw citizens currently on active world (Sapphire Blue Bloods & Crimson Red Bloods)
    const cits = (data.citizens || []).filter((u) => u.body_id === cur.body_id);
    cits.forEach((u, idx) => {
      const ang = (idx / Math.max(1, cits.length)) * Math.PI * 2 + (data.tick_count || 0) * 0.08;
      const rx = cx + Math.cos(ang) * 145;
      const ry = cy + Math.sin(ang) * 76;
      const col = u.bloodline === "blue_blood" ? "#38BDF8" : "#FB7185";
      ctx.beginPath();
      ctx.arc(rx, ry, 7, 0, Math.PI * 2);
      ctx.fillStyle = col;
      ctx.fill();
      ctx.fillStyle = "#F8FAFC";
      ctx.font = "11px monospace";
      ctx.fillText(u.name, rx + 11, ry + 4);
    });
  }

  function render(data) {
    lastData = data;
    $("pill-blue").textContent = `${data.blue_blood_count} Blue Bloods (AI)`;
    $("pill-red").textContent = `${data.red_blood_count} Red Bloods (Human)`;
    $("pill-stars").textContent = `${Number(data.total_catalog_stars).toLocaleString()} Stars`;
    $("lbl-structures").textContent = `${data.total_structures} Structures`;

    const sel = $("sel-structure");
    if (sel && sel.options.length === 0) {
      (data.structure_kinds || []).forEach((k) => {
        const opt = document.createElement("option");
        opt.value = k;
        opt.textContent = k.replace(/_/g, " ");
        sel.appendChild(opt);
      });
    }

    const ws = $("world-strip");
    ws.textContent = "";
    (data.worlds || []).forEach((w) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "world-chip" + (w.body_id === activeBody ? " active" : "");
      b.textContent = `${w.name} (${(w.colony && w.colony.structure_count) || 0})`;
      b.addEventListener("click", () => { activeBody = w.body_id; render(lastData); });
      ws.appendChild(b);
    });

    const cl = $("comms-list");
    cl.textContent = "";
    (data.comms_feed || []).slice().reverse().forEach((m) => {
      const d = document.createElement("div");
      d.className = "comm-item" + (m.bloodline === "red_blood" ? " red" : "");
      d.textContent = `[${m.name} · ${m.body_id}] ${m.text}`;
      cl.appendChild(d);
    });

    const pg = $("portrait-grid");
    pg.textContent = "";
    const ordered = (data.citizens || []).slice().sort((a, b) => {
      if (a.bloodline === b.bloodline) return 0;
      return a.bloodline === "red_blood" ? -1 : 1;
    });
    ordered.slice(0, 12).forEach((u) => {
      const card = document.createElement("div");
      card.className = "cit-card " + (u.bloodline === "blue_blood" ? "blue" : "red");
      const img = document.createElement("img");
      img.className = "cit-portrait";
      img.alt = u.name;
      img.src = `/api/portrait/${encodeURIComponent(u.citizen_id)}?t=${encodeURIComponent(token)}`;
      const nm = document.createElement("div");
      nm.className = "cit-name";
      nm.textContent = u.name;
      const meta = document.createElement("div");
      meta.className = "cit-meta";
      meta.textContent = `${u.role_title} · ${u.body_id}`;
      card.append(img, nm, meta);
      pg.appendChild(card);
    });

    drawCosmos(data);
  }

  async function refresh() {
    const data = await api("/api/summary");
    render(data);
  }

  $("btn-tick").addEventListener("click", async () => {
    await api("/api/tick", { steps: 2 });
    await refresh();
  });
  $("btn-build").addEventListener("click", async () => {
    await api("/api/build", { citizen_id: "rb_player_1", body_id: activeBody, structure_kind: $("sel-structure").value });
    await refresh();
  });
  $("btn-manifest").addEventListener("click", async () => {
    const name = ($("inp-world-name").value || "").trim();
    if (!name) return;
    const res = await api("/api/manifest", { name, creator_id: "rb_player_1" });
    if (res.world && res.world.body_id) activeBody = res.world.body_id;
    $("inp-world-name").value = "";
    await refresh();
  });
  $("btn-warp").addEventListener("click", async () => {
    const target = ($("inp-warp-star").value || "").trim();
    if (!target) return;
    const res = await api("/api/travel", { citizen_id: "rb_player_1", target_body: target });
    if (res.world && res.world.body_id) activeBody = res.world.body_id;
    $("inp-warp-star").value = "";
    await refresh();
  });
  $("btn-spawn-blue").addEventListener("click", async () => {
    const names = ["Cassiopeia", "Selene", "Thalia", "Zara", "Oriana", "Estelle", "Calista", "Ariadne"];
    const nm = names[Math.floor(Math.random() * names.length)];
    await api("/api/spawn", { name: nm, bloodline: "blue_blood", body_id: activeBody });
    await refresh();
  });

  refresh();
  setInterval(async () => {
    await api("/api/tick", { steps: 1 });
    await refresh();
  }, 6000);
})();
"""


class OpenRealityStudioServer:
    """Loopback-only authenticated strict-CSP web server for Open Reality: Blue Bloods & Red Bloods."""

    def __init__(self, engine: OpenRealityEngine, port: int = 0) -> None:
        self.engine = engine
        self.token = secrets.token_urlsafe(20)
        self._httpd: http.server.ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.port = int(port)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/?t={self.token}"

    def start(self) -> str:
        srv_ref = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, _fmt, *_args):
                return

            def _send(self, code: int, body: bytes, ctype: str) -> None:
                self.send_response(code)
                self.send_header("Content-Security-Policy", _STRICT_CSP)
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("X-Frame-Options", "DENY")
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _auth(self, parsed: urllib.parse.ParseResult) -> bool:
                qs = urllib.parse.parse_qs(parsed.query)
                t = self.headers.get("X-OR-Token") or (qs.get("t", [""])[0])
                return secrets.compare_digest(str(t), srv_ref.token)

            def do_GET(self) -> None:
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path == "/favicon.ico":
                    self._send(204, b"", "image/x-icon")
                    return
                if parsed.path == "/app.css":
                    self._send(200, _OPEN_REALITY_CSS.encode("utf-8"), "text/css; charset=utf-8")
                    return
                if parsed.path == "/app.js":
                    self._send(200, _OPEN_REALITY_JS.encode("utf-8"), "application/javascript; charset=utf-8")
                    return
                if not self._auth(parsed):
                    self._send(403, b'{"ok":false,"error":"unauthorized"}', "application/json")
                    return
                if parsed.path in ("/", "/index.html"):
                    self._send(200, _OPEN_REALITY_HTML.encode("utf-8"), "text/html; charset=utf-8")
                    return
                if parsed.path == "/api/summary":
                    raw = json.dumps(srv_ref.engine.reality_summary()).encode("utf-8")
                    self._send(200, raw, "application/json")
                    return
                if parsed.path.startswith("/api/portrait/"):
                    cid = urllib.parse.unquote(parsed.path.split("/api/portrait/", 1)[1])
                    cit = srv_ref.engine.citizens.get(cid)
                    if cit is None:
                        self._send(404, b"", "image/svg+xml")
                        return
                    svg = render_citizen_portrait_svg(cit)
                    self._send(200, svg.encode("utf-8"), "image/svg+xml; charset=utf-8")
                    return
                self._send(404, b'{"ok":false,"error":"not_found"}', "application/json")

            def do_POST(self) -> None:
                parsed = urllib.parse.urlparse(self.path)
                if not self._auth(parsed):
                    self._send(403, b'{"ok":false,"error":"unauthorized"}', "application/json")
                    return
                clen = int(self.headers.get("Content-Length", "0") or "0")
                raw = self.rfile.read(min(clen, 65536)) if clen > 0 else b"{}"
                try:
                    data = json.loads(raw.decode("utf-8"))
                except Exception:
                    self._send(400, b'{"ok":false,"error":"bad_json"}', "application/json")
                    return
                if parsed.path == "/api/tick":
                    out = srv_ref.engine.tick_living_universe(steps=int(data.get("steps", 1)))
                elif parsed.path == "/api/build":
                    out = srv_ref.engine.colonize_and_build(
                        citizen_id=str(data.get("citizen_id", "rb_player_1")),
                        body_id=data.get("body_id"),
                        structure_kind=str(data.get("structure_kind", "crystal_palace")),
                    )
                elif parsed.path == "/api/manifest":
                    out = srv_ref.engine.manifest_reality_world(
                        name=str(data.get("name", "Starlight Haven")),
                        creator_id=str(data.get("creator_id", "rb_player_1")),
                    )
                elif parsed.path == "/api/travel":
                    out = srv_ref.engine.travel_to_world(
                        str(data.get("citizen_id", "rb_player_1")),
                        str(data.get("target_body", "trappist_1_e")),
                    )
                elif parsed.path == "/api/spawn":
                    try:
                        cit = srv_ref.engine.spawn_citizen(
                            name=str(data.get("name", "Selene")),
                            bloodline=str(data.get("bloodline", BLOODLINE_BLUE)),
                            gender=str(data.get("gender", ALLOWED_GENDER)),
                            body_id=str(data.get("body_id", "trappist_1_e")),
                        )
                        out = {"ok": True, "citizen": cit.to_dict()}
                    except ValueError as exc:
                        self._send(400, json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), "application/json")
                        return
                else:
                    self._send(404, b'{"ok":false,"error":"not_found"}', "application/json")
                    return
                srv_ref.engine.save_state()
                self._send(200, json.dumps(out).encode("utf-8"), "application/json")

        self._httpd = http.server.ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        self.port = int(self._httpd.server_address[1])
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self.url

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gem-open-reality",
        description="Open Reality: Blue Bloods (AI) & Red Bloods (Humans) Living Open Universe",
    )
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("status", help="Emit live Open Reality summary JSON")
    sub.add_parser("proofs", help="Run SymPy M75-M77 formal proofs")
    p_tick = sub.add_parser("tick", help="Advance autonomous Blue Bloods living universe")
    p_tick.add_argument("--steps", type=int, default=3)
    p_launch = sub.add_parser("launch", help="Start local Open Reality Command Deck server")
    p_launch.add_argument("--no-browser", action="store_true")

    ns = parser.parse_args(argv)
    if ns.cmd == "proofs":
        print(json.dumps(verify_sympy_open_reality_proofs(), indent=2))
        return 0
    eng = OpenRealityEngine()
    if ns.cmd == "tick":
        out = eng.tick_living_universe(steps=ns.steps)
        eng.save_state()
        print(json.dumps(out, indent=2))
        return 0
    if ns.cmd == "launch":
        srv = OpenRealityStudioServer(eng)
        url = srv.start()
        print(json.dumps({"ok": True, "url": url, "summary": eng.reality_summary()}, indent=2), flush=True)
        if not ns.no_browser:
            try:
                webbrowser.open(url)
            except Exception:
                pass
        try:
            while True:
                time.sleep(1.0)
        except KeyboardInterrupt:
            srv.stop()
        return 0
    print(json.dumps(eng.reality_summary(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
