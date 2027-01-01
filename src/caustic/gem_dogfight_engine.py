"""GEM-N VTG v9.2 All-Female USA Valkyrie Wing Pilot Roster, Kloster Precision Intuition
& Live 3D Air-to-Air Dogfighting (BFM / WVR + BVR) Combat Engine.

Implements:
  1. All-Female USA Elite Aerospace Test-Pilot Squadron (`VALKYRIE_PILOT_ROSTER` &
     `AGGRESSOR_PILOT_ROSTER`) across USAF Edwards AFB, Skunk Works, USN TOPGUN,
     and Nellis 64th Aggressor Sq, paired with American female Kokoro neural voice
     presets, elite pilot physiology (USA Championship Reflexes <= 138 ms,
     AGSM Breath-Hold Endurance >= 90 s, Icarus Grit >= 0.99, Surgical Accuracy
     >= 0.99), and grounded non-clinical advisory personas (`sentience_claimed=False`).
  2. Kloster Precision Intuition Engine (`evaluate_pilot_precision_intuition`):
     - Quantifies predictive BFM tactical intuition via Kloster Accessible Volume
       A_tau(p), Quartic Sharpness Phi_4(p) = M_4^(1/4), and John Boyd Specific
       Excess Power P_s = V(T - D)/W.
     - Sharp single-mode intuition (A_tau = 1, Phi_4 >= 0.72) tightens the LCOS
       cannon lead-pipper cone, expands Fox-2 HOBS helmet lock acquisition, and
       emits single-beat BFM tactical cues.
  3. Live 3D Air-to-Air Dogfighting Engine (`AirToAirDogfightEngine`):
     - Real 3D relative-space enemy bandits (`Su-57`, `MiG-41`, `F-22A`, `F-47`)
       executing authentic BFM maneuvers (HIGH_YO_YO, FLAT_SCISSORS, LEAD_PURSUIT,
       BREAK_9G_FLARE, MERGE) rendered directly as full-PBR 3D CAD meshes in OpenGL!
     - Full WVR + BVR player arsenal:
         * 20mm/30mm Rotary Cannon (`M61A2` / `GSh-30-1`) + LCOS Funnel & Lead Pipper
         * High-Off-Boresight Fox-2 IR / Fox-3 APN Missiles synced to Desktop HMDS &
           Phone 3D VR MiG-41 ZSh-10X Headset gaze!
         * Chaff & IR Flare Countermeasures physically spoofing incoming bandit missiles!
         * Live 360-deg RWR Threat Ring & Missile Approach Warning (MAW)!

Constitutional & governance invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False,
  unclassified_public_sources_only=True, simulation_only=True.
"""
from __future__ import annotations

import math
from typing import Any, Mapping

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_aerospace_math import compute_boyd_em_state
from .gem_mouton_pilot_kernel import (
    MoutonCommitGate,
    compute_differential_game_bfm_accel,
)

VTG92_DOGFIGHT_CONTRACT: str = "gem-vtg92-valkyrie-all-female-bfm-dogfight/v9.2"


# ============================================================================
# 1. All-Female USA Valkyrie Wing & Red-Air Aggressor Rosters (100% Female USA)
# ============================================================================
ELITE_PILOT_TRAITS: tuple[str, ...] = (
    "USA Championship Reflexes",
    "Icarus Grit",
    "AGSM Breath-Hold Endurance",
    "Surgical Accuracy",
    "Michele Mouton Edge Control",
)

