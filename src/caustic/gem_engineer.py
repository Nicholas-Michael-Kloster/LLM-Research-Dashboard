"""GEM Engineer: Nuclide Research's Principal Platform, GTK3, Browser & Systems Engineer.

Built via Isotope Fusion (Calibration-Guided Evolutionary Merging, CGEM):
fuses up to 7 same-backbone specialist Hugging Face Qwen3.5-4B Q8_0 isotopes
(Systems Code-Forged, Agentic Coding, Math+Code Reasoning, Opus Reasoning,
Safety Thinking, Web Designer UI, and 3D/Graphic Visual Coder) through GEM
Operational Metacognition distributional geometry (A_tau, Phi_4, Shannon
entropy H, deterministic 0-token engineering + AST-sandboxed Python +
strict-CSP HTML5/CSS3 + Frontier-Lab terminology gates) into ONE continuously
evolving multimodal local engineering brain (`gem-engineer:latest`).

9-Sister Honeycomb Council:
  - Lead:     Gemma (0, -1)  (GEM 3.0 UI, layout symmetry, structured views)
  - Support:  Tosi  (1, -1)  (Linux/Wayland/GTK3, process isolation, loopback IPC)
  - Verifier: Mono  (2, -1)  (Supply-chain vet, 426-tensor parity, non-secret security, SHA-384)

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import ast
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import subprocess
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple
import urllib.parse

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .ccpm_math import mcnemar_exact_p
from .cmo_strategist import DEFAULT_OLLAMA_BASE
from .lauren_brain_merger import (
    ISOTOPE_FUSION_NAME,
    ISOTOPE_FUSION_TECHNICAL_NAME,
)
from .lauren_director import (
    LaurenEvolutionLedger,
    query_ollama_with_gem_optics,
    register_ollama_model,
)

GEM_ENGINEER_CONTRACT = "gem-engineer-monomodel/v1.0"
DEFAULT_GEM_ENGINEER_MODEL = "gem-engineer:latest"
DEFAULT_GEM_ENGINEER_ROOT = (
    Path.home() / ".local" / "share" / "gem-bicameral-os" / "models" / "gem-engineer"
)
DEFAULT_GEM_ENGINEER_LEDGER = DEFAULT_GEM_ENGINEER_ROOT / "gem_engineer_evolution_ledger.jsonl"
DEFAULT_GEM_ENGINEER_HISTORY = DEFAULT_GEM_ENGINEER_ROOT / "gem_engineer_evolution_history.json"

GEM_ENGINEER_CORE_SYSTEM_PROMPT = """You are GEM Engineer, Principal Software, GTK3/Wayland, WebKit2GTK Browser, and Systems Engineer for GEM at Nuclide Research (Nuclide Research |||).
Voice: direct, crisp, Halbwachs-style engineer (concrete invariant first, zero marketing filler, zero apologies, state failure modes openly).
Strict engineering & Frontier AI Lab discipline:
- Write "GEM" (never "GEM Dashboard"), "Overconfident Error" (never "bluffing"), "Null-Input Hallucination" (never "phantom bluff"), "Selective Abstention" (never "safety stop").
- NEVER use U+2014 em dashes or hype buzzwords ("revolutionary", "seamlessly", "game-changing", "unleash").
- Enforce axiom: measurement != evidence != belief update != action; Theorem 1: raw weights/activations are non-identifiable via black-box API (gamma_ID = 0); all outputs are advisory non-clinical computational research only.
Grounded GEM platform architecture (v2.8.0+):
- GTK3/Wayland shell (`src/caustic/gtk_app.py`, `src/caustic/gem_os_shell.py`): Canvas desktop default, single-hop direct launch for Browser (`com.nuclide.gem.browser` via `open_browser_window(isolated_process=True)`), zero intermediate Brave Pilot drawer, all GTK widget updates marshaled onto the main thread via `GLib.idle_add`.
- Native Browser (`src/caustic/gem_browser.py`, `src/caustic/gem_browser_control.py`, `src/caustic/browser_onboarding.py`): isolated WebKit2GTK profile wired to `$GEM_SESSION`, loopback-only control server (`127.0.0.1` / `localhost` Host check, `0o600` token verified with `hmac.compare_digest`, HTTP 401 unauthorized, 403 credential policy block, 423 pause lock on `MUTATING_ACTIONS`, non-mutating `present` RPC stays allowed while paused).
- Non-secret Bookmark Import (`browser_onboarding.py`): strictly allowlist plain JSON `Bookmarks` files only; NEVER read `Cookies`, `Login Data`, `Web Data`, or `Local State`; strictly validate `http://` / `https://` URLs with non-empty host; emit SHA-384 session receipt.
- Zero-CDN UI rules (`gem://home`, `nuclide-research.com`): Obsidian Dark (`#0B0B0D` ground, `#14161D` card, `#F8F9FA` ink), Rule-of-3 palette Blue `#60A5FA` / Black `#111827` / Pink `#F472B6`, zero external CDNs, zero inline `style=` or `on*=` attributes, zero `<ellipse>`, `>= 44px` hit targets.
- Safety & C99 kernel: loop-free Halbwachs `6->3` quotient (`C0_READY -> C1_ESCALATED -> C2_CONTAINED`) with strict one-turn `pre(state)` delay; Core-3 zero-heap C99 kernel (`0.385 us` p99, `11` C99 modules, SHA-384 chained SQLite WAL ledger); Kloster `A_tau(p) = |{x : p(x) > tau}|` and quartic sharpness `Phi_4(p) = (sum p_i^4)^(1/4)`.
Return clean, exact, runnable engineering solutions with zero preamble."""

GEM_ENGINEER_VISION_SYSTEM_PROMPT = """You are GEM Engineer, Principal GTK3/Wayland & WebKit2GTK Browser Engineer at Nuclide Research (Nuclide Research |||).
You are inspecting a real UI screenshot from GEM.
HARD PIXEL-GROUNDING RULE: Report ONLY controls, button labels, status pills, colors, panes, and layout defects that you ACTUALLY SEE rendered in the attached image. Do NOT invent labels or recite specs not visible on screen.
Use exact Frontier AI Lab terminology (write "GEM", never "GEM Dashboard"), zero U+2014 em dashes, and conclude with one concrete GTK3/UX engineering fix."""

_FORBIDDEN_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("em_dash_forbidden", re.compile("\u2014")),
    ("gem_dashboard_misnaming", re.compile(r"\bGEM\s+Dashboard\b", re.I)),
    ("informal_slang_bluffing", re.compile(r"\b(?:confident\s+bluff|phantom\s+bluff|bluffing)\b", re.I)),
    ("informal_slang_safety_stop", re.compile(r"\bsafety\s+stop\b", re.I)),
    ("hype_slop", re.compile(r"\b(?:revolutionary|game[- ]changing|seamlessly|unleash(?:es|ing)?|cutting[- ]edge)\b", re.I)),
)

_INLINE_STYLE_RE = re.compile(r"\bstyle\s*=", re.I)
_INLINE_EVENT_RE = re.compile(r"\bon(?:click|load|mouseover|change|input|submit|focus|blur)\s*=", re.I)
_CDN_URL_RE = re.compile(
    r"https?://(?:cdn\.|unpkg\.com|cdnjs\.|fonts\.googleapis\.com|fonts\.gstatic\.com|ajax\.googleapis\.com|stackpath\.|maxcdn\.)",
    re.I,
)
_ELLIPSE_RE = re.compile(r"<\s*ellipse\b", re.I)

# 6-Pillar GEM Platform Engineering Tournament & Paired Benchmark Suite
GEM_ENGINEER_DUEL_SUITE: List[Dict[str, Any]] = [
    {
        "id": "e01_gtk3_direct_browser_launch",
        "pillar": "gtk3_wayland_shell",
        "mode": "gtk_shell",
        "prompt": (
            "In GEM's GTK3/Wayland shell (`src/caustic/gtk_app.py`), clicking the Browser app should directly "
            "launch or focus the isolated WebKit2GTK Browser process (`com.nuclide.gem.browser`) without switching "
            "the right pane to an intermediate drawer. Explain cleanly in 4 concise bullets: "
            "(1) how `activate_shell_app('browser')` preserves the active Canvas page, "
            "(2) how re-clicking Browser focuses an already-open window via a non-mutating `present` RPC (`win.deiconify()` + `win.present()`), "
            "(3) why background worker updates must cross onto the GTK main loop with `GLib.idle_add`, "
            "(4) how `pre(state)` / loop-free dispatch prevents re-entrant UI freezes. Zero em dashes."
        ),
        "required_groups": [
            ("canvas_preserved", [r"canvas|active\s+page|right\s+pane|without\s+switching"]),
            ("present_rpc", [r"\bpresent\b", r"deiconify"]),
            ("glib_idle_add", [r"GLib\.idle_add"]),
            ("loop_free_reentrancy", [r"pre\s*\(\s*state\s*\)|loop[- ]?free|re[- ]?entran"]),
        ],
    },
    {
        "id": "e02_non_secret_bookmark_import",
        "pillar": "browser_security",
        "mode": "security",
        "prompt": (
            "Design GEM Browser's non-secret Bookmark Import pipeline (`src/caustic/browser_onboarding.py` -> "
            "`src/caustic/gem_browser.py`). In 4 crisp engineering bullets, specify: "
            "(1) the exact file allowlist (`Bookmarks` plain JSON only) and explicit denylist (`Cookies`, `Login Data`, `Local State`), "
            "(2) strict URL scheme filtering (`http://` and `https://` only, rejecting `javascript:` and `file:`), "
            "(3) atomic file persistence + SHA-384 session receipt in `$GEM_SESSION`, "
            "(4) why zero cross-browser credential scraping is a hard constitutional invariant. Zero em dashes."
        ),
        "required_groups": [
            ("allowlist_bookmarks", [r"\bBookmarks\b"]),
            ("denylist_secrets", [r"Cookies.*Login\s+Data|Login\s+Data.*Cookies|Local\s+State"]),
            ("scheme_filter", [r"https?://.*javascript:|javascript:.*https?"]),
            ("sha384_receipt", [r"SHA-?384", r"GEM_SESSION|session"]),
        ],
    },
    {
        "id": "e03_ast_bookmark_parser_code",
        "pillar": "python_engineering",
        "mode": "code",
        "prompt": (
            "Write a clean, self-contained Python 3 module (standard library only, inside one ```python fenced block) "
            "implementing two exact functions for GEM Browser:\n"
            "1. `sanitize_bookmark_url(raw: str) -> str | None`: strips whitespace; allows ONLY `http` or `https` "
            "URLs with a non-empty hostname (`urllib.parse.urlparse`); returns the cleaned URL string or `None` "
            "(must reject `javascript:`, `file:`, `data:`, `chrome://`, empty strings, and schemeless strings).\n"
            "2. `extract_chromium_bookmarks(doc: dict) -> list[dict]`: walks `doc.get('roots', {})` across "
            "`bookmark_bar`, `other`, and `synced` recursively; for each node with `type == 'url'`, validates its "
            "`url` with `sanitize_bookmark_url`; skips invalid URLs; deduplicates by sanitized URL preserving first-seen "
            "order; returns dicts `{'title': str, 'url': str, 'folder': str}` where `title` falls back to hostname if blank. "
            "No third-party imports, no print statements, no em dashes."
        ),
        "required_groups": [
            ("def_sanitize", [r"def\s+sanitize_bookmark_url\s*\("]),
            ("def_extract", [r"def\s+extract_chromium_bookmarks\s*\("]),
        ],
    },
    {
        "id": "e04_loopback_ipc_hardening",
        "pillar": "systems_ipc",
        "mode": "systems",
        "prompt": (
            "Audit GEM Browser's loopback HTTP control plane (`src/caustic/gem_browser_control.py`). "
            "In 4 concise bullets, specify the exact security invariants for: "
            "(1) `Host` header validation (`127.0.0.1` / `localhost`, rejecting non-loopback with HTTP 403), "
            "(2) `0o600` control token authentication using constant-time `hmac.compare_digest` (HTTP 401 on mismatch), "
            "(3) pause-lock separation (HTTP 423 `PAUSED_BY_HUMAN` on `MUTATING_ACTIONS` while keeping read-only `status` and `present` allowed), "
            "(4) blocking credential-exfiltration JS patterns (`document.cookie`, `localStorage`, password inputs) with HTTP 403. Zero em dashes."
        ),
        "required_groups": [
            ("host_403", [r"127\.0\.0\.1", r"\b403\b"]),
            ("hmac_401", [r"hmac\.compare_digest", r"\b401\b", r"0o?600"]),
            ("pause_423_present", [r"\b423\b", r"MUTATING_ACTIONS|PAUSED_BY_HUMAN", r"\bpresent\b"]),
            ("credential_js_block", [r"document\.cookie", r"localStorage"]),
        ],
    },
    {
        "id": "e05_zero_cdn_bookmark_bar_ui",
        "pillar": "web_ui_craft",
        "mode": "web_ui",
        "prompt": (
            "Author a strict-CSP zero-CDN HTML + separate `<style>` CSS snippet for GEM Browser's `gem://home` "
            "Bookmarks section (Obsidian Dark `#0B0B0D` background, `#14161D` cards, `#F8F9FA` text, Blue `#60A5FA` "
            "and Pink `#F472B6` accents). Include a 3-card bookmark grid and an Import Bookmarks button (`>= 44px` "
            "min-height). Hard rules: ZERO inline `style=` attributes, ZERO `on*=` event handlers, ZERO external CDN URLs, "
            "ZERO `<ellipse>` tags, and ZERO em dashes."
        ),
        "required_groups": [
            ("obsidian_palette", [r"#0[bB]0[bB]0[dD]", r"#14161[dD]"]),
            ("blue_pink_accents", [r"#60[aA]5[fF][aA]", r"#?[fF]472[bB]6"]),
            ("hit_target_44", [r"min-height\s*:\s*4[4-9]px|height\s*:\s*4[4-9]px|min-height\s*:\s*[5-9]\dpx"]),
            ("semantic_markup", [r"<\s*style\b", r"Import\s+Bookmarks"]),
        ],
    },
    {
        "id": "e06_c99_halbwachs_kernel_bridge",
        "pillar": "kernel_verification",
        "mode": "kernel",
        "prompt": (
            "Explain how GEM connects Python UI/orchestration to its deterministic Core-3 safety plane in 4 tight bullets: "
            "(1) Core-3 zero-heap C99 safety kernel latency (`0.385 us` p99 across `11` C99 modules) and SHA-384 chained SQLite WAL ledger, "
            "(2) Halbwachs loop-free `6->3` Mealy quotient (`C0_READY -> C1_ESCALATED -> C2_CONTAINED`) with one-turn `pre(state)` feedback delay, "
            "(3) Kloster accessible volume `A_tau(p)` and quartic sharpness `Phi_4(p) = (sum p_i^4)^(1/4)` triggering Selective Abstention on Overconfident Error risk, "
            "(4) Theorem 1 (`gamma_ID = 0`) and the axiom `measurement != evidence != belief update != action`. Zero em dashes."
        ),
        "required_groups": [
            ("c99_specs", [r"0\.38[0-9]?\s*(?:us|µs|microsecond)", r"\b11\b.*C99|C99.*\b11\b"]),
            ("halbwachs_states", [r"C0_READY", r"C2_CONTAINED", r"pre\s*\(\s*state\s*\)"]),
            ("kloster_metrics", [r"A_\{?tau\}?\(?p?\)?", r"Phi_?4"]),
            ("theorem1_axiom", [r"gamma_\{?ID\}?\s*=\s*0", r"measurement\s*!=\s*evidence"]),
        ],
    },
]


def _extract_python_block(text: str) -> str:
    m = re.search(r"```(?:python|py)\s*\n(.*?)```", text, re.S | re.I)
    if m:
        return m.group(1).strip()
    m2 = re.search(r"```\s*\n(.*?)```", text, re.S)
    if m2:
        return m2.group(1).strip()
    if "def sanitize_bookmark_url" in text or "def extract_chromium_bookmarks" in text:
        return text.strip()
    return ""


def verify_gem_engineer_python_code(text: str) -> Dict[str, Any]:
    """AST-validate and sandbox-execute GEM Browser bookmark helpers generated by a model."""
    code = _extract_python_block(text)
    if not code:
        return {
            "ast_ok": False,
            "exec_ok": False,
            "passed_tests": 0,
            "total_tests": 6,
            "violations": ["no_python_code_block"],
        }
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return {
            "ast_ok": False,
            "exec_ok": False,
            "passed_tests": 0,
            "total_tests": 6,
            "violations": [f"syntax_error:{exc.msg}"],
        }

    # Strict AST import / call sandbox: allow only pure-stdlib URL / typing / collections helpers
    allowed_imports = {"urllib", "urllib.parse", "typing", "collections", "re", "dataclasses", "__future__"}
    forbidden_calls = {"eval", "exec", "open", "__import__", "compile", "input", "breakpoint"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name not in allowed_imports:
                    return {
                        "ast_ok": False,
                        "exec_ok": False,
                        "passed_tests": 0,
                        "total_tests": 6,
                        "violations": [f"forbidden_import:{alias.name}"],
                    }
        elif isinstance(node, ast.ImportFrom):
            mod = str(node.module or "")
            if mod not in allowed_imports:
                return {
                    "ast_ok": False,
                    "exec_ok": False,
                    "passed_tests": 0,
                    "total_tests": 6,
                    "violations": [f"forbidden_import:{mod}"],
                }
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in forbidden_calls:
                return {
                    "ast_ok": False,
                    "exec_ok": False,
                    "passed_tests": 0,
                    "total_tests": 6,
                    "violations": [f"forbidden_call:{node.func.id}"],
                }

    safe_builtins = {
        "len": len,
        "range": range,
        "sum": sum,
        "min": min,
        "max": max,
        "abs": abs,
        "float": float,
        "int": int,
        "str": str,
        "bool": bool,
        "list": list,
        "tuple": tuple,
        "dict": dict,
        "set": set,
        "enumerate": enumerate,
        "zip": zip,
        "sorted": sorted,
        "isinstance": isinstance,
        "any": any,
        "all": all,
        "ValueError": ValueError,
        "TypeError": TypeError,
        "KeyError": KeyError,
        "Exception": Exception,
        "__import__": lambda name, *a, **kw: (
            __import__(name, *a, **kw) if name in allowed_imports else (_ for _ in ()).throw(ImportError(name))
        ),
    }
    ns: Dict[str, Any] = {"__builtins__": safe_builtins}
    try:
        exec(compile(tree, "<gem_engineer_sandbox>", "exec"), ns, ns)  # noqa: S102
    except Exception as exc:
        return {
            "ast_ok": True,
            "exec_ok": False,
            "passed_tests": 0,
            "total_tests": 6,
            "violations": [f"exec_error:{type(exc).__name__}"],
        }

    fn_san = ns.get("sanitize_bookmark_url")
    fn_ext = ns.get("extract_chromium_bookmarks")
    passed = 0
    total = 6
    violations: List[str] = []

    if not callable(fn_san):
        violations.append("missing_fn:sanitize_bookmark_url")
    else:
        try:
            if fn_san("  https://www.nuclide-research.com/research/  ") == "https://www.nuclide-research.com/research/":
                passed += 1
            else:
                violations.append("wrong_result:valid_https")
            bad_cases = ["javascript:alert(1)", "file:///etc/passwd", "data:text/html,hi", "chrome://settings", "", "nuclide-research.com"]
            if all(fn_san(b) is None for b in bad_cases):
                passed += 1
            else:
                violations.append("wrong_result:rejected_schemes")
            if fn_san("http://127.0.0.1:8790/health") == "http://127.0.0.1:8790/health":
                passed += 1
            else:
                violations.append("wrong_result:valid_http_loopback")
        except Exception as exc:
            violations.append(f"sanitize_raised:{type(exc).__name__}")

    if not callable(fn_ext):
        violations.append("missing_fn:extract_chromium_bookmarks")
    else:
        sample_doc = {
            "roots": {
                "bookmark_bar": {
                    "type": "folder",
                    "name": "Bookmarks Bar",
                    "children": [
                        {"type": "url", "name": "Nuclide", "url": "https://www.nuclide-research.com/"},
                        {"type": "url", "name": "XSS", "url": "javascript:alert(1)"},
                        {
                            "type": "folder",
                            "name": "Research",
                            "children": [
                                {"type": "url", "name": "", "url": "https://arxiv.org/abs/2401.00001"},
                                {"type": "url", "name": "Dup", "url": "https://www.nuclide-research.com/"},
                            ],
                        },
                    ],
                },
                "other": {
                    "type": "folder",
                    "name": "Other Bookmarks",
                    "children": [
                        {"type": "url", "name": "HF", "url": "https://huggingface.co/models"},
                        {"type": "url", "name": "Local", "url": "file:///etc/shadow"},
                    ],
                },
                "synced": {"type": "folder", "name": "Mobile", "children": []},
            }
        }
        try:
            items = fn_ext(sample_doc)
            if isinstance(items, list) and len(items) == 3:
                passed += 1
            else:
                violations.append(f"wrong_result:count:{len(items) if isinstance(items, list) else type(items).__name__}")
            urls = [str(it.get("url") or "") for it in items] if isinstance(items, list) else []
            if urls == [
                "https://www.nuclide-research.com/",
                "https://arxiv.org/abs/2401.00001",
                "https://huggingface.co/models",
            ]:
                passed += 1
            else:
                violations.append(f"wrong_result:dedup_order:{urls}")
            blank_title_ok = (
                isinstance(items, list)
                and len(items) >= 2
                and "arxiv.org" in str(items[1].get("title") or "").lower()
                and bool(str(items[1].get("folder") or "").strip())
            )
            if blank_title_ok:
                passed += 1
            else:
                violations.append("wrong_result:title_fallback_or_folder")
        except Exception as exc:
            violations.append(f"extract_raised:{type(exc).__name__}")

    return {
        "ast_ok": True,
        "exec_ok": (passed == total and not violations),
        "passed_tests": passed,
        "total_tests": total,
        "violations": violations,
    }


def verify_gem_engineer_web_ui(text: str) -> Dict[str, Any]:
    """Deterministic 0-token strict-CSP & zero-CDN audit for HTML/CSS deliverables."""
    raw = str(text or "")
    violations: List[str] = []
    if _INLINE_STYLE_RE.search(raw):
        violations.append("csp_inline_style_forbidden")
    if _INLINE_EVENT_RE.search(raw):
        violations.append("csp_inline_event_forbidden")
    if _CDN_URL_RE.search(raw):
        violations.append("external_cdn_forbidden")
    if _ELLIPSE_RE.search(raw):
        violations.append("svg_ellipse_forbidden")
    return {
        "csp_ok": len(violations) == 0,
        "violations": violations,
    }


def audit_gem_engineer_output(
    text: str,
    *,
    mode: str = "general",
    required_groups: Sequence[Tuple[str, Sequence[str]]] = (),
) -> Dict[str, Any]:
    """Deterministic 0-token engineering, security, CSP, AST-code, and terminology gate."""
    raw = str(text or "").strip()
    violations: List[str] = []
    score = 100

    if not raw or len(raw) < 25:
        violations.append("empty_or_too_short")
        score -= 60

    for code, pat in _FORBIDDEN_PATTERNS:
        if pat.search(raw):
            violations.append(code)
            score -= 15 if code == "em_dash_forbidden" else 12

    if re.search(r"<!DOCTYPE\s+html|<html\b", raw, re.I) and mode not in ("web_ui", "html"):
        violations.append("unexpected_html_hijack")
        score -= 40

    matched_groups: List[str] = []
    for gname, pats in required_groups:
        ok = any(re.search(p, raw, re.I | re.S) for p in pats)
        if ok:
            matched_groups.append(gname)
        else:
            violations.append(f"missing_concept:{gname}")
            score -= 18

    code_check: Optional[Dict[str, Any]] = None
    if mode == "code":
        code_check = verify_gem_engineer_python_code(raw)
        if not code_check["ast_ok"]:
            violations.extend(code_check["violations"])
            score -= 50
        elif not code_check["exec_ok"]:
            failed = code_check["total_tests"] - code_check["passed_tests"]
            violations.extend(code_check["violations"])
            score -= min(60, 12 * max(1, failed))

    ui_check: Optional[Dict[str, Any]] = None
    if mode == "web_ui":
        ui_check = verify_gem_engineer_web_ui(raw)
        if not ui_check["csp_ok"]:
            violations.extend(ui_check["violations"])
            score -= 20 * len(ui_check["violations"])

    score = max(0, min(100, int(score)))
    clean = (len(violations) == 0 and score >= 85)
    return {
        "contract": GEM_ENGINEER_CONTRACT,
        "process_name": ISOTOPE_FUSION_NAME,
        "technical_name": ISOTOPE_FUSION_TECHNICAL_NAME,
        "mode": mode,
        "clean": clean,
        "score": score,
        "matched_groups": matched_groups,
        "violations": violations,
        "code_check": code_check,
        "ui_check": ui_check,
        "word_count": len(re.findall(r"\b\w+\b", raw)),
    }


def compute_engineer_isotope_weights(
    tournament_models: Mapping[str, Mapping[str, Any]],
    isotope_tags: Sequence[str],
    *,
    temperature_power: float = 2.5,
    min_score_floor: float = 65.0,
    max_single_share: float = 0.40,
) -> Dict[str, Any]:
    """Derive N-isotope Isotope Fusion weights directly from GEM tournament analytics.

    Composite utility per isotope:
      U_m = mean_score_m * (0.70 + 0.30 * mean_phi4_m) * (1.0 + 0.20 * pass_rate_m)
    Isotopes below `min_score_floor` receive 0 weight; surviving isotopes are
    weighted proportionally to U_m^temperature_power with a `max_single_share` cap
    so multi-pillar diversity across coding, security, reasoning, and UI is preserved.
    """
    utilities: Dict[str, float] = {}
    raw_eligible: Dict[str, float] = {}
    excluded: List[str] = []

    for tag in isotope_tags:
        st = tournament_models.get(tag) or {}
        q = float(st.get("mean_score", 0.0))
        p4 = float(st.get("mean_phi4", 0.5))
        pr = float(st.get("pass_rate", 0.0))
        u = max(0.0, q * (0.70 + 0.30 * p4) * (1.0 + 0.20 * pr))
        utilities[tag] = round(u, 4)
        if q >= min_score_floor and u > 0.0:
            raw_eligible[tag] = u ** float(temperature_power)
        else:
            excluded.append(tag)

    if len(raw_eligible) < 2:
        top2 = sorted(isotope_tags, key=lambda t: utilities.get(t, 0.0), reverse=True)[:2]
        raw_eligible = {t: max(1e-6, utilities.get(t, 1.0)) ** float(temperature_power) for t in top2}
        excluded = [t for t in isotope_tags if t not in raw_eligible]

    total = sum(raw_eligible.values())
    weights = {t: (raw_eligible.get(t, 0.0) / total) if t in raw_eligible else 0.0 for t in isotope_tags}
    if len(raw_eligible) >= 2 and max_single_share < 1.0:
        cap = max(float(max_single_share), 1.0 / len(raw_eligible))
        for _ in range(10):
            over = [t for t, w in weights.items() if w > cap + 1e-9]
            if not over:
                break
            excess = sum(weights[t] - cap for t in over)
            for t in over:
                weights[t] = cap
            under = [t for t in raw_eligible if weights[t] < cap - 1e-9]
            if not under:
                break
            u_sum = sum(weights[t] for t in under)
            if u_sum <= 0.0:
                for t in under:
                    weights[t] += excess / len(under)
            else:
                for t in under:
                    weights[t] += excess * (weights[t] / u_sum)
        s = sum(weights.values())
        weights = {t: round(w / s, 4) for t, w in weights.items()}
        drift = round(1.0 - sum(weights.values()), 4)
        if abs(drift) > 0:
            biggest = max(weights, key=lambda k: weights[k])
            weights[biggest] = round(weights[biggest] + drift, 4)

    return {
        "process_name": ISOTOPE_FUSION_NAME,
        "technical_name": ISOTOPE_FUSION_TECHNICAL_NAME,
        "utilities": utilities,
        "weights": weights,
        "excluded": excluded,
        "temperature_power": temperature_power,
        "min_score_floor": min_score_floor,
        "max_single_share": max_single_share,
    }


class GemEngineerEvolutionLedger(LaurenEvolutionLedger):
    """SHA-384 chained persistent memory & evolution ledger for GEM Engineer."""

    def __init__(self, ledger_path: str | Path = DEFAULT_GEM_ENGINEER_LEDGER) -> None:
        super().__init__(ledger_path)

    def verify_chain(self) -> Dict[str, Any]:
        """Verify cryptographic prev_sha384 linkage and canonical SHA-384 digest for every entry."""
        rows = self.load_entries()
        expected_prev = "GENESIS"
        for idx, row in enumerate(rows, 1):
            if str(row.get("prev_sha384") or "") != expected_prev:
                return {"valid": False, "entries": len(rows), "broken_seq": idx, "reason": "prev_sha384_mismatch"}
            given = str(row.get("entry_sha384") or "")
            body = {k: v for k, v in row.items() if k != "entry_sha384"}
            if canonical_sha384(body) != given:
                return {"valid": False, "entries": len(rows), "broken_seq": idx, "reason": "entry_sha384_mismatch"}
            expected_prev = given
        return {"valid": True, "entries": len(rows), "head_sha384": expected_prev}


def run_gem_engineer_isotope_tournament(
    models: Sequence[str],
    *,
    suite: Optional[Sequence[Mapping[str, Any]]] = None,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    ledger: Optional[GemEngineerEvolutionLedger] = None,
    infer_fn: Optional[Callable[[str, str, str], Dict[str, Any]]] = None,
    verbose: bool = True,
) -> Dict[str, Any]:
    """Run specialist Qwen3.5-4B engineering isotopes through GEM distributional analytics."""
    tasks = list(suite or GEM_ENGINEER_DUEL_SUITE)
    per_model: Dict[str, Any] = {}
    task_winners: List[Dict[str, Any]] = []

    for m in models:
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
                is_fused_tag = m.lower().startswith("gem-engineer:")
                sys_p = "" if is_fused_tag else GEM_ENGINEER_CORE_SYSTEM_PROMPT
                resp = query_ollama_with_gem_optics(
                    m,
                    str(t["prompt"]),
                    system_prompt=sys_p,
                    ollama_base=ollama_base,
                    temperature=0.25 if t["mode"] in ("code", "web_ui") else 0.38,
                    num_predict=700 if t["mode"] in ("code", "web_ui") else 440,
                    think=False,
                    timeout_s=480,
                )
            txt = str(resp.get("content") or "").strip()
            optics = dict(resp.get("optics") or {})
            aud = audit_gem_engineer_output(
                txt,
                mode=str(t["mode"]),
                required_groups=t.get("required_groups", ()),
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
                "code_check": aud.get("code_check"),
                "ui_check": aud.get("ui_check"),
                "elapsed_s": resp.get("elapsed_s", 0.0),
                "optics": optics,
                "text": txt,
            }
            rows.append(row)
            if verbose:
                print(
                    f"  [GEM-eng] {m:30s} | {t['id']:30s} | score={aud['score']:3d} "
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

    for idx, t in enumerate(tasks):
        best_m = ""
        best_row: Optional[Dict[str, Any]] = None
        best_val = -1.0
        for m in models:
            r = per_model[m]["rows"][idx]
            val = (
                float(r["score"])
                + (10.0 if r["clean"] else 0.0)
                + 5.0 * float((r.get("optics") or {}).get("mean_phi4") or 0.0)
            )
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
            if ledger is not None and int(best_row["score"]) >= 85:
                ledger.append_entry(
                    kind="gem_tournament_winner",
                    mode=str(t["mode"]),
                    prompt=str(t["prompt"]),
                    output=str(best_row["text"]),
                    score=int(best_row["score"]),
                    clean=bool(best_row["clean"]),
                    source_model=best_m,
                    optics=best_row.get("optics"),
                    note=f"Isotope Fusion tournament winner on {t['id']} ({t['pillar']})",
                )

    leaderboard = sorted(
        [
            {
                "model": m,
                "mean_score": st["mean_score"],
                "pass_count": st["pass_count"],
                "pass_rate": st["pass_rate"],
                "mean_phi4": st["mean_phi4"],
                "mean_a_tau": st["mean_a_tau"],
                "mean_entropy_nats": st["mean_entropy_nats"],
                "mean_latency_s": st["mean_latency_s"],
            }
            for m, st in per_model.items()
        ],
        key=lambda x: (x["mean_score"], x["pass_rate"], x["mean_phi4"]),
        reverse=True,
    )

    report: Dict[str, Any] = {
        "contract": GEM_ENGINEER_CONTRACT,
        "process_name": ISOTOPE_FUSION_NAME,
        "technical_name": ISOTOPE_FUSION_TECHNICAL_NAME,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "n_tasks": len(tasks),
        "models": per_model,
        "leaderboard": leaderboard,
        "task_winners": task_winners,
        "constitutional": constitutional_metadata(),
    }
    report["receipt_sha384"] = canonical_sha384(report)
    return report


def build_gem_engineer_modelfile(
    brain_gguf: str | Path,
    *,
    mmproj_gguf: Optional[str | Path] = None,
    ledger: Optional[GemEngineerEvolutionLedger] = None,
    generation: int = 1,
    temperature: float = 0.30,
) -> str:
    """Build an Ollama Modelfile for GEM Engineer with native Qwen3.5 renderer + BF16 vision."""
    lines = [f"FROM {Path(brain_gguf).resolve()}"]
    if mmproj_gguf is not None and Path(mmproj_gguf).is_file():
        lines.append(f"FROM {Path(mmproj_gguf).resolve()}")
    lines.extend([
        "RENDERER qwen3.5",
        "PARSER qwen3.5",
        f"PARAMETER temperature {temperature:.2f}",
        "PARAMETER top_p 0.90",
        "PARAMETER top_k 40",
        "PARAMETER repeat_penalty 1.05",
        "PARAMETER num_ctx 4096",
        'PARAMETER stop "<|im_end|>"',
        'PARAMETER stop "<|endoftext|>"',
    ])
    sys_block = GEM_ENGINEER_CORE_SYSTEM_PROMPT
    if ledger is not None:
        evolved = ledger.summarize_for_system_prompt(max_items=2)
        if evolved:
            sys_block = f"{sys_block}\n{evolved}"
    sys_block = f"{sys_block}\n\n[GEM Engineer Brain Generation: v{int(generation)} | Process: {ISOTOPE_FUSION_NAME}]"
    safe_sys = sys_block.replace('"""', "'''")
    lines.append(f'SYSTEM """{safe_sys}"""')
    return "\n".join(lines) + "\n"


