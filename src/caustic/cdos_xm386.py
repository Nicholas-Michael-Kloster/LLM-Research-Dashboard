"""Pillar 11: Clean-Room Concurrent DOS XM 6.0 / Concurrent DOS 386 2.0-3.0 Engine.

Bit-exact Python mirror of zero-heap C99 `dri_cdos386.{h,c}` covering four
mechanisms orthogonal to Pillars 1-10 and sibling `dri_ccpm31_xios`/`dri_cdos_vmm`:
  - Pillar 11A: MWD (SYSDAT+98H) + MPAD (PD+34H) + INT 67h EMM Interceptor
                (zeroed START/LENGTH discriminator, LIM_MAXSIZE cap, 0x0FFF
                verbatim / 0xFFFF lock guard, IO_MPALLOC/MPFREE/MPSAVE/MPRESTORE,
                PSF_NOBANK pinning, and atomic abort reclamation).
  - Pillar 11B: V386PTR (SYSDAT+C8H) + 1024-byte (8192-port) TSS IOPB +
                16 KiB MP_TABLE (0xFFFF OS/ROM/IO sentinel) + READ_ONLY_MEM_ROOT.
  - Pillar 11C: Sec. 7.6 PCMODE Dual-Dialect Bracketing Guard (F_MULTISEC==1 &
                F_ERRMODE==0xFF) + Absolute Console-Detach Ban + Era 5 CHSET
                (Table 4, 9 .CMD fields) & PIFED (.EXE/.COM Screen 0..5,
                COM1/COM2 -> BANK=OFF auto-lock) Policy Firewall + CONFIDD/CCONFIG.SYS.
  - Pillar 11D: Feb 1989 CSPOOL Exclusive-Owner Priority Spooler (1..10 priorities,
                max 4 concurrent printers, TIME_OUT auto-close, NOT_PRINTER,
                CONFIG.CPL parser, and ^P direct-attach lockout).

Preserves all 7 non-clinical constitutional invariants (`advisory_only=True`,
`clinical_action_authorized=False`, `cure_claim=False`,
`wet_lab_validation_required=True`, `sentience_claimed=False`,
`zoe_clone_claimed=False`, `l5_agi_qualified=False`).
"""
from __future__ import annotations

import ctypes
from dataclasses import dataclass, field
from enum import IntEnum
import os
import pathlib
import random
import shutil
import subprocess
import tempfile
from typing import Any

from .ccpm_kernel import canonical_sha384, constitutional_metadata

CDOS386_CONTRACT = "gem-cdos386-pillar11/v1.0"

# Limits matching dri_cdos386.h
DRI_MAX_PROCS = 32
DRI_CDOS_MAX_MWD = 16
DRI_CDOS_MAX_MPAD = 64
DRI_CDOS_MAX_PAGES = 256
DRI_CDOS_PAGE_RESERVED = 0xFFFF
DRI_CDOS_MWD_LOCK_VERBATIM = 0x0FFF
DRI_CDOS_MWD_LOCK_FULL = 0xFFFF
DRI_CDOS_LIM_DEFAULT_MAX = 64
DRI_CDOS_IOPB_WORDS = 128
DRI_CDOS_IOPB_PORTS = 8192
DRI_CDOS_MAX_RO_RANGES = 16
DRI_CDOS_MAX_SPOOL_JOBS = 32
DRI_CDOS_MAX_PRINTERS = 8
DRI_CDOS_MAX_ACTIVE_PRINTERS = 4
DRI_CDOS_DEFAULT_TIMEOUT_S = 15
DRI_CDOS_DEFAULT_PRIO = 5

# Non-overlapping Pillar 11 error codes (-60..-69)
DRI_OK = 0
DRI_ERR_INVALID = -1
DRI_ERR_FULL = -2
DRI_CDOS_ERR_MWD_LOCKED = -60
DRI_CDOS_ERR_EMM_QUOTA = -61
DRI_CDOS_ERR_MP_RESERVED = -62
DRI_CDOS_ERR_IOPB_TRAP = -63
DRI_CDOS_ERR_RO_WRITE_FAULT = -64
DRI_CDOS_ERR_PCMODE_BRACKET = -65
DRI_CDOS_ERR_PCMODE_DETACHED = -66
DRI_CDOS_ERR_CHSET_PIFED = -67
DRI_CDOS_ERR_SPOOL_OWNED = -68
DRI_CDOS_ERR_SPOOL_FULL = -69

# V386PTR flags
DRI_V386_FLAG_PM_V86 = 0x01
DRI_V386_FLAG_MOVE_SYSDAT = 0x80

# Era 5 CHSET Table 4 9-field flags
DRI_CHSET_BANK = 0x0001
DRI_CHSET_8087_REQ = 0x0002
DRI_CHSET_8087_OPT = 0x0004
DRI_CHSET_SHARED = 0x0008
DRI_CHSET_SUSPEND = 0x0010
DRI_CHSET_MPMLOCK = 0x0020
DRI_CHSET_F1 = 0x0040
DRI_CHSET_F2 = 0x0080
DRI_CHSET_F3 = 0x0100
DRI_CHSET_F4 = 0x0200

# Era 5 PIFED direct port flags
DRI_PIFED_PORT_COM1 = 0x01
DRI_PIFED_PORT_COM2 = 0x02
DRI_PIFED_PORT_LPT1 = 0x04
DRI_PIFED_PORT_LPT2 = 0x08
DRI_PIFED_PORT_LPT3 = 0x10

RESERVED_DOS_CHAR_NAMES = frozenset({"CON", "AUX", "PRN", "CLOCK"})


class SpoolState(IntEnum):
    FREE = 0
    OPEN = 1
    QUEUED = 2
    ACTIVE = 3
    DONE = 4
    STOPPED = 5


@dataclass
class _PyMwd:
    active: bool = False
    start_para: int = 0
    length_para: int = 0
    flags: int = 0
    ref_count: int = 0


@dataclass
class _PyMpad:
    active: bool = False
    pid: int = 0
    nobank: bool = False
    saved_state: bool = False
    start_para: int = 0
    length_para: int = 0
    xios_handle: int = 0
    first_page: int = 0
    page_count: int = 0


@dataclass
class _PyRoRange:
    active: bool = False
    base: int = 0
    size: int = 0


@dataclass
class _PyProcPolicy:
    is_cmd: bool = True
    console_detached: bool = False
    open_cpm_files: int = 0
    multisec_cnt: int = 1
    errmode: int = 0x00
    pcmode_clobbered: bool = False
    pifed_screen_mode: int = 5
    pifed_ports: int = 0
    pifed_idle_yield: bool = False
    is_foreground: bool = True
    on_simple_serial: bool = False
    chset_flags: int = DRI_CHSET_BANK


