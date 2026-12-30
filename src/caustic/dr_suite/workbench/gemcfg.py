#!/usr/bin/env python3
"""gemcfg: basic-block CFG builder and structured pseudocode emitter.

Splits a gemdis function into basic blocks, derives intra-function control
flow, recovers natural loops (while/for) and conditionals, and emits
indented structured pseudocode. Falls back to goto for irreducible flow.

Usage: gemcfg.py disasm.txt FUNC_HEX [datarefs.json IMAGE dgroup_delta]
"""
import json, re, sys
from pathlib import Path

LINE = re.compile(r"^([0-9a-f]{6})  ([0-9a-f]+)\s+(.*)$")
STOP = ("ret", "retf", "iret")


def load_rows(path):
    rows = []
    for ln in Path(path).read_text().splitlines():
        m = LINE.match(ln)
        if m:
            rows.append((int(m.group(1), 16), m.group(3).strip()))
    return rows


class Block:
    def __init__(self, start):
        self.start = start
        self.insns = []           # (addr, text)
        self.succ = []            # (cond, addr) cond: '' 'T' 'F'
        self.loop = False
        self.label = None


def split_blocks(rows, target):
    idx = {a: i for i, (a, _) in enumerate(rows)}
    if target not in idx:
        raise SystemExit("not in listing")
    # collect function body: from target to ret followed by push bp
    body = []
    i0 = idx[target]
    for i in range(i0, len(rows)):
        addr, text = rows[i]
        if i > i0 and text == "push bp":
            break
        body.append((addr, text))
    addrset = set(a for a, _ in body)
    leaders = {target}
    for j, (addr, text) in enumerate(body):
        if j + 1 < len(body) and re.match(r"^(j\w+|callf?|loop)", text):
            leaders.add(body[j + 1][0])
        m = re.match(r"^(j\w+|loop) 0x([0-9a-f]+)$", text)
        if m:
            t = int(m.group(2), 16)
            if t in addrset:
                leaders.add(t)
    blocks = {}
    cur = None
    for addr, text in body:
        if addr in leaders:
            cur = Block(addr)
            blocks[addr] = cur
        if cur is None:
            continue
        cur.insns.append((addr, text))
        if re.match(r"^j\w+|loop", text) or text.startswith("ret"):
            cur = None
    # edges
    ordered = sorted(blocks)
    for b in blocks.values():
        addr, text = b.insns[-1]
        is_branch = bool(re.match(r"^(j\w+|loop)", text))
        if text.startswith("ret"):
            continue
        m = re.match(r"^(j\w+|loop) 0x([0-9a-f]+)$", text)
        nxt = None
        for o in ordered:
            if o > b.start:
                pass
        # fallthrough = first block starting after this block's insns
        fall = None
        for o in ordered:
            if o > addr and blocks[o].start in addrset:
                cand = blocks[o].start
                if all(cand != a or True for a, _ in body):
                    if cand > addr:
                        fall = o
                        break
        if text == "jmp" and m:
            b.succ.append(("", int(m.group(2), 16)))
        elif text == "jmpf" or (text == "jmp" and not m):
            pass
        elif text == "loop" and m:
            b.succ.append(("", int(m.group(2), 16)))
        elif m:  # conditional: fallthrough first then target
            if fall is not None:
                b.succ.append(("F", fall))
            b.succ.append(("T", int(m.group(2), 16)))
        elif fall is not None:
            b.succ.append(("", fall))
    # natural loops: find backedges via reachable target <= start
    return blocks, ordered


INV = {"je": "==", "jne": "!=", "jge": ">=", "jle": "<=",
       "jg": ">", "jl": "<", "jb": "<u", "jae": ">=u",
       "ja": ">u", "jbe": "<=u", "js": "signed", "jns": "not signed"}


def cond_of(text):
    m = re.match(r"(j\w+) 0x([0-9a-f]+)$", text)
    if not m:
        return None
    return f"(flags {INV.get(m.group(1), m.group(1))})"


