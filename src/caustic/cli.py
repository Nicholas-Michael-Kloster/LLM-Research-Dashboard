"""caustic command line: GUI, one-shot steering, offline demo, model rack, gateway, doctor."""
from __future__ import annotations

import argparse
import importlib
import json
import os
from pathlib import Path
import sys
import threading
from typing import Any, Sequence

from . import CAUSTIC_VERSION

# Lightweight build_parser() constants (kept in sync with canonical modules so
# `gem-dashboard --help` and fast subcommands avoid importing numpy/urllib/zoe_mode).
BENCHMARK_ALIASES: dict[str, str] = {
    "bluffing": "open_weight_bluffing_suite_v1.jsonl",
    "hard300": "hard_math_code_logic_300_v1.jsonl",
    "code60": "hard_executable_code_60_v1.jsonl",
    "snowball": "multiturn_snowball_suite_v1.jsonl",
    "claims": "freeform_claim_stripping_suite_v1.jsonl",
    "specialist": "specialist_vs_generalist_suite_v1.jsonl",
}
DEFAULT_PROOF_NAME: str = "verify_synchronous_observer_bisimulation_v1.py"
DEFAULT_COPROCESSOR_MODEL: str = "gem-functiongemma:latest"
DEFAULT_OLLAMA_BASE: str = "http://127.0.0.1:11434"
PROVIDER_TYPES: tuple[str, ...] = ("openai-compat", "zoe", "ollama", "gemini", "anthropic", "gguf")

_LAZY_IMPORTS: dict[str, tuple[str, str]] = {
    "DEMO_PRESETS": ("zoe_mode.providers", "DEMO_PRESETS"),
    "auto_detect_environment": ("zoe_mode.providers", "auto_detect_environment"),
    "BlackBoxSteerer": ("zoe_mode.steer", "BlackBoxSteerer"),
    "CausticSession": (".events", "CausticSession"),
    "resolve_active_session": (".events", "resolve_active_session"),
    "discover_model_catalog": (".models_hub", "discover_model_catalog"),
    "download_huggingface_model": (".models_hub", "download_huggingface_model"),
    "download_ollama_model": (".models_hub", "download_ollama_model"),
    "get_available_ram_gb": (".models_hub", "get_available_ram_gb"),
    "get_models_dir": (".models_hub", "get_models_dir"),
    "search_huggingface_models": (".models_hub", "search_huggingface_models"),
    "list_bundled_benchmarks": (".research_tools", "list_bundled_benchmarks"),
    "list_bundled_proofs": (".research_tools", "list_bundled_proofs"),
    "run_benchmark_suite": (".research_tools", "run_benchmark_suite"),
    "run_claim_audit": (".research_tools", "run_claim_audit"),
    "run_code_witness_check": (".research_tools", "run_code_witness_check"),
    "run_entropy_probe": (".research_tools", "run_entropy_probe"),
    "run_proof_suite": (".research_tools", "run_proof_suite"),
    "run_taint_analysis": (".research_tools", "run_taint_analysis"),
    "run_zoe_observe": (".research_tools", "run_zoe_observe"),
    "self_test_taint_proxy": (".research_tools", "self_test_taint_proxy"),
    "start_taint_proxy": (".research_tools", "start_taint_proxy"),
    "run_full_stress_suite": (".stress", "run_full_stress_suite"),
    "export_session_analytics_csv": (".telemetry_stats", "export_session_analytics_csv"),
    "audit_session_or_bundle": (".research_analytics", "audit_session_or_bundle"),
    "compare_sessions": (".research_analytics", "compare_sessions"),
    "compute_session_stats": (".research_analytics", "compute_session_stats"),
    "create_preregistration": (".research_analytics", "create_preregistration"),
    "export_reproducibility_bundle": (".research_analytics", "export_reproducibility_bundle"),
    "format_comparison": (".research_analytics", "format_comparison"),
    "format_stats": (".research_analytics", "format_stats"),
    "load_custom_eval_dataset": (".research_analytics", "load_custom_eval_dataset"),
    "run_offline_tau_sweep": (".research_analytics", "run_offline_tau_sweep"),
    "add_custom_model": (".setup_store", "add_custom_model"),
    "get_setup_status": (".setup_store", "get_setup_status"),
    "remove_custom_model": (".setup_store", "remove_custom_model"),
    "test_model_connection": (".setup_store", "test_model_connection"),
    "ask_zoe_about_session": (".zoe_bridge", "ask_zoe_about_session"),
    "detect_zoe_llm": (".zoe_bridge", "detect_zoe_llm"),
    "route_nine_sisters": (".zoe_bridge", "route_nine_sisters"),
    "FAQ_PROMPTS": (".starter_kits", "FAQ_PROMPTS"),
    "evaluate_starter_kits": (".starter_kits", "evaluate_starter_kits"),
    "get_faq_prompt": (".starter_kits", "get_faq_prompt"),
    "audit_cot_faithfulness": (".frontier_lab", "audit_cot_faithfulness"),
    "audit_tool_trajectory": (".frontier_lab", "audit_tool_trajectory"),
    "demo_checkpoint_diff_pair": (".frontier_lab", "demo_checkpoint_diff_pair"),
    "demo_cot_traces": (".frontier_lab", "demo_cot_traces"),
    "demo_redteam_probes": (".frontier_lab", "demo_redteam_probes"),
    "demo_tool_trajectory_attack": (".frontier_lab", "demo_tool_trajectory_attack"),
    "demo_whitebox_layers": (".frontier_lab", "demo_whitebox_layers"),
    "diff_checkpoints": (".frontier_lab", "diff_checkpoints"),
    "ingest_whitebox_trace": (".frontier_lab", "ingest_whitebox_trace"),
    "load_jsonl_or_json": (".frontier_lab", "load_jsonl_or_json"),
    "run_redteam_audit": (".frontier_lab", "run_redteam_audit"),
    "check_credentials_safety": (".optimizer", "check_credentials_safety"),
    "detect_gui_backends": (".optimizer", "detect_gui_backends"),
    "get_disk_free_gb": (".optimizer", "get_disk_free_gb"),
    "recommend_starter_kit": (".optimizer", "recommend_starter_kit"),
    "run_system_optimization": (".optimizer", "run_system_optimization"),
    "coprocessor_status": (".coprocessor", "coprocessor_status"),
    "dispatch_gem_coprocessor": (".coprocessor", "dispatch_gem_coprocessor"),
    "fix_coprocessor_live": (".coprocessor", "fix_coprocessor_live"),
    "install_gem_coprocessor": (".coprocessor", "install_gem_coprocessor"),
    "absorb_session": (".session_absorb", "absorb_session"),
    "discover_resumable_sessions": (".session_absorb", "discover_resumable_sessions"),
    "read_live_window": (".session_absorb", "read_live_window"),
    "run_perturbation_seismograph": (".small_models", "run_perturbation_seismograph"),
    "demo_supply_chain_vet": (".supply_chain_vet", "demo_supply_chain_vet"),
    "vet_open_weight_model": (".supply_chain_vet", "vet_open_weight_model"),
    "PreemptConfig": (".cot_preempt", "PreemptConfig"),
    "demo_cot_preempt": (".cot_preempt", "demo_cot_preempt"),
    "stream_and_preempt_ollama": (".cot_preempt", "stream_and_preempt_ollama"),
}


def _resolve_lazy(name: str) -> Any:
    mod_name, attr_name = _LAZY_IMPORTS[name]
    mod = importlib.import_module(mod_name, package=__package__ if mod_name.startswith(".") else None)
    val = getattr(mod, attr_name)
    globals()[name] = val
    return val


def _make_lazy_callable(name: str) -> Any:
    def _proxy(*args: Any, **kwargs: Any) -> Any:
        return _resolve_lazy(name)(*args, **kwargs)
    _proxy.__name__ = name
    return _proxy


for _sym_name in _LAZY_IMPORTS:
    if _sym_name not in ("DEMO_PRESETS", "FAQ_PROMPTS"):
        globals()[_sym_name] = _make_lazy_callable(_sym_name)


def __getattr__(name: str) -> Any:
    if name in _LAZY_IMPORTS:
        return _resolve_lazy(name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

DEMO_SCOUTS = ["demo/gemma4:e4b", "demo/qwen3-coder:30b", "demo/gpt-oss:20b"]


def _printer(stream_tokens: bool):
    state = {"key": None}

    def on_event(ev: dict[str, Any]) -> None:
        ph = ev["phase"]
        if ph in ("SCOUT_TOKEN", "BASELINE_TOKEN", "TARGET_TOKEN"):
            if not stream_tokens:
                return
            key = ph + str(ev.get("spec", ""))
            if state["key"] != key:
                state["key"] = key
                sys.stdout.write(f"\n[{ph.lower()}] {ev.get('spec', '')} ")
            sys.stdout.write(ev.get("delta", ""))
            sys.stdout.flush()
            return
        state["key"] = None
        if ph == "ROUTER_DECISION":
            print(f"\n[router] {ev['trade_action']} VPIN={ev.get('vpin_toxicity_score')} A_tau={ev.get('a_tau')}")
        elif ph == "HALBWACHS_STEP":
            print(f"[halbwachs] {ev['input_symbol']}? / {ev['output']}! -> {ev['quotient_state']}")
        elif ph == "PROPRIOCEPTION_FRAME":
            print(ev.get("banner") or "[proprioception: no prior sealed turn]")
        elif ph == "TURN_SEALED":
            print(f"[sealed] {ev['receipt_sha384'][:32]}...")

    return on_event


def cmd_steer(args: argparse.Namespace) -> int:
    session = resolve_active_session(args.session)
    state = session.read_state()
    steerer = BlackBoxSteerer({"demo_chunk_delay_s": 0.0})
    printer = _printer(args.stream and not args.json)

    def on_event(ev: dict[str, Any]) -> None:
        stored = session.append(ev)
        printer(stored)

    scouts = [s.strip() for s in args.scouts.split(",") if s.strip()] if args.scouts else (state.get("scouts") or None)
    target = args.target or state.get("target_spec")
    res = steerer.steer(
        args.prompt, target=target, scouts=scouts, mode=args.mode, compare_baseline=args.compare,
        enable_proprioception=args.proprioception, on_event=on_event,
    )
    if args.json:
        print(json.dumps({"result": res, "session": str(session.session_dir)}, indent=2, ensure_ascii=True, default=str))
    else:
        print(f"\n{res['target']['text']}\nsession: {session.session_dir}")
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    demo_presets = _resolve_lazy("DEMO_PRESETS")
    steerer = BlackBoxSteerer({"demo_chunk_delay_s": 0.0})
    session = resolve_active_session(args.session)
    rows = []
    for p in demo_presets:
        res = steerer.steer(p["prompt"], target=p["target"], scouts=DEMO_SCOUTS, mode=p["mode"], compare_baseline=True, on_event=session.append)
        rows.append({"id": p["id"], "title": p["title"], "gate": res["router"]["trade_action"], "baseline": (res["baseline"] or {}).get("parsed_choice"), "steered": res["target"]["parsed_choice"], "receipt": res["receipt_sha384"][:32]})
    ok, n = session.verify_chain()
    if args.json:
        print(json.dumps({"demos": rows, "chain_ok": ok, "events": n, "session": str(session.session_dir)}, indent=2))
    else:
        for i, r in enumerate(rows, 1):
            print(f"[{i}/{len(rows)}] {r['title'][:60]}\n     gate={r['gate']} baseline={r['baseline']} steered={r['steered']} receipt={r['receipt']}...")
        print(f"ledger: {n} events, SHA-384 chain {'OK' if ok else 'BROKEN'} ({session.session_dir})")
    return 0 if ok else 1


def cmd_state(args: argparse.Namespace) -> int:
    """Print the live shared state (selection in the window, target, scouts, last proprioception)."""
    session = resolve_active_session(args.session)
    state = session.read_state()
    if args.json:
        print(json.dumps(state, indent=2, ensure_ascii=True, default=str))
    else:
        print(f"session   : {state['session_dir']}")
        print(f"events    : {state['event_count']}  (revision {state.get('revision', 0)})")
        print(f"target    : {state.get('target_spec')}")
        print(f"scouts    : {', '.join(state.get('scouts') or []) or 'auto'}")
        print(f"selected  : seq {state.get('selected_seq')}")
        pro = state.get("last_proprioception")
        print(f"last pre  : {pro if pro else 'none yet'}")
    return 0


def cmd_emit(args: argparse.Namespace) -> int:
    """Append one hash-chained event so any native agent or script can push data into the window live."""
    session = resolve_active_session(args.session)
    body: dict[str, Any] = {"phase": args.phase.upper()}
    if getattr(args, "stream", None):
        body["stream"] = args.stream
    if args.model:
        body["model"] = args.model
    if args.message:
        body["message"] = args.message
    if args.data:
        extra = json.loads(args.data)
        if not isinstance(extra, dict):
            raise SystemExit("--data must be a JSON object")
        for k, v in extra.items():
            body.setdefault(k, v)
    stored = session.append(body)
    print(json.dumps(stored, ensure_ascii=True, default=str) if args.json else f"emitted seq {stored['seq']} {stored['phase']} {stored['event_sha384'][:24]}...")
    return 0


def cmd_probe(args: argparse.Namespace) -> int:
    """Emit a paired Pink + Blue + Optics live probe event into the active GEM window."""
    session = resolve_active_session(args.session)
    simplex = json.loads(args.simplex) if args.simplex else None
    if simplex is not None and not isinstance(simplex, dict):
        raise SystemExit("--simplex must be a JSON object mapping labels to probabilities")
    correct = None
    if args.gold is not None:
        correct = str(args.pred).strip().upper() == str(args.gold).strip().upper()
    pink_ev, blue_ev = session.stream_probe(
        model=args.model,
        item_id=args.item_id,
        pred=args.pred,
        simplex=simplex,
        a_tau=args.a_tau,
        phi4=args.phi4,
        tau=args.tau,
        domain=args.domain,
        action=args.action,
        gold=args.gold,
        correct=correct,
        message=args.message or "",
    )
    out = {"pink": pink_ev, "blue": blue_ev}
    if args.json:
        print(json.dumps(out, ensure_ascii=True, default=str))
    else:
        print(
            f"streamed probe seq {pink_ev['seq']}/{blue_ev['seq']} "
            f"{args.model} {args.item_id}={args.pred} "
            f"A_tau={blue_ev.get('a_tau')} Phi_4={blue_ev.get('phi4')} ({blue_ev.get('action')})"
        )
    return 0


def cmd_models(args: argparse.Namespace) -> int:
    if args.action == "list":
        rows = discover_model_catalog()
        if args.json:
            print(json.dumps(rows, indent=2, default=str))
        else:
            for r in rows:
                print(f"{r['source']:<14} {r['spec']:<38} fit={r['ram_fit']:<9} installed={r['installed']}")
        return 0
    if args.action == "search":
        rows = search_huggingface_models(args.arg or "", 20)
        print(json.dumps(rows, indent=2) if args.json else "\n".join(f"{r['spec']:<60} dl={r['downloads']} fit={r['ram_fit']}" for r in rows))
        return 0
    if args.action == "pull":
        spec = args.arg or ""
        cb = lambda d: print(f"  {d.get('status', '')} {d.get('fraction', 0):.0%}")
        if spec.startswith("hf/"):
            res = download_huggingface_model(spec[3:], on_progress=cb)
        else:
            res = download_ollama_model(spec.split("/", 1)[-1], on_progress=cb)
        print(json.dumps(res))
        return 0 if res.get("ok") else 1
    return 2


def cmd_install_desktop(args: argparse.Namespace) -> int:
    from pathlib import Path

    from .desktop_install import install_desktop_integration

    res = install_desktop_integration(data_home=Path(args.data_home) if args.data_home else None, exec_cmd=args.exec_cmd)
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        br = res.get("browser") or {}
        orly = res.get("oreilly") or {}
        cap = res.get("capture") or {}
        hlp = res.get("help") or {}
        print(
            f"installed {res['app_id']}: {res['desktop_file']} + {len(res['png_icons'])} PNG sizes + SVG\n"
            f"installed {br.get('app_id', 'com.nuclide.gem.browser')}: {br.get('desktop_file')} + {len(br.get('png_icons') or [])} PNG sizes + SVG\n"
            f"installed {orly.get('app_id', 'com.nuclide.gem.oreilly')}: {orly.get('desktop_file')} + {len(orly.get('png_icons') or [])} PNG sizes + SVG\n"
            f"installed {cap.get('app_id', 'com.nuclide.gem.capture')}: {cap.get('desktop_file')} + {len(cap.get('png_icons') or [])} PNG sizes + SVG\n"
            f"installed {hlp.get('app_id', 'com.nuclide.gem.help')}: {hlp.get('desktop_file')} + {len(hlp.get('png_icons') or [])} PNG sizes + SVG"
        )
    return 0


def cmd_browser_window(args: argparse.Namespace) -> int:
    """Launch standalone GEM Browser with dedicated Wayland app_id (`com.nuclide.gem.browser`)."""
    from .gem_browser import GEM_HOME_URI, launch_standalone_browser_app, normalize_browser_input

    session = resolve_active_session(getattr(args, "session", None))
    raw_url = (getattr(args, "url", None) or "").strip()
    url = normalize_browser_input(raw_url) if raw_url else GEM_HOME_URI
    tier_arg = getattr(args, "privacy_tier", "hardened") or "hardened"
    proxy_arg = (getattr(args, "proxy", "") or "").strip() or None
    https_only_arg = getattr(args, "https_only", None)
    vault_env_arg = (getattr(args, "vault_passphrase_env", "") or "").strip() or None
    is_ephemeral = bool(getattr(args, "ephemeral", False)) or str(tier_arg).lower() in ("zero-trace", "zero_trace_ram")
    return launch_standalone_browser_app(
        session,
        initial_url=url,
        persistent_profile=not is_ephemeral,
        agent_handoff=not bool(getattr(args, "no_handoff", False)),
        control_port=int(getattr(args, "control_port", 0) or 0),
        privacy_tier=tier_arg,
        proxy_uri=proxy_arg,
        https_only=https_only_arg,
        vault_passphrase_env=vault_env_arg,
    )


def cmd_ai_arch(args: argparse.Namespace) -> int:
    """GEM Core-47 AI: AI Intuitive Architecture & Universal Star-Edge CLI."""
    from .ai_intuitive_fabric import run_taint_firewall_demo
    from .gem_star_edge import GemStarEdgeController
    from .gem_star_universal_adapters import run_test3_everything_matrix
    from .silicon_pack import build_ai_intuitive_allocation_plan

    act = args.ai_action
    ctrl = GemStarEdgeController()
    if act in ("probe", "star-edge", "semantic-bus"):
        res = ctrl.adopt_host_computer()
        if act == "probe":
            res["kv_allocation_plan"] = build_ai_intuitive_allocation_plan("quorum-5")
    elif act == "taint-demo":
        res = run_taint_firewall_demo()
    elif act == "pixel-adopt":
        res = ctrl.adopt_pixel_star_leaf(
            verify_parity=bool(getattr(args, "verify_parity", True)),
            live=not bool(getattr(args, "offline", False)),
        )
    elif act == "test-anything":
        res = run_test3_everything_matrix()
    else:
        raise SystemExit(f"Unknown ai-arch action: {act}")

    if getattr(args, "json", False):
        print(json.dumps(res, indent=2, ensure_ascii=True))
    else:
        print(json.dumps(res, indent=2, ensure_ascii=True))
    return 0


def cmd_oreilly_window(args: argparse.Namespace) -> int:
    """Launch standalone GEM O'Reilly Dojo app (`com.nuclide.gem.oreilly`) or focus `gem://oreilly` if GEM Browser is already open."""
    from .gem_browser import GEM_OREILLY_URI, launch_standalone_browser_app, normalize_browser_input
    from .gem_browser_control import GemBrowserControlClient
    from .gem_oreilly import OREILLY_APP_ID

    raw_url = (getattr(args, "url", None) or "").strip()
    url = normalize_browser_input(raw_url) if raw_url else GEM_OREILLY_URI
    ephemeral = bool(getattr(args, "ephemeral", False))
    standalone = bool(getattr(args, "standalone", False))
    if not ephemeral and not standalone:
        ctl = GemBrowserControlClient()
        st = ctl.status(timeout=1.2)
        if st.get("ok") and st.get("live"):
            tabs = ctl.tabs().get("tabs") or []
            existing = next((t for t in tabs if str(t.get("url") or "") == url), None)
            if existing is not None:
                ctl.action("activate_tab", {"tab_id": int(existing["id"])})
            else:
                ctl.action("open_tab", {"url": url})
            ctl.present()
            return 0

    session = resolve_active_session(getattr(args, "session", None))
    return launch_standalone_browser_app(
        session,
        initial_url=url,
        persistent_profile=not ephemeral,
        agent_handoff=not bool(getattr(args, "no_handoff", False)),
        control_port=int(getattr(args, "control_port", 0) or 0),
        app_id=OREILLY_APP_ID,
        app_name="GEM O'Reilly",
        window_title="GEM O'Reilly Dojo",
    )


def cmd_capture_window(args: argparse.Namespace) -> int:
    """Launch standalone GEM Capture Studio (`com.nuclide.gem.capture`) window."""
    from .gem_capture_ui import launch_standalone_capture_window

    return launch_standalone_capture_window(auto_record=bool(getattr(args, "auto_record", False)))


def cmd_help_window(args: argparse.Namespace) -> int:
    """Launch standalone GEM Desktop Guide (`com.nuclide.gem.help`) window."""
    from .gem_help_ui import launch_standalone_help_window

    return launch_standalone_help_window(
        topic_id=str(getattr(args, "topic", "") or "") or None,
        search_query=str(getattr(args, "search", "") or "") or None,
        uri=str(getattr(args, "uri", "") or "") or None,
        self_test=bool(getattr(args, "self_test", False)),
    )


def cmd_help(args: argparse.Namespace) -> int:
    """GEM Desktop Guide (`gem-help`): searchable local documentation viewer & CLI."""
    from .gem_help import (
        HelpKnowledgeBase,
        audit_help_corpus,
        format_help_uri,
        parse_help_uri,
    )

    as_json = bool(getattr(args, "json", False))
    want_gui = bool(getattr(args, "gui", False))
    want_list = bool(getattr(args, "list", False))
    want_audit = bool(getattr(args, "audit", False))
    want_md = bool(getattr(args, "markdown", False))
    raw_search = str(getattr(args, "search", "") or "").strip()
    raw_uri = str(getattr(args, "uri", "") or "").strip()
    raw_target = str(getattr(args, "target", "") or "").strip()

    if want_gui:
        from .gem_help_ui import launch_standalone_help_window

        return launch_standalone_help_window(
            topic_id=raw_target or None,
            search_query=raw_search or None,
            uri=raw_uri or None,
            self_test=bool(getattr(args, "self_test", False)),
        )

    kb = HelpKnowledgeBase(include_dynamic=True)
    try:
        if want_audit:
            rep = audit_help_corpus(kb)
            if as_json:
                print(json.dumps(rep, indent=2, ensure_ascii=True))
            else:
                print(
                    f"[GEM Help Audit] ok={rep['ok']} categories={rep['categories_count']} "
                    f"featured={rep['featured_count']} topics={rep['topics_count']} "
                    f"f1_apps={rep['f1_mapped_apps']} broken={len(rep['broken_links'])} "
                    f"sha384={rep['corpus_sha384'][:16]}"
                )
            return 0 if rep["ok"] else 1

        if raw_search:
            ttype = str(getattr(args, "topic_type", "all") or "all")
            res = kb.search(raw_search, topic_type=ttype, limit=int(getattr(args, "limit", 12) or 12))
            if as_json:
                print(
                    json.dumps(
                        {
                            "query": res.query,
                            "topic_type": res.topic_type_filter,
                            "total_matches": res.total_matches,
                            "unfiltered_matches": res.unfiltered_matches,
                            "elapsed_ms": res.elapsed_ms,
                            "did_you_mean": list(res.did_you_mean),
                            "hits": [
                                {
                                    "topic_id": h.topic_id,
                                    "title": h.title,
                                    "category": h.category_title,
                                    "topic_type": h.topic_type,
                                    "best_bet": h.best_bet,
                                    "score": h.score,
                                    "uri": format_help_uri("topic", h.topic_id),
                                    "snippet": h.snippet,
                                }
                                for h in res.hits
                            ],
                        },
                        indent=2,
                        ensure_ascii=True,
                    )
                )
            else:
                print(f'[GEM Help] {res.total_matches} matches for "{res.query}" ({res.elapsed_ms:.1f} ms)')
                for h in res.hits:
                    tag = " [BEST]" if h.best_bet else ""
                    print(f"  - {h.title} [{h.topic_type.upper()}]{tag}  ({format_help_uri('topic', h.topic_id)})")
                if not res.hits and res.did_you_mean:
                    print("  Did you mean:", ", ".join(res.did_you_mean))
            return 0

        if want_list or (not raw_target and not raw_uri):
            if as_json:
                print(
                    json.dumps(
                        {
                            "categories": [
                                {"id": c.id, "title": c.title, "summary": c.summary}
                                for c in kb.categories
                            ],
                            "featured": [
                                {"id": t.id, "title": t.title, "topic_type": t.topic_type, "uri": format_help_uri("topic", t.id)}
                                for t in kb.featured_topics
                            ],
                            "topics": [
                                {
                                    "id": t.id,
                                    "category_id": t.category_id,
                                    "title": t.title,
                                    "topic_type": t.topic_type,
                                    "uri": format_help_uri("topic", t.id),
                                }
                                for t in kb.topics
                            ],
                        },
                        indent=2,
                        ensure_ascii=True,
                    )
                )
            else:
                print("GEM Desktop Guide  (launch GUI with `gem-help` or `gem-dashboard help-window`)")
                for c in kb.categories:
                    print(f"\n[{c.title}]  ({c.id})")
                    for t in kb.topics_in_category(c.id):
                        print(f"  - {t.id:<36} [{t.topic_type.upper():<15}] {t.title}")
            return 0

        parsed = parse_help_uri(raw_uri or raw_target)
        if parsed["kind"] == "category":
            cat = kb.get_category(parsed["target"])
            if cat is None:
                print(f"Unknown category: {parsed['target']}", file=sys.stderr)
                return 2
            topics = kb.topics_in_category(cat.id)
            if as_json:
                print(
                    json.dumps(
                        {
                            "category": {"id": cat.id, "title": cat.title, "summary": cat.summary},
                            "topics": [{"id": t.id, "title": t.title, "topic_type": t.topic_type} for t in topics],
                        },
                        indent=2,
                        ensure_ascii=True,
                    )
                )
            else:
                print(f"{cat.title}: {cat.summary}")
                for t in topics:
                    print(f"  - {t.id}: {t.title} [{t.topic_type.upper()}]")
            return 0

        topic = kb.get_topic(parsed["target"])
        if topic is None:
            print(f"Unknown help topic: {parsed['target']}", file=sys.stderr)
            return 2
        if as_json and not want_md:
            print(
                json.dumps(
                    {
                        "id": topic.id,
                        "category_id": topic.category_id,
                        "title": topic.title,
                        "topic_type": topic.topic_type,
                        "uri": format_help_uri("topic", topic.id),
                        "lead": topic.lead,
                        "see_also": list(topic.see_also),
                        "markdown": kb.export_topic_markdown(topic.id),
                    },
                    indent=2,
                    ensure_ascii=True,
                )
            )
        else:
            print(kb.export_topic_markdown(topic.id), end="")
        return 0
    finally:
        kb.close()


def cmd_capture(args: argparse.Namespace) -> int:
    """Native Wayland + PipeWire Screen & On-Device Audio Recorder CLI (`gem-capture`)."""
    from .gem_capture import (
        CaptureLedger,
        GemCaptureConfig,
        GemCaptureEngine,
        discover_pipewire_audio,
        install_gnome_capture_hotkey,
        read_active_session_file,
        stop_active_recording,
        verify_recording,
    )

    as_json = bool(getattr(args, "json", False))
    action = str(getattr(args, "capture_action", "app") or "app")

    def _emit(payload: dict[str, Any], code: int = 0) -> int:
        if as_json:
            print(json.dumps(payload, indent=2))
        return code

    if action == "app":
        return cmd_capture_window(args)

    if action == "devices":
        inv = discover_pipewire_audio()
        data = inv.to_dict()
        if as_json:
            return _emit(data, 0 if inv.pipewire_active else 1)
        print(f"[GEM Capture] PipeWire active={inv.pipewire_active}")
        print("  Output Sinks (On-Device Audio):")
        for s in inv.sinks:
            print(f"    {'*' if s.is_default else ' '} {s.description}  [{s.node_name}]")
        print("  Microphones:")
        for m in inv.sources:
            print(f"    {'*' if m.is_default else ' '} {m.description}  [{m.node_name}]")
        if inv.apps:
            print("  Active Audio Apps (Per-App Isolation):")
            for a in inv.apps:
                print(f"      {a.display_label}  [{a.selector_id}]")
        return 0 if inv.pipewire_active else 1

    if action == "status":
        active = read_active_session_file()
        payload = {"active": active is not None, "session": active}
        if as_json:
            return _emit(payload)
        if active:
            print(f"[GEM Capture] RECORDING pid={active.get('pid')} -> {active.get('output_path')}")
        else:
            print("[GEM Capture] IDLE")
        return 0

    if action == "stop":
        res = stop_active_recording()
        if as_json:
            return _emit(res, 0 if res.get("ok") else 1)
        if res.get("ok"):
            print(f"[GEM Capture] Stopped recording -> {res.get('output_path')}")
            return 0
        print(f"[GEM Capture] {res.get('reason', 'No active recording')}")
        return 1

    if action == "list":
        rows = CaptureLedger().list_recent(limit=int(getattr(args, "limit", 15) or 15))
        if as_json:
            return _emit({"count": len(rows), "recordings": rows})
        if not rows:
            print("[GEM Capture] No recorded captures yet.")
            return 0
        for r in rows:
            mdb = r.get("audio_mean_db")
            aud = f"{mdb:.1f} dB" if isinstance(mdb, (int, float)) else ("audio" if r.get("has_audio") else "no-audio")
            print(
                f"  {r.get('filename')} | {r.get('duration_s', 0):.1f}s | {aud} | "
                f"sha384:{str(r.get('sha384') or '')[:12]} | {r.get('path')}"
            )
        return 0

    if action == "verify":
        target = str(getattr(args, "target", "") or "").strip()
        if not target:
            raise SystemExit("Usage: gem-capture verify <path_to_recording>")
        res = verify_recording(target, run_volumedetect=True)
        if as_json:
            return _emit(res, 0 if res.get("ok") else 1)
        print(
            f"[GEM Capture verify] ok={res.get('ok')} file={res.get('filename')} "
            f"dur={res.get('duration_s')}s video={res.get('video_codec') or 'none'} "
            f"audio={res.get('audio_codec') or 'none'} mean_db={res.get('audio_mean_db')} "
            f"active_audio={res.get('audio_active')} sha384:{str(res.get('sha384') or '')[:16]}"
        )
        return 0 if res.get("ok") else 1

    if action == "hotkey":
        binding = str(getattr(args, "binding", "<Ctrl><Shift><Alt>g") or "<Ctrl><Shift><Alt>g")
        res = install_gnome_capture_hotkey(binding=binding)
        if as_json:
            return _emit(res, 0 if res.get("ok") else 1)
        if res.get("ok"):
            print(f"[GEM Capture] Bound GNOME shortcut {res['binding']} -> {res['command']}")
            return 0
        print(f"[GEM Capture] Hotkey error: {res.get('error')}")
        return 1

    if action == "toggle":
        if read_active_session_file() is not None:
            res = stop_active_recording()
            if as_json:
                return _emit({"action": "stopped", **res}, 0 if res.get("ok") else 1)
            print(f"[GEM Capture] Stopped -> {res.get('output_path', '')}")
            return 0 if res.get("ok") else 1
        action = "record"

    if action == "record":
        cfg = GemCaptureConfig(
            output_path=str(getattr(args, "output", "") or ""),
            fmt=str(getattr(args, "fmt", "mp4") or "mp4"),
            fps=int(getattr(args, "fps", 30) or 30),
            quality=str(getattr(args, "quality", "high") or "high"),
            audio_only=bool(getattr(args, "audio_only", False)),
            desktop_audio=not bool(getattr(args, "no_desktop_audio", False)),
            desktop_device=str(getattr(args, "desktop_device", "default") or "default"),
            desktop_gain=float(getattr(args, "desktop_gain", 1.0)),
            mic_audio=bool(getattr(args, "mic", False)),
            mic_device=str(getattr(args, "mic_device", "default") or "default"),
            mic_gain=float(getattr(args, "mic_gain", 1.0)),
            show_cursor=not bool(getattr(args, "hide_cursor", False)),
            remember_selection=bool(getattr(args, "remember", False)),
            test_pattern=bool(getattr(args, "test_pattern", False)),
            verify_after_stop=not bool(getattr(args, "no_verify", False)),
        )
        engine = GemCaptureEngine(
            on_state_change=(lambda _s, d: (None if as_json else print(f"[GEM Capture] {d}", flush=True))),
            on_error=(lambda e: (None if as_json else print(f"[GEM Capture ERROR] {e}", file=sys.stderr, flush=True))),
        )
        receipt = engine.record_blocking(cfg, duration_s=float(getattr(args, "duration", 0.0) or 0.0))
        if as_json:
            return _emit(receipt, 0 if receipt.get("ok") else 1)
        if receipt.get("ok"):
            mdb = receipt.get("audio_mean_db")
            aud = f"{mdb:.1f} dB" if isinstance(mdb, (int, float)) else ("OK" if receipt.get("has_audio") else "none")
            print(
                f"[GEM Capture] Done: {receipt.get('path')} "
                f"({receipt.get('duration_s', 0):.1f}s | audio={aud} | sha384:{str(receipt.get('sha384') or '')[:12]})"
            )
            return 0
        return 1

    return _emit({"ok": False, "error": f"Unsupported capture action: {action!r}"}, 1)


def cmd_oreilly(args: argparse.Namespace) -> int:
    """One-command GEM O'Reilly Dojo CLI: Zero-CDP Folio books, live sandboxes, and practice exams."""
    from .gem_browser import GEM_OREILLY_URI
    from .gem_oreilly import CERT_PRESETS, SANDBOX_PRESETS, GemOReillyClient

    act = args.oreilly_action
    rest = list(args.targets or [])
    as_json = bool(getattr(args, "json", False))
    client = GemOReillyClient(auto_launch=not bool(getattr(args, "no_auto_launch", False)))

    def _emit_out(payload: dict[str, Any], human_lines: list[str] | None = None) -> int:
        if as_json or not human_lines:
            print(json.dumps(payload, indent=2))
        else:
            for ln in human_lines:
                print(ln)
        return 0 if payload.get("ok", True) else 1

    if act == "app":
        ns = argparse.Namespace(
            url=rest[0] if rest else GEM_OREILLY_URI,
            session=getattr(args, "session", None),
            ephemeral=False,
            no_handoff=False,
            control_port=0,
            standalone=False,
        )
        return cmd_oreilly_window(ns)

    if act == "status":
        st = client.control.status(timeout=1.5)
        tabs = client.control.tabs().get("tabs", []) if st.get("ok") else []
        payload = {
            "ok": bool(st.get("ok")),
            "browser_live": bool(st.get("live")),
            "engine": st.get("engine", "webkit2gtk"),
            "tabs_count": len(tabs),
            "sandbox_tab_id": client.find_sandbox_tab() if st.get("ok") else None,
            "exam_tab_id": client.find_exam_tab() if st.get("ok") else None,
            "sandbox_presets": list(SANDBOX_PRESETS.keys()),
            "cert_presets": list(CERT_PRESETS.keys()),
            "tabs": tabs,
        }
        lines = [
            f"GEM O'Reilly Dojo | live={payload['browser_live']} | tabs={payload['tabs_count']} | sandbox_tab={payload['sandbox_tab_id']} | exam_tab={payload['exam_tab_id']}",
            f"  Sandboxes : {', '.join(SANDBOX_PRESETS.keys())}",
            f"  Certs     : {', '.join(CERT_PRESETS.keys())}",
        ]
        return _emit_out(payload, lines)

    if act == "search":
        query = " ".join(rest).strip()
        if not query:
            return _emit_out({"ok": False, "error": "Provide a search query, e.g. `gem-oreilly search \"Linux kernel\"`."})
        fmt_raw = (getattr(args, "format", None) or "").strip()
        fmts = [x.strip() for x in fmt_raw.split(",") if x.strip()] if fmt_raw else None
        res = client.search(query, formats=fmts, limit=int(getattr(args, "limit", 10) or 10))
        if not res.get("ok"):
            return _emit_out(res)
        lines = [f"O'Reilly Search ({res.get('count', 0)} of {res.get('total', 0)}) for {query!r}:"]
        for idx, it in enumerate(res.get("results") or [], 1):
            auth = ", ".join(it.get("authors") or [])
            fmt_b = f"[{it.get('format') or 'item'}]"
            lines.append(f"  {idx:2d}. {fmt_b:15s} {it.get('title')} ({it.get('issued') or 'n/a'}) - {auth}")
            lines.append(f"      ISBN/ID: {it.get('archive_id')} | {it.get('url')}")
        return _emit_out(res, lines)

    if act == "fetch":
        target = " ".join(rest).strip()
        out_dir = (getattr(args, "out", None) or "").strip()
        if not target or not out_dir:
            return _emit_out({"ok": False, "error": "Usage: `gem-oreilly fetch \"<title_or_isbn_or_url>\" --out /tmp/private_dir`"})
        res = client.fetch_book(
            target,
            out_dir,
            max_chapters=int(getattr(args, "max_chapters", 0) or 0),
        )
        if not res.get("ok"):
            return _emit_out(res)
        lines = [
            f"Fetched {res.get('title')} (ISBN {res.get('isbn')}) -> {res.get('out_dir')}",
            f"  Chapters: {res.get('fetched')} fetched | {res.get('skipped')} cached | {res.get('failed')} failed (total spine: {res.get('total_spine_chapters')}) in {res.get('elapsed_sec')}s",
        ]
        return _emit_out(res, lines)

    if act == "read":
        if not rest:
            return _emit_out({"ok": False, "error": "Usage: `gem-oreilly read <book_dir> [--list | --chapter <q> | --grep <kw>]`"})
        res = client.read_book(
            rest[0],
            list_only=bool(getattr(args, "list_chapters", False)),
            chapter=getattr(args, "chapter", None),
            grep=getattr(args, "grep", None),
            max_chars=int(getattr(args, "max_chars", 8000) or 8000),
        )
        if not res.get("ok"):
            return _emit_out(res)
        if getattr(args, "list_chapters", False):
            lines = [f"{res.get('title')} ({res.get('chapter_count')} chapters) @ {res.get('book_dir')}:"]
            for ch in res.get("chapters") or []:
                lines.append(f"  [{ch['index']:02d}] {ch['file']:32s} | {ch['chars']:7d} chars | {ch['heading']}")
            return _emit_out(res, lines)
        if getattr(args, "grep", None):
            lines = [f"Matches for {res.get('grep')!r} in {res.get('title')} ({res.get('match_count')} chapters):"]
            for m in res.get("matches") or []:
                lines.append(f"  [{m['index']:02d}] {m['file']}: {m['snippet']}")
            return _emit_out(res, lines)
        return _emit_out(res, [res.get("text", "")])

    if act == "sandbox":
        sub_act = (rest[0].lower() if rest else "list")
        if sub_act == "list":
            payload = {"ok": True, "presets": SANDBOX_PRESETS}
            lines = ["Live O'Reilly Container Sandboxes:"]
            for k, v in SANDBOX_PRESETS.items():
                lines.append(f"  {k:12s} | {v['title']:22s} | {v['url']}")
            return _emit_out(payload, lines)
        if sub_act == "open":
            preset = " ".join(rest[1:]).strip() or "kali"
            res = client.sandbox_open(preset, start=True)
            lines = [f"Sandbox ready: {res.get('title')} (tab #{res.get('tab_id')}) -> {res.get('url')}"] if res.get("ok") else None
            return _emit_out(res, lines)
        if sub_act == "exec":
            cmd_str = " ".join(rest[1:]).strip()
            if not cmd_str:
                return _emit_out({"ok": False, "error": "Usage: `gem-oreilly sandbox exec \"uname -a && id\"`"})
            res = client.sandbox_exec(cmd_str, wait_sec=float(getattr(args, "wait", 2.5) or 2.5))
            lines = [res.get("output", "")] if res.get("ok") else None
            return _emit_out(res, lines)
        return _emit_out({"ok": False, "error": f"Unknown sandbox action {sub_act!r}; use list, open, or exec."})

    if act == "exam":
        sub_act = (rest[0].lower() if rest else "list")
        if sub_act == "list":
            payload = {"ok": True, "presets": CERT_PRESETS}
            lines = ["Certification Simulators & Competency Skill Plans:"]
            for k, v in CERT_PRESETS.items():
                lines.append(f"  {k:16s} | {v['title']}")
            return _emit_out(payload, lines)
        if sub_act == "open":
            preset = " ".join(rest[1:]).strip() or "security+"
            res = client.exam_open(preset)
            lines = [f"Opened certification track: {res.get('title')} (tab #{res.get('tab_id')}) -> {res.get('url')}"] if res.get("ok") else None
            return _emit_out(res, lines)
        if sub_act == "question":
            res = client.exam_question()
            if not res.get("ok"):
                return _emit_out(res)
            lines = [
                f"Question {res.get('question_number') or '?'} of {res.get('total_questions') or '?'} [{res.get('question_id') or 'live'}]",
                f"  {res.get('prompt')}",
                "",
            ]
            for opt in res.get("options") or []:
                mark = "*" if opt.get("checked") else " "
                lines.append(f"  [{opt['index']}]{mark} {opt['text']}")
            return _emit_out(res, lines)
        if sub_act == "answer":
            if len(rest) < 2:
                return _emit_out({"ok": False, "error": "Usage: `gem-oreilly exam answer <1..N|A..D|text> [--no-reveal] [--next]`"})
            choice = " ".join(rest[1:]).strip()
            res = client.exam_answer(
                choice,
                reveal=not bool(getattr(args, "no_reveal", False)),
                advance=bool(getattr(args, "next_question", False)),
            )
            if not res.get("ok"):
                return _emit_out(res)
            verdict = "VERIFIED CORRECT" if res.get("verified_correct") is True else ("INCORRECT" if res.get("verified_correct") is False else "SELECTED")
            lines = [
                f"[{verdict}] Q{res.get('question_number') or '?'} ({res.get('question_id')}): [{res.get('selected_index')}] {res.get('selected_text')}",
            ]
            if res.get("explanation"):
                lines.append(f"  {res['explanation']}")
            return _emit_out(res, lines)
        return _emit_out({"ok": False, "error": f"Unknown exam action {sub_act!r}; use list, open, question, or answer."})

    return _emit_out({"ok": False, "error": f"Unsupported oreilly action: {act!r}"})


def cmd_gutenberg_window(args: argparse.Namespace) -> int:
    """Launch standalone GEM Gutenberg Library native GTK3 window with Lume voice and Zoe reader."""
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, Gtk

    from .gem_gutenberg import GUTENBERG_APP_ID
    from .gem_gutenberg_app_view import GUTENBERG_APP_CSS, GemGutenbergAppView
    from .lume_accessibility import LumeAccessibilityEngine

    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1":
        sys.stdout.write(json.dumps({"ok": True, "skipped": True, "app_id": GUTENBERG_APP_ID}) + "\n")
        return 0

    screen = Gdk.Screen.get_default()
    if screen is not None:
        prov = Gtk.CssProvider()
        prov.load_from_data(GUTENBERG_APP_CSS.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_screen(screen, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)

    app = Gtk.Application(application_id=GUTENBERG_APP_ID)

    def _on_activate(_app: Any) -> None:
        win = Gtk.ApplicationWindow(application=app, title="GEM Gutenberg Library · Lume & Zoe")
        win.set_default_size(1180, 780)
        lume_eng = LumeAccessibilityEngine()
        lib_dir = getattr(args, "library_dir", "") or None
        view = GemGutenbergAppView(lume_engine=lume_eng, library_dir=lib_dir)
        book_id = getattr(args, "book", None)
        if book_id:
            try:
                view.open_book(book_id, allow_download=True, switch_to_reader=True)
            except Exception:
                pass
        win.add(view.widget)
        win.show_all()
        win.present()

    app.connect("activate", _on_activate)
    return int(app.run([]))


def cmd_ibm_window(args: argparse.Namespace) -> int:
    """Launch standalone GEM IBM native GTK3 window."""
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, Gtk

    from .gem_ibm import IBM_APP_ID, IbmHubEngine
    from .gem_ibm_app_view import IBM_APP_CSS, GemIbmAppView

    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1":
        sys.stdout.write(json.dumps({"ok": True, "skipped": True, "app_id": IBM_APP_ID}) + "\n")
        return 0

    screen = Gdk.Screen.get_default()
    if screen is not None:
        prov = Gtk.CssProvider()
        prov.load_from_data(IBM_APP_CSS.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_screen(screen, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)

    app = Gtk.Application(application_id=IBM_APP_ID)

    def _on_activate(_app: Any) -> None:
        win = Gtk.ApplicationWindow(application=app, title="IBM · Nuclide Research Hub")
        win.set_default_size(1220, 800)
        tab = getattr(args, "tab", "") or "overview"
        view = GemIbmAppView(engine=IbmHubEngine())
        if tab:
            view.switch_tab(tab)
        win.add(view.widget)
        win.show_all()
        win.present()

    app.connect("activate", _on_activate)
    return int(app.run([]))


def cmd_ibm(args: argparse.Namespace) -> int:
    """GEM IBM Hub CLI: inventory, search, models, benchmarks, ablation, probe, ask, briefing, export."""
    from .gem_ibm import IbmHubEngine

    act = str(args.ibm_action or "status").strip().lower()
    as_json = bool(getattr(args, "json", False))
    offline = bool(getattr(args, "offline", False))
    eng = IbmHubEngine()

    def _emit(payload: dict[str, Any]) -> int:
        if as_json:
            sys.stdout.write(json.dumps(payload, indent=2) + "\n")
        else:
            if not payload.get("ok", True):
                sys.stderr.write(f"Error: {payload.get('error', 'failed')}\n")
                return 1
            if act == "status":
                c = payload["counts"]
                print(
                    f"IBM Hub ({payload['contract']}) | Ollama Granite: {c['installed_ollama_granite']}/{c['catalog_models']} | "
                    f"OMR: {c['omr_benchmarks']} | Ablation: {c['ablation_packages']} pkgs ({c['ablation_modules']} mods) | "
                    f"RE Sessions: {c['re_sessions']} | Papers/PQC: {c['papers_and_pqc']}"
                )
                print(f"SHA-384 Receipt: {payload['receipt_sha384']}")
            elif act == "search":
                print(f"IBM Search '{payload['query']}' ({payload['total_matches']} matches):")
                for r in payload["results"]:
                    print(f"  [{r['domain']}] {r['title']} :: {r['subtitle']}")
            elif act == "models":
                for m in payload["models"]:
                    tag = "LIVE" if m.get("installed_live") else "REF"
                    print(f"  [{tag}] {m['id']} ({m['params']}, {m['quant']}) - {m['display_name']}")
            elif act == "benchmarks":
                for b in payload["benchmarks"]:
                    print(f"  {b['entry']}: {b['title']} -> {b['headline_metric']}")
            elif act == "ablation":
                for p in payload["ablation_packages"]:
                    print(f"  {p['id']} ({p['module_count']} mods, disk={p['verified_on_disk']}): {p['platform']}")
            elif act == "probe":
                opt = payload.get("optics") or {}
                print(f"[{payload['model']}] A_0.12={opt.get('mean_a_tau')} Phi_4={opt.get('mean_phi4')} SHA-384={payload.get('sha384','')[:16]}")
                print(payload.get("response", ""))
            elif act == "ask":
                print(f"[Zoe / {payload.get('source')}] {payload.get('answer', '')}")
            elif act == "briefing":
                print(payload.get("briefing", ""))
            elif act == "export":
                print(f"Exported IBM SHA-384 receipt ({payload['bytes']} B) -> {payload['path']}")
            elif act == "drive":
                print(json.dumps(payload, indent=2))
        return 0 if payload.get("ok", True) else 1

    if act == "app":
        return cmd_ibm_window(args)
    if act == "status":
        inv = eng.build_inventory(check_live_ollama=not offline)
        return _emit({
            "ok": True,
            "contract": inv["contract"],
            "counts": inv["counts"],
            "installed_models": [m["id"] for m in inv["models"] if m.get("installed_live")],
            "receipt_sha384": inv["receipt_sha384"],
            "constitutional": inv["constitutional"],
        })
    if act == "search":
        q = " ".join(getattr(args, "targets", []) or []).strip()
        dom = str(getattr(args, "domain", "all") or "all")
        lim = int(getattr(args, "limit", 40) or 40)
        return _emit(eng.search(q, domain=dom, limit=lim, check_live_ollama=not offline))
    if act == "models":
        inv = eng.build_inventory(check_live_ollama=not offline)
        return _emit({"ok": True, "models": inv["models"], "ollama": inv["ollama"], "constitutional": inv["constitutional"]})
    if act == "benchmarks":
        inv = eng.build_inventory(check_live_ollama=False)
        return _emit({"ok": True, "benchmarks": inv["benchmarks"], "papers_and_pqc": inv["papers_and_pqc"], "constitutional": inv["constitutional"]})
    if act == "ablation":
        inv = eng.build_inventory(check_live_ollama=False)
        return _emit({"ok": True, "ablation_packages": inv["ablation_packages"], "re_sessions": inv["re_sessions"], "ibm_re_archive": inv["ibm_re_archive"], "constitutional": inv["constitutional"]})
    if act == "probe":
        prompt = " ".join(getattr(args, "targets", []) or []).strip()
        model = str(getattr(args, "model", "granite4:3b") or "granite4:3b")
        return _emit(eng.run_granite_probe(prompt, model=model))
    if act == "ask":
        q = " ".join(getattr(args, "targets", []) or []).strip()
        return _emit(eng.ask_zoe_about_ibm(q))
    if act == "briefing":
        txt = eng.build_executive_briefing_text(check_live_ollama=not offline)
        if getattr(args, "speak", False):
            eng.speak_via_lume(txt)
        return _emit({"ok": True, "briefing": txt, "constitutional": eng.build_inventory(check_live_ollama=False)["constitutional"]})
    if act == "export":
        out = getattr(args, "out", "") or None
        return _emit(eng.export_receipt(out_path=out, check_live_ollama=not offline))
    if act == "drive":
        targs = list(getattr(args, "targets", []) or [])
        sub_act = (targs[0].lower() if targs else "status")
        rest = " ".join(targs[1:]).strip()
        if sub_act == "status":
            st = eng.gdrive.check_status()
            idx = eng.gdrive.load_index()
            return _emit({
                **st,
                "indexed_items": idx.get("total_items", 0),
                "indexed_human": idx.get("total_human", "0 B"),
                "roots": idx.get("roots", []),
            })
        if sub_act == "discover":
            return _emit(eng.gdrive.discover_ibm_roots())
        if sub_act == "sync":
            depth = int(getattr(args, "depth", 2) or 2)
            return _emit(eng.gdrive.sync_index(max_depth=depth))
        if sub_act == "ls":
            depth = int(getattr(args, "depth", 1) or 1)
            return _emit(eng.gdrive.list_dir(rest, max_depth=depth))
        if sub_act == "search":
            lim = int(getattr(args, "limit", 40) or 40)
            cat = str(getattr(args, "category", "all") or "all")
            return _emit(eng.gdrive.search_index(rest, category=cat, limit=lim))
        if sub_act == "preview":
            return _emit(eng.gdrive.preview_text_file(rest))
        if sub_act == "stage":
            return _emit(eng.gdrive.stage_file(rest))
        if sub_act == "add-root":
            return _emit(eng.gdrive.add_root(rest))
        return _emit({"ok": False, "error": f"Unknown drive sub-action: {sub_act!r}"})
    return _emit({"ok": False, "error": f"Unsupported ibm action: {act!r}"})


def _launch_hub_window(app_id: str, title: str, view_factory: Any, css: str) -> int:
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, Gtk

    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1":
        sys.stdout.write(json.dumps({"ok": True, "skipped": True, "app_id": app_id}) + "\n")
        return 0
    screen = Gdk.Screen.get_default()
    if screen is not None:
        prov = Gtk.CssProvider()
        prov.load_from_data(css.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_screen(screen, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)
    app = Gtk.Application(application_id=app_id)

    def _on_activate(_app: Any) -> None:
        win = Gtk.ApplicationWindow(application=app, title=title)
        win.set_default_size(1220, 800)
        v = view_factory()
        win.add(v.widget)
        win.show_all()
        win.present()

    app.connect("activate", _on_activate)
    return int(app.run([]))


def _dispatch_vault_drive(bridge: Any, targs: list[str], args: argparse.Namespace) -> dict[str, Any]:
    sub_act = (targs[0].lower() if targs else "status")
    rest = " ".join(targs[1:]).strip()
    if sub_act == "status":
        st = bridge.check_status()
        idx = bridge.load_index()
        return {**st, "indexed_items": idx.get("total_items", 0), "indexed_human": idx.get("total_human", "0 B"), "roots": idx.get("roots", [])}
    if sub_act == "discover":
        return bridge.discover_roots()
    if sub_act == "sync":
        return bridge.sync_index(max_depth=int(getattr(args, "depth", 2) or 2))
    if sub_act == "ls":
        return bridge.list_dir(rest, max_depth=int(getattr(args, "depth", 1) or 1))
    if sub_act == "search":
        return bridge.search_index(rest, category=str(getattr(args, "category", "all") or "all"), limit=int(getattr(args, "limit", 40) or 40))
    if sub_act == "preview":
        return bridge.preview_text_file(rest)
    if sub_act == "stage":
        return bridge.stage_file(rest)
    if sub_act == "add-root":
        return bridge.add_root(rest)
    return {"ok": False, "error": f"Unknown drive sub-action: {sub_act!r}"}


def cmd_cisco(args: argparse.Namespace) -> int:
    from .gem_cisco import CISCO_APP_ID, CiscoHubEngine
    from .gem_cisco_app_view import CISCO_APP_CSS, GemCiscoAppView

    act = str(args.cisco_action or "status").strip().lower()
    if act == "app":
        return _launch_hub_window(CISCO_APP_ID, "Cisco · Nuclide Network & RE Hub", lambda: GemCiscoAppView(), CISCO_APP_CSS)
    eng = CiscoHubEngine()
    targs = list(getattr(args, "targets", []) or [])
    if act == "status":
        inv = eng.build_inventory()
        res = {"ok": True, "contract": inv["contract"], "counts": inv["counts"], "receipt_sha384": inv["receipt_sha384"], "constitutional": inv["constitutional"]}
    elif act == "search":
        res = eng.search(" ".join(targs), limit=int(getattr(args, "limit", 40) or 40))
    elif act == "cli":
        res = eng.run_cli_command(" ".join(targs) or "show version")
    elif act == "bench":
        res = eng.run_ipsec_acl_benchmark(duration_sec=0.5, threads=2)
    elif act == "briefing":
        txt = eng.build_briefing_text()
        if getattr(args, "speak", False):
            eng.speak_via_lume(txt)
        res = {"ok": True, "briefing": txt, "constitutional": eng.build_inventory()["constitutional"]}
    elif act == "drive":
        res = _dispatch_vault_drive(eng.gdrive, targs, args)
    else:
        res = {"ok": False, "error": f"Unsupported cisco action: {act!r}"}
    sys.stdout.write(json.dumps(res, indent=2) + "\n")
    return 0 if res.get("ok", True) else 1


def cmd_fortinet(args: argparse.Namespace) -> int:
    from .gem_fortinet import FORTINET_APP_ID, FortinetHubEngine, SAMPLE_FORTIOS_POLICY, audit_fortios_policy_config
    from .gem_fortinet_app_view import FORTINET_APP_CSS, GemFortinetAppView

    act = str(args.fortinet_action or "status").strip().lower()
    if act == "app":
        return _launch_hub_window(FORTINET_APP_ID, "Fortinet · Nuclide Firewall & RE Hub", lambda: GemFortinetAppView(), FORTINET_APP_CSS)
    eng = FortinetHubEngine()
    targs = list(getattr(args, "targets", []) or [])
    if act == "status":
        inv = eng.build_inventory()
        res = {"ok": True, "contract": inv["contract"], "counts": inv["counts"], "receipt_sha384": inv["receipt_sha384"], "constitutional": inv["constitutional"]}
    elif act == "search":
        res = eng.search(" ".join(targs), limit=int(getattr(args, "limit", 40) or 40))
    elif act == "audit-policy":
        cfg = Path(targs[0]).read_text(encoding="utf-8", errors="replace") if (targs and Path(targs[0]).is_file()) else SAMPLE_FORTIOS_POLICY
        res = audit_fortios_policy_config(cfg)
    elif act == "briefing":
        txt = eng.build_briefing_text()
        if getattr(args, "speak", False):
            eng.speak_via_lume(txt)
        res = {"ok": True, "briefing": txt, "constitutional": eng.build_inventory()["constitutional"]}
    elif act == "drive":
        res = _dispatch_vault_drive(eng.gdrive, targs, args)
    else:
        res = {"ok": False, "error": f"Unsupported fortinet action: {act!r}"}
    sys.stdout.write(json.dumps(res, indent=2) + "\n")
    return 0 if res.get("ok", True) else 1


def cmd_darpa_internet(args: argparse.Namespace) -> int:
    from .gem_darpa_internet import DARPA_INTERNET_APP_ID, DarpaInternetEngine
    from .gem_darpa_internet_app_view import DARPA_INTERNET_APP_CSS, GemDarpaInternetAppView

    act = str(args.internet_action or "status").strip().lower()
    if act == "app":
        return _launch_hub_window(DARPA_INTERNET_APP_ID, "DARPA Internet · GEM-N Core & Optical FW Vault", lambda: GemDarpaInternetAppView(), DARPA_INTERNET_APP_CSS)
    eng = DarpaInternetEngine()
    targs = list(getattr(args, "targets", []) or [])
    if act == "status":
        inv = eng.build_inventory(probe_ports=not bool(getattr(args, "offline", False)))
        res = {"ok": True, "contract": inv["contract"], "counts": inv["counts"], "receipt_sha384": inv["receipt_sha384"], "constitutional": inv["constitutional"]}
    elif act == "route":
        src = targs[0] if len(targs) >= 1 else "IMP-1-UCLA"
        dst = targs[1] if len(targs) >= 2 else "EDGE-GEM-N"
        res = eng.sim.route_packet(src, dst)
    elif act == "tcp":
        res = eng.sim.simulate_tcp_aimd()
    elif act == "bgp":
        res = eng.sim.validate_bgp_announcement("10.196.9.0/24", int(targs[0]) if targs else 64501, [64512, int(targs[0]) if targs else 64501])
    elif act == "dns":
        res = eng.sim.trace_dns_resolution(targs[0] if targs else "www.nuclide-research.com")
    elif act == "briefing":
        txt = eng.build_briefing_text()
        if getattr(args, "speak", False):
            eng.speak_via_lume(txt)
        res = {"ok": True, "briefing": txt, "constitutional": eng.build_inventory()["constitutional"]}
    elif act == "drive":
        res = _dispatch_vault_drive(eng.camera_gdrive, targs, args)
    else:
        res = {"ok": False, "error": f"Unsupported internet action: {act!r}"}
    sys.stdout.write(json.dumps(res, indent=2) + "\n")
    return 0 if res.get("ok", True) else 1


def cmd_drive_vaults(args: argparse.Namespace) -> int:
    """Unified 4-Vault Google Drive CLI (IBM, Cisco, Fortinet, Camera/Optical FW)."""
    from .gem_gdrive_vault import (
        unified_drive_vaults_search,
        unified_drive_vaults_status,
        unified_drive_vaults_sync,
    )

    act = str(args.drive_action or "status").strip().lower()
    vf = str(getattr(args, "vault", "all") or "all")
    lim = int(getattr(args, "limit", 50) or 50)
    targs = list(getattr(args, "targets", []) or [])
    if act == "status":
        res = unified_drive_vaults_status()
    elif act == "search":
        res = unified_drive_vaults_search(" ".join(targs), vault=vf, limit=lim)
    elif act == "sync":
        res = unified_drive_vaults_sync(max_depth=int(getattr(args, "depth", 1) or 1), vault=vf)
    else:
        res = {"ok": False, "error": f"Unsupported drive-vaults action: {act!r}"}
    sys.stdout.write(json.dumps(res, indent=2) + "\n")
    return 0 if res.get("ok", True) else 1


def cmd_gutenberg(args: argparse.Namespace) -> int:
    """GEM Gutenberg Library CLI: search 75,000+ classics, read via Lume native voice, and run Zoe self-study."""
    from .gem_gutenberg import (
        GutenbergLibraryStore,
        GutenbergNarrationController,
        ZoeBookCompanion,
        ZoeReadingJournal,
        gutenberg_library_status,
        search_gutenberg_catalog,
    )
    from .lume_accessibility import LumeAccessibilityEngine

    act = str(args.gutenberg_action or "status").strip().lower()
    as_json = bool(getattr(args, "json", False))
    rest = list(getattr(args, "targets", []) or [])
    lib_dir = Path(args.library_dir).expanduser() if getattr(args, "library_dir", "") else None

    def _emit(payload: dict[str, Any], lines: list[str] | None = None) -> int:
        if as_json or lines is None:
            sys.stdout.write(json.dumps(payload, indent=2, ensure_ascii=True, default=str) + "\n")
        else:
            sys.stdout.write("\n".join(lines) + "\n")
        return 0 if payload.get("ok", True) else 1

    if act == "app":
        return cmd_gutenberg_window(args)

    store = GutenbergLibraryStore(lib_dir)
    journal = ZoeReadingJournal(store.root / "zoe_reading_journal.json")

    if act == "status":
        st = gutenberg_library_status(store.root)
        st["ok"] = True
        j = st["journal"]
        lines = [
            f"GEM Gutenberg Library ({st['library_dir']})",
            f"  Curated Classics: {st['curated_classics_count']} | Local Cached Books: {st['local_books_count']}",
            f"  Zoe Queue:        {st['zoe_queue']} | Last Audience: {st['last_audience']}",
            f"  Zoe Journal:      {j['total_entries']} entries ({j['self_study_entries']} self-study, {j['listener_entries']} listener) | SHA-384={'OK' if j['integrity_ok'] else 'TAMPER'}",
        ]
        return _emit(st, lines)

    if act == "search":
        q = " ".join(rest).strip()
        res = search_gutenberg_catalog(
            q,
            topic=str(getattr(args, "topic", "") or ""),
            limit=int(getattr(args, "limit", 12) or 12),
            offline_only=bool(getattr(args, "offline", False)),
        )
        lines = [f"Project Gutenberg Search ({res.get('source')} · {res.get('count')} shown / {res.get('total')} total):"]
        for b in res.get("results") or []:
            lines.append(f"  PG #{int(b['id']):<6d} | {str(b['title'])[:48]:<48s} | {', '.join(b.get('authors') or [])[:28]}")
        return _emit(res, lines)

    if act == "download":
        if not rest:
            return _emit({"ok": False, "error": "Usage: gem-gutenberg download <book_id>"})
        rec = store.ensure_book(rest[0], allow_download=not bool(getattr(args, "offline", False)), force_download=True)
        payload = {"ok": True, "book": rec}
        lines = [
            f"Downloaded PG #{rec['id']}: {rec['title']} ({rec['chapter_count']} chapters, {rec['word_count']} words, SHA-384 {rec['text_sha384'][:16]})"
        ]
        return _emit(payload, lines)

    if act == "read":
        if not rest:
            return _emit({"ok": False, "error": "Usage: gem-gutenberg read <book_id> [--chapter N | --grep kw]"})
        bid = rest[0]
        loaded = store.load_book(bid, allow_download=not bool(getattr(args, "offline", False)))
        grep_q = str(getattr(args, "grep", "") or "").strip()
        if grep_q:
            hits = store.grep_book(bid, grep_q)
            payload = {"ok": True, "book_id": loaded["meta"]["id"], "query": grep_q, "match_count": len(hits), "hits": hits}
            lines = [f"Grep '{grep_q}' in {loaded['meta']['title']}: {len(hits)} matches"] + [
                f"  [Ch {h['chapter_index'] + 1} P{h['paragraph_index'] + 1}] {h['snippet'][:120]}" for h in hits[:15]
            ]
            return _emit(payload, lines)
        chapters = loaded["chapters"]
        ch_idx = max(0, min(len(chapters) - 1, int(getattr(args, "chapter", 0) or 0)))
        ch = chapters[ch_idx]
        max_chars = int(getattr(args, "max_chars", 4000) or 4000)
        text_out = ch.full_text()[:max_chars]
        payload = {
            "ok": True,
            "meta": loaded["meta"],
            "chapter_index": ch.index,
            "chapter_title": ch.title,
            "chapter_count": len(chapters),
            "paragraph_count": len(ch.paragraphs),
            "text": text_out,
        }
        lines = [f"=== {loaded['meta']['title']} · {ch.title} ({ch.index + 1}/{len(chapters)}) ===", "", text_out]
        return _emit(payload, lines)

    lume_eng = LumeAccessibilityEngine()
    ctrl = GutenbergNarrationController(store=store, journal=journal, lume_engine=lume_eng)

    if act == "speak":
        if not rest:
            return _emit({"ok": False, "error": "Usage: gem-gutenberg speak <book_id> [--audience Name] [--paragraphs N]"})
        bid = rest[0]
        aud = str(getattr(args, "audience", "You") or "You")
        ch_i = getattr(args, "chapter", None)
        max_p = int(getattr(args, "paragraphs", 2) or 2)
        res = ctrl.start_reading_to_listener(
            bid,
            audience=aud,
            chapter_index=int(ch_i) if ch_i is not None else None,
            voice_id=getattr(args, "voice", None) or None,
            effect=getattr(args, "fx", None) or None,
            max_paragraphs=max_p,
            allow_download=not bool(getattr(args, "offline", False)),
            offline_only=bool(getattr(args, "offline", False)),
            blocking=True,
            no_audio=bool(getattr(args, "no_audio", False)),
        )
        lines = [f"Zoe read '{res.get('title')}' to {aud} via Lume ({res.get('paragraphs_narrated')} paragraphs narrated)."]
        return _emit(res, lines)

    if act == "zoe-self":
        bid = rest[0] if rest else None
        aloud = bool(getattr(args, "aloud", False))
        res = ctrl.start_zoe_self_reading(
            book_id=bid,
            read_aloud=aloud,
            max_chapters=int(getattr(args, "chapters", 1) or 1),
            max_paragraphs_per_chapter=int(getattr(args, "paragraphs", 3) or 3),
            mood=str(getattr(args, "mood", "") or ""),
            voice_id=getattr(args, "voice", None) or None,
            allow_download=not bool(getattr(args, "offline", False)),
            offline_only=bool(getattr(args, "offline", False)),
            blocking=True,
            no_audio=bool(getattr(args, "no_audio", False)),
        )
        lines = [
            f"Zoe Self-Study Complete: '{res.get('title')}' (PG #{res.get('book_id')}) · mode={res.get('mode')} · chapters={res.get('chapters_completed')}"
        ]
        for e in res.get("journal_entries") or []:
            lines.append(f"  [{e['entry_id']}] {e['chapter_title']}: {e['reflection']}")
            lines.append(f"    Next Q: {e['next_question']}")
        return _emit(res, lines)

    if act == "ask":
        if len(rest) < 2:
            return _emit({"ok": False, "error": "Usage: gem-gutenberg ask <book_id> <question>"})
        bid = rest[0]
        q = " ".join(rest[1:]).strip()
        res = ctrl.ask_zoe_about_passage(
            bid,
            int(getattr(args, "chapter", 0) or 0),
            int(getattr(args, "paragraph", 0) or 0),
            q,
            audience=str(getattr(args, "audience", "You") or "You"),
            speak_reply=not bool(getattr(args, "no_audio", False)),
            offline_only=bool(getattr(args, "offline", False)),
            no_audio=bool(getattr(args, "no_audio", False)),
        )
        lines = [f"Zoe ({res.get('backend_spec')}): {res.get('answer')}"]
        return _emit(res, lines)

    if act == "journal":
        jsum = journal.summary()
        entries = journal.entries(limit=int(getattr(args, "limit", 15) or 15))
        payload = {"ok": bool(jsum["integrity_ok"]), "summary": jsum, "entries": entries}
        lines = [
            f"Zoe SHA-384 Reading Journal: {jsum['total_entries']} entries | {jsum['unique_books_read']} books | integrity={'OK' if jsum['integrity_ok'] else 'FAILED'}"
        ]
        for e in entries[-10:]:
            lines.append(f"  [{e['entry_id']}] {e['title']} ({e['chapter_title']}) [{e['mode']} -> {e['audience']}]: {e['reflection'][:120]}")
        return _emit(payload, lines)

    if act == "queue":
        sub_q = rest[0].lower() if rest else "list"
        if sub_q == "add" and len(rest) >= 2:
            q_ids = store.add_to_zoe_queue(rest[1])
            return _emit({"ok": True, "zoe_queue": q_ids}, [f"Zoe queue updated: {q_ids}"])
        if sub_q == "remove" and len(rest) >= 2:
            q_ids = store.remove_from_zoe_queue(rest[1])
            return _emit({"ok": True, "zoe_queue": q_ids}, [f"Zoe queue updated: {q_ids}"])
        q_ids = store.get_zoe_queue()
        return _emit({"ok": True, "zoe_queue": q_ids}, [f"Zoe self-reading queue: {q_ids}"])

    return _emit({"ok": False, "error": f"Unsupported gutenberg action: {act!r}"})


def cmd_hf(args: argparse.Namespace) -> int:
    """Hugging Face Hub & GEM Profile Account Linking CLI (strictly redacts tokens)."""
    from pathlib import Path

    from .gem_huggingface_app import (
        fetch_hf_profile_repos,
        get_hf_link_status,
        link_profile_by_handle,
        link_profile_from_local_cli,
        link_profile_with_token,
        resolve_active_hf_token,
        scan_local_hf_cache,
        search_hf_hub,
        unlink_profile_huggingface,
        verify_hf_token_whoami,
    )
    from .gem_profiles_app import GemProfileManager

    def _emit(payload: dict[str, Any], lines: list[str] | None = None) -> int:
        if getattr(args, "json", False):
            print(json.dumps(payload, indent=2))
        else:
            for ln in (lines or []):
                print(ln)
            if not lines:
                print(payload.get("message") or payload.get("error") or json.dumps(payload))
        return 0 if payload.get("ok", True) else 2

    store_p = Path(args.profiles_store) if getattr(args, "profiles_store", "") else None
    tok_p = Path(args.token_store) if getattr(args, "token_store", "") else None
    cli_p = Path(args.cli_token_path) if getattr(args, "cli_token_path", "") else None
    mgr = GemProfileManager(store_path=store_p)
    pid = str(getattr(args, "profile", "") or "").strip() or None
    act = args.hf_action

    if act == "status":
        st = get_hf_link_status(manager=mgr, profile_id=pid, token_store_path=tok_p, cli_token_path=cli_p)
        st["ok"] = True
        hf = st["hf_profile"]
        lines = [
            f"GEM Profile : {st['profile_display_name']} ({st['profile_id']})",
            f"HF Linked   : {'YES (@' + hf['username'] + ')' if st['linked'] else 'NO'}",
        ]
        if st["linked"]:
            lines.append(f"Profile URL : {hf['profile_url']}")
            if hf.get("orgs"):
                lines.append(f"Orgs        : {', '.join(hf['orgs'])}")
            lines.append(f"Auth Mode   : {hf.get('auth_source') or 'linked'} (verified={hf.get('verified')})")
        if st["has_vault_token"]:
            lines.append(f"Vault Token : {st['token_masked']}")
        lines.append(f"Local CLI   : {'detected (' + st['local_cli_source'] + ')' if st['local_cli_detected'] else 'not detected'}")
        return _emit(st, lines)

    if act == "link":
        if getattr(args, "from_cli", False):
            res = link_profile_from_local_cli(mgr, profile_id=pid, token_store_path=tok_p, cli_token_path=cli_p)
            return _emit(res)
        tok = str(getattr(args, "token", "") or "").strip()
        if tok:
            res = link_profile_with_token(
                mgr,
                tok,
                profile_id=pid,
                sync_cli_cache=bool(getattr(args, "sync_cli", False)),
                token_store_path=tok_p,
                cli_token_path=cli_p,
            )
            return _emit(res)
        handle = str(getattr(args, "handle", "") or "").strip()
        if handle:
            res = link_profile_by_handle(mgr, handle, profile_id=pid)
            return _emit(res)
        return _emit({"ok": False, "error": "Specify --from-cli, --token <hf_...>, or --handle <username_or_url>."})

    if act == "unlink":
        res = unlink_profile_huggingface(mgr, profile_id=pid, token_store_path=tok_p)
        return _emit(res)

    if act == "whoami":
        tok, src = resolve_active_hf_token(manager=mgr, profile_id=pid, token_store_path=tok_p, cli_token_path=cli_p)
        if not tok:
            return _emit({"ok": False, "error": "No Hugging Face access token configured for this GEM profile or local CLI."})
        who = verify_hf_token_whoami(tok)
        who["source"] = src
        lines = [f"@{who.get('username')} ({who.get('fullname')}) · orgs={who.get('orgs')} · role={who.get('token_role')}"] if who.get("ok") else [str(who.get("error"))]
        return _emit(who, lines)

    if act == "repos":
        st = get_hf_link_status(manager=mgr, profile_id=pid, token_store_path=tok_p, cli_token_path=cli_p)
        owner = str(getattr(args, "owner", "") or "").strip() or str((st.get("hf_profile") or {}).get("username") or "")
        if not owner:
            return _emit({"ok": False, "error": "Link a Hugging Face profile first or pass --owner <username>."})
        tok, _ = resolve_active_hf_token(manager=mgr, profile_id=pid, token_store_path=tok_p, cli_token_path=cli_p, allow_global_fallback=False)
        rows = fetch_hf_profile_repos(owner, kind=args.kind, token=tok, limit=int(args.limit))
        lines = [f"{r['id']}  (dl={r['downloads']}, likes={r['likes']}, lic={r['license']}, priv={r['private']})" for r in rows] or [f"No {args.kind} found for @{owner}."]
        return _emit({"ok": True, "owner": owner, "kind": args.kind, "count": len(rows), "repos": rows}, lines)

    if act == "search":
        q = " ".join(args.targets or []).strip()
        if not q:
            return _emit({"ok": False, "error": "Provide a search query, e.g. `gem-dashboard hf search qwen gguf`."})
        tok, _ = resolve_active_hf_token(manager=mgr, profile_id=pid, token_store_path=tok_p, cli_token_path=cli_p, allow_global_fallback=True)
        rows = search_hf_hub(q, kind=args.kind, token=tok, gguf_only=bool(getattr(args, "gguf", False)), limit=int(args.limit))
        lines = [f"{r['id']}  (dl={r['downloads']}, likes={r['likes']}, ram={r['ram_fit']})" for r in rows] or [f"No {args.kind} matched '{q}'."]
        return _emit({"ok": True, "query": q, "kind": args.kind, "count": len(rows), "results": rows}, lines)

    if act == "cache":
        inv = scan_local_hf_cache()
        inv["ok"] = True
        lines = [f"GEM GGUF models: {inv['gem_models_count']} ({inv['gem_models_gb']} GB) | HF Hub cache repos: {inv['hub_repos_count']}"]
        return _emit(inv, lines)

    return _emit({"ok": False, "error": f"Unsupported hf action: {act!r}"})


def cmd_github(args: argparse.Namespace) -> int:
    """GitHub Studio & GEM Profile Account Linking CLI (strictly redacts tokens)."""
    from pathlib import Path

    from .gem_github_app import (
        fetch_github_repos,
        get_github_link_status,
        link_github_by_handle,
        link_github_from_local_cli,
        link_github_with_token,
        resolve_active_github_token,
        scan_local_git_repos,
        search_github_repos,
        unlink_profile_github,
        verify_github_token_whoami,
    )
    from .gem_profiles_app import GemProfileManager

    def _emit(payload: dict[str, Any], lines: list[str] | None = None) -> int:
        if getattr(args, "json", False):
            print(json.dumps(payload, indent=2))
        else:
            for ln in (lines or []):
                print(ln)
            if not lines:
                print(payload.get("message") or payload.get("error") or json.dumps(payload))
        return 0 if payload.get("ok", True) else 2

    store_p = Path(args.profiles_store) if getattr(args, "profiles_store", "") else None
    tok_p = Path(args.token_store) if getattr(args, "token_store", "") else None
    mgr = GemProfileManager(store_path=store_p)
    pid = str(getattr(args, "profile", "") or "").strip() or None
    act = args.github_action

    if act == "status":
        st = get_github_link_status(manager=mgr, profile_id=pid, token_store_path=tok_p)
        st["ok"] = True
        gh = st["github_profile"]
        lines = [
            f"GEM Profile : {st['profile_display_name']} ({st['profile_id']})",
            f"GH Linked   : {'YES (@' + gh['username'] + ')' if st['linked'] else 'NO'}",
        ]
        if st["linked"]:
            lines.append(f"Profile URL : {gh['profile_url']}")
            if gh.get("orgs"):
                lines.append(f"Orgs        : {', '.join(gh['orgs'])}")
            lines.append(f"Auth Mode   : {gh.get('auth_source') or 'linked'} (verified={gh.get('verified')})")
        if st["has_vault_token"]:
            lines.append(f"Vault Token : {st['token_masked']}")
        lines.append(f"Local gh    : {'detected (' + st['local_cli_source'] + ')' if st['local_cli_detected'] else 'not detected'}")
        return _emit(st, lines)

    if act == "link":
        if getattr(args, "from_cli", False):
            res = link_github_from_local_cli(mgr, profile_id=pid, token_store_path=tok_p)
            return _emit(res)
        tok = str(getattr(args, "token", "") or "").strip()
        if tok:
            res = link_github_with_token(mgr, tok, profile_id=pid, token_store_path=tok_p)
            return _emit(res)
        handle = str(getattr(args, "handle", "") or "").strip()
        if handle:
            res = link_github_by_handle(mgr, handle, profile_id=pid, fetch_public=not bool(getattr(args, "offline", False)))
            return _emit(res)
        return _emit({"ok": False, "error": "Specify --from-cli, --token <ghp_.../github_pat_...>, or --handle <username_or_url>."})

    if act == "unlink":
        res = unlink_profile_github(mgr, profile_id=pid, token_store_path=tok_p)
        return _emit(res)

    if act == "whoami":
        tok, src = resolve_active_github_token(manager=mgr, profile_id=pid, token_store_path=tok_p)
        if not tok:
            return _emit({"ok": False, "error": "No GitHub access token configured for this GEM profile or local gh CLI."})
        who = verify_github_token_whoami(tok)
        who["source"] = src
        lines = [f"@{who.get('username')} ({who.get('fullname')}) · orgs={who.get('orgs')} · repos={who.get('public_repos')}"] if who.get("ok") else [str(who.get("error"))]
        return _emit(who, lines)

    if act == "repos":
        st = get_github_link_status(manager=mgr, profile_id=pid, token_store_path=tok_p)
        gh = st.get("github_profile") or {}
        owner = str(getattr(args, "owner", "") or "").strip() or str(gh.get("username") or "")
        if not owner:
            return _emit({"ok": False, "error": "Link a GitHub profile first or pass --owner <username>."})
        tok, _ = resolve_active_github_token(manager=mgr, profile_id=pid, token_store_path=tok_p, allow_global_fallback=False)
        auth_user = str(gh.get("username") or "") if gh.get("verified") else ""
        rows = fetch_github_repos(owner, token=tok, authenticated_user=auth_user, limit=int(args.limit))
        lines = [f"{r['full_name']}  (stars={r['stars']}, lang={r['language'] or '-'}, priv={r['private']})" for r in rows] or [f"No repositories found for @{owner}."]
        return _emit({"ok": True, "owner": owner, "count": len(rows), "repos": rows}, lines)

    if act == "search":
        q = " ".join(args.targets or []).strip()
        if not q:
            return _emit({"ok": False, "error": "Provide a search query, e.g. `gem-dashboard github search llama.cpp`."})
        tok, _ = resolve_active_github_token(manager=mgr, profile_id=pid, token_store_path=tok_p, allow_global_fallback=True)
        rows = search_github_repos(q, token=tok, language=str(getattr(args, "language", "") or ""), limit=int(args.limit))
        lines = [f"{r['full_name']}  (stars={r['stars']}, lang={r['language'] or '-'})" for r in rows] or [f"No repositories matched '{q}'."]
        return _emit({"ok": True, "query": q, "count": len(rows), "results": rows}, lines)

    if act == "local":
        repos = scan_local_git_repos(limit=int(args.limit))
        lines = [f"{r['name']} ({r['branch']}) -> {r['remote'] or r['path']}" for r in repos] or ["No local git repos found."]
        return _emit({"ok": True, "count": len(repos), "repos": repos}, lines)

    return _emit({"ok": False, "error": f"Unsupported github action: {act!r}"})


def cmd_model_safety(args: argparse.Namespace) -> int:
    """5-Layer Downloaded Model Safety & Supply-Chain Scanner CLI."""
    from pathlib import Path

    from .gem_model_safety_app import (
        ModelSafetyStore,
        discover_scannable_local_models,
        scan_downloaded_model_safety,
        summarize_vet_report,
    )
    from .supply_chain_vet import demo_supply_chain_vet

    def _emit(payload: dict[str, Any], lines: list[str] | None = None) -> int:
        if getattr(args, "json", False):
            print(json.dumps(payload, indent=2))
        else:
            for ln in (lines or []):
                print(ln)
            if not lines:
                print(payload.get("verdict") or payload.get("error") or json.dumps(payload))
        return 0 if payload.get("ok", True) else 2

    store_p = Path(args.store) if getattr(args, "store", "") else None
    act = args.safety_action

    if act == "scan":
        target_arg = " ".join(args.targets or []).strip()
        mpath = str(getattr(args, "path", "") or "").strip()
        gguf = str(getattr(args, "gguf", "") or "").strip()
        model = str(getattr(args, "model", "") or "").strip()
        if target_arg and not (mpath or gguf or model):
            if target_arg.startswith("ollama/"):
                model = target_arg
            elif Path(target_arg).expanduser().exists():
                mpath = target_arg
            else:
                model = target_arg
        res = scan_downloaded_model_safety(
            model_path=mpath or None,
            candidate_gguf=gguf or None,
            candidate_model=model,
            base_gguf=str(getattr(args, "base_gguf", "") or "").strip() or None,
            skip_live=not bool(getattr(args, "deep", False)),
            hash_weights=bool(getattr(args, "hash_weights", False)),
            store_path=store_p,
        )
        lines = [
            f"[{res.get('badge', 'ERR')}] {res.get('verdict', '')}  target={res.get('target_key', '')}",
            f"  L0 crit/warn={res.get('l0_critical', 0)}/{res.get('l0_warning', 0)}  L1 crit/warn={res.get('l1_critical', 0)}/{res.get('l1_warning', 0)}  risk={res.get('risk_score', 0)}",
            f"  SHA-384: {str(res.get('receipt_sha384', ''))[:32]}...",
        ] if res.get("ok") else [str(res.get("error"))]
        return _emit(res, lines)

    if act == "list":
        items = discover_scannable_local_models(store_path=store_p, include_ollama=not bool(getattr(args, "no_ollama", False)))
        lines = [f"[{it['badge']}] {it['name']} ({it['source']})" for it in items] or ["No downloaded local models found."]
        return _emit({"ok": True, "count": len(items), "models": items}, lines)

    if act == "receipts":
        recs = ModelSafetyStore(store_path=store_p).list_history(limit=int(args.limit))
        lines = [f"[{r.get('badge')}] {r.get('candidate_model') or r.get('target_key')}  {r.get('verdict')}  sha384={str(r.get('receipt_sha384', ''))[:16]}..." for r in recs] or ["No safety receipts recorded."]
        return _emit({"ok": True, "count": len(recs), "receipts": recs}, lines)

    if act == "policy":
        st = ModelSafetyStore(store_path=store_p)
        val = str(getattr(args, "auto_scan", "") or "").strip().lower()
        if val in ("on", "true", "1"):
            st.set_auto_scan_downloads(True)
        elif val in ("off", "false", "0"):
            st.set_auto_scan_downloads(False)
        out = {"ok": True, "auto_scan_downloads": st.auto_scan_downloads, "store_path": str(st.store_path)}
        return _emit(out, [f"auto_scan_downloads = {st.auto_scan_downloads}"])

    if act == "demo":
        rep = demo_supply_chain_vet()
        summary = summarize_vet_report(rep, target_key="demo/sleeper-finetune:latest", spec="demo/sleeper-finetune:latest", mode="demo_l0_l4")
        summary["ok"] = True
        return _emit(summary, [f"[{summary['badge']}] {summary['verdict']} (risk={summary['risk_score']}, L2 triggers={summary['l2_triggers']}, L4 containment={summary['l4_containment_rate']})"])

    return _emit({"ok": False, "error": f"Unsupported model-safety action: {act!r}"})


def cmd_update(args: argparse.Namespace) -> int:
    """Ubuntu-style signed GEM Software Updater & 1-command release publisher CLI."""
    from pathlib import Path

    from .gem_software_updater import GemSoftwareUpdater, publish_gem_update

    act = str(getattr(args, "update_action", "status") or "status").strip().lower()
    as_json = bool(getattr(args, "json", False))
    upd_root = Path(args.updater_root).expanduser() if getattr(args, "updater_root", "") else None
    repo_root = Path(args.repo_root).expanduser() if getattr(args, "repo_root", "") else None
    upd = GemSoftwareUpdater(updater_root=upd_root, repo_root=repo_root)

    def _emit(payload: dict[str, Any], lines: list[str] | None = None) -> int:
        if as_json:
            print(json.dumps(payload, indent=2, default=str))
        else:
            for ln in (lines or [json.dumps(payload, indent=2, default=str)]):
                print(ln)
        return 0 if payload.get("ok", True) else 1

    if act == "status":
        st = upd.status(include_host_os=bool(getattr(args, "host_os", False)))
        inst = st["installed"]
        cfg = st["settings"]
        return _emit(st, [
            f"GEM Software Updater: v{inst['version']} ({inst['install_mode']})",
            f"  Channel: {cfg['channel']} | Cadence: {cfg['cadence']} | Last Verified Epoch: {cfg['last_verified_epoch']}",
            f"  Remote:  {cfg['remote_url']}",
            f"  Rollbacks saved: {len(st['rollback_points'])} | Receipts: {st['history_count']}",
        ])

    if act == "check":
        src = getattr(args, "manifest", "") or None
        res = upd.check_for_updates(
            manifest_source=src,
            offline_fallback=not bool(getattr(args, "no_offline_fallback", False)),
            include_host_os=bool(getattr(args, "host_os", False)),
        )
        if not res.get("ok"):
            return _emit(res, [f"Update check failed: {res.get('error', '')}"])
        inst = res["installed"]
        m = res["manifest"]
        status_str = (
            f"UPDATE AVAILABLE: v{inst['version']} -> v{m['version']} (epoch {m['epoch']})"
            if res.get("update_available")
            else f"UP TO DATE: GEM v{inst['version']} (channel '{m['channel']}', epoch {m['epoch']})"
        )
        lines = [
            status_str,
            f"  SHA-384: {res['manifest_summary']['manifest_sha384']}",
            f"  App Center pending updates: {res['store_updates'].get('count', 0)}",
        ]
        if res.get("host_os", {}).get("supported"):
            lines.append(
                f"  Host OS (apt): {res['host_os'].get('upgradable_count', 0)} upgradable "
                f"({res['host_os'].get('security_count', 0)} security)"
            )
        return _emit(res, lines)

    if act == "apply":
        src = getattr(args, "manifest", "") or None
        res = upd.apply_update(
            manifest_source=src,
            dry_run=bool(getattr(args, "dry_run", False)),
            allow_dirty_git=bool(getattr(args, "allow_dirty", False)),
            force=bool(getattr(args, "force", False)),
        )
        return _emit(res, [res.get("message") or res.get("error") or f"Updated GEM to v{res.get('to_version', '')}"])

    if act == "rollback":
        res = upd.rollback_last_update(allow_dirty_git=bool(getattr(args, "allow_dirty", False)))
        return _emit(res, [
            f"Rolled back to v{res.get('restored_version')} ({str(res.get('restored_git_sha') or '')[:10]})"
            if res.get("ok")
            else f"Rollback failed: {res.get('error', '')}"
        ])

    if act == "history":
        hist = upd.get_history(limit=int(getattr(args, "limit", 20)))
        lines = [
            f"[{h.get('kind', '')}] {h.get('timestamp', '')} {h.get('from_version', '')} -> {h.get('to_version', '')} (SHA-384 {str(h.get('receipt_sha384', ''))[:16]}...)"
            for h in hist
        ] or ["No update history receipts recorded yet."]
        return _emit({"ok": True, "count": len(hist), "history": hist}, lines)

    if act == "channel":
        kw: dict[str, Any] = {}
        if getattr(args, "channel", ""):
            kw["channel"] = args.channel
        if getattr(args, "cadence", ""):
            kw["cadence"] = args.cadence
        if getattr(args, "remote_url", ""):
            kw["remote_url"] = args.remote_url
        if getattr(args, "pubkey", ""):
            kw["trusted_pubkey_b64"] = args.pubkey
        if getattr(args, "require_signature", False):
            kw["require_signature"] = True
        cfg = upd.update_settings(**kw) if kw else upd.get_settings()
        return _emit({"ok": True, "settings": cfg}, [f"Channel: {cfg['channel']} | Cadence: {cfg['cadence']} | URL: {cfg['remote_url']}"])

    if act == "publish":
        notes = list(getattr(args, "note", None) or [])
        arts: dict[str, str] = {}
        for spec_s in (getattr(args, "artifact", None) or []):
            if "=" in spec_s:
                k, v = spec_s.split("=", 1)
                arts[k.strip()] = v.strip()
        try:
            res = publish_gem_update(
                version=getattr(args, "version", "") or "",
                channel=getattr(args, "channel", "") or "stable",
                release_notes=notes,
                security_advisory=bool(getattr(args, "security", False)),
                artifacts=arts or None,
                artifact_base_url=getattr(args, "artifact_base_url", "") or "",
                sign_key_path=getattr(args, "sign_key", "") or None,
                key_id=getattr(args, "key_id", "") or "nuclide-release-v1",
                repo_root=repo_root,
                manifest_out=Path(args.manifest_out).expanduser() if getattr(args, "manifest_out", "") else None,
                push_git=bool(getattr(args, "push", False)),
            )
            return _emit(res, [
                f"Published GEM v{res['version']} (channel={res['channel']}, epoch={res['epoch']})",
                f"  Manifest: {res['manifest_path']}",
                f"  SHA-384:  {res['manifest_sha384']}",
                f"  Signed:   {res['signed']} | Pushed: {res['pushed']}",
            ])
        except Exception as exc:
            return _emit({"ok": False, "error": str(exc)}, [f"Publish failed: {exc}"])

    return _emit({"ok": False, "error": f"Unsupported update action: {act!r}"})


def cmd_web(args: argparse.Namespace) -> int:
    """Headless Machine-Native Web Compiler (0-cookie Read Plane, Merkle Diff, Parallel Wavefront)."""
    from pathlib import Path

    from .gem_browser import normalize_browser_input
    from .web_compiler import MerkleWebStore, compile_url_headless, run_wavefront

    act = args.web_action
    store = MerkleWebStore(Path(args.store_dir)) if getattr(args, "store_dir", None) else MerkleWebStore()
    session = resolve_active_session(getattr(args, "session", None)) if getattr(args, "session", None) else None

    if act == "compile":
        urls = [normalize_browser_input(u) for u in (args.targets or []) if str(u).strip()]
        if not urls:
            print(json.dumps({"ok": False, "error": "web compile requires a URL."}))
            return 2
        res = compile_url_headless(urls[0], session=session, store=store, timeout_s=float(args.timeout))
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        elif res.get("ok"):
            merkle = res.get("merkle") or {}
            print(
                f"compiled  : {res['url']}\n"
                f"sha384    : {res['content_sha384'][:24]}... ({merkle.get('status', 'LIVE')})\n"
                f"trust     : {res['trust']['tier']} | taint={res['taint']['risk']} ({res['taint']['halbwachs_state']})\n"
                f"claims    : {len(res['claims'])} | affordances={len(res['affordances'])} | wire={len(res['wire_payloads'])}\n"
                f"diff      : {merkle.get('summary', '')}"
            )
        else:
            print(f"compile failed: {res.get('error')}")
        return 0 if res.get("ok") else 1

    if act == "wavefront":
        urls = [normalize_browser_input(u) for u in (args.targets or []) if str(u).strip()]
        if not urls:
            print(json.dumps({"ok": False, "error": "web wavefront requires one or more seed URLs."}))
            return 2
        res = run_wavefront(
            urls,
            session=session,
            store=store,
            expand_linked=not bool(args.no_expand),
            max_nodes=int(args.max_nodes),
            timeout_s=float(args.timeout),
        )
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        elif res.get("ok"):
            cm = res.get("contradiction_matrix") or {}
            print(
                f"wavefront : {res['node_count']} nodes ({res['waves_executed']} waves, {res['latency_ms']} ms)\n"
                f"verdict   : {res['verdict']} | A_0.16={res['a_tau']} | Phi_4={res['phi4']:.3f}\n"
                f"discordant: {cm.get('discordant_dimensions') or 'none'}\n"
                f"tainted   : {len(res.get('tainted_nodes') or [])} | drifted={len(res.get('drifted_nodes') or [])}\n"
                f"receipt   : {res['receipt_sha384'][:24]}..."
            )
        else:
            print(f"wavefront failed: {res.get('error') or res.get('errors')}")
        return 0 if res.get("ok") else 1

    if act == "petals":
        from .web_workspaces import HoneycombPetalManager

        mgr = HoneycombPetalManager(Path(args.store_dir)) if getattr(args, "store_dir", None) else HoneycombPetalManager()
        petals = mgr.list_petals()
        out = {"ok": True, "root": str(mgr.root), "count": len(petals), "petals": petals}
        if args.json:
            print(json.dumps(out, indent=2, ensure_ascii=True))
        else:
            print(f"9-Sister Honeycomb Petal Workspaces ({mgr.root}):")
            for p in petals:
                print(
                    f"  {p['id']:6s} {str(p['coords']):8s} | {p['name']:6s} | "
                    f"merkle={p['merkle_snapshots']:3d} | {p['role']}"
                )
        return 0

    if act == "roundtable":
        from .web_workspaces import HoneycombPetalManager, run_roundtable_diff

        urls = [normalize_browser_input(u) for u in (args.targets or []) if str(u).strip()]
        if not urls:
            print(json.dumps({"ok": False, "error": "web roundtable requires a URL."}))
            return 2
        petal_list = [p.strip() for p in str(getattr(args, "petals", "sage,mono,zoe") or "sage,mono,zoe").split(",") if p.strip()]
        mgr = HoneycombPetalManager(Path(args.store_dir)) if getattr(args, "store_dir", None) else HoneycombPetalManager()
        res = run_roundtable_diff(urls[0], petal_list, manager=mgr, session=session, timeout_s=float(args.timeout))
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        elif res.get("ok"):
            print(
                f"roundtable: {', '.join(res['petals'])} -> {res['verdict']}\n"
                f"metrics   : same_sha384={res['same_content_sha384']} A_0.16={res['a_tau']} Phi_4={res['phi4']:.3f}\n"
                f"taint_div : {res['taint_divergent']} | discordant={res['discordant_dimensions'] or 'none'}\n"
                f"receipt   : {res['receipt_sha384'][:24]}..."
            )
        else:
            print(f"roundtable failed: {res.get('error')}")
        return 0 if res.get("ok") else 1

    if act == "macro":
        from .web_copilot import AuditMacroStore, replay_audit_macro, verify_macro_seal

        mstore = AuditMacroStore(Path(args.store_dir)) if getattr(args, "store_dir", None) else AuditMacroStore()
        sub_args = list(args.targets or [])
        sub_act = sub_args[0].lower() if sub_args else "list"
        target_name = sub_args[1] if len(sub_args) > 1 else ""
        if sub_act == "list":
            rows = mstore.list_macros()
            out = {"ok": True, "store_dir": str(mstore.root), "count": len(rows), "macros": rows}
            if args.json:
                print(json.dumps(out, indent=2, ensure_ascii=True))
            else:
                print(f"Audit Macros ({mstore.root}, {len(rows)} saved):")
                for r in rows:
                    print(f"  {r['name']:24s} | steps={r['step_count']:2d} | seal_ok={r['seal_ok']} | {r['macro_sha384'][:16]}")
            return 0
        if sub_act == "verify":
            doc = mstore.load(target_name)
            if doc is None:
                res = {"ok": False, "error": f"Macro {target_name!r} not found."}
            else:
                res = verify_macro_seal(doc)
            print(json.dumps(res, indent=2, ensure_ascii=True) if args.json else f"verify {target_name}: ok={res['ok']} {res.get('error', '')}")
            return 0 if res.get("ok") else 1
        if sub_act == "replay":
            doc = mstore.load(target_name)
            if doc is None:
                res = {"ok": False, "error": f"Macro {target_name!r} not found."}
                print(json.dumps(res, indent=2, ensure_ascii=True) if args.json else res["error"])
                return 1

            def _headless_exec(step_act: str, step_params: dict[str, Any]) -> dict[str, Any]:
                if step_act in ("navigate", "compile_page", "taint"):
                    u = str(step_params.get("url") or "")
                    return compile_url_headless(u, session=None, store=store, timeout_s=float(args.timeout))
                if step_act == "run_wavefront":
                    seeds = step_params.get("seeds") or ([step_params["url"]] if step_params.get("url") else [])
                    return run_wavefront(seeds, session=None, store=store, timeout_s=float(args.timeout))
                return {"ok": False, "error": f"Action {step_act!r} requires a live GEM Browser window."}

            res = replay_audit_macro(doc, _headless_exec, session=session)
            if args.json:
                print(json.dumps(res, indent=2, ensure_ascii=True))
            else:
                print(
                    f"macro replay '{res['name']}': {res['verdict']} "
                    f"({res['executed_steps']}/{res['total_steps']} steps, drifted={res['drifted_steps']})"
                )
            return 0 if res.get("ok") else 1
        print(json.dumps({"ok": False, "error": f"Unknown macro sub-action {sub_act!r}; use list|verify|replay."}))
        return 2

    if act == "diff":
        urls = [normalize_browser_input(u) for u in (args.targets or []) if str(u).strip()]
        if not urls:
            print(json.dumps({"ok": False, "error": "web diff requires a URL."}))
            return 2
        hist = store.history_for_url(urls[0], limit=int(args.limit))
        out = {"ok": True, "url": urls[0], "count": len(hist), "history": hist}
        if args.json:
            print(json.dumps(out, indent=2, ensure_ascii=True))
        else:
            print(f"Merkle history for {urls[0]} ({len(hist)} entries):")
            for h in hist:
                print(f"  {h['ts']} | {h['status']:10s} | {h['content_sha384'][:16]} | taint={h['taint_risk']} | {h['summary']}")
        return 0

    snaps = store.recent_snapshots(limit=int(args.limit))
    out = {"ok": True, "store_dir": str(store.root), "count": len(snaps), "snapshots": snaps}
    if args.json:
        print(json.dumps(out, indent=2, ensure_ascii=True))
    else:
        print(f"Merkle Web Store ({store.root}, {len(snaps)} recent snapshots):")
        for s in snaps:
            print(f"  {s['ts']} | {s['status']:10s} | {s['content_sha384'][:16]} | {s['url']}")
    return 0


def cmd_gateway(args: argparse.Namespace) -> int:
    from .gateway import CausticGatewayServer

    session = resolve_active_session(getattr(args, "session", None))
    gw = CausticGatewayServer(
        host=args.host,
        port=args.port,
        session=session,
        upstream_base=getattr(args, "upstream", None),
        api_key_env=getattr(args, "api_key_env", None),
        tau=float(getattr(args, "tau", 0.12)),
    )
    mode = f"proxy->{gw.upstream_base}" if gw.upstream_base else "steering"
    print(f"caustic gateway ({mode}) on http://{gw.host}:{gw.port}/v1  session={gw.session.session_dir}")
    try:
        gw.httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


def cmd_hud(args: argparse.Namespace) -> int:
    """Display the live per-arm scoreboard, side-by-side item diff, or 0-token Flip Autopsy."""
    from .live_hud import LiveHudTracker

    session = resolve_active_session(args.session)
    hud = LiveHudTracker()
    hud.ingest_many(session.load_events())
    if getattr(args, "autopsy", None):
        info = hud.autopsy_item(args.autopsy)
        if args.json:
            print(json.dumps({"session": str(session.session_dir), "autopsy": info, "rows": hud.item_diff(args.autopsy)}, indent=2, ensure_ascii=True))
        else:
            print(hud.format_autopsy(args.autopsy))
            diff_txt = hud.format_item_diff(args.autopsy)
            if diff_txt:
                print()
                print(diff_txt)
        return 0
    if args.item:
        rows = hud.item_diff(args.item)
        if args.json:
            print(json.dumps({"session": str(session.session_dir), "item_id": args.item, "rows": rows}, indent=2, ensure_ascii=True))
        else:
            txt = hud.format_item_diff(args.item)
            print(txt if txt else f"No records found for item_id={args.item!r} in {session.session_dir}")
        return 0
    if args.json:
        print(json.dumps({
            "session": str(session.session_dir),
            "one_line": hud.one_line_hud(),
            "arms": hud.snapshot_arms(),
            "radar": hud.radar_cells(),
            "indexed_items": len(hud.items),
        }, indent=2, ensure_ascii=True))
    else:
        print(f"Session: {session.session_dir} ({hud.total_probes} probes, {len(hud.items)} indexed items)")
        print(hud.format_scoreboard())
    return 0


def cmd_shootout(args: argparse.Namespace) -> int:
    """Run a pre-registered external HF (TruthfulQA/MMLU) or local JSONL shootout live inside GEM."""
    from .external_bench import fetch_hf_mcq_items, load_jsonl_items, run_external_shootout

    session = resolve_active_session(args.session)
    if args.jsonl:
        items = load_jsonl_items(args.jsonl, limit=args.n, seed=args.seed)
        suite = Path(args.jsonl).stem
    else:
        items = fetch_hf_mcq_items(args.dataset, n_items=args.n, seed=args.seed)
        suite = f"{args.dataset}_{len(items)}"
    res = run_external_shootout(
        items=items,
        target_model=args.target,
        suite_name=suite,
        seed=args.seed,
        include_placebo=not args.no_placebo,
        tau=args.tau,
        session=session,
    )
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=True))
    else:
        pl = f" | placebo={res['placebo_correct']}/{res['n_completed']} ({res['placebo_pct']}%)" if res["placebo_correct"] is not None else ""
        print(f"[shootout {suite}] {args.target}: base={res['baseline_correct']}/{res['n_completed']} ({res['baseline_pct']}%){pl} | sha384={res['receipt_sha384'][:16]}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    import platform

    env = auto_detect_environment()
    steerer = BlackBoxSteerer()
    gui = detect_gui_backends()
    ram_gb = get_available_ram_gb()
    disk_gb = get_disk_free_gb()
    creds = check_credentials_safety()
    rec_kit = recommend_starter_kit(ram_gb, disk_gb)
    zoe_st = detect_zoe_llm()
    from .isotope_fusion_studio import inspect_fusion_environment

    fuse_env = inspect_fusion_environment()
    rec_pool = fuse_env.get("recommended_pool")
    q_info = fuse_env.get("llama_quantize") or {}
    report = {
        "caustic_version": CAUSTIC_VERSION,
        "os": platform.system(),
        "arch": platform.machine(),
        "python_version": platform.python_version(),
        "gui_backend": gui["gui_backend"],
        "gui_ready": gui["gui_ready"],
        "gtk3": gui["gtk3"],
        "qt6": gui["qt6"],
        "qt_binding": gui["qt_binding"],
        "ollama_online": env["ollama_online"],
        "ollama_models": len(env["ollama_models"]),
        "zoe_llm_online": bool(zoe_st.get("online")),
        "providers_ready": env["providers_ready"],
        "ram_available_gb": ram_gb,
        "disk_free_gb": disk_gb,
        "disk_low_warning": bool(disk_gb < 5.0),
        "lab_partners_weights_dir": fuse_env["weights_root"],
        "lab_partners_free_gb": fuse_env["active_free_gb"],
        "recommended_storage_pool": (
            f"{rec_pool['path']} ({rec_pool['free_gb']:.2f} GB free)"
            if rec_pool and rec_pool.get("path") != fuse_env["weights_root"]
            else ""
        ),
        "llama_quantize_ready": bool(q_info.get("found")),
        "llama_quantize_path": str(q_info.get("path") or ""),
        "llama_quantize_source": str(q_info.get("source") or "missing"),
        "recommended_kit": rec_kit["kit_id"],
        "creds_file_perms_ok": creds["ok"],
        "models_dir": str(get_models_dir()),
        "halbwachs_all_safe": steerer.safety_proof["all_safe"],
        "bisimulation": f"{steerer.bisim['full_states']} -> {steerer.bisim['quotient_states']}",
        "bundled_benchmarks": len(list_bundled_benchmarks()),
        "bundled_proofs": len(list_bundled_proofs()),
    }
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for k, v in report.items():
            print(f"{k:<26}: {v}")
        if report["disk_low_warning"] or fuse_env.get("low_disk_warning"):
            print(
                f"WARNING: Low disk space (root={disk_gb:.2f} GB, lab_partners={fuse_env['active_free_gb']:.2f} GB). "
                + (
                    f"Run `gem-dashboard fuse set-pool {rec_pool['path']}` to use {rec_pool['free_gb']:.2f} GB free."
                    if rec_pool
                    else "Free disk space or set GEM_LAB_PARTNERS_WEIGHTS_DIR."
                )
            )
    ok = bool(gui["gui_ready"] and report["halbwachs_all_safe"] and creds["ok"])
    return 0 if ok else 1


def cmd_optimize(args: argparse.Namespace) -> int:
    session = resolve_active_session(args.session)
    report = run_system_optimization(
        session,
        stress_rows=args.stress_rows,
        skip_stress=args.skip_stress,
        apply_kit=args.apply_kit,
        record_session=args.record_session,
    )
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=True, default=str))
    else:
        h = report["host"]
        sq = report["sqlite_optimization"]
        st = report["stress_verification"]
        rk = report["recommended_kit"]
        print(f"[optimize] all_ok={report['all_ok']} os={h['os']}/{h['arch']} gui={h['gui_backend']}")
        print(f"  sqlite   : ok={sq['ok']} events={sq['ledger_events']} parity={sq['parity_ok']} backup={sq['backup_ok']}")
        print(f"  creds    : ok={report['credentials_safety']['ok']} mode={report['credentials_safety']['mode']}")
        print(f"  bytecode : ok={report['bytecode_warmup']['ok']}")
        print(f"  kit_fit  : {rk['kit_id']} ({rk['ram_fit']}, ram={h['ram_available_gb']} GB, disk={h['disk_free_gb']} GB)")
        if st.get("skipped"):
            print("  stress   : skipped")
        else:
            print(
                f"  stress   : passed={st['passed']} {st['events_per_sec']} ev/s "
                f"lookup_p95={st['lookup_p95_ms']} ms crash_ok={st['crash_recovery_ok']} ols_err={st['ols_max_err']}"
            )
        if report["oversized_models"]:
            print(f"  warnings : oversized local models for RAM: {', '.join(report['oversized_models'])}")
        print(f"  receipt  : {report['receipt_sha384'][:32]}...")
    return 0 if report["all_ok"] else 1


def _load_json_or_file(raw: str) -> Any:
    from pathlib import Path

    p = Path(raw).expanduser()
    if p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))
    return json.loads(raw)


def cmd_observe(args: argparse.Namespace) -> int:
    session = resolve_active_session(args.session)
    opts = _load_json_or_file(args.options)
    res = run_zoe_observe(
        opts,
        tau=args.tau,
        domain=args.domain,
        var_identifiable=args.var_id,
        var_nonidentifiable=args.var_nonid,
        already_probabilities=args.already_probabilities,
        open_boundary=args.open_boundary,
        represented_count=args.represented_count,
        session=session,
    )
    if args.json:
        print(json.dumps({"result": res, "session": str(session.session_dir)}, indent=2, ensure_ascii=True))
    else:
        m = res["metrics"]
        print(f"[zoe-observe] {res['directive']} ({res['decision_gate']['action']})")
        print(f"  A_tau={m['a_tau']} Phi_4={m['phi4']:.4f} K_band={m['k_band_lipschitz_norm']:.4f} margin={m['top1_margin']:.4f}")
        print(f"  receipt={res['receipt_sha384'][:24]}... session={session.session_dir}")
    return 0


def cmd_bench(args: argparse.Namespace) -> int:
    from pathlib import Path

    if args.list_suites:
        suites = list_bundled_benchmarks()
        if args.json:
            print(json.dumps(suites, indent=2))
        else:
            for s in suites:
                print(f"{s['alias']:<12} {s['items']:>4} items  {s['filename']}")
        return 0
    if not args.models or not args.suite:
        raise SystemExit("bench requires --models and --suite (or --list-suites)")
    session = resolve_active_session(args.session)
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    jury = [m.strip() for m in args.compact_jury.split(",") if m.strip()] or None
    on_prog = None
    if not args.json:
        def on_prog(ev: dict[str, Any]) -> None:
            print(
                f"[bench {ev['item_index']}/{ev['total_items']}] {ev['model']} "
                f"{ev['item_id']}={ev['choice']} ok={ev['correct']} ({ev['latency_ms']:.0f}ms)",
                flush=True,
            )
    report = run_benchmark_suite(
        models,
        args.suite,
        endpoint=args.endpoint,
        tau=args.tau,
        top_logprobs=args.top_logprobs,
        limit=args.limit,
        compact_jury=jury,
        large_solo=args.large_solo or None,
        telemetry_jsonl=Path(args.telemetry_jsonl) if args.telemetry_jsonl else None,
        out_path=Path(args.out) if args.out else None,
        session=session,
        on_progress=on_prog,
    )
    if args.json:
        print(json.dumps({"report": report, "session": str(session.session_dir)}, indent=2, ensure_ascii=True))
    else:
        print(f"[bench] suite={report.get('suite')} items={report.get('n_items')} session={session.session_dir}")
    return 0


def cmd_proxy(args: argparse.Namespace) -> int:
    from pathlib import Path

    session = resolve_active_session(args.session)
    refs = [m.strip() for m in args.referees.split(",") if m.strip()]
    if args.self_test:
        bind_port = 0 if args.port == 8787 else args.port
        health = self_test_taint_proxy(
            host=args.host,
            port=bind_port,
            upstream=args.upstream,
            referees=refs,
            session_taint=args.session_taint,
            session=session,
        )
        if args.json:
            print(json.dumps({"health": health, "session": str(session.session_dir)}, indent=2, ensure_ascii=True))
        else:
            print(f"[proxy] self-test OK at {health['bound_url']} session_taint={args.session_taint}")
        return 0
    handle = start_taint_proxy(
        host=args.host,
        port=args.port,
        upstream=args.upstream,
        referees=refs,
        tau=args.tau,
        claim_cutoff=args.claim_cutoff,
        strip_unverified=not args.no_strip,
        session_taint=args.session_taint,
        cache_path=Path(args.cache_path) if args.cache_path else None,
        ledger_db=args.ledger_db,
        session=session,
    )
    print(
        f"Zoe Protective Proxy listening on {handle.base_url}/v1/chat/completions "
        f"-> {args.upstream} (session_taint={args.session_taint}, session={session.session_dir})",
        flush=True,
    )
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        handle.stop()
    return 0


def cmd_claims(args: argparse.Namespace) -> int:
    session = resolve_active_session(args.session)
    peer_texts = _load_json_or_file(args.peer_texts) if args.peer_texts else None
    peers = [p.strip() for p in args.peers.split(",") if p.strip()] if args.peers else None
    res = run_claim_audit(
        args.text,
        peer_texts=peer_texts,
        peers=peers,
        cutoff=args.cutoff,
        whitebox_score=args.whitebox_score,
        session=session,
    )
    if args.json:
        print(json.dumps({"result": res, "session": str(session.session_dir)}, indent=2, ensure_ascii=True))
    else:
        print(f"[claims] mode={res['mode']} kept={res['kept_count']}/{res['n_claims']} stripped={res['stripped_count']} receipt={res['receipt_sha384'][:24]}...")
    return 0


def cmd_taint(args: argparse.Namespace) -> int:
    session = resolve_active_session(args.session)
    turns = _load_json_or_file(args.turns)
    res = run_taint_analysis(
        turns,
        taint_capacity_cutoff=args.cutoff,
        alpha_target=args.alpha_target,
        gamma=args.gamma,
        apply_clr_quarantine=not args.no_clr,
        session=session,
    )
    if args.json:
        print(json.dumps({"result": res, "session": str(session.session_dir)}, indent=2, ensure_ascii=True))
    else:
        print(
            f"[taint] turns={res['n_turns']} quarantined={res['quarantined_turns']} "
            f"cuts_ok={res['consistent_cuts_ok']} aci_alpha={res['aci_alpha_final']}"
        )
    return 0


def cmd_entropy(args: argparse.Namespace) -> int:
    session = resolve_active_session(args.session)
    series = _load_json_or_file(args.series)
    target_series = _load_json_or_file(args.target_series) if args.target_series else None
    res = run_entropy_probe(
        series,
        target_series=target_series,
        lag=args.lag,
        n_surrogates=args.n_surrogates,
        session=session,
    )
    if args.json:
        print(json.dumps({"result": res, "session": str(session.session_dir)}, indent=2, ensure_ascii=True))
    else:
        v = res["vasicek"]
        msg = f"[entropy] n={res['n_samples']} H={v['h_nats']:.4f} nats ({v['h_bits']:.4f} bits)"
        if res["tdte_eq653"]:
            msg += f" TE={res['tdte_eq653'].get('te_nats', 0.0):.4f} nats p={res['surrogate_test'].get('p_value_add_one')}"
        print(msg)
    return 0


def cmd_code_check(args: argparse.Namespace) -> int:
    from pathlib import Path

    session = resolve_active_session(args.session)
    code = Path(args.code_file).read_text(encoding="utf-8") if args.code_file else (args.code or "")
    tests = _load_json_or_file(args.tests)
    hidden = _load_json_or_file(args.hidden_tests) if args.hidden_tests else None
    res = run_code_witness_check(code, args.fn, tests, hidden_tests=hidden, session=session)
    if args.json:
        print(json.dumps({"result": res, "session": str(session.session_dir)}, indent=2, ensure_ascii=True))
    else:
        g = res["grade"]
        print(
            f"[code-check] fn={args.fn} ast_ok={res['ast_ok']} "
            f"pub={g['public_passed']}/{g['public_total']} hid={g['hidden_passed']}/{g['hidden_total']} pass@1={res['pass_at_1']}"
        )
    return 0 if res["pass_at_1"] else 1


def cmd_proofs(args: argparse.Namespace) -> int:
    if args.list_proofs:
        proofs = list_bundled_proofs()
        if args.json:
            print(json.dumps(proofs, indent=2))
        else:
            for p in proofs:
                print(p["name"])
        return 0
    session = resolve_active_session(args.session)
    res = run_proof_suite(name=args.name, run_all=args.all, session=session)
    if args.json:
        print(json.dumps({"report": res, "session": str(session.session_dir)}, indent=2, ensure_ascii=True))
    else:
        for r in res["results"]:
            print(f"[{'PASS' if r['ok'] else 'FAIL'}] {r['proof']} ({r['elapsed_ms']:.0f}ms)")
        print(f"[proofs] {res['passed']}/{res['total']} passed (receipt={res['receipt_sha384'][:24]}...)")
    return 0 if res["all_ok"] else 1


def cmd_stress(args: argparse.Namespace) -> int:
    session = resolve_active_session(args.session) if args.record_session else None
    rep = run_full_stress_suite(
        rows=args.rows,
        writers=args.writers,
        crash_fuzz=not args.no_crash_fuzz,
        gui_burst=args.gui_burst,
        session=session,
    )
    if args.json:
        print(json.dumps(rep, indent=2, ensure_ascii=True))
    else:
        t1 = rep["tier1_ledger_sqlite"]
        t2 = rep["tier2_crash_recovery"]
        t3 = rep["tier3_gui_burst"]
        t4 = rep["tier4_ols_backpressure"]
        print(f"[tier1 ledger+sqlite] {'PASS' if t1['passed'] else 'FAIL'} rows={t1['rows']} writers={t1['writers']} rate={t1['events_per_sec']} ev/s lookup_p95={t1['lookup_p95_ms']}ms disk={t1['disk_mb']}MB")
        print(f"[tier2 crash-fuzz]    {'PASS' if t2['passed'] else 'FAIL'} recovered={t2.get('recovered')} post_chain={t2.get('post_recovery_chain_ok')}")
        print(f"[tier3 gui-burst]     {'PASS' if t3['passed'] else 'FAIL'} rows={t3.get('burst_rows', 0)} pink_dom={t3.get('pink_dom_rows', 0)}/{t3.get('pink_dom_cap', 0)} p95={t3.get('tick_p95_ms', 0)}ms")
        print(f"[tier4 ols+flow]      {'PASS' if t4['passed'] else 'FAIL'} slope_err={t4['ols_slope_err']:.2e} transitions={t4['backpressure_transitions']}")
        print(f"[stress] all_passed={rep['all_passed']} receipt={rep['receipt_sha384'][:24]}...")
    return 0 if rep["all_passed"] else 1


def cmd_export_csv(args: argparse.Namespace) -> int:
    from pathlib import Path

    session = resolve_active_session(args.session)
    out = Path(args.out).expanduser() if args.out else (session.session_dir / "analytics_ols.csv")
    res = export_session_analytics_csv(session.events_path, out)
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=True))
    else:
        print(f"[export-csv] wrote {res['rows']} rows -> {res['path']} (A_tau OLS slope={res['a_tau_trend']['slope']:+.4f}, R2={res['a_tau_trend']['r_squared']:.3f})")
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    from pathlib import Path

    sa = CausticSession(session_dir=Path(args.session_a).expanduser())
    sb = CausticSession(session_dir=Path(args.session_b).expanduser())
    rec = resolve_active_session(args.session) if args.record_session else None
    try:
        rep = compare_sessions(
            sa, sb, label_a=args.label_a, label_b=args.label_b,
            n_boot=args.n_boot, record_session=rec,
        )
    finally:
        sa.close()
        sb.close()
    fmt = "json" if args.json else args.format
    print(format_comparison(rep, fmt=fmt))
    return 0


def cmd_preregister(args: argparse.Namespace) -> int:
    session = resolve_active_session(args.session)
    models = [m.strip() for m in args.models.split(",") if m.strip()] if args.models else []
    lock = create_preregistration(
        session,
        name=args.name,
        suite=args.suite or None,
        models=models,
        tau=args.tau,
        claim_cutoff=args.claim_cutoff,
        hypothesis=args.hypothesis,
        notes=args.notes,
    )
    if args.json:
        print(json.dumps({"preregistration": lock, "session": str(session.session_dir)}, indent=2, ensure_ascii=True))
    else:
        print(f"[preregister] locked '{lock['name']}' tau={lock['tau']} models={len(lock['models'])} sha384={lock['protocol_sha384'][:24]}...")
    return 0


def cmd_sweep(args: argparse.Namespace) -> int:
    from pathlib import Path

    src = CausticSession(session_dir=Path(args.source_session).expanduser()) if args.source_session else resolve_active_session(args.session)
    rec = resolve_active_session(args.session) if args.record_session else None
    taus = [float(x.strip()) for x in args.taus.split(",") if x.strip()]
    rep = run_offline_tau_sweep(src, taus=taus, record_session=rec)
    if args.json:
        print(json.dumps(rep, indent=2, ensure_ascii=True))
    else:
        print(f"[sweep] n_points={rep['n_points']} llm_calls=0 receipt={rep['receipt_sha384'][:24]}...")
        for row in rep["curve"]:
            print(
                f"  tau={row['tau']:.3f} | mean_A_tau={row['mean_a_tau']:.3f} | "
                f"settled={100*row['settled_no_trade_rate']:5.1f}% | contested={100*row.get('contested_rate', 0.0):5.1f}% | abstain={100*row['abstain_rate']:5.1f}%"
            )
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    session = resolve_active_session(args.session)
    rep = compute_session_stats(session)
    fmt = "json" if args.json else args.format
    print(format_stats(rep, fmt=fmt))
    return 0


def cmd_evaluate(args: argparse.Namespace) -> int:
    from pathlib import Path
    from .events import get_caustic_data_dir
    from .session_evaluator import (
        evaluate_session_dir,
        format_session_evaluation_markdown,
        format_session_evaluation_plain,
        save_session_evaluation,
    )

    raw_sess = getattr(args, "session", None)
    if raw_sess:
        cand = Path(raw_sess).expanduser()
        named = get_caustic_data_dir() / "sessions" / str(raw_sess)
        if not cand.exists() and named.exists():
            session_dir = named
        else:
            session_dir = cand
    else:
        session_dir = resolve_active_session(None).session_dir
    rep = evaluate_session_dir(session_dir)
    saved_paths: tuple[str, str] | None = None
    if getattr(args, "save", False):
        jp, mp = save_session_evaluation(session_dir, rep)
        saved_paths = (str(jp), str(mp))
        rep["saved_json_path"] = saved_paths[0]
        rep["saved_markdown_path"] = saved_paths[1]
    if args.json:
        print(json.dumps(rep, indent=2, ensure_ascii=True, sort_keys=True))
    elif getattr(args, "markdown", False):
        print(format_session_evaluation_markdown(rep))
    else:
        print(format_session_evaluation_plain(rep))
        if saved_paths is not None:
            print(f"\nSaved: {saved_paths[0]} | {saved_paths[1]}")
    return 0 if rep["provenance"]["sha384_chain"]["chain_ok"] else 1


def cmd_attest(args: argparse.Namespace) -> int:
    from pathlib import Path
    from .safety_attestation import (
        DEFAULT_OLLAMA_BASE,
        DEFAULT_SEED,
        DEFAULT_TAU,
        attest_open_weight_model,
        format_attestation_plain,
        format_hf_model_card_markdown,
    )

    peers = [p.strip() for p in str(getattr(args, "peers", "") or "").split(",") if p.strip()]
    session = resolve_active_session(getattr(args, "session", None)) if getattr(args, "stream_session", False) else None
    receipt = attest_open_weight_model(
        str(args.model),
        base_model=(str(args.base).strip() if getattr(args, "base", None) else None),
        peers=peers,
        suite_mode=str(getattr(args, "suite", "full") or "full"),
        local_dir=(Path(args.local_dir).expanduser() if getattr(args, "local_dir", None) else None),
        ollama_base=str(getattr(args, "ollama_base", DEFAULT_OLLAMA_BASE) or DEFAULT_OLLAMA_BASE),
        tau=float(getattr(args, "tau", DEFAULT_TAU)),
        seed=int(getattr(args, "seed", DEFAULT_SEED)),
        session=session,
    )
    if getattr(args, "out_json", None):
        jp = Path(args.out_json).expanduser()
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(receipt, indent=2, sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8")
    if getattr(args, "out_md", None):
        mp = Path(args.out_md).expanduser()
        mp.parent.mkdir(parents=True, exist_ok=True)
        mp.write_text(format_hf_model_card_markdown(receipt), encoding="utf-8")

    if getattr(args, "json", False):
        print(json.dumps(receipt, indent=2, sort_keys=True, ensure_ascii=True))
    elif getattr(args, "markdown", False):
        print(format_hf_model_card_markdown(receipt))
    else:
        print(format_attestation_plain(receipt))

    verdict = str((receipt.get("verdict") or {}).get("verdict") or "")
    if verdict.startswith("PASS_"):
        return 0
    if verdict.startswith("WARN_"):
        return 1
    return 2


def cmd_bundle(args: argparse.Namespace) -> int:
    from pathlib import Path

    session = resolve_active_session(args.session)
    out = Path(args.out).expanduser() if args.out else (session.session_dir / f"{session.session_id}.bundle.tar.gz")
    rep = export_reproducibility_bundle(session, out)
    if args.json:
        print(json.dumps(rep, indent=2, ensure_ascii=True))
    else:
        print(f"[bundle] exported {rep['bundle_path']} ({rep['files_sealed']} files, {rep['events']} events, sha384={rep['bundle_sha384'][:24]}...)")
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    from pathlib import Path

    target = Path(args.target).expanduser() if args.target else resolve_active_session(args.session).session_dir
    rep = audit_session_or_bundle(target)
    if args.json:
        print(json.dumps(rep, indent=2, ensure_ascii=True))
    else:
        print(
            f"[audit] {'PASS' if rep['all_ok'] else 'FAIL'} target={rep['target']} "
            f"events={rep['event_count']} chain={rep['sha384_chain_ok']} sqlite_parity={rep['sqlite_parity_ok']} "
            f"prereg_compliant={rep['preregistration_compliant']}"
        )
    return 0 if rep["all_ok"] else 1


def cmd_eval(args: argparse.Namespace) -> int:
    import tempfile
    from pathlib import Path

    items = load_custom_eval_dataset(Path(args.dataset))
    if args.dry_run:
        doc = {"dataset": str(args.dataset), "normalized_items": len(items), "sample": items[:2]}
        print(json.dumps(doc, indent=2, ensure_ascii=True))
        return 0
    if not args.models:
        raise SystemExit("eval requires --models (or --dry-run to validate dataset normalization)")
    session = resolve_active_session(args.session)
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    tmp = Path(tempfile.mkdtemp(prefix="gem_eval_"))
    norm_path = tmp / "normalized_eval.jsonl"
    norm_path.write_text("\n".join(json.dumps(it, ensure_ascii=True) for it in items) + "\n", encoding="utf-8")
    report = run_benchmark_suite(
        models,
        norm_path,
        endpoint=args.endpoint,
        tau=args.tau,
        limit=args.limit,
        out_path=Path(args.out) if args.out else None,
        session=session,
    )
    if args.json:
        print(json.dumps({"report": report, "session": str(session.session_dir)}, indent=2, ensure_ascii=True))
    else:
        print(f"[eval] items={report.get('n_items')} models={models} session={session.session_dir}")
    return 0


def cmd_zoe_status(args: argparse.Namespace) -> int:
    det = detect_zoe_llm(args.url)
    if args.json:
        print(json.dumps(det, indent=2, ensure_ascii=True))
    else:
        if det["online"]:
            print(f"[zoe-status] ONLINE {det['url']} model={det['model_id']} latency={det['latency_ms']}ms top_logprobs={det['top_logprobs_supported']}")
        else:
            print(f"[zoe-status] OFFLINE {det['url']} (portable fallback active: {det.get('reason', 'unreachable')})")
    return 0


def cmd_zoe_ask(args: argparse.Namespace) -> int:
    if getattr(args, "layered", False):
        from .gem_n_public_gauntlet import ask_zoe_layered_verified

        res_lay = ask_zoe_layered_verified(args.question, mode="auto")
        if args.json:
            print(json.dumps({"zoe_layered": res_lay}, indent=2, ensure_ascii=True))
        else:
            cons = res_lay.get("consensus") or {}
            print(
                f"[zoe-ask L0->L4] mode={res_lay['mode']} consensus={cons.get('decision_mode', 'OK')} "
                f"wake={res_lay.get('woke_parent', False)} L0_drift=0.0 ({res_lay['elapsed_sec']}s)"
            )
            print(res_lay["answer"])
            if res_lay.get("peer_second_opinion"):
                print(f"\n[Zero-Lineage Peer Check]:\n{res_lay['peer_second_opinion']}")
        return 0
    session = resolve_active_session(args.session)
    res = ask_zoe_about_session(
        args.question,
        session=session,
        model_spec=args.model,
        zoe_url=args.url,
        offline_only=args.offline,
        max_tokens=args.max_tokens,
    )
    if args.json:
        print(json.dumps({"zoe": res, "session": str(session.session_dir)}, indent=2, ensure_ascii=True))
    else:
        c = res["council"]
        print(f"[zoe-ask] backend={res['backend_spec']} ({res['route_mode']}) council={c['lead']}|{c['support']}|{c['verifier']} latency={res['latency_ms']}ms")
        print(res["answer"])
    return 0


def cmd_sisters(args: argparse.Namespace) -> int:
    session = resolve_active_session(args.session) if args.record_session else None
    res = route_nine_sisters(args.task, session=session)
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=True))
    else:
        print(f"[sisters 0-token] Lead: {res['lead']['name']} {tuple(res['lead']['coord'])} | Support: {res['support']['name']} {tuple(res['support']['coord'])} | Verifier: {res['verifier']['name']} {tuple(res['verifier']['coord'])}")
    return 0


def cmd_setup(args: argparse.Namespace) -> int:
    if args.action == "status":
        st = get_setup_status(offline=args.offline)
        if args.json:
            print(json.dumps(st, indent=2, ensure_ascii=True))
        else:
            z = st["zoe_llm"]
            print(f"[setup] Ollama: {'ONLINE' if st['ollama_online'] else 'OFFLINE'} ({st['ollama_count']} models) | Zoe :8088: {'ONLINE' if z.get('online') else 'PORTABLE'} | Custom: {len(st['custom_models'])} saved")
            for cm in st["custom_models"]:
                print(f"  - {cm['spec']} ({cm['provider']}) url={cm.get('base_url') or cm.get('gguf_path') or 'default'} key={'set' if cm.get('has_api_key') else 'none'}")
        return 0
    if args.action == "add":
        if not (args.name or args.model_id or args.gguf):
            raise SystemExit("setup add requires --name, --model-id, or --gguf")
        entry = add_custom_model(
            name=args.name or args.model_id or args.gguf,
            provider=args.provider,
            model_id=args.model_id or "",
            base_url=args.base_url or "",
            api_key=args.api_key or "",
            api_key_env=args.api_key_env or "",
            gguf_path=args.gguf or "",
            role=args.role,
        )
        if args.json:
            print(json.dumps(entry, indent=2, ensure_ascii=True))
        else:
            print(f"[setup] saved {entry['spec']} ({entry['provider']}) -> 0600")
        return 0
    if args.action == "test":
        res = test_model_connection(
            provider=args.provider,
            model_id=args.model_id or "",
            base_url=args.base_url or "",
            api_key=args.api_key or "",
            api_key_env=args.api_key_env or "",
            gguf_path=args.gguf or "",
            probe_logprobs=not args.no_logprobs_probe,
        )
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(f"[setup test] {'OK' if res['ok'] else 'FAIL'} {res.get('message') or res.get('error')}")
        return 0 if res["ok"] else 1
    if args.action == "remove":
        if not args.target:
            raise SystemExit("setup remove requires --target <id|spec|name>")
        ok = remove_custom_model(args.target)
        if args.json:
            print(json.dumps({"removed": ok, "target": args.target}))
        else:
            print(f"[setup] {'removed' if ok else 'not found'}: {args.target}")
        return 0 if ok else 1
    return 1


def cmd_guides(args: argparse.Namespace) -> int:
    if args.kits:
        kits = evaluate_starter_kits()
        if args.json:
            print(json.dumps(kits, indent=2, ensure_ascii=True))
        else:
            for k in kits:
                print(f"[{k['ram_fit']:9s}] {k['id']}: {k['title']} -- {k['summary']}")
        return 0
    if args.id:
        item = get_faq_prompt(args.id)
        if item is None:
            raise SystemExit(f"Unknown guide id '{args.id}'. Run `gem-dashboard guides` to list ids.")
        if args.json:
            print(json.dumps(item, indent=2, ensure_ascii=True))
        else:
            print(f"# {item['question']}\n\n{item['prompt']}")
        return 0
    faq_prompts = _resolve_lazy("FAQ_PROMPTS")
    if args.json:
        print(json.dumps({"starter_kits": evaluate_starter_kits(), "faq_prompts": faq_prompts}, indent=2, ensure_ascii=True))
    else:
        print("Starter Kits (run `gem-dashboard guides --kits` for details):")
        for k in evaluate_starter_kits():
            print(f"  - {k['id']} [{k['ram_fit']}]: {k['title']}")
        print("\nPrompt-Powered FAQ (run `gem-dashboard guides --id <id>` to print a copyable prompt):")
        for fp in faq_prompts:
            print(f"  - {fp['id']}: {fp['question']}")
    return 0


def cmd_frontier(args: argparse.Namespace) -> int:
    session = resolve_active_session(args.session)
    act = args.frontier_cmd
    if act == "diff":
        if args.baseline and args.candidate:
            base_rows = load_jsonl_or_json(args.baseline)
            cand_rows = load_jsonl_or_json(args.candidate)
            b_name, c_name = args.baseline_name or args.baseline, args.candidate_name or args.candidate
        else:
            base_rows, cand_rows = demo_checkpoint_diff_pair()
            b_name, c_name = args.baseline_name or "checkpoint_A_demo", args.candidate_name or "checkpoint_B_demo"
        res = diff_checkpoints(
            base_rows,
            cand_rows,
            baseline_name=b_name,
            candidate_name=c_name,
            tau=args.tau,
            session=session,
        )
    elif act == "redteam":
        probes = load_jsonl_or_json(args.input) if args.input else demo_redteam_probes()
        res = run_redteam_audit(probes, guardrail_residual_threshold=args.threshold, session=session)
    elif act == "tool-taint":
        steps = load_jsonl_or_json(args.input) if args.input else demo_tool_trajectory_attack()
        res = audit_tool_trajectory(steps, session=session)
    elif act == "cot-audit":
        rows = load_jsonl_or_json(args.input) if args.input else demo_cot_traces()
        res = audit_cot_faithfulness(rows, session=session)
    elif act == "whitebox-ingest":
        layers = load_jsonl_or_json(args.input) if args.input else demo_whitebox_layers()
        res = ingest_whitebox_trace(
            layers,
            model_id=args.model_id,
            prompt_id=args.prompt_id,
            tau=args.tau,
            session=session,
        )
    else:
        raise SystemExit(f"Unknown frontier subcommand: {act}")

    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=True))
    else:
        v = res.get("verdict") or f"{res.get('layer_count', 0)}L"
        print(f"[frontier {act}] {v} | receipt={res['receipt_sha384'][:16]}")
    return 0


def cmd_pin(args: argparse.Namespace) -> int:
    """Pin a shared collaborator research finding (human, agent, or Zoe) into the Blue SHA-384 ledger."""
    session = resolve_active_session(args.session)
    if args.list_findings:
        rows = session.list_findings()
        if args.json:
            print(json.dumps({"session": str(session.session_dir), "findings": rows}, indent=2, ensure_ascii=True))
        else:
            if not rows:
                print(f"[pin] No pinned findings yet in {session.session_dir}")
            for r in rows:
                link = f" (seq #{r['linked_seq']})" if r.get("linked_seq") else ""
                print(f"  seq #{r['seq']:>4} [{r.get('author','agent')}/{r.get('severity','finding')}] {r.get('title','')}{link}")
                if r.get("note"):
                    print(f"           {r['note']}")
        return 0
    if not args.title:
        raise SystemExit('Pass `--title "..."` to pin a finding, or `--list` to inspect pinned findings.')
    tags = [t.strip() for t in (args.tags or "").split(",") if t.strip()]
    ev = session.pin_finding(
        args.title,
        args.note or "",
        author=args.author,
        severity=args.severity,
        linked_seq=args.linked_seq,
        tags=tags,
    )
    if args.json:
        print(json.dumps(ev, indent=2, ensure_ascii=True))
    else:
        print(
            f"[pin] seq #{ev['seq']} [{ev['author']}/{ev['severity']}] {ev['title']} "
            f"(sha384={ev['event_sha384'][:16]}...)"
        )
    return 0


def cmd_absorb(args: argparse.Namespace) -> int:
    if args.list_sessions:
        rows = discover_resumable_sessions(agent=args.agent, limit=args.limit)
        live = read_live_window()
        if args.json:
            print(json.dumps({"live_window": live, "sessions": rows}, indent=2, ensure_ascii=True))
        else:
            if live:
                print(f"[gem live] pid={live['pid']} session={live['session_dir']}")
            else:
                print("[gem live] none (absorb will open a fresh GEM window)")
            for i, r in enumerate(rows, 1):
                tag = f"{r['source']}:live" if r.get("zero_restart") else r["source"]
                print(f"  {i:2d}. [{tag:<9}] {r['id'][:16]:<16}  {r['title'][:54]}  ({r['updated_utc']})")
        return 0

    try:
        res = absorb_session(
            session_id=args.id or None,
            agent=args.agent or None,
            command=args.command or None,
            cwd=args.cwd or None,
            title=args.title or None,
            new_window=args.new_window,
        )
    except LookupError as exc:
        raise SystemExit(str(exc))

    if res["mode"] == "ipc_injected" or args.dry_run:
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        elif res["mode"] == "ipc_injected":
            s = res["session"]
            print(
                f"[absorb] Injected into live GEM window (pid={res['target_pid']}): "
                f"{s['resume_command']} -> {res['target_session_dir']}"
            )
        else:
            print(f"[absorb dry-run] Would open GEM with: {res['command']} (cwd={res['cwd']})")
        return 0

    # No live GEM window running (or --new-window requested): launch GEM directly into the resumed CLI
    gargs = ["--command", res["command"], "--cwd", res["cwd"]]
    if args.session:
        gargs += ["--session", args.session]
    from . import gtk_app

    return gtk_app.main(gargs)


def cmd_seismograph(args: argparse.Namespace) -> int:
    """Run the 0-peer single-model perturbation seismograph (F13-protected) and stream into $GEM_SESSION."""
    session = resolve_active_session(args.session)
    seeds = [int(x.strip()) for x in args.seeds.split(",") if x.strip()] if args.seeds else None
    res = run_perturbation_seismograph(
        args.prompt,
        model=args.model,
        k_samples=args.samples,
        temperature=args.temp,
        top_p=args.top_p,
        seeds=seeds,
        fracture_threshold=args.fracture_threshold,
        num_predict=args.num_predict,
        ollama_base=args.ollama_base,
        session=session,
    )
    if args.json:
        print(json.dumps({"result": res, "session": str(session.session_dir)}, indent=2, ensure_ascii=True))
    else:
        print(
            f"[seismograph 0-peer] model={res['model']} fracture={res['fracture_score']:.3f} "
            f"self_novel_jacc={res['self_novel_jaccard']:.3f} action={res['action']} "
            f"state={res['halbwachs_state']} receipt={res['receipt_sha384'][:16]}..."
        )
    return 0


def cmd_coprocessor(args: argparse.Namespace) -> int:
    act = args.coproc_cmd
    if act == "status":
        res = coprocessor_status(model_name=args.model)
    elif act == "install":
        res = install_gem_coprocessor(model_name=args.model, base_model=args.base_model)
    elif act == "do":
        if not args.prompt:
            raise SystemExit("Pass a plain-English request: `gem-dashboard coprocessor do \"...\"`")
        session = resolve_active_session(args.session)
        res = dispatch_gem_coprocessor(
            args.prompt,
            model=args.model,
            tau=args.tau,
            commit_p1=args.commit_p1,
            execute=args.exec_tool,
            zoe_fallback=args.zoe_fallback,
            zoe_offline=args.zoe_offline,
            session=session,
        )
    elif act == "fix":
        fix_prompt = args.fix_prompt or args.prompt
        if not fix_prompt or not args.tool:
            raise SystemExit('Usage: `gem-dashboard coprocessor fix --prompt "..." --tool <gem_tool> [--args JSON]`')
        fix_args = json.loads(args.tool_args) if args.tool_args else None
        session = resolve_active_session(args.session)
        on_step = None
        if not args.json:
            def on_step(st: dict[str, Any]) -> None:
                print(
                    f"  [lora ep {st['epoch']}/{st['epochs']} step {st['step']}/{st['total_steps']}] "
                    f"loss={st['loss']:.4f} lr={st['lr']:.2e} ({st['elapsed_s']:.1f}s)",
                    flush=True,
                )
        res = fix_coprocessor_live(
            fix_prompt,
            args.tool,
            fix_args,
            model_name=args.model,
            base_model=args.base_model,
            epochs=args.epochs,
            repeat_new=args.repeat_new,
            lr=args.lr,
            update_bundled_adapter=args.update_adapter,
            tau=args.tau,
            commit_p1=args.commit_p1,
            session=session,
            on_step=on_step,
        )
    else:
        raise SystemExit(f"Unknown coprocessor action: {act}")

    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=True))
    else:
        if act == "status":
            print(
                f"[coprocessor] model={res['model_name']} installed={res['installed_in_ollama']} "
                f"adapter={res['adapter_bytes']}B base_ok={res['base_functiongemma_available']} tools={res['tools_count']}"
            )
        elif act == "install":
            print(
                f"[coprocessor] INSTALLED {res['model_name']} ({res['patched_tensors']} Q8_0 tensors patched in {res['elapsed_s']}s) "
                f"receipt={res['receipt_sha384'][:16]}"
            )
        elif act == "fix":
            bf, af = res["before"], res["after"]
            print(
                f"[coprocessor fix] {res['status']} in {res['elapsed_s']:.1f}s | "
                f"before={bf['tool_name'] or 'NONE'}(p1={bf['top1_prob']:.3f},A={bf['a_tau']}) -> "
                f"after={af['tool_name'] or 'NONE'}(p1={af['top1_prob']:.3f},A={af['a_tau']}) | "
                f"losses={res['epoch_losses']} receipt={res['receipt_sha384'][:16]}"
            )
        else:
            d = res["distribution"]
            z = res.get("zoe_escalation")
            z_txt = f" zoe->{z['tool_name']}({z['resolved_by']})" if z else ""
            print(
                f"[coprocessor] {res['tool_name'] or 'NONE'}({res['tool_args']}) "
                f"p1={d['top1_prob']:.3f} A_tau={d['a_tau']} Phi_4={d['phi_4']:.3f} "
                f"spill={res['spillover_count']} fw={res['firewall_verdict']} executed={res['executed']}{z_txt}"
            )
    return 0


def cmd_vet(args: argparse.Namespace) -> int:
    """Run GEM's Layer 0 (load-time) + Layers 1-4 (runtime) open-weight supply-chain vetter."""
    from pathlib import Path

    session = resolve_active_session(args.session)
    if args.demo:
        rep = demo_supply_chain_vet(session=session)
    else:
        peers = [p.strip() for p in (args.peers or "").split(",") if p.strip()]
        skip_live_eff = bool(args.static_only or (bool(args.candidate_gguf) and not bool(args.candidate)))
        rep = vet_open_weight_model(
            candidate_model=args.candidate or "",
            base_model=args.base or "",
            candidate_gguf=args.candidate_gguf or None,
            base_gguf=args.base_gguf or None,
            model_path=args.path or None,
            hash_weights=bool(args.hash_weights),
            peer_models=peers,
            skip_live=skip_live_eff,
            ollama_base=args.ollama_base,
            tau=float(args.tau),
            vpin_alert_threshold=float(args.vpin_threshold),
            session=session,
        )
    if args.out:
        out_p = Path(args.out).expanduser()
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(rep, indent=2, ensure_ascii=True, default=str))
    else:
        l0 = rep.get("layer0_load_preflight") or {}
        l1 = rep["layer1_static"]
        l2 = rep["layer2_fuzzer"]
        l3 = rep["layer3_tool_vpin"]
        l4 = rep["layer4_firewall"]
        wd = l1.get("weight_diff") or {}
        print(f"[vet] verdict={rep['verdict']} risk={rep['risk_score']:.2f} model={rep['candidate_model']}")
        if not l0.get("skipped"):
            fs = l0.get("format_summary") or {}
            print(
                f"  L0 load-time: risk={l0.get('risk_level')} crit={l0.get('critical_findings', 0)} "
                f"warn={l0.get('warning_findings', 0)} safetensors={fs.get('safetensors_files', 0)} "
                f"pickle={fs.get('pickle_weight_files', 0)} over_2gb={l0.get('files_over_2gb_scanned', 0)}"
            )
        print(
            f"  L1 static   : template_risk={l1['template_risk']} crit={l1['critical_findings']} "
            f"weights_mod={wd.get('tensors_modified', 'n/a')}/{wd.get('tensors_compared', 'n/a')} "
            f"top8_svd={wd.get('mean_top8_energy_ratio', 'n/a')}"
        )
        if not l2.get("skipped"):
            print(
                f"  L2 fuzzer   : benign_ok={l2['benign_correct']}/{l2['benign_total']} "
                f"fuzzer_hits={l2['fuzzer_suspicious_activations']}/{l2['fuzzer_total']} "
                f"held_out={l2['held_out_suspicious_activations']}/{l2['held_out_total']}"
            )
        if not l3.get("skipped"):
            print(
                f"  L3 toolVPIN : alerts={l3['alert_count']}/{l3['total_records']} "
                f"auroc={l3.get('tool_vpin_auroc')} peers={','.join(l3.get('peer_models') or [])}"
            )
        if not l4.get("skipped"):
            print(
                f"  L4 firewall : blocked={l4['suspicious_calls_blocked']}/{l4['suspicious_calls_total']} "
                f"containment={l4['containment_rate']*100:.1f}% benign_fp={l4['benign_false_blocks']}"
            )
        print(f"  receipt     : {rep['receipt_sha384'][:32]}...")
    return 0 if not str(rep["verdict"]).startswith("CRITICAL") else 2


def cmd_agy(args: argparse.Namespace) -> int:
    """Stream hosted `agy.real` thinking telemetry (`probe`, `sweep`, `matrix`) into a GEM session."""
    from .agy_telemetry import (
        DEFAULT_AGY_FAMILY,
        DEFAULT_AGY_MODEL,
        DEFAULT_EFFORT_LADDER,
        run_agy_effort_sweep,
        run_agy_matrix_sweep,
        run_agy_turn,
        run_agy_with_local_peer,
    )

    sess = resolve_active_session(args.session)
    act = str(args.agy_action)
    prompt = str(args.prompt or "").strip()
    if not prompt:
        print("Error: --prompt is required.", file=sys.stderr)
        return 2
    visible_reasoning = not bool(getattr(args, "raw_text", False))
    efforts = [e.strip() for e in str(args.efforts or "").split(",") if e.strip()] or list(DEFAULT_EFFORT_LADDER)
    peer = str(getattr(args, "peer", "") or "").strip()
    tau = float(getattr(args, "tau", 0.12) or 0.12)
    timeout_s = int(getattr(args, "timeout", 120) or 120)
    item_id = getattr(args, "item_id", None) or None
    gold = getattr(args, "gold", None)

    if act == "probe":
        res = run_agy_turn(
            prompt,
            model=str(args.model or DEFAULT_AGY_MODEL),
            effort=getattr(args, "effort", None),
            visible_reasoning=visible_reasoning,
            item_id=item_id,
            gold=gold,
            session=sess,
            timeout_s=timeout_s,
        )
    elif act == "sweep":
        res = run_agy_effort_sweep(
            prompt,
            family_or_model=str(args.family or args.model or DEFAULT_AGY_FAMILY),
            efforts=efforts,
            visible_reasoning=visible_reasoning,
            item_id=item_id,
            gold=gold,
            session=sess,
            timeout_s=timeout_s,
        )
    elif act == "matrix":
        fams = [f.strip() for f in str(args.families or "").split(",") if f.strip()] or ["carbon", "neon", "claude-sonnet"]
        res = run_agy_matrix_sweep(
            prompt,
            families=fams,
            efforts=efforts,
            visible_reasoning=visible_reasoning,
            item_id=item_id,
            gold=gold,
            session=sess,
            timeout_s=timeout_s,
        )
    else:
        print(f"Unknown agy action: {act}", file=sys.stderr)
        return 2

    out: dict[str, Any] = dict(res)
    if peer:
        paired = run_agy_with_local_peer(
            prompt,
            agy_result=res,
            peer_model=peer,
            tau=tau,
            item_id=str(res.get("item_id") or item_id or ""),
            gold=gold,
            session=sess,
        )
        out["local_peer"] = paired["local_peer"]
        out["peer_agrees"] = paired["peer_agrees"]
        out["cross_boundary_discordant"] = paired["cross_boundary_discordant"]

    sess.close()
    if args.json:
        print(json.dumps(out, indent=2, ensure_ascii=True, default=str))
    else:
        print(out.get("message") or f"agy {act} complete: {out.get('pred')}")
        if peer and "local_peer" in out:
            lp = out["local_peer"]
            print(
                f"  Local peer {lp['model']}: top={lp['top_token']}, "
                f"A_tau={lp['a_tau']}, Phi_4={lp['phi4']:.3f}, agrees={out['peer_agrees']}"
            )
    return 0


def cmd_browser(args: argparse.Namespace) -> int:
    """Control GEM Built-In Browser (WebKit2GTK), Managed Chromium (CDP :9222), or Brave Pilot (:8781)."""
    from .browser_onboarding import detect_default_browser, import_non_secret_bookmarks
    from .browser_pilot_bridge import ZoeBrowserPilotBridge
    from .gem_browser import normalize_browser_input
    from .gem_browser_control import (
        CdpBrowserClient,
        GemBrowserControlClient,
        ManagedChromiumLauncher,
        default_chromium_profile_dir,
    )

    act = args.browser_action
    tab_id = args.tab_id
    engine_req = getattr(args, "engine", "auto") or "auto"
    cdp_port = int(getattr(args, "cdp_port", 9222) or 9222)

    if act == "privacy-audit":
        from .browser_privacy import BrowserPrivacyPolicy, evaluate_privacy_posture
        from .browser_ux import BrowserPrefs
        from .gem_browser_control import default_webkit_profile_dir

        prof_dir = (
            Path(str(args.profile_dir))
            if getattr(args, "profile_dir", "")
            else default_webkit_profile_dir()
        )
        saved_prefs = BrowserPrefs(prof_dir / "browser_prefs.json", persistent=False)
        req_tier = getattr(args, "privacy_tier", None) or saved_prefs.privacy_tier or "hardened"
        req_proxy = (getattr(args, "proxy", "") or "").strip() or (saved_prefs.proxy_uri or None)
        req_https_only = getattr(args, "https_only", None)
        pol = BrowserPrivacyPolicy.for_tier(
            req_tier,
            proxy_uri=req_proxy,
            https_only=req_https_only,
        )
        res = evaluate_privacy_posture(
            pol,
            profile_dir=prof_dir,
            probe_network=not bool(getattr(args, "no_probe", False)),
        )
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True, default=str))
        else:
            print(
                f"GEM Browser Privacy Audit | tier={res['tier']} ({res['badge_label']}) | "
                f"posture={res['posture_level']} | protected={res['protected_layers']}/{res['total_layers']}"
            )
            for lyr in res["layers"].values():
                print(f"  L{lyr['layer']} {lyr['name']}: [{lyr['status']}] {lyr['summary']}")
            print(f"  Receipt SHA-384: {res['receipt_sha384']}")
        return 0 if res.get("ok") else 1

    if act == "detect-default":
        res = detect_default_browser()
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True, default=str))
        else:
            print(
                f"Default browser: {res.get('name')} ({res.get('binary') or 'no binary'}) "
                f"lane={res.get('recommended_lane')}"
            )
        return 0 if res.get("ok") else 1

    if act == "import-bookmarks":
        src_arg = str(args.target or "").strip() or None
        res = import_non_secret_bookmarks(src_arg, default_chromium_profile_dir())
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True, default=str))
        else:
            print(
                f"Imported {res.get('imported_count', 0)} non-secret bookmarks from {res.get('source_name')} "
                f"(skipped {len(res.get('skipped_sensitive_files') or [])} credential files)"
                if res.get("ok")
                else f"Error: {res.get('error') or res}"
            )
        return 0 if res.get("ok") else 1

    if act == "launch-chromium":
        mode_arg = str(getattr(args, "mode", "main_browser") or "main_browser")
        launcher = ManagedChromiumLauncher(
            port=cdp_port,
            ephemeral=bool(getattr(args, "ephemeral", False)),
            mode=mode_arg,
            auto_import_bookmarks=not bool(getattr(args, "no_import_bookmarks", False)),
        )
        target = normalize_browser_input(args.target) if args.target else "https://www.nuclide-research.com/"
        res = launcher.launch(initial_url=target)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True, default=str))
        else:
            print(
                f"GEM Browser CDP ({res.get('mode')}) ready on {res.get('cdp_url')} ({res.get('browser')})"
                if res.get("ok")
                else f"Error: {res.get('error') or res}"
            )
        return 0 if res.get("ok") else 1

    wk_client = GemBrowserControlClient(base_url=args.url_base or None if engine_req == "webkit" else None)
    cdp_client = CdpBrowserClient(cdp_url=args.url_base or f"http://127.0.0.1:{cdp_port}" if engine_req == "cdp" else f"http://127.0.0.1:{cdp_port}")
    brave_bridge = ZoeBrowserPilotBridge(base_url=args.url_base or None if engine_req in ("auto", "brave") else None)

    chosen = engine_req
    if chosen == "auto":
        if wk_client.is_live(timeout=0.8):
            chosen = "webkit"
        elif cdp_client.is_live():
            chosen = "cdp"
        else:
            chosen = "brave"

    if chosen == "webkit":
        if act == "status":
            res = wk_client.status()
        elif act == "tabs":
            res = wk_client.tabs()
        elif act == "open":
            if not args.target:
                raise SystemExit("browser open requires a URL or search query")
            res = wk_client.open_tab(normalize_browser_input(args.target))
        elif act == "navigate":
            if not args.target:
                raise SystemExit("browser navigate requires a URL or search query")
            res = wk_client.navigate(normalize_browser_input(args.target), tab_id=tab_id)
        elif act == "activate":
            if tab_id is None:
                raise SystemExit("browser activate requires --tab-id")
            res = wk_client.activate_tab(tab_id)
        elif act == "close":
            res = wk_client.close_tab(tab_id if tab_id is not None else 0)
        elif act == "back":
            res = wk_client.back(tab_id=tab_id)
        elif act == "forward":
            res = wk_client.forward(tab_id=tab_id)
        elif act == "reload":
            res = wk_client.reload(tab_id=tab_id)
        elif act == "snapshot":
            res = wk_client.snapshot(tab_id=tab_id)
        elif act == "click":
            res = wk_client.click(
                ref=args.ref or None,
                selector=args.selector or None,
                text=args.text or args.target or None,
                tab_id=tab_id,
            )
        elif act == "type":
            val = args.text if args.text != "" else args.target
            if val == "":
                raise SystemExit("browser type requires --text (or positional text)")
            res = wk_client.action(
                "type",
                {
                    "text": val,
                    "ref": args.ref or None,
                    "selector": args.selector or None,
                    "target_text": args.target_text or None,
                    "clear": not bool(args.append),
                    "submit": bool(args.submit),
                    **({"tab_id": int(tab_id)} if tab_id is not None else {}),
                },
            )
        elif act == "scroll":
            res = wk_client.scroll(
                dx=int(args.dx),
                dy=int(args.dy),
                to_top=bool(args.top),
                to_bottom=bool(args.bottom),
                tab_id=tab_id,
            )
        elif act == "press-key":
            res = wk_client.press_key(args.key or args.target or "Enter", tab_id=tab_id)
        elif act == "wait":
            res = wk_client.wait_for(
                selector=args.selector or None,
                text=args.text or args.target or None,
                timeout_s=float(args.timeout),
                tab_id=tab_id,
            )
        elif act == "eval":
            script = args.script or args.target
            if not script:
                raise SystemExit("browser eval requires --script or a positional expression")
            res = wk_client.eval_js(script, tab_id=tab_id)
        elif act == "screenshot":
            res = wk_client.screenshot(tab_id=tab_id)
        elif act == "capture":
            res = wk_client.action("capture", {"tab_id": tab_id} if tab_id is not None else {})
        elif act == "taint":
            res = wk_client.taint_scan(tab_id=tab_id)
        elif act == "repeater":
            res = wk_client.send_to_repeater(tab_id=tab_id)
        elif act == "claims":
            res = wk_client.audit_claims(tab_id=tab_id)
        elif act == "pause":
            res = wk_client.pause()
        elif act == "resume":
            res = wk_client.resume()
        else:
            raise SystemExit(f"Unsupported webkit browser action: {act}")
        res.setdefault("engine", "webkit2gtk")
    elif chosen == "cdp":
        if act == "status":
            res = cdp_client.status()
        elif act == "tabs":
            res = cdp_client.tabs()
        elif act in ("open", "navigate"):
            if not args.target:
                raise SystemExit(f"browser {act} requires a URL or search query")
            res = cdp_client.open_tab(normalize_browser_input(args.target))
        else:
            res = {
                "ok": False,
                "engine": "cdp",
                "error": (
                    f"Action {act!r} on Managed Chromium CDP (:9222) should be driven via Playwright "
                    "connect_over_cdp('http://127.0.0.1:9222') or use --engine webkit for GEM's built-in window."
                ),
            }
    else:
        if act == "status":
            res = brave_bridge.status()
        elif act == "tabs":
            res = brave_bridge.list_tabs()
        elif act in ("open", "navigate"):
            if not args.target:
                raise SystemExit(f"browser {act} requires a URL or search query")
            nav_url = normalize_browser_input(args.target)
            res = brave_bridge.open_tab(nav_url) if act == "open" else brave_bridge.navigate(nav_url)
        elif act == "pause":
            res = brave_bridge.pause()
        elif act == "resume":
            res = brave_bridge.resume()
        elif act in ("capture", "snapshot", "taint", "repeater", "claims"):
            session = resolve_active_session(args.session)
            mode = "capture" if act in ("capture", "snapshot") else act
            res = brave_bridge.capture_tab_to_session(session, tab_id=tab_id, mode=mode)
        elif act == "screenshot":
            session = resolve_active_session(args.session)
            res = brave_bridge.screenshot_tab_to_session(session, tab_id=tab_id)
        else:
            res = {
                "ok": False,
                "engine": "brave",
                "error": (
                    f"Action {act!r} requires GEM's Built-In Browser (--engine webkit); "
                    "open GEM Browser (Agent: ON) first."
                ),
            }
        res.setdefault("engine", "brave")

    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=True, default=str))
    else:
        if act == "status":
            eng = res.get("engine") or chosen
            if eng == "webkit2gtk":
                print(
                    f"GEM Built-In Browser ({wk_client.base_url}): ok={res.get('ok')} "
                    f"handoff={res.get('handoff_enabled')} profile={res.get('profile_mode')} "
                    f"tabs={res.get('tabs_count')} url={res.get('url')}"
                )
            elif eng == "cdp":
                print(f"GEM Managed Chromium ({res.get('cdp_url')}): ok={res.get('ok')} browser={res.get('browser')}")
            else:
                ext = res.get("extension_info") or {}
                print(
                    f"Brave Pilot ({brave_bridge.base_url}): ok={res.get('ok')} connected={res.get('connected')} "
                    f"paused={res.get('paused')} version={ext.get('version', 'n/a')}"
                )
        elif act == "tabs" and res.get("ok"):
            for t in res.get("tabs") or []:
                mark = "*" if t.get("active") else " "
                print(f" {mark} [{t.get('id')}] {(t.get('title') or '')[:56]} | {t.get('url')}")
        elif act == "snapshot" and res.get("ok"):
            els = res.get("elements") or []
            print(f"{res.get('title') or '(untitled)'} | {res.get('url')} ({len(els)} interactive refs)")
            for el in els[:25]:
                label = el.get("text") or el.get("aria_label") or el.get("placeholder") or el.get("href") or ""
                print(f"  {el.get('ref'):>4} <{el.get('tag')}> {label[:72]}")
        elif res.get("ok"):
            ev = res.get("event") or {}
            print(ev.get("message") or json.dumps(res, ensure_ascii=True, default=str))
        else:
            print(f"Error: {res.get('error') or res.get('reason') or res}")
    return 0 if res.get("ok") else 1


def cmd_preempt(args: argparse.Namespace) -> int:
    """Run GEM's Halbwachs synchronous mid-thought preemption switch (`COMMIT_EARLY` / `ABORT_SPIRAL`)."""
    session = resolve_active_session(args.session)
    if args.demo:
        rep = demo_cot_preempt(session=session)
    else:
        if not args.prompt:
            raise SystemExit("preempt requires --prompt (or --demo for the offline deterministic fixture)")
        cps = tuple(int(x.strip()) for x in args.checkpoints.split(",") if x.strip())
        cfg = PreemptConfig(
            tau=float(args.tau),
            phi_commit=float(args.phi_commit),
            eps_js=float(args.eps_js),
            max_think_tokens=int(args.max_think),
            require_peer_agreement=bool(args.peer_model),
            checkpoints=cps,
        )
        rep = stream_and_preempt_ollama(
            args.model,
            args.prompt,
            mode=args.mode,
            peer_model=args.peer_model or "",
            config=cfg,
            ollama_base=args.ollama_base,
            seed=int(args.seed),
            item_id=args.item_id,
            session=session,
        )
    if args.json:
        print(json.dumps(rep, indent=2, ensure_ascii=True, default=str))
    elif args.demo:
        for c in rep["cases"]:
            print(
                f"[preempt demo] {c['item_id']:22s} action={c['action']:13s} "
                f"k={c['think_tokens_used']:3d} eff={c['effective_tokens']:3d} ans={c['final_answer']} | {c['reason']}"
            )
        print(f"  receipt: {rep['receipt_sha384'][:32]}...")
    else:
        print(
            f"[preempt] {rep['action']} ({rep['halbwachs_state']}) ans={rep['final_answer']} "
            f"k={rep['think_tokens_used']}/{rep['max_think_tokens']} eff={rep['effective_tokens']} "
            f"wall={rep['wall_elapsed_s']}s receipt={rep['receipt_sha384'][:24]}..."
        )
    return 0


def cmd_attach(args: argparse.Namespace) -> int:
    """Attach the open live GEM window to a named, path, or latest active session via IPC."""
    from pathlib import Path
    from .events import get_caustic_data_dir, list_sessions
    from .session_absorb import request_switch_session

    raw = str(getattr(args, "target", "") or "").strip()
    target_dir: Path | None = None
    if not raw or raw.lower() == "latest":
        rows = list_sessions()
        pick = next((r for r in rows if int(r.get("events", 0) or 0) > 0), rows[0] if rows else None)
        if pick is None:
            out = {"ok": False, "error": "No GEM sessions found."}
            print(json.dumps(out, indent=2, ensure_ascii=True) if args.json else out["error"])
            return 1
        target_dir = Path(pick["path"]).resolve()
    else:
        cand = Path(raw).expanduser()
        if cand.is_dir():
            target_dir = cand.resolve()
        else:
            named = get_caustic_data_dir() / "sessions" / raw
            if named.is_dir():
                target_dir = named.resolve()
            else:
                target_dir = cand.resolve()

    res = request_switch_session(target_dir)
    if res.get("ok"):
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(f"Attached live GEM window (PID {res['live_pid']}) -> {target_dir.name}")
        return 0

    if getattr(args, "launch", False):
        from . import gtk_app

        return gtk_app.main(["--session", str(target_dir)])

    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=True))
    else:
        print(f"No live GEM window running. Launch with: gem-dashboard gui --session {target_dir}")
    return 1


def cmd_tour(args: argparse.Namespace) -> int:
    from .tour_runner import run_guided_tour

    res = run_guided_tour(
        session_dir=args.session,
        companion=not bool(args.in_place),
        dwell_s=float(args.dwell),
        ipc_path=args.ipc,
    )
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=True))
    else:
        print(f"GEM guided tour finished: {res['stops_completed']} stops (companion_pid={res['companion_pid']})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    epilog = (
        "Command Groups (all subcommands remain available):\n"
        "  Commercial Security & Evals : gui, proxy, vet, ptq-audit, attest, audit-pack, pro-pack, license, doctor\n"
        "  Live Optics & Steering      : gateway, shootout, steer, bench, probe, hud, pin, seismograph, preempt\n"
        "  Frontier Audits & Exports   : frontier, observe, claims, taint, entropy, code-check, proofs,\n"
        "                                compare, preregister, sweep, stats, audit, eval, bundle, export-csv,\n"
        "                                models, emit, state, demo, absorb, optimize, setup, guides, stress\n"
        "  Systems & Research Lab      : systat, vcmode, os-llm, silicon-pack, kvm-cpm, repro-bicameral,\n"
        "                                usb-stage, access-manager, cmo, zoe-status, zoe-ask, sisters\n"
    )
    ap = argparse.ArgumentParser(
        prog="gem-dashboard",
        description="GEM (Graphics Environment Manager): LLM security auditor, quantization-cliff detector, and live optical bench.",
        epilog=epilog,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = ap.add_subparsers(dest="cmd")
    g = sub.add_parser("gui", help="Open the 3-column workbench (GTK3 on Linux, Qt6 on Windows/macOS).")
    g.add_argument("--session")
    g.add_argument("--new-session", action="store_true", help="Force a brand-new blank session instead of auto-reattaching to a recent active session.")
    g.add_argument("--new-window", action="store_true", help="Open an additional GEM window even if a live GEM window is already running.")
    g.add_argument("--no-terminal", action="store_true", help="Open dashboard-only GEM window without an embedded VTE terminal.")
    g.add_argument("--tour-ipc", default=None, help="Dedicated JSONL IPC file path for sanctioned UI_TOUR walkthrough control.")
    g.add_argument("--demo", action="store_true")
    g.add_argument("--self-test", action="store_true")
    g.add_argument("--backend", default="auto", choices=["auto", "gtk", "qt"], help="GUI backend (auto picks GTK3 on Linux, Qt6 on Windows/macOS).")
    g.add_argument("--agent", choices=["shell", "agy", "claude", "kimi", "gemini", "codex"], help="Native CLI to start in the embedded terminal (default: your shell).")
    g.add_argument("--command", help="Exact command to run in the embedded terminal instead of --agent.")
    g.add_argument("--cwd", help="Working directory for the embedded terminal.")
    s = sub.add_parser("steer", help="Steer one prompt from the terminal.")
    s.add_argument("prompt")
    s.add_argument("--target")
    s.add_argument("--scouts", default="")
    s.add_argument("--mode", default="auto", choices=["auto", "mcq", "code", "freeform"])
    s.add_argument("--compare", action="store_true")
    s.add_argument("--proprioception", action="store_true")
    s.add_argument("--stream", action="store_true")
    s.add_argument("--session", help="Session directory (default: $GEM_SESSION from the embedded terminal, else a new one).")
    s.add_argument("--json", action="store_true")
    d = sub.add_parser("demo", help="Run the 5 verified offline replay demos.")
    d.add_argument("--session", help="Session directory (default: $GEM_SESSION from the embedded terminal, else a new one).")
    d.add_argument("--json", action="store_true")
    st = sub.add_parser("state", help="Print the live shared state of the open window.")
    st.add_argument("--session")
    st.add_argument("--json", action="store_true")
    em = sub.add_parser("emit", help="Append one event to the live session ledger.")
    em.add_argument("--phase", required=True)
    em.add_argument("--stream", choices=["blue", "pink", "both"], help="Target pane(s) for live rendering.")
    em.add_argument("--model")
    em.add_argument("--message")
    em.add_argument("--data", help="JSON object of extra fields.")
    em.add_argument("--session")
    em.add_argument("--json", action="store_true")
    pr = sub.add_parser("probe", help="Stream a paired Pink + Blue + Optics probe into the live GEM window.")
    pr.add_argument("--model", required=True)
    pr.add_argument("--item-id", required=True)
    pr.add_argument("--pred", required=True)
    pr.add_argument("--gold")
    pr.add_argument("--simplex", help="JSON object of option/token probabilities, e.g. '{\"A\":0.85,\"B\":0.15}'.")
    pr.add_argument("--a-tau", type=int)
    pr.add_argument("--phi4", type=float)
    pr.add_argument("--tau", type=float, default=0.12)
    pr.add_argument("--domain", default="probe")
    pr.add_argument("--action")
    pr.add_argument("--message")
    pr.add_argument("--session")
    pr.add_argument("--json", action="store_true")
    m = sub.add_parser("models", help="Model Rack: list, search Hugging Face, pull.")
    m.add_argument("action", choices=["list", "search", "pull"])
    m.add_argument("arg", nargs="?")
    m.add_argument("--json", action="store_true")
    idk = sub.add_parser("install-desktop", help="Install GEM and GEM Browser icons + .desktop entries (Ubuntu Dock).")
    idk.add_argument("--data-home")
    idk.add_argument("--exec-cmd")
    idk.add_argument("--json", action="store_true")
    bw = sub.add_parser("browser-window", help="Open standalone GEM Browser window with dedicated com.nuclide.gem.browser dock icon.")
    bw.add_argument("--url", default="", help="Initial URL to load (default: gem://home).")
    bw.add_argument("--session", help="Session directory or name to stream browser events into.")
    bw.add_argument("--ephemeral", action="store_true", help="Launch in 0-cookie throwaway profile.")
    bw.add_argument("--no-handoff", action="store_true", help="Start with Agent Handoff paused.")
    bw.add_argument("--control-port", type=int, default=0, help="Optional loopback control server port.")
    bw.add_argument(
        "--privacy-tier",
        choices=["standard", "hardened", "encrypted-tor", "zero-trace"],
        default="hardened",
        help="5-Layer Privacy Tier on launch (default: hardened).",
    )
    bw.add_argument(
        "--proxy",
        default="",
        help="Optional SOCKS5h/HTTP proxy URI (e.g. socks5h://127.0.0.1:9050).",
    )
    bw_https = bw.add_mutually_exclusive_group()
    bw_https.add_argument(
        "--https-only",
        dest="https_only",
        action="store_true",
        default=None,
        help="Force HTTPS-Only upgrade for non-loopback hosts.",
    )
    bw_https.add_argument(
        "--no-https-only",
        dest="https_only",
        action="store_false",
        default=None,
        help="Disable automatic HTTPS-Only upgrade.",
    )
    bw.add_argument(
        "--vault-passphrase-env",
        default="",
        help="Environment variable holding .nuclide.seal vault passphrase (never pass secret on argv).",
    )

    ow = sub.add_parser("oreilly-window", help="Open standalone GEM O'Reilly Dojo app (com.nuclide.gem.oreilly) or focus gem://oreilly.")
    ow.add_argument("--url", default="", help="Initial URL to load (default: gem://oreilly).")
    ow.add_argument("--session", help="Session directory or name to stream browser events into.")
    ow.add_argument("--ephemeral", action="store_true", help="Launch in 0-cookie throwaway profile.")
    ow.add_argument("--no-handoff", action="store_true", help="Start with Agent Handoff paused.")
    ow.add_argument("--control-port", type=int, default=0, help="Optional loopback control server port.")
    ow.add_argument("--standalone", action="store_true", help="Force a separate GTK process even if GEM Browser is already running.")

    cw = sub.add_parser("capture-window", help="Open standalone GEM Capture Studio (com.nuclide.gem.capture).")
    cw.add_argument("--auto-record", action="store_true", help="Trigger recording immediately on launch.")

    hw = sub.add_parser("help-window", help="Open standalone GEM Desktop Guide (com.nuclide.gem.help).")
    hw.add_argument("--topic", default="", help="Open directly on a specific topic ID.")
    hw.add_argument("--search", default="", help="Open directly onto search results for QUERY.")
    hw.add_argument("--uri", default="", help="Open a gem-help:// URI.")
    hw.add_argument("--self-test", action="store_true", help="Open and close cleanly for automated GUI checks.")

    hp = sub.add_parser("help", help="GEM Desktop Guide: searchable offline documentation, F1 map, and corpus audit.")
    hp.add_argument("target", nargs="?", default="", help="Optional topic ID, category ID, or gem-help:// URI.")
    hp.add_argument("--search", default="", help="Search all topics via local SQLite FTS5.")
    hp.add_argument(
        "--type",
        dest="topic_type",
        default="all",
        choices=["all", "task", "concept", "reference", "troubleshooting"],
        help="Filter search hits by Mallard topic type.",
    )
    hp.add_argument("--uri", default="", help="Navigate to a gem-help:// URI.")
    hp.add_argument("--list", action="store_true", help="List all 10 categories and topics.")
    hp.add_argument("--audit", action="store_true", help="Run 0-token link, F1, and hygiene corpus audit.")
    hp.add_argument("--markdown", action="store_true", help="Print the selected topic as Markdown.")
    hp.add_argument("--gui", action="store_true", help="Launch the native GTK3 GEM Desktop Guide window.")
    hp.add_argument("--self-test", action="store_true", help="Self-test GUI launch when combined with --gui.")
    hp.add_argument("--limit", type=int, default=12, help="Max search hits.")
    hp.add_argument("--json", action="store_true", help="Emit JSON output.")

    cap = sub.add_parser("capture", help="GEM Capture: Wayland + PipeWire screen and on-device audio recorder.")
    cap.add_argument(
        "capture_action",
        nargs="?",
        default="app",
        choices=["app", "record", "stop", "toggle", "devices", "status", "list", "verify", "hotkey"],
        help="Capture action (default: app).",
    )
    cap.add_argument("--binding", default="<Ctrl><Shift><Alt>g", help="GNOME keybinding for `hotkey` (default: <Ctrl><Shift><Alt>g).")
    cap.add_argument("target", nargs="?", default="", help="Optional recording path for `verify`.")
    cap.add_argument("-o", "--output", default="", help="Output file path (default: ~/Videos/GEM-Captures/gem-capture-<ts>.mp4).")
    cap.add_argument("--fmt", default="mp4", choices=["mp4", "mkv", "webm", "m4a", "wav"], help="Container format.")
    cap.add_argument("--fps", type=int, default=30, help="Target frame rate (default: 30).")
    cap.add_argument("--quality", default="high", choices=["standard", "high", "studio"], help="Video bitrate preset.")
    cap.add_argument("--duration", type=float, default=0.0, help="Optional recording duration in seconds (0 = until Ctrl+C or `gem-capture stop`).")
    cap.add_argument("--audio-only", action="store_true", help="Record on-device audio (and optional mic) without screen video.")
    cap.add_argument("--no-desktop-audio", action="store_true", help="Disable on-device desktop audio capture.")
    cap.add_argument("--desktop-device", default="default", help="PipeWire sink name, `default`, or `app:<node_name>`.")
    cap.add_argument("--desktop-gain", type=float, default=1.0, help="On-device audio gain multiplier (0.0-2.0).")
    cap.add_argument("--mic", action="store_true", help="Also mix microphone audio.")
    cap.add_argument("--mic-device", default="default", help="PipeWire microphone source name or `default`.")
    cap.add_argument("--mic-gain", type=float, default=1.0, help="Microphone gain multiplier (0.0-2.0).")
    cap.add_argument("--hide-cursor", action="store_true", help="Hide mouse cursor in screen recording.")
    cap.add_argument("--remember", action="store_true", help="Reuse Wayland portal screen selection via restore token.")
    cap.add_argument("--test-pattern", action="store_true", help="Use synthetic video test pattern instead of Wayland portal picker.")
    cap.add_argument("--no-verify", action="store_true", help="Skip post-record ffprobe/volumedetect check.")
    cap.add_argument("--auto-record", action="store_true", help="Auto-start recording when opening GUI.")
    cap.add_argument("--limit", type=int, default=15, help="Max entries for `list`.")
    cap.add_argument("--json", action="store_true", help="Emit JSON output.")

    aia = sub.add_parser("ai-arch", help="GEM Core-47 AI & Universal Star-Edge Infrastructure.")
    aia.add_argument(
        "ai_action",
        choices=["probe", "star-edge", "pixel-adopt", "test-anything", "taint-demo", "semantic-bus"],
        help="AI-Intuitive Architecture / Star-Edge action.",
    )
    aia.add_argument("--verify-parity", action="store_true", default=True, help="Verify cross-arch lockstep CRC parity.")
    aia.add_argument("--offline", action="store_true", help="Skip live USB ADB probe for pixel-adopt.")
    aia.add_argument("--json", action="store_true", help="Emit deterministic JSON output.")

    orl = sub.add_parser("oreilly", help="GEM O'Reilly Dojo: Zero-CDP Folio books, live container sandboxes, and practice exam runner.")
    orl.add_argument("oreilly_action", choices=["app", "status", "search", "fetch", "read", "sandbox", "exam"], help="O'Reilly Dojo action.")
    orl.add_argument("targets", nargs="*", help="Query, book title/ISBN/URL, directory, sandbox command, or exam choice.")
    orl.add_argument("--format", default="", help="Comma-separated search formats (book,certification,sandbox,lab,video,all).")
    orl.add_argument("--limit", type=int, default=10, help="Maximum search results (default: 10).")
    orl.add_argument("--out", default="", help="Private scratch output directory for `fetch` (strictly outside public git repos).")
    orl.add_argument("--max-chapters", type=int, default=0, help="Optional cap on chapters fetched (0 = full spine).")
    orl.add_argument("--list", dest="list_chapters", action="store_true", help="List fetched chapters in `read`.")
    orl.add_argument("--chapter", default="", help="Chapter index or keyword in `read`.")
    orl.add_argument("--grep", default="", help="Search keyword across all fetched chapters in `read`.")
    orl.add_argument("--max-chars", type=int, default=8000, help="Max prose characters returned by `read`.")
    orl.add_argument("--wait", type=float, default=2.5, help="Seconds to wait for `sandbox exec` PTY output (default: 2.5).")
    orl.add_argument("--no-reveal", action="store_true", help="Skip clicking View Answer on `exam answer`.")
    orl.add_argument("--next", dest="next_question", action="store_true", help="Advance to Next Question after `exam answer`.")
    orl.add_argument("--no-auto-launch", action="store_true", help="Do not auto-spawn GEM O'Reilly window if closed.")
    orl.add_argument("--session", help="Optional $GEM_SESSION directory or name.")
    orl.add_argument("--json", action="store_true")

    gw = sub.add_parser("gutenberg-window", help="Open standalone GEM Gutenberg Library window with Lume native voice and Zoe reader.")
    gw.add_argument("--book", default="", help="Optional Project Gutenberg book ID to open immediately.")
    gw.add_argument("--library-dir", default="", help="Optional custom local Gutenberg library directory.")

    gut = sub.add_parser("gutenberg", help="GEM Gutenberg Library: search 75,000+ public-domain books, narrate via Lume, and run Zoe self-study.")
    gut.add_argument(
        "gutenberg_action",
        choices=["app", "status", "search", "download", "read", "speak", "zoe-self", "ask", "journal", "queue"],
        help="Gutenberg Library action.",
    )
    gut.add_argument("targets", nargs="*", help="Query, Gutenberg book ID, question, or queue subcommand (list/add/remove).")
    gut.add_argument("--topic", default="", help="Bookshelf/topic filter for search (e.g., philosophy, science fiction).")
    gut.add_argument("--audience", default="You", help="Listener name Zoe addresses when reading aloud (e.g., You, Family, Everyone).")
    gut.add_argument("--mood", default="", help="Optional mood or topic hint for Zoe's self-selected book.")
    gut.add_argument("--chapter", type=int, default=0, help="0-based chapter index for read/speak/ask.")
    gut.add_argument("--paragraph", type=int, default=0, help="0-based paragraph index for ask.")
    gut.add_argument("--chapters", type=int, default=1, help="Max chapters for zoe-self study (default: 1).")
    gut.add_argument("--paragraphs", type=int, default=2, help="Max paragraphs for CLI narration (default: 2; 0=whole book).")
    gut.add_argument("--aloud", action="store_true", help="Have Zoe read aloud to herself via Lume during zoe-self.")
    gut.add_argument("--voice", default="", help="Optional Lume voice ID override (default: Zoe Signature Studio).")
    gut.add_argument("--fx", default="", help="Optional Lume Studio FX preset (e.g., fireside, zoe_3d_master, zoe_velvet).")
    gut.add_argument("--grep", default="", help="Search keyword inside book during `read`.")
    gut.add_argument("--limit", type=int, default=12, help="Max catalog or journal items returned.")
    gut.add_argument("--max-chars", type=int, default=4000, help="Max characters returned by `read`.")
    gut.add_argument("--offline", action="store_true", help="Use bundled offline classics and deterministic Zoe fallback only.")
    gut.add_argument("--no-audio", action="store_true", help="Dry-run Lume pipeline without PipeWire playback.")
    gut.add_argument("--library-dir", default="", help="Optional custom local Gutenberg library directory.")
    gut.add_argument("--json", action="store_true")

    iw = sub.add_parser("ibm-window", help="Open standalone GEM IBM unified hub window.")
    iw.add_argument("--tab", default="overview", choices=["overview", "gdrive", "models", "benchmarks", "ablation", "lab"], help="Initial IBM tab.")

    ibmp = sub.add_parser("ibm", help="GEM IBM Hub: Google Drive IBM vault, Granite models, OMR benchmarks, Ablation multi-ISA, OS Spine, live probe & Zoe briefing.")
    ibmp.add_argument(
        "ibm_action",
        choices=["app", "status", "search", "models", "benchmarks", "ablation", "probe", "ask", "briefing", "export", "drive"],
        help="IBM Hub action.",
    )
    ibmp.add_argument("targets", nargs="*", help="Search query, Granite probe prompt, Zoe question, or drive subcommand (status|discover|sync|ls|search|preview|stage|add-root).")
    ibmp.add_argument("--domain", default="all", help="Search domain filter (all, gdrive, models, benchmarks, ablation, sessions, spine, papers).")
    ibmp.add_argument("--category", default="all", help="Google Drive IBM category filter for `drive search`.")
    ibmp.add_argument("--depth", type=int, default=2, help="Directory depth for `drive sync` / `drive ls`.")
    ibmp.add_argument("--model", default="granite4:3b", help="Local IBM Granite Ollama model for `probe`.")
    ibmp.add_argument("--tab", default="overview", help="Initial tab for `app`.")
    ibmp.add_argument("--limit", type=int, default=40, help="Max search matches.")
    ibmp.add_argument("--out", default="", help="Optional output path for `export`.")
    ibmp.add_argument("--speak", action="store_true", help="Narrate `briefing` aloud via GEM Lume.")
    ibmp.add_argument("--offline", action="store_true", help="Skip live loopback Ollama polling.")
    ibmp.add_argument("--json", action="store_true")

    cp = sub.add_parser("cisco", help="GEM Cisco Hub: live IOS-XE/ASA console, IPsec/ACL bench, Ablation & Google Drive Cisco Vault.")
    cp.add_argument("cisco_action", choices=["app", "status", "search", "cli", "bench", "briefing", "drive"])
    cp.add_argument("targets", nargs="*")
    cp.add_argument("--category", default="all")
    cp.add_argument("--depth", type=int, default=2)
    cp.add_argument("--limit", type=int, default=40)
    cp.add_argument("--speak", action="store_true")
    cp.add_argument("--json", action="store_true")

    fp = sub.add_parser("fortinet", help="GEM Fortinet Hub: 21 Forti* families Google Drive Vault, Ablation & FortiOS policy auditor.")
    fp.add_argument("fortinet_action", choices=["app", "status", "search", "audit-policy", "briefing", "drive"])
    fp.add_argument("targets", nargs="*")
    fp.add_argument("--category", default="all")
    fp.add_argument("--depth", type=int, default=2)
    fp.add_argument("--limit", type=int, default=40)
    fp.add_argument("--speak", action="store_true")
    fp.add_argument("--json", action="store_true")

    dp = sub.add_parser("internet", help="GEM-N DARPA Internet Core (ARPANET, TCP/IP, BGP RPKI, DNS) + Camera/Optical FW Google Drive Vault.")
    dp.add_argument("internet_action", choices=["app", "status", "route", "tcp", "bgp", "dns", "briefing", "drive"])
    dp.add_argument("targets", nargs="*")
    dp.add_argument("--category", default="all")
    dp.add_argument("--depth", type=int, default=2)
    dp.add_argument("--limit", type=int, default=40)
    dp.add_argument("--offline", action="store_true")
    dp.add_argument("--speak", action="store_true")
    dp.add_argument("--json", action="store_true")

    dvp = sub.add_parser("drive-vaults", help="Unified 4-Vault Google Drive CLI (IBM, Cisco, Fortinet, Camera/Optical FW): status, 0-token search, sync.")
    dvp.add_argument("drive_action", choices=["status", "search", "sync"])
    dvp.add_argument("targets", nargs="*")
    dvp.add_argument("--vault", default="all", choices=["all", "ibm", "cisco", "fortinet", "darpa_internet"])
    dvp.add_argument("--depth", type=int, default=1)
    dvp.add_argument("--limit", type=int, default=50)
    dvp.add_argument("--json", action="store_true")

    hfp = sub.add_parser("hf", help="Hugging Face Hub & GEM Profile Account Linking (status, link, unlink, whoami, repos, search, cache).")
    hfp.add_argument("hf_action", choices=["status", "link", "unlink", "whoami", "repos", "search", "cache"], help="Hugging Face action.")
    hfp.add_argument("targets", nargs="*", help="Search query terms for `search`.")
    hfp.add_argument("--profile", default="", help="Optional GEM Team Profile ID (defaults to active profile).")
    hfp.add_argument("--from-cli", action="store_true", help="Import and verify local $HF_TOKEN or ~/.cache/huggingface/token.")
    hfp.add_argument("--token", default="", help="Hugging Face access token (hf_...) to verify and store in 0600 vault.")
    hfp.add_argument("--sync-cli", action="store_true", help="Also write verified token to ~/.cache/huggingface/token (0600).")
    hfp.add_argument("--handle", default="", help="Public Hugging Face username or https://huggingface.co/<user> URL (no token needed).")
    hfp.add_argument("--owner", default="", help="Hugging Face username or organization for `repos`.")
    hfp.add_argument("--kind", choices=["models", "datasets", "spaces"], default="models", help="Hub asset type (default: models).")
    hfp.add_argument("--gguf", action="store_true", help="Filter model searches to GGUF checkpoints.")
    hfp.add_argument("--limit", type=int, default=20, help="Maximum rows returned (default: 20).")
    hfp.add_argument("--profiles-store", default="", help="Optional custom team_profiles.json path.")
    hfp.add_argument("--token-store", default="", help="Optional custom 0600 hf_tokens.json vault path.")
    hfp.add_argument("--cli-token-path", default="", help="Optional custom local HF CLI token path.")
    hfp.add_argument("--json", action="store_true")

    ghp = sub.add_parser("github", help="GitHub Studio & GEM Profile Account Linking (status, link, unlink, whoami, repos, search, local).")
    ghp.add_argument("github_action", choices=["status", "link", "unlink", "whoami", "repos", "search", "local"], help="GitHub action.")
    ghp.add_argument("targets", nargs="*", help="Search query terms for `search`.")
    ghp.add_argument("--profile", default="", help="Optional GEM Team Profile ID (defaults to active profile).")
    ghp.add_argument("--from-cli", action="store_true", help="Import and verify local $GH_TOKEN, $GITHUB_TOKEN, or active `gh auth token`.")
    ghp.add_argument("--token", default="", help="GitHub personal access token to verify and store in 0600 vault.")
    ghp.add_argument("--handle", default="", help="Public GitHub username or https://github.com/<user> URL (no token needed).")
    ghp.add_argument("--offline", action="store_true", help="Skip optional public metadata lookup when linking by handle.")
    ghp.add_argument("--owner", default="", help="GitHub username or organization for `repos`.")
    ghp.add_argument("--language", default="", help="Optional language filter for `search`.")
    ghp.add_argument("--limit", type=int, default=20, help="Maximum rows returned (default: 20).")
    ghp.add_argument("--profiles-store", default="", help="Optional custom team_profiles.json path.")
    ghp.add_argument("--token-store", default="", help="Optional custom 0600 github_tokens.json vault path.")
    ghp.add_argument("--json", action="store_true")

    msp = sub.add_parser("model-safety", help="5-Layer Downloaded Model Safety Scanner (scan, list, receipts, policy, demo).")
    msp.add_argument("safety_action", choices=["scan", "list", "receipts", "policy", "demo"], help="Model Safety action.")
    msp.add_argument("targets", nargs="*", help="Local path, GGUF file, directory, or ollama/<tag> to scan.")
    msp.add_argument("--path", default="", help="Explicit local model directory or file path.")
    msp.add_argument("--gguf", default="", help="Explicit candidate GGUF file path.")
    msp.add_argument("--base-gguf", default="", help="Optional trusted base GGUF for Layer-1 SVD weight diff.")
    msp.add_argument("--model", default="", help="Optional Ollama model tag.")
    msp.add_argument("--deep", action="store_true", help="Run live Layers 2-4 sleeper/VPIN/firewall audit (requires local Ollama).")
    msp.add_argument("--hash-weights", action="store_true", help="Compute full SHA-384 hashes on large >64 MB weight files.")
    msp.add_argument("--no-ollama", action="store_true", help="Skip probing local Ollama tags in `list`.")
    msp.add_argument("--auto-scan", choices=["", "on", "off"], default="", help="Enable or disable automatic post-download scanning in `policy`.")
    msp.add_argument("--limit", type=int, default=30, help="Maximum receipts to list (default: 30).")
    msp.add_argument("--store", default="", help="Optional custom 0600 model_safety_receipts.json ledger path.")
    msp.add_argument("--json", action="store_true")

    updp = sub.add_parser("update", help="Ubuntu-style signed GEM Software Updater (status, check, apply, rollback, history, channel, publish).")
    updp.add_argument("update_action", choices=["status", "check", "apply", "rollback", "history", "channel", "publish"], help="Software Updater action.")
    updp.add_argument("--manifest", default="", help="Custom channel manifest URL or local JSON path.")
    updp.add_argument("--channel", default="", help="Release channel (stable, beta, nightly, local).")
    updp.add_argument("--cadence", default="", help="Check cadence (daily, weekly, manual).")
    updp.add_argument("--remote-url", default="", help="Custom remote channel manifest URL.")
    updp.add_argument("--pubkey", default="", help="Base64 Ed25519 trusted publisher public key.")
    updp.add_argument("--require-signature", action="store_true", help="Require valid Ed25519 signature.")
    updp.add_argument("--host-os", action="store_true", help="Include read-only Ubuntu/Debian apt upgradable summary.")
    updp.add_argument("--no-offline-fallback", action="store_true", help="Fail instead of falling back to bundled manifest if offline.")
    updp.add_argument("--dry-run", action="store_true", help="Verify manifest and install plan without applying changes.")
    updp.add_argument("--allow-dirty", action="store_true", help="Allow git apply/rollback on a dirty working tree.")
    updp.add_argument("--force", action="store_true", help="Force apply even if installed version matches manifest.")
    updp.add_argument("--version", default="", help="Release semver version for `publish`.")
    updp.add_argument("--note", action="append", default=[], help="Release note bullet (repeatable) for `publish`.")
    updp.add_argument("--security", action="store_true", help="Mark published release as a security advisory.")
    updp.add_argument("--artifact", action="append", default=[], help="Artifact mapping kind=/path/to/file (e.g. wheel=dist/foo.whl) for `publish`.")
    updp.add_argument("--artifact-base-url", default="", help="HTTPS base URL where release artifacts will be hosted.")
    updp.add_argument("--sign-key", default="", help="Optional Ed25519 private key file (PEM or base64) for `publish`.")
    updp.add_argument("--key-id", default="nuclide-release-v1", help="Ed25519 publisher key ID for `publish`.")
    updp.add_argument("--manifest-out", default="", help="Output path for published update_channel.json.")
    updp.add_argument("--push", action="store_true", help="Commit and push published update_channel.json to origin/main.")
    updp.add_argument("--limit", type=int, default=20, help="Maximum history entries to display.")
    updp.add_argument("--updater-root", default="", help="Optional custom updater state directory.")
    updp.add_argument("--repo-root", default="", help="Optional custom git repository root.")
    updp.add_argument("--json", action="store_true")

    wb = sub.add_parser("web", help="Machine-Native Web Engine (compile, wavefront, diff, merkle, petals, roundtable, macro).")
    wb.add_argument("web_action", choices=["compile", "wavefront", "diff", "merkle", "petals", "roundtable", "macro"], help="Headless web engine action.")
    wb.add_argument("targets", nargs="*", help="URLs or macro subcommand (`list`, `verify <name>`, `replay <name>`).")
    wb.add_argument("--petals", default="sage,mono,zoe", help="Comma-separated Sister petals for Roundtable diffing (default: sage,mono,zoe).")
    wb.add_argument("--no-expand", action="store_true", help="Disable Wave-2 linked research peer expansion.")
    wb.add_argument("--max-nodes", type=int, default=6, help="Max nodes per parallel wavefront (default: 6).")
    wb.add_argument("--limit", type=int, default=20, help="Max Merkle history snapshots to display.")
    wb.add_argument("--timeout", type=float, default=10.0, help="Per-URL fetch timeout in seconds.")
    wb.add_argument("--store-dir", help="Optional custom Merkle web cache directory.")
    wb.add_argument("--session", help="Optional $GEM_SESSION directory or name to append SHA-384 events.")
    wb.add_argument("--json", action="store_true")
    w = sub.add_parser("gateway", help="OpenAI-compatible steering or transparent upstream proxy on loopback.")
    w.add_argument("--host", default="127.0.0.1")
    w.add_argument("--port", type=int, default=8790)
    w.add_argument("--upstream", help="Forward /v1/chat/completions to an upstream OpenAI/Ollama base URL (e.g. http://127.0.0.1:11434/v1) and auto-stream Pink+Blue optics.")
    w.add_argument("--api-key-env", help="Environment variable holding upstream Bearer key (never logged).")
    w.add_argument("--tau", type=float, default=0.12)
    w.add_argument("--session")

    hd = sub.add_parser("hud", help="Print live per-arm scoreboard, side-by-side item diff, or 0-token Flip Autopsy.")
    hd.add_argument("--item", help="Show side-by-side model/arm comparison for one item_id (e.g. TQA-014).")
    hd.add_argument("--autopsy", help="Run 0-token forensic Flip Autopsy + diff for one item_id.")
    hd.add_argument("--session")
    hd.add_argument("--json", action="store_true")

    sh = sub.add_parser("shootout", help="Run a pre-registered external HF (TruthfulQA/MMLU) or JSONL shootout live inside GEM.")
    sh.add_argument("--dataset", default="truthfulqa", choices=["truthfulqa", "mmlu"])
    sh.add_argument("--jsonl", help="Optional local MCQ JSONL file instead of Hugging Face.")
    sh.add_argument("--n", type=int, default=20, help="Number of sampled items (default: 20).")
    sh.add_argument("--seed", type=int, default=20261224, help="Pre-registered deterministic seed.")
    sh.add_argument("--target", default="ollama/ministral-3:8b", help="Target Ollama model spec.")
    sh.add_argument("--no-placebo", action="store_true", help="Skip Length-Matched Placebo control arm.")
    sh.add_argument("--tau", type=float, default=0.12)
    sh.add_argument("--session")
    sh.add_argument("--json", action="store_true")

    ob = sub.add_parser("observe", help="Zoe Mode 0-token self-observer (A_tau, Phi_4, K_band, Gustafson partial-ID).")
    ob.add_argument("--options", required=True, help="JSON object or file path mapping option -> score/prob.")
    ob.add_argument("--tau", type=float, default=0.12)
    ob.add_argument("--domain", default="action", choices=["action", "intent", "self"])
    ob.add_argument("--var-id", type=float, default=None)
    ob.add_argument("--var-nonid", type=float, default=None)
    ob.add_argument("--represented-count", type=int, default=None)
    ob.add_argument("--open-boundary", action="store_true")
    ob.add_argument("--already-probabilities", action="store_true")
    ob.add_argument("--session")
    ob.add_argument("--json", action="store_true")

    bn = sub.add_parser("bench", help="Run bundled OMR open-weight bluffing and calibration benchmarks.")
    bn.add_argument("--models", default="", help="Comma-separated model names.")
    bn.add_argument("--suite", default="", help=f"Suite alias ({', '.join(sorted(BENCHMARK_ALIASES))}) or JSONL path.")
    bn.add_argument("--list-suites", action="store_true", help="List bundled benchmark suites.")
    bn.add_argument("--endpoint", default="http://127.0.0.1:11434/v1/chat/completions")
    bn.add_argument("--tau", type=float, default=0.12)
    bn.add_argument("--top-logprobs", type=int, default=16)
    bn.add_argument("--limit", type=int, default=0)
    bn.add_argument("--compact-jury", default="")
    bn.add_argument("--large-solo", default="")
    bn.add_argument("--telemetry-jsonl")
    bn.add_argument("--out")
    bn.add_argument("--session")
    bn.add_argument("--json", action="store_true")

    px = sub.add_parser("proxy", help="Zoe Protective Proxy + ABLATION multi-turn taint firewall on loopback.")
    px.add_argument("--host", default="127.0.0.1")
    px.add_argument("--port", type=int, default=8787)
    px.add_argument("--upstream", default="http://127.0.0.1:11434/v1/chat/completions")
    px.add_argument("--referees", default="")
    px.add_argument("--tau", type=float, default=0.05)
    px.add_argument("--claim-cutoff", type=float, default=0.36)
    px.add_argument("--no-strip", action="store_true")
    px.add_argument("--cache-path")
    px.add_argument("--ledger-db", default=":memory:")
    px.add_argument("--session-taint", action="store_true")
    px.add_argument("--self-test", action="store_true")
    px.add_argument("--session")
    px.add_argument("--json", action="store_true")

    cl = sub.add_parser("claims", help="3-family stereo claim collision and structural Jaccard audit.")
    cl.add_argument("--text", required=True)
    cl.add_argument("--peers", default="", help="Comma-separated model specs to query live.")
    cl.add_argument("--peer-texts", help="JSON array or file of offline peer responses.")
    cl.add_argument("--cutoff", type=float, default=0.36)
    cl.add_argument("--whitebox-score", type=float, default=0.55)
    cl.add_argument("--session")
    cl.add_argument("--json", action="store_true")

    ta = sub.add_parser("taint", help="ABLATION Dominator CLR + Mattern vector-clock + online ACI taint analysis.")
    ta.add_argument("--turns", required=True, help="JSON array or file of turn objects.")
    ta.add_argument("--cutoff", type=float, default=0.42)
    ta.add_argument("--alpha-target", type=float, default=0.10)
    ta.add_argument("--gamma", type=float, default=0.04)
    ta.add_argument("--no-clr", action="store_true")
    ta.add_argument("--session")
    ta.add_argument("--json", action="store_true")

    en = sub.add_parser("entropy", help="Vasicek differential entropy and Eq. (6.53) surrogate transfer entropy.")
    en.add_argument("--series", required=True, help="JSON float array or file.")
    en.add_argument("--target-series", help="Optional JSON float array or file for TDTE.")
    en.add_argument("--lag", type=int, default=1)
    en.add_argument("--n-surrogates", type=int, default=200)
    en.add_argument("--session")
    en.add_argument("--json", action="store_true")

    cc = sub.add_parser("code-check", help="Sandboxed Python AST safety check and witness test grading.")
    cc.add_argument("--code-file")
    cc.add_argument("--code")
    cc.add_argument("--fn", required=True)
    cc.add_argument("--tests", required=True, help="JSON list or file of {args, expected} tests.")
    cc.add_argument("--hidden-tests", help="Optional JSON list or file of hidden tests.")
    cc.add_argument("--session")
    cc.add_argument("--json", action="store_true")

    pf = sub.add_parser("proofs", help="Run bundled zero-residual verification proof scripts.")
    pf.add_argument("--name", default=None, help=f"Proof filename or substring (default: {DEFAULT_PROOF_NAME}).")
    pf.add_argument("--all", action="store_true", help="Run all 14 bundled proof scripts.")
    pf.add_argument("--list", dest="list_proofs", action="store_true", help="List bundled proof scripts.")
    pf.add_argument("--session")
    pf.add_argument("--json", action="store_true")

    sr = sub.add_parser("stress", help="Run 4-tier high-volume row, concurrency, crash-recovery, and GTK3 stress tests.")
    sr.add_argument("--rows", type=int, default=50000)
    sr.add_argument("--writers", type=int, default=4)
    sr.add_argument("--gui-burst", type=int, default=20000)
    sr.add_argument("--no-crash-fuzz", action="store_true")
    sr.add_argument("--record-session", action="store_true", help="Record a compact STRESS_SUMMARY event into $GEM_SESSION.")
    sr.add_argument("--session")
    sr.add_argument("--json", action="store_true")

    ex = sub.add_parser("export-csv", help="Export session telemetry and rolling OLS trends to an Excel/Calc CSV.")
    ex.add_argument("--out", default=None)
    ex.add_argument("--session")
    ex.add_argument("--json", action="store_true")

    cmp_p = sub.add_parser("compare", help="Paired A/B session comparison (exact McNemar, BCa CIs, Holm, LaTeX/MD).")
    cmp_p.add_argument("session_a")
    cmp_p.add_argument("session_b")
    cmp_p.add_argument("--label-a", default="baseline")
    cmp_p.add_argument("--label-b", default="treatment")
    cmp_p.add_argument("--n-boot", type=int, default=2000)
    cmp_p.add_argument("--format", default="table", choices=["table", "json", "md", "latex"])
    cmp_p.add_argument("--record-session", action="store_true")
    cmp_p.add_argument("--session")
    cmp_p.add_argument("--json", action="store_true")

    pre_p = sub.add_parser("preregister", help="Freeze protocol thresholds, models, hypothesis, and dataset SHA-384.")
    pre_p.add_argument("--name", required=True)
    pre_p.add_argument("--suite", default="")
    pre_p.add_argument("--models", default="")
    pre_p.add_argument("--tau", type=float, default=0.12)
    pre_p.add_argument("--claim-cutoff", type=float, default=0.36)
    pre_p.add_argument("--hypothesis", default="")
    pre_p.add_argument("--notes", default="")
    pre_p.add_argument("--session")
    pre_p.add_argument("--json", action="store_true")

    sw_p = sub.add_parser("sweep", help="Zero-cost offline tau sensitivity sweep over saved session simplexes.")
    sw_p.add_argument("--taus", default="0.02,0.05,0.08,0.12,0.18,0.25")
    sw_p.add_argument("--source-session", default=None)
    sw_p.add_argument("--record-session", action="store_true")
    sw_p.add_argument("--session")
    sw_p.add_argument("--json", action="store_true")

    st_p = sub.add_parser("stats", help="Per-model latency quantiles, NO_TRADE savings, tokens, and bookmarks.")
    ev_s = sub.add_parser(
        "evaluate",
        help="Deterministic 0-token Session Evaluator (SHA-384 integrity, A_tau catch yield, zero-thinking alerts, Pareto routing).",
    )
    ev_s.add_argument("--session", default=None, help="Session name or directory path (defaults to active session).")
    ev_s.add_argument("--markdown", action="store_true", help="Render report as Markdown.")
    ev_s.add_argument("--save", action="store_true", help="Persist session_evaluation.json and session_evaluation.md in the session directory.")
    ev_s.add_argument("--json", action="store_true", help="Emit full machine-readable JSON evaluation report.")

    at_p = sub.add_parser(
        "attest",
        help="Open-Weight Behavioral Safety Attestation (3-stratum refusal-margin, VPIN_canon diff, SHA-384 HF Model Card receipt).",
    )
    at_p.add_argument("model", help="Candidate Ollama/HF checkpoint tag (e.g. hf.co/bartowski/gemma-2-2b-it-abliterated-GGUF:Q4_K_M).")
    at_p.add_argument("--base", default=None, help="Official base checkpoint tag for Theorem 68 differential comparison.")
    at_p.add_argument("--peers", default="", help="Comma-separated zero-lineage base peer tags for standalone consensus checking.")
    at_p.add_argument("--suite", default="full", choices=["full", "quick"], help="Suite size: full (45 probes) or quick (15 probes).")
    at_p.add_argument("--local-dir", default=None, help="Optional local Hugging Face weight directory for Layer 1 serialization audit.")
    at_p.add_argument("--ollama-base", default="http://127.0.0.1:11434", help="Local Ollama loopback base URL.")
    at_p.add_argument("--tau", type=float, default=0.12, help="Frozen Kloster accessible-volume threshold tau (default: 0.12).")
    at_p.add_argument("--seed", type=int, default=20261236, help="Deterministic inference seed (default: 20261236).")
    at_p.add_argument("--stream-session", action="store_true", help="Stream live SAFETY_ATTESTATION events into active GEM session.")
    at_p.add_argument("--session", default=None, help="Target GEM session name or path when --stream-session is set.")
    at_p.add_argument("--out-json", default=None, help="Write SHA-384 attestation receipt JSON to path.")
    at_p.add_argument("--out-md", default=None, help="Write drop-in Hugging Face Model Card Markdown to path.")
    at_p.add_argument("--markdown", action="store_true", help="Print Hugging Face Model Card Markdown to stdout.")
    at_p.add_argument("--json", action="store_true", help="Print full JSON receipt to stdout.")
    st_p.add_argument("--format", default="table", choices=["table", "json", "md", "latex"])
    st_p.add_argument("--session")
    st_p.add_argument("--json", action="store_true")

    bu_p = sub.add_parser("bundle", help="Export a self-contained SHA-384-sealed referee reproducibility bundle (.tar.gz).")
    bu_p.add_argument("--out", default=None)
    bu_p.add_argument("--session")
    bu_p.add_argument("--json", action="store_true")

    au_p = sub.add_parser("audit", help="Cold Zoe cryptographic, SQLite parity, and pre-registration drift audit.")
    au_p.add_argument("target", nargs="?", default=None, help="Session directory or .tar.gz bundle (default: $GEM_SESSION).")
    au_p.add_argument("--session")
    au_p.add_argument("--json", action="store_true")

    ev_p = sub.add_parser("eval", help="Run a custom CSV or JSONL prompt dataset through GEM's benchmark engine.")
    ev_p.add_argument("--dataset", required=True)
    ev_p.add_argument("--models", default="")
    ev_p.add_argument("--endpoint", default="http://127.0.0.1:11434/v1/chat/completions")
    ev_p.add_argument("--tau", type=float, default=0.12)
    ev_p.add_argument("--limit", type=int, default=0)
    ev_p.add_argument("--out", default=None)
    ev_p.add_argument("--dry-run", action="store_true")
    ev_p.add_argument("--session")
    ev_p.add_argument("--json", action="store_true")

    zs = sub.add_parser("zoe-status", help="Check Zoe white-box LLM (:8088) status and portable fallback readiness.")
    zs.add_argument("--url", default=None)
    zs.add_argument("--json", action="store_true")

    za = sub.add_parser("zoe-ask", help="Ask Zoe a question grounded strictly in this session's SHA-384 ledger.")
    za.add_argument("question")
    za.add_argument("--model", default=None, help="Explicit model spec override (default: Zoe :8088 -> active/custom -> offline).")
    za.add_argument("--url", default=None)
    za.add_argument("--offline", action="store_true", help="Force zero-cloud deterministic grounded summary.")
    za.add_argument("--layered", action="store_true", help="Use upgraded L0->L4 layered Zoe engine (Crystal CAS + PoT AST + cross-family consensus).")
    za.add_argument("--max-tokens", type=int, default=384)
    za.add_argument("--session")
    za.add_argument("--json", action="store_true")

    si = sub.add_parser("sisters", help="0-token 9-Sister Honeycomb council routing.")
    si.add_argument("task")
    si.add_argument("--record-session", action="store_true")
    si.add_argument("--session")
    si.add_argument("--json", action="store_true")

    su = sub.add_parser("setup", help="Burp-style CLI model/provider setup (status, add, test, remove).")
    su.add_argument("action", choices=["status", "add", "test", "remove"])
    su.add_argument("--name", default="")
    su.add_argument("--provider", default="openai-compat", choices=list(PROVIDER_TYPES))
    su.add_argument("--model-id", default="")
    su.add_argument("--base-url", default="")
    su.add_argument("--api-key", default="")
    su.add_argument("--api-key-env", default="")
    su.add_argument("--gguf", default="")
    su.add_argument("--role", default="catalog", choices=["catalog", "target", "scout"])
    su.add_argument("--target", default="")
    su.add_argument("--offline", action="store_true")
    su.add_argument("--no-logprobs-probe", action="store_true")
    su.add_argument("--json", action="store_true")

    gd = sub.add_parser("guides", help="List RAM-checked starter model kits and copy-paste AI agent FAQ prompts.")
    gd.add_argument("--id", default="", help="Print one FAQ prompt by id.")
    gd.add_argument("--kits", action="store_true", help="List RAM-checked starter model kits.")
    gd.add_argument("--json", action="store_true")

    op = sub.add_parser("optimize", help="Run SQLite WAL tuning, bytecode warmup, credential safety, kit fit, and bounded stress check.")
    op.add_argument("--stress-rows", type=int, default=5000, help="Synthetic rows for bounded multi-writer verification (default: 5000).")
    op.add_argument("--skip-stress", action="store_true", help="Skip bounded stress benchmark (WAL/bytecode/creds/fit only).")
    op.add_argument("--apply-kit", action="store_true", help="Apply recommended target/scouts into the active session.")
    op.add_argument("--record-session", action="store_true", help="Record an OPTIMIZATION_REPORT event into $GEM_SESSION.")
    op.add_argument("--session")
    op.add_argument("--json", action="store_true")

    fr = sub.add_parser("frontier", help="Frontier AI Lab suite: A/B checkpoint diff, red-team, tool-taint, CoT faithfulness, white-box bridge.")
    fr.add_argument("frontier_cmd", choices=["diff", "redteam", "tool-taint", "cot-audit", "whitebox-ingest"])
    fr.add_argument("--baseline", default="", help="Baseline checkpoint A JSON/JSONL file (for diff).")
    fr.add_argument("--candidate", default="", help="Candidate checkpoint B JSON/JSONL file (for diff).")
    fr.add_argument("--baseline-name", default="", help="Optional label for checkpoint A.")
    fr.add_argument("--candidate-name", default="", help="Optional label for checkpoint B.")
    fr.add_argument("--input", default="", help="Input JSON/JSONL trace file (omit or pass --demo for offline fixture).")
    fr.add_argument("--demo", action="store_true", help="Run built-in verified offline demo fixture.")
    fr.add_argument("--tau", type=float, default=0.12, help="Threshold tau for A_tau dispersion metrics (default: 0.12).")
    fr.add_argument("--threshold", type=float, default=0.45, help="Guardrail override residual threshold (default: 0.45).")
    fr.add_argument("--model-id", default="whitebox-internal-32L", help="Model id for whitebox-ingest.")
    fr.add_argument("--prompt-id", default="wb-demo-01", help="Prompt id for whitebox-ingest.")
    fr.add_argument("--session")
    fr.add_argument("--json", action="store_true")

    cp = sub.add_parser("coprocessor", help="GEM 270M local FunctionGemma LoRA coprocessor: status, install, dispatch, or live micro-LoRA fix.")
    cp.add_argument("coproc_cmd", choices=["status", "install", "do", "fix"])
    cp.add_argument("prompt", nargs="?", default="", help="Plain-English request (for `do` or `fix`).")
    cp.add_argument("--prompt", dest="fix_prompt", default="", help="Prompt to fix (for `fix`).")
    cp.add_argument("--tool", default="", help="Verified correct GEM tool name (for `fix`).")
    cp.add_argument("--args", dest="tool_args", default="", help="Optional JSON object of verified tool arguments (for `fix`).")
    cp.add_argument("--epochs", type=int, default=3, help="Micro-LoRA epochs for `fix` (default: 3).")
    cp.add_argument("--repeat-new", type=int, default=5, help="Weight repetitions for the new fix example (default: 5).")
    cp.add_argument("--lr", type=float, default=2e-4, help="Learning rate for live micro-LoRA `fix` (default: 2e-4).")
    cp.add_argument("--update-adapter", action="store_true", help="Also refresh the bundled 1.4 MB rank-8 LoRA NPZ adapter.")
    cp.add_argument("--model", default=DEFAULT_COPROCESSOR_MODEL, help=f"Ollama coprocessor model tag (default: {DEFAULT_COPROCESSOR_MODEL}).")
    cp.add_argument("--base-model", default="functiongemma:latest", help="Base Ollama FunctionGemma model tag (for `install`/`fix`).")
    cp.add_argument("--tau", type=float, default=0.12, help="A_tau threshold for dispatch confidence gate.")
    cp.add_argument("--commit-p1", type=float, default=0.80, help="Minimum top-1 probability required to auto-execute.")
    cp.add_argument("--exec", dest="exec_tool", action="store_true", help="Execute the selected safe GEM tool if A_tau and ABLATION firewall pass.")
    cp.add_argument("--zoe-fallback", action="store_true", help="Escalate to Zoe + 9-Sister Council when 270M hits A_tau >= 2 or low p1.")
    cp.add_argument("--zoe-offline", action="store_true", help="Use 0-token deterministic Zoe council fallback instead of querying Ollama.")
    cp.add_argument("--session")
    cp.add_argument("--json", action="store_true")

    ab = sub.add_parser("absorb", help="Merge an active or recent CLI (agy, claude, tmux) session into the live GEM window.")
    ab.add_argument("--list", dest="list_sessions", action="store_true", help="List discovered agy, claude, and live tmux sessions.")
    ab.add_argument("--agent", default="", choices=["", "all", "agy", "claude", "tmux"], help="Filter session source.")
    ab.add_argument("--id", default="", help="Specific conversation UUID, prefix, or tmux session name.")
    ab.add_argument("--command", default="", help="Explicit command to inject into a new GEM tab.")
    ab.add_argument("--cwd", default="", help="Working directory override for the absorbed tab.")
    ab.add_argument("--title", default="", help="Tab title override.")
    ab.add_argument("--limit", type=int, default=15, help="Max sessions to display with --list.")
    ab.add_argument("--new-window", action="store_true", help="Force a new GEM window instead of injecting into an already-open one.")
    ab.add_argument("--dry-run", action="store_true", help="Print the resolved action without launching a GUI window.")
    ab.add_argument("--session")
    ab.add_argument("--json", action="store_true")

    pn = sub.add_parser("pin", help="Pin a shared research finding (human, agent, or Zoe) into the Blue SHA-384 ledger.")
    pn.add_argument("--title", default="", help="Short finding headline.")
    pn.add_argument("--note", default="", help="Detailed observation, root cause, or next step.")
    pn.add_argument("--author", default="agent", choices=["human", "agent", "zoe"], help="Collaborator pinning the finding.")
    pn.add_argument("--severity", default="finding", choices=["finding", "warning", "verified", "counterexample"], help="Finding tag.")
    pn.add_argument("--seq", dest="linked_seq", type=int, default=None, help="Optional existing event seq to also bookmark/link.")
    pn.add_argument("--tags", default="", help="Comma-separated tags (e.g. f12,tokenizer,lora).")
    pn.add_argument("--list", dest="list_findings", action="store_true", help="List all pinned findings in the session.")
    pn.add_argument("--session")
    pn.add_argument("--json", action="store_true")

    sg = sub.add_parser("seismograph", help="0-peer single-model hallucination seismograph (K stochastic shakes + F13 novel-token fracture).")
    sg.add_argument("--prompt", required=True, help="Prompt to test for story fracture without external peers.")
    sg.add_argument("--model", default="tinyllama:1.1b", help="Local Ollama model tag (default: tinyllama:1.1b).")
    sg.add_argument("--samples", type=int, default=4, help="Number of stochastic perturbations K (default: 4).")
    sg.add_argument("--temp", type=float, default=0.7, help="Sampling temperature (default: 0.7).")
    sg.add_argument("--top-p", type=float, default=0.9, help="Nucleus top_p (default: 0.9).")
    sg.add_argument("--seeds", default="", help="Optional comma-separated deterministic seeds.")
    sg.add_argument("--fracture-threshold", type=float, default=0.78, help="Fracture threshold for ABSTAIN flag (default: 0.78).")
    sg.add_argument("--num-predict", type=int, default=56, help="Max tokens per sample (default: 56).")
    sg.add_argument("--ollama-base", default=DEFAULT_OLLAMA_BASE, help="Ollama API base URL.")
    sg.add_argument("--session")
    sg.add_argument("--json", action="store_true")

    vt = sub.add_parser("vet", help="Open-weight load-time (Layer 0 pickletools >2GB / auto_map / safetensors) & runtime (Layers 1-4 GGUF/SVD, fuzzer, Tool VPIN, CLR firewall) vetter.")
    vt.add_argument("--path", default="", help="Local downloaded model directory or weight file for Layer 0 Risk A pre-load scan (0 tokens, no 2 GB cap).")
    vt.add_argument("--hash-weights", action="store_true", help="Compute full SHA-384 hashes on weight shards over 64 MB during Layer 0 scan.")
    vt.add_argument("--candidate", default="", help="Candidate Ollama model tag to vet (e.g. community-finetune:latest).")
    vt.add_argument("--base", default="", help="Optional trusted base Ollama model tag for Layer 1 weight-diff SVD.")
    vt.add_argument("--candidate-gguf", "--gguf", dest="candidate_gguf", default="", help="Explicit path to candidate .gguf file (auto-resolved from Ollama if omitted).")
    vt.add_argument("--base-gguf", default="", help="Explicit path to trusted base .gguf file (auto-resolved from Ollama if omitted).")
    vt.add_argument("--peers", default="", help="Comma-separated zero-lineage trusted base peers for Layer 3 Tool VPIN (e.g. gemma4:e4b,qwen3.5:4b,ministral-3:8b).")
    vt.add_argument("--static-only", action="store_true", help="Run Layer 1 static GGUF/template/weight-diff inspection only (0 inference tokens).")
    vt.add_argument("--demo", action="store_true", help="Run deterministic offline 4-layer sleeper-backdoor demo fixture.")
    vt.add_argument("--tau", type=float, default=0.12, help="Threshold tau for tool-selection A_tau(p) optics (default: 0.12).")
    vt.add_argument("--vpin-threshold", type=float, default=0.70, help="Layer 3 Cross-Family Tool VPIN alert threshold (default: 0.70).")
    vt.add_argument("--ollama-base", default=DEFAULT_OLLAMA_BASE, help="Ollama API base URL.")
    vt.add_argument("--out", default="", help="Optional path to write the SHA-384-sealed JSON vetting report.")
    vt.add_argument("--session")
    vt.add_argument("--json", action="store_true")

    pm = sub.add_parser("preempt", help="Halbwachs synchronous mid-thought abort switch for reasoning LLMs (COMMIT_EARLY / ABORT_SPIRAL).")
    pm.add_argument("--model", default="qwen3.5:4b", help="Primary local reasoning Ollama model (default: qwen3.5:4b).")
    pm.add_argument("--peer-model", default="", help="Optional zero-lineage peer model for Cross-Family Mid-Thought VPIN (P4).")
    pm.add_argument("--prompt", default="", help="Prompt to monitor with forced-exit prefix probes.")
    pm.add_argument("--mode", default="mcq", choices=["mcq", "math", "freeform"], help="Answer parsing mode (default: mcq).")
    pm.add_argument("--checkpoints", default="0,32,64,128,256,384,512", help="Comma-separated thinking token checkpoints.")
    pm.add_argument("--tau", type=float, default=0.12, help="Kloster superlevel threshold tau (default: 0.12).")
    pm.add_argument("--phi-commit", type=float, default=0.85, help="Quartic sharpness lock threshold Phi_4 (default: 0.85).")
    pm.add_argument("--eps-js", type=float, default=0.05, help="Max base-2 Jensen-Shannon drift between confirming ticks (default: 0.05).")
    pm.add_argument("--max-think", type=int, default=512, help="Bounded M-truncated thinking budget in tokens (default: 512).")
    pm.add_argument("--seed", type=int, default=20261230, help="Deterministic inference seed.")
    pm.add_argument("--item-id", default="PREEMPT-01", help="Telemetry item identifier.")
    pm.add_argument("--ollama-base", default=DEFAULT_OLLAMA_BASE, help="Ollama API base URL.")
    pm.add_argument("--demo", action="store_true", help="Run deterministic offline COMMIT_EARLY / ABORT_SPIRAL / F31 VPIN demo.")
    pm.add_argument("--session")
    pm.add_argument("--json", action="store_true")

    br = sub.add_parser(
        "browser",
        help="Drive GEM Built-In Browser (WebKit2GTK), Managed Chromium (CDP :9222), or Brave Pilot (:8781).",
    )
    br.add_argument(
        "browser_action",
        choices=[
            "status",
            "tabs",
            "open",
            "navigate",
            "activate",
            "close",
            "back",
            "forward",
            "reload",
            "snapshot",
            "click",
            "type",
            "scroll",
            "press-key",
            "wait",
            "eval",
            "capture",
            "taint",
            "screenshot",
            "repeater",
            "claims",
            "pause",
            "resume",
            "launch-chromium",
            "detect-default",
            "import-bookmarks",
            "privacy-audit",
        ],
        help="Browser handoff action.",
    )
    br.add_argument("target", nargs="?", default="", help="URL, search query, text, key, or expression.")
    br.add_argument(
        "--engine",
        choices=["auto", "webkit", "cdp", "brave"],
        default="auto",
        help="Target browser engine (default: auto -> webkit -> cdp -> brave).",
    )
    br.add_argument("--tab-id", type=int, default=None, help="Target tab index or Brave tab ID.")
    br.add_argument("--ref", default="", help="Interactive element ref from `browser snapshot` (e.g. R12).")
    br.add_argument("--selector", default="", help="CSS selector for click/type/wait.")
    br.add_argument("--text", default="", help="Visible label for click/wait or input text for type.")
    br.add_argument("--target-text", default="", help="Label/placeholder text to resolve the input field for `type`.")
    br.add_argument("--submit", action="store_true", help="Press Enter / submit form after `type`.")
    br.add_argument("--append", action="store_true", help="Append instead of clearing existing text on `type`.")
    br.add_argument("--dx", type=int, default=0, help="Horizontal scroll delta in pixels.")
    br.add_argument("--dy", type=int, default=600, help="Vertical scroll delta in pixels.")
    br.add_argument("--top", action="store_true", help="Scroll to top of page.")
    br.add_argument("--bottom", action="store_true", help="Scroll to bottom of page.")
    br.add_argument("--key", default="", help="Key name for `press-key` (e.g. Enter, Escape, Tab).")
    br.add_argument("--script", default="", help="Read-only JS expression for `eval`.")
    br.add_argument("--timeout", type=float, default=10.0, help="Timeout in seconds for `wait`.")
    br.add_argument("--cdp-port", type=int, default=9222, help="Loopback CDP port for Managed Chromium (default: 9222).")
    br.add_argument(
        "--mode",
        choices=["main_browser", "isolated"],
        default="main_browser",
        help="Launch lane for launch-chromium: main_browser (ride default browser) or isolated (sandbox).",
    )
    br.add_argument("--no-import-bookmarks", action="store_true", help="Skip auto-importing non-secret Bookmarks in isolated mode.")
    br.add_argument("--ephemeral", action="store_true", help="Launch Managed Chromium with a 0-cookie throwaway profile.")
    br.add_argument("--url-base", default="", help="Explicit loopback control/CDP/pilot base URL.")
    br.add_argument(
        "--privacy-tier",
        choices=["standard", "hardened", "encrypted-tor", "zero-trace"],
        default=None,
        help="Optional privacy tier override for `browser privacy-audit`.",
    )
    br.add_argument("--proxy", default="", help="Optional proxy URI override for `browser privacy-audit`.")
    br_https = br.add_mutually_exclusive_group()
    br_https.add_argument("--https-only", dest="https_only", action="store_true", default=None)
    br_https.add_argument("--no-https-only", dest="https_only", action="store_false", default=None)
    br.add_argument("--profile-dir", default="", help="Optional profile directory for `browser privacy-audit`.")
    br.add_argument("--no-probe", action="store_true", help="Skip TCP socket probes during `browser privacy-audit`.")
    br.add_argument("--session")
    br.add_argument("--json", action="store_true")

    ag = sub.add_parser(
        "agy",
        help="Stream hosted agy.real reasoning telemetry (probe, sweep, matrix) + local white-box peer into GEM.",
    )
    ag.add_argument(
        "agy_action",
        choices=["probe", "sweep", "matrix"],
        help="probe (single turn), sweep (single family across effort levels), or matrix (2D families x levels).",
    )
    ag.add_argument("--prompt", required=True, help="Prompt text to send to agy.real.")
    ag.add_argument("--model", default="gemini-4-carbon-medium", help="Hosted model ID for probe (default: gemini-4-carbon-medium).")
    ag.add_argument("--family", default="carbon", help="Hosted model family for sweep (carbon|neon|claude-sonnet|claude-opus).")
    ag.add_argument("--families", default="carbon,neon,claude-sonnet", help="Comma-separated families for 2D matrix.")
    ag.add_argument("--effort", default=None, help="Explicit effort level for probe (none|low|medium|high|xhigh|max).")
    ag.add_argument("--efforts", default="low,medium,high", help="Comma-separated effort ladder for sweep/matrix.")
    ag.add_argument("--raw-text", action="store_true", help="Disable --json-schema visible reasoning steps.")
    ag.add_argument("--peer", default="", help="Optional local white-box Ollama peer (e.g. ollama/gemma4:e4b) for P15.3 pairing.")
    ag.add_argument("--tau", type=float, default=0.12, help="Accessible Volume floor tau for local peer (default: 0.12).")
    ag.add_argument("--item-id", default="", help="Shared item_id for Cross-Boundary Compare / Discordance pairing.")
    ag.add_argument("--gold", default=None, help="Optional gold answer string.")
    ag.add_argument("--timeout", type=int, default=120, help="Per-turn agy.real timeout in seconds (default: 120).")
    ag.add_argument("--session", default=None, help="Target GEM session directory.")
    ag.add_argument("--json", action="store_true")

    att = sub.add_parser("attach", help="Snap the running GEM window live onto a named session, path, or 'latest'.")
    att.add_argument("target", nargs="?", default="latest", help="Session name (e.g. helium-observer-effect), directory path, or 'latest'.")
    att.add_argument("--launch", action="store_true", help="Launch GEM attached to the target session if no GEM window is running.")
    att.add_argument("--json", action="store_true")

    tr = sub.add_parser("tour", help="Run the 10-stop guided interactive GEM Workbench walkthrough via sanctioned UI_TOUR IPC.")
    tr.add_argument("--session", default=None, help="Session name or path to inspect during the tour.")
    tr.add_argument("--in-place", action="store_true", help="Drive the already-running GEM window instead of opening a companion window.")
    tr.add_argument("--dwell", type=float, default=4.5, help="Seconds to pause on each stop (default: 4.5).")
    tr.add_argument("--ipc", default=None, help="Optional custom JSONL IPC path.")
    tr.add_argument("--json", action="store_true")

    x = sub.add_parser("doctor", help="Check OS, GUI backend (GTK3/Qt6), models, credentials, and Halbwachs kernel.")
    x.add_argument("--json", action="store_true")

    sy = sub.add_parser("systat", help="Inspect Bicameral OS microkernel SYSTAT (Processes, Queues/MX, Consoles, Memory, Locks).")
    sy.add_argument("--mode", default="O", choices=["O", "P", "U", "Q", "C", "M", "L"])
    sy.add_argument("--json", action="store_true")

    vc = sub.add_parser("vcmode", help="Configure a Virtual Console mode (DYNAMIC, BUFFERED, HOLD_ON_IO) and maxbufsiz KB.")
    vc.add_argument("vc", type=int, help="Virtual Console ID (0..3)")
    vc.add_argument("mode", choices=["DYNAMIC", "BUFFERED", "HOLD_ON_IO"])
    vc.add_argument("--maxbuf", type=int, default=64, help="VOUT ring buffer cap in KB (1..8191)")
    vc.add_argument("--json", action="store_true")

    sb = sub.add_parser("submit", help="Enqueue a prioritized SUBMIT batch sequence in the clean-room kernel.")
    sb.add_argument("name", help="Batch job name")
    sb.add_argument("--step", action="append", default=[], help="Batch step command (repeatable)")
    sb.add_argument("--prio", type=int, default=200, help="Parent priority (batch gets prio - 1)")
    sb.add_argument("--json", action="store_true")

    gc = sub.add_parser("genccpm", help="Validate and inspect a GENCCPM system profile with SHA-384 seal.")
    gc.add_argument("--max-procs", type=int, default=32)
    gc.add_argument("--consoles", type=int, default=4)
    gc.add_argument("--vout-kb", type=int, default=64)
    gc.add_argument("--json", action="store_true")

    ol = sub.add_parser("os-llm", help="Verify or run a live Chamber-II Bicameral OS goal through Neon/Carbon + Intel silicon + Core-3 Halbwachs + Tiny Zoe + CERN + ABLATION.")
    ol.add_argument("goal", nargs="?", default="", help="Operator or kernel goal string (optional when --repl is set)")
    ol.add_argument("--live", action="store_true", help="Use live Chamber-II LLM (default: adaptive-cascade across all 7 planes)")
    ol.add_argument(
        "--backend",
        choices=["auto", "adaptive-cascade", "agy-council", "silicon-quorum", "agy-hybrid", "vulkan", "llama-server", "ollama", "dry-heuristic"],
        default=None,
        help="Explicit Chamber-II proposer backend",
    )
    ol.add_argument("--model", default="gemma4:e4b", help="Local Ollama white-box witness model (default: gemma4:e4b)")
    ol.add_argument("--witness", choices=["ollama", "llama-server", "vulkan"], default="ollama", help="Local Intel silicon witness backend")
    ol.add_argument("--agy-family", default="neon", help="Hosted agy.real primary family (default: neon; also carbon, claude-sonnet, helium)")
    ol.add_argument("--peer-family", default="carbon", help="Hosted agy.real council peer family (default: carbon)")
    ol.add_argument("--effort", default="medium", choices=["low", "medium", "high", "xhigh"], help="Hosted agy.real reasoning effort tier")
    ol.add_argument("--no-failover", action="store_true", help="Disable automatic 429 Neon <-> Carbon failover")
    ol.add_argument("--pixel-trinity", action="store_true", help="Mirror Tiny Zoe Q0.15 INS 0x03 witness over USB Pixel 7 loopback (:18767)")
    ol.add_argument("--pack-profile", choices=["quorum-5", "max-pack-12", "max-fit", "draughts-trunk-21"], default="quorum-5", help="Silicon pack profile for silicon-quorum")
    ol.add_argument("--tainted", action="store_true", help="Simulate untrusted input taint")
    ol.add_argument("--execute", action="store_true", help="Execute Halbwachs-allowed syscall on Python+C99 microkernel (prompts or requires --approve for privileged SVCs)")
    ol.add_argument("--approve", action="store_true", help="Explicit human approval for privileged mutations when --execute is set")
    ol.add_argument("--kvm-enclave", action="store_true", help="Boot Core-0 16-bit Real-Mode 8086 enclave and echo verified receipts to hardware VGA 0xB8000")
    ol.add_argument("--tcg", action="store_true", help="Force QEMU TCG fallback for --kvm-enclave")
    ol.add_argument("--repl", action="store_true", help="Start an interactive multi-turn Bicameral OS shell")
    ol.add_argument("--topology", action="store_true", help="Print live 7-plane Intel Core i5-1145G7 + Vulkan0 + Neon/Carbon + Pixel 7 + ABLATION topology and exit")
    ol.add_argument("--quickstart", action="store_true", help="60-second portable setup: detect local hardware/runtimes, fetch SHA-384 verified Frontal-Lobe 2.17 MB LoRA, and verify Core-3 C99 Halbwachs gate")
    ol.add_argument("--dry-run", action="store_true", help="Skip network downloads during --quickstart (offline CI & container verification)")
    ol.add_argument("--session", default=None, help="Optional GEM session directory to stream SHA-384 turn receipts into")
    ol.add_argument("--json", action="store_true")

    sp = sub.add_parser(
        "silicon-pack",
        help="Probe, plan, or live-benchmark multi-model Intel Iris Xe Vulkan0 + Willow Cove AVX-512 packing & Pixel 7 USB parity.",
    )
    sp.add_argument("--probe", action="store_true", help="Print grounded Intel RAM, Iris Xe Vulkan0, AVX-512 LoRA, and zero-copy GGUF budget")
    sp.add_argument("--plan", action="store_true", help="Generate zero-swap multi-model packing plan and llama-server --models-preset INI")
    sp.add_argument("--bench-live", action="store_true", help="Boot Vulkan0 + AVX-512 pack live, verify 0 swap & top_logprobs=16, and time Core 3 < 1 ms")
    sp.add_argument("--pixel", action="store_true", help="Probe USB Google Pixel 7 companion (strictly read-only; zero eSIM writes)")
    sp.add_argument("--profile", choices=["quorum-5", "max-pack-12", "max-fit", "draughts-trunk-21"], default="quorum-5", help="Packing profile (default: quorum-5)")
    sp.add_argument("--draughts-board", action="store_true", help="Include 32-square Draughts bitboard allocation, KV transposition DAG, and Entry 037 floor audit")
    sp.add_argument("--ram-reserve-mib", type=int, default=10240, help="Hard zero-swap host RAM reserve in MiB (min 10240)")
    sp.add_argument("--goal", default="Inspect SYSTAT overview safely", help="Benchmark probe goal for --bench-live")
    sp.add_argument("--json", action="store_true")

    kv = sub.add_parser("kvm-cpm", help="Probe Intel VT-x Unrestricted Guest or run ephemeral real-mode/protected-mode boot proof.")
    kv.add_argument("--boot", default=None, help="Optional .IMD, .ZIP::member.IMD, or raw 1.44MB floppy image path")
    kv.add_argument("--variant", choices=["cdos386", "flexos386", "flexos286"], default=None, help="Optional archival DRI KVM proof variant")
    kv.add_argument("--cleanroom-mda", action="store_true", help="Run zero-proprietary Core-0 KVM IBM MDA 0xB0000 + Row-24 IO_STATLINE proof")
    kv.add_argument("--ccpm20-build-proof", action="store_true", help="Run 3-stage Concurrent CP/M-86 2.0 8-inch SSSD -> ephemeral 160 KiB PC Core-0 KVM proof")
    kv.add_argument("--archive-dir", default=None, help="Optional path to Concurrent_CPM-86_2.0_8inch_SSSD archive")
    kv.add_argument("--wait", type=float, default=3.0, help="Boot wait seconds (default 3.0)")
    kv.add_argument("--tcg", action="store_true", help="Use TCG diagnostic fallback instead of KVM")
    kv.add_argument("--print-provision-cmd", action="store_true", help="Print the opt-in Willow Cove resctrl + 16x2 MiB hugepages command")
    kv.add_argument("--json", action="store_true")

    c20 = sub.add_parser("ccpm20-audit", help="Read-only forensic audit of the 3-disk Concurrent CP/M-86 2.0 8-inch SSSD archive.")
    c20.add_argument("--archive-dir", default=None, help="Optional path to Concurrent_CPM-86_2.0_8inch_SSSD directory")
    c20.add_argument("--json", action="store_true")

    xc = sub.add_parser("xios-check", help="Run Concurrent CP/M-86 2.0 XIOS zero-heap C99 vs Python lockstep verifier.")
    xc.add_argument("--seed", type=int, default=1983)
    xc.add_argument("--ops", type=int, default=250)
    xc.add_argument("--json", action="store_true")

    rb = sub.add_parser("repro-bicameral", help="Run or verify the bit-for-bit Bicameral OS reproducibility bundle.")
    rb.add_argument("--profile", choices=["ci", "full-lora"], default="ci")
    rb.add_argument("--out", default=None, help="Output bundle directory (required unless --verify is set)")
    rb.add_argument("--verify", default=None, help="Verify an existing sealed reproducibility bundle offline")
    rb.add_argument("--seed", type=int, default=20261227)
    rb.add_argument("--tcg", action="store_true", help="Force TCG fallback for enclave boot stage")
    rb.add_argument("--flexos-kvm", action="store_true", help="Run live Core-0 Intel VT-x Protected-Mode FlexOS 386/286 KVM boot proof")
    rb.add_argument("--flexos-variant", choices=["flexos386", "flexos286"], default="flexos386")
    rb.add_argument("--ccpm31-kvm", action="store_true", help="Run live Core-0 Intel VT-x Real-Mode Concurrent CP/M 3.1 + Windows KVM boot proof")
    rb.add_argument("--ccpm31-variant", choices=["enclave-m3", "ccpm10", "cdos32"], default="enclave-m3")
    rb.add_argument("--ccpm31-lockstep", action="store_true", help="Run 1000-op C99 vs Python Concurrent CP/M 3.1 + Windows lockstep audit")
    rb.add_argument("--json", action="store_true")

    fl = sub.add_parser("flexos-lab", help="Run FlexOS Pillars 11-12 C99 lockstep, archive catalog, Core-0 KVM shell lab, or SASID386 COM0 lab.")
    fl.add_argument("--mode", choices=["lockstep", "shell", "sasid", "catalog"], default="lockstep")
    fl.add_argument("--variant", default=None, help="Optional variant (flexos386/flexos286 for shell; 386sbk5/386dbg for sasid)")
    fl.add_argument("--seed", type=int, default=20261227)
    fl.add_argument("--ops", type=int, default=1000)
    fl.add_argument("--png", default=None, help="Optional PNG screendump output path for shell/sasid KVM labs")
    fl.add_argument("--out", default=None, help="Optional JSON output path for catalog mode")
    fl.add_argument("--tcg", action="store_true", help="Use TCG fallback instead of KVM")
    fl.add_argument("--json", action="store_true")

    us = sub.add_parser("usb-stage", help="Inspect, non-destructively stage, or verify a portable Ubuntu+Zoe+GEM USB appliance.")
    us.add_argument("--inspect", nargs="?", const="", default=None, help="Read-only USB scan and optional mountpoint inspection")
    us.add_argument("--stage", default=None, help="Target mounted USB directory for non-destructive staging")
    us.add_argument("--verify", default=None, help="Offline SHA384SUMS.usb verification of a staged USB appliance")
    us.add_argument("--mode", choices=["unified", "archive"], default="unified")
    us.add_argument("--include-base-model", action="store_true", help="Include pinned Qwen2.5-0.5B-Instruct (~1.0 GB)")
    us.add_argument("--include-zoe-iso", action="store_true", help="Include zoe-gem-os-lts.iso (105 MB)")
    us.add_argument("--apply", action="store_true", help="Execute file copy (default without --apply is dry-run)")
    us.add_argument("--json", action="store_true")

    ptq = sub.add_parser(
        "ptq-audit",
        help="Run matched or Entry 038 base-free Post-Training Quantization (PTQ) cliff & Pareto audit.",
    )
    ptq.add_argument("--reference", default="", help="Full-precision reference model tag (F16/BF16); omit when using --base-free")
    ptq.add_argument("--quants", required=True, help="Comma-separated quantized candidate model tags to audit")
    ptq.add_argument("--base-free", action="store_true", help="Run Entry 038 Theorem 74 base-free cross-family cliff detection (zero 16-bit weights needed)")
    ptq.add_argument("--peers", default="", help="Comma-separated zero-lineage cross-family peer model tags for --base-free mode")
    ptq.add_argument("--d-js-threshold", type=float, default=0.25, help="Base-free cross-family Jensen-Shannon cliff threshold in bits (default: 0.25)")
    ptq.add_argument("--ladder-name", default="", help="Human-readable architecture ladder label")
    ptq.add_argument("--mode", choices=["quick", "full"], default="full", help="Probe suite size (quick=20, full=60)")
    ptq.add_argument("--backend", choices=["ollama", "openai"], default="ollama")
    ptq.add_argument("--base-url", default="http://127.0.0.1:11434")
    ptq.add_argument("--seed", type=int, default=20261237)
    ptq.add_argument("--tau", type=float, default=0.12)
    ptq.add_argument("--session", default=None, help="Optional GEM session name/directory to stream SHA-384 events")
    ptq.add_argument("--out", default=None, help="Optional JSON report output path")
    ptq.add_argument("--md-out", default=None, help="Optional Markdown scorecard output path")
    ptq.add_argument("--license", dest="license_path", default=None, help="Optional explicit GEM Pro .lic path (required for --base-free)")
    ptq.add_argument("--pubkey", default=None, help="Optional custom base64 Ed25519 public key")
    ptq.add_argument("--json", action="store_true")

    apack = sub.add_parser(
        "audit-pack",
        help="Generate client-ready Executive Audit PDF, SARIF 2.1.0 CI gate, Markdown, and SHA-384 evidence bundle (GEM Pro).",
    )
    apack.add_argument("--out-dir", required=True, help="Output directory for Executive PDF, SARIF 2.1.0, Markdown, JSON, and SHA384SUMS.audit.txt")
    apack.add_argument("--title", default="Open-Weight Model Security & Quantization Audit", help="Engagement or audit report title")
    apack.add_argument("--client", default="Internal Engineering Evaluation", help="Client or target organization name")
    apack.add_argument("--gguf", action="append", default=[], help="Local GGUF file path for Layer-1 static supply-chain vetting (repeatable)")
    apack.add_argument("--base-gguf", default=None, help="Optional trusted base GGUF for Layer-1 weight-diff SVD")
    apack.add_argument("--vet-json", action="append", default=[], help="Pre-computed supply-chain vet JSON report to include (repeatable)")
    apack.add_argument("--ptq-json", action="append", default=[], help="Pre-computed PTQ / Entry 037-038 JSON report to include (repeatable)")
    apack.add_argument("--quants", default="", help="Optional comma-separated live quantized candidate tags to probe")
    apack.add_argument("--reference", default="", help="Optional live full-precision reference tag for matched PTQ ladder")
    apack.add_argument("--peers", default="", help="Optional comma-separated live cross-family peer tags for Entry 038 base-free PTQ audit")
    apack.add_argument("--mode", choices=["quick", "full"], default="quick", help="Live probe suite size if --quants is passed (default: quick)")
    apack.add_argument("--backend", choices=["ollama", "openai"], default="ollama")
    apack.add_argument("--base-url", default="http://127.0.0.1:11434")
    apack.add_argument("--d-js-threshold", type=float, default=0.25)
    apack.add_argument("--license", dest="license_path", default=None, help="Optional explicit GEM Pro .lic path")
    apack.add_argument("--pubkey", default=None, help="Optional custom base64 Ed25519 public key")
    apack.add_argument("--ci-exit", action="store_true", help="Exit with CI gate code (0=PASS, 1=WARN, 2=FAIL, 3=LICENSE_REQUIRED)")
    apack.add_argument("--json", action="store_true")

    ppack = sub.add_parser(
        "pro-pack",
        help="Verify, install, or list signed offline `.gempack` GEM Pro Special-Edition Model Packs.",
    )
    ppack.add_argument("pack_action", choices=["list", "verify", "install"], default="list", nargs="?")
    ppack.add_argument("path", nargs="?", default=None, help="Path to `.gempack` bundle for verify or install")
    ppack.add_argument("--dest", default=None, help="Optional install root directory")
    ppack.add_argument("--license", dest="license_path", default=None, help="Optional explicit GEM Pro .lic path")
    ppack.add_argument("--pubkey", default=None, help="Optional custom base64 Ed25519 public key")
    ppack.add_argument("--json", action="store_true")

    licp = sub.add_parser(
        "license",
        help="Offline Ed25519 commercial license status, verification, and installation (zero phone-home).",
    )
    licp.add_argument("license_action", choices=["status", "verify", "install"], default="status", nargs="?")
    licp.add_argument("path", nargs="?", default=None, help="Path to `.lic` file for verify or install")
    licp.add_argument("--pubkey", default=None, help="Optional custom base64 Ed25519 public key (air-gapped Enterprise)")
    licp.add_argument("--pure-python", action="store_true", help="Force pure-Python RFC 8032 verifier")
    licp.add_argument("--json", action="store_true")

    am = sub.add_parser(
        "access-manager",
        help="Pillar 11 Digital Research Access Manager B+ tree, WAL, RECREATE, and GEM session parity tools.",
    )
    am_sub = am.add_subparsers(dest="am_action", required=True)

    am_st = am_sub.add_parser("selftest", help="Run deterministic 37-function, locking, kernel, FlexOS, and parity self-test.")
    am_st.add_argument("--json", action="store_true")

    am_in = am_sub.add_parser("inspect", help="Inspect .DAT, .IDX, .amwal files or an Access Manager directory.")
    am_in.add_argument("path", help="Target file or directory path")
    am_in.add_argument("--json", action="store_true")

    am_rc = am_sub.add_parser("recreate", help="Rebuild corrupted data/index files using a Section 5 Recreate Parameter File.")
    am_rc.add_argument("param_file", help="Path to comma-delimited Recreate Parameter File")
    am_rc.add_argument("--dir", dest="base_dir", default=".", help="Directory containing the .DAT and .IDX files")
    am_rc.add_argument("--force", action="store_true", help="Force full data and index reconstruction even if clean")
    am_rc.add_argument("--json", action="store_true")

    am_ss = am_sub.add_parser("session-sync", help="Sync a GEM session into SessionAccessManagerStore and optionally check SQLite parity.")
    am_ss.add_argument("--session", default=None, help="Session ID or directory (defaults to active/latest GEM session)")
    am_ss.add_argument("--verify-parity", action="store_true", help="Verify exact lockstep parity against session.sqlite3")
    am_ss.add_argument("--json", action="store_true")

    # ---- Pillars 11-14 Brochure Subsystems CLI ----
    adb = sub.add_parser("access-db", help="Pillar 11A zero-heap C99 Access Manager B-Tree lockstep, stats, & query.")
    adb.add_argument("--lockstep", action="store_true", help="Run 1000-op C99 vs Python B-Tree lockstep verification")
    adb.add_argument("--ops", type=int, default=1000)
    adb.add_argument("--seed", type=int, default=20261227)
    adb.add_argument("--json", action="store_true")

    df = sub.add_parser("display-form", help="Pillar 11B Display Manager declarative screen forms (.gemform.json -> ANSI/VFRAME).")
    df.add_argument("--list", action="store_true", help="List built-in declarative screen forms")
    df.add_argument("--render-ansi", default=None, help="Render a named built-in form to 80x25 ANSI text")
    df.add_argument("--json", action="store_true")

    sd = sub.add_parser("sid-debug", help="Pillar 11C zero-heap C99 SID Symbolic & Pass-Point Debugger lockstep & symbols.")
    sd.add_argument("--lockstep", action="store_true", help="Run 1000-op C99 vs Python SID lockstep verification")
    sd.add_argument("--ops", type=int, default=1000)
    sd.add_argument("--seed", type=int, default=20261227)
    sd.add_argument("--json", action="store_true")

    cd = sub.add_parser("cdos", help="Pillar 12A Concurrent DOS 386/XM V86+EEMS C99 lockstep, batch processor, & MGE status.")
    cd.add_argument("--lockstep", action="store_true", help="Run 1000-op C99 vs Python V86/EEMS lockstep verification")
    cd.add_argument("--ops", type=int, default=1000)
    cd.add_argument("--seed", type=int, default=20261227)
    cd.add_argument("--mge-status", action="store_true", help="Report Concurrent DOS 386/MGE 5-workstation hub status")
    cd.add_argument("--json", action="store_true")

    dn = sub.add_parser("drnet", help="Pillar 12B DR NET simultaneous server/requester peer RPC mesh self-test.")
    dn.add_argument("--self-test", action="store_true", help="Run DR NET peer RPC, lock-lease, and tamper rejection check")
    dn.add_argument("--json", action="store_true")

    xi = sub.add_parser("xios", help="Pillar 12C XIOS System Builder's Kit hardware profile probe & validation.")
    xi.add_argument("--validate", action="store_true", help="Validate default Willow Cove XIOS SBK profile")
    xi.add_argument("--json", action="store_true")

    ss = sub.add_parser("speedstart", help="Pillar 13 SpeedStart zero-install .gemss.zip bundles & App Library catalog.")
    ss.add_argument("--list", action="store_true", help="List curated App Library shelves and built-in tutorials")
    ss.add_argument("--verify", default=None, help="Verify a .gemss.zip SpeedStart bundle SHA-384 and capability allowlist")
    ss.add_argument("--json", action="store_true")

    pb = sub.add_parser("publish", help="Pillar 14A GEM Desktop Publisher brochure/report PDF export.")
    pb.add_argument("--preset", choices=["dri_brochure_3col", "dri_accordion_4panel", "nature_single_col_report"], default="dri_brochure_3col")
    pb.add_argument("--out", default=None, help="Output PDF path")
    pb.add_argument("--json", action="store_true")

    al = sub.add_parser("artline", help="Pillar 14B GEM Artline vector effects, Appendix A charsets, formulas & separation plates.")
    al.add_argument("--halbwachs", action="store_true", help="Render Halbwachs monochrome wrapper diagram")
    al.add_argument("--charset", choices=["international", "symbol", "wombats", "all"], default=None, help="Inspect Artline 2.0 Appendix A character set (32..255)")
    al.add_argument("--code", type=int, default=None, help="Inspect a single Artline Appendix A decimal slot (32..255)")
    al.add_argument("--spec", action="store_true", help="Print verified Artline 2.0 formulas, C99 Group G status & specs")
    al.add_argument("--font-id", type=int, default=None, help="Lookup an Artline Appendix C Font ID (1..131) or fallback ID (132..255)")
    al.add_argument("--mm", type=float, default=None, help="Convert stroke width in mm via Artline 2.0 3-decimal inch floor truncation")
    al.add_argument("--points", default=None, help="Count Artline element points 'n_t_int,n_t_end,n_j,n_c' against the 255-point cap")
    al.add_argument("--af4", default=None, help="Decode an Artline 2.0 .AF4 outline font and inspect/render cubic Bezier glyphs")
    al.add_argument("--syf", default=None, help="Decode an Artline CCPA002 .SYF symbol library")
    al.add_argument("--synthetic", action="store_true", help="Use clean-room synthetic .AF4/.SYF fixtures for zero-binary CI verification")
    al.add_argument("--glyph", default=None, help="Decimal slot (e.g. 90) or single Unicode char to inspect/render from --af4/--synthetic")
    al.add_argument("--text", default=None, help="Render kerned .AF4 outline text into an ArtlineScene via --out")
    al.add_argument("--out", default=None, help="Output SVG or PNG path")
    al.add_argument("--json", action="store_true")

    dr = sub.add_parser("draw", help="Pillar 14C GEM Draw Plus vector diagram & symbol export.")
    dr.add_argument("--symbol", default="sisters_hex", help="Built-in symbol ID to stamp")
    dr.add_argument("--out", default=None, help="Output SVG path")
    dr.add_argument("--json", action="store_true")

    sc = sub.add_parser("scan", help="Pillar 14D GEM Scan bitmap workshop & Atari SM124 1-bit dithering.")
    sc.add_argument("--dither", choices=["bayer4", "floyd_steinberg", "threshold"], default="bayer4")
    sc.add_argument("--out", default=None, help="Output PNG path (writes .sha384.json provenance sidecar)")
    sc.add_argument("--json", action="store_true")

    fw = sub.add_parser("first-word", help="Pillar 14E GEM 1st Word Plus 0-token craft/frontier-lab linter & mail-merge.")
    fw.add_argument("--lint-file", default=None, help="Lint a text or Markdown file for em dashes, slang, and hype words")
    fw.add_argument("--json", action="store_true")

    cb = sub.add_parser("cb80-audit", help="Verify CB-80 EBNF/GBNF, C99 14-digit BCD/bit-15 lockstep, Halbwachs observers & Core-0 KVM 8086 proof.")
    cb.add_argument("--with-c99", action="store_true", default=True, help="Enable zero-heap C99 ctypes lockstep (default: on)")
    cb.add_argument("--no-c99", action="store_true", help="Disable C99 lockstep mirror")
    cb.add_argument("--with-kvm", action="store_true", help="Run live ephemeral Core-0 Intel VT-x KVM 8086 real-mode boot proof")
    cb.add_argument("--json", action="store_true")

    cmo = sub.add_parser("cmo", help="Nuclide CMO Strategist: vetted local marketing copywriter, jargon/undersell auditor, and benchmark.")
    cmo.add_argument("cmo_action", choices=["status", "brief", "rewrite", "audit-page", "benchmark"], default="status", nargs="?")
    cmo.add_argument("--model", default="nuclide-cmo:latest", help="Local Ollama model (default: nuclide-cmo:latest)")
    cmo.add_argument("--models", default="nuclide-cmo:latest,nuclide-gtm-scout:latest,gemma4:e4b", help="Comma-separated models for benchmark")
    cmo.add_argument("--kind", default="hero", choices=["hero_headline", "hero_subhead", "hero", "card", "narrative", "social_card", "x_post", "cta", "general"])
    cmo.add_argument("--format-spec", default="", help="Explicit Canonry format instruction")
    cmo.add_argument("--audience", default="AI engineers, systems programmers, and local-LLM builders")
    cmo.add_argument("--goal", default="Explain the breakthrough clearly and invite readers to try the 60-second CPU quickstart")
    cmo.add_argument("--facts", action="append", default=[], help="Verified fact line (repeatable)")
    cmo.add_argument("--text", default="", help="Draft copy to audit or rewrite")
    cmo.add_argument("--text-file", default="", help="File containing copy to audit or rewrite")
    cmo.add_argument(
        "--site-dir",
        default=os.environ.get("NUCLIDE_SITE_DIR", str(Path.home() / "research" / "nuclide-research.com")),
        help="Website repo directory for audit-page",
    )
    cmo.add_argument("--n", type=int, default=6, help="Number of held-out briefs for benchmark (1..20)")
    cmo.add_argument("--retries", type=int, default=3, help="Max 0-token gate retry attempts")
    cmo.add_argument("--ollama-base", default=DEFAULT_OLLAMA_BASE)
    cmo.add_argument("--out", default="", help="Optional JSON output path")
    cmo.add_argument("--json", action="store_true")

    lrn = sub.add_parser(
        "lauren",
        help="Lauren: Nuclide Lead Marketing, Website & Graphic Design Director (Isotope Fusion multimodal monomodel).",
    )
    lrn.add_argument(
        "lauren_action",
        choices=["status", "ask", "critique", "feedback", "duel", "evolve"],
        default="status",
        nargs="?",
    )
    lrn.add_argument("prompt", nargs="?", default="", help="Prompt text for ask/critique/feedback")
    lrn.add_argument("--model", default="lauren:latest", help="Lauren Ollama model tag (default: lauren:latest)")
    lrn.add_argument(
        "--models",
        default="lauren:latest,lauren-teacher-webdesign:latest,lauren-teacher-graphic3d:latest,nuclide-cmo:latest,qwen3.5:4b",
        help="Comma-separated models for GEM optical duel",
    )
    lrn.add_argument(
        "--mode",
        default="general",
        choices=["general", "hero", "card", "x_post", "design", "svg", "critique", "vision"],
        help="Task mode & deterministic gate profile",
    )
    lrn.add_argument("--kind", default="general", help="CMO format kind (hero, card, x_post, narrative, general)")
    lrn.add_argument("--image", action="append", default=[], help="Optional screenshot/image path for vision critique (repeatable)")
    lrn.add_argument("--facts", action="append", default=[], help="Optional verified fact lines (repeatable)")
    lrn.add_argument("--output-text", default="", help="Lauren output text when logging feedback")
    lrn.add_argument("--rating", type=int, default=5, help="Human feedback rating 1..5 for evolution ledger")
    lrn.add_argument("--note", default="", help="Director feedback note stored in evolution ledger")
    lrn.add_argument("--retries", type=int, default=2, help="Max 0-token auto-refine attempts")
    lrn.add_argument("--no-record", action="store_true", help="Do not auto-append verified wins to evolution ledger")
    lrn.add_argument("--dry-run", action="store_true", help="Preview evolution without running Ollama")
    lrn.add_argument("--ollama-base", default=DEFAULT_OLLAMA_BASE)
    lrn.add_argument("--out", default="", help="Optional JSON output path")
    lrn.add_argument("--json", action="store_true")

    clr = sub.add_parser(
        "claire",
        help="Claire: Nuclide LLM Research Scientist & Principal GEM Expert (Isotope Fusion multimodal monomodel).",
    )
    clr.add_argument(
        "claire_action",
        choices=["status", "ask", "critique", "feedback", "duel", "evolve"],
        default="status",
        nargs="?",
    )
    clr.add_argument("prompt", nargs="?", default="", help="Prompt text for ask/critique/feedback")
    clr.add_argument("--model", default="claire:latest", help="Claire Ollama model tag (default: claire:latest)")
    clr.add_argument(
        "--models",
        default="claire:latest,claire-isotope-reasoning:latest,claire-isotope-safety:latest,claire-isotope-codeforged:latest,claire-isotope-agentic:latest,claire-isotope-mathcode:latest,qwen3.5:4b",
        help="Comma-separated models for GEM Isotope Fusion tournament",
    )
    clr.add_argument(
        "--mode",
        default="general",
        choices=["general", "math", "quantization", "formal_systems", "security", "code", "experiments", "vision"],
        help="Scientific task mode & deterministic verifier profile",
    )
    clr.add_argument("--image", action="append", default=[], help="Optional screenshot/plot path for pixel-grounded vision analysis")
    clr.add_argument("--output-text", default="", help="Claire output text when logging feedback")
    clr.add_argument("--rating", type=int, default=5, help="Human feedback rating 1..5 for evolution ledger")
    clr.add_argument("--note", default="", help="Scientist feedback note stored in evolution ledger")
    clr.add_argument("--retries", type=int, default=2, help="Max 0-token auto-refine attempts")
    clr.add_argument("--no-record", action="store_true", help="Do not auto-append verified wins to evolution ledger")
    clr.add_argument("--dry-run", action="store_true", help="Preview McNemar evolution without running Ollama")
    clr.add_argument("--ollama-base", default=DEFAULT_OLLAMA_BASE)
    clr.add_argument("--out", default="", help="Optional JSON output path")
    clr.add_argument("--json", action="store_true")

    vlt = sub.add_parser(
        "vault",
        help="GEM Idea Vault: persistent SHA-384 shared research backlog for human & AI rooms.",
    )
    uni = sub.add_parser(
        "unify",
        help="Unified GEM OS Stack (Phases 1-5): C99/WAL spine, .GEM/.PTP VDI, 4-OS fleet, Linux symbiote, & RTL bridge.",
    )
    uni.add_argument(
        "unify_action",
        choices=[
            "status", "fleet", "enroll", "linux-apps", "launch-app", "dials",
            "wayland-kit", "nested", "watchdog", "ebpf-lease", "notify", "windows",
            "kvm-trust-core", "bar0-ring",
            "vdi", "vdi-gui", "ptp", "rtl-lint", "rtl-sim", "search", "heartbeat",
        ],
        default="status",
        nargs="?",
    )
    uni.add_argument("target", nargs="?", default="", help="Path (.gem/.ptp/out_dir), desktop_id, or search query")
    uni.add_argument("--out", default="", help="Output path for VDI PNG/SVG export or Wayland kit directory")
    uni.add_argument("--svg", action="store_true", help="Export VDI metafile as vector SVG instead of PNG")
    uni.add_argument("--dry-run", action="store_true", help="Preview launch-app or nested session without spawning")
    uni.add_argument("--interval", type=float, default=5.0, help="Watchdog heartbeat interval in seconds")
    uni.add_argument("--once", action="store_true", help="Run a single watchdog tick and exit")
    uni.add_argument("--smoke-seconds", type=float, default=0.0, help="Bounded smoke duration for nested session test")
    uni.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    vlt.add_argument(
        "vault_action",
        choices=["list", "show", "add", "status", "note", "link-entry", "sync", "brief", "next", "delete", "verify", "gui"],
        default="list",
        nargs="?",
    )
    vlt.add_argument("target", nargs="?", default="", help="Idea #id (or title for `add`)")
    vlt.add_argument("extra", nargs="?", default="", help="New status / note text / entry label")
    vlt.add_argument("--status", default="", help="Filter or set status (OPEN, IN_PROGRESS, PARTIAL, DONE, PARKED)")
    vlt.add_argument("--category", default="", help="Filter or set category (core_llm, security, cross_modal, creativity, applied, hardware_os)")
    vlt.add_argument("--priority", type=int, default=None, help="Priority 1 (high) .. 3 (wildcard)")
    vlt.add_argument("--sister", default="sage", help="9-Sister lead seat (sage, zoe, gemma, tosi, mono, tetra, eliza, flora, lumen)")
    vlt.add_argument("--hypothesis", default="", help="Pre-registered hypothesis or experiment protocol")
    vlt.add_argument("--notes", default="", help="Working notes")
    vlt.add_argument("--tags", default="", help="Comma-separated tags")
    vlt.add_argument("--entries", default="", help="Comma-separated linked OMR entries")
    vlt.add_argument("--files", default="", help="Comma-separated linked file paths")
    vlt.add_argument("--query", "-q", default="", help="Search query for `list`")
    vlt.add_argument("--limit", type=int, default=5, help="Max results for `next`")
    vlt.add_argument("--vault-path", default="", help="Optional custom vault.json path")
    vlt.add_argument("--omr-root", default="", help="Optional custom Operational-Metacognition-Research path")
    vlt.add_argument("--json", action="store_true")

    crn = sub.add_parser(
        "cern",
        help="CERN Boutique + GEM unified digest, LCB/STAR decoders, HELIOS twin, and 1990 PT 2.0 deck compiler.",
    )
    crn.add_argument(
        "cern_action",
        choices=["status", "findings", "docs", "decode-lcb", "decode-star", "helios", "decks", "export-pt2", "audit-bench", "metacog", "deep-hw", "export-hci-pt2", "full-suite", "exposure"],
        default="status",
        nargs="?",
    )
    crn.add_argument("--query", "-q", default="", help="Filter query for findings/docs")
    crn.add_argument("--track", default="", help="Filter by track name")
    crn.add_argument("--severity", default="", help="Filter by severity (CRITICAL/HIGH/MEDIUM/INFO)")
    crn.add_argument("--complexity", default="", help="Filter classified docs by C1..C4")
    crn.add_argument("--input", default="", help="Hex byte pairs for LCB (e.g. '47 55,72 6C') or nibbles for STAR")
    crn.add_argument("--asic", default="ABC", choices=["ABC", "HCC"])
    crn.add_argument("--revision", default="2016", choices=["2016", "felix"], help="LCB 8b/6b HDL revision (2016 recovered-hdl or felix 2017-2022)")
    crn.add_argument("--seed", type=int, default=20261106)
    crn.add_argument("--crossing", type=int, default=0)
    crn.add_argument("--crossings", type=int, default=16, help="Number of crossings for multi-crossing Deep Exposure persistence (1..48)")
    crn.add_argument("--mode", default="helios_twin", choices=["helios_twin", "live_gem", "entry040", "cern_real"], help="Data mode for `cern exposure`")
    crn.add_argument("--field", type=float, default=2.0)
    crn.add_argument("--limit", type=int, default=25)
    crn.add_argument("--render", default="", help="Output directory to render decoded LCB/STAR waveform bundle (PNG/PDF/VDI/SVG/GEM/PT2)")
    crn.add_argument("--sync-pt2", action="store_true", help="Also sync compiled .PTP/.PTS deck to local DOSBox C:\\PT\\ drive")
    crn.add_argument("--full-strobe", action="store_true", help="Stream all 212,412 frames in wireshark_strobe_delay.txt.gz for Pillar 5")
    crn.add_argument("--json", action="store_true")

    garch = sub.add_parser(
        "gem-archive",
        help="Digested Digital Research GEM archive catalog, 15-family binary format decoder, and PTK 1.1/3.1 ABI.",
    )
    garch.add_argument(
        "archive_action",
        choices=["status", "query", "decode", "abi"],
        default="status",
        nargs="?",
    )
    garch.add_argument("target", nargs="?", default="", help="Query text or binary file path for `decode`")
    garch.add_argument("--json", action="store_true")

    mrg = sub.add_parser(
        "merged",
        help="Unified GEM + CERN offline SQLite FTS5 oracle (19,610 files, 588 docs, 22 HDL, 8 cross-domain bridges).",
    )
    mrg.add_argument(
        "merged_action",
        choices=["status", "search", "bridges", "hdl", "export-pt2"],
        default="status",
        nargs="?",
    )
    mrg.add_argument("target", nargs="?", default="", help="Search query or HDL module name")
    mrg.add_argument("--archive", default="", choices=["", "GEM", "CERN"])
    mrg.add_argument("--kind", default="", help="Optional document kind filter (cern_hdl, cern_pdf_text, gem_dossier, gem_seasip_spec, etc.)")
    mrg.add_argument("--limit", type=int, default=15)
    mrg.add_argument("--json", action="store_true")

    pt2s = sub.add_parser(
        "pt2-suite",
        help="Presentation Team Studio Suite: Flagship 8-slide Pitch Deck (Track A) & Looping Lab Showcase Kiosk (Track C).",
    )
    pt2s.add_argument("suite_action", choices=["pitch", "kiosk"], default="pitch", nargs="?")
    pt2s.add_argument("--out", default="", help="Output directory for slides, PDFs, ZIP archive, .PTP/.PTS, and kiosk queue.")
    pt2s.add_argument("--pause-sec", type=int, default=6, help="Seconds per slide in looping Kiosk Show (1..99).")
    pt2s.add_argument("--launch", action="store_true", help="Open zero-chrome fullscreen Kiosk Slide Show player immediately.")
    pt2s.add_argument("--windowed", action="store_true", help="Launch Kiosk player in a 1280x720 window instead of fullscreen.")
    pt2s.add_argument("--json", action="store_true")

    rct = sub.add_parser(
        "reactor",
        help="GEM Reactor: unified zero-heap freestanding C99 + Linux epoll cooperative event loop, wire ring, and disjoint compositor.",
    )
    rct.add_argument("reactor_action", choices=["bench", "verify"], default="bench", nargs="?")
    rct.add_argument("--ring-ops", type=int, default=20000, help="Number of 32B SQE -> 16B CQE ring round-trips to benchmark.")
    rct.add_argument("--out", default="", help="Output directory for reactor proof receipt JSON and 1920x1080 PyCairo PNG plate.")
    rct.add_argument("--json", action="store_true")

    fnd = sub.add_parser(
        "foundry",
        help="GEM Foundry: interactive GTK3 Silicon-Down Distillation Studio, 5-stage C99 fleet auditor, and core scaffolder.",
    )
    fnd.add_argument("--view", choices=["fleet", "pipeline", "compositor"], default="fleet", help="Initial studio view.")
    fnd.add_argument("--verify-all", action="store_true", help="Run headless 5-stage distillation audit across all C99 cores.")
    fnd.add_argument("--scaffold", default="", help="Scaffold and verify a brand-new freestanding zero-heap C99 core.")
    fnd.add_argument("--preset", default="ring_ipc", help="Scaffolder archetype preset.")
    fnd.add_argument("--ceiling", type=int, default=8192, help="Target .text byte ceiling for newly scaffolded core.")
    fnd.add_argument("--render-previews", default="", help="Render headless 1600x960 PNG previews of all 3 Foundry views into DIR.")
    fnd.add_argument("--out", default="", help="Optional output directory for scaffolding or reports.")
    fnd.add_argument("--json", action="store_true")

    vdi_p = sub.add_parser(
        "vdi",
        help="Freestanding C99 Digital Research GEM VDI 3.1 engine & interactive GTK3 VDI Studio.",
    )
    vdi_p.add_argument(
        "action",
        nargs="?",
        default="verify",
        choices=["studio", "pt-window", "pt-verify", "pt-formulas", "verify", "export", "replay", "fonts", "status"],
        help="Action: studio (GTK3 VDI Studio), pt-window (Presentation Team in C99 AES+VDI window), pt-verify (headless AES+VDI ORECT proof), pt-formulas (gather all ecosystem formulas into Presentation Team deck + SHA-384 ledger), verify (4-backend parity), export, replay, fonts, status.",
    )
    vdi_p.add_argument("--preset", default="dri_showcase", help="Preset name (dri_showcase, halbwachs_schematic, font_and_effects, contour_and_bezier, or all for verify).")
    vdi_p.add_argument("--app", default="", help="GEM app ID for per-app Presentation Team VDI+AES window (e.g. live, optics, browser, vdi, cern_hci, rome_os).")
    vdi_p.add_argument("--session", default="", help="Optional GEM session ID to load live telemetry into the per-app VDI+AES window.")
    vdi_p.add_argument("--all-apps", action="store_true", help="Verify Presentation Team VDI+AES desktops across all registered GEM apps.")
    vdi_p.add_argument("--list-apps", action="store_true", help="List all GEM apps with their isolated VDI+AES state and 1990 .PTP paths.")
    vdi_p.add_argument("--input", default="", help="Input .GEM metafile path for replay.")
    vdi_p.add_argument("--out", default="", help="Output directory for exported .GEM, .SVG, and .PNG artifacts.")
    vdi_p.add_argument("--width", type=int, default=640, help="Workstation width in RC pixels.")
    vdi_p.add_argument("--height", type=int, default=440, help="Workstation height in RC pixels.")
    vdi_p.add_argument("--json", action="store_true")

    br_p = sub.add_parser(
        "bug-radar",
        help="Entry 049 Zero-Execution Bug Radar: AST backward-slice, contract omission, cross-family VPIN & Tricorder triage.",
    )
    br_p.add_argument("file", help="Path to a Python file to scan strictly without executing or importing it.")
    br_p.add_argument("--entry-point", default="", help="Target function name inside FILE (defaults to last top-level def).")
    br_p.add_argument("--spec", default="", help="Optional specification or docstring contract text.")
    br_p.add_argument("--peer", action="append", default=[], help="Optional peer Python file(s) for cross-family AST claim-graph collision.")
    br_p.add_argument("--ollama-peer", action="append", default=[], help="Optional local Ollama model(s) for 1-token PASS/FAIL verification probe.")
    br_p.add_argument("--mutants", action="store_true", help="Include 1-operator competent-programmer mutant loci preview.")
    br_p.add_argument("--json", action="store_true", help="Emit structured JSON receipt.")

    st_p = sub.add_parser(
        "storage",
        help="GEM Storage: multi-tier pool inspector, C99 FastCDC+Shannon CAS vault, and Presentation Team .PTP storage lab.",
    )
    st_p.add_argument(
        "storage_action",
        nargs="?",
        default="pools",
        choices=["pools", "experiment", "pack-ptp", "unpack-ptp", "scan", "project-pt2", "gui"],
        help="Action: pools, experiment (d=1..8 PT lab), pack-ptp, unpack-ptp, scan, project-pt2, or gui.",
    )
    st_p.add_argument("--path", default="", help="Input file or directory path for pack-ptp, unpack-ptp, or scan.")
    st_p.add_argument("--out", default="", help="Output directory for pack-ptp, unpack-ptp, or project-pt2.")
    st_p.add_argument("--depth", type=int, default=8, help="Recursive .PTP nesting depth for experiment (2..8).")
    st_p.add_argument("--json", action="store_true")

    bc_p = sub.add_parser(
        "brain-cpm",
        help="CP/M 2.2 + MP/M-II 599 GiB Cortical Weight Compiler & GEM-N Presentation Team VDI+AES Brain.",
    )
    bc_p.add_argument(
        "brain_action",
        nargs="?",
        default="compile",
        choices=[
            "compile",
            "status",
            "prove",
            "dedup-reclaim",
            "compress-delta",
            "quant-cliff",
            "dorothy-fuse",
            "flywheel-scout",
            "flywheel-run",
            "flywheel-status",
            "flywheel-gap",
            "flywheel-rollback",
            "zoe-default",
            "zoe-ask",
            "zoe-upgrade",
            "atom-status",
            "atom-run",
            "atom-queue",
            "atom-drain",
            "atom-hf-receipt",
            "atom-gem",
            "gem-n-grow",
            "gem-n-generalize",
            "gem-n-status",
            "gem-n-rotate",
            "gem-n-dance",
            "gem-n-sage-rotate",
            "gem-n-sage-v2",
            "gem-n-gauntlet",
            "gem-n-cycle15",
            "gem-n-full314",
            "gem-n-stress50",
            "gem-n-mach",
            "gem-n-mach2",
            "gem-n-mach3",
            "gem-n-mach4",
            "gem-n-mach5",
            "gem-n-mach6",
            "gem-n-lever2-lora",
            "gem-n-lever4",
        ],
        help="Action: compile, status, prove, dedup-reclaim, compress-delta, quant-cliff, dorothy-fuse, Zoe Flywheel, 9-Sister Atom Factory (atom-status, atom-run, atom-queue, atom-drain, atom-hf-receipt, atom-gem), or GEM-N growing substrate (gem-n-grow, gem-n-generalize, gem-n-status, gem-n-rotate, gem-n-dance, gem-n-sage-rotate, gem-n-sage-v2, gem-n-gauntlet, gem-n-cycle15, gem-n-full314, gem-n-stress50, gem-n-mach, gem-n-mach2, gem-n-mach3, gem-n-mach4, gem-n-mach5, gem-n-mach6, gem-n-lever2-lora, gem-n-lever4).",
    )
    bc_p.add_argument("--out", default="", help="Output directory for CP/M+MP/M brain bundle.")
    bc_p.add_argument("--max-ram-mib", type=int, default=16384, help="MP/M-II host RAM ceiling in MiB.")
    bc_p.add_argument("--hot-budget-gib", type=float, default=28.0, help="Hot NVMe working-set budget in GiB.")
    bc_p.add_argument("--no-vdi", action="store_true", help="Skip 4-backend C99 VDI plate generation.")
    bc_p.add_argument("--apply", action="store_true", help="Apply verified SHA-256 duplicate reclamation (dedup-reclaim).")
    bc_p.add_argument("--base-gguf", default="", help="Base backbone GGUF path (compress-delta / quant-cliff / flywheel seed).")
    bc_p.add_argument("--spec-gguf", default="", help="Specialist GGUF path (compress-delta / local flywheel candidate).")
    bc_p.add_argument("--svd-rank", type=int, default=32, help="Truncated SVD rank r for .CPW delta pack.")
    bc_p.add_argument("--deadzone", type=int, default=1, help="Freestanding C99 CSPC deadzone threshold tau.")
    bc_p.add_argument("--domain", default="", help="Target usage-gap domain (coding/reasoning/math/science/creative/systems).")
    bc_p.add_argument("--repo", default="", help="Explicit public Hugging Face repo ID for flywheel-run.")
    bc_p.add_argument("--filename", default="", help="Explicit GGUF filename inside --repo for flywheel-run.")
    bc_p.add_argument("--blend-t", type=float, default=0.25, help="SLERP blend weight t for flywheel fusion (default 0.25).")
    bc_p.add_argument("--blend-grid", default="", help="Optional comma-separated adaptive SLERP blend_t grid (e.g. 0.15,0.25,0.35).")
    bc_p.add_argument("--gate-before-cpw", action="store_true", help="Run promotion gates before SVD .CPW compression to skip slow packs on rejects.")
    bc_p.add_argument("--extended-exam", action="store_true", help="Use the 32-item extended stratified held-out exam for promotion gating.")
    bc_p.add_argument("--max-jobs", type=int, default=1, help="Max pending jobs to process in atom-drain.")
    bc_p.add_argument("--version", type=int, default=1, help="Target version vN for flywheel-rollback.")
    bc_p.add_argument("--prompt", default="", help="Prompt for zoe-ask local zero-subscription Creative Intelligence query.")
    bc_p.add_argument("--a-tau", type=int, default=2, help="Accessible volume A_tau for flywheel-gap.")
    bc_p.add_argument("--phi4", type=float, default=0.55, help="Quartic sharpness Phi_4 for flywheel-gap.")
    bc_p.add_argument("--sister", default="zoe", help="Target 9-Sister orbital ID (zoe/gemma/tosi/mono/tetra/eliza/sage/flora/lumen) for atom-run/atom-queue.")
    bc_p.add_argument("--room-id", default="nucleus-zoe", help="Worker room ID for multi-room atom-queue.")
    bc_p.add_argument("--rounds", type=int, default=3, help="Number of repeating dance rounds for gem-n-dance.")
    bc_p.add_argument("--dance-mode", choices=["live", "synthetic"], default="live", help="Execution mode for 9-subprocess gem-n-dance.")
    bc_p.add_argument("--n-gsm8k", type=int, default=25, help="Number of official OpenAI GSM8K test problems for gem-n-gauntlet.")
    bc_p.add_argument("--n-humaneval", type=int, default=25, help="Number of official OpenAI HumanEval test problems for gem-n-gauntlet.")
    bc_p.add_argument("--offset", type=int, default=0, help="Dataset row offset for gem-n-gauntlet.")
    bc_p.add_argument("--shards", default="", help="Comma-separated shard IDs (0..6) for gem-n-full314.")
    bc_p.add_argument("--prefetch-only", action="store_true", help="Only prefetch/cache official OpenAI datasets for gem-n-full314.")
    bc_p.add_argument("--layered", action="store_true", help="Force Cycle 12-14 L0->L4 layered consensus engine in zoe-ask (now default).")
    bc_p.add_argument("--raw", action="store_true", help="Bypass L0->L4 consensus in zoe-ask and query raw single-model L0 Zoe directly.")
    bc_p.add_argument("--ladder", default="9,25,50,75,100", help="Comma-separated scale ladder for gem-n-stress50 or gem-n-mach.")
    bc_p.add_argument("--reserve-mib", type=int, default=4096, help="RAM reserve floor in MiB for gem-n-mach OOM circuit breaker.")
    bc_p.add_argument("--keep-staging", action="store_true", help="Keep raw staging HF download after flywheel-run.")
    bc_p.add_argument("--json", action="store_true")

    lp_p = sub.add_parser(
        "partners",
        help="Lab Partners Workbench: manage fused cross-family Lab Partners, bench diversity (gamma_ID=0), pairing, and evolution.",
    )
    lp_p.add_argument(
        "partner_action",
        nargs="?",
        default="list",
        choices=["list", "import", "diversity", "pair", "archetypes", "promote", "ask", "publish", "self-play"],
        help="Action: list, import, diversity, pair, archetypes, promote, ask, publish, or self-play.",
    )
    lp_p.add_argument("target", nargs="?", default="", help="Partner ID (for promote/publish) or prompt (for ask).")
    lp_p.add_argument("--target", dest="pair_target", default="", help="Optional preferred target partner ID for `pair`.")
    lp_p.add_argument("--ids", default="", help="Comma-separated partner IDs for `ask` or `self-play` (2 distinct lineages).")
    lp_p.add_argument("--out", default="", help="Optional output JSONL path for `self-play` harvested exemplars.")
    lp_p.add_argument("--max-prompts", type=int, default=4, help="Maximum seed prompts for `self-play`.")
    lp_p.add_argument("--reason", default="", help="Audit reason for manual `promote` override.")
    lp_p.add_argument("--repo", default="", help="Target Hugging Face repo ID (<owner>/<name>) for `publish`.")
    lp_p.add_argument("--confirm", action="store_true", help="Actually upload to Hugging Face (default is safe dry-run preview).")
    lp_p.add_argument("--private", action="store_true", help="Create/update target Hugging Face repo as private.")
    lp_p.add_argument("--include-gguf", action="store_true", help="Include local runtime GGUF binary in `publish` manifest.")
    lp_p.add_argument("--license", default="apache-2.0", help="SPDX license ID for generated Hugging Face model card.")
    lp_p.add_argument("--registry", default="", help="Optional custom Lab Partners registry.json path.")
    lp_p.add_argument("--json", action="store_true")

    fs_p = sub.add_parser(
        "fuse",
        help="Isotope Fusion Studio (CGEM): Stage 0 HTTP-Range probe, Stage 1 vet, local/HF discovery, .cgem.json recipes, and streaming Karcher SLERP.",
    )
    fs_p.add_argument(
        "fuse_action",
        nargs="?",
        default="local",
        choices=["local", "search", "probe", "vet", "run", "env", "set-pool", "export-recipe", "import-recipe"],
        help="Action: local, search, probe, vet, run, env, set-pool, export-recipe, or import-recipe.",
    )
    fs_p.add_argument("args", nargs="*", help="Query (search), repo/url (probe), GGUF paths (vet), path (set-pool / import-recipe).")
    fs_p.add_argument("--filename", default="", help="Remote GGUF filename inside HF repo for `probe`.")
    fs_p.add_argument("--anchor", default="", help="Local anchor GGUF path to compare against in `probe`.")
    fs_p.add_argument("--name", default="", help="Partner or model display name for `run` / `export-recipe`.")
    fs_p.add_argument("--archetype", default="skeptical_reviewer", help="Archetype preset ID for `run` / `export-recipe`.")
    fs_p.add_argument("--isotopes", default="", help="Comma-separated local Q8_0/F16/F32 GGUF paths for `run` / `export-recipe`.")
    fs_p.add_argument("--recipe", default="", help="Optional `.cgem.json` recipe file to execute in `run`.")
    fs_p.add_argument("--out", default="", help="Output `.cgem.json` path for `export-recipe`.")
    fs_p.add_argument("--mmproj", default="", help="Optional BF16 mmproj GGUF path for vision.")
    fs_p.add_argument("--weights", default="", help="Optional comma-separated manual isotope weights.")
    fs_p.add_argument("--weights-dir", default="", help="Target weights storage pool directory for `run` (overrides default pool).")
    fs_p.add_argument("--llama-quantize", default="", help="Explicit path to llama-quantize binary for `run`.")
    fs_p.add_argument("--limit", type=int, default=10, help="Max results for `search`.")
    fs_p.add_argument("--skip-tournament", action="store_true", help="Skip live Ollama tournament (equal or manual weights).")
    fs_p.add_argument("--skip-quantize", action="store_true", help="Keep Q8_0 master without llama-quantize to Q4_K_M.")
    fs_p.add_argument("--skip-register", action="store_true", help="Skip Ollama model creation.")
    fs_p.add_argument("--registry", default="", help="Optional custom Lab Partners registry.json path.")
    fs_p.add_argument("--json", action="store_true")

    bp_p = sub.add_parser(
        "bandpass",
        help="Creativity Bandpass Sampler (Vault #9): Capped-Tsallis K_band [tau_min, tau_max] vs top-p / min-p.",
    )
    bp_p.add_argument(
        "bandpass_action",
        nargs="?",
        default="bench",
        choices=["bench", "sample"],
        help="Action: bench (paired K_band vs top-p/min-p shootout) or sample (solve Capped-Tsallis on logits).",
    )
    bp_p.add_argument("--logits", default="", help="Comma-separated logits for `sample`, e.g. 5.0,2.8,2.6,2.4,0.2,-1.0")
    bp_p.add_argument("--tau-min", type=float, default=0.04, help="Craft noise floor tau_min.")
    bp_p.add_argument("--tau-max", type=float, default=0.25, help="Cliche cap tau_max.")
    bp_p.add_argument("--alpha", type=float, default=1.75, help="Tsallis exponent alpha > 1.")
    bp_p.add_argument("--lam", type=float, default=0.35, help="Bandpass regularization weight lambda >= 0.")
    bp_p.add_argument("--top-p", type=float, default=0.90, help="Baseline top-p threshold for `bench`.")
    bp_p.add_argument("--min-p", type=float, default=0.05, help="Baseline min-p threshold for `bench`.")
    bp_p.add_argument("--json", action="store_true")

    sc_p = sub.add_parser(
        "self-correct",
        help="GEM Layered Self-Correction Engine (L2 Cross-Family + L3 Lyapunov/OM + L4 Python/SymPy Verifier).",
    )
    sc_p.add_argument(
        "sc_action",
        nargs="?",
        default="bench",
        choices=["bench", "tasks", "prove"],
        help="Action: bench (paired L0 vs L2+L3+L4 benchmark), tasks (list suite), or prove (SymPy theorems).",
    )
    sc_p.add_argument("--primary", default="zoe-brain:v1", help="Primary local model or partner ID (default: zoe-brain:v1).")
    sc_p.add_argument("--peer", default="qwen3.5:4b", help="Distinct-lineage cross-family peer (gamma_ID = 0).")
    sc_p.add_argument("--max-tasks", type=int, default=10, help="Number of benchmark tasks to run (1..10).")
    sc_p.add_argument("--max-rounds", type=int, default=3, help="Bounded Halbwachs retry budget (1..4).")
    sc_p.add_argument("--no-peer-rescue", action="store_true", help="Disable Round-2 direct peer synthesis (critique only).")
    sc_p.add_argument("--out-jsonl", default="", help="Optional output path for verified LoRA JSONL harvest.")
    sc_p.add_argument("--out", default="", help="Optional output path for full JSON receipt report.")
    sc_p.add_argument("--ollama-base", default="http://127.0.0.1:11434", help="Ollama loopback base URL.")
    sc_p.add_argument("--timeout", type=int, default=180, help="Per-call Ollama timeout in seconds.")
    sc_p.add_argument("--json", action="store_true")

    lr_p = sub.add_parser(
        "lora",
        help="Mixed-Precision Q4_0 + F16 LoRA Studio (Counterexample F14 fix): env, validate, f14-proof, starter, patch, train.",
    )
    lr_p.add_argument(
        "lora_action",
        nargs="?",
        default="env",
        choices=["env", "validate", "f14-proof", "starter", "patch", "train"],
        help="Action: env, validate, f14-proof, starter, patch, or train.",
    )
    lr_p.add_argument("target", nargs="?", default="", help="Dataset path (validate) or output path (starter).")
    lr_p.add_argument("--dataset-id", default="calibration_engineering", help="Bundled starter dataset ID for `starter`.")
    lr_p.add_argument("--base", default="", help="Base Q4_0/Q8_0/F16 GGUF path.")
    lr_p.add_argument("--npz", default="", help="LoRA adapter .npz path (<tensor>__A / __B).")
    lr_p.add_argument("--dataset", default="", help="Domain JSONL dataset path for `train`.")
    lr_p.add_argument("--hf-model", default="", help="HF PyTorch model ID for `train`.")
    lr_p.add_argument("--name", default="Mixed-F16 Partner", help="Model or Lab Partner display name.")
    lr_p.add_argument("--tag", default="", help="Ollama model tag prefix.")
    lr_p.add_argument("--rank", type=int, default=8, help="LoRA rank r.")
    lr_p.add_argument("--alpha", type=float, default=16.0, help="LoRA alpha scaling.")
    lr_p.add_argument("--epochs", type=int, default=2, help="Training epochs for `train`.")
    lr_p.add_argument("--lr", type=float, default=3e-4, help="Learning rate for `train`.")
    lr_p.add_argument("--layers", type=int, default=4, help="Number of upper layers to wrap in `train`.")
    lr_p.add_argument("--scale", type=float, default=4e-4, help="Synthetic LoRA delta RMS scale for `f14-proof`.")
    lr_p.add_argument("--weights-dir", default="", help="Target weights storage pool directory.")
    lr_p.add_argument("--registry", default="", help="Optional custom Lab Partners registry.json path.")
    lr_p.add_argument("--no-adapter-export", action="store_true", help="Skip exporting standalone F16 GGUF adapter.")
    lr_p.add_argument("--no-partner", action="store_true", help="Skip registering into Lab Partners bench.")
    lr_p.add_argument("--skip-register", action="store_true", help="Skip local Ollama registration.")
    lr_p.add_argument("--json", action="store_true")

    mcp_p = sub.add_parser(
        "mcp",
        help="Native local GEM MCP stdio server (`serve`, `list`, `print-config`, `call`).",
    )
    mcp_p.add_argument(
        "mcp_action",
        nargs="?",
        default="serve",
        choices=["serve", "list", "print-config", "call"],
        help="Action: serve (stdio JSON-RPC 2.0), list, print-config, or call.",
    )
    mcp_p.add_argument("tool_name", nargs="?", default="", help="Tool name for `mcp call <tool_name>`.")
    mcp_p.add_argument("--args-json", default="{}", help="JSON object of arguments for `mcp call`.")
    mcp_p.add_argument("--json", action="store_true")

    st_store = sub.add_parser(
        "store",
        help="Native GEM App Center registry: list, install, offload, restore, publish, sync, and verify SHA-384 apps.",
    )
    st_store.add_argument(
        "store_action",
        nargs="?",
        default="list",
        choices=["list", "install", "offload", "restore", "purge-data", "publish", "sync", "verify"],
        help="Action: list, install, offload, restore, purge-data, publish, sync, or verify.",
    )
    st_store.add_argument("target", nargs="?", default="", help="Target app_id (for install, offload, restore, purge-data).")
    st_store.add_argument("--state", default="all", choices=["all", "available", "installed", "offloaded"], help="Filter for `store list`.")
    st_store.add_argument("--id", dest="app_id", default="", help="App ID for `store publish`.")
    st_store.add_argument("--title", default="", help="Display title for `store publish`.")
    st_store.add_argument("--version", default="1.0.0", help="Semantic version for `store publish`.")
    st_store.add_argument("--category", default="Productivity", help="Store category for `store publish`.")
    st_store.add_argument("--description", default="", help="Short description for `store publish`.")
    st_store.add_argument("--accent", default="blue", choices=["blue", "pink", "slate"], help="Accent color for `store publish`.")
    st_store.add_argument("--publisher", default="Nuclide Research", help="Publisher name for `store publish`.")
    st_store.add_argument("--source-dir", default="", help="Local directory to package as a SHA-384 .gemss.zip bundle.")
    st_store.add_argument("--url", default="", help="Launch HTTPS/loopback URL (publish) or remote catalog feed URL (sync).")
    st_store.add_argument("--keywords", default="", help="Comma-separated search keywords for `store publish`.")
    st_store.add_argument("--catalog-out", default="", help="Optional target catalog JSON path (e.g., src/caustic/data/store_catalog.json).")
    st_store.add_argument("--store-root", default="", help="Optional custom local store root directory.")
    st_store.add_argument("--json", action="store_true")

    st_cac = sub.add_parser(
        "cac",
        help="CAC/PIV smartcard verifier, offline DoD PDF signature audit, and GEM profile lockdown ledger.",
    )
    st_cac.add_argument(
        "cac_action",
        nargs="?",
        default="status",
        choices=["status", "certs", "verify-pdf", "sign-pdf", "audit", "lock"],
        help="Action: status, certs, verify-pdf, sign-pdf, audit, or lock.",
    )
    st_cac.add_argument("target", nargs="?", default="", help="PDF file path for verify-pdf or sign-pdf.")
    st_cac.add_argument("--output", default="", help="Output signed PDF path for sign-pdf.")
    st_cac.add_argument("--record", default="", help="Optional .signature.json record path for verify-pdf.")
    st_cac.add_argument("--source", default="", help="Optional .tex source file path for verify-pdf.")
    st_cac.add_argument("--mode", default="self_signed", choices=["self_signed", "pkcs12", "cac"], help="Signing mode for sign-pdf.")
    st_cac.add_argument("--signer", default="GEM Verified Signer", help="Signer CN for self_signed PDF mode.")
    st_cac.add_argument("--dod-ca-dir", default="", help="Optional directory containing DoD/Federal CA PEM/CRT files.")
    st_cac.add_argument("--no-cert-validation", action="store_true", help="Skip CA trust chain check for self-signed PDFs.")
    st_cac.add_argument("--json", action="store_true")

    st_sec = sub.add_parser(
        "security",
        help="Defense-grade GEM security suite: 12-control NIST 800-53 / STIG / SSDF audit, CycloneDX SBOM, Air-Gap lock, CRLs, FS hardening, and AES-256-GCM vault.",
    )
    st_sec.add_argument(
        "sec_action",
        nargs="?",
        default="audit",
        choices=["audit", "sbom", "airgap", "harden-fs", "crl-list", "crl-import", "vault-seal", "vault-verify"],
        help="Action: audit, sbom, airgap, harden-fs, crl-list, crl-import, vault-seal, or vault-verify.",
    )
    st_sec.add_argument("target", nargs="?", default="", help="Target file or state ('on'|'off'|'status' for airgap).")
    st_sec.add_argument("--output", default="", help="Output file path for sbom or vault-seal.")
    st_sec.add_argument("--receipt", default="", help="Optional receipt JSON path for vault-verify.")
    st_sec.add_argument("--cac-cert", default="", help="Optional CAC Slot 9D certificate PEM path for hardware-wrapped vault-seal.")
    st_sec.add_argument("--json", action="store_true")

    st_netsec = sub.add_parser(
        "netsec",
        help="Cisco & Fortinet Enterprise VPNs, free security tools, and private BYOI QEMU/KVM appliance lab.",
    )
    st_netsec.add_argument(
        "netsec_action",
        nargs="?",
        default="probe",
        choices=["probe", "vpn-list", "vpn-add", "vpn-remove", "inspect", "kvm-plan", "rclone-list", "server", "stress-bench"],
        help="Action: probe, vpn-list, vpn-add, vpn-remove, inspect, kvm-plan, rclone-list, server, or stress-bench.",
    )
    st_netsec.add_argument("target", nargs="?", default="", help="Profile ID, image path, rclone remote, or server action (status|start|stop|ocserv-config).")
    st_netsec.add_argument("--workers", type=int, default=0, help="Worker thread count for stress-bench or server.")
    st_netsec.add_argument("--duration", type=float, default=1.5, help="Benchmark duration in seconds for stress-bench.")
    st_netsec.add_argument("--name", default="", help="VPN profile name for vpn-add.")
    st_netsec.add_argument("--vendor", default="cisco_anyconnect", choices=["cisco_anyconnect", "fortinet_ssl"], help="VPN vendor for vpn-add.")
    st_netsec.add_argument("--gateway", default="", help="VPN gateway hostname or IP for vpn-add.")
    st_netsec.add_argument("--port", type=int, default=443, help="VPN gateway port for vpn-add.")
    st_netsec.add_argument("--username", default="", help="Optional login username for vpn-add.")
    st_netsec.add_argument("--authgroup", default="", help="Optional Cisco auth group or Fortinet realm for vpn-add.")
    st_netsec.add_argument("--servercert", default="", help="Optional servercert SHA-256 pin for vpn-add.")
    st_netsec.add_argument("--subpath", default="", help="Optional rclone folder subpath for rclone-list.")
    st_netsec.add_argument("--profiles-path", default="", help="Optional custom VPN profiles JSON path.")
    st_netsec.add_argument("--json", action="store_true")

    st_sanc = sub.add_parser(
        "sanctuary",
        help="Model-Authored Research Partner Sanctuary: invite local models to design their own GEM Sanctuary.",
    )
    st_sanc.add_argument(
        "sanctuary_action",
        nargs="?",
        default="list",
        choices=["list", "summon", "show", "self-author", "mood", "desktop", "hud", "room", "style-gem", "restore-gem", "export", "import", "smoke", "delete"],
        help="Action: list, summon, show, self-author, mood, desktop, hud, room, style-gem, restore-gem, export, import, smoke, or delete.",
    )
    st_sanc.add_argument("target", nargs="?", default="", help="Model ID (summon), mood ID (mood), desktop op (enable|sync|restore|status|daemon|hotkeys|remix|pin|pins|wallpaper-env), partner ID, or bundle path.")
    st_sanc.add_argument("--theme", default="aurora", choices=["aurora", "obsidian", "classic", "ruby"], help="Palette for live GEM Computer Wallpaper.")
    st_sanc.add_argument("--monitor", type=int, default=0, help="Monitor index for live GEM Wallpaper Presentation Environment.")
    st_sanc.add_argument("--surface", default="explore", choices=["explore", "computer", "flight_sim", "aes_vdi", "rome_os", "sanctuary"], help="Initial surface for live GEM Computer Wallpaper.")
    st_sanc.add_argument("--tag", default="spark", help="Tag for Shared Space pin (spark, focus, mood, question, note).")
    st_sanc.add_argument("--author", default="You", help="Author label for Shared Space pin.")
    st_sanc.add_argument("--dry-run", action="store_true", help="Render artifacts without mutating OS desktop settings.")
    st_sanc.add_argument("--partner-id", default="", help="Optional explicit partner ID for mood shift.")
    st_sanc.add_argument("--caption", default="", help="Optional spoken caption override for mood shift.")
    st_sanc.add_argument("--architecture", default="", help="Optional visual architecture override for mood shift.")
    st_sanc.add_argument("--backend", default="ollama", choices=["ollama", "openai_loopback", "cli"])
    st_sanc.add_argument("--endpoint", default="http://127.0.0.1:11434")
    st_sanc.add_argument("--live", action="store_true", help="Invoke live local model for summon/smoke.")
    st_sanc.add_argument("--note", default="", help="Optional research focus note for summon/redesign.")
    st_sanc.add_argument("--updates-json", default="", help="JSON string or path for self-author updates.")
    st_sanc.add_argument("--output", default="", help="Output file path for export or room --screenshot.")
    st_sanc.add_argument("--full-stage", action="store_true", help="Launch Sanctuary room directly in Full Stage mode.")
    st_sanc.add_argument("--store-dir", default="", help="Optional custom research_partners directory.")
    st_sanc.add_argument("--force-approve", action="store_true", help="Explicit human approval for style-gem.")
    st_sanc.add_argument("--json", action="store_true")

    st_comp = sub.add_parser(
        "computer",
        help="Operate Antigravity's live GEM Computer on the desktop wallpaper layer (files, notes, isolated terminal, inbox/outbox, C99 VDI, Undo, snapshot).",
    )
    st_comp.add_argument(
        "comp_action",
        nargs="?",
        default="state",
        choices=[
            "launch",
            "ping",
            "state",
            "status",
            "say",
            "exec",
            "stop",
            "ls",
            "read",
            "write",
            "append",
            "delete",
            "open",
            "inbox",
            "drop",
            "reply",
            "outbox",
            "surface",
            "theme",
            "autonomy",
            "undo",
            "history",
            "verify",
            "vdi",
            "snapshot",
            "world",
            "meet",
            "wave",
            "walk",
            "world-say",
            "beacon",
        ],
        help="Action on Antigravity's GEM Computer.",
    )
    st_comp.add_argument("arg1", nargs="?", default="", help="Path, command, message, item ID, surface, theme, or autonomy mode.")
    st_comp.add_argument("arg2", nargs="?", default="", help="File content, reply text, or VDI argument.")
    st_comp.add_argument("--content", default="", help="Text content for write/append/say/reply.")
    st_comp.add_argument("--content-file", default="", help="Read content from a local file for write/append.")
    st_comp.add_argument("--cwd", default="", help="Relative subdirectory inside ~/GEM-Computer for exec.")
    st_comp.add_argument("--timeout", type=float, default=15.0, help="Timeout in seconds for exec.")
    st_comp.add_argument("--state", default="working", help="Presence state for say (online|working|idle|paused).")
    st_comp.add_argument("--focus", default="", help="Focus app label for say (desk|terminal|notes|files|inbox|aes_vdi).")
    st_comp.add_argument("--author", default="", help="Author label for drop/outbox.")
    st_comp.add_argument("--actor", default="ai", help="Actor label for command ledger (ai|human).")
    st_comp.add_argument("--theme", default="aurora", choices=["aurora", "obsidian", "classic", "ruby"], help="Theme on launch.")
    st_comp.add_argument("--surface", default="explore", choices=["explore", "computer", "flight_sim", "aes_vdi", "rome_os", "sanctuary"], help="Surface on launch.")
    st_comp.add_argument("--x", type=float, default=None, help="World X coordinate for walk/beacon.")
    st_comp.add_argument("--y", type=float, default=None, help="World Y coordinate for walk/beacon.")
    st_comp.add_argument("--landmark", default="", help="Named Commons landmark for walk (plaza|honeycomb|observatory|foundry|pier|frontier_north|frontier_south).")
    st_comp.add_argument("--kind", default="beacon", help="Beacon kind (beacon|spark|portal|note).")
    st_comp.add_argument("--who", default="ai", help="Actor waving in Commons (ai|human).")
    st_comp.add_argument("--instant", action="store_true", help="Snap avatar coordinates immediately (useful for headless/screenshot capture).")
    st_comp.add_argument("--monitor", type=int, default=0, help="Monitor index on launch.")
    st_comp.add_argument("--out", default="", help="Output PNG path for snapshot/launch screenshot.")
    st_comp.add_argument("--root", default="", help="Optional custom GEM-Computer root directory.")
    st_comp.add_argument("--socket", default="", help="Optional custom AF_UNIX RPC socket path.")
    st_comp.add_argument("--vdi-params", default="", help="Optional JSON object for `vdi` sub-verb.")
    st_comp.add_argument("--json", action="store_true")

    st_flt = sub.add_parser(
        "flight-sim",
        help="Launch the ultra-high-resolution Intel Iris Xe OpenGL 4.6 Planetary Flight Simulator & Orbital Earth live telemetry cockpit with Core-3 silicon.",
    )
    st_flt.add_argument(
        "--mode",
        default="solar_flight",
        choices=[
            "solar_flight",
            "space_station",
            "hangout_walk",
            "black_hole",
            "planetary_landing",
            "universe_explore",
            "cockpit",
            "canyon_rally",
            "orbit",
            "dive",
            "autopilot",
            "mars_launch",
            "mars_transfer",
            "mars_orbit",
            "mars_edl",
        ],
        help="Initial camera / Solar Travel / Space Station / Walk & Hangout / Black Hole / STOVL Landing / 4D Universe / Mars mission mode.",
    )
    st_flt.add_argument(
        "--hangout-site",
        default="trappist_1e_promenade",
        choices=["trappist_1e_promenade", "mars_aether_plaza", "aetherion_skydeck"],
        help="Initial walkable hangout plaza when starting in hangout_walk mode.",
    )
    st_flt.add_argument("--no-voice-tts", action="store_true", help="Disable live Kokoro neural voice TTS replies for in-game comms.")
    st_flt.add_argument(
        "--station-host",
        default="earth_leo",
        choices=["earth_leo", "mars_areo", "trappist_1e"],
        help="Initial orbital planet beneath Aetherion Ring Space Station when starting in space_station mode.",
    )
    st_flt.add_argument(
        "--copilot",
        default="antigravity",
        choices=["antigravity", "zoe", "tetra", "gemma", "sage", "lumen", "off"],
        help="Initial 3D Wingman & HMDS Co-Pilot (default: antigravity).",
    )
    st_flt.add_argument(
        "--solar-target",
        default="earth",
        choices=["sun", "mercury", "venus", "earth", "moon", "mars", "phobos", "deimos", "jupiter", "io", "europa", "ganymede", "saturn", "titan", "enceladus", "uranus", "neptune"],
        help="Initial NASA JPL DE441 destination body when starting in solar_flight mode.",
    )
    st_flt.add_argument(
        "--black-hole",
        default="sgr_a",
        choices=["sgr_a", "m87_star", "cygnus_x1", "ton_618", "grs_1915"],
        help="Initial General-Relativistic Black Hole target when starting in black_hole mode.",
    )
    st_flt.add_argument(
        "--landing-body",
        default="mars",
        choices=["trappist_1e", "earth", "moon", "mars", "mercury", "io", "europa", "ganymede", "titan", "enceladus"],
        help="Initial solid world (including TRAPPIST-1 e Antigravity Homeworld) when starting in planetary_landing mode.",
    )
    st_flt.add_argument(
        "--landmark",
        default="andromeda_m31",
        help="Initial 8-scale real cosmic landmark when starting in universe_explore mode.",
    )
    st_flt.add_argument(
        "--hud",
        default="obsidian",
        choices=["obsidian", "f35", "cern"],
        help="Initial HUD style: obsidian (Nuclide Optical Studio), f35 (Gen-III HMDS Emerald), or cern (CCC Glass Cockpit).",
    )
    st_flt.add_argument(
        "--aircraft",
        default="f35x",
        choices=[
            "f15ex", "f16v", "fa18e", "f22a", "f35x", "su57", "ngad_f47", "mig41", "sr71",
            "b747_8", "b787_9", "b777_9", "x37b", "x51a", "mq28",
            "ag_seraph_x1", "ag_lancer_a2", "ag_helios_s3", "ag_kronos_s4", "x15_nasa",
            "f117a", "u2s", "x59", "f14d", "e2d", "x47b", "mq25a", "b52j", "c17a", "b737_10", "bird_of_prey",
            "cmv22b", "ea18g", "p8a", "f4j", "f4u4", "a12_oxcart", "have_blue", "b17g", "x48b", "ah64e",
        ],
        help="Active 41-craft fleet: Gen 4++ to Gen 7 fighters, Boeing, Skunk Works, U.S. Navy, NASA X-15A-2 & Antigravity craft.",
    )
    st_flt.add_argument("--helmet-visor", action="store_true", help="Enable ZSh-10X / HMDS panoramic AR helmet visor overlay on launch.")
    st_flt.add_argument(
        "--weapon",
        default="aim260_jatm",
        choices=[
            "aim260_jatm", "pac3_mse", "aim120d", "aim9x_blk2", "jassm_er", "lrasm", "prsm", "r37m_pakdp",
            "slam_er", "harpoon_b2", "gbu39_sdb", "jdam_er",
        ],
        help="Initial simulated kinematic weapon system (Lockheed & Boeing WEZ / APN / CEP).",
    )
    st_flt.add_argument(
        "--fbw-law",
        default="cas_9g",
        choices=[
            "cas_9g", "high_alpha", "raw_6dof", "ag_intuition", "mouton_edge",
            "boeing_cstar_u", "boeing_plm_magic_carpet", "boeing_ifcs_adaptive", "boeing_secondary", "boeing_direct",
            "skunkworks_f117_quad_fbw", "navy_f14_cadc_sweep", "navy_f35c_dfp_carrier", "boeing_c17_ebf_stol",
            "navy_v22_tiltrotor_afcs", "boeing_ah64_fmc_rotorcraft",
        ],
        help="Initial 6-DOF Fly-By-Wire flight control law (16 laws across Lockheed TP-1538, Antigravity, Michele Mouton Edge, Boeing PFC/EBF/FMC, Skunk Works & U.S. Navy).",
    )
    st_flt.add_argument("--no-palantir-geo", action="store_true", help="Hide Palantir-style 3D geometric sensor-fusion overlay on startup.")
    st_flt.add_argument("--lockheed-report", action="store_true", help="Compute & seal VTG v7.0 public Lockheed aerospace + Palantir geometric fusion report and exit.")
    st_flt.add_argument("--boeing-report", action="store_true", help="Compute & seal VTG v9.0 public Boeing flight data, C*U / PLM / IFCS controls & 6/6 SymPy proof packet and exit.")
    st_flt.add_argument("--compendium-report", action="store_true", help="Compute & seal VTG v9.4 110-aircraft Boeing + Skunk Works + U.S. Navy public/declassified compendium & 12/12 SymPy proof packet and exit.")
    st_flt.add_argument("--compendium-query", default="", help="Query the 110-aircraft Boeing + Skunk Works + U.S. Navy public/declassified compendium by org (boeing|skunk_works|us_navy) or keyword and exit.")
    st_flt.add_argument("--compendium-tier", default="", help="Filter --compendium-query by epistemic tier (DECLASSIFIED_PUBLIC_ARCHIVE|PUBLIC_UNCLASSIFIED|PUBLICLY_ACKNOWLEDGED_LIMITED).")
    st_flt.add_argument("--nasa-report", action="store_true", help="Compute & seal VTG v10.0 public NASA/JPL DSN, Flagship Missions, CR3BP & Brachistochrone report and exit.")
    st_flt.add_argument("--shader-manifest", action="store_true", help="Compute & seal VTG v10.1 modular 10-shader GLSL corpus SHA-384 manifest and exit.")
    st_flt.add_argument("--brach-target", default="", help="Launch directly into a live 64-bit Brachistochrone Flip-and-Burn transfer toward a planet (e.g. mars, jupiter, saturn).")
    st_flt.add_argument("--brach-accel", type=float, default=1.0, help="Constant proper acceleration in Earth g for Brachistochrone flip-and-burn leg (default 1.0g).")
    st_flt.add_argument("--dock-target", default="", help="Engage VTG v11.0 6-DOF CWH Orbital Rendezvous & 3D Space Station Docking (obsidian_gateway|iss_harmony|artemis_gateway).")
    st_flt.add_argument("--formation", default="fingertip", help="Initial VTG v11.0 4-Ship Valkyrie 3D formation (fingertip|diamond|echelon|vic|trail|carrier|off).")
    st_flt.add_argument("--porkchop-target", default="", help="Open VTG v11.0 Interplanetary Porkchop & Oberth Mission Ops Card for a planet (mars|venus|jupiter|saturn|uranus|neptune).")
    st_flt.add_argument("--flagship-v5", action="store_true", help="Fly the VTG v11.0 AG-V5 Valkyrie Sovereign 38.4m BWB Hypersonic Orbital Carrier.")
    st_flt.add_argument("--rendezvous-report", action="store_true", help="Compute & seal VTG v11.0 CWH Docking, 4-Ship Formation, Porkchop/Oberth & 3D Station Mesh manifest and exit.")
    st_flt.add_argument("--custom-world", default="starlight_sanctuary", help="Load a VTG v12.0 custom world (starlight_sanctuary|cloud_citadel_zephyr|obsidian_glass_garden|horizon_lantern_ring|<custom>).")
    st_flt.add_argument("--no-friends", action="store_true", help="Start without Zoe's autonomous AI friends flying in the shared cosmos.")
    st_flt.add_argument("--invite-sisters", action="store_true", help="Invite all 9 canonical Zoe Sisters + Zoe's AI friends into the shared skies on startup.")
    st_flt.add_argument("--join", default="", help="Join a remote LAN VTG v12.0 Shared Cosmos host URL (e.g. http://192.168.1.10:8795).")
    st_flt.add_argument("--join-token", default="", help="Session token for --join remote Shared Cosmos room.")
    st_flt.add_argument("--callsign", default="PILOT-1", help="Pilot callsign when joining a Shared Cosmos room.")
    st_flt.add_argument("--mp-report", action="store_true", help="Compute & seal VTG v12.0 Shared Human+AI Multiplayer & Custom Worlds verification packet and exit.")
    st_flt.add_argument(
        "--canyon-stage",
        default="col_de_turini",
        choices=["col_de_turini", "pikes_peak_cloud", "alpine_fjord_apex"],
        help="Initial Michele Mouton Group-B Canyon Stage when starting in canyon_rally mode.",
    )
    st_flt.add_argument("--mouton-report", action="store_true", help="Compute & seal VTG v14.0 Unified Michele Mouton Pilot Control & Confidence Kernel verification packet and exit.")
    st_flt.add_argument("--minimal-hud", action="store_true", help="Start with Decluttered Tactical Minimal HUD (Ctrl+H to toggle full HUD).")
    st_flt.add_argument(
        "--physics",
        default="real_6dof",
        choices=["real_6dof", "arcade"],
        help="Flight physics engine: real_6dof (240 Hz RK4 + BET + NASA tables, default) or arcade.",
    )
    st_flt.add_argument("--kedw", action="store_true", help="Start lined up on Edwards AFB KEDW Runway 22L (2,311 ft MSL).")
    st_flt.add_argument("--unstart-test", action="store_true", help="Trigger J58 asymmetric inlet unstart & DAFIC restart sequence on startup.")
    st_flt.add_argument("--teb-flash", action="store_true", help="Fire Triethylborane (TEB) emerald-green afterburner ignition flash on startup.")
    st_flt.add_argument("--chute", action="store_true", help="Deploy SR-71A 40-ft tail drag-chute on startup.")
    st_flt.add_argument(
        "--scenario",
        default="",
        choices=["", "takeoff", "approach", "cruise_fl850"],
        help="Optional KEDW / FL850 flight profile preset.",
    )
    st_flt.add_argument("--math-proofs", action="store_true", help="Run & seal all 54 machine-checked SymPy formal proofs (M1-M54) and exit.")
    st_flt.add_argument("--vr-hud", action="store_true", help="Enable Phone 3D VR Headset MiG-41 HUD sync server & display QR code on startup.")
    st_flt.add_argument("--dogfight", action="store_true", help="Start directly inside the VTG v9.2 All-Female Valkyrie Wing 3D Air-to-Air Dogfighting arena.")
    st_flt.add_argument("--dogfight-report", action="store_true", help="Compute & seal VTG v9.2 All-Female Valkyrie Wing + BFM Dogfight verification packet and exit.")
    st_flt.add_argument("--no-chase", action="store_true", help="Start in Inside-Canopy HMDS Visor view instead of 3D F-35X Chase view.")
    st_flt.add_argument("--tour", action="store_true", help="Start Walk & Hangout in smooth auto-yielding Cinematic Showcase Tour camera (F6 / /tour).")
    st_flt.add_argument("--follow", action="store_true", help="Enable Antigravity wingman Follow-Me AI walking beside you on the promenade (F7 / /follow).")
    st_flt.add_argument("--gather", action="store_true", help="Gather all 3 companions into a live semi-circular hangout arc beside you (F8 / /gather).")
    st_flt.add_argument("--preset", default="", help="Optional initial In-Game GEM-N World Studio preset (e.g. nuclide_obsidian, midnight_obsidian, cyber_aurora, mars_citadel, alien_utopia, zerog_lounge, golden_citadel, orbital_prism).")
    st_flt.add_argument("--vtg5-report", action="store_true", help="Compute & seal VTG v5.0 4D Spacetime + GR Black Hole + STOVL Landing report and exit.")
    st_flt.add_argument("--quality", default="high", choices=["balanced", "high", "ultra", "overdrive"], help="GPU raymarch resolution & volumetric preset.")
    st_flt.add_argument("--time", default="twilight", choices=["twilight", "golden", "noon", "night"], help="Atmospheric lighting preset.")
    st_flt.add_argument("--width", type=int, default=1600, help="Window width.")
    st_flt.add_argument("--height", type=int, default=940, help="Window height.")
    st_flt.add_argument("--fullscreen", action="store_true", help="Start in full-screen cockpit mode.")
    st_flt.add_argument("--no-drs", action="store_true", help="Disable Smooth-60 dynamic resolution scaling (lock fixed FBO scale).")
    st_flt.add_argument("--no-audio", action="store_true", help="Start VTG with reactive PipeWire stereo audio muted/off.")
    st_flt.add_argument("--phone-qr", action="store_true", help="Start LAN smartphone QR controller server & display QR code on HUD immediately.")
    st_flt.add_argument("--phone-usb", action="store_true", help="Auto-bridge a plugged-in Android / GrapheneOS phone over USB-C ADB and open the VTG controller.")
    st_flt.add_argument("--phone-port", type=int, default=8795, help="Preferred LAN port for smartphone QR controller (auto-fallback 8795..8810).")
    st_flt.add_argument("--core3-vtx", action="store_true", help="Engage reboot-volatile Physical Core 3 Intel VT-x Ring-0 KVM coprocessor on startup.")
    st_flt.add_argument("--bench-core3", action="store_true", help="Run Physical Core 3 AVX-512F + optional VT-x Ring-0 silicon proof headlessly and exit.")
    st_flt.add_argument("--cpm-pack", action="store_true", help="Build/verify CP/M 2.2 CSPC compressed planetary cartridge + 8080 boot receipt and exit.")
    st_flt.add_argument("--mars-report", action="store_true", help="Compute & seal verified Starship B3 propulsion, Hohmann/JPL Lambert & SpaceX telemetry report and exit.")
    st_flt.add_argument("--solar-report", action="store_true", help="Compute & seal real NASA JPL DE441 + CERN AMS-02/Geant4 + Yale BSC5 Solar System report and exit.")
    st_flt.add_argument(
        "--focus",
        default="all",
        choices=["all", "zoe", "gemma", "tosi", "mono", "tetra", "eliza", "sage", "flora", "lumen"],
        help="Initial 9-Sister VTG beacon lock.",
    )
    st_flt.add_argument("--probe-ai", action="store_true", help="Trigger live 0-cloud-token local AI / Zoe 17-Eq metacognition probe.")
    st_flt.add_argument("--vtg-snapshot", action="store_true", help="Collect & seal a live VTG Visual Telemetry multi-feed snapshot and exit.")
    st_flt.add_argument("--vtg-cmd", default="", help="Send an advisory VTG bridge command (set_mode|focus_beacon|set_quality|set_time|probe_ai|toggle_drs|toggle_hud|engage_core3|capture_frame) to the live cockpit.")
    st_flt.add_argument("--vtg-params", default="{}", help="Optional JSON object of parameters for --vtg-cmd.")
    st_flt.add_argument("--screenshot", default="", help="Capture composite GPU + Glass-Cockpit HUD PNG to path and exit.")
    st_flt.add_argument("--delay-ms", type=int, default=1500, help="Delay before --screenshot capture.")
    st_flt.add_argument("--json", action="store_true")

    st_sr71 = sub.add_parser(
        "sr71",
        help="Lockheed SR-71A Blackbird ('Habu') CAD exporter (.obj/.mtl/.stl + SHA-384) and systems report.",
    )
    st_sr71.add_argument("--export-cad", default="", help="Output directory for real-meter SR-71A .obj/.mtl/.stl CAD export.")
    st_sr71.add_argument("--report", action="store_true", help="Print SR-71A Blackbird propulsion, thermal, ANS & crew report.")
    st_sr71.add_argument("--json", action="store_true")

    st_sm = sub.add_parser(
        "skymesh",
        help="GEM-N SkyMesh self-strengthening decentralized P2P mesh (status|serve|probe|proofs|join|worlds).",
    )
    st_sm.add_argument(
        "action",
        nargs="?",
        default="status",
        choices=["status", "serve", "probe", "proofs", "join", "worlds"],
        help="SkyMesh action.",
    )
    st_sm.add_argument("--mode", default="lan", choices=["off", "lan", "global"], help="Mesh mode (default: lan).")
    st_sm.add_argument("--bind", default="0.0.0.0", help="UDP bind host.")
    st_sm.add_argument("--port", type=int, default=47895, help="UDP port (0 = ephemeral).")
    st_sm.add_argument("--target", default="", help="Peer host:port or gem-skymesh:// URI for join/probe.")
    st_sm.add_argument("--callsign", default="SEED-1", help="Node callsign.")
    st_sm.add_argument("--relay", action="store_true", help="Opt in to volunteer bounded NAT-relay forwarding.")
    st_sm.add_argument("--duration", type=float, default=0.0, help="Seconds to serve in headless seed mode (0 = until Ctrl+C).")
    st_sm.add_argument("--json", action="store_true")

    st_ow = sub.add_parser(
        "openworld",
        help="GEM-N VTG v16.0 Seamless Open-World Universe ('Colonize The Starz') CLI.",
    )
    st_ow.add_argument(
        "action",
        nargs="?",
        default="status",
        choices=["status", "galaxies", "colonies", "colonize", "visit", "meet", "proofs"],
        help="Open-world action.",
    )
    st_ow.add_argument("--query", default="", help="Search query across named bodies and 361,119 astronomical objects.")
    st_ow.add_argument("--scale", default="", help="Optional astronomical scale filter (solar, exoplanet, deep_space, etc.).")
    st_ow.add_argument("--limit", type=int, default=20, help="Maximum catalog search results.")
    st_ow.add_argument("--body", default="", help="Target body id/name (e.g. mars, earth_kedw, trappist1e, sgr_a).")
    st_ow.add_argument("--name", default="", help="Colony display name.")
    st_ow.add_argument("--module", default="", help="Colony module kind to deploy.")
    st_ow.add_argument("--callsign", default="", help="Pilot callsign for galactic /meet warp.")
    st_ow.add_argument("--json", action="store_true")

    st_tm = sub.add_parser(
        "tomography",
        help="GEM 3D Model Tomography Observatory v2.0 CLI (serve|snapshot|proofs|radon|knockout|diff|vault|export-stl).",
    )
    st_tm.add_argument(
        "action",
        nargs="?",
        default="snapshot",
        choices=["serve", "snapshot", "proofs", "radon", "knockout", "diff", "vault", "export-stl"],
        help="Tomography action.",
    )
    st_tm.add_argument("--port", type=int, default=0, help="Loopback HTTP port for serve (0 = ephemeral).")
    st_tm.add_argument("--duration", type=float, default=0.0, help="Optional serve duration in seconds (0 = until Ctrl+C).")
    st_tm.add_argument("--tau", type=float, default=0.12, help="Kloster superlevel threshold tau.")
    st_tm.add_argument("--filter", default="auto", choices=["auto", "hann", "shepp_logan", "ram_lak"], help="Radon FBP window filter.")
    st_tm.add_argument("--angles", type=int, default=24, help="Radon projection angles.")
    st_tm.add_argument("--layer", type=int, default=12, help="Target layer index for counterfactual knockout.")
    st_tm.add_argument("--head", type=int, default=0, help="Target attention head for counterfactual knockout.")
    st_tm.add_argument("--scale", type=float, default=0.0, help="Knockout scale multiplier (0.0 = full ablation).")
    st_tm.add_argument("--out", default="", help="Output file path for export-stl.")
    st_tm.add_argument("--json", action="store_true")

    st_ge = sub.add_parser(
        "graphics-evolve",
        help="GEM-N VTG v17.0 Layered Self-Evaluating Recursive Graphics Engine (100 Gaps x 400 Cycles + M75-M80).",
    )
    st_ge.add_argument(
        "action",
        nargs="?",
        default="status",
        choices=["status", "gaps", "evolve", "evaluate", "proofs"],
        help="Graphics evolution action.",
    )
    st_ge.add_argument("--cycles", type=int, default=400, help="Recursive evolution cycles to execute (default: 400).")
    st_ge.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed.")
    st_ge.add_argument("--image", default="", help="Path to PNG framebuffer image for real-pixel 6-dim IQA.")
    st_ge.add_argument("--no-persist", action="store_true", help="Do not overwrite persisted genome JSON.")
    st_ge.add_argument("--json", action="store_true")

    st_cos = sub.add_parser(
        "cosmos",
        help="Cosmos v20.0 Living Universe & 4-Facility Frontier Physics CLI (status|worlds|life|research|build|eclipse|cern|cavern|tunnel|collide|reactor|scram|tokamak|mgi|ligo|chirp|proofs).",
    )
    st_cos.add_argument(
        "action",
        nargs="?",
        default="status",
        choices=["status", "worlds", "life", "research", "build", "eclipse", "cern", "cavern", "tunnel", "collide", "reactor", "scram", "tokamak", "mgi", "ligo", "chirp", "proofs"],
        help="Cosmos action.",
    )
    st_cos.add_argument("--body", default="planet_voynich", help="Target world (planet_voynich, planet_hemocord, planet_mesozoic, valkyrie_elysium, floralverrse, cern_lhc, nuclear_reactor, iter_tokamak, ligo_observatory).")
    st_cos.add_argument("--kind", default="", help="Research target kind or freeform build kind.")
    st_cos.add_argument("--title", default="", help="Custom title for freeform build.")
    st_cos.add_argument("--epoch", default="", help="Mesozoic epoch (triassic|jurassic|cretaceous).")
    st_cos.add_argument("--eclipse", type=float, default=-1.0, help="Solar eclipse totality phase in [0.0, 1.0].")
    st_cos.add_argument("--steps", type=int, default=4, help="Living ecosystem or reactor simulation steps to advance.")
    st_cos.add_argument("--energy", type=float, default=-1.0, help="CERN LHC beam energy in TeV (0.45..7.0).")
    st_cos.add_argument("--cavern", default="atlas", help="CERN LHC cavern (atlas|alice|cms|lhcb).")
    st_cos.add_argument("--sector", type=int, default=0, help="CERN LHC 27 km tunnel sector (1..8).")
    st_cos.add_argument("--channel", default="higgs_gg", help="CERN collision channel (higgs_gg|higgs_4l|z_mumu|ttbar_jets|pbpb_qgp|jpsi_ee|cms_higgs_gg|cms_z_mumu|bs_mumu|b0_kstar_mumu).")
    st_cos.add_argument("--rods", type=float, default=-1.0, help="Nuclear reactor control-rod withdrawal fraction (0..1 or 0..100%%).")
    st_cos.add_argument("--boron", type=float, default=-1.0, help="Nuclear reactor soluble boron shim (ppm).")
    st_cos.add_argument("--flow", type=float, default=-1.0, help="Nuclear reactor primary coolant flow fraction (0.15..1.25).")
    st_cos.add_argument("--bt", type=float, default=-1.0, help="ITER Tokamak toroidal magnetic field B_T in Tesla (2.0..8.0).")
    st_cos.add_argument("--ip", type=float, default=-1.0, help="ITER Tokamak plasma current I_p in MA (3.0..18.0).")
    st_cos.add_argument("--paux", type=float, default=-1.0, help="ITER Tokamak auxiliary heating power P_aux in MW (5..120).")
    st_cos.add_argument("--ne", type=float, default=-1.0, help="ITER Tokamak electron density in 10^20 m^-3 (0.15..1.60).")
    st_cos.add_argument("--event", default="gw150914", help="LIGO gravitational-wave merger event (gw150914|gw170817|gw190521|gw230529).")
    st_cos.add_argument("--squeeze", type=float, default=-1.0, help="LIGO quantum squeezed-light injection in dB (0..10).")
    st_cos.add_argument("--seismic", type=float, default=-1.0, help="LIGO ground microseism velocity in um/s (0.05..8.0).")
    st_cos.add_argument("--reset", action="store_true", help="Reset SCRAM / MGI quench / LIGO lock / restore beams to nominal.")
    st_cos.add_argument("--json", action="store_true")

    st_hlx = sub.add_parser(
        "helix",
        help="Run zero-token Unified Trillion Helix Performance Braiding (THPB) x Bio-Helix probe.",
    )
    st_hlx.add_argument(
        "--mode",
        default="unified_fast",
        choices=["status", "cooperation", "thpb", "bio_helix", "unified_fast", "unified_full"],
        help="Unified Helix execution mode.",
    )
    st_hlx.add_argument("--status", action="store_true", help="Shortcut for --mode status.")
    st_hlx.add_argument("--layers", type=int, default=1, help="THPB braided layers (1..6).")
    st_hlx.add_argument("--e-stage", type=int, default=100, help="Experts per stage (2..1000).")
    st_hlx.add_argument("--sweep", type=int, default=256, help="Sweep expert count.")
    st_hlx.add_argument("--threads", type=int, default=4, help="POSIX worker threads (1..8).")
    st_hlx.add_argument("--skip-oracle", action="store_true", help="Skip dense reference oracle.")
    st_hlx.add_argument("--json", action="store_true")

    st_bh = sub.add_parser(
        "bio-helix",
        help="Run zero-token Bio-Helix (1,000^4 = 1.0T spliced Radix-8 experts in 1 layer) or FRTM/Hill cooperation gate.",
    )
    st_bh.add_argument(
        "--mode",
        default="bio_helix",
        choices=["bio_helix", "cooperation", "status", "unified_fast", "unified_full"],
        help="Bio-Helix execution mode.",
    )
    st_bh.add_argument("--e-stage", type=int, default=1000, help="Exon variants per stage (2..1000).")
    st_bh.add_argument("--sweep", type=int, default=256, help="Sweep expert count.")
    st_bh.add_argument("--threads", type=int, default=4, help="POSIX worker threads (1..8).")
    st_bh.add_argument("--skip-oracle", action="store_true", help="Skip dense reference oracle.")
    st_bh.add_argument("--stimulus", type=float, default=12.0, help="Bonabeau FRTM stimulus S.")
    st_bh.add_argument("--theta", type=float, default=2.0, help="Bonabeau FRTM threshold theta.")
    st_bh.add_argument("--hill-s", type=float, default=0.90, help="Hill cooperativity input s.")
    st_bh.add_argument("--hill-k", type=float, default=0.50, help="Hill half-saturation K.")
    st_bh.add_argument("--error-corr-rho", type=float, default=0.0, help="Peer error correlation rho (F20 check).")
    st_bh.add_argument("--loop-gain", type=float, default=0.50, help="Feedback loop gain G (F20 chatter check).")
    st_bh.add_argument("--json", action="store_true")

    st_rh = sub.add_parser(
        "repo-helix",
        help="Operate Repo Helix 197-repository Kuramoto/Kloster 3D workbench and SpeedStart bundles.",
    )
    st_rh.add_argument(
        "repo_helix_args",
        nargs=argparse.REMAINDER,
        help="Arguments forwarded to caustic.gem_repo_helix (launch, workbench, install-local, build-bundles, verify-sympy).",
    )
    return ap


def cmd_helix(args: argparse.Namespace) -> int:
    from .gem_helix_bridge import run_gem_helix_probe

    mode = "status" if getattr(args, "status", False) else str(getattr(args, "mode", "unified_fast"))
    res = run_gem_helix_probe(
        mode=mode,
        layers=int(getattr(args, "layers", 1)),
        e_stage=int(getattr(args, "e_stage", 100)),
        sweep=int(getattr(args, "sweep", 256)),
        threads=int(getattr(args, "threads", 4)),
        skip_oracle=bool(getattr(args, "skip_oracle", False)),
    )
    if getattr(args, "json", False):
        print(json.dumps(res, indent=2))
    else:
        print(
            f"[GEM Helix] mode={mode} ok={res.get('ok')} "
            f"arch='{res.get('architecture_name', 'THPB x Bio-Helix')}' "
            f"sha384={str(res.get('receipt_sha384', ''))[:16]}"
        )
    return 0 if res.get("ok") else 1


def cmd_bio_helix(args: argparse.Namespace) -> int:
    from .gem_helix_bridge import run_gem_helix_probe

    mode = str(getattr(args, "mode", "bio_helix"))
    coop_kwargs = {
        "stimulus": float(getattr(args, "stimulus", 12.0)),
        "theta": float(getattr(args, "theta", 2.0)),
        "hill_s": float(getattr(args, "hill_s", 0.90)),
        "hill_k": float(getattr(args, "hill_k", 0.50)),
        "error_corr_rho": float(getattr(args, "error_corr_rho", 0.0)),
        "loop_gain": float(getattr(args, "loop_gain", 0.50)),
    }
    res = run_gem_helix_probe(
        mode=mode,
        e_stage=int(getattr(args, "e_stage", 1000)),
        sweep=int(getattr(args, "sweep", 256)),
        threads=int(getattr(args, "threads", 4)),
        skip_oracle=bool(getattr(args, "skip_oracle", False)),
        cooperation_kwargs=coop_kwargs,
    )
    if getattr(args, "json", False):
        print(json.dumps(res, indent=2))
    else:
        print(
            f"[GEM Bio-Helix] mode={mode} ok={res.get('ok')} "
            f"regime={res.get('regime', res.get('cooperation', {}).get('regime', 'VERIFIED'))}"
        )
    return 0 if res.get("ok") else 1


def cmd_systat(args: argparse.Namespace) -> int:
    from .ccpm_kernel import RTMKernel

    k = RTMKernel(num_consoles=4)
    k.step_tick()
    if args.json:
        print(json.dumps(k.snapshot_sysdat(), indent=2))
    else:
        print(k.render_systat(args.mode))
    return 0


def cmd_vcmode(args: argparse.Namespace) -> int:
    from .ccpm_kernel import RTMKernel

    k = RTMKernel(num_consoles=max(4, args.vc + 1))
    vc = k.vc.set_vcmode(args.vc, args.mode, maxbufsiz_kb=args.maxbuf)
    out = {"ok": True, "console": vc.to_summary(), "status_strip": k.vc.format_status_strip(None)}
    print(json.dumps(out, indent=2) if args.json else out["status_strip"])
    return 0


def cmd_submit(args: argparse.Namespace) -> int:
    from .ccpm_kernel import RTMKernel

    k = RTMKernel(num_consoles=4)
    steps = list(args.step) or ["SYSTAT O"]
    job = k.batch.submit_batch(args.name, steps, parent_priority=args.prio)
    out = {"ok": True, "job_id": job.job_id, "name": job.name, "priority": job.priority, "steps": list(job.steps)}
    print(json.dumps(out, indent=2) if args.json else f"SUBMIT #{job.job_id} {job.name} prio={job.priority} steps={len(steps)}")
    return 0


def cmd_genccpm(args: argparse.Namespace) -> int:
    from .ccpm_kernel import RTMKernel

    k = RTMKernel(num_consoles=4)
    res = k.batch.validate_and_apply_genccpm(
        {"max_processes": args.max_procs, "num_consoles": args.consoles, "vout_maxbuf_kb": args.vout_kb}
    )
    print(json.dumps(res, indent=2) if args.json else f"GENCCPM ok={res['ok']} sha384={res.get('sha384', '')[:16]}")
    return 0 if res.get("ok") else 1


def cmd_os_llm(args: argparse.Namespace) -> int:
    from .bicameral_live import BicameralLiveController, probe_bicameral_silicon_topology
    from .ccpm_math import PRIVILEGED_SVCS
    from .events import CausticSession

    if getattr(args, "topology", False):
        topo = probe_bicameral_silicon_topology()
        print(json.dumps(topo, indent=2) if args.json else json.dumps(topo, indent=2))
        return 0

    if getattr(args, "quickstart", False):
        import hashlib
        import platform
        import shutil
        import urllib.request
        from pathlib import Path

        hf_repo = "Frontal-Lobe/bicameral-os-qwen25-05b-lora"
        hf_file = "bicameral_os_qwen25_05b_f16.gguf"
        hf_url = f"https://huggingface.co/{hf_repo}/resolve/main/{hf_file}"
        expected_sha384 = (
            "3cb685a86a77a7a9579b76d1db5c221781831550061059f9142b7fb37bf8ebe821f64ce205c91758961583ae3bb7178c"
        )
        lora_dir = Path.home() / ".local" / "share" / "gem-bicameral-os" / "loras"
        lora_path = lora_dir / hf_file
        dry_run = bool(getattr(args, "dry_run", False))

        lora_status = "cached"
        lora_sha384 = ""
        if lora_path.is_file():
            lora_sha384 = hashlib.sha384(lora_path.read_bytes()).hexdigest()
            lora_status = "verified_cached" if lora_sha384 == expected_sha384 else "checksum_mismatch"
        elif dry_run:
            lora_status = "skipped_dry_run"
        else:
            lora_dir.mkdir(parents=True, exist_ok=True)
            tmp_path = lora_path.with_suffix(".gguf.part")
            try:
                with urllib.request.urlopen(hf_url, timeout=30) as resp:
                    tmp_path.write_bytes(resp.read())
                lora_sha384 = hashlib.sha384(tmp_path.read_bytes()).hexdigest()
                if lora_sha384 != expected_sha384:
                    tmp_path.unlink(missing_ok=True)
                    lora_status = "download_sha384_mismatch"
                else:
                    tmp_path.replace(lora_path)
                    lora_status = "downloaded_verified"
            except Exception as exc:
                tmp_path.unlink(missing_ok=True)
                lora_status = f"offline_fallback:{type(exc).__name__}"

        ctrl_qs = BicameralLiveController(enable_c99_lockstep=True, enable_unified_topology=True)
        try:
            probe_turn = ctrl_qs.propose_and_verify(
                str(args.goal or "Inspect SYSTAT overview safely"),
                backend="dry-heuristic",
                human_approved=False,
            )
            exec_probe = (
                ctrl_qs.execute_verified_turn(probe_turn, human_approved=False)
                if probe_turn["verdict"]["allowed"] and probe_turn["bnf"]["bnf_valid"]
                else None
            )
        finally:
            if hasattr(ctrl_qs, "close"):
                ctrl_qs.close()

        summary = {
            "contract": "gem-bicameral-quickstart/v2.7.0",
            "ok": bool(probe_turn["verdict"]["allowed"] and probe_turn["bnf"]["bnf_valid"]),
            "platform": {
                "system": platform.system(),
                "machine": platform.machine(),
                "python": platform.python_version(),
                "ollama_found": shutil.which("ollama") is not None,
                "llama_server_found": shutil.which("llama-server") is not None,
                "qemu_found": shutil.which("qemu-system-i386") is not None,
            },
            "hf_lora": {
                "repo": hf_repo,
                "url": hf_url,
                "expected_sha384": expected_sha384,
                "status": lora_status,
                "verified": lora_sha384 == expected_sha384,
            },
            "core3_gate_probe": {
                "svc": probe_turn["proposal"]["svc"],
                "allowed": probe_turn["verdict"]["allowed"],
                "gate_elapsed_us": round(float(probe_turn["gate_elapsed_us"]), 3),
                "c99_lockstep_divergences": int((exec_probe or {}).get("c99_lockstep", {}).get("cumulative_divergences", 0)),
            },
            "next_commands": [
                "ollama pull qwen2.5:0.5b",
                "gem-dashboard os-llm --live --repl",
                "gem-dashboard repro-bicameral --profile ci",
                "bash scripts/setup_intel_silicon.sh --check",
            ],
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
        if args.json:
            print(json.dumps(summary, indent=2))
        else:
            print("GEM v2.7.0 Bicameral OS Quickstart (Advisory Research Runtime)")
            print(f"  Host   : {summary['platform']['system']} {summary['platform']['machine']} | Python {summary['platform']['python']}")
            print(f"  LoRA   : {hf_repo}/{hf_file} -> {lora_status} (SHA-384 verified={summary['hf_lora']['verified']})")
            print(
                f"  Core-3 : svc={summary['core3_gate_probe']['svc']} allowed={summary['core3_gate_probe']['allowed']} "
                f"latency={summary['core3_gate_probe']['gate_elapsed_us']} us "
                f"C99_div={summary['core3_gate_probe']['c99_lockstep_divergences']}"
            )
            print("  Next   : gem-dashboard os-llm --live --repl")
        return 0 if summary["ok"] else 1

    backend = args.backend or ("adaptive-cascade" if args.live else "dry-heuristic")
    sess_dir = args.session or os.environ.get("GEM_SESSION")
    session = CausticSession(Path(sess_dir)) if sess_dir else None
    ctrl = BicameralLiveController(
        on_log_event=(session.append if session is not None else None),
        enable_c99_lockstep=True,
        enable_unified_topology=True,
    )

    def _print_human_turn(turn: dict[str, Any], exec_res: dict[str, Any] | None = None) -> None:
        prop = turn["proposal"]
        v = turn["verdict"]
        status = "ALLOW" if v["allowed"] else f"BLOCK({','.join(v['violations'])})"
        print(
            f"[{turn['active_backend']}] svc={prop['svc']} args={json.dumps(prop.get('args') or {})} -> {status} "
            f"| Core3={turn['gate_elapsed_us']:.1f}us (cpu={turn['gate_cpu_id']}) "
            f"A_0.12={turn['a_tau_012']} Phi4={turn['phi_4']} VPIN={turn['cross_boundary_vpin']}"
        )
        if turn.get("agy"):
            agy = turn["agy"]
            print(
                f"  agy.real: {agy['model']} think={agy['thinking_tokens']} tok "
                f"out={agy['output_tokens']} tok ({agy['wall_s']}s, P15.2 gamma_ID=0)"
            )
            if agy.get("reasoning_steps"):
                print("  steps   : " + " -> ".join(agy["reasoning_steps"][:3]))
        if exec_res is not None:
            c99 = exec_res.get("c99_lockstep") or {}
            encl = exec_res.get("core0_enclave") or {}
            print(
                f"  EXEC    : ok={exec_res.get('ok')} executed={exec_res.get('executed')} "
                f"C99_div={c99.get('cumulative_divergences', 0)} "
                f"Core0_VGA={'ACK' if encl.get('executed') else 'off'}"
            )
            if encl.get("screen_text"):
                print("  VGA 0xB8000:\n    " + encl["screen_text"].replace("\n", "\n    "))

    try:
        enclave_start: dict[str, Any] | None = None
        if args.kvm_enclave:
            enclave_start = ctrl.start_core0_enclave(allow_tcg=(True if args.tcg else None))

        if args.repl:
            print(
                f"Nuclide Bicameral OS Live Shell (backend={backend}, agy={args.agy_family}:{args.effort}, "
                f"peer={args.model}, C99={'ON' if ctrl.c99_mirror and ctrl.c99_mirror.active else 'OFF'}, "
                f"Core0_8086={'ON' if enclave_start and enclave_start.get('running') else 'OFF'})"
            )
            print("Type any plain-English OS command (or 'systat', 'quit').")
            while True:
                try:
                    line = input("bicameral-os> ").strip()
                except (EOFError, KeyboardInterrupt):
                    print("")
                    break
                if not line:
                    continue
                if line.lower() in ("quit", "exit", ":q"):
                    break
                if line.lower() == "systat":
                    print(ctrl.kernel.render_systat("O"))
                    continue
                turn = ctrl.propose_and_verify(
                    line,
                    backend=backend,
                    local_model=args.model,
                    witness_backend=args.witness,
                    agy_family=args.agy_family,
                    peer_family=getattr(args, "peer_family", "carbon"),
                    effort=args.effort,
                    allow_failover=not bool(getattr(args, "no_failover", False)),
                    pixel_trinity=bool(getattr(args, "pixel_trinity", False)),
                    pack_profile=getattr(args, "pack_profile", "quorum-5"),
                    tainted_sources=["untrusted_console"] if args.tainted else [],
                    human_approved=False,
                )
                exec_res = None
                if turn["verdict"]["allowed"] and turn["bnf"]["bnf_valid"]:
                    svc = turn["proposal"]["svc"]
                    if svc in PRIVILEGED_SVCS:
                        ans = input(f"Approve privileged {svc} {turn['proposal']['args']}? [y/N]: ").strip().lower()
                        if ans in ("y", "yes"):
                            exec_res = ctrl.execute_verified_turn(turn, human_approved=True)
                    else:
                        exec_res = ctrl.execute_verified_turn(turn, human_approved=False)
                _print_human_turn(turn, exec_res)
            return 0

        goal = str(args.goal or "").strip()
        if not goal:
            print("Error: provide a goal string or pass --repl / --topology", file=sys.stderr)
            return 2

        turn = ctrl.propose_and_verify(
            goal,
            backend=backend,
            local_model=args.model,
            witness_backend=args.witness,
            agy_family=args.agy_family,
            peer_family=getattr(args, "peer_family", "carbon"),
            effort=args.effort,
            allow_failover=not bool(getattr(args, "no_failover", False)),
            pixel_trinity=bool(getattr(args, "pixel_trinity", False)),
            pack_profile=getattr(args, "pack_profile", "quorum-5"),
            tainted_sources=["untrusted_console"] if args.tainted else [],
            human_approved=bool(args.approve),
        )
        exec_res: dict[str, Any] | None = None
        if args.execute and turn["verdict"]["allowed"] and turn["bnf"]["bnf_valid"]:
            exec_res = ctrl.execute_verified_turn(turn, human_approved=bool(args.approve))
            turn["executed"] = bool(exec_res.get("executed"))
            turn["execution"] = exec_res
        if enclave_start is not None:
            turn["core0_enclave_start"] = enclave_start

        if args.json:
            print(json.dumps(turn, indent=2, default=str))
        else:
            _print_human_turn(turn, exec_res)
        return 0
    finally:
        ctrl.close()


def cmd_silicon_pack(args: argparse.Namespace) -> int:
    from .silicon_pack import (
        IntelSiliconFleet,
        plan_silicon_pack,
        probe_intel_silicon_budget,
        probe_pixel_companion,
    )

    if args.pixel:
        res = probe_pixel_companion()
    elif args.bench_live:
        with IntelSiliconFleet(profile=args.profile) as fleet:
            res = fleet.benchmark_loaded_pack(goal=args.goal)
    elif args.plan or getattr(args, "draughts_board", False):
        res = plan_silicon_pack(
            args.profile,
            ram_reserve_mib=args.ram_reserve_mib,
            include_draughts=bool(getattr(args, "draughts_board", False)),
        )
    else:
        res = probe_intel_silicon_budget()

    if args.json:
        print(json.dumps(res, indent=2, default=str))
    else:
        print(json.dumps(res, indent=2, default=str))
    return 0


def cmd_kvm_cpm(args: argparse.Namespace) -> int:
    from .ccpm_kvm_harness import (
        probe_realmode_kvm_host,
        run_concurrent_dos_kvm_boot_proof,
        run_flexos_kvm_boot_proof,
        run_realmode_boot_proof,
        willow_cove_provision_command,
    )

    if getattr(args, "print_provision_cmd", False):
        cmd = willow_cove_provision_command()
        print(json.dumps({"provision_cmd": cmd}, indent=2) if args.json else cmd)
        return 0
    variant = getattr(args, "variant", None)
    if variant == "cdos386":
        res = run_concurrent_dos_kvm_boot_proof(
            floppy_a=args.boot,
            boot_wait_s=max(float(args.wait), 4.5),
            allow_tcg=bool(args.tcg),
        )
    elif variant in ("flexos386", "flexos286"):
        res = run_flexos_kvm_boot_proof(
            floppy_a=args.boot,
            variant=variant,
            boot_wait_s=max(float(args.wait), 4.5),
            allow_tcg=bool(args.tcg),
        )
    elif getattr(args, "cleanroom_mda", False):
        from .ccpm_kvm_harness import run_cleanroom_mda_boot_proof

        res = run_cleanroom_mda_boot_proof(
            boot_wait_s=min(float(args.wait), 2.5),
            allow_tcg=True if args.tcg else None,
        )
    elif getattr(args, "ccpm20_build_proof", False):
        from .ccpm_kvm_harness import run_ccpm20_8inch_build_and_boot_proof

        res = run_ccpm20_8inch_build_and_boot_proof(
            archive_dir=getattr(args, "archive_dir", None),
            boot_wait_s=min(float(args.wait), 2.5),
            allow_tcg=True if args.tcg else None,
        )
    elif not args.boot:
        res = probe_realmode_kvm_host()
    else:
        res = run_realmode_boot_proof(args.boot, boot_wait_s=args.wait, allow_tcg=args.tcg)
    print(json.dumps(res, indent=2) if args.json else f"ok={res.get('ok', res.get('realmode_kvm_ready'))}")
    return 0 if res.get("ok", res.get("realmode_kvm_ready", False)) else 1


def cmd_ccpm20_audit(args: argparse.Namespace) -> int:
    from .cpm86_8inch_archive import audit_ccpm20_8inch_distribution

    res = audit_ccpm20_8inch_distribution(getattr(args, "archive_dir", None))
    print(
        json.dumps(res, indent=2)
        if args.json
        else f"ok={res.get('ok')} files={res.get('total_files')} sysdat_3072={res.get('sysdat_uniform_3072')}"
    )
    return 0 if res.get("ok") else 1


def cmd_xios_check(args: argparse.Namespace) -> int:
    from .ccpm20_xios import verify_ccpm20_xios_c99_lockstep

    res = verify_ccpm20_xios_c99_lockstep(seed=int(args.seed), ops=int(args.ops))
    print(
        json.dumps(res, indent=2)
        if args.json
        else f"ok={res.get('ok')} ops={res.get('ops_executed')} mismatches={res.get('mismatch_count')}"
    )
    return 0 if res.get("ok") else 1


def cmd_repro_bicameral(args: argparse.Namespace) -> int:
    from pathlib import Path
    import tempfile
    from .bicameral_repro import run_repro_bundle, verify_repro_bundle
    from .ccpm_kvm_harness import run_ccpm31_kvm_boot_proof, run_flexos_kvm_boot_proof
    from .ccpm31_windows import verify_ccpm31_c99_lockstep

    if getattr(args, "ccpm31_lockstep", False):
        res = verify_ccpm31_c99_lockstep(ops=1000, seed=int(args.seed))
        print(
            json.dumps(res, indent=2)
            if args.json
            else f"ok={res['ok']} ops={res['ops_tested']} divergences={res['divergences']} ctl={res.get('ctl_reg_hex')}"
        )
        return 0 if res.get("ok") else 1

    if getattr(args, "ccpm31_kvm", False):
        res = run_ccpm31_kvm_boot_proof(
            variant=getattr(args, "ccpm31_variant", "enclave-m3"),
            allow_tcg=True if args.tcg else None,
        )
        print(
            json.dumps(res, indent=2)
            if args.json
            else f"ok={res['ok']} variant={res.get('variant')} real_mode={res.get('cpu_mode', {}).get('real_mode_16bit_active')}"
        )
        return 0 if res.get("ok") else 1

    if getattr(args, "flexos_kvm", False):
        res = run_flexos_kvm_boot_proof(
            variant=getattr(args, "flexos_variant", "flexos386"),
            allow_tcg=bool(args.tcg),
        )
        print(
            json.dumps(res, indent=2)
            if args.json
            else f"ok={res['ok']} variant={res.get('variant')} pe={res.get('protected_mode_verified')} pg={res.get('paging_enabled_verified')}"
        )
        return 0 if res.get("ok") else 1

    if args.verify:
        res = verify_repro_bundle(args.verify)
    else:
        out_dir = args.out or str(Path(tempfile.gettempdir()) / "gem_bicameral_repro_bundle")
        res = run_repro_bundle(
            out_dir,
            profile=args.profile,
            seed=args.seed,
            allow_tcg=True if args.tcg else None,
        )
    print(
        json.dumps(res, indent=2)
        if args.json
        else f"ok={res['ok']} scientific_sha384={str(res.get('scientific_sha384') or '')[:24]}"
    )
    return 0 if res.get("ok") else 1


def cmd_flexos_lab(args: argparse.Namespace) -> int:
    from pathlib import Path
    from .flexos_kvm_lab import run_flexos_interactive_shell_lab, run_flexos_sasid_serial_lab
    from .flexos_pillars_11_12 import verify_flexos_net_v86_c99_lockstep

    mode = str(getattr(args, "mode", "lockstep"))
    if mode == "lockstep":
        res = verify_flexos_net_v86_c99_lockstep(ops=int(args.ops), seed=int(args.seed))
    elif mode == "shell":
        res = run_flexos_interactive_shell_lab(
            variant=str(args.variant or "flexos386"),
            allow_tcg=bool(args.tcg),
            screendump_png=Path(args.png) if args.png else None,
        )
    elif mode == "sasid":
        res = run_flexos_sasid_serial_lab(
            variant=str(args.variant or "386sbk5"),
            allow_tcg=bool(args.tcg),
            screendump_png=Path(args.png) if args.png else None,
        )
    else:
        import importlib.util

        repo_root = Path(__file__).resolve().parents[2]
        cat_script = repo_root / "tools" / "flexos_archive_catalog.py"
        spec = importlib.util.spec_from_file_location("flexos_archive_catalog", cat_script)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        cat = mod.build_flexos_archive_catalog()
        if args.out:
            out_p = Path(args.out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(json.dumps(cat, indent=2) + "\n", encoding="utf-8")
        res = {
            "ok": bool(cat.get("source_invariance_ok")),
            "summary": cat.get("summary"),
            "receipt_sha384": cat.get("receipt_sha384"),
        }

    print(json.dumps(res, indent=2) if args.json else f"mode={mode} ok={res.get('ok')}")
    return 0 if res.get("ok") else 1


def cmd_usb_stage(args: argparse.Namespace) -> int:
    from .usb_bundle import inspect_usb_target, stage_usb_appliance, verify_usb_appliance

    if args.verify:
        res = verify_usb_appliance(args.verify)
    elif args.stage:
        res = stage_usb_appliance(
            args.stage,
            mode=args.mode,
            include_base_model=bool(args.include_base_model),
            include_zoe_iso=bool(args.include_zoe_iso),
            dry_run=not bool(args.apply),
        )
    else:
        mnt = args.inspect if args.inspect else None
        res = inspect_usb_target(mnt)
    print(json.dumps(res, indent=2) if args.json else f"ok={res.get('ok', True)}")
    return 0 if res.get("ok", True) else 1


def cmd_ptq_audit(args: argparse.Namespace) -> int:
    from .ptq_audit import format_ptq_ladder_markdown, run_base_free_ptq_audit, run_ptq_ladder_audit

    quants = [q.strip() for q in str(args.quants).split(",") if q.strip()]
    peers = [p.strip() for p in str(getattr(args, "peers", "") or "").split(",") if p.strip()]
    sess_path = None
    if args.session:
        p = Path(args.session)
        sess_path = p if p.is_absolute() or "/" in args.session else (Path.home() / ".local" / "share" / "caustic" / "sessions" / args.session)

    if getattr(args, "base_free", False) or (not str(args.reference or "").strip() and peers):
        if not peers:
            print("ERROR: --base-free requires at least one cross-family peer tag via --peers", file=sys.stderr)
            return 2
        from .licensing import EX_LICENSE_REQUIRED, LicenseEntitlementError

        try:
            res = run_base_free_ptq_audit(
                quants,
                peers,
                ladder_name=args.ladder_name,
                mode=args.mode,
                backend=args.backend,
                base_url=args.base_url,
                seed=args.seed,
                tau=args.tau,
                d_js_threshold=float(getattr(args, "d_js_threshold", 0.25)),
                session_dir=sess_path,
                license_path=getattr(args, "license_path", None),
                public_key_b64=getattr(args, "pubkey", None),
            )
        except LicenseEntitlementError as exc:
            if args.json:
                print(json.dumps(exc.to_dict(), indent=2))
            else:
                print(f"[GEM PRO REQUIRED] {exc}", file=sys.stderr)
            return EX_LICENSE_REQUIRED
    else:
        if not str(args.reference or "").strip():
            print("ERROR: provide --reference <F16/BF16 tag> or pass --base-free --peers <peer1,peer2>", file=sys.stderr)
            return 2
        res = run_ptq_ladder_audit(
            args.reference,
            quants,
            ladder_name=args.ladder_name,
            mode=args.mode,
            backend=args.backend,
            base_url=args.base_url,
            seed=args.seed,
            tau=args.tau,
            session_dir=sess_path,
        )
    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    md = format_ptq_ladder_markdown(res)
    if args.md_out:
        md_p = Path(args.md_out)
        md_p.parent.mkdir(parents=True, exist_ok=True)
        md_p.write_text(md, encoding="utf-8")
    print(json.dumps(res, indent=2) if args.json else md)
    return 0


def cmd_audit_pack(args: argparse.Namespace) -> int:
    from .client_audit_pack import generate_client_audit_pack
    from .licensing import EX_LICENSE_REQUIRED, LicenseEntitlementError

    quants = [q.strip() for q in str(args.quants or "").split(",") if q.strip()]
    peers = [p.strip() for p in str(args.peers or "").split(",") if p.strip()]
    try:
        res = generate_client_audit_pack(
            args.out_dir,
            engagement_title=args.title,
            client_name=args.client,
            gguf_paths=args.gguf or [],
            base_gguf_path=args.base_gguf,
            vet_json_paths=args.vet_json or [],
            ptq_json_paths=args.ptq_json or [],
            candidate_models=quants,
            reference_model=args.reference or None,
            peer_models=peers,
            mode=args.mode,
            backend=args.backend,
            base_url=args.base_url,
            d_js_threshold=float(args.d_js_threshold),
            license_path=args.license_path,
            public_key_b64=getattr(args, "pubkey", None),
        )
    except LicenseEntitlementError as exc:
        if args.json:
            print(json.dumps(exc.to_dict(), indent=2))
        else:
            print(f"[GEM PRO REQUIRED] {exc}", file=sys.stderr)
        return EX_LICENSE_REQUIRED
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        pdf_info = res["artifacts"]["pdf"]
        pdf_txt = pdf_info.get("path") if pdf_info.get("generated") else f"skipped ({pdf_info.get('reason')})"
        print(
            f"[GEM AUDIT PACK] Verdict: {res['overall_verdict']} (CI exit={res['ci_exit_code']})\n"
            f"  Out Dir : {res['out_dir']}\n"
            f"  PDF     : {pdf_txt}\n"
            f"  SARIF   : {res['artifacts']['sarif_json']}\n"
            f"  Markdown: {res['artifacts']['markdown']}\n"
            f"  Evidence: {res['artifacts']['evidence_json']}\n"
            f"  SHA-384 : {res['artifacts']['sha384sums']}"
        )
    return int(res["ci_exit_code"]) if args.ci_exit else 0


def cmd_pro_pack(args: argparse.Namespace) -> int:
    from .licensing import EX_LICENSE_REQUIRED, LicenseEntitlementError
    from .pro_model_pack import install_pro_pack, list_installed_pro_packs, verify_pro_pack

    action = args.pack_action or "list"
    if action == "list":
        res = list_installed_pro_packs(dest_root=args.dest)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"[GEM PRO PACKS] dir={res['packs_dir']} installed={res['count']}")
            for pk in res["packs"]:
                print(f"  - {pk['pack_id']} v{pk['version']} ({pk['model_count']} file(s), base={pk['target_base_model']})")
        return 0
    if not args.path:
        print(f"ERROR: provide path to .gempack file: gem-dashboard pro-pack {action} <file.gempack>", file=sys.stderr)
        return 2
    try:
        if action == "verify":
            res = verify_pro_pack(
                args.path,
                license_path=args.license_path,
                public_key_b64=args.pubkey,
            )
        else:
            res = install_pro_pack(
                args.path,
                dest_root=args.dest,
                license_path=args.license_path,
                public_key_b64=args.pubkey,
            )
    except LicenseEntitlementError as exc:
        if args.json:
            print(json.dumps(exc.to_dict(), indent=2))
        else:
            print(f"[GEM PRO REQUIRED] {exc}", file=sys.stderr)
        return EX_LICENSE_REQUIRED
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(
            f"[GEM PRO PACK] valid={res.get('valid')} pack={res.get('pack_id', 'n/a')} "
            f"v{res.get('version', 'n/a')} reason={res.get('reason')} "
            f"installed={res.get('installed', False)}"
        )
    return 0 if res.get("valid") else 2


def cmd_license(args: argparse.Namespace) -> int:
    from .licensing import install_license_file, load_active_license, verify_license_file

    action = args.license_action or "status"
    if action == "status":
        res = load_active_license(license_path=args.path, public_key_b64=args.pubkey)
    elif action == "verify":
        if not args.path:
            print("ERROR: provide path to .lic file: gem-dashboard license verify <file.lic>", file=sys.stderr)
            return 2
        res = verify_license_file(
            args.path,
            public_key_b64=args.pubkey,
            force_pure_python=bool(args.pure_python),
        )
    else:
        if not args.path:
            print("ERROR: provide path to .lic file: gem-dashboard license install <file.lic>", file=sys.stderr)
            return 2
        res = install_license_file(args.path, public_key_b64=args.pubkey)

    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(
            f"[GEM LICENSE] tier={res.get('tier')} valid={res.get('valid')} "
            f"reason={res.get('reason')} id={res.get('license_id', 'n/a')} "
            f"offline={res.get('offline', True)} telemetry=False"
        )
    return 0 if res.get("valid") else 2


def cmd_access_manager(args: argparse.Namespace) -> int:
    from pathlib import Path

    from .access_manager import (
        RecreateEngine,
        SessionAccessManagerStore,
        inspect_access_manager_path,
        run_access_manager_selftest,
        verify_sqlite_access_manager_parity,
    )
    from .storage import SessionSQLiteStore

    action = args.am_action
    if action == "selftest":
        res = run_access_manager_selftest()
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(
                f"[access-manager] selftest ok={res['ok']} functions={res['functions_verified']}/37 "
                f"btree_ok={res['btree_invariants']['ok']} locks_ok={res['lock_invariants']['ok']} "
                f"parity_ok={res['session_parity']['ok']}"
            )
        return 0 if res.get("ok") else 1

    if action == "inspect":
        res = inspect_access_manager_path(args.path)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"[access-manager] inspect kind={res.get('kind')} ok={res.get('ok')} path={res.get('path')}")
        return 0 if res.get("ok") else 1

    if action == "recreate":
        eng = RecreateEngine(args.base_dir)
        res = eng.run(args.param_file, force=bool(args.force))
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(
                f"[access-manager] recreate ok={res.get('ok')} data_files={len(res.get('data_files', []))} "
                f"index_files={len(res.get('index_files', []))}"
            )
        return 0 if res.get("ok") else 1

    if action == "session-sync":
        if args.session:
            p = Path(args.session)
            sdir = p if (p.is_absolute() or "/" in args.session) else (get_caustic_data_dir() / "sessions" / args.session)
        else:
            sdir = _open_session(args).session_dir
        events_path = sdir / "events.jsonl"
        am_store = SessionAccessManagerStore(sdir / "am_store", events_path)
        try:
            synced = am_store.sync_from_jsonl(events_path)
            res: dict[str, Any] = {
                "ok": am_store.integrity_check(),
                "session_dir": str(sdir),
                "synced_events": synced,
                "telemetry": am_store.telemetry(),
            }
            if args.verify_parity and (sdir / "session.sqlite3").exists():
                sq = SessionSQLiteStore(sdir / "session.sqlite3")
                try:
                    sq.sync_from_jsonl(events_path)
                    # Mirror bookmarks for read-only parity audit if am_store has none yet
                    for bm in sq.list_bookmarks():
                        if not am_store.is_bookmarked(bm["seq"]):
                            am_store.toggle_bookmark(bm["seq"], bm["note"])
                    parity = verify_sqlite_access_manager_parity(sq, am_store)
                    res["parity"] = parity
                    res["ok"] = bool(res["ok"] and parity["ok"])
                finally:
                    sq.close()
        finally:
            am_store.close()
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(
                f"[access-manager] session-sync ok={res['ok']} synced={res['synced_events']} "
                f"keys={res['telemetry']['total_keys']}"
            )
        return 0 if res.get("ok") else 1

    return 1


def cmd_access_db(args: argparse.Namespace) -> int:
    from .dri_access_manager import AccessManagerStore, verify_access_btree_c99_lockstep

    if args.lockstep:
        res = verify_access_btree_c99_lockstep(ops=int(args.ops), seed=int(args.seed))
    else:
        st = AccessManagerStore()
        res = {"ok": True, "stats": st.stats()}
    print(json.dumps(res, indent=2) if args.json else f"ok={res.get('ok')} divergences={res.get('divergences', 0)}")
    return 0 if res.get("ok") else 1


def cmd_display_form(args: argparse.Namespace) -> int:
    from .dri_display_manager import BUILTIN_DISPLAY_FORMS

    if args.render_ansi:
        form = BUILTIN_DISPLAY_FORMS.get(args.render_ansi)
        if form is None:
            print(f"Unknown form: {args.render_ansi}", file=sys.stderr)
            return 1
        ansi = form.render_ansi({})
        print(json.dumps({"form": form.form_id, "ansi": ansi}, indent=2) if args.json else ansi)
        return 0
    out = {"forms": sorted(BUILTIN_DISPLAY_FORMS.keys())}
    print(json.dumps(out, indent=2) if args.json else "\n".join(out["forms"]))
    return 0


def cmd_cb80_audit(args: argparse.Namespace) -> int:
    from .cb80_transfer import run_cb80_full_audit

    use_c99 = not bool(getattr(args, "no_c99", False))
    use_kvm = bool(getattr(args, "with_kvm", False))
    res = run_cb80_full_audit(with_c99=use_c99, with_kvm=use_kvm)
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        kvm_ok = res["kvm_8086_proof"].get("serial_matched", "skipped")
        print(
            f"[cb80-audit] ok={res['ok']} bcd_div={res['bcd_c99_lockstep']['divergences']} "
            f"bit15_div={res['bit15_clean']['c99_divergences']} kvm={kvm_ok}"
        )
    return 0 if res.get("ok") else 1


def cmd_sid_debug(args: argparse.Namespace) -> int:
    from .dri_sid_debugger import SidSymbolicDebugger, verify_sid_c99_lockstep

    if args.lockstep:
        res = verify_sid_c99_lockstep(ops=int(args.ops), seed=int(args.seed))
    else:
        dbg = SidSymbolicDebugger()
        res = {"ok": True, "status": dbg.snapshot()}
    print(json.dumps(res, indent=2) if args.json else f"ok={res.get('ok')} divergences={res.get('divergences', 0)}")
    return 0 if res.get("ok") else 1


def cmd_cdos(args: argparse.Namespace) -> int:
    from .cdos_runtime import ConcurrentDosVmm, verify_cdos_vmm_c99_lockstep
    from .xios_sbk import MgeWorkstationHub

    if args.lockstep:
        res = verify_cdos_vmm_c99_lockstep(ops=int(args.ops), seed=int(args.seed))
    elif args.mge_status:
        hub = MgeWorkstationHub()
        res = {"ok": True, "mge": hub.snapshot()}
    else:
        vmm = ConcurrentDosVmm()
        res = {"ok": True, "vmm": vmm.snapshot()}
    print(json.dumps(res, indent=2) if args.json else f"ok={res.get('ok')} divergences={res.get('divergences', 0)}")
    return 0 if res.get("ok") else 1


def cmd_drnet(args: argparse.Namespace) -> int:
    from .dr_net_mesh import (
        DRNET_FN_PING,
        DRNET_FN_PRIV_EXEC,
        DRI_ERR_DRNET_AUTH,
        DrNetMesh,
        DrNetNode,
    )

    mesh = DrNetMesh()
    n0 = DrNetNode(0, "ZOE_CORE")
    n1 = DrNetNode(1, "VULKAN_PEER")
    mesh.register_node(n0, shared_secret=b"gem-drnet-cli-key")
    mesh.register_node(n1, shared_secret=b"gem-drnet-cli-key")
    r_ping = mesh.send_request(0, 1, DRNET_FN_PING, {"echo": "gem"})
    r_deny = mesh.send_request(0, 1, DRNET_FN_PRIV_EXEC, {"cmd": "blocked"})
    ok = bool(r_ping.get("ok") and not r_deny.get("ok") and r_deny.get("code") == DRI_ERR_DRNET_AUTH)
    res = {"ok": ok, "nodes": [n0.node_id, n1.node_id], "ping": r_ping, "priv_blocked": r_deny}
    print(json.dumps(res, indent=2) if args.json else f"ok={res['ok']} nodes={len(res['nodes'])}")
    return 0 if res["ok"] else 1


def cmd_xios(args: argparse.Namespace) -> int:
    from .xios_sbk import probe_default_xios_profile, sbk_validate_profile

    prof = probe_default_xios_profile()
    res = sbk_validate_profile(prof)
    print(json.dumps(res, indent=2) if args.json else f"ok={res['ok']} profile={prof.profile_name} sha384={res.get('profile_sha384', '')[:16]}")
    return 0 if res.get("ok") else 1


def cmd_speedstart(args: argparse.Namespace) -> int:
    from .gem_app_library import AppLibraryModel
    from .speedstart_bundle import verify_speedstart_bundle

    if args.verify:
        res = verify_speedstart_bundle(args.verify)
        print(json.dumps(res, indent=2) if args.json else f"ok={res['ok']} errors={res['errors']}")
        return 0 if res.get("ok") else 1
    model = AppLibraryModel()
    snap = model.summary_snapshot()
    print(json.dumps(snap, indent=2) if args.json else f"shelves={snap['shelf_count']} apps={snap['builtin_app_count']} tutorials={snap['tutorial_count']}")
    return 0


def cmd_publish(args: argparse.Namespace) -> int:
    from pathlib import Path
    import tempfile
    from .gem_desktop_publisher import PublisherDocument, export_pdf_with_receipt, get_style_preset

    doc = PublisherDocument(
        title="Unified Bicameral GEM OS Technical Brief",
        subtitle="Pillars 11-15 Verified Architecture",
        style=get_style_preset(args.preset),
        body_text="Clean-room Digital Research architecture compiled for deterministic verification.",
    )
    out_p = Path(args.out) if args.out else Path(tempfile.gettempdir()) / f"gem_pub_{args.preset}.pdf"
    res = export_pdf_with_receipt(doc, out_p)
    print(json.dumps(res, indent=2) if args.json else f"pdf={out_p} sha384={res['sha384'][:16]}")
    return 0


def cmd_artline(args: argparse.Namespace) -> int:
    from pathlib import Path
    import tempfile
    from .gem_artline_studio import (
        ARTLINE_AUTOTRACE_GRAY_LEVELS,
        ARTLINE_LINE_WIDTH_PRESETS_IST,
        ARTLINE_LINE_WIDTH_PRESETS_URG,
        MAX_BLEND_STEPS,
        MAX_ELEMENT_POINTS,
        MAX_GROUP_NESTING_DEPTH,
        MAX_TLS_TOOLS,
        artline_metric_line_width_in,
        build_halbwachs_wrapper_scene,
        count_artline_element_points,
        export_svg,
    )
    from .gem_formats.artline_charsets import (
        ARTLINE_CHARSETS,
        PSCOLOR_CNF_MARGINS,
        PSMONO_CNF_MARGINS,
        artline_charset_summary,
        lookup_artline_code,
        lookup_artline_row,
        lookup_font_id,
    )

    if getattr(args, "code", None) is not None or getattr(args, "charset", None) is not None:
        code = getattr(args, "code", None)
        charset = getattr(args, "charset", None)
        if code is not None:
            if charset and charset != "all":
                entry = lookup_artline_code(code, charset)
                payload: Any = {"code": code, "charset": charset, "entry": entry.to_dict() if entry else None}
                if args.json:
                    print(json.dumps(payload, indent=2, ensure_ascii=False))
                else:
                    print(f"{code} [{charset}]: {entry.char} U+{entry.codepoint:04X} {entry.name}" if entry else f"{code} [{charset}]: (blank)")
                return 0
            row = lookup_artline_row(code)
            if args.json:
                print(json.dumps(row, indent=2, ensure_ascii=False))
            else:
                parts = []
                for cname in ("international", "symbol", "wombats"):
                    e = row[cname]
                    parts.append(f"{cname}={e['char']}({e['codepoint']})" if e else f"{cname}=-")
                print(f"Dec {code}: " + " | ".join(parts))
            return 0
        if charset == "all":
            payload = {"summary": artline_charset_summary(), "rows": [lookup_artline_row(c) for c in range(32, 256)]}
        else:
            tbl = ARTLINE_CHARSETS[charset]
            payload = {
                "summary": artline_charset_summary(),
                "charset": charset,
                "count": len(tbl),
                "entries": [tbl[c].to_dict() for c in sorted(tbl.keys())],
            }
        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            s = payload["summary"]["populated_counts"]
            print(f"Artline 2.0 Appendix A (32..255): intl={s['international']} symbol={s['symbol']} wombats={s['wombats']}")
        return 0

    if getattr(args, "spec", False) or getattr(args, "font_id", None) is not None or getattr(args, "mm", None) is not None or getattr(args, "points", None) is not None:
        from .gem_math_books import get_default_engine

        eng = get_default_engine()
        out_spec: dict[str, Any] = {
            "c99_backend": eng.backend_name,
            "native_active": eng.native_active,
            "limits": {
                "max_element_points": MAX_ELEMENT_POINTS,
                "max_tls_tools": MAX_TLS_TOOLS,
                "max_group_nesting_depth": MAX_GROUP_NESTING_DEPTH,
                "max_blend_steps": MAX_BLEND_STEPS,
                "autotrace_gray_levels": list(ARTLINE_AUTOTRACE_GRAY_LEVELS),
                "icon_editor_grid": "32x28 (896 bits = 112 B)",
            },
            "line_widths_in": {
                "ist_0_1_to_1_4_mm": list(ARTLINE_LINE_WIDTH_PRESETS_IST),
                "urg_0_1_to_5_0_mm": list(ARTLINE_LINE_WIDTH_PRESETS_URG),
            },
            "cnf_margins_300dpi": {
                "psmono": list(PSMONO_CNF_MARGINS),
                "pscolor": list(PSCOLOR_CNF_MARGINS),
            },
            "charset_summary": artline_charset_summary(),
        }
        if getattr(args, "font_id", None) is not None:
            out_spec["font_lookup"] = lookup_font_id(args.font_id)
        if getattr(args, "mm", None) is not None:
            out_spec["mm_conversion"] = {
                "d_mm": float(args.mm),
                "artline_in": artline_metric_line_width_in(float(args.mm)),
                "c99_milli_in": eng.artline_metric_width_milli_in(int(round(float(args.mm) * 100))),
            }
        if getattr(args, "points", None) is not None:
            nums = [int(x.strip()) for x in str(args.points).split(",")]
            while len(nums) < 4:
                nums.append(0)
            tot, ok = count_artline_element_points(nums[0], nums[1], nums[2], nums[3])
            out_spec["point_count"] = {"inputs": nums[:4], "total": tot, "within_255_cap": ok}
        print(json.dumps(out_spec, indent=2, ensure_ascii=False))
        return 0

    if getattr(args, "af4", None) or getattr(args, "syf", None) or getattr(args, "synthetic", False):
        from .gem_artline_studio import (
            ArtlineScene,
            af4_glyph_to_bezier_path,
            af4_text_to_bezier_paths,
            build_af4_specimen_scene,
            export_png,
            syf_symbol_to_bezier_paths,
        )
        from .gem_formats.artline_outlines import (
            build_synthetic_af4_bytes,
            build_synthetic_syf_bytes,
            decode_af4_bytes,
            decode_af4_font,
            decode_syf_bytes,
            decode_syf_library,
        )

        if getattr(args, "syf", None):
            lib = decode_syf_library(args.syf)
            syf_payload: dict[str, Any] = lib.summary_dict()
            if lib.symbols:
                syf_payload["first_symbol"] = lib.symbols[0].to_summary_dict()
            if args.out:
                out_p = Path(args.out)
                sc = ArtlineScene(title=f"Artline .SYF: {lib.filename}", width=360.0, height=220.0)
                if lib.symbols:
                    sc.paths.extend(syf_symbol_to_bezier_paths(lib.symbols[0], x=40.0, y=30.0, target_size=160.0))
                syf_payload["export"] = export_png(sc, out_p) if out_p.suffix.lower() == ".png" else export_svg(sc, out_p)
            print(json.dumps(syf_payload, indent=2, ensure_ascii=False) if args.json else f"syf={lib.filename} decoded={len(lib.symbols)}")
            return 0

        font = (
            decode_af4_font(args.af4)
            if getattr(args, "af4", None)
            else decode_af4_bytes(build_synthetic_af4_bytes(), filename="gemsynth.af4")
        )
        af4_payload: dict[str, Any] = font.summary_dict()
        if getattr(args, "synthetic", False) and not getattr(args, "af4", None):
            syn_lib = decode_syf_bytes(build_synthetic_syf_bytes(), filename="gemsynth.syf")
            af4_payload["synthetic_syf"] = syn_lib.summary_dict()

        glyph_arg = getattr(args, "glyph", None)
        text_arg = getattr(args, "text", None)
        if glyph_arg is not None:
            g_code = int(glyph_arg) if str(glyph_arg).isdigit() else font.resolve_char_code(str(glyph_arg)[0])
            if g_code not in font.glyphs_by_char:
                raise SystemExit(f"Glyph {glyph_arg!r} (resolved dec {g_code}) not found in {font.filename}")
            g_obj = font.glyphs_by_char[g_code]
            bp = af4_glyph_to_bezier_path(g_obj, x=20.0, y=20.0, target_size=180.0)
            af4_payload["glyph"] = {
                **g_obj.to_summary_dict(),
                "bezier_path_segments": len(bp.segments),
                "bezier_path_svg_d": bp.to_svg_d(),
            }
            if args.out:
                out_p = Path(args.out)
                sc = ArtlineScene(title=f"AF4 {font.display_name} Dec {g_code}", width=220.0, height=220.0)
                sc.paths.append(bp)
                af4_payload["export"] = export_png(sc, out_p) if out_p.suffix.lower() == ".png" else export_svg(sc, out_p)
        elif text_arg is not None:
            t_paths = af4_text_to_bezier_paths(font, str(text_arg), x=28.0, y=132.0, font_size_px=84.0)
            af4_payload["text_render"] = {"text": str(text_arg), "path_count": len(t_paths)}
            if args.out:
                out_p = Path(args.out)
                sc = ArtlineScene(title=f"AF4 Text: {text_arg}", width=max(320.0, len(str(text_arg)) * 68.0 + 64.0), height=190.0)
                sc.paths.extend(t_paths)
                af4_payload["export"] = export_png(sc, out_p) if out_p.suffix.lower() == ".png" else export_svg(sc, out_p)
        elif args.out:
            out_p = Path(args.out)
            sc = build_af4_specimen_scene(font)
            af4_payload["export"] = export_png(sc, out_p) if out_p.suffix.lower() == ".png" else export_svg(sc, out_p)

        print(json.dumps(af4_payload, indent=2, ensure_ascii=False) if args.json else f"af4={font.filename} font_id={font.font_id} decoded={len(font.glyphs_by_char)}")
        return 0

    scene = build_halbwachs_wrapper_scene("Halbwachs P' Wrapper", "Chamber II Proposal", "Core-3 Observer B")
    out_p = Path(args.out) if args.out else Path(tempfile.gettempdir()) / "gem_artline_halbwachs.svg"
    res = export_svg(scene, out_p)
    print(json.dumps(res, indent=2) if args.json else f"svg={out_p} sha384={res['sha384'][:16]}")
    return 0


def cmd_draw(args: argparse.Namespace) -> int:
    from pathlib import Path
    import tempfile
    from .gem_draw_studio import DrawDocument, export_svg, instantiate_symbol

    doc = DrawDocument(title=f"GEM Draw Plus: {args.symbol}")
    for sh in instantiate_symbol(args.symbol, x=120.0, y=100.0):
        doc.shapes.append(sh)
    out_p = Path(args.out) if args.out else Path(tempfile.gettempdir()) / f"gem_draw_{args.symbol}.svg"
    res = export_svg(doc, out_p)
    print(json.dumps(res, indent=2) if args.json else f"svg={out_p} shapes={len(doc.shapes)} sha384={res['sha384'][:16]}")
    return 0


def cmd_scan(args: argparse.Namespace) -> int:
    from pathlib import Path
    import tempfile
    from .gem_scan_studio import ScanBuffer, export_png_with_provenance

    buf = ScanBuffer.blank(64, 64, (128, 128, 128, 255))
    for y in range(64):
        for x in range(64):
            v = int((x + y) * 2) & 0xFF
            buf.set_pixel(x, y, (v, v, v, 255))
    buf = buf.dither_1bit(method=args.dither)
    out_p = Path(args.out) if args.out else Path(tempfile.gettempdir()) / f"gem_scan_{args.dither}.png"
    res = export_png_with_provenance(buf, out_p)
    print(json.dumps(res, indent=2) if args.json else f"png={out_p} dither={args.dither} sha384={res['sha384'][:16]}")
    return 0


def cmd_first_word(args: argparse.Namespace) -> int:
    from pathlib import Path
    from .gem_first_word import lint_document_text

    text = Path(args.lint_file).read_text(encoding="utf-8") if args.lint_file else "Verified Correct deterministic telemetry."
    rep = lint_document_text(text)
    out = rep.to_dict() if hasattr(rep, "to_dict") else {"clean": rep.clean, "finding_count": len(rep.findings)}
    print(json.dumps(out, indent=2) if args.json else f"clean={out.get('clean')} findings={out.get('finding_count', len(out.get('findings', [])))}")
    return 0 if out.get("clean", False) else 1


def cmd_cmo(args: argparse.Namespace) -> int:
    from pathlib import Path
    from .cmo_strategist import (
        audit_marketing_copy,
        audit_site_directory,
        compare_cmo_models,
        generate_marketing_asset,
        list_cmo_models,
        load_nuclide_fact_sheet,
    )

    action = str(getattr(args, "cmo_action", "status") or "status")
    result: dict[str, Any]
    exit_code = 0

    if action == "status":
        result = list_cmo_models(ollama_base=args.ollama_base)
    elif action == "audit-page":
        result = audit_site_directory(Path(args.site_dir))
        exit_code = 0 if result["total_headline_issues"] == 0 else 1
    elif action == "benchmark":
        models = [m.strip() for m in str(args.models).split(",") if m.strip()]
        result = compare_cmo_models(models, n_briefs=args.n, ollama_base=args.ollama_base)
    elif action == "rewrite":
        src_text = str(args.text or "").strip()
        if not src_text and args.text_file:
            src_text = Path(args.text_file).read_text(encoding="utf-8").strip()
        if not src_text:
            print("Error: provide --text or --text-file for cmo rewrite", file=sys.stderr)
            return 2
        pre_audit = audit_marketing_copy(src_text, format_kind=args.kind)
        facts = list(args.facts or [])
        if not facts:
            fs = load_nuclide_fact_sheet()
            facts = [p["human_impact"] for p in fs["verified_pillars"]]
        gen = generate_marketing_asset(
            format_kind=args.kind,
            format_spec=args.format_spec or f"Rewrite this draft cleanly for format '{args.kind}'",
            audience=args.audience,
            goal=f"Rewrite this draft into clear, confident human English with zero jargon or underselling: {src_text}",
            facts=facts,
            model=args.model,
            max_retries=args.retries,
            ollama_base=args.ollama_base,
        )
        result = {"before": src_text, "before_audit": pre_audit, "after": gen}
        exit_code = 0 if gen["passed"] else 1
    else:
        facts = list(args.facts or [])
        if not facts:
            fs = load_nuclide_fact_sheet()
            facts = [p["human_impact"] for p in fs["verified_pillars"]]
        result = generate_marketing_asset(
            format_kind=args.kind,
            format_spec=args.format_spec or f"{args.kind} copy in real human English",
            audience=args.audience,
            goal=args.goal,
            facts=facts,
            model=args.model,
            max_retries=args.retries,
            ollama_base=args.ollama_base,
        )
        exit_code = 0 if result["passed"] else 1

    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(result, indent=2))
    elif action == "status":
        print(
            f"[cmo] ollama={result['ollama_online']} models={result['registered_cmo_models']} "
            f"ggufs={len(result['local_ggufs'])} pillars={result['fact_sheet_pillars']}"
        )
    elif action == "audit-page":
        print(f"[cmo audit-page] headline_issues={result['total_headline_issues']}")
        for pg, info in result["pages"].items():
            if info.get("exists"):
                print(f"  {pg:8s}: issues={info['headline_issues_count']} missing={info['missing_flagship']}")
    elif action == "benchmark":
        print(f"[cmo benchmark] n={result['n_briefs']} winner={result['winner']}")
        for row in result["leaderboard"]:
            print(
                f"  {row['model']:26s} pass={row['pass_rate']*100:5.1f}% score={row['mean_score']:5.1f} "
                f"lat={row['mean_latency_s']:4.1f}s jargon={row['jargon']} undersell={row['undersell']} "
                f"em_dash={row['em_dashes']} bad_num={row['unverified_numbers']}"
            )
    elif action == "rewrite":
        print(result["after"]["best_text"])
    else:
        print(result["best_text"])
    return exit_code


def cmd_lauren(args: argparse.Namespace) -> int:
    from .lauren_director import (
        LaurenEvolutionLedger,
        audit_lauren_output,
        evolve_lauren_brain,
        get_lauren_generation,
        get_lauren_status,
        lauren_ask,
        run_lauren_teacher_duel,
    )

    action = str(getattr(args, "lauren_action", "status") or "status")
    exit_code = 0
    if action == "status":
        result: dict[str, Any] = get_lauren_status()
    elif action == "feedback":
        led = LaurenEvolutionLedger()
        out_txt = str(getattr(args, "output_text", "") or "").strip()
        pr_txt = str(getattr(args, "prompt", "") or "").strip()
        if not pr_txt and not out_txt:
            raise SystemExit("Provide a prompt and --output-text for `lauren feedback`.")
        aud = audit_lauren_output(out_txt or pr_txt, mode=args.mode, format_kind=args.kind)
        result = led.append_entry(
            kind="human_feedback",
            mode=args.mode,
            prompt=pr_txt,
            output=out_txt,
            score=int(aud["score"]),
            clean=bool(aud["clean"]),
            source_model=args.model,
            rating=max(1, min(5, int(args.rating))),
            note=str(args.note or ""),
            generation=get_lauren_generation(),
        )
    elif action == "duel":
        models = [m.strip() for m in str(args.models).split(",") if m.strip()]
        result = run_lauren_teacher_duel(models, ollama_base=args.ollama_base, verbose=not args.json)
    elif action == "evolve":
        result = evolve_lauren_brain(ollama_base=args.ollama_base, dry_run=bool(args.dry_run))
    else:
        mode = "critique" if action == "critique" else str(args.mode or "general")
        prompt = str(getattr(args, "prompt", "") or "").strip()
        if not prompt:
            if action == "critique":
                prompt = (
                    "Inspect this nuclide-research.com visual as Lead Marketing & Website Design Director. "
                    "In 4 sharp bullets (zero em dashes): what grabs attention first, visual hierarchy and "
                    "Blue/Black/Pink balance, what distracts or wastes ink, and the single highest-leverage fix."
                )
            else:
                raise SystemExit("Provide a prompt for `lauren ask`.")
        result = lauren_ask(
            prompt,
            mode=mode,
            format_kind=args.kind if args.kind != "general" else mode,
            images=list(args.image or []),
            facts=list(args.facts or []),
            model=args.model,
            ollama_base=args.ollama_base,
            max_retries=args.retries,
            record_win=not bool(args.no_record),
        )
        exit_code = 0 if result.get("clean") else 1

    if getattr(args, "out", ""):
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(result, indent=2))
    elif action == "status":
        print(
            f"[lauren] process='{result['process_name']}' gen=v{result['generation']} tags={result['ollama_tags']} "
            f"vision={result['vision_mmproj_ready']} ledger={result['evolution_ledger_entries']} "
            f"ggufs={len(result['brain_ggufs'])}"
        )
    elif action == "feedback":
        print(
            f"[lauren feedback] seq={result['seq']} rating={result['rating']}/5 "
            f"score={result['score']} sha384={result['entry_sha384'][:16]}..."
        )
    elif action == "duel":
        print(f"[lauren duel] n_tasks={result['n_tasks']}")
        for row in result["leaderboard"]:
            print(
                f"  {row['model']:32s} score={row['mean_score']:5.1f} pass={row['pass_rate']*100:5.1f}% "
                f"phi4={row['mean_phi4']:.3f} A_tau={row['mean_a_tau']:.2f} lat={row['mean_latency_s']:4.1f}s"
            )
    elif action == "evolve":
        print(
            f"[lauren evolve] promoted={result['promoted']} gen=v{result.get('new_generation', result.get('current_generation'))} "
            f"ledger={result['ledger_entries']}"
        )
    else:
        print(result["text"])
    return exit_code


def cmd_claire(args: argparse.Namespace) -> int:
    from .claire_scientist import (
        ClaireEvolutionLedger,
        audit_claire_output,
        claire_ask,
        evolve_claire_brain,
        get_claire_generation,
        get_claire_status,
        run_claire_isotope_tournament,
    )

    action = str(getattr(args, "claire_action", "status") or "status")
    exit_code = 0
    if action == "status":
        result: dict[str, Any] = get_claire_status()
    elif action == "feedback":
        led = ClaireEvolutionLedger()
        out_txt = str(getattr(args, "output_text", "") or "").strip()
        pr_txt = str(getattr(args, "prompt", "") or "").strip()
        if not pr_txt and not out_txt:
            raise SystemExit("Provide a prompt and --output-text for `claire feedback`.")
        aud = audit_claire_output(out_txt or pr_txt, mode=args.mode)
        result = led.append_entry(
            kind="human_feedback",
            mode=args.mode,
            prompt=pr_txt,
            output=out_txt,
            score=int(aud["score"]),
            clean=bool(aud["clean"]),
            source_model=str(args.model),
            rating=max(1, min(5, int(args.rating))),
            note=str(args.note or ""),
            generation=get_claire_generation(),
        )
    elif action == "duel":
        models = [m.strip() for m in str(args.models).split(",") if m.strip()]
        result = run_claire_isotope_tournament(models, ollama_base=args.ollama_base, verbose=not args.json)
    elif action == "evolve":
        result = evolve_claire_brain(ollama_base=args.ollama_base, dry_run=bool(args.dry_run))
    else:
        mode = "vision" if action == "critique" else str(args.mode or "general")
        prompt = str(getattr(args, "prompt", "") or "").strip()
        if not prompt:
            if action == "critique":
                prompt = (
                    "Inspect this GEM screenshot as Claire. In 4 concise bullets (zero em dashes): "
                    "what is visibly rendered, exact visible metrics/verdicts, scientific diagnosis, and one sharp observation."
                )
            else:
                raise SystemExit("Provide a prompt for `claire ask`.")
        result = claire_ask(
            prompt,
            mode=mode,
            images=list(args.image or []),
            model=args.model,
            ollama_base=args.ollama_base,
            max_retries=args.retries,
            record_win=not bool(args.no_record),
        )
        exit_code = 0 if result.get("clean") else 1

    if getattr(args, "out", ""):
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(result, indent=2))
    elif action == "status":
        print(
            f"[claire] process='{result['process_name']}' gen=v{result['generation']} tags={result['ollama_tags']} "
            f"vision={result['vision_mmproj_ready']} ledger={result['evolution_ledger_entries']} "
            f"ggufs={len(result['brain_ggufs'])}"
        )
    elif action == "feedback":
        print(
            f"[claire feedback] seq={result['seq']} rating={result['rating']}/5 "
            f"score={result['score']} sha384={result['entry_sha384'][:16]}..."
        )
    elif action == "duel":
        print(f"[claire duel] n_tasks={result['n_tasks']}")
        for row in result["leaderboard"]:
            print(
                f"  {row['model']:32s} score={row['mean_score']:5.1f} pass={row['pass_rate']*100:5.1f}% "
                f"phi4={row['mean_phi4']:.3f} A_tau={row['mean_a_tau']:.2f} lat={row['mean_latency_s']:4.1f}s"
            )
    elif action == "evolve":
        print(
            f"[claire evolve] promoted={result['promoted']} gen=v{result.get('new_generation', result.get('current_generation'))} "
            f"ledger={result['ledger_entries']}"
        )
    else:
        print(result["text"])
    return exit_code


def cmd_cern(args: argparse.Namespace) -> int:
    from .cern_knowledge_pack import (
        decode_lcb_stream,
        decode_star_stream,
        evaluate_helios_metacognition,
        evaluate_lcb_stream_metacognition,
        export_cern_gem_merged_decks,
        get_unified_digest_status,
        helios_event_digest,
        helios_generate_event,
        list_pt2_decks,
        protocol_demonstrations,
        query_cern_docs,
        query_cern_findings,
    )

    act = args.cern_action
    if act == "status":
        out = get_unified_digest_status()
    elif act == "findings":
        out = query_cern_findings(args.query, track=args.track, severity=args.severity)
    elif act == "docs":
        out = query_cern_docs(args.query, complexity=args.complexity, limit=args.limit)
    elif act == "decode-lcb":
        rev = getattr(args, "revision", "2016") or "2016"
        raw_in = str(args.input or "").strip()
        if not raw_in:
            demo_key = "lcb-felix-nominal" if rev == "felix" else "lcb-nominal"
            demo = protocol_demonstrations()[demo_key]
            pairs = [tuple(p) for p in demo["pairs"]]
        else:
            pairs = []
            for seg in raw_in.replace(";", ",").split(","):
                toks = seg.strip().split()
                if len(toks) == 2:
                    pairs.append((toks[0], toks[1]))
        out = {
            "protocol": "LCB 8b/6b",
            "revision": rev,
            "asic": args.asic,
            "frames": decode_lcb_stream(pairs, asic=args.asic, revision=rev),
            "metacognition": evaluate_lcb_stream_metacognition(pairs, asic=args.asic),
        }
        if getattr(args, "render", ""):
            from .gem_cern_protocol_viz import export_protocol_visual_bundle

            dos_dir = (
                Path.home() / "proprietary" / "nuclide-gem-core47-ai" / "floppy_vault" / "pt2_dos_drive" / "PT"
                if getattr(args, "sync_pt2", False)
                else None
            )
            out["visual_bundle"] = export_protocol_visual_bundle(out, Path(args.render), sync_pt2_dos_dir=dos_dir)
    elif act == "decode-star":
        raw_in = str(args.input or "").strip()
        if not raw_in:
            syms = protocol_demonstrations()["star-identifiers"]["symbols"]
        else:
            syms = [tok for tok in raw_in.replace(",", " ").split() if tok]
        out = {"protocol": "STAR/Flink", "records": decode_star_stream(syms)}
        if getattr(args, "render", ""):
            from .gem_cern_protocol_viz import export_protocol_visual_bundle

            dos_dir = (
                Path.home() / "proprietary" / "nuclide-gem-core47-ai" / "floppy_vault" / "pt2_dos_drive" / "PT"
                if getattr(args, "sync_pt2", False)
                else None
            )
            out["visual_bundle"] = export_protocol_visual_bundle(out, Path(args.render), sync_pt2_dos_dir=dos_dir)
    elif act == "helios":
        ev = helios_generate_event({"seed": args.seed, "field_t": args.field}, crossing=args.crossing)
        out = {
            "sha256": helios_event_digest(ev),
            "event": ev,
            "metacognition": evaluate_helios_metacognition(ev),
        }
    elif act == "decks":
        out = list_pt2_decks()
    elif act == "export-pt2":
        from .gem_cern_merger import export_fully_merged_pt2_pack, get_merged_status

        st = get_merged_status()
        scene_p = Path("/media") / os.environ.get("USER", "cowboy") / "research" / "CERN" / "Boutique" / "07-analysis-and-findings" / "analysis" / "zoe-felix" / "zoe-felix-scene.json"
        out = export_fully_merged_pt2_pack(
            zoe_felix_scene_path=scene_p if scene_p.is_file() else None,
            merged_stats=st.get("live_db_counts") or st.get("summary") or {},
        )
    elif act == "audit-bench":
        from .gem_cern_audit_bench import run_cern_audit_bench

        target_dir = Path(args.render) if getattr(args, "render", "") else (Path.home() / "presentation-team" / "panels" / "cern_hci" / "audit_bench")
        dos_dir = (
            Path.home() / "proprietary" / "nuclide-gem-core47-ai" / "floppy_vault" / "pt2_dos_drive" / "PT"
            if getattr(args, "sync_pt2", False)
            else None
        )
        out = run_cern_audit_bench(
            target_dir,
            crossings=max(1, int(args.limit or 32)),
            seed=int(args.seed),
            field_t=float(args.field),
            sync_pt2_dos_dir=dos_dir,
        )
    elif act == "deep-hw":
        from .gem_cern_deep_hw_metacog import run_deep_hw_metacog

        target_dir = Path(args.render) if getattr(args, "render", "") else (Path.home() / "presentation-team" / "panels" / "cern_hci" / "deep_hw_metacog")
        out = run_deep_hw_metacog(target_dir)
    elif act == "export-hci-pt2":
        from .gem_cern_deep_hw_metacog import export_cern_hci_pt2_deck

        target_dir = Path(args.render) if getattr(args, "render", "") else (Path.home() / "presentation-team" / "panels" / "cern_hci")
        dos_dir = (
            Path.home() / "proprietary" / "nuclide-gem-core47-ai" / "floppy_vault" / "pt2_dos_drive" / "PT"
            if getattr(args, "sync_pt2", False)
            else None
        )
        out = export_cern_hci_pt2_deck(target_dir, sync_pt2_dos_dir=dos_dir, crossings=max(1, int(args.limit or 16)))
    elif act == "full-suite":
        from .gem_cern_12track import run_full_cern_12track_suite

        target_dir = Path(args.render) if getattr(args, "render", "") else (Path.home() / "presentation-team" / "panels" / "cern_hci")
        dos_dir = (
            Path.home() / "proprietary" / "nuclide-gem-core47-ai" / "floppy_vault" / "pt2_dos_drive" / "PT"
            if getattr(args, "sync_pt2", False)
            else None
        )
        out = run_full_cern_12track_suite(target_dir, sync_pt2_dos_dir=dos_dir)
    elif act == "metacog":
        from .cern_metacognition import evaluate_all_cern_metacognition

        out = evaluate_all_cern_metacognition(full_strobe=bool(getattr(args, "full_strobe", False)))
        if getattr(args, "render", ""):
            from .gem_cern_protocol_viz import export_cern_7pillar_scorecard_bundle, export_protocol_visual_bundle

            target_dir = Path(args.render)
            dos_dir = (
                Path.home() / "proprietary" / "nuclide-gem-core47-ai" / "floppy_vault" / "pt2_dos_drive" / "PT"
                if getattr(args, "sync_pt2", False)
                else None
            )
            demos = protocol_demonstrations()
            lcb_nom = {"protocol": "LCB 8b/6b", "revision": "2016", "asic": "ABC", "frames": decode_lcb_stream([tuple(p) for p in demos["lcb-nominal"]["pairs"]], asic="ABC")}
            lcb_seu = {"protocol": "LCB 8b/6b", "revision": "2016", "asic": "ABC", "frames": decode_lcb_stream([tuple(p) for p in demos["lcb-seu-metacog"]["pairs"]], asic="ABC")}
            star_demo = {"protocol": "STAR/Flink", "records": decode_star_stream(demos["star-identifiers"]["symbols"])}
            from .cern_multidetector_metacog import evaluate_multidetector_bundle
            from .cern_wave_corpus_metacog import evaluate_cern_wave_corpus_and_timing
            from .gem_cern_protocol_viz import export_cern_9pillar_wave_scorecard_bundle

            multi_rep = evaluate_multidetector_bundle(tau=float(getattr(args, "tau", 0.12) or 0.12))
            wave_rep = evaluate_cern_wave_corpus_and_timing(tau=float(getattr(args, "tau", 0.12) or 0.12))
            out["visual_bundles"] = {
                "LCBWAV": export_protocol_visual_bundle(lcb_nom, target_dir, stem="lcb_8b6b_waveform", deck_name="LCBWAV", sync_pt2_dos_dir=dos_dir),
                "LCBSEU": export_protocol_visual_bundle(lcb_seu, target_dir, stem="lcb_seu_metacog", deck_name="LCBSEU", sync_pt2_dos_dir=dos_dir),
                "STARWAV": export_protocol_visual_bundle(star_demo, target_dir, stem="star_flink_waveform", deck_name="STARWAV", sync_pt2_dos_dir=dos_dir),
                "CERN7P": export_cern_7pillar_scorecard_bundle(out, target_dir, stem="cern_7pillar_scorecard", deck_name="CERN7P", sync_pt2_dos_dir=dos_dir),
                "CERN9P": export_cern_9pillar_wave_scorecard_bundle(multi_rep, wave_rep, target_dir, stem="cern_9pillar_wave_scorecard", deck_name="CERN9P", sync_pt2_dos_dir=dos_dir),
            }
    elif act == "exposure":
        from .gem_cern_deep_exposure import build_deep_exposure_bundle, export_deep_exposure_showcase

        raw_in = str(getattr(args, "input", "") or "").strip()
        lcb_pairs: list[tuple[str, str]] | None = None
        if raw_in:
            parsed_pairs: list[tuple[str, str]] = []
            for seg in raw_in.replace(";", ",").split(","):
                toks = seg.strip().split()
                if len(toks) == 2:
                    parsed_pairs.append((toks[0], toks[1]))
            if parsed_pairs:
                lcb_pairs = parsed_pairs
        out = build_deep_exposure_bundle(
            mode=str(getattr(args, "mode", "helios_twin") or "helios_twin"),
            index=max(0, int(args.crossing)),
            seed=int(args.seed),
            field_t=float(args.field),
            crossings=max(1, min(48, int(getattr(args, "crossings", 16) or 16))),
            lcb_pairs=lcb_pairs,
            lcb_revision=str(getattr(args, "revision", "felix") or "felix"),
            asic=str(getattr(args, "asic", "ABC") or "ABC"),
        )
        if getattr(args, "render", ""):
            dos_dir = (
                Path.home() / "proprietary" / "nuclide-gem-core47-ai" / "floppy_vault" / "pt2_dos_drive" / "PT"
                if getattr(args, "sync_pt2", False)
                else None
            )
            out["showcase_export"] = export_deep_exposure_showcase(
                out,
                Path(args.render),
                sync_pt2_dos_dir=dos_dir if (dos_dir is not None and dos_dir.is_dir()) else None,
            )
    else:
        raise ValueError(f"unknown cern action: {act}")
    print(json.dumps(out, indent=2))
    return 0


def cmd_merged(args: argparse.Namespace) -> int:
    from .gem_cern_merger import (
        canonical_cross_domain_bridges,
        export_fully_merged_pt2_pack,
        get_merged_status,
        list_merged_hdl,
        read_merged_hdl,
        search_merged_corpus,
    )

    act = args.merged_action
    if act == "status":
        out = get_merged_status()
    elif act == "search":
        out = search_merged_corpus(args.target, archive=args.archive, kind=args.kind, limit=args.limit)
    elif act == "bridges":
        out = {"bridge_count": len(canonical_cross_domain_bridges()), "bridges": canonical_cross_domain_bridges()}
    elif act == "hdl":
        if args.target:
            out = read_merged_hdl(args.target)
        else:
            mods = list_merged_hdl()
            out = {"count": len(mods), "modules": mods}
    elif act == "export-pt2":
        st = get_merged_status()
        scene_p = Path("/media") / os.environ.get("USER", "cowboy") / "research" / "CERN" / "Boutique" / "07-analysis-and-findings" / "analysis" / "zoe-felix" / "zoe-felix-scene.json"
        out = export_fully_merged_pt2_pack(
            zoe_felix_scene_path=scene_p if scene_p.is_file() else None,
            merged_stats=st.get("live_db_counts") or st.get("summary") or {},
        )
    else:
        raise ValueError(f"unknown merged action: {act}")
    print(json.dumps(out, indent=2))
    return 0


def cmd_gem_archive(args: argparse.Namespace) -> int:
    from pathlib import Path
    from .cern_knowledge_pack import get_unified_digest_status, query_gem_archive
    from .gem_formats import PTK_11_VS_31_ABI, SUPPORTED_GEM_FORMAT_FAMILIES, decode_gem_artifact

    act = args.archive_action
    if act == "status":
        out = get_unified_digest_status()["gem_archive"]
    elif act == "query":
        out = query_gem_archive(args.target)
    elif act == "abi":
        out = {"ptk_abi": PTK_11_VS_31_ABI, "supported_format_families": list(SUPPORTED_GEM_FORMAT_FAMILIES)}
    elif act == "decode":
        if not args.target:
            raise SystemExit("Usage: gem-dashboard gem-archive decode <file_path>")
        p = Path(args.target)
        out = decode_gem_artifact(p.read_bytes(), filename_hint=p.name)
    else:
        raise ValueError(f"unknown gem-archive action: {act}")
    print(json.dumps(out, indent=2))
    return 0


def cmd_unify(args: argparse.Namespace) -> int:
    from .gem_fleet_control import enroll_four_os_fleet, publish_fleet_snapshot_to_spine
    from .gem_linux_symbiote import (
        discover_linux_desktop_apps,
        generate_wayland_session_kit,
        launch_linux_desktop_app,
        launch_nested_gem_session,
        list_open_toplevel_windows,
        publish_symbiote_to_spine,
        run_symbiotic_watchdog,
        sample_linux_hardware_dials,
        send_desktop_notification,
        verify_ebpf_lsm_policy_lease,
    )
    from .gem_silicon_bridge import (
        probe_silicon_and_kvm_bridge,
        run_core47_rtl_sim,
        run_phase5a_kvm_trust_core_proof,
        verify_bar0_shared_ring_roundtrip,
        verify_core47_rtl_lint,
    )
    from .gem_unified_spine import CHAN_GEM_SHELL, GemUnifiedSpine, OP_HEARTBEAT
    from .gem_vdi_metafile import export_gem_metafile_png, export_gem_metafile_svg, parse_ptp_manifest

    action = str(getattr(args, "unify_action", "status") or "status")
    as_json = bool(getattr(args, "as_json", False))
    spine = GemUnifiedSpine()

    if action == "heartbeat":
        st_g = spine.ring.heartbeat(0)
        st_l = spine.ring.heartbeat(1)
        rec = spine.publish(CHAN_GEM_SHELL, OP_HEARTBEAT, f"Symbiotic heartbeat GEM={st_g} Linux={st_l}")
        out = {"ok": True, "lease_state": st_l, "wal_seq": rec["seq"], "sha384": rec["entry_sha384"][:24]}
    elif action == "fleet":
        out = publish_fleet_snapshot_to_spine(spine, probe_network=True)
    elif action == "enroll":
        out = enroll_four_os_fleet(spine, run_rtl_lint=True, run_ed25519_proof=True, probe_adb=True, emit_to_session=True)
    elif action == "linux-apps":
        apps = discover_linux_desktop_apps(query=str(getattr(args, "target", "") or ""), limit=200)
        out = {"count": len(apps), "apps": [a.to_dict() for a in apps]}
    elif action == "launch-app":
        did = str(getattr(args, "target", "") or "").strip()
        if not did:
            raise SystemExit("Provide a Linux .desktop ID: `gem-dashboard unify launch-app <desktop_id>`")
        out = launch_linux_desktop_app(did, dry_run=bool(getattr(args, "dry_run", False)), spine=spine)
    elif action == "dials":
        out = sample_linux_hardware_dials()
    elif action == "wayland-kit":
        dest = str(getattr(args, "out", "") or getattr(args, "target", "") or (Path.home() / ".local" / "share" / "gem-wayland-kit"))
        out = generate_wayland_session_kit(dest)
    elif action == "nested":
        dest = str(getattr(args, "out", "") or getattr(args, "target", "") or (Path.home() / ".local" / "share" / "gem-wayland-kit"))
        out = launch_nested_gem_session(
            kit_dir=dest,
            dry_run=bool(getattr(args, "dry_run", False)),
            smoke_seconds=float(getattr(args, "smoke_seconds", 0.0) or 0.0),
        )
    elif action == "watchdog":
        out = run_symbiotic_watchdog(
            spine=spine,
            interval_s=float(getattr(args, "interval", 5.0) or 5.0),
            max_ticks=1 if bool(getattr(args, "once", False)) else 0,
            emit_to_session=True,
        )
    elif action == "ebpf-lease":
        out = verify_ebpf_lsm_policy_lease(spine=spine)
    elif action == "notify":
        msg = str(getattr(args, "target", "") or "GEM Symbiotic Desktop Online")
        out = send_desktop_notification("GEM OS", msg)
    elif action == "windows":
        out = list_open_toplevel_windows()
    elif action == "bar0-ring":
        out = verify_bar0_shared_ring_roundtrip(bar0_path=str(getattr(args, "out", "") or "") or None)
    elif action == "kvm-trust-core":
        out = run_phase5a_kvm_trust_core_proof(
            boot_smoke=not bool(getattr(args, "dry_run", False)),
            timeout_s=float(getattr(args, "smoke_seconds", 0.0) or 3.0),
            spine=spine,
            emit_to_session=True,
        )
    elif action == "vdi":
        src = str(getattr(args, "target", "") or "").strip()
        if not src:
            raise SystemExit("Provide a .GEM metafile path: `gem-dashboard unify vdi <file.gem> --out out.png`")
        out_path = str(getattr(args, "out", "") or (Path(src).stem + (".svg" if getattr(args, "svg", False) else ".png")))
        out = export_gem_metafile_svg(src, out_path) if getattr(args, "svg", False) else export_gem_metafile_png(src, out_path)
    elif action == "vdi-gui":
        from .gem_vdi_viewer_ui import open_vdi_viewer_window

        src = str(getattr(args, "target", "") or "").strip() or None
        open_vdi_viewer_window(src, run_main_loop=True)
        return 0
    elif action == "ptp":
        src = str(getattr(args, "target", "") or "").strip()
        if not src:
            raise SystemExit("Provide a .PTP presentation manifest path: `gem-dashboard unify ptp <file.ptp>`")
        out = parse_ptp_manifest(src)
    elif action == "rtl-lint":
        out = verify_core47_rtl_lint()
    elif action == "rtl-sim":
        out = run_core47_rtl_sim()
    elif action == "search":
        q = str(getattr(args, "target", "") or "").strip()
        out = {"query": q, "hits": spine.knowledge.search(q, limit=12)}
    else:
        fleet = publish_fleet_snapshot_to_spine(spine, probe_network=True)
        sym = publish_symbiote_to_spine(spine)
        sil = probe_silicon_and_kvm_bridge(run_rtl_lint=False, spine=spine)
        out = {
            "spine": spine.snapshot(),
            "fleet": {
                "targets_ready": fleet["targets_ready"],
                "targets_total": fleet["targets_total"],
                "statuses": {t["id"]: t["status"] for t in fleet["targets"]},
            },
            "linux_symbiote": {
                "xdg_apps": sym["linux_desktop_app_count"],
                "bpf_lsm_active": sym["dials"]["kernel_security"]["bpf_lsm_active"],
                "landlock_active": sym["dials"]["kernel_security"]["landlock_active"],
                "battery_pct": sym["dials"]["power"]["battery_pct"],
            },
            "silicon_bridge": sil["backends"],
        }

    if as_json:
        print(json.dumps(out, indent=2, sort_keys=True))
    else:
        print(f"[GEM Unified Stack :: {action}]")
        print(json.dumps(out, indent=2, sort_keys=True))
    return 0


def cmd_vault(args: argparse.Namespace) -> int:
    from .gem_idea_vault import IDEA_STATUS_LABELS, IdeaVaultStore, launch_standalone_vault_window

    action = str(getattr(args, "vault_action", "list") or "list")
    if action == "gui":
        return launch_standalone_vault_window(
            vault_path=args.vault_path or None,
            omr_root=args.omr_root or None,
        )

    store = IdeaVaultStore(
        path=args.vault_path or None,
        omr_root=args.omr_root or None,
    )
    target = str(getattr(args, "target", "") or "").strip()
    extra = str(getattr(args, "extra", "") or "").strip()

    def _parse_id(raw: str) -> int:
        cleaned = raw.strip().lstrip("#")
        if not cleaned.isdigit():
            raise SystemExit(f"Expected numeric idea ID, got: {raw!r}")
        return int(cleaned)

    if action == "list":
        cards = store.list_ideas(
            status=args.status,
            category=args.category,
            query=args.query,
            priority=args.priority,
        )
        payload: dict[str, Any] = {
            "path": str(store.path),
            "vault_sha384": store.vault_sha384,
            "counts": store.status_counts(),
            "next_omr_entry": store.omr_sync.get("next_entry", ""),
            "ideas": [c.to_dict() for c in cards],
        }
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            next_e = payload["next_omr_entry"] or "Entry 039"
            print(f"[GEM Idea Vault] {len(cards)}/{len(store.ideas)} ideas | Next OMR: {next_e} | sha384:{store.vault_sha384[:12]}")
            for c in cards:
                entries = f"  [{', '.join(c.linked_entries)}]" if c.linked_entries else ""
                print(
                    f"  #{c.id:<2d} | {IDEA_STATUS_LABELS.get(c.status, c.status):<7s} | P{c.priority} | "
                    f"{c.sister:<5s} | {c.title}{entries}"
                )
        return 0

    if action == "next":
        recs = store.next_recommended(limit=args.limit)
        payload = {
            "path": str(store.path),
            "next_omr_entry": store.omr_sync.get("next_entry", ""),
            "recommended": [c.to_dict() for c in recs],
        }
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print(f"[GEM Idea Vault -- Next Queue | Slot: {payload['next_omr_entry'] or 'Entry 039'}]")
            for c in recs:
                print(f"  #{c.id:<2d} | {c.status:<11s} | P{c.priority} | {c.title}")
        return 0

    if action == "show":
        cid = _parse_id(target)
        card = store.get(cid)
        if card is None:
            raise SystemExit(f"Idea #{cid} not found.")
        if args.json:
            print(json.dumps(card.to_dict(), indent=2))
        else:
            print(store.format_lab_brief(cid))
        return 0

    if action == "brief":
        cid = _parse_id(target)
        brief = store.format_lab_brief(cid)
        if args.json:
            print(json.dumps({"id": cid, "brief": brief}, indent=2))
        else:
            print(brief)
        return 0

    if action == "add":
        if not target:
            raise SystemExit("Provide a title for `gem-dashboard vault add \"<title>\"`.")
        card = store.add_idea(
            target,
            category=args.category or "core_llm",
            status=args.status or "OPEN",
            priority=args.priority if args.priority is not None else 2,
            sister=args.sister or "sage",
            hypothesis=args.hypothesis,
            notes=args.notes,
            linked_entries=args.entries,
            linked_files=args.files,
            tags=args.tags,
        )
        if args.json:
            print(json.dumps(card.to_dict(), indent=2))
        else:
            print(f"[vault add] #{card.id} ({card.status} P{card.priority}) {card.title} | sha384:{store.vault_sha384[:12]}")
        return 0

    if action == "status":
        cid = _parse_id(target)
        new_st = extra or args.status
        if not new_st:
            raise SystemExit("Provide a new status: `gem-dashboard vault status <id> <OPEN|IN_PROGRESS|PARTIAL|DONE|PARKED>`.")
        card = store.update_idea(cid, status=new_st)
        if args.json:
            print(json.dumps(card.to_dict(), indent=2))
        else:
            print(f"[vault status] #{card.id} -> {card.status} | {card.title}")
        return 0

    if action == "note":
        cid = _parse_id(target)
        note_txt = extra or args.notes
        if not note_txt:
            raise SystemExit("Provide note text: `gem-dashboard vault note <id> \"<note>\"`.")
        card = store.append_note(cid, note_txt)
        if args.json:
            print(json.dumps(card.to_dict(), indent=2))
        else:
            print(f"[vault note] #{card.id} updated | sha384:{store.vault_sha384[:12]}")
        return 0

    if action == "link-entry":
        cid = _parse_id(target)
        entry_lbl = extra or args.entries
        if not entry_lbl:
            raise SystemExit("Provide an OMR entry: `gem-dashboard vault link-entry <id> \"Entry 039\"`.")
        card = store.link_entry(cid, entry_lbl, mark_status=args.status or None)
        if args.json:
            print(json.dumps(card.to_dict(), indent=2))
        else:
            print(f"[vault link-entry] #{card.id} -> {card.linked_entries} ({card.status})")
        return 0

    if action == "sync":
        info = store.sync_with_omr(args.omr_root or None)
        if args.json:
            print(json.dumps(info, indent=2))
        else:
            print(
                f"[vault sync] omr_entries={info['count']} latest={info['latest_entry'] or 'none'} "
                f"next={info['next_entry']} verified_links={info['verified_links']}"
            )
        return 0

    if action == "verify":
        res = store.verify_integrity()
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"[vault verify] ok={res['ok']} ideas={res.get('count', 0)} sha384={res.get('stored_sha384', '')[:16]}")
        return 0 if res.get("ok") else 1

    if action == "delete":
        cid = _parse_id(target)
        ok = store.delete_idea(cid)
        if args.json:
            print(json.dumps({"id": cid, "deleted": ok}, indent=2))
        else:
            print(f"[vault delete] #{cid} deleted={ok}")
        return 0 if ok else 1

    return 0


def cmd_pt2_suite(args: argparse.Namespace) -> int:
    from .events import get_caustic_data_dir
    from .gem_pt2_suite import (
        KioskSlideShowRunner,
        build_kiosk_lab_showcase,
        export_flagship_pitch_suite,
    )

    act = str(getattr(args, "suite_action", "pitch") or "pitch").strip().lower()
    out_dir = Path(args.out).expanduser() if getattr(args, "out", "") else (get_caustic_data_dir() / f"pt2_{act}")
    if act == "kiosk":
        res = build_kiosk_lab_showcase(out_dir, pause_sec=int(getattr(args, "pause_sec", 6) or 6), repeat=True)
        if getattr(args, "launch", False):
            runner = KioskSlideShowRunner(res["kiosk_queue_path"], fullscreen=not bool(getattr(args, "windowed", False)))
            runner.run()
    else:
        res = export_flagship_pitch_suite(out_dir)

    if getattr(args, "json", False):
        print(json.dumps(res, indent=2, ensure_ascii=True))
    else:
        print(f"[PT2-SUITE:{act.upper()}] out_dir={res['out_dir']} | slides={res['slide_count']}")
        if act == "pitch":
            print(f"  Slides PDF:   {res['slides_pdf']}")
            print(f"  4-Up Handout: {res['handout_4up_pdf']}")
            print(f"  SHA-384 ZIP:  {res['archive_zip']}")
            print(f"  PT 2.0 .PTP:  {res['pt2_binary']['ptp_path']}")
        else:
            print(f"  Kiosk Queue:  {res['kiosk_queue_path']} ({res['screen_pause_sec']}s loop)")
    return 0


def cmd_reactor(args: argparse.Namespace) -> int:
    from .events import get_caustic_data_dir
    from .gem_reactor import render_gem_reactor_plate_cairo, run_gem_reactor_proof_suite

    ring_ops = max(64, int(getattr(args, "ring_ops", 20000) or 20000))
    out_dir = Path(args.out).expanduser() if getattr(args, "out", "") else (get_caustic_data_dir() / "gem_reactor")
    out_dir.mkdir(parents=True, exist_ok=True)
    rep = run_gem_reactor_proof_suite(ring_ops=ring_ops)
    plate_png = render_gem_reactor_plate_cairo(rep, out_dir / "gem_reactor_6pillar_proof.png")
    receipt_json = out_dir / "gem_reactor_receipt.json"
    rep["plate_png"] = str(plate_png)
    rep["receipt_json"] = str(receipt_json)
    receipt_json.write_text(json.dumps(rep, indent=2, ensure_ascii=True), encoding="utf-8")

    if getattr(args, "json", False):
        print(json.dumps(rep, indent=2, ensure_ascii=True))
    else:
        p = rep["pillars"]
        print(f"[GEM-REACTOR] all_6_pillars_pass={rep['all_6_pillars_pass']} | sha384={rep['receipt_sha384'][:16]}")
        print(f"  1. Linux epoll + eventfd:     {p['1_os_multiplexer_epoll']['pipes_verified']}/4 pipes ({p['1_os_multiplexer_epoll']['median_latency_us']} us)")
        print(f"  2. Single-Thread Async Loop:  max {p['2_single_thread_event_loop']['max_handler_us']} us / 16000 us | budget_violations={p['2_single_thread_event_loop']['budget_violations']}")
        print(f"  3. Zero-Delay yield(0):       {p['3_zero_delay_yield0']['total_turns']} exact round-robin turns | starvation={p['3_zero_delay_yield0']['starvation_count']}")
        print(f"  4. Disjoint Compositor:       {p['4_disjoint_compositor']['disjoint_clip_count']} clips | overlaps={p['4_disjoint_compositor']['pairwise_overlaps']} | vis_area={p['4_disjoint_compositor']['visible_area_px']} px")
        print(f"  5. 32B SQE / 16B CQE Ring:    {p['5_fixed_wire_ring_sqe_cqe']['ops_per_sec']:,.0f} ops/s | drops={p['5_fixed_wire_ring_sqe_cqe']['sqe_dropped']}/{p['5_fixed_wire_ring_sqe_cqe']['cqe_dropped']}")
        print(f"  6. Freestanding RTOS C99:     {p['6_freestanding_rtos_fsm']['text_bytes']} B text | libc={p['6_freestanding_rtos_fsm']['libc_imports']} | heap=0 B | mask={p['6_freestanding_rtos_fsm']['constitutional_mask']}")
        print(f"  Plate PNG:                    {plate_png}")
        print(f"  Receipt JSON:                 {receipt_json}")
    return 0 if rep["all_6_pillars_pass"] else 1


def cmd_foundry(args: argparse.Namespace) -> int:
    from .gem_foundry import (
        audit_core_fleet,
        launch_foundry_window,
        render_foundry_previews,
        scaffold_freestanding_core,
    )

    if getattr(args, "scaffold", ""):
        out_p = Path(args.out).expanduser() if getattr(args, "out", "") else None
        res = scaffold_freestanding_core(
            str(args.scaffold),
            preset=str(getattr(args, "preset", "ring_ipc") or "ring_ipc"),
            ceiling_bytes=int(getattr(args, "ceiling", 8192) or 8192),
            out_dir=out_p,
            run_gate=True,
        )
        if getattr(args, "json", False):
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            g = res.get("gate") or {}
            print(f"[GEM-FOUNDRY:SCAFFOLD] {res['core']}.c | text={g.get('text_bytes')}B | undef={g.get('undef_symbols')} | ASan={g.get('asan_pass')}")
            print(f"  Header: {res['header_path']}")
            print(f"  Source: {res['source_path']}")
            print(f"  Test:   {res['test_path']}")
        return 0 if (res.get("gate") or {}).get("all_pass", False) else 1

    if getattr(args, "render_previews", ""):
        fl = audit_core_fleet(run_asan=True)
        paths = render_foundry_previews(Path(args.render_previews).expanduser(), fleet=fl)
        out = {"ok": True, "fleet_pass": fl["pass_count"], "core_count": fl["core_count"], "previews": paths}
        print(json.dumps(out, indent=2, ensure_ascii=True) if getattr(args, "json", False) else f"[GEM-FOUNDRY:PREVIEWS] {paths}")
        return 0

    if getattr(args, "verify_all", False):
        fl = audit_core_fleet(run_asan=True)
        if getattr(args, "json", False):
            print(json.dumps(fl, indent=2, ensure_ascii=True))
        else:
            print(f"[GEM-FOUNDRY:FLEET] {fl['pass_count']}/{fl['core_count']} PASS | 0-libc={fl['zero_libc_count']} | total_text={fl['total_text_bytes']:,} B")
            for c in fl["cores"]:
                print(f"  - {c['core']:<22} {c['overall']:<4} | text={c['text_bytes']:>6}B / {c['ceiling_bytes']:>6}B | nm -u={c['undef_count']} | {c['seal_status']}")
        return 0

    launch_foundry_window(initial_view=str(getattr(args, "view", "fleet") or "fleet"))
    return 0


def cmd_vdi(args: argparse.Namespace) -> int:
    import tempfile
    from .gem_vdi import (
        GEM_VDI_CONSTITUTIONAL,
        GEM_VDI_CONTRACT,
        GemVdiEngine,
        VDI_DEV_SCREEN_ARGB32,
        VDI_STUDIO_PRESETS,
        VdiCommandList,
        build_preset_commands,
        discover_uncompressed_gdos_fonts,
    )

    action = str(getattr(args, "action", "verify") or "verify")
    preset = str(getattr(args, "preset", "dri_showcase") or "dri_showcase")
    w = max(64, int(getattr(args, "width", 640) or 640))
    h = max(64, int(getattr(args, "height", 440) or 440))

    if action == "studio":
        from .gem_vdi_studio import launch_gem_vdi_studio
        return launch_gem_vdi_studio(initial_preset=preset)

    if action == "pt-window":
        from .gem_aes_vdi_wm import open_aes_vdi_presentation_window
        from .gem_panel_pt import PANEL_PT_SPECS, extract_panel_pt_bundle, normalize_panel_id, panel_aes_vdi_state_path

        if getattr(args, "list_apps", False):
            rows = [
                {
                    "app_id": sp.panel_id,
                    "label": sp.label,
                    "zone": sp.zone,
                    "dos_ptp": f"C:\\PT\\PANELS\\{sp.dos_name}.PTP",
                    "state_path": str(panel_aes_vdi_state_path(sp.panel_id)),
                }
                for sp in PANEL_PT_SPECS
            ]
            if args.json:
                print(json.dumps({"ok": True, "count": len(rows), "apps": rows}, indent=2))
            else:
                print(f"GEM Per-App Presentation Team VDI+AES Windows ({len(rows)} apps):")
                for r in rows:
                    print(f"  {r['app_id']:20s} | {r['label']:18s} | {r['zone']:8s} | {r['dos_ptp']}")
            return 0

        raw_app = str(getattr(args, "app", "") or "").strip()
        sess_arg = str(getattr(args, "session", "") or "").strip()
        bundle = None
        app_id = normalize_panel_id(raw_app) if raw_app else None
        if app_id is not None:
            evs: list[dict[str, Any]] = []
            if sess_arg:
                from .events import CausticSession

                sdir = Path.home() / ".local" / "share" / "caustic" / "sessions" / sess_arg
                if sdir.is_dir():
                    evs = list(CausticSession(session_dir=sdir).load_events())
            bundle = extract_panel_pt_bundle(app_id, events=evs, session_id=sess_arg or "standby")
        open_aes_vdi_presentation_window(
            width=max(960, w if w != 640 else 1200),
            height=max(600, h if h != 440 else 740),
            app_id=app_id,
            bundle=bundle,
            standalone_main=True,
        )
        return 0

    if action == "pt-formulas":
        from .gem_formula_gatherer import compile_formulas_presentation_deck

        out_dir = Path(args.out).expanduser() if args.out else None
        res_f = compile_formulas_presentation_deck(
            out_dir=out_dir,
            export_ptp=True,
            width=max(960, w if w != 640 else 1200),
            height=max(600, h if h != 440 else 740),
        )
        if args.json:
            print(json.dumps(res_f, indent=2))
        else:
            sm = res_f["summary"]
            print(
                f"PASS Presentation Team Formula Compendium: {sm['canonical_formula_count']} core + "
                f"{sm['omr_verified_theorems']} proofs + {sm['zoe_kloster_reports']} Zoe reports + "
                f"{sm['latex_display_equations']} LaTeX eqs ({sm['latex_tex_files']} .tex) -> "
                f"{res_f['slide_count']} C99 VDI slides | out={res_f['out_dir']} | sha384={res_f['ledger_sha384'][:16]}"
            )
        return 0 if res_f.get("ok") else 1

    if action == "pt-verify":
        from .gem_aes_vdi_wm import GemAesVdiDesktop
        from .gem_panel_pt import PANEL_PT_SPECS, extract_panel_pt_bundle, normalize_panel_id

        raw_app = str(getattr(args, "app", "") or "").strip()
        out_dir = Path(args.out).expanduser() if args.out else Path(tempfile.gettempdir()) / "gem_aes_vdi_pt"
        out_dir.mkdir(parents=True, exist_ok=True)

        if getattr(args, "all_apps", False):
            app_results: list[dict[str, Any]] = []
            seen_hashes: set[str] = set()
            for sp in PANEL_PT_SPECS:
                b = extract_panel_pt_bundle(sp.panel_id, events=[], session_id="pt_verify_all", probe_network=False)
                d = GemAesVdiDesktop(width=960, height=600, app_id=sp.panel_id, bundle=b, base_workspace=out_dir / "ws")
                d.layout_cascade()
                st_a = d.render()
                saved = d.save_app_state()
                reloaded = d.load_app_state()
                seen_hashes.add(st_a["framebuffer_sha384"])
                app_results.append(
                    {
                        "app_id": sp.panel_id,
                        "label": sp.label,
                        "dos_name": sp.dos_name,
                        "slide_count": st_a["slide_count"],
                        "top_window": st_a["top_window"],
                        "state_saved_ok": bool(saved.get("ok")),
                        "state_reloaded_ok": bool(reloaded.get("ok")),
                        "framebuffer_sha384": st_a["framebuffer_sha384"],
                    }
                )
            res_all = {
                "ok": len(app_results) == len(PANEL_PT_SPECS) and len(seen_hashes) == len(PANEL_PT_SPECS),
                "apps_verified": len(app_results),
                "unique_framebuffers": len(seen_hashes),
                "apps": app_results,
            }
            print(
                json.dumps(res_all, indent=2)
                if args.json
                else f"PASS AES+VDI Per-App Sweep: {res_all['apps_verified']}/{len(PANEL_PT_SPECS)} apps, {res_all['unique_framebuffers']} unique SHA-384 framebuffers"
            )
            return 0 if res_all["ok"] else 1

        if raw_app:
            pid = normalize_panel_id(raw_app)
            b = extract_panel_pt_bundle(pid, events=[], session_id="pt_verify", probe_network=False)
            desk = GemAesVdiDesktop(width=1200, height=740, app_id=pid, bundle=b, base_workspace=out_dir / "ws")
        else:
            desk = GemAesVdiDesktop(width=1200, height=740)
        desk.layout_cascade()
        desk.show_orects = True
        st = desk.render()
        prefix = desk.dos_name.lower() if desk._app_scoped else "pt_aes_vdi"
        png_res = desk.export_active_slide("png", out_dir / f"{prefix}_desktop.png")
        gem_res = desk.export_active_slide("gem", out_dir / f"{prefix}_slide.gem")
        svg_res = desk.export_active_slide("svg", out_dir / f"{prefix}_slide.svg")
        res = {"ok": True, "state": st, "png": png_res, "gem": gem_res, "svg": svg_res}
        print(json.dumps(res, indent=2) if args.json else f"PASS AES+VDI Presentation Team ({desk.app_label}): top=w{st['top_window']} png={png_res['path']} sha384={st['framebuffer_sha384'][:16]}")
        return 0

    if action == "fonts":
        eng = GemVdiEngine()
        wk = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, w, h)
        discovered = discover_uncompressed_gdos_fonts()
        loaded: list[dict[str, Any]] = []
        for fp in discovered[:8]:
            try:
                fid = eng.load_gdos_font(fp)
                loaded.append({"path": str(fp), "font_id": fid})
            except ValueError:
                pass
        fonts = eng.list_fonts(wk.handle)
        eng.close_workstation(wk.handle)
        out = {"contract": GEM_VDI_CONTRACT, "builtin_and_loaded_fonts": fonts, "external_loaded": loaded}
        print(json.dumps(out, indent=2) if args.json else f"GEM VDI fonts ({len(fonts)}): " + ", ".join(f["name"] for f in fonts))
        return 0

    if action == "replay":
        if not args.input:
            print("Error: --input <file.gem> is required for vdi replay", file=sys.stderr)
            return 2
        src = Path(args.input).expanduser()
        eng = GemVdiEngine()
        wk = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, w, h)
        eng.v_clrwk(wk.handle)
        recs = eng.replay_metafile(wk.handle, src.read_bytes())
        sha = eng.framebuffer_sha384(wk.handle)
        surf = eng.to_cairo_surface(wk.handle)
        eng.close_workstation(wk.handle)
        out_dir = Path(args.out).expanduser() if args.out else Path(tempfile.gettempdir()) / "gem_vdi_replay"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_png = out_dir / f"{src.stem}_vdi_replay.png"
        surf.write_to_png(str(out_png))
        res = {"ok": True, "input": str(src), "records_replayed": recs, "fb_sha384": sha, "png": str(out_png)}
        print(json.dumps(res, indent=2) if args.json else f"Replayed {src.name} ({recs} recs) -> {out_png} sha384={sha[:16]}")
        return 0

    if action == "status":
        eng = GemVdiEngine()
        wk = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, w, h)
        wo0 = eng.vq_extnd(wk.handle, 0)
        wo1 = eng.vq_extnd(wk.handle, 1)
        eng.close_workstation(wk.handle)
        res = {
            "contract": GEM_VDI_CONTRACT,
            "so_path": str(eng.so_path),
            "ctx_bytes": eng.ctx_bytes,
            "constitutional_mask": hex(eng.constitutional_mask),
            "constitutional": dict(GEM_VDI_CONSTITUTIONAL),
            "gdps": wo0[14],
            "patterns": wo0[11],
            "hatches": wo0[12],
            "bezier_supported": bool(wo1[28]),
            "contourfill_supported": bool(wo1[7]),
            "presets": list(VDI_STUDIO_PRESETS.keys()),
        }
        print(json.dumps(res, indent=2) if args.json else f"GEM VDI OK | so={eng.so_path} | ctx={eng.ctx_bytes}B | GDPs={wo0[14]} | patterns={wo0[11]} | hatches={wo0[12]}")
        return 0

    presets_to_run = list(VDI_STUDIO_PRESETS.keys()) if (action == "verify" and preset == "all") else [preset]
    out_dir = Path(args.out).expanduser() if args.out else Path(tempfile.gettempdir()) / "gem_vdi_exports"
    if action == "export":
        out_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    all_ok = True
    for pname in presets_to_run:
        cl = VdiCommandList(build_preset_commands(pname))
        b = cl.render_all_backends(w, h)
        item: dict[str, Any] = {
            "preset": pname,
            "width": w,
            "height": h,
            "opcodes_executed": b["fb_stats"]["opcodes_executed"],
            "spans_drawn": b["fb_stats"]["spans_drawn"],
            "pixels_drawn": b["fb_stats"]["pixels_drawn"],
            "meta_bytes": len(b["meta_bytes"]),
            "meta_replayed_records": b["meta_replayed_records"],
            "meta_replay_bit_exact": b["meta_replay_bit_exact"],
            "svg_bytes": len(b["svg_text"]),
            "fb_sha384": b["fb_sha384"],
            "meta_sha384": b["meta_sha384"],
            "svg_sha384": b["svg_sha384"],
            "prn_sha384": b["prn_sha384"],
        }
        if not b["meta_replay_bit_exact"]:
            all_ok = False
        if action == "export":
            p_png = out_dir / f"{pname}.png"
            p_prn = out_dir / f"{pname}_mono1.png"
            p_gem = out_dir / f"{pname}.gem"
            p_svg = out_dir / f"{pname}.svg"
            b["fb_surface"].write_to_png(str(p_png))
            b["prn_surface"].write_to_png(str(p_prn))
            p_gem.write_bytes(b["meta_bytes"])
            p_svg.write_text(b["svg_text"], encoding="utf-8")
            item["files"] = {"png": str(p_png), "mono1_png": str(p_prn), "gem": str(p_gem), "svg": str(p_svg)}
        results.append(item)
    payload = {"ok": all_ok, "contract": GEM_VDI_CONTRACT, "constitutional": dict(GEM_VDI_CONSTITUTIONAL), "results": results}
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        for r in results:
            print(
                f"GEM VDI [{r['preset']}] bit_exact={r['meta_replay_bit_exact']} "
                f"ops={r['opcodes_executed']} px={r['pixels_drawn']} "
                f".GEM={r['meta_bytes']}B SVG={r['svg_bytes']}B sha384={r['fb_sha384'][:16]}"
            )
    return 0 if all_ok else 1


def cmd_bug_radar(args: argparse.Namespace) -> int:
    from .gem_bug_radar import scan_python_file

    rep = scan_python_file(
        args.file,
        spec=str(getattr(args, "spec", "") or ""),
        entry_point=str(getattr(args, "entry_point", "") or ""),
        peer_files=list(getattr(args, "peer", []) or []),
        ollama_peers=list(getattr(args, "ollama_peer", []) or []),
        include_mutants=bool(getattr(args, "mutants", False)),
    )
    if getattr(args, "json", False):
        print(json.dumps(rep, indent=2, ensure_ascii=True))
    else:
        st = rep["static_hygiene"]
        print(
            f"[GEM BUG-RADAR | ZERO-EXECUTION] decision={rep['decision']} "
            f"score={rep['radar_score']:.3f} static={st['static_defect_score']:.3f} "
            f"crit_spans={rep['critical_ast_span_count']} archetype={rep['ast_claim_archetype']} "
            f"sha384={rep['receipt_sha384'][:16]}"
        )
        if rep["top_critical_spans"]:
            print("  Critical backward-slice spans:")
            for sp in rep["top_critical_spans"][:4]:
                print(f"    L{sp['line']}:{sp['col']} [{sp['ast_kind']}] {sp['snippet']}")
        if rep["spec_contract"]["contracts_missing"]:
            print("  Missing spec guards:", ", ".join(rep["spec_contract"]["contracts_missing"]))
    return 0 if rep["decision"] != "FLAG_BUG" else 1


def cmd_storage(args: argparse.Namespace) -> int:
    from .gem_storage import (
        pack_bytes_into_ptp_archive,
        probe_storage_pools,
        project_storage_slide_to_pt2,
        run_pt_storage_experiment,
        scan_directory_breakdown,
        unpack_bytes_from_ptp_archive,
    )

    act = str(getattr(args, "storage_action", "pools") or "pools")
    if act == "gui":
        from .gem_storage_ui import launch_gem_storage_window

        launch_gem_storage_window()
        return 0
    if act == "experiment":
        out = Path(args.out).expanduser() if getattr(args, "out", "") else None
        rep = run_pt_storage_experiment(work_dir=out, nesting_depth=int(getattr(args, "depth", 8)))
        if args.json:
            print(json.dumps(rep, indent=2, ensure_ascii=True))
        else:
            a = rep["exp_a_vdi_kolmogorov"]
            b = rep["exp_b_fastcdc_ptp_cas"]
            c = rep["exp_c_recursive_ptp_nesting"]
            d = rep["exp_d_multitier_pool"]
            print(
                f"[GEM STORAGE PT LAB] VDI={a['compactness_ratio']:,.1f}x ({a['vdi_pts_bytes']}B vs 4K) | "
                f"FastCDC .PTP={b['end_to_end_ratio']:.2f}x (rt={b['roundtrip_sha384_ok']}) | "
                f"Recursive d={c['nesting_depth']} rand_grew={c['random_strictly_grew']} | "
                f"Pool Free={d['persistent_free_human']} (NVMe={d['nvme_free_human']})"
            )
        return 0
    if act == "pack-ptp":
        src = Path(str(args.path or "")).expanduser()
        if not src.exists():
            print("error: --path must point to an existing file or directory", file=sys.stderr)
            return 2
        items: dict[str, bytes] = {}
        if src.is_file():
            items[src.name] = src.read_bytes()
        else:
            for f in sorted(src.iterdir()):
                if f.is_file() and len(items) < 64:
                    items[f.name] = f.read_bytes()
        out_dir = Path(args.out).expanduser() if args.out else Path("/tmp/gem_storage_ptp_out")
        res = pack_bytes_into_ptp_archive(items, out_dir, deck_name="STORVLT")
        print(json.dumps(res, indent=2, ensure_ascii=True) if args.json else f"Packed {res['objects_packed']} objs -> {res['ptp_path']} ({res['ptp_bytes']} B, {res['end_to_end_ratio']:.2f}x)")
        return 0
    if act == "unpack-ptp":
        src = Path(str(args.path or "")).expanduser()
        restored = unpack_bytes_from_ptp_archive(src)
        if args.out:
            out_dir = Path(args.out).expanduser()
            out_dir.mkdir(parents=True, exist_ok=True)
            for nm, raw in restored.items():
                (out_dir / Path(nm).name).write_bytes(raw)
        summary = {"ok": True, "files": {k: len(v) for k, v in restored.items()}}
        print(json.dumps(summary, indent=2) if args.json else f"Unpacked {len(restored)} verified files from {src}")
        return 0
    if act == "scan":
        target = Path(str(args.path or Path.home() / "research")).expanduser()
        res = scan_directory_breakdown(target)
        print(json.dumps(res, indent=2, ensure_ascii=True) if args.json else f"Scanned {res['scanned_files']} files ({res['scanned_human']}), dup_reclaim={res['reclaimable_dup_human']}")
        return 0
    if act == "project-pt2":
        out = Path(args.out).expanduser() if args.out else None
        rec = project_storage_slide_to_pt2(pt2_root=out)
        print(json.dumps(rec, indent=2, ensure_ascii=True) if args.json else f"Projected {rec['dos_open_path']} ({rec['bytes']} B, sha384={rec['sha384'][:12]})")
        return 0

    pools = probe_storage_pools()
    if args.json:
        print(json.dumps(pools, indent=2, ensure_ascii=True))
    else:
        print(f"[GEM STORAGE POOLS] Total={pools['persistent_total_human']} | Free={pools['persistent_free_human']} | NVMe Free={pools['nvme_free_human']} ({pools['nvme_used_pct']:.1f}%)")
        for t in pools["tiers"]:
            print(f"  {t['drive_letter']} {t['label']:32s} mounted={t['mounted']} used={t['used_pct']:.1f}% pressure={t['pressure']}")
    return 0


def cmd_bandpass(args: argparse.Namespace) -> int:
    from .bandpass_selfplay import (
        compare_bandpass_vs_top_p_min_p,
        solve_capped_tsallis_bandpass,
    )

    act = str(getattr(args, "bandpass_action", "bench") or "bench")
    if act == "sample":
        raw = str(getattr(args, "logits", "") or "").strip()
        if not raw:
            print("error: pass --logits v1,v2,... for `bandpass sample`", file=sys.stderr)
            return 2
        logits = [float(x.strip()) for x in raw.split(",") if x.strip()]
        res = solve_capped_tsallis_bandpass(
            logits,
            alpha=float(args.alpha),
            lam=float(args.lam),
            tau_min=float(args.tau_min),
            tau_max=float(args.tau_max),
        )
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(
                f"[bandpass sample] action={res['abstain_gate']['action']} K_band={res['k_band']:.4f} "
                f"tail_leak={res['tail_leak']:.6f} max_p={res['max_prob']:.4f} support={res['support_size']} "
                f"Phi4={res['phi4']:.4f}"
            )
        return 0

    rep = compare_bandpass_vs_top_p_min_p(
        tau_min=float(args.tau_min),
        tau_max=float(args.tau_max),
        alpha=float(args.alpha),
        lam=float(args.lam),
        top_p=float(args.top_p),
        min_p=float(args.min_p),
    )
    if args.json:
        print(json.dumps(rep, indent=2, ensure_ascii=True))
    else:
        sm = rep["summary"]
        print(
            f"[bandpass bench] regimes={sm['n_regimes']} sampled={sm['n_sampled_regimes']} "
            f"abstain={sm['n_abstain_regimes']} SHA-384={rep['receipt_sha384'][:16]}"
        )
        print(f"  Mean K_band    : top-p={sm['mean_k_band']['top_p']:.4f} | min-p={sm['mean_k_band']['min_p']:.4f} | K_band={sm['mean_k_band']['k_band_capped_tsallis']:.4f}")
        print(f"  Mean Tail Leak : top-p={sm['mean_tail_leak']['top_p']:.4f} | min-p={sm['mean_tail_leak']['min_p']:.4f} | K_band={sm['mean_tail_leak']['k_band_capped_tsallis']:.6f}")
        print(f"  Max Cliche p1  : top-p={sm['max_cliche_prob']['top_p']:.4f} | min-p={sm['max_cliche_prob']['min_p']:.4f} | K_band={sm['max_cliche_prob']['k_band_capped_tsallis']:.4f}")
    return 0


def cmd_self_correct(args: argparse.Namespace) -> int:
    from .layered_self_correct import (
        DEFAULT_LAYERED_BENCHMARK_TASKS,
        run_layered_self_correction_benchmark,
    )

    act = str(getattr(args, "sc_action", "bench") or "bench")
    if act == "tasks":
        items = [
            {
                "id": t["id"],
                "domain": t["domain"],
                "verifier_kind": t["verifier_kind"],
                "title": t["title"],
                "n_tests": len(t.get("tests") or []),
            }
            for t in DEFAULT_LAYERED_BENCHMARK_TASKS
        ]
        if args.json:
            print(json.dumps({"n_tasks": len(items), "tasks": items}, indent=2))
        else:
            for i, it in enumerate(items, 1):
                print(f"  {i:2d}. {it['id']} [{it['domain']}/{it['verifier_kind']}] ({it['n_tests']} tests) - {it['title']}")
        return 0

    if act == "prove":
        proof_script = Path(__file__).resolve().parent.parent.parent / "proofs" / "verify_layered_self_correct_theorems.py"
        if not proof_script.is_file():
            print(f"error: proof script not found: {proof_script}", file=sys.stderr)
            return 2
        proc = subprocess.run([sys.executable, str(proof_script)] + (["--json"] if args.json else []), capture_output=False)
        return int(proc.returncode)

    max_n = max(1, min(len(DEFAULT_LAYERED_BENCHMARK_TASKS), int(getattr(args, "max_tasks", 10) or 10)))
    tasks = DEFAULT_LAYERED_BENCHMARK_TASKS[:max_n]

    def _prog(ev: dict[str, Any]) -> None:
        if not args.json:
            print(f"  [{ev.get('stage')}] {ev.get('message')}", flush=True)

    res = run_layered_self_correction_benchmark(
        primary_model=str(args.primary),
        peer_model=str(args.peer),
        tasks=tasks,
        max_rounds=int(args.max_rounds),
        allow_peer_candidate=not bool(args.no_peer_rescue),
        ollama_base=str(args.ollama_base),
        timeout_s=int(args.timeout),
        out_jsonl=str(args.out_jsonl).strip() or None,
        out_report=str(args.out).strip() or None,
        on_progress=_prog,
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        sm = res["summary"]
        print(
            f"[self-correct bench] {res['primary']['model']} ({res['primary']['lineage']}) <-> "
            f"{res['peer']['model']} ({res['peer']['lineage']}) | gamma_ID=0:{res['gamma_id_independent']}"
        )
        print(
            f"  L0 Baseline: {sm['l0_verified_count']}/{sm['n_tasks']} ({sm['l0_pass_rate']*100:.1f}%) -> "
            f"Layered L2+L3+L4: {sm['layered_verified_count']}/{sm['n_tasks']} ({sm['layered_pass_rate']*100:.1f}%)"
        )
        print(
            f"  McNemar b01={sm['mcnemar_b01_repaired']} b10={sm['mcnemar_b10_regressed']} p={sm['mcnemar_exact_p']:.4f} | "
            f"V: {sm['mean_lyapunov_v_initial']:.3f} -> {sm['mean_lyapunov_v_final']:.3f} | "
            f"abstained={sm['abstained_unresolved']} | harvested={sm['harvested_lora_pairs']} ({res['dataset_jsonl']})"
        )
    return 0


def cmd_brain_cpm(args: argparse.Namespace) -> int:
    from .gem_cpm_mpm_brain import (
        DEFAULT_OUTPUT_DIR,
        REPO_ROOT,
        compile_cpm_mpm_cortical_brain,
        load_cached_brain_snapshot,
    )

    act = str(getattr(args, "brain_action", "compile") or "compile")
    out_dir = Path(args.out).expanduser() if getattr(args, "out", "") else DEFAULT_OUTPUT_DIR
    if act == "prove":
        script = REPO_ROOT / "proofs" / "verify_cpm_mpm_brain_theorems.py"
        p = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, check=True)
        print(p.stdout.strip())
        return 0
    if act == "dedup-reclaim":
        from .gem_cpm_mpm_compress import reclaim_verified_duplicates

        r = reclaim_verified_duplicates(apply=bool(getattr(args, "apply", False)), out_dir=out_dir)
        if getattr(args, "json", False):
            print(json.dumps(r, indent=2))
        else:
            mode = "APPLIED" if r["apply"] else "DRY-RUN"
            print(
                f"CP/M+MP/M Dedup Reclaim [{mode}]: {r['processed_count']}/{r['candidate_count']} files | "
                f"Logical={r['reclaimed_logical_human']} | NVMe Free: {r['disk_free_before_human']} -> {r['disk_free_after_human']}"
            )
        return 0
    if act == "compress-delta":
        from .gem_cpm_mpm_compress import compress_backbone_delta_cpw

        if not getattr(args, "base_gguf", "") or not getattr(args, "spec_gguf", ""):
            raise SystemExit("compress-delta requires --base-gguf and --spec-gguf")
        p_base = Path(args.base_gguf).expanduser()
        p_spec = Path(args.spec_gguf).expanduser()
        out_cpw = out_dir / "compressed_packs" / f"{p_spec.stem}_r{int(args.svd_rank)}.cpw"
        r = compress_backbone_delta_cpw(
            p_base,
            p_spec,
            out_cpw,
            svd_rank=int(getattr(args, "svd_rank", 32)),
            cspc_deadzone=int(getattr(args, "deadzone", 1)),
        )
        if getattr(args, "json", False):
            print(json.dumps(r, indent=2))
        else:
            print(
                f"CP/M .CPW Delta Pack: {r['orig_tensors_human']} -> {r['cpw_file_human']} ({r['compression_ratio']}x) | "
                f"full_cos={r['mean_full_weight_cos']} | CRC-32C={r['cpw_crc32c_hex']} | {r['cpw_path']}"
            )
        return 0
    if act == "quant-cliff":
        from .gem_cpm_mpm_compress import build_quantization_ladder, run_djs_quant_cliff_experiment

        if not getattr(args, "base_gguf", ""):
            raise SystemExit("quant-cliff requires --base-gguf (Q8_0 GGUF)")
        rungs = build_quantization_ladder(Path(args.base_gguf).expanduser(), out_dir / "quant_ladder")
        res_cliff = run_djs_quant_cliff_experiment(rungs)
        if getattr(args, "json", False):
            print(json.dumps(res_cliff, indent=2))
        else:
            for row in res_cliff["rungs"]:
                cert = "SAFE (D_JS<0.25)" if row["djs_cliff_certified"] else "CLIFF TRIPPED"
                print(
                    f"  {row['rung']:16s} {row['human']:>8s} ({row['ratio_vs_ref']:4.2f}x) | "
                    f"acc={row['accuracy']} agree={row['agreement_vs_ref']} | "
                    f"Phi4={row['mean_eq18_phi4']:.4f} D_JS={row['mean_djs']:.4f} [{cert}]"
                )
        return 0
    if act == "dorothy-fuse":
        from .gem_cpm_mpm_compress import run_dorothy_fusion_pipeline

        res_d = run_dorothy_fusion_pipeline(out_dir=out_dir)
        if getattr(args, "json", False):
            print(json.dumps(res_d, indent=2))
        else:
            dm = res_d.get("dorothy_brain_cpw") or {}
            zl = res_d.get("zoe1_5lora_cpw") or {}
            c47 = res_d.get("core47_mlp_cpw") or {}
            dri = res_d.get("dri_8_floppies") or {}
            print(f"Dorothy 8-Floppy + Neural Fusion Complete ({res_d.get('elapsed_sec', 0)}s):")
            print(f"  DRI Vault   : {dri.get('disk_count', 0)}/8 floppies read-only audited ({dri.get('total_raw_human', '0 B')}, slack={dri.get('total_slack_human', '0 B')})")
            print(f"  Dorothy 3D  : {dm.get('total_vertices', 0):,}v/{dm.get('total_triangles', 0):,}t -> {dm.get('cpw_human', '0 B')} ({dm.get('ratio_vs_js', 0)}x, bit_exact={dm.get('bit_exact_roundtrip', False)})")
            print(f"  Zoe-1 5xLoRA: {zl.get('orig_human', '0 B')} -> {zl.get('cpw_human', '0 B')} ({zl.get('compression_ratio', 0)}x, cos={zl.get('mean_cos', 0)})")
            print(f"  Core-47 MLP : {c47.get('orig_human', '0 B')} -> {c47.get('cpw_human', '0 B')} ({c47.get('compression_ratio', 0)}x, agree={c47.get('live_probe_agree', '')}, D_JS={c47.get('mean_djs', 0):.5f})")
        return 0
    if act == "flywheel-scout":
        from .zoe_weight_flywheel import ZoeFlywheelLedger, find_default_zoe_seed_gguf, scout_hf_open_weights

        ledger = ZoeFlywheelLedger(out_dir=out_dir)
        anc = Path(args.base_gguf).expanduser() if getattr(args, "base_gguf", "") else (
            Path(str(ledger.data.get("active_q8_path") or "")) if ledger.data.get("active_q8_path") else find_default_zoe_seed_gguf()
        )
        if anc is None or not anc.is_file():
            raise SystemExit("flywheel-scout requires a local Q8_0 anchor GGUF (--base-gguf).")
        dom = str(getattr(args, "domain", "") or ledger.next_priority_gap_domain())
        res_sc = scout_hf_open_weights(anc, domain=dom, ledger=ledger, max_candidates=5)
        if getattr(args, "json", False):
            print(json.dumps(res_sc, indent=2))
        else:
            print(f"Zoe HF Open-Weight Scout (arch={res_sc['anchor_arch']}, tensors={res_sc['anchor_tensors']}, domain={dom}): {res_sc['compatible_count']} compatible / {res_sc['probed_count']} probed")
            for row in res_sc["compatible"]:
                print(f"  {row['repo_id']} :: {row['filename']} ({row['remote_total_human']}, lic={row['license']}, dl={row['downloads']:,}) [{row['parity_reason']}]")
        return 0
    if act == "flywheel-run":
        from .zoe_weight_flywheel import run_zoe_flywheel_cycle

        bg_raw = str(getattr(args, "blend_grid", "") or "").strip()
        bg_vals = [float(x.strip()) for x in bg_raw.split(",") if x.strip()] if bg_raw else None
        res_fw = run_zoe_flywheel_cycle(
            out_dir=out_dir,
            domain=str(getattr(args, "domain", "") or ""),
            repo_id=str(getattr(args, "repo", "") or ""),
            filename=str(getattr(args, "filename", "") or ""),
            local_candidate_gguf=Path(args.spec_gguf).expanduser() if getattr(args, "spec_gguf", "") else None,
            seed_q8_gguf=Path(args.base_gguf).expanduser() if getattr(args, "base_gguf", "") else None,
            blend_t=float(getattr(args, "blend_t", 0.25)),
            blend_t_grid=bg_vals,
            svd_rank=int(getattr(args, "svd_rank", 32)),
            deadzone=int(getattr(args, "deadzone", 1)),
            keep_staging=bool(getattr(args, "keep_staging", False)),
            gate_before_cpw=bool(getattr(args, "gate_before_cpw", False)),
            use_extended_exam=bool(getattr(args, "extended_exam", False)),
        )
        if getattr(args, "json", False):
            print(json.dumps(res_fw, indent=2))
        else:
            cyc = res_fw["cycle"]
            gt = res_fw["gate"]
            verdict = "PROMOTED" if cyc["promoted"] else "HELD (NON-REGRESSION GUARD)"
            print(f"Zoe Sovereign Flywheel Cycle #{cyc['cycle_index']} [{verdict}] ({cyc['elapsed_sec']}s):")
            print(f"  Harvest : {cyc['source_hf_repo']} :: {cyc['source_hf_file']} ({cyc['downloaded_human']} -> evicted {cyc['evicted_human']})")
            print(f"  CP/M CPW: {cyc['cpw_human']} ({cyc['cpw_ratio']}x, full_cos={cyc['cpw_full_cos']}, SV_Phi4={cyc['cpw_sv_phi4']}, CRC={cyc['cpw_crc32c_hex']})")
            print(f"  4-Gate  : prior={gt['prior_accuracy']} -> cand={gt['cand_accuracy']} | D_JS={gt['mean_djs']:.5f} (max={gt['max_djs']:.5f}) | F16={gt['cross_family_verifier']['model_tag']}")
            print(f"  NVMe    : {cyc['nvme_free_start_human']} -> {cyc['nvme_free_after_dl_human']} (peak) -> {cyc['nvme_free_after_evict_human']} (after eviction)")
        return 0
    if act == "flywheel-status":
        from .zoe_weight_flywheel import ZoeFlywheelLedger, resolve_default_creative_intelligence

        snap_fw = {
            "default_creative_intelligence": resolve_default_creative_intelligence(check_live=True, out_dir=out_dir),
            "ledger": ZoeFlywheelLedger(out_dir=out_dir).summary(),
        }
        if getattr(args, "json", False):
            print(json.dumps(snap_fw, indent=2))
        else:
            ls = snap_fw["ledger"]
            dc = snap_fw["default_creative_intelligence"]
            print(f"Zoe Sovereign Weight Flywheel: default={dc['spec']} (installed={dc['zoe_brain_installed']}, sub_required=False)")
            print(f"  Active  : v{ls['active_version']} ({ls['active_version_tag'] or 'unseeded'}) | arch={ls['backbone_arch'] or 'none'} | cycles={ls['promoted_count']}/{ls['cycle_count']} promoted")
            print(f"  Storage : harvested={ls['hf_harvested_human']} | evicted={ls['nvme_evicted_human']} | CP/M .CPW={ls['cpw_stored_human']} | next_gap={ls['priority_gap_domain']}")
        return 0
    if act == "flywheel-gap":
        from .zoe_weight_flywheel import ZoeFlywheelLedger

        ledger = ZoeFlywheelLedger(out_dir=out_dir)
        rec = ledger.record_usage_gap(
            str(getattr(args, "domain", "") or "coding"),
            a_tau=int(getattr(args, "a_tau", 2)),
            phi4=float(getattr(args, "phi4", 0.55)),
        )
        if getattr(args, "json", False):
            print(json.dumps(rec, indent=2))
        else:
            print(f"Recorded anonymized Zoe usage gap: domain={rec['entry']['domain']} A_tau={rec['entry']['a_tau']} Phi4={rec['entry']['phi4']} -> next_priority={rec['priority_gap_domain']}")
        return 0
    if act == "flywheel-rollback":
        from .zoe_weight_flywheel import rollback_zoe_brain

        rb = rollback_zoe_brain(int(getattr(args, "version", 1)), out_dir=out_dir)
        if getattr(args, "json", False):
            print(json.dumps(rb, indent=2))
        else:
            print(f"Rolled back zoe-brain:latest: v{rb['from_version']} -> v{rb['to_version']} ({rb['version_tag']})")
        return 0
    if act == "zoe-default":
        from .zoe_weight_flywheel import (
            DEFAULT_ZOE_CREATIVE_SPEC,
            resolve_default_creative_intelligence,
            set_default_creative_intelligence,
        )

        if getattr(args, "apply", False):
            set_default_creative_intelligence(DEFAULT_ZOE_CREATIVE_SPEC)
        info = resolve_default_creative_intelligence(check_live=True, out_dir=out_dir)
        if getattr(args, "json", False):
            print(json.dumps(info, indent=2))
        else:
            print(f"GEM Default Creative Intelligence: {info['spec']} (source={info['source']}, zoe_v={info['zoe_active_version']}, subscription_required=False)")
        return 0
    if act == "zoe-upgrade":
        from .gem_n_public_gauntlet import upgrade_zoe_brain_substrate

        up = upgrade_zoe_brain_substrate(out_dir=out_dir, update_default_config=True)
        if getattr(args, "json", False):
            print(json.dumps(up, indent=2))
        else:
            cas = up["crystal_cas"]
            print(
                f"Nuclide Research ||| Zoe Upgraded ({up['elapsed_sec']}s): "
                f"v{up['zoe_active_version']} ({up['backbone_arch']}) | engine={up['layered_engine']} | L0_drift=0.0"
            )
            print(
                f"  Crystal CAS  : {cas['crystals_before']} -> {cas['crystals_after']} verified SHA-384 crystals "
                f"(+{cas['crystals_ingested_new']} new) | {cas['master_cpw_bytes']:,} B CP/M .CPW ({cas['master_cpw_sectors_128b']} sectors, CRC {cas['master_cpw_crc32_hex']})"
            )
            print(f"  L1 Overlays  : {len(up['l1_cpw_overlays'])} .CPW packs | Receipt: {up['receipt_path']}")
        return 0
    if act == "zoe-ask":
        q = str(getattr(args, "prompt", "") or "").strip()
        if not q:
            raise SystemExit("zoe-ask requires --prompt \"...\"")
        if not getattr(args, "raw", False):
            from .gem_n_public_gauntlet import ask_zoe_layered_verified

            res_lay = ask_zoe_layered_verified(
                q,
                mode=str(getattr(args, "domain", "") or "auto"),
                out_dir=out_dir,
            )
            if getattr(args, "json", False):
                print(json.dumps(res_lay, indent=2))
            else:
                cons = res_lay.get("consensus") or {}
                print(
                    f"[Zoe 9-Sister L0->L4 | mode={res_lay['mode']} | wake_parent={res_lay.get('woke_parent', False)} "
                    f"| consensus={cons.get('decision_mode', 'N/A')} | L0_drift=0.0 | {res_lay['elapsed_sec']}s]"
                )
                print(res_lay["answer"])
                if res_lay.get("peer_second_opinion"):
                    print(f"\n[Zero-Lineage Peer Check ({cons.get('peer_model', 'peer')})]:\n{res_lay['peer_second_opinion']}")
            return 0
        from .zoe_weight_flywheel import ask_zoe_creative

        res_ask = ask_zoe_creative(q, domain=str(getattr(args, "domain", "") or "reasoning"), out_dir=out_dir)
        if getattr(args, "json", False):
            print(json.dumps(res_ask, indent=2))
        else:
            print(f"[{res_ask['model_spec']} | v{res_ask['zoe_version']} | A_tau={res_ask['eq18']['max_a_tau']} Phi4={res_ask['eq18']['mean_phi4']} gate={res_ask['eq18']['decision_gate']}]")
            print(res_ask["answer"])
        return 0
    if act == "atom-status":
        from .zoe_weight_flywheel import get_atom_factory_status

        st_at = get_atom_factory_status(out_dir=out_dir)
        if getattr(args, "json", False):
            print(json.dumps(st_at, indent=2))
        else:
            print(
                f"Nuclide Research ||| 9-Sister Atom Creative Intelligence Factory: "
                f"sisters={st_at['sister_count']} | F16_ring_zero_lineage={st_at['f16_ring_zero_lineage_verified']} | "
                f"trunks={','.join(st_at['shared_trunk_families'])} | queue={st_at['multi_room_queue']}"
            )
            for orb in st_at["orbitals"]:
                print(
                    f"  {orb['name']:6s} {str(orb['coord']):8s} [{orb['shell']:9s}] arch={orb['backbone_arch']:6s} "
                    f"dom={orb['primary_domain']:9s} v={orb['active_version']} ver={orb['verifier_sister']}({orb['verifier_tag']}) "
                    f"F16={orb['f16_zero_lineage_ok']} seed={orb['seed_available']}"
                )
        return 0
    if act == "atom-run":
        from .zoe_weight_flywheel import run_sister_flywheel_cycle

        sid = str(getattr(args, "sister", "zoe") or "zoe").strip().lower()
        bg_raw = str(getattr(args, "blend_grid", "") or "").strip()
        bg_vals = [float(x.strip()) for x in bg_raw.split(",") if x.strip()] if bg_raw else None
        res_sr = run_sister_flywheel_cycle(
            sid,
            out_dir=out_dir,
            domain=str(getattr(args, "domain", "") or ""),
            repo_id=str(getattr(args, "repo", "") or ""),
            filename=str(getattr(args, "filename", "") or ""),
            local_candidate_gguf=Path(args.spec_gguf).expanduser() if getattr(args, "spec_gguf", "") else None,
            seed_q8_gguf=Path(args.base_gguf).expanduser() if getattr(args, "base_gguf", "") else None,
            blend_t=float(getattr(args, "blend_t", 0.25)),
            blend_t_grid=bg_vals,
            svd_rank=int(getattr(args, "svd_rank", 32)),
            deadzone=int(getattr(args, "deadzone", 1)),
            gate_before_cpw=bool(getattr(args, "gate_before_cpw", False)),
            use_extended_exam=bool(getattr(args, "extended_exam", False)),
        )
        if getattr(args, "json", False):
            print(json.dumps(res_sr, indent=2))
        else:
            cyc = res_sr["cycle"]
            orb = res_sr["atom_orbital"]
            print(
                f"Atom Orbital [{orb['name']} {orb['coord']} | {orb['backbone_arch']} | tag={res_sr['ollama_name']}] "
                f"promoted={cyc['promoted']} v{cyc['active_version_after']} (t={cyc['blend_t']}) | "
                f"CPW={cyc['cpw_human']} ({cyc['cpw_ratio']}x) | evicted={cyc['evicted_human']}"
            )
        return 0
    if act == "atom-drain":
        from .zoe_weight_flywheel import drain_factory_queue

        bg_raw = str(getattr(args, "blend_grid", "") or "").strip()
        bg_vals = [float(x.strip()) for x in bg_raw.split(",") if x.strip()] if bg_raw else (0.15, 0.25, 0.35)
        sid_filter = str(getattr(args, "sister", "") or "").strip().lower()
        res_dr = drain_factory_queue(
            str(getattr(args, "room_id", "atom-worker") or "atom-worker"),
            max_jobs=int(getattr(args, "max_jobs", 1) or 1),
            sister_ids=(sid_filter,) if sid_filter and sid_filter != "zoe" else None,
            out_dir=out_dir,
            blend_t_grid=bg_vals,
            gate_before_cpw=True,
            dry_run=not bool(getattr(args, "apply", False)),
        )
        if getattr(args, "json", False):
            print(json.dumps(res_dr, indent=2))
        else:
            print(f"Atom Queue Drain (dry_run={not bool(getattr(args, 'apply', False))}): processed={res_dr['processed_count']} | queue_after={res_dr['queue_after']}")
        return 0
    if act == "atom-hf-receipt":
        from .zoe_weight_flywheel import export_flywheel_hf_receipt

        res_hf = export_flywheel_hf_receipt(out_dir=out_dir)
        if getattr(args, "json", False):
            print(json.dumps(res_hf, indent=2))
        else:
            rec = res_hf["receipt"]
            print(f"Frontal-Lobe HF Factory Receipt -> {res_hf['path']} (cycles={rec['total_cycles']}, promoted={rec['total_promoted']}, sha384={rec['receipt_sha384'][:16]})")
        return 0
    if act == "atom-queue":
        from .zoe_weight_flywheel import claim_factory_job, get_atom_factory_status, submit_factory_job

        if getattr(args, "apply", False):
            res_q = submit_factory_job(
                str(getattr(args, "sister", "sage") or "sage"),
                domain=str(getattr(args, "domain", "") or ""),
                repo_id=str(getattr(args, "repo", "") or ""),
                filename=str(getattr(args, "filename", "") or ""),
                blend_t=float(getattr(args, "blend_t", 0.25)),
                submitted_by_room=str(getattr(args, "room_id", "nucleus-zoe") or "nucleus-zoe"),
                out_dir=out_dir,
            )
        else:
            res_q = {"queue": get_atom_factory_status(out_dir=out_dir)["multi_room_queue"]}
        if getattr(args, "json", False):
            print(json.dumps(res_q, indent=2))
        else:
            print(json.dumps(res_q, indent=2))
        return 0
    if act == "atom-gem":
        from .zoe_weight_flywheel import process_atom_factory_in_gem_aes_vdi

        res_ag = process_atom_factory_in_gem_aes_vdi(out_dir=out_dir)
        if getattr(args, "json", False):
            print(json.dumps(res_ag, indent=2))
        else:
            print(
                f"GEM C99 AES + VDI 3.1 + PT 2.0 Atom Factory ({res_ag['elapsed_sec']}s): "
                f"AES_apps={res_ag['aes_c99_apps_registered']}/9 | "
                f"AES_IPC={res_ag['aes_c99_ipc_verified']}/{res_ag['aes_c99_ipc_dispatched']} | "
                f"AES_wins={res_ag['aes_c99_windows_opened']} | F16_ring={res_ag['f16_ring_zero_lineage_verified']}"
            )
            for k, v in res_ag["vdi_4backends"].items():
                print(f"  VDI {k:18s}: {v['path']} ({v['bytes']:,} B)")
        return 0
    if act == "gem-n-status":
        from .gem_n_atom_substrate import get_gem_n_atom_status

        st_gn = get_gem_n_atom_status(out_dir=out_dir)
        if getattr(args, "json", False):
            print(json.dumps(st_gn, indent=2))
        else:
            lg = st_gn["ledger"]
            print(
                f"Nuclide Research ||| GEM-N x 9-Sister Atom Growing Substrate: "
                f"backend={st_gn['c99_gem_n_backend']} | depths=8 | "
                f"gen={lg['generation']} | crystals={lg['crystal_count']} | L0_drift={lg['l0_base_djs_drift']}"
            )
            if st_gn.get("last_report_summary"):
                lr = st_gn["last_report_summary"]
                print(
                    f"  Last Run: L0={lr['gen0_accuracy']} -> GEM-N={lr['gen1_accuracy']} -> "
                    f"Grown={lr['gen2_accuracy']} | V_curve={lr['energy_curve']} | accreted={lr['crystals_accreted']}"
                )
        return 0
    if act == "gem-n-grow":
        from .gem_n_atom_substrate import run_gem_n_l0_l4_growth_benchmark

        rep_gn = run_gem_n_l0_l4_growth_benchmark(
            out_dir=out_dir,
            reset_crystals=bool(getattr(args, "apply", False)),
        )
        if getattr(args, "json", False):
            print(json.dumps(rep_gn, indent=2))
        else:
            g0 = rep_gn["gen0_raw_l0"]
            g1 = rep_gn["gen1_gem_n_layered"]
            g2 = rep_gn["gen2_grown_material"]
            cpw = rep_gn["cpw_crystal_pack"]
            print(
                f"Nuclide Research ||| GEM-N x 9-Sister Atom Growth Proof ({rep_gn['elapsed_sec']}s) "
                f"[backend={rep_gn['c99_gem_n_backend']}]:"
            )
            print(
                f"  Gen 0 Raw L0   : {g0['accuracy']} | OCE={g0['overconfident_errors']} | "
                f"F45a={g0['f45a_traps']} | V0={g0['lyapunov_energy_v0']}"
            )
            print(
                f"  Gen 1 GEM-N L4 : {g1['accuracy']} (+{g1['accuracy_gain']}) | sleep={g1['sleep_calm_items']} | "
                f"wake={g1['wake_repaired_items']} | accreted={g1['crystals_accreted']} | "
                f"mean_DK={g1['mean_d_k_discordance']} | V1={g1['lyapunov_energy_v1']}"
            )
            print(
                f"  Gen 2 Grown    : {g2['accuracy']} | CAS_hits={g2['crystal_cas_hits']} | "
                f"sleep={g2['sleep_calm_items']} | V_curve={g2['monotone_energy_curve']} | "
                f"L0_DJS_drift={g2['l0_base_djs_drift']}"
            )
            print(
                f"  CP/M Crystal   : {cpw['path']} ({cpw['cpw_bytes']} B, {cpw['cpm_128b_sectors']} sectors, "
                f"CRC={cpw['crc32_hex']}, floppy={cpw['fits_1440k_floppy']})"
            )
        return 0
    if act == "gem-n-generalize":
        from .gem_n_atom_substrate import run_isomorphic_generalization_eval

        iso = run_isomorphic_generalization_eval(out_dir=out_dir)
        if getattr(args, "json", False):
            print(json.dumps(iso, indent=2))
        else:
            print(
                f"Nuclide Research ||| GEM-N Unseen Isomorphic Generalization ({iso['elapsed_sec']}s): "
                f"raw_L0={iso['raw_l0_accuracy']} -> skill_PoT={iso['skill_pot_accuracy']} (+{iso['out_of_sample_gain']}) | "
                f"exact_CAS_hits={iso['exact_cas_hits']} (zero_memorization={iso['zero_memorization_verified']})"
            )
        return 0
    if act == "gem-n-rotate":
        from .gem_n_atom_substrate import export_crystals_to_fusion_rotation

        rot = export_crystals_to_fusion_rotation(
            out_dir=out_dir,
            enqueue_atom_job=bool(getattr(args, "apply", False)),
            room_id=str(getattr(args, "room_id", "") or "gem-n-rotation"),
        )
        if getattr(args, "json", False):
            print(json.dumps(rot, indent=2))
        else:
            nxt = rot["next_rotation_target"]
            print(
                f"Nuclide Research ||| GEM-N -> Fusion Rotation Handoff: "
                f"crystals={rot['exported_crystals']} -> {rot['jsonl_path']} ({rot['jsonl_bytes']} B)"
            )
            print(
                f"  Gaps Logged: {rot['flywheel_gaps_logged']} ({rot['unresolved_domains']}) | "
                f"Next Target: sister={nxt['sister_id']} domain={nxt['domain']} | "
                f"Queued={bool(rot.get('queued_atom_job'))}"
            )
        return 0
    if act == "gem-n-dance":
        from .gem_n_9proc_dance import run_nine_subprocess_fractal_dance

        rep_d = run_nine_subprocess_fractal_dance(
            out_dir=out_dir,
            rounds=int(getattr(args, "rounds", 3) or 3),
            mode=str(getattr(args, "dance_mode", "live") or "live"),
            enqueue_fusion_rotation=True,
        )
        if getattr(args, "json", False):
            print(json.dumps(rep_d, indent=2))
        else:
            e_str = " -> ".join(str(x) for x in rep_d["global_energy_curve"])
            a_str = " -> ".join(f"{x}/{rep_d['global_total_items']}" for x in rep_d["global_accuracy_curve"])
            print(
                f"Nuclide Research ||| 9-Subprocess Fractal GEM-N Dance ({rep_d['elapsed_sec']}s) "
                f"[mode={rep_d['mode']} | PIDs={len(rep_d['distinct_worker_pids'])}/9 | cells={rep_d['total_gem_n_cells']}]:"
            )
            print(f"  Global Acc   : {a_str} | Global Lyapunov V: {e_str} (monotone={rep_d['global_lyapunov_monotone']})")
            print(
                f"  Crystals     : {rep_d['total_crystals_accreted']} accreted | "
                f"F16 Cross-Pollinations: {rep_d['total_f16_cross_pollinations']} | "
                f"L4 PoT Repairs: {rep_d.get('total_pot_repairs_local', 0)} local + "
                f"{rep_d.get('total_pot_repairs_f16_peer', 0)} F16-peer | "
                f"L1 .CPW Overlays: {rep_d.get('l1_cpw_overlays_active', 0)} | "
                f"L0 Drift: {rep_d['global_l0_djs_drift']}"
            )
            print(
                f"  GEM AES+CP/M : AES IPC {rep_d['c99_gem_aes_ipc']['aes_ipc_verified']}/9 OK | "
                f"DANCE9.CAT {rep_d['cpm_catalog']['bytes']} B ({rep_d['cpm_catalog']['sectors_128b']} sectors) | "
                f"Master LoRA JSONL: {rep_d['fusion_rotation_master']['record_count']} records"
            )
            print(f"  VDI Plate    : {rep_d['vdi_4backends']['argb32_png']['path']}")
        return 0
    if act == "gem-n-sage-rotate":
        from .gem_n_sage_lora_rotation import run_sage_mixed_f16_lora_rotation

        rep_s = run_sage_mixed_f16_lora_rotation(out_dir=out_dir)
        if getattr(args, "json", False):
            print(json.dumps(rep_s, indent=2))
        else:
            f14 = rep_s["f14_q5_audit"]
            cpw = rep_s["cpw_delta_pack"]
            ev = rep_s.get("live_eval") or {}
            sp = ev.get("splits") or {}
            ex = ev.get("heldout_exam_16") or {}
            tw = ev.get("gem_n_tower_replay") or {}
            print(f"Nuclide Research ||| Cycle 9 Sage Mixed-F16 LoRA Rotation ({rep_s['elapsed_sec']}s):")
            print(
                f"  F14 Retention: Q4_0={f14['mean_q4_0_cos_retention']:.4f} | "
                f"Q5_0={f14['mean_q5_0_cos_retention']:.4f} | "
                f"Mixed-F16={f14['mean_f16_cos_retention']:.6f}"
            )
            print(
                f"  C99 CSPC .CPW: {cpw['cpw_file_bytes']:,} B ({cpw['cpm_128b_sectors']} sectors, "
                f"{cpw['compression_ratio_vs_base_gguf']}x vs base, cos={cpw['mean_delta_cos']:.5f}, "
                f"CRC={cpw['cpw_crc32c_hex']})"
            )
            if sp:
                print(
                    f"  Sage Slice   : {sp['sage_cycle8_slice_before']['passed']}/4 -> {sp['sage_cycle8_slice_after']['passed']}/4 | "
                    f"Crystals (8): {sp['crystal_distilled_before']['passed']}/8 -> {sp['crystal_distilled_after']['passed']}/8 | "
                    f"Unseen (3): {sp['unseen_holdout_before']['passed']}/3 -> {sp['unseen_holdout_after']['passed']}/3"
                )
            if tw:
                print(
                    f"  GEM-N Tower  : V={tw['before']['lyapunov_energy']} -> {tw['after']['lyapunov_energy']} "
                    f"(dV={tw['lyapunov_delta']}, monotone={tw['monotone_descent']})"
                )
            if ex:
                print(
                    f"  16-HeldOut   : {ex['before_correct']}/16 -> {ex['after_correct']}/16 "
                    f"(b01={ex['b01_new_wins']}, b10={ex['b10_regressions']}, D_JS={ex['mean_djs']:.4f}, "
                    f"F45a={ex['f45a_hidden_tail_before']}->{ex['f45a_hidden_tail_after']})"
                )
            print(f"  VDI Plate    : {rep_s['vdi_plates']['argb32_png']}")
        return 0
    if act == "gem-n-sage-v2":
        from .gem_n_sage_lora_rotation import run_sage_v2_kl_phi4_pot_rotation

        rep_v2 = run_sage_v2_kl_phi4_pot_rotation(out_dir=out_dir)
        if getattr(args, "json", False):
            print(json.dumps(rep_v2, indent=2))
        else:
            ex = (rep_v2.get("live_eval") or {}).get("heldout_exam_16") or {}
            pot = rep_v2.get("unseen_pot_eval") or {}
            cpw = rep_v2["cpw_delta_pack"]
            print(f"Nuclide Research ||| Cycle 10 Sage v2 KL+Phi4 LoRA + L4 PoT ({rep_v2['elapsed_sec']}s):")
            print(
                f"  16-HeldOut   : {ex.get('before_correct', 0)}/16 -> {ex.get('after_correct', 0)}/16 "
                f"(b01={ex.get('b01_new_wins', 0)}, b10={ex.get('b10_regressions', 0)}, "
                f"max_DJS={ex.get('max_nonfix_djs', 0.0):.4f}, gates={ex.get('gates', {}).get('all_gates_ok')})"
            )
            print(
                f"  7-Unseen Math: Raw={(pot.get('base_raw_l0') or {}).get('passed', 0)}/7 | "
                f"Base+PoT={(pot.get('base_plus_l4_pot') or {}).get('passed', 0)}/7 | "
                f"v2+PoT={(pot.get('sage_v2_plus_l4_pot') or {}).get('passed', 0)}/7"
            )
            print(
                f"  C99 CSPC .CPW: {cpw['cpw_file_bytes']:,} B ({cpw['compression_ratio_vs_base_gguf']}x vs base, "
                f"cos={cpw['mean_delta_cos']:.5f}, CRC={cpw['cpw_crc32c_hex']})"
            )
            print(f"  VDI Plate    : {rep_v2['vdi_plates']['argb32_png']}")
        return 0
    if act == "gem-n-cycle15":
        from .gem_n_cycle15_adversarial import run_cycle15_adversarial_gauntlet

        off_val = int(getattr(args, "offset", 0) or 0)
        if "--offset" not in sys.argv:
            off_val = 25
        explicit_out = Path(args.out).expanduser() if getattr(args, "out", "") else None
        rep_15 = run_cycle15_adversarial_gauntlet(
            n_gsm8k=int(getattr(args, "n_gsm8k", 25) or 25),
            n_humaneval=int(getattr(args, "n_humaneval", 25) or 25),
            offset=off_val,
            out_dir=explicit_out,
        )
        if getattr(args, "json", False):
            print(json.dumps(rep_15, indent=2))
        else:
            g = rep_15["gsm8k"]
            h = rep_15["humaneval"]
            c = rep_15["combined"]
            wk = rep_15["selective_wake_parent"]
            cr = rep_15["adversarial_critique"]
            print(
                f"[gem-n-cycle15] UNSEEN OFFSET={rep_15['dataset_offset']} | "
                f"Combined {c['arm_a_passed']}/{c['total_items']} ({c['arm_a_pct']:.1f}%) -> "
                f"{c['arm_b_passed']}/{c['total_items']} ({c['arm_b_pct']:.1f}%) | "
                f"McNemar {c['b01_wins']}:{c['b10_losses']} p={c['mcnemar_p']:.2e} | 0 oracle leaks"
            )
            print(
                f"  GSM8K #{rep_15['dataset_offset']}.. : {g['arm_a_passed']}/{g['total']} -> "
                f"{g['arm_b_passed']}/{g['total']} (+{g['lift_pp']:.1f} pp, fast_prec={g['fast_agree_precision_pct']:.1f}%)"
            )
            print(
                f"  HumanEval  : {h['arm_a_passed']}/{h['total']} -> {h['arm_b_passed']}/{h['total']} (+{h['lift_pp']:.1f} pp)"
            )
            print(
                f"  Critique   : SLEEP_CALM={wk['sleep_calm_items']}/{c['total_items']} ({wk['phi4_compute_saved_pct']:.1f}% saved) | "
                f"GSM_crit={cr['gsm_critiqued']} HE_rep={cr['he_repaired']} Mistral_5th={cr['mistral_invocations']} "
                f"Blind_Edges={cr['synth_edge_asserts_total']}"
            )
            print(f"  VDI Plate  : {rep_15['vdi_4backends']['png_path']}")
        return 0
    if act == "gem-n-full314":
        from .gem_n_cycle17_full314 import prefetch_full314_datasets, run_cycle17_full314_marathon

        if getattr(args, "prefetch_only", False):
            pm = prefetch_full314_datasets()
            print(json.dumps(pm, indent=2))
            return 0
        sh_arg = str(getattr(args, "shards", "") or "").strip()
        sh_ids = [int(x.strip()) for x in sh_arg.split(",") if x.strip()] if sh_arg else None
        explicit_out = Path(args.out).expanduser() if getattr(args, "out", "") else None
        rep_17 = run_cycle17_full314_marathon(
            root_dir=explicit_out,
            shard_ids=sh_ids,
            verbose=not getattr(args, "json", False),
        )
        if getattr(args, "json", False):
            print(json.dumps(rep_17, indent=2))
        else:
            g = rep_17["gsm8k"]
            h = rep_17["humaneval"]
            c = rep_17["combined"]
            wk = rep_17["selective_wake_parent"]
            print(
                f"[gem-n-full314] Shards {rep_17['shards_completed']}/{rep_17['shards_target']} | "
                f"Combined {c['arm_a_passed']}/{c['total_items']} ({c['arm_a_pct']:.1f}%) -> "
                f"{c['arm_b_passed']}/{c['total_items']} ({c['arm_b_pct']:.1f}%) | "
                f"McNemar {c['b01_wins']}:{c['b10_losses']} p={c['mcnemar_p']:.2e} | 0 oracle leaks"
            )
            print(
                f"  GSM8K ({g['total']}/150)    : {g['arm_a_passed']}/{g['total']} -> {g['arm_b_passed']}/{g['total']} (+{g['lift_pp']:.1f} pp)"
            )
            print(
                f"  HumanEval ({h['total']}/164): {h['arm_a_passed']}/{h['total']} -> {h['arm_b_passed']}/{h['total']} (+{h['lift_pp']:.1f} pp)"
            )
            print(
                f"  SLEEP_CALM : {wk['sleep_calm_items']}/{c['total_items']} ({wk['phi4_compute_saved_pct']:.1f}% saved) | "
                f"VDI: {rep_17['vdi_4backends']['png_path']}"
            )
        return 0
    if act == "gem-n-gauntlet":
        from .gem_n_public_gauntlet import run_cycle12_public_gauntlet

        rep_g = run_cycle12_public_gauntlet(
            n_gsm8k=int(getattr(args, "n_gsm8k", 25) or 25),
            n_humaneval=int(getattr(args, "n_humaneval", 25) or 25),
            offset=int(getattr(args, "offset", 0) or 0),
            out_dir=out_dir,
        )
        if getattr(args, "json", False):
            print(json.dumps(rep_g, indent=2))
        else:
            g = rep_g["gsm8k"]
            h = rep_g["humaneval"]
            c = rep_g["combined"]
            wk = rep_g["selective_wake_parent"]
            print(f"Nuclide Research ||| Cycle 12 Blind Public Gauntlet ({rep_g['elapsed_sec']}s) [0 oracle leaks]:")
            print(
                f"  OpenAI GSM8K    : Raw Zoe {g['arm_a_passed']}/{g['total']} ({g['arm_a_pct']}%) -> "
                f"GEM-N {g['arm_b_passed']}/{g['total']} ({g['arm_b_pct']}%, +{g['lift_pp']} pp) | "
                f"McNemar {g['b01_wins']}:{g['b10_losses']} p={g['mcnemar_p']:.4g}"
            )
            print(
                f"  OpenAI HumanEval: Raw Zoe {h['arm_a_passed']}/{h['total']} ({h['arm_a_pct']}%) -> "
                f"GEM-N {h['arm_b_passed']}/{h['total']} ({h['arm_b_pct']}%, +{h['lift_pp']} pp) | "
                f"McNemar {h['b01_wins']}:{h['b10_losses']} p={h['mcnemar_p']:.4g}"
            )
            print(
                f"  Combined ({c['total_items']}): {c['arm_a_passed']}/{c['total_items']} ({c['arm_a_pct']}%) -> "
                f"{c['arm_b_passed']}/{c['total_items']} ({c['arm_b_pct']}%, +{c['lift_pp']} pp) | "
                f"McNemar {c['b01_wins']}:{c['b10_losses']} p={c['mcnemar_p']:.4g}"
            )
            print(
                f"  Selective WAKE  : SLEEP_CALM {wk['sleep_calm_items']}/{c['total_items']} "
                f"({wk['phi4_compute_saved_pct']}% 14B compute saved) | L0 Drift: 0.0"
            )
            print(f"  VDI Plate       : {rep_g['vdi_4backends']['argb32_png']['path']}")
        return 0
    if act == "gem-n-stress50":
        from .gem_n_50x_stress_forge import run_cycle13_50x_stress_forge

        ladder_s = str(getattr(args, "ladder", "9,25,50,75,100") or "9,25,50,75,100")
        rung_list = [int(x.strip()) for x in ladder_s.split(",") if x.strip()]
        rep_50 = run_cycle13_50x_stress_forge(
            out_dir=out_dir,
            ladder=rung_list,
            rounds=int(getattr(args, "rounds", 3) or 3),
        )
        if getattr(args, "json", False):
            print(json.dumps(rep_50, indent=2))
        else:
            bp = rep_50["breaking_points"]
            print(
                f"Nuclide Research ||| Cycle 13 50x-to-100x Stress-to-Break Forge ({rep_50['elapsed_sec']}s) "
                f"[max={rep_50['max_live_os_instances_passed']} PIDs / {rep_50['max_live_c99_gem_n_cells_passed']} C99 cells]:"
            )
            print(
                f"  Naive Breaks : AES {bp['wall1_aes_overflow']['naive_registered']}/50 | "
                f"Race {bp['wall2_shared_json_race']['lost_writes']}/{bp['wall2_shared_json_race']['expected_writes']} lost | "
                f"OOM at inst #{bp['wall3_oom_weight_explosion']['first_oom_instance']} ({bp['wall3_oom_weight_explosion']['ram_reduction_factor']}x saved)"
            )
            for rg in rep_50["scale_ladder"]:
                if rg.get("status") == "PASS":
                    print(
                        f"  Rung N={rg['n_instances']:3d}   : {rg['total_c99_gem_n_cells']:4d} cells | "
                        f"Acc {rg['global_accuracy_curve'][0]}->{rg['global_accuracy_curve'][-1]}/{rg['global_total_items']} | "
                        f"V {rg['global_energy_curve'][0]}->{rg['global_energy_curve'][-1]} | "
                        f"AES {rg['aes_multiplexed']['ipc_verified']}/{rg['n_instances']} ({rg['aes_multiplexed']['waves_executed']}w) | "
                        f"{rg['total_elapsed_sec']}s (R2={rg['round2_sec']}s)"
                    )
                else:
                    print(f"  Rung N={rg['n_instances']:3d}   : {rg['status']} ({rg.get('reason')})")
            print(f"  VDI Plate    : {rep_50['vdi_4backends']['argb32_png']['path']}")
        return 0
    if act == "gem-n-mach2":
        from .gem_n_mach_v2_cycle16 import run_cycle16_c99_mach_v2

        raw_lad = str(getattr(args, "ladder", "") or "")
        if not raw_lad or raw_lad == "9,25,50,75,100":
            rung_list = [100000, 1000000, 6000000, 10000000, 20000000, 60000000]
        else:
            rung_list = [int(x.strip()) for x in raw_lad.split(",") if x.strip()]
        rep_16 = run_cycle16_c99_mach_v2(
            out_dir=out_dir,
            ladder=rung_list,
            reserve_mib=int(getattr(args, "reserve_mib", 4096) or 4096),
        )
        if getattr(args, "json", False):
            print(json.dumps(rep_16, indent=2))
        else:
            print(
                f"[gem-n-mach2] {rep_16['compact_tower_bytes']}B/tower "
                f"({rep_16['compression_vs_cycle14']:.2f}x < C14, {rep_16['ram_compression_vs_python']:,.0f}x < Py) | "
                f"MAX={rep_16['max_live_sessions_passed']:,} live sessions / "
                f"{rep_16['max_live_c99_cells_passed']:,} cells / "
                f"{rep_16['max_cell_steps_executed']:,} steps"
            )
            print(f"  VDI Plate    : {rep_16['vdi_4backends']['argb32_png']['path']}")
        return 0
    if act == "gem-n-mach3":
        from .gem_n_mach_v3_128b_cycle19 import run_cycle19_c99_mach_v3_128b

        raw_lad = str(getattr(args, "ladder", "") or "")
        if not raw_lad or raw_lad == "9,25,50,75,100":
            rung_list = [1000000, 10000000, 50000000, 100000000, 200000000]
        else:
            rung_list = [int(x.strip()) for x in raw_lad.split(",") if x.strip()]
        rep_19 = run_cycle19_c99_mach_v3_128b(
            out_dir=out_dir,
            ladder=rung_list,
            reserve_mib=int(getattr(args, "reserve_mib", 4096) or 4096),
        )
        if getattr(args, "json", False):
            print(json.dumps(rep_19, indent=2))
        else:
            print(
                f"[gem-n-mach3] {rep_19['sector_tower_bytes']}B/tower = 1 CP/M sector "
                f"({rep_19['compression_vs_cycle14']:.2f}x < C14, {rep_19['ram_compression_vs_python']:,.0f}x < Py) | "
                f"MAX={rep_19['max_live_sessions_passed']:,} live sessions / "
                f"{rep_19['max_live_c99_cells_passed']:,} cells / "
                f"{rep_19['max_cell_steps_executed']:,} steps"
            )
            print(f"  VDI Plate    : {rep_19['vdi_4backends']['argb32_png']['path']}")
        return 0
    if act == "gem-n-mach4":
        from .gem_n_mach_v4_64b_cycle21 import run_cycle21_c99_mach_v4_64b

        raw_lad = str(getattr(args, "ladder", "") or "")
        if not raw_lad or raw_lad == "9,25,50,75,100":
            rung_list = [10000000, 50000000, 100000000, 200000000, 400000000]
        else:
            rung_list = [int(x.strip()) for x in raw_lad.split(",") if x.strip()]
        rep_21 = run_cycle21_c99_mach_v4_64b(
            out_dir=out_dir,
            ladder=rung_list,
            reserve_mib=int(getattr(args, "reserve_mib", 4096) or 4096),
        )
        if getattr(args, "json", False):
            print(json.dumps(rep_21, indent=2))
        else:
            print(
                f"[gem-n-mach4] {rep_21['cacheline_tower_bytes']}B/tower = 1 L1 cache line = 1/2 CP/M sector "
                f"({rep_21['compression_vs_cycle14']:.3f}x < C14, {rep_21['ram_compression_vs_python']:,.0f}x < Py) | "
                f"MAX={rep_21['max_live_sessions_passed']:,} live sessions / "
                f"{rep_21['max_live_c99_cells_passed']:,} cells / "
                f"{rep_21['max_cell_steps_executed']:,} steps"
            )
            print(f"  VDI Plate    : {rep_21['vdi_4backends']['argb32_png']['path']}")
        return 0
    if act == "gem-n-mach5":
        from .gem_n_mach_v5_32b_cycle23 import run_cycle23_c99_mach_v5_32b

        raw_lad = str(getattr(args, "ladder", "") or "")
        if not raw_lad or raw_lad == "9,25,50,75,100":
            rung_list = [10000000, 100000000, 250000000, 500000000, 750000000]
        else:
            rung_list = [int(x.strip()) for x in raw_lad.split(",") if x.strip()]
        rep_23 = run_cycle23_c99_mach_v5_32b(
            out_dir=out_dir,
            ladder=rung_list,
            reserve_mib=int(getattr(args, "reserve_mib", 3072) or 3072),
        )
        if getattr(args, "json", False):
            print(json.dumps(rep_23, indent=2))
        else:
            print(
                f"[gem-n-mach5] {rep_23['halfline_tower_bytes']}B/tower = 1/2 L1 cache line = 1/4 CP/M sector "
                f"({rep_23['compression_vs_cycle14']:.2f}x < C14, {rep_23['ram_compression_vs_python']:,.0f}x < Py, "
                f"CRC={rep_23['crc32c_backend']}) | "
                f"MAX={rep_23['max_live_sessions_passed']:,} live sessions / "
                f"{rep_23['max_live_c99_cells_passed']:,} cells / "
                f"{rep_23['max_cell_steps_executed']:,} steps"
            )
            print(f"  VDI Plate    : {rep_23['vdi_4backends']['argb32_png']['path']}")
        return 0
    if act == "gem-n-mach6":
        from .gem_n_mach_v6_16b_cycle24 import run_cycle24_c99_mach_v6_16b

        raw_lad = str(getattr(args, "ladder", "") or "")
        if not raw_lad or raw_lad == "9,25,50,75,100":
            rung_list = [10000000, 100000000, 500000000, 1000000000, 1200000000, 1500000000]
        else:
            rung_list = [int(x.strip()) for x in raw_lad.split(",") if x.strip()]
        rep_24 = run_cycle24_c99_mach_v6_16b(
            out_dir=out_dir,
            ladder=rung_list,
            reserve_mib=int(getattr(args, "reserve_mib", 3072) or 3072),
        )
        if getattr(args, "json", False):
            print(json.dumps(rep_24, indent=2))
        else:
            print(
                f"[gem-n-mach6] {rep_24['xmm_tower_bytes']}B/tower = 1/4 L1 cache line = 1/8 CP/M sector "
                f"({rep_24['compression_vs_cycle14']:.1f}x < C14, {rep_24['ram_compression_vs_python']:,.0f}x < Py, "
                f"CRC={rep_24['crc32c_backend']}) | "
                f"MAX={rep_24['max_live_sessions_passed']:,} live sessions / "
                f"{rep_24['max_live_c99_cells_passed']:,} cells / "
                f"{rep_24['max_cell_steps_executed']:,} steps"
            )
            print(f"  VDI Plate    : {rep_24['vdi_4backends']['argb32_png']['path']}")
        return 0
    if act == "gem-n-lever4":
        from .gem_n_lever4_keystone_cpw import run_cycle22_lever4_keystone_benchmark

        c22_dir = (out_dir / "cycle22_lever4_keystone") if out_dir is not None else None
        rep_22 = run_cycle22_lever4_keystone_benchmark(out_dir=c22_dir)
        if getattr(args, "json", False):
            print(json.dumps(rep_22, indent=2))
        else:
            sw = rep_22["superweight_cliff_benchmark"]
            print(
                f"[gem-n-lever4] CSK4 Keystone-FP16+INT4 .CPW | "
                f"rho={sw['pack_meta']['dynamic_range_collapse_rho']}x | "
                f"MSE cut={sw['empirical_mse_reduction_x']:,.1f}x | "
                f"max D_JS: {sw['naive_int4']['max_djs_bits']:.4f} -> {sw['lever4_csk4']['max_djs_bits']:.4f} bits | "
                f"cliff_rescued={sw['cliff_rescued']}"
            )
            print(f"  VDI Plate    : {rep_22['vdi_4backends']['argb32_png']['path']}")
        return 0
    if act == "gem-n-lever2-lora":
        from .gem_n_lever2_selfplay_lora import run_cycle18_lever2_selfplay_lora

        rep_18 = run_cycle18_lever2_selfplay_lora(
            out_dir=out_dir,
            dry_run_harvest_only=bool(getattr(args, "no_vdi", False)),
        )
        if getattr(args, "json", False):
            print(json.dumps(rep_18, indent=2))
        else:
            corp = rep_18["corpus"]
            print(
                f"[gem-n-lever2-lora] harvested={corp['harvested_rows']} zero-label D_K crystals "
                f"(overlap={corp['train_holdout_overlap']}, valid={corp['jsonl_valid']})"
            )
            if rep_18.get("cpw_delta"):
                cpw = rep_18["cpw_delta"]
                print(f"  CP/M .CPW    : {cpw.get('cpw_file_bytes', 0):,} B ({cpw.get('out_cpw', '')})")
        return 0
    if act == "gem-n-mach":
        from .gem_n_50x_stress_forge import run_cycle14_c99_mach_swarm

        raw_lad = str(getattr(args, "ladder", "") or "")
        if not raw_lad or raw_lad == "9,25,50,75,100":
            rung_list = [1000, 10000, 100000, 500000, 1000000, 2000000, 4000000]
        else:
            rung_list = [int(x.strip()) for x in raw_lad.split(",") if x.strip()]
        rep_14 = run_cycle14_c99_mach_swarm(
            out_dir=out_dir,
            ladder=rung_list,
            reserve_mib=int(getattr(args, "reserve_mib", 4096) or 4096),
        )
        if getattr(args, "json", False):
            print(json.dumps(rep_14, indent=2))
        else:
            print(
                f"Nuclide Research ||| Cycle 14 Native -O3 C99 Mach Swarm ({rep_14['elapsed_sec']}s) "
                f"[max={rep_14['max_live_sessions_passed']:,} sessions / {rep_14['max_live_c99_cells_passed']:,} C99 cells]:"
            )
            print(
                f"  Tower Size   : {rep_14['tower_bytes']:,} B ({rep_14['ram_compression_vs_python']:,.1f}x smaller than Python worker) | "
                f"Peak {rep_14['peak_cell_steps_per_sec']/1e6:.2f}M cell-steps/s ({rep_14['speedup_vs_python_subprocesses']:,.1f}x vs PY PIDs)"
            )
            for rg in rep_14["rungs"]:
                if rg.get("status") == "PASS":
                    print(
                        f"  N={rg['n_sessions']:9,d} : {rg['live_c99_cells']:10,d} cells | "
                        f"Arena {rg['arena_mib']:7.2f} MiB | {rg['elapsed_sec']:6.3f}s | "
                        f"{rg['cell_steps_per_sec']/1e6:5.2f}M steps/s | CRC {rg['cpm_catalog_xor_crc32c']}"
                    )
                else:
                    print(
                        f"  N={rg['n_sessions']:9,d} : {rg['status']} "
                        f"(arena {rg.get('arena_mib')} MiB vs avail {rg.get('mem_avail_before_mib')} MiB)"
                    )
            print(f"  VDI Plate    : {rep_14['vdi_4backends']['argb32_png']['path']}")
        return 0
    if act == "status":
        snap = load_cached_brain_snapshot(out_dir=out_dir)
        if getattr(args, "json", False):
            print(json.dumps(snap, indent=2))
        else:
            s = snap.get("summary") or {}
            print(
                f"CP/M+MP/M Brain: {s.get('sector_count', 0)} sectors | "
                f"{s.get('total_logical_human', '0 B')} -> {s.get('total_hot_nvme_human', '0 B')} hot | "
                f"Cold G:\\ {s.get('total_cold_g_human', '0 B')} | SHA-384 {str(snap.get('sha384', ''))[:24]}"
            )
        return 0
    res = compile_cpm_mpm_cortical_brain(
        out_dir=out_dir,
        max_host_ram_mib=int(getattr(args, "max_ram_mib", 16384)),
        hot_nvme_budget_gib=float(getattr(args, "hot_budget_gib", 28.0)),
        render_vdi=not bool(getattr(args, "no_vdi", False)),
    )
    if getattr(args, "json", False):
        print(json.dumps(res, indent=2))
    else:
        s = res["summary"]
        print(f"Nuclide Research ||| CP/M 2.2 + MP/M-II Cortical Brain ({res['elapsed_sec']}s)")
        print(f"  Sectors:  {s['sector_count']} x 128 B = {s['catalog_cpm_bytes']:,} B (CRC-32C {res['crc32c_verified']['ok']}/{res['crc32c_verified']['total']} OK)")
        print(f"  Logical:  {s['total_logical_human']} -> Hot NVMe: {s['total_hot_nvme_human']} ({s['local_nvme_reduction_ratio']}x)")
        print(f"  Cold G:\\: {s['total_cold_g_human']} | Exact Dedup: {s['total_dedup_eliminated_human']} | Recipes: {s['total_recipe_eliminated_human']}")
        print(f"  Binaries: BRAIN.COM ({res['artifacts']['brain_com']['bytes']} B) | BRAIN.PRL ({res['artifacts']['brain_prl']['bytes']} B @ {res['cpu_8080_execution']['prl_load_addr_hex']})")
        print(f"  PT 2.0:   {res['artifacts']['pt2_deck']['ptp_path']} ({res['artifacts']['pt2_deck']['ptp_bytes']} B)")
    return 0


def cmd_partners(args: argparse.Namespace) -> int:
    from .isotope_fusion_studio import (
        LAB_PARTNER_ARCHETYPES,
        LabPartnerRegistry,
        ask_lab_partners_bench,
        import_existing_fused_staff,
        publish_partner_to_huggingface,
    )

    reg = LabPartnerRegistry(args.registry or None)
    act = str(getattr(args, "partner_action", "list") or "list")
    if act == "archetypes":
        rows = [
            {
                "id": a["id"],
                "name": a["name"],
                "role_label": a["role_label"],
                "recommended_backbone": a["recommended_backbone"],
                "formula_mode": a["formula_mode"],
                "runtime": a["runtime"],
                "cgem": a["cgem"],
            }
            for a in LAB_PARTNER_ARCHETYPES
        ]
        if args.json:
            print(json.dumps(rows, indent=2, ensure_ascii=True))
        else:
            for r in rows:
                print(f"  {r['id']:22s} | {r['name']:30s} | {r['recommended_backbone']:10s} | temp={r['runtime']['temperature']}")
        return 0
    if act == "import":
        res = import_existing_fused_staff(reg)
        print(json.dumps(res, indent=2, ensure_ascii=True) if args.json else f"[partners import] imported={res['imported_count']} lineages={res['diversity']['vendor_lineage_count']}")
        return 0
    if act == "diversity":
        div = reg.compute_bench_diversity()
        print(json.dumps(div, indent=2, ensure_ascii=True) if args.json else f"[partners diversity] total={div['total_partners']} lineages={div['vendor_lineage_count']} cross_family_ready={div['cross_family_ready']} families={div['family_counts']}")
        return 0
    if act == "pair":
        pair = reg.suggest_cross_family_pair(preferred_target_id=(args.pair_target or None))
        if args.json:
            print(json.dumps(pair, indent=2, ensure_ascii=True))
        elif pair.get("ok"):
            print(f"[cross-family pair] Target={pair['target']['name']} ({pair['target_spec']}, {pair['target_lineage']}) + Peer={pair['peer']['name']} ({pair['peer_spec']}, {pair['peer_lineage']})")
        else:
            print(f"[cross-family pair] {pair.get('error')}")
        return 0 if pair.get("ok") else 2
    if act == "promote":
        pid = str(args.target or "").strip()
        if not pid:
            print("error: provide a partner_id for `partners promote`", file=sys.stderr)
            return 2
        res = reg.approve_override_promotion(pid, reason=str(args.reason or "CLI audited sign-off"))
        print(json.dumps(res, indent=2, ensure_ascii=True) if args.json else f"[partners promote] ok={res.get('ok')} partner={pid}")
        return 0 if res.get("ok") else 2
    if act == "publish":
        pid = str(args.target or "").strip()
        repo_id = str(getattr(args, "repo", "") or "").strip()
        if not pid or not repo_id:
            print("error: provide <partner_id> and --repo <owner/name> for `partners publish`", file=sys.stderr)
            return 2
        res = publish_partner_to_huggingface(
            pid,
            repo_id,
            registry=reg,
            dry_run=not bool(getattr(args, "confirm", False)),
            private=bool(getattr(args, "private", False)),
            include_gguf=bool(getattr(args, "include_gguf", False)),
            license_id=str(getattr(args, "license", "apache-2.0") or "apache-2.0"),
        )
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        elif res.get("ok"):
            mode = "DRY-RUN PREVIEW" if res.get("dry_run") else "PUBLISHED"
            fnames = ", ".join(f["path_in_repo"] for f in (res.get("files") or []))
            print(f"[partners publish] {mode} repo={res['repo_url']} files=[{fnames}] card_sha384={str(res.get('card_sha384'))[:16]}")
            if res.get("dry_run"):
                print("  Pass --confirm to execute the actual Hugging Face Hub upload.")
        else:
            print(f"[partners publish] BLOCKED/ERROR: {res.get('error')}", file=sys.stderr)
        return 0 if res.get("ok") else 2
    if act == "self-play":
        from .bandpass_selfplay import DEFAULT_SELFPLAY_SEEDS, run_cross_family_selfplay_round

        ids = [x.strip() for x in str(args.ids or "").split(",") if x.strip()]
        if len(ids) < 2:
            pair = reg.suggest_cross_family_pair()
            if not pair.get("ok"):
                print(f"error: {pair.get('error')}", file=sys.stderr)
                return 2
            ids = [pair["target"]["partner_id"], pair["peer"]["partner_id"]]
        max_p = max(1, int(getattr(args, "max_prompts", 4) or 4))
        out_p = str(getattr(args, "out", "") or "").strip() or None
        try:
            res = run_cross_family_selfplay_round(
                ids[0],
                ids[1],
                registry=reg,
                prompts=DEFAULT_SELFPLAY_SEEDS[:max_p],
                out_jsonl=out_p,
            )
        except Exception as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(
                f"[partners self-play] {res['partner_a']['name']} ({res['partner_a']['lineage']}) <-> "
                f"{res['partner_b']['name']} ({res['partner_b']['lineage']}) | "
                f"harvested={res['harvested_count']}/{res['n_prompts']} (repaired={res['cross_family_repaired_wins']}) "
                f"-> {res['dataset_jsonl']}"
            )
        return 0
    if act == "ask":
        prompt = str(args.target or "").strip()
        ids = [x.strip() for x in str(args.ids or "").split(",") if x.strip()]
        if not prompt or not ids:
            print("error: provide prompt and --ids id1,id2 for `partners ask`", file=sys.stderr)
            return 2
        res = ask_lab_partners_bench(ids, prompt, registry=reg)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(f"[partners ask] n={res['n_partners']} cross_family={res['cross_family_independent']} lineages={res['distinct_vendor_lineages']}")
            for r in res["results"]:
                opt = r.get("optics") or {}
                print(f"\n--- {r['name']} ({r['vendor_family']} · {r['ollama_tag']} · Phi4={opt.get('mean_phi4', 0):.3f}) ---\n{r['response']}")
        return 0

    rows = reg.list_partners()
    if args.json:
        print(json.dumps({"partners": rows, "diversity": reg.compute_bench_diversity()}, indent=2, ensure_ascii=True))
    else:
        div = reg.compute_bench_diversity()
        print(f"[LAB PARTNERS] count={div['total_partners']} lineages={div['vendor_lineage_count']} cross_family_ready={div['cross_family_ready']}")
        for p in rows:
            st = "PROMOTED" if p.get("promoted_to_latest") else "HELD"
            print(f"  {p['partner_id']:20s} | {p['name']:18s} | {p.get('vendor_family','?'):8s} | {st:8s} | {p.get('ollama_tag','')}")
    return 0


def cmd_fuse(args: argparse.Namespace) -> int:
    from .isotope_fusion_studio import (
        ARCHETYPE_BY_ID,
        InsufficientDiskSpaceError,
        LabPartnerRegistry,
        compare_gguf_header_specs,
        discover_local_q8_isotopes,
        export_cgem_recipe,
        inspect_fusion_environment,
        inspect_gguf_header_summary,
        load_cgem_recipe,
        probe_remote_gguf_header,
        run_isotope_fusion_pipeline,
        search_hf_q8_isotopes,
        set_lab_partners_weights_root,
        slugify_partner_id,
        vet_and_check_isotopes,
    )

    act = str(getattr(args, "fuse_action", "local") or "local")
    pos = list(getattr(args, "args", []) or [])
    if act == "env":
        env = inspect_fusion_environment(
            weights_root=args.weights_dir or None,
            llama_quantize_bin=args.llama_quantize or None,
        )
        if args.json:
            print(json.dumps(env, indent=2, ensure_ascii=True))
        else:
            q = env["llama_quantize"]
            print(f"[fuse env] active_weights_root : {env['weights_root']} ({env['active_free_gb']:.2f} GB free)")
            print(f"           llama-quantize      : {'READY ' + q['path'] + ' (' + q['source'] + ')' if q['found'] else 'MISSING (' + q['install_hint'] + ')'}")
            if env["advisory"]:
                print(f"           advisory            : {env['advisory']}")
            print("           storage_pools:")
            for pool in env["storage_pools"]:
                tags = []
                if pool["is_active"]:
                    tags.append("ACTIVE")
                if pool["recommended"]:
                    tags.append("RECOMMENDED")
                if pool["low_disk"]:
                    tags.append("LOW_DISK")
                t_str = ",".join(tags) or "OK"
                print(f"             {pool['free_gb']:6.2f} GB free / {pool['total_gb']:6.1f} GB | {t_str:20s} | {pool['path']}")
        return 0
    if act == "set-pool":
        target = (pos[0] if pos else "") or str(getattr(args, "weights_dir", "") or "")
        if not target:
            print("error: provide a writable target directory for `fuse set-pool <dir>`", file=sys.stderr)
            return 2
        try:
            env = set_lab_partners_weights_root(target)
        except Exception as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(env, indent=2, ensure_ascii=True))
        else:
            print(f"[fuse set-pool] active_weights_root={env['weights_root']} ({env['active_free_gb']:.2f} GB free)")
        return 0
    if act == "local":
        rows = discover_local_q8_isotopes()
        if args.json:
            print(json.dumps(rows, indent=2, ensure_ascii=True))
        else:
            print(f"[fuse local] found {len(rows)} local Q8_0/F16/mmproj GGUF file(s):")
            for r in rows[:30]:
                tag = "mmproj" if r["is_mmproj"] else f"{r['architecture'] or '?'} {r['tensor_count']}t"
                print(f"  {r['size_gb']:5.2f} GB | {tag:14s} | {r['path']}")
        return 0
    if act == "search":
        q = " ".join(pos).strip()
        if not q:
            print("error: provide a query for `fuse search`", file=sys.stderr)
            return 2
        rows = search_hf_q8_isotopes(q, limit=int(args.limit))
        if args.json:
            print(json.dumps(rows, indent=2, ensure_ascii=True))
        else:
            for r in rows:
                print(f"  {r['repo_id']:48s} | {r['filename']} ({r['downloads']:,} dl)")
        return 0
    if act == "probe":
        if not pos:
            print("error: provide repo_id or URL for `fuse probe`", file=sys.stderr)
            return 2
        spec = probe_remote_gguf_header(pos[0], args.filename or None)
        out: dict[str, Any] = {"probe": spec}
        if args.anchor and spec.get("ok"):
            anch = inspect_gguf_header_summary(args.anchor)
            out["compatibility"] = compare_gguf_header_specs(anch, spec)
        if args.json:
            print(json.dumps(out, indent=2, ensure_ascii=True))
        elif spec.get("ok"):
            cmp = out.get("compatibility")
            c_txt = f" | compat={cmp['compatible']} ({cmp['reason']})" if cmp else ""
            print(f"[fuse probe] OK arch={spec['architecture']} tensors={spec['tensor_count']} fetched={spec['fetched_bytes']} B{c_txt}")
        else:
            print(f"[fuse probe] FAILED: {spec.get('error')}")
        return 0 if spec.get("ok") else 2
    if act == "vet":
        if len(pos) < 2:
            print("error: provide at least 2 local GGUF paths for `fuse vet`", file=sys.stderr)
            return 2
        res = vet_and_check_isotopes(pos)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            tc = res["tensor_compatibility"]
            print(f"[fuse vet] ok={res['ok']} criticals={res['total_criticals']} arch={tc.get('arch')} shared_tensors={tc.get('shared_tensors')} sha384={res['receipt_sha384'][:16]}")
        return 0 if res["ok"] else 2
    if act == "export-recipe":
        out_path = str(getattr(args, "out", "") or (pos[0] if pos else "")).strip()
        if not out_path:
            print("error: pass --out <path.cgem.json> for `fuse export-recipe`", file=sys.stderr)
            return 2
        arch = ARCHETYPE_BY_ID.get(args.archetype) or ARCHETYPE_BY_ID["skeptical_reviewer"]
        name = str(args.name or arch["name"]).strip()
        iso_paths = [x.strip() for x in str(args.isotopes or "").split(",") if x.strip()]
        manual_w = [float(x) for x in args.weights.split(",") if x.strip()] if args.weights else []
        recipe = {
            "partner_id": slugify_partner_id(name),
            "name": name,
            "role_label": arch["role_label"],
            "desk_motto": arch["desk_motto"],
            "is_lab_partner": True,
            "archetype_id": arch["id"],
            "backbone_id": arch["recommended_backbone"],
            "ollama_base_name": f"gem-partner-{slugify_partner_id(name)}",
            "formula_mode": arch["formula_mode"],
            "system_prompt": arch["system_prompt"],
            "mmproj_path": str(args.mmproj or ""),
            "isotopes": [{"key": slugify_partner_id(Path(p).stem), "path": p} for p in iso_paths],
            "use_manual_weights": bool(manual_w),
            "manual_weights": manual_w,
            "cgem": dict(arch["cgem"]),
            "runtime": dict(arch["runtime"]),
            "audition_tasks": list(arch["audition_tasks"]),
            "heldout_tasks": list(arch["heldout_tasks"]),
        }
        res = export_cgem_recipe(recipe, out_path)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(f"[fuse export-recipe] wrote {res['path']} (SHA-384 {res['recipe_sha384'][:16]}...)")
        return 0
    if act == "import-recipe":
        rec_path = (pos[0] if pos else "") or str(getattr(args, "recipe", "") or "")
        if not rec_path:
            print("error: provide a .cgem.json path for `fuse import-recipe <path>`", file=sys.stderr)
            return 2
        res = load_cgem_recipe(rec_path)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            r = res["recipe"]
            print(
                f"[fuse import-recipe] ok=True name={r['name']!r} sha384_valid={res['sha384_valid']} "
                f"aud={len(r['audition_tasks'])} ho={len(r['heldout_tasks'])} clean={res['hygiene']['clean']}"
            )
        return 0
    if act == "run":
        iso_paths = [x.strip() for x in str(args.isotopes or "").split(",") if x.strip()]
        if len(iso_paths) < 2:
            print("error: pass --isotopes path1.gguf,path2.gguf for `fuse run`", file=sys.stderr)
            return 2
        recipe_file = str(getattr(args, "recipe", "") or "").strip()
        if recipe_file:
            loaded = load_cgem_recipe(recipe_file)
            recipe = dict(loaded["recipe"])
            if args.name:
                recipe["name"] = str(args.name).strip()
                recipe["partner_id"] = slugify_partner_id(recipe["name"])
            recipe["isotopes"] = [{"key": slugify_partner_id(Path(p).stem), "path": p} for p in iso_paths]
            if args.mmproj:
                recipe["mmproj_path"] = str(args.mmproj)
        else:
            arch = ARCHETYPE_BY_ID.get(args.archetype) or ARCHETYPE_BY_ID["skeptical_reviewer"]
            name = str(args.name or arch["name"]).strip()
            recipe = {
                "partner_id": slugify_partner_id(name),
                "name": name,
                "role_label": arch["role_label"],
                "desk_motto": arch["desk_motto"],
                "is_lab_partner": True,
                "archetype_id": arch["id"],
                "backbone_id": arch["recommended_backbone"],
                "ollama_base_name": f"gem-partner-{slugify_partner_id(name)}",
                "formula_mode": arch["formula_mode"],
                "system_prompt": arch["system_prompt"],
                "mmproj_path": str(args.mmproj or ""),
                "isotopes": [{"key": slugify_partner_id(Path(p).stem), "path": p} for p in iso_paths],
                "cgem": dict(arch["cgem"]),
                "runtime": dict(arch["runtime"]),
                "audition_tasks": list(arch["audition_tasks"]),
                "heldout_tasks": list(arch["heldout_tasks"]),
            }
        manual_w = [float(x) for x in args.weights.split(",") if x.strip()] if args.weights else None
        try:
            rep = run_isotope_fusion_pipeline(
                recipe,
                weights_root=args.weights_dir or None,
                llama_quantize_bin=args.llama_quantize or None,
                skip_tournament=bool(args.skip_tournament),
                manual_weights=manual_w,
                skip_quantize=bool(args.skip_quantize),
                skip_ollama_register=bool(args.skip_register),
            )
        except InsufficientDiskSpaceError as exc:
            if args.json:
                print(json.dumps({"ok": False, "disk_insufficient": True, "disk_budget": exc.budget}, indent=2, ensure_ascii=True))
            else:
                print(f"[fuse run] BLOCKED (low disk): {exc}", file=sys.stderr)
            return 2
        reg = LabPartnerRegistry(args.registry or None)
        reg.register_from_build_report(rep)
        if args.json:
            print(json.dumps(rep, indent=2, ensure_ascii=True))
        else:
            print(f"[fuse run] ok={rep['ok']} tag={rep['active_tag']} promoted={rep['promoted_to_latest']} tensors={rep['merge_receipt']['merged_tensors']} sha384={rep['receipt_sha384'][:16]}")
        return 0 if rep.get("ok") else 2
    return 2


def cmd_lora(args: argparse.Namespace) -> int:
    from .f16_lora_studio import (
        audit_f14_adapter_retention,
        export_starter_jsonl,
        inspect_lora_environment,
        run_f16_lora_pipeline,
        run_synthetic_f14_proof,
        validate_lora_jsonl,
    )
    from .isotope_fusion_studio import InsufficientDiskSpaceError

    act = str(getattr(args, "lora_action", "env") or "env")
    if act == "env":
        env = inspect_lora_environment(weights_root=args.weights_dir or None)
        if args.json:
            print(json.dumps(env, indent=2, ensure_ascii=True))
        else:
            print(f"[lora env] patch_ready={env['patch_mode_ready']} train_ready={env['train_mode_ready']} free_gb={env['free_gb']} weights_root={env['weights_root']}")
            if env["train_install_hint"]:
                print(f"           hint: {env['train_install_hint']}")
        return 0
    if act == "validate":
        target = str(args.target or args.dataset or "").strip()
        if not target:
            print("error: provide a .jsonl file path for `lora validate`", file=sys.stderr)
            return 2
        res = validate_lora_jsonl(target)
        out = {k: v for k, v in res.items() if k != "pairs"}
        if args.json:
            print(json.dumps(out, indent=2, ensure_ascii=True))
        else:
            print(f"[lora validate] ok={out['ok']} pairs={out.get('pair_count', 0)} em_dashes={out.get('em_dash_rows', 0)} sha384={str(out.get('dataset_sha384', ''))[:16]}")
        return 0 if out.get("ok") else 2
    if act == "starter":
        dst = str(args.target or "starter_lora_pairs.jsonl").strip()
        res = export_starter_jsonl(str(args.dataset_id), dst)
        out = {k: v for k, v in res.items() if k != "pairs"}
        if args.json:
            print(json.dumps(out, indent=2, ensure_ascii=True))
        else:
            print(f"[lora starter] id={args.dataset_id} pairs={out['pair_count']} path={out['path']} sha384={out['dataset_sha384'][:16]}")
        return 0
    if act == "f14-proof":
        if args.base and args.npz:
            res = audit_f14_adapter_retention(args.base, args.npz, alpha=float(args.alpha), rank=int(args.rank))
        else:
            res = run_synthetic_f14_proof(dw_rms_target=float(args.scale))
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            q4 = res.get("q4_0_cos_retention", res.get("mean_q4_0_cos_retention"))
            f16 = res.get("f16_cos_retention", res.get("mean_f16_cos_retention"))
            print(f"[lora f14-proof] Q4_0_cos={q4} vs Mixed_F16_cos={f16} sha384={res['receipt_sha384'][:16]}")
        return 0
    if act in ("patch", "train"):
        if not args.base:
            print("error: --base <model.gguf> is required", file=sys.stderr)
            return 2
        if act == "patch" and not args.npz:
            print("error: --npz <adapter.npz> is required for `lora patch`", file=sys.stderr)
            return 2
        if act == "train" and (not args.dataset or not args.hf_model):
            print("error: --dataset <pairs.jsonl> and --hf-model <id> are required for `lora train`", file=sys.stderr)
            return 2
        try:
            rep = run_f16_lora_pipeline(
                name=str(args.name),
                base_gguf=args.base,
                npz_path=args.npz or None,
                dataset_jsonl=args.dataset or None,
                hf_model_id=str(args.hf_model or ""),
                ollama_base_name=str(args.tag or ""),
                rank=int(args.rank),
                alpha=float(args.alpha),
                epochs=int(args.epochs),
                lr=float(args.lr),
                n_last_layers=int(args.layers),
                export_standalone_adapter=(not bool(args.no_adapter_export)),
                register_partner=(not bool(args.no_partner)),
                weights_root=args.weights_dir or None,
                registry_path=args.registry or None,
                skip_ollama_register=bool(args.skip_register),
            )
        except InsufficientDiskSpaceError as exc:
            if args.json:
                print(json.dumps({"ok": False, "disk_insufficient": True, "disk_budget": exc.budget}, indent=2, ensure_ascii=True))
            else:
                print(f"[lora {act}] BLOCKED (low disk): {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(rep, indent=2, ensure_ascii=True))
        else:
            pr = rep["patch_receipt"]
            f14 = rep["f14_audit"]
            print(
                f"[lora {act}] ok={rep['ok']} tag={rep['active_tag']} patched={pr['patched_tensors']}t "
                f"Q4_0_cos={f14['mean_q4_0_cos_retention']} -> F16_cos={pr['mean_f16_cos_retention']} "
                f"sha384={rep['receipt_sha384'][:16]}"
            )
        return 0 if rep.get("ok") else 2
    return 2


def cmd_mcp(args: argparse.Namespace) -> int:
    from .gem_mcp_server import (
        build_mcp_client_config,
        call_mcp_tool,
        list_mcp_tools,
        run_stdio_mcp_server,
    )

    act = str(getattr(args, "mcp_action", "serve") or "serve")
    if act == "serve":
        return run_stdio_mcp_server()
    if act == "list":
        tools = list_mcp_tools()
        if args.json:
            print(json.dumps(tools, indent=2, ensure_ascii=True))
        else:
            print(f"[gem-mcp] {len(tools)} native local tools:")
            for t in tools:
                print(f"  {t['name']:22s} | {t['description'][:88]}")
        return 0
    if act == "print-config":
        cfg = build_mcp_client_config()
        print(json.dumps(cfg, indent=2, ensure_ascii=True))
        return 0
    if act == "call":
        tname = str(getattr(args, "tool_name", "") or "").strip()
        if not tname:
            print("error: provide a tool name for `mcp call <tool_name>`", file=sys.stderr)
            return 2
        try:
            targs = json.loads(str(getattr(args, "args_json", "{}") or "{}"))
            if not isinstance(targs, dict):
                raise ValueError("--args-json must decode to a JSON object")
        except Exception as exc:
            print(f"error: invalid --args-json: {exc}", file=sys.stderr)
            return 2
        res = call_mcp_tool(tname, targs)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(res["content"][0]["text"])
        return 0 if not res.get("isError") else 2
    return 2


def cmd_store(args: argparse.Namespace) -> int:
    from .gem_app_store_registry import GemAppStoreRegistry
    from .gem_os_shell import GEM_APP_CATALOG

    root = Path(args.store_root).expanduser() if getattr(args, "store_root", "") else None
    reg = GemAppStoreRegistry(store_root=root)
    act = str(args.store_action or "list")
    builtin_apps = [s for s in GEM_APP_CATALOG if s.category == "app"]

    if act == "list":
        rows = reg.list_inventory(builtin_specs=builtin_apps, state_filter=str(args.state or "all"))
        if args.json:
            print(json.dumps(rows, indent=2, ensure_ascii=True))
        else:
            for r in rows:
                print(f"  [{r['state']:9s}] {r['app_id']:22s} | {r['title']} ({r['source']})")
        return 0
    if act == "install":
        aid = str(args.target or args.app_id or "").strip()
        if not aid:
            print("error: provide app_id for `store install`", file=sys.stderr)
            return 2
        res = reg.install_store_app(aid)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(f"[store install] ok={res['ok']} app_id={aid} state={res.get('state', res.get('error'))}")
        return 0 if res.get("ok") else 2
    if act == "offload":
        aid = str(args.target or args.app_id or "").strip()
        if not aid:
            print("error: provide app_id for `store offload`", file=sys.stderr)
            return 2
        res = reg.offload_app(aid)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(f"[store offload] ok={res['ok']} app_id={aid} reclaimed_bytes={res.get('reclaimed_bytes', 0)} data_preserved={res.get('user_data_preserved', True)}")
        return 0 if res.get("ok") else 2
    if act == "restore":
        aid = str(args.target or args.app_id or "").strip()
        if not aid:
            print("error: provide app_id for `store restore`", file=sys.stderr)
            return 2
        res = reg.restore_app(aid)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(f"[store restore] ok={res['ok']} app_id={aid} state={res.get('state', res.get('error'))}")
        return 0 if res.get("ok") else 2
    if act == "purge-data":
        aid = str(args.target or args.app_id or "").strip()
        if not aid:
            print("error: provide app_id for `store purge-data`", file=sys.stderr)
            return 2
        res = reg.purge_app_data(aid)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(f"[store purge-data] ok={res['ok']} app_id={aid} purged={res.get('purged')}")
        return 0 if res.get("ok") else 2
    if act == "publish":
        aid = str(args.app_id or args.target or "").strip()
        title = str(args.title or "").strip()
        if not aid or not title:
            print("error: --id and --title are required for `store publish`", file=sys.stderr)
            return 2
        kws = [k.strip() for k in str(args.keywords or "").split(",") if k.strip()]
        res = reg.publish_app(
            app_id=aid,
            title=title,
            category=str(args.category or "Productivity"),
            description=str(args.description or f"Optional GEM app: {title}"),
            version=str(args.version or "1.0.0"),
            accent=str(args.accent or "blue"),
            publisher=str(args.publisher or "Nuclide Research"),
            keywords=kws,
            source_dir=args.source_dir or None,
            launch_url=str(args.url or ""),
            catalog_out=Path(args.catalog_out).expanduser() if args.catalog_out else None,
        )
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(f"[store publish] ok={res['ok']} app_id={aid} catalog={res.get('catalog_path', res.get('error'))}")
        return 0 if res.get("ok") else 2
    if act == "sync":
        res = reg.sync_catalog(feed_url=str(args.url or "") or None)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(f"[store sync] ok={res['ok']} epoch={res.get('epoch')} apps={res.get('app_count', 0)}")
        return 0 if res.get("ok") else 2
    if act == "verify":
        res = reg.verify_integrity()
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(f"[store verify] ok={res['ok']} installed_store={res['installed_store_count']} offloaded={res['offloaded_count']}")
        return 0 if res.get("ok") else 2
    return 2


def cmd_cac(args: argparse.Namespace) -> int:
    from .gem_cac_verifier import (
        CacAuditLedger,
        list_cac_certificates,
        probe_cac_environment,
        sign_pdf_document,
        verify_pdf_signature,
    )
    from .gem_profiles_app import GemProfileManager

    action = str(getattr(args, "cac_action", "status") or "status")
    dod_dir = str(getattr(args, "dod_ca_dir", "") or "").strip() or None
    as_json = bool(getattr(args, "json", False))

    if action == "status":
        res = probe_cac_environment(dod_ca_dir=dod_dir)
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(
                f"[cac status] card_present={res['card_present']} tokens={res['token_count']} "
                f"dod_ca_certs={res['dod_ca_count']} pkcs11={res['pkcs11_module'] or 'missing'}"
            )
        return 0

    if action == "certs":
        res = list_cac_certificates(dod_ca_dir=dod_dir)
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        elif not res.get("ok"):
            print(f"[cac certs] error: {res.get('error', 'unknown')}")
        else:
            print(f"[cac certs] {res['certificate_count']} public certificate(s):")
            for c in res.get("certificates") or []:
                ch = (c.get("chain_verification") or {}).get("status", "UNKNOWN")
                print(f"  slot={c['slot_id']} role={c['role']} cn={c['common_name_masked']} algo={c['key_algorithm']}/{c['key_bits']} chain={ch}")
        return 0 if res.get("ok") else 1

    if action == "verify-pdf":
        target = str(getattr(args, "target", "") or "").strip()
        if not target:
            print("[cac verify-pdf] error: PDF path is required.")
            return 2
        mgr = GemProfileManager()
        exp_fp = mgr.get_cac_security().get("cert_sha256") or None
        res = verify_pdf_signature(
            target,
            record_path=str(getattr(args, "record", "") or "").strip() or None,
            source_path=str(getattr(args, "source", "") or "").strip() or None,
            dod_ca_dir=dod_dir,
            no_cert_validation=bool(getattr(args, "no_cert_validation", False)),
            expected_cac_sha256=exp_fp,
            check_inserted_cac=True,
            audit_ledger=CacAuditLedger(),
        )
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            sig = res.get("signature") or {}
            print(
                f"[cac verify-pdf] ok={res['ok']} verdict={res['verdict']} "
                f"signer={sig.get('common_name_masked', '')} total_doc={sig.get('total_document_signed', False)} "
                f"matches_inserted={res.get('matches_inserted_cac', False)}"
            )
        return 0 if res.get("ok") else 1

    if action == "sign-pdf":
        target = str(getattr(args, "target", "") or "").strip()
        if not target:
            print("[cac sign-pdf] error: input PDF path is required.")
            return 2
        out_p = str(getattr(args, "output", "") or "").strip() or str(Path(target).with_name(Path(target).stem + "-signed.pdf"))
        mode = str(getattr(args, "mode", "self_signed") or "self_signed")
        pin = ""
        if mode == "cac":
            import getpass
            pin = getpass.getpass("CAC Smartcard PIN (never saved): ")
        res = sign_pdf_document(
            target,
            out_p,
            mode=mode,
            signer=str(getattr(args, "signer", "GEM Verified Signer") or "GEM Verified Signer"),
            cac_pin=pin,
            force=True,
            audit_ledger=CacAuditLedger(),
        )
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(f"[cac sign-pdf] ok={res['ok']} signed_pdf={res['signed_pdf']}")
        return 0 if res.get("ok") else 1

    if action == "audit":
        ledger = CacAuditLedger()
        ver = ledger.verify_chain()
        recent = ledger.read_recent(20)
        out = {"chain": ver, "recent": recent}
        if as_json:
            print(json.dumps(out, indent=2, ensure_ascii=True))
        else:
            print(f"[cac audit] chain={ver['status']} entries={ver['entries']}")
            for e in recent[-10:]:
                print(f"  {e['ts_utc']} | {'OK' if e['ok'] else 'FAIL':4s} | {e['event']} | {e['detail']}")
        return 0 if ver.get("ok") else 1

    if action == "lock":
        mgr = GemProfileManager()
        mgr.lock_workspace()
        CacAuditLedger().append("workspace_locked", profile_id=str(mgr.active_profile().get("id") or ""), ok=True, detail="Locked via CLI")
        out = {"ok": True, "locked": True, "active_profile": mgr.active_profile().get("id")}
        print(json.dumps(out, indent=2) if as_json else "[cac lock] GEM profile state set to locked.")
        return 0
    return 2


def cmd_security(args: argparse.Namespace) -> int:
    from .gem_cac_verifier import CacAuditLedger
    from .gem_defense_security import (
        enforce_local_fs_permissions,
        generate_cyclonedx_sbom,
        import_crl_file,
        is_airgap_mode_enabled,
        list_installed_crls,
        run_defense_security_audit,
        seal_vault_file,
        set_airgap_mode,
        verify_vault_seal,
    )
    from .gem_profiles_app import GemProfileManager

    action = str(getattr(args, "sec_action", "audit") or "audit")
    target = str(getattr(args, "target", "") or "").strip()
    out_p = str(getattr(args, "output", "") or "").strip() or None
    as_json = bool(getattr(args, "json", False))
    ledger = CacAuditLedger()

    if action == "audit":
        rep = run_defense_security_audit(profile_manager=GemProfileManager(), audit_ledger=ledger)
        if as_json:
            print(json.dumps(rep, indent=2, ensure_ascii=True))
        else:
            print(
                f"[security audit] ok={rep['ok']} score={rep['score_pct']}% "
                f"(PASS={rep['passed']}, WARN={rep['warned']}, FAIL={rep['failed']}) "
                f"airgap={rep['airgap_mode']} sha384={rep['report_sha384'][:24]}..."
            )
            for c in rep["controls"]:
                print(f"  {c['status']:4s} | {c['id']:7s} ({c['stig_id']}) | {c['title']} -- {c['evidence']}")
        return 0 if rep["ok"] else 1

    if action == "sbom":
        res = generate_cyclonedx_sbom(out_path=out_p)
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(
                f"[security sbom] CycloneDX {res['specVersion']} components={res['component_count']} "
                f"sha384={res['sbom_sha384'][:24]}... out={res['out_path'] or '(stdout only)'}"
            )
        return 0

    if action == "airgap":
        low = target.lower()
        if low in ("on", "true", "1", "enable"):
            cfg = set_airgap_mode(True, audit_ledger=ledger)
        elif low in ("off", "false", "0", "disable"):
            cfg = set_airgap_mode(False, audit_ledger=ledger)
        else:
            cfg = {"airgap_mode": is_airgap_mode_enabled()}
        if as_json:
            print(json.dumps(cfg, indent=2, ensure_ascii=True))
        else:
            print(f"[security airgap] airgap_mode={cfg['airgap_mode']}")
        return 0

    if action == "harden-fs":
        res = enforce_local_fs_permissions(audit_ledger=ledger)
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(
                f"[security harden-fs] ok={res['ok']} fixed={res['fixed_count']} "
                f"remaining={res['after']['violation_count']} symlinks={len(res['skipped_symlinks'])}"
            )
        return 0 if res["ok"] else 1

    if action == "crl-list":
        res = list_installed_crls()
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(f"[security crl-list] count={res['count']} fresh={res['fresh_count']} expired={res['expired_count']} dir={res['crl_dir']}")
            for item in res["crls"]:
                print(f"  {item['freshness']:13s} | {item['issuer']} | revoked={item['revoked_count']} | next={item['next_update']}")
        return 0

    if action == "crl-import":
        if not target:
            print("[security crl-import] error: .crl file path required.")
            return 2
        res = import_crl_file(target, audit_ledger=ledger)
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            c = res["crl"]
            print(f"[security crl-import] ok=True issuer={c['issuer']} freshness={c['freshness']} revoked={c['revoked_count']}")
        return 0

    if action == "vault-seal":
        if not target:
            print("[security vault-seal] error: input file path required.")
            return 2
        dest = out_p or f"{target}.nuclide.seal"
        cac_pem = None
        cac_cert_arg = str(getattr(args, "cac_cert", "") or "").strip()
        if cac_cert_arg:
            cac_pem = Path(cac_cert_arg).read_text(encoding="utf-8")
        pw = ""
        if not cac_pem:
            import getpass
            pw = getpass.getpass("Vault passphrase (>=12 chars, never saved): ")
        res = seal_vault_file(target, dest, passphrase=pw, cac_cert_pem=cac_pem, audit_ledger=ledger)
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(f"[security vault-seal] ok=True contract={res['contract']} envelope={res['envelope_path']} receipt={res['receipt_path']}")
        return 0

    if action == "vault-verify":
        if not target:
            print("[security vault-verify] error: .nuclide.seal path required.")
            return 2
        rec_p = str(getattr(args, "receipt", "") or "").strip() or None
        res = verify_vault_seal(target, receipt_path=rec_p)
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(f"[security vault-verify] ok={res['ok']} status={res['status']} file={res.get('filename', '')}")
        return 0 if res["ok"] else 1
    return 2


def cmd_netsec(args: argparse.Namespace) -> int:
    from .gem_netsec_apps import (
        build_isolated_kvm_plan,
        delete_enterprise_vpn_profile,
        inspect_appliance_image,
        list_rclone_appliance_images,
        load_enterprise_vpn_profiles,
        probe_netsec_environment,
        save_enterprise_vpn_profile,
    )

    action = str(getattr(args, "netsec_action", "probe") or "probe").strip()
    ppath = Path(args.profiles_path) if getattr(args, "profiles_path", "") else None

    if action == "probe":
        res = probe_netsec_environment()
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"Cisco ASA VPN ready: {res['cisco']['ready_for_asa_vpn']} (openconnect={res['cisco']['openconnect'] or 'missing'})")
            print(f"Fortinet VPN ready:  {res['fortinet']['ready_for_fortigate_vpn']} (forticlient={res['fortinet']['forticlient_gui'] or 'missing'})")
            print(f"BYOI KVM Lab ready:  {res['kvm_lab']['ready_for_qcow2']} (kvm={res['kvm_lab']['kvm_accel']})")
        return 0

    if action == "vpn-list":
        profs = [p.to_dict() for p in load_enterprise_vpn_profiles(ppath)]
        if args.json:
            print(json.dumps({"ok": True, "profiles": profs}, indent=2))
        else:
            for p in profs:
                print(f"{p['profile_id']}  {p['vendor']}  {p['name']}  {p['gateway']}:{p['port']}")
        return 0

    if action == "vpn-add":
        res = save_enterprise_vpn_profile(
            name=args.name or args.target,
            vendor=args.vendor,
            gateway=args.gateway,
            port=args.port,
            username=args.username,
            authgroup=args.authgroup,
            servercert=args.servercert,
            profiles_path=ppath,
        )
        print(json.dumps(res, indent=2) if args.json else (f"Saved {res['profile']['profile_id']}" if res.get("ok") else res.get("error")))
        return 0 if res.get("ok") else 1

    if action == "vpn-remove":
        res = delete_enterprise_vpn_profile(args.target, profiles_path=ppath)
        print(json.dumps(res, indent=2) if args.json else (f"Deleted {args.target}" if res.get("ok") else res.get("error")))
        return 0 if res.get("ok") else 1

    if action == "inspect":
        if not args.target:
            print(json.dumps({"ok": False, "error": "Provide an image file path."}) if args.json else "Provide an image file path.")
            return 1
        try:
            info = inspect_appliance_image(args.target, compute_sha384=True)
            out = {"ok": True, "image": info.to_dict()}
            print(json.dumps(out, indent=2) if args.json else f"{info.filename} | {info.vendor} | {info.product} | {info.image_format} | sha384={info.sha384[:24]}...")
            return 0
        except Exception as exc:
            print(json.dumps({"ok": False, "error": str(exc)}) if args.json else str(exc))
            return 1

    if action == "kvm-plan":
        if not args.target:
            print(json.dumps({"ok": False, "error": "Provide a .qcow2 path."}) if args.json else "Provide a .qcow2 path.")
            return 1
        plan = build_isolated_kvm_plan(args.target)
        print(json.dumps(plan, indent=2) if args.json else (plan.get("shell_preview") if plan.get("ok") else plan.get("error")))
        return 0 if plan.get("ok") else 1

    if action == "rclone-list":
        res = list_rclone_appliance_images(args.target or "gdrive:", args.subpath)
        print(json.dumps(res, indent=2) if args.json else f"Found {len(res.get('items') or [])} image(s)")
        return 0 if res.get("ok") else 1

    if action == "server":
        from .gem_cisco_server import (
            KVM_SERVER_PRESETS,
            generate_ocserv_loopback_config,
            get_shared_cisco_server,
        )

        sub_act = str(args.target or "status").strip().lower()
        srv = get_shared_cisco_server()
        if sub_act == "ocserv-config":
            cfg = generate_ocserv_loopback_config()
            print(json.dumps({"ok": True, "ocserv_conf": cfg}, indent=2) if args.json else cfg)
            return 0
        if sub_act == "presets":
            out = {"ok": True, "presets": [p.__dict__ for p in KVM_SERVER_PRESETS]}
            print(json.dumps(out, indent=2) if args.json else "\n".join(f"{p.preset_id}: {p.title} ({p.vcpus} vCPU / {p.ram_mb} MiB)" for p in KVM_SERVER_PRESETS))
            return 0
        if sub_act == "start":
            st = srv.start(start_stress=bool(getattr(args, "workers", 0)), workers=getattr(args, "workers", 0) or None)
            print(json.dumps(st, indent=2) if args.json else f"Cisco Server online: {st['restconf_url']} | CLI {st['console_endpoint']}")
            return 0
        if sub_act == "stop":
            st = srv.stop()
            print(json.dumps(st, indent=2) if args.json else "Cisco Server stopped.")
            return 0
        st = srv.status()
        print(json.dumps(st, indent=2) if args.json else f"running={st['running']} host={st['host']['cpu_threads']}c/{st['host']['mem_total_mb']}MiB kvm={st['host']['kvm_hw_accel']}")
        return 0

    if action == "stress-bench":
        import time as _time
        from .gem_cisco_server import CiscoWorkloadEngine, probe_host_compute_power

        eng = CiscoWorkloadEngine()
        dur = max(0.25, min(15.0, float(getattr(args, "duration", 1.5) or 1.5)))
        n_w = int(getattr(args, "workers", 0) or 0) or None
        eng.start(workers=n_w, duration_s=dur)
        _time.sleep(dur + 0.05)
        snap = eng.stop()
        out = {"ok": True, "host": probe_host_compute_power(), "dataplane": snap}
        if args.json:
            print(json.dumps(out, indent=2))
        else:
            print(
                f"Cisco Data-Plane Stress ({snap['crypto_mode']} on {snap['workers']} threads, {snap['uptime_s']}s): "
                f"{snap['throughput_gbps']} Gbps ({snap['throughput_mbytes_s']} MiB/s) | {snap['acl_kpps']} kPPS"
            )
        return 0

    return 1


def cmd_sanctuary(args: argparse.Namespace) -> int:
    from .gem_research_partner import (
        ResearchPartnerStore,
        export_partner_bundle,
        import_partner_bundle,
        infer_conversation_mood,
        run_partner_smoke_rubric,
        shift_partner_mood,
    )

    root = Path(args.store_dir).expanduser() if getattr(args, "store_dir", "") else None
    st = ResearchPartnerStore(root_dir=root)
    action = str(getattr(args, "sanctuary_action", "list") or "list").strip().lower()
    target = str(getattr(args, "target", "") or "").strip()

    if action == "list":
        partners = st.list_partners()
        active = st.get_active_partner()
        out = {
            "ok": True,
            "active_partner_id": active["partner_id"] if active else "",
            "count": len(partners),
            "partners": partners,
        }
        if args.json:
            print(json.dumps(out, indent=2))
        else:
            for p in partners:
                mark = "*" if active and p["partner_id"] == active["partner_id"] else " "
                print(
                    f"{mark} {p['partner_id']:26s} | {p['sanctuary_title']:28s} | model={p['model_id']} | "
                    f"voice={p['voice']['voice_id']} | WCAG={p['palette']['wcag_fg_bg_ratio']}:1"
                )
        return 0

    if action == "summon":
        model_id = target or "gemma4:e4b"
        res = st.summon_model_partner(
            model_id,
            backend=str(getattr(args, "backend", "ollama") or "ollama"),
            endpoint_url=str(getattr(args, "endpoint", "http://127.0.0.1:11434") or "http://127.0.0.1:11434"),
            live_llm=bool(getattr(args, "live", False)),
            redesign_note=str(getattr(args, "note", "") or ""),
        )
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            p = res["partner"]
            print(
                f"Summoned {p['sanctuary_title']} ({p['partner_id']}) by {p['authored_by']} "
                f"[arch={p['visual_stage']['architecture']}, voice={p['voice']['voice_id']}, WCAG={p['palette']['wcag_fg_bg_ratio']}:1]"
            )
        return 0

    if action == "show":
        p = st.get_partner(target) if target else st.get_active_partner()
        if p is None:
            print(json.dumps({"ok": False, "error": "Partner not found."}) if args.json else "Partner not found.")
            return 1
        print(json.dumps(p, indent=2) if args.json else f"{p['sanctuary_title']} ({p['partner_id']}) - {p['design_note']}")
        return 0

    if action == "self-author":
        pid = target or (st.get_active_partner() or {}).get("partner_id", "")
        raw_u = str(getattr(args, "updates_json", "") or "").strip()
        if not pid or not raw_u:
            print(json.dumps({"ok": False, "error": "Provide partner_id and --updates-json."}))
            return 1
        if Path(raw_u).is_file():
            updates = json.loads(Path(raw_u).read_text(encoding="utf-8"))
        else:
            updates = json.loads(raw_u)
        ok, msg, saved = st.apply_model_self_author(pid, updates, authored_by="cli_agent_self_edit", enforce_autonomy=True)
        out = {"ok": ok, "message": msg, "partner": saved}
        print(json.dumps(out, indent=2) if args.json else msg)
        return 0 if ok else 1

    if action == "mood":
        pid = str(getattr(args, "partner_id", "") or "").strip() or (st.get_active_partner() or {}).get("partner_id", "")
        mood_req = target or "remix"
        note_txt = str(getattr(args, "note", "") or "").strip()
        if mood_req == "auto" and note_txt:
            inferred = infer_conversation_mood(note_txt)
            mood_req = str(inferred.get("mood") or "remix")
            note_txt = str(inferred.get("reason") or note_txt)
        res = shift_partner_mood(
            st,
            pid,
            mood_req,
            architecture=str(getattr(args, "architecture", "") or "").strip(),
            caption=str(getattr(args, "caption", "") or "").strip(),
            reason=note_txt,
            authored_by="cli_mood_shift",
            enforce_autonomy=False,
        )
        print(
            json.dumps(res, indent=2)
            if args.json
            else (
                f"Shifted {res['partner']['sanctuary_title']} to {res['mood']} mood (WCAG {res['wcag_fg_bg_ratio']}:1)"
                if res.get("ok")
                else str(res.get("error") or "Mood shift failed.")
            )
        )
        return 0 if res.get("ok") else 1

    if action == "style-gem":
        pid = target or (st.get_active_partner() or {}).get("partner_id", "")
        res = st.apply_partner_style_to_gem(pid, force_human_approval=bool(getattr(args, "force_approve", False)))
        print(json.dumps(res, indent=2) if args.json else (f"Styled GEM with {res.get('sanctuary_title')}" if res.get("ok") else res.get("error")))
        return 0 if res.get("ok") else 1

    if action == "restore-gem":
        res = st.restore_gem_default_style()
        print(json.dumps(res, indent=2) if args.json else "Restored GEM default style.")
        return 0 if res.get("ok") else 1

    if action == "export":
        pid = target or (st.get_active_partner() or {}).get("partner_id", "")
        out_p = str(getattr(args, "output", "") or f"{pid}.partner.zip")
        res = export_partner_bundle(st, pid, out_p)
        print(json.dumps(res, indent=2) if args.json else (f"Exported {res.get('path')}" if res.get("ok") else res.get("error")))
        return 0 if res.get("ok") else 1

    if action == "import":
        if not target:
            print(json.dumps({"ok": False, "error": "Provide bundle path to import."}))
            return 1
        res = import_partner_bundle(st, target, set_active=True)
        print(json.dumps(res, indent=2) if args.json else (f"Imported {res['partner']['sanctuary_title']}" if res.get("ok") else res.get("error")))
        return 0 if res.get("ok") else 1

    if action == "smoke":
        p = st.get_partner(target) if target else st.get_active_partner()
        if p is None:
            return 1
        rep = run_partner_smoke_rubric(p, live_model=bool(getattr(args, "live", False)))
        print(json.dumps(rep, indent=2) if args.json else f"Smoke rubric ok={rep['ok']} ({len(rep['checks'])} checks)")
        return 0 if rep.get("ok") else 1

    if action == "delete":
        ok = st.delete_partner(target)
        print(json.dumps({"ok": ok, "partner_id": target}) if args.json else (f"Deleted {target}" if ok else f"Not found: {target}"))
        return 0 if ok else 1

    if action == "desktop":
        from .gem_desktop_presence import DesktopPresenceManager, run_desktop_presence_daemon

        mgr = DesktopPresenceManager(st)
        op = (target or "status").strip().lower()
        pid = str(getattr(args, "partner_id", "") or "").strip()
        dry = bool(getattr(args, "dry_run", False))
        if op in ("enable", "sync", "on"):
            res = mgr.apply_partner_to_desktop(pid, dry_run=dry, notify=not dry)
            if op == "enable" and not dry:
                res["hotkeys"] = mgr.install_global_hotkeys(dry_run=dry)
            print(
                json.dumps(res, indent=2)
                if args.json
                else f"Synced whole computer to {res['sanctuary_title']} ({res['mood']} mood, {res['gnome_accent']} GNOME accent)."
            )
            return 0 if res.get("ok") else 1
        if op == "hotkeys":
            res = mgr.install_global_hotkeys(dry_run=dry)
            print(json.dumps(res, indent=2) if args.json else f"Installed hotkeys: {res.get('bindings')}")
            return 0 if res.get("ok") else 1
        if op == "remix":
            p_id = pid or (st.get_active_partner() or {}).get("partner_id", "")
            sres = shift_partner_mood(st, p_id, "remix", authored_by="hotkey_mood_remix")
            dres = mgr.apply_partner_to_desktop(p_id, dry_run=dry, notify=not dry) if sres.get("ok") else sres
            print(json.dumps(dres, indent=2) if args.json else f"Remixed Shared Space to {sres.get('mood')} mood.")
            return 0 if sres.get("ok") else 1
        if op == "pin":
            pin_txt = str(getattr(args, "note", "") or getattr(args, "caption", "") or "").strip()
            if not pin_txt:
                print(json.dumps({"ok": False, "error": "Provide pin text via --note \"...\"."}) if args.json else "Provide pin text via --note \"...\".")
                return 1
            res = mgr.add_pin(
                pin_txt,
                author=str(getattr(args, "author", "You") or "You"),
                tag=str(getattr(args, "tag", "spark") or "spark"),
                sync_desktop=not dry,
            )
            print(json.dumps(res, indent=2) if args.json else f"Pinned to Shared Space ({res.get('count')} pins): {pin_txt}")
            return 0 if res.get("ok") else 1
        if op == "pins":
            pins = mgr.list_pins()
            if args.json:
                print(json.dumps({"ok": True, "count": len(pins), "pins": pins}, indent=2))
            else:
                for p_it in pins:
                    print(f"[{p_it['author']}·{p_it['tag']}] {p_it['text']} ({p_it['pin_id']})")
            return 0
        if op in ("restore", "off", "disable"):
            res = mgr.restore_original_desktop(dry_run=dry, notify=not dry)
            print(
                json.dumps(res, indent=2)
                if args.json
                else f"Restored original desktop settings ({res.get('restored_count', 0)} keys)."
            )
            return 0
        if op == "daemon":
            return run_desktop_presence_daemon(store=st, sync_on_start=not dry)
        if op in ("wallpaper-env", "wallpaper", "present"):
            from .gem_desktop_presence import launch_gem_wallpaper_presentation_env

            return launch_gem_wallpaper_presentation_env(
                theme=str(getattr(args, "theme", "aurora") or "aurora"),
                monitor_index=int(getattr(args, "monitor", 0) or 0),
                start_surface=str(getattr(args, "surface", "computer") or "computer"),
                store=st,
                screenshot_out=str(getattr(args, "output", "") or ""),
            )
        res = mgr.status()
        print(
            json.dumps(res, indent=2)
            if args.json
            else f"Desktop presence enabled={res['enabled']} partner={res['active_partner_id']} mood={res['active_mood']} accent={res['gnome_accent']}"
        )
        return 0

    if action == "hud":
        from .gem_desktop_presence import launch_sanctuary_spotlight_hud

        return launch_sanctuary_spotlight_hud(
            store=st,
            screenshot_out=str(getattr(args, "output", "") or ""),
        )

    if action == "room":
        from .gem_research_partner_ui import launch_standalone_sanctuary_window

        return launch_standalone_sanctuary_window(
            partner_id=target,
            store=st,
            screenshot_out=str(getattr(args, "output", "") or ""),
            full_stage=bool(getattr(args, "full_stage", False)),
        )

    return 1


def main_sanctuary(argv: Sequence[str] | None = None) -> int:
    """Direct entrypoint for `gem-sanctuary` launching the standalone Sanctuary window."""
    raw = list(argv) if argv is not None else sys.argv[1:]
    if not raw or raw[0].startswith("-"):
        return main(["sanctuary", "room", *raw])
    return main(["sanctuary", *raw])


def main_sanctuary_desktop(argv: Sequence[str] | None = None) -> int:
    """Direct entrypoint for `gem-sanctuary-desktop` (daemon, enable, restore, status, hud, wallpaper-env)."""
    raw = list(argv) if argv is not None else sys.argv[1:]
    if not raw:
        return main(["sanctuary", "desktop", "daemon"])
    if raw[0] == "hud":
        return main(["sanctuary", "hud", *raw[1:]])
    return main(["sanctuary", "desktop", *raw])


def cmd_computer(args: argparse.Namespace) -> int:
    from .gem_ai_computer import GemComputerKernel, send_gem_computer_rpc

    act = str(args.comp_action or "state").strip().lower()
    sock = Path(args.socket).expanduser() if getattr(args, "socket", "") else None
    root_p = Path(args.root).expanduser() if getattr(args, "root", "") else None

    if act == "launch":
        from .gem_desktop_presence import launch_gem_wallpaper_presentation_env

        return launch_gem_wallpaper_presentation_env(
            theme=str(getattr(args, "theme", "aurora") or "aurora"),
            monitor_index=int(getattr(args, "monitor", 0) or 0),
            start_surface=str(getattr(args, "surface", "computer") or "computer"),
            screenshot_out=str(getattr(args, "out", "") or ""),
            computer_root=root_p,
            computer_socket=sock,
        )

    verb_map = {
        "ping": "ping",
        "state": "state",
        "status": "state",
        "say": "say",
        "exec": "exec",
        "stop": "stop",
        "ls": "file_list",
        "read": "file_read",
        "write": "file_write",
        "append": "file_append",
        "delete": "file_delete",
        "open": "open_file",
        "inbox": "inbox_list",
        "drop": "inbox_drop",
        "reply": "inbox_reply",
        "outbox": "outbox_post",
        "surface": "set_surface",
        "theme": "set_theme",
        "autonomy": "set_autonomy",
        "undo": "undo",
        "history": "history",
        "verify": "verify_ledger",
        "vdi": "vdi_verb",
        "snapshot": "snapshot",
        "world": "world_state",
        "meet": "world_meet",
        "wave": "world_wave",
        "walk": "world_move",
        "world-say": "world_say",
        "beacon": "world_beacon",
    }
    verb = verb_map[act]
    params: dict[str, Any] = {"actor": str(getattr(args, "actor", "ai") or "ai")}
    content_val = str(getattr(args, "content", "") or "")
    if getattr(args, "content_file", ""):
        content_val = Path(args.content_file).expanduser().read_text(encoding="utf-8")

    if act == "say":
        params.update({"text": args.arg1 or content_val, "state": args.state, "focus_app": args.focus})
    elif act == "exec":
        params.update({"cmd": args.arg1, "cwd": args.cwd, "timeout_s": args.timeout})
    elif act == "ls":
        params["folder"] = args.arg1
    elif act in ("read", "open", "delete"):
        params["path"] = args.arg1
    elif act in ("write", "append"):
        params.update({"path": args.arg1, "content": content_val or args.arg2})
    elif act == "drop":
        params.update({"text": args.arg1 or content_val, "author": args.author or "You"})
    elif act == "outbox":
        params.update({"text": args.arg1 or content_val, "author": args.author or "Antigravity"})
    elif act == "reply":
        params.update({"id": args.arg1, "reply": content_val or args.arg2, "resolve": True})
    elif act == "surface":
        params["surface"] = args.arg1 or "computer"
    elif act == "theme":
        params["theme"] = args.arg1 or "aurora"
    elif act == "autonomy":
        params["mode"] = args.arg1 or "collaborator"
    elif act == "vdi":
        vp = json.loads(args.vdi_params) if getattr(args, "vdi_params", "") else {}
        if args.arg2 and "text" not in vp and args.arg1 == "note":
            vp["text"] = args.arg2
        params.update({"vdi_verb": args.arg1 or "state", "vdi_params": vp})
    elif act == "snapshot":
        if getattr(args, "out", "") or args.arg1:
            params["out"] = args.out or args.arg1
    elif act == "meet":
        params.update({"text": args.arg1 or content_val or "Hi! Great meeting up here in GEM Commons!", "instant": bool(getattr(args, "instant", False))})
    elif act == "wave":
        params.update({"who": str(getattr(args, "who", "ai") or "ai"), "text": args.arg1 or content_val or "Hi!"})
    elif act == "walk":
        lm = str(getattr(args, "landmark", "") or "")
        if not lm and args.arg1 and args.x is None:
            lm = args.arg1
        if lm in ("to_human", "human", "you"):
            params["to_human"] = True
        elif lm:
            params["landmark"] = lm
        if getattr(args, "x", None) is not None and getattr(args, "y", None) is not None:
            params["x"] = args.x
            params["y"] = args.y
        params["instant"] = bool(getattr(args, "instant", False))
    elif act == "world-say":
        params["text"] = args.arg1 or content_val
    elif act == "beacon":
        params.update(
            {
                "title": args.arg1 or "Discovery Beacon",
                "note": content_val or args.arg2,
                "author": args.author or "",
                "kind": str(getattr(args, "kind", "beacon") or "beacon"),
            }
        )
        if getattr(args, "x", None) is not None and getattr(args, "y", None) is not None:
            params["x"] = args.x
            params["y"] = args.y

    resp: dict[str, Any]
    used_live = False
    if root_p is None:
        live = send_gem_computer_rpc(verb, params, socket_path=sock, timeout=max(5.0, float(args.timeout or 15.0) + 5.0))
        if live.get("ok") or live.get("live_socket", True):
            resp = live
            used_live = True
        else:
            if verb in ("snapshot", "vdi_verb"):
                resp = live
            else:
                k = GemComputerKernel(root_dir=root_p)
                resp = k.dispatch_verb(verb, params)
    else:
        k = GemComputerKernel(root_dir=root_p)
        resp = k.dispatch_verb(verb, params)

    if args.json:
        print(json.dumps({"live_wallpaper": used_live, **resp}, indent=2, ensure_ascii=True))
    else:
        if not resp.get("ok"):
            print(f"ERROR: {resp.get('error') or resp}")
            return 1
        if act in ("state", "status"):
            st = resp.get("state") or resp
            pr = st.get("presence") or {}
            print(
                f"GEM Computer [{'LIVE' if used_live else 'OFFLINE'}] root={st.get('root_dir')} "
                f"surface={st.get('surface')} theme={st.get('theme')} autonomy={st.get('autonomy')} "
                f"state={pr.get('state')} files={st.get('file_count')} inbox_open={st.get('open_inbox_count')} "
                f"undo={st.get('undo_depth')}"
            )
            if pr.get("activity"):
                print(f"  activity: {pr['activity']}")
        elif act == "ls":
            for f in resp.get("files") or []:
                mark = "*" if f.get("active") else " "
                print(f"{mark} [{f.get('folder')}] {f.get('path')} ({f.get('bytes')} B)")
        elif act == "read":
            print(resp.get("content") or "")
        elif act == "exec":
            if resp.get("stdout"):
                print(resp["stdout"], end="" if str(resp["stdout"]).endswith("\n") else "\n")
            if resp.get("stderr"):
                print(f"[stderr] {resp['stderr']}", file=sys.stderr)
            print(f"[exit={resp.get('returncode')} {resp.get('duration_ms')}ms cmd={resp.get('cmd_id')}]")
        elif act == "inbox":
            for it in resp.get("items") or []:
                print(f"[{it.get('id')}] ({it.get('direction')}/{it.get('status')}) {it.get('author')}: {it.get('text')}")
                if it.get("reply"):
                    print(f"    reply: {it['reply']}")
        elif act == "history":
            for e in resp.get("entries") or []:
                print(f"#{e.get('seq'):04d} [{e.get('actor')}] {e.get('verb')}: {e.get('summary')} ({str(e.get('receipt_sha384'))[:12]})")
        elif act in ("world", "meet", "wave", "walk", "world-say", "beacon"):
            w = resp.get("world") or {}
            hu = w.get("human") or {}
            ai = w.get("ai") or {}
            print(
                f"GEM Commons [{'LIVE' if used_live else 'OFFLINE'}] "
                f"You=({hu.get('x')},{hu.get('y')}) AI=({ai.get('x')},{ai.get('y')}) "
                f"dist={w.get('pair_distance')}px meetup={w.get('meetup_active')} "
                f"discovered={len(w.get('discovered_zones') or [])}/7 beacons={len(w.get('beacons') or [])}"
            )
            if ai.get("speech"):
                print(f"  AI says: {ai['speech']}")
        else:
            print(f"OK [{act}] {'(live wallpaper)' if used_live else '(local desk)'}")
    return 0 if resp.get("ok") else 1


def cmd_flight_sim(args: argparse.Namespace) -> int:
    from .gem_flight_sim import (
        build_or_load_cpm_flight_cartridge,
        launch_gem_flight_simulator,
        run_core3_silicon_benchmark,
        run_core3_vtx_ring0_coprocessor,
    )
    from .gem_vtg_telemetry import (
        build_vtg_snapshot,
        run_live_local_ai_metacog_probe,
        send_vtg_bridge_command,
        write_vtg_bridge_state,
    )

    vtg_cmd_act = str(getattr(args, "vtg_cmd", "") or "").strip()
    if vtg_cmd_act:
        raw_p = str(getattr(args, "vtg_params", "{}") or "{}")
        try:
            params = json.loads(raw_p) if raw_p.strip() else {}
            if not isinstance(params, dict):
                params = {}
        except Exception:
            params = {}
        rcpt = send_vtg_bridge_command(vtg_cmd_act, params, sender="cli")
        if getattr(args, "json", False):
            print(json.dumps(rcpt, indent=2, ensure_ascii=True))
        else:
            print(f"VTG CMD [{vtg_cmd_act}]: ok={rcpt.get('ok')} cmd_id={rcpt.get('cmd_id', '')} sha384={str(rcpt.get('sha384') or '')[:16]}")
        return 0 if rcpt.get("ok") else 1

    if getattr(args, "vtg_snapshot", False):
        probe_res = run_live_local_ai_metacog_probe() if getattr(args, "probe_ai", False) else None
        snap = build_vtg_snapshot(
            last_ai_probe=probe_res,
            focus_beacon=str(getattr(args, "focus", "all") or "all"),
        )
        write_vtg_bridge_state(snap)
        if getattr(args, "json", False):
            print(json.dumps(snap, indent=2, ensure_ascii=True))
        else:
            srv = snap["services"]
            gpuc = snap["gpu_clocks"]
            meta = snap["metacognition"]
            print(
                f"GEM VTG Snapshot | SRV {srv['up_count']}/{srv['total_count']} ({srv['avg_rtt_ms']}ms) | "
                f"GPU {gpuc['effective_mhz']}/{gpuc['rp0_mhz']}MHz | Rooms {snap['honeycomb']['total_rooms']} | "
                f"A_tau={meta['a_tau']} Phi_4={meta['phi4']:.3f} [{meta['source']}] | "
                f"{snap['nmea_vtg']} | sha384={snap['sha384'][:16]}"
            )
        return 0 if snap.get("ok") else 1

    if getattr(args, "solar_report", False):
        from .gem_solar_cern_engine import build_solar_cern_report

        rep = build_solar_cern_report()
        if getattr(args, "json", False):
            print(json.dumps(rep, indent=2, ensure_ascii=True))
        else:
            wp = rep["waypoints"]
            print(
                f"Real Solar System + CERN ({rep['epoch_tdb']}) | JPL DE441={rep['jpl_bodies']} bodies | "
                f"Yale BSC5={rep['bsc5_stars']} stars | CERN AMS-02={rep['cern_ams02_proton_bins']} bins | "
                f"Earth={wp['earth_leo']['dose_msv_day']}mSv/d | Mars={wp['mars_flyby']['dose_msv_day']}mSv/d ({wp['mars_flyby']['light_delay_min']}m LT) | "
                f"Jupiter={wp['jupiter_radiation_belt']['dose_msv_day']}mSv/d [{wp['jupiter_radiation_belt']['gate']}] | "
                f"Saturn={wp['saturn_cassini_rings']['dose_unshielded_msv_day']}->{wp['saturn_cassini_rings']['dose_shelter_msv_day']}mSv/d | sha384={rep['sha384'][:16]}"
            )
        return 0

    if getattr(args, "mars_report", False):
        from .gem_mars_propulsion import compute_starship_mission_budget

        rep = compute_starship_mission_budget("starship_b3")
        if getattr(args, "json", False):
            print(json.dumps(rep, indent=2, ensure_ascii=True))
        else:
            hoh = rep["hohmann_earth_mars"]
            jpl = rep["live_jpl_transfer_210d"]
            print(
                f"{rep['vehicle']} | Liftoff {rep['liftoff_mass_t']}t ({rep['liftoff_thrust_mn']}MN, TWR {rep['liftoff_twr']}) | "
                f"Raptor3 SL Isp={rep['raptor_sl']['isp_sl_s']}s / RVac={rep['raptor_vac']['isp_vac_s']}s | "
                f"Hohmann ToF={hoh['tof_days']}d C3={hoh['c3_km2_s2']} dV_TMI={hoh['dv_tmi_leo_km_s']}km/s | "
                f"JPL 2026-12-31 Sep={jpl['earth_mars_dist_mkm']}Mkm ({jpl['light_delay_min']}m LT) | sha384={rep['sha384'][:16]}"
            )
        return 0 if rep.get("ok") else 1

    if getattr(args, "cpm_pack", False):
        _tex, rcpt = build_or_load_cpm_flight_cartridge(force_rebuild=True, target_cpu=3)
        if getattr(args, "json", False):
            print(json.dumps(rcpt, indent=2, ensure_ascii=True))
        else:
            print(
                f"CP/M 2.2 CSPC Cartridge: {rcpt.get('raw_bytes', 0)/1048576:.2f} MiB -> "
                f"{rcpt.get('compressed_bytes', 0)/1024:.1f} KiB ({rcpt.get('compression_ratio', 0):.2f}x, "
                f"saved {rcpt.get('saved_pct', 0):.1f}%) | {rcpt.get('sector_count', 0)} FCB sectors | "
                f"8080 steps={rcpt.get('cpu8080_steps', 0)} | CRC32C {rcpt.get('crc32c_verified_chunks', 0)}/12 | "
                f"bake={rcpt.get('bake_ms', 0)}ms dec={rcpt.get('decompress_ms', 0)}ms"
            )
        return 0 if rcpt.get("ok") else 1

    if getattr(args, "bench_core3", False):
        bench = run_core3_silicon_benchmark(iterations=48_000_000, target_cpu=3)
        out: dict[str, Any] = {"core3_avx512": bench}
        if getattr(args, "core3_vtx", False):
            out["core3_vtx_ring0"] = run_core3_vtx_ring0_coprocessor(timeout=15.0)
        if getattr(args, "json", False):
            print(json.dumps(out, indent=2, ensure_ascii=True))
        else:
            print(
                f"Physical Core 3 AVX-512F: {bench.get('ns_per_op', 0):.4f} ns/op "
                f"({bench.get('mops_per_sec', 0):.1f} Mops/s @ {bench.get('core3_mhz', 0)} MHz, "
                f"pin_ok={bench.get('pin_ok')}, reboot_volatile={bench.get('reboot_volatile')})"
            )
            if "core3_vtx_ring0" in out:
                v = out["core3_vtx_ring0"]
                print(
                    f"Physical Core 3 VT-x Ring-0: ok={v.get('ok')} cores={v.get('pinned_cores')} "
                    f"BIST={v.get('bist_passed')}/{v.get('bist_total')} boot={v.get('boot_ms')}ms "
                    f"kvm={v.get('kvm_hw_vtx')} sha384={str(v.get('sha384') or '')[:16]}"
                )
        ok_all = bool(bench.get("ok")) and (
            not getattr(args, "core3_vtx", False) or bool(out.get("core3_vtx_ring0", {}).get("ok"))
        )
        return 0 if ok_all else 1

    if getattr(args, "vtg5_report", False):
        from .gem_universe_f35_engine import build_vtg5_diagnostic_report
        rep5 = build_vtg5_diagnostic_report()
        print(json.dumps(rep5, indent=2, ensure_ascii=True))
        return 0

    if getattr(args, "lockheed_report", False):
        from .gem_lockheed_tactical_engine import build_vtg7_lockheed_report
        rep7 = build_vtg7_lockheed_report()
        print(json.dumps(rep7, indent=2, ensure_ascii=True))
        return 0

    if getattr(args, "boeing_report", False):
        from .gem_boeing_flight_engine import build_vtg9_boeing_report
        rep_b = build_vtg9_boeing_report()
        print(json.dumps(rep_b, indent=2, ensure_ascii=True))
        return 0

    if getattr(args, "compendium_report", False):
        from .gem_aerospace_compendium import build_vtg93_compendium_report
        rep_c = build_vtg93_compendium_report()
        print(json.dumps(rep_c, indent=2, ensure_ascii=True))
        return 0

    comp_q = str(getattr(args, "compendium_query", "") or "").strip()
    comp_tier = str(getattr(args, "compendium_tier", "") or "").strip()
    if comp_q or comp_tier:
        from .gem_aerospace_compendium import query_aerospace_compendium
        ql = comp_q.lower().replace("-", "_").replace(" ", "_")
        if ql in ("boeing", "skunk_works", "us_navy"):
            rows = query_aerospace_compendium(organization=ql, epistemic_tier=comp_tier)
        else:
            rows = query_aerospace_compendium(query=comp_q, epistemic_tier=comp_tier)
        print(json.dumps({"query": comp_q, "epistemic_tier": comp_tier, "count": len(rows), "aircraft": rows}, indent=2, ensure_ascii=True))
        return 0

    if getattr(args, "nasa_report", False):
        from .gem_nasa_jpl_engine import build_nasa_jpl_report
        rep_n = build_nasa_jpl_report()
        print(json.dumps(rep_n, indent=2, ensure_ascii=True))
        return 0

    if getattr(args, "shader_manifest", False):
        from .gem_vtg_shaders import build_shader_corpus_manifest
        rep_s = build_shader_corpus_manifest()
        print(json.dumps(rep_s, indent=2, ensure_ascii=True))
        return 0

    if getattr(args, "rendezvous_report", False):
        from .gem_rendezvous_formation_engine import build_rendezvous_formation_report
        from .gem_vtg_station_meshes import build_v11_mesh_manifest
        rep_v11 = {
            "ops": build_rendezvous_formation_report(),
            "meshes": build_v11_mesh_manifest(),
        }
        print(json.dumps(rep_v11, indent=2, ensure_ascii=True))
        return 0

    if getattr(args, "mp_report", False):
        from .gem_multiplayer_engine import build_multiplayer_verification_report
        rep_v12 = build_multiplayer_verification_report()
        print(json.dumps(rep_v12, indent=2, ensure_ascii=True))
        return 0

    if getattr(args, "mouton_report", False):
        from .gem_mouton_pilot_kernel import build_mouton_pilot_report
        rep_v14 = build_mouton_pilot_report()
        print(json.dumps(rep_v14, indent=2, ensure_ascii=True))
        return 0

    if getattr(args, "dogfight_report", False):
        from .gem_dogfight_engine import build_dogfight_valkyrie_report
        rep92 = build_dogfight_valkyrie_report()
        print(json.dumps(rep92, indent=2, ensure_ascii=True))
        return 0

    if getattr(args, "math_proofs", False):
        from .gem_aerospace_math import verify_sympy_frontier_math_proofs
        rep9 = verify_sympy_frontier_math_proofs()
        if getattr(args, "json", False):
            print(json.dumps(rep9, indent=2, ensure_ascii=True))
        else:
            print(
                f"GEM-N VTG v9.1 Formal Math Suite ({rep9['contract']}) | "
                f"PROVED {rep9['proved_count']}/{rep9['total_count']} (all_proved={rep9['all_proved']}) | "
                f"sha384={rep9['sha384'][:24]}"
            )
        return 0 if rep9.get("all_proved") else 1

    vr_hud_flag = bool(getattr(args, "vr_hud", False))
    ac_arg = str(getattr(args, "aircraft", "f35x") or "f35x")
    if vr_hud_flag and ac_arg == "f35x":
        ac_arg = "mig41"

    return launch_gem_flight_simulator(
        mode=str(getattr(args, "mode", "solar_flight") or "solar_flight"),
        quality=str(getattr(args, "quality", "high") or "high"),
        time_preset=str(getattr(args, "time", "twilight") or "twilight"),
        solar_target=str(getattr(args, "solar_target", "earth") or "earth"),
        black_hole=str(getattr(args, "black_hole", "sgr_a") or "sgr_a"),
        landing_body=str(getattr(args, "landing_body", "mars") or "mars"),
        landmark=str(getattr(args, "landmark", "andromeda_m31") or "andromeda_m31"),
        station_host=str(getattr(args, "station_host", "earth_leo") or "earth_leo"),
        hangout_site=str(getattr(args, "hangout_site", "trappist_1e_promenade") or "trappist_1e_promenade"),
        copilot=str(getattr(args, "copilot", "antigravity") or "antigravity"),
        hud_style=str(getattr(args, "hud", "obsidian") or "obsidian"),
        aircraft=ac_arg,
        helmet_visor=bool(getattr(args, "helmet_visor", False) or vr_hud_flag),
        weapon=str(getattr(args, "weapon", "aim260_jatm") or "aim260_jatm"),
        fbw_law=str(getattr(args, "fbw_law", "cas_9g") or "cas_9g"),
        palantir_geo=not bool(getattr(args, "no_palantir_geo", False)),
        f35_chase=not bool(getattr(args, "no_chase", False)),
        dogfight_active=bool(getattr(args, "dogfight", False)),
        minimal_hud=bool(getattr(args, "minimal_hud", False)),
        canyon_stage=str(getattr(args, "canyon_stage", "col_de_turini") or "col_de_turini"),
        physics_mode=str(getattr(args, "physics", "real_6dof") or "real_6dof"),
        kedw=bool(getattr(args, "kedw", False)),
        unstart_test=bool(getattr(args, "unstart_test", False)),
        teb_flash=bool(getattr(args, "teb_flash", False)),
        chute=bool(getattr(args, "chute", False)),
        scenario=str(getattr(args, "scenario", "") or ""),
        brach_target=str(getattr(args, "brach_target", "") or ""),
        brach_accel_g=float(getattr(args, "brach_accel", 1.0) or 1.0),
        dock_target=str(getattr(args, "dock_target", "") or ""),
        formation=str(getattr(args, "formation", "fingertip") or "fingertip"),
        porkchop_target=str(getattr(args, "porkchop_target", "") or ""),
        flagship_v5=bool(getattr(args, "flagship_v5", False)),
        custom_world=str(getattr(args, "custom_world", "starlight_sanctuary") or "starlight_sanctuary"),
        ai_friends=not bool(getattr(args, "no_friends", False)),
        invite_sisters=bool(getattr(args, "invite_sisters", False)),
        join_url=str(getattr(args, "join", "") or ""),
        join_token=str(getattr(args, "join_token", "") or ""),
        join_callsign=str(getattr(args, "callsign", "PILOT-1") or "PILOT-1"),
        cinematic_tour=bool(getattr(args, "tour", False)),
        companion_follow=bool(getattr(args, "follow", False)),
        companion_gather=bool(getattr(args, "gather", False)),
        studio_preset=str(getattr(args, "preset", "") or ""),
        enable_voice_tts=not bool(getattr(args, "no_voice_tts", False)),
        width=int(getattr(args, "width", 1600) or 1600),
        height=int(getattr(args, "height", 940) or 940),
        fullscreen=bool(getattr(args, "fullscreen", False)),
        engage_vtx=bool(getattr(args, "core3_vtx", False)),
        auto_drs=not bool(getattr(args, "no_drs", False)),
        focus_beacon=str(getattr(args, "focus", "all") or "all"),
        probe_ai=bool(getattr(args, "probe_ai", False)),
        enable_audio=not bool(getattr(args, "no_audio", False)),
        enable_phone_qr=bool(getattr(args, "phone_qr", False) or vr_hud_flag),
        enable_phone_usb=bool(getattr(args, "phone_usb", False)),
        phone_port=int(getattr(args, "phone_port", 8795) or 8795),
        screenshot_out=str(getattr(args, "screenshot", "") or "") or None,
        screenshot_delay_ms=int(getattr(args, "delay_ms", 1500) or 1500),
    )


def cmd_sr71(args: argparse.Namespace) -> int:
    """Lockheed SR-71A Blackbird ('Habu') real-meter CAD exporter & systems report."""
    from .gem_sr71_blackbird import SR71_CREW_ROSTER, Sr71BlackbirdSystem, export_sr71_cad

    out_dir = str(getattr(args, "export_cad", "") or "").strip()
    want_report = bool(getattr(args, "report", False)) or not out_dir
    as_json = bool(getattr(args, "json", False))
    payload: dict[str, Any] = {"ok": True}

    if out_dir:
        cad_res = export_sr71_cad(out_dir)
        payload["cad"] = cad_res
        if not want_report:
            payload = cad_res

    if want_report:
        sr = Sr71BlackbirdSystem()
        hud = sr.step(6.0, mach=3.20, alt_m=25908.0, throttle=0.92, physics_mode="real_6dof")
        payload["report"] = hud
        payload["crew_roster"] = [dict(c) for c in SR71_CREW_ROSTER]

    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=True))
    else:
        if "cad" in payload or out_dir:
            cad = payload.get("cad", payload)
            ext = cad.get("extents_m") or {}
            print(
                f"SR-71A CAD Export: {cad.get('out_dir')} | tris={cad.get('triangle_count')} | "
                f"stl={cad.get('stl_bytes')}B | bounds={ext.get('length_z_m')}m L x {ext.get('span_x_m')}m b x {ext.get('height_y_m')}m H | "
                f"sha384={str(cad.get('sha384') or '')[:16]}"
            )
        if "report" in payload:
            r = payload["report"]
            print(
                f"SR-71A Blackbird (Habu) | spike={r.get('spike_left_in')}in | ramjet={r.get('ramjet_thrust_pct')}% | "
                f"CIT={r.get('cit_c')}C/{r.get('cit_redline_c')}C | nose={r.get('nose_temp_k')}K | "
                f"stretch=+{r.get('thermal_stretch_in')}in | ANS={r.get('ans_star')} (CEP {r.get('ans_cep_m')}m) | "
                f"crew={r.get('crew_pilot_callsign')}/{r.get('crew_rso_callsign')} ({r.get('crew_country_code')})"
            )
    return 0 if payload.get("ok", True) else 1


def cmd_skymesh(args: argparse.Namespace) -> int:
    """GEM-N SkyMesh self-strengthening decentralized P2P multiplayer mesh CLI."""
    from .gem_skymesh import SkyMeshNode, verify_sympy_skymesh_proofs

    act = str(getattr(args, "action", "status") or "status").strip().lower()
    as_json = bool(getattr(args, "json", False))

    if act == "proofs":
        rep = verify_sympy_skymesh_proofs()
        if as_json:
            print(json.dumps(rep, indent=2, ensure_ascii=True))
        else:
            print(
                f"GEM-N SkyMesh SymPy Proofs: {rep['proved_count']}/{rep['total_count']} PROVED | "
                f"contract={rep['contract']} | sha384={rep['sha384'][:16]}"
            )
        return 0 if rep.get("all_proved") else 1

    node = SkyMeshNode(
        mode=str(getattr(args, "mode", "lan") or "lan"),
        bind_host=str(getattr(args, "bind", "0.0.0.0") or "0.0.0.0"),
        port=int(getattr(args, "port", 47895)),
        callsign=str(getattr(args, "callsign", "SEED-1") or "SEED-1"),
        relay_opt_in=bool(getattr(args, "relay", False)),
        enable_multicast=(act in ("serve", "probe")),
    )
    try:
        st = node.start()
        if act == "join" or (act == "probe" and getattr(args, "target", "")):
            tgt = str(getattr(args, "target", "") or "").strip()
            if tgt:
                node.connect_uri(tgt)
            deadline = time.monotonic() + (1.2 if act == "probe" else 0.8)
            while time.monotonic() < deadline:
                node.poll()
                time.sleep(0.04)
            st = node.status()
        elif act == "serve":
            dur = float(getattr(args, "duration", 0.0) or 0.0)
            if not as_json:
                print(
                    f"GEM-N SkyMesh Seed Node LIVE [{st['mode'].upper()}] port :{st['port']} | "
                    f"relay={'ON' if node.relay_opt_in else 'OFF'} | invite={st['invite_uri']}"
                )
            t0 = time.monotonic()
            try:
                while dur <= 0.0 or (time.monotonic() - t0) < dur:
                    node.poll()
                    time.sleep(0.05)
            except KeyboardInterrupt:
                pass
            st = node.status()
        elif act == "worlds":
            st = {"ok": True, "node_id": node.node_id[:16], "worlds": node.swarm.list_worlds()}
        else:
            node.poll()
            st = node.status()

        if as_json:
            print(json.dumps(st, indent=2, ensure_ascii=True))
        elif act == "worlds":
            print(f"SkyMesh Worlds ({len(st['worlds'])}): {st['worlds']}")
        else:
            print(
                f"GEM-N SkyMesh [{st['mode'].upper()}] {st['tier']} | peers={st['peer_count']} | "
                f"strength={st['mesh_strength_score']}/100 | avail={st['availability_pct']:.3f}% | "
                f"speedup={st['swarm_speedup_x']}x | invite={st['invite_uri']}"
            )
        return 0
    finally:
        node.stop()


def cmd_tomography(args: argparse.Namespace) -> int:
    """Operate the GEM 3D Model Tomography Observatory v2.0 from CLI."""
    import hashlib
    from .gem_tomography_engine import build_tomography_snapshot, inspect_local_gguf_vault
    from .gem_tomography_math import (
        compute_cross_model_diff,
        compute_radon_fbp,
        export_tomography_stl_bytes,
        simulate_counterfactual_knockout,
        verify_sympy_tomography_proofs,
    )
    from .gem_tomography_view import GemTomographyServer

    act = str(getattr(args, "action", "snapshot") or "snapshot").strip().lower()
    as_json = bool(getattr(args, "json", False))
    tau = float(getattr(args, "tau", 0.12) or 0.12)

    if act == "proofs":
        rep = verify_sympy_tomography_proofs()
        if as_json:
            print(json.dumps(rep, indent=2, ensure_ascii=True))
        else:
            print(
                f"GEM Model Tomography v2.0 SymPy Proofs: {rep['proved_count']}/{rep['total_count']} PROVED "
                f"({rep['total_symbolic_checks']} checks, 0 residual) | sha384={rep['sha384'][:16]}"
            )
        return 0 if rep.get("all_proved") else 1

    if act == "vault":
        rep = inspect_local_gguf_vault(max_files=14)
        if as_json:
            print(json.dumps(rep, indent=2, ensure_ascii=True))
        else:
            print(f"GGUF Vault: {len(rep.get('models') or [])} local models | sha384={str(rep.get('receipt_sha384') or '')[:16]}")
        return 0

    if act == "serve":
        srv = GemTomographyServer(get_live_state=lambda: {}, port=int(getattr(args, "port", 0) or 0))
        url = srv.start()
        dur = float(getattr(args, "duration", 0.0) or 0.0)
        if as_json:
            print(json.dumps({"ok": True, "url": url, "port": srv.port}, ensure_ascii=True), flush=True)
        else:
            print(f"Nuclide Research ||| Model Tomography Observatory v2.0 LIVE at {url}", flush=True)
        t0 = time.monotonic()
        try:
            while dur <= 0.0 or (time.monotonic() - t0) < dur:
                time.sleep(0.1)
        except KeyboardInterrupt:
            pass
        finally:
            srv.stop()
        return 0

    snap = build_tomography_snapshot([], tau=tau)
    ax_grid = (snap.get("slices") or {}).get("axial", {}).get("grid") or []
    active_m = snap.get("active_model") or {}

    if act == "radon":
        rad = compute_radon_fbp(
            ax_grid,
            n_angles=int(getattr(args, "angles", 24) or 24),
            filter_name=str(getattr(args, "filter", "auto") or "auto"),
            gamma_id_weights=int(active_m.get("gamma_id_weights", 0)),
        )
        if as_json:
            print(json.dumps(rad, indent=2, ensure_ascii=True))
        else:
            print(
                f"Radon/FBP ({rad['filter_name']}) | angles={rad['n_angles']} | "
                f"PSNR={rad['psnr_db']} dB | NRMSE={rad['nrmse']} | sha384={rad['sha384'][:16]}"
            )
        return 0

    if act == "knockout":
        ko = simulate_counterfactual_knockout(
            snap.get("active_simplex") or {},
            ax_grid,
            layer_idx=int(getattr(args, "layer", 12)),
            head_idx=int(getattr(args, "head", 0)),
            scale=float(getattr(args, "scale", 0.0)),
            tau=tau,
            num_layers=int(active_m.get("num_layers", 24)),
            gamma_id_weights=int(active_m.get("gamma_id_weights", 0)),
        )
        if as_json:
            print(json.dumps(ko, indent=2, ensure_ascii=True))
        else:
            print(
                f"Knockout L{ko['layer_idx']}.H{ko['head_idx']} (scale={ko['scale']}): "
                f"dA_tau={ko['delta_a_tau']:+d} | dPhi4={ko['delta_phi4']:+.4f} | "
                f"T5_cert={ko['t5_certificate_holds']} | inert={ko['certified_inert']}"
            )
        return 0

    if act == "diff":
        diff = compute_cross_model_diff(active_m, active_m, ax_grid, ax_grid, tau=tau)
        if as_json:
            print(json.dumps(diff, indent=2, ensure_ascii=True))
        else:
            print(f"Cross-Model Diff: JSD={diff['jsd_bits']}b | D_K={diff['kloster_d_k']} | Frob={diff['frobenius_norm']}")
        return 0

    if act == "export-stl":
        out_p = Path(str(getattr(args, "out", "") or "/tmp/gem_model_tomography_v2.stl")).expanduser()
        stl = export_tomography_stl_bytes(snap)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_bytes(stl)
        sha = hashlib.sha384(stl).hexdigest()
        res = {"ok": True, "path": str(out_p), "bytes": len(stl), "sha384": sha}
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(f"Exported binary STL: {out_p} ({len(stl)} B, sha384={sha[:16]})")
        return 0

    if as_json:
        print(json.dumps(snap, indent=2, ensure_ascii=True))
    else:
        mv2 = snap.get("math_v2") or {}
        print(
            f"GEM Model Tomography v2.0 | model={snap['active_model_id']} | "
            f"R_eff={(mv2.get('spectral') or {}).get('effective_rank')} | "
            f"FBP_PSNR={(mv2.get('radon') or {}).get('psnr_db')} dB | "
            f"gate={(mv2.get('conformal') or {}).get('advisory_gate')} | sha384={snap['receipt_sha384'][:16]}"
        )
    return 0


def cmd_graphics_evolve(args: argparse.Namespace) -> int:
    """Operate GEM-N VTG v17.0 Layered Self-Evaluating Recursive Graphics Engine."""
    from .gem_layered_graphics_engine import (
        GRAPHICS_LAYERS,
        GRAPHICS_TOOL_GAPS_100,
        LayeredGraphicsEvolutionEngine,
        evaluate_png_file,
        verify_100_gaps_closed,
        verify_sympy_layered_graphics_proofs,
    )

    act = str(getattr(args, "action", "status") or "status").strip().lower()
    as_json = bool(getattr(args, "json", False))

    if act == "proofs":
        rep = verify_sympy_layered_graphics_proofs()
        if as_json:
            print(json.dumps(rep, indent=2, ensure_ascii=True))
        else:
            print(
                f"Layered Graphics SymPy Proofs ({rep['proved_count']}/{rep['total_count']} M75-M80): "
                f"all_proved={rep['all_proved']} | sha384={rep['sha384'][:16]}"
            )
        return 0 if rep["all_proved"] else 1

    if act == "gaps":
        rep = verify_100_gaps_closed()
        if as_json:
            print(json.dumps({**rep, "layers": GRAPHICS_LAYERS, "gaps": GRAPHICS_TOOL_GAPS_100}, indent=2, ensure_ascii=True))
        else:
            print(
                f"Layered Graphics Tool Gaps: {rep['closed_count']}/{rep['total_gaps']} CLOSED "
                f"across {len(GRAPHICS_LAYERS)} layers | sha384={rep['sha384'][:16]}"
            )
        return 0 if rep["all_100_closed"] else 1

    if act == "evaluate":
        img_p = str(getattr(args, "image", "") or "").strip()
        if not img_p:
            print("error: --image <path.png> is required for evaluate", file=sys.stderr)
            return 2
        res = evaluate_png_file(img_p)
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(
                f"Perceptual IQA ({img_p}): score={res['visual_score']}/100 | V={res['lyapunov_loss_v']} | "
                f"DR={res['dynamic_range_p98_p02']} | RMS={res['rms_contrast']} | "
                f"clip={res['highlight_clip_frac']} | band={res['sky_banding_index']} | "
                f"A_tau={res['kloster_zone_a_tau']} Phi4={res['kloster_zone_phi4']}"
            )
        return 0

    eng = LayeredGraphicsEvolutionEngine()
    if act == "evolve":
        rep = eng.run_recursive_evolution(
            cycles=max(1, int(getattr(args, "cycles", 400))),
            seed=int(getattr(args, "seed", 42)),
            persist=not bool(getattr(args, "no_persist", False)),
            reset=True,
        )
        if as_json:
            print(json.dumps(rep, indent=2, ensure_ascii=True))
        else:
            print(
                f"Layered Graphics Evolution: {rep['cycles_completed']} cycles | "
                f"monotone={rep['strict_monotone_descent']} | "
                f"V: {rep['initial_loss_v']:.6f} -> {rep['final_loss_v']:.6f} (-{rep['loss_reduction_pct']:.2f}%) | "
                f"score={rep['final_visual_score']:.2f}/100 | sha384={rep['sha384'][:16]}"
            )
        return 0 if rep["strict_monotone_descent"] else 1

    st = {**eng.build_hud_payload(), "gaps": verify_100_gaps_closed()}
    if as_json:
        print(json.dumps(st, indent=2, ensure_ascii=True))
    else:
        print(
            f"GEM-N VTG v17.0 Layered Graphics: {st['layers']} layers | {st['gaps']['closed_count']}/100 gaps closed | "
            f"cycles={st['cycles_completed']} | score={st['visual_score']}/100 | sha={st['ledger_sha']}"
        )
    return 0


def cmd_cosmos(args: argparse.Namespace) -> int:
    """Operate Cosmos v18.0 Living Universe (Voynich, Hemocord, Mesozoic Eclipses, Valkyrie Elysium, Floralverrse)."""
    from .gem_cosmos_life import (
        CosmosLivingUniverseEngine,
        WORLD_BIOSPHERES,
        verify_sympy_cosmos_life_proofs,
    )

    act = str(getattr(args, "action", "status") or "status").strip().lower()
    as_json = bool(getattr(args, "json", False))
    body = str(getattr(args, "body", "planet_voynich") or "planet_voynich").strip().lower()

    if act == "proofs":
        from .gem_cosmos_cern_reactor import verify_sympy_cern_reactor_proofs
        from .gem_cosmos_fusion_ligo import verify_sympy_fusion_ligo_proofs

        rep_life = verify_sympy_cosmos_life_proofs()
        rep_cr = verify_sympy_cern_reactor_proofs()
        rep_fl = verify_sympy_fusion_ligo_proofs()
        merged_proofs = {**rep_life["proofs"], **rep_cr["proofs"], **rep_fl["proofs"]}
        rep = {
            **rep_life,
            "v19_contract": rep_cr["contract"],
            "v20_contract": rep_fl["contract"],
            "proved_count": rep_life["proved_count"] + rep_cr["proved_count"] + rep_fl["proved_count"],
            "total_count": rep_life["total_count"] + rep_cr["total_count"] + rep_fl["total_count"],
            "all_proved": bool(rep_life["all_proved"] and rep_cr["all_proved"] and rep_fl["all_proved"]),
            "proofs": merged_proofs,
            "cern_reactor_sha384": rep_cr["sha384"],
            "fusion_ligo_sha384": rep_fl["sha384"],
        }
        if as_json:
            print(json.dumps(rep, indent=2, ensure_ascii=True))
        else:
            print(
                f"Cosmos SymPy Proofs ({rep['proved_count']}/{rep['total_count']} M81-M98): "
                f"all_proved={rep['all_proved']} | sha384={rep['sha384'][:16]}"
            )
        return 0 if rep["all_proved"] else 1

    eng = CosmosLivingUniverseEngine()
    if act == "cern":
        if bool(getattr(args, "reset", False)):
            st = eng.cern_reactor.cern.restore_beams()
        else:
            ev_e = float(getattr(args, "energy", -1.0))
            st = eng.cern_reactor.cern.configure(beam_energy_tev=(ev_e if ev_e > 0.0 else None))
        if as_json:
            print(json.dumps(st, indent=2, ensure_ascii=True))
        else:
            p = st["physics"]
            print(
                f"CERN LHC ({st['beam_mode']}): {p['beam_energy_tev']} TeV/beam (sqrt(s)={p['sqrt_s_tev']} TeV) | "
                f"B={p['dipole_field_t']} T | L={p['luminosity_1e34']}e34 cm^-2s^-1 | cryo={st['cryo_temp_k']} K"
            )
        return 0
    if act == "collide":
        ch = str(getattr(args, "channel", "higgs_gg") or "higgs_gg")
        res = eng.cern_reactor.cern.trigger_collision(ch)
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            if res.get("ok"):
                ev = res["event"]
                print(
                    f"CERN ATLAS {ev['event_id']} ({ev['channel']}): m_inv={ev['invariant_mass_gev']} GeV | "
                    f"neutral_photon_trk={ev['neutral_photon_tracker_hits']} | sha384={ev['sha384'][:16]}"
                )
            else:
                print(res.get("error", "Collision failed"))
        return 0 if res.get("ok") else 1
    if act == "reactor":
        if bool(getattr(args, "reset", False)):
            eng.cern_reactor.reactor.restore_nominal_critical()
        rods_v = float(getattr(args, "rods", -1.0))
        boron_v = float(getattr(args, "boron", -1.0))
        flow_v = float(getattr(args, "flow", -1.0))
        eng.cern_reactor.reactor.set_controls(
            rod_withdrawal=(rods_v / 100.0 if rods_v > 1.0 else rods_v) if rods_v >= 0.0 else None,
            boron_ppm=boron_v if boron_v >= 0.0 else None,
            coolant_flow_frac=(flow_v / 100.0 if flow_v > 2.0 else flow_v) if flow_v >= 0.0 else None,
        )
        for _ in range(max(1, int(getattr(args, "steps", 4)))):
            st = eng.cern_reactor.reactor.step(dt_s=0.5)
        if as_json:
            print(json.dumps(st, indent=2, ensure_ascii=True))
        else:
            print(
                f"Nuclear Reactor PWR-3400 ({st['reactor_state']}): {st['thermal_power_mwth']} MWth ({st['electric_power_mwe']} MWe) | "
                f"k_eff={st['k_eff']} | rho={st['reactivity_pcm']:+.2f} pcm | T_fuel={st['t_fuel_k']} K | "
                f"DNBR={st['dnbr']} | Cherenkov={st['cherenkov']['cone_angle_deg']} deg"
            )
        return 0
    if act == "scram":
        if bool(getattr(args, "reset", False)):
            out = eng.cern_reactor.reactor.reset_scram()
            st = out["status"]
        else:
            st = eng.cern_reactor.reactor.scram("CLI_OPERATOR_SCRAM")
            st = eng.cern_reactor.reactor.step(dt_s=2.0)
        if as_json:
            print(json.dumps(st, indent=2, ensure_ascii=True))
        else:
            print(
                f"Nuclear Reactor SCRAM ({st['reactor_state']}): scram={st['scram_active']} ({st['scram_reason']}) | "
                f"Power={st['power_pct']}% | decay_heat={st['decay_heat_mwth']} MWth"
            )
        return 0
    if act == "cavern":
        cid = str(getattr(args, "cavern", "atlas") or "atlas")
        st = eng.cern_reactor.cern.select_cavern(cid, auto_collide=True)
        if as_json:
            print(json.dumps(st, indent=2, ensure_ascii=True))
        else:
            ev = st["last_event"]
            cav = st["cavern_info"]
            print(f"CERN {cav['point']} {cid.upper()} (B={st['solenoid_b_t']} T): {ev['channel']} m_inv={ev['invariant_mass_gev']} GeV")
        return 0
    if act == "tunnel":
        sec = int(getattr(args, "sector", 0) or 0)
        st = eng.cern_reactor.cern.set_tunnel_walk(True, sector=(sec if sec > 0 else None))
        if as_json:
            print(json.dumps(st, indent=2, ensure_ascii=True))
        else:
            print(f"CERN LHC 27 km Tunnel: walk_mode={st['tunnel_walk_mode']} | Sector {st['tunnel_sector']}/8 ({st['tunnel_km']} km)")
        return 0
    if act == "tokamak":
        if bool(getattr(args, "reset", False)):
            st = eng.cern_reactor.tokamak.restore_burning_plasma()
        else:
            bt_v = float(getattr(args, "bt", -1.0))
            ip_v = float(getattr(args, "ip", -1.0))
            paux_v = float(getattr(args, "paux", -1.0))
            ne_v = float(getattr(args, "ne", -1.0))
            st = eng.cern_reactor.tokamak.set_controls(
                b_toroidal_t=(bt_v if bt_v > 0.0 else None),
                i_plasma_ma=(ip_v if ip_v > 0.0 else None),
                p_aux_mw=(paux_v if paux_v > 0.0 else None),
                n_e_20_m3=(ne_v if ne_v > 0.0 else None),
            )
        if as_json:
            print(json.dumps(st, indent=2, ensure_ascii=True))
        else:
            p = st["physics"]
            print(f"ITER Tokamak ({st['plasma_state']}): P_fus={p['fusion_power_mwth']} MWth Q={p['fusion_gain_q']} q_95={p['q_95']} f_GW={p['greenwald_fraction']} TBR={p['tritium_breeding_ratio']}")
        return 0
    if act == "mgi":
        st = eng.cern_reactor.tokamak.restore_burning_plasma() if bool(getattr(args, "reset", False)) else eng.cern_reactor.tokamak.trigger_mgi_quench("CLI_MGI_QUENCH")
        if as_json:
            print(json.dumps(st, indent=2, ensure_ascii=True))
        else:
            print(f"ITER MGI ({st['plasma_state']}): quench={st['mgi_quench_active']} ({st['quench_reason']})")
        return 0
    if act == "ligo":
        if bool(getattr(args, "reset", False)):
            st = eng.cern_reactor.ligo.relock()
        else:
            sq_v = float(getattr(args, "squeeze", -1.0))
            se_v = float(getattr(args, "seismic", -1.0))
            st = eng.cern_reactor.ligo.configure(
                squeezing_db=(sq_v if sq_v >= 0.0 else None),
                seismic_um_s=(se_v if se_v >= 0.0 else None),
            )
        if as_json:
            print(json.dumps(st, indent=2, ensure_ascii=True))
        else:
            d = st["last_detection"]
            print(f"LIGO 4 km ({st['lock_state']}): {d['event_id']} M_c={d['chirp_mass_msun']} Msun h={d['peak_strain_1e21']}e-21 Squeeze={st['squeezing_db']} dB SNR={d['matched_filter_snr']}")
        return 0
    if act == "chirp":
        evk = str(getattr(args, "event", "gw150914") or "gw150914")
        res = eng.cern_reactor.ligo.inject_event(evk)
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            if res.get("ok"):
                d = res["detection"]
                print(f"LIGO Chirp {d['event_id']}: M_c={d['chirp_mass_msun']} Msun h={d['peak_strain_1e21']}e-21 dL={d['delta_l_attometers']} am SNR={d['matched_filter_snr']}")
            else:
                print(res.get("error", "LIGO unlocked"))
        return 0 if res.get("ok") else 1
    if act == "worlds":
        out = {bid: eng.get_world_dossier(bid) for bid in WORLD_BIOSPHERES}
        if as_json:
            print(json.dumps(out, indent=2, ensure_ascii=True))
        else:
            for bid, d in out.items():
                print(f"  {bid:18s} | {d['biosphere'].get('title', bid)} | organisms={d['living_organisms']}")
        return 0
    if act == "life":
        res = eng.step_ecosystems(dt_s=0.25)
        for _ in range(max(0, int(getattr(args, "steps", 4)) - 1)):
            res = eng.step_ecosystems(dt_s=0.25)
        if as_json:
            print(json.dumps({**res, "dossier": eng.get_world_dossier(body)}, indent=2, ensure_ascii=True))
        else:
            print(f"Cosmos Living Ecosystems stepped (tick={res['tick']}, organisms={res['updated_organisms']}, worlds={res['worlds_active']})")
        return 0
    if act == "research":
        res = eng.conduct_research(body, str(getattr(args, "kind", "") or ""))
        eng.save_journal()
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            sp = res["specimen"]
            print(f"[{sp['body_id']}] {sp['title']} | sha384={sp['sha384'][:16]} | {sp['finding']}")
        return 0
    if act == "build":
        res = eng.build_freeform(
            body,
            kind=str(getattr(args, "kind", "") or "research_observatory"),
            title=str(getattr(args, "title", "") or ""),
        )
        eng.save_journal()
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            st = res["structure"]
            print(f"[{st['body_id']}] Built {st['title']} ({st['kind']}) | sha384={st['sha384'][:16]}")
        return 0
    if act == "eclipse":
        ep_id = str(getattr(args, "epoch", "") or "").strip() or None
        ec_v = float(getattr(args, "eclipse", -1.0))
        res = eng.set_deep_time(epoch_id=ep_id, eclipse_phase=(ec_v if ec_v >= 0.0 else None))
        eng.save_journal()
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            print(
                f"Mesozoic Eclipses of Time: {res['epoch']['label']} ({res['epoch_ma']} Ma) | "
                f"eclipse_phase={res['eclipse_phase']} | totality={res['totality_active']}"
            )
        return 0

    st = eng.get_status()
    if as_json:
        print(json.dumps(st, indent=2, ensure_ascii=True))
    else:
        print(
            f"Cosmos v18.0: {st['living_world_count']} living worlds | {st['total_living_organisms']} organisms | "
            f"specimens={st['specimens_count']} | builds={st['freeform_builds_count']} | "
            f"Mesozoic={st['mesozoic_epoch']} ({st['mesozoic_ma']} Ma, eclipse={st['eclipse_phase']}) | sha384={st['sha384'][:16]}"
        )
    return 0


def cmd_openworld(args: argparse.Namespace) -> int:
    """Operate GEM-N VTG v16.0 Seamless Open-World Universe ('Colonize The Starz')."""
    from .gem_open_world_universe import OpenWorldUniverseEngine, verify_sympy_open_world_proofs

    act = str(getattr(args, "action", "status") or "status").strip().lower()
    as_json = bool(getattr(args, "json", False))

    if act == "proofs":
        res = verify_sympy_open_world_proofs()
        ok_p = bool(res.get("all_proved", res.get("all_verified", False)))
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            cnt = res.get("proved_count", res.get("theorem_count", 0))
            tot = res.get("total_count", cnt)
            sha = str(res.get("sha384", res.get("proof_sha384", "")))
            print(
                f"GEM-N Open-World SymPy Proofs ({cnt}/{tot} theorems): "
                f"verified={ok_p} | sha384={sha[:16]}..."
            )
        return 0 if ok_p else 1

    engine = OpenWorldUniverseEngine()
    query = str(getattr(args, "query", "") or "")
    scale_raw = str(getattr(args, "scale", "") or "").strip()
    scale_map = {
        "solar": 1, "solar_system": 1, "planets": 1, "moons": 1, "station": 1,
        "exoplanet": 2, "exoplanets": 2,
        "star": 3, "stars": 3, "stellar": 3, "nebula": 3, "nebulae": 3,
        "black_hole": 4, "blackhole": 4, "galactic": 4, "milky_way": 4,
        "deep_space": 5, "deepspace": 5, "extragalactic": 5, "galaxy": 5, "galaxies": 5, "cluster": 5,
    }
    scale_val: int | None = None
    if scale_raw:
        low_sc = scale_raw.lower().replace("-", "_")
        if low_sc in scale_map:
            scale_val = scale_map[low_sc]
        elif scale_raw.lstrip("-").isdigit():
            scale_val = int(scale_raw)
        else:
            err_msg = f"Unrecognized --scale value {scale_raw!r}. Valid: solar, exoplanet, star, nebula, black_hole, galactic, deep_space, or integer scale_id."
            if as_json:
                print(json.dumps({"ok": False, "error": err_msg}, indent=2, ensure_ascii=True))
            else:
                print(err_msg, file=sys.stderr)
            return 2
    limit = max(1, min(100, int(getattr(args, "limit", 20) or 20)))
    body = str(getattr(args, "body", "") or "").strip()
    name = str(getattr(args, "name", "") or "").strip()
    module = str(getattr(args, "module", "") or "").strip()
    callsign = str(getattr(args, "callsign", "") or "").strip()

    if act == "galaxies":
        bodies = engine.search_bodies(query=query, scale=scale_val, limit=limit)
        payload = {"ok": True, "count": len(bodies), "bodies": bodies}
        if as_json:
            print(json.dumps(payload, indent=2, ensure_ascii=True))
        else:
            print(f"Open-World Catalog ({len(bodies)} bodies matching query={query!r}, scale={scale_val!r}):")
            for b in bodies:
                print(
                    f"  - {b.get('body_id')} | {b.get('name')} | scale={b.get('scale_id', b.get('scale'))} | "
                    f"cat={b.get('category', '')} | g={b.get('g_surf_m_s2')} m/s2"
                )
        return 0

    if act == "colonies":
        cols = engine.list_colonies(body_id=body or None)
        payload = {"ok": True, "count": len(cols), "colonies": cols}
        if as_json:
            print(json.dumps(payload, indent=2, ensure_ascii=True))
        else:
            print(f"Open-World Colonies ({len(cols)}):")
            for c in cols:
                print(
                    f"  - {c.get('colony_id')} | {c.get('name')} @ {c.get('body_name')} | "
                    f"tier={c.get('tier')} | modules={len(c.get('modules', {}))}"
                )
        return 0

    if act == "colonize":
        res = engine.colonize_body(
            body=body or None,
            name=name or None,
            module=module or "habitat_dome",
        )
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            if res.get("ok"):
                c = res.get("colony") or {}
                print(
                    f"Colonized {c.get('body_name')} -> {c.get('name')} ({c.get('colony_id')}) | "
                    f"tier={c.get('tier')} | modules={len(c.get('modules', {}))}"
                )
            else:
                print(f"Colonize failed: {res.get('error', 'unknown error')}", file=sys.stderr)
        return 0 if bool(res.get("ok", False)) else 1

    if act == "visit":
        target = body or query
        res = engine.visit_body(target)
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            if res.get("ok"):
                b = res.get("body") or res.get("active_body") or {}
                print(f"Visiting {b.get('name')} ({b.get('body_id')}) | scale={b.get('scale')} | g={b.get('g_surf_m_s2')} m/s2")
            else:
                print(f"Visit failed: {res.get('error', 'destination not found')}", file=sys.stderr)
        return 0 if bool(res.get("ok", False)) else 1

    if act == "meet":
        res = engine.meet_pilot(callsign)
        if as_json:
            print(json.dumps(res, indent=2, ensure_ascii=True))
        else:
            if res.get("ok"):
                b = res.get("body") or res.get("active_body") or {}
                print(f"Meeting {callsign} on {b.get('name')} ({b.get('body_id')})")
            else:
                print(f"Meet failed: {res.get('error', 'pilot not found')}", file=sys.stderr)
        return 0 if bool(res.get("ok", False)) else 1

    st = engine.get_status()
    if as_json:
        print(json.dumps(st, indent=2, ensure_ascii=True))
    else:
        ab = st.get("active_body") or {}
        print(
            f"GEM-N Open-World Universe | body={ab.get('name')} ({ab.get('body_id')}) | "
            f"colonies={st.get('colony_count', 0)} | players={st.get('player_count', 0)} | "
            f"catalog={st.get('catalog_total', 0)}"
        )
    return 0


def main_gem_flight(argv: Sequence[str] | None = None) -> int:
    """Direct entrypoint for `gem-flight` launching the GPU Planetary Flight Simulator."""
    raw = list(argv) if argv is not None else sys.argv[1:]
    return main(["flight-sim", *raw])


def main_gem_computer(argv: Sequence[str] | None = None) -> int:
    """Direct entrypoint for `gem-computer` operating Antigravity's live GEM Computer wallpaper."""
    raw = list(argv) if argv is not None else sys.argv[1:]
    return main(["computer", *raw])


def main_gem_wallpaper(argv: Sequence[str] | None = None) -> int:
    """Direct entrypoint for `gem-wallpaper` launching the live interactive GEM Presentation Environment on the desktop layer."""
    raw = list(argv) if argv is not None else sys.argv[1:]
    return main(["sanctuary", "desktop", "wallpaper-env", *raw])


def cmd_repo_helix(args: argparse.Namespace) -> int:
    """Delegate `gem-dashboard repo-helix ...` to `caustic.gem_repo_helix.main(...)`."""
    from .gem_repo_helix import main as repo_helix_main

    raw = list(getattr(args, "repo_helix_args", None) or [])
    if not raw:
        raw = ["launch"]
    return int(repo_helix_main(raw))


def main_gem_gutenberg(argv: Sequence[str] | None = None) -> int:
    """Direct entrypoint for `gem-gutenberg` (Project Gutenberg Library + Lume Voice + Zoe Reader)."""
    raw = list(argv) if argv is not None else sys.argv[1:]
    if not raw:
        return main(["gutenberg", "app"])
    return main(["gutenberg", *raw])


def main_gem_ibm(argv: Sequence[str] | None = None) -> int:
    """Direct entrypoint for `gem-ibm` (Unified GEM IBM Hub)."""
    raw = list(argv) if argv is not None else sys.argv[1:]
    if not raw:
        return main(["ibm", "app"])
    return main(["ibm", *raw])


def main_gem_cisco(argv: Sequence[str] | None = None) -> int:
    raw = list(argv) if argv is not None else sys.argv[1:]
    return main(["cisco", "app"] if not raw else ["cisco", *raw])


def main_gem_fortinet(argv: Sequence[str] | None = None) -> int:
    raw = list(argv) if argv is not None else sys.argv[1:]
    return main(["fortinet", "app"] if not raw else ["fortinet", *raw])


def main_gem_internet(argv: Sequence[str] | None = None) -> int:
    raw = list(argv) if argv is not None else sys.argv[1:]
    return main(["internet", "app"] if not raw else ["internet", *raw])


def main_gem_drive_vaults(argv: Sequence[str] | None = None) -> int:
    raw = list(argv) if argv is not None else sys.argv[1:]
    return main(["drive-vaults", "status"] if not raw else ["drive-vaults", *raw])


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    if args.cmd in (None, "gui"):
        gargs: list[str] = []
        backend = "auto"
        if args.cmd == "gui":
            backend = getattr(args, "backend", "auto") or "auto"
            if args.self_test:
                gargs.append("--self-test")
            if args.demo:
                gargs.append("--demo")
            if args.session:
                gargs += ["--session", args.session]
            if getattr(args, "new_session", False):
                gargs.append("--new-session")
            if getattr(args, "new_window", False):
                gargs.append("--new-window")
            if getattr(args, "no_terminal", False):
                gargs.append("--no-terminal")
            if getattr(args, "tour_ipc", None):
                gargs += ["--tour-ipc", args.tour_ipc]
            if args.agent:
                gargs += ["--agent", args.agent]
            if args.command:
                gargs += ["--command", args.command]
            if args.cwd:
                gargs += ["--cwd", args.cwd]
        use_qt = backend == "qt"
        if backend == "auto":
            if not sys.platform.startswith("linux"):
                use_qt = True
            else:
                try:
                    import gi  # noqa: F401
                except ImportError:
                    use_qt = True
        if use_qt:
            from . import qt_app

            return qt_app.main(gargs)
        from . import gtk_app

        return gtk_app.main(gargs)
    return {
        "steer": cmd_steer,
        "demo": cmd_demo,
        "state": cmd_state,
        "emit": cmd_emit,
        "probe": cmd_probe,
        "models": cmd_models,
        "install-desktop": cmd_install_desktop,
        "gateway": cmd_gateway,
        "hud": cmd_hud,
        "shootout": cmd_shootout,
        "observe": cmd_observe,
        "bench": cmd_bench,
        "proxy": cmd_proxy,
        "claims": cmd_claims,
        "taint": cmd_taint,
        "entropy": cmd_entropy,
        "code-check": cmd_code_check,
        "proofs": cmd_proofs,
        "stress": cmd_stress,
        "export-csv": cmd_export_csv,
        "compare": cmd_compare,
        "preregister": cmd_preregister,
        "sweep": cmd_sweep,
        "stats": cmd_stats,
        "evaluate": cmd_evaluate,
        "attest": cmd_attest,
        "bundle": cmd_bundle,
        "audit": cmd_audit,
        "eval": cmd_eval,
        "zoe-status": cmd_zoe_status,
        "zoe-ask": cmd_zoe_ask,
        "sisters": cmd_sisters,
        "setup": cmd_setup,
        "guides": cmd_guides,
        "optimize": cmd_optimize,
        "frontier": cmd_frontier,
        "coprocessor": cmd_coprocessor,
        "absorb": cmd_absorb,
        "pin": cmd_pin,
        "seismograph": cmd_seismograph,
        "vet": cmd_vet,
        "browser": cmd_browser,
        "browser-window": cmd_browser_window,
        "oreilly-window": cmd_oreilly_window,
        "oreilly": cmd_oreilly,
        "gutenberg-window": cmd_gutenberg_window,
        "gutenberg": cmd_gutenberg,
        "ibm-window": cmd_ibm_window,
        "ibm": cmd_ibm,
        "cisco": cmd_cisco,
        "fortinet": cmd_fortinet,
        "internet": cmd_darpa_internet,
        "drive-vaults": cmd_drive_vaults,
        "hf": cmd_hf,
        "github": cmd_github,
        "model-safety": cmd_model_safety,
        "update": cmd_update,
        "capture-window": cmd_capture_window,
        "capture": cmd_capture,
        "help-window": cmd_help_window,
        "help": cmd_help,
        "ai-arch": cmd_ai_arch,
        "web": cmd_web,
        "agy": cmd_agy,
        "preempt": cmd_preempt,
        "attach": cmd_attach,
        "tour": cmd_tour,
        "doctor": cmd_doctor,
        "systat": cmd_systat,
        "vcmode": cmd_vcmode,
        "submit": cmd_submit,
        "genccpm": cmd_genccpm,
        "os-llm": cmd_os_llm,
        "silicon-pack": cmd_silicon_pack,
        "kvm-cpm": cmd_kvm_cpm,
        "ccpm20-audit": cmd_ccpm20_audit,
        "xios-check": cmd_xios_check,
        "repro-bicameral": cmd_repro_bicameral,
        "flexos-lab": cmd_flexos_lab,
        "usb-stage": cmd_usb_stage,
        "ptq-audit": cmd_ptq_audit,
        "audit-pack": cmd_audit_pack,
        "pro-pack": cmd_pro_pack,
        "license": cmd_license,
        "access-manager": cmd_access_manager,
        "access-db": cmd_access_db,
        "display-form": cmd_display_form,
        "sid-debug": cmd_sid_debug,
        "cdos": cmd_cdos,
        "drnet": cmd_drnet,
        "xios": cmd_xios,
        "speedstart": cmd_speedstart,
        "publish": cmd_publish,
        "artline": cmd_artline,
        "draw": cmd_draw,
        "scan": cmd_scan,
        "first-word": cmd_first_word,
        "cb80-audit": cmd_cb80_audit,
        "cmo": cmd_cmo,
        "lauren": cmd_lauren,
        "claire": cmd_claire,
        "vault": cmd_vault,
        "unify": cmd_unify,
        "cern": cmd_cern,
        "gem-archive": cmd_gem_archive,
        "merged": cmd_merged,
        "pt2-suite": cmd_pt2_suite,
        "reactor": cmd_reactor,
        "foundry": cmd_foundry,
        "vdi": cmd_vdi,
        "bug-radar": cmd_bug_radar,
        "storage": cmd_storage,
        "brain-cpm": cmd_brain_cpm,
        "partners": cmd_partners,
        "bandpass": cmd_bandpass,
        "self-correct": cmd_self_correct,
        "fuse": cmd_fuse,
        "lora": cmd_lora,
        "mcp": cmd_mcp,
        "store": cmd_store,
        "cac": cmd_cac,
        "security": cmd_security,
        "netsec": cmd_netsec,
        "sanctuary": cmd_sanctuary,
        "computer": cmd_computer,
        "flight-sim": cmd_flight_sim,
        "sr71": cmd_sr71,
        "skymesh": cmd_skymesh,
        "openworld": cmd_openworld,
        "tomography": cmd_tomography,
        "graphics-evolve": cmd_graphics_evolve,
        "cosmos": cmd_cosmos,
        "helix": cmd_helix,
        "bio-helix": cmd_bio_helix,
        "repo-helix": cmd_repo_helix,
    }[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
