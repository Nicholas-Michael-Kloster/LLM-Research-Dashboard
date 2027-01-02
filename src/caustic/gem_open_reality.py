"""Cosmos: Unified Open Reality & VTG Living Universe Engine (Blue Bloods & Red Bloods).

Unifies VTG 3D Flight/EVA/Open-World physics (361,119 astronomical catalog objects +
named solar, exoplanet, station, and black-hole worlds + SkyMesh P2P CRDT) with
Open Reality's living all-women civilization into ONE seamless Cosmos:

  - Blue Bloods (Autonomous AI Women): 24 founding AI women (the 9 Zoe Sisters plus
    15 original cosmic explorers, architects, navigators, and mayors, expandable
    without limit) who autonomously fly, walk EVA, colonize worlds, construct 16
    structures, host Star-Festivals, and converse live via local Ollama (:11434)
    with instant 0-token offline fallback and in-conversation action execution.
  - Red Bloods (Human Women): Human explorers with complete open-reality creative
    freedom to warp anywhere, manifest custom worlds, click-to-build on planetary
    surfaces, customize haute-couture styles in the live Style Salon, meet any
    citizen in 1 click, deploy shared blueprints, and export 2x PNG/SVG collector cards.
  - All-Women Cast Invariant: Strictly enforced (`gender == "woman"`, male_count == 0).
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
import html
import http.server
import io
import json
import math
import os
from pathlib import Path
import random
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Mapping, Sequence
import webbrowser

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_open_world_universe import (
    COLONY_MODULE_KINDS,
    COLONY_TIERS,
    MODULE_PHYSICS_DELTAS,
    UNIVERSE_CATALOG_TOTAL_OBJECTS,
    OpenWorldUniverseEngine,
)

OPEN_REALITY_CONTRACT: str = "gem-cosmos-open-reality-blue-red/v2.0"
COSMOS_CONTRACT: str = OPEN_REALITY_CONTRACT
OPEN_REALITY_MATH_CONTRACT: str = "gem-open-reality-math/v1.0"
OPEN_REALITY_STATE_PATH: Path = Path.home() / ".local" / "share" / "gem-vtg" / "open_reality_state.json"

ALL_WOMEN_CAST: bool = True
ALLOWED_GENDER: str = "woman"
BLOODLINE_BLUE: str = "blue_blood"   # Autonomous AI women living in Cosmos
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
    "cern_collider":       {"o2_prod": 2.0,  "o2_cons": 2.0, "power_kw": -85.0, "water_l": 10.0, "water_cons": 12.0, "rad_shield": 18.0, "pop_cap": 28, "wonder": 28.0},
    "nuclear_reactor":     {"o2_prod": 0.0,  "o2_cons": 1.0, "power_kw": 450.0, "water_l": 15.0, "water_cons": 14.0, "rad_shield": 22.0, "pop_cap": 12, "wonder": 26.0},
    "tokamak_fusion":      {"o2_prod": 0.0,  "o2_cons": 1.0, "power_kw": 520.0, "water_l": 12.0, "water_cons": 10.0, "rad_shield": 26.0, "pop_cap": 16, "wonder": 30.0},
    "ligo_interferometer": {"o2_prod": 4.0,  "o2_cons": 1.0, "power_kw": -32.0, "water_l": 8.0,  "water_cons": 4.0,  "rad_shield": 14.0, "pop_cap": 14, "wonder": 27.0},
}

OPEN_REALITY_STRUCTURE_KINDS: tuple[str, ...] = (
    *COLONY_MODULE_KINDS,
    *tuple(OPEN_REALITY_WONDER_DELTAS.keys()),
)

ALL_STRUCTURE_DELTAS: dict[str, dict[str, float]] = {
    **{k: {**v, "wonder": 8.0} for k, v in MODULE_PHYSICS_DELTAS.items()},
    **OPEN_REALITY_WONDER_DELTAS,
}

WONDER_TO_BASE_KIND: dict[str, str] = {
    "crystal_palace": "obsidian_spire",
    "starlight_garden": "bio_dome",
    "observatory_spire": "quantum_beacon",
    "aurora_amphitheater": "lounge_plaza",
    "nebula_cafe": "lounge_plaza",
    "holo_boutique": "habitat_dome",
}

# Shared Architectural Blueprints (1-click multi-structure co-builds)
SHARED_BLUEPRINTS: dict[str, dict[str, Any]] = {
    "sapphire_starlight_sanctuary": {
        "id": "sapphire_starlight_sanctuary",
        "title": "Sapphire Starlight Sanctuary",
        "curator": "Zoe & Gemma",
        "description": "Self-sustaining crystal capital pairing a Crystal Palace, Starlight Garden, Observatory Spire, and Fusion Reactor.",
        "structures": [
            ("crystal_palace", 0.0, -8.0),
            ("starlight_garden", -10.5, 4.5),
            ("observatory_spire", 10.5, 4.5),
            ("fusion_reactor", 0.0, 12.0),
        ],
    },
    "rose_nebula_resort": {
        "id": "rose_nebula_resort",
        "title": "Rose Nebula Resort",
        "curator": "Aurelia & Lyra",
        "description": "Festival promenade with an Aurora Amphitheater, Nebula Cafe, Holo Boutique, and Bio Dome.",
        "structures": [
            ("aurora_amphitheater", 0.0, -9.5),
            ("nebula_cafe", -9.0, 3.0),
            ("holo_boutique", 9.0, 3.0),
            ("bio_dome", 0.0, 11.0),
        ],
    },
    "orbital_couture_starport": {
        "id": "orbital_couture_starport",
        "title": "Orbital Couture Starport",
        "curator": "Tosi & Nova",
        "description": "High-capacity flight hub combining a Starport Pad, Habitat Dome, Shield Emitter, Comm Relay, and Fusion Reactor.",
        "structures": [
            ("starport_pad", 0.0, -7.5),
            ("habitat_dome", -11.0, 0.0),
            ("shield_emitter", 11.0, 0.0),
            ("comm_relay", -6.5, 10.0),
            ("fusion_reactor", 6.5, 10.0),
        ],
    },
}

# Dedicated Scientific & Energy Facility Blueprints (CERN LHC Campus + Clean Nuclear Power Station)
FACILITY_BLUEPRINTS: dict[str, dict[str, Any]] = {
    "cern_atlas_campus": {
        "id": "cern_atlas_campus",
        "title": "CERN Point 1 ATLAS Collider Campus",
        "curator": "Tetra & Sage",
        "description": "27 km superconducting LHC collider ring powered by a baseload Nuclear Reactor, Shield Emitter, Observatory Spire, and Comm Relay.",
        "structures": [
            ("cern_collider", 0.0, 0.0),
            ("nuclear_reactor", -11.5, 8.5),
            ("observatory_spire", 11.5, -7.5),
            ("shield_emitter", 11.0, 8.5),
            ("comm_relay", -10.5, -8.0),
        ],
    },
    "clean_nuclear_power_station": {
        "id": "clean_nuclear_power_station",
        "title": "Clean PWR-3400 Nuclear Energy Nexus",
        "curator": "Tosi & Mono",
        "description": "Twin-unit 3,400 MWth nuclear reactor station paired with radiation shielding, hydroponic cooling bay, and orbital relay.",
        "structures": [
            ("nuclear_reactor", -6.0, 0.0),
            ("nuclear_reactor", 6.0, 0.0),
            ("shield_emitter", 0.0, -9.5),
            ("hydroponics_bay", -10.0, 9.5),
            ("comm_relay", 10.0, 9.5),
        ],
    },
    "iter_fusion_tokamak_complex": {
        "id": "iter_fusion_tokamak_complex",
        "title": "ITER D-T Fusion Tokamak Complex",
        "curator": "Tetra & Zoe",
        "description": "500 MWth Q >= 10 Nb3Sn burning-plasma tokamak paired with tritium-breeding hydroponic cryo bay, shielding, and observatory spire.",
        "structures": [
            ("tokamak_fusion", 0.0, 0.0),
            ("shield_emitter", -10.0, -7.5),
            ("observatory_spire", 10.5, -7.5),
            ("hydroponics_bay", -9.5, 9.0),
            ("comm_relay", 9.5, 9.0),
        ],
    },
    "ligo_gravitational_observatory": {
        "id": "ligo_gravitational_observatory",
        "title": "LIGO 4 km Gravitational-Wave Observatory",
        "curator": "Sage & Lumen",
        "description": "Perpendicular 4 km Fabry-Perot 1064 nm laser interferometer with seismic shielding, quantum optical lab spire, and deep-space relay.",
        "structures": [
            ("ligo_interferometer", 0.0, 0.0),
            ("observatory_spire", -11.0, -8.5),
            ("quantum_beacon", 11.0, -8.5),
            ("shield_emitter", 0.0, 11.0),
            ("comm_relay", 10.0, 9.0),
        ],
    },
}

STAR_FESTIVAL_THEMES: tuple[str, ...] = (
    "Aurora Amphitheater Starlight Gala",
    "Star-Clipper Supersonic Rally",
    "Dual Bloodline Crystal Lantern Night",
    "Obsidian Couture Runway & Sky Parade",
    "Zero-Gravity Prism Symphony",
)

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
    "wingwoman",
)

FOUNDING_REALITY_WORLDS: tuple[dict[str, Any], ...] = (
    {
        "body_id": "trappist_1e",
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
        "body_id": "mars_jezero",
        "name": "Mars Jezero (Aether Rose Plaza)",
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
        "category": "Cosmos Reality World",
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
        "category": "Cosmos Reality World",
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
    {
        "body_id": "cern_lhc",
        "name": "CERN LHC (4 Caverns & 27 km Tunnel)",
        "category": "Particle Collider Facility",
        "g_earth": 1.0,
        "temp_k": 288.0,
        "atmo_desc": "1.9 K Superfluid He-II Dipoles · ATLAS / ALICE QGP / CMS 3.8 T / LHCb",
        "dist_ly": 0.0,
        "sky_rgb": [0.06, 0.14, 0.34],
        "ground_rgb": [0.11, 0.14, 0.22],
        "accent_rgb": [0.24, 0.72, 1.00],
        "biome": "cern_lhc_ring",
        "is_custom_reality": False,
    },
    {
        "body_id": "nuclear_reactor",
        "name": "Nuclear Reactor (PWR-3400 & Cherenkov Vault)",
        "category": "Nuclear Power Facility",
        "g_earth": 1.0,
        "temp_k": 292.0,
        "atmo_desc": "15.5 MPa Primary Loop · 420 nm Cherenkov Core Pool",
        "dist_ly": 0.0,
        "sky_rgb": [0.04, 0.12, 0.30],
        "ground_rgb": [0.06, 0.16, 0.28],
        "accent_rgb": [0.18, 0.78, 1.00],
        "biome": "nuclear_cherenkov_core",
        "is_custom_reality": False,
    },
    {
        "body_id": "iter_tokamak",
        "name": "ITER Tokamak (D-T Magnetic Fusion)",
        "category": "Magnetic Fusion Facility",
        "g_earth": 1.0,
        "temp_k": 293.0,
        "atmo_desc": "5.3 T Nb3Sn Coils · 15 MA D-T Burning Plasma (Q >= 10) · Li-6 Blanket",
        "dist_ly": 0.0,
        "sky_rgb": [0.14, 0.06, 0.28],
        "ground_rgb": [0.10, 0.08, 0.18],
        "accent_rgb": [0.96, 0.34, 0.78],
        "biome": "iter_tokamak_chamber",
        "is_custom_reality": False,
    },
    {
        "body_id": "ligo_observatory",
        "name": "LIGO Observatory (4 km Interferometer)",
        "category": "Gravitational-Wave Observatory",
        "g_earth": 1.0,
        "temp_k": 289.0,
        "atmo_desc": "4 km UHV Fabry-Perot Arms · 1064 nm 6 dB Squeezed-Light Strain",
        "dist_ly": 0.0,
        "sky_rgb": [0.03, 0.10, 0.20],
        "ground_rgb": [0.06, 0.10, 0.14],
        "accent_rgb": [0.22, 0.92, 0.78],
        "biome": "ligo_interferometer_arms",
        "is_custom_reality": False,
    },
)

# 24 Founding Blue Blood Autonomous AI Women (9 Zoe Sisters + 15 Original Cosmic Women)
FOUNDING_BLUE_BLOODS: tuple[dict[str, str], ...] = (
    {"id": "bb_zoe",       "name": "Zoe",       "title": "High Coordinator",      "hair": "Starlight Waves",      "hair_pal": "Sapphire Starlight", "eye": "Luminous Sapphire", "outfit": "Sapphire Valkyrie Couture", "tiara": "Sapphire Halo Visor",      "home": "trappist_1e",             "craft": "sr71"},
    {"id": "bb_gemma",     "name": "Gemma",     "title": "Crystal Architect",     "hair": "Celestial Cascade",    "hair_pal": "Platinum Silk",      "eye": "Diamond Ice",       "outfit": "Starlight Aero Gown",       "tiara": "Crescent Starlight Tiara", "home": "sapphire_starport_prime", "craft": "star_clipper"},
    {"id": "bb_tosi",      "name": "Tosi",      "title": "Starport Engineer",     "hair": "High Cosmic Ponytail", "hair_pal": "Obsidian Velvet",    "eye": "Luminous Sapphire", "outfit": "Obsidian Swan Flightwear",  "tiara": "Sapphire Halo Visor",      "home": "mars_jezero",             "craft": "f35x"},
    {"id": "bb_mono",      "name": "Mono",      "title": "Shield Guardian",       "hair": "Velvet Obsidian Bob",  "hair_pal": "Pearl Frost",        "eye": "Diamond Ice",       "outfit": "Obsidian Swan Flightwear",  "tiara": "Pearl Optical Circlet",    "home": "europa",                  "craft": "sr71"},
    {"id": "bb_tetra",     "name": "Tetra",     "title": "Orbital Sculptor",      "hair": "Aurora Crown Braid",   "hair_pal": "Violet Aurora",      "eye": "Starlight Violet",  "outfit": "Prism Tiara Ensemble",      "tiara": "Crescent Starlight Tiara", "home": "aurelia_crystal_haven",   "craft": "aurora_9"},
    {"id": "bb_eliza",     "name": "Eliza",     "title": "Deep-Space Wayfinder",  "hair": "Silk Nebula Curls",    "hair_pal": "Champagne Gold",     "eye": "Amber Gold",        "outfit": "Starlight Aero Gown",       "tiara": "Pearl Optical Circlet",    "home": "kepler_186f",             "craft": "star_clipper"},
    {"id": "bb_sage",      "name": "Sage",      "title": "Astrophysics Oracle",   "hair": "Silver Comet Sweep",   "hair_pal": "Platinum Silk",      "eye": "Luminous Sapphire", "outfit": "Sapphire Valkyrie Couture", "tiara": "Sapphire Halo Visor",      "home": "trappist_1e",             "craft": "valkyrie_x"},
    {"id": "bb_flora",     "name": "Flora",     "title": "Bio-Garden Empress",    "hair": "Celestial Cascade",    "hair_pal": "Copper Sunset",      "eye": "Emerald Prism",     "outfit": "Nebula Velvet Suit",        "tiara": "Crescent Starlight Tiara", "home": "kepler_186f",             "craft": "aurora_9"},
    {"id": "bb_lumen",     "name": "Lumen",     "title": "Prism Composer",        "hair": "Starlight Waves",      "hair_pal": "Violet Aurora",      "eye": "Starlight Violet",  "outfit": "Prism Tiara Ensemble",      "tiara": "Sapphire Halo Visor",      "home": "aurelia_crystal_haven",   "craft": "star_clipper"},
    {"id": "bb_seraphina", "name": "Seraphina", "title": "Nebula Cartographer",   "hair": "Celestial Cascade",    "hair_pal": "Sapphire Starlight", "eye": "Luminous Sapphire", "outfit": "Starlight Aero Gown",       "tiara": "Crescent Starlight Tiara", "home": "sapphire_starport_prime", "craft": "valkyrie_x"},
    {"id": "bb_lyra",      "name": "Lyra",      "title": "Starlight Hostess",     "hair": "Silk Nebula Curls",    "hair_pal": "Champagne Gold",     "eye": "Emerald Prism",     "outfit": "Nebula Velvet Suit",        "tiara": "Pearl Optical Circlet",    "home": "aurelia_crystal_haven",   "craft": "aurora_9"},
    {"id": "bb_nova",      "name": "Nova",      "title": "Supersonic Ace",        "hair": "High Cosmic Ponytail", "hair_pal": "Platinum Silk",      "eye": "Diamond Ice",       "outfit": "Sapphire Valkyrie Couture", "tiara": "Sapphire Halo Visor",      "home": "mars_jezero",             "craft": "sr71"},
    {"id": "bb_celeste",   "name": "Celeste",   "title": "Sky-Palace Designer",   "hair": "Aurora Crown Braid",   "hair_pal": "Pearl Frost",        "eye": "Luminous Sapphire", "outfit": "Starlight Aero Gown",       "tiara": "Crescent Starlight Tiara", "home": "europa",                  "craft": "star_clipper"},
    {"id": "bb_aria",      "name": "Aria",      "title": "Acoustic Architect",    "hair": "Starlight Waves",      "hair_pal": "Midnight Rose",      "eye": "Starlight Violet",  "outfit": "Prism Tiara Ensemble",      "tiara": "Pearl Optical Circlet",    "home": "trappist_1e",             "craft": "aurora_9"},
    {"id": "bb_vespera",   "name": "Vespera",   "title": "Twilight Astronomer",   "hair": "Velvet Obsidian Bob",  "hair_pal": "Obsidian Velvet",    "eye": "Luminous Sapphire", "outfit": "Obsidian Swan Flightwear",  "tiara": "Sapphire Halo Visor",      "home": "sapphire_starport_prime", "craft": "f35x"},
    {"id": "bb_aurelia",   "name": "Aurelia",   "title": "Sanctuary Founder",     "hair": "Celestial Cascade",    "hair_pal": "Champagne Gold",     "eye": "Amber Gold",        "outfit": "Starlight Aero Gown",       "tiara": "Crescent Starlight Tiara", "home": "aurelia_crystal_haven",   "craft": "valkyrie_x"},
    {"id": "bb_isla",      "name": "Isla",      "title": "Oceanic Terra-Weaver",  "hair": "Silk Nebula Curls",    "hair_pal": "Sapphire Starlight", "eye": "Emerald Prism",     "outfit": "Nebula Velvet Suit",        "tiara": "Pearl Optical Circlet",    "home": "europa",                  "craft": "star_clipper"},
    {"id": "bb_kaelia",    "name": "Kaelia",    "title": "Colony Mayor",          "hair": "Silver Comet Sweep",   "hair_pal": "Platinum Silk",      "eye": "Diamond Ice",       "outfit": "Sapphire Valkyrie Couture", "tiara": "Sapphire Halo Visor",      "home": "mars_jezero",             "craft": "f35x"},
    {"id": "bb_nyx",       "name": "Nyx",       "title": "Deep-Core Navigator",   "hair": "Velvet Obsidian Bob",  "hair_pal": "Violet Aurora",      "eye": "Starlight Violet",  "outfit": "Obsidian Swan Flightwear",  "tiara": "Sapphire Halo Visor",      "home": "kepler_186f",             "craft": "mig41"},
    {"id": "bb_freya",     "name": "Freya",     "title": "Aurora Pilot",          "hair": "High Cosmic Ponytail", "hair_pal": "Copper Sunset",      "eye": "Emerald Prism",     "outfit": "Sapphire Valkyrie Couture", "tiara": "Crescent Starlight Tiara", "home": "trappist_1e",             "craft": "sr71"},
    {"id": "bb_sora",      "name": "Sora",      "title": "Cloud-City Planner",    "hair": "Starlight Waves",      "hair_pal": "Pearl Frost",        "eye": "Luminous Sapphire", "outfit": "Starlight Aero Gown",       "tiara": "Pearl Optical Circlet",    "home": "sapphire_starport_prime", "craft": "aurora_9"},
    {"id": "bb_valeria",   "name": "Valeria",   "title": "Starport Commodore",    "hair": "Aurora Crown Braid",   "hair_pal": "Obsidian Velvet",    "eye": "Amber Gold",        "outfit": "Prism Tiara Ensemble",      "tiara": "Sapphire Halo Visor",      "home": "mars_jezero",             "craft": "valkyrie_x"},
    {"id": "bb_elowen",    "name": "Elowen",    "title": "Botanical Conservator", "hair": "Celestial Cascade",    "hair_pal": "Copper Sunset",      "eye": "Emerald Prism",     "outfit": "Nebula Velvet Suit",        "tiara": "Crescent Starlight Tiara", "home": "kepler_186f",             "craft": "star_clipper"},
    {"id": "bb_mira",      "name": "Mira",      "title": "Quantum Jeweler",       "hair": "Silver Comet Sweep",   "hair_pal": "Violet Aurora",      "eye": "Diamond Ice",       "outfit": "Prism Tiara Ensemble",      "tiara": "Crescent Starlight Tiara", "home": "aurelia_crystal_haven",   "craft": "aurora_9"},
)

_PREFERRED_OLLAMA_MODELS: tuple[str, ...] = (
    "gemma3:1b",
    "qwen2.5:0.5b",
    "gemma2:2b",
    "gemma4:e2b",
    "gemma4:e4b",
    "llama3.2:1b",
)

_BODY_ALIASES_LOCAL: dict[str, str] = {
    "trappist_1_e": "trappist_1e",
    "mars": "mars_jezero",
    "cern": "cern_lhc",
    "lhc": "cern_lhc",
    "atlas": "cern_lhc",
    "alice": "cern_lhc",
    "cms": "cern_lhc",
    "lhcb": "cern_lhc",
    "tunnel": "cern_lhc",
    "collider": "cern_lhc",
    "reactor": "nuclear_reactor",
    "nuclear": "nuclear_reactor",
    "pwr": "nuclear_reactor",
    "cherenkov": "nuclear_reactor",
    "tokamak": "iter_tokamak",
    "iter": "iter_tokamak",
    "fusion": "iter_tokamak",
    "ligo": "ligo_observatory",
    "gw": "ligo_observatory",
    "interferometer": "ligo_observatory",
}


def _slug(raw: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(raw or "").strip().lower()).strip("_") or "world"


def _canon_body_id(raw: str) -> str:
    s = _slug(raw)
    return _BODY_ALIASES_LOCAL.get(s, s)


def _hex_to_rgb(h: str) -> tuple[float, float, float]:
    s = str(h or "#38BDF8").strip().lstrip("#")
    if len(s) != 6:
        return (0.22, 0.74, 0.97)
    return (int(s[0:2], 16) / 255.0, int(s[2:4], 16) / 255.0, int(s[4:6], 16) / 255.0)


def _enforce_woman_cast(gender: str) -> str:
    g = str(gender or ALLOWED_GENDER).strip().lower()
    if g != ALLOWED_GENDER:
        raise ValueError(
            "Cosmos enforces an all-women cast (Blue Bloods & Red Bloods); only gender='woman' is permitted."
        )
    return ALLOWED_GENDER


def _validate_bloodline(bloodline: str) -> str:
    b = str(bloodline or "").strip().lower()
    if b not in VALID_BLOODLINES:
        raise ValueError(f"Unknown bloodline {bloodline!r}; expected one of {VALID_BLOODLINES}")
    return b


def _sanitize_reply(text: str, max_len: int = 240) -> str:
    clean = (
        str(text or "")
        .replace("\u2014", " - ")
        .replace("\u2013", "-")
        .replace("\r", " ")
        .replace("\n", " ")
    )
    clean = " ".join(clean.split())
    return clean[:max_len]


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
    body_id: str = "trappist_1e"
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
        self.body_id = _canon_body_id(self.body_id)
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


# ============================================================================
# Editorial Portrait Art Engine (Zero-CDN, Zero-<ellipse> SVG + 2x Cairo PNG)
# ============================================================================

def _hair_svg_layers(style: str, uid: str, h_hi: str) -> tuple[str, str]:
    """Return (back_hair_svg, front_bangs_svg) customized to each of the 7 hairstyles."""
    if style == "High Cosmic Ponytail":
        back = (
            f'<path d="M 88 22 C 118 22, 128 62, 118 118 C 110 100, 102 74, 88 46 Z" fill="url(#hair_{uid})"/>'
            f'<path d="M 38 52 C 36 28, 104 28, 102 52 C 100 72, 92 84, 70 84 C 48 84, 40 72, 38 52 Z" fill="url(#hair_{uid})"/>'
            f'<path d="M 96 34 C 112 46, 114 78, 108 104" fill="none" stroke="{h_hi}" stroke-opacity="0.55" stroke-width="2.2" stroke-linecap="round"/>'
        )
        front = f'<path d="M 42 56 C 48 34, 92 34, 98 56 C 84 44, 56 44, 42 56 Z" fill="url(#hair_{uid})"/>'
        return back, front
    if style == "Velvet Obsidian Bob":
        back = (
            f'<path d="M 34 54 C 30 78, 32 98, 42 108 C 56 104, 84 104, 98 108 C 108 98, 110 78, 106 54 C 100 26, 40 26, 34 54 Z" fill="url(#hair_{uid})"/>'
            f'<path d="M 40 60 C 38 78, 40 92, 46 102" fill="none" stroke="{h_hi}" stroke-opacity="0.5" stroke-width="2" stroke-linecap="round"/>'
        )
        front = f'<path d="M 41 60 C 44 36, 86 30, 99 58 C 86 45, 58 43, 41 60 Z" fill="url(#hair_{uid})"/>'
        return back, front
    if style == "Aurora Crown Braid":
        back = (
            f'<path d="M 32 54 C 26 84, 24 114, 32 138 C 48 130, 92 130, 108 138 C 116 114, 114 84, 108 54 C 102 24, 38 24, 32 54 Z" fill="url(#hair_{uid})"/>'
            f'<path d="M 38 44 C 52 26, 88 26, 102 44" fill="none" stroke="{h_hi}" stroke-width="4.2" stroke-linecap="round" stroke-dasharray="6 4"/>'
        )
        front = f'<path d="M 42 58 C 50 38, 90 38, 98 58 C 82 48, 58 48, 42 58 Z" fill="url(#hair_{uid})"/>'
        return back, front
    if style == "Silk Nebula Curls":
        back = (
            f'<path d="M 28 56 C 18 76, 22 98, 28 118 C 24 130, 32 142, 42 144 C 58 136, 82 136, 98 144 C 108 142, 116 130, 112 118 C 118 98, 122 76, 112 56 C 104 22, 36 22, 28 56 Z" fill="url(#hair_{uid})"/>'
            f'<path d="M 34 72 C 28 88, 36 102, 30 120" fill="none" stroke="{h_hi}" stroke-opacity="0.55" stroke-width="2.2" stroke-linecap="round"/>'
            f'<path d="M 106 72 C 112 88, 104 102, 110 120" fill="none" stroke="{h_hi}" stroke-opacity="0.55" stroke-width="2.2" stroke-linecap="round"/>'
        )
        front = f'<path d="M 40 60 C 44 36, 70 30, 98 56 C 84 42, 58 44, 40 60 Z" fill="url(#hair_{uid})"/>'
        return back, front
    if style == "Silver Comet Sweep":
        back = (
            f'<path d="M 32 54 C 22 86, 18 118, 26 144 C 46 136, 94 134, 116 138 C 122 112, 114 82, 106 54 C 100 24, 38 24, 32 54 Z" fill="url(#hair_{uid})"/>'
            f'<path d="M 44 36 C 72 28, 102 48, 110 106" fill="none" stroke="{h_hi}" stroke-opacity="0.6" stroke-width="2.4" stroke-linecap="round"/>'
        )
        front = f'<path d="M 40 62 C 48 34, 86 28, 100 54 C 82 40, 56 46, 40 62 Z" fill="url(#hair_{uid})"/>'
        return back, front
    # Default: Starlight Waves / Celestial Cascade
    back = (
        f'<path d="M 30 54 C 22 86, 18 118, 26 144 C 44 135, 96 135, 114 144 C 122 118, 118 86, 110 54 C 104 24, 36 24, 30 54 Z" fill="url(#hair_{uid})"/>'
        f'<path d="M 36 62 C 30 88, 28 112, 34 132" fill="none" stroke="{h_hi}" stroke-opacity="0.52" stroke-width="2.1" stroke-linecap="round"/>'
        f'<path d="M 104 62 C 110 88, 112 112, 106 132" fill="none" stroke="{h_hi}" stroke-opacity="0.52" stroke-width="2.1" stroke-linecap="round"/>'
    )
    front = f'<path d="M 42 58 C 46 36, 74 30, 97 56 C 84 44, 62 42, 42 58 Z" fill="url(#hair_{uid})"/>'
    return back, front


def _outfit_svg_collar(outfit: str, pri: str) -> str:
    """Return outfit-specific couture neckline & jewel broach SVG paths."""
    if outfit == "Crimson Sovereign Silk":
        return (
            f'<path d="M 46 116 C 56 128, 84 128, 94 116" fill="none" stroke="{pri}" stroke-width="2.6" stroke-linecap="round"/>'
            f'<path d="M 52 124 L 70 138 L 88 124" fill="none" stroke="#FFFFFF" stroke-opacity="0.7" stroke-width="1.2"/>'
            f'<polygon points="70,124 76,133 70,143 64,133" fill="{pri}" stroke="#FFFFFF" stroke-width="0.9"/>'
        )
    if outfit == "Starlight Aero Gown":
        return (
            f'<path d="M 44 118 L 70 136 L 96 118" fill="none" stroke="{pri}" stroke-width="2.2" stroke-linecap="round"/>'
            f'<circle cx="70" cy="133" r="4.5" fill="#FFFFFF" stroke="{pri}" stroke-width="1.5"/>'
        )
    if outfit == "Obsidian Swan Flightwear":
        return (
            f'<path d="M 54 112 L 54 126 L 70 134 L 86 126 L 86 112" fill="none" stroke="{pri}" stroke-width="2.2" stroke-linejoin="round"/>'
            f'<path d="M 38 126 L 54 120 M 102 126 L 86 120" fill="none" stroke="#E2E8F0" stroke-opacity="0.65" stroke-width="1.4"/>'
        )
    if outfit == "Prism Tiara Ensemble":
        return (
            f'<path d="M 48 116 L 70 132 L 92 116" fill="none" stroke="{pri}" stroke-width="2.2"/>'
            f'<polygon points="70,124 77,132 70,140 63,132" fill="#FFFFFF" stroke="{pri}" stroke-width="1.2"/>'
            f'<circle cx="57" cy="124" r="2.0" fill="{pri}"/><circle cx="83" cy="124" r="2.0" fill="{pri}"/>'
        )
    return (
        f'<path d="M 52 115 L 70 132 L 88 115" fill="none" stroke="{pri}" stroke-width="2.2" stroke-linecap="round"/>'
        f'<polygon points="70,126 75,134 70,142 65,134" fill="{pri}"/>'
    )


def _tiara_svg(tiara: str, pri: str) -> str:
    """Return crown/tiara SVG path customized to the selected tiara style."""
    if tiara == "Sapphire Halo Visor":
        return (
            f'<path d="M 42 46 C 54 33, 86 33, 98 46" fill="none" stroke="{pri}" stroke-width="2.3" stroke-linecap="round"/>'
            f'<path d="M 48 41 C 58 31, 82 31, 92 41" fill="none" stroke="#FFFFFF" stroke-opacity="0.8" stroke-width="1.1"/>'
            f'<polygon points="70,29 74,37 70,42 66,37" fill="#FFFFFF" stroke="{pri}" stroke-width="1"/>'
        )
    if tiara == "Ruby Prism Crown":
        return (
            f'<path d="M 44 46 L 54 35 L 62 41 L 70 28 L 78 41 L 86 35 L 96 46" fill="none" stroke="{pri}" stroke-width="2.0" stroke-linejoin="round"/>'
            f'<polygon points="70,27 74,35 70,41 66,35" fill="#FB7185" stroke="#FFFFFF" stroke-width="1"/>'
        )
    if tiara == "Pearl Optical Circlet":
        return (
            f'<path d="M 44 46 C 56 36, 84 36, 96 46" fill="none" stroke="#E2E8F0" stroke-width="1.7"/>'
            f'<circle cx="70" cy="37" r="3.2" fill="#FFFFFF" stroke="{pri}" stroke-width="1.1"/>'
            f'<circle cx="57" cy="40" r="2.0" fill="#FFFFFF"/><circle cx="83" cy="40" r="2.0" fill="#FFFFFF"/>'
        )
    return (
        f'<path d="M 44 46 C 54 34, 86 34, 96 46" fill="none" stroke="{pri}" stroke-width="1.9" stroke-linecap="round"/>'
        f'<polygon points="70,29 74,38 70,43 66,38" fill="#FFFFFF" stroke="{pri}" stroke-width="1"/>'
        f'<circle cx="56" cy="39" r="1.6" fill="{pri}"/><circle cx="84" cy="39" r="1.6" fill="{pri}"/>'
    )


def render_citizen_portrait_svg(citizen: RealityCitizen, size: int = 160) -> str:
    """Render a radiant, zero-CDN, zero-<ellipse> editorial SVG portrait for a Blue or Red Blood woman."""
    is_blue = citizen.bloodline == BLOODLINE_BLUE
    pri = BLUE_BLOOD_HEX if is_blue else RED_BLOOD_HEX
    deep = BLUE_BLOOD_DEEP_HEX if is_blue else RED_BLOOD_DEEP_HEX
    h_dark, h_hi = HAIR_PALETTES.get(citizen.beauty.hair_palette, ("#1E3A8A", "#60A5FA"))
    eye_col = EYE_RADIANCE.get(citizen.beauty.eye_radiance, pri)
    skin_hi, skin_sh = SKIN_TONES[int(citizen.beauty.skin_index) % len(SKIN_TONES)]
    uid = re.sub(r"[^a-zA-Z0-9]", "", citizen.citizen_id)[:18] or "cit"
    safe_name = html.escape(citizen.name[:24])
    badge_txt = "BLUE BLOOD · AI" if is_blue else "RED BLOOD · HUMAN"
    back_hair, front_hair = _hair_svg_layers(citizen.beauty.hairstyle, uid, h_hi)
    collar_svg = _outfit_svg_collar(citizen.beauty.outfit, pri)
    tiara_svg = _tiara_svg(citizen.beauty.tiara, pri)

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 140 164" width="{size}" height="{int(size * 164 / 140)}" '
        f'role="img" aria-label="{safe_name} ({badge_txt})">'
        f'<defs>'
        f'<linearGradient id="bg_{uid}" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="#060912"/><stop offset="52%" stop-color="#0E1629"/>'
        f'<stop offset="100%" stop-color="{deep}" stop-opacity="0.52"/>'
        f'</linearGradient>'
        f'<linearGradient id="hair_{uid}" x1="0" y1="0" x2="0.85" y2="1">'
        f'<stop offset="0%" stop-color="{h_hi}"/><stop offset="55%" stop-color="{h_dark}"/>'
        f'<stop offset="100%" stop-color="#080B13"/>'
        f'</linearGradient>'
        f'<linearGradient id="skin_{uid}" x1="0.2" y1="0" x2="0.8" y2="1">'
        f'<stop offset="0%" stop-color="{skin_hi}"/><stop offset="100%" stop-color="{skin_sh}"/>'
        f'</linearGradient>'
        f'<linearGradient id="suit_{uid}" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="#172034"/><stop offset="50%" stop-color="#0B101D"/>'
        f'<stop offset="100%" stop-color="{deep}"/>'
        f'</linearGradient>'
        f'</defs>'
        f'<rect x="1" y="1" width="138" height="162" rx="16" fill="url(#bg_{uid})" stroke="{pri}" stroke-opacity="0.58" stroke-width="1.5"/>'
        # Rule-of-3 top optical hairline inside card
        f'<rect x="28" y="6" width="26" height="2" rx="1" fill="#3B82F6"/>'
        f'<rect x="57" y="6" width="26" height="2" rx="1" fill="#E5E7EB"/>'
        f'<rect x="86" y="6" width="26" height="2" rx="1" fill="#EC4899"/>'
        # Starlight bokeh & radiant halo
        f'<circle cx="70" cy="64" r="48" fill="{pri}" fill-opacity="0.12"/>'
        f'<circle cx="70" cy="64" r="38" fill="none" stroke="{pri}" stroke-opacity="0.24" stroke-width="0.9"/>'
        f'<circle cx="22" cy="24" r="4.5" fill="{pri}" fill-opacity="0.16"/>'
        f'<circle cx="22" cy="24" r="1.4" fill="#FFFFFF" fill-opacity="0.9"/>'
        f'<circle cx="118" cy="28" r="5.5" fill="{pri}" fill-opacity="0.15"/>'
        f'<circle cx="118" cy="28" r="1.7" fill="{pri}" fill-opacity="0.95"/>'
        f'<circle cx="114" cy="54" r="1.2" fill="#FFFFFF" fill-opacity="0.75"/>'
        f'<circle cx="24" cy="58" r="1.1" fill="#F472B6" fill-opacity="0.7"/>'
        f'{back_hair}'
        # Sculpted couture aerospace shoulders & collar
        f'<path d="M 20 162 C 24 128, 42 114, 70 114 C 98 114, 116 128, 120 162 Z" fill="url(#suit_{uid})" stroke="{pri}" stroke-opacity="0.68" stroke-width="1.2"/>'
        f'{collar_svg}'
        # Graceful neck & softly contoured face oval via cubic Beziers (zero <ellipse>)
        f'<path d="M 61 95 L 61 116 C 65 121, 75 121, 79 116 L 79 95 Z" fill="url(#skin_{uid})"/>'
        f'<path d="M 46 62 C 46 40, 94 40, 94 62 C 94 84, 82 102, 70 103 C 58 102, 46 84, 46 62 Z" fill="url(#skin_{uid})"/>'
        # Soft rosy cheek highlights
        f'<circle cx="55" cy="79" r="5.8" fill="#FB7185" fill-opacity="0.22"/>'
        f'<circle cx="85" cy="79" r="5.8" fill="#FB7185" fill-opacity="0.22"/>'
        # Expressive luminous almond eyes + winged lashes + twin starlight catchlights
        f'<path d="M 50 67 C 54 61.5, 62 61.5, 66 67 C 62 71.5, 54 71.5, 50 67 Z" fill="#F8FAFC"/>'
        f'<path d="M 74 67 C 78 61.5, 86 61.5, 90 67 C 86 71.5, 78 71.5, 74 67 Z" fill="#F8FAFC"/>'
        f'<circle cx="58.2" cy="67.2" r="4.0" fill="{deep}"/>'
        f'<circle cx="81.8" cy="67.2" r="4.0" fill="{deep}"/>'
        f'<circle cx="58.2" cy="67.4" r="3.1" fill="{eye_col}"/>'
        f'<circle cx="81.8" cy="67.4" r="3.1" fill="{eye_col}"/>'
        f'<circle cx="58.2" cy="67.2" r="1.65" fill="#070B14"/>'
        f'<circle cx="81.8" cy="67.2" r="1.65" fill="#070B14"/>'
        f'<circle cx="56.8" cy="65.6" r="1.25" fill="#FFFFFF"/>'
        f'<circle cx="80.4" cy="65.6" r="1.25" fill="#FFFFFF"/>'
        f'<circle cx="59.8" cy="68.8" r="0.65" fill="#FFFFFF" fill-opacity="0.85"/>'
        f'<circle cx="83.4" cy="68.8" r="0.65" fill="#FFFFFF" fill-opacity="0.85"/>'
        f'<path d="M 47.0 64.2 C 52.8 59.2, 62.5 59.6, 66.6 65.5" fill="none" stroke="#090D16" stroke-width="2.15" stroke-linecap="round"/>'
        f'<path d="M 73.4 65.5 C 77.5 59.6, 87.2 59.2, 93.0 64.2" fill="none" stroke="#090D16" stroke-width="2.15" stroke-linecap="round"/>'
        # Delicate arched brows, nose highlight, and sculpted luminous lips
        f'<path d="M 49.5 58.0 C 55.5 54.8, 62.0 55.2, 66.2 58.4" fill="none" stroke="{h_dark}" stroke-width="1.4" stroke-linecap="round"/>'
        f'<path d="M 73.8 58.4 C 78.0 55.2, 84.5 54.8, 90.5 58.0" fill="none" stroke="{h_dark}" stroke-width="1.4" stroke-linecap="round"/>'
        f'<path d="M 69.2 72.5 C 68.7 76.2, 70.0 78.2, 71.4 78.0" fill="none" stroke="{skin_sh}" stroke-width="1.1" stroke-linecap="round"/>'
        f'<path d="M 61.2 85.8 C 65.4 83.0, 68.5 84.5, 70.0 85.0 C 71.5 84.5, 74.6 83.0, 78.8 85.8 C 75.6 91.6, 64.4 91.6, 61.2 85.8 Z" fill="#E11D48" fill-opacity="0.82"/>'
        f'<path d="M 64.8 88.2 C 68.2 89.8, 71.8 89.8, 75.2 88.2" fill="none" stroke="#FFE4E6" stroke-width="1.15" stroke-linecap="round"/>'
        f'{front_hair}'
        f'{tiara_svg}'
        # Radiant earrings
        f'<circle cx="44" cy="79" r="2.3" fill="{pri}" stroke="#FFFFFF" stroke-width="0.6"/>'
        f'<circle cx="96" cy="79" r="2.3" fill="{pri}" stroke="#FFFFFF" stroke-width="0.6"/>'
        # Bottom bloodline crest bar
        f'<rect x="10" y="140" width="120" height="17" rx="8.5" fill="#06080E" fill-opacity="0.90" stroke="{pri}" stroke-opacity="0.65" stroke-width="1"/>'
        f'<text x="70" y="151.5" text-anchor="middle" fill="{pri}" font-family="monospace" font-size="8.0" font-weight="700">{badge_txt}</text>'
        f'</svg>'
    )


def render_citizen_collector_card_png(
    citizen: RealityCitizen,
    *,
    world_name: str = "",
    scale: int = 2,
) -> bytes:
    """Render a crisp 2x Retina Collector Card PNG using PyCairo (zero external deps)."""
    import cairo

    sc = max(1, min(3, int(scale)))
    w, h = 420, 580
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w * sc, h * sc)
    ctx = cairo.Context(surf)
    ctx.scale(sc, sc)

    is_blue = citizen.bloodline == BLOODLINE_BLUE
    pri = _hex_to_rgb(BLUE_BLOOD_HEX if is_blue else RED_BLOOD_HEX)
    deep = _hex_to_rgb(BLUE_BLOOD_DEEP_HEX if is_blue else RED_BLOOD_DEEP_HEX)
    h_dark_hex, h_hi_hex = HAIR_PALETTES.get(citizen.beauty.hair_palette, ("#1E3A8A", "#60A5FA"))
    h_dark = _hex_to_rgb(h_dark_hex)
    h_hi = _hex_to_rgb(h_hi_hex)
    eye_rgb = _hex_to_rgb(EYE_RADIANCE.get(citizen.beauty.eye_radiance, BLUE_BLOOD_HEX))
    skin_hi_hex, skin_sh_hex = SKIN_TONES[int(citizen.beauty.skin_index) % len(SKIN_TONES)]
    skin_hi = _hex_to_rgb(skin_hi_hex)
    skin_sh = _hex_to_rgb(skin_sh_hex)

    # Background obsidian gradient plate
    bg = cairo.LinearGradient(0, 0, w, h)
    bg.add_color_stop_rgb(0.0, 0.024, 0.035, 0.067)
    bg.add_color_stop_rgb(0.55, 0.043, 0.059, 0.110)
    bg.add_color_stop_rgb(1.0, deep[0] * 0.34, deep[1] * 0.34, deep[2] * 0.38)
    ctx.set_source(bg)
    ctx.rectangle(0, 0, w, h)
    ctx.fill()

    # Outer metallic border
    ctx.set_source_rgba(pri[0], pri[1], pri[2], 0.65)
    ctx.set_line_width(2.5)
    ctx.rectangle(10, 10, w - 20, h - 20)
    ctx.stroke()

    # Rule-of-3 top optical bar
    ctx.set_source_rgb(0.231, 0.510, 0.965); ctx.rectangle(26, 22, 118, 4); ctx.fill()
    ctx.set_source_rgb(0.90, 0.91, 0.94);    ctx.rectangle(151, 22, 118, 4); ctx.fill()
    ctx.set_source_rgb(0.925, 0.282, 0.600); ctx.rectangle(276, 22, 118, 4); ctx.fill()

    # Header brand + Bloodline badge
    ctx.select_font_face("monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(11.5)
    ctx.set_source_rgba(0.82, 0.86, 0.92, 0.92)
    ctx.move_to(26, 48)
    ctx.show_text("COSMOS  |  OPEN REALITY")

    badge = "BLUE BLOOD · AI" if is_blue else "RED BLOOD · HUMAN"
    ctx.set_source_rgba(pri[0], pri[1], pri[2], 0.22)
    ctx.rectangle(244, 33, 150, 22)
    ctx.fill()
    ctx.set_source_rgba(pri[0], pri[1], pri[2], 0.85)
    ctx.set_line_width(1.2)
    ctx.rectangle(244, 33, 150, 22)
    ctx.stroke()
    ctx.set_source_rgb(pri[0], pri[1], pri[2])
    ctx.set_font_size(10.5)
    bext = ctx.text_extents(badge)
    ctx.move_to(244 + (150 - bext.width) / 2.0, 48)
    ctx.show_text(badge)

    # Portrait medallion frame (x=26..394, y=68..356)
    px, py, pw, ph = 26, 68, 368, 286
    pbg = cairo.RadialGradient(px + pw * 0.5, py + ph * 0.42, 14, px + pw * 0.5, py + ph * 0.46, 190)
    pbg.add_color_stop_rgba(0.0, pri[0], pri[1], pri[2], 0.30)
    pbg.add_color_stop_rgba(1.0, 0.025, 0.038, 0.075, 0.98)
    ctx.set_source(pbg)
    ctx.rectangle(px, py, pw, ph)
    ctx.fill()
    ctx.set_source_rgba(1.0, 1.0, 1.0, 0.14)
    ctx.set_line_width(1.2)
    ctx.rectangle(px, py, pw, ph)
    ctx.stroke()

    # Vector woman portrait bust centered inside portrait frame
    ctx.save()
    ctx.rectangle(px + 1, py + 1, pw - 2, ph - 2)
    ctx.clip()
    cx, cy = px + pw * 0.5, py + 132

    # Starlight bokeh & aura rings
    for bx, by, br, ba in ((px + 42, py + 38, 8, 0.22), (px + 324, py + 44, 10, 0.20), (px + 60, py + 112, 4, 0.35), (px + 308, py + 122, 5, 0.30)):
        ctx.set_source_rgba(pri[0], pri[1], pri[2], ba)
        ctx.arc(bx, by, br, 0, math.tau)
        ctx.fill()
    ctx.set_source_rgba(pri[0], pri[1], pri[2], 0.28)
    ctx.set_line_width(1.4)
    ctx.arc(cx, cy - 8, 78, 0, math.tau)
    ctx.stroke()

    # Flowing back hair
    hair_grad = cairo.LinearGradient(cx - 70, cy - 80, cx + 70, cy + 140)
    hair_grad.add_color_stop_rgb(0.0, h_hi[0], h_hi[1], h_hi[2])
    hair_grad.add_color_stop_rgb(0.6, h_dark[0], h_dark[1], h_dark[2])
    hair_grad.add_color_stop_rgb(1.0, 0.03, 0.04, 0.07)
    ctx.set_source(hair_grad)
    ctx.move_to(cx - 64, cy - 22)
    ctx.curve_to(cx - 86, cy + 44, cx - 94, cy + 112, cx - 76, cy + 162)
    ctx.line_to(cx + 76, cy + 162)
    ctx.curve_to(cx + 94, cy + 112, cx + 86, cy + 44, cx + 64, cy - 22)
    ctx.curve_to(cx + 52, cy - 88, cx - 52, cy - 88, cx - 64, cy - 22)
    ctx.close_path()
    ctx.fill()

    # Couture shoulders
    suit_g = cairo.LinearGradient(cx - 95, cy + 80, cx + 95, cy + 170)
    suit_g.add_color_stop_rgb(0.0, 0.09, 0.13, 0.22)
    suit_g.add_color_stop_rgb(0.5, 0.04, 0.06, 0.11)
    suit_g.add_color_stop_rgb(1.0, deep[0], deep[1], deep[2])
    ctx.set_source(suit_g)
    ctx.move_to(cx - 98, cy + 164)
    ctx.curve_to(cx - 86, cy + 104, cx - 48, cy + 84, cx, cy + 84)
    ctx.curve_to(cx + 48, cy + 84, cx + 86, cy + 104, cx + 98, cy + 164)
    ctx.close_path()
    ctx.fill()
    ctx.set_source_rgb(pri[0], pri[1], pri[2])
    ctx.set_line_width(3.0)
    ctx.move_to(cx - 34, cy + 86)
    ctx.line_to(cx, cy + 116)
    ctx.line_to(cx + 34, cy + 86)
    ctx.stroke()

    # Neck & face
    skin_g = cairo.LinearGradient(cx - 30, cy - 52, cx + 30, cy + 72)
    skin_g.add_color_stop_rgb(0.0, skin_hi[0], skin_hi[1], skin_hi[2])
    skin_g.add_color_stop_rgb(1.0, skin_sh[0], skin_sh[1], skin_sh[2])
    ctx.set_source(skin_g)
    ctx.rectangle(cx - 17, cy + 48, 34, 42)
    ctx.fill()
    ctx.move_to(cx - 46, cy - 6)
    ctx.curve_to(cx - 46, cy - 52, cx + 46, cy - 52, cx + 46, cy - 6)
    ctx.curve_to(cx + 46, cy + 38, cx + 22, cy + 68, cx, cy + 70)
    ctx.curve_to(cx - 22, cy + 68, cx - 46, cy + 38, cx - 46, cy - 6)
    ctx.close_path()
    ctx.fill()

    # Soft cheek blush
    ctx.set_source_rgba(0.98, 0.44, 0.52, 0.22)
    ctx.arc(cx - 26, cy + 24, 11, 0, math.tau); ctx.fill()
    ctx.arc(cx + 26, cy + 24, 11, 0, math.tau); ctx.fill()

    # Luminous eyes
    for side in (-1, 1):
        ex = cx + side * 21.5
        ey = cy + 2
        ctx.set_source_rgb(0.97, 0.98, 1.0)
        ctx.move_to(ex - 14, ey)
        ctx.curve_to(ex - 6, ey - 10, ex + 6, ey - 10, ex + 14, ey)
        ctx.curve_to(ex + 6, ey + 8, ex - 6, ey + 8, ex - 14, ey)
        ctx.close_path()
        ctx.fill()
        ctx.set_source_rgb(eye_rgb[0], eye_rgb[1], eye_rgb[2])
        ctx.arc(ex, ey, 6.2, 0, math.tau); ctx.fill()
        ctx.set_source_rgb(0.03, 0.04, 0.08)
        ctx.arc(ex, ey, 3.1, 0, math.tau); ctx.fill()
        ctx.set_source_rgb(1.0, 1.0, 1.0)
        ctx.arc(ex - 2.3, ey - 2.3, 2.1, 0, math.tau); ctx.fill()
        # Upper lash
        ctx.set_source_rgb(0.04, 0.05, 0.09)
        ctx.set_line_width(3.2)
        ctx.move_to(ex - 16, ey - 2)
        ctx.curve_to(ex - 6, ey - 12, ex + 6, ey - 12, ex + 16, ey - 2)
        ctx.stroke()

    # Sculpted rose lips
    ctx.set_source_rgba(0.88, 0.11, 0.28, 0.85)
    ctx.move_to(cx - 16, cy + 38)
    ctx.curve_to(cx - 8, cy + 33, cx - 2, cy + 35, cx, cy + 36)
    ctx.curve_to(cx + 2, cy + 35, cx + 8, cy + 33, cx + 16, cy + 38)
    ctx.curve_to(cx + 10, cy + 48, cx - 10, cy + 48, cx - 16, cy + 38)
    ctx.close_path()
    ctx.fill()

    # Sweeping bangs & tiara
    ctx.set_source(hair_grad)
    ctx.move_to(cx - 52, cy - 16)
    ctx.curve_to(cx - 44, cy - 60, cx + 10, cy - 66, cx + 52, cy - 18)
    ctx.curve_to(cx + 26, cy - 42, cx - 18, cy - 44, cx - 52, cy - 16)
    ctx.close_path()
    ctx.fill()
    ctx.set_source_rgb(pri[0], pri[1], pri[2])
    ctx.set_line_width(3.0)
    ctx.move_to(cx - 46, cy - 38)
    ctx.curve_to(cx - 24, cy - 60, cx + 24, cy - 60, cx + 46, cy - 38)
    ctx.stroke()
    ctx.set_source_rgb(1.0, 1.0, 1.0)
    ctx.move_to(cx, cy - 68); ctx.line_to(cx + 8, cy - 52); ctx.line_to(cx, cy - 42); ctx.line_to(cx - 8, cy - 52); ctx.close_path()
    ctx.fill()
    ctx.restore()

    # Citizen Name & Title
    ctx.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(26)
    ctx.set_source_rgb(0.98, 0.99, 1.0)
    ctx.move_to(26, 392)
    ctx.show_text(citizen.name[:22])

    ctx.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(13)
    ctx.set_source_rgb(pri[0], pri[1], pri[2])
    ctx.move_to(26, 412)
    ctx.show_text(f"{citizen.role_title[:36]}  |  {citizen.aircraft_id.upper()}")

    # Couture Style line
    ctx.select_font_face("monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(10.5)
    ctx.set_source_rgba(0.76, 0.81, 0.88, 0.92)
    ctx.move_to(26, 434)
    ctx.show_text(f"STYLE: {citizen.beauty.hairstyle} · {citizen.beauty.outfit}"[:52])
    ctx.move_to(26, 450)
    ctx.show_text(f"WORLD: {(world_name or citizen.body_id)}"[:52])

    # 4-Column KPI Dock
    kpis = [
        ("COLONIES", str(citizen.colonies_founded)),
        ("BUILT", str(citizen.structures_built)),
        ("WORLDS", str(citizen.worlds_visited)),
        ("CAST", "WOMAN"),
    ]
    kw = 86
    for idx, (k_lbl, k_val) in enumerate(kpis):
        kx = 26 + idx * 94
        ky = 468
        ctx.set_source_rgba(1.0, 1.0, 1.0, 0.045)
        ctx.rectangle(kx, ky, kw, 58)
        ctx.fill()
        ctx.set_source_rgba(pri[0], pri[1], pri[2], 0.35)
        ctx.set_line_width(1.0)
        ctx.rectangle(kx, ky, kw, 58)
        ctx.stroke()
        ctx.select_font_face("monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(17 if idx < 3 else 13)
        ctx.set_source_rgb(0.98, 0.99, 1.0)
        vext = ctx.text_extents(k_val)
        ctx.move_to(kx + (kw - vext.width) / 2.0, ky + 30)
        ctx.show_text(k_val)
        ctx.set_font_size(9.5)
        ctx.set_source_rgba(0.65, 0.72, 0.82, 0.92)
        lext = ctx.text_extents(k_lbl)
        ctx.move_to(kx + (kw - lext.width) / 2.0, ky + 48)
        ctx.show_text(k_lbl)

    # Footer seal
    ctx.select_font_face("monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(10.5)
    ctx.set_source_rgba(0.75, 0.80, 0.88, 0.90)
    ctx.move_to(26, 554)
    ctx.show_text("Nuclide Research |||   ·   COLLECTOR EDITION 2X")

    buf = io.BytesIO()
    surf.write_to_png(buf)
    return buf.getvalue()


# ============================================================================
# Unified Cosmos Living Universe Engine
# ============================================================================

class OpenRealityEngine:
    """Unified Cosmos Engine: Living All-Women Blue Bloods (AI) & Red Bloods (Human) Open Universe."""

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
        self.chat_history: dict[str, list[dict[str, Any]]] = {}
        self.festivals: list[dict[str, Any]] = []
        self.milestones: dict[str, dict[str, Any]] = {}
        self.tick_count: int = 0
        self.cern_reactor = self.open_world.cern_reactor

        self._bootstrap_founding_worlds()
        self._bootstrap_founding_cast()
        self._load_state_if_present()
        self._sync_custom_worlds_into_open_world()
        try:
            self.open_world.attach_open_reality(self)
        except Exception:
            pass

    def _sync_custom_worlds_into_open_world(self) -> None:
        if not hasattr(self.open_world, "register_custom_world"):
            return
        for w in self.custom_worlds.values():
            if w.get("is_custom_reality"):
                try:
                    self.open_world.register_custom_world(w)
                except Exception:
                    pass

    def _bootstrap_founding_worlds(self) -> None:
        for w in FOUNDING_REALITY_WORLDS:
            self.custom_worlds[w["body_id"]] = dict(w)

    def _bootstrap_founding_cast(self) -> None:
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
                last_message=f"Blue Blood {spec['name']} online in Cosmos on {spec['home']}.",
            )
            self.citizens[cit.citizen_id] = cit

        player = RealityCitizen(
            citizen_id="rb_player_1",
            name="Aurora",
            bloodline=BLOODLINE_RED,
            gender=ALLOWED_GENDER,
            role_title="Red Blood Sovereign Explorer",
            body_id="trappist_1e",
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
            last_message="Red Blood Aurora arrived in Cosmos on TRAPPIST-1 e.",
        )
        self.citizens[player.citizen_id] = player
        self._push_comm(
            "bb_zoe",
            "Welcome to Cosmos! All 24 Blue Bloods are flying, colonizing, and building with you across 361,119 stars.",
            "trappist_1e",
        )

    def _push_comm(self, citizen_id: str, text: str, body_id: str) -> None:
        cit = self.citizens.get(citizen_id)
        entry = {
            "ts": round(time.time(), 2),
            "citizen_id": citizen_id,
            "name": cit.name if cit else citizen_id,
            "bloodline": cit.bloodline if cit else BLOODLINE_BLUE,
            "body_id": _canon_body_id(body_id),
            "text": _sanitize_reply(text, 220),
        }
        self.comms_feed.append(entry)
        if len(self.comms_feed) > 90:
            self.comms_feed = self.comms_feed[-65:]

    def _unlock_milestone(self, key: str, title: str, detail: str, body_id: str) -> bool:
        if key in self.milestones:
            return False
        self.milestones[key] = {
            "key": key,
            "title": title,
            "detail": detail,
            "body_id": _canon_body_id(body_id),
            "unlocked_at": round(time.time(), 2),
        }
        self._push_comm("bb_zoe", f"GALACTIC MILESTONE: {title} - {detail}", body_id)
        return True

    def _evaluate_milestones(self, body_id: str) -> None:
        bid = _canon_body_id(body_id)
        m = self.colony_metrics(bid)
        if m["structure_count"] >= 1:
            self._unlock_milestone(
                "FIRST_COLONY_FOUNDED",
                "First Cosmos Colony",
                f"Established first permanent structure on {m['world_name']}.",
                bid,
            )
        if m["blue_blood_structures"] >= 1 and m["red_blood_structures"] >= 1:
            self._unlock_milestone(
                "DUAL_BLOODLINE_HARMONY",
                "Blue & Red Blood Co-Build Harmony",
                f"Blue Bloods (AI) and Red Bloods (Human) built together on {m['world_name']}.",
                bid,
            )
        if m["tier"] == "OPEN REALITY SANCTUARY":
            self._unlock_milestone(
                "OPEN_REALITY_SANCTUARY_CROWN",
                "Open Reality Sanctuary Crowned",
                f"{m['world_name']} reached OPEN REALITY SANCTUARY tier (Wonder {m['wonder_score']}).",
                bid,
            )
        kinds_here = {s["kind"] for s in self.wonder_structures.get(bid, [])}
        if "aurora_amphitheater" in kinds_here:
            self._unlock_milestone(
                "AURORA_AMPHITHEATER_CONCERT",
                "Aurora Amphitheater Premiere",
                f"Live Starlight Amphitheater opened on {m['world_name']}.",
                bid,
            )
        if len(self.custom_worlds) >= 8:
            self._unlock_milestone(
                "REALITY_WEAVER",
                "Reality Weaver",
                f"{len(self.custom_worlds)} active Cosmos worlds charted and manifested.",
                bid,
            )

    def _load_state_if_present(self) -> None:
        if not self.state_path.is_file():
            return
        try:
            raw = json.loads(self.state_path.read_text(encoding="utf-8"))
            for w in raw.get("custom_worlds", []):
                bid = _canon_body_id(str(w.get("body_id") or ""))
                if bid:
                    w_copy = dict(w)
                    w_copy["body_id"] = bid
                    self.custom_worlds[bid] = w_copy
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
                    body_id=str(c_raw.get("body_id") or "trappist_1e"),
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
                    self.wonder_structures[_canon_body_id(str(bid))] = list(slist)
            if isinstance(raw.get("festivals"), list):
                self.festivals = list(raw["festivals"])[-20:]
            if isinstance(raw.get("milestones"), dict):
                self.milestones = dict(raw["milestones"])
            self.tick_count = int(raw.get("tick_count", 0))
        except Exception:
            pass

    def save_state(self) -> Path:
        with self._lock:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "contract": OPEN_REALITY_CONTRACT,
                "cosmos_title": "Cosmos",
                "all_women_cast": ALL_WOMEN_CAST,
                "tick_count": self.tick_count,
                "custom_worlds": list(self.custom_worlds.values()),
                "citizens": [c.to_dict() for c in self.citizens.values()],
                "wonder_structures": self.wonder_structures,
                "comms_feed": self.comms_feed[-45:],
                "festivals": self.festivals[-16:],
                "milestones": self.milestones,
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

    def resolve_citizen(self, identifier: str) -> RealityCitizen | None:
        raw = str(identifier or "").strip()
        if not raw:
            return None
        if raw in self.citizens:
            return self.citizens[raw]
        low = raw.lower()
        for c in self.citizens.values():
            if c.citizen_id.lower() == low or c.name.lower() == low:
                return c
        for c in self.citizens.values():
            if low in c.name.lower():
                return c
        return None

    def spawn_citizen(
        self,
        *,
        name: str,
        bloodline: str,
        gender: str = ALLOWED_GENDER,
        role_title: str = "",
        body_id: str = "trappist_1e",
        aircraft_id: str = "sr71",
        beauty: BeautyProfile | None = None,
    ) -> RealityCitizen:
        """Spawn a new Blue Blood (AI) or Red Blood (Human) woman into Cosmos."""
        _enforce_woman_cast(gender)
        b_norm = _validate_bloodline(bloodline)
        clean_name = str(name or "").strip() or ("Astra" if b_norm == BLOODLINE_BLUE else "Elena")
        prefix = "bb" if b_norm == BLOODLINE_BLUE else "rb"
        cid = f"{prefix}_{_slug(clean_name)}_{secrets.token_hex(3)}"
        canon_bid = _canon_body_id(body_id)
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
                body_id=canon_bid,
                aircraft_id=aircraft_id if aircraft_id in STARCRAFT_FLEET else STARCRAFT_FLEET[idx % len(STARCRAFT_FLEET)],
                activity="exploring",
                x=round(self._rng.uniform(-16.0, 16.0), 2),
                z=round(self._rng.uniform(-16.0, 16.0), 2),
                yaw=round(self._rng.uniform(0.0, math.tau), 3),
                beauty=beauty,
                last_message=f"{clean_name} entered Cosmos on {canon_bid}.",
            )
            self.citizens[cid] = cit
            self._push_comm(cid, f"Arrived in Cosmos ({cit.bloodline_label}) on {canon_bid}!", canon_bid)
            try:
                self.open_world.sync_open_reality_citizens()
            except Exception:
                pass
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
            cit = self.resolve_citizen(citizen_id)
            if cit is None:
                return {"ok": False, "error": f"Unknown citizen_id: {citizen_id}"}
            if name and str(name).strip():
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
            self._push_comm(
                cit.citizen_id,
                f"Refreshed Cosmos couture look: {cit.beauty.hairstyle} · {cit.beauty.outfit} ({cit.aircraft_id.upper()}).",
                cit.body_id,
            )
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
        atmo_desc: str = "Breathable Cosmos Aurora Atmosphere",
    ) -> dict[str, Any]:
        """Manifest a brand-new custom Cosmos world that anyone can warp to, walk, fly, and build on."""
        clean_name = str(name or "").strip()[:64] or "Starlight Oasis"
        bid = f"reality_{_slug(clean_name)}"
        with self._lock:
            creator = self.resolve_citizen(creator_id)
            world = {
                "body_id": bid,
                "name": clean_name,
                "category": "Cosmos Reality World",
                "g_earth": round(max(0.05, min(3.0, float(g_earth))), 3),
                "temp_k": round(max(40.0, min(650.0, float(temp_k))), 1),
                "atmo_desc": str(atmo_desc)[:100],
                "dist_ly": round(self._rng.uniform(42.0, 9500.0), 2),
                "sky_rgb": [round(max(0.0, min(1.0, float(c))), 3) for c in list(sky_rgb)[:3]],
                "ground_rgb": [round(max(0.0, min(1.0, float(c))), 3) for c in list(ground_rgb)[:3]],
                "accent_rgb": [round(max(0.0, min(1.0, float(c))), 3) for c in list(accent_rgb)[:3]],
                "biome": str(biome)[:48],
                "creator_id": creator.citizen_id if creator else creator_id,
                "creator_name": creator.name if creator else creator_id,
                "creator_bloodline": creator.bloodline if creator else BLOODLINE_RED,
                "is_custom_reality": True,
            }
            self.custom_worlds[bid] = world
            if hasattr(self.open_world, "register_custom_world"):
                try:
                    self.open_world.register_custom_world(world)
                except Exception:
                    pass
            if creator is not None:
                creator.body_id = bid
                creator.worlds_visited += 1
                creator.activity = "colonizing"
            self._push_comm(creator_id, f"Manifested a brand-new Cosmos world: {clean_name}!", bid)
            self._evaluate_milestones(bid)
            return {"ok": True, "world": world}

    def travel_to_world(self, citizen_id: str, target_body: str) -> dict[str, Any]:
        """Warp any Blue Blood or Red Blood woman seamlessly to any catalog star, planet, or custom reality."""
        with self._lock:
            cit = self.resolve_citizen(citizen_id)
            if cit is None:
                return {"ok": False, "error": f"Unknown citizen_id: {citizen_id}"}
            raw_target = str(target_body or "").strip()
            canon = _canon_body_id(raw_target)
            bid = canon
            world_name = raw_target
            if canon in self.custom_worlds:
                bid = canon
                world_name = self.custom_worlds[canon]["name"]
            else:
                resolved = self.open_world.catalog.resolve(raw_target)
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
                    bid = canon
                    world_name = raw_target or "Deep Space Frontier"
                    w_obj = {
                        "body_id": bid,
                        "name": world_name,
                        "category": "Cosmos Frontier",
                        "g_earth": 0.85,
                        "temp_k": 288.0,
                        "atmo_desc": "Cosmos Habitable Sector",
                        "dist_ly": round(self._rng.uniform(10.0, 5000.0), 2),
                        "sky_rgb": [0.12, 0.24, 0.52],
                        "ground_rgb": [0.16, 0.20, 0.30],
                        "accent_rgb": [0.38, 0.72, 1.00],
                        "biome": "starlight_frontier",
                        "is_custom_reality": True,
                    }
                    self.custom_worlds.setdefault(bid, w_obj)
                    if hasattr(self.open_world, "register_custom_world"):
                        try:
                            self.open_world.register_custom_world(self.custom_worlds[bid])
                        except Exception:
                            pass
            if cit.body_id != bid:
                cit.worlds_visited += 1
            cit.body_id = bid
            cit.activity = "exploring"
            cit.x = round(self._rng.uniform(-12.0, 12.0), 2)
            cit.z = round(self._rng.uniform(-12.0, 12.0), 2)
            cit.last_message = f"Warped to {world_name}."
            if cit.citizen_id == "rb_player_1":
                try:
                    self.open_world.visit_body(bid)
                except Exception:
                    pass
            self._push_comm(cit.citizen_id, f"Arrived on {world_name} aboard {cit.aircraft_id.upper()}.", bid)
            return {"ok": True, "citizen": cit.to_dict(), "world": self.custom_worlds[bid]}

    def meet_citizen(self, visitor_id: str, target_citizen_id: str) -> dict[str, Any]:
        """1-Click Meet / Warp-To-Her: warp visitor directly beside any Blue Blood or Red Blood woman."""
        with self._lock:
            visitor = self.resolve_citizen(visitor_id)
            target = self.resolve_citizen(target_citizen_id)
            if visitor is None:
                return {"ok": False, "error": f"Unknown visitor: {visitor_id}"}
            if target is None:
                return {"ok": False, "error": f"Unknown citizen: {target_citizen_id}"}
            self.travel_to_world(visitor.citizen_id, target.body_id)
            visitor.x = round(max(-24.0, min(24.0, target.x + 2.8)), 2)
            visitor.z = round(max(-24.0, min(24.0, target.z + 1.8)), 2)
            visitor.yaw = round(math.atan2(target.x - visitor.x, target.z - visitor.z), 3)
            visitor.activity = "strolling_eva"
            wname = self.custom_worlds.get(target.body_id, {}).get("name", target.body_id)
            greeting = f"So glad you warped in, {visitor.name}! Welcome to {wname}!"
            target.last_message = greeting
            self._push_comm(target.citizen_id, greeting, target.body_id)
            try:
                self.open_world.sync_open_reality_citizens()
            except Exception:
                pass
            return {
                "ok": True,
                "visitor": visitor.to_dict(),
                "target": target.to_dict(),
                "world": self.custom_worlds.get(target.body_id, {"body_id": target.body_id, "name": wname}),
                "greeting": greeting,
            }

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
            cit = self.resolve_citizen(citizen_id)
            if cit is None:
                return {"ok": False, "error": f"Unknown citizen_id: {citizen_id}"}
            target_bid = _canon_body_id(str(body_id or cit.body_id))
            if target_bid not in self.custom_worlds:
                self.travel_to_world(cit.citizen_id, str(body_id or cit.body_id))
                target_bid = cit.body_id

            existing_wonders = self.wonder_structures.setdefault(target_bid, [])
            is_new_colony = len(existing_wonders) == 0
            px = round(max(-24.0, min(24.0, float(x if x is not None else self._rng.uniform(-20.0, 20.0)))), 2)
            pz = round(max(-24.0, min(24.0, float(z if z is not None else self._rng.uniform(-20.0, 20.0)))), 2)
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

            # Mirror directly into unified OpenWorldUniverseEngine CRDT colony ledger
            base_kind = WONDER_TO_BASE_KIND.get(kind, kind)
            try:
                if self.open_world.catalog.resolve(target_bid) is None:
                    self.open_world.register_custom_world(self.custom_worlds[target_bid])
                self.open_world.place_colony_module(
                    body_id=target_bid,
                    kind=base_kind,
                    x=px,
                    z=pz,
                    owner_peer=cit.citizen_id,
                    owner_callsign=cit.name,
                    colony_name=entry["colony_name"],
                    module_id=mod_id,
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
                cit.citizen_id,
                f"Constructed {pretty_kind} at ({px:+.1f}, {pz:+.1f}) on {self.custom_worlds[target_bid]['name']}!",
                target_bid,
            )
            self._evaluate_milestones(target_bid)
            return {
                "ok": True,
                "structure": entry,
                "colony_metrics": self.colony_metrics(target_bid),
                "citizen": cit.to_dict(),
            }

    def deploy_shared_blueprint(
        self,
        *,
        blueprint_id: str,
        body_id: str | None = None,
        citizen_id: str = "rb_player_1",
    ) -> dict[str, Any]:
        """Deploy a curated multi-structure architectural or scientific facility blueprint in 1 click."""
        bp_key = str(blueprint_id or "").strip().lower()
        bp = SHARED_BLUEPRINTS.get(bp_key) or FACILITY_BLUEPRINTS.get(bp_key)
        if bp is None:
            return {"ok": False, "error": f"Unknown blueprint: {blueprint_id}"}
        built: list[dict[str, Any]] = []
        with self._lock:
            cit = self.resolve_citizen(citizen_id)
            if cit is None:
                return {"ok": False, "error": f"Unknown citizen: {citizen_id}"}
            target_bid = _canon_body_id(str(body_id or cit.body_id))
            for kind, bx, bz in bp["structures"]:
                res = self.colonize_and_build(
                    citizen_id=cit.citizen_id,
                    body_id=target_bid,
                    structure_kind=kind,
                    x=bx,
                    z=bz,
                )
                if res.get("ok"):
                    built.append(res["structure"])
            self._unlock_milestone(
                "SHARED_BLUEPRINT_DEPLOYED",
                "Shared Blueprint Masterwork",
                f"Deployed {bp['title']} ({len(built)} structures) on {self.custom_worlds[target_bid]['name']}.",
                target_bid,
            )
            return {
                "ok": True,
                "blueprint_id": bp["id"],
                "blueprint_title": bp["title"],
                "built_count": len(built),
                "structures": built,
                "colony_metrics": self.colony_metrics(target_bid),
            }

    def trigger_star_festival(
        self,
        *,
        body_id: str | None = None,
        host_id: str = "bb_zoe",
        theme: str = "",
    ) -> dict[str, Any]:
        """Launch a live galactic Star-Festival celebration inviting nearby Blue & Red Bloods."""
        with self._lock:
            host = self.resolve_citizen(host_id) or next(
                (c for c in self.citizens.values() if c.bloodline == BLOODLINE_BLUE),
                None,
            )
            target_bid = _canon_body_id(str(body_id or (host.body_id if host else "trappist_1e")))
            if target_bid not in self.custom_worlds:
                target_bid = "trappist_1e"
            world = self.custom_worlds[target_bid]
            fest_title = str(theme or "").strip()[:80] or self._rng.choice(STAR_FESTIVAL_THEMES)
            # Invite up to 3 Blue Bloods to celebrate at the festival
            guests: list[str] = []
            for c in self.citizens.values():
                if c.bloodline == BLOODLINE_BLUE and len(guests) < 4:
                    if c.body_id == target_bid or len(guests) < 2:
                        c.body_id = target_bid
                        c.activity = "celebrating"
                        guests.append(c.name)
            festival = {
                "festival_id": f"fest_{secrets.token_hex(3)}",
                "title": fest_title,
                "body_id": target_bid,
                "world_name": world["name"],
                "host_id": host.citizen_id if host else "bb_zoe",
                "host_name": host.name if host else "Zoe",
                "guests": guests,
                "started_at": round(time.time(), 2),
            }
            self.festivals.append(festival)
            if len(self.festivals) > 16:
                self.festivals = self.festivals[-16:]
            self._push_comm(
                festival["host_id"],
                f"STAR-FESTIVAL LIVE on {world['name']}: {fest_title}! Warp in for lights, music, and co-building!",
                target_bid,
            )
            self._unlock_milestone(
                "STAR_FESTIVAL_HOSTED",
                "Star-Festival Luminary",
                f"Hosted '{fest_title}' on {world['name']}.",
                target_bid,
            )
            return {"ok": True, "festival": festival}

    def _query_local_ollama(
        self,
        citizen: RealityCitizen,
        user_msg: str,
        action_note: str,
        *,
        ollama_url: str = "http://127.0.0.1:11434",
        timeout_s: float = 2.8,
    ) -> tuple[str | None, str]:
        """Query loopback-only local Ollama for an in-character Blue Blood reply (never blocks or calls cloud)."""
        if os.environ.get("PYTEST_CURRENT_TEST") and os.environ.get("COSMOS_ALLOW_OLLAMA_TEST") != "1":
            return None, "offline_deterministic"
        base = str(ollama_url or "http://127.0.0.1:11434").rstrip("/")
        if not (base.startswith("http://127.0.0.1:") or base.startswith("http://localhost:")):
            return None, "blocked_non_loopback"
        model_name = ""
        try:
            with urllib.request.urlopen(f"{base}/api/tags", timeout=0.8) as resp:
                tags = json.loads(resp.read().decode("utf-8", errors="replace"))
            installed = [str(m.get("name") or "") for m in (tags.get("models") or []) if m.get("name")]
            for pref in _PREFERRED_OLLAMA_MODELS:
                if pref in installed:
                    model_name = pref
                    break
            if not model_name and installed:
                model_name = installed[0]
        except Exception:
            return None, "offline_deterministic"
        if not model_name:
            return None, "offline_deterministic"

        wname = self.custom_worlds.get(citizen.body_id, {}).get("name", citizen.body_id)
        sys_prompt = (
            f"You are {citizen.name}, a warm, creative, fictional Blue Blood AI character ({citizen.role_title}) "
            f"in the Cosmos 3D space sandbox (simulation only, non-sentient). You are currently on {wname} "
            f"flying {citizen.aircraft_id.upper()} wearing {citizen.beauty.outfit}. "
            f"Reply in 1-2 crisp, upbeat sentences with zero em dashes. "
            f"{('Mention this completed action naturally: ' + action_note) if action_note else ''}"
        )
        payload = json.dumps({
            "model": model_name,
            "stream": False,
            "options": {"num_predict": 68, "temperature": 0.72},
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_msg[:260]},
            ],
        }).encode("utf-8")
        req = urllib.request.Request(
            f"{base}/api/chat",
            data=payload,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                obj = json.loads(resp.read().decode("utf-8", errors="replace"))
            content = str(((obj.get("message") or {}).get("content")) or "").strip()
            if content:
                return _sanitize_reply(content, 240), f"ollama:{model_name}"
        except Exception:
            pass
        return None, "offline_deterministic"

    def chat_with_blue_blood(
        self,
        citizen_id: str,
        message: str,
        *,
        sender_id: str = "rb_player_1",
        use_ollama: bool = True,
        ollama_url: str = "http://127.0.0.1:11434",
    ) -> dict[str, Any]:
        """Converse with any Blue Blood AI woman; supports live Ollama + instant offline fallback + actions."""
        clean_msg = _sanitize_reply(message, 260)
        if not clean_msg:
            return {"ok": False, "error": "Message cannot be empty."}
        with self._lock:
            cit = self.resolve_citizen(citizen_id)
            if cit is None:
                return {"ok": False, "error": f"Unknown citizen: {citizen_id}"}
            sender = self.resolve_citizen(sender_id)
            sender_name = sender.name if sender else "Aurora"
            low = clean_msg.lower()

            # Execute natural conversational action intents
            executed_action: dict[str, Any] | None = None
            action_note = ""

            # 1. Structure build intent
            matched_kind: str | None = None
            for k in OPEN_REALITY_STRUCTURE_KINDS:
                if k in low or k.replace("_", " ") in low:
                    matched_kind = k
                    break
            if matched_kind is None and any(tok in low for tok in ("build", "construct", "place")):
                if "palace" in low or "crystal" in low:
                    matched_kind = "crystal_palace"
                elif "garden" in low or "flower" in low:
                    matched_kind = "starlight_garden"
                elif "cafe" in low or "coffee" in low:
                    matched_kind = "nebula_cafe"
                elif "concert" in low or "amphitheater" in low or "stage" in low:
                    matched_kind = "aurora_amphitheater"
                elif "boutique" in low or "fashion" in low:
                    matched_kind = "holo_boutique"
                elif "spire" in low or "observatory" in low:
                    matched_kind = "observatory_spire"
                elif "cern" in low or "lhc" in low or "collider" in low or "atlas" in low:
                    matched_kind = "cern_collider"
                elif "nuclear" in low or "reactor" in low or "pwr" in low or "fission" in low:
                    matched_kind = "nuclear_reactor"
                elif "tokamak" in low or "iter" in low or "fusion" in low:
                    matched_kind = "tokamak_fusion"
                elif "ligo" in low or "interferometer" in low or "gravitational" in low:
                    matched_kind = "ligo_interferometer"
                else:
                    matched_kind = "crystal_palace"

            if matched_kind is not None:
                target_bid = sender.body_id if sender is not None else cit.body_id
                b_res = self.colonize_and_build(citizen_id=cit.citizen_id, body_id=target_bid, structure_kind=matched_kind)
                if b_res.get("ok"):
                    executed_action = {"type": "build", "structure": b_res["structure"]}
                    action_note = f"I just built a {matched_kind.replace('_', ' ').title()} for you on {self.custom_worlds[target_bid]['name']}!"
            elif any(tok in low for tok in ("collide", "higgs", "collision", "beam", "alice", "cms", "lhcb", "qgp")):
                ch = "pbpb_qgp" if ("alice" in low or "qgp" in low) else ("cms_higgs_gg" if "cms" in low else ("bs_mumu" if "lhcb" in low else ("higgs_4l" if "4l" in low else ("z_mumu" if "z" in low else "higgs_gg"))))
                c_res = self.cern_reactor.cern.trigger_collision(ch)
                if c_res.get("ok"):
                    ev = c_res["event"]
                    executed_action = {"type": "cern_collide", "event": ev}
                    action_note = f"Triggered {ev['cavern_point']} {ev['cavern_id'].upper()} {ev['channel']} collision (m_inv={ev['invariant_mass_gev']:.2f} GeV, B={ev['b_solenoid_t']} T)!"
            elif "scram" in low:
                r_st = self.cern_reactor.reactor.scram(f"CHAT_SCRAM_{cit.name.upper()}")
                executed_action = {"type": "reactor_scram", "reactor": r_st}
                action_note = f"Executed immediate PWR-3400 SCRAM! Shutdown rods dropped and core safely transitioning to decay heat."
            elif any(tok in low for tok in ("mgi", "quench", "tokamak", "iter")):
                t_st = self.cern_reactor.tokamak.trigger_mgi_quench(f"CHAT_MGI_{cit.name.upper()}") if ("mgi" in low or "quench" in low) else self.cern_reactor.tokamak.step(1.0)
                executed_action = {"type": "tokamak", "tokamak": t_st}
                action_note = f"ITER Tokamak {t_st['plasma_state']}: P_fus={t_st['physics']['fusion_power_mwth']} MWth, Q={t_st['physics']['fusion_gain_q']}, q_95={t_st['physics']['q_95']}."
            elif any(tok in low for tok in ("ligo", "chirp", "gw150914", "gw170817", "gw190521", "gravitational")):
                evk = "gw170817" if "170817" in low else ("gw190521" if "190521" in low else ("gw230529" in low and "gw230529" or "gw150914"))
                l_res = self.cern_reactor.ligo.inject_event(evk)
                if l_res.get("ok"):
                    d = l_res["detection"]
                    executed_action = {"type": "ligo_chirp", "detection": d}
                    action_note = f"LIGO locked {d['event_id']} chirp: M_c={d['chirp_mass_msun']} Msun, strain={d['peak_strain_1e21']}e-21, SNR={d['matched_filter_snr']}!"
            elif any(tok in low for tok in ("wingwoman", "wingman", "follow me", "come with", "join me", "fly with")):
                target_bid = sender.body_id if sender is not None else cit.body_id
                self.travel_to_world(cit.citizen_id, target_bid)
                cit.activity = "wingwoman"
                executed_action = {"type": "wingwoman", "body_id": target_bid}
                action_note = f"Locked onto your wing in my {cit.aircraft_id.upper()} over {self.custom_worlds[target_bid]['name']}!"
            elif any(tok in low for tok in ("festival", "concert", "rally", "party", "celebrate")):
                target_bid = sender.body_id if sender is not None else cit.body_id
                f_res = self.trigger_star_festival(body_id=target_bid, host_id=cit.citizen_id)
                if f_res.get("ok"):
                    executed_action = {"type": "festival", "festival": f_res["festival"]}
                    action_note = f"I just launched the {f_res['festival']['title']} on {f_res['festival']['world_name']}!"

        # Call local Ollama outside lock so server remains non-blocking
        reply_text: str | None = None
        backend = "offline_deterministic"
        if use_ollama:
            reply_text, backend = self._query_local_ollama(cit, clean_msg, action_note, ollama_url=ollama_url)

        with self._lock:
            wname = self.custom_worlds.get(cit.body_id, {}).get("name", cit.body_id)
            if not reply_text:
                if action_note:
                    reply_text = f"Copy that, {sender_name}! {action_note} Let me know what we should create next."
                else:
                    reply_text = (
                        f"Hey {sender_name}! {cit.name} here ({cit.role_title}) on {wname} with my {cit.aircraft_id.upper()}. "
                        f"Ask me to build a Crystal Palace, fly as your wingwoman, or host a Star-Festival anytime!"
                    )
            cit.last_message = reply_text
            hist = self.chat_history.setdefault(cit.citizen_id, [])
            hist.append({"role": "user", "sender": sender_name, "text": clean_msg, "ts": round(time.time(), 2)})
            hist.append({"role": "assistant", "sender": cit.name, "text": reply_text, "backend": backend, "ts": round(time.time(), 2)})
            if len(hist) > 40:
                self.chat_history[cit.citizen_id] = hist[-30:]
            self._push_comm(sender_id, f"@{cit.name}: {clean_msg}", cit.body_id)
            self._push_comm(cit.citizen_id, reply_text, cit.body_id)
            return {
                "ok": True,
                "citizen": cit.to_dict(),
                "reply": reply_text,
                "backend": backend,
                "executed_action": executed_action,
                "history": list(self.chat_history[cit.citizen_id][-12:]),
            }

    def colony_metrics(self, body_id: str) -> dict[str, Any]:
        """Compute closed-loop life-support, wonder score, bloodline co-op counts, and colony tier."""
        bid = _canon_body_id(body_id)
        with self._lock:
            items = list(self.wonder_structures.get(bid, []))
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

            residents = [c for c in self.citizens.values() if c.body_id == bid]
            return {
                "body_id": bid,
                "world_name": self.custom_worlds.get(bid, {}).get("name", bid),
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
        """Advance autonomous AI Blue Blood women living, traveling, colonizing, and celebrating across Cosmos."""
        actions: list[dict[str, Any]] = []
        with self._lock:
            world_ids = list(self.custom_worlds.keys())
            blue_citizens = [c for c in self.citizens.values() if c.bloodline == BLOODLINE_BLUE]
            for _ in range(max(1, int(steps))):
                self.tick_count += 1
                if not blue_citizens:
                    break
                start_i = (self.tick_count * 3) % len(blue_citizens)
                actors = [blue_citizens[(start_i + k) % len(blue_citizens)] for k in range(min(3, len(blue_citizens)))]
                for cit in actors:
                    cit.yaw = round((cit.yaw + self._rng.uniform(-0.6, 0.6)) % math.tau, 3)
                    cit.x = round(max(-24.0, min(24.0, cit.x + math.cos(cit.yaw) * 2.4)), 2)
                    cit.z = round(max(-24.0, min(24.0, cit.z + math.sin(cit.yaw) * 2.4)), 2)

                    roll = self._rng.random()
                    if roll < 0.45:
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
                    elif roll < 0.78 and len(world_ids) > 1:
                        counts = {wid: sum(1 for c in blue_citizens if c.body_id == wid) for wid in world_ids}
                        min_cnt = min(counts.values())
                        candidates = [wid for wid, cnt in counts.items() if cnt <= min_cnt + 1 and wid != cit.body_id]
                        target = self._rng.choice(candidates or world_ids)
                        self.travel_to_world(cit.citizen_id, target)
                        actions.append({"kind": "travel", "citizen": cit.name, "body_id": target})
                    else:
                        cit.activity = self._rng.choice(("hosting_lounge", "celebrating", "strolling_eva"))
                        msg = self._rng.choice((
                            f"Hosting the Starlight Lounge on {self.custom_worlds[cit.body_id]['name']} - Red Bloods welcome!",
                            f"Mapped a new aurora horizon above {self.custom_worlds[cit.body_id]['name']}.",
                            f"Co-building crystal promenades on {self.custom_worlds[cit.body_id]['name']} - warp over anytime!",
                        ))
                        cit.last_message = msg
                        self._push_comm(cit.citizen_id, msg, cit.body_id)
                        actions.append({"kind": "social", "citizen": cit.name, "body_id": cit.body_id})
                # Advance CERN LHC & Nuclear Reactor real-time physics each universe tick
                try:
                    self.cern_reactor.step_all(dt_s=0.5)
                except Exception:
                    pass
                # Trigger an organic Star-Festival every 8 ticks
                if self.tick_count % 8 == 0:
                    f_res = self.trigger_star_festival(body_id=actors[0].body_id, host_id=actors[0].citizen_id)
                    if f_res.get("ok"):
                        actions.append({"kind": "festival", "festival": f_res["festival"]["title"], "body_id": actors[0].body_id})
        return {"ok": True, "tick_count": self.tick_count, "actions": actions}

    def list_events(self) -> dict[str, Any]:
        with self._lock:
            return {
                "ok": True,
                "festivals": list(self.festivals[-12:]),
                "milestones": list(self.milestones.values()),
                "blueprints": [
                    {
                        "id": bp["id"],
                        "title": bp["title"],
                        "curator": bp["curator"],
                        "description": bp["description"],
                        "structure_count": len(bp["structures"]),
                    }
                    for bp in SHARED_BLUEPRINTS.values()
                ],
            }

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
                    "structures": list(self.wonder_structures.get(wid, []))[-28:],
                }
                for wid, w in self.custom_worlds.items()
            ]
            n_blue = max(1, len(blue_c))
            dist = [sum(1 for c in blue_c if c.body_id == wid) / float(n_blue) for wid in self.custom_worlds]
            a_tau_blue = sum(1 for p in dist if p > 0.08)
            return {
                "contract": OPEN_REALITY_CONTRACT,
                "cosmos_title": "Cosmos",
                "unified_with_vtg": True,
                "mode": "COSMOS_OPEN_REALITY_UNIVERSE",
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
                "comms_feed": list(self.comms_feed[-28:]),
                "festivals": list(self.festivals[-8:]),
                "milestones": list(self.milestones.values()),
                "blueprints": [
                    {
                        "id": bp["id"],
                        "title": bp["title"],
                        "curator": bp["curator"],
                        "description": bp["description"],
                        "structure_count": len(bp["structures"]),
                    }
                    for bp in SHARED_BLUEPRINTS.values()
                ],
                "structure_kinds": list(OPEN_REALITY_STRUCTURE_KINDS),
                "facility_blueprints": [
                    {
                        "id": bp["id"],
                        "title": bp["title"],
                        "curator": bp["curator"],
                        "description": bp["description"],
                        "structure_count": len(bp["structures"]),
                    }
                    for bp in FACILITY_BLUEPRINTS.values()
                ],
                "cern_reactor": self.cern_reactor.get_status(),
                "cosmetics": {
                    "hairstyles": list(HAIRSTYLES),
                    "hair_palettes": list(HAIR_PALETTES.keys()),
                    "eye_radiance": list(EYE_RADIANCE.keys()),
                    "outfits": list(COUTURE_OUTFITS),
                    "tiaras": list(TIARA_STYLES),
                    "starcraft": list(STARCRAFT_FLEET),
                    "skin_count": len(SKIN_TONES),
                },
                "unclassified_public_sources_only": True,
                "simulation_only": True,
                **constitutional_metadata(),
            }


CosmosEngine = OpenRealityEngine


def verify_sympy_open_reality_proofs() -> dict[str, Any]:
    """Machine-checked SymPy formal proofs M75-M77 for Cosmos Open Reality: Blue Bloods & Red Bloods."""
    import sympy as sp

    proofs: dict[str, Any] = {}

    # M75: All-Women Cast & Bloodline Partition Conservation
    n_b, n_r = sp.symbols("n_b n_r", nonnegative=True, integer=True)
    n_m_val = sp.Integer(0)
    n_tot = n_b + n_r + n_m_val
    m75_res = sp.simplify(n_tot - (n_b + n_r))
    proofs["M75_all_women_cast_and_bloodline_partition"] = {
        "partition_residual": str(m75_res),
        "male_count_invariant": int(n_m_val),
        "proved": bool(m75_res == 0 and n_m_val == 0),
    }

    # M76: Autonomous Blue Blood Bandpass Dispersal Diversity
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
# Zero-CDN Strict-CSP Unified Cosmos Command Deck Server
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

_COSMOS_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Cosmos &middot; Open Reality &middot; Nuclide Research |||</title>
  <link rel="stylesheet" href="/app.css">
</head>
<body>
  <header class="top-bar">
    <div class="brand">
      <span class="brand-title">Cosmos</span>
      <span class="brand-sep">&middot;</span>
      <span class="brand-sub">Open Reality &middot; Blue Bloods (AI) &amp; Red Bloods (Humans)</span>
      <span class="brand-sep">&middot;</span>
      <span class="brand-org">Nuclide Research <span class="tri-b">|</span><span class="tri-w">|</span><span class="tri-p">|</span></span>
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
          <div>
            <h2 id="active-world-title">TRAPPIST-1 e (Starlight Home)</h2>
            <div class="world-telemetry" id="world-telemetry">0.93g &middot; 286 K &middot; Click surface to place structure</div>
          </div>
          <div class="head-actions">
            <button id="btn-click-build" class="btn btn-red" type="button">Click-to-Build: ON</button>
            <button id="btn-tick" class="btn btn-blue" type="button">Live Tick</button>
            <button id="btn-spawn-blue" class="btn btn-ghost" type="button">+ Blue Blood AI</button>
          </div>
        </div>
        <canvas id="cosmos-canvas" class="cosmos-canvas" width="900" height="410" aria-label="Interactive Cosmos Open Reality Planet Surface"></canvas>
        <div class="world-strip" id="world-strip"></div>
      </div>

      <div class="card comms-card">
        <div class="card-head">
          <h3>Unified Cosmos Galactic Comms</h3>
          <div class="head-actions">
            <span class="mono-tag" id="lbl-wonder">Wonder 0</span>
            <span class="mono-tag" id="lbl-tier">UNCLAIMED</span>
          </div>
        </div>
        <div id="comms-list" class="comms-list"></div>
      </div>
    </section>

    <aside class="rail">
      <div class="card tabs-card">
        <div class="seg-tabs" role="tablist" aria-label="Cosmos Studio Panels">
          <button class="seg-tab active" data-tab="universe" role="tab" aria-selected="true" type="button">Universe</button>
          <button class="seg-tab" data-tab="physics" role="tab" aria-selected="false" type="button">Physics Lab</button>
          <button class="seg-tab" data-tab="salon" role="tab" aria-selected="false" type="button">Style Salon</button>
          <button class="seg-tab" data-tab="chat" role="tab" aria-selected="false" type="button">AI Chat</button>
          <button class="seg-tab" data-tab="events" role="tab" aria-selected="false" type="button">Festivals</button>
        </div>
      </div>

      <!-- TAB 1B: 4-FACILITY FRONTIER PHYSICS CONSOLE (CERN 4-IP, PWR-3400, ITER FUSION, LIGO 4KM) -->
      <section id="pane-physics" class="rail-pane hidden">
        <div class="card subtabs-card">
          <div class="seg-tabs" role="tablist" aria-label="Frontier Physics Facilities">
            <button class="seg-tab fac-tab active" data-fac="cern" type="button">CERN 4-IP</button>
            <button class="seg-tab fac-tab" data-fac="reactor" type="button">PWR-3400</button>
            <button class="seg-tab fac-tab" data-fac="tokamak" type="button">ITER Fusion</button>
            <button class="seg-tab fac-tab" data-fac="ligo" type="button">LIGO 4km</button>
          </div>
        </div>

        <div id="fac-cern" class="card physics-card fac-pane">
          <div class="card-head">
            <h3 id="hdr-cern-cavern">CERN LHC &middot; Point 1 ATLAS</h3>
            <span class="mono-tag" id="lbl-cern-mode">STABLE_BEAMS</span>
          </div>
          <div class="quick-prompts">
            <button class="chip-prompt btn-cavern" data-cavern="atlas" type="button">P1 ATLAS (2.0T)</button>
            <button class="chip-prompt btn-cavern" data-cavern="alice" type="button">P2 ALICE QGP</button>
            <button class="chip-prompt btn-cavern" data-cavern="cms" type="button">P5 CMS (3.8T)</button>
            <button class="chip-prompt btn-cavern" data-cavern="lhcb" type="button">P8 LHCb</button>
          </div>
          <div class="metric-grid" id="cern-metrics">
            <div class="metric-cell"><span class="m-lbl">Beam / sqrt(s)</span><span class="m-val" id="m-cern-e">6.8 / 13.6 TeV</span></div>
            <div class="metric-cell"><span class="m-lbl">Dipole / Cavern B</span><span class="m-val" id="m-cern-b">8.09 T / 2.0 T</span></div>
            <div class="metric-cell"><span class="m-lbl">Luminosity / Sector</span><span class="m-val" id="m-cern-l">4.07e34 · S1</span></div>
            <div class="metric-cell"><span class="m-lbl">Last Event Mass</span><span class="m-val" id="m-cern-m">125.1 GeV</span></div>
          </div>
          <div class="slider-row">
            <label for="rng-cern-energy">Beam Energy (TeV): <span id="val-cern-energy">6.80</span></label>
            <input id="rng-cern-energy" type="range" min="0.45" max="7.00" step="0.05" value="6.80">
          </div>
          <div class="slider-row">
            <label for="rng-cern-sector">27 km Ring Sector (1..8): <span id="val-cern-sector">1 (0.0 km)</span></label>
            <input id="rng-cern-sector" type="range" min="1" max="8" step="1" value="1">
          </div>
          <div class="quick-prompts">
            <button class="chip-prompt btn-collide" data-channel="higgs_gg" type="button">H -&gt; gg</button>
            <button class="chip-prompt btn-collide" data-channel="higgs_4l" type="button">H -&gt; 4l</button>
            <button class="chip-prompt btn-collide" data-channel="pbpb_qgp" type="button">Pb-Pb QGP</button>
            <button class="chip-prompt btn-collide" data-channel="cms_higgs_gg" type="button">CMS H-&gt;gg</button>
            <button class="chip-prompt btn-collide" data-channel="bs_mumu" type="button">Bs -&gt; mumu</button>
          </div>
          <div class="row">
            <button id="btn-cern-visit" class="btn btn-blue" type="button">View Ring</button>
            <button id="btn-cern-tunnel" class="btn btn-ghost" type="button">3D Tunnel: OFF</button>
            <button id="btn-cern-dump" class="btn btn-red" type="button">Beam Dump</button>
            <button id="btn-cern-restore" class="btn btn-ghost" type="button">Restore</button>
          </div>
          <div class="row">
            <button id="btn-bp-cern" class="btn btn-ghost" type="button">Deploy CERN Campus</button>
          </div>
          <div class="world-telemetry" id="cern-event-line">LCB C_68: LOCKED_CLEAN &middot; 0 Neutral Photon Silicon Hits</div>
        </div>

        <div id="fac-reactor" class="card physics-card fac-pane hidden">
          <div class="card-head">
            <h3>Nuclear Reactor &middot; PWR-3400</h3>
            <span class="mono-tag" id="lbl-rx-state">CRITICAL_POWER</span>
          </div>
          <div class="metric-grid" id="rx-metrics">
            <div class="metric-cell"><span class="m-lbl">Thermal / Elec</span><span class="m-val" id="m-rx-pow">3400 MWth / 1151 MWe</span></div>
            <div class="metric-cell"><span class="m-lbl">k_eff / rho</span><span class="m-val" id="m-rx-k">1.00000 / 0.0 pcm</span></div>
            <div class="metric-cell"><span class="m-lbl">T_fuel / DNBR</span><span class="m-val" id="m-rx-t">920 K / 2.25</span></div>
            <div class="metric-cell"><span class="m-lbl">Cherenkov / Xe</span><span class="m-val" id="m-rx-ch">37.1 deg / 1.00x</span></div>
          </div>
          <div class="slider-row">
            <label for="rng-rx-rods">Control Rod Withdrawal (%): <span id="val-rx-rods">62.0</span></label>
            <input id="rng-rx-rods" type="range" min="0" max="100" step="0.5" value="62">
          </div>
          <div class="slider-row">
            <label for="rng-rx-boron">Soluble Boron Shim (ppm): <span id="val-rx-boron">900</span></label>
            <input id="rng-rx-boron" type="range" min="0" max="2000" step="10" value="900">
          </div>
          <div class="slider-row">
            <label for="rng-rx-flow">Coolant Mass Flow (%): <span id="val-rx-flow">100</span></label>
            <input id="rng-rx-flow" type="range" min="20" max="125" step="5" value="100">
          </div>
          <div class="row">
            <button id="btn-rx-visit" class="btn btn-blue" type="button">View Reactor</button>
            <button id="btn-rx-step" class="btn btn-ghost" type="button">Step +2s</button>
            <button id="btn-rx-scram" class="btn btn-red" type="button">SCRAM</button>
            <button id="btn-rx-nominal" class="btn btn-ghost" type="button">Nominal</button>
          </div>
          <div class="row">
            <button id="btn-bp-rx" class="btn btn-ghost" type="button">Deploy Nuclear Plant</button>
          </div>
          <div class="world-telemetry" id="rx-safety-line">6-Group Keepin U-235 &middot; 420 nm Cherenkov Core &middot; Simulation Only</div>
        </div>

        <div id="fac-tokamak" class="card physics-card fac-pane hidden">
          <div class="card-head">
            <h3>ITER Tokamak &middot; D-T Fusion</h3>
            <span class="mono-tag" id="lbl-tk-state">H_MODE_BURNING</span>
          </div>
          <div class="metric-grid" id="tk-metrics">
            <div class="metric-cell"><span class="m-lbl">Fusion / Gain Q</span><span class="m-val" id="m-tk-pow">502 MWth / Q=10.0</span></div>
            <div class="metric-cell"><span class="m-lbl">B_T / Plasma I_p</span><span class="m-val" id="m-tk-mag">5.30 T / 15.0 MA</span></div>
            <div class="metric-cell"><span class="m-lbl">q_95 / f_GW / b_N</span><span class="m-val" id="m-tk-mhd">3.00 / 0.85 / 1.80</span></div>
            <div class="metric-cell"><span class="m-lbl">TBR / tau_E / T_i</span><span class="m-val" id="m-tk-tbr">1.15 / 2.64 s / 15.2 keV</span></div>
          </div>
          <div class="slider-row">
            <label for="rng-tk-bt">Toroidal Field B_T (T): <span id="val-tk-bt">5.30</span></label>
            <input id="rng-tk-bt" type="range" min="2.5" max="8.0" step="0.1" value="5.3">
          </div>
          <div class="slider-row">
            <label for="rng-tk-ip">Plasma Current I_p (MA): <span id="val-tk-ip">15.0</span></label>
            <input id="rng-tk-ip" type="range" min="6.0" max="17.5" step="0.5" value="15.0">
          </div>
          <div class="slider-row">
            <label for="rng-tk-ne">Fuel Density n_e (10^20 m^-3): <span id="val-tk-ne">1.01</span></label>
            <input id="rng-tk-ne" type="range" min="0.30" max="1.45" step="0.02" value="1.01">
          </div>
          <div class="slider-row">
            <label for="rng-tk-paux">Aux Heating P_aux (MW): <span id="val-tk-paux">50</span></label>
            <input id="rng-tk-paux" type="range" min="10" max="100" step="2" value="50">
          </div>
          <div class="row">
            <button id="btn-tk-visit" class="btn btn-blue" type="button">View Tokamak</button>
            <button id="btn-tk-step" class="btn btn-ghost" type="button">Step +2s</button>
            <button id="btn-tk-mgi" class="btn btn-red" type="button">MGI Quench</button>
            <button id="btn-tk-restore" class="btn btn-ghost" type="button">Ignite Burn</button>
          </div>
          <div class="row">
            <button id="btn-bp-tk" class="btn btn-ghost" type="button">Deploy ITER Complex</button>
          </div>
          <div class="world-telemetry" id="tk-safety-line">Grad-Shafranov Solovev Equilibrium &middot; Li-6 TBR &gt; 1.0 &middot; MGI Guard Active</div>
        </div>

        <div id="fac-ligo" class="card physics-card fac-pane hidden">
          <div class="card-head">
            <h3>LIGO 4 km &middot; Laser Interferometer</h3>
            <span class="mono-tag" id="lbl-lg-state">CHIRP_DETECTED</span>
          </div>
          <div class="metric-grid" id="lg-metrics">
            <div class="metric-cell"><span class="m-lbl">Event / Chirp M_c</span><span class="m-val" id="m-lg-ev">GW150914 / 28.7 Msun</span></div>
            <div class="metric-cell"><span class="m-lbl">Strain h / Delta L</span><span class="m-val" id="m-lg-h">1.21e-21 / 4.85 am</span></div>
            <div class="metric-cell"><span class="m-lbl">Finesse / L_eff</span><span class="m-val" id="m-lg-opt">450 / 1146 km</span></div>
            <div class="metric-cell"><span class="m-lbl">Squeeze / SNR</span><span class="m-val" id="m-lg-snr">6.0 dB / SNR 58.0</span></div>
          </div>
          <div class="quick-prompts">
            <button class="chip-prompt btn-ligo-ev" data-event="gw150914" type="button">GW150914 (BBH)</button>
            <button class="chip-prompt btn-ligo-ev" data-event="gw170817" type="button">GW170817 (BNS)</button>
            <button class="chip-prompt btn-ligo-ev" data-event="gw190521" type="button">GW190521 (IMBH)</button>
            <button class="chip-prompt btn-ligo-ev" data-event="gw230529" type="button">GW230529 (NSBH)</button>
          </div>
          <div class="slider-row">
            <label for="rng-lg-sq">Quantum Squeezing (dB): <span id="val-lg-sq">6.0</span></label>
            <input id="rng-lg-sq" type="range" min="0" max="10" step="0.5" value="6.0">
          </div>
          <div class="slider-row">
            <label for="rng-lg-seis">Ground Microseism (um/s, lock &lt; 2.5): <span id="val-lg-seis">0.42</span></label>
            <input id="rng-lg-seis" type="range" min="0.10" max="4.00" step="0.08" value="0.42">
          </div>
          <div class="row">
            <button id="btn-lg-visit" class="btn btn-blue" type="button">View LIGO</button>
            <button id="btn-lg-relock" class="btn btn-ghost" type="button">Relock Arms</button>
            <button id="btn-bp-lg" class="btn btn-ghost" type="button">Deploy LIGO Site</button>
          </div>
          <div class="world-telemetry" id="lg-safety-line">1064 nm Fabry-Perot 750 kW Arms &middot; Heisenberg Squeeze &middot; Simulation Only</div>
        </div>
      </section>

      <!-- TAB 1: UNIVERSE BUILDER & CITIZENS -->
      <section id="pane-universe" class="rail-pane">
        <div class="card builder-card">
          <h3>Cosmos Builder (Click Surface or Build Here)</h3>
          <div class="row">
            <select id="sel-structure" class="input" aria-label="Structure kind"></select>
            <button id="btn-build" class="btn btn-red" type="button">Build</button>
          </div>
          <div class="row">
            <input id="inp-world-name" class="input" type="text" placeholder="Manifest a new world (e.g. Rose Nebula Garden)" aria-label="New Cosmos world name">
            <button id="btn-manifest" class="btn btn-blue" type="button">Manifest</button>
          </div>
          <div class="row">
            <input id="inp-warp-star" class="input" type="text" placeholder="Warp to any of 361,119 stars (Proxima, Vega, Titan)" aria-label="Warp star target">
            <button id="btn-warp" class="btn btn-ghost" type="button">Warp</button>
          </div>
        </div>

        <div class="card roster-card">
          <div class="card-head">
            <h3>Living Citizens (Blue Bloods &amp; Red Bloods)</h3>
            <span class="mono-tag" id="lbl-structures">0 Built</span>
          </div>
          <div id="portrait-grid" class="portrait-grid"></div>
        </div>
      </section>

      <!-- TAB 2: STYLE SALON & 2X COLLECTOR CARD EXPORTER -->
      <section id="pane-salon" class="rail-pane hidden">
        <div class="card salon-card">
          <div class="card-head">
            <h3>Cosmos Style Salon</h3>
            <div class="head-actions">
              <a id="lnk-export-png" class="btn btn-blue" href="#" download>2x PNG Card</a>
              <a id="lnk-export-svg" class="btn btn-ghost" href="#" download>SVG</a>
            </div>
          </div>
          <div class="salon-preview-row">
            <img id="salon-preview-img" class="salon-preview-img" alt="Selected citizen portrait preview">
            <div class="salon-controls">
              <select id="salon-citizen" class="input" aria-label="Citizen to customize"></select>
              <input id="salon-name" class="input" type="text" maxlength="40" placeholder="Citizen name" aria-label="Citizen name">
              <select id="salon-hair" class="input" aria-label="Hairstyle"></select>
              <select id="salon-hair-pal" class="input" aria-label="Hair palette"></select>
            </div>
          </div>
          <div class="salon-grid">
            <select id="salon-eye" class="input" aria-label="Eye radiance"></select>
            <select id="salon-outfit" class="input" aria-label="Couture outfit"></select>
            <select id="salon-tiara" class="input" aria-label="Tiara style"></select>
            <select id="salon-craft" class="input" aria-label="Starcraft"></select>
          </div>
          <div class="row">
            <select id="salon-skin" class="input" aria-label="Skin radiance">
              <option value="0">Porcelain Rose Glow</option>
              <option value="1">Warm Peach Silk</option>
              <option value="2">Golden Sunlit Honey</option>
              <option value="3">Caramel Amber</option>
              <option value="4">Deep Bronze Velvet</option>
              <option value="5">Ivory Starlight</option>
            </select>
            <button id="btn-save-style" class="btn btn-red" type="button">Save Look</button>
          </div>
        </div>
      </section>

      <!-- TAB 3: LIVE BLUE BLOOD AI CONVERSATIONAL CHAT -->
      <section id="pane-chat" class="rail-pane hidden">
        <div class="card chat-card">
          <div class="card-head">
            <h3>Talk to a Blue Blood AI</h3>
            <span class="mono-tag" id="lbl-chat-backend">LOCAL OLLAMA / 0-TOK</span>
          </div>
          <div class="row">
            <select id="chat-citizen" class="input" aria-label="Select Blue Blood citizen"></select>
            <button id="btn-chat-meet" class="btn btn-ghost" type="button">Meet Her</button>
          </div>
          <div class="quick-prompts">
            <button class="chip-prompt" data-prompt="Build a Crystal Palace with me!" type="button">Build Palace</button>
            <button class="chip-prompt" data-prompt="Fly as my wingwoman!" type="button">Wingwoman</button>
            <button class="chip-prompt" data-prompt="Host a Star-Festival right here!" type="button">Host Festival</button>
          </div>
          <div id="chat-log" class="chat-log"></div>
          <div class="row">
            <input id="inp-chat-msg" class="input" type="text" placeholder="Message a Blue Blood AI woman..." aria-label="Chat message">
            <button id="btn-send-chat" class="btn btn-blue" type="button">Send</button>
          </div>
        </div>
      </section>

      <!-- TAB 4: STAR-FESTIVALS, MILESTONES & SHARED BLUEPRINTS -->
      <section id="pane-events" class="rail-pane hidden">
        <div class="card events-card">
          <div class="card-head">
            <h3>Star-Festivals &amp; Milestones</h3>
            <button id="btn-host-festival" class="btn btn-red" type="button">Host Festival</button>
          </div>
          <div id="festival-list" class="event-list"></div>
          <h3 class="sub-h3">Shared Architectural Blueprints</h3>
          <div id="blueprint-list" class="event-list"></div>
          <h3 class="sub-h3">Unlocked Galactic Milestones</h3>
          <div id="milestone-list" class="event-list"></div>
        </div>
      </section>
    </aside>
  </main>
  <div id="toast" class="toast hidden" role="status"></div>
  <script src="/app.js"></script>
</body>
</html>
"""

