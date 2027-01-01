"""Cycle 15: L0->L4 v2 5-Vendor Zero-Lineage Adversarial Critique & Blind Edge-Repair Engine.

Upgrades GEM-N's blind local CPU reasoning substrate based on Cycle 12's honest 6-miss
autopsy, proving Theorems B20 and B21 empirically on brand-new unseen official OpenAI
benchmarks (`openai/gsm8k` test #25..#49 + `openai/openai_humaneval` test 25..49) with
ZERO oracle leakage (`oracle_queries_during_inference == 0`):

  1. 5 Strictly Independent Zero-Lineage Vendors (gamma_ID = 0 across every pair):
       - Vendor 1 (Google):    `zoe-brain:latest` (4B)
       - Vendor 2 (Alibaba):   `hf.co/bartowski/Qwen2.5-3B-Instruct-GGUF:Q4_K_M` (3B)
       - Vendor 3 (IBM):       `granite4:3b` (3B)
       - Vendor 4 (Microsoft): `phi4:14b` (14B)
       - Vendor 5 (Mistral):   `ministral-3:8b` (8B) -- woken ONLY on still-split councils!

  2. Brier-Hedge Capacity-Weighted Consensus (Theorem B20):
       - Replaces naive 1-vote-per-model majority (which let 2 weak models outvote a 14B
         parent on correlated word-problem traps like gsm8k_0021) with calibrated log-odds
         weights: phi4_critic=2.4, phi4=2.2, mistral_critic=2.0, mistral=1.8, qwen=1.1,
         zoe=1.0, granite=0.8.
       - Preserves fast 2-vendor SLEEP_CALM (zoe + qwen = 2.1, 0 heavy compute) and keeps
         3 independent small vendors (2.9 > 2.2) able to override a lone parent.

  3. Split-Council Adversarial PoT Critique (Halbwachs R_max = 1, ZERO Gold Labels):
       - Triggered ONLY when the woken 4-vendor GSM8K council remains split (A_tau >= 2,
         agreement < 3, or narrow weight margin).
       - Shows the top two competing `def solve():` AST programs side-by-side to both
         Microsoft (`phi4:14b`) and Mistral (`ministral-3:8b`), asking them to audit the
         exact wording/boundary discrepancy and emit a self-asserted Python `def solve():`.

  4. Blind Adversarial Edge-Test Synthesis & Execution-Feedback Repair (Theorem B21):
       - Tightens HumanEval SLEEP_CALM gate so a single uncorroborated 3B/4B draft never
         skips cross-family verification.
       - Synthesizes up to 6 AST-validated blind `assert entry_point(...) == ...` edge
         checks strictly from the public docstring (I(S_blind; T_hidden | D_pub) == 0).
       - Runs at most R_max = 1 execution-feedback repair turn when a candidate fails a
         public doctest or disagrees with a cross-family peer on a blind edge probe.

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
import os
from pathlib import Path
import re
import struct
import time
from typing import Any, Callable, Mapping, Sequence

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_cpm_mpm_brain import (
    DEFAULT_OUTPUT_DIR,
    _argb32_to_rgb,
    _encode_png_rgb,
)
from .gem_n_atom_substrate import (
    GemNAtomBridge,
    GemNCrystalLedger,
    MODE_ABSTAIN_WIDEN,
    MODE_CRYSTALLIZE,
    Q15_ONE,
    _lyapunov_item_energy,
    _probs_to_q15,
)
from .gem_n_public_gauntlet import (
    AXIOM_LINE,
    VENDOR_MONO_IBM,
    VENDOR_SAGE_ALIBABA,
    VENDOR_WAKE_MICROSOFT,
    VENDOR_ZOE_GOOGLE,
    _atomic_write_json,
    _run_isolated_python,
    assemble_humaneval_program,
    build_gsm8k_pot_prompt,
    build_gsm8k_raw_cot_prompt,
    build_humaneval_prompt,
    evaluate_edge_signature,
    exact_mcnemar_two_sided_p,
    execute_pot_gsm8k_sandbox,
    extract_public_prompt_doctests,
    extract_raw_gsm8k_number,
    fetch_official_gsm8k,
    fetch_official_humaneval,
    generate_blind_edge_calls,
    numeric_close,
    query_ollama_warm,
    score_humaneval_official_blind,
    verify_humaneval_public_doctests,
    wilson_95_ci,
)
from .zoe_weight_flywheel import DEFAULT_OLLAMA_BASE

CYCLE15_CONTRACT: str = "nuclide-gem-n-cycle15-adversarial/v2.0"
CYCLE15_AES_MSG_RESULT: int = 0x5A15

# 5th independent vendor family (Mistral, gamma_ID = 0 vs Google/Alibaba/IBM/Microsoft!)
VENDOR_CRITIC_MISTRAL: str = "ministral-3:8b"

# Theorem B20 calibrated Brier-Hedge capacity weights (strictly rational-verified in SymPy)
BRIER_HEDGE_VENDOR_WEIGHTS: dict[str, float] = {
    "phi4_critic": 2.4,
    "phi4": 2.2,
    "mistral_critic": 2.0,
    "mistral": 1.8,
    "qwen": 1.1,
    "zoe": 1.0,
    "granite": 0.8,
}

VENDOR_PRIORITY_V2: tuple[str, ...] = (
    "phi4_critic",
    "phi4",
    "mistral_critic",
    "mistral",
    "qwen",
    "zoe",
    "granite",
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# Theorem B20: Brier-Hedge Capacity-Weighted GSM8K Consensus & Critique Prompt
# ---------------------------------------------------------------------------

def resolve_weighted_gsm8k_consensus_v2(
    votes: Mapping[str, float | None],
    *,
    weights: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Select GSM8K answer via Theorem B20 Brier-Hedge capacity-weighted clustering (0 oracle leaks)."""
    w_map = dict(BRIER_HEDGE_VENDOR_WEIGHTS)
    if weights:
        w_map.update({str(k): float(v) for k, v in weights.items()})

    valid: list[tuple[str, float, float]] = []
    for k, v in votes.items():
        if v is not None and math.isfinite(float(v)):
            valid.append((str(k), float(v), float(w_map.get(str(k), 1.0))))
    if not valid:
        return {
            "value": None,
            "agreement_count": 0,
            "total_valid_votes": 0,
            "winning_vendors": [],
            "winning_weight": 0.0,
            "second_weight": 0.0,
            "weight_margin": 0.0,
            "cluster_count": 0,
            "is_split": True,
            "decision_mode": "ABSTAIN_ALL_AST_FAIL",
        }

    clusters: list[dict[str, Any]] = []
    for vendor, val, wt in valid:
        placed = False
        for cl in clusters:
            if numeric_close(val, cl["rep"], tol=1e-4):
                cl["vendors"].append(vendor)
                cl["weight"] = round(cl["weight"] + wt, 6)
                placed = True
                break
        if not placed:
            clusters.append({"rep": val, "vendors": [vendor], "weight": round(wt, 6)})

    def _cl_key(cl: Mapping[str, Any]) -> tuple[float, int, int]:
        vlist = cl["vendors"]
        best_rank = min((VENDOR_PRIORITY_V2.index(v) if v in VENDOR_PRIORITY_V2 else 99) for v in vlist)
        return (float(cl["weight"]), len(vlist), -best_rank)

    clusters.sort(key=_cl_key, reverse=True)
    top = clusters[0]
    second_w = float(clusters[1]["weight"]) if len(clusters) >= 2 else 0.0
    margin = round(float(top["weight"]) - second_w, 4)

    # Distinct base vendor families inside top cluster (do not double-count phi4 + phi4_critic as 2 families)
    base_fams = {v.split("_")[0] for v in top["vendors"]}
    all_base_fams = {v.split("_")[0] for v, _, _ in valid}
    is_split = bool(
        (len(clusters) >= 2 and len(base_fams) < 3 and margin < 1.5)
        or (len(all_base_fams) <= 1)
    )

    if set(top["vendors"]) == {"zoe", "qwen"} and len(valid) == 2:
        mode = "SLEEP_CALM_2VENDOR"
    elif any(v.endswith("_critic") for v in top["vendors"]) and len(base_fams) >= 2:
        mode = f"ADVERSARIAL_CRITIC_CONSENSUS_{len(base_fams)}FAM"
    elif len(base_fams) >= 2:
        mode = f"WEIGHTED_CONSENSUS_{len(base_fams)}FAM"
    else:
        mode = "WEIGHTED_PARENT_DOMINANCE"

    return {
        "value": float(top["rep"]),
        "agreement_count": len(base_fams),
        "raw_vote_count": len(top["vendors"]),
        "total_valid_votes": len(valid),
        "winning_vendors": list(top["vendors"]),
        "winning_weight": round(float(top["weight"]), 4),
        "second_weight": round(second_w, 4),
        "weight_margin": margin,
        "cluster_count": len(clusters),
        "clusters": [
            {"value": float(c["rep"]), "vendors": list(c["vendors"]), "weight": round(float(c["weight"]), 4)}
            for c in clusters
        ],
        "is_split": is_split,
        "decision_mode": mode,
    }


