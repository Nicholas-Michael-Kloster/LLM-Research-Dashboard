#!/usr/bin/env python3
"""gemroots: mine a gemdis listing for extra code roots.

Finds DOS INT 21h AH=25h (set interrupt vector) sites and recovers the
handler offset (DX) and segment (DS) from the preceding instructions.
`push cs; pop ds` (or mov ds,cs via a register) means the handler is in
the current code segment. Emits roots JSON for `gemdis.py --roots`.

Usage: gemroots.py disasm.txt OUT.json
"""
import json, re, sys
from pathlib import Path

LINE = re.compile(r"^([0-9a-f]{6})  ([0-9a-f]+)\s+(.*)$")


def main():
    rows = []
    for ln in Path(sys.argv[1]).read_text().splitlines():
        m = LINE.match(ln)
        if m:
            rows.append((int(m.group(1), 16), m.group(3).strip()))
    roots = []
    for i, (addr, text) in enumerate(rows):
        if text != "int 0x21":
            continue
        ah = dx = None
        cs_ds = False
        seg_imm = None
        for j in range(i - 1, max(-1, i - 14), -1):
            t = rows[j][1]
            m = re.match(r"mov ah, 0x([0-9a-f]+)$", t)
            if m and ah is None:
                ah = int(m.group(1), 16)
            m = re.match(r"mov dx, 0x([0-9a-f]+)$", t)
            if m and dx is None:
                dx = int(m.group(1), 16)
            if t in ("push cs", "pop ds"):
                cs_ds = True
            m = re.match(r"mov ax, cs$", t)
            if m:
                cs_ds = True
            m = re.match(r"mov ax, 0x([0-9a-f]+)$", t)
            if m and seg_imm is None:
                seg_imm = int(m.group(1), 16)
        if ah != 0x25 or dx is None:
            continue
        if cs_ds:
            roots.append({"seg": "cs", "off": dx, "why": f"vector@{addr:#x}"})
        elif seg_imm is not None:
            roots.append({"seg": seg_imm, "off": dx,
                          "why": f"vector@{addr:#x}"})
        else:
            roots.append({"seg": "unknown", "off": dx,
                          "why": f"vector@{addr:#x}"})
    Path(sys.argv[2]).write_text(json.dumps(roots, indent=1))
    print(json.dumps(roots, indent=1))


if __name__ == "__main__":
    main()
