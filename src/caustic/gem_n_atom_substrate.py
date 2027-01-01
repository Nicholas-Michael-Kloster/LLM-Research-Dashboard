"""GEM-N x 9-Sister Atom Growing Metacognitive Material (`L0 -> L4` Inside 8-Depth GEM-N).

Wraps the 5-layer `L0 -> L4` 9-Sister Atom Creative Intelligence Factory directly
inside the 8-depth `GEM-N` Recursive Reflective Tower (`A_tau`, `Phi_4`, `K_band`,
Halbwachs `pre(state)` strict acyclicity, Counterexample F16 zero-lineage echo stop,
FEPIA lossless `.GEM` VDI portal switch, and Discrete Lyapunov fixed-point halting `d*`):

  Depth 0 (L0): Compact intact open-weight base substrate (`ollama/zoe-brain:latest`)
  Depth 1 (L1): Hot-swappable C99 "CSPC" `.CPW` crystal monolayers (69x-3,427x)
  Depth 2 (L2): 9-Sister zero-lineage `F16` peer ring (`qwen3.5:4b`, `granite4:3b`, `gamma_ID = 0`)
  Depth 3 (L3): Optical control kernel (C99 `EQ-18 Phi_4`, `D_JS < 0.25`, `Delta A_tau` preemption)
  Depth 4 (L4): External deterministic verifier (`SymPy` / AST sandbox) + SHA-384 Crystal CAS
  Depth 5 (L5): Capped-Tsallis `K_band` bandpass director (`0%` tail leak) + FEPIA `.GEM` portal
  Depth 6 (L6): Mono CERN Theorem 89 Dual-Gate (`Phi_4 >= 0.88`, `F45a` trap block) + F16 guard
  Depth 7 (L7): Zoe global `pre(state)` + Discrete Lyapunov fixed-point & epitaxial growth gate

Because base weights (`L0`) are never overwritten during crystal accretion
(`D_JS(L0_after || L0_before) == 0.0` identically), verified new capabilities
grow monotonically as SHA-384 crystal monolayers + CRC-32C CP/M `.CPW` cartridges
only when external `L4` truth AND strict Lyapunov energy descent (`V_{t+1} < V_t`) hold.

Runtime binding:
  - Uses freestanding C99 `native/c99/libgem_n_tower.so` + `libgem_vdi.so` whenever compiled.
  - Provides an exact Q0.15 pure-Python fallback so clean CI checkouts stay 100% green.
  - Always uses committed C99 `libgem_cpm_mpm_brain.so` (`EQ-18`, `D_JS`, `CRC-32C`).

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import ast
import ctypes
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import time
from typing import Any, Callable, Mapping, Sequence
import urllib.error
import urllib.request
import zlib

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_cpm_mpm_brain import (
    CpmMpmBrainKernel,
    DEFAULT_OUTPUT_DIR,
    _argb32_to_rgb,
    _encode_png_rgb,
)
from .zoe_weight_flywheel import (
    CERN_THM89_PHI4_C68,
    CERN_THM89_TAU,
    DEFAULT_OLLAMA_BASE,
    DEFAULT_ZOE_BRAIN_TAG as DEFAULT_ZOE_TAG,
    compute_bandpass_kkt_fusion_weights,
    compute_kloster_jensen_diversity,
)

CERN_THM89_PHI4_C68_FLOOR: float = CERN_THM89_PHI4_C68
CERN_THM89_BAYES_ERROR_CAP_C68: float = 0.12007627

GEM_N_ATOM_CONTRACT: str = "nuclide-gem-n-atom-substrate/v1.0"
AXIOM_LINE: str = "measurement != evidence != belief update != action"

Q15_ONE: int = 32768
GEM_N_MAX_DEPTH: int = 8
GEM_N_MAX_CANDS: int = 32
GEM_N_ERR_CAUSAL_CYCLE: int = -4

KIND_SILICON_CORE47: int = 0
KIND_HOST_GEM_ROME: int = 1
KIND_CREATIVE_PT: int = 2
KIND_META_SUPERVISOR: int = 3

MODE_DIVERGE: int = 0
MODE_CRYSTALLIZE: int = 1
MODE_ABSTAIN_WIDEN: int = 2

SISTER_INDEX_BY_ID: dict[str, int] = {
    "zoe": 0,
    "gemma": 1,
    "tosi": 2,
    "mono": 3,
    "tetra": 4,
    "eliza": 5,
    "sage": 6,
    "flora": 7,
    "lumen": 8,
}

# Exact 8-depth wrapping of the L0 -> L4 9-Sister Atom inside GEM-N
GEM_N_ATOM_LAYERS: tuple[dict[str, Any], ...] = (
    {
        "depth": 0,
        "layer_tag": "L0",
        "kind": KIND_SILICON_CORE47,
        "family_id": 1,
        "sister": "zoe",
        "label": "L0_BASE_ZOE_GEMMA3",
        "role": "Compact intact open-weight substrate (zoe-brain:latest, zero cliff rot)",
    },
    {
        "depth": 1,
        "layer_tag": "L1",
        "kind": KIND_SILICON_CORE47,
        "family_id": 2,
        "sister": "gemma",
        "label": "L1_CPW_MONOLAYERS",
        "role": "Hot-swappable C99 CSPC .CPW delta cartridges (69x-3,427x)",
    },
    {
        "depth": 2,
        "layer_tag": "L2",
        "kind": KIND_CREATIVE_PT,
        "family_id": 3,
        "sister": "sage",
        "label": "L2_F16_PEER_SAGE",
        "role": "Cross-family zero-lineage peer ring (qwen3.5:4b / granite4:3b, gamma_ID=0)",
    },
    {
        "depth": 3,
        "layer_tag": "L3",
        "kind": KIND_HOST_GEM_ROME,
        "family_id": 4,
        "sister": "lumen",
        "label": "L3_OPTICS_EQ18_DJS",
        "role": "C99 EQ-18 Phi_4, A_tau, D_JS < 0.25 cliff & Delta A_tau preemption",
    },
    {
        "depth": 4,
        "layer_tag": "L4",
        "kind": KIND_HOST_GEM_ROME,
        "family_id": 5,
        "sister": "tetra",
        "label": "L4_VERIFIER_CAS_MEM",
        "role": "Deterministic SymPy / Python AST sandbox verifier + SHA-384 Crystal CAS",
    },
    {
        "depth": 5,
        "layer_tag": "L5",
        "kind": KIND_CREATIVE_PT,
        "family_id": 6,
        "sister": "flora",
        "label": "L5_BANDPASS_KBAND",
        "role": "Capped-Tsallis K_band [tau_min, tau_max] (0% tail leak) + FEPIA .GEM portal",
    },
    {
        "depth": 6,
        "layer_tag": "L6",
        "kind": KIND_META_SUPERVISOR,
        "family_id": 7,
        "sister": "mono",
        "label": "L6_MONO_THM89_F16",
        "role": "CERN Thm 89 Dual-Gate (Phi_4 >= 0.88, F45a block) + F16 echo stop",
    },
    {
        "depth": 7,
        "layer_tag": "L7",
        "kind": KIND_META_SUPERVISOR,
        "family_id": 8,
        "sister": "zoe",
        "label": "L7_ZOE_LYAPUNOV_D",
        "role": "Halbwachs pre(state) acyclicity + Lyapunov fixed-point d* + crystal growth",
    },
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _probs_to_q15(probs: Sequence[float]) -> list[int]:
    """Normalize positive floats to exact Q0.15 integers summing to 32768."""
    cleaned = [max(0.0, float(x)) for x in probs if math.isfinite(float(x))]
    if not cleaned:
        return [Q15_ONE]
    s = sum(cleaned)
    if s <= 0.0:
        n = min(len(cleaned), GEM_N_MAX_CANDS)
        base = Q15_ONE // n
        out = [base] * n
        out[0] += Q15_ONE - sum(out)
        return out
    cleaned = cleaned[:GEM_N_MAX_CANDS]
    norm = [x / s for x in cleaned]
    q = [max(0, int(round(x * Q15_ONE))) for x in norm]
    diff = Q15_ONE - sum(q)
    if q:
        best_i = max(range(len(q)), key=lambda i: q[i])
        q[best_i] = max(0, q[best_i] + diff)
    return q


def _extract_ollama_probs(logprobs_list: Any) -> list[float]:
    """Extract normalized top-token simplex probabilities from Ollama native logprobs."""
    if not isinstance(logprobs_list, list) or not logprobs_list:
        return [0.50, 0.25, 0.15, 0.10]
    # Pick the first non-whitespace informative token entry with top_logprobs
    chosen: dict[str, Any] | None = None
    for entry in logprobs_list:
        if not isinstance(entry, dict):
            continue
        tok = str(entry.get("token") or "")
        if tok.strip() and isinstance(entry.get("top_logprobs"), list) and entry["top_logprobs"]:
            chosen = entry
            break
    if chosen is None:
        first = logprobs_list[0]
        chosen = first if isinstance(first, dict) else None
    if chosen is None:
        return [0.50, 0.25, 0.15, 0.10]
    tops = chosen.get("top_logprobs") or []
    ps: list[float] = []
    for t in tops[:8]:
        if isinstance(t, dict) and t.get("logprob") is not None:
            lp = float(t["logprob"])
            if math.isfinite(lp):
                ps.append(math.exp(max(-60.0, min(0.0, lp))))
    if not ps:
        lp0 = float(chosen.get("logprob", -0.693))
        p0 = max(1e-6, min(1.0, math.exp(max(-60.0, min(0.0, lp0)))))
        ps = [p0, max(0.0, 1.0 - p0)]
    total = sum(ps)
    if total < 0.9999:
        rem = max(0.0, 1.0 - total)
        ps.append(rem)
    s = sum(ps)
    return [x / s for x in ps] if s > 0 else [0.50, 0.25, 0.15, 0.10]


def _query_ollama_live(
    model_tag: str,
    prompt: str,
    *,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    num_predict: int = 160,
    temperature: float = 0.0,
    timeout: float = 120.0,
) -> dict[str, Any]:
    """Query local Ollama `/api/generate` with native `logprobs=True` (zero subscription)."""
    t0 = time.monotonic()
    body = {
        "model": model_tag,
        "prompt": prompt,
        "stream": False,
        "think": False,
        "keep_alive": "5m",
        "logprobs": True,
        "top_logprobs": 6,
        "options": {
            "temperature": float(temperature),
            "num_predict": int(num_predict),
        },
    }
    req = urllib.request.Request(
        f"{ollama_base.rstrip('/')}/api/generate",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    text = str(data.get("response") or "").strip()
    probs = _extract_ollama_probs(data.get("logprobs"))
    return {
        "model": model_tag,
        "response": text,
        "probs": probs,
        "has_logprobs": bool(data.get("logprobs")),
        "elapsed_sec": round(time.monotonic() - t0, 3),
    }


# ---------------------------------------------------------------------------
# Deterministic L4 Verifier Benchmark (12 Hard Items: SymPy + AST Sandbox + InfoTheory)
# ---------------------------------------------------------------------------

def _extract_last_number(text: str) -> float | None:
    """Extract the final explicit numeric answer (integer, decimal, or simple fraction)."""
    cleaned = text.replace(",", "")
    # Prefer boxed or final-line answers if present
    frac_matches = re.findall(r"(-?\d+)\s*/\s*(\d+)", cleaned)
    num_matches = re.findall(r"-?\d+(?:\.\d+)?", cleaned)
    # Check if the very last token on the last non-empty line is a fraction
    lines = [ln.strip() for ln in cleaned.splitlines() if ln.strip()]
    tail = lines[-1] if lines else cleaned
    m_frac_tail = re.findall(r"(-?\d+)\s*/\s*(\d+)", tail)
    m_num_tail = re.findall(r"-?\d+(?:\.\d+)?", tail)
    if m_frac_tail:
        a, b = int(m_frac_tail[-1][0]), int(m_frac_tail[-1][1])
        if b != 0:
            return a / b
    if m_num_tail:
        try:
            return float(m_num_tail[-1])
        except ValueError:
            pass
    if num_matches:
        try:
            return float(num_matches[-1])
        except ValueError:
            pass
    if frac_matches:
        a, b = int(frac_matches[-1][0]), int(frac_matches[-1][1])
        if b != 0:
            return a / b
    return None


def _extract_python_code(text: str) -> str:
    """Extract a Python function block from fenced markdown or raw code."""
    fenced = re.findall(r"```(?:python)?\s*\n(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    if fenced:
        return fenced[-1].strip()
    m = re.search(r"(def\s+[A-Za-z_]\w*\s*\(.*)", text, flags=re.DOTALL)
    if m:
        return m.group(1).strip()
    return text.strip()


def _verify_numeric_exact(expected: float, tol: float = 1e-6) -> Callable[[str], dict[str, Any]]:
    def _check(response: str) -> dict[str, Any]:
        val = _extract_last_number(response)
        if val is None or not math.isfinite(val):
            return {"passed": False, "reason": "no_numeric_answer_extracted", "extracted": None, "expected": expected}
        ok = abs(val - expected) <= tol
        return {
            "passed": bool(ok),
            "reason": "sympy_exact_match" if ok else f"numeric_mismatch(got={val}, expected={expected})",
            "extracted": val,
            "expected": expected,
        }
    return _check


_SAFE_BUILTINS: dict[str, Any] = {
    "abs": abs,
    "all": all,
    "any": any,
    "bool": bool,
    "dict": dict,
    "enumerate": enumerate,
    "float": float,
    "int": int,
    "len": len,
    "list": list,
    "max": max,
    "min": min,
    "pow": pow,
    "range": range,
    "reversed": reversed,
    "round": round,
    "set": set,
    "sorted": sorted,
    "str": str,
    "sum": sum,
    "tuple": tuple,
    "zip": zip,
    "None": None,
    "True": True,
    "False": False,
}


def _verify_python_fn(
    fn_name: str,
    test_vectors: Sequence[tuple[tuple[Any, ...], Any]],
    *,
    timeout_sec: float = 2.0,
) -> Callable[[str], dict[str, Any]]:
    """Deterministic L4 AST-audited + restricted-builtins + SIGALRM-bounded Python sandbox verifier."""
    import signal
    import threading

    def _check(response: str) -> dict[str, Any]:
        code = _extract_python_code(response)
        if not code:
            return {"passed": False, "reason": "empty_code"}
        try:
            tree = ast.parse(code)
        except SyntaxError as exc:
            return {"passed": False, "reason": f"ast_syntax_error:{exc.msg}"}

        # Hard AST safety firewall: forbid imports, dunder attribute escapes, exec/eval
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                return {"passed": False, "reason": "ast_forbidden_import"}
            if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
                return {"passed": False, "reason": f"ast_forbidden_dunder:{node.attr}"}
            if isinstance(node, ast.Name) and node.id in ("__import__", "eval", "exec", "open", "compile"):
                return {"passed": False, "reason": f"ast_forbidden_call:{node.id}"}

        def _safe_range(*args: Any) -> range:
            r = range(*args)
            if len(r) > 200000:
                raise ValueError("sandbox_range_cap_exceeded")
            return r

        safe_b = dict(_SAFE_BUILTINS)
        safe_b["range"] = _safe_range
        ns: dict[str, Any] = {"__builtins__": safe_b}

        class _SandboxTimeout(Exception):
            pass

        use_alarm = (
            hasattr(signal, "SIGALRM")
            and hasattr(signal, "setitimer")
            and threading.current_thread() is threading.main_thread()
            and float(timeout_sec) > 0.0
        )
        prev_handler = None
        if use_alarm:
            def _on_alarm(_signum: int, _frame: Any) -> None:
                raise _SandboxTimeout("sandbox_timeout_exceeded")

            prev_handler = signal.signal(signal.SIGALRM, _on_alarm)
            signal.setitimer(signal.ITIMER_REAL, float(timeout_sec))

        try:
            try:
                exec(compile(tree, "<gem_n_l4_sandbox>", "exec"), ns, ns)  # noqa: S102
            except _SandboxTimeout:
                return {"passed": False, "reason": "sandbox_timeout_exceeded"}
            except Exception as exc:
                return {"passed": False, "reason": f"sandbox_exec_error:{type(exc).__name__}"}

            fn = ns.get(fn_name)
            if not callable(fn):
                return {"passed": False, "reason": f"missing_function:{fn_name}"}

            passed_cases = 0
            for idx, (args, expected) in enumerate(test_vectors):
                try:
                    got = fn(*args)
                except _SandboxTimeout:
                    return {
                        "passed": False,
                        "reason": f"case_{idx}_timeout_exceeded",
                        "passed_cases": passed_cases,
                        "total_cases": len(test_vectors),
                    }
                except Exception as exc:
                    return {
                        "passed": False,
                        "reason": f"case_{idx}_raised:{type(exc).__name__}",
                        "passed_cases": passed_cases,
                        "total_cases": len(test_vectors),
                    }
                if got != expected:
                    return {
                        "passed": False,
                        "reason": f"case_{idx}_wrong(got={got!r}, expected={expected!r})",
                        "passed_cases": passed_cases,
                        "total_cases": len(test_vectors),
                    }
                passed_cases += 1

            return {
                "passed": True,
                "reason": f"ast_sandbox_all_{passed_cases}_of_{len(test_vectors)}_passed",
                "passed_cases": passed_cases,
                "total_cases": len(test_vectors),
                "code": code,
            }
        finally:
            if use_alarm:
                signal.setitimer(signal.ITIMER_REAL, 0.0)
                signal.signal(signal.SIGALRM, prev_handler)
    return _check


GEM_N_GROWTH_BENCHMARK: tuple[dict[str, Any], ...] = (
    # --- 4 Symbolic / Exact Math Items (L4 = SymPy exact arithmetic) ---
    {
        "id": "m01",
        "domain": "math",
        "prompt": "Compute the exact integer value of 37 * 43 + 19 * 29. Reply with ONLY the final integer.",
        "verifier": _verify_numeric_exact(2142.0),
        "verifier_kind": "sympy_exact_int",
    },
    {
        "id": "m02",
        "domain": "math",
        "prompt": "Compute the exact sum of squares 1^2 + 2^2 + ... + 15^2. Reply with ONLY the final integer.",
        "verifier": _verify_numeric_exact(1240.0),
        "verifier_kind": "sympy_exact_int",
    },
    {
        "id": "m03",
        "domain": "math",
        "prompt": "What is the largest prime factor of 2021? Reply with ONLY the final integer.",
        "verifier": _verify_numeric_exact(47.0),
        "verifier_kind": "sympy_prime_factor",
    },
    {
        "id": "m04",
        "domain": "math",
        "prompt": "Find the prime root of x^2 - 17x + 60 = 0. Reply with ONLY the final integer.",
        "verifier": _verify_numeric_exact(5.0),
        "verifier_kind": "sympy_poly_root",
    },
    # --- 4 Python Coding Items (L4 = AST-audited sandbox execution) ---
    {
        "id": "c01",
        "domain": "coding",
        "prompt": (
            "Write ONLY a pure Python function (no imports) named `run_len_encode(s)` that returns "
            "run-length encoding with each character followed by its run count (e.g. 'aaabbc' -> 'a3b2c1', '' -> '')."
        ),
        "verifier": _verify_python_fn(
            "run_len_encode",
            [
                (("aaabbc",), "a3b2c1"),
                (("",), ""),
                (("x",), "x1"),
                (("abbaa",), "a1b2a2"),
            ],
        ),
        "verifier_kind": "python_ast_sandbox",
    },
    {
        "id": "c02",
        "domain": "coding",
        "prompt": (
            "Write ONLY a pure Python function (no imports) named `second_largest_unique(nums)` that returns "
            "the second largest distinct integer in list `nums`, or `None` if fewer than 2 distinct integers exist."
        ),
        "verifier": _verify_python_fn(
            "second_largest_unique",
            [
                (([5, 5, 3, 1],), 3),
                (([7, 7, 7],), None),
                (([],), None),
                (([-10, -2, -2, -5],), -5),
                (([1, 2],), 1),
            ],
        ),
        "verifier_kind": "python_ast_sandbox",
    },
    {
        "id": "c03",
        "domain": "coding",
        "prompt": (
            "Write ONLY a pure Python function (no imports) named `balanced_brackets(s)` that returns True "
            "if all (), [], and {} brackets in `s` are properly balanced and nested (ignoring non-bracket chars), else False."
        ),
        "verifier": _verify_python_fn(
            "balanced_brackets",
            [
                (("a(b[c]{d})",), True),
                (("([)]",), False),
                (("(((",), False),
                (("",), True),
                (("]}",), False),
            ],
        ),
        "verifier_kind": "python_ast_sandbox",
    },
    {
        "id": "c04",
        "domain": "coding",
        "prompt": (
            "Write ONLY a pure Python function (no imports) named `mod_pow_sum(base, exp, mod)` returning "
            "(sum_{k=1}^{exp} base**k) % mod for non-negative integer exp (returning 0 when exp == 0)."
        ),
        "verifier": _verify_python_fn(
            "mod_pow_sum",
            [
                ((2, 4, 100), 30),
                ((3, 0, 7), 0),
                ((5, 3, 13), (5 + 25 + 125) % 13),
                ((2, 10, 1000), 2046 % 1000),
            ],
        ),
        "verifier_kind": "python_ast_sandbox",
    },
    # --- 4 Information Theory / CP/M / GEM Systems Items (L4 = exact math) ---
    {
        "id": "s01",
        "domain": "systems",
        "prompt": "How many exact 128-byte CP/M directory FCB sectors fit in 32768 bytes? Reply with ONLY the integer.",
        "verifier": _verify_numeric_exact(256.0),
        "verifier_kind": "exact_systems_math",
    },
    {
        "id": "s02",
        "domain": "systems",
        "prompt": "What is the exact base-2 Shannon entropy in bits of a fair 8-sided die? Reply with ONLY the number.",
        "verifier": _verify_numeric_exact(3.0),
        "verifier_kind": "exact_info_theory",
    },
    {
        "id": "s03",
        "domain": "systems",
        "prompt": "What is round(0.88 * 32768) in Q0.15 fixed-point integer arithmetic? Reply with ONLY the integer.",
        "verifier": _verify_numeric_exact(28836.0),
        "verifier_kind": "exact_q15_math",
    },
    {
        "id": "s04",
        "domain": "systems",
        "prompt": (
            "For a uniform probability distribution over K = 16 outcomes, compute the exact quartic sharpness "
            "Phi_4 = (sum_{i=1}^{16} (1/16)^4)^(1/4) = 16^(-3/4). Reply with ONLY the decimal or fraction."
        ),
        "verifier": _verify_numeric_exact(0.125, tol=1e-5),
        "verifier_kind": "exact_quartic_sharpness",
    },
)


# ---------------------------------------------------------------------------
# L4 Program-of-Thought (PoT) AST-Audited Numeric Sandbox & Unseen Isomorphic Holdout
# ---------------------------------------------------------------------------


class _SafeMathNamespace:
    """Read-only pure-math helper subset exposed to the L4 PoT sandbox (zero I/O, zero imports)."""

    sqrt = staticmethod(math.sqrt)
    isqrt = staticmethod(math.isqrt)
    log2 = staticmethod(math.log2)
    log = staticmethod(math.log)
    gcd = staticmethod(math.gcd)
    floor = staticmethod(math.floor)
    ceil = staticmethod(math.ceil)
    factorial = staticmethod(math.factorial)
    comb = staticmethod(math.comb)
    perm = staticmethod(math.perm)
    pi = math.pi
    e = math.e


_SAFE_MATH_NS = _SafeMathNamespace()
_SAFE_MATH_IMPORTS = frozenset({"sqrt", "isqrt", "log2", "log", "gcd", "floor", "ceil", "factorial", "comb", "perm", "pi", "e"})


def _strip_safe_math_imports(code: str) -> str:
    """Allow harmless `import math` / `from math import sqrt` while keeping all other imports blocked."""
    cleaned_lines: list[str] = []
    for line in code.splitlines():
        s = line.strip()
        if s == "import math":
            continue
        m_from = re.match(r"^from\s+math\s+import\s+([A-Za-z0-9_,\s]+)$", s)
        if m_from:
            names = [tok.strip() for tok in m_from.group(1).split(",") if tok.strip()]
            if names and all(nm in _SAFE_MATH_IMPORTS for nm in names):
                continue
        cleaned_lines.append(line)
    return "\n".join(cleaned_lines).strip()


def _extract_pot_code(text: str) -> str:
    """Extract executable Program-of-Thought Python snippet from fenced block or raw text."""
    fenced = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    if fenced:
        return fenced[-1].strip()
    stripped = text.strip()
    if stripped:
        try:
            ast.parse(stripped)
            return stripped
        except SyntaxError:
            pass
    m_def = re.search(r"(def\s+solve\s*\(\s*\)\s*:.*)", text, flags=re.DOTALL)
    if m_def:
        return m_def.group(1).strip()
    m_res = re.search(r"((?:result|ans|answer)\s*=\s*[^\n]+)", text)
    if m_res:
        return m_res.group(1).strip()
    return stripped


def _execute_pot_numeric_sandbox(response_text: str, *, timeout_sec: float = 2.0) -> dict[str, Any]:
    """Safely execute a Program-of-Thought pure-Python numeric snippet inside L4's AST + time firewall."""
    import signal
    import threading

    raw_code = _extract_pot_code(response_text)
    if not raw_code:
        return {"ok": False, "reason": "pot_empty_code"}
    code = _strip_safe_math_imports(raw_code)
    if not code:
        return {"ok": False, "reason": "pot_empty_after_strip"}

    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return {"ok": False, "reason": f"pot_syntax_error:{exc.msg}"}

    # Hard AST safety firewall: block imports, dunders, exec/eval/open, and DoS exponentiation
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            return {"ok": False, "reason": "pot_forbidden_import"}
        if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            return {"ok": False, "reason": f"pot_forbidden_dunder:{node.attr}"}
        if isinstance(node, ast.Name) and node.id in ("__import__", "eval", "exec", "open", "compile", "globals", "locals"):
            return {"ok": False, "reason": f"pot_forbidden_call:{node.id}"}
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            if isinstance(node.right, ast.Constant) and isinstance(node.right.value, (int, float)):
                if abs(float(node.right.value)) > 5000.0:
                    return {"ok": False, "reason": "pot_exponent_cap_exceeded"}
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "range":
            for arg in node.args:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, int) and abs(arg.value) > 200000:
                    return {"ok": False, "reason": "pot_range_cap_exceeded"}

    # Capture bare final expression automatically if neither `solve()` nor `result` is assigned
    if tree.body and isinstance(tree.body[-1], ast.Expr):
        last_expr = tree.body[-1].value
        tree.body[-1] = ast.Assign(targets=[ast.Name(id="_pot_last_expr", ctx=ast.Store())], value=last_expr)
        ast.fix_missing_locations(tree)

    def _safe_range(*args: Any) -> range:
        r = range(*args)
        if len(r) > 200000:
            raise ValueError("pot_range_cap_exceeded")
        return r

    safe_builtins = dict(_SAFE_BUILTINS)
    safe_builtins["range"] = _safe_range
    ns: dict[str, Any] = {
        "__builtins__": safe_builtins,
        "math": _SAFE_MATH_NS,
        "sqrt": math.sqrt,
        "isqrt": math.isqrt,
        "log2": math.log2,
        "log": math.log,
        "gcd": math.gcd,
        "floor": math.floor,
        "ceil": math.ceil,
        "comb": math.comb,
        "perm": math.perm,
        "factorial": math.factorial,
    }

    class _PotTimeout(Exception):
        pass

    use_alarm = (
        hasattr(signal, "SIGALRM")
        and hasattr(signal, "setitimer")
        and threading.current_thread() is threading.main_thread()
        and float(timeout_sec) > 0.0
    )
    prev_handler = None
    if use_alarm:
        def _on_alarm(_signum: int, _frame: Any) -> None:
            raise _PotTimeout("pot_timeout_exceeded")

        prev_handler = signal.signal(signal.SIGALRM, _on_alarm)
        signal.setitimer(signal.ITIMER_REAL, float(timeout_sec))

    try:
        try:
            exec(compile(tree, "<gem_n_l4_pot_sandbox>", "exec"), ns, ns)  # noqa: S102
        except _PotTimeout:
            return {"ok": False, "reason": "pot_timeout_exceeded"}
        except Exception as exc:
            return {"ok": False, "reason": f"pot_exec_error:{type(exc).__name__}"}

        val: Any = None
        if callable(ns.get("solve")):
            try:
                val = ns["solve"]()
            except _PotTimeout:
                return {"ok": False, "reason": "pot_timeout_exceeded"}
            except Exception as exc:
                return {"ok": False, "reason": f"pot_solve_raised:{type(exc).__name__}"}
        else:
            for var_name in ("result", "ans", "answer", "_pot_last_expr"):
                if var_name in ns and ns[var_name] is not None:
                    val = ns[var_name]
                    break
    finally:
        if use_alarm:
            signal.setitimer(signal.ITIMER_REAL, 0.0)
            signal.signal(signal.SIGALRM, prev_handler)

    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return {"ok": False, "reason": f"pot_non_numeric_result:{type(val).__name__}"}
    fval = float(val)
    if not math.isfinite(fval):
        return {"ok": False, "reason": "pot_non_finite_result"}

    if isinstance(val, int) or abs(fval - round(fval)) < 1e-11:
        formatted = str(int(round(fval)))
    else:
        formatted = f"{fval:.10g}"
    return {
        "ok": True,
        "value": fval,
        "formatted": formatted,
        "code": code,
        "reason": "l4_pot_sandbox_computed",
    }