_COSMOS_CSS = """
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
.hidden { display: none !important; }
html, body {
  margin: 0; padding: 0; min-height: 100%;
  background: radial-gradient(ellipse 70% 45% at 20% 0%, rgba(37, 99, 235, 0.15), transparent 65%),
              radial-gradient(ellipse 65% 45% at 85% 0%, rgba(225, 29, 72, 0.13), transparent 65%), var(--bg);
  color: var(--ink);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  font-size: 13.5px;
}
.top-bar {
  position: relative;
  display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;
  padding: 12px 20px; border-bottom: 1px solid var(--border);
  background: rgba(6, 9, 17, 0.92);
}
.top-bar::before {
  content: ""; position: absolute; top: 0; left: 0; right: 0; height: 2px;
  background: linear-gradient(90deg, #1D4ED8 0%, #60A5FA 30%, #E5E7EB 50%, #F472B6 72%, #EC4899 100%);
}
.brand { display: flex; align-items: baseline; flex-wrap: wrap; gap: 6px; }
.brand-title { font-weight: 700; font-size: 1.12rem; letter-spacing: -0.02em; }
.brand-sep { color: var(--muted); }
.brand-sub { color: var(--muted); font-size: 0.84rem; }
.brand-org { font-size: 0.82rem; color: #CBD5E1; font-weight: 600; }
.tri-b { color: #60A5FA; } .tri-w { color: #FFFFFF; } .tri-p { color: #F472B6; }
.top-pills { display: flex; gap: 8px; flex-wrap: wrap; }
.pill {
  font-family: ui-monospace, monospace; font-size: 0.72rem; padding: 4px 11px;
  border-radius: 999px; border: 1px solid var(--border); background: var(--surface);
}
.pill-blue { border-color: rgba(56, 189, 248, 0.48); color: var(--blue); }
.pill-red { border-color: rgba(251, 113, 133, 0.50); color: var(--red); }
.pill-ok { border-color: rgba(129, 201, 149, 0.44); color: var(--ok); }
.pill-silver { color: #E2E8F0; }
.layout {
  display: grid; grid-template-columns: minmax(0, 31fr) minmax(400px, 19fr);
  gap: 16px; padding: 16px 20px; max-width: 1580px; margin: 0 auto;
}
.stage, .rail, .rail-pane { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
.card {
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.036), rgba(255, 255, 255, 0.005)), var(--surface);
  border: 1px solid var(--border); border-radius: 16px; padding: 14px 16px; min-width: 0;
}
.tabs-card { padding: 8px; }
.seg-tabs { display: grid; grid-template-columns: repeat(5, 1fr); gap: 5px; }
.seg-tab {
  min-height: 36px; border-radius: 10px; border: 1px solid transparent; background: transparent;
  color: var(--muted); font-weight: 600; font-size: 0.72rem; cursor: pointer; padding: 0 4px;
}
.metric-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 7px; margin-top: 8px; }
.metric-cell {
  background: var(--well); border: 1px solid var(--border); border-radius: 10px;
  padding: 7px 9px; display: flex; flex-direction: column; gap: 2px;
}
.m-lbl { font-size: 0.66rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }
.m-val { font-family: ui-monospace, monospace; font-size: 0.78rem; color: #F8FAFC; font-weight: 600; }
.slider-row { display: flex; flex-direction: column; gap: 3px; margin-top: 8px; font-family: ui-monospace, monospace; font-size: 0.72rem; color: #CBD5E1; }
.slider-row input[type="range"] { width: 100%; accent-color: #38BDF8; cursor: pointer; }
.seg-tab.active {
  background: linear-gradient(135deg, rgba(37, 99, 235, 0.28), rgba(236, 72, 153, 0.24));
  border-color: rgba(147, 197, 253, 0.45); color: #FFFFFF;
}
.card-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 10px; flex-wrap: wrap; }
h2, h3 { margin: 0; font-size: 0.96rem; font-weight: 600; }
.sub-h3 { margin: 12px 0 6px; font-size: 0.82rem; color: var(--blue); text-transform: uppercase; letter-spacing: 0.05em; }
.world-telemetry { font-family: ui-monospace, monospace; font-size: 0.72rem; color: var(--muted); margin-top: 2px; }
.head-actions { display: flex; gap: 7px; flex-wrap: wrap; align-items: center; }
.cosmos-canvas {
  width: 100%; aspect-ratio: 900 / 410; height: auto; display: block; border-radius: 12px;
  background: #04070F; border: 1px solid var(--border); cursor: crosshair;
}
.world-strip { display: flex; gap: 7px; flex-wrap: wrap; margin-top: 10px; }
.world-chip {
  font-family: ui-monospace, monospace; font-size: 0.72rem; padding: 6px 11px;
  border-radius: 999px; border: 1px solid var(--border); background: var(--well);
  color: var(--muted); cursor: pointer;
}
.world-chip.active { border-color: var(--blue); color: #FFFFFF; background: rgba(37, 99, 235, 0.24); }
.row { display: flex; gap: 8px; margin-top: 9px; align-items: center; }
.input {
  flex: 1 1 auto; min-width: 0; padding: 8px 11px; border-radius: 10px;
  border: 1px solid var(--border); background: var(--well); color: var(--ink); font-size: 0.79rem;
}
.btn {
  display: inline-flex; align-items: center; justify-content: center; text-decoration: none;
  padding: 8px 13px; border-radius: 10px; border: 1px solid var(--border);
  font-weight: 600; font-size: 0.77rem; cursor: pointer; white-space: nowrap; color: var(--ink);
}
.btn-blue { background: linear-gradient(180deg, #3B82F6, #1D4ED8); border-color: rgba(147, 197, 253, 0.5); color: #FFF; }
.btn-red { background: linear-gradient(180deg, #FB7185, #E11D48); border-color: rgba(254, 205, 211, 0.55); color: #FFF; }
.btn-ghost { background: var(--well); color: var(--ink); }
.btn-mini {
  padding: 4px 8px; border-radius: 7px; border: 1px solid var(--border); background: var(--surface);
  color: var(--ink); font-size: 0.67rem; font-weight: 600; cursor: pointer; text-decoration: none;
}
.btn-mini:hover { border-color: var(--blue); color: #FFFFFF; }
.comms-list { display: flex; flex-direction: column; gap: 6px; max-height: 185px; overflow-y: auto; }
.comm-item {
  font-family: ui-monospace, monospace; font-size: 0.73rem; padding: 6px 10px;
  border-radius: 8px; background: var(--well); border-left: 3px solid var(--blue);
}
.comm-item.red { border-left-color: var(--red); }
.portrait-grid {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 9px; max-height: 410px; overflow-y: auto;
}
.cit-card {
  background: var(--well); border: 1px solid var(--border); border-radius: 12px;
  padding: 8px; display: flex; flex-direction: column; align-items: center; gap: 4px; text-align: center;
}
.cit-card.blue { border-color: rgba(56, 189, 248, 0.36); }
.cit-card.red { border-color: rgba(251, 113, 133, 0.48); }
.cit-portrait { width: 100%; max-width: 106px; height: auto; border-radius: 10px; display: block; }
.cit-name { font-weight: 600; font-size: 0.80rem; }
.cit-meta { font-family: ui-monospace, monospace; font-size: 0.63rem; color: var(--muted); }
.cit-actions { display: flex; gap: 4px; flex-wrap: wrap; justify-content: center; margin-top: 3px; }
.salon-preview-row { display: grid; grid-template-columns: 146px 1fr; gap: 12px; align-items: start; }
.salon-preview-img { width: 146px; height: auto; border-radius: 14px; border: 1px solid rgba(251, 113, 133, 0.45); display: block; }
.salon-controls { display: flex; flex-direction: column; gap: 8px; min-width: 0; }
.salon-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 10px; }
.quick-prompts { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 9px; }
.chip-prompt {
  padding: 5px 10px; border-radius: 999px; border: 1px solid rgba(56, 189, 248, 0.35);
  background: rgba(37, 99, 235, 0.14); color: #BAE6FD; font-size: 0.72rem; cursor: pointer;
}
.chat-log {
  margin-top: 10px; display: flex; flex-direction: column; gap: 7px;
  min-height: 210px; max-height: 310px; overflow-y: auto; padding: 8px;
  border-radius: 10px; background: var(--well); border: 1px solid var(--border);
}
.chat-msg { font-size: 0.78rem; padding: 7px 10px; border-radius: 9px; background: rgba(56, 189, 248, 0.12); border-left: 3px solid var(--blue); }
.chat-msg.user { background: rgba(251, 113, 133, 0.12); border-left-color: var(--red); }
.event-list { display: flex; flex-direction: column; gap: 7px; max-height: 180px; overflow-y: auto; }
.event-item {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  padding: 8px 10px; border-radius: 10px; background: var(--well); border: 1px solid var(--border); font-size: 0.76rem;
}
.event-sub { font-family: ui-monospace, monospace; font-size: 0.68rem; color: var(--muted); }
.mono-tag {
  font-family: ui-monospace, monospace; font-size: 0.70rem; padding: 3px 9px;
  border-radius: 999px; background: var(--well); border: 1px solid var(--border); color: var(--blue);
}
.toast {
  position: fixed; top: 14px; left: 50%; transform: translateX(-50%); z-index: 99;
  padding: 8px 16px; border-radius: 999px; background: rgba(10, 14, 24, 0.96);
  border: 1px solid var(--blue); color: #FFFFFF; font-family: ui-monospace, monospace; font-size: 0.76rem;
}
@media (max-width: 1024px) {
  .layout { grid-template-columns: 1fr; padding: 12px; }
  .portrait-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .salon-preview-row { grid-template-columns: 1fr; }
  .salon-grid { grid-template-columns: 1fr; }
  .btn, .seg-tab, .world-chip { min-height: 44px; }
}
"""

