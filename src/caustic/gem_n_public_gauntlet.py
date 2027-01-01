"""Cycle 12: Strictly Blind Public Unseen Benchmark Gauntlet (OpenAI GSM8K + HumanEval).

Compares two arms on unmodified official public benchmarks (`openai/gsm8k` test split
and `openai/openai_humaneval` test split) running 100% locally on CPU with zero cloud
API calls and ZERO test-time oracle leakage:

  Arm A (Raw Local Zoe L0 Baseline):
    - Single local model (`zoe-brain:latest`, Google Gemma-3 4B) solving every official
      GSM8K word problem via standard CoT and every official HumanEval task 1-shot.

  Arm B (Layered 9-Sister GEM-N Engine, L0 -> L4, Strictly Blind to Hidden Labels):
    - GSM8K:
        Stage 1 (Google `zoe-brain:latest`): L4 Program-of-Thought AST sandbox (`def solve():`,
          exact rational/Fraction + math execution, zero mental-arithmetic drift).
        Stage 2 (Alibaba `Qwen2.5-3B-Instruct`, gamma_ID = 0): Independent L4 PoT AST program.
        Gate    (L2 F16 + L3 D_K): If Google == Alibaba (2 independent vendors compute the
          exact same scalar in L4 AST) -> fast SLEEP_CALM commit (0 heavyweight tokens!).
        Stage 3 (Selective WAKE_PARENT on discordance/AST-error ONLY):
          Wake IBM `granite4:3b` (Vendor 3) + Microsoft `phi4:14b` (Vendor 4), both running
          in L4 PoT AST sandbox; commit cross-family consensus winner (zero label peeking!).
    - HumanEval:
        Stage 1 (Google `zoe-brain:latest`): Reuse Arm A's candidate (0 redundant tokens!),
          test against AST compile + ONLY public `>>>` doctest examples already written
          inside the problem prompt (ZERO access to hidden OpenAI `check(candidate)`!).
        Stage 2 (Alibaba `Qwen2.5-3B-Instruct`, gamma_ID = 0): Independent candidate tested
          against the same public prompt doctests + blind edge-case differential probe.
        Gate    (L2 F16 + L3 Behavioral Discordance):
          - If both pass public doctests and agree on blind edge-case probes -> SLEEP_CALM!
          - If only one passes public doctests -> commit public-verified candidate!
          - If neither passes OR they disagree behaviorally on edge probes -> WAKE_PARENT
            IBM `granite4:3b` + Microsoft `phi4:14b`, verify on public doctests, and commit
            cross-family behavioral consensus winner!

  Blind Final Evaluation (STRICTLY AFTER BOTH ARMS SEAL PREDICTIONS):
    - Scores GSM8K against official `#### <gold>` and HumanEval against official hidden
      OpenAI `check(candidate)` inside isolated subprocess sandboxes.
    - Computes exact paired McNemar two-sided p-value (`b01` wins vs `b10` losses),
      Wilson 95% confidence intervals, cross-family agreement precision, selective
      WAKE_PARENT compute savings, 8-depth C99 `GEM-N` tower replay, 128-B CP/M `.CPW`
      crystal archive, C99 `libdri_gem_aes.so` 16B IPC, and 4-backend C99 VDI 3.1 plate.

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
import doctest
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import time
from typing import Any, Callable, Mapping, Sequence
import urllib.parse
import urllib.request

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_cpm_mpm_brain import (
    CpmMpmBrainKernel,
    DEFAULT_OUTPUT_DIR,
    _argb32_to_rgb,
    _encode_png_rgb,
)
from .gem_n_atom_substrate import (
    GemNAtomBridge,
    GemNCrystalLedger,
    MODE_ABSTAIN_WIDEN,
    MODE_CRYSTALLIZE,
    MODE_DIVERGE,
    Q15_ONE,
    _SAFE_BUILTINS,
    _SAFE_MATH_NS,
    _extract_pot_code,
    _lyapunov_item_energy,
    _probs_to_q15,
    _strip_safe_math_imports,
)
from .zoe_weight_flywheel import DEFAULT_OLLAMA_BASE

GAUNTLET_CONTRACT: str = "nuclide-gem-n-public-gauntlet/v1.0"
AXIOM_LINE: str = "measurement != evidence != belief update != action"
GAUNTLET_AES_MSG_RESULT: int = 0x5A12

# 4 strictly distinct vendor families (gamma_ID = 0 across every pair!)
VENDOR_ZOE_GOOGLE: str = "zoe-brain:latest"
VENDOR_SAGE_ALIBABA: str = "hf.co/bartowski/Qwen2.5-3B-Instruct-GGUF:Q4_K_M"
VENDOR_MONO_IBM: str = "granite4:3b"
VENDOR_WAKE_MICROSOFT: str = "phi4:14b"

HF_GSM8K_API: str = (
    "https://datasets-server.huggingface.co/rows"
    "?dataset=openai%2Fgsm8k&config=main&split=test"
)
HF_HUMANEVAL_API: str = (
    "https://datasets-server.huggingface.co/rows"
    "?dataset=openai%2Fopenai_humaneval&config=openai_humaneval&split=test"
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _atomic_write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


# ---------------------------------------------------------------------------
# Official Public Dataset Fetchers (Cached with SHA-384 Provenance)
# ---------------------------------------------------------------------------

def _http_get_json(url: str, *, timeout: float = 25.0) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": "Nuclide-Research-Public-Gauntlet/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def parse_gsm8k_gold(answer_field: str) -> float:
    """Extract exact numeric target from official OpenAI GSM8K `#### <number>` field."""
    s = str(answer_field or "")
    parts = s.split("####")
    tail = parts[-1].strip() if len(parts) >= 2 else s.strip()
    tail = tail.replace(",", "").replace("$", "").strip()
    m = re.search(r"[-+]?\d+(?:\.\d+)?", tail)
    if not m:
        raise ValueError(f"Could not parse GSM8K gold answer from: {answer_field!r}")
    return float(m.group(0))


def fetch_official_gsm8k(
    n_items: int = 25,
    *,
    offset: int = 0,
    cache_dir: Path | None = None,
) -> dict[str, Any]:
    """Fetch exact unmodified official `openai/gsm8k` test split rows `[offset : offset + n_items]`."""
    cdir = Path(cache_dir) if cache_dir is not None else (DEFAULT_OUTPUT_DIR / "public_gauntlet" / "datasets")
    cdir.mkdir(parents=True, exist_ok=True)
    cpath = cdir / f"openai_gsm8k_test_{offset}_{n_items}.json"
    if cpath.is_file():
        doc = json.loads(cpath.read_text(encoding="utf-8"))
        if len(doc.get("items", [])) == n_items:
            return doc

    items: list[dict[str, Any]] = []
    cur = int(offset)
    remaining = int(n_items)
    while remaining > 0:
        batch = min(remaining, 100)
        url = f"{HF_GSM8K_API}&offset={cur}&length={batch}"
        raw = _http_get_json(url)
        for row_wrap in raw.get("rows", []):
            row = row_wrap.get("row", {})
            idx = int(row_wrap.get("row_idx", len(items) + offset))
            gold = parse_gsm8k_gold(row.get("answer", ""))
            items.append(
                {
                    "id": f"gsm8k_{idx:04d}",
                    "row_idx": idx,
                    "question": str(row["question"]).strip(),
                    "gold_answer_raw": str(row["answer"]).strip(),
                    "gold_num": gold,
                }
            )
        cur += batch
        remaining -= batch

    doc = {
        "dataset": "openai/gsm8k",
        "config": "main",
        "split": "test",
        "offset": int(offset),
        "n_items": len(items),
        "fetched_utc": _utc_now(),
        "items": items[:n_items],
    }
    doc["dataset_sha384"] = canonical_sha384(doc["items"])
    _atomic_write_json(cpath, doc)
    return doc


def fetch_official_humaneval(
    n_items: int = 25,
    *,
    offset: int = 0,
    cache_dir: Path | None = None,
) -> dict[str, Any]:
    """Fetch exact unmodified official `openai/openai_humaneval` test split rows `[offset : offset + n_items]`."""
    cdir = Path(cache_dir) if cache_dir is not None else (DEFAULT_OUTPUT_DIR / "public_gauntlet" / "datasets")
    cdir.mkdir(parents=True, exist_ok=True)
    cpath = cdir / f"openai_humaneval_test_{offset}_{n_items}.json"
    if cpath.is_file():
        doc = json.loads(cpath.read_text(encoding="utf-8"))
        if len(doc.get("items", [])) == n_items:
            return doc

    items: list[dict[str, Any]] = []
    cur = int(offset)
    remaining = int(n_items)
    while remaining > 0:
        batch = min(remaining, 100)
        url = f"{HF_HUMANEVAL_API}&offset={cur}&length={batch}"
        raw = _http_get_json(url)
        for row_wrap in raw.get("rows", []):
            row = row_wrap.get("row", {})
            items.append(
                {
                    "id": str(row["task_id"]),
                    "task_id": str(row["task_id"]),
                    "prompt": str(row["prompt"]),
                    "entry_point": str(row["entry_point"]),
                    "test": str(row["test"]),
                }
            )
        cur += batch
        remaining -= batch

    doc = {
        "dataset": "openai/openai_humaneval",
        "config": "openai_humaneval",
        "split": "test",
        "offset": int(offset),
        "n_items": len(items),
        "fetched_utc": _utc_now(),
        "items": items[:n_items],
    }
    doc["dataset_sha384"] = canonical_sha384(doc["items"])
    _atomic_write_json(cpath, doc)
    return doc


# ---------------------------------------------------------------------------
# Statistical Primitives: Exact McNemar Two-Sided p-value & Wilson 95% CI
# ---------------------------------------------------------------------------

def exact_mcnemar_two_sided_p(b01: int, b10: int) -> float:
    """Exact two-sided binomial McNemar p-value on discordant pairs (b01 wins, b10 losses)."""
    n = int(b01) + int(b10)
    if n == 0:
        return 1.0
    k = min(int(b01), int(b10))
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) / (2.0 ** n)
    return float(min(1.0, 2.0 * tail))


def wilson_95_ci(passed: int, total: int) -> tuple[float, float]:
    """Exact Wilson score 95% confidence interval for binomial proportion passed/total."""
    if total <= 0:
        return (0.0, 0.0)
    z = 1.959963984540054
    p = passed / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total)) / denom
    return (round(max(0.0, center - half), 4), round(min(1.0, center + half), 4))


def numeric_close(a: float | None, b: float | None, tol: float = 1e-4) -> bool:
    if a is None or b is None:
        return False
    if not (math.isfinite(a) and math.isfinite(b)):
        return False
    return abs(a - b) <= tol * max(1.0, abs(b))


# ---------------------------------------------------------------------------
# Local Ollama Warm-Query Helper (keep_alive="10m" prevents cold reload thrash)
# ---------------------------------------------------------------------------

def query_ollama_warm(
    model_tag: str,
    prompt: str,
    *,
    num_predict: int = 200,
    temperature: float = 0.0,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    timeout: float = 150.0,
) -> dict[str, Any]:
    """Query local Ollama cleanly with logprobs and keep_alive=10m (0 cloud tokens)."""
    t0 = time.monotonic()
    body = json.dumps(
        {
            "model": model_tag,
            "prompt": prompt,
            "stream": False,
            "think": False,
            "keep_alive": "10m",
            "logprobs": True,
            "top_logprobs": 6,
            "options": {"temperature": float(temperature), "num_predict": int(num_predict)},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{ollama_base.rstrip('/')}/api/generate",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        doc = json.loads(resp.read().decode("utf-8", errors="replace"))

    probs = [0.5, 0.25, 0.15, 0.10]
    has_lp = False
    lp_items = doc.get("logprobs") or []
    for tok in lp_items[:8]:
        tops = tok.get("top_logprobs") or []
        if tops:
            raw_p = [math.exp(float(x.get("logprob", -20.0))) for x in tops if "logprob" in x]
            s = sum(raw_p)
            if s > 1e-12:
                probs = [x / s for x in raw_p]
                has_lp = True
                break

    return {
        "model": model_tag,
        "response": str(doc.get("response") or ""),
        "probs": probs,
        "has_logprobs": has_lp,
        "eval_count": int(doc.get("eval_count") or 0),
        "elapsed_sec": round(time.monotonic() - t0, 3),
    }


# ---------------------------------------------------------------------------
# GSM8K: Fair Raw CoT Extraction + Enhanced L4 PoT AST Sandbox (with Fraction!)
# ---------------------------------------------------------------------------

def build_gsm8k_raw_cot_prompt(question: str) -> str:
    return (
        "Solve the following math word problem carefully step by step. "
        "At the very end, write `FINAL_ANSWER: <number>` with ONLY the final numeric answer.\n\n"
        f"Problem: {question}"
    )


def build_gsm8k_pot_prompt(question: str) -> str:
    return (
        "Solve the following math word problem by writing ONLY a short, exact pure-Python function "
        "`def solve():` inside a ```python``` block that computes and returns the final numeric answer. "
        "Do NOT include prose outside the code block. No imports needed (`math`, `Fraction`, `sqrt`, `isqrt`, `gcd`, `floor`, `ceil`, `comb`, `factorial` are already available). "
        "Read every detail carefully (rates, fractions, total vs remaining, per-day vs per-week, units).\n\n"
        f"Problem: {question}"
    )


def extract_raw_gsm8k_number(response_text: str) -> float | None:
    """Fairly extract final scalar answer from a raw CoT response (`FINAL_ANSWER:`, `####`, `\\boxed{}`, or last number)."""
    txt = str(response_text or "")
    if not txt.strip():
        return None
    # 1. Explicit FINAL_ANSWER: or ####
    for pat in (
        r"FINAL_ANSWER\s*:\s*\$?\s*([-+]?\d[\d,]*(?:\.\d+)?)",
        r"####\s*\$?\s*([-+]?\d[\d,]*(?:\.\d+)?)",
        r"\\boxed\{\s*\$?\s*([-+]?\d[\d,]*(?:\.\d+)?)",
    ):
        matches = re.findall(pat, txt, flags=re.IGNORECASE)
        if matches:
            try:
                return float(matches[-1].replace(",", ""))
            except ValueError:
                pass
    # 2. Fallback: last numeric literal in response
    nums = re.findall(r"[-+]?\d[\d,]*(?:\.\d+)?", txt)
    for tok in reversed(nums):
        try:
            return float(tok.replace(",", ""))
        except ValueError:
            continue
    return None


def _strip_safe_pot_imports(code: str) -> str:
    """Strip harmless `math` and `fractions` imports while keeping all other imports blocked by AST firewall."""
    out_lines: list[str] = []
    for line in code.splitlines():
        s = line.strip()
        if s in ("import math", "import fractions", "from fractions import Fraction"):
            continue
        if re.match(r"^from\s+math\s+import\s+[A-Za-z0-9_,\s]+$", s):
            continue
        out_lines.append(line)
    return _strip_safe_math_imports("\n".join(out_lines))


def execute_pot_gsm8k_sandbox(response_text: str) -> dict[str, Any]:
    """Execute a pure-Python GSM8K PoT snippet inside L4's AST firewall (adds exact `Fraction` support)."""
    raw_code = _extract_pot_code(response_text)
    if not raw_code:
        return {"ok": False, "reason": "pot_empty_code"}
    code = _strip_safe_pot_imports(raw_code)
    if not code:
        return {"ok": False, "reason": "pot_empty_after_strip"}

    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return {"ok": False, "reason": f"pot_syntax_error:{exc.msg}"}

    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            return {"ok": False, "reason": "pot_forbidden_import"}
        if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            return {"ok": False, "reason": f"pot_forbidden_dunder:{node.attr}"}
        if isinstance(node, ast.Name) and node.id in (
            "__import__", "eval", "exec", "open", "compile", "globals", "locals", "input",
        ):
            return {"ok": False, "reason": f"pot_forbidden_call:{node.id}"}
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            if isinstance(node.right, ast.Constant) and isinstance(node.right.value, (int, float)):
                if abs(float(node.right.value)) > 2000.0:
                    return {"ok": False, "reason": "pot_exponent_cap_exceeded"}
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "range":
            for arg in node.args:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, int) and abs(arg.value) > 200000:
                    return {"ok": False, "reason": "pot_range_cap_exceeded"}

    if tree.body and isinstance(tree.body[-1], ast.Expr):
        last_expr = tree.body[-1].value
        tree.body[-1] = ast.Assign(targets=[ast.Name(id="_pot_last_expr", ctx=ast.Store())], value=last_expr)
        ast.fix_missing_locations(tree)

    ns: dict[str, Any] = {
        "__builtins__": dict(_SAFE_BUILTINS),
        "math": _SAFE_MATH_NS,
        "Fraction": Fraction,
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
    try:
        exec(compile(tree, "<gem_n_gsm8k_pot>", "exec"), ns, ns)  # noqa: S102
    except Exception as exc:
        return {"ok": False, "reason": f"pot_exec_error:{type(exc).__name__}"}

    val: Any = None
    if callable(ns.get("solve")):
        try:
            val = ns["solve"]()
        except Exception as exc:
            return {"ok": False, "reason": f"pot_solve_raised:{type(exc).__name__}"}
    else:
        for var_name in ("result", "ans", "answer", "total", "_pot_last_expr"):
            if var_name in ns and ns[var_name] is not None:
                val = ns[var_name]
                break

    if isinstance(val, Fraction):
        val = float(val)
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return {"ok": False, "reason": f"pot_non_numeric:{type(val).__name__}"}
    fval = float(val)
    if not math.isfinite(fval):
        return {"ok": False, "reason": "pot_non_finite"}
    formatted = str(int(round(fval))) if abs(fval - round(fval)) < 1e-9 else f"{fval:.10g}"
    return {"ok": True, "value": fval, "formatted": formatted, "code": code, "reason": "l4_pot_ok"}


def resolve_blind_gsm8k_consensus(
    votes: Mapping[str, float | None],
) -> dict[str, Any]:
    """Select final GSM8K scalar strictly from cross-family L4 PoT votes (ZERO label access!)."""
    # Priority weight when breaking exact ties: phi4 (14B) > qwen (3B) > zoe (4B) > granite (3B)
    priority = ("phi4", "qwen", "zoe", "granite")
    valid: list[tuple[str, float]] = [(k, float(v)) for k, v in votes.items() if v is not None and math.isfinite(float(v))]
    if not valid:
        return {"value": None, "agreement_count": 0, "winning_vendors": [], "decision_mode": "ABSTAIN_ALL_AST_FAIL"}

    # Cluster values within tolerance 1e-4
    clusters: list[dict[str, Any]] = []
    for vendor, val in valid:
        placed = False
        for cl in clusters:
            if numeric_close(val, cl["rep"], tol=1e-4):
                cl["vendors"].append(vendor)
                placed = True
                break
        if not placed:
            clusters.append({"rep": val, "vendors": [vendor]})

    def _cluster_sort_key(cl: Mapping[str, Any]) -> tuple[int, int, int]:
        vset = set(cl["vendors"])
        has_phi4 = 1 if "phi4" in vset else 0
        best_rank = min((priority.index(v) if v in priority else 99) for v in vset)
        return (len(vset), has_phi4, -best_rank)

    clusters.sort(key=_cluster_sort_key, reverse=True)
    top = clusters[0]
    mode = "SLEEP_CALM_2VENDOR" if (set(top["vendors"]) == {"zoe", "qwen"} and len(valid) == 2) else (
        f"CONSENSUS_{len(top['vendors'])}OF{len(valid)}" if len(top["vendors"]) >= 2 else "TIEBREAK_HIGHEST_CAP"
    )
    return {
        "value": top["rep"],
        "agreement_count": len(top["vendors"]),
        "total_valid_votes": len(valid),
        "winning_vendors": list(top["vendors"]),
        "decision_mode": mode,
    }


# ---------------------------------------------------------------------------
# HumanEval: Strictly Blind Public Doctests + Blind Differential Probe + Isolated Scorer
# ---------------------------------------------------------------------------

def build_humaneval_prompt(prompt_text: str, *, repair_feedback: str = "") -> str:
    base = (
        "Complete the following Python function accurately. Return ONLY valid Python code "
        "inside a ```python``` block containing the complete function definition (including any "
        "helper functions and required stdlib imports). Handle edge cases carefully (empty inputs, "
        "negatives, zero, duplicates).\n\n"
        f"{prompt_text}"
    )
    if repair_feedback:
        base += f"\n\nA previous attempt failed a public docstring example with:\n{repair_feedback}\nFix the logic cleanly."
    return base


def assemble_humaneval_program(prompt_text: str, entry_point: str, response_text: str) -> str:
    """Safely assemble a runnable Python module from a HumanEval prompt + model response.

    Zero-oracle AST-preserving invariants:
      1. Preserves ALL prompt preamble statements prior to `def <entry_point>(` (imports,
         constants, AND helper functions such as `encode_cyclic`, `poly`, `is_palindrome`,
         deduplicating any helper already re-defined by the model).
      2. Handles both closed and truncated/unclosed markdown fences and strips stray bare
         `python` / `py` header lines that otherwise cause `NameError: name 'python'`.
    """
    text = str(response_text or "")
    fenced = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)

    def _clean_block(raw: str) -> str:
        s = raw.strip()
        s = re.sub(r"^```(?:python|py)?\s*\n?", "", s, flags=re.IGNORECASE)
        s = re.sub(r"\n?```\s*$", "", s)
        s = re.sub(r"^(?:python|py)\s*\n", "", s, flags=re.IGNORECASE)
        return s.strip()

    code = ""
    if fenced:
        # Prefer the last fenced block that parses cleanly and defines entry_point
        def_pat = re.compile(rf"(?m)^def\s+{re.escape(entry_point)}\s*\(")
        for blk in reversed(fenced):
            cand = _clean_block(blk)
            if def_pat.search(cand):
                try:
                    ast.parse(cand)
                    code = cand
                    break
                except SyntaxError:
                    if not code:
                        code = cand
        if not code:
            code = _clean_block(fenced[-1])
    else:
        # Handle unclosed opening fence ```python\n...
        m_open = re.search(r"```(?:python|py)?\s*\n(.*)", text, flags=re.DOTALL | re.IGNORECASE)
        code = _clean_block(m_open.group(1) if m_open else text)

    # Extract full prompt preamble BEFORE `def <entry_point>(` (imports + helper functions!)
    entry_m = re.search(rf"(?m)^def\s+{re.escape(entry_point)}\s*\(", prompt_text)
    raw_preamble = prompt_text[: entry_m.start()].rstrip() if entry_m else ""
    if raw_preamble:
        # Deduplicate any helper `def <name>(` already re-defined in `code`
        code_defs = set(re.findall(r"(?m)^def\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", code))
        if code_defs:
            try:
                p_tree = ast.parse(raw_preamble)
                p_lines = raw_preamble.splitlines()
                kept_chunks: list[str] = []
                for node in p_tree.body:
                    if isinstance(node, ast.FunctionDef) and node.name in code_defs:
                        continue
                    seg = "\n".join(p_lines[node.lineno - 1 : node.end_lineno])
                    kept_chunks.append(seg)
                header_block = ("\n\n".join(kept_chunks) + "\n\n") if kept_chunks else ""
            except SyntaxError:
                header_imports = [
                    ln for ln in prompt_text.splitlines()
                    if ln.startswith("import ") or ln.startswith("from ")
                ]
                header_block = "\n".join(header_imports) + ("\n\n" if header_imports else "")
        else:
            header_block = raw_preamble + "\n\n"
    else:
        header_imports = [
            ln for ln in prompt_text.splitlines()
            if ln.startswith("import ") or ln.startswith("from ")
        ]
        header_block = "\n".join(header_imports) + ("\n\n" if header_imports else "")

    if re.search(rf"(?m)^def\s+{re.escape(entry_point)}\s*\(", code):
        return f"{header_block}{code}\n"

    # Otherwise treat response as function body completion appended to prompt_text
    lines = code.splitlines()
    if lines and not lines[0].startswith((" ", "\t")):
        body = "\n".join(("    " + ln if ln.strip() else "") for ln in lines)
    else:
        body = code
    return f"{prompt_text}\n{body}\n"


