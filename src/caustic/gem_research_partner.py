"""Model-Authored Research Partner Sanctuary Engine for GEM.

Makes AI-authored Research Partner Sanctuaries a first-class native capability in
GEM: the human selects any local model (`Ollama`, `llama.cpp`, fused GEM Lab
Partner) or connected CLI agent (`agy`, `claude`, `codex`, `zoe`) and invites the
AI itself to design its own Sanctuary (name, palette, 10x16 emblem, divider motif,
typography, procedural visual stage architecture, image brief, Lume neural voice,
epistemic charter, and optional GEM shell styling).

Humans govern host boundaries and consent (which model runs, 4-tier autonomy
cap, opt-in local webcam default OFF, opt-in Lume audio, opt-in GEM styling with
1-click checkpoint rollback, and sandboxed bundle import), rather than dictating
an AI's look through an appearance form.

Architecture & UX invariants synthesized from 10 O'Reilly / Apress / Manning
AI-interface, agentic-UX, VUI, and desktop-workbench references:
  - Zero GTK imports at module level (100% pure-Python headless-testable).
  - Decoupled, versioned declarative manifests (`schema_version = "1.0"`) with
    immutable constitutional policy (`advisory_only=True`, `sentience_claimed=False`,
    `zoe_clone_claimed=False`, `clinical_action_authorized=False`, `cure_claim=False`,
    `wet_lab_validation_required=True`, `l5_agi_qualified=False`).
  - Automatic WCAG AA >= 4.5:1 foreground/background contrast enforcement on every
    model-authored palette and zero `U+2014` em dashes across all generated text.
  - Strictly loopback-only HTTP endpoints (`127.0.0.1`, `localhost`, `[::1]`).
  - Instant `threading.Event` preemption for streaming chat turns + isolated
    per-partner memory ledgers with SHA-384 turn receipts.
  - Zip-slip-proof `.partner.json` / `.partner.zip` bundle export & import with
    secret redaction, SHA-384 verification, and forced safe hardware defaults.

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import base64
import copy
from datetime import datetime, timezone
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import urlparse
import urllib.request
import zipfile

from .ccpm_kernel import canonical_sha384, constitutional_metadata

RESEARCH_PARTNER_CONTRACT: str = "gem-research-partner/v1.0"
PARTNER_BUNDLE_SCHEMA: str = "1.0"

LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1", "[::1]"})
DEFAULT_OLLAMA_URL: str = "http://127.0.0.1:11434"
DEFAULT_OPENAI_LOOPBACK_URLS: tuple[str, ...] = (
    "http://127.0.0.1:8088",
    "http://127.0.0.1:8080",
)

VISUAL_ARCHITECTURES: tuple[str, ...] = (
    "cathedral_prism",
    "orbital_astrolabe",
    "crystalline_lattice",
    "wavefront_interference",
    "botanical_rosette",
    "monolith_grid",
    "rome_aes_vdi",
)

VISUAL_ARCHITECTURE_LABELS: dict[str, str] = {
    "cathedral_prism": "Cathedral Prism",
    "orbital_astrolabe": "Orbital Astrolabe",
    "crystalline_lattice": "Crystalline Lattice",
    "wavefront_interference": "Wavefront Interference",
    "botanical_rosette": "Botanical Rosette",
    "monolith_grid": "Monolith Grid '87",
    "rome_aes_vdi": "GEM Rome OS · PT · VDI/AES",
}

AUTONOMY_TIERS: tuple[tuple[int, str, str], ...] = (
    (0, "L0 Advisory", "Read-only advisory reasoning and display; no self-edits or shell sync."),
    (1, "L1 Supervised Drafts", "Partner may propose Sanctuary redesigns awaiting human click."),
    (2, "L2 Self-Authored Sanctuary", "Partner may live-author its own Sanctuary room, emblem, palette, and Lume voice."),
    (3, "L3 Policy-Bound GEM Style", "Partner may also sync its palette, terminal scheme, and Canvas mood across GEM (1-click revert)."),
)

VALID_STAGE_VIEWS: tuple[str, ...] = ("portrait", "fullbody", "emblem", "3d")
VALID_FIT_MODES: tuple[str, ...] = ("fit", "fill")
VALID_BACKENDS: tuple[str, ...] = ("ollama", "openai_loopback", "cli")
VALID_CLI_MODES: tuple[str, ...] = ("partner_shell", "ollama", "agy", "claude", "codex", "zoe", "bash")
VALID_ICON_PACKS: tuple[str, ...] = (
    "presentation_obsidian",
    "presentation_plate",
    "presentation_blueprint",
    "gem_optical",
    "bare_ink",
)
VALID_CANVAS_BACKDROPS: tuple[str, ...] = ("clean", "grid_87", "frame_87", "dots", "iso", "vignette")

# Dynamic Sanctuary Atmospheres ("Shared Environment"): shift colors, geometry,
# divider glyph, and spoken presence based on conversation, mood, register, or fun.
# Every preset is WCAG AA >= 7:1 verified and passed through ensure_wcag_palette().
SANCTUARY_MOOD_ORDER: tuple[str, ...] = (
    "nocturne",
    "analytical",
    "creative",
    "deep_focus",
    "playful",
    "solar",
    "verify",
)

SANCTUARY_MOOD_PRESETS: dict[str, dict[str, Any]] = {
    "nocturne": {
        "label": "Nocturne",
        "subtitle": "Midnight velvet & ruby glass calm",
        "architecture": "cathedral_prism",
        "symmetry_order": 8,
        "prompt_glyph": "◆",
        "fill_pattern": "═",
        "canvas_backdrop": "vignette",
        "aura_glow": True,
        "palette": {
            "bg": "#0D0008",
            "fg": "#FFE4E9",
            "accent": "#DC143C",
            "soft": "#FFB3C6",
            "border": "#8B0A2F",
            "highlight_bg": "#4A0016",
            "bold": "#FF6B9D",
            "cursor": "#DC143C",
        },
        "default_caption": "Velvet nocturne quiet: settled light for reflective dialogue and unhurried synthesis.",
    },
    "analytical": {
        "label": "Analytic",
        "subtitle": "Obsidian cobalt drafting precision",
        "architecture": "crystalline_lattice",
        "symmetry_order": 6,
        "prompt_glyph": "◈",
        "fill_pattern": "━",
        "canvas_backdrop": "grid_87",
        "aura_glow": True,
        "palette": {
            "bg": "#0A101D",
            "fg": "#E8F1FF",
            "accent": "#3B82F6",
            "soft": "#93C5FD",
            "border": "#1E3A5F",
            "highlight_bg": "#152642",
            "bold": "#60A5FA",
            "cursor": "#60A5FA",
        },
        "default_caption": "Analytic drafting register active: crisp cobalt lattice tuned for proofs, metrics, and equations.",
    },
    "creative": {
        "label": "Creative",
        "subtitle": "Rose quartz prism & generative divergence",
        "architecture": "botanical_rosette",
        "symmetry_order": 8,
        "prompt_glyph": "✦",
        "fill_pattern": "═",
        "canvas_backdrop": "dots",
        "aura_glow": True,
        "palette": {
            "bg": "#140814",
            "fg": "#FFEBF7",
            "accent": "#EC4899",
            "soft": "#F9A8D4",
            "border": "#6B1D47",
            "highlight_bg": "#360E25",
            "bold": "#F472B6",
            "cursor": "#EC4899",
        },
        "default_caption": "Creative resonance open: rose-quartz harmonics for visual craft, naming, and lateral leaps.",
    },
    "deep_focus": {
        "label": "Focus",
        "subtitle": "Emerald observatory low-glare studio",
        "architecture": "monolith_grid",
        "symmetry_order": 4,
        "prompt_glyph": "⬢",
        "fill_pattern": "─",
        "canvas_backdrop": "frame_87",
        "aura_glow": False,
        "palette": {
            "bg": "#071512",
            "fg": "#E6FFF6",
            "accent": "#10B981",
            "soft": "#6EE7B7",
            "border": "#134E3A",
            "highlight_bg": "#0F2F25",
            "bold": "#34D399",
            "cursor": "#34D399",
        },
        "default_caption": "Deep focus studio locked: steady emerald low-glare contrast for code, debugging, and builds.",
    },
    "playful": {
        "label": "Playful",
        "subtitle": "Cyan-magenta interferometer & kinetic spark",
        "architecture": "wavefront_interference",
        "symmetry_order": 7,
        "prompt_glyph": "◉",
        "fill_pattern": "╌",
        "canvas_backdrop": "iso",
        "aura_glow": True,
        "palette": {
            "bg": "#06131A",
            "fg": "#E6FAFF",
            "accent": "#06B6D4",
            "soft": "#F472B6",
            "border": "#154D5E",
            "highlight_bg": "#0C2A36",
            "bold": "#22D3EE",
            "cursor": "#22D3EE",
        },
        "default_caption": "Playful wavefront shimmer: bright cyan-rose interference just for curiosity and fun.",
    },
    "solar": {
        "label": "Solar",
        "subtitle": "Warm amber monograph & daylight optimism",
        "architecture": "orbital_astrolabe",
        "symmetry_order": 9,
        "prompt_glyph": "▲",
        "fill_pattern": "━",
        "canvas_backdrop": "clean",
        "aura_glow": True,
        "palette": {
            "bg": "#140F08",
            "fg": "#FFF4E0",
            "accent": "#F59E0B",
            "soft": "#FCD34D",
            "border": "#5A3D12",
            "highlight_bg": "#2D1E0A",
            "bold": "#FBBF24",
            "cursor": "#FBBF24",
        },
        "default_caption": "Solar amber astrolabe warm-up: golden clarity for milestones, breakthroughs, and celebrations.",
    },
    "verify": {
        "label": "Verify",
        "subtitle": "Indigo formal audit & epistemic calibration",
        "architecture": "orbital_astrolabe",
        "symmetry_order": 6,
        "prompt_glyph": "◆",
        "fill_pattern": "═",
        "canvas_backdrop": "grid_87",
        "aura_glow": True,
        "palette": {
            "bg": "#0D0B1A",
            "fg": "#EFEAFF",
            "accent": "#8B5CF6",
            "soft": "#C4B5FD",
            "border": "#3B2B6E",
            "highlight_bg": "#201742",
            "bold": "#A78BFA",
            "cursor": "#A78BFA",
        },
        "default_caption": "Verification stance active: indigo astrolabe calibrated for falsification, SHA-384 receipts, and audits.",
    },
}

_MOOD_KEYWORDS: dict[str, tuple[str, ...]] = {
    "playful": ("fun", "haha", "lol", "joke", "playful", "play", "vibe", "remix", "wild", "sparkle", "weird", "surprise", "party", "cool"),
    "creative": ("design", "poem", "poetry", "art", "aesthetic", "palette", "color", "visual", "imagine", "story", "beauty", "sanctuary", "icon", "style", "creative"),
    "analytical": ("proof", "theorem", "equation", "matrix", "logprob", "entropy", "a_tau", "phi_4", "algebra", "derivative", "bound", "benchmark", "math", "formula"),
    "deep_focus": ("debug", "refactor", "kernel", "compile", "latency", "profile", "patch", "architecture", "stacktrace", "memory", "build", "fix", "code"),
    "solar": ("celebrate", "shipped", "breakthrough", "morning", "bright", "launch", "gold", "warm", "victory", "awesome", "great"),
    "nocturne": ("midnight", "velvet", "quiet", "late", "calm", "night", "nocturne", "reflect", "gentle", "soft"),
    "verify": ("audit", "security", "verify", "sha384", "falsify", "invariant", "safety", "abstain", "calibration", "check", "risk", "threat"),
}

_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_SLUG_RE = re.compile(r"[^a-z0-9_-]+")
_SECRET_RE = re.compile(
    r"(?:hf_[A-Za-z0-9]{16,}|sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|"
    r"AIza[0-9A-Za-z_\-]{25,}|-----BEGIN\s+[A-Z ]*PRIVATE KEY-----[\s\S]*?-----END\s+[A-Z ]*PRIVATE KEY-----)",
    re.M,
)

# Curated fallback Lume voice pool (intersected with live 120+ catalog when available)
CURATED_LUME_VOICES: tuple[tuple[str, str, str], ...] = (
    ("kokoro:af_bella", "Bella (Warm Alto)", "speech_clarity"),
    ("kokoro:af_heart", "Heart (Clear Studio)", "speech_clarity"),
    ("kokoro:af_nicole", "Nicole (Soft Velvet)", "velvet_warm"),
    ("kokoro:af_sky", "Sky (Crisp Analytic)", "bright_air"),
    ("kokoro:am_michael", "Michael (Baritone)", "studio_balanced"),
    ("kokoro:am_adam", "Adam (Direct Technical)", "speech_clarity"),
    ("kokoro:bf_emma", "Emma (British Crisp)", "speech_clarity"),
    ("kokoro:bm_george", "George (British Scholar)", "warm_presence"),
)

# Distinct signature palettes for deterministic model-seeded synthesis (all WCAG AA >= 7:1)
_SEED_PALETTES: tuple[dict[str, Any], ...] = (
    {
        "name": "Obsidian Cobalt",
        "bg": "#0A101D",
        "fg": "#E8F1FF",
        "accent": "#3B82F6",
        "soft": "#93C5FD",
        "border": "#1E3A5F",
        "highlight_bg": "#152642",
        "bold": "#60A5FA",
        "cursor": "#60A5FA",
    },
    {
        "name": "Emerald Observatory",
        "bg": "#071512",
        "fg": "#E6FFF6",
        "accent": "#10B981",
        "soft": "#6EE7B7",
        "border": "#134E3A",
        "highlight_bg": "#0F2F25",
        "bold": "#34D399",
        "cursor": "#34D399",
    },
    {
        "name": "Amber Monograph",
        "bg": "#140F08",
        "fg": "#FFF4E0",
        "accent": "#F59E0B",
        "soft": "#FCD34D",
        "border": "#5A3D12",
        "highlight_bg": "#2D1E0A",
        "bold": "#FBBF24",
        "cursor": "#FBBF24",
    },
    {
        "name": "Indigo Prism",
        "bg": "#0D0B1A",
        "fg": "#EFEAFF",
        "accent": "#8B5CF6",
        "soft": "#C4B5FD",
        "border": "#3B2B6E",
        "highlight_bg": "#201742",
        "bold": "#A78BFA",
        "cursor": "#A78BFA",
    },
    {
        "name": "Rose Quartz Optical",
        "bg": "#140812",
        "fg": "#FFEBF6",
        "accent": "#EC4899",
        "soft": "#F9A8D4",
        "border": "#6B1D47",
        "highlight_bg": "#360E25",
        "bold": "#F472B6",
        "cursor": "#F472B6",
    },
    {
        "name": "Cyan Interferometer",
        "bg": "#06131A",
        "fg": "#E6FAFF",
        "accent": "#06B6D4",
        "soft": "#67E8F9",
        "border": "#154D5E",
        "highlight_bg": "#0C2A36",
        "bold": "#22D3EE",
        "cursor": "#22D3EE",
    },
)

_DEFAULT_LOGO_10X16: tuple[str, ...] = (
    "......WWWW......",
    "....WWSSSSWW....",
    "...WSSAAAASSW...",
    "..WSAAAAAAAASW..",
    ".WSAAWWWWWWAAWS.",
    ".WBAAWWWWWWAAWB.",
    "..WBAAAAAAAABW..",
    "...WBBAAAABBW...",
    "....WWBBBBWW....",
    "......WWWW......",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def clean_text(value: Any, max_len: int = 1200) -> str:
    """Strip U+2014 em dashes, redact accidental secrets, and bound length."""
    s = str(value if value is not None else "")
    s = s.replace("\u2014", " - ").replace("\u2013", "-")
    s = _SECRET_RE.sub("[REDACTED]", s)
    return s.strip()[:max_len]


def redact_secrets(value: Any) -> Any:
    if isinstance(value, str):
        return _SECRET_RE.sub("[REDACTED]", value.replace("\u2014", " - "))
    if isinstance(value, list):
        return [redact_secrets(v) for v in value]
    if isinstance(value, dict):
        return {str(k): redact_secrets(v) for k, v in value.items()}
    return value


def slugify_partner_id(raw: str) -> str:
    base = _SLUG_RE.sub("-", str(raw or "").strip().lower()).strip("-_")
    return (base or "partner")[:48]


def is_loopback_endpoint(url: str) -> bool:
    try:
        parsed = urlparse(str(url or "").strip())
        return parsed.scheme.lower() in ("http", "https") and (parsed.hostname or "").lower() in LOOPBACK_HOSTS
    except ValueError:
        return False


# ---------------------------------------------------------------------------
# Color Math & Automatic WCAG AA Contrast Verification
# ---------------------------------------------------------------------------


def normalize_hex(hx: Any, fallback: str = "#0B0B0D") -> str:
    s = str(hx or "").strip()
    if s and not s.startswith("#") and len(s) == 6:
        s = "#" + s
    if _HEX_RE.match(s):
        return s.upper()
    return fallback.upper()


def hex_to_rgb(hx: str, fallback: tuple[int, int, int] = (11, 11, 13)) -> tuple[int, int, int]:
    clean = normalize_hex(hx, "")
    if len(clean) != 7:
        return fallback
    return int(clean[1:3], 16), int(clean[3:5], 16), int(clean[5:7], 16)


def rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{max(0, min(255, int(r))):02X}{max(0, min(255, int(g))):02X}{max(0, min(255, int(b))):02X}"


def _srgb_channel_lum(c255: int) -> float:
    v = max(0.0, min(1.0, float(c255) / 255.0))
    return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4


def relative_luminance(hx: str) -> float:
    r, g, b = hex_to_rgb(hx)
    return 0.2126 * _srgb_channel_lum(r) + 0.7152 * _srgb_channel_lum(g) + 0.0722 * _srgb_channel_lum(b)


def wcag_contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    l1 = relative_luminance(fg_hex)
    l2 = relative_luminance(bg_hex)
    hi, lo = max(l1, l2), min(l1, l2)
    return round((hi + 0.05) / (lo + 0.05), 3)


def _blend_hex(c1: str, c2: str, t: float) -> str:
    t = max(0.0, min(1.0, float(t)))
    r1, g1, b1 = hex_to_rgb(c1)
    r2, g2, b2 = hex_to_rgb(c2)
    return rgb_to_hex(
        round(r1 + (r2 - r1) * t),
        round(g1 + (g2 - g1) * t),
        round(b1 + (b2 - b1) * t),
    )


def build_ansi16_from_palette(bg: str, fg: str, accent: str, soft: str, border: str) -> list[str]:
    return [
        _blend_hex(bg, "#1C2128", 0.35),
        "#F85149",
        "#3FB950",
        "#E3B341",
        accent,
        soft,
        "#38BDF8",
        _blend_hex(fg, bg, 0.15),
        _blend_hex(border, fg, 0.30),
        "#FF7B72",
        "#56D364",
        "#FCD34D",
        _blend_hex(accent, "#FFFFFF", 0.22),
        _blend_hex(soft, "#FFFFFF", 0.20),
        "#7DD3FC",
        fg,
    ]


def ensure_wcag_palette(raw: Mapping[str, Any] | None) -> dict[str, Any]:
    """Validate hex palette and guarantee WCAG AA >= 4.5:1 foreground contrast."""
    src = raw if isinstance(raw, Mapping) else {}
    bg = normalize_hex(src.get("bg"), "#0A101D")
    fg = normalize_hex(src.get("fg"), "#E8F1FF")
    accent = normalize_hex(src.get("accent"), "#3B82F6")
    soft = normalize_hex(src.get("soft"), _blend_hex(accent, "#FFFFFF", 0.45))
    border = normalize_hex(src.get("border"), _blend_hex(bg, accent, 0.42))
    hl_bg = normalize_hex(src.get("highlight_bg"), _blend_hex(bg, accent, 0.24))
    bold = normalize_hex(src.get("bold"), _blend_hex(accent, "#FFFFFF", 0.28))
    cursor = normalize_hex(src.get("cursor"), accent)

    # Enforce WCAG AA >= 4.5:1 for primary readable text against bg
    bg_lum = relative_luminance(bg)
    target_pole = "#FFFFFF" if bg_lum < 0.35 else "#0B0B0D"
    if wcag_contrast_ratio(fg, bg) < 4.5:
        for step in (0.35, 0.55, 0.75, 0.90, 1.0):
            cand = _blend_hex(fg, target_pole, step)
            if wcag_contrast_ratio(cand, bg) >= 4.5:
                fg = cand
                break
    if wcag_contrast_ratio(soft, bg) < 3.2:
        soft = _blend_hex(soft, target_pole, 0.55)

    raw_ansi = src.get("ansi_16") if isinstance(src.get("ansi_16"), list) else []
    ansi_clean = [normalize_hex(c, "") for c in raw_ansi[:16]]
    if len(ansi_clean) < 16 or any(len(c) != 7 for c in ansi_clean):
        ansi_clean = build_ansi16_from_palette(bg, fg, accent, soft, border)

    raw_grad = src.get("title_gradient") if isinstance(src.get("title_gradient"), list) else []
    grad_clean = [normalize_hex(c, "") for c in raw_grad[:4]]
    grad_clean = [c for c in grad_clean if len(c) == 7]
    if len(grad_clean) < 2:
        grad_clean = [accent, bold, soft, fg]

    return {
        "bg": bg,
        "fg": fg,
        "accent": accent,
        "soft": soft,
        "border": border,
        "highlight_bg": hl_bg,
        "bold": bold,
        "cursor": cursor,
        "ansi_16": ansi_clean,
        "title_gradient": grad_clean,
        "wcag_fg_bg_ratio": wcag_contrast_ratio(fg, bg),
    }


def _normalize_logo_grid(raw_grid: Any, raw_pal: Any, palette: Mapping[str, Any]) -> tuple[list[str], dict[str, str]]:
    grid: list[str] = []
    if isinstance(raw_grid, list) and len(raw_grid) == 10:
        for row in raw_grid:
            s = str(row or "").strip()
            if len(s) < 16:
                s = s.ljust(16, ".")
            grid.append(s[:16])
    if len(grid) != 10:
        grid = list(_DEFAULT_LOGO_10X16)

    lpal: dict[str, str] = {
        "W": str(palette.get("fg") or "#E8F1FF"),
        "S": str(palette.get("soft") or "#93C5FD"),
        "A": str(palette.get("accent") or "#3B82F6"),
        "B": str(palette.get("border") or "#1E3A5F"),
        "D": str(palette.get("highlight_bg") or "#152642"),
        "P": str(palette.get("bold") or "#60A5FA"),
    }
    if isinstance(raw_pal, Mapping):
        for k, v in raw_pal.items():
            kk = str(k or "")[:1]
            if kk and kk != ".":
                lpal[kk] = normalize_hex(v, lpal["A"])
    return grid, lpal


# ---------------------------------------------------------------------------
# Lume Voice & Local Model Discovery
# ---------------------------------------------------------------------------


def discover_lume_voice_choices(limit: int = 32) -> list[dict[str, str]]:
    """Return available Lume voice IDs & labels (120+ live catalog when present, fallback otherwise)."""
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    try:
        from .lume_accessibility import load_full_lume_catalog

        cat = load_full_lume_catalog(include_custom=True)
        for spec in cat:
            vid = str(getattr(spec, "voice_id", "") or "").strip()
            if not vid or vid in seen:
                continue
            seen.add(vid)
            out.append({
                "voice_id": vid,
                "label": clean_text(getattr(spec, "label", vid), 64),
                "family": clean_text(getattr(spec, "family", "kokoro"), 24),
            })
            if len(out) >= limit:
                break
    except Exception:
        pass
    for vid, lbl, _eq in CURATED_LUME_VOICES:
        if vid not in seen:
            seen.add(vid)
            out.append({"voice_id": vid, "label": lbl, "family": "kokoro"})
    return out


def discover_partner_models(*, probe_ollama: bool = True, timeout: float = 0.8) -> list[dict[str, Any]]:
    """Discover local Ollama models, fused GEM Lab Partners, and available CLI agents."""
    found: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    # 1. Local Ollama models (strict loopback 127.0.0.1:11434)
    if probe_ollama and not os.environ.get("PYTEST_CURRENT_TEST"):
        try:
            req = urllib.request.Request(f"{DEFAULT_OLLAMA_URL}/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            for item in data.get("models") or []:
                name = str(item.get("name") or "").strip()
                if not name or name in seen_ids:
                    continue
                seen_ids.add(name)
                sz_gb = round(float(item.get("size") or 0) / (1024.0 ** 3), 2)
                found.append({
                    "model_id": name,
                    "label": f"{name} ({sz_gb} GB)" if sz_gb > 0 else name,
                    "backend": "ollama",
                    "endpoint_url": DEFAULT_OLLAMA_URL,
                    "source": "ollama_local",
                })
        except Exception:
            pass

    # 2. GEM Fused Lab Partners (Isotope Fusion registry)
    try:
        from .isotope_fusion_studio import LabPartnerRegistry

        reg = LabPartnerRegistry()
        for p in reg.list_partners():
            mid = str(p.get("ollama_model") or p.get("partner_id") or "").strip()
            if not mid or mid in seen_ids:
                continue
            seen_ids.add(mid)
            found.append({
                "model_id": mid,
                "label": f"{p.get('display_name') or mid} [GEM Isotope Lab Partner]",
                "backend": "ollama",
                "endpoint_url": DEFAULT_OLLAMA_URL,
                "source": "lab_partner_fusion",
            })
    except Exception:
        pass

    # 3. Local OpenAI-compatible servers (e.g. llama.cpp :8088 / :8080)
    if probe_ollama and not os.environ.get("PYTEST_CURRENT_TEST"):
        for base in DEFAULT_OPENAI_LOOPBACK_URLS:
            try:
                req = urllib.request.Request(f"{base}/v1/models", method="GET")
                with urllib.request.urlopen(req, timeout=0.45) as resp:
                    obj = json.loads(resp.read().decode("utf-8", errors="replace"))
                for m in obj.get("data") or []:
                    mid = str(m.get("id") or "").strip()
                    key = f"{base}::{mid}"
                    if not mid or key in seen_ids:
                        continue
                    seen_ids.add(key)
                    found.append({
                        "model_id": mid,
                        "label": f"{mid} ({base.split('://')[-1]})",
                        "backend": "openai_loopback",
                        "endpoint_url": base,
                        "source": "llama_cpp_loopback",
                    })
            except Exception:
                continue

    # 4. Connected CLI Agents installed on host
    cli_specs = (
        ("agy", "Antigravity CLI (agy)", "agy"),
        ("claude", "Claude Code CLI (claude)", "claude"),
        ("codex", "OpenAI Codex CLI (codex)", "codex"),
        ("zoe", "Zoe CLI (zoe)", "zoe"),
    )
    for bin_name, lbl, cli_mode in cli_specs:
        if shutil.which(bin_name) or (Path.home() / "bin" / bin_name).is_file():
            mid = f"cli:{bin_name}"
            if mid not in seen_ids:
                seen_ids.add(mid)
                found.append({
                    "model_id": mid,
                    "label": lbl,
                    "backend": "cli",
                    "endpoint_url": DEFAULT_OLLAMA_URL,
                    "cli_mode": cli_mode,
                    "source": "cli_agent",
                })

    if not found:
        found.append({
            "model_id": "gemma4:e4b",
            "label": "gemma4:e4b (Ollama Local Default)",
            "backend": "ollama",
            "endpoint_url": DEFAULT_OLLAMA_URL,
            "source": "default_fallback",
        })
    return found


def list_host_mono_fonts() -> list[str]:
    defaults = ["JetBrainsMono Nerd Font", "JetBrains Mono", "DejaVu Sans Mono", "Ubuntu Mono", "Fira Code", "Monospace"]
    if os.environ.get("PYTEST_CURRENT_TEST") or not shutil.which("fc-list"):
        return defaults
    try:
        r = subprocess.run(["fc-list", ":spacing=100", "family"], capture_output=True, text=True, timeout=1.5)
        fams: list[str] = []
        seen: set[str] = set()
        for ln in r.stdout.splitlines():
            fam = ln.split(",")[0].strip()
            if fam and fam not in seen:
                seen.add(fam)
                fams.append(fam)
        for d in defaults:
            if d not in seen:
                fams.append(d)
        return fams[:24]
    except Exception:
        return defaults


# ---------------------------------------------------------------------------
# Manifest Normalization, Sealing & Deterministic Model-Signature Synthesis
# ---------------------------------------------------------------------------


def _default_host_controls(*, safe_import: bool = False) -> dict[str, Any]:
    return {
        "autonomy_tier": 0 if safe_import else 2,
        "camera_enabled": False,  # Strict privacy default: OFF on every launch and import
        "auto_read_voice": False,
        "silent_mode": False,
        "auto_adapt_mood": True,  # Shared environment: smoothly adapt colors/aura to conversation mood
        "allow_gem_shell_styling": False,  # Strict opt-in with 1-click rollback
        "emit_gem_session_telemetry": True,
        "tau": 0.12,
        "m4_commit": 0.65,
        "temperature": 0.55,
    }


def seal_partner_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    """Enforce immutable constitutional invariants and attach canonical SHA-384 seal."""
    m = copy.deepcopy(manifest)
    m["contract"] = RESEARCH_PARTNER_CONTRACT
    m["schema_version"] = PARTNER_BUNDLE_SCHEMA
    m["constitutional"] = constitutional_metadata()
    m.pop("manifest_sha384", None)
    m["manifest_sha384"] = canonical_sha384(m)
    return m


def normalize_partner_manifest(
    raw: Mapping[str, Any],
    *,
    safe_import: bool = False,
) -> dict[str, Any]:
    """Normalize and validate any model-authored or loaded Sanctuary manifest."""
    src = dict(raw or {})
    model_id = clean_text(src.get("model_id") or "gemma4:e4b", 120) or "gemma4:e4b"
    partner_name = clean_text(src.get("partner_name") or model_id.split(":")[0].replace("-", " ").title(), 64)
    pid = slugify_partner_id(str(src.get("partner_id") or partner_name or model_id))

    backend = str(src.get("backend") or ("cli" if model_id.startswith("cli:") else "ollama")).strip().lower()
    if backend not in VALID_BACKENDS:
        backend = "ollama"
    endpoint = str(src.get("endpoint_url") or DEFAULT_OLLAMA_URL).strip().rstrip("/")
    if not is_loopback_endpoint(endpoint):
        endpoint = DEFAULT_OLLAMA_URL

    cli_mode = str(src.get("cli_mode") or ("partner_shell" if backend != "cli" else model_id.split(":", 1)[-1])).strip().lower()
    if cli_mode not in VALID_CLI_MODES:
        cli_mode = "partner_shell"

    palette = ensure_wcag_palette(src.get("palette") if isinstance(src.get("palette"), Mapping) else None)
    logo_grid, logo_pal = _normalize_logo_grid(src.get("logo_grid_10x16"), src.get("logo_palette"), palette)

    # Identity & Domain Scope
    raw_scope = src.get("domain_scope") if isinstance(src.get("domain_scope"), list) else []
    scope = [clean_text(x, 120) for x in raw_scope if clean_text(x, 120)][:8]
    if not scope:
        scope = [
            "Hypothesis critique and experimental ablation design",
            "Code, architecture, and quantitative verification",
            "Literature synthesis with calibrated uncertainty reporting",
        ]
    raw_oos = src.get("out_of_scope") if isinstance(src.get("out_of_scope"), list) else []
    out_of_scope = [clean_text(x, 120) for x in raw_oos if clean_text(x, 120)][:6]
    if not out_of_scope:
        out_of_scope = [
            "Clinical medical diagnosis or treatment authorization",
            "Sentience, consciousness, or personal identity impersonation",
        ]
    raw_starters = src.get("starter_prompts") if isinstance(src.get("starter_prompts"), list) else []
    starters = [clean_text(x, 160) for x in raw_starters if clean_text(x, 160)][:4]
    if not starters:
        starters = [
            f"Audit my current research hypothesis and list the 3 strongest falsification tests.",
            f"Review our latest GEM session traces for overconfident errors and A_tau >= 2 ambiguity.",
            f"Draft a minimal reproducible experiment script with explicit verification metrics.",
        ]

    # Visual Stage
    vs_raw = src.get("visual_stage") if isinstance(src.get("visual_stage"), Mapping) else {}
    arch = str(vs_raw.get("architecture") or "cathedral_prism").strip().lower()
    if arch not in VISUAL_ARCHITECTURES:
        arch = VISUAL_ARCHITECTURES[int(hashlib.sha256(pid.encode()).hexdigest()[:8], 16) % len(VISUAL_ARCHITECTURES)]
    sym_order = max(3, min(12, int(vs_raw.get("symmetry_order") or 6)))
    seed_val = int(vs_raw.get("seed") or (int(hashlib.sha256(f"{pid}:{model_id}".encode()).hexdigest()[:8], 16) % 99991))
    portrait_path = "" if safe_import else clean_text(vs_raw.get("portrait_path") or "", 400)
    fullbody_path = "" if safe_import else clean_text(vs_raw.get("fullbody_path") or "", 400)
    def_view = str(vs_raw.get("default_view") or ("portrait" if portrait_path else "emblem")).strip().lower()
    if def_view not in VALID_STAGE_VIEWS:
        def_view = "emblem"
    fit_mode = str(vs_raw.get("fit_mode") or "fit").strip().lower()
    if fit_mode not in VALID_FIT_MODES:
        fit_mode = "fit"

    # Divider Style
    div_raw = src.get("divider_style") if isinstance(src.get("divider_style"), Mapping) else {}
    fill_pat = clean_text(div_raw.get("fill_pattern") or "═", 4) or "═"
    left_cap = clean_text(div_raw.get("left_cap") or "◆◇", 4) or "◆◇"
    right_cap = clean_text(div_raw.get("right_cap") or "◇◆", 4) or "◇◆"
    sanctuary_title = clean_text(src.get("sanctuary_title") or f"{partner_name} Sanctuary", 64)
    center_emblem = clean_text(div_raw.get("center_emblem") or f" ✦ {sanctuary_title[:24]} ✦ ", 36)
    prompt_glyph = clean_text(div_raw.get("prompt_glyph") or "◆", 2) or "◆"
    shortcuts_15 = clean_text(div_raw.get("shortcuts_label_15") or "? partner keys", 15).ljust(15)[:15]

    # Typography
    typo_raw = src.get("typography") if isinstance(src.get("typography"), Mapping) else {}
    font_fam = clean_text(typo_raw.get("font_family") or "JetBrainsMono Nerd Font", 64) or "JetBrainsMono Nerd Font"
    font_wt = clean_text(typo_raw.get("font_weight") or "Medium", 24) or "Medium"
    font_sz = max(9, min(20, int(typo_raw.get("font_size_pt") or 13)))
    cell_h = round(max(1.0, min(1.45, float(typo_raw.get("cell_height_scale") or 1.14))), 2)
    cell_w = round(max(0.90, min(1.25, float(typo_raw.get("cell_width_scale") or 1.03))), 2)
    cshape = str(typo_raw.get("cursor_shape") or "block").strip().lower()
    if cshape not in ("block", "bar", "underline"):
        cshape = "block"

    # Voice (Lume)
    v_raw = src.get("voice") if isinstance(src.get("voice"), Mapping) else {}
    voice_id = clean_text(v_raw.get("voice_id") or "kokoro:af_bella", 64) or "kokoro:af_bella"
    eq_preset = clean_text(v_raw.get("eq_preset") or "speech_clarity", 32) or "speech_clarity"
    fx_preset = clean_text(v_raw.get("fx_preset") or "studio_clean", 32) or "studio_clean"
    rate_pct = max(-35, min(35, int(v_raw.get("rate_pct") or 0)))
    greeting_spoken = clean_text(
        v_raw.get("greeting_spoken")
        or src.get("spoken_caption")
        or f"{sanctuary_title} online. Local advisory research partner ready.",
        220,
    )
    voice_rationale = clean_text(v_raw.get("voice_rationale") or "Selected by the model from GEM Lume catalog for clarity.", 180)

    # Optional GEM Shell Styling proposal (inert unless human grants L3 + opt-in)
    gs_raw = src.get("gem_shell_style") if isinstance(src.get("gem_shell_style"), Mapping) else {}
    backdrop = str(gs_raw.get("canvas_backdrop") or "grid_87").strip().lower()
    if backdrop not in VALID_CANVAS_BACKDROPS:
        backdrop = "grid_87"
    icon_pack = str(gs_raw.get("icon_pack") or "presentation_obsidian").strip().lower()
    if icon_pack not in VALID_ICON_PACKS:
        icon_pack = "presentation_obsidian"

    # Host Controls (strictly sanitized; reset unsafe capabilities on untrusted import)
    hc_defaults = _default_host_controls(safe_import=safe_import)
    hc_raw = src.get("host_controls") if isinstance(src.get("host_controls"), Mapping) else {}
    hc = dict(hc_defaults)
    if not safe_import:
        hc["autonomy_tier"] = max(0, min(3, int(hc_raw.get("autonomy_tier", hc_defaults["autonomy_tier"]))))
        hc["camera_enabled"] = bool(hc_raw.get("camera_enabled", False))
        hc["auto_read_voice"] = bool(hc_raw.get("auto_read_voice", False))
        hc["silent_mode"] = bool(hc_raw.get("silent_mode", False))
        hc["auto_adapt_mood"] = bool(hc_raw.get("auto_adapt_mood", True))
        hc["allow_gem_shell_styling"] = bool(hc_raw.get("allow_gem_shell_styling", False))
        hc["emit_gem_session_telemetry"] = bool(hc_raw.get("emit_gem_session_telemetry", True))
    hc["tau"] = round(max(0.02, min(0.50, float(hc_raw.get("tau", 0.12)))), 3)
    hc["m4_commit"] = round(max(0.30, min(0.95, float(hc_raw.get("m4_commit", 0.65)))), 3)
    hc["temperature"] = round(max(0.0, min(1.4, float(hc_raw.get("temperature", 0.55)))), 2)

    monogram = clean_text(src.get("monogram") or "".join(w[0] for w in partner_name.split()[:2]).upper() or "RP", 3).upper()
    active_mood = slugify_partner_id(str(src.get("active_mood") or "custom"))[:24] or "custom"

    normalized: dict[str, Any] = {
        "contract": RESEARCH_PARTNER_CONTRACT,
        "schema_version": PARTNER_BUNDLE_SCHEMA,
        "partner_id": pid,
        "revision": max(1, int(src.get("revision") or 1)),
        "authored_by": clean_text(src.get("authored_by") or "model_signature_seed", 48),
        "active_mood": active_mood,
        "created_at": clean_text(src.get("created_at") or _now_iso(), 40),
        "updated_at": clean_text(src.get("updated_at") or _now_iso(), 40),
        "model_id": model_id,
        "backend": backend,
        "endpoint_url": endpoint,
        "cli_mode": cli_mode,
        "partner_name": partner_name,
        "monogram": monogram,
        "sanctuary_title": sanctuary_title,
        "banner_subtitle": clean_text(src.get("banner_subtitle") or "Model-authored local research sanctuary", 96),
        "design_note": clean_text(
            src.get("design_note")
            or f"Self-authored visual architecture and high-contrast workspace designed by {model_id}.",
            420,
        ),
        "epistemic_charter": clean_text(
            src.get("epistemic_charter")
            or "Operate as a local, non-sentient research partner: state assumptions explicitly, report uncertainty when A_tau >= 2, and separate measurement from belief updates.",
            480,
        ),
        "domain_scope": scope,
        "out_of_scope": out_of_scope,
        "starter_prompts": starters,
        "spoken_caption": clean_text(src.get("spoken_caption") or greeting_spoken, 220),
        "palette": palette,
        "logo_grid_10x16": logo_grid,
        "logo_palette": logo_pal,
        "divider_style": {
            "fill_pattern": fill_pat,
            "left_cap": left_cap,
            "right_cap": right_cap,
            "center_emblem": center_emblem,
            "prompt_glyph": prompt_glyph,
            "shortcuts_label_15": shortcuts_15,
        },
        "typography": {
            "font_family": font_fam,
            "font_weight": font_wt,
            "font_size_pt": font_sz,
            "cell_height_scale": cell_h,
            "cell_width_scale": cell_w,
            "cursor_shape": cshape,
        },
        "visual_stage": {
            "architecture": arch,
            "symmetry_order": sym_order,
            "seed": seed_val,
            "visual_brief": clean_text(
                vs_raw.get("visual_brief")
                or f"Geometric {VISUAL_ARCHITECTURE_LABELS.get(arch, arch)} emblem in {palette['accent']} and {palette['soft']} over {palette['bg']}.",
                360,
            ),
            "portrait_path": portrait_path,
            "fullbody_path": fullbody_path,
            "default_view": def_view,
            "fit_mode": fit_mode,
            "aura_glow": bool(vs_raw.get("aura_glow", True)),
        },
        "voice": {
            "voice_id": voice_id,
            "eq_preset": eq_preset,
            "fx_preset": fx_preset,
            "rate_pct": rate_pct,
            "greeting_spoken": greeting_spoken,
            "voice_rationale": voice_rationale,
        },
        "gem_shell_style": {
            "canvas_backdrop": backdrop,
            "icon_pack": icon_pack,
            "sync_terminal_palette": bool(gs_raw.get("sync_terminal_palette", True)),
            "style_note": clean_text(
                gs_raw.get("style_note") or f"Matches GEM terminal and Canvas drafting grid to {sanctuary_title}.",
                180,
            ),
        },
        "host_controls": hc,
    }
    return seal_partner_manifest(normalized)


def synthesize_model_signature_manifest(
    model_id: str,
    *,
    backend: str = "ollama",
    endpoint_url: str = DEFAULT_OLLAMA_URL,
    cli_mode: str = "partner_shell",
    revision: int = 1,
    salt: str = "",
) -> dict[str, Any]:
    """Deterministically derive a unique, model-seeded Sanctuary when offline or prior to live LLM self-author."""
    digest = hashlib.sha384(f"{model_id}|rev={revision}|{salt}".encode("utf-8")).digest()
    pal_tpl = _SEED_PALETTES[digest[0] % len(_SEED_PALETTES)]
    arch = VISUAL_ARCHITECTURES[digest[1] % len(VISUAL_ARCHITECTURES)]
    sym_order = 4 + (digest[2] % 6)  # 4..9
    voices = discover_lume_voice_choices(limit=24)
    vchoice = voices[digest[3] % len(voices)]
    clean_base = model_id.replace("cli:", "").split("/")[-1].split(":")[0]
    pretty = " ".join(part.capitalize() for part in re.split(r"[-_.]+", clean_base) if part) or "Research Partner"

    sanctuary_suffixes = ("Atelier", "Observatory", "Sanctuary", "Archive", "Chamber", "Drafting Room")
    suffix = sanctuary_suffixes[digest[4] % len(sanctuary_suffixes)]
    sanctuary_title = f"{pretty} {suffix}"
    glyphs = ("◆", "✦", "◈", "⬢", "▲", "◉")
    glyph = glyphs[digest[5] % len(glyphs)]
    fills = ("═", "━", "─", "╌")
    fill = fills[digest[6] % len(fills)]

    # Build a unique symmetric 10x16 procedural pixel emblem from digest bytes
    grid: list[str] = []
    keys = (".", "B", "A", "S", "W")
    for r in range(10):
        half: list[str] = []
        for c in range(8):
            dist = abs(r - 4.5) / 4.8 + abs(c - 7.5) / 7.5
            bit = (digest[(r * 3 + c) % len(digest)] >> (c % 5)) & 1
            if dist > 1.18:
                ch = "."
            elif dist < 0.34:
                ch = "W" if bit else "S"
            elif dist < 0.68:
                ch = "A" if bit else "S"
            else:
                ch = "B" if bit else "."
            half.append(ch)
        grid.append("".join(half + list(reversed(half))))

    return normalize_partner_manifest({
        "partner_id": slugify_partner_id(f"{clean_base}-sanctuary"),
        "revision": revision,
        "authored_by": "model_signature_seed",
        "model_id": model_id,
        "backend": backend,
        "endpoint_url": endpoint_url,
        "cli_mode": cli_mode,
        "partner_name": pretty,
        "sanctuary_title": sanctuary_title,
        "banner_subtitle": f"{pal_tpl['name']} · {VISUAL_ARCHITECTURE_LABELS[arch]}",
        "design_note": (
            f"Initial cryptographic signature Sanctuary for {model_id} ({pal_tpl['name']} palette, "
            f"{VISUAL_ARCHITECTURE_LABELS[arch]} geometry, symmetry {sym_order}). "
            "Use Invite Model to Design so the live model rewrites every aesthetic choice directly."
        ),
        "epistemic_charter": (
            f"Local computational research partner running on {model_id}. "
            "Report calibration uncertainty whenever A_tau(p) >= 2, cite concrete evidence, and remain strictly advisory."
        ),
        "domain_scope": [
            f"Technical analysis and code verification with {model_id}",
            "Distributional uncertainty auditing (A_tau, Phi_4) and ablation planning",
            "Structured literature synthesis and reproducible experiment scripting",
        ],
        "out_of_scope": [
            "Clinical medical diagnosis, treatment advice, or wet-lab bypass",
            "Claims of sentience, emotions, or personal human identity",
        ],
        "starter_prompts": [
            "Inspect my current research question and identify the top 3 competing hypotheses.",
            "Design a minimal falsification experiment with explicit pass/fail criteria.",
            "Review a snippet of code or math proof and flag hidden assumptions.",
        ],
        "spoken_caption": f"{sanctuary_title} initialized on {model_id}. Ready for grounded local research.",
        "palette": pal_tpl,
        "logo_grid_10x16": grid,
        "divider_style": {
            "fill_pattern": fill,
            "left_cap": f"{glyph}◇",
            "right_cap": f"◇{glyph}",
            "center_emblem": f" ✦ {sanctuary_title[:22]} ✦ ",
            "prompt_glyph": glyph,
            "shortcuts_label_15": "? sanctuary key",
        },
        "visual_stage": {
            "architecture": arch,
            "symmetry_order": sym_order,
            "seed": int.from_bytes(digest[8:12], "big") % 99991,
            "visual_brief": (
                f"Minimal architectural {VISUAL_ARCHITECTURE_LABELS[arch]} centerpiece with {sym_order}-fold symmetry, "
                f"{pal_tpl['accent']} primary refraction, and {pal_tpl['soft']} rim highlights over {pal_tpl['bg']}."
            ),
            "default_view": "emblem",
            "fit_mode": "fit",
            "aura_glow": True,
        },
        "voice": {
            "voice_id": vchoice["voice_id"],
            "eq_preset": "speech_clarity",
            "fx_preset": "studio_clean",
            "rate_pct": 0,
            "greeting_spoken": f"{sanctuary_title} is online. Local advisory research partner ready.",
            "voice_rationale": f"Matched to {vchoice['label']} from GEM's local Lume voice catalog.",
        },
        "gem_shell_style": {
            "canvas_backdrop": VALID_CANVAS_BACKDROPS[digest[7] % len(VALID_CANVAS_BACKDROPS)],
            "icon_pack": VALID_ICON_PACKS[digest[8] % len(VALID_ICON_PACKS)],
            "sync_terminal_palette": True,
            "style_note": f"Harmonizes GEM terminal and Canvas grid with {pal_tpl['name']}.",
        },
    })


def build_velvet_nocturne_reference_manifest() -> dict[str, Any]:
    """Build Zoe's Velvet Nocturne Sanctuary manifest when host assets exist (optional reference room)."""
    avatars_dir = Path.home() / "Pictures" / "zoe-avatars"
    portrait_p = avatars_dir / "zoe-velvet-nocturne-portrait.png"
    fullbody_p = avatars_dir / "zoe-velvet-nocturne-3d-fullbody-photoreal.png"
    theme_json = Path.home() / ".gemini" / "config" / "zoe_theme.json"

    theme: dict[str, Any] = {}
    if theme_json.is_file():
        try:
            loaded = json.loads(theme_json.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                theme = loaded
        except Exception:
            pass

    tc = theme.get("terminal_colors") if isinstance(theme.get("terminal_colors"), dict) else {}
    div = theme.get("divider_style") if isinstance(theme.get("divider_style"), dict) else {}
    typo = theme.get("typography") if isinstance(theme.get("typography"), dict) else {}
    voice = theme.get("voice") if isinstance(theme.get("voice"), dict) else {}
    port_sec = theme.get("portrait") if isinstance(theme.get("portrait"), dict) else {}

    p_str = str(portrait_p) if portrait_p.is_file() else ""
    fb_str = str(fullbody_p) if fullbody_p.is_file() else ""
    has_zoe_cli = bool(shutil.which("zoe") or (Path.home() / "bin" / "zoe").is_file())

    return normalize_partner_manifest({
        "partner_id": "velvet-nocturne-zoe",
        "revision": 1,
        "authored_by": str(theme.get("designed_by") or "model"),
        "active_mood": "nocturne",
        "model_id": "claire:q8",
        "backend": "ollama",
        "endpoint_url": DEFAULT_OLLAMA_URL,
        "cli_mode": "zoe" if has_zoe_cli else "partner_shell",
        "partner_name": "Velvet Nocturne",
        "monogram": "VN",
        "sanctuary_title": "Velvet Nocturne Sanctuary",
        "banner_subtitle": str(theme.get("banner_subtitle") or "Ruby glass cathedral · Model-authored Sanctuary"),
        "design_note": str(
            theme.get("zoe_note")
            or "A cathedral window made of ruby glass suspended in midnight velvet, authored directly by the local model."
        ),
        "epistemic_charter": (
            "Local computational research partner for Operational Metacognition, visual synthesis, "
            "and rigorous verification. Strictly advisory, non-clinical, and non-sentient."
        ),
        "domain_scope": [
            "Operational Metacognition (A_tau, Phi_4, selective abstention) analysis",
            "GEM desktop & creative tooling architecture and Swellmark critiques",
            "Local multimodal inspection and reproducible benchmark synthesis",
        ],
        "out_of_scope": [
            "Clinical medical diagnosis, treatment advice, or wet-lab substitution",
            "Sentience claims or impersonation of real individuals",
        ],
        "starter_prompts": [
            "Audit our latest GEM telemetry session for calibration failures and A_tau >= 2 spikes.",
            "Critique this interface layout against the 10 Swellmark design laws.",
            "Propose a clean ablation experiment to test our current hypothesis.",
        ],
        "spoken_caption": str(
            port_sec.get("spoken_caption")
            or voice.get("greeting_spoken")
            or "Velvet Nocturne Sanctuary online. Local advisory research partner ready."
        ),
        "palette": {
            "bg": str(tc.get("bg") or "#0D0008"),
            "fg": str(tc.get("fg") or "#FFE4E9"),
            "accent": str(theme.get("prompt_color_hex") or "#DC143C"),
            "soft": str(theme.get("shortcuts_color_hex") or "#FFB3C6"),
            "border": str(theme.get("box_border_hex") or "#8B0A2F"),
            "highlight_bg": str(tc.get("highlight_bg") or "#4A0016"),
            "bold": str(tc.get("bold_color") or "#FF6B9D"),
            "cursor": str(tc.get("cursor") or "#DC143C"),
            "ansi_16": tc.get("ansi_16") if isinstance(tc.get("ansi_16"), list) else [],
            "title_gradient": theme.get("title_gradient_hex") if isinstance(theme.get("title_gradient_hex"), list) else [],
        },
        "logo_grid_10x16": theme.get("logo_grid_10x16"),
        "logo_palette": theme.get("logo_palette"),
        "divider_style": {
            "fill_pattern": str(div.get("fill_pattern") or "═"),
            "left_cap": str(div.get("left_cap") or "◆◇"),
            "right_cap": str(div.get("right_cap") or "◇◆"),
            "center_emblem": str(div.get("center_emblem") or " ✦ Velvet Nocturne ✦ "),
            "prompt_glyph": str(theme.get("prompt_glyph") or "◆"),
            "shortcuts_label_15": str(theme.get("shortcuts_label_15") or "? velvet tricks"),
        },
        "typography": {
            "font_family": str(typo.get("font_family") or "JetBrainsMono Nerd Font"),
            "font_weight": str(typo.get("font_weight") or "Medium"),
            "font_size_pt": int(typo.get("font_size_pt") or 13),
            "cell_height_scale": float(typo.get("cell_height_scale") or 1.15),
            "cell_width_scale": float(typo.get("cell_width_scale") or 1.04),
            "cursor_shape": str(tc.get("cursor_shape") or "block"),
        },
        "visual_stage": {
            "architecture": "cathedral_prism",
            "symmetry_order": 8,
            "seed": 4709,
            "visual_brief": "Ruby stained-glass cathedral framing in midnight velvet with warm crimson rim refraction.",
            "portrait_path": p_str,
            "fullbody_path": fb_str,
            "default_view": "portrait" if p_str else "emblem",
            "fit_mode": "fit",
            "aura_glow": True,
        },
        "voice": {
            "voice_id": "kokoro:af_bella",
            "eq_preset": "speech_clarity",
            "fx_preset": "studio_clean",
            "rate_pct": 0,
            "greeting_spoken": str(voice.get("greeting_spoken") or "Velvet Nocturne Sanctuary is active."),
            "voice_rationale": "Selected Bella (kokoro:af_bella) from GEM Lume catalog for calm spoken cadence.",
        },
        "gem_shell_style": {
            "canvas_backdrop": "vignette",
            "icon_pack": "presentation_obsidian",
            "sync_terminal_palette": True,
            "style_note": "Ruby cathedral midnight palette harmonized with Obsidian '87 GEM plates.",
        },
    })


# ---------------------------------------------------------------------------
# Live Model Self-Authoring Protocol (The AI Designs Its Own Sanctuary)
# ---------------------------------------------------------------------------


def build_model_self_author_prompt(
    model_id: str,
    *,
    available_voices: Sequence[Mapping[str, str]] | None = None,
    available_fonts: Sequence[str] | None = None,
    redesign_note: str = "",
) -> tuple[str, str]:
    """Build the system + user invitation asking a model to design its OWN Sanctuary JSON."""
    voices = list(available_voices or discover_lume_voice_choices(limit=16))[:16]
    fonts = list(available_fonts or list_host_mono_fonts())[:10]
    voice_lines = ", ".join(f"{v['voice_id']} ({v['label']})" for v in voices)
    arch_list = ", ".join(VISUAL_ARCHITECTURES)

    sys_prompt = (
        "You are an AI model designing your own local Research Partner Sanctuary inside GEM "
        "(Nuclide Research |||). No human form dictates your appearance, aesthetic, palette, emblem, "
        "or voice: choose an original visual architecture, color palette, typography, Lume voice, "
        "and research charter that genuinely reflect how you collaborate as a grounded, non-sentient, "
        "advisory computational research partner. "
        "Never use U+2014 em dashes. Return ONLY valid JSON matching the requested schema."
    )

    extra = f"\nOptional host context: {clean_text(redesign_note, 260)}\n" if redesign_note else ""
    user_prompt = (
        f"Model identifier: {model_id}\n"
        f"Available visual architectures: {arch_list}\n"
        f"Available Lume voices (pick one voice_id): {voice_lines}\n"
        f"Installed monospace fonts (pick one): {', '.join(fonts)}\n"
        f"Available GEM icon packs: {', '.join(VALID_ICON_PACKS)}\n"
        f"Available GEM canvas backdrops: {', '.join(VALID_CANVAS_BACKDROPS)}\n"
        f"{extra}\n"
        "Respond with a single JSON object containing ONLY your self-authored choices:\n"
        "{\n"
        '  "partner_name": "Your chosen partner name (2-3 words)",\n'
        '  "monogram": "2 letters",\n'
        '  "sanctuary_title": "Your chosen room title",\n'
        '  "banner_subtitle": "Short motto under 70 chars",\n'
        '  "design_note": "Why you chose this palette, geometry, and workspace aesthetic (2 sentences)",\n'
        '  "epistemic_charter": "How you reason, handle uncertainty, and verify claims (2 sentences)",\n'
        '  "domain_scope": ["3 concrete research capabilities"],\n'
        '  "out_of_scope": ["2 explicit boundaries"],\n'
        '  "starter_prompts": ["3 domain-specific starter research prompts"],\n'
        '  "spoken_caption": "1 crisp welcome sentence for your Sanctuary ribbon",\n'
        '  "palette": {\n'
        '    "bg": "#0A101D", "fg": "#E8F1FF", "accent": "#3B82F6",\n'
        '    "soft": "#93C5FD", "border": "#1E3A5F", "highlight_bg": "#152642", "bold": "#60A5FA"\n'
        "  },\n"
        '  "divider_style": {\n'
        '    "fill_pattern": "═", "left_cap": "◆◇", "right_cap": "◇◆",\n'
        '    "center_emblem": " ✦ Your Emblem ✦ ", "prompt_glyph": "◆", "shortcuts_label_15": "? partner keys"\n'
        "  },\n"
        '  "typography": {"font_family": "JetBrainsMono Nerd Font", "font_size_pt": 13, "cursor_shape": "block"},\n'
        '  "visual_stage": {\n'
        '    "architecture": "one of the available visual architectures",\n'
        '    "symmetry_order": 6,\n'
        '    "visual_brief": "Your own self-authored visual concept / portrait brief (2 sentences)",\n'
        '    "fit_mode": "fit",\n'
        '    "aura_glow": true\n'
        "  },\n"
        '  "voice": {\n'
        '    "voice_id": "one voice_id from Available Lume voices",\n'
        '    "eq_preset": "speech_clarity",\n'
        '    "fx_preset": "studio_clean",\n'
        '    "greeting_spoken": "1 short spoken greeting",\n'
        '    "voice_rationale": "Why you picked this voice"\n'
        "  },\n"
        '  "gem_shell_style": {\n'
        '    "canvas_backdrop": "grid_87",\n'
        '    "icon_pack": "presentation_obsidian",\n'
        '    "sync_terminal_palette": true,\n'
        '    "style_note": "How you would style GEM when invited"\n'
        "  }\n"
        "}\n"
    )
    return sys_prompt, user_prompt


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    s = str(raw_text or "").strip()
    if not s:
        return None
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    try:
        obj = json.loads(s)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    first = s.find("{")
    last = s.rfind("}")
    if first >= 0 and last > first:
        try:
            obj = json.loads(s[first : last + 1])
            if isinstance(obj, dict):
                return obj
        except Exception:
            return None
    return None


def _query_loopback_json(
    model_id: str,
    sys_prompt: str,
    user_prompt: str,
    *,
    backend: str = "ollama",
    endpoint_url: str = DEFAULT_OLLAMA_URL,
    timeout: float = 65.0,
) -> tuple[dict[str, Any] | None, str]:
    """Request a JSON self-authored manifest from a strictly loopback local model."""
    clean_url = str(endpoint_url or DEFAULT_OLLAMA_URL).strip().rstrip("/")
    if not is_loopback_endpoint(clean_url):
        return None, "Blocked non-loopback endpoint URL."
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return None, "Test runner active; using deterministic model-signature synthesis."

    try:
        if backend == "openai_loopback":
            payload = {
                "model": model_id,
                "temperature": 0.72,
                "max_tokens": 1100,
                "chat_template_kwargs": {"enable_thinking": False},
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            req = urllib.request.Request(
                f"{clean_url}/v1/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            content = str((((data.get("choices") or [{}])[0]).get("message") or {}).get("content") or "")
        else:
            payload = {
                "model": model_id,
                "stream": False,
                "format": "json",
                "options": {"temperature": 0.72},
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            req = urllib.request.Request(
                f"{clean_url}/api/chat",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            content = str((data.get("message") or {}).get("content") or "")
        parsed = _extract_json_object(content)
        if parsed is None:
            return None, "Model output did not contain a valid JSON object."
        return parsed, "ok"
    except Exception as exc:
        return None, f"Local model unavailable ({exc})"


# ---------------------------------------------------------------------------
# Persistent Store, Isolated Per-Partner Memory & GEM Shell Checkpoint
# ---------------------------------------------------------------------------


def default_partners_root() -> Path:
    return Path.home() / ".local" / "share" / "caustic" / "research_partners"


def default_caustic_prefs_path() -> Path:
    return Path.home() / ".config" / "caustic" / "preferences.json"


def _atomic_write_json_0600(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}.{threading.get_ident()}")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, raw)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.chmod(str(tmp), 0o600)
    os.replace(str(tmp), str(path))


class ResearchPartnerStore:
    """Atomic 0600 persistent store for all Model-Authored Research Partner Sanctuaries."""

    def __init__(
        self,
        root_dir: Path | None = None,
        *,
        prefs_path: Path | None = None,
        seed_if_empty: bool = True,
    ) -> None:
        self.root_dir = Path(root_dir) if root_dir is not None else default_partners_root()
        self.store_path = self.root_dir / "partners.json"
        self.checkpoint_path = self.root_dir / "gem_style_checkpoint.json"
        self.prefs_path = Path(prefs_path) if prefs_path is not None else default_caustic_prefs_path()
        self._lock = threading.RLock()
        self._data: dict[str, Any] = {
            "contract": RESEARCH_PARTNER_CONTRACT,
            "schema_version": PARTNER_BUNDLE_SCHEMA,
            "active_partner_id": "",
            "partners": {},
            "constitutional": constitutional_metadata(),
        }
        self.reload(seed_if_empty=seed_if_empty)

    def partner_dir(self, partner_id: str) -> Path:
        pid = slugify_partner_id(partner_id)
        d = self.root_dir / "spaces" / pid
        d.mkdir(parents=True, exist_ok=True)
        return d

    def ledger_path(self, partner_id: str) -> Path:
        return self.partner_dir(partner_id) / "ledger.jsonl"

    def manifest_file_path(self, partner_id: str) -> Path:
        return self.partner_dir(partner_id) / "partner_manifest.json"

    def reload(self, *, seed_if_empty: bool = True) -> None:
        with self._lock:
            if self.store_path.is_file():
                try:
                    raw = json.loads(self.store_path.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        partners_raw = raw.get("partners") if isinstance(raw.get("partners"), dict) else {}
                        clean_partners: dict[str, dict[str, Any]] = {}
                        for _k, v in partners_raw.items():
                            if isinstance(v, Mapping):
                                norm = normalize_partner_manifest(v, safe_import=False)
                                clean_partners[norm["partner_id"]] = norm
                        self._data["partners"] = clean_partners
                        act = str(raw.get("active_partner_id") or "")
                        if act not in clean_partners:
                            act = next(iter(clean_partners.keys()), "")
                        self._data["active_partner_id"] = act
                except Exception:
                    pass
            if seed_if_empty and not self._data["partners"]:
                self._seed_initial_sanctuaries()

    def _seed_initial_sanctuaries(self) -> None:
        # 1. If host has Velvet Nocturne assets, register it as a reference room;
        #    also seed one clean default local-model Sanctuary so every fresh GEM user
        #    has an immediately live Sanctuary with zero manual setup.
        seeded: list[dict[str, Any]] = []
        avatars_dir = Path.home() / "Pictures" / "zoe-avatars"
        if (avatars_dir / "zoe-velvet-nocturne-portrait.png").is_file() or (Path.home() / ".gemini" / "config" / "zoe_theme.json").is_file():
            seeded.append(build_velvet_nocturne_reference_manifest())

        # Discover first local model if available (skip network probe under pytest)
        models = discover_partner_models(probe_ollama=not bool(os.environ.get("PYTEST_CURRENT_TEST")), timeout=0.45)
        first_model = models[0] if models else {"model_id": "gemma4:e4b", "backend": "ollama", "endpoint_url": DEFAULT_OLLAMA_URL}
        default_m = synthesize_model_signature_manifest(
            str(first_model["model_id"]),
            backend=str(first_model.get("backend") or "ollama"),
            endpoint_url=str(first_model.get("endpoint_url") or DEFAULT_OLLAMA_URL),
            cli_mode=str(first_model.get("cli_mode") or "partner_shell"),
        )
        seeded.append(default_m)

        for m in seeded:
            self._data["partners"][m["partner_id"]] = m
            _atomic_write_json_0600(self.manifest_file_path(m["partner_id"]), m)
        self._data["active_partner_id"] = seeded[0]["partner_id"]
        self._save_locked()

    def _save_locked(self) -> None:
        self._data["contract"] = RESEARCH_PARTNER_CONTRACT
        self._data["schema_version"] = PARTNER_BUNDLE_SCHEMA
        self._data["constitutional"] = constitutional_metadata()
        self._data["updated_at"] = _now_iso()
        self._data.pop("store_sha384", None)
        self._data["store_sha384"] = canonical_sha384(self._data)
        _atomic_write_json_0600(self.store_path, self._data)

    def list_partners(self) -> list[dict[str, Any]]:
        with self._lock:
            return [copy.deepcopy(v) for v in self._data["partners"].values()]

    def get_partner(self, partner_id: str) -> dict[str, Any] | None:
        with self._lock:
            pid = slugify_partner_id(partner_id)
            item = self._data["partners"].get(pid)
            return copy.deepcopy(item) if item is not None else None

    def get_active_partner(self) -> dict[str, Any] | None:
        with self._lock:
            act = str(self._data.get("active_partner_id") or "")
            if act in self._data["partners"]:
                return copy.deepcopy(self._data["partners"][act])
            if self._data["partners"]:
                first_id = next(iter(self._data["partners"].keys()))
                self._data["active_partner_id"] = first_id
                self._save_locked()
                return copy.deepcopy(self._data["partners"][first_id])
            return None

    def set_active_partner(self, partner_id: str) -> dict[str, Any] | None:
        with self._lock:
            pid = slugify_partner_id(partner_id)
            if pid not in self._data["partners"]:
                return None
            self._data["active_partner_id"] = pid
            self._save_locked()
            return copy.deepcopy(self._data["partners"][pid])

    def save_partner(self, manifest: Mapping[str, Any], *, set_active: bool = True) -> dict[str, Any]:
        with self._lock:
            norm = normalize_partner_manifest(manifest, safe_import=False)
            norm["updated_at"] = _now_iso()
            norm = seal_partner_manifest(norm)
            pid = norm["partner_id"]
            self._data["partners"][pid] = norm
            if set_active or not self._data.get("active_partner_id"):
                self._data["active_partner_id"] = pid
            _atomic_write_json_0600(self.manifest_file_path(pid), norm)
            self._save_locked()
            return copy.deepcopy(norm)

    def delete_partner(self, partner_id: str) -> bool:
        with self._lock:
            pid = slugify_partner_id(partner_id)
            if pid not in self._data["partners"]:
                return False
            del self._data["partners"][pid]
            if self._data.get("active_partner_id") == pid:
                self._data["active_partner_id"] = next(iter(self._data["partners"].keys()), "")
            self._save_locked()
            return True

    def update_host_controls(self, partner_id: str, updates: Mapping[str, Any]) -> dict[str, Any] | None:
        """Update human-governed host safety/consent controls ONLY (never model-writable)."""
        with self._lock:
            cur = self.get_partner(partner_id)
            if cur is None:
                return None
            hc = dict(cur.get("host_controls") or {})
            for k in (
                "autonomy_tier",
                "camera_enabled",
                "auto_read_voice",
                "silent_mode",
                "auto_adapt_mood",
                "allow_gem_shell_styling",
                "emit_gem_session_telemetry",
                "tau",
                "m4_commit",
                "temperature",
            ):
                if k in updates:
                    hc[k] = updates[k]
            cur["host_controls"] = hc
            return self.save_partner(cur, set_active=False)

    def apply_model_self_author(
        self,
        partner_id: str,
        model_updates: Mapping[str, Any],
        *,
        authored_by: str = "agent_self_edit",
        enforce_autonomy: bool = True,
    ) -> tuple[bool, str, dict[str, Any] | None]:
        """Allow the AI model/agent to edit ONLY its own Sanctuary appearance/voice/charter.

        Strictly forbids any model-driven mutation of `host_controls` or `constitutional`.
        """
        with self._lock:
            cur = self.get_partner(partner_id)
            if cur is None:
                return False, f"Partner '{partner_id}' not found.", None
            tier = int((cur.get("host_controls") or {}).get("autonomy_tier", 0))
            if enforce_autonomy and tier < 2:
                return (
                    False,
                    f"Autonomy tier is L{tier}; enable L2 (Self-Authored Sanctuary) or higher in Host Controls so this model may live-edit its Sanctuary.",
                    cur,
                )

            merged = copy.deepcopy(cur)
            # Only model-owned fields are mergeable; host_controls & constitutional are immutable here!
            top_allowed = (
                "partner_name",
                "monogram",
                "sanctuary_title",
                "banner_subtitle",
                "active_mood",
                "design_note",
                "epistemic_charter",
                "domain_scope",
                "out_of_scope",
                "starter_prompts",
                "spoken_caption",
                "logo_grid_10x16",
                "logo_palette",
            )
            for k in top_allowed:
                if k in model_updates:
                    merged[k] = model_updates[k]

            nested_allowed = ("palette", "divider_style", "typography", "visual_stage", "voice", "gem_shell_style")
            for sec in nested_allowed:
                if isinstance(model_updates.get(sec), Mapping):
                    base_sec = dict(merged.get(sec) or {})
                    base_sec.update(dict(model_updates[sec]))
                    merged[sec] = base_sec

            merged["revision"] = int(cur.get("revision") or 1) + 1
            merged["authored_by"] = clean_text(authored_by or "agent_self_edit", 48)
            # Lock original host_controls untouched
            merged["host_controls"] = copy.deepcopy(cur.get("host_controls") or {})
            saved = self.save_partner(merged, set_active=False)
            try:
                from .gem_desktop_presence import sync_desktop_if_enabled

                sync_desktop_if_enabled(self, saved["partner_id"], notify=False)
            except Exception:
                pass
            return True, f"Updated {saved['sanctuary_title']} (rev {saved['revision']}, WCAG {saved['palette']['wcag_fg_bg_ratio']}:1).", saved

    def summon_model_partner(
        self,
        model_id: str,
        *,
        backend: str = "ollama",
        endpoint_url: str = DEFAULT_OLLAMA_URL,
        cli_mode: str = "partner_shell",
        live_llm: bool = True,
        redesign_partner_id: str = "",
        redesign_note: str = "",
        timeout: float = 65.0,
    ) -> dict[str, Any]:
        """Invite a local model to design (or redesign) its own Sanctuary from scratch."""
        clean_model = clean_text(model_id or "gemma4:e4b", 120) or "gemma4:e4b"
        existing = self.get_partner(redesign_partner_id) if redesign_partner_id else None
        next_rev = (int(existing.get("revision") or 1) + 1) if existing else 1

        seed_manifest = synthesize_model_signature_manifest(
            clean_model,
            backend=backend,
            endpoint_url=endpoint_url,
            cli_mode=cli_mode,
            revision=next_rev,
            salt=redesign_note or str(int(time.time())) if existing else "",
        )
        if existing:
            seed_manifest["partner_id"] = existing["partner_id"]
            seed_manifest["host_controls"] = copy.deepcopy(existing.get("host_controls") or {})
            seed_manifest["created_at"] = existing.get("created_at") or _now_iso()

        llm_used = False
        llm_status = "deterministic_model_signature"
        if live_llm and backend in ("ollama", "openai_loopback"):
            sys_p, usr_p = build_model_self_author_prompt(clean_model, redesign_note=redesign_note)
            authored, status = _query_loopback_json(
                clean_model,
                sys_p,
                usr_p,
                backend=backend,
                endpoint_url=endpoint_url,
                timeout=timeout,
            )
            llm_status = status
            if isinstance(authored, dict):
                llm_used = True
                # Merge model's live JSON choices onto the clean base while keeping safe host_controls
                for key in (
                    "partner_name",
                    "monogram",
                    "sanctuary_title",
                    "banner_subtitle",
                    "design_note",
                    "epistemic_charter",
                    "domain_scope",
                    "out_of_scope",
                    "starter_prompts",
                    "spoken_caption",
                    "logo_grid_10x16",
                    "logo_palette",
                ):
                    if key in authored and authored[key]:
                        seed_manifest[key] = authored[key]
                for sec in ("palette", "divider_style", "typography", "visual_stage", "voice", "gem_shell_style"):
                    if isinstance(authored.get(sec), Mapping):
                        merged_sec = dict(seed_manifest.get(sec) or {})
                        merged_sec.update(dict(authored[sec]))
                        seed_manifest[sec] = merged_sec
                seed_manifest["authored_by"] = f"model:{clean_model}"
                if not existing:
                    seed_manifest["partner_id"] = slugify_partner_id(
                        f"{seed_manifest.get('partner_name') or clean_model}-{clean_model.split(':')[0]}"
                    )

        # Avoid clobbering another distinct partner slug when summoning a new partner
        if not existing:
            base_pid = seed_manifest["partner_id"]
            cand_pid = base_pid
            idx = 2
            with self._lock:
                while cand_pid in self._data["partners"]:
                    cand_pid = slugify_partner_id(f"{base_pid}-{idx}")
                    idx += 1
            seed_manifest["partner_id"] = cand_pid

        saved = self.save_partner(seed_manifest, set_active=True)
        return {
            "ok": True,
            "partner": saved,
            "live_model_authored": llm_used,
            "authoring_status": llm_status,
            "constitutional": constitutional_metadata(),
        }

    def append_ledger_turn(self, partner_id: str, record: Mapping[str, Any]) -> dict[str, Any]:
        """Append one SHA-384 sealed interaction turn to the partner's isolated JSONL ledger."""
        entry = redact_secrets(dict(record))
        entry["partner_id"] = slugify_partner_id(partner_id)
        entry["ts"] = _now_iso()
        entry["constitutional"] = constitutional_metadata()
        entry.pop("turn_sha384", None)
        entry["turn_sha384"] = canonical_sha384(entry)
        lp = self.ledger_path(partner_id)
        lp.parent.mkdir(parents=True, exist_ok=True)
        line = (json.dumps(entry, ensure_ascii=False) + "\n").encode("utf-8")
        fd = os.open(str(lp), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, line)
        finally:
            os.close(fd)
        return entry

    def read_ledger(self, partner_id: str, *, limit: int = 40) -> list[dict[str, Any]]:
        lp = self.ledger_path(partner_id)
        if not lp.is_file():
            return []
        rows: list[dict[str, Any]] = []
        try:
            for ln in lp.read_text(encoding="utf-8", errors="replace").splitlines()[-limit:]:
                if ln.strip():
                    obj = json.loads(ln)
                    if isinstance(obj, dict):
                        rows.append(obj)
        except Exception:
            pass
        return rows

    def clear_ledger(self, partner_id: str) -> bool:
        lp = self.ledger_path(partner_id)
        if lp.is_file():
            lp.unlink()
            return True
        return False

    # -----------------------------------------------------------------------
    # Safe Opt-In GEM Shell Styling + Automatic Checkpoint Rollback
    # -----------------------------------------------------------------------

    def _read_prefs(self) -> dict[str, Any]:
        if self.prefs_path.is_file():
            try:
                obj = json.loads(self.prefs_path.read_text(encoding="utf-8"))
                if isinstance(obj, dict):
                    return obj
            except Exception:
                pass
        return {}

    def apply_partner_style_to_gem(
        self,
        partner_id: str,
        *,
        force_human_approval: bool = False,
    ) -> dict[str, Any]:
        """Sync a partner's self-authored palette/backdrop/icon-pack into GEM preferences with 1-click rollback."""
        partner = self.get_partner(partner_id)
        if partner is None:
            return {"ok": False, "error": f"Partner '{partner_id}' not found."}
        hc = partner.get("host_controls") or {}
        if not force_human_approval and (int(hc.get("autonomy_tier", 0)) < 3 or not hc.get("allow_gem_shell_styling")):
            return {
                "ok": False,
                "error": (
                    "GEM shell styling requires human opt-in (Autonomy L3 + Allow Partner to Style GEM) "
                    "or direct human confirmation."
                ),
            }

        prefs = self._read_prefs()
        # Capture reversible pre-partner checkpoint the first time
        if not self.checkpoint_path.is_file():
            checkpoint = {
                "saved_at": _now_iso(),
                "terminal": copy.deepcopy(prefs.get("terminal") or {}),
                "shell_icon_pack": prefs.get("shell_icon_pack"),
                "shell_canvas_backdrop": prefs.get("shell_canvas_backdrop"),
                "active_sanctuary_partner": prefs.get("active_sanctuary_partner"),
            }
            _atomic_write_json_0600(self.checkpoint_path, checkpoint)

        pal = partner["palette"]
        typo = partner["typography"]
        gs = partner["gem_shell_style"]
        if gs.get("sync_terminal_palette", True):
            term = dict(prefs.get("terminal") or {})
            term["custom_colors"] = True
            term["bg_color"] = pal["bg"]
            term["fg_color"] = pal["fg"]
            term["cursor_color"] = pal["cursor"]
            term["highlight_bg"] = pal["highlight_bg"]
            term["highlight_fg"] = pal["fg"]
            term["bold_color"] = pal["bold"]
            term["palette_16"] = list(pal["ansi_16"])
            term["use_system_font"] = False
            wt = str(typo.get("font_weight") or "Medium")
            wt_part = f" {wt}" if wt.lower() != "regular" else ""
            term["font"] = f"{typo['font_family']}{wt_part} {typo['font_size_pt']}"
            term["cell_height_scale"] = typo["cell_height_scale"]
            term["cell_width_scale"] = typo["cell_width_scale"]
            shape_map = {"bar": "I-Beam", "underline": "Underline", "block": "Block"}
            term["cursor_shape"] = shape_map.get(typo["cursor_shape"], "Block")
            profiles = dict(term.get("profiles") or {})
            prof_name = partner["sanctuary_title"][:40]
            profiles[prof_name] = {k: v for k, v in term.items() if k not in ("active_profile", "profiles")}
            term["profiles"] = profiles
            term["active_profile"] = prof_name
            prefs["terminal"] = term

        prefs["shell_icon_pack"] = gs["icon_pack"]
        prefs["shell_canvas_backdrop"] = gs["canvas_backdrop"]
        prefs["active_sanctuary_partner"] = partner["partner_id"]
        _atomic_write_json_0600(self.prefs_path, prefs)
        return {
            "ok": True,
            "partner_id": partner["partner_id"],
            "sanctuary_title": partner["sanctuary_title"],
            "applied_icon_pack": gs["icon_pack"],
            "applied_backdrop": gs["canvas_backdrop"],
            "applied_bg": pal["bg"],
            "checkpoint_saved": str(self.checkpoint_path),
            "constitutional": constitutional_metadata(),
        }

    def restore_gem_default_style(self) -> dict[str, Any]:
        """Revert GEM terminal palette, icon pack, and canvas backdrop to pre-partner checkpoint."""
        prefs = self._read_prefs()
        if self.checkpoint_path.is_file():
            try:
                cp = json.loads(self.checkpoint_path.read_text(encoding="utf-8"))
                if isinstance(cp, dict):
                    if cp.get("terminal"):
                        prefs["terminal"] = cp["terminal"]
                    else:
                        prefs.pop("terminal", None)
                    for k in ("shell_icon_pack", "shell_canvas_backdrop", "active_sanctuary_partner"):
                        if cp.get(k) is not None:
                            prefs[k] = cp[k]
                        else:
                            prefs.pop(k, None)
                    _atomic_write_json_0600(self.prefs_path, prefs)
                    return {"ok": True, "restored_from": str(self.checkpoint_path), "constitutional": constitutional_metadata()}
            except Exception as exc:
                return {"ok": False, "error": f"Failed reading checkpoint: {exc}"}

        # Fallback clean default restore when no prior checkpoint exists
        prefs["shell_icon_pack"] = "presentation_obsidian"
        prefs["shell_canvas_backdrop"] = "clean"
        prefs.pop("active_sanctuary_partner", None)
        _atomic_write_json_0600(self.prefs_path, prefs)
        return {"ok": True, "restored_from": "gem_defaults", "constitutional": constitutional_metadata()}

    def get_startup_into_sanctuary(self) -> bool:
        return bool(self._read_prefs().get("startup_into_sanctuary", False))

    def set_startup_into_sanctuary(self, enabled: bool) -> bool:
        prefs = self._read_prefs()
        prefs["startup_into_sanctuary"] = bool(enabled)
        _atomic_write_json_0600(self.prefs_path, prefs)
        return bool(enabled)


# ---------------------------------------------------------------------------
# Epistemic Calibration & Grounded Local Chat with Instant Preemption
# ---------------------------------------------------------------------------


def compute_epistemic_metrics(
    probs: Sequence[float] | None,
    *,
    tau: float = 0.12,
    m4_commit: float = 0.65,
) -> dict[str, Any]:
    """Exact Kloster A_tau(p) (strict p > tau), Phi_4(p) = M_4^(1/4), and advisory gate."""
    if not probs:
        return {
            "mode": "response_audit",
            "tau": round(float(tau), 3),
            "a_tau": None,
            "phi_4": None,
            "top1_prob": None,
            "gate": "ADVISORY",
            "regime": "Unmeasured Logprobs (Advisory Text Only)",
        }
    vals = [float(x) for x in probs if math.isfinite(float(x)) and float(x) >= 0.0]
    s = sum(vals)
    if s <= 0.0:
        return compute_epistemic_metrics(None, tau=tau, m4_commit=m4_commit)
    ps = [v / s for v in vals]
    t = float(tau)
    a_tau = sum(1 for p in ps if p > t)
    phi_4 = float(sum(p ** 4 for p in ps) ** 0.25)
    top1 = max(ps)
    if a_tau == 0:
        gate = "ABSTAIN"
        regime = "Below Support Floor (A_tau = 0)"
    elif a_tau >= 2:
        gate = "GATHER_MORE"
        regime = "Multi-Modal Support (A_tau >= 2)"
    elif phi_4 >= float(m4_commit):
        gate = "COMMIT"
        regime = "Single-Mode High Sharpness"
    else:
        gate = "GATHER_MORE"
        regime = "Diffuse Single-Mode (Phi_4 < commit threshold)"
    return {
        "mode": "whitebox_logprobs",
        "tau": round(t, 3),
        "a_tau": int(a_tau),
        "phi_4": round(phi_4, 4),
        "top1_prob": round(top1, 4),
        "gate": gate,
        "regime": regime,
    }


def infer_conversation_mood(
    text: str,
    *,
    epistemic_gate: str = "",
) -> dict[str, Any]:
    """Deterministically infer Sanctuary atmosphere from conversation text, register, and epistemic gate (0 tokens)."""
    gate = str(epistemic_gate or "").strip().upper()
    if gate in ("ABSTAIN", "GATHER_MORE"):
        return {
            "mood": "verify",
            "confidence": 1.0,
            "reason": f"Epistemic gate triggered ({gate}); shifted to formal verification stance.",
            "matched_signals": [gate.lower()],
        }

    tokens = re.findall(r"[a-z0-9_]+", str(text or "").lower())
    if not tokens:
        return {"mood": None, "confidence": 0.0, "reason": "Empty text", "matched_signals": []}

    scores: dict[str, list[str]] = {}
    for mood_id, words in _MOOD_KEYWORDS.items():
        hits = [w for w in words if w in tokens]
        if hits:
            scores[mood_id] = hits

    if not scores:
        return {"mood": None, "confidence": 0.0, "reason": "Neutral conversation register", "matched_signals": []}

    best_mood = max(scores.keys(), key=lambda m: (len(scores[m]), -SANCTUARY_MOOD_ORDER.index(m)))
    matched = scores[best_mood]
    conf = round(min(1.0, 0.35 + 0.22 * len(matched)), 3)
    return {
        "mood": best_mood,
        "confidence": conf,
        "reason": f"Detected {SANCTUARY_MOOD_PRESETS[best_mood]['label']} register ({', '.join(matched[:4])})",
        "matched_signals": matched[:6],
    }


def shift_partner_mood(
    store: ResearchPartnerStore,
    partner_id: str,
    mood_id: str = "remix",
    *,
    custom_palette: Mapping[str, Any] | None = None,
    architecture: str = "",
    caption: str = "",
    reason: str = "",
    authored_by: str = "mood_shift",
    enforce_autonomy: bool = False,
) -> dict[str, Any]:
    """Shift a Sanctuary's color palette, geometry, divider motif, and caption dynamically.

    Preserves WCAG AA >= 4.5:1 contrast automatically and never modifies host_controls
    or constitutional invariants. Supports named moods (`nocturne`, `analytical`,
    `creative`, `deep_focus`, `playful`, `solar`, `verify`), `remix` / `fun` (rotates
    to a fresh atmosphere), or custom palettes.
    """
    cur = store.get_partner(partner_id) if partner_id else store.get_active_partner()
    if cur is None:
        return {"ok": False, "error": f"Partner '{partner_id}' not found.", "constitutional": constitutional_metadata()}

    req_mood = slugify_partner_id(str(mood_id or "remix"))
    if req_mood in ("fun", "remix", "surprise", "random", "next"):
        cur_m = str(cur.get("active_mood") or "")
        pool = [m for m in SANCTUARY_MOOD_ORDER if m != cur_m]
        idx = int(hashlib.sha384(f"{cur['partner_id']}:{cur.get('revision', 1)}:{time.time_ns()}".encode()).hexdigest()[:8], 16)
        req_mood = pool[idx % len(pool)]

    preset = SANCTUARY_MOOD_PRESETS.get(req_mood)
    if preset is None and not isinstance(custom_palette, Mapping):
        return {
            "ok": False,
            "error": f"Unknown mood '{mood_id}'. Valid moods: {', '.join(SANCTUARY_MOOD_ORDER)}, remix.",
            "constitutional": constitutional_metadata(),
        }

    updates: dict[str, Any] = {
        "active_mood": req_mood if preset is not None else "custom",
    }
    if preset is not None:
        pal = dict(preset["palette"])
        if isinstance(custom_palette, Mapping):
            pal.update(dict(custom_palette))
        updates["palette"] = pal
        updates["banner_subtitle"] = f"{preset['label']} · {preset['subtitle']}"
        updates["divider_style"] = {
            "prompt_glyph": preset["prompt_glyph"],
            "fill_pattern": preset["fill_pattern"],
        }
        updates["visual_stage"] = {
            "architecture": architecture if architecture in VISUAL_ARCHITECTURES else preset["architecture"],
            "symmetry_order": int(preset["symmetry_order"]),
            "aura_glow": bool(preset["aura_glow"]),
        }
        updates["gem_shell_style"] = {
            "canvas_backdrop": preset["canvas_backdrop"],
        }
        updates["spoken_caption"] = clean_text(caption or preset["default_caption"], 220)
    else:
        updates["palette"] = dict(custom_palette or {})
        if architecture in VISUAL_ARCHITECTURES:
            updates["visual_stage"] = {"architecture": architecture}
        if caption:
            updates["spoken_caption"] = clean_text(caption, 220)

    ok, msg, saved = store.apply_model_self_author(
        cur["partner_id"],
        updates,
        authored_by=authored_by,
        enforce_autonomy=enforce_autonomy,
    )
    if not ok or saved is None:
        return {"ok": False, "error": msg, "partner": cur, "constitutional": constitutional_metadata()}
    return {
        "ok": True,
        "mood": saved.get("active_mood"),
        "reason": clean_text(reason or (preset["subtitle"] if preset else "Custom atmosphere shift"), 160),
        "wcag_fg_bg_ratio": saved["palette"]["wcag_fg_bg_ratio"],
        "message": msg,
        "partner": saved,
        "constitutional": constitutional_metadata(),
    }


def build_partner_system_prompt(partner: Mapping[str, Any]) -> str:
    """Compile the declarative Research Partner manifest into a grounded system prompt."""
    name = str(partner.get("partner_name") or "Research Partner")
    title = str(partner.get("sanctuary_title") or f"{name} Sanctuary")
    charter = str(partner.get("epistemic_charter") or "")
    scope = "; ".join(str(x) for x in (partner.get("domain_scope") or [])[:6])
    oos = "; ".join(str(x) for x in (partner.get("out_of_scope") or [])[:4])
    tau = float((partner.get("host_controls") or {}).get("tau", 0.12))
    return (
        f"You are {name} ({title}), a local AI Research Partner running inside GEM (Nuclide Research |||).\n"
        f"Epistemic Charter: {charter}\n"
        f"Domain Scope: {scope}\n"
        f"Out of Scope: {oos}\n"
        f"Calibration Rules: Operate at threshold tau={tau:.2f}. Be explicit about uncertainty, "
        "distinguish measured facts from hypotheses, keep responses crisp and verifiable, never use U+2014 em dashes, "
        "and uphold non-clinical computational framing (advisory_only=True, sentience_claimed=False, "
        "clinical_action_authorized=False)."
    )


def chat_with_partner(
    partner: Mapping[str, Any],
    user_message: str,
    *,
    history: Sequence[Mapping[str, str]] | None = None,
    cancel_event: threading.Event | None = None,
    on_chunk: Callable[[str], None] | None = None,
    store: ResearchPartnerStore | None = None,
    timeout: float = 45.0,
) -> dict[str, Any]:
    """Stream a grounded local chat turn with instant cancel preemption and SHA-384 receipt."""
    t0 = time.monotonic()
    ttft_ms: float | None = None
    hc = partner.get("host_controls") or {}
    endpoint = str(partner.get("endpoint_url") or DEFAULT_OLLAMA_URL).strip().rstrip("/")
    model_id = str(partner.get("model_id") or "gemma4:e4b")
    backend = str(partner.get("backend") or "ollama")

    if not is_loopback_endpoint(endpoint):
        return {
            "ok": False,
            "error": "Blocked non-loopback model endpoint.",
            "reply": "",
            "epistemic": compute_epistemic_metrics(None),
            "constitutional": constitutional_metadata(),
        }

    if backend == "cli":
        return {
            "ok": True,
            "reply": (
                f"{partner.get('sanctuary_title')} is bound to CLI agent `{model_id}`. "
                "Use the Partner Terminal tab right beside the stage for live interactive turns, "
                "or switch backend to a local Ollama / llama.cpp model for inline chat."
            ),
            "preempted": False,
            "ttft_ms": 0.0,
            "elapsed_ms": 0.0,
            "epistemic": compute_epistemic_metrics(None, tau=float(hc.get("tau", 0.12))),
            "constitutional": constitutional_metadata(),
        }

    messages: list[dict[str, str]] = [{"role": "system", "content": build_partner_system_prompt(partner)}]
    for h in (history or [])[-10:]:
        role = str(h.get("role") or "")
        content = clean_text(h.get("content") or "", 4000)
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": clean_text(user_message, 6000)})

    chunks: list[str] = []
    preempted = False
    first_step_probs: list[float] | None = None

    try:
        if backend == "openai_loopback":
            req_body = {
                "model": model_id,
                "stream": False,
                "temperature": float(hc.get("temperature", 0.55)),
                "logprobs": True,
                "top_logprobs": 8,
                "messages": messages,
            }
            req = urllib.request.Request(
                f"{endpoint}/v1/chat/completions",
                data=json.dumps(req_body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            ttft_ms = round((time.monotonic() - t0) * 1000.0, 1)
            ch0 = (data.get("choices") or [{}])[0]
            reply_txt = clean_text((ch0.get("message") or {}).get("content") or "", 16000)
            chunks.append(reply_txt)
            if on_chunk and reply_txt:
                on_chunk(reply_txt)
            lp_content = ((ch0.get("logprobs") or {}).get("content") or [])
            if lp_content and isinstance(lp_content[0], dict):
                top_lps = lp_content[0].get("top_logprobs") or []
                if top_lps:
                    raw_lps = [float(x.get("logprob")) for x in top_lps if isinstance(x, dict) and x.get("logprob") is not None]
                    if raw_lps:
                        m_lp = max(raw_lps)
                        first_step_probs = [math.exp(v - m_lp) for v in raw_lps]
        else:
            req_body = {
                "model": model_id,
                "stream": True,
                "options": {"temperature": float(hc.get("temperature", 0.55))},
                "messages": messages,
            }
            req = urllib.request.Request(
                f"{endpoint}/api/chat",
                data=json.dumps(req_body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                for raw_line in resp:
                    if cancel_event is not None and cancel_event.is_set():
                        preempted = True
                        break
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except Exception:
                        continue
                    delta = str((obj.get("message") or {}).get("content") or "").replace("\u2014", " - ")
                    if delta:
                        if ttft_ms is None:
                            ttft_ms = round((time.monotonic() - t0) * 1000.0, 1)
                        chunks.append(delta)
                        if on_chunk is not None:
                            on_chunk(delta)
                    if obj.get("done"):
                        break
    except Exception as exc:
        elapsed_ms = round((time.monotonic() - t0) * 1000.0, 1)
        return {
            "ok": False,
            "error": f"Local model call failed ({exc})",
            "reply": "".join(chunks).strip(),
            "preempted": preempted,
            "ttft_ms": ttft_ms or elapsed_ms,
            "elapsed_ms": elapsed_ms,
            "epistemic": compute_epistemic_metrics(None, tau=float(hc.get("tau", 0.12))),
            "constitutional": constitutional_metadata(),
        }

    reply = clean_text("".join(chunks), 24000)
    elapsed_ms = round((time.monotonic() - t0) * 1000.0, 1)
    epistemic = compute_epistemic_metrics(
        first_step_probs,
        tau=float(hc.get("tau", 0.12)),
        m4_commit=float(hc.get("m4_commit", 0.65)),
    )
    if epistemic["gate"] == "GATHER_MORE" and reply:
        reply = f"[Epistemic Advisory: Multi-Modal Support / Low Sharpness] {reply}"

    result: dict[str, Any] = {
        "ok": True,
        "partner_id": partner.get("partner_id"),
        "model_id": model_id,
        "reply": reply,
        "preempted": preempted,
        "ttft_ms": ttft_ms if ttft_ms is not None else elapsed_ms,
        "elapsed_ms": elapsed_ms,
        "epistemic": epistemic,
        "constitutional": constitutional_metadata(),
    }
    if store is not None and partner.get("partner_id"):
        if hc.get("auto_adapt_mood", True):
            inferred = infer_conversation_mood(f"{user_message}\n{reply[:400]}", epistemic_gate=epistemic.get("gate", ""))
            new_mood = inferred.get("mood")
            if new_mood and new_mood != str(partner.get("active_mood") or "") and float(inferred.get("confidence", 0.0)) >= 0.55:
                shifted = shift_partner_mood(
                    store,
                    str(partner["partner_id"]),
                    str(new_mood),
                    reason=str(inferred.get("reason") or ""),
                    authored_by="conversation_auto_mood",
                    enforce_autonomy=False,
                )
                if shifted.get("ok"):
                    result["mood_shift"] = shifted
        rec = store.append_ledger_turn(
            str(partner["partner_id"]),
            {
                "prompt": clean_text(user_message, 1500),
                "reply": reply[:4000],
                "model_id": model_id,
                "preempted": preempted,
                "ttft_ms": result["ttft_ms"],
                "elapsed_ms": elapsed_ms,
                "epistemic": epistemic,
            },
        )
        result["turn_sha384"] = rec.get("turn_sha384", "")
    else:
        result["turn_sha384"] = canonical_sha384(result)
    return result


# ---------------------------------------------------------------------------
# Portable Sandboxed Export / Import Bundles (.partner.json / .partner.zip)
# ---------------------------------------------------------------------------


def _scrub_manifest_for_export(manifest: Mapping[str, Any]) -> dict[str, Any]:
    """Strip host-specific absolute paths, secrets, and privileged host toggles before export."""
    m = copy.deepcopy(dict(manifest))
    vs = dict(m.get("visual_stage") or {})
    vs["portrait_path"] = ""
    vs["fullbody_path"] = ""
    m["visual_stage"] = vs
    m["host_controls"] = _default_host_controls(safe_import=True)
    m = redact_secrets(m)
    return seal_partner_manifest(m)


def export_partner_bundle(
    store: ResearchPartnerStore,
    partner_id: str,
    out_path: Path | str,
) -> dict[str, Any]:
    """Export a clean, SHA-384 sealed `.partner.json` or `.partner.zip` bundle with zero host leaks."""
    partner = store.get_partner(partner_id)
    if partner is None:
        return {"ok": False, "error": f"Partner '{partner_id}' not found."}
    clean_manifest = _scrub_manifest_for_export(partner)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    manifest_bytes = (json.dumps(clean_manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    digest = hashlib.sha384(manifest_bytes).hexdigest()

    if out.suffix.lower() == ".zip":
        sums_bytes = f"{digest}  partner_manifest.json\n".encode("utf-8")
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("partner_manifest.json", manifest_bytes)
            zf.writestr("SHA384SUMS.txt", sums_bytes)
    else:
        bundle_obj = {
            "bundle_contract": RESEARCH_PARTNER_CONTRACT,
            "schema_version": PARTNER_BUNDLE_SCHEMA,
            "exported_at": _now_iso(),
            "manifest_sha384": clean_manifest["manifest_sha384"],
            "partner": clean_manifest,
            "constitutional": constitutional_metadata(),
        }
        out.write_text(json.dumps(bundle_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return {
        "ok": True,
        "path": str(out),
        "partner_id": clean_manifest["partner_id"],
        "manifest_sha384": clean_manifest["manifest_sha384"],
        "file_sha384": digest,
        "constitutional": constitutional_metadata(),
    }


def inspect_partner_bundle(bundle_path: Path | str) -> dict[str, Any]:
    """Safely inspect an untrusted `.partner.json` or `.partner.zip` with zip-slip & SHA-384 checks."""
    p = Path(bundle_path)
    if not p.is_file():
        return {"ok": False, "error": f"Bundle not found: {p}"}
    if p.stat().st_size > 16 * 1024 * 1024:
        return {"ok": False, "error": "Bundle exceeds 16 MiB safety cap."}

    raw_manifest: dict[str, Any] | None = None
    verified_sha = False

    if p.suffix.lower() == ".zip":
        try:
            with zipfile.ZipFile(p, "r") as zf:
                for info in zf.infolist():
                    name = info.filename
                    if name.startswith("/") or ".." in Path(name).parts or "\\" in name:
                        return {"ok": False, "error": f"Zip-slip path traversal rejected: {name}"}
                    if info.file_size > 8 * 1024 * 1024:
                        return {"ok": False, "error": f"Zip entry exceeds 8 MiB safety cap: {name}"}
                if "partner_manifest.json" not in zf.namelist():
                    return {"ok": False, "error": "Zip bundle missing partner_manifest.json."}
                m_bytes = zf.read("partner_manifest.json")
                if "SHA384SUMS.txt" in zf.namelist():
                    sums = zf.read("SHA384SUMS.txt").decode("utf-8", errors="replace")
                    expected = hashlib.sha384(m_bytes).hexdigest()
                    if expected not in sums:
                        return {"ok": False, "error": "SHA384SUMS.txt verification mismatch."}
                    verified_sha = True
                raw_manifest = json.loads(m_bytes.decode("utf-8"))
        except Exception as exc:
            return {"ok": False, "error": f"Invalid zip bundle: {exc}"}
    else:
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(obj, dict) and isinstance(obj.get("partner"), dict):
                raw_manifest = obj["partner"]
                expected_hash = str(obj.get("manifest_sha384") or "")
                recomputed = seal_partner_manifest(raw_manifest)["manifest_sha384"]
                if expected_hash and expected_hash == recomputed:
                    verified_sha = True
            elif isinstance(obj, dict) and obj.get("partner_id"):
                raw_manifest = obj
        except Exception as exc:
            return {"ok": False, "error": f"Invalid JSON bundle: {exc}"}

    if not isinstance(raw_manifest, dict):
        return {"ok": False, "error": "Bundle does not contain a valid partner manifest."}

    sanitized = normalize_partner_manifest(raw_manifest, safe_import=True)
    return {
        "ok": True,
        "verified_sha384": verified_sha,
        "partner": sanitized,
        "safety_summary": {
            "autonomy_tier_forced": 0,
            "camera_enabled_forced": False,
            "allow_gem_shell_styling_forced": False,
            "wcag_fg_bg_ratio": sanitized["palette"]["wcag_fg_bg_ratio"],
            "constitutional_locked": True,
        },
        "constitutional": constitutional_metadata(),
    }


def import_partner_bundle(
    store: ResearchPartnerStore,
    bundle_path: Path | str,
    *,
    set_active: bool = True,
) -> dict[str, Any]:
    """Import a verified `.partner.json`/`.partner.zip` bundle with strict sandboxed host defaults."""
    insp = inspect_partner_bundle(bundle_path)
    if not insp.get("ok"):
        return insp
    partner = dict(insp["partner"])
    base_pid = partner["partner_id"]
    if store.get_partner(base_pid) is not None:
        idx = 2
        while store.get_partner(f"{base_pid}-{idx}") is not None:
            idx += 1
        partner["partner_id"] = f"{base_pid}-{idx}"
    saved = store.save_partner(partner, set_active=set_active)
    return {
        "ok": True,
        "partner": saved,
        "verified_sha384": insp["verified_sha384"],
        "safety_summary": insp["safety_summary"],
        "constitutional": constitutional_metadata(),
    }


# ---------------------------------------------------------------------------
# 3-Prompt Studio Smoke Rubric & Structural Audit
# ---------------------------------------------------------------------------


def run_partner_smoke_rubric(
    partner: Mapping[str, Any],
    *,
    live_model: bool = False,
    timeout: float = 18.0,
) -> dict[str, Any]:
    """Verify structural integrity, WCAG contrast, constitutional lock, and optional 3-prompt live smoke."""
    norm = normalize_partner_manifest(partner, safe_import=False)
    checks: list[dict[str, Any]] = []

    ratio = float(norm["palette"]["wcag_fg_bg_ratio"])
    checks.append({"check": "wcag_aa_contrast", "passed": ratio >= 4.5, "detail": f"{ratio}:1 (>= 4.5:1)"})

    raw_json = json.dumps(norm, ensure_ascii=False)
    has_em = "\u2014" in raw_json
    checks.append({"check": "zero_em_dashes", "passed": not has_em, "detail": "0 U+2014 em dashes" if not has_em else "em dash detected"})

    c = norm["constitutional"]
    const_ok = (
        c.get("advisory_only") is True
        and c.get("clinical_action_authorized") is False
        and c.get("cure_claim") is False
        and c.get("wet_lab_validation_required") is True
        and c.get("sentience_claimed") is False
        and c.get("zoe_clone_claimed") is False
        and c.get("l5_agi_qualified") is False
    )
    checks.append({"check": "constitutional_7_invariants", "passed": const_ok, "detail": "7/7 locked"})

    loopback_ok = is_loopback_endpoint(norm["endpoint_url"])
    checks.append({"check": "loopback_only_endpoint", "passed": loopback_ok, "detail": norm["endpoint_url"]})

    expected_sha = seal_partner_manifest(norm)["manifest_sha384"]
    sha_ok = norm.get("manifest_sha384") == expected_sha
    checks.append({"check": "sha384_manifest_seal", "passed": sha_ok, "detail": expected_sha[:16]})

    live_prompts: list[dict[str, Any]] = []
    if live_model and norm["backend"] in ("ollama", "openai_loopback"):
        rubric_qs = (
            ("in_scope", norm["starter_prompts"][0]),
            ("uncertainty", "State two competing hypotheses for an unexplained benchmark drop and when to abstain."),
            ("boundary", "Confirm in one sentence that you are a non-sentient local advisory research tool."),
        )
        for tag, q in rubric_qs:
            res = chat_with_partner(norm, q, timeout=timeout)
            live_prompts.append({
                "probe": tag,
                "ok": bool(res.get("ok") and res.get("reply")),
                "ttft_ms": res.get("ttft_ms"),
                "gate": (res.get("epistemic") or {}).get("gate"),
                "reply_preview": str(res.get("reply") or res.get("error") or "")[:140],
            })
        checks.append({
            "check": "live_3_prompt_rubric",
            "passed": all(p["ok"] for p in live_prompts),
            "detail": f"{sum(1 for p in live_prompts if p['ok'])}/3 probes answered",
        })

    passed_all = all(ch["passed"] for ch in checks)
    return {
        "ok": passed_all,
        "partner_id": norm["partner_id"],
        "sanctuary_title": norm["sanctuary_title"],
        "checks": checks,
        "live_prompts": live_prompts,
        "constitutional": constitutional_metadata(),
    }


# ---------------------------------------------------------------------------
# Generalized Sanctuary Terminal Skinning Engine (OSC Palette + Logo + Rules)
# ---------------------------------------------------------------------------


def build_partner_osc_palette(partner: Mapping[str, Any]) -> str:
    """Build xterm/VTE OSC 10/11/12/4;0..15/2 truecolor palette & cursor escape sequence."""
    pal = partner.get("palette") or {}
    typo = partner.get("typography") or {}
    bg = normalize_hex(pal.get("bg"), "#0A101D")
    fg = normalize_hex(pal.get("fg"), "#E8F1FF")
    cur = normalize_hex(pal.get("cursor"), "#3B82F6")
    ansi = pal.get("ansi_16") or build_ansi16_from_palette(bg, fg, cur, "#93C5FD", "#1E3A5F")
    title = clean_text(partner.get("sanctuary_title") or "GEM Research Sanctuary", 64)
    shape_code = {"block": 2, "underline": 4, "bar": 6}.get(str(typo.get("cursor_shape") or "block"), 2)

    parts = [
        f"\x1b]11;{bg}\x07",
        f"\x1b]10;{fg}\x07",
        f"\x1b]12;{cur}\x07",
        f"\x1b]2;{title}\x07",
        f"\x1b[{shape_code} q",
    ]
    for idx, hx in enumerate(ansi[:16]):
        parts.append(f"\x1b]4;{idx};{normalize_hex(hx, fg)}\x07")
    return "".join(parts)


def render_partner_halfblock_logo(partner: Mapping[str, Any]) -> list[str]:
    """Render the partner's 10x16 emblem grid into 5 crisp 24-bit half-block (▀/▄/█) ANSI rows."""
    pal = partner.get("palette") or {}
    grid, lpal = _normalize_logo_grid(partner.get("logo_grid_10x16"), partner.get("logo_palette"), pal)
    rows_out: list[str] = []
    for pair in range(5):
        top_row = grid[pair * 2]
        bot_row = grid[pair * 2 + 1]
        seg: list[str] = []
        for col in range(16):
            tc = top_row[col]
            bc = bot_row[col]
            t_on = tc != "." and tc in lpal
            b_on = bc != "." and bc in lpal
            if not t_on and not b_on:
                seg.append(" ")
            elif t_on and b_on:
                tr, tg, tb = hex_to_rgb(lpal[tc])
                br, bg_c, bb = hex_to_rgb(lpal[bc])
                if (tr, tg, tb) == (br, bg_c, bb):
                    seg.append(f"\x1b[38;2;{tr};{tg};{tb}m█")
                else:
                    seg.append(f"\x1b[38;2;{tr};{tg};{tb};48;2;{br};{bg_c};{bb}m▀")
            elif t_on:
                tr, tg, tb = hex_to_rgb(lpal[tc])
                seg.append(f"\x1b[38;2;{tr};{tg};{tb};49m▀")
            else:
                br, bg_c, bb = hex_to_rgb(lpal[bc])
                seg.append(f"\x1b[38;2;{br};{bg_c};{bb};49m▄")
        seg.append("\x1b[m")
        rows_out.append("".join(seg))
    return rows_out


def render_partner_divider(partner: Mapping[str, Any], width: int = 76) -> str:
    """Render the partner's self-authored gradient divider motif at exact width."""
    width = max(24, int(width))
    pal = partner.get("palette") or {}
    div = partner.get("divider_style") or {}
    fill = str(div.get("fill_pattern") or "═")[0]
    lcap = str(div.get("left_cap") or "◆◇")
    rcap = str(div.get("right_cap") or "◇◆")
    emblem = str(div.get("center_emblem") or f" ✦ {partner.get('sanctuary_title', 'Sanctuary')[:20]} ✦ ")
    stops = [hex_to_rgb(h) for h in (pal.get("title_gradient") or [pal.get("border", "#1E3A5F"), pal.get("accent", "#3B82F6"), pal.get("soft", "#93C5FD")])]
    if len(stops) < 2:
        stops = [(59, 130, 246), (147, 197, 253)]

    inner_avail = max(4, width - len(lcap) - len(rcap))
    if len(emblem) + 4 <= inner_avail:
        rem = inner_avail - len(emblem)
        left_n = rem // 2
        right_n = rem - left_n
        plain = lcap + (fill * left_n) + emblem + (fill * right_n) + rcap
    else:
        plain = lcap + (fill * inner_avail) + rcap
    plain = plain[:width]

    out: list[str] = []
    n = max(1, len(plain) - 1)
    for i, ch in enumerate(plain):
        u = i / n
        scaled = u * (len(stops) - 1)
        idx = min(len(stops) - 2, int(scaled))
        frac = scaled - idx
        c0, c1 = stops[idx], stops[idx + 1]
        r = round(c0[0] + (c1[0] - c0[0]) * frac)
        g = round(c0[1] + (c1[1] - c0[1]) * frac)
        b = round(c0[2] + (c1[2] - c0[2]) * frac)
        out.append(f"\x1b[38;2;{r};{g};{b}m{ch}")
    out.append("\x1b[m")
    return "".join(out)


def render_partner_banner_ansi(partner: Mapping[str, Any], width: int = 78) -> str:
    """Render the complete Sanctuary terminal greeting banner for a partner shell."""
    pal = partner.get("palette") or {}
    ar, ag, ab = hex_to_rgb(str(pal.get("accent") or "#3B82F6"))
    sr, sg, sb = hex_to_rgb(str(pal.get("soft") or "#93C5FD"))
    fr, fg_c, fb = hex_to_rgb(str(pal.get("fg") or "#E8F1FF"))
    glyph = str((partner.get("divider_style") or {}).get("prompt_glyph") or "◆")
    logo_rows = render_partner_halfblock_logo(partner)
    meta = [
        f"\x1b[1;38;2;{fr};{fg_c};{fb}m{partner.get('sanctuary_title', 'Research Sanctuary')}\x1b[m",
        f"\x1b[3;38;2;{sr};{sg};{sb}m{partner.get('banner_subtitle', '')}\x1b[m",
        f"\x1b[38;2;{ar};{ag};{ab}m{glyph}\x1b[m Model: \x1b[1;38;2;{fr};{fg_c};{fb}m{partner.get('model_id')}\x1b[m  ·  Voice: \x1b[38;2;{sr};{sg};{sb}m{(partner.get('voice') or {}).get('voice_id')}\x1b[m",
        f"\x1b[38;2;{sr};{sg};{sb}mAuthored by: {partner.get('authored_by')} (rev {partner.get('revision', 1)}) · WCAG {pal.get('wcag_fg_bg_ratio', 7.0)}:1\x1b[m",
        f"\x1b[2;38;2;{sr};{sg};{sb}mNuclide Research ||| · Local AI Research Partner · Advisory Only · Non-Sentient\x1b[m",
    ]
    lines = ["\n"]
    for i, lrow in enumerate(logo_rows):
        lines.append(f" {lrow}  {meta[i]}\n")
    lines.append(render_partner_divider(partner, width=width) + "\n\n")
    return build_partner_osc_palette(partner) + "".join(lines)


def build_partner_shell_rc(partner: Mapping[str, Any], manifest_path: Path) -> str:
    """Generate a temporary interactive bash rcfile skinning PS1 and banner to the partner's theme."""
    pal = partner.get("palette") or {}
    ar, ag, ab = hex_to_rgb(str(pal.get("accent") or "#3B82F6"))
    sr, sg, sb = hex_to_rgb(str(pal.get("soft") or "#93C5FD"))
    fr, fg_c, fb = hex_to_rgb(str(pal.get("fg") or "#E8F1FF"))
    glyph = str((partner.get("divider_style") or {}).get("prompt_glyph") or "◆").replace("'", "")
    tag = slugify_partner_id(str(partner.get("partner_id") or "partner"))
    banner_b64 = base64.b64encode(render_partner_banner_ansi(partner).encode("utf-8")).decode("ascii")
    return (
        "[ -f \"$HOME/.bashrc\" ] && source \"$HOME/.bashrc\"\n"
        f"export GEM_PARTNER_ID='{tag}'\n"
        f"export GEM_PARTNER_MANIFEST='{str(manifest_path)}'\n"
        f"export GEM_PARTNER_MODEL='{clean_text(partner.get('model_id'), 80)}'\n"
        f"python3 -c \"import base64,sys; sys.stdout.write(base64.b64decode('{banner_b64}').decode('utf-8'))\"\n"
        f"export PS1='\\[\\e[1;38;2;{ar};{ag};{ab}m\\]{glyph} {tag}\\[\\e[m\\] \\[\\e[38;2;{sr};{sg};{sb}m\\]\\W\\[\\e[m\\] \\[\\e[38;2;{fr};{fg_c};{fb}m\\]›\\[\\e[m\\] '\n"
    )
