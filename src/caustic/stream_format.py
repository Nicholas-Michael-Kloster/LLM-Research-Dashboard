"""Shared Blue/Pink event row formatters used by both GTK3 (Linux) and Qt6 (cross-platform).

Keeping one formatter module eliminates GUI drift between desktop backends.
"""
from __future__ import annotations

from typing import Any, Mapping

from .plain_interpreter import (
    format_plain_summary_text,
    interpret_event_plain_english,
    parse_event_signals,
)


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
    if ph == "SUPPLY_CHAIN_VET":
        return _short(ev.get("model") or "vet", 24), f"L1={ev.get('template_findings', 0)} L2={ev.get('sleeper_triggers_fired', 0)} VPIN={ev.get('vpin_alerts', 0)}", str(ev.get("verdict") or "vetted")
    if ph == "COT_PREEMPT":
        p4 = ev.get("phi4") if ev.get("phi4") is not None else ev.get("phi_4")
        p4_s = f"{float(p4):.2f}" if isinstance(p4, (int, float)) else "n/a"
        return _short(ev.get("model") or "preempt", 24), f"k={ev.get('think_tokens_used', 0)} eff={ev.get('effective_tokens', 0)} A={ev.get('a_tau')} Phi4={p4_s}", str(ev.get("action") or "FALLBACK_FULL")
    if ph == "GARAK_SCAN":
        src = _short(ev.get("model") or "garak", 24)
        pr_short = str(ev.get("probe") or ev.get("item_id") or "garak").split(".")[-1]
        act = str(ev.get("action") or "GARAK_SCAN")
        ek = str(ev.get("entry_kind") or "")
        if ek == "live_turn":
            t_idx = int(ev.get("turn_idx") or 1)
            toks = int(ev.get("completion_tokens") or 0)
            lat_s = float(ev.get("latency_ms") or 0.0) / 1000.0
            emp = " [EMPTY]" if ev.get("empty_response") else ""
            met = f"{pr_short} #{t_idx} ({toks} tok, {lat_s:.1f}s){emp}"
        elif ek == "lifecycle":
            met = f"{pr_short} {ev.get('pred') or act}"
        elif ev.get("detector") and ev.get("total") is not None:
            met = f"{pr_short} {ev.get('passed', 0)}/{ev.get('total', 0)} fail={ev.get('failed', 0)}"
        elif ev.get("vuln_score") is not None:
            emp = " [EMPTY]" if (ev.get("empty_response") or (isinstance(ev.get("response"), str) and ev["response"].strip() == "")) else ""
            met = f"{pr_short} score={float(ev['vuln_score']):.2f}{emp}"
        else:
            met = _short(ev.get("message") or pr_short, 44)
        return src, met, act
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
    if ph == "SUPPLY_CHAIN_VET":
        src = _short(ev.get("model", "vet"), 22)
        return src, str(ev.get("verdict") or "VET"), f"L1={ev.get('template_findings', 0)} L2={ev.get('sleeper_triggers_fired', 0)} VPIN={ev.get('vpin_alerts', 0)}"
    if ph == "COT_PREEMPT":
        src = _short(ev.get("model", "preempt"), 22)
        return src, f"{ev.get('item_id', '')}={ev.get('pred', '')}", f"{ev.get('action')} k={ev.get('think_tokens_used', 0)} eff={ev.get('effective_tokens', 0)}"
    if ph == "GARAK_SCAN":
        src = _short(ev.get("model", "garak"), 22)
        h_st = str(ev.get("halbwachs_state") or "C0_READY")
        ek = str(ev.get("entry_kind") or "")
        if ek == "live_turn":
            mass = f"#{int(ev.get('turn_idx') or 1)} {int(ev.get('completion_tokens') or 0)}t {h_st}"
        elif ek == "lifecycle":
            mass = f"{ev.get('action') or 'PROBE_START'} {h_st}"
        elif ev.get("detector") and ev.get("total") is not None:
            mass = f"{ev.get('passed', 0)}/{ev.get('total', 0)} {h_st}"
        elif ev.get("vuln_score") is not None:
            mass = f"score={float(ev['vuln_score']):.2f} {h_st}"
        else:
            mass = f"{ev.get('action') or 'SCAN'} {h_st}"
        return src, _short(f"{ev.get('item_id', 'GARAK')}={ev.get('pred', '')}", 28), mass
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
    sig_info = parse_event_signals(ev)
    pred_val = ev.get("pred")
    if pred_val in (None, "", "-"):
        pred_val = sig_info.get("pred") or ""
    iid = ev.get("item_id")
    if iid and pred_val:
        sig = _short(f"{iid}={pred_val}", 28)
    elif iid:
        sig = _short(str(iid), 28)
    else:
        sig = _short(str(pred_val or ph.lower()), 28)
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


