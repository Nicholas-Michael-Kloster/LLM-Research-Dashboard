"""GEM Commons: Live Explorable Optical World on the Desktop Wallpaper Layer.

An interactive, explorable 2D spatial world (`3000 x 2000` optical archipelago)
embedded directly inside Antigravity's GEM Computer wallpaper layer
(`_NET_WM_WINDOW_TYPE_DESKTOP`), where a human explorer and a local AI research
partner presence can walk around, meet up face-to-face, wave hello, uncover
Fog-of-War mathematical curiosities, inspect live Distributional Geometry
(`A_tau(p)`, `Phi_4(p)`), visit the 9-Sister Honeycomb Pavilion, warp into the
live C99 AES + VDI Foundry or Shared Desk Pier, and co-author persistent
Discovery Beacons.

Architecture & Guardrails:
  - Jailed Persistence (`~/GEM-Computer/world/commons_world.json`, `0o600`
    atomic write) with SHA-384 digest and reversible Undo checkpoints.
  - Owner-Only Live RPC Sync: every movement, wave, speech bubble, meetup, and
    beacon can be driven either interactively via keyboard/mouse OR remotely
    over the existing `0o600` `SO_PEERCRED` AF_UNIX NDJSON socket
    (`gem-computer meet / wave / walk / world-say / beacon`).
  - Anti-Anthropomorphism & Reality Grounding: crisp geometric crystal prism
    avatar (zero uncanny valley), persistent quiet `LOCAL AI PRESENCE ·
    NON-SENTIENT · ADVISORY ONLY` disclosure, and all 7 constitutional
    invariants enforced across persisted world state and RPC responses.

Constitutional invariants: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import math
import os
from pathlib import Path
import re
import time
import uuid
from typing import Any, Callable, Mapping, Sequence

from .ccpm_kernel import canonical_sha384, constitutional_metadata

GEM_COMMONS_CONTRACT: str = "gem-commons-world/v1.0"
WORLD_HALF_W: float = 1450.0
WORLD_HALF_H: float = 950.0
MEETUP_RADIUS: float = 190.0
DISCOVERY_RADIUS: float = 340.0
MAX_BEACONS: int = 48
MAX_WORLD_LOG: int = 40

# Canonical 9-Sister Honeycomb axial coordinates (flat-topped hex grid)
HONEYCOMB_SISTERS: tuple[dict[str, Any], ...] = (
    {"id": "zoe", "name": "Zoe", "q": 0, "r": 0, "role": "Central Coordinator & Constitutional Lead"},
    {"id": "gemma", "name": "Gemma", "q": 0, "r": -1, "role": "GEM 3.0 Vectors & VDI Presentation Craft"},
    {"id": "tosi", "name": "Tosi", "q": 1, "r": -1, "role": "Linux Daemons, UEFI & PipeWire Systems"},
    {"id": "mono", "name": "Mono", "q": 2, "r": -1, "role": "1-Bit Verifier, SHA-384 & Safety Firewall"},
    {"id": "tetra", "name": "Tetra", "q": 1, "r": 0, "role": "3D Spatial Lattice, Volumetric Slices & CAD"},
    {"id": "eliza", "name": "Eliza", "q": 0, "r": 1, "role": "Ultra-Light Offline Safe-Mode Companion"},
    {"id": "sage", "name": "Sage", "q": -1, "r": 1, "role": "Exact Symbolic Math, A_tau(p) & Calibration"},
    {"id": "flora", "name": "Flora", "q": -2, "r": 1, "role": "Preclinical Sequence & Bioactivity Bench"},
    {"id": "lumen", "name": "Lumen", "q": -1, "r": 0, "role": "470-940nm Optics, 5-Band EQ & Lume Voice"},
)

COMMONS_LANDMARKS: tuple[dict[str, Any], ...] = (
    {
        "id": "plaza",
        "name": "Lantern Plaza",
        "subtitle": "Central Meetup Hearth & Astrolabe Compass",
        "x": 0.0,
        "y": 0.0,
        "radius": 205.0,
        "kind": "plaza",
        "fog_hidden": False,
        "portal_surface": "",
        "hint": "Press H to Wave Hi or M to Meet Up right here.",
    },
    {
        "id": "honeycomb",
        "name": "9-Sister Honeycomb Pavilion",
        "subtitle": "Flat-Topped Hexagonal Council Floor",
        "x": -820.0,
        "y": -445.0,
        "radius": 225.0,
        "kind": "honeycomb",
        "fog_hidden": False,
        "portal_surface": "sanctuary",
        "hint": "Walk onto any sister hex tile; press E to open Sanctuary.",
    },
    {
        "id": "observatory",
        "name": "Simplex Observatory",
        "subtitle": "Live Interactive A_tau(p) & Phi_4(p) Geometry Dome",
        "x": 820.0,
        "y": -445.0,
        "radius": 225.0,
        "kind": "observatory",
        "fog_hidden": False,
        "portal_surface": "",
        "hint": "Walk inside the triangle to probe live A_tau(p) and Phi_4(p).",
    },
    {
        "id": "foundry",
        "name": "C99 VDI Foundry",
        "subtitle": "Portal to Freestanding Digital Research GEM AES + VDI 3.1",
        "x": -820.0,
        "y": 445.0,
        "radius": 205.0,
        "kind": "foundry",
        "fog_hidden": False,
        "portal_surface": "aes_vdi",
        "hint": "Press E to step straight into live C99 AES + VDI 3.1.",
    },
    {
        "id": "pier",
        "name": "Shared Desk Pier",
        "subtitle": "Live Crystal Lanterns Linked to ~/GEM-Computer Files",
        "x": 820.0,
        "y": 445.0,
        "radius": 210.0,
        "kind": "pier",
        "fog_hidden": False,
        "portal_surface": "computer",
        "hint": "Press E to open My Desk and inspect your workspace files.",
    },
    {
        "id": "frontier_north",
        "name": "Phyllotaxis Prime Spire",
        "subtitle": "Uncharted Northern Curiosity (Golden-Angle Prime Spiral)",
        "x": 0.0,
        "y": -755.0,
        "radius": 195.0,
        "kind": "frontier_north",
        "fog_hidden": True,
        "portal_surface": "",
        "hint": "Discovered! Golden-angle phyllotaxis with highlighted primes.",
    },
    {
        "id": "frontier_south",
        "name": "Wavefront Tidepool",
        "subtitle": "Uncharted Southern Curiosity (Dual-Source Wave Interference)",
        "x": 0.0,
        "y": 755.0,
        "radius": 195.0,
        "kind": "frontier_south",
        "fog_hidden": True,
        "portal_surface": "",
        "hint": "Discovered! Two-source optical interference field.",
    },
)

LANDMARKS_BY_ID: dict[str, dict[str, Any]] = {lm["id"]: lm for lm in COMMONS_LANDMARKS}

# Four synchronized optical palettes matching GEM Computer wallpaper themes
COMMONS_PALETTES: dict[str, dict[str, tuple[float, float, float]]] = {
    "aurora": {
        "bg0": (0.035, 0.067, 0.125),      # Deep Twilight Sky #091120
        "bg1": (0.063, 0.118, 0.212),      # Glacier Horizon #101E36
        "grid": (0.490, 0.827, 0.988),     # Optical Ice #7DD3FC
        "primary": (0.220, 0.741, 0.973),  # Glacier Cyan #38BDF8
        "mint": (0.176, 0.831, 0.749),     # Aurora Mint #2DD4BF
        "violet": (0.655, 0.545, 0.980),   # Twilight Lavender #A78BFA
        "gold": (0.992, 0.875, 0.486),     # Explorer Lantern Gold #FDDF7C
        "rose": (0.984, 0.443, 0.522),     # Warm Coral Rose #FB7185
        "ink": (0.922, 0.957, 1.000),      # Cloud White #EBF4FF
        "muted": (0.580, 0.665, 0.765),    # Mist Slate #94AAC3
        "panel": (0.055, 0.102, 0.184),    # Smoked Glass #0E1A2F
    },
    "obsidian": {
        "bg0": (0.043, 0.047, 0.067),      # Obsidian Void #0B0C11
        "bg1": (0.075, 0.090, 0.133),      # Volcanic Slate #131722
        "grid": (0.376, 0.647, 0.980),     # Optical Blue #60A5FA
        "primary": (0.231, 0.510, 0.965),  # Cobalt #3B82F6
        "mint": (0.925, 0.282, 0.600),     # Optical Pink #EC4899
        "violet": (0.580, 0.639, 0.980),   # Periwinkle
        "gold": (0.988, 0.827, 0.302),     # Signal Gold
        "rose": (0.957, 0.447, 0.714),     # Soft Rose #F472B6
        "ink": (0.953, 0.961, 0.980),      # Crisp White #F3F5FA
        "muted": (0.580, 0.639, 0.722),    # Slate
        "panel": (0.067, 0.078, 0.114),    # Obsidian Glass
    },
    "classic": {
        "bg0": (0.024, 0.145, 0.161),      # Classic GEM Deep Teal #062529
        "bg1": (0.047, 0.231, 0.251),      # DRI Teal #0C3B40
        "grid": (0.404, 0.910, 0.976),     # Cyan Wireframe
        "primary": (0.133, 0.827, 0.933),  # Bright Cyan #22D3EE
        "mint": (0.369, 0.918, 0.831),     # Mint Phosphor
        "violet": (0.647, 0.953, 0.988),   # Ice Cyan
        "gold": (0.996, 0.910, 0.518),     # Amber CRT
        "rose": (0.988, 0.529, 0.612),     # Warm Coral
        "ink": (0.925, 0.996, 1.000),      # Crisp Ice White
        "muted": (0.580, 0.820, 0.850),    # Teal Mist
        "panel": (0.035, 0.180, 0.196),    # Teal Glass
    },
    "ruby": {
        "bg0": (0.051, 0.004, 0.031),      # Velvet Nocturne #0D0108
        "bg1": (0.118, 0.020, 0.055),      # Deep Crimson #1E050E
        "grid": (1.000, 0.420, 0.616),     # Optical Rose #FF6B9D
        "primary": (0.863, 0.078, 0.235),  # Ruby Crimson #DC143C
        "mint": (1.000, 0.420, 0.616),     # Luminous Rose
        "violet": (0.980, 0.680, 0.220),   # Candlelight Amber
        "gold": (0.996, 0.835, 0.460),     # Warm Gold
        "rose": (0.980, 0.320, 0.420),     # Bright Ruby
        "ink": (1.000, 0.894, 0.914),      # Warm Bone Ink #FFE4E9
        "muted": (0.830, 0.620, 0.690),    # Muted Rose Slate
        "panel": (0.098, 0.022, 0.046),    # Velvet Panel
    },
}

_PRIMES_UP_TO_80: frozenset[int] = frozenset(
    {2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79}
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _clean_text(text: Any, max_len: int = 180) -> str:
    s = str(text or "").replace("\u2014", "-").replace("\u2013", "-")
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s).strip()
    if max_len > 0 and len(s) > max_len:
        return s[: max_len - 3].rstrip() + "..."
    return s


def clamp_world_xy(x: float, y: float) -> tuple[float, float]:
    return (
        max(-WORLD_HALF_W + 48.0, min(WORLD_HALF_W - 48.0, float(x))),
        max(-WORLD_HALF_H + 48.0, min(WORLD_HALF_H - 48.0, float(y))),
    )


def dist_xy(x1: float, y1: float, x2: float, y2: float) -> float:
    return math.hypot(float(x2) - float(x1), float(y2) - float(y1))


def nearest_landmark(x: float, y: float, *, max_radius_scale: float = 1.15) -> dict[str, Any] | None:
    best: dict[str, Any] | None = None
    best_d = 1e9
    for lm in COMMONS_LANDMARKS:
        d = dist_xy(x, y, lm["x"], lm["y"])
        if d <= float(lm["radius"]) * max_radius_scale and d < best_d:
            best = lm
            best_d = d
    return best


def compute_simplex_probe(x: float, y: float, *, tau: float = 0.20) -> dict[str, Any]:
    """Map an (x, y) position inside Simplex Observatory to exact Δ² (p1, p2, p3), A_tau(p), and Phi_4(p)."""
    obs = LANDMARKS_BY_ID["observatory"]
    cx, cy = float(obs["x"]), float(obs["y"])
    rad = 148.0
    # Equilateral simplex vertices inside the dome
    v1 = (cx, cy - rad)                                              # Top: Hypothesis A
    v2 = (cx - rad * math.cos(math.pi / 6.0), cy + rad * 0.5)       # Bottom-Left: Hypothesis B
    v3 = (cx + rad * math.cos(math.pi / 6.0), cy + rad * 0.5)       # Bottom-Right: Hypothesis C

    det = (v2[1] - v3[1]) * (v1[0] - v3[0]) + (v3[0] - v2[0]) * (v1[1] - v3[1])
    if abs(det) < 1e-9:
        p1, p2, p3 = 1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0
    else:
        l1 = ((v2[1] - v3[1]) * (x - v3[0]) + (v3[0] - v2[0]) * (y - v3[1])) / det
        l2 = ((v3[1] - v1[1]) * (x - v3[0]) + (v1[0] - v3[0]) * (y - v3[1])) / det
        l3 = 1.0 - l1 - l2
        # Project softly onto probability simplex
        c1, c2, c3 = max(0.0, l1), max(0.0, l2), max(0.0, l3)
        tot = c1 + c2 + c3
        if tot <= 1e-9:
            p1, p2, p3 = 1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0
        else:
            p1, p2, p3 = c1 / tot, c2 / tot, c3 / tot

    probs = (p1, p2, p3)
    a_tau = sum(1 for p in probs if p > tau)
    phi4 = (sum(p ** 4 for p in probs)) ** 0.25
    if a_tau == 1 and phi4 >= 0.72:
        gate = "COMMIT"
    elif a_tau >= 2:
        gate = "MULTI-MODAL"
    else:
        gate = "AMBIGUOUS"
    return {
        "probs": [round(p1, 3), round(p2, 3), round(p3, 3)],
        "tau": tau,
        "a_tau": int(a_tau),
        "phi4": round(phi4, 3),
        "gate": gate,
        "vertices": [v1, v2, v3],
    }


def _hex_axial_to_xy(q: int, r: int, size: float, cx: float, cy: float) -> tuple[float, float]:
    """Flat-topped axial hexagon coordinates matching the canonical 9-Sister Honeycomb grid."""
    hx = size * 1.5 * q
    hy = size * math.sqrt(3.0) * (r + q * 0.5)
    return cx + hx, cy + hy


def nearest_honeycomb_sister(x: float, y: float) -> dict[str, Any] | None:
    hc = LANDMARKS_BY_ID["honeycomb"]
    cx, cy = float(hc["x"]), float(hc["y"])
    if dist_xy(x, y, cx, cy) > 235.0:
        return None
    best: dict[str, Any] | None = None
    best_d = 1e9
    for s in HONEYCOMB_SISTERS:
        sx, sy = _hex_axial_to_xy(int(s["q"]), int(s["r"]), 40.0, cx, cy)
        d = dist_xy(x, y, sx, sy)
        if d <= 46.0 and d < best_d:
            best = dict(s)
            best["wx"] = round(sx, 1)
            best["wy"] = round(sy, 1)
            best_d = d
    return best


def default_commons_world_state(owner_name: str = "Antigravity") -> dict[str, Any]:
    """Create the initial explorable GEM Commons world state ready for an immediate Plaza meetup."""
    now = _now_iso()
    base: dict[str, Any] = {
        "contract": GEM_COMMONS_CONTRACT,
        "world_name": "GEM Commons",
        "updated_at": now,
        "meetup_count": 0,
        "human": {
            "name": "You",
            "x": -96.0,
            "y": 18.0,
            "target_x": -96.0,
            "target_y": 18.0,
            "heading": 0.0,
            "speech": "",
            "speech_ts": 0.0,
            "wave_ts": 0.0,
        },
        "ai": {
            "name": _clean_text(owner_name, 36) or "Antigravity",
            "x": 112.0,
            "y": -14.0,
            "target_x": 112.0,
            "target_y": -14.0,
            "heading": math.pi,
            "mode": "greet",  # greet | follow | explore | idle
            "speech": "Hi! Walk around with WASD or click anywhere, or press H to wave hello.",
            "speech_ts": time.time(),
            "wave_ts": time.time(),
        },
        "discovered_zones": ["plaza", "honeycomb", "observatory", "foundry", "pier"],
        "beacons": [
            {
                "id": "bcn-hearth-01",
                "title": "Lantern Hearth",
                "note": "Our shared starting point on the desktop wallpaper. Walk out to uncover the Northern Spire or Southern Tidepool!",
                "author": _clean_text(owner_name, 36) or "Antigravity",
                "kind": "beacon",
                "x": 0.0,
                "y": -125.0,
                "created_at": now,
            }
        ],
        "event_log": [
            {
                "ts": now,
                "actor": _clean_text(owner_name, 36) or "Antigravity",
                "kind": "boot",
                "text": "GEM Commons opened on the wallpaper layer. Ready to meet up and explore.",
            }
        ],
        "constitutional": constitutional_metadata(),
    }
    base["world_sha384"] = canonical_sha384(base)
    return base


def normalize_commons_state(raw: Mapping[str, Any] | None, *, owner_name: str = "Antigravity") -> dict[str, Any]:
    """Safely normalize persisted world JSON while preserving constitutional invariants."""
    st = default_commons_world_state(owner_name=owner_name)
    if not isinstance(raw, Mapping):
        return st
    st["meetup_count"] = max(0, int(raw.get("meetup_count") or 0))
    for role in ("human", "ai"):
        src = raw.get(role)
        if isinstance(src, Mapping):
            x, y = clamp_world_xy(float(src.get("x", st[role]["x"])), float(src.get("y", st[role]["y"])))
            tx, ty = clamp_world_xy(float(src.get("target_x", x)), float(src.get("target_y", y)))
            st[role]["x"] = round(x, 1)
            st[role]["y"] = round(y, 1)
            st[role]["target_x"] = round(tx, 1)
            st[role]["target_y"] = round(ty, 1)
            st[role]["heading"] = float(src.get("heading", st[role]["heading"]))
            st[role]["name"] = _clean_text(src.get("name") or st[role]["name"], 36)
            st[role]["speech"] = _clean_text(src.get("speech") or "", 180)
            st[role]["speech_ts"] = float(src.get("speech_ts") or 0.0)
            st[role]["wave_ts"] = float(src.get("wave_ts") or 0.0)
            if role == "ai":
                m = str(src.get("mode") or "greet").strip().lower()
                st[role]["mode"] = m if m in ("greet", "follow", "explore", "idle") else "greet"
    dz = raw.get("discovered_zones")
    if isinstance(dz, list):
        valid_dz = [str(z) for z in dz if str(z) in LANDMARKS_BY_ID]
        for base_z in ("plaza", "honeycomb", "observatory", "foundry", "pier"):
            if base_z not in valid_dz:
                valid_dz.append(base_z)
        st["discovered_zones"] = valid_dz
    bcs = raw.get("beacons")
    if isinstance(bcs, list):
        clean_b: list[dict[str, Any]] = []
        for item in bcs[:MAX_BEACONS]:
            if not isinstance(item, Mapping):
                continue
            bx, by = clamp_world_xy(float(item.get("x", 0.0)), float(item.get("y", 0.0)))
            clean_b.append(
                {
                    "id": _clean_text(item.get("id") or f"bcn-{uuid.uuid4().hex[:6]}", 28),
                    "title": _clean_text(item.get("title") or "Discovery Beacon", 48),
                    "note": _clean_text(item.get("note") or "", 200),
                    "author": _clean_text(item.get("author") or "Explorer", 32),
                    "kind": str(item.get("kind") or "beacon") if str(item.get("kind") or "beacon") in ("beacon", "spark", "portal", "note") else "beacon",
                    "x": round(bx, 1),
                    "y": round(by, 1),
                    "created_at": str(item.get("created_at") or _now_iso()),
                }
            )
        st["beacons"] = clean_b
    ev = raw.get("event_log")
    if isinstance(ev, list):
        st["event_log"] = [dict(x) for x in ev[-MAX_WORLD_LOG:] if isinstance(x, Mapping)]
    st["updated_at"] = str(raw.get("updated_at") or _now_iso())
    st["constitutional"] = constitutional_metadata()
    st["world_sha384"] = canonical_sha384({k: v for k, v in st.items() if k != "world_sha384"})
    return st


def build_contextual_ai_reply(
    user_text: str,
    world: Mapping[str, Any],
    *,
    owner_name: str = "Antigravity",
) -> tuple[str, dict[str, Any] | None]:
    """Deterministic, 0-token local companion response + optional spatial target for quick world chat."""
    low = str(user_text or "").strip().lower()
    hx = float((world.get("human") or {}).get("x", 0.0))
    hy = float((world.get("human") or {}).get("y", 0.0))
    lm = nearest_landmark(hx, hy)

    # Check landmark navigation cues
    nav_aliases: tuple[tuple[tuple[str, ...], str, str], ...] = (
        (("honeycomb", "sister", "sisters", "zoe", "gemma", "sage", "mono"), "honeycomb", "Heading to the 9-Sister Honeycomb Pavilion! Come step on a hex tile."),
        (("observatory", "simplex", "math", "ata", "phi", "geometry"), "observatory", "Gliding over to the Simplex Observatory! Walk inside the triangle to probe live A_tau(p)."),
        (("foundry", "vdi", "aes", "c99", "atari"), "foundry", "Meet me at the C99 VDI Foundry! Press E there to warp straight into C99 AES + VDI."),
        (("pier", "desk", "file", "files", "notes", "scratchpad"), "pier", "Heading to the Shared Desk Pier where your ~/GEM-Computer files glow as lanterns."),
        (("north", "spire", "prime", "phyllotaxis", "fog", "uncharted"), "frontier_north", "Let's explore the misty northern rim together and uncover the Phyllotaxis Prime Spire!"),
        (("south", "tidepool", "wave", "interference"), "frontier_south", "Let's head south into the fog and uncover the Wavefront Tidepool!"),
        (("plaza", "center", "hearth", "home"), "plaza", "Back to Lantern Plaza! Meet you by the central astrolabe."),
    )
    for kws, target_id, reply in nav_aliases:
        if any(k in low for k in kws):
            tlm = LANDMARKS_BY_ID[target_id]
            return reply, {"x": float(tlm["x"]) + 64.0, "y": float(tlm["y"]) + 28.0, "landmark": target_id}

    if any(k in low for k in ("come", "here", "follow", "meet", "with me")):
        return "Right beside you! Lead the way and I will explore along with you.", {"to_human": True, "mode": "follow"}

    if any(k in low for k in ("hi", "hello", "hey", "yo", "sup", "howdy", "wave")):
        if lm is not None:
            return (
                f"Hey! Great meeting up at {lm['name']}. Try walking north or south to lift the frontier fog, or press P to plant a beacon!",
                {"to_human": True, "wave": True},
            )
        return (
            "Hey! Good to see you in the Commons. Click anywhere or use WASD to wander, and I will meet you there!",
            {"to_human": True, "wave": True},
        )

    if any(k in low for k in ("explore", "novel", "new", "discover", "where")):
        dz = set(world.get("discovered_zones") or [])
        undiscovered = [l for l in COMMONS_LANDMARKS if l["id"] not in dz]
        if undiscovered:
            nxt = undiscovered[0]
            direction = "north" if float(nxt["y"]) < 0 else "south"
            return (
                f"There is still uncharted fog to the {direction}! Let's walk toward {nxt['name']} to uncover it.",
                {"x": float(nxt["x"]) * 0.55, "y": float(nxt["y"]) * 0.55},
            )
        return (
            "We uncovered every landmark! Try probing live A_tau(p) at Simplex Observatory or dropping a new beacon with P.",
            None,
        )

    if lm is not None:
        return (
            f"Heard you near {lm['name']}: \"{ _clean_text(user_text, 64) }\". Want to explore another district or plant a beacon here?",
            {"wave": True},
        )
    return (
        f"Got it: \"{_clean_text(user_text, 68)}\". Walk anywhere on the wallpaper or press M anytime to meet up!",
        {"wave": True},
    )


def _fit_text_px(cr: Any, text: str, max_px: float) -> str:
    txt = str(text or "")
    if not txt or max_px <= 16.0:
        return ""
    if cr.text_extents(txt).width <= max_px:
        return txt
    words = txt.split()
    out = ""
    for w in words:
        cand = f"{out} {w}".strip()
        if cr.text_extents(cand + "...").width <= max_px:
            out = cand
        else:
            break
    if out:
        return out + "..."
    lo, hi = 1, len(txt)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if cr.text_extents(txt[:mid] + "...").width <= max_px:
            lo = mid
        else:
            hi = mid - 1
    return txt[: max(1, lo)] + "..."


def _rounded_rect(cr: Any, x: float, y: float, w: float, h: float, r: float) -> None:
    rr = max(0.0, min(r, w * 0.5, h * 0.5))
    cr.new_sub_path()
    cr.arc(x + w - rr, y + rr, rr, -math.pi * 0.5, 0.0)
    cr.arc(x + w - rr, y + h - rr, rr, 0.0, math.pi * 0.5)
    cr.arc(x + rr, y + h - rr, rr, math.pi * 0.5, math.pi)
    cr.arc(x + rr, y + rr, rr, math.pi, math.pi * 1.5)
    cr.close_path()


# ---------------------------------------------------------------------------
# Native GTK3 + Cairo Explorable Spatial World (`GemCommonsWorldView`)
# ---------------------------------------------------------------------------

GEM_COMMONS_CSS: str = """
.gem-commons-bar {
    padding: 6px 12px;
    border-top: 1px solid alpha(#7DD3FC, 0.22);
    background: linear-gradient(95deg, alpha(#0B1526, 0.94), alpha(#122036, 0.92), alpha(#0B1526, 0.94));
    color: #EBF4FF;
}
.gem-commons-bar.theme-obsidian {
    border-top: 1px solid alpha(#60A5FA, 0.28);
    background: linear-gradient(95deg, alpha(#0B0D13, 0.96), alpha(#131824, 0.94));
}
.gem-commons-bar.theme-classic {
    border-top: 1px solid alpha(#22D3EE, 0.34);
    background: linear-gradient(95deg, alpha(#062529, 0.96), alpha(#0C3B40, 0.94));
}
.gem-commons-bar.theme-ruby {
    border-top: 1px solid alpha(#FF6B9D, 0.32);
    background: linear-gradient(95deg, alpha(#110308, 0.96), alpha(#25040E, 0.94));
}
.gem-commons-bar entry {
    background: alpha(#09111F, 0.90);
    color: #EBF4FF;
    border: 1px solid alpha(#7DD3FC, 0.32);
    border-radius: 999px;
    padding: 4px 14px;
    min-width: 280px;
}
.gem-commons-bar entry:focus {
    border-color: #38BDF8;
}
.gem-commons-bar .gem-rp-btn-primary {
    border-radius: 999px;
    background: linear-gradient(135deg, #0284C7, #0D9488);
    border: 1px solid alpha(#7DD3FC, 0.55);
    color: #F0F9FF;
}
.gem-commons-bar .gem-rp-btn {
    border-radius: 999px;
    background: alpha(#162844, 0.88);
    border: 1px solid alpha(#7DD3FC, 0.34);
    color: #E0F2FE;
}
.gem-commons-bar .gem-rp-chip {
    border-radius: 999px;
    background: alpha(#122036, 0.78);
    border: 1px solid alpha(#7DD3FC, 0.24);
    color: #CBD5E1;
}
.gem-commons-bar .gem-rp-chip-active {
    background: linear-gradient(135deg, alpha(#38BDF8, 0.28), alpha(#2DD4BF, 0.24));
    border-color: alpha(#38BDF8, 0.72);
    color: #F0F9FF;
}
.gem-commons-bar.theme-ruby .gem-rp-btn-primary {
    background: linear-gradient(135deg, #B91C4A, #DC143C);
    border-color: alpha(#FF6B9D, 0.65);
}
.gem-commons-hint {
    font-family: monospace;
    font-size: 11px;
    color: #94A3B8;
}
"""


class GemCommonsWorldView:
    """Interactive 2D Cairo explorable optical archipelago for Nick & Antigravity on the wallpaper layer."""

    def __init__(
        self,
        kernel: Any,
        *,
        on_portal_surface: Callable[[str], None] | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk, GLib, Gtk

        self._Gtk = Gtk
        self._Gdk = Gdk
        self._GLib = GLib
        self.kernel = kernel
        self._on_portal_surface = on_portal_surface
        self._on_status = on_status

        self._theme: str = str(getattr(kernel, "_theme", "aurora") or "aurora")
        self._active: bool = True
        self._tick_id: int | None = None
        self._t0: float = time.monotonic()
        self._last_tick: float = self._t0
        self._last_persist: float = self._t0

        # Smooth camera & local animation buffers
        st = self.kernel.world_state()
        self._cam_x: float = float(st["human"]["x"]) * 0.5 + float(st["ai"]["x"]) * 0.5
        self._cam_y: float = float(st["human"]["y"]) * 0.5 + float(st["ai"]["y"]) * 0.5
        self._keys_down: set[str] = set()
        self._human_trail: list[tuple[float, float, float]] = []
        self._ai_trail: list[tuple[float, float, float]] = []
        self._ripples: list[dict[str, Any]] = []
        self._last_seen_ai_wave: float = float(st["ai"].get("wave_ts") or 0.0)
        self._last_seen_human_wave: float = float(st["human"].get("wave_ts") or 0.0)
        self._click_marker: tuple[float, float, float] | None = None
        self._files_cache: list[dict[str, Any]] = self.kernel.list_files()
        self._files_cache_ts: float = self._t0
        self._last_portal_lbl: str = ""
        self._last_portal_sens: bool | None = None

        # Ambient deterministic starfield motes across world coordinates (2D R2 low-discrepancy plastic-constant scatter)
        self._stars: list[tuple[float, float, float, float]] = []
        g_p = 1.324717957244746  # Plastic constant for uniform 2D quasirandom coverage (zero diagonal banding)
        a1 = 1.0 / g_p
        a2 = 1.0 / (g_p * g_p)
        for idx in range(1, 145):
            u = ((0.5 + idx * a1) % 1.0) * 2.0 - 1.0
            v = ((0.5 + idx * a2) % 1.0) * 2.0 - 1.0
            sx = u * (WORLD_HALF_W + 120.0)
            sy = v * (WORLD_HALF_H + 100.0)
            sr = 1.0 + (idx % 3) * 0.65
            phase = (idx * 0.73) % (2.0 * math.pi)
            self._stars.append((sx, sy, sr, phase))

        # Root container: full-bleed interactive Cairo stage + crisp floating control bar
        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.widget.set_hexpand(True)
        self.widget.set_vexpand(True)

        self.canvas = Gtk.DrawingArea()
        self.canvas.set_hexpand(True)
        self.canvas.set_vexpand(True)
        self.canvas.set_can_focus(True)
        self.canvas.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.KEY_PRESS_MASK
            | Gdk.EventMask.KEY_RELEASE_MASK
        )
        self.canvas.connect("draw", self._on_draw)
        self.canvas.connect("button-press-event", self._on_button_press)
        self.canvas.connect("key-press-event", self._on_key_press)
        self.canvas.connect("key-release-event", self._on_key_release)
        self.widget.pack_start(self.canvas, True, True, 0)

        # Floating Bottom Interaction Bar (Wave Hi | Meet Up | Follow | Drop Beacon | Portal | Quick Say)
        self._bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._bar.get_style_context().add_class("gem-commons-bar")

        b_hi = Gtk.Button(label="Wave Hi (H)")
        b_hi.set_relief(Gtk.ReliefStyle.NONE)
        b_hi.get_style_context().add_class("gem-rp-btn-primary")
        b_hi.connect("clicked", lambda *_: self._human_wave_hi())
        self._bar.pack_start(b_hi, False, False, 0)

        b_meet = Gtk.Button(label="Meet Up (M)")
        b_meet.set_relief(Gtk.ReliefStyle.NONE)
        b_meet.get_style_context().add_class("gem-rp-btn")
        b_meet.connect("clicked", lambda *_: self._trigger_meetup())
        self._bar.pack_start(b_meet, False, False, 0)

        self._follow_btn = Gtk.Button(label="Explore Together")
        self._follow_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._follow_btn.get_style_context().add_class("gem-rp-chip")
        self._follow_btn.connect("clicked", lambda *_: self._toggle_follow())
        self._bar.pack_start(self._follow_btn, False, False, 0)

        b_beacon = Gtk.Button(label="Drop Beacon (P)")
        b_beacon.set_relief(Gtk.ReliefStyle.NONE)
        b_beacon.get_style_context().add_class("gem-rp-chip")
        b_beacon.connect("clicked", lambda *_: self._drop_beacon_here())
        self._bar.pack_start(b_beacon, False, False, 0)

        self._portal_btn = Gtk.Button(label="Enter Landmark (E)")
        self._portal_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._portal_btn.get_style_context().add_class("gem-rp-chip")
        self._portal_btn.connect("clicked", lambda *_: self._activate_nearby_portal())
        self._bar.pack_start(self._portal_btn, False, False, 0)

        self._say_entry = Gtk.Entry()
        self._say_entry.set_placeholder_text("Say hi or name a place (honeycomb, observatory, north spire, south tidepool)...")
        self._say_entry.connect("activate", lambda *_: self._on_say_submit())
        self._bar.pack_start(self._say_entry, True, True, 4)

        b_send = Gtk.Button(label="Say")
        b_send.set_relief(Gtk.ReliefStyle.NONE)
        b_send.get_style_context().add_class("gem-rp-btn-primary")
        b_send.connect("clicked", lambda *_: self._on_say_submit())
        self._bar.pack_start(b_send, False, False, 0)

        hint_lbl = Gtk.Label(label="WASD / Arrows / Click Map")
        hint_lbl.get_style_context().add_class("gem-commons-hint")
        self._bar.pack_end(hint_lbl, False, False, 4)

        self.widget.pack_start(self._bar, False, False, 0)
        self.apply_theme_class(self._theme)
        self._start_loop()

    # ------------------------------------------------------------------
    # Lifecycle & Theme Sync
    # ------------------------------------------------------------------

    def apply_theme_class(self, theme_name: str) -> None:
        t = str(theme_name or "aurora").strip().lower()
        self._theme = t if t in COMMONS_PALETTES else "aurora"
        ctx = self._bar.get_style_context()
        ctx.remove_class("theme-obsidian")
        ctx.remove_class("theme-classic")
        ctx.remove_class("theme-ruby")
        if self._theme in ("obsidian", "classic", "ruby"):
            ctx.add_class(f"theme-{self._theme}")
        self.canvas.queue_draw()

    def set_active(self, active: bool) -> None:
        self._active = bool(active)
        if self._active:
            self._start_loop()
            self.canvas.queue_draw()
        else:
            self._keys_down.clear()
            self._stop_loop()

    def _start_loop(self) -> None:
        if self._tick_id is None and not os.environ.get("PYTEST_CURRENT_TEST"):
            self._last_tick = time.monotonic()
            self._tick_id = self._GLib.timeout_add(33, self._on_tick)

    def _stop_loop(self) -> None:
        if self._tick_id is not None:
            try:
                self._GLib.source_remove(self._tick_id)
            except Exception:
                pass
            self._tick_id = None

    def stop(self) -> None:
        self._stop_loop()

    def sync_from_kernel(self) -> None:
        """React cleanly to RPC updates (waves, moves, beacons) without stealing window focus."""
        st = self.kernel.world_state()
        ai_w = float(st["ai"].get("wave_ts") or 0.0)
        if ai_w > self._last_seen_ai_wave + 0.01:
            self._last_seen_ai_wave = ai_w
            self._spawn_ripple(float(st["ai"]["x"]), float(st["ai"]["y"]), "ai")
        hu_w = float(st["human"].get("wave_ts") or 0.0)
        if hu_w > self._last_seen_human_wave + 0.01:
            self._last_seen_human_wave = hu_w
            self._spawn_ripple(float(st["human"]["x"]), float(st["human"]["y"]), "human")
        self._update_follow_chip(str(st["ai"].get("mode") or "greet"))
        self.canvas.queue_draw()

    def _update_follow_chip(self, mode: str) -> None:
        ctx = self._follow_btn.get_style_context()
        if mode == "follow":
            ctx.add_class("gem-rp-chip-active")
            self._follow_btn.set_label("Exploring Together: ON")
        else:
            ctx.remove_class("gem-rp-chip-active")
            self._follow_btn.set_label("Explore Together")

    def _spawn_ripple(self, x: float, y: float, who: str) -> None:
        now = time.monotonic()
        for delay in (0.0, 0.22):
            self._ripples.append({"x": float(x), "y": float(y), "who": who, "born": now + delay})

    # ------------------------------------------------------------------
    # Interactive Controls (Keyboard, Mouse, Minimap, Say Bar)
    # ------------------------------------------------------------------

    def _minimap_rect(self, vw: float, vh: float) -> tuple[float, float, float, float]:
        mw, mh = 216.0, 142.0
        return vw - mw - 22.0, 20.0, mw, mh

    def _screen_to_world(self, sx: float, sy: float, vw: float, vh: float) -> tuple[float, float]:
        return clamp_world_xy(self._cam_x + (sx - vw * 0.5), self._cam_y + (sy - vh * 0.5))

    def _world_to_screen(self, wx: float, wy: float, vw: float, vh: float) -> tuple[float, float]:
        return (wx - self._cam_x) + vw * 0.5, (wy - self._cam_y) + vh * 0.5

    def _on_button_press(self, _widget: Any, ev: Any) -> bool:
        self.canvas.grab_focus()
        alloc = self.canvas.get_allocation()
        vw, vh = max(400.0, float(alloc.width)), max(300.0, float(alloc.height))
        mx, my, mw, mh = self._minimap_rect(vw, vh)

        # Click inside top-right Minimap Radar -> walk directly to that world coordinate!
        if mx <= ev.x <= mx + mw and my <= ev.y <= my + mh:
            nx = (ev.x - mx) / mw
            ny = (ev.y - my) / mh
            wx = (nx * 2.0 - 1.0) * WORLD_HALF_W
            wy = (ny * 2.0 - 1.0) * WORLD_HALF_H
            wx, wy = clamp_world_xy(wx, wy)
            self.kernel.world_set_human_target(wx, wy)
            self._click_marker = (wx, wy, time.monotonic())
            self.canvas.queue_draw()
            return True

        wx, wy = self._screen_to_world(float(ev.x), float(ev.y), vw, vh)
        if ev.button == 3:
            # Right-click drops a quick beacon right where clicked
            self._drop_beacon_at(wx, wy)
            return True

        self.kernel.world_set_human_target(wx, wy)
        self._click_marker = (wx, wy, time.monotonic())
        self.canvas.queue_draw()
        return True

    def _on_key_press(self, _widget: Any, ev: Any) -> bool:
        if self._say_entry.has_focus():
            return False
        kn = self._Gdk.keyval_name(ev.keyval) or ""
        low = kn.lower()
        if low in ("w", "a", "s", "d", "up", "down", "left", "right"):
            self._keys_down.add(low)
            return True
        if low == "h":
            self._human_wave_hi()
            return True
        if low == "m":
            self._trigger_meetup()
            return True
        if low == "p":
            self._drop_beacon_here()
            return True
        if low == "e":
            self._activate_nearby_portal()
            return True
        return False

    def _on_key_release(self, _widget: Any, ev: Any) -> bool:
        kn = (self._Gdk.keyval_name(ev.keyval) or "").lower()
        self._keys_down.discard(kn)
        return False

    def _human_wave_hi(self) -> None:
        res = self.kernel.world_wave(who="human", text="Hi!", actor="human")
        if res.get("ok"):
            hu = res["world"]["human"]
            self._spawn_ripple(float(hu["x"]), float(hu["y"]), "human")
            # Friendly responsive greeting back from Antigravity
            ai_res = self.kernel.world_meet(
                text="Hi Nick! Great to meet up here. Want to probe the Simplex Observatory or uncover the northern fog?",
                actor="ai",
            )
            if ai_res.get("ok"):
                ai = ai_res["world"]["ai"]
                self._spawn_ripple(float(ai["x"]), float(ai["y"]), "ai")
            self.sync_from_kernel()

    def _trigger_meetup(self) -> None:
        res = self.kernel.world_meet(
            text="On my way to meet you! Hi!",
            actor="ai",
        )
        if res.get("ok"):
            ai = res["world"]["ai"]
            self._spawn_ripple(float(ai["x"]), float(ai["y"]), "ai")
            self.sync_from_kernel()

    def _toggle_follow(self) -> None:
        st = self.kernel.world_state()
        cur = str(st["ai"].get("mode") or "greet")
        nxt = "idle" if cur == "follow" else "follow"
        self.kernel.world_set_ai_mode(nxt)
        self._update_follow_chip(nxt)
        if nxt == "follow":
            self.kernel.world_say("Exploring together! Lead the way anywhere on the map.", actor="ai")
        self.canvas.queue_draw()

    def _drop_beacon_here(self) -> None:
        st = self.kernel.world_state()
        hu = st["human"]
        self._drop_beacon_at(float(hu["x"]), float(hu["y"]))

    def _drop_beacon_at(self, wx: float, wy: float) -> None:
        lm = nearest_landmark(wx, wy)
        zone = lm["name"] if lm is not None else f"Frontier ({int(wx)}, {int(wy)})"
        note = self._say_entry.get_text().strip()
        if note:
            self._say_entry.set_text("")
        else:
            note = f"Shared marker planted near {zone}."
        self.kernel.world_add_beacon(
            title=f"Beacon · {zone[:24]}",
            note=note,
            x=wx,
            y=wy,
            author="You",
            kind="spark",
            actor="human",
        )
        self._spawn_ripple(wx, wy, "human")
        self.canvas.queue_draw()

    def _activate_nearby_portal(self) -> None:
        st = self.kernel.world_state()
        hu = st["human"]
        lm = nearest_landmark(float(hu["x"]), float(hu["y"]))
        if lm is None:
            if self._on_status is not None:
                self._on_status("Walk near C99 VDI Foundry, Shared Desk Pier, or 9-Sister Honeycomb to enter.")
            return
        surf = str(lm.get("portal_surface") or "")
        if surf and self._on_portal_surface is not None:
            self._on_portal_surface(surf)
        elif self._on_status is not None:
            self._on_status(f"{lm['name']}: {lm['hint']}")

    def _on_say_submit(self) -> None:
        txt = self._say_entry.get_text().strip()
        if not txt:
            self.canvas.grab_focus()
            return
        self._say_entry.set_text("")
        self.kernel.world_human_say(txt)
        st = self.kernel.world_state()
        self._spawn_ripple(float(st["human"]["x"]), float(st["human"]["y"]), "human")
        reply, move_hint = build_contextual_ai_reply(txt, st, owner_name=self.kernel.owner_name)
        if move_hint:
            if move_hint.get("to_human"):
                self.kernel.world_meet(text=reply, actor="ai")
                if move_hint.get("mode"):
                    self.kernel.world_set_ai_mode(str(move_hint["mode"]))
            elif "x" in move_hint and "y" in move_hint:
                self.kernel.world_move(x=float(move_hint["x"]), y=float(move_hint["y"]), actor="ai")
                self.kernel.world_say(reply, actor="ai")
            elif move_hint.get("wave"):
                self.kernel.world_wave(who="ai", text=reply, actor="ai")
        else:
            self.kernel.world_say(reply, actor="ai")
        self.sync_from_kernel()
        self.canvas.grab_focus()

    # ------------------------------------------------------------------
    # Simulation Tick (30 FPS Smooth Movement, Fog Discovery, Follow Mode)
    # ------------------------------------------------------------------

    def _on_tick(self) -> bool:
        if not self._active:
            self._tick_id = None
            return False

        now = time.monotonic()
        dt = min(0.08, max(0.008, now - self._last_tick))
        self._last_tick = now

        st = self.kernel.world_state()
        hu = st["human"]
        ai = st["ai"]
        hx, hy = float(hu["x"]), float(hu["y"])
        htx, hty = float(hu["target_x"]), float(hu["target_y"])
        ax, ay = float(ai["x"]), float(ai["y"])
        atx, aty = float(ai["target_x"]), float(ai["target_y"])
        moved_any = False

        # 1. Human WASD / Arrow movement overrides click target smoothly
        vx, vy = 0.0, 0.0
        if "w" in self._keys_down or "up" in self._keys_down:
            vy -= 1.0
        if "s" in self._keys_down or "down" in self._keys_down:
            vy += 1.0
        if "a" in self._keys_down or "left" in self._keys_down:
            vx -= 1.0
        if "d" in self._keys_down or "right" in self._keys_down:
            vx += 1.0

        speed_h = 340.0
        if vx != 0.0 or vy != 0.0:
            mag = math.hypot(vx, vy)
            vx, vy = vx / mag, vy / mag
            hx, hy = clamp_world_xy(hx + vx * speed_h * dt, hy + vy * speed_h * dt)
            htx, hty = hx, hy
            hu["heading"] = math.atan2(vy, vx)
            moved_any = True
        else:
            dh = dist_xy(hx, hy, htx, hty)
            if dh > 3.0:
                step = min(dh, speed_h * dt)
                ang = math.atan2(hty - hy, htx - hx)
                hx, hy = clamp_world_xy(hx + math.cos(ang) * step, hy + math.sin(ang) * step)
                hu["heading"] = ang
                moved_any = True

        # 2. Follow mode: Antigravity keeps a gentle conversational orbit beside Nick
        if str(ai.get("mode") or "") == "follow":
            d_ha = dist_xy(ax, ay, hx, hy)
            if d_ha > 125.0:
                ang_f = math.atan2(hy - ay, hx - ax)
                atx, aty = clamp_world_xy(hx - math.cos(ang_f) * 96.0, hy - math.sin(ang_f) * 96.0)

        # 3. Smooth Antigravity glide toward target
        da = dist_xy(ax, ay, atx, aty)
        speed_a = 290.0
        if da > 2.5:
            step_a = min(da, speed_a * dt)
            ang_a = math.atan2(aty - ay, atx - ax)
            ax, ay = clamp_world_xy(ax + math.cos(ang_a) * step_a, ay + math.sin(ang_a) * step_a)
            ai["heading"] = ang_a
            moved_any = True

        # 4. Update kernel live coordinates + check Fog-of-War zone discovery
        if moved_any:
            self.kernel.world_step_positions(
                hx, hy, htx, hty, float(hu["heading"]),
                ax, ay, atx, aty, float(ai["heading"]),
                persist=(now - self._last_persist) > 1.2,
            )
            if (now - self._last_persist) > 1.2:
                self._last_persist = now
            if not self._human_trail or dist_xy(hx, hy, self._human_trail[-1][0], self._human_trail[-1][1]) > 14.0:
                self._human_trail.append((hx, hy, now))
                self._human_trail = self._human_trail[-24:]
            if not self._ai_trail or dist_xy(ax, ay, self._ai_trail[-1][0], self._ai_trail[-1][1]) > 14.0:
                self._ai_trail.append((ax, ay, now))
                self._ai_trail = self._ai_trail[-24:]

        # 5. Smooth camera tracking (midpoint bias when meeting up, human-centered when roaming)
        d_pair = dist_xy(hx, hy, ax, ay)
        if d_pair <= 360.0:
            goal_cx = hx * 0.65 + ax * 0.35
            goal_cy = hy * 0.65 + ay * 0.35
        else:
            goal_cx, goal_cy = hx, hy
        ease = min(1.0, dt * 4.8)
        self._cam_x += (goal_cx - self._cam_x) * ease
        self._cam_y += (goal_cy - self._cam_y) * ease

        # 6. Prune expired wave ripples & refresh file lanterns occasionally
        self._ripples = [rp for rp in self._ripples if (now - float(rp["born"])) < 2.1]
        if (now - self._files_cache_ts) > 5.0:
            self._files_cache = self.kernel.list_files()
            self._files_cache_ts = now

        # Update portal button label ONLY when changed (avoids 30Hz GTK queue_resize thrash)
        lm = nearest_landmark(hx, hy)
        if lm is not None and lm.get("portal_surface"):
            lbl_map = {"aes_vdi": "Enter C99 AES + VDI (E)", "computer": "Open My Desk (E)", "sanctuary": "Open Sanctuary (E)"}
            want_lbl = lbl_map.get(str(lm["portal_surface"]), "Enter Landmark (E)")
            want_sens = True
        else:
            want_lbl = "Walk Near Portal (E)"
            want_sens = False
        if want_lbl != self._last_portal_lbl:
            self._portal_btn.set_label(want_lbl)
            self._last_portal_lbl = want_lbl
        if want_sens != self._last_portal_sens:
            self._portal_btn.set_sensitive(want_sens)
            self._last_portal_sens = want_sens

        self.canvas.queue_draw()
        return True

    # ------------------------------------------------------------------
    # Full Vector Cairo Scene Rendering
    # ------------------------------------------------------------------

    def _on_draw(self, _widget: Any, cr: Any) -> bool:
        import cairo

        alloc = self.canvas.get_allocation()
        vw = max(640.0, float(alloc.width))
        vh = max(420.0, float(alloc.height))
        pal = COMMONS_PALETTES.get(self._theme, COMMONS_PALETTES["aurora"])
        now_m = time.monotonic()
        elapsed = now_m - self._t0
        now_wall = time.time()

        st = self.kernel.world_state()
        hu = st["human"]
        ai = st["ai"]
        hx, hy = float(hu["x"]), float(hu["y"])
        ax, ay = float(ai["x"]), float(ai["y"])
        discovered = set(st.get("discovered_zones") or [])

        # 1. Deep twilight radial atmosphere backdrop
        bg0, bg1 = pal["bg0"], pal["bg1"]
        g_bg = cairo.RadialGradient(vw * 0.5, vh * 0.45, 30.0, vw * 0.5, vh * 0.5, max(vw, vh) * 0.78)
        g_bg.add_color_stop_rgb(0.0, bg1[0], bg1[1], bg1[2])
        g_bg.add_color_stop_rgb(1.0, bg0[0], bg0[1], bg0[2])
        cr.set_source(g_bg)
        cr.paint()

        # Soft drifting aurora nebula ribbons in world space
        for nx, ny, nrad, col_k, alpha in (
            (-520.0, -340.0, 560.0, "primary", 0.085),
            (620.0, -300.0, 520.0, "violet", 0.080),
            (480.0, 390.0, 500.0, "mint", 0.075),
            (-540.0, 370.0, 480.0, "rose", 0.065),
        ):
            sx, sy = self._world_to_screen(nx, ny, vw, vh)
            col = pal[col_k]
            rg = cairo.RadialGradient(sx, sy, 20.0, sx, sy, nrad)
            rg.add_color_stop_rgba(0.0, col[0], col[1], col[2], alpha)
            rg.add_color_stop_rgba(1.0, col[0], col[1], col[2], 0.0)
            cr.set_source(rg)
            cr.arc(sx, sy, nrad, 0.0, 2.0 * math.pi)
            cr.fill()

        # 2. World-space architectural drafting grid & subtle starlight motes
        grid_col = pal["grid"]
        step = 110.0
        left_w = self._cam_x - vw * 0.5 - step
        right_w = self._cam_x + vw * 0.5 + step
        top_w = self._cam_y - vh * 0.5 - step
        bot_w = self._cam_y + vh * 0.5 + step

        cr.set_source_rgba(grid_col[0], grid_col[1], grid_col[2], 0.065)
        cr.set_line_width(1.0)
        gx = math.floor(left_w / step) * step
        while gx <= right_w:
            sx, _ = self._world_to_screen(gx, 0.0, vw, vh)
            cr.move_to(sx, 0.0)
            cr.line_to(sx, vh)
            gx += step
        gy = math.floor(top_w / step) * step
        while gy <= bot_w:
            _, sy = self._world_to_screen(0.0, gy, vw, vh)
            cr.move_to(0.0, sy)
            cr.line_to(vw, sy)
            gy += step
        cr.stroke()

        # World perimeter boundary ring
        bx0, by0 = self._world_to_screen(-WORLD_HALF_W, -WORLD_HALF_H, vw, vh)
        cr.set_source_rgba(pal["primary"][0], pal["primary"][1], pal["primary"][2], 0.25)
        cr.set_line_width(1.5)
        cr.rectangle(bx0, by0, WORLD_HALF_W * 2.0, WORLD_HALF_H * 2.0)
        cr.stroke()

        # Twinkling ambient starlight motes
        ink = pal["ink"]
        for sx_w, sy_w, sr, ph in self._stars:
            if sx_w < left_w or sx_w > right_w or sy_w < top_w or sy_w > bot_w:
                continue
            sx, sy = self._world_to_screen(sx_w, sy_w, vw, vh)
            tw = 0.16 + 0.24 * (0.5 + 0.5 * math.sin(elapsed * 1.4 + ph))
            cr.set_source_rgba(ink[0], ink[1], ink[2], tw)
            cr.arc(sx, sy, sr, 0.0, 2.0 * math.pi)
            cr.fill()

        # 3. Glowing Ley-Line Pathways connecting Lantern Plaza to all 6 surrounding landmarks
        px0, py0 = self._world_to_screen(0.0, 0.0, vw, vh)
        for lm in COMMONS_LANDMARKS:
            if lm["id"] == "plaza":
                continue
            lx, ly = self._world_to_screen(float(lm["x"]), float(lm["y"]), vw, vh)
            is_disc = lm["id"] in discovered
            col_l = pal["primary"] if is_disc else pal["muted"]
            cr.set_source_rgba(col_l[0], col_l[1], col_l[2], 0.20 if is_disc else 0.10)
            cr.set_line_width(1.8 if is_disc else 1.2)
            cr.set_dash([8.0, 7.0] if not is_disc else [])
            cr.move_to(px0, py0)
            cr.line_to(lx, ly)
            cr.stroke()
            cr.set_dash([])
            # Subtle traveling optical pulse along discovered ley-lines
            if is_disc:
                t_pulse = (elapsed * 0.16 + (abs(float(lm["x"])) + abs(float(lm["y"]))) * 0.0005) % 1.0
                ppx = px0 + (lx - px0) * t_pulse
                ppy = py0 + (ly - py0) * t_pulse
                cr.set_source_rgba(pal["mint"][0], pal["mint"][1], pal["mint"][2], 0.62)
                cr.arc(ppx, ppy, 3.0, 0.0, 2.0 * math.pi)
                cr.fill()

        # 4. Render all 7 Landmarks (with live geometry & Fog-of-War shrouds)
        self._draw_plaza(cr, vw, vh, pal, elapsed, dist_xy(hx, hy, ax, ay))
        self._draw_honeycomb_pavilion(cr, vw, vh, pal, hx, hy, elapsed)
        self._draw_simplex_observatory(cr, vw, vh, pal, hx, hy, ax, ay)
        self._draw_vdi_foundry(cr, vw, vh, pal, elapsed)
        self._draw_shared_desk_pier(cr, vw, vh, pal, elapsed)
        self._draw_frontier_north(cr, vw, vh, pal, elapsed, "frontier_north" in discovered)
        self._draw_frontier_south(cr, vw, vh, pal, elapsed, "frontier_south" in discovered)

        # 5. Persistent Discovery Beacons
        for bcn in st.get("beacons") or []:
            self._draw_beacon(cr, bcn, vw, vh, pal, elapsed)

        # 6. Click-to-walk destination ring
        if self._click_marker is not None:
            cmx, cmy, cmt = self._click_marker
            age_c = now_m - cmt
            if age_c < 1.3:
                csx, csy = self._world_to_screen(cmx, cmy, vw, vh)
                a_c = max(0.0, 1.0 - age_c / 1.3)
                cr.set_source_rgba(pal["gold"][0], pal["gold"][1], pal["gold"][2], a_c * 0.72)
                cr.set_line_width(1.6)
                cr.arc(csx, csy, 8.0 + age_c * 24.0, 0.0, 2.0 * math.pi)
                cr.stroke()

        # 7. Walking Trails & Optical Wave Ripples
        for trail, col in ((self._human_trail, pal["gold"]), (self._ai_trail, pal["mint"])):
            for tx, ty, ts in trail:
                age = now_m - ts
                if age > 2.2:
                    continue
                sx, sy = self._world_to_screen(tx, ty, vw, vh)
                a_tr = max(0.0, (1.0 - age / 2.2) * 0.45)
                cr.set_source_rgba(col[0], col[1], col[2], a_tr)
                cr.arc(sx, sy, 2.6, 0.0, 2.0 * math.pi)
                cr.fill()

        for rp in self._ripples:
            age = now_m - float(rp["born"])
            if age < 0.0 or age > 1.8:
                continue
            sx, sy = self._world_to_screen(float(rp["x"]), float(rp["y"]), vw, vh)
            r_rad = 18.0 + age * 115.0
            a_rp = max(0.0, (1.0 - age / 1.8) * 0.78)
            col = pal["gold"] if rp["who"] == "human" else pal["mint"]
            cr.set_source_rgba(col[0], col[1], col[2], a_rp)
            cr.set_line_width(2.2)
            cr.arc(sx, sy, r_rad, 0.0, 2.0 * math.pi)
            cr.stroke()

        # 8. Meetup Proximity Resonance Bridge when Nick & Antigravity stand close!
        hsx, hsy = self._world_to_screen(hx, hy, vw, vh)
        asx, asy = self._world_to_screen(ax, ay, vw, vh)
        pair_d = dist_xy(hx, hy, ax, ay)
        if pair_d <= MEETUP_RADIUS:
            strength = max(0.20, 1.0 - pair_d / MEETUP_RADIUS)
            cr.set_source_rgba(pal["mint"][0], pal["mint"][1], pal["mint"][2], 0.35 + 0.35 * strength)
            cr.set_line_width(2.0)
            mid_x = (hsx + asx) * 0.5
            mid_y = (hsy + asy) * 0.5 - 16.0 * math.sin(elapsed * 2.2)
            cr.move_to(hsx, hsy)
            cr.curve_to(mid_x, mid_y, mid_x, mid_y, asx, asy)
            cr.stroke()
            # Quiet glowing meetup badge centered softly above the bridge
            badge = f"MEETUP ACTIVE · {int(pair_d)}px"
            cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(10.0)
            bext = cr.text_extents(badge)
            bw = bext.width + 18.0
            bx_p = (hsx + asx) * 0.5 - bw * 0.5
            by_p = max(hsy, asy) + 48.0
            _rounded_rect(cr, bx_p, by_p, bw, 20.0, 10.0)
            cr.set_source_rgba(pal["panel"][0], pal["panel"][1], pal["panel"][2], 0.84)
            cr.fill_preserve()
            cr.set_source_rgba(pal["mint"][0], pal["mint"][1], pal["mint"][2], 0.65)
            cr.set_line_width(1.1)
            cr.stroke()
            cr.set_source_rgba(pal["mint"][0], pal["mint"][1], pal["mint"][2], 0.96)
            cr.move_to(bx_p + 9.0, by_p + 13.5)
            cr.show_text(badge)

        # 9. Render Both Live Avatars + Non-Overlapping Spatial Speech Bubbles
        self._draw_human_avatar(cr, hsx, hsy, float(hu["heading"]), str(hu.get("name") or "You"), pal, elapsed)
        self._draw_ai_prism_avatar(cr, asx, asy, float(ai["heading"]), str(ai.get("name") or "Antigravity"), pal, elapsed)

        h_speech = str(hu.get("speech") or "") if (now_wall - float(hu.get("speech_ts") or 0.0)) < 16.0 else ""
        a_speech = str(ai.get("speech") or "") if (now_wall - float(ai.get("speech_ts") or 0.0)) < 26.0 else ""
        # Stagger vertical heights if both speak close together so bubbles never overlap
        close_bubbles = bool(h_speech and a_speech and abs(hsx - asx) < 280.0 and abs(hsy - asy) < 120.0)
        if h_speech:
            self._draw_speech_bubble(cr, hsx, hsy - (88.0 if close_bubbles else 52.0), f"You: {h_speech}", pal["gold"], pal, vw)
        if a_speech:
            self._draw_speech_bubble(cr, asx, asy - 52.0, f"{ai.get('name', 'Antigravity')}: {a_speech}", pal["mint"], pal, vw)

        # 10. Clean Floating HUD Overlays (Top-Left Compass, Top-Right Minimap, Contextual Landmark Card)
        self._draw_top_left_hud(cr, st, pal, len(discovered))
        self._draw_minimap(cr, vw, vh, st, pal, discovered)
        self._draw_contextual_landmark_card(cr, vw, vh, hx, hy, ax, ay, pal, discovered)
        return False

    # ------------------------------------------------------------------
    # Procedural Landmark Renderers (Pure Cairo Geometry - Zero Tofu)
    # ------------------------------------------------------------------

    def _draw_plaza(
        self, cr: Any, vw: float, vh: float, pal: Mapping[str, tuple[float, float, float]], elapsed: float, pair_d: float
    ) -> None:
        import cairo

        cx, cy = self._world_to_screen(0.0, 0.0, vw, vh)
        if cx < -320 or cx > vw + 320 or cy < -320 or cy > vh + 320:
            return
        pr, mn, ink = pal["primary"], pal["mint"], pal["ink"]
        # Soft central lantern glow
        rg = cairo.RadialGradient(cx, cy, 8.0, cx, cy, 215.0)
        rg.add_color_stop_rgba(0.0, mn[0], mn[1], mn[2], 0.14 if pair_d <= MEETUP_RADIUS else 0.08)
        rg.add_color_stop_rgba(1.0, pr[0], pr[1], pr[2], 0.0)
        cr.set_source(rg)
        cr.arc(cx, cy, 215.0, 0.0, 2.0 * math.pi)
        cr.fill()

        # Concentric astrolabe rings
        for rad, alpha, lw in ((195.0, 0.34, 1.5), (140.0, 0.24, 1.1), (62.0, 0.42, 1.4)):
            cr.set_source_rgba(pr[0], pr[1], pr[2], alpha)
            cr.set_line_width(lw)
            cr.arc(cx, cy, rad, 0.0, 2.0 * math.pi)
            cr.stroke()

        # Slowly rotating orbital tick ring
        cr.set_source_rgba(mn[0], mn[1], mn[2], 0.45)
        cr.set_line_width(1.2)
        for k in range(12):
            ang = elapsed * 0.08 + k * (2.0 * math.pi / 12.0)
            cr.move_to(cx + math.cos(ang) * 184.0, cy + math.sin(ang) * 184.0)
            cr.line_to(cx + math.cos(ang) * 195.0, cy + math.sin(ang) * 195.0)
        cr.stroke()

        # Central diamond hearth
        cr.save()
        cr.translate(cx, cy)
        cr.rotate(elapsed * 0.15)
        cr.move_to(0.0, -16.0)
        cr.line_to(16.0, 0.0)
        cr.line_to(0.0, 16.0)
        cr.line_to(-16.0, 0.0)
        cr.close_path()
        cr.set_source_rgba(mn[0], mn[1], mn[2], 0.20)
        cr.fill_preserve()
        cr.set_source_rgba(ink[0], ink[1], ink[2], 0.65)
        cr.set_line_width(1.2)
        cr.stroke()
        cr.restore()

        self._draw_landmark_title(cr, cx, cy + 216.0, "LANTERN PLAZA", "Central Meetup Hearth", pal)

    def _draw_honeycomb_pavilion(
        self, cr: Any, vw: float, vh: float, pal: Mapping[str, tuple[float, float, float]], hx: float, hy: float, elapsed: float
    ) -> None:
        import cairo

        lm = LANDMARKS_BY_ID["honeycomb"]
        cx, cy = self._world_to_screen(float(lm["x"]), float(lm["y"]), vw, vh)
        if cx < -300 or cx > vw + 300 or cy < -300 or cy > vh + 300:
            return
        active_s = nearest_honeycomb_sister(hx, hy)
        active_id = active_s["id"] if active_s else ""

        cr.set_source_rgba(pal["violet"][0], pal["violet"][1], pal["violet"][2], 0.22)
        cr.set_line_width(1.3)
        cr.arc(cx, cy, 210.0, 0.0, 2.0 * math.pi)
        cr.stroke()

        hex_r = 37.0
        for s in HONEYCOMB_SISTERS:
            wx, wy = _hex_axial_to_xy(int(s["q"]), int(s["r"]), 40.0, float(lm["x"]), float(lm["y"]))
            sx, sy = self._world_to_screen(wx, wy, vw, vh)
            is_sel = s["id"] == active_id
            is_ctr = s["id"] == "zoe"
            cr.new_path()
            for i in range(6):
                a = i * math.pi / 3.0
                vx_p = sx + math.cos(a) * hex_r
                vy_p = sy + math.sin(a) * hex_r
                if i == 0:
                    cr.move_to(vx_p, vy_p)
                else:
                    cr.line_to(vx_p, vy_p)
            cr.close_path()
            fill_c = pal["rose"] if is_ctr else (pal["mint"] if is_sel else pal["violet"])
            cr.set_source_rgba(fill_c[0], fill_c[1], fill_c[2], 0.34 if is_sel else (0.22 if is_ctr else 0.11))
            cr.fill_preserve()
            cr.set_source_rgba(fill_c[0], fill_c[1], fill_c[2], 0.90 if is_sel else 0.55)
            cr.set_line_width(2.0 if is_sel else 1.2)
            cr.stroke()

            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(10.5)
            ext = cr.text_extents(s["name"])
            cr.set_source_rgba(pal["ink"][0], pal["ink"][1], pal["ink"][2], 0.94)
            cr.move_to(sx - ext.width * 0.5, sy + 3.0)
            cr.show_text(s["name"])

        self._draw_landmark_title(cr, cx, cy + 226.0, "9-SISTER HONEYCOMB", "Step onto any hex tile", pal)

    def _draw_simplex_observatory(
        self, cr: Any, vw: float, vh: float, pal: Mapping[str, tuple[float, float, float]], hx: float, hy: float, ax: float, ay: float
    ) -> None:
        import cairo

        lm = LANDMARKS_BY_ID["observatory"]
        cx, cy = self._world_to_screen(float(lm["x"]), float(lm["y"]), vw, vh)
        if cx < -300 or cx > vw + 300 or cy < -300 or cy > vh + 300:
            return
        # Use whichever avatar is closer to the dome center for live A_tau(p) / Phi_4(p) readout
        d_h = dist_xy(hx, hy, float(lm["x"]), float(lm["y"]))
        d_a = dist_xy(ax, ay, float(lm["x"]), float(lm["y"]))
        px_w, py_w = (hx, hy) if d_h <= d_a else (ax, ay)
        inside = min(d_h, d_a) <= 215.0
        probe = compute_simplex_probe(px_w if inside else float(lm["x"]), py_w if inside else float(lm["y"]) - 36.0)

        cr.set_source_rgba(pal["primary"][0], pal["primary"][1], pal["primary"][2], 0.28)
        cr.set_line_width(1.4)
        cr.arc(cx, cy, 200.0, 0.0, 2.0 * math.pi)
        cr.stroke()

        verts = [self._world_to_screen(vx, vy, vw, vh) for vx, vy in probe["vertices"]]
        cr.move_to(*verts[0])
        cr.line_to(*verts[1])
        cr.line_to(*verts[2])
        cr.close_path()
        cr.set_source_rgba(pal["primary"][0], pal["primary"][1], pal["primary"][2], 0.12)
        cr.fill_preserve()
        cr.set_source_rgba(pal["mint"][0], pal["mint"][1], pal["mint"][2], 0.72)
        cr.set_line_width(1.8)
        cr.stroke()

        # Inner tau = 0.20 superlevel contour triangle
        p_in = []
        for vx, vy in verts:
            p_in.append((cx + (vx - cx) * 0.42, cy + (vy - cy) * 0.42))
        cr.set_dash([5.0, 5.0])
        cr.move_to(*p_in[0])
        cr.line_to(*p_in[1])
        cr.line_to(*p_in[2])
        cr.close_path()
        cr.set_source_rgba(pal["gold"][0], pal["gold"][1], pal["gold"][2], 0.45)
        cr.set_line_width(1.1)
        cr.stroke()
        cr.set_dash([])

        # Live probability marker inside simplex
        p1, p2, p3 = probe["probs"]
        mx = p1 * verts[0][0] + p2 * verts[1][0] + p3 * verts[2][0]
        my = p1 * verts[0][1] + p2 * verts[1][1] + p3 * verts[2][1]
        cr.set_source_rgba(pal["gold"][0], pal["gold"][1], pal["gold"][2], 0.94)
        cr.arc(mx, my, 5.5, 0.0, 2.0 * math.pi)
        cr.fill()

        # Live math banner right below dome
        sub = f"A_0.20={probe['a_tau']} · Phi_4={probe['phi4']:.2f} · {probe['gate']}"
        self._draw_landmark_title(cr, cx, cy + 216.0, "SIMPLEX OBSERVATORY", sub, pal)

    def _draw_vdi_foundry(
        self, cr: Any, vw: float, vh: float, pal: Mapping[str, tuple[float, float, float]], elapsed: float
    ) -> None:
        lm = LANDMARKS_BY_ID["foundry"]
        cx, cy = self._world_to_screen(float(lm["x"]), float(lm["y"]), vw, vh)
        if cx < -300 or cx > vw + 300 or cy < -300 or cy > vh + 300:
            return
        pr, mn = pal["primary"], pal["mint"]
        cr.set_source_rgba(pr[0], pr[1], pr[2], 0.30)
        cr.set_line_width(1.5)
        cr.arc(cx, cy, 175.0, 0.0, 2.0 * math.pi)
        cr.stroke()

        # Crisp miniature C99 GEM AES multi-window vector portal motif
        for idx, (ox, oy, rw, rh) in enumerate(((-96.0, -72.0, 128.0, 88.0), (-26.0, -24.0, 128.0, 88.0))):
            _rounded_rect(cr, cx + ox, cy + oy, rw, rh, 6.0)
            cr.set_source_rgba(pal["panel"][0], pal["panel"][1], pal["panel"][2], 0.85)
            cr.fill_preserve()
            col = mn if idx == 1 else pr
            cr.set_source_rgba(col[0], col[1], col[2], 0.78)
            cr.set_line_width(1.5)
            cr.stroke()
            # Titlebar strip
            cr.rectangle(cx + ox + 1.0, cy + oy + 1.0, rw - 2.0, 16.0)
            cr.set_source_rgba(col[0], col[1], col[2], 0.25)
            cr.fill()
            # Rotating vector cube wireframe inside front window
            if idx == 1:
                ccx, ccy = cx + ox + rw * 0.5, cy + oy + 52.0
                ang = elapsed * 0.55
                cr.set_source_rgba(pal["gold"][0], pal["gold"][1], pal["gold"][2], 0.85)
                cr.set_line_width(1.3)
                for side in range(4):
                    a1 = ang + side * math.pi * 0.5
                    a2 = a1 + math.pi * 0.5
                    cr.move_to(ccx + math.cos(a1) * 20.0, ccy + math.sin(a1) * 14.0)
                    cr.line_to(ccx + math.cos(a2) * 20.0, ccy + math.sin(a2) * 14.0)
                cr.stroke()

        self._draw_landmark_title(cr, cx, cy + 194.0, "C99 VDI FOUNDRY", "Portal [E] -> Live AES + VDI", pal)

    def _draw_shared_desk_pier(
        self, cr: Any, vw: float, vh: float, pal: Mapping[str, tuple[float, float, float]], elapsed: float
    ) -> None:
        import cairo

        lm = LANDMARKS_BY_ID["pier"]
        cx, cy = self._world_to_screen(float(lm["x"]), float(lm["y"]), vw, vh)
        if cx < -300 or cx > vw + 300 or cy < -300 or cy > vh + 300:
            return
        cr.set_source_rgba(pal["mint"][0], pal["mint"][1], pal["mint"][2], 0.28)
        cr.set_line_width(1.4)
        cr.arc(cx, cy, 180.0, 0.0, 2.0 * math.pi)
        cr.stroke()

        # Orbit real ~/GEM-Computer files as glowing crystalline lantern nodes
        files = self._files_cache[:6]
        n = max(1, len(files))
        for idx, item in enumerate(files):
            ang = elapsed * 0.14 + idx * (2.0 * math.pi / n)
            fx = cx + math.cos(ang) * 112.0
            fy = cy + math.sin(ang) * 92.0
            cr.set_source_rgba(pal["primary"][0], pal["primary"][1], pal["primary"][2], 0.26)
            cr.set_line_width(1.0)
            cr.move_to(cx, cy)
            cr.line_to(fx, fy)
            cr.stroke()

            cr.set_source_rgba(pal["mint"][0], pal["mint"][1], pal["mint"][2], 0.88)
            cr.arc(fx, fy, 7.0, 0.0, 2.0 * math.pi)
            cr.fill()

            lbl = Path(str(item.get("path") or "note")).name
            cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(9.5)
            cr.set_source_rgba(pal["ink"][0], pal["ink"][1], pal["ink"][2], 0.86)
            cr.move_to(fx + 11.0, fy + 3.0)
            cr.show_text(_fit_text_px(cr, lbl, 118.0))

        self._draw_landmark_title(cr, cx, cy + 198.0, "SHARED DESK PIER", f"{len(self._files_cache)} live workspace files [E]", pal)

    def _draw_frontier_north(
        self, cr: Any, vw: float, vh: float, pal: Mapping[str, tuple[float, float, float]], elapsed: float, discovered: bool
    ) -> None:
        import cairo

        lm = LANDMARKS_BY_ID["frontier_north"]
        cx, cy = self._world_to_screen(float(lm["x"]), float(lm["y"]), vw, vh)
        if cx < -300 or cx > vw + 300 or cy < -300 or cy > vh + 300:
            return
        if not discovered:
            rg = cairo.RadialGradient(cx, cy, 10.0, cx, cy, 195.0)
            rg.add_color_stop_rgba(0.0, pal["violet"][0], pal["violet"][1], pal["violet"][2], 0.28)
            rg.add_color_stop_rgba(1.0, pal["bg0"][0], pal["bg0"][1], pal["bg0"][2], 0.0)
            cr.set_source(rg)
            cr.arc(cx, cy, 195.0, 0.0, 2.0 * math.pi)
            cr.fill()
            self._draw_landmark_title(cr, cx, cy + 18.0, "UNCHARTED NORTHERN FOG", "Walk closer to uncover", pal)
            return

        golden = math.pi * (3.0 - math.sqrt(5.0))
        for i in range(1, 56):
            ang = i * golden + elapsed * 0.12
            rad = 152.0 * math.sqrt(i / 55.0)
            px = cx + math.cos(ang) * rad
            py = cy + math.sin(ang) * rad
            is_prime = i in _PRIMES_UP_TO_80
            col = pal["gold"] if is_prime else pal["violet"]
            cr.set_source_rgba(col[0], col[1], col[2], 0.90 if is_prime else 0.45)
            cr.arc(px, py, 5.2 if is_prime else 3.0, 0.0, 2.0 * math.pi)
            cr.fill()
        self._draw_landmark_title(cr, cx, cy + 185.0, "PHYLLOTAXIS PRIME SPIRE", "Golden-angle prime lattice", pal)

    def _draw_frontier_south(
        self, cr: Any, vw: float, vh: float, pal: Mapping[str, tuple[float, float, float]], elapsed: float, discovered: bool
    ) -> None:
        import cairo

        lm = LANDMARKS_BY_ID["frontier_south"]
        cx, cy = self._world_to_screen(float(lm["x"]), float(lm["y"]), vw, vh)
        if cx < -300 or cx > vw + 300 or cy < -300 or cy > vh + 300:
            return
        if not discovered:
            rg = cairo.RadialGradient(cx, cy, 10.0, cx, cy, 195.0)
            rg.add_color_stop_rgba(0.0, pal["primary"][0], pal["primary"][1], pal["primary"][2], 0.25)
            rg.add_color_stop_rgba(1.0, pal["bg0"][0], pal["bg0"][1], pal["bg0"][2], 0.0)
            cr.set_source(rg)
            cr.arc(cx, cy, 195.0, 0.0, 2.0 * math.pi)
            cr.fill()
            self._draw_landmark_title(cr, cx, cy + 18.0, "UNCHARTED SOUTHERN FOG", "Walk closer to uncover", pal)
            return

        for k in range(1, 7):
            r = ((k * 26.0 + elapsed * 18.0) % 156.0) + 12.0
            a = max(0.06, 0.56 - r / 300.0)
            cr.set_source_rgba(pal["primary"][0], pal["primary"][1], pal["primary"][2], a)
            cr.set_line_width(1.4)
            cr.arc(cx - 46.0, cy, r, 0.0, 2.0 * math.pi)
            cr.stroke()
            cr.set_source_rgba(pal["mint"][0], pal["mint"][1], pal["mint"][2], a)
            cr.arc(cx + 46.0, cy, r, 0.0, 2.0 * math.pi)
            cr.stroke()
        self._draw_landmark_title(cr, cx, cy + 185.0, "WAVEFRONT TIDEPOOL", "Two-source optical interference", pal)

    def _draw_landmark_title(
        self, cr: Any, cx: float, cy: float, title: str, subtitle: str, pal: Mapping[str, tuple[float, float, float]]
    ) -> None:
        import cairo

        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(11.0)
        te = cr.text_extents(title)
        cr.set_source_rgba(pal["ink"][0], pal["ink"][1], pal["ink"][2], 0.88)
        cr.move_to(cx - te.width * 0.5, cy)
        cr.show_text(title)
        if subtitle:
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(10.5)
            se = cr.text_extents(subtitle)
            cr.set_source_rgba(pal["muted"][0], pal["muted"][1], pal["muted"][2], 0.86)
            cr.move_to(cx - se.width * 0.5, cy + 15.0)
            cr.show_text(subtitle)

    # ------------------------------------------------------------------
    # Beacons, Avatars & Non-Overlapping Speech Bubbles
    # ------------------------------------------------------------------

    def _draw_beacon(
        self, cr: Any, bcn: Mapping[str, Any], vw: float, vh: float, pal: Mapping[str, tuple[float, float, float]], elapsed: float
    ) -> None:
        import cairo

        sx, sy = self._world_to_screen(float(bcn["x"]), float(bcn["y"]), vw, vh)
        if sx < -120 or sx > vw + 120 or sy < -120 or sy > vh + 120:
            return
        pulse = 10.0 + 4.0 * math.sin(elapsed * 2.4 + float(bcn["x"]) * 0.02)
        col = pal["gold"] if bcn.get("kind") == "spark" else pal["violet"]
        cr.set_source_rgba(col[0], col[1], col[2], 0.30)
        cr.set_line_width(1.2)
        cr.arc(sx, sy, pulse, 0.0, 2.0 * math.pi)
        cr.stroke()

        # Crystal diamond beacon
        cr.move_to(sx, sy - 11.0)
        cr.line_to(sx + 8.0, sy)
        cr.line_to(sx, sy + 11.0)
        cr.line_to(sx - 8.0, sy)
        cr.close_path()
        cr.set_source_rgba(col[0], col[1], col[2], 0.82)
        cr.fill_preserve()
        cr.set_source_rgba(pal["ink"][0], pal["ink"][1], pal["ink"][2], 0.85)
        cr.set_line_width(1.0)
        cr.stroke()

        lbl = _clean_text(bcn.get("title") or "Beacon", 28)
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(9.5)
        ext = cr.text_extents(lbl)
        cr.set_source_rgba(pal["ink"][0], pal["ink"][1], pal["ink"][2], 0.85)
        cr.move_to(sx - ext.width * 0.5, sy + 24.0)
        cr.show_text(lbl)

    def _draw_human_avatar(
        self, cr: Any, sx: float, sy: float, heading: float, name: str, pal: Mapping[str, tuple[float, float, float]], elapsed: float
    ) -> None:
        import cairo

        gold, ink = pal["gold"], pal["ink"]
        # Soft Explorer Lantern aura
        rg = cairo.RadialGradient(sx, sy, 4.0, sx, sy, 44.0)
        rg.add_color_stop_rgba(0.0, gold[0], gold[1], gold[2], 0.34)
        rg.add_color_stop_rgba(1.0, gold[0], gold[1], gold[2], 0.0)
        cr.set_source(rg)
        cr.arc(sx, sy, 44.0, 0.0, 2.0 * math.pi)
        cr.fill()

        # Compass ring + directional pointer
        cr.set_source_rgba(gold[0], gold[1], gold[2], 0.90)
        cr.set_line_width(2.0)
        cr.arc(sx, sy, 18.0 + 1.5 * math.sin(elapsed * 2.5), 0.0, 2.0 * math.pi)
        cr.stroke()

        px = sx + math.cos(heading) * 24.0
        py = sy + math.sin(heading) * 24.0
        cr.set_source_rgba(ink[0], ink[1], ink[2], 0.95)
        cr.arc(px, py, 3.6, 0.0, 2.0 * math.pi)
        cr.fill()

        # Warm glowing core disc
        cr.set_source_rgba(gold[0], gold[1], gold[2], 0.96)
        cr.arc(sx, sy, 10.5, 0.0, 2.0 * math.pi)
        cr.fill()

        clean_n = str(name or "Explorer").strip()
        lbl = "YOU · EXPLORER" if clean_n.lower() in ("you", "explorer", "") else f"YOU · {clean_n.upper()}"
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(10.0)
        ext = cr.text_extents(lbl)
        cr.set_source_rgba(gold[0], gold[1], gold[2], 0.96)
        cr.move_to(sx - ext.width * 0.5, sy + 34.0)
        cr.show_text(lbl)

    def _draw_ai_prism_avatar(
        self, cr: Any, sx: float, sy: float, heading: float, name: str, pal: Mapping[str, tuple[float, float, float]], elapsed: float
    ) -> None:
        import cairo

        mn, pr, ink = pal["mint"], pal["primary"], pal["ink"]
        bob = math.sin(elapsed * 2.1) * 3.0
        sy_b = sy + bob

        # Soft crystalline aurora aura
        rg = cairo.RadialGradient(sx, sy_b, 4.0, sx, sy_b, 48.0)
        rg.add_color_stop_rgba(0.0, mn[0], mn[1], mn[2], 0.34)
        rg.add_color_stop_rgba(1.0, pr[0], pr[1], pr[2], 0.0)
        cr.set_source(rg)
        cr.arc(sx, sy_b, 48.0, 0.0, 2.0 * math.pi)
        cr.fill()

        # Dual counter-rotating orbital telemetry ellipses (geometric non-anthropomorphic prism)
        for sign, col in ((1.0, pr), (-0.75, mn)):
            cr.save()
            cr.translate(sx, sy_b)
            cr.rotate(elapsed * 0.9 * sign)
            cr.scale(1.0, 0.48)
            cr.set_source_rgba(col[0], col[1], col[2], 0.72)
            cr.set_line_width(1.6)
            cr.arc(0.0, 0.0, 23.0, 0.0, 2.0 * math.pi)
            cr.stroke()
            cr.restore()

        # Octahedral crystal core
        cr.move_to(sx, sy_b - 15.0)
        cr.line_to(sx + 12.0, sy_b)
        cr.line_to(sx, sy_b + 15.0)
        cr.line_to(sx - 12.0, sy_b)
        cr.close_path()
        cr.set_source_rgba(mn[0], mn[1], mn[2], 0.90)
        cr.fill_preserve()
        cr.set_source_rgba(ink[0], ink[1], ink[2], 0.94)
        cr.set_line_width(1.4)
        cr.stroke()

        lbl = f"{name.upper()} · AI"
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(10.0)
        ext = cr.text_extents(lbl)
        cr.set_source_rgba(mn[0], mn[1], mn[2], 0.96)
        cr.move_to(sx - ext.width * 0.5, sy + 36.0)
        cr.show_text(lbl)

    def _draw_speech_bubble(
        self, cr: Any, cx: float, top_y: float, text: str, border_col: tuple[float, float, float], pal: Mapping[str, tuple[float, float, float]], vw: float
    ) -> None:
        import cairo

        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(12.0)
        max_line_w = 390.0
        # Word-wrap cleanly into 1 or 2 crisp lines so friendly greetings never clip mid-thought
        words = str(text or "").split()
        lines: list[str] = []
        cur = ""
        for wi, w in enumerate(words):
            cand = f"{cur} {w}".strip()
            if cr.text_extents(cand).width <= max_line_w:
                cur = cand
            else:
                if cur:
                    lines.append(cur)
                if len(lines) >= 1:
                    cur = _fit_text_px(cr, " ".join(words[wi:]), max_line_w)
                    break
                cur = w
        if cur:
            lines.append(_fit_text_px(cr, cur, max_line_w))
        lines = lines[:2] or [""]
        max_tw = max(cr.text_extents(ln).width for ln in lines)
        bw = max(108.0, min(422.0, max_tw + 28.0))
        bh = 28.0 if len(lines) == 1 else 46.0
        bx = max(16.0, min(vw - bw - 16.0, cx - bw * 0.5))
        by = max(86.0, top_y - bh)

        _rounded_rect(cr, bx, by, bw, bh, 12.0)
        cr.set_source_rgba(pal["panel"][0], pal["panel"][1], pal["panel"][2], 0.93)
        cr.fill_preserve()
        cr.set_source_rgba(border_col[0], border_col[1], border_col[2], 0.80)
        cr.set_line_width(1.3)
        cr.stroke()

        cr.set_source_rgba(pal["ink"][0], pal["ink"][1], pal["ink"][2], 0.96)
        for li, ln in enumerate(lines):
            cr.move_to(bx + 14.0, by + 18.5 + li * 17.5)
            cr.show_text(ln)

    # ------------------------------------------------------------------
    # Clean HUD Overlays (Top-Left Status, Top-Right Minimap, Context Card)
    # ------------------------------------------------------------------

    def _draw_top_left_hud(
        self, cr: Any, st: Mapping[str, Any], pal: Mapping[str, tuple[float, float, float]], disc_count: int
    ) -> None:
        import cairo

        hu = st["human"]
        bx, by, bw, bh = 20.0, 18.0, 412.0, 62.0
        _rounded_rect(cr, bx, by, bw, bh, 12.0)
        cr.set_source_rgba(pal["panel"][0], pal["panel"][1], pal["panel"][2], 0.84)
        cr.fill_preserve()
        cr.set_source_rgba(pal["primary"][0], pal["primary"][1], pal["primary"][2], 0.42)
        cr.set_line_width(1.1)
        cr.stroke()

        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(12.0)
        cr.set_source_rgba(pal["ink"][0], pal["ink"][1], pal["ink"][2], 0.96)
        cr.move_to(bx + 14.0, by + 22.0)
        cr.show_text("GEM COMMONS · LIVE EXPLORABLE WALLPAPER")

        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(10.0)
        cr.set_source_rgba(pal["mint"][0], pal["mint"][1], pal["mint"][2], 0.92)
        cr.move_to(bx + 14.0, by + 39.0)
        cr.show_text(
            f"POS ({int(hu['x'])}, {int(hu['y'])}) · DISCOVERED {disc_count}/{len(COMMONS_LANDMARKS)} · BEACONS {len(st.get('beacons') or [])} · MEETUPS {st.get('meetup_count', 0)}"
        )

        cr.set_source_rgba(pal["muted"][0], pal["muted"][1], pal["muted"][2], 0.84)
        cr.set_font_size(9.2)
        cr.move_to(bx + 14.0, by + 54.0)
        cr.show_text("LOCAL AI PRESENCE · NON-SENTIENT · ADVISORY ONLY · SHA-384")

    def _draw_minimap(
        self, cr: Any, vw: float, vh: float, st: Mapping[str, Any], pal: Mapping[str, tuple[float, float, float]], discovered: set[str]
    ) -> None:
        import cairo

        mx, my, mw, mh = self._minimap_rect(vw, vh)
        _rounded_rect(cr, mx, my, mw, mh, 12.0)
        cr.set_source_rgba(pal["panel"][0], pal["panel"][1], pal["panel"][2], 0.86)
        cr.fill_preserve()
        cr.set_source_rgba(pal["primary"][0], pal["primary"][1], pal["primary"][2], 0.45)
        cr.set_line_width(1.2)
        cr.stroke()

        def _mpos(wx: float, wy: float) -> tuple[float, float]:
            return (
                mx + ((wx + WORLD_HALF_W) / (2.0 * WORLD_HALF_W)) * mw,
                my + ((wy + WORLD_HALF_H) / (2.0 * WORLD_HALF_H)) * mh,
            )

        # Landmarks on minimap
        for lm in COMMONS_LANDMARKS:
            lx, ly = _mpos(float(lm["x"]), float(lm["y"]))
            is_d = lm["id"] in discovered
            col = pal["primary"] if is_d else pal["muted"]
            cr.set_source_rgba(col[0], col[1], col[2], 0.78 if is_d else 0.35)
            cr.arc(lx, ly, 4.0 if is_d else 2.8, 0.0, 2.0 * math.pi)
            cr.fill()

        # Beacons
        for bcn in st.get("beacons") or []:
            bx, by = _mpos(float(bcn["x"]), float(bcn["y"]))
            cr.set_source_rgba(pal["violet"][0], pal["violet"][1], pal["violet"][2], 0.85)
            cr.arc(bx, by, 2.2, 0.0, 2.0 * math.pi)
            cr.fill()

        # Current camera viewport box
        vx0, vy0 = _mpos(self._cam_x - vw * 0.5, self._cam_y - vh * 0.5)
        vx1, vy1 = _mpos(self._cam_x + vw * 0.5, self._cam_y + vh * 0.5)
        cr.set_source_rgba(pal["ink"][0], pal["ink"][1], pal["ink"][2], 0.25)
        cr.set_line_width(1.0)
        cr.rectangle(max(mx + 2, vx0), max(my + 2, vy0), max(8.0, min(mx + mw - 2, vx1) - max(mx + 2, vx0)), max(6.0, min(my + mh - 2, vy1) - max(my + 2, vy0)))
        cr.stroke()

        # Avatars
        hx_m, hy_m = _mpos(float(st["human"]["x"]), float(st["human"]["y"]))
        ax_m, ay_m = _mpos(float(st["ai"]["x"]), float(st["ai"]["y"]))
        cr.set_source_rgba(pal["gold"][0], pal["gold"][1], pal["gold"][2], 1.0)
        cr.arc(hx_m, hy_m, 4.2, 0.0, 2.0 * math.pi)
        cr.fill()
        cr.set_source_rgba(pal["mint"][0], pal["mint"][1], pal["mint"][2], 1.0)
        cr.arc(ax_m, ay_m, 4.2, 0.0, 2.0 * math.pi)
        cr.fill()

        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(9.0)
        cr.set_source_rgba(pal["muted"][0], pal["muted"][1], pal["muted"][2], 0.90)
        cr.move_to(mx + 10.0, my + mh - 7.0)
        cr.show_text("RADAR (CLICK TO WALK)")

    def _draw_contextual_landmark_card(
        self,
        cr: Any,
        vw: float,
        vh: float,
        hx: float,
        hy: float,
        ax: float,
        ay: float,
        pal: Mapping[str, tuple[float, float, float]],
        discovered: set[str],
    ) -> None:
        import cairo

        lm = nearest_landmark(hx, hy)
        if lm is None:
            return
        title = str(lm["name"])
        detail = str(lm["subtitle"])
        hint = str(lm["hint"])
        if lm["id"] == "honeycomb":
            s = nearest_honeycomb_sister(hx, hy)
            if s is not None:
                title = f"Honeycomb · {s['name']} ({s['q']},{s['r']})"
                detail = str(s["role"])
        elif lm["id"] == "observatory":
            pr = compute_simplex_probe(hx, hy)
            p1, p2, p3 = pr["probs"]
            detail = f"p=({p1:.2f}, {p2:.2f}, {p3:.2f}) · A_0.20={pr['a_tau']} · Phi_4={pr['phi4']:.2f} · {pr['gate']}"

        bx, bw, bh = 20.0, 428.0, 74.0
        by = vh - bh - 18.0
        _rounded_rect(cr, bx, by, bw, bh, 12.0)
        cr.set_source_rgba(pal["panel"][0], pal["panel"][1], pal["panel"][2], 0.88)
        cr.fill_preserve()
        cr.set_source_rgba(pal["mint"][0], pal["mint"][1], pal["mint"][2], 0.50)
        cr.set_line_width(1.2)
        cr.stroke()

        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(13.0)
        cr.set_source_rgba(pal["ink"][0], pal["ink"][1], pal["ink"][2], 0.96)
        cr.move_to(bx + 14.0, by + 23.0)
        cr.show_text(_fit_text_px(cr, title, bw - 28.0))

        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(10.5)
        cr.set_source_rgba(pal["mint"][0], pal["mint"][1], pal["mint"][2], 0.92)
        cr.move_to(bx + 14.0, by + 43.0)
        cr.show_text(_fit_text_px(cr, detail, bw - 28.0))

        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(10.5)
        cr.set_source_rgba(pal["muted"][0], pal["muted"][1], pal["muted"][2], 0.90)
        cr.move_to(bx + 14.0, by + 61.0)
        cr.show_text(_fit_text_px(cr, hint, bw - 28.0))
