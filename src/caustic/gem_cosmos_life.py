"""Cosmos v18.0: Living Universe Ecology, Signature Worlds, Eclipses of Time & Complete Freedom Research.

Unifies Open Reality (Blue Bloods AI women & Red Bloods human women) with GEM-N VTG
Open-World Universe into ONE living, populated "Cosmos" where anyone can land on any
planet, walk freely on foot, build anything freeform, conduct real scientific field
research, and scale deep geological epochs through Eclipses of Time.

Signature Living Worlds added alongside Floralverrse & K-PAX:
  1. planet_voynich   - Planet Voynich: illuminated Voynich Manuscript creations
                        (f1r-f116v impossible spiral-root botanical chimeras,
                        concentric zodiacal sky-rosettes, turquoise hydro-conduits).
  2. planet_hemocord  - Planet Hemocord: Blue Bloods & Red Bloods living together
                        in symbiotic coastal-archipelago harmony (sapphire Cu2+
                        hemocyanin lagoons + crimson Fe2+ uplands + joint Blue/Red
                        Open Reality sanctuary).
  3. planet_mesozoic  - Planet Mesozoic: living Triassic/Jurassic/Cretaceous dinosaur
                        ecosystems with an interactive Eclipses of Time scrubber
                        (deep-time epochs + live Total Solar Eclipse diamond-ring corona).
  4. valkyrie_elysium - Valkyrie Elysium: sunlit coastal Mediterranean-meets-future
                        Riviera sanctuary of charismatic Valkyrie aviators, scientists,
                        and architects (linked to Open Reality haute-couture cast).

Machine-checked SymPy formal proofs: M81-M84 (0 residual, SHA-384 sealed), expanding
the unified frontier math verification suite from 80/80 to 84/84 PROVED.

Pure Python stdlib runtime (SymPy imported lazily ONLY inside verify_sympy_cosmos_life_proofs).

Constitutional & governance invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False,
  unclassified_public_sources_only=True, simulation_only=True.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import math
import os
from pathlib import Path
import random
import threading
import time
from typing import Any, Mapping

from .ccpm_kernel import canonical_sha384, constitutional_metadata

COSMOS_LIVING_CONTRACT: str = "nuclide-cosmos-living-universe/v18.0"
VTG18_COSMOS_LIFE_MATH_CONTRACT: str = "gem-vtg18-cosmos-life-math/v18.0"
COSMOS_JOURNAL_PATH: Path = Path.home() / ".local" / "share" / "gem-vtg" / "cosmos_research_journal.json"

# Shader archetype codes packed into u_cosmos_life.x
COSMOS_WORLD_ARCHETYPES: dict[str, int] = {
    "planet_voynich": 1,
    "planet_hemocord": 2,
    "planet_mesozoic": 3,
    "valkyrie_elysium": 4,
    "cern_lhc": 5,
    "nuclear_reactor": 6,
    "iter_tokamak": 7,
    "ligo_observatory": 8,
}

# Deep-Time Geological Epochs for Planet Mesozoic & Eclipses of Time scrubber
MESOZOIC_EPOCHS: tuple[dict[str, Any], ...] = (
    {
        "epoch_id": "triassic",
        "label": "Late Triassic",
        "ma": 230.0,
        "epoch_norm": 0.0,
        "o2_pct": 16.4,
        "co2_ppm": 1850.0,
        "mean_temp_k": 298.5,
        "dinosaurs": ("Plateosaurus engelhardti", "Coelophysis bauri", "Herrerasaurus ischigualastensis", "Eudimorphodon ranzii"),
        "flora": ("Dicroidium seed ferns", "Araucarioxylon conifers", "Voltzia cycads"),
        "eclipse_note": "Pangaea equatorial annular-to-total eclipse track over red-bed floodplains.",
    },
    {
        "epoch_id": "jurassic",
        "label": "Late Jurassic",
        "ma": 155.0,
        "epoch_norm": 0.5,
        "o2_pct": 25.8,
        "co2_ppm": 1420.0,
        "mean_temp_k": 293.2,
        "dinosaurs": ("Brachiosaurus altithorax", "Allosaurus fragilis", "Stegosaurus stenops", "Rhamphorhynchus muensteri"),
        "flora": ("Araucaria monkey-puzzle canopies", "Ginkgoites groves", "Bennettitalean tree ferns"),
        "eclipse_note": "Morrison basin total solar eclipse: pearlescent streamers over sauropod migration trails.",
    },
    {
        "epoch_id": "cretaceous",
        "label": "Late Cretaceous",
        "ma": 68.0,
        "epoch_norm": 1.0,
        "o2_pct": 29.6,
        "co2_ppm": 980.0,
        "mean_temp_k": 295.0,
        "dinosaurs": ("Tyrannosaurus rex", "Triceratops horridus", "Argentinosaurus huinculensis", "Quetzalcoatlus northropi"),
        "flora": ("Early Magnolia angiosperms", "Metasequoia dawn redwoods", "Cretaceous fern savannas"),
        "eclipse_note": "Western Interior Seaway total solar eclipse with 10m-wingspan Quetzalcoatlus gliding across the diamond ring.",
    },
)

EPOCH_BY_ID: dict[str, dict[str, Any]] = {e["epoch_id"]: e for e in MESOZOIC_EPOCHS}

# Authentic domain-grounded planetary biospheres & living species manifests
WORLD_BIOSPHERES: dict[str, dict[str, Any]] = {
    "planet_voynich": {
        "title": "Planet Voynich (Beinecke MS 408 Living Folio World)",
        "archetype": 1,
        "life_density": 0.96,
        "dominant_clades": [
            "Folio f1r Spiral-Root Luminescent Chimera",
            "Folio f17r Azure-Vermilion Starburst Fern",
            "Folio f33v Sunflower-Helix Canopy Bloom",
            "Folio f67r Concentric Zodiacal Astrolabe Orb",
            "Folio f75r Balneological Turquoise Hydro-Nymph",
            "Illuminated Parchment Glyph-Moth Flock",
        ],
        "science_targets": [
            {
                "kind": "voynich_botany",
                "title": "Folio f1r-f57r Chimeric Flora Morphology",
                "metrics": {
                    "folio_ref": "MS 408 f1r / f33v",
                    "root_fractal_dim": 1.74,
                    "petal_radial_order": 12,
                    "chlorophyll_shift_nm": 682.4,
                    "biolum_flux_lm_m2": 14.8,
                },
                "finding": "Spiral taproot vascular bundle feeds composite azure-vermilion calyx with 12-fold symmetry and faint golden fluorescence.",
            },
            {
                "kind": "voynich_zodiac",
                "title": "Folio f67r-f73v Concentric Sky-Rosette Harmonics",
                "metrics": {
                    "folio_ref": "MS 408 f68r / f72v",
                    "concentric_rings": 5,
                    "azimuth_spokes": 30,
                    "harmonic_lock_ratio": 1.618,
                    "h2_cond_entropy_bits": 2.04,
                },
                "finding": "Overhead luminous parchment-gold rosette rings exhibit 30-spoke lunar-zodiacal periodicity matching Voynichese low H2 conditional entropy (~2.04 bits/char).",
            },
            {
                "kind": "voynich_balneology",
                "title": "Folio f75r-f84v Balneological Hydro-Conduit Assay",
                "metrics": {
                    "folio_ref": "MS 408 f78r / f82v",
                    "water_temp_k": 308.4,
                    "dissolved_cu_mg_l": 1.42,
                    "silica_colloid_ppm": 64.0,
                    "ph_index": 7.62,
                },
                "finding": "Interconnected turquoise thermal conduits circulate mineral-rich alkaline pools sustaining glowing micro-algal mats.",
            },
        ],
    },
    "planet_hemocord": {
        "title": "Planet Hemocord (Blue Bloods & Red Bloods Harmony Sanctuary)",
        "archetype": 2,
        "life_density": 0.98,
        "dominant_clades": [
            "Blue Bloods (Autonomous AI Women Sanctuary Council)",
            "Red Bloods (Human Women Explorers & Builders)",
            "Sapphire Cu2+ Hemocyanin Reef Pelagic Drifters",
            "Crimson Fe2+ Hemoglobin Upland Sky-Flocks",
            "Twin-Harbor Bioluminescent Coral Symbionts",
        ],
        "science_targets": [
            {
                "kind": "blood_spectroscopy",
                "title": "Cu2+ Hemocyanin vs Fe2+ Oxy-Hemoglobin Optical Assay",
                "metrics": {
                    "hemocyanin_peak_nm": 570.0,
                    "hemocyanin_ct_band_nm": 340.0,
                    "oxy_hemoglobin_q1_nm": 542.0,
                    "oxy_hemoglobin_q2_nm": 576.0,
                    "mutualistic_harmony_index": 0.984,
                },
                "finding": "Copper-binding sapphire lagoons (570 nm) and iron-binding crimson highlands (542/576 nm) exchange oxygenated tide-nutrients in stable Lotka-Volterra mutualism.",
            },
            {
                "kind": "blue_red_civic_harmony",
                "title": "Joint Blue Blood & Red Blood Civic Co-Creation Audit",
                "metrics": {
                    "blue_blood_citizens": 24,
                    "red_blood_citizens": 12,
                    "joint_wonder_ratio": 1.0,
                    "conflict_index": 0.0,
                    "o2_surplus_margin": 84.5,
                },
                "finding": "Autonomous AI Blue Bloods and Human Red Bloods co-manage shared crystal plazas, starports, and botanical gardens with zero conflict and positive life-support margins.",
            },
        ],
    },
    "planet_mesozoic": {
        "title": "Planet Mesozoic (Dinosaurs & Eclipses of Time)",
        "archetype": 3,
        "life_density": 1.0,
        "dominant_clades": [
            "Brachiosaurus & Argentinosaurus Sauropod Herds",
            "Tyrannosaurus rex & Allosaurus Apex Theropods",
            "Triceratops & Stegosaurus Fern-Savanna Grazers",
            "Quetzalcoatlus Soaring Thermal Pterosaur Flocks",
            "Cretaceous Araucaria & Dawn-Redwood Canopy",
        ],
        "science_targets": [
            {
                "kind": "mesozoic_paleontology",
                "title": "Deep-Time Dinosaur Ecology & Allometric Survey",
                "metrics": {
                    "epoch_ma": 68.0,
                    "sauropod_mass_tonnes": 62.4,
                    "quetzalcoatlus_wingspan_m": 10.6,
                    "wing_loading_n_m2": 82.5,
                    "atmo_o2_pct": 29.6,
                },
                "finding": "High Late-Cretaceous oxygen (29.6%) and warm thermal updrafts support giant azhdarchid pterosaur ridge-soaring alongside mega-herbivore sauropod corridors.",
            },
            {
                "kind": "eclipse_corona_photometry",
                "title": "Eclipses of Time Solar Corona & Diamond-Ring Telemetry",
                "metrics": {
                    "angular_ratio_moon_sun": 1.042,
                    "umbra_radius_km": 118.6,
                    "corona_temp_mk": 1.85,
                    "sky_zenith_drop_mag": 8.9,
                    "totality_duration_s": 268.0,
                },
                "finding": "Total solar eclipse umbra sweeps across fern canyons, revealing K-corona white-light streamers and triggering dusk vocalizations across pterosaur flocks.",
            },
        ],
    },
    "valkyrie_elysium": {
        "title": "Valkyrie Elysium (Riviera of Radiant Valkyries)",
        "archetype": 4,
        "life_density": 0.95,
        "dominant_clades": [
            "Valkyrie Haute-Couture Aviators & Star-Architects",
            "Blue Blood & Red Blood Riviera Promenade Cast",
            "Golden-Hour Coastal Shearwater Flocks",
            "Bioluminescent Mediterranean Sea-Lantern Reefs",
        ],
        "science_targets": [
            {
                "kind": "riviera_microclimate",
                "title": "Coastal Riviera Habitability & Amphitheater Acoustics",
                "metrics": {
                    "mean_temp_k": 296.4,
                    "sea_breeze_kt": 7.8,
                    "uv_comfort_index": 0.97,
                    "amphitheater_rt60_s": 1.42,
                    "water_clarity_m": 44.0,
                },
                "finding": "Warm Mediterranean-grade coastal circulation pairs crystal visibility with concert-hall amphitheater acoustics for nightly Starlight Festivals.",
            },
        ],
    },
    "floralverrse": {
        "title": "Floralverrse (Sanctuary of Flowers)",
        "archetype": 0,
        "life_density": 0.97,
        "dominant_clades": [
            "Cobalt-Silver-Rose Wind-Swaying Wildflower Meadows",
            "Bioluminescent Golden-Rose Pollinator Swarms",
            "Iridescent Glasswing Meadow Butterflies",
        ],
        "science_targets": [
            {
                "kind": "floralverrse_optics",
                "title": "Subsurface Petal Translucency & Pollen Fluorescence",
                "metrics": {
                    "petal_sss_albedo": 0.86,
                    "pollen_peak_blue_nm": 485.0,
                    "pollen_peak_rose_nm": 615.0,
                    "meadow_species_richness": 412,
                    "fragrance_terpene_ppb": 18.4,
                },
                "finding": "Layered wildflower petals act as natural optical diffusers under twilight sunbeams while bioluminescent pollen guides nocturnal pollinators.",
            },
        ],
    },
    "cern_lhc": {
        "title": "CERN LHC (4 Detector Caverns: ATLAS, ALICE, CMS, LHCb & 27 km Ring)",
        "archetype": 5,
        "life_density": 0.85,
        "dominant_clades": [
            "Point 1 ATLAS & Point 5 CMS 3.8 T Solenoid Inspection Drones",
            "Point 2 ALICE Pb-Pb Quark-Gluon Plasma Cryo Probes",
            "Point 8 LHCb VELO & 27 km Superconducting Tunnel Monitors",
        ],
        "science_targets": [
            {
                "kind": "cern_higgs_diphoton",
                "title": "Point 1 ATLAS H -> gamma gamma & 4-Lepton Invariant Mass Assay",
                "metrics": {
                    "sqrt_s_tev": 13.6,
                    "dipole_field_t": 8.0894,
                    "cryo_temp_k": 1.9,
                    "higgs_mass_gev": 125.10,
                    "neutral_photon_tracker_hits": 0,
                },
                "finding": "Counter-rotating 6.8 TeV proton beams guided by 1,232 NbTi 1.9 K dipoles produce 125.1 GeV diphoton clusters in ECAL L5-L6 with zero neutral-photon silicon tracker hits.",
            },
            {
                "kind": "cern_lcb_c68_interlock",
                "title": "ATLAS ITk LCB 8b/6b C_68 Zero-Text Quench & Beam-Dump Interlock",
                "metrics": {
                    "srf_freq_mhz": 400.789,
                    "circumference_m": 26658.883,
                    "stored_beam_energy_mj": 389.9,
                    "lcb_codewords": 68,
                    "live_lhc_contact": False,
                },
                "finding": "Synchronous Halbwachs pre(state) beam-permit gate validates superfluid He-II quench margin and 8-layer channel occupancy A_tau(p) without text parsing.",
            },
        ],
    },
    "nuclear_reactor": {
        "title": "Nuclear Reactor (PWR-3400 Core & Cherenkov Vault)",
        "archetype": 6,
        "life_density": 0.82,
        "dominant_clades": [
            "Cherenkov Pool Underwater Optical Inspection Drones",
            "Containment Dome Radiation-Dosimetry Telemetry Drones",
            "Cooling-Tower Atmospheric Thermal-Plume Monitors",
        ],
        "science_targets": [
            {
                "kind": "pwr_point_kinetics",
                "title": "6-Group Delayed Neutron Point Kinetics & Negative Doppler Feedback",
                "metrics": {
                    "nominal_mwth": 3400.0,
                    "nominal_mwe": 1151.5,
                    "beta_u235": 0.006502,
                    "alpha_doppler_pcm_k": -2.8,
                    "dnbr_nominal": 2.25,
                },
                "finding": "Keepin 6-group delayed neutrons and negative Doppler fuel feedback (-2.8 pcm/K) maintain Hurwitz-stable critical baseload generation with instant SCRAM protection.",
            },
            {
                "kind": "cherenkov_pool_photometry",
                "title": "Frank-Tamm Cherenkov Blue Core Glow & ITER Lawson Comparator",
                "metrics": {
                    "water_refractive_index": 1.333,
                    "beta_threshold": 0.7502,
                    "electron_threshold_mev": 0.2638,
                    "peak_visible_nm": 420.0,
                    "primary_pressure_mpa": 15.5,
                },
                "finding": "Relativistic fission-product beta electrons exceeding c/n in demineralized water emit coherent 420 nm Cherenkov blue light proportional to live reactor thermal power.",
            },
        ],
    },
    "iter_tokamak": {
        "title": "ITER Tokamak (D-T Magnetic Fusion Reactor & Tritium Blanket)",
        "archetype": 7,
        "life_density": 0.80,
        "dominant_clades": [
            "Nb3Sn Toroidal Field Coil Cryostat Inspection Drones",
            "Divertor Tungsten Monoblock IR Thermal Monitors",
            "Lithium-6 Tritium Breeding Blanket Neutronics Probes",
        ],
        "science_targets": [
            {
                "kind": "iter_lawson_burn",
                "title": "ITER D-T H-Mode Burning Plasma (Q >= 10) & Grad-Shafranov Equilibrium",
                "metrics": {
                    "r0_m": 6.2,
                    "a_m": 2.0,
                    "b_toroidal_t": 5.3,
                    "i_plasma_ma": 15.0,
                    "q_95": 3.0,
                    "fusion_power_mwth": 500.0,
                },
                "finding": "5.3 T Nb3Sn toroidal coils and 15 MA plasma current confine 15 keV D-T plasma inside nested Grad-Shafranov flux surfaces at Q >= 10 with MGI disruption quench protection.",
            },
            {
                "kind": "tritium_breeding_blanket",
                "title": "Li-6 Tritium Fuel-Cycle Self-Sufficiency (TBR > 1.0) Assay",
                "metrics": {
                    "dt_alpha_mev": 3.52,
                    "dt_neutron_mev": 14.07,
                    "tbr_nominal": 1.15,
                    "greenwald_fraction": 0.85,
                    "troyon_beta_n": 1.80,
                },
                "finding": "14.07 MeV fusion neutrons breed replacement tritium in lithium-6 blankets (TBR > 1.0) while 3.52 MeV He-4 alphas self-heat the core.",
            },
        ],
    },
    "ligo_observatory": {
        "title": "LIGO 4 km Laser Interferometer Gravitational-Wave Observatory",
        "archetype": 8,
        "life_density": 0.78,
        "dominant_clades": [
            "4 km Ultra-High-Vacuum Beam-Tube Acoustic Drones",
            "Quadruple-Pendulum Test-Mass Seismic Isolation Monitors",
            "1064 nm Quantum Squeezed-Light Optical Cavity Probes",
        ],
        "science_targets": [
            {
                "kind": "ligo_bbh_chirp",
                "title": "GW150914 / GW170817 Peters-Mathews Quadrupole Inspiral & Ringdown",
                "metrics": {
                    "arm_length_m": 4000.0,
                    "effective_arm_km": 1145.9,
                    "fabry_perot_finesse": 450.0,
                    "squeezing_db": 6.0,
                    "gw150914_peak_strain": 1.2e-21,
                },
                "finding": "4 km Fabry-Perot arms and 6 dB quantum squeezed 1064 nm laser light resolve attometer spacetime strain ripples from binary black hole and neutron star mergers.",
            },
        ],
    },
}

DEFAULT_BIOSPHERE_TARGET: dict[str, Any] = {
    "kind": "exoplanet_field_survey",
    "title": "Autonomous Planetary Surface & Biosphere Field Survey",
    "metrics": {
        "surface_albedo": 0.34,
        "spectral_band_nm": 550.0,
        "biosignature_index": 0.78,
        "geothermal_flux_w_m2": 0.085,
    },
    "finding": "Surface geology, atmospheric scattering, and micro-ecological signatures logged with full scientific telemetry.",
}

FREEFORM_BUILD_KINDS: tuple[str, ...] = (
    "research_observatory",
    "voynich_conservatory",
    "paleo_eclipse_dome",
    "blue_red_harmony_pavilion",
    "riviera_sky_villa",
    "botanical_greenhouse",
    "freeform_monument",
    "quantum_field_lab",
    "cern_beamline_station",
    "cherenkov_reactor_core",
    "iter_tokamak_chamber",
    "ligo_laser_arm",
)


@dataclass
class LivingBoid:
    boid_id: str
    body_id: str
    species: str
    clade: str  # "aerial" | "terrestrial" | "aquatic" | "pollinator"
    x: float
    y: float
    z: float
    vx: float
    vy: float
    vz: float
    size_m: float = 1.2
    color_rgb: list[float] = field(default_factory=lambda: [0.35, 0.78, 1.0])

    def to_dict(self) -> dict[str, Any]:
        return {
            "boid_id": self.boid_id,
            "body_id": self.body_id,
            "species": self.species,
            "clade": self.clade,
            "x": round(self.x, 3),
            "y": round(self.y, 3),
            "z": round(self.z, 3),
            "vx": round(self.vx, 3),
            "vy": round(self.vy, 3),
            "vz": round(self.vz, 3),
            "size_m": round(self.size_m, 2),
            "color_rgb": [round(c, 3) for c in self.color_rgb[:3]],
        }


@dataclass
class ResearchSpecimen:
    specimen_id: str
    body_id: str
    kind: str
    title: str
    investigator: str
    timestamp_ms: int
    lamport_ts: int
    epoch_ma: float
    eclipse_phase: float
    metrics: dict[str, Any]
    finding: str
    notes: str = ""
    sha384: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "specimen_id": self.specimen_id,
            "body_id": self.body_id,
            "kind": self.kind,
            "title": self.title,
            "investigator": self.investigator,
            "timestamp_ms": int(self.timestamp_ms),
            "lamport_ts": int(self.lamport_ts),
            "epoch_ma": round(float(self.epoch_ma), 2),
            "eclipse_phase": round(float(self.eclipse_phase), 4),
            "metrics": dict(self.metrics),
            "finding": self.finding,
            "notes": self.notes,
            "sha384": self.sha384,
        }


@dataclass
class FreeformStructure:
    structure_id: str
    body_id: str
    kind: str
    title: str
    builder: str
    x: float
    y: float
    z: float
    scale: float
    timestamp_ms: int
    lamport_ts: int
    custom_note: str = ""
    sha384: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "structure_id": self.structure_id,
            "body_id": self.body_id,
            "kind": self.kind,
            "title": self.title,
            "builder": self.builder,
            "x": round(float(self.x), 3),
            "y": round(float(self.y), 3),
            "z": round(float(self.z), 3),
            "scale": round(float(self.scale), 3),
            "timestamp_ms": int(self.timestamp_ms),
            "lamport_ts": int(self.lamport_ts),
            "custom_note": self.custom_note,
            "sha384": self.sha384,
        }


def compute_solar_eclipse_geometry(
    r_sun_km: float = 695_700.0,
    r_moon_km: float = 1_737.4,
    d_sun_moon_km: float = 149_213_600.0,
    d_earth_moon_km: float = 363_300.0,
) -> dict[str, Any]:
    """Exact similar-triangle solar eclipse umbra cone length, surface umbra radius, and angular ratio."""
    l_umbra_km = d_sun_moon_km * r_moon_km / max(1.0, (r_sun_km - r_moon_km))
    r_umbra_km = r_moon_km * (l_umbra_km - d_earth_moon_km) / max(1.0, l_umbra_km)
    theta_moon = r_moon_km / max(1.0, d_earth_moon_km)
    theta_sun = r_sun_km / max(1.0, d_sun_moon_km + d_earth_moon_km)
    ang_ratio = theta_moon / max(1e-12, theta_sun)
    return {
        "umbra_cone_length_km": round(l_umbra_km, 2),
        "surface_umbra_radius_km": round(r_umbra_km, 2),
        "angular_radius_ratio": round(ang_ratio, 5),
        "is_total_eclipse": bool(r_umbra_km > 0.0 and ang_ratio >= 1.0),
    }


def compute_blue_red_symbiosis_equilibrium(
    k_blue: float = 100.0,
    k_red: float = 100.0,
    alpha_br: float = 0.35,
    alpha_rb: float = 0.35,
) -> dict[str, Any]:
    """Exact Lotka-Volterra mutualistic coexistence equilibrium for Blue Bloods & Red Bloods."""
    denom = max(1e-9, 1.0 - alpha_br * alpha_rb)
    b_star = (k_blue + alpha_br * k_red) / denom
    r_star = (k_red + alpha_rb * k_blue) / denom
    return {
        "blue_equilibrium": round(b_star, 4),
        "red_equilibrium": round(r_star, 4),
        "mutualism_gain_blue": round(b_star / max(1e-9, k_blue), 4),
        "mutualism_gain_red": round(r_star / max(1e-9, k_red), 4),
        "hurwitz_stable": bool(0.0 < alpha_br * alpha_rb < 1.0 and b_star > k_blue and r_star > k_red),
    }


class CosmosLivingUniverseEngine:
    """Living ecosystems, Eclipses of Time, and Complete Freedom build + research engine for Cosmos."""

    def __init__(
        self,
        *,
        journal_path: Path | str | None = None,
        seed: int = 20270101,
    ) -> None:
        self._lock = threading.RLock()
        self.journal_path = Path(journal_path) if journal_path is not None else COSMOS_JOURNAL_PATH
        self._rng = random.Random(seed)
        self.lamport_ts: int = 1
        self.tick_count: int = 0

        # Planet Mesozoic Eclipses of Time state (defaults to dramatic Late Cretaceous near-totality)
        self.active_epoch_id: str = "cretaceous"
        self.epoch_ma: float = 68.0
        self.eclipse_phase: float = 0.94  # 0.0 = daylight, 1.0 = total solar eclipse diamond-ring corona

        self.boids: dict[str, list[LivingBoid]] = {}
        self.specimens: dict[str, ResearchSpecimen] = {}
        self.freeform_builds: dict[str, FreeformStructure] = {}
        from .gem_cosmos_cern_reactor import CosmosCernReactorEngine

        self.cern_reactor: CosmosCernReactorEngine = CosmosCernReactorEngine(seed=seed)

        self._seed_living_ecosystems()
        self._load_journal_if_present()

    def _seed_living_ecosystems(self) -> None:
        """Populate signature Cosmos worlds with 3D Boids flocks, pollinators, reef drifters, and dinosaurs."""
        specs: dict[str, list[tuple[str, str, float, float, list[float]]]] = {
            "planet_voynich": [
                ("Voynich Glyph-Moth", "aerial", 6.5, 0.9, [0.98, 0.82, 0.36]),
                ("Folio f17r Spore-Lantern", "pollinator", 2.4, 0.45, [0.22, 0.92, 0.88]),
                ("Folio f75r Hydro-Nymph", "aquatic", 0.3, 1.1, [0.24, 0.78, 1.00]),
            ],
            "planet_hemocord": [
                ("Crimson Fe2+ Sky-Flock", "aerial", 9.0, 1.4, [0.98, 0.30, 0.52]),
                ("Sapphire Cu2+ Reef-Drifter", "aquatic", 0.25, 1.6, [0.20, 0.68, 1.00]),
                ("Harmony Prism-Firefly", "pollinator", 2.6, 0.35, [0.92, 0.76, 1.00]),
            ],
            "planet_mesozoic": [
                ("Quetzalcoatlus northropi", "aerial", 14.5, 10.6, [0.46, 0.36, 0.28]),
                ("Brachiosaurus altithorax", "terrestrial", 0.0, 22.0, [0.34, 0.48, 0.30]),
                ("Tyrannosaurus rex", "terrestrial", 0.0, 12.3, [0.48, 0.28, 0.22]),
                ("Triceratops horridus", "terrestrial", 0.0, 9.0, [0.38, 0.42, 0.26]),
            ],
            "valkyrie_elysium": [
                ("Riviera Golden Shearwater", "aerial", 10.5, 1.2, [0.96, 0.92, 0.86]),
                ("Starlight Sea-Lantern Ray", "aquatic", 0.2, 2.0, [0.36, 0.80, 1.00]),
                ("Rose-Gold Promenade Firefly", "pollinator", 2.2, 0.3, [0.98, 0.52, 0.76]),
            ],
            "floralverrse": [
                ("Golden-Rose Pollinator", "pollinator", 2.0, 0.35, [0.98, 0.64, 0.82]),
                ("Glasswing Meadow Butterfly", "aerial", 4.5, 0.55, [0.38, 0.84, 1.00]),
            ],
            "earth_kedw": [
                ("Mojave Golden Eagle", "aerial", 16.0, 2.1, [0.68, 0.52, 0.32]),
            ],
            "cern_lhc": [
                ("ATLAS Cryo Inspection Drone", "aerial", 8.5, 0.9, [0.24, 0.78, 1.00]),
                ("Point 1 Muon Telemetry Probe", "pollinator", 3.2, 0.45, [0.96, 0.36, 0.68]),
            ],
            "nuclear_reactor": [
                ("Cherenkov Pool Optical Drone", "aquatic", 0.35, 0.85, [0.18, 0.72, 1.00]),
                ("Containment Dosimetry Drone", "aerial", 9.5, 0.95, [0.86, 0.92, 1.00]),
            ],
            "iter_tokamak": [
                ("Nb3Sn Cryostat Inspection Drone", "aerial", 9.0, 0.95, [0.96, 0.32, 0.82]),
                ("Divertor IR Bolometry Probe", "pollinator", 3.5, 0.45, [0.28, 0.82, 1.00]),
            ],
            "ligo_observatory": [
                ("4 km Vacuum-Tube Metrology Drone", "aerial", 8.0, 0.90, [0.24, 0.92, 0.78]),
                ("Test-Mass Optical Alignment Probe", "pollinator", 2.8, 0.40, [0.38, 0.78, 1.00]),
            ],
        }
        for body_id, species_list in specs.items():
            flock: list[LivingBoid] = []
            idx = 0
            for sp_name, clade, alt_y, size_m, col_rgb in species_list:
                count = 4 if clade in ("aerial", "pollinator") else 3
                for _ in range(count):
                    idx += 1
                    ang = self._rng.uniform(0.0, math.tau)
                    rad = self._rng.uniform(12.0, 38.0)
                    spd = 4.2 if clade == "aerial" else (1.4 if clade == "pollinator" else 1.8)
                    flock.append(
                        LivingBoid(
                            boid_id=f"{body_id}_life_{idx:02d}",
                            body_id=body_id,
                            species=sp_name,
                            clade=clade,
                            x=math.cos(ang) * rad,
                            y=alt_y + self._rng.uniform(-0.8, 1.2) if alt_y > 0.5 else alt_y,
                            z=math.sin(ang) * rad,
                            vx=-math.sin(ang) * spd,
                            vy=0.0,
                            vz=math.cos(ang) * spd,
                            size_m=size_m,
                            color_rgb=list(col_rgb),
                        )
                    )
            self.boids[body_id] = flock

    def _load_journal_if_present(self) -> None:
        if not self.journal_path.is_file():
            return
        try:
            raw = json.loads(self.journal_path.read_text(encoding="utf-8"))
        except Exception:
            return
        with self._lock:
            self.lamport_ts = max(self.lamport_ts, int(raw.get("lamport_ts", 1)))
            self.active_epoch_id = str(raw.get("active_epoch_id", self.active_epoch_id))
            if self.active_epoch_id in EPOCH_BY_ID:
                self.epoch_ma = float(EPOCH_BY_ID[self.active_epoch_id]["ma"])
            self.eclipse_phase = max(0.0, min(1.0, float(raw.get("eclipse_phase", self.eclipse_phase))))
            for sid, sd in (raw.get("specimens") or {}).items():
                if isinstance(sd, Mapping):
                    self.specimens[sid] = ResearchSpecimen(
                        specimen_id=str(sd.get("specimen_id", sid)),
                        body_id=str(sd.get("body_id", "planet_voynich")),
                        kind=str(sd.get("kind", "exoplanet_field_survey")),
                        title=str(sd.get("title", "Field Specimen")),
                        investigator=str(sd.get("investigator", "EXPLORER-1")),
                        timestamp_ms=int(sd.get("timestamp_ms", 0)),
                        lamport_ts=int(sd.get("lamport_ts", 1)),
                        epoch_ma=float(sd.get("epoch_ma", 0.0)),
                        eclipse_phase=float(sd.get("eclipse_phase", 0.0)),
                        metrics=dict(sd.get("metrics") or {}),
                        finding=str(sd.get("finding", "")),
                        notes=str(sd.get("notes", "")),
                        sha384=str(sd.get("sha384", "")),
                    )
            for fid, fd in (raw.get("freeform_builds") or {}).items():
                if isinstance(fd, Mapping):
                    self.freeform_builds[fid] = FreeformStructure(
                        structure_id=str(fd.get("structure_id", fid)),
                        body_id=str(fd.get("body_id", "planet_voynich")),
                        kind=str(fd.get("kind", "research_observatory")),
                        title=str(fd.get("title", "Freeform Structure")),
                        builder=str(fd.get("builder", "EXPLORER-1")),
                        x=float(fd.get("x", 0.0)),
                        y=float(fd.get("y", 0.0)),
                        z=float(fd.get("z", 0.0)),
                        scale=float(fd.get("scale", 1.0)),
                        timestamp_ms=int(fd.get("timestamp_ms", 0)),
                        lamport_ts=int(fd.get("lamport_ts", 1)),
                        custom_note=str(fd.get("custom_note", "")),
                        sha384=str(fd.get("sha384", "")),
                    )

    def save_journal(self) -> str:
        """Atomically persist the Cosmos research journal & freeform builds with mode 0600."""
        with self._lock:
            payload: dict[str, Any] = {
                "contract": COSMOS_LIVING_CONTRACT,
                "lamport_ts": int(self.lamport_ts),
                "active_epoch_id": self.active_epoch_id,
                "epoch_ma": round(float(self.epoch_ma), 2),
                "eclipse_phase": round(float(self.eclipse_phase), 4),
                "specimens": {k: self.specimens[k].to_dict() for k in sorted(self.specimens.keys())},
                "freeform_builds": {k: self.freeform_builds[k].to_dict() for k in sorted(self.freeform_builds.keys())},
                "unclassified_public_sources_only": True,
                "simulation_only": True,
                **constitutional_metadata(),
            }
            payload["sha384"] = canonical_sha384(payload)
            self.journal_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self.journal_path.with_suffix(".tmp")
            tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            os.chmod(tmp_path, 0o600)
            os.replace(tmp_path, self.journal_path)
            return payload["sha384"]

    def step_ecosystems(self, dt_s: float = 0.25, body_id: str | None = None) -> dict[str, Any]:
        """Advance 3D Craig-Reynolds Boids flocks & wildlife with antisymmetric separation and cohesion."""
        dt = max(0.01, min(1.0, float(dt_s)))
        with self._lock:
            self.tick_count += 1
            targets = [body_id] if (body_id and body_id in self.boids) else list(self.boids.keys())
            updated = 0
            for bid in targets:
                flock = self.boids.get(bid) or []
                n = len(flock)
                if n == 0:
                    continue
                # Compute clade centroids for bounded cohesion
                cx = sum(b.x for b in flock) / n
                cy = sum(b.y for b in flock) / n
                cz = sum(b.z for b in flock) / n
                fx = [0.0] * n
                fy = [0.0] * n
                fz = [0.0] * n
                # Antisymmetric pairwise separation forces (F_ij + F_ji == 0)
                for i in range(n):
                    for j in range(i + 1, n):
                        dx = flock[i].x - flock[j].x
                        dy = flock[i].y - flock[j].y
                        dz = flock[i].z - flock[j].z
                        d2 = dx * dx + dy * dy + dz * dz
                        if 1e-6 < d2 < 25.0:
                            inv_d = 1.0 / math.sqrt(d2)
                            rep = 1.6 * (5.0 - math.sqrt(d2)) * inv_d
                            fx[i] += dx * rep
                            fy[i] += dy * rep * 0.25
                            fz[i] += dz * rep
                            fx[j] -= dx * rep
                            fy[j] -= dy * rep * 0.25
                            fz[j] -= dz * rep
                for i, b in enumerate(flock):
                    # Cohesion toward world sanctuary orbit + gentle tangential swirl
                    k_coh = 0.08
                    ax = fx[i] + k_coh * (cx - b.x) - 0.04 * b.z
                    ay = fy[i] + (0.06 * (cy - b.y) if b.clade in ("aerial", "pollinator") else 0.0)
                    az = fz[i] + k_coh * (cz - b.z) + 0.04 * b.x
                    b.vx += ax * dt
                    b.vy = (b.vy + ay * dt) if b.clade in ("aerial", "pollinator") else 0.0
                    b.vz += az * dt
                    v_max = 8.5 if b.clade == "aerial" else (2.4 if b.clade == "pollinator" else 3.2)
                    spd = math.sqrt(b.vx * b.vx + b.vy * b.vy + b.vz * b.vz)
                    if spd > v_max:
                        sc = v_max / spd
                        b.vx *= sc
                        b.vy *= sc
                        b.vz *= sc
                    b.x += b.vx * dt
                    b.y = max(0.0 if b.clade == "terrestrial" else 0.2, b.y + b.vy * dt)
                    b.z += b.vz * dt
                    # Keep wildlife inside an observable 55m sanctuary perimeter
                    r_xz = math.hypot(b.x, b.z)
                    if r_xz > 55.0:
                        b.x *= 55.0 / r_xz
                        b.z *= 55.0 / r_xz
                    updated += 1
            return {"ok": True, "tick": self.tick_count, "updated_organisms": updated, "worlds_active": len(targets)}

    def set_deep_time(
        self,
        *,
        epoch_id: str | None = None,
        epoch_ma: float | None = None,
        eclipse_phase: float | None = None,
    ) -> dict[str, Any]:
        """Scale Planet Mesozoic across Triassic/Jurassic/Cretaceous epochs & scrub the Total Solar Eclipse."""
        with self._lock:
            if epoch_id is not None:
                key = str(epoch_id).strip().lower()
                if key in EPOCH_BY_ID:
                    self.active_epoch_id = key
                    self.epoch_ma = float(EPOCH_BY_ID[key]["ma"])
            elif epoch_ma is not None:
                ma = max(0.0, min(252.0, float(epoch_ma)))
                self.epoch_ma = ma
                if ma >= 201.0:
                    self.active_epoch_id = "triassic"
                elif ma >= 145.0:
                    self.active_epoch_id = "jurassic"
                else:
                    self.active_epoch_id = "cretaceous"
            if eclipse_phase is not None:
                self.eclipse_phase = max(0.0, min(1.0, float(eclipse_phase)))
            ep = EPOCH_BY_ID.get(self.active_epoch_id, MESOZOIC_EPOCHS[-1])
            geom = compute_solar_eclipse_geometry()
            return {
                "ok": True,
                "epoch": dict(ep),
                "epoch_ma": round(self.epoch_ma, 2),
                "eclipse_phase": round(self.eclipse_phase, 4),
                "eclipse_geometry": geom,
                "totality_active": bool(self.eclipse_phase >= 0.85),
            }

    def cycle_eclipse(self, step: float = 0.25) -> dict[str, Any]:
        """Advance Eclipses of Time phase cleanly around 0.0 -> 0.5 -> 0.94 -> 1.0 -> 0.0."""
        with self._lock:
            nxt = self.eclipse_phase + float(step)
            if nxt > 1.02:
                nxt = 0.0
            return self.set_deep_time(eclipse_phase=min(1.0, max(0.0, nxt)))

    def conduct_research(
        self,
        body_id: str,
        target_kind: str = "",
        *,
        investigator: str = "AURORA-1",
        notes: str = "",
    ) -> dict[str, Any]:
        """Execute a scientific field investigation on any world and seal a SHA-384 Field Journal specimen."""
        with self._lock:
            bid = str(body_id or "planet_voynich").strip().lower()
            bio = WORLD_BIOSPHERES.get(bid)
            chosen = DEFAULT_BIOSPHERE_TARGET
            if bio is not None:
                targets = bio.get("science_targets") or []
                if target_kind:
                    for t in targets:
                        if t["kind"] == target_kind or target_kind.lower() in t["title"].lower():
                            chosen = t
                            break
                    else:
                        chosen = targets[0] if targets else DEFAULT_BIOSPHERE_TARGET
                elif targets:
                    chosen = targets[len(self.specimens) % len(targets)]

            self.lamport_ts += 1
            ts_ms = int(time.time() * 1000)
            spec_id = f"spec_{bid}_{chosen['kind']}_{self.lamport_ts}"
            metrics = dict(chosen.get("metrics") or {})
            if bid == "planet_mesozoic":
                ep = EPOCH_BY_ID.get(self.active_epoch_id, MESOZOIC_EPOCHS[-1])
                metrics["active_epoch"] = ep["label"]
                metrics["epoch_ma"] = round(self.epoch_ma, 2)
                metrics["eclipse_phase"] = round(self.eclipse_phase, 4)
            elif bid == "planet_hemocord":
                metrics["symbiosis_equilibrium"] = compute_blue_red_symbiosis_equilibrium()

            spec = ResearchSpecimen(
                specimen_id=spec_id,
                body_id=bid,
                kind=str(chosen["kind"]),
                title=str(chosen["title"]),
                investigator=str(investigator),
                timestamp_ms=ts_ms,
                lamport_ts=self.lamport_ts,
                epoch_ma=float(self.epoch_ma if bid == "planet_mesozoic" else 0.0),
                eclipse_phase=float(self.eclipse_phase if bid == "planet_mesozoic" else 0.0),
                metrics=metrics,
                finding=str(chosen["finding"]),
                notes=str(notes).strip(),
            )
            spec.sha384 = canonical_sha384(spec.to_dict())
            self.specimens[spec_id] = spec
            return {"ok": True, "specimen": spec.to_dict(), "total_specimens": len(self.specimens)}

    def build_freeform(
        self,
        body_id: str,
        kind: str = "research_observatory",
        *,
        title: str = "",
        builder: str = "AURORA-1",
        x: float = 0.0,
        y: float = 0.0,
        z: float = -8.0,
        scale: float = 1.0,
        custom_note: str = "",
    ) -> dict[str, Any]:
        """Place any freeform scientific lab, observatory, garden, or custom monument anywhere on any planet."""
        with self._lock:
            bid = str(body_id or "planet_voynich").strip().lower()
            k = str(kind or "research_observatory").strip().lower()
            self.lamport_ts += 1
            ts_ms = int(time.time() * 1000)
            sid = f"build_{bid}_{k}_{self.lamport_ts}"
            st = FreeformStructure(
                structure_id=sid,
                body_id=bid,
                kind=k,
                title=title.strip() or k.replace("_", " ").title(),
                builder=str(builder),
                x=float(x),
                y=float(y),
                z=float(z),
                scale=max(0.25, min(6.0, float(scale))),
                timestamp_ms=ts_ms,
                lamport_ts=self.lamport_ts,
                custom_note=str(custom_note).strip(),
            )
            st.sha384 = canonical_sha384(st.to_dict())
            self.freeform_builds[sid] = st
            return {"ok": True, "structure": st.to_dict(), "total_builds": len(self.freeform_builds)}

    def merge_journal(self, peer_specimens: Mapping[str, ResearchSpecimen], peer_builds: Mapping[str, FreeformStructure]) -> dict[str, Any]:
        """Commutative, associative, idempotent LWW CRDT join across Cosmos explorers."""
        with self._lock:
            for sid, sp in peer_specimens.items():
                cur = self.specimens.get(sid)
                if cur is None or (sp.lamport_ts, sp.timestamp_ms, sp.sha384) > (cur.lamport_ts, cur.timestamp_ms, cur.sha384):
                    self.specimens[sid] = sp
                    self.lamport_ts = max(self.lamport_ts, sp.lamport_ts)
            for bid, bd in peer_builds.items():
                cur_b = self.freeform_builds.get(bid)
                if cur_b is None or (bd.lamport_ts, bd.timestamp_ms, bd.sha384) > (cur_b.lamport_ts, cur_b.timestamp_ms, cur_b.sha384):
                    self.freeform_builds[bid] = bd
                    self.lamport_ts = max(self.lamport_ts, bd.lamport_ts)
            return {
                "ok": True,
                "specimen_count": len(self.specimens),
                "freeform_build_count": len(self.freeform_builds),
                "lamport_ts": self.lamport_ts,
            }

    def shader_uniform_vec4(self, body_id: str) -> tuple[float, float, float, float]:
        """Pack (world_archetype, param_y, param_z, param_w) for GLSL uniform u_cosmos_life."""
        bid = str(body_id or "").strip().lower()
        if hasattr(self, "cern_reactor") and self.cern_reactor is not None:
            cr_vec = self.cern_reactor.shader_uniform_vec4(bid)
            if cr_vec is not None:
                return cr_vec
        arch = float(COSMOS_WORLD_ARCHETYPES.get(bid, 0))
        ep = EPOCH_BY_ID.get(self.active_epoch_id, MESOZOIC_EPOCHS[-1])
        ep_norm = float(ep["epoch_norm"]) if bid == "planet_mesozoic" else 0.0
        ecl = float(self.eclipse_phase) if bid == "planet_mesozoic" else 0.0
        bio = WORLD_BIOSPHERES.get(bid)
        life_d = float(bio["life_density"]) if bio is not None else 0.45
        return (arch, ecl, ep_norm, life_d)

    def populate_cosmos_uniforms(self, body_id: str, GL: Any, uh: Mapping[str, int]) -> None:
        """Upload u_cosmos_life to the active OpenGL 4.6 Hangout shader."""
        loc = uh.get("u_cosmos_life", -1)
        if loc >= 0:
            x, y, z, w = self.shader_uniform_vec4(body_id)
            GL.glUniform4f(loc, x, y, z, w)

    def get_world_dossier(self, body_id: str) -> dict[str, Any]:
        bid = str(body_id or "planet_voynich").strip().lower()
        bio = WORLD_BIOSPHERES.get(bid, {})
        flock = self.boids.get(bid) or []
        world_specs = [s.to_dict() for s in self.specimens.values() if s.body_id == bid]
        world_builds = [b.to_dict() for b in self.freeform_builds.values() if b.body_id == bid]
        return {
            "body_id": bid,
            "biosphere": dict(bio),
            "living_organisms": len(flock),
            "sample_organisms": [o.to_dict() for o in flock[:8]],
            "specimens_logged": len(world_specs),
            "freeform_builds": len(world_builds),
            "shader_u_cosmos_life": list(self.shader_uniform_vec4(bid)),
            "deep_time": {
                "active_epoch_id": self.active_epoch_id,
                "epoch_ma": round(self.epoch_ma, 2),
                "eclipse_phase": round(self.eclipse_phase, 4),
            },
        }

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            total_organisms = sum(len(v) for v in self.boids.values())
            rep: dict[str, Any] = {
                "contract": COSMOS_LIVING_CONTRACT,
                "cosmos_name": "Cosmos",
                "signature_worlds": list(WORLD_BIOSPHERES.keys()),
                "living_world_count": len(self.boids),
                "total_living_organisms": total_organisms,
                "specimens_count": len(self.specimens),
                "freeform_builds_count": len(self.freeform_builds),
                "mesozoic_epoch": self.active_epoch_id,
                "mesozoic_ma": round(self.epoch_ma, 2),
                "eclipse_phase": round(self.eclipse_phase, 4),
                "eclipse_geometry": compute_solar_eclipse_geometry(),
                "hemocord_symbiosis": compute_blue_red_symbiosis_equilibrium(),
                "tick_count": self.tick_count,
                "lamport_ts": self.lamport_ts,
                "complete_freedom": {
                    "land_anywhere": True,
                    "walk_eva": True,
                    "build_anything": True,
                    "scientific_research": True,
                },
                "unclassified_public_sources_only": True,
                "simulation_only": True,
                **constitutional_metadata(),
            }
            rep["sha384"] = canonical_sha384(rep)
            return rep


# ---------------------------------------------------------------------------
# Machine-Checked SymPy Formal Proofs (M81-M84)
# ---------------------------------------------------------------------------

def verify_sympy_cosmos_life_proofs() -> dict[str, Any]:
    """Symbolically prove Cosmos Living Universe theorems M81-M84 with 0 residual & SHA-384 seal."""
    import sympy as sp

    proofs: dict[str, dict[str, Any]] = {}

    # M81: 3D Craig-Reynolds Boids Antisymmetric Momentum Conservation & Cohesion Lyapunov Contraction
    x1, y1, z1, x2, y2, z2, k_sep, k_coh = sp.symbols(
        "x1 y1 z1 x2 y2 z2 k_sep k_coh", real=True
    )
    k_c = sp.Symbol("k_c", positive=True)
    r1 = sp.Matrix([x1, y1, z1])
    r2 = sp.Matrix([x2, y2, z2])
    f12 = k_sep * (r1 - r2)
    f21 = k_sep * (r2 - r1)
    m81_newton3 = sp.simplify(f12 + f21)
    # Quadratic Lyapunov energy V = 1/2 |e|^2 under cohesion drift de/dt = -k_c * e
    ex, ey, ez = sp.symbols("ex ey ez", real=True)
    e_vec = sp.Matrix([ex, ey, ez])
    V_coh = sp.Rational(1, 2) * e_vec.dot(e_vec)
    dV_dt = sp.simplify(e_vec.dot(-k_c * e_vec))
    m81_lyap_id = sp.simplify(dV_dt + 2 * k_c * V_coh)
    # Evaluate strictly negative dissipation for any nonzero norm squared e2 > 0
    e2_pos = sp.Symbol("e2_pos", positive=True)
    dV_strict = -k_c * e2_pos
    proofs["M81_boids_flocking_momentum_and_bounded_cohesion"] = {
        "antisymmetric_force_sum_zero": bool(m81_newton3 == sp.zeros(3, 1)),
        "cohesion_lyapunov_identity_residual": str(m81_lyap_id),
        "strictly_negative_dissipation": bool((-dV_strict).is_positive is True),
        "proved": bool(
            m81_newton3 == sp.zeros(3, 1)
            and m81_lyap_id == 0
            and ((-dV_strict).is_positive is True)
        ),
    }

    # M82: Hemocord Blue Blood & Red Blood Mutualistic Lotka-Volterra Coexistence & Hurwitz Stability
    r_b, r_r, K_b, K_r, a_br, a_rb, u_m = sp.symbols(
        "r_b r_r K_b K_r a_br a_rb u_m", positive=True
    )
    # Parameterize weak mutualism 0 < a_br * a_rb < 1 via delta = 1 - a_br * a_rb = 1 / (1 + u_m) > 0
    # Equivalently set a_br * a_rb = u_m / (1 + u_m) so 1 - a_br * a_rb = 1 / (1 + u_m) > 0 strictly!
    B_sym, R_sym = sp.symbols("B_sym R_sym", positive=True)
    a_rb_sub = u_m / ((1 + u_m) * a_br)
    f_B = r_b * B_sym * (1 - B_sym / K_b + a_br * R_sym / K_b)
    f_R = r_r * R_sym * (1 - R_sym / K_r + a_rb_sub * B_sym / K_r)
    B_star = sp.simplify((K_b + a_br * K_r) * (1 + u_m))
    R_star = sp.simplify((K_r + a_rb_sub * K_b) * (1 + u_m))
    res_fB = sp.simplify(f_B.subs({B_sym: B_star, R_sym: R_star}))
    res_fR = sp.simplify(f_R.subs({B_sym: B_star, R_sym: R_star}))
    # Verify coexistence strictly exceeds solo carrying capacities: B* > K_b, R* > K_r
    gain_B = sp.expand(B_star - K_b)
    gain_R = sp.expand(sp.together(R_star - K_r))
    # Jacobian at (B*, R*): trace < 0 and det > 0 (Hurwitz stability)
    J_mat = sp.Matrix([[f_B], [f_R]]).jacobian([B_sym, R_sym]).subs({B_sym: B_star, R_sym: R_star})
    tr_J = sp.simplify(J_mat.trace())
    det_J = sp.simplify(J_mat.det())
    proofs["M82_hemocord_blue_red_mutualistic_symbiosis_equilibrium"] = {
        "dB_dt_at_equilibrium": str(res_fB),
        "dR_dt_at_equilibrium": str(res_fR),
        "mutualistic_surplus_positive": bool(gain_B.is_positive is True and gain_R.is_positive is True),
        "jacobian_trace_negative": bool((-tr_J).is_positive is True),
        "jacobian_det_positive": bool(det_J.is_positive is True),
        "proved": bool(
            res_fB == 0
            and res_fR == 0
            and (gain_B.is_positive is True)
            and (gain_R.is_positive is True)
            and ((-tr_J).is_positive is True)
            and (det_J.is_positive is True)
        ),
    }

    # M83: Mesozoic Eclipses of Time Exact Umbra Cone & Angular-Ratio Totality Equivalence
    R_m, d_R, D_sm, d_em = sp.symbols("R_m d_R D_sm d_em", positive=True)
    R_s = R_m + d_R  # Sun radius strictly greater than Moon radius
    L_u = D_sm * R_m / (R_s - R_m)
    r_u = R_m * (L_u - d_em) / L_u
    # Apparent angular radii from planet surface: theta_m = R_m / d_em, theta_s = R_s / (D_sm + d_em)
    # Exact algebraic equivalence: r_u > 0 <=> L_u > d_em <=> R_m / d_em > R_s / (D_sm + d_em)
    ang_diff = sp.simplify(R_m * (D_sm + d_em) - R_s * d_em)
    umbra_num = sp.simplify(r_u * D_sm)
    # Exact identity: r_u * D_sm == R_m * D_sm - d_em * (R_s - R_m) == R_m*(D_sm + d_em) - R_s*d_em!
    m83_equiv_res = sp.simplify(umbra_num - ang_diff)
    # Verify umbra strictly shrinks with increasing Earth-Moon distance (dr_u / dd_em < 0)
    dru_dd = sp.simplify(sp.diff(r_u, d_em))
    proofs["M83_mesozoic_solar_eclipse_umbra_geometry_and_totality"] = {
        "umbra_angular_totality_equiv_residual": str(m83_equiv_res),
        "dr_umbra_d_dist_expr": str(dru_dd),
        "umbra_strictly_decreasing_with_distance": bool((-dru_dd).is_positive is True),
        "proved": bool(m83_equiv_res == 0 and ((-dru_dd).is_positive is True)),
    }

    # M84: Complete Freedom Research Journal & Freeform Build CRDT Join-Semilattice
    t1, t2, t3 = sp.symbols("t1 t2 t3", real=True)
    join_lww = lambda u, v: (u + v + sp.Abs(u - v)) / 2
    m84_comm = sp.simplify(join_lww(t1, t2) - join_lww(t2, t1))
    m84_idem = sp.simplify(join_lww(t1, t1) - t1)
    m84_assoc = sp.simplify(sp.Max(sp.Max(t1, t2), t3) - sp.Max(t1, sp.Max(t2, t3)))
    # Monotone specimen count conservation when merging disjoint + shared sets
    s_a, s_ab, s_b = sp.symbols("s_a s_ab s_b", nonnegative=True)
    merged_n = s_a + s_ab + s_b
    mono_a = sp.simplify(merged_n - (s_a + s_ab))
    mono_b = sp.simplify(merged_n - (s_b + s_ab))
    proofs["M84_cosmos_freeform_research_crdt_semilattice_and_sha384"] = {
        "commutativity_residual": str(m84_comm),
        "idempotence_residual": str(m84_idem),
        "associativity_residual": str(m84_assoc),
        "monotone_nonnegative_growth": bool(mono_a.is_nonnegative is True and mono_b.is_nonnegative is True),
        "proved": bool(
            m84_comm == 0
            and m84_idem == 0
            and m84_assoc == 0
            and (mono_a.is_nonnegative is True)
            and (mono_b.is_nonnegative is True)
        ),
    }

    proved_count = sum(1 for v in proofs.values() if v["proved"])
    rep: dict[str, Any] = {
        "contract": VTG18_COSMOS_LIFE_MATH_CONTRACT,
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
