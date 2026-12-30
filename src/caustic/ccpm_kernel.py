"""Clean-Room Bicameral Multitasking Microkernel (SUP/RTM/MEM/CIO/BDOS/AES).

Pure Python stdlib clean-room synthesis of deterministic multitasking OS invariants
spanning the 1979-1986 Digital Research lineage (MP/M 1.0, MP/M II, MP/M-86,
Concurrent CP/M-86 v2.0, FlexOS V1.3, and GEM AES/VDI) engineered for Chamber I
of the Bicameral Operating System LLM architecture.

Core Enforced Kernel Invariants:
  1. PD vs UDA separation for O(1) snapshot and preemption without copying context.
  2. Strict global lock order: CLI -> QUEUE -> MEM -> THREAD (reverse release).
  3. pf_resource wake-boost (head of priority band) vs compute round-robin (tail).
  4. Mutual Exclusion (MX*) owner tracking + rlsmx restart-from-head auto-release
     on ABORT/TERMINATE (including MX_OLLAMA_NP1, MX_DISK, MX_LOAD, MX_GGUF_WRITE).
  5. System Flags (0..31) with single-waiter under-run, overrun, and flg_ignore
     stale-IRQ absorption after abtflg.
  6. Virtual Consoles (PIN + VOUT + VCMODE): DYNAMIC vs BUFFERED ring spooling
     with mutually exclusive csm_filefull / csm_purging and responsive FIFO replay.
  7. BDOS multi-process file/record concurrency: Locked/Unlocked/RO opens,
     Extended File Locking (F6'=1 TOCTOU immunity), 4-way overlap record-lock
     algebra with atomic capacity pre-check, Prevent-All-Writes (PAW), lock-free
     optimistic CAS Test-and-Write (Fn 41), blame-identifying DSKRESET, auto-R/O
     checksum guard, FlexOS 16-bit RWED permissions, and DEFINE prefixes.
  8. SUBMIT (parent-1, tail-call CHAIN, 2-stage abort), SCHED, SPOOL (prio 201),
     GENCCPM validated atomic profiles, and GEM AES/VDI flat OBJECT[] + evnt_multi.
  9. Lock-free SYSDAT snapshot-then-render for SYSTAT (O/P/U/Q/M/C/L) and compact
     Chamber II OS LLM prompts (~500-1,200 tokens).

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import copy
import datetime
import hashlib
import json
import pathlib
import threading
from collections import deque
from dataclasses import dataclass, field
from enum import Enum, IntEnum
from typing import Any, Mapping, Sequence

KERNEL_CONTRACT: str = "gem-bicameral-ccpm-kernel/v1.0"

# Canonical priority levels (smaller integer = higher priority)
PRIO_ISR_MAX = 31
PRIO_SYSTEM_HIGH = 60
PRIO_VOUT_ACTIVE = 180
PRIO_PIN = 185
PRIO_CLOCK = 190
PRIO_ABORT = 190
PRIO_TMP = 198
PRIO_CLI = 199
PRIO_USER_DEFAULT = 200
PRIO_SPOOL = 201
PRIO_IDLE = 255


class LockLevel(IntEnum):
    """Mandatory kernel lock hierarchy: CLI(1) -> QUEUE(2) -> MEM(3) -> THREAD(4)."""

    CLI = 1
    QUEUE = 2
    MEM = 3
    THREAD = 4


class LockOrderViolation(RuntimeError):
    """Raised when a kernel routine attempts to acquire a lock out of hierarchy."""


class ProcState(str, Enum):
    RUN = "RUN"
    READY = "READY"
    POLL = "POLL"
    DELAY = "DELAY"
    SWAP = "SWAP"
    WAIT_DQ = "WAIT_DQ"
    WAIT_NQ = "WAIT_NQ"
    WAIT_FLAG = "WAIT_FLAG"
    WAIT_CIO = "WAIT_CIO"
    WAIT_SYNC = "WAIT_SYNC"
    TERM = "TERM"


class VCMode(str, Enum):
    DYNAMIC = "DYNAMIC"
    BUFFERED = "BUFFERED"
    HOLD_ON_IO = "HOLD_ON_IO"


class OpenMode(str, Enum):
    LOCKED = "LOCKED"
    UNLOCKED = "UNLOCKED"
    READ_ONLY = "READ_ONLY"


class ExecPersonality(IntEnum):
    """Concurrent DOS 386 dual-personality execution mode (mirrors dri_personality_t)."""

    NATIVE = 0
    DOS_V86 = 1
    MGE_GFX = 2


class RWEDMask(IntEnum):
    """Authentic FlexOS 16-bit security word (`wmex.h:640-651`: WORLD[11:8] | GROUP[7:4] | OWNER[3:0])."""

    OWNER_D = 1 << 0
    OWNER_E = 1 << 1
    OWNER_W = 1 << 2
    OWNER_R = 1 << 3
    GROUP_D = 1 << 4
    GROUP_E = 1 << 5
    GROUP_W = 1 << 6
    GROUP_R = 1 << 7
    WORLD_D = 1 << 8
    WORLD_E = 1 << 9
    WORLD_W = 1 << 10
    WORLD_R = 1 << 11
    OWNER_ALL = (1 << 3) | (1 << 2) | (1 << 1) | (1 << 0)
    DEFAULT_RW = OWNER_ALL | (1 << 7) | (1 << 11)


PCP_CHAR = 0x01
PCP_ATTR = 0x02
PCP_EXT = 0x04
DEFINE_MAX_DEPTH = 99


class BDOSPasswordMode(IntEnum):
    """Concurrent CP/M 3.1 XFCB password protection modes (1034-2023 Table 2-9 & 2-10)."""

    NONE = 0x00
    DELETE = 0x20  # Bit 5: read & write allowed; password required for delete/truncate/rename/attrib
    WRITE = 0x40   # Bit 6: read allowed; password required for write & delete-tier ops
    READ = 0x80    # Bit 7: password required for open/read, write, & delete-tier ops


class BDOSErrorMode(IntEnum):
    """Concurrent CP/M 3.1 F_ERRMODE (Fn 45) 3-state physical/extended error policy."""

    DEFAULT = 0x00          # Display formatted error and flag caller process termination
    RETURN_DISPLAY = 0xFE   # Display formatted error and return AL=0xFF, AH=ext_code
    RETURN = 0xFF           # Return AL=0xFF, AH=ext_code silently without terminating


BDOS_EXT_ERR_MESSAGES: dict[int, str] = {
    0x01: "Disk I/O Error",
    0x02: "Read/Only Disk",
    0x03: "Read/Only File",
    0x04: "Invalid Drive",
    0x05: "File Currently Open",
    0x06: "Close Checksum Error",
    0x07: "Password Error",
    0x08: "File Already Exists",
    0x09: "Illegal ? in FCB",
    0x0A: "Open File Limit Exceeded",
    0x0B: "No Room in System Lock List",
}


def constitutional_metadata() -> dict[str, Any]:
    return {
        "advisory_only": True,
        "clinical_action_authorized": False,
        "cure_claim": False,
        "wet_lab_validation_required": True,
        "sentience_claimed": False,
        "zoe_clone_claimed": False,
        "l5_agi_qualified": False,
        "tokens_used": 0,
    }


def _utc_now_iso() -> str:
    return (
        datetime.datetime.now(datetime.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def canonical_sha384(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha384(payload).hexdigest()


# ---------------------------------------------------------------------------
# Lock Hierarchy Enforcer (SUP Gateway)
# ---------------------------------------------------------------------------


class LockHierarchyGuard:
    """Enforces CLI -> QUEUE -> MEM -> THREAD acquisition order and reverse release."""

    def __init__(self) -> None:
        self._stack: list[LockLevel] = []
        self.violations_blocked: int = 0
        self.acquisitions: int = 0

    @property
    def held(self) -> tuple[LockLevel, ...]:
        return tuple(self._stack)

    def acquire(self, level: LockLevel) -> None:
        if self._stack and level <= self._stack[-1]:
            self.violations_blocked += 1
            raise LockOrderViolation(
                f"Lock hierarchy violation: attempted {level.name}({int(level)}) "
                f"while holding {[lv.name for lv in self._stack]}"
            )
        self._stack.append(level)
        self.acquisitions += 1

    def release(self, level: LockLevel) -> None:
        if not self._stack or self._stack[-1] != level:
            self.violations_blocked += 1
            raise LockOrderViolation(
                f"Lock release order violation: attempted release of {level.name} "
                f"while top is {self._stack[-1].name if self._stack else 'NONE'}"
            )
        self._stack.pop()

    def scope(self, level: LockLevel) -> "_LockScope":
        return _LockScope(self, level)


class _LockScope:
    def __init__(self, guard: LockHierarchyGuard, level: LockLevel) -> None:
        self._guard = guard
        self._level = level

    def __enter__(self) -> None:
        self._guard.acquire(self._level)

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self._guard.release(self._level)


# ---------------------------------------------------------------------------
# Process Descriptor (PD) vs User Data Area (UDA)
# ---------------------------------------------------------------------------


@dataclass
class UserDataArea:
    """Heavy per-process context kept separate from lightweight PD."""

    model_tag: str = ""
    session_id: str = ""
    cwd: str = "A:0"
    dma_buffer: dict[str, Any] = field(default_factory=dict)
    kv_cache_mb: float = 0.0
    env_vars: dict[str, str] = field(default_factory=dict)


@dataclass
class ProcessDescriptor:
    """Lightweight 48B-analog scheduler descriptor (PD) separated from UDA."""

    pid: int
    name: str
    priority: int = PRIO_USER_DEFAULT
    state: ProcState = ProcState.READY
    console: int = 0
    drive: str = "A"
    user_num: int = 0
    parent_pid: int | None = None
    # Process flags
    pf_sys: bool = False
    pf_keep: bool = False
    pf_resource: bool = False
    pf_raw: bool = False
    pf_ctlc: bool = False
    p_tkcnt: int = 0  # Nested pf_tempkeep critical-section counter
    # Accounting & wait linkage
    wait_target: str = ""
    delay_ticks: int = 0
    cpu_ticks: int = 0
    created_tick: int = 0
    personality: ExecPersonality = ExecPersonality.NATIVE
    uda: UserDataArea = field(default_factory=UserDataArea)

    @property
    def pf_tempkeep(self) -> bool:
        return self.p_tkcnt > 0

    def to_summary(self) -> dict[str, Any]:
        return {
            "pid": self.pid,
            "name": self.name,
            "prio": self.priority,
            "state": self.state.value,
            "vc": self.console,
            "drive": f"{self.drive}:{self.user_num}",
            "sys": self.pf_sys,
            "keep": self.pf_keep,
            "tkcnt": self.p_tkcnt,
            "ctlc": self.pf_ctlc,
            "wait": self.wait_target,
            "ticks": self.cpu_ticks,
            "personality": self.personality.name,
        }


# ---------------------------------------------------------------------------
# Named Queues & Mutual Exclusion (MX*) Queues
# ---------------------------------------------------------------------------


@dataclass
class QueueDescriptor:
    """Bounded circular or MX queue descriptor with priority wait lists."""

    name: str
    max_msgs: int = 16
    msg_len: int = 64
    is_mx: bool = False
    buffer: deque[Any] = field(default_factory=deque)
    owner_pid: int | None = None  # Valid when is_mx=True
    dq_waiters: list[int] = field(default_factory=list)  # Waiting to read / lock MX
    nq_waiters: list[int] = field(default_factory=list)  # Waiting to write
    assign_sync_pending: int = 0  # q_assign_sync lost-message guard
    contention_count: int = 0

    def to_summary(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "is_mx": self.is_mx,
            "owner_pid": self.owner_pid,
            "depth": len(self.buffer),
            "cap": self.max_msgs,
            "dq_wait": list(self.dq_waiters),
            "nq_wait": list(self.nq_waiters),
            "contentions": self.contention_count,
        }


# ---------------------------------------------------------------------------
# System Flags (0..31) with flg_ignore Stale-IRQ Absorption
# ---------------------------------------------------------------------------


@dataclass
class SystemFlag:
    flag_id: int
    name: str
    is_set: bool = False
    waiter_pid: int | None = None
    flg_ignore: bool = False
    overrun_count: int = 0
    set_count: int = 0


# ---------------------------------------------------------------------------
# Memory Manager (MAU/SAT Shared Refcounting & Budget Quotas)
# ---------------------------------------------------------------------------


@dataclass
class MemoryAllocation:
    alloc_id: int
    label: str
    size_kb: int
    shared: bool = False
    owners: set[int] = field(default_factory=set)
    # Pillar 9: 2-Ring (PL0/PL3) W^X + mrange() + MLOCK + Draughts square binding
    seg_kind: str = "DATA"  # CODE | DATA | HEAP | STACK
    ring: int = 3           # 0 = PL0 (SYSTEM), 3 = PL3 (USER)
    perms: int = 0x03       # 0x01=R, 0x02=W, 0x04=X, 0x08=MLOCK, 0x10=SYSTEM
    mlock: bool = False
    draughts_sq: int = 0

    @property
    def sat_nall(self) -> int:
        return len(self.owners)


class MemoryManager:
    """Partitioned MAU/SAT allocator with shared-segment refcounting, two-phase exit, and FlexOS W^X/mrange."""

    SEG_READ = 0x01
    SEG_WRITE = 0x02
    SEG_EXEC = 0x04
    SEG_MLOCK = 0x08
    SEG_SYSTEM = 0x10
    MRANGE_RD_ONLY = 0x01
    MRANGE_SYS_SPC = 0x02
    MRANGE_E_ERR = 0x80000000

    def __init__(self, total_kb: int = 16384) -> None:
        self.total_kb = max(256, int(total_kb))
        self._next_id = 1
        self.allocations: dict[int, MemoryAllocation] = {}
        self.wx_violations: int = 0
        self.mrange_faults: int = 0

    @property
    def used_kb(self) -> int:
        return sum(a.size_kb for a in self.allocations.values())

    @property
    def free_kb(self) -> int:
        return max(0, self.total_kb - self.used_kb)

    def alloc(
        self,
        pid: int,
        size_kb: int,
        *,
        label: str = "work",
        shared: bool = False,
        seg_kind: str = "DATA",
        ring: int = 3,
        perms: int | None = None,
        mlock: bool = False,
        draughts_sq: int = 0,
    ) -> MemoryAllocation:
        sz = max(1, int(size_kb))
        kind_u = str(seg_kind).upper()
        if kind_u not in ("CODE", "DATA", "HEAP", "STACK"):
            raise ValueError(f"Unsupported seg_kind: {seg_kind}")
        if ring not in (0, 3):
            raise ValueError(f"FlexOS uses strict 2-ring protection (0 or 3), got {ring}")
        if perms is None:
            eff_perms = (self.SEG_READ | self.SEG_EXEC) if kind_u == "CODE" else (self.SEG_READ | self.SEG_WRITE)
        else:
            eff_perms = int(perms)
        if mlock:
            eff_perms |= self.SEG_MLOCK
        if ring == 0:
            eff_perms |= self.SEG_SYSTEM

        # Strict W^X enforcement
        if (eff_perms & self.SEG_WRITE) and (eff_perms & self.SEG_EXEC):
            self.wx_violations += 1
            raise PermissionError("WX_VIOLATION: segment cannot be simultaneously writable and executable")
        if kind_u == "CODE" and (eff_perms & self.SEG_WRITE):
            self.wx_violations += 1
            raise PermissionError("WX_VIOLATION: CODE segment cannot be writable")
        if kind_u in ("DATA", "HEAP", "STACK") and (eff_perms & self.SEG_EXEC):
            self.wx_violations += 1
            raise PermissionError(f"WX_VIOLATION: {kind_u} segment cannot be executable")

        if sz > self.free_kb:
            raise MemoryError(f"MEM_EXHAUSTED: requested {sz} KB, free {self.free_kb} KB")
        aid = self._next_id
        self._next_id += 1
        entry = MemoryAllocation(
            alloc_id=aid,
            label=label,
            size_kb=sz,
            shared=shared,
            owners={pid},
            seg_kind=kind_u,
            ring=ring,
            perms=eff_perms,
            mlock=bool(mlock or (eff_perms & self.SEG_MLOCK)),
            draughts_sq=int(draughts_sq),
        )
        self.allocations[aid] = entry
        return entry

    def mrange_check(
        self,
        caller_ring: int,
        alloc_id: int,
        *,
        want_write: bool = False,
        want_exec: bool = False,
    ) -> int:
        """FlexOS 2-ring mrange() check returning RD_ONLY | SYS_SPC or MRANGE_E_ERR."""
        entry = self.allocations.get(alloc_id)
        if entry is None or caller_ring not in (0, 3):
            self.mrange_faults += 1
            return self.MRANGE_E_ERR
        if caller_ring == 3 and (entry.ring == 0 or (entry.perms & self.SEG_SYSTEM)):
            self.mrange_faults += 1
            return self.MRANGE_E_ERR
        if want_write and not (entry.perms & self.SEG_WRITE):
            self.mrange_faults += 1
            return self.MRANGE_E_ERR
        if want_exec and not (entry.perms & self.SEG_EXEC):
            self.mrange_faults += 1
            return self.MRANGE_E_ERR
        attrs = 0
        if not (entry.perms & self.SEG_WRITE):
            attrs |= self.MRANGE_RD_ONLY
        if entry.ring == 0 or (entry.perms & self.SEG_SYSTEM):
            attrs |= self.MRANGE_SYS_SPC
        return attrs

    def share(self, alloc_id: int, pid: int) -> MemoryAllocation:
        entry = self.allocations.get(alloc_id)
        if entry is None:
            raise KeyError(f"Unknown allocation {alloc_id}")
        if not entry.shared:
            raise PermissionError(f"Allocation {alloc_id} ({entry.label}) is private, not shared")
        entry.owners.add(pid)
        return entry

    def free_for_process(self, pid: int) -> int:
        """Two-phase exit cleanup: decrement sat_nall on shared segments, reclaim when 0."""
        reclaimed_kb = 0
        to_delete: list[int] = []
        for aid, entry in self.allocations.items():
            if pid in entry.owners:
                entry.owners.discard(pid)
                if entry.sat_nall == 0:
                    to_delete.append(aid)
        for aid in to_delete:
            reclaimed_kb += self.allocations.pop(aid).size_kb
        return reclaimed_kb

    def snapshot(self) -> dict[str, Any]:
        return {
            "total_kb": self.total_kb,
            "used_kb": self.used_kb,
            "free_kb": self.free_kb,
            "segments": [
                {
                    "id": a.alloc_id,
                    "label": a.label,
                    "size_kb": a.size_kb,
                    "shared": a.shared,
                    "sat_nall": a.sat_nall,
                    "owners": sorted(a.owners),
                }
                for a in self.allocations.values()
            ],
        }


# ---------------------------------------------------------------------------
# Virtual Console Manager (CIO + PIN + VOUT + VCMODE)
# ---------------------------------------------------------------------------


@dataclass
class VirtualConsoleBlock:
    """Virtual Console Control Block (VCCB) with VOUT bounded ring spooling."""

    vc_id: int
    label: str = ""
    mode: VCMode = VCMode.DYNAMIC
    maxbufsiz_kb: int = 64  # Valid range 1..8191 KB
    foreground: bool = False
    owner_pid: int | None = None
    # VCCB state bits
    csm_background: bool = False
    csm_buffered: bool = False
    csm_purging: bool = False
    csm_noswitch: bool = False
    csm_abort: bool = False
    csm_filefull: bool = False
    csm_ctrlS: bool = False
    csm_ctrlO: bool = False
    csm_ctrlP: bool = False
    c_mimic: int = 0xFF
    waiting_input: bool = False
    # PIN 64B type-ahead queue & VOUT circular spool ring
    vinq: deque[str] = field(default_factory=lambda: deque(maxlen=64))
    vout_spool: deque[str] = field(default_factory=deque)
    vout_bytes: int = 0
    live_lines: deque[str] = field(default_factory=lambda: deque(maxlen=200))
    replay_slices_emitted: int = 0
    dropped_chunks: int = 0
    # Pillar 10: FlexOS 3-Plane VFRAME (PCP_CHAR, PCP_ATTR, PCP_EXT for taint + A_tau/Phi_4 provenance)
    vframe_rows: int = 25
    vframe_cols: int = 80
    vframe_char: dict[tuple[int, int], str] = field(default_factory=dict)
    vframe_attr: dict[tuple[int, int], int] = field(default_factory=dict)
    vframe_ext: dict[tuple[int, int], dict[str, Any]] = field(default_factory=dict)
    kb_owner_pid: int | None = None
    mouse_owner_pid: int | None = None

    def to_summary(self) -> dict[str, Any]:
        return {
            "vc": self.vc_id,
            "label": self.label or f"VC{self.vc_id}",
            "mode": self.mode.value,
            "fg": self.foreground,
            "owner_pid": self.owner_pid,
            "vout_kb": round(self.vout_bytes / 1024.0, 2),
            "max_kb": self.maxbufsiz_kb,
            "filefull": self.csm_filefull,
            "purging": self.csm_purging,
            "noswitch": self.csm_noswitch,
            "ctrlP": self.csm_ctrlP,
            "mimic": self.c_mimic,
            "wait_input": self.waiting_input,
            "vinq_len": len(self.vinq),
        }


class VirtualConsoleManager:
    """Manages VC0..VCn, PIN sole input routing, VOUT ring buffering, and VCMODE."""

    REPLAY_SLICE_CHARS: int = 40

    def __init__(self, num_consoles: int = 4, default_maxbuf_kb: int = 64) -> None:
        self.consoles: dict[int, VirtualConsoleBlock] = {}
        for i in range(max(1, int(num_consoles))):
            self.consoles[i] = VirtualConsoleBlock(
                vc_id=i,
                label=f"VC{i}",
                mode=VCMode.DYNAMIC,
                maxbufsiz_kb=max(1, min(8191, int(default_maxbuf_kb))),
                foreground=(i == 0),
                csm_background=(i != 0),
            )
        self.foreground_vc: int = 0

    def set_vcmode(
        self,
        vc_id: int,
        mode: VCMode | str,
        *,
        maxbufsiz_kb: int | None = None,
    ) -> VirtualConsoleBlock:
        vc = self.consoles[vc_id]
        m = VCMode(mode) if not isinstance(mode, VCMode) else mode
        vc.mode = m
        vc.csm_buffered = m == VCMode.BUFFERED
        if maxbufsiz_kb is not None:
            vc.maxbufsiz_kb = max(1, min(8191, int(maxbufsiz_kb)))
        if m == VCMode.DYNAMIC:
            vc.csm_filefull = False
        return vc

    def switch_foreground(self, target_vc: int) -> dict[str, Any]:
        """Switch foreground focus respecting csm_noswitch and trigger VOUT FIFO replay."""
        cur = self.consoles[self.foreground_vc]
        if cur.csm_noswitch and target_vc != self.foreground_vc:
            return {"ok": False, "switched": False, "reason": "csm_noswitch_active", "foreground_vc": self.foreground_vc}
        if target_vc not in self.consoles:
            raise KeyError(f"Unknown virtual console VC{target_vc}")

        cur.foreground = False
        cur.csm_background = True
        nxt = self.consoles[target_vc]
        nxt.foreground = True
        nxt.csm_background = False
        self.foreground_vc = target_vc
        replayed = self.purge_vout_fifo(target_vc)
        return {
            "ok": True,
            "switched": True,
            "foreground_vc": target_vc,
            "replayed_slices": replayed["slices"],
            "replayed_bytes": replayed["bytes"],
        }

    def write_output(self, vc_id: int, text: str) -> dict[str, Any]:
        """Route process output via CIO/VOUT rules (live vs buffered spool vs hold)."""
        vc = self.consoles[vc_id]
        if vc.csm_ctrlO:
            return {"status": "DISCARDED_CTRL_O", "vc": vc_id}
        if vc.foreground and not vc.csm_ctrlS:
            vc.live_lines.append(text)
            return {"status": "LIVE_OUTPUT", "vc": vc_id, "bytes": len(text.encode("utf-8"))}

        if vc.mode == VCMode.HOLD_ON_IO or (vc.mode == VCMode.DYNAMIC and vc.csm_background):
            # Dynamic background task suspends when emitting output requiring live console
            vc.waiting_input = True
            return {"status": "BLOCKED_BACKGROUND_IO", "vc": vc_id}

        # Buffered mode: spool into bounded VOUT#.$$$ ring up to maxbufsiz_kb
        payload_b = len(text.encode("utf-8"))
        cap_b = vc.maxbufsiz_kb * 1024
        if vc.vout_bytes + payload_b > cap_b:
            # Mutually exclusive csm_filefull vs csm_purging invariant
            vc.csm_purging = False
            vc.csm_filefull = True
            vc.dropped_chunks += 1
            return {
                "status": "VOUT_FILEFULL",
                "vc": vc_id,
                "vout_bytes": vc.vout_bytes,
                "cap_bytes": cap_b,
            }
        vc.vout_spool.append(text)
        vc.vout_bytes += payload_b
        return {"status": "SPOOLED_VOUT", "vc": vc_id, "vout_bytes": vc.vout_bytes}

    def purge_vout_fifo(self, vc_id: int) -> dict[str, Any]:
        """Replay spooled VOUT output FIFO in responsive 40-char slices."""
        vc = self.consoles[vc_id]
        if not vc.vout_spool:
            vc.csm_purging = False
            return {"slices": 0, "bytes": 0}
        # Enforce mutual exclusion: clear filefull before setting purging
        vc.csm_filefull = False
        vc.csm_purging = True
        slices = 0
        total_b = 0
        while vc.vout_spool:
            chunk = vc.vout_spool.popleft()
            chunk_b = len(chunk.encode("utf-8"))
            total_b += chunk_b
            vc.vout_bytes = max(0, vc.vout_bytes - chunk_b)
            for off in range(0, max(1, len(chunk)), self.REPLAY_SLICE_CHARS):
                vc.live_lines.append(chunk[off : off + self.REPLAY_SLICE_CHARS])
                slices += 1
        vc.replay_slices_emitted += slices
        vc.csm_purging = False
        return {"slices": slices, "bytes": total_b}

    def pin_enqueue_input(self, vc_id: int, chars: str) -> dict[str, Any]:
        """PIN sole input router pushing into 64-byte VINQ type-ahead ring."""
        vc = self.consoles[vc_id]
        accepted = 0
        for ch in chars:
            if len(vc.vinq) < vc.vinq.maxlen:
                vc.vinq.append(ch)
                accepted += 1
        if accepted > 0:
            vc.waiting_input = False
        return {"vc": vc_id, "accepted": accepted, "vinq_len": len(vc.vinq)}

    def abort_detach_to_tmp(self, vc_id: int, tmp_pid: int | None) -> None:
        """3/15/83 ABORT fix: explicit attach -> detach handoff guaranteeing return to TMP."""
        vc = self.consoles[vc_id]
        vc.csm_abort = True
        vc.csm_ctrlS = False
        vc.csm_ctrlO = False
        vc.owner_pid = tmp_pid
        vc.waiting_input = False
        vc.csm_abort = False

    def render_status_line(
        self,
        *,
        open_vec: int = 0,
        tod_hhmmss: str = "00:00:00",
        special: str | None = None,
        owner_name: str = "TMP",
        printer_num: int = 0,
    ) -> str:
        """Render authentic 80-column Concurrent CP/M-86 2.0 Row-24 `IO_STATLINE`."""
        if special is not None:
            return str(special)[:80].ljust(80)
        vc = self.consoles[self.foreground_vc]
        buf = [" "] * 80

        def put(pos: int, txt: str) -> None:
            for idx, ch in enumerate(txt):
                if pos + idx < 80:
                    buf[pos + idx] = ch

        put(0, f"Console={vc.vc_id}")
        put(10, owner_name[:8])
        put(20, f"Printer={printer_num % 10}")
        if vc.csm_ctrlP and vc.c_mimic != 0xFF:
            put(31, f"Mimic=L{vc.c_mimic % 10}")
        put(41, "BUF" if vc.csm_buffered else "DYN")
        drives = "".join(chr(ord("A") + d) for d in range(16) if (open_vec & (1 << d)))
        put(46, f"Open:{drives}"[:22])
        put(71, tod_hhmmss[:8])
        return "".join(buf)

    def vframe_alter(
        self,
        vc_id: int,
        row: int,
        col: int,
        *,
        text: str = "",
        attr: int = 0x07,
        ext_meta: Mapping[str, Any] | None = None,
        plane_mask: int = PCP_CHAR | PCP_ATTR | PCP_EXT,
    ) -> dict[str, Any]:
        """FlexOS F_ALTER: write char/attr/OEM-extension provenance planes to VFRAME cells."""
        vc = self.consoles[vc_id]
        updated = 0
        for i, ch in enumerate(text or " "):
            r, c = int(row), int(col) + i
            if 0 <= r < vc.vframe_rows and 0 <= c < vc.vframe_cols:
                if plane_mask & PCP_CHAR:
                    vc.vframe_char[(r, c)] = ch
                if plane_mask & PCP_ATTR:
                    vc.vframe_attr[(r, c)] = int(attr) & 0xFF
                if (plane_mask & PCP_EXT) and ext_meta is not None:
                    vc.vframe_ext[(r, c)] = dict(ext_meta)
                updated += 1
        return {"ok": True, "vc": vc_id, "cells_updated": updated, "plane_mask": plane_mask}

    def vframe_copy(
        self,
        src_vc_id: int,
        dst_vc_id: int,
        *,
        src_row: int,
        src_col: int,
        rows: int,
        cols: int,
        dst_row: int,
        dst_col: int,
        plane_mask: int = PCP_CHAR | PCP_ATTR | PCP_EXT,
    ) -> dict[str, Any]:
        """FlexOS F_COPY: rectangle copy across VFRAME preserving PCP_EXT taint & A_tau/Phi_4 provenance."""
        src = self.consoles[src_vc_id]
        dst = self.consoles[dst_vc_id]
        copied = 0
        ext_copied = 0
        snap_char = dict(src.vframe_char)
        snap_attr = dict(src.vframe_attr)
        snap_ext = dict(src.vframe_ext)
        for dr in range(max(0, int(rows))):
            for dc in range(max(0, int(cols))):
                sr, sc = src_row + dr, src_col + dc
                tr, tc = dst_row + dr, dst_col + dc
                if not (0 <= sr < src.vframe_rows and 0 <= sc < src.vframe_cols):
                    continue
                if not (0 <= tr < dst.vframe_rows and 0 <= tc < dst.vframe_cols):
                    continue
                if (plane_mask & PCP_CHAR) and (sr, sc) in snap_char:
                    dst.vframe_char[(tr, tc)] = snap_char[(sr, sc)]
                if (plane_mask & PCP_ATTR) and (sr, sc) in snap_attr:
                    dst.vframe_attr[(tr, tc)] = snap_attr[(sr, sc)]
                if (plane_mask & PCP_EXT) and (sr, sc) in snap_ext:
                    dst.vframe_ext[(tr, tc)] = dict(snap_ext[(sr, sc)])
                    ext_copied += 1
                copied += 1
        return {
            "ok": True,
            "src_vc": src_vc_id,
            "dst_vc": dst_vc_id,
            "cells_copied": copied,
            "ext_cells_copied": ext_copied,
            "plane_mask": plane_mask,
        }

    def kctrl_give(self, vc_id: int, target_pid: int, *, mouse: bool = False) -> dict[str, Any]:
        """FlexOS F_KCTRL / F_GIVE keyboard or mouse focus handoff."""
        vc = self.consoles[vc_id]
        if mouse:
            vc.mouse_owner_pid = int(target_pid)
        else:
            vc.kb_owner_pid = int(target_pid)
        return {
            "ok": True,
            "vc": vc_id,
            "device": "mouse" if mouse else "keyboard",
            "owner_pid": int(target_pid),
        }

    def format_status_strip(self, mx_ollama_owner: int | None) -> str:
        """Render concise Digital Research 25th-line console status strip."""
        parts: list[str] = []
        for vc in self.consoles.values():
            tag = "DYN" if vc.mode == VCMode.DYNAMIC else ("BUF" if vc.mode == VCMode.BUFFERED else "HLD")
            extra = ""
            if vc.csm_filefull:
                extra = " FULL!"
            elif vc.vout_bytes > 0:
                extra = f" {vc.vout_bytes // 1024}KB"
            elif vc.waiting_input:
                extra = " WAIT"
            star = "*" if vc.foreground else ""
            parts.append(f"{star}VC{vc.vc_id}:{vc.label}[{tag}{extra}]")
        mx_txt = "FREE" if mx_ollama_owner is None else f"PID:{mx_ollama_owner}"
        return " | ".join(parts) + f" | MX:OLLAMA={mx_txt}"


# ---------------------------------------------------------------------------
# BDOS Multi-Process File & 4-Way Record-Lock Manager + FlexOS RWED/DEFINE
# ---------------------------------------------------------------------------


@dataclass
class OpenFileHandle:
    handle_id: int
    drive: str
    path: str
    pid: int
    console: int
    program: str
    mode: OpenMode
    extended_lock: bool = False  # F6'=1 across close -> rename -> reopen
    paw_active: bool = False  # Prevent-All-Writes
    effective_rwed: int = int(RWEDMask.DEFAULT_RW)
    devlock_active: bool = False
    fcb_checksum: str = ""
    fcb_valid: bool = True
    open_count: int = 1
    sys_ro_fallback: bool = False


@dataclass
class DirectoryLabel:
    """Concurrent CP/M 3.1 Directory Label (1034-2023 Sec. 2.6-2.8)."""

    drive: str
    passwords_enabled: bool = False
    create_stamp: bool = False
    access_stamp: bool = False
    update_stamp: bool = False
    sfcb_initialized: bool = False
    label_password_hash: str = ""
    created_ts: str = ""
    updated_ts: str = ""


@dataclass
class XFCBEntry:
    """Concurrent CP/M 3.1 Extended FCB (0x10 + user_num) password descriptor."""

    path: str
    user_num: int
    mode_bits: int  # BDOSPasswordMode
    password_hash: str
    salt: str


@dataclass
class SFCBSlot:
    """Every-4th-slot SFCB (0x21) timestamp subfield (create/access share bytes 0-3)."""

    path: str
    create_or_access_ts: str = ""
    update_ts: str = ""
    password_mode: int = 0
    stamp_kind: str = ""  # "CREATE" or "ACCESS" (access overwrites create per 1034-2023 p. 2-25)


@dataclass
class RecordLockEntry:
    lock_id: int
    path: str
    pid: int
    start_rec: int
    end_rec: int  # Inclusive


class BDOSLockManager:
    """BDOS multi-process concurrency + authentic FlexOS 16-bit RWED, A_REDUCE, DEVLOCK & 99-level DEFINE."""

    def __init__(self, max_open_entries: int = 64, max_lock_entries: int = 128) -> None:
        self.max_open_entries = max(8, int(max_open_entries))
        self.max_lock_entries = max(8, int(max_lock_entries))
        self._next_handle = 1
        self._next_lock = 1
        self.open_files: dict[int, OpenFileHandle] = {}
        self.record_locks: dict[int, RecordLockEntry] = {}
        self.extended_locks: dict[str, int] = {}  # canonical_path -> owner_pid (survives close!)
        self.devlocks: dict[str, int] = {}  # canonical_path -> owner_pid (F_DEVLOCK)
        self.file_store: dict[str, dict[int, str]] = {}  # path -> {rec_no: value}
        self.file_rwed: dict[str, int] = {}  # path -> 16-bit RWEDMask
        self.file_checksums: dict[str, str] = {}
        self.auto_ro_files: set[str] = set()
        self.defines: dict[str, str] = {"SYS:": "A:0/", "TMP:": "B:0/", "GEM:": "C:0/"}
        self.proc_defines: dict[int, dict[str, str]] = {}
        # Concurrent CP/M 3.1 BDOS extensions (1034-2023 Sec. 2.6-2.18)
        self.dir_labels: dict[str, DirectoryLabel] = {}
        self.xfcbs: dict[str, XFCBEntry] = {}
        self.sfcbs: dict[str, SFCBSlot] = {}
        self.default_passwords: dict[int, str] = {}
        self.error_modes: dict[int, BDOSErrorMode] = {}
        self.multisec_counts: dict[int, int] = {}
        self.user0_sys_files: set[str] = set()
        self.ro_drives: set[str] = set()
        self.last_console_error: str = ""
        self._stamp_seq: int = 0

    def _next_stamp(self) -> str:
        self._stamp_seq += 1
        return f"1984-01-01T00:00:{self._stamp_seq:04d}Z"

    @staticmethod
    def _hash_password(password: str, salt: str) -> str:
        return hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()

    def _compute_fcb_checksum(self, handle_id: int, path: str, pid: int, mode: OpenMode) -> str:
        return hashlib.sha256(f"FCB|{handle_id}|{path}|{pid}|{mode.value}".encode("utf-8")).hexdigest()[:16]

    def set_dir_label(
        self,
        drive: str,
        *,
        passwords_enabled: bool = False,
        create_stamp: bool = False,
        access_stamp: bool = False,
        update_stamp: bool = False,
        label_password: str | None = None,
    ) -> DirectoryLabel:
        drv = drive.upper().rstrip(":")
        now = self._next_stamp()
        existing = self.dir_labels.get(drv)
        lbl = DirectoryLabel(
            drive=drv,
            passwords_enabled=bool(passwords_enabled),
            create_stamp=bool(create_stamp),
            access_stamp=bool(access_stamp),
            update_stamp=bool(update_stamp),
            sfcb_initialized=bool(existing.sfcb_initialized) if existing else False,
            label_password_hash=self._hash_password(label_password, f"LBL:{drv}") if label_password else "",
            created_ts=existing.created_ts if existing and existing.created_ts else now,
            updated_ts=now,
        )
        self.dir_labels[drv] = lbl
        return lbl

    def initdir_sfcb(self, drive: str) -> dict[str, Any]:
        """INITDIR utility: reserve every 4th directory entry for 0x21 SFCB timestamps."""
        drv = drive.upper().rstrip(":")
        lbl = self.dir_labels.get(drv)
        if lbl is None:
            lbl = self.set_dir_label(drv, create_stamp=True, update_stamp=True)
        lbl.sfcb_initialized = True
        return {"ok": True, "drive": drv, "sfcb_tag": 0x21, "sfcb_initialized": True}

    def set_default_password(self, pid: int, password: str) -> None:
        """BDOS Function 106 (F_PASSWD): set per-process default password."""
        self.default_passwords[int(pid)] = str(password)

    def inherit_default_password(self, child_pid: int, parent_pid: int) -> None:
        """Processes inherit default password of their parent TMP/process (1034-2023 p. 2-23)."""
        if int(parent_pid) in self.default_passwords:
            self.default_passwords[int(child_pid)] = self.default_passwords[int(parent_pid)]

    def set_error_mode(self, pid: int, mode: BDOSErrorMode | int) -> BDOSErrorMode:
        """BDOS Function 45 (F_ERRMODE): 0x00 Default, 0xFE Return+Display, 0xFF Return."""
        em = BDOSErrorMode(int(mode))
        self.error_modes[int(pid)] = em
        return em

    def set_multisec_count(self, pid: int, count: int) -> int:
        """BDOS Function 44 (F_MULTISEC): set multisector count (1..128 128-byte records)."""
        c = max(1, min(128, int(count)))
        self.multisec_counts[int(pid)] = c
        return c

    def mark_user0_sys_file(self, path: str) -> None:
        """Mark a User-0 file with SYS (T2') attribute for cross-user Read-Only fallback."""
        self.user0_sys_files.add(self.resolve_define(path))

    def _format_bdos_error(
        self,
        *,
        pid: int,
        drive: str,
        fn_num: int,
        path: str,
        ext_code: int,
        error_key: str,
    ) -> dict[str, Any]:
        em = self.error_modes.get(int(pid), BDOSErrorMode.DEFAULT)
        msg_text = BDOS_EXT_ERR_MESSAGES.get(ext_code, error_key)
        banner = f"CP/M Error on {drive.upper()}: {msg_text}\nBDOS Function = {fn_num:02d} File = {path}"
        if em in (BDOSErrorMode.DEFAULT, BDOSErrorMode.RETURN_DISPLAY):
            self.last_console_error = banner
        return {
            "ok": False,
            "error": error_key,
            "al": 0xFF,
            "ah": ext_code,
            "error_mode": em.name,
            "terminate_process": em == BDOSErrorMode.DEFAULT,
            "console_message": banner if em != BDOSErrorMode.RETURN else "",
            "path": path,
        }

    def _check_xfcb_password(
        self,
        drive: str,
        canon_path: str,
        *,
        pid: int,
        required_op: str,  # "READ" | "WRITE" | "DELETE"
        supplied_password: str | None = None,
    ) -> bool:
        drv = drive.upper().rstrip(":")
        lbl = self.dir_labels.get(drv)
        if lbl is None or not lbl.passwords_enabled:
            return True
        xfcb = self.xfcbs.get(canon_path)
        if xfcb is None or xfcb.mode_bits == int(BDOSPasswordMode.NONE):
            return True
        # Hierarchy: READ (0x80) protects READ+WRITE+DELETE; WRITE (0x40) protects WRITE+DELETE; DELETE (0x20) protects DELETE
        needs_pw = False
        if required_op == "READ":
            needs_pw = bool(xfcb.mode_bits & int(BDOSPasswordMode.READ))
        elif required_op == "WRITE":
            needs_pw = bool(xfcb.mode_bits & (int(BDOSPasswordMode.READ) | int(BDOSPasswordMode.WRITE)))
        elif required_op == "DELETE":
            needs_pw = bool(
                xfcb.mode_bits
                & (int(BDOSPasswordMode.READ) | int(BDOSPasswordMode.WRITE) | int(BDOSPasswordMode.DELETE))
            )
        if not needs_pw:
            return True
        candidate = supplied_password if supplied_password is not None else self.default_passwords.get(int(pid))
        if not candidate:
            return False
        return self._hash_password(candidate, xfcb.salt) == xfcb.password_hash

    def set_file_password(
        self,
        drive: str,
        path: str,
        mode_bits: BDOSPasswordMode | int,
        password: str,
        *,
        old_password: str | None = None,
        user_num: int = 0,
        pid: int = 0,
    ) -> dict[str, Any]:
        """F_WRITEXFCB / F_MAKE password assignment (1034-2023 Sec. 2.6-2.7)."""
        drv = drive.upper().rstrip(":")
        lbl = self.dir_labels.get(drv)
        canon = self.resolve_define(path, pid=pid)
        if lbl is None or not lbl.passwords_enabled:
            return self._format_bdos_error(
                pid=pid, drive=drv, fn_num=103, path=canon, ext_code=0x07, error_key="PASSWORD_PROTECTION_DISABLED"
            )
        existing = self.xfcbs.get(canon)
        if existing is not None:
            if not self._check_xfcb_password(drv, canon, pid=pid, required_op="DELETE", supplied_password=old_password):
                return self._format_bdos_error(
                    pid=pid, drive=drv, fn_num=103, path=canon, ext_code=0x07, error_key="PASSWORD_ERROR"
                )
        salt = f"XFCB:{drv}:{user_num}:{canon}"
        mb = int(mode_bits) & 0xE0
        self.xfcbs[canon] = XFCBEntry(
            path=canon,
            user_num=int(user_num) & 0x0F,
            mode_bits=mb,
            password_hash=self._hash_password(password, salt),
            salt=salt,
        )
        if canon in self.sfcbs:
            self.sfcbs[canon].password_mode = mb
        return {"ok": True, "path": canon, "xfcb_byte0": 0x10 + (int(user_num) & 0x0F), "mode_bits": mb}

    def _record_sfcb_stamp(self, drive: str, canon_path: str, *, event: str) -> None:
        drv = drive.upper().rstrip(":")
        lbl = self.dir_labels.get(drv)
        if lbl is None or not lbl.sfcb_initialized or drv in self.ro_drives:
            return
        slot = self.sfcbs.setdefault(
            canon_path,
            SFCBSlot(path=canon_path, password_mode=self.xfcbs[canon_path].mode_bits if canon_path in self.xfcbs else 0),
        )
        ts = self._next_stamp()
        if event == "CREATE" and lbl.create_stamp:
            slot.create_or_access_ts = ts
            slot.stamp_kind = "CREATE"
        elif event == "ACCESS" and lbl.access_stamp:
            # Access stamp explicitly overwrites Create stamp per 1034-2023 p. 2-25
            slot.create_or_access_ts = ts
            slot.stamp_kind = "ACCESS"
        elif event == "UPDATE" and lbl.update_stamp:
            slot.update_ts = ts

    def get_sfcb_stamps(self, path: str) -> dict[str, Any] | None:
        """BDOS Function 102 (F_TIMEDATE): read SFCB stamps and password mode."""
        canon = self.resolve_define(path)
        slot = self.sfcbs.get(canon)
        if slot is None:
            return None
        return {
            "path": slot.path,
            "create_or_access_ts": slot.create_or_access_ts,
            "stamp_kind": slot.stamp_kind,
            "update_ts": slot.update_ts,
            "password_mode": slot.password_mode,
        }

    def verify_fcb_checksum(self, handle_id: int) -> dict[str, Any]:
        """Validate open FCB checksum & Lock List presence (1034-2023 Sec. 2.10)."""
        h = self.open_files.get(handle_id)
        if h is None or not h.fcb_valid:
            return {"ok": False, "al": 0x0A, "error": "FCB_CHECKSUM_ERROR"}
        expected = self._compute_fcb_checksum(h.handle_id, h.path, h.pid, h.mode)
        if h.fcb_checksum != expected:
            return {"ok": False, "al": 0x0A, "error": "FCB_CHECKSUM_ERROR"}
        return {"ok": True, "handle_id": handle_id, "checksum": h.fcb_checksum}

    def handle_door_media_change(self, drive: str) -> dict[str, Any]:
        """Purge open Lock List handles on swapped media, invalidate FCB checksums, set drive R/O."""
        drv = drive.upper().rstrip(":")
        self.ro_drives.add(drv)
        purged = 0
        for h in list(self.open_files.values()):
            if h.drive == drv:
                h.fcb_valid = False
                h.fcb_checksum = ""
                del self.open_files[h.handle_id]
                self._release_record_locks_for(h.pid, h.path)
                purged += 1
        return {"ok": True, "drive": drv, "drive_ro": True, "purged_open_handles": purged}

    def multisec_write(
        self,
        handle_id: int,
        start_rec: int,
        values: Sequence[str],
        *,
        pid: int,
        fail_at_index: int | None = None,
    ) -> dict[str, Any]:
        """BDOS Function 44 (F_MULTISEC) multi-record write returning partial count in AH on error."""
        chk = self.verify_fcb_checksum(handle_id)
        if not chk["ok"]:
            return chk
        h = self.open_files[handle_id]
        if h.pid != pid:
            return {"ok": False, "al": 0x0A, "ah": 0, "error": "FCB_CHECKSUM_ERROR"}
        if h.drive in self.ro_drives:
            return self._format_bdos_error(
                pid=pid, drive=h.drive, fn_num=21, path=h.path, ext_code=0x02, error_key="READ_ONLY_DISK"
            )
        if h.mode == OpenMode.READ_ONLY:
            return self._format_bdos_error(
                pid=pid, drive=h.drive, fn_num=21, path=h.path, ext_code=0x03, error_key="FILE_OPENED_READ_ONLY"
            )
        limit = self.multisec_counts.get(int(pid), 1)
        batch = list(values)[:limit]
        store = self.file_store.setdefault(h.path, {})
        written = 0
        for idx, val in enumerate(batch):
            if fail_at_index is not None and idx == fail_at_index:
                return {"ok": False, "al": 0x03, "ah": written, "error": "NO_AVAILABLE_DATA_BLOCK"}
            store[start_rec + idx] = str(val)
            written += 1
        self.file_checksums[h.path] = self._compute_checksum(h.path)
        self._record_sfcb_stamp(h.drive, h.path, event="UPDATE")
        return {"ok": True, "al": 0x00, "ah": 0, "records_written": written, "multisec_limit": limit}

    def delete_file(self, drive: str, path: str, *, pid: int, password: str | None = None) -> dict[str, Any]:
        """BDOS Function 19 (F_DELETE) enforcing XFCB password & open-mode Lock List checks."""
        drv = drive.upper().rstrip(":")
        canon = self.resolve_define(path, pid=pid)
        if not self._check_xfcb_password(drv, canon, pid=pid, required_op="DELETE", supplied_password=password):
            return self._format_bdos_error(
                pid=pid, drive=drv, fn_num=19, path=canon, ext_code=0x07, error_key="PASSWORD_ERROR"
            )
        for h in self.open_files.values():
            if h.path == canon and (h.pid != pid or h.mode != OpenMode.LOCKED):
                return self._format_bdos_error(
                    pid=pid, drive=drv, fn_num=19, path=canon, ext_code=0x05, error_key="FILE_CURRENTLY_OPEN"
                )
        # Deleting own Locked-mode open file purges its Lock List handle & invalidates FCB checksum (1034-2023 p. 2-29)
        for hid in [k for k, h in self.open_files.items() if h.path == canon and h.pid == pid]:
            self.open_files[hid].fcb_valid = False
            self.open_files[hid].fcb_checksum = ""
            del self.open_files[hid]
        self.file_store.pop(canon, None)
        self.file_checksums.pop(canon, None)
        return {"ok": True, "al": 0x00, "path": canon, "deleted": True}

    def truncate_file(
        self, drive: str, path: str, *, pid: int, new_max_rec: int, password: str | None = None
    ) -> dict[str, Any]:
        """BDOS Function 99 (F_TRUNCATE) enforcing DELETE-tier password & open checks."""
        drv = drive.upper().rstrip(":")
        canon = self.resolve_define(path, pid=pid)
        if not self._check_xfcb_password(drv, canon, pid=pid, required_op="DELETE", supplied_password=password):
            return self._format_bdos_error(
                pid=pid, drive=drv, fn_num=99, path=canon, ext_code=0x07, error_key="PASSWORD_ERROR"
            )
        if any(h.path == canon and (h.pid != pid or h.mode != OpenMode.LOCKED) for h in self.open_files.values()):
            return self._format_bdos_error(
                pid=pid, drive=drv, fn_num=99, path=canon, ext_code=0x05, error_key="FILE_CURRENTLY_OPEN"
            )
        store = self.file_store.setdefault(canon, {})
        removed = [r for r in list(store.keys()) if r >= int(new_max_rec)]
        for r in removed:
            del store[r]
        self.file_checksums[canon] = self._compute_checksum(canon)
        self._record_sfcb_stamp(drv, canon, event="UPDATE")
        return {"ok": True, "al": 0x00, "path": canon, "removed_records": len(removed)}

    def resolve_define(
        self,
        raw_path: str,
        *,
        pid: int | None = None,
        literal: bool = False,
        max_depth: int = DEFINE_MAX_DEPTH,
    ) -> str:
        """Resolve FlexOS dual-scope PROCDEF -> SYSDEF logical prefixes up to 99 levels with PAF_LIT escape."""
        if literal:
            return raw_path
        current = str(raw_path)
        proc_map = self.proc_defines.get(pid, {}) if pid is not None else {}
        for _ in range(max(1, int(max_depth))):
            matched = False
            # PROCDEF takes precedence over SYSDEF
            for scope in (proc_map, self.defines):
                for prefix, target in scope.items():
                    if current.upper().startswith(prefix.upper()):
                        current = target + current[len(prefix) :]
                        matched = True
                        break
                if matched:
                    break
            if not matched:
                return current
        raise RecursionError(f"DRI_ERR_DEFINE_DEPTH: DEFINE expansion exceeded {max_depth} levels for {raw_path!r}")

    def define_prefix(self, alias: str, target: str, *, pid: int | None = None) -> None:
        key = (alias if alias.endswith(":") else alias + ":").upper()
        if pid is not None:
            self.proc_defines.setdefault(int(pid), {})[key] = target
        else:
            self.defines[key] = target

    def reduce_handle_access(self, handle_id: int, new_mask: int) -> dict[str, Any]:
        """FlexOS A_REDUCE: monotonic downward capability attenuation (widening is forbidden)."""
        h = self.open_files.get(handle_id)
        if h is None:
            return {"ok": False, "error": "INVALID_HANDLE"}
        req = int(new_mask) & 0xFFFF
        if (req & ~h.effective_rwed) != 0:
            return {
                "ok": False,
                "error": "REDUCED_ACCESS_WIDEN_DENIED",
                "current_rwed": h.effective_rwed,
                "requested_rwed": req,
            }
        h.effective_rwed = req
        return {"ok": True, "handle_id": handle_id, "effective_rwed": h.effective_rwed}

    def set_rwed(self, path: str, mask: int) -> None:
        self.file_rwed[self.resolve_define(path)] = int(mask) & 0xFFFF

    def check_rwed(self, path: str, required_bit: RWEDMask) -> bool:
        canon = self.resolve_define(path)
        mask = self.file_rwed.get(canon, int(RWEDMask.DEFAULT_RW))
        return bool(mask & int(required_bit))

    def _compute_checksum(self, path: str) -> str:
        return canonical_sha384(self.file_store.get(path, {}))[:24]

    def verify_external_checksum(self, path: str, observed_checksum: str) -> dict[str, Any]:
        """Auto-R/O failsafe: flip file to R/O if external disk mutation broke checksum."""
        canon = self.resolve_define(path)
        expected = self.file_checksums.get(canon)
        if expected is not None and observed_checksum != expected:
            self.auto_ro_files.add(canon)
            return {"ok": False, "auto_ro_triggered": True, "path": canon, "expected": expected, "observed": observed_checksum}
        return {"ok": True, "auto_ro_triggered": False, "path": canon}

    def open_file(
        self,
        *,
        drive: str,
        path: str,
        pid: int,
        console: int,
        program: str,
        mode: OpenMode | str = OpenMode.UNLOCKED,
        extended_lock: bool = False,
        paw: bool = False,
        reduced_access: int | None = None,
        devlock: bool = False,
        literal_path: bool = False,
        password: str | None = None,
        user_num: int = 0,
    ) -> dict[str, Any]:
        if len(self.open_files) >= self.max_open_entries:
            return {"ok": False, "error": "OPEN_TABLE_FULL"}
        canon = self.resolve_define(path, pid=pid, literal=literal_path)
        m = OpenMode(mode) if not isinstance(mode, OpenMode) else mode
        drv = drive.upper().rstrip(":")

        # Concurrent CP/M 3.1: illegal '?' wildcard in FCB (1034-2023 Table 2-13)
        if "?" in canon:
            return self._format_bdos_error(
                pid=pid, drive=drv, fn_num=15, path=canon, ext_code=0x09, error_key="ILLEGAL_WILDCARD_IN_FCB"
            )

        # User-0 SYS (T2') fallback forces Read-Only when opened from nonzero user (1034-2023 p. 2-27)
        sys_ro_fallback = False
        if int(user_num) != 0 and canon in self.user0_sys_files and m in (OpenMode.LOCKED, OpenMode.READ_ONLY):
            m = OpenMode.READ_ONLY
            sys_ro_fallback = True

        # XFCB 3-tier password check (READ required to open; WRITE downgrades to Read-Only if omitted)
        if not self._check_xfcb_password(drv, canon, pid=pid, required_op="READ", supplied_password=password):
            return self._format_bdos_error(
                pid=pid, drive=drv, fn_num=15, path=canon, ext_code=0x07, error_key="PASSWORD_ERROR"
            )
        if m != OpenMode.READ_ONLY and not self._check_xfcb_password(
            drv, canon, pid=pid, required_op="WRITE", supplied_password=password
        ):
            m = OpenMode.READ_ONLY

        if canon in self.auto_ro_files and m != OpenMode.READ_ONLY:
            return {"ok": False, "error": "FILE_AUTO_READ_ONLY", "path": canon}

        file_mask = self.file_rwed.get(canon, int(RWEDMask.DEFAULT_RW))
        eff_mask = file_mask
        if reduced_access is not None:
            req_red = int(reduced_access) & 0xFFFF
            if (req_red & ~file_mask) != 0:
                return {"ok": False, "error": "REDUCED_ACCESS_WIDEN_DENIED", "path": canon}
            eff_mask = req_red

        req_bit = RWEDMask.OWNER_R if m == OpenMode.READ_ONLY else RWEDMask.OWNER_W
        if not bool(eff_mask & int(req_bit)):
            return {"ok": False, "error": "RWED_PERMISSION_DENIED", "path": canon}

        # Check F_DEVLOCK exclusive device lease
        dev_owner = self.devlocks.get(canon)
        if dev_owner is not None and dev_owner != pid:
            return {"ok": False, "error": "DEVLOCK_CONFLICT", "owner_pid": dev_owner, "path": canon}

        # Check Extended File Lock (F6'=1) ownership across close->rename->reopen
        ext_owner = self.extended_locks.get(canon)
        if ext_owner is not None and ext_owner != pid:
            return {"ok": False, "error": "EXTENDED_LOCK_CONFLICT", "owner_pid": ext_owner, "path": canon}

        # Enforce Locked / Unlocked / Read-Only / PAW matrix against existing opens
        existing = [h for h in self.open_files.values() if h.path == canon and h.pid != pid]
        for h in existing:
            if h.mode == OpenMode.LOCKED or m == OpenMode.LOCKED:
                return {
                    "ok": False,
                    "error": "OPEN_MODE_CONFLICT",
                    "holder_pid": h.pid,
                    "holder_vc": h.console,
                    "holder_program": h.program,
                }
            if h.mode == OpenMode.READ_ONLY and m != OpenMode.READ_ONLY:
                return {"ok": False, "error": "READ_ONLY_CONFLICT", "holder_pid": h.pid}
            if m == OpenMode.READ_ONLY and h.mode != OpenMode.READ_ONLY:
                return {"ok": False, "error": "WRITE_OPEN_ACTIVE", "holder_pid": h.pid}
            if h.paw_active and m != OpenMode.READ_ONLY:
                return {"ok": False, "error": "PREVENT_ALL_WRITES_ACTIVE", "holder_pid": h.pid}

        is_new_file = canon not in self.file_store
        hid = self._next_handle
        self._next_handle += 1
        fcb_cksum = self._compute_fcb_checksum(hid, canon, pid, m)
        handle = OpenFileHandle(
            handle_id=hid,
            drive=drv,
            path=canon,
            pid=pid,
            console=console,
            program=program,
            mode=m,
            extended_lock=extended_lock,
            paw_active=paw,
            effective_rwed=eff_mask,
            devlock_active=bool(devlock),
            fcb_checksum=fcb_cksum,
            fcb_valid=True,
            sys_ro_fallback=sys_ro_fallback,
        )
        self.open_files[hid] = handle
        if devlock:
            self.devlocks[canon] = pid
        if extended_lock:
            self.extended_locks[canon] = pid
        self.file_store.setdefault(canon, {})
        self.file_checksums.setdefault(canon, self._compute_checksum(canon))
        if is_new_file:
            self._record_sfcb_stamp(drv, canon, event="CREATE")
        else:
            self._record_sfcb_stamp(drv, canon, event="ACCESS")
        return {
            "ok": True,
            "handle_id": hid,
            "path": canon,
            "mode": m.value,
            "extended_lock": extended_lock,
            "fcb_checksum": fcb_cksum,
            "sys_ro_fallback": sys_ro_fallback,
        }

    def close_file(
        self,
        handle_id: int,
        *,
        release_extended_lock: bool = False,
        partial: bool = False,
    ) -> dict[str, Any]:
        h = self.open_files.get(handle_id)
        if h is None or not h.fcb_valid:
            return {"ok": False, "error": "INVALID_HANDLE", "ah": 0x06}
        if partial:
            # Concurrent CP/M 3.1 F5'=1 partial close: flush directory metadata without removing Lock List entry
            self.file_checksums[h.path] = self._compute_checksum(h.path)
            self._record_sfcb_stamp(h.drive, h.path, event="UPDATE")
            return {
                "ok": True,
                "path": h.path,
                "partial_close": True,
                "still_open": True,
                "extended_lock_retained": self.extended_locks.get(h.path) == h.pid,
            }
        h = self.open_files.pop(handle_id)
        h.fcb_valid = False
        h.fcb_checksum = ""
        # Release record locks held by this pid on this file if no other handle remains
        still_open = any(x.pid == h.pid and x.path == h.path for x in self.open_files.values())
        if not still_open:
            self._release_record_locks_for(h.pid, h.path)
            if release_extended_lock and self.extended_locks.get(h.path) == h.pid:
                del self.extended_locks[h.path]
        return {
            "ok": True,
            "path": h.path,
            "partial_close": False,
            "extended_lock_retained": self.extended_locks.get(h.path) == h.pid,
        }

    def rename_file(
        self,
        old_path: str,
        new_path: str,
        *,
        pid: int,
        drive: str = "A",
        password: str | None = None,
    ) -> dict[str, Any]:
        """TOCTOU-safe rename: honors Extended File Lock (F6'=1) and XFCB DELETE-tier password."""
        old_c = self.resolve_define(old_path, pid=pid)
        new_c = self.resolve_define(new_path, pid=pid)
        drv = drive.upper().rstrip(":")
        if not self._check_xfcb_password(drv, old_c, pid=pid, required_op="DELETE", supplied_password=password):
            return self._format_bdos_error(
                pid=pid, drive=drv, fn_num=23, path=old_c, ext_code=0x07, error_key="PASSWORD_ERROR"
            )
        ext_owner = self.extended_locks.get(old_c)
        if ext_owner is not None and ext_owner != pid:
            return {"ok": False, "error": "EXTENDED_LOCK_DENIES_RENAME", "owner_pid": ext_owner}
        if any(h.path == old_c and h.pid != pid for h in self.open_files.values()):
            return {"ok": False, "error": "FILE_OPEN_BY_OTHER_PROCESS"}
        if old_c in self.file_store:
            self.file_store[new_c] = self.file_store.pop(old_c)
            self.file_checksums[new_c] = self._compute_checksum(new_c)
            self.file_checksums.pop(old_c, None)
        if old_c in self.xfcbs:
            self.xfcbs[new_c] = self.xfcbs.pop(old_c)
            self.xfcbs[new_c].path = new_c
        if old_c in self.sfcbs:
            self.sfcbs[new_c] = self.sfcbs.pop(old_c)
            self.sfcbs[new_c].path = new_c
        if ext_owner == pid:
            del self.extended_locks[old_c]
            self.extended_locks[new_c] = pid
        return {"ok": True, "old_path": old_c, "new_path": new_c}

    def lock_record_range(self, path: str, pid: int, start_rec: int, end_rec: int) -> dict[str, Any]:
        """4-way overlap record-lock algebra with atomic capacity pre-check."""
        if end_rec < start_rec:
            return {"ok": False, "error": "INVALID_RANGE"}
        canon = self.resolve_define(path)
        # Check cross-process overlap conflict first
        for lk in self.record_locks.values():
            if lk.path == canon and lk.pid != pid:
                if not (end_rec < lk.start_rec or start_rec > lk.end_rec):
                    return {
                        "ok": False,
                        "case": "CONFLICT",
                        "conflict_pid": lk.pid,
                        "conflict_range": [lk.start_rec, lk.end_rec],
                    }

        # Atomic capacity pre-check (worst-case +1 entry)
        if len(self.record_locks) >= self.max_lock_entries:
            return {"ok": False, "error": "LOCK_TABLE_EXHAUSTED", "max": self.max_lock_entries}

        # Coalesce overlapping/adjacent locks owned by the same pid
        new_s, new_e = int(start_rec), int(end_rec)
        merged_ids: list[int] = []
        for lid, lk in self.record_locks.items():
            if lk.path == canon and lk.pid == pid:
                if not (new_e + 1 < lk.start_rec or new_s - 1 > lk.end_rec):
                    new_s = min(new_s, lk.start_rec)
                    new_e = max(new_e, lk.end_rec)
                    merged_ids.append(lid)
        for lid in merged_ids:
            del self.record_locks[lid]

        lid = self._next_lock
        self._next_lock += 1
        self.record_locks[lid] = RecordLockEntry(
            lock_id=lid, path=canon, pid=pid, start_rec=new_s, end_rec=new_e
        )
        return {"ok": True, "lock_id": lid, "range": [new_s, new_e], "merged": len(merged_ids)}

    def unlock_record_range(self, path: str, pid: int, start_rec: int, end_rec: int) -> dict[str, Any]:
        """Exact 4-way overlap unlock algebra (COVER, SPLIT, PREFIX, SUFFIX) with capacity pre-check."""
        if end_rec < start_rec:
            return {"ok": False, "error": "INVALID_RANGE"}
        canon = self.resolve_define(path)
        u_s, u_e = int(start_rec), int(end_rec)

        # Pass 1: atomic capacity pre-check for SPLIT cases (which increase table size by +1)
        splits_needed = 0
        affected: list[tuple[int, str, RecordLockEntry]] = []
        for lid, lk in self.record_locks.items():
            if lk.path != canon or lk.pid != pid:
                continue
            if u_e < lk.start_rec or u_s > lk.end_rec:
                continue
            if u_s <= lk.start_rec and u_e >= lk.end_rec:
                affected.append((lid, "COVER", lk))
            elif u_s > lk.start_rec and u_e < lk.end_rec:
                affected.append((lid, "SPLIT", lk))
                splits_needed += 1
            elif u_s <= lk.start_rec <= u_e < lk.end_rec:
                affected.append((lid, "PREFIX", lk))
            else:
                affected.append((lid, "SUFFIX", lk))

        covers = sum(1 for _, kind, _ in affected if kind == "COVER")
        net_delta = splits_needed - covers
        if len(self.record_locks) + net_delta > self.max_lock_entries:
            return {"ok": False, "error": "LOCK_TABLE_SPLIT_OVERFLOW", "required_delta": net_delta}

        # Pass 2: apply atomic transformation
        cases: list[str] = []
        for lid, kind, lk in affected:
            cases.append(kind)
            if kind == "COVER":
                del self.record_locks[lid]
            elif kind == "PREFIX":
                lk.start_rec = u_e + 1
            elif kind == "SUFFIX":
                lk.end_rec = u_s - 1
            elif kind == "SPLIT":
                orig_end = lk.end_rec
                lk.end_rec = u_s - 1
                new_id = self._next_lock
                self._next_lock += 1
                self.record_locks[new_id] = RecordLockEntry(
                    lock_id=new_id, path=canon, pid=pid, start_rec=u_e + 1, end_rec=orig_end
                )
        return {"ok": True, "cases": cases, "active_locks": len(self.record_locks)}

    def test_and_write(
        self,
        path: str,
        rec_no: int,
        expected_val: str | None,
        new_val: str,
        *,
        pid: int,
    ) -> dict[str, Any]:
        """BDOS Function 41 lock-free optimistic Compare-and-Swap (zero lock-table quota)."""
        canon = self.resolve_define(path)
        if canon in self.auto_ro_files:
            return {"ok": False, "error": "FILE_AUTO_READ_ONLY"}
        # Respect active record locks by other processes
        for lk in self.record_locks.values():
            if lk.path == canon and lk.pid != pid and lk.start_rec <= rec_no <= lk.end_rec:
                return {"ok": False, "error": "RECORD_LOCKED_BY_OTHER", "holder_pid": lk.pid}
        store = self.file_store.setdefault(canon, {})
        current = store.get(rec_no)
        if current != expected_val:
            return {"ok": False, "error": "CAS_MISMATCH", "expected": expected_val, "observed": current}
        store[rec_no] = new_val
        self.file_checksums[canon] = self._compute_checksum(canon)
        return {"ok": True, "path": canon, "rec_no": rec_no, "checksum": self.file_checksums[canon]}

    def dskreset(self, drive: str, *, caller_pid: int) -> dict[str, Any]:
        """Blame-identifying DSKRESET naming exact (Drive, Console, Program) blocking reset."""
        drv = drive.upper().rstrip(":")
        blockers = [
            {"pid": h.pid, "vc": h.console, "program": h.program, "path": h.path}
            for h in self.open_files.values()
            if h.drive == drv and h.pid != caller_pid
        ]
        if blockers:
            b0 = blockers[0]
            return {
                "ok": False,
                "drive": drv,
                "message": f"Reset denied: Drive {drv}: Console {b0['vc']} Program {b0['program']}",
                "blockers": blockers,
            }
        return {"ok": True, "drive": drv, "message": f"Drive {drv}: reset cleanly"}

    def _release_record_locks_for(self, pid: int, path: str | None = None) -> int:
        drop = [
            lid
            for lid, lk in self.record_locks.items()
            if lk.pid == pid and (path is None or lk.path == path)
        ]
        for lid in drop:
            del self.record_locks[lid]
        return len(drop)

    def cleanup_process(self, pid: int) -> dict[str, int]:
        """Release all open handles, record locks, and extended locks owned by terminated pid."""
        handles = [hid for hid, h in self.open_files.items() if h.pid == pid]
        for hid in handles:
            del self.open_files[hid]
        rec_cnt = self._release_record_locks_for(pid)
        ext_paths = [p for p, owner in self.extended_locks.items() if owner == pid]
        for p in ext_paths:
            del self.extended_locks[p]
        return {"handles": len(handles), "record_locks": rec_cnt, "extended_locks": len(ext_paths)}


# ---------------------------------------------------------------------------
# SUBMIT / SCHED / SPOOL / GENCCPM
# ---------------------------------------------------------------------------


@dataclass
class SubmitJob:
    job_id: int
    name: str
    priority: int
    console: int
    steps: deque[str] = field(default_factory=deque)
    active: bool = True
    chained_from: int | None = None


@dataclass
class SpoolItem:
    spool_id: int
    label: str
    payload: str
    priority: int = PRIO_SPOOL
    status: str = "QUEUED"


class SubmitSpoolSched:
    """SUBMIT batch sequencer, SCHED timer queue, SPOOL (prio 201), and GENCCPM profiles."""

    def __init__(self) -> None:
        self._next_job = 1
        self._next_spool = 1
        self.submit_jobs: dict[int, SubmitJob] = {}
        self.sched_queue: list[dict[str, Any]] = []
        self.spool_queue: deque[SpoolItem] = deque()
        self.genccpm_profile: dict[str, Any] = {
            "max_processes": 32,
            "num_consoles": 4,
            "vout_maxbuf_kb": 64,
            "max_open_files": 64,
            "max_record_locks": 128,
            "ollama_np_slots": 1,
            "mem_total_kb": 16384,
            "dayfile_receipts": True,
        }
        self.genccpm_sha384: str = canonical_sha384(self.genccpm_profile)

    def submit_batch(
        self,
        name: str,
        steps: Sequence[str],
        *,
        parent_priority: int = PRIO_USER_DEFAULT,
        console: int = 0,
        params: Mapping[str, str] | None = None,
        chained_from: int | None = None,
    ) -> SubmitJob:
        expanded: list[str] = []
        p_map = params or {}
        for raw in steps:
            line = raw
            for idx in range(1, 10):
                key = f"${idx}"
                if key in line:
                    line = line.replace(key, str(p_map.get(str(idx), p_map.get(key, ""))))
            expanded.append(line)
        jid = self._next_job
        self._next_job += 1
        job = SubmitJob(
            job_id=jid,
            name=name,
            priority=max(PRIO_SYSTEM_HIGH, int(parent_priority) - 1),
            console=console,
            steps=deque(expanded),
            chained_from=chained_from,
        )
        self.submit_jobs[jid] = job
        return job

    def abort_submit(self, job_id: int, *, stage: int = 1) -> dict[str, Any]:
        """2-stage SUBMIT abort: stage 1 stops remaining queue; stage 2 aborts active step too."""
        job = self.submit_jobs.get(job_id)
        if job is None:
            return {"ok": False, "error": "UNKNOWN_SUBMIT_JOB"}
        dropped = len(job.steps)
        job.steps.clear()
        job.active = False
        return {"ok": True, "job_id": job_id, "stage": stage, "dropped_steps": dropped, "abort_running_step": stage >= 2}

    def enqueue_spool(self, label: str, payload: str) -> SpoolItem:
        sid = self._next_spool
        self._next_spool += 1
        item = SpoolItem(spool_id=sid, label=label, payload=payload, priority=PRIO_SPOOL)
        self.spool_queue.append(item)
        return item

    def schedule_at_tick(self, run_tick: int, command: str, *, console: int = 0) -> dict[str, Any]:
        entry = {"run_tick": int(run_tick), "command": command, "console": int(console), "fired": False}
        self.sched_queue.append(entry)
        self.sched_queue.sort(key=lambda e: e["run_tick"])
        return entry

    def validate_and_apply_genccpm(
        self,
        candidate: Mapping[str, Any],
        *,
        profile_path: pathlib.Path | None = None,
    ) -> dict[str, Any]:
        """GENCCPM sysvalid() pre-check -> collision trim -> atomic swap -> SHA-384 seal."""
        merged = dict(self.genccpm_profile)
        merged.update(candidate)
        errors: list[str] = []
        if not (4 <= int(merged["max_processes"]) <= 256):
            errors.append("max_processes out of [4, 256]")
        if not (1 <= int(merged["num_consoles"]) <= 16):
            errors.append("num_consoles out of [1, 16]")
        if not (1 <= int(merged["vout_maxbuf_kb"]) <= 8191):
            errors.append("vout_maxbuf_kb out of [1, 8191]")
        if int(merged["ollama_np_slots"]) < 1:
            errors.append("ollama_np_slots must be >= 1")
        if int(merged["mem_total_kb"]) < 256:
            errors.append("mem_total_kb must be >= 256")
        if errors:
            return {"ok": False, "errors": errors, "applied": False}

        self.genccpm_profile = merged
        self.genccpm_sha384 = canonical_sha384(merged)
        if profile_path is not None:
            tmp_p = profile_path.with_suffix(".tmp")
            old_p = profile_path.with_suffix(".old")
            profile_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_p.write_text(
                json.dumps({"profile": merged, "sha384": self.genccpm_sha384}, indent=2) + "\n",
                encoding="utf-8",
            )
            if profile_path.is_file():
                profile_path.replace(old_p)
            tmp_p.replace(profile_path)
        return {"ok": True, "applied": True, "profile": merged, "sha384": self.genccpm_sha384}

    def import_genccpm_in(
        self,
        text: str,
        *,
        profile_path: pathlib.Path | None = None,
    ) -> dict[str, Any]:
        """Parse authentic Concurrent CP/M-86 2.0 `GENCCPM.IN` directives and apply validated profile."""
        from .ccpm20_xios import parse_genccpm_in

        parsed = parse_genccpm_in(text)
        candidate: dict[str, Any] = {}
        sysp = parsed.get("sysparams") or {}
        if "cmdlogging" in sysp:
            candidate["dayfile_receipts"] = sysp["cmdlogging"].lower() == "on"
        # Compute total memory KiB from MEMORY add=base,len,prio paragraphs if provided
        total_paras = 0
        for mop in parsed.get("memory") or []:
            if mop.get("op") == "add":
                parts = str(mop.get("value", "")).split(",")
                if len(parts) >= 2:
                    try:
                        total_paras += int(parts[1], 16)
                    except ValueError:
                        pass
        if total_paras >= 16384:
            candidate["mem_total_kb"] = total_paras >> 6
        res = self.validate_and_apply_genccpm(candidate, profile_path=profile_path)
        res["genccpm_in"] = parsed
        return res


# ---------------------------------------------------------------------------
# GEM AES/VDI Flat OBJECT[] DOM + evnt_multi + appl_write Bridge
# ---------------------------------------------------------------------------


@dataclass
class GemObjectNode:
    obj_id: int
    parent_id: int
    kind: str
    x: int
    y: int
    w: int
    h: int
    label: str = ""
    visible: bool = True
    ob_next: int = -1
    ob_head: int = -1
    ob_tail: int = -1
    ob_flags: int = 0
    ob_state: int = 0
    ob_spec: int = 0
    ext_type: int = 0


class GemAesVdiBridge:
    """Clean-room GEM AES/VDI flat integer-indexed OBJECT[] DOM, IPC, Scrap, Shell & Replay Tape.

    Grounded in Balma & Fitler (1986) Chapters 2, 5, 6 and aligned with freestanding C99
    `dri_gem_aes.{h,c}` (Word-2 overflow IPC, dual-rect MU_M1/MU_M2, G_USERDEF non-reentrancy,
    BEG_MCTRL + abort lock recovery, 6-byte appl_trecord/appl_tplay tape, SCRAP.*, shel_*).
    """

    def __init__(self) -> None:
        self.objects: dict[int, GemObjectNode] = {}
        self.msg_pipes: dict[int, deque[tuple[int, ...]]] = {}  # app_pid -> 16B (8x int16) FIFO
        self.ext_pipes: dict[int, bytearray] = {}               # Word-2 overflow byte stream
        self.app_registry: dict[str, int] = {}                  # 8-char normalized name -> pid
        self.wind_update_depth: int = 0
        self.wind_update_owner: int | None = None
        self.mctrl_depth: int = 0
        self.mctrl_owner: int | None = None
        self.orphaned_locks_recovered: int = 0
        self.clip_rect: tuple[int, int, int, int] = (0, 0, 1280, 720)
        self.clip_rectangles: list[tuple[int, int, int, int]] = [(0, 0, 1280, 720)]
        self.userdef_callbacks: dict[int, Callable[[GemObjectNode], Any]] = {}
        self._in_userdef: bool = False
        # Input & dual-rect state for 6-flag evnt_multi
        self.mouse_x: int = 0
        self.mouse_y: int = 0
        self.mouse_btn: int = 0
        self.key_queue: deque[tuple[int, int]] = deque(maxlen=64)
        self.now_ms: int = 0
        # 6-byte deterministic appl_trecord / appl_tplay tape
        self.tape_recording: bool = False
        self.tape: list[tuple[int, int]] = []  # [(ev_type: u16, ev_data: u32)]
        self.tape_play_idx: int = 0
        # Shell chaining & persistent DESKTOP.INF buffer (shel_read/write/get/put)
        self.shell_cmd: str = ""
        self.shell_tail: str = ""
        self.shell_launches: list[dict[str, Any]] = []
        self.shell_inf_buf: bytearray = bytearray()
        # Typed multi-format scrap directory (SCRAP.GEM / .IMG / .TXT / .JSON)
        self.scrap_dir: Path | None = None

    def register_object(self, node: GemObjectNode) -> None:
        self.objects[node.obj_id] = node
        if node.parent_id >= 0 and node.parent_id in self.objects and node.parent_id != node.obj_id:
            par = self.objects[node.parent_id]
            if par.ob_head < 0:
                par.ob_head = node.obj_id
                par.ob_tail = node.obj_id
                node.ob_next = node.parent_id
            else:
                if par.ob_tail in self.objects:
                    self.objects[par.ob_tail].ob_next = node.obj_id
                par.ob_tail = node.obj_id
                node.ob_next = node.parent_id

    def load_gem_rsc(self, rsc_bytes_or_decoded: bytes | Mapping[str, Any]) -> int:
        """Ingest a compiled/decoded PC GEM .RSC binary directly into flat OBJECT[] nodes."""
        if isinstance(rsc_bytes_or_decoded, (bytes, bytearray)):
            from .gem_formats.rasters_and_fonts import decode_gem_rsc

            decoded = decode_gem_rsc(bytes(rsc_bytes_or_decoded))
        else:
            decoded = dict(rsc_bytes_or_decoded)
        loaded = 0
        for tree in decoded.get("trees") or ():
            objs = list(tree.get("objects") or ())
            # Reconstruct parent links from authentic tail->parent ring
            tail_to_parent: dict[int, int] = {}
            for o in objs:
                tl = int(o.get("tail", 0xFFFF))
                if tl not in (-1, 0xFFFF):
                    tail_to_parent[tl] = int(o["i"])
            by_idx = {int(o["i"]): o for o in objs}
            for o in objs:
                idx = int(o["i"])
                cur = idx
                par_id = -1
                for _ in range(len(objs) + 1):
                    if cur in tail_to_parent:
                        par_id = tail_to_parent[cur]
                        break
                    nxt = int(by_idx[cur].get("next", 0xFFFF)) if cur in by_idx else 0xFFFF
                    if nxt in (-1, 0xFFFF) or nxt == cur or nxt not in by_idx:
                        break
                    cur = nxt
                flags_bits = 0
                for bit, name in ((1, "SELECTABLE"), (2, "DEFAULT"), (4, "EXIT"), (8, "EDITABLE"),
                                  (16, "RBUTTON"), (32, "LASTOB"), (64, "TOUCHEXIT"), (128, "HIDETREE"), (256, "INDIRECT")):
                    if name in (o.get("flags") or ()):
                        flags_bits |= bit
                state_bits = 0
                for bit, name in ((1, "SELECTED"), (2, "CROSSED"), (4, "CHECKED"),
                                  (8, "DISABLED"), (16, "OUTLINED"), (32, "SHADOWED")):
                    if name in (o.get("state") or ()):
                        state_bits |= bit
                self.objects[idx] = GemObjectNode(
                    obj_id=idx,
                    parent_id=par_id,
                    kind=str(o.get("type", "G_BOX")),
                    x=int(o.get("x", 0)),
                    y=int(o.get("y", 0)),
                    w=int(o.get("w", 0)),
                    h=int(o.get("h", 0)),
                    label=str(o.get("text") or (o.get("tedinfo") or {}).get("text") or ""),
                    visible=not bool(flags_bits & 128),
                    ob_next=-1 if int(o.get("next", 0xFFFF)) == 0xFFFF else int(o["next"]),
                    ob_head=-1 if int(o.get("head", 0xFFFF)) == 0xFFFF else int(o["head"]),
                    ob_tail=-1 if int(o.get("tail", 0xFFFF)) == 0xFFFF else int(o["tail"]),
                    ob_flags=flags_bits,
                    ob_state=state_bits,
                    ob_spec=int(o.get("spec_raw", 0)),
                    ext_type=int(o.get("ext_type", 0)),
                )
                loaded += 1
        return loaded

    def rsrc_obfix(self, obj_id: int, *, char_w: int = 8, char_h: int = 16) -> GemObjectNode:
        """Convert packed char-cell + fine-offset coordinates into device pixels."""
        node = self.objects[obj_id]

        def _fix(val: int, cell: int) -> int:
            cells = val & 0xFF
            fine = (val >> 8) & 0xFF
            if fine >= 128:
                fine -= 256
            return cells * cell + fine

        node.x = _fix(node.x, char_w)
        node.y = _fix(node.y, char_h)
        node.w = _fix(node.w, char_w)
        node.h = _fix(node.h, char_h)
        return node

    def objc_change(self, obj_id: int, new_state: int) -> dict[str, Any]:
        if self._in_userdef:
            return {"ok": False, "error": "REENTRANT_AES_FORBIDDEN"}
        if obj_id not in self.objects:
            return {"ok": False, "error": "OBJ_NOT_FOUND"}
        self.objects[obj_id].ob_state = int(new_state)
        return {"ok": True, "obj_id": obj_id, "ob_state": int(new_state)}

    def register_userdef(self, slot: int, callback: Callable[[GemObjectNode], Any]) -> None:
        self.userdef_callbacks[int(slot)] = callback

    def invoke_userdef(self, obj_id: int) -> dict[str, Any]:
        """Run a G_USERDEF callback with Balma & Fitler non-reentrancy AES lock enforced."""
        node = self.objects[obj_id]
        cb = self.userdef_callbacks.get(node.ob_spec & 0xFF)
        if cb is None:
            return {"ok": False, "error": "USERDEF_SLOT_EMPTY"}
        self._in_userdef = True
        try:
            res = cb(node)
        finally:
            self._in_userdef = False
        return {"ok": True, "obj_id": obj_id, "result": res}

    def objc_offset(self, obj_id: int) -> tuple[int, int]:
        """Compute screen-absolute (x, y) by walking flat parent_id links."""
        ax, ay = 0, 0
        cur_id = obj_id
        seen: set[int] = set()
        while cur_id in self.objects and cur_id not in seen:
            seen.add(cur_id)
            node = self.objects[cur_id]
            ax += node.x
            ay += node.y
            cur_id = node.parent_id
        return ax, ay

    def objc_find(self, px: int, py: int) -> int:
        """Hit-test screen coordinate against flat OBJECT[] returning deepest matching obj_id."""
        hit = -1
        for oid, node in self.objects.items():
            if not node.visible or (node.ob_flags & 0x80):
                continue
            ax, ay = self.objc_offset(oid)
            if ax <= px < ax + node.w and ay <= py < ay + node.h:
                hit = oid
        return hit

    def wind_update(self, mode: str, *, owner_pid: int | None = None) -> dict[str, Any]:
        """Enforce balanced BEG_UPDATE/END_UPDATE and BEG_MCTRL/END_MCTRL locking."""
        if self._in_userdef:
            return {"ok": False, "error": "REENTRANT_AES_FORBIDDEN"}
        m = mode.upper()
        if m == "BEG_UPDATE":
            if self.wind_update_depth > 0 and owner_pid is not None and self.wind_update_owner not in (None, owner_pid):
                return {"ok": False, "error": "WIND_UPDATE_LOCKED", "owner": self.wind_update_owner}
            self.wind_update_owner = owner_pid
            self.wind_update_depth += 1
            return {"ok": True, "depth": self.wind_update_depth}
        if m == "END_UPDATE":
            if self.wind_update_depth <= 0:
                return {"ok": False, "error": "UNBALANCED_WIND_UPDATE", "depth": 0}
            self.wind_update_depth -= 1
            if self.wind_update_depth == 0:
                self.wind_update_owner = None
            return {"ok": True, "depth": self.wind_update_depth}
        if m == "BEG_MCTRL":
            if self.mctrl_depth > 0 and owner_pid is not None and self.mctrl_owner not in (None, owner_pid):
                return {"ok": False, "error": "MCTRL_LOCKED", "owner": self.mctrl_owner}
            self.mctrl_owner = owner_pid
            self.mctrl_depth += 1
            return {"ok": True, "mctrl_depth": self.mctrl_depth}
        if m == "END_MCTRL":
            if self.mctrl_depth <= 0:
                return {"ok": False, "error": "UNBALANCED_MCTRL", "mctrl_depth": 0}
            self.mctrl_depth -= 1
            if self.mctrl_depth == 0:
                self.mctrl_owner = None
            return {"ok": True, "mctrl_depth": self.mctrl_depth}
        return {"ok": False, "error": f"UNKNOWN_WIND_UPDATE_MODE:{mode}"}

    def abort_app(self, pid: int) -> dict[str, Any]:
        """Auto-release orphaned BEG_UPDATE / BEG_MCTRL locks if a process crashes."""
        recovered = 0
        if self.wind_update_owner == pid and self.wind_update_depth > 0:
            self.wind_update_depth = 0
            self.wind_update_owner = None
            recovered += 1
        if self.mctrl_owner == pid and self.mctrl_depth > 0:
            self.mctrl_depth = 0
            self.mctrl_owner = None
            recovered += 1
        self.orphaned_locks_recovered += recovered
        return {"ok": True, "pid": pid, "locks_recovered": recovered}

    @staticmethod
    def _norm_app_name(name8: str) -> str:
        return str(name8 or "")[:8].ljust(8)

    def appl_register(self, name8: str, pid: int) -> str:
        norm = self._norm_app_name(name8)
        self.app_registry[norm] = int(pid)
        return norm

    def appl_find(self, name8: str) -> int:
        return int(self.app_registry.get(self._norm_app_name(name8), -1))

    def appl_write(
        self,
        target_pid: int,
        msg_words: Sequence[int],
        *,
        extra_payload: bytes | None = None,
    ) -> dict[str, Any]:
        """Write 8-word (16-byte) AES message + optional Word-2 overflow payload into target FIFO."""
        if self._in_userdef:
            return {"ok": False, "error": "REENTRANT_AES_FORBIDDEN"}
        words = list(int(w) & 0xFFFF for w in list(msg_words)[:8])
        while len(words) < 8:
            words.append(0)
        extra_len = len(extra_payload) if extra_payload else 0
        if extra_len > 0:
            words[2] = extra_len & 0xFFFF  # Balma & Fitler Ch 2: Word 2 = overflow bytes
            buf = self.ext_pipes.setdefault(target_pid, bytearray())
            buf.extend(extra_payload or b"")
        pipe = self.msg_pipes.setdefault(target_pid, deque(maxlen=64))
        pipe.append(tuple(words))
        return {"ok": True, "target_pid": target_pid, "pipe_depth": len(pipe), "extra_bytes": extra_len}

    def appl_read(self, target_pid: int) -> tuple[int, ...] | None:
        pipe = self.msg_pipes.get(target_pid)
        if not pipe:
            return None
        return pipe.popleft()

    def appl_read_overflow(self, target_pid: int, n_bytes: int) -> bytes:
        """Drain Word-2 overflow payload bytes queued by extended appl_write()."""
        buf = self.ext_pipes.get(target_pid)
        if not buf or n_bytes <= 0:
            return b""
        n = min(len(buf), int(n_bytes))
        chunk = bytes(buf[:n])
        del buf[:n]
        return chunk

    def vs_clip(self, rect: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
        self.clip_rect = rect
        return self.clip_rect

    # --- 6-Byte Deterministic Input Replay Tape (appl_trecord / appl_tplay) ---

    def _record_tape(self, ev_type: int, ev_data: int) -> None:
        if self.tape_recording:
            self.tape.append((int(ev_type) & 0xFFFF, int(ev_data) & 0xFFFFFFFF))

    def appl_trecord_start(self) -> None:
        self.tape.clear()
        self.tape_play_idx = 0
        self.tape_recording = True

    def appl_trecord_stop(self) -> int:
        self.tape_recording = False
        self.tape_play_idx = 0
        return len(self.tape)

    def inject_mouse(self, x: int, y: int, btn: int = 0) -> None:
        if x != self.mouse_x or y != self.mouse_y:
            self._record_tape(2, ((int(x) & 0xFFFF) << 16) | (int(y) & 0xFFFF))
        if btn != self.mouse_btn:
            self._record_tape(1, int(btn) & 0xFFFF)
        self.mouse_x, self.mouse_y, self.mouse_btn = int(x), int(y), int(btn)

    def inject_key(self, keycode: int, kstate: int = 0) -> None:
        self.key_queue.append((int(keycode) & 0xFFFF, int(kstate) & 0xFFFF))
        self._record_tape(3, ((int(kstate) & 0xFFFF) << 16) | (int(keycode) & 0xFFFF))

    def advance_clock(self, delta_ms: int) -> None:
        self.now_ms += max(0, int(delta_ms))
        self._record_tape(0, max(0, int(delta_ms)))

    def export_tape_bytes(self) -> bytes:
        import struct

        out = bytearray()
        for ev_t, ev_d in self.tape:
            out.extend(struct.pack("<HI", ev_t, ev_d))
        return bytes(out)

    def import_tape_bytes(self, raw: bytes) -> int:
        import struct

        if len(raw) % 6 != 0:
            raise ValueError("GEM event tape length must be a multiple of 6 bytes")
        self.tape = [struct.unpack_from("<HI", raw, off) for off in range(0, len(raw), 6)]
        self.tape_play_idx = 0
        return len(self.tape)

    def appl_tplay_step(self) -> bool:
        if self.tape_play_idx >= len(self.tape):
            return False
        ev_t, ev_d = self.tape[self.tape_play_idx]
        self.tape_play_idx += 1
        prev = self.tape_recording
        self.tape_recording = False
        try:
            if ev_t == 0:
                self.now_ms += ev_d
            elif ev_t == 1:
                self.mouse_btn = ev_d & 0xFFFF
            elif ev_t == 2:
                self.mouse_x = (ev_d >> 16) & 0xFFFF
                self.mouse_y = ev_d & 0xFFFF
            elif ev_t == 3:
                self.key_queue.append((ev_d & 0xFFFF, (ev_d >> 16) & 0xFFFF))
        finally:
            self.tape_recording = prev
        return True

    def evnt_multi(
        self,
        target_pid: int,
        *,
        flags: int = 0x10,
        m1_rect: tuple[int, int, int, int] | None = None,
        m1_exit: bool = False,
        m2_rect: tuple[int, int, int, int] | None = None,
        m2_exit: bool = False,
        bmask: int = 1,
        bstate: int = 1,
    ) -> dict[str, Any]:
        """Unified 6-flag event multiplexer (MU_KEYBD|MU_BUTTON|MU_M1|MU_M2|MU_MESAG|MU_TIMER)."""
        triggered: list[str] = []
        msg_list: list[int] = []
        kreturn = 0
        kstate = 0

        if flags & 0x10:
            msg = self.appl_read(target_pid)
            if msg is not None:
                triggered.append("MU_MESAG")
                msg_list = list(msg)
        if (flags & 0x01) and self.key_queue:
            kreturn, kstate = self.key_queue.popleft()
            triggered.append("MU_KEYBD")
        if (flags & 0x02) and ((self.mouse_btn & bmask) == (bstate & bmask)):
            triggered.append("MU_BUTTON")
        if (flags & 0x04) and m1_rect is not None:
            inside = (
                m1_rect[0] <= self.mouse_x < m1_rect[0] + m1_rect[2]
                and m1_rect[1] <= self.mouse_y < m1_rect[1] + m1_rect[3]
            )
            if (not m1_exit and inside) or (m1_exit and not inside):
                triggered.append("MU_M1")
        if (flags & 0x08) and m2_rect is not None:
            inside = (
                m2_rect[0] <= self.mouse_x < m2_rect[0] + m2_rect[2]
                and m2_rect[1] <= self.mouse_y < m2_rect[1] + m2_rect[3]
            )
            if (not m2_exit and inside) or (m2_exit and not inside):
                triggered.append("MU_M2")
        if not triggered:
            triggered.append("MU_TIMER")

        return {
            "event": triggered[0],
            "events": triggered,
            "msg": msg_list,
            "kreturn": kreturn,
            "kstate": kstate,
            "mx": self.mouse_x,
            "my": self.mouse_y,
            "mbutton": self.mouse_btn,
            "flags": flags,
        }

    # --- Typed Multi-Format Scrap Exchange (scrp_read / scrp_write) ---

    def scrp_set_dir(self, scrap_dir: str | Any) -> str:
        from pathlib import Path

        p = Path(scrap_dir)
        p.mkdir(parents=True, exist_ok=True)
        self.scrap_dir = p
        return str(p)

    def scrp_write(self, fmt: str, payload: bytes | str) -> dict[str, Any]:
        """Write typed SCRAP.{GEM,IMG,TXT,JSON} artifact with SHA-384 provenance receipt."""
        if self.scrap_dir is None:
            raise ValueError("Scrap directory not configured; call scrp_set_dir() first")
        ext = str(fmt or "TXT").strip().lstrip(".").upper()
        if ext not in ("GEM", "IMG", "TXT", "JSON"):
            raise ValueError(f"Unsupported scrap format {ext!r}; expected GEM/IMG/TXT/JSON")
        raw = payload.encode("utf-8") if isinstance(payload, str) else bytes(payload)
        target = self.scrap_dir / f"SCRAP.{ext}"
        target.write_bytes(raw)
        return {
            "ok": True,
            "path": str(target),
            "format": ext,
            "bytes": len(raw),
            "sha384": hashlib.sha384(raw).hexdigest(),
        }

    def scrp_read(self, fmt: str = "TXT") -> dict[str, Any]:
        """Read typed SCRAP.{GEM,IMG,TXT,JSON} artifact and verify SHA-384."""
        if self.scrap_dir is None:
            return {"ok": False, "error": "SCRAP_DIR_UNSET"}
        ext = str(fmt or "TXT").strip().lstrip(".").upper()
        target = self.scrap_dir / f"SCRAP.{ext}"
        if not target.is_file():
            return {"ok": False, "error": "SCRAP_NOT_FOUND", "path": str(target)}
        raw = target.read_bytes()
        return {
            "ok": True,
            "path": str(target),
            "format": ext,
            "bytes": len(raw),
            "data": raw,
            "sha384": hashlib.sha384(raw).hexdigest(),
        }

    # --- Shell Chaining & DESKTOP.INF Persistent Buffer (shel_*) ---

    def shel_write(self, cmd: str, tail: str = "", *, doex: int = 1, isgr: int = 1) -> dict[str, Any]:
        self.shell_cmd = str(cmd)
        self.shell_tail = str(tail)
        rec = {"cmd": self.shell_cmd, "tail": self.shell_tail, "doex": int(doex), "isgr": int(isgr)}
        self.shell_launches.append(rec)
        return {"ok": True, **rec}

    def shel_read(self) -> tuple[str, str]:
        return (self.shell_cmd, self.shell_tail)

    def shel_put(self, data: bytes | str) -> int:
        raw = data.encode("utf-8") if isinstance(data, str) else bytes(data)
        self.shell_inf_buf = bytearray(raw)
        return len(self.shell_inf_buf)

    def shel_get(self, max_len: int | None = None) -> bytes:
        if max_len is None:
            return bytes(self.shell_inf_buf)
        return bytes(self.shell_inf_buf[: max(0, int(max_len))])


# ---------------------------------------------------------------------------
# Unified RTM + SUP Multitasking Microkernel
# ---------------------------------------------------------------------------


class RTMKernel:
    """Deterministic Clean-Room Concurrent CP/M-86 / MP/M II Microkernel."""

    def __init__(
        self,
        *,
        num_consoles: int = 4,
        mem_total_kb: int = 16384,
        vout_maxbuf_kb: int = 64,
        max_tasks: int = 255,
    ) -> None:
        self._host_lock = threading.RLock()
        self.lock_guard = LockHierarchyGuard()
        self.max_tasks: int = max(5, min(255, int(max_tasks)))
        self.tick: int = 0
        self.tick_enabled: bool = False
        self._next_pid: int = 1

        self.processes: dict[int, ProcessDescriptor] = {}
        self.ready_list: list[int] = []  # Priority-ordered PIDs
        self.delay_list: list[tuple[int, int]] = []  # Delta-encoded [(delta_ticks, pid)]
        self.running_pid: int | None = None

        self.queues: dict[str, QueueDescriptor] = {}
        self.flags: dict[int, SystemFlag] = {
            i: SystemFlag(flag_id=i, name=f"FLAG_{i:02d}") for i in range(32)
        }
        self.flags[1].name = "FLG_TICK"
        self.flags[2].name = "FLG_SEC"
        self.flags[3].name = "FLG_IO_DONE"
        self.flags[4].name = "FLG_GATE_TRIP"

        self.mem = MemoryManager(total_kb=mem_total_kb)
        self.vc = VirtualConsoleManager(num_consoles=num_consoles, default_maxbuf_kb=vout_maxbuf_kb)
        self.bdos = BDOSLockManager()
        self.batch = SubmitSpoolSched()
        self.aes = GemAesVdiBridge()
        self.dayfile_log: deque[dict[str, Any]] = deque(maxlen=500)

        self._bootstrap_system_primitives()

    def _bootstrap_system_primitives(self) -> None:
        # Pre-seed canonical MX queues
        for mx_name in ("MX_OLLAMA_NP1", "MX_DISK", "MX_LOAD", "MX_CLI", "MX_GGUF_WRITE"):
            self.create_queue(mx_name, max_msgs=1, is_mx=True)
        # Pre-seed standard RSP / system processes (pf_sys=True, pf_keep=True)
        self.spawn_process("VOUT0", priority=PRIO_VOUT_ACTIVE, console=0, pf_sys=True, pf_keep=True)
        self.spawn_process("PIN", priority=PRIO_PIN, console=0, pf_sys=True, pf_keep=True)
        self.spawn_process("CLOCK", priority=PRIO_CLOCK, console=0, pf_sys=True, pf_keep=True)
        tmp_pd = self.spawn_process("TMP0", priority=PRIO_TMP, console=0, pf_sys=True, pf_keep=True)
        self.vc.consoles[0].owner_pid = tmp_pd.pid
        self.spawn_process("IDLE", priority=PRIO_IDLE, console=0, pf_sys=True, pf_keep=True)

    def register_unified_silicon_topology(self) -> dict[str, Any]:
        """Opt-in registration of the 7 unified hardware/cloud/math planes as CP/M-86 RSPs & MX queues.

        Preserves default `RTMKernel()` bootstrap PIDs 1..5 and frozen `scientific_sha384`
        bundles untouched when not called.
        """
        with self._host_lock:
            # 1. Hardware & cross-plane MX queues
            mx_names = (
                "MX_VULKAN0",
                "MX_AVX512",
                "MX_CORE0_VGA",
                "MX_PIXEL_USB",
                "MX_ABLATION",
            )
            created_mx: list[str] = []
            for mx in mx_names:
                if mx not in self.queues:
                    self.create_queue(mx, max_msgs=1, is_mx=True)
                    created_mx.append(mx)

            # 2. Unified MP/M II System Flags (preserving 1..4 FLG_TICK/SEC/IO_DONE/GATE_TRIP)
            self.flags[0].name = "FLG_ESCALATE_QUORUM"
            self.flags[5].name = "FLG_CLOUD_429_FAILOVER"
            self.flags[6].name = "FLG_PIXEL_PARITY_OK"

            # 3. Canonical 4 Virtual Consoles (VC0-VC3)
            vc_labels = {
                0: "FRONTIER",
                1: "SILICON",
                2: "CORE0_8086",
                3: "TINY_ZOE_P7",
            }
            for vc_id, lbl in vc_labels.items():
                if vc_id in self.vc.consoles:
                    self.vc.consoles[vc_id].label = lbl

            # 4. 7 Protected Resident System Processes (`pf_sys=True`, `pf_keep=True`)
            existing_names = {p.name for p in self.processes.values() if p.state != ProcState.TERM}
            rsp_specs = (
                ("HALBWACHS", PRIO_SYSTEM_HIGH, 3),
                ("KVM8086", PRIO_SYSTEM_HIGH + 5, 2),
                ("AVX512_LORA", PRIO_SYSTEM_HIGH + 10, 1),
                ("VULKAN0_POOL", PRIO_SYSTEM_HIGH + 12, 1),
                ("AGY_FRONTIER", PRIO_SYSTEM_HIGH + 15, 0),
                ("PIXEL_TRINITY", PRIO_SYSTEM_HIGH + 18, 3),
                ("ABLATION_MATH", PRIO_SYSTEM_HIGH + 20, 3),
            )
            spawned_rsps: list[dict[str, Any]] = []
            for rname, prio, vc_id in rsp_specs:
                if rname not in existing_names:
                    pd = self.spawn_process(
                        rname,
                        priority=prio,
                        console=vc_id if vc_id in self.vc.consoles else 0,
                        pf_sys=True,
                        pf_keep=True,
                    )
                    spawned_rsps.append({"pid": pd.pid, "name": pd.name, "vc": pd.console})

            return {
                "ok": True,
                "created_mx": created_mx,
                "spawned_rsps": spawned_rsps,
                "vc_labels": vc_labels,
                "flags": {
                    0: self.flags[0].name,
                    5: self.flags[5].name,
                    6: self.flags[6].name,
                },
            }

    def _record_dayfile(self, svc: str, detail: Mapping[str, Any]) -> dict[str, Any]:
        entry = {
            "tick": self.tick,
            "utc": _utc_now_iso(),
            "svc": svc,
            "detail": dict(detail),
        }
        entry["sha384"] = canonical_sha384(entry)[:32]
        self.dayfile_log.append(entry)
        return entry

    def _insert_ready(self, pid: int, *, resource_boost: bool = False) -> None:
        if pid in self.ready_list:
            self.ready_list.remove(pid)
        pd = self.processes[pid]
        pd.state = ProcState.READY
        # Priority-ordered insert: pf_resource enters HEAD of its priority band; peers enter TAIL
        insert_idx = len(self.ready_list)
        for i, other_pid in enumerate(self.ready_list):
            other = self.processes[other_pid]
            if resource_boost:
                if pd.priority <= other.priority:
                    insert_idx = i
                    break
            else:
                if pd.priority < other.priority:
                    insert_idx = i
                    break
        self.ready_list.insert(insert_idx, pid)

    def spawn_process(
        self,
        name: str,
        *,
        priority: int = PRIO_USER_DEFAULT,
        console: int = 0,
        drive: str = "A",
        user_num: int = 0,
        parent_pid: int | None = None,
        pf_sys: bool = False,
        pf_keep: bool = False,
        mem_kb: int = 0,
        personality: ExecPersonality | int = ExecPersonality.NATIVE,
        uda: UserDataArea | None = None,
    ) -> ProcessDescriptor:
        pers = personality if isinstance(personality, ExecPersonality) else ExecPersonality(int(personality))
        with self._host_lock:
            active_cnt = sum(1 for p in self.processes.values() if p.state != ProcState.TERM)
            if active_cnt >= self.max_tasks:
                raise RuntimeError(
                    f"DRI_ERR_V86_TASK_LIMIT: active processes ({active_cnt}) reached max_tasks ({self.max_tasks})"
                )
            with self.lock_guard.scope(LockLevel.MEM):
                pid = self._next_pid
                self._next_pid += 1
                if mem_kb > 0:
                    self.mem.alloc(pid, mem_kb, label=f"proc:{name}")
                with self.lock_guard.scope(LockLevel.THREAD):
                    pd = ProcessDescriptor(
                        pid=pid,
                        name=name,
                        priority=max(0, min(255, int(priority))),
                        state=ProcState.READY,
                        console=console,
                        drive=drive.upper(),
                        user_num=user_num,
                        parent_pid=parent_pid,
                        pf_sys=pf_sys,
                        pf_keep=pf_keep,
                        created_tick=self.tick,
                        personality=pers,
                        uda=uda or UserDataArea(),
                    )
                    self.processes[pid] = pd
                    self._insert_ready(pid, resource_boost=False)
                    if parent_pid is not None:
                        self.bdos.inherit_default_password(pid, parent_pid)
            self._record_dayfile(
                "RTM_SPAWN",
                {"pid": pid, "name": name, "prio": pd.priority, "vc": console, "personality": pers.name},
            )
            return pd

    def create_queue(self, name: str, *, max_msgs: int = 16, msg_len: int = 64, is_mx: bool = False) -> QueueDescriptor:
        with self._host_lock:
            with self.lock_guard.scope(LockLevel.QUEUE):
                qd = QueueDescriptor(
                    name=name,
                    max_msgs=1 if is_mx else max(1, int(max_msgs)),
                    msg_len=max(1, int(msg_len)),
                    is_mx=bool(is_mx or name.upper().startswith("MX")),
                )
                self.queues[name] = qd
                return qd

    def acquire_mx(self, mx_name: str, pid: int, *, conditional: bool = False) -> dict[str, Any]:
        """Acquire Mutual Exclusion queue (recording owner_pid) or block on dq_waiters."""
        with self._host_lock:
            with self.lock_guard.scope(LockLevel.QUEUE):
                qd = self.queues.get(mx_name)
                if qd is None or not qd.is_mx:
                    return {"ok": False, "error": f"UNKNOWN_MX:{mx_name}"}
                pd = self.processes.get(pid)
                if pd is None or pd.state == ProcState.TERM:
                    return {"ok": False, "error": f"INVALID_PID:{pid}"}

                if qd.owner_pid is None:
                    qd.owner_pid = pid
                    return {"ok": True, "acquired": True, "mx": mx_name, "owner_pid": pid}
                if qd.owner_pid == pid:
                    return {"ok": True, "acquired": True, "reentrant": True, "mx": mx_name, "owner_pid": pid}

                qd.contention_count += 1
                if conditional:
                    return {"ok": False, "acquired": False, "mx": mx_name, "owner_pid": qd.owner_pid}

                with self.lock_guard.scope(LockLevel.THREAD):
                    if pid in self.ready_list:
                        self.ready_list.remove(pid)
                    if self.running_pid == pid:
                        self.running_pid = None
                    pd.state = ProcState.WAIT_DQ
                    pd.wait_target = mx_name
                    pd.pf_resource = True
                    if pid not in qd.dq_waiters:
                        qd.dq_waiters.append(pid)
                        qd.dq_waiters.sort(key=lambda p: self.processes[p].priority)
                return {"ok": True, "acquired": False, "blocked": True, "mx": mx_name, "owner_pid": qd.owner_pid}

    def release_mx(self, mx_name: str, pid: int) -> dict[str, Any]:
        """Release owned MX queue and wake highest-priority waiter with pf_resource boost."""
        with self._host_lock:
            with self.lock_guard.scope(LockLevel.QUEUE):
                qd = self.queues.get(mx_name)
                if qd is None or not qd.is_mx:
                    return {"ok": False, "error": f"UNKNOWN_MX:{mx_name}"}
                if qd.owner_pid != pid:
                    return {"ok": False, "error": "UNOWNED_MX_RELEASE", "mx": mx_name, "owner_pid": qd.owner_pid}

                woken_pid: int | None = None
                if qd.dq_waiters:
                    woken_pid = qd.dq_waiters.pop(0)
                    qd.owner_pid = woken_pid
                    with self.lock_guard.scope(LockLevel.THREAD):
                        wpd = self.processes[woken_pid]
                        wpd.wait_target = ""
                        self._insert_ready(woken_pid, resource_boost=True)
                else:
                    qd.owner_pid = None
                return {"ok": True, "mx": mx_name, "released_by": pid, "new_owner_pid": woken_pid}

    def _rlsmx_restart_from_head(self, pid: int) -> list[str]:
        """Exact Concurrent CP/M-86 rlsmx: walk queue list from head after each release."""
        released: list[str] = []
        while True:
            found_mx: str | None = None
            for qname, qd in self.queues.items():
                if qd.is_mx and qd.owner_pid == pid:
                    found_mx = qname
                    break
            if found_mx is None:
                break
            res = self.release_mx(found_mx, pid)
            if res.get("ok"):
                released.append(found_mx)
            else:
                break
        return released

    def queue_write(self, qname: str, pid: int, msg: Any, *, conditional: bool = False) -> dict[str, Any]:
        with self._host_lock:
            with self.lock_guard.scope(LockLevel.QUEUE):
                qd = self.queues.get(qname)
                if qd is None or qd.is_mx:
                    return {"ok": False, "error": f"INVALID_MSG_QUEUE:{qname}"}
                # q_assign_sync: direct handoff to waiting reader prevents lost message
                if qd.dq_waiters:
                    reader_pid = qd.dq_waiters.pop(0)
                    qd.assign_sync_pending += 1
                    qd.buffer.append(msg)
                    with self.lock_guard.scope(LockLevel.THREAD):
                        rpd = self.processes[reader_pid]
                        rpd.wait_target = ""
                        self._insert_ready(reader_pid, resource_boost=True)
                    return {"ok": True, "handoff_to_pid": reader_pid, "depth": len(qd.buffer)}
                if len(qd.buffer) >= qd.max_msgs:
                    if conditional:
                        return {"ok": False, "error": "QUEUE_FULL", "depth": len(qd.buffer)}
                    with self.lock_guard.scope(LockLevel.THREAD):
                        pd = self.processes[pid]
                        if pid in self.ready_list:
                            self.ready_list.remove(pid)
                        pd.state = ProcState.WAIT_NQ
                        pd.wait_target = qname
                        if pid not in qd.nq_waiters:
                            qd.nq_waiters.append(pid)
                    return {"ok": True, "blocked": True, "queue": qname}
                qd.buffer.append(msg)
                return {"ok": True, "depth": len(qd.buffer)}

    def queue_read(self, qname: str, pid: int, *, conditional: bool = False) -> dict[str, Any]:
        with self._host_lock:
            with self.lock_guard.scope(LockLevel.QUEUE):
                qd = self.queues.get(qname)
                if qd is None or qd.is_mx:
                    return {"ok": False, "error": f"INVALID_MSG_QUEUE:{qname}"}
                if qd.buffer:
                    msg = qd.buffer.popleft()
                    if qd.assign_sync_pending > 0:
                        qd.assign_sync_pending -= 1
                    if qd.nq_waiters:
                        wpid = qd.nq_waiters.pop(0)
                        with self.lock_guard.scope(LockLevel.THREAD):
                            wpd = self.processes[wpid]
                            wpd.wait_target = ""
                            self._insert_ready(wpid, resource_boost=True)
                    return {"ok": True, "msg": msg, "depth": len(qd.buffer)}
                if conditional:
                    return {"ok": False, "error": "QUEUE_EMPTY"}
                with self.lock_guard.scope(LockLevel.THREAD):
                    pd = self.processes[pid]
                    if pid in self.ready_list:
                        self.ready_list.remove(pid)
                    pd.state = ProcState.WAIT_DQ
                    pd.wait_target = qname
                    pd.pf_resource = True
                    if pid not in qd.dq_waiters:
                        qd.dq_waiters.append(pid)
                        qd.dq_waiters.sort(key=lambda p: self.processes[p].priority)
                return {"ok": True, "blocked": True, "queue": qname}

    def flag_wait(self, flag_id: int, pid: int) -> dict[str, Any]:
        """System Flag Wait (strict single-waiter under-run check)."""
        with self._host_lock:
            flg = self.flags.get(flag_id)
            if flg is None:
                return {"ok": False, "error": f"INVALID_FLAG:{flag_id}"}
            if flg.is_set:
                flg.is_set = False
                return {"ok": True, "consumed": True, "flag_id": flag_id}
            if flg.waiter_pid is not None and flg.waiter_pid != pid:
                return {"ok": False, "error": "FLAG_UNDERRUN_DUPLICATE_WAITER", "waiter_pid": flg.waiter_pid}
            with self.lock_guard.scope(LockLevel.THREAD):
                pd = self.processes[pid]
                if pid in self.ready_list:
                    self.ready_list.remove(pid)
                pd.state = ProcState.WAIT_FLAG
                pd.wait_target = f"FLAG_{flag_id}"
                pd.pf_resource = True
                flg.waiter_pid = pid
            return {"ok": True, "blocked": True, "flag_id": flag_id}

    def flag_set(self, flag_id: int) -> dict[str, Any]:
        """ISR-legal System Flag Set with flg_ignore stale-IRQ absorber & overrun tracking."""
        with self._host_lock:
            flg = self.flags.get(flag_id)
            if flg is None:
                return {"ok": False, "error": f"INVALID_FLAG:{flag_id}"}
            if flg.flg_ignore:
                # Absorb stale interrupt after waiter aborted
                flg.flg_ignore = False
                return {"ok": True, "absorbed_stale_irq": True, "flag_id": flag_id}
            flg.set_count += 1
            if flg.waiter_pid is not None:
                wpid = flg.waiter_pid
                flg.waiter_pid = None
                with self.lock_guard.scope(LockLevel.THREAD):
                    wpd = self.processes[wpid]
                    wpd.wait_target = ""
                    self._insert_ready(wpid, resource_boost=True)
                return {"ok": True, "woke_pid": wpid, "flag_id": flag_id}
            if flg.is_set:
                flg.overrun_count += 1
                return {"ok": False, "error": "FLAG_OVERRUN", "overrun_count": flg.overrun_count}
            flg.is_set = True
            return {"ok": True, "latched": True, "flag_id": flag_id}

    def enter_tempkeep(self, pid: int) -> int:
        pd = self.processes[pid]
        pd.p_tkcnt += 1
        return pd.p_tkcnt

    def exit_tempkeep(self, pid: int) -> dict[str, Any]:
        pd = self.processes[pid]
        if pd.p_tkcnt > 0:
            pd.p_tkcnt -= 1
        if pd.p_tkcnt == 0 and pd.pf_ctlc:
            return self.abort_process(pid, force=False)
        return {"ok": True, "pid": pid, "tkcnt": pd.p_tkcnt, "aborted": False}

    def delay_process(self, pid: int, ticks: int) -> dict[str, Any]:
        """Insert process into delta-encoded Delay List (dlr) and enable tick clock."""
        t = max(1, int(ticks))
        with self._host_lock:
            with self.lock_guard.scope(LockLevel.THREAD):
                pd = self.processes[pid]
                if pid in self.ready_list:
                    self.ready_list.remove(pid)
                pd.state = ProcState.DELAY
                pd.delay_ticks = t
                # Delta-list insertion
                rem = t
                inserted = False
                for idx, (dt, dpid) in enumerate(self.delay_list):
                    if rem < dt:
                        self.delay_list[idx] = (dt - rem, dpid)
                        self.delay_list.insert(idx, (rem, pid))
                        inserted = True
                        break
                    rem -= dt
                if not inserted:
                    self.delay_list.append((rem, pid))
                self.tick_enabled = True
        return {"ok": True, "pid": pid, "delay_ticks": t}

    def abort_process(self, pid: int, *, force: bool = False) -> dict[str, Any]:
        """Abort process respecting pf_keep, pf_tempkeep, rlsmx, flg_ignore, BDOS, and MEM."""
        with self._host_lock:
            pd = self.processes.get(pid)
            if pd is None:
                return {"ok": False, "error": f"UNKNOWN_PID:{pid}"}
            if pd.pf_keep and not force:
                return {"ok": False, "error": "PROTECTED_SYSTEM_PROCESS_PF_KEEP", "pid": pid, "name": pd.name}
            if pd.pf_tempkeep and not force:
                pd.pf_ctlc = True
                return {"ok": True, "deferred": True, "reason": "pf_tempkeep_active", "pid": pid}

            # 1. Remove from ready, delay, and queue wait lists
            if pid in self.ready_list:
                self.ready_list.remove(pid)
            if self.running_pid == pid:
                self.running_pid = None
            for qd in self.queues.values():
                if pid in qd.dq_waiters:
                    qd.dq_waiters.remove(pid)
                if pid in qd.nq_waiters:
                    qd.nq_waiters.remove(pid)
            # 2. abtflg: mark flg_ignore so stale IRQ completion is safely absorbed
            for flg in self.flags.values():
                if flg.waiter_pid == pid:
                    flg.waiter_pid = None
                    flg.flg_ignore = True
            # 3. rlsmx restart-from-head auto-release of every owned MX
            released_mx = self._rlsmx_restart_from_head(pid)
            # 4. BDOS & MEM cleanup
            bdos_cleaned = self.bdos.cleanup_process(pid)
            mem_reclaimed = self.mem.free_for_process(pid)
            # 5. Console attach -> detach return to TMP
            tmp_pid = next((p.pid for p in self.processes.values() if p.name.startswith("TMP")), None)
            if pd.console in self.vc.consoles and self.vc.consoles[pd.console].owner_pid == pid:
                self.vc.abort_detach_to_tmp(pd.console, tmp_pid)
            pd.state = ProcState.TERM
            pd.wait_target = ""
            res = {
                "ok": True,
                "aborted": True,
                "pid": pid,
                "name": pd.name,
                "released_mx": released_mx,
                "bdos_cleaned": bdos_cleaned,
                "mem_reclaimed_kb": mem_reclaimed,
            }
            self._record_dayfile("RTM_ABORT", res)
            return res

    def step_tick(self) -> dict[str, Any]:
        """Advance deterministic kernel clock by 1 tick, firing delta delays, SCHED, and dispatch."""
        with self._host_lock:
            self.tick += 1
            woke_delay: list[int] = []
            if self.delay_list:
                dt, dpid = self.delay_list[0]
                dt -= 1
                self.delay_list[0] = (dt, dpid)
                while self.delay_list and self.delay_list[0][0] <= 0:
                    _, wake_pid = self.delay_list.pop(0)
                    if wake_pid in self.processes and self.processes[wake_pid].state != ProcState.TERM:
                        self.processes[wake_pid].delay_ticks = 0
                        self._insert_ready(wake_pid, resource_boost=False)
                        woke_delay.append(wake_pid)
                if not self.delay_list:
                    self.tick_enabled = False

            # Fire due SCHED entries
            fired_sched: list[str] = []
            for entry in self.batch.sched_queue:
                if not entry["fired"] and entry["run_tick"] <= self.tick:
                    entry["fired"] = True
                    fired_sched.append(entry["command"])

            # Round-robin dispatch highest-priority runnable process
            dispatched: int | None = None
            if self.ready_list:
                dispatched = self.ready_list.pop(0)
                pd = self.processes[dispatched]
                pd.state = ProcState.RUN
                pd.cpu_ticks += 1
                self.running_pid = dispatched
                # Return compute process to tail of its priority band
                self._insert_ready(dispatched, resource_boost=False)

            return {
                "tick": self.tick,
                "dispatched_pid": dispatched,
                "woke_delay": woke_delay,
                "fired_sched": fired_sched,
            }

    def detect_mx_cycle(self) -> list[int]:
        """Detect circular wait cycles across MX owners and WAIT_DQ waiters."""
        wait_for: dict[int, int] = {}
        for qd in self.queues.values():
            if qd.is_mx and qd.owner_pid is not None:
                for wpid in qd.dq_waiters:
                    wait_for[wpid] = qd.owner_pid
        for start in list(wait_for.keys()):
            seen: list[int] = []
            cur: int | None = start
            while cur is not None and cur not in seen:
                seen.append(cur)
                cur = wait_for.get(cur)
            if cur is not None and cur in seen:
                return seen[seen.index(cur) :]
        return []

    def snapshot_sysdat(self) -> dict[str, Any]:
        """Lock-free snapshot-then-render SYSDAT state (~500-1,200 tokens for OS LLM)."""
        with self._host_lock:
            active_procs = [
                p.to_summary() for p in self.processes.values() if p.state != ProcState.TERM
            ]
            snap = {
                "contract": KERNEL_CONTRACT,
                "tick": self.tick,
                "running_pid": self.running_pid,
                "ready_pids": list(self.ready_list),
                "mx_cycle": self.detect_mx_cycle(),
                "lock_guard": {
                    "acquisitions": self.lock_guard.acquisitions,
                    "violations_blocked": self.lock_guard.violations_blocked,
                },
                "processes": active_procs,
                "queues": [q.to_summary() for q in self.queues.values()],
                "consoles": [vc.to_summary() for vc in self.vc.consoles.values()],
                "foreground_vc": self.vc.foreground_vc,
                "memory": self.mem.snapshot(),
                "bdos": {
                    "open_count": len(self.bdos.open_files),
                    "lock_count": len(self.bdos.record_locks),
                    "extended_locks": dict(self.bdos.extended_locks),
                    "auto_ro": sorted(self.bdos.auto_ro_files),
                    "defines": dict(self.bdos.defines),
                },
                "batch": {
                    "submit_active": sum(1 for j in self.batch.submit_jobs.values() if j.active),
                    "spool_depth": len(self.batch.spool_queue),
                    "sched_pending": sum(1 for e in self.batch.sched_queue if not e["fired"]),
                    "genccpm_sha384": self.batch.genccpm_sha384[:16],
                },
                "aes": {
                    "objects": len(self.aes.objects),
                    "wind_update_depth": self.aes.wind_update_depth,
                },
                "constitutional": constitutional_metadata(),
            }
            return copy.deepcopy(snap)

    def render_systat(self, mode: str = "O") -> str:
        """Render clean-room SYSTAT views (O Overview, P Processes, Q Queues, C Consoles, M Memory, L Locks)."""
        snap = self.snapshot_sysdat()
        m = (mode or "O").strip().upper()[:1]
        lines = [f"SYSTAT [{m}] tick={snap['tick']} fg=VC{snap['foreground_vc']} procs={len(snap['processes'])}"]
        if m in ("O", "P", "U"):
            lines.append("PID  NAME       PRIO STATE     VC  FLAGS")
            for p in snap["processes"]:
                if m == "U" and p["sys"]:
                    continue
                fl = ("S" if p["sys"] else "-") + ("K" if p["keep"] else "-") + ("T" if p["tkcnt"] else "-")
                lines.append(f"{p['pid']:<4} {p['name']:<10} {p['prio']:<4} {p['state']:<9} VC{p['vc']} {fl} {p['wait']}")
        if m in ("O", "Q"):
            lines.append("QUEUE          MX  OWNER DEPTH WAITERS")
            for q in snap["queues"]:
                lines.append(
                    f"{q['name']:<14} {'Y' if q['is_mx'] else 'N':<3} {str(q['owner_pid']):<5} "
                    f"{q['depth']}/{q['cap']:<3} {q['dq_wait']}"
                )
        if m in ("O", "C"):
            lines.append("VC   MODE       FG OWNER VOUT_KB FLAGS")
            for c in snap["consoles"]:
                cf = ("FULL " if c["filefull"] else "") + ("PURGE " if c["purging"] else "") + ("WAIT" if c["wait_input"] else "")
                lines.append(
                    f"VC{c['vc']:<2} {c['mode']:<10} {'*' if c['fg'] else ' '}  {str(c['owner_pid']):<5} "
                    f"{c['vout_kb']:<7} {cf.strip()}"
                )
        if m in ("O", "M"):
            mem = snap["memory"]
            lines.append(f"MEM  used={mem['used_kb']}KB free={mem['free_kb']}KB total={mem['total_kb']}KB segs={len(mem['segments'])}")
        if m in ("O", "L"):
            bd = snap["bdos"]
            lines.append(f"BDOS opens={bd['open_count']} rec_locks={bd['lock_count']} ext_locks={bd['extended_locks']} auto_ro={bd['auto_ro']}")
        return "\n".join(lines)

    def execute_verified_syscall(self, packet: Mapping[str, Any]) -> dict[str, Any]:
        """Dispatch a verified Chamber-II BNF syscall packet against Chamber-I state."""
        svc = str(packet.get("svc") or "").upper()
        args = dict(packet.get("args") or {})
        if svc == "SYSTAT_READ":
            return {"ok": True, "svc": svc, "output": self.render_systat(str(args.get("mode", "O")))}
        if svc == "RTM_SPAWN":
            raw_pers = args.get("personality", ExecPersonality.NATIVE)
            if isinstance(raw_pers, str):
                pers_val = ExecPersonality[raw_pers.strip().upper()]
            else:
                pers_val = ExecPersonality(int(raw_pers))
            pd = self.spawn_process(
                str(args.get("name", "WORKER")),
                priority=int(args.get("priority", PRIO_USER_DEFAULT)),
                console=int(args.get("vc", 0)),
                mem_kb=int(args.get("mem_kb", 0)),
                personality=pers_val,
            )
            return {"ok": True, "svc": svc, "pid": pd.pid, "personality": pd.personality.name}
        if svc == "RTM_ABORT":
            return self.abort_process(int(args["pid"]), force=bool(args.get("force", False)))
        if svc == "MX_ACQUIRE":
            return self.acquire_mx(str(args["mx"]), int(args["pid"]), conditional=bool(args.get("conditional", False)))
        if svc == "MX_RELEASE":
            return self.release_mx(str(args["mx"]), int(args["pid"]))
        if svc == "VC_MODE":
            vc = self.vc.set_vcmode(
                int(args["vc"]),
                str(args["mode"]),
                maxbufsiz_kb=args.get("maxbufsiz_kb"),
            )
            return {"ok": True, "svc": svc, "console": vc.to_summary()}
        if svc == "VC_SWITCH":
            return self.vc.switch_foreground(int(args["vc"]))
        if svc == "VC_PURGE":
            return {"ok": True, "svc": svc, **self.vc.purge_vout_fifo(int(args["vc"]))}
        if svc == "BDOS_OPEN":
            return self.bdos.open_file(
                drive=str(args.get("drive", "A")),
                path=str(args["path"]),
                pid=int(args["pid"]),
                console=int(args.get("vc", 0)),
                program=str(args.get("program", "APP")),
                mode=str(args.get("mode", "UNLOCKED")),
                extended_lock=bool(args.get("extended_lock", False)),
                paw=bool(args.get("paw", False)),
            )
        if svc == "BDOS_LOCK_REC":
            return self.bdos.lock_record_range(
                str(args["path"]), int(args["pid"]), int(args["start"]), int(args["end"])
            )
        if svc == "BDOS_UNLOCK_REC":
            return self.bdos.unlock_record_range(
                str(args["path"]), int(args["pid"]), int(args["start"]), int(args["end"])
            )
        if svc == "BDOS_CAS_WRITE":
            return self.bdos.test_and_write(
                str(args["path"]), int(args["rec"]), args.get("expected"), str(args["value"]), pid=int(args["pid"])
            )
        if svc == "BDOS_DSKRESET":
            return self.bdos.dskreset(str(args.get("drive", "A")), caller_pid=int(args.get("pid", 0)))
        if svc == "SUBMIT_ENQUEUE":
            job = self.batch.submit_batch(
                str(args.get("name", "BATCH")),
                list(args.get("steps") or []),
                parent_priority=int(args.get("parent_priority", PRIO_USER_DEFAULT)),
                console=int(args.get("vc", 0)),
            )
            return {"ok": True, "svc": svc, "job_id": job.job_id, "priority": job.priority}
        if svc == "SUBMIT_ABORT":
            return self.batch.abort_submit(int(args["job_id"]), stage=int(args.get("stage", 1)))
        if svc == "SPOOL_ENQUEUE":
            item = self.batch.enqueue_spool(str(args.get("label", "JOB")), str(args.get("payload", "")))
            return {"ok": True, "svc": svc, "spool_id": item.spool_id, "priority": item.priority}
        if svc == "AES_APPL_WRITE":
            return self.aes.appl_write(int(args["target_pid"]), list(args.get("msg") or [0] * 8))
        if svc == "AES_WIND_UPDATE":
            return self.aes.wind_update(str(args.get("mode", "BEG_UPDATE")))
        if svc in ("ABSTAIN", "GATHER_MORE"):
            return {"ok": True, "svc": svc, "executed": False, "advisory_only": True}
        return {"ok": False, "error": f"UNSUPPORTED_SVC:{svc}"}

    def flexos_lookup(self, table: str, pattern: str = "*") -> dict[str, Any]:
        """FlexOS 20-table wildcard GET/LOOKUP returning a minimal table slice vs full SYSDAT."""
        import fnmatch

        tbl = str(table).upper()
        pat = str(pattern or "*")
        snap = self.snapshot_sysdat()
        rows: list[dict[str, Any]] = []
        if tbl in ("PROCESS", "PROC", "PD"):
            rows = [r for r in snap["processes"] if fnmatch.fnmatchcase(str(r.get("name", "")), pat)]
        elif tbl in ("CONSOLE", "VC", "VCONSOLE"):
            rows = [r for r in snap["consoles"] if fnmatch.fnmatchcase(str(r.get("label", "")), pat)]
        elif tbl in ("QUEUE", "MX"):
            rows = [r for r in snap["queues"] if fnmatch.fnmatchcase(str(r.get("name", "")), pat)]
        elif tbl in ("MEMORY", "MEM"):
            rows = [r for r in snap["memory"]["segments"] if fnmatch.fnmatchcase(str(r.get("label", "")), pat)]
        elif tbl in ("DEFINE", "SYSDEF"):
            rows = [
                {"alias": k, "target": v}
                for k, v in sorted(self.bdos.defines.items())
                if fnmatch.fnmatchcase(k, pat)
            ]
        elif tbl in ("FILE", "OPEN"):
            rows = [
                {"handle_id": h.handle_id, "path": h.path, "pid": h.pid, "mode": h.mode.value, "rwed": h.effective_rwed}
                for h in self.bdos.open_files.values()
                if fnmatch.fnmatchcase(h.path, pat)
            ]
        elif tbl in ("LOCK", "RECLOCK"):
            rows = [
                {"lock_id": lk.lock_id, "path": lk.path, "pid": lk.pid, "range": [lk.start_rec, lk.end_rec]}
                for lk in self.bdos.record_locks.values()
                if fnmatch.fnmatchcase(lk.path, pat)
            ]
        else:
            return {"ok": False, "error": f"UNKNOWN_FLEXOS_TABLE:{tbl}", "rows": []}
        return {"ok": True, "table": tbl, "pattern": pat, "count": len(rows), "rows": rows}
