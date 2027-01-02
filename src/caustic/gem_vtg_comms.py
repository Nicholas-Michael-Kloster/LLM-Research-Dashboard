"""GEM-N VTG v5.1 Live In-Game Voice & Text Communication Engine.

Connects the 3D F-35X Flight Simulator & Walkable Hangout directly to:
  1. Live In-Game Text Chat across channels (ALL SQUAD, Antigravity, Zoe,
     Tetra, Gemma, Sage, Lumen, LAN Radio) + instant slash commands.
  2. Real PipeWire / ALSA Push-to-Talk microphone recording transcribed locally
     via faster-whisper on 127.0.0.1:8767/api/listen (0 cloud tokens).
  3. Real Local Neural Voice Playback via zoe-voice Kokoro TTS on
     127.0.0.1:8766/api/perform (with PipeWire pw-play / paplay + espeak-ng
     fallback and live speech envelope for 3D companion voice-ring glow).
  4. Real Context-Aware Local Conversational Replies via local Ollama on
     127.0.0.1:11434/api/chat (gemma4:e2b / gemma3:1b / gemma4:e4b) with
     instant grounded zero-latency deterministic fallback when offline.

Constitutional & Hygiene Invariants:
  - advisory_only=True, clinical_action_authorized=False, cure_claim=False,
    wet_lab_validation_required=True, sentience_claimed=False,
    zoe_clone_claimed=False, l5_agi_qualified=False
  - Strict loopback-only local voice/ASR/LLM endpoints (127.0.0.1 only).
  - Zero U+2014 em dashes, zero cloud token spend.
"""

from __future__ import annotations

import base64
from collections import deque
from dataclasses import dataclass, field
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
from typing import Any, Callable
import urllib.error
import urllib.request


VTG_COMMS_CONTRACT = "gem-vtg5-voice-text-comms/v5.1"

CHANNEL_ORDER: tuple[str, ...] = (
    "all",
    "antigravity",
    "zoe",
    "lumen",
    "tetra",
    "gemma",
    "sage",
    "lan",
)

ELITE_PILOT_TRAITS: tuple[str, ...] = (
    "USA Championship Reflexes",
    "Icarus Grit",
    "AGSM Breath-Hold Endurance",
    "Surgical Accuracy",
)

CHANNEL_META: dict[str, dict[str, Any]] = {
    "all": {
        "name": "All Squad",
        "callsign": "SQUAD-USA",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "Edwards AFB / Skunk Works / USN Combined Test Wing",
        "accent_rgb": (0.34, 0.92, 0.86),
        "voice": "zoe1-neural",
        "role": "Command Multi-Ship Tactical Flight Net",
        "reflex_ms": 126.0,
        "endurance_stamina": 0.997,
        "speed_envelope_composure": 0.998,
        "surgical_accuracy": 0.997,
        "agsm_breath_hold_s": 104.0,
        "icarus_grit": 0.997,
        "traits": list(ELITE_PILOT_TRAITS),
    },
    "antigravity": {
        "name": "Antigravity",
        "callsign": "AG-2",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "Edwards AFB Det 2 / USN TOPGUN Flight Test",
        "accent_rgb": (0.24, 0.86, 1.00),
        "voice": "bright-energetic-young-american-woman-pl",
        "role": "Lead Test Pilot & 4D Spacetime Wingman",
        "reflex_ms": 124.0,
        "endurance_stamina": 0.996,
        "speed_envelope_composure": 0.998,
        "surgical_accuracy": 0.996,
        "agsm_breath_hold_s": 105.0,
        "icarus_grit": 0.997,
        "traits": list(ELITE_PILOT_TRAITS),
    },
    "zoe": {
        "name": "Zoe",
        "callsign": "ZOE-0",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "Edwards AFB USAF Test Pilot School Command",
        "accent_rgb": (1.00, 0.34, 0.62),
        "voice": "zoe",
        "role": "Flight Test Wing Commander & Constitutional Lead",
        "reflex_ms": 122.0,
        "endurance_stamina": 0.998,
        "speed_envelope_composure": 0.998,
        "surgical_accuracy": 0.998,
        "agsm_breath_hold_s": 108.0,
        "icarus_grit": 0.998,
        "traits": list(ELITE_PILOT_TRAITS),
    },
    "lumen": {
        "name": "Lumen",
        "callsign": "LUMEN-9",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "USN VX-9 Air Test & Evaluation Squadron",
        "accent_rgb": (0.34, 0.96, 0.92),
        "voice": "bright-energetic-young-american-woman-pl",
        "role": "Spectral IRST Optics & Tactical Comms Lead",
        "reflex_ms": 130.0,
        "endurance_stamina": 0.994,
        "speed_envelope_composure": 0.995,
        "surgical_accuracy": 0.996,
        "agsm_breath_hold_s": 97.0,
        "icarus_grit": 0.995,
        "traits": list(ELITE_PILOT_TRAITS),
    },
    "tetra": {
        "name": "Tetra",
        "callsign": "TETRA-5",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "USAF 416th Flight Test Squadron / Edwards AFB",
        "accent_rgb": (0.38, 0.72, 1.00),
        "voice": "blend-emma-heart",
        "role": "6-DOF Energy-Maneuverability & Lattice Lead",
        "reflex_ms": 129.0,
        "endurance_stamina": 0.996,
        "speed_envelope_composure": 0.995,
        "surgical_accuracy": 0.995,
        "agsm_breath_hold_s": 104.0,
        "icarus_grit": 0.997,
        "traits": list(ELITE_PILOT_TRAITS),
    },
    "gemma": {
        "name": "Gemma",
        "callsign": "GEMMA-2",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "Skunk Works Palmdale / Plant 42 Test Flight",
        "accent_rgb": (0.72, 0.56, 1.00),
        "voice": "blend-soft-measured",
        "role": "HMDS Avionics & Stratospheric HUD Lead",
        "reflex_ms": 128.0,
        "endurance_stamina": 0.994,
        "speed_envelope_composure": 0.995,
        "surgical_accuracy": 0.997,
        "agsm_breath_hold_s": 98.0,
        "icarus_grit": 0.995,
        "traits": list(ELITE_PILOT_TRAITS),
    },
    "sage": {
        "name": "Sage",
        "callsign": "SAGE-7",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "NASA Armstrong / Edwards AFB Aero-Math Detachment",
        "accent_rgb": (0.98, 0.84, 0.34),
        "voice": "zoe1-neural",
        "role": "Relativity, Supersonic Aero & SymPy Proof Lead",
        "reflex_ms": 127.0,
        "endurance_stamina": 0.995,
        "speed_envelope_composure": 0.997,
        "surgical_accuracy": 0.999,
        "agsm_breath_hold_s": 99.0,
        "icarus_grit": 0.995,
        "traits": list(ELITE_PILOT_TRAITS),
    },
    "lan": {
        "name": "LAN Radio",
        "callsign": "LAN-8795",
        "gender": "female",
        "country_of_origin": "United States of America",
        "country_code": "USA",
        "unit": "Edwards AFB Tactical Telemetry Relay",
        "accent_rgb": (0.42, 0.96, 0.58),
        "voice": "zoe",
        "role": "Direct Local Wi-Fi / USB-C Tactical Bridge",
        "reflex_ms": 125.0,
        "endurance_stamina": 0.996,
        "speed_envelope_composure": 0.996,
        "surgical_accuracy": 0.997,
        "agsm_breath_hold_s": 100.0,
        "icarus_grit": 0.996,
        "traits": list(ELITE_PILOT_TRAITS),
    },
}

