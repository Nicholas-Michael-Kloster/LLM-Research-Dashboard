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
from typing import Any, Mapping, Sequence
import urllib.request

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS, canonical_sha384

from .gateway import extract_openai_first_token_simplex
from .web_compiler import MerkleWebStore, canonical_url_key

PROJECTOR_CONTRACT: str = "gem-3stream-projector/v1.0"
DEFAULT_PROJECTOR_MODEL: str = "ollama/gemma4:e4b"
DEFAULT_PROJECTOR_TAU: float = 0.12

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