@dataclass
class _PySpoolJob:
    state: SpoolState = SpoolState.FREE
    pid: int = 0
    printer_id: int = 0
    priority: int = DRI_CDOS_DEFAULT_PRIO
    job_id: int = 0
    idle_sec: int = 0
    bytes_spooled: int = 0
    seq: int = 0


class ConcurrentDos386Engine:
    """Bit-exact Python reference implementation of `dri_cdos386.c`."""

    def __init__(self, npages: int = DRI_CDOS_MAX_PAGES) -> None:
        self.v386_flags: int = DRI_V386_FLAG_PM_V86
        self.lim_enabled: int = 0xFF
        self.lim_maxsize: int = DRI_CDOS_LIM_DEFAULT_MAX
        self.npages: int = (
            DRI_CDOS_MAX_PAGES if (npages <= 0 or npages > DRI_CDOS_MAX_PAGES) else int(npages)
        )
        self.mp_table: list[int] = [0] * DRI_CDOS_MAX_PAGES
        self.mwds: list[_PyMwd] = [_PyMwd() for _ in range(DRI_CDOS_MAX_MWD)]
        self.mpads: list[_PyMpad] = [_PyMpad() for _ in range(DRI_CDOS_MAX_MPAD)]
        self.iopb: list[int] = [0] * DRI_CDOS_IOPB_WORDS
        self.ro_ranges: list[_PyRoRange] = [_PyRoRange() for _ in range(DRI_CDOS_MAX_RO_RANGES)]
        self.procs: list[_PyProcPolicy] = [_PyProcPolicy() for _ in range(DRI_MAX_PROCS)]

        self.spool_running: bool = False
        self.not_printer_mask: int = 0
        self.active_printer_mask: int = 0
        self.default_priority: int = DRI_CDOS_DEFAULT_PRIO
        self.spool_timeout_sec: int = DRI_CDOS_DEFAULT_TIMEOUT_S
        self.next_job_id: int = 1
        self.spool_seq: int = 0
        self.jobs: list[_PySpoolJob] = [_PySpoolJob() for _ in range(DRI_CDOS_MAX_SPOOL_JOBS)]

        self.emm_intercept_allocs: int = 0
        self.emm_abort_reclaims: int = 0
        self.iopb_traps: int = 0
        self.ro_write_faults: int = 0
        self.pcmode_bracket_faults: int = 0
        self.pcmode_detach_faults: int = 0
        self.chset_pifed_faults: int = 0
        self.spool_own_faults: int = 0

    @staticmethod
    def _is_mwd_locked(ref_count: int) -> bool:
        return ref_count in (DRI_CDOS_MWD_LOCK_VERBATIM, DRI_CDOS_MWD_LOCK_FULL)

    # ---------------- Pillar 11A: MWD / MPAD / INT 67h Interceptor ----------------

    def mp_reserve_range(self, start_page: int, count: int) -> int:
        if count <= 0 or start_page < 0 or start_page + count > self.npages:
            return DRI_ERR_INVALID
        for i in range(start_page, start_page + count):
            if self.mp_table[i] not in (0, DRI_CDOS_PAGE_RESERVED):
                return DRI_CDOS_ERR_MP_RESERVED
        for i in range(start_page, start_page + count):
            self.mp_table[i] = DRI_CDOS_PAGE_RESERVED
        return DRI_OK

    def mwd_register(
        self, start_para: int, length_para: int, flags: int, ref_count: int
    ) -> tuple[int, int]:
        if length_para <= 0:
            return DRI_ERR_INVALID, 0
        for i, m in enumerate(self.mwds):
            if not m.active:
                m.active = True
                m.start_para = start_para & 0xFFFF
                m.length_para = length_para & 0xFFFF
                m.flags = flags & 0xFFFF
                m.ref_count = ref_count & 0xFFFF
                return DRI_OK, i
        return DRI_ERR_FULL, 0

    def mwd_attach(self, mwd_id: int) -> int:
        if mwd_id < 0 or mwd_id >= DRI_CDOS_MAX_MWD or not self.mwds[mwd_id].active:
            return DRI_ERR_INVALID
        if self._is_mwd_locked(self.mwds[mwd_id].ref_count):
            return DRI_CDOS_ERR_MWD_LOCKED
        if self.mwds[mwd_id].ref_count >= DRI_CDOS_MWD_LOCK_VERBATIM - 1:
            return DRI_ERR_FULL
        self.mwds[mwd_id].ref_count += 1
        return DRI_OK

    def pid_page_count(self, pid: int) -> int:
        if pid < 0 or pid >= DRI_MAX_PROCS:
            return 0
        tag = pid + 1
        return sum(1 for i in range(self.npages) if self.mp_table[i] == tag)

    def _alloc_mpad(
        self,
        pid: int,
        start_para: int,
        length_para: int,
        xios_handle: int,
        page_count: int,
        nobank: bool,
        is_interceptor: bool,
    ) -> tuple[int, int]:
        if pid < 0 or pid >= DRI_MAX_PROCS or page_count <= 0:
            return DRI_ERR_INVALID, 0
        if is_interceptor and self.lim_enabled == 0:
            return DRI_ERR_INVALID, 0
        if self.pid_page_count(pid) + page_count > self.lim_maxsize:
            return DRI_CDOS_ERR_EMM_QUOTA, 0

        slot = -1
        for i, m in enumerate(self.mpads):
            if not m.active:
                slot = i
                break
        if slot < 0:
            return DRI_ERR_FULL, 0

        run = 0
        first = 0
        for i in range(self.npages):
            if self.mp_table[i] == 0:
                if run == 0:
                    first = i
                run += 1
                if run == page_count:
                    break
            else:
                run = 0
        if run < page_count:
            return DRI_CDOS_ERR_MP_RESERVED, 0

        tag = pid + 1
        for i in range(first, first + page_count):
            self.mp_table[i] = tag

        self.mpads[slot] = _PyMpad(
            active=True,
            pid=pid,
            nobank=bool(nobank),
            saved_state=False,
            start_para=0 if is_interceptor else (start_para & 0xFFFF),
            length_para=0 if is_interceptor else (length_para & 0xFFFF),
            xios_handle=xios_handle & 0xFFFF,
            first_page=first,
            page_count=page_count,
        )
        if is_interceptor:
            self.emm_intercept_allocs += 1
        return DRI_OK, slot

    def io_mpalloc(
        self, pid: int, start_para: int, length_para: int, page_count: int, nobank: bool = False
    ) -> tuple[int, int]:
        if start_para == 0 or length_para == 0:
            return DRI_ERR_INVALID, 0
        return self._alloc_mpad(
            pid, start_para, length_para, 0x1000 + pid, page_count, nobank, False
        )

    def emm_intercept_alloc(self, pid: int, emm_handle: int, page_count: int) -> tuple[int, int]:
        return self._alloc_mpad(pid, 0, 0, emm_handle, page_count, False, True)

    def _release_mpad(self, slot: int) -> None:
        m = self.mpads[slot]
        tag = m.pid + 1
        for i in range(m.first_page, min(self.npages, m.first_page + m.page_count)):
            if self.mp_table[i] == tag:
                self.mp_table[i] = 0
        self.mpads[slot] = _PyMpad()

    def io_mpfree(self, pid: int, mpad_id: int) -> int:
        if mpad_id < 0 or mpad_id >= DRI_CDOS_MAX_MPAD:
            return DRI_ERR_INVALID
        m = self.mpads[mpad_id]
        if not m.active or m.pid != pid:
            return DRI_ERR_INVALID
        if m.start_para == 0 and m.length_para == 0:
            return DRI_ERR_INVALID
        self._release_mpad(mpad_id)
        return DRI_OK

    def emm_intercept_close(self, pid: int, mpad_id: int) -> int:
        if mpad_id < 0 or mpad_id >= DRI_CDOS_MAX_MPAD:
            return DRI_ERR_INVALID
        m = self.mpads[mpad_id]
        if not m.active or m.pid != pid:
            return DRI_ERR_INVALID
        if m.start_para != 0 or m.length_para != 0:
            return DRI_ERR_INVALID
        self._release_mpad(mpad_id)
        return DRI_OK

    def io_mpsave(self, pid: int) -> tuple[int, int]:
        if pid < 0 or pid >= DRI_MAX_PROCS:
            return DRI_ERR_INVALID, 0
        saved = 0
        for m in self.mpads:
            if m.active and m.pid == pid and not m.nobank:
                m.saved_state = True
                saved += 1
        return DRI_OK, saved

    def io_mprestore(self, pid: int) -> tuple[int, int]:
        if pid < 0 or pid >= DRI_MAX_PROCS:
            return DRI_ERR_INVALID, 0
        restored = 0
        for m in self.mpads:
            if m.active and m.pid == pid and m.saved_state:
                m.saved_state = False
                restored += 1
        return DRI_OK, restored

    def abort_reclaim_pid(self, pid: int) -> int:
        if pid < 0 or pid >= DRI_MAX_PROCS:
            return 0
        freed = 0
        for i, m in enumerate(self.mpads):
            if m.active and m.pid == pid:
                freed += m.page_count
                self._release_mpad(i)
        if freed > 0:
            self.emm_abort_reclaims += 1
        return freed

    # ---------------- Pillar 11B: 8192-Port TSS IOPB & READ_ONLY_MEM_ROOT ----------------

    def iopb_set_trap(self, port: int, trap: bool) -> int:
        if port < 0 or port >= DRI_CDOS_IOPB_PORTS:
            return DRI_ERR_INVALID
        w = port >> 6
        b = 1 << (port & 63)
        if trap:
            self.iopb[w] |= b
        else:
            self.iopb[w] &= ~b
        return DRI_OK

    def iopb_check_port(self, port: int) -> int:
        if port < 0 or port >= DRI_CDOS_IOPB_PORTS:
            return DRI_ERR_INVALID
        if self.iopb[port >> 6] & (1 << (port & 63)):
            self.iopb_traps += 1
            return DRI_CDOS_ERR_IOPB_TRAP
        return DRI_OK

    def iopb_scan_word(self, word_idx: int) -> list[int]:
        if word_idx < 0 or word_idx >= DRI_CDOS_IOPB_WORDS:
            return []
        mask = self.iopb[word_idx]
        out: list[int] = []
        base = word_idx << 6
        for bit in range(64):
            if mask & (1 << bit):
                out.append(base + bit)
        return out

    def ro_add_range(self, base: int, size: int) -> tuple[int, int]:
        if size <= 0 or base < 0 or base > (1 << 64) - 1 - size:
            return DRI_ERR_INVALID, 0
        for i, r in enumerate(self.ro_ranges):
            if not r.active:
                r.active = True
                r.base = base
                r.size = size
                return DRI_OK, i
        return DRI_ERR_FULL, 0

    def ro_check_write(self, addr: int, length: int) -> int:
        if length <= 0 or addr < 0 or addr > (1 << 64) - 1 - length:
            return DRI_ERR_INVALID
        end = addr + length
        for r in self.ro_ranges:
            if r.active and addr < (r.base + r.size) and end > r.base:
                self.ro_write_faults += 1
                return DRI_CDOS_ERR_RO_WRITE_FAULT
        return DRI_OK

    # ---------------- Pillar 11C: PCMODE + CHSET/PIFED Policy Gate ----------------

    def proc_configure(
        self,
        pid: int,
        is_cmd: bool,
        chset_flags: int,
        pifed_screen_mode: int,
        pifed_ports: int,
        on_simple_serial: bool,
    ) -> int:
        if pid < 0 or pid >= DRI_MAX_PROCS or pifed_screen_mode < 0 or pifed_screen_mode > 5:
            return DRI_ERR_INVALID
        p = self.procs[pid]
        p.is_cmd = bool(is_cmd)
        p.chset_flags = chset_flags & 0xFFFF
        p.pifed_screen_mode = pifed_screen_mode
        p.pifed_ports = pifed_ports & 0xFF
        p.on_simple_serial = bool(on_simple_serial)
        return DRI_OK

    def proc_set_cpm_state(
        self, pid: int, open_cpm_files: int, multisec_cnt: int, errmode: int, is_foreground: bool
    ) -> int:
        if pid < 0 or pid >= DRI_MAX_PROCS or multisec_cnt < 1 or multisec_cnt > 128:
            return DRI_ERR_INVALID
        p = self.procs[pid]
        p.open_cpm_files = open_cpm_files & 0xFF
        p.multisec_cnt = multisec_cnt
        p.errmode = errmode & 0xFF
        p.is_foreground = bool(is_foreground)
        return DRI_OK

    def proc_detach_console(self, pid: int) -> int:
        if pid < 0 or pid >= DRI_MAX_PROCS:
            return DRI_ERR_INVALID
        self.procs[pid].console_detached = True
        return DRI_OK

    def pcmode_call_int21(self, pid: int) -> int:
        if pid < 0 or pid >= DRI_MAX_PROCS:
            return DRI_ERR_INVALID
        p = self.procs[pid]
        if p.console_detached:
            self.pcmode_detach_faults += 1
            return DRI_CDOS_ERR_PCMODE_DETACHED
        if p.open_cpm_files > 0 and (p.multisec_cnt != 1 or p.errmode != 0xFF):
            self.pcmode_bracket_faults += 1
            return DRI_CDOS_ERR_PCMODE_BRACKET
        p.pcmode_clobbered = True
        return DRI_OK

    def pcmode_restore_cpm(self, pid: int, multisec_cnt: int, errmode: int) -> int:
        if pid < 0 or pid >= DRI_MAX_PROCS or multisec_cnt < 1 or multisec_cnt > 128:
            return DRI_ERR_INVALID
        p = self.procs[pid]
        p.multisec_cnt = multisec_cnt
        p.errmode = errmode & 0xFF
        p.pcmode_clobbered = False
        return DRI_OK

    def validate_policy(self, pid: int, wants_direct_io: bool) -> int:
        if pid < 0 or pid >= DRI_MAX_PROCS:
            return DRI_ERR_INVALID
        p = self.procs[pid]
        if (p.pifed_ports & (DRI_PIFED_PORT_COM1 | DRI_PIFED_PORT_COM2)) and (
            p.chset_flags & DRI_CHSET_BANK
        ):
            self.chset_pifed_faults += 1
            return DRI_CDOS_ERR_CHSET_PIFED
        if p.on_simple_serial and p.pifed_screen_mode != 0:
            self.chset_pifed_faults += 1
            return DRI_CDOS_ERR_CHSET_PIFED
        if wants_direct_io and not p.is_foreground and (
            (p.chset_flags & DRI_CHSET_SUSPEND) or ((not p.is_cmd) and p.pifed_screen_mode == 5)
        ):
            self.chset_pifed_faults += 1
            return DRI_CDOS_ERR_CHSET_PIFED
        return DRI_OK

    # ---------------- Pillar 11D: Feb 1989 CSPOOL Priority Spooler ----------------

    def spool_configure(
        self, not_printer_mask: int, timeout_sec: int = 15, default_priority: int = 5
    ) -> None:
        self.not_printer_mask = not_printer_mask & 0xFF
        self.spool_timeout_sec = DRI_CDOS_DEFAULT_TIMEOUT_S if timeout_sec <= 0 else int(timeout_sec)
        self.default_priority = (
            default_priority if 1 <= default_priority <= 10 else DRI_CDOS_DEFAULT_PRIO
        )

    def _dispatch_spool(self) -> None:
        if not self.spool_running:
            return
        for p in range(DRI_CDOS_MAX_PRINTERS):
            pbit = 1 << p
            if self.not_printer_mask & pbit:
                continue
            if self.active_printer_mask & pbit:
                continue
            if bin(self.active_printer_mask).count("1") >= DRI_CDOS_MAX_ACTIVE_PRINTERS:
                break
            best_idx = -1
            for i, j in enumerate(self.jobs):
                if j.state != SpoolState.QUEUED or j.printer_id != p:
                    continue
                if best_idx < 0 or (j.priority, j.seq) < (
                    self.jobs[best_idx].priority,
                    self.jobs[best_idx].seq,
                ):
                    best_idx = i
            if best_idx >= 0:
                self.jobs[best_idx].state = SpoolState.ACTIVE
                self.active_printer_mask |= pbit

    def spool_start(self) -> int:
        self.spool_running = True
        self._dispatch_spool()
        return DRI_OK

    def spool_quit(self) -> int:
        self.spool_running = False
        for j in self.jobs:
            if j.state in (SpoolState.OPEN, SpoolState.ACTIVE):
                j.state = SpoolState.QUEUED
        self.active_printer_mask = 0
        return DRI_OK

    def spool_check_direct_attach(self, printer_id: int) -> int:
        if printer_id < 0 or printer_id >= DRI_CDOS_MAX_PRINTERS:
            return DRI_ERR_INVALID
        if self.spool_running and not (self.not_printer_mask & (1 << printer_id)):
            self.spool_own_faults += 1
            return DRI_CDOS_ERR_SPOOL_OWNED
        return DRI_OK

    def spool_open_job(
        self, pid: int, printer_id: int, priority: int, initial_bytes: int
    ) -> tuple[int, int]:
        if (
            not self.spool_running
            or pid < 0
            or pid >= DRI_MAX_PROCS
            or printer_id < 0
            or printer_id >= DRI_CDOS_MAX_PRINTERS
        ):
            return DRI_ERR_INVALID, 0
        if self.not_printer_mask & (1 << printer_id):
            return DRI_CDOS_ERR_SPOOL_OWNED, 0
        eff_prio = self.default_priority if priority == 0 else priority
        if eff_prio < 1 or eff_prio > 10:
            return DRI_CDOS_ERR_SPOOL_FULL, 0
        for i, j in enumerate(self.jobs):
            if j.state in (SpoolState.FREE, SpoolState.DONE, SpoolState.STOPPED):
                jid = self.next_job_id
                self.next_job_id += 1
                self.jobs[i] = _PySpoolJob(
                    state=SpoolState.OPEN,
                    pid=pid,
                    printer_id=printer_id,
                    priority=eff_prio,
                    job_id=jid,
                    idle_sec=0,
                    bytes_spooled=initial_bytes,
                    seq=self.spool_seq,
                )
                self.spool_seq += 1
                return DRI_OK, jid
        return DRI_CDOS_ERR_SPOOL_FULL, 0

    def _find_job(self, job_id: int) -> int:
        for i, j in enumerate(self.jobs):
            if j.state != SpoolState.FREE and j.job_id == job_id:
                return i
        return -1

    def spool_close_job(self, job_id: int) -> int:
        idx = self._find_job(job_id)
        if idx < 0 or self.jobs[idx].state != SpoolState.OPEN:
            return DRI_ERR_INVALID
        self.jobs[idx].state = SpoolState.QUEUED
        self.jobs[idx].idle_sec = 0
        self._dispatch_spool()
        return DRI_OK

    def spool_set_priority(self, job_id: int, priority: int) -> int:
        if priority < 1 or priority > 10:
            return DRI_CDOS_ERR_SPOOL_FULL
        idx = self._find_job(job_id)
        if idx < 0 or self.jobs[idx].state not in (SpoolState.QUEUED, SpoolState.OPEN):
            return DRI_ERR_INVALID
        self.jobs[idx].priority = priority
        return DRI_OK

    def spool_stop_job(self, job_id: int) -> int:
        idx = self._find_job(job_id)
        if idx < 0 or self.jobs[idx].state in (SpoolState.DONE, SpoolState.STOPPED):
            return DRI_ERR_INVALID
        if self.jobs[idx].state == SpoolState.ACTIVE:
            self.active_printer_mask &= ~(1 << self.jobs[idx].printer_id)
        self.jobs[idx].state = SpoolState.STOPPED
        self._dispatch_spool()
        return DRI_OK

    def spool_tick(self, elapsed_sec: int) -> int:
        if not self.spool_running or elapsed_sec <= 0:
            return 0
        timed_out = 0
        for j in self.jobs:
            if j.state == SpoolState.OPEN:
                j.idle_sec += elapsed_sec
                if j.idle_sec >= self.spool_timeout_sec:
                    j.state = SpoolState.QUEUED
                    j.idle_sec = 0
                    timed_out += 1
        if timed_out > 0:
            self._dispatch_spool()
        return timed_out

    def spool_complete_active(self, job_id: int) -> int:
        idx = self._find_job(job_id)
        if idx < 0 or self.jobs[idx].state != SpoolState.ACTIVE:
            return DRI_ERR_INVALID
        self.active_printer_mask &= ~(1 << self.jobs[idx].printer_id)
        self.jobs[idx].state = SpoolState.DONE
        self._dispatch_spool()
        return DRI_OK

    def snapshot(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "contract": CDOS386_CONTRACT,
            "npages": self.npages,
            "lim_maxsize": self.lim_maxsize,
            "reserved_pages": sum(
                1 for i in range(self.npages) if self.mp_table[i] == DRI_CDOS_PAGE_RESERVED
            ),
            "active_mpads": sum(1 for m in self.mpads if m.active),
            "emm_intercept_allocs": self.emm_intercept_allocs,
            "emm_abort_reclaims": self.emm_abort_reclaims,
            "iopb_traps": self.iopb_traps,
            "ro_write_faults": self.ro_write_faults,
            "pcmode_bracket_faults": self.pcmode_bracket_faults,
            "pcmode_detach_faults": self.pcmode_detach_faults,
            "chset_pifed_faults": self.chset_pifed_faults,
            "spool_running": self.spool_running,
            "active_printer_mask": self.active_printer_mask,
            "spool_own_faults": self.spool_own_faults,
            "constitutional": constitutional_metadata(),
        }
        payload["receipt_sha384"] = canonical_sha384(payload)
        return payload