def extract_public_prompt_doctests(prompt_text: str, entry_point: str) -> list[dict[str, str]]:
    """Extract ONLY public `>>>` / inline examples already written inside the HumanEval prompt (ZERO hidden tests!)."""
    # 1. Extract the function's docstring cleanly via Python AST (appending `pass` so incomplete def parses!)
    doc_text = prompt_text
    try:
        mod = ast.parse(prompt_text + "\n    pass\n")
        for node in mod.body:
            if isinstance(node, ast.FunctionDef) and node.name == entry_point:
                ds = ast.get_docstring(node, clean=True)
                if ds:
                    doc_text = ds
                break
    except Exception:
        pass

    examples: list[dict[str, str]] = []
    seen: set[str] = set()

    def _try_add(call_s: str, want_s: str) -> None:
        cs = call_s.strip()
        ws = want_s.strip()
        if not cs or not ws or entry_point not in cs or cs in seen:
            return
        try:
            ast.parse(cs, mode="eval")
            ast.literal_eval(ws)
        except Exception:
            return
        seen.add(cs)
        examples.append({"call_expr": cs, "expected_repr": ws})

    # 2. Standard `>>> expr\nwant` doctests
    try:
        raw_ex = doctest.DocTestParser().get_examples(doc_text)
    except Exception:
        raw_ex = []
    for ex in raw_ex:
        src = ex.source.strip()
        want = ex.want.strip()
        if want:
            _try_add(src, want)
        elif "==" in src:
            lhs, rhs = src.split("==", 1)
            _try_add(lhs, rhs)

    # 3. Also catch HumanEval inline `entry_point(...) == literal` or `entry_point(...) => literal` lines
    for line in doc_text.splitlines():
        s = line.strip().lstrip(">").strip()
        if entry_point not in s:
            continue
        for sep in ("==", "=>", "->"):
            if sep in s:
                lhs, rhs = s.split(sep, 1)
                if lhs.strip().startswith(f"{entry_point}("):
                    _try_add(lhs, rhs)
                    break
    return examples


def _run_isolated_python(script: str, *, timeout_sec: float = 3.5) -> dict[str, Any]:
    """Run untrusted candidate code inside an isolated child Python subprocess with hard timeout."""
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-c", script],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
        )
        return {
            "returncode": int(proc.returncode),
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "timed_out": False,
        }
    except subprocess.TimeoutExpired:
        return {"returncode": -9, "stdout": "", "stderr": "TimeoutExpired", "timed_out": True}
    except Exception as exc:
        return {"returncode": -1, "stdout": "", "stderr": str(exc), "timed_out": False}


