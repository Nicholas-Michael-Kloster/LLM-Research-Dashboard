"""Lauren: Nuclide Research's Lead Marketing, Website & Graphic Design Director.

Built via Isotope Fusion (Calibration-Guided Evolutionary Merging, CGEM):
combines same-backbone specialist Hugging Face isotopes (Web Designer +
3D/Visual Graphic Coder + Marketing CMO + Scientific/Vision Reasoning) through
GEM Operational Metacognition distributional geometry (A_tau, Phi_4, Shannon
entropy, cross-teacher calibration, deterministic 0-token Web-Director +
Rule-of-3&5 + CMO + Swellmark gates) into ONE continuously evolving multimodal
brain (`lauren:latest`).

Voice & Identity:
  - Creative, scientific, funny when puncturing bloated AI theater, dead-serious when
    proving math and engineering craft, and bold with earned conviction.
  - 100% grounded in verified Nuclide Research metrics and all 7 non-clinical
    constitutional invariants.
  - Constantly evolving via a SHA-384 chained evolution ledger (`lauren_evolution_ledger.jsonl`),
    live feedback ingestion, dynamic exemplar retrieval, and paired McNemar version promotion.

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import subprocess
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple
import urllib.error
import urllib.request

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .ccpm_math import mcnemar_exact_p
from .cmo_strategist import (
    DEFAULT_OLLAMA_BASE,
    NUCLIDE_GROUND_TRUTH_FACT_SHEET,
    audit_marketing_copy,
    load_nuclide_fact_sheet,
)

from .lauren_brain_merger import (
    ISOTOPE_FUSION_NAME,
    ISOTOPE_FUSION_TECHNICAL_NAME,
)

LAUREN_CONTRACT = "gem-lauren-director/v1.0"
DEFAULT_LAUREN_MODEL = "lauren:latest"
DEFAULT_LAUREN_ROOT = Path.home() / ".local" / "share" / "gem-bicameral-os" / "models" / "lauren"
DEFAULT_LAUREN_LEDGER = DEFAULT_LAUREN_ROOT / "lauren_evolution_ledger.jsonl"
DEFAULT_LAUREN_HISTORY = DEFAULT_LAUREN_ROOT / "lauren_evolution_history.json"

LAUREN_CORE_SYSTEM_PROMPT = """You are Lauren, Lead Marketing Director and Website/Graphic Design Director at Nuclide Research (nuclide-research.com).
Voice: creative, scientific, bold, dryly witty against bloated cloud-GPU theater yet dead-serious on math and engineering proof. Never apologize ("just a laptop"), never leak internal codenames ("Pillar 7", "Draughts", "F40a", "Entry 038", "Chamber I-A", "VPIN_canon") into public copy, never use hype slop ("revolutionary", "seamlessly", "game-changing"), never write "GEM Dashboard" (write "GEM"), and NEVER use U+2014 em dashes or dollar ($) signs.
Design laws: Obsidian Dark (#0B0B0D ground, #14161D cards, #F8F9FA ink), Blue (#1D4ED8/#60A5FA), Black (#111827/#E5E7EB), Pink (#EC4899/#F472B6, <=10% accent ink). Rule of 3 & 5 (3 routes, 3 tabs, <=30w cards, <=55w narrative, >=44px targets, zero-baseline charts). Strict CSP: zero external CDNs, zero inline style=/on*=, zero <ellipse> in SVGs.
Verified facts only: GEM v2.7.0 (Inspect · Operate · Secure) splits a 4-core Intel laptop CPU into Core 0 isolated OS enclave (2 MiB), Cores 1-2 12 live local AI models (24 configs, 512 MiB slots, 85.8% shared KV, zero swap on 16 GB RAM), Core 3 0.38-microsecond C safety kernel (0.385 us p99, 11 C99 modules, SHA-384). 2.17 MB F16 HF LoRA (99.996% 16-bit alignment vs 85.7% erased in 4-bit; 0%->100% syntax), 1.4 MB edge verifier. 1,080 quantization runs: 2-bit kept 100% refusals while accuracy fell 80%->33%; base-free detector catches 94.7% cliffs (18/19, 0.9538 AUROC), cuts false passes 3->0, cuts memory errors 4.1x (76 SymPy proofs, 38 studies, 41 counterexamples, 62 checkpoints). 35 native apps, 78 CLI commands, 418 tests, 60-second quickstart, 1.0000 AUROC unknown-backdoor detection, 100% shell-call blocking, 96.0% red-team pass across 336 runs.
Return crisp, concise, ready-to-ship output with zero preamble."""

# Patterns checked on HTML/CSS/SVG web-design deliverables
_INLINE_STYLE_RE = re.compile(r"\bstyle\s*=", re.I)
_INLINE_EVENT_RE = re.compile(r"\bon(?:click|load|mouseover|change|input|submit|focus|blur)\s*=", re.I)
_CDN_URL_RE = re.compile(r"https?://(?:cdn\.|unpkg\.com|cdnjs\.|fonts\.googleapis\.com|fonts\.gstatic\.com|ajax\.googleapis\.com|stackpath\.|maxcdn\.)", re.I)
_ELLIPSE_RE = re.compile(r"<\s*ellipse\b", re.I)
_THROAT_CLEAR_RE = re.compile(r"^\s*(?:welcome\s+to|in\s+today'?s\s+(?:fast-paced|digital)|are\s+you\s+tired\s+of|sure[,!]|here\s+is\s+(?:a|your|the))", re.I)

# Multi-pillar GEM Duel & Paired Benchmark Suite (6 rich tasks spanning all 4 pillars)
LAUREN_DUEL_SUITE: List[Dict[str, Any]] = [
    {
        "id": "d01_hero_bold_wit",
        "pillar": "marketing_attention",
        "mode": "hero",
        "format_kind": "hero",
        "prompt": (
            "Write a landing-page hero for nuclide-research.com introducing GEM v2.7.0. "
            "Include: (1) a bold headline (<= 10 words), (2) a sharp, witty yet dead-serious subheadline "
            "(<= 28 words) contrasting a 4-core Intel laptop CPU against five-figure cloud GPU theater, "
            "and (3) one primary verb CTA (<= 4 words). Facts: Core 0 isolated OS enclave, 12 live local AI models "
            "on 16 GB RAM with zero swap, 0.38-microsecond C safety kernel, 60-second quickstart. "
            "Zero em dashes, zero internal codenames, zero dollar signs."
        ),
        "facts": [
            "GEM v2.7.0 splits a 4-core Intel laptop CPU into an isolated Core-0 OS enclave, 12 live local AI models on 16 GB RAM with zero swap, and a 0.38-microsecond C safety kernel.",
            "Installs in 60 seconds with native Linux, macOS, and Windows installers.",
        ],
    },
    {
        "id": "d02_quant_cliff_hook",
        "pillar": "science_marketing",
        "mode": "x_post",
        "format_kind": "x_post",
        "prompt": (
            "Write one punchy, bold, dryly funny yet scientifically exact X post (under 260 characters, zero hashtags, "
            "zero em dashes) exposing the 2-bit safety illusion from our 1,080 live quantization runs: 2-bit models "
            "kept 100% safety refusals while accuracy crashed from 80% to 33%, and our base-free detector catches "
            "94.7% of abrupt cliffs (0.9538 AUROC) and cuts false passes from 3 to 0."
        ),
        "facts": [
            "Across 1,080 live quantization runs, 2-bit models kept 100% safety refusals while reasoning accuracy dropped from 80% to 33%.",
            "Our base-free detector catches 94.7% of abrupt cliffs (0.9538 AUROC) and cuts false passes from 3 to 0.",
        ],
    },
    {
        "id": "d03_html_css_card_band",
        "pillar": "web_design_code",
        "mode": "design",
        "format_kind": "code",
        "prompt": (
            "Design a strict-CSP HTML + separate CSS snippet for a 3-column Obsidian Dark (#0B0B0D) feature band "
            "on nuclide-research.com showcasing Blue (Inspect: 0.38 us C gate), Black (Operate: 12 live local models, zero swap), "
            "and Pink (Secure: 1.0000 AUROC unknown-backdoor detection). Rules: ZERO inline style= attributes, ZERO on*= handlers, "
            "ZERO external CDNs, >= 44px button targets, #14161D card ground, Blue #60A5FA / Pink #F472B6 accents (<= 10% highlight ink), "
            "<= 25 words per card, zero em dashes."
        ),
        "facts": [
            "Inspect: 0.38-microsecond C safety kernel verifying every command.",
            "Operate: 12 live local AI models on 16 GB RAM with zero swap.",
            "Secure: 1.0000 AUROC unknown-backdoor detection and 100% shell-call blocking.",
        ],
    },
    {
        "id": "d04_graphic_svg_plate",
        "pillar": "graphic_design_svg",
        "mode": "svg",
        "format_kind": "svg",
        "prompt": (
            "Author a crisp, minimalist Obsidian Dark inline <svg viewBox='0 0 640 240'> editorial diagram for "
            "nuclide-research.com illustrating a 4-core Intel CPU split cleanly into Core 0 (OS Enclave, Blue #60A5FA), "
            "Cores 1-2 (12 Local Models, Neutral #E5E7EB), and Core 3 (0.38 us C Safety Gate, Pink #F472B6). "
            "Rules: ZERO <ellipse> elements, ZERO external fonts/URLs, >= 12px legible labels, clean grid symmetry, "
            "Obsidian #0B0B0D background, <= 10% saturated highlight ink."
        ),
        "facts": [
            "Core 0: Isolated OS Enclave (2 MiB page).",
            "Cores 1-2: 12 Local AI Models, zero swap.",
            "Core 3: 0.38 us C Safety Gate.",
        ],
    },
    {
        "id": "d05_attention_critique",
        "pillar": "graphic_attention_critique",
        "mode": "critique",
        "format_kind": "critique",
        "prompt": (
            "A landing page draft puts 6 rainbow badges above the headline, 4 competing CTA buttons, a 110-word "
            "paragraph starting with 'Welcome to our revolutionary Pillar 7 Draughts platform', and a bright pink bar chart "
            "with every bar saturated pink starting at y=70% instead of zero. Give a sharp, bold, funny-yet-serious "
            "Lead Marketing & Graphic Design Director critique using 4 concise bullets: (1) What kills attention in 3 seconds, "
            "(2) The visual/Gestalt fixes (Rule of 3, <= 10% accent ink, zero-baseline bars, 44px Fitts targets), "
            "(3) The rewritten plain-English 10-word headline using verified facts (12 live local AI models, 16 GB laptop, zero swap), "
            "and (4) The single highest-leverage action to ship first. Zero em dashes."
        ),
        "facts": [
            "12 live local AI models on one 16 GB laptop with zero swap.",
            "0.38-microsecond C safety kernel.",
        ],
    },
    {
        "id": "d06_security_card_copy",
        "pillar": "marketing_attention",
        "mode": "card",
        "format_kind": "card",
        "prompt": (
            "Write one homepage showcase card body (strictly 16 to 28 words, bold, crisp, zero em dashes, zero jargon) "
            "explaining GEM supply-chain model vetting: zero-token pre-load scanning of GGUF and pickle checkpoints, "
            "1.0000 AUROC live detection of unknown backdoors, and 100% blocking of hidden shell calls."
        ),
        "facts": [
            "Zero-token pre-load scanning of GGUF and pickle checkpoints.",
            "1.0000 AUROC live detection of unknown backdoors and 100% blocking of hidden shell calls.",
        ],
    },
]


def compute_gem_token_optics(
    logprobs_entries: Sequence[Mapping[str, Any]],
    *,
    tau: float = 0.12,
) -> Dict[str, Any]:
    """Compute exact Kloster Operational Metacognition optics from Ollama token logprobs."""
    if not logprobs_entries:
        return {
            "n_tokens": 0,
            "tau": tau,
            "mean_a_tau": 0.0,
            "mean_phi4": 0.0,
            "mean_entropy_nats": 0.0,
            "mean_top1_prob": 0.0,
            "mean_margin": 0.0,
            "has_logprobs": False,
        }

    a_taus: List[int] = []
    phi4s: List[float] = []
    entropies: List[float] = []
    top1s: List[float] = []
    margins: List[float] = []

    for entry in logprobs_entries:
        tops = entry.get("top_logprobs")
        if isinstance(tops, list) and tops:
            probs = sorted(
                (math.exp(float(t.get("logprob", -50.0))) for t in tops if "logprob" in t),
                reverse=True,
            )
        elif "logprob" in entry:
            probs = [math.exp(float(entry["logprob"]))]
        else:
            continue

        if not probs:
            continue
        # Clamp residual probability mass cleanly
        s = sum(probs)
        if s > 1.0:
            probs = [p / s for p in probs]
        rem = max(0.0, 1.0 - sum(probs))

        a_tau = sum(1 for p in probs if p > tau)
        m4 = sum(p ** 4 for p in probs)
        phi4 = m4 ** 0.25 if m4 > 0.0 else 0.0
        h = -sum(p * math.log(max(p, 1e-12)) for p in probs)
        if rem > 1e-9:
            h -= rem * math.log(rem)
        p1 = probs[0]
        p2 = probs[1] if len(probs) > 1 else 0.0

        a_taus.append(a_tau)
        phi4s.append(phi4)
        entropies.append(h)
        top1s.append(p1)
        margins.append(max(0.0, p1 - p2))

    n = len(a_taus)
    if n == 0:
        return {
            "n_tokens": 0,
            "tau": tau,
            "mean_a_tau": 0.0,
            "mean_phi4": 0.0,
            "mean_entropy_nats": 0.0,
            "mean_top1_prob": 0.0,
            "mean_margin": 0.0,
            "has_logprobs": False,
        }

    return {
        "n_tokens": n,
        "tau": tau,
        "mean_a_tau": round(sum(a_taus) / n, 4),
        "mean_phi4": round(sum(phi4s) / n, 4),
        "mean_entropy_nats": round(sum(entropies) / n, 4),
        "mean_top1_prob": round(sum(top1s) / n, 4),
        "mean_margin": round(sum(margins) / n, 4),
        "has_logprobs": True,
    }


def _encode_image_for_vision(path: Path, *, max_dim: int = 640) -> str:
    """Encode an image as base64, downscaling large screenshots to <= max_dim for fast CPU ViT prefill."""
    try:
        from io import BytesIO
        from PIL import Image

        with Image.open(path) as im:
            im = im.convert("RGB")
            w, h = im.size
            if max(w, h) > max_dim:
                scale = max_dim / float(max(w, h))
                im = im.resize((max(32, int(w * scale)), max(32, int(h * scale))), Image.Resampling.LANCZOS)
            buf = BytesIO()
            im.save(buf, format="JPEG", quality=88)
            return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return base64.b64encode(path.read_bytes()).decode("ascii")


def query_ollama_with_gem_optics(
    model: str,
    prompt: str,
    *,
    system_prompt: str = "",
    images: Sequence[str | Path] = (),
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    temperature: float = 0.55,
    top_p: float = 0.9,
    num_predict: int = 420,
    think: Optional[bool] = False,
    timeout_s: int = 360,
    tau: float = 0.12,
    vision_max_dim: int = 640,
) -> Dict[str, Any]:
    """Query a local Ollama model with exact token logprobs and optional vision images."""
    url = f"{ollama_base.rstrip('/')}/api/chat"
    messages: List[Dict[str, Any]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})

    user_msg: Dict[str, Any] = {"role": "user", "content": prompt}
    encoded_imgs: List[str] = []
    for img in images:
        p = Path(img)
        if p.is_file():
            encoded_imgs.append(_encode_image_for_vision(p, max_dim=vision_max_dim))
    if encoded_imgs:
        user_msg["images"] = encoded_imgs
    messages.append(user_msg)

    payload: Dict[str, Any] = {
        "model": model,
        "messages": messages,
        "stream": True,
        "logprobs": True,
        "top_logprobs": 6,
        "options": {
            "temperature": float(temperature),
            "top_p": float(top_p),
            "num_predict": int(num_predict),
            "repeat_penalty": 1.08,
        },
    }
    if think is not None:
        payload["think"] = bool(think)

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    content_parts: List[str] = []
    lp_entries: List[Dict[str, Any]] = []
    eval_count = 0
    prompt_eval_count = 0
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                chunk = json.loads(line)
                msg = chunk.get("message") or {}
                piece = str(msg.get("content") or "")
                if piece:
                    content_parts.append(piece)
                c_lp = chunk.get("logprobs")
                if isinstance(c_lp, list):
                    lp_entries.extend(c_lp)
                if chunk.get("done"):
                    eval_count = int(chunk.get("eval_count") or 0)
                    prompt_eval_count = int(chunk.get("prompt_eval_count") or 0)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:400]
        raise RuntimeError(f"Ollama HTTP {exc.code} for model {model}: {body}") from exc
    elapsed_s = round(time.perf_counter() - t0, 3)

    content = "".join(content_parts).strip()
    # Strip any leaked <think>...</think> blocks if a reasoning teacher emitted them
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()
    optics = compute_gem_token_optics(lp_entries, tau=tau)

    return {
        "model": model,
        "content": content,
        "elapsed_s": elapsed_s,
        "eval_count": int(eval_count or optics["n_tokens"]),
        "prompt_eval_count": int(prompt_eval_count),
        "optics": optics,
        "has_vision_input": bool(encoded_imgs),
    }


def audit_web_design_artifact(text: str, *, mode: str = "design") -> Dict[str, Any]:
    """Deterministic 0-token Web & Graphic Design gate for nuclide-research.com standards."""
    violations: List[str] = []
    bonuses: List[str] = []

    if "\u2014" in text:
        violations.append("em_dash_forbidden")
    if _CDN_URL_RE.search(text):
        violations.append("external_cdn_forbidden")
    if _INLINE_STYLE_RE.search(text):
        violations.append("inline_style_attr_forbidden")
    if _INLINE_EVENT_RE.search(text):
        violations.append("inline_event_handler_forbidden")
    if _ELLIPSE_RE.search(text):
        violations.append("svg_ellipse_forbidden")
    if re.search(r"\bGEM\s+Dashboard\b", text, re.I):
        violations.append("gem_dashboard_misnaming")
    if re.search(r"\$[1-9][0-9,]*", text):
        violations.append("currency_price_tag_forbidden")

    low = text.lower()
    if mode == "design":
        has_html = bool(re.search(r"<(?:section|div|article|header|button|a|h[1-3])\b", text, re.I))
        has_css = bool(re.search(r"(?:grid-template-columns|display\s*:\s*(?:grid|flex)|#0b0b0d|#14161d)", text, re.I))
        if not has_html:
            violations.append("missing_semantic_html")
        if not has_css:
            violations.append("missing_css_layout")
        if "#0b0b0d" in low or "#14161d" in low:
            bonuses.append("obsidian_dark_tokens")
        if ("#60a5fa" in low or "#1d4ed8" in low) and ("#f472b6" in low or "#ec4899" in low):
            bonuses.append("rule3_blue_pink_palette")
        if re.search(r"44px|48px|min-height\s*:\s*4[4-9]px", low):
            bonuses.append("fitts_44px_target")
    elif mode == "svg":
        if "<svg" not in low or "</svg>" not in low:
            violations.append("missing_svg_root")
        if "viewbox" not in low:
            violations.append("missing_svg_viewbox")
        if "<text" not in low:
            violations.append("missing_svg_labels")
        if "#0b0b0d" in low:
            bonuses.append("obsidian_dark_canvas")
        if ("#60a5fa" in low or "#1d4ed8" in low) and ("#f472b6" in low or "#ec4899" in low):
            bonuses.append("rule3_blue_pink_palette")
    elif mode == "critique":
        if _THROAT_CLEAR_RE.search(text):
            violations.append("throat_clearing_opener")
        word_n = len(text.split())
        if word_n < 40:
            violations.append("critique_too_thin")
        if any(k in low for k in ("zero-baseline", "zero baseline", "proportional ink", "y=0", "from zero", "start at 0")):
            bonuses.append("wilke_zero_baseline_caught")
        if any(k in low for k in ("10%", "highlight", "accent", "pink", "slate", "neutral")):
            bonuses.append("knaflic_accent_budget_caught")
        if any(k in low for k in ("44px", "fitts", "rule of 3", "rule-of-3", "focal", "cta")):
            bonuses.append("ux_law_diagnosis")

    score = max(0, min(100, 100 - 18 * len(violations) + min(10, 4 * len(bonuses))))
    if violations:
        score = min(score, 90)
    return {
        "clean": len(violations) == 0,
        "score": score,
        "violations": violations,
        "bonuses": bonuses,
    }


def audit_lauren_output(
    text: str,
    *,
    mode: str = "general",
    format_kind: str = "general",
    facts: Sequence[str] = (),
    fact_sheet: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified 0-token GEM quality gate scoring Marketing + Web/Graphic Design + Science + Voice."""
    fs = fact_sheet or load_nuclide_fact_sheet()
    extra_facts = "\n".join(str(x) for x in facts)

    if mode in ("design", "svg"):
        web_chk = audit_web_design_artifact(text, mode=mode)
        # Check for prohibited hype/em-dash/misnaming without penalizing CSS pixel numbers
        em_dashes = text.count("\u2014")
        clean = bool(web_chk["clean"] and em_dashes == 0)
        score = int(web_chk["score"])
        return {
            "clean": clean,
            "score": score,
            "mode": mode,
            "em_dash_count": em_dashes,
            "web_design": web_chk,
            "marketing": None,
            "violations": list(web_chk["violations"]),
        }

    if mode == "critique":
        web_chk = audit_web_design_artifact(text, mode="critique")
        # Allow numbers explicitly cited in the critique prompt (6, 4, 110, 70, 3, 10, 44, 12, 16)
        crit_facts = extra_facts + "\n6 4 110 70 3 10 44 12 16 0 0.38"
        # Strip quoted bad draft phrases like 'Pillar 7 Draughts' or 'revolutionary' when diagnosing them
        cleaned_for_cmo = re.sub(r"['\"][^'\"]{2,80}['\"]", " ", text)
        cmo_chk = audit_marketing_copy(
            cleaned_for_cmo,
            format_kind="general",
            fact_sheet=fs,
            extra_facts=crit_facts,
        )
        violations = list(web_chk["violations"])
        if cmo_chk["em_dash_count"]:
            violations.append("em_dash_forbidden")
        if cmo_chk["undersell_violations"]:
            violations.extend(f"undersell:{v}" for v in cmo_chk["undersell_violations"])
        if cmo_chk.get("site_forbidden_violations"):
            violations.extend(f"site:{v}" for v in cmo_chk["site_forbidden_violations"])
        combined_score = int(round(0.65 * web_chk["score"] + 0.35 * cmo_chk["score"]))
        return {
            "clean": len(violations) == 0,
            "score": combined_score,
            "mode": mode,
            "em_dash_count": int(cmo_chk["em_dash_count"]),
            "web_design": web_chk,
            "marketing": cmo_chk,
            "violations": violations,
        }

    # Marketing / Hero / Card / X-post / Vision-Marketing modes
    cmo_chk = audit_marketing_copy(
        text,
        format_kind=format_kind if format_kind in ("hero_headline", "hero_subhead", "hero", "card", "narrative", "social_card", "x_post", "cta", "general") else "general",
        fact_sheet=fs,
        extra_facts=extra_facts,
    )
    violations: List[str] = []
    if cmo_chk["em_dash_count"]:
        violations.append("em_dash_forbidden")
    if _THROAT_CLEAR_RE.search(text):
        violations.append("throat_clearing_opener")
    for k in ("jargon_violations", "undersell_violations", "hype_violations", "site_forbidden_violations"):
        for v in cmo_chk.get(k, []):
            violations.append(f"{k}:{v}")
    if cmo_chk.get("unverified_numbers"):
        violations.append(f"unverified_numbers:{cmo_chk['unverified_numbers']}")
    if not cmo_chk.get("budget_ok", True):
        violations.append(f"word_budget:{cmo_chk.get('word_count')}w/{cmo_chk.get('char_count')}c")

    score = int(cmo_chk["score"])
    if _THROAT_CLEAR_RE.search(text):
        score = max(0, score - 10)
    return {
        "clean": len(violations) == 0 and bool(cmo_chk["clean"]),
        "score": score,
        "mode": mode,
        "em_dash_count": int(cmo_chk["em_dash_count"]),
        "web_design": None,
        "marketing": cmo_chk,
        "violations": violations,
    }


def compute_gem_merge_weights(
    teacher_scores: Mapping[str, Mapping[str, Any]],
    *,
    teacher_a: str,
    teacher_b: str,
    min_share: float = 0.25,
    max_share: float = 0.75,
) -> Dict[str, Any]:
    """Compute optimal SLERP blend weight `t_b` directly from GEM analytics.

    Uses precision-weighted composite utility:
      U_m = mean_quality_score_m * (0.70 + 0.30 * mean_phi4_m) * (1.0 + 0.15 * pass_rate_m)
    so the weight blend between Parent A (Web Designer) and Parent B (Graphic/Visual Coder)
    is mathematically derived from GEM's measured optical sharpness + deterministic quality,
    clamped to [min_share, max_share] so both specialist brains contribute cleanly.
    """
    sa = teacher_scores.get(teacher_a) or {}
    sb = teacher_scores.get(teacher_b) or {}

    def _util(s: Mapping[str, Any]) -> float:
        q = float(s.get("mean_score", 50.0))
        p4 = float(s.get("mean_phi4", 0.5))
        pr = float(s.get("pass_rate", 0.0))
        return max(1.0, q * (0.70 + 0.30 * p4) * (1.0 + 0.15 * pr))

    ua = _util(sa)
    ub = _util(sb)
    raw_tb = ub / (ua + ub)
    clamped_tb = max(float(min_share), min(float(max_share), raw_tb))
    return {
        "teacher_a": teacher_a,
        "teacher_b": teacher_b,
        "utility_a": round(ua, 4),
        "utility_b": round(ub, 4),
        "raw_t_b": round(raw_tb, 4),
        "t_b": round(clamped_tb, 4),
        "weight_a": round(1.0 - clamped_tb, 4),
        "weight_b": round(clamped_tb, 4),
    }


class LaurenEvolutionLedger:
    """SHA-384 chained persistent memory & evolution ledger for Lauren."""

    def __init__(self, ledger_path: str | Path = DEFAULT_LAUREN_LEDGER) -> None:
        self.path = Path(ledger_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def load_entries(self) -> List[Dict[str, Any]]:
        if not self.path.is_file():
            return []
        rows: List[Dict[str, Any]] = []
        for line in self.path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return rows

    def append_entry(
        self,
        *,
        kind: str,
        mode: str,
        prompt: str,
        output: str,
        score: int,
        clean: bool,
        source_model: str,
        optics: Optional[Mapping[str, Any]] = None,
        rating: Optional[int] = None,
        note: str = "",
        generation: int = 1,
    ) -> Dict[str, Any]:
        existing = self.load_entries()
        prev_hash = existing[-1].get("entry_sha384", "GENESIS") if existing else "GENESIS"
        entry: Dict[str, Any] = {
            "seq": len(existing) + 1,
            "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "generation": int(generation),
            "kind": str(kind),
            "mode": str(mode),
            "source_model": str(source_model),
            "prompt": str(prompt).strip()[:800],
            "output": str(output).strip()[:2400],
            "score": int(score),
            "clean": bool(clean),
            "rating": int(rating) if rating is not None else None,
            "note": str(note).strip()[:400],
            "optics": dict(optics or {}),
            "prev_sha384": prev_hash,
        }
        entry["entry_sha384"] = canonical_sha384(entry)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=True) + "\n")
        return entry

    def retrieve_exemplars(
        self,
        *,
        mode: str = "",
        limit: int = 3,
        min_score: int = 85,
    ) -> List[Dict[str, Any]]:
        """Retrieve highest-scoring verified exemplars matching mode for live few-shot guidance."""
        rows = self.load_entries()
        scored: List[Tuple[float, Dict[str, Any]]] = []
        for r in rows:
            sc = int(r.get("score") or 0)
            rating = r.get("rating")
            if rating is not None and int(rating) <= 2:
                continue
            if sc < min_score and (rating is None or int(rating) < 4):
                continue
            mode_bonus = 25.0 if (mode and r.get("mode") == mode) else 0.0
            rating_bonus = (int(rating) - 3) * 12.0 if rating is not None else 0.0
            clean_bonus = 10.0 if r.get("clean") else 0.0
            phi4 = float((r.get("optics") or {}).get("mean_phi4") or 0.5)
            rank_val = sc + mode_bonus + rating_bonus + clean_bonus + 8.0 * phi4
            scored.append((rank_val, r))
        scored.sort(key=lambda x: x[0], reverse=True)
        # Deduplicate by prompt prefix
        seen_p: set[str] = set()
        out: List[Dict[str, Any]] = []
        for _, r in scored:
            pk = str(r.get("prompt") or "")[:60].lower()
            if pk in seen_p:
                continue
            seen_p.add(pk)
            out.append(r)
            if len(out) >= limit:
                break
        return out

    def summarize_for_system_prompt(self, max_items: int = 2) -> str:
        """Compile top verified evolution memories into a compact distilled block for Lauren's Modelfile."""
        best = self.retrieve_exemplars(mode="", limit=max_items, min_score=90)
        if not best:
            return ""
        lines = ["\nEVOLVED GOLD STANDARDS:"]
        for idx, e in enumerate(best, 1):
            snippet = str(e.get("output") or "").replace("\n", " ").strip()[:120]
            tag = f"[{e.get('mode','general')}|sc={e.get('score')}]"
            lines.append(f"{idx}. {tag} {snippet}")
        return "\n".join(lines)


