#!/usr/bin/env python3
"""gemc: prototype structured pseudocode emitter for gemdis listings.

Not a full decompiler: a linear lifter for one function that understands
the DRI C conventions recovered in this project:
  - prologue/epilogue elision
  - [bp+4],[bp+6],... -> arg names; [bp-N] -> local_N
  - push/call sequences -> C-style call statements with argument lists
  - absolute DS refs -> global names, with string labels from datarefs
  - return register AX propagated to `return` when obvious

Usage: gemc.py IMAGE disasm.txt datarefs.json FUNC_HEX [dgroup_delta]
"""
import json, re, sys
from pathlib import Path

LINE = re.compile(r"^([0-9a-f]{6})  ([0-9a-f]+)\s+(.*)$")


def main():
    img = Path(sys.argv[1]).read_bytes()
    delta = int(sys.argv[5], 0) if len(sys.argv) > 5 else 0
    target = int(sys.argv[4], 0)
    refs = json.loads(Path(sys.argv[3]).read_text())
    strmap = {}
    for r in refs:
        v = int(r["val"], 16)
        off = v + delta
        if 0 <= off < len(img):
            end = off
            while end < len(img) and end - off < 60 and 32 <= img[end] < 127:
                end += 1
            if end - off >= 3 and img[end] == 0:
                strmap[int(r["src"], 16)] = img[off:end].decode()

    rows = []
    for ln in Path(sys.argv[2]).read_text().splitlines():
        m = LINE.match(ln)
        if m:
            rows.append((int(m.group(1), 16), m.group(3).strip()))
    idx = {a: i for i, (a, _) in enumerate(rows)}
    if target not in idx:
        raise SystemExit("function offset not in listing")
    body = []
    for i in range(idx[target], len(rows)):
        addr, text = rows[i]
        if i > idx[target] and text == "push bp" and body and \
                any(t.startswith("ret") for _, t in body[-3:]):
            break
        body.append((addr, text))
        if text.startswith("ret") and i + 1 < len(rows) and \
                rows[i + 1][1] in ("push bp",):
            break

    def operand_name(tok):
        tok = tok.strip()
        m = re.fullmatch(r"word ptr \[bp \+ (0x[0-9a-f]+|\d+)\]", tok)
        if m:
            n = int(m.group(1), 0)
            return f"arg{n//2 - 1}"
        m = re.fullmatch(r"word ptr \[bp - (0x[0-9a-f]+|\d+)\]", tok)
        if m:
            return f"local_{int(m.group(1), 0):x}"
        m = re.fullmatch(r"byte ptr \[bp - (0x[0-9a-f]+|\d+)\]", tok)
        if m:
            return f"b_local_{int(m.group(1), 0):x}"
        m = re.fullmatch(r"(?:word|byte) ptr \[(0x[0-9a-f]+)\]", tok)
        if m:
            return f"g_{int(m.group(1), 16):04x}"
        return tok

    out = [f"// function {target:#x} — gemc prototype output"]
    stack = []
    reg = {}
    for addr, text in body:
        if addr in strmap:
            out.append(f"//   {addr:#x}: string \"{strmap[addr]}\"")
        if text in ("push bp", "mov bp, sp") or text.startswith("sub sp") \
                or text in ("mov sp, bp", "pop bp") or text == "ret":
            continue
        mnem, _, ops = text.partition(" ")
        if mnem == "push":
            stack.append(operand_name(ops.replace("word ptr ", "")))
            continue
        if mnem in ("call", "callf"):
            args = ", ".join(reversed(stack))
            stack = []
            out.append(f"  {ops}({args});    // {addr:#x}")
            reg["ax"] = f"{ops}_ret"
            continue
        if mnem in ("pop",):
            if stack:
                stack.pop()
            continue
        m = re.match(r"(\w+), (.*)$", ops)
        if mnem == "mov" and m:
            dst, src = m.group(1), operand_name(m.group(2))
            if dst in ("ax", "bx", "cx", "dx", "si", "di"):
                reg[dst] = src
                out.append(f"  {dst} = {src};    // {addr:#x}")
            else:
                out.append(f"  {operand_name(dst)} = {src};    // {addr:#x}")
            continue
        if mnem == "lea" and m:
            out.append(f"  {m.group(1)} = &{operand_name(m.group(2))};"
                       f"    // {addr:#x}")
            continue
        if mnem in ("cmp", "test", "and", "or", "xor", "add", "sub",
                    "inc", "dec", "shl", "shr"):
            out.append(f"  {text};    // {addr:#x}")
            continue
        if mnem.startswith("j"):
            out.append(f"  {text};    // {addr:#x} (branch)")
            continue
        out.append(f"  {text};    // {addr:#x}")
    print("\n".join(out))


if __name__ == "__main__":
    main()