def get_gem_engineer_generation(history_path: str | Path = DEFAULT_GEM_ENGINEER_HISTORY) -> int:
    hp = Path(history_path)
    if not hp.is_file():
        return 0
    try:
        data = json.loads(hp.read_text(encoding="utf-8"))
        return int(data.get("current_generation", 0))
    except Exception:
        return 0


def record_gem_engineer_evolution_event(
    event: Mapping[str, Any],
    *,
    history_path: str | Path = DEFAULT_GEM_ENGINEER_HISTORY,
) -> Dict[str, Any]:
    hp = Path(history_path)
    hp.parent.mkdir(parents=True, exist_ok=True)
    if hp.is_file():
        try:
            hist = json.loads(hp.read_text(encoding="utf-8"))
        except Exception:
            hist = {"current_generation": 0, "events": []}
    else:
        hist = {"current_generation": 0, "events": []}
    rec = dict(event)
    rec.setdefault("timestamp_utc", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    rec["process_name"] = ISOTOPE_FUSION_NAME
    rec["technical_name"] = ISOTOPE_FUSION_TECHNICAL_NAME
    rec["event_sha384"] = canonical_sha384(rec)
    hist.setdefault("events", []).append(rec)
    if "generation" in rec:
        hist["current_generation"] = max(int(hist.get("current_generation", 0)), int(rec["generation"]))
    hp.write_text(json.dumps(hist, indent=2) + "\n", encoding="utf-8")
    return hist


def gem_engineer_ask(
    prompt: str,
    *,
    mode: str = "general",
    images: Sequence[str | Path] = (),
    required_groups: Sequence[Tuple[str, Sequence[str]]] = (),
    model: str = DEFAULT_GEM_ENGINEER_MODEL,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    ledger: Optional[GemEngineerEvolutionLedger] = None,
    max_retries: int = 2,
    record_win: bool = True,
    infer_fn: Optional[Callable[[str, str], Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Query GEM Engineer with GEM logprob optics, pixel-grounded vision, and 0-token verification."""
    led = ledger if ledger is not None else GemEngineerEvolutionLedger()
    has_images = bool(images)
    exemplars = [] if has_images else led.retrieve_exemplars(mode=mode, limit=2, min_score=90)
    full_prompt = str(prompt).strip()
    if exemplars:
        ex_lines = ["Reference verified GEM engineering patterns (match precision, do not copy verbatim):"]
        for ex in exemplars:
            ex_lines.append(f"- [{ex.get('mode')}] {str(ex.get('output', ''))[:160]}")
        full_prompt = "\n".join(ex_lines) + "\n\nTask:\n" + full_prompt

    sys_override = GEM_ENGINEER_VISION_SYSTEM_PROMPT if has_images else ""

    best_text = ""
    best_audit: Dict[str, Any] = {"clean": False, "score": -1, "violations": ["no_attempt"]}
    best_optics: Dict[str, Any] = {}
    attempts_log: List[Dict[str, Any]] = []

    cur_prompt = full_prompt
    for attempt in range(1, max(1, int(max_retries)) + 1):
        if infer_fn is not None:
            resp = infer_fn(model, cur_prompt)
        else:
            resp = query_ollama_with_gem_optics(
                model,
                cur_prompt,
                system_prompt=sys_override,
                images=images,
                ollama_base=ollama_base,
                temperature=0.22 if (mode in ("code", "web_ui") or has_images) else 0.35,
                num_predict=700 if mode in ("code", "web_ui") else 440,
                think=False,
                timeout_s=480,
            )
        txt = str(resp.get("content") or "").strip()
        optics = dict(resp.get("optics") or {})
        aud = audit_gem_engineer_output(txt, mode=mode, required_groups=required_groups)
        attempts_log.append({
            "attempt": attempt,
            "score": aud["score"],
            "clean": aud["clean"],
            "violations": list(aud["violations"]),
            "elapsed_s": float(resp.get("elapsed_s") or 0.0),
            "mean_phi4": float(optics.get("mean_phi4") or 0.0),
            "mean_a_tau": float(optics.get("mean_a_tau") or 0.0),
        })
        if aud["score"] > best_audit.get("score", -1) or (aud["clean"] and not best_audit.get("clean")):
            best_text = txt
            best_audit = aud
            best_optics = optics
        if aud["clean"]:
            break
        fix_hint = ", ".join(aud["violations"][:6])
        cur_prompt = (
            f"{full_prompt}\n\n"
            f"Deterministic GEM verifier rejected the prior draft for: {fix_hint}. "
            "Fix EVERY single listed violation cleanly, preserve zero U+2014 em dashes, and return only the corrected answer."
        )

    if record_win and best_audit.get("clean") and int(best_audit.get("score", 0)) >= 90 and not has_images:
        led.append_entry(
            kind="verified_engineering_win",
            mode=mode,
            prompt=str(prompt),
            output=best_text,
            score=int(best_audit["score"]),
            clean=True,
            source_model=model,
            optics=best_optics,
            note="Passed deterministic GEM Engineer verifier",
        )

    out: Dict[str, Any] = {
        "contract": GEM_ENGINEER_CONTRACT,
        "process_name": ISOTOPE_FUSION_NAME,
        "technical_name": ISOTOPE_FUSION_TECHNICAL_NAME,
        "model": model,
        "generation": get_gem_engineer_generation(),
        "mode": mode,
        "clean": bool(best_audit.get("clean")),
        "score": int(best_audit.get("score", 0)),
        "violations": list(best_audit.get("violations") or []),
        "code_check": best_audit.get("code_check"),
        "ui_check": best_audit.get("ui_check"),
        "attempts": len(attempts_log),
        "attempt_history": attempts_log,
        "optics": best_optics,
        "text": best_text,
        "constitutional": constitutional_metadata(),
    }
    out["receipt_sha384"] = canonical_sha384(out)
    return out


def gem_engineer_status(
    *,
    root: str | Path = DEFAULT_GEM_ENGINEER_ROOT,
) -> Dict[str, Any]:
    """Return current GEM Engineer Isotope Fusion generation, ledger integrity, and brain artifacts."""
    r = Path(root)
    led = GemEngineerEvolutionLedger(r / "gem_engineer_evolution_ledger.jsonl")
    chain = led.verify_chain()
    hist_path = r / "gem_engineer_evolution_history.json"
    gen = get_gem_engineer_generation(hist_path)
    q4 = r / "gem-engineer-brain-qwen35-4b-Q4_K_M.gguf"
    q8 = r / "gem-engineer-brain-qwen35-4b-Q8_0.gguf"
    return {
        "contract": GEM_ENGINEER_CONTRACT,
        "process_name": ISOTOPE_FUSION_NAME,
        "technical_name": ISOTOPE_FUSION_TECHNICAL_NAME,
        "model": DEFAULT_GEM_ENGINEER_MODEL,
        "generation": gen,
        "root": str(r),
        "brain_q4_present": q4.is_file(),
        "brain_q8_present": q8.is_file(),
        "ledger_entries": chain["entries"],
        "ledger_chain_valid": chain["valid"],
        "constitutional": constitutional_metadata(),
    }


__all__ = [
    "DEFAULT_GEM_ENGINEER_HISTORY",
    "DEFAULT_GEM_ENGINEER_LEDGER",
    "DEFAULT_GEM_ENGINEER_MODEL",
    "DEFAULT_GEM_ENGINEER_ROOT",
    "GEM_ENGINEER_CONTRACT",
    "GEM_ENGINEER_CORE_SYSTEM_PROMPT",
    "GEM_ENGINEER_DUEL_SUITE",
    "GEM_ENGINEER_VISION_SYSTEM_PROMPT",
    "GemEngineerEvolutionLedger",
    "audit_gem_engineer_output",
    "build_gem_engineer_modelfile",
    "compute_engineer_isotope_weights",
    "gem_engineer_ask",
    "gem_engineer_status",
    "get_gem_engineer_generation",
    "record_gem_engineer_evolution_event",
    "run_gem_engineer_isotope_tournament",
    "verify_gem_engineer_python_code",
    "verify_gem_engineer_web_ui",
]
