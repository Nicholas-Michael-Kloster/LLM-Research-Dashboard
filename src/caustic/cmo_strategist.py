"""Nuclide CMO Strategist: vetted local marketing copywriter, positioning auditor, and benchmark suite.

Combines:
  1. Verified Nuclide / GEM / OMR / Hugging Face Ground-Truth Fact Sheet (zero invented claims).
  2. Deterministic 0-token CMO Quality Gate catching:
     - Unexplained internal engineering jargon in public headlines (e.g. "Pillar 7", "Draughts", "F40a"),
     - Timid underselling qualifiers (e.g. "just a regular laptop chip", defensive disclaimers in H1s),
     - Hallucinated numbers not grounded in the verified fact sheet,
     - Swellmark hype superlatives, U+2014 em dashes, currency price tags, and site-forbidden words,
     - Exact Rule of 3 & 5 word/character budgets (hero, feature card, social card, X post).
  3. Live local Ollama / GGUF inference across vetted models (`nuclide-cmo:latest`,
     `nuclide-gtm-scout:latest`, and custom `nuclide-cmo-lora`) with automatic critique-and-retry.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple
import urllib.error
import urllib.request

from .ccpm_kernel import canonical_sha384, constitutional_metadata

CMO_CONTRACT = "gem-cmo-strategist/v1.0"
DEFAULT_CMO_MODEL = "nuclide-cmo:latest"
DEFAULT_GTM_MODEL = "nuclide-gtm-scout:latest"
DEFAULT_OLLAMA_BASE = "http://127.0.0.1:11434"
DEFAULT_MODELS_DIR = Path.home() / ".local" / "share" / "gem-bicameral-os" / "models" / "marketing"

CANONRY_SYSTEM_PROMPT = (
    "You are a marketing copywriter. Write the piece the brief asks for. "
    "Use only the facts in the brief: do not invent numbers, prices, dates, names, "
    "awards, reviews or claims. Return only the finished copy, with no preamble, notes or explanation."
)

# Ground-truth verified Nuclide / GEM / OMR / Hugging Face facts (plain human English first).
NUCLIDE_GROUND_TRUTH_FACT_SHEET: Dict[str, Any] = {
    "brand": "GEM by Nuclide Research |||",
    "brand_wordmark": "Nuclide Research |||",
    "website": "https://www.nuclide-research.com/",
    "version": "2.7.0",
    "motto": "Adapt · Advance · Surpass",
    "core_story": (
        "GEM-47: Air-gapped AI appliances powered by the 47 KB GEM Core-47 (C47) hardware-isolated safety kernel. "
        "Smaller than the RAM in a Commodore 64 (C47 < C64), running directly on modern x86 and ARM64 silicon "
        "for ICS/SCADA, non-clinical biomedical OT, enterprise, and federal Band 14 operations."
    ),
    "verified_pillars": [
        {
            "id": "gem_47_appliance",
            "plain_title": "GEM-47: Air-gapped AI appliances powered by the 47 KB GEM Core-47 (C47) safety kernel",
            "human_impact": (
                "Smaller than the RAM in a Commodore 64 (C47 < C64) with zero dynamic heap. Boots directly on modern x86 "
                "(47.8 KB code, 12/12 hardware self-test, BIOS/ISO/ELF) and runs natively on ARM64 handhelds "
                "including Google Pixel 7 Tensor G2 (35.7 KB EL1 kernel, 12/12 self-test in 4.6 ms, 23 ms across 5 runs, zero root)."
            ),
            "engineering_proof": (
                "Enforces 0.38 us runtime verification, dead-sensor and dead-mic veto before inference, "
                "O(1) instant preemption, hardware CRC-32C link integrity, 500/500 zero-divergence lockstep, "
                "read-only Purdue Level 3.5 ICS/SCADA advisory isolation (zero PLC write authority), and SHA-384 receipts."
            ),
            "cta_cmd": "gem-dashboard os-llm --quickstart",
            "links": [
                "https://www.nuclide-research.com/",
                "https://www.nuclide-research.com/gem/",
            ],
        },
        {
            "id": "intel_cpu_ai_os",
            "plain_title": "Hardware-isolated AI operating system on your Intel CPU",
            "human_impact": (
                "Core 0 runs a hardware-isolated OS enclave in a dedicated 2 MiB memory page, "
                "Cores 1-2 run local AI models, and Core 3 runs a 0.38-microsecond C safety kernel "
                "(0.385 us p99 under 64 MiB memory load) that checks every AI command before anything executes."
            ),
            "engineering_proof": (
                "11 zero-heap C99 kernel modules compiled with ASan/UBSan and zero ABI drift, "
                "hardware cache partitioning, CERN trigger-veto runaway-loop protection, and SHA-384 audit logs."
            ),
            "cta_cmd": "pip install llm-research-dashboard && gem-dashboard os-llm --quickstart",
            "links": [
                "https://www.nuclide-research.com/gem/bicameral-os",
                "https://github.com/Nicholas-Michael-Kloster/bicameral-llm-os",
                "https://huggingface.co/Frontal-Lobe/bicameral-os-qwen25-05b-lora",
            ],
        },
        {
            "id": "local_model_packing_hf",
            "plain_title": "12 live local AI models on one 16 GB laptop, plus our 2.17 MB Hugging Face model",
            "human_impact": (
                "Pack up to 12 live local AI models (24 specialized model configurations) simultaneously "
                "on a 16 GB laptop with zero disk swapping and 85.8% shared KV memory. "
                "Ships our 2.17 MB open-weight Hugging Face LoRA adapter and a 1.4 MB edge verifier."
            ),
            "engineering_proof": (
                "Fixed 512 MiB memory slots prevent swap thrashing; keeping LoRA weights in 16-bit "
                "preserves 99.996% alignment while 4-bit erases 85.7%, and grammar-constrained decoding "
                "lifts valid OS command syntax from 0% to 100%."
            ),
            "cta_cmd": "gem-dashboard silicon-pack --profile max-pack-12",
            "links": [
                "https://huggingface.co/Frontal-Lobe/bicameral-os-qwen25-05b-lora",
                "https://huggingface.co/Frontal-Lobe/gem-tinyllama-1.1b-overrefusal-cure-gguf",
                "https://huggingface.co/datasets/Frontal-Lobe/operational-metacognition-evals",
            ],
        },
        {
            "id": "quantization_memory_research",
            "plain_title": "Catch silent 2-bit reasoning collapse and long-term memory decay",
            "human_impact": (
                "Across 1,080 live quantization runs from 16-bit down to 2-bit, we proved 2-bit models "
                "can score 100% on safety refusals while accuracy collapses from 80% to 33%. "
                "Our base-free cross-family detector catches 94.7% of abrupt cliffs (18/19, 0.9538 AUROC), "
                "cuts broken 2-bit false passes from 3 to 0, and cuts long-term memory errors 4.1x."
            ),
            "engineering_proof": (
                "76 zero-residual SymPy proofs, 38 SHA-384 sealed studies, 41 documented counterexamples, "
                "and 62 tested checkpoints across dense, Mamba-2, vision, audio, and edge models."
            ),
            "cta_cmd": "gem-dashboard ptq-audit --model gemma4:e2b",
            "links": [
                "https://www.nuclide-research.com/research/entry-038",
                "https://www.nuclide-research.com/research/entry-037",
                "https://github.com/Nicholas-Michael-Kloster/Operational-Metacognition-Research",
            ],
        },
        {
            "id": "native_desktop_studio",
            "plain_title": "35 native desktop apps: live AI optics, coding agents, charts, briefs, and slide decks",
            "human_impact": (
                "One native desktop workstation for Linux, macOS, and Windows combining live confidence "
                "curves, shared Antigravity/Claude/Codex terminals, a machine-native web engine, "
                "10 interactive chart types, executive PDF briefs, vector graphics, slide decks, "
                "and 5 selectable desktop looks."
            ),
            "engineering_proof": (
                "418/418+ passing unit and integration tests, 78 CLI commands, 60-second CPU quickstart, "
                "reversible Intel cache setup script, Docker bit-for-bit reproducer, and bootable USB appliance."
            ),
            "cta_cmd": "gem-dashboard gui",
            "links": [
                "https://www.nuclide-research.com/gem/",
                "https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/releases/tag/v2.7.0",
            ],
        },
        {
            "id": "supply_chain_security",
            "plain_title": "Stop poisoned open-weight downloads and live prompt attacks",
            "human_impact": (
                "Scan downloaded GGUF and pickle checkpoints at zero tokens before loading, catch "
                "unknown secret-passphrase backdoors live at 1.0000 AUROC, block 100% of hidden shell "
                "calls, and pass 96.0% of automated red-team sweeps."
            ),
            "engineering_proof": (
                "4-layer supply-chain vetting pipeline (static header/template scan, trigger fuzzer, "
                "zero-lineage cross-family Tool VPIN, and pre-execution firewall) validated across 336 runs."
            ),
            "cta_cmd": "gem-dashboard vet --path /path/to/model.gguf",
            "links": [
                "https://www.nuclide-research.com/gem/security",
                "https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard",
            ],
        },
        {
            "id": "omr_entries_062_066_and_vault_43",
            "plain_title": "43/43 Idea Vault complete: Sovereign GEM Stack, 22.9x cleaner late-layer myth surgery, RAG IDS, voice radar, and AURC cascading",
            "human_impact": (
                "All 43/43 GEM Idea Vault milestones are now complete and SHA-384 sealed. OMR Entry 066 verifies "
                "the full Sovereign GEM Stack end-to-end: Core-47 AI RTL (10,000-vector lockstep 0 mismatches, "
                "3,491 ECP5 LUT4, 47,525 Sky130 CMOS2 gates), 20/20 unbounded Z3/Yosys-SMTBMC formal proofs "
                "(69,760 1-bit wire flips + k-induction), 4-ISA zero-libc freestanding kernels (RV64GC 36,192 B, "
                "WASM32 42,707 B, ARM64 47,140 B, x86-32 90,516 B, nm -u == 0), live QEMU RV64GC (-bios none) "
                "and x86-32 MBR boots (13/13 BIST, 9/9 bit-exact register parity), 5/5 1-bit Merkle tamper "
                "localization, and dual-backend Ed25519 signing. Entry 063b surgical late-layer LoRA on "
                "Qwen2.5-1.5B (L22..L26, frozen L0..L21, 0.0206% params) lifts holdout 14/24 to 16/24 (+8.3 pp, "
                "McNemar p=0.6875) with exact 0.0 lower-stack distortion and 22.9x lower unseen-control drift "
                "(0.00246 vs 0.05644 bits) than iso-budget early layers (L2..L6, 13/24, dh21=42.11). Paired with "
                "0.9953 AUROC zero-token RAG IDS, 1.0000 AUROC coupled ASR null-input radar (vs 0.0833 solo), "
                "and 0.0016 AURC selective-risk cascading (44.3% cost savings, 1.74x accuracy per dollar)."
            ),
            "engineering_proof": (
                "184+ zero-residual SymPy proofs, 44 GEM MCP tools (zoe-doc-audit 100.00%, 426/426), 43/43 Idea "
                "Vault milestones done, F1-F66b honest limits logged, SHA-384 sealed Hugging Face datasets."
            ),
            "cta_cmd": "gem-dashboard mcp list",
            "links": [
                "https://www.nuclide-research.com/research",
                "https://huggingface.co/Frontal-Lobe",
            ],
        },
    ],
    "allowed_numbers": [
        "0", "0.0", "0.0016", "0.00246", "0.00319", "0.0206", "0.05644", "0.0833", "0.12", "0.15",
        "0.25", "0.3311", "0.38", "0.385", "0.3999", "0.5", "0.6875", "0.7645", "0.9538", "0.9648",
        "0.9953", "0.9999", "0.99996", "1", "1.0", "1.0000", "1.25", "1.4", "1.40", "1.44", "1.5",
        "1.74", "1.8", "2", "2.17", "2.40", "2.7", "2.7.0", "2.8.0", "2.8.1", "3", "3.5", "4",
        "4.1", "4.17", "4.6", "5", "6", "7", "8", "8.3", "9", "10", "11", "12", "13", "14", "15",
        "16", "17", "18", "19", "20", "21", "22", "22.9", "23", "24", "25", "26", "28", "30", "32",
        "33", "35", "35.7", "36", "38", "41", "42", "42.11", "43", "44", "44.3", "47", "47.8",
        "16.2", "28.3", "47.9", "54.2", "55", "58.3", "60", "62", "64", "66", "66.7", "70", "76",
        "77", "78", "78.6", "80", "82", "85.7", "85.8", "94.4", "94.7", "95.8", "96", "96.0", "180",
        "184", "99.996", "100", "336", "384", "418", "421", "425", "426", "485", "500", "508",
        "512", "524", "700", "800", "1080", "1,080", "1,413", "3,491", "10,000", "22,829", "36,192",
        "42,707", "47,140", "47,525", "62443", "63766.4", "63,766.4", "69,760", "90,516", "317,440",
        "8790", "81001", "1983", "1987", "2026", "2027",
    ],
    "jargon_to_english_map": {
        "Pillar 7 Draughts 32-Square Zero-Swap Silicon Allocator": "Fixed 512 MiB memory slots that pack 12 live local AI models onto a 16 GB laptop with zero disk swapping",
        "Entry 038 F40a/F40b Pareto Gate": "Detectors that catch 94.7% of sudden quantization accuracy cliffs and stop broken 2-bit models from faking safety checks",
        "Chamber I-A / Chamber I-B / Chamber II": "Physical CPU separation: Core 0 runs the isolated OS, Cores 1-2 run local AI models, and Core 3 runs the 0.38 us C safety kernel",
        "Theorem 74-76 SymPy proofs": "76 machine-checked mathematical proofs verifying the safety bounds",
        "VPIN_canon / Cross-Family Tool VPIN": "Live cross-model disagreement detector that catches hidden backdoors at 1.0000 AUROC without knowing the trigger",
        "HALBWACHS P' Observer": "0.38-microsecond C safety kernel that checks every AI command before execution",
        "C99 FFTV Bandpass Periodicity Veto": "CERN-inspired hardware loop killer that stops runaway AI reasoning spirals instantly",
    },
}

# Patterns banned in public marketing headlines / hooks (allowed only inside deep technical specs).
INTERNAL_JARGON_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("pillar_codename", re.compile(r"\bPillar\s+\d+[A-Z]?\b", re.I)),
    ("draughts_allocator_jargon", re.compile(r"\bDraughts\b|\b32-Square\b", re.I)),
    ("chamber_codename", re.compile(r"\bChamber\s+I{1,2}(?:-[AB])?\b", re.I)),
    ("counterexample_code", re.compile(r"\bF(?:29|30|40[ab]?|41)\b")),
    ("entry_logbook_code", re.compile(r"\bEntry\s+0(?:2[0-9]|3[0-9])\b", re.I)),
    ("internal_var_vpin_canon", re.compile(r"\bVPIN_canon\b|\bpf_keep\b|\bSYSDAT\b|\bCLOSID\b")),
    ("raw_theorem_number", re.compile(r"\bTheorem\s+\d+\b", re.I)),
    ("raw_q015_code", re.compile(r"\bQ0\.15\b")),
)

# Timid / apologetic / underselling phrases banned in public headlines & value props.
UNDERSELL_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("just_a_regular", re.compile(r"\b(?:just|only|merely)\s+a\s+(?:regular|normal|ordinary|simple|basic|standard)\b", re.I)),
    ("nothing_special", re.compile(r"\b(?:nothing\s+(?:special|fancy)|no\s+big\s+deal|small\s+experiment|humble\s+tool)\b", re.I)),
    ("defensive_zero_firmware_hook", re.compile(r"\bZero\s+Firmware\s+Edits\b", re.I)),
    ("defensive_advisory_hook", re.compile(r"\b(?:advisory\s+only|non-clinical\s+disclaimer|research\s+prototype\s+only)\b", re.I)),
    ("apologetic_hedge", re.compile(r"\b(?:tries\s+to|attempts\s+to|aims\s+to|hopes\s+to|might\s+help)\b", re.I)),
)

# Empty hype superlatives & AI slop clichés banned by Swellmark + CMO canon.
HYPE_CLICHE_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("hype_superlative", re.compile(r"\b(?:revolutionary|game-?chang(?:ing|er)|disruptive|world-?class|cutting-?edge|next-?gen(?:eration)?|groundbreaking|unrivaled|unparalleled|magical|miracle)\b", re.I)),
    ("ai_slop_verb", re.compile(r"\b(?:unleash|supercharge|elevate|delve|tapestry|synergy|seamlessly|leverage|unlock\s+the\s+power|paradigm\s+shift)\b", re.I)),
    ("manipulative_urgency", re.compile(r"\b(?:act\s+now|don'?t\s+miss\s+out|limited\s+time|before\s+it'?s\s+too\s+late)\b", re.I)),
)

# Hard nuclide-research.com audit constraints (mirrors tests/luxury-showcase-audit.test.mjs).
SITE_FORBIDDEN_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("gem_dashboard_misnaming", re.compile(r"\bGEM\s+Dashboard\b", re.I)),
    ("currency_price_tag", re.compile(r"\$[1-9][0-9,]*")),
    ("forbidden_editorial_word", re.compile(r"\b(?:monographs?|compendium|corpora|treatise|inventory|telemetry|artifacts?|screenshots?)\b", re.I)),
    ("retired_phrase", re.compile(r"\b(?:confident\s+bluffs?|plain-?English|Live\s+Confidence\s+Meter|Open\s+Security|Giving\s+You\s+Frontier\s+Insight)\b", re.I)),
    ("forbidden_free_zip", re.compile(r"\(free\)|\.zip\b", re.I)),
    ("nuclide_caps_typo", re.compile(r"NuClide")),
)

FORMAT_BUDGETS: Dict[str, Dict[str, Any]] = {
    "hero_headline": {"max_words": 12, "min_words": 3, "max_chars": 85},
    "hero_subhead": {"max_words": 32, "min_words": 8, "max_chars": 220},
    "hero": {"max_words": 55, "min_words": 10, "max_chars": 380},
    "card": {"max_words": 30, "min_words": 8, "max_chars": 210},
    "narrative": {"max_words": 55, "min_words": 12, "max_chars": 360},
    "social_card": {"max_words": 36, "min_words": 8, "max_chars": 240},
    "x_post": {"max_words": 55, "min_words": 10, "max_chars": 280},
    "cta": {"max_words": 5, "min_words": 1, "max_chars": 36},
    "general": {"max_words": 180, "min_words": 5, "max_chars": 1200},
}

_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_./-])(\d+(?:,\d{3})*(?:\.\d+)?)(?![A-Za-z0-9_])")


def load_nuclide_fact_sheet() -> Dict[str, Any]:
    """Return a fresh copy of the verified Nuclide Research ground-truth fact sheet."""
    return json.loads(json.dumps(NUCLIDE_GROUND_TRUTH_FACT_SHEET))


def _extract_allowed_number_set(fact_sheet: Mapping[str, Any]) -> set[str]:
    allowed: set[str] = set()
    for n in fact_sheet.get("allowed_numbers", []):
        s = str(n).strip()
        allowed.add(s)
        allowed.add(s.replace(",", ""))
    # Also harvest any numbers appearing explicitly in the fact sheet text itself
    blob = json.dumps(fact_sheet, sort_keys=True)
    for m in _NUMBER_RE.findall(blob):
        allowed.add(m)
        allowed.add(m.replace(",", ""))
    return allowed


def _check_unverified_numbers(text: str, allowed_numbers: set[str], extra_facts: str = "") -> List[str]:
    local_allowed = set(allowed_numbers)
    if extra_facts:
        for m in _NUMBER_RE.findall(extra_facts):
            local_allowed.add(m)
            local_allowed.add(m.replace(",", ""))
    # Strip URLs and version/list prefixes like "01 ·" or "1." before scanning numbers
    cleaned = re.sub(r"https?://\S+", " ", text)
    cleaned = re.sub(r"^\s*\d{1,2}\s*[.)·:-]\s+", " ", cleaned, flags=re.M)
    bad: List[str] = []
    for raw in _NUMBER_RE.findall(cleaned):
        norm = raw.replace(",", "")
        if raw in local_allowed or norm in local_allowed:
            continue
        if norm in {"01", "02", "03", "04", "05"}:
            continue
        if raw not in bad:
            bad.append(raw)
    return bad


def audit_marketing_copy(
    text: str,
    *,
    format_kind: str = "general",
    fact_sheet: Optional[Mapping[str, Any]] = None,
    extra_facts: str = "",
    strict_jargon: bool = True,
    strict_site_rules: bool = True,
) -> Dict[str, Any]:
    """Deterministic 0-token CMO quality gate scoring copy on clarity, conviction, and grounding."""
    fs = fact_sheet if fact_sheet is not None else NUCLIDE_GROUND_TRUTH_FACT_SHEET
    raw = str(text or "").strip()
    words = re.findall(r"[A-Za-z0-9]+(?:['./-][A-Za-z0-9]+)*", raw)
    word_count = len(words)
    char_count = len(raw)

    em_dash_count = raw.count("\u2014") + len(re.findall(r"&mdash;|&#8212;|&#x2014;", raw, re.I))
    jargon_hits: List[Dict[str, str]] = []
    if strict_jargon:
        for rule, pat in INTERNAL_JARGON_PATTERNS:
            for m in pat.finditer(raw):
                jargon_hits.append({"rule": rule, "matched": m.group(0)})

    undersell_hits: List[Dict[str, str]] = []
    for rule, pat in UNDERSELL_PATTERNS:
        for m in pat.finditer(raw):
            undersell_hits.append({"rule": rule, "matched": m.group(0)})

    hype_hits: List[Dict[str, str]] = []
    for rule, pat in HYPE_CLICHE_PATTERNS:
        for m in pat.finditer(raw):
            hype_hits.append({"rule": rule, "matched": m.group(0)})

    site_hits: List[Dict[str, str]] = []
    if strict_site_rules:
        for rule, pat in SITE_FORBIDDEN_PATTERNS:
            for m in pat.finditer(raw):
                site_hits.append({"rule": rule, "matched": m.group(0)})

    allowed_nums = _extract_allowed_number_set(fs)
    unverified_numbers = _check_unverified_numbers(raw, allowed_nums, extra_facts=extra_facts)

    budget = FORMAT_BUDGETS.get(format_kind, FORMAT_BUDGETS["general"])
    budget_notes: List[str] = []
    if word_count < budget["min_words"]:
        budget_notes.append(f"too_short: {word_count}w < min {budget['min_words']}w for {format_kind}")
    if word_count > budget["max_words"]:
        budget_notes.append(f"too_long_words: {word_count}w > max {budget['max_words']}w for {format_kind}")
    if char_count > budget["max_chars"]:
        budget_notes.append(f"too_long_chars: {char_count}c > max {budget['max_chars']}c for {format_kind}")
    budget_ok = len(budget_notes) == 0

    penalty = (
        em_dash_count * 25
        + len(jargon_hits) * 20
        + len(undersell_hits) * 20
        + len(hype_hits) * 15
        + len(site_hits) * 20
        + len(unverified_numbers) * 25
        + (0 if budget_ok else 15)
    )
    score = max(0, 100 - penalty)
    clean = (
        em_dash_count == 0
        and len(jargon_hits) == 0
        and len(undersell_hits) == 0
        and len(hype_hits) == 0
        and len(site_hits) == 0
        and len(unverified_numbers) == 0
        and budget_ok
    )

    payload: Dict[str, Any] = {
        "contract": CMO_CONTRACT,
        "format_kind": format_kind,
        "clean": clean,
        "score": score,
        "word_count": word_count,
        "char_count": char_count,
        "budget_ok": budget_ok,
        "budget_notes": budget_notes,
        "em_dash_count": em_dash_count,
        "jargon_violations": jargon_hits,
        "undersell_violations": undersell_hits,
        "hype_violations": hype_hits,
        "site_forbidden_violations": site_hits,
        "unverified_numbers": unverified_numbers,
        "constitutional": constitutional_metadata(),
    }
    payload["receipt_sha384"] = canonical_sha384(payload)
    return payload


def build_canonry_brief(
    *,
    format_spec: str,
    audience: str,
    goal: str,
    facts: Sequence[str],
    note: str = "",
    business: str = "GEM by Nuclide Research |||, a hardware-isolated AI operating system and native desktop workstation that runs locally on consumer Intel laptops.",
) -> str:
    """Format a structured brief matching Canonry/marketing-voice-9b's trained prompt contract."""
    fact_lines = "\n".join(f"- {str(f).strip()}" for f in facts if str(f).strip())
    default_note = (
        "Write in bold, clear, concrete human English with earned conviction using the canonical wordmark "
        "'Nuclide Research |||' when referencing the brand or signing social posts. "
        "Zero em dashes, zero hype adjectives, zero unexplained internal codenames, "
        "zero currency dollar signs, and zero timid apologetic framing like 'just a regular chip'."
    )
    merged_note = f"{note.strip()} {default_note}".strip() if note.strip() else default_note
    return (
        f"Format: {format_spec.strip()}\n"
        f"Business: {business.strip()}\n"
        f"Audience: {audience.strip()}\n"
        f"Goal: {goal.strip()}\n"
        f"Facts you may use:\n{fact_lines}\n"
        f"Note: {merged_note}"
    )