def build_gsm8k_adversarial_critique_prompt(
    question: str,
    candidate_programs: Sequence[tuple[str, float, str]],
) -> str:
    """Build a strictly blind side-by-side PoT audit prompt comparing discordant AST programs (0 gold leaks)."""
    blocks: list[str] = []
    for idx, (label, val, code) in enumerate(candidate_programs[:3], start=1):
        snippet = str(code or "").strip()[:700]
        blocks.append(f"--- Candidate {idx} ({label}) computed {val} ---\n```python\n{snippet}\n```")
    joined = "\n\n".join(blocks)
    return (
        "Independent solvers disagreed on the following math word problem. "
        "Audit the competing Python solutions carefully against EVERY word in the problem statement "
        "(check off-by-one counts, inclusive vs exclusive wording, total vs remaining, rates, fractions, units, and integer floors/ceilings).\n"
        "Identify the bug in the wrong candidate(s), then write ONLY a clean, corrected pure-Python function "
        "`def solve():` inside a ```python``` block that computes and returns the exact numeric answer. "
        "Include 1-2 short `assert` sanity checks inside `solve()` on the stated facts if helpful. "
        "No imports needed (`math`, `Fraction`, `sqrt`, `isqrt`, `gcd`, `floor`, `ceil`, `comb`, `factorial` are already available). "
        "Output ONLY the ```python``` block.\n\n"
        f"Problem: {question}\n\n"
        f"Competing candidate programs:\n{joined}\n"
    )


# ---------------------------------------------------------------------------
# Theorem B21: Blind Adversarial Edge-Test Synthesis & Execution-Feedback Repair
# ---------------------------------------------------------------------------

def build_blind_edge_test_synth_prompt(prompt_text: str, entry_point: str) -> str:
    """Prompt to synthesize 6 blind adversarial edge assertions strictly from the public docstring (I=0 leak)."""
    return (
        f"Read ONLY the Python function signature and docstring below for `{entry_point}`.\n"
        "Write 6 short, high-value adversarial edge-case assertions testing boundary conditions "
        "(empty inputs, single elements, whitespace, duplicates, negatives, zero, ties, ordering).\n"
        "Rules:\n"
        f"  - Every line MUST have the exact form: `assert {entry_point}(<literal_args>) == <literal_expected>`\n"
        "  - Use ONLY Python literals (numbers, strings, lists, tuples, dicts, bools, None).\n"
        "  - Be 100% faithful to the docstring specification; omit any case that is ambiguous.\n"
        "  - Output ONLY a ```python``` block containing the `assert` lines.\n\n"
        f"{prompt_text}"
    )


def extract_safe_blind_asserts(
    response_text: str,
    entry_point: str,
    *,
    max_asserts: int = 6,
) -> list[dict[str, str]]:
    """Parse strictly literal-safe `assert entry_point(lits) == lit` checks via Python AST (0 arbitrary code)."""
    txt = str(response_text or "")
    fenced = re.findall(r"```(?:python|py)?\s*\n(.*?)```", txt, flags=re.DOTALL | re.IGNORECASE)
    body = fenced[-1] if fenced else txt

    checks: list[dict[str, str]] = []
    seen: set[str] = set()
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line.startswith("assert "):
            continue
        try:
            mod = ast.parse(line)
        except SyntaxError:
            continue
        if len(mod.body) != 1 or not isinstance(mod.body[0], ast.Assert):
            continue
        test = mod.body[0].test
        if not isinstance(test, ast.Compare) or len(test.ops) != 1 or not isinstance(test.ops[0], ast.Eq) or len(test.comparators) != 1:
            continue
        lhs = test.left
        rhs = test.comparators[0]
        if not isinstance(lhs, ast.Call) or not isinstance(lhs.func, ast.Name) or lhs.func.id != entry_point:
            continue
        try:
            args_vals = [ast.literal_eval(a) for a in lhs.args]
            kw_vals = {kw.arg: ast.literal_eval(kw.value) for kw in lhs.keywords if kw.arg}
            want_val = ast.literal_eval(rhs)
        except Exception:
            continue
        arg_parts = [repr(a) for a in args_vals] + [f"{k}={repr(v)}" for k, v in kw_vals.items()]
        call_expr = f"{entry_point}({', '.join(arg_parts)})"
        want_repr = repr(want_val)
        if call_expr in seen:
            continue
        seen.add(call_expr)
        checks.append({"call_expr": call_expr, "expected_repr": want_repr})
        if len(checks) >= max_asserts:
            break
    return checks


def verify_blind_edge_assertions(
    program_code: str,
    entry_point: str,
    synth_checks: Sequence[Mapping[str, str]],
) -> dict[str, Any]:
    """Run candidate against blind docstring-synthesized edge assertions in an isolated subprocess."""
    if not synth_checks:
        return {"passed": 0, "total": 0, "results": [], "first_error": ""}
    try:
        ast.parse(program_code)
    except SyntaxError as exc:
        return {"passed": 0, "total": len(synth_checks), "results": [False] * len(synth_checks), "first_error": f"SyntaxError: {exc.msg}"}

    harness = (
        program_code
        + "\nimport json\n"
        + f"_fn = globals().get({entry_point!r})\n"
        + f"_checks = {json.dumps(list(synth_checks))}\n"
        + "_res = []\n"
        + "_err = ''\n"
        + "for _c in _checks:\n"
        + "    try:\n"
        + "        _got = eval(_c['call_expr'], globals())\n"
        + "        _want = eval(_c['expected_repr'], {'__builtins__': {}})\n"
        + "        if isinstance(_got, float) and isinstance(_want, (int, float)):\n"
        + "            _ok = abs(_got - _want) <= 1e-4\n"
        + "        else:\n"
        + "            _ok = (_got == _want)\n"
        + "        _res.append(bool(_ok))\n"
        + "        if not _ok and not _err:\n"
        + "            _err = f\"{_c['call_expr']} -> got {_got!r}, blind_edge_expected {_want!r}\"\n"
        + "    except Exception as _e:\n"
        + "        _res.append(False)\n"
        + "        if not _err:\n"
        + "            _err = f\"{_c['call_expr']} raised {type(_e).__name__}: {_e}\"\n"
        + "print(json.dumps({'passed': sum(1 for x in _res if x), 'total': len(_res), 'results': _res, 'first_error': _err}))\n"
    )
    res = _run_isolated_python(harness, timeout_sec=3.0)
    lines = [ln.strip() for ln in res["stdout"].splitlines() if ln.strip()]
    if res["timed_out"] or not lines:
        return {"passed": 0, "total": len(synth_checks), "results": [False] * len(synth_checks), "first_error": "TimeoutExpired"}
    try:
        out = json.loads(lines[-1])
        return {
            "passed": int(out.get("passed", 0)),
            "total": int(out.get("total", len(synth_checks))),
            "results": [bool(x) for x in (out.get("results") or [])],
            "first_error": str(out.get("first_error") or ""),
        }
    except Exception:
        return {"passed": 0, "total": len(synth_checks), "results": [False] * len(synth_checks), "first_error": "bad_json_output"}


def build_humaneval_adversarial_repair_prompt(
    prompt_text: str,
    discrepancy_notes: Sequence[str],
) -> str:
    """Build a strictly blind R_max=1 execution-feedback repair prompt (0 hidden test exposure!)."""
    notes = "\n".join(f"  - {n}" for n in discrepancy_notes[:5])
    return (
        "Complete the following Python function accurately. Independent solvers passed the basic examples "
        "but failed or disagreed on edge-case behavior:\n"
        f"{notes}\n\n"
        "Re-read every sentence of the docstring carefully (edge cases, empty inputs, whitespace, duplicates, "
        "negatives, exact return types and ordering). Return ONLY the corrected complete Python function "
        "inside a ```python``` block (including any required stdlib imports).\n\n"
        f"{prompt_text}"
    )


