"""Open-Ended Executable Code Synthesis Conformal NO_TRADE Router (Entry 017, v2.5.0).

Generalizes EQ-15 Equivalence Quotienting, Kloster Accessible Volume A_tau(p),
Cross-Family Disagreement D_K, and Meta-Labeled NO_TRADE Gating from bounded
multiple-choice distributions to infinite open-ended Python program synthesis:

  1. Differential Behavioral Equivalence Quotient (EQ-15_code):
     Partitions candidate programs from compact local open-weight scouts into finite
     behavioral equivalence classes under label-free domain probes U(x) (ZERO hidden
     unit tests ever exposed to the router!).
  2. Bandpass Craft-Floor Filtering:
     Mutes syntax-broken or public-example-failing scouts to exact 0% weight before
     computing behavioral probabilities p_beh([f]), A_tau(p_beh), and Phi_4(p_beh).
  3. Zero-Distraction NO_TRADE Gate:
     When >= 2 independent scouts pass all public checks AND collapse into a single
     settled behavioral class across every label-free probe (A_tau == 1, D_K == 0),
     emits NO_TRADE (leaving the target model 100% untouched).
  4. Differential Witness Advisory Steering:
     When scouts diverge behaviorally (A_tau >= 2) or fail public checks, extracts the
     exact separating witness input(s) u* in U(x) where independent implementations
     disagree and distills a compact, bounded Advisory Edge-Case & Witness Brief
     (zero hidden tests, zero target logprobs, zero weight edits).

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import ast
import json
import math
import re
import subprocess
import sys
from typing import Any, Sequence

from .engine import CONSTITUTIONAL_INVARIANTS, accessible_volume, canonical_sha384

_FORBIDDEN_IMPORTS = {
    "os",
    "subprocess",
    "socket",
    "urllib",
    "http",
    "ftplib",
    "smtplib",
    "ctypes",
    "shutil",
    "pathlib",
    "multiprocessing",
    "signal",
    "importlib",
}
_FORBIDDEN_CALLS = {"eval", "exec", "compile", "__import__", "open", "input"}


def extract_python_code(reply: str, fn_name: str = "") -> str:
    """Extract clean Python source after stripping CoT / Harmony thinking blocks."""
    txt = str(reply or "")
    # Strip Harmony channel prefix if present
    if "<|channel|>final<|message|>" in txt:
        txt = txt.split("<|channel|>final<|message|>")[-1]
    # Strip <think>...</think> blocks
    txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.DOTALL | re.IGNORECASE)
    if "</think>" in txt:
        txt = txt.split("</think>")[-1]
    # Prefer fenced ```python ... ``` blocks (take last block containing def fn_name if multiple)
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", txt, flags=re.DOTALL | re.IGNORECASE)
    if blocks:
        if fn_name:
            for blk in reversed(blocks):
                if f"def {fn_name}" in blk:
                    return blk.strip()
        return blocks[-1].strip()
    # Fallback: extract starting at first import/from/def line
    lines = txt.splitlines()
    start = None
    for i, ln in enumerate(lines):
        s = ln.lstrip()
        if s.startswith(("def ", "import ", "from ")):
            start = i
            break
    if start is not None:
        return "\n".join(lines[start:]).strip()
    return txt.strip()


def static_ast_safety_check(code: str, fn_name: str) -> tuple[bool, str, dict[str, Any]]:
    """Verify syntax, function presence, and absence of unsafe side-effect imports/calls."""
    if not code or not code.strip():
        return False, "EMPTY_CODE", {"loc": 0, "branches": 0}
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return False, f"SYNTAX_ERROR:{exc.msg}", {"loc": len(code.splitlines()), "branches": 0}
    has_fn = False
    branches = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == fn_name:
            has_fn = True
        if isinstance(node, (ast.If, ast.For, ast.While, ast.Try, ast.IfExp)):
            branches += 1
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in _FORBIDDEN_IMPORTS:
                    return False, f"FORBIDDEN_IMPORT:{root}", {"loc": len(code.splitlines()), "branches": branches}
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in _FORBIDDEN_IMPORTS:
                return False, f"FORBIDDEN_IMPORT:{root}", {"loc": len(code.splitlines()), "branches": branches}
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in _FORBIDDEN_CALLS:
                return False, f"FORBIDDEN_CALL:{node.func.id}", {"loc": len(code.splitlines()), "branches": branches}
    if not has_fn:
        return False, f"MISSING_FN:{fn_name}", {"loc": len(code.splitlines()), "branches": branches}
    return True, "OK", {"loc": len(code.splitlines()), "branches": branches}


def execute_code_in_sandbox(
    code: str,
    fn_name: str,
    arg_list: Sequence[Sequence[Any]],
    *,
    timeout_s: float = 2.5,
) -> dict[str, Any]:
    """Run candidate Python function in an isolated -I subprocess with memory & time caps."""
    ok_ast, ast_msg, ast_stats = static_ast_safety_check(code, fn_name)
    if not ok_ast:
        return {
            "ast_ok": False,
            "ast_msg": ast_msg,
            "ast_stats": ast_stats,
            "timed_out": False,
            "outputs": [{"ok": False, "error": ast_msg} for _ in arg_list],
        }
    driver = (
        "import copy, json, sys\n"
        "try:\n"
        "    import resource\n"
        "    resource.setrlimit(resource.RLIMIT_AS, (768 * 1024 * 1024, 768 * 1024 * 1024))\n"
        "except Exception:\n"
        "    pass\n"
        "sys.setrecursionlimit(2000)\n"
        "payload = json.loads(sys.stdin.read())\n"
        "code = payload['code']\n"
        "fn_name = payload['fn_name']\n"
        "arg_list = payload['arg_list']\n"
        "def norm(x):\n"
        "    if isinstance(x, bool): return x\n"
        "    if isinstance(x, (int, float, str)) or x is None: return x\n"
        "    if isinstance(x, (tuple, list)): return [norm(v) for v in x]\n"
        "    if isinstance(x, dict): return {str(k): norm(v) for k, v in sorted(x.items(), key=lambda kv: str(kv[0]))}\n"
        "    return repr(x)\n"
        "ns = {}\n"
        "try:\n"
        "    exec(compile(code, '<cand>', 'exec'), ns, ns)\n"
        "    fn = ns[fn_name]\n"
        "except Exception as exc:\n"
        "    out = [{'ok': False, 'error': f'LOAD_{type(exc).__name__}'} for _ in arg_list]\n"
        "    print(json.dumps(out, ensure_ascii=True))\n"
        "    sys.exit(0)\n"
        "results = []\n"
        "for args in arg_list:\n"
        "    try:\n"
        "        val = fn(*copy.deepcopy(args))\n"
        "        nv = norm(val)\n"
        "        s = json.dumps(nv, sort_keys=True, separators=(',', ':'), ensure_ascii=True)\n"
        "        if len(s) > 20000:\n"
        "            results.append({'ok': False, 'error': 'OUTPUT_TOO_LARGE'})\n"
        "        else:\n"
        "            results.append({'ok': True, 'value': nv, 'sig': s})\n"
        "    except Exception as exc:\n"
        "        results.append({'ok': False, 'error': f'ERR_{type(exc).__name__}'})\n"
        "print(json.dumps(results, ensure_ascii=True))\n"
    )
    payload = json.dumps({"code": code, "fn_name": fn_name, "arg_list": list(arg_list)}, ensure_ascii=True)
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-c", driver],
            input=payload,
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired:
        return {
            "ast_ok": True,
            "ast_msg": "OK",
            "ast_stats": ast_stats,
            "timed_out": True,
            "outputs": [{"ok": False, "error": "TIMEOUT"} for _ in arg_list],
        }
    if proc.returncode != 0 or not proc.stdout.strip():
        return {
            "ast_ok": True,
            "ast_msg": "OK",
            "ast_stats": ast_stats,
            "timed_out": False,
            "outputs": [{"ok": False, "error": f"SANDBOX_RC_{proc.returncode}"} for _ in arg_list],
        }
    try:
        outs = json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception:
        outs = [{"ok": False, "error": "SANDBOX_PARSE_ERR"} for _ in arg_list]
    return {
        "ast_ok": True,
        "ast_msg": "OK",
        "ast_stats": ast_stats,
        "timed_out": False,
        "outputs": outs,
    }


def _norm_expected(x: Any) -> str:
    def _n(v: Any) -> Any:
        if isinstance(v, bool):
            return v
        if isinstance(v, (int, float, str)) or v is None:
            return v
        if isinstance(v, (tuple, list)):
            return [_n(e) for e in v]
        if isinstance(v, dict):
            return {str(k): _n(val) for k, val in sorted(v.items(), key=lambda kv: str(kv[0]))}
        return repr(v)

    return json.dumps(_n(x), sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def grade_code_solution(
    code: str,
    fn_name: str,
    public_examples: Sequence[dict[str, Any]],
    hidden_tests: Sequence[dict[str, Any]],
    *,
    timeout_s: float = 3.0,
) -> dict[str, Any]:
    """Grade an open-ended Python solution against public + hidden unit tests (`pass@1`)."""
    all_tests = list(public_examples) + list(hidden_tests)
    n_pub = len(public_examples)
    res = execute_code_in_sandbox(code, fn_name, [t["args"] for t in all_tests], timeout_s=timeout_s)
    pub_pass = 0
    hid_pass = 0
    first_fail: dict[str, Any] | None = None
    for idx, (t, out) in enumerate(zip(all_tests, res["outputs"])):
        exp_sig = _norm_expected(t["expected"])
        ok = bool(out.get("ok")) and out.get("sig") == exp_sig
        if ok:
            if idx < n_pub:
                pub_pass += 1
            else:
                hid_pass += 1
        elif first_fail is None:
            first_fail = {
                "scope": "public" if idx < n_pub else "hidden",
                "index": idx,
                "error": out.get("error") if not out.get("ok") else "WRONG_VALUE",
            }
    n_hid = len(hidden_tests)
    return {
        "ast_ok": res["ast_ok"],
        "ast_msg": res["ast_msg"],
        "timed_out": res["timed_out"],
        "public_passed": pub_pass,
        "public_total": n_pub,
        "hidden_passed": hid_pass,
        "hidden_total": n_hid,
        "pass_at_1": bool(pub_pass == n_pub and hid_pass == n_hid),
        "first_fail": first_fail,
    }


def evaluate_open_ended_code_committee(
    scout_records: Sequence[dict[str, Any]],
    fn_name: str,
    public_examples: Sequence[dict[str, Any]],
    public_probes: Sequence[Sequence[Any]],
    *,
    tau: float = 0.12,
    min_settled_scouts: int = 2,
    max_witnesses: int = 3,
) -> dict[str, Any]:
    """Label-free EQ-15_code behavioral quotienting and NO_TRADE gate across local scouts.

    ZERO hidden tests are ever passed to or inspected by this function.
    Each element of `scout_records` supplies:
      {"model": str, "family": str, "weight": float, "code": str, "probe_outputs": list[dict] (optional), "public_pass": bool (optional)}
    """
    n_pub = len(public_examples)
    all_args = [ex["args"] for ex in public_examples] + list(public_probes)

    evaluated: list[dict[str, Any]] = []
    for rec in scout_records:
        if "probe_outputs" in rec and "public_pass" in rec:
            pub_pass = bool(rec["public_pass"])
            probe_outs = list(rec["probe_outputs"])
            ast_ok = bool(rec.get("ast_ok", True))
            err_tags = list(rec.get("error_tags", []))
        else:
            sb = execute_code_in_sandbox(str(rec["code"]), fn_name, all_args, timeout_s=2.5)
            pub_outs = sb["outputs"][:n_pub]
            probe_outs = sb["outputs"][n_pub:]
            pub_pass = all(
                bool(o.get("ok")) and o.get("sig") == _norm_expected(ex["expected"])
                for o, ex in zip(pub_outs, public_examples)
            )
            ast_ok = bool(sb["ast_ok"])
            err_tags = sorted({str(o.get("error")) for o in sb["outputs"] if not o.get("ok")})
        evaluated.append(
            {
                "model": str(rec["model"]),
                "family": str(rec.get("family", rec["model"])),
                "raw_weight": float(rec.get("weight", 1.0)),
                "ast_ok": ast_ok,
                "public_pass": pub_pass,
                "probe_outputs": probe_outs,
                "error_tags": err_tags,
            }
        )

    n_scouts = len(evaluated)
    n_pub_pass = sum(1 for e in evaluated if e["public_pass"])
    public_fail_rate = (n_scouts - n_pub_pass) / max(1, n_scouts)

    # Bandpass craft-floor filter: mute scouts failing public examples to 0% weight
    survivors = [e for e in evaluated if e["public_pass"]]
    clusters: dict[tuple[str, ...], dict[str, Any]] = {}
    tot_w = math.fsum(max(1e-6, e["raw_weight"]) for e in survivors)

    for e in survivors:
        sig_vec = tuple(
            (f"OK:{o['sig']}" if o.get("ok") else f"ERR:{o.get('error', 'FAIL')}")
            for o in e["probe_outputs"]
        )
        w_norm = max(1e-6, e["raw_weight"]) / max(1e-12, tot_w)
        if sig_vec not in clusters:
            clusters[sig_vec] = {
                "prob": 0.0,
                "models": [],
                "families": [],
                "outputs": e["probe_outputs"],
            }
        clusters[sig_vec]["prob"] += w_norm
        clusters[sig_vec]["models"].append(e["model"])
        clusters[sig_vec]["families"].append(e["family"])

    ranked_clusters = sorted(clusters.values(), key=lambda c: -c["prob"])
    probs = [c["prob"] for c in ranked_clusters]
    a_tau_beh = accessible_volume(probs, tau) if probs else 0
    phi4_beh = (math.fsum(p**4 for p in probs)) ** 0.25 if probs else 0.0
    dk_beh = 1.0 - math.fsum(p**2 for p in probs) if probs else 1.0
    top_cluster_prob = probs[0] if probs else 0.0

    # Extract concrete separating witness inputs u* in U(x) where behavioral clusters disagree
    witnesses: list[dict[str, Any]] = []
    if len(ranked_clusters) >= 2:
        c0, c1 = ranked_clusters[0], ranked_clusters[1]
        for pidx, (args, o0, o1) in enumerate(zip(public_probes, c0["outputs"], c1["outputs"])):
            s0 = o0["sig"] if o0.get("ok") else f"ERROR({o0.get('error')})"
            s1 = o1["sig"] if o1.get("ok") else f"ERROR({o1.get('error')})"
            if s0 != s1:
                witnesses.append(
                    {
                        "probe_idx": pidx,
                        "args": args,
                        "majority_out": s0,
                        "minority_out": s1,
                        "majority_models": c0["models"],
                        "minority_models": c1["models"],
                    }
                )
                if len(witnesses) >= max_witnesses:
                    break

    # Also capture any crash/error probes among surviving scouts (even if 1 cluster)
    crash_witnesses: list[dict[str, Any]] = []
    if ranked_clusters:
        for pidx, (args, o0) in enumerate(zip(public_probes, ranked_clusters[0]["outputs"])):
            if not o0.get("ok"):
                crash_witnesses.append(
                    {"probe_idx": pidx, "args": args, "error": str(o0.get("error"))}
                )
                if len(crash_witnesses) >= 2:
                    break

    # Settled NO_TRADE rule (Prop. 3 thin-pool protection in behavioral program space):
    # Bandpass craft-floor filtering mutes syntax/public-failing scouts to exact 0% weight.
    # Stay completely SILENT iff >= min_settled_scouts surviving scouts from >= 2 distinct
    # model families pass all public checks AND collapse into 1 settled behavioral class
    # across every label-free probe (A_tau == 1, D_K == 0, 0 probe crashes).
    surviving_families = {e["family"] for e in survivors}
    is_settled = (
        n_pub_pass >= min_settled_scouts
        and len(surviving_families) >= min(2, min_settled_scouts)
        and a_tau_beh == 1
        and dk_beh <= 1e-12
        and len(crash_witnesses) == 0
    )
    trade_action = "NO_TRADE" if is_settled else "TRADE_STEER"

    # Continuous blind failure risk score (0 = unanimous settled scouts, 1 = total collapse/disagreement)
    blind_code_risk = round(
        min(1.0, max(0.0, 0.50 * public_fail_rate + 0.40 * dk_beh + 0.10 * (1.0 - top_cluster_prob))),
        6,
    )

    all_errors = sorted({tag for e in evaluated for tag in e["error_tags"]})
    out = {
        "n_scouts": n_scouts,
        "n_public_pass": n_pub_pass,
        "public_fail_rate": round(public_fail_rate, 6),
        "n_behavioral_clusters": len(ranked_clusters),
        "a_tau_beh": a_tau_beh,
        "phi4_beh": round(phi4_beh, 6),
        "dk_beh": round(dk_beh, 6),
        "top_cluster_prob": round(top_cluster_prob, 6),
        "blind_code_risk": blind_code_risk,
        "trade_action": trade_action,
        "inject_steering": bool(trade_action == "TRADE_STEER"),
        "witnesses": witnesses,
        "crash_witnesses": crash_witnesses,
        "observed_scout_errors": all_errors[:5],
        "cluster_summary": [
            {"prob": round(c["prob"], 4), "models": c["models"]} for c in ranked_clusters
        ],
    }
    return out


def build_open_ended_code_steering_prompt(
    base_prompt: str,
    committee_eval: dict[str, Any],
    fn_name: str,
    *,
    specialist_probe_note: list[dict[str, Any]] | None = None,
    fallback_probes: Sequence[Sequence[Any]] | None = None,
) -> str:
    """Build compact advisory Differential Witness steering prompt (unchanged on NO_TRADE)."""
    if not committee_eval.get("inject_steering"):
        return base_prompt
    lines = [
        base_prompt,
        "",
        "[ADVISORY DIFFERENTIAL VERIFICATION BRIEF - ZERO HIDDEN TESTS]",
        "Independent local implementations disagreed or failed edge cases on this specification.",
        "Carefully verify your algorithm against the following concrete boundary inputs before writing your code:",
    ]
    witnesses = committee_eval.get("witnesses") or []
    if witnesses:
        for w in witnesses[:3]:
            args_str = ", ".join(repr(a) for a in w["args"])
            if len(args_str) > 160:
                args_str = args_str[:157] + "..."
            lines.append(
                f"  - Separating edge input: {fn_name}({args_str}) -> "
                f"local implementations diverged ({w['majority_out']} vs. {w['minority_out']}). "
                "Verify from the specification which exact output is required."
            )
    elif fallback_probes:
        for p_args in list(fallback_probes)[:2]:
            args_str = ", ".join(repr(a) for a in p_args)
            if len(args_str) > 160:
                args_str = args_str[:157] + "..."
            lines.append(
                f"  - Boundary trace input (no label): {fn_name}({args_str}) -> "
                "trace this edge case step-by-step against every requirement in the specification."
            )
    crash_w = committee_eval.get("crash_witnesses") or []
    if crash_w:
        for cw in crash_w[:2]:
            args_str = ", ".join(repr(a) for a in cw["args"])
            if len(args_str) > 160:
                args_str = args_str[:157] + "..."
            lines.append(f"  - Crash-triggering boundary input: {fn_name}({args_str}) raised {cw['error']} in draft code.")
    if specialist_probe_note:
        lines.append("Outside-family independent verification outputs on tricky edge inputs (advisory only; double-check against spec):")
        for sp in specialist_probe_note[:3]:
            args_str = ", ".join(repr(a) for a in sp["args"])
            if len(args_str) > 160:
                args_str = args_str[:157] + "..."
            lines.append(f"  - {fn_name}({args_str}) => {sp['output']}")
    errs = committee_eval.get("observed_scout_errors") or []
    if errs:
        lines.append(f"Common failure modes observed in draft implementations: {', '.join(errs)}.")
    lines.append(
        "Write ONE clean, self-contained ```python ... ``` solution handling every edge case strictly according to the specification."
    )
    return "\n".join(lines)


def build_naive_code_dump_prompt(base_prompt: str, scout_code: str) -> str:
    """Naive always-on unfiltered helper code-dump control prompt (ignores NO_TRADE)."""
    snippet = str(scout_code or "").strip()
    if len(snippet) > 1600:
        snippet = snippet[:1600] + "\n# [truncated]"
    return (
        f"{base_prompt}\n\n"
        "[DRAFT HELPER IMPLEMENTATION]\n"
        "Here is a draft solution from a smaller assistant model for reference:\n"
        f"```python\n{snippet}\n```\n"
        "Return ONLY a single ```python ... ``` code block implementing the exact function."
    )


__all__ = [
    "extract_python_code",
    "static_ast_safety_check",
    "execute_code_in_sandbox",
    "grade_code_solution",
    "evaluate_open_ended_code_committee",
    "build_open_ended_code_steering_prompt",
    "build_naive_code_dump_prompt",
]