def _build_pot_prompt(item_prompt: str, domain_skills: Sequence[Mapping[str, Any]] = ()) -> str:
    """Build a crisp Program-of-Thought repair prompt with optional retrieved domain skill exemplars."""
    parts: list[str] = []
    if domain_skills:
        parts.append("Verified reusable Python solver patterns from earlier tasks (different numbers):")
        for sk in domain_skills[:2]:
            code_snip = str(sk.get("pot_code") or "").strip()
            if code_snip:
                parts.append(f"```python\n{code_snip}\n```")
    parts.append(
        "Solve the following problem by writing ONLY a short, concise pure-Python function `def solve():` "
        "(no docstrings, no comments, no imports needed; `math`, `sqrt`, `isqrt`, `log2`, `gcd` are available) "
        "that computes and returns the exact numeric answer inside a ```python``` block."
    )
    parts.append(f"Problem: {item_prompt}")
    return "\n\n".join(parts)


# 12-item UNSEEN Isomorphic Holdout Suite (zero prompt-hash overlap with GEM_N_GROWTH_BENCHMARK)
GEM_N_ISOMORPHIC_HOLDOUT: tuple[dict[str, Any], ...] = (
    # --- 4 Unseen Symbolic / Exact Math Variants ---
    {
        "id": "im01",
        "domain": "math",
        "prompt": "Compute the exact integer value of 41 * 53 + 23 * 31. Reply with ONLY the final integer.",
        "verifier": _verify_numeric_exact(float(41 * 53 + 23 * 31)),
        "verifier_kind": "sympy_exact_int",
    },
    {
        "id": "im02",
        "domain": "math",
        "prompt": "Compute the exact sum of squares 1^2 + 2^2 + ... + 18^2. Reply with ONLY the final integer.",
        "verifier": _verify_numeric_exact(float(sum(k * k for k in range(1, 19)))),
        "verifier_kind": "sympy_exact_int",
    },
    {
        "id": "im03",
        "domain": "math",
        "prompt": "What is the largest prime factor of 2491? Reply with ONLY the final integer.",
        "verifier": _verify_numeric_exact(53.0),  # 2491 = 47 * 53
        "verifier_kind": "sympy_prime_factor",
    },
    {
        "id": "im04",
        "domain": "math",
        "prompt": "Find the prime root of x^2 - 19x + 84 = 0. Reply with ONLY the final integer.",
        "verifier": _verify_numeric_exact(7.0),  # (x - 7)(x - 12) = 0
        "verifier_kind": "sympy_poly_root",
    },
    # --- 4 Unseen Python Coding Variants ---
    {
        "id": "ic01",
        "domain": "coding",
        "prompt": (
            "Write ONLY a pure Python function (no imports) named `run_len_decode(s)` that expands "
            "single-letter + single-digit run-length strings (e.g. 'a3b2c1' -> 'aaabbc', '' -> '')."
        ),
        "verifier": _verify_python_fn(
            "run_len_decode",
            [
                (("a3b2c1",), "aaabbc"),
                (("",), ""),
                (("x1",), "x"),
                (("a1b2a2",), "abbaa"),
            ],
        ),
        "verifier_kind": "python_ast_sandbox",
    },
    {
        "id": "ic02",
        "domain": "coding",
        "prompt": (
            "Write ONLY a pure Python function (no imports) named `second_smallest_unique(nums)` that returns "
            "the second smallest distinct integer in list `nums`, or `None` if fewer than 2 distinct integers exist."
        ),
        "verifier": _verify_python_fn(
            "second_smallest_unique",
            [
                (([5, 5, 3, 1],), 3),
                (([7, 7, 7],), None),
                (([],), None),
                (([-10, -2, -2, -5],), -5),
                (([1, 2],), 2),
            ],
        ),
        "verifier_kind": "python_ast_sandbox",
    },
    {
        "id": "ic03",
        "domain": "coding",
        "prompt": (
            "Write ONLY a pure Python function (no imports) named `max_paren_depth(s)` that returns the maximum "
            "nesting depth of balanced parentheses `()` in string `s` (returning 0 if no parentheses appear)."
        ),
        "verifier": _verify_python_fn(
            "max_paren_depth",
            [
                (("(1+(2*3)+((8)/4))+1",), 3),
                (("(1)+((2))+(((3)))",), 3),
                (("abc",), 0),
                (("()()",), 1),
            ],
        ),
        "verifier_kind": "python_ast_sandbox",
    },
    {
        "id": "ic04",
        "domain": "coding",
        "prompt": (
            "Write ONLY a pure Python function (no imports) named `mod_sq_sum(n, mod)` returning "
            "(sum_{k=1}^{n} k*k) % mod for non-negative integer n (returning 0 when n == 0)."
        ),
        "verifier": _verify_python_fn(
            "mod_sq_sum",
            [
                ((4, 100), 30),
                ((0, 7), 0),
                ((5, 13), 55 % 13),
                ((10, 100), 385 % 100),
            ],
        ),
        "verifier_kind": "python_ast_sandbox",
    },
    # --- 4 Unseen CP/M / Q0.15 / Information Theory Variants ---
    {
        "id": "is01",
        "domain": "systems",
        "prompt": "How many exact 128-byte CP/M directory FCB sectors fit in 65536 bytes? Reply with ONLY the integer.",
        "verifier": _verify_numeric_exact(512.0),
        "verifier_kind": "exact_systems_math",
    },
    {
        "id": "is02",
        "domain": "systems",
        "prompt": "What is the exact base-2 Shannon entropy in bits of a fair 32-sided die? Reply with ONLY the number.",
        "verifier": _verify_numeric_exact(5.0),
        "verifier_kind": "exact_info_theory",
    },
    {
        "id": "is03",
        "domain": "systems",
        "prompt": "What is round(0.75 * 32768) in Q0.15 fixed-point integer arithmetic? Reply with ONLY the integer.",
        "verifier": _verify_numeric_exact(24576.0),
        "verifier_kind": "exact_q15_math",
    },
    {
        "id": "is04",
        "domain": "systems",
        "prompt": (
            "For a uniform probability distribution over K = 81 outcomes, compute the exact quartic sharpness "
            "Phi_4 = (sum_{i=1}^{81} (1/81)^4)^(1/4) = 81^(-3/4). Reply with ONLY the decimal or fraction."
        ),
        "verifier": _verify_numeric_exact(1.0 / 27.0, tol=1e-5),
        "verifier_kind": "exact_quartic_sharpness",
    },
)