# ---------------- CONFIDD.CMD / CCONFIG.SYS Drive & Non-Banked Registry ----------------


@dataclass(frozen=True)
class ConfiddEntry:
    directive: str  # FIXED-DEVICE, DEVICE, EMM, EEMM, INSTALL
    path: str
    non_banked_global: bool
    assigned_drives: tuple[str, ...] = ()
    char_device_name: str | None = None


class ConfiddDriveAllocator:
    """Implements Concurrent DOS Programmer's Guide Sec. 9.2 + Rel 3.0 `INSTALL=`.

    Assigns block units in `CCONFIG.SYS` file order using `INIT`'s returned
    `NBRUNITS` to the first unused drive letters (skipping permanently linked
    drives such as A:, C:, D: -> assigning B:, E:, F:, G:), rejects overriding
    standard DOS logical char names (`CON`, `AUX`, `PRN`, `CLOCK`), and pins
    Rel 3.0 `INSTALL=` drivers (e.g. `IPX.COM`) into NON-BANKed global memory.
    """

    def __init__(self, permanent_drives: tuple[str, ...] = ("A", "C", "D")) -> None:
        self.used_drives: set[str] = {d.strip().rstrip(":").upper() for d in permanent_drives}
        self.entries: list[ConfiddEntry] = []
        self.lastdrive: str = "E"

    def _allocate_drives(self, n_units: int) -> tuple[str, ...]:
        assigned: list[str] = []
        for code in range(ord("A"), ord("Z") + 1):
            letter = chr(code)
            if letter not in self.used_drives:
                self.used_drives.add(letter)
                assigned.append(f"{letter}:")
                if len(assigned) == n_units:
                    break
        if len(assigned) < n_units:
            raise ValueError("Exhausted drive letters A:-Z:")
        return tuple(assigned)

    def install_driver(
        self,
        directive: str,
        path: str,
        *,
        init_nbrunits: int = 0,
        char_device_name: str | None = None,
    ) -> ConfiddEntry:
        kind = directive.strip().upper()
        if kind not in ("FIXED-DEVICE", "DEVICE", "EMM", "EEMM", "INSTALL"):
            raise ValueError(f"Unsupported CCONFIG.SYS directive: {directive}")
        if kind == "DEVICE" and char_device_name is not None:
            cname = char_device_name.strip().upper()
            if cname in RESERVED_DOS_CHAR_NAMES:
                raise ValueError(f"Cannot override standard DOS logical device: {cname}")
        drives = self._allocate_drives(init_nbrunits) if init_nbrunits > 0 else ()
        entry = ConfiddEntry(
            directive=kind,
            path=path.strip(),
            non_banked_global=(kind == "INSTALL"),
            assigned_drives=drives,
            char_device_name=char_device_name.strip().upper() if char_device_name else None,
        )
        self.entries.append(entry)
        return entry

    def first_network_drive(self) -> str:
        """Rel 3.0 Release Notes p. 2: NetWare mounts at the letter after LASTDRIVE."""
        nxt = ord(self.lastdrive.upper()) + 1
        return f"{chr(min(ord('Z'), nxt))}:"


