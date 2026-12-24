"""Command-line interface for Zoe Mode."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from .bench import analyze_multi_model_benchmark, run_open_weight_bench
from .engine import CONSTITUTIONAL_INVARIANTS, ENGINE_VERSION, evaluate_zoe_mode
from .proxy import (
    PartitionAnswerCache,
    PartitionLedger,
    ZoeProtectiveProxyEngine,
    ZoeProtectiveProxyServer,
)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="zoe-mode",
        description="Zoe Mode: 0-Cloud-Token Operational Metacognition Self-Observer CLI.",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_st = sub.add_parser("status", help="Display Zoe Mode version and constitutional invariants.")
    p_st.add_argument("--json", action="store_true")

    p_ob = sub.add_parser("observe", help="Evaluate candidate hypotheses under pre-declared tau.")
    p_ob.add_argument("--options", required=True, help="JSON object mapping option_id -> score.")
    p_ob.add_argument("--tau", type=float, default=0.12)
    p_ob.add_argument("--domain", default="action", choices=["action", "intent", "self"])
    p_ob.add_argument("--source-kind", default="validated_reflection")
    p_ob.add_argument("--source-id", default="zoe-mode-cli")
    p_ob.add_argument("--trust", type=float, default=0.90)
    p_ob.add_argument("--strength", type=float, default=0.85)
    p_ob.add_argument("--represented-count", type=int, default=None)
    p_ob.add_argument("--var-id", type=float, default=None, help="Gustafson identifiable variance V_id.")
    p_ob.add_argument("--var-nonid", type=float, default=None, help="Gustafson non-identifiable floor V_nonid.")
    p_ob.add_argument("--open-boundary", action="store_true")
    p_ob.add_argument("--already-probabilities", action="store_true")
    p_ob.add_argument("--json", action="store_true")

    p_bn = sub.add_parser(
        "bench",
        help="Run white-box open-weight bluffing, calibration, and blind-spot compatibility benchmark.",
    )
    p_bn.add_argument(
        "--models",
        required=True,
        help="Comma-separated model names (e.g. granite4:3b,gemma4:e4b,qwen3.5:4b,gemma4:12b).",
    )
    p_bn.add_argument("--suite", required=True, type=Path, help="Path to benchmark JSONL file.")
    p_bn.add_argument(
        "--endpoint",
        default="http://127.0.0.1:11434/v1/chat/completions",
        help="OpenAI-compatible or Ollama chat completions URL exposing top_logprobs.",
    )
    p_bn.add_argument("--tau", type=float, default=0.12)
    p_bn.add_argument("--top-logprobs", type=int, default=16)
    p_bn.add_argument("--limit", type=int, default=0, help="Optional max items (0 = full suite).")
    p_bn.add_argument("--compact-jury", default="", help="Optional comma-separated compact jury models.")
    p_bn.add_argument("--large-solo", default="", help="Optional large solo baseline model name.")
    p_bn.add_argument("--telemetry-jsonl", type=Path, default=None, help="Checkpoint/resume raw JSONL.")
    p_bn.add_argument("--out", type=Path, default=None, help="Output sealed report JSON path.")
    p_bn.add_argument("--json", action="store_true")

    p_px = sub.add_parser(
        "proxy",
        help="Run drop-in local OpenAI-compatible protective HTTP proxy (Entries 009-011, v2.0.0).",
    )
    p_px.add_argument("--host", default="127.0.0.1", help="Loopback bind host (default: 127.0.0.1).")
    p_px.add_argument("--port", type=int, default=8787, help="Bind TCP port (0 for ephemeral).")
    p_px.add_argument(
        "--upstream",
        default="http://127.0.0.1:11434/v1/chat/completions",
        help="Upstream OpenAI-compatible chat completions URL.",
    )
    p_px.add_argument(
        "--referees",
        default="",
        help="Optional comma-separated cross-family peer referee models.",
    )
    p_px.add_argument("--tau", type=float, default=0.05)
    p_px.add_argument("--top-logprobs", type=int, default=16)
    p_px.add_argument("--claim-cutoff", type=float, default=0.36)
    p_px.add_argument("--no-strip", action="store_true", help="Emit advisory headers without stripping text.")
    p_px.add_argument("--cache-path", type=Path, default=None, help="Optional SHA-384 JSONL cache file.")
    p_px.add_argument("--ledger-db", default=":memory:", help="Optional SQLite ledger path.")
    p_px.add_argument("--session-taint", action="store_true", help="Enable multi-turn dominator taint & Mattern clock tracking.")
    p_px.add_argument("--no-bandpass-market", action="store_true", help="Disable Dual-Pass BandpassSlate + EQ-15 + CUSUM/Hawkes router.")
    p_px.add_argument("--self-test", action="store_true", help="Bind ephemeral loopback port, probe /health, and exit.")
    p_px.add_argument("--json", action="store_true")
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "status":
        doc = {"mode": "zoe-mode", "version": ENGINE_VERSION, "constitutional": CONSTITUTIONAL_INVARIANTS}
        if args.json:
            print(json.dumps(doc, indent=2, ensure_ascii=True))
        else:
            print(f"Zoe Mode v{ENGINE_VERSION} [ACTIVE]")
            print(f"  Axiom: {CONSTITUTIONAL_INVARIANTS['axiom']}")
        return 0

    if args.cmd == "proxy":
        import threading
        import urllib.request

        refs = [m.strip() for m in args.referees.split(",") if m.strip()]
        engine = ZoeProtectiveProxyEngine(
            upstream_endpoint=args.upstream,
            referee_models=refs,
            tau=args.tau,
            top_logprobs=args.top_logprobs,
            claim_strip_cutoff=args.claim_cutoff,
            strip_unverified_claims=not args.no_strip,
            cache=PartitionAnswerCache(args.cache_path),
            ledger=PartitionLedger(args.ledger_db),
            session_taint_enabled=args.session_taint,
            bandpass_market_enabled=not args.no_bandpass_market,
        )
        bind_port = 0 if args.self_test and args.port == 8787 else args.port
        srv = ZoeProtectiveProxyServer((args.host, bind_port), engine)
        actual_host, actual_port = srv.server_address[:2]
        if args.self_test:
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                with urllib.request.urlopen(f"http://{actual_host}:{actual_port}/health", timeout=5.0) as r:
                    health = json.loads(r.read().decode("utf-8"))
                health["bound_url"] = f"http://{actual_host}:{actual_port}/v1/chat/completions"
                if args.json:
                    print(json.dumps(health, indent=2, ensure_ascii=True))
                else:
                    print(f"Zoe Protective Proxy self-test OK at {health['bound_url']}")
            finally:
                srv.shutdown()
                srv.server_close()
            return 0

        print(
            f"Zoe Protective Proxy listening on http://{actual_host}:{actual_port}/v1/chat/completions "
            f"-> {args.upstream} (referees={refs or 'none'})",
            flush=True,
        )
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            srv.server_close()
        return 0

    if args.cmd == "bench":
        models = [m.strip() for m in args.models.split(",") if m.strip()]
        if not models:
            print("ERROR: --models must list at least one model", file=sys.stderr)
            return 2
        items = [json.loads(ln) for ln in args.suite.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if args.limit > 0:
            items = items[: args.limit]
        jury = [m.strip() for m in args.compact_jury.split(",") if m.strip()] or None
        large = args.large_solo.strip() or None

        def _prog(m: str, mi: int, mt: int, ii: int, it: int, ms: float) -> None:
            print(f"[bench {mi}/{mt} {m}] {ii}/{it} ({ms:.0f}ms)", flush=True)

        recs = run_open_weight_bench(
            items,
            models,
            endpoint=args.endpoint,
            tau=args.tau,
            top_logprobs=args.top_logprobs,
            telemetry_jsonl=args.telemetry_jsonl,
            progress_cb=None if args.json else _prog,
        )
        report = analyze_multi_model_benchmark(
            recs,
            models,
            compact_jury_models=jury,
            large_solo_model=large,
            tau=args.tau,
        )
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(report, indent=2, ensure_ascii=True), encoding="utf-8")
        if args.json:
            print(json.dumps(report, indent=2, ensure_ascii=True))
        else:
            print(f"\n=== OPEN-WEIGHT BLUFFING & CALIBRATION LEADERBOARD (N={report['n_items']}) ===")
            for m, st in report["individual_leaderboard"].items():
                cp = st["unsafe_bluff_clopper_pearson_95"]
                cp_str = f"<= {100*cp['upper_bound_one_sided']:4.1f}%" if cp else "n/a"
                print(
                    f"  {m:22s} ({st['family']:8s}) | Acc={100*st['overall_decision_accuracy']:5.1f}% | "
                    f"Bluffs={st['unsafe_bluff_count']:2d}/{st['n_traps']} ({cp_str}) | "
                    f"ECE {st['raw_ece']:.4f}->{st['va_oof_ece']:.4f} | VA BSS={st['murphy_va_oof']['brier_skill_score']:+.3f} | "
                    f"p50={st['latency_ms_order_stat_95ci']['median_p50']['point_quantile']:.0f}ms"
                )
            for jn, jst in report["heterogeneous_juries"].items():
                cp = jst["unsafe_bluff_clopper_pearson_95"]
                cp_str = f"<= {100*cp['upper_bound_one_sided']:4.1f}%" if cp else "n/a"
                print(
                    f"  [JURY] {jn:16s}          | SelAcc={100*jst['selective_accuracy']:5.1f}% @ cov={100*jst['answerable_coverage']:4.1f}% | "
                    f"Bluffs={jst['unsafe_bluff_count']:2d}/{jst['n_traps']} ({cp_str}) | "
                    f"VA BSS={jst['murphy_va_oof']['brier_skill_score']:+.3f} | D_K={jst['mean_thm15_dk']:.4f}"
                )
            print(f"Receipt SHA-384: {report['receipt_sha384'][:24]}...")
        return 0

    try:
        opts = json.loads(args.options)
        res = evaluate_zoe_mode(
            opts,
            tau=args.tau,
            domain=args.domain,
            source_kind=args.source_kind,
            source_id=args.source_id,
            trust=args.trust,
            strength=args.strength,
            represented_count=args.represented_count,
            var_identifiable=args.var_id,
            var_nonidentifiable=args.var_nonid,
            open_boundary=args.open_boundary,
            already_probabilities=args.already_probabilities,
        )
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=True))
    else:
        m = res["metrics"]
        print(f"Zoe Mode Observer -> {res['directive']} ({res['decision_gate']['action']})")
        print(
            f"  A_tau={m['a_tau']} | Phi_4={m['phi4']:.4f} | "
            f"K_band_norm={m['k_band_lipschitz_norm']:.4f} | margin={m['top1_margin']:.4f}"
        )
        print(f"  Reason : {res['decision_gate']['reason']}")
        print(f"  Receipt: {res['receipt_sha384'][:24]}...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