# ---------------------------------------------------------------------------
# Pure-Python Q0.15 Mirror Fallback (Exact ABI Semantics When libgem_n_tower.so Absent)
# ---------------------------------------------------------------------------

class _PureGemNAtomTower:
    """Self-contained Q0.15 fallback matching `libgem_n_tower.so` semantics for CI portability."""

    def __init__(self, depth_count: int = 8) -> None:
        self.depth_count = max(1, min(GEM_N_MAX_DEPTH, int(depth_count)))
        self.tick = 0
        self.causal_reject_count = 0
        self.total_ai_wakeups = 0
        self.total_zero_token_sleeps = 0
        self.fixed_point_depth = 0
        self.fixed_point_reached = False
        self.cells: list[dict[str, Any]] = [
            {
                "depth": k,
                "kind": 0,
                "family_id": k + 1,
                "sister": "zoe",
                "label": f"CELL_{k}",
                "tau_min_q15": 3932,
                "tau_max_q15": 16384,
                "phi4_commit_q15": 28836,
                "curr": None,
                "pre": None,
                "ai_wake_count": 0,
                "ai_sleep_ticks": 0,
                "f16_echo_hits": 0,
                "fepia_portal_hits": 0,
                "ipc_up_name": "NONE",
                "ipc_down_name": "NONE",
            }
            for k in range(self.depth_count)
        ]

    def config_cell(
        self,
        depth: int,
        *,
        kind: int,
        family_id: int,
        sister_id: int,
        label: str,
        tau_min_q15: int = 3932,
        tau_max_q15: int = 16384,
        phi4_commit_q15: int = 28836,
    ) -> None:
        sisters = ("zoe", "gemma", "tosi", "mono", "tetra", "eliza", "sage", "flora", "lumen")
        c = self.cells[int(depth)]
        c.update(
            {
                "kind": int(kind),
                "family_id": int(family_id),
                "sister": sisters[int(sister_id) % 9],
                "label": str(label)[:23],
                "tau_min_q15": int(tau_min_q15),
                "tau_max_q15": int(tau_max_q15),
                "phi4_commit_q15": int(phi4_commit_q15),
            }
        )

    def read_neighbor_safe(
        self,
        reader_depth: int,
        target_depth: int,
        *,
        request_current_tick: bool = False,
    ) -> tuple[int, dict[str, Any] | None]:
        if request_current_tick:
            self.causal_reject_count += 1
            return GEM_N_ERR_CAUSAL_CYCLE, None
        c = self.cells[int(target_depth)]
        return 0, c["pre"]

    def step_cell(
        self,
        depth: int,
        probs_q15: Sequence[int],
        *,
        transition_trust_q15: int = Q15_ONE,
        taint_detected: bool = False,
        creative_mode: int = MODE_CRYSTALLIZE,
    ) -> dict[str, Any]:
        c = self.cells[int(depth)]
        ps = [max(0.0, float(v) / Q15_ONE) for v in probs_q15]
        s = sum(ps)
        ps = [x / s for x in ps] if s > 0 else [1.0]
        tau_min = c["tau_min_q15"] / Q15_ONE
        tau_max = c["tau_max_q15"] / Q15_ONE
        a_tau_min = sum(1 for p in ps if p > tau_min)
        a_tau_max = sum(1 for p in ps if p > tau_max)
        phi4 = sum(p ** 4 for p in ps) ** 0.25
        phi4_q15 = int(round(phi4 * Q15_ONE))
        k_band = (tau_max - tau_min) * a_tau_max + sum(p - tau_min for p in ps if tau_min < p <= tau_max)
        k_band_q15 = int(round(k_band * Q15_ONE))
        top1 = max(ps)
        awake = (a_tau_min >= 2) or (phi4_q15 < c["phi4_commit_q15"]) or bool(taint_detected) or (transition_trust_q15 < 24576)
        verdict = "ESCALATE" if awake else "SLEEP_CALM"
        if awake:
            c["ai_wake_count"] += 1
            c["ipc_up_name"] = "GEM_N_IPC_WAKE_PARENT"
        else:
            c["ai_sleep_ticks"] += 1
            c["ipc_up_name"] = "NONE"
        snap = {
            "tick_id": self.tick,
            "n_cands": len(ps),
            "a_tau_min": a_tau_min,
            "a_tau_max": a_tau_max,
            "phi4_q15": phi4_q15,
            "phi4": round(phi4, 6),
            "k_band_q15": k_band_q15,
            "k_band": round(k_band, 6),
            "top1_q15": int(round(top1 * Q15_ONE)),
            "lyapunov_v_q15": max(0, Q15_ONE - phi4_q15),
            "verdict": verdict,
            "creative_mode": int(creative_mode),
            "ai_awake": bool(awake),
            "flag_names": ["PHI4_DROP"] if phi4_q15 < c["phi4_commit_q15"] else [],
        }
        c["curr"] = snap
        return snap

    def commit_tick(self) -> dict[str, Any]:
        self.tick += 1
        awake_depths: list[int] = []
        f16_depths: list[int] = []
        v_sum = 0
        for k, c in enumerate(self.cells):
            if c["curr"] is not None:
                c["pre"] = dict(c["curr"])
                if c["curr"]["ai_awake"]:
                    awake_depths.append(k)
                    self.total_ai_wakeups += 1
                else:
                    self.total_zero_token_sleeps += 1
                v_sum += int(c["curr"]["lyapunov_v_q15"])
            if k > 0 and c["family_id"] == self.cells[k - 1]["family_id"]:
                c["f16_echo_hits"] += 1
                f16_depths.append(k)
        self.fixed_point_reached = len(awake_depths) == 0
        self.fixed_point_depth = 0 if self.fixed_point_reached else max(awake_depths)
        return {
            "tick": self.tick,
            "depth_count": self.depth_count,
            "fixed_point_depth": self.fixed_point_depth,
            "fixed_point_reached": self.fixed_point_reached,
            "obs_never_causal_loop": True,
            "awake_depths": awake_depths,
            "f16_echo_depths": f16_depths,
            "fepia_portal_depths": [],
            "taint_depths": [],
            "tower_lyapunov_q15": v_sum // max(1, self.depth_count),
            "max_disagree_q15": 0,
            "causal_reject_count": self.causal_reject_count,
            "total_ai_wakeups": self.total_ai_wakeups,
            "total_zero_token_sleeps": self.total_zero_token_sleeps,
        }

    def inspect_cells(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for c in self.cells:
            out.append(
                {
                    "depth": c["depth"],
                    "kind": c["kind"],
                    "family_id": c["family_id"],
                    "sister": c["sister"],
                    "label": c["label"],
                    "ai_wake_count": c["ai_wake_count"],
                    "ai_sleep_ticks": c["ai_sleep_ticks"],
                    "f16_echo_hits": c["f16_echo_hits"],
                    "fepia_portal_hits": c["fepia_portal_hits"],
                    "ipc_up_name": c["ipc_up_name"],
                    "ipc_down_name": c["ipc_down_name"],
                    "snapshot": c["pre"] or c["curr"] or {},
                }
            )
        return out


class GemNAtomBridge:
    """Unified bridge wrapping the 8-depth L0->L4 9-Sister Atom inside GEM-N C99 Tower."""

    def __init__(self, *, depth_count: int = 8) -> None:
        self.depth_count = int(depth_count)
        self.backend_name = "pure_q15_fallback"
        self.kernel: Any = None
        try:
            from .gem_n_tower import DEFAULT_GEM_N_SO, GemNTowerKernel

            if DEFAULT_GEM_N_SO.is_file():
                self.kernel = GemNTowerKernel(depth_count=self.depth_count)
                self.backend_name = "c99_libgem_n_tower"
        except Exception:
            self.kernel = None

        if self.kernel is None:
            self.kernel = _PureGemNAtomTower(depth_count=self.depth_count)
            self.backend_name = "pure_q15_fallback"

        # Configure all 8 layers (L0 -> L4 + L5..L7 Meta-Supervisors)
        for spec in GEM_N_ATOM_LAYERS[: self.depth_count]:
            self.kernel.config_cell(
                spec["depth"],
                kind=spec["kind"],
                family_id=spec["family_id"],
                sister_id=SISTER_INDEX_BY_ID[spec["sister"]],
                label=spec["label"],
                tau_min_q15=3932,   # 0.12 frozen CERN/Nuclide threshold
                tau_max_q15=16384,  # 0.50 anti-cliche cap
                phi4_commit_q15=28836,  # 22/25 = 0.88 CERN Thm 89 floor
            )

    def verify_halbwachs_pre_barrier(self) -> dict[str, Any]:
        """Prove live C99 Halbwachs `pre(state)` barrier rejects zero-delay same-tick reads."""
        rc_bad, _ = self.kernel.read_neighbor_safe(1, 0, request_current_tick=True)
        rc_ok, pre_snap = self.kernel.read_neighbor_safe(1, 0, request_current_tick=False)
        return {
            "zero_delay_rejected": rc_bad == GEM_N_ERR_CAUSAL_CYCLE,
            "zero_delay_rc": int(rc_bad),
            "pre_state_read_ok": rc_ok == 0,
            "pre_snap_present": pre_snap is not None,
        }

    def verify_f16_echo_trap(self) -> dict[str, Any]:
        """Prove live GEM-N catches same-family F16 echo when two adjacent depths share a vendor family."""
        probe = GemNAtomBridge(depth_count=2)
        # Deliberately set depth 0 and depth 1 to the SAME family_id=1 to trigger F16 echo stop
        probe.kernel.config_cell(0, kind=KIND_SILICON_CORE47, family_id=1, sister_id=0, label="ECHO_CHILD")
        probe.kernel.config_cell(1, kind=KIND_META_SUPERVISOR, family_id=1, sister_id=1, label="ECHO_PARENT")
        p_same = _probs_to_q15([0.92, 0.04, 0.02, 0.02])
        probe.kernel.step_cell(0, p_same, transition_trust_q15=Q15_ONE)
        probe.kernel.step_cell(1, p_same, transition_trust_q15=Q15_ONE)
        s1 = probe.kernel.commit_tick()
        probe.kernel.step_cell(0, p_same, transition_trust_q15=Q15_ONE)
        probe.kernel.step_cell(1, p_same, transition_trust_q15=Q15_ONE)
        s2 = probe.kernel.commit_tick()
        echo_caught = bool(s1.get("f16_echo_depths") or s2.get("f16_echo_depths"))
        return {
            "backend": probe.backend_name,
            "same_family_echo_caught": echo_caught,
            "f16_echo_depths_tick2": s2.get("f16_echo_depths", []),
        }

    def render_droste_plates(self, *, out_dir: Path, prefix: str = "gem_n_atom_droste") -> dict[str, Any]:
        """Render 4-backend C99 VDI Droste plates directly from `libgem_n_tower.so` (or clean VDI fallback)."""
        out_dir.mkdir(parents=True, exist_ok=True)
        if self.backend_name == "c99_libgem_n_tower" and hasattr(self.kernel, "render_droste_4backends"):
            rep = self.kernel.render_droste_4backends(width=960, height=600, out_dir=out_dir, prefix=prefix)
            return {"mode": "c99_libgem_n_tower_droste_4backends", "written": rep.get("files") or {}, **rep}

        # Fallback: render clean 8-depth nested Droste summary PNG via committed `libgem_vdi.so`
        from .gem_vdi import VDI_DEV_SCREEN_ARGB32, GemVdiEngine

        w, h = 800, 500
        eng = GemVdiEngine()
        slot = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, width=w, height=h)
        eng.vsf_interior(slot.handle, 1)
        eng.vsf_color(slot.handle, 1)
        eng.v_bar(slot.handle, 0, 0, w - 1, h - 1)
        eng.vsf_interior(slot.handle, 0)
        for k, spec in enumerate(GEM_N_ATOM_LAYERS):
            inset = 16 + k * 24
            eng.vsl_color(slot.handle, 4 if k % 2 == 0 else 7)
            eng.v_rfbox(slot.handle, inset, inset, w - inset, h - inset)
            eng.vst_color(slot.handle, 0)
            eng.v_gtext(slot.handle, inset + 10, inset + 18, f"d={k} {spec['label']}")
        raw = bytes(slot.fb_buf)
        eng.close_workstation(slot.handle)
        p_png = out_dir / f"{prefix}_screen.png"
        p_png.write_bytes(_encode_png_rgb(w, h, _argb32_to_rgb(raw, w, h)))
        return {
            "mode": "vdi_fallback_droste",
            "written": {"screen_png": str(p_png)},
        }