def structured(blocks, ordered):
    preds = {}
    for o in ordered:
        for _, s in blocks[o].succ:
            preds.setdefault(s, set()).add(o)
    backedges = []  # (header, backblock, cond_text)
    for o in ordered:
        for cond, s in blocks[o].succ:
            if s in blocks and s <= o and o != s:
                backedges.append((s, o, blocks[o].insns[-1][1]))
            if s == o:
                backedges.append((s, o, blocks[o].insns[-1][1]))
    loop_headers = {h for h, _, _ in backedges}

    out = []
    indent = 0
    open_if = []   # pending if-bodies awaiting close at join
    emitted = set()
    pending_goto = {}  # target -> label id

    def emit(s):
        out.append("    " * indent + s)

    for i, o in enumerate(ordered):
        b = blocks[o]
        if o in emitted:
            continue
        if o in loop_headers:
            # wrap contiguous header..backblock as do-while when the
            # backblock's terminating conditional loops back here
            be = [bb for h, bb, _ in backedges if h == o]
            end = max(be)
            emit(f"do {{    // loop {o:#x}..{end:#x}")
            indent += 1
            for j in range(i, len(ordered)):
                o2 = ordered[j]
                if o2 > end or o2 in emitted:
                    break
                emitted.add(o2)
                blk = blocks[o2]
                for addr, text in blk.insns[:-1] if re.match(
                        r"^j\w+|loop", blk.insns[-1][1]) else blk.insns:
                    emit(text + f";    // {addr:#x}")
                last = blk.insns[-1][1]
                if re.match(r"^j\w+|loop", last):
                    tgt = int(last.split()[-1], 16)
                    if tgt == o and re.match(r"^(jne|jge|jle|jg|jl|jb|jae|ja|"
                                             r"jbe)", last):
                        emit(f"}} while ({cond_of(last)});    // {last}")
                        indent -= 1
                    else:
                        emit(f"if ({cond_of(last)}) break;    // {last}")
                        if o2 != end:
                            pass
                        if o2 == end:
                            emit("} while (true);")
                            indent -= 1
            continue
        # regular block
        emitted.add(o)
        body = b.insns[:-1] if (b.succ and b.succ[0][0] in ("T", "F") and
                                b.insns and
                                re.match(r"^j\w+", b.insns[-1][1])
                                and len(b.succ) == 2) else (
            b.insns if not (b.succ and b.succ[0][0] == "") else b.insns[:-1]
            if b.insns and b.insns[-1][1].startswith("jmp") else b.insns)
        for addr, text in body:
            if text.startswith("push bp") or text == "mov bp, sp" or \
                    text.startswith("sub sp") or text == "mov sp, bp" or \
                    text == "pop bp":
                continue
            emit(text + f";    // {addr:#x}")
        if not b.succ:
            for addr, text in b.insns[-1:]:
                emit(text + ";")
            continue
        if b.succ[0][0] == "" and len(b.succ) == 1:
            tgt = b.succ[0][1]
            if tgt in loop_headers and tgt <= o:
                emit("continue;")
            continue
        # conditional
        _, t = b.succ[1] if len(b.succ) > 1 else (None, None)
        f = b.succ[0][1] if b.succ and b.succ[0][0] == "F" else None
        nxt = ordered[i + 1] if i + 1 < len(ordered) else None
        cond = cond_of(b.insns[-1][1])
        if t == nxt:
            emit(f"if ({cond}) {{    // {b.insns[-1][1]}")
            indent += 1
            open_if.append(t)
        elif f == nxt and t is not None:
            if t in loop_headers and t <= o:
                emit(f"do {{}} while ({cond});  // continue loop")
            else:
                emit(f"if (!{cond}) goto L{t:#x};    // {b.insns[-1][1]}")
                pending_goto[t] = pending_goto.get(t, 0) + 1
        # join: close pending if-bodies when a multi-pred block arrives
        while open_if and len(preds.get(o, set())) >= 2:
            open_if.pop()
            indent -= 1
            emit("}")
    for tgt, _ in pending_goto.items():
        if tgt in blocks:
            out.append(f"L{tgt:#x}:")
            out.append("    ...")
    return "\n".join(out)


def main():
    rows = load_rows(sys.argv[1])
    target = int(sys.argv[2], 0)
    blocks, ordered = split_blocks(rows, target)
    if "--cfg" in sys.argv:
        print(json.dumps({f"{o:#x}": {
            "succ": [[c, f"{s:#x}"] for c, s in blocks[o].succ],
            "n_insns": len(blocks[o].insns)}
            for o in sorted(blocks)}, indent=1))
    else:
        print(structured(blocks, sorted(blocks)))


if __name__ == "__main__":
    main()
