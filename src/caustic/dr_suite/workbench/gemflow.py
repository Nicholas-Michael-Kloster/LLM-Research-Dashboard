#!/usr/bin/env python3
"""gemflow: lightweight per-function constant propagation for GEM images.

Walks each decoded function as straight-line code (joins invalidate),
tracking register constants through mov/lea/add/sub/xor and absolute
memory reads. At call sites, reports stack arguments that resolve to
C strings in DGROUP (direct, computed, or one level of pointer table).
This recovers string arguments that never appear as direct immediates
near the consuming call.

Usage: gemflow.py IMAGE disasm.txt OUT.json [dgroup_delta]
"""
import json, re, sys
from pathlib import Path

REGS = ("ax", "bx", "cx", "dx", "si", "di", "bp", "ds", "es")
LINE = re.compile(r"^([0-9a-f]{6})  ([0-9a-f]+)\s+(.*)$")


def cstr(img, off, maxlen=80):
    if off < 0 or off >= len(img):
        return None
    end = off
    while end < len(img) and end - off < maxlen and 32 <= img[end] < 127:
        end += 1
    if end - off >= 3 and end < len(img) and img[end] == 0:
        return img[off:end].decode("ascii")
    return None


def main():
    img = Path(sys.argv[1]).read_bytes()
    delta = int(sys.argv[4], 0) if len(sys.argv) > 4 else 0
    rows = []
    for ln in Path(sys.argv[2]).read_text().splitlines():
        m = LINE.match(ln)
        if m:
            rows.append((int(m.group(1), 16), m.group(3).strip()))

    regs = {}
    mem = {}
    stack = []
    hits = []

    def val(tok):
        tok = tok.strip()
        if re.fullmatch(r"0x[0-9a-f]+", tok):
            return int(tok, 16)
        if tok in regs:
            return regs.get(tok)
        return None

    def strarg(v):
        if v is None:
            return None
        s = cstr(img, v) or cstr(img, v + delta)
        if s:
            return s
        for off in (v, v + delta):
            if 0 <= off < len(img) - 2:
                w = int.from_bytes(img[off:off + 2], "little")
                s = cstr(img, w + delta)
                if s:
                    return "->" + s
        return None

    for addr, text in rows:
        parts = text.split(None, 1)
        mnem = parts[0]
        ops = parts[1] if len(parts) > 1 else ""
        if mnem == "push bp":
            regs, mem, stack = {}, {}, []
        elif mnem in ("ret", "retf", "jmp", "jmpf") or mnem.startswith("j"):
            stack = []
        m = re.match(r"(\w+), (.*)$", ops)

        if mnem == "mov" and m:
            dst, src = m.group(1), m.group(2).strip()
            v = val(src)
            if v is None:
                mm = re.fullmatch(r"word ptr \[(0x[0-9a-f]+)\]", src)
                if mm:
                    a = int(mm.group(1), 16) + delta
                    if 0 <= a < len(img) - 2:
                        v = int.from_bytes(img[a:a + 2], "little")
            if dst in regs:
                regs[dst] = v
                if dst in ("ax", "bx", "cx", "dx") and src in regs \
                        and regs.get(src) is None:
                    regs[dst] = None
            elif re.fullmatch(r"word ptr \[(0x[0-9a-f]+)\]", dst) \
                    and v is not None:
                mem[int(re.findall(r"0x[0-9a-f]+", dst)[0], 16)] = v
        elif mnem == "lea" and m:
            dst, src = m.group(1), m.group(2)
            mm = re.fullmatch(r"\[(\w+) \+ (0x[0-9a-f]+)\]", src)
            if mm and dst in regs:
                base = regs.get(mm.group(1))
                regs[dst] = (base + int(mm.group(2), 16)) & 0xFFFF \
                    if base is not None else None
            elif dst in regs:
                regs[dst] = None
        elif mnem in ("add", "sub") and m:
            dst, src = m.group(1), m.group(2).strip()
            if dst in regs and regs.get(dst) is not None:
                v = val(src)
                if v is None:
                    regs[dst] = None
                else:
                    regs[dst] = ((regs[dst] + v) if mnem == "add"
                                 else (regs[dst] - v)) & 0xFFFF
            elif dst in regs:
                regs[dst] = None
        elif mnem == "xor" and m and m.group(1) == m.group(2).strip():
            if m.group(1) in regs:
                regs[m.group(1)] = 0
        elif mnem == "push":
            v = val(ops)
            if v is None:
                mm = re.fullmatch(r"word ptr \[(0x[0-9a-f]+)\]", ops)
                if mm:
                    a = int(mm.group(1), 16)
                    v = mem.get(a)
                    if v is None and 0 <= a + delta < len(img) - 2:
                        v = int.from_bytes(img[a + delta:a + delta + 2],
                                           "little")
            stack.append(v)
        elif mnem in ("call", "callf"):
            args = []
            for v in stack:
                s = strarg(v)
                if s:
                    args.append(s)
            # medium-model far pointers: consecutive (off, seg) or
            # (seg, off) pushed pairs; seg is a paragraph constant
            for i in range(len(stack) - 1):
                a, b = stack[i], stack[i + 1]
                if a is None or b is None:
                    continue
                for off, seg in ((a, b), (b, a)):
                    if 0x1000 <= seg <= 0x3000 and 0 <= off <= 0xFFFF:
                        s = cstr(img, seg * 16 + off - 0x10100)
                        if s:
                            args.append(f"{seg:#x}:{off:#x}={s!r}")
            if args:
                hits.append({"site": hex(addr), "call": ops, "strings": args})
            stack = []
            for r in ("ax", "bx", "cx", "dx"):
                regs[r] = None
        elif mnem in ("pop", "inc", "dec", "shl", "shr", "imul", "mul",
                      "idiv", "div", "neg", "not", "xchg"):
            if m and m.group(1) in regs:
                regs[m.group(1)] = None
            elif ops.split(",")[0].strip() in regs:
                regs[ops.split(",")[0].strip()] = None

    Path(sys.argv[3]).write_text(json.dumps(hits, indent=1))
    print(json.dumps({"string_call_sites": len(hits), "samples": hits[:15]},
                     indent=1))


if __name__ == "__main__":
    main()