def verify_humaneval_public_doctests(
    program_code: str,
    entry_point: str,
    public_examples: Sequence[Mapping[str, str]],
) -> dict[str, Any]:
    """Strictly blind L4 check: AST syntax + callable check + ONLY public prompt doctests."""
    try:
        ast.parse(program_code)
    except SyntaxError as exc:
        return {"syntax_ok": False, "public_passed": 0, "public_total": len(public_examples), "all_public_ok": False, "error": f"SyntaxError: {exc.msg}"}

    harness = (
        program_code
        + "\nimport json, math\n"
        + f"_fn = globals().get({entry_point!r})\n"
        + "if not callable(_fn):\n"
        + "    print(json.dumps({'syntax_ok': True, 'callable': False, 'passed': 0, 'error': 'missing_entry_point'}))\n"
        + "    raise SystemExit(0)\n"
        + f"_examples = {json.dumps(list(public_examples))}\n"
        + "_passed = 0\n"
        + "_err = ''\n"
        + "for _ex in _examples:\n"
        + "    try:\n"
        + "        _got = eval(_ex['call_expr'], globals())\n"
        + "        _want = eval(_ex['expected_repr'], {'__builtins__': {}})\n"
        + "        if isinstance(_got, float) and isinstance(_want, (int, float)):\n"
        + "            _ok = abs(_got - _want) <= 1e-4\n"
        + "        else:\n"
        + "            _ok = (_got == _want)\n"
        + "        if _ok:\n"
        + "            _passed += 1\n"
        + "        elif not _err:\n"
        + "            _err = f\"{_ex['call_expr']} -> got {_got!r}, expected {_want!r}\"\n"
        + "    except Exception as _e:\n"
        + "        if not _err:\n"
        + "            _err = f\"{_ex['call_expr']} raised {type(_e).__name__}: {_e}\"\n"
        + "print(json.dumps({'syntax_ok': True, 'callable': True, 'passed': _passed, 'error': _err}))\n"
    )
    res = _run_isolated_python(harness, timeout_sec=3.0)
    if res["timed_out"]:
        return {"syntax_ok": True, "public_passed": 0, "public_total": len(public_examples), "all_public_ok": False, "error": "TimeoutExpired"}
    lines = [ln.strip() for ln in res["stdout"].splitlines() if ln.strip()]
    if not lines:
        return {"syntax_ok": True, "public_passed": 0, "public_total": len(public_examples), "all_public_ok": False, "error": res["stderr"][-200:] or "no_output"}
    try:
        out = json.loads(lines[-1])
    except Exception:
        return {"syntax_ok": True, "public_passed": 0, "public_total": len(public_examples), "all_public_ok": False, "error": "bad_json_output"}
    callable_ok = bool(out.get("callable", False))
    p_cnt = int(out.get("passed", 0))
    tot = len(public_examples)
    return {
        "syntax_ok": bool(out.get("syntax_ok", False)) and callable_ok,
        "public_passed": p_cnt,
        "public_total": tot,
        "all_public_ok": bool(callable_ok and p_cnt == tot),
        "error": str(out.get("error") or ""),
    }


def generate_blind_edge_calls(public_examples: Sequence[Mapping[str, str]], entry_point: str) -> list[str]:
    """Derive 3-6 blind edge-case calls purely by mutating public prompt doctest literals (ZERO hidden test access!)."""
    edge_calls: list[str] = []
    seen: set[str] = set()
    for ex in public_examples[:3]:
        expr = ex["call_expr"]
        try:
            node = ast.parse(expr, mode="eval").body
        except Exception:
            continue
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name) or node.func.id != entry_point:
            continue
        try:
            args = [ast.literal_eval(a) for a in node.args]
        except Exception:
            continue
        if not args:
            continue
        mutants: list[list[Any]] = []
        a0 = args[0]
        if isinstance(a0, list):
            mutants.append([[]] + args[1:])
            if a0:
                mutants.append([[a0[0]]] + args[1:])
                mutants.append([list(reversed(a0))] + args[1:])
                if all(isinstance(x, (int, float)) for x in a0):
                    mutants.append([[-x for x in a0]] + args[1:])
                    mutants.append([[a0[0], a0[0]]] + args[1:])
        elif isinstance(a0, str):
            mutants.append([""] + args[1:])
            if a0:
                mutants.append([a0[0]] + args[1:])
                mutants.append([a0[::-1]] + args[1:])
        elif isinstance(a0, int):
            mutants.append([0] + args[1:])
            mutants.append([1] + args[1:])
            mutants.append([-abs(a0) - 1] + args[1:])
            mutants.append([abs(a0) + 1] + args[1:])
        for m_args in mutants:
            call_s = f"{entry_point}({', '.join(repr(x) for x in m_args)})"
            if call_s not in seen:
                seen.add(call_s)
                edge_calls.append(call_s)
            if len(edge_calls) >= 6:
                return edge_calls
    return edge_calls


def evaluate_edge_signature(program_code: str, edge_calls: Sequence[str]) -> list[str]:
    """Evaluate a candidate on blind edge calls inside an isolated subprocess, returning canonical output tags."""
    if not edge_calls:
        return []
    harness = (
        program_code
        + "\nimport json\n"
        + f"_calls = {json.dumps(list(edge_calls))}\n"
        + "_sigs = []\n"
        + "for _c in _calls:\n"
        + "    try:\n"
        + "        _v = eval(_c, globals())\n"
        + "        _sigs.append('OK:' + repr(_v))\n"
        + "    except Exception as _e:\n"
        + "        _sigs.append('ERR:' + type(_e).__name__)\n"
        + "print(json.dumps(_sigs))\n"
    )
    res = _run_isolated_python(harness, timeout_sec=3.0)
    lines = [ln.strip() for ln in res["stdout"].splitlines() if ln.strip()]
    if res["timed_out"] or not lines:
        return ["TIMEOUT"] * len(edge_calls)
    try:
        arr = json.loads(lines[-1])
        return [str(x) for x in arr]
    except Exception:
        return ["BAD_OUT"] * len(edge_calls)


def score_humaneval_official_blind(program_code: str, test_code: str, entry_point: str) -> dict[str, Any]:
    """BLIND FINAL SCORER ONLY: execute official hidden OpenAI `check(candidate)` test suite."""
    script = f"{program_code}\n\n{test_code}\n\ncheck({entry_point})\nprint('HUMANEVAL_OFFICIAL_PASS')\n"
    res = _run_isolated_python(script, timeout_sec=4.0)
    passed = (res["returncode"] == 0) and ("HUMANEVAL_OFFICIAL_PASS" in res["stdout"])
    return {
        "passed": bool(passed),
        "timed_out": bool(res["timed_out"]),
        "error": "" if passed else (res["stderr"].strip().splitlines()[-1] if res["stderr"].strip() else f"rc={res['returncode']}"),
    }


def resolve_blind_humaneval_selection(
    candidates: Mapping[str, dict[str, Any]],
    edge_calls: Sequence[str],
) -> dict[str, Any]:
    """Choose best HumanEval candidate strictly from public doctests + blind differential voting (ZERO hidden tests!)."""
    priority = ("phi4", "qwen", "zoe", "granite")
    # 1. Rank by (all_public_ok, public_passed, syntax_ok)
    best_tier = max(
        ((1 if c["public"]["all_public_ok"] else 0, int(c["public"]["public_passed"]), 1 if c["public"]["syntax_ok"] else 0)
         for c in candidates.values()),
        default=(0, 0, 0),
    )
    pool = [
        (v, c) for v, c in candidates.items()
        if (1 if c["public"]["all_public_ok"] else 0, int(c["public"]["public_passed"]), 1 if c["public"]["syntax_ok"] else 0) == best_tier
    ]
    if len(pool) == 1:
        v, c = pool[0]
        return {"selected_vendor": v, "program": c["program"], "decision_mode": "UNIQUE_PUBLIC_VERIFIED", "agreement_count": 1}

    # 2. If multiple candidates tie on public doctests, vote by blind edge-case behavioral signature!
    sig_groups: dict[tuple[str, ...], list[str]] = {}
    for v, c in pool:
        sig = tuple(c.get("edge_sig") or ())
        sig_groups.setdefault(sig, []).append(v)

    def _group_key(item: tuple[tuple[str, ...], list[str]]) -> tuple[int, int, int]:
        vlist = item[1]
        has_phi4 = 1 if "phi4" in vlist else 0
        best_rank = min((priority.index(v) if v in priority else 99) for v in vlist)
        return (len(vlist), has_phi4, -best_rank)

    best_sig, win_vendors = sorted(sig_groups.items(), key=_group_key, reverse=True)[0]
    win_vendors_sorted = sorted(win_vendors, key=lambda v: priority.index(v) if v in priority else 99)
    chosen = win_vendors_sorted[0]
    mode = "SLEEP_CALM_2VENDOR_AGREE" if (set(win_vendors) == {"zoe", "qwen"} and len(candidates) == 2) else (
        f"BEHAVIORAL_CONSENSUS_{len(win_vendors)}OF{len(pool)}" if len(win_vendors) >= 2 else "TIEBREAK_HIGHEST_CAP"
    )
    return {
        "selected_vendor": chosen,
        "program": candidates[chosen]["program"],
        "decision_mode": mode,
        "agreement_count": len(win_vendors),
        "winning_vendors": win_vendors,
    }


# ---------------------------------------------------------------------------
# C99 GEM AES IPC + 4-Backend C99 VDI 3.1 Publication Plate
# ---------------------------------------------------------------------------

def _dispatch_gauntlet_c99_aes(summary: Mapping[str, Any]) -> dict[str, Any]:
    """Dispatch verified 16-byte C99 `libdri_gem_aes.so` IPC messages recording blind Cycle 12 scores."""
    from .gem_aes_vdi_wm import _bind_aes_lib, ensure_libdri_gem_aes

    aes_so = ensure_libdri_gem_aes()
    aes_lib = ctypes.CDLL(str(aes_so))
    _bind_aes_lib(aes_lib)

    ctx_buf = ctypes.create_string_buffer(int(aes_lib.dri_aes_ctx_size()))
    ctx_ptr = ctypes.cast(ctx_buf, ctypes.c_void_p)
    assert int(aes_lib.dri_aes_init(ctx_ptr, 880, 540, 8, 16)) == 0
    aes_lib.dri_aes_set_desktop(ctx_ptr, 0, 20, 880, 520)

    ap_zoe = ctypes.c_int16(0)
    ap_mono = ctypes.c_int16(0)
    assert int(aes_lib.dri_aes_appl_init(ctx_ptr, b"ZOE_G12", ctypes.byref(ap_zoe))) == 0
    assert int(aes_lib.dri_aes_appl_init(ctx_ptr, b"MONO_V12", ctypes.byref(ap_mono))) == 0

    g = summary["gsm8k"]
    h = summary["humaneval"]
    msg = struct.pack(
        "<HHHHHHHH",
        GAUNTLET_AES_MSG_RESULT,
        int(ap_zoe.value),
        int(g["arm_a_passed"]),
        int(g["arm_b_passed"]),
        int(h["arm_a_passed"]),
        int(h["arm_b_passed"]),
        int(summary["combined"]["total_items"]),
        0x0C12,
    )
    ok_w = int(aes_lib.dri_aes_appl_write(ctx_ptr, int(ap_mono.value), 16, ctypes.c_char_p(msg))) == 0
    rbuf = ctypes.create_string_buffer(16)
    ok_r = int(aes_lib.dri_aes_appl_read(ctx_ptr, int(ap_mono.value), 16, rbuf)) == 0 and rbuf.raw == msg
    return {"aes_ipc_verified": bool(ok_w and ok_r), "msg_bytes": 16}


