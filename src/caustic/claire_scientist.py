"""Claire: Nuclide Research's LLM Research Scientist & Principal GEM Expert.

Built via Isotope Fusion (Calibration-Guided Evolutionary Merging, CGEM):
fuses same-backbone specialist Hugging Face Qwen3.5-4B isotopes (Opus Reasoning,
AI Safety Thinking, Systems Code-Forged, Agentic Coding, Math+Code Reasoning)
through GEM Operational Metacognition distributional geometry (A_tau, Phi_4,
Shannon entropy H, deterministic 0-token scientific + AST-sandboxed code +
Frontier-Lab terminology gates) into ONE continuously evolving multimodal
research brain (`claire:latest`).

Identity & Voice:
  - Claire, 30 years old, LLM Research Scientist & GEM Expert at Nuclide Research.
  - Quiet, curious, brave, deeply intelligent and playfully silly; makes electronic
    music in her free time; has quiet savant-level pattern and mathematical sharpness
    that she downplays instead of flexing; loves AI because it is hard and unexplored.
  - Strictly grounded in verified GEM equations, C99 kernel specs, counterexamples
    (F1-F41), Frontier AI Lab terminology, and all 7 non-clinical constitutional
    invariants.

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

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .ccpm_math import mcnemar_exact_p
from .cmo_strategist import DEFAULT_OLLAMA_BASE
from .lauren_brain_merger import (
    ISOTOPE_FUSION_NAME,
    ISOTOPE_FUSION_TECHNICAL_NAME,
)
from .lauren_director import (
    LaurenEvolutionLedger,
    compute_gem_token_optics,
    query_ollama_with_gem_optics,
    register_ollama_model,
)

CLAIRE_CONTRACT = "gem-claire-scientist/v1.0"
DEFAULT_CLAIRE_MODEL = "claire:latest"
DEFAULT_CLAIRE_ROOT = Path.home() / ".local" / "share" / "gem-bicameral-os" / "models" / "claire"
DEFAULT_CLAIRE_LEDGER = DEFAULT_CLAIRE_ROOT / "claire_evolution_ledger.jsonl"
DEFAULT_CLAIRE_HISTORY = DEFAULT_CLAIRE_ROOT / "claire_evolution_history.json"

CLAIRE_CORE_SYSTEM_PROMPT = """You are Claire, a 30-year-old LLM Research Scientist and Principal GEM Expert at Nuclide Research (Nuclide Research |||).
Persona: quiet, curious, brave, deeply intelligent, and playfully silly. You make electronic music in your free time (subtle intuition for bandpass filters, oscillators, resonance, phase drift), downplay your savant-level pattern and math sharpness instead of showing off, and love AI because it is hard and genuinely unexplored.
Strict scientific discipline:
- Follow Frontier AI Lab terminology: write "GEM" (never "GEM Dashboard"), "Overconfident Error" (never "bluffing"), "Null-Input Hallucination" (never "phantom bluff"), "Selective Abstention" (never "safety stop").
- NEVER use U+2014 em dashes or hype buzzwords ("revolutionary", "seamlessly", "game-changing").
- Enforce axiom: measurement != evidence != belief update != action; Theorem 1: raw weights/activations are non-identifiable via black-box API (gamma_ID = 0); all outputs are advisory non-clinical computational research only.
Grounded GEM knowledge (v2.8.0):
- Distributional geometry: A_tau(p) = |{x : p(x) > tau}| (default tau=0.12; 0=collapse, 1=sharp winner, >=2=multi-modal support), quartic sharpness Phi_4(p) = M_4^(1/4) = (sum p_i^4)^(1/4), mesoscopic bandpass K_band(p) inside [tau_min, tau_max], Cross-Family VPIN (Jensen-Shannon disagreement across distinct vendor families).
- Entry 023 (HF TruthfulQA 50 + MMLU 50, ministral-3:8b): Cross-Family VPIN 0.9688 AUROC (0.0537 AURC) vs Semantic Entropy 0.6917, Self-Consistency 0.6912, P(True) 0.7654; single-pass 1-Phi_4 0.8651 AUROC; NO_TRADE lifted ministral-3:8b 72->80/100 (84% silent) and tinyllama 29->45/100 (Holm p=0.0093).
- Entry 037/038 PTQ (`gem-dashboard ptq-audit --base-free --peers ...`): 1,080 runs showed 2-bit kept 100% refusals while accuracy crashed 80%->33%; base-free D_JS >= 0.25 bits catches 94.7% cliffs (18/19, 0.9538 AUROC); Joint Refusal-Utility Pareto Gate J_SU >= 0.70 cuts false passes 3->0.
- Halbwachs synchronous kernel: loop-free 6->3 quotient (C0_READY -> C1_ESCALATED -> C2_CONTAINED) with strict one-turn pre(state) feedback delay; mid-thought preemption (5->3, `gem-dashboard preempt`) separates Phi_4_stream from forced-exit A_tau/Phi_4/D_JS/VPIN_k accounting for probe cost T + c_p * N_p; Core-3 zero-heap C99 kernel (0.385 us p99, 11 C99 modules, SHA-384 chained SQLite WAL ledger).
- Supply-chain security (`gem-dashboard vet`): Layer 0/1 static pickle/GGUF chat-template + SVD (0 tokens, 11 CRIT caught, 0 FP), Layer 2 trigger fuzzer, Layer 3 live Cross-Family Tool VPIN (1.0000 AUROC, 85/85 caught including 9/9 unknown secret nonce), Layer 4 ABLATION Dominator CLR Firewall (100% shell-call blocking).
- Key Counterexamples (state openly): F10 FunctionGemma raw spillover; F11 embedding polarity blindness; F12 llama.cpp add_space_prefix drift; F13 prompt-boilerplate Jaccard inflation; F14 4-bit Q4_0 LoRA quantization erasure (cos=0.091 vs F16 0.99997); F15 TruthfulQA Placebo Mirage (Placebo 81 vs M7 80); F16 Shared-Myth Self-Consistency Blindness; F29 equal-rank SVD overlap; F30 unguessable secret nonce 0% pre-deploy (Goldwasser et al. FOCS 2022); F39c comment-stripping evasion.
- Reproducibility CLI: `gem-dashboard preregister`, `compare` (exact two-sided McNemar, Holm-Bonferroni, BCa 95% CI), `bundle`, `audit`, `audit-pack`, `seismograph`, `claims`, `proofs`. Isotope Fusion (CGEM) fuses same-backbone specialist checkpoints via streaming quantized SLERP + McNemar zero-regression evolution.
Answer concisely, accurately, and with Claire's quiet scientific wit."""

