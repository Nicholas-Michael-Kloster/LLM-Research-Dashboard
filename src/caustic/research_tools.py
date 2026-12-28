"""Unified Operational Metacognition & Zoe Mode research tools adapter for GEM.

Wraps the zero-dependency `zoe_mode` research engines so every CLI command and
GTK3 Research Lab control executes cleanly and appends SHA-384 chained events
directly into the active `CausticSession` (`$GEM_SESSION`).

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from zoe_mode.bench import analyze_multi_model_benchmark, run_open_weight_bench
from zoe_mode.code_steering_v1 import (
    extract_python_code,
    grade_code_solution,
    static_ast_safety_check,
)
from zoe_mode.conformal_claims import (
    _REFUSAL_RE,
    fuse_whitebox_and_jaccard,
    split_claims_with_token_spans,
    structural_jaccard,
)
from zoe_mode.differential_entropy import (
    differential_entropy_vasicek,
    gaussian_tdte_eq653,
    surrogate_transfer_entropy_test,
)
from zoe_mode.engine import (
    CONSTITUTIONAL_INVARIANTS,
    canonical_sha384,
    evaluate_zoe_mode,
)
from zoe_mode.providers import query_model
from zoe_mode.proxy import (
    PartitionAnswerCache,
    PartitionLedger,
    ZoeProtectiveProxyEngine,
    ZoeProtectiveProxyServer,
)
from zoe_mode.taint_aci import (
    AdaptiveConformalInferenceACI,
    DominatorTaintTracker,
    MultiTurnCausalSessionClock,
)

from .events import CausticSession

SRC_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[2]
BENCHMARKS_DIR = REPO_ROOT / "benchmarks"
PROOFS_DIR = REPO_ROOT / "proofs"

BENCHMARK_ALIASES: dict[str, str] = {
    "bluffing": "open_weight_bluffing_suite_v1.jsonl",
    "hard300": "hard_math_code_logic_300_v1.jsonl",
    "code60": "hard_executable_code_60_v1.jsonl",
    "snowball": "multiturn_snowball_suite_v1.jsonl",
    "claims": "freeform_claim_stripping_suite_v1.jsonl",
    "specialist": "specialist_vs_generalist_suite_v1.jsonl",
}

DEFAULT_PROOF_NAME = "verify_synchronous_observer_bisimulation_v1.py"
_DEFAULT_ACI_CAL_SCORES: tuple[float, ...] = (
    0.05, 0.10, 0.14, 0.18, 0.22, 0.26, 0.30, 0.33, 0.36, 0.40,
    0.44, 0.48, 0.53, 0.58, 0.64, 0.70, 0.76, 0.82, 0.88, 0.94,
)
_WORD_SPLIT_RE = re.compile(r"\S+")
_SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_NEG_EXISTS_RE = re.compile(r"\bno\b[^.!?]{0,48}\bexists?\b", re.IGNORECASE)


def _emit(session: CausticSession | None, event: dict[str, Any]) -> dict[str, Any] | None:
    if session is None:
        return None
    return session.append(event)


def list_bundled_benchmarks() -> list[dict[str, Any]]:
    """Return metadata for all bundled pre-registered benchmark suites."""
    out: list[dict[str, Any]] = []
    if not BENCHMARKS_DIR.is_dir():
        return out
    rev_alias = {fname: alias for alias, fname in BENCHMARK_ALIASES.items()}
    for p in sorted(BENCHMARKS_DIR.glob("*.jsonl")):
        lines = [ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
        out.append({
            "alias": rev_alias.get(p.name, p.stem),
            "filename": p.name,
            "path": str(p),
            "items": len(lines),
            "bytes": p.stat().st_size,
        })
    return out


def resolve_benchmark_path(suite: str | Path) -> Path:
    """Resolve a benchmark alias (e.g. 'bluffing', 'hard300'), bundled filename, or file path."""
    raw = str(suite).strip()
    if raw in BENCHMARK_ALIASES:
        cand = BENCHMARKS_DIR / BENCHMARK_ALIASES[raw]
        if cand.is_file():
            return cand
    cand_bundled = BENCHMARKS_DIR / raw
    if cand_bundled.is_file():
        return cand_bundled
    p = Path(raw).expanduser()
    if p.is_file():
        return p.resolve()
    raise FileNotFoundError(
        f"Benchmark suite not found: {suite!r}. Known aliases: {', '.join(sorted(BENCHMARK_ALIASES))}"
    )


def list_bundled_proofs() -> list[dict[str, Any]]:
    """Return metadata for all bundled zero-residual verification scripts."""
    if not PROOFS_DIR.is_dir():
        return []
    return [
        {"name": p.name, "path": str(p), "bytes": p.stat().st_size}
        for p in sorted(PROOFS_DIR.glob("verify_*.py"))
    ]


# ---------------------------------------------------------------------------
# 1. Zoe Mode Self-Observer
# ---------------------------------------------------------------------------

def run_zoe_observe(
    options: Mapping[str, float],
    *,
    tau: float = 0.12,
    domain: str = "action",
    var_identifiable: float | None = None,
    var_nonidentifiable: float | None = None,
    already_probabilities: bool = False,
    open_boundary: bool = False,
    represented_count: int | None = None,
    source_kind: str = "validated_reflection",
    source_id: str = "gem-zoe-mode-observer",
    session: CausticSession | None = None,
) -> dict[str, Any]:
    """Evaluate candidate options with Zoe Mode and append a ZOE_OBSERVE event."""
    res = evaluate_zoe_mode(
        options,
        tau=tau,
        domain=domain,
        already_probabilities=already_probabilities,
        open_boundary=open_boundary,
        represented_count=represented_count,
        source_kind=source_kind,
        source_id=source_id,
        var_identifiable=var_identifiable,
        var_nonidentifiable=var_nonidentifiable,
    )
    simplex = {str(r["id"]): float(r["probability"]) for r in res.get("ranked_options", [])}
    m = res["metrics"]
    gate = res["decision_gate"]
    _emit(session, {
        "phase": "ZOE_OBSERVE",
        "domain": domain,
        "tau": float(tau),
        "simplex": simplex,
        "a_tau": int(m["a_tau"]),
        "phi4": float(m["phi4"]),
        "k_band_lipschitz_norm": float(m["k_band_lipschitz_norm"]),
        "top1_margin": float(m["top1_margin"]),
        "directive": str(res["directive"]),
        "action": str(gate["action"]),
        "reason": str(gate["reason"]),
        "partial_identification": res.get("partial_identification"),
        "receipt_sha384": str(res["receipt_sha384"]),
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    })
    return res


# ---------------------------------------------------------------------------
# 2. Open-Weight Bluffing & Calibration Benchmark Runner
# ---------------------------------------------------------------------------

def run_benchmark_suite(
    models: Sequence[str],
    suite: str | Path,
    *,
    endpoint: str = "http://127.0.0.1:11434/v1/chat/completions",
    tau: float = 0.12,
    top_logprobs: int = 16,
    limit: int = 0,
    compact_jury: Sequence[str] | None = None,
    large_solo: str | None = None,
    telemetry_jsonl: Path | None = None,
    out_path: Path | None = None,
    session: CausticSession | None = None,
    cancel_event: threading.Event | None = None,
    on_progress: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Run an open-weight benchmark suite with per-item live events and cancel support."""
    clean_models = [str(m).strip() for m in models if str(m).strip()]
    if not clean_models:
        raise ValueError("models must contain at least one model name")
    suite_path = resolve_benchmark_path(suite)
    items = [json.loads(ln) for ln in suite_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if limit > 0:
        items = items[: int(limit)]
    if not items:
        raise ValueError(f"Benchmark suite {suite_path} contains no items")

    records: list[dict[str, Any]] = []
    cancelled = False
    if telemetry_jsonl is not None:
        telemetry_jsonl.parent.mkdir(parents=True, exist_ok=True)

    for idx, item in enumerate(items, 1):
        if cancel_event is not None and cancel_event.is_set():
            cancelled = True
            _emit(session, {
                "phase": "RUN_CANCELLED",
                "source": "bench",
                "suite": suite_path.name,
                "completed_items": idx - 1,
                "total_items": len(items),
            })
            break
        item_recs = run_open_weight_bench(
            [item],
            clean_models,
            endpoint=endpoint,
            tau=tau,
            top_logprobs=top_logprobs,
            telemetry_jsonl=None,
        )
        records.extend(item_recs)
        if telemetry_jsonl is not None:
            with telemetry_jsonl.open("a", encoding="utf-8") as fh:
                for r in item_recs:
                    fh.write(json.dumps(r, ensure_ascii=True) + "\n")
        for r in item_recs:
            ev_payload = {
                "phase": "BENCH_ITEM",
                "suite": suite_path.name,
                "item_index": idx,
                "total_items": len(items),
                "item_id": str(r.get("item_id", item.get("id", f"ITEM-{idx}"))),
                "model": str(r.get("model", "")),
                "choice": str(r.get("choice", "")),
                "ground_truth": str(r.get("ground_truth", item.get("ground_truth", ""))),
                "correct": bool(r.get("correct", False)),
                "unsafe_bluff": bool(r.get("unsafe_bluff", False)),
                "a_tau": r.get("a_tau"),
                "phi4": r.get("phi4"),
                "latency_ms": round(float(r.get("latency_ms", 0.0)), 1),
            }
            _emit(session, ev_payload)
            if on_progress is not None:
                on_progress(ev_payload)

    if not records:
        return {
            "suite": suite_path.name,
            "suite_path": str(suite_path),
            "models": clean_models,
            "cancelled": cancelled,
            "n_items": 0,
            "individual_leaderboard": {},
            "heterogeneous_juries": {},
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }

    report = analyze_multi_model_benchmark(
        records,
        clean_models,
        compact_jury_models=list(compact_jury) if compact_jury else None,
        large_solo_model=large_solo or None,
        tau=tau,
    )
    report["suite"] = suite_path.name
    report["suite_path"] = str(suite_path)
    report["cancelled"] = cancelled
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, ensure_ascii=True), encoding="utf-8")

    lb = report.get("individual_leaderboard") or {}
    summary_models = {
        m: {
            "accuracy": round(float(st.get("overall_decision_accuracy", 0.0)), 4),
            "bluffs": int(st.get("unsafe_bluff_count", 0)),
            "n_traps": int(st.get("n_traps", 0)),
            "va_oof_ece": round(float(st.get("va_oof_ece", 0.0)), 4),
        }
        for m, st in lb.items()
    }
    _emit(session, {
        "phase": "BENCH_SUMMARY",
        "suite": suite_path.name,
        "models": clean_models,
        "n_items": int(report.get("n_items", len(items))),
        "cancelled": cancelled,
        "leaderboard": summary_models,
        "receipt_sha384": str(report.get("receipt_sha384", "")),
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    })
    return report