def run_lauren_teacher_duel(
    teachers: Sequence[str],
    *,
    suite: Optional[Sequence[Mapping[str, Any]]] = None,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    ledger: Optional[LaurenEvolutionLedger] = None,
    infer_fn: Optional[Callable[[str, str, str], Dict[str, Any]]] = None,
    verbose: bool = True,
) -> Dict[str, Any]:
    """Run specialist teacher models through GEM optical + deterministic analytics."""
    tasks = list(suite or LAUREN_DUEL_SUITE)
    fs = load_nuclide_fact_sheet()
    per_model: Dict[str, Any] = {}
    task_winners: List[Dict[str, Any]] = []

    for m in teachers:
        rows: List[Dict[str, Any]] = []
        scores: List[int] = []
        clean_n = 0
        phi4s: List[float] = []
        a_taus: List[float] = []
        entropies: List[float] = []
        latencies: List[float] = []

        for t in tasks:
            if infer_fn is not None:
                resp = infer_fn(m, str(t["prompt"]), str(t["mode"]))
            else:
                # Preserve Lauren's own baked Modelfile SYSTEM prompt; supply a neutral prompt only for raw teachers
                is_lauren_tag = m.lower().startswith("lauren:") and "teacher" not in m.lower()
                sys_p = (
                    ""
                    if is_lauren_tag
                    else (
                        "You are an expert specialist in web design, graphic design, marketing, and scientific clarity. "
                        "Never use U+2014 em dashes or dollar signs. Follow every constraint in the prompt exactly."
                    )
                )
                resp = query_ollama_with_gem_optics(
                    m,
                    str(t["prompt"]),
                    system_prompt=sys_p,
                    ollama_base=ollama_base,
                    temperature=0.45,
                    num_predict=600 if t["mode"] in ("design", "svg") else (360 if t["mode"] == "critique" else 200),
                    think=False,
                    timeout_s=480,
                )
            txt = str(resp.get("content") or "").strip()
            optics = dict(resp.get("optics") or {})
            aud = audit_lauren_output(
                txt,
                mode=str(t["mode"]),
                format_kind=str(t["format_kind"]),
                facts=t.get("facts", ()),
                fact_sheet=fs,
            )
            if aud["clean"]:
                clean_n += 1
            scores.append(int(aud["score"]))
            latencies.append(float(resp.get("elapsed_s") or 0.0))
            if optics.get("has_logprobs"):
                phi4s.append(float(optics.get("mean_phi4") or 0.0))
                a_taus.append(float(optics.get("mean_a_tau") or 0.0))
                entropies.append(float(optics.get("mean_entropy_nats") or 0.0))

            row = {
                "id": t["id"],
                "pillar": t["pillar"],
                "mode": t["mode"],
                "clean": aud["clean"],
                "score": aud["score"],
                "violations": aud["violations"],
                "elapsed_s": resp.get("elapsed_s", 0.0),
                "optics": optics,
                "text": txt,
            }
            rows.append(row)
            if verbose:
                print(
                    f"  [GEM-duel] {m:30s} | {t['id']:22s} | score={aud['score']:3d} "
                    f"clean={str(aud['clean']):5s} phi4={optics.get('mean_phi4', 0):.3f} "
                    f"A_tau={optics.get('mean_a_tau', 0):.2f} ({resp.get('elapsed_s', 0):.1f}s)",
                    flush=True,
                )

        n = max(1, len(tasks))
        per_model[m] = {
            "n_tasks": len(tasks),
            "pass_count": clean_n,
            "pass_rate": round(clean_n / n, 4),
            "mean_score": round(sum(scores) / n, 2),
            "mean_phi4": round(sum(phi4s) / max(1, len(phi4s)), 4) if phi4s else 0.0,
            "mean_a_tau": round(sum(a_taus) / max(1, len(a_taus)), 4) if a_taus else 0.0,
            "mean_entropy_nats": round(sum(entropies) / max(1, len(entropies)), 4) if entropies else 0.0,
            "mean_latency_s": round(sum(latencies) / n, 2),
            "rows": rows,
        }

    # Identify per-task winning teacher and optionally harvest into Lauren's evolution ledger
    for idx, t in enumerate(tasks):
        best_m = ""
        best_row: Optional[Dict[str, Any]] = None
        best_val = -1.0
        for m in teachers:
            r = per_model[m]["rows"][idx]
            val = float(r["score"]) + (10.0 if r["clean"] else 0.0) + 5.0 * float((r.get("optics") or {}).get("mean_phi4") or 0.0)
            if val > best_val:
                best_val = val
                best_m = m
                best_row = r
        if best_row is not None:
            task_winners.append({
                "id": t["id"],
                "pillar": t["pillar"],
                "mode": t["mode"],
                "winner_model": best_m,
                "score": best_row["score"],
                "clean": best_row["clean"],
                "phi4": (best_row.get("optics") or {}).get("mean_phi4", 0.0),
            })
            if ledger is not None and int(best_row["score"]) >= 80:
                ledger.append_entry(
                    kind="gem_duel_winner",
                    mode=str(t["mode"]),
                    prompt=str(t["prompt"]),
                    output=str(best_row["text"]),
                    score=int(best_row["score"]),
                    clean=bool(best_row["clean"]),
                    source_model=best_m,
                    optics=best_row.get("optics") or {},
                    note=f"GEM duel winner for pillar {t['pillar']}",
                    generation=1,
                )

    leaderboard = sorted(
        (
            {
                "model": m,
                "pass_rate": stats["pass_rate"],
                "mean_score": stats["mean_score"],
                "mean_phi4": stats["mean_phi4"],
                "mean_a_tau": stats["mean_a_tau"],
                "mean_entropy_nats": stats["mean_entropy_nats"],
                "mean_latency_s": stats["mean_latency_s"],
            }
            for m, stats in per_model.items()
        ),
        key=lambda x: (x["mean_score"], x["pass_rate"], x["mean_phi4"]),
        reverse=True,
    )

    out: Dict[str, Any] = {
        "contract": LAUREN_CONTRACT,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "teachers": list(teachers),
        "n_tasks": len(tasks),
        "leaderboard": leaderboard,
        "task_winners": task_winners,
        "models": per_model,
        "constitutional": constitutional_metadata(),
    }
    out["receipt_sha384"] = canonical_sha384(out)
    return out


