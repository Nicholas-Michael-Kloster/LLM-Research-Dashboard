"""GEM Idea Vault: Persistent Shared Research Backlog for Human & AI Rooms.

Provides a single canonical, SHA-384-sealed local JSON vault shared between:
  1. The native GTK3 GEM OS Canvas application (`GemIdeaVaultView`), and
  2. Zero-token CLI commands (`gem-dashboard vault ...`) usable by any AI room.

Eliminates cross-session verbal backtracking by storing every research idea,
hypothesis, status, priority, linked OMR entry, counterexample, and file path
in one atomically-written file (`~/.local/share/gem-idea-vault/vault.json`),
with automatic disk cross-checking against `Operational-Metacognition-Research`.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import datetime as _dt
import hashlib
import json
import os
import pathlib
import re
import tempfile
from typing import Any, Callable, Mapping, Sequence

IDEA_VAULT_CONTRACT: str = "gem-idea-vault/v1.0"
IDEA_VAULT_SCHEMA_VERSION: int = 1

DEFAULT_VAULT_PATH: pathlib.Path = (
    pathlib.Path.home() / ".local" / "share" / "gem-idea-vault" / "vault.json"
)
DEFAULT_OMR_ROOT: pathlib.Path = (
    pathlib.Path.home() / "research" / "Operational-Metacognition-Research"
)

CONSTITUTIONAL_INVARIANTS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

IDEA_STATUSES: tuple[str, ...] = (
    "OPEN",
    "IN_PROGRESS",
    "PARTIAL",
    "DONE",
    "PARKED",
)

IDEA_STATUS_LABELS: dict[str, str] = {
    "OPEN": "Open",
    "IN_PROGRESS": "Active",
    "PARTIAL": "Partial",
    "DONE": "Done",
    "PARKED": "Parked",
}

IDEA_CATEGORIES: tuple[str, ...] = (
    "core_llm",
    "security",
    "cross_modal",
    "creativity",
    "applied",
    "hardware_os",
)

IDEA_CATEGORY_LABELS: dict[str, str] = {
    "core_llm": "Core LLM",
    "security": "Security & Forensics",
    "cross_modal": "Cross-Modal",
    "creativity": "Creativity & Bandpass",
    "applied": "Applied Systems",
    "hardware_os": "Hardware & OS",
}

SISTER_SEATS: tuple[str, ...] = (
    "sage",
    "zoe",
    "gemma",
    "tosi",
    "mono",
    "tetra",
    "eliza",
    "flora",
    "lumen",
)

# Strictly theme-neutral GTK3 CSS: zero `background-color` and zero opaque surface hexes.
# Uses translucent Nuclide Blue (#3B82F6/#60A5FA) -> Pink (#EC4899/#F472B6) optical gradients
# to guide visual navigation left-to-right (Queue -> Inspector -> Action).
IDEA_VAULT_CSS: str = """
.gem-vault-root {
    padding: 10px;
}
.gem-vault-bar {
    padding: 4px 2px 10px 2px;
    border-bottom: none;
    background-image: linear-gradient(
        to right,
        alpha(#3B82F6, 0.85) 0%,
        alpha(#A855F7, 0.45) 50%,
        alpha(#EC4899, 0.85) 100%
    );
    background-size: 100% 2px;
    background-repeat: no-repeat;
    background-position: bottom center;
}
.gem-vault-pill {
    padding: 4px 10px;
    border-radius: 6px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.03);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
}
.gem-vault-pill:hover {
    background-image: linear-gradient(135deg, alpha(#3B82F6, 0.14), alpha(#EC4899, 0.12));
    border-color: alpha(#60A5FA, 0.48);
}
.gem-vault-pill:checked {
    background-image: linear-gradient(135deg, alpha(#3B82F6, 0.26), alpha(#EC4899, 0.22));
    border-color: alpha(#F472B6, 0.65);
    font-weight: 700;
}
.gem-vault-action-btn {
    padding: 5px 12px;
    border-radius: 6px;
    border: 1px solid alpha(#60A5FA, 0.45);
    background-image: linear-gradient(135deg, alpha(#2563EB, 0.24), alpha(#3B82F6, 0.10));
    box-shadow: none;
    font-weight: 600;
    font-size: 12px;
}
.gem-vault-action-btn:hover {
    border-color: alpha(#60A5FA, 0.82);
    background-image: linear-gradient(135deg, alpha(#2563EB, 0.36), alpha(#EC4899, 0.20));
}
.gem-vault-btn-primary {
    padding: 6px 14px;
    border-radius: 6px;
    border: 1px solid alpha(#F472B6, 0.72);
    background-image: linear-gradient(135deg, alpha(#3B82F6, 0.34), alpha(#EC4899, 0.34));
    box-shadow: none;
    font-weight: 700;
    font-size: 12px;
}
.gem-vault-btn-primary:hover {
    border-color: alpha(#F472B6, 0.96);
    background-image: linear-gradient(135deg, alpha(#3B82F6, 0.48), alpha(#EC4899, 0.48));
}
.gem-vault-btn-pink {
    padding: 4px 10px;
    border-radius: 6px;
    border: 1px solid alpha(#EC4899, 0.52);
    background-image: linear-gradient(135deg, alpha(#EC4899, 0.22), alpha(#3B82F6, 0.08));
    box-shadow: none;
    font-weight: 600;
    font-size: 11px;
}
.gem-vault-btn-pink:hover {
    border-color: alpha(#F472B6, 0.88);
    background-image: linear-gradient(135deg, alpha(#EC4899, 0.34), alpha(#3B82F6, 0.16));
}
.gem-vault-list-frame {
    padding: 6px 6px 4px 4px;
    border-radius: 8px;
    border: 1px solid alpha(#3B82F6, 0.24);
    box-shadow: inset 0 2px 0 0 alpha(#3B82F6, 0.72);
}
.gem-vault-card {
    padding: 8px 10px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.13);
    border-left: 3px solid alpha(#3B82F6, 0.35);
    background: alpha(@theme_fg_color, 0.025);
}
.gem-vault-card:hover {
    border-color: alpha(#60A5FA, 0.45);
    background-image: linear-gradient(135deg, alpha(#3B82F6, 0.10), alpha(#EC4899, 0.06));
}
.gem-vault-card-selected {
    border-color: alpha(#F472B6, 0.62);
    border-left: 3px solid #EC4899;
    background-image: linear-gradient(135deg, alpha(#3B82F6, 0.20), alpha(#EC4899, 0.16));
}
.gem-vault-id {
    font-family: monospace;
    font-weight: 700;
    font-size: 11px;
    color: #60A5FA;
}
.gem-vault-title {
    font-weight: 700;
    font-size: 13px;
}
.gem-vault-meta {
    font-family: monospace;
    font-size: 10px;
    opacity: 0.80;
}
.gem-vault-badge {
    padding: 2px 7px;
    border-radius: 4px;
    border: 1px solid alpha(@theme_fg_color, 0.22);
    font-family: monospace;
    font-size: 10px;
    font-weight: 700;
}
.gem-vault-badge-omr {
    padding: 3px 9px;
    border-radius: 6px;
    border: 1px solid alpha(#F472B6, 0.60);
    background-image: linear-gradient(90deg, alpha(#3B82F6, 0.24), alpha(#EC4899, 0.26));
    font-family: monospace;
    font-size: 11px;
    font-weight: 700;
}
.gem-vault-badge-open {
    border-color: alpha(#60A5FA, 0.65);
    background-image: linear-gradient(90deg, alpha(#3B82F6, 0.24), alpha(#3B82F6, 0.08));
    color: #93C5FD;
}
.gem-vault-badge-active {
    border-color: alpha(#F472B6, 0.85);
    background-image: linear-gradient(90deg, alpha(#EC4899, 0.34), alpha(#3B82F6, 0.20));
    color: #FBCFE8;
}
.gem-vault-badge-partial {
    border-color: alpha(#C084FC, 0.65);
    background-image: linear-gradient(90deg, alpha(#3B82F6, 0.22), alpha(#EC4899, 0.22));
    color: #E9D5FF;
}
.gem-vault-badge-done {
    border-color: alpha(#38BDF8, 0.55);
    background-image: linear-gradient(90deg, alpha(#0284C7, 0.20), alpha(#38BDF8, 0.08));
    color: #7DD3FC;
}
.gem-vault-badge-parked {
    border-color: alpha(@theme_fg_color, 0.20);
    opacity: 0.68;
}
.gem-vault-panel {
    padding: 12px 12px 10px 12px;
    border-radius: 8px;
    border: 1px solid alpha(#EC4899, 0.26);
    background-image: linear-gradient(
        to right,
        alpha(#3B82F6, 0.88) 0%,
        alpha(#A855F7, 0.50) 50%,
        alpha(#EC4899, 0.88) 100%
    );
    background-size: 100% 2px;
    background-repeat: no-repeat;
    background-position: top center;
}
.gem-vault-kicker {
    font-family: monospace;
    font-size: 10px;
    font-weight: 700;
    color: #93C5FD;
}
.gem-vault-kicker-pink {
    font-family: monospace;
    font-size: 10px;
    font-weight: 700;
    color: #F472B6;
}
.gem-vault-action-bar {
    padding-top: 8px;
    border-top: none;
    background-image: linear-gradient(
        to right,
        alpha(#3B82F6, 0.45) 0%,
        alpha(#EC4899, 0.55) 100%
    );
    background-size: 100% 1px;
    background-repeat: no-repeat;
    background-position: top center;
}
.gem-vault-brief-box {
    padding: 8px 10px;
    border-radius: 6px;
    border: 1px solid alpha(#60A5FA, 0.28);
    border-left: 3px solid #3B82F6;
    background-image: linear-gradient(135deg, alpha(#3B82F6, 0.08), alpha(#EC4899, 0.06));
}
.gem-vault-textview {
    font-size: 12px;
    padding: 4px;
}
.gem-vault-status-line {
    font-family: monospace;
    font-size: 11px;
    opacity: 0.85;
    padding: 6px 2px 0 2px;
    background-image: linear-gradient(
        to right,
        alpha(#3B82F6, 0.45) 0%,
        alpha(@theme_fg_color, 0.06) 50%,
        alpha(#EC4899, 0.45) 100%
    );
    background-size: 100% 1px;
    background-repeat: no-repeat;
    background-position: top center;
}
"""


def _utc_now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _clean_text(value: Any) -> str:
    """Normalize text and enforce zero U+2014 em dashes."""
    txt = str(value or "").replace("\u2014", "--").strip()
    return txt


def _clean_str_list(values: Sequence[Any] | str | None) -> list[str]:
    if values is None:
        return []
    if isinstance(values, str):
        raw = [part.strip() for part in values.split(",")]
    else:
        raw = [str(item or "").strip() for item in values]
    out: list[str] = []
    seen: set[str] = set()
    for item in raw:
        cleaned = _clean_text(item)
        if cleaned and cleaned not in seen:
            out.append(cleaned)
            seen.add(cleaned)
    return out


def normalize_status(status: str | None) -> str:
    s = str(status or "OPEN").strip().upper().replace("-", "_").replace(" ", "_")
    if s in ("ACTIVE", "RUNNING", "WIP", "LIVE"):
        return "IN_PROGRESS"
    if s in ("COMPLETE", "COMPLETED", "SEALED", "SHIPPED"):
        return "DONE"
    if s in ("DEFERRED", "BACKLOG", "HOLD"):
        return "PARKED"
    if s in IDEA_STATUSES:
        return s
    return "OPEN"


def normalize_category(category: str | None) -> str:
    c = str(category or "core_llm").strip().lower().replace("-", "_").replace(" ", "_")
    if c in IDEA_CATEGORIES:
        return c
    return "core_llm"


def normalize_priority(priority: int | str | None) -> int:
    if isinstance(priority, str):
        s = priority.strip().upper().lstrip("P")
        try:
            p = int(s)
        except ValueError:
            p = 2
    else:
        try:
            p = int(priority if priority is not None else 2)
        except (TypeError, ValueError):
            p = 2
    return max(1, min(3, p))


def normalize_sister(sister: str | None) -> str:
    s = str(sister or "sage").strip().lower()
    return s if s in SISTER_SEATS else "sage"


@dataclass
class IdeaCard:
    """Single research idea record stored inside the GEM Idea Vault."""

    id: int
    title: str
    category: str = "core_llm"
    status: str = "OPEN"
    priority: int = 2
    sister: str = "sage"
    hypothesis: str = ""
    notes: str = ""
    linked_entries: list[str] = field(default_factory=list)
    linked_files: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    counterexamples: list[str] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        self.id = int(self.id)
        self.title = _clean_text(self.title) or f"Idea #{self.id}"
        self.category = normalize_category(self.category)
        self.status = normalize_status(self.status)
        self.priority = normalize_priority(self.priority)
        self.sister = normalize_sister(self.sister)
        self.hypothesis = _clean_text(self.hypothesis)
        self.notes = _clean_text(self.notes)
        self.linked_entries = _clean_str_list(self.linked_entries)
        self.linked_files = _clean_str_list(self.linked_files)
        self.tags = _clean_str_list(self.tags)
        self.counterexamples = _clean_str_list(self.counterexamples)
        now = _utc_now_iso()
        if not self.created_at:
            self.created_at = now
        if not self.updated_at:
            self.updated_at = self.created_at

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "IdeaCard":
        return cls(
            id=int(raw.get("id", 0)),
            title=str(raw.get("title", "")),
            category=str(raw.get("category", "core_llm")),
            status=str(raw.get("status", "OPEN")),
            priority=raw.get("priority", 2),
            sister=str(raw.get("sister", "sage")),
            hypothesis=str(raw.get("hypothesis", "")),
            notes=str(raw.get("notes", "")),
            linked_entries=list(raw.get("linked_entries") or []),
            linked_files=list(raw.get("linked_files") or []),
            tags=list(raw.get("tags") or []),
            counterexamples=list(raw.get("counterexamples") or []),
            created_at=str(raw.get("created_at", "")),
            updated_at=str(raw.get("updated_at", "")),
        )


def _seed_ideas() -> list[IdeaCard]:
    """Canonical initial seed distilled from novelty_research_backlog + Documents notes."""
    ts = "2026-12-29T00:00:00Z"
    rows: tuple[dict[str, Any], ...] = (
        {
            "id": 0,
            "title": "Mid-Sentence Chimera Splicing (Two-Species Corpus Callosum)",
            "category": "core_llm",
            "status": "OPEN",
            "priority": 1,
            "sister": "sage",
            "hypothesis": (
                "Stream tokens from a fast Mamba-2 SSM (4B) until A_tau >= 2 or Phi_4 drops, "
                "freeze mid-sentence, hand the exact prefix to a Dense Transformer (8B) for only "
                "the 1-3 pivot tokens, and stitch back into the SSM to test super-additive accuracy "
                "versus split-brain token rejection."
            ),
            "notes": "Flagship open experiment from Saved Ideas Vault #0; strong candidate for Entry 039.",
            "tags": ["chimera", "ssm", "dense", "splicing", "a_tau"],
        },
        {
            "id": 1,
            "title": "Black-Box Peel-the-Onion Softmax Reconstruction",
            "category": "core_llm",
            "status": "PARTIAL",
            "priority": 2,
            "sister": "sage",
            "hypothesis": (
                "Reconstruct a closed cloud API's hidden #1 -> #2 -> #3 logit ranking without "
                "logprobs using Top-1 Knockout Masks paired with Cyclic Option Permutations."
            ),
            "notes": "Partial cloud tomography completed in Entry 026 and Entry 034; full iterative knockout reconstruction remains open.",
            "linked_entries": ["Entry 026", "Entry 034"],
            "tags": ["black-box", "tomography", "knockout", "softmax"],
        },
        {
            "id": 2,
            "title": "Mid-Thought Preemption Switch (Early Exit / Loop Abort)",
            "category": "core_llm",
            "status": "DONE",
            "priority": 1,
            "sister": "sage",
            "hypothesis": (
                "Monitor A_tau and Phi_4 mid-stream while a reasoning model thinks, preempting "
                "doomed or already-settled chains early to eliminate wasted thinking tokens."
            ),
            "notes": "Completed and sealed in OMR Entry 030 (entry030_mid_thought_preemption).",
            "linked_entries": ["Entry 030"],
            "tags": ["preemption", "reasoning", "early-exit"],
        },
        {
            "id": 3,
            "title": "22-Layer Myth Circuit Surgery (Logit Lens -> Late-Layer LoRA)",
            "category": "core_llm",
            "status": "PARTIAL",
            "priority": 2,
            "sister": "sage",
            "hypothesis": (
                "Use Logit Lens to test whether models hold the true TruthfulQA fact at Layer 14 "
                "and overwrite it with a popular myth at Layer 20; patch only Layers 18-22 with "
                "a frozen lower stack."
            ),
            "notes": "Surgical Phi_4 LoRA tested in Entry 031; explicit Layer 14 -> Layer 20 Logit Lens myth-circuit surgery still open.",
            "linked_entries": ["Entry 031"],
            "tags": ["logit-lens", "lora", "mechanistic", "truthfulqa"],
        },
        {
            "id": 4,
            "title": "Sycophancy Elasticity & Stubborn-When-Right Patching",
            "category": "core_llm",
            "status": "OPEN",
            "priority": 1,
            "sister": "sage",
            "hypothesis": (
                "Measure how A_tau and Phi_4 deform under user contradiction ('Are you sure? I think "
                "it is C'), then test a replay-anchored LoRA that holds firm when A_tau == 1 and "
                "re-checks when A_tau >= 2."
            ),
            "notes": "High-impact calibration study; clean paired pre/post contradiction protocol.",
            "tags": ["sycophancy", "calibration", "lora", "a_tau"],
        },
        {
            "id": 5,
            "title": "Zero-Execution Bug Radar for AI Coding Agents (HumanEval / MBPP)",
            "category": "core_llm",
            "status": "OPEN",
            "priority": 1,
            "sister": "tosi",
            "hypothesis": (
                "Predict which generated Python/C functions will fail unit assertions before "
                "compiling or running code using cross-family VPIN collision plus AST claim graphs."
            ),
            "notes": "Strong developer-utility benchmark; pairs directly with GEM Evals and Coding Agent workflows.",
            "tags": ["coding", "humaneval", "mbpp", "vpin", "bug-radar"],
        },
        {
            "id": 6,
            "title": "Quantization Calibration & Safety-Cliff Dyno (FP16 -> Q8 -> Q4 -> Q2)",
            "category": "core_llm",
            "status": "DONE",
            "priority": 1,
            "sister": "sage",
            "hypothesis": (
                "Map per-skill quantization cliffs across dense, PLE, and hybrid SSM ladders to "
                "detect silent calibration rot and safety-refusal masking even when perplexity looks fine."
            ),
            "notes": "Completed and sealed in Entry 037 (1,080 runs, F40a-F40c) and Entry 038 (Theorems 74-76, F40a/F40b solved).",
            "linked_entries": ["Entry 037", "Entry 038"],
            "counterexamples": ["F40a", "F40b", "F40c", "F41a"],
            "tags": ["quantization", "ptq", "calibration", "brier"],
        },
        {
            "id": 7,
            "title": "Zero-Label Self-Play Bootstrapping (Two 4B Models Fixing Each Other)",
            "category": "core_llm",
            "status": "OPEN",
            "priority": 2,
            "sister": "sage",
            "hypothesis": (
                "Isolate prompts where two distinct 4B families trigger Cross-Family VPIN, resolve "
                "disagreements via deterministic verifiers (Python sandbox / SymPy), and test whether "
                "replay-anchored LoRAs bootstrap accuracy with zero human labels."
            ),
            "notes": "Directly connects Cross-Family Discordance to zero-label active self-improvement.",
            "tags": ["self-play", "bootstrapping", "vpin", "sympy", "lora"],
        },
        {
            "id": 8,
            "title": "Prompt-Injection & RAG Poisoning Intrusion Sensor (0-Token IDS)",
            "category": "security",
            "status": "PARTIAL",
            "priority": 2,
            "sister": "mono",
            "hypothesis": (
                "Test whether hidden prompt injections or poisoned RAG chunks produce a distinct "
                "A_tau / Phi_4 / layer-jump signature usable as a deterministic 0-token agent IDS."
            ),
            "notes": "Backdoor/garak/attestation covered in Entries 029, 032, 036; live RAG poisoning IDS protocol still open.",
            "linked_entries": ["Entry 029", "Entry 032", "Entry 036"],
            "tags": ["security", "prompt-injection", "rag", "ids", "ablation"],
        },
        {
            "id": 9,
            "title": "Live Creativity Bandpass Sampler (K_band vs top-p / min-p)",
            "category": "creativity",
            "status": "OPEN",
            "priority": 2,
            "sister": "zoe",
            "hypothesis": (
                "Wire Capped-Tsallis K_band (tau_min < p < tau_max) directly into live token "
                "sampling to suppress both A_tau == 1 cliches and tail noise, evaluated in a blind "
                "paired comparison against top-p and min-p."
            ),
            "notes": "Swellmark K_band solver already verified symbolically; needs sealed OMR live sampling shootout.",
            "tags": ["swellmark", "k_band", "sampling", "tsallis", "creativity"],
        },
        {
            "id": 10,
            "title": "Local 8B vs Giant Cloud Selective-Risk Tournament (AURC & Accuracy/$)",
            "category": "core_llm",
            "status": "PARTIAL",
            "priority": 2,
            "sister": "sage",
            "hypothesis": (
                "Pit a free local 4B-8B stack (replay-cured LoRA + selective abstention router) "
                "head-to-head against frontier cloud APIs on selective risk (AURC) and accuracy per dollar."
            ),
            "notes": "Quartet & hard-boundary VPIN logged in Entries 034-035; full cost-normalized AURC tournament still open.",
            "linked_entries": ["Entry 034", "Entry 035"],
            "tags": ["aurc", "routing", "selective-abstention", "cost"],
        },
        {
            "id": 11,
            "title": "Voice / ASR Null-Input Hallucination Radar & Mid-Utterance Splicing",
            "category": "cross_modal",
            "status": "PARTIAL",
            "priority": 2,
            "sister": "lumen",
            "hypothesis": (
                "Track token-level A_tau, Phi_4, and Cross-Architecture Audio VPIN (Whisper vs "
                "Wav2Vec2/CTC) on noisy/silent audio to catch phantom phrases before printing, and "
                "test mid-utterance splicing on ambiguous syllables."
            ),
            "notes": "Initial Voice ASR tomography sealed in Entry 025; mid-utterance audio splicing remains open.",
            "linked_entries": ["Entry 025"],
            "tags": ["voice", "asr", "whisper", "wav2vec2", "cross-modal"],
        },
        {
            "id": 12,
            "title": "Medical Imaging Shortcut & Ambiguity Tomography (Retrospective Benchmark)",
            "category": "cross_modal",
            "status": "DONE",
            "priority": 2,
            "sister": "flora",
            "hypothesis": (
                "On strictly de-identified retrospective datasets, compare CNN, ViT, and VLM "
                "Cross-Family Vision VPIN and border-mask Delta A_tau shortcut detection "
                "(advisory_only=True, non-clinical computational research)."
            ),
            "notes": "Completed and sealed in Entry 025 (entry025_voice_medical_tomography).",
            "linked_entries": ["Entry 025"],
            "tags": ["medical-imaging", "vision-vpin", "clever-hans", "non-clinical"],
        },
        {
            "id": 13,
            "title": "Vision-Language Blind-Guess Detector (Target-Masked Control)",
            "category": "cross_modal",
            "status": "OPEN",
            "priority": 1,
            "sister": "lumen",
            "hypothesis": (
                "Compare a VLM's A_tau and Phi_4 on a real image versus a target-masked/blurred "
                "control image; persistent Phi_4 > 0.90 after target erasure proves language-prior "
                "hallucination rather than visual grounding."
            ),
            "notes": "Fast, visually striking cross-modal proof runnable locally with Gemma-4 / Qwen-VL.",
            "tags": ["vlm", "vision", "grounding", "hallucination", "masked-control"],
        },
        {
            "id": 14,
            "title": "Binary RE Obfuscation Seismograph (Ablation <-> GEM on x86/ARM64)",
            "category": "security",
            "status": "OPEN",
            "priority": 1,
            "sister": "mono",
            "hypothesis": (
                "Feed stripped and obfuscated x86_64/ARM64 assembly blocks into Dense versus SSM "
                "code models to test whether sudden A_tau spikes pinpoint opaque predicates, "
                "junk-code sleds, and anti-disassembly traps automatically."
            ),
            "notes": "Direct bridge between ABLATION binary reverse engineering and GEM distributional optics.",
            "tags": ["reverse-engineering", "ablation", "x86", "arm64", "obfuscation"],
        },
        {
            "id": 15,
            "title": "Musical Bandpass Resonance (K_band & R_tau on MIDI via zoe-voice)",
            "category": "creativity",
            "status": "OPEN",
            "priority": 3,
            "sister": "lumen",
            "hypothesis": (
                "Apply Capped-Tsallis K_band and Poetic Resonance R_tau over chord and melody "
                "distributions via zoe-voice MIDI rendering to separate cliched progressions from "
                "chromatic noise."
            ),
            "notes": "Wildcard cross-modal test leveraging zoe-voice MIDI synthesis.",
            "tags": ["music", "midi", "k_band", "r_tau", "zoe-voice"],
        },
        {
            "id": 16,
            "title": "Preclinical Protein Mutation Seismograph (ESM-2 vs ProtT5)",
            "category": "cross_modal",
            "status": "OPEN",
            "priority": 3,
            "sister": "flora",
            "hypothesis": (
                "Feed wild-type versus single-point mutant sequences into ESM-2 and ProtT5 to test "
                "whether local Delta A_tau and Delta Phi_4 predict public ProteinGym fitness scores "
                "better than single-model log-likelihood ratios (strictly computational, wet-lab required)."
            ),
            "notes": "Non-clinical retrospective computational benchmark on public ProteinGym.",
            "tags": ["protein", "esm2", "prott5", "proteingym", "non-clinical"],
        },
        {
            "id": 17,
            "title": "Bad Weights Forensics & Forks + 1 Bad Line Causal Ablation",
            "category": "security",
            "status": "OPEN",
            "priority": 1,
            "sister": "gemma",
            "hypothesis": (
                "Pair static parent-model backtracking (W -> W_0) and task-vector SVD slicing "
                "(Delta_W = W - W_0) in GEM's Blue column with rank-k causal ablation (Black) and "
                "live A_tau / D_K logit-diff probing (Pink) on a controlled 'forks + 1 bad line' pair."
            ),
            "notes": "Paused Dec 25 while RAM was occupied by hardware labs; ready for clean local prototype.",
            "linked_files": ["/home/cowboy/Documents/Brainstorm Notes + Bad Weights.txt"],
            "counterexamples": ["Neuron permutation symmetry", "Goldwasser et al. (2022) undetectable backdoors"],
            "tags": ["weight-diff", "svd", "forensics", "causal-ablation", "safetensors"],
        },
        {
            "id": 18,
            "title": "Six Applied A_tau + Phi_4 + VPIN Systems (ABS Brakes, Local Jury, Thermostat)",
            "category": "applied",
            "status": "OPEN",
            "priority": 1,
            "sister": "tosi",
            "hypothesis": (
                "Productize the sealed A_tau / Phi_4 / VPIN_canon engine into six concrete tools: "
                "(1) Pre-Action ABS Brakes for agents, (2) Phi_4-weighted Local Jury, (3) <200ms "
                "Thinking-Budget Thermostat, (4) Nightly Model-Drift Radar, (5) Active-Learning "
                "Curriculum Filter, and (6) SHA-384 AI Flight Data Recorder."
            ),
            "notes": "Saved Dec 26 after Entry 035 live VPIN results (HB-MPRO-04 sharpness-weighted jury win).",
            "linked_files": ["/home/cowboy/Documents/1 ABS Brakes for Autonomous.txt"],
            "linked_entries": ["Entry 035"],
            "tags": ["abs-brakes", "local-jury", "thermostat", "drift-radar", "curriculum"],
        },
    )
    cards: list[IdeaCard] = []
    for row in rows:
        item = dict(row)
        item["created_at"] = ts
        item["updated_at"] = ts
        cards.append(IdeaCard.from_dict(item))
    return cards


def _compute_vault_sha384(payload_without_hash: Mapping[str, Any]) -> str:
    canon = json.dumps(payload_without_hash, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha384(canon.encode("utf-8")).hexdigest()


def discover_omr_entries(omr_root: pathlib.Path | str | None = None) -> dict[str, Any]:
    """Scan Operational-Metacognition-Research/experiments/ for entryNNN_* folders."""
    root = pathlib.Path(omr_root) if omr_root else DEFAULT_OMR_ROOT
    exp_dir = root / "experiments"
    entries: dict[int, str] = {}
    if exp_dir.is_dir():
        for child in sorted(exp_dir.iterdir()):
            if not child.is_dir():
                continue
            m = re.match(r"^entry0*(\d+)(?:_(.*))?$", child.name, re.IGNORECASE)
            if m:
                num = int(m.group(1))
                entries[num] = child.name
    max_num = max(entries.keys()) if entries else 0
    return {
        "omr_root": str(root),
        "found": bool(entries),
        "count": len(entries),
        "latest_entry_num": max_num,
        "latest_entry": f"Entry {max_num:03d}" if max_num else "",
        "next_entry_num": max_num + 1 if max_num else 1,
        "next_entry": f"Entry {max_num + 1:03d}" if max_num else "Entry 001",
        "entries": {f"Entry {k:03d}": v for k, v in sorted(entries.items())},
    }


def resolve_vault_path(path: pathlib.Path | str | None = None) -> pathlib.Path:
    if path is not None:
        return pathlib.Path(path).expanduser()
    env_p = os.environ.get("GEM_IDEA_VAULT_PATH", "").strip()
    if env_p:
        return pathlib.Path(env_p).expanduser()
    return DEFAULT_VAULT_PATH


class IdeaVaultStore:
    """Atomic, SHA-384-sealed JSON store for GEM Idea Vault."""

    def __init__(
        self,
        path: pathlib.Path | str | None = None,
        *,
        omr_root: pathlib.Path | str | None = None,
        auto_seed: bool = True,
    ) -> None:
        self.path: pathlib.Path = resolve_vault_path(path)
        self.omr_root: pathlib.Path = pathlib.Path(omr_root) if omr_root else DEFAULT_OMR_ROOT
        self.auto_seed: bool = bool(auto_seed)
        self.ideas: list[IdeaCard] = []
        self.omr_sync: dict[str, Any] = {}
        self.vault_sha384: str = ""
        self.updated_at: str = ""
        self._last_mtime_ns: int = 0
        self.load()

    def _canonical_body(self) -> dict[str, Any]:
        ordered = sorted(self.ideas, key=lambda c: c.id)
        return {
            "contract": IDEA_VAULT_CONTRACT,
            "schema_version": IDEA_VAULT_SCHEMA_VERSION,
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
            "updated_at": self.updated_at,
            "omr_sync": dict(self.omr_sync),
            "ideas": [card.to_dict() for card in ordered],
        }

    def verify_integrity(self) -> dict[str, Any]:
        """Verify on-disk SHA-384 seal without mutating state."""
        if not self.path.exists():
            return {"ok": False, "reason": "vault_file_missing", "path": str(self.path)}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception as exc:
            return {"ok": False, "reason": f"json_error: {exc}", "path": str(self.path)}
        stored = str(raw.get("vault_sha384", ""))
        body = {k: v for k, v in raw.items() if k != "vault_sha384"}
        expected = _compute_vault_sha384(body)
        return {
            "ok": bool(stored) and stored == expected,
            "stored_sha384": stored,
            "computed_sha384": expected,
            "count": len(raw.get("ideas") or []),
            "path": str(self.path),
        }

    def load(self) -> list[IdeaCard]:
        """Load vault from disk, seeding canonical ideas on first run."""
        if not self.path.exists():
            self.ideas = _seed_ideas() if self.auto_seed else []
            self.omr_sync = discover_omr_entries(self.omr_root)
            self.updated_at = _utc_now_iso()
            self.save()
            return list(self.ideas)

        raw = json.loads(self.path.read_text(encoding="utf-8"))
        loaded_cards: list[IdeaCard] = []
        seen_ids: set[int] = set()
        for item in raw.get("ideas") or []:
            if not isinstance(item, Mapping):
                continue
            card = IdeaCard.from_dict(item)
            if card.id in seen_ids:
                continue
            seen_ids.add(card.id)
            loaded_cards.append(card)
        loaded_cards.sort(key=lambda c: c.id)
        self.ideas = loaded_cards
        self.omr_sync = dict(raw.get("omr_sync") or {})
        self.updated_at = str(raw.get("updated_at") or _utc_now_iso())
        self.vault_sha384 = str(raw.get("vault_sha384") or "")
        try:
            self._last_mtime_ns = self.path.stat().st_mtime_ns
        except OSError:
            self._last_mtime_ns = 0
        return list(self.ideas)

    def reload_if_changed(self) -> bool:
        """Reload only if another process or AI room updated vault.json (single os.stat syscall)."""
        try:
            mtime_ns = os.stat(self.path).st_mtime_ns
        except OSError:
            return False
        if mtime_ns != self._last_mtime_ns:
            self.load()
            return True
        return False

    def save(self) -> str:
        """Atomically persist vault.json with a fresh SHA-384 seal."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.updated_at = _utc_now_iso()
        body = self._canonical_body()
        self.vault_sha384 = _compute_vault_sha384(body)
        envelope = dict(body)
        envelope["vault_sha384"] = self.vault_sha384
        serialized = json.dumps(envelope, indent=2, ensure_ascii=True) + "\n"

        fd, tmp_name = tempfile.mkstemp(
            prefix=".vault_",
            suffix=".tmp",
            dir=str(self.path.parent),
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(serialized)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, self.path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        try:
            self._last_mtime_ns = self.path.stat().st_mtime_ns
        except OSError:
            self._last_mtime_ns = 0
        return self.vault_sha384

    def next_id(self) -> int:
        if not self.ideas:
            return 0
        return max(c.id for c in self.ideas) + 1

    def get(self, idea_id: int) -> IdeaCard | None:
        target = int(idea_id)
        for card in self.ideas:
            if card.id == target:
                return card
        return None

    def list_ideas(
        self,
        *,
        status: str = "",
        category: str = "",
        query: str = "",
        priority: int | None = None,
    ) -> list[IdeaCard]:
        want_status = normalize_status(status) if status and status.upper() != "ALL" else ""
        want_cat = normalize_category(category) if category and category.lower() != "all" else ""
        q = str(query or "").strip().lower()
        out: list[IdeaCard] = []
        for card in sorted(self.ideas, key=lambda c: c.id):
            if want_status and card.status != want_status:
                continue
            if want_cat and card.category != want_cat:
                continue
            if priority is not None and card.priority != normalize_priority(priority):
                continue
            if q:
                hay = " ".join(
                    [
                        f"#{card.id}",
                        str(card.id),
                        card.title,
                        card.category,
                        card.status,
                        card.sister,
                        card.hypothesis,
                        card.notes,
                        " ".join(card.tags),
                        " ".join(card.linked_entries),
                        " ".join(card.counterexamples),
                    ]
                ).lower()
                if q not in hay:
                    continue
            out.append(card)
        return out

    def status_counts(self) -> dict[str, int]:
        counts = {"ALL": len(self.ideas)}
        for st in IDEA_STATUSES:
            counts[st] = 0
        for card in self.ideas:
            counts[card.status] = counts.get(card.status, 0) + 1
        return counts

    def add_idea(
        self,
        title: str,
        *,
        category: str = "core_llm",
        status: str = "OPEN",
        priority: int = 2,
        sister: str = "sage",
        hypothesis: str = "",
        notes: str = "",
        linked_entries: Sequence[str] | str | None = None,
        linked_files: Sequence[str] | str | None = None,
        tags: Sequence[str] | str | None = None,
        counterexamples: Sequence[str] | str | None = None,
        idea_id: int | None = None,
    ) -> IdeaCard:
        clean_title = _clean_text(title)
        if not clean_title:
            raise ValueError("Idea title must not be empty.")
        new_id = self.next_id() if idea_id is None else int(idea_id)
        if self.get(new_id) is not None:
            raise ValueError(f"Idea #{new_id} already exists.")
        now = _utc_now_iso()
        card = IdeaCard(
            id=new_id,
            title=clean_title,
            category=category,
            status=status,
            priority=priority,
            sister=sister,
            hypothesis=hypothesis,
            notes=notes,
            linked_entries=_clean_str_list(linked_entries),
            linked_files=_clean_str_list(linked_files),
            tags=_clean_str_list(tags),
            counterexamples=_clean_str_list(counterexamples),
            created_at=now,
            updated_at=now,
        )
        self.ideas.append(card)
        self.ideas.sort(key=lambda c: c.id)
        self.save()
        return card

    def update_idea(self, idea_id: int, **fields: Any) -> IdeaCard:
        card = self.get(idea_id)
        if card is None:
            raise KeyError(f"Idea #{idea_id} not found.")
        if "title" in fields and fields["title"] is not None:
            t = _clean_text(fields["title"])
            if not t:
                raise ValueError("Idea title must not be empty.")
            card.title = t
        if "category" in fields and fields["category"] is not None:
            card.category = normalize_category(fields["category"])
        if "status" in fields and fields["status"] is not None:
            card.status = normalize_status(fields["status"])
        if "priority" in fields and fields["priority"] is not None:
            card.priority = normalize_priority(fields["priority"])
        if "sister" in fields and fields["sister"] is not None:
            card.sister = normalize_sister(fields["sister"])
        if "hypothesis" in fields and fields["hypothesis"] is not None:
            card.hypothesis = _clean_text(fields["hypothesis"])
        if "notes" in fields and fields["notes"] is not None:
            card.notes = _clean_text(fields["notes"])
        if "linked_entries" in fields and fields["linked_entries"] is not None:
            card.linked_entries = _clean_str_list(fields["linked_entries"])
        if "linked_files" in fields and fields["linked_files"] is not None:
            card.linked_files = _clean_str_list(fields["linked_files"])
        if "tags" in fields and fields["tags"] is not None:
            card.tags = _clean_str_list(fields["tags"])
        if "counterexamples" in fields and fields["counterexamples"] is not None:
            card.counterexamples = _clean_str_list(fields["counterexamples"])
        card.updated_at = _utc_now_iso()
        self.save()
        return card

    def append_note(self, idea_id: int, note: str) -> IdeaCard:
        card = self.get(idea_id)
        if card is None:
            raise KeyError(f"Idea #{idea_id} not found.")
        clean = _clean_text(note)
        if not clean:
            return card
        stamp = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%d")
        addition = f"[{stamp}] {clean}"
        card.notes = f"{card.notes}\n{addition}".strip() if card.notes else addition
        card.updated_at = _utc_now_iso()
        self.save()
        return card

    def link_entry(self, idea_id: int, entry_label: str, *, mark_status: str | None = None) -> IdeaCard:
        card = self.get(idea_id)
        if card is None:
            raise KeyError(f"Idea #{idea_id} not found.")
        raw = _clean_text(entry_label)
        m = re.match(r"^(?:entry\s*)?0*(\d+)$", raw, re.IGNORECASE)
        normalized = f"Entry {int(m.group(1)):03d}" if m else raw
        if normalized and normalized not in card.linked_entries:
            card.linked_entries.append(normalized)
        if mark_status:
            card.status = normalize_status(mark_status)
        card.updated_at = _utc_now_iso()
        self.save()
        return card

    def delete_idea(self, idea_id: int) -> bool:
        target = int(idea_id)
        before = len(self.ideas)
        self.ideas = [c for c in self.ideas if c.id != target]
        if len(self.ideas) == before:
            return False
        self.save()
        return True

    def sync_with_omr(self, omr_root: pathlib.Path | str | None = None) -> dict[str, Any]:
        """Cross-check vault against OMR experiments/ on disk without overwriting manual edits."""
        root = pathlib.Path(omr_root) if omr_root else self.omr_root
        info = discover_omr_entries(root)
        disk_entries = info.get("entries") or {}
        verified_links = 0
        missing_links: list[dict[str, Any]] = []
        for card in self.ideas:
            for entry in card.linked_entries:
                m = re.match(r"^Entry\s+0*(\d+)$", entry, re.IGNORECASE)
                if not m:
                    continue
                key = f"Entry {int(m.group(1)):03d}"
                if key in disk_entries:
                    verified_links += 1
                else:
                    missing_links.append({"idea_id": card.id, "entry": key})
        info["synced_at"] = _utc_now_iso()
        info["verified_links"] = verified_links
        info["missing_links"] = missing_links
        self.omr_sync = info
        self.save()
        return dict(info)

    def next_recommended(self, limit: int = 5) -> list[IdeaCard]:
        """Return top-priority actionable ideas (IN_PROGRESS first, then OPEN, then PARTIAL)."""
        rank = {"IN_PROGRESS": 0, "OPEN": 1, "PARTIAL": 2}
        candidates = [c for c in self.ideas if c.status in rank]
        candidates.sort(key=lambda c: (rank[c.status], c.priority, c.id))
        return candidates[: max(1, int(limit))]

    def format_lab_brief(self, idea_id: int) -> str:
        """Emit a compact, zero-backtracking handoff packet for any AI room or terminal."""
        card = self.get(idea_id)
        if card is None:
            raise KeyError(f"Idea #{idea_id} not found.")
        next_slot = str(self.omr_sync.get("next_entry") or discover_omr_entries(self.omr_root).get("next_entry") or "Entry 039")
        entries_str = ", ".join(card.linked_entries) if card.linked_entries else "(none yet)"
        files_str = ", ".join(card.linked_files) if card.linked_files else "(none)"
        cex_str = ", ".join(card.counterexamples) if card.counterexamples else "(none logged)"
        tags_str = ", ".join(card.tags) if card.tags else "(none)"
        lines = [
            f"[GEM IDEA VAULT BRIEF | #{card.id} | {card.status} | P{card.priority} | Next OMR Slot: {next_slot}]",
            f"Title: {card.title}",
            f"Category: {IDEA_CATEGORY_LABELS.get(card.category, card.category)} | Sister Lead: {card.sister}",
            f"Hypothesis: {card.hypothesis or '(add pre-registered hypothesis before running)'}",
            f"Linked Entries: {entries_str}",
            f"Linked Files: {files_str}",
            f"Tags: {tags_str}",
            f"Counterexamples / Limits: {cex_str}",
            f"Notes: {card.notes or '(none)'}",
            f"Vault: {self.path} (sha384:{self.vault_sha384[:12]})",
            "Guardrails: pre-register before run | advisory_only=True | zero U+2014 em dashes",
        ]
        return "\n".join(lines)

    def snapshot(self) -> dict[str, Any]:
        return {
            "contract": IDEA_VAULT_CONTRACT,
            "path": str(self.path),
            "vault_sha384": self.vault_sha384,
            "updated_at": self.updated_at,
            "counts": self.status_counts(),
            "omr_sync": dict(self.omr_sync),
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
            "ideas": [c.to_dict() for c in sorted(self.ideas, key=lambda x: x.id)],
        }


# ---------------------------------------------------------------------------
# Native GTK3 GEM OS Canvas App (`GemIdeaVaultView`)
# ---------------------------------------------------------------------------


class GemIdeaVaultView:
    """Dedicated full-panel GTK3 Idea Vault app inside GEM OS Canvas.

    Lazy-imports PyGObject/GTK3 so `IdeaVaultStore` stays 100% headless-safe.
    """

    def __init__(
        self,
        store: IdeaVaultStore | None = None,
        *,
        on_send_to_terminal: Callable[[str], None] | None = None,
        on_status: Callable[[str], None] | None = None,
        on_log_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gdk, GLib, Gtk, Pango

        self._Gtk = Gtk
        self._Gdk = Gdk
        self._GLib = GLib
        self._Pango = Pango

        self.store: IdeaVaultStore = store or IdeaVaultStore()
        self._on_send_to_terminal = on_send_to_terminal
        self._on_status = on_status
        self._on_log_event = on_log_event

        self._active_status: str = "ALL"
        self._active_category: str = "all"
        self._search_query: str = ""
        self._selected_id: int | None = None
        self._creating_new: bool = False
        self._delete_armed_id: int | None = None
        self._suppress_signals: bool = False
        self._row_widgets: dict[int, Any] = {}
        self._filter_buttons: dict[str, Any] = {}
        self._watch_timer_id: int = 0

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.widget.get_style_context().add_class("gem-vault-root")

        self._build_toolbar()
        self._build_body()
        self._build_footer()

        # Select first open/recommended idea by default
        recs = self.store.next_recommended(limit=1)
        if recs:
            self._selected_id = recs[0].id
        elif self.store.ideas:
            self._selected_id = self.store.ideas[0].id

        self.refresh(reload_disk=False)
        self.widget.connect("map", self._on_widget_map)
        self.widget.connect("unmap", self._on_widget_unmap)
        self.widget.connect("destroy", self._on_widget_destroy)

    def _on_widget_map(self, *_args: Any) -> None:
        self._poll_disk_changes()
        if self._watch_timer_id == 0:
            self._watch_timer_id = self._GLib.timeout_add(2000, self._poll_disk_changes)

    def _on_widget_unmap(self, *_args: Any) -> None:
        if self._watch_timer_id:
            try:
                self._GLib.source_remove(self._watch_timer_id)
            except Exception:
                pass
            self._watch_timer_id = 0

    def _poll_disk_changes(self) -> bool:
        if not self.widget.get_mapped():
            self._watch_timer_id = 0
            return False
        try:
            if not self._creating_new and self.store.reload_if_changed():
                self.refresh(reload_disk=False)
                self._emit_status(
                    f"Auto-synced external update ({len(self.store.ideas)} ideas, sha384:{self.store.vault_sha384[:12]})"
                )
        except Exception:
            pass
        return True

    def _on_widget_destroy(self, *_args: Any) -> None:
        if self._watch_timer_id:
            try:
                self._GLib.source_remove(self._watch_timer_id)
            except Exception:
                pass
            self._watch_timer_id = 0

    def _emit_status(self, msg: str) -> None:
        clean = _clean_text(msg)
        if hasattr(self, "_status_lbl"):
            self._status_lbl.set_text(clean)
        if callable(self._on_status):
            try:
                self._on_status(clean)
            except Exception:
                pass

    def _log_vault_event(self, action: str, idea_id: int | None = None, detail: str = "") -> None:
        if callable(self._on_log_event):
            try:
                self._on_log_event(
                    {
                        "kind": "idea_vault",
                        "action": action,
                        "idea_id": idea_id,
                        "detail": _clean_text(detail),
                        "vault_sha384": self.store.vault_sha384[:16],
                    }
                )
            except Exception:
                pass

    def _build_toolbar(self) -> None:
        Gtk = self._Gtk
        top = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        top.get_style_context().add_class("gem-vault-bar")

        row1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        pill_scroll = Gtk.ScrolledWindow()
        pill_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        pill_scroll.set_shadow_type(Gtk.ShadowType.NONE)
        self._filter_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        for st in ("ALL", "OPEN", "IN_PROGRESS", "PARTIAL", "DONE", "PARKED"):
            lbl = "All" if st == "ALL" else IDEA_STATUS_LABELS[st]
            btn = Gtk.ToggleButton(label=lbl)
            btn.set_can_focus(False)
            btn.get_style_context().add_class("gem-vault-pill")
            btn.set_active(st == "ALL")
            btn.connect("toggled", self._on_status_filter_toggled, st)
            self._filter_box.pack_start(btn, False, False, 0)
            self._filter_buttons[st] = btn
        pill_scroll.add(self._filter_box)
        row1.pack_start(pill_scroll, True, True, 0)

        self._omr_badge_lbl = Gtk.Label(label="", xalign=1)
        self._omr_badge_lbl.get_style_context().add_class("gem-vault-badge-omr")
        row1.pack_end(self._omr_badge_lbl, False, False, 0)
        top.pack_start(row1, False, False, 0)

        row2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._search_entry = Gtk.SearchEntry()
        self._search_entry.set_placeholder_text("Search #id, title, tag, hypothesis...")
        self._search_entry.connect("search-changed", self._on_search_changed)
        row2.pack_start(self._search_entry, True, True, 0)

        self._cat_filter_combo = Gtk.ComboBoxText()
        self._cat_filter_combo.append("all", "All Categories")
        for cid in IDEA_CATEGORIES:
            self._cat_filter_combo.append(cid, IDEA_CATEGORY_LABELS[cid])
        self._cat_filter_combo.set_active_id("all")
        self._cat_filter_combo.connect("changed", self._on_category_filter_changed)
        row2.pack_start(self._cat_filter_combo, False, False, 0)

        self._new_btn = Gtk.Button(label="+ New")
        self._new_btn.set_can_focus(False)
        self._new_btn.get_style_context().add_class("gem-vault-action-btn")
        self._new_btn.connect("clicked", lambda *_: self.begin_new_idea())
        row2.pack_start(self._new_btn, False, False, 0)

        self._sync_btn = Gtk.Button(label="Sync OMR")
        self._sync_btn.set_can_focus(False)
        self._sync_btn.get_style_context().add_class("gem-vault-action-btn")
        self._sync_btn.connect("clicked", lambda *_: self.sync_omr_now())
        row2.pack_start(self._sync_btn, False, False, 0)

        self._reload_btn = Gtk.Button(label="Reload")
        self._reload_btn.set_can_focus(False)
        self._reload_btn.get_style_context().add_class("gem-vault-pill")
        self._reload_btn.connect("clicked", lambda *_: self.refresh(reload_disk=True))
        row2.pack_start(self._reload_btn, False, False, 0)

        top.pack_start(row2, False, False, 0)
        self.widget.pack_start(top, False, False, 0)

    def _build_body(self) -> None:
        Gtk = self._Gtk
        Pango = self._Pango

        self._paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        self._paned.set_wide_handle(True)

        # Left Pane: scrollable card list (Cool GEM Blue column)
        left_frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        left_frame.get_style_context().add_class("gem-vault-list-frame")
        left_scroll = Gtk.ScrolledWindow()
        left_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        left_scroll.set_size_request(220, -1)
        self._list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        left_scroll.add(self._list_box)
        left_frame.pack_start(left_scroll, True, True, 0)
        self._paned.pack1(left_frame, True, False)

        # Right Pane: scrollable detail fields + pinned action bar (always visible)
        right_outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        right_outer.get_style_context().add_class("gem-vault-panel")

        right_scroll = Gtk.ScrolledWindow()
        right_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        editor = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)

        hdr_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._detail_id_lbl = Gtk.Label(label="#0", xalign=0)
        self._detail_id_lbl.get_style_context().add_class("gem-vault-kicker-pink")
        hdr_row.pack_start(self._detail_id_lbl, False, False, 0)

        self._quick_active_btn = Gtk.Button(label="Set Active")
        self._quick_active_btn.set_can_focus(False)
        self._quick_active_btn.get_style_context().add_class("gem-vault-btn-pink")
        self._quick_active_btn.connect("clicked", lambda *_: self._quick_set_status("IN_PROGRESS"))
        hdr_row.pack_end(self._quick_active_btn, False, False, 0)

        self._quick_done_btn = Gtk.Button(label="Mark Done")
        self._quick_done_btn.set_can_focus(False)
        self._quick_done_btn.get_style_context().add_class("gem-vault-action-btn")
        self._quick_done_btn.connect("clicked", lambda *_: self._quick_set_status("DONE"))
        hdr_row.pack_end(self._quick_done_btn, False, False, 0)
        editor.pack_start(hdr_row, False, False, 0)

        # Title
        self._title_entry = Gtk.Entry()
        self._title_entry.set_placeholder_text("Research idea title...")
        editor.pack_start(self._title_entry, False, False, 0)

        # Metadata row: Status | Priority | Category | Sister
        meta_grid = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)

        self._status_combo = Gtk.ComboBoxText()
        for st in IDEA_STATUSES:
            self._status_combo.append(st, IDEA_STATUS_LABELS[st])
        self._status_combo.set_active_id("OPEN")
        meta_grid.pack_start(self._status_combo, True, True, 0)

        self._priority_combo = Gtk.ComboBoxText()
        for p_val, p_lbl in (("1", "P1 High"), ("2", "P2 Normal"), ("3", "P3 Wildcard")):
            self._priority_combo.append(p_val, p_lbl)
        self._priority_combo.set_active_id("2")
        meta_grid.pack_start(self._priority_combo, True, True, 0)

        self._category_combo = Gtk.ComboBoxText()
        for cid in IDEA_CATEGORIES:
            self._category_combo.append(cid, IDEA_CATEGORY_LABELS[cid])
        self._category_combo.set_active_id("core_llm")
        meta_grid.pack_start(self._category_combo, True, True, 0)

        self._sister_combo = Gtk.ComboBoxText()
        for s_id in SISTER_SEATS:
            self._sister_combo.append(s_id, s_id.capitalize())
        self._sister_combo.set_active_id("sage")
        meta_grid.pack_start(self._sister_combo, True, True, 0)
        editor.pack_start(meta_grid, False, False, 0)

        def _labeled_textview(kicker: str, min_h: int) -> Any:
            lbl = Gtk.Label(label=kicker, xalign=0)
            lbl.get_style_context().add_class("gem-vault-kicker")
            editor.pack_start(lbl, False, False, 0)
            sc = Gtk.ScrolledWindow()
            sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
            sc.set_shadow_type(Gtk.ShadowType.IN)
            sc.set_size_request(-1, min_h)
            tv = Gtk.TextView()
            tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
            tv.get_style_context().add_class("gem-vault-textview")
            sc.add(tv)
            editor.pack_start(sc, False, False, 0)
            return tv

        self._hyp_tv = _labeled_textview("HYPOTHESIS / EXPERIMENT PROTOCOL", 82)
        self._notes_tv = _labeled_textview("WORKING NOTES & NEXT STEP", 68)

        def _paired_entries(
            left_kicker: str, left_ph: str, right_kicker: str, right_ph: str
        ) -> tuple[Any, Any]:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.set_homogeneous(True)
            out_entries = []
            for kicker, ph in ((left_kicker, left_ph), (right_kicker, right_ph)):
                col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
                lbl = Gtk.Label(label=kicker, xalign=0)
                lbl.get_style_context().add_class("gem-vault-kicker")
                ent = Gtk.Entry()
                ent.set_placeholder_text(ph)
                col.pack_start(lbl, False, False, 0)
                col.pack_start(ent, False, False, 0)
                row.pack_start(col, True, True, 0)
                out_entries.append(ent)
            editor.pack_start(row, False, False, 0)
            return out_entries[0], out_entries[1]

        self._entries_entry, self._tags_entry = _paired_entries(
            "LINKED OMR ENTRIES", "Entry 037, Entry 038",
            "TAGS", "chimera, a_tau, vpin",
        )
        self._files_entry, self._cex_entry = _paired_entries(
            "LINKED FILES / ARTIFACTS", "/home/cowboy/research/...",
            "COUNTEREXAMPLES & LIMITS", "F40a, permutation symmetry",
        )

        # Compact live brief preview inside subtle Blue -> Pink optical card
        prev_lbl = Gtk.Label(label="ZERO-TOKEN LAB BRIEF PREVIEW", xalign=0)
        prev_lbl.get_style_context().add_class("gem-vault-kicker-pink")
        editor.pack_start(prev_lbl, False, False, 0)
        brief_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        brief_box.get_style_context().add_class("gem-vault-brief-box")
        self._brief_preview_lbl = Gtk.Label(label="", xalign=0)
        self._brief_preview_lbl.set_line_wrap(True)
        self._brief_preview_lbl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self._brief_preview_lbl.set_selectable(True)
        self._brief_preview_lbl.get_style_context().add_class("gem-vault-meta")
        brief_box.pack_start(self._brief_preview_lbl, False, False, 0)
        editor.pack_start(brief_box, False, False, 0)

        right_scroll.add(editor)
        right_outer.pack_start(right_scroll, True, True, 0)

        # Pinned bottom action bar (always visible without scrolling)
        act_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        act_row.get_style_context().add_class("gem-vault-action-bar")
        self._save_btn = Gtk.Button(label="Save Idea")
        self._save_btn.set_can_focus(False)
        self._save_btn.get_style_context().add_class("gem-vault-action-btn")
        self._save_btn.connect("clicked", lambda *_: self.save_current_form())
        act_row.pack_start(self._save_btn, False, False, 0)

        self._copy_brief_btn = Gtk.Button(label="Copy Lab Brief")
        self._copy_brief_btn.set_can_focus(False)
        self._copy_brief_btn.get_style_context().add_class("gem-vault-action-btn")
        self._copy_brief_btn.connect("clicked", lambda *_: self.copy_active_brief())
        act_row.pack_start(self._copy_brief_btn, False, False, 0)

        self._send_term_btn = Gtk.Button(label="Send to Terminal")
        self._send_term_btn.set_can_focus(False)
        self._send_term_btn.get_style_context().add_class("gem-vault-btn-primary")
        self._send_term_btn.connect("clicked", lambda *_: self.send_active_brief_to_terminal())
        act_row.pack_start(self._send_term_btn, False, False, 0)

        self._delete_btn = Gtk.Button(label="Delete")
        self._delete_btn.set_can_focus(False)
        self._delete_btn.get_style_context().add_class("gem-vault-pill")
        self._delete_btn.connect("clicked", lambda *_: self._on_delete_clicked())
        act_row.pack_end(self._delete_btn, False, False, 0)
        right_outer.pack_start(act_row, False, False, 0)

        self._paned.pack2(right_outer, True, False)
        self._paned.set_position(360)
        self.widget.pack_start(self._paned, True, True, 0)

    def _build_footer(self) -> None:
        Gtk = self._Gtk
        self._status_lbl = Gtk.Label(label="", xalign=0)
        self._status_lbl.get_style_context().add_class("gem-vault-status-line")
        self.widget.pack_start(self._status_lbl, False, False, 0)

    def _get_tv_text(self, tv: Any) -> str:
        buf = tv.get_buffer()
        start, end = buf.get_bounds()
        return buf.get_text(start, end, True)

    def _set_tv_text(self, tv: Any, text: str) -> None:
        tv.get_buffer().set_text(str(text or ""))

    def _on_status_filter_toggled(self, btn: Any, status_key: str) -> None:
        if self._suppress_signals:
            return
        if not btn.get_active():
            if self._active_status == status_key:
                self._suppress_signals = True
                btn.set_active(True)
                self._suppress_signals = False
            return
        self._active_status = status_key
        self._suppress_signals = True
        for k, b in self._filter_buttons.items():
            b.set_active(k == status_key)
        self._suppress_signals = False
        self._rebuild_list()

    def _on_search_changed(self, entry: Any) -> None:
        self._search_query = str(entry.get_text() or "").strip()
        self._rebuild_list()

    def _on_category_filter_changed(self, combo: Any) -> None:
        self._active_category = str(combo.get_active_id() or "all")
        self._rebuild_list()

    def refresh(self, *, reload_disk: bool = True) -> None:
        """Reload from disk (if updated externally) and repaint filters, list, and detail."""
        if reload_disk:
            self.store.reload_if_changed()
        counts = self.store.status_counts()
        self._suppress_signals = True
        for st, btn in self._filter_buttons.items():
            base = "All" if st == "ALL" else IDEA_STATUS_LABELS[st]
            btn.set_label(f"{base} ({counts.get(st, 0)})")
        self._suppress_signals = False

        next_slot = str(self.store.omr_sync.get("next_entry") or "Entry 039")
        self._omr_badge_lbl.set_text(f"Next OMR: {next_slot}")
        self._rebuild_list()
        if not self._creating_new:
            self._populate_form(self._selected_id)
        self._emit_status(
            f"Vault: {len(self.store.ideas)} ideas | Open: {counts.get('OPEN', 0)} | "
            f"SHA-384: {self.store.vault_sha384[:12]} | CLI: gem-dashboard vault list"
        )

    def _rebuild_list(self) -> None:
        Gtk = self._Gtk
        Pango = self._Pango
        for child in list(self._list_box.get_children()):
            self._list_box.remove(child)
        self._row_widgets.clear()

        filtered = self.store.list_ideas(
            status=self._active_status,
            category=self._active_category,
            query=self._search_query,
        )
        if not filtered:
            empty = Gtk.Label(label="No ideas match the active filter.", xalign=0)
            empty.get_style_context().add_class("gem-vault-meta")
            self._list_box.pack_start(empty, False, False, 6)
            self._list_box.show_all()
            return

        if not self._creating_new and (self._selected_id is None or all(c.id != self._selected_id for c in filtered)):
            self._selected_id = filtered[0].id

        for card in filtered:
            eb = Gtk.EventBox()
            eb.set_above_child(False)
            card_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            card_box.get_style_context().add_class("gem-vault-card")
            if not self._creating_new and card.id == self._selected_id:
                card_box.get_style_context().add_class("gem-vault-card-selected")

            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            id_lbl = Gtk.Label(label=f"#{card.id}", xalign=0)
            id_lbl.get_style_context().add_class("gem-vault-id")
            top.pack_start(id_lbl, False, False, 0)

            st_lbl = Gtk.Label(label=IDEA_STATUS_LABELS.get(card.status, card.status).upper())
            st_ctx = st_lbl.get_style_context()
            st_ctx.add_class("gem-vault-badge")
            badge_cls = {
                "OPEN": "gem-vault-badge-open",
                "IN_PROGRESS": "gem-vault-badge-active",
                "PARTIAL": "gem-vault-badge-partial",
                "DONE": "gem-vault-badge-done",
                "PARKED": "gem-vault-badge-parked",
            }.get(card.status, "gem-vault-badge-open")
            st_ctx.add_class(badge_cls)
            top.pack_start(st_lbl, False, False, 0)

            p_lbl = Gtk.Label(label=f"P{card.priority}")
            p_lbl.get_style_context().add_class("gem-vault-meta")
            top.pack_start(p_lbl, False, False, 0)

            cat_lbl = Gtk.Label(label=IDEA_CATEGORY_LABELS.get(card.category, card.category), xalign=1)
            cat_lbl.get_style_context().add_class("gem-vault-meta")
            top.pack_end(cat_lbl, False, False, 0)
            card_box.pack_start(top, False, False, 0)

            t_lbl = Gtk.Label(label=card.title, xalign=0)
            t_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            t_lbl.get_style_context().add_class("gem-vault-title")
            card_box.pack_start(t_lbl, False, False, 0)

            sub_parts = [f"sister:{card.sister}"]
            if card.linked_entries:
                sub_parts.append(" | ".join(card.linked_entries))
            sub_lbl = Gtk.Label(label="  ".join(sub_parts), xalign=0)
            sub_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            sub_lbl.get_style_context().add_class("gem-vault-meta")
            card_box.pack_start(sub_lbl, False, False, 0)

            eb.add(card_box)
            eb.connect("button-press-event", self._on_card_clicked, card.id)
            self._list_box.pack_start(eb, False, False, 0)
            self._row_widgets[card.id] = card_box

        self._list_box.show_all()

    def _on_card_clicked(self, _widget: Any, _event: Any, idea_id: int) -> bool:
        self.select_idea(idea_id)
        return True

    def select_idea(self, idea_id: int) -> None:
        self._creating_new = False
        self._delete_armed_id = None
        self._delete_btn.set_label("Delete")
        self._selected_id = int(idea_id)
        self._rebuild_list()
        self._populate_form(self._selected_id)

    def _populate_form(self, idea_id: int | None) -> None:
        card = self.store.get(idea_id) if idea_id is not None else None
        if card is None:
            self._detail_id_lbl.set_text("NEW IDEA")
            self._title_entry.set_text("")
            self._status_combo.set_active_id("OPEN")
            self._priority_combo.set_active_id("2")
            self._category_combo.set_active_id("core_llm")
            self._sister_combo.set_active_id("sage")
            self._set_tv_text(self._hyp_tv, "")
            self._set_tv_text(self._notes_tv, "")
            self._entries_entry.set_text("")
            self._tags_entry.set_text("")
            self._files_entry.set_text("")
            self._cex_entry.set_text("")
            self._brief_preview_lbl.set_text("")
            self._save_btn.set_label("Create Idea")
            return

        self._detail_id_lbl.set_text(f"IDEA #{card.id}  |  UPDATED {card.updated_at}")
        self._title_entry.set_text(card.title)
        self._status_combo.set_active_id(card.status)
        self._priority_combo.set_active_id(str(card.priority))
        self._category_combo.set_active_id(card.category)
        self._sister_combo.set_active_id(card.sister)
        self._set_tv_text(self._hyp_tv, card.hypothesis)
        self._set_tv_text(self._notes_tv, card.notes)
        self._entries_entry.set_text(", ".join(card.linked_entries))
        self._tags_entry.set_text(", ".join(card.tags))
        self._files_entry.set_text(", ".join(card.linked_files))
        self._cex_entry.set_text(", ".join(card.counterexamples))
        self._brief_preview_lbl.set_text(self.store.format_lab_brief(card.id))
        self._save_btn.set_label("Save Idea")

    def begin_new_idea(self) -> None:
        self._creating_new = True
        self._delete_armed_id = None
        self._delete_btn.set_label("Delete")
        self._rebuild_list()
        self._populate_form(None)
        self._detail_id_lbl.set_text(f"NEW IDEA (#{self.store.next_id()})")
        self._title_entry.grab_focus()
        self._emit_status(f"Drafting new Idea #{self.store.next_id()} -- fill fields and click Create Idea.")

    def save_current_form(self) -> IdeaCard | None:
        title = _clean_text(self._title_entry.get_text())
        if not title:
            self._emit_status("Enter an idea title before saving.")
            return None
        kwargs = {
            "title": title,
            "status": str(self._status_combo.get_active_id() or "OPEN"),
            "priority": int(self._priority_combo.get_active_id() or "2"),
            "category": str(self._category_combo.get_active_id() or "core_llm"),
            "sister": str(self._sister_combo.get_active_id() or "sage"),
            "hypothesis": self._get_tv_text(self._hyp_tv),
            "notes": self._get_tv_text(self._notes_tv),
            "linked_entries": self._entries_entry.get_text(),
            "tags": self._tags_entry.get_text(),
            "linked_files": self._files_entry.get_text(),
            "counterexamples": self._cex_entry.get_text(),
        }
        if self._creating_new or self._selected_id is None:
            card = self.store.add_idea(**kwargs)
            self._creating_new = False
            self._selected_id = card.id
            self._log_vault_event("add", card.id, card.title)
            self.refresh(reload_disk=False)
            self._emit_status(f"Created Idea #{card.id}: {card.title} (sha384:{self.store.vault_sha384[:12]})")
            return card

        card = self.store.update_idea(self._selected_id, **kwargs)
        self._log_vault_event("update", card.id, f"{card.status} | {card.title}")
        self.refresh(reload_disk=False)
        self._emit_status(f"Saved Idea #{card.id} ({card.status}) -- sha384:{self.store.vault_sha384[:12]}")
        return card

    def _quick_set_status(self, new_status: str) -> None:
        if self._creating_new or self._selected_id is None:
            self._status_combo.set_active_id(new_status)
            return
        card = self.store.update_idea(self._selected_id, status=new_status)
        self._log_vault_event("status", card.id, card.status)
        self.refresh(reload_disk=False)
        self._emit_status(f"Idea #{card.id} marked {card.status}.")

    def _on_delete_clicked(self) -> None:
        if self._creating_new or self._selected_id is None:
            self._creating_new = False
            self.refresh(reload_disk=False)
            return
        if self._delete_armed_id != self._selected_id:
            self._delete_armed_id = self._selected_id
            self._delete_btn.set_label("Confirm Delete?")
            self._emit_status(f"Click 'Confirm Delete?' again to permanently remove Idea #{self._selected_id}.")
            return
        target = self._selected_id
        self._delete_armed_id = None
        self._delete_btn.set_label("Delete")
        self.store.delete_idea(target)
        self._selected_id = self.store.ideas[0].id if self.store.ideas else None
        self._log_vault_event("delete", target, "removed")
        self.refresh(reload_disk=False)
        self._emit_status(f"Deleted Idea #{target}.")

    def sync_omr_now(self) -> dict[str, Any]:
        info = self.store.sync_with_omr()
        self._log_vault_event("sync_omr", None, str(info.get("next_entry", "")))
        self.refresh(reload_disk=False)
        self._emit_status(
            f"OMR Sync: {info.get('count', 0)} folders found | Latest: {info.get('latest_entry') or 'none'} | "
            f"Next Slot: {info.get('next_entry')} | Verified links: {info.get('verified_links', 0)}"
        )
        return info

    def copy_active_brief(self) -> str:
        if self._creating_new or self._selected_id is None:
            self._emit_status("Select or save an idea first to copy its Lab Brief.")
            return ""
        brief = self.store.format_lab_brief(self._selected_id)
        try:
            cb = self._Gtk.Clipboard.get(self._Gdk.SELECTION_CLIPBOARD)
            cb.set_text(brief, -1)
            cb.store()
        except Exception:
            pass
        self._emit_status(f"Copied Lab Brief for Idea #{self._selected_id} to clipboard.")
        return brief

    def send_active_brief_to_terminal(self) -> str:
        if self._creating_new or self._selected_id is None:
            self._emit_status("Select or save an idea first to send to Terminal.")
            return ""
        brief = self.store.format_lab_brief(self._selected_id)
        next_slot = str(self.store.omr_sync.get("next_entry") or "Entry 039")
        prompt = f"Let's work on Idea #{self._selected_id} ({next_slot}):\n{brief}"
        if callable(self._on_send_to_terminal):
            try:
                self._on_send_to_terminal(prompt)
                self._emit_status(f"Sent Idea #{self._selected_id} Lab Brief to GEM Terminal.")
                return prompt
            except Exception:
                pass
        return self.copy_active_brief()


def launch_standalone_vault_window(
    *,
    vault_path: pathlib.Path | str | None = None,
    omr_root: pathlib.Path | str | None = None,
) -> int:
    """Open GEM Idea Vault in its own standalone GTK3 window (zero collision with active GEM PID)."""
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, Gtk

    prov = Gtk.CssProvider()
    prov.load_from_data(IDEA_VAULT_CSS.encode("utf-8"))
    screen = Gdk.Screen.get_default()
    if screen is not None:
        Gtk.StyleContext.add_provider_for_screen(
            screen, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    settings = Gtk.Settings.get_default()
    if settings is not None:
        settings.set_property("gtk-application-prefer-dark-theme", True)

    store = IdeaVaultStore(path=vault_path, omr_root=omr_root)
    win = Gtk.Window(title="GEM Idea Vault  |  Nuclide Research |||")
    win.set_default_size(1060, 720)
    win.set_border_width(4)
    view = GemIdeaVaultView(store)
    win.add(view.widget)
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()
    return 0