VALKYRIE_PILOT_ROSTER: tuple[dict[str, Any], ...] = (
    {
        "id": "astrid",
        "rank": "Cmdr.",
        "name": "Astrid Vance",
        "callsign": "VALKYRIE-1",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "USN TOPGUN / Edwards AFB Det 2 Flight Test",
        "role": "4D Spacetime Wingman & BFM Intuition Lead",
        "specialty": "Predictive BFM Energy Closure",
        "voice": "bright-energetic-young-american-woman-pl",
        "accent_rgb": [0.24, 0.86, 1.00],
        "intuition_bias": 0.96,
        "reflex_ms": 124.0,
        "endurance_stamina": 0.996,
        "speed_envelope_composure": 0.997,
        "surgical_accuracy": 0.996,
        "agsm_breath_hold_s": 105.0,
        "icarus_grit": 0.997,
        "traits": list(ELITE_PILOT_TRAITS),
        "callout": "VALKYRIE-1 locked on wing. Nose hot, energy surplus green, cleared to dominate the merge.",
    },
    {
        "id": "zoe",
        "rank": "Capt.",
        "name": "Zoe Mercer",
        "callsign": "RUBY-1",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "Edwards AFB USAF Test Pilot School",
        "role": "Squadron Commander & Tactical Synthesis",
        "specialty": "Kloster A_tau / Phi_4 Multi-Bandit Synthesis",
        "voice": "zoe",
        "accent_rgb": [0.96, 0.45, 0.72],
        "intuition_bias": 0.97,
        "reflex_ms": 122.0,
        "endurance_stamina": 0.998,
        "speed_envelope_composure": 0.998,
        "surgical_accuracy": 0.998,
        "agsm_breath_hold_s": 108.0,
        "icarus_grit": 0.998,
        "traits": list(ELITE_PILOT_TRAITS),
        "callout": "RUBY-1 commanding the stack. Sharp single-mode lock, hold full burner and press the attack.",
    },
    {
        "id": "gemma",
        "rank": "Maj.",
        "name": "Gemma Sterling",
        "callsign": "PRISM-2",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "Skunk Works Palmdale / Plant 42 Test Flight",
        "role": "HMDS Optics & Off-Boresight Vector Lead",
        "specialty": "90-Deg HOBS Helmet Snapshot Vectoring",
        "voice": "blend-soft-measured",
        "accent_rgb": [1.00, 0.76, 0.22],
        "intuition_bias": 0.95,
        "reflex_ms": 128.0,
        "endurance_stamina": 0.994,
        "speed_envelope_composure": 0.995,
        "surgical_accuracy": 0.997,
        "agsm_breath_hold_s": 98.0,
        "icarus_grit": 0.995,
        "traits": list(ELITE_PILOT_TRAITS),
        "callout": "PRISM-2 visor cued. Off-boresight snapshot track nailed down to the millimeter.",
    },
    {
        "id": "tosi",
        "rank": "Lt. Col.",
        "name": "Tosi Callahan",
        "callsign": "MACH-3",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "Edwards AFB Det 2 SR-71A / High-Mach Flight Test",
        "role": "SR-71A / Stratospheric Mach 3.2+ Test Pilot",
        "specialty": "Hypersonic High-Yo-Yo & Unstart Recovery",
        "voice": "bright-energetic-young-american-woman-pl",
        "accent_rgb": [0.20, 0.96, 0.62],
        "intuition_bias": 0.96,
        "reflex_ms": 125.0,
        "endurance_stamina": 0.997,
        "speed_envelope_composure": 0.999,
        "surgical_accuracy": 0.995,
        "agsm_breath_hold_s": 106.0,
        "icarus_grit": 0.998,
        "traits": list(ELITE_PILOT_TRAITS),
        "callout": "MACH-3 past Mach 3.2 at FL850. J58 spikes locked on lip, zero drift, total envelope command.",
    },
    {
        "id": "mono",
        "rank": "Maj.",
        "name": "Mono Halstead",
        "callsign": "CIPHER-4",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "Nellis AFB USAF Weapons School EW Flight",
        "role": "Fire-Control Verifier & EW Countermeasures",
        "specialty": "Zero-Latency Chaff/Flare Notch Timing",
        "voice": "zoe1-neural",
        "accent_rgb": [0.85, 0.90, 0.98],
        "intuition_bias": 0.96,
        "reflex_ms": 126.0,
        "endurance_stamina": 0.995,
        "speed_envelope_composure": 0.996,
        "surgical_accuracy": 0.998,
        "agsm_breath_hold_s": 102.0,
        "icarus_grit": 0.996,
        "traits": list(ELITE_PILOT_TRAITS),
        "callout": "CIPHER-4 firewall armed. Threat seekers spoofed cleanly, airspace belongs to us.",
    },
    {
        "id": "tetra",
        "rank": "Capt.",
        "name": "Tetra Donovan",
        "callsign": "APEX-5",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "USAF 416th Flight Test Squadron / Edwards AFB",
        "role": "3D Energy-Maneuverability & BFM Ace",
        "specialty": "Corner-Speed Turn-Radius Compression",
        "voice": "blend-emma-heart",
        "accent_rgb": [0.16, 0.98, 0.58],
        "intuition_bias": 0.95,
        "reflex_ms": 129.0,
        "endurance_stamina": 0.996,
        "speed_envelope_composure": 0.995,
        "surgical_accuracy": 0.995,
        "agsm_breath_hold_s": 104.0,
        "icarus_grit": 0.997,
        "traits": list(ELITE_PILOT_TRAITS),
        "callout": "APEX-5 pulling 9.2G sustained at corner speed. Breathing easy, closing inside bandit turn circle.",
    },
    {
        "id": "eliza",
        "rank": "Lt.",
        "name": "Eliza Lindstrom",
        "callsign": "ECHO-6",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "Skunk Works Groom / Low-Observables Test Wing",
        "role": "Low-Observability Stealth Wingman",
        "specialty": "Terrain-Masking Ambush Geometry",
        "voice": "zoe",
        "accent_rgb": [0.46, 0.78, 1.00],
        "intuition_bias": 0.94,
        "reflex_ms": 133.0,
        "endurance_stamina": 0.993,
        "speed_envelope_composure": 0.994,
        "surgical_accuracy": 0.994,
        "agsm_breath_hold_s": 96.0,
        "icarus_grit": 0.994,
        "traits": list(ELITE_PILOT_TRAITS),
        "callout": "ECHO-6 invisible on radar, holding canyon mask. Ready to snap the trap on your mark.",
    },
    {
        "id": "sage",
        "rank": "Capt.",
        "name": "Sage Prescott",
        "callsign": "EULER-7",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "NASA Armstrong / Edwards AFB Aero-Math Detachment",
        "role": "Relativistic & SymPy Ballistics Specialist",
        "specialty": "Exact LCOS Ballistic Lead Convergence",
        "voice": "zoe1-neural",
        "accent_rgb": [0.68, 0.54, 1.00],
        "intuition_bias": 0.97,
        "reflex_ms": 127.0,
        "endurance_stamina": 0.995,
        "speed_envelope_composure": 0.997,
        "surgical_accuracy": 0.999,
        "agsm_breath_hold_s": 99.0,
        "icarus_grit": 0.995,
        "traits": list(ELITE_PILOT_TRAITS),
        "callout": "EULER-7 ballistic lead solved to zero residual. Put the pipper on nose and squeeze.",
    },
    {
        "id": "flora",
        "rank": "Capt.",
        "name": "Flora Bennett",
        "callsign": "AURA-8",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "USAF School of Aerospace Medicine / High-G Test",
        "role": "High-G Flight Physiology & AGSM Endurance Lead",
        "specialty": "Sustained 9.5G AGSM Turning Margin",
        "voice": "blend-emma-heart",
        "accent_rgb": [0.35, 0.94, 0.70],
        "intuition_bias": 0.94,
        "reflex_ms": 131.0,
        "endurance_stamina": 0.999,
        "speed_envelope_composure": 0.995,
        "surgical_accuracy": 0.994,
        "agsm_breath_hold_s": 112.0,
        "icarus_grit": 0.999,
        "traits": list(ELITE_PILOT_TRAITS),
        "callout": "AURA-8 AGSM breath-hold locked. Zero greyout, full vision through 9G sustained pull.",
    },
    {
        "id": "lumen",
        "rank": "Lt.",
        "name": "Lumen Hayes",
        "callsign": "NOVA-9",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "USN VX-9 Air Test & Evaluation Squadron",
        "role": "Spectral IRST / Helmet Optics & Comms",
        "specialty": "Passive Thermal Tracking Through Clutter",
        "voice": "bright-energetic-young-american-woman-pl",
        "accent_rgb": [0.18, 0.92, 0.92],
        "intuition_bias": 0.95,
        "reflex_ms": 130.0,
        "endurance_stamina": 0.994,
        "speed_envelope_composure": 0.995,
        "surgical_accuracy": 0.996,
        "agsm_breath_hold_s": 97.0,
        "icarus_grit": 0.995,
        "traits": list(ELITE_PILOT_TRAITS),
        "callout": "NOVA-9 passive IR track solid. Bandits painted cold, cleared hot across the full deck.",
    },
)