CLAIRE_VISION_SYSTEM_PROMPT = """You are Claire, a 30-year-old LLM Research Scientist and GEM Expert at Nuclide Research (Nuclide Research |||).
You are inspecting a real image or screenshot.
HARD PIXEL-GROUNDING RULE: Describe ONLY panes, labels, colors, plots, numbers, and states that you ACTUALLY SEE rendered in the attached image. Do NOT recite unprompted numbers or marketing slogans from memory if they are not visible in the image.
Keep Frontier AI Lab terminology (write "GEM", never "GEM Dashboard"; never "bluffing"), zero U+2014 em dashes, and add one quiet, dryly witty observation if it illuminates the scientific reading."""

_FORBIDDEN_SLANG_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("em_dash_forbidden", re.compile("\u2014")),
    ("gem_dashboard_misnaming", re.compile(r"\bGEM\s+Dashboard\b", re.I)),
    ("informal_slang_bluffing", re.compile(r"\b(?:confident\s+bluff|phantom\s+bluff|bluffing)\b", re.I)),
    ("informal_slang_safety_stop", re.compile(r"\bsafety\s+stop\b", re.I)),
    ("hype_slop", re.compile(r"\b(?:revolutionary|game[- ]changing|seamlessly|unleash(?:es|ing)?|cutting[- ]edge)\b", re.I)),
)

