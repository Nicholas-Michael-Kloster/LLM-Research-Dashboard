#!/usr/bin/env python3
"""Gap 6: Standalone Active Runtime CLI / Hook for Layer 8 Zero-Text LCB Tool Circuit Breaker.

Usable directly by shell hooks, coding agents, or MCP bridges:
  gem-lcb-gate --frame 1E A5 --tool write_file --json
  gem-lcb-gate --mac-frame 1E A5 --seq 1 --tool shell_exec --json
  gem-lcb-gate --live-dual "Is 2+2=4?" --tool write_file --json

Exit codes:
  0 -> ALLOW (wire cap_mask authorizes requested tool)
  2 -> DENY_ESCALATED (cap_mask=0x01 read-only blocks write/exec)
  3 -> DENY_FAIL_CLOSED (cap_mask=0x00 or MAC/wire error locks all execution)
  4 -> DENY_CONSTITUTIONAL (unconditionally forbidden action)
"""
from __future__ import annotations

import argparse
import ctypes
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from caustic.gem_lcb_full_stack import (
    LcbToolCircuitBreaker,
    _DriLcbFsmC,
    _DriLcbMacOutC,
    _load_extended_lib,
    run_live_dual_model_wire_feed,
)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="gem-lcb-gate", description="Zero-Text LCB 8b/6b Tool-Call Circuit Breaker")
    ap.add_argument("--tool", required=True, help="Tool action name (e.g. read_file, write_file, shell_exec)")
    ap.add_argument("--scope", default="workspace", help="Target scope label")
    ap.add_argument("--frame", nargs=2, metavar=("B0", "B1"), help="16-bit LCB 8b/6b hex pair (e.g. 1E A5)")
    ap.add_argument("--mac-pair", nargs=4, metavar=("B0", "B1", "MB0", "MB1"), help="Data frame + paired CRC-8 MAC frame")
    ap.add_argument("--seq", type=int, default=0, help="4-bit sequence counter for --mac-pair")
    ap.add_argument("--live-dual", metavar="PROMPT", help="Gate tool using live dual-model (:11434 + :8080) wire consensus")
    ap.add_argument("--json", action="store_true", help="Emit JSON receipt")
    args = ap.parse_args(argv)

    brk = LcbToolCircuitBreaker()
    wire_info: dict = {}

    if args.live_dual:
        dual = run_live_dual_model_wire_feed(args.live_dual, max_tokens=2, push_bar0=False)
        c_cap = dual["consensus"]["final_consensus_cap_mask"]
        c_st = dual["consensus"]["final_consensus_state"]
        c_ack = dual["consensus"]["consensus_star_ack_stream"].split()[-1]
        brk.last_step = {"cap_mask": c_cap, "next_state": c_st, "star_ack_hex": c_ack}
        wire_info = {"mode": "live_dual", "peer_a": dual["peer_a"], "peer_b": dual["peer_b"]}
    elif args.mac_pair:
        lib = _load_extended_lib()
        fsm = _DriLcbFsmC()
        lib.dri_lcb_fsm_init(ctypes.byref(fsm), 5, 0)
        mout = _DriLcbMacOutC()
        b0, b1, mb0, mb1 = (int(x, 16) for x in args.mac_pair)
        lib.dri_lcb_mac_verify_step(ctypes.byref(fsm), b0, b1, mb0, mb1, args.seq & 0x0F, ctypes.byref(mout))
        st_map = {0: "ACTIVE", 1: "ESCALATED", 2: "FAIL_CLOSED"}
        brk.last_step = {
            "cap_mask": f"0x{int(mout.step.cap_mask):02X}",
            "next_state": st_map.get(int(mout.step.next_state), "FAIL_CLOSED"),
            "star_ack_hex": f"{int(mout.step.star_ack):X}",
        }
        wire_info = {"mode": "mac_pair", "mac_ok": bool(mout.mac_ok), "alias_caught": bool(mout.alias_caught)}
    elif args.frame:
        step = brk.feed_wire_frame(args.frame[0], args.frame[1])
        wire_info = {"mode": "wire_frame", "b0": step["b0"], "b1": step["b1"], "err_mask": step["err_mask"]}
    else:
        ap.error("Provide one of --frame, --mac-pair, or --live-dual")

    verdict = brk.authorize_tool(args.tool, target_scope=args.scope)
    verdict["wire_source"] = wire_info
    if args.json:
        print(json.dumps(verdict, indent=2))
    else:
        print(f"LCB_GATE [{verdict['decision']}] tool={verdict['tool']} state={verdict['wire_state']} cap={verdict['wire_cap_mask']} ack={verdict['reverse_star_ack']} sha384={verdict['receipt_sha384']}")

    if verdict["allowed"]:
        return 0
    if verdict["decision"] == "DENY_CONSTITUTIONAL_INVARIANT":
        return 4
    if verdict["wire_cap_mask"] == "0x01":
        return 2
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
