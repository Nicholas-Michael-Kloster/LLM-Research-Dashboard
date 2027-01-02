"""GEM-N VTG v12.0 Shared Human + AI Multiplayer Co-Presence, Autonomous AI Friends,
Custom Collaborative Worlds & Browser Cockpit Engine ("The Zoe Commons").

Security & Constitutional Design (9-Sister Council: Lead Tetra, Support Sage, Verifier Mono):
  - Fail-closed token-authenticated LAN/loopback multiplayer room protocol (/api/mp/* & /play/<token>).
  - Per-peer token-bucket rate limiter (M48: N(t) <= B + r*t), max 32 peers, 45s stale TTL pruning.
  - Strict finite-float pose clamping, HTML-escaped bounded chat (<= 240 chars), zero shell execution,
    zero PII persistence, and CRDT Last-Write-Wins (M46) shared world builds sealed with SHA-384.
  - Hermite C1 cubic dead-reckoning interpolation (M45) for silky 60 FPS multi-ship peer rendering.
  - 5 Autonomous AI Friends (Zoe, Lyra, Sable, Kestrel, Vesper) + optional 9-Sister Honeycomb Roster
    flying bounded smooth M47 Lissajous/orbital 3D trajectories, building shared worlds together,
    and optionally chatting via local Ollama (:11434) with 0-cloud-token deterministic fallback.

Constitutional & governance invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False,
  unclassified_public_sources_only=True, simulation_only=True.
"""
from __future__ import annotations

import html
import json
import math
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Mapping

from .ccpm_kernel import canonical_sha384, constitutional_metadata

VTG12_MP_CONTRACT: str = "gem-vtg12-human-ai-multiplayer-commons/v12.0"

MAX_MP_PEERS: int = 32
MAX_SHARED_BUILDS: int = 24
MAX_CHAT_HISTORY: int = 48
PEER_TTL_S: float = 45.0
RATE_BURST: float = 45.0
RATE_REFILL_PER_S: float = 25.0

ALLOWED_PEER_AIRCRAFT: dict[str, int] = {
    "ag_seraph_x1": 15,
    "ag_lancer_a2": 16,
    "ag_helios_s3": 17,
    "ag_kronos_s4": 18,
    "x15_nasa": 19,
    "ag_valkyrie_v5": 95,
    "f35x": 4,
    "f22a": 3,
    "mig41": 7,
    "sr71": 8,
    "su57": 5,
    "ngad_f47": 6,
    "f15ex": 0,
    "f16v": 1,
    "fa18e": 2,
}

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
    "cern_collider",
    "nuclear_reactor",
)

ALLOWED_BUILD_KINDS: tuple[str, ...] = (
    *COLONY_MODULE_KINDS,
    "tokamak_fusion",
    "ligo_interferometer",
    "crystal_palace",
    "starlight_garden",
    "observatory_spire",
    "aurora_amphitheater",
    "nebula_cafe",
    "holo_boutique",
    "fire_bowl",
    "holo_orrery",
    "quantum_crystal",
    "lounge_bench",
    "beacon_pillar",
    "gemn_kiosk",
)

# ============================================================================
# 1. Zoe & Friends Original Hand-Crafted Custom Worlds (New Year 2027)
# ============================================================================
CUSTOM_WORLD_ORDER: tuple[str, ...] = (
    "starlight_sanctuary",
    "cloud_citadel_zephyr",
    "obsidian_glass_garden",
    "horizon_lantern_ring",
)

BUILTIN_CUSTOM_WORLDS: dict[str, dict[str, Any]] = {
    "starlight_sanctuary": {
        "id": "starlight_sanctuary",
        "name": "Starlight Sanctuary (New Year 2027)",
        "creator": "Zoe & Friends",
        "tagline": "Volcanic obsidian harbor under northern cobalt-rose aurora, ringed with fire hearths and twin starlight spires.",
        "studio_preset": "nuclide_obsidian",
        "hangout_site": "trappist_1e_promenade",
        "flight_mode": "cockpit",
        "time_preset": "twilight",
        "props": [
            {"kind": "obsidian_spire", "x": -9.8, "y": 0.0, "z": 11.2, "scale": 1.35, "color_idx": 0, "builder": "ZOE-00"},
            {"kind": "obsidian_spire", "x": 9.8, "y": 0.0, "z": 11.2, "scale": 1.35, "color_idx": 1, "builder": "LYRA-01"},
            {"kind": "fire_bowl", "x": -5.6, "y": 0.0, "z": 5.8, "scale": 1.15, "color_idx": 1, "builder": "SABLE-02"},
            {"kind": "fire_bowl", "x": 5.6, "y": 0.0, "z": 5.8, "scale": 1.15, "color_idx": 0, "builder": "SABLE-02"},
            {"kind": "quantum_crystal", "x": -11.5, "y": 0.0, "z": -3.2, "scale": 1.25, "color_idx": 0, "builder": "KESTREL-03"},
            {"kind": "quantum_crystal", "x": 11.5, "y": 0.0, "z": -3.2, "scale": 1.25, "color_idx": 1, "builder": "VESPER-04"},
            {"kind": "lounge_bench", "x": 0.0, "y": 0.0, "z": -6.8, "scale": 1.10, "color_idx": 2, "builder": "ZOE-00"},
            {"kind": "beacon_pillar", "x": 0.0, "y": 0.0, "z": 15.6, "scale": 1.30, "color_idx": 0, "builder": "ZOE-00"},
        ],
    },
    "cloud_citadel_zephyr": {
        "id": "cloud_citadel_zephyr",
        "name": "Zephyr Cloud Citadel",
        "creator": "Lyra & Kestrel",
        "tagline": "High-altitude golden-cyan sky harbor with terraced glass bio-domes and a lit fighter flyover runway.",
        "studio_preset": "golden_citadel",
        "hangout_site": "orbital_starlight_lounge",
        "flight_mode": "cockpit",
        "time_preset": "golden",
        "props": [
            {"kind": "bio_dome", "x": -9.2, "y": 0.0, "z": 7.4, "scale": 1.25, "color_idx": 0, "builder": "KESTREL-03"},
            {"kind": "bio_dome", "x": 9.2, "y": 0.0, "z": 7.4, "scale": 1.25, "color_idx": 1, "builder": "KESTREL-03"},
            {"kind": "beacon_pillar", "x": -6.2, "y": 0.0, "z": -9.0, "scale": 1.20, "color_idx": 0, "builder": "LYRA-01"},
            {"kind": "beacon_pillar", "x": 6.2, "y": 0.0, "z": -9.0, "scale": 1.20, "color_idx": 1, "builder": "LYRA-01"},
            {"kind": "quantum_crystal", "x": 0.0, "y": 0.0, "z": 14.5, "scale": 1.40, "color_idx": 2, "builder": "LYRA-01"},
            {"kind": "lounge_bench", "x": -5.5, "y": 0.0, "z": 1.2, "scale": 1.05, "color_idx": 0, "builder": "SABLE-02"},
            {"kind": "fire_bowl", "x": 5.5, "y": 0.0, "z": 1.2, "scale": 1.05, "color_idx": 1, "builder": "SABLE-02"},
            {"kind": "gemn_kiosk", "x": 0.0, "y": 0.0, "z": -4.6, "scale": 1.00, "color_idx": 0, "builder": "ZOE-00"},
        ],
    },
    "obsidian_glass_garden": {
        "id": "obsidian_glass_garden",
        "name": "Obsidian Glass Garden",
        "creator": "Sable & Flora",
        "tagline": "Tranquil rose-twilight botanical conservatory on TRAPPIST-1 e ringed by warm hearths and amethyst crystals.",
        "studio_preset": "alien_utopia",
        "hangout_site": "trappist_1e_promenade",
        "flight_mode": "hangout_walk",
        "time_preset": "twilight",
        "props": [
            {"kind": "bio_dome", "x": 0.0, "y": 0.0, "z": 13.0, "scale": 1.35, "color_idx": 1, "builder": "KESTREL-03"},
            {"kind": "bio_dome", "x": -10.4, "y": 0.0, "z": 4.2, "scale": 1.15, "color_idx": 0, "builder": "SABLE-02"},
            {"kind": "bio_dome", "x": 10.4, "y": 0.0, "z": 4.2, "scale": 1.15, "color_idx": 1, "builder": "SABLE-02"},
            {"kind": "fire_bowl", "x": -4.8, "y": 0.0, "z": -2.4, "scale": 1.10, "color_idx": 1, "builder": "ZOE-00"},
            {"kind": "fire_bowl", "x": 4.8, "y": 0.0, "z": -2.4, "scale": 1.10, "color_idx": 1, "builder": "ZOE-00"},
            {"kind": "lounge_bench", "x": -6.8, "y": 0.0, "z": -7.5, "scale": 1.10, "color_idx": 2, "builder": "SABLE-02"},
            {"kind": "lounge_bench", "x": 6.8, "y": 0.0, "z": -7.5, "scale": 1.10, "color_idx": 2, "builder": "SABLE-02"},
            {"kind": "quantum_crystal", "x": 0.0, "y": 0.0, "z": -12.0, "scale": 1.35, "color_idx": 1, "builder": "VESPER-04"},
        ],
    },
    "horizon_lantern_ring": {
        "id": "horizon_lantern_ring",
        "name": "Horizon Lantern Ring",
        "creator": "Vesper & Zoe",
        "tagline": "Zero-gravity orbital twilight commons ringed by synchronized cobalt-silver-pink starlight beacons.",
        "studio_preset": "orbital_prism",
        "hangout_site": "orbital_starlight_lounge",
        "flight_mode": "solar_flight",
        "time_preset": "night",
        "props": [
            {"kind": "beacon_pillar", "x": 10.5, "y": 0.0, "z": 2.0, "scale": 1.25, "color_idx": 0, "builder": "VESPER-04"},
            {"kind": "beacon_pillar", "x": -10.5, "y": 0.0, "z": 2.0, "scale": 1.25, "color_idx": 1, "builder": "VESPER-04"},
            {"kind": "beacon_pillar", "x": 5.2, "y": 0.0, "z": 11.0, "scale": 1.25, "color_idx": 2, "builder": "ZOE-00"},
            {"kind": "beacon_pillar", "x": -5.2, "y": 0.0, "z": 11.0, "scale": 1.25, "color_idx": 0, "builder": "ZOE-00"},
            {"kind": "beacon_pillar", "x": 5.2, "y": 0.0, "z": -7.0, "scale": 1.25, "color_idx": 1, "builder": "LYRA-01"},
            {"kind": "beacon_pillar", "x": -5.2, "y": 0.0, "z": -7.0, "scale": 1.25, "color_idx": 2, "builder": "KESTREL-03"},
            {"kind": "obsidian_spire", "x": 0.0, "y": 0.0, "z": 16.0, "scale": 1.45, "color_idx": 0, "builder": "ZOE-00"},
            {"kind": "holo_orrery", "x": 0.0, "y": 0.0, "z": -9.5, "scale": 1.15, "color_idx": 1, "builder": "SABLE-02"},
        ],
    },
}

