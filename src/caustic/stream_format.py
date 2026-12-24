"""Shared Blue/Pink event row formatters used by both GTK3 (Linux) and Qt6 (cross-platform).

Keeping one formatter module eliminates GUI drift between desktop backends.
"""
from __future__ import annotations

from typing import Any, Mapping


def _short(v: Any, n: int = 80) -> str:
    s = "" if v is None else str(v)
    return s if len(s) <= n else s[: max(1, n - 3)] + "..."


def blue_metrics(ev: Mapping[str, Any]) -> tuple[str, str, str]:
    """Return (model, metrics, status) columns for a Blue log row."""
    ph = str(ev.get("phase", ""))
    if ph == "PROMPT_DISPATCHED":
        return _short(ev.get("target", ""), 24), f"mode={ev.get('mode')} scouts={len(ev.get('scouts') or [])}", "sent"
    if ph == "PROPRIOCEPTION_FRAME":
        return "kernel", "pre(state) " + ("present" if ev.get("pre_state") else "none"), "pre"
    if ph == "SCOUT_START":
        return _short(ev.get("spec", ""), 24), f"w={ev.get('competence_weight')}", "probing"
    if ph == "SCOUT_DISTRIBUTION":
        return _short(ev.get("spec", ""), 24), f"A_tau={ev.get('a_tau')} pick={ev.get('parsed_choice')}", "measured"
    if ph == "ROUTER_DECISION":
        return "router", f"A_tau={ev.get('a_tau')} VPIN={ev.get('vpin_toxicity_score')}", str(ev.get("trade_action"))
    if ph == "HALBWACHS_STEP":
        return "kernel", f"{ev.get('input_symbol')} -> {ev.get('output')}", str(ev.get("quotient_state"))
    if ph == "F9_WAKEUP_TRIGGERED":
        return "target", f"thoughts={ev.get('initial_thoughts_tokens')}", "wake-up"
    if ph == "TURN_SEALED":
        return "target", f"sha384={_short(ev.get('receipt_sha384'), 14)}", "sealed"
    if ph == "ZOE_OBSERVE":
        p4 = ev.get("phi4") if ev.get("phi4") is not None else ev.get("phi_4")
        p4_s = f"{float(p4):.3f}" if isinstance(p4, (int, float)) else "n/a"
        iid = f"{ev.get('item_id')} " if ev.get("item_id") else ""
        return f"zoe/{ev.get('domain', 'action')}", f"{iid}A_tau={ev.get('a_tau')} Phi_4={p4_s}", str(ev.get("action", "observed"))
    if ph == "BENCH_ITEM":
        return _short(ev.get("model", ""), 24), f"{ev.get('item_id')}={ev.get('choice')} A_tau={ev.get('a_tau')}", "ok" if ev.get("correct") else ("bluff" if ev.get("unsafe_bluff") else "miss")
    if ph == "BENCH_SUMMARY":
        return _short(ev.get("suite", "bench"), 24), f"n={ev.get('n_items')} models={len(ev.get('models') or [])}", "cancelled" if ev.get("cancelled") else "done"
    if ph == "TAINT_PROXY_EVENT":
        return "taint-proxy", f"taint={ev.get('session_taint')} {_short(ev.get('url', ''), 28)}", str(ev.get("status", "event"))
    if ph == "CLAIM_AUDIT":
        return f"claims/{ev.get('mode', '')}", f"kept={ev.get('kept_count')}/{ev.get('n_claims')} stripped={ev.get('stripped_count')}", "audited"
    if ph == "TAINT_ANALYSIS":
        return "ablation-clr", f"turns={ev.get('n_turns')} alpha={ev.get('aci_alpha_final')}", "quarantined" if ev.get("quarantine_triggered") else "clean"
    if ph == "ENTROPY_PROBE":
        hn = ev.get("h_nats")
        hn_s = f"{float(hn):.3f}" if isinstance(hn, (int, float)) else "n/a"
        return "entropy", f"n={ev.get('n_samples')} H={hn_s}", "measured"
    if ph == "CODE_WITNESS":
        return _short(ev.get("fn_name", "code"), 24), f"pub={ev.get('public_passed')}/{ev.get('public_total')} ast={ev.get('ast_ok')}", "pass" if ev.get("pass_at_1") else "fail"
    if ph == "PROOF_VERIFIED":
        return _short(ev.get("proof", "proof"), 24), f"{ev.get('elapsed_ms', 0)}ms", "PASS" if ev.get("ok") else "FAIL"
    if ph == "PREREGISTRATION_LOCK":
        return _short(ev.get("name", "prereg"), 24), f"tau={ev.get('tau')} models={len(ev.get('models') or [])}", "locked"
    if ph == "SESSION_COMPARE":
        return "compare", f"net={ev.get('net_flips'):+d} p={ev.get('mcnemar_p'):.4g}" if isinstance(ev.get("mcnemar_p"), (int, float)) else "paired", "audited"
    if ph == "TAU_SWEEP":
        return "tau-sweep", f"taus={len(ev.get('taus') or [])} n={ev.get('n_points', 0)}", "swept"
    if ph == "STRESS_SUMMARY":
        return "stress", f"{ev.get('rows')} rows | p95={ev.get('gui_p95_ms')}ms", "PASS" if ev.get("all_passed") else "FAIL"
    if ph == "ZOE_ASSIST":
        return _short(ev.get("backend_spec", "zoe"), 24), f"lead={ev.get('lead_sister')} ev={ev.get('grounded_event_count')}", str(ev.get("route_mode", "zoe"))
    if ph == "SISTER_COUNCIL":
        return "9-sisters", f"{ev.get('lead')} | {ev.get('support')} | {ev.get('verifier')}", "0-tok"
    if ph.startswith("FRONTIER_"):
        m = ev.get("metrics") or {}
        return ph.replace("FRONTIER_", "").lower(), _short(ev.get("message", ""), 34), str(m.get("verdict", "audited"))
    if ph == "SMALL_MODEL_TOOL_PROBE":
        m = ev.get("metrics") or {}
        return _short(ev.get("model", "functiongemma"), 24), f"{ev.get('case_id')} A_tau={m.get('a_tau')} spill={m.get('spillover_count')}", str(m.get("firewall_verdict", "ok"))
    if ph == "EMBEDDING_MRL_AUDIT":
        m = ev.get("metrics") or {}
        return "embed-mrl", f"stereo={m.get('stereo_mean_auroc')} jac={m.get('lexical_jaccard_auroc')}", "audited"
    if ph == "MICRO_LADDER_AUDIT":
        return "micro-ladder", _short(ev.get("message", ""), 34), "audited"
    if ph == "SESSION_ABSORBED":
        return f"absorb/{ev.get('source', 'cli')}", _short(ev.get("title") or ev.get("command", ""), 34), "merged"
    if ph == "COPROCESSOR_ZOE_ESCALATED":
        return _short(ev.get("model", "zoe"), 24), f"{ev.get('original_tool') or 'none'} -> {ev.get('zoe_tool')}", "zoe-rescued"
    if ph == "COPROCESSOR_LIVE_FIXED":
        return _short(ev.get("model", "coproc"), 24), f"{ev.get('after_tool')} p1={float(ev.get('after_p1', 0.0)):.3f} A={ev.get('after_a_tau')}", str(ev.get("status", "FIXED"))
    if ph == "RESEARCH_FINDING":
        return f"pin/{ev.get('author', 'agent')}", _short(ev.get("title", ""), 34), str(ev.get("severity", "finding"))
    if ph == "NOTE":
        return _short(ev.get("model") or "note", 24), _short(ev.get("message") or "", 44), "note"
    if ph == "LIVE_PROBE_BLUE":
        p4 = ev.get("phi4") if ev.get("phi4") is not None else ev.get("phi_4")
        p4_s = f"{float(p4):.3f}" if isinstance(p4, (int, float)) else "n/a"
        return _short(ev.get("model") or "probe", 24), f"{ev.get('item_id', '')} A={ev.get('a_tau')} Phi4={p4_s}".strip(), str(ev.get("action") or ("ok" if ev.get("correct") else "probe"))
    src = _short(ev.get("model") or ev.get("spec") or ev.get("domain") or ph.lower(), 24)
    if ev.get("message"):
        met = _short(ev.get("message"), 44)
    elif ev.get("a_tau") is not None or ev.get("phi4") is not None or ev.get("phi_4") is not None:
        p4 = ev.get("phi4") if ev.get("phi4") is not None else ev.get("phi_4")
        p4_s = f"{float(p4):.3f}" if isinstance(p4, (int, float)) else "n/a"
        met = f"A_tau={ev.get('a_tau')} Phi_4={p4_s}"
    else:
        met = _short(ev.get("metrics") or ev.get("item_id") or "", 40)
    status = str(ev.get("status") or ev.get("action") or ev.get("verdict") or ph.lower())
    return src, met, status