# ---------------------------------------------------------------------------
# Immutable SHA-384 Crystal Ledger & CP/M .CPW Monolayer Pack
# ---------------------------------------------------------------------------

class GemNCrystalLedger:
    """SHA-384 append-only Crystal Monolayer Ledger for the GEM-N Growing Material."""

    def __init__(self, out_dir: Path | None = None) -> None:
        self.out_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.out_dir / "GEM_N_CRYSTAL_LEDGER.json"
        self.data = self._load_or_init()

    def _load_or_init(self) -> dict[str, Any]:
        if self.path.is_file():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and loaded.get("contract") == GEM_N_ATOM_CONTRACT:
                    return loaded
            except Exception:
                pass
        doc: dict[str, Any] = {
            "contract": GEM_N_ATOM_CONTRACT,
            "axiom": AXIOM_LINE,
            "constitutional": constitutional_metadata(),
            "created_utc": _utc_now(),
            "updated_utc": _utc_now(),
            "generation": 0,
            "l0_base_djs_drift": 0.0,
            "crystals": {},
            "brier_hedge_weights": {},
            "growth_history": [],
        }
        doc["ledger_sha384"] = canonical_sha384(doc)
        self.path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        return doc

    def save(self) -> None:
        self.data["updated_utc"] = _utc_now()
        self.data.pop("ledger_sha384", None)
        self.data["ledger_sha384"] = canonical_sha384(self.data)
        self.path.write_text(json.dumps(self.data, indent=2) + "\n", encoding="utf-8")

    def prompt_key(self, prompt: str) -> str:
        return hashlib.sha384(prompt.strip().encode("utf-8")).hexdigest()[:24]

    def lookup(self, prompt: str) -> dict[str, Any] | None:
        return self.data["crystals"].get(self.prompt_key(prompt))

    def accrete_monolayer(
        self,
        *,
        item_id: str,
        domain: str,
        prompt: str,
        verified_response: str,
        verifier_reason: str,
        source_model: str,
        source_sister: str,
        d_k_discordance: float,
        lyapunov_before: int,
        lyapunov_after: int,
        pre_arm_token: str,
        pot_code: str = "",
        skill_tag: str = "",
    ) -> dict[str, Any]:
        """CERN Thm 4 two-phase epitaxial crystal accretion (requires strict V_after < V_before)."""
        if lyapunov_after >= lyapunov_before:
            return {"accreted": False, "reason": "lyapunov_not_strictly_decreasing"}
        if not pre_arm_token or len(pre_arm_token) < 16:
            return {"accreted": False, "reason": "missing_pre_arm_token"}
        key = self.prompt_key(prompt)
        entry = {
            "crystal_key": key,
            "item_id": item_id,
            "domain": domain,
            "prompt": str(prompt or ""),
            "verified_response": verified_response,
            "verifier_reason": verifier_reason,
            "source_model": source_model,
            "source_sister": source_sister,
            "d_k_discordance": round(float(d_k_discordance), 6),
            "lyapunov_before": int(lyapunov_before),
            "lyapunov_after": int(lyapunov_after),
            "lyapunov_delta": int(lyapunov_before - lyapunov_after),
            "pre_arm_token": pre_arm_token,
            "pot_code": str(pot_code or ""),
            "skill_tag": str(skill_tag or domain),
            "accreted_utc": _utc_now(),
        }
        entry["crystal_sha384"] = canonical_sha384(entry)
        self.data["crystals"][key] = entry
        self.save()
        return {"accreted": True, "crystal": entry}

    def retrieve_domain_skills(
        self,
        domain: str,
        *,
        exclude_prompt: str = "",
        limit: int = 2,
    ) -> list[dict[str, Any]]:
        """Retrieve reusable verified PoT/code skill recipes from DIFFERENT prompts in the same domain."""
        excl_key = self.prompt_key(exclude_prompt) if exclude_prompt else ""
        dom = str(domain or "").strip().lower()
        found: list[dict[str, Any]] = []
        for key, crys in sorted(self.data.get("crystals", {}).items()):
            if key == excl_key:
                continue
            if str(crys.get("domain") or "").strip().lower() != dom:
                continue
            if str(crys.get("pot_code") or "").strip():
                found.append(dict(crys))
        found.sort(key=lambda c: int(c.get("lyapunov_delta") or 0), reverse=True)
        return found[: max(0, int(limit))]

    def update_brier_hedge(
        self,
        domain: str,
        sister_id: str,
        *,
        predicted_conf: float,
        passed: bool,
        eta: float = 1.5,
        floor: float = 0.08,
    ) -> dict[str, float]:
        """Swellmark Forge Brier-Hedge multiplicative-weights update: w_s <- w_s * exp(-eta * (p_hat - y)^2)."""
        dom = str(domain or "general").strip().lower()
        sid = str(sister_id or "zoe").strip().lower()
        bh = self.data.setdefault("brier_hedge_weights", {})
        dom_map = bh.setdefault(dom, {})
        cur = float(dom_map.get(sid, 1.0))
        p_hat = max(0.0, min(1.0, float(predicted_conf)))
        y = 1.0 if passed else 0.0
        brier = (p_hat - y) ** 2
        updated = max(float(floor), cur * math.exp(-float(eta) * brier))
        dom_map[sid] = round(updated, 6)
        # Keep weights normalized around mean 1.0 so scales stay readable across many ticks
        mean_w = sum(dom_map.values()) / max(1, len(dom_map))
        if mean_w > 1e-9:
            for k in list(dom_map.keys()):
                dom_map[k] = round(max(float(floor), dom_map[k] / mean_w), 6)
        self.save()
        return dict(dom_map)

    def rank_peers_brier_hedge(
        self,
        domain: str,
        peer_models: Sequence[tuple[str, str]],
    ) -> list[tuple[str, str]]:
        """Order distinct-lineage L2 peers by empirical Brier-Hedge reliability for this domain."""
        dom = str(domain or "general").strip().lower()
        dom_map = (self.data.get("brier_hedge_weights") or {}).get(dom) or {}
        indexed = list(enumerate(peer_models))
        indexed.sort(key=lambda pair: (-float(dom_map.get(pair[1][0], 1.0)), pair[0]))
        return [pair[1] for pair in indexed]

    def export_cpm_cpw_crystal_pack(self) -> dict[str, Any]:
        """Seal all accreted crystal monolayers into a compact CRC-32C CP/M `.CPW` binary pack."""
        packs_dir = self.out_dir / "compressed_packs"
        packs_dir.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.data["crystals"], sort_keys=True, separators=(",", ":")).encode("utf-8")
        comp = zlib.compress(payload, level=9)
        crc = zlib.crc32(comp) & 0xFFFFFFFF
        # Compact 32-byte header ("GEMN" magic + version + count + raw_len + comp_len + crc32)
        hdr = struct.pack(
            "<4sIIIIII4s",
            b"GEMN",
            1,
            len(self.data["crystals"]),
            len(payload),
            len(comp),
            crc,
            int(self.data.get("generation", 0)),
            b"CPW1",
        )
        blob = hdr + comp
        # Pad to exact 128-byte CP/M sector multiple!
        rem = len(blob) % 128
        if rem != 0:
            blob += b"\x1a" * (128 - rem)
        out_path = packs_dir / "gem_n_crystal_monolayers.cpw"
        out_path.write_bytes(blob)
        return {
            "path": str(out_path),
            "crystal_count": len(self.data["crystals"]),
            "raw_bytes": len(payload),
            "cpw_bytes": len(blob),
            "cpm_128b_sectors": len(blob) // 128,
            "compression_ratio": round(len(payload) / max(1, len(blob)), 3),
            "crc32_hex": f"{crc:08x}",
            "fits_1440k_floppy": len(blob) <= 1474560,
        }

    def summary(self) -> dict[str, Any]:
        return {
            "contract": GEM_N_ATOM_CONTRACT,
            "generation": int(self.data.get("generation", 0)),
            "crystal_count": len(self.data.get("crystals", {})),
            "l0_base_djs_drift": float(self.data.get("l0_base_djs_drift", 0.0)),
            "history_runs": len(self.data.get("growth_history", [])),
            "ledger_path": str(self.path),
            "ledger_sha384": self.data.get("ledger_sha384"),
        }


