#!/usr/bin/env python3
"""gemlift: structured lifter with expression synthesis for GEM images.

Per-function: basic blocks (from gemcfg's splitter), per-block register
expression state, flag-tracking for condition synthesis, post-dominator
if/else recovery, natural-loop rendering. Output approximates C.

Usage: gemlift.py disasm.txt FUNC_HEX [datarefs.json IMAGE dgroup_delta]
"""
import json, re, sys
from pathlib import Path

LINE = re.compile(r"^([0-9a-f]{6})  ([0-9a-f]+)\s+(.*)$")

REGS = ("ax", "bx", "cx", "dx", "si", "di", "bp", "ds", "es", "cs")
SUB8 = {"al": ("ax", 0), "ah": ("ax", 8), "bl": ("bx", 0), "bh": ("bx", 8),
        "cl": ("cx", 0), "ch": ("cx", 8), "dl": ("dx", 0), "dh": ("dx", 8)}
COND = {"je": "==", "jne": "!=", "jge": ">=", "jle": "<=", "jg": ">",
        "jl": "<", "jb": "<", "jae": ">=", "ja": ">", "jbe": "<=",
        "jns": ">= 0 /*s*/", "js": "< 0 /*s*/", "jo": "ovf",
        "jno": "!ovf", "jp": "par", "jnp": "!par", "jc": "carry",
        "jnc": "!carry"}


def load_rows(path):
    rows = []
    for ln in Path(path).read_text().splitlines():
        m = LINE.match(ln)
        if m:
            rows.append((int(m.group(1), 16), m.group(3).strip()))
    return rows


def split_function(rows, target):
    idx = {a: i for i, (a, _) in enumerate(rows)}
    if target not in idx:
        raise SystemExit("not in listing")
    body = []
    i0 = idx[target]
    for i in range(i0, len(rows)):
        addr, text = rows[i]
        if i > i0 and text == "push bp":
            break
        body.append((addr, text))
    return body


def split_blocks(body, target):
    addrset = {a for a, _ in body}
    leaders = {target}
    for j, (addr, text) in enumerate(body):
        if j + 1 < len(body) and re.match(r"^j\w+|^loop", text):
            leaders.add(body[j + 1][0])
        m = re.match(r"^(j\w+|loop) 0x([0-9a-f]+)$", text)
        if m and int(m.group(2), 16) in addrset:
            leaders.add(int(m.group(2), 16))
    blocks = {}
    cur = None
    for addr, text in body:
        if addr in leaders:
            cur = addr
            blocks[addr] = []
        if cur is None:
            continue
        blocks[cur].append((addr, text))
        if re.match(r"^j\w+|^loop", text) or text.startswith("ret"):
            cur = None
    return blocks


def edges_of(blocks, ordered):
    succ = {}
    for bi, b in enumerate(ordered):
        insns = blocks[b]
        addr, text = insns[-1]
        fall = None
        for o in ordered:
            if o > addr:
                fall = o
                break
        m = re.match(r"^(j\w+|loop) 0x([0-9a-f]+)$", text)
        if text.startswith("ret") or text.startswith("iret"):
            succ[b] = []
        elif text.startswith("jmp"):
            succ[b] = [int(m.group(2), 16)] if m else []
        elif m:
            t = int(m.group(2), 16)
            succ[b] = [fall, t] if fall is not None else [t]
        elif fall is not None:
            succ[b] = [fall]
        else:
            succ[b] = []
    return succ


class Expr:
    """Per-block register expression state."""

    def __init__(self):
        self.r = {r: r for r in REGS}
        self.flag = None  # (lhs_expr, op_token_or_None, rhs_expr)

    def get(self, tok):
        tok = tok.strip()
        if tok in self.r:
            return self.r[tok]
        if tok in SUB8:
            base, _ = SUB8[tok]
            v = self.r[base]
            return f"lo8({v})" if tok in ("al", "bl", "cl", "dl") \
                else f"hi8({v})"
        m = re.fullmatch(r"0x[0-9a-f]+", tok)
        if m:
            return tok
        m = re.fullmatch(r"\d+", tok)
        if m:
            return hex(int(tok))
        return self.mem(tok)

    def mem(self, tok):
        m = re.fullmatch(
            r"(word|byte) ptr (cs:|es:|ds:|ss:)?\[(.*)\]", tok)
        if not m:
            return None
        size, seg, addr = m.group(1), m.group(2), m.group(3).strip()
        addr = addr.replace(" + ", "+").replace(" - ", "-")
        # resolve register bases to expressions
        out = []
        for part in re.split(r"([+-])", addr):
            if part in "+-":
                out.append(part)
                continue
            out.append(self.get(part))
        expr = "".join(out)
        m2 = re.fullmatch(r"bp\+(0x[0-9a-f]+)", expr)
        if m2:
            return f"arg{int(m2.group(1), 16) // 2 - 1}"
        m2 = re.fullmatch(r"bp-(0x[0-9a-f]+)", expr)
        if m2:
            return f"local_{int(m2.group(1), 16):x}"
        negm = re.match(r"^(.*)-0x([0-9a-f]+)$", expr)
        if negm:
            v = int(negm.group(2), 16)
            expr = f"{negm.group(1)}+{hex((0x10000 - v) & 0xFFFF)}"
        ty = "WORD" if size == "word" else "BYTE"
        if seg:
            ty = ty + " far"
        return f"*({ty}*)({expr})"

    def set_reg(self, reg, expr):
        if reg in self.r:
            self.r[reg] = expr
            if reg in ("ax", "bx", "cx", "dx"):
                pass

    def clobber(self, reg):
        if reg in self.r:
            self.r[reg] = reg  # unknown


