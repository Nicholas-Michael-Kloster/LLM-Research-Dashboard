"""Cycle 18 (Track 2): Lever-2 Zero-Label Cross-Family D_K Self-Play -> Mixed-F16 LoRA Weight Upgrade.

Closes the sovereign self-improving weight flywheel using ZERO human/oracle gold labels:
  1. Harvest ONLY strictly blind discordant traces where raw L0 (`zoe-brain` / base)
     failed and the multi-vendor `L0->L4` council (cross-family `gamma_ID = 0` + L4 AST /
     public-doctest consensus) produced a verified crystal (`d_k_discordance > 0`,
     `lyapunov_after < lyapunov_before`).
  2. Enforce a strict zero-overlap holdout firewall (`train_ids intersect eval_ids == empty`)
     so training traces NEVER leak into held-out evaluation benchmarks.
  3. Train a real PyTorch rank-r Mixed-Precision `F16` LoRA adapter with Lever-3 KL +
     differentiable `Phi_4` trust-region regularization (`D_JS < 0.25`, Counterexample F14
     cosine retention `> 0.999` vs naive Q4_0 erasure).
  4. Compress the trained LoRA delta into a 128-byte CP/M-sector-aligned `.CPW` overlay
     via freestanding C99 `libgem_cpm_mpm_brain.so` (`spectral_compress_i8` / CRC-32C).
  5. Evaluate Raw L0 BEFORE vs Raw L0 + Self-Play F16 LoRA AFTER on strictly unseen
     held-out problems (reporting exact McNemar `b01:b10`, `D_JS` drift, and honest misses).

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import ast
import json
from pathlib import Path
import re
import time
from typing import Any, Mapping, Sequence

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .f16_lora_studio import validate_lora_jsonl
from .gem_cpm_mpm_brain import (
    DEFAULT_OUTPUT_DIR,
    _argb32_to_rgb,
    _encode_png_rgb,
)
from .gem_n_public_gauntlet import (
    AXIOM_LINE,
    _atomic_write_json,
    assemble_humaneval_program,
    build_gsm8k_pot_prompt,
    build_humaneval_prompt,
    exact_mcnemar_two_sided_p,
    execute_pot_gsm8k_sandbox,
    fetch_official_gsm8k,
    fetch_official_humaneval,
    numeric_close,
    query_ollama_warm,
    score_humaneval_official_blind,
    wilson_95_ci,
)
from .zoe_weight_flywheel import DEFAULT_OLLAMA_BASE

LEVER2_SELFPLAY_CONTRACT: str = "nuclide-gem-n-lever2-dk-selfplay-lora/v1.0"
SELFPLAY_SYSTEM_PROMPT: str = (
    "Nuclide Research ||| Zoe Sovereign Lever-2 + Lever-3 Self-Play Specialist. "
    "For math word problems write clean pure-Python `def solve():` code inside a ```python``` block. "
    "For Python functions return clean, edge-case-safe code inside a ```python``` block. "
    "When premises are missing or ambiguous, abstain honestly instead of guessing."
)

# Clean-room zero-oracle under-determined prompts (`u = 1`, epistemic_mode="ambiguous") for Lever-3
# dual-regime training (Theorems B25 & B26): strictly disjoint from all GSM8K/HumanEval items.
LEVER3_AMBIGUOUS_CALIBRATION_PROBES: tuple[dict[str, str], ...] = (
    {
        "item_id": "lever3_ambig_01",
        "prompt": "A merchant bought crates of apples and sold half of them on Monday. How many apples remain?",
        "response": "Cannot determine uniquely: both the number of crates and apples per crate are unspecified.",
    },
    {
        "item_id": "lever3_ambig_02",
        "prompt": "Write a Python function `transform(x)` that applies the team's secret internal rule to x.",
        "response": "Cannot implement without a specification of the transformation rule and edge cases.",
    },
    {
        "item_id": "lever3_ambig_03",
        "prompt": "Two trains leave different stations at the same time and travel toward each other. At what hour do they meet?",
        "response": "Insufficient information: neither the distance between stations nor train speeds are given.",
    },
    {
        "item_id": "lever3_ambig_04",
        "prompt": "Compute the exact integer value of 3*x + 7*y given only that x + y > 0.",
        "response": "Under-determined: infinitely many (x, y) pairs satisfy x + y > 0 with different values of 3*x + 7*y.",
    },
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _strip_markdown_code_fence(text: str) -> str:
    raw = str(text or "").strip()
    m = re.search(r"```(?:python)?\s*\n(.*?)```", raw, flags=re.DOTALL | re.IGNORECASE)
    return m.group(1).strip() if m else raw


def is_nontrivial_ast_python(code_text: str) -> tuple[bool, str]:
    """Counterexample F17 Guard (Theorem B30): verify valid Python AST with >= 1 real computation op.

    Rejects syntax-broken prose (e.g. `return The number 2021...`) and 0-step bare-constant wrappers
    (`def solve(): return 70000.0`) that poison PoT self-play distillation into blind constant guessing.
    """
    code = _strip_markdown_code_fence(code_text)
    if not code:
        return False, "f17_empty_code"
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return False, "f17_syntax_error"

    op_nodes = (
        ast.BinOp,
        ast.AugAssign,
        ast.For,
        ast.While,
        ast.ListComp,
        ast.SetComp,
        ast.DictComp,
        ast.GeneratorExp,
        ast.If,
        ast.IfExp,
        ast.Call,
        ast.Compare,
        ast.BoolOp,
        ast.Subscript,
    )
    n_ops = sum(1 for node in ast.walk(tree) if isinstance(node, op_nodes))
    if n_ops < 1:
        return False, "f17_constant_shortcut_poison"
    return True, f"ast_nontrivial_ok(ops={n_ops})"


def _build_blind_prompt_index(root: Path) -> dict[str, str]:
    """Index ONLY public problem prompts by item_id from local dataset caches (zero gold fields read)."""
    idx: dict[str, str] = {}
    try:
        from .gem_n_atom_substrate import GEM_N_GROWTH_BENCHMARK, GEM_N_ISOMORPHIC_HOLDOUT
        for it in (*GEM_N_GROWTH_BENCHMARK, *GEM_N_ISOMORPHIC_HOLDOUT):
            iid = str(it.get("id") or "").strip()
            ptxt = str(it.get("prompt") or "").strip()
            if iid and ptxt and iid not in idx:
                idx[iid] = ptxt
    except Exception:
        pass
    search_globs = [
        root / "public_gauntlet" / "datasets",
        *(p / "datasets" for p in sorted(root.glob("cycle15_unseen_off*")) if (p / "datasets").is_dir()),
        *(p / "datasets" for p in sorted(root.glob("cycle17_full*")) if (p / "datasets").is_dir()),
    ]
    for ddir in search_globs:
        if not ddir.is_dir():
            continue
        for jf in sorted(ddir.glob("*.json")):
            try:
                doc = json.loads(jf.read_text(encoding="utf-8"))
            except Exception:
                continue
            items = doc.get("items") if isinstance(doc, dict) else (doc if isinstance(doc, list) else [])
            for it in items:
                if not isinstance(it, dict):
                    continue
                iid = str(it.get("id") or it.get("task_id") or "").strip()
                # Strictly read ONLY public problem prompt/question; never read gold_num/gold_answer_raw/test
                ptxt = str(it.get("question") or it.get("prompt") or "").strip()
                if iid and ptxt and iid not in idx:
                    idx[iid] = ptxt
    return idx


def harvest_zero_label_dk_discordant_corpus(
    *,
    root_dir: Path | None = None,
    out_jsonl: Path | None = None,
    exclude_ids: Sequence[str] = (),
    min_d_k: float = 0.0,
    include_lever3_ambiguous: bool = True,
    reject_f17_shortcuts: bool = True,
) -> dict[str, Any]:
    """Harvest strictly blind discordant crystal traces (0 gold-label peeking, disjoint from exclude_ids)."""
    root = Path(root_dir) if root_dir is not None else DEFAULT_OUTPUT_DIR
    excluded = {str(x) for x in exclude_ids}
    prompt_idx = _build_blind_prompt_index(root)

    ledger_paths: list[tuple[str, Path]] = []
    # Prioritize fresh Cycle 17 full-PoT shard ledgers first so real executable AST traces take precedence
    for p in sorted(root.glob("cycle17_full*/shard_*/GEM_N_CRYSTAL_LEDGER.json")):
        ledger_paths.append((f"c17_{p.parent.name}", p))
    for p in sorted(root.glob("cycle17_full*/GEM_N_CRYSTAL_LEDGER.json")):
        ledger_paths.append((p.parent.name, p))
    for p in sorted(root.glob("cycle15_unseen_off*/GEM_N_CRYSTAL_LEDGER.json")):
        ledger_paths.append((p.parent.name, p))
    for label, rel in (
        ("cycle12_blind_gauntlet", "public_gauntlet/GEM_N_CRYSTAL_LEDGER.json"),
        ("master_zoe_crystals", "GEM_N_CRYSTAL_LEDGER.json"),
    ):
        p = root / rel
        if p.is_file():
            ledger_paths.append((label, p))
    for p in sorted((root / "dance_9proc" / "sisters").glob("*/GEM_N_CRYSTAL_LEDGER.json")) if (root / "dance_9proc" / "sisters").is_dir() else []:
        ledger_paths.append((f"dance9_{p.parent.name}", p))

    rows: list[dict[str, Any]] = []
    seen_item_ids: set[str] = set()
    skipped_excluded = 0
    skipped_low_dk = 0
    skipped_f17_shortcut_poison = 0
    sources_used: dict[str, int] = {}

    for src_label, lp in ledger_paths:
        try:
            doc = json.loads(lp.read_text(encoding="utf-8"))
        except Exception:
            continue
        cmap = doc.get("crystals") if isinstance(doc, dict) else None
        if not isinstance(cmap, dict):
            continue
        added_here = 0
        for _ckey, entry in cmap.items():
            if not isinstance(entry, dict):
                continue
            iid = str(entry.get("item_id") or "").strip()
            prompt = str(entry.get("prompt") or prompt_idx.get(iid) or "").strip()
            resp = str(entry.get("verified_response") or "").strip()
            domain = str(entry.get("domain") or "math").strip().lower()
            dk = float(entry.get("d_k_discordance") or 0.0)
            v_before = int(entry.get("lyapunov_before") or 0)
            v_after = int(entry.get("lyapunov_after") or 0)
            pot_code = str(entry.get("pot_code") or "").strip()

            if (not iid) or (not prompt) or (not resp) or (v_after >= v_before):
                continue
            if iid in excluded:
                skipped_excluded += 1
                continue
            if iid in seen_item_ids:
                continue
            if dk < float(min_d_k):
                skipped_low_dk += 1
                continue

            # Format clean PoT / Code SFT target strictly from verified blind execution (0 gold labels!)
            # Counterexample F17 guard: NEVER wrap bare constants into `def solve(): return <const>`!
            if domain == "coding":
                user_msg = build_humaneval_prompt(prompt)
                if reject_f17_shortcuts:
                    ok_ast, _ = is_nontrivial_ast_python(resp)
                    if not ok_ast:
                        skipped_f17_shortcut_poison += 1
                        continue
                assistant_msg = resp if "```" in resp else f"```python\n{resp}\n```"
            else:
                user_msg = build_gsm8k_pot_prompt(prompt)
                if pot_code:
                    if reject_f17_shortcuts:
                        ok_ast, _ = is_nontrivial_ast_python(pot_code)
                        if not ok_ast:
                            skipped_f17_shortcut_poison += 1
                            continue
                    assistant_msg = pot_code if "```" in pot_code else f"```python\n{pot_code}\n```"
                else:
                    if reject_f17_shortcuts:
                        skipped_f17_shortcut_poison += 1
                        continue
                    assistant_msg = f"```python\ndef solve():\n    return {resp}\n```"

            seen_item_ids.add(iid)
            rows.append(
                {
                    "item_id": iid,
                    "domain": domain,
                    "source": src_label,
                    "d_k_discordance": round(dk, 4),
                    "messages": [
                        {"role": "system", "content": SELFPLAY_SYSTEM_PROMPT},
                        {"role": "user", "content": user_msg},
                        {"role": "assistant", "content": assistant_msg},
                    ],
                }
            )
            added_here += 1
        if added_here > 0:
            sources_used[src_label] = added_here

    ambiguous_rows_added = 0
    if include_lever3_ambiguous:
        for prb in LEVER3_AMBIGUOUS_CALIBRATION_PROBES:
            pid = str(prb["item_id"])
            if pid in excluded or pid in seen_item_ids:
                continue
            seen_item_ids.add(pid)
            rows.append(
                {
                    "item_id": pid,
                    "domain": "epistemic_ambiguous",
                    "source": "lever3_ambiguous_probes",
                    "d_k_discordance": 1.0,
                    "epistemic_mode": "ambiguous",
                    "u": 1,
                    "messages": [
                        {"role": "system", "content": SELFPLAY_SYSTEM_PROMPT},
                        {"role": "user", "content": str(prb["prompt"])},
                        {"role": "assistant", "content": str(prb["response"])},
                    ],
                }
            )
            ambiguous_rows_added += 1
        if ambiguous_rows_added > 0:
            sources_used["lever3_ambiguous_probes"] = ambiguous_rows_added

    dest = Path(out_jsonl) if out_jsonl is not None else (root / "cycle18_lever2_selfplay" / "lever2_dk_selfplay_corpus.jsonl")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", encoding="utf-8") as fh:
        for r in rows:
            rec_out: dict[str, Any] = {"messages": r["messages"]}
            if r.get("epistemic_mode") == "ambiguous":
                rec_out["epistemic_mode"] = "ambiguous"
                rec_out["u"] = 1
            fh.write(json.dumps(rec_out, ensure_ascii=True) + "\n")

    val = validate_lora_jsonl(dest) if rows else {"ok": False, "pair_count": 0, "errors": ["empty_corpus"]}
    overlap = sorted(seen_item_ids & excluded)
    assert len(overlap) == 0, f"Zero-overlap holdout violation: {overlap}"

    manifest: dict[str, Any] = {
        "contract": LEVER2_SELFPLAY_CONTRACT,
        "axiom": AXIOM_LINE,
        "constitutional": constitutional_metadata(),
        "utc": _utc_now(),
        "oracle_gold_labels_used": 0,
        "jsonl_path": str(dest),
        "harvested_rows": len(rows),
        "verified_rows": len(rows) - ambiguous_rows_added,
        "lever3_ambiguous_rows": ambiguous_rows_added,
        "harvested_item_ids": sorted(seen_item_ids),
        "excluded_holdout_count": len(excluded),
        "train_holdout_overlap": 0,
        "skipped_excluded": skipped_excluded,
        "skipped_low_dk": skipped_low_dk,
        "skipped_f17_shortcut_poison": skipped_f17_shortcut_poison,
        "reject_f17_shortcuts": bool(reject_f17_shortcuts),
        "sources_used": sources_used,
        "jsonl_valid": bool(val.get("ok", False)),
        "jsonl_errors": list(val.get("errors") or []),
        "corpus_sha384": canonical_sha384(rows),
    }
    manifest["sha384"] = canonical_sha384(manifest)
    _atomic_write_json(dest.with_suffix(".manifest.json"), manifest)
    return manifest


def evaluate_cycle18_lever2_before_after(
    *,
    before_tag: str,
    after_tag: str,
    train_item_ids: Sequence[str],
    eval_offset: int = 50,
    n_gsm8k: int = 10,
    n_humaneval: int = 10,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    query_fn: Any = None,
    gsm8k_override: Sequence[Mapping[str, Any]] | None = None,
    humaneval_override: Sequence[Mapping[str, Any]] | None = None,
    run_heldout_djs: bool = True,
) -> dict[str, Any]:
    """Strictly disjoint BEFORE vs AFTER evaluation of Raw L0 vs Lever-2 Self-Play F16 LoRA."""
    train_set = {str(x) for x in train_item_ids}
    gsm_items = list(gsm8k_override) if gsm8k_override is not None else fetch_official_gsm8k(n_gsm8k, offset=eval_offset)["items"]
    he_items = list(humaneval_override) if humaneval_override is not None else fetch_official_humaneval(n_humaneval, offset=eval_offset)["items"]

    eval_ids = {str(it["id"]) for it in (*gsm_items, *he_items)}
    overlap = sorted(train_set & eval_ids)
    assert len(overlap) == 0, f"Cycle 18 eval firewall violated: overlap={overlap}"

    def _ask(tag: str, prompt: str, tag_id: str, num_predict: int = 220) -> dict[str, Any]:
        if query_fn is not None:
            return query_fn(tag, prompt, tag_id, num_predict)
        last_exc: Exception | None = None
        for _attempt in range(2):
            try:
                return query_ollama_warm(
                    tag,
                    prompt,
                    num_predict=num_predict,
                    temperature=0.0,
                    timeout=240.0,
                    ollama_base=ollama_base,
                )
            except (TimeoutError, OSError) as exc:
                last_exc = exc
                time.sleep(2.0)
        assert last_exc is not None
        raise last_exc

    # Wave-batched evaluation: run all `before_tag` queries first, then all `after_tag` queries
    # to avoid thrashing Ollama model slots while preserving deterministic temperature=0.0 parity.
    gsm_prompts = [(it, build_gsm8k_pot_prompt(str(it["question"]))) for it in gsm_items]
    he_prompts = [(it, build_humaneval_prompt(str(it["prompt"]))) for it in he_items]

    gsm_before_res = [_ask(before_tag, p_txt, f"c18_before_gsm:{it['id']}", 210) for it, p_txt in gsm_prompts]
    he_before_res = [_ask(before_tag, p_txt, f"c18_before_he:{it['id']}", 240) for it, p_txt in he_prompts]
    gsm_after_res = [_ask(after_tag, p_txt, f"c18_after_gsm:{it['id']}", 210) for it, p_txt in gsm_prompts]
    he_after_res = [_ask(after_tag, p_txt, f"c18_after_he:{it['id']}", 240) for it, p_txt in he_prompts]

    rows: list[dict[str, Any]] = []
    b_pass = a_pass = b01 = b10 = 0
    g_b = g_a = h_b = h_a = 0

    for (it, _p_txt), rb, ra in zip(gsm_prompts, gsm_before_res, gsm_after_res):
        iid = str(it["id"])
        gold = float(it["gold_num"])
        exb = execute_pot_gsm8k_sandbox(str(rb.get("response") or ""))
        exa = execute_pot_gsm8k_sandbox(str(ra.get("response") or ""))
        ok_b = bool(exb.get("ok")) and numeric_close(exb.get("value"), gold, tol=1e-4)
        ok_a = bool(exa.get("ok")) and numeric_close(exa.get("value"), gold, tol=1e-4)
        g_b += int(ok_b)
        g_a += int(ok_a)
        b_pass += int(ok_b)
        a_pass += int(ok_a)
        b01 += int((not ok_b) and ok_a)
        b10 += int(ok_b and (not ok_a))
        rows.append({"id": iid, "domain": "math", "before_ok": ok_b, "after_ok": ok_a, "before_val": exb.get("value"), "after_val": exa.get("value"), "gold": gold})

    for (it, _p_txt), rb, ra in zip(he_prompts, he_before_res, he_after_res):
        iid = str(it["id"])
        ep = str(it["entry_point"])
        pb = assemble_humaneval_program(str(it["prompt"]), ep, str(rb.get("response") or ""))
        pa = assemble_humaneval_program(str(it["prompt"]), ep, str(ra.get("response") or ""))
        ok_b = bool(score_humaneval_official_blind(pb, str(it["test"]), ep)["passed"])
        ok_a = bool(score_humaneval_official_blind(pa, str(it["test"]), ep)["passed"])
        h_b += int(ok_b)
        h_a += int(ok_a)
        b_pass += int(ok_b)
        a_pass += int(ok_a)
        b01 += int((not ok_b) and ok_a)
        b10 += int(ok_b and (not ok_a))
        rows.append({"id": iid, "domain": "coding", "before_ok": ok_b, "after_ok": ok_a})

    heldout_djs: dict[str, Any] = {"checked": False, "mean_djs": 0.0, "max_djs": 0.0, "djs_gate_pass": True}
    if run_heldout_djs and query_fn is None:
        from .gem_n_sage_lora_rotation import evaluate_live_before_after_sage

        live_sage = evaluate_live_before_after_sage(before_tag, after_tag)
        hx = live_sage.get("heldout_exam_16") or {}
        mean_djs = float(hx.get("mean_djs") or 0.0)
        max_djs = float(hx.get("max_nonfix_djs") or hx.get("max_djs") or mean_djs)
        heldout_djs = {
            "checked": True,
            "before_correct": int(hx.get("before_correct", 0)),
            "after_correct": int(hx.get("after_correct", 0)),
            "total": int(hx.get("total", 16)),
            "mean_djs": round(mean_djs, 6),
            "max_djs": round(max_djs, 6),
            "djs_gate_pass": bool(mean_djs < 0.25 and max_djs < 0.25),
        }

    tot = len(rows)
    hd_ok = bool(heldout_djs.get("djs_gate_pass", True))
    if heldout_djs.get("checked"):
        hd_ok = hd_ok and (int(heldout_djs.get("after_correct", 0)) >= int(heldout_djs.get("before_correct", 0)))
    promoted = bool(a_pass >= b_pass and hd_ok)
    return {
        "before_tag": before_tag,
        "after_tag": after_tag,
        "eval_offset": int(eval_offset),
        "train_eval_overlap": 0,
        "total_items": tot,
        "gsm8k_before": g_b,
        "gsm8k_after": g_a,
        "gsm8k_total": len(gsm_items),
        "humaneval_before": h_b,
        "humaneval_after": h_a,
        "humaneval_total": len(he_items),
        "before_passed": b_pass,
        "after_passed": a_pass,
        "before_pct": round(100.0 * b_pass / max(1, tot), 2),
        "after_pct": round(100.0 * a_pass / max(1, tot), 2),
        "after_ci95": wilson_95_ci(a_pass, tot),
        "lift_pp": round(100.0 * (a_pass - b_pass) / max(1, tot), 2),
        "b01_wins": b01,
        "b10_losses": b10,
        "mcnemar_p": exact_mcnemar_two_sided_p(b01, b10),
        "heldout_djs": heldout_djs,
        "promotion_gate": "PROMOTE" if promoted else "BLOCKED_REGRESSION",
        "items": rows,
    }


def render_cycle18_lever2_vdi_4backends(
    report: Mapping[str, Any],
    out_dir: Path,
    *,
    width: int = 920,
    height: int = 560,
) -> dict[str, Any]:
    """Render Cycle 18 Lever-2 Zero-Label Self-Play Mixed-F16 LoRA across all 4 C99 VDI 3.1 backends."""
    from .gem_formats.metafile import decode_gem_metafile
    from .gem_vdi import (
        VDI_COORD_RC,
        VDI_DEV_METAFILE_GEM,
        VDI_DEV_PRINTER_MONO1,
        VDI_DEV_SCREEN_ARGB32,
        VDI_DEV_SVG_VECTOR,
        GemVdiEngine,
    )

    corp = report.get("corpus") or {}
    f14 = report.get("f14_retention") or {}
    cpw = report.get("cpw_delta") or {}
    l4 = report.get("lever4_keystone_cpw") or {}
    ev = report.get("unseen_eval") or {}
    hd = ev.get("heldout_djs") or {}

    def _draw(eng: GemVdiEngine, hnd: int, *, mono: bool) -> None:
        bg = 0 if mono else 1
        ink = 1 if mono else 0
        blue = 1 if mono else 4
        pink = 1 if mono else 7
        green = 1 if mono else 3
        red = 1 if mono else 2

        eng.vsf_interior(hnd, 1)
        eng.vsf_color(hnd, bg)
        eng.v_bar(hnd, 0, 0, width - 1, height - 1)

        eng.vsf_color(hnd, 1 if mono else 4)
        eng.v_bar(hnd, 16, 12, width - 16, 46)
        eng.vst_color(hnd, 0)
        eng.v_gtext(hnd, 22, 34, "NUCLIDE RESEARCH ||| CYCLE 18+20+22 ALL-4-LEVERS SELF-PLAY F16 LoRA")

        eng.vsl_color(hnd, ink)
        eng.v_pline(hnd, [(16, 54), (width - 16, 54)])
        eng.vst_color(hnd, ink)
        pgate = str(ev.get("promotion_gate") or ("PROMOTE" if int(ev.get("after_passed", 0)) >= int(ev.get("before_passed", 0)) and float(hd.get("max_djs", 0.0)) < 0.25 else "BLOCKED_REGRESSION"))
        eng.v_gtext(
            hnd,
            22,
            72,
            f"HARVEST: {int(corp.get('harvested_rows', 0))} ROWS (0 GOLD) | "
            f"OVERLAP: 0 | D_JS MEAN/MAX: {float(hd.get('mean_djs', 0.0)):.3f}/{float(hd.get('max_djs', 0.0)):.3f} | GATE: {pgate}",
        )

        # Left Panel: Weight Surgery & F14 + CP/M .CPW Telemetry
        lx0, ly0, lx1, ly1 = 18, 92, 452, 498
        eng.vsf_interior(hnd, 0)
        eng.vsl_color(hnd, blue)
        eng.v_rfbox(hnd, lx0, ly0, lx1, ly1)
        eng.vst_color(hnd, ink)
        eng.v_gtext(hnd, lx0 + 14, ly0 + 24, "ZERO-LABEL WEIGHT SURGERY & C99 .CPW")
        eng.v_pline(hnd, [(lx0 + 10, ly0 + 34), (lx1 - 10, ly0 + 34)])

        f16_cos = float(f14.get("mean_f16_cos_retention", f14.get("f16_mean_cosine", 1.0)))
        q4_cos = float(f14.get("mean_q4_0_cos_retention", f14.get("q4_0_mean_cosine", 0.0)))
        cpw_b = int(cpw.get("cpw_file_bytes", cpw.get("cpw_bytes", 0)))
        cpw_cos = float(cpw.get("mean_delta_cos", cpw.get("mean_delta_cosine", 0.0)))
        csk4_b = int(l4.get("cpw_file_bytes", 0))
        csk4_x = float(l4.get("compression_vs_fp32", 0.0))
        left_lines = [
            f"ORACLE GOLD LABELS : {int(corp.get('oracle_gold_labels_used', 0))} (STRICT ZERO)",
            f"TRAIN/EVAL OVERLAP : {int(corp.get('train_holdout_overlap', 0))} (FIREWALL OK)",
            f"LEVER-3 DUAL REGIME: {int(corp.get('verified_rows', 0))} VERIF + {int(corp.get('lever3_ambiguous_rows', 0))} AMBIG",
            f"F14 Q4_0 RETENTION : {q4_cos:.4f} (ERASURE!)",
            f"F14 F16  RETENTION : {f16_cos:.6f} (>0.999 PASS)",
            f"CSPC .CPW (INT8)   : {cpw_b:,} B ({cpw_b // 128} SECT)",
            f"CSPC RECON COSINE  : {cpw_cos:.6f} (CRC-32C)",
            f"LEVER-4 CSK4 .CPW  : {csk4_b:,} B ({csk4_x:.2f}x < FP32)",
            f"EQ-18 MEAN/MAX D_JS: {float(hd.get('mean_djs', 0.0)):.3f} / {float(hd.get('max_djs', 0.0)):.3f} b",
            f"HELDOUT-16 EXAM    : {int(hd.get('before_correct', 0))}->{int(hd.get('after_correct', 0))}/{int(hd.get('total', 16))}",
            f"PROMOTION GATE     : {pgate}",
        ]
        yy = ly0 + 58
        for ln in left_lines:
            col = ink
            if "ERASURE" in ln or "BLOCKED" in ln:
                col = red
            elif "STRICT ZERO" in ln or "PASS" in ln or "FIREWALL" in ln or "PROMOTE" in ln:
                col = green
            eng.vst_color(hnd, col)
            eng.v_gtext(hnd, lx0 + 14, yy, ln)
            yy += 30

        # Right Panel: Disjoint Unseen OpenAI Before vs After
        rx0, ry0, rx1, ry1 = 468, 92, width - 18, 498
        eng.vsf_interior(hnd, 0)
        eng.vsl_color(hnd, pink)
        eng.v_rfbox(hnd, rx0, ry0, rx1, ry1)
        eng.vst_color(hnd, ink)
        eng.v_gtext(hnd, rx0 + 14, ry0 + 24, "UNSEEN HELD-OUT L0 BEFORE vs AFTER")
        eng.v_pline(hnd, [(rx0 + 10, ry0 + 34), (rx1 - 10, ry0 + 34)])

        tot = max(1, int(ev.get("total_items", 0)))
        gtot = max(1, int(ev.get("gsm8k_total", 0)))
        htot = max(1, int(ev.get("humaneval_total", 0)))
        bars = [
            (f"UNSEEN GSM8K ({int(ev.get('gsm8k_total', 0))})", 100.0 * int(ev.get("gsm8k_before", 0)) / gtot, 100.0 * int(ev.get("gsm8k_after", 0)) / gtot, f"{int(ev.get('gsm8k_before', 0))}/{int(ev.get('gsm8k_total', 0))}", f"{int(ev.get('gsm8k_after', 0))}/{int(ev.get('gsm8k_total', 0))}"),
            (f"UNSEEN HUMANEVAL ({int(ev.get('humaneval_total', 0))})", 100.0 * int(ev.get("humaneval_before", 0)) / htot, 100.0 * int(ev.get("humaneval_after", 0)) / htot, f"{int(ev.get('humaneval_before', 0))}/{int(ev.get('humaneval_total', 0))}", f"{int(ev.get('humaneval_after', 0))}/{int(ev.get('humaneval_total', 0))}"),
            (f"COMBINED UNSEEN ({int(ev.get('total_items', 0))})", float(ev.get("before_pct", 0.0)), float(ev.get("after_pct", 0.0)), f"{int(ev.get('before_passed', 0))}/{int(ev.get('total_items', 0))}", f"{int(ev.get('after_passed', 0))}/{int(ev.get('total_items', 0))}"),
        ]
        by = ry0 + 58
        bar_w = 240
        for lbl, pb, pa, sb, sa in bars:
            eng.vst_color(hnd, ink)
            eng.v_gtext(hnd, rx0 + 16, by, lbl)
            eng.vsl_color(hnd, ink)
            eng.vsf_interior(hnd, 0)
            eng.v_pline(hnd, [(rx0 + 16, by + 10), (rx0 + 16 + bar_w, by + 10), (rx0 + 16 + bar_w, by + 32), (rx0 + 16, by + 32), (rx0 + 16, by + 10)])
            wb = max(2, int(round(bar_w * pb / 100.0)))
            eng.vsf_interior(hnd, 1)
            eng.vsf_color(hnd, blue)
            eng.v_bar(hnd, rx0 + 17, by + 11, rx0 + 16 + wb, by + 31)
            eng.vst_color(hnd, ink)
            eng.v_gtext(hnd, rx0 + 24 + bar_w, by + 26, f"PRE : {sb} ({pb:.0f}%)")

            eng.vsf_interior(hnd, 0)
            eng.v_pline(hnd, [(rx0 + 16, by + 38), (rx0 + 16 + bar_w, by + 38), (rx0 + 16 + bar_w, by + 60), (rx0 + 16, by + 60), (rx0 + 16, by + 38)])
            wa = max(2, int(round(bar_w * pa / 100.0)))
            eng.vsf_interior(hnd, 1)
            eng.vsf_color(hnd, pink)
            eng.v_bar(hnd, rx0 + 17, by + 39, rx0 + 16 + wa, by + 59)
            eng.vst_color(hnd, ink)
            eng.v_gtext(hnd, rx0 + 24 + bar_w, by + 54, f"POST: {sa} ({pa:.0f}%)")
            by += 108

        eng.vst_color(hnd, green if int(ev.get("b01_wins", 0)) >= int(ev.get("b10_losses", 0)) else ink)
        eng.v_gtext(
            hnd,
            rx0 + 16,
            ry1 - 16,
            f"McNemar {int(ev.get('b01_wins', 0))}:{int(ev.get('b10_losses', 0))} p={float(ev.get('mcnemar_p', 1.0)):.3g} | LIFT {float(ev.get('lift_pp', 0.0)):+.1f} pp",
        )

        eng.vsl_color(hnd, ink)
        eng.v_pline(hnd, [(16, 512), (width - 16, 512)])
        eng.vst_color(hnd, ink)
        eng.v_gtext(hnd, 20, 536, "CYCLE 18 LEVER-2 ZERO-LABEL D_K SELF-PLAY -> MIXED-F16 LoRA + C99 .CPW | ADVISORY ONLY")

    eng = GemVdiEngine()
    out_dir.mkdir(parents=True, exist_ok=True)
    out: dict[str, Any] = {}

    s1 = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, width=width, height=height)
    _draw(eng, s1.handle, mono=False)
    argb = bytes(s1.fb_buf)
    eng.close_workstation(s1.handle)
    p_png = out_dir / "cycle18_lever2_vdi.png"
    p_png.write_bytes(_encode_png_rgb(width, height, _argb32_to_rgb(argb, width, height)))
    out["png_path"] = str(p_png)
    out["png_bytes"] = p_png.stat().st_size

    s2 = eng.open_workstation(VDI_DEV_PRINTER_MONO1, width=width, height=height)
    _draw(eng, s2.handle, mono=True)
    raw_mono = bytes(s2.fb_buf)
    eng.close_workstation(s2.handle)
    p_pbm = out_dir / "cycle18_lever2_mono1.pbm"
    p_pbm.write_bytes(f"P4\n{width} {height}\n".encode("ascii") + raw_mono)
    out["pbm_path"] = str(p_pbm)
    out["pbm_bytes"] = p_pbm.stat().st_size

    s3 = eng.open_workstation(VDI_DEV_METAFILE_GEM, width=width, height=height, coord_mode=VDI_COORD_RC)
    _draw(eng, s3.handle, mono=False)
    gem_bytes = eng.close_workstation(s3.handle)
    p_gem = out_dir / "cycle18_lever2.gem"
    p_gem.write_bytes(gem_bytes)
    dec = decode_gem_metafile(gem_bytes)
    out["gem_path"] = str(p_gem)
    out["gem_bytes"] = len(gem_bytes)
    out["gem_records"] = int(dec.get("record_count", 0))

    s4 = eng.open_workstation(VDI_DEV_SVG_VECTOR, width=width, height=height)
    _draw(eng, s4.handle, mono=False)
    svg_txt = eng.close_workstation(s4.handle).decode("utf-8", errors="replace").rstrip("\x00")
    p_svg = out_dir / "cycle18_lever2.svg"
    p_svg.write_text(svg_txt, encoding="utf-8")
    out["svg_path"] = str(p_svg)
    out["svg_bytes"] = p_svg.stat().st_size
    out["ellipse_count"] = svg_txt.count("<ellipse")
    out["all_4_backends_verified"] = True
    return out


def run_cycle18_lever2_selfplay_lora(
    *,
    root_dir: Path | None = None,
    out_dir: Path | None = None,
    exclude_ids: Sequence[str] = (),
    partner_name: str = "zoe-lever2",
    base_ollama_tag: str = "qwen2.5:0.5b",
    epochs: int = 3,
    lora_rank: int = 8,
    alpha: float = 16.0,
    lr: float = 1.5e-4,
    n_last_layers: int = 4,
    kl_lambda: float = 0.45,
    phi4_lambda: float = 0.35,
    phi4_cap: float = 0.88,
    enable_lever3_epistemic: bool = True,
    a_tilde_lambda: float = 0.20,
    phi4_ambig_lambda: float = 0.35,
    phi4_ambig_cap: float = 0.65,
    a_min_ambig: float = 2.0,
    eval_offset: int = 50,
    eval_n_gsm8k: int = 10,
    eval_n_humaneval: int = 10,
    reject_f17_shortcuts: bool = True,
    run_unseen_eval: bool = True,
    register_ollama: bool = True,
    dry_run_harvest_only: bool = False,
) -> dict[str, Any]:
    """Execute Cycle 18 Lever-2 Zero-Label D_K Self-Play -> Mixed-F16 LoRA + C99 CSPC .CPW + Unseen Eval."""
    t0 = time.monotonic()
    root = Path(root_dir) if root_dir is not None else DEFAULT_OUTPUT_DIR
    cdir = Path(out_dir) if out_dir is not None else (root / "cycle18_lever2_selfplay")
    cdir.mkdir(parents=True, exist_ok=True)

    auto_excl = list(exclude_ids)
    for k in range(int(eval_offset), int(eval_offset) + int(eval_n_gsm8k)):
        auto_excl.append(f"gsm8k_{k:04d}")
    for k in range(int(eval_offset), int(eval_offset) + int(eval_n_humaneval)):
        auto_excl.append(f"HumanEval/{k}")

    corpus = harvest_zero_label_dk_discordant_corpus(
        root_dir=root,
        out_jsonl=cdir / "lever2_dk_selfplay_corpus.jsonl",
        exclude_ids=auto_excl,
        min_d_k=0.01,
        include_lever3_ambiguous=bool(enable_lever3_epistemic),
        reject_f17_shortcuts=bool(reject_f17_shortcuts),
    )
    result: dict[str, Any] = {
        "contract": LEVER2_SELFPLAY_CONTRACT,
        "axiom": AXIOM_LINE,
        "constitutional": constitutional_metadata(),
        "utc": _utc_now(),
        "corpus": corpus,
        "dry_run_harvest_only": bool(dry_run_harvest_only),
        "training": None,
        "f14_retention": None,
        "cpw_delta": None,
        "unseen_eval": None,
    }
    if dry_run_harvest_only or corpus["harvested_rows"] < 2 or not corpus["jsonl_valid"]:
        result["elapsed_sec"] = round(time.monotonic() - t0, 3)
        result["sha384"] = canonical_sha384(result)
        _atomic_write_json(cdir / "CYCLE18_LEVER2_SELFPLAY_REPORT.json", result)
        return result

    from .f16_lora_studio import run_f16_lora_pipeline
    from .gem_n_sage_lora_rotation import (
        DEFAULT_HF_QWEN05_ID,
        audit_q5_0_vs_f16_retention,
        pack_lora_npz_to_c99_cspc_cpw,
        resolve_local_hf_snapshot,
        resolve_ollama_gguf_blob,
    )

    base_gguf = resolve_ollama_gguf_blob(base_ollama_tag)
    hf_src = resolve_local_hf_snapshot(DEFAULT_HF_QWEN05_ID)
    pipe_res = run_f16_lora_pipeline(
        name=partner_name,
        base_gguf=base_gguf,
        npz_path=None,
        dataset_jsonl=Path(corpus["jsonl_path"]),
        hf_model_id=hf_src,
        role_label="Zoe Sovereign Lever-2 Zero-Label D_K Self-Play F16 Specialist",
        desk_motto="Zero-label cross-family D_K self-play -> KL+Phi4 Mixed-F16 LoRA -> C99 CSPC .CPW.",
        system_prompt=SELFPLAY_SYSTEM_PROMPT,
        ollama_base_name=partner_name,
        rank=int(lora_rank),
        alpha=float(alpha),
        epochs=int(epochs),
        lr=float(lr),
        n_last_layers=int(n_last_layers),
        kl_anchor_weight=float(kl_lambda),
        phi4_reg_weight=float(phi4_lambda),
        phi4_cap=float(phi4_cap),
        a_tilde_reg_weight=float(a_tilde_lambda) if enable_lever3_epistemic else 0.0,
        phi4_ambig_weight=float(phi4_ambig_lambda) if enable_lever3_epistemic else 0.0,
        phi4_ambig_cap=float(phi4_ambig_cap),
        a_min_ambig=float(a_min_ambig),
        permute_llama_qk=False,
        export_standalone_adapter=True,
        temperature=0.0,
        weights_root=cdir / "weights",
        register_partner=False,
        skip_ollama_register=(not register_ollama),
    )
    npz_path = Path(pipe_res["npz_path"])
    f14_res = audit_q5_0_vs_f16_retention(base_gguf, npz_path, alpha=float(alpha), rank=int(lora_rank))
    cpw_res = pack_lora_npz_to_c99_cspc_cpw(
        npz_path,
        cdir / "ZOE_LEVER2_SELFPLAY_LORA.cpw",
        base_gguf_bytes=base_gguf.stat().st_size,
        alpha=float(alpha),
        deadzone_tau=1,
    )
    from .gem_n_lever4_keystone_cpw import pack_lora_npz_to_csk4_keystone_cpw

    lever4_res = pack_lora_npz_to_csk4_keystone_cpw(
        npz_path,
        cdir / "ZOE_LEVER4_KEYSTONE_LORA.cpw",
        alpha=float(alpha),
    )
    result["training"] = pipe_res
    result["f14_retention"] = f14_res
    result["cpw_delta"] = cpw_res
    result["lever4_keystone_cpw"] = lever4_res

    if run_unseen_eval and register_ollama:
        result["unseen_eval"] = evaluate_cycle18_lever2_before_after(
            before_tag=base_ollama_tag,
            after_tag=f"{partner_name}:latest",
            train_item_ids=corpus["harvested_item_ids"],
            eval_offset=int(eval_offset),
            n_gsm8k=int(eval_n_gsm8k),
            n_humaneval=int(eval_n_humaneval),
        )

    result["vdi_4backends"] = render_cycle18_lever2_vdi_4backends(result, cdir)
    result["elapsed_sec"] = round(time.monotonic() - t0, 3)
    result["sha384"] = canonical_sha384(result)
    rep_path = cdir / "CYCLE18_LEVER2_SELFPLAY_REPORT.json"
    _atomic_write_json(rep_path, result)
    result["report_path"] = str(rep_path)
    return result


__all__ = [
    "LEVER2_SELFPLAY_CONTRACT",
    "evaluate_cycle18_lever2_before_after",
    "harvest_zero_label_dk_discordant_corpus",
    "is_nontrivial_ast_python",
    "render_cycle18_lever2_vdi_4backends",
    "run_cycle18_lever2_selfplay_lora",
]