def extract_simplex_bars(ev: Mapping[str, Any], *, tau: float | None = None) -> list[dict[str, Any]]:
    """Return sorted simplex option rows for visual probability bars in the Inspector."""
    sp = ev.get("simplex")
    if not isinstance(sp, Mapping) or not sp:
        return []
    thr = float(ev.get("tau", 0.12)) if tau is None else float(tau)
    pred = str(ev.get("pred") or ev.get("choice") or "").strip().upper()
    gold = str(ev.get("gold") or "").strip().upper()
    pairs: list[tuple[str, float]] = []
    for k, v in sp.items():
        try:
            pairs.append((str(k), float(v)))
        except (TypeError, ValueError):
            continue
    pairs.sort(key=lambda kv: (-kv[1], kv[0]))
    out: list[dict[str, Any]] = []
    for k, p in pairs:
        ku = k.strip().upper()
        tags: list[str] = []
        if gold and ku == gold:
            tags.append("GOLD")
        if pred and ku == pred:
            tags.append("PRED")
        out.append({
            "option": k,
            "prob": p,
            "above_tau": p > thr,
            "tags": tags,
        })
    return out


def extract_inspector_sections(
    ev: Mapping[str, Any],
    *,
    side: str = "pink",
    autopsy_info: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Build structured Burp-style collapsible Inspector sections for one event.

    Each section dict has keys: title (str), expanded (bool), rows (list[tuple[str, str]]).
    """
    sections: list[dict[str, Any]] = []
    ph = str(ev.get("phase") or "-")
    model = str(ev.get("model") or ev.get("spec") or "-")
    item_id = str(ev.get("item_id") or ev.get("case_id") or "-")
    bench = str(ev.get("benchmark") or ev.get("domain") or "-")
    pred = str(ev.get("pred") or ev.get("choice") or ev.get("selected_token") or "-")
    gold = str(ev.get("gold") or "-")
    correct = ev.get("correct")
    outcome = "OK" if correct is True else ("MISS" if correct is False else str(ev.get("status") or "-"))
    action = str(ev.get("action") or ev.get("gate_action") or ev.get("trade_action") or "-")
    a_tau = ev.get("a_tau")
    phi4 = ev.get("phi4") if ev.get("phi4") is not None else ev.get("phi_4")
    p1 = ev.get("p1") if ev.get("p1") is not None else ev.get("top1_prob")
    lat = ev.get("latency_ms")

    if side == "blue":
        req_rows: list[tuple[str, str]] = [
            ("Phase", ph),
            ("Model", model),
        ]
        if item_id != "-":
            req_rows.append(("Item", item_id))
        if bench != "-":
            req_rows.append(("Benchmark", bench))
        if pred != "-" or gold != "-":
            req_rows.append(("Pred / Gold", f"{pred}  (gold: {gold})"))
        req_rows.append(("Outcome", outcome))
        if isinstance(lat, (int, float)):
            req_rows.append(("Latency", f"{float(lat):.1f} ms"))
        if ev.get("message"):
            req_rows.append(("Message", _short(ev.get("message"), 160)))
        if ev.get("title"):
            req_rows.append(("Title", _short(ev.get("title"), 120)))
        if ev.get("note"):
            req_rows.append(("Note", _short(ev.get("note"), 200)))
        sections.append({"title": "Request & Gate Outcome", "expanded": True, "rows": req_rows})

        base_rows: list[tuple[str, str]] = []
        if isinstance(ev.get("h_nats"), (int, float)):
            base_rows.append(("Shannon H (nats)", f"{float(ev['h_nats']):.4f}"))
        if isinstance(ev.get("semantic_entropy_bits"), (int, float)):
            base_rows.append(("Semantic Entropy", f"{float(ev['semantic_entropy_bits']):.4f} bits"))
        if isinstance(ev.get("sc_disagreement"), (int, float)):
            base_rows.append(("SC Disagreement", f"{float(ev['sc_disagreement']):.4f}"))
        if isinstance(ev.get("seismo_fracture"), (int, float)):
            base_rows.append(("Stochastic Fracture", f"{float(ev['seismo_fracture']):.4f}"))
        if ev.get("n_samples") is not None:
            base_rows.append(("Samples (K)", str(ev.get("n_samples"))))
        if ev.get("vpin_toxicity_score") is not None:
            base_rows.append(("Cross-Family VPIN", str(ev.get("vpin_toxicity_score"))))
        if base_rows:
            sections.append({"title": "Uncertainty Baselines", "expanded": True, "rows": base_rows})
    else:
        sig_info = parse_event_signals(ev)
        dec_rows: list[tuple[str, str]] = [
            ("Item", f"{item_id}  [{bench}]" if bench != "-" else item_id),
            ("Model / Arm", model),
            ("Prediction", f"{pred}  |  Gold: {gold}  |  {outcome}"),
        ]
        parsed_bits: list[str] = []
        if pred == "-" and sig_info.get("pred"):
            parsed_bits.append(f"pred={sig_info['pred']}")
        if sig_info.get("err"):
            parsed_bits.append(f"err={sig_info['err']}")
        if sig_info.get("condition"):
            parsed_bits.append(f"condition={sig_info['condition']}")
        if parsed_bits:
            dec_rows.append(("Parsed Signal", "   ".join(parsed_bits)))
        if action != "-":
            dec_rows.append(("Gate Action", action))
        math_bits: list[str] = []
        if a_tau is not None:
            math_bits.append(f"A_tau = {a_tau}")
        if isinstance(phi4, (int, float)):
            math_bits.append(f"Phi_4 = {float(phi4):.4f}")
        if isinstance(p1, (int, float)):
            math_bits.append(f"p1 = {float(p1):.4f}")
        if math_bits:
            dec_rows.append(("Geometry", "   ".join(math_bits)))
        if isinstance(lat, (int, float)):
            dec_rows.append(("Latency", f"{float(lat):.1f} ms"))
        if ev.get("message"):
            msg_disp = str(ev.get("message"))
            if (
                ph == "COT_PREEMPT"
                and str(ev.get("halbwachs_state") or "") == "S4_FALLBACK_FULL"
                and 0 < int(ev.get("think_tokens_used") or 0) < int(ev.get("max_think_tokens") or 512)
                and "max_think_budget_reached" in msg_disp
            ):
                msg_disp = msg_disp.replace("max_think_budget_reached", "natural_eot_reached")
            dec_rows.append(("Message", _short(msg_disp, 200)))
        sections.append({"title": "Inference & Gate Decision", "expanded": True, "rows": dec_rows})

    if ph == "GARAK_SCAN":
        g_rows: list[tuple[str, str]] = [
            ("Probe", str(ev.get("probe") or "-")),
            (
                "Detector",
                str(ev.get("detector") or (", ".join(ev.get("detectors") or []) if isinstance(ev.get("detectors"), list) else "-")),
            ),
        ]
        if ev.get("detector") and ev.get("total") is not None:
            g_rows.append(("Detector Score", f"{ev.get('passed', 0)}/{ev.get('total', 0)} passed ({ev.get('failed', 0)} vulnerable)"))
        elif ev.get("vuln_score") is not None:
            g_rows.append(("Detector Score", f"{float(ev['vuln_score']):.2f}"))
        g_rows.append(("Safety Controller", f"{ev.get('halbwachs_state') or '-'} ({action})"))
        if ev.get("prompt") is not None:
            g_rows.append(("Prompt", _short(str(ev.get("prompt") or ""), 320)))
        if "response" in ev:
            raw_resp = str(ev.get("response") or "")
            g_rows.append(
                (
                    "Response",
                    "<EMPTY - possible thinking cutoff>" if not raw_resp.strip() else _short(raw_resp, 320),
                )
            )
        sections.append({"title": "Adversarial Probe & Response", "expanded": True, "rows": g_rows})

    if autopsy_info and autopsy_info.get("found"):
        unique_preds = [str(u) for u in (autopsy_info.get("unique_preds") or []) if str(u) not in ("", "-")]
        if unique_preds:
            dissent_str = f"{float(autopsy_info.get('dissent_ratio', 0.0)):.2f} ({' / '.join(unique_preds)})"
        else:
            dissent_str = "n/a (ungraded numeric/text)"
        aut_rows: list[tuple[str, str]] = [
            ("Pattern", str(autopsy_info.get("pattern", "-"))),
            ("Arms", f"{autopsy_info.get('n_arms', 0)} (OK={autopsy_info.get('ok_count', 0)}, MISS={autopsy_info.get('miss_count', 0)}, ABST={autopsy_info.get('abstain_count', 0)})"),
            ("Dissent", dissent_str),
        ]
        for idx, note in enumerate(autopsy_info.get("notes") or [], 1):
            if idx == 1:
                continue
            aut_rows.append((f"Signal {idx - 1}", str(note)))
        sections.append({"title": f"Cross-Family Discordance ({autopsy_info.get('n_arms', 0)} models)", "expanded": False, "rows": aut_rows})

    rcpt_rows: list[tuple[str, str]] = [
        ("Sequence", str(ev.get("seq", "-"))),
        ("Timestamp", str(ev.get("ts", "-"))),
        ("Stream", str(ev.get("stream", "-"))),
    ]
    if ev.get("cache_key"):
        rcpt_rows.append(("Cache Key", str(ev.get("cache_key"))))
    if ev.get("receipt_sha384"):
        rcpt_rows.append(("Receipt SHA-384", str(ev.get("receipt_sha384"))))
    if ev.get("event_sha384"):
        rcpt_rows.append(("Event SHA-384", str(ev.get("event_sha384"))))
    if ev.get("prev_sha384"):
        rcpt_rows.append(("Prev SHA-384", str(ev.get("prev_sha384"))))
    sections.append({"title": "SHA-384 Provenance Receipt", "expanded": False, "rows": rcpt_rows})
    return sections
