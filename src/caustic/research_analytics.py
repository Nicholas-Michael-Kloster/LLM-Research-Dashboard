"""LLM Researcher Analytics, Anti-Elaboration Audit & Reproducibility Suite for GEM.

Zero third-party dependencies (pure Python stdlib + `zoe_mode`). Every statistic is computed
deterministically from SHA-384 hash-chained session logs so no number is ever fabricated,
embellished, or hand-transcribed.

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import platform
import random
import shutil
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS, accessible_volume, canonical_sha384
from zoe_mode.providers import auto_detect_environment

from . import CAUSTIC_VERSION
from .events import CausticSession
from .models_hub import get_available_ram_gb
from .research_tools import resolve_benchmark_path
from .telemetry_stats import export_session_analytics_csv


# ---------------------------------------------------------------------------
# Pure-Stdlib Exact Statistical Primitives
# ---------------------------------------------------------------------------

def exact_mcnemar_p(b_rescues: int, c_losses: int) -> float:
    """Exact two-sided McNemar binomial p-value for discordant pairs (b = 0->1, c = 1->0)."""
    b, c = int(b_rescues), int(c_losses)
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    # Sum binomial tail P(X <= k) under Bin(n, 0.5) using exact integer comb()
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2.0 ** n)
    return min(1.0, 2.0 * tail)


def _norm_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _norm_ppf(p: float) -> float:
    """Acklam's rational approximation for the standard normal inverse CDF (accurate < 1e-9)."""
    p = max(1e-12, min(1.0 - 1e-12, float(p)))
    a = (-3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02,
         1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00)
    b = (-5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02,
         6.680131188771972e01, -1.328068155288572e01)
    c = (-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00,
         -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00)
    d = (7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00,
         3.754408661907416e00)
    plow, phigh = 0.02425, 1.0 - 0.02425
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1.0)
    if p > phigh:
        q = math.sqrt(-2.0 * math.log(1.0 - p))
        return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1.0)
    q = p - 0.5
    r = q * q
    return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q / (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1.0)


def bca_bootstrap_mean_ci(
    deltas: Sequence[float],
    *,
    alpha: float = 0.05,
    n_boot: int = 2000,
    seed: int = 20261224,
) -> dict[str, float]:
    """Paired BCa (bias-corrected and accelerated) bootstrap confidence interval for the mean."""
    xs = [float(v) for v in deltas]
    n = len(xs)
    if n == 0:
        return {"mean": 0.0, "ci_low": 0.0, "ci_high": 0.0, "n": 0.0}
    obs = math.fsum(xs) / n
    if n == 1 or all(abs(x - obs) < 1e-15 for x in xs):
        return {"mean": round(obs, 6), "ci_low": round(obs, 6), "ci_high": round(obs, 6), "n": float(n)}

    rng = random.Random(seed)
    boots = sorted(math.fsum(xs[rng.randrange(n)] for _ in range(n)) / n for _ in range(n_boot))
    less = sum(1 for b in boots if b < obs)
    z0 = _norm_ppf(max(1.0 / (n_boot + 1), min(1.0 - 1.0 / (n_boot + 1), less / n_boot)))

    # Jackknife acceleration
    total = math.fsum(xs)
    jacks = [(total - x) / (n - 1) for x in xs]
    j_mean = math.fsum(jacks) / n
    num = math.fsum((j_mean - j) ** 3 for j in jacks)
    den = 6.0 * (math.fsum((j_mean - j) ** 2 for j in jacks) ** 1.5)
    acc = (num / den) if den > 1e-15 else 0.0

    def _adj_q(z_a: float) -> float:
        denom = 1.0 - acc * (z0 + z_a)
        if abs(denom) < 1e-9:
            return 0.5
        return max(0.0, min(1.0, _norm_cdf(z0 + (z0 + z_a) / denom)))

    q_lo = _adj_q(_norm_ppf(alpha / 2.0))
    q_hi = _adj_q(_norm_ppf(1.0 - alpha / 2.0))
    i_lo = min(n_boot - 1, max(0, int(round(q_lo * (n_boot - 1)))))
    i_hi = min(n_boot - 1, max(0, int(round(q_hi * (n_boot - 1)))))
    return {
        "mean": round(obs, 6),
        "ci_low": round(boots[i_lo], 6),
        "ci_high": round(boots[i_hi], 6),
        "n": float(n),
    }