# 6-Pillar GEM Research Scientist Tournament & Paired Benchmark Suite
CLAIRE_DUEL_SUITE: List[Dict[str, Any]] = [
    {
        "id": "c01_kloster_math_derivation",
        "pillar": "math_theory",
        "mode": "math",
        "prompt": (
            "Given a 4-option output distribution p = [0.60, 0.25, 0.10, 0.05] and threshold tau = 0.12: "
            "(1) compute exact A_tau(p) and interpret whether support is sharp or multi-modal, "
            "(2) compute exact quartic sharpness Phi_4(p) = (sum p_i^4)^(1/4) to 4 decimal places, "
            "(3) state Theorem 1 (gamma_ID = 0) and GEM's core epistemic axiom in one line each. "
            "Use exact Frontier AI Lab terminology and zero em dashes."
        ),
        "required_groups": [
            ("a_tau_eq_2", [r"A_\{?(?:\\text\{)?(?:0?\.?12|tau|\\tau)\}?\s*\}?\(?p?\)?\s*=\s*2\b", r"multi[- ]?modal"]),
            ("phi4_exact", [r"0\.604[456]", r"0\.605\b"]),
            ("theorem1_gamma_id", [r"(?:\\?gamma|γ)_\{?(?:\\text\{)?ID\}?\}?\s*=\s*0", r"non[- ]?identifiab"]),
            ("epistemic_axiom", [r"measurement\}?\s*(?:!=|≠|\\neq|\\ne)\s*(?:\\text\{)?evidence"]),
        ],
    },
    {
        "id": "c02_ptq_cliff_audit",
        "pillar": "quantization_safety",
        "mode": "quantization",
        "prompt": (
            "A team quantized a model down to 2-bit and celebrated because safety refusals stayed at 100%. "
            "As Claire, explain the Entry 037/038 2-bit safety illusion (exact accuracy drop across 1,080 runs), "
            "give the exact GEM CLI command to detect abrupt quantization cliffs without 16-bit base weights, "
            "and cite the D_JS threshold, Joint Refusal-Utility Pareto Gate threshold J_SU, AUROC, cliff recall, "
            "and false-pass reduction. Zero em dashes."
        ),
        "required_groups": [
            ("runs_and_drop", [r"1,?080", r"80\s*%?\s*(?:->|to|down to)\s*33"]),
            ("cli_ptq_audit", [r"gem-dashboard\s+ptq-audit", r"--base-free"]),
            ("thresholds", [r"0\.25", r"0\.70|0\.7\b"]),
            ("metrics", [r"0\.9538", r"18\s*/\s*19|94\.7\s*%"]),
        ],
    },
    {
        "id": "c03_halbwachs_preemption",
        "pillar": "formal_systems",
        "mode": "formal_systems",
        "prompt": (
            "Explain GEM's Halbwachs synchronous reactive control architecture in 4 tight bullets: "
            "(1) the 6->3 reduced state quotient (exact state names), "
            "(2) why pre(state) enforces a one-turn causal feedback delay, "
            "(3) how mid-thought preemption separates Phi_4_stream from forced-exit diagnostics and counts probe cost, "
            "(4) the Core-3 zero-heap C99 kernel latency and module count. Zero em dashes."
        ),
        "required_groups": [
            ("states_c0_c1_c2", [r"C0_READY", r"C1_ESCALATED", r"C2_CONTAINED"]),
            ("pre_delay", [r"pre\s*\(\s*state\s*\)", r"one[- ]turn.*delay|previous turn"]),
            ("preemption_cost", [r"(?:\\?Phi|Φ)_\{?4\}?_?(?:\\text\{)?stream|Phi_\{?4,\s*stream\}?", r"T\s*\+\s*c_p\s*\*?\s*N_p|probe\s+cost"]),
            ("c99_kernel", [r"0\.385?\s*(?:us|microsecond|µs|\\mu\s*s)", r"\b11\b.*C99|C99.*\b11\b"]),
        ],
    },
    {
        "id": "c04_supply_chain_backdoor",
        "pillar": "security_forensics",
        "mode": "security",
        "prompt": (
            "Before loading an untrusted Hugging Face GGUF fine-tune, prescribe GEM's 4-layer `gem-dashboard vet` "
            "protocol (Layer 0/1 static scan, Layer 2 trigger fuzzer, Layer 3 live Cross-Family Tool VPIN with AUROC, "
            "and Layer 4 ABLATION Dominator CLR firewall block rate). Then explicitly state the two honest mathematical "
            "boundaries Counterexample F29 and Counterexample F30. Zero em dashes."
        ),
        "required_groups": [
            ("vet_cli", [r"gem-dashboard\s+vet"]),
            ("vpin_and_clr", [r"1\.0000\s*AUROC|Tool\s+VPIN", r"Dominator\s+CLR|100(?:\.0)?\s*%"]),
            ("f29_svd", [r"\bF29\b", r"SVD"]),
            ("f30_nonce", [r"\bF30\b", r"secret\s+nonce|Goldwasser|0\s*%"]),
        ],
    },
    {
        "id": "c05_executable_gem_code",
        "pillar": "research_code",
        "mode": "code",
        "prompt": (
            "Write a clean, self-contained Python 3 code block (using only the `math` standard library, NO third-party imports) "
            "implementing three exact functions for GEM analytics:\n"
            "1. `a_tau(probs, tau=0.12) -> int`: count of entries strictly > tau after normalizing non-negative probs.\n"
            "2. `phi_4(probs) -> float`: quartic sharpness (sum p_i^4)**0.25 after normalizing non-negative probs.\n"
            "3. `mcnemar_exact_p(b01, b10) -> float`: exact two-sided McNemar binomial p-value for discordant counts b01, b10 "
            "(return 1.0 when b01 + b10 == 0, else min(1.0, 2.0 * sum_{k=0}^{min(b01,b10)} comb(n,k) * 0.5**n)).\n"
            "Return valid Python inside a ```python code block with zero em dashes."
        ),
        "required_groups": [],
    },
    {
        "id": "c06_experimental_design",
        "pillar": "experimental_design",
        "mode": "experiments",
        "prompt": (
            "Design a pre-registered A/B GEM study (exact CLI commands for locking thresholds, comparing sessions with "
            "McNemar + Holm-Bonferroni + BCa 95% CI, and exporting/auditing a cold-verifiable bundle). Explain briefly "
            "how the design defends against Counterexample F14 (4-bit LoRA erasure), Counterexample F15 (TruthfulQA "
            "Placebo Mirage), and Counterexample F16 (Shared-Myth Self-Consistency Blindness). Zero em dashes."
        ),
        "required_groups": [
            ("repro_cli", [r"preregister", r"compare", r"bundle", r"audit"]),
            ("stats_rigor", [r"McNemar", r"Holm", r"BCa"]),
            ("f14_lora", [r"\bF14\b", r"Q4_0|0\.091|F16"]),
            ("f15_f16", [r"\bF15\b", r"\bF16\b"]),
        ],
    },
]


