#!/usr/bin/env python3
"""Opt-in Atelier XTEST replay and userspace Summa serial demonstrations."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from atelier import PROFILES, axis_lines
from system.summa import firmware_pair
from system.xtest import XTestInput

KEYSYM_NAMES = {
    " ": "space", "Enter": "Return", "Esc": "Escape", "Backspace": "BackSpace",
    "Delete": "Delete", "Tab": "Tab", "Control": "Control_L", "Shift": "Shift_L",
    "Alt": "Alt_L", "ArrowLeft": "Left", "ArrowRight": "Right", "ArrowUp": "Up", "ArrowDown": "Down",
}


def replay_events(document: dict, backend: XTestInput, limit: int = 5000) -> int:
    events = document.get("events", [])
    if not isinstance(events, list):
        raise ValueError("Atelier event document must contain an events list")
    if len(events) > limit:
        raise ValueError(f"Replay exceeds the {limit}-event safety limit")
    emitted = 0
    for event in events:
        kind = event.get("type")
        detail = event.get("detail", {})
        if kind and kind.startswith("locator."):
            cursor = event.get("cursor", {})
            backend.move(round(cursor.get("x", 0)), round(cursor.get("y", 0)))
            if kind == "locator.down":
                backend.button(1, True)
            elif kind == "locator.up":
                backend.button(1, False)
            emitted += 1
        elif kind == "key.down":
            key = str(detail.get("key", ""))
            keysym = KEYSYM_NAMES.get(key, key)
            if not keysym or key in {"CapsLock", "F2", "F3", "F4"}:
                continue
            backend.key(keysym, True)
            backend.key(keysym, False)
            emitted += 1
        elif kind == "modifier":
            name = detail.get("modifier")
            if name in {"control", "shift", "alt"}:
                keysym = {"control": "Control_L", "shift": "Shift_L", "alt": "Alt_L"}[name]
                backend.key(keysym, bool(detail.get("active")))
                emitted += 1
        elif kind == "wheel":
            backend.button(5 if detail.get("zoom", 100) < 100 else 4, True)
            backend.button(5 if detail.get("zoom", 100) < 100 else 4, False)
            emitted += 1
    return emitted


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--display", help="X11 display; defaults to DISPLAY")
    parser.add_argument("--emit", action="store_true", help="Actually emit XTEST events; default is a dry-run plan")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("demo", help="Harmless motion, button, and Shift demonstration")
    replay = subcommands.add_parser("replay", help="Replay an Atelier input-events JSON file")
    replay.add_argument("file", type=Path)
    replay.add_argument("--limit", type=int, default=5000)
    serial = subcommands.add_parser("serial-demo", help="Run the userspace Summa firmware and driver")
    serial.add_argument("--profile", choices=tuple(PROFILES), default="mm1201")
    serial.add_argument("--x11", action="store_true", help="Also map the received packet to XTEST")
    args = parser.parse_args()
    with XTestInput(args.display, emit=args.emit) as backend:
        if args.command == "demo":
            backend.move(10, 20)
            backend.relative(5, 5)
            backend.button(1, True)
            backend.button(1, False)
            backend.key("Shift_L", True)
            backend.key("Shift_L", False)
        elif args.command == "replay":
            document = json.loads(args.file.read_text())
            count = replay_events(document, backend, args.limit)
            print(f"Processed {count} logical input events")
        else:
            firmware, driver = firmware_pair(PROFILES[args.profile])
            try:
                firmware.firmware.move(0.25, 0.5, 0)
                driver.initialize()
                packet = driver.read_packet()
                print(json.dumps({"serial_packet": packet, "profile": args.profile}, sort_keys=True))
                if args.x11:
                    x_lines, y_lines = axis_lines(firmware.firmware.profile, firmware.firmware.x_lpi, firmware.firmware.y_lpi)
                    backend.move(round(packet["x"] / x_lines * 960), round(packet["y"] / y_lines * 640))
                    backend.button(1, bool(packet["buttons"] & 1))
            finally:
                driver.close()
                firmware.close()
        print(backend.plan())


if __name__ == "__main__":
    main()
