"""Clean-room Digital Research FlexOS 286/386 Pillars 8-10 for Unified Bicameral GEM OS.

Provides:
  1. Pillar 8 Python twin (`FlexOSAsyncEngine`) + C99 `ctypes` lockstep verifier
     (`verify_flexos_c99_lockstep`) against `native/c99/dri_flexos_async.{h,c}`:
     - Two-level ISR -> prioritized ASR queue (`doasr`, `doasr_evb`, `nextasr`)
     - Nested dispatch deferral (`nodisp`/`okdisp`) and ASR blocking-WAIT rejection
     - 31-bit per-process async event masks (`FLAGEVENT`/`FLAGSET`/`WAIT`/`STATUS`/`RETURN`/`CANCEL`)
     - SWI completion upcalls & 2-ring (`PL0`/`PL3`) `W^X` + `mrange()` segment validation
  2. Pillar 10 Modular 13-Field `DriverHeader` (`DH`) / `DriverListEntry` (`DLE`) Vtable:
     - 10 uniform verbs (`init`, `subdrv`, `uninit`, `select`, `flush`, `read`, `write`, `get`, `set`, `special`)
     - `DHF_DSYNC`/`DHF_USYNC`/`DHF_RSYNC` sync discipline & Halbwachs-gated `s_install()`
     - Silicon lane registration (`avx512:`, `vulkan0:`, `kvm8086:`, `agy_net:`, `tiny_zoe:`)
  3. Pillar 10 `pi:` Pipe Resource Manager (`FlexPipe`, `PipeManager`):
     - `A_NODESCT` (`0x0004`) non-destructive peek (zero cursor mutation for Halbwachs/SYSTAT)
     - `A_TEMP` (`0x0100`) delete-on-last-close & server `WAIT`-on-EOF backpressure
  4. GEM/3 `rclib` dirty-rectangle clipping algebra (`Rect`, `rc_intersect`, `rc_clip_list`)
  5. CP/NET Phase-2 deterministic RPC frame envelope (`NdRpcFrame`) with SHA-384 integrity

Constitutional invariants enforced: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import pathlib
import random
import shutil
import subprocess
import tempfile
from collections import deque
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any, Callable, Mapping, Sequence

from .ccpm_kernel import constitutional_metadata

FLEXOS_CONTRACT = "gem-flexos-pillars/v1.0"

# Authentic FlexOS ABI constants (mirrored via dri_abi.yaml -> dri_kernel_abi.h)
DRI_MAX_ASRS = 64
DRI_MAX_EVENTS_PER_PROC = 31
DRI_DEFINE_MAX_DEPTH = 99
DRI_MAX_SEGMENTS = 32
DRI_FLEXOS_EVENT_MASK31 = 0x7FFFFFFF

DRI_MRANGE_RD_ONLY = 0x01
DRI_MRANGE_SYS_SPC = 0x02
DRI_MRANGE_E_ERR = 0x80000000

DRI_EV_NOCANCEL = 0x01
DRI_EV_COMPLETE = 0x02
DRI_EV_ASR = 0x04
DRI_EV_CANCEL = 0x08

DRI_SEG_READ = 0x01
DRI_SEG_WRITE = 0x02
DRI_SEG_EXEC = 0x04
DRI_SEG_MLOCK = 0x08
DRI_SEG_SYSTEM = 0x10

DRI_RING_PL0 = 0
DRI_RING_PL3 = 3

DRI_SEG_CODE = 0
DRI_SEG_DATA = 1
DRI_SEG_HEAP = 2
DRI_SEG_STACK = 3

DRI_EV_CLEAR = 0
DRI_EV_PENDING = 1
DRI_EV_DONE = 2
DRI_EV_CANCELLED = 3

DRI_OK = 0
DRI_ERR_INVALID = -1
DRI_ERR_FULL = -2
DRI_ERR_ASR_FULL = -18
DRI_ERR_ASR_CANNOT_WAIT = -19
DRI_ERR_NEXTASR_REQUIRED = -20
DRI_ERR_EVENT_CANCELLED = -21
DRI_ERR_EVENT_NOCANCEL = -22
DRI_ERR_WX_VIOLATION = -23
DRI_ERR_MRANGE_FAULT = -24
DRI_ERR_REDUCED_ACCESS = -25
DRI_ERR_DEFINE_DEPTH = -26

# FlexOS DH / DLE / flags.h clean-room bitmasks
DHF_DSYNC = 0x01
DHF_USYNC = 0x02
DHF_RSYNC = 0x04
DHF_WORD = 0x08
DHF_DELIM = 0x10

A_NODESCT = 0x0004
A_DEVLOCK = 0x0040
A_REDUCE = 0x0080
A_TEMP = 0x0100
PAF_LIT = 0x4000


class DLEState(IntEnum):
    NOTINSTALLED = 0
    NEEDSD = 1
    RMOWNED = 2
    DVROWNED = 3
    OPT = 4


# ---------------------------------------------------------------------------
# 1. Pillar 8 Python Twin (FlexOSAsyncEngine) + C99 ctypes Lockstep Verifier
# ---------------------------------------------------------------------------


@dataclass
class _PyAsrEntry:
    active: bool = False
    priority: int = 0
    from_evb: bool = False
    allow_terminal: bool = True
    fn_id: int = 0
    seq: int = 0
    arg0: int = 0
    arg1: int = 0


@dataclass
class _PyEvb:
    state: int = DRI_EV_CLEAR
    flags: int = 0
    bit_idx: int = 0
    swi_vector: int = 0
    evasr_enabled: bool = False
    evasr_prio: int = 0
    evasr_fn_id: int = 0
    retcode: int = 0
    tag: int = 0


@dataclass
class _PyProcEvTable:
    p_evbits: int = 0
    p_evwait: int = 0
    p_evflg: int = 0
    swi_enabled: bool = True
    in_swi: bool = False
    swi_pending_mask: int = 0
    swi_fire_count: int = 0
    cancel_count: int = 0
    nocancel_blocks: int = 0
    slots: list[_PyEvb] = field(default_factory=lambda: [_PyEvb(bit_idx=i) for i in range(DRI_MAX_EVENTS_PER_PROC)])


@dataclass
class _PyMemSeg:
    active: bool = False
    kind: int = DRI_SEG_DATA
    ring: int = DRI_RING_PL3
    perms: int = DRI_SEG_READ
    draughts_sq: int = 0
    base: int = 0
    size: int = 0


def _scan_lowest_bits(mask: int, max_out: int) -> list[int]:
    out: list[int] = []
    m = int(mask) & 0xFFFFFFFFFFFFFFFF
    while m and len(out) < max_out:
        lsb = m & -m
        out.append(lsb.bit_length() - 1)
        m &= m - 1
    return out


class FlexOSAsyncEngine:
    """Pure-Python deterministic twin of C99 `dri_flexos_async.{h,c}`."""

    def __init__(self, max_procs: int = 32) -> None:
        self.max_procs = int(max_procs)
        self.indisp: int = 0
        self.in_asr: bool = False
        self.current_needs_next: bool = False
        self.current_did_next: bool = False
        self.asr_seq: int = 0
        self.asrs_queued: int = 0
        self.asrs_executed: int = 0
        self.asrs_chained: int = 0
        self.nextasr_faults: int = 0
        self.wait_in_asr_blocks: int = 0
        self.wx_violations: int = 0
        self.mrange_faults: int = 0
        self.exec_log: list[int] = []
        self.asr_pool: list[_PyAsrEntry] = [_PyAsrEntry() for _ in range(DRI_MAX_ASRS)]
        self.procs: list[_PyProcEvTable] = [_PyProcEvTable() for _ in range(self.max_procs)]
        self.segs: list[_PyMemSeg] = [_PyMemSeg() for _ in range(DRI_MAX_SEGMENTS)]

    def nodisp(self) -> None:
        self.indisp += 1

    def okdisp(self) -> int:
        if self.indisp == 0:
            return DRI_ERR_INVALID
        self.indisp -= 1
        return DRI_OK

    def _enqueue_asr(
        self,
        priority: int,
        fn_id: int,
        arg0: int,
        arg1: int,
        from_evb: bool,
        allow_terminal: bool,
    ) -> int:
        for e in self.asr_pool:
            if not e.active:
                self.asr_seq += 1
                e.active = True
                e.priority = int(priority) & 0xFF
                e.fn_id = int(fn_id) & 0xFFFF
                e.from_evb = bool(from_evb)
                e.allow_terminal = bool(allow_terminal)
                e.seq = self.asr_seq
                e.arg0 = int(arg0) & 0xFFFFFFFFFFFFFFFF
                e.arg1 = int(arg1) & 0xFFFFFFFFFFFFFFFF
                self.asrs_queued += 1
                return DRI_OK
        return DRI_ERR_ASR_FULL

    def doasr(self, priority: int, fn_id: int, arg0: int = 0, arg1: int = 0) -> int:
        return self._enqueue_asr(priority, fn_id, arg0, arg1, False, True)

    def doasr_evb(
        self,
        priority: int,
        fn_id: int,
        arg0: int = 0,
        arg1: int = 0,
        allow_terminal: bool = True,
    ) -> int:
        return self._enqueue_asr(priority, fn_id, arg0, arg1, True, allow_terminal)

    def nextasr(
        self,
        priority: int,
        next_fn_id: int,
        arg0: int = 0,
        arg1: int = 0,
        allow_terminal: bool = True,
    ) -> int:
        if not self.in_asr:
            return DRI_ERR_INVALID
        rc = self._enqueue_asr(priority, next_fn_id, arg0, arg1, True, allow_terminal)
        if rc == DRI_OK:
            self.current_did_next = True
            self.asrs_chained += 1
        return rc

    def asr_mark_terminal(self) -> int:
        if not self.in_asr:
            return DRI_ERR_INVALID
        self.current_did_next = True
        return DRI_OK

    def pending_asr_count(self) -> int:
        return sum(1 for e in self.asr_pool if e.active)

    def dispatch_drain_asrs(
        self,
        cb: Callable[["FlexOSAsyncEngine", _PyAsrEntry], None] | None = None,
    ) -> int:
        if self.indisp > 0:
            return 0
        if self.in_asr:
            return DRI_ERR_INVALID
        drained = 0
        while True:
            best_idx = -1
            for i, cand in enumerate(self.asr_pool):
                if not cand.active:
                    continue
                if best_idx < 0:
                    best_idx = i
                else:
                    best = self.asr_pool[best_idx]
                    if cand.priority < best.priority or (
                        cand.priority == best.priority and cand.seq < best.seq
                    ):
                        best_idx = i
            if best_idx < 0:
                break
            e = self.asr_pool[best_idx]
            snap = _PyAsrEntry(
                active=True,
                priority=e.priority,
                from_evb=e.from_evb,
                allow_terminal=e.allow_terminal,
                fn_id=e.fn_id,
                seq=e.seq,
                arg0=e.arg0,
                arg1=e.arg1,
            )
            e.active = False
            self.in_asr = True
            self.current_needs_next = bool(snap.from_evb and not snap.allow_terminal)
            self.current_did_next = False
            self.exec_log.append(snap.fn_id)
            self.asrs_executed += 1
            if cb is not None:
                cb(self, snap)
            faulted = bool(self.current_needs_next and not self.current_did_next)
            self.in_asr = False
            self.current_needs_next = False
            self.current_did_next = False
            drained += 1
            if faulted:
                self.nextasr_faults += 1
                return DRI_ERR_NEXTASR_REQUIRED
        return drained

    def ev_alloc(
        self,
        pid: int,
        flags: int = 0,
        swi_vector: int = 0,
        evasr_enabled: bool = False,
        evasr_prio: int = 100,
        evasr_fn_id: int = 0,
        tag: int = 0,
    ) -> tuple[int, int]:
        if pid < 0 or pid >= self.max_procs:
            return DRI_ERR_INVALID, 0
        pt = self.procs[pid]
        free_mask = (~pt.p_evbits) & DRI_FLEXOS_EVENT_MASK31
        if free_mask == 0:
            return DRI_ERR_FULL, 0
        idx = _scan_lowest_bits(free_mask, 1)[0]
        bit = 1 << idx
        pt.p_evbits |= bit
        pt.p_evflg &= ~bit
        pt.p_evwait &= ~bit
        pt.swi_pending_mask &= ~bit
        pt.slots[idx] = _PyEvb(
            state=DRI_EV_PENDING,
            flags=int(flags) & (DRI_EV_NOCANCEL | DRI_EV_ASR),
            bit_idx=idx,
            swi_vector=int(swi_vector) & 0xFF,
            evasr_enabled=bool(evasr_enabled),
            evasr_prio=int(evasr_prio) & 0xFF,
            evasr_fn_id=int(evasr_fn_id) & 0xFFFF,
            retcode=0,
            tag=int(tag) & 0xFFFFFFFFFFFFFFFF,
        )
        return DRI_OK, bit

    def ev_complete(self, pid: int, mask: int, retcode: int = 0) -> int:
        if pid < 0 or pid >= self.max_procs:
            return DRI_ERR_INVALID
        pt = self.procs[pid]
        target = int(mask) & pt.p_evbits & DRI_FLEXOS_EVENT_MASK31
        if target == 0:
            return DRI_ERR_INVALID
        for idx in _scan_lowest_bits(target, DRI_MAX_EVENTS_PER_PROC):
            ev = pt.slots[idx]
            if ev.state != DRI_EV_PENDING:
                continue
            ev.state = DRI_EV_DONE
            ev.flags |= DRI_EV_COMPLETE
            ev.retcode = int(retcode)
            pt.p_evflg |= 1 << idx
            if ev.swi_vector != 0:
                pt.swi_pending_mask |= 1 << idx
            if ev.evasr_enabled:
                rc = self.doasr_evb(ev.evasr_prio, ev.evasr_fn_id, pid, ev.tag, True)
                if rc != DRI_OK:
                    return rc
        return DRI_OK

    def ev_wait_mask(self, pid: int, wait_mask: int) -> tuple[int, int]:
        if pid < 0 or pid >= self.max_procs:
            return DRI_ERR_INVALID, 0
        if self.in_asr:
            self.wait_in_asr_blocks += 1
            return DRI_ERR_ASR_CANNOT_WAIT, 0
        pt = self.procs[pid]
        valid = int(wait_mask) & pt.p_evbits & DRI_FLEXOS_EVENT_MASK31
        if valid == 0:
            return DRI_ERR_INVALID, 0
        ready = pt.p_evflg & valid
        if ready:
            pt.p_evwait &= ~ready
            return DRI_OK, ready
        pt.p_evwait |= valid
        return DRI_OK, 0

    def ev_status(self, pid: int, query_mask: int) -> int:
        if pid < 0 or pid >= self.max_procs:
            return 0
        pt = self.procs[pid]
        return pt.p_evflg & int(query_mask) & pt.p_evbits & DRI_FLEXOS_EVENT_MASK31

    def ev_return(self, pid: int, bit_idx: int) -> tuple[int, int]:
        if pid < 0 or pid >= self.max_procs or bit_idx < 0 or bit_idx >= DRI_MAX_EVENTS_PER_PROC:
            return DRI_ERR_INVALID, 0
        pt = self.procs[pid]
        bit = 1 << bit_idx
        if (pt.p_evbits & bit) == 0 or (pt.p_evflg & bit) == 0:
            return DRI_ERR_INVALID, 0
        ret = pt.slots[bit_idx].retcode
        pt.p_evbits &= ~bit
        pt.p_evflg &= ~bit
        pt.p_evwait &= ~bit
        pt.swi_pending_mask &= ~bit
        pt.slots[bit_idx] = _PyEvb(bit_idx=bit_idx)
        return DRI_OK, ret

    def ev_cancel_mask(self, pid: int, cancel_mask: int) -> tuple[int, int]:
        if pid < 0 or pid >= self.max_procs:
            return DRI_ERR_INVALID, 0
        pt = self.procs[pid]
        target = int(cancel_mask) & pt.p_evbits & DRI_FLEXOS_EVENT_MASK31
        cancelled = 0
        blocked = 0
        for idx in _scan_lowest_bits(target, DRI_MAX_EVENTS_PER_PROC):
            ev = pt.slots[idx]
            if ev.state != DRI_EV_PENDING:
                continue
            if ev.flags & DRI_EV_NOCANCEL:
                pt.nocancel_blocks += 1
                blocked += 1
                continue
            ev.state = DRI_EV_CANCELLED
            ev.flags |= DRI_EV_CANCEL
            ev.retcode = DRI_ERR_EVENT_CANCELLED
            pt.p_evflg |= 1 << idx
            pt.cancel_count += 1
            cancelled |= 1 << idx
        if cancelled == 0 and blocked > 0:
            return DRI_ERR_EVENT_NOCANCEL, 0
        return DRI_OK, cancelled

    def swi_set_enable(self, pid: int, enable: bool) -> int:
        if pid < 0 or pid >= self.max_procs:
            return DRI_ERR_INVALID
        self.procs[pid].swi_enabled = bool(enable)
        return DRI_OK

    def swi_drain(self, pid: int, max_out: int = 31) -> list[int]:
        if pid < 0 or pid >= self.max_procs:
            return []
        pt = self.procs[pid]
        if not pt.swi_enabled or pt.swi_pending_mask == 0:
            return []
        out: list[int] = []
        pt.in_swi = True
        for idx in _scan_lowest_bits(pt.swi_pending_mask, DRI_MAX_EVENTS_PER_PROC):
            if len(out) >= max_out:
                break
            vec = pt.slots[idx].swi_vector
            pt.swi_pending_mask &= ~(1 << idx)
            if vec:
                out.append(vec)
                pt.swi_fire_count += 1
        pt.in_swi = False
        return out

    def seg_register(
        self,
        kind: int,
        ring: int,
        perms: int,
        base: int,
        size: int,
        draughts_sq: int = 0,
    ) -> tuple[int, int]:
        if size <= 0 or ring not in (DRI_RING_PL0, DRI_RING_PL3) or not (0 <= draughts_sq <= 32):
            return DRI_ERR_INVALID, -1
        if (perms & DRI_SEG_WRITE) and (perms & DRI_SEG_EXEC):
            self.wx_violations += 1
            return DRI_ERR_WX_VIOLATION, -1
        if kind == DRI_SEG_CODE and (perms & DRI_SEG_WRITE):
            self.wx_violations += 1
            return DRI_ERR_WX_VIOLATION, -1
        if kind in (DRI_SEG_DATA, DRI_SEG_HEAP, DRI_SEG_STACK) and (perms & DRI_SEG_EXEC):
            self.wx_violations += 1
            return DRI_ERR_WX_VIOLATION, -1
        for i, seg in enumerate(self.segs):
            if not seg.active:
                seg.active = True
                seg.kind = int(kind)
                seg.ring = int(ring)
                seg.perms = int(perms) | (DRI_SEG_SYSTEM if ring == DRI_RING_PL0 else 0)
                seg.draughts_sq = int(draughts_sq)
                seg.base = int(base)
                seg.size = int(size)
                return DRI_OK, i
        return DRI_ERR_FULL, -1

    def mrange_check(
        self,
        caller_ring: int,
        addr: int,
        length: int,
        want_write: bool = False,
        want_exec: bool = False,
    ) -> int:
        if length <= 0 or caller_ring not in (DRI_RING_PL0, DRI_RING_PL3):
            self.mrange_faults += 1
            return DRI_MRANGE_E_ERR
        for s in self.segs:
            if not s.active:
                continue
            if addr >= s.base and (addr + length) <= (s.base + s.size):
                if caller_ring == DRI_RING_PL3 and (s.ring == DRI_RING_PL0 or (s.perms & DRI_SEG_SYSTEM)):
                    self.mrange_faults += 1
                    return DRI_MRANGE_E_ERR
                if want_write and not (s.perms & DRI_SEG_WRITE):
                    self.mrange_faults += 1
                    return DRI_MRANGE_E_ERR
                if want_exec and not (s.perms & DRI_SEG_EXEC):
                    self.mrange_faults += 1
                    return DRI_MRANGE_E_ERR
                attrs = 0
                if not (s.perms & DRI_SEG_WRITE):
                    attrs |= DRI_MRANGE_RD_ONLY
                if s.ring == DRI_RING_PL0 or (s.perms & DRI_SEG_SYSTEM):
                    attrs |= DRI_MRANGE_SYS_SPC
                return attrs
        self.mrange_faults += 1
        return DRI_MRANGE_E_ERR


def _find_native_c99_dir() -> pathlib.Path:
    repo_root = pathlib.Path(__file__).resolve().parents[2]
    local_dir = repo_root / "native" / "c99"
    if (local_dir / "dri_flexos_async.c").is_file():
        return local_dir
    zoe_dir = repo_root.parent / "Zoe" / "edge_core" / "c"
    if (zoe_dir / "dri_flexos_async.c").is_file():
        return zoe_dir
    raise FileNotFoundError("dri_flexos_async.c not found in native/c99 or Zoe/edge_core/c")


def verify_flexos_c99_lockstep(*, ops: int = 1000, seed: int = 20261227) -> dict[str, Any]:
    """Compile C99 `dri_flexos_async.c` and run randomized lockstep against `FlexOSAsyncEngine`."""
    c99_dir = _find_native_c99_dir()
    cc = shutil.which("cc") or shutil.which("gcc")
    if not cc:
        return {"ok": False, "error": "C compiler not found", "divergences": 1}

    with tempfile.TemporaryDirectory(prefix="gem_flexos_lockstep_") as td:
        so_path = pathlib.Path(td) / "libdri_flexos.so"
        wrapper_c = pathlib.Path(td) / "flexos_wrap.c"
        wrapper_c.write_text(
            '#include "dri_flexos_async.h"\n'
            "size_t wrap_sizeof_ctx(void) { return sizeof(dri_flexos_ctx_t); }\n"
            "uint32_t wrap_asrs_exec(const dri_flexos_ctx_t *c) { return c->asrs_executed; }\n"
            "uint32_t wrap_evbits(const dri_flexos_ctx_t *c, uint32_t p) { return c->procs[p].p_evbits; }\n"
            "uint32_t wrap_evflg(const dri_flexos_ctx_t *c, uint32_t p) { return c->procs[p].p_evflg; }\n"
            "uint32_t wrap_wx_v(const dri_flexos_ctx_t *c) { return c->wx_violations; }\n"
            "uint32_t wrap_mr_f(const dri_flexos_ctx_t *c) { return c->mrange_faults; }\n",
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

        lib.dri_flexos_init.argtypes = [ctypes.c_void_p]
        lib.dri_nodisp.argtypes = [ctypes.c_void_p]
        lib.dri_okdisp.argtypes = [ctypes.c_void_p]
        lib.dri_okdisp.restype = ctypes.c_int32
        lib.dri_doasr.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint64, ctypes.c_uint64]
        lib.dri_doasr.restype = ctypes.c_int32
        lib.dri_dispatch_drain_asrs.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        lib.dri_dispatch_drain_asrs.restype = ctypes.c_int32
        lib.dri_ev_alloc.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint8, ctypes.c_uint8,
            ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint64,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        lib.dri_ev_alloc.restype = ctypes.c_int32
        lib.dri_ev_complete.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int32]
        lib.dri_ev_complete.restype = ctypes.c_int32
        lib.dri_ev_wait_mask.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
        lib.dri_ev_wait_mask.restype = ctypes.c_int32
        lib.dri_ev_return.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(ctypes.c_int32)]
        lib.dri_ev_return.restype = ctypes.c_int32
        lib.dri_ev_cancel_mask.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
        lib.dri_ev_cancel_mask.restype = ctypes.c_int32
        lib.dri_seg_register.argtypes = [
            ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
            ctypes.c_uint64, ctypes.c_uint64, ctypes.c_uint8, ctypes.POINTER(ctypes.c_uint32),
        ]
        lib.dri_seg_register.restype = ctypes.c_int32
        lib.dri_mrange_check.argtypes = [
            ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint64, ctypes.c_uint64,
            ctypes.c_uint8, ctypes.c_uint8,
        ]
        lib.dri_mrange_check.restype = ctypes.c_uint32
        lib.wrap_asrs_exec.argtypes = [ctypes.c_void_p]
        lib.wrap_asrs_exec.restype = ctypes.c_uint32
        lib.wrap_evbits.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        lib.wrap_evbits.restype = ctypes.c_uint32
        lib.wrap_evflg.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        lib.wrap_evflg.restype = ctypes.c_uint32
        lib.wrap_wx_v.argtypes = [ctypes.c_void_p]
        lib.wrap_wx_v.restype = ctypes.c_uint32
        lib.wrap_mr_f.argtypes = [ctypes.c_void_p]
        lib.wrap_mr_f.restype = ctypes.c_uint32

        lib.dri_flexos_init(c_ptr)
        py = FlexOSAsyncEngine()
        rng = random.Random(seed)
        divergences = 0

        for step in range(ops):
            op = rng.randrange(9)
            pid = rng.randrange(4)
            if op == 0:
                prio = rng.randrange(256)
                fn = rng.randrange(1, 500)
                c_rc = int(lib.dri_doasr(c_ptr, prio, fn, step, pid))
                py_rc = py.doasr(prio, fn, step, pid)
                if c_rc != py_rc:
                    divergences += 1
            elif op == 1:
                c_rc = int(lib.dri_dispatch_drain_asrs(c_ptr, None, None))
                py_rc = py.dispatch_drain_asrs()
                if c_rc != py_rc:
                    divergences += 1
            elif op == 2:
                if rng.random() < 0.45:
                    lib.dri_nodisp(c_ptr)
                    py.nodisp()
                else:
                    if int(lib.dri_okdisp(c_ptr)) != py.okdisp():
                        divergences += 1
            elif op == 3:
                flags = DRI_EV_NOCANCEL if rng.random() < 0.2 else 0
                swi = rng.randrange(0, 16)
                evasr = 1 if rng.random() < 0.25 else 0
                c_mask = ctypes.c_uint32(0)
                c_rc = int(lib.dri_ev_alloc(c_ptr, pid, flags, swi, evasr, 50, 700 + pid, step, ctypes.byref(c_mask)))
                py_rc, py_mask = py.ev_alloc(pid, flags, swi, bool(evasr), 50, 700 + pid, step)
                if c_rc != py_rc or c_mask.value != py_mask:
                    divergences += 1
            elif op == 4:
                bit = 1 << rng.randrange(12)
                rc_val = rng.randint(-5, 50)
                c_rc = int(lib.dri_ev_complete(c_ptr, pid, bit, rc_val))
                py_rc = py.ev_complete(pid, bit, rc_val)
                if c_rc != py_rc:
                    divergences += 1
            elif op == 5:
                mask = rng.randrange(1, 1 << 12)
                c_out = ctypes.c_uint32(0)
                c_rc = int(lib.dri_ev_cancel_mask(c_ptr, pid, mask, ctypes.byref(c_out)))
                py_rc, py_out = py.ev_cancel_mask(pid, mask)
                if c_rc != py_rc or c_out.value != py_out:
                    divergences += 1
            elif op == 6:
                mask = rng.randrange(1, 1 << 12)
                c_out = ctypes.c_uint32(0)
                c_rc = int(lib.dri_ev_wait_mask(c_ptr, pid, mask, ctypes.byref(c_out)))
                py_rc, py_out = py.ev_wait_mask(pid, mask)
                if c_rc != py_rc or c_out.value != py_out:
                    divergences += 1
            elif op == 7:
                bidx = rng.randrange(12)
                c_ret = ctypes.c_int32(0)
                c_rc = int(lib.dri_ev_return(c_ptr, pid, bidx, ctypes.byref(c_ret)))
                py_rc, py_ret = py.ev_return(pid, bidx)
                if c_rc != py_rc or (c_rc == DRI_OK and c_ret.value != py_ret):
                    divergences += 1
            else:
                if rng.random() < 0.45:
                    kind = rng.choice([DRI_SEG_CODE, DRI_SEG_DATA, DRI_SEG_HEAP, DRI_SEG_STACK])
                    ring = rng.choice([DRI_RING_PL0, DRI_RING_PL3])
                    perms = rng.choice([
                        DRI_SEG_READ | DRI_SEG_EXEC,
                        DRI_SEG_READ | DRI_SEG_WRITE,
                        DRI_SEG_READ | DRI_SEG_WRITE | DRI_SEG_EXEC,
                        DRI_SEG_READ | DRI_SEG_MLOCK,
                    ])
                    base = 0x10000 + rng.randrange(16) * 0x4000
                    c_sid = ctypes.c_uint32(0)
                    c_rc = int(lib.dri_seg_register(c_ptr, kind, ring, perms, base, 0x2000, rng.randrange(1, 33), ctypes.byref(c_sid)))
                    py_rc, py_sid = py.seg_register(kind, ring, perms, base, 0x2000, rng.randrange(1, 33))
                    if c_rc != py_rc or (c_rc == DRI_OK and c_sid.value != py_sid):
                        divergences += 1
                else:
                    ring = rng.choice([DRI_RING_PL0, DRI_RING_PL3])
                    addr = 0x10000 + rng.randrange(16) * 0x4000 + rng.randrange(0, 0x1000)
                    w = 1 if rng.random() < 0.5 else 0
                    x = 1 if rng.random() < 0.5 else 0
                    c_attr = int(lib.dri_mrange_check(c_ptr, ring, addr, 0x100, w, x))
                    py_attr = py.mrange_check(ring, addr, 0x100, bool(w), bool(x))
                    if c_attr != py_attr:
                        divergences += 1

            # Check state parity every step on pid
            if (
                int(lib.wrap_evbits(c_ptr, pid)) != py.procs[pid].p_evbits
                or int(lib.wrap_evflg(c_ptr, pid)) != py.procs[pid].p_evflg
                or int(lib.wrap_asrs_exec(c_ptr)) != py.asrs_executed
                or int(lib.wrap_wx_v(c_ptr)) != py.wx_violations
                or int(lib.wrap_mr_f(c_ptr)) != py.mrange_faults
            ):
                divergences += 1

        return {
            "contract": FLEXOS_CONTRACT,
            "ok": divergences == 0,
            "ops_tested": ops,
            "seed": seed,
            "divergences": divergences,
            "asrs_executed": py.asrs_executed,
            "wx_violations_blocked": py.wx_violations,
            "mrange_faults_blocked": py.mrange_faults,
            "c99_ctx_bytes": ctx_sz,
            "constitutional": constitutional_metadata(),
        }


# ---------------------------------------------------------------------------
# 2. Pillar 10: 13-Field FlexOS DriverHeader (DH) & DriverListEntry (DLE)
# ---------------------------------------------------------------------------


@dataclass
class DriverRequestBlock:
    """Uniform FlexOS DPBLK request envelope across all 10 driver verbs."""

    unitno: int = 0
    option: int = 0
    flags: int = 0
    pid: int = 0
    payload: Any = None
    bufsiz: int = 0
    offset: int = 0
    delim: str = "\n"


@dataclass
class DriverHeader:
    """Authentic 13-field FlexOS Driver Header (`dh.h`) with 10 uniform verbs."""

    name: str
    nbrunits: int = 1
    flags: int = DHF_DSYNC
    # 10 uniform verb callables (optional; defaults provided by DriverManager)
    init: Callable[[DriverRequestBlock], dict[str, Any]] | None = None
    subdrv: Callable[[DriverRequestBlock], dict[str, Any]] | None = None
    uninit: Callable[[DriverRequestBlock], dict[str, Any]] | None = None
    select: Callable[[DriverRequestBlock], dict[str, Any]] | None = None
    flush: Callable[[DriverRequestBlock], dict[str, Any]] | None = None
    read: Callable[[DriverRequestBlock], dict[str, Any]] | None = None
    write: Callable[[DriverRequestBlock], dict[str, Any]] | None = None
    get: Callable[[DriverRequestBlock], dict[str, Any]] | None = None
    set: Callable[[DriverRequestBlock], dict[str, Any]] | None = None
    special: Callable[[DriverRequestBlock], dict[str, Any]] | None = None
    # OS-populated fields
    mx_id: str = ""
    first_sibling: int | None = None


@dataclass
class DriverListEntry:
    """FlexOS Driver List Entry (`DLE`, IDs starting at 0x100)."""

    dl_id: int
    dl_name: str
    dl_type: str
    dl_unitno: int
    dl_state: DLEState
    dl_owner_pid: int
    dl_access: int
    dh: DriverHeader
    parent_dle: int | None = None
    subdrivers: list[int] = field(default_factory=list)
    endpoint: str = ""
    locked_by_pid: int | None = None


class DriverManager:
    """Modular FlexOS driver registry with Halbwachs-gated `s_install` & subdriver stacking."""

    FIRST_DLE = 0x100

    def __init__(self) -> None:
        self._next_id = self.FIRST_DLE
        self.dles: dict[int, DriverListEntry] = {}
        self.by_name: dict[str, int] = {}

    def s_install(
        self,
        name: str,
        dl_type: str,
        dh: DriverHeader,
        *,
        owner_pid: int = 0,
        unitno: int = 0,
        access: int = 0x000F,
        parent_name: str | None = None,
        endpoint: str = "",
        halbwachs_allowed: bool = True,
    ) -> dict[str, Any]:
        if not halbwachs_allowed:
            return {"ok": False, "error": "HALBWACHS_INSTALL_DENIED", "name": name}
        canon = name if name.endswith(":") else f"{name}:"
        key = canon.lower()
        if key in self.by_name:
            return {"ok": False, "error": "DRIVER_ALREADY_INSTALLED", "name": canon}
        parent_id: int | None = None
        if parent_name:
            pcanon = parent_name if parent_name.endswith(":") else f"{parent_name}:"
            parent_id = self.by_name.get(pcanon.lower())
            if parent_id is None:
                return {"ok": False, "error": "PARENT_DRIVER_NOT_FOUND", "parent": pcanon}

        dl_id = self._next_id
        self._next_id += 1
        dh.mx_id = f"MX:DRV:{canon.upper()}"
        dle = DriverListEntry(
            dl_id=dl_id,
            dl_name=canon,
            dl_type=dl_type,
            dl_unitno=int(unitno),
            dl_state=DLEState.DVROWNED if parent_id is not None else DLEState.RMOWNED,
            dl_owner_pid=int(owner_pid),
            dl_access=int(access) & 0xFFFF,
            dh=dh,
            parent_dle=parent_id,
            endpoint=endpoint,
        )
        self.dles[dl_id] = dle
        self.by_name[key] = dl_id
        if parent_id is not None:
            self.dles[parent_id].subdrivers.append(dl_id)

        init_res: dict[str, Any] = {"ok": True}
        if dh.init is not None:
            init_res = dh.init(DriverRequestBlock(unitno=unitno, pid=owner_pid, payload={"endpoint": endpoint}))
        return {"ok": True, "dl_id": dl_id, "name": canon, "state": dle.dl_state.name, "init": init_res}

    def dispatch(self, name: str, verb: str, req: DriverRequestBlock | None = None) -> dict[str, Any]:
        canon = name if name.endswith(":") else f"{name}:"
        dl_id = self.by_name.get(canon.lower())
        if dl_id is None:
            return {"ok": False, "error": "DRIVER_NOT_FOUND", "name": canon}
        dle = self.dles[dl_id]
        r = req or DriverRequestBlock(unitno=dle.dl_unitno)
        if dle.locked_by_pid is not None and r.pid != dle.locked_by_pid and verb in ("write", "set", "special", "uninit"):
            return {"ok": False, "error": "DEVLOCK_CONFLICT", "holder_pid": dle.locked_by_pid}
        if r.flags & A_DEVLOCK:
            dle.locked_by_pid = r.pid
        fn = getattr(dle.dh, verb, None)
        if fn is None:
            return {"ok": False, "error": "VERB_NOT_IMPLEMENTED", "verb": verb, "name": canon}
        out = dict(fn(r))
        out.setdefault("ok", True)
        out["dl_id"] = dl_id
        out["sync_mode"] = (
            "DSYNC" if (dle.dh.flags & DHF_DSYNC) else ("USYNC" if (dle.dh.flags & DHF_USYNC) else "RSYNC")
        )
        return out

    def install_default_silicon_lanes(self) -> list[dict[str, Any]]:
        """Mount canonical Willow Cove silicon lanes behind uniform 10-verb DH drivers."""
        lanes = [
            ("avx512:", "SILICON_CPU", "http://127.0.0.1:8092", DHF_DSYNC),
            ("vulkan0:", "SILICON_GPU", "http://127.0.0.1:8094", DHF_USYNC),
            ("kvm8086:", "SILICON_KVM", "core0://ept-enclave", DHF_DSYNC),
            ("agy_net:", "CLOUD_PEER", "http://127.0.0.1:8088", DHF_RSYNC),
            ("tiny_zoe:", "EDGE_Q15", "q15://apdu-ins-0x03", DHF_DSYNC),
        ]
        installed: list[dict[str, Any]] = []
        for nm, dtype, ep, fl in lanes:
            if nm in self.by_name:
                continue
            dh = DriverHeader(
                name=nm,
                nbrunits=1,
                flags=fl,
                get=lambda req, _nm=nm, _ep=ep: {"ok": True, "driver": _nm, "endpoint": _ep, "unit": req.unitno},
                read=lambda req, _nm=nm: {"ok": True, "driver": _nm, "peek": bool(req.flags & A_NODESCT), "bytes": 0},
                write=lambda req, _nm=nm: {"ok": True, "driver": _nm, "accepted_payload": req.payload},
                flush=lambda req, _nm=nm: {"ok": True, "driver": _nm, "flushed": True},
            )
            installed.append(self.s_install(nm, dtype, dh, endpoint=ep))
        return installed

    def snapshot(self) -> list[dict[str, Any]]:
        return [
            {
                "dl_id": f"0x{d.dl_id:03X}",
                "name": d.dl_name,
                "type": d.dl_type,
                "unit": d.dl_unitno,
                "state": d.dl_state.name,
                "endpoint": d.endpoint,
                "parent": d.parent_dle,
                "subdrivers": list(d.subdrivers),
                "locked_by_pid": d.locked_by_pid,
            }
            for d in self.dles.values()
        ]


# ---------------------------------------------------------------------------
# 3. Pillar 10: FlexOS `pi:` Pipe Resource Manager (A_NODESCT Peek + A_TEMP)
# ---------------------------------------------------------------------------


@dataclass
class FlexPipe:
    name: str
    capacity: int = 256
    temp_delete: bool = False
    buffer: deque[dict[str, Any]] = field(default_factory=deque)
    open_readers: set[int] = field(default_factory=set)
    open_writers: set[int] = field(default_factory=set)
    server_waiting_eof: bool = False
    peek_count: int = 0
    read_count: int = 0
    write_count: int = 0


class PipeManager:
    """FlexOS `pi:` Pipe RM supporting non-destructive peek (`A_NODESCT`), `A_TEMP`, & server WAIT-on-EOF."""

    def __init__(self) -> None:
        self.pipes: dict[str, FlexPipe] = {}

    def _canon(self, name: str) -> str:
        s = name.strip()
        return s if s.lower().startswith("pi:") else f"pi:{s}"

    def create(self, name: str, *, capacity: int = 256, flags: int = 0, pid: int = 0) -> dict[str, Any]:
        cn = self._canon(name)
        if cn in self.pipes:
            return {"ok": False, "error": "PIPE_EXISTS", "name": cn}
        p = FlexPipe(name=cn, capacity=max(4, int(capacity)), temp_delete=bool(flags & A_TEMP))
        p.open_readers.add(pid)
        p.open_writers.add(pid)
        self.pipes[cn] = p
        return {"ok": True, "name": cn, "temp_delete": p.temp_delete}

    def open_pipe(self, name: str, *, pid: int, reader: bool = True, writer: bool = False) -> dict[str, Any]:
        cn = self._canon(name)
        p = self.pipes.get(cn)
        if p is None:
            return {"ok": False, "error": "PIPE_NOT_FOUND", "name": cn}
        if reader:
            p.open_readers.add(pid)
        if writer:
            p.open_writers.add(pid)
            p.server_waiting_eof = False
        return {"ok": True, "name": cn, "readers": len(p.open_readers), "writers": len(p.open_writers)}

    def write(self, name: str, pid: int, message: Mapping[str, Any]) -> dict[str, Any]:
        cn = self._canon(name)
        p = self.pipes.get(cn)
        if p is None:
            return {"ok": False, "error": "PIPE_NOT_FOUND", "name": cn}
        if len(p.buffer) >= p.capacity:
            return {"ok": False, "error": "PIPE_FULL", "name": cn, "depth": len(p.buffer)}
        p.buffer.append({"pid": pid, "msg": dict(message)})
        p.write_count += 1
        p.server_waiting_eof = False
        return {"ok": True, "name": cn, "depth": len(p.buffer)}

    def read(self, name: str, pid: int, *, flags: int = 0, server_wait_on_eof: bool = True) -> dict[str, Any]:
        """Read from `pi:`; with `A_NODESCT`, performs zero-mutation Halbwachs peek."""
        cn = self._canon(name)
        p = self.pipes.get(cn)
        if p is None:
            return {"ok": False, "error": "PIPE_NOT_FOUND", "name": cn}
        if not p.buffer:
            if not p.open_writers:
                if server_wait_on_eof:
                    p.server_waiting_eof = True
                    return {"ok": True, "status": "SERVER_WAIT_ON_EOF", "name": cn, "data": None}
                return {"ok": True, "status": "EOF", "name": cn, "data": None}
            return {"ok": True, "status": "EMPTY_WAIT", "name": cn, "data": None}
        if flags & A_NODESCT:
            p.peek_count += 1
            return {"ok": True, "status": "PEEK_OK", "non_destructive": True, "depth": len(p.buffer), "data": dict(p.buffer[0])}
        item = p.buffer.popleft()
        p.read_count += 1
        return {"ok": True, "status": "READ_OK", "non_destructive": False, "depth": len(p.buffer), "data": item}

    def close(self, name: str, pid: int) -> dict[str, Any]:
        cn = self._canon(name)
        p = self.pipes.get(cn)
        if p is None:
            return {"ok": False, "error": "PIPE_NOT_FOUND", "name": cn}
        p.open_readers.discard(pid)
        p.open_writers.discard(pid)
        deleted = False
        if p.temp_delete and not p.open_readers and not p.open_writers:
            del self.pipes[cn]
            deleted = True
        return {"ok": True, "name": cn, "deleted": deleted}


# ---------------------------------------------------------------------------
# 4. GEM/3 `rclib` Dirty-Rectangle Clipping Algebra & CP/NET Phase-2 RPC
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    w: int
    h: int

    @property
    def empty(self) -> bool:
        return self.w <= 0 or self.h <= 0


def rc_intersect(a: Rect, b: Rect) -> Rect | None:
    """Exact GEM/3 `rc_intersect()` rectangle intersection."""
    x1 = max(a.x, b.x)
    y1 = max(a.y, b.y)
    x2 = min(a.x + a.w, b.x + b.w)
    y2 = min(a.y + a.h, b.y + b.h)
    if x2 <= x1 or y2 <= y1:
        return None
    return Rect(x1, y1, x2 - x1, y2 - y1)


def rc_clip_list(dirty: Rect, clip_rects: Sequence[Rect]) -> list[Rect]:
    """Clip a dirty rectangle against a GEM/3 window rectangle list."""
    out: list[Rect] = []
    for c in clip_rects:
        inter = rc_intersect(dirty, c)
        if inter is not None and not inter.empty:
            out.append(inter)
    return out


@dataclass(frozen=True)
class NdRpcFrame:
    """Lightweight CP/NET-inspired (`NDOS -> SNIOS -> SLVSP`) deterministic RPC frame for Phase-2 Sister IPC."""

    fmt: int          # 0 = request, 1 = response
    dest_node: int    # 0..255 (9-Sister Honeycomb node ID)
    src_node: int
    func_code: int    # BDOS/FlexOS SVC function code
    payload: dict[str, Any]
    sha384: str


def encode_nd_rpc(dest_node: int, src_node: int, func_code: int, payload: Mapping[str, Any], *, fmt: int = 0) -> bytes:
    body = {
        "fmt": int(fmt) & 0xFF,
        "dest": int(dest_node) & 0xFF,
        "src": int(src_node) & 0xFF,
        "fn": int(func_code) & 0xFF,
        "payload": dict(payload),
    }
    raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha384(raw).hexdigest()[:32]
    body["sha384"] = digest
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")


def decode_nd_rpc(frame_bytes: bytes) -> NdRpcFrame:
    obj = json.loads(frame_bytes.decode("utf-8"))
    got_digest = str(obj.pop("sha384", ""))
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    expected = hashlib.sha384(raw).hexdigest()[:32]
    if got_digest != expected:
        raise ValueError("ND_RPC_INTEGRITY_MISMATCH")
    return NdRpcFrame(
        fmt=int(obj["fmt"]),
        dest_node=int(obj["dest"]),
        src_node=int(obj["src"]),
        func_code=int(obj["fn"]),
        payload=dict(obj["payload"]),
        sha384=got_digest,
    )