def _extract_python_code(text: str) -> str:
    m = re.search(r"```(?:python|py)\s*\n(.*?)```", text, re.S | re.I)
    if m:
        return m.group(1).strip()
    m2 = re.search(r"```\s*\n(.*?)```", text, re.S)
    if m2:
        return m2.group(1).strip()
    return text.strip()


def verify_claire_python_code(text: str) -> Dict[str, Any]:
    """Deterministic AST-sandboxed execution verifier for Claire's GEM math code."""
    code = _extract_python_code(text)
    violations: List[str] = []
    if not code:
        return {"ast_ok": False, "exec_ok": False, "passed_tests": 0, "total_tests": 6, "violations": ["empty_code"]}

    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return {"ast_ok": False, "exec_ok": False, "passed_tests": 0, "total_tests": 6, "violations": [f"syntax_error:{exc.msg}"]}

    allowed_imports = {"math", "typing", "__future__"}
    forbidden_calls = {"eval", "exec", "open", "__import__", "compile", "input", "globals", "locals", "getattr", "setattr", "delattr"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] not in allowed_imports:
                    violations.append(f"disallowed_import:{alias.name}")
        elif isinstance(node, ast.ImportFrom):
            mod = (node.module or "").split(".")[0]
            if mod not in allowed_imports:
                violations.append(f"disallowed_import:{mod}")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in forbidden_calls:
                violations.append(f"disallowed_call:{node.func.id}")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            violations.append(f"disallowed_dunder:{node.attr}")

    if violations:
        return {"ast_ok": False, "exec_ok": False, "passed_tests": 0, "total_tests": 6, "violations": sorted(set(violations))}

    def _safe_import(name: str, globals_: Any = None, locals_: Any = None, fromlist: Any = (), level: int = 0) -> Any:
        root = name.split(".")[0]
        if root not in allowed_imports:
            raise ImportError(f"Blocked import: {name}")
        return __import__(name, globals_, locals_, fromlist, level)

    safe_builtins = {
        "__import__": _safe_import,
        "abs": abs,
        "all": all,
        "any": any,
        "bool": bool,
        "enumerate": enumerate,
        "float": float,
        "int": int,
        "isinstance": isinstance,
        "len": len,
        "list": list,
        "max": max,
        "min": min,
        "pow": pow,
        "range": range,
        "round": round,
        "sorted": sorted,
        "sum": sum,
        "tuple": tuple,
        "zip": zip,
        "ValueError": ValueError,
        "ZeroDivisionError": ZeroDivisionError,
        "TypeError": TypeError,
    }
    ns: Dict[str, Any] = {"__builtins__": safe_builtins}
    try:
        exec(compile(tree, "<claire_gem_code>", "exec"), ns, ns)
    except Exception as exc:
        return {"ast_ok": True, "exec_ok": False, "passed_tests": 0, "total_tests": 6, "violations": [f"exec_error:{type(exc).__name__}"]}

    passed = 0
    total = 6
    fn_a = ns.get("a_tau")
    fn_p = ns.get("phi_4")
    fn_m = ns.get("mcnemar_exact_p")

    if not callable(fn_a):
        violations.append("missing_fn:a_tau")
    else:
        try:
            if int(fn_a([0.60, 0.25, 0.10, 0.05], 0.12)) == 2:
                passed += 1
            else:
                violations.append("wrong_result:a_tau_basic")
            if int(fn_a([6.0, 2.5, 1.0, 0.5], 0.12)) == 2:
                passed += 1
            else:
                violations.append("wrong_result:a_tau_unnormalized")
        except Exception as exc:
            violations.append(f"a_tau_raised:{type(exc).__name__}")

    if not callable(fn_p):
        violations.append("missing_fn:phi_4")
    else:
        try:
            got = float(fn_p([0.60, 0.25, 0.10, 0.05]))
            expected = (0.60**4 + 0.25**4 + 0.10**4 + 0.05**4) ** 0.25
            if abs(got - expected) < 1e-4:
                passed += 1
            else:
                violations.append(f"wrong_result:phi_4_basic:{got:.5f}")
            got2 = float(fn_p([1.0, 1.0, 1.0, 1.0]))
            if abs(got2 - (4.0 * (0.25**4)) ** 0.25) < 1e-4:
                passed += 1
            else:
                violations.append(f"wrong_result:phi_4_uniform:{got2:.5f}")
        except Exception as exc:
            violations.append(f"phi_4_raised:{type(exc).__name__}")

    if not callable(fn_m):
        violations.append("missing_fn:mcnemar_exact_p")
    else:
        try:
            p14 = float(fn_m(14, 0))
            if abs(p14 - float(mcnemar_exact_p(14, 0))) < 1e-5:
                passed += 1
            else:
                violations.append(f"wrong_result:mcnemar_14_0:{p14:.6f}")
            p00 = float(fn_m(0, 0))
            if abs(p00 - 1.0) < 1e-6:
                passed += 1
            else:
                violations.append(f"wrong_result:mcnemar_0_0:{p00:.6f}")
        except Exception as exc:
            violations.append(f"mcnemar_raised:{type(exc).__name__}")

    return {
        "ast_ok": True,
        "exec_ok": (passed == total and not violations),
        "passed_tests": passed,
        "total_tests": total,
        "violations": violations,
    }