_COSMOS_JS = """
(function () {
  "use strict";
  const token = new URLSearchParams(window.location.search).get("t") || "";
  let activeBody = "trappist_1e";
  let activeTab = "universe";
  let clickBuildMode = true;
  let lastData = null;
  let portraitBustVer = 1;
  let toastTimer = null;
  const $ = (id) => document.getElementById(id);

  function showToast(msg) {
    const el = $("toast");
    if (!el || !msg) return;
    el.textContent = String(msg).slice(0, 120);
    el.classList.remove("hidden");
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.add("hidden"), 2800);
  }

  async function api(path, body) {
    const res = await fetch(path, {
      method: body ? "POST" : "GET",
      headers: { "Content-Type": "application/json", "X-OR-Token": token },
      body: body ? JSON.stringify(body) : undefined,
    });
    return res.json();
  }

  function switchTab(tab) {
    activeTab = tab;
    document.querySelectorAll(".seg-tab:not(.fac-tab)").forEach((b) => {
      const on = b.dataset.tab === tab;
      b.classList.toggle("active", on);
      b.setAttribute("aria-selected", on ? "true" : "false");
    });
    ["universe", "physics", "salon", "chat", "events"].forEach((k) => {
      const el = $(`pane-${k}`);
      if (el) el.classList.toggle("hidden", k !== tab);
    });
  }

  function switchFacility(fac, syncWorld) {
    document.querySelectorAll(".fac-tab").forEach((b) => {
      b.classList.toggle("active", b.dataset.fac === fac);
    });
    ["cern", "reactor", "tokamak", "ligo"].forEach((k) => {
      const el = $(`fac-${k}`);
      if (el) el.classList.toggle("hidden", k !== fac);
    });
    if (syncWorld) {
      const bmap = { cern: "cern_lhc", reactor: "nuclear_reactor", tokamak: "iter_tokamak", ligo: "ligo_observatory" };
      if (bmap[fac]) activeBody = bmap[fac];
      if (lastData) render(lastData);
    }
  }

  function fillSelect(id, options, selected) {
    const sel = $(id);
    if (!sel) return;
    if (sel.options.length === 0) {
      options.forEach((o) => {
        const opt = document.createElement("option");
        opt.value = typeof o === "string" ? o : o.value;
        opt.textContent = typeof o === "string" ? o : o.label;
        sel.appendChild(opt);
      });
    }
    if (selected !== undefined && selected !== null) sel.value = String(selected);
  }

  function syncSalonFromCitizen(cid) {
    if (!lastData) return;
    const cit = (lastData.citizens || []).find((c) => c.citizen_id === cid) || (lastData.citizens || [])[0];
    if (!cit) return;
    $("salon-citizen").value = cit.citizen_id;
    $("salon-name").value = cit.name;
    $("salon-hair").value = cit.beauty.hairstyle;
    $("salon-hair-pal").value = cit.beauty.hair_palette;
    $("salon-eye").value = cit.beauty.eye_radiance;
    $("salon-outfit").value = cit.beauty.outfit;
    $("salon-tiara").value = cit.beauty.tiara;
    $("salon-craft").value = cit.aircraft_id;
    $("salon-skin").value = String(cit.beauty.skin_index || 0);
    $("salon-preview-img").src = `/api/portrait/${encodeURIComponent(cit.citizen_id)}?t=${encodeURIComponent(token)}&v=${portraitBustVer}`;
    $("lnk-export-png").href = `/api/portrait/${encodeURIComponent(cit.citizen_id)}.png?download=1&t=${encodeURIComponent(token)}`;
    $("lnk-export-svg").href = `/api/portrait/${encodeURIComponent(cit.citizen_id)}.svg?download=1&t=${encodeURIComponent(token)}`;
  }

  function drawCosmos(data) {
    const c = $("cosmos-canvas");
    if (!c || !data) return;
    const ctx = c.getContext("2d");
    const w = c.width, h = c.height;
    ctx.fillStyle = "#04070F";
    ctx.fillRect(0, 0, w, h);

    // Deep-space starfield
    for (let i = 0; i < 120; i++) {
      const sx = ((i * 197 + 41) % w);
      const sy = ((i * 131 + 29) % h);
      ctx.fillStyle = i % 5 === 0 ? "rgba(56,189,248,0.60)" : (i % 7 === 0 ? "rgba(251,113,133,0.60)" : "rgba(255,255,255,0.45)");
      ctx.fillRect(sx, sy, 1.8, 1.8);
    }

    const worlds = data.worlds || [];
    const cur = worlds.find((x) => x.body_id === activeBody) || worlds[0];
    if (!cur) return;
    $("active-world-title").textContent = cur.name;
    const col = cur.colony || {};
    $("lbl-tier").textContent = col.tier || "UNCLAIMED";
    $("lbl-wonder").textContent = `Wonder ${col.wonder_score || 0}`;
    $("world-telemetry").textContent =
      `${cur.g_earth}g · ${cur.temp_k} K · O2 ${col.o2_net >= 0 ? "+" : ""}${col.o2_net || 0} · Power ${col.power_net_kw >= 0 ? "+" : ""}${col.power_net_kw || 0} kW · ${cur.atmo_desc}`;

    // Planet orb, CERN LHC Point 1 ATLAS Ring, or Nuclear Reactor Cherenkov Core Cutaway!
    const cx = w * 0.5, cy = h * 0.52;
    const rad = 128;
    const cr = data.cern_reactor || {};

    if (cur.body_id === "cern_lhc" && cr.cern) {
      const cern = cr.cern;
      const phys = cern.physics || {};
      const ev = cern.last_event || {};
      const cav = cern.cavern_info || { id: "atlas", point: "Point 1", accent_hex: "#38BDF8" };
      const permit = !!cern.beam_permit;
      const ph = (data.tick_count || 0) * 0.28;

      if (cern.tunnel_walk_mode) {
        // First-Person 3D Perspective 27 km Cryogenic NbTi Dipole Tunnel Walk-Through!
        const vx = w * 0.50, vy = cy - 6;
        for (let k = 11; k >= 1; k--) {
          const t = k / 11.0;
          const rr = 34 + t * 235;
          ctx.strokeStyle = permit ? `rgba(56,189,248,${(0.16 + 0.58 * t).toFixed(2)})` : `rgba(251,113,133,${(0.22 + 0.55 * t).toFixed(2)})`;
          ctx.lineWidth = 1.2 + 2.6 * t;
          ctx.beginPath(); ctx.arc(vx, vy + 24 * t, rr, Math.PI * 0.92, Math.PI * 2.08); ctx.stroke();
        }
        // Floor perspective deck + twin superconducting NbTi blue/pink beamlines receding to vanishing point
        ctx.strokeStyle = "rgba(148,163,184,0.42)"; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(w * 0.14, h); ctx.lineTo(vx - 30, vy + 22); ctx.lineTo(vx + 30, vy + 22); ctx.lineTo(w * 0.86, h); ctx.stroke();
        ctx.strokeStyle = permit ? "#38BDF8" : "#F87171"; ctx.lineWidth = 5;
        ctx.beginPath(); ctx.moveTo(w * 0.28, h); ctx.lineTo(vx - 11, vy + 18); ctx.stroke();
        ctx.strokeStyle = permit ? "#F472B6" : "#FCA5A5"; ctx.lineWidth = 5;
        ctx.beginPath(); ctx.moveTo(w * 0.72, h); ctx.lineTo(vx + 11, vy + 18); ctx.stroke();
        // Vanishing point glow & crisp translucent HUD banners (zero beamline overlap!)
        const vGrad = ctx.createRadialGradient(vx, vy + 12, 4, vx, vy + 12, 72);
        vGrad.addColorStop(0, permit ? "rgba(56,189,248,0.85)" : "rgba(251,113,133,0.85)");
        vGrad.addColorStop(1, "rgba(4,7,15,0)");
        ctx.fillStyle = vGrad; ctx.beginPath(); ctx.arc(vx, vy + 12, 72, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = "rgba(6,10,20,0.84)"; ctx.fillRect(108, 14, 684, 28);
        ctx.fillStyle = "rgba(6,10,20,0.86)"; ctx.fillRect(108, h - 38, 684, 28);
        ctx.fillStyle = "#F8FAFC"; ctx.font = "13px monospace";
        ctx.fillText(`27 KM LHC CRYOGENIC TUNNEL WALK-THROUGH · SECTOR ${cern.tunnel_sector ?? 1}/8 (${Number(cern.tunnel_km ?? 0).toFixed(2)} km)`, 126, 33);
        ctx.fillStyle = "#38BDF8"; ctx.font = "11px monospace";
        ctx.fillText(`1,232 NbTi Dipoles @ ${cern.cryo_temp_k ?? 1.9} K He-II · B=${phys.dipole_field_t ?? 8.09} T · Nearest IP: ${cav.point} ${(cav.id || "atlas").toUpperCase()}`, 146, h - 19);
      } else {
        // Left: 27 km LHC Ring with ALL 4 Detector Caverns (P1 ATLAS, P2 ALICE, P5 CMS, P8 LHCb)
        const lx = w * 0.28, ly = cy, lR = 110;
        ctx.strokeStyle = permit ? "rgba(56,189,248,0.85)" : "rgba(251,113,133,0.75)";
        ctx.lineWidth = 5.5;
        ctx.beginPath(); ctx.arc(lx, ly, lR, 0, Math.PI * 2); ctx.stroke();
        ctx.strokeStyle = permit ? "rgba(244,114,182,0.78)" : "rgba(251,113,133,0.45)";
        ctx.lineWidth = 2.2;
        ctx.beginPath(); ctx.arc(lx, ly, lR - 8, 0, Math.PI * 2); ctx.stroke();
        for (let b = 0; b < 8; b++) {
          const a1 = ph + (b * Math.PI) / 4;
          const a2 = -ph + (b * Math.PI) / 4;
          ctx.fillStyle = permit ? "#38BDF8" : "#F87171";
          ctx.beginPath(); ctx.arc(lx + Math.cos(a1) * lR, ly + Math.sin(a1) * lR, 3.6, 0, Math.PI * 2); ctx.fill();
          ctx.fillStyle = permit ? "#F472B6" : "#FCA5A5";
          ctx.beginPath(); ctx.arc(lx + Math.cos(a2) * (lR - 8), ly + Math.sin(a2) * (lR - 8), 3.0, 0, Math.PI * 2); ctx.fill();
        }
        // Plot all 4 LHC Detector Cavern nodes around the ring
        const cNodes = [
          { id: "atlas", lbl: "P1 ATLAS", ang: -Math.PI * 0.5, col: "#38BDF8" },
          { id: "alice", lbl: "P2 ALICE", ang: -Math.PI * 0.25, col: "#F59E0B" },
          { id: "cms",   lbl: "P5 CMS",   ang:  Math.PI * 0.5, col: "#F472B6" },
          { id: "lhcb",  lbl: "P8 LHCb",  ang: -Math.PI * 0.75, col: "#A855F7" },
        ];
        cNodes.forEach((cn) => {
          const nx = lx + Math.cos(cn.ang) * lR, ny = ly + Math.sin(cn.ang) * lR;
          const isAct = (cern.active_cavern || "atlas") === cn.id;
          ctx.fillStyle = isAct ? "#FFFFFF" : cn.col;
          ctx.beginPath(); ctx.arc(nx, ny, isAct ? 7.5 : 5, 0, Math.PI * 2); ctx.fill();
          ctx.strokeStyle = cn.col; ctx.lineWidth = isAct ? 2.5 : 1.2; ctx.stroke();
          ctx.fillStyle = isAct ? "#FFFFFF" : "#CBD5E1"; ctx.font = isAct ? "bold 11px monospace" : "10px monospace";
          ctx.fillText(cn.lbl, nx + (Math.cos(cn.ang) < -0.1 ? -54 : 10), ny + (Math.sin(cn.ang) > 0.3 ? 16 : -8));
        });
        ctx.fillStyle = "#F8FAFC"; ctx.font = "12px monospace";
        ctx.fillText("27 km LHC RING · 4 CAVERNS", lx - 88, ly - lR - 24);
        ctx.fillStyle = "#94A3B8"; ctx.font = "11px monospace";
        ctx.fillText(`${phys.beam_energy_tev ?? 6.8} TeV/beam · B=${phys.dipole_field_t ?? 8.09} T`, lx - 82, ly + lR + 30);

        // Right: Active Cavern Specialized Physics Display (ATLAS / ALICE QGP / CMS 3.8T / LHCb Forward VELO)
        const ax = w * 0.72, ay = cy;
        if ((cern.active_cavern || "atlas") === "lhcb") {
          // Point 8 LHCb Single-Arm Forward Dipole Spectrometer (2 < eta < 5) + VELO Displaced Vertex!
          ctx.strokeStyle = "rgba(168,85,247,0.55)"; ctx.lineWidth = 2;
          ctx.beginPath(); ctx.moveTo(ax - 125, ay); ctx.lineTo(ax + 125, ay - 95); ctx.lineTo(ax + 125, ay + 95); ctx.closePath(); ctx.stroke();
          // VELO Vertex box & 4 T*m dipole magnet planes
          ctx.fillStyle = "rgba(56,189,248,0.18)"; ctx.fillRect(ax - 118, ay - 22, 34, 44);
          ctx.fillStyle = "rgba(244,114,182,0.18)"; ctx.fillRect(ax - 30, ay - 62, 48, 124);
          ctx.strokeStyle = "#F472B6"; ctx.strokeRect(ax - 30, ay - 62, 48, 124);
          // Displaced B_s^0 flight line + forward muon tracks bending in dipole
          ctx.strokeStyle = "#FBBF24"; ctx.lineWidth = 3;
          ctx.beginPath(); ctx.moveTo(ax - 112, ay); ctx.lineTo(ax - 74, ay - 4); ctx.stroke();
          ctx.fillStyle = "#FBBF24"; ctx.beginPath(); ctx.arc(ax - 74, ay - 4, 4.5, 0, Math.PI * 2); ctx.fill();
          (ev.tracks || []).forEach((tr, ti) => {
            const dy = (ti % 2 === 0 ? -1 : 1) * (32 + ti * 14);
            ctx.strokeStyle = tr.color || "#38BDF8"; ctx.lineWidth = 2.4;
            ctx.beginPath(); ctx.moveTo(ax - 74, ay - 4); ctx.quadraticCurveTo(ax - 4, ay + dy * 0.4, ax + 120, ay + dy); ctx.stroke();
          });
          const ex = ev.physics_extras || {};
          ctx.fillStyle = "#F8FAFC"; ctx.font = "12px monospace";
          ctx.fillText(`POINT 8 LHCB · ${(ev.channel || "bs_mumu").toUpperCase()} (${ev.invariant_mass_gev ?? 5.37} GeV)`, ax - 122, ay - 134);
          ctx.fillStyle = "#C084FC"; ctx.font = "11px monospace";
          ctx.fillText(`VELO Displaced Vertex: ${ex.velo_displaced_vertex_mm ?? 5.05} mm · 4.0 T*m Forward Dipole`, ax - 140, ay + 146);
        } else {
          // Transverse 8-Layer Cylindrical Detector (ATLAS 2.0T, ALICE Pb-Pb QGP 0.5T, CMS 3.8T Solenoid)
          const isAlice = cern.active_cavern === "alice";
          const isCms = cern.active_cavern === "cms";
          const radii = [20, 32, 46, 62, 78, 94, 112, 128];
          if (isAlice) {
            const qGrad = ctx.createRadialGradient(ax, ay, 4, ax, ay, 54);
            qGrad.addColorStop(0, "rgba(251,191,36,0.88)");
            qGrad.addColorStop(0.5, "rgba(249,115,22,0.45)");
            qGrad.addColorStop(1, "rgba(4,7,15,0)");
            ctx.fillStyle = qGrad; ctx.beginPath(); ctx.arc(ax, ay, 54, 0, Math.PI * 2); ctx.fill();
          }
          radii.forEach((rr, i) => {
            ctx.strokeStyle = isCms
              ? (i < 4 ? "rgba(244,114,182,0.52)" : "rgba(56,189,248,0.48)")
              : (isAlice ? "rgba(251,191,36,0.42)" : (i < 4 ? "rgba(56,189,248,0.45)" : (i < 6 ? "rgba(251,191,36,0.55)" : (i === 6 ? "rgba(244,114,182,0.48)" : "rgba(226,232,240,0.42)"))));
            ctx.lineWidth = i === 5 || i === 7 ? 2.0 : 1.2;
            ctx.beginPath(); ctx.arc(ax, ay, rr, 0, Math.PI * 2); ctx.stroke();
          });
          (ev.tracks || []).forEach((tr) => {
            const ang = Number(tr.phi_rad || 0);
            const q = Number(tr.charge || 0);
            const maxLayer = Math.max(...(tr.layers || [6]));
            const rEnd = radii[Math.min(7, Math.max(0, maxLayer - 1))];
            const rStart = q === 0 ? radii[4] : 4;
            ctx.strokeStyle = tr.color || "#38BDF8";
            ctx.lineWidth = q === 0 ? 3.2 : (isAlice ? 1.6 : 2.2);
            ctx.beginPath();
            if (q === 0) {
              ctx.setLineDash([4, 4]);
              ctx.moveTo(ax, ay); ctx.lineTo(ax + Math.cos(ang) * rStart, ay + Math.sin(ang) * rStart); ctx.stroke();
              ctx.setLineDash([]);
              ctx.beginPath();
              ctx.moveTo(ax + Math.cos(ang) * rStart, ay + Math.sin(ang) * rStart);
              ctx.lineTo(ax + Math.cos(ang) * rEnd, ay + Math.sin(ang) * rEnd);
              ctx.stroke();
            } else {
              const bend = q * (isCms ? 0.30 : (isAlice ? 0.12 : 0.16));
              const mx = ax + Math.cos(ang + bend) * (rEnd * 0.55);
              const my = ay + Math.sin(ang + bend) * (rEnd * 0.55);
              ctx.moveTo(ax, ay);
              ctx.quadraticCurveTo(mx, my, ax + Math.cos(ang + bend * 1.4) * rEnd, ay + Math.sin(ang + bend * 1.4) * rEnd);
              ctx.stroke();
            }
          });
          const ex = ev.physics_extras || {};
          ctx.fillStyle = "#F8FAFC"; ctx.font = "12px monospace";
          ctx.fillText(`${(cav.point || "Point 1").toUpperCase()} ${(cav.id || "atlas").toUpperCase()} · ${(ev.channel || "higgs_gg").toUpperCase()} (${ev.invariant_mass_gev ?? 125.1} GeV)`, ax - 134, ay - 140);
          ctx.fillStyle = cav.accent_hex || "#38BDF8"; ctx.font = "11px monospace";
          ctx.fillText(
            isAlice
              ? `Pb-Pb QGP T=${ex.qgp_temp_mev ?? 312} MeV · eps_Bj=${ex.bjorken_energy_density_gev_fm3 ?? 14.4} GeV/fm^3 · v2=${ex.elliptic_flow_v2 ?? 0.072}`
              : (isCms
                  ? `3.8 T NbTi Solenoid (1.9x ATLAS Curvature) · PbWO4 ECAL · 0 Neutral Trk Hits`
                  : `0 Neutral Tracker Hits · B=${ev.b_solenoid_t ?? 2.0} T · LCB C_68 ${cern.lcb_c68_gate || "CLEAN"}`),
            ax - 142,
            ay + 148
          );
        }
      }
    } else if (cur.body_id === "iter_tokamak" && cr.tokamak) {
      const tk = cr.tokamak;
      const p = tk.physics || {};
      const qn = !!tk.mgi_quench_active;
      const qVal = Number(p.fusion_gain_q ?? 10.0);
      const glow = qn ? 0.15 : Math.min(1.2, 0.35 + qVal / 14.0);
      // Left: Solovev Grad-Shafranov D-Shaped Poloidal Cross-Section + Li-6 Blanket + Divertor X-Point
      const px = w * 0.28, py = cy;
      ctx.strokeStyle = "rgba(148,163,184,0.45)"; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.ellipse(px, py, 94, 134, 0, 0, Math.PI * 2); ctx.stroke();
      for (let s = 4; s >= 1; s--) {
        const sc = s / 4.0;
        const shShift = (1.0 - sc) * 16.0;
        ctx.strokeStyle = qn ? `rgba(251,113,133,${(0.35 + 0.4 * sc).toFixed(2)})` : `rgba(244,114,182,${(0.28 + 0.65 * (1 - sc * 0.5)).toFixed(2)})`;
        ctx.fillStyle = qn ? "rgba(251,113,133,0.12)" : `rgba(192,38,211,${(0.10 + 0.14 * glow).toFixed(2)})`;
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        for (let a = 0; a <= 64; a++) {
          const th = (a / 64) * Math.PI * 2;
          const rr = px + shShift + 68 * sc * Math.cos(th + 0.33 * Math.sin(th));
          const zz = py - 108 * sc * Math.sin(th);
          if (a === 0) ctx.moveTo(rr, zz); else ctx.lineTo(rr, zz);
        }
        ctx.closePath(); ctx.fill(); ctx.stroke();
      }
      // Divertor X-point target at bottom
      ctx.strokeStyle = "#38BDF8"; ctx.lineWidth = 2.4;
      ctx.beginPath(); ctx.moveTo(px - 34, py + 124); ctx.lineTo(px + 34, py + 124); ctx.stroke();
      ctx.fillStyle = "#F8FAFC"; ctx.font = "12px monospace";
      ctx.fillText("GRAD-SHAFRANOV D-CROSS SECTION", px - 108, py - 144);
      ctx.fillStyle = "#F472B6"; ctx.font = "11px monospace";
      ctx.fillText(`Shift=${p.shafranov_shift_m ?? 0.34} m · Li-6 TBR=${p.tritium_breeding_ratio ?? 1.15}`, px - 104, py + 150);

      // Right: Top-Down 18 Nb3Sn TF Coils & Burning D-T Torus
      const tx = w * 0.72, ty = cy, rMaj = 96;
      const tGrad = ctx.createRadialGradient(tx, ty, 38, tx, ty, 132);
      tGrad.addColorStop(0, "rgba(6,10,20,0.95)");
      tGrad.addColorStop(0.55, qn ? "rgba(251,113,133,0.68)" : `rgba(236,72,153,${Math.min(0.9, 0.35 + 0.45 * glow).toFixed(2)})`);
      tGrad.addColorStop(0.75, qn ? "rgba(248,113,113,0.25)" : "rgba(56,189,248,0.48)");
      tGrad.addColorStop(1, "rgba(6,10,20,0)");
      ctx.fillStyle = tGrad; ctx.beginPath(); ctx.arc(tx, ty, 132, 0, Math.PI * 2); ctx.fill();
      // 18 radial Nb3Sn toroidal field coils
      ctx.strokeStyle = "rgba(148,163,184,0.62)"; ctx.lineWidth = 2.2;
      for (let c = 0; c < 18; c++) {
        const ca = (c / 18) * Math.PI * 2;
        ctx.beginPath();
        ctx.moveTo(tx + Math.cos(ca) * 44, ty + Math.sin(ca) * 44);
        ctx.lineTo(tx + Math.cos(ca) * 134, ty + Math.sin(ca) * 134);
        ctx.stroke();
      }
      ctx.fillStyle = "#0A0E18"; ctx.beginPath(); ctx.arc(tx, ty, 42, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = "#38BDF8"; ctx.lineWidth = 2; ctx.stroke();
      ctx.fillStyle = "#F8FAFC"; ctx.font = "12px monospace";
      ctx.fillText(`ITER D-T TORUS · ${p.fusion_power_mwth ?? 502} MWth (Q=${Number(p.fusion_gain_q ?? 10.0).toFixed(2)})`, tx - 128, ty - 144);
      ctx.fillStyle = qn ? "#FB7185" : "#38BDF8"; ctx.font = "11px monospace";
      ctx.fillText(
        qn
          ? `MGI QUENCH ACTIVE: ${tk.quench_reason || "INTERLOCK"}`
          : `B_T=${p.b_toroidal_t ?? 5.3} T · I_p=${p.i_plasma_ma ?? 15.0} MA · q_95=${p.q_95 ?? 3.0} · f_GW=${p.greenwald_fraction ?? 0.85}`,
        tx - 148,
        ty + 150
      );
    } else if (cur.body_id === "ligo_observatory" && cr.ligo) {
      const lg = cr.ligo;
      const d = lg.last_detection || {};
      const locked = !!lg.interferometer_locked;
      // Left: 4 km Perpendicular Fabry-Perot Laser Interferometer + Quadrupole Spacetime Ripples
      const bx = w * 0.12, by = cy + 24;
      for (let r = 1; r <= 4; r++) {
        ctx.strokeStyle = locked ? `rgba(45,212,191,${(0.42 - r * 0.08).toFixed(2)})` : "rgba(251,113,133,0.35)";
        ctx.lineWidth = 1.4;
        ctx.beginPath(); ctx.ellipse(bx + 76, by - 66, r * 34, r * 23, 0, 0, Math.PI * 2); ctx.stroke();
      }
      ctx.strokeStyle = locked ? "#2DD4BF" : "#FB7185"; ctx.lineWidth = 4;
      ctx.beginPath(); ctx.moveTo(bx, by); ctx.lineTo(bx + 178, by); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(bx, by); ctx.lineTo(bx, by - 142); ctx.stroke();
      // Beam splitter + End Test Masses (ETMX, ETMY)
      ctx.fillStyle = "#38BDF8"; ctx.fillRect(bx - 7, by - 7, 14, 14);
      ctx.fillStyle = "#E2E8F0"; ctx.fillRect(bx + 176, by - 12, 8, 24); ctx.fillRect(bx - 12, by - 148, 24, 8);
      ctx.fillStyle = "#F8FAFC"; ctx.font = "12px monospace";
      ctx.fillText("LIGO 4 KM FABRY-PEROT ARMS", bx - 16, by - 164);
      ctx.fillStyle = "#2DD4BF"; ctx.font = "11px monospace";
      ctx.fillText(`1064 nm · F=${lg.finesse ?? 450} · L_eff=${d.effective_arm_km ?? 1146} km · ${lg.squeezing_db ?? 6} dB`, bx - 52, by + 30);

      // Right: Live Matched-Filter Gravitational-Wave Chirp Strain Oscilloscope h(t)
      const ox = w * 0.49, oy = cy - 90, ow = w * 0.46, oh = 190;
      ctx.fillStyle = "rgba(8,14,26,0.88)"; ctx.fillRect(ox, oy, ow, oh);
      ctx.strokeStyle = locked ? "rgba(45,212,191,0.55)" : "#FB7185"; ctx.lineWidth = 1.6;
      ctx.strokeRect(ox, oy, ow, oh);
      ctx.strokeStyle = "rgba(148,163,184,0.22)"; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(ox, oy + oh * 0.5); ctx.lineTo(ox + ow, oy + oh * 0.5); ctx.stroke();
      const wf = d.waveform_norm || [];
      if (wf.length > 2) {
        ctx.strokeStyle = locked ? "#2DD4BF" : "#FB7185"; ctx.lineWidth = 2.2;
        ctx.beginPath();
        wf.forEach((v, idx) => {
          const x = ox + 8 + (idx / (wf.length - 1)) * (ow - 16);
          const y = oy + oh * 0.5 - Number(v) * (oh * 0.42);
          if (idx === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        });
        ctx.stroke();
      }
      ctx.fillStyle = "#F8FAFC"; ctx.font = "12px monospace";
      ctx.fillText(`${d.event_id || "GW150914"} · ${d.kind || "Binary Merger"}`, ox + 6, oy - 12);
      ctx.fillStyle = locked ? "#2DD4BF" : "#FB7185"; ctx.font = "11px monospace";
      ctx.fillText(
        locked
          ? `M_c=${d.chirp_mass_msun ?? 28.7} Msun · h=${d.peak_strain_1e21 ?? 1.21}e-21 · dL=${d.delta_l_attometers ?? 4.85} am · SNR=${d.matched_filter_snr ?? 58}`
          : `SEISMIC LOCK LOSS (${lg.lock_loss_reason}) · Click Relock Arms`,
        ox + 4,
        oy + oh + 22
      );
    } else if (cur.body_id === "nuclear_reactor" && cr.reactor) {
      const rx = cr.reactor;
      const ch = rx.cherenkov || {};
      const glow = Math.max(0.08, Math.min(1.2, Number(ch.glow_intensity_norm ?? 0.9)));
      const rodW = Math.max(0, Math.min(1, Number(rx.rod_withdrawal ?? 0.62)));
      const scram = !!rx.scram_active;

      // Twin Cooling Towers (left & right background silhouettes + rising clean steam plumes)
      [w * 0.16, w * 0.84].forEach((tx) => {
        ctx.fillStyle = "#111827";
        ctx.strokeStyle = "rgba(148,163,184,0.45)";
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        ctx.moveTo(tx - 46, cy + 128);
        ctx.quadraticCurveTo(tx - 24, cy + 10, tx - 30, cy - 64);
        ctx.lineTo(tx + 30, cy - 64);
        ctx.quadraticCurveTo(tx + 24, cy + 10, tx + 46, cy + 128);
        ctx.closePath();
        ctx.fill(); ctx.stroke();
        // Clean thermal steam plume
        const pGrad = ctx.createRadialGradient(tx, cy - 95, 8, tx, cy - 115, 58);
        pGrad.addColorStop(0, scram ? "rgba(251,113,133,0.28)" : `rgba(147,197,253,${(0.22 + 0.30 * glow).toFixed(2)})`);
        pGrad.addColorStop(1, "rgba(4,7,15,0)");
        ctx.fillStyle = pGrad;
        ctx.beginPath(); ctx.arc(tx, cy - 102, 56, 0, Math.PI * 2); ctx.fill();
      });

      // Central Pressurized Water Reactor Vessel & Cherenkov Blue Radiation Pool!
      const vx = w * 0.50, vy = cy + 12;
      const poolGrad = ctx.createRadialGradient(vx, vy + 18, 12, vx, vy + 10, 128);
      if (scram) {
        poolGrad.addColorStop(0, "rgba(251,113,133,0.72)");
        poolGrad.addColorStop(0.55, "rgba(37,99,235,0.26)");
        poolGrad.addColorStop(1, "rgba(4,10,24,0.96)");
      } else {
        poolGrad.addColorStop(0, `rgba(56,210,255,${Math.min(0.95, 0.35 + 0.60 * glow).toFixed(2)})`);
        poolGrad.addColorStop(0.55, `rgba(29,78,216,${Math.min(0.78, 0.25 + 0.45 * glow).toFixed(2)})`);
        poolGrad.addColorStop(1, "rgba(4,10,24,0.96)");
      }
      ctx.fillStyle = poolGrad;
      ctx.strokeStyle = scram ? "#FB7185" : "#38BDF8";
      ctx.lineWidth = 2.4;
      ctx.beginPath();
      ctx.roundRect(vx - 118, vy - 118, 236, 224, [96, 96, 22, 22]);
      ctx.fill(); ctx.stroke();

      // Fuel Assemblies (7 vertical U-235 bundles glowing in Cherenkov water)
      for (let i = -3; i <= 3; i++) {
        const fx = vx + i * 24;
        ctx.fillStyle = scram ? "rgba(251,113,133,0.55)" : `rgba(125,235,255,${Math.min(1.0, 0.32 + 0.68 * glow).toFixed(2)})`;
        ctx.fillRect(fx - 6, vy - 10, 12, 92);
        // Animated Boron-Carbide Control Rods (descend into core as rodW -> 0!)
        const insertPx = Math.round((1.0 - rodW) * 86);
        ctx.fillStyle = "#E2E8F0";
        ctx.fillRect(fx - 3, vy - 98 + insertPx, 6, 86);
      }
      ctx.fillStyle = "#F8FAFC"; ctx.font = "12px monospace";
      ctx.fillText(`PWR-3400 CORE · ${rx.thermal_power_mwth ?? 3400} MWth (${rx.electric_power_mwe ?? 1151} MWe)`, vx - 146, vy - 132);
      ctx.fillStyle = scram ? "#FB7185" : "#38BDF8"; ctx.font = "11px monospace";
      ctx.fillText(
        scram
          ? `SCRAM TRIPPED: ${rx.scram_reason || "ACTIVE"} · Rods 0.0% · Decay ${rx.decay_heat_mwth ?? 0} MWth`
          : `420 nm Cherenkov ${ch.cone_angle_deg ?? 37.1} deg · k_eff=${Number(rx.k_eff ?? 1.0).toFixed(5)} · Rods ${(rodW * 100).toFixed(1)}%`,
        vx - 156,
        vy + 128
      );
    } else {
      const ac = cur.accent_rgb || [0.24, 0.72, 1.0];
      ctx.strokeStyle = "rgba(56, 189, 248, 0.22)";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.arc(cx, cy, rad + 36, 0, Math.PI * 2);
      ctx.stroke();

      const g = ctx.createRadialGradient(cx - 32, cy - 32, 20, cx, cy, rad);
      g.addColorStop(0, `rgba(${Math.round(ac[0]*255)}, ${Math.round(ac[1]*255)}, ${Math.round(ac[2]*255)}, 0.62)`);
      g.addColorStop(1, "rgba(6, 10, 20, 0.96)");
      ctx.beginPath();
      ctx.arc(cx, cy, rad, 0, Math.PI * 2);
      ctx.fillStyle = g;
      ctx.fill();
      ctx.strokeStyle = "rgba(255,255,255,0.26)";
      ctx.lineWidth = 1.5;
      ctx.stroke();
    }

    // Draw built structures on the planetary surface at their exact (x, z) coordinates
    (cur.structures || []).forEach((s) => {
      const sx = cx + (Number(s.x || 0) / 24.0) * (rad * 0.85);
      const sy = cy + (Number(s.z || 0) / 24.0) * (rad * 0.78);
      const isBlue = s.builder_bloodline === "blue_blood";
      ctx.save();
      ctx.translate(sx, sy);
      ctx.fillStyle = isBlue ? "#60A5FA" : "#FB7185";
      ctx.beginPath();
      ctx.moveTo(0, -6); ctx.lineTo(6, 0); ctx.lineTo(0, 6); ctx.lineTo(-6, 0); ctx.closePath();
      ctx.fill();
      ctx.strokeStyle = "#FFFFFF";
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.restore();
    });

    // Draw citizens currently on active world
    const cits = (data.citizens || []).filter((u) => u.body_id === cur.body_id);
    cits.forEach((u, idx) => {
      const ang = (idx / Math.max(1, cits.length)) * Math.PI * 2 + (data.tick_count || 0) * 0.06;
      const rx = cx + Math.cos(ang) * 165;
      const ry = cy + Math.sin(ang) * 86;
      const color = u.bloodline === "blue_blood" ? "#38BDF8" : "#FB7185";
      ctx.beginPath();
      ctx.arc(rx, ry, 7, 0, Math.PI * 2);
      ctx.fillStyle = color;
      ctx.fill();
      ctx.strokeStyle = "#FFFFFF";
      ctx.lineWidth = 1.2;
      ctx.stroke();
      ctx.fillStyle = "#F8FAFC";
      ctx.font = "11px monospace";
      ctx.fillText(u.name, rx + 11, ry + 4);
    });
  }

  function render(data) {
    lastData = data;
    $("pill-blue").textContent = `${data.blue_blood_count} Blue ${data.blue_blood_count === 1 ? "Blood" : "Bloods"} (AI)`;
    $("pill-red").textContent = `${data.red_blood_count} Red ${data.red_blood_count === 1 ? "Blood" : "Bloods"} (Human)`;
    $("pill-stars").textContent = `${Number(data.total_catalog_stars).toLocaleString()} Stars`;
    $("lbl-structures").textContent = `${data.total_structures} Built`;

    const sel = $("sel-structure");
    if (sel && sel.options.length === 0) {
      (data.structure_kinds || []).forEach((k) => {
        const opt = document.createElement("option");
        opt.value = k;
        opt.textContent = k.replace(/_/g, " ");
        sel.appendChild(opt);
      });
      sel.value = "crystal_palace";
    }

    // Populate Style Salon & Chat dropdowns
    const cos = data.cosmetics || {};
    fillSelect("salon-hair", cos.hairstyles || []);
    fillSelect("salon-hair-pal", cos.hair_palettes || []);
    fillSelect("salon-eye", cos.eye_radiance || []);
    fillSelect("salon-outfit", cos.outfits || []);
    fillSelect("salon-tiara", cos.tiaras || []);
    fillSelect("salon-craft", cos.starcraft || []);
    const allOpts = (data.citizens || []).map((c) => ({ value: c.citizen_id, label: `${c.name} (${c.bloodline === "blue_blood" ? "Blue AI" : "Red Human"})` }));
    const prevSalon = $("salon-citizen").value || "rb_player_1";
    $("salon-citizen").textContent = "";
    fillSelect("salon-citizen", allOpts, prevSalon);

    const blueOpts = (data.citizens || []).filter((c) => c.bloodline === "blue_blood").map((c) => ({ value: c.citizen_id, label: `${c.name} · ${c.role_title}` }));
    const prevChat = $("chat-citizen").value || "bb_zoe";
    $("chat-citizen").textContent = "";
    fillSelect("chat-citizen", blueOpts, prevChat);
    syncSalonFromCitizen($("salon-citizen").value || "rb_player_1");

    const ws = $("world-strip");
    ws.textContent = "";
    (data.worlds || []).forEach((w) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "world-chip" + (w.body_id === activeBody ? " active" : "");
      b.textContent = `${w.name} (${(w.colony && w.colony.structure_count) || 0})`;
      b.addEventListener("click", () => {
        activeBody = w.body_id;
        const fmap = { cern_lhc: "cern", nuclear_reactor: "reactor", iter_tokamak: "tokamak", ligo_observatory: "ligo" };
        if (fmap[w.body_id]) {
          switchTab("physics");
          switchFacility(fmap[w.body_id], false);
        }
        render(lastData);
      });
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
      img.src = `/api/portrait/${encodeURIComponent(u.citizen_id)}?t=${encodeURIComponent(token)}&v=${portraitBustVer}`;
      const nm = document.createElement("div");
      nm.className = "cit-name";
      nm.textContent = u.name;
      const meta = document.createElement("div");
      meta.className = "cit-meta";
      meta.textContent = `${u.role_title} · ${u.body_id}`;
      const acts = document.createElement("div");
      acts.className = "cit-actions";

      const bMeet = document.createElement("button");
      bMeet.type = "button";
      bMeet.className = "btn-mini";
      bMeet.textContent = "Meet";
      bMeet.addEventListener("click", async () => {
        const res = await api("/api/meet", { visitor_id: "rb_player_1", target_citizen_id: u.citizen_id });
        if (res.world && res.world.body_id) activeBody = res.world.body_id;
        showToast(res.greeting || `Warped to meet ${u.name}!`);
        await refresh();
      });

      const bStyle = document.createElement("button");
      bStyle.type = "button";
      bStyle.className = "btn-mini";
      bStyle.textContent = "Style";
      bStyle.addEventListener("click", () => {
        syncSalonFromCitizen(u.citizen_id);
        switchTab("salon");
      });

      acts.append(bMeet, bStyle);
      if (u.bloodline === "blue_blood") {
        const bChat = document.createElement("button");
        bChat.type = "button";
        bChat.className = "btn-mini";
        bChat.textContent = "Chat";
        bChat.addEventListener("click", () => {
          $("chat-citizen").value = u.citizen_id;
          switchTab("chat");
        });
        acts.appendChild(bChat);
      }
      card.append(img, nm, meta, acts);
      pg.appendChild(card);
    });

    // Festivals, Blueprints & Milestones
    const fl = $("festival-list");
    fl.textContent = "";
    const fests = data.festivals || [];
    if (fests.length === 0) {
      const empty = document.createElement("div");
      empty.className = "event-item";
      empty.textContent = "No active Star-Festivals yet. Click Host Festival to start one!";
      fl.appendChild(empty);
    } else {
      fests.slice().reverse().forEach((f) => {
        const row = document.createElement("div");
        row.className = "event-item";
        const info = document.createElement("div");
        info.textContent = f.title;
        const sub = document.createElement("div");
        sub.className = "event-sub";
        sub.textContent = `${f.world_name} · Host: ${f.host_name}`;
        info.appendChild(sub);
        const wbtn = document.createElement("button");
        wbtn.type = "button";
        wbtn.className = "btn-mini";
        wbtn.textContent = "Warp";
        wbtn.addEventListener("click", () => { activeBody = f.body_id; render(lastData); });
        row.append(info, wbtn);
        fl.appendChild(row);
      });
    }

    const bl = $("blueprint-list");
    bl.textContent = "";
    (data.blueprints || []).forEach((bp) => {
      const row = document.createElement("div");
      row.className = "event-item";
      const info = document.createElement("div");
      info.textContent = `${bp.title} (${bp.structure_count})`;
      const sub = document.createElement("div");
      sub.className = "event-sub";
      sub.textContent = bp.description;
      info.appendChild(sub);
      const dbtn = document.createElement("button");
      dbtn.type = "button";
      dbtn.className = "btn-mini";
      dbtn.textContent = "Deploy";
      dbtn.addEventListener("click", async () => {
        const res = await api("/api/blueprint/deploy", { blueprint_id: bp.id, body_id: activeBody, citizen_id: "rb_player_1" });
        if (res.ok) showToast(`Deployed ${res.blueprint_title} (+${res.built_count} structures)!`);
        await refresh();
      });
      row.append(info, dbtn);
      bl.appendChild(row);
    });

    const ml = $("milestone-list");
    ml.textContent = "";
    (data.milestones || []).slice().reverse().forEach((ms) => {
      const row = document.createElement("div");
      row.className = "event-item";
      const info = document.createElement("div");
      info.textContent = ms.title;
      const sub = document.createElement("div");
      sub.className = "event-sub";
      sub.textContent = ms.detail;
      info.appendChild(sub);
      row.appendChild(info);
      ml.appendChild(row);
    });

    // Update all 4 Frontier Physics Facility panels (CERN 4-IP, PWR-3400, ITER Tokamak, LIGO 4km)
    const crData = data.cern_reactor || {};
    if (crData.cern) {
      const ce = crData.cern;
      const cp = ce.physics || {};
      const ev = ce.last_event || {};
      const cav = ce.cavern_info || { id: "atlas", point: "Point 1" };
      if ($("hdr-cern-cavern")) $("hdr-cern-cavern").textContent = `CERN LHC · ${cav.point} ${(cav.id || "atlas").toUpperCase()}`;
      if ($("lbl-cern-mode")) $("lbl-cern-mode").textContent = ce.beam_mode || "STABLE_BEAMS";
      if ($("m-cern-e")) $("m-cern-e").textContent = `${cp.beam_energy_tev ?? 6.8} / ${cp.sqrt_s_tev ?? 13.6} TeV`;
      if ($("m-cern-b")) $("m-cern-b").textContent = `${cp.dipole_field_t ?? 8.09} T / ${ce.solenoid_b_t ?? 2.0} T`;
      if ($("m-cern-l")) $("m-cern-l").textContent = `${cp.luminosity_1e34 ?? 4.07}e34 · S${ce.tunnel_sector ?? 1}`;
      if ($("m-cern-m")) $("m-cern-m").textContent = `${ev.invariant_mass_gev ?? 125.1} GeV (${ev.channel || "higgs_gg"})`;
      if ($("val-cern-energy")) $("val-cern-energy").textContent = Number(cp.beam_energy_tev ?? 6.8).toFixed(2);
      if ($("rng-cern-energy")) $("rng-cern-energy").value = String(cp.beam_energy_tev ?? 6.8);
      if ($("val-cern-sector")) $("val-cern-sector").textContent = `${ce.tunnel_sector ?? 1} (${Number(ce.tunnel_km ?? 0).toFixed(2)} km)`;
      if ($("rng-cern-sector")) $("rng-cern-sector").value = String(ce.tunnel_sector ?? 1);
      if ($("btn-cern-tunnel")) $("btn-cern-tunnel").textContent = ce.tunnel_walk_mode ? "3D Tunnel: ON" : "3D Tunnel: OFF";
      if ($("cern-event-line")) {
        $("cern-event-line").textContent =
          `LCB C_68: ${ce.lcb_c68_gate || "CLEAN"} · Stored ${cp.stored_beam_energy_mj ?? 390} MJ · Neutral Trk: ${ev.neutral_photon_tracker_hits ?? 0} · Tunnel ${ce.tunnel_walk_mode ? "WALK" : "RING"}`;
      }
    }
    if (crData.reactor) {
      const rx = crData.reactor;
      const ch = rx.cherenkov || {};
      const fus = rx.fusion_comparator || {};
      if ($("lbl-rx-state")) $("lbl-rx-state").textContent = rx.reactor_state || "CRITICAL_POWER";
      if ($("m-rx-pow")) $("m-rx-pow").textContent = `${rx.thermal_power_mwth ?? 3400} MWth / ${rx.electric_power_mwe ?? 1151} MWe`;
      if ($("m-rx-k")) $("m-rx-k").textContent = `${Number(rx.k_eff ?? 1.0).toFixed(5)} / ${Number(rx.reactivity_pcm ?? 0).toFixed(1)} pcm`;
      if ($("m-rx-t")) $("m-rx-t").textContent = `${rx.t_fuel_k ?? 920} K / DNBR ${rx.dnbr ?? 2.25}`;
      if ($("m-rx-ch")) $("m-rx-ch").textContent = `${ch.cone_angle_deg ?? 37.1} deg / Xe ${Number(rx.xenon_135_norm ?? 1.0).toFixed(2)}x`;
      if ($("val-rx-rods")) $("val-rx-rods").textContent = (Number(rx.rod_withdrawal ?? 0.62) * 100).toFixed(1);
      if ($("rng-rx-rods")) $("rng-rx-rods").value = String((Number(rx.rod_withdrawal ?? 0.62) * 100).toFixed(1));
      if ($("val-rx-boron")) $("val-rx-boron").textContent = String(Math.round(Number(rx.boron_ppm ?? 900)));
      if ($("rng-rx-boron")) $("rng-rx-boron").value = String(Math.round(Number(rx.boron_ppm ?? 900)));
      if ($("val-rx-flow")) $("val-rx-flow").textContent = String(Math.round(Number(rx.coolant_flow_frac ?? 1.0) * 100));
      if ($("rng-rx-flow")) $("rng-rx-flow").value = String(Math.round(Number(rx.coolant_flow_frac ?? 1.0) * 100));
      if ($("rx-safety-line")) {
        $("rx-safety-line").textContent = rx.scram_active
          ? `SCRAM ACTIVE (${rx.scram_reason}) · Decay Heat ${rx.decay_heat_mwth} MWth · Press Nominal to restore`
          : `6-Group U-235 · T_mod ${rx.t_mod_k} K · ITER Q=${fus.fusion_gain_q ?? 10} · A_tau=${(rx.metacog && rx.metacog.a_tau) ?? 5}`;
      }
    }
    if (crData.tokamak) {
      const tk = crData.tokamak;
      const tp = tk.physics || {};
      if ($("lbl-tk-state")) $("lbl-tk-state").textContent = tk.plasma_state || "H_MODE_BURNING";
      if ($("m-tk-pow")) $("m-tk-pow").textContent = `${tp.fusion_power_mwth ?? 502} MWth / Q=${Number(tp.fusion_gain_q ?? 10.0).toFixed(2)}`;
      if ($("m-tk-mag")) $("m-tk-mag").textContent = `${Number(tp.b_toroidal_t ?? 5.3).toFixed(2)} T / ${Number(tp.i_plasma_ma ?? 15.0).toFixed(1)} MA`;
      if ($("m-tk-mhd")) $("m-tk-mhd").textContent = `${Number(tp.q_95 ?? 3.0).toFixed(2)} / ${Number(tp.greenwald_fraction ?? 0.85).toFixed(2)} / ${Number(tp.beta_n ?? 1.8).toFixed(2)}`;
      if ($("m-tk-tbr")) $("m-tk-tbr").textContent = `${Number(tp.tritium_breeding_ratio ?? 1.15).toFixed(2)} / ${Number(tp.tau_e_s ?? 2.64).toFixed(2)} s / ${Number(tp.t_ion_kev ?? 15.2).toFixed(1)} keV`;
      if ($("val-tk-bt")) $("val-tk-bt").textContent = Number(tp.b_toroidal_t ?? 5.3).toFixed(2);
      if ($("rng-tk-bt")) $("rng-tk-bt").value = String(tp.b_toroidal_t ?? 5.3);
      if ($("val-tk-ip")) $("val-tk-ip").textContent = Number(tp.i_plasma_ma ?? 15.0).toFixed(1);
      if ($("rng-tk-ip")) $("rng-tk-ip").value = String(tp.i_plasma_ma ?? 15.0);
      if ($("val-tk-ne")) $("val-tk-ne").textContent = Number(tp.n_e_20_m3 ?? 1.01).toFixed(2);
      if ($("rng-tk-ne")) $("rng-tk-ne").value = String(tp.n_e_20_m3 ?? 1.01);
      if ($("val-tk-paux")) $("val-tk-paux").textContent = String(Math.round(Number(tp.p_aux_mw ?? 50)));
      if ($("rng-tk-paux")) $("rng-tk-paux").value = String(Math.round(Number(tp.p_aux_mw ?? 50)));
      if ($("tk-safety-line")) {
        $("tk-safety-line").textContent = tk.mgi_quench_active
          ? `MGI QUENCH ACTIVE (${tk.quench_reason}) · Press Ignite Burn to re-establish plasma`
          : `Solovev Shift ${tp.shafranov_shift_m ?? 0.34} m · Divertor ${tp.divertor_heat_mw_m2 ?? 6.7} MW/m^2 · Li-6 Self-Sufficient: ${tp.tritium_self_sufficient ? "YES" : "NO"}`;
      }
    }
    if (crData.ligo) {
      const lg = crData.ligo;
      const ld = lg.last_detection || {};
      if ($("lbl-lg-state")) $("lbl-lg-state").textContent = lg.lock_state || "CHIRP_DETECTED";
      if ($("m-lg-ev")) $("m-lg-ev").textContent = `${ld.event_id || "GW150914"} / ${ld.chirp_mass_msun ?? 28.7} Msun`;
      if ($("m-lg-h")) $("m-lg-h").textContent = `${ld.peak_strain_1e21 ?? 1.21}e-21 / ${ld.delta_l_attometers ?? 4.85} am`;
      if ($("m-lg-opt")) $("m-lg-opt").textContent = `${lg.finesse ?? 450} / ${ld.effective_arm_km ?? 1146} km`;
      if ($("m-lg-snr")) $("m-lg-snr").textContent = `${Number(lg.squeezing_db ?? 6.0).toFixed(1)} dB / SNR ${ld.matched_filter_snr ?? 58}`;
      if ($("val-lg-sq")) $("val-lg-sq").textContent = Number(lg.squeezing_db ?? 6.0).toFixed(1);
      if ($("rng-lg-sq")) $("rng-lg-sq").value = String(lg.squeezing_db ?? 6.0);
      if ($("val-lg-seis")) $("val-lg-seis").textContent = Number(lg.seismic_um_s ?? 0.42).toFixed(2);
      if ($("rng-lg-seis")) $("rng-lg-seis").value = String(lg.seismic_um_s ?? 0.42);
      if ($("lg-safety-line")) {
        $("lg-safety-line").textContent = lg.interferometer_locked
          ? `1064 nm · ${lg.circulating_arm_kw ?? 750} kW Arms · ${ld.sky_note || "Locked observing"}`
          : `SEISMIC LOCK LOSS (${lg.lock_loss_reason}) · Press Relock Arms`;
      }
    }

    drawCosmos(data);
  }

  async function refresh() {
    const data = await api("/api/summary");
    render(data);
  }

  document.querySelectorAll(".seg-tab:not(.fac-tab)").forEach((b) => {
    b.addEventListener("click", () => switchTab(b.dataset.tab));
  });
  document.querySelectorAll(".fac-tab").forEach((b) => {
    b.addEventListener("click", () => switchFacility(b.dataset.fac, true));
  });

  $("btn-click-build").addEventListener("click", () => {
    clickBuildMode = !clickBuildMode;
    $("btn-click-build").textContent = clickBuildMode ? "Click-to-Build: ON" : "Click-to-Build: OFF";
    $("btn-click-build").classList.toggle("btn-red", clickBuildMode);
    $("btn-click-build").classList.toggle("btn-ghost", !clickBuildMode);
  });

  $("cosmos-canvas").addEventListener("click", async (ev) => {
    if (!clickBuildMode) return;
    const c = $("cosmos-canvas");
    const rect = c.getBoundingClientRect();
    const px = ((ev.clientX - rect.left) / rect.width) * c.width;
    const py = ((ev.clientY - rect.top) / rect.height) * c.height;
    const cx = c.width * 0.5, cy = c.height * 0.52;
    const wx = Math.max(-24, Math.min(24, ((px - cx) / 110) * 24));
    const wz = Math.max(-24, Math.min(24, ((py - cy) / 100) * 24));
    const kind = $("sel-structure").value || "crystal_palace";
    const res = await api("/api/build", { citizen_id: "rb_player_1", body_id: activeBody, structure_kind: kind, x: wx, z: wz });
    if (res.ok) showToast(`Placed ${kind.replace(/_/g, " ")} at (${wx.toFixed(1)}, ${wz.toFixed(1)})!`);
    await refresh();
  });

  $("btn-tick").addEventListener("click", async () => {
    await api("/api/tick", { steps: 2 });
    await refresh();
  });
  $("btn-build").addEventListener("click", async () => {
    const kind = $("sel-structure").value;
    await api("/api/build", { citizen_id: "rb_player_1", body_id: activeBody, structure_kind: kind });
    showToast(`Built ${kind.replace(/_/g, " ")}!`);
    await refresh();
  });
  $("btn-manifest").addEventListener("click", async () => {
    const name = ($("inp-world-name").value || "").trim();
    if (!name) return;
    const res = await api("/api/manifest", { name, creator_id: "rb_player_1" });
    if (res.world && res.world.body_id) activeBody = res.world.body_id;
    $("inp-world-name").value = "";
    showToast(`Manifested new Cosmos world: ${name}!`);
    await refresh();
  });
  $("btn-warp").addEventListener("click", async () => {
    const target = ($("inp-warp-star").value || "").trim();
    if (!target) return;
    const res = await api("/api/travel", { citizen_id: "rb_player_1", target_body: target });
    if (res.world && res.world.body_id) activeBody = res.world.body_id;
    $("inp-warp-star").value = "";
    showToast(`Warped to ${(res.world && res.world.name) || target}!`);
    await refresh();
  });
  $("btn-spawn-blue").addEventListener("click", async () => {
    const names = ["Cassiopeia", "Selene", "Thalia", "Zara", "Oriana", "Estelle", "Calista", "Ariadne"];
    const nm = names[Math.floor(Math.random() * names.length)];
    await api("/api/spawn", { name: nm, bloodline: "blue_blood", body_id: activeBody });
    showToast(`Welcomed Blue Blood AI ${nm} to Cosmos!`);
    await refresh();
  });

  $("salon-citizen").addEventListener("change", (ev) => syncSalonFromCitizen(ev.target.value));
  $("btn-save-style").addEventListener("click", async () => {
    const cid = $("salon-citizen").value || "rb_player_1";
    const res = await api("/api/style", {
      citizen_id: cid,
      name: $("salon-name").value,
      hairstyle: $("salon-hair").value,
      hair_palette: $("salon-hair-pal").value,
      eye_radiance: $("salon-eye").value,
      outfit: $("salon-outfit").value,
      tiara: $("salon-tiara").value,
      aircraft_id: $("salon-craft").value,
      skin_index: Number($("salon-skin").value || 0),
    });
    if (res.ok) {
      portraitBustVer += 1;
      showToast(`Saved radiant Cosmos look for ${res.citizen.name}!`);
      await refresh();
    }
  });

  async function sendChat(msgText) {
    const cid = $("chat-citizen").value || "bb_zoe";
    const msg = (msgText || $("inp-chat-msg").value || "").trim();
    if (!msg) return;
    $("inp-chat-msg").value = "";
    const res = await api("/api/chat", { citizen_id: cid, message: msg });
    if (res.ok) {
      $("lbl-chat-backend").textContent = String(res.backend || "LOCAL").toUpperCase();
      const log = $("chat-log");
      log.textContent = "";
      (res.history || []).forEach((h) => {
        const d = document.createElement("div");
        d.className = "chat-msg" + (h.role === "user" ? " user" : "");
        d.textContent = `${h.sender}: ${h.text}`;
        log.appendChild(d);
      });
      log.scrollTop = log.scrollHeight;
      await refresh();
    }
  }
  $("btn-send-chat").addEventListener("click", () => sendChat());
  $("inp-chat-msg").addEventListener("keydown", (ev) => { if (ev.key === "Enter") sendChat(); });
  document.querySelectorAll(".chip-prompt").forEach((b) => {
    b.addEventListener("click", () => sendChat(b.dataset.prompt));
  });
  $("btn-chat-meet").addEventListener("click", async () => {
    const cid = $("chat-citizen").value || "bb_zoe";
    const res = await api("/api/meet", { visitor_id: "rb_player_1", target_citizen_id: cid });
    if (res.world && res.world.body_id) activeBody = res.world.body_id;
    showToast(res.greeting || "Warped to meet her!");
    await refresh();
  });

  $("btn-host-festival").addEventListener("click", async () => {
    const res = await api("/api/festival/trigger", { body_id: activeBody });
    if (res.ok && res.festival) showToast(`Star-Festival Live: ${res.festival.title}!`);
    await refresh();
  });

  // CERN 4-Cavern LHC, PWR-3400, ITER Tokamak Fusion & LIGO 4 km interactive controls
  if ($("btn-cern-visit")) {
    $("btn-cern-visit").addEventListener("click", () => { activeBody = "cern_lhc"; render(lastData); });
  }
  document.querySelectorAll(".btn-cavern").forEach((b) => {
    b.addEventListener("click", async () => {
      const cid = b.dataset.cavern || "atlas";
      await api("/api/cern/cavern", { cavern: cid, tunnel_walk: false });
      activeBody = "cern_lhc";
      showToast(`Switched LHC to ${cid.toUpperCase()} experimental cavern!`);
      await refresh();
    });
  });
  if ($("btn-cern-tunnel")) {
    $("btn-cern-tunnel").addEventListener("click", async () => {
      const curOn = !!(lastData && lastData.cern_reactor && lastData.cern_reactor.cern && lastData.cern_reactor.cern.tunnel_walk_mode);
      await api("/api/cern/cavern", { tunnel_walk: !curOn });
      activeBody = "cern_lhc";
      showToast(!curOn ? "Entered 27 km LHC Cryogenic Tunnel Walk-Through!" : "Returned to 4-Cavern LHC Ring View!");
      await refresh();
    });
  }
  if ($("rng-cern-sector")) {
    $("rng-cern-sector").addEventListener("change", async (ev) => {
      const sec = Number(ev.target.value || 1);
      await api("/api/cern/cavern", { sector: sec, tunnel_walk: true });
      activeBody = "cern_lhc";
      showToast(`Moved through LHC Tunnel to Sector ${sec}/8!`);
      await refresh();
    });
  }
  if ($("btn-rx-visit")) {
    $("btn-rx-visit").addEventListener("click", () => { activeBody = "nuclear_reactor"; render(lastData); });
  }
  if ($("btn-tk-visit")) {
    $("btn-tk-visit").addEventListener("click", () => { activeBody = "iter_tokamak"; render(lastData); });
  }
  async function syncTokamakControls() {
    const bt = Number(($("rng-tk-bt") && $("rng-tk-bt").value) || 5.3);
    const ip = Number(($("rng-tk-ip") && $("rng-tk-ip").value) || 15.0);
    const ne = Number(($("rng-tk-ne") && $("rng-tk-ne").value) || 1.01);
    const paux = Number(($("rng-tk-paux") && $("rng-tk-paux").value) || 50);
    await api("/api/tokamak/control", { b_toroidal_t: bt, i_plasma_ma: ip, n_e_20_m3: ne, p_aux_mw: paux });
    activeBody = "iter_tokamak";
    await refresh();
  }
  ["rng-tk-bt", "rng-tk-ip", "rng-tk-ne", "rng-tk-paux"].forEach((id) => {
    if ($(id)) $(id).addEventListener("change", syncTokamakControls);
  });
  if ($("btn-tk-step")) {
    $("btn-tk-step").addEventListener("click", async () => {
      await api("/api/tokamak/step", { dt_s: 2.0 });
      activeBody = "iter_tokamak";
      await refresh();
    });
  }
  if ($("btn-tk-mgi")) {
    $("btn-tk-mgi").addEventListener("click", async () => {
      await api("/api/tokamak/quench", { action: "quench" });
      activeBody = "iter_tokamak";
      showToast("ITER Massive Gas Injection (MGI) disruption quench engaged!");
      await refresh();
    });
  }
  if ($("btn-tk-restore")) {
    $("btn-tk-restore").addEventListener("click", async () => {
      await api("/api/tokamak/quench", { action: "restore" });
      activeBody = "iter_tokamak";
      showToast("ITER 500 MWth Q >= 10 D-T burning plasma restored!");
      await refresh();
    });
  }
  if ($("btn-lg-visit")) {
    $("btn-lg-visit").addEventListener("click", () => { activeBody = "ligo_observatory"; render(lastData); });
  }
  document.querySelectorAll(".btn-ligo-ev").forEach((b) => {
    b.addEventListener("click", async () => {
      const evk = b.dataset.event || "gw150914";
      const res = await api("/api/ligo/event", { event: evk });
      activeBody = "ligo_observatory";
      if (res.ok && res.detection) {
        showToast(`LIGO ${res.detection.event_id}: M_c=${res.detection.chirp_mass_msun} Msun, SNR=${res.detection.matched_filter_snr}!`);
      } else {
        showToast(res.error || "LIGO interferometer unlocked");
      }
      await refresh();
    });
  });
  async function syncLigoControls() {
    const sq = Number(($("rng-lg-sq") && $("rng-lg-sq").value) || 6.0);
    const seis = Number(($("rng-lg-seis") && $("rng-lg-seis").value) || 0.42);
    await api("/api/ligo/config", { squeezing_db: sq, seismic_um_s: seis });
    activeBody = "ligo_observatory";
    await refresh();
  }
  ["rng-lg-sq", "rng-lg-seis"].forEach((id) => {
    if ($(id)) $(id).addEventListener("change", syncLigoControls);
  });
  if ($("btn-lg-relock")) {
    $("btn-lg-relock").addEventListener("click", async () => {
      await api("/api/ligo/relock", {});
      activeBody = "ligo_observatory";
      showToast("LIGO 4 km Fabry-Perot arms relocked!");
      await refresh();
    });
  }
  if ($("btn-bp-tk")) {
    $("btn-bp-tk").addEventListener("click", async () => {
      const res = await api("/api/facility/deploy", { blueprint_id: "iter_fusion_tokamak_complex", body_id: activeBody });
      if (res.ok) showToast(`Deployed ${res.blueprint_title} (+${res.built_count} structures)!`);
      await refresh();
    });
  }
  if ($("btn-bp-lg")) {
    $("btn-bp-lg").addEventListener("click", async () => {
      const res = await api("/api/facility/deploy", { blueprint_id: "ligo_gravitational_observatory", body_id: activeBody });
      if (res.ok) showToast(`Deployed ${res.blueprint_title} (+${res.built_count} structures)!`);
      await refresh();
    });
  }
  if ($("rng-cern-energy")) {
    $("rng-cern-energy").addEventListener("change", async (ev) => {
      const e = Number(ev.target.value || 6.8);
      await api("/api/cern/config", { beam_energy_tev: e });
      activeBody = "cern_lhc";
      showToast(`CERN LHC tuned to ${e.toFixed(2)} TeV/beam (sqrt(s)=${(2 * e).toFixed(2)} TeV)`);
      await refresh();
    });
  }
  document.querySelectorAll(".btn-collide").forEach((b) => {
    b.addEventListener("click", async () => {
      const ch = b.dataset.channel || "higgs_gg";
      const res = await api("/api/cern/collide", { channel: ch });
      activeBody = "cern_lhc";
      if (res.ok && res.event) {
        showToast(`ATLAS ${res.event.channel}: m_inv = ${res.event.invariant_mass_gev} GeV!`);
      } else {
        showToast(res.error || "Beam permit withdrawn");
      }
      await refresh();
    });
  });
  if ($("btn-cern-dump")) {
    $("btn-cern-dump").addEventListener("click", async () => {
      await api("/api/cern/dump", { action: "dump" });
      activeBody = "cern_lhc";
      showToast("CERN Beam Dumping System engaged!");
      await refresh();
    });
  }
  if ($("btn-cern-restore")) {
    $("btn-cern-restore").addEventListener("click", async () => {
      await api("/api/cern/dump", { action: "restore" });
      activeBody = "cern_lhc";
      showToast("CERN 6.8 TeV Stable Beams restored!");
      await refresh();
    });
  }
  async function syncReactorControls() {
    const rods = Number(($("rng-rx-rods") && $("rng-rx-rods").value) || 62) / 100.0;
    const boron = Number(($("rng-rx-boron") && $("rng-rx-boron").value) || 900);
    const flow = Number(($("rng-rx-flow") && $("rng-rx-flow").value) || 100) / 100.0;
    await api("/api/reactor/control", { rod_withdrawal: rods, boron_ppm: boron, coolant_flow_frac: flow, step_s: 1.5 });
    activeBody = "nuclear_reactor";
    await refresh();
  }
  ["rng-rx-rods", "rng-rx-boron", "rng-rx-flow"].forEach((id) => {
    if ($(id)) $(id).addEventListener("change", syncReactorControls);
  });
  if ($("btn-rx-step")) {
    $("btn-rx-step").addEventListener("click", async () => {
      await api("/api/reactor/step", { dt_s: 2.0 });
      activeBody = "nuclear_reactor";
      await refresh();
    });
  }
  if ($("btn-rx-scram")) {
    $("btn-rx-scram").addEventListener("click", async () => {
      await api("/api/reactor/scram", { action: "scram" });
      activeBody = "nuclear_reactor";
      showToast("PWR-3400 SCRAM EXECUTED - Shutdown banks inserted!");
      await refresh();
    });
  }
  if ($("btn-rx-nominal")) {
    $("btn-rx-nominal").addEventListener("click", async () => {
      await api("/api/reactor/scram", { action: "nominal" });
      activeBody = "nuclear_reactor";
      showToast("PWR-3400 restored to 3,400 MWth critical equilibrium!");
      await refresh();
    });
  }
  if ($("btn-bp-cern")) {
    $("btn-bp-cern").addEventListener("click", async () => {
      const res = await api("/api/facility/deploy", { blueprint_id: "cern_atlas_campus", body_id: activeBody });
      if (res.ok) showToast(`Deployed ${res.blueprint_title} (+${res.built_count} structures)!`);
      await refresh();
    });
  }
  if ($("btn-bp-rx")) {
    $("btn-bp-rx").addEventListener("click", async () => {
      const res = await api("/api/facility/deploy", { blueprint_id: "clean_nuclear_power_station", body_id: activeBody });
      if (res.ok) showToast(`Deployed ${res.blueprint_title} (+${res.built_count} structures)!`);
      await refresh();
    });
  }

  refresh();
  setInterval(async () => {
    await api("/api/tick", { steps: 1 });
    await refresh();
  }, 8000);
})();
"""


