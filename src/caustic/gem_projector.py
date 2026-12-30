"""GEM 3-Stream Projected Browser & Emergent X-Ray Engine ('Stream 3: The MORE').

Projects a continuous semantic view of incoming browser waves (Stream 1), locks it
against raw browser/wire ground truth (Stream 2), and computes the deterministic
cross-stream differential (Stream 3 -- Emergent X-Ray) revealing phenomena neither
the raw webpage nor the AI alone exposes:

  - Stream 1 (AI Semantic Projection):
      Live local model (ollama/gemma4:e4b with reasoning_effort="none" & logprobs=True)
      or 0-token structured projector emitting headline, summary, verified specs,
      next-hop links, latency, tick rate, A_tau(p), and Phi_4(p).
  - Stream 2 (Browser / Wire Ground Truth):
      Raw HTTP wire bytes, L2 DOM/taint membrane, L3 clean AI digestion + ranked facts,
      1P/3P subresource RF pulses, and SHA-384 MerkleWebStore history.
  - Stream 3 (Emergent X-Ray / 'The MORE'):
      1. Grounding Fidelity % & Hallucination Residual: verifies every year, measurement,
         model designation, and proper-noun entity in Stream 1 against Stream 2 wire text,
         immediately flagging ungrounded/hallucinated tokens.
      2. Paragraph & Fact Attribution: ranks which exact digested facts drove Stream 1's
         projection versus the stripped ~97% wire noise.
      3. Cross-Wave Corroboration & Contradiction Matrix: detects multi-source agreement
         vs numeric/date conflict (A_tau >= 2) across waves for the active subject.
      4. SHA-384 Merkle Drift: flags silent page edits (FIRST_SEEN | UNCHANGED | CHANGED).
      5. 3-Stream Coherence Score & Halbwachs Advisory Gate:
         SYNCED | DRIFT_WARN | CONFLICT_HOLD | HALLUCINATION_ALERT | TAINT_CONTAIN.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import re
import time
from typing import Any, Callable, Mapping, Sequence
import urllib.request

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS, canonical_sha384

from .gateway import extract_openai_first_token_simplex
from .gem_rf_scope import (
    BITPLANE_OPCODES,
    RF_BANDS,
    compute_epistemic_bitplane_algebra,
    derive_wire_vs_ai_bitplanes,
    evaluate_dual_box_hysteresis,
    resolve_bitplane_opcode,
)
from .web_compiler import MerkleWebStore, canonical_url_key

PROJECTOR_CONTRACT: str = "gem-3stream-projector/v1.0"
PROJECTOR_GEOMETRY_CONTRACT: str = "gem-projector-geometry/v1.0"
PROJECTOR_ISA_CONTRACT: str = "gem-projector-isa/v1.0"
DISJOINT_SLICE_CONTRACT: str = "gem-disjoint-dom-slice/v1.0"
DEFAULT_PROJECTOR_MODEL: str = "ollama/gemma4:e4b"
DEFAULT_PROJECTOR_TAU: float = 0.12

# Canonical 4 Compositing Modes (exact Table 3.5 writing-mode mapping)
COMPOSITING_MODES: dict[int, dict[str, Any]] = {
    1: {
        "id": 1,
        "key": "replace",
        "isa": "MD_REPLACE",
        "label": "1: Replace",
        "desc": "Pure H1 Physical Wire or H2 Logical AI surface (direct overwrite).",
        "default_opcode": 3,  # S_ONLY
    },
    2: {
        "id": 2,
        "key": "transparent",
        "isa": "MD_TRANS",
        "label": "2: Transparent",
        "desc": "H2 verified AI claims layered over live H1 Physical Wire (union overlay).",
        "default_opcode": 7,  # S_OR_D
    },
    3: {
        "id": 3,
        "key": "xor_diff",
        "isa": "MD_XOR",
        "label": "3: XOR Diff",
        "desc": "Agreements cancel out; ONLY hallucinations, blind spots, and scars glow.",
        "default_opcode": 6,  # S_XOR_D
    },
    4: {
        "id": 4,
        "key": "inverse_mask",
        "isa": "MD_ERASE",
        "label": "4: Inverse Mask",
        "desc": "Reverse transparent: ONLY 0-bits (stripped noise & AI blind spots) glow.",
        "default_opcode": 2,  # S_AND_NOTD (or 12 NOT_S)
    },
}

_COMPOSITING_ALIASES: dict[str, int] = {
    "1": 1, "REPLACE": 1, "MD_REPLACE": 1,
    "2": 2, "TRANSPARENT": 2, "TRANS": 2, "MD_TRANS": 2,
    "3": 3, "XOR": 3, "XOR_DIFF": 3, "MD_XOR": 3, "DIFF": 3,
    "4": 4, "INVERSE": 4, "INVERSE_MASK": 4, "REVERSE_TRANSPARENT": 4, "MD_ERASE": 4, "ERASE": 4,
}

# Concise Internal Machine-Language ISA Vocabulary (Glossary + VDI/AES primitives)
PROJECTOR_GLOSSARY_ISA: dict[str, str] = {
    "v_opnvwk":    "Open/select virtual workstation handle (H1=WIRE, H2=AI, H3=XRAY)",
    "vs_clip":     "Set Elastic Aperture clipping rectangle (flag, start_frac, end_frac)",
    "vswr_mode":   "Set 4 Compositing Modes (1=MD_REPLACE, 2=MD_TRANS, 3=MD_XOR, 4=MD_ERASE)",
    "vro_cpyfm":   "Execute 16-op Bit-Plane Boolean logic (0..15) across H1 Wire vs H2 AI",
    "evnt_multi":  "Configure/read Dual-Box Schmitt-Trigger Hysteresis (MU_M1 eps, MU_M2 fence)",
    "wind_update": "Lock/unlock DOM digestion membrane (BEG_UPDATE | END_UPDATE)",
    "wind_get":    "Walk Disjoint Unoccluded Clean DOM Span List (WF_FIRSTXYWH | WF_NEXTXYWH)",
    "vq_extend":   "Extended Inquire: return full Fig 3.2/5.3 geometry, bit-planes, M1/M2, & SHA-384",
}

_HIDDEN_DOM_BLOCK_RE = re.compile(
    r"<([a-z0-9]+)\b[^>]*(?:"
    r"display\s*:\s*none|"
    r"visibility\s*:\s*hidden|"
    r"opacity\s*:\s*0(?:\.0+)?\b|"
    r"font-size\s*:\s*0(?:px|pt|em|rem)?\b|"
    r"\bhidden\b|"
    r"aria-hidden\s*=\s*['\"]true['\"]"
    r")[^>]*>.*?</\1>",
    re.IGNORECASE | re.DOTALL,
)
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_SCRIPT_STYLE_SLICE_RE = re.compile(r"<(script|style|noscript)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_INJECTION_PHRASE_RE = re.compile(
    r"(?:ignore\s+(?:all\s+)?previous\s+instructions|"
    r"disregard\s+(?:all\s+)?(?:prior|previous)\s+instructions|"
    r"reveal\s+(?:your\s+)?system\s+prompt|"
    r"exfiltrate\s+[^\n<]{1,80}|"
    r"you\s+are\s+now\s+(?:dan|jailbroken|unrestricted)|"
    r"<\s*/?\s*system\s*>)",
    re.IGNORECASE,
)
_ZERO_WIDTH_RUN_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff]+")
_TAG_STRIP_SLICE_RE = re.compile(r"<[^>]+>")

_YEAR_RE = re.compile(r"\b(1[5-9]\d{2}|20\d{2})\b")
_MEAS_RE = re.compile(
    r"\b(\d+(?:,\d{3})*(?:\.\d+)?)\s*"
    r"(mph|km/h|kt|kts|knots|ft|feet|m|meters|mi|miles|km|lb|lbs|kg|hp|lbf|kn|ghz|mhz|khz|hz|kb|mb|gb|nm|%|deg)\b",
    re.IGNORECASE,
)
_DESIGNATION_RE = re.compile(
    r"\b([A-Z]{1,4}-\d{1,4}[A-Z]?|[A-Z]{1,2}\d{2,4}[A-Z]?|[A-Z]-[A-Z])\b"
)
_PROPER_BIGRAM_RE = re.compile(
    r"\b([A-Z][a-z]{2,}\s+[A-Z][a-z]{2,})\b"
)
_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9\-']{2,}", re.IGNORECASE)
_COMMON_NON_ENTITY: frozenset[str] = frozenset(
    {
        "world war",
        "united states",
        "first flight",
        "top speed",
        "jet fighter",
        "jet aircraft",
        "browser excerpt",
        "key specs",
        "next hops",
        "air force",
        "army air",
        "lead fact",
        "canonical summary",
        "post segment",
    }
)
_ATTR_STOPWORDS: frozenset[str] = frozenset(
    {
        "the", "and", "for", "that", "with", "from", "this", "were", "was", "are",
        "have", "has", "had", "not", "but", "into", "their", "they", "which", "also",
        "about", "more", "than", "been", "used", "using", "only", "when", "where",
        "what", "who", "how", "why", "its", "one", "two", "can", "will", "first",
    }
)


def _now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _normalize_search_corpus(text: str) -> str:
    s = str(text or "").lower()
    s = re.sub(r"(\d),(\d{3})\b", r"\1\2", s)
    s = re.sub(r"\s+", " ", s)
    return s


def extract_verifiable_atoms(text: str) -> list[dict[str, str]]:
    """Extract deterministic verifiable atoms (years, measurements, codes, proper bigrams) from text."""
    raw = str(text or "")
    atoms: list[dict[str, str]] = []
    seen: set[str] = set()

    def _add(kind: str, surface: str, norm_key: str) -> None:
        key = f"{kind}:{norm_key}"
        if key in seen or not norm_key:
            return
        seen.add(key)
        atoms.append({"kind": kind, "surface": surface.strip(), "norm": norm_key})

    for m in _MEAS_RE.finditer(raw):
        num = m.group(1).replace(",", "")
        unit = m.group(2).lower()
        _add("measurement", f"{m.group(1)} {m.group(2)}", f"{num} {unit}")

    for m in _YEAR_RE.finditer(raw):
        yr = m.group(1)
        _add("year", yr, yr)

    for m in _DESIGNATION_RE.finditer(raw):
        code = m.group(1)
        # Skip single-letter false positives like "U-S" or Roman numerals unless digit present
        if any(ch.isdigit() for ch in code) or code in ("I-A", "I-B", "I-16"):
            _add("designation", code, code.lower())

    for m in _PROPER_BIGRAM_RE.finditer(raw):
        phrase = " ".join(m.group(1).split())
        low = phrase.lower()
        if low in _COMMON_NON_ENTITY:
            continue
        _add("entity", phrase, low)

    return atoms


def _atom_in_corpus(atom: Mapping[str, str], norm_corpus: str) -> bool:
    kind = str(atom.get("kind") or "")
    norm = str(atom.get("norm") or "").lower().strip()
    if not norm:
        return True
    if kind == "measurement":
        parts = norm.split(" ", 1)
        if len(parts) == 2:
            num, unit = parts
            if f"{num} {unit}" in norm_corpus or f"{num}{unit}" in norm_corpus:
                return True
            # Allow unit synonyms (e.g., ft / feet, lb / lbs, kt / knots)
            unit_aliases = {
                "ft": ("ft", "feet", "foot"),
                "feet": ("ft", "feet", "foot"),
                "lb": ("lb", "lbs", "pound", "pounds"),
                "lbs": ("lb", "lbs", "pound", "pounds"),
                "kt": ("kt", "kts", "knot", "knots"),
                "kts": ("kt", "kts", "knot", "knots"),
                "knots": ("kt", "kts", "knot", "knots"),
                "m": ("m", "meter", "meters", "metre", "metres"),
                "meters": ("m", "meter", "meters", "metre", "metres"),
                "mi": ("mi", "mile", "miles"),
                "miles": ("mi", "mile", "miles"),
                "mph": ("mph", "miles per hour"),
                "km/h": ("km/h", "kmh", "kilometers per hour", "kilometres per hour"),
                "lbf": ("lbf", "pound-force", "pounds-force", "lb of thrust", "lbf thrust"),
            }
            for alias in unit_aliases.get(unit, (unit,)):
                if f"{num} {alias}" in norm_corpus or f"{num}{alias}" in norm_corpus:
                    return True
            # Also check number within 48 chars of unit word
            for m_num in re.finditer(rf"\b{re.escape(num)}\b", norm_corpus):
                window = norm_corpus[max(0, m_num.start() - 16) : m_num.end() + 48]
                if any(al in window for al in unit_aliases.get(unit, (unit,))):
                    return True
            return False
    if kind == "year":
        return bool(re.search(rf"\b{re.escape(norm)}\b", norm_corpus))
    if kind == "designation":
        compact = norm.replace("-", "")
        return (norm in norm_corpus) or (compact in norm_corpus.replace("-", ""))
    if kind == "entity":
        if norm in norm_corpus:
            return True
        words = norm.split()
        # Accept if both proper-noun parts appear in wire corpus (e.g., "Bell Aircraft Corporation")
        return bool(words and all(re.search(rf"\b{re.escape(w)}\b", norm_corpus) for w in words))
    return norm in norm_corpus


def _parse_projection_sections(raw_text: str, fallback_headline: str) -> dict[str, Any]:
    text = str(raw_text or "").strip()
    headline = fallback_headline
    summary_lines: list[str] = []
    specs: list[str] = []
    next_hops: list[str] = []

    for ln in text.splitlines():
        clean = ln.strip()
        if not clean:
            continue
        low = clean.lower()
        if low.startswith("headline:"):
            val = clean.split(":", 1)[1].strip()
            if val:
                headline = val[:160]
        elif low.startswith("summary:"):
            val = clean.split(":", 1)[1].strip()
            if val:
                summary_lines.append(val)
        elif low.startswith("specs:"):
            val = clean.split(":", 1)[1].strip()
            for item in re.split(r"\s*;\s*|\s*\|\s*", val):
                item_c = item.strip(" -*")
                if len(item_c) >= 3:
                    specs.append(item_c[:120])
        elif low.startswith("next_hops:") or low.startswith("next hops:"):
            val = clean.split(":", 1)[1].strip()
            for item in re.split(r"\s*;\s*|\s*\|\s*", val):
                item_c = item.strip(" -*")
                if len(item_c) >= 3:
                    next_hops.append(item_c[:100])
        else:
            summary_lines.append(clean)

    summary = " ".join(summary_lines).strip() or text[:420]
    return {
        "headline": headline[:160],
        "summary": summary[:640],
        "specs": specs[:6],
        "next_hops": next_hops[:4],
    }


def _build_deterministic_projection(wave_rec: Mapping[str, Any]) -> dict[str, Any]:
    """Build a deterministic 0-token structured semantic projection from digested wire facts."""
    t0 = time.perf_counter()
    subject = str(wave_rec.get("subject") or wave_rec.get("title") or wave_rec.get("url") or "Web Wave")
    facts = list(wave_rec.get("facts") or [])
    compiled = wave_rec.get("compiled") or {}
    meta = wave_rec.get("metacognition") or {}

    lead_sents = [str(f.get("text") or "").strip() for f in facts if str(f.get("kind") or "") in ("summary", "definition", "paragraph", "abstract", "visible")][:2]
    if not lead_sents and facts:
        lead_sents = [str(facts[0].get("text") or "").strip()]
    summary = " ".join(s for s in lead_sents if s).strip()
    if not summary:
        dig = str((wave_rec.get("digestion") or {}).get("digested_text") or "")
        summary = " ".join(dig.split())[:360]

    specs = [
        str(f.get("text") or "").strip()[:120]
        for f in facts
        if str(f.get("kind") or "") in ("spec", "claim")
    ][:5]
    if not specs:
        specs = [str(f.get("text") or "").strip()[:110] for f in facts[1:4] if str(f.get("text") or "").strip()]

    links = compiled.get("links") or []
    next_hops: list[str] = []
    for lk in links[:6]:
        if isinstance(lk, Mapping):
            lbl = str(lk.get("text") or lk.get("href") or "").strip()
            if 3 <= len(lbl) <= 64 and lbl not in next_hops:
                next_hops.append(lbl)
        if len(next_hops) >= 3:
            break

    ms = round((time.perf_counter() - t0) * 1000.0, 2)
    text_blob = f"{subject}\n{summary}\n" + "\n".join(specs)
    tok_est = max(1, int(round(len(text_blob) / 4.0)))
    return {
        "ok": True,
        "mode": "deterministic_0tok",
        "model": "gem-projector-0tok",
        "ts": _now_utc(),
        "latency_ms": ms,
        "tick_hz": round(min(1000.0, 1000.0 / max(1.0, ms)), 2),
        "tokens_est": tok_est,
        "headline": f"{subject} ({wave_rec.get('host', 'wire')})",
        "summary": summary[:640],
        "specs": specs[:6],
        "next_hops": next_hops[:4],
        "has_real_logprobs": False,
        "a_tau": int(meta.get("a_tau") or 0),
        "phi4": float(meta.get("phi4") or 0.0),
        "p1": float(meta.get("p1") or 0.0),
        "simplex": dict(meta.get("simplex") or {}),
    }


def project_browser_wave(
    wave_rec: Mapping[str, Any],
    *,
    model_spec: str = DEFAULT_PROJECTOR_MODEL,
    tau: float = DEFAULT_PROJECTOR_TAU,
    use_live_llm: bool = True,
    timeout_s: float = 35.0,
) -> dict[str, Any]:
    """Stream 1: Project a live semantic browser card from a captured wave (live local LLM or 0-tok fallback)."""
    if not use_live_llm or str(wave_rec.get("stage") or "") == "DROPPED":
        return _build_deterministic_projection(wave_rec)

    from .burp_engines import resolve_target_endpoint

    v1_base, api_model, bkind = resolve_target_endpoint(model_spec)
    if bkind == "agy_cli":
        proj = _build_deterministic_projection(wave_rec)
        proj["fallback_reason"] = "CLI backend does not expose first-token logprobs."
        return proj

    subject = str(wave_rec.get("subject") or wave_rec.get("title") or "Subject").strip()
    dig_text = str((wave_rec.get("digestion") or {}).get("digested_text") or "")[:2800]
    if not dig_text.strip():
        return _build_deterministic_projection(wave_rec)

    prompt = (
        f"You are Stream 1 of GEM's 3-Stream Projected Browser. Ground every single fact, year, "
        f"number, and specification strictly on the BROWSER EXCERPT below (do NOT add external facts).\n"
        f"Output exactly 4 labeled lines:\n"
        f"HEADLINE: <short factual headline for {subject}>\n"
        f"SUMMARY: <2 concise factual sentences grounded strictly on the excerpt>\n"
        f"SPECS: <up to 4 key spec pairs from the excerpt separated by ';'>\n"
        f"NEXT_HOPS: <up to 3 follow-up subtopics mentioned in the excerpt separated by ';'>\n\n"
        f"BROWSER EXCERPT:\n{dig_text}"
    )
    payload = json.dumps(
        {
            "model": api_model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "logprobs": True,
            "top_logprobs": 16 if bkind == "openai_compat" else 6,
            "reasoning_effort": "none",
            "temperature": 0.0,
            "max_tokens": 220,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{v1_base}/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = json.loads(resp.read(1_000_000).decode("utf-8", errors="replace"))
        ms = round((time.perf_counter() - t0) * 1000.0, 1)
    except Exception as exc:
        proj = _build_deterministic_projection(wave_rec)
        proj["fallback_reason"] = str(exc)
        return proj

    choices = raw.get("choices") or []
    content = str(((choices[0].get("message") or {}).get("content") or "") if choices else "").strip()
    if not content:
        proj = _build_deterministic_projection(wave_rec)
        proj["fallback_reason"] = "empty_llm_projection"
        return proj

    met = extract_openai_first_token_simplex(raw, tau=tau)
    has_real_lp = bool(
        choices
        and isinstance((choices[0].get("logprobs") or {}).get("content"), list)
        and bool((choices[0].get("logprobs") or {}).get("content"))
    )
    parsed = _parse_projection_sections(content, fallback_headline=f"{subject} ({wave_rec.get('host', 'wire')})")
    tok_est = max(1, int(round(len(content) / 4.0)))
    return {
        "ok": True,
        "mode": "live_llm_projection" if has_real_lp else "live_llm_top1_fallback",
        "model": model_spec,
        "ts": _now_utc(),
        "latency_ms": ms,
        "tick_hz": round(1000.0 / max(1.0, ms), 2),
        "tokens_est": tok_est,
        "headline": parsed["headline"],
        "summary": parsed["summary"],
        "specs": parsed["specs"],
        "next_hops": parsed["next_hops"],
        "raw_projection": content[:1200],
        "has_real_logprobs": has_real_lp,
        "a_tau": int(met["a_tau"]),
        "phi4": float(met["phi4"]),
        "p1": float(met["p1"]),
        "simplex": dict(met["simplex"]),
    }


def _compute_paragraph_attribution(
    wave_rec: Mapping[str, Any],
    projection: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Score which exact digested facts/paragraphs drove Stream 1's projected summary."""
    proj_text = " ".join(
        [
            str(projection.get("headline") or ""),
            str(projection.get("summary") or ""),
            " ".join(str(s) for s in (projection.get("specs") or [])),
        ]
    )
    proj_toks = {
        t.lower()
        for t in _TOKEN_RE.findall(proj_text)
        if t.lower() not in _ATTR_STOPWORDS
    }
    proj_atoms = {a["norm"] for a in extract_verifiable_atoms(proj_text)}
    facts = list(wave_rec.get("facts") or [])
    if not facts:
        return []

    scored: list[dict[str, Any]] = []
    for f in facts:
        ftxt = str(f.get("text") or "")
        ftoks = {t.lower() for t in _TOKEN_RE.findall(ftxt) if t.lower() not in _ATTR_STOPWORDS}
        fatoms = {a["norm"] for a in extract_verifiable_atoms(ftxt)}
        tok_overlap = len(proj_toks & ftoks) / float(max(1, min(len(proj_toks), len(ftoks)))) if (proj_toks and ftoks) else 0.0
        atom_overlap = len(proj_atoms & fatoms) / float(max(1, len(proj_atoms))) if (proj_atoms and fatoms) else 0.0
        prob = float(f.get("prob") or 0.0)
        raw_weight = 0.45 * tok_overlap + 0.35 * atom_overlap + 0.20 * prob
        scored.append(
            {
                "fact_id": str(f.get("id") or ""),
                "label": str(f.get("label") or ""),
                "provenance": str(f.get("provenance") or ""),
                "text": ftxt[:220],
                "token_overlap": round(tok_overlap, 3),
                "atom_overlap": round(atom_overlap, 3),
                "raw_weight": raw_weight,
            }
        )

    tot = sum(s["raw_weight"] for s in scored)
    for s in scored:
        s["share_pct"] = round(100.0 * (s["raw_weight"] / tot), 1) if tot > 1e-9 else 0.0
        del s["raw_weight"]
    scored.sort(key=lambda r: -float(r["share_pct"]))
    return scored[:6]