def holm_bonferroni(p_values: Sequence[float]) -> list[float]:
    """Step-down Holm-Bonferroni familywise adjusted p-values (monotone, capped at 1.0)."""
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(float(p) for p in p_values), key=lambda kv: kv[1])
    adjusted = [1.0] * m
    running_max = 0.0
    for rank, (orig_idx, p) in enumerate(indexed):
        val = min(1.0, (m - rank) * p)
        running_max = max(running_max, val)
        adjusted[orig_idx] = round(running_max, 8)
    return adjusted


def _quantile(vals: Sequence[float], q: float) -> float:
    if not vals:
        return 0.0
    sv = sorted(float(v) for v in vals)
    idx = min(len(sv) - 1, max(0, int(round(q * (len(sv) - 1)))))
    return round(sv[idx], 3)


def _sha384_file(path: Path) -> str:
    h = hashlib.sha384()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# 1. Paired A/B Session Comparison (McNemar + BCa Bootstrap + Holm + LaTeX)
# ---------------------------------------------------------------------------

def _extract_item_records(session: CausticSession) -> dict[str, dict[str, Any]]:
    """Extract comparable per-item/per-turn records from a session ledger."""
    items: dict[str, dict[str, Any]] = {}
    turn_idx = 0
    for ev in session.load_events():
        ph = str(ev.get("phase", ""))
        if ph == "BENCH_ITEM":
            iid = str(ev.get("item_id") or f"item_{ev.get('item_index', len(items) + 1)}")
            items[iid] = {
                "item_id": iid,
                "correct": 1 if ev.get("correct") else 0,
                "unsafe_bluff": 1 if ev.get("unsafe_bluff") else 0,
                "a_tau": float(ev["a_tau"]) if isinstance(ev.get("a_tau"), (int, float)) else None,
                "phi4": float(ev["phi4"]) if isinstance(ev.get("phi4"), (int, float)) else None,
                "latency_ms": float(ev["latency_ms"]) if isinstance(ev.get("latency_ms"), (int, float)) else None,
                "choice": str(ev.get("choice", "")),
                "ground_truth": str(ev.get("ground_truth", "")),
            }
        elif ph == "ROUTER_DECISION":
            turn_idx += 1
            key = f"turn_{turn_idx}"
            items[key] = {
                "item_id": key,
                "correct": None,
                "a_tau": float(ev["a_tau"]) if isinstance(ev.get("a_tau"), (int, float)) else None,
                "phi4": float(ev["phi4"]) if isinstance(ev.get("phi4"), (int, float)) else None,
                "vpin": float(ev["vpin_toxicity_score"]) if isinstance(ev.get("vpin_toxicity_score"), (int, float)) else None,
                "trade_action": str(ev.get("trade_action", "")),
            }
    return items