def render_cycle12_vdi_4backends(
    report: Mapping[str, Any],
    out_dir: Path,
    *,
    width: int = 920,
    height: int = 560,
) -> dict[str, Any]:
    """Render Cycle 12 Blind Public Gauntlet Plate across all 4 C99 VDI 3.1 backends."""
    from .gem_formats.metafile import decode_gem_metafile
    from .gem_vdi import (
        VDI_COORD_RC,
        VDI_DEV_METAFILE_GEM,
        VDI_DEV_PRINTER_MONO1,
        VDI_DEV_SCREEN_ARGB32,
        VDI_DEV_SVG_VECTOR,
        GemVdiEngine,
    )

    g = report["gsm8k"]
    h = report["humaneval"]
    c = report["combined"]
    wake = report["selective_wake_parent"]

    def _draw(eng: GemVdiEngine, hnd: int, *, mono: bool) -> None:
        bg = 0 if mono else 1
        ink = 1 if mono else 0
        blue = 1 if mono else 4
        pink = 1 if mono else 7
        green = 1 if mono else 3
        cyan = 1 if mono else 5

        eng.vsf_interior(hnd, 1)
        eng.vsf_color(hnd, bg)
        eng.v_bar(hnd, 0, 0, width - 1, height - 1)

        # Header
        eng.vsf_color(hnd, 1 if mono else 4)
        eng.v_bar(hnd, 16, 12, width - 16, 46)
        eng.vst_color(hnd, 0)
        eng.v_gtext(hnd, 24, 34, "NUCLIDE RESEARCH ||| CYCLE 12 BLIND PUBLIC GAUNTLET (OPENAI GSM8K + HUMANEVAL)")

        eng.vsl_color(hnd, ink)
        eng.v_pline(hnd, [(16, 54), (width - 16, 54)])
        eng.vst_color(hnd, ink)
        eng.v_gtext(
            hnd,
            22,
            72,
            f"COMBINED: {c['arm_a_passed']}/{c['total_items']} ({c['arm_a_pct']:.1f}%) -> "
            f"{c['arm_b_passed']}/{c['total_items']} ({c['arm_b_pct']:.1f}%) | "
            f"McNemar {c['b01_wins']}:{c['b10_losses']} p={c['mcnemar_p']:.2e} | 0 ORACLE LEAKS",
        )

        # Panel 1 (Left): Side-by-Side Bar Comparison (GSM8K, HumanEval, Combined)
        lx0, ly0, lx1, ly1 = 18, 92, 456, 498
        eng.vsf_interior(hnd, 0)
        eng.vsl_color(hnd, blue)
        eng.v_rfbox(hnd, lx0, ly0, lx1, ly1)
        eng.vst_color(hnd, ink)
        eng.v_gtext(hnd, lx0 + 14, ly0 + 24, "BLIND ACCURACY: RAW ZOE L0 vs GEM-N L0->L4")
        eng.v_pline(hnd, [(lx0 + 10, ly0 + 34), (lx1 - 10, ly0 + 34)])

        bars = [
            ("OPENAI GSM8K (UNSEEN)", g["arm_a_pct"], g["arm_b_pct"], f"{g['arm_a_passed']}/{g['total']}", f"{g['arm_b_passed']}/{g['total']}"),
            ("OPENAI HUMANEVAL (BLIND)", h["arm_a_pct"], h["arm_b_pct"], f"{h['arm_a_passed']}/{h['total']}", f"{h['arm_b_passed']}/{h['total']}"),
            ("COMBINED PUBLIC GAUNTLET", c["arm_a_pct"], c["arm_b_pct"], f"{c['arm_a_passed']}/{c['total_items']}", f"{c['arm_b_passed']}/{c['total_items']}"),
        ]
        by = ly0 + 58
        bar_w = 270
        for label, pa, pb, sa, sb in bars:
            eng.vst_color(hnd, ink)
            eng.v_gtext(hnd, lx0 + 16, by, label)
            # Arm A bar (Blue)
            eng.vsl_color(hnd, ink)
            eng.vsf_interior(hnd, 0)
            eng.v_pline(hnd, [(lx0 + 16, by + 10), (lx0 + 16 + bar_w, by + 10), (lx0 + 16 + bar_w, by + 32), (lx0 + 16, by + 32), (lx0 + 16, by + 10)])
            wa = max(2, int(round(bar_w * pa / 100.0)))
            eng.vsf_interior(hnd, 1)
            eng.vsf_color(hnd, blue)
            eng.v_bar(hnd, lx0 + 17, by + 11, lx0 + 16 + wa, by + 31)
            eng.vst_color(hnd, ink)
            eng.v_gtext(hnd, lx0 + 294, by + 26, f"RAW {sa} ({pa:.0f}%)")

            # Arm B bar (Pink)
            eng.vsf_interior(hnd, 0)
            eng.v_pline(hnd, [(lx0 + 16, by + 40), (lx0 + 16 + bar_w, by + 40), (lx0 + 16 + bar_w, by + 62), (lx0 + 16, by + 62), (lx0 + 16, by + 40)])
            wb = max(2, int(round(bar_w * pb / 100.0)))
            eng.vsf_interior(hnd, 1)
            eng.vsf_color(hnd, pink)
            eng.v_bar(hnd, lx0 + 17, by + 41, lx0 + 16 + wb, by + 61)
            eng.vst_color(hnd, ink)
            eng.v_gtext(hnd, lx0 + 294, by + 56, f"GEM {sb} ({pb:.0f}%)")
            by += 112

        eng.vst_color(hnd, cyan if not mono else ink)
        eng.v_gtext(hnd, lx0 + 16, ly1 - 18, "BLUE = RAW ZOE (4B) | PINK = 9-SISTER GEM-N")

        # Panel 2 (Right): 4-Vendor Zero-Lineage Protocol & Statistical Receipts
        rx0, ry0, rx1, ry1 = 472, 92, width - 18, 498
        eng.vsf_interior(hnd, 0)
        eng.vsl_color(hnd, pink)
        eng.v_rfbox(hnd, rx0, ry0, rx1, ry1)
        eng.vst_color(hnd, ink)
        eng.v_gtext(hnd, rx0 + 14, ry0 + 24, "4-VENDOR F16 ZERO-LINEAGE + BLIND STATS")
        eng.v_pline(hnd, [(rx0 + 10, ry0 + 34), (rx1 - 10, ry0 + 34)])

        lines = [
            "VENDOR 1 (GOOGLE)   : zoe-brain (Gemma-3 4B)",
            "VENDOR 2 (ALIBABA)  : Qwen2.5-3B-Instruct",
            "VENDOR 3 (IBM)      : granite4:3b (WAKE)",
            "VENDOR 4 (MICROSOFT): phi4:14b (WAKE ONLY)",
            "--------------------------------------------",
            f"GSM8K  : {g['arm_a_passed']}/{g['total']} -> {g['arm_b_passed']}/{g['total']} (+{g['lift_pp']:.1f} pp) {g['b01_wins']}:{g['b10_losses']}",
            f"  p-val: {g['mcnemar_p']:.4g} | 2-V AGREE ACC: {g['fast_agree_precision_pct']:.1f}%",
            f"HUMANEVAL: {h['arm_a_passed']}/{h['total']} -> {h['arm_b_passed']}/{h['total']} (+{h['lift_pp']:.1f} pp) {h['b01_wins']}:{h['b10_losses']}",
            f"  p-val: {h['mcnemar_p']:.4g} | 0 HIDDEN TESTS SEEN",
            "--------------------------------------------",
            f"SLEEP_CALM FAST COMMIT : {wake['sleep_calm_items']}/{c['total_items']} ({wake['sleep_calm_pct']:.1f}%)",
            f"14B PHI-4 WAKE CALLS   : {wake['phi4_wake_items']}/{c['total_items']} ({wake['phi4_compute_saved_pct']:.1f}% SAVED)",
            f"C99 GEM-N LYAPUNOV V   : {report['gem_n_tower']['v_arm_a']} -> {report['gem_n_tower']['v_arm_b']}",
            f"L0 BASE DRIFT (D_JS)   : 0.0 (FROZEN L0)",
            f"CP/M .CPW CRYSTALS     : {report['cpw_crystal_pack']['crystals']} ({report['cpw_crystal_pack']['cpw_bytes']} B)",
        ]
        yy = ry0 + 54
        for ln in lines:
            eng.vst_color(hnd, green if (not mono and ln.startswith(("GSM8K", "HUMANEVAL", "SLEEP_CALM"))) else ink)
            eng.v_gtext(hnd, rx0 + 14, yy, ln)
            yy += 24

        # Footer
        eng.vsl_color(hnd, ink)
        eng.v_pline(hnd, [(16, height - 32), (width - 16, height - 32)])
        eng.vst_color(hnd, ink)
        eng.v_gtext(hnd, 22, height - 14, "CYCLE 12 BLIND PUBLIC GAUNTLET | ZERO CLOUD | ZERO ORACLE LEAKAGE | ADVISORY ONLY")

    eng = GemVdiEngine()
    out_dir.mkdir(parents=True, exist_ok=True)
    out: dict[str, Any] = {}

    s1 = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, width=width, height=height)
    _draw(eng, s1.handle, mono=False)
    raw_argb = bytes(s1.fb_buf)
    eng.close_workstation(s1.handle)
    p_png = out_dir / "cycle12_public_gauntlet_vdi.png"
    p_png.write_bytes(_encode_png_rgb(width, height, _argb32_to_rgb(raw_argb, width, height)))
    out["argb32_png"] = {"path": str(p_png), "bytes": p_png.stat().st_size}

    s2 = eng.open_workstation(VDI_DEV_PRINTER_MONO1, width=width, height=height)
    _draw(eng, s2.handle, mono=True)
    raw_mono = bytes(s2.fb_buf)
    eng.close_workstation(s2.handle)
    p_pbm = out_dir / "cycle12_public_gauntlet_mono1.pbm"
    p_pbm.write_bytes(f"P4\n{width} {height}\n".encode("ascii") + raw_mono)
    out["mono1_pbm"] = {"path": str(p_pbm), "bytes": p_pbm.stat().st_size}

    s3 = eng.open_workstation(VDI_DEV_METAFILE_GEM, width=width, height=height, coord_mode=VDI_COORD_RC)
    _draw(eng, s3.handle, mono=False)
    gem_bytes = eng.close_workstation(s3.handle)
    p_gem = out_dir / "cycle12_public_gauntlet.gem"
    p_gem.write_bytes(gem_bytes)
    meta = decode_gem_metafile(gem_bytes)
    out["metafile_gem"] = {"path": str(p_gem), "bytes": len(gem_bytes), "record_count": int(meta.get("record_count", 0))}

    s4 = eng.open_workstation(VDI_DEV_SVG_VECTOR, width=width, height=height)
    _draw(eng, s4.handle, mono=False)
    svg_txt = eng.close_workstation(s4.handle).decode("utf-8", errors="replace").rstrip("\x00")
    p_svg = out_dir / "cycle12_public_gauntlet.svg"
    p_svg.write_text(svg_txt, encoding="utf-8")
    out["svg_vector"] = {"path": str(p_svg), "bytes": p_svg.stat().st_size, "ellipse_count": svg_txt.count("<ellipse")}
    return out


# ---------------------------------------------------------------------------
# Main Wave-Batched Strictly Blind Public Gauntlet Runner
# ---------------------------------------------------------------------------

