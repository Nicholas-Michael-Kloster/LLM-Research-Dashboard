"""Tests for GEM Layered Self-Correction Engine (L2 Cross-Family + L3 Lyapunov/OM + L4 Python/SymPy)."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pytest

from caustic.cli import main as cli_main
from caustic.layered_self_correct import (
    DEFAULT_LAYERED_BENCHMARK_TASKS,
    LAYERED_SELF_CORRECT_CONTRACT,
    audit_code_ast_safety,
    compute_lyapunov_defect_energy,
    infer_model_lineage,
    run_layered_self_correction_benchmark,
    select_l3_control_action,
    verify_candidate_l4,
)

# Exact reference implementations proving all 10 benchmark tasks are 100% solvable & unambiguous
REFERENCE_SOLUTIONS: dict[str, str] = {
    "sc01_merge_intervals": """```python
def merge_intervals(intervals):
    if not intervals:
        return []
    pts = sorted(([a, b] for a, b in intervals), key=lambda x: (x[0], x[1]))
    out = [pts[0][:]]
    for s, e in pts[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out
```""",
    "sc02_rle_escape": r"""```python
def rle_encode(s: str) -> str:
    if not s:
        return ""
    out = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        j = i + 1
        while j < n and s[j] == ch:
            j += 1
        cnt = j - i
        esc = "\\\\" if ch == "\\" else (f"\\{ch}" if ch.isdigit() else ch)
        if cnt > 2:
            out.append(f"{cnt}{esc}")
        else:
            out.append(esc * cnt)
        i = j
    return "".join(out)

def rle_decode(encoded: str) -> str:
    out = []
    i = 0
    n = len(encoded)
    while i < n:
        num = []
        while i < n and encoded[i].isdigit():
            num.append(encoded[i])
            i += 1
        cnt = int("".join(num)) if num else 1
        if encoded[i] == "\\":
            i += 1
        ch = encoded[i]
        i += 1
        out.append(ch * cnt)
    return "".join(out)
```""",
    "sc03_roman_strict": """```python
import re
_ROMAN_RE = re.compile(r"^M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")
_VALS = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}

def roman_to_int_strict(s: str) -> int:
    if not isinstance(s, str) or not s or not _ROMAN_RE.match(s):
        raise ValueError(f"Invalid canonical Roman numeral: {s!r}")
    total = 0
    for i, ch in enumerate(s):
        v = _VALS[ch]
        if i + 1 < len(s) and v < _VALS[s[i + 1]]:
            total -= v
        else:
            total += v
    return total
```""",
    "sc04_eval_rpn_trunc_zero": """```python
def eval_rpn(tokens):
    if not tokens:
        raise ValueError("Empty expression")
    stack = []
    for tok in tokens:
        if tok in {"+", "-", "*", "/"}:
            if len(stack) < 2:
                raise ValueError("Insufficient operands")
            b = stack.pop()
            a = stack.pop()
            if tok == "+":
                stack.append(a + b)
            elif tok == "-":
                stack.append(a - b)
            elif tok == "*":
                stack.append(a * b)
            else:
                if b == 0:
                    raise ValueError("Division by zero")
                stack.append(int(a / b))
        else:
            try:
                stack.append(int(tok))
            except ValueError as exc:
                raise ValueError(f"Bad token: {tok}") from exc
    if len(stack) != 1:
        raise ValueError("Malformed RPN expression")
    return stack[0]
```""",
    "sc05_lru_cache": """```python
from collections import OrderedDict

class LRUCache:
    def __init__(self, capacity: int):
        self.cap = max(0, int(capacity))
        self.od = OrderedDict()

    def get(self, key: int) -> int:
        if key not in self.od:
            return -1
        self.od.move_to_end(key)
        return self.od[key]

    def put(self, key: int, value: int) -> None:
        if self.cap <= 0:
            return
        if key in self.od:
            self.od.move_to_end(key)
        self.od[key] = value
        if len(self.od) > self.cap:
            self.od.popitem(last=False)
```""",
    "sc06_toposort_lex": """```python
import heapq

def lex_topo_sort(nodes, edges):
    adj = {u: set() for u in nodes}
    indeg = {u: 0 for u in nodes}
    for u, v in edges:
        if u not in adj or v not in adj:
            raise ValueError("Edge references unknown node")
        if v not in adj[u]:
            adj[u].add(v)
            indeg[v] += 1
    heap = [u for u in nodes if indeg[u] == 0]
    heapq.heapify(heap)
    order = []
    while heap:
        u = heapq.heappop(heap)
        order.append(u)
        for v in adj[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                heapq.heappush(heap, v)
    if len(order) != len(nodes):
        raise ValueError("Cycle detected")
    return order
```""",
    "sc07_sympy_kloster_kband": """```python
import math

def kloster_k_band(probs, tau_min=0.04, tau_max=0.25):
    if not probs or not (0.0 < tau_min < tau_max <= 1.0):
        raise ValueError("Invalid inputs")
    vals = [float(x) for x in probs]
    if any(v < 0.0 or not math.isfinite(v) for v in vals):
        raise ValueError("Negative or non-finite probability")
    s = math.fsum(vals)
    if s <= 0.0:
        raise ValueError("Zero probability mass")
    ps = [v / s for v in vals]
    return math.fsum(max(0.0, min(p, tau_max) - tau_min) for p in ps)
```""",
    "sc08_sympy_exact_derivative": """```python
import math
import sympy as sp

def symbolic_derivative_at(expr_str: str, var_str: str, x0: float):
    try:
        var = sp.Symbol(var_str)
        expr = sp.sympify(expr_str)
        deriv = sp.diff(expr, var)
        val_expr = deriv.subs(var, x0)
        val = complex(val_expr.evalf())
        if abs(val.imag) > 1e-12 or not math.isfinite(val.real):
            raise ValueError("Non-finite evaluation")
        return (str(deriv), float(val.real))
    except Exception as exc:
        raise ValueError(str(exc)) from exc
```""",
    "sc09_sympy_noncoprime_crt": """```python
import math

def crt_solve(remainders, moduli):
    if not remainders or len(remainders) != len(moduli):
        raise ValueError("Empty or mismatched lists")
    if any(m <= 0 for m in moduli):
        raise ValueError("Moduli must be positive")
    x = remainders[0] % moduli[0]
    m = moduli[0]
    for r, n in zip(remainders[1:], moduli[1:]):
        g = math.gcd(m, n)
        if (r - x) % g != 0:
            raise ValueError("Inconsistent congruences")
        m1, n1 = m // g, n // g
        inv = pow(m1, -1, n1)
        k = (((r - x) // g) * inv) % n1
        x = x + m * k
        m = m * n1
        x %= m
    return (x, m)
```""",
    "sc10_sympy_exact_linear_system": """```python
import sympy as sp

def exact_linear_system_info(A, b):
    mat_a = sp.Matrix([[sp.Rational(v) for v in row] for row in A])
    vec_b = sp.Matrix([sp.Rational(v) for v in b])
    aug = mat_a.row_join(vec_b)
    r_a = int(mat_a.rank())
    r_aug = int(aug.rank())
    n_vars = mat_a.cols
    if r_a < r_aug:
        return {"rank_A": r_a, "rank_aug": r_aug, "solution_type": "none", "solution": None}
    if r_a == n_vars:
        sol = mat_a.LUsolve(vec_b)
        return {
            "rank_A": r_a,
            "rank_aug": r_aug,
            "solution_type": "unique",
            "solution": [float(v) for v in sol],
        }
    return {"rank_A": r_a, "rank_aug": r_aug, "solution_type": "infinite", "solution": None}
```""",
}


def test_hygiene_zero_em_dashes_and_no_hardcoded_home() -> None:
    root = Path(__file__).resolve().parent.parent
    home_str = str(Path.home())
    for rel in [
        "src/caustic/layered_self_correct.py",
        "proofs/verify_layered_self_correct_theorems.py",
    ]:
        txt = (root / rel).read_text(encoding="utf-8")
        assert "\u2014" not in txt, f"U+2014 found in {rel}"
        assert home_str not in txt, f"Hardcoded home path in {rel}"


def test_ast_safety_guard_blocks_unsafe_code() -> None:
    assert audit_code_ast_safety("import math\ndef f(x): return math.sqrt(x)")["safe"] is True
    assert audit_code_ast_safety("import os\ndef f(): return os.listdir('.')")["safe"] is False
    assert audit_code_ast_safety("def f(): return eval('1+1')")["safe"] is False
    assert audit_code_ast_safety("def f(): return open('/etc/passwd').read()")["safe"] is False
    assert audit_code_ast_safety("def f(x): return ().__class__.__subclasses__()")["safe"] is False
    assert audit_code_ast_safety("def broken(: pass")["parse_ok"] is False


def test_all_10_pre_registered_tasks_pass_l4_reference_verification() -> None:
    assert len(DEFAULT_LAYERED_BENCHMARK_TASKS) == 10
    for task in DEFAULT_LAYERED_BENCHMARK_TASKS:
        tid = task["id"]
        res = verify_candidate_l4(REFERENCE_SOLUTIONS[tid], task, mean_phi4=0.95)
        assert res["verified"] is True, f"Reference failed on {tid}: {res['failures']}"
        assert res["lyapunov_v"] == 0.0
        assert res["passed_tests"] == res["total_tests"]


def test_lyapunov_energy_and_l3_control_modes() -> None:
    v_ok = compute_lyapunov_defect_energy(passed_tests=5, total_tests=5, clean_hygiene=True, mean_phi4=0.98)
    assert v_ok == 0.0

    # Overconfident Error strictly increases V over uncertain error at equal test failure
    v_uncertain = compute_lyapunov_defect_energy(passed_tests=2, total_tests=5, clean_hygiene=True, mean_phi4=0.60)
    v_overconf = compute_lyapunov_defect_energy(passed_tests=2, total_tests=5, clean_hygiene=True, mean_phi4=0.98)
    assert v_overconf > v_uncertain

    # Overconfident wrong draft -> DIVERGE_AND_CRITIQUE
    c_div = select_l3_control_action(
        v_curr=v_overconf,
        v_best_prev=1.5,
        round_idx=0,
        max_rounds=3,
        mean_phi4=0.96,
        mean_a_tau=1.05,
    )
    assert c_div["action"] == "DIVERGE_AND_CRITIQUE"
    assert c_div["phase"] == "diverge"

    # Strict descent at moderate uncertainty -> CRYSTALLIZE_AND_REPAIR
    c_cry = select_l3_control_action(
        v_curr=0.25,
        v_best_prev=0.75,
        round_idx=1,
        max_rounds=3,
        mean_phi4=0.72,
        mean_a_tau=1.6,
    )
    assert c_cry["action"] == "CRYSTALLIZE_AND_REPAIR"
    assert c_cry["accept_as_best"] is True

    # Budget exhausted with residual V > 0 -> ABSTAIN_DEFER
    c_abs = select_l3_control_action(
        v_curr=0.50,
        v_best_prev=0.40,
        round_idx=2,
        max_rounds=3,
        mean_phi4=0.90,
        mean_a_tau=1.1,
    )
    assert c_abs["action"] == "ABSTAIN_DEFER"
    assert c_abs["accept_as_best"] is False


def test_cross_family_gamma_zero_and_monotone_non_regression(tmp_path: Path) -> None:
    assert infer_model_lineage("zoe-brain:v1") == "google_gemma"
    assert infer_model_lineage("cand-qwen3-4b:latest") == "alibaba_qwen"

    # Same-family pair must fail closed
    with pytest.raises(ValueError, match="gamma_ID = 0"):
        run_layered_self_correction_benchmark(
            primary_model="zoe-brain:v1",
            peer_model="gemma4:e4b",
            tasks=DEFAULT_LAYERED_BENCHMARK_TASKS[:1],
        )

    # 3 tasks testing all 3 outcomes:
    #   Task 0 (sc01): Passes L0 on first pass (must NOT regress, b10 == 0)
    #   Task 1 (sc04): Fails L0 (uses // floor division on negatives -> overconfident error),
    #                  L2 peer critiques, L0 primary fixes on Round 1 (b01 primary_repaired_win!)
    #   Task 2 (sc09): Fails L0 and Round 1 (even attempts regression on Round 1!),
    #                  L2 peer rescues cleanly on Round 2 (b01 peer_rescued_win!)
    tasks = [
        DEFAULT_LAYERED_BENCHMARK_TASKS[0],
        DEFAULT_LAYERED_BENCHMARK_TASKS[3],
        DEFAULT_LAYERED_BENCHMARK_TASKS[8],
    ]

    def fake_query(model_tag: str, prompt: str, **kwargs):
        if "merge_intervals" in prompt:
            return {"content": REFERENCE_SOLUTIONS["sc01_merge_intervals"], "elapsed_s": 0.1, "optics": {"mean_phi4": 0.94, "mean_a_tau": 1.05}}
        if "eval_rpn" in prompt:
            if "Deterministic L4 Verifier failures" in prompt:
                return {"content": "- Use `int(a / b)` instead of `a // b` so negative division truncates toward zero.", "elapsed_s": 0.1, "optics": {"mean_phi4": 0.90, "mean_a_tau": 1.1}}
            if "Independent cross-family critique" in prompt:
                return {"content": REFERENCE_SOLUTIONS["sc04_eval_rpn_trunc_zero"], "elapsed_s": 0.1, "optics": {"mean_phi4": 0.93, "mean_a_tau": 1.05}}
            # Buggy L0 draft: uses // floor division
            buggy = """```python
def eval_rpn(tokens):
    stack = []
    for tok in tokens:
        if tok in {'+','-','*','/'}:
            b, a = stack.pop(), stack.pop()
            stack.append(a + b if tok=='+' else a - b if tok=='-' else a * b if tok=='*' else a // b)
        else:
            stack.append(int(tok))
    return stack[0]
```"""
            return {"content": buggy, "elapsed_s": 0.1, "optics": {"mean_phi4": 0.96, "mean_a_tau": 1.01}}
        if "crt_solve" in prompt:
            if "Deterministic L4 Verifier failures" in prompt:
                return {"content": "- Handle non-coprime moduli with gcd(m, n) consistency check.", "elapsed_s": 0.1, "optics": {"mean_phi4": 0.89, "mean_a_tau": 1.1}}
            if "Independent cross-family critique" in prompt:
                # Worse syntax-broken attempt (tests Halbwachs monotone non-regression!)
                return {"content": "```python\ndef crt_solve(:\n```", "elapsed_s": 0.1, "optics": {"mean_phi4": 0.91, "mean_a_tau": 1.1}}
            if "Another model family's best attempt" in prompt:
                return {"content": REFERENCE_SOLUTIONS["sc09_sympy_noncoprime_crt"], "elapsed_s": 0.1, "optics": {"mean_phi4": 0.94, "mean_a_tau": 1.04}}
            # Partial L0 draft (passes coprime only)
            partial = """```python
def crt_solve(remainders, moduli):
    M = 1
    for m in moduli: M *= m
    x = 0
    for r, m in zip(remainders, moduli):
        Mi = M // m
        x += r * Mi * pow(Mi, -1, m)
    return (x % M, M)
```"""
            return {"content": partial, "elapsed_s": 0.1, "optics": {"mean_phi4": 0.92, "mean_a_tau": 1.05}}
        raise AssertionError(f"Unexpected prompt: {prompt[:80]}")

    out_jsonl = tmp_path / "repairs.jsonl"
    out_rep = tmp_path / "report.json"
    res = run_layered_self_correction_benchmark(
        primary_model="zoe-brain:v1",
        peer_model="cand-qwen3-4b:latest",
        tasks=tasks,
        max_rounds=3,
        out_jsonl=out_jsonl,
        out_report=out_rep,
        query_fn=fake_query,
    )
    sm = res["summary"]
    assert res["contract"] == LAYERED_SELF_CORRECT_CONTRACT
    assert res["gamma_id_independent"] is True
    assert sm["l0_verified_count"] == 1
    assert sm["layered_verified_count"] == 3
    assert sm["mcnemar_b01_repaired"] == 2
    assert sm["mcnemar_b10_regressed"] == 0
    assert sm["primary_repaired_wins"] == 1
    assert sm["peer_rescued_wins"] == 1
    assert sm["overconfident_l0_errors"] == 2
    assert sm["monotone_non_regression_all_ok"] is True
    assert sm["mean_lyapunov_v_final"] == 0.0
    assert res["dataset_validation"]["ok"] is True
    assert res["dataset_validation"]["pair_count"] == 3
    assert out_rep.is_file()
    # Verify Task 2 rejected the syntax-broken Round-1 regression!
    ep2 = res["episodes"][2]
    assert ep2["steps"][1]["accepted_strict_descent"] is False
    assert ep2["monotone_best_trace"][1] == ep2["monotone_best_trace"][0]


def test_cli_self_correct_tasks_and_sympy_proofs(capsys) -> None:
    rc_t = cli_main(["self-correct", "tasks", "--json"])
    assert rc_t == 0
    data = json.loads(capsys.readouterr().out)
    assert data["n_tasks"] == 10

    proof_script = Path(__file__).resolve().parent.parent / "proofs" / "verify_layered_self_correct_theorems.py"
    proc = subprocess.run([sys.executable, str(proof_script), "--json"], capture_output=True, text=True, check=True)
    pr = json.loads(proc.stdout)
    assert pr["all_proved"] is True
    assert pr["n_proved"] == 5
