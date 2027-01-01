"""Clean-Room GEM Presentation Deck, Master Background & Output Studio.

Synthesizes Chapters 9-10 (Creating & Managing Your Presentation), Quick Start
Chapters 1-3, and Utilities Guide Chapters 2-3 (GEM Output 4.0 Queue, Fullscreen
Screen Slide Show, 4-Mode PDF/Print Imposition, and Global Backgrounds) into a
100% original procedural PyCairo/GTK3 module driven exclusively by live SHA-384
GEM telemetry (`LiveHudTracker`, `events`, and `OnlineLinearRegression`):

  - Multi-Visual Presentation Decks (`.gemdeck.json`, up to 99 visuals with
    gap-recycling auto-naming `VISUAL01..VISUAL99`).
  - Shared Master Background & Parametric Fountain Engine (`Solid`, `Graduated`
    Linear/Log with 1-deg/5-deg angle control, `Radial`, `Center-Band`), fast
    `Hide Background` editing toggle (auto-restored on Show/Export), per-slide
    opaque cover overrides, and optional 4-quadrant vector Drop Shadows.
  - Chapter 10 Deck Organizer: `PgUp`/`PgDn` stepping with boundary guards,
    type-ahead/index `Go To`, `Insert` (`New` / `Copy` / `Reference` +
    `NameConflictError`), safe `Remove` (`delete_files=False` default, shared
    references always protected), drag-reorder `Move`, and `Rename`.
  - GEM Output 4.0 Queue (`.lis.json`, duplicates allowed) + Zero-Chrome
    Fullscreen Slide Show (`Key` stepping vs `Time` 0-99s + `Repeat until Esc`).
  - 4-Mode Vector PDF Imposition (`Scale to Page`, `4 to a Page`, `Crop`, and
    `Mosaic` multi-sheet poster tiling) with optional bottom-margin Provenance
    Label (`Path`, ISO timestamp, SHA-384 digest) and 8 `Visual Format` presets.
  - Immutable Self-Contained Archive (`Save As: Archive` `.zip` with SHA-384
    `job_manifest.json` that unpacks as an untitled working copy on open).

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import datetime
import hashlib
import io
import json
import math
from pathlib import Path
import re
from typing import Any, Callable, Mapping, Sequence
import zipfile

import cairo

from .gem_graph_gallery import (
    DEFAULT_GRAPH_PREFS,
    GEM_GRAPH_DATASETS,
    GEM_GRAPH_TYPES,
    extract_graph_dataset,
    normalize_graph_prefs,
    render_graph_gallery,
)
from .gem_wordchart_studio import (
    DEFAULT_WORDCHART_PREFS,
    GEM_WORDCHART_LENSES,
    GEM_WORDCHART_TEMPLATES,
    WordchartDocument,
    build_handout_markdown,
    build_wordchart_from_telemetry,
    normalize_wordchart_prefs,
    render_handout_page,
    render_wordchart_plate,
)
from .live_hud import LiveHudTracker

# ---------------------------------------------------------------------------
# Constitutional Metadata & Theme-Neutral GTK CSS
# ---------------------------------------------------------------------------

CONSTITUTIONAL_FLAGS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

MAX_DECK_VISUALS: int = 99

# Zero `background-color` and zero forbidden hexes (`#1e1e1e`, `#252525`,
# `#050508`, `#2d7a78`, `#be185d`, `#323232`).
DECK_STUDIO_CSS: str = """
.gem-dk-bar {
    padding: 4px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.12);
}
.gem-dk-subbar {
    padding: 3px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.10);
    background: alpha(@theme_fg_color, 0.03);
}
.gem-dk-btn {
    padding: 3px 8px;
    border-radius: 6px;
    border: 1px solid alpha(@theme_fg_color, 0.15);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 11px;
}
.gem-dk-btn:hover {
    background: alpha(@theme_fg_color, 0.10);
    border-color: alpha(@theme_fg_color, 0.28);
}
.gem-dk-btn-active {
    border-color: #3B82F6;
    background: alpha(#3B82F6, 0.18);
    font-weight: 700;
}
.gem-dk-btn-pink {
    border-color: alpha(#EC4899, 0.72);
    background: alpha(#EC4899, 0.16);
    font-weight: 700;
}
.gem-dk-strip {
    padding: 6px;
    border-right: 1px solid alpha(@theme_fg_color, 0.12);
}
.gem-dk-slide-card {
    padding: 6px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.03);
    background-image: none;
    box-shadow: none;
}
.gem-dk-slide-card:hover {
    background: alpha(@theme_fg_color, 0.09);
    border-color: alpha(@theme_fg_color, 0.28);
}
.gem-dk-slide-card-active {
    border-color: #3B82F6;
    background: alpha(#3B82F6, 0.18);
}
.gem-dk-inspector {
    padding: 8px 10px;
    border-left: 1px solid alpha(@theme_fg_color, 0.12);
}
.gem-dk-sec-hdr {
    font-size: 10px;
    font-weight: 700;
    opacity: 0.70;
}
.gem-dk-readout {
    padding: 4px 10px;
    border-top: 1px solid alpha(@theme_fg_color, 0.10);
    font-size: 11px;
    opacity: 0.85;
}
"""

# ---------------------------------------------------------------------------
# Color Palette, Visual Format Presets & Pure-Python Data Model
# ---------------------------------------------------------------------------

FOUNTAIN_COLOR_SWATCHES: dict[str, tuple[float, float, float]] = {
    "obsidian": (0.06, 0.07, 0.10),
    "charcoal": (0.12, 0.13, 0.17),
    "slate": (0.20, 0.23, 0.30),
    "midnight_blue": (0.07, 0.12, 0.24),
    "deep_blue": (0.10, 0.22, 0.48),
    "gem_blue": (0.23, 0.51, 0.96),
    "sky_blue": (0.45, 0.72, 0.98),
    "gem_pink": (0.93, 0.28, 0.60),
    "plum": (0.24, 0.10, 0.22),
    "teal": (0.08, 0.42, 0.44),
    "emerald": (0.09, 0.48, 0.31),
    "amber": (0.86, 0.58, 0.12),
    "ivory": (0.96, 0.95, 0.92),
    "paper": (0.98, 0.98, 0.97),
    "white": (1.00, 1.00, 1.00),
    "ink": (0.09, 0.09, 0.11),
}

FOUNTAIN_COLOR_ORDER: tuple[str, ...] = (
    "obsidian",
    "midnight_blue",
    "deep_blue",
    "gem_blue",
    "gem_pink",
    "plum",
    "teal",
    "emerald",
    "amber",
    "slate",
    "charcoal",
    "ivory",
    "paper",
    "white",
)

VALID_FOUNTAIN_MODES: tuple[str, ...] = (
    "original",
    "solid",
    "graduated",
    "radial",
    "center_band",
)
VALID_FOUNTAIN_STEPS: tuple[str, ...] = ("linear", "log")
VALID_SHADOW_DIRS: tuple[str, ...] = ("br", "bl", "tr", "tl")
VALID_SLIDE_KINDS: tuple[str, ...] = (
    "wordchart",
    "graph",
    "split_visual_graph",
    "small_multiple_2x2",
    "handout_summary",
    "vdi_metafile",
)
VALID_SCALE_MODES: tuple[str, ...] = ("scale_to_page", "four_up", "crop", "mosaic")
VALID_OUTPUT_DEVICES: tuple[str, ...] = ("screen", "pdf", "png_batch", "archive")
VALID_LABEL_POSITIONS: tuple[str, ...] = ("off", "left", "center", "right")


@dataclass(frozen=True)
class VisualFormatPreset:
    """Physical page/slide dimensions (in inches and PostScript points)."""

    id: str
    label: str
    width_in: float
    height_in: float

    def page_points(self, orientation: str = "landscape") -> tuple[float, float]:
        w_pt = self.width_in * 72.0
        h_pt = self.height_in * 72.0
        ori = str(orientation or "landscape").lower()
        if ori == "portrait":
            return (min(w_pt, h_pt), max(w_pt, h_pt))
        return (max(w_pt, h_pt), min(w_pt, h_pt))


VISUAL_FORMAT_PRESETS: tuple[VisualFormatPreset, ...] = (
    VisualFormatPreset("screen_16_9", "Screen (16:9)", 13.333, 7.5),
    VisualFormatPreset("slide_35mm", "35mm Slide (10x6.75 in)", 10.0, 6.75),
    VisualFormatPreset("letter", "Letter (8.5x11 in)", 11.0, 8.5),
    VisualFormatPreset("legal", "Legal (8.5x14 in)", 14.0, 8.5),
    VisualFormatPreset("ledger", "Ledger (11x17 in)", 17.0, 11.0),
    VisualFormatPreset("a5", "A5 (5.8x8.3 in)", 8.27, 5.83),
    VisualFormatPreset("a4", "A4 (8.3x11.7 in)", 11.69, 8.27),
    VisualFormatPreset("a3", "A3 (11.7x16.5 in)", 16.54, 11.69),
)

VISUAL_FORMAT_BY_ID: dict[str, VisualFormatPreset] = {p.id: p for p in VISUAL_FORMAT_PRESETS}


@dataclass
class VisualFormatSpec:
    """Chapter 2 Visual Format / Page Setup settings."""

    units: str = "in"  # "in" | "cm"
    preset: str = "screen_16_9"
    orientation: str = "landscape"  # "landscape" | "portrait"
    margin_in: float = 0.25
    clip_to_visual: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any] | None) -> "VisualFormatSpec":
        d = dict(raw or {})
        units = str(d.get("units") or "in").lower()
        if units not in ("in", "cm"):
            units = "in"
        preset = str(d.get("preset") or "screen_16_9").lower()
        if preset not in VISUAL_FORMAT_BY_ID:
            preset = "screen_16_9"
        orientation = str(d.get("orientation") or "landscape").lower()
        if orientation not in ("landscape", "portrait"):
            orientation = "landscape"
        try:
            margin_in = max(0.0, min(1.5, float(d.get("margin_in", 0.25))))
        except Exception:
            margin_in = 0.25
        return cls(
            units=units,
            preset=preset,
            orientation=orientation,
            margin_in=margin_in,
            clip_to_visual=bool(d.get("clip_to_visual", True)),
        )


@dataclass
class MasterBackgroundSpec:
    """Shared Presentation Background & Parametric Fountain specification."""

    mode: str = "graduated"  # original | solid | graduated | radial | center_band
    step: str = "linear"  # linear | log
    start_color: str = "midnight_blue"
    end_color: str = "obsidian"
    angle_deg: int = 90  # 0..359 (90 = top-to-bottom)
    masthead_title: str = "GEM RESEARCH PRESENTATION"
    masthead_subtitle: str = "SHA-384 Verified Telemetry"
    show_masthead: bool = True
    show_border: bool = True
    show_provenance_bar: bool = True
    drop_shadow_enabled: bool = False
    shadow_dir: str = "br"  # br | bl | tr | tl
    shadow_distance: int = 3  # 1..5
    shadow_opacity: int = 3  # 1..5
    link_mode: str = "owned"  # owned | reference
    source_ref: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any] | None) -> "MasterBackgroundSpec":
        d = dict(raw or {})
        mode = str(d.get("mode") or "graduated").lower()
        if mode not in VALID_FOUNTAIN_MODES:
            mode = "graduated"
        step = str(d.get("step") or "linear").lower()
        if step not in VALID_FOUNTAIN_STEPS:
            step = "linear"
        sc = str(d.get("start_color") or "midnight_blue").lower()
        if sc not in FOUNTAIN_COLOR_SWATCHES:
            sc = "midnight_blue"
        ec = str(d.get("end_color") or "obsidian").lower()
        if ec not in FOUNTAIN_COLOR_SWATCHES:
            ec = "obsidian"
        try:
            angle = int(d.get("angle_deg", 90)) % 360
        except Exception:
            angle = 90
        sdir = str(d.get("shadow_dir") or "br").lower()
        if sdir not in VALID_SHADOW_DIRS:
            sdir = "br"
        try:
            sdist = max(1, min(5, int(d.get("shadow_distance", 3))))
        except Exception:
            sdist = 3
        try:
            sop = max(1, min(5, int(d.get("shadow_opacity", 3))))
        except Exception:
            sop = 3
        lmode = str(d.get("link_mode") or "owned").lower()
        if lmode not in ("owned", "reference"):
            lmode = "owned"
        return cls(
            mode=mode,
            step=step,
            start_color=sc,
            end_color=ec,
            angle_deg=angle,
            masthead_title=str(d.get("masthead_title") or "GEM RESEARCH PRESENTATION"),
            masthead_subtitle=str(d.get("masthead_subtitle") or "SHA-384 Verified Telemetry"),
            show_masthead=bool(d.get("show_masthead", True)),
            show_border=bool(d.get("show_border", True)),
            show_provenance_bar=bool(d.get("show_provenance_bar", True)),
            drop_shadow_enabled=bool(d.get("drop_shadow_enabled", False)),
            shadow_dir=sdir,
            shadow_distance=sdist,
            shadow_opacity=sop,
            link_mode=lmode,
            source_ref=str(d.get("source_ref") or ""),
        )


@dataclass
class GemDeckSlide:
    """One visual inside a multi-visual GEM Presentation Deck."""

    name: str = "VISUAL01"
    title: str = "Executive Brief"
    kind: str = "wordchart"  # wordchart | graph | split_visual_graph | small_multiple_2x2 | handout_summary
    link_mode: str = "owned"  # owned | reference
    source_deck_ref: str = ""
    orientation: str = "inherit"  # inherit | landscape | portrait
    wordchart_template: str = "executive_banded"
    wordchart_lens: str = "executive_highlights"
    graph_type: str = "line_bar"
    graph_dataset: str = "models_accuracy"
    small_multiple_specs: list[list[str]] = field(
        default_factory=lambda: [
            ["pie", "outcome_mix"],
            ["scatter", "calibration_scatter"],
            ["hbar", "models_accuracy"],
            ["map", "models_accuracy"],
        ]
    )
    backdrop_override: MasterBackgroundSpec | None = None
    speaker_notes: str = ""
    asset_refs: list[str] = field(default_factory=list)
    metafile_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "title": self.title,
            "kind": self.kind,
            "link_mode": self.link_mode,
            "source_deck_ref": self.source_deck_ref,
            "orientation": self.orientation,
            "wordchart_template": self.wordchart_template,
            "wordchart_lens": self.wordchart_lens,
            "graph_type": self.graph_type,
            "graph_dataset": self.graph_dataset,
            "small_multiple_specs": [list(p) for p in self.small_multiple_specs],
            "backdrop_override": self.backdrop_override.to_dict() if self.backdrop_override else None,
            "speaker_notes": self.speaker_notes,
            "asset_refs": list(self.asset_refs),
            "metafile_path": self.metafile_path,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "GemDeckSlide":
        d = dict(raw or {})
        kind = str(d.get("kind") or "wordchart").lower()
        if kind not in VALID_SLIDE_KINDS:
            kind = "wordchart"
        lmode = str(d.get("link_mode") or "owned").lower()
        if lmode not in ("owned", "reference"):
            lmode = "owned"
        ori = str(d.get("orientation") or "inherit").lower()
        if ori not in ("inherit", "landscape", "portrait"):
            ori = "inherit"
        sm = d.get("small_multiple_specs")
        if not isinstance(sm, list) or len(sm) != 4:
            sm_clean = [
                ["pie", "outcome_mix"],
                ["scatter", "calibration_scatter"],
                ["hbar", "models_accuracy"],
                ["map", "models_accuracy"],
            ]
        else:
            sm_clean = [[str(p[0]), str(p[1])] for p in sm if isinstance(p, (list, tuple)) and len(p) >= 2]
            while len(sm_clean) < 4:
                sm_clean.append(["line_bar", "models_accuracy"])
        ov = d.get("backdrop_override")
        return cls(
            name=_sanitize_visual_name(str(d.get("name") or "VISUAL01")),
            title=str(d.get("title") or "Visual"),
            kind=kind,
            link_mode=lmode,
            source_deck_ref=str(d.get("source_deck_ref") or ""),
            orientation=ori,
            wordchart_template=str(d.get("wordchart_template") or "executive_banded"),
            wordchart_lens=str(d.get("wordchart_lens") or "executive_highlights"),
            graph_type=str(d.get("graph_type") or "line_bar"),
            graph_dataset=str(d.get("graph_dataset") or "models_accuracy"),
            small_multiple_specs=sm_clean,
            backdrop_override=MasterBackgroundSpec.from_dict(ov) if isinstance(ov, Mapping) else None,
            speaker_notes=str(d.get("speaker_notes") or ""),
            asset_refs=[str(x) for x in (d.get("asset_refs") or []) if str(x).strip()],
            metafile_path=str(d.get("metafile_path") or ""),
        )


@dataclass
class OutputQueueSpec:
    """GEM Output 4.0 queue, Slide Show, and 4-Mode Print Imposition settings."""

    slide_indices: list[int] = field(default_factory=list)  # empty = all slides in deck order
    device: str = "screen"  # screen | pdf | png_batch | archive
    copies: int = 1
    scale_mode: str = "scale_to_page"  # scale_to_page | four_up | crop | mosaic
    mosaic_cols: int = 2
    mosaic_rows: int = 2
    screen_advance: str = "key"  # key | time
    screen_pause_sec: int = 5  # 0..99
    screen_repeat: bool = False
    file_label_pos: str = "center"  # off | left | center | right
    label_include_path: bool = True
    label_include_datetime: bool = True
    label_include_sha384: bool = True
    last_job_ts: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any] | None) -> "OutputQueueSpec":
        d = dict(raw or {})
        dev = str(d.get("device") or "screen").lower()
        if dev not in VALID_OUTPUT_DEVICES:
            dev = "screen"
        sm = str(d.get("scale_mode") or "scale_to_page").lower()
        if sm not in VALID_SCALE_MODES:
            sm = "scale_to_page"
        adv = str(d.get("screen_advance") or "key").lower()
        if adv not in ("key", "time"):
            adv = "key"
        lpos = str(d.get("file_label_pos") or "center").lower()
        if lpos not in VALID_LABEL_POSITIONS:
            lpos = "center"
        try:
            copies = max(1, min(99, int(d.get("copies", 1))))
        except Exception:
            copies = 1
        try:
            pause = max(0, min(99, int(d.get("screen_pause_sec", 5))))
        except Exception:
            pause = 5
        try:
            mcols = max(1, min(4, int(d.get("mosaic_cols", 2))))
            mrows = max(1, min(4, int(d.get("mosaic_rows", 2))))
        except Exception:
            mcols, mrows = 2, 2
        idx_raw = d.get("slide_indices") or []
        indices = [int(i) for i in idx_raw if isinstance(i, int) and i >= 0]
        return cls(
            slide_indices=indices,
            device=dev,
            copies=copies,
            scale_mode=sm,
            mosaic_cols=mcols,
            mosaic_rows=mrows,
            screen_advance=adv,
            screen_pause_sec=pause,
            screen_repeat=bool(d.get("screen_repeat", False)),
            file_label_pos=lpos,
            label_include_path=bool(d.get("label_include_path", True)),
            label_include_datetime=bool(d.get("label_include_datetime", True)),
            label_include_sha384=bool(d.get("label_include_sha384", True)),
            last_job_ts=float(d.get("last_job_ts", 0.0) or 0.0),
        )


@dataclass
class GemPresentationDeck:
    """Multi-Visual GEM Presentation Container (`.gemdeck.json`)."""

    name: str = "RESEARCH01"
    session_id: str = "standby"
    purpose: str = "Audit calibration, overconfident errors, and cross-model discordance."
    audience: str = "ML safety researchers and evaluation reviewers"
    default_visual_prefix: str = "VISUAL"
    master_background: MasterBackgroundSpec = field(default_factory=MasterBackgroundSpec)
    visual_format: VisualFormatSpec = field(default_factory=VisualFormatSpec)
    slides: list[GemDeckSlide] = field(default_factory=list)
    output_queue: OutputQueueSpec = field(default_factory=OutputQueueSpec)
    hide_background_in_editor: bool = False
    palette_mode: str = "auto"  # auto | optical | litho_87
    is_archive_copy: bool = False
    source_path: str = ""
    sha384_anchor: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "gem_presentation_deck_v1",
            "name": self.name,
            "session_id": self.session_id,
            "purpose": self.purpose,
            "audience": self.audience,
            "default_visual_prefix": self.default_visual_prefix,
            "master_background": self.master_background.to_dict(),
            "visual_format": self.visual_format.to_dict(),
            "slides": [s.to_dict() for s in self.slides],
            "output_queue": self.output_queue.to_dict(),
            "hide_background_in_editor": bool(self.hide_background_in_editor),
            "palette_mode": self.palette_mode,
            "is_archive_copy": bool(self.is_archive_copy),
            "source_path": self.source_path,
            "sha384_anchor": self.sha384_anchor,
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "GemPresentationDeck":
        d = dict(raw or {})
        slides = [GemDeckSlide.from_dict(s) for s in (d.get("slides") or []) if isinstance(s, Mapping)]
        pm = str(d.get("palette_mode") or "auto").lower()
        if pm not in ("auto", "optical", "litho_87"):
            pm = "auto"
        prefix = _sanitize_prefix(str(d.get("default_visual_prefix") or "VISUAL"))
        return cls(
            name=str(d.get("name") or "RESEARCH01"),
            session_id=str(d.get("session_id") or "standby"),
            purpose=str(d.get("purpose") or ""),
            audience=str(d.get("audience") or ""),
            default_visual_prefix=prefix,
            master_background=MasterBackgroundSpec.from_dict(d.get("master_background")),
            visual_format=VisualFormatSpec.from_dict(d.get("visual_format")),
            slides=slides,
            output_queue=OutputQueueSpec.from_dict(d.get("output_queue")),
            hide_background_in_editor=bool(d.get("hide_background_in_editor", False)),
            palette_mode=pm,
            is_archive_copy=bool(d.get("is_archive_copy", False)),
            source_path=str(d.get("source_path") or ""),
            sha384_anchor=str(d.get("sha384_anchor") or ""),
        )


DEFAULT_DECK_PREFS: dict[str, Any] = {
    "palette_mode": "auto",  # auto | optical | litho_87
    "hide_background": False,
    "scale_mode": "scale_to_page",  # scale_to_page | four_up | crop | mosaic
    "screen_advance": "key",  # key | time
    "screen_pause_sec": 5,
    "screen_repeat": False,
    "visual_preset": "screen_16_9",
    "file_label_pos": "center",
    "inspector_open": True,
}


def normalize_deck_prefs(raw: Mapping[str, Any] | None) -> dict[str, Any]:
    """Validate and return clean Presentation Deck & Output preferences."""
    src = dict(raw or {})
    pm = str(src.get("palette_mode") or "auto").lower()
    if pm not in ("auto", "optical", "litho_87"):
        pm = "auto"
    sm = str(src.get("scale_mode") or "scale_to_page").lower()
    if sm not in VALID_SCALE_MODES:
        sm = "scale_to_page"
    adv = str(src.get("screen_advance") or "key").lower()
    if adv not in ("key", "time"):
        adv = "key"
    vp = str(src.get("visual_preset") or "screen_16_9").lower()
    if vp not in VISUAL_FORMAT_BY_ID:
        vp = "screen_16_9"
    lp = str(src.get("file_label_pos") or "center").lower()
    if lp not in VALID_LABEL_POSITIONS:
        lp = "center"
    try:
        pause = max(0, min(99, int(src.get("screen_pause_sec", 5))))
    except Exception:
        pause = 5
    return {
        "palette_mode": pm,
        "hide_background": bool(src.get("hide_background", False)),
        "scale_mode": sm,
        "screen_advance": adv,
        "screen_pause_sec": pause,
        "screen_repeat": bool(src.get("screen_repeat", False)),
        "visual_preset": vp,
        "file_label_pos": lp,
        "inspector_open": bool(src.get("inspector_open", True)),
    }


def default_decks_dir() -> Path:
    d = Path.home() / ".local" / "share" / "caustic" / "decks"
    d.mkdir(parents=True, exist_ok=True)
    return d


# ---------------------------------------------------------------------------
# Chapter 2 Auto-Naming & Chapter 10 Deck Organizer Operations (Pure Python)
# ---------------------------------------------------------------------------


class NameConflictError(ValueError):
    """Raised when Insert/Copy/Rename collides with an existing visual name."""

    def __init__(self, current_name: str, suggested_name: str) -> None:
        self.current_name = current_name
        self.suggested_name = suggested_name
        super().__init__(
            f"Visual name conflict: '{current_name}' already exists (suggested: '{suggested_name}')."
        )


def _sanitize_prefix(prefix: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9]", "", str(prefix or "VISUAL")).upper()
    return (clean or "VISUAL")[:6]


def _sanitize_visual_name(name: str) -> str:
    base = Path(str(name or "VISUAL01")).stem
    clean = re.sub(r"[^A-Za-z0-9_-]", "", base).upper()
    return (clean or "VISUAL01")[:16]


def next_available_visual_name(deck: GemPresentationDeck, prefix: str | None = None) -> str:
    """Gap-recycling visual auto-numbering (01..99), matching Ch. 2 Set Default Names."""
    pfx = _sanitize_prefix(prefix or deck.default_visual_prefix)
    used_nums: set[int] = set()
    used_names = {s.name.upper() for s in deck.slides}
    pat = re.compile(rf"^{re.escape(pfx)}(\d{{2}})$")
    for s in deck.slides:
        m = pat.match(s.name.upper())
        if m:
            used_nums.add(int(m.group(1)))
    for n in range(1, MAX_DECK_VISUALS + 1):
        cand = f"{pfx}{n:02d}"
        if n not in used_nums and cand not in used_names:
            return cand
    raise ValueError(f"Deck reached {MAX_DECK_VISUALS}-visual cap for prefix '{pfx}'.")


def navigate_slide(
    deck: GemPresentationDeck, current_idx: int, delta: int
) -> tuple[int, str, bool]:
    """Step through visuals with Chapter 10 boundary guards.

    Returns ``(new_index, status_message, prompt_append_new)``.
    """
    n = len(deck.slides)
    if n == 0:
        return (0, "Deck is empty. Insert a visual or build a Quick-Start deck.", True)
    cur = max(0, min(n - 1, int(current_idx)))
    nxt = cur + int(delta)
    if nxt < 0:
        return (0, "At first visual (use Insert Before to prepend a visual).", False)
    if nxt >= n:
        return (n - 1, "At final visual (click + Add to append a new visual).", True)
    return (nxt, f"Visual {nxt + 1} of {n}: {deck.slides[nxt].name}", False)


def go_to_visual(deck: GemPresentationDeck, query: str) -> int | None:
    """Chapter 10 Go To matcher: supports 1-based index, exact name, or prefix type-ahead."""
    q = str(query or "").strip()
    if not q or not deck.slides:
        return None
    if q.isdigit():
        idx = int(q) - 1
        if 0 <= idx < len(deck.slides):
            return idx
        return None
    qu = q.upper()
    for i, s in enumerate(deck.slides):
        if s.name.upper() == qu:
            return i
    for i, s in enumerate(deck.slides):
        if s.name.upper().startswith(qu) or s.title.upper().startswith(qu):
            return i
    for i, s in enumerate(deck.slides):
        if qu in s.name.upper() or qu in s.title.upper():
            return i
    return None


def insert_visual(
    deck: GemPresentationDeck,
    slide: GemDeckSlide,
    *,
    current_idx: int = 0,
    order: str = "after",
    mode: str = "new",
    source_deck_ref: str = "",
    auto_resolve_conflict: bool = False,
) -> int:
    """Insert a New, Copied, or Referenced visual before/after current index."""
    if len(deck.slides) >= MAX_DECK_VISUALS:
        raise ValueError(f"Deck cannot exceed {MAX_DECK_VISUALS} visuals.")
    cand_name = _sanitize_visual_name(slide.name or next_available_visual_name(deck))
    existing = {s.name.upper() for s in deck.slides}
    if cand_name in existing:
        suggested = next_available_visual_name(deck)
        if not auto_resolve_conflict:
            raise NameConflictError(cand_name, suggested)
        cand_name = suggested
    cloned = GemDeckSlide.from_dict(slide.to_dict())
    cloned.name = cand_name
    m = str(mode or "new").lower()
    if m == "reference":
        cloned.link_mode = "reference"
        if source_deck_ref:
            cloned.source_deck_ref = str(source_deck_ref)
    else:
        cloned.link_mode = "owned"
        cloned.source_deck_ref = ""

    n = len(deck.slides)
    if n == 0:
        pos = 0
    else:
        cur = max(0, min(n - 1, int(current_idx)))
        pos = cur if str(order or "after").lower() == "before" else cur + 1
    deck.slides.insert(pos, cloned)
    return pos


def remove_visuals(
    deck: GemPresentationDeck,
    indices: Sequence[int],
    *,
    delete_files: bool = False,
    deck_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Remove selected visuals with Chapter 10's safe Delete Visual Files guard.

    Referenced visuals and external `asset_refs` are ALWAYS protected even when
    ``delete_files=True``.
    """
    unique = sorted({int(i) for i in indices if 0 <= int(i) < len(deck.slides)}, reverse=True)
    removed_names: list[str] = []
    deleted_files: list[str] = []
    protected_refs: list[str] = []
    base = Path(deck_dir) if deck_dir is not None else None

    for idx in unique:
        sl = deck.slides.pop(idx)
        removed_names.append(sl.name)
        if sl.link_mode == "reference":
            protected_refs.append(sl.name)
            continue
        protected_refs.extend(sl.asset_refs)
        if delete_files and base is not None:
            for ext in (".slide.json", ".pts.json"):
                fp = base / f"{sl.name}{ext}"
                if fp.exists() and fp.is_file():
                    try:
                        fp.unlink()
                        deleted_files.append(str(fp))
                    except OSError:
                        pass
    # Prune out-of-bounds queue indices cleanly
    max_i = len(deck.slides) - 1
    deck.output_queue.slide_indices = [i for i in deck.output_queue.slide_indices if 0 <= i <= max_i]
    return {
        "removed": list(reversed(removed_names)),
        "deleted_files": deleted_files,
        "protected_refs": protected_refs,
        "remaining": len(deck.slides),
    }


def move_visuals(
    deck: GemPresentationDeck, indices: Sequence[int], target_index: int
) -> list[int]:
    """Reorder one or more visuals to `target_index` while preserving relative order."""
    n = len(deck.slides)
    sel = sorted({int(i) for i in indices if 0 <= int(i) < n})
    if not sel:
        return []
    moving = [deck.slides[i] for i in sel]
    remaining = [s for i, s in enumerate(deck.slides) if i not in sel]
    tgt = max(0, min(len(remaining), int(target_index)))
    deck.slides = remaining[:tgt] + moving + remaining[tgt:]
    return list(range(tgt, tgt + len(moving)))


def rename_visual(deck: GemPresentationDeck, index: int, new_name: str) -> str:
    """Rename a visual at `index`, rejecting collisions with NameConflictError."""
    if not (0 <= index < len(deck.slides)):
        raise IndexError("Slide index out of range.")
    clean = _sanitize_visual_name(new_name)
    for i, s in enumerate(deck.slides):
        if i != index and s.name.upper() == clean:
            raise NameConflictError(clean, next_available_visual_name(deck))
    deck.slides[index].name = clean
    return clean


def clear_slide_backdrop(slide: GemDeckSlide) -> None:
    """Strip a per-slide backdrop override so the shared Master Background shows through."""
    slide.backdrop_override = None


def resolve_effective_background(
    deck: GemPresentationDeck, slide: GemDeckSlide, *, for_output: bool = False
) -> MasterBackgroundSpec | None:
    """Return effective background for rendering (never hidden during show/export)."""
    if slide.backdrop_override is not None:
        return slide.backdrop_override
    if not for_output and deck.hide_background_in_editor:
        return None
    return deck.master_background


def resolve_output_slide_sequence(
    deck: GemPresentationDeck, queue_spec: OutputQueueSpec | None = None
) -> list[int]:
    """Return concrete slide indices queued for Show, PDF, PNG batch, or Archive."""
    q = queue_spec or deck.output_queue
    n = len(deck.slides)
    if n == 0:
        return []
    valid = [i for i in q.slide_indices if 0 <= i < n]
    return valid if valid else list(range(n))


def check_copies_idle_reset(queue_spec: OutputQueueSpec, now_ts: float, idle_sec: float = 120.0) -> bool:
    """GEM Output 4.0 safety guard: reset Copies back to 1 after 2 minutes idle."""
    if queue_spec.copies > 1 and queue_spec.last_job_ts > 0.0 and (now_ts - queue_spec.last_job_ts) >= idle_sec:
        queue_spec.copies = 1
        return True
    return False


# ---------------------------------------------------------------------------
# Quick-Start Grounded Research Deck Builder (100% Live Telemetry)
# ---------------------------------------------------------------------------


def _compute_telemetry_digest(events: Sequence[Mapping[str, Any]], session_id: str) -> str:
    h = hashlib.sha384()
    h.update(str(session_id or "standby").encode("utf-8"))
    h.update(f"|n={len(events)}".encode("utf-8"))
    for ev in events[-64:]:
        h.update(
            f"|{ev.get('arm','')}:{ev.get('item_id','')}:{ev.get('correct','')}:{ev.get('phi4','')}".encode(
                "utf-8"
            )
        )
    return h.hexdigest()


def build_deck_from_live_session_and_fleet(
    events: Sequence[Mapping[str, Any]],
    hud: Any | None = None,
    *,
    spine: Any | None = None,
    fleet: Mapping[str, Any] | None = None,
    gem_paths: Sequence[str | Path] = (),
    session_id: str = "",
) -> GemPresentationDeck:
    """Phase 2 1-click bridge: compile live $GEM_SESSION evals + 4-OS Fleet + .GEM plates into one SHA-384 Deck."""
    sid = session_id or "unified-live"
    deck = build_quickstart_research_deck(events, hud, session_id=sid)
    fleet_ready = int((fleet or {}).get("targets_ready", 0))
    fleet_total = int((fleet or {}).get("targets_total", 4))
    fleet_sha = str((fleet or {}).get("sha384") or "")[:16]
    spine_snap = spine.snapshot() if (spine is not None and hasattr(spine, "snapshot")) else {}
    ring_mode = str((spine_snap.get("ring") or {}).get("backend") or "c99_ffi")
    wal_n = int((spine_snap.get("wal") or {}).get("entries") or 0)
    deck.title = f"Unified GEM OS Live Brief ({sid})"
    deck.slides.insert(
        1,
        GemDeckSlide(
            name="FLEET01",
            title=f"Rome OS 4-OS Fleet & C99 Spine ({fleet_ready}/{fleet_total} Ready)",
            kind="handout_summary",
            wordchart_lens="executive_highlights",
            speaker_notes="\n".join([
                f"Unified Spine: {ring_mode} ring | {wal_n} SHA-384 WAL entries.",
                f"Rome OS 4-OS Fleet: {fleet_ready}/{fleet_total} targets ready (SHA-384 {fleet_sha or 'local'}).",
                "Balma-Fitler C99 AES/VDI core + 4K PyCairo .GEM/.PTP vector bridge active.",
                "Constitutional guardrails: advisory_only=True, clinical_action_authorized=False.",
            ]),
        ),
    )
    for idx, gp in enumerate(list(gem_paths)[:4], start=1):
        p = Path(gp)
        if p.is_file():
            deck.slides.append(
                GemDeckSlide(
                    name=f"VDI{idx:02d}",
                    title=f"VDI 4K Vector Plate: {p.name}",
                    kind="vdi_metafile",
                    metafile_path=str(p),
                    speaker_notes=f"Clean-room Balma & Fitler PyCairo render of {p.name}.",
                )
            )
    if not gem_paths:
        deck.slides.append(
            GemDeckSlide(
                name="VDI01",
                title="Clean-Room GEM VDI Vector Proof Plate",
                kind="vdi_metafile",
                metafile_path="",
                speaker_notes="Synthetic Appendix-F validated GEM VDI vector plate rendered natively in PyCairo.",
            )
        )
    return deck


def build_quickstart_research_deck(
    events: Sequence[Mapping[str, Any]],
    hud: LiveHudTracker | None,
    *,
    session_id: str = "standby",
    palette_mode: str = "auto",
) -> GemPresentationDeck:
    """Build a 4-slide live presentation deck directly from the active GEM session."""
    sid = str(session_id or "standby")
    digest = _compute_telemetry_digest(events, sid)
    arms = hud.snapshot_arms() if hud is not None else []
    n_models = len(arms)
    if n_models == 0 and events:
        inferred = {
            str(e.get("arm") or e.get("model") or "").strip()
            for e in events
            if isinstance(e, Mapping)
        }
        inferred.discard("")
        n_models = len(inferred)
    n_events = len(events)
    subtitle = (
        f"Session {sid}  |  {n_models} models  |  {n_events} events  |  SHA-384 {digest[:12]}"
        if n_events > 0
        else f"Session {sid}  |  Standby (0 live events)"
    )
    bg = MasterBackgroundSpec(
        mode="graduated",
        step="linear",
        start_color="midnight_blue",
        end_color="obsidian",
        angle_deg=90,
        masthead_title="GEM RESEARCH PRESENTATION",
        masthead_subtitle=subtitle,
        show_masthead=True,
        show_border=True,
        show_provenance_bar=True,
        drop_shadow_enabled=True,
        shadow_dir="br",
        shadow_distance=2,
        shadow_opacity=2,
    )
    slides = [
        GemDeckSlide(
            name="VISUAL01",
            title="Executive Calibration Brief",
            kind="wordchart",
            wordchart_template="executive_banded",
            wordchart_lens="executive_highlights",
            speaker_notes="Lead with overall accuracy, top calibrated model, and overconfident error counts.",
        ),
        GemDeckSlide(
            name="VISUAL02",
            title="Accuracy vs. Phi_4 Sharpness",
            kind="graph",
            graph_type="line_bar",
            graph_dataset="models_accuracy",
            speaker_notes="Compare Accuracy % columns against Phi_4 sharpness to isolate overconfident errors.",
        ),
        GemDeckSlide(
            name="VISUAL03",
            title="4-Panel Calibration Matrix",
            kind="small_multiple_2x2",
            small_multiple_specs=[
                ["pie", "outcome_mix"],
                ["scatter", "calibration_scatter"],
                ["hbar", "models_accuracy"],
                ["map", "models_accuracy"],
            ],
            speaker_notes="Small-multiple view: Outcome Mix, Sharpness OLS Scatter, Leaderboard, and Family Choropleth.",
        ),
        GemDeckSlide(
            name="VISUAL04",
            title="Scoreboard & Discordance Outliers",
            kind="split_visual_graph",
            wordchart_template="split_visual_graph",
            wordchart_lens="discordance_outliers",
            graph_type="hbar",
            graph_dataset="models_accuracy",
            speaker_notes="Highlight discordant pairs and abliterated/low-margin outliers alongside ranked accuracy.",
        ),
    ]
    return GemPresentationDeck(
        name=f"{re.sub(r'[^A-Za-z0-9_-]', '', sid)[:18] or 'RESEARCH01'}",
        session_id=sid,
        purpose="Evaluate calibration, sharpness, and overconfident errors from verified GEM telemetry.",
        audience="AI safety researchers, model auditors, and evaluation reviewers",
        master_background=bg,
        visual_format=VisualFormatSpec(units="in", preset="screen_16_9", orientation="landscape"),
        slides=slides,
        output_queue=OutputQueueSpec(),
        palette_mode=palette_mode if palette_mode in ("auto", "optical", "litho_87") else "auto",
        sha384_anchor=digest,
    )


def build_math_audit_research_deck(
    events: Sequence[Mapping[str, Any]],
    hud: LiveHudTracker | None = None,
    *,
    session_id: str = "math-audit",
    palette_mode: str = "optical",
) -> GemPresentationDeck:
    """Build a 6-slide Formal Mathematical Audit Deck embedding all 5 Uniform Native Graphs Math Plates."""
    sid = str(session_id or "math-audit")
    digest = _compute_telemetry_digest(events, sid)
    bg = MasterBackgroundSpec(
        mode="graduated",
        step="linear",
        start_color="midnight_blue",
        end_color="obsidian",
        angle_deg=90,
        masthead_title="NUCLIDE RESEARCH ||| FORMAL MATH AUDIT",
        masthead_subtitle=f"Session {sid}  |  20/20 SymPy UGM-1..UGM-20  |  C99 Q0.15/Q16.16  |  SHA-384 {digest[:12]}",
        show_masthead=True,
        show_border=True,
        show_provenance_bar=True,
        drop_shadow_enabled=True,
        shadow_dir="br",
        shadow_distance=2,
        shadow_opacity=2,
    )
    slides = [
        GemDeckSlide(
            name="MATH01",
            title="Executive Calibration & Uncertainty Brief",
            kind="wordchart",
            wordchart_template="executive_banded",
            wordchart_lens="executive_highlights",
            speaker_notes="Grounded cohort accuracy with exact Wilson 95% CIs, Murphy Brier, and DeLong AUROC.",
        ),
        GemDeckSlide(
            name="MATH02",
            title="Reliability Diagram & Murphy 3-Way Brier",
            kind="graph",
            graph_type="line_bar",
            graph_dataset="math_reliability",
            speaker_notes="Exact Murphy 3-way Brier decomposition (Rel - Res + Unc) with Wilson 95% CI whiskers.",
        ),
        GemDeckSlide(
            name="MATH03",
            title="DeLong Exact AUROC & Paired Covariance",
            kind="graph",
            graph_type="hbar",
            graph_dataset="math_auroc_delong",
            speaker_notes="Sun & Xu O(N log N) DeLong AUROC with exact 95% CI and paired structural covariance.",
        ),
        GemDeckSlide(
            name="MATH04",
            title="Pairwise Exact McNemar & Holm-Bonferroni FWER",
            kind="graph",
            graph_type="hbar",
            graph_dataset="math_mcnemar",
            speaker_notes="Two-sided exact binomial discordance significance under Holm-Bonferroni FWER control.",
        ),
        GemDeckSlide(
            name="MATH05",
            title="Empirical Bernstein Anytime CS & Split Conformal",
            kind="graph",
            graph_type="line",
            graph_dataset="math_conformal_eb",
            speaker_notes="Variance-adaptive Empirical Bernstein CS ribbon vs. Hoeffding CS and finite-sample conformal q_90.",
        ),
        GemDeckSlide(
            name="MATH06",
            title="Kloster K_phi & Hoeffding-Ville Drift e-Process",
            kind="graph",
            graph_type="line",
            graph_dataset="math_kloster_martingale",
            speaker_notes="Anytime-valid Ville stopping boundary 1/alpha = 20 with sorted-knot K_phi and Capped-Tsallis KKT.",
        ),
    ]
    return GemPresentationDeck(
        name=f"MATH_{re.sub(r'[^A-Za-z0-9_-]', '', sid)[:14] or 'AUDIT01'}",
        session_id=sid,
        purpose="Present formally proved calibration, discrimination, significance, conformal, and sequential drift diagnostics.",
        audience="Frontier AI researchers, statisticians, and verification auditors",
        master_background=bg,
        visual_format=VisualFormatSpec(units="in", preset="screen_16_9", orientation="landscape"),
        slides=slides,
        output_queue=OutputQueueSpec(),
        palette_mode=palette_mode if palette_mode in ("auto", "optical", "litho_87") else "optical",
        sha384_anchor=digest,
    )


# ---------------------------------------------------------------------------
# Parametric Fountain, Drop Shadow & Slide PyCairo Renderer
# ---------------------------------------------------------------------------


def _swatch_rgb(name: str, fallback: tuple[float, float, float]) -> tuple[float, float, float]:
    return FOUNTAIN_COLOR_SWATCHES.get(str(name or "").lower(), fallback)


def _lerp_rgb(
    a: tuple[float, float, float], b: tuple[float, float, float], t: float
) -> tuple[float, float, float]:
    u = max(0.0, min(1.0, float(t)))
    return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u)


def render_fountain_backdrop(
    cr: cairo.Context,
    x: float,
    y: float,
    w: float,
    h: float,
    bg: MasterBackgroundSpec | None,
    *,
    theme: str = "dark",
    litho: bool = False,
    hide_background: bool = False,
) -> None:
    """Render clean-room parametric Fountain backdrop (Solid, Graduated, Radial, Center-Band)."""
    cr.save()
    cr.rectangle(x, y, w, h)
    cr.clip()

    base_dark = (0.06, 0.07, 0.095)
    base_light = (0.96, 0.955, 0.935)
    fallback_bg = base_light if (litho or theme == "light") else base_dark

    if hide_background or bg is None or bg.mode == "original":
        cr.set_source_rgb(*fallback_bg)
        cr.rectangle(x, y, w, h)
        cr.fill()
        cr.restore()
        return

    c0 = _swatch_rgb(bg.start_color, fallback_bg)
    c1 = _swatch_rgb(bg.end_color, base_dark)
    if litho and bg.start_color == "midnight_blue" and bg.end_color == "obsidian":
        # Keep Litho '87 crisp paper contrast unless the user picked light tones
        c0 = (0.95, 0.94, 0.90)
        c1 = (0.89, 0.90, 0.93)

    if bg.mode == "solid":
        cr.set_source_rgb(*c0)
        cr.rectangle(x, y, w, h)
        cr.fill()
    elif bg.mode == "radial":
        cx = x + w * 0.5
        cy = y + h * 0.5
        rad = math.hypot(w, h) * 0.56
        pat = cairo.RadialGradient(cx, cy, max(1.0, rad * 0.04), cx, cy, max(2.0, rad))
        stops = 8
        for i in range(stops + 1):
            t = i / float(stops)
            u = math.log1p(t * 9.0) / math.log(10.0) if bg.step == "log" else t
            r, g, b = _lerp_rgb(c0, c1, u)
            pat.add_color_stop_rgb(t, r, g, b)
        cr.set_source(pat)
        cr.rectangle(x, y, w, h)
        cr.fill()
    elif bg.mode == "center_band":
        # Utilities Ch. 3 Style #2: symmetric center-band blend
        pat = cairo.LinearGradient(x, y, x, y + h)
        pat.add_color_stop_rgb(0.0, *c0)
        pat.add_color_stop_rgb(0.5, *c1)
        pat.add_color_stop_rgb(1.0, *c0)
        cr.set_source(pat)
        cr.rectangle(x, y, w, h)
        cr.fill()
    else:
        # Graduated directional linear ramp (90 deg = top-to-bottom)
        rad = math.radians(float(bg.angle_deg % 360))
        dx = math.cos(rad)
        dy = math.sin(rad)
        cx = x + w * 0.5
        cy = y + h * 0.5
        half = 0.5 * (abs(w * dx) + abs(h * dy))
        pat = cairo.LinearGradient(cx - dx * half, cy - dy * half, cx + dx * half, cy + dy * half)
        stops = 8
        for i in range(stops + 1):
            t = i / float(stops)
            u = math.log1p(t * 9.0) / math.log(10.0) if bg.step == "log" else t
            r, g, b = _lerp_rgb(c0, c1, u)
            pat.add_color_stop_rgb(t, r, g, b)
        cr.set_source(pat)
        cr.rectangle(x, y, w, h)
        cr.fill()

    cr.restore()


def render_fountain_preview_surface(
    bg: MasterBackgroundSpec, *, size: int = 84, theme: str = "dark"
) -> cairo.ImageSurface:
    """Render compact Fountain preview tile with directional angle indicator arrow."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    cr = cairo.Context(surf)
    render_fountain_backdrop(cr, 0, 0, size, size, bg, theme=theme, hide_background=False)
    cr.set_source_rgba(1.0, 1.0, 1.0, 0.25 if theme == "dark" else 0.45)
    cr.set_line_width(1.2)
    cr.rectangle(1.0, 1.0, size - 2.0, size - 2.0)
    cr.stroke()
    if bg.mode == "graduated":
        cx = size * 0.5
        cy = size * 0.5
        r = size * 0.28
        ang = math.radians(float(bg.angle_deg % 360))
        x0, y0 = cx - math.cos(ang) * r, cy - math.sin(ang) * r
        x1, y1 = cx + math.cos(ang) * r, cy + math.sin(ang) * r
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.90)
        cr.set_line_width(2.0)
        cr.move_to(x0, y0)
        cr.line_to(x1, y1)
        cr.stroke()
        # Arrowhead
        head = 7.0
        for side in (-2.55, 2.55):
            cr.move_to(x1, y1)
            cr.line_to(x1 + math.cos(ang + side) * head, y1 + math.sin(ang + side) * head)
            cr.stroke()
    elif bg.mode == "radial":
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.78)
        cr.set_line_width(1.5)
        cr.arc(size * 0.5, size * 0.5, size * 0.22, 0.0, math.tau)
        cr.stroke()
    elif bg.mode == "center_band":
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.78)
        cr.set_line_width(1.5)
        cr.move_to(size * 0.22, size * 0.5)
        cr.line_to(size * 0.78, size * 0.5)
        cr.stroke()
    return surf


def _draw_drop_shadow_box(
    cr: cairo.Context,
    x: float,
    y: float,
    w: float,
    h: float,
    bg: MasterBackgroundSpec | None,
) -> None:
    if bg is None or not bg.drop_shadow_enabled:
        return
    step = 2.0 + bg.shadow_distance * 2.0
    dx = step if "r" in bg.shadow_dir else -step
    dy = step if "b" in bg.shadow_dir else -step
    alpha = 0.08 + bg.shadow_opacity * 0.065
    cr.save()
    cr.set_source_rgba(0.0, 0.0, 0.0, min(0.55, alpha))
    cr.rectangle(x + dx, y + dy, w, h)
    cr.fill()
    cr.restore()


def _format_provenance_label(
    deck: GemPresentationDeck,
    slide: GemDeckSlide,
    slide_index: int,
    queue_spec: OutputQueueSpec | None,
) -> str:
    q = queue_spec or deck.output_queue
    if q.file_label_pos == "off":
        return ""
    parts: list[str] = [f"{deck.name} / {slide.name} ({slide_index + 1}/{max(1, len(deck.slides))})"]
    if q.label_include_path and deck.source_path:
        parts.append(str(deck.source_path))
    if q.label_include_datetime:
        parts.append(datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    if q.label_include_sha384 and deck.sha384_anchor:
        parts.append(f"SHA-384 {deck.sha384_anchor[:12]}")
    return "  |  ".join(parts)


def _theme_is_light(theme: str | Mapping[str, Any] | None) -> bool:
    if isinstance(theme, Mapping):
        bg = theme.get("bg")
        if isinstance(bg, (list, tuple)) and len(bg) >= 3:
            return (0.299 * float(bg[0]) + 0.587 * float(bg[1]) + 0.114 * float(bg[2])) > 0.60
        return False
    return str(theme or "dark").lower() == "light"


def _theme_dict(theme: str | Mapping[str, Any] | None, litho: bool = False) -> dict[str, Any]:
    if isinstance(theme, Mapping) and not litho:
        return dict(theme)
    if litho or _theme_is_light(theme):
        return {"bg": (0.96, 0.96, 0.95), "ink": (0.09, 0.10, 0.13)}
    return {"bg": (0.085, 0.092, 0.112), "ink": (0.93, 0.95, 0.98)}


def render_deck_slide(
    cr: cairo.Context,
    w: float,
    h: float,
    deck: GemPresentationDeck,
    slide_index: int,
    events: Sequence[Mapping[str, Any]],
    hud: LiveHudTracker | None,
    *,
    theme: str | Mapping[str, Any] | None = "dark",
    app_look: str = "presentation_obsidian",
    graph_opts: Mapping[str, Any] | None = None,
    for_output: bool = False,
    edit_background_mode: bool = False,
    queue_spec: OutputQueueSpec | None = None,
) -> dict[str, Any]:
    """Render one complete slide (Master Background + Body + Provenance Strip)."""
    w = max(120.0, float(w))
    h = max(90.0, float(h))
    litho = (
        deck.palette_mode == "litho_87"
        or (deck.palette_mode == "auto" and app_look == "presentation_plate")
    )
    eff_theme = "light" if (litho or _theme_is_light(theme)) else "dark"
    sub_theme = _theme_dict(theme, litho=litho)
    ink = (0.09, 0.10, 0.13) if eff_theme == "light" else (0.93, 0.94, 0.97)
    muted = (0.36, 0.38, 0.44) if eff_theme == "light" else (0.64, 0.68, 0.76)
    blue = (0.14, 0.36, 0.84) if eff_theme == "light" else (0.23, 0.51, 0.96)
    pink = (0.78, 0.16, 0.45) if eff_theme == "light" else (0.93, 0.28, 0.60)

    has_slides = 0 <= slide_index < len(deck.slides)
    slide = deck.slides[slide_index] if has_slides else GemDeckSlide(name="MASTER", title="Master Background")
    eff_bg = deck.master_background if edit_background_mode else resolve_effective_background(
        deck, slide, for_output=for_output
    )
    hide_bg = (not for_output) and (not edit_background_mode) and deck.hide_background_in_editor and (
        slide.backdrop_override is None
    )
    # Derive masthead ink/muted contrast from ACTUAL top backdrop color so text is NEVER dark-on-dark
    if not hide_bg and eff_bg is not None and eff_bg.mode != "original":
        top_rgb = _swatch_rgb(eff_bg.start_color, (0.06, 0.07, 0.095))
        if litho and eff_bg.start_color == "midnight_blue" and eff_bg.end_color == "obsidian":
            top_rgb = (0.95, 0.94, 0.90)
        bg_is_dark = (0.299 * top_rgb[0] + 0.587 * top_rgb[1] + 0.114 * top_rgb[2]) < 0.52
    else:
        bg_is_dark = eff_theme != "light"
    ink = (0.94, 0.95, 0.98) if bg_is_dark else (0.09, 0.10, 0.13)
    muted = (0.68, 0.72, 0.80) if bg_is_dark else (0.36, 0.38, 0.44)
    blue = (0.32, 0.60, 0.98) if bg_is_dark else (0.14, 0.36, 0.84)
    pink = (0.95, 0.34, 0.64) if bg_is_dark else (0.78, 0.16, 0.45)

    cr.save()
    render_fountain_backdrop(cr, 0, 0, w, h, eff_bg, theme=eff_theme, litho=litho, hide_background=hide_bg)

    # Outer architectural margin frame (Master Background border)
    pad = max(10.0, min(w, h) * 0.028)
    if eff_bg is not None and eff_bg.show_border and not hide_bg:
        cr.set_source_rgba(ink[0], ink[1], ink[2], 0.20 if litho else 0.18)
        cr.set_line_width(1.0)
        cr.rectangle(pad * 0.5, pad * 0.5, w - pad, h - pad)
        cr.stroke()
        # Blue / Black / Pink optical registration bar top-left
        bar_h = max(12.0, h * 0.028)
        bar_w = max(3.0, w * 0.004)
        bx0 = pad * 0.95
        by0 = pad * 0.88
        for j, col in enumerate((blue, (0.05, 0.06, 0.08), pink)):
            cr.set_source_rgb(*col)
            cr.rectangle(bx0 + j * (bar_w + 1.5), by0, bar_w, bar_h)
            cr.fill()

    # Master Masthead strip
    top_y = pad * 0.9
    if eff_bg is not None and eff_bg.show_masthead and not hide_bg:
        mh_h = max(24.0, h * 0.072)
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(max(8.5, min(14.0, h * 0.024)))
        cr.set_source_rgb(*ink)
        cr.move_to(pad * 2.1, top_y + mh_h * 0.42)
        cr.show_text(eff_bg.masthead_title[:64])

        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(max(7.2, min(10.5, h * 0.017)))
        cr.set_source_rgb(*muted)
        cr.move_to(pad * 2.1, top_y + mh_h * 0.80)
        cr.show_text(eff_bg.masthead_subtitle[:96])

        # Right-side slide index badge
        badge = "MASTER BACKGROUND" if edit_background_mode else f"{slide.name}  ({slide_index + 1}/{max(1, len(deck.slides))})"
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(max(7.5, min(10.5, h * 0.017)))
        ext = cr.text_extents(badge)
        cr.set_source_rgb(*blue if not edit_background_mode else pink)
        cr.move_to(w - pad - ext.width - 2.0, top_y + mh_h * 0.56)
        cr.show_text(badge)

        cr.set_source_rgba(ink[0], ink[1], ink[2], 0.14)
        cr.set_line_width(0.8)
        cr.move_to(pad, top_y + mh_h)
        cr.line_to(w - pad, top_y + mh_h)
        cr.stroke()
        top_y += mh_h + max(6.0, h * 0.014)

    # Bottom provenance bar height
    foot_h = max(16.0, h * 0.042)
    body_x = pad
    body_y = top_y
    body_w = max(40.0, w - 2.0 * pad)
    body_h = max(40.0, h - body_y - foot_h - pad * 0.5)

    if edit_background_mode:
        # Show dashed safe content guide box so the user sees where slides sit over Master Background
        cr.save()
        cr.set_source_rgba(blue[0], blue[1], blue[2], 0.45)
        cr.set_dash([6.0, 5.0])
        cr.set_line_width(1.2)
        cr.rectangle(body_x, body_y, body_w, body_h)
        cr.stroke()
        cr.set_dash([])
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(max(10.0, min(16.0, h * 0.032)))
        msg = "Master Background Layer (Inherited by Every Slide)"
        ext = cr.text_extents(msg)
        cr.set_source_rgba(ink[0], ink[1], ink[2], 0.72)
        cr.move_to(body_x + (body_w - ext.width) * 0.5, body_y + body_h * 0.48)
        cr.show_text(msg)
        sub = f"Fountain: {eff_bg.mode} ({eff_bg.step}, {eff_bg.angle_deg} deg)  |  Start: {eff_bg.start_color} -> End: {eff_bg.end_color}"
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(max(8.5, min(11.5, h * 0.020)))
        ext2 = cr.text_extents(sub)
        cr.set_source_rgba(muted[0], muted[1], muted[2], 0.85)
        cr.move_to(body_x + (body_w - ext2.width) * 0.5, body_y + body_h * 0.56)
        cr.show_text(sub)
        cr.restore()
    elif has_slides:
        from .gem_graph_gallery import get_or_build_live_hud

        eff_hud = get_or_build_live_hud(events, hud) if (hud is None and events) else hud
        _draw_drop_shadow_box(cr, body_x, body_y, body_w, body_h, eff_bg)
        g_opts = normalize_graph_prefs(graph_opts or {})
        g_opts["palette_mode"] = deck.palette_mode

        cr.save()
        cr.translate(body_x, body_y)
        cr.rectangle(0, 0, body_w, body_h)
        cr.clip()

        if slide.kind == "wordchart":
            doc = build_wordchart_from_telemetry(
                events,
                eff_hud,
                lens_id=slide.wordchart_lens,
                template_id=slide.wordchart_template,
                session_id=deck.session_id,
            )
            if slide.title and doc.blocks:
                doc.blocks[0].text = slide.title
            render_wordchart_plate(
                cr, body_w, body_h, doc,
                palette_mode=deck.palette_mode, theme=sub_theme, app_look=app_look,
            )
        elif slide.kind == "graph":
            if str(slide.graph_dataset or "").startswith("math_"):
                from .gem_uniform_graphs import collect_math_plate

                ds = collect_math_plate(slide.graph_dataset, events=events, session_id=deck.session_id)
            else:
                ds = extract_graph_dataset(events, eff_hud, slide.graph_dataset, session_id=deck.session_id)
            g_local = dict(g_opts, graph_type=slide.graph_type, dataset=slide.graph_dataset)
            render_graph_gallery(
                cr, body_w, body_h, ds,
                opts=g_local, theme=sub_theme, app_look=app_look,
            )
        elif slide.kind == "split_visual_graph":
            doc = build_wordchart_from_telemetry(
                events,
                eff_hud,
                lens_id=slide.wordchart_lens,
                template_id="split_visual_graph",
                session_id=deck.session_id,
                embedded_graph_type=slide.graph_type,
                embedded_graph_dataset=slide.graph_dataset,
            )
            if str(slide.graph_dataset or "").startswith("math_"):
                from .gem_uniform_graphs import collect_math_plate

                ds = collect_math_plate(slide.graph_dataset, events=events, session_id=deck.session_id)
            else:
                ds = extract_graph_dataset(events, eff_hud, slide.graph_dataset, session_id=deck.session_id)
            g_local = dict(g_opts, graph_type=slide.graph_type, dataset=slide.graph_dataset)
            render_wordchart_plate(
                cr, body_w, body_h, doc,
                palette_mode=deck.palette_mode, theme=sub_theme, app_look=app_look,
                graph_dataset=ds, graph_opts=g_local,
            )
        elif slide.kind == "small_multiple_2x2":
            gap = max(6.0, min(body_w, body_h) * 0.018)
            cw = (body_w - gap) * 0.5
            ch = (body_h - gap) * 0.5
            specs = slide.small_multiple_specs[:4]
            # Render each quadrant at crisp logical 760x420 scaled cleanly into (cw, ch) so text never clips
            log_w, log_h = 760.0, 420.0
            for idx_cell, pair in enumerate(specs):
                gt = pair[0] if len(pair) > 0 else "line_bar"
                ds_id = pair[1] if len(pair) > 1 else "models_accuracy"
                cx = (idx_cell % 2) * (cw + gap)
                cy = (idx_cell // 2) * (ch + gap)
                if str(ds_id or "").startswith("math_"):
                    from .gem_uniform_graphs import collect_math_plate

                    ds = collect_math_plate(ds_id, events=events, session_id=deck.session_id)
                else:
                    ds = extract_graph_dataset(events, eff_hud, ds_id, session_id=deck.session_id)
                g_local = dict(g_opts, graph_type=gt, dataset=ds_id)
                cr.save()
                cr.translate(cx, cy)
                cr.rectangle(0, 0, cw, ch)
                cr.clip()
                cr.save()
                cr.scale(cw / log_w, ch / log_h)
                render_graph_gallery(cr, log_w, log_h, ds, opts=g_local, theme=sub_theme, app_look=app_look, font_scale=1.0)
                cr.restore()
                cr.set_source_rgba(ink[0], ink[1], ink[2], 0.18)
                cr.set_line_width(0.8)
                cr.rectangle(0.4, 0.4, cw - 0.8, ch - 0.8)
                cr.stroke()
                cr.restore()
        elif slide.kind == "vdi_metafile":
            from .gem_vdi_metafile import (
                build_synthetic_test_gem_metafile,
                parse_gem_metafile,
                parse_gem_metafile_bytes,
                render_gem_metafile_to_context,
            )

            mp = Path(slide.metafile_path) if slide.metafile_path else None
            if mp is not None and mp.is_file():
                vdoc = parse_gem_metafile(mp)
            else:
                vdoc = parse_gem_metafile_bytes(build_synthetic_test_gem_metafile(), source_name=f"{slide.name}.gem")
            is_dark = bool(sub_theme and sub_theme.get("is_dark", True))
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(max(13.0, min(22.0, body_h * 0.042)))
            cr.set_source_rgba(ink[0], ink[1], ink[2], 0.94)
            cr.move_to(12.0, max(20.0, body_h * 0.052))
            cr.show_text(slide.title or vdoc.source_name)
            top_off = max(30.0, body_h * 0.075)
            cr.save()
            cr.translate(0.0, top_off)
            render_gem_metafile_to_context(
                cr,
                vdoc,
                body_w,
                max(60.0, body_h - top_off),
                padding=18.0,
                background_rgb=None,
                invert_ink_for_dark_bg=is_dark,
            )
            cr.restore()
        else:
            # handout_summary
            doc = build_wordchart_from_telemetry(
                events,
                hud,
                lens_id=slide.wordchart_lens,
                template_id="executive_banded",
                session_id=deck.session_id,
            )
            if slide.speaker_notes:
                if isinstance(slide.speaker_notes, str):
                    doc.speaker_notes = [
                        ln.strip() for ln in slide.speaker_notes.splitlines() if ln.strip()
                    ]
                elif isinstance(slide.speaker_notes, (list, tuple)):
                    doc.speaker_notes = [str(ln).strip() for ln in slide.speaker_notes if str(ln).strip()]
            render_handout_page(
                cr, body_w, body_h, doc,
                palette_mode=deck.palette_mode, theme=sub_theme, app_look=app_look,
            )

        cr.restore()

    # Provenance Footer Strip (File Label: Off / Left / Center / Right)
    if eff_bg is None or eff_bg.show_provenance_bar or for_output:
        q = queue_spec or deck.output_queue
        label_txt = _format_provenance_label(deck, slide, slide_index, q)
        if label_txt:
            cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(max(6.8, min(9.5, h * 0.0155)))
            ext = cr.text_extents(label_txt)
            ly = h - max(6.0, pad * 0.42)
            if q.file_label_pos == "left":
                lx = pad
            elif q.file_label_pos == "right":
                lx = max(pad, w - pad - ext.width)
            else:
                lx = max(pad, (w - ext.width) * 0.5)
            cr.set_source_rgba(muted[0], muted[1], muted[2], 0.85)
            cr.move_to(lx, ly)
            cr.show_text(label_txt)

    cr.restore()
    return {
        "slide_index": slide_index,
        "slide_name": slide.name,
        "kind": slide.kind,
        "edit_background_mode": edit_background_mode,
        "hide_background": hide_bg,
    }


def render_slide_thumbnail_surface(
    deck: GemPresentationDeck,
    slide_index: int,
    events: Sequence[Mapping[str, Any]],
    hud: LiveHudTracker | None,
    *,
    width: int = 136,
    height: int = 80,
    theme: str = "dark",
    app_look: str = "presentation_obsidian",
) -> cairo.ImageSurface:
    """Render a crisp scaled thumbnail for the Deck filmstrip."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    cr = cairo.Context(surf)
    # Render at 4x logical size scaled cleanly down so miniature text/graphs stay sharp
    scale = 0.25
    cr.scale(scale, scale)
    render_deck_slide(
        cr, width / scale, height / scale, deck, slide_index, events, hud,
        theme=theme, app_look=app_look, for_output=True,
    )
    return surf


# ---------------------------------------------------------------------------
# GEM Output 4.0: 4-Mode Vector PDF, PNG Batch, .LIS Playlists & Archive
# ---------------------------------------------------------------------------


def save_output_list(out_path: str | Path, deck: GemPresentationDeck) -> Path:
    """Persist ordered GEM Output 4.0 playlist (`.lis.json`)."""
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    seq = resolve_output_slide_sequence(deck)
    payload = {
        "schema": "gem_output_lis_v1",
        "deck_name": deck.name,
        "deck_path": deck.source_path,
        "slide_indices": seq,
        "slide_names": [deck.slides[i].name for i in seq if 0 <= i < len(deck.slides)],
        "queue_spec": deck.output_queue.to_dict(),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    p.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return p


def load_output_list(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save_deck_json(out_path: str | Path, deck: GemPresentationDeck) -> Path:
    """Save a `.gemdeck.json` presentation manifest (Normal mode)."""
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    deck.source_path = str(p)
    deck.is_archive_copy = False
    p.write_text(json.dumps(deck.to_dict(), indent=2), encoding="utf-8")
    return p


def load_deck_json(path: str | Path) -> GemPresentationDeck:
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    deck = GemPresentationDeck.from_dict(data)
    deck.source_path = str(p)
    return deck


def export_deck_pdf(
    out_path: str | Path,
    deck: GemPresentationDeck,
    events: Sequence[Mapping[str, Any]],
    hud: LiveHudTracker | None,
    *,
    queue_spec: OutputQueueSpec | None = None,
    theme: str = "light",
    app_look: str = "presentation_obsidian",
    graph_opts: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Export deck to multi-page Vector PDF across all 4 GEM Output 4.0 Scale Modes.

    Modes:
      - ``scale_to_page``: 1 full slide fitted proportionally per page.
      - ``four_up``: 4 visuals per page (2x2 quadrant proof/handout sheet).
      - ``crop``: 1:1 physical slide dimensions centered and clipped to margins.
      - ``mosaic``: multi-page 1:1 poster tiling (mosaic_cols x mosaic_rows per slide).
    """
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    q = queue_spec or deck.output_queue
    seq = resolve_output_slide_sequence(deck, q)
    preset = VISUAL_FORMAT_BY_ID.get(deck.visual_format.preset, VISUAL_FORMAT_PRESETS[0])
    page_w, page_h = preset.page_points(deck.visual_format.orientation)
    margin = max(14.0, deck.visual_format.margin_in * 72.0)

    surf = cairo.PDFSurface(str(p), page_w, page_h)
    cr = cairo.Context(surf)
    pages_written = 0

    if not seq:
        cr.set_source_rgb(0.96, 0.96, 0.96)
        cr.rectangle(0, 0, page_w, page_h)
        cr.fill()
        cr.show_page()
        pages_written = 1
    elif q.scale_mode == "four_up":
        # 4 visuals per page in a crisp 2x2 proof sheet with center cut crosshairs
        gap = 18.0
        cell_w = (page_w - 2.0 * margin - gap) * 0.5
        cell_h = (page_h - 2.0 * margin - gap - 20.0) * 0.5
        for start in range(0, len(seq), 4):
            chunk = seq[start : start + 4]
            cr.set_source_rgb(0.98, 0.98, 0.97)
            cr.rectangle(0, 0, page_w, page_h)
            cr.fill()
            # Header strip
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(9.5)
            cr.set_source_rgb(0.14, 0.16, 0.22)
            cr.move_to(margin, margin * 0.72)
            cr.show_text(
                f"{deck.name}  |  4-to-a-Page Handout Sheet {(start // 4) + 1}  |  Visuals {start + 1}-{start + len(chunk)} of {len(seq)}"
            )
            # Subtle cut-line guides
            cr.set_source_rgba(0.55, 0.58, 0.65, 0.35)
            cr.set_line_width(0.5)
            cr.set_dash([3.0, 4.0])
            mid_x = page_w * 0.5
            mid_y = margin + 12.0 + cell_h + gap * 0.5
            cr.move_to(mid_x, margin + 8.0)
            cr.line_to(mid_x, page_h - margin)
            cr.move_to(margin, mid_y)
            cr.line_to(page_w - margin, mid_y)
            cr.stroke()
            cr.set_dash([])
            for j, sidx in enumerate(chunk):
                cx = margin + (j % 2) * (cell_w + gap)
                cy = margin + 12.0 + (j // 2) * (cell_h + gap)
                cr.save()
                cr.translate(cx, cy)
                cr.rectangle(0, 0, cell_w, cell_h)
                cr.clip()
                # Scale crisp full-resolution 960x540 vector slide proportionally into 4-Up quadrant
                cr.save()
                cr.scale(cell_w / 960.0, cell_h / 540.0)
                render_deck_slide(
                    cr, 960.0, 540.0, deck, sidx, events, hud,
                    theme=theme, app_look=app_look, graph_opts=graph_opts,
                    for_output=True, queue_spec=q,
                )
                cr.restore()
                cr.set_source_rgba(0.15, 0.18, 0.24, 0.35)
                cr.set_line_width(0.75)
                cr.rectangle(0.4, 0.4, cell_w - 0.8, cell_h - 0.8)
                cr.stroke()
                cr.restore()
            cr.show_page()
            pages_written += 1
    elif q.scale_mode == "mosaic":
        # Multi-page 1:1 poster tiling per slide (mosaic_cols x mosaic_rows)
        cols = max(1, int(q.mosaic_cols))
        rows = max(1, int(q.mosaic_rows))
        usable_w = max(72.0, page_w - 2.0 * margin)
        usable_h = max(72.0, page_h - 2.0 * margin)
        total_w = usable_w * cols
        total_h = usable_h * rows
        for sidx in seq:
            for r in range(rows):
                for c in range(cols):
                    cr.save()
                    cr.set_source_rgb(0.99, 0.99, 0.99)
                    cr.rectangle(0, 0, page_w, page_h)
                    cr.fill()
                    cr.rectangle(margin, margin, usable_w, usable_h)
                    cr.clip()
                    cr.translate(margin - c * usable_w, margin - r * usable_h)
                    render_deck_slide(
                        cr, total_w, total_h, deck, sidx, events, hud,
                        theme=theme, app_look=app_look, graph_opts=graph_opts,
                        for_output=True, queue_spec=q,
                    )
                    cr.restore()
                    # Tile trim mark label
                    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
                    cr.set_font_size(7.5)
                    cr.set_source_rgb(0.42, 0.44, 0.50)
                    cr.move_to(margin, page_h - margin * 0.35)
                    cr.show_text(
                        f"MOSAIC TILE R{r + 1}C{c + 1} ({cols}x{rows})  |  {deck.slides[sidx].name}"
                    )
                    cr.show_page()
                    pages_written += 1
    elif q.scale_mode == "crop":
        # 1:1 physical 16:9 canvas centered and clipped to printable bounds
        phys_w, phys_h = 960.0, 540.0
        for sidx in seq:
            cr.save()
            cr.rectangle(margin, margin, page_w - 2.0 * margin, page_h - 2.0 * margin)
            cr.clip()
            ox = (page_w - phys_w) * 0.5
            oy = (page_h - phys_h) * 0.5
            cr.translate(ox, oy)
            render_deck_slide(
                cr, phys_w, phys_h, deck, sidx, events, hud,
                theme=theme, app_look=app_look, graph_opts=graph_opts,
                for_output=True, queue_spec=q,
            )
            cr.restore()
            cr.show_page()
            pages_written += 1
    else:
        # scale_to_page (1-up fitted proportionally)
        for sidx in seq:
            sl = deck.slides[sidx]
            ori = deck.visual_format.orientation if sl.orientation == "inherit" else sl.orientation
            pw, ph = preset.page_points(ori)
            surf.set_size(pw, ph)
            render_deck_slide(
                cr, pw, ph, deck, sidx, events, hud,
                theme=theme, app_look=app_look, graph_opts=graph_opts,
                for_output=True, queue_spec=q,
            )
            cr.show_page()
            pages_written += 1

    surf.finish()
    return {
        "path": str(p),
        "pages": pages_written,
        "slides_exported": len(seq),
        "scale_mode": q.scale_mode,
        "sha384": hashlib.sha384(p.read_bytes()).hexdigest(),
    }


def export_deck_png_batch(
    out_dir: str | Path,
    deck: GemPresentationDeck,
    events: Sequence[Mapping[str, Any]],
    hud: LiveHudTracker | None,
    *,
    queue_spec: OutputQueueSpec | None = None,
    width: int = 1600,
    height: int = 900,
    theme: str = "dark",
    app_look: str = "presentation_obsidian",
    graph_opts: Mapping[str, Any] | None = None,
) -> list[Path]:
    """Export queued slides as 2x HiDPI PNG plates into `out_dir`."""
    d = Path(out_dir)
    d.mkdir(parents=True, exist_ok=True)
    seq = resolve_output_slide_sequence(deck, queue_spec)
    paths: list[Path] = []
    for pos, sidx in enumerate(seq, 1):
        sl = deck.slides[sidx]
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        cr = cairo.Context(surf)
        render_deck_slide(
            cr, width, height, deck, sidx, events, hud,
            theme=theme, app_look=app_look, graph_opts=graph_opts,
            for_output=True, queue_spec=queue_spec,
        )
        fp = d / f"{pos:02d}_{sl.name}.png"
        surf.write_to_png(str(fp))
        paths.append(fp)
    return paths


def save_deck_archive(
    archive_path: str | Path,
    deck: GemPresentationDeck,
    events: Sequence[Mapping[str, Any]],
    hud: LiveHudTracker | None,
    *,
    theme: str = "dark",
    app_look: str = "presentation_obsidian",
    graph_opts: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Save As -> Archive: frozen self-contained `.zip` bundle with SHA-384 job manifest."""
    p = Path(archive_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    manifest_files: dict[str, str] = {}

    frozen_deck = GemPresentationDeck.from_dict(deck.to_dict())
    # Resolve all references to owned snapshots inside the frozen archive
    for sl in frozen_deck.slides:
        sl.link_mode = "owned"
        sl.source_deck_ref = ""
    frozen_deck.master_background.link_mode = "owned"
    frozen_deck.master_background.source_ref = ""

    with zipfile.ZipFile(p, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        deck_bytes = json.dumps(frozen_deck.to_dict(), indent=2).encode("utf-8")
        zf.writestr("deck.gemdeck.json", deck_bytes)
        manifest_files["deck.gemdeck.json"] = hashlib.sha384(deck_bytes).hexdigest()

        # Render frozen PNG snapshot for each visual
        for idx, sl in enumerate(frozen_deck.slides):
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1280, 720)
            cr = cairo.Context(surf)
            render_deck_slide(
                cr, 1280, 720, frozen_deck, idx, events, hud,
                theme=theme, app_look=app_look, graph_opts=graph_opts,
                for_output=True,
            )
            buf = io.BytesIO()
            surf.write_to_png(buf)
            png_bytes = buf.getvalue()
            rel = f"slides/{idx + 1:02d}_{sl.name}.png"
            zf.writestr(rel, png_bytes)
            manifest_files[rel] = hashlib.sha384(png_bytes).hexdigest()

        # Include Markdown handout summary
        doc = build_wordchart_from_telemetry(events, hud, session_id=frozen_deck.session_id)
        md_bytes = build_handout_markdown(doc).encode("utf-8")
        zf.writestr("handout.md", md_bytes)
        manifest_files["handout.md"] = hashlib.sha384(md_bytes).hexdigest()

        job_manifest = {
            "schema": "gem_presentation_archive_job_v1",
            "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "deck_name": frozen_deck.name,
            "session_id": frozen_deck.session_id,
            "slide_count": len(frozen_deck.slides),
            "sha384_anchor": frozen_deck.sha384_anchor,
            "files_sha384": manifest_files,
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }
        job_bytes = json.dumps(job_manifest, indent=2).encode("utf-8")
        zf.writestr("job_manifest.json", job_bytes)

    return {
        "archive_path": str(p),
        "archive_sha384": hashlib.sha384(p.read_bytes()).hexdigest(),
        "file_count": len(manifest_files) + 1,
        "manifest": job_manifest,
    }


def load_deck_archive(archive_path: str | Path) -> tuple[GemPresentationDeck, dict[str, Any]]:
    """Open a frozen Archive into an untitled working copy (original archive stays untouched)."""
    p = Path(archive_path)
    with zipfile.ZipFile(p, "r") as zf:
        job = json.loads(zf.read("job_manifest.json").decode("utf-8"))
        # Verify SHA-384 integrity of every archived member
        for rel, expected in (job.get("files_sha384") or {}).items():
            actual = hashlib.sha384(zf.read(rel)).hexdigest()
            if actual != expected:
                raise ValueError(f"Archive SHA-384 mismatch on '{rel}'.")
        deck_raw = json.loads(zf.read("deck.gemdeck.json").decode("utf-8"))
    deck = GemPresentationDeck.from_dict(deck_raw)
    deck.name = f"UNTITLED_{deck.name}"[:24]
    deck.source_path = ""
    deck.is_archive_copy = True
    return deck, job


# ---------------------------------------------------------------------------
# Lazy-Imported GTK3 Fullscreen Slide Show & Presentation Deck Studio View
# ---------------------------------------------------------------------------


def _import_gtk():
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    return Gtk, Gdk, GLib


class GemSlideShowWindow:
    """Zero-chrome GEM Output 4.0 Fullscreen On-Screen Slide Show Runner."""

    def __init__(
        self,
        deck: GemPresentationDeck,
        events: Sequence[Mapping[str, Any]],
        hud: LiveHudTracker | None,
        *,
        queue_spec: OutputQueueSpec | None = None,
        theme: str = "dark",
        app_look: str = "presentation_obsidian",
        graph_opts: Mapping[str, Any] | None = None,
        fullscreen: bool = True,
    ) -> None:
        Gtk, Gdk, GLib = _import_gtk()
        self._Gtk = Gtk
        self._Gdk = Gdk
        self._GLib = GLib
        self.deck = deck
        self.events = list(events)
        self.hud = hud
        self.queue_spec = queue_spec or deck.output_queue
        self.theme = theme
        self.app_look = app_look
        self.graph_opts = dict(graph_opts or {})
        self.sequence = resolve_output_slide_sequence(deck, self.queue_spec)
        self.cursor = 0
        self._timer_id: int | None = None

        self.window = Gtk.Window(title=f"GEM Slide Show - {deck.name}")
        self.window.set_default_size(1280, 720)
        self.window.set_decorated(not fullscreen)
        self.canvas = Gtk.DrawingArea()
        self.canvas.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.KEY_PRESS_MASK)
        self.canvas.connect("draw", self._on_draw)
        self.canvas.connect("button-press-event", self._on_click)
        self.window.add(self.canvas)
        self.window.connect("key-press-event", self._on_key)
        self.window.connect("destroy", self._on_destroy)
        if fullscreen:
            self.window.fullscreen()
        self._arm_timer()

    def _arm_timer(self) -> None:
        self._cancel_timer()
        if self.queue_spec.screen_advance == "time" and self.sequence:
            ms = max(250, int(self.queue_spec.screen_pause_sec) * 1000)
            self._timer_id = self._GLib.timeout_add(ms, self._on_timer_tick)

    def _cancel_timer(self) -> None:
        if self._timer_id is not None:
            try:
                self._GLib.source_remove(self._timer_id)
            except Exception:
                pass
            self._timer_id = None

    def _on_destroy(self, *_a: Any) -> None:
        self._cancel_timer()

    def _on_timer_tick(self) -> bool:
        if not self.advance(1):
            self.window.close()
            return False
        return True

    def advance(self, delta: int) -> bool:
        """Advance slide show; returns False when end reached without repeat."""
        if not self.sequence:
            return False
        nxt = self.cursor + int(delta)
        if nxt < 0:
            self.cursor = len(self.sequence) - 1 if self.queue_spec.screen_repeat else 0
        elif nxt >= len(self.sequence):
            if self.queue_spec.screen_repeat:
                self.cursor = 0
            else:
                return False
        else:
            self.cursor = nxt
        self.canvas.queue_draw()
        return True

    def _on_click(self, _w: Any, ev: Any) -> bool:
        btn = int(getattr(ev, "button", 1))
        if btn == 3:
            self.advance(-1)
        else:
            if not self.advance(1):
                self.window.close()
        return True

    def _on_key(self, _w: Any, ev: Any) -> bool:
        Gdk = self._Gdk
        kv = int(getattr(ev, "keyval", 0))
        if kv == Gdk.KEY_Escape:
            self.window.close()
            return True
        if kv in (
            Gdk.KEY_space,
            Gdk.KEY_Return,
            Gdk.KEY_KP_Enter,
            Gdk.KEY_Page_Down,
            Gdk.KEY_Tab,
            Gdk.KEY_Right,
            Gdk.KEY_Down,
        ):
            if not self.advance(1):
                self.window.close()
            return True
        if kv in (
            Gdk.KEY_ISO_Left_Tab,
            Gdk.KEY_Page_Up,
            Gdk.KEY_BackSpace,
            Gdk.KEY_Left,
            Gdk.KEY_Up,
        ):
            self.advance(-1)
            return True
        return False

    def _on_draw(self, widget: Any, cr: cairo.Context) -> bool:
        alloc = widget.get_allocation()
        w = max(120, int(alloc.width))
        h = max(90, int(alloc.height))
        if not self.sequence:
            cr.set_source_rgb(0.06, 0.07, 0.09)
            cr.rectangle(0, 0, w, h)
            cr.fill()
            return True
        sidx = self.sequence[self.cursor]
        # Balma Ch 5 offscreen MFDB cache per slide (drops 59ms small-multiple redraw -> <1ms)
        cache: dict[tuple[int, int, int], cairo.ImageSurface] = getattr(self, "_slide_mfdb_cache", None)
        if cache is None:
            cache = {}
            self._slide_mfdb_cache = cache
        key = (sidx, w, h)
        surf = cache.get(key)
        if surf is None:
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
            bcr = cairo.Context(surf)
            render_deck_slide(
                bcr, w, h, self.deck, sidx, self.events, self.hud,
                theme=self.theme, app_look=self.app_look, graph_opts=self.graph_opts,
                for_output=True, queue_spec=self.queue_spec,
            )
            surf.flush()
            if len(cache) >= 12:
                cache.pop(next(iter(cache)))
            cache[key] = surf
        cr.set_source_surface(surf, 0.0, 0.0)
        cr.paint()
        return True

    def show(self) -> None:
        self.window.show_all()


class GemPresentationDeckView:
    """Dedicated Full-Panel GEM Presentation Deck, Master Background & Output Studio."""

    def __init__(
        self,
        *,
        get_deck_prefs: Callable[[], dict[str, Any]],
        on_update_deck_prefs: Callable[[dict[str, Any]], None],
        get_graph_prefs: Callable[[], dict[str, Any]],
        get_app_look: Callable[[], str],
        on_export_pdf: Callable[[GemPresentationDeck, OutputQueueSpec], Any] | None = None,
        on_export_png_batch: Callable[[GemPresentationDeck, OutputQueueSpec], Any] | None = None,
        on_export_archive: Callable[[GemPresentationDeck], Any] | None = None,
        on_start_show: Callable[[GemPresentationDeck, OutputQueueSpec], Any] | None = None,
    ) -> None:
        Gtk, Gdk, GLib = _import_gtk()
        self._Gtk = Gtk
        self._Gdk = Gdk
        self._GLib = GLib
        self._get_deck_prefs = get_deck_prefs
        self._on_update_deck_prefs = on_update_deck_prefs
        self._get_graph_prefs = get_graph_prefs
        self._get_app_look = get_app_look
        self._on_export_pdf = on_export_pdf
        self._on_export_png_batch = on_export_png_batch
        self._on_export_archive = on_export_archive
        self._on_start_show = on_start_show

        self._events: list[Mapping[str, Any]] = []
        self._hud: LiveHudTracker | None = None
        self._session_id: str = "standby"
        self._theme: str = "dark"
        self._edit_background_mode: bool = False
        self._current_idx: int = 0
        self._deck: GemPresentationDeck = build_quickstart_research_deck([], None, session_id="standby")
        self._syncing_controls: bool = False
        from .gem_balma_vdi_opt import SlideProjectorCompositor
        self._compositor = SlideProjectorCompositor()
        self._thumb_widgets: list[tuple[Any, Any, Any]] = []
        self._thumb_surfs: list[Any] = []
        self._thumb_keys: list[str] = []

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._build_ui()

    def _btn(self, label: str, *, css: str = "gem-dk-btn", tip: str = "", cb: Callable[..., Any] | None = None):
        b = self._Gtk.Button(label=label)
        b.set_relief(self._Gtk.ReliefStyle.NONE)
        b.set_can_focus(False)
        b.get_style_context().add_class(css)
        if tip:
            b.set_tooltip_text(tip)
        if cb is not None:
            b.connect("clicked", cb)
        return b

    def _build_ui(self) -> None:
        Gtk = self._Gtk
        Gdk = self._Gdk

        # ---- Top Bar: Deck Actions, Mode Toggle & Output/Show ----
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        bar.get_style_context().add_class("gem-dk-bar")

        self.deck_title_lbl = Gtk.Label(label="Decks", xalign=0)
        self.deck_title_lbl.get_style_context().add_class("gem-dk-sec-hdr")
        bar.pack_start(self.deck_title_lbl, False, False, 2)

        self.btn_quickstart = self._btn(
            "Quick 4-Slide", tip="Rebuild 4-slide live telemetry deck from active GEM session",
            cb=lambda *_: self.rebuild_quickstart(),
        )
        bar.pack_start(self.btn_quickstart, False, False, 0)

        self.btn_edit_bg = self._btn(
            "Edit Background", tip="Toggle between Edit Visual and presentation-wide Master Background",
            cb=lambda *_: self.toggle_edit_background(),
        )
        bar.pack_start(self.btn_edit_bg, False, False, 0)

        self.btn_hide_bg = self._btn(
            "Hide Bg", tip="Suppress Master Background redraws while editing (auto-restored on Show/Export)",
            cb=lambda *_: self.toggle_hide_background(),
        )
        bar.pack_start(self.btn_hide_bg, False, False, 0)

        self.btn_goto = self._btn(
            "Go To", tip="Jump to a visual by number or name (Chapter 10 Go To)",
            cb=lambda *_: self._open_goto_popover(),
        )
        bar.pack_start(self.btn_goto, False, False, 0)

        self.btn_palette = self._btn(
            "Palette: Auto", tip="Cycle Optical Dark vs Litho '87 paper palette",
            cb=lambda *_: self._cycle_palette(),
        )
        bar.pack_start(self.btn_palette, False, False, 0)

        self.btn_inspector = self._btn(
            "Inspector", tip="Toggle Master Background, Slide & Output Inspector",
            cb=lambda *_: self._toggle_inspector(),
        )
        bar.pack_end(self.btn_inspector, False, False, 0)

        self.btn_start_show = self._btn(
            "Start Show", css="gem-dk-btn-pink",
            tip="Launch Fullscreen On-Screen Slide Show (Key or Timed + Repeat until Esc)",
            cb=lambda *_: self._trigger_show(),
        )
        bar.pack_end(self.btn_start_show, False, False, 0)

        self.btn_export_archive = self._btn(
            "Archive .zip", tip="Save As Archive: frozen self-contained deck + SHA-384 job_manifest.json",
            cb=lambda *_: self._trigger_archive(),
        )
        bar.pack_end(self.btn_export_archive, False, False, 0)

        self.btn_export_pdf = self._btn(
            "Export PDF", tip="Export Vector PDF (1-Up, 4-to-a-Page, Crop, or Mosaic)",
            cb=lambda *_: self._trigger_pdf(),
        )
        bar.pack_end(self.btn_export_pdf, False, False, 0)

        self.widget.pack_start(bar, False, False, 0)

        # ---- Main 3-Region Workspace: Left Filmstrip | Center Stage | Right Inspector ----
        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)

        # Left Filmstrip
        strip_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        strip_col.set_size_request(170, -1)
        strip_col.get_style_context().add_class("gem-dk-strip")

        strip_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
        strip_hdr.pack_start(self._btn("+ Slide", tip="Insert new slide after current", cb=lambda *_: self.add_slide("wordchart")), True, True, 0)
        strip_hdr.pack_start(self._btn("Copy", tip="Copy current slide (Chapter 10 Copy)", cb=lambda *_: self.duplicate_current_slide()), False, False, 0)
        strip_hdr.pack_start(self._btn("Up", tip="Move slide up", cb=lambda *_: self.move_current_slide(-1)), False, False, 0)
        strip_hdr.pack_start(self._btn("Dn", tip="Move slide down", cb=lambda *_: self.move_current_slide(1)), False, False, 0)
        strip_col.pack_start(strip_hdr, False, False, 0)

        self.filmstrip_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        sw_strip = Gtk.ScrolledWindow()
        sw_strip.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sw_strip.add(self.filmstrip_box)
        strip_col.pack_start(sw_strip, True, True, 0)

        strip_foot = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        strip_foot.pack_start(self._btn("Rename", tip="Rename current visual", cb=lambda *_: self._open_rename_popover()), True, True, 0)
        strip_foot.pack_start(self._btn("Remove", tip="Remove current visual from deck (files preserved)", cb=lambda *_: self.remove_current_slide()), True, True, 0)
        strip_col.pack_start(strip_foot, False, False, 0)

        body.pack_start(strip_col, False, False, 0)

        # Center Stage
        stage_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.canvas = Gtk.DrawingArea()
        self.canvas.set_size_request(360, 220)
        self.canvas.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.canvas.connect("draw", self._on_draw_canvas)
        stage_col.pack_start(self.canvas, True, True, 0)

        # Bottom Navigation & Readout Strip
        nav = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        nav.get_style_context().add_class("gem-dk-readout")
        nav.pack_start(self._btn("< Prev", tip="Previous Visual (PgUp)", cb=lambda *_: self.step_slide(-1)), False, False, 0)
        nav.pack_start(self._btn("Next >", tip="Next Visual (PgDn)", cb=lambda *_: self.step_slide(1)), False, False, 0)
        self.status_lbl = Gtk.Label(label="Visual 1 of 4", xalign=0)
        nav.pack_start(self.status_lbl, True, True, 4)
        stage_col.pack_start(nav, False, False, 0)

        body.pack_start(stage_col, True, True, 0)

        # Right Collapsible Inspector (Master Background, Slide Props, Output Settings)
        self.inspector_scroll = Gtk.ScrolledWindow()
        self.inspector_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.inspector_scroll.set_size_request(264, -1)
        self.inspector_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.inspector_box.get_style_context().add_class("gem-dk-inspector")
        self._build_inspector()
        self.inspector_scroll.add(self.inspector_box)
        body.pack_start(self.inspector_scroll, False, False, 0)

        self.widget.pack_start(body, True, True, 0)
        self._rebuild_filmstrip()
        self._sync_inspector_from_state()

    def _build_inspector(self) -> None:
        Gtk = self._Gtk

        def hdr(text: str) -> Any:
            l = Gtk.Label(label=text, xalign=0)
            l.get_style_context().add_class("gem-dk-sec-hdr")
            self.inspector_box.pack_start(l, False, False, 2)
            return l

        # 1. Slide Kind & Content
        hdr("SLIDE PROPERTIES")
        self.slide_title_entry = Gtk.Entry()
        self.slide_title_entry.set_placeholder_text("Slide Title")
        self.slide_title_entry.connect("changed", self._on_slide_field_changed)
        self.inspector_box.pack_start(self.slide_title_entry, False, False, 0)

        self.kind_combo = Gtk.ComboBoxText()
        for k, lbl in (
            ("wordchart", "Wordchart Brief"),
            ("graph", "10-Type Live Graph"),
            ("split_visual_graph", "Split Brief + Graph"),
            ("small_multiple_2x2", "2x2 Small-Multiple Grid"),
            ("handout_summary", "Full Handout Page"),
        ):
            self.kind_combo.append(k, lbl)
        self.kind_combo.connect("changed", self._on_slide_field_changed)
        self.inspector_box.pack_start(self.kind_combo, False, False, 0)

        self.graph_type_combo = Gtk.ComboBoxText()
        for g in GEM_GRAPH_TYPES:
            self.graph_type_combo.append(g.id, f"Graph: {g.label}")
        self.graph_type_combo.connect("changed", self._on_slide_field_changed)
        self.inspector_box.pack_start(self.graph_type_combo, False, False, 0)

        self.graph_ds_combo = Gtk.ComboBoxText()
        for d in GEM_GRAPH_DATASETS:
            self.graph_ds_combo.append(d.id, f"Lens: {d.label}")
        self.graph_ds_combo.connect("changed", self._on_slide_field_changed)
        self.inspector_box.pack_start(self.graph_ds_combo, False, False, 0)

        self.wc_tpl_combo = Gtk.ComboBoxText()
        for t in GEM_WORDCHART_TEMPLATES:
            self.wc_tpl_combo.append(t.id, f"Template: {t.label}")
        self.wc_tpl_combo.connect("changed", self._on_slide_field_changed)
        self.inspector_box.pack_start(self.wc_tpl_combo, False, False, 0)

        # Per-slide backdrop cover override
        ov_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        ov_row.pack_start(
            self._btn("Solid Cover", tip="Mask Master Background on this slide only", cb=lambda *_: self._mask_current_slide()),
            True, True, 0,
        )
        ov_row.pack_start(
            self._btn("Clear Backdrop", tip="Restore shared Master Background on this slide", cb=lambda *_: self._clear_current_slide_backdrop()),
            True, True, 0,
        )
        self.inspector_box.pack_start(ov_row, False, False, 0)

        # 2. Master Background & Fountain Engine
        hdr("MASTER BACKGROUND & FOUNTAIN")
        f_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.fountain_preview = Gtk.DrawingArea()
        self.fountain_preview.set_size_request(62, 62)
        self.fountain_preview.connect("draw", self._on_draw_fountain_preview)
        f_row.pack_start(self.fountain_preview, False, False, 0)

        f_ctrls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self.fountain_mode_combo = Gtk.ComboBoxText()
        for m, lbl in (
            ("graduated", "Graduated Linear"),
            ("radial", "Radial Center"),
            ("center_band", "Center-Band"),
            ("solid", "Solid Color"),
            ("original", "Theme Matte"),
        ):
            self.fountain_mode_combo.append(m, lbl)
        self.fountain_mode_combo.connect("changed", self._on_bg_field_changed)
        f_ctrls.pack_start(self.fountain_mode_combo, False, False, 0)

        self.fountain_step_combo = Gtk.ComboBoxText()
        self.fountain_step_combo.append("linear", "Step: Linear")
        self.fountain_step_combo.append("log", "Step: Logarithmic")
        self.fountain_step_combo.connect("changed", self._on_bg_field_changed)
        f_ctrls.pack_start(self.fountain_step_combo, False, False, 0)
        f_row.pack_start(f_ctrls, True, True, 0)
        self.inspector_box.pack_start(f_row, False, False, 0)

        col_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.bg_start_combo = Gtk.ComboBoxText()
        self.bg_end_combo = Gtk.ComboBoxText()
        for cname in FOUNTAIN_COLOR_ORDER:
            nice = cname.replace("_", " ").title()
            self.bg_start_combo.append(cname, f"1: {nice}")
            self.bg_end_combo.append(cname, f"2: {nice}")
        self.bg_start_combo.connect("changed", self._on_bg_field_changed)
        self.bg_end_combo.connect("changed", self._on_bg_field_changed)
        col_row.pack_start(self.bg_start_combo, True, True, 0)
        col_row.pack_start(self.bg_end_combo, True, True, 0)
        self.inspector_box.pack_start(col_row, False, False, 0)

        ang_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        ang_row.pack_start(self._btn("-5 deg", cb=lambda *_: self._nudge_angle(-5)), False, False, 0)
        ang_row.pack_start(self._btn("-1", cb=lambda *_: self._nudge_angle(-1)), False, False, 0)
        self.angle_lbl = Gtk.Label(label="90 deg")
        ang_row.pack_start(self.angle_lbl, True, True, 0)
        ang_row.pack_start(self._btn("+1", cb=lambda *_: self._nudge_angle(1)), False, False, 0)
        ang_row.pack_start(self._btn("+5 deg", cb=lambda *_: self._nudge_angle(5)), False, False, 0)
        self.inspector_box.pack_start(ang_row, False, False, 0)

        self.shadow_chk = Gtk.CheckButton(label="Drop Shadow on Visual Frame")
        self.shadow_chk.connect("toggled", self._on_bg_field_changed)
        self.inspector_box.pack_start(self.shadow_chk, False, False, 0)

        # 3. GEM Output 4.0: Print Scale, Slide Show & Provenance
        hdr("OUTPUT 4.0 & SLIDE SHOW")
        self.scale_mode_combo = Gtk.ComboBoxText()
        for sid, lbl in (
            ("scale_to_page", "PDF: Scale to Page (1-Up)"),
            ("four_up", "PDF: 4 to a Page (Handout)"),
            ("mosaic", "PDF: Mosaic Poster (2x2)"),
            ("crop", "PDF: Crop to Page (1:1)"),
        ):
            self.scale_mode_combo.append(sid, lbl)
        self.scale_mode_combo.connect("changed", self._on_output_field_changed)
        self.inspector_box.pack_start(self.scale_mode_combo, False, False, 0)

        self.preset_combo = Gtk.ComboBoxText()
        for p in VISUAL_FORMAT_PRESETS:
            self.preset_combo.append(p.id, f"Format: {p.label}")
        self.preset_combo.connect("changed", self._on_output_field_changed)
        self.inspector_box.pack_start(self.preset_combo, False, False, 0)

        show_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.show_adv_combo = Gtk.ComboBoxText()
        self.show_adv_combo.append("key", "Show: Key Step")
        self.show_adv_combo.append("time", "Show: Timed")
        self.show_adv_combo.connect("changed", self._on_output_field_changed)
        show_row.pack_start(self.show_adv_combo, True, True, 0)

        self.pause_spin = Gtk.SpinButton.new_with_range(0, 99, 1)
        self.pause_spin.set_value(5)
        self.pause_spin.set_tooltip_text("Seconds per slide in Timed Slide Show (0-99s)")
        self.pause_spin.connect("value-changed", self._on_output_field_changed)
        show_row.pack_start(self.pause_spin, False, False, 0)
        self.inspector_box.pack_start(show_row, False, False, 0)

        self.repeat_chk = Gtk.CheckButton(label="Repeat Show until [Esc]")
        self.repeat_chk.connect("toggled", self._on_output_field_changed)
        self.inspector_box.pack_start(self.repeat_chk, False, False, 0)

        self.label_pos_combo = Gtk.ComboBoxText()
        for lp, lbl in (
            ("center", "Provenance Footer: Center"),
            ("left", "Provenance Footer: Left"),
            ("right", "Provenance Footer: Right"),
            ("off", "Provenance Footer: Off"),
        ):
            self.label_pos_combo.append(lp, lbl)
        self.label_pos_combo.connect("changed", self._on_output_field_changed)
        self.inspector_box.pack_start(self.label_pos_combo, False, False, 0)

    # ---- Public API wired to gtk_app.py ----

    def current_deck(self) -> GemPresentationDeck:
        return self._deck

    def set_telemetry(
        self,
        events: Sequence[Mapping[str, Any]],
        hud: LiveHudTracker | None,
        *,
        session_id: str = "standby",
        force_rebuild: bool = False,
    ) -> None:
        from .gem_graph_gallery import get_or_build_live_hud

        self._events = list(events or [])
        self._hud = get_or_build_live_hud(self._events, hud) if (hud is None and self._events) else hud
        sid = str(session_id or "standby")
        changed_session = sid != self._session_id
        self._session_id = sid
        self._deck.session_id = sid
        self._deck.sha384_anchor = _compute_telemetry_digest(self._events, sid)
        if changed_session or force_rebuild:
            arms = self._hud.snapshot_arms() if self._hud is not None else []
            self._deck.master_background.masthead_subtitle = (
                f"Session {sid}  |  {len(arms)} models  |  {len(self._events)} events  |  SHA-384 {self._deck.sha384_anchor[:12]}"
                if self._events
                else f"Session {sid}  |  Standby (0 live events)"
            )
            if changed_session and not self._deck.source_path:
                self._deck.name = re.sub(r"[^A-Za-z0-9_-]", "", sid)[:18] or "RESEARCH01"
        self.deck_title_lbl.set_text(f"Deck: {self._deck.name}")
        self._rebuild_filmstrip()
        self.canvas.queue_draw()

    def set_theme(self, theme: str | Mapping[str, Any]) -> None:
        self._theme = "light" if _theme_is_light(theme) else "dark"
        self._rebuild_filmstrip()
        self.canvas.queue_draw()
        self.fountain_preview.queue_draw()

    def set_font_scale(self, scale: float) -> None:
        self._font_scale = max(0.8, min(1.4, float(scale)))
        self.canvas.queue_draw()

    def refresh_look(self) -> None:
        prefs = normalize_deck_prefs(self._get_deck_prefs())
        self._deck.palette_mode = prefs["palette_mode"]
        self._deck.hide_background_in_editor = prefs["hide_background"]
        self._deck.output_queue.scale_mode = prefs["scale_mode"]
        self._deck.output_queue.screen_advance = prefs["screen_advance"]
        self._deck.output_queue.screen_pause_sec = prefs["screen_pause_sec"]
        self._deck.output_queue.screen_repeat = prefs["screen_repeat"]
        self._deck.output_queue.file_label_pos = prefs["file_label_pos"]
        self._deck.visual_format.preset = prefs["visual_preset"]
        self.inspector_scroll.set_visible(bool(prefs["inspector_open"]))
        self.btn_palette.set_label(f"Palette: {prefs['palette_mode'].replace('_', ' ').title()}")
        self._sync_inspector_from_state()
        self._rebuild_filmstrip()
        self.canvas.queue_draw()

    def append_graph_slide(self, graph_type: str, dataset_id: str) -> None:
        """Append a live graph slide into the deck from Graphs app."""
        slide = GemDeckSlide(
            name=next_available_visual_name(self._deck),
            title=f"Live {graph_type.replace('_', ' ').title()} ({dataset_id})",
            kind="graph",
            graph_type=graph_type,
            graph_dataset=dataset_id,
        )
        pos = insert_visual(self._deck, slide, current_idx=self._current_idx, order="after", auto_resolve_conflict=True)
        self._current_idx = pos
        self._edit_background_mode = False
        self._rebuild_filmstrip()
        self._sync_inspector_from_state()
        self.canvas.queue_draw()

    def append_wordchart_slide(self, template_id: str, lens_id: str, title: str = "") -> None:
        """Append a live Wordchart slide into the deck from Wordchart app."""
        slide = GemDeckSlide(
            name=next_available_visual_name(self._deck),
            title=title or f"Brief ({lens_id.replace('_', ' ').title()})",
            kind="wordchart",
            wordchart_template=template_id,
            wordchart_lens=lens_id,
        )
        pos = insert_visual(self._deck, slide, current_idx=self._current_idx, order="after", auto_resolve_conflict=True)
        self._current_idx = pos
        self._edit_background_mode = False
        self._rebuild_filmstrip()
        self._sync_inspector_from_state()
        self.canvas.queue_draw()

    # ---- Organizer & Control Callbacks ----

    def rebuild_quickstart(self) -> None:
        prefs = normalize_deck_prefs(self._get_deck_prefs())
        self._deck = build_quickstart_research_deck(
            self._events, self._hud, session_id=self._session_id, palette_mode=prefs["palette_mode"]
        )
        self._current_idx = 0
        self._edit_background_mode = False
        self._rebuild_filmstrip()
        self._sync_inspector_from_state()
        self.canvas.queue_draw()

    def add_slide(self, kind: str = "wordchart") -> None:
        slide = GemDeckSlide(
            name=next_available_visual_name(self._deck),
            title=f"Visual {len(self._deck.slides) + 1}",
            kind=kind,
        )
        self._current_idx = insert_visual(
            self._deck, slide, current_idx=self._current_idx, order="after", auto_resolve_conflict=True
        )
        self._edit_background_mode = False
        self._rebuild_filmstrip()
        self._sync_inspector_from_state()
        self.canvas.queue_draw()

    def duplicate_current_slide(self) -> None:
        if not self._deck.slides:
            return
        cur = self._deck.slides[self._current_idx]
        self._current_idx = insert_visual(
            self._deck, cur, current_idx=self._current_idx, order="after", mode="copy", auto_resolve_conflict=True
        )
        self._rebuild_filmstrip()
        self._sync_inspector_from_state()
        self.canvas.queue_draw()

    def move_current_slide(self, delta: int) -> None:
        if len(self._deck.slides) < 2:
            return
        tgt = max(0, min(len(self._deck.slides) - 1, self._current_idx + delta))
        moved = move_visuals(self._deck, [self._current_idx], tgt)
        if moved:
            self._current_idx = moved[0]
        self._rebuild_filmstrip()
        self.canvas.queue_draw()

    def remove_current_slide(self) -> None:
        if len(self._deck.slides) <= 1:
            self.status_lbl.set_text("Keep at least 1 visual in the deck.")
            return
        remove_visuals(self._deck, [self._current_idx], delete_files=False)
        self._current_idx = max(0, min(len(self._deck.slides) - 1, self._current_idx))
        self._rebuild_filmstrip()
        self._sync_inspector_from_state()
        self.canvas.queue_draw()

    def step_slide(self, delta: int) -> None:
        idx, msg, _prompt = navigate_slide(self._deck, self._current_idx, delta)
        self._current_idx = idx
        self._edit_background_mode = False
        self.status_lbl.set_text(msg)
        self._rebuild_filmstrip()
        self._sync_inspector_from_state()
        self.canvas.queue_draw()

    def toggle_edit_background(self) -> None:
        self._edit_background_mode = not self._edit_background_mode
        sc = self.btn_edit_bg.get_style_context()
        if self._edit_background_mode:
            sc.add_class("gem-dk-btn-active")
            self.btn_edit_bg.set_label("Edit Visual")
            self.status_lbl.set_text("Editing Presentation Master Background (applies to every slide)")
        else:
            sc.remove_class("gem-dk-btn-active")
            self.btn_edit_bg.set_label("Edit Background")
            self._update_status_text()
        self.canvas.queue_draw()

    def toggle_hide_background(self) -> None:
        self._deck.hide_background_in_editor = not self._deck.hide_background_in_editor
        sc = self.btn_hide_bg.get_style_context()
        if self._deck.hide_background_in_editor:
            sc.add_class("gem-dk-btn-active")
        else:
            sc.remove_class("gem-dk-btn-active")
        self._on_update_deck_prefs({"hide_background": self._deck.hide_background_in_editor})
        self.canvas.queue_draw()

    def _cycle_palette(self) -> None:
        order = ("auto", "optical", "litho_87")
        cur = self._deck.palette_mode
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "auto"
        self._deck.palette_mode = nxt
        self.btn_palette.set_label(f"Palette: {nxt.replace('_', ' ').title()}")
        self._on_update_deck_prefs({"palette_mode": nxt})
        self._rebuild_filmstrip()
        self.canvas.queue_draw()

    def _toggle_inspector(self) -> None:
        vis = not self.inspector_scroll.get_visible()
        self.inspector_scroll.set_visible(vis)
        self._on_update_deck_prefs({"inspector_open": vis})

    def _nudge_angle(self, delta: int) -> None:
        self._deck.master_background.angle_deg = (self._deck.master_background.angle_deg + delta) % 360
        self.angle_lbl.set_text(f"{self._deck.master_background.angle_deg} deg")
        self.fountain_preview.queue_draw()
        self.canvas.queue_draw()

    def _mask_current_slide(self) -> None:
        if not self._deck.slides:
            return
        self._deck.slides[self._current_idx].backdrop_override = MasterBackgroundSpec(
            mode="solid", start_color="obsidian", end_color="obsidian", show_masthead=False, show_border=True
        )
        self.status_lbl.set_text(f"{self._deck.slides[self._current_idx].name}: Solid cover override active")
        self._rebuild_filmstrip()
        self.canvas.queue_draw()

    def _clear_current_slide_backdrop(self) -> None:
        if not self._deck.slides:
            return
        clear_slide_backdrop(self._deck.slides[self._current_idx])
        self.status_lbl.set_text(f"{self._deck.slides[self._current_idx].name}: Restored Master Background")
        self._rebuild_filmstrip()
        self.canvas.queue_draw()

    def _open_goto_popover(self) -> None:
        Gtk = self._Gtk
        pop = Gtk.Popover.new(self.btn_goto)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(8)
        entry = Gtk.Entry()
        entry.set_placeholder_text("Slide # or name (e.g. 2 or VISUAL03)")
        box.pack_start(entry, False, False, 0)
        msg_lbl = Gtk.Label(label="", xalign=0)
        box.pack_start(msg_lbl, False, False, 0)

        def _go(*_a: Any) -> None:
            idx = go_to_visual(self._deck, entry.get_text())
            if idx is None:
                msg_lbl.set_text("No matching visual found.")
                return
            self._current_idx = idx
            self._edit_background_mode = False
            self._rebuild_filmstrip()
            self._sync_inspector_from_state()
            self.canvas.queue_draw()
            pop.popdown()

        entry.connect("activate", _go)
        box.pack_start(self._btn("Jump", css="gem-dk-btn-active", cb=_go), False, False, 0)
        pop.add(box)
        pop.show_all()

    def _open_rename_popover(self) -> None:
        if not self._deck.slides:
            return
        Gtk = self._Gtk
        pop = Gtk.Popover.new(self.btn_goto)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(8)
        cur = self._deck.slides[self._current_idx]
        entry = Gtk.Entry()
        entry.set_text(cur.name)
        box.pack_start(entry, False, False, 0)
        err_lbl = Gtk.Label(label="", xalign=0)
        box.pack_start(err_lbl, False, False, 0)

        def _apply(*_a: Any) -> None:
            try:
                rename_visual(self._deck, self._current_idx, entry.get_text())
            except NameConflictError as exc:
                err_lbl.set_text(f"Conflict: try {exc.suggested_name}")
                return
            self._rebuild_filmstrip()
            self._update_status_text()
            self.canvas.queue_draw()
            pop.popdown()

        entry.connect("activate", _apply)
        box.pack_start(self._btn("Rename", css="gem-dk-btn-active", cb=_apply), False, False, 0)
        pop.add(box)
        pop.show_all()

    def _on_slide_field_changed(self, *_a: Any) -> None:
        if self._syncing_controls or not self._deck.slides:
            return
        sl = self._deck.slides[self._current_idx]
        sl.title = self.slide_title_entry.get_text()
        if self.kind_combo.get_active_id():
            sl.kind = str(self.kind_combo.get_active_id())
        if self.graph_type_combo.get_active_id():
            sl.graph_type = str(self.graph_type_combo.get_active_id())
        if self.graph_ds_combo.get_active_id():
            sl.graph_dataset = str(self.graph_ds_combo.get_active_id())
        if self.wc_tpl_combo.get_active_id():
            sl.wordchart_template = str(self.wc_tpl_combo.get_active_id())
        self._rebuild_filmstrip()
        self.canvas.queue_draw()

    def _on_bg_field_changed(self, *_a: Any) -> None:
        if self._syncing_controls:
            return
        bg = self._deck.master_background
        if self.fountain_mode_combo.get_active_id():
            bg.mode = str(self.fountain_mode_combo.get_active_id())
        if self.fountain_step_combo.get_active_id():
            bg.step = str(self.fountain_step_combo.get_active_id())
        if self.bg_start_combo.get_active_id():
            bg.start_color = str(self.bg_start_combo.get_active_id())
        if self.bg_end_combo.get_active_id():
            bg.end_color = str(self.bg_end_combo.get_active_id())
        bg.drop_shadow_enabled = bool(self.shadow_chk.get_active())
        self.fountain_preview.queue_draw()
        self._rebuild_filmstrip()
        self.canvas.queue_draw()

    def _on_output_field_changed(self, *_a: Any) -> None:
        if self._syncing_controls:
            return
        q = self._deck.output_queue
        if self.scale_mode_combo.get_active_id():
            q.scale_mode = str(self.scale_mode_combo.get_active_id())
        if self.preset_combo.get_active_id():
            self._deck.visual_format.preset = str(self.preset_combo.get_active_id())
        if self.show_adv_combo.get_active_id():
            q.screen_advance = str(self.show_adv_combo.get_active_id())
        q.screen_pause_sec = int(self.pause_spin.get_value())
        q.screen_repeat = bool(self.repeat_chk.get_active())
        if self.label_pos_combo.get_active_id():
            q.file_label_pos = str(self.label_pos_combo.get_active_id())
        self._on_update_deck_prefs(
            {
                "scale_mode": q.scale_mode,
                "visual_preset": self._deck.visual_format.preset,
                "screen_advance": q.screen_advance,
                "screen_pause_sec": q.screen_pause_sec,
                "screen_repeat": q.screen_repeat,
                "file_label_pos": q.file_label_pos,
            }
        )
        self.canvas.queue_draw()

    def _sync_inspector_from_state(self) -> None:
        self._syncing_controls = True
        try:
            if self._deck.slides:
                sl = self._deck.slides[self._current_idx]
                self.slide_title_entry.set_text(sl.title)
                self.kind_combo.set_active_id(sl.kind)
                self.graph_type_combo.set_active_id(sl.graph_type)
                self.graph_ds_combo.set_active_id(sl.graph_dataset)
                self.wc_tpl_combo.set_active_id(sl.wordchart_template)
            bg = self._deck.master_background
            self.fountain_mode_combo.set_active_id(bg.mode)
            self.fountain_step_combo.set_active_id(bg.step)
            self.bg_start_combo.set_active_id(bg.start_color)
            self.bg_end_combo.set_active_id(bg.end_color)
            self.angle_lbl.set_text(f"{bg.angle_deg} deg")
            self.shadow_chk.set_active(bool(bg.drop_shadow_enabled))
            q = self._deck.output_queue
            self.scale_mode_combo.set_active_id(q.scale_mode)
            self.preset_combo.set_active_id(self._deck.visual_format.preset)
            self.show_adv_combo.set_active_id(q.screen_advance)
            self.pause_spin.set_value(q.screen_pause_sec)
            self.repeat_chk.set_active(bool(q.screen_repeat))
            self.label_pos_combo.set_active_id(q.file_label_pos)
            self._update_status_text()
        finally:
            self._syncing_controls = False

    def _update_status_text(self) -> None:
        if not self._deck.slides:
            self.status_lbl.set_text("Empty Deck (0 visuals)")
            return
        sl = self._deck.slides[self._current_idx]
        ov = " [Cover Override]" if sl.backdrop_override is not None else ""
        self.status_lbl.set_text(
            f"Visual {self._current_idx + 1} of {len(self._deck.slides)}  |  {sl.name} ({sl.kind}){ov}"
        )

    def _rebuild_filmstrip(self) -> None:
        Gtk = self._Gtk
        app_look = self._get_app_look()
        slides = self._deck.slides
        n = len(slides)

        # Balma-Fitler MFDB incremental thumbnail cache: reuse GTK buttons and re-render ONLY changed slides
        while len(self._thumb_widgets) > n:
            btn, _da, _lbl = self._thumb_widgets.pop()
            self.filmstrip_box.remove(btn)
            self._thumb_surfs.pop()
            self._thumb_keys.pop()

        while len(self._thumb_widgets) < n:
            idx = len(self._thumb_widgets)
            btn = Gtk.Button()
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_can_focus(False)
            btn.get_style_context().add_class("gem-dk-slide-card")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            thumb = Gtk.DrawingArea()
            thumb.set_size_request(140, 78)
            thumb.connect(
                "draw",
                lambda _w, cr, i=idx: (
                    (cr.set_source_surface(self._thumb_surfs[i], 0, 0), cr.paint())
                    if (0 <= i < len(self._thumb_surfs) and self._thumb_surfs[i] is not None)
                    else None,
                    True,
                )[-1],
            )
            box.pack_start(thumb, False, False, 0)
            lbl = Gtk.Label(label="", xalign=0)
            lbl.get_style_context().add_class("gem-dk-sec-hdr")
            box.pack_start(lbl, False, False, 0)
            btn.add(box)
            btn.connect("clicked", lambda _b, i=idx: self._select_slide(i))
            self.filmstrip_box.pack_start(btn, False, False, 0)
            self._thumb_widgets.append((btn, thumb, lbl))
            self._thumb_surfs.append(None)
            self._thumb_keys.append("")

        bg_dict = self._deck.master_background.to_dict()
        for idx, sl in enumerate(slides):
            btn, thumb, lbl = self._thumb_widgets[idx]
            sc = btn.get_style_context()
            if idx == self._current_idx:
                sc.add_class("gem-dk-slide-card-active")
            else:
                sc.remove_class("gem-dk-slide-card-active")
            lbl.set_text(f"{idx + 1:02d}  {sl.name}")
            tkey = hashlib.sha384(
                json.dumps(
                    {
                        "s": sl.to_dict(),
                        "bg": bg_dict,
                        "tel": self._deck.sha384_anchor,
                        "hide": self._deck.hide_background_in_editor,
                        "pal": self._deck.palette_mode,
                        "th": self._theme,
                        "look": app_look,
                    },
                    sort_keys=True,
                ).encode("utf-8")
            ).hexdigest()[:24]
            if self._thumb_keys[idx] != tkey:
                def _draw_scaled_thumb(cr: Any, tw: float, th: float, ii: int = idx) -> None:
                    lw, lh = 640.0, 360.0
                    cr.save()
                    cr.scale(tw / lw, th / lh)
                    render_deck_slide(
                        cr, lw, lh, self._deck, ii, self._events, self._hud,
                        theme=self._theme, app_look=app_look, for_output=False,
                    )
                    cr.restore()

                surf, _hit = self._compositor.get_or_render_thumbnail(
                    tkey, 140, 78, _draw_scaled_thumb
                )
                self._thumb_surfs[idx] = surf
                self._thumb_keys[idx] = tkey
                thumb.queue_draw()
        self.filmstrip_box.show_all()

    def _sync_filmstrip_selection_only(self) -> bool:
        """Fast selection-CSS toggle avoiding full filmstrip SHA-384 + widget rebuilds."""
        children = list(self.filmstrip_box.get_children())
        if len(children) != len(self._deck.slides):
            return False
        for idx, card in enumerate(children):
            sc = card.get_style_context()
            if idx == self._current_idx:
                sc.add_class("gem-dk-slide-card-active")
            else:
                sc.remove_class("gem-dk-slide-card-active")
        return True

    def _select_slide(self, idx: int) -> None:
        if 0 <= idx < len(self._deck.slides):
            self._current_idx = idx
            self._edit_background_mode = False
            if not self._sync_filmstrip_selection_only():
                self._rebuild_filmstrip()
            self._sync_inspector_from_state()
            self.canvas.queue_draw()

    def _on_draw_fountain_preview(self, _w: Any, cr: cairo.Context) -> bool:
        bg = self._deck.master_background
        fkey = (
            bg.mode, bg.step, bg.start_color, bg.end_color,
            bg.angle_deg, bg.show_border, bg.drop_shadow_enabled,
            self._theme,
        )
        if getattr(self, "_fountain_prev_key", None) != fkey or getattr(self, "_fountain_prev_surf", None) is None:
            self._fountain_prev_surf = render_fountain_preview_surface(bg, size=62, theme=self._theme)
            self._fountain_prev_key = fkey
        cr.set_source_surface(self._fountain_prev_surf, 0, 0)
        cr.paint()
        return True

    def _on_draw_canvas(self, widget: Any, cr: cairo.Context) -> bool:
        alloc = widget.get_allocation()
        w = max(240, alloc.width)
        h = max(160, alloc.height)
        # Fit active Visual Format aspect ratio neatly inside canvas
        preset = VISUAL_FORMAT_BY_ID.get(self._deck.visual_format.preset, VISUAL_FORMAT_PRESETS[0])
        ori = self._deck.visual_format.orientation
        if self._deck.slides and not self._edit_background_mode:
            sl_ori = self._deck.slides[self._current_idx].orientation
            if sl_ori in ("landscape", "portrait"):
                ori = sl_ori
        pw, ph = preset.page_points(ori)
        aspect = pw / max(1.0, ph)
        pad = 12.0
        aw = max(120.0, w - 2.0 * pad)
        ah = max(90.0, h - 2.0 * pad)
        if aw / ah > aspect:
            rw = ah * aspect
            rh = ah
        else:
            rw = aw
            rh = aw / aspect
        irw = max(120, int(round(rw)))
        irh = max(90, int(round(rh)))
        # Integer-align MFDB destination so Pixman takes 1:1 scanline memcpy (no fractional bilinear resample)
        rx = float(int(w - irw) // 2)
        ry = float(int(h - irh) // 2)
        app_look = self._get_app_look()
        gopts = dict(self._get_graph_prefs() or {})
        sl = self._deck.slides[self._current_idx] if self._deck.slides else None
        bg = self._deck.master_background
        oq = self._deck.output_queue
        fast_key = (
            self._current_idx,
            irw,
            irh,
            self._deck.sha384_anchor,
            self._deck.hide_background_in_editor,
            self._edit_background_mode,
            self._deck.palette_mode,
            self._theme,
            app_look,
            (
                sl.name, sl.kind, sl.title, sl.orientation, sl.wordchart_lens,
                sl.wordchart_template, sl.graph_type, sl.graph_dataset,
                tuple(sl.small_multiple_specs), sl.metafile_path,
                repr(sl.backdrop_override),
            ) if sl is not None else None,
            (
                bg.mode, bg.step, bg.start_color, bg.end_color,
                bg.angle_deg, bg.show_border, bg.show_masthead,
                bg.masthead_title, bg.masthead_subtitle,
                bg.show_provenance_bar, bg.drop_shadow_enabled,
            ),
            (oq.scale_mode, oq.screen_advance, oq.screen_pause_sec, oq.copies),
            tuple(sorted((str(k), repr(v)) for k, v in gopts.items())),
        )
        if getattr(self, "_canvas_fast_key", None) == fast_key and getattr(self, "_canvas_fast_surf", None) is not None:
            base_surf = self._canvas_fast_surf
        else:
            sl_dict = sl.to_dict() if sl is not None else {}
            ckey = hashlib.sha384(
                json.dumps(
                    {
                        "idx": self._current_idx,
                        "s": sl_dict,
                        "bg": bg.to_dict(),
                        "tel": self._deck.sha384_anchor,
                        "hide": self._deck.hide_background_in_editor,
                        "edit_bg": self._edit_background_mode,
                        "pal": self._deck.palette_mode,
                        "th": self._theme,
                        "look": app_look,
                        "gopts": gopts,
                        "q": oq.to_dict(),
                    },
                    sort_keys=True,
                    default=str,
                ).encode("utf-8")
            ).hexdigest()[:24]
            base_surf, _hit = self._compositor.get_or_render_base_slide(
                ckey,
                irw,
                irh,
                lambda bcr, bw, bh: render_deck_slide(
                    bcr, bw, bh, self._deck, self._current_idx, self._events, self._hud,
                    theme=self._theme, app_look=app_look, graph_opts=gopts,
                    for_output=False, edit_background_mode=self._edit_background_mode,
                ),
            )
            self._canvas_fast_key = fast_key
            self._canvas_fast_surf = base_surf
        cr.save()
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_surface(base_surf, rx, ry)
        cr.get_source().set_filter(cairo.FILTER_NEAREST)
        cr.rectangle(rx, ry, irw, irh)
        cr.fill()
        cr.restore()
        return True

    def export_pt2_optimized(self, out_dir: Path | None = None) -> dict[str, Any]:
        """Export active deck to Appendix-F deduplicated 1990 PT 2.0 `.PTP`/`.PTS`."""
        from .gem_balma_vdi_opt import compile_deck_to_pt2_optimized
        target = out_dir or (default_decks_dir() / "pt2_compiled")
        return compile_deck_to_pt2_optimized(self._deck, target, events=self._events)

    def _trigger_pdf(self) -> None:
        if self._on_export_pdf is not None:
            self._on_export_pdf(self._deck, self._deck.output_queue)

    def _trigger_archive(self) -> None:
        if self._on_export_archive is not None:
            self._on_export_archive(self._deck)

    def _trigger_show(self) -> None:
        if self._on_start_show is not None:
            self._on_start_show(self._deck, self._deck.output_queue)
        else:
            win = GemSlideShowWindow(
                self._deck, self._events, self._hud,
                queue_spec=self._deck.output_queue,
                theme=self._theme, app_look=self._get_app_look(),
                graph_opts=self._get_graph_prefs(),
                fullscreen=True,
            )
            win.show()
