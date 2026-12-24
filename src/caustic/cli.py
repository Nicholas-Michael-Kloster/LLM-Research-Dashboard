"""caustic command line: GUI, one-shot steering, offline demo, model rack, gateway, doctor."""
from __future__ import annotations

import argparse
import json
import sys
import threading
from typing import Any, Sequence

from zoe_mode.providers import DEMO_PRESETS, auto_detect_environment
from zoe_mode.steer import BlackBoxSteerer

from . import CAUSTIC_VERSION
from .events import CausticSession, resolve_active_session
from .models_hub import (
    discover_model_catalog,
    download_huggingface_model,
    download_ollama_model,
    get_available_ram_gb,
    get_models_dir,
    search_huggingface_models,
)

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
    steerer = BlackBoxSteerer({"demo_chunk_delay_s": 0.0})
    session = resolve_active_session(args.session)
    rows = []
    for p in DEMO_PRESETS:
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
        print(f"installed {res['app_id']}: {res['desktop_file']} + {len(res['png_icons'])} PNG sizes + SVG")
    return 0


def cmd_gateway(args: argparse.Namespace) -> int:
    from .gateway import CausticGatewayServer

    gw = CausticGatewayServer(host=args.host, port=args.port)
    print(f"caustic gateway on http://{gw.host}:{gw.port}/v1  session={gw.session.session_dir}")
    try:
        gw.httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    env = auto_detect_environment()
    steerer = BlackBoxSteerer()
    gtk_ok = True
    try:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk  # noqa: F401
    except Exception:
        gtk_ok = False
    report = {
        "caustic_version": CAUSTIC_VERSION,
        "gtk3": gtk_ok,
        "ollama_online": env["ollama_online"],
        "ollama_models": len(env["ollama_models"]),
        "providers_ready": env["providers_ready"],
        "ram_available_gb": get_available_ram_gb(),
        "models_dir": str(get_models_dir()),
        "halbwachs_all_safe": steerer.safety_proof["all_safe"],
        "bisimulation": f"{steerer.bisim['full_states']} -> {steerer.bisim['quotient_states']}",
    }
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for k, v in report.items():
            print(f"{k:<20}: {v}")
    return 0 if (gtk_ok and report["halbwachs_all_safe"]) else 1


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="gem-omr", description="GEM (Graphics Environment Manager): live optical bench for black-box LLM steering.")
    sub = ap.add_subparsers(dest="cmd")
    g = sub.add_parser("gui", help="Open the 3-column GTK3 workbench.")
    g.add_argument("--session")
    g.add_argument("--demo", action="store_true")
    g.add_argument("--self-test", action="store_true")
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
    em.add_argument("--model")
    em.add_argument("--message")
    em.add_argument("--data", help="JSON object of extra fields.")
    em.add_argument("--session")
    em.add_argument("--json", action="store_true")
    m = sub.add_parser("models", help="Model Rack: list, search Hugging Face, pull.")
    m.add_argument("action", choices=["list", "search", "pull"])
    m.add_argument("arg", nargs="?")
    m.add_argument("--json", action="store_true")
    idk = sub.add_parser("install-desktop", help="Install the 3-bar GEM icon and com.nuclide.gem.desktop (Ubuntu Dock).")
    idk.add_argument("--data-home")
    idk.add_argument("--exec-cmd")
    idk.add_argument("--json", action="store_true")
    w = sub.add_parser("gateway", help="OpenAI-compatible steering gateway on loopback.")
    w.add_argument("--host", default="127.0.0.1")
    w.add_argument("--port", type=int, default=8790)
    x = sub.add_parser("doctor", help="Check environment, models, GTK and the Halbwachs kernel.")
    x.add_argument("--json", action="store_true")
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    if args.cmd in (None, "gui"):
        from . import gtk_app

        gargs: list[str] = []
        if args.cmd == "gui":
            if args.self_test:
                gargs.append("--self-test")
            if args.demo:
                gargs.append("--demo")
            if args.session:
                gargs += ["--session", args.session]
            if args.agent:
                gargs += ["--agent", args.agent]
            if args.command:
                gargs += ["--command", args.command]
            if args.cwd:
                gargs += ["--cwd", args.cwd]
        return gtk_app.main(gargs)
    return {"steer": cmd_steer, "demo": cmd_demo, "state": cmd_state, "emit": cmd_emit, "models": cmd_models, "install-desktop": cmd_install_desktop, "gateway": cmd_gateway, "doctor": cmd_doctor}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