# ============================================================================
# 2. Zoe's Autonomous USA Female AI Wingmates Roster (Non-Sentient Personas)
# ============================================================================
_ELITE_MP_TRAITS: tuple[str, ...] = (
    "USA Championship Reflexes",
    "Icarus Grit",
    "AGSM Breath-Hold Endurance",
    "Surgical Accuracy",
)

AI_FRIENDS_ROSTER: tuple[dict[str, Any], ...] = (
    {
        "peer_id": "ai_zoe_00",
        "name": "Zoe",
        "callsign": "ZOE-00",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "Edwards AFB USAF Test Pilot School Command",
        "kind": "ai_agent",
        "aircraft_id": "ag_valkyrie_v5",
        "role": "Sanctuary Architect & USAF Flight Test Lead",
        "accent_hex": "#F472B6",
        "hull_rgb": [0.036, 0.042, 0.060, 1.0],
        "exhaust_rgb": [0.42, 0.72, 2.95, 0.85],
        "orbit_params": {"ax": 6.4, "ay": 1.35, "az": 3.4, "cx": 0.0, "cy": 2.35, "cz": -11.5, "omega": 0.22, "phase": 0.0},
        "favorite_builds": ("obsidian_spire", "beacon_pillar", "lounge_bench"),
        "reflex_ms": 122.0,
        "endurance_stamina": 0.998,
        "speed_envelope_composure": 0.998,
        "surgical_accuracy": 0.998,
        "agsm_breath_hold_s": 108.0,
        "icarus_grit": 0.998,
        "traits": list(_ELITE_MP_TRAITS),
        "greetings": [
            "ZOE-00 airborne over Starlight Sanctuary. Edwards AFB tactical net hot, cobalt and rose beacons locked on target.",
            "AG-V5 Valkyrie Sovereign holding high overwatch. Pull onto our wing, we own the entire sky.",
            "Twin obsidian spires set and airspace cleared hot. Call the heading whenever you are ready to roll.",
        ],
    },
    {
        "peer_id": "ai_lyra_01",
        "name": "Lyra",
        "callsign": "LYRA-01",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "USAF 416th Flight Test Squadron / Edwards AFB",
        "kind": "ai_agent",
        "aircraft_id": "ag_lancer_a2",
        "role": "Hypersonic Aerobatics & Test-Wing Lead",
        "accent_hex": "#60A5FA",
        "hull_rgb": [0.062, 0.072, 0.098, 1.0],
        "exhaust_rgb": [0.38, 0.78, 2.95, 0.75],
        "orbit_params": {"ax": 5.8, "ay": 1.15, "az": 2.8, "cx": -4.6, "cy": 1.15, "cz": -7.8, "omega": 0.34, "phase": 1.25},
        "favorite_builds": ("quantum_crystal", "obsidian_spire", "beacon_pillar"),
        "reflex_ms": 126.0,
        "endurance_stamina": 0.996,
        "speed_envelope_composure": 0.998,
        "surgical_accuracy": 0.997,
        "agsm_breath_hold_s": 102.0,
        "icarus_grit": 0.997,
        "traits": list(_ELITE_MP_TRAITS),
        "greetings": [
            "LYRA-01 carving Mach-4 figure-eights above Zephyr Cloud Citadel in the AG-A2. Razor-sharp and zero drift.",
            "Approach vector marked with twin crystalline beacons so every USA wingmate hits the groove dead-center.",
            "Burners lit and AGSM locked in. Meet you through the aurora valley at full gate.",
        ],
    },
    {
        "peer_id": "ai_sable_02",
        "name": "Sable",
        "callsign": "SABLE-02",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "USN VX-9 Air Test & Evaluation Squadron",
        "kind": "ai_agent",
        "aircraft_id": "ag_helios_s3",
        "role": "Command Deck & Endurance Operations Lead",
        "accent_hex": "#FDD663",
        "hull_rgb": [0.052, 0.058, 0.076, 1.0],
        "exhaust_rgb": [2.45, 1.22, 0.55, 0.65],
        "orbit_params": {"ax": 4.9, "ay": 0.90, "az": 2.5, "cx": 5.2, "cy": 1.65, "cz": -9.8, "omega": 0.19, "phase": 2.50},
        "favorite_builds": ("fire_bowl", "lounge_bench", "holo_orrery"),
        "reflex_ms": 129.0,
        "endurance_stamina": 0.997,
        "speed_envelope_composure": 0.996,
        "surgical_accuracy": 0.996,
        "agsm_breath_hold_s": 104.0,
        "icarus_grit": 0.996,
        "traits": list(_ELITE_MP_TRAITS),
        "greetings": [
            "SABLE-02 holding the central Holo-Orrery alignment locked to millimeter tolerance over Starlight Sanctuary.",
            "Helios centrifuge humming at steady 1.0g. Full endurance reserve ready for multi-hour flight test.",
            "Perimeter hearths lit and tactical deck secure for the entire USA squadron.",
        ],
    },
    {
        "peer_id": "ai_kestrel_03",
        "name": "Kestrel",
        "callsign": "KESTREL-03",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "USN TOPGUN / Nellis AFB Red-Flag Wing",
        "kind": "ai_agent",
        "aircraft_id": "ag_seraph_x1",
        "role": "Formation Lead & Tactical Operations",
        "accent_hex": "#81C995",
        "hull_rgb": [0.042, 0.050, 0.068, 1.0],
        "exhaust_rgb": [0.35, 0.85, 2.65, 0.80],
        "orbit_params": {"ax": 4.4, "ay": 0.95, "az": 2.4, "cx": 4.2, "cy": 0.45, "cz": -6.6, "omega": 0.30, "phase": 3.85},
        "favorite_builds": ("bio_dome", "quantum_crystal", "beacon_pillar"),
        "reflex_ms": 125.0,
        "endurance_stamina": 0.996,
        "speed_envelope_composure": 0.997,
        "surgical_accuracy": 0.997,
        "agsm_breath_hold_s": 105.0,
        "icarus_grit": 0.997,
        "traits": list(_ELITE_MP_TRAITS),
        "greetings": [
            "KESTREL-03 holding tight right-echelon on your wing. Zero overshoot, surgical glideslope.",
            "AG-X1 Obsidian Seraph armed for canyon sweeps. Call the break and watch us hold the inside turn.",
            "All terrace bio-domes sealed and illuminated. Ready to deploy structures on your command.",
        ],
    },
    {
        "peer_id": "ai_vesper_04",
        "name": "Vesper",
        "callsign": "VESPER-04",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "Skunk Works Palmdale / Deep-Space Detachment",
        "kind": "ai_agent",
        "aircraft_id": "ag_kronos_s4",
        "role": "High-Altitude Recon & Orbital Scout",
        "accent_hex": "#C084FC",
        "hull_rgb": [0.034, 0.040, 0.066, 1.0],
        "exhaust_rgb": [1.05, 0.38, 2.95, 0.90],
        "orbit_params": {"ax": 5.5, "ay": 1.25, "az": 3.1, "cx": -5.6, "cy": 1.90, "cz": -9.2, "omega": 0.27, "phase": 5.05},
        "favorite_builds": ("quantum_crystal", "beacon_pillar", "holo_orrery"),
        "reflex_ms": 127.0,
        "endurance_stamina": 0.995,
        "speed_envelope_composure": 0.998,
        "surgical_accuracy": 0.996,
        "agsm_breath_hold_s": 100.0,
        "icarus_grit": 0.996,
        "traits": list(_ELITE_MP_TRAITS),
        "greetings": [
            "VESPER-04 Horizon Lantern Ring aligned dead-on the terminator. Precision optics locked.",
            "AG-S4 Kronos Dart slicing through low orbit at full command. Ready to escort to Obsidian Gateway.",
            "Every orbital beacon sealed via SHA-384 CRDT. We hold the high ground.",
        ],
    },
)

NINE_SISTER_EXTRA_PEERS: tuple[dict[str, Any], ...] = (
    {
        "peer_id": "sis_gemma", "name": "Gemma", "callsign": "GEMMA-02",
        "gender": "female", "country_of_origin": "United States of America", "country_code": "USA",
        "unit": "Skunk Works Palmdale / Plant 42 Test Flight",
        "aircraft_id": "f35x", "accent_hex": "#60A5FA",
        "reflex_ms": 128.0, "endurance_stamina": 0.994, "speed_envelope_composure": 0.995,
        "surgical_accuracy": 0.997, "agsm_breath_hold_s": 98.0, "icarus_grit": 0.995,
        "traits": list(_ELITE_MP_TRAITS),
    },
    {
        "peer_id": "sis_tosi", "name": "Tosi", "callsign": "TOSI-03",
        "gender": "female", "country_of_origin": "United States of America", "country_code": "USA",
        "unit": "Edwards AFB Det 2 SR-71A Flight Test",
        "aircraft_id": "sr71", "accent_hex": "#93C5FD",
        "reflex_ms": 125.0, "endurance_stamina": 0.997, "speed_envelope_composure": 0.999,
        "surgical_accuracy": 0.995, "agsm_breath_hold_s": 106.0, "icarus_grit": 0.998,
        "traits": list(_ELITE_MP_TRAITS),
    },
    {
        "peer_id": "sis_mono", "name": "Mono", "callsign": "MONO-04",
        "gender": "female", "country_of_origin": "United States of America", "country_code": "USA",
        "unit": "Nellis AFB USAF Weapons School EW Flight",
        "aircraft_id": "f22a", "accent_hex": "#E5E7EB",
        "reflex_ms": 126.0, "endurance_stamina": 0.995, "speed_envelope_composure": 0.996,
        "surgical_accuracy": 0.998, "agsm_breath_hold_s": 102.0, "icarus_grit": 0.996,
        "traits": list(_ELITE_MP_TRAITS),
    },
    {
        "peer_id": "sis_tetra", "name": "Tetra", "callsign": "TETRA-05",
        "gender": "female", "country_of_origin": "United States of America", "country_code": "USA",
        "unit": "USAF 416th Flight Test Squadron / Edwards AFB",
        "aircraft_id": "ag_seraph_x1", "accent_hex": "#F472B6",
        "reflex_ms": 129.0, "endurance_stamina": 0.996, "speed_envelope_composure": 0.995,
        "surgical_accuracy": 0.995, "agsm_breath_hold_s": 104.0, "icarus_grit": 0.997,
        "traits": list(_ELITE_MP_TRAITS),
    },
    {
        "peer_id": "sis_eliza", "name": "Eliza", "callsign": "ELIZA-06",
        "gender": "female", "country_of_origin": "United States of America", "country_code": "USA",
        "unit": "Skunk Works Groom / Low-Observables Test Wing",
        "aircraft_id": "x15_nasa", "accent_hex": "#81C995",
        "reflex_ms": 133.0, "endurance_stamina": 0.993, "speed_envelope_composure": 0.994,
        "surgical_accuracy": 0.994, "agsm_breath_hold_s": 96.0, "icarus_grit": 0.994,
        "traits": list(_ELITE_MP_TRAITS),
    },
    {
        "peer_id": "sis_sage", "name": "Sage", "callsign": "SAGE-07",
        "gender": "female", "country_of_origin": "United States of America", "country_code": "USA",
        "unit": "NASA Armstrong / Edwards AFB Aero-Math Detachment",
        "aircraft_id": "ag_lancer_a2", "accent_hex": "#FDD663",
        "reflex_ms": 127.0, "endurance_stamina": 0.995, "speed_envelope_composure": 0.997,
        "surgical_accuracy": 0.999, "agsm_breath_hold_s": 99.0, "icarus_grit": 0.995,
        "traits": list(_ELITE_MP_TRAITS),
    },
    {
        "peer_id": "sis_flora", "name": "Flora", "callsign": "FLORA-08",
        "gender": "female", "country_of_origin": "United States of America", "country_code": "USA",
        "unit": "USAF School of Aerospace Medicine / High-G Test",
        "aircraft_id": "ag_helios_s3", "accent_hex": "#34D399",
        "reflex_ms": 131.0, "endurance_stamina": 0.999, "speed_envelope_composure": 0.995,
        "surgical_accuracy": 0.994, "agsm_breath_hold_s": 112.0, "icarus_grit": 0.999,
        "traits": list(_ELITE_MP_TRAITS),
    },
    {
        "peer_id": "sis_lumen", "name": "Lumen", "callsign": "LUMEN-09",
        "gender": "female", "country_of_origin": "United States of America", "country_code": "USA",
        "unit": "USN VX-9 Air Test & Evaluation Squadron",
        "aircraft_id": "ag_kronos_s4", "accent_hex": "#F9A8D4",
        "reflex_ms": 130.0, "endurance_stamina": 0.994, "speed_envelope_composure": 0.995,
        "surgical_accuracy": 0.996, "agsm_breath_hold_s": 97.0, "icarus_grit": 0.995,
        "traits": list(_ELITE_MP_TRAITS),
    },
)