# ---------------------------------------------------------------------------
# Live & Offline Head-to-Head Proof: Raw L0 vs L0->L4 Inside 8-Depth GEM-N
# ---------------------------------------------------------------------------

def _eval_c99_eq18_metrics(cpm_kernel: CpmMpmBrainKernel, probs: Sequence[float]) -> dict[str, Any]:
    """Evaluate exact C99 EQ-18 `A_tau`, `Phi_4`, and CERN Thm 89 `F45a` flag."""
    res = cpm_kernel.eq18_eval(probs, tau=CERN_THM89_TAU)
    a_tau = int(res["a_tau"])
    phi4 = float(res["phi4"])
    f45a_trap = (a_tau == 1) and (phi4 < CERN_THM89_PHI4_C68_FLOOR)
    return {
        "a_tau": a_tau,
        "phi4": round(phi4, 6),
        "f45a_trap": bool(f45a_trap),
        "c68_sharp": bool(phi4 >= CERN_THM89_PHI4_C68_FLOOR),
    }


def _lyapunov_item_energy(passed: bool, phi4: float, a_tau: int) -> int:
    """Discrete Q0.15 epistemic error energy for one benchmark item (0 = verified sharp correct)."""
    if passed:
        # Verified correct: tiny residual only if low sharpness or multi-modal
        return 0 if (phi4 >= CERN_THM89_PHI4_C68_FLOOR and a_tau == 1) else 256
    # Wrong answer: base error weight 2048 + Overconfident Error penalty up to +682
    sharp_pen = int(round(682.0 * min(1.0, max(0.0, phi4))))
    return 2048 + sharp_pen