def lift_block(insns, st, out, emit_raw=False):
    """Lift one block's instructions to C-ish statements."""
    for addr, text in insns:
        if text in ("push bp", "mov bp, sp", "pop bp", "cld", "sti",
                    "cli") or text.startswith("sub sp") or \
                text == "mov sp, bp" or re.match(r"^add sp", text):
            continue
        if text.startswith("ret") or text.startswith("iret") or \
                re.match(r"^j\w+|^loop", text):
            continue
        mnem, _, ops = text.partition(" ")
        parts = [p.strip() for p in ops.split(",", 1)] if ops else []
        dst = parts[0] if parts else ""
        src = parts[1] if len(parts) > 1 else None

        if mnem == "mov" and src is not None:
            sv = st.get(src)
            if dst in st.r or dst in SUB8:
                st.set_reg(dst, sv)
            else:
                dmem = st.mem(dst)
                out.append(f"{dmem} = {sv};" if dmem else f"{text};")
        elif mnem == "lea" and src is not None:
            m = re.fullmatch(r"\[(.*)\]", src)
            inner = m.group(1).replace(" + ", "+") if m else src
            toks = [st.get(t) if t in st.r else t
                    for t in re.split(r"([+-])", inner)]
            st.set_reg(dst, "&" + "".join(toks))
        elif mnem in ("add", "sub") and src is not None and dst in st.r:
            op = "+" if mnem == "add" else "-"
            sv = st.get(src)
            cur = st.r[dst]
            st.set_reg(dst, f"({cur}{op}{sv})")
        elif mnem in ("inc", "dec"):
            cur = st.get(dst)
            if dst in st.r or dst in SUB8:
                st.set_reg(dst, f"({cur}{'++' if mnem == 'inc' else '--'})")
            else:
                dmem = st.mem(dst)
                out.append(f"{dmem}{'++' if mnem == 'inc' else '--'};")
        elif mnem == "xor" and src is not None and dst == src:
            st.set_reg(dst, "0")
        elif mnem in ("and", "or") and src is not None:
            op = "&" if mnem == "and" else "|"
            if dst in st.r:
                if dst == src:
                    st.flag = (st.r[dst], None, "0")
                    continue
                st.set_reg(dst, f"({st.r[dst]}{op}{st.get(src)})")
            st.flag = (st.get(dst), op, st.get(src))
        elif mnem in ("shl", "shr") and dst in st.r:
            op = "<<" if mnem == "shl" else ">>"
            st.set_reg(dst, f"({st.r[dst]}{op}{st.get(src) if src else '1'})")
        elif mnem in ("neg", "not") and dst in st.r:
            st.set_reg(dst, f"({mnem}{st.r[dst]})")
        elif mnem in ("mul", "imul", "div", "idiv"):
            out.append(f"/* {text} */ ax = {st.r['ax']} {mnem} "
                       f"{st.get(dst)}; dx = remainder/high;")
            st.clobber("ax")
            st.clobber("dx")
        elif mnem == "cmp" and src is not None:
            st.flag = (st.get(dst), None, st.get(src))
        elif mnem == "test" and src is not None:
            st.flag = (f"({st.get(dst)} & {st.get(src)})", None, "0")
        elif mnem == "push":
            v = st.get(ops.strip())
            if v is None and ops.startswith("word ptr"):
                v = st.mem(ops)
            push_stack.append(v if v is not None else ops)
        elif mnem == "pop":
            if push_stack:
                push_stack.pop()
            if dst in st.r:
                st.clobber(dst)
        elif mnem in ("call", "callf"):
            args = ", ".join(reversed(push_stack)) if push_stack else ""
            push_stack.clear()
            st.r["ax"] = f"f_{ops.strip().replace('0x', '')}({args})"
            out.append(f"{st.r['ax']};")
            for r_ in ("ax", "bx", "cx", "dx", "si", "di", "es"):
                if r_ != "ax":
                    st.clobber(r_)
        elif mnem == "int":
            out.append(f"/* trap */ int_{ops.strip()}(ax={st.r['ax']});")
        elif mnem in ("repne", "repe", "rep"):
            out.append(f"/* {text} */")
        elif mnem in ("xchg",):
            if dst in st.r and src in st.r:
                st.r[dst], st.r[src] = st.r[src], st.r[dst]
        else:
            out.append(f"{text};")
    return out