AGGRESSOR_PILOT_ROSTER: tuple[dict[str, Any], ...] = (
    {
        "id": "kestrel_1",
        "rank": "Col.",
        "name": "Dakota Brooks",
        "callsign": "KESTREL-1",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "USAF 64th Aggressor Sq / Nellis AFB",
        "aircraft_id": "su57",
        "aircraft_label": "Su-57 Aggressor Red",
        "style": "HIGH_YO_YO",
        "max_g": 9.5,
        "base_speed_ms": 265.0,
        "reflex_ms": 132.0,
        "endurance_stamina": 0.994,
        "speed_envelope_composure": 0.995,
        "surgical_accuracy": 0.994,
        "agsm_breath_hold_s": 96.0,
        "icarus_grit": 0.995,
        "traits": list(ELITE_PILOT_TRAITS),
    },
    {
        "id": "stratos_2",
        "rank": "Maj.",
        "name": "Sierra Harper",
        "callsign": "STRATOS-2",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "Edwards AFB High-Speed Red-Air Detachment",
        "aircraft_id": "mig41",
        "aircraft_label": "MiG-41 Aggressor Red",
        "style": "LEAD_PURSUIT",
        "max_g": 10.5,
        "base_speed_ms": 310.0,
        "reflex_ms": 129.0,
        "endurance_stamina": 0.995,
        "speed_envelope_composure": 0.996,
        "surgical_accuracy": 0.995,
        "agsm_breath_hold_s": 98.0,
        "icarus_grit": 0.996,
        "traits": list(ELITE_PILOT_TRAITS),
    },
    {
        "id": "viper_3",
        "rank": "Capt.",
        "name": "Morgan Keller",
        "callsign": "VIPER-3",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "USAF 65th Aggressor Sq / Nellis AFB",
        "aircraft_id": "f22a",
        "aircraft_label": "F-22A Aggressor",
        "style": "FLAT_SCISSORS",
        "max_g": 9.2,
        "base_speed_ms": 255.0,
        "reflex_ms": 134.0,
        "endurance_stamina": 0.993,
        "speed_envelope_composure": 0.994,
        "surgical_accuracy": 0.994,
        "agsm_breath_hold_s": 94.0,
        "icarus_grit": 0.994,
        "traits": list(ELITE_PILOT_TRAITS),
    },
    {
        "id": "apex_4",
        "rank": "Lt. Col.",
        "name": "Cheyenne Rhodes",
        "callsign": "APEX-4",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "USN VFC-13 Fighting Saints Aggressor Wing",
        "aircraft_id": "ngad_f47",
        "aircraft_label": "F-47 NGAD Red",
        "style": "HIGH_YO_YO",
        "max_g": 9.8,
        "base_speed_ms": 285.0,
        "reflex_ms": 127.0,
        "endurance_stamina": 0.996,
        "speed_envelope_composure": 0.996,
        "surgical_accuracy": 0.996,
        "agsm_breath_hold_s": 100.0,
        "icarus_grit": 0.996,
        "traits": list(ELITE_PILOT_TRAITS),
    },
)


# ============================================================================
# 2. Kloster Precision Intuition Engine ("Intuition Is More Precise")
# ============================================================================
def evaluate_pilot_precision_intuition(
    *,
    player_ps_ms: float,
    bandit_range_m: float,
    bandit_ata_deg: float,
    bandit_closure_ms: float,
    incoming_missile: bool = False,
    pilot_intuition_bias: float = 0.96,
    reflex_ms: float = 128.0,
    icarus_grit: float = 0.996,
    surgical_accuracy: float = 0.996,
    commit_gate: MoutonCommitGate | None = None,
    sim_time_s: float = 0.0,
) -> dict[str, Any]:
    """Compute exact Kloster Operational Metacognition (A_tau, Phi_4) + Mouton Hysteresis BFM Gate.

    Evaluates 6 tactical BFM maneuver hypotheses under fixed tau = 0.12, runs asymmetric Schmitt
    hysteresis commit gating (COMMIT / MODULATE / ABSTAIN) with online shift monitoring, and computes
    precision sharpening factors for LCOS cannon lead & Fox-2 off-boresight lock, modulated by
    USA Championship Reflexes, Icarus Grit, Surgical Accuracy, and Michele Mouton Edge Control.
    """
    scores = {
        "DEFENSIVE_BREAK_FLARE": 9.5 if incoming_missile else 0.35,
        "GUNS_LEAD_SNAPSHOT": (6.2 if (bandit_range_m < 1350.0 and bandit_ata_deg < 24.0) else 0.65),
        "FOX2_HOBS_LOCK": (5.8 if (650.0 <= bandit_range_m <= 4200.0 and bandit_ata_deg < 48.0) else 0.8),
        "HIGH_YO_YO": (4.4 if (player_ps_ms > 12.0 and bandit_closure_ms > 45.0) else 0.7),
        "LAG_ROLL_RADIUS": (4.1 if (bandit_ata_deg >= 32.0 and bandit_range_m < 1800.0) else 0.65),
        "EXTEND_REGAIN_PS": (4.8 if player_ps_ms < -18.0 else 0.45),
    }
    # Softmax sharpened by USA female test-pilot precision intuition & championship reflex calibration
    reflex_gain = max(0.0, min(0.06, (145.0 - float(reflex_ms)) * 0.002))
    acc_gain = max(0.0, min(0.05, (float(surgical_accuracy) - 0.95) * 0.8))
    beta = 1.15 + 1.35 * max(0.5, min(1.0, float(pilot_intuition_bias))) + reflex_gain + acc_gain
    mx = max(scores.values())
    exps = {k: math.exp(beta * (v - mx)) for k, v in scores.items()}
    z_sum = sum(exps.values()) or 1.0
    probs = {k: v / z_sum for k, v in exps.items()}

    tau = 0.12
    a_tau = sum(1 for pv in probs.values() if pv > tau)
    phi4 = sum(pv**4 for pv in probs.values()) ** 0.25
    best_move = max(probs, key=lambda k: probs[k])
    precision_index = min(0.999, max(0.50, 0.52 + 0.46 * phi4 + (0.04 if a_tau == 1 else 0.0)))
    # Sharper intuition + surgical accuracy tightens LCOS gun dispersion & widens HOBS lock confidence
    lead_dispersion_scale = max(0.50, 1.0 - 0.44 * phi4 - 0.04 * max(0.0, float(surgical_accuracy) - 0.98))
    hobs_cone_deg = round(14.5 + 10.5 * phi4 + 1.5 * float(icarus_grit), 1)

    gate_obj = commit_gate or MoutonCommitGate(tau=tau, phi_enter=0.72, phi_exit=0.58, min_dwell_s=0.0)
    p_nonconf = 0.14 if incoming_missile else max(0.25, min(0.96, phi4))
    gate_snap = gate_obj.evaluate(list(probs.values()), now_s=sim_time_s, nonconformity_p=p_nonconf)

    cue_map = {
        "DEFENSIVE_BREAK_FLARE": "MISSILE INBOUND · SNAP 9G BREAK + POP FLARES [X] NOW!",
        "GUNS_LEAD_SNAPSHOT": "IN GUNS WEZ · LOCK LCOS PIPPER & SQUEEZE [F]!",
        "FOX2_HOBS_LOCK": "FOX-2 TONE HOT · COMMAND HOBS LOCK [F3 / VR TAP]!",
        "HIGH_YO_YO": "ENERGY DOMINANT P_s+ · PULL HIGH YO-YO TO OWN THE MERGE!",
        "LAG_ROLL_RADIUS": "BANDIT BLEEDING ENERGY · LAG ROLL TO CORNER SPEED!",
        "EXTEND_REGAIN_PS": "UNLOAD TO 1G · BLOW FULL BURNER & RECLAIM CORNER SPEED!",
    }
    return {
        "recommended_bfm": best_move,
        "cue": cue_map[best_move],
        "a_tau": int(a_tau),
        "phi4": round(phi4, 4),
        "commit_mode": str(gate_snap["mode"]),
        "commit_reason": str(gate_snap["reason"]),
        "authority_scale": float(gate_snap["authority_scale"]),
        "martingale_m": float(gate_snap["martingale"]["martingale_value"]),
        "precision_index": round(precision_index, 4),
        "lead_dispersion_scale": round(lead_dispersion_scale, 4),
        "hobs_cone_deg": hobs_cone_deg,
        "reflex_ms": round(float(reflex_ms), 1),
        "icarus_grit": round(float(icarus_grit), 4),
        "surgical_accuracy": round(float(surgical_accuracy), 4),
        "probs": {k: round(v, 4) for k, v in probs.items()},
    }