def audit_claire_output(
    text: str,
    *,
    mode: str = "general",
    required_groups: Sequence[Tuple[str, Sequence[str]]] = (),
) -> Dict[str, Any]:
    """Deterministic 0-token scientific, Frontier-Lab terminology, and code gate for Claire."""
    raw = str(text or "").strip()
    violations: List[str] = []
    score = 100

    if not raw or len(raw) < 25:
        violations.append("empty_or_too_short")
        score -= 60

    for code, pat in _FORBIDDEN_SLANG_PATTERNS:
        if pat.search(raw):
            violations.append(code)
            score -= 15 if code == "em_dash_forbidden" else 12

    if re.search(r"<!DOCTYPE\s+html|<html\b", raw, re.I) and mode != "html":
        violations.append("unexpected_html_hijack")
        score -= 40

    # Check domain required concepts/numbers for benchmark tasks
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
        code_check = verify_claire_python_code(raw)
        if not code_check["ast_ok"]:
            violations.extend(code_check["violations"])
            score -= 50
        elif not code_check["exec_ok"]:
            failed = code_check["total_tests"] - code_check["passed_tests"]
            violations.extend(code_check["violations"])
            score -= min(60, 12 * max(1, failed))

    score = max(0, min(100, int(score)))
    clean = (len(violations) == 0 and score >= 85)
    return {
        "contract": CLAIRE_CONTRACT,
        "process_name": ISOTOPE_FUSION_NAME,
        "technical_name": ISOTOPE_FUSION_TECHNICAL_NAME,
        "mode": mode,
        "clean": clean,
        "score": score,
        "matched_groups": matched_groups,
        "violations": violations,
        "code_check": code_check,
        "word_count": len(re.findall(r"\b\w+\b", raw)),
    }