def parse_config_cpl(text: str) -> dict[str, Any]:
    """Parse Feb 1989 CSPOOL `CONFIG.CPL` (case-sensitive uppercase keywords)."""
    cfg: dict[str, Any] = {
        "TIME_OUT": DRI_CDOS_DEFAULT_TIMEOUT_S,
        "FORMFEED": 12,
        "DEFAULT_PRIORITY": DRI_CDOS_DEFAULT_PRIO,
        "NOFEED_JOBS": [],
        "JOB_PRIORITY": {},
        "NOT_PRINTER": [],
        "CLEAR_SCREEN": [27, 69],
        "HOME_CURSOR": [27, 69],
    }
    tokens = text.split()
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok == "TIME_OUT" and i + 1 < len(tokens):
            cfg["TIME_OUT"] = int(tokens[i + 1])
            i += 2
        elif tok == "FORMFEED" and i + 1 < len(tokens):
            cfg["FORMFEED"] = int(tokens[i + 1])
            i += 2
        elif tok == "DEFAULT_PRIORITY" and i + 1 < len(tokens):
            p = int(tokens[i + 1])
            if not (1 <= p <= 10):
                raise ValueError(f"DEFAULT_PRIORITY out of range 1..10: {p}")
            cfg["DEFAULT_PRIORITY"] = p
            i += 2
        elif tok == "NOFEED_JOBS":
            i += 1
            while i < len(tokens) and tokens[i] != "END_LIST":
                cfg["NOFEED_JOBS"].append(tokens[i])
                i += 1
            i += 1
        elif tok == "JOB_PRIORITY":
            i += 1
            while i + 1 < len(tokens) and tokens[i] != "END_LIST":
                name = tokens[i]
                prio = int(tokens[i + 1])
                if not (1 <= prio <= 10):
                    raise ValueError(f"JOB_PRIORITY out of range 1..10 for {name}: {prio}")
                cfg["JOB_PRIORITY"][name] = prio
                i += 2
            if i < len(tokens) and tokens[i] == "END_LIST":
                i += 1
        elif tok == "NOT_PRINTER":
            i += 1
            while i < len(tokens) and tokens[i] != "END_LIST":
                cfg["NOT_PRINTER"].append(int(tokens[i]))
                i += 1
            i += 1
        elif tok in ("CLEAR_SCREEN", "HOME_CURSOR"):
            key = tok
            seq: list[int] = []
            i += 1
            while i < len(tokens):
                v = int(tokens[i])
                i += 1
                if v == 0:
                    break
                seq.append(v)
            cfg[key] = seq
        else:
            i += 1
    mask = 0
    for pno in cfg["NOT_PRINTER"]:
        if 0 <= pno < DRI_CDOS_MAX_PRINTERS:
            mask |= 1 << pno
    cfg["not_printer_mask"] = mask
    return cfg


