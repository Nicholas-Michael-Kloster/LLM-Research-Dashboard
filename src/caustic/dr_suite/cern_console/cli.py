#!/usr/bin/env python3
"""Command-line access to the same CERN evidence and logical protocol models."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from build import APP_ROOT, verify_hdl
from protocols import decode_lcb_frame, decode_star_stream
from server import EvidenceStore


def load_catalog() -> dict:
    return EvidenceStore().catalog


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    lcb = subcommands.add_parser("lcb", help="Decode one logical LCB symbol pair")
    lcb.add_argument("first", help="First 8-bit symbol in hexadecimal")
    lcb.add_argument("second", help="Second 8-bit symbol in hexadecimal")
    lcb.add_argument("--asic", choices=("ABC", "HCC"), default="ABC")
    lcb.add_argument("--hcc-id", type=int, default=5)
    star = subcommands.add_parser("star", help="Decode STAR/Flink hexadecimal nibbles")
    star.add_argument("symbols", nargs="+", help="One hexadecimal nibble per symbol")
    search = subcommands.add_parser("search", help="Search all catalogue entries")
    search.add_argument("query", nargs="?", default="")
    search.add_argument("--complexity", type=int, choices=(1, 2, 3, 4))
    search.add_argument("--topic")
    search.add_argument("--limit", type=int, default=20)
    subcommands.add_parser("verify", help="Verify catalog identity and source protocol mappings")
    args = parser.parse_args()

    if args.command == "lcb":
        result = decode_lcb_frame(args.first, args.second, hcc_id=args.hcc_id, asic=args.asic)
    elif args.command == "star":
        result = decode_star_stream(args.symbols)
    elif args.command == "search":
        if args.limit < 1 or args.limit > 200:
            parser.error("limit must be between 1 and 200")
        query = args.query.casefold()
        results = []
        for entry in load_catalog()["entries"]:
            if args.complexity and entry["complexity"] != args.complexity:
                continue
            if args.topic and args.topic.casefold() not in {topic.casefold() for topic in entry["topics"]}:
                continue
            haystack = " ".join((entry["path"], entry["what"], entry["why"], *entry["topics"])).casefold()
            if query and query not in haystack:
                continue
            results.append({key: entry[key] for key in ("id", "path", "complexity", "novelty", "color", "purpose", "bytes")})
            if len(results) == args.limit:
                break
        result = {"count": len(results), "limit": args.limit, "results": results}
    else:
        store = EvidenceStore()
        protocol_sources = verify_hdl(store.root)
        result = store.health()
        result["protocol_sources_verified"] = len(protocol_sources)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