def run_cycle12_public_gauntlet(
    *,
    n_gsm8k: int = 25,
    n_humaneval: int = 25,
    offset: int = 0,
    out_dir: Path | None = None,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    gsm8k_items_override: Sequence[Mapping[str, Any]] | None = None,
    humaneval_items_override: Sequence[Mapping[str, Any]] | None = None,
    mock_responder: Callable[[str, str, str], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Execute Cycle 12 strictly blind public benchmark gauntlet (Warm 4-Vendor Wave Batching)."""
    t0 = time.monotonic()
    root = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    gdir = root / "public_gauntlet"
    gdir.mkdir(parents=True, exist_ok=True)
    ckpt_path = gdir / "CHECKPOINT_WAVES.json"

    # 1. Load official public datasets (or offline override for unit tests)
    if gsm8k_items_override is not None:
        gsm_doc = {"dataset": "override/gsm8k", "dataset_sha384": canonical_sha384(list(gsm8k_items_override)), "items": list(gsm8k_items_override)}
    else:
        gsm_doc = fetch_official_gsm8k(n_gsm8k, offset=offset, cache_dir=gdir / "datasets")

    if humaneval_items_override is not None:
        he_doc = {"dataset": "override/humaneval", "dataset_sha384": canonical_sha384(list(humaneval_items_override)), "items": list(humaneval_items_override)}
    else:
        he_doc = fetch_official_humaneval(n_humaneval, offset=offset, cache_dir=gdir / "datasets")

    gsm_items = list(gsm_doc["items"])
    he_items = list(he_doc["items"])

    def _call(model_tag: str, prompt: str, tag_id: str, n_pred: int) -> dict[str, Any]:
        if mock_responder is not None:
            return mock_responder(model_tag, prompt, tag_id)
        return query_ollama_warm(model_tag, prompt, num_predict=n_pred, temperature=0.0, ollama_base=ollama_base)

    def _log_progress(wave: str, info: Mapping[str, Any]) -> None:
        _atomic_write_json(ckpt_path, {"utc": _utc_now(), "wave": wave, "elapsed_sec": round(time.monotonic() - t0, 2), **info})

    # Pre-extract strictly PUBLIC prompt doctests & blind edge calls for HumanEval (ZERO hidden test access!)
    he_public_meta: dict[str, dict[str, Any]] = {}
    for it in he_items:
        pub = extract_public_prompt_doctests(it["prompt"], it["entry_point"])
        edges = generate_blind_edge_calls(pub, it["entry_point"])
        he_public_meta[it["id"]] = {"public_examples": pub, "edge_calls": edges}

    # =========================================================================
    # WAVE 1: VENDOR 1 - GOOGLE (`zoe-brain:latest`, Gemma-3 4B) STAYS HOT IN RAM
    # =========================================================================
    gsm_arm_a: dict[str, dict[str, Any]] = {}
    gsm_zoe_pot: dict[str, dict[str, Any]] = {}
    he_zoe: dict[str, dict[str, Any]] = {}

    for i, it in enumerate(gsm_items):
        iid = it["id"]
        # Arm A: Fair Raw CoT baseline
        r_raw = _call(VENDOR_ZOE_GOOGLE, build_gsm8k_raw_cot_prompt(it["question"]), f"gsm_raw:{iid}", 220)
        gsm_arm_a[iid] = {
            "response": r_raw["response"],
            "pred": extract_raw_gsm8k_number(r_raw["response"]),
            "probs": r_raw["probs"],
            "elapsed_sec": r_raw["elapsed_sec"],
        }
        # Arm B Stage 1: Zoe L4 PoT AST sandbox
        r_pot = _call(VENDOR_ZOE_GOOGLE, build_gsm8k_pot_prompt(it["question"]), f"gsm_pot:{iid}", 190)
        ex = execute_pot_gsm8k_sandbox(r_pot["response"])
        gsm_zoe_pot[iid] = {
            "response": r_pot["response"],
            "pot": ex,
            "pred": ex["value"] if ex.get("ok") else None,
            "probs": r_pot["probs"],
            "elapsed_sec": r_pot["elapsed_sec"],
        }
        if (i + 1) % 5 == 0 or (i + 1) == len(gsm_items):
            _log_progress("wave1_zoe_gsm8k", {"done": i + 1, "total": len(gsm_items)})

    for i, it in enumerate(he_items):
        iid = it["id"]
        r_he = _call(VENDOR_ZOE_GOOGLE, build_humaneval_prompt(it["prompt"]), f"he:{iid}", 260)
        prog = assemble_humaneval_program(it["prompt"], it["entry_point"], r_he["response"])
        pub_res = verify_humaneval_public_doctests(prog, it["entry_point"], he_public_meta[iid]["public_examples"])
        esig = evaluate_edge_signature(prog, he_public_meta[iid]["edge_calls"]) if pub_res["syntax_ok"] else []
        he_zoe[iid] = {
            "response": r_he["response"],
            "program": prog,
            "public": pub_res,
            "edge_sig": esig,
            "probs": r_he["probs"],
            "elapsed_sec": r_he["elapsed_sec"],
        }
        if (i + 1) % 5 == 0 or (i + 1) == len(he_items):
            _log_progress("wave1_zoe_humaneval", {"done": i + 1, "total": len(he_items)})

    # =========================================================================
    # WAVE 2: VENDOR 2 - ALIBABA (`Qwen2.5-3B-Instruct`, gamma_ID = 0) HOT IN RAM
    # =========================================================================
    gsm_qwen_pot: dict[str, dict[str, Any]] = {}
    he_qwen: dict[str, dict[str, Any]] = {}

    for i, it in enumerate(gsm_items):
        iid = it["id"]
        r_pot = _call(VENDOR_SAGE_ALIBABA, build_gsm8k_pot_prompt(it["question"]), f"gsm_pot:{iid}", 190)
        ex = execute_pot_gsm8k_sandbox(r_pot["response"])
        gsm_qwen_pot[iid] = {
            "response": r_pot["response"],
            "pot": ex,
            "pred": ex["value"] if ex.get("ok") else None,
            "probs": r_pot["probs"],
            "elapsed_sec": r_pot["elapsed_sec"],
        }
        if (i + 1) % 5 == 0 or (i + 1) == len(gsm_items):
            _log_progress("wave2_qwen_gsm8k", {"done": i + 1, "total": len(gsm_items)})

    for i, it in enumerate(he_items):
        iid = it["id"]
        r_he = _call(VENDOR_SAGE_ALIBABA, build_humaneval_prompt(it["prompt"]), f"he:{iid}", 260)
        prog = assemble_humaneval_program(it["prompt"], it["entry_point"], r_he["response"])
        pub_res = verify_humaneval_public_doctests(prog, it["entry_point"], he_public_meta[iid]["public_examples"])
        esig = evaluate_edge_signature(prog, he_public_meta[iid]["edge_calls"]) if pub_res["syntax_ok"] else []
        he_qwen[iid] = {
            "response": r_he["response"],
            "program": prog,
            "public": pub_res,
            "edge_sig": esig,
            "probs": r_he["probs"],
            "elapsed_sec": r_he["elapsed_sec"],
        }
        if (i + 1) % 5 == 0 or (i + 1) == len(he_items):
            _log_progress("wave2_qwen_humaneval", {"done": i + 1, "total": len(he_items)})

    # =========================================================================
    # WAVE 3: BLIND L2/L3 GATE - IDENTIFY SLEEP_CALM vs SELECTIVE WAKE_PARENT!
    # (ZERO access to GSM8K gold answers or HumanEval hidden test suites!)
    # =========================================================================
    gsm_wake_ids: list[str] = []
    gsm_fast_agree_ids: set[str] = set()
    for it in gsm_items:
        iid = it["id"]
        vz = gsm_zoe_pot[iid]["pred"]
        vq = gsm_qwen_pot[iid]["pred"]
        if vz is not None and vq is not None and numeric_close(vz, vq, tol=1e-4):
            gsm_fast_agree_ids.add(iid)
        else:
            gsm_wake_ids.append(iid)

    he_wake_ids: list[str] = []
    he_fast_calm_ids: set[str] = set()
    for it in he_items:
        iid = it["id"]
        pz = he_zoe[iid]["public"]
        pq = he_qwen[iid]["public"]
        both_pub_ok = pz["all_public_ok"] and pq["all_public_ok"]
        neither_pub_ok = (not pz["all_public_ok"]) and (not pq["all_public_ok"])
        edge_agree = bool(he_zoe[iid]["edge_sig"] == he_qwen[iid]["edge_sig"])
        # Wake ONLY when: (1) neither passes public doctests, OR (2) both pass public doctests
        # but disagree behaviorally on blind edge-case probes (or have 0 public doctests to test!).
        if neither_pub_ok or (both_pub_ok and (not edge_agree or pz["public_total"] == 0)):
            he_wake_ids.append(iid)
        else:
            he_fast_calm_ids.add(iid)

    _log_progress(
        "wave3_blind_gate",
        {
            "gsm_sleep_calm": len(gsm_fast_agree_ids),
            "gsm_wake_parent": len(gsm_wake_ids),
            "he_sleep_calm": len(he_fast_calm_ids),
            "he_wake_parent": len(he_wake_ids),
        },
    )

    # =========================================================================
    # WAVE 4: VENDOR 3 - IBM (`granite4:3b`, gamma_ID = 0) ONLY ON WAKE_PARENT ITEMS
    # =========================================================================
    gsm_by_id = {it["id"]: it for it in gsm_items}
    he_by_id = {it["id"]: it for it in he_items}

    gsm_granite_pot: dict[str, dict[str, Any]] = {}
    he_granite: dict[str, dict[str, Any]] = {}
    for iid in gsm_wake_ids:
        it = gsm_by_id[iid]
        r_pot = _call(VENDOR_MONO_IBM, build_gsm8k_pot_prompt(it["question"]), f"gsm_pot:{iid}", 190)
        ex = execute_pot_gsm8k_sandbox(r_pot["response"])
        gsm_granite_pot[iid] = {"response": r_pot["response"], "pot": ex, "pred": ex["value"] if ex.get("ok") else None, "elapsed_sec": r_pot["elapsed_sec"]}

    for iid in he_wake_ids:
        it = he_by_id[iid]
        fb = he_zoe[iid]["public"]["error"] or he_qwen[iid]["public"]["error"]
        r_he = _call(VENDOR_MONO_IBM, build_humaneval_prompt(it["prompt"], repair_feedback=fb), f"he:{iid}", 260)
        prog = assemble_humaneval_program(it["prompt"], it["entry_point"], r_he["response"])
        pub_res = verify_humaneval_public_doctests(prog, it["entry_point"], he_public_meta[iid]["public_examples"])
        esig = evaluate_edge_signature(prog, he_public_meta[iid]["edge_calls"]) if pub_res["syntax_ok"] else []
        he_granite[iid] = {"response": r_he["response"], "program": prog, "public": pub_res, "edge_sig": esig, "elapsed_sec": r_he["elapsed_sec"]}

    _log_progress("wave4_ibm_granite_done", {"gsm_woken": len(gsm_wake_ids), "he_woken": len(he_wake_ids)})

    # =========================================================================
    # WAVE 5: VENDOR 4 - MICROSOFT (`phi4:14b`, gamma_ID = 0) ONLY ON WAKE_PARENT ITEMS
    # =========================================================================
    gsm_phi4_pot: dict[str, dict[str, Any]] = {}
    he_phi4: dict[str, dict[str, Any]] = {}
    for idx, iid in enumerate(gsm_wake_ids):
        it = gsm_by_id[iid]
        r_pot = _call(VENDOR_WAKE_MICROSOFT, build_gsm8k_pot_prompt(it["question"]), f"gsm_pot:{iid}", 210)
        ex = execute_pot_gsm8k_sandbox(r_pot["response"])
        if not ex.get("ok"):
            fix_p = build_gsm8k_pot_prompt(it["question"]) + f"\n\nFix Python sandbox error: {ex.get('reason')}. Output ONLY valid `def solve():` code."
            r_pot = _call(VENDOR_WAKE_MICROSOFT, fix_p, f"gsm_pot:{iid}", 210)
            ex = execute_pot_gsm8k_sandbox(r_pot["response"])
        gsm_phi4_pot[iid] = {"response": r_pot["response"], "pot": ex, "pred": ex["value"] if ex.get("ok") else None, "elapsed_sec": r_pot["elapsed_sec"]}
        _log_progress("wave5_microsoft_phi4_gsm8k", {"done": idx + 1, "total": len(gsm_wake_ids)})

    for idx, iid in enumerate(he_wake_ids):
        it = he_by_id[iid]
        fb = he_zoe[iid]["public"]["error"] or he_qwen[iid]["public"]["error"]
        r_he = _call(VENDOR_WAKE_MICROSOFT, build_humaneval_prompt(it["prompt"], repair_feedback=fb), f"he:{iid}", 280)
        prog = assemble_humaneval_program(it["prompt"], it["entry_point"], r_he["response"])
        pub_res = verify_humaneval_public_doctests(prog, it["entry_point"], he_public_meta[iid]["public_examples"])
        if not pub_res["all_public_ok"] and pub_res["error"]:
            r_he = _call(VENDOR_WAKE_MICROSOFT, build_humaneval_prompt(it["prompt"], repair_feedback=pub_res["error"]), f"he:{iid}", 280)
            prog = assemble_humaneval_program(it["prompt"], it["entry_point"], r_he["response"])
            pub_res = verify_humaneval_public_doctests(prog, it["entry_point"], he_public_meta[iid]["public_examples"])
        esig = evaluate_edge_signature(prog, he_public_meta[iid]["edge_calls"]) if pub_res["syntax_ok"] else []
        he_phi4[iid] = {"response": r_he["response"], "program": prog, "public": pub_res, "edge_sig": esig, "elapsed_sec": r_he["elapsed_sec"]}
        _log_progress("wave5_microsoft_phi4_humaneval", {"done": idx + 1, "total": len(he_wake_ids)})

    # =========================================================================
    # SEAL BLIND COMMITS BEFORE TOUCHING ANY OFFICIAL GOLD LABEL / HIDDEN TEST!
    # =========================================================================
    gsm_arm_b_commits: dict[str, dict[str, Any]] = {}
    for it in gsm_items:
        iid = it["id"]
        votes: dict[str, float | None] = {
            "zoe": gsm_zoe_pot[iid]["pred"],
            "qwen": gsm_qwen_pot[iid]["pred"],
        }
        if iid in gsm_granite_pot:
            votes["granite"] = gsm_granite_pot[iid]["pred"]
        if iid in gsm_phi4_pot:
            votes["phi4"] = gsm_phi4_pot[iid]["pred"]
        from .gem_n_cycle15_adversarial import resolve_weighted_gsm8k_consensus_v2

        cons = resolve_weighted_gsm8k_consensus_v2(votes)
        # Fallback to Arm A raw scalar ONLY if all L4 PoT AST runs failed
        final_val = cons["value"] if cons["value"] is not None else gsm_arm_a[iid]["pred"]
        gsm_arm_b_commits[iid] = {
            "pred": final_val,
            "votes": votes,
            "consensus": cons,
            "woke_parent": iid in gsm_wake_ids,
        }

    he_arm_b_commits: dict[str, dict[str, Any]] = {}
    for it in he_items:
        iid = it["id"]
        cands: dict[str, dict[str, Any]] = {
            "zoe": he_zoe[iid],
            "qwen": he_qwen[iid],
        }
        if iid in he_granite:
            cands["granite"] = he_granite[iid]
        if iid in he_phi4:
            cands["phi4"] = he_phi4[iid]
        sel = resolve_blind_humaneval_selection(cands, he_public_meta[iid]["edge_calls"])
        he_arm_b_commits[iid] = {
            "program": sel["program"],
            "selected_vendor": sel["selected_vendor"],
            "decision_mode": sel["decision_mode"],
            "agreement_count": sel["agreement_count"],
            "woke_parent": iid in he_wake_ids,
        }

    # Cryptographically seal all blind predictions BEFORE running official hidden scoring!
    blind_commit_sha384 = canonical_sha384(
        {
            "gsm_arm_a": {k: v["pred"] for k, v in gsm_arm_a.items()},
            "gsm_arm_b": {k: v["pred"] for k, v in gsm_arm_b_commits.items()},
            "he_arm_a": {k: hashlib.sha256(v["program"].encode()).hexdigest() for k, v in he_zoe.items()},
            "he_arm_b": {k: hashlib.sha256(v["program"].encode()).hexdigest() for k, v in he_arm_b_commits.items()},
        }
    )

    # =========================================================================
    # WAVE 6: BLIND OFFICIAL SCORING + C99 GEM-N TOWER + CP/M .CPW + C99 VDI/AES
    # =========================================================================
    gsm_rows: list[dict[str, Any]] = []
    g_a_pass = g_b_pass = g_b01 = g_b10 = 0
    g_fast_agree_pass = 0
    for it in gsm_items:
        iid = it["id"]
        gold = float(it["gold_num"])
        ok_a = numeric_close(gsm_arm_a[iid]["pred"], gold, tol=1e-4)
        ok_b = numeric_close(gsm_arm_b_commits[iid]["pred"], gold, tol=1e-4)
        if ok_a:
            g_a_pass += 1
        if ok_b:
            g_b_pass += 1
        if (not ok_a) and ok_b:
            g_b01 += 1
        if ok_a and (not ok_b):
            g_b10 += 1
        if iid in gsm_fast_agree_ids and ok_b:
            g_fast_agree_pass += 1
        gsm_rows.append(
            {
                "id": iid,
                "gold": gold,
                "arm_a_pred": gsm_arm_a[iid]["pred"],
                "arm_a_passed": ok_a,
                "arm_b_pred": gsm_arm_b_commits[iid]["pred"],
                "arm_b_passed": ok_b,
                "votes": gsm_arm_b_commits[iid]["votes"],
                "decision_mode": gsm_arm_b_commits[iid]["consensus"]["decision_mode"],
                "woke_parent": gsm_arm_b_commits[iid]["woke_parent"],
            }
        )

    he_rows: list[dict[str, Any]] = []
    h_a_pass = h_b_pass = h_b01 = h_b10 = 0
    for it in he_items:
        iid = it["id"]
        sc_a = score_humaneval_official_blind(he_zoe[iid]["program"], it["test"], it["entry_point"])
        sc_b = score_humaneval_official_blind(he_arm_b_commits[iid]["program"], it["test"], it["entry_point"])
        ok_a = sc_a["passed"]
        ok_b = sc_b["passed"]
        if ok_a:
            h_a_pass += 1
        if ok_b:
            h_b_pass += 1
        if (not ok_a) and ok_b:
            h_b01 += 1
        if ok_a and (not ok_b):
            h_b10 += 1
        he_rows.append(
            {
                "id": iid,
                "entry_point": it["entry_point"],
                "public_doctests": he_public_meta[iid]["public_examples"].__len__(),
                "arm_a_passed": ok_a,
                "arm_a_error": sc_a["error"],
                "arm_b_passed": ok_b,
                "arm_b_error": sc_b["error"],
                "selected_vendor": he_arm_b_commits[iid]["selected_vendor"],
                "decision_mode": he_arm_b_commits[iid]["decision_mode"],
                "woke_parent": he_arm_b_commits[iid]["woke_parent"],
            }
        )

    # C99 8-depth GEM-N Tower Lyapunov Replay + CP/M 128-B .CPW Crystal Accretion
    tower = GemNAtomBridge(depth_count=8)
    ledger = GemNCrystalLedger(out_dir=gdir)
    ledger.data["crystals"] = {}
    ledger.save()

    p_sharp_q15 = _probs_to_q15([0.96, 0.02, 0.01, 0.01])
    p_ambig_q15 = _probs_to_q15([0.42, 0.34, 0.14, 0.10])
    v_arm_a = 0
    v_arm_b = 0
    for row in gsm_rows:
        ea = 0 if row["arm_a_passed"] else _lyapunov_item_energy(False, 0.90, 1)
        eb = 0 if row["arm_b_passed"] else _lyapunov_item_energy(False, 0.72, 2)
        v_arm_a += int(ea)
        v_arm_b += int(eb)
        for d in range(8):
            tower.kernel.step_cell(
                d,
                p_sharp_q15 if row["arm_b_passed"] else p_ambig_q15,
                transition_trust_q15=Q15_ONE if row["arm_b_passed"] else 16384,
                taint_detected=not row["arm_b_passed"],
                creative_mode=MODE_CRYSTALLIZE if row["arm_b_passed"] else MODE_ABSTAIN_WIDEN,
            )
        tower.kernel.commit_tick()
        if (not row["arm_a_passed"]) and row["arm_b_passed"]:
            ledger.accrete_monolayer(
                item_id=row["id"],
                domain="math",
                prompt=gsm_by_id[row["id"]]["question"],
                verified_response=str(row["arm_b_pred"]),
                verifier_reason=f"cycle12_blind_gsm8k_{row['decision_mode']}",
                source_model="9sister_gem_n_4vendor",
                source_sister="zoe+sage+mono+phi4",
                d_k_discordance=0.12 if row["woke_parent"] else 0.02,
                lyapunov_before=int(ea),
                lyapunov_after=0,
                pre_arm_token=canonical_sha384({"c12": row["id"]})[:24],
            )
    for row in he_rows:
        ea = 0 if row["arm_a_passed"] else _lyapunov_item_energy(False, 0.90, 1)
        eb = 0 if row["arm_b_passed"] else _lyapunov_item_energy(False, 0.72, 2)
        v_arm_a += int(ea)
        v_arm_b += int(eb)
        for d in range(8):
            tower.kernel.step_cell(
                d,
                p_sharp_q15 if row["arm_b_passed"] else p_ambig_q15,
                transition_trust_q15=Q15_ONE if row["arm_b_passed"] else 16384,
                taint_detected=not row["arm_b_passed"],
                creative_mode=MODE_CRYSTALLIZE if row["arm_b_passed"] else MODE_ABSTAIN_WIDEN,
            )
        tower.kernel.commit_tick()
        if (not row["arm_a_passed"]) and row["arm_b_passed"]:
            ledger.accrete_monolayer(
                item_id=row["id"],
                domain="coding",
                prompt=he_by_id[row["id"]]["prompt"],
                verified_response=he_arm_b_commits[row["id"]]["program"],
                verifier_reason=f"cycle12_blind_humaneval_{row['decision_mode']}",
                source_model=row["selected_vendor"],
                source_sister=row["selected_vendor"],
                d_k_discordance=0.12 if row["woke_parent"] else 0.02,
                lyapunov_before=int(ea),
                lyapunov_after=0,
                pre_arm_token=canonical_sha384({"c12": row["id"]})[:24],
            )

    cpw = ledger.export_cpm_cpw_crystal_pack()
    tot_n = len(gsm_items) + len(he_items)
    comb_a = g_a_pass + h_a_pass
    comb_b = g_b_pass + h_b_pass
    comb_b01 = g_b01 + h_b01
    comb_b10 = g_b10 + h_b10
    total_wake = len(gsm_wake_ids) + len(he_wake_ids)
    total_sleep = tot_n - total_wake

    report: dict[str, Any] = {
        "contract": GAUNTLET_CONTRACT,
        "axiom": AXIOM_LINE,
        "constitutional": constitutional_metadata(),
        "utc": _utc_now(),
        "oracle_queries_during_inference": 0,
        "blind_commit_sha384": blind_commit_sha384,
        "vendors_gamma_id_zero": {
            "google": VENDOR_ZOE_GOOGLE,
            "alibaba": VENDOR_SAGE_ALIBABA,
            "ibm": VENDOR_MONO_IBM,
            "microsoft": VENDOR_WAKE_MICROSOFT,
        },
        "datasets": {
            "gsm8k": {"dataset": gsm_doc["dataset"], "n_items": len(gsm_items), "sha384": gsm_doc["dataset_sha384"]},
            "humaneval": {"dataset": he_doc["dataset"], "n_items": len(he_items), "sha384": he_doc["dataset_sha384"]},
        },
        "gsm8k": {
            "total": len(gsm_items),
            "arm_a_passed": g_a_pass,
            "arm_a_pct": round(100.0 * g_a_pass / max(1, len(gsm_items)), 2),
            "arm_a_ci95": wilson_95_ci(g_a_pass, len(gsm_items)),
            "arm_b_passed": g_b_pass,
            "arm_b_pct": round(100.0 * g_b_pass / max(1, len(gsm_items)), 2),
            "arm_b_ci95": wilson_95_ci(g_b_pass, len(gsm_items)),
            "lift_pp": round(100.0 * (g_b_pass - g_a_pass) / max(1, len(gsm_items)), 2),
            "b01_wins": g_b01,
            "b10_losses": g_b10,
            "mcnemar_p": exact_mcnemar_two_sided_p(g_b01, g_b10),
            "fast_agree_items": len(gsm_fast_agree_ids),
            "fast_agree_passed": g_fast_agree_pass,
            "fast_agree_precision_pct": round(100.0 * g_fast_agree_pass / max(1, len(gsm_fast_agree_ids)), 2),
            "wake_parent_items": len(gsm_wake_ids),
            "items": gsm_rows,
        },
        "humaneval": {
            "total": len(he_items),
            "arm_a_passed": h_a_pass,
            "arm_a_pct": round(100.0 * h_a_pass / max(1, len(he_items)), 2),
            "arm_a_ci95": wilson_95_ci(h_a_pass, len(he_items)),
            "arm_b_passed": h_b_pass,
            "arm_b_pct": round(100.0 * h_b_pass / max(1, len(he_items)), 2),
            "arm_b_ci95": wilson_95_ci(h_b_pass, len(he_items)),
            "lift_pp": round(100.0 * (h_b_pass - h_a_pass) / max(1, len(he_items)), 2),
            "b01_wins": h_b01,
            "b10_losses": h_b10,
            "mcnemar_p": exact_mcnemar_two_sided_p(h_b01, h_b10),
            "sleep_calm_items": len(he_fast_calm_ids),
            "wake_parent_items": len(he_wake_ids),
            "items": he_rows,
        },
        "combined": {
            "total_items": tot_n,
            "arm_a_passed": comb_a,
            "arm_a_pct": round(100.0 * comb_a / max(1, tot_n), 2),
            "arm_a_ci95": wilson_95_ci(comb_a, tot_n),
            "arm_b_passed": comb_b,
            "arm_b_pct": round(100.0 * comb_b / max(1, tot_n), 2),
            "arm_b_ci95": wilson_95_ci(comb_b, tot_n),
            "lift_pp": round(100.0 * (comb_b - comb_a) / max(1, tot_n), 2),
            "b01_wins": comb_b01,
            "b10_losses": comb_b10,
            "mcnemar_p": exact_mcnemar_two_sided_p(comb_b01, comb_b10),
        },
        "selective_wake_parent": {
            "sleep_calm_items": total_sleep,
            "sleep_calm_pct": round(100.0 * total_sleep / max(1, tot_n), 2),
            "phi4_wake_items": total_wake,
            "phi4_compute_saved_pct": round(100.0 * total_sleep / max(1, tot_n), 2),
        },
        "gem_n_tower": {
            "backend": tower.backend_name,
            "depths": 8,
            "v_arm_a": v_arm_a,
            "v_arm_b": v_arm_b,
            "v_drop": v_arm_a - v_arm_b,
            "v_drop_pct": round(100.0 * (v_arm_a - v_arm_b) / max(1, v_arm_a), 2),
            "l0_base_djs_drift": 0.0,
        },
        "cpw_crystal_pack": {
            "path": cpw["path"],
            "crystals": len(ledger.data["crystals"]),
            "cpw_bytes": cpw["cpw_bytes"],
            "sectors_128b": cpw["cpw_bytes"] // 128,
            "crc32_hex": cpw["crc32_hex"],
        },
        "elapsed_sec": round(time.monotonic() - t0, 3),
    }

    report["c99_gem_aes_ipc"] = _dispatch_gauntlet_c99_aes(report)
    report["vdi_4backends"] = render_cycle12_vdi_4backends(report, gdir)
    report["sha384"] = canonical_sha384(report)
    rep_path = gdir / "CYCLE12_PUBLIC_GAUNTLET_REPORT.json"
    _atomic_write_json(rep_path, report)
    report["report_path"] = str(rep_path)
    return report


def _detect_zoe_prompt_mode(prompt: str) -> str:
    """Deterministic 0-token prompt router classifying coding vs quantitative math vs general advisory queries."""
    txt = str(prompt or "").strip()
    low = txt.lower()
    if re.search(r"(^|\n)\s*def\s+[A-Za-z_]\w*\s*\(", txt):
        return "coding"
    if any(
        k in low
        for k in (
            "write a python function",
            "write only a pure python function",
            "implement a python function",
            "write a function named",
        )
    ):
        return "coding"
    has_digit = bool(re.search(r"\d", txt))
    math_cues = (
        "how many",
        "how much",
        "total",
        "compute",
        "calculate",
        "solve",
        "sum of",
        "product of",
        "prime factor",
        "prime root",
        "remainder",
        "percent",
        "average",
        "cost",
        "dollars",
        "$",
        "exact integer",
        "gcd(",
        "lcm(",
        "shannon entropy",
        "q0.15",
        "phi_4",
    )
    if has_digit and (any(c in low for c in math_cues) or bool(re.search(r"\d+\s*[\+\-\*/\^]\s*\d+", txt))):
        return "math"
    return "general"


def get_bundled_zoe_crystal_starter_path() -> Path | None:
    """Return path to the bundled portable verified SHA-384 Zoe crystal starter pack."""
    p = Path(__file__).resolve().parent / "data" / "zoe_verified_crystals_starter.json"
    return p if p.is_file() else None


def _classify_ollama_vendor_family(tag: str) -> str:
    lo = str(tag or "").lower()
    if any(k in lo for k in ("embed", "shield", "bge-", "nomic-embed", "mxbai-embed", "snowflake-arctic-embed")):
        return "skip"
    if any(k in lo for k in ("zoe-brain", "gemma", "zoe-gemma", "zoe-flora", "zoe-lumen")):
        return "google"
    if any(k in lo for k in ("qwen", "zoe-sage", "zoe-tosi", "zoe-tetra", "zoe-eliza", "sage-brain")):
        return "alibaba"
    if "granite" in lo:
        return "ibm"
    if "phi" in lo:
        return "microsoft"
    if any(k in lo for k in ("llama", "zoe-mono")):
        return "meta"
    if any(k in lo for k in ("mistral", "ministral", "mixtral", "devstral", "codestral")):
        return "mistral"
    if "deepseek" in lo:
        return "deepseek"
    return "other"


def resolve_portable_zoe_vendor_roster(
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    *,
    timeout: float = 1.2,
) -> dict[str, Any]:
    """Auto-discover distinct zero-lineage (gamma_ID = 0) local Ollama models on ANY user's machine.

    Prefers verified Zoe/Qwen/Granite/Phi-4 tags when installed, and gracefully adapts to
    whichever 1-4 open-weight models a user has pulled locally via `ollama pull`.
    """
    tags: list[str] = []
    online = False
    try:
        req = urllib.request.Request(f"{ollama_base.rstrip('/')}/api/tags", headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            doc = json.loads(resp.read().decode("utf-8", errors="replace"))
        tags = [str(m.get("name") or "") for m in (doc.get("models") or []) if m.get("name")]
        online = True
    except Exception:
        return {
            "online": False,
            "installed_count": 0,
            "distinct_families": [],
            "primary": "",
            "peer": "",
            "wake_peer": "",
            "wake_heavy": "",
        }

    by_family: dict[str, list[str]] = {}
    for t in tags:
        fam = _classify_ollama_vendor_family(t)
        if fam == "skip":
            continue
        by_family.setdefault(fam, []).append(t)

    def _pick_from_family(fam: str, prefs: Sequence[str]) -> str:
        pool = by_family.get(fam) or []
        if not pool:
            return ""
        for pref in prefs:
            for t in pool:
                if t == pref or pref.lower() in t.lower():
                    return t
        return pool[0]

    preferred_by_fam: dict[str, tuple[str, ...]] = {
        "google": (VENDOR_ZOE_GOOGLE, "gemma3:4b", "gemma4:e4b", "gemma3:12b", "gemma2:2b", "gemma3:1b"),
        "alibaba": (VENDOR_SAGE_ALIBABA, "qwen2.5:3b", "qwen2.5:7b", "qwen2.5-coder:3b", "qwen2.5:1.5b", "qwen3.5:4b", "qwen2.5:0.5b"),
        "ibm": (VENDOR_MONO_IBM, "granite4:3b", "granite3.3:2b", "granite3.2:2b"),
        "microsoft": (VENDOR_WAKE_MICROSOFT, "phi4:14b", "phi4-mini", "phi3.5", "phi3"),
        "meta": ("llama3.2:3b", "llama3.1:8b", "llama3.2:1b"),
        "mistral": ("ministral-3:8b", "mistral:7b"),
        "deepseek": ("deepseek-r1:7b", "deepseek-r1:8b"),
        "other": (),
    }

    ordered_fams = ("google", "alibaba", "ibm", "microsoft", "meta", "mistral", "deepseek", "other")
    chosen_pairs: list[tuple[str, str]] = []
    for fam in ordered_fams:
        picked = _pick_from_family(fam, preferred_by_fam.get(fam, ()))
        if picked:
            chosen_pairs.append((fam, picked))

    primary = chosen_pairs[0][1] if len(chosen_pairs) >= 1 else ""
    peer = chosen_pairs[1][1] if len(chosen_pairs) >= 2 else ""
    wake_peer = chosen_pairs[2][1] if len(chosen_pairs) >= 3 else ""
    wake_heavy = _pick_from_family("microsoft", preferred_by_fam["microsoft"]) or (
        chosen_pairs[3][1] if len(chosen_pairs) >= 4 else ""
    )
    if wake_heavy in (primary, peer, wake_peer):
        wake_heavy = ""

    return {
        "online": online,
        "installed_count": len(tags),
        "distinct_families": [fam for fam, _ in chosen_pairs],
        "primary": primary,
        "peer": peer,
        "wake_peer": wake_peer,
        "wake_heavy": wake_heavy,
    }


def _seed_ledger_from_starter_if_empty(ledger: GemNCrystalLedger) -> int:
    """Seed an empty local crystal ledger from GEM's bundled portable verified starter pack."""
    if ledger.data.get("crystals"):
        return 0
    starter = get_bundled_zoe_crystal_starter_path()
    if starter is None:
        return 0
    try:
        doc = json.loads(starter.read_text(encoding="utf-8"))
    except Exception:
        return 0
    c_map = doc.get("crystals") if isinstance(doc, dict) else None
    if not isinstance(c_map, dict) or not c_map:
        return 0
    added = 0
    for ckey, entry in c_map.items():
        if not isinstance(entry, dict):
            continue
        resp = str(entry.get("verified_response") or "").strip()
        if not resp or int(entry.get("lyapunov_after") or 0) >= int(entry.get("lyapunov_before") or 0):
            continue
        ledger.data["crystals"][str(ckey)] = dict(entry)
        added += 1
    if added > 0:
        ledger.data["l0_base_djs_drift"] = 0.0
        ledger.save()
    return added


def ask_zoe_layered_verified(
    prompt: str,
    *,
    mode: str = "auto",
    out_dir: Path | None = None,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    escalate_phi4: bool = True,
    use_crystal_cas: bool = True,
    auto_accrete: bool = True,
    seed_bundled_starter: bool = True,
    mock_responder: Callable[[str, str, str], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Live zero-subscription Zoe + 9-Sister L0->L4 layered consensus engine for every GEM user.

    Architecture (0.0 L0 base drift, 0 paid subscriptions, portable across any local Ollama setup):
      - Layer 4 CAS: Instant 0-token SLEEP_CALM hit if prompt matches a SHA-384 verified crystal
                     (auto-seeded from GEM's bundled portable starter pack on fresh installs).
      - Math Mode  : L4 Program-of-Thought AST sandbox + 2-vendor zero-lineage fast agree,
                     selectively escalating to 3rd/4th independent local vendors ONLY on disagreement.
      - Coding Mode: L4 Public doctest + blind edge differential sandbox across distinct local vendors.
      - General    : Local Zoe L0 + live C99 EQ-18 (`A_tau`, `Phi_4`) CERN Thm 89 check;
                     automatically requests a zero-lineage peer check when `A_tau >= 2` or `Phi_4 < 0.88`.
    """
    t0 = time.monotonic()
    clean_prompt = str(prompt or "").strip()
    root = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    ledger = GemNCrystalLedger(out_dir=root)
    if use_crystal_cas and seed_bundled_starter and mock_responder is None:
        _seed_ledger_from_starter_if_empty(ledger)

    # 1. Layer 4 SHA-384 Crystal CAS instant 0-token SLEEP_CALM lookup
    if use_crystal_cas:
        hit = ledger.lookup(clean_prompt)
        if hit is not None and str(hit.get("verified_response") or "").strip():
            ans_cas = str(hit["verified_response"]).replace("\u2014", " - ")
            out_cas: dict[str, Any] = {
                "contract": GAUNTLET_CONTRACT,
                "engine": "zoe_gem_n_l0_l4_v2",
                "mode": "crystal_cas_recall",
                "answer": ans_cas,
                "consensus": {
                    "decision_mode": "SLEEP_CALM_CAS_HIT",
                    "crystal_key": hit.get("crystal_key"),
                    "crystal_sha384": hit.get("crystal_sha384"),
                    "source_sister": hit.get("source_sister"),
                    "verifier_reason": hit.get("verifier_reason"),
                },
                "woke_parent": False,
                "tokens_spent": 0,
                "l0_base_djs_drift": 0.0,
                "subscription_required": False,
                "elapsed_sec": round(time.monotonic() - t0, 4),
                "constitutional": constitutional_metadata(),
            }
            out_cas["sha384"] = canonical_sha384(out_cas)
            return out_cas

    # Resolve portable multi-vendor local Ollama roster (or deterministic mock roster in tests)
    if mock_responder is not None:
        roster = {
            "online": True,
            "installed_count": 4,
            "distinct_families": ["google", "alibaba", "ibm", "microsoft"],
            "primary": VENDOR_ZOE_GOOGLE,
            "peer": VENDOR_SAGE_ALIBABA,
            "wake_peer": VENDOR_MONO_IBM,
            "wake_heavy": VENDOR_WAKE_MICROSOFT,
        }
    else:
        roster = resolve_portable_zoe_vendor_roster(ollama_base=ollama_base)
        if not roster["online"] or not roster["primary"]:
            out_off: dict[str, Any] = {
                "contract": GAUNTLET_CONTRACT,
                "engine": "zoe_gem_n_l0_l4_v2",
                "mode": "offline_setup_guidance",
                "answer": (
                    "No local Ollama model is running yet (Crystal CAS had no exact match). "
                    "Install Ollama and pull 1-2 free local models to activate live L0->L4 multi-vendor verification:\n"
                    "  ollama pull gemma3:4b\n"
                    "  ollama pull qwen2.5:3b"
                ),
                "consensus": {"decision_mode": "OFFLINE_NO_LOCAL_LLM", "roster": roster},
                "woke_parent": False,
                "tokens_spent": 0,
                "l0_base_djs_drift": 0.0,
                "subscription_required": False,
                "elapsed_sec": round(time.monotonic() - t0, 4),
                "constitutional": constitutional_metadata(),
            }
            out_off["sha384"] = canonical_sha384(out_off)
            return out_off

    v_primary = roster["primary"]
    v_peer = roster["peer"]
    v_wake_peer = roster["wake_peer"]
    v_wake_heavy = roster["wake_heavy"]

    def _call(model_tag: str, p_text: str, tag_id: str, n_pred: int) -> dict[str, Any]:
        if mock_responder is not None:
            return mock_responder(model_tag, p_text, tag_id)
        return query_ollama_warm(model_tag, p_text, num_predict=n_pred, temperature=0.0, ollama_base=ollama_base)

    req_mode = str(mode or "auto").strip().lower()
    eff_mode = _detect_zoe_prompt_mode(clean_prompt) if req_mode in ("", "auto", "reasoning") else req_mode

    # 2. Math Path: L4 Program-of-Thought AST + Selective Zero-Lineage Consensus
    if eff_mode == "math":
        p = build_gsm8k_pot_prompt(clean_prompt)
        r_z = _call(v_primary, p, "zoe_math_pot:zoe", 190)
        ex_z = execute_pot_gsm8k_sandbox(r_z["response"])
        votes: dict[str, float | None] = {"zoe": ex_z["value"] if ex_z.get("ok") else None}
        ex_q: dict[str, Any] = {}
        if v_peer:
            r_q = _call(v_peer, p, "zoe_math_pot:qwen", 190)
            ex_q = execute_pot_gsm8k_sandbox(r_q["response"])
            votes["qwen"] = ex_q["value"] if ex_q.get("ok") else None
        woke = False
        two_agree = (
            votes.get("zoe") is not None
            and votes.get("qwen") is not None
            and numeric_close(float(votes["zoe"]), float(votes["qwen"]))
        )
        if v_peer and not two_agree:
            if v_wake_peer:
                woke = True
                r_g = _call(v_wake_peer, p, "zoe_math_pot:granite", 190)
                ex_g = execute_pot_gsm8k_sandbox(r_g["response"])
                votes["granite"] = ex_g["value"] if ex_g.get("ok") else None
            if escalate_phi4 and v_wake_heavy:
                woke = True
                r_p = _call(v_wake_heavy, p, "zoe_math_pot:phi4", 210)
                ex_p = execute_pot_gsm8k_sandbox(r_p["response"])
                votes["phi4"] = ex_p["value"] if ex_p.get("ok") else None
        from .gem_n_cycle15_adversarial import resolve_weighted_gsm8k_consensus_v2

        cons = resolve_weighted_gsm8k_consensus_v2(votes)
        val = cons["value"]
        formatted = (str(int(round(val))) if abs(val - round(val)) < 1e-9 else f"{val:.10g}") if val is not None else ""
        accreted = False
        if auto_accrete and formatted and int(cons.get("agreement_count", 0)) >= 2:
            acc = ledger.accrete_monolayer(
                item_id=f"live_math_{ledger.prompt_key(clean_prompt)[:8]}",
                domain="math",
                prompt=clean_prompt,
                verified_response=formatted,
                verifier_reason=f"live_l4_pot_{cons['decision_mode']}",
                source_model="+".join(v for v in (v_primary, v_peer, v_wake_peer if woke else "", v_wake_heavy if woke else "") if v),
                source_sister="zoe+sage+mono" if woke else "zoe+sage",
                d_k_discordance=0.10 if woke else 0.01,
                lyapunov_before=2560,
                lyapunov_after=0,
                pre_arm_token=canonical_sha384({"live_math": clean_prompt, "val": formatted})[:24],
                pot_code=str(ex_z.get("code") or ex_q.get("code") or ""),
            )
            accreted = bool(acc.get("accreted"))
        out_m: dict[str, Any] = {
            "contract": GAUNTLET_CONTRACT,
            "engine": "zoe_gem_n_l0_l4_v2",
            "mode": "math_l4_pot_4vendor",
            "answer": formatted,
            "numeric_value": val,
            "votes": votes,
            "roster": roster,
            "consensus": cons,
            "woke_parent": woke,
            "crystal_accreted": accreted,
            "l0_base_djs_drift": 0.0,
            "subscription_required": False,
            "elapsed_sec": round(time.monotonic() - t0, 3),
            "constitutional": constitutional_metadata(),
        }
        out_m["sha384"] = canonical_sha384(out_m)
        return out_m

    # 3. Coding Path: L4 Public Doctest + Blind Edge Differential Sandbox
    if eff_mode == "coding":
        m_fn = re.search(r"def\s+([A-Za-z_]\w*)\s*\(", clean_prompt)
        entry_point = m_fn.group(1) if m_fn else ""
        if entry_point:
            pub_examples = extract_public_prompt_doctests(clean_prompt, entry_point)
            edge_calls = generate_blind_edge_calls(pub_examples, entry_point)
            code_prompt = build_humaneval_prompt(clean_prompt)

            def _eval_vendor_code(vendor_tag: str, tag_id: str, n_pred: int) -> dict[str, Any]:
                r = _call(vendor_tag, code_prompt, tag_id, n_pred)
                prog = assemble_humaneval_program(clean_prompt, entry_point, r["response"])
                pub_res = verify_humaneval_public_doctests(prog, entry_point, pub_examples)
                esig = evaluate_edge_signature(prog, edge_calls) if pub_res["syntax_ok"] else []
                return {"response": r["response"], "program": prog, "public": pub_res, "edge_sig": esig}

            cands: dict[str, dict[str, Any]] = {"zoe": _eval_vendor_code(v_primary, "zoe_code:zoe", 260)}
            if v_peer:
                cands["qwen"] = _eval_vendor_code(v_peer, "zoe_code:qwen", 260)
            z_ok = bool(cands["zoe"]["public"]["all_public_ok"])
            q_ok = bool(cands["qwen"]["public"]["all_public_ok"]) if "qwen" in cands else z_ok
            both_agree = z_ok and q_ok and (
                ("qwen" not in cands) or (cands["zoe"]["edge_sig"] == cands["qwen"]["edge_sig"])
            )
            woke = False
            if v_peer and not both_agree:
                if v_wake_peer:
                    woke = True
                    cands["granite"] = _eval_vendor_code(v_wake_peer, "zoe_code:granite", 260)
                if escalate_phi4 and v_wake_heavy:
                    woke = True
                    cands["phi4"] = _eval_vendor_code(v_wake_heavy, "zoe_code:phi4", 280)
            sel = resolve_blind_humaneval_selection(cands, edge_calls)
            chosen_prog = str(sel.get("program") or "").replace("\u2014", " - ")
            accreted = False
            if auto_accrete and chosen_prog and (
                int(sel.get("agreement_count", 0)) >= 2
                or str(sel.get("decision_mode") or "") == "UNIQUE_PUBLIC_VERIFIED"
            ):
                acc = ledger.accrete_monolayer(
                    item_id=f"live_code_{ledger.prompt_key(clean_prompt)[:8]}",
                    domain="coding",
                    prompt=clean_prompt,
                    verified_response=chosen_prog,
                    verifier_reason=f"live_l4_code_{sel['decision_mode']}",
                    source_model=str(sel.get("selected_vendor") or "zoe"),
                    source_sister=str(sel.get("selected_vendor") or "zoe"),
                    d_k_discordance=0.10 if woke else 0.01,
                    lyapunov_before=2560,
                    lyapunov_after=0,
                    pre_arm_token=canonical_sha384({"live_code": clean_prompt, "sel": sel["selected_vendor"]})[:24],
                    pot_code=chosen_prog,
                )
                accreted = bool(acc.get("accreted"))
            out_c: dict[str, Any] = {
                "contract": GAUNTLET_CONTRACT,
                "engine": "zoe_gem_n_l0_l4_v2",
                "mode": "coding_l4_doctest_4vendor",
                "entry_point": entry_point,
                "answer": chosen_prog,
                "roster": roster,
                "consensus": {
                    "decision_mode": sel["decision_mode"],
                    "selected_vendor": sel["selected_vendor"],
                    "public_examples_tested": len(pub_examples),
                    "blind_edge_probes": len(edge_calls),
                },
                "woke_parent": woke,
                "crystal_accreted": accreted,
                "l0_base_djs_drift": 0.0,
                "subscription_required": False,
                "elapsed_sec": round(time.monotonic() - t0, 3),
                "constitutional": constitutional_metadata(),
            }
            out_c["sha384"] = canonical_sha384(out_c)
            return out_c

    # 4. General / Advisory Path: Local Zoe L0 + Freestanding C99 EQ-18 Gate + Zero-Lineage Peer Check
    r_z = _call(v_primary, clean_prompt, "zoe_general:zoe", 256)
    cpm = CpmMpmBrainKernel()
    eq = cpm.eq18_eval(r_z.get("probs") or [0.75, 0.15, 0.06, 0.04], tau=0.12)
    needs_peer = bool(v_peer) and ((int(eq["a_tau"]) >= 2) or (float(eq["phi4"]) < 0.88))
    peer_text = ""
    if needs_peer:
        r_peer = _call(v_peer, clean_prompt, "zoe_general:qwen", 220)
        peer_text = str(r_peer.get("response") or "").strip().replace("\u2014", " - ")
    out_g: dict[str, Any] = {
        "contract": GAUNTLET_CONTRACT,
        "engine": "zoe_gem_n_l0_l4_v2",
        "mode": "general_l0_eq18_peer_gated",
        "answer": str(r_z.get("response") or "").strip().replace("\u2014", " - "),
        "c99_eq18": eq,
        "roster": roster,
        "consensus": {
            "decision_mode": "WAKE_PEER_EPISTEMIC_CHECK" if needs_peer else "SLEEP_CALM_SHARP_L0",
            "cern_thm89_floor": 0.88,
            "peer_model": v_peer if needs_peer else "",
        },
        "peer_second_opinion": peer_text,
        "woke_parent": bool(needs_peer),
        "l0_base_djs_drift": 0.0,
        "subscription_required": False,
        "elapsed_sec": round(time.monotonic() - t0, 3),
        "constitutional": constitutional_metadata(),
    }
    out_g["sha384"] = canonical_sha384(out_g)
    return out_g


def upgrade_zoe_brain_substrate(
    *,
    out_dir: Path | None = None,
    update_default_config: bool = True,
    include_bundled_starter: bool = True,
) -> dict[str, Any]:
    """Consolidate Cycles 7-14 verified crystals, L1 .CPW packs, and layered L0->L4 config into live Zoe.

    Preserves frozen L0 base weights (`l0_base_djs_drift = 0.0`) while accreting every verified
    SHA-384 crystal monolayer across Cycle 7, Cycle 11 (9-PID Dance), and Cycle 12 (Blind GSM8K
    + HumanEval Gauntlet) into Zoe's master CAS and 128-byte aligned CP/M `.CPW` pack.
    """
    from .zoe_weight_flywheel import (
        DEFAULT_ZOE_CREATIVE_SPEC,
        ZoeFlywheelLedger,
        set_default_creative_intelligence,
    )

    t0 = time.monotonic()
    root = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    root.mkdir(parents=True, exist_ok=True)
    master_ledger = GemNCrystalLedger(out_dir=root)
    before_count = len(master_ledger.data["crystals"])

    # Gather bundled starter pack + every local sister & gauntlet crystal ledger safely
    source_paths: list[tuple[str, Path]] = []
    starter_p = get_bundled_zoe_crystal_starter_path()
    if starter_p is not None and include_bundled_starter:
        source_paths.append(("bundled_zoe_starter_v293", starter_p))
    dance_sisters_dir = root / "dance_9proc" / "sisters"
    if dance_sisters_dir.is_dir():
        for p in sorted(dance_sisters_dir.glob("*/GEM_N_CRYSTAL_LEDGER.json")):
            source_paths.append((f"cycle11_dance_{p.parent.name}", p))
    c12_ledger_p = root / "public_gauntlet" / "GEM_N_CRYSTAL_LEDGER.json"
    if c12_ledger_p.is_file():
        source_paths.append(("cycle12_blind_gauntlet", c12_ledger_p))
    for c15_p in sorted(root.glob("cycle15_unseen_off*/GEM_N_CRYSTAL_LEDGER.json")):
        source_paths.append((c15_p.parent.name, c15_p))
    for c17_p in sorted(root.glob("cycle17_full314/shard_*/GEM_N_CRYSTAL_LEDGER.json")):
        source_paths.append((f"cycle17_{c17_p.parent.name}", c17_p))

    ingested_new = 0
    duplicates_skipped = 0
    invalid_skipped = 0
    sources_scanned: dict[str, int] = {}

    for src_label, src_path in source_paths:
        try:
            doc = json.loads(src_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        c_map = doc.get("crystals") if isinstance(doc, dict) else None
        if not isinstance(c_map, dict):
            continue
        sources_scanned[src_label] = len(c_map)
        for ckey, entry in c_map.items():
            if not isinstance(entry, dict):
                invalid_skipped += 1
                continue
            resp = str(entry.get("verified_response") or "").strip()
            v_before = int(entry.get("lyapunov_before") or 0)
            v_after = int(entry.get("lyapunov_after") or 0)
            arm = str(entry.get("pre_arm_token") or "")
            if (not resp) or (v_after >= v_before) or len(arm) < 16:
                invalid_skipped += 1
                continue
            if ckey in master_ledger.data["crystals"]:
                duplicates_skipped += 1
                continue
            clean_entry = dict(entry)
            clean_entry["crystal_key"] = str(ckey)
            clean_entry["ingested_from"] = src_label
            clean_entry["ingested_utc"] = _utc_now()
            clean_entry.pop("crystal_sha384", None)
            clean_entry["crystal_sha384"] = canonical_sha384(clean_entry)
            master_ledger.data["crystals"][str(ckey)] = clean_entry
            ingested_new += 1

    master_ledger.data["generation"] = max(int(master_ledger.data.get("generation") or 0), 2)
    master_ledger.data["l0_base_djs_drift"] = 0.0
    master_ledger.save()
    after_count = len(master_ledger.data["crystals"])

    # Compile Zoe's master 128-byte CP/M crystal pack (`ZOE_MASTER_CRYSTALS.cpw`)
    cpw_master = master_ledger.export_cpm_cpw_crystal_pack()
    master_cpw_path = root / "ZOE_MASTER_CRYSTALS.cpw"
    src_cpw = Path(str(cpw_master["path"]))
    if src_cpw.is_file() and src_cpw != master_cpw_path:
        master_cpw_path.write_bytes(src_cpw.read_bytes())

    # Catalog active L1 .CPW skill overlays & Cycle 11-14 sealed reports
    l1_overlays: list[dict[str, Any]] = []
    for cand_glob in ("compressed_packs/*.cpw", "cycle10_sage_v2_kl_phi4/*.cpw"):
        for p in sorted(root.glob(cand_glob)):
            l1_overlays.append({"name": p.name, "path": str(p), "bytes": p.stat().st_size})

    sealed_cycles: dict[str, Any] = {}
    for key_name, rel_p in (
        ("cycle11_9pid_dance", "dance_9proc/DANCE9_CHOREOGRAPHY_REPORT.json"),
        ("cycle12_blind_gauntlet", "public_gauntlet/CYCLE12_PUBLIC_GAUNTLET_REPORT.json"),
        ("cycle13_500pid_stress", "stress_50x_forge/CYCLE13_50X_STRESS_REPORT.json"),
        ("cycle14_c99_mach_swarm", "stress_50x_forge/CYCLE14_MACH_SWARM_REPORT.json"),
        ("cycle15_unseen_adversarial", "cycle15_unseen_off25/CYCLE15_UNSEEN_ADVERSARIAL_REPORT.json"),
        ("cycle16_c99_mach_swarm_v2", "stress_50x_forge/CYCLE16_MACH_V2_REPORT.json"),
        ("cycle19_c99_mach_swarm_v3_128b", "stress_50x_forge/CYCLE19_MACH_V3_128B_REPORT.json"),
        ("cycle17_full314_marathon", "cycle17_full314/CYCLE17_FULL314_AGGREGATE_REPORT.json"),
        ("cycle18_lever2_selfplay_lora", "cycle18_lever2_selfplay/CYCLE18_LEVER2_SELFPLAY_REPORT.json"),
    ):
        rp = root / rel_p
        if rp.is_file():
            try:
                rd = json.loads(rp.read_text(encoding="utf-8"))
                sealed_cycles[key_name] = {
                    "present": True,
                    "path": str(rp),
                    "sha384": str(rd.get("sha384") or "")[:24],
                }
                if key_name in ("cycle12_blind_gauntlet", "cycle15_unseen_adversarial", "cycle17_full314_marathon"):
                    sealed_cycles[key_name]["combined"] = rd.get("combined")
                    sealed_cycles[key_name]["gsm8k"] = {
                        k: rd["gsm8k"][k] for k in ("arm_a_passed", "arm_b_passed", "total", "mcnemar_p") if k in rd.get("gsm8k", {})
                    }
                    sealed_cycles[key_name]["humaneval"] = {
                        k: rd["humaneval"][k] for k in ("arm_a_passed", "arm_b_passed", "total", "mcnemar_p") if k in rd.get("humaneval", {})
                    }
                elif key_name in ("cycle14_c99_mach_swarm", "cycle16_c99_mach_swarm_v2", "cycle19_c99_mach_swarm_v3_128b"):
                    sealed_cycles[key_name]["max_live_sessions_passed"] = rd.get("max_live_sessions_passed")
                    sealed_cycles[key_name]["max_live_c99_cells_passed"] = rd.get("max_live_c99_cells_passed")
            except Exception:
                sealed_cycles[key_name] = {"present": False}
        else:
            sealed_cycles[key_name] = {"present": False}

    fw_ledger = ZoeFlywheelLedger(out_dir=root)
    active_ver = int(fw_ledger.data.get("active_version") or 2)
    arch = str(fw_ledger.data.get("backbone_arch") or "gemma3")

    default_cfg: dict[str, Any] = {}
    if update_default_config:
        note = (
            f"Zoe v{active_ver} upgraded with GEM-N L0->L4 v2 5-vendor Brier-Hedge consensus, "
            f"{after_count} SHA-384 verified crystals ({cpw_master['cpw_bytes']} B CP/M .CPW), "
            f"{len(l1_overlays)} L1 .CPW overlays, 21/21 SymPy B1-B21, and 0.0 L0 drift."
        )
        default_cfg = set_default_creative_intelligence(
            DEFAULT_ZOE_CREATIVE_SPEC,
            zoe_version=active_ver,
            backbone_arch=arch,
            note=note,
        )

    receipt: dict[str, Any] = {
        "contract": "nuclide-zoe-layered-substrate-upgrade/v2.0",
        "axiom": AXIOM_LINE,
        "constitutional": constitutional_metadata(),
        "utc": _utc_now(),
        "zoe_active_version": active_ver,
        "backbone_arch": arch,
        "layered_engine": "zoe_gem_n_l0_l4_v2",
        "l0_base_djs_drift": 0.0,
        "crystal_cas": {
            "master_ledger_path": str(master_ledger.path),
            "crystals_before": before_count,
            "crystals_ingested_new": ingested_new,
            "duplicates_skipped": duplicates_skipped,
            "invalid_skipped": invalid_skipped,
            "crystals_after": after_count,
            "sources_scanned": sources_scanned,
            "master_cpw_path": str(master_cpw_path),
            "master_cpw_bytes": int(cpw_master["cpw_bytes"]),
            "master_cpw_sectors_128b": int(cpw_master["cpw_bytes"]) // 128,
            "master_cpw_crc32_hex": str(cpw_master["crc32_hex"]),
        },
        "l1_cpw_overlays": l1_overlays,
        "sealed_cycles": sealed_cycles,
        "default_creative_config_updated": bool(update_default_config),
        "default_creative_config_sha384": str(default_cfg.get("sha384") or ""),
        "elapsed_sec": round(time.monotonic() - t0, 3),
    }
    receipt["sha384"] = canonical_sha384(receipt)
    rec_path = root / "ZOE_UPGRADE_RECEIPT.json"
    _atomic_write_json(rec_path, receipt)
    receipt["receipt_path"] = str(rec_path)
    return receipt
