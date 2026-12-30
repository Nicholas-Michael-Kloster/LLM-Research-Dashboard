r"""0-Token CLI Controller for Antigravity's Agent-Navigable GEM + Presentation Team v2.0.

Allows an AI agent (or user) to launch and drive the live shared GTK3 GEM+PT
Navigator window over its local owner-only AF_UNIX NDJSON socket (`gem-agent-pt`).

Zero hardcoded user home paths (`Path.home()` only), zero `U+2014` em dashes.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Sequence

from .gem_agent_pt_protocol import (
    default_socket_path,
    send_agent_pt_rpc,
)


def _parse_bars(raw: str) -> list[dict[str, Any]]:
    """Parse compact 'Label:0.91:blue,Label2:0.58:pink' specs."""
    out: list[dict[str, Any]] = []
    for chunk in str(raw or "").split(","):
        part = chunk.strip()
        if not part:
            continue
        segs = [s.strip() for s in part.split(":")]
        lbl = segs[0] if segs else "Metric"
        val = float(segs[1]) if len(segs) >= 2 else 0.5
        col = segs[2] if len(segs) >= 3 else ("pink" if len(out) % 2 else "blue")
        out.append({"label": lbl, "value": val, "color": col})
    return out


def _parse_probs(raw: str) -> list[float | dict[str, Any]]:
    """Parse '0.62,0.24,0.10' or 'Yes:0.91,No:0.06,Unsure:0.03'."""
    out: list[float | dict[str, Any]] = []
    for chunk in str(raw or "").split(","):
        part = chunk.strip()
        if not part:
            continue
        if ":" in part:
            tok, p_s = part.split(":", 1)
            out.append({"token": tok.strip(), "p": float(p_s.strip())})
        else:
            out.append(float(part))
    return out


def _parse_bool_toggle(val: str | None) -> bool | None:
    if val is None:
        return None
    s = val.strip().lower()
    if s in ("on", "true", "1", "yes", "open"):
        return True
    if s in ("off", "false", "0", "no", "close"):
        return False
    return None


def _load_spec_patch(args: argparse.Namespace) -> dict[str, Any]:
    params: dict[str, Any] = {}
    if getattr(args, "spec_file", ""):
        params.update(json.loads(Path(args.spec_file).read_text(encoding="utf-8")))
    if getattr(args, "spec_json", ""):
        params.update(json.loads(args.spec_json))
    for k in ("layout", "kicker", "title", "subtitle", "footer", "invariant"):
        val = getattr(args, k, None)
        if val is not None:
            params[k] = val
    if getattr(args, "bullets", None) is not None:
        params["bullets"] = [b.strip() for b in args.bullets.split("|") if b.strip()]
    if getattr(args, "bars", None) is not None:
        params["bars"] = _parse_bars(args.bars)
    return params


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="gem-agent-pt",
        description="Navigate Antigravity's live GEM + Presentation Team v2.0 cockpit via local AF_UNIX RPC.",
    )
    p.add_argument("--socket", type=str, default="", help="Override AF_UNIX socket path")
    p.add_argument("--json", action="store_true", dest="as_json", help="Emit full JSON response")

    sub = p.add_subparsers(dest="cmd", required=True)

    s_launch = sub.add_parser("launch", help="Launch live shared GTK3 Antigravity GEM+PT Navigator window")
    s_launch.add_argument("--session", default="antigravity_gem_pt", help="Session ID")
    s_launch.add_argument("--restore", action="store_true", help="Auto-load SHA-384 verified persistent desk on start")

    sub.add_parser("ping", help="Check live Navigator socket and C99 backend")
    sub.add_parser("state", help="Inspect current slide, focus, storyboard, and summary")

    s_tree = sub.add_parser("tree", help="Inspect flat Balma Ch. 2 AES OBJECT tree")
    s_tree.add_argument("--ascii", action="store_true", help="Print <=80-col ASCII OBJECT table")

    s_goto = sub.add_parser("goto", help="Switch active slide (1-9 or slide slug)")
    s_goto.add_argument("slide", help="Slide index 1..9 or slug (object_map, trace_merge, optics, lab_bench, ...)")
    s_goto.add_argument("--note", default="", help="Optional live agent narration note")

    s_focus = sub.add_parser("focus", help="Focus an AES OBJECT by integer ob_id or node_key")
    s_focus.add_argument("target", help="ob_id (e.g. 12) or node_key (e.g. row:1)")
    s_focus.add_argument("--note", default="", help="Optional live narration note")

    s_click = sub.add_parser("click", help="Activate an AES OBJECT by ob_id or node_key")
    s_click.add_argument("target", help="ob_id or node_key")

    s_sel = sub.add_parser("select", help="Select a trace row seq in Slide 02 Unified Summary")
    s_sel.add_argument("seq", type=int, help="Trace sequence number")

    s_merge = sub.add_parser("merge", help="Drop trace row seq IDs into the 50/50 Merge workspace")
    s_merge.add_argument("seqs", type=int, nargs="+", help="One or more trace seq IDs")
    s_merge.add_argument("--replace", action="store_true", help="Replace currently merged rows")

    sub.add_parser("merge-clear", help="Clear 50/50 Merge workspace")

    s_probe = sub.add_parser("probe", help="Inject a live graded probe via Agent DA")
    s_probe.add_argument("kind", choices=["pass", "overconf", "ambiguous"])

    s_ann = sub.add_parser("annotate", help="Draw a Plane-2 VDI agent callout on a slide")
    s_ann.add_argument("--kind", choices=["box", "arrow", "badge"], default="box")
    s_ann.add_argument("--slide", default="", help="Target slide (defaults to active)")
    s_ann.add_argument("--x", type=float, default=0.18)
    s_ann.add_argument("--y", type=float, default=0.28)
    s_ann.add_argument("--w", type=float, default=0.26)
    s_ann.add_argument("--h", type=float, default=0.14)
    s_ann.add_argument("--x2", type=float, default=None)
    s_ann.add_argument("--y2", type=float, default=None)
    s_ann.add_argument("--color", default="pink", choices=["pink", "blue", "cyan", "gold", "green", "white"])
    s_ann.add_argument("--label", required=True, help="Short callout label")

    s_clr = sub.add_parser("clear-ann", help="Clear Plane-2 annotations on active/given slide")
    s_clr.add_argument("--slide", default="")
    s_clr.add_argument("--all", action="store_true")

    for cname, chelp in [
        ("compose", "Edit current Slide 06 storyboard slide (brief, diagram, or compare)"),
        ("deck-add", "Append a new slide to the Slide 06 storyboard deck"),
    ]:
        sc = sub.add_parser(cname, help=chelp)
        sc.add_argument("--layout", choices=["brief", "diagram", "compare"], default=None)
        sc.add_argument("--kicker", default=None)
        sc.add_argument("--title", default=None)
        sc.add_argument("--subtitle", default=None)
        sc.add_argument("--bullets", default=None, help="Pipe-delimited bullets: 'A|B|C'")
        sc.add_argument("--bars", default=None, help="Comma-delimited bars: 'Label:0.9:blue,Label2:0.6:pink'")
        sc.add_argument("--invariant", default=None)
        sc.add_argument("--footer", default=None)
        sc.add_argument("--spec-json", default="", help="Full JSON spec (supports diagram nodes/edges & compare panels)")
        sc.add_argument("--spec-file", default="", help="Path to JSON slide spec file")

    s_dg = sub.add_parser("deck-goto", help="Switch active storyboard slide (1..N, next, or prev)")
    s_dg.add_argument("index", help="1..N, next, or prev")
    s_dg.add_argument("--note", default="")

    sub.add_parser("deck-list", help="List all slides in the Slide 06 storyboard deck")

    s_dd = sub.add_parser("deck-delete", help="Delete storyboard slide by 1-based index")
    s_dd.add_argument("index", type=int)

    s_kl = sub.add_parser("kloster", help="Run 0-token Kloster A_tau / Phi_4 / H probe on Slide 09")
    s_kl.add_argument("--probs", required=True, help="Comma probs: '0.62,0.24,0.10,0.04' or 'Yes:0.91,No:0.09'")
    s_kl.add_argument("--tau", type=float, default=0.12)
    s_kl.add_argument("--tau-max", type=float, default=0.85)
    s_kl.add_argument("--label", default="cli_kloster_probe")
    s_kl.add_argument("--push", action="store_true", help="Also append probe as a live row on Slide 02")

    s_rr = sub.add_parser("repo-radar", help="Refresh read-only Git & SHA-384 Repo Radar on Slide 09")
    s_rr.add_argument("--path", default="", help="Optional repository path")

    s_ls = sub.add_parser("load-session", help="Load real GEM .jsonl/.json/.sqlite session traces into Slide 02")
    s_ls.add_argument("path", help="Session directory or .jsonl/.sqlite/.json file")
    s_ls.add_argument("--limit", type=int, default=120)

    s_sd = sub.add_parser("save-desk", help="Save SHA-384 sealed persistent desk state")
    s_sd.add_argument("--path", default="")

    s_ld = sub.add_parser("load-desk", help="Load and verify SHA-384 sealed persistent desk state")
    s_ld.add_argument("--path", default="")

    s_pdf = sub.add_parser("export-pdf", help="Export storyboard (or full 9+ deck) as crisp vector PDF")
    s_pdf.add_argument("--out", default="")
    s_pdf.add_argument("--mode", choices=["deck", "all"], default="deck")

    s_tour = sub.add_parser("tour", help="Run live animated guided walkthrough across the GEM+PT viewport")
    s_tour.add_argument("--delay-ms", type=int, default=1350)
    s_tour.add_argument("--steps-json", default="")

    sub.add_parser("vault-refresh", help="Reload GEM Idea Vault JSON (0 tokens)")
    s_vp = sub.add_parser("vault-project", help="Project an Idea Vault item onto Slide 06")
    s_vp.add_argument("idea_id", type=int)

    s_mono = sub.add_parser("mono", help="Toggle or set Balma Ch. 3 Mono 1-Bit hatch mode")
    s_mono.add_argument("mode", nargs="?", default=None)

    s_xor = sub.add_parser("xor-overlay", help="Toggle or set C99 S_XOR_D diff overlay")
    s_xor.add_argument("mode", nargs="?", default=None)

    s_da = sub.add_parser("desk-da", help="Toggle or set right-hand Desk: Agent DA drawer")
    s_da.add_argument("mode", nargs="?", default=None)

    s_note = sub.add_parser("note", help="Update the live Agent Note displayed in Desk: Agent DA")
    s_note.add_argument("text", help="Concise observation for the human watcher")

    sub.add_parser("undo", help="Revert one synchronous Halbwachs step via pre(state)")

    s_tape = sub.add_parser("tape", help="Show SHA-384 chained Halbwachs step tape")
    s_tape.add_argument("--limit", type=int, default=20)

    s_snap = sub.add_parser("snapshot", help="Capture 1280x720 PNG + C99 S_XOR_D pixel diff")
    s_snap.add_argument("--out", default="", help="Optional PNG output path")

    s_exp = sub.add_parser("export-pt2", help="Compile full deck -> C:\\PT\\AGYLIVE.PTP + AGYOBS.ACC")
    s_exp.add_argument("--pt2-root", default="", help="Optional custom PT2 root directory")

    sub.add_parser("reset", help="Reset Agent GEM+PT Navigator to clean defaults")

    s_av = sub.add_parser(
        "aes-vdi",
        help="Launch or live-control Antigravity's own C99 AES + VDI 3.1 Presentation Team Window over 0o600 AF_UNIX RPC",
    )
    s_av.add_argument(
        "av_action",
        choices=["launch", "ping", "state", "goto", "compose", "slide-add", "annotate", "undo", "clear-ann", "note", "window", "vdi", "export", "save", "load", "gather-formulas", "verify"],
        help="Action on Antigravity's dedicated C99 AES + VDI 3.1 Presentation Team window",
    )
    s_av.add_argument("av_arg", nargs="?", default="", help="Slide/note/op/format argument")
    s_av.add_argument("--title", default=None)
    s_av.add_argument("--subtitle", default=None)
    s_av.add_argument("--layout", choices=["brief", "diagram", "compare"], default=None)
    s_av.add_argument("--bullets", default=None, help="Pipe-delimited bullets")
    s_av.add_argument("--bars", default=None, help="Comma-delimited bars Label:0.9:blue")
    s_av.add_argument("--kind", default="rfbox", help="Annotation kind: bar|rfbox|circle|pline|arrow|text")
    s_av.add_argument("--x", type=float, default=0.15)
    s_av.add_argument("--y", type=float, default=0.25)
    s_av.add_argument("--w", type=float, default=0.28)
    s_av.add_argument("--h", type=float, default=0.16)
    s_av.add_argument("--color", default="pink")
    s_av.add_argument("--label", default="AGY")
    s_av.add_argument("--role", default="pt_stage", help="AES window role: pt_stage|vdi_insp|desk_acc|sorter")
    s_av.add_argument("--driver", default=None, choices=["screen", "mono"])
    s_av.add_argument("--theme", default=None, choices=["obsidian", "classic"])
    s_av.add_argument("--out", default="", help="Output file or directory path")
    s_av.add_argument("--session", default="antigravity", help="Optional session ID on launch")
    s_av.add_argument("--spec-json", default="", help="Full JSON payload for compose/slide-add")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    spath = Path(args.socket) if args.socket else default_socket_path()

    if args.cmd == "launch":
        from .gem_agent_pt_shell import launch_agent_gem_pt_window

        launch_agent_gem_pt_window(session_id=args.session, socket_path=spath, auto_load_desk=bool(args.restore))
        return 0

    if args.cmd == "aes-vdi":
        from .gem_aes_vdi_wm import (
            GemAesVdiDesktop,
            default_agy_aes_vdi_socket_path,
            open_aes_vdi_presentation_window,
            send_agy_aes_vdi_rpc,
        )
        from .gem_panel_pt import extract_panel_pt_bundle

        av_sock = Path(args.socket) if args.socket else default_agy_aes_vdi_socket_path()
        act = str(args.av_action)
        if act == "launch":
            b = extract_panel_pt_bundle("antigravity", events=[], session_id=args.session or "antigravity")
            open_aes_vdi_presentation_window(
                app_id="antigravity",
                bundle=b,
                start_rpc=True,
                socket_path=av_sock,
                standalone_main=True,
            )
            return 0
        if act == "verify":
            b = extract_panel_pt_bundle("antigravity", events=[], session_id=args.session or "antigravity")
            desk = GemAesVdiDesktop(width=1200, height=740, app_id="antigravity", bundle=b)
            r1 = desk.execute_agent_verb("note", {"text": "Antigravity C99 AES+VDI self-check OK"})
            r2 = desk.execute_agent_verb("annotate", {"kind": "rfbox", "x": 0.14, "y": 0.24, "w": 0.30, "h": 0.18, "color": "pink", "label": "AGY VERIFIED"})
            r3 = desk.execute_agent_verb("window", {"op": "cascade"})
            res = {"ok": bool(r1.get("ok") and r2.get("ok") and r3.get("ok")), "state": r3.get("state")}
            print(json.dumps(res, indent=2) if args.as_json else f"PASS Antigravity AES+VDI Window: slides={res['state']['slide_count']} sha384={res['state']['framebuffer_sha384'][:16]}")
            return 0 if res["ok"] else 1

        av_verb = act.replace("-", "_")
        av_params: dict[str, Any] = {}
        if av_verb == "clear_ann":
            av_verb = "clear_annotations"
        elif av_verb == "goto":
            av_params = {"slide": args.av_arg or "next"}
        elif av_verb == "note":
            av_params = {"text": args.av_arg}
        elif av_verb in ("compose", "slide_add"):
            av_params = _load_spec_patch(args)
        elif av_verb == "annotate":
            av_params = {"kind": args.kind, "x": args.x, "y": args.y, "w": args.w, "h": args.h, "color": args.color, "label": args.label}
        elif av_verb == "window":
            av_params = {"op": args.av_arg or "cascade", "role": args.role}
        elif av_verb == "vdi":
            if args.driver:
                av_params["driver"] = args.driver
            if args.theme:
                av_params["theme"] = args.theme
            if args.av_arg in ("const", "about"):
                av_params["alert"] = args.av_arg
        elif av_verb == "export":
            av_params = {"format": args.av_arg or "png"}
            if args.out:
                av_params["out_path"] = args.out
        elif av_verb in ("save", "load") and args.out:
            av_params = {"path": args.out}
        elif av_verb == "gather_formulas":
            av_params = {"export": bool(args.out or args.av_arg == "export")}
            if args.out:
                av_params["out_path"] = args.out

        resp = send_agy_aes_vdi_rpc(av_verb, av_params, socket_path=av_sock)
        print(json.dumps(resp, indent=2) if args.as_json else (f"OK [{av_verb}] app=antigravity" if resp.get("ok") else f"ERROR: {resp.get('error')}"))
        return 0 if resp.get("ok") else 1

    verb = ""
    params: dict[str, Any] = {}

    if args.cmd in ("ping", "state", "undo", "reset", "merge-clear", "vault-refresh", "deck-list"):
        verb = args.cmd.replace("-", "_")
    elif args.cmd == "tree":
        verb = "tree"
        params = {"ascii": bool(args.ascii or not args.as_json)}
    elif args.cmd == "goto":
        verb = "goto"
        params = {"slide": args.slide, "note": args.note}
    elif args.cmd == "focus":
        verb = "focus"
        params = {"target": args.target, "note": args.note}
    elif args.cmd == "click":
        verb = "click"
        params = {"target": args.target}
    elif args.cmd == "select":
        verb = "select"
        params = {"seq": args.seq}
    elif args.cmd == "merge":
        verb = "merge"
        params = {"seqs": args.seqs, "replace": bool(args.replace)}
    elif args.cmd == "probe":
        verb = "probe"
        params = {"kind": args.kind}
    elif args.cmd == "annotate":
        verb = "annotate"
        params = {
            "kind": args.kind,
            "x": args.x,
            "y": args.y,
            "w": args.w,
            "h": args.h,
            "color": args.color,
            "label": args.label,
        }
        if args.slide:
            params["slide"] = args.slide
        if args.x2 is not None:
            params["x2"] = args.x2
        if args.y2 is not None:
            params["y2"] = args.y2
    elif args.cmd == "clear-ann":
        verb = "clear_annotations"
        params = {"all": bool(args.all)}
        if args.slide:
            params["slide"] = args.slide
    elif args.cmd == "compose":
        verb = "compose_slide"
        params = _load_spec_patch(args)
    elif args.cmd == "deck-add":
        verb = "deck_add"
        params = _load_spec_patch(args)
    elif args.cmd == "deck-goto":
        verb = "deck_goto"
        params = {"index": args.index, "note": args.note}
    elif args.cmd == "deck-delete":
        verb = "deck_delete"
        params = {"index": args.index}
    elif args.cmd == "kloster":
        verb = "kloster_probe"
        params = {
            "probs": _parse_probs(args.probs),
            "tau": args.tau,
            "tau_max": args.tau_max,
            "label": args.label,
            "push_to_trace": bool(args.push),
        }
    elif args.cmd == "repo-radar":
        verb = "repo_radar"
        if args.path:
            params["path"] = args.path
    elif args.cmd == "load-session":
        verb = "load_session"
        params = {"path": args.path, "limit": args.limit}
    elif args.cmd == "save-desk":
        verb = "save_desk"
        if args.path:
            params["path"] = args.path
    elif args.cmd == "load-desk":
        verb = "load_desk"
        if args.path:
            params["path"] = args.path
    elif args.cmd == "export-pdf":
        verb = "export_pdf"
        params = {"mode": args.mode}
        if args.out:
            params["out_path"] = args.out
    elif args.cmd == "tour":
        verb = "tour"
        params = {"delay_ms": args.delay_ms}
        if args.steps_json:
            params["steps"] = json.loads(args.steps_json)
    elif args.cmd == "vault-project":
        verb = "vault_project"
        params = {"idea_id": args.idea_id}
    elif args.cmd == "mono":
        verb = "mono"
        bval = _parse_bool_toggle(args.mode)
        if bval is not None:
            params["enabled"] = bval
    elif args.cmd == "xor-overlay":
        verb = "xor_overlay"
        bval = _parse_bool_toggle(args.mode)
        if bval is not None:
            params["enabled"] = bval
    elif args.cmd == "desk-da":
        verb = "desk_da"
        bval = _parse_bool_toggle(args.mode)
        if bval is not None:
            params["open"] = bval
    elif args.cmd == "note":
        verb = "note"
        params = {"text": args.text}
    elif args.cmd == "tape":
        verb = "tape"
        params = {"limit": args.limit}
    elif args.cmd == "snapshot":
        verb = "snapshot"
        if args.out:
            params["out_path"] = args.out
    elif args.cmd == "export-pt2":
        verb = "export_pt2"
        if args.pt2_root:
            params["pt2_root"] = args.pt2_root

    resp = send_agent_pt_rpc(verb, params, socket_path=spath)
    if args.as_json:
        print(json.dumps(resp, indent=2))
    else:
        if not resp.get("ok"):
            print(f"ERROR: {resp.get('error', 'unknown error')}", file=sys.stderr)
            return 1
        if verb == "tree" and resp.get("ascii"):
            print(resp["ascii"])
        elif verb == "snapshot":
            xd = resp.get("xor_diff", {})
            print(
                f"SNAPSHOT OK -> {resp['png_path']} ({resp['width']}x{resp['height']}, "
                f"XOR changed={xd.get('changed_pixels', 0)} px [{xd.get('changed_pct', 0):.2f}%], "
                f"diff={xd.get('xor_ms', 0):.2f} ms, backend={xd.get('backend', '?')})"
            )
        elif verb == "export_pt2":
            rec = resp.get("receipt", {})
            print(
                f"EXPORT PT2 OK -> {rec.get('dos_open_path')} ({rec.get('slide_count')} slides, "
                f"-{rec.get('dedup_pct')}% VDI dedup, ACC={rec.get('acc_size_bytes')} B, "
                f"SHA-384={str(rec.get('receipt_sha384', ''))[:16]})"
            )
        elif verb == "export_pdf":
            print(
                f"EXPORT PDF OK -> {resp['pdf_path']} ({resp['pages']} pages, {resp['bytes']:,} B, "
                f"SHA-384={resp['sha384'][:16]})"
            )
        elif verb == "deck_list":
            for s in resp.get("slides", []):
                mark = "*" if s.get("active") else " "
                print(f"{mark} D{s['index']:02d} [{s['layout']:7s}] {s['title']}")
        elif verb == "tape":
            for e in resp.get("entries", []):
                print(f"t={e['t']:03d} [{e['verb']:14s}] {e['summary']}  ({e['step_hash'][:12]})")
        else:
            step = resp.get("step")
            if isinstance(step, dict):
                print(f"OK t={step['t']:03d} [{step['verb']}] {step['summary']}  (sha384={step['step_hash'][:12]})")
            else:
                print(json.dumps(resp, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
