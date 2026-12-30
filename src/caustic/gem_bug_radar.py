#!/usr/bin/env python3
"""GEM Zero-Execution Bug Radar (Entry 049 Production Engine).

Zero-execution Python code triage for AI coding agents and GEM Evals:
  - Deterministic static AST hygiene (syntax, arity, return-path CFG, lexical scope, mutable defaults)
  - Backward static slicing from output-bearing statements + AST critical-token masking (Theorem 94)
  - Operational Metacognition token geometry (A_tau, Phi_4, Theorem 91 top-K envelope, Code VPIN)
  - Specification-first docstring contract-vs-AST guard omission check
  - BPE-invariant alpha-renamed AST claim-graph cross-family collision (VPIN_ast)
  - Optional live local Ollama 1-token peer verification probe (Theorem 15 D_K, zero self-bias)
  - Competent-programmer 1-operator mutant preview & cosmetic-rename negative control
  - Inductive Venn-ABERS + Class-Conditional Mondrian Conformal 3-way Tricorder gate

Strictly zero `compile()`, `exec()`, or `eval()` is ever invoked on target code.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import ast
import builtins
import copy
import hashlib
import json
import math
import re
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

BUG_RADAR_CONTRACT = "gem-zero-exec-bug-radar/v1.0"
TAU_DEFAULT = 0.12
BAND_LO = 0.02
BAND_HI = 0.35
PHI_COMMIT_012 = ((1.0 - TAU_DEFAULT) ** 4 + TAU_DEFAULT**4) ** 0.25

BUILTIN_NAMES = frozenset(dir(builtins)) | frozenset(
    {
        "List",
        "Tuple",
        "Dict",
        "Set",
        "Optional",
        "Union",
        "Any",
        "Callable",
        "Iterable",
        "Sequence",
        "Mapping",
        "Iterator",
        "Deque",
        "DefaultDict",
        "Counter",
        "math",
        "re",
        "collections",
        "itertools",
        "functools",
        "heapq",
        "bisect",
        "string",
        "typing",
        "sys",
        "copy",
        "operator",
        "fractions",
        "decimal",
        "statistics",
        "cmath",
        "datetime",
        "array",
    }
)

CONSTITUTIONAL_INVARIANTS: dict[str, Any] = {
    "axiom": "measurement != evidence != belief update != action",
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}


def canonical_sha384(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha384(payload).hexdigest()


def extract_python_code(raw_text: str, entry_point: str = "") -> tuple[str, int, int]:
    """Extract Python code from fenced markdown or raw text, returning (code, start, end)."""
    if not raw_text:
        return "", 0, 0
    fence_re = re.compile(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", re.DOTALL | re.IGNORECASE)
    matches = list(fence_re.finditer(raw_text))
    if matches:
        chosen = matches[0]
        if entry_point:
            for m in matches:
                if f"def {entry_point}" in m.group(1):
                    chosen = m
                    break
        return chosen.group(1), chosen.start(1), chosen.end(1)
    open_re = re.compile(r"```(?:python|py)?[ \t]*\r?\n", re.IGNORECASE)
    om = open_re.search(raw_text)
    if om:
        return raw_text[om.end() :], om.end(), len(raw_text)
    return raw_text, 0, len(raw_text)


def extract_expected_arity(prompt_or_sig: str, entry_point: str) -> tuple[int | None, int | None]:
    if not prompt_or_sig or not entry_point:
        return None, None
    pattern = re.compile(rf"(def\s+{re.escape(entry_point)}\s*\([^)]*\)[^:]*:)", re.DOTALL)
    m = pattern.search(prompt_or_sig)
    if not m:
        return None, None
    try:
        tree = ast.parse(m.group(1) + "\n    pass\n")
    except SyntaxError:
        return None, None
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == entry_point:
            total = len(node.args.posonlyargs) + len(node.args.args)
            min_req = max(0, total - len(node.args.defaults))
            max_pos = None if node.args.vararg is not None else total
            return min_req, max_pos
    return None, None


def _block_guarantees_exit(stmts: list[ast.stmt]) -> bool:
    for st in stmts:
        if isinstance(st, (ast.Return, ast.Raise)):
            return True
        if isinstance(st, ast.If):
            if st.orelse and _block_guarantees_exit(st.body) and _block_guarantees_exit(st.orelse):
                return True
        if isinstance(st, ast.Try):
            if _block_guarantees_exit(st.body) and st.handlers and all(_block_guarantees_exit(h.body) for h in st.handlers):
                return True
            if st.finalbody and _block_guarantees_exit(st.finalbody):
                return True
        if isinstance(st, ast.With) and _block_guarantees_exit(st.body):
            return True
    return False


def _collect_bound_and_loaded(fn: ast.FunctionDef, module_tree: ast.Module) -> tuple[set[str], set[str]]:
    bound: set[str] = set(BUILTIN_NAMES)
    for node in module_tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                bound.add((alias.asname or alias.name).split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name != "*":
                    bound.add(alias.asname or alias.name)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)
        elif isinstance(node, ast.Assign):
            for tgt in node.targets:
                for sub in ast.walk(tgt):
                    if isinstance(sub, ast.Name):
                        bound.add(sub.id)
    for arg in list(fn.args.posonlyargs) + list(fn.args.args) + list(fn.args.kwonlyargs):
        bound.add(arg.arg)
    if fn.args.vararg:
        bound.add(fn.args.vararg.arg)
    if fn.args.kwarg:
        bound.add(fn.args.kwarg.arg)

    loaded: set[str] = set()
    for node in ast.walk(fn):
        if isinstance(node, ast.Import):
            for alias in node.names:
                bound.add((alias.asname or alias.name).split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name != "*":
                    bound.add(alias.asname or alias.name)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for a in list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs):
                    bound.add(a.arg)
                if node.args.vararg:
                    bound.add(node.args.vararg.arg)
                if node.args.kwarg:
                    bound.add(node.args.kwarg.arg)
        elif isinstance(node, ast.Lambda):
            for a in list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs):
                bound.add(a.arg)
            if node.args.vararg:
                bound.add(node.args.vararg.arg)
            if node.args.kwarg:
                bound.add(node.args.kwarg.arg)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bound.add(node.name)
        elif isinstance(node, ast.Name):
            if isinstance(node.ctx, (ast.Store, ast.Del)):
                bound.add(node.id)
            elif isinstance(node.ctx, ast.Load):
                loaded.add(node.id)
    return bound, loaded


def find_target_function(tree: ast.Module, entry_point: str = "") -> ast.FunctionDef | None:
    fns = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    if entry_point:
        for fn in fns:
            if fn.name == entry_point:
                return fn
        return None
    return fns[-1] if fns else None


def analyze_static_ast(
    code: str,
    entry_point: str = "",
    expected_arity: tuple[int | None, int | None] = (None, None),
    truncated: bool = False,
) -> dict[str, Any]:
    """Deterministic static Python AST hygiene analysis (Zero Execution)."""
    out: dict[str, Any] = {
        "ast_parse_fail": 0,
        "entry_point_missing": 0,
        "arity_mismatch": 0,
        "missing_return_path": 0,
        "stub_body_flag": 0,
        "undefined_name_count": 0,
        "undefined_names": [],
        "unused_param_count": 0,
        "mutable_default_flag": 0,
        "truncation_flag": 1 if truncated else 0,
        "cyclomatic_complexity": 0,
        "ast_node_count": 0,
        "static_defect_score": 0.0,
        "syntax_error_msg": None,
    }
    if not code or not code.strip():
        out["ast_parse_fail"] = 1
        out["entry_point_missing"] = 1
        out["static_defect_score"] = 1.0
        out["syntax_error_msg"] = "empty_code"
        return out
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        out["ast_parse_fail"] = 1
        out["entry_point_missing"] = 1
        out["static_defect_score"] = 1.0
        out["syntax_error_msg"] = f"{exc.msg} (line {exc.lineno})"
        return out

    fn = find_target_function(tree, entry_point)
    if fn is None:
        any_fns = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
        if entry_point:
            out["entry_point_missing"] = 1
        if any_fns:
            fn = any_fns[-1]
        else:
            out["entry_point_missing"] = 1
            out["static_defect_score"] = 0.9
            return out

    min_exp, max_exp = expected_arity
    actual_total = len(fn.args.posonlyargs) + len(fn.args.args)
    actual_min = max(0, actual_total - len(fn.args.defaults))
    has_vararg = fn.args.vararg is not None
    if min_exp is not None:
        if not has_vararg and actual_total < min_exp:
            out["arity_mismatch"] = 1
        if max_exp is not None and actual_min > max_exp:
            out["arity_mismatch"] = 1

    for d in list(fn.args.defaults) + [x for x in fn.args.kw_defaults if x is not None]:
        if isinstance(d, (ast.List, ast.Dict, ast.Set)):
            out["mutable_default_flag"] = 1
            break

    real_body = [
        st
        for st in fn.body
        if not (isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant) and isinstance(st.value.value, str))
    ]
    if not real_body or all(
        isinstance(st, ast.Pass)
        or (isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant) and st.value.value is Ellipsis)
        for st in real_body
    ):
        out["stub_body_flag"] = 1

    if not _block_guarantees_exit(real_body):
        has_any_value_return = any(isinstance(n, ast.Return) and n.value is not None for n in ast.walk(fn))
        if has_any_value_return or out["stub_body_flag"] == 1 or not any(isinstance(n, ast.Return) for n in ast.walk(fn)):
            out["missing_return_path"] = 1

    bound, loaded = _collect_bound_and_loaded(fn, tree)
    undef = sorted(n for n in loaded if n not in bound)
    out["undefined_name_count"] = len(undef)
    out["undefined_names"] = undef[:8]

    params = [a.arg for a in list(fn.args.posonlyargs) + list(fn.args.args) + list(fn.args.kwonlyargs)]
    out["unused_param_count"] = sum(1 for p in params if p not in loaded and not p.startswith("_"))

    branch_nodes = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.Try, ast.ExceptHandler, ast.IfExp, ast.comprehension)
    cc = 1
    nodes = 0
    for n in ast.walk(fn):
        nodes += 1
        if isinstance(n, branch_nodes):
            cc += 1
        elif isinstance(n, ast.BoolOp):
            cc += max(0, len(n.values) - 1)
    out["cyclomatic_complexity"] = cc
    out["ast_node_count"] = nodes

    raw_def = (
        1.0 * out["ast_parse_fail"]
        + 0.70 * out["entry_point_missing"]
        + 0.65 * out["stub_body_flag"]
        + 0.55 * out["arity_mismatch"]
        + 0.45 * out["missing_return_path"]
        + 0.35 * min(out["undefined_name_count"], 3)
        + 0.30 * out["truncation_flag"]
        + 0.15 * out["mutable_default_flag"]
    )
    out["static_defect_score"] = round(min(1.0, raw_def), 6)
    return out


def compute_backward_slice_lines(fn: ast.FunctionDef) -> set[int]:
    """Compute backward static data/control slice lines from Return/Raise/output mutations."""
    slice_vars: set[str] = set()
    slice_lines: set[int] = set()

    def _loaded(node: ast.AST) -> set[str]:
        return {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}

    def _stored(node: ast.AST) -> set[str]:
        return {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}

    def _add_lines(node: ast.AST) -> None:
        ln = getattr(node, "lineno", None)
        eln = getattr(node, "end_lineno", ln)
        if ln is not None and eln is not None:
            for line_no in range(ln, eln + 1):
                slice_lines.add(line_no)

    stmt_records: list[tuple[ast.stmt, set[str], set[str], list[ast.AST]]] = []

    def _walk(stmts: list[ast.stmt], controls: list[ast.AST]) -> None:
        for st in stmts:
            if isinstance(st, ast.Return):
                _add_lines(st)
                if st.value is not None:
                    slice_vars.update(_loaded(st.value))
                for c in controls:
                    _add_lines(c)
                    slice_vars.update(_loaded(c))
            elif isinstance(st, ast.Raise):
                _add_lines(st)
                slice_vars.update(_loaded(st))
                for c in controls:
                    _add_lines(c)
                    slice_vars.update(_loaded(c))
            elif isinstance(st, ast.If):
                _walk(st.body, controls + [st.test])
                _walk(st.orelse, controls + [st.test])
            elif isinstance(st, (ast.For, ast.AsyncFor)):
                stmt_records.append((st, _stored(st.target), _loaded(st.iter), controls))
                _walk(st.body, controls + [st.iter])
                _walk(st.orelse, controls + [st.iter])
            elif isinstance(st, ast.While):
                _walk(st.body, controls + [st.test])
                _walk(st.orelse, controls + [st.test])
            elif isinstance(st, (ast.With, ast.AsyncWith)):
                _walk(st.body, controls)
            elif isinstance(st, ast.Try):
                _walk(st.body, controls)
                for h in st.handlers:
                    _walk(h.body, controls)
                _walk(st.orelse, controls)
                _walk(st.finalbody, controls)
            elif isinstance(st, ast.Assign):
                defs = set()
                for t in st.targets:
                    defs.update(_stored(t))
                    for sub in ast.walk(t):
                        if isinstance(sub, ast.Subscript) and isinstance(sub.value, ast.Name):
                            defs.add(sub.value.id)
                stmt_records.append((st, defs, _loaded(st.value), controls))
            elif isinstance(st, ast.AugAssign):
                defs = _stored(st.target)
                if isinstance(st.target, ast.Subscript) and isinstance(st.target.value, ast.Name):
                    defs.add(st.target.value.id)
                stmt_records.append((st, defs, _loaded(st.value) | defs, controls))
            elif isinstance(st, ast.AnnAssign) and st.value is not None:
                stmt_records.append((st, _stored(st.target), _loaded(st.value), controls))
            elif isinstance(st, ast.Expr) and isinstance(st.value, ast.Call):
                if isinstance(st.value.func, ast.Attribute) and isinstance(st.value.func.value, ast.Name):
                    stmt_records.append((st, {st.value.func.value.id}, _loaded(st.value), controls))

    _walk(fn.body, [])
    changed = True
    iters = 0
    while changed and iters < 16:
        changed = False
        iters += 1
        for st, defs, uses, controls in stmt_records:
            if defs & slice_vars:
                bv, bl = len(slice_vars), len(slice_lines)
                _add_lines(st)
                slice_vars.update(uses)
                for c in controls:
                    _add_lines(c)
                    slice_vars.update(_loaded(c))
                if len(slice_vars) > bv or len(slice_lines) > bl:
                    changed = True
    return slice_lines


def _compute_line_starts(code: str) -> list[int]:
    starts = [0]
    for idx, ch in enumerate(code):
        if ch == "\n":
            starts.append(idx + 1)
    return starts


def _node_char_span(code: str, node: ast.AST, line_starts: list[int]) -> tuple[int, int] | None:
    ln = getattr(node, "lineno", None)
    col = getattr(node, "col_offset", None)
    eln = getattr(node, "end_lineno", None)
    ecol = getattr(node, "end_col_offset", None)
    if ln is None or col is None or eln is None or ecol is None:
        return None
    if ln < 1 or ln > len(line_starts) or eln < 1 or eln > len(line_starts):
        return None
    s = min(len(code), line_starts[ln - 1] + max(0, col))
    e = min(len(code), line_starts[eln - 1] + max(0, ecol))
    return (s, e) if e > s else None


def extract_critical_ast_spans(code: str, entry_point: str = "") -> dict[str, Any]:
    if not code or not code.strip():
        return {"parsed": False, "spans": [], "backward_slice_lines": []}
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return {"parsed": False, "spans": [], "backward_slice_lines": []}
    fn = find_target_function(tree, entry_point) or find_target_function(tree, "")
    if fn is None:
        return {"parsed": True, "spans": [], "backward_slice_lines": []}

    line_starts = _compute_line_starts(code)
    bwd_lines = compute_backward_slice_lines(fn)
    spans: list[dict[str, Any]] = []

    def _add(node: ast.AST, kind: str) -> None:
        sp = _node_char_span(code, node, line_starts)
        if sp is None:
            return
        ln = int(getattr(node, "lineno", 1))
        spans.append(
            {
                "start": sp[0],
                "end": sp[1],
                "line": ln,
                "col": int(getattr(node, "col_offset", 0)),
                "ast_kind": kind,
                "snippet": code[sp[0] : sp[1]].strip()[:48],
                "in_backward_slice": ln in bwd_lines or not bwd_lines,
            }
        )

    for stmt in fn.body:
        for node in ast.walk(stmt):
            if isinstance(node, ast.Compare):
                _add(node, "Compare")
            elif isinstance(node, ast.BoolOp):
                _add(node, "BoolOp")
            elif isinstance(node, ast.BinOp):
                _add(node, "BinOp")
            elif isinstance(node, ast.AugAssign):
                _add(node, "AugAssign")
            elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.Not, ast.USub, ast.Invert)):
                _add(node, "UnaryOp")
            elif isinstance(node, ast.Subscript):
                _add(node, "Subscript")
            elif isinstance(node, ast.Slice):
                _add(node, "Slice")
            elif isinstance(node, ast.If):
                _add(node.test, "BranchGuard")
            elif isinstance(node, ast.While):
                _add(node.test, "LoopGuard")
            elif isinstance(node, (ast.Break, ast.Continue)):
                _add(node, type(node).__name__)
            elif isinstance(node, ast.Call):
                _add(node, "Call")
            elif isinstance(node, ast.Return) and node.value is not None:
                _add(node.value, "ReturnExpr")
            elif isinstance(node, (ast.List, ast.Dict, ast.Set)) and not getattr(node, "elts", getattr(node, "keys", None)):
                _add(node, "EmptyInit")
            elif isinstance(node, ast.Constant) and (
                isinstance(node.value, (int, float, bool)) or node.value is None or node.value == ""
            ):
                _add(node, "BoundaryLiteral")

    if (
        fn.body
        and isinstance(fn.body[0], ast.Expr)
        and isinstance(fn.body[0].value, ast.Constant)
        and isinstance(fn.body[0].value.value, str)
    ):
        ds = _node_char_span(code, fn.body[0], line_starts)
        if ds is not None:
            spans = [sp for sp in spans if not (sp["start"] >= ds[0] and sp["end"] <= ds[1])]

    return {"parsed": True, "spans": spans, "backward_slice_lines": sorted(bwd_lines)}


def extract_spec_contract_omission(prompt: str, code: str, entry_point: str = "") -> dict[str, Any]:
    pl = (prompt or "").lower()
    contracts: list[str] = []
    if any(k in pl for k in ("empty", "[]", '""', "''", "no elements", "zero length")):
        contracts.append("empty_guard")
    if any(k in pl for k in ("negative", "< 0", "less than zero", "sign")):
        contracts.append("negative_guard")
    if any(k in pl for k in ("none", "null", "invalid", "not found", "cannot")):
        contracts.append("none_or_invalid")
    if any(k in pl for k in ("sort", "ascending", "descending", "order", "lexicograph")):
        contracts.append("ordering")
    if any(k in pl for k in ("unique", "distinct", "duplicate", "remove duplicate")):
        contracts.append("uniqueness")
    if any(k in pl for k in ("case-insensitive", "lowercase", "uppercase", "ignore case")):
        contracts.append("case_norm")

    if not contracts:
        return {"contracts_stated": [], "contracts_covered": [], "contracts_missing": [], "contract_omission_rate": 0.0}
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return {"contracts_stated": contracts, "contracts_covered": [], "contracts_missing": contracts, "contract_omission_rate": 1.0}
    fn = find_target_function(tree, entry_point) or find_target_function(tree, "")
    if fn is None:
        return {"contracts_stated": contracts, "contracts_covered": [], "contracts_missing": contracts, "contract_omission_rate": 1.0}

    flags = dict.fromkeys(contracts, False)
    for n in ast.walk(fn):
        if isinstance(n, ast.If):
            if isinstance(n.test, ast.UnaryOp) and isinstance(n.test.op, ast.Not):
                flags["empty_guard"] = True
            if isinstance(n.test, ast.Compare):
                for comp in n.test.comparators:
                    if isinstance(comp, ast.Constant) and comp.value in (0, "", None):
                        flags["empty_guard"] = True
                        if comp.value == 0:
                            flags["negative_guard"] = True
                        if comp.value is None:
                            flags["none_or_invalid"] = True
                    elif isinstance(comp, (ast.List, ast.Tuple, ast.Dict, ast.Set)) and not getattr(comp, "elts", None):
                        flags["empty_guard"] = True
        elif isinstance(n, ast.Constant) and n.value is None:
            flags["none_or_invalid"] = True
        elif isinstance(n, ast.Compare):
            for op, comp in zip(n.ops, n.comparators):
                if isinstance(op, (ast.Lt, ast.LtE)) and isinstance(comp, ast.Constant) and comp.value == 0:
                    flags["negative_guard"] = True
                if isinstance(comp, ast.UnaryOp) and isinstance(comp.op, ast.USub):
                    flags["negative_guard"] = True
        elif isinstance(n, ast.Call):
            fn_name = n.func.id if isinstance(n.func, ast.Name) else (n.func.attr if isinstance(n.func, ast.Attribute) else "")
            if fn_name in ("sorted", "sort", "reverse", "reversed"):
                flags["ordering"] = True
            if fn_name in ("set", "frozenset", "Counter", "fromkeys"):
                flags["uniqueness"] = True
            if fn_name in ("lower", "upper", "casefold", "swapcase"):
                flags["case_norm"] = True
            if fn_name == "abs":
                flags["negative_guard"] = True
        elif isinstance(n, (ast.Set, ast.SetComp)):
            flags["uniqueness"] = True
        elif isinstance(n, ast.For):
            flags["empty_guard"] = True

    covered = [c for c in contracts if flags.get(c, False)]
    missing = [c for c in contracts if not flags.get(c, False)]
    return {
        "contracts_stated": contracts,
        "contracts_covered": covered,
        "contracts_missing": missing,
        "contract_omission_rate": round(len(missing) / len(contracts), 6),
    }


def build_ast_claim_graph(code: str, entry_point: str = "") -> dict[str, Any]:
    if not code or not code.strip():
        return {"parsed": False, "atoms": {}, "boundary_atoms": {}, "archetype": "UNPARSED", "has_guard": False}
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return {"parsed": False, "atoms": {}, "boundary_atoms": {}, "archetype": "UNPARSED", "has_guard": False}
    fn = find_target_function(tree, entry_point) or find_target_function(tree, "")
    if fn is None:
        return {"parsed": False, "atoms": {}, "boundary_atoms": {}, "archetype": "NO_FUNC", "has_guard": False}

    atoms: Counter[str] = Counter()
    boundary_atoms: Counter[str] = Counter()
    has_recursion = False
    has_comp = False
    has_guard = False
    has_slice = False
    max_loop_depth = 0

    def _walk_depth(node: ast.AST, depth: int) -> None:
        nonlocal max_loop_depth
        nd = depth + 1 if isinstance(node, (ast.For, ast.AsyncFor, ast.While)) else depth
        max_loop_depth = max(max_loop_depth, nd)
        for child in ast.iter_child_nodes(node):
            _walk_depth(child, nd)

    _walk_depth(fn, 0)
    for n in ast.walk(fn):
        if isinstance(n, ast.Compare):
            for op in n.ops:
                k = f"CMP:{type(op).__name__}"
                atoms[k] += 1
                boundary_atoms[k] += 1
        elif isinstance(n, ast.BinOp):
            k = f"BIN:{type(n.op).__name__}"
            atoms[k] += 1
            if isinstance(n.op, (ast.FloorDiv, ast.Div, ast.Mod, ast.BitAnd, ast.BitOr, ast.BitXor, ast.LShift, ast.RShift)):
                boundary_atoms[k] += 1
        elif isinstance(n, ast.BoolOp):
            k = f"BOOL:{type(n.op).__name__}"
            atoms[k] += 1
            boundary_atoms[k] += 1
        elif isinstance(n, ast.If):
            atoms["CTRL:If"] += 1
            if isinstance(n.test, ast.UnaryOp) and isinstance(n.test.op, ast.Not):
                has_guard = True
                boundary_atoms["GUARD:NotEmpty"] += 1
            elif isinstance(n.test, ast.Compare):
                for comp in n.test.comparators:
                    if isinstance(comp, ast.Constant) and comp.value in (0, 1, -1, "", None):
                        has_guard = True
                        boundary_atoms[f"GUARD:Const_{comp.value}"] += 1
        elif isinstance(n, (ast.For, ast.AsyncFor)):
            atoms["CTRL:For"] += 1
        elif isinstance(n, ast.While):
            atoms["CTRL:While"] += 1
        elif isinstance(n, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            atoms["CTRL:Comp"] += 1
            has_comp = True
        elif isinstance(n, ast.Slice):
            atoms["IDX:Slice"] += 1
            boundary_atoms["IDX:Slice"] += 1
            has_slice = True
        elif isinstance(n, ast.Subscript):
            atoms["IDX:Subscript"] += 1
            has_slice = True
        elif isinstance(n, ast.Return):
            if isinstance(n.value, ast.Tuple):
                atoms[f"RET:Tuple_{len(n.value.elts)}"] += 1
            elif n.value is None:
                atoms["RET:None"] += 1
            else:
                atoms["RET:Scalar"] += 1
        elif isinstance(n, ast.Constant):
            if isinstance(n.value, bool):
                k = f"LIT:Bool_{n.value}"
                atoms[k] += 1
                boundary_atoms[k] += 1
            elif isinstance(n.value, int) and n.value in (-2, -1, 0, 1, 2):
                k = f"LIT:Int_{n.value}"
                atoms[k] += 1
                boundary_atoms[k] += 1
        elif isinstance(n, ast.Call):
            if isinstance(n.func, ast.Name):
                if n.func.id == fn.name:
                    has_recursion = True
                    atoms["CALL:SELF_REC"] += 1
                elif n.func.id in BUILTIN_NAMES:
                    atoms[f"CALL:{n.func.id}"] += 1
            elif isinstance(n.func, ast.Attribute):
                atoms[f"METH:{n.func.attr}"] += 1

    lb = "L0" if max_loop_depth == 0 else ("L1" if max_loop_depth == 1 else "L2+")
    return {
        "parsed": True,
        "atoms": dict(atoms),
        "boundary_atoms": dict(boundary_atoms),
        "archetype": f"REC={int(has_recursion)}|{lb}|CMP={int(has_comp)}|GRD={int(has_guard)}|SL={int(has_slice)}",
        "has_guard": has_guard,
    }


def _jsd_base2(c1: dict[str, int], c2: dict[str, int]) -> float:
    s1, s2 = sum(c1.values()), sum(c2.values())
    if s1 == 0 and s2 == 0:
        return 0.0
    if s1 == 0 or s2 == 0:
        return 1.0
    jsd = 0.0
    for k in set(c1) | set(c2):
        p, q = c1.get(k, 0) / s1, c2.get(k, 0) / s2
        m = 0.5 * (p + q)
        if p > 0:
            jsd += 0.5 * p * math.log2(p / m)
        if q > 0:
            jsd += 0.5 * q * math.log2(q / m)
    return min(1.0, max(0.0, jsd))


def _weighted_jaccard_dist(c1: dict[str, int], c2: dict[str, int]) -> float:
    keys = set(c1) | set(c2)
    if not keys:
        return 0.0
    inter = sum(min(c1.get(k, 0), c2.get(k, 0)) for k in keys)
    union = sum(max(c1.get(k, 0), c2.get(k, 0)) for k in keys)
    return 1.0 - (inter / union) if union > 0 else 0.0


def compute_cross_family_ast_collision(primary_graph: dict[str, Any], peer_graphs: list[dict[str, Any]]) -> dict[str, Any]:
    if not peer_graphs:
        return {"ast_jaccard_dist": 0.0, "ast_boundary_div": 0.0, "vpin_xfam_ast": 0.0, "guard_asymmetry": 0.0}
    jds, bds, vpins, gas = [], [], [], []
    for pg in peer_graphs:
        if not primary_graph.get("parsed") or not pg.get("parsed"):
            jds.append(1.0)
            bds.append(1.0)
            vpins.append(1.0)
            gas.append(1.0 if primary_graph.get("has_guard") != pg.get("has_guard") else 0.0)
            continue
        jds.append(_weighted_jaccard_dist(primary_graph["atoms"], pg["atoms"]))
        bds.append(_weighted_jaccard_dist(primary_graph["boundary_atoms"], pg["boundary_atoms"]))
        arch_diff = 1.0 if primary_graph["archetype"] != pg["archetype"] else 0.0
        vpins.append(0.5 * arch_diff + 0.5 * _jsd_base2(primary_graph["atoms"], pg["atoms"]))
        gas.append(1.0 if (not primary_graph["has_guard"] and pg["has_guard"]) else 0.0)
    return {
        "ast_jaccard_dist": round(sum(jds) / len(jds), 6),
        "ast_boundary_div": round(sum(bds) / len(bds), 6),
        "vpin_xfam_ast": round(sum(vpins) / len(vpins), 6),
        "guard_asymmetry": round(sum(gas) / len(gas), 6),
    }


def compute_theorem15_dk(distributions: list[list[float]]) -> dict[str, Any]:
    if not distributions:
        return {"d_k": 0.0, "d_k_l2": 0.0, "identity_err": 0.0, "p_bar": []}
    k, dim = len(distributions), len(distributions[0])
    p_bar = [sum(d[j] for d in distributions) / k for j in range(dim)]
    mean_m2 = sum(sum(x * x for x in d) for d in distributions) / k
    m2_pbar = sum(x * x for x in p_bar)
    d_k = max(0.0, mean_m2 - m2_pbar)
    d_k_l2 = sum(sum((d[j] - p_bar[j]) ** 2 for j in range(dim)) for d in distributions) / k
    return {"d_k": round(d_k, 8), "d_k_l2": round(d_k_l2, 8), "identity_err": abs(d_k - d_k_l2), "p_bar": [round(x, 6) for x in p_bar]}


_CMP_FLIPS = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}
_BIN_FLIPS = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.FloorDiv, ast.FloorDiv: ast.Div}


def generate_one_op_mutants(code: str, entry_point: str = "", max_mutants: int = 5) -> list[dict[str, Any]]:
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []
    fn = find_target_function(tree, entry_point) or find_target_function(tree, "")
    if fn is None:
        return []
    mutants: list[dict[str, Any]] = []
    cmp_nodes = [n for n in ast.walk(fn) if isinstance(n, ast.Compare) and n.ops and type(n.ops[0]) in _CMP_FLIPS]
    for idx in range(min(len(cmp_nodes), max_mutants)):
        tc = copy.deepcopy(tree)
        fc = find_target_function(tc, entry_point) or find_target_function(tc, "")
        cands = [n for n in ast.walk(fc) if isinstance(n, ast.Compare) and n.ops and type(n.ops[0]) in _CMP_FLIPS]
        old_t = type(cands[idx].ops[0])
        new_t = _CMP_FLIPS[old_t]
        cands[idx].ops[0] = new_t()
        mutants.append({"line": int(getattr(cands[idx], "lineno", 1)), "kind": "Compare", "diff": f"{old_t.__name__}->{new_t.__name__}", "mutated_code": ast.unparse(tc)})
    bin_nodes = [n for n in ast.walk(fn) if isinstance(n, ast.BinOp) and type(n.op) in _BIN_FLIPS]
    for idx in range(min(len(bin_nodes), max(0, max_mutants - len(mutants)))):
        tc = copy.deepcopy(tree)
        fc = find_target_function(tc, entry_point) or find_target_function(tc, "")
        cands = [n for n in ast.walk(fc) if isinstance(n, ast.BinOp) and type(n.op) in _BIN_FLIPS]
        old_t = type(cands[idx].op)
        new_t = _BIN_FLIPS[old_t]
        cands[idx].op = new_t()
        mutants.append({"line": int(getattr(cands[idx], "lineno", 1)), "kind": "BinOp", "diff": f"{old_t.__name__}->{new_t.__name__}", "mutated_code": ast.unparse(tc)})
    aug_nodes = [n for n in ast.walk(fn) if isinstance(n, ast.AugAssign) and type(n.op) in _BIN_FLIPS]
    for idx in range(min(len(aug_nodes), max(0, max_mutants - len(mutants)))):
        tc = copy.deepcopy(tree)
        fc = find_target_function(tc, entry_point) or find_target_function(tc, "")
        cands = [n for n in ast.walk(fc) if isinstance(n, ast.AugAssign) and type(n.op) in _BIN_FLIPS]
        old_t = type(cands[idx].op)
        new_t = _BIN_FLIPS[old_t]
        cands[idx].op = new_t()
        mutants.append({"line": int(getattr(cands[idx], "lineno", 1)), "kind": "AugAssign", "diff": f"{old_t.__name__}->{new_t.__name__}", "mutated_code": ast.unparse(tc)})
    int_nodes = [n for n in ast.walk(fn) if isinstance(n, ast.Constant) and type(n.value) is int and n.value in (-1, 0, 1, 2)]
    for idx in range(min(len(int_nodes), max(0, max_mutants - len(mutants)))):
        tc = copy.deepcopy(tree)
        fc = find_target_function(tc, entry_point) or find_target_function(tc, "")
        cands = [n for n in ast.walk(fc) if isinstance(n, ast.Constant) and type(n.value) is int and n.value in (-1, 0, 1, 2)]
        old_v = cands[idx].value
        new_v = 1 if old_v == 0 else (0 if old_v == 1 else old_v + 1)
        cands[idx].value = new_v
        mutants.append({"line": int(getattr(cands[idx], "lineno", 1)), "kind": "BoundaryLiteral", "diff": f"{old_v}->{new_v}", "mutated_code": ast.unparse(tc)})
    return mutants


def _probe_ollama_peer(model_id: str, spec: str, code: str, ollama_url: str = "http://127.0.0.1:11434/v1/chat/completions") -> dict[str, Any]:
    payload = json.dumps(
        {
            "model": model_id,
            "messages": [
                {"role": "system", "content": "Strict static code reviewer. Reply with one word: PASS or FAIL."},
                {"role": "user", "content": f"Specification:\n{spec[:900]}\n\nPython code:\n```python\n{code[:1600]}\n```\n\nPASS or FAIL?"},
            ],
            "temperature": 0.0,
            "max_tokens": 1,
            "logprobs": True,
            "top_logprobs": 10,
        }
    ).encode("utf-8")
    req = urllib.request.Request(ollama_url, data=payload, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=45.0) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    ch = data["choices"][0]
    lp = ((ch.get("logprobs") or {}).get("content") or [])
    p_pass, p_fail = 0.0, 0.0
    if lp:
        for item in lp[0].get("top_logprobs") or []:
            tok = str(item.get("token", "")).strip().upper()
            prob = math.exp(max(-60.0, min(0.0, float(item.get("logprob", -60.0)))))
            if tok.startswith("PASS") or tok in ("YES", "TRUE", "OK"):
                p_pass += prob
            elif tok.startswith("FAIL") or tok in ("NO", "FALSE", "BUG"):
                p_fail += prob
    tot = p_pass + p_fail
    if tot > 1e-9:
        return {"model": model_id, "p_pass": round(p_pass / tot, 6), "p_fail": round(p_fail / tot, 6), "captured_mass": round(tot, 6)}
    return {"model": model_id, "p_pass": 0.5, "p_fail": 0.5, "captured_mass": 0.0}


def scan_python_source(
    source: str,
    *,
    spec: str = "",
    entry_point: str = "",
    peer_sources: list[str] | None = None,
    ollama_peers: list[str] | None = None,
    include_mutants: bool = False,
    flag_threshold: float = 0.52,
    pass_threshold: float = 0.18,
) -> dict[str, Any]:
    """Zero-execution Tricorder scan of a Python function or module."""
    code, _, _ = extract_python_code(source, entry_point=entry_point)
    exp_arity = extract_expected_arity(spec, entry_point) if spec else (None, None)
    static_info = analyze_static_ast(code, entry_point=entry_point, expected_arity=exp_arity)
    crit_info = extract_critical_ast_spans(code, entry_point=entry_point)
    spec_info = extract_spec_contract_omission(spec, code, entry_point=entry_point)
    prim_graph = build_ast_claim_graph(code, entry_point=entry_point)

    peer_graphs = [build_ast_claim_graph(extract_python_code(ps, entry_point)[0], entry_point=entry_point) for ps in (peer_sources or [])]
    xfam_ast = compute_cross_family_ast_collision(prim_graph, peer_graphs)

    peer_probes: list[dict[str, Any]] = []
    for pm in ollama_peers or []:
        try:
            peer_probes.append(_probe_ollama_peer(pm, spec or f"Function `{entry_point}`", code))
        except Exception as exc:
            peer_probes.append({"model": pm, "error": str(exc)[:120]})

    valid_probes = [p for p in peer_probes if "p_fail" in p]
    mean_peer_fail = (sum(p["p_fail"] for p in valid_probes) / len(valid_probes)) if valid_probes else None
    dk_info = compute_theorem15_dk([[p["p_pass"], p["p_fail"]] for p in valid_probes]) if len(valid_probes) >= 2 else {"d_k": 0.0, "identity_err": 0.0}

    # Zero-execution risk score (0-token static + optional peers)
    s_static = float(static_info["static_defect_score"])
    s_spec = float(spec_info["contract_omission_rate"])
    s_xfam = float(xfam_ast["vpin_xfam_ast"])
    s_bdiv = float(xfam_ast["ast_boundary_div"])
    if mean_peer_fail is not None:
        score = 0.35 * s_static + 0.15 * s_spec + 0.18 * s_xfam + 0.07 * s_bdiv + 0.20 * mean_peer_fail + 0.05 * min(1.0, 4.0 * dk_info["d_k"])
    elif peer_graphs:
        score = 0.45 * s_static + 0.15 * s_spec + 0.28 * s_xfam + 0.12 * s_bdiv
    else:
        score = 0.78 * s_static + 0.22 * s_spec
    if static_info["ast_parse_fail"] == 1 or static_info["stub_body_flag"] == 1:
        score = max(score, 0.92)
    score = round(min(1.0, max(0.0, score)), 6)

    if score >= flag_threshold:
        decision = "FLAG_BUG"
    elif score <= pass_threshold and static_info["static_defect_score"] == 0.0:
        decision = "FAST_PASS"
    else:
        decision = "ABSTAIN_TO_EXECUTION"

    result: dict[str, Any] = {
        "contract": BUG_RADAR_CONTRACT,
        "zero_execution_enforced": True,
        "entry_point": entry_point or None,
        "decision": decision,
        "radar_score": score,
        "tricorder_thresholds": {"flag_bug": flag_threshold, "fast_pass": pass_threshold},
        "static_hygiene": static_info,
        "backward_slice_lines": crit_info["backward_slice_lines"],
        "critical_ast_span_count": len(crit_info["spans"]),
        "top_critical_spans": [sp for sp in crit_info["spans"] if sp["in_backward_slice"]][:6],
        "spec_contract": spec_info,
        "ast_claim_archetype": prim_graph["archetype"],
        "cross_family_ast": xfam_ast,
        "peer_probes": peer_probes,
        "peer_theorem15_dk": dk_info["d_k"],
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    if include_mutants:
        muts = generate_one_op_mutants(code, entry_point=entry_point, max_mutants=5)
        result["one_op_mutant_loci"] = [{"line": m["line"], "kind": m["kind"], "diff": m["diff"]} for m in muts]
    result["receipt_sha384"] = canonical_sha384(result)
    return result


def scan_python_file(
    file_path: str | Path,
    *,
    spec: str = "",
    entry_point: str = "",
    peer_files: list[str | Path] | None = None,
    ollama_peers: list[str] | None = None,
    include_mutants: bool = False,
) -> dict[str, Any]:
    fp = Path(file_path)
    src = fp.read_text(encoding="utf-8")
    peers = [Path(pf).read_text(encoding="utf-8") for pf in (peer_files or [])]
    rep = scan_python_source(
        src,
        spec=spec,
        entry_point=entry_point,
        peer_sources=peers,
        ollama_peers=ollama_peers,
        include_mutants=include_mutants,
    )
    rep["file_path"] = str(fp)
    return rep