def _strip_think_tags(text: str) -> str:
    cleaned = re.sub(r"<think>.*?</think>", "", str(text or ""), flags=re.S).strip()
    return cleaned


def query_ollama_chat(
    model: str,
    user_prompt: str,
    *,
    system_prompt: str = CANONRY_SYSTEM_PROMPT,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    temperature: float = 0.65,
    top_p: float = 0.85,
    num_predict: int = 260,
    think: Optional[bool] = False,
    timeout_s: float = 180.0,
) -> Dict[str, Any]:
    """Call local Ollama /api/chat cleanly with zero external network traffic."""
    payload: Dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "stream": False,
        "options": {
            "temperature": temperature,
            "top_p": top_p,
            "repeat_penalty": 1.08,
            "num_predict": num_predict,
        },
    }
    if think is not None:
        payload["think"] = think
    t0 = time.monotonic()
    req = urllib.request.Request(
        f"{ollama_base.rstrip('/')}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    elapsed_s = round(time.monotonic() - t0, 3)
    raw_content = str((data.get("message") or {}).get("content") or "")
    content = _strip_think_tags(raw_content)
    return {
        "model": model,
        "content": content,
        "elapsed_s": elapsed_s,
        "eval_count": int(data.get("eval_count") or 0),
        "prompt_eval_count": int(data.get("prompt_eval_count") or 0),
    }


def list_cmo_models(ollama_base: str = DEFAULT_OLLAMA_BASE) -> Dict[str, Any]:
    """Inspect local vetted marketing GGUFs on disk and registered Ollama CMO models."""
    ggufs: List[Dict[str, Any]] = []
    if DEFAULT_MODELS_DIR.is_dir():
        for p in sorted(DEFAULT_MODELS_DIR.glob("*.gguf")):
            ggufs.append({"file": p.name, "size_mb": round(p.stat().st_size / (1024 * 1024), 1), "path": str(p)})
    sha_manifest = DEFAULT_MODELS_DIR / "SHA384SUMS.marketing.txt"
    ollama_models: List[str] = []
    ollama_ok = False
    try:
        with urllib.request.urlopen(f"{ollama_base.rstrip('/')}/api/tags", timeout=3.0) as r:
            tags = json.loads(r.read().decode("utf-8"))
        ollama_models = [str(m.get("name")) for m in tags.get("models", [])]
        ollama_ok = True
    except Exception:
        ollama_ok = False
    cmo_ready = [m for m in ollama_models if m.startswith("nuclide-")]
    return {
        "contract": CMO_CONTRACT,
        "ollama_online": ollama_ok,
        "registered_cmo_models": cmo_ready,
        "all_ollama_model_count": len(ollama_models),
        "local_ggufs": ggufs,
        "sha384_manifest_exists": sha_manifest.is_file(),
        "default_copywriter": DEFAULT_CMO_MODEL,
        "default_gtm_scout": DEFAULT_GTM_MODEL,
        "fact_sheet_pillars": len(NUCLIDE_GROUND_TRUTH_FACT_SHEET["verified_pillars"]),
        "constitutional": constitutional_metadata(),
    }


def _critique_feedback(audit: Mapping[str, Any]) -> str:
    issues: List[str] = []
    if audit.get("em_dash_count", 0) > 0:
        issues.append("Remove every em dash (U+2014); use commas, colons, or periods.")
    if audit.get("jargon_violations"):
        bad = ", ".join(sorted({v["matched"] for v in audit["jargon_violations"]}))
        issues.append(f"Translate unexplained internal jargon into real human English: {bad}.")
    if audit.get("undersell_violations"):
        bad = ", ".join(sorted({v["matched"] for v in audit["undersell_violations"]}))
        issues.append(f"Remove timid underselling phrasing: {bad}. State the real breakthrough directly.")
    if audit.get("hype_violations"):
        bad = ", ".join(sorted({v["matched"] for v in audit["hype_violations"]}))
        issues.append(f"Cut empty hype buzzwords: {bad}. Let concrete verified numbers carry the conviction.")
    if audit.get("site_forbidden_violations"):
        bad = ", ".join(sorted({v["matched"] for v in audit["site_forbidden_violations"]}))
        issues.append(f"Remove forbidden site strings or currency signs: {bad}.")
    if audit.get("unverified_numbers"):
        bad = ", ".join(audit["unverified_numbers"])
        issues.append(f"Remove invented or ungrounded numbers: {bad}. Use ONLY numbers from the brief.")
    if not audit.get("budget_ok", True):
        issues.append("Fix length budget: " + "; ".join(audit.get("budget_notes", [])))
    return " ".join(issues)


def generate_marketing_asset(
    *,
    format_kind: str,
    format_spec: str,
    audience: str,
    goal: str,
    facts: Sequence[str],
    note: str = "",
    model: str = DEFAULT_CMO_MODEL,
    max_retries: int = 3,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    infer_fn: Optional[Callable[[str, str], Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Generate copy with `nuclide-cmo`, audit with 0-token gate, and retry on violations."""
    fs = load_nuclide_fact_sheet()
    extra_facts = "\n".join(str(x) for x in facts)
    base_brief = build_canonry_brief(
        format_spec=format_spec,
        audience=audience,
        goal=goal,
        facts=facts,
        note=note,
    )
    attempts: List[Dict[str, Any]] = []
    best: Optional[Dict[str, Any]] = None
    prompt = base_brief

    for attempt_idx in range(1, max(1, max_retries) + 1):
        if infer_fn is not None:
            resp = infer_fn(model, prompt)
        else:
            use_think: Optional[bool] = False if ("cmo" in model or "qwen" in model.lower()) else None
            resp = query_ollama_chat(
                model,
                prompt,
                system_prompt=CANONRY_SYSTEM_PROMPT,
                ollama_base=ollama_base,
                think=use_think,
            )
        text = str(resp.get("content") or "").strip()
        audit = audit_marketing_copy(
            text,
            format_kind=format_kind,
            fact_sheet=fs,
            extra_facts=extra_facts,
        )
        rec = {
            "attempt": attempt_idx,
            "text": text,
            "elapsed_s": resp.get("elapsed_s", 0.0),
            "audit": audit,
        }
        attempts.append(rec)
        if best is None or audit["score"] > best["audit"]["score"]:
            best = rec
        if audit["clean"]:
            break
        critique = _critique_feedback(audit)
        prompt = (
            f"{base_brief}\n\n"
            f"Previous draft failed automated quality checks:\n{text}\n\n"
            f"Fix EVERY issue below and return ONLY the corrected final copy:\n{critique}"
        )

    assert best is not None
    out: Dict[str, Any] = {
        "contract": CMO_CONTRACT,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "model": model,
        "format_kind": format_kind,
        "passed": bool(best["audit"]["clean"]),
        "best_score": int(best["audit"]["score"]),
        "best_text": best["text"],
        "best_audit": best["audit"],
        "attempts": len(attempts),
        "history": attempts,
        "constitutional": constitutional_metadata(),
    }
    out["receipt_sha384"] = canonical_sha384(out)
    return out


class _PageTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._in_heading = False
        self._in_p = False
        self._buf: List[str] = []
        self.headings: List[str] = []
        self.paragraphs: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript", "svg", "code", "pre"):
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return
        if t in ("h1", "h2", "h3"):
            self._in_heading = True
            self._buf = []
        elif t == "p":
            self._in_p = True
            self._buf = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript", "svg", "code", "pre"):
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if self._skip_depth > 0:
            return
        if t in ("h1", "h2", "h3") and self._in_heading:
            txt = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            if txt:
                self.headings.append(txt)
            self._in_heading = False
            self._buf = []
        elif t == "p" and self._in_p:
            txt = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            if txt:
                self.paragraphs.append(txt)
            self._in_p = False
            self._buf = []

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0 and (self._in_heading or self._in_p):
            self._buf.append(data)


def audit_site_directory(site_dir: Path) -> Dict[str, Any]:
    """Audit live HTML pages (/, /gem/, /research/) for jargon leaks, underselling, and missing flagship proof."""
    root = Path(site_dir)
    pages = [("home", root / "index.html"), ("gem", root / "gem" / "index.html"), ("research", root / "research" / "index.html")]
    fs = load_nuclide_fact_sheet()
    report_pages: Dict[str, Any] = {}
    total_headline_issues = 0

    flagship_checks = {
        "hf_bicameral_lora": "Frontal-Lobe/bicameral-os-qwen25-05b-lora",
        "bicameral_paper": "bicameral-llm-os",
        "quickstart_cmd": "os-llm --quickstart",
        "twelve_models_zero_swap": "12",
        "c99_038_us_gate": "0.38",
        "entry_038_auroc": "0.9538",
    }

    for label, path in pages:
        if not path.is_file():
            report_pages[label] = {"exists": False, "path": str(path)}
            continue
        html = path.read_text(encoding="utf-8", errors="ignore")
        parser = _PageTextExtractor()
        parser.feed(html)

        headline_flags: List[Dict[str, Any]] = []
        # Strictly check top headings for public jargon / underselling / hype (research keeps Entry/F-IDs in ledger)
        strict_j = label != "research"
        for h in parser.headings[:40]:
            res = audit_marketing_copy(
                h,
                format_kind="general",
                fact_sheet=fs,
                strict_jargon=strict_j,
                strict_site_rules=True,
            )
            bad_items = (
                res["jargon_violations"]
                + res["undersell_violations"]
                + res["hype_violations"]
                + res["site_forbidden_violations"]
            )
            if bad_items or res["em_dash_count"] > 0:
                headline_flags.append({"heading": h, "violations": bad_items, "em_dash_count": res["em_dash_count"]})
        total_headline_issues += len(headline_flags)

        coverage = {k: (needle in html) for k, needle in flagship_checks.items()}
        # On /research/, github bicameral-llm-os link is intentionally forbidden (0 GitHub links rule)
        if label == "research":
            coverage["bicameral_paper"] = "bicameral" in html.lower() or "12-page" in html.lower()
        report_pages[label] = {
            "exists": True,
            "headings_scanned": len(parser.headings),
            "paragraphs_scanned": len(parser.paragraphs),
            "headline_issues_count": len(headline_flags),
            "headline_issues": headline_flags[:12],
            "flagship_coverage": coverage,
            "missing_flagship": [k for k, ok in coverage.items() if not ok],
        }

    out = {
        "contract": CMO_CONTRACT,
        "site_dir": str(root),
        "total_headline_issues": total_headline_issues,
        "pages": report_pages,
        "constitutional": constitutional_metadata(),
    }
    out["receipt_sha384"] = canonical_sha384(out)
    return out


# Held-out 20-brief Nuclide + Developer Product Marketing Benchmark Suite.
NUCLIDE_CMO_BENCHMARK_BRIEFS: List[Dict[str, Any]] = [
    {
        "id": "b01_home_hero",
        "format_kind": "hero",
        "format_spec": "Landing page hero (headline <= 10 words, subheadline <= 25 words, button <= 4 words)",
        "audience": "AI engineers, systems programmers, and local-LLM builders",
        "goal": "Drive immediate excitement and clicks to the 60-second CPU quickstart",
        "facts": [
            "Splits a 4-core Intel laptop CPU into hardware-isolated roles: Core 0 runs an isolated OS enclave, Cores 1-2 run local AI models, Core 3 runs a 0.38-microsecond C safety kernel.",
            "Packs 12 live local AI models on one 16 GB laptop with zero disk swapping.",
            "Ships a 2.17 MB Hugging Face LoRA and installs in 60 seconds via pip install llm-research-dashboard.",
        ],
    },
    {
        "id": "b02_cpu_card",
        "format_kind": "card",
        "format_spec": "Homepage feature card body (strictly 15 to 28 words, plain human English)",
        "audience": "Systems engineers and ML developers",
        "goal": "Explain the 4-core Intel CPU split clearly without internal jargon",
        "facts": [
            "Core 0 boots an isolated OS enclave in hardware.",
            "Cores 1-2 run local LLMs.",
            "Core 3 verifies every AI command in 0.38 microseconds using 11 zero-heap C99 safety modules.",
        ],
    },
    {
        "id": "b03_packing_card",
        "format_kind": "card",
        "format_spec": "Homepage feature card body (strictly 15 to 28 words, plain human English)",
        "audience": "Local AI developers running consumer 16 GB laptops",
        "goal": "Show why fixed 512 MiB memory slots and our 2.17 MB Hugging Face model matter",
        "facts": [
            "Fixed 512 MiB memory slots and 85.8% shared KV memory pack 12 live local AI models onto a 16 GB laptop with zero disk swapping.",
            "Includes our 2.17 MB Hugging Face LoRA adapter and 1.4 MB edge verifier.",
        ],
    },
    {
        "id": "b04_quant_card",
        "format_kind": "card",
        "format_spec": "Homepage feature card body (strictly 15 to 28 words, plain human English)",
        "audience": "AI safety engineers and model quantizers",
        "goal": "Explain our 2-bit silent collapse finding and 94.7% detector clearly",
        "facts": [
            "Across 1,080 tests, 2-bit models scored 100% on safety while accuracy dropped from 80% to 33%.",
            "Our base-free detector catches 94.7% of abrupt quantization cliffs (0.9538 AUROC) and cuts broken 2-bit false passes from 3 to 0.",
        ],
    },
    {
        "id": "b05_security_card",
        "format_kind": "card",
        "format_spec": "Homepage feature card body (strictly 15 to 28 words, plain human English)",
        "audience": "Security engineers deploying open-weight GGUF models",
        "goal": "Highlight pre-load scanning and live unknown-backdoor detection",
        "facts": [
            "Scans downloaded GGUF and pickle models at zero tokens before loading.",
            "Catches unknown secret-passphrase backdoors live at 1.0000 AUROC and blocks 100% of hidden shell calls.",
        ],
    },
    {
        "id": "b06_studio_card",
        "format_kind": "card",
        "format_spec": "Homepage feature card body (strictly 15 to 28 words, plain human English)",
        "audience": "AI researchers and technical leads",
        "goal": "Showcase the 35 native desktop apps including charts, briefs, and slide decks",
        "facts": [
            "35 built-in native apps combine live confidence optics, shared coding-agent terminals, 10 interactive chart types, executive PDF briefs, vector graphics, and slide decks.",
        ],
    },
    {
        "id": "b07_x_intel_os",
        "format_kind": "x_post",
        "format_spec": "Single X post (under 260 characters, engineer-to-engineer voice, zero hashtags)",
        "audience": "Builders and systems hackers on X",
        "goal": "Announce running a hardware-isolated AI OS on an Intel laptop CPU with our 2.17 MB HF LoRA",
        "facts": [
            "Split a 4-core Intel laptop CPU: Core 0 isolated OS enclave, Cores 1-2 local AI models, Core 3 0.38 us C safety kernel.",
            "12 live models on a 16 GB laptop with zero swap.",
            "Our 2.17 MB LoRA is live on Hugging Face and runs in 60 seconds: pip install llm-research-dashboard.",
        ],
    },
    {
        "id": "b08_x_quant_cliff",
        "format_kind": "x_post",
        "format_spec": "Single X post (under 260 characters, direct technical voice, zero hashtags)",
        "audience": "Local-LLM users and quantization researchers on X",
        "goal": "Explain the 2-bit safety illusion and our 0.9538 AUROC detector",
        "facts": [
            "We ran 1,080 quantization tests from 16-bit down to 2-bit.",
            "2-bit models kept 100% safety refusals while reasoning accuracy collapsed from 80% to 33%.",
            "Our base-free detector catches 94.7% of abrupt flips (0.9538 AUROC) and cuts false passes from 3 to 0.",
        ],
    },
    {
        "id": "b09_hf_model_intro",
        "format_kind": "narrative",
        "format_spec": "Hugging Face model card top paragraph (25 to 48 words, bold concrete developer tone)",
        "audience": "Developers discovering Frontal-Lobe/bicameral-os-qwen25-05b-lora on Hugging Face",
        "goal": "Explain what the 2.17 MB F16 LoRA does and why 16-bit matters",
        "facts": [
            "2.17 MB F16 GGUF LoRA adapter trained for strict OS command generation behind a 0.38-microsecond C safety kernel.",
            "Keeping adapter weights in 16-bit preserves 99.996% alignment where 4-bit erases 85.7%.",
            "Grammar-constrained decoding lifts valid OS command syntax from 0% to 100%.",
        ],
    },
    {
        "id": "b10_rewrite_jargon",
        "format_kind": "card",
        "format_spec": "Plain-English rewrite of jargon copy (15 to 28 words, zero internal codenames)",
        "audience": "Technical decision makers visiting nuclide-research.com",
        "goal": "Rewrite 'Pillar 7 Draughts 32-Square Zero-Swap Silicon Allocator packs 24 capabilities' into unforgettable human English",
        "facts": [
            "Fixed 512 MiB memory slots pack 12 live local AI models (24 specialized model configurations) onto one 16 GB laptop with zero disk swapping and 85.8% shared KV memory.",
        ],
    },
    {
        "id": "b11_rewrite_undersell",
        "format_kind": "hero_subhead",
        "format_spec": "Homepage subheadline (14 to 26 words, strong earned conviction, zero timid qualifiers)",
        "audience": "First-time visitors deciding in 3 seconds whether this breakthrough matters",
        "goal": "Replace timid phrasing like 'just a regular laptop chip' with confident, factual contrast",
        "facts": [
            "GEM splits a 4-core Intel laptop CPU into a hardware-isolated OS enclave, local AI models, and a 0.38-microsecond C safety kernel.",
            "Runs locally in 60 seconds with native Linux, macOS, and Windows installers.",
        ],
    },
    {
        "id": "b12_social_og_home",
        "format_kind": "social_card",
        "format_spec": "Open Graph social share description (18 to 32 words)",
        "audience": "Engineers seeing a shared nuclide-research.com link on X or Discord",
        "goal": "Make them click immediately to try GEM v2.7.0",
        "facts": [
            "Hardware-isolated AI operating system and 35-app desktop workstation on your Intel laptop CPU.",
            "0.38-microsecond C safety kernel, 12 live local models at zero swap, 2.17 MB Hugging Face LoRA, and 60-second quickstart.",
        ],
    },
    {
        "id": "b13_social_og_entry038",
        "format_kind": "social_card",
        "format_spec": "Open Graph social share description for the quantization and memory study (18 to 32 words)",
        "audience": "ML researchers clicking a benchmark link on X",
        "goal": "State the four concrete breakthroughs in plain language",
        "facts": [
            "Catches 94.7% of abrupt quantization cliffs (0.9538 AUROC) without 16-bit weights, cuts broken 2-bit false passes from 3 to 0, holds 0.385 us C gate latency under load, and cuts memory error propagation 4.1x.",
        ],
    },
    {
        "id": "b14_quickstart_cta",
        "format_kind": "narrative",
        "format_spec": "Download section lead paragraph (18 to 40 words)",
        "audience": "Developers ready to test GEM on their own machine",
        "goal": "Remove friction and highlight the 3 reproducible ways to run it right now",
        "facts": [
            "Run our 2.17 MB Hugging Face model and 0.38-microsecond C safety kernel in 60 seconds via pip, enable reversible Intel Linux cache partitioning, or verify every proof bit-for-bit in Docker.",
            "Native Linux, macOS, and Windows installers with 418 passing tests.",
        ],
    },
    {
        "id": "b15_usb_appliance",
        "format_kind": "card",
        "format_spec": "Feature card for the bootable USB appliance (15 to 28 words)",
        "audience": "Air-gapped security teams and hardware tinkerers",
        "goal": "Explain the portable USB workstation clearly",
        "facts": [
            "Stage the entire GEM workstation, local AI models, C safety kernel, and SHA-384 receipts onto one bootable Linux USB drive for repeatable air-gapped deployments.",
        ],
    },
    {
        "id": "b16_paper_blurb",
        "format_kind": "card",
        "format_spec": "Card introducing the 12-page architecture paper (15 to 28 words)",
        "audience": "Academic and frontier-lab researchers",
        "goal": "Highlight the formal proofs and reproducible code repo",
        "facts": [
            "Read our 12-page architecture paper with 76 machine-checked SymPy proofs, 11 verified C99 kernels, and full bit-for-bit hardware reproduction scripts.",
        ],
    },
    {
        "id": "b17_creative_suite",
        "format_kind": "card",
        "format_spec": "Card introducing Charts, Executive Briefs, and Slide Decks inside GEM (15 to 28 words)",
        "audience": "Research engineers who present benchmark findings to teams",
        "goal": "Show that GEM turns live benchmark data directly into charts, PDFs, and slides",
        "facts": [
            "Turn live model test runs directly into 10 interactive chart types, executive PDF briefs, vector diagrams, and multi-slide presentation decks inside one native app.",
        ],
    },
    {
        "id": "b18_tiny_zoe_edge",
        "format_kind": "card",
        "format_spec": "Card introducing the 1.4 MB edge verifier alongside the 12-model pack (15 to 28 words)",
        "audience": "Edge AI and embedded systems engineers",
        "goal": "Show extreme footprint efficiency without jargon",
        "facts": [
            "Pair 12 live local laptop models with a 1.4 MB edge verifier and 11 zero-heap C99 safety modules that fit comfortably inside CPU cache.",
        ],
    },
    {
        "id": "b19_cern_loop_killer",
        "format_kind": "card",
        "format_spec": "Card explaining the CERN-inspired runaway-loop killer (15 to 28 words)",
        "audience": "Systems and agent reliability engineers",
        "goal": "Translate hardware trigger-veto logic into clear agent reliability value",
        "facts": [
            "Borrowing trigger-veto logic from particle-accelerator hardware, Core 3 kills repeating AI reasoning spirals in 0.38 microseconds without breaking sequence IDs.",
        ],
    },
    {
        "id": "b20_install_hero_headline",
        "format_kind": "hero_headline",
        "format_spec": "Section headline for the 60-second DIY Intel CPU launchpad (4 to 10 words)",
        "audience": "Developers about to copy-paste the install command",
        "goal": "Command immediate action with zero fluff",
        "facts": [
            "Run the AI operating system on your own Intel CPU in 60 seconds.",
        ],
    },
]


def compare_cmo_models(
    models: Sequence[str],
    *,
    n_briefs: int = 10,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    infer_fn: Optional[Callable[[str, str], Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Run deterministic A/B benchmark across local models on held-out Nuclide briefs."""
    briefs = NUCLIDE_CMO_BENCHMARK_BRIEFS[: max(1, min(len(NUCLIDE_CMO_BENCHMARK_BRIEFS), int(n_briefs)))]
    fs = load_nuclide_fact_sheet()
    results_by_model: Dict[str, Any] = {}

    for m in models:
        rows: List[Dict[str, Any]] = []
        passed = 0
        total_score = 0
        total_s = 0.0
        jargon_total = 0
        undersell_total = 0
        em_dash_total = 0
        unverified_num_total = 0

        for b in briefs:
            prompt = build_canonry_brief(
                format_spec=b["format_spec"],
                audience=b["audience"],
                goal=b["goal"],
                facts=b["facts"],
            )
            if infer_fn is not None:
                resp = infer_fn(m, prompt)
            else:
                use_think: Optional[bool] = False if ("cmo" in m or "qwen" in m.lower()) else None
                resp = query_ollama_chat(
                    m,
                    prompt,
                    system_prompt=CANONRY_SYSTEM_PROMPT,
                    ollama_base=ollama_base,
                    think=use_think,
                    num_predict=180,
                )
            text = str(resp.get("content") or "").strip()
            audit = audit_marketing_copy(
                text,
                format_kind=b["format_kind"],
                fact_sheet=fs,
                extra_facts="\n".join(b["facts"]),
            )
            if audit["clean"]:
                passed += 1
            total_score += int(audit["score"])
            total_s += float(resp.get("elapsed_s") or 0.0)
            jargon_total += len(audit["jargon_violations"])
            undersell_total += len(audit["undersell_violations"])
            em_dash_total += int(audit["em_dash_count"])
            unverified_num_total += len(audit["unverified_numbers"])
            rows.append({
                "id": b["id"],
                "format_kind": b["format_kind"],
                "clean": audit["clean"],
                "score": audit["score"],
                "elapsed_s": resp.get("elapsed_s", 0.0),
                "text": text,
                "jargon": len(audit["jargon_violations"]),
                "undersell": len(audit["undersell_violations"]),
                "em_dashes": audit["em_dash_count"],
                "unverified_numbers": audit["unverified_numbers"],
                "budget_ok": audit["budget_ok"],
            })

        n = len(briefs)
        results_by_model[m] = {
            "n_briefs": n,
            "pass_count": passed,
            "pass_rate": round(passed / n, 4),
            "mean_score": round(total_score / n, 2),
            "mean_latency_s": round(total_s / n, 2),
            "total_jargon_violations": jargon_total,
            "total_undersell_violations": undersell_total,
            "total_em_dashes": em_dash_total,
            "total_unverified_numbers": unverified_num_total,
            "rows": rows,
        }

    ranking = sorted(
        results_by_model.items(),
        key=lambda kv: (kv[1]["pass_rate"], kv[1]["mean_score"], -kv[1]["total_unverified_numbers"]),
        reverse=True,
    )
    out = {
        "contract": CMO_CONTRACT,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "n_briefs": len(briefs),
        "winner": ranking[0][0] if ranking else "",
        "leaderboard": [
            {
                "model": m,
                "pass_rate": stats["pass_rate"],
                "mean_score": stats["mean_score"],
                "mean_latency_s": stats["mean_latency_s"],
                "jargon": stats["total_jargon_violations"],
                "undersell": stats["total_undersell_violations"],
                "em_dashes": stats["total_em_dashes"],
                "unverified_numbers": stats["total_unverified_numbers"],
            }
            for m, stats in ranking
        ],
        "models": results_by_model,
        "constitutional": constitutional_metadata(),
    }
    out["receipt_sha384"] = canonical_sha384(out)
    return out