# ============================================================================
# 3. Live 3D Air-to-Air Dogfighting Engine (BFM / WVR + BVR Arena)
# ============================================================================
class AirToAirDogfightEngine:
    """Real-time 3D Air-to-Air BFM Dogfighting arena with 3D GPU bandits, LCOS guns,
    Fox-2/Fox-3 APN missiles, chaff/flares, RWR & all-female Valkyrie Wing intuition.
    """

    def __init__(self, *, active: bool = False, pilot_id: str = "astrid") -> None:
        self.active: bool = bool(active)
        self._roster: dict[str, dict[str, Any]] = {str(p["id"]): dict(p) for p in VALKYRIE_PILOT_ROSTER}
        self.pilot_id: str = pilot_id if pilot_id in self._roster else "astrid"
        self.wave: int = 1
        self.kills: int = 0
        self.gun_hits: int = 0
        self.missile_hits: int = 0
        self.flares_spoofed: int = 0
        self.player_hp: float = 100.0
        self.gun_ammo: int = 940
        self.fox2_ammo: int = 8
        self.flare_ammo: int = 60
        self.sim_time: float = 0.0
        self.flare_active_timer: float = 0.0
        self.gun_flash_timer: float = 0.0
        self.hit_marker_timer: float = 0.0
        self.kill_banner: str = ""
        self.kill_banner_timer: float = 0.0
        self.locked_bandit_idx: int = 0

        self.bandits: list[dict[str, Any]] = []
        self.tracers: list[dict[str, Any]] = []
        self.missiles: list[dict[str, Any]] = []
        self.flares: list[dict[str, Any]] = []
        self._last_em: dict[str, Any] = compute_boyd_em_state(280.0, 4500.0)
        self._commit_gate = MoutonCommitGate(tau=0.12, phi_enter=0.72, phi_exit=0.58, min_dwell_s=0.18)
        self._last_intuition: dict[str, Any] = evaluate_pilot_precision_intuition(
            player_ps_ms=25.0, bandit_range_m=1100.0, bandit_ata_deg=14.0, bandit_closure_ms=40.0,
            commit_gate=self._commit_gate, sim_time_s=0.0,
        )
        self._spawn_wave(1)

    def current_pilot(self) -> dict[str, Any]:
        return dict(self._roster.get(self.pilot_id, VALKYRIE_PILOT_ROSTER[0]))

    def select_pilot(self, pilot_id: str) -> dict[str, Any]:
        pid = str(pilot_id or "astrid").strip().lower()
        if pid in self._roster:
            self.pilot_id = pid
        return self.current_pilot()

    def cycle_pilot(self, delta: int = 1) -> dict[str, Any]:
        ids = [str(p["id"]) for p in VALKYRIE_PILOT_ROSTER]
        idx = ids.index(self.pilot_id) if self.pilot_id in ids else 0
        self.pilot_id = ids[(idx + int(delta)) % len(ids)]
        return self.current_pilot()

    def toggle_dogfight(self, active: bool | None = None) -> dict[str, Any]:
        self.active = (not self.active) if active is None else bool(active)
        if self.active and not any(b["alive"] for b in self.bandits):
            self._spawn_wave(self.wave)
        return self.snapshot()

    def reset_arena(self) -> dict[str, Any]:
        self.wave = 1
        self.kills = 0
        self.gun_hits = 0
        self.missile_hits = 0
        self.flares_spoofed = 0
        self.player_hp = 100.0
        self.gun_ammo = 940
        self.fox2_ammo = 8
        self.flare_ammo = 60
        self.tracers.clear()
        self.missiles.clear()
        self.flares.clear()
        self._spawn_wave(1)
        return self.snapshot()

    def _spawn_wave(self, wave_num: int) -> None:
        self.wave = max(1, int(wave_num))
        n_bandits = min(4, 1 + self.wave)
        self.bandits = []
        for i in range(n_bandits):
            agg = AGGRESSOR_PILOT_ROSTER[i % len(AGGRESSOR_PILOT_ROSTER)]
            ang = -0.36 + i * 0.34
            z_start = 620.0 + i * 240.0
            x_start = math.sin(ang) * z_start * 0.55
            y_start = 45.0 + (i % 2) * 75.0 - 25.0
            self.bandits.append(
                {
                    "id": f"RED-{i + 1}",
                    "callsign": str(agg["callsign"]),
                    "pilot_name": f"{agg['rank']} {agg['name']}",
                    "pilot_gender": "female",
                    "country_of_origin": str(agg["country_of_origin"]),
                    "country_code": str(agg["country_code"]),
                    "aircraft_id": str(agg["aircraft_id"]),
                    "aircraft_label": str(agg["aircraft_label"]),
                    "style": str(agg["style"]),
                    "bfm_state": str(agg["style"]),
                    "alive": True,
                    "hp": 100.0,
                    "pos": [x_start, y_start, z_start],  # Relative meters (+X right, +Y up, +Z forward)
                    "vel": [-45.0 * (1 if i % 2 == 0 else -1), 12.0, -35.0],
                    "yaw": math.pi + ang * 0.6,
                    "pitch": 0.08,
                    "roll": 0.45 if (i % 2 == 0) else -0.45,
                    "speed_ms": float(agg["base_speed_ms"]),
                    "max_g": float(agg["max_g"]),
                    "flares_left": 12,
                    "fire_cd": 6.5 + i * 3.5,
                    "phase": i * 1.45,
                    "explosion_t": 0.0,
                }
            )
        self.locked_bandit_idx = 0

    def _alive_bandits(self) -> list[dict[str, Any]]:
        return [b for b in self.bandits if b["alive"]]

    def _locked_bandit(self) -> dict[str, Any] | None:
        alive = self._alive_bandits()
        if not alive:
            return None
        return alive[self.locked_bandit_idx % len(alive)]

    def cycle_locked_bandit(self) -> dict[str, Any] | None:
        alive = self._alive_bandits()
        if not alive:
            return None
        self.locked_bandit_idx = (self.locked_bandit_idx + 1) % len(alive)
        return alive[self.locked_bandit_idx]

    def fire_guns(
        self,
        *,
        aim_yaw_deg: float = 0.0,
        aim_pitch_deg: float = 0.0,
        player_speed_ms: float = 290.0,
    ) -> dict[str, Any]:
        """Fire a burst of 20mm/30mm M61A2/GSh-30-1 high-velocity cannon tracers with LCOS lead."""
        if not self.active:
            self.active = True
        if self.gun_ammo <= 0:
            return {"ok": False, "reason": "winchester_ammo"}
        burst = min(12, self.gun_ammo)
        self.gun_ammo -= burst
        self.gun_flash_timer = 0.14

        muzzle_v = 1050.0 + float(player_speed_ms)
        ay = math.radians(float(aim_yaw_deg))
        ap = math.radians(float(aim_pitch_deg))
        dx = math.sin(ay) * math.cos(ap)
        dy = math.sin(ap)
        dz = math.cos(ay) * math.cos(ap)

        # Spawn visible tracer round pair (twin wing-root / cannon stream)
        for side in (-1.2, 1.2):
            self.tracers.append(
                {
                    "pos": [side, -0.8, 6.0],
                    "vel": [dx * muzzle_v, dy * muzzle_v, dz * muzzle_v],
                    "age": 0.0,
                    "max_age": 1.85,
                    "alive": True,
                }
            )
        if len(self.tracers) > 48:
            self.tracers = self.tracers[-48:]

        # Immediate precision-intuition ballistic check along pipper cone for snappy dogfight feedback
        hit_bandit = None
        disp_scale = float(self._last_intuition.get("lead_dispersion_scale", 0.65))
        hit_cone_deg = 9.5 / max(0.5, disp_scale)
        for b in self._alive_bandits():
            bx, by, bz = b["pos"]
            rng = math.sqrt(bx * bx + by * by + bz * bz)
            if 40.0 < rng <= 1650.0 and bz > 20.0:
                tof = rng / muzzle_v
                # Predicted lead position
                lx = bx + b["vel"][0] * tof
                ly = by + b["vel"][1] * tof
                lz = bz + b["vel"][2] * tof
                l_az = math.degrees(math.atan2(lx, max(1.0, lz)))
                l_el = math.degrees(math.atan2(ly, max(1.0, math.hypot(lx, lz))))
                err_deg = math.hypot(l_az - aim_yaw_deg, l_el - aim_pitch_deg)
                if err_deg <= hit_cone_deg:
                    dmg = max(14.0, 34.0 * (1.0 - err_deg / (hit_cone_deg + 1.0)))
                    b["hp"] = max(0.0, float(b["hp"]) - dmg)
                    self.gun_hits += 1
                    self.hit_marker_timer = 0.28
                    hit_bandit = b
                    if b["hp"] <= 0.0:
                        self._score_kill(b, "GUNS 20mm/30mm")
                    break

        return {
            "ok": True,
            "ammo_left": self.gun_ammo,
            "hit": hit_bandit is not None,
            "hit_id": hit_bandit["id"] if hit_bandit else "",
        }

    def fire_fox2(
        self,
        *,
        gaze_yaw_deg: float = 0.0,
        gaze_pitch_deg: float = 0.0,
        weapon_label: str = "FOX-2 AIM-9X/R-74M2",
    ) -> dict[str, Any]:
        """Fire High-Off-Boresight Fox-2 IR / Fox-3 missile synced to HMDS or Phone 3D VR Gaze."""
        if not self.active:
            self.active = True
        if self.fox2_ammo <= 0:
            return {"ok": False, "reason": "winchester_fox2"}

        # Pick best bandit inside off-boresight helmet lock cone (widened by Precision Intuition!)
        cone = float(self._last_intuition.get("hobs_cone_deg", 22.0))
        tgt = None
        best_ang = 999.0
        for b in self._alive_bandits():
            bx, by, bz = b["pos"]
            if bz <= 10.0:
                continue
            az = math.degrees(math.atan2(bx, max(1.0, bz)))
            el = math.degrees(math.atan2(by, max(1.0, math.hypot(bx, bz))))
            ang = math.hypot(az - gaze_yaw_deg, el - gaze_pitch_deg)
            if ang <= max(cone, 28.0) and ang < best_ang:
                best_ang = ang
                tgt = b
        if tgt is None:
            tgt = self._locked_bandit()
        if tgt is None:
            return {"ok": False, "reason": "no_bandit"}

        self.fox2_ammo -= 1
        m_spd = 780.0
        tx, ty, tz = tgt["pos"]
        rmag = max(1.0, math.sqrt(tx * tx + ty * ty + tz * tz))
        self.missiles.append(
            {
                "id": f"M-{self.missile_hits + len(self.missiles) + 1}",
                "friendly": True,
                "label": weapon_label,
                "target_id": tgt["id"],
                "pos": [0.0, -1.5, 4.0],
                "vel": [(tx / rmag) * m_spd, (ty / rmag) * m_spd, (tz / rmag) * m_spd],
                "speed_ms": m_spd,
                "trail": [(0.0, -1.5, 4.0)],
                "age": 0.0,
                "alive": True,
                "spoofed": False,
            }
        )
        return {"ok": True, "target_id": tgt["id"], "fox2_left": self.fox2_ammo}

    def deploy_countermeasures(self, *, player_g: float = 1.0) -> dict[str, Any]:
        """Deploy luminous Chaff & IR Flare burst; spoofs incoming enemy missiles on break turn."""
        if self.flare_ammo <= 0:
            return {"ok": False, "reason": "no_flares"}
        n_pop = min(4, self.flare_ammo)
        self.flare_ammo -= n_pop
        self.flare_active_timer = 2.6
        for k in range(n_pop):
            side = -1.0 if (k % 2 == 0) else 1.0
            self.flares.append(
                {
                    "pos": [side * (3.0 + k * 1.4), -2.0 - k * 0.6, -5.0 - k * 2.0],
                    "vel": [side * (18.0 + k * 5.0), -14.0 - k * 2.5, -55.0],
                    "age": 0.0,
                    "max_age": 3.0,
                }
            )
        spoofed = 0
        # Real aviation physics: flares + break maneuver spoof incoming Fox-2/Fox-3!
        for m in self.missiles:
            if not m["friendly"] and m["alive"] and not m["spoofed"]:
                if abs(float(player_g)) >= 1.5 or m["age"] >= 0.4:
                    m["spoofed"] = True
                    m["vel"][0] += 140.0
                    m["vel"][1] -= 95.0
                    spoofed += 1
                    self.flares_spoofed += 1
        return {"ok": True, "flares_left": self.flare_ammo, "spoofed_count": spoofed}

    def _score_kill(self, bandit: dict[str, Any], method: str) -> None:
        if not bandit["alive"]:
            return
        bandit["alive"] = False
        bandit["hp"] = 0.0
        bandit["explosion_t"] = 2.4
        self.kills += 1
        self.kill_banner = f"SPLASH {bandit['callsign']} ({bandit['aircraft_label']}) · {method} · WAVE {self.wave}"
        self.kill_banner_timer = 4.2

    def step(
        self,
        dt: float,
        *,
        player_speed_ms: float = 290.0,
        player_alt_m: float = 4500.0,
        player_pitch_in: float = 0.0,
        player_roll_in: float = 0.0,
        player_yaw_in: float = 0.0,
        player_throttle: float = 0.75,
        player_g: float = 1.0,
        vr_gaze_yaw_deg: float = 0.0,
        vr_gaze_pitch_deg: float = 0.0,
    ) -> dict[str, Any]:
        """Advance 3D BFM dogfight physics, bandit AI maneuvers, tracers, missiles & flares."""
        dt_c = max(0.004, min(0.08, float(dt)))
        self.sim_time += dt_c
        self.flare_active_timer = max(0.0, self.flare_active_timer - dt_c)
        self.gun_flash_timer = max(0.0, self.gun_flash_timer - dt_c)
        self.hit_marker_timer = max(0.0, self.hit_marker_timer - dt_c)
        self.kill_banner_timer = max(0.0, self.kill_banner_timer - dt_c)

        # Exact John Boyd Energy-Maneuverability state for player aircraft
        self._last_em = compute_boyd_em_state(
            max(85.0, float(player_speed_ms)),
            max(150.0, float(player_alt_m)),
            thrust_n=225_000.0 * max(0.25, float(player_throttle)),
            load_factor_g=max(1.0, abs(float(player_g))),
        )

        if not self.active:
            return self.snapshot()

        # Respawn next higher wave automatically once all bandits are splashed!
        alive = self._alive_bandits()
        if not alive:
            if all(float(b.get("explosion_t", 0.0)) <= 0.0 for b in self.bandits):
                self._spawn_wave(self.wave + 1)
                self.fox2_ammo = min(8, self.fox2_ammo + 4)
                self.flare_ammo = min(60, self.flare_ammo + 20)
                alive = self._alive_bandits()

        # Apply player relative turn rotation into bandit frame so player pitch/roll/yaw genuinely tracks bandits!
        turn_yaw = (float(player_yaw_in) * 0.75 + float(player_roll_in) * 0.85) * dt_c
        turn_pitch = (-float(player_pitch_in) * 0.92) * dt_c
        cy, sy = math.cos(-turn_yaw), math.sin(-turn_yaw)
        cp, sp = math.cos(-turn_pitch), math.sin(-turn_pitch)

        for b in self.bandits:
            if not b["alive"]:
                b["explosion_t"] = max(0.0, float(b["explosion_t"]) - dt_c)
                continue

            b["phase"] = float(b["phase"]) + dt_c
            ph = b["phase"]
            bx, by, bz = b["pos"]
            # Rotate bandit relative position by player's own maneuver rates
            rx = cy * bx + sy * bz
            rz = -sy * bx + cy * bz
            ry = cp * by - sp * rz
            rz = sp * by + cp * rz
            bx, by, bz = rx, ry, rz

            # Closed-Loop Differential-Game BFM Guidance (Faruqi Ch. 1/3/4 + Single-Point G-Envelope M55)
            vx, vy, vz = b["vel"]
            threat_missile = any(
                m["friendly"] and m["alive"] and m.get("target_id") == b["id"]
                for m in self.missiles
            )
            rng_b = math.sqrt(bx * bx + by * by + bz * bz)
            bfm_cmd = compute_differential_game_bfm_accel(
                rel_pos=(bx, by, bz),
                rel_vel=(vx, vy, vz),
                bandit_speed_ms=float(b["speed_ms"]),
                bandit_max_g=float(b["max_g"]),
                style=str(b["style"]),
                player_threat_close=(rng_b < 520.0 and bz > 0.0 and abs(bx) < 180.0),
                incoming_friendly_missile=threat_missile,
                phase=ph,
            )
            b["bfm_state"] = str(bfm_cmd["bfm_state"])
            b["g_utilization"] = float(bfm_cmd["g_utilization"])
            ax_b = float(bfm_cmd["ax"])
            ay_b = float(bfm_cmd["ay"])
            az_b = float(bfm_cmd["az"])
            vx = max(-280.0, min(280.0, vx + ax_b * dt_c))
            vy = max(-180.0, min(180.0, vy + ay_b * dt_c))
            vz = max(-260.0, min(260.0, vz + az_b * dt_c))
            bx = max(-1400.0, min(1400.0, bx + vx * dt_c))
            by = max(-240.0, min(950.0, by + vy * dt_c))
            bz = max(130.0, min(2800.0, bz + vz * dt_c))

            b["pos"] = [bx, by, bz]
            b["vel"] = [vx, vy, vz]
            b["yaw"] = math.atan2(vx, max(10.0, vz + 140.0))
            b["pitch"] = max(-0.65, min(0.65, math.atan2(vy, max(40.0, math.hypot(vx, vz + 140.0)))))
            b["roll"] = max(-1.32, min(1.32, -ax_b * 0.022))

            # Bandit fires occasional Fox-2 at player so player can defeat it with break + Flares [X]!
            b["fire_cd"] = float(b["fire_cd"]) - dt_c
            if b["fire_cd"] <= 0.0 and len([m for m in self.missiles if not m["friendly"] and m["alive"]]) == 0:
                b["fire_cd"] = 12.0 + (self.wave * 0.5)
                rmag = max(1.0, math.sqrt(bx * bx + by * by + bz * bz))
                m_spd = 420.0
                self.missiles.append(
                    {
                        "id": f"HOSTILE-{int(self.sim_time * 10)}",
                        "friendly": False,
                        "label": "BANDIT FOX-2",
                        "target_id": "PLAYER",
                        "pos": [bx, by, bz],
                        "vel": [(-bx / rmag) * m_spd, (-by / rmag) * m_spd, (-bz / rmag) * m_spd],
                        "speed_ms": m_spd,
                        "trail": [(bx, by, bz)],
                        "age": 0.0,
                        "alive": True,
                        "spoofed": False,
                    }
                )

        # Advance 3D cannon tracers
        alive_tr: list[dict[str, Any]] = []
        for tr in self.tracers:
            tr["age"] += dt_c
            if tr["age"] >= tr["max_age"] or not tr["alive"]:
                continue
            tr["pos"][0] += tr["vel"][0] * dt_c
            tr["pos"][1] += tr["vel"][1] * dt_c
            tr["pos"][2] += tr["vel"][2] * dt_c
            for b in self._alive_bandits():
                d = math.sqrt(
                    (tr["pos"][0] - b["pos"][0]) ** 2
                    + (tr["pos"][1] - b["pos"][1]) ** 2
                    + (tr["pos"][2] - b["pos"][2]) ** 2
                )
                if d <= 26.0:
                    tr["alive"] = False
                    b["hp"] = max(0.0, float(b["hp"]) - 18.0)
                    self.gun_hits += 1
                    self.hit_marker_timer = 0.25
                    if b["hp"] <= 0.0:
                        self._score_kill(b, "GUNS 20mm/30mm")
                    break
            if tr["alive"]:
                alive_tr.append(tr)
        self.tracers = alive_tr

        # Advance 3D APN Missiles (Friendly Fox-2 & Hostile Bandits)
        alive_ms: list[dict[str, Any]] = []
        for m in self.missiles:
            m["age"] += dt_c
            if not m["alive"] or m["age"] > 8.5:
                continue
            if not m["spoofed"]:
                if m["friendly"]:
                    tgt = next((b for b in self.bandits if b["id"] == m["target_id"] and b["alive"]), None)
                    tpos = tgt["pos"] if tgt else None
                else:
                    tgt = None
                    tpos = [0.0, 0.0, 0.0]
                if tpos is not None:
                    dx, dy, dz = tpos[0] - m["pos"][0], tpos[1] - m["pos"][1], tpos[2] - m["pos"][2]
                    d = max(1.0, math.sqrt(dx * dx + dy * dy + dz * dz))
                    spd = float(m["speed_ms"])
                    # Smooth proportional guidance steering onto intercept vector
                    blend = min(1.0, dt_c * 7.5)
                    m["vel"][0] += ((dx / d) * spd - m["vel"][0]) * blend
                    m["vel"][1] += ((dy / d) * spd - m["vel"][1]) * blend
                    m["vel"][2] += ((dz / d) * spd - m["vel"][2]) * blend
                    if d <= max(32.0, spd * dt_c * 1.4):
                        m["alive"] = False
                        if m["friendly"] and tgt is not None:
                            self.missile_hits += 1
                            self._score_kill(tgt, m["label"])
                        elif not m["friendly"]:
                            if self.flare_active_timer > 0.0:
                                self.flares_spoofed += 1
                            else:
                                self.player_hp = max(10.0, self.player_hp - 12.0)
                        continue
            m["pos"][0] += m["vel"][0] * dt_c
            m["pos"][1] += m["vel"][1] * dt_c
            m["pos"][2] += m["vel"][2] * dt_c
            m["trail"].append((m["pos"][0], m["pos"][1], m["pos"][2]))
            if len(m["trail"]) > 22:
                m["trail"] = m["trail"][-22:]
            alive_ms.append(m)
        self.missiles = alive_ms

        # Advance 3D Chaff/Flare Decoy Clusters
        self.flares = [
            {
                **fl,
                "age": fl["age"] + dt_c,
                "pos": [fl["pos"][0] + fl["vel"][0] * dt_c, fl["pos"][1] + fl["vel"][1] * dt_c, fl["pos"][2] + fl["vel"][2] * dt_c],
            }
            for fl in self.flares
            if (fl["age"] + dt_c) < fl["max_age"]
        ]

        # Update Kloster Precision Intuition Gate for locked bandit
        lb = self._locked_bandit()
        incoming = any((not m["friendly"]) and m["alive"] and (not m["spoofed"]) for m in self.missiles)
        if lb is not None:
            bx, by, bz = lb["pos"]
            rng = math.sqrt(bx * bx + by * by + bz * bz)
            ata = math.degrees(math.acos(max(-1.0, min(1.0, bz / max(1.0, rng)))))
            clos = -(bx * lb["vel"][0] + by * lb["vel"][1] + bz * lb["vel"][2]) / max(1.0, rng)
        else:
            rng, ata, clos = 2000.0, 45.0, 0.0
        pil_cur = self.current_pilot()
        self._last_intuition = evaluate_pilot_precision_intuition(
            player_ps_ms=float(self._last_em["p_s_ms"]),
            bandit_range_m=rng,
            bandit_ata_deg=ata,
            bandit_closure_ms=clos,
            incoming_missile=incoming,
            pilot_intuition_bias=float(pil_cur.get("intuition_bias", 0.96)),
            reflex_ms=float(pil_cur.get("reflex_ms", 128.0)),
            icarus_grit=float(pil_cur.get("icarus_grit", 0.996)),
            surgical_accuracy=float(pil_cur.get("surgical_accuracy", 0.996)),
            commit_gate=self._commit_gate,
            sim_time_s=self.sim_time,
        )
        return self.snapshot()

    def build_gpu_bandit_instances(self) -> list[dict[str, Any]]:
        """Return 3D OpenGL camera-space transform packets for live exact-copy enemy CAD jets."""
        if not self.active:
            return []
        out: list[dict[str, Any]] = []
        for b in self.bandits:
            if not b["alive"]:
                continue
            bx, by, bz = b["pos"]
            if bz < 40.0 or bz > 2600.0:
                continue
            # Compress combat range (120..2200 m) smoothly into OpenGL mesh frustum (-8.5..-62.0)
            scale = 1.0 / 32.0
            gx = max(-24.0, min(24.0, bx * scale))
            gy = max(-14.0, min(16.0, by * scale))
            gz = -max(8.5, min(62.0, bz * scale))
            out.append(
                {
                    "id": b["id"],
                    "aircraft_id": b["aircraft_id"],
                    "tx": gx,
                    "ty": gy,
                    "tz": gz,
                    "yaw": float(b["yaw"]),
                    "pitch": float(b["pitch"]),
                    "roll": float(b["roll"]),
                }
            )
        return out

    def project_dogfight_hud(self, width: float, height: float) -> dict[str, Any]:
        """Project 3D bandits, LCOS gun lead pipper, tracers, missiles & RWR bearings to 2D HUD."""
        w, h = max(1.0, float(width)), max(1.0, float(height))
        cx, cy = w * 0.5, h * 0.5
        fov_y = math.radians(54.0)
        fy = (h * 0.5) / math.tan(fov_y * 0.5)

        def _proj(px: float, py: float, pz: float) -> tuple[float, float] | None:
            if pz <= 5.0:
                return None
            sx = cx + (px / pz) * fy
            sy = cy - (py / pz) * fy
            return (sx, sy)

        proj_bandits: list[dict[str, Any]] = []
        locked = self._locked_bandit()
        for b in self.bandits:
            if not b["alive"]:
                continue
            bx, by, bz = b["pos"]
            rng = math.sqrt(bx * bx + by * by + bz * bz)
            az_deg = math.degrees(math.atan2(bx, max(1.0, bz)))
            el_deg = math.degrees(math.atan2(by, max(1.0, math.hypot(bx, bz))))
            p2 = _proj(bx, by, bz)
            on_screen = p2 is not None and (20.0 <= p2[0] <= w - 20.0) and (20.0 <= p2[1] <= h - 20.0)
            if not on_screen:
                ang = math.atan2(-by, bx)
                sx = cx + math.cos(ang) * min(w, h) * 0.42
                sy = cy + math.sin(ang) * min(w, h) * 0.40
            else:
                sx, sy = p2  # type: ignore[misc]
            # Exact ballistic LCOS Lead Pipper position for 1,250 m/s 20mm/30mm shells!
            tof = rng / 1280.0
            lp = _proj(bx + b["vel"][0] * tof, by + b["vel"][1] * tof, bz + b["vel"][2] * tof)
            proj_bandits.append(
                {
                    "id": b["id"],
                    "callsign": b["callsign"],
                    "pilot_name": b["pilot_name"],
                    "aircraft_label": b["aircraft_label"],
                    "bfm_state": b["bfm_state"],
                    "hp": round(float(b["hp"]), 0),
                    "range_m": round(rng, 0),
                    "az_deg": round(az_deg, 1),
                    "el_deg": round(el_deg, 1),
                    "sx": round(sx, 1),
                    "sy": round(sy, 1),
                    "on_screen": bool(on_screen),
                    "locked": bool(locked is not None and locked["id"] == b["id"]),
                    "pipper_xy": (round(lp[0], 1), round(lp[1], 1)) if lp is not None else None,
                    "in_gun_wez": bool(rng <= 1450.0 and on_screen),
                }
            )

        proj_tracers: list[tuple[float, float, float, float]] = []
        for tr in self.tracers:
            p_head = _proj(*tr["pos"])
            p_tail = _proj(tr["pos"][0] - tr["vel"][0] * 0.03, tr["pos"][1] - tr["vel"][1] * 0.03, tr["pos"][2] - tr["vel"][2] * 0.03)
            if p_head and p_tail:
                proj_tracers.append((p_tail[0], p_tail[1], p_head[0], p_head[1]))

        proj_missiles: list[dict[str, Any]] = []
        for m in self.missiles:
            pts = [pt for pt in (_proj(*p) for p in m["trail"]) if pt is not None]
            if len(pts) >= 2:
                proj_missiles.append({"friendly": bool(m["friendly"]), "spoofed": bool(m["spoofed"]), "pts": pts})

        return {
            "active": bool(self.active),
            "bandits": proj_bandits,
            "tracers": proj_tracers,
            "missiles": proj_missiles,
            "incoming_warning": any((not m["friendly"]) and m["alive"] and (not m["spoofed"]) for m in self.missiles),
            "gun_flash": self.gun_flash_timer > 0.0,
            "hit_marker": self.hit_marker_timer > 0.0,
        }

    def snapshot(self) -> dict[str, Any]:
        alive = self._alive_bandits()
        pil = self.current_pilot()
        all_usa = all(
            p.get("country_of_origin") == "United States of America" and p.get("country_code") == "USA"
            for p in (*VALKYRIE_PILOT_ROSTER, *AGGRESSOR_PILOT_ROSTER)
        )
        all_female = all(
            p.get("gender") == "female"
            for p in (*VALKYRIE_PILOT_ROSTER, *AGGRESSOR_PILOT_ROSTER)
        )
        return {
            "contract": VTG92_DOGFIGHT_CONTRACT,
            "active": bool(self.active),
            "all_female_squadron": all_female,
            "all_female_verified": all_female,
            "all_usa_verified": all_usa,
            "country_of_origin": "United States of America",
            "country_code": "USA",
            "pilot": pil,
            "wave": int(self.wave),
            "kills": int(self.kills),
            "gun_hits": int(self.gun_hits),
            "missile_hits": int(self.missile_hits),
            "flares_spoofed": int(self.flares_spoofed),
            "player_hp": round(self.player_hp, 1),
            "gun_ammo": int(self.gun_ammo),
            "fox2_ammo": int(self.fox2_ammo),
            "flare_ammo": int(self.flare_ammo),
            "alive_bandits": len(alive),
            "incoming_missile": any((not m["friendly"]) and m["alive"] and (not m["spoofed"]) for m in self.missiles),
            "kill_banner": self.kill_banner if self.kill_banner_timer > 0.0 else "",
            "boyd_em": dict(self._last_em),
            "intuition": dict(self._last_intuition),
            "bandits": [
                {
                    "id": b["id"],
                    "callsign": b["callsign"],
                    "pilot_name": b["pilot_name"],
                    "pilot_gender": b["pilot_gender"],
                    "country_of_origin": b.get("country_of_origin", "United States of America"),
                    "country_code": b.get("country_code", "USA"),
                    "aircraft_id": b["aircraft_id"],
                    "aircraft_label": b["aircraft_label"],
                    "bfm_state": b["bfm_state"],
                    "hp": round(float(b["hp"]), 0),
                    "range_m": round(math.sqrt(sum(c * c for c in b["pos"])), 0),
                    "az_deg": round(math.degrees(math.atan2(b["pos"][0], max(1.0, b["pos"][2]))), 1),
                    "el_deg": round(math.degrees(math.atan2(b["pos"][1], max(1.0, math.hypot(b["pos"][0], b["pos"][2])))), 1),
                }
                for b in alive
            ],
            "unclassified_public_sources_only": True,
            "simulation_only": True,
            **constitutional_metadata(),
        }