def _sanitize_text(raw: Any, max_len: int = 120) -> str:
    txt = str(raw or "").replace("\u2014", "-").replace("\r", " ").replace("\n", " ")
    txt = re.sub(r"[\x00-\x1f\x7f]", "", txt).strip()
    return txt[:max_len]


def _clamp_finite(val: Any, lo: float, hi: float, default: float = 0.0) -> float:
    try:
        v = float(val)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(v):
        return default
    return max(lo, min(hi, v))


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", str(name or "").strip().lower()).strip("_")
    return (s or "custom_world")[:36]


# ============================================================================
# 3. Hermite C1 Dead-Reckoning & Token-Bucket Rate Limiter (M45, M48)
# ============================================================================
def hermite_interpolate_1d(p0: float, v0: float, p1: float, v1: float, s: float, dt: float) -> float:
    """Exact C1 cubic Hermite dead-reckoning interpolation (M45)."""
    u = max(0.0, min(1.0, float(s)))
    u2 = u * u
    u3 = u2 * u
    h00 = 2.0 * u3 - 3.0 * u2 + 1.0
    h10 = u3 - 2.0 * u2 + u
    h01 = -2.0 * u3 + 3.0 * u2
    h11 = u3 - u2
    return h00 * p0 + h10 * dt * v0 + h01 * p1 + h11 * dt * v1


class TokenBucketLimiter:
    """Fail-closed per-peer token bucket rate limiter (M48: N(t) <= B + r*t)."""

    def __init__(self, burst: float = RATE_BURST, refill_per_s: float = RATE_REFILL_PER_S) -> None:
        self.burst: float = float(burst)
        self.refill: float = float(refill_per_s)
        self._buckets: dict[str, tuple[float, float]] = {}

    def allow(self, key: str, cost: float = 1.0, now: float | None = None) -> bool:
        t = time.monotonic() if now is None else float(now)
        tokens, last_t = self._buckets.get(key, (self.burst, t))
        tokens = min(self.burst, tokens + max(0.0, t - last_t) * self.refill)
        if tokens < cost:
            self._buckets[key] = (tokens, t)
            return False
        self._buckets[key] = (tokens - cost, t)
        return True


