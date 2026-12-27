"""Pillar 11C: Clean-Room Digital Research SID Symbolic & Pass-Point Debugger.

Provides:
  1. Exact ABI constants mirrored from `native/c99/dri_kernel_abi.h`
  2. Pure-Python lockstep twin `SidSymbolicDebugger` backed by Pillar 8
     `FlexOSAsyncEngine` (`W^X` + PL0/PL3 `mrange_check()`):
     - Static 64-entry symbol table & safe recursive-descent integer expression
       evaluator (`+`, `-`, `*`, `/`, `&`, `|`, `^`, unary `+`/`-`/`~`, parens,
       hex `0x...`, decimal, `$r0..$r7`, and symbols like `BASE+0x20`)
     - 16-entry conditional pass-point & breakpoint table with countdown &
       register predicates (`NONE`/`EQ`/`NE`/`LT`/`GT`)
     - 64-entry circular trace ring & 8 virtual 64-bit registers `regs[8]`
     - Bounded 4096-byte `vmem` with `mrange()`-screened `mem_fill`, `mem_move`,
       `mem_compare`, `mem_read`, and `mem_write`
  3. `verify_sid_c99_lockstep(ops=1000, seed=20261227)` compiling
     `dri_sid_debug.c` + `dri_flexos_async.c` + `dri_cern_primitives.c` and
     verifying 0 divergences across 1,000 randomized operations.
  4. Lazy/headless-safe theme-neutral GTK3 `GemSidDebugView`.

Constitutional invariants enforced: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import ctypes
import hashlib
import pathlib
import random
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from typing import Any

from .ccpm_kernel import constitutional_metadata
from .flexos_drivers import (
    DRI_ERR_FULL,
    DRI_ERR_INVALID,
    DRI_ERR_MRANGE_FAULT,
    DRI_ERR_WX_VIOLATION,
    DRI_MRANGE_E_ERR,
    DRI_OK,
    DRI_RING_PL0,
    DRI_RING_PL3,
    DRI_SEG_CODE,
    DRI_SEG_DATA,
    DRI_SEG_EXEC,
    DRI_SEG_MLOCK,
    DRI_SEG_READ,
    DRI_SEG_WRITE,
    FlexOSAsyncEngine,
)

SID_DEBUGGER_CONTRACT = "gem-dri-sid-debugger/v1.0"

# Exact ABI constants (mirrored from dri_abi.yaml -> dri_kernel_abi.h)
DRI_SID_MAX_SYMBOLS = 64
DRI_SID_MAX_PASSPOINTS = 16
DRI_SID_TRACE_CAP = 64

DRI_ERR_SID_SYM_NOT_FOUND = -31
DRI_ERR_SID_PP_FULL = -32
DRI_ERR_SID_EXPR_INVALID = -33

DRI_SID_STOP_NONE_VAL = 0
DRI_SID_STOP_STEP_VAL = 1
DRI_SID_STOP_BREAKPOINT_VAL = 2
DRI_SID_STOP_PASSPOINT_VAL = 3
DRI_SID_STOP_MRANGE_FAULT_VAL = 4
DRI_SID_STOP_HALBWACHS_VETO_VAL = 5

DRI_SID_SYM_NAME_LEN = 32
DRI_SID_NUM_REGS = 8
DRI_SID_VMEM_BYTES = 4096

DRI_SID_CODE_BASE = 0x0000
DRI_SID_CODE_SIZE = 0x0400
DRI_SID_DATA_BASE = 0x0400
DRI_SID_DATA_SIZE = 0x0800
DRI_SID_SYS_BASE = 0x0C00
DRI_SID_SYS_SIZE = 0x0400

DRI_SID_PRED_NONE = 0
DRI_SID_PRED_EQ = 1
DRI_SID_PRED_NE = 2
DRI_SID_PRED_LT = 3
DRI_SID_PRED_GT = 4

_U64_MASK = 0xFFFFFFFFFFFFFFFF

STOP_REASON_NAMES: dict[int, str] = {
    DRI_SID_STOP_NONE_VAL: "NONE",
    DRI_SID_STOP_STEP_VAL: "STEP",
    DRI_SID_STOP_BREAKPOINT_VAL: "BREAKPOINT",
    DRI_SID_STOP_PASSPOINT_VAL: "PASSPOINT",
    DRI_SID_STOP_MRANGE_FAULT_VAL: "MRANGE_FAULT",
    DRI_SID_STOP_HALBWACHS_VETO_VAL: "HALBWACHS_VETO",
}

PRED_OP_NAMES: dict[int, str] = {
    DRI_SID_PRED_NONE: "NONE",
    DRI_SID_PRED_EQ: "EQ",
    DRI_SID_PRED_NE: "NE",
    DRI_SID_PRED_LT: "LT",
    DRI_SID_PRED_GT: "GT",
}

# Strictly theme-neutral CSS (zero hardcoded surface hexes, zero background-color)
SID_DEBUG_CSS: str = """
.gem-sid-root {
    padding: 8px;
}
.gem-sid-bar {
    padding: 4px 2px 6px 2px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.14);
}
.gem-sid-card {
    padding: 6px 8px;
    border-radius: 7px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.04);
}
.gem-sid-mono {
    font-family: monospace;
    font-size: 12px;
}
.gem-sid-btn {
    padding: 3px 10px;
    border-radius: 6px;
    border: 1px solid alpha(@theme_fg_color, 0.22);
    background: alpha(@theme_fg_color, 0.07);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
}
"""


def _is_alpha(ch: str) -> bool:
    return ("A" <= ch <= "Z") or ("a" <= ch <= "z") or ch == "_"


def _is_digit(ch: str) -> bool:
    return "0" <= ch <= "9"


def _is_ident(ch: str) -> bool:
    return _is_alpha(ch) or _is_digit(ch)


def _valid_sym_name(name: str) -> bool:
    if not name or len(name) >= DRI_SID_SYM_NAME_LEN or not _is_alpha(name[0]):
        return False
    return all(_is_ident(ch) for ch in name)


@dataclass
class _PySymbol:
    active: bool = False
    name: str = ""
    addr: int = 0


@dataclass
class _PyPasspoint:
    active: bool = False
    pred_op: int = DRI_SID_PRED_NONE
    pred_reg_idx: int = 0
    pass_count_init: int = 0
    pass_count_remaining: int = 0
    hits: int = 0
    addr: int = 0
    pred_val: int = 0


@dataclass
class _PyTraceEntry:
    step_seq: int = 0
    pc: int = 0
    stop_reason: int = DRI_SID_STOP_NONE_VAL
    pp_slot: int = -1
    reg0_snap: int = 0


class _ExprParser:
    """Modulo-2^64 recursive-descent parser matching C99 `dri_sid_eval_expr`."""

    def __init__(self, dbg: "SidSymbolicDebugger", expr: str) -> None:
        self.dbg = dbg
        self.expr = expr
        self.pos = 0
        self.n = len(expr)
        self.err = DRI_OK
        self.depth = 0

    def _peek(self) -> str:
        return self.expr[self.pos] if self.pos < self.n else ""

    def _skip_ws(self) -> None:
        while self.pos < self.n and self.expr[self.pos] in " \t\r\n":
            self.pos += 1

    def parse(self) -> tuple[int, int]:
        self._skip_ws()
        if self.pos >= self.n:
            return DRI_ERR_SID_EXPR_INVALID, 0
        val = self._parse_bitor()
        if self.err != DRI_OK:
            return self.err, 0
        self._skip_ws()
        if self.pos < self.n:
            return DRI_ERR_SID_EXPR_INVALID, 0
        return DRI_OK, val & _U64_MASK

    def _parse_primary(self) -> int:
        self._skip_ws()
        if self.err != DRI_OK:
            return 0
        if self.depth >= 32:
            self.err = DRI_ERR_SID_EXPR_INVALID
            return 0
        ch = self._peek()
        if ch == "(":
            self.pos += 1
            self.depth += 1
            v = self._parse_bitor()
            self.depth -= 1
            self._skip_ws()
            if self.err != DRI_OK:
                return 0
            if self._peek() != ")":
                self.err = DRI_ERR_SID_EXPR_INVALID
                return 0
            self.pos += 1
            return v & _U64_MASK

        if ch == "$":
            self.pos += 1
            if (
                self.pos + 1 < self.n
                and self.expr[self.pos] in ("r", "R")
                and "0" <= self.expr[self.pos + 1] <= "7"
                and (self.pos + 2 >= self.n or not _is_ident(self.expr[self.pos + 2]))
            ):
                ridx = ord(self.expr[self.pos + 1]) - ord("0")
                self.pos += 2
                return self.dbg.regs[ridx] & _U64_MASK
            self.err = DRI_ERR_SID_EXPR_INVALID
            return 0

        if ch and _is_digit(ch):
            if ch == "0" and self.pos + 1 < self.n and self.expr[self.pos + 1] in ("x", "X"):
                self.pos += 2
                val = 0
                digits = 0
                while self.pos < self.n and self.expr[self.pos] in "0123456789abcdefABCDEF":
                    if digits >= 16:
                        self.err = DRI_ERR_SID_EXPR_INVALID
                        return 0
                    val = ((val << 4) | int(self.expr[self.pos], 16)) & _U64_MASK
                    digits += 1
                    self.pos += 1
                if digits == 0 or (self.pos < self.n and _is_ident(self.expr[self.pos])):
                    self.err = DRI_ERR_SID_EXPR_INVALID
                    return 0
                return val
            val = 0
            while self.pos < self.n and _is_digit(self.expr[self.pos]):
                d = ord(self.expr[self.pos]) - ord("0")
                if val > (_U64_MASK - d) // 10:
                    self.err = DRI_ERR_SID_EXPR_INVALID
                    return 0
                val = val * 10 + d
                self.pos += 1
            if self.pos < self.n and _is_alpha(self.expr[self.pos]):
                self.err = DRI_ERR_SID_EXPR_INVALID
                return 0
            return val & _U64_MASK

        if ch and _is_alpha(ch):
            start = self.pos
            while self.pos < self.n and _is_ident(self.expr[self.pos]):
                self.pos += 1
            sym = self.expr[start : self.pos]
            if len(sym) >= DRI_SID_SYM_NAME_LEN:
                self.err = DRI_ERR_SID_EXPR_INVALID
                return 0
            rc, addr = self.dbg.resolve_symbol(sym)
            if rc != DRI_OK:
                self.err = rc
                return 0
            return addr & _U64_MASK

        self.err = DRI_ERR_SID_EXPR_INVALID
        return 0

    def _parse_unary(self) -> int:
        self._skip_ws()
        if self.err != DRI_OK:
            return 0
        if self.depth >= 32:
            self.err = DRI_ERR_SID_EXPR_INVALID
            return 0
        ch = self._peek()
        if ch == "+":
            self.pos += 1
            self.depth += 1
            v = self._parse_unary()
            self.depth -= 1
            return v & _U64_MASK
        if ch == "-":
            self.pos += 1
            self.depth += 1
            v = self._parse_unary()
            self.depth -= 1
            return (-v) & _U64_MASK
        if ch == "~":
            self.pos += 1
            self.depth += 1
            v = self._parse_unary()
            self.depth -= 1
            return (~v) & _U64_MASK
        return self._parse_primary()

    def _parse_mul(self) -> int:
        lhs = self._parse_unary()
        while self.err == DRI_OK:
            self._skip_ws()
            op = self._peek()
            if op not in ("*", "/"):
                break
            self.pos += 1
            rhs = self._parse_unary()
            if self.err != DRI_OK:
                return 0
            if op == "*":
                lhs = (lhs * rhs) & _U64_MASK
            else:
                if rhs == 0:
                    self.err = DRI_ERR_SID_EXPR_INVALID
                    return 0
                lhs = (lhs // rhs) & _U64_MASK
        return lhs

    def _parse_add(self) -> int:
        lhs = self._parse_mul()
        while self.err == DRI_OK:
            self._skip_ws()
            op = self._peek()
            if op not in ("+", "-"):
                break
            self.pos += 1
            rhs = self._parse_mul()
            if self.err != DRI_OK:
                return 0
            if op == "+":
                lhs = (lhs + rhs) & _U64_MASK
            else:
                lhs = (lhs - rhs) & _U64_MASK
        return lhs

    def _parse_bitand(self) -> int:
        lhs = self._parse_add()
        while self.err == DRI_OK:
            self._skip_ws()
            if self._peek() != "&":
                break
            self.pos += 1
            rhs = self._parse_add()
            if self.err != DRI_OK:
                return 0
            lhs = (lhs & rhs) & _U64_MASK
        return lhs

    def _parse_bitxor(self) -> int:
        lhs = self._parse_bitand()
        while self.err == DRI_OK:
            self._skip_ws()
            if self._peek() != "^":
                break
            self.pos += 1
            rhs = self._parse_bitand()
            if self.err != DRI_OK:
                return 0
            lhs = (lhs ^ rhs) & _U64_MASK
        return lhs

    def _parse_bitor(self) -> int:
        lhs = self._parse_bitxor()
        while self.err == DRI_OK:
            self._skip_ws()
            if self._peek() != "|":
                break
            self.pos += 1
            rhs = self._parse_bitxor()
            if self.err != DRI_OK:
                return 0
            lhs = (lhs | rhs) & _U64_MASK
        return lhs


class SidSymbolicDebugger:
    """Pure-Python exact lockstep twin of C99 `dri_sid_debug.{h,c}`."""

    def __init__(self) -> None:
        self.pc: int = 0
        self.regs: list[int] = [0] * DRI_SID_NUM_REGS
        self.vmem_base: int = DRI_SID_CODE_BASE
        self.total_steps: int = 0
        self.last_stop_reason: int = DRI_SID_STOP_NONE_VAL
        self.last_hit_pp_slot: int = -1
        self.trace_write_idx: int = 0
        self.trace_count: int = 0
        self.sym_count: int = 0
        self.pp_count: int = 0
        self.symbols: list[_PySymbol] = [_PySymbol() for _ in range(DRI_SID_MAX_SYMBOLS)]
        self.passpoints: list[_PyPasspoint] = [_PyPasspoint() for _ in range(DRI_SID_MAX_PASSPOINTS)]
        self.trace_ring: list[_PyTraceEntry] = [_PyTraceEntry() for _ in range(DRI_SID_TRACE_CAP)]
        self.vmem: bytearray = bytearray(DRI_SID_VMEM_BYTES)
        self.flexos: FlexOSAsyncEngine = FlexOSAsyncEngine()

        # Identical canonical 3-segment W^X + 2-ring virtual RAM map
        self.flexos.seg_register(
            DRI_SEG_CODE, DRI_RING_PL3, DRI_SEG_READ | DRI_SEG_EXEC, DRI_SID_CODE_BASE, DRI_SID_CODE_SIZE, 1
        )
        self.flexos.seg_register(
            DRI_SEG_DATA, DRI_RING_PL3, DRI_SEG_READ | DRI_SEG_WRITE, DRI_SID_DATA_BASE, DRI_SID_DATA_SIZE, 6
        )
        self.flexos.seg_register(
            DRI_SEG_DATA, DRI_RING_PL0, DRI_SEG_READ | DRI_SEG_WRITE | DRI_SEG_MLOCK, DRI_SID_SYS_BASE, DRI_SID_SYS_SIZE, 5
        )

    def add_symbol(self, name: str, addr: int) -> int:
        if not _valid_sym_name(name):
            return DRI_ERR_INVALID
        addr_u = int(addr) & _U64_MASK
        free_slot = -1
        for i, sym in enumerate(self.symbols):
            if sym.active:
                if sym.name == name:
                    sym.addr = addr_u
                    return DRI_OK
            elif free_slot < 0:
                free_slot = i
        if free_slot < 0:
            return DRI_ERR_FULL
        self.symbols[free_slot] = _PySymbol(active=True, name=name, addr=addr_u)
        self.sym_count += 1
        return DRI_OK

    def resolve_symbol(self, name: str) -> tuple[int, int]:
        if not name:
            return DRI_ERR_INVALID, 0
        for sym in self.symbols:
            if sym.active and sym.name == name:
                return DRI_OK, sym.addr
        return DRI_ERR_SID_SYM_NOT_FOUND, 0

    def eval_expr(self, expr: str) -> tuple[int, int]:
        if not isinstance(expr, str):
            return DRI_ERR_SID_EXPR_INVALID, 0
        return _ExprParser(self, expr).parse()

    def set_passpoint(
        self,
        addr: int,
        pass_count: int = 1,
        pred_op: int = DRI_SID_PRED_NONE,
        pred_reg_idx: int = 0,
        pred_val: int = 0,
    ) -> tuple[int, int]:
        if (
            pass_count <= 0
            or pred_op < 0
            or pred_op > DRI_SID_PRED_GT
            or pred_reg_idx < 0
            or pred_reg_idx >= DRI_SID_NUM_REGS
        ):
            return DRI_ERR_INVALID, -1
        for i, pp in enumerate(self.passpoints):
            if not pp.active:
                self.passpoints[i] = _PyPasspoint(
                    active=True,
                    pred_op=int(pred_op),
                    pred_reg_idx=int(pred_reg_idx),
                    pass_count_init=int(pass_count) & 0xFFFFFFFF,
                    pass_count_remaining=int(pass_count) & 0xFFFFFFFF,
                    hits=0,
                    addr=int(addr) & _U64_MASK,
                    pred_val=int(pred_val) & _U64_MASK,
                )
                self.pp_count += 1
                return DRI_OK, i
        return DRI_ERR_SID_PP_FULL, -1

    def clear_passpoint(self, slot: int) -> int:
        if slot < 0 or slot >= DRI_SID_MAX_PASSPOINTS or not self.passpoints[slot].active:
            return DRI_ERR_INVALID
        self.passpoints[slot] = _PyPasspoint()
        if self.pp_count > 0:
            self.pp_count -= 1
        return DRI_OK

    def _pred_matches(self, pp: _PyPasspoint) -> bool:
        rv = self.regs[pp.pred_reg_idx] & _U64_MASK
        pv = pp.pred_val & _U64_MASK
        if pp.pred_op == DRI_SID_PRED_NONE:
            return True
        if pp.pred_op == DRI_SID_PRED_EQ:
            return rv == pv
        if pp.pred_op == DRI_SID_PRED_NE:
            return rv != pv
        if pp.pred_op == DRI_SID_PRED_LT:
            return rv < pv
        if pp.pred_op == DRI_SID_PRED_GT:
            return rv > pv
        return False

    def _record_trace(self, pc: int, reason: int, pp_slot: int) -> None:
        self.total_steps += 1
        self.trace_ring[self.trace_write_idx] = _PyTraceEntry(
            step_seq=self.total_steps,
            pc=pc,
            stop_reason=reason,
            pp_slot=pp_slot,
            reg0_snap=self.regs[0] & _U64_MASK,
        )
        self.trace_write_idx = (self.trace_write_idx + 1) % DRI_SID_TRACE_CAP
        if self.trace_count < DRI_SID_TRACE_CAP:
            self.trace_count += 1
        self.last_stop_reason = reason
        self.last_hit_pp_slot = pp_slot

    def step(
        self,
        caller_ring: int,
        pc: int,
        *,
        halbwachs_veto: bool = False,
    ) -> tuple[int, int]:
        pc_u = int(pc) & _U64_MASK
        self.pc = pc_u

        if halbwachs_veto:
            reason = DRI_SID_STOP_HALBWACHS_VETO_VAL
            self._record_trace(pc_u, reason, -1)
            return reason, -1

        mr = self.flexos.mrange_check(caller_ring, pc_u, 1, want_write=False, want_exec=True)
        if mr == DRI_MRANGE_E_ERR or pc_u < self.vmem_base or (pc_u - self.vmem_base) >= DRI_SID_VMEM_BYTES:
            if mr != DRI_MRANGE_E_ERR:
                self.flexos.mrange_faults += 1
            reason = DRI_SID_STOP_MRANGE_FAULT_VAL
            self._record_trace(pc_u, reason, -1)
            return reason, -1

        reason = DRI_SID_STOP_STEP_VAL
        hit_slot = -1
        for i, pp in enumerate(self.passpoints):
            if not pp.active or pp.addr != pc_u:
                continue
            if not self._pred_matches(pp):
                continue
            pp.hits += 1
            if pp.pass_count_remaining > 1:
                pp.pass_count_remaining -= 1
            else:
                pp.pass_count_remaining = pp.pass_count_init
                if hit_slot < 0:
                    hit_slot = i
                    reason = (
                        DRI_SID_STOP_BREAKPOINT_VAL
                        if pp.pass_count_init <= 1
                        else DRI_SID_STOP_PASSPOINT_VAL
                    )

        self._record_trace(pc_u, reason, hit_slot)
        return reason, hit_slot

    def _check_span(
        self,
        caller_ring: int,
        addr: int,
        length: int,
        *,
        want_write: bool = False,
        want_exec: bool = False,
    ) -> tuple[int, int]:
        if length <= 0 or addr < 0 or (addr + length) > _U64_MASK + 1:
            self.flexos.mrange_faults += 1
            return DRI_ERR_MRANGE_FAULT, 0
        mr = self.flexos.mrange_check(caller_ring, addr, length, want_write=want_write, want_exec=want_exec)
        if mr == DRI_MRANGE_E_ERR:
            return DRI_ERR_MRANGE_FAULT, 0
        if addr < self.vmem_base or (addr - self.vmem_base) + length > DRI_SID_VMEM_BYTES:
            self.flexos.mrange_faults += 1
            return DRI_ERR_MRANGE_FAULT, 0
        return DRI_OK, addr - self.vmem_base

    def mem_fill(self, caller_ring: int, dst_addr: int, length: int, byte_val: int) -> int:
        rc, off = self._check_span(caller_ring, dst_addr, length, want_write=True)
        if rc != DRI_OK:
            return rc
        b = int(byte_val) & 0xFF
        self.vmem[off : off + length] = bytes([b]) * length
        return DRI_OK

    def mem_move(self, caller_ring: int, src_addr: int, dst_addr: int, length: int) -> int:
        rc_s, off_s = self._check_span(caller_ring, src_addr, length, want_write=False)
        if rc_s != DRI_OK:
            return rc_s
        rc_d, off_d = self._check_span(caller_ring, dst_addr, length, want_write=True)
        if rc_d != DRI_OK:
            return rc_d
        chunk = bytes(self.vmem[off_s : off_s + length])
        self.vmem[off_d : off_d + length] = chunk
        return DRI_OK

    def mem_compare(
        self,
        caller_ring: int,
        addr_a: int,
        addr_b: int,
        length: int,
    ) -> tuple[int, int, bool]:
        rc_a, off_a = self._check_span(caller_ring, addr_a, length, want_write=False)
        if rc_a != DRI_OK:
            return rc_a, 0, False
        rc_b, off_b = self._check_span(caller_ring, addr_b, length, want_write=False)
        if rc_b != DRI_OK:
            return rc_b, 0, False
        for i in range(length):
            if self.vmem[off_a + i] != self.vmem[off_b + i]:
                return DRI_OK, i, False
        return DRI_OK, length, True

    def mem_read(self, caller_ring: int, addr: int, length: int) -> tuple[int, bytes]:
        rc, off = self._check_span(caller_ring, addr, length, want_write=False)
        if rc != DRI_OK:
            return rc, b""
        return DRI_OK, bytes(self.vmem[off : off + length])

    def mem_write(self, caller_ring: int, addr: int, data: bytes) -> int:
        rc, off = self._check_span(caller_ring, addr, len(data), want_write=True)
        if rc != DRI_OK:
            return rc
        self.vmem[off : off + len(data)] = data
        return DRI_OK

    def recent_traces(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if self.trace_count == 0:
            return out
        start = (self.trace_write_idx - self.trace_count) % DRI_SID_TRACE_CAP
        for k in range(self.trace_count):
            e = self.trace_ring[(start + k) % DRI_SID_TRACE_CAP]
            out.append(
                {
                    "step_seq": e.step_seq,
                    "pc": e.pc,
                    "stop_reason": e.stop_reason,
                    "stop_name": STOP_REASON_NAMES.get(e.stop_reason, str(e.stop_reason)),
                    "pp_slot": e.pp_slot,
                    "reg0_snap": e.reg0_snap,
                }
            )
        return out

    def snapshot(self) -> dict[str, Any]:
        return {
            "contract": SID_DEBUGGER_CONTRACT,
            "pc": self.pc,
            "regs": list(self.regs),
            "total_steps": self.total_steps,
            "last_stop_reason": self.last_stop_reason,
            "last_stop_name": STOP_REASON_NAMES.get(self.last_stop_reason, "UNKNOWN"),
            "last_hit_pp_slot": self.last_hit_pp_slot,
            "sym_count": self.sym_count,
            "pp_count": self.pp_count,
            "trace_count": self.trace_count,
            "mrange_faults": self.flexos.mrange_faults,
            "wx_violations": self.flexos.wx_violations,
            "vmem_sha384": hashlib.sha384(bytes(self.vmem)).hexdigest()[:24],
            "symbols": [
                {"name": s.name, "addr": s.addr} for s in self.symbols if s.active
            ],
            "passpoints": [
                {
                    "slot": i,
                    "addr": pp.addr,
                    "pass_count_init": pp.pass_count_init,
                    "pass_count_remaining": pp.pass_count_remaining,
                    "pred_op": PRED_OP_NAMES.get(pp.pred_op, str(pp.pred_op)),
                    "pred_reg_idx": pp.pred_reg_idx,
                    "pred_val": pp.pred_val,
                    "hits": pp.hits,
                }
                for i, pp in enumerate(self.passpoints)
                if pp.active
            ],
            "constitutional": constitutional_metadata(),
        }


def _find_native_c99_dir() -> pathlib.Path:
    repo_root = pathlib.Path(__file__).resolve().parents[2]
    local_dir = repo_root / "native" / "c99"
    if (local_dir / "dri_sid_debug.c").is_file():
        return local_dir
    raise FileNotFoundError("dri_sid_debug.c not found in native/c99")


def verify_sid_c99_lockstep(*, ops: int = 1000, seed: int = 20261227) -> dict[str, Any]:
    """Compile C99 `dri_sid_debug.c` and run randomized lockstep against `SidSymbolicDebugger`."""
    c99_dir = _find_native_c99_dir()
    cc = shutil.which("cc") or shutil.which("gcc")
    if not cc:
        return {"ok": False, "error": "C compiler not found", "divergences": 1}

    with tempfile.TemporaryDirectory(prefix="gem_sid_lockstep_") as td:
        so_path = pathlib.Path(td) / "libdri_sid_debug.so"
        wrapper_c = pathlib.Path(td) / "sid_wrap.c"
        wrapper_c.write_text(
            '#include "dri_sid_debug.h"\n'
            "size_t wrap_sizeof_ctx(void) { return sizeof(dri_sid_ctx_t); }\n"
            "void wrap_set_reg(dri_sid_ctx_t *c, uint32_t idx, uint64_t val) { if (idx < DRI_SID_NUM_REGS) c->regs[idx] = val; }\n"
            "uint64_t wrap_total_steps(const dri_sid_ctx_t *c) { return c->total_steps; }\n"
            "uint32_t wrap_trace_count(const dri_sid_ctx_t *c) { return c->trace_count; }\n"
            "uint32_t wrap_mrange_faults(const dri_sid_ctx_t *c) { return c->flexos.mrange_faults; }\n"
            "uint32_t wrap_pp_hits(const dri_sid_ctx_t *c, uint32_t slot) { return (slot < DRI_SID_MAX_PASSPOINTS) ? c->passpoints[slot].hits : 0u; }\n"
            "uint32_t wrap_pp_rem(const dri_sid_ctx_t *c, uint32_t slot) { return (slot < DRI_SID_MAX_PASSPOINTS) ? c->passpoints[slot].pass_count_remaining : 0u; }\n"
            "const uint8_t *wrap_vmem_ptr(const dri_sid_ctx_t *c) { return c->vmem; }\n",
            encoding="utf-8",
        )
        cmd = [
            cc,
            "-O2",
            "-std=c99",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-fPIC",
            "-shared",
            f"-I{c99_dir}",
            str(wrapper_c),
            str(c99_dir / "dri_sid_debug.c"),
            str(c99_dir / "dri_flexos_async.c"),
            str(c99_dir / "dri_cern_primitives.c"),
            "-o",
            str(so_path),
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        lib = ctypes.CDLL(str(so_path))

        lib.wrap_sizeof_ctx.restype = ctypes.c_size_t
        ctx_sz = int(lib.wrap_sizeof_ctx())
        c_buf = ctypes.create_string_buffer(ctx_sz)
        c_ptr = ctypes.cast(c_buf, ctypes.c_void_p)

        lib.dri_sid_init.argtypes = [ctypes.c_void_p]
        lib.dri_sid_add_symbol.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint64]
        lib.dri_sid_add_symbol.restype = ctypes.c_int32
        lib.dri_sid_resolve_symbol.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_uint64)]
        lib.dri_sid_resolve_symbol.restype = ctypes.c_int32
        lib.dri_sid_eval_expr.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_uint64)]
        lib.dri_sid_eval_expr.restype = ctypes.c_int32
        lib.dri_sid_set_passpoint.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint64,
            ctypes.c_uint32,
            ctypes.c_uint8,
            ctypes.c_uint8,
            ctypes.c_uint64,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        lib.dri_sid_set_passpoint.restype = ctypes.c_int32
        lib.dri_sid_clear_passpoint.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        lib.dri_sid_clear_passpoint.restype = ctypes.c_int32
        lib.dri_sid_step.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint8,
            ctypes.c_uint64,
            ctypes.c_uint8,
            ctypes.POINTER(ctypes.c_int32),
        ]
        lib.dri_sid_step.restype = ctypes.c_uint32
        lib.dri_sid_mem_fill.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint64, ctypes.c_uint64, ctypes.c_uint8]
        lib.dri_sid_mem_fill.restype = ctypes.c_int32
        lib.dri_sid_mem_move.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint64, ctypes.c_uint64, ctypes.c_uint64]
        lib.dri_sid_mem_move.restype = ctypes.c_int32
        lib.dri_sid_mem_compare.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint8,
            ctypes.c_uint64,
            ctypes.c_uint64,
            ctypes.c_uint64,
            ctypes.POINTER(ctypes.c_uint64),
            ctypes.POINTER(ctypes.c_uint8),
        ]
        lib.dri_sid_mem_compare.restype = ctypes.c_int32
        lib.wrap_set_reg.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint64]
        lib.wrap_total_steps.argtypes = [ctypes.c_void_p]
        lib.wrap_total_steps.restype = ctypes.c_uint64
        lib.wrap_trace_count.argtypes = [ctypes.c_void_p]
        lib.wrap_trace_count.restype = ctypes.c_uint32
        lib.wrap_mrange_faults.argtypes = [ctypes.c_void_p]
        lib.wrap_mrange_faults.restype = ctypes.c_uint32
        lib.wrap_pp_hits.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        lib.wrap_pp_hits.restype = ctypes.c_uint32
        lib.wrap_pp_rem.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        lib.wrap_pp_rem.restype = ctypes.c_uint32
        lib.wrap_vmem_ptr.argtypes = [ctypes.c_void_p]
        lib.wrap_vmem_ptr.restype = ctypes.c_void_p

        lib.dri_sid_init(c_ptr)
        py = SidSymbolicDebugger()
        rng = random.Random(seed)
        divergences = 0

        sym_names = [f"SYM_{i}" for i in range(12)]
        # Seed a couple of base symbols
        for nm, addr in (("BASE", 0x0400), ("ENTRY", 0x0040), ("SYS", 0x0C00)):
            assert int(lib.dri_sid_add_symbol(c_ptr, nm.encode("utf-8"), addr)) == DRI_OK
            assert py.add_symbol(nm, addr) == DRI_OK

        for step in range(ops):
            op = rng.randrange(9)
            if op == 0:
                # ADD SYMBOL
                nm = rng.choice(sym_names)
                addr = rng.choice([0x0000, 0x0040, 0x0100, 0x0400, 0x0800, 0x0C00]) + rng.randrange(0, 64)
                c_rc = int(lib.dri_sid_add_symbol(c_ptr, nm.encode("utf-8"), addr))
                py_rc = py.add_symbol(nm, addr)
                if c_rc != py_rc:
                    divergences += 1
            elif op == 1:
                # EVAL EXPR (valid & invalid)
                expr = rng.choice(
                    [
                        "BASE + 0x20",
                        "(ENTRY + 16) * 2 - 4",
                        "BASE ^ 0xFF | 0x0003 & 0x00FF",
                        "100 / 5 + $r0",
                        "BASE / 0",
                        "NO_SUCH_SYM + 1",
                        "(BASE + 1",
                        f"{rng.choice(sym_names)} + {rng.randrange(1, 32)}",
                        "~0x00FF & 0xFFFF",
                    ]
                )
                c_val = ctypes.c_uint64(0)
                c_rc = int(lib.dri_sid_eval_expr(c_ptr, expr.encode("utf-8"), ctypes.byref(c_val)))
                py_rc, py_val = py.eval_expr(expr)
                if c_rc != py_rc or (c_rc == DRI_OK and c_val.value != py_val):
                    divergences += 1
            elif op == 2:
                # SET PASSPOINT
                addr = rng.choice([0x0040, 0x0044, 0x0048, 0x0080, 0x0100])
                pcount = rng.choice([1, 2, 3, 4])
                pop = rng.choice([DRI_SID_PRED_NONE, DRI_SID_PRED_EQ, DRI_SID_PRED_NE, DRI_SID_PRED_LT, DRI_SID_PRED_GT])
                ridx = rng.randrange(DRI_SID_NUM_REGS)
                pval = rng.randrange(0, 5)
                c_slot = ctypes.c_uint32(0)
                c_rc = int(lib.dri_sid_set_passpoint(c_ptr, addr, pcount, pop, ridx, pval, ctypes.byref(c_slot)))
                py_rc, py_slot = py.set_passpoint(addr, pcount, pop, ridx, pval)
                if c_rc != py_rc or (c_rc == DRI_OK and c_slot.value != py_slot):
                    divergences += 1
            elif op == 3:
                # CLEAR PASSPOINT
                slot = rng.randrange(DRI_SID_MAX_PASSPOINTS)
                c_rc = int(lib.dri_sid_clear_passpoint(c_ptr, slot))
                py_rc = py.clear_passpoint(slot)
                if c_rc != py_rc:
                    divergences += 1
            elif op == 4:
                # SET REGISTER
                ridx = rng.randrange(DRI_SID_NUM_REGS)
                rval = rng.randrange(0, 6)
                lib.wrap_set_reg(c_ptr, ridx, rval)
                py.regs[ridx] = rval
            elif op == 5:
                # STEP (mix valid CODE, invalid DATA exec, Halbwachs veto, PL0/PL3)
                ring = rng.choice([DRI_RING_PL3, DRI_RING_PL0])
                pc = rng.choice([0x0040, 0x0044, 0x0048, 0x0080, 0x0100, 0x0500, 0x0C10])
                veto = 1 if rng.random() < 0.08 else 0
                c_hit = ctypes.c_int32(-1)
                c_reason = int(lib.dri_sid_step(c_ptr, ring, pc, veto, ctypes.byref(c_hit)))
                py_reason, py_hit = py.step(ring, pc, halbwachs_veto=bool(veto))
                if c_reason != py_reason or c_hit.value != py_hit:
                    divergences += 1
            elif op == 6:
                # MEM FILL (tests DATA ok, CODE W^X fault, SYS PL3 fault, SYS PL0 ok)
                ring = rng.choice([DRI_RING_PL3, DRI_RING_PL0])
                base = rng.choice([0x0010, 0x0400, 0x0480, 0x0600, 0x0C00, 0x0FF8])
                ln = rng.choice([1, 8, 16, 32])
                bv = rng.randrange(0, 256)
                c_rc = int(lib.dri_sid_mem_fill(c_ptr, ring, base, ln, bv))
                py_rc = py.mem_fill(ring, base, ln, bv)
                if c_rc != py_rc:
                    divergences += 1
            elif op == 7:
                # MEM MOVE (including overlapping moves and cross-segment faults)
                ring = rng.choice([DRI_RING_PL3, DRI_RING_PL0])
                src = rng.choice([0x0010, 0x0400, 0x0410, 0x0480, 0x0C00])
                dst = rng.choice([0x0010, 0x0408, 0x0420, 0x0500, 0x0C10])
                ln = rng.choice([4, 16, 24])
                c_rc = int(lib.dri_sid_mem_move(c_ptr, ring, src, dst, ln))
                py_rc = py.mem_move(ring, src, dst, ln)
                if c_rc != py_rc:
                    divergences += 1
            else:
                # MEM COMPARE
                ring = rng.choice([DRI_RING_PL3, DRI_RING_PL0])
                a = rng.choice([0x0010, 0x0400, 0x0408, 0x0C00])
                b = rng.choice([0x0400, 0x0420, 0x0480, 0x0C10])
                ln = rng.choice([4, 16, 32])
                c_diff = ctypes.c_uint64(0)
                c_eq = ctypes.c_uint8(0)
                c_rc = int(lib.dri_sid_mem_compare(c_ptr, ring, a, b, ln, ctypes.byref(c_diff), ctypes.byref(c_eq)))
                py_rc, py_diff, py_eq = py.mem_compare(ring, a, b, ln)
                if c_rc != py_rc or (c_rc == DRI_OK and (c_diff.value != py_diff or bool(c_eq.value) != py_eq)):
                    divergences += 1

            # Verify continuous state parity every step
            if (
                int(lib.wrap_total_steps(c_ptr)) != py.total_steps
                or int(lib.wrap_trace_count(c_ptr)) != py.trace_count
                or int(lib.wrap_mrange_faults(c_ptr)) != py.flexos.mrange_faults
            ):
                divergences += 1

        # Final passpoint table & full 4096-byte vmem bit-exact parity check
        for slot in range(DRI_SID_MAX_PASSPOINTS):
            if (
                int(lib.wrap_pp_hits(c_ptr, slot)) != py.passpoints[slot].hits
                or int(lib.wrap_pp_rem(c_ptr, slot)) != py.passpoints[slot].pass_count_remaining
            ):
                divergences += 1

        c_vmem_ptr = lib.wrap_vmem_ptr(c_ptr)
        c_vmem_bytes = ctypes.string_at(c_vmem_ptr, DRI_SID_VMEM_BYTES)
        if c_vmem_bytes != bytes(py.vmem):
            divergences += 1

        return {
            "contract": SID_DEBUGGER_CONTRACT,
            "ok": divergences == 0,
            "ops_tested": ops,
            "seed": seed,
            "divergences": divergences,
            "total_steps": py.total_steps,
            "mrange_faults_blocked": py.flexos.mrange_faults,
            "vmem_sha384": hashlib.sha384(bytes(py.vmem)).hexdigest()[:24],
            "c99_ctx_bytes": ctx_sz,
            "constitutional": constitutional_metadata(),
        }


# ---------------------------------------------------------------------------
# Lazy / Headless-Safe Theme-Neutral GTK3 SID Debugger View
# ---------------------------------------------------------------------------


class GemSidDebugView:
    """Theme-neutral GTK3 Symbolic & Pass-Point Debugger view (headless-safe).

    Exposes `.widget` (`Gtk.Box | None`), `.gtk_ready`, `.debugger`,
    `.eval_expression()`, `.step_pc()`, `.refresh()`, and `.snapshot()`.
    """

    def __init__(self, debugger: SidSymbolicDebugger | None = None) -> None:
        self.debugger: SidSymbolicDebugger = debugger if debugger is not None else SidSymbolicDebugger()
        self.gtk_ready: bool = False
        self.widget: Any = None
        self.expr_entry: Any = None
        self.expr_result_label: Any = None
        self.regs_label: Any = None
        self.pp_label: Any = None
        self.trace_label: Any = None
        self._last_expr_result: dict[str, Any] = {}
        self._build_gtk_if_available()

    def _build_gtk_if_available(self) -> None:
        try:
            import gi

            gi.require_version("Gtk", "3.0")
            from gi.repository import Gtk  # type: ignore
        except Exception:
            return

        ok_display, _ = Gtk.init_check([])
        if not ok_display:
            return

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        root.get_style_context().add_class("gem-sid-root")

        # Expression evaluator toolbar
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("gem-sid-bar")
        expr_lbl = Gtk.Label(label="SID Expr:")
        self.expr_entry = Gtk.Entry()
        self.expr_entry.set_placeholder_text("BASE+0x20")
        self.expr_entry.get_style_context().add_class("gem-sid-mono")
        eval_btn = Gtk.Button(label="Evaluate")
        eval_btn.get_style_context().add_class("gem-sid-btn")
        eval_btn.connect("clicked", lambda _b: self.eval_expression(self.expr_entry.get_text()))

        step_btn = Gtk.Button(label="Step PC")
        step_btn.get_style_context().add_class("gem-sid-btn")
        step_btn.connect("clicked", lambda _b: self.step_pc(self.debugger.pc))

        self.expr_result_label = Gtk.Label(label="= 0x0")
        self.expr_result_label.get_style_context().add_class("gem-sid-mono")

        bar.pack_start(expr_lbl, False, False, 0)
        bar.pack_start(self.expr_entry, True, True, 0)
        bar.pack_start(eval_btn, False, False, 0)
        bar.pack_start(step_btn, False, False, 0)
        bar.pack_start(self.expr_result_label, False, False, 4)
        root.pack_start(bar, False, False, 0)

        # Registers card
        self.regs_label = Gtk.Label()
        self.regs_label.set_xalign(0.0)
        self.regs_label.get_style_context().add_class("gem-sid-card")
        self.regs_label.get_style_context().add_class("gem-sid-mono")
        root.pack_start(self.regs_label, False, False, 0)

        # Pass-points card
        self.pp_label = Gtk.Label()
        self.pp_label.set_xalign(0.0)
        self.pp_label.get_style_context().add_class("gem-sid-card")
        self.pp_label.get_style_context().add_class("gem-sid-mono")
        root.pack_start(self.pp_label, False, False, 0)

        # Trace ring card
        self.trace_label = Gtk.Label()
        self.trace_label.set_xalign(0.0)
        self.trace_label.get_style_context().add_class("gem-sid-card")
        self.trace_label.get_style_context().add_class("gem-sid-mono")
        root.pack_start(self.trace_label, True, True, 0)

        self.widget = root
        self.gtk_ready = True
        self.refresh()

    def eval_expression(self, expr: str) -> dict[str, Any]:
        rc, val = self.debugger.eval_expr(expr)
        res = {
            "ok": rc == DRI_OK,
            "rc": rc,
            "expr": expr,
            "value": val,
            "hex": hex(val),
            "constitutional": constitutional_metadata(),
        }
        self._last_expr_result = res
        if self.gtk_ready and self.expr_result_label is not None:
            if rc == DRI_OK:
                self.expr_result_label.set_text(f"= 0x{val:X} ({val})")
            else:
                self.expr_result_label.set_text(f"ERR ({rc})")
        return res

    def step_pc(
        self,
        pc: int,
        *,
        caller_ring: int = DRI_RING_PL3,
        halbwachs_veto: bool = False,
    ) -> dict[str, Any]:
        reason, slot = self.debugger.step(caller_ring, pc, halbwachs_veto=halbwachs_veto)
        self.refresh()
        return {
            "pc": pc,
            "stop_reason": reason,
            "stop_name": STOP_REASON_NAMES.get(reason, str(reason)),
            "pp_slot": slot,
            "constitutional": constitutional_metadata(),
        }

    def refresh(self) -> None:
        if not self.gtk_ready:
            return
        regs_txt = "  ".join(f"R{i}=0x{v:04X}" for i, v in enumerate(self.debugger.regs))
        self.regs_label.set_text(f"PC=0x{self.debugger.pc:04X}  |  {regs_txt}")

        active_pps = [
            f"[{i}] @0x{pp.addr:04X} rem={pp.pass_count_remaining}/{pp.pass_count_init} "
            f"{PRED_OP_NAMES.get(pp.pred_op, '?')}(R{pp.pred_reg_idx},0x{pp.pred_val:X}) hits={pp.hits}"
            for i, pp in enumerate(self.debugger.passpoints)
            if pp.active
        ]
        self.pp_label.set_text("Pass-Points:\n" + ("\n".join(active_pps) if active_pps else "(none)"))

        traces = self.debugger.recent_traces()[-8:]
        tr_lines = [
            f"#{t['step_seq']:04d} PC=0x{t['pc']:04X} {t['stop_name']} slot={t['pp_slot']}"
            for t in traces
        ]
        self.trace_label.set_text("Trace Ring:\n" + ("\n".join(tr_lines) if tr_lines else "(empty)"))

    def snapshot(self) -> dict[str, Any]:
        snap = self.debugger.snapshot()
        snap["gtk_ready"] = self.gtk_ready
        snap["last_expr_result"] = dict(self._last_expr_result)
        return snap