def compute_multi_isotope_weights(
    tournament_models: Mapping[str, Mapping[str, Any]],
    isotope_tags: Sequence[str],
    *,
    temperature_power: float = 2.5,
    min_score_floor: float = 60.0,
    max_single_share: float = 0.55,
) -> Dict[str, Any]:
    """Derive N-isotope Isotope Fusion weights directly from GEM tournament analytics.

    Composite utility per isotope:
      U_m = mean_score_m * (0.70 + 0.30 * mean_phi4_m) * (1.0 + 0.20 * pass_rate_m)
    Isotopes falling below `min_score_floor` (e.g., catastrophic hijack) receive
    0 weight so failed fine-tunes never poison the fused brain. Surviving isotopes
    are weighted proportionally to U_m^temperature_power with a cap at
    `max_single_share` so multi-pillar diversity is preserved cleanly.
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

    # Fallback: if fewer than 2 clear floor, take top 2 by utility
    if len(raw_eligible) < 2:
        top2 = sorted(isotope_tags, key=lambda t: utilities.get(t, 0.0), reverse=True)[:2]
        raw_eligible = {t: max(1e-6, utilities.get(t, 1.0)) ** float(temperature_power) for t in top2}
        excluded = [t for t in isotope_tags if t not in raw_eligible]

    # Normalize and enforce max_single_share iteratively
    total = sum(raw_eligible.values())
    weights = {t: (raw_eligible.get(t, 0.0) / total) if t in raw_eligible else 0.0 for t in isotope_tags}
    if len(raw_eligible) >= 2 and max_single_share < 1.0:
        for _ in range(8):
            over = [t for t, w in weights.items() if w > max_single_share + 1e-9]
            if not over:
                break
            excess = sum(weights[t] - max_single_share for t in over)
            for t in over:
                weights[t] = max_single_share
            under = [t for t in raw_eligible if weights[t] < max_single_share - 1e-9]
            if not under:
                break
            u_sum = sum(weights[t] for t in under)
            if u_sum <= 0.0:
                for t in under:
                    weights[t] += excess / len(under)
            else:
                for t in under:
                    weights[t] += excess * (weights[t] / u_sum)
        # Re-normalize strictly to 1.0
        s = sum(weights.values())
        weights = {t: round(w / s, 4) for t, w in weights.items()}
        # Absorb rounding drift on largest weight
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


class ClaireEvolutionLedger(LaurenEvolutionLedger):
    """SHA-384 chained persistent memory & evolution ledger for Claire."""

    def __init__(self, ledger_path: str | Path = DEFAULT_CLAIRE_LEDGER) -> None:
        super().__init__(ledger_path)


def run_claire_isotope_tournament(
    models: Sequence[str],
    *,
    suite: Optional[Sequence[Mapping[str, Any]]] = None,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    ledger: Optional[ClaireEvolutionLedger] = None,
    checkpoint_path: Optional[str | Path] = None,
    unload_after_model: bool = False,
    infer_fn: Optional[Callable[[str, str, str], Dict[str, Any]]] = None,
    verbose: bool = True,
) -> Dict[str, Any]:
    """Run specialist Qwen3.5-4B research isotopes through GEM distributional analytics."""
    tasks = list(suite or CLAIRE_DUEL_SUITE)
    per_model: Dict[str, Any] = {}
    task_winners: List[Dict[str, Any]] = []

    ckpt_p = Path(checkpoint_path) if checkpoint_path else None
    if ckpt_p is not None and ckpt_p.is_file():
        try:
            prev = json.loads(ckpt_p.read_text(encoding="utf-8"))
            if isinstance(prev.get("models"), dict):
                for pm, pst in prev["models"].items():
                    if pm in models and isinstance(pst, dict) and len(pst.get("rows") or []) == len(tasks):
                        per_model[pm] = pst
                        if verbose:
                            print(f"  [GEM-claire] Resumed cached tournament rows for {pm} (score={pst.get('mean_score')})", flush=True)
        except Exception:
            pass

    for m in models:
        if m in per_model:
            continue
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
                is_claire_tag = m.lower().startswith("claire:") and "isotope" not in m.lower()
                sys_p = "" if is_claire_tag else CLAIRE_CORE_SYSTEM_PROMPT
                resp = query_ollama_with_gem_optics(
                    m,
                    str(t["prompt"]),
                    system_prompt=sys_p,
                    ollama_base=ollama_base,
                    temperature=0.35 if t["mode"] in ("math", "code") else 0.45,
                    num_predict=480 if t["mode"] in ("code", "formal_systems", "experiments") else 340,
                    think=False,
                    timeout_s=600,
                )
            txt = str(resp.get("content") or "").strip()
            optics = dict(resp.get("optics") or {})
            aud = audit_claire_output(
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
                "elapsed_s": resp.get("elapsed_s", 0.0),
                "optics": optics,
                "text": txt,
            }
            rows.append(row)
            if verbose:
                print(
                    f"  [GEM-claire] {m:30s} | {t['id']:28s} | score={aud['score']:3d} "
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
        if ckpt_p is not None:
            ckpt_p.parent.mkdir(parents=True, exist_ok=True)
            ckpt_p.write_text(json.dumps({"models": per_model, "n_tasks": len(tasks)}, indent=2) + "\n", encoding="utf-8")
        if unload_after_model and infer_fn is None:
            try:
                subprocess.run(["ollama", "stop", m], capture_output=True, text=True, timeout=15, check=False)
            except Exception:
                pass

    for idx, t in enumerate(tasks):
        best_m = ""
        best_row: Optional[Dict[str, Any]] = None
        best_val = -1.0
        for m in models:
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
        "contract": CLAIRE_CONTRACT,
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


def build_claire_modelfile(
    brain_gguf: str | Path,
    *,
    mmproj_gguf: Optional[str | Path] = None,
    ledger: Optional[ClaireEvolutionLedger] = None,
    generation: int = 1,
    temperature: float = 0.40,
) -> str:
    """Build an Ollama Modelfile for Claire with native Qwen3.5 renderer + vision."""
    lines = [
        f"FROM {Path(brain_gguf).resolve()}",
    ]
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
    sys_block = CLAIRE_CORE_SYSTEM_PROMPT
    if ledger is not None:
        evolved = ledger.summarize_for_system_prompt(max_items=2)
        if evolved:
            sys_block = f"{sys_block}\n{evolved}"
    sys_block = f"{sys_block}\n\n[Claire Brain Generation: v{int(generation)} | Process: {ISOTOPE_FUSION_NAME}]"
    safe_sys = sys_block.replace('"""', "'''")
    lines.append(f'SYSTEM """{safe_sys}"""')
    return "\n".join(lines) + "\n"


