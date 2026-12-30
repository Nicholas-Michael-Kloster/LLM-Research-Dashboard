r"""0-Token CLI Controller for Antigravity's Agent-Navigable GEM + Presentation Team.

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


def _parse_bool_toggle(val: str | None) -> bool | None:
    if val is None:
        return None
    s = val.strip().lower()
    if s in ("on", "true", "1", "yes", "open"):
        return True
    if s in ("off", "false", "0", "no", "close"):
        return False
    return None


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="gem-agent-pt",
        description="Navigate Antigravity's live GEM + Presentation Team cockpit via local AF_UNIX RPC.",
    )
    p.add_argument("--socket", type=str, default="", help="Override AF_UNIX socket path")
    p.add_argument("--json", action="store_true", dest="as_json", help="Emit full JSON response")

    sub = p.add_subparsers(dest="cmd", required=True)

    s_launch = sub.add_parser("launch", help="Launch live shared GTK3 Antigravity GEM+PT Navigator window")
    s_launch.add_argument("--session", default="antigravity_gem_pt", help="Session ID")

    sub.add_parser("ping", help="Check live Navigator socket and C99 backend")
    sub.add_parser("state", help="Inspect current slide, focus, merge state, and summary")

    s_tree = sub.add_parser("tree", help="Inspect flat Balma Ch. 2 AES OBJECT tree")
    s_tree.add_argument("--ascii", action="store_true", help="Print <=80-col ASCII OBJECT table")

    s_goto = sub.add_parser("goto", help="Switch active slide (1-8 or slide slug)")
    s_goto.add_argument("slide", help="Slide index 1..8 or slug (object_map, trace_merge, optics, ...)")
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

    s_comp = sub.add_parser("compose", help="Author Slide 06 (Agent VDI Canvas) live")
    s_comp.add_argument("--kicker", default=None)
    s_comp.add_argument("--title", default=None)
    s_comp.add_argument("--subtitle", default=None)
    s_comp.add_argument("--bullets", default=None, help="Pipe-delimited bullets: 'A|B|C'")
    s_comp.add_argument("--bars", default=None, help="Comma-delimited bars: 'Label:0.9:blue,Label2:0.6:pink'")
    s_comp.add_argument("--footer", default=None)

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

    s_exp = sub.add_parser("export-pt2", help="Compile 8 slides -> C:\\PT\\AGYLIVE.PTP + AGYOBS.ACC")
    s_exp.add_argument("--pt2-root", default="", help="Optional custom PT2 root directory")

    sub.add_parser("reset", help="Reset Agent GEM+PT Navigator to clean defaults")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    spath = Path(args.socket) if args.socket else default_socket_path()

    if args.cmd == "launch":
        from .gem_agent_pt_shell import launch_agent_gem_pt_window

        launch_agent_gem_pt_window(session_id=args.session, socket_path=spath)
        return 0

    verb = ""
    params: dict[str, Any] = {}

    if args.cmd in ("ping", "state", "undo", "reset", "merge-clear", "vault-refresh"):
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
        if args.kicker is not None:
            params["kicker"] = args.kicker
        if args.title is not None:
            params["title"] = args.title
        if args.subtitle is not None:
            params["subtitle"] = args.subtitle
        if args.bullets is not None:
            params["bullets"] = [b.strip() for b in args.bullets.split("|") if b.strip()]
        if args.bars is not None:
            params["bars"] = _parse_bars(args.bars)
        if args.footer is not None:
            params["footer"] = args.footer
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