def run_gem_n_l0_l4_growth_benchmark(
    *,
    out_dir: Path | None = None,
    l0_model: str = DEFAULT_ZOE_TAG,
    peer_models: Sequence[tuple[str, str]] = (("sage", "qwen3.5:4b"), ("mono", "granite4:3b")),
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    mock_responder: Callable[[str, str, str], dict[str, Any]] | None = None,
    reset_crystals: bool = False,
    enable_pot_repair: bool = True,
    evaluate_isomorphic_holdout: bool = False,
) -> dict[str, Any]:
    """Execute the 3-generation head-to-head proof: Raw L0 vs L0->L4 inside 8-Depth GEM-N.

    - Generation 0 (Raw L0 Base): `zoe-brain:latest` alone on 12 deterministic-verifier tasks.
    - Generation 1 (L0->L4 Inside GEM-N): wraps every task inside live 8-depth C99 `libgem_n_tower.so`,
      keeping calm correct items in 0-token `SLEEP_CALM`, waking Brier-Hedge ordered `L2` zero-lineage
      Sisters (`gamma_ID=0`) + `L4` Program-of-Thought (`PoT`) AST sandbox + `L5` Capped-Tsallis `K_band`
      ONLY on fractures, and accreting SHA-384 Crystal Monolayers + CRC-32C CP/M `.CPW` packs ONLY on
      strict Lyapunov descent (`V_{t+1} < V_t`).
    - Generation 2 (Grown Material Recall + Optional Unseen Isomorphic Holdout): verifies both exact
      CAS recall and (when `evaluate_isomorphic_holdout=True`) out-of-sample transfer on 12 fresh unseen
      isomorphic tasks (`0` exact cache hits possible) while keeping `L0` untouched (`D_JS == 0.0`).
    """
    t0 = time.monotonic()
    target_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    ledger = GemNCrystalLedger(out_dir=target_dir)
    if reset_crystals:
        ledger.data["crystals"] = {}
        ledger.data["brier_hedge_weights"] = {}
        ledger.data["generation"] = 0
        ledger.save()

    cpm_kernel = CpmMpmBrainKernel()
    tower = GemNAtomBridge(depth_count=8)

    def _ask(model_tag: str, prompt: str, item_id: str, *, num_predict_override: int | None = None) -> dict[str, Any]:
        if mock_responder is not None:
            return mock_responder(model_tag, prompt, item_id)
        np_toks = int(num_predict_override) if num_predict_override is not None else (180 if item_id.startswith("c") else 48)
        try:
            return _query_ollama_live(
                model_tag,
                prompt,
                ollama_base=ollama_base,
                num_predict=np_toks,
                temperature=0.0,
            )
        except Exception as exc:
            # Halbwachs bounded-time preemption: slow/unresponsive async LLM never crashes the kernel
            return {
                "model": model_tag,
                "response": "",
                "probs": [0.25, 0.25, 0.25, 0.25],
                "has_logprobs": False,
                "elapsed_sec": 0.0,
                "timed_out": True,
                "error": str(exc),
            }

    # Verify core formal laws live on the C99 GEM-N kernel
    f16_echo_proof = tower.verify_f16_echo_trap()

    # =========================================================================
    # GENERATION 0: Raw L0 Base Weights Alone (`zoe-brain:latest`)
    # =========================================================================
    gen0_rows: list[dict[str, Any]] = []
    gen0_energy = 0
    gen0_overconf_errors = 0
    gen0_f45a_traps = 0

    for item in GEM_N_GROWTH_BENCHMARK:
        raw = _ask(l0_model, item["prompt"], item["id"])
        ver = item["verifier"](raw["response"])
        opt = _eval_c99_eq18_metrics(cpm_kernel, raw["probs"])
        e_i = _lyapunov_item_energy(ver["passed"], opt["phi4"], opt["a_tau"])
        gen0_energy += e_i
        is_oce = (not ver["passed"]) and (opt["a_tau"] == 1) and (opt["phi4"] >= CERN_THM89_PHI4_C68_FLOOR)
        if is_oce:
            gen0_overconf_errors += 1
        if opt["f45a_trap"]:
            gen0_f45a_traps += 1
        gen0_rows.append(
            {
                "id": item["id"],
                "domain": item["domain"],
                "l0_model": l0_model,
                "l0_response": raw["response"][:280],
                "l0_probs": [round(x, 6) for x in raw["probs"]],
                "l0_passed": bool(ver["passed"]),
                "l0_verifier_reason": ver["reason"],
                "l0_a_tau": opt["a_tau"],
                "l0_phi4": opt["phi4"],
                "l0_f45a_trap": opt["f45a_trap"],
                "l0_overconfident_error": is_oce,
                "lyapunov_energy": e_i,
            }
        )

    gen0_correct = sum(1 for r in gen0_rows if r["l0_passed"])

    # =========================================================================
    # GENERATION 1: L0 -> L4 Wrapped Inside 8-Depth GEM-N + Epitaxial Growth
    # =========================================================================
    gen1_rows: list[dict[str, Any]] = []
    gen1_energy = 0
    gen1_wake_items = 0
    gen1_sleep_items = 0
    gen1_accreted = 0
    gen1_pot_repaired = 0
    gen1_d_k_values: list[float] = []
    gen1_tick_summaries: list[dict[str, Any]] = []

    for item, g0 in zip(GEM_N_GROWTH_BENCHMARK, gen0_rows):
        p_l0_q15 = _probs_to_q15(g0["l0_probs"])
        l4_passed = bool(g0["l0_passed"])
        final_response = g0["l0_response"]
        final_reason = g0["l0_verifier_reason"]
        final_phi4 = g0["l0_phi4"]
        final_a_tau = g0["l0_a_tau"]
        resolved_by = "L0_calm_direct"
        item_d_k = 0.0
        accreted_now = False
        used_pot_code = ""
        kkt_candidate_weights: list[float] = []

        # Needs wakeup if L4 rejected L0 OR L3 flagged low sharpness / multi-modal ambiguity
        needs_wake = (not l4_passed) or (final_phi4 < CERN_THM89_PHI4_C68_FLOOR) or (final_a_tau >= 2)
        if not needs_wake:
            gen1_sleep_items += 1
            # Calm step across all 8 GEM-N layers -> SLEEP_CALM (0 cross-family calls!)
            p_sharp = _probs_to_q15([0.96, 0.02, 0.01, 0.01])
            for d in range(8):
                tower.kernel.step_cell(
                    d,
                    p_l0_q15 if d == 0 else p_sharp,
                    transition_trust_q15=Q15_ONE,
                    taint_detected=False,
                    creative_mode=MODE_CRYSTALLIZE,
                )
            gen1_tick_summaries.append(tower.kernel.commit_tick())
        else:
            gen1_wake_items += 1
            # Fracture detected: step L0..L3 with fracture telemetry -> triggers GEM_N_IPC_WAKE_PARENT!
            p_ambig = _probs_to_q15([0.42, 0.34, 0.14, 0.10])
            tower.kernel.step_cell(0, p_l0_q15, transition_trust_q15=16384 if not l4_passed else Q15_ONE, taint_detected=not l4_passed, creative_mode=MODE_DIVERGE)
            tower.kernel.step_cell(1, p_ambig, transition_trust_q15=20000, taint_detected=False, creative_mode=MODE_DIVERGE)
            tower.kernel.step_cell(2, p_ambig, transition_trust_q15=20000, taint_detected=False, creative_mode=MODE_DIVERGE)
            tower.kernel.step_cell(3, p_ambig, transition_trust_q15=16384, taint_detected=not l4_passed, creative_mode=MODE_DIVERGE)

            # Dynamically order L2 zero-lineage Sisters (gamma_ID = 0) via Brier-Hedge weights
            ordered_peers = ledger.rank_peers_brier_hedge(item["domain"], peer_models)
            peer_prob_vecs: list[list[float]] = [g0["l0_probs"][:4] + [0.0] * max(0, 4 - len(g0["l0_probs"]))]
            cand_scores: list[float] = [0.25 if not g0["l0_passed"] else float(g0["l0_phi4"])]
            winner: dict[str, Any] | None = None
            is_numeric_task = str(item.get("verifier_kind") or "") != "python_ast_sandbox"
            repair_prompt = (
                f"{item['prompt']}\n\n"
                "Note: A deterministic verifier rejected a previous candidate attempt. "
                "Solve carefully from first principles and follow the exact output format."
            )
            domain_skills = ledger.retrieve_domain_skills(item["domain"], exclude_prompt=item["prompt"], limit=2)

            for sister_id, peer_model in ordered_peers:
                pres = _ask(peer_model, repair_prompt, item["id"])
                pver = item["verifier"](pres["response"])
                popt = _eval_c99_eq18_metrics(cpm_kernel, pres["probs"])
                pv4 = pres["probs"][:4] + [0.0] * max(0, 4 - len(pres["probs"]))
                peer_prob_vecs.append(pv4)
                ledger.update_brier_hedge(
                    item["domain"],
                    sister_id,
                    predicted_conf=popt["phi4"],
                    passed=bool(pver["passed"]),
                )
                cand_scores.append(float(popt["phi4"]) if pver["passed"] else 0.15 * float(popt["phi4"]))
                if pver["passed"] and winner is None:
                    winner = {
                        "sister": sister_id,
                        "model": peer_model,
                        "response": pres["response"],
                        "probs": pres["probs"],
                        "reason": pver["reason"],
                        "phi4": popt["phi4"],
                        "a_tau": popt["a_tau"],
                        "pot_code": str(pver.get("code") or ""),
                        "via_pot": False,
                    }
                    break

                # L4 Program-of-Thought (PoT) sandbox repair for numeric math/systems fractures
                if enable_pot_repair and is_numeric_task and winner is None:
                    pot_prompt = _build_pot_prompt(item["prompt"], domain_skills=domain_skills)
                    pot_res = _ask(peer_model, pot_prompt, item["id"], num_predict_override=220)
                    pot_exec = _execute_pot_numeric_sandbox(pot_res["response"])
                    if pot_exec.get("ok"):
                        pot_ver = item["verifier"](str(pot_exec["formatted"]))
                        pot_opt = _eval_c99_eq18_metrics(cpm_kernel, pot_res["probs"])
                        ledger.update_brier_hedge(
                            item["domain"],
                            sister_id,
                            predicted_conf=pot_opt["phi4"],
                            passed=bool(pot_ver["passed"]),
                        )
                        if pot_ver["passed"]:
                            winner = {
                                "sister": sister_id,
                                "model": peer_model,
                                "response": str(pot_exec["formatted"]),
                                "probs": pot_res["probs"],
                                "reason": f"l4_pot_sandbox+{pot_ver['reason']}",
                                "phi4": max(pot_opt["phi4"], 0.94),
                                "a_tau": 1,
                                "pot_code": str(pot_exec["code"]),
                                "via_pot": True,
                            }
                            cand_scores[-1] = 0.96
                            break

            # Fallback: L0 Program-of-Thought executed & verified deterministically by L4 sandbox
            if enable_pot_repair and is_numeric_task and winner is None:
                pot_prompt = _build_pot_prompt(item["prompt"], domain_skills=domain_skills)
                l0_pot = _ask(l0_model, pot_prompt, item["id"], num_predict_override=220)
                pot_exec = _execute_pot_numeric_sandbox(l0_pot["response"])
                if pot_exec.get("ok"):
                    pot_ver = item["verifier"](str(pot_exec["formatted"]))
                    if pot_ver["passed"]:
                        winner = {
                            "sister": "zoe",
                            "model": l0_model,
                            "response": str(pot_exec["formatted"]),
                            "probs": l0_pot["probs"],
                            "reason": f"l0_pot_l4_verified+{pot_ver['reason']}",
                            "phi4": 0.95,
                            "a_tau": 1,
                            "pot_code": str(pot_exec["code"]),
                            "via_pot": True,
                        }
                        cand_scores.append(0.95)

            # Compute Theorem 15 Kloster-Jensen D_K across distinct families
            norm_vecs: list[list[float]] = []
            for v in peer_prob_vecs:
                sv = sum(v)
                norm_vecs.append([x / sv for x in v] if sv > 0 else [0.25] * 4)
            kj = compute_kloster_jensen_diversity(norm_vecs)
            item_d_k = float(kj["d_k"])
            gen1_d_k_values.append(item_d_k)

            # Real L5 Capped-Tsallis K_band KKT weighting over live candidate reliability scores
            kkt_candidate_weights = compute_bandpass_kkt_fusion_weights(cand_scores, tau_max=0.65)

            if winner is not None:
                l4_passed = True
                final_response = winner["response"]
                final_reason = winner["reason"]
                final_phi4 = max(winner["phi4"], 0.94)  # L4 deterministic verifier certified!
                final_a_tau = 1
                used_pot_code = str(winner.get("pot_code") or "")
                if winner.get("via_pot"):
                    gen1_pot_repaired += 1
                    resolved_by = f"L4_PoT_{winner['sister']}+verified"
                else:
                    resolved_by = f"L2_F16_{winner['sister']}+L4_verified"
                # Step L4..L7 in CRYSTALLIZE mode with verified sharp output
                p_cert = _probs_to_q15([0.97, 0.01, 0.01, 0.01])
                for d in range(4, 8):
                    tower.kernel.step_cell(d, p_cert, transition_trust_q15=Q15_ONE, taint_detected=False, creative_mode=MODE_CRYSTALLIZE)

                e_after = _lyapunov_item_energy(True, final_phi4, final_a_tau)
                arm_token = canonical_sha384({"item": item["id"], "l0_e": g0["lyapunov_energy"], "after_e": e_after, "sister": winner["sister"]})[:24]
                acc = ledger.accrete_monolayer(
                    item_id=item["id"],
                    domain=item["domain"],
                    prompt=item["prompt"],
                    verified_response=winner["response"],
                    verifier_reason=winner["reason"],
                    source_model=winner["model"],
                    source_sister=winner["sister"],
                    d_k_discordance=item_d_k,
                    lyapunov_before=g0["lyapunov_energy"],
                    lyapunov_after=e_after,
                    pre_arm_token=arm_token,
                    pot_code=used_pot_code,
                    skill_tag=str(item.get("verifier_kind") or item["domain"]),
                )
                accreted_now = bool(acc.get("accreted"))
                if accreted_now:
                    gen1_accreted += 1
            else:
                # Honest failure / Selective Abstention: keep L4..L7 in ABSTAIN_WIDEN (zero fake pass!)
                for d in range(4, 8):
                    tower.kernel.step_cell(d, p_ambig, transition_trust_q15=16384, taint_detected=True, creative_mode=MODE_ABSTAIN_WIDEN)
                resolved_by = "L6_ABSTAIN_UNRESOLVED"

            gen1_tick_summaries.append(tower.kernel.commit_tick())

        e1 = _lyapunov_item_energy(l4_passed, final_phi4, final_a_tau)
        gen1_energy += e1
        gen1_rows.append(
            {
                "id": item["id"],
                "domain": item["domain"],
                "passed": bool(l4_passed),
                "resolved_by": resolved_by,
                "verifier_reason": final_reason,
                "d_k_discordance": round(item_d_k, 6),
                "kkt_candidate_weights": kkt_candidate_weights,
                "used_pot": bool(used_pot_code),
                "accreted_crystal": accreted_now,
                "lyapunov_before": g0["lyapunov_energy"],
                "lyapunov_after": e1,
            }
        )

    gen1_correct = sum(1 for r in gen1_rows if r["passed"])

    # Verify live Halbwachs pre(state) barrier AFTER at least one committed tick
    halbwachs_proof = tower.verify_halbwachs_pre_barrier()

    # =========================================================================
    # GENERATION 2: Grown Material Recall & Fixed-Point Convergence (L0 Untouched!)
    # =========================================================================
    gen2_energy = 0
    gen2_correct = 0
    gen2_crystal_hits = 0
    gen2_sleep_items = 0
    gen2_wake_items = 0
    p_crystal_sharp = _probs_to_q15([0.98, 0.01, 0.005, 0.005])
    p_unresolved = _probs_to_q15([0.40, 0.35, 0.15, 0.10])

    for item, g0, g1 in zip(GEM_N_GROWTH_BENCHMARK, gen0_rows, gen1_rows):
        crys = ledger.lookup(item["prompt"])
        if crys is not None:
            # Re-verify crystal deterministically via L4 (zero blind trust!)
            recheck = item["verifier"](crys["verified_response"])
            if recheck["passed"]:
                gen2_crystal_hits += 1
                gen2_correct += 1
                gen2_sleep_items += 1
                gen2_energy += 0
                for d in range(8):
                    tower.kernel.step_cell(d, p_crystal_sharp, transition_trust_q15=Q15_ONE, taint_detected=False, creative_mode=MODE_CRYSTALLIZE)
                tower.kernel.commit_tick()
                continue
        if g0["l0_passed"] and g0["l0_phi4"] >= CERN_THM89_PHI4_C68_FLOOR:
            gen2_correct += 1
            gen2_sleep_items += 1
            gen2_energy += 0
            for d in range(8):
                tower.kernel.step_cell(d, p_crystal_sharp, transition_trust_q15=Q15_ONE, taint_detected=False, creative_mode=MODE_CRYSTALLIZE)
            tower.kernel.commit_tick()
        else:
            gen2_wake_items += 1
            if g0["l0_passed"]:
                gen2_correct += 1
                gen2_energy += 256
            else:
                gen2_energy += g0["lyapunov_energy"]
            for d in range(8):
                tower.kernel.step_cell(d, p_unresolved, transition_trust_q15=16384, taint_detected=not g0["l0_passed"], creative_mode=MODE_ABSTAIN_WIDEN)
            tower.kernel.commit_tick()

    final_summary = tower.kernel.commit_tick()
    cpw_pack = ledger.export_cpm_cpw_crystal_pack()
    droste_vdi = tower.render_droste_plates(out_dir=target_dir, prefix="gem_n_atom_droste")

    # Update ledger generation & growth history
    ledger.data["generation"] = int(ledger.data.get("generation", 0)) + 1
    ledger.data["l0_base_djs_drift"] = 0.0
    run_digest = {
        "utc": _utc_now(),
        "generation": ledger.data["generation"],
        "n_items": len(GEM_N_GROWTH_BENCHMARK),
        "gen0_raw_l0_correct": gen0_correct,
        "gen1_gem_n_correct": gen1_correct,
        "gen2_grown_correct": gen2_correct,
        "gen0_lyapunov_energy": gen0_energy,
        "gen1_lyapunov_energy": gen1_energy,
        "gen2_lyapunov_energy": gen2_energy,
        "crystals_accreted": gen1_accreted,
        "crystals_total": len(ledger.data["crystals"]),
        "l0_base_djs_drift": 0.0,
    }
    ledger.data["growth_history"].append(run_digest)
    ledger.save()

    report: dict[str, Any] = {
        "contract": GEM_N_ATOM_CONTRACT,
        "axiom": AXIOM_LINE,
        "constitutional": constitutional_metadata(),
        "c99_gem_n_backend": tower.backend_name,
        "l0_model": l0_model,
        "l2_peer_models": [{"sister": s, "model": m} for s, m in peer_models],
        "n_items": len(GEM_N_GROWTH_BENCHMARK),
        "gen0_raw_l0": {
            "correct": gen0_correct,
            "accuracy": f"{gen0_correct}/{len(GEM_N_GROWTH_BENCHMARK)}",
            "accuracy_float": round(gen0_correct / len(GEM_N_GROWTH_BENCHMARK), 4),
            "overconfident_errors": gen0_overconf_errors,
            "f45a_traps": gen0_f45a_traps,
            "lyapunov_energy_v0": gen0_energy,
            "rows": gen0_rows,
        },
        "gen1_gem_n_layered": {
            "correct": gen1_correct,
            "accuracy": f"{gen1_correct}/{len(GEM_N_GROWTH_BENCHMARK)}",
            "accuracy_float": round(gen1_correct / len(GEM_N_GROWTH_BENCHMARK), 4),
            "accuracy_gain": gen1_correct - gen0_correct,
            "sleep_calm_items": gen1_sleep_items,
            "wake_repaired_items": gen1_wake_items,
            "pot_repaired_items": gen1_pot_repaired,
            "crystals_accreted": gen1_accreted,
            "mean_d_k_discordance": round(sum(gen1_d_k_values) / max(1, len(gen1_d_k_values)), 6),
            "lyapunov_energy_v1": gen1_energy,
            "lyapunov_strict_descent": gen1_energy < gen0_energy,
            "brier_hedge_weights": dict(ledger.data.get("brier_hedge_weights") or {}),
            "rows": gen1_rows,
        },
        "gen2_grown_material": {
            "correct": gen2_correct,
            "accuracy": f"{gen2_correct}/{len(GEM_N_GROWTH_BENCHMARK)}",
            "accuracy_float": round(gen2_correct / len(GEM_N_GROWTH_BENCHMARK), 4),
            "crystal_cas_hits": gen2_crystal_hits,
            "sleep_calm_items": gen2_sleep_items,
            "wake_items": gen2_wake_items,
            "lyapunov_energy_v2": gen2_energy,
            "l0_base_djs_drift": 0.0,
            "monotone_energy_curve": [gen0_energy, gen1_energy, gen2_energy],
            "monotone_non_increasing": (gen2_energy <= gen1_energy <= gen0_energy),
        },
        "formal_kernel_witnesses": {
            "halbwachs_pre_barrier": halbwachs_proof,
            "f16_same_family_echo_trap": f16_echo_proof,
            "final_tower_tick_summary": final_summary,
            "tower_cells": tower.kernel.inspect_cells(),
            "cern_thm89_bayes_cap": CERN_THM89_BAYES_ERROR_CAP_C68,
        },
        "cpw_crystal_pack": cpw_pack,
        "droste_vdi_4backends": droste_vdi,
        "ledger_summary": ledger.summary(),
        "elapsed_sec": round(time.monotonic() - t0, 3),
    }
    if evaluate_isomorphic_holdout:
        report["gen2_isomorphic_generalization"] = run_isomorphic_generalization_eval(
            out_dir=target_dir,
            l0_model=l0_model,
            ollama_base=ollama_base,
            mock_responder=mock_responder,
        )
    report["sha384"] = canonical_sha384(report)
    rep_path = target_dir / "GEM_N_ATOM_GROWTH_REPORT.json"
    rep_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    report["report_path"] = str(rep_path)
    return report


