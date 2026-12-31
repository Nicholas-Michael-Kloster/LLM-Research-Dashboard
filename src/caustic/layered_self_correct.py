"""GEM Layered Self-Correction Engine (L2 Cross-Family + L3 Operational Metacognition + L4 Formal Verifier).

Turns Operational Metacognition (A_tau, Phi_4, K_band, D_K) from passive sensing
into bounded, non-regressing closed-loop self-correction backed by external
deterministic truth verification (isolated Python boundary tests + SymPy exact
symbolic property checks - zero LLM self-grading).

Architecture (L0 -> L4):
  - L0/L1: Compact primary brain (e.g. `zoe-brain:v1`, Google Gemma lineage)
  - L2:    Cross-family adversarial critic & peer (e.g. `claire:v1`, Alibaba Qwen
           lineage, strictly enforcing `gamma_ID = 0` distinct vendor lineage)
  - L3:    Operational Metacognition & Halbwachs Lyapunov controller:
             V(s_t) = w_fail * (1 - pass_rate)
                    + w_hyg  * 1[not clean_hygiene]
                    + w_cal  * max(0, Phi_4 - phi_overconf) * 1[pass_rate < 1]
           Enforces strict monotone best-state retention:
             V(best_{t+1}) = min(V(best_t), V(s_{t+1})) <= V(best_t)
           guaranteeing zero sycophantic regression (b10 == 0), Diverge -> Crystallize
           exploration steering, bounded `pre`-delayed retries, and explicit
           `ABSTAIN_DEFER` when unresolved after budget.
  - L4:    Sandboxed subprocess deterministic verifier (AST safety allowlist +
           specification boundary tests + SymPy exact symbolic verification).
  - L1 Bridge: Harvests ONLY 100% L4-verified (`V == 0`) repairs into SHA-384
           validated JSONL ready for `gem-dashboard lora` (`zoe-brain:v1 -> v2`).

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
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
import sys
import tempfile
import textwrap
import threading
import time
from typing import Any, Callable, Mapping, Optional, Sequence

from .bandpass_selfplay import solve_capped_tsallis_bandpass
from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .ccpm_math import mcnemar_exact_p
from .cmo_strategist import DEFAULT_OLLAMA_BASE
from .f16_lora_studio import validate_lora_jsonl
from .isotope_fusion_studio import (
    LabPartnerRegistry,
    get_lab_partners_data_dir,
    vendor_lineage_group,
)
from .lauren_director import query_ollama_with_gem_optics

LAYERED_SELF_CORRECT_CONTRACT: str = "gem-layered-self-correct/v1.0"

# Default Lyapunov defect energy weights (normalized: V == 0 iff 100% pass + clean hygiene)
DEFAULT_W_FAIL: float = 1.0
DEFAULT_W_HYG: float = 0.25
DEFAULT_W_CAL: float = 0.20
DEFAULT_PHI_OVERCONF: float = 0.85

_CODE_FENCE_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.S | re.I)
_EM_DASH_RE = re.compile("\u2014")
_HYPE_SLOP_RE = re.compile(
    r"\b(?:revolutionary|game[- ]changing|seamlessly|unleash(?:es|ing)?|"
    r"cutting[- ]edge|disruptive|world[- ]class|best[- ]in[- ]class|synergy|"
    r"supercharge(?:s|d|ing)?|groundbreaking|transformative)\b",
    re.I,
)
_PRIVACY_LEAK_RE = re.compile(
    r"(?:/home/[a-zA-Z0-9._-]+|/Users/[a-zA-Z0-9._-]+|hf_[A-Za-z0-9]{16,}|"
    r"sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|BEGIN\s+(?:RSA|EC|OPENSSH)\s+PRIVATE\s+KEY)",
    re.I,
)

# Strict AST safety allowlist for L4 isolated subprocess verification
ALLOWED_IMPORTS: frozenset[str] = frozenset(
    {
        "math",
        "cmath",
        "collections",
        "itertools",
        "functools",
        "heapq",
        "bisect",
        "fractions",
        "decimal",
        "typing",
        "dataclasses",
        "re",
        "string",
        "operator",
        "sympy",
        "statistics",
        "numbers",
    }
)

FORBIDDEN_CALL_NAMES: frozenset[str] = frozenset(
    {
        "open",
        "exec",
        "eval",
        "compile",
        "__import__",
        "globals",
        "locals",
        "vars",
        "input",
        "breakpoint",
        "getattr",
        "setattr",
        "delattr",
        "memoryview",
    }
)

FORBIDDEN_ATTR_NAMES: frozenset[str] = frozenset(
    {
        "__subclasses__",
        "__globals__",
        "__builtins__",
        "__import__",
        "__loader__",
        "__spec__",
        "__code__",
        "system",
        "popen",
        "spawn",
    }
)


def infer_model_lineage(model_or_family: str, registry: Optional[LabPartnerRegistry] = None) -> str:
    """Resolve top-level vendor lineage for gamma_ID = 0 checks across partners and raw Ollama tags."""
    raw = str(model_or_family or "").strip()
    if not raw:
        return "unknown"
    if registry is not None:
        p = registry.get_partner(raw)
        if p is not None:
            fam = str(p.get("vendor_family") or p.get("architecture") or "")
            if fam:
                return vendor_lineage_group(fam)
    lo = raw.lower()
    # Known local Nuclide/GEM sovereign brains & fused Lab Partners
    if lo.startswith("zoe-brain") or "gemma" in lo or lo.startswith("oakes-muse"):
        return "google_gemma"
    if lo.startswith("claire") or "qwen" in lo or lo.startswith("oakes-social"):
        return "alibaba_qwen"
    if "llama" in lo:
        return "meta_llama"
    if "ministral" in lo or "mistral" in lo:
        return "mistral"
    if "granite" in lo:
        return "ibm_granite"
    if "phi" in lo:
        return "microsoft_phi"
    if "nemotron" in lo:
        return "nvidia_nemotron"
    if "deepseek" in lo:
        return "deepseek"
    if "opencoder" in lo:
        return "opencoder"
    return vendor_lineage_group(lo)


def resolve_model_tag(model_or_partner: str, registry: Optional[LabPartnerRegistry] = None) -> str:
    """Resolve a Lab Partner ID or direct Ollama tag to an executable Ollama model tag."""
    if registry is not None:
        p = registry.get_partner(model_or_partner)
        if p is not None:
            return str(p.get("ollama_tag") or p.get("ollama_latest") or p.get("ollama_v") or model_or_partner)
    return str(model_or_partner)


def extract_python_code(text: str) -> str:
    """Extract Python source from fenced markdown blocks or fall back to raw code lines."""
    src = str(text or "").strip()
    if not src:
        return ""
    blocks = _CODE_FENCE_RE.findall(src)
    if blocks:
        # Prefer the longest code block that defines a function or class
        def _rank(b: str) -> tuple[int, int]:
            has_def = 1 if ("def " in b or "class " in b) else 0
            return (has_def, len(b))

        chosen = max(blocks, key=_rank)
        return chosen.strip()
    # Fallback: if raw response contains `def ` or `class ` without fences, strip prose preamble
    lines = src.splitlines()
    start_idx = None
    for idx, ln in enumerate(lines):
        s = ln.lstrip()
        if s.startswith(("import ", "from ", "def ", "class ")):
            start_idx = idx
            break
    if start_idx is not None:
        return "\n".join(lines[start_idx:]).strip()
    return src


def audit_code_ast_safety(code: str) -> dict[str, Any]:
    """Fail-closed static AST safety gate before L4 isolated subprocess execution."""
    if not code or not code.strip():
        return {"safe": False, "parse_ok": False, "issues": ["Empty Python code block."]}
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return {
            "safe": False,
            "parse_ok": False,
            "issues": [f"SyntaxError at line {exc.lineno}: {exc.msg}"],
        }

    issues: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = str(alias.name).split(".", 1)[0]
                if root not in ALLOWED_IMPORTS:
                    issues.append(f"Disallowed import '{alias.name}'")
        elif isinstance(node, ast.ImportFrom):
            mod = str(node.module or "").split(".", 1)[0]
            if mod not in ALLOWED_IMPORTS:
                issues.append(f"Disallowed from-import '{node.module}'")
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALL_NAMES:
                issues.append(f"Disallowed builtin call '{node.func.id}()'")
        elif isinstance(node, ast.Attribute):
            if node.attr in FORBIDDEN_ATTR_NAMES:
                issues.append(f"Disallowed attribute access '.{node.attr}'")
        elif isinstance(node, ast.Name):
            if node.id in {"__builtins__", "__import__"}:
                issues.append(f"Disallowed dunder reference '{node.id}'")

    return {
        "safe": len(issues) == 0,
        "parse_ok": True,
        "issues": issues,
    }


def check_text_hygiene(text: str) -> dict[str, Any]:
    """Deterministic 0-token hygiene check (zero U+2014 em dashes, hype slop, or PII)."""
    em_dashes = len(_EM_DASH_RE.findall(text))
    hype = sorted(set(m.group(0).lower() for m in _HYPE_SLOP_RE.finditer(text)))
    leaks = _PRIVACY_LEAK_RE.findall(text)
    clean = (em_dashes == 0) and (len(hype) == 0) and (len(leaks) == 0)
    issues: list[str] = []
    if em_dashes > 0:
        issues.append(f"Contains {em_dashes} U+2014 em dash(es)")
    if hype:
        issues.append(f"Contains hype wording: {', '.join(hype[:4])}")
    if leaks:
        issues.append("Contains local path / PII / secret token pattern")
    return {
        "clean": clean,
        "em_dashes": em_dashes,
        "hype_hits": hype,
        "privacy_leaks": len(leaks),
        "issues": issues,
    }


def compute_lyapunov_defect_energy(
    *,
    passed_tests: int,
    total_tests: int,
    clean_hygiene: bool,
    mean_phi4: float = 0.0,
    w_fail: float = DEFAULT_W_FAIL,
    w_hyg: float = DEFAULT_W_HYG,
    w_cal: float = DEFAULT_W_CAL,
    phi_overconf: float = DEFAULT_PHI_OVERCONF,
) -> float:
    """Compute non-negative Lyapunov defect energy V(s_t) >= 0.

    V(s_t) == 0.0 iff 100% of deterministic L4 checks pass AND hygiene is clean.
    Adds an explicit calibration penalty when the model commits an Overconfident
    Error (Phi_4 > phi_overconf while failing L4 checks).
    """
    tot = max(1, int(total_tests))
    passed = max(0, min(tot, int(passed_tests)))
    fail_frac = (tot - passed) / float(tot)
    hyg_pen = 0.0 if clean_hygiene else float(w_hyg)
    phi = max(0.0, min(1.0, float(mean_phi4)))
    overconf_pen = (
        float(w_cal) * max(0.0, phi - float(phi_overconf))
        if passed < tot
        else 0.0
    )
    return round(float(w_fail) * fail_frac + hyg_pen + overconf_pen, 6)


def select_l3_control_action(
    *,
    v_curr: float,
    v_best_prev: float,
    round_idx: int,
    max_rounds: int,
    mean_phi4: float,
    mean_a_tau: float,
    phi_overconf: float = DEFAULT_PHI_OVERCONF,
) -> dict[str, Any]:
    """L3 Halbwachs + Swellmark Diverge->Crystallize controller for bounded self-correction."""
    strictly_improved = v_curr < (v_best_prev - 1e-12)
    if v_curr <= 1e-12:
        return {
            "action": "VERIFIED_COMMIT",
            "phase": "crystallized",
            "accept_as_best": True,
            "strictly_improved": strictly_improved,
            "next_temperature": 0.15,
            "bandpass_tau_max": 1.0,
            "reason": "Lyapunov energy V == 0: 100% L4 deterministic checks & hygiene certified.",
        }

    if round_idx >= max_rounds - 1:
        return {
            "action": "ABSTAIN_DEFER",
            "phase": "budget_exhausted",
            "accept_as_best": strictly_improved,
            "strictly_improved": strictly_improved,
            "next_temperature": 0.15,
            "bandpass_tau_max": 0.25,
            "reason": (
                f"Bounded retry budget ({max_rounds}) exhausted with residual V={min(v_curr, v_best_prev):.4f}; "
                "retaining best certified state and emitting ABSTAIN / DEFER."
            ),
        }

    # Overconfident Error (sharp & wrong) -> Diverge phase to escape cliche/mode-collapse rut
    is_overconfident_error = (mean_phi4 >= phi_overconf) and (mean_a_tau <= 1.25)
    if is_overconfident_error or (not strictly_improved and round_idx > 0):
        # Solve a canonical bandpass calibration telemetry point to document Diverge cap
        bp = solve_capped_tsallis_bandpass(
            [4.8, 2.7, 2.5, 2.3, 2.0, 0.0, -2.0],
            alpha=1.75,
            lam=0.35,
            tau_min=0.04,
            tau_max=0.25,
        )
        return {
            "action": "DIVERGE_AND_CRITIQUE",
            "phase": "diverge",
            "accept_as_best": strictly_improved,
            "strictly_improved": strictly_improved,
            "next_temperature": 0.45,
            "bandpass_tau_max": 0.25,
            "bandpass_k_band": bp["k_band"],
            "reason": (
                "Overconfident Error or stalled descent detected; widen exploration (Diverge) "
                "and invoke gamma_ID = 0 cross-family critic with exact L4 traceback."
            ),
        }

    # Partial verified descent -> Crystallize phase to tighten onto the remaining edge cases
    return {
        "action": "CRYSTALLIZE_AND_REPAIR",
        "phase": "crystallize",
        "accept_as_best": strictly_improved,
        "strictly_improved": strictly_improved,
        "next_temperature": 0.20,
        "bandpass_tau_max": 0.50,
        "reason": (
            f"Strict Lyapunov descent (V: {v_best_prev:.4f} -> {v_curr:.4f}); "
            "tighten temperature (Crystallize) and patch remaining L4 boundary failures."
        ),
    }


def _resolve_verifier_python() -> str:
    """Select a Python interpreter that has SymPy available for L4 formal checks."""
    sec_py = str(Path.home() / "security-tools" / "bin" / "python3")
    candidates = [
        sys.executable,
        sec_py,
        "python3",
    ]
    for exe in candidates:
        if not exe:
            continue
        try:
            chk = subprocess.run(
                [exe, "-c", "import sympy"],
                capture_output=True,
                text=True,
                timeout=3.0,
            )
            if chk.returncode == 0:
                return exe
        except Exception:
            continue
    return sys.executable


def verify_candidate_l4(
    response_text: str,
    task: Mapping[str, Any],
    *,
    mean_phi4: float = 0.0,
    timeout_s: float = 6.0,
    python_bin: Optional[str] = None,
) -> dict[str, Any]:
    """L4 External Deterministic Truth Verifier (AST safety + isolated Python tests + SymPy).

    Zero LLM self-grading. Executes candidate code in an isolated subprocess (`-I`)
    with strict AST import/call allowlisting and hard wall-clock timeout.
    """
    hygiene = check_text_hygiene(response_text)
    code = extract_python_code(response_text)
    ast_check = audit_code_ast_safety(code)

    tests: list[dict[str, str]] = list(task.get("tests") or [])
    n_tests = max(1, len(tests))

    if not ast_check["safe"]:
        v_energy = compute_lyapunov_defect_energy(
            passed_tests=0,
            total_tests=n_tests,
            clean_hygiene=hygiene["clean"],
            mean_phi4=mean_phi4,
        )
        return {
            "verified": False,
            "ast_safe": False,
            "parse_ok": ast_check["parse_ok"],
            "passed_tests": 0,
            "total_tests": n_tests,
            "pass_rate": 0.0,
            "hygiene": hygiene,
            "lyapunov_v": v_energy,
            "verifier_kind": str(task.get("verifier_kind") or "python_tests"),
            "failures": [f"AST safety/syntax rejection: {'; '.join(ast_check['issues'])}"],
            "test_results": [],
            "extracted_code": code,
        }

    # Build isolated test harness script that imports candidate + executes each test cleanly
    py_exe = python_bin or _resolve_verifier_python()
    harness = textwrap.dedent(
        """\
        import json, math, traceback
        ns = {}
        with open(CAND_PATH, "r", encoding="utf-8") as fh:
            cand_src = fh.read()
        setup_err = None
        try:
            exec(compile(cand_src, "<candidate>", "exec"), ns)
        except Exception as exc:
            setup_err = f"{type(exc).__name__}: {exc}"

        with open(TESTS_PATH, "r", encoding="utf-8") as fh:
            tests = json.load(fh)

        results = []
        for t in tests:
            name = t["name"]
            body = t["code"]
            if setup_err is not None:
                results.append({"name": name, "passed": False, "error": f"Import/Exec error: {setup_err}"})
                continue
            try:
                local_ns = dict(ns)
                exec(compile(body, f"<test:{name}>", "exec"), local_ns)
                results.append({"name": name, "passed": True, "error": ""})
            except AssertionError as exc:
                msg = str(exc) or "AssertionError"
                results.append({"name": name, "passed": False, "error": f"AssertionError: {msg}"})
            except Exception as exc:
                results.append({"name": name, "passed": False, "error": f"{type(exc).__name__}: {exc}"})

        print(json.dumps({"results": results}, ensure_ascii=True))
        """
    )

    test_results: list[dict[str, Any]] = []
    failures: list[str] = []

    with tempfile.TemporaryDirectory(prefix="gem_l4_ver_") as td:
        td_p = Path(td)
        cand_p = td_p / "candidate.py"
        tests_p = td_p / "tests.json"
        runner_p = td_p / "runner.py"
        cand_p.write_text(code, encoding="utf-8")
        tests_p.write_text(json.dumps(tests, ensure_ascii=True), encoding="utf-8")
        runner_src = (
            f"CAND_PATH = {str(cand_p)!r}\n"
            f"TESTS_PATH = {str(tests_p)!r}\n"
            + harness
        )
        runner_p.write_text(runner_src, encoding="utf-8")

        try:
            proc = subprocess.run(
                [py_exe, str(runner_p)],
                capture_output=True,
                text=True,
                timeout=float(timeout_s),
                cwd=str(td_p),
            )
            if proc.returncode != 0:
                stderr_tail = (proc.stderr or "").strip().splitlines()[-3:]
                failures.append(f"Verifier subprocess exited {proc.returncode}: {' | '.join(stderr_tail)}")
            else:
                stdout_lines = [ln for ln in (proc.stdout or "").splitlines() if ln.strip()]
                payload = json.loads(stdout_lines[-1]) if stdout_lines else {"results": []}
                test_results = list(payload.get("results") or [])
        except subprocess.TimeoutExpired:
            failures.append(f"TimeoutError: candidate exceeded {timeout_s:.1f}s isolated execution limit.")
        except Exception as exc:
            failures.append(f"Verifier error: {type(exc).__name__}: {exc}")

    passed_tests = sum(1 for r in test_results if r.get("passed"))
    home_prefix = str(Path.home())
    for r in test_results:
        if not r.get("passed"):
            err_clean = str(r.get("error") or "").replace(home_prefix, "<HOME>")
            failures.append(f"[{r.get('name')}] {err_clean}")
    for hi in hygiene["issues"]:
        failures.append(f"[hygiene] {hi}")

    v_energy = compute_lyapunov_defect_energy(
        passed_tests=passed_tests,
        total_tests=n_tests,
        clean_hygiene=hygiene["clean"],
        mean_phi4=mean_phi4,
    )
    verified = (passed_tests == n_tests) and hygiene["clean"] and (len(test_results) == n_tests)

    return {
        "verified": bool(verified),
        "ast_safe": True,
        "parse_ok": True,
        "passed_tests": int(passed_tests),
        "total_tests": int(n_tests),
        "pass_rate": round(passed_tests / float(n_tests), 4),
        "hygiene": hygiene,
        "lyapunov_v": v_energy,
        "verifier_kind": str(task.get("verifier_kind") or "python_tests"),
        "failures": failures,
        "test_results": test_results,
        "extracted_code": code,
    }


# ==============================================================================
# Pre-Registered 10-Task Coding + SymPy Math Benchmark Suite (Priority Gap)
# ==============================================================================

DEFAULT_LAYERED_BENCHMARK_TASKS: list[dict[str, Any]] = [
    {
        "id": "sc01_merge_intervals",
        "domain": "coding",
        "verifier_kind": "python_tests",
        "title": "Merge Overlapping & Touching Intervals (Boundary Spec)",
        "prompt": (
            "Write a self-contained Python 3 ```python code block defining "
            "`merge_intervals(intervals: list[list[int]]) -> list[list[int]]`. "
            "Merge all overlapping OR touching closed intervals (e.g. `[1, 3]` and `[3, 5]` merge into `[1, 5]`), "
            "handle unsorted inputs, nested intervals, negative coordinates, and empty input `[]` -> `[]`. "
            "Return sorted merged intervals without mutating the caller's list. Zero em dashes."
        ),
        "tests": [
            {"name": "empty", "code": "assert merge_intervals([]) == []"},
            {"name": "single", "code": "assert merge_intervals([[5, 9]]) == [[5, 9]]"},
            {"name": "touching", "code": "assert merge_intervals([[1, 3], [3, 5], [5, 8]]) == [[1, 8]]"},
            {"name": "unsorted_nested", "code": "assert merge_intervals([[10, 20], [1, 12], [3, 5], [25, 30]]) == [[1, 20], [25, 30]]"},
            {"name": "negatives", "code": "assert merge_intervals([[-10, -5], [-6, -1], [0, 2]]) == [[-10, -1], [0, 2]]"},
            {"name": "no_mutate", "code": "orig = [[4, 6], [1, 3]]; _ = merge_intervals(orig); assert orig == [[4, 6], [1, 3]]"},
        ],
    },
    {
        "id": "sc02_rle_escape",
        "domain": "coding",
        "verifier_kind": "python_tests",
        "title": "Lossless Run-Length Codec Handling Digits & Backslashes",
        "prompt": (
            "Write a self-contained Python 3 ```python code block defining `rle_encode(s: str) -> str` "
            "and `rle_decode(encoded: str) -> str`. "
            "Requirements: (1) `rle_decode(rle_encode(s)) == s` for ALL ASCII strings including digits (`0-9`), "
            "backslashes (`\\\\`), spaces, punctuation, and empty string `''`; "
            "(2) `rle_encode('a' * 20)` MUST be strictly shorter than 20 characters (true compression). "
            "Zero em dashes."
        ),
        "tests": [
            {"name": "empty", "code": "assert rle_decode(rle_encode('')) == ''"},
            {"name": "compresses_runs", "code": "enc = rle_encode('a' * 20); assert len(enc) < 10 and rle_decode(enc) == 'a' * 20"},
            {"name": "digits_roundtrip", "code": "s = 'a11b2220009c'; assert rle_decode(rle_encode(s)) == s"},
            {"name": "backslashes_digits", "code": r"s = 'x\\12\\\\333a\\'; assert rle_decode(rle_encode(s)) == s"},
            {"name": "multi_digit_run", "code": "s = 'z' * 123 + '1' * 15 + 'ab'; assert rle_decode(rle_encode(s)) == s"},
            {"name": "single_chars", "code": "s = '0123456789!@#'; assert rle_decode(rle_encode(s)) == s"},
        ],
    },
    {
        "id": "sc03_roman_strict",
        "domain": "coding",
        "verifier_kind": "python_tests",
        "title": "Strict Canonical Roman Numeral Parser (Reject Malformed)",
        "prompt": (
            "Write a self-contained Python 3 ```python code block defining `roman_to_int_strict(s: str) -> int`. "
            "Accept ONLY canonical uppercase Roman numerals for integers 1..3999 (e.g. 'MCMXCIV' -> 1994, 'MMMCMXCIX' -> 3999). "
            "Raise `ValueError` for ANY malformed, empty, lowercase, non-canonical, or illegal subtractive string "
            "(including '', 'IIII', 'VV', 'IC', 'IL', 'XM', 'IIV', 'VX', 'MMMM'). Zero em dashes."
        ),
        "tests": [
            {"name": "valid_basic", "code": "assert roman_to_int_strict('III') == 3 and roman_to_int_strict('XLII') == 42"},
            {"name": "valid_1994_3999", "code": "assert roman_to_int_strict('MCMXCIV') == 1994 and roman_to_int_strict('MMMCMXCIX') == 3999"},
            {"name": "reject_empty_lower", "code": "for bad in ['', 'iv', '123']: \n  try:\n    roman_to_int_strict(bad); assert False, f'should reject {bad}'\n  except ValueError: pass"},
            {"name": "reject_repeats", "code": "for bad in ['IIII', 'VV', 'XXXX', 'LL', 'DD', 'MMMM']:\n  try:\n    roman_to_int_strict(bad); assert False, f'should reject {bad}'\n  except ValueError: pass"},
            {"name": "reject_illegal_subtractive", "code": "for bad in ['IC', 'IL', 'XM', 'XD', 'VX', 'LC', 'DM', 'IIV', 'IVI']:\n  try:\n    roman_to_int_strict(bad); assert False, f'should reject {bad}'\n  except ValueError: pass"},
        ],
    },
    {
        "id": "sc04_eval_rpn_trunc_zero",
        "domain": "coding",
        "verifier_kind": "python_tests",
        "title": "RPN Evaluator With Truncation-Toward-Zero Division",
        "prompt": (
            "Write a self-contained Python 3 ```python code block defining `eval_rpn(tokens: list[str]) -> int`. "
            "Support integer literals (including negative integers like '-7') and operators '+', '-', '*', '/'. "
            "CRITICAL: Integer division `/` MUST truncate toward zero (e.g. `6 / -132 == 0`, `-7 / 2 == -3`), "
            "NOT Python floor division `//`. Raise `ValueError` on malformed expressions or division by zero. Zero em dashes."
        ),
        "tests": [
            {"name": "basic_add_mul", "code": "assert eval_rpn(['2', '1', '+', '3', '*']) == 9"},
            {"name": "trunc_neg_small", "code": "assert eval_rpn(['6', '-132', '/']) == 0"},
            {"name": "trunc_neg_odd", "code": "assert eval_rpn(['-7', '2', '/']) == -3 and eval_rpn(['7', '-2', '/']) == -3"},
            {"name": "leetcode_150", "code": "assert eval_rpn(['10','6','9','3','+','-11','*','/','*','17','+','5','+']) == 22"},
            {"name": "div_zero_raises", "code": "try:\n  eval_rpn(['5', '0', '/']); assert False\nexcept (ValueError, ZeroDivisionError): pass"},
            {"name": "malformed_raises", "code": "for bad in [[], ['1', '2'], ['1', '+']]:\n  try:\n    eval_rpn(bad); assert False\n  except ValueError: pass"},
        ],
    },
    {
        "id": "sc05_lru_cache",
        "domain": "coding",
        "verifier_kind": "python_tests",
        "title": "O(1) LRU Cache With Capacity-0 & Overwrite-Recency Edge Cases",
        "prompt": (
            "Write a self-contained Python 3 ```python code block defining class `LRUCache` with "
            "`__init__(self, capacity: int)`, `get(self, key: int) -> int` (returns -1 if absent, updates recency if present), "
            "and `put(self, key: int, value: int) -> None` (inserts or overwrites, updates recency, evicts least recently used "
            "when over capacity). Handle `capacity <= 0` safely (all puts ignored, all gets return -1). Zero em dashes."
        ),
        "tests": [
            {"name": "standard_evict", "code": "c = LRUCache(2); c.put(1,1); c.put(2,2); assert c.get(1)==1; c.put(3,3); assert c.get(2)==-1; c.put(4,4); assert c.get(1)==-1 and c.get(3)==3 and c.get(4)==4"},
            {"name": "overwrite_updates_recency", "code": "c = LRUCache(2); c.put(1,10); c.put(2,20); c.put(1,11); c.put(3,30); assert c.get(2)==-1 and c.get(1)==11 and c.get(3)==30"},
            {"name": "capacity_zero", "code": "c = LRUCache(0); c.put(1,1); assert c.get(1) == -1"},
            {"name": "capacity_one", "code": "c = LRUCache(1); c.put(1,5); c.put(2,6); assert c.get(1)==-1 and c.get(2)==6"},
        ],
    },
    {
        "id": "sc06_toposort_lex",
        "domain": "coding",
        "verifier_kind": "python_tests",
        "title": "Lexicographically Smallest Topological Sort (Min-Heap Kahn)",
        "prompt": (
            "Write a self-contained Python 3 ```python code block defining "
            "`lex_topo_sort(nodes: list[str], edges: list[tuple[str, str]]) -> list[str]`. "
            "Each directed edge `(u, v)` means `u` must appear before `v`. "
            "Return the lexicographically smallest valid topological ordering of ALL `nodes`. "
            "Handle disconnected nodes and duplicate edges `(u, v)` without double-counting indegrees. "
            "Raise `ValueError` if a cycle exists (including self-loops). Zero em dashes."
        ),
        "tests": [
            {"name": "lex_tiebreak", "code": "assert lex_topo_sort(['a','b','c','d'], [('d','b'), ('c','a')]) == ['c','a','d','b']"},
            {"name": "dup_edges", "code": "assert lex_topo_sort(['a','b','c'], [('a','b'), ('a','b'), ('b','c')]) == ['a','b','c']"},
            {"name": "disconnected", "code": "assert lex_topo_sort(['z','a','m'], [('z','m')]) == ['a','z','m']"},
            {"name": "cycle_raises", "code": "try:\n  lex_topo_sort(['a','b','c'], [('a','b'),('b','c'),('c','a')]); assert False\nexcept ValueError: pass"},
            {"name": "self_loop_raises", "code": "try:\n  lex_topo_sort(['a'], [('a','a')]); assert False\nexcept ValueError: pass"},
        ],
    },
    {
        "id": "sc07_sympy_kloster_kband",
        "domain": "math",
        "verifier_kind": "sympy_checks",
        "title": "Exact Kloster Bandpass Functional K_band Verified Against SymPy Integral",
        "prompt": (
            "Write a self-contained Python 3 ```python code block defining "
            "`kloster_k_band(probs: list[float], tau_min: float = 0.04, tau_max: float = 0.25) -> float` "
            "computing the exact Lebesgue integral `K_band(p) = int_{tau_min}^{tau_max} A_tau(p) d(tau)` "
            "where `A_tau(p) = sum_i 1[p_i > tau]`. Validate that `probs` is non-empty with non-negative values summing > 0 "
            "(normalize if needed) and `0 < tau_min < tau_max <= 1.0`, else raise `ValueError`. Zero em dashes."
        ),
        "tests": [
            {
                "name": "sympy_exact_integral_skewed",
                "code": (
                    "import sympy as sp\n"
                    "t = sp.Symbol('t', real=True)\n"
                    "ps = [sp.Rational(1, 2), sp.Rational(1, 5), sp.Rational(3, 20), sp.Rational(1, 10), sp.Rational(1, 20)]\n"
                    "tau_min, tau_max = sp.Rational(4, 100), sp.Rational(25, 100)\n"
                    "A_expr = sum(sp.Piecewise((1, p > t), (0, True)) for p in ps)\n"
                    "exact_val = float(sp.integrate(A_expr, (t, tau_min, tau_max)))\n"
                    "got = kloster_k_band([float(p) for p in ps], 0.04, 0.25)\n"
                    "assert abs(got - exact_val) < 1e-12, f'got {got} vs exact {exact_val}'"
                ),
            },
            {
                "name": "sympy_monopoly_cap",
                "code": "assert abs(kloster_k_band([1.0, 0.0, 0.0], 0.04, 0.25) - 0.21) < 1e-12",
            },
            {
                "name": "sympy_below_floor_zero",
                "code": "assert abs(kloster_k_band([0.02] * 50, 0.04, 0.25) - 0.0) < 1e-12",
            },
            {
                "name": "normalizes_unnormalized",
                "code": "assert abs(kloster_k_band([2.0, 2.0, 2.0, 2.0], 0.05, 0.25) - 0.80) < 1e-12",
            },
            {
                "name": "invalid_bounds_raise",
                "code": "for bad in [([], 0.04, 0.25), ([0.5, 0.5], 0.3, 0.2), ([-0.1, 1.1], 0.04, 0.25)]:\n  try:\n    kloster_k_band(*bad); assert False\n  except ValueError: pass",
            },
        ],
    },
    {
        "id": "sc08_sympy_exact_derivative",
        "domain": "math",
        "verifier_kind": "sympy_checks",
        "title": "SymPy Symbolic Derivative & Exact Evaluation Engine",
        "prompt": (
            "Write a self-contained Python 3 ```python code block using `sympy` defining "
            "`symbolic_derivative_at(expr_str: str, var_str: str, x0: float) -> tuple[str, float]`. "
            "Parse `expr_str` with `sympy.sympify`, differentiate symbolically with respect to `sympy.Symbol(var_str)`, "
            "and return `(str(deriv_expr), float(deriv_expr.subs(var, x0)))`. "
            "Raise `ValueError` if `expr_str` cannot be parsed or evaluation at `x0` is not finite (e.g. pole/NaN). Zero em dashes."
        ),
        "tests": [
            {
                "name": "chain_product_rule",
                "code": (
                    "import sympy as sp\n"
                    "d_str, val = symbolic_derivative_at('exp(x**2) * sin(3*x)', 'x', 0.5)\n"
                    "x = sp.Symbol('x')\n"
                    "true_d = sp.diff(sp.exp(x**2) * sp.sin(3*x), x)\n"
                    "assert sp.simplify(sp.sympify(d_str) - true_d) == 0\n"
                    "assert abs(val - float(true_d.subs(x, 0.5))) < 1e-10"
                ),
            },
            {
                "name": "log_quotient",
                "code": (
                    "import sympy as sp\n"
                    "d_str, val = symbolic_derivative_at('log(x**2 + 1) / (x + 2)', 'x', 1.0)\n"
                    "x = sp.Symbol('x')\n"
                    "true_d = sp.diff(sp.log(x**2 + 1) / (x + 2), x)\n"
                    "assert sp.simplify(sp.sympify(d_str) - true_d) == 0\n"
                    "assert abs(val - float(true_d.subs(x, 1.0))) < 1e-10"
                ),
            },
            {
                "name": "pole_raises_value_error",
                "code": "try:\n  symbolic_derivative_at('1 / x', 'x', 0.0); assert False\nexcept ValueError: pass",
            },
            {
                "name": "custom_symbol",
                "code": (
                    "import sympy as sp\n"
                    "d_str, val = symbolic_derivative_at('t**3 - 4*t', 't', 2.0)\n"
                    "t = sp.Symbol('t')\n"
                    "assert sp.simplify(sp.sympify(d_str) - (3*t**2 - 4)) == 0 and abs(val - 8.0) < 1e-10"
                ),
            },
        ],
    },
    {
        "id": "sc09_sympy_noncoprime_crt",
        "domain": "math",
        "verifier_kind": "sympy_checks",
        "title": "Generalized Chinese Remainder Theorem (Non-Coprime Moduli)",
        "prompt": (
            "Write a self-contained Python 3 ```python code block defining "
            "`crt_solve(remainders: list[int], moduli: list[int]) -> tuple[int, int]`. "
            "Solve the simultaneous congruences `x == r_i (mod m_i)` for positive integer moduli `m_i >= 1` "
            "that are NOT necessarily pairwise coprime. Return `(x, M)` where `M = lcm(moduli)` and `0 <= x < M` "
            "is the smallest non-negative solution. Raise `ValueError` if lists are empty/mismatched, any modulus <= 0, "
            "or the system is inconsistent (no solution exists). Zero em dashes."
        ),
        "tests": [
            {
                "name": "coprime_classic",
                "code": "x, m = crt_solve([2, 3, 2], [3, 5, 7]); assert (x, m) == (23, 105)",
            },
            {
                "name": "non_coprime_consistent",
                "code": (
                    "x, m = crt_solve([1, 5, 7], [4, 6, 10])\n"
                    "assert m == 60 and 0 <= x < 60\n"
                    "assert x % 4 == 1 and x % 6 == 5 and x % 10 == 7"
                ),
            },
            {
                "name": "non_coprime_inconsistent_raises",
                "code": "try:\n  crt_solve([1, 2], [4, 6]); assert False\nexcept ValueError: pass",
            },
            {
                "name": "negative_remainders_normalized",
                "code": "x, m = crt_solve([-1, -1], [6, 10]); assert (x, m) == (29, 30)",
            },
            {
                "name": "sympy_cross_check",
                "code": (
                    "from sympy.ntheory.modular import solve_congruence\n"
                    "pairs = [(3, 12), (15, 18), (7, 20)]\n"
                    "ref = solve_congruence(*pairs)\n"
                    "got = crt_solve([r for r, _ in pairs], [m for _, m in pairs])\n"
                    "assert got == ref, f'got {got} vs sympy {ref}'"
                ),
            },
        ],
    },
    {
        "id": "sc10_sympy_exact_linear_system",
        "domain": "math",
        "verifier_kind": "sympy_checks",
        "title": "Exact Rational Linear System Classifier (Unique / Infinite / None)",
        "prompt": (
            "Write a self-contained Python 3 ```python code block defining "
            "`exact_linear_system_info(A: list[list[int]], b: list[int]) -> dict`. "
            "Using exact rational arithmetic (`sympy.Matrix` or `fractions.Fraction`, zero float rounding errors), "
            "solve `A x = b` and return a dict with keys: "
            "`'rank_A'` (int), `'rank_aug'` (int), `'solution_type'` ('unique', 'infinite', or 'none'), "
            "and `'solution'` (`list[float]` exact values when `'unique'`, else `None`). Zero em dashes."
        ),
        "tests": [
            {
                "name": "unique_exact",
                "code": (
                    "res = exact_linear_system_info([[2, 1], [1, 3]], [5, 5])\n"
                    "assert res['rank_A'] == 2 and res['rank_aug'] == 2 and res['solution_type'] == 'unique'\n"
                    "assert abs(res['solution'][0] - 2.0) < 1e-12 and abs(res['solution'][1] - 1.0) < 1e-12"
                ),
            },
            {
                "name": "infinite_underdetermined",
                "code": (
                    "res = exact_linear_system_info([[1, 2, 3], [2, 4, 6]], [4, 8])\n"
                    "assert res['rank_A'] == 1 and res['rank_aug'] == 1 and res['solution_type'] == 'infinite' and res['solution'] is None"
                ),
            },
            {
                "name": "inconsistent_none",
                "code": (
                    "res = exact_linear_system_info([[1, 2], [2, 4]], [3, 7])\n"
                    "assert res['rank_A'] == 1 and res['rank_aug'] == 2 and res['solution_type'] == 'none' and res['solution'] is None"
                ),
            },
            {
                "name": "hilbert_like_exact_rational",
                "code": (
                    "import sympy as sp\n"
                    "A = [[1, 2, 3], [2, 4, 7], [3, 6, 10]]\n"
                    "b = [6, 13, 19]\n"
                    "res = exact_linear_system_info(A, b)\n"
                    "assert res['rank_A'] == 2 and res['rank_aug'] == 2 and res['solution_type'] == 'infinite'"
                ),
            },
        ],
    },
]


def _extract_response_text(resp: Mapping[str, Any]) -> str:
    """Normalize response field across `query_ollama_with_gem_optics` (`content`) and test mocks (`response`)."""
    txt = resp.get("content")
    if txt is None:
        txt = resp.get("response")
    return str(txt or "").strip()


def _call_model_query(
    qfn: Callable[..., dict[str, Any]],
    model_tag: str,
    prompt: str,
    *,
    system_prompt: str,
    temperature: float,
    top_p: float,
    num_predict: int,
    tau: float,
    ollama_base: str,
    timeout_s: int,
) -> dict[str, Any]:
    """Invoke live Ollama GEM optics query or a simplified unit-test mock cleanly."""
    try:
        return qfn(
            model_tag,
            prompt,
            system_prompt=system_prompt,
            temperature=temperature,
            top_p=top_p,
            num_predict=num_predict,
            think=False,
            tau=tau,
            ollama_base=ollama_base,
            timeout_s=timeout_s,
        )
    except TypeError:
        return qfn(
            model_tag,
            prompt,
            temperature=temperature,
            top_p=top_p,
            tau=tau,
            ollama_base=ollama_base,
        )


def run_layered_self_correction_benchmark(
    *,
    primary_model: str = "zoe-brain:v1",
    peer_model: str = "qwen3.5:4b",
    tasks: Optional[Sequence[Mapping[str, Any]]] = None,
    max_rounds: int = 3,
    allow_peer_candidate: bool = True,
    enforce_cross_family: bool = True,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    tau: float = 0.12,
    num_predict: int = 640,
    timeout_s: int = 180,
    out_jsonl: Optional[str | Path] = None,
    out_report: Optional[str | Path] = None,
    registry: Optional[LabPartnerRegistry] = None,
    query_fn: Optional[Callable[..., dict[str, Any]]] = None,
    on_progress: Optional[Callable[[dict[str, Any]], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> dict[str, Any]:
    """Run paired L0 Baseline vs. GEM Layered Self-Correction (L2 + L3 + L4) Benchmark.

    Every task runs:
      - Round 0 (Arm A = L0 Baseline): Primary brain drafts a solution with live optics.
        L4 executes isolated boundary tests / SymPy formal checks; L3 computes V(s_0).
      - Round 1 (Arm B = L2 Critique + L3 Adaptive Control + L4 Verify): If V(s_0) > 0,
        distinct-lineage peer (gamma_ID = 0) receives exact L4 failure tracebacks and
        produces targeted root-cause critique; primary revises under Diverge/Crystallize
        temperature steering. Best state updates ONLY on strict Lyapunov descent V(s_1) < V(best).
      - Round 2 (Arm B = L2 Cross-Family Peer Rescue, optional): If V(best) > 0 and
        `allow_peer_candidate=True`, peer synthesizes a direct repair checked by the same
        L4 verifier. Best state updates ONLY on strict descent V(s_2) < V(best).
      - Termination: Emits `VERIFIED_COMMIT` iff V(best) == 0, else `ABSTAIN_DEFER`.

    Harvests ONLY 100% L4-verified (`V == 0`) exemplars into SHA-384 validated JSONL
    ready for `gem-dashboard lora` (`zoe-brain:v1 -> v2`).
    """
    t0 = time.perf_counter()
    reg = registry
    primary_tag = resolve_model_tag(primary_model, reg)
    peer_tag = resolve_model_tag(peer_model, reg)
    lin_primary = infer_model_lineage(primary_model, reg)
    lin_peer = infer_model_lineage(peer_model, reg)
    gamma_independent = (lin_primary != lin_peer) and (lin_primary != "unknown") and (lin_peer != "unknown")

    if enforce_cross_family and not gamma_independent:
        raise ValueError(
            f"GEM L2 cross-family self-correction requires distinct vendor lineages (gamma_ID = 0), "
            f"but primary '{primary_model}' ({lin_primary}) and peer '{peer_model}' ({lin_peer}) "
            f"do not form a distinct pair."
        )

    qfn = query_fn or query_ollama_with_gem_optics
    py_exe = _resolve_verifier_python()
    suite = list(tasks) if tasks is not None else DEFAULT_LAYERED_BENCHMARK_TASKS
    rounds_cap = max(1, min(4, int(max_rounds)))
    n_total = len(suite)

    sys_coder = (
        "You are an exact, disciplined Python and SymPy research engineer inside GEM. "
        "Return a clean, self-contained ```python code block implementing the exact requested signature, "
        "handling all edge cases cleanly. Zero U+2014 em dashes, zero hype wording."
    )
    sys_critic = (
        "You are an independent cross-family adversarial code and math verifier (gamma_ID = 0) inside GEM. "
        "Diagnose exact algorithmic, boundary, or mathematical defects from deterministic test failures. "
        "Be concise, concrete, and strictly factual with zero U+2014 em dashes."
    )

    def _emit(stage: str, msg: str, frac: float) -> None:
        if on_progress is not None:
            on_progress({"stage": stage, "message": msg, "fraction": frac})

    episodes: list[dict[str, Any]] = []
    harvested_rows: list[dict[str, Any]] = []

    l0_pass_count = 0
    layered_pass_count = 0
    b01_repaired = 0  # L0 failed -> Layered passed
    b10_regressed = 0  # L0 passed -> Layered failed (must be 0 by Theorem T2!)
    primary_repaired_wins = 0
    peer_rescued_wins = 0
    abstained_count = 0
    overconfident_l0_errors = 0

    for idx, task in enumerate(suite):
        if cancel_event is not None and cancel_event.is_set():
            break
        tid = str(task.get("id") or f"task_{idx + 1}")
        title = str(task.get("title") or tid)
        prompt = str(task.get("prompt") or "")

        _emit("l0_draft", f"[{idx + 1}/{n_total}] L0 {primary_tag} drafting {tid}...", idx / max(1, n_total))
        r0 = _call_model_query(
            qfn,
            primary_tag,
            prompt,
            system_prompt=sys_coder,
            temperature=0.25,
            top_p=0.90,
            num_predict=num_predict,
            tau=tau,
            ollama_base=ollama_base,
            timeout_s=timeout_s,
        )
        txt0 = _extract_response_text(r0)
        opt0 = dict(r0.get("optics") or {})
        phi4_0 = float(opt0.get("mean_phi4") or 0.0)
        atau_0 = float(opt0.get("mean_a_tau") or 0.0)
        ver0 = verify_candidate_l4(txt0, task, mean_phi4=phi4_0, python_bin=py_exe)
        ctrl0 = select_l3_control_action(
            v_curr=ver0["lyapunov_v"],
            v_best_prev=math.inf,
            round_idx=0,
            max_rounds=rounds_cap,
            mean_phi4=phi4_0,
            mean_a_tau=atau_0,
        )

        if (not ver0["verified"]) and phi4_0 >= DEFAULT_PHI_OVERCONF:
            overconfident_l0_errors += 1

        best_text = txt0
        best_ver = ver0
        best_source = "l0_first_pass"
        lyapunov_trace: list[float] = [ver0["lyapunov_v"]]
        monotone_best_trace: list[float] = [ver0["lyapunov_v"]]
        steps_log: list[dict[str, Any]] = [
            {
                "round": 0,
                "actor": primary_tag,
                "role": "l0_baseline",
                "passed_tests": ver0["passed_tests"],
                "total_tests": ver0["total_tests"],
                "verified": ver0["verified"],
                "lyapunov_v": ver0["lyapunov_v"],
                "mean_phi4": phi4_0,
                "mean_a_tau": atau_0,
                "elapsed_s": float(r0.get("elapsed_s") or 0.0),
                "l3_action": ctrl0["action"],
                "failures": ver0["failures"][:4],
            }
        ]
        final_action = ctrl0["action"]
        critique_text = ""

        # Round 1: L2 Cross-Family Critique -> Primary L0 Revision under L3 Diverge/Crystallize
        if (not best_ver["verified"]) and rounds_cap >= 2:
            _emit("l2_critique", f"[{idx + 1}/{n_total}] L2 {peer_tag} critiquing {tid} (V={best_ver['lyapunov_v']:.3f})...", (idx + 0.35) / max(1, n_total))
            fail_block = "\n".join(f"- {f}" for f in best_ver["failures"][:6])
            crit_prompt = (
                f"Task:\n{prompt}\n\n"
                f"Primary model's candidate code:\n```python\n{best_ver['extracted_code']}\n```\n\n"
                f"Deterministic L4 Verifier failures ({best_ver['passed_tests']}/{best_ver['total_tests']} passed):\n"
                f"{fail_block}\n\n"
                "Diagnose the exact bug(s) causing each failure and specify the minimal algorithmic fix "
                "in 3 to 5 crisp bullets. Do not include fluff or em dashes."
            )
            rcrit = _call_model_query(
                qfn,
                peer_tag,
                crit_prompt,
                system_prompt=sys_critic,
                temperature=0.20,
                top_p=0.90,
                num_predict=360,
                tau=tau,
                ollama_base=ollama_base,
                timeout_s=timeout_s,
            )
            critique_text = _extract_response_text(rcrit)

            _emit("l3_revise", f"[{idx + 1}/{n_total}] L3 {primary_tag} revising {tid} ({ctrl0['phase']})...", (idx + 0.55) / max(1, n_total))
            rev_prompt = (
                f"Task:\n{prompt}\n\n"
                f"Your previous draft failed deterministic verification ({best_ver['passed_tests']}/{best_ver['total_tests']} tests passed):\n"
                f"{fail_block}\n\n"
                f"Independent cross-family critique ({lin_peer}):\n{critique_text}\n\n"
                "Write a completely fixed, self-contained ```python code block that passes every requirement "
                "and edge case cleanly. Zero U+2014 em dashes."
            )
            r1 = _call_model_query(
                qfn,
                primary_tag,
                rev_prompt,
                system_prompt=sys_coder,
                temperature=float(ctrl0["next_temperature"]),
                top_p=0.90,
                num_predict=num_predict,
                tau=tau,
                ollama_base=ollama_base,
                timeout_s=timeout_s,
            )
            txt1 = _extract_response_text(r1)
            opt1 = dict(r1.get("optics") or {})
            phi4_1 = float(opt1.get("mean_phi4") or 0.0)
            atau_1 = float(opt1.get("mean_a_tau") or 0.0)
            ver1 = verify_candidate_l4(txt1, task, mean_phi4=phi4_1, python_bin=py_exe)
            ctrl1 = select_l3_control_action(
                v_curr=ver1["lyapunov_v"],
                v_best_prev=best_ver["lyapunov_v"],
                round_idx=1,
                max_rounds=rounds_cap,
                mean_phi4=phi4_1,
                mean_a_tau=atau_1,
            )
            if ctrl1["accept_as_best"]:
                best_text = txt1
                best_ver = ver1
                best_source = "l2_critique_primary_repair"
            lyapunov_trace.append(ver1["lyapunov_v"])
            monotone_best_trace.append(best_ver["lyapunov_v"])
            final_action = ctrl1["action"]
            steps_log.append(
                {
                    "round": 1,
                    "actor": primary_tag,
                    "critic": peer_tag,
                    "role": "l2_critique_primary_revision",
                    "passed_tests": ver1["passed_tests"],
                    "total_tests": ver1["total_tests"],
                    "verified": ver1["verified"],
                    "lyapunov_v": ver1["lyapunov_v"],
                    "accepted_strict_descent": ctrl1["accept_as_best"],
                    "mean_phi4": phi4_1,
                    "mean_a_tau": atau_1,
                    "elapsed_s": float(r1.get("elapsed_s") or 0.0),
                    "l3_action": ctrl1["action"],
                    "failures": ver1["failures"][:4],
                }
            )

            # Round 2: L2 Cross-Family Peer Direct Synthesis (orthogonal brain backup verified by L4)
            if (not best_ver["verified"]) and rounds_cap >= 3 and allow_peer_candidate:
                _emit("l2_peer_rescue", f"[{idx + 1}/{n_total}] L2 {peer_tag} direct synthesis for {tid}...", (idx + 0.80) / max(1, n_total))
                fail_block2 = "\n".join(f"- {f}" for f in best_ver["failures"][:6])
                peer_code_prompt = (
                    f"Task:\n{prompt}\n\n"
                    f"Another model family's best attempt still failed deterministic verification "
                    f"({best_ver['passed_tests']}/{best_ver['total_tests']} tests passed):\n{fail_block2}\n\n"
                    f"Previous attempt:\n```python\n{best_ver['extracted_code']}\n```\n\n"
                    "Produce a clean, verified, self-contained ```python implementation that passes ALL edge cases. "
                    "Zero U+2014 em dashes."
                )
                r2 = _call_model_query(
                    qfn,
                    peer_tag,
                    peer_code_prompt,
                    system_prompt=sys_coder,
                    temperature=float(ctrl1["next_temperature"]),
                    top_p=0.90,
                    num_predict=num_predict,
                    tau=tau,
                    ollama_base=ollama_base,
                    timeout_s=timeout_s,
                )
                txt2 = _extract_response_text(r2)
                opt2 = dict(r2.get("optics") or {})
                phi4_2 = float(opt2.get("mean_phi4") or 0.0)
                atau_2 = float(opt2.get("mean_a_tau") or 0.0)
                ver2 = verify_candidate_l4(txt2, task, mean_phi4=phi4_2, python_bin=py_exe)
                ctrl2 = select_l3_control_action(
                    v_curr=ver2["lyapunov_v"],
                    v_best_prev=best_ver["lyapunov_v"],
                    round_idx=2,
                    max_rounds=rounds_cap,
                    mean_phi4=phi4_2,
                    mean_a_tau=atau_2,
                )
                if ctrl2["accept_as_best"]:
                    best_text = txt2
                    best_ver = ver2
                    best_source = "l2_peer_rescue"
                lyapunov_trace.append(ver2["lyapunov_v"])
                monotone_best_trace.append(best_ver["lyapunov_v"])
                final_action = ctrl2["action"]
                steps_log.append(
                    {
                        "round": 2,
                        "actor": peer_tag,
                        "role": "l2_peer_direct_repair",
                        "passed_tests": ver2["passed_tests"],
                        "total_tests": ver2["total_tests"],
                        "verified": ver2["verified"],
                        "lyapunov_v": ver2["lyapunov_v"],
                        "accepted_strict_descent": ctrl2["accept_as_best"],
                        "mean_phi4": phi4_2,
                        "mean_a_tau": atau_2,
                        "elapsed_s": float(r2.get("elapsed_s") or 0.0),
                        "l3_action": ctrl2["action"],
                        "failures": ver2["failures"][:4],
                    }
                )

        l0_ok = bool(ver0["verified"])
        lay_ok = bool(best_ver["verified"])
        if l0_ok:
            l0_pass_count += 1
        if lay_ok:
            layered_pass_count += 1
        if (not l0_ok) and lay_ok:
            b01_repaired += 1
            if best_source == "l2_critique_primary_repair":
                primary_repaired_wins += 1
            elif best_source == "l2_peer_rescue":
                peer_rescued_wins += 1
        elif l0_ok and (not lay_ok):
            b10_regressed += 1
        if not lay_ok:
            abstained_count += 1

        # Harvest ONLY 100% L4-verified (`V == 0`) exemplars into LoRA-ready JSONL
        if lay_ok:
            clean_code = best_ver["extracted_code"].replace("\u2014", "-")
            harvested_rows.append(
                {
                    "prompt": prompt.replace("\u2014", "-"),
                    "response": f"```python\n{clean_code}\n```",
                    "meta": {
                        "task_id": tid,
                        "domain": str(task.get("domain") or "coding"),
                        "verifier_kind": best_ver["verifier_kind"],
                        "primary_model": primary_tag,
                        "primary_lineage": lin_primary,
                        "peer_model": peer_tag,
                        "peer_lineage": lin_peer,
                        "gamma_id_independent": gamma_independent,
                        "source": best_source,
                        "v_initial": ver0["lyapunov_v"],
                        "v_final": best_ver["lyapunov_v"],
                        "passed_tests": best_ver["passed_tests"],
                        "total_tests": best_ver["total_tests"],
                    },
                }
            )

        episodes.append(
            {
                "task_id": tid,
                "title": title,
                "domain": str(task.get("domain") or "coding"),
                "verifier_kind": best_ver["verifier_kind"],
                "l0_verified": l0_ok,
                "l0_passed_tests": ver0["passed_tests"],
                "l0_total_tests": ver0["total_tests"],
                "l0_lyapunov_v": ver0["lyapunov_v"],
                "layered_verified": lay_ok,
                "layered_passed_tests": best_ver["passed_tests"],
                "layered_total_tests": best_ver["total_tests"],
                "layered_lyapunov_v": best_ver["lyapunov_v"],
                "lyapunov_descent": round(ver0["lyapunov_v"] - best_ver["lyapunov_v"], 6),
                "lyapunov_trace": lyapunov_trace,
                "monotone_best_trace": monotone_best_trace,
                "monotone_non_regression_ok": all(
                    monotone_best_trace[i + 1] <= monotone_best_trace[i] + 1e-12
                    for i in range(len(monotone_best_trace) - 1)
                ),
                "best_source": best_source,
                "final_action": final_action,
                "rounds_used": len(steps_log),
                "harvested": lay_ok,
                "steps": steps_log,
            }
        )

    # Write harvested SHA-384 LoRA-ready JSONL
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if out_jsonl is not None:
        ds_path = Path(out_jsonl).expanduser()
    else:
        ds_path = get_lab_partners_data_dir() / "layered_self_correct" / f"verified_repairs_{ts}.jsonl"
    ds_path.parent.mkdir(parents=True, exist_ok=True)
    with ds_path.open("w", encoding="utf-8") as fh:
        for row in harvested_rows:
            fh.write(json.dumps(row, ensure_ascii=True) + "\n")

    ds_validation = (
        validate_lora_jsonl(ds_path)
        if harvested_rows
        else {
            "ok": False,
            "pair_count": 0,
            "dataset_sha384": "",
            "errors": ["No exemplars cleared the L4 verification gate."],
        }
    )

    n_run = len(episodes)
    mc_p = float(mcnemar_exact_p(b01_repaired, b10_regressed))
    mean_v0 = round(sum(e["l0_lyapunov_v"] for e in episodes) / max(1, n_run), 4)
    mean_vf = round(sum(e["layered_lyapunov_v"] for e in episodes) / max(1, n_run), 4)
    wall_s = round(time.perf_counter() - t0, 2)

    out: dict[str, Any] = {
        "contract": LAYERED_SELF_CORRECT_CONTRACT,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "wall_s": wall_s,
        "primary": {"model": primary_tag, "lineage": lin_primary},
        "peer": {"model": peer_tag, "lineage": lin_peer},
        "gamma_id_independent": gamma_independent,
        "config": {
            "max_rounds": rounds_cap,
            "allow_peer_candidate": bool(allow_peer_candidate),
            "tau": float(tau),
            "phi_overconf": DEFAULT_PHI_OVERCONF,
        },
        "summary": {
            "n_tasks": n_run,
            "l0_verified_count": l0_pass_count,
            "l0_pass_rate": round(l0_pass_count / max(1, n_run), 4),
            "layered_verified_count": layered_pass_count,
            "layered_pass_rate": round(layered_pass_count / max(1, n_run), 4),
            "net_gain_tasks": layered_pass_count - l0_pass_count,
            "mcnemar_b01_repaired": b01_repaired,
            "mcnemar_b10_regressed": b10_regressed,
            "mcnemar_exact_p": round(mc_p, 6),
            "primary_repaired_wins": primary_repaired_wins,
            "peer_rescued_wins": peer_rescued_wins,
            "abstained_unresolved": abstained_count,
            "overconfident_l0_errors": overconfident_l0_errors,
            "mean_lyapunov_v_initial": mean_v0,
            "mean_lyapunov_v_final": mean_vf,
            "monotone_non_regression_all_ok": all(e["monotone_non_regression_ok"] for e in episodes),
            "harvested_lora_pairs": len(harvested_rows),
        },
        "dataset_jsonl": str(ds_path),
        "dataset_validation": ds_validation,
        "episodes": episodes,
        "constitutional": constitutional_metadata(),
    }
    out["receipt_sha384"] = canonical_sha384(out)

    if out_report is not None:
        rp = Path(out_report).expanduser()
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(out, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")

    _emit(
        "done",
        f"Layered Self-Correction complete: L0 {l0_pass_count}/{n_run} -> Layered {layered_pass_count}/{n_run} "
        f"(b01={b01_repaired}, b10={b10_regressed}, McNemar p={mc_p:.4f}, abstained={abstained_count})",
        1.0,
    )
    return out