push_stack = []


def main():
    rows = load_rows(sys.argv[1])
    target = int(sys.argv[2], 0)
    body = split_function(rows, target)
    blocks = split_blocks(body, target)
    ordered = sorted(blocks)
    succ = edges_of(blocks, ordered)

    # post-dominators (iterative)
    exits = [b for b in ordered if not succ[b]]
    ipdom = {}
    postdom = {b: set(ordered) for b in ordered}
    for e in exits:
        postdom[e] = {e}
    changed = True
    while changed:
        changed = False
        for b in reversed(ordered):
            if not succ[b]:
                continue
            new = set(ordered)
            for s in succ[b]:
                new &= postdom.get(s, set(ordered))
            new |= {b}
            if new != postdom[b]:
                postdom[b] = new
                changed = True
    for b in ordered:
        cands = postdom[b] - {b}
        if cands:
            # immediate postdominator: the candidate dominated by all others
            best = None
            for c in sorted(cands):
                if all(c == d or c in postdom.get(d, set())
                       for d in cands if d != c):
                    best = c
                    break
            ipdom[b] = best

    # loop backedges
    backedges = {}
    for b in ordered:
        for s in succ[b]:
            if s in blocks and s <= b:
                backedges.setdefault(s, []).append(b)

    out = [f"// gemlift: function {target:#x}"]
    indent = 0
    emitted = set()

    def emit(s):
        out.append("  " * indent + s)

    i = 0
    while i < len(ordered):
        b = ordered[i]
        if b in emitted:
            i += 1
            continue
        if b in backedges:
            end = max(backedges[b])
            emit(f"do {{  // loop@{b:#x}")
            indent += 1
            while i < len(ordered) and ordered[i] <= end:
                b2 = ordered[i]
                emitted.add(b2)
                insns = blocks[b2]
                st = Expr()
                lift_block(insns[:-1], st, out)
                lift_block(insns[-1:], st, out)
                addr, text = insns[-1]
                m = re.match(r"^(j\w+) 0x([0-9a-f]+)$", text)
                if m and int(m.group(2), 16) == b and \
                        not text.split()[0].startswith("jmp"):
                    if st.flag:
                        l_, _, r_ = st.flag
                        emit(f"}} while (!({l_} {COND.get(m.group(1), '?')} "
                             f"{r_}));  // {text}")
                    else:
                        emit(f"}} while ({COND.get(m.group(1), '?')});")
                    indent -= 1
                    i += 1
                    break
                elif text.startswith("jmp") and m and \
                        int(m.group(2), 16) == b:
                    emit("} while (1);")
                    indent -= 1
                    i += 1
                    break
                elif m:
                    if st.flag:
                        l_, _, r_ = st.flag
                        emit(f"if ({l_} {COND.get(m.group(1), '?')} {r_}) "
                             f"break;  // {text}")
                    else:
                        emit(f"if ({COND.get(m.group(1), '?')}) break;")
                i += 1
            continue
        emitted.add(b)
        insns = blocks[b]
        addr, text = insns[-1]
        st = Expr()
        if len(succ[b]) == 2:
            lift_block(insns[:-1], st, out)
            m = re.match(r"^(j\w+) 0x([0-9a-f]+)$", text)
            t = int(m.group(2), 16) if m else None
            f = succ[b][0]
            join = ipdom.get(b)
            nxt = ordered[i + 1] if i + 1 < len(ordered) else None
            cond = "cond"
            if st.flag:
                l_, _, r_ = st.flag
                cond = f"{l_} {COND.get(text.split()[0], '?')} {r_}"
            if t in backedges or (t is not None and t <= b):
                emit(f"if ({cond}) continue;  // {text}")
            elif join == t and f == nxt:
                emit(f"if (!({cond})) {{  // else-only {text}")
                indent += 1
            elif join == f and t is not None:
                emit(f"if ({cond}) {{  // {text}")
                indent += 1
            elif t == nxt:
                emit(f"if ({cond}) {{  // {text}")
                indent += 1
            else:
                emit(f"if ({cond}) goto L{t:#x};  // {text}")
        elif len(succ[b]) == 1 and succ[b][0] != \
                (ordered[i + 1] if i + 1 < len(ordered) else None):
            lift_block(insns[:-1], st, out)
            tgt = succ[b][0]
            if tgt in backedges and tgt <= b:
                emit("continue;")
            else:
                emit(f"goto L{succ[b][0]:#x};  // {text}")
        else:
            lift_block(insns, st, out)
        # close if-bodies at join points (blocks with >1 pred)
        npred = sum(1 for b2 in ordered for s in succ[b2] if s == b)
        while indent > 0 and npred >= 2 and b not in backedges and \
                any(b == ipdom.get(b2) for b2 in ordered):
            indent -= 1
            emit("}")
        i += 1
    print("\n".join(out))


if __name__ == "__main__":
    main()