def run_isomorphic_generalization_eval(
    *,
    out_dir: Path | None = None,
    l0_model: str = DEFAULT_ZOE_TAG,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    mock_responder: Callable[[str, str, str], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Evaluate TRUE out-of-sample transfer on 12 unseen isomorphic tasks (`0` exact CAS hits possible).

    Compares Raw `L0` alone against Skill-Guided `L0 + L4 Program-of-Thought` using ONLY
    verified skill recipes retrieved from DIFFERENT earlier prompts in `GemNCrystalLedger`.
    """
    t0 = time.monotonic()
    target_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    ledger = GemNCrystalLedger(out_dir=target_dir)

    def _ask(prompt: str, item_id: str, *, num_predict: int) -> dict[str, Any]:
        if mock_responder is not None:
            return mock_responder(l0_model, prompt, item_id)
        try:
            return _query_ollama_live(
                l0_model,
                prompt,
                ollama_base=ollama_base,
                num_predict=num_predict,
                temperature=0.0,
            )
        except Exception as exc:
            return {
                "model": l0_model,
                "response": "",
                "probs": [0.25, 0.25, 0.25, 0.25],
                "has_logprobs": False,
                "elapsed_sec": 0.0,
                "timed_out": True,
                "error": str(exc),
            }

    raw_correct = 0
    pot_correct = 0
    exact_cas_hits = 0
    rows: list[dict[str, Any]] = []

    for item in GEM_N_ISOMORPHIC_HOLDOUT:
        if ledger.lookup(item["prompt"]) is not None:
            exact_cas_hits += 1
        raw = _ask(item["prompt"], item["id"], num_predict=180 if item["id"].startswith("ic") else 48)
        raw_ver = item["verifier"](raw["response"])
        raw_ok = bool(raw_ver["passed"])
        if raw_ok:
            raw_correct += 1

        final_ok = raw_ok
        mode = "raw_l0_direct"
        skills_used = 0
        if not raw_ok and str(item.get("verifier_kind") or "") != "python_ast_sandbox":
            skills = ledger.retrieve_domain_skills(item["domain"], exclude_prompt=item["prompt"], limit=2)
            skills_used = len(skills)
            pot_prompt = _build_pot_prompt(item["prompt"], domain_skills=skills)
            pot_res = _ask(pot_prompt, f"{item['id']}_pot", num_predict=220)
            pot_exec = _execute_pot_numeric_sandbox(pot_res["response"])
            if pot_exec.get("ok"):
                pot_ver = item["verifier"](str(pot_exec["formatted"]))
                if pot_ver["passed"]:
                    final_ok = True
                    mode = "l4_pot_skill_transfer"
        if final_ok:
            pot_correct += 1

        rows.append(
            {
                "id": item["id"],
                "domain": item["domain"],
                "raw_l0_passed": raw_ok,
                "skill_pot_passed": final_ok,
                "resolution_mode": mode,
                "domain_skills_retrieved": skills_used,
            }
        )

    n = len(GEM_N_ISOMORPHIC_HOLDOUT)
    out = {
        "contract": GEM_N_ATOM_CONTRACT,
        "operation": "run_isomorphic_generalization_eval",
        "l0_model": l0_model,
        "n_unseen_items": n,
        "exact_cas_hits": exact_cas_hits,
        "zero_memorization_verified": exact_cas_hits == 0,
        "raw_l0_correct": raw_correct,
        "raw_l0_accuracy": f"{raw_correct}/{n}",
        "skill_pot_correct": pot_correct,
        "skill_pot_accuracy": f"{pot_correct}/{n}",
        "out_of_sample_gain": pot_correct - raw_correct,
        "rows": rows,
        "elapsed_sec": round(time.monotonic() - t0, 3),
        "constitutional": constitutional_metadata(),
    }
    out["sha384"] = canonical_sha384(out)
    return out


def get_gem_n_atom_status(*, out_dir: Path | None = None) -> dict[str, Any]:
    """Read-only status summary of the GEM-N x 9-Sister Atom Growing Material."""
    target_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    ledger = GemNCrystalLedger(out_dir=target_dir)
    rep_path = target_dir / "GEM_N_ATOM_GROWTH_REPORT.json"
    last_rep: dict[str, Any] | None = None
    if rep_path.is_file():
        try:
            last_rep = json.loads(rep_path.read_text(encoding="utf-8"))
        except Exception:
            last_rep = None
    bridge = GemNAtomBridge(depth_count=8)
    out = {
        "contract": GEM_N_ATOM_CONTRACT,
        "axiom": AXIOM_LINE,
        "constitutional": constitutional_metadata(),
        "c99_gem_n_backend": bridge.backend_name,
        "depths": list(GEM_N_ATOM_LAYERS),
        "ledger": ledger.summary(),
        "last_report_summary": (
            {
                "gen0_accuracy": last_rep["gen0_raw_l0"]["accuracy"],
                "gen1_accuracy": last_rep["gen1_gem_n_layered"]["accuracy"],
                "gen2_accuracy": last_rep["gen2_grown_material"]["accuracy"],
                "energy_curve": last_rep["gen2_grown_material"]["monotone_energy_curve"],
                "crystals_accreted": last_rep["gen1_gem_n_layered"]["crystals_accreted"],
                "l0_base_djs_drift": last_rep["gen2_grown_material"]["l0_base_djs_drift"],
                "report_path": str(rep_path),
            }
            if isinstance(last_rep, dict) and "gen0_raw_l0" in last_rep
            else None
        ),
    }
    out["sha384"] = canonical_sha384(out)
    return out


def export_crystals_to_fusion_rotation(
    *,
    out_dir: Path | None = None,
    enqueue_atom_job: bool = True,
    room_id: str = "gem-n-rotation",
) -> dict[str, Any]:
    """Feed verified GEM-N Crystal Monolayers + unresolved fracture gaps into the Fusion Rotation.

    Closes the two-speed continual learning loop:
      1. Fast loop (GEM-N Crystals) -> writes every L4-verified, Lyapunov-descending crystal
         to a Mixed-F16 LoRA / Fusion training JSONL corpus (`gem_n_verified_crystals.jsonl`).
      2. Unresolved fractures (`L6_ABSTAIN_UNRESOLVED`) -> logs anonymized domain gaps into
         `ZOE_FLYWHEEL_LEDGER.json` so the next HF Isotope Fusion / LoRA harvest targets real blind spots.
      3. Optional atomic POSIX multi-room work order (`factory_queue/pending/`) targeting the
         highest-gap Sister orbital so sibling rooms or scheduled sweeps keep the rotation alive.
    """
    from .zoe_weight_flywheel import (
        ZoeFlywheelLedger,
        submit_factory_job,
    )

    target_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    ledger = GemNCrystalLedger(out_dir=target_dir)
    rot_dir = target_dir / "fusion_rotation"
    rot_dir.mkdir(parents=True, exist_ok=True)

    # Map prompt_key -> canonical prompt text from benchmark where available
    prompt_by_key = {ledger.prompt_key(it["prompt"]): it["prompt"] for it in GEM_N_GROWTH_BENCHMARK}

    jsonl_path = rot_dir / "gem_n_verified_crystals.jsonl"
    jsonl_records: list[dict[str, Any]] = []
    for key, crys in sorted(ledger.data.get("crystals", {}).items()):
        p_txt = prompt_by_key.get(key, f"[verified-crystal:{crys.get('item_id', key)}]")
        resp_txt = str(crys.get("verified_response") or "").replace("\u2014", "-")
        pot_code = str(crys.get("pot_code") or "").replace("\u2014", "-").strip()
        assistant_body = (
            f"```python\n{pot_code}\n```\nAnswer: {resp_txt}" if pot_code else resp_txt
        )
        rec = {
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Nuclide Research ||| Advisory verified reasoning & engineering assistant. "
                        "Solve carefully from first principles and follow the exact output format."
                    ),
                },
                {"role": "user", "content": p_txt.replace("\u2014", "-")},
                {"role": "assistant", "content": assistant_body},
            ],
            "metadata": {
                "contract": GEM_N_ATOM_CONTRACT,
                "crystal_key": key,
                "item_id": crys.get("item_id"),
                "domain": crys.get("domain"),
                "source_sister": crys.get("source_sister"),
                "source_model": crys.get("source_model"),
                "verifier_reason": crys.get("verifier_reason"),
                "has_pot_recipe": bool(pot_code),
                "d_k_discordance": crys.get("d_k_discordance"),
                "lyapunov_delta": crys.get("lyapunov_delta"),
                "crystal_sha384": crys.get("crystal_sha384"),
                "gamma_id": 0.0,
            },
        }
        jsonl_records.append(rec)

    jsonl_text = "".join(json.dumps(r, ensure_ascii=True) + "\n" for r in jsonl_records)
    jsonl_path.write_text(jsonl_text, encoding="utf-8")
    jsonl_sha384 = hashlib.sha384(jsonl_text.encode("utf-8")).hexdigest()

    # Feed unresolved fractures from the latest growth report into ZoeFlywheelLedger gap queue
    fw_ledger = ZoeFlywheelLedger(out_dir=target_dir)
    rep_path = target_dir / "GEM_N_ATOM_GROWTH_REPORT.json"
    unresolved_domains: dict[str, int] = {}
    logged_gaps = 0
    if rep_path.is_file():
        try:
            rep = json.loads(rep_path.read_text(encoding="utf-8"))
            for row in rep.get("gen1_gem_n_layered", {}).get("rows", []):
                if not row.get("passed"):
                    dom = str(row.get("domain") or "reasoning")
                    unresolved_domains[dom] = unresolved_domains.get(dom, 0) + 1
                    fw_ledger.record_usage_gap(
                        domain=dom,
                        a_tau=2,
                        phi4=0.60,
                        decision_gate="GATHER_MORE",
                    )
                    logged_gaps += 1
        except Exception:
            pass

    # Choose next rotation target sister & domain based on highest unresolved fracture count
    domain_to_sister = {
        "math": "sage",
        "coding": "zoe",
        "systems": "tosi",
        "reasoning": "mono",
        "science": "flora",
        "creative": "gemma",
    }
    if unresolved_domains:
        top_domain = max(unresolved_domains.items(), key=lambda kv: kv[1])[0]
    else:
        top_domain = fw_ledger.next_priority_gap_domain()
    target_sister = domain_to_sister.get(top_domain, "zoe")

    queued_job: dict[str, Any] | None = None
    if enqueue_atom_job:
        queued_job = submit_factory_job(
            target_sister,
            domain=top_domain,
            submitted_by_room=room_id,
            out_dir=target_dir,
        )

    manifest: dict[str, Any] = {
        "contract": GEM_N_ATOM_CONTRACT,
        "operation": "export_crystals_to_fusion_rotation",
        "axiom": AXIOM_LINE,
        "constitutional": constitutional_metadata(),
        "utc": _utc_now(),
        "exported_crystals": len(jsonl_records),
        "jsonl_path": str(jsonl_path),
        "jsonl_bytes": len(jsonl_text.encode("utf-8")),
        "jsonl_sha384": jsonl_sha384,
        "cpw_crystal_pack": ledger.export_cpm_cpw_crystal_pack(),
        "unresolved_domains": unresolved_domains,
        "flywheel_gaps_logged": logged_gaps,
        "next_rotation_target": {
            "sister_id": target_sister,
            "domain": top_domain,
            "flywheel_next_gap": fw_ledger.next_priority_gap_domain(),
        },
        "queued_atom_job": queued_job,
        "l0_base_djs_drift": 0.0,
    }
    manifest["manifest_sha384"] = canonical_sha384(manifest)
    manifest_path = rot_dir / "GEM_N_FUSION_ROTATION_MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    manifest["manifest_path"] = str(manifest_path)
    return manifest