# ---------------- C99 ctypes 1,000-Op Lockstep Verifier ----------------


def _find_cdos386_c99_dir() -> pathlib.Path:
    repo_root = pathlib.Path(__file__).resolve().parents[2]
    local_dir = repo_root / "native" / "c99"
    if (local_dir / "dri_cdos386.c").is_file():
        return local_dir
    zoe_dir = repo_root.parent / "Zoe" / "edge_core" / "c"
    if (zoe_dir / "dri_cdos386.c").is_file():
        return zoe_dir
    raise FileNotFoundError("dri_cdos386.c not found in native/c99 or Zoe/edge_core/c")


def verify_cdos386_c99_lockstep(*, ops: int = 1000, seed: int = 20261227) -> dict[str, Any]:
    """Compile C99 `dri_cdos386.c` and run randomized lockstep against `ConcurrentDos386Engine`."""
    c99_dir = _find_cdos386_c99_dir()
    cc = shutil.which("cc") or shutil.which("gcc")
    if not cc:
        return {"ok": False, "error": "C compiler not found", "divergences": 1}

    with tempfile.TemporaryDirectory(prefix="gem_cdos386_lockstep_") as td:
        so_path = pathlib.Path(td) / "libdri_cdos386.so"
        wrap_c = pathlib.Path(td) / "cdos386_wrap.c"
        wrap_c.write_text(
            '#include "dri_cdos386.h"\n'
            "size_t wrap_sizeof_ctx(void) { return sizeof(dri_cdos386_ctx_t); }\n"
            "uint32_t wrap_iopb_traps(const dri_cdos386_ctx_t *c) { return c->iopb_traps; }\n"
            "uint32_t wrap_ro_faults(const dri_cdos386_ctx_t *c) { return c->ro_write_faults; }\n"
            "uint32_t wrap_pc_br(const dri_cdos386_ctx_t *c) { return c->pcmode_bracket_faults; }\n"
            "uint32_t wrap_pc_dt(const dri_cdos386_ctx_t *c) { return c->pcmode_detach_faults; }\n"
            "uint32_t wrap_ch_flt(const dri_cdos386_ctx_t *c) { return c->chset_pifed_faults; }\n"
            "uint8_t  wrap_act_pmask(const dri_cdos386_ctx_t *c) { return c->active_printer_mask; }\n",
            encoding="utf-8",
        )
        subprocess.run(
            [
                cc, "-O2", "-std=c99", "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared",
                f"-I{c99_dir}",
                str(wrap_c),
                str(c99_dir / "dri_cdos386.c"),
                str(c99_dir / "dri_cern_primitives.c"),
                "-o", str(so_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        lib = ctypes.CDLL(str(so_path))
        lib.wrap_sizeof_ctx.restype = ctypes.c_size_t
        c_buf = ctypes.create_string_buffer(int(lib.wrap_sizeof_ctx()))
        c_ptr = ctypes.cast(c_buf, ctypes.c_void_p)

        # Bind C signatures
        lib.dri_cdos386_init.argtypes = [ctypes.c_void_p, ctypes.c_uint16]
        lib.dri_cdos_mp_reserve_range.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16]
        lib.dri_cdos_mp_reserve_range.restype = ctypes.c_int32
        lib.dri_cdos_io_mpalloc.argtypes = [
            ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint16,
            ctypes.c_uint16, ctypes.c_uint8, ctypes.POINTER(ctypes.c_uint32),
        ]
        lib.dri_cdos_io_mpalloc.restype = ctypes.c_int32
        lib.dri_cdos_emm_intercept_alloc.argtypes = [
            ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint16,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        lib.dri_cdos_emm_intercept_alloc.restype = ctypes.c_int32
        lib.dri_cdos_emm_intercept_close.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint32]
        lib.dri_cdos_emm_intercept_close.restype = ctypes.c_int32
        lib.dri_cdos_io_mpfree.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint32]
        lib.dri_cdos_io_mpfree.restype = ctypes.c_int32
        lib.dri_cdos_io_mpsave.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.POINTER(ctypes.c_uint32)]
        lib.dri_cdos_io_mpsave.restype = ctypes.c_int32
        lib.dri_cdos_io_mprestore.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.POINTER(ctypes.c_uint32)]
        lib.dri_cdos_io_mprestore.restype = ctypes.c_int32
        lib.dri_cdos_abort_reclaim_pid.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
        lib.dri_cdos_abort_reclaim_pid.restype = ctypes.c_uint32
        lib.dri_cdos_pid_page_count.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
        lib.dri_cdos_pid_page_count.restype = ctypes.c_uint32
        lib.dri_cdos_iopb_set_trap.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint8]
        lib.dri_cdos_iopb_set_trap.restype = ctypes.c_int32
        lib.dri_cdos_iopb_check_port.argtypes = [ctypes.c_void_p, ctypes.c_uint16]
        lib.dri_cdos_iopb_check_port.restype = ctypes.c_int32
        lib.dri_cdos_ro_add_range.argtypes = [
            ctypes.c_void_p, ctypes.c_uint64, ctypes.c_uint64, ctypes.POINTER(ctypes.c_uint32)
        ]
        lib.dri_cdos_ro_add_range.restype = ctypes.c_int32
        lib.dri_cdos_ro_check_write.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_uint64]
        lib.dri_cdos_ro_check_write.restype = ctypes.c_int32
        lib.dri_cdos_proc_configure.argtypes = [
            ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint16,
            ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
        ]
        lib.dri_cdos_proc_configure.restype = ctypes.c_int32
        lib.dri_cdos_proc_set_cpm_state.argtypes = [
            ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
            ctypes.c_uint8, ctypes.c_uint8,
        ]
        lib.dri_cdos_proc_set_cpm_state.restype = ctypes.c_int32
        lib.dri_cdos_pcmode_call_int21.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
        lib.dri_cdos_pcmode_call_int21.restype = ctypes.c_int32
        lib.dri_cdos_validate_policy.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint8]
        lib.dri_cdos_validate_policy.restype = ctypes.c_int32
        lib.dri_cdos_spool_configure.argtypes = [
            ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint32, ctypes.c_uint8
        ]
        lib.dri_cdos_spool_start.argtypes = [ctypes.c_void_p]
        lib.dri_cdos_spool_start.restype = ctypes.c_int32
        lib.dri_cdos_spool_open_job.argtypes = [
            ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
            ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32),
        ]
        lib.dri_cdos_spool_open_job.restype = ctypes.c_int32
        lib.dri_cdos_spool_close_job.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        lib.dri_cdos_spool_close_job.restype = ctypes.c_int32
        lib.dri_cdos_spool_tick.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        lib.dri_cdos_spool_tick.restype = ctypes.c_uint32
        lib.dri_cdos_spool_complete_active.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        lib.dri_cdos_spool_complete_active.restype = ctypes.c_int32
        for fn in (
            "wrap_iopb_traps", "wrap_ro_faults", "wrap_pc_br", "wrap_pc_dt", "wrap_ch_flt"
        ):
            getattr(lib, fn).argtypes = [ctypes.c_void_p]
            getattr(lib, fn).restype = ctypes.c_uint32
        lib.wrap_act_pmask.argtypes = [ctypes.c_void_p]
        lib.wrap_act_pmask.restype = ctypes.c_uint8

        lib.dri_cdos386_init(c_ptr, 128)
        py = ConcurrentDos386Engine(128)

        # Seed OS/ROM sentinel pages, RO range, and spooler
        assert int(lib.dri_cdos_mp_reserve_range(c_ptr, 0, 12)) == py.mp_reserve_range(0, 12)
        c_rid = ctypes.c_uint32(0)
        assert int(lib.dri_cdos_ro_add_range(c_ptr, 0xF0000, 0x10000, ctypes.byref(c_rid))) == py.ro_add_range(0xF0000, 0x10000)[0]
        lib.dri_cdos_spool_configure(c_ptr, (1 << 3) | (1 << 4), 10, 5)
        py.spool_configure((1 << 3) | (1 << 4), 10, 5)
        lib.dri_cdos_spool_start(c_ptr)
        py.spool_start()

        rng = random.Random(seed)
        divergences = 0
        tracked_mpads: list[tuple[int, int]] = []
        tracked_jobs: list[int] = []

        for step in range(ops):
            op = rng.randrange(12)
            pid = rng.randrange(6)
            if op == 0:
                c_id = ctypes.c_uint32(0)
                pgs = rng.randint(1, 10)
                nb = rng.randrange(2)
                c_rc = int(lib.dri_cdos_io_mpalloc(c_ptr, pid, 0x4000, 0x1000, pgs, nb, ctypes.byref(c_id)))
                py_rc, py_id = py.io_mpalloc(pid, 0x4000, 0x1000, pgs, bool(nb))
                if c_rc != py_rc or (c_rc == 0 and int(c_id.value) != py_id):
                    divergences += 1
                elif c_rc == 0:
                    tracked_mpads.append((pid, py_id))
            elif op == 1:
                c_id = ctypes.c_uint32(0)
                pgs = rng.randint(1, 10)
                c_rc = int(lib.dri_cdos_emm_intercept_alloc(c_ptr, pid, step & 0xFFFF, pgs, ctypes.byref(c_id)))
                py_rc, py_id = py.emm_intercept_alloc(pid, step & 0xFFFF, pgs)
                if c_rc != py_rc or (c_rc == 0 and int(c_id.value) != py_id):
                    divergences += 1
                elif c_rc == 0:
                    tracked_mpads.append((pid, py_id))
            elif op == 2 and tracked_mpads:
                tpid, mid = tracked_mpads[rng.randrange(len(tracked_mpads))]
                if rng.randrange(2) == 0:
                    c_rc = int(lib.dri_cdos_emm_intercept_close(c_ptr, tpid, mid))
                    py_rc = py.emm_intercept_close(tpid, mid)
                else:
                    c_rc = int(lib.dri_cdos_io_mpfree(c_ptr, tpid, mid))
                    py_rc = py.io_mpfree(tpid, mid)
                if c_rc != py_rc:
                    divergences += 1
            elif op == 3:
                c_cnt = ctypes.c_uint32(0)
                if rng.randrange(2) == 0:
                    c_rc = int(lib.dri_cdos_io_mpsave(c_ptr, pid, ctypes.byref(c_cnt)))
                    py_rc, py_cnt = py.io_mpsave(pid)
                else:
                    c_rc = int(lib.dri_cdos_io_mprestore(c_ptr, pid, ctypes.byref(c_cnt)))
                    py_rc, py_cnt = py.io_mprestore(pid)
                if c_rc != py_rc or int(c_cnt.value) != py_cnt:
                    divergences += 1
            elif op == 4:
                c_f = int(lib.dri_cdos_abort_reclaim_pid(c_ptr, pid))
                py_f = py.abort_reclaim_pid(pid)
                if c_f != py_f:
                    divergences += 1
            elif op == 5:
                port = rng.randrange(DRI_CDOS_IOPB_PORTS)
                if rng.randrange(2) == 0:
                    trap = rng.randrange(2)
                    c_rc = int(lib.dri_cdos_iopb_set_trap(c_ptr, port, trap))
                    py_rc = py.iopb_set_trap(port, bool(trap))
                else:
                    c_rc = int(lib.dri_cdos_iopb_check_port(c_ptr, port))
                    py_rc = py.iopb_check_port(port)
                if c_rc != py_rc:
                    divergences += 1
            elif op == 6:
                addr = rng.choice([0xE8000, 0xF0100, 0xFFFF0, 0x100000])
                c_rc = int(lib.dri_cdos_ro_check_write(c_ptr, addr, 32))
                py_rc = py.ro_check_write(addr, 32)
                if c_rc != py_rc:
                    divergences += 1
            elif op == 7:
                is_cmd = rng.randrange(2)
                chf = rng.choice([0, DRI_CHSET_BANK, DRI_CHSET_SUSPEND, DRI_CHSET_BANK | DRI_CHSET_SUSPEND])
                scr = rng.randrange(6)
                prt = rng.choice([0, DRI_PIFED_PORT_COM1, DRI_PIFED_PORT_LPT1])
                ss = rng.randrange(2)
                c_rc = int(lib.dri_cdos_proc_configure(c_ptr, pid, is_cmd, chf, scr, prt, ss))
                py_rc = py.proc_configure(pid, bool(is_cmd), chf, scr, prt, bool(ss))
                if c_rc != py_rc:
                    divergences += 1
                wio = rng.randrange(2)
                if int(lib.dri_cdos_validate_policy(c_ptr, pid, wio)) != py.validate_policy(pid, bool(wio)):
                    divergences += 1
            elif op == 8:
                oc = rng.randrange(3)
                ms = rng.choice([1, 4])
                em = rng.choice([0x00, 0xFF])
                fg = rng.randrange(2)
                lib.dri_cdos_proc_set_cpm_state(c_ptr, pid, oc, ms, em, fg)
                py.proc_set_cpm_state(pid, oc, ms, em, bool(fg))
                if int(lib.dri_cdos_pcmode_call_int21(c_ptr, pid)) != py.pcmode_call_int21(pid):
                    divergences += 1
            elif op == 9:
                prt = rng.randrange(DRI_CDOS_MAX_PRINTERS)
                prio = rng.randint(0, 10)
                c_jid = ctypes.c_uint32(0)
                c_rc = int(lib.dri_cdos_spool_open_job(c_ptr, pid, prt, prio, 256, ctypes.byref(c_jid)))
                py_rc, py_jid = py.spool_open_job(pid, prt, prio, 256)
                if c_rc != py_rc or (c_rc == 0 and int(c_jid.value) != py_jid):
                    divergences += 1
                elif c_rc == 0:
                    tracked_jobs.append(py_jid)
            elif op == 10 and tracked_jobs:
                jid = tracked_jobs[rng.randrange(len(tracked_jobs))]
                if rng.randrange(2) == 0:
                    c_rc = int(lib.dri_cdos_spool_close_job(c_ptr, jid))
                    py_rc = py.spool_close_job(jid)
                else:
                    c_rc = int(lib.dri_cdos_spool_complete_active(c_ptr, jid))
                    py_rc = py.spool_complete_active(jid)
                if c_rc != py_rc:
                    divergences += 1
            elif op == 11:
                dt = rng.randint(1, 12)
                if int(lib.dri_cdos_spool_tick(c_ptr, dt)) != py.spool_tick(dt):
                    divergences += 1

        # Final full-state telemetry parity check
        for p in range(6):
            if int(lib.dri_cdos_pid_page_count(c_ptr, p)) != py.pid_page_count(p):
                divergences += 1
        if int(lib.wrap_iopb_traps(c_ptr)) != py.iopb_traps:
            divergences += 1
        if int(lib.wrap_ro_faults(c_ptr)) != py.ro_write_faults:
            divergences += 1
        if int(lib.wrap_pc_br(c_ptr)) != py.pcmode_bracket_faults:
            divergences += 1
        if int(lib.wrap_pc_dt(c_ptr)) != py.pcmode_detach_faults:
            divergences += 1
        if int(lib.wrap_ch_flt(c_ptr)) != py.chset_pifed_faults:
            divergences += 1
        if int(lib.wrap_act_pmask(c_ptr)) != py.active_printer_mask:
            divergences += 1

    return {
        "contract": CDOS386_CONTRACT,
        "ok": divergences == 0,
        "ops": ops,
        "seed": seed,
        "divergences": divergences,
        "constitutional": constitutional_metadata(),
    }