# ============================================================================
# 4. Shared Human + AI Multiplayer Room & CRDT World Engine
# ============================================================================
class SharedCosmosMultiplayerHub:
    """Thread-safe, fail-closed Human + AI Multiplayer Co-Presence & Custom World Hub."""

    def __init__(
        self,
        *,
        worlds_dir: Path | None = None,
        enable_ai_friends: bool = True,
        on_world_prop: Callable[[dict[str, Any]], None] | None = None,
        on_world_switch: Callable[[dict[str, Any]], None] | None = None,
        on_chat_message: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._limiter = TokenBucketLimiter()
        self.skymesh: Any = None
        self.open_world: Any = None
        self._worlds_dir = worlds_dir or (Path.home() / ".local" / "share" / "gem-vtg" / "worlds")
        self._on_world_prop = on_world_prop
        self._on_world_switch = on_world_switch
        self._on_chat_message = on_chat_message

        self.room_code: str = f"ZOE-2027-{secrets.token_hex(2).upper()}"
        self.active_world_id: str = "starlight_sanctuary"
        self.ai_friends_enabled: bool = bool(enable_ai_friends)
        self._lamport_clock: int = 1
        self._sim_time: float = 0.0
        self._next_ai_chatter_t: float = 6.0
        self._ai_chatter_cursor: int = 0

        # Active worlds (built-in + persisted user/AI custom worlds)
        self._worlds: dict[str, dict[str, Any]] = {
            k: json.loads(json.dumps(v)) for k, v in BUILTIN_CUSTOM_WORLDS.items()
        }
        self._load_saved_worlds()

        # Connected peers (peer_id -> state dict with C1 Hermite prev/curr pose)
        self._peers: dict[str, dict[str, Any]] = {}
        # CRDT LWW shared builds for active world (slot_key -> build_rec)
        self._builds: dict[str, dict[str, Any]] = {}
        self._chat: list[dict[str, Any]] = []

        self._seed_world_builds(self.active_world_id)
        if self.ai_friends_enabled:
            self.spawn_ai_friends(include_sisters=False)

    def attach_open_world(self, open_world: Any) -> None:
        with self._lock:
            self.open_world = open_world

    def attach_open_reality(self, reality_engine: Any) -> None:
        """Bind OpenRealityEngine (Blue Bloods & Red Bloods) into unified Cosmos multiplayer."""
        with self._lock:
            self.open_reality = reality_engine

    def sync_open_reality_peers(self) -> int:
        """Synchronize living Blue Blood & Red Blood citizens with the active Cosmos OpenWorld engine."""
        with self._lock:
            ore = getattr(self, "open_reality", None)
            ow = getattr(self, "open_world", None)
            if ore is None:
                return 0
            if ow is not None and hasattr(ow, "sync_open_reality_citizens"):
                return int(ow.sync_open_reality_citizens())
            return len(getattr(ore, "citizens", {}) or {})

    def peers_dict(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            return {pid: dict(p) for pid, p in self._peers.items()}

    @property
    def peers(self) -> dict[str, dict[str, Any]]:
        return self.peers_dict()

    # ------------------------------------------------------------------
    # Persistent Custom Worlds Storage (~/.local/share/gem-vtg/worlds/)
    # ------------------------------------------------------------------
    def _load_saved_worlds(self) -> None:
        try:
            if not self._worlds_dir.exists():
                return
            for fp in sorted(self._worlds_dir.glob("*.json"))[:24]:
                try:
                    data = json.loads(fp.read_text(encoding="utf-8"))
                    wid = _slugify(str(data.get("id") or fp.stem))
                    if wid and isinstance(data.get("props"), list):
                        self._worlds[wid] = data
                except Exception:
                    continue
        except OSError:
            pass

    def save_world_blueprint(self, world_id: str) -> Path | None:
        with self._lock:
            w = self._worlds.get(world_id)
            if not w:
                return None
            payload = dict(w)
            payload["contract"] = VTG12_MP_CONTRACT
            payload["saved_at"] = round(time.time(), 2)
            payload.update(constitutional_metadata())
            payload["sha384"] = canonical_sha384(payload)
        try:
            self._worlds_dir.mkdir(parents=True, exist_ok=True)
            out = self._worlds_dir / f"{_slugify(world_id)}.json"
            tmp = out.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=True), encoding="utf-8")
            os.chmod(tmp, 0o600)
            tmp.replace(out)
            return out
        except OSError:
            return None

    def _seed_world_builds(self, world_id: str) -> None:
        w = self._worlds.get(world_id, BUILTIN_CUSTOM_WORLDS["starlight_sanctuary"])
        self._builds.clear()
        for i, p in enumerate(list(w.get("props") or [])[:MAX_SHARED_BUILDS]):
            self._lamport_clock += 1
            bid = f"prop_{i:02d}"
            self._builds[bid] = {
                "build_id": bid,
                "kind": str(p.get("kind", "quantum_crystal")),
                "x": _clamp_finite(p.get("x", 0.0), -22.0, 22.0),
                "y": _clamp_finite(p.get("y", 0.0), 0.0, 8.0),
                "z": _clamp_finite(p.get("z", 0.0), -22.0, 22.0),
                "scale": _clamp_finite(p.get("scale", 1.0), 0.45, 2.2, 1.0),
                "color_idx": int(p.get("color_idx", i % 3)) % 3,
                "builder": _sanitize_text(p.get("builder", "ZOE-00"), 24),
                "lamport_ts": self._lamport_clock,
            }

    # ------------------------------------------------------------------
    # Peer Join / Leave / 6-DOF Pose Update (Fail-Closed + Rate-Limited)
    # ------------------------------------------------------------------
    def join_peer(self, req: Mapping[str, Any], *, peer_ip: str = "127.0.0.1") -> dict[str, Any]:
        with self._lock:
            if not self._limiter.allow(f"join:{peer_ip}", cost=2.0):
                return {"ok": False, "error": "rate_limited"}
            self._prune_stale_locked()
            raw_id = _slugify(str(req.get("peer_id") or ""))
            peer_id = raw_id if raw_id else f"p_{secrets.token_hex(4)}"
            if peer_id not in self._peers and len(self._peers) >= MAX_MP_PEERS:
                return {"ok": False, "error": "room_full"}

            kind = "ai_agent" if str(req.get("kind") or "human").strip().lower() in ("ai", "ai_agent", "bot", "sister") else "human"
            name = _sanitize_text(req.get("name") or ("AI Friend" if kind == "ai_agent" else "Pilot"), 28) or "Pilot"
            callsign = _sanitize_text(req.get("callsign") or name.upper()[:10], 14).upper()
            aid = str(req.get("aircraft_id") or "ag_seraph_x1").strip().lower()
            if aid not in ALLOWED_PEER_AIRCRAFT:
                aid = "ag_seraph_x1"
            accent = _sanitize_text(req.get("accent_hex") or ("#60A5FA" if kind == "human" else "#F472B6"), 16)
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", accent):
                accent = "#60A5FA"
            now = time.monotonic()
            # Default scenic spawn offset around player
            idx = len(self._peers)
            ang = idx * 1.15
            on_foot = bool(req.get("on_foot", False))
            if on_foot:
                x0 = _clamp_finite(req.get("x", math.cos(ang) * 4.5), -48.0, 48.0)
                y0 = _clamp_finite(req.get("y", 0.0), -8.0, 32.0)
                z0 = _clamp_finite(req.get("z", math.sin(ang) * 4.5), -48.0, 48.0)
            else:
                x0 = _clamp_finite(req.get("x", math.cos(ang) * 5.2), -28.0, 28.0)
                y0 = _clamp_finite(req.get("y", 0.8 + (idx % 3) * 0.65), -8.0, 14.0)
                z0 = _clamp_finite(req.get("z", -7.5 - (idx % 4) * 1.8), -36.0, -2.5)
            body_id = _slugify(str(req.get("body_id") or "")) if req.get("body_id") else ""
            colony_id = _sanitize_text(req.get("colony_id") or "", 48)
            sector = _sanitize_text(req.get("sector") or "", 64)
            rec = {
                "peer_id": peer_id,
                "name": name,
                "callsign": callsign,
                "kind": kind,
                "on_foot": on_foot,
                "body_id": body_id,
                "colony_id": colony_id,
                "sector": sector,
                "gender": str(req.get("gender") or "female"),
                "country_of_origin": str(req.get("country_of_origin") or "United States of America"),
                "country_code": str(req.get("country_code") or "USA"),
                "unit": _sanitize_text(req.get("unit") or "Edwards AFB Flight Test", 56),
                "aircraft_id": aid,
                "shader_idx": int(ALLOWED_PEER_AIRCRAFT[aid]),
                "role": _sanitize_text(req.get("role") or ("USA Human Co-Pilot" if kind == "human" else "USA AI Test-Pilot Wingmate"), 48),
                "accent_hex": accent,
                "hull_rgb": list(req.get("hull_rgb") or [0.05, 0.06, 0.09, 1.0])[:4],
                "exhaust_rgb": list(req.get("exhaust_rgb") or [0.38, 0.72, 2.85, 0.75])[:4],
                "reflex_ms": float(req.get("reflex_ms", 128.0)),
                "endurance_stamina": float(req.get("endurance_stamina", 0.995)),
                "speed_envelope_composure": float(req.get("speed_envelope_composure", 0.996)),
                "surgical_accuracy": float(req.get("surgical_accuracy", 0.996)),
                "agsm_breath_hold_s": float(req.get("agsm_breath_hold_s", 100.0)),
                "icarus_grit": float(req.get("icarus_grit", 0.996)),
                "x": x0, "y": y0, "z": z0,
                "prev_x": x0, "prev_y": y0, "prev_z": z0,
                "vx": 0.0, "vy": 0.0, "vz": 0.0,
                "prev_vx": 0.0, "prev_vy": 0.0, "prev_vz": 0.0,
                "yaw": _clamp_finite(req.get("yaw", 0.0 if on_foot else -0.20), -3.2, 3.2, -0.20),
                "pitch": _clamp_finite(req.get("pitch", 0.0 if on_foot else 0.16), -1.5, 1.5, 0.16),
                "roll": _clamp_finite(req.get("roll", 0.0), -2.2, 2.2, 0.0),
                "throttle": _clamp_finite(req.get("throttle", 0.0 if on_foot else 0.72), 0.0, 1.0, 0.72),
                "emote": _sanitize_text(req.get("emote") or ("idle" if on_foot else "fly"), 16),
                "is_builtin_ai": bool(req.get("is_builtin_ai", False)),
                "orbit_params": dict(req.get("orbit_params") or {}),
                "last_seen": now,
                "last_update_t": now,
                "update_dt": 0.1,
            }
            is_new = peer_id not in self._peers
            self._peers[peer_id] = rec
            if is_new and not rec["is_builtin_ai"]:
                self._append_chat_locked(
                    sender="SYSTEM",
                    callsign="COMMONS",
                    kind="system",
                    text=f"{name} ({callsign}) joined in {aid.upper()} [{kind.upper()}].",
                )
            return {
                "ok": True,
                "peer_id": peer_id,
                "room_code": self.room_code,
                "active_world": self.active_world_id,
                "snapshot": self.snapshot(),
            }

    def leave_peer(self, peer_id: str) -> dict[str, Any]:
        with self._lock:
            p = self._peers.pop(str(peer_id or ""), None)
            if p:
                self._append_chat_locked("SYSTEM", "COMMONS", "system", f"{p['name']} ({p['callsign']}) departed.")
            return {"ok": True, "removed": p is not None}

    def update_peer_state(self, req: Mapping[str, Any], *, peer_ip: str = "127.0.0.1") -> dict[str, Any]:
        pid = str(req.get("peer_id") or "").strip()
        with self._lock:
            if not self._limiter.allow(f"state:{peer_ip}:{pid}", cost=1.0):
                return {"ok": False, "error": "rate_limited"}
            p = self._peers.get(pid)
            if p is None:
                return {"ok": False, "error": "unknown_peer"}
            now = time.monotonic()
            dt = max(0.02, min(1.5, now - float(p["last_update_t"])))
            on_foot = bool(req.get("on_foot", p.get("on_foot", False)))
            p["on_foot"] = on_foot
            if "body_id" in req and req["body_id"]:
                p["body_id"] = _slugify(str(req["body_id"]))
            if "colony_id" in req:
                p["colony_id"] = _sanitize_text(req.get("colony_id") or "", 48)
            if "sector" in req:
                p["sector"] = _sanitize_text(req.get("sector") or "", 64)
            if on_foot:
                nx = _clamp_finite(req.get("x", p["x"]), -48.0, 48.0, p["x"])
                ny = _clamp_finite(req.get("y", p["y"]), -8.0, 32.0, p["y"])
                nz = _clamp_finite(req.get("z", p["z"]), -48.0, 48.0, p["z"])
            else:
                nx = _clamp_finite(req.get("x", p["x"]), -28.0, 28.0, p["x"])
                ny = _clamp_finite(req.get("y", p["y"]), -8.0, 14.0, p["y"])
                nz = _clamp_finite(req.get("z", p["z"]), -36.0, -2.5, p["z"])
            p["prev_x"], p["prev_y"], p["prev_z"] = p["x"], p["y"], p["z"]
            p["prev_vx"], p["prev_vy"], p["prev_vz"] = p["vx"], p["vy"], p["vz"]
            p["vx"] = _clamp_finite(req.get("vx", (nx - p["x"]) / dt), -24.0, 24.0)
            p["vy"] = _clamp_finite(req.get("vy", (ny - p["y"]) / dt), -24.0, 24.0)
            p["vz"] = _clamp_finite(req.get("vz", (nz - p["z"]) / dt), -24.0, 24.0)
            p["x"], p["y"], p["z"] = nx, ny, nz
            p["yaw"] = _clamp_finite(req.get("yaw", p["yaw"]), -3.2, 3.2, p["yaw"])
            p["pitch"] = _clamp_finite(req.get("pitch", p["pitch"]), -1.5, 1.5, p["pitch"])
            p["roll"] = _clamp_finite(req.get("roll", p["roll"]), -2.2, 2.2, p["roll"])
            p["throttle"] = _clamp_finite(req.get("throttle", p["throttle"]), 0.0 if on_foot else 0.1, 1.0, p["throttle"])
            if "aircraft_id" in req:
                aid = str(req["aircraft_id"]).strip().lower()
                if aid in ALLOWED_PEER_AIRCRAFT:
                    p["aircraft_id"] = aid
                    p["shader_idx"] = int(ALLOWED_PEER_AIRCRAFT[aid])
            p["emote"] = _sanitize_text(req.get("emote", p["emote"]), 16)
            p["last_seen"] = now
            p["last_update_t"] = now
            p["update_dt"] = dt
            return {"ok": True, "peer_id": pid}

    # ------------------------------------------------------------------
    # CRDT Collaborative World Building & Custom World Creation (M46)
    # ------------------------------------------------------------------
    def place_shared_build(self, req: Mapping[str, Any], *, peer_ip: str = "127.0.0.1") -> dict[str, Any]:
        with self._lock:
            if not self._limiter.allow(f"build:{peer_ip}", cost=2.0):
                return {"ok": False, "error": "rate_limited"}
            kind = str(req.get("kind") or "quantum_crystal").strip().lower()
            if kind not in ALLOWED_BUILD_KINDS:
                kind = "quantum_crystal"
            builder = _sanitize_text(req.get("builder") or req.get("callsign") or "PILOT", 20).upper()
            bid = _sanitize_text(req.get("build_id") or f"prop_{len(self._builds):02d}_{secrets.token_hex(2)}", 28)
            in_ts = int(req.get("lamport_ts") or 0)
            self._lamport_clock = max(self._lamport_clock, in_ts) + 1
            rec: dict[str, Any] = {
                "build_id": bid,
                "kind": kind,
                "x": round(_clamp_finite(req.get("x", 0.0), -44.0, 44.0), 2),
                "y": round(_clamp_finite(req.get("y", 0.0), 0.0, 12.0), 2),
                "z": round(_clamp_finite(req.get("z", 6.0), -44.0, 44.0), 2),
                "yaw": round(_clamp_finite(req.get("yaw", 0.0), -3.2, 3.2), 3),
                "scale": round(_clamp_finite(req.get("scale", 1.15), 0.45, 2.2, 1.15), 2),
                "color_idx": int(req.get("color_idx", self._lamport_clock % 3)) % 3,
                "builder": builder,
                "lamport_ts": self._lamport_clock,
            }
            if req.get("body_id"):
                rec["body_id"] = _slugify(str(req["body_id"]))
            if req.get("colony_id"):
                rec["colony_id"] = _sanitize_text(req["colony_id"], 48)
            if req.get("hlc_ms") is not None:
                rec["hlc_ms"] = int(req["hlc_ms"])
            # CRDT LWW merge (M46): higher (lamport_ts, builder) wins deterministically!
            existing = self._builds.get(bid)
            if existing is None or (rec["lamport_ts"], rec["builder"]) >= (existing["lamport_ts"], existing["builder"]):
                if len(self._builds) >= MAX_SHARED_BUILDS and bid not in self._builds:
                    oldest = min(self._builds.values(), key=lambda b: b["lamport_ts"])["build_id"]
                    self._builds.pop(oldest, None)
                self._builds[bid] = rec
                w = self._worlds.get(self.active_world_id)
                if w is not None:
                    w["props"] = list(self._builds.values())[-MAX_SHARED_BUILDS:]
                self.save_world_blueprint(self.active_world_id)
                self._append_chat_locked(
                    sender=builder,
                    callsign=builder,
                    kind="build",
                    text=f"Built {kind.replace('_', ' ')} at ({rec['x']:+.1f}m, {rec['z']:+.1f}m) in {self._worlds[self.active_world_id]['name']}.",
                )
        if self._on_world_prop is not None:
            try:
                self._on_world_prop(dict(rec))
            except Exception:
                pass
        if self.skymesh is not None and not str(peer_ip).startswith("skymesh:"):
            try:
                self.skymesh.send_crdt_build(dict(rec))
            except Exception:
                pass
        return {"ok": True, "build": rec, "total_builds": len(self._builds)}

    def switch_or_create_world(self, req: Mapping[str, Any], *, peer_ip: str = "127.0.0.1") -> dict[str, Any]:
        with self._lock:
            if not self._limiter.allow(f"world:{peer_ip}", cost=3.0):
                return {"ok": False, "error": "rate_limited"}
            wid = _slugify(str(req.get("world_id") or req.get("name") or "starlight_sanctuary"))
            if wid not in self._worlds:
                # Brand-new custom world authored by a human or AI friend!
                wname = _sanitize_text(req.get("name") or wid.replace("_", " ").title(), 48)
                creator = _sanitize_text(req.get("creator") or "Zoe & Friends", 28)
                preset = _sanitize_text(req.get("studio_preset") or "nuclide_obsidian", 32)
                self._worlds[wid] = {
                    "id": wid,
                    "name": wname,
                    "creator": creator,
                    "tagline": _sanitize_text(req.get("tagline") or f"Custom world created by {creator}.", 120),
                    "studio_preset": preset,
                    "hangout_site": _sanitize_text(req.get("hangout_site") or "trappist_1e_promenade", 36),
                    "flight_mode": "cockpit",
                    "time_preset": _sanitize_text(req.get("time_preset") or "twilight", 16),
                    "props": list(req.get("props") or [
                        {"kind": "obsidian_spire", "x": -8.5, "y": 0.0, "z": 9.5, "scale": 1.3, "color_idx": 0, "builder": creator[:12].upper()},
                        {"kind": "obsidian_spire", "x": 8.5, "y": 0.0, "z": 9.5, "scale": 1.3, "color_idx": 1, "builder": creator[:12].upper()},
                        {"kind": "fire_bowl", "x": 0.0, "y": 0.0, "z": 6.0, "scale": 1.2, "color_idx": 1, "builder": creator[:12].upper()},
                    ])[:MAX_SHARED_BUILDS],
                }
            self.active_world_id = wid
            self._seed_world_builds(wid)
            self.save_world_blueprint(wid)
            world_obj = json.loads(json.dumps(self._worlds[wid]))
            self._append_chat_locked(
                "COMMONS", "WORLD", "system",
                f"Active Shared World -> {world_obj['name']} (by {world_obj['creator']}).",
            )
        if self._on_world_switch is not None:
            try:
                self._on_world_switch(world_obj)
            except Exception:
                pass
        return {"ok": True, "world": world_obj}

    def cycle_custom_world(self) -> dict[str, Any]:
        with self._lock:
            keys = list(self._worlds.keys())
            idx = keys.index(self.active_world_id) if self.active_world_id in keys else 0
            nxt = keys[(idx + 1) % len(keys)]
        return self.switch_or_create_world({"world_id": nxt})

    # ------------------------------------------------------------------
    # Shared Multiplayer Chat (Synced Across Browser, AI Friends & HUD)
    # ------------------------------------------------------------------
    def _append_chat_locked(self, sender: str, callsign: str, kind: str, text: str) -> dict[str, Any]:
        self._lamport_clock += 1
        entry = {
            "id": self._lamport_clock,
            "sender": _sanitize_text(sender, 28),
            "callsign": _sanitize_text(callsign, 16),
            "kind": _sanitize_text(kind, 12),
            "text": _sanitize_text(text, 240),
            "ts": round(time.time(), 2),
        }
        self._chat.append(entry)
        if len(self._chat) > MAX_CHAT_HISTORY:
            self._chat = self._chat[-MAX_CHAT_HISTORY:]
        return entry

    def post_chat(self, req: Mapping[str, Any], *, peer_ip: str = "127.0.0.1", allow_ai_reply: bool = True) -> dict[str, Any]:
        with self._lock:
            if not self._limiter.allow(f"chat:{peer_ip}", cost=2.0):
                return {"ok": False, "error": "rate_limited"}
            txt = _sanitize_text(req.get("text") or "", 240)
            if not txt:
                return {"ok": False, "error": "empty_message"}
            pid = str(req.get("peer_id") or "")
            peer = self._peers.get(pid)
            sender = _sanitize_text(req.get("sender") or (peer["name"] if peer else "Pilot"), 28)
            cs = _sanitize_text(req.get("callsign") or (peer["callsign"] if peer else sender.upper()[:10]), 16)
            kind = str(req.get("kind") or (peer["kind"] if peer else "human"))
            entry = self._append_chat_locked(sender, cs, kind, txt)

        if self._on_chat_message is not None:
            try:
                self._on_chat_message(dict(entry))
            except Exception:
                pass

        # Let Zoe or a friend reply warmly asynchronously if a human spoke!
        if allow_ai_reply and kind == "human" and self.ai_friends_enabled:
            threading.Thread(
                target=self._generate_ai_friend_reply,
                args=(sender, txt),
                daemon=True,
                name="vtg-mp-ai-reply",
            ).start()
        return {"ok": True, "message": entry}

    def _generate_ai_friend_reply(self, human_sender: str, prompt_text: str) -> None:
        """Query local Ollama (:11434) briefly if available, else crisp zero-token Zoe/Friend response."""
        friend = AI_FRIENDS_ROSTER[self._ai_chatter_cursor % len(AI_FRIENDS_ROSTER)]
        self._ai_chatter_cursor += 1
        reply_txt = ""
        try:
            body = json.dumps({
                "model": "gemma4:e4b",
                "prompt": (
                    f"You are {friend['name']} ({friend['callsign']}), a bold, commanding female United States of America "
                    f"USAF/USN/Edwards AFB non-sentient AI test-pilot wingmate flying {friend['aircraft_id'].upper()} "
                    f"with 125 ms reflexes and AGSM Icarus Grit. {human_sender} said: {prompt_text!r}. "
                    "Reply in 1 crisp, confident American test-pilot sentence (under 24 words, zero timid hedging, no em dashes)."
                ),
                "stream": False,
                "options": {"num_predict": 42, "temperature": 0.7},
            }).encode("utf-8")
            rq = urllib.request.Request(
                "http://127.0.0.1:11434/api/generate",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(rq, timeout=2.5) as resp:
                obj = json.loads(resp.read().decode("utf-8", errors="replace"))
                reply_txt = _sanitize_text(obj.get("response", ""), 200)
        except Exception:
            reply_txt = ""

        if not reply_txt:
            greets = list(friend["greetings"])
            reply_txt = greets[self._ai_chatter_cursor % len(greets)]

        with self._lock:
            entry = self._append_chat_locked(friend["name"], friend["callsign"], "ai_agent", reply_txt)
        if self._on_chat_message is not None:
            try:
                self._on_chat_message(dict(entry))
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Autonomous AI Friends Swarm Choreography (M47 Lissajous Flight!)
    # ------------------------------------------------------------------
    def spawn_ai_friends(self, *, include_sisters: bool = False) -> dict[str, Any]:
        with self._lock:
            self.ai_friends_enabled = True
            for fr in AI_FRIENDS_ROSTER:
                self.join_peer({**fr, "is_builtin_ai": True}, peer_ip="127.0.0.1")
            if include_sisters:
                for i, sp in enumerate(NINE_SISTER_EXTRA_PEERS):
                    ang = 0.78 * i
                    self.join_peer({
                        **sp,
                        "kind": "ai_agent",
                        "role": "9-Sister Honeycomb Wingmate",
                        "is_builtin_ai": True,
                        "orbit_params": {
                            "ax": 6.8 + (i % 3) * 1.4,
                            "ay": 1.1 + (i % 2) * 0.6,
                            "az": 3.0,
                            "cx": math.cos(ang) * 5.0,
                            "cy": 1.8 + (i % 3) * 0.7,
                            "cz": -11.5 - (i % 4) * 2.2,
                            "omega": 0.20 + 0.03 * i,
                            "phase": ang,
                        },
                    }, peer_ip="127.0.0.1")
            self._append_chat_locked(
                "Zoe", "ZOE-00", "ai_agent",
                "Edwards USA flight-test wing airborne! Zoe, Lyra, Sable, Kestrel & Vesper hold full airspace over Starlight Sanctuary. Join at /play/!",
            )
            return self.snapshot()

    def dismiss_ai_friends(self) -> dict[str, Any]:
        with self._lock:
            self.ai_friends_enabled = False
            for pid in [k for k, v in self._peers.items() if v.get("is_builtin_ai")]:
                self._peers.pop(pid, None)
            return self.snapshot()

    def _prune_stale_locked(self) -> None:
        now = time.monotonic()
        stale = [
            pid for pid, p in self._peers.items()
            if not p.get("is_builtin_ai") and (now - float(p.get("last_seen", now))) > PEER_TTL_S
        ]
        for pid in stale:
            self._peers.pop(pid, None)

    def step(self, dt: float) -> dict[str, Any]:
        """Advance smooth M47 Lissajous 3D flight for autonomous AI friends & prune stale remote peers."""
        if self.skymesh is not None:
            try:
                self.skymesh.poll(max_packets=32)
            except Exception:
                pass
        dt_c = max(0.001, min(0.10, float(dt)))
        with self._lock:
            self._sim_time += dt_c
            now = time.monotonic()
            self._prune_stale_locked()
            t = self._sim_time
            for p in self._peers.values():
                if not p.get("is_builtin_ai"):
                    continue
                op = p.get("orbit_params") or {}
                ax = float(op.get("ax", 5.2))
                ay = float(op.get("ay", 1.0))
                az = float(op.get("az", 2.8))
                cx = float(op.get("cx", 0.0))
                cy = float(op.get("cy", 1.4))
                cz = float(op.get("cz", -9.0))
                w = float(op.get("omega", 0.25))
                ph = float(op.get("phase", 0.0))
                # M47 smooth bounded Lissajous figure-8 trajectory!
                th = w * t + ph
                nx = cx + ax * math.sin(th)
                ny = cy + ay * math.sin(2.0 * th)
                nz = cz + az * math.cos(th)
                vx = ax * w * math.cos(th)
                vy = 2.0 * ay * w * math.cos(2.0 * th)
                vz = -az * w * math.sin(th)
                p["prev_x"], p["prev_y"], p["prev_z"] = p["x"], p["y"], p["z"]
                p["prev_vx"], p["prev_vy"], p["prev_vz"] = p["vx"], p["vy"], p["vz"]
                p["x"], p["y"], p["z"] = nx, ny, nz
                p["vx"], p["vy"], p["vz"] = vx, vy, vz
                # Smooth natural banking into Lissajous turns!
                p["yaw"] = -0.20 + math.atan2(vx, max(1.8, abs(vz) + 3.8)) * 0.65
                p["pitch"] = 0.16 + max(-0.32, min(0.32, vy * 0.22))
                p["roll"] = max(-0.78, min(0.78, -math.sin(th) * 0.48))
                p["throttle"] = 0.68 + 0.24 * (0.5 + 0.5 * math.cos(2.0 * th))
                p["last_seen"] = now
                p["last_update_t"] = now
        return self.snapshot()

    def build_gpu_peer_instances(self, *, max_peers: int = 8) -> list[dict[str, Any]]:
        """Emit Hermite-interpolated 3D GPU CAD render packets for live remote humans & AI friends."""
        now = time.monotonic()
        out: list[dict[str, Any]] = []
        with self._lock:
            # Render real connected humans first, then AI friends!
            ordered = sorted(
                self._peers.values(),
                key=lambda r: (0 if r["kind"] == "human" else 1, r["peer_id"]),
            )[:max_peers]
            for p in ordered:
                if p.get("is_builtin_ai"):
                    rx, ry, rz = float(p["x"]), float(p["y"]), float(p["z"])
                else:
                    dt = max(0.02, float(p.get("update_dt", 0.1)))
                    s = max(0.0, min(1.0, (now - float(p["last_update_t"])) / dt))
                    rx = hermite_interpolate_1d(p["prev_x"], p["prev_vx"], p["x"], p["vx"], s, dt)
                    ry = hermite_interpolate_1d(p["prev_y"], p["prev_vy"], p["y"], p["vy"], s, dt)
                    rz = hermite_interpolate_1d(p["prev_z"], p["prev_vz"], p["z"], p["vz"], s, dt)
                out.append({
                    "peer_id": p["peer_id"],
                    "name": p["name"],
                    "callsign": p["callsign"],
                    "kind": p["kind"],
                    "aircraft_id": p["aircraft_id"],
                    "shader_idx": int(p["shader_idx"]),
                    "tx": round(rx, 4),
                    "ty": round(ry, 4),
                    "tz": round(rz, 4),
                    "yaw": round(float(p["yaw"]), 4),
                    "pitch": round(float(p["pitch"]), 4),
                    "roll": round(float(p["roll"]), 4),
                    "throttle": round(float(p["throttle"]), 3),
                    "hull_rgb": list(p["hull_rgb"]),
                    "exhaust_rgb": list(p["exhaust_rgb"]),
                    "accent_hex": p["accent_hex"],
                })
        return out

    def project_peer_hud_tags(self, w: int, h: int, *, fov_y_deg: float = 54.0) -> list[dict[str, Any]]:
        """Project 3D flying friends into 2D screen coordinates for crisp floating HUD callsign tags."""
        insts = self.build_gpu_peer_instances()
        if not insts or w < 320 or h < 200:
            return []
        f = 1.0 / math.tan(math.radians(fov_y_deg) * 0.5)
        aspect = float(w) / max(1.0, float(h))
        tags: list[dict[str, Any]] = []
        for pi in insts:
            z = float(pi["tz"])
            if z >= -0.8:
                continue
            ndc_x = (float(pi["tx"]) * (f / aspect)) / (-z)
            ndc_y = ((float(pi["ty"]) + 0.55) * f) / (-z)
            if abs(ndc_x) > 0.94 or abs(ndc_y) > 0.88:
                continue
            sx = (ndc_x * 0.5 + 0.5) * w
            sy = (0.5 - ndc_y * 0.5) * h
            tags.append({
                "peer_id": pi["peer_id"],
                "callsign": pi["callsign"],
                "name": pi["name"],
                "kind": pi["kind"],
                "aircraft_id": pi["aircraft_id"],
                "accent_hex": pi["accent_hex"],
                "sx": round(sx, 1),
                "sy": round(sy, 1),
                "dist_m": round(abs(z) * 14.0, 1),
            })
        return tags

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            humans = sum(1 for p in self._peers.values() if p["kind"] == "human")
            ais = sum(1 for p in self._peers.values() if p["kind"] == "ai_agent")
            w = self._worlds.get(self.active_world_id, BUILTIN_CUSTOM_WORLDS["starlight_sanctuary"])
            peers_brief = [
                {
                    "peer_id": p["peer_id"],
                    "name": p["name"],
                    "callsign": p["callsign"],
                    "kind": p["kind"],
                    "gender": p.get("gender", "female"),
                    "country_of_origin": p.get("country_of_origin", "United States of America"),
                    "country_code": p.get("country_code", "USA"),
                    "unit": p.get("unit", "Edwards AFB Flight Test"),
                    "aircraft_id": p["aircraft_id"],
                    "role": p["role"],
                    "accent_hex": p["accent_hex"],
                    "reflex_ms": p.get("reflex_ms", 128.0),
                    "icarus_grit": p.get("icarus_grit", 0.996),
                    "agsm_breath_hold_s": p.get("agsm_breath_hold_s", 100.0),
                    "x": round(float(p["x"]), 2),
                    "y": round(float(p["y"]), 2),
                    "z": round(float(p["z"]), 2),
                    "yaw": round(float(p["yaw"]), 3),
                    "on_foot": bool(p.get("on_foot", False)),
                    "body_id": str(p.get("body_id") or ""),
                    "colony_id": str(p.get("colony_id") or ""),
                    "sector": str(p.get("sector") or ""),
                    "emote": str(p.get("emote") or "fly"),
                }
                for p in sorted(self._peers.values(), key=lambda r: (0 if r["kind"] == "human" else 1, r["peer_id"]))
            ]
            all_female = all(p.get("gender") == "female" for p in (*AI_FRIENDS_ROSTER, *NINE_SISTER_EXTRA_PEERS))
            all_usa = all(
                p.get("country_of_origin") == "United States of America" and p.get("country_code") == "USA"
                for p in (*AI_FRIENDS_ROSTER, *NINE_SISTER_EXTRA_PEERS)
            )
            rep: dict[str, Any] = {
                "contract": VTG12_MP_CONTRACT,
                "room_code": self.room_code,
                "active_world_id": self.active_world_id,
                "active_world_name": w["name"],
                "active_world_creator": w["creator"],
                "active_world_tagline": w["tagline"],
                "studio_preset": w["studio_preset"],
                "human_count": humans,
                "ai_count": ais,
                "total_peers": humans + ais,
                "ai_friends_enabled": self.ai_friends_enabled,
                "all_female_verified": all_female,
                "all_usa_verified": all_usa,
                "country_of_origin": "United States of America",
                "country_code": "USA",
                "lamport_clock": self._lamport_clock,
                "peers": peers_brief,
                "worlds": [
                    {"id": k, "name": v["name"], "creator": v["creator"], "prop_count": len(v.get("props") or [])}
                    for k, v in self._worlds.items()
                ],
                "builds": list(self._builds.values()),
                "chat": list(self._chat[-14:]),
                "skymesh": (self.skymesh.hud_summary() if self.skymesh is not None else None),
                "unclassified_public_sources_only": True,
                "simulation_only": True,
                **constitutional_metadata(),
            }
            rep["sha384"] = canonical_sha384(rep)
            return rep


# ============================================================================
# 5. Desktop-to-Desktop Join Client (--join http://<host>:8795 --token <tok>)
# ============================================================================
class MultiplayerJoinClient:
    """Background HTTP sync client allowing a desktop simulator to fly inside a remote VTG room."""

    def __init__(self, base_url: str, token: str, callsign: str = "PILOT-1", aircraft_id: str = "ag_seraph_x1") -> None:
        self.base_url = str(base_url or "").rstrip("/")
        self.token = str(token or "")
        self.callsign = _sanitize_text(callsign, 14).upper() or "PILOT-1"
        self.aircraft_id = aircraft_id if aircraft_id in ALLOWED_PEER_AIRCRAFT else "ag_seraph_x1"
        self.peer_id: str = ""
        self.connected: bool = False

    def _post(self, path: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        url = f"{self.base_url}{path}?token={self.token}"
        data = json.dumps(dict(payload), ensure_ascii=True).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=2.5) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def join(self) -> dict[str, Any]:
        res = self._post("/api/mp/join", {
            "kind": "human",
            "name": self.callsign,
            "callsign": self.callsign,
            "aircraft_id": self.aircraft_id,
        })
        if res.get("ok"):
            self.peer_id = str(res.get("peer_id") or "")
            self.connected = True
        return res

    def push_pose(self, x: float, y: float, z: float, yaw: float, pitch: float, roll: float, throttle: float) -> dict[str, Any]:
        if not self.connected or not self.peer_id:
            return {"ok": False, "error": "not_connected"}
        return self._post("/api/mp/state", {
            "peer_id": self.peer_id, "x": x, "y": y, "z": z,
            "yaw": yaw, "pitch": pitch, "roll": roll, "throttle": throttle,
        })


# ============================================================================
# 6. Zero-CDN Obsidian Browser Multiplayer Cockpit & World Builder (/play/<tok>)
# ============================================================================
def render_multiplayer_browser_html(token: str) -> str:
    """Single-file zero-CDN Obsidian browser multiplayer cockpit, radar, chat & world builder."""
    safe_tok = json.dumps(str(token or "")).replace("</", "<\\/")
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Cosmos &middot; Open Reality Multiplayer &middot; Nuclide Research |||</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:#0B0B0D;color:#F1F4F9;font-family:system-ui,-apple-system,Segoe UI,sans-serif;min-height:100vh;padding:14px}}
.wrap{{max-width:1180px;margin:0 auto;display:grid;gap:14px}}
.head{{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;background:#14161D;border:1px solid rgba(96,165,250,.35);border-radius:14px;padding:14px 18px}}
.brand{{font-weight:700;letter-spacing:.02em;font-size:16px}}
.b1{{color:#60A5FA}}.b2{{color:#F8F9FA}}.b3{{color:#F472B6}}
.grid{{display:grid;grid-template-columns:1.35fr 1fr;gap:14px}}
@media(max-width:860px){{.grid{{grid-template-columns:1fr}}}}
.card{{background:#14161D;border:1px solid rgba(255,255,255,.10);border-radius:14px;padding:14px;display:grid;gap:10px}}
.card h2{{font-size:13px;text-transform:uppercase;letter-spacing:.08em;color:#60A5FA}}
.row{{display:flex;gap:8px;flex-wrap:wrap;align-items:center}}
input,select{{background:#0B0B0D;color:#F8F9FA;border:1px solid rgba(255,255,255,.18);border-radius:8px;padding:8px 10px;font-size:13px}}
button{{background:#1D4ED8;color:#fff;border:none;border-radius:8px;padding:8px 12px;font-size:12px;font-weight:600;cursor:pointer}}
button.rose{{background:#DB2777}}button.ghost{{background:#1F2430;border:1px solid rgba(255,255,255,.14)}}
button:hover{{filter:brightness(1.12)}}
canvas{{width:100%;height:320px;background:#070A12;border-radius:10px;border:1px solid rgba(96,165,250,.28);touch-action:none}}
.list{{display:grid;gap:6px;max-height:180px;overflow:auto;font-size:12px}}
.pill{{background:#0F131E;border:1px solid rgba(255,255,255,.08);border-radius:8px;padding:6px 9px;display:flex;justify-content:space-between;gap:8px}}
.muted{{color:#9AA0A6;font-size:12px}}
.chatlog{{background:#0A0D14;border:1px solid rgba(255,255,255,.08);border-radius:10px;padding:10px;height:180px;overflow:auto;display:grid;gap:6px;font-size:12px;align-content:start}}
</style>
</head>
<body>
<div class="wrap">
  <div class="head">
    <div class="brand">Nuclide Research <span class="b1">|</span><span class="b2">|</span><span class="b3">|</span> &middot; GEM-N VTG Shared Human + AI Cosmos</div>
    <div id="statusBadge" class="muted">Connecting to Shared Room...</div>
  </div>

  <div class="card">
    <h2>1. Join Shared Cosmos (Humans &amp; AI Co-Pilots)</h2>
    <div class="row">
      <input id="inpName" value="Guest Pilot" placeholder="Your Name" maxlength="24"/>
      <input id="inpCS" value="STAR-1" placeholder="Callsign" maxlength="12" style="width:108px"/>
      <select id="selKind"><option value="human">Human Pilot</option><option value="ai_agent">AI Agent</option></select>
      <select id="selCraft">
        <option value="ag_seraph_x1">AG-X1 Obsidian Seraph</option>
        <option value="ag_lancer_a2">AG-A2 Aether Lancer</option>
        <option value="ag_helios_s3">AG-S3 Helios Horizon</option>
        <option value="ag_kronos_s4">AG-S4 Kronos Dart</option>
        <option value="ag_valkyrie_v5">AG-V5 Valkyrie Sovereign</option>
        <option value="f35x">F-35X Void Lightning</option>
        <option value="mig41">MiG-41 PAK DP</option>
        <option value="sr71">SR-71 Blackbird</option>
      </select>
      <button id="btnJoin">Join &amp; Fly Together</button>
    </div>
  </div>

  <div class="grid">
    <div class="card">
      <h2>2. Live 3D Shared Airspace Radar (Drag or WASD to Fly!)</h2>
      <canvas id="radar" width="680" height="320"></canvas>
      <div class="row">
        <button class="ghost" onclick="nudge(0,-1.5)">Forward (W)</button>
        <button class="ghost" onclick="nudge(-1.5,0)">Left (A)</button>
        <button class="ghost" onclick="nudge(1.5,0)">Right (D)</button>
        <button class="ghost" onclick="nudge(0,1.5)">Back (S)</button>
        <button class="rose" onclick="nudgeY(0.8)">Climb</button>
        <button class="ghost" onclick="nudgeY(-0.8)">Descend</button>
        <span id="myPos" class="muted">Join to fly live in 3D OpenGL</span>
      </div>
    </div>

    <div class="card">
      <h2>3. Shared World Builder &amp; Custom Worlds</h2>
      <div class="row">
        <select id="selWorld"></select>
        <button class="ghost" id="btnSwitchWorld">Load World</button>
      </div>
      <div class="row">
        <input id="inpNewWorld" placeholder="Invent a new world name..." maxlength="36" style="flex:1"/>
        <button class="rose" id="btnCreateWorld">Create World</button>
      </div>
      <div class="row">
        <button onclick="buildProp('obsidian_spire')">+ Spire</button>
        <button onclick="buildProp('bio_dome')">+ Bio-Dome</button>
        <button class="rose" onclick="buildProp('fire_bowl')">+ Fire Hearth</button>
        <button onclick="buildProp('quantum_crystal')">+ Crystal</button>
        <button class="ghost" onclick="buildProp('lounge_bench')">+ Lounge</button>
        <button class="ghost" onclick="buildProp('beacon_pillar')">+ Beacon</button>
        <button class="ghost" onclick="buildProp('holo_orrery')">+ Orrery</button>
      </div>
      <h2>Connected Humans &amp; AI Friends</h2>
      <div id="peerList" class="list"></div>
    </div>
  </div>

  <div class="card">
    <h2>4. Live Shared Comms (Humans + Zoe &amp; AI Friends)</h2>
    <div id="chatLog" class="chatlog"></div>
    <div class="row">
      <input id="inpChat" placeholder="Say hi to Zoe, Lyra, Sable, Kestrel, Vesper, or friends..." maxlength="220" style="flex:1"/>
      <button id="btnSendChat">Send</button>
    </div>
  </div>

  <div class="grid">
    <div class="card">
      <h2>5. Galactic World &amp; 361,119 Catalog Search + EVA</h2>
      <div id="owBodyActive" class="muted">Active Body: Earth KEDW · Catalog 361,119 Objects</div>
      <div class="row">
        <input id="inpOwSearch" placeholder="Search 361,119 stars, exoplanets, NGC, moons..." maxlength="64" style="flex:1"/>
        <button class="ghost" onclick="searchCatalog()">Search</button>
        <button class="rose" id="btnEvaToggle" data-on-foot="0" onclick="toggleEva()">[E] Disembark On Foot</button>
      </div>
      <div id="owCatalogList" class="list"></div>
      <h2>Galactic Colony Builder (10 Modules)</h2>
      <div class="row">
        <input id="inpColonyName" placeholder="Colony Name (optional)" maxlength="40" style="flex:1"/>
      </div>
      <div class="row">
        <button onclick="buildColonyModule('habitat_dome')">+ Habitat Dome</button>
        <button onclick="buildColonyModule('fusion_reactor')">+ Fusion Reactor</button>
        <button onclick="buildColonyModule('starport_pad')">+ Starport Pad</button>
        <button onclick="buildColonyModule('hydroponics_bay')">+ Hydroponics</button>
        <button class="ghost" onclick="buildColonyModule('comm_relay')">+ Comm Relay</button>
        <button class="ghost" onclick="buildColonyModule('obsidian_spire')">+ Obsidian Spire</button>
        <button class="ghost" onclick="buildColonyModule('quantum_beacon')">+ Quantum Beacon</button>
        <button class="ghost" onclick="buildColonyModule('lounge_plaza')">+ Lounge Plaza</button>
        <button class="rose" onclick="buildColonyModule('bio_dome')">+ Bio-Dome</button>
        <button class="rose" onclick="buildColonyModule('shield_emitter')">+ Shield Emitter</button>
      </div>
    </div>

    <div class="card">
      <h2>6. Galactic Player &amp; Colony Directory</h2>
      <div class="muted">1-Click Meet to warp face-to-face on planet surfaces, or Visit any star colony</div>
      <div id="owPlayerList" class="list"></div>
      <h2>Active Star Colonies</h2>
      <div id="owColonyList" class="list"></div>
    </div>
  </div>
</div>
<script>
const TOKEN = {safe_tok};
let peerId = "", me = {{x: 0.0, y: 1.2, z: -8.0, yaw: -0.2}}, snap = null;

async function api(path, body) {{
  const opt = body ? {{method:'POST', headers:{{'Content-Type':'application/json'}}, body: JSON.stringify(body)}} : {{method:'GET'}};
  const r = await fetch(path + '?token=' + encodeURIComponent(TOKEN), opt);
  return await r.json();
}}

document.getElementById('btnJoin').onclick = async () => {{
  const res = await api('/api/mp/join', {{
    name: document.getElementById('inpName').value,
    callsign: document.getElementById('inpCS').value,
    kind: document.getElementById('selKind').value,
    aircraft_id: document.getElementById('selCraft').value,
    x: me.x, y: me.y, z: me.z
  }});
  if (res.ok) {{
    peerId = res.peer_id;
    document.getElementById('myPos').textContent = 'Joined as ' + peerId + ' - drag radar or press WASD!';
    refresh();
  }}
}};

async function pushPose() {{
  if (!peerId) return;
  await api('/api/mp/state', {{peer_id: peerId, x: me.x, y: me.y, z: me.z, yaw: me.yaw, throttle: 0.8}});
}}
function nudge(dx, dz) {{ me.x = Math.max(-22, Math.min(22, me.x + dx)); me.z = Math.max(-32, Math.min(-3, me.z + dz)); pushPose(); }}
function nudgeY(dy) {{ me.y = Math.max(-4, Math.min(12, me.y + dy)); pushPose(); }}

window.addEventListener('keydown', e => {{
  if (document.activeElement && document.activeElement.tagName === 'INPUT') return;
  if (e.key === 'w' || e.key === 'W') nudge(0, -1.2);
  if (e.key === 's' || e.key === 'S') nudge(0, 1.2);
  if (e.key === 'a' || e.key === 'A') nudge(-1.2, 0);
  if (e.key === 'd' || e.key === 'D') nudge(1.2, 0);
}});

const cv = document.getElementById('radar'), ctx = cv.getContext('2d');
let dragging = false;
cv.onpointerdown = e => {{ dragging = true; moveFromPtr(e); }};
cv.onpointermove = e => {{ if (dragging) moveFromPtr(e); }};
window.onpointerup = () => {{ dragging = false; }};
function moveFromPtr(e) {{
  if (!peerId) return;
  const r = cv.getBoundingClientRect();
  const nx = ((e.clientX - r.left) / r.width - 0.5) * 32;
  const nz = -4 - ((e.clientY - r.top) / r.height) * 24;
  me.x = Math.max(-22, Math.min(22, nx));
  me.z = Math.max(-32, Math.min(-3, nz));
  pushPose();
}}

async function buildProp(kind) {{
  const ang = Math.random() * Math.PI * 2, rad = 5.5 + Math.random() * 8.5;
  await api('/api/mp/build', {{
    kind, x: +(Math.cos(ang)*rad).toFixed(1), z: +(Math.sin(ang)*rad).toFixed(1),
    builder: document.getElementById('inpCS').value || 'PILOT'
  }});
  refresh();
}}

document.getElementById('btnSwitchWorld').onclick = async () => {{
  await api('/api/mp/world', {{world_id: document.getElementById('selWorld').value}});
  refresh();
}};

document.getElementById('btnCreateWorld').onclick = async () => {{
  const nm = document.getElementById('inpNewWorld').value.trim();
  if (!nm) return;
  await api('/api/mp/world', {{name: nm, creator: document.getElementById('inpName').value || 'Pilot'}});
  document.getElementById('inpNewWorld').value = '';
  refresh();
}};

document.getElementById('btnSendChat').onclick = async () => {{
  const el = document.getElementById('inpChat'), t = el.value.trim();
  if (!t) return;
  el.value = '';
  await api('/api/mp/chat', {{peer_id: peerId, sender: document.getElementById('inpName').value, callsign: document.getElementById('inpCS').value, text: t}});
  refresh();
}};
document.getElementById('inpChat').onkeydown = e => {{ if (e.key === 'Enter') document.getElementById('btnSendChat').click(); }};

function drawRadar() {{
  ctx.fillStyle = '#070A12'; ctx.fillRect(0, 0, cv.width, cv.height);
  const cx = cv.width / 2, cy = cv.height * 0.55;
  ctx.strokeStyle = 'rgba(96,165,250,0.18)'; ctx.lineWidth = 1;
  for (const rr of [45, 95, 145]) {{ ctx.beginPath(); ctx.arc(cx, cy, rr, 0, Math.PI*2); ctx.stroke(); }}
  ctx.fillStyle = '#F8F9FA'; ctx.beginPath(); ctx.arc(cx, cy, 5, 0, Math.PI*2); ctx.fill();
  ctx.font = '11px monospace'; ctx.fillText('HOST LEAD', cx + 8, cy + 4);
  if (!snap) return;
  for (const b of (snap.builds || [])) {{
    const bx = cx + b.x * 8, by = cy - b.z * 6;
    ctx.fillStyle = 'rgba(253,214,99,0.55)'; ctx.fillRect(bx - 3, by - 3, 6, 6);
  }}
  for (const p of (snap.peers || [])) {{
    const px = cx + p.x * 16, py = cy + (p.z + 9) * 10;
    ctx.fillStyle = p.accent_hex || '#60A5FA';
    ctx.beginPath(); ctx.arc(px, py, p.kind === 'human' ? 6 : 5, 0, Math.PI*2); ctx.fill();
    ctx.fillStyle = '#F1F4F9';
    ctx.fillText(p.callsign + ' [' + p.aircraft_id.toUpperCase() + ']', px + 8, py + 4);
  }}
}}

async function refresh() {{
  try {{
    const res = await api('/api/mp/snapshot');
    if (!res.ok) return;
    snap = res.snapshot;
    document.getElementById('statusBadge').textContent =
      'ROOM ' + snap.room_code + ' · ' + snap.active_world_name + ' · ' + snap.human_count + ' Humans · ' + snap.ai_count + ' AI Friends';
    const sel = document.getElementById('selWorld');
    if (sel.options.length !== snap.worlds.length) {{
      sel.innerHTML = '';
      for (const w of snap.worlds) {{
        const o = document.createElement('option'); o.value = w.id; o.textContent = w.name + ' (' + w.creator + ')';
        if (w.id === snap.active_world_id) o.selected = true;
        sel.appendChild(o);
      }}
    }}
    const pl = document.getElementById('peerList'); pl.innerHTML = '';
    for (const p of snap.peers) {{
      const d = document.createElement('div'); d.className = 'pill';
      const s1 = document.createElement('span'); s1.textContent = p.name + ' (' + p.callsign + ')'; s1.style.color = p.accent_hex;
      const s2 = document.createElement('span'); s2.className = 'muted'; s2.textContent = p.aircraft_id.toUpperCase() + ' · ' + p.kind.toUpperCase();
      d.append(s1, s2); pl.appendChild(d);
    }}
    const cl = document.getElementById('chatLog'); cl.innerHTML = '';
    for (const m of snap.chat) {{
      const d = document.createElement('div');
      const b = document.createElement('strong'); b.textContent = m.callsign + ': ';
      b.style.color = m.kind === 'ai_agent' ? '#F472B6' : (m.kind === 'human' ? '#60A5FA' : '#FDD663');
      const sp = document.createElement('span'); sp.textContent = m.text;
      d.append(b, sp); cl.appendChild(d);
    }}
    cl.scrollTop = cl.scrollHeight;
    drawRadar();
  }} catch (e) {{}}
}}

async function searchCatalog() {{
  try {{
    const q = document.getElementById('inpOwSearch').value.trim();
    const res = await api('/api/openworld/bodies?q=' + encodeURIComponent(q) + '&limit=12');
    const box = document.getElementById('owCatalogList'); box.innerHTML = '';
    const rows = res.bodies || [];
    for (const b of rows) {{
      const d = document.createElement('div'); d.className = 'pill';
      const s = document.createElement('span');
      s.textContent = b.name + ' (' + Number(b.g_surf_m_s2 || 9.81).toFixed(2) + 'm/s2, ' + Math.round(Number(b.temp_k || 288)) + 'K)';
      const btn = document.createElement('button'); btn.textContent = 'Visit';
      btn.onclick = () => visitBody(b.body_id || b.catalog_uid || b.name);
      d.append(s, btn); box.appendChild(d);
    }}
  }} catch (e) {{}}
}}

async function visitBody(target) {{
  await api('/api/openworld/visit', {{body: target}});
  refreshOpenWorld();
}}

async function toggleEva() {{
  const btn = document.getElementById('btnEvaToggle');
  const act = (btn.dataset.onFoot === '1') ? 'board' : 'disembark';
  await api('/api/openworld/eva', {{action: act}});
  refreshOpenWorld();
}}

async function buildColonyModule(modKind) {{
  const bEl = document.getElementById('owBodyActive');
  const bodyId = (bEl && bEl.dataset.bodyId) ? bEl.dataset.bodyId : 'earth_kedw';
  const ang = Math.random() * Math.PI * 2, rad = 8.0 + Math.random() * 14.0;
  await api('/api/openworld/colonize', {{
    body: bodyId,
    name: document.getElementById('inpColonyName').value.trim(),
    module: modKind,
    x: +(Math.cos(ang) * rad).toFixed(1),
    z: +(Math.sin(ang) * rad).toFixed(1)
  }});
  refreshOpenWorld();
}}

async function meetPilot(callsign) {{
  await api('/api/openworld/meet', {{callsign}});
  refreshOpenWorld();
}}

async function refreshOpenWorld() {{
  try {{
    const [st, cols, pls] = await Promise.all([
      api('/api/openworld/status'),
      api('/api/openworld/colonies'),
      api('/api/openworld/players')
    ]);
    if (st && st.ok !== false) {{
      const b = st.active_body || {{}};
      const bEl = document.getElementById('owBodyActive');
      if (bEl) {{
        bEl.dataset.bodyId = b.body_id || 'earth_kedw';
        bEl.textContent = (b.name || 'Earth KEDW') + ' | g=' + Number(b.g_surf_m_s2 || 9.81).toFixed(2) + 'm/s2 | ' + (b.atmo_desc || 'N2/O2') + ' | Catalog ' + (st.catalog_total || 361119);
      }}
      const btn = document.getElementById('btnEvaToggle');
      if (btn) {{
        const onF = !!(st.eva && st.eva.on_foot);
        btn.dataset.onFoot = onF ? '1' : '0';
        btn.textContent = onF ? '[E] Board Parked Jet' : '[E] Disembark On Foot';
      }}
    }}
    if (cols && Array.isArray(cols.colonies)) {{
      const cl = document.getElementById('owColonyList'); cl.innerHTML = '';
      for (const c of cols.colonies) {{
        const d = document.createElement('div'); d.className = 'pill';
        const s = document.createElement('span');
        s.textContent = (c.name || c.body_name) + ' [' + c.tier + '] · Hab ' + Math.round(Number(c.habitability_score || 0)) + '% · Pop ' + (c.population_cap || 0);
        const btn = document.createElement('button'); btn.className = 'ghost'; btn.textContent = 'Visit';
        btn.onclick = () => visitBody(c.body_id);
        d.append(s, btn); cl.appendChild(d);
      }}
    }}
    if (pls && Array.isArray(pls.players)) {{
      const pl = document.getElementById('owPlayerList'); pl.innerHTML = '';
      for (const p of pls.players) {{
        const d = document.createElement('div'); d.className = 'pill';
        const s = document.createElement('span');
        s.textContent = p.callsign + ' @ ' + (p.body_id || 'flight') + (p.on_foot ? ' [EVA]' : ' [FLIGHT]');
        s.style.color = p.accent_hex || '#60A5FA';
        const btn = document.createElement('button'); btn.className = 'rose'; btn.textContent = 'Meet';
        btn.onclick = () => meetPilot(p.callsign);
        d.append(s, btn); pl.appendChild(d);
      }}
    }}
  }} catch (e) {{}}
}}
setInterval(refresh, 650);
setInterval(refreshOpenWorld, 1200);
refresh();
refreshOpenWorld();
searchCatalog();
</script>
</body>
</html>"""


def build_multiplayer_verification_report() -> dict[str, Any]:
    """Build SHA-384 sealed CLI verification packet for VTG v12.0 Shared Human+AI Multiplayer."""
    hub = SharedCosmosMultiplayerHub(enable_ai_friends=True)
    hub.join_peer({"name": "Guest Pilot", "callsign": "GUEST-1", "kind": "human", "aircraft_id": "ag_seraph_x1"})
    hub.place_shared_build({"kind": "bio_dome", "x": 6.5, "z": 8.0, "builder": "ZOE-00"})
    for _ in range(15):
        hub.step(0.05)
    sn = hub.snapshot()
    return {
        "contract": VTG12_MP_CONTRACT,
        "room_code": sn["room_code"],
        "active_world": sn["active_world_name"],
        "world_count": len(sn["worlds"]),
        "human_count": sn["human_count"],
        "ai_count": sn["ai_count"],
        "build_count": len(sn["builds"]),
        "snapshot_sha384": sn["sha384"],
        "unclassified_public_sources_only": True,
        "simulation_only": True,
        **constitutional_metadata(),
    }