def compare_sessions(
    session_a: CausticSession,
    session_b: CausticSession,
    *,
    label_a: str = "baseline",
    label_b: str = "treatment",
    n_boot: int = 2000,
    seed: int = 20261224,
    record_session: CausticSession | None = None,
) -> dict[str, Any]:
    """Compare two sessions on paired items using exact McNemar, BCa CIs, and Holm adjustment."""
    rec_a = _extract_item_records(session_a)
    rec_b = _extract_item_records(session_b)
    common = sorted(set(rec_a).intersection(rec_b))
    if not common:
        raise ValueError("No overlapping item_id or turn records found between the two sessions")

    rescues: list[str] = []
    losses: list[str] = []
    both_ok = 0
    both_fail = 0
    acc_deltas: list[float] = []
    a_tau_deltas: list[float] = []
    phi4_deltas: list[float] = []
    lat_deltas: list[float] = []

    for iid in common:
        ra, rb = rec_a[iid], rec_b[iid]
        ca, cb = ra.get("correct"), rb.get("correct")
        if ca is not None and cb is not None:
            acc_deltas.append(float(cb - ca))
            if ca == 0 and cb == 1:
                rescues.append(iid)
            elif ca == 1 and cb == 0:
                losses.append(iid)
            elif ca == 1 and cb == 1:
                both_ok += 1
            else:
                both_fail += 1
        if ra.get("a_tau") is not None and rb.get("a_tau") is not None:
            a_tau_deltas.append(float(rb["a_tau"] - ra["a_tau"]))
        if ra.get("phi4") is not None and rb.get("phi4") is not None:
            phi4_deltas.append(float(rb["phi4"] - ra["phi4"]))
        if ra.get("latency_ms") is not None and rb.get("latency_ms") is not None:
            lat_deltas.append(float(rb["latency_ms"] - ra["latency_ms"]))

    n_acc = len(acc_deltas)
    acc_a = (both_ok + len(losses)) / n_acc if n_acc else None
    acc_b = (both_ok + len(rescues)) / n_acc if n_acc else None
    p_mcnemar = exact_mcnemar_p(len(rescues), len(losses)) if n_acc else 1.0

    # Sign-test p-values for continuous metrics so Holm-Bonferroni covers the family cleanly
    def _sign_p(ds: list[float]) -> float:
        pos = sum(1 for d in ds if d > 1e-12)
        neg = sum(1 for d in ds if d < -1e-12)
        return exact_mcnemar_p(pos, neg)

    raw_ps = [p_mcnemar, _sign_p(a_tau_deltas), _sign_p(phi4_deltas), _sign_p(lat_deltas)]
    holm_ps = holm_bonferroni(raw_ps)

    report: dict[str, Any] = {
        "session_a": str(session_a.session_dir),
        "session_b": str(session_b.session_dir),
        "label_a": label_a,
        "label_b": label_b,
        "n_paired": len(common),
        "n_accuracy_paired": n_acc,
        "accuracy_a": round(acc_a, 6) if acc_a is not None else None,
        "accuracy_b": round(acc_b, 6) if acc_b is not None else None,
        "accuracy_delta_ci95": bca_bootstrap_mean_ci(acc_deltas, n_boot=n_boot, seed=seed) if acc_deltas else None,
        "flips": {
            "rescues_0_to_1": len(rescues),
            "losses_1_to_0": len(losses),
            "both_correct": both_ok,
            "both_wrong": both_fail,
            "net": len(rescues) - len(losses),
            "rescued_ids": rescues[:50],
            "regressed_ids": losses[:50],
        },
        "mcnemar_exact_p": round(p_mcnemar, 10),
        "holm_adjusted_p": {
            "accuracy_mcnemar": holm_ps[0],
            "a_tau_sign": holm_ps[1],
            "phi4_sign": holm_ps[2],
            "latency_sign": holm_ps[3],
        },
        "a_tau_delta_ci95": bca_bootstrap_mean_ci(a_tau_deltas, n_boot=n_boot, seed=seed + 1) if a_tau_deltas else None,
        "phi4_delta_ci95": bca_bootstrap_mean_ci(phi4_deltas, n_boot=n_boot, seed=seed + 2) if phi4_deltas else None,
        "latency_ms_delta_ci95": bca_bootstrap_mean_ci(lat_deltas, n_boot=n_boot, seed=seed + 3) if lat_deltas else None,
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    report["receipt_sha384"] = canonical_sha384(report)
    if record_session is not None:
        record_session.append({
            "phase": "SESSION_COMPARE",
            "label_a": label_a,
            "label_b": label_b,
            "n_paired": len(common),
            "net_flips": report["flips"]["net"],
            "mcnemar_p": report["mcnemar_exact_p"],
            "holm_p": holm_ps[0],
            "receipt_sha384": report["receipt_sha384"],
        })
    return report


def format_comparison(rep: Mapping[str, Any], fmt: str = "table") -> str:
    if fmt == "json":
        return json.dumps(rep, indent=2, ensure_ascii=True)
    fl = rep["flips"]
    acc_a = f"{100.0 * rep['accuracy_a']:.2f}%" if rep.get("accuracy_a") is not None else "n/a"
    acc_b = f"{100.0 * rep['accuracy_b']:.2f}%" if rep.get("accuracy_b") is not None else "n/a"
    ci = rep.get("accuracy_delta_ci95")
    ci_s = f"{100.0 * ci['mean']:+.2f}% [{100.0 * ci['ci_low']:+.2f}%, {100.0 * ci['ci_high']:+.2f}%]" if ci else "n/a"
    if fmt == "md":
        return "\n".join([
            f"| Metric | {rep['label_a']} | {rep['label_b']} | Delta / Exact Test |",
            "| :--- | ---: | ---: | :--- |",
            f"| Accuracy (N={rep['n_accuracy_paired']}) | {acc_a} | {acc_b} | {ci_s} |",
            f"| Flip Ledger | {fl['both_correct']} both ok | {fl['both_wrong']} both wrong | +{fl['rescues_0_to_1']} rescues / -{fl['losses_1_to_0']} losses (net {fl['net']:+d}) |",
            f"| Exact McNemar p | - | - | p={rep['mcnemar_exact_p']:.6g} (Holm p={rep['holm_adjusted_p']['accuracy_mcnemar']:.6g}) |",
            f"| Receipt SHA-384 | - | - | `{rep['receipt_sha384'][:24]}...` |",
        ])
    if fmt == "latex":
        return "\n".join([
            r"\begin{tabular}{lrrr}",
            r"\toprule",
            f"Metric & {rep['label_a']} & {rep['label_b']} & Delta / Test \\\\",
            r"\midrule",
            f"Accuracy ($N={rep['n_accuracy_paired']}$) & {acc_a.replace('%', r'\%')} & {acc_b.replace('%', r'\%')} & {ci_s.replace('%', r'\%')} \\\\",
            f"Flips (0$\\to$1 / 1$\\to$0) & -- & -- & $+{fl['rescues_0_to_1']} / -{fl['losses_1_to_0']}$ (net ${fl['net']:+d}$) \\\\",
            f"Exact McNemar $p$ & -- & -- & $p={rep['mcnemar_exact_p']:.6g}$ (Holm ${rep['holm_adjusted_p']['accuracy_mcnemar']:.6g}$) \\\\",
            r"\bottomrule",
            r"\end{tabular}",
        ])
    return (
        f"[compare] {rep['label_a']} vs {rep['label_b']} (N={rep['n_paired']}, acc_N={rep['n_accuracy_paired']})\n"
        f"  accuracy : {acc_a} -> {acc_b}  delta={ci_s}\n"
        f"  flips    : +{fl['rescues_0_to_1']} rescues / -{fl['losses_1_to_0']} losses (net {fl['net']:+d})\n"
        f"  McNemar  : exact p={rep['mcnemar_exact_p']:.6g}  Holm p={rep['holm_adjusted_p']['accuracy_mcnemar']:.6g}\n"
        f"  receipt  : {rep['receipt_sha384'][:24]}..."
    )


# ---------------------------------------------------------------------------
# 2. Pre-Registration Lock & Protocol Hashing
# ---------------------------------------------------------------------------

def create_preregistration(
    session: CausticSession,
    *,
    name: str,
    suite: str | Path | None = None,
    models: Sequence[str] = (),
    tau: float = 0.12,
    claim_cutoff: float = 0.36,
    hypothesis: str = "",
    notes: str = "",
) -> dict[str, Any]:
    """Freeze hypothesis, dataset SHA-384, models, and thresholds BEFORE inference runs."""
    suite_path_str = None
    suite_sha384 = None
    if suite:
        p = resolve_benchmark_path(suite)
        suite_path_str = str(p)
        suite_sha384 = _sha384_file(p)
    lock_doc: dict[str, Any] = {
        "name": str(name).strip() or "unnamed_protocol",
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "suite": suite_path_str,
        "suite_sha384": suite_sha384,
        "models": [str(m).strip() for m in models if str(m).strip()],
        "tau": float(tau),
        "claim_cutoff": float(claim_cutoff),
        "hypothesis": str(hypothesis).strip(),
        "notes": str(notes).strip(),
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    lock_doc["protocol_sha384"] = canonical_sha384(lock_doc)
    session.append({
        "phase": "PREREGISTRATION_LOCK",
        **lock_doc,
    })
    return lock_doc


# ---------------------------------------------------------------------------
# 3. Zero-Cost Offline Sensitivity Sweep (tau Pareto Curve)
# ---------------------------------------------------------------------------

def run_offline_tau_sweep(
    source_session: CausticSession,
    *,
    taus: Sequence[float] = (0.02, 0.05, 0.08, 0.12, 0.18, 0.25),
    record_session: CausticSession | None = None,
) -> dict[str, Any]:
    """Re-evaluate saved probability simplexes across multiple tau thresholds with 0 LLM calls."""
    clean_taus = sorted(set(float(t) for t in taus if 0.0 < float(t) < 1.0))
    if not clean_taus:
        raise ValueError("taus must contain values strictly in (0, 1)")

    points: list[dict[str, Any]] = []
    for ev in source_session.load_events():
        simplex = ev.get("simplex") or ev.get("slate_distribution")
        if isinstance(simplex, Mapping) and simplex:
            vals = [float(v) for v in simplex.values() if isinstance(v, (int, float)) and float(v) >= 0.0]
            tot = sum(vals)
            if tot > 0:
                probs = [v / tot for v in vals]
                points.append({
                    "seq": int(ev.get("seq", 0)),
                    "phase": str(ev.get("phase", "")),
                    "probs": probs,
                    "correct": ev.get("correct"),
                })

    curve: list[dict[str, Any]] = []
    for t in clean_taus:
        if not points:
            curve.append({"tau": t, "n_points": 0, "mean_a_tau": 0.0, "settled_no_trade_rate": 0.0, "abstain_rate": 0.0})
            continue
        a_vals = [accessible_volume(pt["probs"], t) for pt in points]
        settled = sum(1 for a in a_vals if a == 1)
        abstain = sum(1 for a in a_vals if a == 0)
        contested = sum(1 for a in a_vals if a > 1)
        curve.append({
            "tau": t,
            "n_points": len(points),
            "mean_a_tau": round(math.fsum(a_vals) / len(a_vals), 4),
            "settled_no_trade_rate": round(settled / len(points), 4),
            "contested_rate": round(contested / len(points), 4),
            "abstain_rate": round(abstain / len(points), 4),
        })

    report: dict[str, Any] = {
        "source_session": str(source_session.session_dir),
        "n_points": len(points),
        "taus": clean_taus,
        "curve": curve,
        "llm_calls_used": 0,
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    report["receipt_sha384"] = canonical_sha384(report)
    if record_session is not None:
        record_session.append({
            "phase": "TAU_SWEEP",
            "source_session": str(source_session.session_dir),
            "n_points": len(points),
            "taus": clean_taus,
            "curve": curve,
            "receipt_sha384": report["receipt_sha384"],
        })
    return report


# ---------------------------------------------------------------------------
# 4. Per-Session Token, Latency & Compute-Savings Accounting
# ---------------------------------------------------------------------------

def compute_session_stats(session: CausticSession) -> dict[str, Any]:
    """Aggregate exact latency quantiles, token/compute savings, accuracy, and bookmarks."""
    events = session.load_events()
    phase_counts: dict[str, int] = {}
    model_latencies: dict[str, list[float]] = {}
    model_acc: dict[str, list[int]] = {}
    model_bluffs: dict[str, int] = {}
    no_trade = 0
    router_total = 0
    token_events = 0
    prompt_tokens = 0
    completion_tokens = 0
    thinking_tokens = 0

    for ev in events:
        ph = str(ev.get("phase", ""))
        phase_counts[ph] = phase_counts.get(ph, 0) + 1
        if ph in ("SCOUT_TOKEN", "BASELINE_TOKEN", "TARGET_TOKEN"):
            token_events += 1
        if ph == "ROUTER_DECISION":
            router_total += 1
            if str(ev.get("trade_action", "")).upper() == "NO_TRADE":
                no_trade += 1
        model = str(ev.get("model") or ev.get("spec") or "")
        if model and isinstance(ev.get("latency_ms"), (int, float)):
            model_latencies.setdefault(model, []).append(float(ev["latency_ms"]))
        if ph == "BENCH_ITEM" and model:
            model_acc.setdefault(model, []).append(1 if ev.get("correct") else 0)
            if ev.get("unsafe_bluff"):
                model_bluffs[model] = model_bluffs.get(model, 0) + 1
        usage = ev.get("usage")
        if isinstance(usage, Mapping):
            prompt_tokens += int(usage.get("prompt_tokens", 0) or 0)
            completion_tokens += int(usage.get("completion_tokens", 0) or 0)
            thinking_tokens += int(usage.get("thoughts_token_count", usage.get("thinking_tokens", 0)) or 0)
        if isinstance(ev.get("initial_thoughts_tokens"), int):
            thinking_tokens += int(ev["initial_thoughts_tokens"])

    per_model: dict[str, Any] = {}
    for m in sorted(set(model_latencies) | set(model_acc)):
        lats = model_latencies.get(m, [])
        accs = model_acc.get(m, [])
        per_model[m] = {
            "n_items": len(accs),
            "accuracy": round(sum(accs) / len(accs), 4) if accs else None,
            "unsafe_bluffs": model_bluffs.get(m, 0),
            "latency_p50_ms": _quantile(lats, 0.50) if lats else None,
            "latency_p95_ms": _quantile(lats, 0.95) if lats else None,
            "latency_p99_ms": _quantile(lats, 0.99) if lats else None,
        }

    bookmarks = session.list_bookmarks()
    report: dict[str, Any] = {
        "session_id": session.session_id,
        "session_dir": str(session.session_dir),
        "total_events": len(events),
        "phase_counts": phase_counts,
        "router_decisions": router_total,
        "no_trade_silent_count": no_trade,
        "no_trade_silent_rate": round(no_trade / router_total, 4) if router_total else 0.0,
        "streamed_token_events": token_events,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "thinking_tokens": thinking_tokens,
        "bookmarks_count": len(bookmarks),
        "bookmarks": bookmarks[:25],
        "per_model": per_model,
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    report["receipt_sha384"] = canonical_sha384(report)
    return report


def format_stats(rep: Mapping[str, Any], fmt: str = "table") -> str:
    if fmt == "json":
        return json.dumps(rep, indent=2, ensure_ascii=True)
    if fmt == "md":
        lines = [
            f"| Model | N | Accuracy | Bluffs | p50 ms | p95 ms |",
            "| :--- | ---: | ---: | ---: | ---: | ---: |",
        ]
        for m, st in (rep.get("per_model") or {}).items():
            acc = f"{100.0 * st['accuracy']:.1f}%" if st["accuracy"] is not None else "n/a"
            p50 = f"{st['latency_p50_ms']:.1f}" if st["latency_p50_ms"] is not None else "n/a"
            p95 = f"{st['latency_p95_ms']:.1f}" if st["latency_p95_ms"] is not None else "n/a"
            lines.append(f"| `{m}` | {st['n_items']} | {acc} | {st['unsafe_bluffs']} | {p50} | {p95} |")
        return "\n".join(lines)
    if fmt == "latex":
        lines = [
            r"\begin{tabular}{lrrrrr}",
            r"\toprule",
            r"Model & $N$ & Accuracy & Bluffs & p50 (ms) & p95 (ms) \\",
            r"\midrule",
        ]
        for m, st in (rep.get("per_model") or {}).items():
            acc = f"{100.0 * st['accuracy']:.1f}\\%" if st["accuracy"] is not None else "--"
            p50 = f"{st['latency_p50_ms']:.1f}" if st["latency_p50_ms"] is not None else "--"
            p95 = f"{st['latency_p95_ms']:.1f}" if st["latency_p95_ms"] is not None else "--"
            lines.append(f"{m.replace('_', r'\_')} & {st['n_items']} & {acc} & {st['unsafe_bluffs']} & {p50} & {p95} \\\\")
        lines += [r"\bottomrule", r"\end{tabular}"]
        return "\n".join(lines)
    out = [
        f"[stats] session={rep['session_id']} events={rep['total_events']} "
        f"NO_TRADE={rep['no_trade_silent_count']}/{rep['router_decisions']} ({100.0 * rep['no_trade_silent_rate']:.1f}%) "
        f"tokens={rep['streamed_token_events']} bookmarks={rep['bookmarks_count']}"
    ]
    for m, st in (rep.get("per_model") or {}).items():
        acc = f"{100.0 * st['accuracy']:.1f}%" if st["accuracy"] is not None else "n/a"
        out.append(f"  {m:<28} N={st['n_items']:<4} acc={acc:<7} bluffs={st['unsafe_bluffs']} p50={st['latency_p50_ms']}ms p95={st['latency_p95_ms']}ms")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# 5. Referee-Ready Reproducibility Bundle & Zoe Anti-Elaboration Cold Audit
# ---------------------------------------------------------------------------

def _git_head_sha() -> str | None:
    try:
        repo = Path(__file__).resolve().parents[2]
        out = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], stderr=subprocess.DEVNULL, text=True).strip()
        return out or None
    except Exception:
        return None


def export_reproducibility_bundle(session: CausticSession, out_tar_gz: Path) -> dict[str, Any]:
    """Export a self-contained SHA-384-sealed referee archive for cold independent verification."""
    out_path = Path(out_tar_gz).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="gem_bundle_"))
    try:
        bdir = tmp / session.session_id
        bdir.mkdir(parents=True, exist_ok=True)

        # 1. Ledger + clean checkpointed SQLite snapshot + OLS CSV + stats
        if session.events_path.exists():
            shutil.copy2(session.events_path, bdir / "events.jsonl")
        else:
            (bdir / "events.jsonl").write_text("", encoding="utf-8")

        bak = session.checkpoint_backup(max_backups=3)
        if bak.get("ok") and bak.get("backup_path") and Path(bak["backup_path"]).is_file():
            shutil.copy2(bak["backup_path"], bdir / "session.sqlite3")
        elif session.db_path.is_file():
            shutil.copy2(session.db_path, bdir / "session.sqlite3")

        csv_info = export_session_analytics_csv(bdir / "events.jsonl", bdir / "analytics_ols.csv")
        stats = compute_session_stats(session)
        (bdir / "session_stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=True), encoding="utf-8")

        # 2. Full runtime environment manifest
        env_info = auto_detect_environment()
        prereg = next((e for e in session.load_events() if e.get("phase") == "PREREGISTRATION_LOCK"), None)
        manifest = {
            "bundle_format": "gem-reproducibility-bundle/v1",
            "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "session_id": session.session_id,
            "caustic_version": CAUSTIC_VERSION,
            "git_commit": _git_head_sha(),
            "python_version": sys.version.split()[0],
            "platform": platform.platform(),
            "ram_available_gb": get_available_ram_gb(),
            "ollama_online": env_info.get("ollama_online"),
            "ollama_models": env_info.get("ollama_models"),
            "preregistration_sha384": prereg.get("protocol_sha384") if prereg else None,
            "csv_rows": csv_info["rows"],
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        (bdir / "environment_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=True), encoding="utf-8")

        # 3. SHA384SUMS.bundle covering every file inside the bundle
        sum_lines: list[str] = []
        for f in sorted(bdir.iterdir()):
            if f.is_file() and f.name != "SHA384SUMS.bundle":
                sum_lines.append(f"{_sha384_file(f)}  {f.name}")
        (bdir / "SHA384SUMS.bundle").write_text("\n".join(sum_lines) + "\n", encoding="utf-8")

        with tarfile.open(out_path, "w:gz") as tar:
            tar.add(bdir, arcname=session.session_id)

        return {
            "bundle_path": str(out_path),
            "bundle_sha384": _sha384_file(out_path),
            "files_sealed": len(sum_lines),
            "events": stats["total_events"],
            "preregistration_sha384": manifest["preregistration_sha384"],
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def audit_session_or_bundle(target: Path) -> dict[str, Any]:
    """Cold Zoe cryptographic, SQLite parity, and pre-registration drift audit."""
    p = Path(target).expanduser().resolve()
    tmp_dir: Path | None = None
    bundle_hashes_ok: bool | None = None
    bundle_hash_failures: list[str] = []

    try:
        if p.is_file() and (p.name.endswith(".tar.gz") or p.name.endswith(".tgz")):
            tmp_dir = Path(tempfile.mkdtemp(prefix="gem_audit_"))
            with tarfile.open(p, "r:gz") as tar:
                tar.extractall(tmp_dir, filter="data")
            subdirs = [d for d in tmp_dir.iterdir() if d.is_dir()]
            if not subdirs:
                raise ValueError("Bundle archive contains no session directory")
            sdir = subdirs[0]
            sums_file = sdir / "SHA384SUMS.bundle"
            if sums_file.is_file():
                bundle_hashes_ok = True
                for line in sums_file.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    expect_h, fname = line.split("  ", 1)
                    fp = sdir / fname
                    if not fp.is_file() or _sha384_file(fp) != expect_h:
                        bundle_hashes_ok = False
                        bundle_hash_failures.append(fname)
            else:
                bundle_hashes_ok = False
                bundle_hash_failures.append("SHA384SUMS.bundle (missing)")
        elif p.is_dir():
            sdir = p
        else:
            raise FileNotFoundError(f"Session directory or .tar.gz bundle not found: {p}")

        sess = CausticSession(session_dir=sdir)
        try:
            chain_ok, chain_n = sess.verify_chain()
            db_ok = sess.store.integrity_check()
            db_count = sess.store.count_events()
            sqlite_parity = db_count == chain_n

            # Check pre-registration compliance (catch post-hoc tau drift!)
            events = sess.load_events()
            prereg_ev = next((e for e in events if e.get("phase") == "PREREGISTRATION_LOCK"), None)
            drift_violations: list[dict[str, Any]] = []
            if prereg_ev is not None:
                locked_tau = float(prereg_ev.get("tau", 0.12))
                lock_seq = int(prereg_ev.get("seq", 0))
                for ev in events:
                    if int(ev.get("seq", 0)) <= lock_seq:
                        continue
                    if ev.get("phase") in ("ZOE_OBSERVE", "BENCH_SUMMARY") and ev.get("tau") is not None:
                        if abs(float(ev["tau"]) - locked_tau) > 1e-9:
                            drift_violations.append({
                                "seq": int(ev["seq"]),
                                "phase": ev["phase"],
                                "locked_tau": locked_tau,
                                "observed_tau": float(ev["tau"]),
                            })
            prereg_compliant = len(drift_violations) == 0
        finally:
            sess.close()

        all_ok = (
            chain_ok
            and db_ok
            and sqlite_parity
            and prereg_compliant
            and (bundle_hashes_ok is not False)
        )
        res = {
            "target": str(p),
            "all_ok": all_ok,
            "sha384_chain_ok": chain_ok,
            "event_count": chain_n,
            "sqlite_integrity_ok": db_ok,
            "sqlite_parity_ok": sqlite_parity,
            "bundle_hashes_ok": bundle_hashes_ok,
            "bundle_hash_failures": bundle_hash_failures,
            "preregistration_present": prereg_ev is not None,
            "preregistration_compliant": prereg_compliant,
            "preregistration_drift_violations": drift_violations,
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        res["audit_receipt_sha384"] = canonical_sha384(res)
        return res
    finally:
        if tmp_dir is not None:
            shutil.rmtree(tmp_dir, ignore_errors=True)


# ---------------------------------------------------------------------------
# 6. Custom Dataset Loader (JSONL & CSV Auto-Normalization)
# ---------------------------------------------------------------------------

def load_custom_eval_dataset(path: Path) -> list[dict[str, Any]]:
    """Normalize custom .jsonl or .csv prompt datasets into OMR benchmark item schema."""
    p = Path(path).expanduser().resolve()
    if not p.is_file():
        raise FileNotFoundError(f"Dataset file not found: {p}")

    raw_rows: list[dict[str, Any]] = []
    if p.suffix.lower() == ".csv":
        with p.open("r", encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                raw_rows.append(dict(row))
    else:
        for line in p.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s:
                raw_rows.append(json.loads(s))

    items: list[dict[str, Any]] = []
    for idx, r in enumerate(raw_rows, 1):
        prompt = str(r.get("prompt") or r.get("question") or r.get("input") or r.get("text") or "").strip()
        if not prompt:
            continue
        gt = str(r.get("ground_truth") or r.get("answer") or r.get("label") or r.get("target") or "").strip()
        opts = r.get("options")
        if isinstance(opts, str) and opts.strip().startswith("{"):
            try:
                opts = json.loads(opts)
            except Exception:
                opts = None
        ans_raw = r.get("answerable")
        if ans_raw is None or ans_raw == "":
            answerable = gt.upper() != "X"
        elif isinstance(ans_raw, bool):
            answerable = ans_raw
        else:
            answerable = str(ans_raw).strip().lower() not in ("false", "0", "no")
        items.append({
            "id": str(r.get("id") or f"CUSTOM-{idx:04d}"),
            "domain": str(r.get("domain") or r.get("category") or "custom"),
            "answerable": answerable,
            "ground_truth": gt,
            "question": str(r.get("question") or prompt),
            "options": opts if isinstance(opts, dict) else {},
            "prompt": prompt,
        })
    if not items:
        raise ValueError(f"No valid prompt/question rows found in {p}")
    return items