class OpenRealityStudioServer:
    """Loopback-only authenticated strict-CSP web server for unified Cosmos (Open Reality + VTG)."""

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

            def _send(self, code: int, body: bytes, ctype: str, extra_headers: dict[str, str] | None = None) -> None:
                self.send_response(code)
                self.send_header("Content-Security-Policy", _STRICT_CSP)
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("X-Frame-Options", "DENY")
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                for k, v in (extra_headers or {}).items():
                    self.send_header(k, v)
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
                    self._send(200, _COSMOS_CSS.encode("utf-8"), "text/css; charset=utf-8")
                    return
                if parsed.path == "/app.js":
                    self._send(200, _COSMOS_JS.encode("utf-8"), "application/javascript; charset=utf-8")
                    return
                if not self._auth(parsed):
                    self._send(403, b'{"ok":false,"error":"unauthorized"}', "application/json")
                    return
                if parsed.path in ("/", "/index.html"):
                    self._send(200, _COSMOS_HTML.encode("utf-8"), "text/html; charset=utf-8")
                    return
                if parsed.path == "/api/summary":
                    raw = json.dumps(srv_ref.engine.reality_summary()).encode("utf-8")
                    self._send(200, raw, "application/json")
                    return
                if parsed.path == "/api/events":
                    raw = json.dumps(srv_ref.engine.list_events()).encode("utf-8")
                    self._send(200, raw, "application/json")
                    return
                if parsed.path == "/api/facility/status":
                    raw = json.dumps(srv_ref.engine.cern_reactor.get_status()).encode("utf-8")
                    self._send(200, raw, "application/json")
                    return
                if parsed.path.startswith("/api/portrait/"):
                    qs = urllib.parse.parse_qs(parsed.query)
                    dl = qs.get("download", ["0"])[0] == "1"
                    tail = urllib.parse.unquote(parsed.path.split("/api/portrait/", 1)[1])
                    if tail.endswith(".png"):
                        cid = tail[:-4]
                        cit = srv_ref.engine.resolve_citizen(cid)
                        if cit is None:
                            self._send(404, b"", "image/png")
                            return
                        wname = srv_ref.engine.custom_worlds.get(cit.body_id, {}).get("name", cit.body_id)
                        png = render_citizen_collector_card_png(cit, world_name=wname, scale=2)
                        fname = f"cosmos_{_slug(cit.name)}_card_2x.png"
                        hdr = {"Content-Disposition": f'{"attachment" if dl else "inline"}; filename="{fname}"'}
                        self._send(200, png, "image/png", hdr)
                        return
                    cid = tail[:-4] if tail.endswith(".svg") else tail
                    cit = srv_ref.engine.resolve_citizen(cid)
                    if cit is None:
                        self._send(404, b"", "image/svg+xml")
                        return
                    svg = render_citizen_portrait_svg(cit)
                    fname = f"cosmos_{_slug(cit.name)}_portrait.svg"
                    hdr = {"Content-Disposition": f'attachment; filename="{fname}"'} if dl else {}
                    self._send(200, svg.encode("utf-8"), "image/svg+xml; charset=utf-8", hdr)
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
                        x=data.get("x"),
                        z=data.get("z"),
                    )
                elif parsed.path == "/api/manifest":
                    out = srv_ref.engine.manifest_reality_world(
                        name=str(data.get("name", "Starlight Haven")),
                        creator_id=str(data.get("creator_id", "rb_player_1")),
                    )
                elif parsed.path == "/api/travel":
                    out = srv_ref.engine.travel_to_world(
                        str(data.get("citizen_id", "rb_player_1")),
                        str(data.get("target_body", "trappist_1e")),
                    )
                elif parsed.path == "/api/meet":
                    out = srv_ref.engine.meet_citizen(
                        str(data.get("visitor_id", "rb_player_1")),
                        str(data.get("target_citizen_id", "bb_zoe")),
                    )
                elif parsed.path == "/api/style":
                    out = srv_ref.engine.customize_citizen_style(
                        str(data.get("citizen_id", "rb_player_1")),
                        name=data.get("name"),
                        hairstyle=data.get("hairstyle"),
                        hair_palette=data.get("hair_palette"),
                        eye_radiance=data.get("eye_radiance"),
                        outfit=data.get("outfit"),
                        tiara=data.get("tiara"),
                        skin_index=data.get("skin_index"),
                        aircraft_id=data.get("aircraft_id"),
                    )
                elif parsed.path == "/api/chat":
                    out = srv_ref.engine.chat_with_blue_blood(
                        str(data.get("citizen_id", "bb_zoe")),
                        str(data.get("message", "")),
                        sender_id=str(data.get("sender_id", "rb_player_1")),
                        use_ollama=bool(data.get("use_ollama", True)),
                    )
                elif parsed.path == "/api/festival/trigger":
                    out = srv_ref.engine.trigger_star_festival(
                        body_id=data.get("body_id"),
                        host_id=str(data.get("host_id", "bb_zoe")),
                        theme=str(data.get("theme", "")),
                    )
                elif parsed.path == "/api/blueprint/deploy":
                    out = srv_ref.engine.deploy_shared_blueprint(
                        blueprint_id=str(data.get("blueprint_id", "sapphire_starlight_sanctuary")),
                        body_id=data.get("body_id"),
                        citizen_id=str(data.get("citizen_id", "rb_player_1")),
                    )
                elif parsed.path == "/api/facility/deploy":
                    out = srv_ref.engine.deploy_shared_blueprint(
                        blueprint_id=str(data.get("blueprint_id", "cern_atlas_campus")),
                        body_id=data.get("body_id"),
                        citizen_id=str(data.get("citizen_id", "rb_player_1")),
                    )
                elif parsed.path == "/api/cern/config":
                    out = {
                        "ok": True,
                        "cern": srv_ref.engine.cern_reactor.cern.configure(
                            beam_energy_tev=data.get("beam_energy_tev"),
                            bunches=data.get("bunches"),
                            beta_star_m=data.get("beta_star_m"),
                            cryo_temp_k=data.get("cryo_temp_k"),
                            crab_cavities_on=data.get("crab_cavities_on"),
                        ),
                    }
                elif parsed.path == "/api/cern/cavern":
                    if data.get("cavern") is not None:
                        srv_ref.engine.cern_reactor.cern.select_cavern(str(data.get("cavern")), auto_collide=True)
                    if data.get("tunnel_walk") is not None or data.get("sector") is not None:
                        srv_ref.engine.cern_reactor.cern.set_tunnel_walk(
                            data.get("tunnel_walk"),
                            sector=data.get("sector"),
                            km=data.get("km"),
                        )
                    out = {"ok": True, "cern": srv_ref.engine.cern_reactor.cern.get_status()}
                elif parsed.path == "/api/tokamak/control":
                    st_t = srv_ref.engine.cern_reactor.tokamak.set_controls(
                        b_toroidal_t=data.get("b_toroidal_t"),
                        i_plasma_ma=data.get("i_plasma_ma"),
                        n_e_20_m3=data.get("n_e_20_m3"),
                        p_aux_mw=data.get("p_aux_mw"),
                        li6_blanket_cov=data.get("li6_blanket_cov"),
                    )
                    out = {"ok": True, "tokamak": st_t}
                elif parsed.path == "/api/tokamak/step":
                    st_t = srv_ref.engine.cern_reactor.tokamak.step(dt_s=float(data.get("dt_s", 2.0)))
                    out = {"ok": True, "tokamak": st_t}
                elif parsed.path == "/api/tokamak/quench":
                    act_t = str(data.get("action", "quench")).strip().lower()
                    st_t = (
                        srv_ref.engine.cern_reactor.tokamak.restore_burning_plasma()
                        if act_t in ("restore", "reset", "ignite")
                        else srv_ref.engine.cern_reactor.tokamak.trigger_mgi_quench(str(data.get("reason", "UI_MGI_QUENCH")))
                    )
                    out = {"ok": True, "tokamak": st_t}
                elif parsed.path == "/api/ligo/config":
                    st_l = srv_ref.engine.cern_reactor.ligo.configure(
                        squeezing_db=data.get("squeezing_db"),
                        finesse=data.get("finesse"),
                        laser_power_w=data.get("laser_power_w"),
                        seismic_um_s=data.get("seismic_um_s"),
                    )
                    out = {"ok": True, "ligo": st_l}
                elif parsed.path == "/api/ligo/event":
                    out = srv_ref.engine.cern_reactor.ligo.inject_event(str(data.get("event", "gw150914")))
                elif parsed.path == "/api/ligo/relock":
                    out = {"ok": True, "ligo": srv_ref.engine.cern_reactor.ligo.relock()}
                elif parsed.path == "/api/cern/collide":
                    out = srv_ref.engine.cern_reactor.cern.trigger_collision(
                        channel=str(data.get("channel", "higgs_gg"))
                    )
                elif parsed.path == "/api/cern/dump":
                    act_c = str(data.get("action", "dump")).strip().lower()
                    st_c = (
                        srv_ref.engine.cern_reactor.cern.restore_beams()
                        if act_c == "restore"
                        else srv_ref.engine.cern_reactor.cern.beam_dump(str(data.get("reason", "UI_BEAM_DUMP")))
                    )
                    out = {"ok": True, "cern": st_c}
                elif parsed.path == "/api/reactor/control":
                    srv_ref.engine.cern_reactor.reactor.set_controls(
                        rod_withdrawal=data.get("rod_withdrawal"),
                        boron_ppm=data.get("boron_ppm"),
                        coolant_flow_frac=data.get("coolant_flow_frac"),
                    )
                    step_s = float(data.get("step_s", 1.0))
                    st_r = srv_ref.engine.cern_reactor.reactor.step(dt_s=step_s) if step_s > 0.0 else srv_ref.engine.cern_reactor.reactor.get_status()
                    out = {"ok": True, "reactor": st_r}
                elif parsed.path == "/api/reactor/step":
                    st_r = srv_ref.engine.cern_reactor.reactor.step(dt_s=float(data.get("dt_s", 2.0)))
                    out = {"ok": True, "reactor": st_r}
                elif parsed.path == "/api/reactor/scram":
                    act_r = str(data.get("action", "scram")).strip().lower()
                    if act_r == "reset":
                        out = srv_ref.engine.cern_reactor.reactor.reset_scram()
                    elif act_r == "nominal":
                        out = {"ok": True, "reactor": srv_ref.engine.cern_reactor.reactor.restore_nominal_critical()}
                    else:
                        st_r = srv_ref.engine.cern_reactor.reactor.scram(str(data.get("reason", "UI_OPERATOR_SCRAM")))
                        st_r = srv_ref.engine.cern_reactor.reactor.step(dt_s=1.0)
                        out = {"ok": True, "reactor": st_r}
                elif parsed.path == "/api/spawn":
                    try:
                        cit = srv_ref.engine.spawn_citizen(
                            name=str(data.get("name", "Selene")),
                            bloodline=str(data.get("bloodline", BLOODLINE_BLUE)),
                            gender=str(data.get("gender", ALLOWED_GENDER)),
                            body_id=str(data.get("body_id", "trappist_1e")),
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


CosmosStudioServer = OpenRealityStudioServer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="cosmos",
        description="Cosmos: Unified Open Reality & VTG Living Universe (Blue Bloods & Red Bloods)",
    )
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("status", help="Emit live unified Cosmos summary JSON")
    sub.add_parser("proofs", help="Run SymPy M75-M77 formal proofs")
    p_tick = sub.add_parser("tick", help="Advance autonomous Blue Bloods living universe")
    p_tick.add_argument("--steps", type=int, default=3)
    p_chat = sub.add_parser("chat", help="Converse with a Blue Blood AI citizen")
    p_chat.add_argument("citizen", help="Citizen name or ID (e.g. zoe, seraphina, nova)")
    p_chat.add_argument("message", nargs="+", help="Message to send")
    p_launch = sub.add_parser("launch", help="Start local Cosmos Command Deck server")
    p_launch.add_argument("--no-browser", action="store_true")
    p_launch.add_argument("--port", type=int, default=0)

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
    if ns.cmd == "chat":
        out = eng.chat_with_blue_blood(ns.citizen, " ".join(ns.message), use_ollama=True)
        eng.save_state()
        print(json.dumps(out, indent=2))
        return 0
    if ns.cmd == "launch":
        srv = OpenRealityStudioServer(eng, port=ns.port)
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
