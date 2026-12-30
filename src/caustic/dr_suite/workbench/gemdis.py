#!/usr/bin/env python3
"""gemdis: recursive-descent 16-bit x86 disassembler for unpacked GEM images.

The unpacked GEM payload has absolute segment values already patched by its
loader, so a far reference (seg:off) maps into the image as
(seg - base_para) * 16 + off when the value is in range. gemdis performs
recursive-descent decoding from the entry point and any discovered far
targets, tracks basic blocks and xrefs, and classifies near/far control
flow and candidate data references.

Usage: gemdis.py IMAGE --base 0x1010 --entry 0 --out DIR
Outputs: disasm.txt (annotated listing), blocks.json, xref tables.
"""
import argparse, json, struct, sys
from collections import defaultdict
from pathlib import Path

import capstone as cs

STOP = {"ret", "retf", "iret", "jmp", "int3"}
BRANCH = {"jmp", "call"}


def linear(seg, off):
    return (seg << 4) + off


class Disasm:
    def __init__(self, img: bytes, base_para: int):
        self.img = img
        self.base = base_para  # paragraph the image is loaded/patched for
        self.md = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_16)
        self.md.detail = True
        self.insns = {}            # off -> insn
        self.roots = []            # queue of (seg, off) code roots
        self.seen_root = set()
        self.edges = []            # (src_off, kind, dst_desc)
        self.datarefs = []         # (src_off, value, kind)
        self.far_unknown = []      # far targets outside image
        self.indirect = []         # (pc, seg, insn) indirect call/jmp sites
        self.switches = []         # resolved switch tables
        self.farptr_roots = 0
        self.insn_seg = {}         # pc -> code segment it was decoded under
        self.vector_roots = 0

    def img_off(self, seg, off):
        """Map relocated seg:off to image offset, or None."""
        v = (seg - self.base) * 16 + off
        if 0 <= v < len(self.img):
            return v
        return None

    def add_root(self, seg, off, why=""):
        key = (seg, off)
        if key in self.seen_root:
            return
        self.seen_root.add(key)
        self.roots.append((seg, off, why))

    def run(self):
        while self.roots:
            seg, off, why = self.roots.pop()
            start = self.img_off(seg, off)
            if start is None:
                self.far_unknown.append({"seg": seg, "off": off, "why": why})
                continue
            self._sweep(seg, start)

    def discover_prologues(self, seg):
        """Scan for C prologues (push bp; mov bp,sp) in uncovered regions
        and sweep from each candidate. Iterates to a fixpoint."""
        while True:
            covered = set(self.insns)
            found = 0
            i = 0
            n = len(self.img)
            while i + 3 <= n:
                if i not in covered and self.img[i:i + 3] == b"\x55\x8b\xec":
                    before = set(self.insns)
                    self._sweep(seg, i)
                    if len(self.insns) > len(before):
                        found += 1
                        self.edges.append((i, "prologue-root", ""))
                        # drain any far targets discovered by the sweep
                        while self.roots:
                            s2, o2, _ = self.roots.pop()
                            st = self.img_off(s2, o2)
                            if st is not None:
                                self._sweep(s2, st)
                i += 1
            if not found:
                break

    def coverage(self):
        seen = set()
        for off, v in self.insns.items():
            seen.update(range(off, off + (v.size if v else 1)))
        return len(seen), len(self.img)

    def _interiors(self):
        starts = set(self.insns)
        covered = set()
        for off, v in self.insns.items():
            covered.update(range(off, off + (v.size if v else 1)))
        return covered - starts

    def _drain(self):
        while self.roots:
            s2, o2, _ = self.roots.pop()
            st = self.img_off(s2, o2)
            if st is not None:
                self._sweep(s2, st)

    def resolve_indirect(self):
        """Resolve indirect jmp/call sites that index a word table
        (switch statements). Validates each candidate target by decoding
        and rejects targets landing mid-instruction. Table length is
        bounded by a preceding `cmp reg, imm` when one is found."""
        interiors = self._interiors()
        seen_sites = set(s["site"] for s in self.switches)
        for pc, seg, insn in self.indirect:
            if pc in seen_sites:
                continue
            op = insn.operands[0]
            if op.mem.index == 0 and (op.mem.disp == 0 or op.mem.base == 0):
                continue  # plain [reg] pointer, not a disp-indexed table
            oseg = seg  # tables are normally cs-relative or same-segment
            toff = self.img_off(oseg, op.mem.disp)
            if toff is None:
                continue
            limit = self._switch_bound(pc)
            targets = []
            for k in range(min(128, limit)):
                p = toff + 2 * k
                if p + 2 > len(self.img):
                    break
                v = struct.unpack_from("<H", self.img, p)[0]
                dst = self.img_off(oseg, v)
                if dst is None or dst in interiors or not self._decodes(dst):
                    break
                targets.append(dst)
            if len(targets) >= 2:
                self.switches.append({"site": pc, "table": toff,
                                      "count": len(targets)})
                for dst in targets:
                    self.add_root(oseg, (dst - (oseg - self.base) * 16) & 0xFFFF,
                                  f"switch@{pc:#x}")
        self._drain()

    def mine_vectors(self):
        """INT 21h AH=25h set-vector sites: recover handler offset (DX)
        and use the actual code segment of the site as the handler
        segment when DS is derived from CS (push cs/pop ds, mov ds,cs)."""
        import re
        ordered = sorted(self.insns)
        for idx, pc in enumerate(ordered):
            v = self.insns[pc]
            if v is None or v.mnemonic != "int" or v.op_str != "0x21":
                continue
            ah = dx = None
            cs_ds = False
            for j in range(idx - 1, max(-1, idx - 14), -1):
                iv = self.insns[ordered[j]]
                if iv is None:
                    continue
                t = f"{iv.mnemonic} {iv.op_str}".strip()
                m = re.match(r"mov ah, 0x([0-9a-f]+)$", t)
                if m and ah is None:
                    ah = int(m.group(1), 16)
                m = re.match(r"mov dx, 0x([0-9a-f]+)$", t)
                if m and dx is None:
                    dx = int(m.group(1), 16)
                if t in ("push cs", "pop ds", "mov ax, cs", "mov ds, cs"):
                    cs_ds = True
            if ah == 0x25 and dx is not None and cs_ds:
                seg = self.insn_seg[pc]
                self.add_root(seg, dx, f"vector@{pc:#x}")
                self.vector_roots += 1
        self._drain()

    def _switch_bound(self, pc):
        """Look back a few instructions for `cmp reg, imm` bounding the
        switch index; returns max entry count."""
        import re
        for j in range(1, 8):
            prev = self.insns.get(pc)
            # find preceding instruction by walking back over known insns
            cands = [o for o in self.insns if o < pc]
            if not cands:
                break
            pc = max(cands)
            v = self.insns[pc]
            if v is None:
                break
            m = re.match(r"cmp \w+, 0x([0-9a-f]+)$", v.op_str)
            if v.mnemonic == "cmp" and m:
                return int(m.group(1), 16) + 1
        return 128

    def _decodes(self, off):
        if off in self.insns:
            return self.insns[off] is not None
        try:
            n = 0
            for _ in self.md.disasm(self.img[off:off + 24], off):
                n += 1
                if n == 2:
                    return True
        except cs.CsError:
            pass
        return False

    def scan_farptr_tables(self):
        """Find far code pointers (off, seg) in data that point at function
        prologues; add them as roots."""
        n = len(self.img)
        for p in range(0, n - 4, 2):
            if p in self.insns:
                continue
            off, seg = struct.unpack_from("<HH", self.img, p)
            toff = self.img_off(seg, off)
            if toff is None or toff in self.insns:
                continue
            if self.img[toff:toff + 3] == b"\x55\x8b\xec":
                self.add_root(seg, off, f"farptr@{p:#x}")
                self.farptr_roots += 1
        self._drain()

    def _sweep(self, seg, start):
        pc = start
        while 0 <= pc < len(self.img):
            if pc in self.insns:
                break
            try:
                insn = next(self.md.disasm(
                    self.img[pc:pc + 16], pc, count=1))
            except StopIteration:
                self.insns[pc] = None  # data / undecodable
                break
            self.insns[pc] = insn
            self.insn_seg[pc] = seg
            nxt = pc + insn.size
            mnem, ops = insn.mnemonic, insn.op_str

            if mnem in ("int",):
                self.edges.append((pc, "int", ops))
                if ops.strip() in ("0x20", "0x27"):
                    break  # terminate / stay resident: no return
            if mnem == "call":
                tgt = self._near_target(insn)
                if tgt is not None:
                    self.add_root(seg, tgt, f"call@{pc:#x}")
                    self.edges.append((pc, "call", f"{seg:#x}:{tgt:#x}"))
                elif "ptr" in ops:
                    self._far_target(insn, pc, "call")
                elif insn.operands and insn.operands[0].type == cs.x86.X86_OP_MEM:
                    self.indirect.append((pc, seg, insn))
            elif mnem == "callf" or (mnem == "call" and "ptr" in ops):
                self._far_target(insn, pc, "callf")
            elif mnem == "jmp":
                tgt = self._near_target(insn)
                if tgt is not None:
                    self.add_root(seg, tgt, f"jmp@{pc:#x}")
                    self.edges.append((pc, "jmp", f"{seg:#x}:{tgt:#x}"))
                elif insn.operands and insn.operands[0].type == cs.x86.X86_OP_MEM:
                    self.indirect.append((pc, seg, insn))
                else:
                    self._far_target(insn, pc, "jmpf")
                break
            elif mnem == "jmpf":
                self._far_target(insn, pc, "jmpf")
                break
            elif mnem.startswith("j"):  # conditional
                tgt = self._near_target(insn)
                if tgt is not None:
                    self.add_root(seg, tgt, f"cond@{pc:#x}")
                    self.edges.append((pc, mnem, f"{seg:#x}:{tgt:#x}"))
            elif mnem in ("ret", "retf", "iret"):
                self.edges.append((pc, mnem, ""))
                break
            else:
                self._data_imm(insn, pc)
            pc = nxt

    def _near_target(self, insn):
        for op in insn.operands:
            if op.type == cs.x86.X86_OP_IMM:
                return op.imm & 0xFFFF
        return None

    def _far_target(self, insn, pc, kind):
        ops = insn.op_str
        # forms: "callf 0x1234:0x5678" / "jmp far ptr 0x1234:0x5678"
        try:
            nums = [t for t in ops.replace("ptr", "").replace("far", "")
                    .replace("callf", "").replace("call", "")
                    .replace("jmp", "").split(":")]
            seg = int(nums[0], 16)
            off = int(nums[1], 16)
        except (ValueError, IndexError):
            self.edges.append((pc, kind + "-indirect", ops))
            return
        self.edges.append((pc, kind, f"{seg:#x}:{off:#x}"))
        if self.img_off(seg, off) is not None:
            self.add_root(seg, off, f"{kind}@{pc:#x}")
        else:
            self.far_unknown.append({"seg": seg, "off": off,
                                     "why": f"{kind}@{pc:#x}"})

    def _data_imm(self, insn, pc):
        for op in insn.operands:
            if op.type == cs.x86.X86_OP_IMM:
                v = op.imm & 0xFFFF
                if 0x20 <= v <= 0xFFFF:
                    self.datarefs.append((pc, v, "imm"))
            elif op.type == cs.x86.X86_OP_MEM and op.mem.segment == 0 \
                    and op.mem.base == 0 and op.mem.index == 0:
                v = op.mem.disp & 0xFFFF
                if 0x20 <= v <= 0xFFFF:
                    self.datarefs.append((pc, v, "abs"))

    def emit(self, outdir: Path):
        outdir.mkdir(parents=True, exist_ok=True)
        lines = []
        for off in sorted(self.insns):
            insn = self.insns[off]
            if insn is None:
                lines.append(f"{off:06x}  <data/undecodable>")
            else:
                lines.append(f"{off:06x}  {insn.bytes.hex():<20} "
                             f"{insn.mnemonic} {insn.op_str}")
        (outdir / "disasm.txt").write_text("\n".join(lines) + "\n")
        (outdir / "edges.json").write_text(json.dumps(
            [{"src": f"{s:#x}", "kind": k, "dst": d}
             for s, k, d in self.edges], indent=1))
        (outdir / "datarefs.json").write_text(json.dumps(
            [{"src": f"{s:#x}", "val": f"{v:#x}", "kind": k}
             for s, v, k in self.datarefs], indent=1))
        (outdir / "far_unknown.json").write_text(json.dumps(
            self.far_unknown, indent=1))
        return {
            "insns": sum(1 for v in self.insns.values() if v),
            "bad": sum(1 for v in self.insns.values() if not v),
            "edges": len(self.edges),
            "datarefs": len(self.datarefs),
            "far_unknown": len(self.far_unknown),
        }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--base", type=lambda s: int(s, 0), default=0x1010)
    ap.add_argument("--entry", type=lambda s: int(s, 0), default=0)
    ap.add_argument("--entry-seg", type=lambda s: int(s, 0), default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--roots", default=None,
                    help="JSON file with extra [{seg,off,why}] code roots")
    a = ap.parse_args()
    img = Path(a.image).read_bytes()
    eseg = a.entry_seg if a.entry_seg is not None else a.base
    d = Disasm(img, a.base)
    d.add_root(eseg, a.entry, "entry")
    if a.roots:
        for r in json.loads(Path(a.roots).read_text()):
            seg = r["seg"]
            off = r["off"]
            d.add_root(int(seg, 0) if isinstance(seg, str) else seg,
                       int(off, 0) if isinstance(off, str) else off,
                       r.get("why", "extra"))
    d.run()
    for _ in range(4):
        before = len(d.insns)
        d.discover_prologues(eseg)
        d.resolve_indirect()
        d.scan_farptr_tables()
        d.mine_vectors()
        if len(d.insns) == before:
            break
    stats = d.emit(Path(a.out))
    stats["switches"] = d.switches
    stats["farptr_roots"] = d.farptr_roots
    stats["vector_roots"] = d.vector_roots
    cov, total = d.coverage()
    stats["coverage"] = f"{cov}/{total} ({100*cov//total}%)"
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
