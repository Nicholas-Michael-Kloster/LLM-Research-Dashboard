"""GEM-N VTG v5.2 In-Game GEM-N World Studio & Live 3D Architect Engine.

Embeds a real, persistent, customizable GEM-N Studio right inside the 3D
Obsidian Optical Studio simulator so players can reshape the live OpenGL 4.6
world, physics, F-35X Void Lightning, EVA suit, and raymarched 3D architecture
in real time via:
  1. Physical 3D GEM-N Obsidian Terminal Kiosk in every walkable plaza ([E])
  2. Sleek right-side Obsidian Slide-Over GEM-N Studio Drawer (Tab / Header)
  3. Live In-Game Voice & Text Slash Commands (/build, /theme, /gravity,
     /ship, /suit, /preset, /gemn <natural language>)
  4. GrapheneOS / LAN Phone Web Controller (:8795) preset & build buttons

All saved studio worlds are SHA-384 sealed in ~/.local/share/gem-vtg/
gemn_world_studio.json with zero cloud tokens and full constitutional guardrails.

Constitutional invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import math
from pathlib import Path
import time
from typing import Any


VTG_STUDIO_CONTRACT = "gem-vtg5-in-game-gemn-studio/v5.2"
MAX_STUDIO_PROPS = 8
DEFAULT_STUDIO_SAVE_PATH = Path.home() / ".local" / "share" / "gem-vtg" / "gemn_world_studio.json"
KIOSK_WORLD_POS: tuple[float, float, float] = (4.6, 0.0, -6.8)


def _constitutional_meta() -> dict[str, bool]:
    return {
        "advisory_only": True,
        "clinical_action_authorized": False,
        "cure_claim": False,
        "wet_lab_validation_required": True,
        "sentience_claimed": False,
        "zoe_clone_claimed": False,
        "l5_agi_qualified": False,
    }


def _canonical_sha384(payload: dict[str, Any]) -> str:
    clean = {k: v for k, v in payload.items() if k != "sha384"}
    blob = json.dumps(clean, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha384(blob).hexdigest()


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(v)))


# ---------------------------------------------------------------------------
# Curated Optical Triad Palettes, Ship Finishes, Suit Styles & 3D Prop Types
# ---------------------------------------------------------------------------

STUDIO_PALETTES: dict[str, dict[str, Any]] = {
    "nuclide_obsidian": {
        "name": "Nuclide Obsidian",
        "acc1": (0.231, 0.510, 0.965),  # #3B82F6 Optical Blue
        "acc2": (0.925, 0.282, 0.600),  # #EC4899 Nuclide Pink
        "hex1": "#3B82F6",
        "hex2": "#EC4899",
    },
    "solar_gold": {
        "name": "Solar Gold",
        "acc1": (1.000, 0.784, 0.310),  # #FFC84F Champagne Gold
        "acc2": (0.961, 0.486, 0.184),  # #F57C2F Solar Copper
        "hex1": "#FFC84F",
        "hex2": "#F57C2F",
    },
    "emerald_borealis": {
        "name": "Emerald Borealis",
        "acc1": (0.141, 0.925, 0.584),  # #24EC95 Aurora Emerald
        "acc2": (0.220, 0.780, 0.980),  # #38C7FA Glacial Cyan
        "hex1": "#24EC95",
        "hex2": "#38C7FA",
    },
    "violet_nebula": {
        "name": "Violet Nebula",
        "acc1": (0.620, 0.365, 1.000),  # #9E5DFF Deep Ultraviolet
        "acc2": (0.965, 0.322, 0.745),  # #F652BE Rose Plasma
        "hex1": "#9E5DFF",
        "hex2": "#F652BE",
    },
    "cryo_silver": {
        "name": "Cryo Silver",
        "acc1": (0.863, 0.910, 0.980),  # #DCE8FA Diamond Platinum
        "acc2": (0.365, 0.680, 1.000),  # #5DADFF Ice Cobalt
        "hex1": "#DCE8FA",
        "hex2": "#5DADFF",
    },
    "mars_dusk": {
        "name": "Mars Dusk",
        "acc1": (0.961, 0.400, 0.235),  # #F5663C Jezero Vermilion
        "acc2": (0.988, 0.765, 0.388),  # #FCC363 Horizon Amber
        "hex1": "#F5663C",
        "hex2": "#FCC363",
    },
}

PALETTE_ORDER: tuple[str, ...] = tuple(STUDIO_PALETTES.keys())

SHIP_FINISHES: dict[str, dict[str, Any]] = {
    "obsidian_carbon": {"name": "Obsidian Carbon", "rgb": (0.048, 0.056, 0.074), "hex": "#161B24"},
    "brushed_titanium": {"name": "Brushed Titanium", "rgb": (0.480, 0.520, 0.580), "hex": "#7B8594"},
    "liquid_pearl": {"name": "Liquid Pearl", "rgb": (0.840, 0.870, 0.920), "hex": "#D6DEEB"},
    "midnight_sapphire": {"name": "Midnight Sapphire", "rgb": (0.060, 0.165, 0.420), "hex": "#1E3A8A"},
    "stealth_crimson": {"name": "Stealth Crimson", "rgb": (0.360, 0.050, 0.125), "hex": "#7F1D3A"},
}

SHIP_FINISH_ORDER: tuple[str, ...] = tuple(SHIP_FINISHES.keys())

CANOPY_TINTS: dict[str, dict[str, Any]] = {
    "gold_ito": {"name": "Gold ITO", "code": 0, "rgb": (1.00, 0.78, 0.34)},
    "smoked_obsidian": {"name": "Smoked Obsidian", "code": 1, "rgb": (0.14, 0.16, 0.22)},
    "sapphire_prism": {"name": "Sapphire Prism", "code": 2, "rgb": (0.28, 0.64, 1.00)},
    "rose_quartz": {"name": "Rose Quartz", "code": 3, "rgb": (0.96, 0.38, 0.72)},
}

CANOPY_TINT_ORDER: tuple[str, ...] = tuple(CANOPY_TINTS.keys())

EXHAUST_THEMES: dict[str, dict[str, Any]] = {
    "optical_blue": {"name": "Optical Blue", "rgb": (0.28, 0.82, 2.85)},
    "nuclide_pink": {"name": "Nuclide Pink", "rgb": (2.65, 0.36, 1.48)},
    "emerald_ion": {"name": "Emerald Ion", "rgb": (0.24, 2.55, 1.28)},
    "solar_gold": {"name": "Solar Gold", "rgb": (2.75, 1.65, 0.36)},
    "ultraviolet": {"name": "Ultraviolet", "rgb": (1.55, 0.48, 2.85)},
}

EXHAUST_ORDER: tuple[str, ...] = tuple(EXHAUST_THEMES.keys())

SUIT_STYLES: dict[str, dict[str, Any]] = {
    "obsidian_studio": {"name": "Obsidian Studio", "rgb": (0.105, 0.125, 0.168), "hex": "#1B202B"},
    "pearl_explorer": {"name": "Pearl Explorer", "rgb": (0.820, 0.855, 0.905), "hex": "#D1DAE7"},
    "cobalt_pilot": {"name": "Cobalt Pilot", "rgb": (0.115, 0.275, 0.640), "hex": "#1D46A3"},
    "rose_vanguard": {"name": "Rose Vanguard", "rgb": (0.580, 0.145, 0.365), "hex": "#94255D"},
    "gold_commander": {"name": "Gold Commander", "rgb": (0.640, 0.485, 0.185), "hex": "#A37C2F"},
}

SUIT_STYLE_ORDER: tuple[str, ...] = tuple(SUIT_STYLES.keys())

VISOR_TINTS: dict[str, dict[str, Any]] = {
    "sapphire_chrome": {"name": "Sapphire Chrome", "code": 0},
    "gold_mirror": {"name": "Gold Mirror", "code": 1},
    "obsidian_stealth": {"name": "Obsidian Stealth", "code": 2},
    "rose_prism": {"name": "Rose Prism", "code": 3},
}

VISOR_TINT_ORDER: tuple[str, ...] = tuple(VISOR_TINTS.keys())

STUDIO_PROP_TYPES: dict[str, dict[str, Any]] = {
    "bio_dome": {
        "kind_id": 0,
        "name": "Crystal Bio-Dome",
        "short": "Bio-Dome",
        "default_scale": 1.0,
        "radius_m": 4.2,
    },
    "obsidian_spire": {
        "kind_id": 1,
        "name": "Obsidian Spire",
        "short": "Spire",
        "default_scale": 1.0,
        "radius_m": 2.4,
    },
    "fire_bowl": {
        "kind_id": 2,
        "name": "Plasma Fire-Bowl",
        "short": "Fire-Bowl",
        "default_scale": 1.0,
        "radius_m": 1.6,
    },
    "holo_orrery": {
        "kind_id": 3,
        "name": "Mini Holo-Orrery",
        "short": "Orrery",
        "default_scale": 1.0,
        "radius_m": 1.8,
    },
    "quantum_crystal": {
        "kind_id": 4,
        "name": "Quantum Crystal",
        "short": "Crystal",
        "default_scale": 1.0,
        "radius_m": 2.0,
    },
    "lounge_bench": {
        "kind_id": 5,
        "name": "Obsidian Bench",
        "short": "Bench",
        "default_scale": 1.0,
        "radius_m": 1.8,
    },
    "beacon_pillar": {
        "kind_id": 6,
        "name": "Triad Beacon",
        "short": "Beacon",
        "default_scale": 1.0,
        "radius_m": 1.4,
    },
    "gemn_kiosk": {
        "kind_id": 7,
        "name": "GEM-N Terminal",
        "short": "Kiosk",
        "default_scale": 1.0,
        "radius_m": 1.5,
    },
}

PROP_TYPE_ORDER: tuple[str, ...] = tuple(STUDIO_PROP_TYPES.keys())


@dataclass
class StudioProp:
    prop_id: int
    kind: str
    x: float
    y: float
    z: float
    yaw: float = 0.0
    scale: float = 1.0
    color_idx: int = 0  # 0=acc1 (primary), 1=acc2 (secondary), 2=silver-white

    def to_dict(self) -> dict[str, Any]:
        meta = STUDIO_PROP_TYPES.get(self.kind, STUDIO_PROP_TYPES["quantum_crystal"])
        return {
            "prop_id": int(self.prop_id),
            "kind": self.kind,
            "kind_id": int(meta["kind_id"]),
            "name": str(meta["name"]),
            "x": round(float(self.x), 3),
            "y": round(float(self.y), 3),
            "z": round(float(self.z), 3),
            "yaw": round(float(self.yaw), 4),
            "scale": round(float(self.scale), 3),
            "color_idx": int(self.color_idx) % 3,
        }


STUDIO_PRESETS: dict[str, dict[str, Any]] = {
    "nuclide_obsidian": {
        "name": "Nuclide Obsidian",
        "desc": "Museum-grade volcanic obsidian plaza, Blue/Silver/Pink Triad optics, 1.0x world gravity.",
        "palette_id": "nuclide_obsidian",
        "sun_elev_offset": 0.0,
        "aurora_intensity": 1.0,
        "haze_density": 1.0,
        "floor_wetness": 0.65,
        "star_brilliance": 1.0,
        "gravity_scale": 1.0,
        "walk_speed_mult": 1.0,
        "jump_mult": 1.0,
        "time_flow_mult": 1.0,
        "ship_finish": "obsidian_carbon",
        "canopy_tint": "gold_ito",
        "exhaust_theme": "optical_blue",
        "suit_style": "obsidian_studio",
        "visor_tint": "sapphire_chrome",
        "props": [],
    },
    "alien_utopia": {
        "name": "Alien Crystal Utopia",
        "desc": "Emerald Borealis curtains, 0.45x graceful low-G leaps, Liquid Pearl F-35X, crystal bio-dome & levitating quantum spire.",
        "palette_id": "emerald_borealis",
        "sun_elev_offset": 0.08,
        "aurora_intensity": 1.85,
        "haze_density": 1.15,
        "floor_wetness": 0.82,
        "star_brilliance": 1.35,
        "gravity_scale": 0.45,
        "walk_speed_mult": 1.25,
        "jump_mult": 1.20,
        "time_flow_mult": 1.15,
        "ship_finish": "liquid_pearl",
        "canopy_tint": "sapphire_prism",
        "exhaust_theme": "emerald_ion",
        "suit_style": "pearl_explorer",
        "visor_tint": "sapphire_chrome",
        "props": [
            {"kind": "bio_dome", "x": 11.2, "y": 0.0, "z": 5.5, "yaw": -0.4, "scale": 1.05, "color_idx": 0},
            {"kind": "quantum_crystal", "x": -6.8, "y": 0.0, "z": 7.4, "yaw": 0.2, "scale": 1.15, "color_idx": 1},
            {"kind": "beacon_pillar", "x": 7.8, "y": 0.0, "z": -7.5, "yaw": 0.0, "scale": 1.0, "color_idx": 0},
        ],
    },
    "zerog_lounge": {
        "name": "Zero-G Neon Lounge",
        "desc": "Violet Nebula ultraviolet sky, 0.16x moon-hop gravity, mirror-wet basalt floor, Rose Quartz F-35X, plasma fire-bowls & lounge.",
        "palette_id": "violet_nebula",
        "sun_elev_offset": -0.14,
        "aurora_intensity": 2.15,
        "haze_density": 0.85,
        "floor_wetness": 0.95,
        "star_brilliance": 1.75,
        "gravity_scale": 0.16,
        "walk_speed_mult": 1.35,
        "jump_mult": 1.35,
        "time_flow_mult": 0.85,
        "ship_finish": "midnight_sapphire",
        "canopy_tint": "rose_quartz",
        "exhaust_theme": "nuclide_pink",
        "suit_style": "rose_vanguard",
        "visor_tint": "rose_prism",
        "props": [
            {"kind": "fire_bowl", "x": -4.6, "y": 0.0, "z": -4.8, "yaw": 0.0, "scale": 1.0, "color_idx": 1},
            {"kind": "fire_bowl", "x": 4.6, "y": 0.0, "z": 7.6, "yaw": 0.0, "scale": 1.0, "color_idx": 0},
            {"kind": "quantum_crystal", "x": 8.6, "y": 0.0, "z": 4.2, "yaw": 0.5, "scale": 1.1, "color_idx": 1},
            {"kind": "lounge_bench", "x": -6.2, "y": 0.0, "z": -6.4, "yaw": 0.65, "scale": 1.05, "color_idx": 0},
        ],
    },
    "solar_sanctuary": {
        "name": "Solar Gold Sanctuary",
        "desc": "Champagne twilight glow, CNC Brushed Titanium F-35X, Obsidian Monolith Spires & golden beacons.",
        "palette_id": "solar_gold",
        "sun_elev_offset": -0.06,
        "aurora_intensity": 0.75,
        "haze_density": 1.40,
        "floor_wetness": 0.72,
        "star_brilliance": 0.90,
        "gravity_scale": 0.85,
        "walk_speed_mult": 1.10,
        "jump_mult": 1.05,
        "time_flow_mult": 0.75,
        "ship_finish": "brushed_titanium",
        "canopy_tint": "gold_ito",
        "exhaust_theme": "solar_gold",
        "suit_style": "gold_commander",
        "visor_tint": "gold_mirror",
        "props": [
            {"kind": "obsidian_spire", "x": -9.5, "y": 0.0, "z": 9.8, "yaw": 0.3, "scale": 1.1, "color_idx": 0},
            {"kind": "obsidian_spire", "x": 10.4, "y": 0.0, "z": 9.2, "yaw": -0.3, "scale": 1.0, "color_idx": 1},
            {"kind": "holo_orrery", "x": -5.6, "y": 0.0, "z": -5.2, "yaw": 0.0, "scale": 1.0, "color_idx": 0},
        ],
    },
    "cyber_aurora": {
        "name": "Cyber Aurora Sanctuary",
        "desc": "Cryo Silver & Glacial Borealis curtains at 2.2x intensity, 0.62x low-G leaps, symmetrical Quantum Crystal & Holo-Orrery sanctuary.",
        "palette_id": "cryo_silver",
        "sun_elev_offset": -0.10,
        "aurora_intensity": 2.20,
        "haze_density": 0.95,
        "floor_wetness": 0.88,
        "star_brilliance": 1.65,
        "gravity_scale": 0.62,
        "walk_speed_mult": 1.25,
        "jump_mult": 1.18,
        "time_flow_mult": 1.05,
        "ship_finish": "liquid_pearl",
        "canopy_tint": "sapphire_prism",
        "exhaust_theme": "optical_blue",
        "suit_style": "cobalt_pilot",
        "visor_tint": "sapphire_chrome",
        "props": [
            {"kind": "quantum_crystal", "x": -8.2, "y": 0.0, "z": 7.2, "yaw": 0.4, "scale": 1.15, "color_idx": 0},
            {"kind": "quantum_crystal", "x": 8.4, "y": 0.0, "z": 7.2, "yaw": -0.4, "scale": 1.15, "color_idx": 1},
            {"kind": "holo_orrery", "x": -6.2, "y": 0.0, "z": -5.5, "yaw": 0.0, "scale": 1.05, "color_idx": 0},
            {"kind": "beacon_pillar", "x": 8.6, "y": 0.0, "z": -6.4, "yaw": -0.5, "scale": 1.0, "color_idx": 1},
        ],
    },
    "mars_citadel": {
        "name": "Mars Obsidian Citadel",
        "desc": "Jezero Vermilion horizon dusk, 0.38x Martian gravity, Stealth Crimson F-35X, twin Obsidian Spires, Crystal Bio-Dome & Triad Beacon.",
        "palette_id": "mars_dusk",
        "sun_elev_offset": -0.04,
        "aurora_intensity": 0.90,
        "haze_density": 1.35,
        "floor_wetness": 0.58,
        "star_brilliance": 1.10,
        "gravity_scale": 0.38,
        "walk_speed_mult": 1.20,
        "jump_mult": 1.15,
        "time_flow_mult": 1.00,
        "ship_finish": "stealth_crimson",
        "canopy_tint": "gold_ito",
        "exhaust_theme": "solar_gold",
        "suit_style": "obsidian_studio",
        "visor_tint": "gold_mirror",
        "props": [
            {"kind": "obsidian_spire", "x": -9.8, "y": 0.0, "z": 8.6, "yaw": 0.25, "scale": 1.15, "color_idx": 0},
            {"kind": "obsidian_spire", "x": 9.8, "y": 0.0, "z": 8.6, "yaw": -0.25, "scale": 1.15, "color_idx": 1},
            {"kind": "bio_dome", "x": 11.4, "y": 0.0, "z": -1.6, "yaw": -0.8, "scale": 0.95, "color_idx": 0},
            {"kind": "beacon_pillar", "x": -7.6, "y": 0.0, "z": -6.2, "yaw": 0.45, "scale": 1.05, "color_idx": 0},
        ],
    },
    "midnight_obsidian": {
        "name": "Midnight Arrival",
        "desc": "Velvet midnight twilight, 1.95x pleated Blue-to-Pink geomagnetic aurora, 0.90 wet-obsidian mirror deck & symmetrical Triad Beacon sanctuary.",
        "palette_id": "nuclide_obsidian",
        "sun_elev_offset": -0.05,
        "aurora_intensity": 1.95,
        "haze_density": 0.92,
        "floor_wetness": 0.90,
        "star_brilliance": 1.70,
        "gravity_scale": 0.78,
        "walk_speed_mult": 1.15,
        "jump_mult": 1.15,
        "time_flow_mult": 1.00,
        "ship_finish": "obsidian_carbon",
        "canopy_tint": "sapphire_prism",
        "exhaust_theme": "optical_blue",
        "suit_style": "obsidian_studio",
        "visor_tint": "sapphire_chrome",
        "props": [
            {"kind": "beacon_pillar", "x": -8.4, "y": 0.0, "z": -5.6, "yaw": 0.42, "scale": 1.05, "color_idx": 0},
            {"kind": "beacon_pillar", "x":  8.8, "y": 0.0, "z": -5.6, "yaw": -0.42, "scale": 1.05, "color_idx": 1},
            {"kind": "quantum_crystal", "x": -7.6, "y": 0.0, "z": 8.4, "yaw": 0.30, "scale": 1.12, "color_idx": 0},
            {"kind": "quantum_crystal", "x":  7.6, "y": 0.0, "z": 8.4, "yaw": -0.30, "scale": 1.12, "color_idx": 1},
        ],
    },
    "orbital_prism": {
        "name": "Orbital Prism Deck",
        "desc": "Deep sapphire-silver cryo optics, 0.28x effortless orbital float, Liquid Pearl F-35X, twin Holo-Orreries & Obsidian Spires.",
        "palette_id": "cryo_silver",
        "sun_elev_offset": -0.12,
        "aurora_intensity": 1.65,
        "haze_density": 0.80,
        "floor_wetness": 0.94,
        "star_brilliance": 1.80,
        "gravity_scale": 0.28,
        "walk_speed_mult": 1.30,
        "jump_mult": 1.25,
        "time_flow_mult": 0.95,
        "ship_finish": "liquid_pearl",
        "canopy_tint": "sapphire_prism",
        "exhaust_theme": "optical_blue",
        "suit_style": "pearl_explorer",
        "visor_tint": "sapphire_chrome",
        "props": [
            {"kind": "obsidian_spire", "x": -9.6, "y": 0.0, "z": 8.2, "yaw": 0.28, "scale": 1.10, "color_idx": 0},
            {"kind": "obsidian_spire", "x":  9.6, "y": 0.0, "z": 8.2, "yaw": -0.28, "scale": 1.10, "color_idx": 1},
            {"kind": "holo_orrery", "x": -6.8, "y": 0.0, "z": -5.0, "yaw": 0.0, "scale": 1.05, "color_idx": 0},
            {"kind": "holo_orrery", "x":  8.2, "y": 0.0, "z": -4.6, "yaw": 0.0, "scale": 1.05, "color_idx": 1},
        ],
    },
}

PRESET_ORDER: tuple[str, ...] = tuple(STUDIO_PRESETS.keys())


class VtgInGameGemNStudio:
    """Real-time persistent In-Game GEM-N World Studio & 3D Architect."""

    def __init__(self, save_path: Path | str | None = None, *, autoload: bool = False) -> None:
        self.save_path: Path = Path(save_path) if save_path is not None else DEFAULT_STUDIO_SAVE_PATH
        self.preset_id: str = "nuclide_obsidian"
        self.palette_id: str = "nuclide_obsidian"
        self.sun_elev_offset: float = 0.0
        self.aurora_intensity: float = 1.0
        self.haze_density: float = 1.0
        self.floor_wetness: float = 0.65
        self.star_brilliance: float = 1.0
        self.gravity_scale: float = 1.0
        self.walk_speed_mult: float = 1.0
        self.jump_mult: float = 1.0
        self.time_flow_mult: float = 1.0
        self.ship_finish: str = "obsidian_carbon"
        self.canopy_tint: str = "gold_ito"
        self.exhaust_theme: str = "optical_blue"
        self.suit_style: str = "obsidian_studio"
        self.visor_tint: str = "sapphire_chrome"
        # Audio mixer controls
        self.master_gain: float = 0.82
        self.ambient_mix: float = 0.72
        self.voice_ducking: bool = True
        self.props: list[StudioProp] = []
        self._next_prop_id: int = 1
        self.last_architect_note: str = "GEM-N Studio online. Walk to the glowing terminal or press Tab anytime."
        self.last_saved_sha384: str = ""
        self.version_seq: int = 1
        if autoload and self.save_path.exists():
            self.load()

    def _bump(self) -> None:
        self.version_seq += 1

    # ------------------------------------------------------------------
    # Property Mutators (All Clamped & Validated)
    # ------------------------------------------------------------------

    def set_palette(self, palette_id: str) -> str:
        pid = str(palette_id or "").strip().lower()
        if pid not in STUDIO_PALETTES:
            pid = "nuclide_obsidian"
        self.palette_id = pid
        self._bump()
        return pid

    def set_atmosphere(
        self,
        *,
        sun_elev_offset: float | None = None,
        aurora_intensity: float | None = None,
        haze_density: float | None = None,
        floor_wetness: float | None = None,
        star_brilliance: float | None = None,
    ) -> dict[str, float]:
        if sun_elev_offset is not None:
            self.sun_elev_offset = _clamp(sun_elev_offset, -0.25, 0.55)
        if aurora_intensity is not None:
            self.aurora_intensity = _clamp(aurora_intensity, 0.0, 2.5)
        if haze_density is not None:
            self.haze_density = _clamp(haze_density, 0.0, 2.0)
        if floor_wetness is not None:
            self.floor_wetness = _clamp(floor_wetness, 0.0, 1.0)
        if star_brilliance is not None:
            self.star_brilliance = _clamp(star_brilliance, 0.2, 2.5)
        self._bump()
        return {
            "sun_elev_offset": round(self.sun_elev_offset, 3),
            "aurora_intensity": round(self.aurora_intensity, 3),
            "haze_density": round(self.haze_density, 3),
            "floor_wetness": round(self.floor_wetness, 3),
            "star_brilliance": round(self.star_brilliance, 3),
        }

    def set_physics(
        self,
        *,
        gravity_scale: float | None = None,
        walk_speed_mult: float | None = None,
        jump_mult: float | None = None,
        time_flow_mult: float | None = None,
    ) -> dict[str, float]:
        if gravity_scale is not None:
            self.gravity_scale = _clamp(gravity_scale, 0.05, 2.0)
        if walk_speed_mult is not None:
            self.walk_speed_mult = _clamp(walk_speed_mult, 0.5, 2.5)
        if jump_mult is not None:
            self.jump_mult = _clamp(jump_mult, 0.5, 2.5)
        if time_flow_mult is not None:
            self.time_flow_mult = _clamp(time_flow_mult, 0.0, 4.0)
        self._bump()
        return {
            "gravity_scale": round(self.gravity_scale, 3),
            "walk_speed_mult": round(self.walk_speed_mult, 3),
            "jump_mult": round(self.jump_mult, 3),
            "time_flow_mult": round(self.time_flow_mult, 3),
        }

    def set_ship_custom(
        self,
        *,
        ship_finish: str | None = None,
        canopy_tint: str | None = None,
        exhaust_theme: str | None = None,
    ) -> dict[str, str]:
        if ship_finish is not None and ship_finish in SHIP_FINISHES:
            self.ship_finish = ship_finish
        if canopy_tint is not None and canopy_tint in CANOPY_TINTS:
            self.canopy_tint = canopy_tint
        if exhaust_theme is not None and exhaust_theme in EXHAUST_THEMES:
            self.exhaust_theme = exhaust_theme
        self._bump()
        return {
            "ship_finish": self.ship_finish,
            "canopy_tint": self.canopy_tint,
            "exhaust_theme": self.exhaust_theme,
        }

    def set_suit_custom(
        self,
        *,
        suit_style: str | None = None,
        visor_tint: str | None = None,
    ) -> dict[str, str]:
        if suit_style is not None and suit_style in SUIT_STYLES:
            self.suit_style = suit_style
        if visor_tint is not None and visor_tint in VISOR_TINTS:
            self.visor_tint = visor_tint
        self._bump()
        return {"suit_style": self.suit_style, "visor_tint": self.visor_tint}

    def set_audio_mix(
        self,
        *,
        master_gain: float | None = None,
        ambient_mix: float | None = None,
        voice_ducking: bool | None = None,
    ) -> dict[str, Any]:
        if master_gain is not None:
            self.master_gain = _clamp(master_gain, 0.0, 1.5)
        if ambient_mix is not None:
            self.ambient_mix = _clamp(ambient_mix, 0.0, 1.5)
        if voice_ducking is not None:
            self.voice_ducking = bool(voice_ducking)
        self._bump()
        return {
            "master_gain": round(self.master_gain, 3),
            "ambient_mix": round(self.ambient_mix, 3),
            "voice_ducking": self.voice_ducking,
        }

    # ------------------------------------------------------------------
    # Live 3D Raymarched Custom Prop Builder (Up to 8 GPU Slots)
    # ------------------------------------------------------------------

    def spawn_prop(
        self,
        kind: str,
        *,
        x: float | None = None,
        y: float = 0.0,
        z: float | None = None,
        yaw: float = 0.0,
        scale: float = 1.0,
        color_idx: int | None = None,
        player_pos: tuple[float, float, float] = (0.0, 0.0, -10.0),
        player_yaw: float = 0.0,
        forward_dist_m: float = 5.6,
    ) -> StudioProp:
        k = str(kind or "quantum_crystal").strip().lower()
        if k not in STUDIO_PROP_TYPES:
            k = "quantum_crystal"
        meta = STUDIO_PROP_TYPES[k]
        if x is None or z is None:
            # Place cleanly forward of where the player is looking, clamped inside the promenade!
            dist = max(float(meta["radius_m"]) + 2.2, float(forward_dist_m))
            px = float(player_pos[0]) + math.sin(float(player_yaw)) * dist
            pz = float(player_pos[2]) + math.cos(float(player_yaw)) * dist
            r_now = math.hypot(px, pz)
            if r_now > 20.0:
                px *= 20.0 / r_now
                pz *= 20.0 / r_now
            # Avoid clipping right on top of the central Holo-Orrery (0, 2.0)
            if math.hypot(px, pz - 2.0) < float(meta["radius_m"]) + 2.6:
                px += 4.5 if px >= 0.0 else -4.5
            x, z = px, pz
        c_idx = (len(self.props) % 2) if color_idx is None else (int(color_idx) % 3)
        prop = StudioProp(
            prop_id=self._next_prop_id,
            kind=k,
            x=float(x),
            y=max(0.0, float(y)),
            z=float(z),
            yaw=float(yaw),
            scale=_clamp(scale, 0.45, 2.2),
            color_idx=c_idx,
        )
        self._next_prop_id += 1
        if len(self.props) >= MAX_STUDIO_PROPS:
            self.props.pop(0)
        self.props.append(prop)
        self.last_architect_note = f"Built {meta['name']} at ({prop.x:+.1f}m, {prop.z:+.1f}m) [{len(self.props)}/{MAX_STUDIO_PROPS} slots]."
        self._bump()
        return prop

    def undo_last_prop(self) -> StudioProp | None:
        if not self.props:
            self.last_architect_note = "No custom structures to undo."
            return None
        removed = self.props.pop()
        self.last_architect_note = f"Removed {STUDIO_PROP_TYPES.get(removed.kind, {}).get('name', removed.kind)}."
        self._bump()
        return removed

    def clear_props(self) -> int:
        n = len(self.props)
        self.props.clear()
        self.last_architect_note = f"Cleared {n} custom structure(s)."
        self._bump()
        return n

    def spawn_architectural_ring(
        self,
        kind: str = "obsidian_spire",
        *,
        count: int = 4,
        radius_m: float = 10.2,
        center: tuple[float, float] = (0.0, 2.0),
        scale: float = 1.0,
    ) -> list[StudioProp]:
        """Build a symmetrical architectural ring around the central Holo-Orrery Lounge."""
        k = str(kind or "obsidian_spire").strip().lower()
        if k not in STUDIO_PROP_TYPES:
            k = "obsidian_spire"
        n = max(2, min(MAX_STUDIO_PROPS, int(count)))
        rad = _clamp(radius_m, 6.2, 16.5)
        cx, cz = float(center[0]), float(center[1])
        built: list[StudioProp] = []
        base_ang = math.pi * 0.25  # 45-degree symmetry keeps spawn sightline & Kiosk clear!
        for i in range(n):
            ang = base_ang + (2.0 * math.pi * i) / n
            px = cx + math.cos(ang) * rad
            pz = cz + math.sin(ang) * rad
            # Keep safely away from physical 3D Kiosk at (4.6, -6.8)
            if math.hypot(px - KIOSK_WORLD_POS[0], pz - KIOSK_WORLD_POS[2]) < 2.8:
                px += 2.4
            yaw_in = math.atan2(cx - px, cz - pz)
            built.append(
                self.spawn_prop(
                    k,
                    x=px,
                    y=0.0,
                    z=pz,
                    yaw=yaw_in,
                    scale=scale,
                    color_idx=(i % 2),
                )
            )
        meta_name = STUDIO_PROP_TYPES[k]["name"]
        self.last_architect_note = f"Built {n}x {meta_name} Architectural Ring (r={rad:.1f}m) [{len(self.props)}/{MAX_STUDIO_PROPS} slots]."
        self._bump()
        return built

    def compute_physics_receipt(
        self,
        *,
        world_g_ms2: float = 9.12,
        jump_v0_ms: float = 4.35,
    ) -> dict[str, Any]:
        """Compute exact analytical jump kinematics & live SHA-384 blueprint fingerprint."""
        g_eff = max(0.05, float(world_g_ms2) * float(self.gravity_scale))
        v_launch = float(jump_v0_ms) * float(self.jump_mult)
        h_max_m = (v_launch * v_launch) / (2.0 * g_eff)
        t_air_s = (2.0 * v_launch) / g_eff
        snap_hash = _canonical_sha384(self.snapshot())
        return {
            "g_eff_ms2": round(g_eff, 4),
            "g_earth": round(g_eff / 9.80665, 3),
            "jump_apex_m": round(h_max_m, 3),
            "hang_time_s": round(t_air_s, 3),
            "prop_count": len(self.props),
            "max_props": MAX_STUDIO_PROPS,
            "sha384": snap_hash,
            "sha384_short": snap_hash[:12],
        }

    def apply_preset(self, preset_id: str) -> dict[str, Any]:
        pid = str(preset_id or "").strip().lower()
        if pid not in STUDIO_PRESETS:
            pid = "nuclide_obsidian"
        cfg = STUDIO_PRESETS[pid]
        self.preset_id = pid
        self.palette_id = str(cfg["palette_id"])
        self.sun_elev_offset = float(cfg["sun_elev_offset"])
        self.aurora_intensity = float(cfg["aurora_intensity"])
        self.haze_density = float(cfg["haze_density"])
        self.floor_wetness = float(cfg["floor_wetness"])
        self.star_brilliance = float(cfg["star_brilliance"])
        self.gravity_scale = float(cfg["gravity_scale"])
        self.walk_speed_mult = float(cfg["walk_speed_mult"])
        self.jump_mult = float(cfg["jump_mult"])
        self.time_flow_mult = float(cfg["time_flow_mult"])
        self.ship_finish = str(cfg["ship_finish"])
        self.canopy_tint = str(cfg["canopy_tint"])
        self.exhaust_theme = str(cfg["exhaust_theme"])
        self.suit_style = str(cfg["suit_style"])
        self.visor_tint = str(cfg["visor_tint"])
        self.props.clear()
        for p in cfg.get("props") or []:
            self.spawn_prop(
                str(p["kind"]),
                x=float(p["x"]),
                y=float(p.get("y", 0.0)),
                z=float(p["z"]),
                yaw=float(p.get("yaw", 0.0)),
                scale=float(p.get("scale", 1.0)),
                color_idx=int(p.get("color_idx", 0)),
            )
        self.last_architect_note = f"Loaded preset: {cfg['name']} ({len(self.props)} structures)."
        self._bump()
        return self.snapshot()

    # ------------------------------------------------------------------
    # Instant Zero-Latency Natural-Language AI World Architect
    # ------------------------------------------------------------------

    def apply_natural_language(
        self,
        prompt: str,
        *,
        player_pos: tuple[float, float, float] = (0.0, 0.0, -10.0),
        player_yaw: float = 0.0,
    ) -> dict[str, Any]:
        """Parse plain-English world/ship/suit/building directives into instant live 3D edits."""
        raw = str(prompt or "").strip()
        low = raw.lower()
        changes: list[str] = []

        if not low:
            return {"ok": False, "changes": [], "summary": "Enter a world vibe, gravity, ship finish, or structure to build."}

        # 1. Full presets
        if any(k in low for k in ("utopia", "crystal utopia")):
            self.apply_preset("alien_utopia")
            changes.append("Preset -> Alien Crystal Utopia")
        elif any(k in low for k in ("neon lounge", "zero-g lounge", "zerog lounge")):
            self.apply_preset("zerog_lounge")
            changes.append("Preset -> Zero-G Neon Lounge")
        elif any(k in low for k in ("cyber aurora", "aurora sanctuary")):
            self.apply_preset("cyber_aurora")
            changes.append("Preset -> Cyber Aurora Sanctuary")
        elif any(k in low for k in ("citadel", "mars citadel", "obsidian citadel")):
            self.apply_preset("mars_citadel")
            changes.append("Preset -> Mars Obsidian Citadel")
        elif any(k in low for k in ("sanctuary", "gold sanctuary")):
            self.apply_preset("solar_sanctuary")
            changes.append("Preset -> Solar Gold Sanctuary")
        elif any(k in low for k in ("reset world", "reset studio", "default obsidian", "clean obsidian")):
            self.apply_preset("nuclide_obsidian")
            changes.append("Preset -> Nuclide Obsidian")

        # 2. Palettes
        if any(k in low for k in ("violet", "purple", "nebula", "cyber")):
            self.set_palette("violet_nebula")
            changes.append("Palette -> Violet Nebula")
        elif any(k in low for k in ("emerald", "borealis", "green aurora", "jade")):
            self.set_palette("emerald_borealis")
            changes.append("Palette -> Emerald Borealis")
        elif any(k in low for k in ("solar gold", "golden sky", "gold theme", "champagne")):
            self.set_palette("solar_gold")
            changes.append("Palette -> Solar Gold")
        elif any(k in low for k in ("cryo", "silver", "platinum", "ice")):
            self.set_palette("cryo_silver")
            changes.append("Palette -> Cryo Silver")
        elif any(k in low for k in ("mars dusk", "vermilion", "crimson dusk")):
            self.set_palette("mars_dusk")
            changes.append("Palette -> Mars Dusk")
        elif any(k in low for k in ("nuclide", "obsidian theme", "blue pink")):
            self.set_palette("nuclide_obsidian")
            changes.append("Palette -> Nuclide Obsidian")

        # 3. Physics & Gravity
        if any(k in low for k in ("zero-g", "zero g", "zerog", "weightless", "microgravity")):
            self.set_physics(gravity_scale=0.10, jump_mult=1.35)
            changes.append("Gravity -> 0.10x (Near Zero-G)")
        elif any(k in low for k in ("low-g", "low g", "moon", "lunar", "floaty")):
            self.set_physics(gravity_scale=0.22, jump_mult=1.25)
            changes.append("Gravity -> 0.22x (Lunar Hop)")
        elif any(k in low for k in ("heavy", "high-g", "high g", "jupiter")):
            self.set_physics(gravity_scale=1.75)
            changes.append("Gravity -> 1.75x (Heavy-G)")
        elif "normal gravity" in low or "1g" in low:
            self.set_physics(gravity_scale=1.0, jump_mult=1.0)
            changes.append("Gravity -> 1.00x")

        if any(k in low for k in ("turbo", "super speed", "fast walk", "hyper speed")):
            self.set_physics(walk_speed_mult=2.0)
            changes.append("Walk Speed -> 2.0x")
        if any(k in low for k in ("slow-mo", "slow mo", "bullet time")):
            self.set_physics(time_flow_mult=0.25)
            changes.append("Time Flow -> 0.25x")
        elif any(k in low for k in ("freeze time", "pause time")):
            self.set_physics(time_flow_mult=0.0)
            changes.append("Time Flow -> Frozen")
        elif any(k in low for k in ("fast forward", "timelapse", "hyperlapse")):
            self.set_physics(time_flow_mult=3.0)
            changes.append("Time Flow -> 3.0x")

        # 4. Atmosphere & Lighting
        if any(k in low for k in ("max aurora", "huge aurora", "bright aurora", "aurora")):
            self.set_atmosphere(aurora_intensity=2.1)
            changes.append("Aurora -> 2.1x")
        if any(k in low for k in ("sunset", "dusk", "low sun", "twilight")):
            self.set_atmosphere(sun_elev_offset=-0.12)
            changes.append("Sun -> Low Twilight")
        elif any(k in low for k in ("night", "midnight", "deep dark")):
            self.set_atmosphere(sun_elev_offset=-0.24, star_brilliance=2.1)
            changes.append("Sky -> Deep Midnight Stars")
        elif any(k in low for k in ("high noon", "bright sun", "daylight")):
            self.set_atmosphere(sun_elev_offset=0.42)
            changes.append("Sun -> High Noon")
        if any(k in low for k in ("mirror", "wet", "rain", "glossy")):
            self.set_atmosphere(floor_wetness=0.96)
            changes.append("Floor -> Mirror-Wet Basalt")
        elif any(k in low for k in ("dry", "matte floor")):
            self.set_atmosphere(floor_wetness=0.10)
            changes.append("Floor -> Dry Matte Basalt")
        if any(k in low for k in ("fog", "mist", "hazy", "dreamy")):
            self.set_atmosphere(haze_density=1.75)
            changes.append("Haze -> 1.75x Atmospheric Mist")
        elif "clear sky" in low:
            self.set_atmosphere(haze_density=0.25)
            changes.append("Haze -> Crystal Clear")

        # 5. F-35X Ship & EVA Suit Customization
        if any(k in low for k in ("pearl ship", "white ship", "white f-35", "white f35")):
            self.set_ship_custom(ship_finish="liquid_pearl")
            changes.append("F-35X -> Liquid Pearl")
        elif any(k in low for k in ("titanium ship", "silver ship", "titanium f-35")):
            self.set_ship_custom(ship_finish="brushed_titanium")
            changes.append("F-35X -> Brushed Titanium")
        elif any(k in low for k in ("sapphire ship", "blue ship", "blue f-35")):
            self.set_ship_custom(ship_finish="midnight_sapphire")
            changes.append("F-35X -> Midnight Sapphire")
        elif any(k in low for k in ("crimson ship", "red ship", "ruby ship")):
            self.set_ship_custom(ship_finish="stealth_crimson")
            changes.append("F-35X -> Stealth Crimson")
        elif any(k in low for k in ("obsidian ship", "black ship", "stealth ship")):
            self.set_ship_custom(ship_finish="obsidian_carbon")
            changes.append("F-35X -> Obsidian Carbon")

        if "rose canopy" in low or "pink canopy" in low:
            self.set_ship_custom(canopy_tint="rose_quartz")
            changes.append("Canopy -> Rose Quartz")
        elif "sapphire canopy" in low or "blue canopy" in low:
            self.set_ship_custom(canopy_tint="sapphire_prism")
            changes.append("Canopy -> Sapphire Prism")
        elif "gold canopy" in low:
            self.set_ship_custom(canopy_tint="gold_ito")
            changes.append("Canopy -> Gold ITO")
        elif "smoked canopy" in low or "black canopy" in low:
            self.set_ship_custom(canopy_tint="smoked_obsidian")
            changes.append("Canopy -> Smoked Obsidian")

        if "pink exhaust" in low or "rose exhaust" in low or "pink thruster" in low:
            self.set_ship_custom(exhaust_theme="nuclide_pink")
            changes.append("Plasma -> Nuclide Pink")
        elif "green exhaust" in low or "emerald exhaust" in low:
            self.set_ship_custom(exhaust_theme="emerald_ion")
            changes.append("Plasma -> Emerald Ion")
        elif "gold exhaust" in low:
            self.set_ship_custom(exhaust_theme="solar_gold")
            changes.append("Plasma -> Solar Gold")
        elif "purple exhaust" in low or "violet exhaust" in low:
            self.set_ship_custom(exhaust_theme="ultraviolet")
            changes.append("Plasma -> Ultraviolet")

        if any(k in low for k in ("pearl suit", "white suit")):
            self.set_suit_custom(suit_style="pearl_explorer")
            changes.append("EVA Suit -> Pearl Explorer")
        elif any(k in low for k in ("gold suit", "commander suit")):
            self.set_suit_custom(suit_style="gold_commander", visor_tint="gold_mirror")
            changes.append("EVA Suit -> Gold Commander")
        elif any(k in low for k in ("rose suit", "pink suit")):
            self.set_suit_custom(suit_style="rose_vanguard", visor_tint="rose_prism")
            changes.append("EVA Suit -> Rose Vanguard")
        elif any(k in low for k in ("cobalt suit", "blue suit")):
            self.set_suit_custom(suit_style="cobalt_pilot")
            changes.append("EVA Suit -> Cobalt Pilot")
        elif any(k in low for k in ("obsidian suit", "black suit")):
            self.set_suit_custom(suit_style="obsidian_studio")
            changes.append("EVA Suit -> Obsidian Studio")

        # 6. Clear / Undo / Build 3D Structures
        if any(k in low for k in ("clear build", "clear all", "clear prop", "demolish")):
            n = self.clear_props()
            changes.append(f"Cleared {n} structure(s)")
        elif "undo" in low:
            rem = self.undo_last_prop()
            if rem is not None:
                changes.append(f"Undid {rem.kind}")

        build_map: tuple[tuple[str, tuple[str, ...]], ...] = (
            ("bio_dome", ("bio-dome", "biodome", "bio dome", "crystal dome", "greenhouse", "dome")),
            ("obsidian_spire", ("spire", "monolith", "tower", "obelisk")),
            ("fire_bowl", ("fire pit", "fire-bowl", "firebowl", "fire bowl", "hearth", "campfire")),
            ("holo_orrery", ("orrery", "holo table", "planet table", "hologram")),
            ("quantum_crystal", ("quantum crystal", "crystal", "diamond", "octahedron")),
            ("lounge_bench", ("bench", "sofa", "couch", "seat")),
            ("beacon_pillar", ("beacon", "pillar", "light post", "triad")),
            ("gemn_kiosk", ("kiosk", "terminal", "computer", "gem-n")),
        )
        ring_mode = any(k in low for k in ("ring of", "circle of", "plaza ring", "architectural ring", "4x ring"))
        spawn_offset = 0
        for pkind, kws in build_map:
            if any(kw in low for kw in kws):
                # Avoid triggering 'crystal' twice if 'crystal dome' already matched bio_dome
                if pkind == "quantum_crystal" and "crystal dome" in low and "quantum" not in low:
                    continue
                if ring_mode:
                    built_r = self.spawn_architectural_ring(pkind, count=4)
                    changes.append(f"Built {len(built_r)}x {STUDIO_PROP_TYPES[pkind]['name']} Ring")
                    ring_mode = False
                    spawn_offset += 1
                    continue
                ang = float(player_yaw) + (spawn_offset * 0.48 - (0.24 if spawn_offset else 0.0))
                prop = self.spawn_prop(
                    pkind,
                    player_pos=player_pos,
                    player_yaw=ang,
                    forward_dist_m=6.0 + spawn_offset * 1.4,
                )
                changes.append(f"Built {STUDIO_PROP_TYPES[pkind]['name']} ({prop.x:+.1f}m, {prop.z:+.1f}m)")
                spawn_offset += 1

        if not changes:
            self.last_architect_note = f"No direct rule matched '{raw[:48]}'. Try: 'low-g violet aurora with crystal dome and fire pit'."
            return {"ok": False, "changes": [], "summary": self.last_architect_note}

        summary = "GEM-N Architect applied: " + " | ".join(changes)
        self.last_architect_note = summary
        return {"ok": True, "changes": changes, "summary": summary, "snapshot": self.snapshot()}

    # ------------------------------------------------------------------
    # GPU Uniform Packet & SHA-384 Persistence
    # ------------------------------------------------------------------

    def build_gpu_uniform_packet(self) -> dict[str, Any]:
        pal = STUDIO_PALETTES.get(self.palette_id, STUDIO_PALETTES["nuclide_obsidian"])
        shf = SHIP_FINISHES.get(self.ship_finish, SHIP_FINISHES["obsidian_carbon"])
        can = CANOPY_TINTS.get(self.canopy_tint, CANOPY_TINTS["gold_ito"])
        exh = EXHAUST_THEMES.get(self.exhaust_theme, EXHAUST_THEMES["optical_blue"])
        sui = SUIT_STYLES.get(self.suit_style, SUIT_STYLES["obsidian_studio"])
        vis = VISOR_TINTS.get(self.visor_tint, VISOR_TINTS["sapphire_chrome"])

        prop_pos: list[float] = []
        prop_meta: list[float] = []
        for idx in range(MAX_STUDIO_PROPS):
            if idx < len(self.props):
                pr = self.props[idx]
                kid = float(STUDIO_PROP_TYPES.get(pr.kind, STUDIO_PROP_TYPES["quantum_crystal"])["kind_id"])
                prop_pos.extend([float(pr.x), float(pr.y), float(pr.z), float(pr.yaw)])
                prop_meta.extend([kid, float(pr.scale), float(pr.color_idx), 1.0])
            else:
                prop_pos.extend([0.0, -90.0, 0.0, 0.0])
                prop_meta.extend([0.0, 1.0, 0.0, 0.0])

        return {
            "acc1": [float(pal["acc1"][0]), float(pal["acc1"][1]), float(pal["acc1"][2]), float(self.star_brilliance)],
            "acc2": [float(pal["acc2"][0]), float(pal["acc2"][1]), float(pal["acc2"][2]), float(self.time_flow_mult)],
            "atmo": [
                float(self.sun_elev_offset),
                float(self.aurora_intensity),
                float(self.haze_density),
                float(self.floor_wetness),
            ],
            "ship": [float(shf["rgb"][0]), float(shf["rgb"][1]), float(shf["rgb"][2]), float(can["code"])],
            "exhaust": [float(exh["rgb"][0]), float(exh["rgb"][1]), float(exh["rgb"][2]), 1.0],
            "suit": [float(sui["rgb"][0]), float(sui["rgb"][1]), float(sui["rgb"][2]), float(vis["code"])],
            "prop_count": len(self.props),
            "prop_pos": prop_pos,
            "prop_meta": prop_meta,
        }

    def snapshot(self) -> dict[str, Any]:
        pal = STUDIO_PALETTES.get(self.palette_id, STUDIO_PALETTES["nuclide_obsidian"])
        return {
            "contract": VTG_STUDIO_CONTRACT,
            "version_seq": self.version_seq,
            "preset_id": self.preset_id,
            "palette_id": self.palette_id,
            "palette_name": str(pal["name"]),
            "sun_elev_offset": round(self.sun_elev_offset, 3),
            "aurora_intensity": round(self.aurora_intensity, 3),
            "haze_density": round(self.haze_density, 3),
            "floor_wetness": round(self.floor_wetness, 3),
            "star_brilliance": round(self.star_brilliance, 3),
            "gravity_scale": round(self.gravity_scale, 3),
            "walk_speed_mult": round(self.walk_speed_mult, 3),
            "jump_mult": round(self.jump_mult, 3),
            "time_flow_mult": round(self.time_flow_mult, 3),
            "ship_finish": self.ship_finish,
            "canopy_tint": self.canopy_tint,
            "exhaust_theme": self.exhaust_theme,
            "suit_style": self.suit_style,
            "visor_tint": self.visor_tint,
            "master_gain": round(self.master_gain, 3),
            "ambient_mix": round(self.ambient_mix, 3),
            "voice_ducking": bool(self.voice_ducking),
            "prop_count": len(self.props),
            "max_props": MAX_STUDIO_PROPS,
            "props": [p.to_dict() for p in self.props],
            "kiosk_pos": list(KIOSK_WORLD_POS),
            "last_architect_note": self.last_architect_note,
            **_constitutional_meta(),
        }

    def save(self, path: Path | str | None = None) -> dict[str, Any]:
        target = Path(path) if path is not None else self.save_path
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = self.snapshot()
        payload["saved_at_unix"] = round(time.time(), 3)
        payload["sha384"] = _canonical_sha384(payload)
        target.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        self.last_saved_sha384 = str(payload["sha384"])
        self.last_architect_note = f"Saved world studio ({len(self.props)} props, SHA-384 {self.last_saved_sha384[:12]})."
        return {"ok": True, "path": str(target), "sha384": self.last_saved_sha384}

    def load(self, path: Path | str | None = None) -> dict[str, Any]:
        target = Path(path) if path is not None else self.save_path
        if not target.exists():
            return {"ok": False, "error": "no_saved_studio", "path": str(target)}
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except Exception as exc:
            return {"ok": False, "error": str(exc), "path": str(target)}
        if not isinstance(raw, dict):
            return {"ok": False, "error": "invalid_json", "path": str(target)}
        expected = str(raw.get("sha384") or "")
        actual = _canonical_sha384(raw)
        if expected and expected != actual:
            return {"ok": False, "error": "sha384_mismatch", "path": str(target)}

        self.preset_id = str(raw.get("preset_id") or "nuclide_obsidian")
        self.set_palette(str(raw.get("palette_id") or "nuclide_obsidian"))
        self.set_atmosphere(
            sun_elev_offset=float(raw.get("sun_elev_offset", 0.0)),
            aurora_intensity=float(raw.get("aurora_intensity", 1.0)),
            haze_density=float(raw.get("haze_density", 1.0)),
            floor_wetness=float(raw.get("floor_wetness", 0.65)),
            star_brilliance=float(raw.get("star_brilliance", 1.0)),
        )
        self.set_physics(
            gravity_scale=float(raw.get("gravity_scale", 1.0)),
            walk_speed_mult=float(raw.get("walk_speed_mult", 1.0)),
            jump_mult=float(raw.get("jump_mult", 1.0)),
            time_flow_mult=float(raw.get("time_flow_mult", 1.0)),
        )
        self.set_ship_custom(
            ship_finish=str(raw.get("ship_finish") or "obsidian_carbon"),
            canopy_tint=str(raw.get("canopy_tint") or "gold_ito"),
            exhaust_theme=str(raw.get("exhaust_theme") or "optical_blue"),
        )
        self.set_suit_custom(
            suit_style=str(raw.get("suit_style") or "obsidian_studio"),
            visor_tint=str(raw.get("visor_tint") or "sapphire_chrome"),
        )
        self.set_audio_mix(
            master_gain=float(raw.get("master_gain", 0.82)),
            ambient_mix=float(raw.get("ambient_mix", 0.72)),
            voice_ducking=bool(raw.get("voice_ducking", True)),
        )
        self.props.clear()
        for p in list(raw.get("props") or [])[:MAX_STUDIO_PROPS]:
            if isinstance(p, dict):
                self.spawn_prop(
                    str(p.get("kind") or "quantum_crystal"),
                    x=float(p.get("x", 0.0)),
                    y=float(p.get("y", 0.0)),
                    z=float(p.get("z", 6.0)),
                    yaw=float(p.get("yaw", 0.0)),
                    scale=float(p.get("scale", 1.0)),
                    color_idx=int(p.get("color_idx", 0)),
                )
        self.last_saved_sha384 = actual
        self.last_architect_note = f"Loaded sealed studio ({len(self.props)} props, SHA-384 {actual[:12]})."
        self._bump()
        return {"ok": True, "path": str(target), "sha384": actual, "prop_count": len(self.props)}