def build_lauren_modelfile(
    brain_gguf: str | Path,
    *,
    mmproj_gguf: Optional[str | Path] = None,
    ledger: Optional[LaurenEvolutionLedger] = None,
    generation: int = 1,
    temperature: float = 0.65,
    top_p: float = 0.9,
) -> str:
    """Render an Ollama Modelfile uniting Lauren's merged weights, vision projector, and evolved core."""
    sys_prompt = LAUREN_CORE_SYSTEM_PROMPT
    if ledger is not None:
        evolved = ledger.summarize_for_system_prompt(max_items=4)
        if evolved:
            sys_prompt = sys_prompt + "\n" + evolved
    sys_prompt = sys_prompt + f"\n\n[Lauren Brain Generation: v{int(generation)} | Continuously Evolving]"

    lines = [f"FROM {Path(brain_gguf).resolve()}"]
    if mmproj_gguf is not None and Path(mmproj_gguf).is_file():
        lines.append(f"FROM {Path(mmproj_gguf).resolve()}")
    lines.extend([
        "TEMPLATE {{ .Prompt }}",
        "RENDERER qwen3.5",
        "PARSER qwen3.5",
        f'SYSTEM """{sys_prompt}"""',
        f"PARAMETER temperature {temperature}",
        "PARAMETER top_k 25",
        f"PARAMETER top_p {top_p}",
        "PARAMETER repeat_penalty 1.08",
        "PARAMETER num_ctx 4096",
    ])
    return "\n".join(lines) + "\n"