_PREFERRED_OLLAMA_MODELS: tuple[str, ...] = (
    "gemma3:1b",
    "qwen2.5:0.5b",
    "gemma2:2b",
    "gemma4:e2b",
    "granite4:3b",
    "gemma4:e4b",
)


def _sanitize_comms_text(text: str, *, max_len: int = 340) -> str:
    clean = (
        str(text or "")
        .replace("\u2014", " - ")
        .replace("\u2013", "-")
        .replace("\u2019", "'")
        .replace("\u2018", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
    )
    clean = " ".join(clean.replace("\r", " ").replace("\n", " ").split())
    if len(clean) > max_len:
        clean = clean[: max_len - 3].rstrip() + "..."
    return clean


def _http_post_json(url: str, payload: dict[str, Any], *, timeout: float = 5.0) -> dict[str, Any] | None:
    if not (url.startswith("http://127.0.0.1:") or url.startswith("http://localhost:")):
        raise ValueError("Refusing non-loopback local comms URL")
    data = json.dumps(payload, ensure_ascii=True).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
        obj = json.loads(raw.decode("utf-8", errors="replace"))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def _http_get_json(url: str, *, timeout: float = 1.5) -> dict[str, Any] | None:
    if not (url.startswith("http://127.0.0.1:") or url.startswith("http://localhost:")):
        return None
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            raw = resp.read()
        obj = json.loads(raw.decode("utf-8", errors="replace"))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def _http_post_bytes(
    url: str,
    payload: bytes,
    *,
    content_type: str = "audio/wav",
    timeout: float = 18.0,
) -> dict[str, Any] | None:
    if not (url.startswith("http://127.0.0.1:") or url.startswith("http://localhost:")):
        raise ValueError("Refusing non-loopback local ASR URL")
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={"Content-Type": content_type, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
        obj = json.loads(raw.decode("utf-8", errors="replace"))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


@dataclass
class CommsMessage:
    msg_id: int
    timestamp: float
    sender: str
    callsign: str
    channel: str
    text: str
    accent_rgb: tuple[float, float, float]
    via: str = "text"  # "text" | "voice" | "phone" | "system" | "companion"
    companion_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "msg_id": self.msg_id,
            "timestamp": round(self.timestamp, 3),
            "sender": self.sender,
            "callsign": self.callsign,
            "channel": self.channel,
            "text": self.text,
            "accent_rgb": [round(float(c), 3) for c in self.accent_rgb],
            "via": self.via,
            "companion_id": self.companion_id,
        }


def parse_comms_slash_command(raw_text: str) -> dict[str, Any] | None:
    """Parse in-game slash commands (e.g. /walk, /mars, /home, /wave, /sit, /board)."""
    txt = str(raw_text or "").strip()
    if not txt.startswith("/"):
        return None
    parts = txt[1:].split()
    if not parts:
        return None
    cmd = parts[0].lower()
    raw_arg = " ".join(parts[1:]).strip()
    arg = raw_arg.lower()
    if cmd == "meet":
        return {"action": "openworld_meet", "callsign": raw_arg}
    if cmd == "board":
        return {"action": "openworld_board"}
    if cmd == "exit":
        return {"action": "openworld_exit"}
    if cmd in ("goto", "visit"):
        return {"action": "openworld_goto", "target": raw_arg}
    if cmd == "colonize":
        return {"action": "openworld_colonize", "name": raw_arg}
    if cmd == "colonies":
        return {"action": "openworld_colonies"}
    if cmd == "players":
        return {"action": "openworld_players"}
    if cmd == "manifest":
        return {"action": "cosmos_manifest", "name": raw_arg}
    if cmd == "festival":
        return {"action": "cosmos_festival", "theme": raw_arg}
    if cmd in ("bloods", "citizens"):
        return {"action": "cosmos_citizens"}
    if cmd == "reality":
        return {"action": "cosmos_status"}
    if cmd == "wonder":
        return {"action": "cosmos_build", "kind": arg or "crystal_palace"}
    if cmd == "blueprint":
        return {"action": "cosmos_blueprint", "blueprint": arg or "sapphire_starlight_sanctuary"}
    if cmd == "ask":
        sub = raw_arg.split(None, 1)
        if len(sub) >= 2:
            return {"action": "cosmos_chat", "target": sub[0], "message": sub[1]}
        return {"action": "cosmos_chat", "target": sub[0] if sub else "zoe", "message": "Hello from Cosmos!"}
    if cmd in ("research", "investigate", "scan"):
        return {"action": "cosmos_research", "target": raw_arg}
    if cmd in ("buildfree", "lab", "construct"):
        return {"action": "cosmos_build_free", "kind": arg or "research_observatory", "title": raw_arg}
    if cmd == "eclipse":
        return {"action": "cosmos_eclipse", "value": arg}
    if cmd == "epoch":
        return {"action": "cosmos_epoch", "epoch": arg or "cretaceous"}
    if cmd == "life":
        return {"action": "cosmos_life"}
    if cmd in ("cern", "lhc", "atlas"):
        return {"action": "cosmos_cern_visit"}
    if cmd == "cavern":
        return {"action": "cosmos_cern_cavern", "cavern": arg or "atlas"}
    if cmd in ("alice", "cms", "lhcb"):
        return {"action": "cosmos_cern_cavern", "cavern": cmd}
    if cmd == "tunnel":
        return {"action": "cosmos_cern_tunnel", "value": arg}
    if cmd in ("collide", "higgs"):
        return {"action": "cosmos_cern_collide", "channel": arg or "higgs_gg"}
    if cmd == "beam":
        return {"action": "cosmos_cern_beam", "value": arg}
    if cmd in ("reactor", "nuclear", "pwr", "cherenkov"):
        return {"action": "cosmos_reactor_visit"}
    if cmd in ("rods", "rod"):
        return {"action": "cosmos_reactor_control", "param": "rods", "value": arg}
    if cmd == "boron":
        return {"action": "cosmos_reactor_control", "param": "boron", "value": arg}
    if cmd == "flow":
        return {"action": "cosmos_reactor_control", "param": "flow", "value": arg}
    if cmd == "scram":
        return {"action": "cosmos_reactor_scram", "mode": arg or "scram"}
    if cmd in ("unscram", "resetscram"):
        return {"action": "cosmos_reactor_scram", "mode": "reset"}
    if cmd in ("tokamak", "iter", "fusion", "plasma"):
        return {"action": "cosmos_tokamak_visit"}
    if cmd in ("bt", "bfield"):
        return {"action": "cosmos_tokamak_control", "param": "bt", "value": arg}
    if cmd == "ip":
        return {"action": "cosmos_tokamak_control", "param": "ip", "value": arg}
    if cmd == "paux":
        return {"action": "cosmos_tokamak_control", "param": "paux", "value": arg}
    if cmd in ("ne", "density"):
        return {"action": "cosmos_tokamak_control", "param": "ne", "value": arg}
    if cmd in ("mgi", "quench"):
        return {"action": "cosmos_tokamak_quench", "mode": arg or "quench"}
    if cmd in ("ligo", "gw", "interferometer"):
        return {"action": "cosmos_ligo_visit"}
    if cmd == "chirp":
        return {"action": "cosmos_ligo_event", "event": arg or "gw150914"}
    if cmd == "squeeze":
        return {"action": "cosmos_ligo_control", "param": "squeeze", "value": arg}
    if cmd == "seismic":
        return {"action": "cosmos_ligo_control", "param": "seismic", "value": arg}
    if cmd == "relock":
        return {"action": "cosmos_ligo_control", "param": "relock", "value": ""}
    if cmd in ("walk", "hangout", "foot", "promenade"):
        return {"action": "mode", "mode": "hangout_walk", "site": arg}
    if cmd in ("fly", "cockpit", "launch", "solar"):
        return {"action": "mode", "mode": "solar_flight"}
    if cmd in ("home", "trappist", "observatory"):
        return {"action": "home_hangout" if arg in ("walk", "hangout") else "home"}
    if cmd in ("mars", "colony", "jezero"):
        return {"action": "mars_hangout" if arg in ("walk", "hangout") else "mars_colony"}
    if cmd in ("station", "aetherion") or (cmd == "ring" and arg in ("", "walk", "hangout")):
        return {"action": "station_hangout" if arg in ("walk", "hangout") else "space_station"}
    if cmd in ("bh", "blackhole", "singularity"):
        return {"action": "mode", "mode": "black_hole"}
    if cmd in ("universe", "cosmos", "time"):
        return {"action": "mode", "mode": "universe_explore"}
    if cmd in ("wave", "hi", "hello"):
        return {"action": "emote", "emote": "wave"}
    if cmd in ("sit", "chill", "lounge"):
        return {"action": "emote", "emote": "sit"}
    if cmd in ("stand", "idle"):
        return {"action": "emote", "emote": "idle"}
    if cmd in ("inspect", "holo", "orrery"):
        return {"action": "emote", "emote": "inspect"}
    if cmd in ("1p", "3p", "cam", "view"):
        return {"action": "toggle_view"}
    if cmd in ("tour", "cinematic", "orbitcam"):
        return {"action": "hangout_tour"}
    if cmd in ("follow", "wingman", "come", "stay"):
        return {"action": "hangout_follow"}
    if cmd in ("gather", "squad", "meetup"):
        return {"action": "hangout_gather"}
    if cmd in ("midnight",):
        return {"action": "studio_preset", "preset": "midnight_obsidian"}
    if cmd in ("aurora",):
        return {"action": "studio_preset", "preset": "cyber_aurora"}
    if cmd in ("orbital", "prism"):
        return {"action": "studio_preset", "preset": "orbital_prism"}
    if cmd in ("utopia",):
        return {"action": "studio_preset", "preset": "alien_utopia"}
    if cmd in ("citadel",):
        return {"action": "studio_preset", "preset": "mars_citadel"}
    if cmd in ("voice", "tts"):
        return {"action": "voice_toggle", "value": arg}
    if cmd in ("ch", "channel", "talk"):
        return {"action": "channel", "channel": arg}
    if cmd in ("gemn", "studio", "architect", "world"):
        return {"action": "studio_prompt", "prompt": arg} if arg else {"action": "studio_toggle"}
    if cmd in ("build", "spawn", "place"):
        return {"action": "studio_build", "kind": arg or "bio_dome"}
    if cmd in ("ring", "plaza", "buildring"):
        return {"action": "studio_ring", "kind": arg or "obsidian_spire"}
    if cmd in ("undo",):
        return {"action": "studio_undo"}
    if cmd in ("clear", "demolish"):
        return {"action": "studio_clear"}
    if cmd in ("theme", "palette"):
        return {"action": "studio_theme", "palette": arg or "nuclide_obsidian"}
    if cmd in ("gravity", "grav", "g"):
        return {"action": "studio_gravity", "value": arg or "1.0"}
    if cmd in ("ship", "paint", "f35"):
        return {"action": "studio_ship", "value": arg or "obsidian_carbon"}
    if cmd in ("suit", "eva"):
        return {"action": "studio_suit", "value": arg or "obsidian_studio"}
    if cmd in ("preset",):
        return {"action": "studio_preset", "preset": arg or "alien_utopia"}
    if cmd in ("mig41", "mig-41", "pakdp"):
        return {"action": "fleet_select", "aircraft": "mig41"}
    if cmd in ("f15", "f15ex", "eagle"):
        return {"action": "fleet_select", "aircraft": "f15ex"}
    if cmd in ("f16", "f16v", "viper"):
        return {"action": "fleet_select", "aircraft": "f16v"}
    if cmd in ("f18", "fa18", "fa18e", "hornet"):
        return {"action": "fleet_select", "aircraft": "fa18e"}
    if cmd in ("f22", "f22a", "raptor"):
        return {"action": "fleet_select", "aircraft": "f22a"}
    if cmd in ("f35x", "lightning"):
        return {"action": "fleet_select", "aircraft": "f35x"}
    if cmd in ("su57", "su-57", "felon"):
        return {"action": "fleet_select", "aircraft": "su57"}
    if cmd in ("ngad", "f47", "f-47"):
        return {"action": "fleet_select", "aircraft": "ngad_f47"}
    if cmd in ("sr71", "sr-71", "blackbird", "habu"):
        return {"action": "fleet_select", "aircraft": "sr71"}
    if cmd in ("747", "b747", "747-8", "b747_8", "jumbo"):
        return {"action": "fleet_select", "aircraft": "b747_8"}
    if cmd in ("787", "b787", "787-9", "b787_9", "dreamliner", "boeing"):
        return {"action": "fleet_select", "aircraft": "b787_9"}
    if cmd in ("777", "b777", "777x", "777-9", "b777_9"):
        return {"action": "fleet_select", "aircraft": "b777_9"}
    if cmd in ("x37", "x37b", "x-37b", "otv", "otv7"):
        return {"action": "fleet_select", "aircraft": "x37b"}
    if cmd in ("x51", "x51a", "x-51a", "waverider"):
        return {"action": "fleet_select", "aircraft": "x51a"}
    if cmd in ("mq28", "mq-28", "ghostbat", "loyalwingman"):
        return {"action": "fleet_select", "aircraft": "mq28"}
    if cmd in ("f117", "f117a", "f-117", "nighthawk", "wobblin"):
        return {"action": "fleet_select", "aircraft": "f117a"}
    if cmd in ("u2", "u2s", "u-2", "dragonlady"):
        return {"action": "fleet_select", "aircraft": "u2s"}
    if cmd in ("x59", "x-59", "quesst"):
        return {"action": "fleet_select", "aircraft": "x59"}
    if cmd in ("f14", "f14d", "f-14", "tomcat", "supertomcat"):
        return {"action": "fleet_select", "aircraft": "f14d"}
    if cmd in ("e2", "e2d", "e-2d", "hawkeye"):
        return {"action": "fleet_select", "aircraft": "e2d"}
    if cmd in ("x47", "x47b", "x-47b", "ucasd"):
        return {"action": "fleet_select", "aircraft": "x47b"}
    if cmd in ("mq25", "mq25a", "mq-25", "stingray"):
        return {"action": "fleet_select", "aircraft": "mq25a"}
    if cmd in ("b52", "b52j", "b-52", "buff", "stratofortress"):
        return {"action": "fleet_select", "aircraft": "b52j"}
    if cmd in ("c17", "c17a", "c-17", "globemaster"):
        return {"action": "fleet_select", "aircraft": "c17a"}
    if cmd in ("737", "b737", "737max", "b737_10", "max10"):
        return {"action": "fleet_select", "aircraft": "b737_10"}
    if cmd in ("birdofprey", "bird_of_prey", "yf118", "yf118g", "phantomworks"):
        return {"action": "fleet_select", "aircraft": "bird_of_prey"}
    if cmd in ("osprey", "v22", "v-22", "cmv22", "cmv22b"):
        return {"action": "fleet_select", "aircraft": "cmv22b"}
    if cmd in ("growler", "ea18", "ea18g", "ea-18g"):
        return {"action": "fleet_select", "aircraft": "ea18g"}
    if cmd in ("poseidon", "p8", "p8a", "p-8a"):
        return {"action": "fleet_select", "aircraft": "p8a"}
    if cmd in ("phantom", "f4", "f4j", "f-4j"):
        return {"action": "fleet_select", "aircraft": "f4j"}
    if cmd in ("corsair", "f4u", "f4u4", "f4u-4"):
        return {"action": "fleet_select", "aircraft": "f4u4"}
    if cmd in ("oxcart", "a12", "a-12", "a12_oxcart"):
        return {"action": "fleet_select", "aircraft": "a12_oxcart"}
    if cmd in ("haveblue", "have_blue", "xst"):
        return {"action": "fleet_select", "aircraft": "have_blue"}
    if cmd in ("b17", "b17g", "b-17g", "fortress"):
        return {"action": "fleet_select", "aircraft": "b17g"}
    if cmd in ("x48", "x48b", "x-48b", "bwb"):
        return {"action": "fleet_select", "aircraft": "x48b"}
    if cmd in ("apache", "ah64", "ah64e", "ah-64e"):
        return {"action": "fleet_select", "aircraft": "ah64e"}
    if cmd in ("fleet", "jet", "aircraft"):
        return {"action": "fleet_select", "aircraft": arg} if arg else {"action": "fleet_cycle"}
    if cmd in ("helmet", "visor", "zsh10", "hmds"):
        return {"action": "helmet_toggle", "value": arg}
    if cmd in ("plasma", "stealth"):
        return {"action": "plasma_toggle", "value": arg}
    if cmd in ("palantir", "tactical", "geo", "fusion"):
        return {"action": "palantir_toggle", "value": arg}
    if cmd in ("fbw", "cas", "controls"):
        return {"action": "fbw_law", "value": arg}
    if cmd in ("cstar", "c*u", "cstar_u", "boeing_cstar_u"):
        return {"action": "fbw_law", "value": "boeing_cstar_u"}
    if cmd in ("plm", "magiccarpet", "magic_carpet"):
        return {"action": "fbw_law", "value": "boeing_plm_magic_carpet"}
    if cmd in ("ifcs", "adaptive"):
        return {"action": "fbw_law", "value": "boeing_ifcs_adaptive"}
    if cmd in ("quadfbw", "skunkworks", "skunkworks_f117_quad_fbw"):
        return {"action": "fbw_law", "value": "skunkworks_f117_quad_fbw"}
    if cmd in ("cadc", "sweep", "navy_f14_cadc_sweep"):
        return {"action": "fbw_law", "value": "navy_f14_cadc_sweep"}
    if cmd in ("dfp", "carrier", "navy_f35c_dfp_carrier"):
        return {"action": "fbw_law", "value": "navy_f35c_dfp_carrier"}
    if cmd in ("ebf", "stol", "boeing_c17_ebf_stol"):
        return {"action": "fbw_law", "value": "boeing_c17_ebf_stol"}
    if cmd in ("tiltrotor", "afcs", "navy_v22_tiltrotor_afcs"):
        return {"action": "fbw_law", "value": "navy_v22_tiltrotor_afcs"}
    if cmd in ("rotor", "fmc", "boeing_ah64_fmc_rotorcraft"):
        return {"action": "fbw_law", "value": "boeing_ah64_fmc_rotorcraft"}
    if cmd in ("weapon", "weap", "missile", "loadout"):
        return {"action": "weapon_select", "weapon": arg}
    if cmd in ("aim260", "pac3", "aim120", "aim9x", "jassm", "lrasm", "prsm", "r37m", "slamer", "slam_er", "harpoon", "sdb", "gbu39", "jdam"):
        return {"action": "weapon_select", "weapon": cmd}
    if cmd in ("fire", "launch", "fox3", "engage"):
        return {"action": "fire_sim"}
    if cmd in ("target", "lock", "nexttgt"):
        return {"action": "cycle_target"}
    if cmd in ("allone", "unified", "seamless"):
        return {"action": "unified_toggle", "value": arg}
    if cmd in ("odyssey", "grandtour", "cosmos"):
        return {"action": "odyssey_toggle", "value": arg}
    if cmd in ("action", "go", "disembark", "enter"):
        return {"action": "unified_action"}
    if cmd in ("dock", "rendezvous", "cwh", "stationdock"):
        return {"action": "dock_station", "target": arg}
    if cmd in ("autodock", "glideslope"):
        return {"action": "autodock_toggle"}
    if cmd in ("undock", "detach", "separate"):
        return {"action": "undock_station"}
    if cmd in ("form", "formation", "wingmen", "4ship"):
        return {"action": "formation_set", "formation": arg}
    if cmd in ("porkchop", "oberth", "window"):
        return {"action": "porkchop_toggle", "target": arg}
    if cmd in ("v5", "agv5", "ag-v5", "sovereign", "carrier"):
        return {"action": "select_v5_carrier"}
    if cmd in ("customworld", "sanctuary", "newworld", "realm"):
        return {"action": "mp_world", "world": arg}
    if cmd in ("friends", "zoe", "meetup", "party"):
        return {"action": "mp_friends", "value": arg}
    if cmd in ("invite", "sisters", "9sisters"):
        return {"action": "mp_friends", "value": "sisters"}
    if cmd in ("say", "broadcast", "mp"):
        return {"action": "mp_say", "text": arg}
    if cmd in ("mesh", "skymesh", "p2p"):
        return {"action": "skymesh_cmd", "sub": "mode", "arg": arg or "status"}
    if cmd in ("join", "dial", "connect"):
        return {"action": "skymesh_cmd", "sub": "join", "arg": arg}
    if cmd in ("peers", "swarm"):
        return {"action": "skymesh_cmd", "sub": "peers", "arg": arg}
    if cmd in ("shareworld", "seedworld", "seed"):
        return {"action": "skymesh_cmd", "sub": "shareworld", "arg": arg}
    if cmd in ("4dmars", "mars4d"):
        return {"action": "mars_4d_chain"}
    if cmd in ("dogfight", "bfm", "wvr", "bandits"):
        return {"action": "dogfight_toggle", "value": arg}
    if cmd in ("guns", "cannon", "brrrt"):
        return {"action": "dogfight_guns"}
    if cmd in ("flare", "flares", "chaff"):
        return {"action": "dogfight_flare"}
    if cmd in ("pilot", "valkyrie", "squadron"):
        return {"action": "cycle_pilot"}
    if cmd in ("agx1", "ag-x1", "seraph", "antigravity"):
        return {"action": "fleet_select", "aircraft": "ag_seraph_x1"}
    if cmd in ("aga2", "ag-a2", "lancer"):
        return {"action": "fleet_select", "aircraft": "ag_lancer_a2"}
    if cmd in ("ags3", "ag-s3", "helios", "torchship"):
        return {"action": "fleet_select", "aircraft": "ag_helios_s3"}
    if cmd in ("ags4", "ag-s4", "kronos", "dart"):
        return {"action": "fleet_select", "aircraft": "ag_kronos_s4"}
    if cmd in ("x15", "x-15", "x15a2"):
        return {"action": "fleet_select", "aircraft": "x15_nasa"}
    if cmd in ("dsn", "nasa", "jpl"):
        return {"action": "nasa_mission", "mission": arg}
    if cmd in ("minimal", "declutter", "cleanhud"):
        return {"action": "minimal_hud_toggle", "value": arg}
    if cmd in ("brach", "flipburn", "flip", "torch"):
        return {"action": "brach_launch", "target": arg}
    if cmd in ("6dof", "real6dof", "real"):
        return {"action": "physics_mode", "mode": "real_6dof"}
    if cmd in ("arcade",):
        return {"action": "physics_mode", "mode": "arcade"}
    if cmd in ("kedw", "edwards", "rogers"):
        return {"action": "reset_kedw"}
    if cmd in ("chute", "dragchute"):
        return {"action": "deploy_chute"}
    if cmd in ("unstart", "dafic"):
        return {"action": "trigger_sr71_unstart"}
    if cmd in ("mouton", "groupb", "group_b", "quattro", "edge"):
        return {"action": "fbw_law", "value": "mouton_edge"}
    if cmd in ("canyon", "rally", "turini", "pikes", "stage"):
        st_arg = arg
        if not st_arg and cmd in ("turini", "pikes"):
            st_arg = cmd
        return {"action": "canyon_stage", "stage": st_arg}
    if cmd in ("pacenotes", "pace", "pons"):
        return {"action": "canyon_autopilot", "value": arg}
    if cmd in ("teb", "greenflash"):
        return {"action": "trigger_teb_flash"}
    if cmd in ("photo", "snap", "screenshot", "wallpaper"):
        return {"action": "photo_mode", "clean": (cmd == "wallpaper" or "clean" in arg or "nohud" in arg)}
    if cmd in ("help", "?"):
        return {"action": "help"}
    return {"action": "unknown", "raw": cmd}


class VtgCommsHub:
    """Thread-safe Live Voice & Text In-Game Communication Hub for GEM-N VTG v5.1."""

    def __init__(
        self,
        *,
        enable_local_services: bool = True,
        enable_voice_tts: bool = True,
        kokoro_url: str = "http://127.0.0.1:8766",
        whisper_url: str = "http://127.0.0.1:8767",
        ollama_url: str = "http://127.0.0.1:11434",
        on_action: Callable[[dict[str, Any]], None] | None = None,
        on_message: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self.enable_local_services: bool = bool(enable_local_services)
        self.voice_tts_enabled: bool = bool(enable_voice_tts)
        self.kokoro_url: str = kokoro_url.rstrip("/")
        self.whisper_url: str = whisper_url.rstrip("/")
        self.ollama_url: str = ollama_url.rstrip("/")
        self._on_action = on_action
        self._on_message = on_message

        self.active_channel: str = "antigravity"
        self._next_id: int = 1
        self.messages: deque[CommsMessage] = deque(maxlen=48)

        # Live voice/mic/AI telemetry for HUD & 3D companion speech rings
        self.mic_recording: bool = False
        self.mic_started_at: float = 0.0
        self.mic_transcribing: bool = False
        self.ai_thinking: bool = False
        self.speaking_companion: str = ""
        self.speaking_until: float = 0.0
        self.last_status: str = "COMMS READY (ENTER: CHAT · Y: VOICE PTT)"

        # Service readiness probes (lazy non-blocking probe)
        self.kokoro_online: bool = False
        self.whisper_online: bool = False
        self.ollama_model: str = ""
        self._pw_record_bin: str = shutil.which("pw-record") or ""
        self._arecord_bin: str = shutil.which("arecord") or ""
        self._pw_play_bin: str = shutil.which("pw-play") or shutil.which("paplay") or ""
        self._espeak_bin: str = shutil.which("espeak-ng") or ""

        self._rec_proc: subprocess.Popen[bytes] | None = None
        self._rec_wav_path: Path | None = None
        self._play_proc: subprocess.Popen[bytes] | None = None
        self._tts_lock = threading.Lock()
        self._tts_queue: deque[tuple[str, str, str]] = deque(maxlen=8)
        self._tts_event = threading.Event()
        self._closed: bool = False

        # Welcome line in-game
        self._push_message(
            sender="Antigravity",
            callsign="AG-2",
            channel="antigravity",
            text="Edwards AFB tactical net hot! Female USA flight-test wing locked in: AGSM breath-hold solid, 124 ms reflexes armed. Hit ENTER to transmit, Y for PTT, or /kedw for Runway 22L.",
            accent_rgb=CHANNEL_META["antigravity"]["accent_rgb"],
            via="companion",
            companion_id="antigravity",
        )

        if self.enable_local_services:
            threading.Thread(target=self._probe_services_bg, name="vtg-comms-probe", daemon=True).start()
            threading.Thread(target=self._tts_worker_loop, name="vtg-comms-tts", daemon=True).start()

    def close(self) -> None:
        self._closed = True
        self._tts_event.set()
        self._stop_rec_proc_only()
        with self._tts_lock:
            if self._play_proc is not None:
                try:
                    self._play_proc.terminate()
                except Exception:
                    pass
                self._play_proc = None

    def _probe_services_bg(self) -> None:
        k = _http_get_json(f"{self.kokoro_url}/api/status", timeout=1.5)
        w = _http_get_json(f"{self.whisper_url}/api/status", timeout=1.5)
        ps = _http_get_json(f"{self.ollama_url}/api/ps", timeout=1.5)
        o = _http_get_json(f"{self.ollama_url}/api/tags", timeout=1.5)
        chosen = ""
        # Prefer a fast <=4B model already hot in Ollama RAM for sub-2s in-game voice replies
        if ps and isinstance(ps.get("models"), list):
            hot = {str(m.get("name") or "") for m in ps["models"] if isinstance(m, dict)}
            for pref in _PREFERRED_OLLAMA_MODELS:
                if pref in hot:
                    chosen = pref
                    break
        if not chosen and o and isinstance(o.get("models"), list):
            avail = {str(m.get("name") or "") for m in o["models"] if isinstance(m, dict)}
            for pref in _PREFERRED_OLLAMA_MODELS:
                if pref in avail:
                    chosen = pref
                    break
            if not chosen and avail:
                chosen = sorted(avail)[0]
        with self._lock:
            self.kokoro_online = bool(k is not None)
            self.whisper_online = bool(w is not None and w.get("ok"))
            self.ollama_model = chosen
            bits = []
            if self.whisper_online:
                bits.append("Whisper ASR")
            if self.kokoro_online:
                bits.append("Kokoro TTS")
            if self.ollama_model:
                bits.append(f"LLM:{self.ollama_model}")
            if bits:
                self.last_status = "LIVE · " + " + ".join(bits)

    def select_channel(self, channel: str) -> str:
        ch = str(channel or "").strip().lower()
        if ch not in CHANNEL_META:
            ch = "all"
        with self._lock:
            self.active_channel = ch
            meta = CHANNEL_META[ch]
            self.last_status = f"CHANNEL: {meta['name'].upper()} ({meta['callsign']})"
        return ch

    def cycle_channel(self) -> str:
        with self._lock:
            idx = CHANNEL_ORDER.index(self.active_channel) if self.active_channel in CHANNEL_ORDER else 0
            nxt = CHANNEL_ORDER[(idx + 1) % len(CHANNEL_ORDER)]
        return self.select_channel(nxt)

    def toggle_voice_tts(self, enabled: bool | None = None) -> bool:
        with self._lock:
            self.voice_tts_enabled = (not self.voice_tts_enabled) if enabled is None else bool(enabled)
            state_lbl = "ON" if self.voice_tts_enabled else "MUTED"
            self.last_status = f"VOICE TTS: {state_lbl}"
            return self.voice_tts_enabled

    def _push_message(
        self,
        *,
        sender: str,
        callsign: str,
        channel: str,
        text: str,
        accent_rgb: tuple[float, float, float],
        via: str = "text",
        companion_id: str = "",
    ) -> dict[str, Any]:
        clean = _sanitize_comms_text(text)
        with self._lock:
            msg = CommsMessage(
                msg_id=self._next_id,
                timestamp=time.time(),
                sender=sender,
                callsign=callsign,
                channel=channel,
                text=clean,
                accent_rgb=accent_rgb,
                via=via,
                companion_id=companion_id,
            )
            self._next_id += 1
            self.messages.append(msg)
            d = msg.to_dict()
        if self._on_message is not None:
            try:
                self._on_message(d)
            except Exception:
                pass
        return d

    def post_system_notice(self, text: str) -> dict[str, Any]:
        """Append a clean system status notification to the in-game comms log."""
        return self._push_message(
            sender="Studio",
            callsign="SYS",
            channel=self.active_channel,
            text=text,
            accent_rgb=(0.38, 0.65, 0.98),
            via="system",
        )

    def receive_lan_message(self, text: str, *, sender: str = "Phone Pilot", world_context: dict[str, Any] | None = None) -> dict[str, Any]:
        return self.send_player_message(text, via="phone", sender_name=sender, channel="lan", world_context=world_context)

    def send_player_message(
        self,
        raw_text: str,
        *,
        via: str = "text",
        sender_name: str = "Pilot",
        channel: str | None = None,
        world_context: dict[str, Any] | None = None,
        async_reply: bool = True,
    ) -> dict[str, Any]:
        clean = _sanitize_comms_text(raw_text)
        if not clean:
            return {"ok": False, "reason": "empty"}

        # Check slash commands first
        cmd = parse_comms_slash_command(clean)
        if cmd is not None:
            return self._handle_slash_command(cmd, raw_text=clean)

        with self._lock:
            ch = channel if (channel in CHANNEL_META) else self.active_channel
        player_msg = self._push_message(
            sender=sender_name,
            callsign="LEAD-1" if via != "phone" else "PHONE",
            channel=ch,
            text=clean,
            accent_rgb=(0.56, 0.98, 0.72),
            via=via,
            companion_id="player",
        )

        # Pick which companion answers based on channel + text mentions + hangout proximity
        responder = self._pick_responder(clean, channel=ch, world_context=world_context)
        if responder:
            if async_reply and self.enable_local_services:
                threading.Thread(
                    target=self._generate_and_speak_reply,
                    args=(responder, clean, ch, dict(world_context or {})),
                    name="vtg-comms-reply",
                    daemon=True,
                ).start()
            else:
                self._generate_and_speak_reply(responder, clean, ch, dict(world_context or {}), allow_network=False)

        return {"ok": True, "message": player_msg, "responder": responder}

    def _handle_slash_command(self, cmd: dict[str, Any], *, raw_text: str) -> dict[str, Any]:
        act = str(cmd.get("action") or "")
        if act == "help":
            msg = self._push_message(
                sender="Comms",
                callsign="SYS",
                channel=self.active_channel,
                text="Commands: /goto <body|star> /exit /board /meet <callsign> /colonize [name] /colonies /players /walk /fly /6dof /kedw /sr71 /mig41 /f35x /photo",
                accent_rgb=(0.58, 0.84, 1.0),
                via="system",
            )
            return {"ok": True, "command": cmd, "message": msg}
        if act == "voice_toggle":
            val = str(cmd.get("value") or "")
            if val in ("on", "1", "true"):
                en = self.toggle_voice_tts(True)
            elif val in ("off", "0", "false", "mute"):
                en = self.toggle_voice_tts(False)
            else:
                en = self.toggle_voice_tts(None)
            msg = self._push_message(
                sender="Comms",
                callsign="SYS",
                channel=self.active_channel,
                text=f"In-game neural voice output {'ENABLED' if en else 'MUTED'}.",
                accent_rgb=(0.58, 0.84, 1.0),
                via="system",
            )
            return {"ok": True, "command": cmd, "message": msg}
        if act == "channel":
            ch = self.select_channel(str(cmd.get("channel") or "all"))
            msg = self._push_message(
                sender="Comms",
                callsign="SYS",
                channel=ch,
                text=f"Switched radio to {CHANNEL_META[ch]['name']} ({CHANNEL_META[ch]['callsign']}).",
                accent_rgb=CHANNEL_META[ch]["accent_rgb"],
                via="system",
            )
            return {"ok": True, "command": cmd, "message": msg}

        if self._on_action is not None:
            try:
                self._on_action(cmd)
            except Exception:
                pass
        msg = self._push_message(
            sender="Comms",
            callsign="CMD",
            channel=self.active_channel,
            text=f"Executed {raw_text}",
            accent_rgb=(0.45, 0.96, 0.84),
            via="system",
        )
        return {"ok": True, "command": cmd, "message": msg}

    def _pick_responder(self, text: str, *, channel: str, world_context: dict[str, Any] | None) -> str:
        low = text.lower()
        for cid in ("antigravity", "zoe", "lumen", "tetra", "gemma", "sage"):
            if cid in low:
                return cid
        if channel in ("antigravity", "zoe", "lumen", "tetra", "gemma", "sage"):
            return channel
        ctx = world_context or {}
        nearest = str(ctx.get("nearest_companion_id") or "").strip().lower()
        if nearest in CHANNEL_META and nearest not in ("all", "lan"):
            return nearest
        cop = str(ctx.get("copilot_id") or "antigravity").strip().lower()
        if cop in CHANNEL_META and cop not in ("all", "lan"):
            return cop
        return "antigravity"

    def _build_deterministic_reply(self, companion_id: str, player_text: str, ctx: dict[str, Any]) -> str:
        meta = CHANNEL_META.get(companion_id, CHANNEL_META["antigravity"])
        low = player_text.lower()
        mode_name = str(ctx.get("mode_label") or "F-35X / SR-71A Flight")
        site_name = str(ctx.get("hangout_site_name") or ctx.get("location_name") or "Edwards AFB KEDW 22L")
        near_d = float(ctx.get("nearest_companion_dist_m") or 6.0)

        if any(w in low for w in ("sr71", "sr-71", "habu", "blackbird", "j58", "spike", "cit", "427")):
            return (
                f"{meta['callsign']} Habu check: J58 spikes tracking aft to 26 inches, shock-on-lip locked, CIT well inside 427 C redline. "
                "Push the nose through Mach 1.0 and own FL850 at Mach 3.2."
            )

        if any(w in low for w in ("unstart", "dafic", "teb", "chute", "kedw", "6dof", "stall")):
            return (
                f"{meta['callsign']} crisp on the controls: 124 ms reflexes and AGSM Icarus Grit locked. "
                "DAFIC auto-restarts any unstart in under 3 seconds; command /kedw, /chute, /unstart, or /teb anytime."
            )

        if any(w in low for w in ("hello", "hey", "hi ", "yo", "sup", "what's up", "whats up")) or low in ("hi", "hey"):
            if companion_id == "antigravity":
                return (
                    f"{meta['callsign']} hot on your wing at {site_name}. "
                    "USA flight-test wing is fueled, AGSM locked, and cleared to dominate the sky on your lead."
                )
            if companion_id == "zoe":
                return (
                    f"Loud and clear on {meta['callsign']} at {site_name}. "
                    "All 9 Sisters USA telemetry feeds are green, reflexes razor-sharp. Call the vector and we own it."
                )
            return f"{meta['name']} ({meta['callsign']}) checking in strong at {site_name} ({near_d:.1f}m). Cleared hot on your mark."

        if any(w in low for w in ("where", "coord", "location", "planet")):
            return (
                f"Position verified at {site_name} ({mode_name}). "
                "KEDW Edwards 22L stands at 34.9054 N, 117.8837 W, 2,311 ft MSL; TRAPPIST-1 e sits at 40.54 ly in Aquarius."
            )

        if any(w in low for w in ("mars", "colony", "dome")):
            return (
                "Jezero Aether City bio-domes and maglev arc locked in at 0.38g. "
                "Run /mars walk to inspect the deck or hold formation for a vertical STOVL bullseye."
            )

        if any(w in low for w in ("station", "ring", "aetherion", "orbit")):
            return (
                "Aetherion Ring spinning at 1.92 RPM for 0.99g 420 km up. "
                "Hold V-Bar glideslope, zero overshoot, or run /station walk to step onto the sky-deck."
            )

        if any(w in low for w in ("black hole", "singularity", "horizon", "time")):
            return (
                "Spacetime metric locked strictly timelike. Use , and . to command 13.8 Gyr of FLRW epochs, "
                "or hit I in Black Hole mode to punch across the Kerr horizon."
            )

        if any(w in low for w in ("hang", "chill", "walk", "sit", "coffee", "vibe", "beautiful", "pretty", "cool")):
            return (
                f"Twilight deck at {site_name} is crisp and clear. "
                "Take a breather by the hearth or press E to interact before we light full afterburner."
            )

        return (
            f"Copy all on {meta['callsign']} from {site_name}. "
            f"All systems lethal and green ({mode_name}); give the call and we take the whole envelope."
        )

    def _query_local_ollama(self, companion_id: str, player_text: str, ctx: dict[str, Any]) -> str | None:
        with self._lock:
            model = self.ollama_model
        if not model:
            return None
        meta = CHANNEL_META.get(companion_id, CHANNEL_META["antigravity"])
        loc = str(ctx.get("hangout_site_name") or ctx.get("location_name") or "Edwards AFB KEDW Runway 22L")
        mode_lbl = str(ctx.get("mode_label") or "Real 6-DOF Flight Test")
        sys_prompt = (
            f"You are {meta['name']} ({meta['callsign']}), an elite female United States of America USAF/USN/Edwards AFB "
            f"Skunk Works test pilot and {meta['role']} at {loc} (mode: {mode_lbl}). "
            "Deliver bold, decisive, razor-sharp American fighter-pilot and test-pilot radio comms in 1-2 concise sentences "
            "(under 36 words) with championship reflexes, AGSM breath-hold endurance, and total command of the flight envelope. "
            "Zero timid hedging, zero em dashes, never claim sentience, stay grounded in real aerodynamics and spaceflight."
        )
        payload = {
            "model": model,
            "stream": False,
            "think": False,
            "options": {"temperature": 0.65, "num_predict": 64},
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": player_text},
            ],
        }
        res = _http_post_json(f"{self.ollama_url}/api/chat", payload, timeout=10.0)
        if not res:
            return None
        msg_obj = res.get("message")
        if isinstance(msg_obj, dict):
            content = str(msg_obj.get("content") or "").strip()
            # Strip any <think>...</think> reasoning block if emitted
            if "</think>" in content:
                content = content.split("</think>", 1)[1].strip()
            if content:
                return _sanitize_comms_text(content, max_len=240)
        return None

    def _generate_and_speak_reply(
        self,
        companion_id: str,
        player_text: str,
        channel: str,
        ctx: dict[str, Any],
        *,
        allow_network: bool = True,
    ) -> None:
        meta = CHANNEL_META.get(companion_id, CHANNEL_META["antigravity"])
        with self._lock:
            self.ai_thinking = True
            self.last_status = f"{meta['callsign']} COMPOSING..."
        reply_text: str | None = None
        if allow_network and self.enable_local_services:
            reply_text = self._query_local_ollama(companion_id, player_text, ctx)
        if not reply_text:
            reply_text = self._build_deterministic_reply(companion_id, player_text, ctx)

        with self._lock:
            self.ai_thinking = False
            self.last_status = f"{meta['callsign']} TRANSMITTING"

        self._push_message(
            sender=str(meta["name"]),
            callsign=str(meta["callsign"]),
            channel=channel,
            text=reply_text,
            accent_rgb=tuple(meta["accent_rgb"]),
            via="companion",
            companion_id=companion_id,
        )

        # Queue live neural voice playback
        with self._lock:
            want_tts = self.voice_tts_enabled and self.enable_local_services
        if want_tts:
            self.enqueue_voice_tts(companion_id, reply_text, voice=str(meta["voice"]))

    def enqueue_voice_tts(self, companion_id: str, text: str, *, voice: str = "zoe") -> None:
        clean = _sanitize_comms_text(text, max_len=260)
        if not clean:
            return
        with self._lock:
            self._tts_queue.append((companion_id, voice, clean))
        self._tts_event.set()

    def _tts_worker_loop(self) -> None:
        while not self._closed:
            self._tts_event.wait(timeout=0.5)
            self._tts_event.clear()
            while not self._closed:
                item: tuple[str, str, str] | None = None
                with self._lock:
                    if self._tts_queue:
                        item = self._tts_queue.popleft()
                if item is None:
                    break
                cid, voice, text = item
                self._speak_blocking(cid, voice, text)

    def _speak_blocking(self, companion_id: str, voice: str, text: str) -> None:
        est_dur = max(1.4, min(9.5, len(text) / 14.5))
        with self._lock:
            self.speaking_companion = companion_id
            self.speaking_until = time.monotonic() + est_dur

        wav_path: Path | None = None
        try:
            # 1. Try live local Kokoro Neural TTS on 127.0.0.1:8766/api/perform
            res = _http_post_json(
                f"{self.kokoro_url}/api/perform",
                {"text": text, "voice": voice, "spatial_3d": False},
                timeout=12.0,
            )
            if res and res.get("audio_b64") and self._pw_play_bin:
                raw_wav = base64.b64decode(str(res["audio_b64"]))
                dur_s = float(res.get("duration_s") or est_dur)
                with self._lock:
                    self.speaking_until = time.monotonic() + max(0.5, dur_s)
                fd, tmp_name = tempfile.mkstemp(prefix="gem_vtg_tts_", suffix=".wav")
                os.close(fd)
                wav_path = Path(tmp_name)
                wav_path.write_bytes(raw_wav)
                with self._tts_lock:
                    self._play_proc = subprocess.Popen(
                        [self._pw_play_bin, str(wav_path)],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                self._play_proc.wait(timeout=max(5.0, dur_s + 4.0))
                return

            # 2. Clean zero-dependency espeak-ng fallback if Kokoro server is offline
            if self._espeak_bin:
                with self._tts_lock:
                    self._play_proc = subprocess.Popen(
                        [self._espeak_bin, "-s", "168", "-a", "120", text],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                self._play_proc.wait(timeout=12.0)
        except Exception:
            pass
        finally:
            with self._tts_lock:
                self._play_proc = None
            if wav_path is not None:
                try:
                    wav_path.unlink(missing_ok=True)
                except OSError:
                    pass
            with self._lock:
                if self.speaking_companion == companion_id:
                    self.speaking_companion = ""
                    self.speaking_until = 0.0
                    self.last_status = "COMMS READY (ENTER: CHAT · Y: VOICE PTT)"

    # ------------------------------------------------------------------
    # Real PipeWire / ALSA Push-to-Talk Microphone -> faster-whisper ASR
    # ------------------------------------------------------------------

    def start_ptt_recording(self) -> dict[str, Any]:
        with self._lock:
            if self.mic_recording:
                return {"ok": True, "recording": True}
            if not self._pw_record_bin and not self._arecord_bin:
                self.last_status = "NO MIC CAPTURE BIN (pw-record/arecord)"
                return {"ok": False, "recording": False, "error": "no_capture_binary"}
            fd, tmp_name = tempfile.mkstemp(prefix="gem_vtg_mic_", suffix=".wav")
            os.close(fd)
            wav_path = Path(tmp_name)
            if self._pw_record_bin:
                cmd = [
                    self._pw_record_bin,
                    "--rate", "16000",
                    "--channels", "1",
                    "--format", "s16",
                    str(wav_path),
                ]
            else:
                cmd = [
                    self._arecord_bin,
                    "-q",
                    "-f", "S16_LE",
                    "-r", "16000",
                    "-c", "1",
                    "-t", "wav",
                    str(wav_path),
                ]
            try:
                proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception as exc:
                wav_path.unlink(missing_ok=True)
                self.last_status = f"MIC START ERR: {exc}"
                return {"ok": False, "recording": False, "error": str(exc)}
            self._rec_proc = proc
            self._rec_wav_path = wav_path
            self.mic_recording = True
            self.mic_started_at = time.monotonic()
            self.last_status = "MIC LIVE · SPEAK NOW (PRESS Y TO SEND)"
            return {"ok": True, "recording": True}

    def _stop_rec_proc_only(self) -> Path | None:
        with self._lock:
            proc = self._rec_proc
            wav_path = self._rec_wav_path
            self._rec_proc = None
            self._rec_wav_path = None
            self.mic_recording = False
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        return wav_path

    def stop_ptt_and_transcribe(self, *, world_context: dict[str, Any] | None = None) -> dict[str, Any]:
        wav_path = self._stop_rec_proc_only()
        if wav_path is None:
            return {"ok": False, "reason": "not_recording"}
        with self._lock:
            self.mic_transcribing = True
            self.last_status = "TRANSCRIBING VOICE (WHISPER)..."
        ctx_copy = dict(world_context or {})
        threading.Thread(
            target=self._transcribe_worker,
            args=(wav_path, ctx_copy),
            name="vtg-comms-whisper",
            daemon=True,
        ).start()
        return {"ok": True, "transcribing": True}

    def toggle_ptt(self, *, world_context: dict[str, Any] | None = None) -> dict[str, Any]:
        with self._lock:
            active = self.mic_recording
        if active:
            return self.stop_ptt_and_transcribe(world_context=world_context)
        return self.start_ptt_recording()

    def _transcribe_worker(self, wav_path: Path, ctx: dict[str, Any]) -> None:
        transcript = ""
        try:
            if wav_path.is_file() and wav_path.stat().st_size >= 1600:
                wav_bytes = wav_path.read_bytes()
                res = _http_post_bytes(
                    f"{self.whisper_url}/api/listen",
                    wav_bytes,
                    content_type="audio/wav",
                    timeout=20.0,
                )
                if res:
                    transcript = _sanitize_comms_text(str(res.get("transcript") or ""))
        except Exception:
            transcript = ""
        finally:
            try:
                wav_path.unlink(missing_ok=True)
            except OSError:
                pass
            with self._lock:
                self.mic_transcribing = False

        if transcript:
            self.send_player_message(transcript, via="voice", world_context=ctx, async_reply=True)
        else:
            with self._lock:
                self.last_status = "NO CLEAR SPEECH DETECTED - TRY AGAIN (Y)"
            self._push_message(
                sender="Mic",
                callsign="ASR",
                channel=self.active_channel,
                text="Didn't catch clear speech - hold closer to mic and press Y again (or press ENTER to type).",
                accent_rgb=(0.98, 0.72, 0.34),
                via="system",
            )

    def snapshot(self, *, max_messages: int = 6) -> dict[str, Any]:
        now_m = time.monotonic()
        with self._lock:
            ch = self.active_channel
            meta = CHANNEL_META.get(ch, CHANNEL_META["all"])
            speaking_active = bool(self.speaking_companion and now_m < self.speaking_until)
            voice_level = (
                (0.45 + 0.55 * abs(math.sin(now_m * 11.5)))
                if (speaking_active or self.mic_recording)
                else 0.0
            )
            recent = [m.to_dict() for m in list(self.messages)[-max_messages:]]
            rec_sec = round(max(0.0, now_m - self.mic_started_at), 1) if self.mic_recording else 0.0
            return {
                "contract": VTG_COMMS_CONTRACT,
                "active_channel": ch,
                "channel_name": meta["name"],
                "channel_callsign": meta["callsign"],
                "channel_country_of_origin": meta.get("country_of_origin", "United States of America"),
                "channel_country_code": meta.get("country_code", "USA"),
                "channel_gender": meta.get("gender", "female"),
                "all_female_verified": all(m.get("gender") == "female" for m in CHANNEL_META.values()),
                "all_usa_verified": all(
                    m.get("country_of_origin") == "United States of America" and m.get("country_code") == "USA"
                    for m in CHANNEL_META.values()
                ),
                "channel_rgb": list(meta["accent_rgb"]),
                "voice_tts_enabled": self.voice_tts_enabled,
                "mic_recording": self.mic_recording,
                "mic_seconds": rec_sec,
                "mic_transcribing": self.mic_transcribing,
                "ai_thinking": self.ai_thinking,
                "speaking_companion": self.speaking_companion if speaking_active else "",
                "voice_level": round(voice_level, 3),
                "kokoro_online": self.kokoro_online,
                "whisper_online": self.whisper_online,
                "ollama_model": self.ollama_model,
                "status": self.last_status,
                "messages": recent,
                "total_messages": len(self.messages),
                "advisory_only": True,
                "clinical_action_authorized": False,
                "cure_claim": False,
                "wet_lab_validation_required": True,
                "sentience_claimed": False,
                "zoe_clone_claimed": False,
                "l5_agi_qualified": False,
                "tokens_used": 0,
            }

    def diagnostic_seal(self) -> dict[str, Any]:
        snap = self.snapshot(max_messages=4)
        blob = json.dumps(
            {
                "contract": snap["contract"],
                "channels": list(CHANNEL_ORDER),
                "sentience_claimed": False,
                "advisory_only": True,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        snap["sha384"] = hashlib.sha384(blob).hexdigest()
        return snap