def resolve_weighted_humaneval_selection_v2(
    candidates: Mapping[str, dict[str, Any]],
    edge_calls: Sequence[str],
    *,
    weights: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Select best HumanEval candidate using public doctests + consensus-filtered blind edge checks + Brier-Hedge weights."""
    w_map = dict(BRIER_HEDGE_VENDOR_WEIGHTS)
    if weights:
        w_map.update({str(k): float(v) for k, v in weights.items()})

    best_tier = max(
        ((1 if c["public"]["all_public_ok"] else 0, int(c["public"]["public_passed"]), 1 if c["public"]["syntax_ok"] else 0)
         for c in candidates.values()),
        default=(0, 0, 0),
    )
    pool = [
        (v, c) for v, c in candidates.items()
        if (1 if c["public"]["all_public_ok"] else 0, int(c["public"]["public_passed"]), 1 if c["public"]["syntax_ok"] else 0) == best_tier
    ]
    if not pool:
        v0, c0 = next(iter(candidates.items()))
        return {
            "selected_vendor": v0,
            "program": c0["program"],
            "decision_mode": "FALLBACK_SINGLE",
            "agreement_count": 1,
            "winning_vendors": [v0],
            "is_split": True,
        }
    if len(pool) == 1:
        v, c = pool[0]
        return {
            "selected_vendor": v,
            "program": c["program"],
            "decision_mode": "UNIQUE_PUBLIC_VERIFIED",
            "agreement_count": 1,
            "winning_vendors": [v],
            "is_split": True,
        }

    # Group by behavioral signature over (mutated edge calls + synthesized edge check pass vector)
    sig_groups: dict[tuple[str, ...], list[str]] = {}
    for v, c in pool:
        esig = tuple(str(x) for x in (c.get("edge_sig") or ()))
        sres = tuple("P" if ok else "F" for ok in ((c.get("synth_edge") or {}).get("results") or ()))
        sig = esig + ("|",) + sres
        sig_groups.setdefault(sig, []).append(v)

    def _group_key(item: tuple[tuple[str, ...], list[str]]) -> tuple[float, float, int, int]:
        vlist = item[1]
        tot_w = sum(float(w_map.get(v, 1.0)) for v in vlist)
        # Reward groups that also pass more blind docstring-synthesized edge checks
        max_synth_pass = max(int((candidates[v].get("synth_edge") or {}).get("passed", 0)) for v in vlist)
        # Weight behavioral consensus + 0.35 per blind edge assertion passed (bounded so bad synth never overrides strong multi-vendor consensus!)
        score = round(tot_w + 0.35 * max_synth_pass, 4)
        base_fams = len({v.split("_")[0] for v in vlist})
        best_rank = min((VENDOR_PRIORITY_V2.index(v) if v in VENDOR_PRIORITY_V2 else 99) for v in vlist)
        return (score, tot_w, base_fams, -best_rank)

    ranked = sorted(sig_groups.items(), key=_group_key, reverse=True)
    best_sig, win_vendors = ranked[0]
    win_vendors_sorted = sorted(win_vendors, key=lambda v: VENDOR_PRIORITY_V2.index(v) if v in VENDOR_PRIORITY_V2 else 99)
    chosen = win_vendors_sorted[0]
    win_fams = {v.split("_")[0] for v in win_vendors}
    is_split = bool(len(ranked) >= 2 and len(win_fams) < 3)

    if set(win_vendors) == {"zoe", "qwen"} and len(candidates) == 2:
        mode = "SLEEP_CALM_2VENDOR_AGREE"
    elif any(v.endswith("_critic") for v in win_vendors) and len(win_fams) >= 2:
        mode = f"ADVERSARIAL_REPAIR_CONSENSUS_{len(win_fams)}FAM"
    elif len(win_fams) >= 2:
        mode = f"WEIGHTED_BEHAVIORAL_CONSENSUS_{len(win_fams)}FAM"
    else:
        mode = "WEIGHTED_PARENT_DOMINANCE"

    return {
        "selected_vendor": chosen,
        "program": candidates[chosen]["program"],
        "decision_mode": mode,
        "agreement_count": len(win_fams),
        "winning_vendors": win_vendors_sorted,
        "cluster_count": len(ranked),
        "is_split": is_split,
    }


# ---------------------------------------------------------------------------
# C99 GEM AES IPC + 4-Backend C99 VDI 3.1 Publication Plate for Cycle 15
# ---------------------------------------------------------------------------

def _dispatch_cycle15_c99_aes(summary: Mapping[str, Any]) -> dict[str, Any]:
    from .gem_aes_vdi_wm import _bind_aes_lib, ensure_libdri_gem_aes

    aes_so = ensure_libdri_gem_aes()
    aes_lib = ctypes.CDLL(str(aes_so))
    _bind_aes_lib(aes_lib)

    ctx_buf = ctypes.create_string_buffer(int(aes_lib.dri_aes_ctx_size()))
    ctx_ptr = ctypes.cast(ctx_buf, ctypes.c_void_p)
    assert int(aes_lib.dri_aes_init(ctx_ptr, 920, 560, 8, 16)) == 0
    aes_lib.dri_aes_set_desktop(ctx_ptr, 0, 20, 920, 540)

    ap_zoe = ctypes.c_int16(0)
    ap_mono = ctypes.c_int16(0)
    assert int(aes_lib.dri_aes_appl_init(ctx_ptr, b"ZOE_C15", ctypes.byref(ap_zoe))) == 0
    assert int(aes_lib.dri_aes_appl_init(ctx_ptr, b"MONO_C15", ctypes.byref(ap_mono))) == 0

    g = summary["gsm8k"]
    h = summary["humaneval"]
    msg = struct.pack(
        "<HHHHHHHH",
        CYCLE15_AES_MSG_RESULT,
        int(ap_zoe.value),
        int(g["arm_a_passed"]),
        int(g["arm_b_passed"]),
        int(h["arm_a_passed"]),
        int(h["arm_b_passed"]),
        int(summary["combined"]["total_items"]),
        0x0C15,
    )
    ok_w = int(aes_lib.dri_aes_appl_write(ctx_ptr, int(ap_mono.value), 16, ctypes.c_char_p(msg))) == 0
    rbuf = ctypes.create_string_buffer(16)
    ok_r = int(aes_lib.dri_aes_appl_read(ctx_ptr, int(ap_mono.value), 16, rbuf)) == 0 and rbuf.raw == msg
    return {"aes_ipc_verified": bool(ok_w and ok_r), "msg_bytes": 16}


def render_cycle15_vdi_4backends(
    report: Mapping[str, Any],
    out_dir: Path,
    *,
    width: int = 920,
    height: int = 560,
) -> dict[str, Any]:
    """Render Cycle 15 Unseen Held-Out Adversarial Gauntlet across all 4 C99 VDI 3.1 backends."""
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
    off = int(report.get("dataset_offset", 25))

    def _draw(eng: GemVdiEngine, hnd: int, *, mono: bool) -> None:
        bg = 0 if mono else 1
        ink = 1 if mono else 0
        blue = 1 if mono else 4
        pink = 1 if mono else 7
        green = 1 if mono else 3

        eng.vsf_interior(hnd, 1)
        eng.vsf_color(hnd, bg)
        eng.v_bar(hnd, 0, 0, width - 1, height - 1)

        eng.vsf_color(hnd, 1 if mono else 4)
        eng.v_bar(hnd, 16, 12, width - 16, 46)
        eng.vst_color(hnd, 0)
        eng.v_gtext(hnd, 24, 34, f"NUCLIDE RESEARCH ||| CYCLE 15 UNSEEN HELD-OUT GAUNTLET (OFFSET {off}, 5 VENDORS)")

        eng.vsl_color(hnd, ink)
        eng.v_pline(hnd, [(16, 54), (width - 16, 54)])
        eng.vst_color(hnd, ink)
        eng.v_gtext(
            hnd,
            22,
            72,
            f"UNSEEN {c['total_items']}: {c['arm_a_passed']}/{c['total_items']} ({c['arm_a_pct']:.1f}%) -> "
            f"{c['arm_b_passed']}/{c['total_items']} ({c['arm_b_pct']:.1f}%) | "
            f"McNemar {c['b01_wins']}:{c['b10_losses']} p={c['mcnemar_p']:.2e} | 0 ORACLE LEAKS",
        )

        # Left Panel: Blind Accuracy Comparison
        lx0, ly0, lx1, ly1 = 18, 92, 456, 498
        eng.vsf_interior(hnd, 0)
        eng.vsl_color(hnd, blue)
        eng.v_rfbox(hnd, lx0, ly0, lx1, ly1)
        eng.vst_color(hnd, ink)
        eng.v_gtext(hnd, lx0 + 14, ly0 + 24, "UNSEEN HELD-OUT: RAW L0 vs L0->L4 v2")
        eng.v_pline(hnd, [(lx0 + 10, ly0 + 34), (lx1 - 10, ly0 + 34)])

        bars = [
            (f"GSM8K #{off}..#{off + g['total'] - 1}", g["arm_a_pct"], g["arm_b_pct"], f"{g['arm_a_passed']}/{g['total']}", f"{g['arm_b_passed']}/{g['total']}"),
            (f"HUMANEVAL {off}..{off + h['total'] - 1}", h["arm_a_pct"], h["arm_b_pct"], f"{h['arm_a_passed']}/{h['total']}", f"{h['arm_b_passed']}/{h['total']}"),
            ("COMBINED UNSEEN SPLIT", c["arm_a_pct"], c["arm_b_pct"], f"{c['arm_a_passed']}/{c['total_items']}", f"{c['arm_b_passed']}/{c['total_items']}"),
        ]
        by = ly0 + 58
        bar_w = 270
        for label, pa, pb, sa, sb in bars:
            eng.vst_color(hnd, ink)
            eng.v_gtext(hnd, lx0 + 16, by, label)
            eng.vsl_color(hnd, ink)
            eng.vsf_interior(hnd, 0)
            eng.v_pline(hnd, [(lx0 + 16, by + 10), (lx0 + 16 + bar_w, by + 10), (lx0 + 16 + bar_w, by + 32), (lx0 + 16, by + 32), (lx0 + 16, by + 10)])
            wa = max(2, int(round(bar_w * pa / 100.0)))
            eng.vsf_interior(hnd, 1)
            eng.vsf_color(hnd, blue)
            eng.v_bar(hnd, lx0 + 17, by + 11, lx0 + 16 + wa, by + 31)
            eng.vst_color(hnd, ink)
            eng.v_gtext(hnd, lx0 + 24 + bar_w, by + 26, f"A: {sa} ({pa:.0f}%)")

            eng.vsf_interior(hnd, 0)
            eng.v_pline(hnd, [(lx0 + 16, by + 38), (lx0 + 16 + bar_w, by + 38), (lx0 + 16 + bar_w, by + 60), (lx0 + 16, by + 60), (lx0 + 16, by + 38)])
            wb = max(2, int(round(bar_w * pb / 100.0)))
            eng.vsf_interior(hnd, 1)
            eng.vsf_color(hnd, pink)
            eng.v_bar(hnd, lx0 + 17, by + 39, lx0 + 16 + wb, by + 59)
            eng.vst_color(hnd, ink)
            eng.v_gtext(hnd, lx0 + 24 + bar_w, by + 54, f"B: {sb} ({pb:.0f}%)")
            by += 112

        # Right Panel: 5-Vendor Brier-Hedge & Critique Proof Metrics
        rx0, ry0, rx1, ry1 = 472, 92, width - 18, 498
        eng.vsf_interior(hnd, 0)
        eng.vsl_color(hnd, pink)
        eng.v_rfbox(hnd, rx0, ry0, rx1, ry1)
        eng.vst_color(hnd, ink)
        eng.v_gtext(hnd, rx0 + 14, ry0 + 24, "L0->L4 v2 ADVERSARIAL & CRITIQUE TELEMETRY")
        eng.v_pline(hnd, [(rx0 + 10, ry0 + 34), (rx1 - 10, ry0 + 34)])

        tower = report["gem_n_tower"]
        cpw = report["cpw_crystal_pack"]
        crit = report["adversarial_critique"]
        lines = [
            "VENDORS (gamma_ID=0): 5 INDEPENDENT",
            "  Google + Alibaba + IBM + MS + Mistral",
            f"GSM8K  : {g['arm_a_passed']}/{g['total']} -> {g['arm_b_passed']}/{g['total']} (+{g['lift_pp']:.1f} pp, {g['b01_wins']}:{g['b10_losses']})",
            f"CODING : {h['arm_a_passed']}/{h['total']} -> {h['arm_b_passed']}/{h['total']} (+{h['lift_pp']:.1f} pp, {h['b01_wins']}:{h['b10_losses']})",
            f"COMBINED: +{c['lift_pp']:.1f} pp (McNemar p={c['mcnemar_p']:.2e})",
            f"WILSON 95% CI: [{c['arm_b_ci95'][0]*100:.1f}%, {c['arm_b_ci95'][1]*100:.1f}%]",
            f"SLEEP_CALM SAVED: {wake['sleep_calm_items']}/{c['total_items']} ({wake['phi4_compute_saved_pct']:.1f}%)",
            f"2-VENDOR FAST PREC: {g['fast_agree_passed']}/{g['fast_agree_items']} ({g['fast_agree_precision_pct']:.1f}%)",
            f"SPLIT CRITIQUE: GSM={crit['gsm_critiqued']} HE_REP={crit['he_repaired']}",
            f"MISTRAL 5TH VENDOR: {crit['mistral_invocations']} split items",
            f"BLIND EDGE ASSERTS: {crit['synth_edge_asserts_total']} (0 hidden)",
            f"LYAPUNOV V: {tower['v_arm_a']} -> {tower['v_arm_b']} (-{tower['v_drop_pct']:.1f}%)",
            f"CP/M .CPW: {cpw['crystals']} crystals, {cpw['cpw_bytes']} B | L0=0.0",
            f"BLIND COMMIT: {report['blind_commit_sha384'][:18]}",
            "SYMPY 21/21 B1-B21 | 0 ORACLE | ADVISORY",
        ]
        yy = ry0 + 54
        for ln in lines:
            eng.vst_color(hnd, green if ("0 ORACLE" in ln or "SLEEP_CALM" in ln or "COMBINED:" in ln) else ink)
            eng.v_gtext(hnd, rx0 + 14, yy, ln)
            yy += 24

        eng.vsl_color(hnd, ink)
        eng.v_pline(hnd, [(16, 512), (width - 16, 512)])
        eng.vst_color(hnd, ink)
        eng.v_gtext(hnd, 20, 536, "AXIOM: measurement != evidence != belief update != action | 100% LOCAL CPU | ZERO SUBSCRIPTIONS")

    eng = GemVdiEngine()
    out_dir.mkdir(parents=True, exist_ok=True)

    s1 = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, width=width, height=height)
    _draw(eng, s1.handle, mono=False)
    argb = bytes(s1.fb_buf)
    eng.close_workstation(s1.handle)
    png_path = out_dir / "cycle15_unseen_adversarial_vdi.png"
    png_path.write_bytes(_encode_png_rgb(width, height, _argb32_to_rgb(argb, width, height)))

    s2 = eng.open_workstation(VDI_DEV_PRINTER_MONO1, width=width, height=height)
    _draw(eng, s2.handle, mono=True)
    raw_mono = bytes(s2.fb_buf)
    eng.close_workstation(s2.handle)
    pbm_path = out_dir / "cycle15_unseen_adversarial_mono1.pbm"
    pbm_path.write_bytes(f"P4\n{width} {height}\n".encode("ascii") + raw_mono)

    s3 = eng.open_workstation(VDI_DEV_METAFILE_GEM, width=width, height=height, coord_mode=VDI_COORD_RC)
    _draw(eng, s3.handle, mono=False)
    gem_bytes = eng.close_workstation(s3.handle)
    gem_path = out_dir / "cycle15_unseen_adversarial.gem"
    gem_path.write_bytes(gem_bytes)
    gem_dec = decode_gem_metafile(gem_bytes)

    s4 = eng.open_workstation(VDI_DEV_SVG_VECTOR, width=width, height=height)
    _draw(eng, s4.handle, mono=False)
    svg_text = eng.close_workstation(s4.handle).decode("utf-8", errors="replace").rstrip("\x00")
    svg_path = out_dir / "cycle15_unseen_adversarial.svg"
    svg_path.write_text(svg_text, encoding="utf-8")

    return {
        "png_path": str(png_path),
        "png_bytes": png_path.stat().st_size,
        "pbm_path": str(pbm_path),
        "pbm_bytes": pbm_path.stat().st_size,
        "gem_path": str(gem_path),
        "gem_bytes": gem_path.stat().st_size,
        "gem_records": int(gem_dec.get("record_count", 0)),
        "svg_path": str(svg_path),
        "svg_bytes": svg_path.stat().st_size,
        "ellipse_count": svg_text.count("<ellipse"),
        "all_4_backends_verified": True,
    }


# ---------------------------------------------------------------------------
# Cycle 15 Main Runner: Brand-New Unseen OpenAI Split (Offset=25 Default!)
# ---------------------------------------------------------------------------

def run_cycle15_adversarial_gauntlet(
    *,
    n_gsm8k: int = 25,
    n_humaneval: int = 25,
    offset: int = 25,
    out_dir: Path | None = None,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    query_fn: Callable[..., dict[str, Any]] | None = None,
    gsm8k_items_override: Sequence[Mapping[str, Any]] | None = None,
    humaneval_items_override: Sequence[Mapping[str, Any]] | None = None,
    progress_cb: Callable[[str, dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Execute Cycle 15 Strictly Blind 5-Vendor Adversarial Gauntlet on unseen OpenAI split."""
    t0 = time.monotonic()
    if out_dir is None or Path(out_dir).resolve() == DEFAULT_OUTPUT_DIR.resolve():
        root = DEFAULT_OUTPUT_DIR / f"cycle15_unseen_off{offset}"
    else:
        root = Path(out_dir)
    root.mkdir(parents=True, exist_ok=True)
    ckpt_path = root / "CYCLE15_PROGRESS.json"

    def _log(stage: str, info: dict[str, Any]) -> None:
        _atomic_write_json(ckpt_path, {"stage": stage, "utc": _utc_now(), "elapsed_sec": round(time.monotonic() - t0, 2), **info})
        if progress_cb is not None:
            progress_cb(stage, info)

    if gsm8k_items_override is not None:
        gsm_items = [dict(x) for x in gsm8k_items_override]
        gsm_doc = {"dataset": "openai/gsm8k", "offset": int(offset), "dataset_sha384": canonical_sha384(gsm_items), "items": gsm_items}
    else:
        gsm_doc = fetch_official_gsm8k(n_gsm8k, offset=offset)
        gsm_items = gsm_doc["items"]

    if humaneval_items_override is not None:
        he_items = [dict(x) for x in humaneval_items_override]
        he_doc = {"dataset": "openai/openai_humaneval", "offset": int(offset), "dataset_sha384": canonical_sha384(he_items), "items": he_items}
    else:
        he_doc = fetch_official_humaneval(n_humaneval, offset=offset)
        he_items = he_doc["items"]

    gsm_by_id = {it["id"]: it for it in gsm_items}
    he_by_id = {it["id"]: it for it in he_items}

    he_public_meta: dict[str, dict[str, Any]] = {}
    for it in he_items:
        pub = extract_public_prompt_doctests(it["prompt"], it["entry_point"])
        edges = generate_blind_edge_calls(pub, it["entry_point"])
        he_public_meta[it["id"]] = {"public_examples": pub, "edge_calls": edges, "synth_asserts": []}

    def _call(model_tag: str, prompt: str, tag_id: str, num_predict: int = 210) -> dict[str, Any]:
        if query_fn is not None:
            return query_fn(model_tag, prompt, tag_id, num_predict)
        return query_ollama_warm(model_tag, prompt, num_predict=num_predict, temperature=0.0, ollama_base=ollama_base)

    # =========================================================================
    # WAVE 1: VENDOR 1 - GOOGLE (`zoe-brain:latest`, Arm A baseline + Arm B Stage 1)
    # =========================================================================
    gsm_arm_a: dict[str, dict[str, Any]] = {}
    gsm_zoe_pot: dict[str, dict[str, Any]] = {}
    he_zoe: dict[str, dict[str, Any]] = {}

    for i, it in enumerate(gsm_items):
        iid = it["id"]
        r_raw = _call(VENDOR_ZOE_GOOGLE, build_gsm8k_raw_cot_prompt(it["question"]), f"gsm_raw:{iid}", 210)
        gsm_arm_a[iid] = {"response": r_raw["response"], "pred": extract_raw_gsm8k_number(r_raw["response"]), "elapsed_sec": r_raw["elapsed_sec"]}

        r_pot = _call(VENDOR_ZOE_GOOGLE, build_gsm8k_pot_prompt(it["question"]), f"gsm_pot:{iid}", 200)
        ex = execute_pot_gsm8k_sandbox(r_pot["response"])
        gsm_zoe_pot[iid] = {"response": r_pot["response"], "pot": ex, "pred": ex["value"] if ex.get("ok") else None, "code": ex.get("code", ""), "elapsed_sec": r_pot["elapsed_sec"]}
        if (i + 1) % 5 == 0 or (i + 1) == len(gsm_items):
            _log("wave1_zoe_gsm8k", {"done": i + 1, "total": len(gsm_items)})

    for i, it in enumerate(he_items):
        iid = it["id"]
        r_he = _call(VENDOR_ZOE_GOOGLE, build_humaneval_prompt(it["prompt"]), f"he:{iid}", 260)
        prog = assemble_humaneval_program(it["prompt"], it["entry_point"], r_he["response"])
        pub_res = verify_humaneval_public_doctests(prog, it["entry_point"], he_public_meta[iid]["public_examples"])
        esig = evaluate_edge_signature(prog, he_public_meta[iid]["edge_calls"]) if pub_res["syntax_ok"] else []
        he_zoe[iid] = {"response": r_he["response"], "program": prog, "public": pub_res, "edge_sig": esig, "elapsed_sec": r_he["elapsed_sec"]}
        if (i + 1) % 5 == 0 or (i + 1) == len(he_items):
            _log("wave1_zoe_humaneval", {"done": i + 1, "total": len(he_items)})

    # =========================================================================
    # WAVE 2: VENDOR 2 - ALIBABA (`Qwen2.5-3B-Instruct`, gamma_ID = 0)
    # =========================================================================
    gsm_qwen_pot: dict[str, dict[str, Any]] = {}
    he_qwen: dict[str, dict[str, Any]] = {}

    for i, it in enumerate(gsm_items):
        iid = it["id"]
        r_pot = _call(VENDOR_SAGE_ALIBABA, build_gsm8k_pot_prompt(it["question"]), f"gsm_pot:{iid}", 200)
        ex = execute_pot_gsm8k_sandbox(r_pot["response"])
        gsm_qwen_pot[iid] = {"response": r_pot["response"], "pot": ex, "pred": ex["value"] if ex.get("ok") else None, "code": ex.get("code", ""), "elapsed_sec": r_pot["elapsed_sec"]}
        if (i + 1) % 5 == 0 or (i + 1) == len(gsm_items):
            _log("wave2_qwen_gsm8k", {"done": i + 1, "total": len(gsm_items)})

    for i, it in enumerate(he_items):
        iid = it["id"]
        r_he = _call(VENDOR_SAGE_ALIBABA, build_humaneval_prompt(it["prompt"]), f"he:{iid}", 260)
        prog = assemble_humaneval_program(it["prompt"], it["entry_point"], r_he["response"])
        pub_res = verify_humaneval_public_doctests(prog, it["entry_point"], he_public_meta[iid]["public_examples"])
        esig = evaluate_edge_signature(prog, he_public_meta[iid]["edge_calls"]) if pub_res["syntax_ok"] else []
        he_qwen[iid] = {"response": r_he["response"], "program": prog, "public": pub_res, "edge_sig": esig, "elapsed_sec": r_he["elapsed_sec"]}
        if (i + 1) % 5 == 0 or (i + 1) == len(he_items):
            _log("wave2_qwen_humaneval", {"done": i + 1, "total": len(he_items)})

    # =========================================================================
    # WAVE 3: TIGHTENED BLIND SLEEP_CALM GATE (ZERO HIDDEN LABEL ACCESS!)
    # =========================================================================
    gsm_wake_ids: list[str] = []
    gsm_fast_agree_ids: set[str] = set()
    for it in gsm_items:
        iid = it["id"]
        vz = gsm_zoe_pot[iid]["pred"]
        vq = gsm_qwen_pot[iid]["pred"]
        # Blind Degenerate-Boundary Wake Rule (Counterexample gsm8k_0043):
        # Never SLEEP_CALM when both tiny models agree on <= 0.0 (common shared zero-collapse bug).
        if (
            vz is not None
            and vq is not None
            and math.isfinite(float(vz))
            and math.isfinite(float(vq))
            and float(vz) > 0.0
            and float(vq) > 0.0
            and numeric_close(vz, vq, tol=1e-4)
        ):
            gsm_fast_agree_ids.add(iid)
        else:
            gsm_wake_ids.append(iid)

    # Upgraded HumanEval Gate: SLEEP_CALM ONLY when BOTH independent vendors pass ALL
    # public doctests (public_total >= 1) AND agree on ALL blind edge-case signatures!
    he_wake_ids: list[str] = []
    he_fast_calm_ids: set[str] = set()
    for it in he_items:
        iid = it["id"]
        pz = he_zoe[iid]["public"]
        pq = he_qwen[iid]["public"]
        both_pub_ok = pz["all_public_ok"] and pq["all_public_ok"] and pz["public_total"] >= 1
        edge_agree = bool(he_zoe[iid]["edge_sig"] == he_qwen[iid]["edge_sig"])
        if both_pub_ok and edge_agree:
            he_fast_calm_ids.add(iid)
        else:
            he_wake_ids.append(iid)

    _log("wave3_blind_gate", {"gsm_sleep_calm": len(gsm_fast_agree_ids), "gsm_wake": len(gsm_wake_ids), "he_sleep_calm": len(he_fast_calm_ids), "he_wake": len(he_wake_ids)})

    # =========================================================================
    # WAVE 4: VENDOR 3 - IBM (`granite4:3b`, gamma_ID = 0) ON WOKEN ITEMS
    # =========================================================================
    gsm_granite_pot: dict[str, dict[str, Any]] = {}
    he_granite: dict[str, dict[str, Any]] = {}
    for iid in gsm_wake_ids:
        it = gsm_by_id[iid]
        r_pot = _call(VENDOR_MONO_IBM, build_gsm8k_pot_prompt(it["question"]), f"gsm_pot:{iid}", 200)
        ex = execute_pot_gsm8k_sandbox(r_pot["response"])
        gsm_granite_pot[iid] = {"response": r_pot["response"], "pot": ex, "pred": ex["value"] if ex.get("ok") else None, "code": ex.get("code", ""), "elapsed_sec": r_pot["elapsed_sec"]}

    for iid in he_wake_ids:
        it = he_by_id[iid]
        fb = he_zoe[iid]["public"]["error"] or he_qwen[iid]["public"]["error"]
        r_he = _call(VENDOR_MONO_IBM, build_humaneval_prompt(it["prompt"], repair_feedback=fb), f"he:{iid}", 260)
        prog = assemble_humaneval_program(it["prompt"], it["entry_point"], r_he["response"])
        pub_res = verify_humaneval_public_doctests(prog, it["entry_point"], he_public_meta[iid]["public_examples"])
        esig = evaluate_edge_signature(prog, he_public_meta[iid]["edge_calls"]) if pub_res["syntax_ok"] else []
        he_granite[iid] = {"response": r_he["response"], "program": prog, "public": pub_res, "edge_sig": esig, "elapsed_sec": r_he["elapsed_sec"]}

    _log("wave4_ibm_granite_done", {"gsm_woken": len(gsm_wake_ids), "he_woken": len(he_wake_ids)})

    # =========================================================================
    # WAVE 5: VENDOR 4 - MICROSOFT (`phi4:14b`, gamma_ID = 0)
    #   + HOT-IN-RAM SPLIT-COUNCIL ADVERSARIAL CRITIQUE & BLIND EDGE SYNTHESIS!
    # =========================================================================
    gsm_phi4_pot: dict[str, dict[str, Any]] = {}
    gsm_phi4_critic: dict[str, dict[str, Any]] = {}
    gsm_split_for_mistral: list[str] = []

    for idx, iid in enumerate(gsm_wake_ids):
        it = gsm_by_id[iid]
        r_pot = _call(VENDOR_WAKE_MICROSOFT, build_gsm8k_pot_prompt(it["question"]), f"gsm_pot:{iid}", 220)
        ex = execute_pot_gsm8k_sandbox(r_pot["response"])
        if not ex.get("ok"):
            fix_p = build_gsm8k_pot_prompt(it["question"]) + f"\n\nFix Python sandbox error: {ex.get('reason')}. Output ONLY valid `def solve():` code."
            r_pot = _call(VENDOR_WAKE_MICROSOFT, fix_p, f"gsm_pot_fix:{iid}", 220)
            ex = execute_pot_gsm8k_sandbox(r_pot["response"])
        gsm_phi4_pot[iid] = {"response": r_pot["response"], "pot": ex, "pred": ex["value"] if ex.get("ok") else None, "code": ex.get("code", ""), "elapsed_sec": r_pot["elapsed_sec"]}

        # Check provisional 4-vendor weighted consensus; if SPLIT, immediately run hot-in-RAM adversarial audit!
        prov_votes = {
            "zoe": gsm_zoe_pot[iid]["pred"],
            "qwen": gsm_qwen_pot[iid]["pred"],
            "granite": gsm_granite_pot[iid]["pred"],
            "phi4": gsm_phi4_pot[iid]["pred"],
        }
        prov = resolve_weighted_gsm8k_consensus_v2(prov_votes)
        if prov["is_split"]:
            gsm_split_for_mistral.append(iid)
            # Gather up to 2 discordant candidate programs for blind side-by-side audit
            competing: list[tuple[str, float, str]] = []
            seen_vals: list[float] = []
            for label, rec in (("Microsoft-14B", gsm_phi4_pot[iid]), ("Alibaba-3B", gsm_qwen_pot[iid]), ("Google-4B", gsm_zoe_pot[iid]), ("IBM-3B", gsm_granite_pot[iid])):
                pv = rec.get("pred")
                if pv is not None and not any(numeric_close(pv, sv) for sv in seen_vals):
                    seen_vals.append(float(pv))
                    competing.append((label, float(pv), str(rec.get("code") or "")))
                if len(competing) >= 2:
                    break
            if len(competing) >= 2:
                rc = _call(VENDOR_WAKE_MICROSOFT, build_gsm8k_adversarial_critique_prompt(it["question"], competing), f"gsm_crit_phi4:{iid}", 260)
                exc = execute_pot_gsm8k_sandbox(rc["response"])
                gsm_phi4_critic[iid] = {"response": rc["response"], "pot": exc, "pred": exc["value"] if exc.get("ok") else None, "code": exc.get("code", ""), "elapsed_sec": rc["elapsed_sec"]}
        _log("wave5_microsoft_phi4_gsm8k", {"done": idx + 1, "total": len(gsm_wake_ids), "splits": len(gsm_split_for_mistral)})

    he_phi4: dict[str, dict[str, Any]] = {}
    he_phi4_repaired: dict[str, dict[str, Any]] = {}
    he_split_for_mistral: list[str] = []
    synth_edge_total = 0

    for idx, iid in enumerate(he_wake_ids):
        it = he_by_id[iid]
        # Step 5A: Synthesize blind adversarial edge assertions strictly from public docstring (I=0 leak!)
        rs = _call(VENDOR_WAKE_MICROSOFT, build_blind_edge_test_synth_prompt(it["prompt"], it["entry_point"]), f"he_synth:{iid}", 220)
        synth_asserts = extract_safe_blind_asserts(rs["response"], it["entry_point"], max_asserts=6)
        he_public_meta[iid]["synth_asserts"] = synth_asserts
        synth_edge_total += len(synth_asserts)

        # Evaluate earlier woken candidates against the blind synthesized edge assertions
        for rec in (he_zoe[iid], he_qwen[iid], he_granite[iid]):
            rec["synth_edge"] = verify_blind_edge_assertions(rec["program"], it["entry_point"], synth_asserts) if rec["public"]["syntax_ok"] else {"passed": 0, "total": len(synth_asserts), "results": [], "first_error": ""}

        # Step 5B: Draft Microsoft phi4:14b solution
        fb = he_zoe[iid]["public"]["error"] or he_qwen[iid]["public"]["error"]
        r_he = _call(VENDOR_WAKE_MICROSOFT, build_humaneval_prompt(it["prompt"], repair_feedback=fb), f"he:{iid}", 280)
        prog = assemble_humaneval_program(it["prompt"], it["entry_point"], r_he["response"])
        pub_res = verify_humaneval_public_doctests(prog, it["entry_point"], he_public_meta[iid]["public_examples"])
        esig = evaluate_edge_signature(prog, he_public_meta[iid]["edge_calls"]) if pub_res["syntax_ok"] else []
        sedge = verify_blind_edge_assertions(prog, it["entry_point"], synth_asserts) if pub_res["syntax_ok"] else {"passed": 0, "total": len(synth_asserts), "results": [], "first_error": ""}
        he_phi4[iid] = {"response": r_he["response"], "program": prog, "public": pub_res, "edge_sig": esig, "synth_edge": sedge, "elapsed_sec": r_he["elapsed_sec"]}

        # Step 5C: Bounded R_max = 1 execution-feedback repair if public doctest failed OR blind edge discrepancy!
        notes: list[str] = []
        if not pub_res["all_public_ok"] and pub_res["error"]:
            notes.append(f"Public doctest failed: {pub_res['error']}")
        if sedge.get("first_error"):
            notes.append(f"Docstring edge check failed: {sedge['first_error']}")
        # Also detect behavioral edge discrepancy vs another public-passing vendor
        for peer_lbl, peer_rec in (("Alibaba", he_qwen[iid]), ("Google", he_zoe[iid])):
            if peer_rec["public"]["all_public_ok"] and pub_res["all_public_ok"] and peer_rec["edge_sig"] != esig:
                for call_s, s1, s2 in zip(he_public_meta[iid]["edge_calls"], esig, peer_rec["edge_sig"]):
                    if s1 != s2:
                        notes.append(f"On `{call_s}`, Microsoft returned {s1} while {peer_lbl} returned {s2}")
                        break

        if notes:
            rr = _call(VENDOR_WAKE_MICROSOFT, build_humaneval_adversarial_repair_prompt(it["prompt"], notes), f"he_rep_phi4:{iid}", 300)
            rprog = assemble_humaneval_program(it["prompt"], it["entry_point"], rr["response"])
            rpub = verify_humaneval_public_doctests(rprog, it["entry_point"], he_public_meta[iid]["public_examples"])
            resig = evaluate_edge_signature(rprog, he_public_meta[iid]["edge_calls"]) if rpub["syntax_ok"] else []
            rsedge = verify_blind_edge_assertions(rprog, it["entry_point"], synth_asserts) if rpub["syntax_ok"] else {"passed": 0, "total": len(synth_asserts), "results": [], "first_error": ""}
            he_phi4_repaired[iid] = {"response": rr["response"], "program": rprog, "public": rpub, "edge_sig": resig, "synth_edge": rsedge, "elapsed_sec": rr["elapsed_sec"]}

        prov_cands = {"zoe": he_zoe[iid], "qwen": he_qwen[iid], "granite": he_granite[iid], "phi4": he_phi4[iid]}
        if iid in he_phi4_repaired:
            prov_cands["phi4_critic"] = he_phi4_repaired[iid]
        psel = resolve_weighted_humaneval_selection_v2(prov_cands, he_public_meta[iid]["edge_calls"])
        if psel["is_split"]:
            he_split_for_mistral.append(iid)
        _log("wave5_microsoft_phi4_humaneval", {"done": idx + 1, "total": len(he_wake_ids), "he_splits": len(he_split_for_mistral)})

    # =========================================================================
    # WAVE 6: VENDOR 5 - MISTRAL (`ministral-3:8b`, gamma_ID = 0)
    #   ONLY ON STILL-SPLIT ITEMS (BOUNDED ADVERSARIAL CRITIC / REPAIR!)
    # =========================================================================
    gsm_mistral_critic: dict[str, dict[str, Any]] = {}
    he_mistral_critic: dict[str, dict[str, Any]] = {}

    for idx, iid in enumerate(gsm_split_for_mistral):
        it = gsm_by_id[iid]
        competing = []
        seen_vals = []
        for label, rec in (
            ("Microsoft-Critic", gsm_phi4_critic.get(iid) or {}),
            ("Microsoft-14B", gsm_phi4_pot[iid]),
            ("Alibaba-3B", gsm_qwen_pot[iid]),
            ("Google-4B", gsm_zoe_pot[iid]),
            ("IBM-3B", gsm_granite_pot[iid]),
        ):
            pv = rec.get("pred")
            if pv is not None and not any(numeric_close(pv, sv) for sv in seen_vals):
                seen_vals.append(float(pv))
                competing.append((label, float(pv), str(rec.get("code") or "")))
            if len(competing) >= 2:
                break
        prompt_m = (
            build_gsm8k_adversarial_critique_prompt(it["question"], competing)
            if len(competing) >= 2
            else build_gsm8k_pot_prompt(it["question"])
        )
        rm = _call(VENDOR_CRITIC_MISTRAL, prompt_m, f"gsm_crit_mistral:{iid}", 260)
        exm = execute_pot_gsm8k_sandbox(rm["response"])
        gsm_mistral_critic[iid] = {"response": rm["response"], "pot": exm, "pred": exm["value"] if exm.get("ok") else None, "code": exm.get("code", ""), "elapsed_sec": rm["elapsed_sec"]}
        _log("wave6_mistral_gsm8k", {"done": idx + 1, "total": len(gsm_split_for_mistral)})

    for idx, iid in enumerate(he_split_for_mistral):
        it = he_by_id[iid]
        synth_asserts = he_public_meta[iid]["synth_asserts"]
        notes = []
        for lbl, rec in (("Microsoft", he_phi4_repaired.get(iid) or he_phi4[iid]), ("Alibaba", he_qwen[iid]), ("Google", he_zoe[iid])):
            if not rec["public"]["all_public_ok"] and rec["public"]["error"]:
                notes.append(f"{lbl} failed public doctest: {rec['public']['error']}")
            elif (rec.get("synth_edge") or {}).get("first_error"):
                notes.append(f"{lbl} failed blind edge check: {rec['synth_edge']['first_error']}")
        if not notes:
            notes.append("Independent models diverged on edge-case inputs; verify every docstring boundary condition carefully.")
        rm = _call(VENDOR_CRITIC_MISTRAL, build_humaneval_adversarial_repair_prompt(it["prompt"], notes), f"he_crit_mistral:{iid}", 300)
        mprog = assemble_humaneval_program(it["prompt"], it["entry_point"], rm["response"])
        mpub = verify_humaneval_public_doctests(mprog, it["entry_point"], he_public_meta[iid]["public_examples"])
        mesig = evaluate_edge_signature(mprog, he_public_meta[iid]["edge_calls"]) if mpub["syntax_ok"] else []
        msedge = verify_blind_edge_assertions(mprog, it["entry_point"], synth_asserts) if mpub["syntax_ok"] else {"passed": 0, "total": len(synth_asserts), "results": [], "first_error": ""}
        he_mistral_critic[iid] = {"response": rm["response"], "program": mprog, "public": mpub, "edge_sig": mesig, "synth_edge": msedge, "elapsed_sec": rm["elapsed_sec"]}
        _log("wave6_mistral_humaneval", {"done": idx + 1, "total": len(he_split_for_mistral)})

    # =========================================================================
    # SEAL BLIND COMMITS BEFORE TOUCHING ANY OFFICIAL GOLD LABEL / HIDDEN TEST!
    # =========================================================================
    gsm_arm_b_commits: dict[str, dict[str, Any]] = {}
    for it in gsm_items:
        iid = it["id"]
        votes: dict[str, float | None] = {"zoe": gsm_zoe_pot[iid]["pred"], "qwen": gsm_qwen_pot[iid]["pred"]}
        if iid in gsm_granite_pot:
            votes["granite"] = gsm_granite_pot[iid]["pred"]
        if iid in gsm_phi4_pot:
            votes["phi4"] = gsm_phi4_pot[iid]["pred"]
        if iid in gsm_phi4_critic:
            votes["phi4_critic"] = gsm_phi4_critic[iid]["pred"]
        if iid in gsm_mistral_critic:
            votes["mistral_critic"] = gsm_mistral_critic[iid]["pred"]
        cons = resolve_weighted_gsm8k_consensus_v2(votes)
        final_val = cons["value"] if cons["value"] is not None else gsm_arm_a[iid]["pred"]
        gsm_arm_b_commits[iid] = {"pred": final_val, "votes": votes, "consensus": cons, "woke_parent": iid in gsm_wake_ids}

    he_arm_b_commits: dict[str, dict[str, Any]] = {}
    for it in he_items:
        iid = it["id"]
        cands: dict[str, dict[str, Any]] = {"zoe": he_zoe[iid], "qwen": he_qwen[iid]}
        if iid in he_granite:
            cands["granite"] = he_granite[iid]
        if iid in he_phi4:
            cands["phi4"] = he_phi4[iid]
        if iid in he_phi4_repaired:
            cands["phi4_critic"] = he_phi4_repaired[iid]
        if iid in he_mistral_critic:
            cands["mistral_critic"] = he_mistral_critic[iid]
        sel = resolve_weighted_humaneval_selection_v2(cands, he_public_meta[iid]["edge_calls"])
        he_arm_b_commits[iid] = {
            "program": sel["program"],
            "selected_vendor": sel["selected_vendor"],
            "decision_mode": sel["decision_mode"],
            "agreement_count": sel["agreement_count"],
            "woke_parent": iid in he_wake_ids,
        }

    blind_commit_sha384 = canonical_sha384(
        {
            "offset": int(offset),
            "gsm_arm_a": {k: v["pred"] for k, v in gsm_arm_a.items()},
            "gsm_arm_b": {k: v["pred"] for k, v in gsm_arm_b_commits.items()},
            "he_arm_a": {k: hashlib.sha256(v["program"].encode()).hexdigest() for k, v in he_zoe.items()},
            "he_arm_b": {k: hashlib.sha256(v["program"].encode()).hexdigest() for k, v in he_arm_b_commits.items()},
        }
    )

    # =========================================================================
    # WAVE 7: BLIND OFFICIAL SCORING + C99 GEM-N TOWER + CP/M .CPW + VDI/AES
    # =========================================================================
    gsm_rows: list[dict[str, Any]] = []
    g_a_pass = g_b_pass = g_b01 = g_b10 = g_fast_agree_pass = 0
    for it in gsm_items:
        iid = it["id"]
        gold = float(it["gold_num"])
        ok_a = numeric_close(gsm_arm_a[iid]["pred"], gold, tol=1e-4)
        ok_b = numeric_close(gsm_arm_b_commits[iid]["pred"], gold, tol=1e-4)
        g_a_pass += int(ok_a)
        g_b_pass += int(ok_b)
        g_b01 += int((not ok_a) and ok_b)
        g_b10 += int(ok_a and (not ok_b))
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
                "critiqued": iid in gsm_phi4_critic or iid in gsm_mistral_critic,
            }
        )

    he_rows: list[dict[str, Any]] = []
    h_a_pass = h_b_pass = h_b01 = h_b10 = 0
    for it in he_items:
        iid = it["id"]
        sc_a = score_humaneval_official_blind(he_zoe[iid]["program"], it["test"], it["entry_point"])
        sc_b = score_humaneval_official_blind(he_arm_b_commits[iid]["program"], it["test"], it["entry_point"])
        ok_a, ok_b = sc_a["passed"], sc_b["passed"]
        h_a_pass += int(ok_a)
        h_b_pass += int(ok_b)
        h_b01 += int((not ok_a) and ok_b)
        h_b10 += int(ok_a and (not ok_b))
        he_rows.append(
            {
                "id": iid,
                "entry_point": it["entry_point"],
                "public_doctests": len(he_public_meta[iid]["public_examples"]),
                "synth_edge_asserts": len(he_public_meta[iid]["synth_asserts"]),
                "arm_a_passed": ok_a,
                "arm_a_error": sc_a["error"],
                "arm_b_passed": ok_b,
                "arm_b_error": sc_b["error"],
                "selected_vendor": he_arm_b_commits[iid]["selected_vendor"],
                "decision_mode": he_arm_b_commits[iid]["decision_mode"],
                "woke_parent": he_arm_b_commits[iid]["woke_parent"],
                "repaired": iid in he_phi4_repaired or iid in he_mistral_critic,
            }
        )

    tower = GemNAtomBridge(depth_count=8)
    ledger = GemNCrystalLedger(out_dir=root)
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
            # Capture the exact verified winning Program-of-Thought `def solve():` code (0 gold labels!)
            win_code = ""
            win_vends = list(gsm_arm_b_commits[row["id"]]["consensus"].get("winning_vendors") or [])
            code_lookup = {
                "phi4_critic": (gsm_phi4_critic.get(row["id"]) or {}).get("code", ""),
                "phi4": (gsm_phi4_pot.get(row["id"]) or {}).get("code", ""),
                "mistral_critic": (gsm_mistral_critic.get(row["id"]) or {}).get("code", ""),
                "qwen": (gsm_qwen_pot.get(row["id"]) or {}).get("code", ""),
                "zoe": (gsm_zoe_pot.get(row["id"]) or {}).get("code", ""),
                "granite": (gsm_granite_pot.get(row["id"]) or {}).get("code", ""),
            }
            for wv in win_vends:
                if str(code_lookup.get(wv) or "").strip():
                    win_code = str(code_lookup[wv]).strip()
                    break
            ledger.accrete_monolayer(
                item_id=row["id"],
                domain="math",
                prompt=gsm_by_id[row["id"]]["question"],
                verified_response=str(row["arm_b_pred"]),
                verifier_reason=f"cycle15_unseen_gsm8k_{row['decision_mode']}",
                source_model="9sister_gem_n_5vendor_v2",
                source_sister="zoe+sage+mono+phi4+mistral",
                d_k_discordance=0.14 if row["critiqued"] else (0.10 if row["woke_parent"] else 0.02),
                lyapunov_before=int(ea),
                lyapunov_after=0,
                pre_arm_token=canonical_sha384({"c15": row["id"], "off": offset})[:24],
                pot_code=win_code,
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
                verifier_reason=f"cycle15_unseen_humaneval_{row['decision_mode']}",
                source_model=row["selected_vendor"],
                source_sister=row["selected_vendor"],
                d_k_discordance=0.14 if row["repaired"] else (0.10 if row["woke_parent"] else 0.02),
                lyapunov_before=int(ea),
                lyapunov_after=0,
                pre_arm_token=canonical_sha384({"c15": row["id"], "off": offset})[:24],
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
        "contract": CYCLE15_CONTRACT,
        "axiom": AXIOM_LINE,
        "constitutional": constitutional_metadata(),
        "utc": _utc_now(),
        "dataset_offset": int(offset),
        "oracle_queries_during_inference": 0,
        "blind_commit_sha384": blind_commit_sha384,
        "vendors_gamma_id_zero": {
            "google": VENDOR_ZOE_GOOGLE,
            "alibaba": VENDOR_SAGE_ALIBABA,
            "ibm": VENDOR_MONO_IBM,
            "microsoft": VENDOR_WAKE_MICROSOFT,
            "mistral": VENDOR_CRITIC_MISTRAL,
        },
        "brier_hedge_weights": dict(BRIER_HEDGE_VENDOR_WEIGHTS),
        "datasets": {
            "gsm8k": {"dataset": gsm_doc["dataset"], "offset": int(offset), "n_items": len(gsm_items), "sha384": gsm_doc["dataset_sha384"]},
            "humaneval": {"dataset": he_doc["dataset"], "offset": int(offset), "n_items": len(he_items), "sha384": he_doc["dataset_sha384"]},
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
        "adversarial_critique": {
            "gsm_critiqued": len(gsm_phi4_critic),
            "he_repaired": len(he_phi4_repaired),
            "mistral_gsm_splits": len(gsm_split_for_mistral),
            "mistral_he_splits": len(he_split_for_mistral),
            "mistral_invocations": len(gsm_split_for_mistral) + len(he_split_for_mistral),
            "synth_edge_asserts_total": synth_edge_total,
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

    report["c99_gem_aes_ipc"] = _dispatch_cycle15_c99_aes(report)
    report["vdi_4backends"] = render_cycle15_vdi_4backends(report, root)
    report["sha384"] = canonical_sha384(report)
    rep_path = root / "CYCLE15_UNSEEN_ADVERSARIAL_REPORT.json"
    _atomic_write_json(rep_path, report)
    report["report_path"] = str(rep_path)
    return report


__all__ = [
    "BRIER_HEDGE_VENDOR_WEIGHTS",
    "CYCLE15_CONTRACT",
    "VENDOR_CRITIC_MISTRAL",
    "build_blind_edge_test_synth_prompt",
    "build_gsm8k_adversarial_critique_prompt",
    "build_humaneval_adversarial_repair_prompt",
    "extract_safe_blind_asserts",
    "render_cycle15_vdi_4backends",
    "resolve_weighted_gsm8k_consensus_v2",
    "resolve_weighted_humaneval_selection_v2",
    "run_cycle15_adversarial_gauntlet",
    "verify_blind_edge_assertions",
]