# ---------------- Live Core-0 Intel VT-x KVM Proof (Concurrent DOS 386) ----------------

_GEM_ARCHIVE_BASE = (
    pathlib.Path(os.environ.get("GEM_ARCHIVE_ROOT", "").strip()).expanduser()
    if os.environ.get("GEM_ARCHIVE_ROOT", "").strip()
    else pathlib.Path.home() / ".local" / "share" / "gem-bicameral-os" / "archives"
)

CDOS386_DEFAULT_IMAGES: dict[str, str] = {
    "cdos386_20": str(_GEM_ARCHIVE_BASE / "DigitalResearch/Concurrent_DOS/5inch/Concurrent_DOS_386_2.0/C38620_1.IMD"),
    "cdos386_30": (
        str(_GEM_ARCHIVE_BASE / "DigitalResearch/Concurrent_DOS/3inch/Concurrent_DOS_386_3.0.zip")
        + "::Concurrent_DOS_386_3.0/C38630_1.IMD"
    ),
}


def run_cdos386_kvm_boot_proof(
    floppy_a: str | pathlib.Path | None = None,
    *,
    variant: str = "cdos386_20",
    boot_wait_s: float = 5.0,
    allow_tcg: bool = False,
    pin_core0: bool = True,
    screendump_path: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Run an ephemeral Core-0 Intel VT-x KVM boot proof of Concurrent DOS 386 with SHA-384 receipt.

    Boots on 4 MiB RAM (`2x2 MiB` hugepages) using `-snapshot` on an ephemeral `/tmp` copy
    so the source archive remains strictly read-only. Verifies 80386 protected mode
    (`CR0.PE == 1`) and hardware paging (`CR0.PG == 1`, e.g. `CR0=0x80000011`) alongside the
    live Row-25 Concurrent status line (`RUNMENU` / `Prn=0`).
    """
    from .ccpm_kvm_harness import (
        KVM_HARNESS_CONTRACT,
        RealModeGuestConfig,
        RealModeKvmGuest,
        probe_realmode_kvm_host,
    )

    target = str(floppy_a or CDOS386_DEFAULT_IMAGES.get(variant, CDOS386_DEFAULT_IMAGES["cdos386_20"]))
    host = probe_realmode_kvm_host()
    if not allow_tcg and not host["realmode_kvm_ready"]:
        return {
            "contract": KVM_HARNESS_CONTRACT,
            "ok": False,
            "variant": variant,
            "error": "Intel VT-x KVM not ready on this host",
            "host": host,
            "constitutional": constitutional_metadata(),
        }

    cfg = RealModeGuestConfig(
        floppy_a=target,
        memory_mb=4,
        pin_core0=pin_core0,
        use_hugepages=True,
        allow_tcg=allow_tcg,
        boot_wait_s=boot_wait_s,
        floppy_readonly=False,  # ephemeral /tmp copy + QEMU -snapshot
    )
    guest = RealModeKvmGuest(cfg)
    start_info = guest.start()
    try:
        cpu_mode = guest.inspect_cpu_mode()
        screen = guest.read_vga_text_screen()
        fb_info: dict[str, Any] | None = None
        if screendump_path is not None:
            fb_info = guest.capture_screendump_ppm(screendump_path)
    finally:
        stop_info = guest.stop()

    boot_unchanged = bool(stop_info["host_boot_proof"]["unchanged"])
    pe_active = bool(cpu_mode.get("pe_protected_mode"))
    pg_active = bool(cpu_mode.get("pg_paging_enabled"))
    lines = screen.get("lines") or []
    seabios_failed = any("Boot failed:" in ln for ln in lines)
    status_line = lines[24] if len(lines) >= 25 else ""
    ok = bool(
        start_info.get("started")
        and boot_unchanged
        and not seabios_failed
        and screen["non_empty_lines"] > 0
        and pe_active
        and pg_active
    )
    report: dict[str, Any] = {
        "contract": CDOS386_CONTRACT,
        "ok": ok,
        "variant": variant,
        "source_image": target,
        "accel": guest.accel_used,
        "memory_mb": cfg.memory_mb,
        "memory_backend": guest.memory_backend_used,
        "pin_core0": pin_core0,
        "protected_mode_verified": pe_active,
        "paging_enabled_verified": pg_active,
        "seabios_boot_failed": seabios_failed,
        "status_line_row25": status_line.strip(),
        "cpu_mode": cpu_mode,
        "disk_a": start_info.get("disk_a"),
        "screen": screen,
        "framebuffer": fb_info,
        "host_boot_proof": stop_info["host_boot_proof"],
        "constitutional": constitutional_metadata(),
    }
    report["receipt_sha384"] = canonical_sha384(report)
    return report