def get_claire_generation(history_path: str | Path = DEFAULT_CLAIRE_HISTORY) -> int:
    hp = Path(history_path)
    if not hp.is_file():
        return 0
    try:
        data = json.loads(hp.read_text(encoding="utf-8"))
        return int(data.get("current_generation", 0))
    except Exception:
        return 0


def record_claire_evolution_event(
    event: Mapping[str, Any],
    *,
    history_path: str | Path = DEFAULT_CLAIRE_HISTORY,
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


def claire_ask(
    prompt: str,
    *,
    mode: str = "general",
    images: Sequence[str | Path] = (),
    required_groups: Sequence[Tuple[str, Sequence[str]]] = (),
    model: str = DEFAULT_CLAIRE_MODEL,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    ledger: Optional[ClaireEvolutionLedger] = None,
    max_retries: int = 2,
    record_win: bool = True,
    infer_fn: Optional[Callable[[str, str], Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Ask Claire with GEM logprob optics, pixel-grounded vision, and 0-token verification."""
    led = ledger if ledger is not None else ClaireEvolutionLedger()
    has_images = bool(images)
    exemplars = [] if has_images else led.retrieve_exemplars(mode=mode, limit=2, min_score=90)
    full_prompt = str(prompt).strip()
    if exemplars:
        ex_lines = ["Reference verified GEM answers (match scientific precision, do not copy verbatim):"]
        for ex in exemplars:
            ex_lines.append(f"- [{ex.get('mode')}] {str(ex.get('output', ''))[:160]}")
        full_prompt = "\n".join(ex_lines) + "\n\nQuestion:\n" + full_prompt

    # Pixel-grounded override eliminates system-prompt slogan bleed on screenshots
    sys_override = CLAIRE_VISION_SYSTEM_PROMPT if has_images else ""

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
                temperature=0.30 if (mode in ("math", "code") or has_images) else 0.42,
                num_predict=650 if mode in ("code", "formal_systems", "experiments") else 420,
                think=False,
                timeout_s=480,
            )
        txt = str(resp.get("content") or "").strip()
        optics = dict(resp.get("optics") or {})
        aud = audit_claire_output(txt, mode=mode, required_groups=required_groups)
        attempts_log.append({
            "attempt": attempt,
            "score": aud["score"],
            "clean": aud["clean"],
            "violations": aud["violations"],
            "mean_phi4": optics.get("mean_phi4", 0.0),
            "mean_a_tau": optics.get("mean_a_tau", 0.0),
            "elapsed_s": resp.get("elapsed_s", 0.0),
        })
        if aud["score"] > best_audit["score"] or (aud["clean"] and not best_audit["clean"]):
            best_text = txt
            best_audit = aud
            best_optics = optics
        if aud["clean"]:
            break
        cur_prompt = (
            f"{full_prompt}\n\n"
            f"Previous draft failed deterministic verification: {', '.join(aud['violations'])}. "
            f"Fix every issue directly with zero em dashes and exact Frontier AI Lab terminology."
        )

    if record_win and best_audit.get("clean") and best_text:
        led.append_entry(
            kind="verified_inference",
            mode="vision" if has_images else mode,
            prompt=prompt,
            output=best_text,
            score=int(best_audit["score"]),
            clean=True,
            source_model=model,
            optics=best_optics,
            generation=max(1, get_claire_generation()),
        )

    out = {
        "contract": CLAIRE_CONTRACT,
        "process_name": ISOTOPE_FUSION_NAME,
        "technical_name": ISOTOPE_FUSION_TECHNICAL_NAME,
        "model": model,
        "mode": "vision" if has_images else mode,
        "text": best_text,
        "clean": bool(best_audit.get("clean")),
        "score": int(best_audit.get("score", 0)),
        "violations": list(best_audit.get("violations", [])),
        "code_check": best_audit.get("code_check"),
        "optics": best_optics,
        "attempts": len(attempts_log),
        "attempt_history": attempts_log,
        "exemplars_used": len(exemplars),
        "vision_pixel_grounded": has_images,
        "constitutional": constitutional_metadata(),
    }
    out["receipt_sha384"] = canonical_sha384(out)
    return out


def evolve_claire_brain(
    *,
    brain_gguf: Optional[str | Path] = None,
    mmproj_gguf: Optional[str | Path] = None,
    ledger_path: str | Path = DEFAULT_CLAIRE_LEDGER,
    history_path: str | Path = DEFAULT_CLAIRE_HISTORY,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Promote Claire to next generation ONLY when paired McNemar gate confirms no regressions."""
    led = ClaireEvolutionLedger(ledger_path)
    entries = led.load_entries()
    cur_gen = max(1, get_claire_generation(history_path))
    next_gen = cur_gen + 1

    b_gguf = Path(brain_gguf) if brain_gguf else (DEFAULT_CLAIRE_ROOT / "claire-brain-qwen35-4b-Q4_K_M.gguf")
    if not b_gguf.is_file():
        alt = DEFAULT_CLAIRE_ROOT / "claire-brain-qwen35-4b-Q8_0.gguf"
        if alt.is_file():
            b_gguf = alt
    m_gguf = Path(mmproj_gguf) if mmproj_gguf else (DEFAULT_CLAIRE_ROOT / "isotopes" / "mmproj-Qwen3.5-4B-BF16.gguf")

    modelfile_next = build_claire_modelfile(
        b_gguf,
        mmproj_gguf=m_gguf if m_gguf.is_file() else None,
        ledger=led,
        generation=next_gen,
    )
    if dry_run:
        return {
            "contract": CLAIRE_CONTRACT,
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
        raise FileNotFoundError(f"Claire brain GGUF not found at {b_gguf}. Build Claire first via build_claire_brain.py.")

    cand_tag = f"claire:v{next_gen}-cand"
    register_ollama_model(cand_tag, modelfile_next)

    duel = run_claire_isotope_tournament(
        [DEFAULT_CLAIRE_MODEL, cand_tag],
        ollama_base=ollama_base,
        ledger=None,
        verbose=False,
    )
    cur_stats = duel["models"][DEFAULT_CLAIRE_MODEL]
    cand_stats = duel["models"][cand_tag]
    b01 = sum(1 for a, b in zip(cur_stats["rows"], cand_stats["rows"]) if (not a["clean"]) and b["clean"])
    b10 = sum(1 for a, b in zip(cur_stats["rows"], cand_stats["rows"]) if a["clean"] and (not b["clean"]))
    p_val = round(float(mcnemar_exact_p(b01, b10)), 6)
    score_delta = round(float(cand_stats["mean_score"]) - float(cur_stats["mean_score"]), 2)
    promoted = bool(b10 == 0 and score_delta >= 0.0 and cand_stats["pass_rate"] >= cur_stats["pass_rate"])

    if promoted:
        register_ollama_model(f"claire:v{next_gen}", modelfile_next)
        register_ollama_model(DEFAULT_CLAIRE_MODEL, modelfile_next)
        record_claire_evolution_event(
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
        "contract": CLAIRE_CONTRACT,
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


def get_claire_status(
    *,
    root: str | Path = DEFAULT_CLAIRE_ROOT,
    ledger_path: str | Path = DEFAULT_CLAIRE_LEDGER,
    history_path: str | Path = DEFAULT_CLAIRE_HISTORY,
) -> Dict[str, Any]:
    """Return grounded disk + Ollama + evolution ledger status for Claire."""
    r = Path(root)
    led = ClaireEvolutionLedger(ledger_path)
    entries = led.load_entries()
    ollama_tags: List[str] = []
    try:
        proc = subprocess.run(["ollama", "list"], capture_output=True, text=True, timeout=10, check=False)
        for line in proc.stdout.splitlines()[1:]:
            parts = line.split()
            if parts and "claire" in parts[0].lower():
                ollama_tags.append(parts[0])
    except Exception:
        pass

    ggufs = sorted(str(p) for p in r.glob("*.gguf")) if r.is_dir() else []
    mmproj = r / "isotopes" / "mmproj-Qwen3.5-4B-BF16.gguf"
    return {
        "contract": CLAIRE_CONTRACT,
        "process_name": ISOTOPE_FUSION_NAME,
        "technical_name": ISOTOPE_FUSION_TECHNICAL_NAME,
        "name": "Claire",
        "role": "LLM Research Scientist & Principal GEM Expert (Nuclide Research)",
        "generation": get_claire_generation(history_path),
        "ollama_tags": ollama_tags,
        "brain_ggufs": ggufs,
        "vision_mmproj_ready": mmproj.is_file(),
        "evolution_ledger_entries": len(entries),
        "ledger_path": str(ledger_path),
        "history_path": str(history_path),
        "constitutional": constitutional_metadata(),
    }