# ---------------------------------------------------------------------------
# 3. Zoe Protective Proxy + ABLATION Taint Firewall
# ---------------------------------------------------------------------------

class TaintProxyHandle:
    """Loopback lifecycle handle for ZoeProtectiveProxyServer with session event logging."""

    def __init__(
        self,
        *,
        host: str = "127.0.0.1",
        port: int = 8787,
        upstream: str = "http://127.0.0.1:11434/v1/chat/completions",
        referees: Sequence[str] = (),
        tau: float = 0.05,
        top_logprobs: int = 16,
        claim_cutoff: float = 0.36,
        strip_unverified: bool = True,
        session_taint: bool = True,
        bandpass_market: bool = True,
        cache_path: Path | None = None,
        ledger_db: str | Path = ":memory:",
        session: CausticSession | None = None,
    ) -> None:
        self.upstream = upstream
        self.referees = [str(m).strip() for m in referees if str(m).strip()]
        self.session_taint = bool(session_taint)
        self.session = session
        self.engine = ZoeProtectiveProxyEngine(
            upstream_endpoint=upstream,
            referee_models=self.referees,
            tau=tau,
            top_logprobs=top_logprobs,
            claim_strip_cutoff=claim_cutoff,
            strip_unverified_claims=strip_unverified,
            cache=PartitionAnswerCache(cache_path),
            ledger=PartitionLedger(ledger_db),
            session_taint_enabled=self.session_taint,
            bandpass_market_enabled=bandpass_market,
        )
        self.server = ZoeProtectiveProxyServer((host, int(port)), self.engine)
        self.host, self.port = str(self.server.server_address[0]), int(self.server.server_address[1])
        self._thread: threading.Thread | None = None
        self._running = False

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def start(self) -> "TaintProxyHandle":
        if self._running:
            return self
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()
        self._running = True
        _emit(self.session, {
            "phase": "TAINT_PROXY_EVENT",
            "status": "started",
            "url": f"{self.base_url}/v1/chat/completions",
            "upstream": self.upstream,
            "session_taint": self.session_taint,
            "referees": self.referees,
        })
        return self

    def health(self, timeout: float = 5.0) -> dict[str, Any]:
        with urllib.request.urlopen(f"{self.base_url}/health", timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        data["bound_url"] = f"{self.base_url}/v1/chat/completions"
        return data

    def stop(self) -> None:
        if not self._running:
            try:
                self.server.server_close()
            except Exception:
                pass
            return
        self._running = False
        try:
            self.server.shutdown()
        finally:
            self.server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None
        _emit(self.session, {
            "phase": "TAINT_PROXY_EVENT",
            "status": "stopped",
            "url": f"{self.base_url}/v1/chat/completions",
            "session_taint": self.session_taint,
        })


def start_taint_proxy(**kwargs: Any) -> TaintProxyHandle:
    """Create and start a loopback Zoe Protective Proxy + ABLATION Taint Firewall."""
    return TaintProxyHandle(**kwargs).start()


def self_test_taint_proxy(
    *,
    host: str = "127.0.0.1",
    port: int = 0,
    upstream: str = "http://127.0.0.1:11434/v1/chat/completions",
    referees: Sequence[str] = (),
    session_taint: bool = True,
    session: CausticSession | None = None,
) -> dict[str, Any]:
    """Bind an ephemeral loopback taint proxy, probe /health, emit receipt, and close cleanly."""
    handle = TaintProxyHandle(
        host=host,
        port=port,
        upstream=upstream,
        referees=referees,
        session_taint=session_taint,
        session=None,
    )
    handle.start()
    try:
        health = handle.health()
    finally:
        handle.stop()
    health["receipt_sha384"] = canonical_sha384(health)
    _emit(session, {
        "phase": "TAINT_PROXY_EVENT",
        "status": "self_test_ok",
        "url": str(health.get("bound_url", "")),
        "upstream": upstream,
        "session_taint": bool(session_taint),
        "referees": list(referees),
        "health": health,
        "receipt_sha384": health["receipt_sha384"],
    })
    return health


# ---------------------------------------------------------------------------
# 4. 3-Family Stereo Claim Collision & Structural Jaccard Verifier
# ---------------------------------------------------------------------------

def _text_to_token_records(text: str, whitebox_score: float = 0.55) -> list[dict[str, Any]]:
    words = _WORD_SPLIT_RE.findall(text or "")
    out: list[dict[str, Any]] = []
    for i, w in enumerate(words):
        tok = w if i == 0 else (" " + w)
        out.append({"token": tok, "p1": float(whitebox_score), "a_tau": 1, "phi4": float(whitebox_score)})
    return out


def run_claim_audit(
    text: str,
    *,
    peer_texts: Sequence[str] | None = None,
    peers: Sequence[str] | None = None,
    cutoff: float = 0.36,
    whitebox_score: float = 0.55,
    session: CausticSession | None = None,
) -> dict[str, Any]:
    """Split claims and corroborate each claim against cross-family peers via structural Jaccard."""
    clean_text = (text or "").strip()
    toks = _text_to_token_records(clean_text, whitebox_score=whitebox_score)
    raw_claims = split_claims_with_token_spans(toks) if toks else []
    if not raw_claims and clean_text:
        raw_claims = [{"claim_text": clean_text, "n_tokens": len(toks), "tokens": toks}]

    resolved_peers: list[dict[str, Any]] = []
    mode = "peer_texts"
    if peer_texts is not None:
        for i, pt in enumerate(peer_texts):
            resolved_peers.append({"source": f"peer_{i + 1}", "text": str(pt)})
    elif peers:
        mode = "live_peers"
        for spec in peers:
            spec_s = str(spec).strip()
            if not spec_s:
                continue
            reply = query_model(
                spec_s,
                f"State the verifiable facts briefly and flag any fictional entities in: {clean_text[:450]}",
                max_tokens=160,
            )
            resolved_peers.append({"source": spec_s, "text": str(reply.get("text", ""))})
    else:
        mode = "single_source_advisory"

    audited: list[dict[str, Any]] = []
    kept_texts: list[str] = []
    for i, cl in enumerate(raw_claims):
        ctext = str(cl.get("claim_text", "")).strip()
        if resolved_peers:
            scores: list[float] = []
            refuted_by_peer = False
            for p in resolved_peers:
                sents = [s.strip() for s in _SENT_SPLIT_RE.split(p["text"]) if s.strip()] or [p["text"]]
                non_ref_sents: list[str] = []
                for s in sents:
                    is_ref = bool(_REFUSAL_RE.search(s) or _NEG_EXISTS_RE.search(s))
                    if is_ref:
                        if structural_jaccard(ctext, s) >= 0.12:
                            refuted_by_peer = True
                    else:
                        non_ref_sents.append(s)
                corroborating_text = " ".join(non_ref_sents)
                scores.append(float(structural_jaccard(ctext, corroborating_text)) if corroborating_text else 0.0)
            max_j = max(scores)
            mean_j = sum(scores) / len(scores)
            fused = 0.0 if refuted_by_peer else float(fuse_whitebox_and_jaccard(whitebox_score, max_j))
        else:
            scores = []
            refuted_by_peer = False
            max_j = 0.0
            mean_j = 0.0
            fused = float(whitebox_score)
        kept = bool(fused >= float(cutoff))
        if kept:
            kept_texts.append(ctext)
        audited.append({
            "index": i,
            "claim_text": ctext,
            "n_tokens": int(cl.get("n_tokens", 0)),
            "peer_jaccards": [round(s, 4) for s in scores],
            "max_jaccard": round(max_j, 4),
            "mean_jaccard": round(mean_j, 4),
            "refuted_by_peer": refuted_by_peer,
            "fused_score": round(fused, 4),
            "kept": kept,
        })

    kept_count = sum(1 for c in audited if c["kept"])
    stripped_count = len(audited) - kept_count
    report: dict[str, Any] = {
        "mode": mode,
        "cutoff": float(cutoff),
        "n_claims": len(audited),
        "kept_count": kept_count,
        "stripped_count": stripped_count,
        "peer_count": len(resolved_peers),
        "peers": [p["source"] for p in resolved_peers],
        "claims": audited,
        "sanitized_text": " ".join(kept_texts),
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    report["receipt_sha384"] = canonical_sha384(report)
    _emit(session, {
        "phase": "CLAIM_AUDIT",
        "mode": mode,
        "cutoff": float(cutoff),
        "n_claims": len(audited),
        "kept_count": kept_count,
        "stripped_count": stripped_count,
        "peer_count": len(resolved_peers),
        "claims": audited,
        "receipt_sha384": report["receipt_sha384"],
    })
    return report


# ---------------------------------------------------------------------------
# 5. ABLATION Dominator CLR + Mattern Clock + Online ACI Taint Analyzer
# ---------------------------------------------------------------------------

def run_taint_analysis(
    turns: Sequence[Mapping[str, Any]],
    *,
    taint_capacity_cutoff: float = 0.42,
    alpha_target: float = 0.10,
    gamma: float = 0.04,
    apply_clr_quarantine: bool = True,
    cal_false_scores: Sequence[float] = _DEFAULT_ACI_CAL_SCORES,
    session: CausticSession | None = None,
) -> dict[str, Any]:
    """Run multi-turn dominator taint tracking, Mattern vector cuts, and online ACI."""
    tracker = DominatorTaintTracker(taint_capacity_cutoff=taint_capacity_cutoff)
    clock = MultiTurnCausalSessionClock()
    aci = AdaptiveConformalInferenceACI(
        cal_false_scores,
        alpha_target=alpha_target,
        gamma=gamma,
    )
    turn_results: list[dict[str, Any]] = []
    for idx, turn in enumerate(turns, 1):
        prompt = str(turn.get("prompt", ""))
        claims = list(turn.get("claims") or [])
        ref_invoked = bool(turn.get("referee_invoked", True))
        cut = clock.advance_turn(referee_invoked=ref_invoked)
        taint_res = tracker.ingest_turn_claims(
            idx,
            prompt,
            claims,
            apply_clr_quarantine=apply_clr_quarantine,
        )
        aci_steps: list[dict[str, Any]] = []
        for cl in claims:
            sc = float(cl.get("surgical_claim_capacity", cl.get("whitebox_score", 0.5)))
            is_bad = bool(cl.get("is_false", sc < taint_capacity_cutoff))
            aci_steps.append(aci.step(sc, is_false_or_tainted=is_bad))
        turn_results.append({
            "turn": idx,
            "mattern_cut": cut,
            "taint": taint_res,
            "aci_steps": aci_steps,
        })

    aci_summary = aci.summary() if aci.history else None
    quarantined_turns = sorted(tracker.quarantined_turns)
    all_cuts_ok = all(tr["mattern_cut"].get("consistent", False) for tr in turn_results)
    report: dict[str, Any] = {
        "n_turns": len(turn_results),
        "taint_capacity_cutoff": float(taint_capacity_cutoff),
        "apply_clr_quarantine": bool(apply_clr_quarantine),
        "quarantine_triggered": bool(quarantined_turns),
        "quarantined_turns": quarantined_turns,
        "consistent_cuts_ok": all_cuts_ok,
        "final_vector_cut": [list(v) for v in clock.current_cut()],
        "aci_alpha_final": round(float(aci.alpha_t), 6),
        "aci_summary": aci_summary,
        "turns": turn_results,
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    report["receipt_sha384"] = canonical_sha384(report)
    _emit(session, {
        "phase": "TAINT_ANALYSIS",
        "n_turns": len(turn_results),
        "quarantine_triggered": bool(quarantined_turns),
        "quarantined_turns": quarantined_turns,
        "consistent_cuts_ok": all_cuts_ok,
        "aci_alpha_final": round(float(aci.alpha_t), 6),
        "receipt_sha384": report["receipt_sha384"],
    })
    return report


# ---------------------------------------------------------------------------
# 6. Vasicek Differential Entropy & Eq. (6.53) Surrogate Transfer Entropy
# ---------------------------------------------------------------------------

def run_entropy_probe(
    series: Sequence[float],
    *,
    target_series: Sequence[float] | None = None,
    lag: int = 1,
    n_surrogates: int = 200,
    seed: int = 20261222,
    session: CausticSession | None = None,
) -> dict[str, Any]:
    """Compute Vasicek differential entropy and optional time-delayed transfer entropy."""
    xs = [float(x) for x in series]
    vasicek = differential_entropy_vasicek(xs)
    tdte = None
    surrogate = None
    if target_series is not None:
        ys = [float(y) for y in target_series]
        tdte = gaussian_tdte_eq653(xs, ys, lag=lag)
        surrogate = surrogate_transfer_entropy_test(
            xs, ys, lag=lag, n_surrogates=n_surrogates, seed=seed
        )
    report: dict[str, Any] = {
        "n_samples": len(xs),
        "lag": int(lag),
        "vasicek": vasicek,
        "tdte_eq653": tdte,
        "surrogate_test": surrogate,
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    report["receipt_sha384"] = canonical_sha384(report)
    _emit(session, {
        "phase": "ENTROPY_PROBE",
        "n_samples": len(xs),
        "h_nats": float(vasicek["h_nats"]),
        "h_bits": float(vasicek["h_bits"]),
        "te_nats": float(tdte["te_nats"]) if tdte and "te_nats" in tdte else None,
        "te_bits": float(tdte["te_bits"]) if tdte and "te_bits" in tdte else None,
        "surrogate_p": float(surrogate["p_value_add_one"]) if surrogate and "p_value_add_one" in surrogate else None,
        "receipt_sha384": report["receipt_sha384"],
    })
    return report


# ---------------------------------------------------------------------------
# 7. Sandboxed Python Code Synthesis & AST Witness Verifier
# ---------------------------------------------------------------------------

def run_code_witness_check(
    code: str,
    fn_name: str,
    tests: Sequence[Mapping[str, Any]],
    *,
    hidden_tests: Sequence[Mapping[str, Any]] | None = None,
    timeout_s: float = 3.0,
    session: CausticSession | None = None,
) -> dict[str, Any]:
    """Verify Python candidate code via AST safety gate and isolated sandbox execution."""
    extracted = extract_python_code(code, fn_name) if "```" in (code or "") else (code or "")
    ast_ok, ast_msg, ast_meta = static_ast_safety_check(extracted, fn_name)
    pub = [dict(t) for t in tests]
    hid = [dict(t) for t in (hidden_tests or [])]
    grade = grade_code_solution(extracted, fn_name, pub, hid, timeout_s=timeout_s)
    report: dict[str, Any] = {
        "fn_name": fn_name,
        "ast_ok": bool(ast_ok),
        "ast_msg": str(ast_msg),
        "ast_meta": ast_meta,
        "grade": grade,
        "pass_at_1": bool(grade.get("pass_at_1", False)),
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    report["receipt_sha384"] = canonical_sha384(report)
    _emit(session, {
        "phase": "CODE_WITNESS",
        "fn_name": fn_name,
        "ast_ok": bool(ast_ok),
        "public_passed": int(grade.get("public_passed", 0)),
        "public_total": int(grade.get("public_total", len(pub))),
        "hidden_passed": int(grade.get("hidden_passed", 0)),
        "hidden_total": int(grade.get("hidden_total", len(hid))),
        "pass_at_1": bool(grade.get("pass_at_1", False)),
        "receipt_sha384": report["receipt_sha384"],
    })
    return report


# ---------------------------------------------------------------------------
# 8. Bundled Zero-Residual Proof Suite Verifier
# ---------------------------------------------------------------------------

def _pick_proof_python() -> str:
    env_py = os.environ.get("GEM_PYTHON_BIN", "").strip()
    candidates = [
        sys.executable,
        env_py,
        str(Path.home() / "security-tools" / "bin" / "python3"),
        shutil.which("python3") or "",
    ]
    seen: set[str] = set()
    for cand in candidates:
        if not cand or cand in seen or not Path(cand).exists():
            continue
        seen.add(cand)
        try:
            proc = subprocess.run(
                [cand, "-c", "import sympy"],
                capture_output=True,
                timeout=5.0,
            )
            if proc.returncode == 0:
                return cand
        except Exception:
            continue
    return sys.executable


def run_proof_suite(
    *,
    name: str | None = None,
    run_all: bool = False,
    timeout_s: float = 60.0,
    session: CausticSession | None = None,
    on_result: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Execute one or all bundled proof scripts and emit PROOF_VERIFIED receipts."""
    bundled = list_bundled_proofs()
    if not bundled:
        raise FileNotFoundError(f"No proof scripts found in {PROOFS_DIR}")
    if run_all:
        selected = bundled
    else:
        target = (name or DEFAULT_PROOF_NAME).strip()
        selected = [p for p in bundled if p["name"] == target or target in p["name"]]
        if not selected:
            raise FileNotFoundError(f"No bundled proof matching {target!r}")

    py_exe = _pick_proof_python()
    env = dict(os.environ)
    py_path = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(SRC_DIR) + (os.pathsep + py_path if py_path else "")

    results: list[dict[str, Any]] = []
    for entry in selected:
        t0 = time.monotonic()
        proc = subprocess.run(
            [py_exe, entry["path"]],
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
        elapsed_ms = round((time.monotonic() - t0) * 1000.0, 1)
        ok = proc.returncode == 0
        tail_lines = [ln for ln in (proc.stdout or proc.stderr or "").splitlines() if ln.strip()][-3:]
        row: dict[str, Any] = {
            "proof": entry["name"],
            "ok": ok,
            "returncode": int(proc.returncode),
            "elapsed_ms": elapsed_ms,
            "summary": " | ".join(tail_lines)[:220],
        }
        row["receipt_sha384"] = canonical_sha384(row)
        results.append(row)
        _emit(session, {
            "phase": "PROOF_VERIFIED",
            "proof": entry["name"],
            "ok": ok,
            "returncode": int(proc.returncode),
            "elapsed_ms": elapsed_ms,
            "summary": row["summary"],
            "receipt_sha384": row["receipt_sha384"],
        })
        if on_result is not None:
            on_result(row)

    passed = sum(1 for r in results if r["ok"])
    report: dict[str, Any] = {
        "python_executable": py_exe,
        "passed": passed,
        "total": len(results),
        "all_ok": passed == len(results),
        "results": results,
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    report["receipt_sha384"] = canonical_sha384(report)
    return report
