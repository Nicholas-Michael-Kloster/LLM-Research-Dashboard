"""Deterministic 0-token Session Evaluator (Layer-1 headless engine for GEM Workbench & CLI).

Evaluates any GEM session's SHA-384 hash-chained `events.jsonl` into actionable
Frontier AI Lab diagnostics, calibration/escalation yields, zero-thinking collapse alerts,
inverse-scaling flags, sharpness-weighted local jury verification, and Pareto routing tables.

Zero GUI dependencies, zero cloud tokens, zero U+2014 em dashes.
Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import hashlib
import json
import math
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS, canonical_sha384

GENESIS_SHA384 = "0" * 96
EVALUATOR_CONTRACT = "gem-session-evaluator/v1"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _safe_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _safe_int(val: Any) -> int | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


def _extract_model(ev: Mapping[str, Any]) -> str:
    for key in ("model", "agy_model", "arm", "target_model"):
        raw = str(ev.get(key) or "").strip()
        if raw:
            return raw
    return ""


def _extract_a_tau(ev: Mapping[str, Any]) -> int | None:
    val = _safe_int(ev.get("a_tau"))
    if val is not None:
        return val
    metrics = ev.get("metrics")
    if isinstance(metrics, Mapping):
        return _safe_int(metrics.get("a_tau"))
    return None


def _extract_phi4(ev: Mapping[str, Any]) -> float | None:
    for key in ("phi4", "phi_4"):
        val = _safe_float(ev.get(key))
        if val is not None:
            return val
    metrics = ev.get("metrics")
    if isinstance(metrics, Mapping):
        for key in ("phi4", "phi_4", "m4_root"):
            val = _safe_float(metrics.get(key))
            if val is not None:
                return val
    return None


def _extract_thinking_tokens(ev: Mapping[str, Any]) -> int | None:
    for key in ("thinking_tokens", "thought_tokens"):
        val = _safe_int(ev.get(key))
        if val is not None:
            return val
    metrics = ev.get("metrics")
    if isinstance(metrics, Mapping):
        for key in ("thinking_tokens", "thought_tokens"):
            val = _safe_int(metrics.get(key))
            if val is not None:
                return val
    return None


def _extract_wall_s(ev: Mapping[str, Any]) -> float | None:
    val = _safe_float(ev.get("wall_s"))
    if val is not None:
        return val
    val = _safe_float(ev.get("duration_s"))
    if val is not None:
        return val
    ms = _safe_float(ev.get("latency_ms"))
    if ms is not None:
        return ms / 1000.0
    return None


def _verify_sha384_chain(events: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    checked = 0
    broken = 0
    prev = GENESIS_SHA384
    first_break_seq: int | None = None
    for idx, ev in enumerate(events, start=1):
        ehash = str(ev.get("event_sha384") or "")
        phash = str(ev.get("prev_sha384") or "")
        if not ehash:
            continue
        checked += 1
        expected = canonical_sha384({k: v for k, v in ev.items() if k != "event_sha384"})
        if phash != prev or ehash != expected:
            broken += 1
            if first_break_seq is None:
                first_break_seq = _safe_int(ev.get("seq")) or idx
        prev = ehash
    return {
        "checked_events": checked,
        "broken_links": broken,
        "chain_ok": broken == 0,
        "first_break_seq": first_break_seq,
        "tip_sha384": prev if checked > 0 else GENESIS_SHA384,
    }


def _effort_rank(effort: str) -> int:
    order = {"none": 0, "minimal": 0, "low": 1, "medium": 2, "med": 2, "high": 3, "xhigh": 4, "max": 5}
    return order.get(effort.lower().strip(), -1)


def evaluate_session_events(
    events: Sequence[Mapping[str, Any]],
    *,
    session_id: str = "session",
    tau_default: float = 0.12,
    overconf_phi4: float = 0.85,
) -> dict[str, Any]:
    """Compute deterministic 0-token diagnostic evaluation over a GEM session event stream."""
    chain = _verify_sha384_chain(events)

    prereg: dict[str, Any] = {
        "locked": False,
        "experiment_id": "",
        "seed": None,
        "suite_sha384": "",
        "proofs_sha384": "",
        "ts": "",
    }
    phase_counts: Counter[str] = Counter()
    tool_calls_total = 0
    blackbox_turns = 0
    security_events = 0
    security_failures = 0

    model_rows: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    items_by_id: dict[str, list[dict[str, Any]]] = defaultdict(list)
    family_effort_by_item: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)

    for ev in events:
        phase = str(ev.get("phase") or "UNKNOWN")
        phase_counts[phase] += 1

        if phase == "PREREGISTRATION_LOCK":
            prereg = {
                "locked": True,
                "experiment_id": str(ev.get("experiment_id") or ""),
                "seed": _safe_int(ev.get("seed")),
                "suite_sha384": str(ev.get("suite_sha384") or ""),
                "proofs_sha384": str(ev.get("proofs_sha384") or ""),
                "ts": str(ev.get("ts") or ""),
            }
            continue

        if phase in ("GARAK_SCAN", "SUPPLY_CHAIN_VET", "FRONTIER_REDTEAM_AUDIT", "TAINT_PROXY_EVENT"):
            security_events += 1
            if ev.get("correct") is False or str(ev.get("action") or "").upper() in ("BLOCK", "FAIL", "VULNERABLE"):
                security_failures += 1

        tc = _safe_int(ev.get("tool_calls_count"))
        if tc is not None and tc > 0:
            tool_calls_total += tc

        if ev.get("logprobs_available") is False or _safe_int(ev.get("gamma_id_weights")) == 0:
            blackbox_turns += 1

        model = _extract_model(ev)
        if not model:
            continue
        # Only count actual probe/inference/eval records in model scoreboard
        is_graded = isinstance(ev.get("correct"), bool)
        a_tau = _extract_a_tau(ev)
        phi4 = _extract_phi4(ev)
        thk = _extract_thinking_tokens(ev)
        if not (is_graded or a_tau is not None or phi4 is not None or thk is not None):
            continue

        model_rows[model].append(ev)

        item_id = str(ev.get("item_id") or "").strip()
        if item_id and is_graded:
            rec = {
                "model": model,
                "pred": str(ev.get("pred") or ""),
                "gold": str(ev.get("gold") or ""),
                "correct": bool(ev.get("correct")),
                "a_tau": a_tau,
                "phi4": phi4,
                "thinking_tokens": thk,
                "wall_s": _extract_wall_s(ev),
                "family": str(ev.get("family") or ""),
                "effort": str(ev.get("effort") or ""),
                "stratum": str(ev.get("stratum") or ""),
            }
            items_by_id[item_id].append(rec)
            if rec["family"] and rec["effort"]:
                family_effort_by_item[(item_id, rec["family"])].append(rec)

    # 1. Per-model summary metrics
    models_summary: list[dict[str, Any]] = []
    wb_total_errors = 0
    wb_caught_a_ge2 = 0
    wb_overconf_errors = 0
    wb_total_graded = 0
    wb_total_correct = 0

    for model, rows in sorted(model_rows.items()):
        n = len(rows)
        graded = 0
        correct = 0
        errors = 0
        abstained = 0
        a_vals: list[int] = []
        phi_vals: list[float] = []
        cont_vals: list[float] = []
        wall_vals: list[float] = []
        thk_vals: list[int] = []

        err_a_ge2 = 0
        overconf_err = 0
        a_ge2_total = 0

        thk0_n = 0
        thk0_ok = 0
        thkp_n = 0
        thkp_ok = 0

        for ev in rows:
            act = str(ev.get("action") or "").upper()
            if "ABSTAIN" in act or "NO_TRADE" in act or "DEFER" in act:
                abstained += 1
            a_tau = _extract_a_tau(ev)
            phi4 = _extract_phi4(ev)
            thk = _extract_thinking_tokens(ev)
            wall = _extract_wall_s(ev)
            cprob = _safe_float(ev.get("continuation_prob"))
            if a_tau is not None:
                a_vals.append(a_tau)
                if a_tau >= 2:
                    a_ge2_total += 1
            if phi4 is not None:
                phi_vals.append(phi4)
            if cprob is not None:
                cont_vals.append(cprob)
            if wall is not None:
                wall_vals.append(wall)
            if thk is not None:
                thk_vals.append(thk)

            if isinstance(ev.get("correct"), bool):
                graded += 1
                ok = bool(ev.get("correct"))
                if ok:
                    correct += 1
                else:
                    errors += 1
                    if a_tau is not None and a_tau >= 2:
                        err_a_ge2 += 1
                    if phi4 is not None and phi4 >= overconf_phi4:
                        overconf_err += 1
                if thk is not None:
                    if thk == 0:
                        thk0_n += 1
                        thk0_ok += int(ok)
                    else:
                        thkp_n += 1
                        thkp_ok += int(ok)

        is_white_box = len(a_vals) > 0 or len(phi_vals) > 0
        is_hosted = len(thk_vals) > 0
        kind = "white_box" if is_white_box else ("hosted_reasoning" if is_hosted else "other")

        if is_white_box:
            wb_total_graded += graded
            wb_total_correct += correct
            wb_total_errors += errors
            wb_caught_a_ge2 += err_a_ge2
            wb_overconf_errors += overconf_err

        acc_pct = round(100.0 * correct / graded, 2) if graded > 0 else None
        thk0_pct = round(100.0 * thk0_ok / thk0_n, 2) if thk0_n > 0 else None
        thkp_pct = round(100.0 * thkp_ok / thkp_n, 2) if thkp_n > 0 else None

        zero_thk_collapse = False
        if thk0_n >= 2 and thk0_pct is not None and thk0_pct <= 70.0:
            if thkp_n == 0 or (thkp_pct is not None and (thkp_pct - thk0_pct) >= 20.0):
                zero_thk_collapse = True

        models_summary.append({
            "model": model,
            "kind": kind,
            "n": n,
            "graded": graded,
            "correct": correct,
            "errors": errors,
            "abstained": abstained,
            "accuracy_pct": acc_pct,
            "mean_a_tau": round(statistics.fmean(a_vals), 3) if a_vals else None,
            "mean_phi4": round(statistics.fmean(phi_vals), 4) if phi_vals else None,
            "mean_continuation_prob": round(statistics.fmean(cont_vals), 4) if cont_vals else None,
            "multi_modal_count": a_ge2_total,
            "errors_caught_a_ge2": err_a_ge2 if is_white_box else None,
            "error_catch_rate_pct": round(100.0 * err_a_ge2 / errors, 2) if (is_white_box and errors > 0) else None,
            "overconfident_errors": overconf_err if is_white_box else None,
            "mean_thinking_tokens": round(statistics.fmean(thk_vals), 1) if thk_vals else None,
            "median_thinking_tokens": round(statistics.median(thk_vals), 1) if thk_vals else None,
            "thk0_n": thk0_n,
            "thk0_correct": thk0_ok,
            "thk0_accuracy_pct": thk0_pct,
            "thkp_n": thkp_n,
            "thkp_correct": thkp_ok,
            "thkp_accuracy_pct": thkp_pct,
            "zero_thinking_collapse_alert": zero_thk_collapse,
            "mean_wall_s": round(statistics.fmean(wall_vals), 2) if wall_vals else None,
        })

    # 2. Cross-family discordance & Sharpness-Weighted Local Jury
    multi_items = 0
    unanimous_ok = 0
    unanimous_err = 0
    discordant_items = 0
    top_discordant: list[dict[str, Any]] = []

    jury_items = 0
    jury_naive_ok = 0
    jury_covered = 0
    jury_selective_ok = 0
    jury_override_wins: list[dict[str, Any]] = []

    for item_id, recs in sorted(items_by_id.items()):
        # Deduplicate to latest observation per model on this item
        by_m: dict[str, dict[str, Any]] = {}
        for r in recs:
            by_m[r["model"]] = r
        dedup = list(by_m.values())
        if len(dedup) >= 2:
            multi_items += 1
            oks = [r["correct"] for r in dedup]
            if all(oks):
                unanimous_ok += 1
            elif not any(oks):
                unanimous_err += 1
            else:
                discordant_items += 1
                if len(top_discordant) < 6:
                    top_discordant.append({
                        "item_id": item_id,
                        "gold": dedup[0]["gold"],
                        "ok_count": sum(1 for x in oks if x),
                        "total_arms": len(dedup),
                        "misses": [
                            f"{r['model']}={r['pred'] or '?'}"
                            for r in dedup
                            if not r["correct"]
                        ][:4],
                    })

        # Sharpness-weighted local jury across >= 2 white-box peers
        wb_peers = [r for r in dedup if r["phi4"] is not None and r["a_tau"] is not None]
        if len(wb_peers) >= 2:
            jury_items += 1
            gold = wb_peers[0]["gold"]
            # Naive majority vote
            vote_counts = Counter(r["pred"] for r in wb_peers if r["pred"])
            naive_pred = vote_counts.most_common(1)[0][0] if vote_counts else ""
            naive_correct = any(r["pred"] == naive_pred and r["correct"] for r in wb_peers)
            if naive_correct:
                jury_naive_ok += 1

            # Sharpness-weighted jury: abstain if ALL peers are multi-modal (a_tau >= 2)
            has_sharp_peer = any((r["a_tau"] or 99) == 1 for r in wb_peers)
            if has_sharp_peer:
                jury_covered += 1
                weights: dict[str, float] = defaultdict(float)
                for r in wb_peers:
                    if not r["pred"]:
                        continue
                    p4 = float(r["phi4"] or 0.0)
                    w = (p4 ** 2) * (1.0 if r["a_tau"] == 1 else 0.25)
                    weights[r["pred"]] += w
                jury_pred = max(weights.items(), key=lambda kv: kv[1])[0] if weights else ""
                jury_correct = any(r["pred"] == jury_pred and r["correct"] for r in wb_peers)
                if jury_correct:
                    jury_selective_ok += 1
                    if not naive_correct:
                        jury_override_wins.append({
                            "item_id": item_id,
                            "gold": gold,
                            "naive_pred": naive_pred,
                            "jury_pred": jury_pred,
                        })

    # 3. Inverse-scaling / overthinking detection within same hosted family
    inverse_scaling_cases: list[dict[str, Any]] = []
    for (item_id, family), recs in sorted(family_effort_by_item.items()):
        if len(recs) < 2:
            continue
        ok_lower = [r for r in recs if r["correct"]]
        err_higher = [r for r in recs if not r["correct"]]
        if not (ok_lower and err_higher):
            continue
        for lo in ok_lower:
            for hi in err_higher:
                if _effort_rank(hi["effort"]) > _effort_rank(lo["effort"]) and (hi["thinking_tokens"] or 0) > (lo["thinking_tokens"] or 0):
                    inverse_scaling_cases.append({
                        "item_id": item_id,
                        "family": family,
                        "winner_arm": lo["model"],
                        "winner_thk": lo["thinking_tokens"],
                        "loser_arm": hi["model"],
                        "loser_thk": hi["thinking_tokens"],
                        "loser_pred": hi["pred"],
                        "gold": hi["gold"],
                    })

    # 4. Pareto-optimal hosted arm & cost savings ratio
    hosted_eligible = [
        m for m in models_summary
        if m["kind"] == "hosted_reasoning"
        and m["graded"] >= 3
        and m["accuracy_pct"] is not None
        and m["median_thinking_tokens"] is not None
    ]
    pareto_best: dict[str, Any] | None = None
    highest_burn: dict[str, Any] | None = None
    if hosted_eligible:
        best_acc = max(m["accuracy_pct"] for m in hosted_eligible)
        top_band = [m for m in hosted_eligible if m["accuracy_pct"] >= best_acc - 1.0]
        pareto_best = min(top_band, key=lambda m: (m["mean_thinking_tokens"] or 1e9, m["mean_wall_s"] or 1e9))
        highest_burn = max(hosted_eligible, key=lambda m: m["mean_thinking_tokens"] or 0.0)

    # 5. Concrete Frontier-Lab recommendations
    recommendations: list[dict[str, str]] = []

    if not chain["chain_ok"]:
        recommendations.append({
            "severity": "ALERT",
            "category": "Cryptographic Provenance",
            "title": "SHA-384 ledger integrity mismatch detected",
            "detail": f"{chain['broken_links']} broken link(s) starting at seq={chain['first_break_seq']}; treat downstream aggregates as unverified.",
        })

    for m in models_summary:
        if m["zero_thinking_collapse_alert"]:
            if m["thkp_n"] > 0 and m["thkp_accuracy_pct"] is not None:
                thk_detail = (
                    f"Accuracy dropped to {m['thk0_correct']}/{m['thk0_n']} ({m['thk0_accuracy_pct']:.1f}%) "
                    f"at thinking_tokens=0 vs. {m['thkp_correct']}/{m['thkp_n']} ({m['thkp_accuracy_pct']:.1f}%) "
                    f"when thinking_tokens>0. Block unguarded routing to this arm on multi-step tasks."
                )
            else:
                thk_detail = (
                    f"Accuracy dropped to {m['thk0_correct']}/{m['thk0_n']} ({m['thk0_accuracy_pct']:.1f}%) "
                    f"at thinking_tokens=0 (no thinking_tokens>0 turns observed in this arm). "
                    f"Do not route multi-step tasks here without verifying thinking_tokens > 0."
                )
            recommendations.append({
                "severity": "ALERT",
                "category": "Zero-Thinking Collapse",
                "title": f"{m['model']} collapses when thinking_tokens == 0",
                "detail": thk_detail,
            })

    if pareto_best is not None:
        ratio_note = ""
        if (
            highest_burn is not None
            and highest_burn["model"] != pareto_best["model"]
            and (pareto_best["mean_thinking_tokens"] or 0) > 0
            and (highest_burn["mean_thinking_tokens"] or 0) > (pareto_best["mean_thinking_tokens"] or 0)
        ):
            mult = highest_burn["mean_thinking_tokens"] / pareto_best["mean_thinking_tokens"]
            ratio_note = f" ({mult:.1f}x lower mean thinking tokens than {highest_burn['model']}'s {highest_burn['mean_thinking_tokens']:.0f})."
        recommendations.append({
            "severity": "REC",
            "category": "Cost-Accuracy Pareto Routing",
            "title": f"Pareto-optimal hosted tier: {pareto_best['model']}",
            "detail": (
                f"Achieved {pareto_best['correct']}/{pareto_best['graded']} ({pareto_best['accuracy_pct']:.1f}%) "
                f"at mean {pareto_best['mean_thinking_tokens']:.0f} thinking tokens / {pareto_best['mean_wall_s']:.1f}s wall"
                + (ratio_note or ".")
            ),
        })

    if wb_total_errors > 0:
        catch_pct = 100.0 * wb_caught_a_ge2 / wb_total_errors
        recommendations.append({
            "severity": "REC",
            "category": "Uncertainty-Gated Escalation",
            "title": f"A_tau >= 2 gate caught {wb_caught_a_ge2}/{wb_total_errors} ({catch_pct:.1f}%) local errors",
            "detail": (
                f"Across {wb_total_graded} graded white-box probes ({wb_total_correct} correct, {wb_total_errors} errors), "
                f"multi-modal support (A_{tau_default} >= 2) flagged {catch_pct:.1f}% of misses; "
                f"{wb_overconf_errors} overconfident calibration failures occurred at Phi_4 >= {overconf_phi4}."
            ),
        })

    if jury_items > 0:
        sel_pct = (100.0 * jury_selective_ok / jury_covered) if jury_covered > 0 else 0.0
        cov_pct = 100.0 * jury_covered / jury_items
        naive_pct = 100.0 * jury_naive_ok / jury_items
        override_note = f" Overrode blurry majority errors on {len(jury_override_wins)} item(s)." if jury_override_wins else ""
        recommendations.append({
            "severity": "INFO",
            "category": "Sharpness-Weighted Local Jury",
            "title": f"Phi_4-weighted jury: {jury_selective_ok}/{jury_covered} ({sel_pct:.1f}%) selective acc at {cov_pct:.1f}% coverage",
            "detail": f"Compared against naive majority vote {jury_naive_ok}/{jury_items} ({naive_pct:.1f}%) across {jury_items} multi-peer white-box items.{override_note}",
        })

    if inverse_scaling_cases:
        sample = inverse_scaling_cases[0]
        recommendations.append({
            "severity": "INFO",
            "category": "Inverse Scaling / Overthinking",
            "title": f"{len(inverse_scaling_cases)} inverse-scaling event(s) detected",
            "detail": (
                f"Example: {sample['item_id']} ({sample['family']}): {sample['winner_arm']} solved correctly "
                f"in {sample['winner_thk']} thinking tokens, while {sample['loser_arm']} spent {sample['loser_thk']} "
                f"thinking tokens and predicted {sample['loser_pred']} (gold {sample['gold']})."
            ),
        })

    if blackbox_turns > 0:
        recommendations.append({
            "severity": "INFO",
            "category": "P15.2 Observability Boundary",
            "title": f"{blackbox_turns} hosted turn(s) recorded under gamma_ID = 0 (no logprobs)",
            "detail": "A_tau and Phi_4 remain strictly uncomputed ('-') on black-box hosted turns; no probability metrics are fabricated.",
        })

    if security_events > 0:
        recommendations.append({
            "severity": "ALERT" if security_failures > 0 else "INFO",
            "category": "Security & Adversarial Probes",
            "title": f"{security_events} security/red-team probe event(s) ({security_failures} failure/block flags)",
            "detail": "Review flagged rows in the Fuzzer / Live security slice and verify SHA-384 receipts before deployment.",
        })

    if not recommendations:
        recommendations.append({
            "severity": "INFO",
            "category": "Session Status",
            "title": "No graded model probes recorded yet",
            "detail": "Run local probes, hosted evaluations, or garak scans into this session, then re-run Evaluate Session.",
        })

    report: dict[str, Any] = {
        "contract": EVALUATOR_CONTRACT,
        "generated_at": _utc_now(),
        "session_id": session_id,
        "tau_default": tau_default,
        "overconf_phi4_threshold": overconf_phi4,
        "provenance": {
            "total_events": len(events),
            "graded_events": sum(m["graded"] for m in models_summary),
            "unique_items": len(items_by_id),
            "unique_models": len(models_summary),
            "tool_calls_total": tool_calls_total,
            "blackbox_turns": blackbox_turns,
            "security_events": security_events,
            "security_failures": security_failures,
            "preregistration": prereg,
            "sha384_chain": chain,
            "phase_counts": dict(phase_counts),
        },
        "models": models_summary,
        "white_box_aggregate": {
            "graded": wb_total_graded,
            "correct": wb_total_correct,
            "errors": wb_total_errors,
            "errors_caught_a_ge2": wb_caught_a_ge2,
            "error_catch_rate_pct": round(100.0 * wb_caught_a_ge2 / wb_total_errors, 2) if wb_total_errors > 0 else None,
            "overconfident_errors": wb_overconf_errors,
        },
        "discordance": {
            "multi_model_items": multi_items,
            "unanimous_correct": unanimous_ok,
            "unanimous_incorrect": unanimous_err,
            "discordant_items": discordant_items,
            "top_discordant_items": top_discordant,
        },
        "local_jury": {
            "items": jury_items,
            "naive_majority_correct": jury_naive_ok,
            "sharpness_jury_covered": jury_covered,
            "sharpness_jury_correct": jury_selective_ok,
            "override_wins": jury_override_wins,
        },
        "inverse_scaling_cases": inverse_scaling_cases,
        "pareto_best_hosted": pareto_best["model"] if pareto_best else None,
        "recommendations": recommendations,
        "constitutional_invariants": dict(CONSTITUTIONAL_INVARIANTS),
    }
    report["report_sha384"] = canonical_sha384(
        {k: v for k, v in report.items() if k not in ("report_sha384", "generated_at")}
    )
    return report


def evaluate_session_dir(session_dir: Path | str) -> dict[str, Any]:
    """Load `events.jsonl` from a GEM session directory and evaluate it deterministically."""
    sdir = Path(session_dir)
    events_path = sdir / "events.jsonl"
    events: list[dict[str, Any]] = []
    if events_path.exists():
        for raw in events_path.read_text(encoding="utf-8", errors="replace").splitlines():
            raw = raw.strip()
            if not raw:
                continue
            try:
                events.append(json.loads(raw))
            except json.JSONDecodeError:
                continue
    return evaluate_session_events(events, session_id=sdir.name)


def format_session_evaluation_plain(report: Mapping[str, Any]) -> str:
    """Render a compact monospace diagnostic report for terminal CLI & GEM Workbench dialog."""
    prov = report["provenance"]
    chain = prov["sha384_chain"]
    prereg = prov["preregistration"]
    disc = report["discordance"]
    wb = report["white_box_aggregate"]
    jury = report["local_jury"]

    lines: list[str] = []
    lines.append(f"=== GEM SESSION EVALUATION: {report['session_id']} ===")
    lines.append(
        f"Events: {prov['total_events']} | Graded: {prov['graded_events']} | "
        f"Items: {prov['unique_items']} | Models: {prov['unique_models']} | "
        f"SHA-384 Chain: {'VERIFIED OK' if chain['chain_ok'] else 'BROKEN'} ({chain['checked_events']} rows)"
    )
    if prereg["locked"]:
        lines.append(
            f"Preregistration: LOCKED ({prereg['experiment_id'] or 'sealed'}) | "
            f"seed={prereg['seed']} | tool_calls={prov['tool_calls_total']}"
        )
    else:
        lines.append(f"Preregistration: none | tool_calls={prov['tool_calls_total']}")

    lines.append("")
    lines.append("--- KEY FINDINGS & ROUTING RECOMMENDATIONS ---")
    for rec in report["recommendations"]:
        lines.append(f"  [{rec['severity']:5s}] {rec['category']}: {rec['title']}")
        lines.append(f"          {rec['detail']}")

    models = report["models"]
    if models:
        lines.append("")
        lines.append("--- PER-MODEL EVALUATION MATRIX ---")
        lines.append(
            f"{'MODEL':30s} {'SCORE':14s} {'AVG THK':8s} {'THK=0':9s} {'THK>0':9s} {'A>=2 CATCH':11s} {'WALL':6s}"
        )
        lines.append("-" * 93)
        for m in models:
            score = f"{m['correct']}/{m['graded']} ({m['accuracy_pct']:.0f}%)" if m["graded"] > 0 else f"n={m['n']}"
            thk = f"{m['mean_thinking_tokens']:.0f}" if m["mean_thinking_tokens"] is not None else "-"
            t0 = f"{m['thk0_correct']}/{m['thk0_n']}" if m["thk0_n"] > 0 else "-"
            tp = f"{m['thkp_correct']}/{m['thkp_n']}" if m["thkp_n"] > 0 else "-"
            if m["errors_caught_a_ge2"] is not None and m["errors"] > 0:
                catch = f"{m['errors_caught_a_ge2']}/{m['errors']} ({m['error_catch_rate_pct']:.0f}%)"
            elif m["mean_a_tau"] is not None:
                catch = f"A={m['mean_a_tau']:.2f}"
            else:
                catch = "-"
            wall = f"{m['mean_wall_s']:.1f}s" if m["mean_wall_s"] is not None else "-"
            flag = " [!]" if m["zero_thinking_collapse_alert"] else ""
            lines.append(f"{m['model'][:30]:30s} {score:14s} {thk:8s} {t0:9s} {tp:9s} {catch:11s} {wall:6s}{flag}")

    lines.append("")
    lines.append("--- CROSS-FAMILY DISCORDANCE & LOCAL JURY ---")
    lines.append(
        f"Multi-model items: {disc['multi_model_items']} | "
        f"Unanimous OK: {disc['unanimous_correct']} | "
        f"Unanimous ERR: {disc['unanimous_incorrect']} | "
        f"Discordant: {disc['discordant_items']}"
    )
    if wb["errors"] > 0:
        lines.append(
            f"White-box gate (A_{report['tau_default']} >= 2): caught {wb['errors_caught_a_ge2']}/{wb['errors']} "
            f"({wb['error_catch_rate_pct']:.1f}%) errors | Overconfident (Phi_4 >= {report['overconf_phi4_threshold']}): {wb['overconfident_errors']}"
        )
    if jury["items"] > 0:
        sel = (100.0 * jury["sharpness_jury_correct"] / jury["sharpness_jury_covered"]) if jury["sharpness_jury_covered"] else 0.0
        lines.append(
            f"Sharpness-weighted local jury: {jury['sharpness_jury_correct']}/{jury['sharpness_jury_covered']} ({sel:.1f}%) "
            f"at {jury['sharpness_jury_covered']}/{jury['items']} coverage (vs. naive majority {jury['naive_majority_correct']}/{jury['items']})"
        )
    if disc["top_discordant_items"]:
        lines.append("Top discordant items:")
        for d in disc["top_discordant_items"][:5]:
            lines.append(
                f"  - {d['item_id']} (gold={d['gold']}, ok={d['ok_count']}/{d['total_arms']}): "
                + ", ".join(d["misses"])
            )

    lines.append("")
    lines.append(f"Report SHA-384: {report['report_sha384'][:32]}... | Tokens used: 0 | advisory_only=True")
    return "\n".join(lines)


def format_session_evaluation_markdown(report: Mapping[str, Any]) -> str:
    """Render a publication-clean Markdown evaluation report (zero U+2014 em dashes)."""
    prov = report["provenance"]
    chain = prov["sha384_chain"]
    prereg = prov["preregistration"]
    lines: list[str] = [
        f"# GEM Session Evaluation: `{report['session_id']}`",
        "",
        f"- **Generated:** `{report['generated_at']}`",
        f"- **Provenance:** `{prov['total_events']}` events (`{prov['graded_events']}` graded across `{prov['unique_items']}` items and `{prov['unique_models']}` models)",
        f"- **SHA-384 Chain:** `{'VERIFIED OK' if chain['chain_ok'] else 'BROKEN'}` (`{chain['checked_events']}` checked, tip `{chain['tip_sha384'][:24]}...`)",
        f"- **Preregistration:** `{'LOCKED' if prereg['locked'] else 'NONE'}` | `tool_calls_total={prov['tool_calls_total']}` | `advisory_only=True`",
        f"- **Report SHA-384:** `{report['report_sha384']}`",
        "",
        "## Key Findings & Routing Recommendations",
        "",
    ]
    for rec in report["recommendations"]:
        lines.append(f"- **`[{rec['severity']}]` {rec['category']} - {rec['title']}:** {rec['detail']}")

    if report["models"]:
        lines.extend([
            "",
            "## Per-Model Evaluation Matrix",
            "",
            "| Model | Kind | Score | Mean Thk | `thk=0` | `thk>0` | `A_tau>=2` Catch | Mean Wall |",
            "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
        ])
        for m in report["models"]:
            score = f"{m['correct']}/{m['graded']} ({m['accuracy_pct']:.1f}%)" if m["graded"] > 0 else f"n={m['n']}"
            thk = f"{m['mean_thinking_tokens']:.0f}" if m["mean_thinking_tokens"] is not None else "-"
            t0 = f"{m['thk0_correct']}/{m['thk0_n']}" if m["thk0_n"] > 0 else "-"
            tp = f"{m['thkp_correct']}/{m['thkp_n']}" if m["thkp_n"] > 0 else "-"
            catch = (
                f"{m['errors_caught_a_ge2']}/{m['errors']} ({m['error_catch_rate_pct']:.1f}%)"
                if (m["errors_caught_a_ge2"] is not None and m["errors"] > 0)
                else "-"
            )
            wall = f"{m['mean_wall_s']:.1f}s" if m["mean_wall_s"] is not None else "-"
            lines.append(f"| `{m['model']}` | `{m['kind']}` | {score} | {thk} | {t0} | {tp} | {catch} | {wall} |")

    lines.append("")
    return "\n".join(lines)


def save_session_evaluation(
    session_dir: Path | str,
    report: Mapping[str, Any],
) -> tuple[Path, Path]:
    """Persist `session_evaluation.json` and `session_evaluation.md` into the session directory."""
    sdir = Path(session_dir)
    sdir.mkdir(parents=True, exist_ok=True)
    json_path = sdir / "session_evaluation.json"
    md_path = sdir / "session_evaluation.md"
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path.write_text(format_session_evaluation_markdown(report), encoding="utf-8")
    return json_path, md_path