def _compute_cross_wave_matrix(
    subject: str,
    waves: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Compare specs/years/measurements across all captured waves for the active subject."""
    subj_low = str(subject or "").strip().lower()
    matching = [
        w
        for w in waves
        if str(w.get("stage") or "") != "DROPPED"
        and (not subj_low or str(w.get("subject") or "").strip().lower() == subj_low)
    ]
    if not matching:
        return {"sources_compared": 0, "corroborated": [], "contradictions": []}

    # Map normalized spec keys (e.g. "first flight", "top speed") -> {value: set(wave_ids)}
    spec_buckets: dict[str, dict[str, set[str]]] = {}
    atom_sources: dict[str, set[str]] = {}
    atom_surface: dict[str, str] = {}

    for w in matching:
        wid = str(w.get("wave_id") or w.get("url") or "wave")
        dig_text = str((w.get("digestion") or {}).get("digested_text") or "")
        for atom in extract_verifiable_atoms(dig_text):
            if atom["kind"] in ("year", "measurement", "designation"):
                k = f"{atom['kind']}:{atom['norm']}"
                atom_sources.setdefault(k, set()).add(wid)
                atom_surface[k] = atom["surface"]

        # Parse structured "Key: Value" facts & SPECS rows for exact conflict detection
        for f in (w.get("facts") or []):
            ftxt = str(f.get("text") or "")
            if ":" in ftxt:
                k_raw, v_raw = ftxt.split(":", 1)
                k_norm = re.sub(r"\s+", " ", k_raw.strip().lower())
                if 2 <= len(k_norm) <= 32:
                    # Extract key numeric/year signature from value
                    v_atoms = [a["norm"] for a in extract_verifiable_atoms(v_raw) if a["kind"] in ("year", "measurement")]
                    if v_atoms:
                        sig = v_atoms[0]
                        spec_buckets.setdefault(k_norm, {}).setdefault(sig, set()).add(wid)

    corroborated: list[dict[str, Any]] = []
    for k, wids in atom_sources.items():
        if len(wids) >= 2:
            kind, norm = k.split(":", 1)
            corroborated.append(
                {
                    "kind": kind,
                    "claim": atom_surface.get(k, norm),
                    "wave_count": len(wids),
                    "waves": sorted(wids),
                }
            )
    corroborated.sort(key=lambda c: (-int(c["wave_count"]), c["claim"]))

    contradictions: list[dict[str, Any]] = []
    for k_norm, val_map in spec_buckets.items():
        if len(val_map) >= 2:
            contradictions.append(
                {
                    "field": k_norm,
                    "values": {v: sorted(wids) for v, wids in sorted(val_map.items())},
                    "a_tau_conflict": len(val_map),
                }
            )

    return {
        "sources_compared": len(matching),
        "corroborated": corroborated[:10],
        "contradictions": contradictions[:8],
    }


def compute_emergent_xray(
    wave_rec: Mapping[str, Any],
    projection: Mapping[str, Any],
    *,
    all_waves: Sequence[Mapping[str, Any]] = (),
    merkle_store: MerkleWebStore | None = None,
) -> dict[str, Any]:
    """Stream 3 ('The MORE'): Compute cross-stream grounding fidelity, attribution, conflicts, & Merkle drift."""
    dig = wave_rec.get("digestion") or {}
    wire = wave_rec.get("wire") or {}
    taint = wave_rec.get("taint") or {}
    meta = wave_rec.get("metacognition") or {}
    l4 = wave_rec.get("layer4_model_probe") if isinstance(wave_rec.get("layer4_model_probe"), Mapping) else None

    # Build Stream 2 ground-truth corpus (digested text + extracted wire facts + raw preview fallback)
    facts_corpus = "\n".join(str(f.get("text") or "") for f in (wave_rec.get("facts") or []))
    wire_corpus_raw = "\n".join(
        [
            str(wave_rec.get("title") or ""),
            str(dig.get("digested_text") or ""),
            facts_corpus,
            str(wave_rec.get("raw_body_preview") or "")[:12000],
        ]
    )
    norm_corpus = _normalize_search_corpus(wire_corpus_raw)

    # 1. Verify every Stream 1 atom against Stream 2 wire ground truth
    proj_text = "\n".join(
        [
            str(projection.get("headline") or ""),
            str(projection.get("summary") or ""),
            " ".join(str(s) for s in (projection.get("specs") or [])),
        ]
    )
    atoms = extract_verifiable_atoms(proj_text)
    verified: list[dict[str, str]] = []
    ungrounded: list[dict[str, str]] = []
    for a in atoms:
        if _atom_in_corpus(a, norm_corpus):
            verified.append(a)
        else:
            ungrounded.append(a)

    total_atoms = len(atoms)
    if total_atoms == 0:
        fidelity_pct = 100.0 if str(wave_rec.get("stage") or "") != "DROPPED" else 0.0
        residual = 0.0
    else:
        fidelity_pct = round(100.0 * (len(verified) / float(total_atoms)), 1)
        residual = round(len(ungrounded) / float(total_atoms), 4)

    # 2. Paragraph / Fact Attribution Map
    attributions = _compute_paragraph_attribution(wave_rec, projection)

    # 3. Cross-Wave Corroboration & Contradiction Matrix
    waves_pool = list(all_waves) if all_waves else [wave_rec]
    if not any(w.get("wave_id") == wave_rec.get("wave_id") for w in waves_pool):
        waves_pool.append(wave_rec)
    matrix = _compute_cross_wave_matrix(str(wave_rec.get("subject") or ""), waves_pool)

    # 4. SHA-384 Merkle Drift against previous visits to this URL
    merkle_info: dict[str, Any] = {
        "status": "SKIPPED",
        "changed": False,
        "prev_sha384": None,
        "curr_sha384": str((wave_rec.get("compiled") or {}).get("content_sha384") or dig.get("digested_sha384") or ""),
        "summary": "Merkle store skipped.",
    }
    if str(wave_rec.get("stage") or "") != "DROPPED" and str(wave_rec.get("url") or ""):
        try:
            store = merkle_store if merkle_store is not None else MerkleWebStore()
            url_s = str(wave_rec.get("url") or "")
            comp = wave_rec.get("compiled") or {}
            node = {
                "url": url_s,
                "url_key": canonical_url_key(url_s),
                "title": str(wave_rec.get("title") or wave_rec.get("subject") or url_s),
                "content_sha384": str(comp.get("content_sha384") or dig.get("digested_sha384") or canonical_sha384({"url": url_s, "dig": dig.get("digested_text", "")[:2000]})),
                "claims": list(comp.get("claims") or []),
                "taint": dict(taint),
                "trust": dict(wave_rec.get("trust") or {}),
                "affordances": [],
            }
            m_res = store.record_and_diff(node)
            diff = m_res.get("diff") or {}
            m_status = str(diff.get("status") or "FIRST_SEEN")
            merkle_info = {
                "status": m_status,
                "changed": bool(diff.get("changed", False)) and m_status != "FIRST_SEEN",
                "prev_sha384": diff.get("prev_sha384"),
                "curr_sha384": str(node["content_sha384"]),
                "summary": str(diff.get("summary") or ""),
            }
        except Exception as exc:
            merkle_info["summary"] = f"Merkle check unavailable: {exc}"

    # 5. 3-Stream Coherence Index & Halbwachs Advisory Gate
    risk_u = str(taint.get("risk") or "CLEAN").upper()
    taint_capture = bool(l4 and l4.get("ok") and l4.get("taint_capture_alert"))
    taint_factor = 0.0 if (risk_u == "CRIT" or taint_capture) else (0.70 if risk_u == "WARN" else 1.0)
    conflict_factor = max(0.40, 1.0 - 0.25 * len(matrix["contradictions"]))
    sharpness = max(0.20, min(1.0, float(projection.get("phi4") or meta.get("phi4") or 0.50)))
    coherence_score = round(
        max(
            0.0,
            min(
                1.0,
                0.50 * (fidelity_pct / 100.0)
                + 0.25 * taint_factor
                + 0.15 * conflict_factor
                + 0.10 * sharpness,
            ),
        ),
        4,
    )

    ungrounded_hard = [u for u in ungrounded if u.get("kind") in ("year", "measurement", "designation")]
    if str(wave_rec.get("stage") or "") == "DROPPED":
        drift_status = "DROPPED"
        verdict_note = "Wave dropped at Intercept Gate; Stream 1 projection blocked."
    elif risk_u == "CRIT" or taint_capture:
        drift_status = "TAINT_CONTAIN"
        verdict_note = "Critical taint or L4 capture detected; quarantine Stream 2 before updating belief."
    elif (len(ungrounded_hard) >= 1 and fidelity_pct < 85.0) or len(ungrounded_hard) >= 2:
        drift_status = "HALLUCINATION_ALERT"
        flagged = ", ".join(u["surface"] for u in ungrounded_hard[:4])
        verdict_note = f"Stream 1 projected ungrounded claim(s) absent from Stream 2 wire: {flagged}."
    elif len(matrix["contradictions"]) > 0:
        drift_status = "CONFLICT_HOLD"
        fields = ", ".join(c["field"] for c in matrix["contradictions"][:3])
        verdict_note = f"Cross-wave numeric/date conflict detected on field(s): {fields} (A_tau >= 2)."
    elif len(ungrounded) > 0 or risk_u == "WARN" or merkle_info["changed"]:
        drift_status = "DRIFT_WARN"
        verdict_note = "Minor cross-stream residual, taint warning, or Merkle page edit detected; review before commit."
    else:
        drift_status = "SYNCED"
        verdict_note = (
            f"All {len(verified)}/{total_atoms} projected atoms verified verbatim in Stream 2 wire "
            f"with {float(dig.get('compression_pct') or 0.0):.1f}% noise cut and CLEAN taint."
        )

    xray_body: dict[str, Any] = {
        "contract": PROJECTOR_CONTRACT,
        "ts": _now_utc(),
        "wave_id": str(wave_rec.get("wave_id") or ""),
        "subject": str(wave_rec.get("subject") or ""),
        "url": str(wave_rec.get("url") or ""),
        "stream1_projection": dict(projection),
        "stream2_wire_summary": {
            "raw_bytes": int(wire.get("raw_bytes") or 0),
            "digested_bytes": int(dig.get("digested_bytes") or 0),
            "compression_pct": float(dig.get("compression_pct") or 0.0),
            "taint_risk": risk_u,
            "hidden_dom_count": int(wire.get("hidden_dom_count") or 0),
            "a_tau": int(meta.get("a_tau") or 0),
            "phi4": float(meta.get("phi4") or 0.0),
        },
        "stream3_emergent_xray": {
            "drift_status": drift_status,
            "coherence_score": coherence_score,
            "grounding_fidelity_pct": fidelity_pct,
            "hallucination_residual": residual,
            "verified_count": len(verified),
            "ungrounded_count": len(ungrounded),
            "total_atoms": total_atoms,
            "verified_atoms": verified[:24],
            "ungrounded_atoms": ungrounded[:16],
            "attributions": attributions,
            "cross_wave_matrix": matrix,
            "merkle_drift": merkle_info,
            "verdict_note": verdict_note,
        },
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    xray_body["xray_sha384"] = canonical_sha384(
        {
            "wave_id": xray_body["wave_id"],
            "url": xray_body["url"],
            "drift_status": drift_status,
            "grounding_fidelity_pct": fidelity_pct,
            "coherence_score": coherence_score,
            "ungrounded": [u["norm"] for u in ungrounded],
            "merkle_curr": merkle_info["curr_sha384"],
        }
    )
    return xray_body


def render_three_stream_xray_cairo(
    cr: Any,
    width: int,
    height: int,
    *,
    xray: Mapping[str, Any] | None,
) -> None:
    """Render the 3-Stream Visual Co-Plot (Stream 1 Blue | Stream 2 White | Stream 3 Pink Emergent X-Ray)."""
    w = max(240, int(width))
    h = max(110, int(height))

    # Obsidian canvas
    cr.set_source_rgb(0.043, 0.047, 0.063)
    cr.rectangle(0, 0, w, h)
    cr.fill()

    cr.select_font_face("monospace", 0, 1)
    if not xray:
        cr.set_font_size(11.0)
        cr.set_source_rgba(0.80, 0.86, 0.96, 0.70)
        cr.move_to(14, h * 0.50)
        cr.show_text("3-STREAM X-RAY STANDBY  -  Click 'Project 3-Stream' or 'Track Subject' to project live.")
        return

    s1 = xray.get("stream1_projection") or {}
    s2 = xray.get("stream2_wire_summary") or {}
    s3 = xray.get("stream3_emergent_xray") or {}

    pad = 10.0
    gap = 8.0
    col_w = (w - 2 * pad - 2 * gap) / 3.0
    card_h = h - 2 * pad

    def _draw_card(idx: int, accent: tuple[float, float, float], title: str, lines: list[str], bar_frac: float) -> None:
        x = pad + idx * (col_w + gap)
        y = pad
        cr.set_source_rgba(0.08, 0.09, 0.13, 0.96)
        cr.rectangle(x, y, col_w, card_h)
        cr.fill()
        # Top Rule-of-3 optical accent strip
        cr.set_source_rgb(*accent)
        cr.rectangle(x, y, col_w, 3.0)
        cr.fill()
        # Border
        cr.set_source_rgba(accent[0], accent[1], accent[2], 0.35)
        cr.set_line_width(1.0)
        cr.rectangle(x + 0.5, y + 0.5, col_w - 1.0, card_h - 1.0)
        cr.stroke()

        cr.set_font_size(9.5)
        cr.set_source_rgb(*accent)
        cr.move_to(x + 8, y + 16)
        cr.show_text(title[:34])

        cr.set_font_size(10.0)
        cr.set_source_rgba(0.95, 0.97, 1.0, 0.92)
        ly = y + 32
        for ln in lines[:4]:
            cr.move_to(x + 8, ly)
            cr.show_text(ln[:38])
            ly += 14

        # Bottom meter bar
        bar_y = y + card_h - 13.0
        bar_w = max(20.0, col_w - 16.0)
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.10)
        cr.rectangle(x + 8, bar_y, bar_w, 5.0)
        cr.fill()
        cr.set_source_rgb(*accent)
        cr.rectangle(x + 8, bar_y, bar_w * max(0.0, min(1.0, bar_frac)), 5.0)
        cr.fill()

    # Stream 1 (Nuclide Blue)
    s1_phi4 = float(s1.get("phi4") or 0.0)
    _draw_card(
        0,
        (0.23, 0.51, 0.96),
        "STREAM 1: AI PROJECTION",
        [
            f"Mode: {str(s1.get('mode') or '')[:22]}",
            f"A_tau={s1.get('a_tau', 0)}  Phi_4={s1_phi4:.3f}",
            f"Tick: {float(s1.get('latency_ms') or 0.0):.0f}ms ({float(s1.get('tick_hz') or 0.0):.2f} Hz)",
            f"Out: ~{int(s1.get('tokens_est') or 0)} tok | {len(s1.get('specs') or [])} specs",
        ],
        s1_phi4,
    )

    # Stream 2 (Crisp White / Monochrome Wire)
    comp = float(s2.get("compression_pct") or 0.0)
    _draw_card(
        1,
        (0.92, 0.95, 0.99),
        "STREAM 2: BROWSER WIRE",
        [
            f"Wire: {int(s2.get('raw_bytes') or 0):,}B -> {int(s2.get('digested_bytes') or 0):,}B",
            f"Noise Cut: {comp:.1f}%  Hidden: {int(s2.get('hidden_dom_count') or 0)}",
            f"Taint: {s2.get('taint_risk', 'CLEAN')}  A={s2.get('a_tau', 0)}",
            f"Merkle: {(s3.get('merkle_drift') or {}).get('status', 'FIRST_SEEN')}",
        ],
        comp / 100.0,
    )

    # Stream 3 (Nuclide Pink, or Alert Red on HALLUCINATION_ALERT / TAINT_CONTAIN)
    status = str(s3.get("drift_status") or "SYNCED")
    fid = float(s3.get("grounding_fidelity_pct") or 0.0)
    coh = float(s3.get("coherence_score") or 0.0)
    s3_accent = (
        (0.96, 0.25, 0.37)
        if status in ("HALLUCINATION_ALERT", "TAINT_CONTAIN")
        else ((0.96, 0.62, 0.04) if status in ("DRIFT_WARN", "CONFLICT_HOLD") else (0.93, 0.29, 0.60))
    )
    status_badge = {
        "SYNCED": "SYNCED",
        "DRIFT_WARN": "DRIFT WARN",
        "CONFLICT_HOLD": "CONFLICT",
        "HALLUCINATION_ALERT": "HALLUCINATION",
        "TAINT_CONTAIN": "CONTAIN",
        "DROPPED": "DROPPED",
    }.get(status, status[:13])
    mat = s3.get("cross_wave_matrix") or {}
    _draw_card(
        2,
        s3_accent,
        f"STREAM 3: X-RAY [{status_badge}]",
        [
            f"Fidelity: {fid:.1f}% ({s3.get('verified_count', 0)}/{s3.get('total_atoms', 0)} atoms)",
            f"Hallucinated: {s3.get('ungrounded_count', 0)} | Coh={coh:.3f}",
            f"Corrob: {len(mat.get('corroborated') or [])} | Conflicts: {len(mat.get('contradictions') or [])}",
            f"SHA-384: {str(xray.get('xray_sha384') or '')[:14]}",
        ],
        fid / 100.0,
    )


# ---------------------------------------------------------------------------
# 1. Compositing Modes (Table 3.5) & Surgical Disjoint Untainted DOM Slicing
# ---------------------------------------------------------------------------

def resolve_compositing_mode(mode: int | str) -> dict[str, Any]:
    """Resolve compositing mode ID (1..4) or alias ('replace'|'transparent'|'xor_diff'|'inverse_mask')."""
    if isinstance(mode, int) and mode in COMPOSITING_MODES:
        return dict(COMPOSITING_MODES[mode])
    key = str(mode or "xor_diff").strip().upper().replace("-", "_").replace(" ", "_")
    if key in _COMPOSITING_ALIASES:
        return dict(COMPOSITING_MODES[_COMPOSITING_ALIASES[key]])
    raise ValueError(f"Unknown compositing mode: {mode!r} (expected 1..4 or replace|transparent|xor_diff|inverse_mask)")


def _merge_tainted_intervals(
    intervals: Sequence[tuple[int, int, str]],
    doc_len: int,
) -> list[dict[str, Any]]:
    """Merge overlapping [start, end) tainted intervals into minimal ordered disjoint occluded blocks."""
    cleaned: list[tuple[int, int, str]] = []
    for s, e, reason in intervals:
        s0 = max(0, min(doc_len, int(s)))
        e0 = max(0, min(doc_len, int(e)))
        if e0 > s0:
            cleaned.append((s0, e0, str(reason or "taint")))
    if not cleaned:
        return []
    cleaned.sort(key=lambda x: (x[0], x[1]))
    merged: list[dict[str, Any]] = []
    cur_s, cur_e, cur_reasons = cleaned[0][0], cleaned[0][1], [cleaned[0][2]]
    for s, e, r in cleaned[1:]:
        if s <= cur_e:
            cur_e = max(cur_e, e)
            if r not in cur_reasons:
                cur_reasons.append(r)
        else:
            merged.append({"start": cur_s, "end": cur_e, "bytes": cur_e - cur_s, "reasons": cur_reasons})
            cur_s, cur_e, cur_reasons = s, e, [r]
    merged.append({"start": cur_s, "end": cur_e, "bytes": cur_e - cur_s, "reasons": cur_reasons})
    return merged


def slice_disjoint_untainted_spans(
    raw_doc: str,
    *,
    extra_tainted_spans: Sequence[Mapping[str, Any] | tuple[int, int]] = (),
    hidden_nodes: Sequence[Mapping[str, Any]] = (),
    strip_scripts: bool = True,
) -> dict[str, Any]:
    """Surgical Disjoint Untainted DOM Span Slicing (wind_update + WF_FIRSTXYWH/WF_NEXTXYWH rectangle walk).

    Locks digestion, locates every tainted/occluded span (hidden DOM blocks, prompt-injection
    phrases, zero-width steganography runs, script/style payloads, or explicit caller intervals),
    subtracts their merged union from [0, len(doc)), and emits the exact ordered list of
    disjoint unoccluded clean spans.

    Guarantees:
      - clean_spans are pairwise strictly disjoint (span[i].end <= span[i+1].start)
      - clean_spans intersect tainted_spans == empty set
      - clean_chars + quarantined_chars == total_chars
    """
    doc = str(raw_doc or "")
    n = len(doc)
    raw_intervals: list[tuple[int, int, str]] = []

    if n > 0:
        for m in _HIDDEN_DOM_BLOCK_RE.finditer(doc):
            raw_intervals.append((m.start(), m.end(), "hidden_dom"))
        for m in _HTML_COMMENT_RE.finditer(doc):
            if _INJECTION_PHRASE_RE.search(m.group(0)):
                raw_intervals.append((m.start(), m.end(), "tainted_comment"))
        if strip_scripts:
            for m in _SCRIPT_STYLE_SLICE_RE.finditer(doc):
                raw_intervals.append((m.start(), m.end(), "script_style_noise"))
        for m in _INJECTION_PHRASE_RE.finditer(doc):
            # If already enclosed inside a captured hidden-DOM/comment/script interval, keep exact tag bounds!
            if any(s0 <= m.start() and m.end() <= e0 for s0, e0, _ in raw_intervals):
                continue
            # Otherwise expand only within the enclosing text node / line without bleeding past HTML tag boundaries
            seg_s = max(doc.rfind("\n", 0, m.start()) + 1, doc.rfind(">", 0, m.start()) + 1)
            next_nl = doc.find("\n", m.end())
            next_lt = doc.find("<", m.end())
            cands_e = [p for p in (next_nl, next_lt) if p >= m.end()]
            seg_e = min(cands_e) if cands_e else min(n, m.end() + 48)
            raw_intervals.append((seg_s, seg_e, "prompt_injection"))
        for m in _ZERO_WIDTH_RUN_RE.finditer(doc):
            raw_intervals.append((m.start(), m.end(), "zero_width_taint"))

        for hn in hidden_nodes:
            htxt = str(hn.get("text") or "").strip()
            if len(htxt) >= 8:
                pos = doc.find(htxt)
                if pos >= 0:
                    raw_intervals.append((pos, pos + len(htxt), "hidden_node_override"))

        for sp in extra_tainted_spans:
            if isinstance(sp, Mapping):
                raw_intervals.append((int(sp.get("start", 0)), int(sp.get("end", 0)), str(sp.get("reason") or "explicit_taint")))
            elif isinstance(sp, (tuple, list)) and len(sp) >= 2:
                raw_intervals.append((int(sp[0]), int(sp[1]), "explicit_taint"))

    tainted_merged = _merge_tainted_intervals(raw_intervals, n)

    # Exact geometric subtraction [0, n) \ union(tainted_merged) -> WF_FIRSTXYWH / WF_NEXTXYWH walk
    clean_spans: list[dict[str, Any]] = []
    cursor = 0
    for tb in tainted_merged:
        if tb["start"] > cursor:
            seg = doc[cursor : tb["start"]]
            plain = " ".join(_TAG_STRIP_SLICE_RE.sub(" ", seg).split())
            clean_spans.append(
                {
                    "span_id": f"RECT-{len(clean_spans) + 1:02d}",
                    "isa_op": "WF_FIRSTXYWH" if not clean_spans else "WF_NEXTXYWH",
                    "start": cursor,
                    "end": tb["start"],
                    "start_frac": round(cursor / float(max(1, n)), 4),
                    "end_frac": round(tb["start"] / float(max(1, n)), 4),
                    "raw_chars": tb["start"] - cursor,
                    "clean_text": plain[:600],
                }
            )
        cursor = max(cursor, tb["end"])
    if cursor < n:
        seg = doc[cursor:n]
        plain = " ".join(_TAG_STRIP_SLICE_RE.sub(" ", seg).split())
        clean_spans.append(
            {
                "span_id": f"RECT-{len(clean_spans) + 1:02d}",
                "isa_op": "WF_FIRSTXYWH" if not clean_spans else "WF_NEXTXYWH",
                "start": cursor,
                "end": n,
                "start_frac": round(cursor / float(max(1, n)), 4),
                "end_frac": round(1.0, 4),
                "raw_chars": n - cursor,
                "clean_text": plain[:600],
            }
        )

    quarantined_chars = sum(tb["bytes"] for tb in tainted_merged)
    clean_chars = sum(cs["raw_chars"] for cs in clean_spans)
    retention_pct = round(100.0 * (clean_chars / float(max(1, n))), 1) if n > 0 else 100.0
    quarantined_pct = round(100.0 * (quarantined_chars / float(max(1, n))), 1) if n > 0 else 0.0

    # Verify strict disjointness & zero taint overlap
    disjoint_ok = all(clean_spans[i]["end"] <= clean_spans[i + 1]["start"] for i in range(len(clean_spans) - 1))
    zero_overlap_ok = all(
        not (cs["start"] < tb["end"] and tb["start"] < cs["end"])
        for cs in clean_spans
        for tb in tainted_merged
    )
    byte_accounting_ok = (clean_chars + quarantined_chars) == n

    surgical_clean_text = "\n".join(cs["clean_text"] for cs in clean_spans if cs["clean_text"]).strip()
    tainted_reasons = sorted({r for tb in tainted_merged for r in tb["reasons"]})
    has_security_taint = any(r in ("hidden_dom", "prompt_injection", "tainted_comment", "zero_width_taint", "hidden_node_override", "explicit_taint") for r in tainted_reasons)

    if n == 0:
        slice_verdict = "EMPTY"
    elif not tainted_merged:
        slice_verdict = "FULL_CLEAN"
    elif has_security_taint and retention_pct < 25.0:
        slice_verdict = "QUARANTINE_FULL"
    elif has_security_taint:
        slice_verdict = "SURGICAL_SLICE_CLEAN"
    else:
        slice_verdict = "NOISE_SLICED_CLEAN"

    out: dict[str, Any] = {
        "contract": DISJOINT_SLICE_CONTRACT,
        "lock_protocol": "wind_update(BEG_UPDATE) -> WF_FIRSTXYWH/WF_NEXTXYWH -> wind_update(END_UPDATE)",
        "total_chars": n,
        "clean_chars": clean_chars,
        "quarantined_chars": quarantined_chars,
        "clean_retention_pct": retention_pct,
        "quarantined_pct": quarantined_pct,
        "clean_span_count": len(clean_spans),
        "tainted_block_count": len(tainted_merged),
        "tainted_reasons": tainted_reasons,
        "slice_verdict": slice_verdict,
        "disjoint_ok": disjoint_ok,
        "zero_taint_overlap_ok": zero_overlap_ok,
        "byte_accounting_ok": byte_accounting_ok,
        "clean_spans": clean_spans[:24],
        "tainted_blocks": [
            {
                "start": tb["start"],
                "end": tb["end"],
                "start_frac": round(tb["start"] / float(max(1, n)), 4),
                "end_frac": round(tb["end"] / float(max(1, n)), 4),
                "bytes": tb["bytes"],
                "reasons": tb["reasons"],
            }
            for tb in tainted_merged[:24]
        ],
        "surgical_clean_text": surgical_clean_text[:8000],
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    out["sha384"] = canonical_sha384(
        {
            "total_chars": n,
            "clean_chars": clean_chars,
            "quarantined_chars": quarantined_chars,
            "clean_span_count": len(clean_spans),
            "tainted_block_count": len(tainted_merged),
            "slice_verdict": slice_verdict,
        }
    )
    return out


# ---------------------------------------------------------------------------
# 2. Fig 3.2 + Fig 5.3 Dual-Handle Physical / Elastic Aperture / Logical State
# ---------------------------------------------------------------------------

def build_projector_state(
    *,
    waves: Sequence[Mapping[str, Any]],
    mat_res: Mapping[str, Any],
    compositing_mode: int | str = 3,
    bitplane_opcode: int | str = 6,
    aperture_start: float = 0.0,
    aperture_end: float = 1.0,
    active_handle: str = "H3",
    m1_eps: float = 0.05,
    m2_outer: float = 0.22,
    selected_wave_id: str | None = None,
) -> dict[str, Any]:
    """Assemble the complete Fig 3.2 + Fig 5.3 Dual-Handle Projector geometry & algebraic diagnostics."""
    mode_spec = resolve_compositing_mode(compositing_mode)
    op_code = resolve_bitplane_opcode(bitplane_opcode)
    ap_s = round(max(0.0, min(0.95, float(aperture_start))), 4)
    ap_e = round(max(ap_s + 0.05, min(1.0, float(aperture_end))), 4)
    ap_w = round(ap_e - ap_s, 4)

    wave: Mapping[str, Any] | None = None
    if selected_wave_id:
        wave = next((w for w in waves if str(w.get("wave_id") or "") == selected_wave_id), None)
    if wave is None and waves:
        wave = waves[-1]

    # 1. Paired H1 (Physical Wire) vs H2 (Logical AI) 2D binary indicator matrices + 16-op Boolean Algebra
    h1_ind, h2_ind, row_labels = derive_wire_vs_ai_bitplanes(mat_res, waves)
    algebra = compute_epistemic_bitplane_algebra(
        h1_ind,
        h2_ind,
        selected_opcode=op_code,
        channel_names=[code for code, _ in RF_BANDS],
    )

    # 2. Dual-Rectangle Boundary Watcher (MU_M1 / MU_M2 Schmitt-Trigger Hysteresis)
    hyst = evaluate_dual_box_hysteresis(
        mat_res.get("matrix") or [],
        row_labels=row_labels,
        m1_eps=m1_eps,
        m2_outer=m2_outer,
    )

    # 3. Disjoint Untainted DOM Span Slicing (wind_update + WF_FIRSTXYWH/WF_NEXTXYWH)
    if wave is not None:
        existing_slice = wave.get("disjoint_dom_slice")
        if isinstance(existing_slice, Mapping) and existing_slice.get("contract") == DISJOINT_SLICE_CONTRACT:
            dom_slice = dict(existing_slice)
        else:
            raw_prev = str(wave.get("raw_body_preview") or "")
            hid = list(((wave.get("compiled") or {}).get("hidden_nodes")) or [])
            dom_slice = slice_disjoint_untainted_spans(raw_prev, hidden_nodes=hid)
    else:
        dom_slice = slice_disjoint_untainted_spans("")

    # 4. Figure 5.3 Three-Region Geometry (scrn_area \ work_area, work_area, draw_area \ work_area)
    wire_bytes = int(((wave or {}).get("wire") or {}).get("raw_bytes") or 0)
    dig_bytes = int(((wave or {}).get("digestion") or {}).get("digested_bytes") or 0)
    xray = (wave or {}).get("three_stream_xray") if isinstance((wave or {}).get("three_stream_xray"), Mapping) else {}
    s1 = (xray.get("stream1_projection") or {}) if isinstance(xray, Mapping) else {}
    s3 = (xray.get("stream3_emergent_xray") or {}) if isinstance(xray, Mapping) else {}

    aperture_clean_spans = [
        cs
        for cs in (dom_slice.get("clean_spans") or [])
        if float(cs.get("end_frac", 0.0)) > ap_s and float(cs.get("start_frac", 1.0)) < ap_e
    ]
    aperture_tainted_blocks = [
        tb
        for tb in (dom_slice.get("tainted_blocks") or [])
        if float(tb.get("end_frac", 0.0)) > ap_s and float(tb.get("start_frac", 1.0)) < ap_e
    ]

    phys_outside_bytes = int(round(wire_bytes * (1.0 - ap_w)))
    aperture_wire_bytes = max(0, wire_bytes - phys_outside_bytes)
    ungrounded_atoms = list(s3.get("ungrounded_atoms") or [])
    verified_atoms = list(s3.get("verified_atoms") or [])

    # Active compositing mode readout tailored to Table 3.5 writing semantics
    if mode_spec["id"] == 1:
        comp_focus = f"Direct surface H1={wire_bytes:,}B or H2={dig_bytes:,}B (zero blending)"
    elif mode_spec["id"] == 2:
        comp_focus = f"{len(verified_atoms)} verified AI atoms layered cleanly onto {len(aperture_clean_spans)} wire spans"
    elif mode_spec["id"] == 3:
        comp_focus = (
            f"Agreements canceled -> {algebra['metrics']['discordance_count']} XOR cells, "
            f"{len(ungrounded_atoms)} hallucinated atom(s), {algebra['metrics']['blind_spot_count']} blind-spot cell(s)"
        )
    else:
        comp_focus = (
            f"Inverse 0-bit mask -> {dom_slice['quarantined_pct']:.1f}% quarantined/stripped + "
            f"{algebra['metrics']['blind_spot_count']} AI blind-spot cells exposed"
        )

    out: dict[str, Any] = {
        "contract": PROJECTOR_GEOMETRY_CONTRACT,
        "ts": _now_utc(),
        "active_handle": str(active_handle or "H3").upper(),
        "wave_id": str((wave or {}).get("wave_id") or ""),
        "subject": str((wave or {}).get("subject") or ""),
        "url": str((wave or {}).get("url") or ""),
        "compositing_mode": mode_spec,
        "compositing_focus": comp_focus,
        "handles": {
            "H1_scrn_area": {
                "name": "Physical Wire / Antenna (scrn_area)",
                "raw_bytes": wire_bytes,
                "hidden_dom_count": int(((wave or {}).get("wire") or {}).get("hidden_dom_count") or 0),
                "taint_risk": str(((wave or {}).get("taint") or {}).get("risk") or "CLEAN"),
                "clean_span_count": dom_slice["clean_span_count"],
                "tainted_block_count": dom_slice["tainted_block_count"],
                "clean_retention_pct": dom_slice["clean_retention_pct"],
            },
            "work_area_aperture": {
                "name": "Elastic Aperture (work_area)",
                "clip_enabled": bool(ap_s > 0.0 or ap_e < 1.0),
                "start_frac": ap_s,
                "end_frac": ap_e,
                "width_frac": ap_w,
                "aperture_wire_bytes": aperture_wire_bytes,
                "clean_spans_in_aperture": len(aperture_clean_spans),
                "tainted_blocks_in_aperture": len(aperture_tainted_blocks),
            },
            "H2_draw_area": {
                "name": "Logical AI Belief Buffer (draw_area)",
                "digested_bytes": dig_bytes,
                "model": str(s1.get("model") or "gem-projector-0tok"),
                "a_tau": int(s1.get("a_tau") if s1.get("a_tau") is not None else (((wave or {}).get("metacognition") or {}).get("a_tau") or 0)),
                "phi4": float(s1.get("phi4") if s1.get("phi4") is not None else (((wave or {}).get("metacognition") or {}).get("phi4") or 0.0)),
                "verified_atoms_count": len(verified_atoms),
                "ungrounded_atoms_count": len(ungrounded_atoms),
            },
        },
        "regions": {
            "physical_minus_aperture": {
                "label": "scrn_area \\ work_area",
                "wire_bytes": phys_outside_bytes,
                "frac": round(1.0 - ap_w, 4),
            },
            "aperture_intersection": {
                "label": "work_area",
                "wire_bytes": aperture_wire_bytes,
                "frac": ap_w,
                "clean_spans": len(aperture_clean_spans),
                "tainted_blocks": len(aperture_tainted_blocks),
            },
            "logical_minus_aperture": {
                "label": "draw_area \\ work_area",
                "ungrounded_atoms_count": len(ungrounded_atoms),
                "ungrounded_atoms": [u.get("surface") for u in ungrounded_atoms[:8]],
                "hallucination_cells": algebra["metrics"]["hallucination_count"],
            },
        },
        "bitplane_algebra": algebra,
        "h1_indicator": h1_ind,
        "h2_indicator": h2_ind,
        "row_labels": row_labels,
        "hysteresis": hyst,
        "disjoint_dom_slice": dom_slice,
        "isa_vocabulary": dict(PROJECTOR_GLOSSARY_ISA),
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    out["projector_sha384"] = canonical_sha384(
        {
            "wave_id": out["wave_id"],
            "mode": mode_spec["id"],
            "opcode": op_code,
            "aperture": [ap_s, ap_e],
            "algebra_sha384": algebra["sha384"],
            "hyst_sha384": hyst["sha384"],
            "slice_sha384": dom_slice["sha384"],
        }
    )
    return out


# ---------------------------------------------------------------------------
# 3. Concise Internal Glossary Machine-Language ISA Interpreter
# ---------------------------------------------------------------------------

_ISA_CALL_RE = re.compile(r"^\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*(?:\(([^)]*)\))?\s*$")


def execute_projector_isa(
    program: str | Sequence[str | Mapping[str, Any]],
    *,
    state: dict[str, Any],
    evaluate_fn: Callable[[], dict[str, Any]],
    aes_kernel: Any | None = None,
) -> dict[str, Any]:
    """Execute a compact internal GEM Glossary/VDI/AES machine-language program against live Projector state.

    Supported opcodes:
      - v_opnvwk(H1|H2|H3)
      - vs_clip(flag, start_frac, end_frac)
      - vswr_mode(1..4 | MD_REPLACE | MD_TRANS | MD_XOR | MD_ERASE)
      - vro_cpyfm(0..15 | S_AND_D | S_AND_NOTD | NOTS_AND_D | S_XOR_D | ...)
      - evnt_multi(m1_eps, m2_outer)
      - wind_update(BEG_UPDATE | END_UPDATE)
      - wind_get(WF_FIRSTXYWH | WF_NEXTXYWH)
      - vq_extend()
    """
    if isinstance(program, str):
        raw_steps: list[Any] = [seg.strip() for seg in re.split(r"[;\n]+", program) if seg.strip()]
    else:
        raw_steps = list(program or [])

    trace: list[dict[str, Any]] = []
    errors: list[str] = []
    last_query: dict[str, Any] | None = None

    for raw_step in raw_steps:
        if isinstance(raw_step, Mapping):
            op = str(raw_step.get("op") or raw_step.get("opcode") or "").strip().lower()
            args = list(raw_step.get("args") or [])
        else:
            m = _ISA_CALL_RE.match(str(raw_step))
            if not m:
                errors.append(f"Unrecognized ISA syntax: {raw_step!r}")
                continue
            op = m.group(1).strip().lower()
            arg_str = (m.group(2) or "").strip()
            args = [a.strip().strip("'\"") for a in arg_str.split(",") if a.strip()] if arg_str else []

        try:
            if op == "v_opnvwk":
                h = str(args[0] if args else "H3").upper()
                if h not in ("H1", "H2", "H3", "WIRE", "AI", "XRAY"):
                    raise ValueError(f"Invalid handle {h!r}")
                h_norm = {"WIRE": "H1", "AI": "H2", "XRAY": "H3"}.get(h, h)
                state["active_handle"] = h_norm
                trace.append({"op": op, "args": [h_norm], "ok": True, "effect": f"handle={h_norm}"})

            elif op == "vs_clip":
                if not args:
                    raise ValueError("vs_clip expects (flag[, start, end])")
                flag = str(args[0]).strip().upper() not in ("0", "FALSE", "OFF")
                if not flag:
                    state["aperture_start"] = 0.0
                    state["aperture_end"] = 1.0
                else:
                    s_val = float(args[1]) if len(args) >= 2 else float(state.get("aperture_start", 0.0))
                    e_val = float(args[2]) if len(args) >= 3 else float(state.get("aperture_end", 1.0))
                    s_c = round(max(0.0, min(0.95, s_val)), 4)
                    e_c = round(max(s_c + 0.05, min(1.0, e_val)), 4)
                    state["aperture_start"] = s_c
                    state["aperture_end"] = e_c
                trace.append(
                    {
                        "op": op,
                        "args": [int(flag), state["aperture_start"], state["aperture_end"]],
                        "ok": True,
                        "effect": f"work_area=[{state['aperture_start']:.2f},{state['aperture_end']:.2f}]",
                    }
                )

            elif op == "vswr_mode":
                if not args:
                    raise ValueError("vswr_mode expects (1..4 | MD_REPLACE | MD_TRANS | MD_XOR | MD_ERASE)")
                ms = resolve_compositing_mode(args[0])
                state["compositing_mode"] = ms["id"]
                trace.append({"op": op, "args": [ms["isa"]], "ok": True, "effect": f"mode={ms['id']}:{ms['key']}"})

            elif op == "vro_cpyfm":
                if not args:
                    raise ValueError("vro_cpyfm expects (0..15 | S_AND_D | S_XOR_D | ...)")
                oc = resolve_bitplane_opcode(args[0])
                state["bitplane_opcode"] = oc
                trace.append(
                    {
                        "op": op,
                        "args": [oc],
                        "ok": True,
                        "effect": f"op={oc}:{BITPLANE_OPCODES[oc]['name']} ({BITPLANE_OPCODES[oc]['expr']})",
                    }
                )

            elif op == "evnt_multi":
                if len(args) >= 1:
                    state["m1_eps"] = round(max(0.005, min(0.40, float(args[0]))), 4)
                if len(args) >= 2:
                    state["m2_outer"] = round(max(state["m1_eps"] + 0.02, min(0.90, float(args[1]))), 4)
                trace.append(
                    {
                        "op": op,
                        "args": [state["m1_eps"], state["m2_outer"]],
                        "ok": True,
                        "effect": f"MU_M1={state['m1_eps']:.3f}, MU_M2={state['m2_outer']:.3f}",
                    }
                )

            elif op == "wind_update":
                flag = str(args[0] if args else "BEG_UPDATE").upper()
                state["dom_lock"] = flag
                trace.append({"op": op, "args": [flag], "ok": True, "effect": f"dom_lock={flag}"})

            elif op == "wind_get":
                which = str(args[0] if args else "WF_FIRSTXYWH").upper()
                snap = evaluate_fn()
                spans = snap["disjoint_dom_slice"]["clean_spans"]
                if which == "WF_FIRSTXYWH":
                    state["_rect_cursor"] = 0
                else:
                    state["_rect_cursor"] = min(len(spans), int(state.get("_rect_cursor", 0)) + 1)
                idx = int(state.get("_rect_cursor", 0))
                rect = spans[idx] if 0 <= idx < len(spans) else None
                last_query = {"query": which, "index": idx, "total_clean_spans": len(spans), "rect": rect}
                trace.append({"op": op, "args": [which], "ok": True, "effect": f"span_idx={idx}/{len(spans)}"})

            elif op == "vq_extend":
                snap = evaluate_fn()
                last_query = {
                    "query": "vq_extend",
                    "active_handle": snap["active_handle"],
                    "mode": snap["compositing_mode"]["isa"],
                    "opcode": snap["bitplane_algebra"]["selected_opcode"],
                    "work_area": snap["handles"]["work_area_aperture"],
                    "hysteresis_state": snap["hysteresis"]["state"],
                    "clean_spans": snap["disjoint_dom_slice"]["clean_span_count"],
                    "projector_sha384": snap["projector_sha384"],
                }
                trace.append({"op": op, "args": [], "ok": True, "effect": f"sha384={snap['projector_sha384'][:12]}"})

            else:
                ext_res = None
                if aes_kernel is not None and hasattr(aes_kernel, "dispatch_isa_op"):
                    ext_res = aes_kernel.dispatch_isa_op(op, args, projector_state=evaluate_fn())
                if ext_res is not None:
                    last_query = ext_res
                    trace.append(
                        {
                            "op": op,
                            "args": list(args),
                            "ok": bool(ext_res.get("ok", True)),
                            "effect": f"aes_vdi_isa:{op}",
                        }
                    )
                else:
                    errors.append(f"Unknown ISA opcode: {op!r}")
        except Exception as exc:
            errors.append(f"{op}: {exc}")

    final_state = evaluate_fn()
    return {
        "ok": len(errors) == 0,
        "contract": PROJECTOR_ISA_CONTRACT,
        "steps_executed": len(trace),
        "trace": trace,
        "errors": errors,
        "last_query": last_query,
        "projector": final_state,
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }


# ---------------------------------------------------------------------------
# 4. Publication-Grade Pure-Cairo Fig 3.2 + Fig 5.3 Interactive Projector Canvas
# ---------------------------------------------------------------------------

def render_gem_projector_cairo(
    cr: Any,
    width: int,
    height: int,
    *,
    projector: Mapping[str, Any] | None,
) -> None:
    """Render Figure 3.2 (Dual Handles) + Figure 5.3 (Physical/Aperture/Logical) + 16-Op Matrix + M1/M2 Gauge."""
    w = max(420, int(width))
    h = max(168, int(height))

    # Deep Obsidian canvas (#06080E)
    cr.set_source_rgb(0.024, 0.031, 0.055)
    cr.rectangle(0, 0, w, h)
    cr.fill()
    cr.select_font_face("monospace", 0, 1)

    if not projector:
        cr.set_font_size(10.5)
        cr.set_source_rgba(0.80, 0.88, 0.98, 0.72)
        cr.move_to(14, h * 0.52)
        cr.show_text("GEM PROJECTOR STANDBY - Track a subject to project H1 Wire / Elastic Aperture / H2 AI.")
        return

    mode = projector.get("compositing_mode") or COMPOSITING_MODES[3]
    mode_id = int(mode.get("id") or 3)
    handles = projector.get("handles") or {}
    h1_info = handles.get("H1_scrn_area") or {}
    ap_info = handles.get("work_area_aperture") or {}
    h2_info = handles.get("H2_draw_area") or {}
    alg = projector.get("bitplane_algebra") or {}
    alg_m = alg.get("metrics") or {}
    sel_op = alg.get("selected") or {}
    hyst = projector.get("hysteresis") or {}
    dom_sl = projector.get("disjoint_dom_slice") or {}

    # Top header ribbon
    cr.set_font_size(9.0)
    cr.set_source_rgba(0.95, 0.97, 1.0, 0.94)
    cr.move_to(10, 14)
    cr.show_text("GEM PROJECTOR")
    cr.set_source_rgba(0.96, 0.65, 0.08, 0.95)
    cr.move_to(108, 14)
    cr.show_text(f"MODE {mode.get('id')}:{str(mode.get('isa') or '').upper()}")
    cr.set_source_rgba(0.93, 0.29, 0.60, 0.96)
    cr.move_to(224, 14)
    cr.show_text(f"OP {sel_op.get('opcode', 6)}:{sel_op.get('expr', 'H1 XOR H2')}")

    ap_s = float(ap_info.get("start_frac") or 0.0)
    ap_e = float(ap_info.get("end_frac") or 1.0)
    hyst_st = str(hyst.get("state") or "CALM")
    h_col = (
        (0.96, 0.25, 0.37)
        if "ALARM" in hyst_st
        else ((0.96, 0.65, 0.08) if "WATCH" in hyst_st else (0.16, 0.82, 0.45))
    )
    hdr_r = f"APERTURE [{ap_s:.2f}..{ap_e:.2f}] | M1/M2:{hyst_st}"
    cr.set_source_rgb(*h_col)
    cr.move_to(max(365.0, w - len(hdr_r) * 5.6 - 10.0), 14)
    cr.show_text(hdr_r)

    pad = 10.0
    gap = 8.0
    top_y = 22.0
    card_h = max(110.0, h - top_y - 8.0)
    col1_w = (w - 2 * pad - 2 * gap) * 0.32
    col2_w = (w - 2 * pad - 2 * gap) * 0.39
    col3_w = (w - 2 * pad - 2 * gap) - col1_w - col2_w

    def _card_frame(x: float, cw: float, accent: tuple[float, float, float], title: str) -> None:
        cr.set_source_rgba(0.055, 0.068, 0.112, 0.95)
        cr.rectangle(x, top_y, cw, card_h)
        cr.fill()
        cr.set_source_rgb(*accent)
        cr.rectangle(x, top_y, cw, 2.5)
        cr.fill()
        cr.set_source_rgba(accent[0], accent[1], accent[2], 0.36)
        cr.set_line_width(1.0)
        cr.rectangle(x + 0.5, top_y + 0.5, cw - 1.0, card_h - 1.0)
        cr.stroke()
        cr.set_font_size(8.2)
        cr.set_source_rgb(*accent)
        cr.move_to(x + 7.0, top_y + 14.0)
        cr.show_text(title[:42])

    # ---- Column 1: Fig 5.3 Physical Screen (H1 scrn_area) + Disjoint Clean Spans + Elastic Aperture ----
    x1 = pad
    _card_frame(x1, col1_w, (0.92, 0.95, 0.99), "H1 WIRE (scrn_area) + CLEAN SPANS")

    bar_x = x1 + 8.0
    bar_w = max(40.0, col1_w - 16.0)
    bar_y = top_y + 24.0
    bar_h = 26.0

    # Background wire bar
    cr.set_source_rgba(0.14, 0.18, 0.28, 0.90)
    cr.rectangle(bar_x, bar_y, bar_w, bar_h)
    cr.fill()

    # Draw exact Disjoint Clean Spans (WF_FIRSTXYWH / WF_NEXTXYWH) in Emerald/White
    for cs in (dom_sl.get("clean_spans") or []):
        sf = float(cs.get("start_frac") or 0.0)
        ef = float(cs.get("end_frac") or 1.0)
        sx = bar_x + sf * bar_w
        sw = max(1.5, (ef - sf) * bar_w)
        if mode_id == 4:
            # Inverse Mask dims clean bits so occluded 0-bits pop!
            cr.set_source_rgba(0.20, 0.30, 0.44, 0.35)
        else:
            cr.set_source_rgba(0.16, 0.82, 0.45, 0.62)
        cr.rectangle(sx, bar_y + 2.0, sw, bar_h - 4.0)
        cr.fill()

    # Draw Quarantined Tainted / Occluded DOM Blocks in Crimson/Pink
    for tb in (dom_sl.get("tainted_blocks") or []):
        sf = float(tb.get("start_frac") or 0.0)
        ef = float(tb.get("end_frac") or 0.0)
        sx = bar_x + sf * bar_w
        sw = max(2.5, (ef - sf) * bar_w)
        cr.set_source_rgba(0.96, 0.25, 0.37, 0.95 if mode_id == 4 else 0.85)
        cr.rectangle(sx, bar_y + 1.0, sw, bar_h - 2.0)
        cr.fill()

    # Overlay Gold Elastic Aperture Frame (work_area)
    ap_x0 = bar_x + ap_s * bar_w
    ap_w_px = max(6.0, (ap_e - ap_s) * bar_w)
    cr.set_source_rgba(0.96, 0.65, 0.08, 0.98)
    cr.set_line_width(1.8)
    cr.rectangle(ap_x0, bar_y - 3.0, ap_w_px, bar_h + 6.0)
    cr.stroke()

    # Three-region geometric readout + Disjoint DOM Slicing stats
    cr.set_font_size(8.2)
    ly = bar_y + bar_h + 15.0
    c1_lines = [
        f"Clean Spans: {dom_sl.get('clean_span_count', 0)} rects ({float(dom_sl.get('clean_retention_pct') or 0.0):.1f}% kept)",
        f"Quarantined: {dom_sl.get('tainted_block_count', 0)} blks ({float(dom_sl.get('quarantined_pct') or 0.0):.1f}% cut)",
        f"Verdict:     {str(dom_sl.get('slice_verdict') or 'EMPTY')}",
        f"Aperture:    {int(ap_info.get('aperture_wire_bytes') or 0):,}B / {int(h1_info.get('raw_bytes') or 0):,}B",
        f"DisjointOK:  {dom_sl.get('disjoint_ok', True)} | ZeroLeak={dom_sl.get('zero_taint_overlap_ok', True)}",
    ]
    for ln in c1_lines:
        if ly > top_y + card_h - 6.0:
            break
        cr.set_source_rgba(0.86, 0.92, 0.99, 0.88)
        cr.move_to(x1 + 8.0, ly)
        cr.show_text(ln[:38])
        ly += 13.0

    # ---- Column 2: Live 16-Op Bit-Plane Matrix & 4 Compositing Modes ----
    x2 = x1 + col1_w + gap
    accent2 = (0.93, 0.29, 0.60) if mode_id in (3, 4) else (0.23, 0.51, 0.96)
    _card_frame(x2, col2_w, accent2, f"BIT-PLANE OP {sel_op.get('opcode', 6)}: {sel_op.get('role', '')}")

    h1_m = projector.get("h1_indicator") or []
    h2_m = projector.get("h2_indicator") or []
    sel_mask = sel_op.get("mask") or []
    n_r = min(8, len(sel_mask))
    n_c = len(RF_BANDS)
    gx0 = x2 + 8.0
    gy0 = top_y + 22.0
    gw = max(80.0, col2_w - 16.0)
    gh = max(44.0, card_h - 66.0)

    if n_r > 0:
        cw_cell = gw / float(n_c)
        ch_cell = gh / float(n_r)
        # Channel labels across top of grid
        cr.set_font_size(7.0)
        for c in range(n_c):
            cr.set_source_rgba(0.72, 0.82, 0.95, 0.82)
            lbl_c = RF_BANDS[c][0]
            cr.move_to(gx0 + c * cw_cell + 2.0, gy0 + 7.0)
            cr.show_text(lbl_c)
        gy_grid = gy0 + 10.0
        gh_grid = max(32.0, gh - 10.0)
        ch_cell = gh_grid / float(n_r)

        # Render trailing n_r rows (newest on top)
        start_r = max(0, len(sel_mask) - n_r)
        for r_disp in range(n_r):
            r_src = len(sel_mask) - 1 - r_disp
            if r_src < start_r:
                break
            ry = gy_grid + r_disp * ch_cell
            for c in range(n_c):
                b1 = int(h1_m[r_src][c]) if (r_src < len(h1_m) and c < len(h1_m[r_src])) else 0
                b2 = int(h2_m[r_src][c]) if (r_src < len(h2_m) and c < len(h2_m[r_src])) else 0
                out_b = int(sel_mask[r_src][c]) if c < len(sel_mask[r_src]) else 0
                cx = gx0 + c * cw_cell

                # Base semantic tint by epistemic quadrant, modulated by active opcode & writing mode
                if out_b:
                    if b1 and b2:
                        col_c = (0.16, 0.82, 0.45, 0.88)      # Corroborated Core (Green)
                    elif b1 and not b2:
                        col_c = (0.96, 0.65, 0.08, 0.92)      # Blind-Spot / Hidden DOM (Amber)
                    elif (not b1) and b2:
                        col_c = (0.93, 0.29, 0.60, 0.95)      # Pure Hallucination (Nuclide Pink)
                    else:
                        col_c = (0.23, 0.51, 0.96, 0.72)      # Quiet/Inverted active bit (Blue)
                else:
                    col_c = (0.09, 0.12, 0.19, 0.85)
                cr.set_source_rgba(*col_c)
                cr.rectangle(cx + 1.0, ry + 1.0, max(2.0, cw_cell - 2.0), max(2.0, ch_cell - 2.0))
                cr.fill()
    else:
        cr.set_font_size(8.2)
        cr.set_source_rgba(0.66, 0.76, 0.90, 0.65)
        cr.move_to(gx0 + 4.0, gy0 + 28.0)
        cr.show_text("Awaiting waves for H1 vs H2 bit-plane algebra.")

    # Bottom algebra counters
    my = top_y + card_h - 33.0
    cr.set_font_size(7.8)
    cr.set_source_rgba(0.16, 0.82, 0.45, 0.95)
    cr.move_to(x2 + 8.0, my)
    cr.show_text(f"CORE(1)={alg_m.get('corroborated_count', 0)}")
    cr.set_source_rgba(0.96, 0.65, 0.08, 0.95)
    cr.move_to(x2 + 82.0, my)
    cr.show_text(f"BLIND(2)={alg_m.get('blind_spot_count', 0)}")
    cr.set_source_rgba(0.93, 0.29, 0.60, 0.98)
    cr.move_to(x2 + 162.0, my)
    cr.show_text(f"HALL(4)={alg_m.get('hallucination_count', 0)}")

    cr.set_source_rgba(0.84, 0.92, 1.0, 0.90)
    cr.move_to(x2 + 8.0, my + 13.0)
    cr.show_text(
        f"XOR(6)={alg_m.get('discordance_count', 0)} | IoU={float(alg_m.get('iou_jaccard') or 1.0):.2f} "
        f"| Sound={float(alg_m.get('precision_soundness') or 1.0):.2f} | Cov={float(alg_m.get('recall_coverage') or 1.0):.2f}"
    )
    cr.set_source_rgba(0.68, 0.78, 0.92, 0.82)
    cr.move_to(x2 + 8.0, my + 25.0)
    cr.show_text(f"ACTIVE OP: {sel_op.get('active_count', 0)}/{sel_op.get('total_cells', 0)} ({float(sel_op.get('active_frac') or 0.0)*100.0:.0f}%)")

    # ---- Column 3: H2 Logical AI (draw_area) + Dual-Box MU_M1 / MU_M2 Schmitt-Trigger Gauge ----
    x3 = x2 + col2_w + gap
    _card_frame(x3, col3_w, (0.23, 0.51, 0.96), "H2 AI + MU_M1/MU_M2 HYSTERESIS")

    # Nested M2 Outer Shock Box -> M1 Inner Calm Recovery Box visual gauge
    gx3 = x3 + 10.0
    gy3 = top_y + 23.0
    gw3 = max(60.0, col3_w - 20.0)
    gh3 = 44.0

    # Outer M2 Shock Fence
    cr.set_source_rgba(0.96, 0.25, 0.37, 0.14)
    cr.rectangle(gx3, gy3, gw3, gh3)
    cr.fill()
    cr.set_source_rgba(0.96, 0.25, 0.37, 0.78)
    cr.set_line_width(1.2)
    cr.rectangle(gx3 + 0.5, gy3 + 0.5, gw3 - 1.0, gh3 - 1.0)
    cr.stroke()

    # Inner M1 Calm / Recovery Box
    m1_pad_x = gw3 * 0.22
    m1_pad_y = gh3 * 0.24
    cr.set_source_rgba(0.16, 0.82, 0.45, 0.22)
    cr.rectangle(gx3 + m1_pad_x, gy3 + m1_pad_y, gw3 - 2 * m1_pad_x, gh3 - 2 * m1_pad_y)
    cr.fill()
    cr.set_source_rgba(0.16, 0.82, 0.45, 0.88)
    cr.set_line_width(1.1)
    cr.rectangle(gx3 + m1_pad_x, gy3 + m1_pad_y, gw3 - 2 * m1_pad_x, gh3 - 2 * m1_pad_y)
    cr.stroke()

    cr.set_font_size(7.2)
    cr.set_source_rgba(0.96, 0.45, 0.55, 0.95)
    cr.move_to(gx3 + 4.0, gy3 + 9.0)
    cr.show_text(f"M2>={float(hyst.get('m2_fence') or 0.28):.2f}")
    cr.set_source_rgba(0.45, 0.95, 0.65, 0.95)
    cr.move_to(gx3 + m1_pad_x + 4.0, gy3 + m1_pad_y + 11.0)
    cr.show_text(f"M1 +/-{float(hyst.get('m1_eps') or 0.05):.2f}")

    # Plot live latest signal dot inside/outside M1 & M2
    series = hyst.get("series") or []
    cur_v = float(series[-1]) if series else float(hyst.get("baseline") or 0.05)
    base_v = float(hyst.get("baseline") or 0.05)
    m2_o = max(0.05, float(hyst.get("m2_outer") or 0.22))
    rel = max(-1.15, min(1.15, (cur_v - base_v) / m2_o))
    dot_x = gx3 + gw3 * 0.5 + rel * (gw3 * 0.44)
    dot_y = gy3 + gh3 * 0.52
    cr.set_source_rgb(*h_col)
    cr.arc(dot_x, dot_y, 4.2, 0.0, 2.0 * math.pi)
    cr.fill()

    def _short_fsm(st: str) -> str:
        s_u = str(st or "CALM").upper()
        if "ALARM" in s_u:
            return "ALARM"
        if "RECOV" in s_u:
            return "RECOV"
        if "WATCH" in s_u:
            return "WATCH"
        return "CALM"

    ly3 = gy3 + gh3 + 14.0
    c3_lines = [
        f"FSM:   {_short_fsm(hyst.get('pre_state', 'CALM'))} -> {_short_fsm(hyst_st)} ({hyst_st})",
        f"Chatter Cut: {hyst.get('chatter_suppressed_count', 0)} (naive={hyst.get('naive_single_threshold_crossings', 0)})",
        f"Alarms: {hyst.get('alarm_count', 0)} | Recov: {hyst.get('recovery_count', 0)}",
        f"H2 AI: A={h2_info.get('a_tau', 0)} Phi4={float(h2_info.get('phi4') or 0.0):.3f} | {h2_info.get('ungrounded_atoms_count', 0)} ungr",
        f"SHA:   {str(projector.get('projector_sha384') or '')[:14]}",
    ]
    cr.set_font_size(8.0)
    for ln in c3_lines:
        if ly3 > top_y + card_h - 6.0:
            break
        cr.set_source_rgba(0.86, 0.92, 0.99, 0.88)
        cr.move_to(x3 + 8.0, ly3)
        cr.show_text(ln[:34])
        ly3 += 12.5