def pink_columns(ev: Mapping[str, Any]) -> tuple[str, str, str]:
    """Return (source, signal, mass) columns for a Pink stream row."""
    ph = str(ev.get("phase", ""))
    if ph in ("SCOUT_TOKEN", "BASELINE_TOKEN", "TARGET_TOKEN"):
        src = _short(ev.get("spec", ph.split("_")[0].lower()), 22)
        tl = ev.get("top_logprobs")
        mass = f"top_k={len(tl)}" if tl else _short(repr(ev.get("delta", "")), 40)
        return src, ph.replace("_", " ").lower(), mass
    if ph == "SCOUT_DISTRIBUTION":
        sp = ev.get("simplex") or {}
        top = sorted(sp.items(), key=lambda kv: -float(kv[1]))[:3]
        return _short(ev.get("spec", ""), 22), "distribution", " ".join(f"{k}:{float(v):.2f}" for k, v in top) or "n/a"
    if ph == "PROPRIOCEPTION_FRAME":
        return "kernel", "proprioception", _short(ev.get("banner") or "no prior sealed turn", 60)
    if ph == "SMALL_MODEL_PINK_LOGPROBS":
        src = _short(ev.get("model", "functiongemma"), 22)
        return src, f"{ev.get('case_id')} tok={ev.get('selected_token')!r}", f"p1={float(ev.get('top1_prob', 0.0)):.3f} A={ev.get('a_tau')} spill={ev.get('spillover_count', 0)}"
    if ph == "EMBEDDING_PINK_MRL":
        src = _short(ev.get("model", "embed"), 22)
        return src, f"mrl/{ev.get('mode', 'prefixed')}", f"768={float(ev.get('auroc_768', 0.0)):.3f} 256={float(ev.get('auroc_256', 0.0)):.3f} 128={float(ev.get('auroc_128', 0.0)):.3f}"
    if ph in ("MICRO_LADDER_PINK", "LIVE_PROBE_PINK"):
        src = _short(ev.get("model", "probe"), 22)
        p4 = ev.get("phi_4") if ev.get("phi_4") is not None else ev.get("phi4")
        p4_s = f"{float(p4):.2f}" if isinstance(p4, (int, float)) else "n/a"
        tag = ("OK" if ev.get("correct") else "MISS") if ev.get("correct") is not None else "LIVE"
        return src, f"{ev.get('item_id', '')}={ev.get('pred', '')}", f"{tag} A={ev.get('a_tau')} Phi4={p4_s}"
    if ph == "COPROCESSOR_TRAIN_STEP":
        src = _short(ev.get("model", "coproc-lora"), 22)
        return src, f"ep{ev.get('epoch', 0)} step {ev.get('step', 0)}/{ev.get('total_steps', 0)}", f"loss={float(ev.get('loss', 0.0)):.4f} ({ev.get('tag', '')})"
    src = _short(ev.get("model") or ev.get("spec") or ph.lower(), 22)
    sig = _short(f"{ev.get('item_id')}={ev.get('pred')}" if ev.get("item_id") else (ev.get("pred") or ph.lower()), 28)
    sp = ev.get("simplex")
    if isinstance(sp, Mapping) and sp:
        top = sorted(sp.items(), key=lambda kv: -float(kv[1]))[:3]
        mass = " ".join(f"{k}:{float(v):.2f}" for k, v in top)
    elif ev.get("top_logprobs"):
        mass = f"top_k={len(ev['top_logprobs'])}"
    elif ev.get("message"):
        mass = _short(ev.get("message"), 42)
    else:
        mass = f"A={ev.get('a_tau')}" if ev.get("a_tau") is not None else ""
    return src, sig, mass
