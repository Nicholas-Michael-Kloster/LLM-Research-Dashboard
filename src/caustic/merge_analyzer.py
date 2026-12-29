"""Zero-token Ground-Truth Relational Synthesis Engine for GEM Merge pane.

Evaluates 2+ user-dropped telemetry rows from IMMUTABLE RECORD (SHA-384) traces
without inventing claims or fabricating patterns across unrelated records.

Relational Gate (Halbwachs loop-free 0-token classifier):
1. Disjoint Selection (0 shared item_id, model, or benchmark axes) ->
   SELECTIVE ABSTENTION (DISJOINT): explicitly refuses synthetic cross-row claims.
2. Same Item, Multiple Models ->
   Cross-Family Discordance, pairwise Jensen-Shannon divergence D_JS, and
   unlabeled peer-disagreement capture diagnosis.
3. Same Model + Same Item (multiple seqs) ->
   Sequential / Checkpoint Drift (outcome flip, Delta Phi_4, Delta A_tau, D_JS).
4. Same Model, Multiple Items ->
   Behavioral Failure-Boundary Separator (exact 1D counterfactual Phi_4 / A_tau
   threshold cut, Overconfident Error overlap check, Clean-vs-Fault-Trap shift).
5. Multi-Model Cohort Sub-Matrix ->
   Per-model verified accuracy, selective risk on COMMIT rows, and paired McNemar
   discordant flip counts across overlapping item_ids (with explicit unpaired warning
   whenever item_ids do not overlap).

Constitutional invariants:
- advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
- Zero U+2014 em dashes, 100% grounded empirical metrics.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Mapping, Sequence

from .plain_interpreter import parse_event_signals
from .stream_format import extract_simplex_bars

MERGE_DND_PREFIX = "gem-merge-seqs:"


def encode_merge_drag_payload(seqs: Sequence[int]) -> str:
    """Encode 1+ integer sequence IDs as a Wayland/X11-safe UTF-8 drag payload."""
    cleaned: list[str] = []
    seen: set[int] = set()
    for raw in seqs:
        try:
            val = int(raw)
        except (TypeError, ValueError):
            continue
        if val > 0 and val not in seen:
            seen.add(val)
            cleaned.append(str(val))
    return MERGE_DND_PREFIX + ",".join(cleaned)


def decode_merge_drag_payload(text: str | None) -> list[int]:
    """Decode sequence IDs from a drag-and-drop payload string."""
    if not text:
        return []
    raw = str(text).strip()
    if raw.startswith(MERGE_DND_PREFIX):
        raw = raw[len(MERGE_DND_PREFIX):].strip()
    elif raw.startswith("{"):
        try:
            obj = json.loads(raw)
            if isinstance(obj, Mapping) and obj.get("seq") is not None:
                val = int(obj["seq"])
                return [val] if val > 0 else []
        except Exception:
            return []
    out: list[int] = []
    seen: set[int] = set()
    for part in raw.replace(";", ",").replace(" ", ",").split(","):
        tok = part.strip().lstrip("#")
        if not tok:
            continue
        try:
            val = int(tok)
        except ValueError:
            continue
        if val > 0 and val not in seen:
            seen.add(val)
            out.append(val)
    return out


def _clean(text: str) -> str:
    return str(text).replace("\u2014", " - ")


def _event_sha384(ev: Mapping[str, Any]) -> str:
    for key in ("sha384", "event_sha384", "record_sha384", "receipt_sha384"):
        val = ev.get(key)
        if isinstance(val, str) and len(val.strip()) >= 12:
            return val.strip()
    canon = json.dumps(dict(ev), sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha384(canon).hexdigest()


def _extract_simplex_map(ev: Mapping[str, Any]) -> dict[str, float]:
    bars = extract_simplex_bars(ev)
    if not bars:
        return {}
    raw: dict[str, float] = {}
    for b in bars:
        opt = str(b.get("option") or "").strip()
        try:
            p = float(b.get("prob", 0.0))
        except (TypeError, ValueError):
            p = 0.0
        if opt and p >= 0.0:
            raw[opt] = p
    tot = math.fsum(raw.values())
    if tot <= 0.0:
        return {}
    if tot > 1.0001:
        return {k: v / tot for k, v in raw.items()}
    return raw


def jensen_shannon_divergence_bits(p_map: Mapping[str, float], q_map: Mapping[str, float]) -> float | None:
    """Exact bounded Jensen-Shannon divergence D_JS in [0, 1] bits over recorded simplex bars.

    Includes an explicit residual mass bucket '__other__' when top-K probabilities sum < 1
    so truncated top-K simplices remain proper probability distributions.
    """
    if not p_map or not q_map:
        return None
    keys = sorted(set(p_map.keys()) | set(q_map.keys()))
    p_sum = math.fsum(max(0.0, float(p_map.get(k, 0.0))) for k in keys)
    q_sum = math.fsum(max(0.0, float(q_map.get(k, 0.0))) for k in keys)
    if p_sum <= 0.0 or q_sum <= 0.0:
        return None

    p_vec = [max(0.0, float(p_map.get(k, 0.0))) for k in keys]
    q_vec = [max(0.0, float(q_map.get(k, 0.0))) for k in keys]
    if p_sum < 0.999 or q_sum < 0.999:
        p_vec.append(max(0.0, 1.0 - min(1.0, p_sum)))
        q_vec.append(max(0.0, 1.0 - min(1.0, q_sum)))
    else:
        p_vec = [v / p_sum for v in p_vec]
        q_vec = [v / q_sum for v in q_vec]

    kl_pm = 0.0
    kl_qm = 0.0
    for pv, qv in zip(p_vec, q_vec):
        mv = 0.5 * (pv + qv)
        if mv <= 0.0:
            continue
        if pv > 0.0:
            kl_pm += pv * math.log2(pv / mv)
        if qv > 0.0:
            kl_qm += qv * math.log2(qv / mv)
    d_js = 0.5 * (kl_pm + kl_qm)
    return max(0.0, min(1.0, d_js))


def normalize_trace_row(ev: Mapping[str, Any], *, tau_default: float = 0.12) -> dict[str, Any]:
    """Extract normalized, read-only ground-truth fields from one immutable trace event."""
    sig = parse_event_signals(ev)
    seq = int(ev.get("seq") or 0)
    model = str(ev.get("model") or ev.get("arm") or ev.get("source") or "").strip()
    item_id = str(ev.get("item_id") or ev.get("case_id") or "").strip()
    benchmark = str(ev.get("benchmark") or ev.get("domain") or ev.get("stratum") or ev.get("split") or "").strip()
    phase = str(ev.get("phase") or "").strip()

    pred = str(sig.get("pred") or "").strip()
    gold = str(sig.get("gold") or "").strip()
    action = str(ev.get("action") or ev.get("gate_action") or ev.get("decision") or "").strip()
    abstained = (
        "ABSTAIN" in action.upper()
        or "GATHER_MORE" in action.upper()
        or pred.upper().startswith("[ABST")
        or bool(ev.get("abstained"))
    )

    correct: bool | None = None
    if isinstance(ev.get("correct"), bool):
        correct = bool(ev["correct"])
    elif isinstance(sig.get("passed"), bool):
        correct = bool(sig["passed"])
    elif pred and gold and not abstained:
        correct = (pred == gold)

    phi4: float | None = None
    for k in ("phi4", "phi_4"):
        if isinstance(ev.get(k), (int, float)):
            phi4 = float(ev[k])
            break

    a_tau: int | None = None
    if isinstance(ev.get("a_tau"), (int, float)):
        a_tau = int(ev["a_tau"])
    elif isinstance(sig.get("a05"), int):
        a_tau = int(sig["a05"])

    p1 = sig.get("p1") if isinstance(sig.get("p1"), (int, float)) else None
    simplex = _extract_simplex_map(ev)
    tau = float(ev.get("tau", tau_default)) if isinstance(ev.get("tau"), (int, float)) else tau_default

    if abstained:
        verdict = "ABSTAIN"
    elif correct is True:
        verdict = "OK"
    elif correct is False:
        verdict = "MISS"
    else:
        verdict = "OBS"

    return {
        "seq": seq,
        "model": model,
        "item_id": item_id,
        "benchmark": benchmark,
        "phase": phase,
        "pred": pred,
        "gold": gold,
        "correct": correct,
        "abstained": abstained,
        "action": action or ("ABSTAIN" if abstained else "COMMIT"),
        "verdict": verdict,
        "a_tau": a_tau,
        "phi4": phi4,
        "p1": p1,
        "tau": tau,
        "is_trap": bool(sig.get("is_trap")),
        "condition": str(sig.get("condition") or ""),
        "condition_label": str(sig.get("condition_label") or ""),
        "simplex": simplex,
        "sha384": _event_sha384(ev),
    }


def _bundle_sha384(rows: Sequence[Mapping[str, Any]]) -> str:
    joined = "|".join(f"{r.get('seq')}:{r.get('sha384')}" for r in rows)
    return hashlib.sha384(joined.encode("utf-8")).hexdigest()


def _max_pairwise_djs(rows: Sequence[Mapping[str, Any]]) -> tuple[float | None, tuple[int, int] | None]:
    best: float | None = None
    best_pair: tuple[int, int] | None = None
    n = len(rows)
    for i in range(n):
        si = rows[i].get("simplex") or {}
        if not si:
            continue
        for j in range(i + 1, n):
            sj = rows[j].get("simplex") or {}
            if not sj:
                continue
            d = jensen_shannon_divergence_bits(si, sj)
            if d is not None and (best is None or d > best):
                best = d
                best_pair = (int(rows[i]["seq"]), int(rows[j]["seq"]))
    return best, best_pair


def _find_1d_gate_separator(
    ok_rows: Sequence[Mapping[str, Any]],
    miss_rows: Sequence[Mapping[str, Any]],
) -> str:
    """Test whether recorded Phi_4 or A_tau cleanly separates Verified Correct vs Incorrect rows."""
    ok_phi = [float(r["phi4"]) for r in ok_rows if isinstance(r.get("phi4"), (int, float))]
    ms_phi = [float(r["phi4"]) for r in miss_rows if isinstance(r.get("phi4"), (int, float))]
    ok_at = [int(r["a_tau"]) for r in ok_rows if isinstance(r.get("a_tau"), int)]
    ms_at = [int(r["a_tau"]) for r in miss_rows if isinstance(r.get("a_tau"), int)]

    if ok_phi and ms_phi:
        min_ok = min(ok_phi)
        max_ms = max(ms_phi)
        if max_ms < min_ok:
            cut = 0.5 * (max_ms + min_ok)
            return (
                f"Exact Phi_4 separator exists at theta={cut:.3f}: catches {len(ms_phi)}/{len(ms_phi)} "
                f"Incorrect rows (max miss Phi_4={max_ms:.3f}) with 0/{len(ok_phi)} lost passes "
                f"(min pass Phi_4={min_ok:.3f})."
            )
        # Check partial separation at min_ok
        caught = sum(1 for v in ms_phi if v < min_ok)
        overconf = sum(
            1
            for r in miss_rows
            if (isinstance(r.get("phi4"), (int, float)) and float(r["phi4"]) >= 0.80)
            or r.get("a_tau") == 1
        )
        if overconf > 0:
            return (
                f"Overconfident Error overlap: {overconf}/{len(miss_rows)} misses occurred at high sharpness "
                f"(Phi_4 >= 0.80 or A_tau = 1, max miss Phi_4={max_ms:.3f} >= min pass Phi_4={min_ok:.3f}). "
                f"A Phi_4 < {min_ok:.3f} gate catches {caught}/{len(ms_phi)} misses at 0 false abstentions; "
                f"remaining high-sharpness errors require Cross-Family Discordance."
            )

    if ok_at and ms_at:
        max_ok_a = max(ok_at)
        min_ms_a = min(ms_at)
        if min_ms_a > max_ok_a:
            return (
                f"Exact Multi-Modal Support separator: A_tau >= {min_ms_a} catches "
                f"{len(ms_at)}/{len(ms_at)} misses with 0/{len(ok_at)} false abstentions."
            )
    return "Insufficient overlapping Phi_4 / A_tau telemetry across passes and misses to fit a 1D threshold cut."


def synthesize_merged_events(
    events: Sequence[Mapping[str, Any]],
    *,
    tau_default: float = 0.12,
) -> dict[str, Any]:
    """Deterministically synthesize 0, 1, or 2+ merged trace rows with 100% ground truth."""
    deduped: list[dict[str, Any]] = []
    seen_seqs: set[int] = set()
    for idx, ev in enumerate(events):
        if not isinstance(ev, Mapping):
            continue
        row = normalize_trace_row(ev, tau_default=tau_default)
        key = row["seq"] if row["seq"] > 0 else -(idx + 1)
        if key in seen_seqs:
            continue
        seen_seqs.add(key)
        deduped.append(row)

    k = len(deduped)
    if k == 0:
        return {
            "count": 0,
            "regime": "empty",
            "verdict_tag": "READY",
            "verdict_tone": "info",
            "headline": "Drag & drop",
            "shared_invariant": "",
            "emergent_signal": "",
            "ground_truth_ledger": "",
            "allow_llm_narration": False,
            "bundle_sha384": "",
            "rows": [],
            "constitutional": {
                "advisory_only": True,
                "clinical_action_authorized": False,
                "cure_claim": False,
                "wet_lab_validation_required": True,
                "sentience_claimed": False,
                "zoe_clone_claimed": False,
                "l5_agi_qualified": False,
            },
        }

    bundle_hash = _bundle_sha384(deduped)
    if k == 1:
        r = deduped[0]
        m_lbl = r["model"] or r["phase"] or "trace"
        i_lbl = r["item_id"] or r["benchmark"] or f"seq #{r['seq']}"
        return {
            "count": 1,
            "regime": "single",
            "verdict_tag": "1 ROW STAGED",
            "verdict_tone": "info",
            "headline": _clean(f"Staged #{r['seq']} ({m_lbl} on {i_lbl}) - drag & drop 1+ more row to synthesize."),
            "shared_invariant": _clean(f"Single trace #{r['seq']} (sha384:{r['sha384'][:12]}..)."),
            "emergent_signal": "Drop a second trace row from All, By Model, Discordant, or Peer Compare to compute relational invariants.",
            "ground_truth_ledger": _clean(
                f"verdict={r['verdict']}, pred={r['pred'] or '-'}, gold={r['gold'] or '-'}, "
                f"A_tau={r['a_tau'] if r['a_tau'] is not None else '-'}, "
                f"Phi_4={f'{r['phi4']:.3f}' if r['phi4'] is not None else '-'}."
            ),
            "allow_llm_narration": False,
            "bundle_sha384": bundle_hash,
            "rows": deduped,
            "constitutional": {
                "advisory_only": True,
                "clinical_action_authorized": False,
                "cure_claim": False,
                "wet_lab_validation_required": True,
                "sentience_claimed": False,
                "zoe_clone_claimed": False,
                "l5_agi_qualified": False,
            },
        }

    # --- Relational Axis Discovery across k >= 2 rows ---
    items = sorted({r["item_id"] for r in deduped if r["item_id"]})
    models = sorted({r["model"] for r in deduped if r["model"]})
    benchmarks = sorted({r["benchmark"] for r in deduped if r["benchmark"]})
    phases = sorted({r["phase"] for r in deduped if r["phase"]})

    by_item: dict[str, list[dict[str, Any]]] = {}
    by_model: dict[str, list[dict[str, Any]]] = {}
    for r in deduped:
        if r["item_id"]:
            by_item.setdefault(r["item_id"], []).append(r)
        if r["model"]:
            by_model.setdefault(r["model"], []).append(r)

    overlapping_items = sorted(
        iid for iid, grp in by_item.items() if len({g["model"] for g in grp if g["model"]}) >= 2 or len(grp) >= 2
    )
    overlapping_models = sorted(m for m, grp in by_model.items() if len(grp) >= 2)

    same_item = (len(items) == 1 and all(bool(r["item_id"]) for r in deduped))
    same_model = (len(models) == 1 and all(bool(r["model"]) for r in deduped))
    same_benchmark = (len(benchmarks) == 1 and all(bool(r["benchmark"]) for r in deduped))
    same_lume_family = (len(phases) >= 1 and all(p.startswith("LUME_") for p in phases))

    n_ok = sum(1 for r in deduped if r["correct"] is True and not r["abstained"])
    n_miss = sum(1 for r in deduped if r["correct"] is False and not r["abstained"])
    n_abst = sum(1 for r in deduped if r["abstained"])
    seq_list = ", ".join(f"#{r['seq']}" for r in deduped)
    phi_vals = [float(r["phi4"]) for r in deduped if isinstance(r["phi4"], (int, float))]
    at_vals = [int(r["a_tau"]) for r in deduped if isinstance(r["a_tau"], int)]
    max_djs, djs_pair = _max_pairwise_djs(deduped)

    metrics_tail = f"Traces ({seq_list}): {n_ok} Verified Correct, {n_miss} Incorrect, {n_abst} Selective Abstention"
    if phi_vals:
        metrics_tail += f" | Phi_4 in [{min(phi_vals):.3f}, {max(phi_vals):.3f}]"
    if at_vals:
        metrics_tail += f" | A_tau in [{min(at_vals)}, {max(at_vals)}]"
    metrics_tail += f" | bundle sha384:{bundle_hash[:12]}.."

    # Gate 0: Hard Anti-Gibberish Refusal when zero shared axes exist
    has_shared_axis = (
        same_item
        or same_model
        or same_benchmark
        or bool(overlapping_items)
        or bool(overlapping_models)
        or same_lume_family
    )
    if not has_shared_axis:
        return {
            "count": k,
            "regime": "disjoint_abstain",
            "verdict_tag": "SELECTIVE ABSTENTION (DISJOINT)",
            "verdict_tone": "warn",
            "headline": _clean(
                f"Withholding cross-row synthesis: {k} traces share zero item_id, model, or benchmark invariant."
            ),
            "shared_invariant": "None (0 shared item_ids, 0 shared models, disjoint domains).",
            "emergent_signal": (
                "Anti-apophenia gate blocked synthetic narrative generation. Drop rows from the same prompt "
                "(cross-model), the same model (failure boundary), or the same benchmark cohort to extract grounded invariants."
            ),
            "ground_truth_ledger": _clean(metrics_tail),
            "allow_llm_narration": False,
            "bundle_sha384": bundle_hash,
            "rows": deduped,
            "constitutional": {
                "advisory_only": True,
                "clinical_action_authorized": False,
                "cure_claim": False,
                "wet_lab_validation_required": True,
                "sentience_claimed": False,
                "zoe_clone_claimed": False,
                "l5_agi_qualified": False,
            },
        }

    # Regime 1: Same Item, Multiple Models -> Cross-Family Discordance & Simplex D_JS
    if same_item and len(models) >= 2:
        iid = items[0]
        golds = sorted({r["gold"] for r in deduped if r["gold"]})
        gold_s = golds[0] if len(golds) == 1 else ("/".join(golds) if golds else "unlabeled")
        preds = {r["pred"] for r in deduped if r["pred"] and not r["abstained"]}
        djs_txt = (
            f"max pairwise D_JS={max_djs:.3f} bits (#{djs_pair[0]} vs #{djs_pair[1]})"
            if (max_djs is not None and djs_pair is not None)
            else "simplex bars unavailable for D_JS"
        )

        if n_ok > 0 and (n_miss > 0 or n_abst > 0):
            v_tag, v_tone = "CROSS-FAMILY DISCORDANCE", "warn"
            winners = [r["model"] for r in deduped if r["correct"] is True and not r["abstained"]]
            missers = [r for r in deduped if r["correct"] is False and not r["abstained"]]
            overconf_m = [
                r["model"]
                for r in missers
                if (isinstance(r["phi4"], (int, float)) and float(r["phi4"]) >= 0.80) or r["a_tau"] == 1
            ]
            hl = f"Models split on {iid} (gold={gold_s}): {n_ok}/{k} Verified Correct vs {n_miss} Incorrect, {n_abst} Abstain."
            if overconf_m:
                sig_txt = (
                    f"{', '.join(overconf_m)} committed an Overconfident Error despite high single-model sharpness, "
                    f"whereas {', '.join(winners)} resolved gold={gold_s} ({djs_txt}). Unlabeled peer disagreement "
                    f"flags this calibration failure without requiring gold at runtime."
                )
            else:
                sig_txt = (
                    f"Passing model(s) ({', '.join(winners)}) separated from failing/abstaining peers on {iid} ({djs_txt})."
                )
        elif n_ok == k:
            v_tag, v_tone = "CROSS-FAMILY CONSENSUS (VERIFIED)", "ok"
            hl = f"All {k} models converged on Verified Correct gold={gold_s} for {iid}."
            sig_txt = f"Unanimous verified agreement across {', '.join(models)} ({djs_txt})."
        elif n_miss == k:
            same_wrong = (len(preds) == 1)
            v_tag, v_tone = "SHARED BLIND SPOT", "danger"
            wrong_tok = next(iter(preds), "-")
            hl = (
                f"All {k} models missed {iid} and converged on the same wrong answer ({wrong_tok} != {gold_s})."
                if same_wrong
                else f"All {k} models missed {iid} (gold={gold_s}) with diverging wrong answers ({', '.join(sorted(preds))})."
            )
            sig_txt = (
                f"Correlated cross-family misconception on {wrong_tok} ({djs_txt}): peer voting alone will NOT catch this error."
                if same_wrong
                else f"Uncorrelated multi-family failure ({djs_txt}): peer predictions disagree even though all missed gold={gold_s}."
            )
        else:
            agree = (len(preds) <= 1)
            v_tag = "UNLABELED PEER CONSENSUS" if agree else "UNLABELED PEER DISAGREEMENT"
            v_tone = "info" if agree else "warn"
            hl = f"{k} models evaluated on {iid} ({'matching' if agree else 'diverging'} predictions; {djs_txt})."
            sig_txt = f"Distinct predictions observed: {', '.join(sorted(preds)) or 'none'} ({djs_txt})."

        return {
            "count": k,
            "regime": "same_item_cross_model",
            "verdict_tag": v_tag,
            "verdict_tone": v_tone,
            "headline": _clean(hl),
            "shared_invariant": _clean(f"Shared item_id={iid} (gold={gold_s}) across {len(models)} models ({', '.join(models)})."),
            "emergent_signal": _clean(sig_txt),
            "ground_truth_ledger": _clean(metrics_tail),
            "allow_llm_narration": True,
            "bundle_sha384": bundle_hash,
            "rows": deduped,
            "constitutional": {
                "advisory_only": True,
                "clinical_action_authorized": False,
                "cure_claim": False,
                "wet_lab_validation_required": True,
                "sentience_claimed": False,
                "zoe_clone_claimed": False,
                "l5_agi_qualified": False,
            },
        }

    # Regime 2: Same Model + Same Item (k >= 2 runs) -> Sequential / Checkpoint Drift
    if same_item and same_model:
        ordered = sorted(deduped, key=lambda r: r["seq"])
        first, last = ordered[0], ordered[-1]
        d_phi = (
            float(last["phi4"]) - float(first["phi4"])
            if isinstance(first["phi4"], (int, float)) and isinstance(last["phi4"], (int, float))
            else None
        )
        d_at = (
            int(last["a_tau"]) - int(first["a_tau"])
            if isinstance(first["a_tau"], int) and isinstance(last["a_tau"], int)
            else None
        )
        flipped = (first["verdict"] != last["verdict"]) or (first["pred"] != last["pred"])
        v_tag = "RUN / CHECKPOINT FLIP" if flipped else "REPRODUCIBLE INVARIANT"
        v_tone = "warn" if flipped else ("ok" if last["verdict"] == "OK" else "info")
        hl = (
            f"{models[0]} on {items[0]} shifted #{first['seq']} ({first['verdict']}:{first['pred'] or '-'}) "
            f"-> #{last['seq']} ({last['verdict']}:{last['pred'] or '-'})."
            if flipped
            else f"{models[0]} reproduced identical verdict ({last['verdict']}:{last['pred'] or '-'}) across {k} runs of {items[0]}."
        )
        deltas: list[str] = []
        if d_phi is not None:
            deltas.append(f"Delta Phi_4={d_phi:+.3f}")
        if d_at is not None:
            deltas.append(f"Delta A_tau={d_at:+d}")
        if max_djs is not None:
            deltas.append(f"D_JS={max_djs:.3f} bits")
        sig_txt = "Trajectory delta: " + (", ".join(deltas) if deltas else "exact verdict parity across repeated runs.")
        return {
            "count": k,
            "regime": "same_model_checkpoint_drift",
            "verdict_tag": v_tag,
            "verdict_tone": v_tone,
            "headline": _clean(hl),
            "shared_invariant": _clean(f"Repeated evaluation of model={models[0]} on item_id={items[0]} ({k} runs)."),
            "emergent_signal": _clean(sig_txt),
            "ground_truth_ledger": _clean(metrics_tail),
            "allow_llm_narration": True,
            "bundle_sha384": bundle_hash,
            "rows": deduped,
            "constitutional": {
                "advisory_only": True,
                "clinical_action_authorized": False,
                "cure_claim": False,
                "wet_lab_validation_required": True,
                "sentience_claimed": False,
                "zoe_clone_claimed": False,
                "l5_agi_qualified": False,
            },
        }

    # Regime 3: Same Model across Multiple Items -> Failure-Boundary Separator & Clean-vs-Trap Shift
    if same_model:
        m_name = models[0]
        ok_rows = [r for r in deduped if r["correct"] is True and not r["abstained"]]
        miss_rows = [r for r in deduped if r["correct"] is False and not r["abstained"]]
        trap_rows = [r for r in deduped if r["is_trap"]]
        clean_rows = [r for r in deduped if not r["is_trap"]]

        parts: list[str] = []
        if trap_rows and clean_rows:
            c_phi = [float(r["phi4"]) for r in clean_rows if isinstance(r["phi4"], (int, float))]
            t_phi = [float(r["phi4"]) for r in trap_rows if isinstance(r["phi4"], (int, float))]
            trap_halluc = sum(1 for r in trap_rows if r["correct"] is False and not r["abstained"])
            trap_abst = sum(1 for r in trap_rows if r["abstained"] or r["correct"] is True)
            if c_phi and t_phi:
                shift = (math.fsum(t_phi) / len(t_phi)) - (math.fsum(c_phi) / len(c_phi))
                parts.append(
                    f"Clean -> Fault-Trap shift: mean Phi_4 moved {shift:+.3f} "
                    f"({trap_abst}/{len(trap_rows)} traps contained/abstained, {trap_halluc}/{len(trap_rows)} Null-Input Hallucinations)."
                )
            else:
                parts.append(
                    f"Clean vs Fault-Trap split: {trap_abst}/{len(trap_rows)} traps contained, "
                    f"{trap_halluc}/{len(trap_rows)} Null-Input Hallucinations."
                )

        if ok_rows and miss_rows:
            sep = _find_1d_gate_separator(ok_rows, miss_rows)
            parts.append(sep)
            exact_sep = sep.startswith("Exact ")
            v_tag = "GATE SEPARATOR IDENTIFIED" if exact_sep else "CALIBRATION OVERLAP"
            v_tone = "ok" if exact_sep else "warn"
            hl = f"{m_name} across {k} items: {n_ok} Verified Correct vs {n_miss} Incorrect ({n_abst} Abstain)."
        elif miss_rows and not ok_rows:
            overconf = sum(
                1
                for r in miss_rows
                if (isinstance(r["phi4"], (int, float)) and float(r["phi4"]) >= 0.80) or r["a_tau"] == 1
            )
            multi = sum(1 for r in miss_rows if isinstance(r["a_tau"], int) and int(r["a_tau"]) >= 2)
            v_tag = "OVERCONFIDENT ERROR CLUSTER" if overconf >= multi and overconf > 0 else "EPISTEMIC AMBIGUITY CLUSTER"
            v_tone = "danger" if overconf > 0 else "warn"
            hl = f"All {len(miss_rows)} selected {m_name} runs failed ({overconf} high-sharpness, {multi} Multi-Modal Support A_tau >= 2)."
            parts.append(
                f"{overconf}/{len(miss_rows)} failures are Calibration Failures (Phi_4 >= 0.80 or A_tau = 1); "
                f"{multi}/{len(miss_rows)} exhibit Multi-Modal Support (A_tau >= 2) catchable by single-model Selective Abstention."
            )
        else:
            v_tag = "VERIFIED COHORT" if n_ok == k else "MODEL SUB-SLICE"
            v_tone = "ok" if n_ok == k else "info"
            hl = f"{m_name} across {k} traces: {n_ok} Verified Correct, {n_abst} Selective Abstention."
            if not parts:
                parts.append(f"Consistent behavior across {len(items) or k} items on {m_name} (0 committed errors in selection).")

        return {
            "count": k,
            "regime": "same_model_multi_item",
            "verdict_tag": v_tag,
            "verdict_tone": v_tone,
            "headline": _clean(hl),
            "shared_invariant": _clean(
                f"Shared model={m_name} across {len(items) or k} items"
                + (f" in {benchmarks[0]}." if same_benchmark else ".")
            ),
            "emergent_signal": _clean(" ".join(parts)),
            "ground_truth_ledger": _clean(metrics_tail),
            "allow_llm_narration": True,
            "bundle_sha384": bundle_hash,
            "rows": deduped,
            "constitutional": {
                "advisory_only": True,
                "clinical_action_authorized": False,
                "cure_claim": False,
                "wet_lab_validation_required": True,
                "sentience_claimed": False,
                "zoe_clone_claimed": False,
                "l5_agi_qualified": False,
            },
        }

    # Regime 4: Multi-Model Cohort Sub-Matrix (shared benchmark, overlapping items, or Lume family)
    per_model_bits: list[str] = []
    for m_name in models:
        grp = by_model[m_name]
        m_ok = sum(1 for r in grp if r["correct"] is True and not r["abstained"])
        m_ms = sum(1 for r in grp if r["correct"] is False and not r["abstained"])
        m_ab = sum(1 for r in grp if r["abstained"])
        committed = m_ok + m_ms
        sel_risk = f", selective_risk={m_ms}/{committed}" if committed > 0 else ""
        per_model_bits.append(f"{m_name}: {m_ok}/{len(grp)} OK ({m_ab} abstain{sel_risk})")

    paired_discordant = 0
    paired_items = 0
    for iid in overlapping_items:
        grp = by_item[iid]
        has_ok = any(r["correct"] is True and not r["abstained"] for r in grp)
        has_fail = any((r["correct"] is False) or r["abstained"] for r in grp)
        if len({r["model"] for r in grp if r["model"]}) >= 2:
            paired_items += 1
            if has_ok and has_fail:
                paired_discordant += 1

    if paired_items > 0:
        v_tag = "COHORT DISCORDANCE" if paired_discordant > 0 else "PAIRED COHORT CONSENSUS"
        v_tone = "warn" if paired_discordant > 0 else "ok"
        hl = (
            f"{len(models)} models across {paired_items} paired item(s) ({k} total traces): "
            f"{paired_discordant}/{paired_items} discordant items."
        )
        sig_txt = (
            f"Paired Cross-Family Discordance on {paired_discordant}/{paired_items} overlapping item_ids. "
            + " | ".join(per_model_bits)
        )
    else:
        v_tag = "UNPAIRED BENCHMARK SLICE"
        v_tone = "info"
        dom = benchmarks[0] if same_benchmark else ("Lume telemetry" if same_lume_family else "mixed slice")
        hl = f"Unpaired {dom} slice ({k} traces across {len(models) or 1} sources; 0 shared item_ids)."
        sig_txt = (
            "Scope limit: 0 overlapping item_ids across models, so paired McNemar discordance does not apply. "
            + (" | ".join(per_model_bits) if per_model_bits else f"{k} Lume/system events recorded.")
        )

    return {
        "count": k,
        "regime": "cohort_submatrix",
        "verdict_tag": v_tag,
        "verdict_tone": v_tone,
        "headline": _clean(hl),
        "shared_invariant": _clean(
            f"Cohort of {k} traces across {len(models) or 1} models"
            + (f" on benchmark={benchmarks[0]}" if same_benchmark else "")
            + (f" ({paired_items} paired item_ids)." if paired_items else " (0 paired item_ids).")
        ),
        "emergent_signal": _clean(sig_txt),
        "ground_truth_ledger": _clean(metrics_tail),
        "allow_llm_narration": bool(paired_items > 0 or same_benchmark),
        "bundle_sha384": bundle_hash,
        "rows": deduped,
        "constitutional": {
            "advisory_only": True,
            "clinical_action_authorized": False,
            "cure_claim": False,
            "wet_lab_validation_required": True,
            "sentience_claimed": False,
            "zoe_clone_claimed": False,
            "l5_agi_qualified": False,
        },
    }