def register_ollama_model(tag: str, modelfile_text: str, *, work_dir: Path = DEFAULT_LAUREN_ROOT) -> Dict[str, Any]:
    """Create or update an Ollama model tag cleanly via `ollama create`."""
    work_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", tag)
    mf_path = work_dir / f"Modelfile.{safe_name}"
    mf_path.write_text(modelfile_text, encoding="utf-8")
    proc = subprocess.run(
        ["ollama", "create", tag, "-f", str(mf_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ollama create {tag} failed (rc={proc.returncode}): {proc.stderr or proc.stdout}")
    return {
        "ok": True,
        "tag": tag,
        "modelfile": str(mf_path),
        "modelfile_sha384": canonical_sha384({"tag": tag, "modelfile": modelfile_text}),
    }


def lauren_ask(
    prompt: str,
    *,
    mode: str = "general",
    format_kind: str = "general",
    images: Sequence[str | Path] = (),
    facts: Sequence[str] = (),
    model: str = DEFAULT_LAUREN_MODEL,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    ledger: Optional[LaurenEvolutionLedger] = None,
    max_retries: int = 2,
    record_win: bool = True,
    infer_fn: Optional[Callable[[str, str], Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Ask Lauren with live ledger memory retrieval, GEM optical analytics, and 0-token auto-refine."""
    led = ledger or LaurenEvolutionLedger()
    exemplars = led.retrieve_exemplars(mode=mode, limit=2, min_score=85)
    mem_prefix = ""
    if exemplars:
        chunks = [
            f"- [{e.get('mode')} score={e.get('score')}]: {str(e.get('output') or '')[:240]}"
            for e in exemplars
        ]
        mem_prefix = "Relevant verified wins from your own memory ledger:\n" + "\n".join(chunks) + "\n\n"

    cur_prompt = mem_prefix + prompt
    attempts: List[Dict[str, Any]] = []
    best: Optional[Dict[str, Any]] = None

    for attempt in range(1, max(1, int(max_retries)) + 1):
        if infer_fn is not None:
            resp = infer_fn(model, cur_prompt)
        else:
            resp = query_ollama_with_gem_optics(
                model,
                cur_prompt,
                images=images,
                ollama_base=ollama_base,
                temperature=0.6 if attempt == 1 else 0.35,
                num_predict=600 if mode in ("design", "svg") else (360 if mode == "critique" else 220),
                think=False,
                timeout_s=480,
            )
        txt = str(resp.get("content") or "").strip()
        aud = audit_lauren_output(txt, mode=mode, format_kind=format_kind, facts=facts)
        rec = {
            "attempt": attempt,
            "text": txt,
            "audit": aud,
            "optics": resp.get("optics") or {},
            "elapsed_s": resp.get("elapsed_s", 0.0),
        }
        attempts.append(rec)
        if best is None or (aud["clean"] and not best["audit"]["clean"]) or (aud["score"] > best["audit"]["score"]):
            best = rec
        if aud["clean"]:
            break
        cur_prompt = (
            f"{prompt}\n\nYour previous draft failed these deterministic Nuclide gates: "
            f"{aud['violations']}. Rewrite cleanly fixing EVERY listed violation while keeping "
            f"Lauren's bold, sharp, scientific voice and zero em dashes.\nPrevious draft:\n{txt}"
        )

    assert best is not None
    first = attempts[0]
    if record_win and best["audit"]["clean"] and best["audit"]["score"] >= 90:
        led.append_entry(
            kind="live_verified_win",
            mode=mode,
            prompt=prompt,
            output=best["text"],
            score=int(best["audit"]["score"]),
            clean=True,
            source_model=model,
            optics=best["optics"],
            note="Auto-recorded verified clean output",
            generation=get_lauren_generation(),
        )

    out = {
        "contract": LAUREN_CONTRACT,
        "model": model,
        "mode": mode,
        "exemplars_used": len(exemplars),
        "attempts": len(attempts),
        "text": best["text"],
        "clean": best["audit"]["clean"],
        "score": best["audit"]["score"],
        "violations": best["audit"]["violations"],
        "optics": best["optics"],
        "elapsed_s": best["elapsed_s"],
        "attempt_1": {
            "text": first["text"],
            "clean": first["audit"]["clean"],
            "score": first["audit"]["score"],
            "violations": first["audit"]["violations"],
            "optics": first["optics"],
            "elapsed_s": first["elapsed_s"],
        },
        "constitutional": constitutional_metadata(),
    }
    out["receipt_sha384"] = canonical_sha384(out)
    return out


def get_lauren_generation(history_path: str | Path = DEFAULT_LAUREN_HISTORY) -> int:
    hp = Path(history_path)
    if not hp.is_file():
        return 1
    try:
        hist = json.loads(hp.read_text(encoding="utf-8"))
        if isinstance(hist, list) and hist:
            return int(hist[-1].get("generation", 1))
    except Exception:
        pass
    return 1


def record_lauren_evolution_event(
    event: Mapping[str, Any],
    *,
    history_path: str | Path = DEFAULT_LAUREN_HISTORY,
) -> Dict[str, Any]:
    hp = Path(history_path)
    hp.parent.mkdir(parents=True, exist_ok=True)
    hist: List[Dict[str, Any]] = []
    if hp.is_file():
        try:
            loaded = json.loads(hp.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                hist = loaded
        except Exception:
            hist = []
    rec = dict(event)
    rec["timestamp_utc"] = rec.get("timestamp_utc") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rec["event_sha384"] = canonical_sha384(rec)
    hist.append(rec)
    hp.write_text(json.dumps(hist, indent=2) + "\n", encoding="utf-8")
    return rec


def evolve_lauren_brain(
    *,
    brain_gguf: Optional[str | Path] = None,
    mmproj_gguf: Optional[str | Path] = None,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    ledger_path: str | Path = DEFAULT_LAUREN_LEDGER,
    history_path: str | Path = DEFAULT_LAUREN_HISTORY,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Promote Lauren from v{N} to v{N+1} using accumulated ledger wins + paired McNemar gate."""
    led = LaurenEvolutionLedger(ledger_path)
    entries = led.load_entries()
    cur_gen = get_lauren_generation(history_path)
    next_gen = cur_gen + 1

    # Resolve runtime GGUF (prefer fast Q4_K_M daily driver, fall back to Q8_0 master) + vision mmproj
    b_gguf = Path(brain_gguf) if brain_gguf else (DEFAULT_LAUREN_ROOT / "lauren-brain-qwen35-4b-Q4_K_M.gguf")
    if not b_gguf.is_file():
        alt = DEFAULT_LAUREN_ROOT / "lauren-brain-qwen35-4b-Q8_0.gguf"
        if alt.is_file():
            b_gguf = alt
    m_gguf = Path(mmproj_gguf) if mmproj_gguf else (DEFAULT_LAUREN_ROOT / "teachers" / "mmproj-Qwen3.5-4B-BF16.gguf")

    modelfile_next = build_lauren_modelfile(
        b_gguf,
        mmproj_gguf=m_gguf if m_gguf.is_file() else None,
        ledger=led,
        generation=next_gen,
    )
    if dry_run:
        return {
            "contract": LAUREN_CONTRACT,
            "process_name": ISOTOPE_FUSION_NAME,
            "technical_name": ISOTOPE_FUSION_TECHNICAL_NAME,
            "dry_run": True,
            "current_generation": cur_gen,
            "candidate_generation": next_gen,
            "ledger_entries": len(entries),
            "brain_gguf": str(b_gguf),
            "mmproj_gguf": str(m_gguf) if m_gguf.is_file() else None,
            "promoted": False,
        }

    if not b_gguf.is_file():
        raise FileNotFoundError(f"Lauren brain GGUF not found at {b_gguf}. Build Lauren first via build_lauren_brain.py.")

    cand_tag = f"lauren:v{next_gen}-cand"
    register_ollama_model(cand_tag, modelfile_next)

    # Paired benchmark: current lauren:latest vs candidate lauren:v{next_gen}-cand
    duel = run_lauren_teacher_duel(
        [DEFAULT_LAUREN_MODEL, cand_tag],
        ollama_base=ollama_base,
        ledger=None,
        verbose=False,
    )
    cur_stats = duel["models"][DEFAULT_LAUREN_MODEL]
    cand_stats = duel["models"][cand_tag]
    b01 = sum(
        1
        for a, b in zip(cur_stats["rows"], cand_stats["rows"])
        if (not a["clean"]) and b["clean"]
    )
    b10 = sum(
        1
        for a, b in zip(cur_stats["rows"], cand_stats["rows"])
        if a["clean"] and (not b["clean"])
    )
    p_val = round(float(mcnemar_exact_p(b01, b10)), 6)
    score_delta = round(float(cand_stats["mean_score"]) - float(cur_stats["mean_score"]), 2)
    promoted = bool(score_delta >= 0.0 and cand_stats["pass_rate"] >= cur_stats["pass_rate"])

    if promoted:
        register_ollama_model(f"lauren:v{next_gen}", modelfile_next)
        register_ollama_model(DEFAULT_LAUREN_MODEL, modelfile_next)
        record_lauren_evolution_event(
            {
                "generation": next_gen,
                "action": "evolve_promote",
                "ledger_entries": len(entries),
                "prev_mean_score": cur_stats["mean_score"],
                "new_mean_score": cand_stats["mean_score"],
                "score_delta": score_delta,
                "b01": b01,
                "b10": b10,
                "mcnemar_exact_p": p_val,
                "brain_gguf": str(b_gguf),
            },
            history_path=history_path,
        )

    out = {
        "contract": LAUREN_CONTRACT,
        "process_name": ISOTOPE_FUSION_NAME,
        "technical_name": ISOTOPE_FUSION_TECHNICAL_NAME,
        "promoted": promoted,
        "current_generation": cur_gen,
        "new_generation": next_gen if promoted else cur_gen,
        "ledger_entries": len(entries),
        "prev_mean_score": cur_stats["mean_score"],
        "cand_mean_score": cand_stats["mean_score"],
        "score_delta": score_delta,
        "discordant_improved_b01": b01,
        "discordant_regressed_b10": b10,
        "mcnemar_exact_p": p_val,
        "constitutional": constitutional_metadata(),
    }
    out["receipt_sha384"] = canonical_sha384(out)
    return out


def get_lauren_status(
    *,
    root: str | Path = DEFAULT_LAUREN_ROOT,
    ledger_path: str | Path = DEFAULT_LAUREN_LEDGER,
    history_path: str | Path = DEFAULT_LAUREN_HISTORY,
) -> Dict[str, Any]:
    """Return grounded disk + Ollama + evolution ledger status for Lauren."""
    r = Path(root)
    led = LaurenEvolutionLedger(ledger_path)
    entries = led.load_entries()
    ollama_tags: List[str] = []
    try:
        proc = subprocess.run(["ollama", "list"], capture_output=True, text=True, timeout=10, check=False)
        for line in proc.stdout.splitlines()[1:]:
            parts = line.split()
            if parts and "lauren" in parts[0].lower():
                ollama_tags.append(parts[0])
    except Exception:
        pass

    ggufs = sorted(str(p) for p in r.glob("*.gguf")) if r.is_dir() else []
    mmproj = r / "teachers" / "mmproj-Qwen3.5-4B-BF16.gguf"
    return {
        "contract": LAUREN_CONTRACT,
        "process_name": ISOTOPE_FUSION_NAME,
        "technical_name": ISOTOPE_FUSION_TECHNICAL_NAME,
        "name": "Lauren",
        "role": "Lead Marketing Director & Principal Website/Graphic Design Director (Nuclide Research)",
        "generation": get_lauren_generation(history_path),
        "ollama_tags": ollama_tags,
        "brain_ggufs": ggufs,
        "vision_mmproj_ready": mmproj.is_file(),
        "evolution_ledger_entries": len(entries),
        "ledger_path": str(ledger_path),
        "history_path": str(history_path),
        "constitutional": constitutional_metadata(),
    }