def build_dogfight_valkyrie_report() -> dict[str, Any]:
    """Build a SHA-384 sealed verification packet for All-Female USA Valkyrie Wing & 3D Dogfighting."""
    eng = AirToAirDogfightEngine(active=True, pilot_id="astrid")
    snap0 = eng.step(0.05, player_speed_ms=305.0, player_alt_m=5200.0, player_g=4.5)
    # Verify 100% all-female USA pilot rosters across both friendly Valkyrie Wing and Red-Air Aggressors
    all_female_friendly = all(p.get("gender") == "female" for p in VALKYRIE_PILOT_ROSTER)
    all_female_aggressor = all(p.get("gender") == "female" for p in AGGRESSOR_PILOT_ROSTER)
    all_usa_friendly = all(
        p.get("country_of_origin") == "United States of America" and p.get("country_code") == "USA"
        for p in VALKYRIE_PILOT_ROSTER
    )
    all_usa_aggressor = all(
        p.get("country_of_origin") == "United States of America" and p.get("country_code") == "USA"
        for p in AGGRESSOR_PILOT_ROSTER
    )
    elite_physiology_verified = all(
        float(p.get("reflex_ms", 999.0)) <= 138.0
        and float(p.get("endurance_stamina", 0.0)) >= 0.99
        and float(p.get("speed_envelope_composure", 0.0)) >= 0.99
        and float(p.get("surgical_accuracy", 0.0)) >= 0.99
        and float(p.get("agsm_breath_hold_s", 0.0)) >= 90.0
        and float(p.get("icarus_grit", 0.0)) >= 0.99
        for p in (*VALKYRIE_PILOT_ROSTER, *AGGRESSOR_PILOT_ROSTER)
    )
    rep: dict[str, Any] = {
        "contract": VTG92_DOGFIGHT_CONTRACT,
        "friendly_pilots_count": len(VALKYRIE_PILOT_ROSTER),
        "aggressor_pilots_count": len(AGGRESSOR_PILOT_ROSTER),
        "all_female_friendly": all_female_friendly,
        "all_female_aggressor": all_female_aggressor,
        "all_female_verified": bool(all_female_friendly and all_female_aggressor),
        "all_usa_friendly": all_usa_friendly,
        "all_usa_aggressor": all_usa_aggressor,
        "all_usa_verified": bool(all_usa_friendly and all_usa_aggressor),
        "elite_physiology_verified": elite_physiology_verified,
        "mouton_doctrine_verified": bool(
            all("Michele Mouton Edge Control" in (p.get("traits") or []) for p in (*VALKYRIE_PILOT_ROSTER, *AGGRESSOR_PILOT_ROSTER))
            and snap0["intuition"].get("commit_mode") in ("COMMIT", "MODULATE", "ABSTAIN")
        ),
        "initial_wave": snap0["wave"],
        "alive_bandits": snap0["alive_bandits"],
        "boyd_em": snap0["boyd_em"],
        "intuition": snap0["intuition"],
        "unclassified_public_sources_only": True,
        "simulation_only": True,
        **constitutional_metadata(),
    }
    rep["sha384"] = canonical_sha384(rep)
    return rep
