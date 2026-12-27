"""Clean-Room Pillar 12 Concurrent DOS 386 / XM Runtime, VMM Twin & Dual-Personality Shell.

Provides:
  1. Pure-Python `ConcurrentDosVmm` bit-exact twin of zero-heap C99 `dri_cdos_vmm.{h,c}`:
     - 255-task active bitmap (`task_mask[4]`, bits 0..254) with O(1) lowest-free-bit scan
     - Zero-copy 386 V86 page-table translation (`DRI_V86_MAX_PAGES = 256`, 4 KiB pages)
     - XM EEMS / LIM-EMS 4-board, 512-bank (16 KiB) switcher with 4-slot frame save/restore
     - Live packed `DRI_REG_CDOS_MMU_CTL` control register
  2. `verify_cdos_vmm_c99_lockstep(ops=1000, seed=20261227)` compiling `dri_cdos_vmm.c`
     and verifying 0 divergences across randomized multi-task V86/EEMS/MMU sequences.
  3. `DualPathTranslator`: deterministic bidirectional mapper between DOS hierarchical
     paths (`C:\\GEM\\TRACES\\RUN1.LOG`) and CP/M-86 user areas (`C:3/RUN1.LOG`).
  4. `ConditionalBatchProcessor`: Halbwachs bounded (max 256 steps) batch interpreter
     supporting `SET`, `IF ERRORLEVEL`, `IF EXIST`, `IF a==b`, `GOTO :label`,
     function-key macro expansion (`F1..F10`), and multi-target I/O tee redirection.

Constitutional invariants enforced: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import ctypes
import pathlib
import random
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence

from .ccpm_kernel import constitutional_metadata

CDOS_RUNTIME_CONTRACT: str = "gem-cdos386-runtime/v1.0"

# Pillar 12 ABI constants (mirrored identically from dri_abi.yaml -> dri_kernel_abi.h)
DRI_V86_MAX_TASKS = 255
DRI_V86_MAX_PAGES = 256
DRI_V86_PAGE_BYTES = 4096
DRI_EEMS_MAX_BOARDS = 4
DRI_EEMS_MAX_BANKS = 512
DRI_EEMS_FRAME_SLOTS = 4
DRI_EEMS_BANK_BYTES = 16384
DRI_MGE_MAX_WORKSTATIONS = 5

DRI_OK = 0
DRI_ERR_INVALID = -1
DRI_ERR_FULL = -2
DRI_ERR_V86_PAGE_FAULT = -34
DRI_ERR_V86_TASK_LIMIT = -35
DRI_ERR_EEMS_BANK_FAULT = -36
DRI_ERR_PERSONALITY_DENIED = -37
DRI_ERR_DRNET_AUTH = -38

DRI_PERS_NATIVE_VAL = 0
DRI_PERS_DOS_V86_VAL = 1
DRI_PERS_MGE_GFX_VAL = 2

DRI_CDOS_NO_TASK = 0xFFFF
DRI_CDOS_NO_BANK = -1
DRI_CDOS_NO_MGE_WS = 0xFF

DRI_V86_PTE_PRESENT = 0x01
DRI_V86_PTE_WRITE = 0x02
DRI_V86_PTE_USER = 0x04
DRI_V86_PTE_DIRTY = 0x08
DRI_V86_PTE_EXEC = 0x10

# Register DRI_REG_CDOS_MMU_CTL shifts and masks
DRI_REG_CDOS_MMU_CTL_V86_ENABLE_SHIFT = 0
DRI_REG_CDOS_MMU_CTL_V86_ENABLE_MASK = 0x00000001
DRI_REG_CDOS_MMU_CTL_EEMS_ENABLE_SHIFT = 1
DRI_REG_CDOS_MMU_CTL_EEMS_ENABLE_MASK = 0x00000002
DRI_REG_CDOS_MMU_CTL_PERS_MODE_SHIFT = 2
DRI_REG_CDOS_MMU_CTL_PERS_MODE_MASK = 0x0000000C
DRI_REG_CDOS_MMU_CTL_MGE_ACTIVE_MASK_SHIFT = 4
DRI_REG_CDOS_MMU_CTL_MGE_ACTIVE_MASK_MASK = 0x000001F0
DRI_REG_CDOS_MMU_CTL_SID_TRACE_ENABLE_SHIFT = 9
DRI_REG_CDOS_MMU_CTL_SID_TRACE_ENABLE_MASK = 0x00000200
DRI_REG_CDOS_MMU_CTL_BTREE_AUTO_RECLAIM_SHIFT = 10
DRI_REG_CDOS_MMU_CTL_BTREE_AUTO_RECLAIM_MASK = 0x00000400
DRI_REG_CDOS_MMU_CTL_PAGE_FAULT_CNT_SHIFT = 16
DRI_REG_CDOS_MMU_CTL_PAGE_FAULT_CNT_MASK = 0x00FF0000
DRI_REG_CDOS_MMU_CTL_ACTIVE_TASK_CNT_SHIFT = 24
DRI_REG_CDOS_MMU_CTL_ACTIVE_TASK_CNT_MASK = 0xFF000000


def _word_valid_mask(word_idx: int) -> int:
    return 0x7FFFFFFFFFFFFFFF if word_idx == 3 else 0xFFFFFFFFFFFFFFFF


# ---------------------------------------------------------------------------
# 1. Pure-Python Twin of Zero-Heap C99 `dri_cdos_vmm.{h,c}`
# ---------------------------------------------------------------------------


@dataclass
class _PyV86Pte:
    active: bool = False
    flags: int = 0
    draughts_sq: int = 0
    task_id: int = 0
    virt_page: int = 0
    phys_frame: int = 0


@dataclass
class _PyEemsBank:
    allocated: bool = False
    board_id: int = 0
    owner_task: int = DRI_CDOS_NO_TASK


@dataclass
class _PyCdosTask:
    active: bool = False
    personality: int = DRI_PERS_NATIVE_VAL
    v86_mode: bool = False
    mge_ws_id: int = DRI_CDOS_NO_MGE_WS
    eems_frames: list[int] = field(default_factory=lambda: [DRI_CDOS_NO_BANK] * DRI_EEMS_FRAME_SLOTS)
    mapped_pages: int = 0
    page_faults: int = 0
    bank_faults: int = 0


class ConcurrentDosVmm:
    """Bit-exact pure-Python twin of C99 `dri_cdos_vmm.{h,c}`."""

    def __init__(self) -> None:
        self.task_mask: list[int] = [0, 0, 0, 0]
        self.active_task: int = DRI_CDOS_NO_TASK
        self.v86_enable: int = 1
        self.eems_enable: int = 1
        self.mge_active_mask: int = 0
        self.sid_trace_enable: int = 0
        self.btree_auto_reclaim: int = 0
        self.mmu_ctl_reg: int = 0

        self.page_fault_count: int = 0
        self.bank_fault_count: int = 0
        self.personality_denials: int = 0
        self.context_switches: int = 0
        self.mapped_pte_count: int = 0
        self.eems_allocated_count: int = 0

        self.eems_active_frames: list[int] = [DRI_CDOS_NO_BANK] * DRI_EEMS_FRAME_SLOTS
        self.tasks: list[_PyCdosTask] = [_PyCdosTask() for _ in range(DRI_V86_MAX_TASKS)]
        self.ptes: list[_PyV86Pte] = [_PyV86Pte() for _ in range(DRI_V86_MAX_PAGES)]
        self.eems_banks: list[_PyEemsBank] = [_PyEemsBank() for _ in range(DRI_EEMS_MAX_BANKS)]
        self.sync_mmu_ctl()

    def _task_active(self, task_id: int) -> bool:
        if task_id < 0 or task_id >= DRI_V86_MAX_TASKS:
            return False
        w = task_id >> 6
        b = task_id & 63
        return bool((self.task_mask[w] >> b) & 1)

    def task_count(self) -> int:
        return sum((self.task_mask[w] & _word_valid_mask(w)).bit_count() for w in range(4))

    def task_is_active(self, task_id: int) -> bool:
        return self._task_active(task_id)

    def scan_active_tasks(self) -> list[int]:
        out: list[int] = []
        for w in range(4):
            word = self.task_mask[w] & _word_valid_mask(w)
            while word:
                lsb = word & -word
                bit = lsb.bit_length() - 1
                out.append(w * 64 + bit)
                word &= word - 1
        return out

    def sync_mmu_ctl(self) -> int:
        pers = DRI_PERS_NATIVE_VAL
        if self._task_active(self.active_task):
            pers = self.tasks[self.active_task].personality
        faults = min(255, self.page_fault_count)
        active_cnt = min(255, self.task_count())

        reg = 0
        reg |= ((1 if self.v86_enable else 0) << DRI_REG_CDOS_MMU_CTL_V86_ENABLE_SHIFT) & DRI_REG_CDOS_MMU_CTL_V86_ENABLE_MASK
        reg |= ((1 if self.eems_enable else 0) << DRI_REG_CDOS_MMU_CTL_EEMS_ENABLE_SHIFT) & DRI_REG_CDOS_MMU_CTL_EEMS_ENABLE_MASK
        reg |= (pers << DRI_REG_CDOS_MMU_CTL_PERS_MODE_SHIFT) & DRI_REG_CDOS_MMU_CTL_PERS_MODE_MASK
        reg |= ((self.mge_active_mask & 0x1F) << DRI_REG_CDOS_MMU_CTL_MGE_ACTIVE_MASK_SHIFT) & DRI_REG_CDOS_MMU_CTL_MGE_ACTIVE_MASK_MASK
        reg |= ((1 if self.sid_trace_enable else 0) << DRI_REG_CDOS_MMU_CTL_SID_TRACE_ENABLE_SHIFT) & DRI_REG_CDOS_MMU_CTL_SID_TRACE_ENABLE_MASK
        reg |= ((1 if self.btree_auto_reclaim else 0) << DRI_REG_CDOS_MMU_CTL_BTREE_AUTO_RECLAIM_SHIFT) & DRI_REG_CDOS_MMU_CTL_BTREE_AUTO_RECLAIM_MASK
        reg |= (faults << DRI_REG_CDOS_MMU_CTL_PAGE_FAULT_CNT_SHIFT) & DRI_REG_CDOS_MMU_CTL_PAGE_FAULT_CNT_MASK
        reg |= (active_cnt << DRI_REG_CDOS_MMU_CTL_ACTIVE_TASK_CNT_SHIFT) & DRI_REG_CDOS_MMU_CTL_ACTIVE_TASK_CNT_MASK
        self.mmu_ctl_reg = reg & 0xFFFFFFFF
        return self.mmu_ctl_reg

    def set_ctl_flags(
        self,
        v86_enable: int | bool,
        eems_enable: int | bool,
        mge_active_mask: int,
        sid_trace_enable: int | bool,
        btree_auto_reclaim: int | bool,
    ) -> int:
        if (int(mge_active_mask) & ~0x1F) != 0:
            return DRI_ERR_INVALID
        self.v86_enable = 1 if v86_enable else 0
        self.eems_enable = 1 if eems_enable else 0
        self.mge_active_mask = int(mge_active_mask) & 0x1F
        self.sid_trace_enable = 1 if sid_trace_enable else 0
        self.btree_auto_reclaim = 1 if btree_auto_reclaim else 0
        self.sync_mmu_ctl()
        return DRI_OK

    def personality_check(self, task_id: int, required_personality: int) -> int:
        if not self._task_active(task_id):
            return DRI_ERR_INVALID
        req = int(required_personality)
        if req < 0 or req > DRI_PERS_MGE_GFX_VAL or self.tasks[task_id].personality != req:
            self.personality_denials += 1
            return DRI_ERR_PERSONALITY_DENIED
        return DRI_OK

    def task_alloc(self, personality: int = DRI_PERS_DOS_V86_VAL) -> tuple[int, int]:
        pers = int(personality)
        if pers < 0 or pers > DRI_PERS_MGE_GFX_VAL:
            self.personality_denials += 1
            return DRI_ERR_PERSONALITY_DENIED, DRI_CDOS_NO_TASK

        for w in range(4):
            valid = _word_valid_mask(w)
            free_word = (~self.task_mask[w]) & valid
            if free_word:
                lsb = free_word & -free_word
                bit = lsb.bit_length() - 1
                tid = w * 64 + bit
                self.task_mask[w] |= 1 << bit
                self.tasks[tid] = _PyCdosTask(
                    active=True,
                    personality=pers,
                    v86_mode=(pers == DRI_PERS_DOS_V86_VAL),
                    mge_ws_id=DRI_CDOS_NO_MGE_WS,
                    eems_frames=[DRI_CDOS_NO_BANK] * DRI_EEMS_FRAME_SLOTS,
                )
                self.sync_mmu_ctl()
                return DRI_OK, tid
        return DRI_ERR_V86_TASK_LIMIT, DRI_CDOS_NO_TASK

    def task_free(self, task_id: int) -> int:
        if not self._task_active(task_id):
            return DRI_ERR_INVALID

        for i, p in enumerate(self.ptes):
            if p.active and p.task_id == task_id:
                self.ptes[i] = _PyV86Pte()
                if self.mapped_pte_count > 0:
                    self.mapped_pte_count -= 1

        for b in self.eems_banks:
            if b.allocated and b.owner_task == task_id:
                b.allocated = False
                b.board_id = 0
                b.owner_task = DRI_CDOS_NO_TASK
                if self.eems_allocated_count > 0:
                    self.eems_allocated_count -= 1

        if self.active_task == task_id:
            self.active_task = DRI_CDOS_NO_TASK
            self.eems_active_frames = [DRI_CDOS_NO_BANK] * DRI_EEMS_FRAME_SLOTS

        self.tasks[task_id] = _PyCdosTask()
        w = task_id >> 6
        bit = task_id & 63
        self.task_mask[w] &= ~(1 << bit)
        self.sync_mmu_ctl()
        return DRI_OK

    def context_switch(self, next_task_id: int) -> int:
        if not self._task_active(next_task_id):
            return DRI_ERR_INVALID
        if self.active_task == next_task_id:
            self.sync_mmu_ctl()
            return DRI_OK
        if self._task_active(self.active_task):
            self.tasks[self.active_task].eems_frames = list(self.eems_active_frames)
        self.active_task = next_task_id
        self.eems_active_frames = list(self.tasks[next_task_id].eems_frames)
        self.context_switches += 1
        self.sync_mmu_ctl()
        return DRI_OK

    def v86_map_page(
        self,
        task_id: int,
        virt_page: int,
        phys_frame: int,
        flags: int,
        draughts_sq: int = 0,
    ) -> int:
        if not self._task_active(task_id) or not (0 <= draughts_sq <= 32):
            return DRI_ERR_INVALID
        vp = int(virt_page) & 0xFFFF
        pf = int(phys_frame) & 0xFFFFFFFF
        eff_flags = (int(flags) & ~DRI_V86_PTE_DIRTY) | DRI_V86_PTE_PRESENT
        free_slot = -1
        for i, p in enumerate(self.ptes):
            if p.active:
                if p.task_id == task_id and p.virt_page == vp:
                    p.phys_frame = pf
                    p.flags = eff_flags
                    p.draughts_sq = int(draughts_sq)
                    return DRI_OK
            elif free_slot < 0:
                free_slot = i
        if free_slot < 0:
            return DRI_ERR_FULL
        self.ptes[free_slot] = _PyV86Pte(
            active=True,
            flags=eff_flags,
            draughts_sq=int(draughts_sq),
            task_id=task_id,
            virt_page=vp,
            phys_frame=pf,
        )
        self.mapped_pte_count += 1
        self.tasks[task_id].mapped_pages += 1
        return DRI_OK

    def v86_unmap_page(self, task_id: int, virt_page: int) -> int:
        if not self._task_active(task_id):
            return DRI_ERR_INVALID
        vp = int(virt_page) & 0xFFFF
        for i, p in enumerate(self.ptes):
            if p.active and p.task_id == task_id and p.virt_page == vp:
                self.ptes[i] = _PyV86Pte()
                if self.mapped_pte_count > 0:
                    self.mapped_pte_count -= 1
                if self.tasks[task_id].mapped_pages > 0:
                    self.tasks[task_id].mapped_pages -= 1
                return DRI_OK
        return DRI_ERR_V86_PAGE_FAULT

    def v86_translate(self, task_id: int, virt_addr: int, is_write: bool = False) -> tuple[int, int]:
        if not self._task_active(task_id):
            return DRI_ERR_INVALID, 0
        if not self.v86_enable:
            self.page_fault_count += 1
            self.tasks[task_id].page_faults += 1
            self.sync_mmu_ctl()
            return DRI_ERR_V86_PAGE_FAULT, 0

        va = int(virt_addr) & 0xFFFFFFFFFFFFFFFF
        vp = va // DRI_V86_PAGE_BYTES
        off = va % DRI_V86_PAGE_BYTES
        if vp > 0xFFFF:
            self.page_fault_count += 1
            self.tasks[task_id].page_faults += 1
            self.sync_mmu_ctl()
            return DRI_ERR_V86_PAGE_FAULT, 0

        for p in self.ptes:
            if p.active and p.task_id == task_id and p.virt_page == vp and (p.flags & DRI_V86_PTE_PRESENT):
                if is_write and not (p.flags & DRI_V86_PTE_WRITE):
                    self.page_fault_count += 1
                    self.tasks[task_id].page_faults += 1
                    self.sync_mmu_ctl()
                    return DRI_ERR_V86_PAGE_FAULT, 0
                if is_write:
                    p.flags |= DRI_V86_PTE_DIRTY
                return DRI_OK, p.phys_frame * DRI_V86_PAGE_BYTES + off

        self.page_fault_count += 1
        self.tasks[task_id].page_faults += 1
        self.sync_mmu_ctl()
        return DRI_ERR_V86_PAGE_FAULT, 0

    def v86_translate_active(self, virt_addr: int, is_write: bool = False) -> tuple[int, int]:
        if not self._task_active(self.active_task):
            self.page_fault_count += 1
            self.sync_mmu_ctl()
            return DRI_ERR_V86_PAGE_FAULT, 0
        return self.v86_translate(self.active_task, virt_addr, is_write=is_write)

    def eems_alloc_bank(self, task_id: int, board_id: int) -> tuple[int, int]:
        if not self._task_active(task_id):
            return DRI_ERR_INVALID, 0
        if board_id < 0 or board_id >= DRI_EEMS_MAX_BOARDS:
            self.bank_fault_count += 1
            self.tasks[task_id].bank_faults += 1
            return DRI_ERR_EEMS_BANK_FAULT, 0
        for i, b in enumerate(self.eems_banks):
            if not b.allocated:
                b.allocated = True
                b.board_id = int(board_id)
                b.owner_task = task_id
                self.eems_allocated_count += 1
                return DRI_OK, i
        self.bank_fault_count += 1
        self.tasks[task_id].bank_faults += 1
        return DRI_ERR_EEMS_BANK_FAULT, 0

    def eems_free_bank(self, task_id: int, bank_id: int) -> int:
        if not self._task_active(task_id):
            return DRI_ERR_INVALID
        if (
            bank_id < 0
            or bank_id >= DRI_EEMS_MAX_BANKS
            or not self.eems_banks[bank_id].allocated
            or self.eems_banks[bank_id].owner_task != task_id
        ):
            self.bank_fault_count += 1
            self.tasks[task_id].bank_faults += 1
            return DRI_ERR_EEMS_BANK_FAULT

        for s in range(DRI_EEMS_FRAME_SLOTS):
            if self.tasks[task_id].eems_frames[s] == bank_id:
                self.tasks[task_id].eems_frames[s] = DRI_CDOS_NO_BANK
            if self.active_task == task_id and self.eems_active_frames[s] == bank_id:
                self.eems_active_frames[s] = DRI_CDOS_NO_BANK

        b = self.eems_banks[bank_id]
        b.allocated = False
        b.board_id = 0
        b.owner_task = DRI_CDOS_NO_TASK
        if self.eems_allocated_count > 0:
            self.eems_allocated_count -= 1
        return DRI_OK

    def eems_map_frame(self, task_id: int, frame_slot: int, bank_id: int) -> int:
        if not self._task_active(task_id):
            return DRI_ERR_INVALID
        if (
            frame_slot < 0
            or frame_slot >= DRI_EEMS_FRAME_SLOTS
            or bank_id < 0
            or bank_id >= DRI_EEMS_MAX_BANKS
            or not self.eems_banks[bank_id].allocated
            or self.eems_banks[bank_id].owner_task != task_id
        ):
            self.bank_fault_count += 1
            self.tasks[task_id].bank_faults += 1
            return DRI_ERR_EEMS_BANK_FAULT

        self.tasks[task_id].eems_frames[frame_slot] = int(bank_id)
        if self.active_task == task_id:
            self.eems_active_frames[frame_slot] = int(bank_id)
        return DRI_OK

    def eems_unmap_frame(self, task_id: int, frame_slot: int) -> int:
        if not self._task_active(task_id):
            return DRI_ERR_INVALID
        if frame_slot < 0 or frame_slot >= DRI_EEMS_FRAME_SLOTS:
            return DRI_ERR_EEMS_BANK_FAULT
        self.tasks[task_id].eems_frames[frame_slot] = DRI_CDOS_NO_BANK
        if self.active_task == task_id:
            self.eems_active_frames[frame_slot] = DRI_CDOS_NO_BANK
        return DRI_OK

    def eems_translate(self, task_id: int, frame_slot: int, offset_in_bank: int) -> tuple[int, int]:
        if not self._task_active(task_id):
            return DRI_ERR_INVALID, 0
        if (
            not self.eems_enable
            or frame_slot < 0
            or frame_slot >= DRI_EEMS_FRAME_SLOTS
            or offset_in_bank < 0
            or offset_in_bank >= DRI_EEMS_BANK_BYTES
        ):
            self.bank_fault_count += 1
            self.tasks[task_id].bank_faults += 1
            return DRI_ERR_EEMS_BANK_FAULT, 0

        bank_id = (
            self.eems_active_frames[frame_slot]
            if self.active_task == task_id
            else self.tasks[task_id].eems_frames[frame_slot]
        )
        if (
            bank_id < 0
            or bank_id >= DRI_EEMS_MAX_BANKS
            or not self.eems_banks[bank_id].allocated
            or self.eems_banks[bank_id].owner_task != task_id
        ):
            self.bank_fault_count += 1
            self.tasks[task_id].bank_faults += 1
            return DRI_ERR_EEMS_BANK_FAULT, 0

        board_id = self.eems_banks[bank_id].board_id
        phys = (board_id << 24) | (bank_id * DRI_EEMS_BANK_BYTES + int(offset_in_bank))
        return DRI_OK, phys

    def snapshot(self) -> dict[str, Any]:
        return {
            "contract": CDOS_RUNTIME_CONTRACT,
            "active_task": self.active_task,
            "active_task_count": self.task_count(),
            "mmu_ctl_reg": self.mmu_ctl_reg,
            "mmu_ctl_reg_hex": f"0x{self.mmu_ctl_reg:08X}",
            "mapped_pte_count": self.mapped_pte_count,
            "eems_allocated_count": self.eems_allocated_count,
            "eems_active_frames": list(self.eems_active_frames),
            "page_fault_count": self.page_fault_count,
            "bank_fault_count": self.bank_fault_count,
            "personality_denials": self.personality_denials,
            "context_switches": self.context_switches,
            "constitutional": constitutional_metadata(),
        }


def _find_cdos_c99_dir() -> pathlib.Path:
    repo_root = pathlib.Path(__file__).resolve().parents[2]
    local_dir = repo_root / "native" / "c99"
    if (local_dir / "dri_cdos_vmm.c").is_file():
        return local_dir
    raise FileNotFoundError("dri_cdos_vmm.c not found in native/c99")


def verify_cdos_vmm_c99_lockstep(*, ops: int = 1000, seed: int = 20261227) -> dict[str, Any]:
    """Compile C99 `dri_cdos_vmm.c` and run randomized lockstep against `ConcurrentDosVmm`."""
    c99_dir = _find_cdos_c99_dir()
    cc = shutil.which("cc") or shutil.which("gcc")
    if not cc:
        return {"ok": False, "error": "C compiler not found", "divergences": 1}

    with tempfile.TemporaryDirectory(prefix="gem_cdos_vmm_lockstep_") as td:
        so_path = pathlib.Path(td) / "libdri_cdos_vmm.so"
        wrapper_c = pathlib.Path(td) / "cdos_vmm_wrap.c"
        wrapper_c.write_text(
            '#include "dri_cdos_vmm.h"\n'
            "size_t wrap_sizeof_vmm(void) { return sizeof(dri_cdos_vmm_t); }\n"
            "uint32_t wrap_mmu_ctl(const dri_cdos_vmm_t *v) { return v->mmu_ctl_reg; }\n"
            "uint16_t wrap_active_task(const dri_cdos_vmm_t *v) { return v->active_task; }\n"
            "uint32_t wrap_page_faults(const dri_cdos_vmm_t *v) { return v->page_fault_count; }\n"
            "uint32_t wrap_bank_faults(const dri_cdos_vmm_t *v) { return v->bank_fault_count; }\n"
            "uint32_t wrap_pers_denials(const dri_cdos_vmm_t *v) { return v->personality_denials; }\n"
            "uint32_t wrap_ctx_switches(const dri_cdos_vmm_t *v) { return v->context_switches; }\n"
            "uint32_t wrap_pte_cnt(const dri_cdos_vmm_t *v) { return v->mapped_pte_count; }\n"
            "uint32_t wrap_eems_cnt(const dri_cdos_vmm_t *v) { return v->eems_allocated_count; }\n"
            "int16_t  wrap_active_frame(const dri_cdos_vmm_t *v, uint8_t s) { return v->eems_active_frames[s]; }\n",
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
            str(c99_dir / "dri_cdos_vmm.c"),
            str(c99_dir / "dri_cern_primitives.c"),
            "-o",
            str(so_path),
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        lib = ctypes.CDLL(str(so_path))

        lib.wrap_sizeof_vmm.restype = ctypes.c_size_t
        vmm_sz = int(lib.wrap_sizeof_vmm())
        c_buf = ctypes.create_string_buffer(vmm_sz)
        c_ptr = ctypes.cast(c_buf, ctypes.c_void_p)

        lib.dri_cdos_vmm_init.argtypes = [ctypes.c_void_p]
        lib.dri_cdos_task_alloc.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.POINTER(ctypes.c_uint16)]
        lib.dri_cdos_task_alloc.restype = ctypes.c_int32
        lib.dri_cdos_task_free.argtypes = [ctypes.c_void_p, ctypes.c_uint16]
        lib.dri_cdos_task_free.restype = ctypes.c_int32
        lib.dri_cdos_task_count.argtypes = [ctypes.c_void_p]
        lib.dri_cdos_task_count.restype = ctypes.c_uint32
        lib.dri_cdos_context_switch.argtypes = [ctypes.c_void_p, ctypes.c_uint16]
        lib.dri_cdos_context_switch.restype = ctypes.c_int32
        lib.dri_cdos_personality_check.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint8]
        lib.dri_cdos_personality_check.restype = ctypes.c_int32
        lib.dri_cdos_set_ctl_flags.argtypes = [
            ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
        ]
        lib.dri_cdos_set_ctl_flags.restype = ctypes.c_int32
        lib.dri_v86_map_page.argtypes = [
            ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint32, ctypes.c_uint8, ctypes.c_uint8,
        ]
        lib.dri_v86_map_page.restype = ctypes.c_int32
        lib.dri_v86_unmap_page.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16]
        lib.dri_v86_unmap_page.restype = ctypes.c_int32
        lib.dri_v86_translate.argtypes = [
            ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint64, ctypes.c_uint8, ctypes.POINTER(ctypes.c_uint64),
        ]
        lib.dri_v86_translate.restype = ctypes.c_int32
        lib.dri_v86_translate_active.argtypes = [
            ctypes.c_void_p, ctypes.c_uint64, ctypes.c_uint8, ctypes.POINTER(ctypes.c_uint64),
        ]
        lib.dri_v86_translate_active.restype = ctypes.c_int32
        lib.dri_eems_alloc_bank.argtypes = [
            ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint8, ctypes.POINTER(ctypes.c_uint16),
        ]
        lib.dri_eems_alloc_bank.restype = ctypes.c_int32
        lib.dri_eems_free_bank.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16]
        lib.dri_eems_free_bank.restype = ctypes.c_int32
        lib.dri_eems_map_frame.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint8, ctypes.c_uint16]
        lib.dri_eems_map_frame.restype = ctypes.c_int32
        lib.dri_eems_unmap_frame.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint8]
        lib.dri_eems_unmap_frame.restype = ctypes.c_int32
        lib.dri_eems_translate.argtypes = [
            ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint8, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint64),
        ]
        lib.dri_eems_translate.restype = ctypes.c_int32

        for fn_name, restype in (
            ("wrap_mmu_ctl", ctypes.c_uint32),
            ("wrap_active_task", ctypes.c_uint16),
            ("wrap_page_faults", ctypes.c_uint32),
            ("wrap_bank_faults", ctypes.c_uint32),
            ("wrap_pers_denials", ctypes.c_uint32),
            ("wrap_ctx_switches", ctypes.c_uint32),
            ("wrap_pte_cnt", ctypes.c_uint32),
            ("wrap_eems_cnt", ctypes.c_uint32),
        ):
            fn = getattr(lib, fn_name)
            fn.argtypes = [ctypes.c_void_p]
            fn.restype = restype
        lib.wrap_active_frame.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
        lib.wrap_active_frame.restype = ctypes.c_int16

        lib.dri_cdos_vmm_init(c_ptr)
        py = ConcurrentDosVmm()
        rng = random.Random(seed)
        divergences = 0
        tasks_allocated = 0

        for _ in range(ops):
            active_list = py.scan_active_tasks()
            op = rng.randrange(11)

            if op == 0 or (not active_list and op != 10):
                pers = rng.choice([0, 1, 2, 1, 2, 3])  # includes invalid personality 3
                c_tid = ctypes.c_uint16(0)
                c_rc = int(lib.dri_cdos_task_alloc(c_ptr, pers, ctypes.byref(c_tid)))
                py_rc, py_tid = py.task_alloc(pers)
                if c_rc != py_rc or (c_rc == DRI_OK and c_tid.value != py_tid):
                    divergences += 1
                if py_rc == DRI_OK:
                    tasks_allocated += 1
            elif op == 1:
                tid = rng.choice(active_list) if (active_list and rng.random() < 0.7) else rng.randrange(DRI_V86_MAX_TASKS)
                if int(lib.dri_cdos_task_free(c_ptr, tid)) != py.task_free(tid):
                    divergences += 1
            elif op == 2:
                tid = rng.choice(active_list) if active_list else rng.randrange(DRI_V86_MAX_TASKS)
                if int(lib.dri_cdos_context_switch(c_ptr, tid)) != py.context_switch(tid):
                    divergences += 1
            elif op == 3:
                tid = rng.choice(active_list)
                vp = rng.randrange(16)
                pf = rng.randrange(1, 512)
                flags = rng.choice([
                    DRI_V86_PTE_PRESENT | DRI_V86_PTE_USER,
                    DRI_V86_PTE_PRESENT | DRI_V86_PTE_WRITE | DRI_V86_PTE_USER,
                    DRI_V86_PTE_PRESENT | DRI_V86_PTE_EXEC,
                ])
                sq = rng.randrange(0, 33)
                if int(lib.dri_v86_map_page(c_ptr, tid, vp, pf, flags, sq)) != py.v86_map_page(tid, vp, pf, flags, sq):
                    divergences += 1
            elif op == 4:
                tid = rng.choice(active_list)
                vp = rng.randrange(16)
                if int(lib.dri_v86_unmap_page(c_ptr, tid, vp)) != py.v86_unmap_page(tid, vp):
                    divergences += 1
            elif op == 5:
                tid = rng.choice(active_list)
                va = rng.randrange(16) * DRI_V86_PAGE_BYTES + rng.randrange(DRI_V86_PAGE_BYTES)
                wr = 1 if rng.random() < 0.5 else 0
                c_pa = ctypes.c_uint64(0)
                if rng.random() < 0.5:
                    c_rc = int(lib.dri_v86_translate(c_ptr, tid, va, wr, ctypes.byref(c_pa)))
                    py_rc, py_pa = py.v86_translate(tid, va, bool(wr))
                else:
                    c_rc = int(lib.dri_v86_translate_active(c_ptr, va, wr, ctypes.byref(c_pa)))
                    py_rc, py_pa = py.v86_translate_active(va, bool(wr))
                if c_rc != py_rc or (c_rc == DRI_OK and c_pa.value != py_pa):
                    divergences += 1
            elif op == 6:
                tid = rng.choice(active_list)
                board = rng.randrange(5)  # 0..3 valid, 4 faults
                c_bid = ctypes.c_uint16(0)
                c_rc = int(lib.dri_eems_alloc_bank(c_ptr, tid, board, ctypes.byref(c_bid)))
                py_rc, py_bid = py.eems_alloc_bank(tid, board)
                if c_rc != py_rc or (c_rc == DRI_OK and c_bid.value != py_bid):
                    divergences += 1
            elif op == 7:
                tid = rng.choice(active_list)
                slot = rng.randrange(DRI_EEMS_FRAME_SLOTS + 1)
                bid = rng.randrange(min(64, DRI_EEMS_MAX_BANKS))
                if int(lib.dri_eems_map_frame(c_ptr, tid, slot, bid)) != py.eems_map_frame(tid, slot, bid):
                    divergences += 1
            elif op == 8:
                tid = rng.choice(active_list)
                slot = rng.randrange(DRI_EEMS_FRAME_SLOTS)
                off = rng.randrange(DRI_EEMS_BANK_BYTES + 16)
                c_pa = ctypes.c_uint64(0)
                c_rc = int(lib.dri_eems_translate(c_ptr, tid, slot, off, ctypes.byref(c_pa)))
                py_rc, py_pa = py.eems_translate(tid, slot, off)
                if c_rc != py_rc or (c_rc == DRI_OK and c_pa.value != py_pa):
                    divergences += 1
            elif op == 9:
                tid = rng.choice(active_list)
                if rng.random() < 0.5:
                    bid = rng.randrange(min(64, DRI_EEMS_MAX_BANKS))
                    if int(lib.dri_eems_free_bank(c_ptr, tid, bid)) != py.eems_free_bank(tid, bid):
                        divergences += 1
                else:
                    req_p = rng.randrange(4)
                    if int(lib.dri_cdos_personality_check(c_ptr, tid, req_p)) != py.personality_check(tid, req_p):
                        divergences += 1
            else:
                mge_mask = rng.randrange(0, 34)  # 0..31 valid, 32..33 invalid
                sid_tr = rng.randrange(2)
                bt_rec = rng.randrange(2)
                c_rc = int(lib.dri_cdos_set_ctl_flags(c_ptr, 1, 1, mge_mask, sid_tr, bt_rec))
                py_rc = py.set_ctl_flags(1, 1, mge_mask, sid_tr, bt_rec)
                if c_rc != py_rc:
                    divergences += 1

            # Verify full register + telemetry + active EEMS frame lockstep on every step
            if (
                int(lib.dri_cdos_task_count(c_ptr)) != py.task_count()
                or int(lib.wrap_active_task(c_ptr)) != py.active_task
                or int(lib.wrap_mmu_ctl(c_ptr)) != py.mmu_ctl_reg
                or int(lib.wrap_page_faults(c_ptr)) != py.page_fault_count
                or int(lib.wrap_bank_faults(c_ptr)) != py.bank_fault_count
                or int(lib.wrap_pers_denials(c_ptr)) != py.personality_denials
                or int(lib.wrap_ctx_switches(c_ptr)) != py.context_switches
                or int(lib.wrap_pte_cnt(c_ptr)) != py.mapped_pte_count
                or int(lib.wrap_eems_cnt(c_ptr)) != py.eems_allocated_count
            ):
                divergences += 1
            for s in range(DRI_EEMS_FRAME_SLOTS):
                if int(lib.wrap_active_frame(c_ptr, s)) != py.eems_active_frames[s]:
                    divergences += 1

        return {
            "contract": CDOS_RUNTIME_CONTRACT,
            "ok": divergences == 0,
            "ops_tested": ops,
            "seed": seed,
            "divergences": divergences,
            "tasks_allocated": tasks_allocated,
            "context_switches": py.context_switches,
            "page_faults_blocked": py.page_fault_count,
            "bank_faults_blocked": py.bank_fault_count,
            "personality_denials": py.personality_denials,
            "mmu_ctl_reg_hex": f"0x{py.mmu_ctl_reg:08X}",
            "c99_vmm_bytes": vmm_sz,
            "constitutional": constitutional_metadata(),
        }


# ---------------------------------------------------------------------------
# 2. DualPathTranslator: DOS Hierarchical Paths <-> CP/M-86 User Areas
# ---------------------------------------------------------------------------


_DOS_PATH_RE = re.compile(r"^([A-Za-z]):[\\/](.*)$")
_CPM_PATH_RE = re.compile(r"^([A-Za-z]):(\d{1,2})/(.+)$")


class DualPathTranslator:
    """Deterministic bidirectional mapper between DOS paths (`C:\\GEM\\TRACES\\RUN1.LOG`)
    and CP/M-86 user areas (`C:3/RUN1.LOG`)."""

    DEFAULT_AREA_MAP: dict[int, str] = {
        0: "",
        1: "SYS",
        2: "GEM",
        3: "GEM\\TRACES",
        4: "DRNET",
        5: "XIOS",
        6: "MGE",
        7: "BATCH",
    }

    def __init__(self, area_map: Mapping[int, str] | None = None) -> None:
        self._area_to_dir: dict[int, str] = {}
        self._dir_to_area: dict[str, int] = {}
        seed = self.DEFAULT_AREA_MAP if area_map is None else area_map
        for area, raw_dir in seed.items():
            self.register_area(int(area), str(raw_dir))

    @staticmethod
    def _normalize_dir(raw_dir: str) -> str:
        cleaned = raw_dir.replace("/", "\\").strip("\\ ").upper()
        if not cleaned:
            return ""
        parts = [p for p in cleaned.split("\\") if p]
        for p in parts:
            if p in (".", "..") or any(ord(c) < 32 for c in p):
                raise ValueError(f"Illegal path segment in directory: {raw_dir!r}")
        return "\\".join(parts)

    @staticmethod
    def _validate_filename(name: str) -> str:
        fn = name.strip().upper()
        if not fn or "/" in fn or "\\" in fn or fn in (".", "..") or any(ord(c) < 32 for c in fn):
            raise ValueError(f"Illegal filename: {name!r}")
        return fn

    def register_area(self, user_area: int, dos_dir: str) -> None:
        ua = int(user_area)
        if not (0 <= ua <= 15):
            raise ValueError(f"CP/M-86 user area must be in 0..15, got {ua}")
        norm = self._normalize_dir(dos_dir)
        old_dir = self._area_to_dir.get(ua)
        if old_dir is not None and self._dir_to_area.get(old_dir) == ua:
            del self._dir_to_area[old_dir]
        old_ua = self._dir_to_area.get(norm)
        if old_ua is not None and old_ua != ua:
            del self._area_to_dir[old_ua]
        self._area_to_dir[ua] = norm
        self._dir_to_area[norm] = ua

    def dos_to_cpm(self, dos_path: str) -> str:
        m = _DOS_PATH_RE.match(dos_path.strip())
        if not m:
            raise ValueError(f"Invalid DOS hierarchical path: {dos_path!r}")
        drive = m.group(1).upper()
        rest = m.group(2).replace("/", "\\").strip("\\")
        if not rest:
            raise ValueError(f"DOS path missing filename: {dos_path!r}")
        parts = [p for p in rest.split("\\") if p]
        if any(p in (".", "..") for p in parts):
            raise ValueError(f"Path traversal forbidden in DOS path: {dos_path!r}")
        filename = self._validate_filename(parts[-1])
        dir_key = self._normalize_dir("\\".join(parts[:-1]))

        ua = self._dir_to_area.get(dir_key)
        if ua is None:
            # Deterministically allocate next free user area in 0..15
            free_areas = [a for a in range(16) if a not in self._area_to_dir]
            if not free_areas:
                raise ValueError(f"CPM_USER_AREA_EXHAUSTED: cannot map directory {dir_key!r}")
            ua = free_areas[0]
            self.register_area(ua, dir_key)
        return f"{drive}:{ua}/{filename}"

    def cpm_to_dos(self, cpm_path: str) -> str:
        m = _CPM_PATH_RE.match(cpm_path.strip())
        if not m:
            raise ValueError(f"Invalid CP/M-86 user-area path: {cpm_path!r}")
        drive = m.group(1).upper()
        ua = int(m.group(2))
        if not (0 <= ua <= 15):
            raise ValueError(f"CP/M-86 user area out of range (0..15): {ua}")
        filename = self._validate_filename(m.group(3))
        if ua not in self._area_to_dir:
            raise KeyError(f"Unmapped CP/M-86 user area {ua}")
        dir_key = self._area_to_dir[ua]
        if not dir_key:
            return f"{drive}:\\{filename}"
        return f"{drive}:\\{dir_key}\\{filename}"

    def mapping_table(self) -> dict[int, str]:
        return dict(sorted(self._area_to_dir.items()))


# ---------------------------------------------------------------------------
# 3. ConditionalBatchProcessor (Halbwachs Loop-Free Bounded Interpreter)
# ---------------------------------------------------------------------------


_VAR_RE = re.compile(r"%([A-Za-z0-9_]+)%")
_FKEY_TAG_RE = re.compile(r"<(F(?:10|[1-9]))>", re.IGNORECASE)


class ConditionalBatchProcessor:
    """Deterministic bounded (max 256 steps) Concurrent DOS batch processor.

    Supports `SET`, `IF [NOT] ERRORLEVEL`, `IF [NOT] EXIST`, `IF [NOT] a==b`,
    `GOTO :label`, function-key macro expansion (`F1..F10`), and multi-target
    I/O tee redirection (`echo hello > a.log | tee b.log`).
    """

    MAX_ALLOWED_STEPS: int = 256

    def __init__(
        self,
        *,
        env: Mapping[str, str] | None = None,
        fn_macros: Mapping[str, str] | None = None,
        files: Mapping[str, str] | None = None,
        max_steps: int = 256,
        command_runner: Callable[[str, list[str], dict[str, str]], tuple[int, str]] | None = None,
    ) -> None:
        self.max_steps: int = max(1, min(self.MAX_ALLOWED_STEPS, int(max_steps)))
        self.env: dict[str, str] = {str(k).upper(): str(v) for k, v in (env or {}).items()}
        self.fn_macros: dict[str, str] = {
            f"F{i}": "" for i in range(1, 11)
        }
        for k, v in (fn_macros or {}).items():
            ku = str(k).strip().upper()
            if ku in self.fn_macros:
                self.fn_macros[ku] = str(v)
        self.files: dict[str, str] = {str(k).lower(): str(v) for k, v in (files or {}).items()}
        self.command_runner = command_runner
        self.last_errorlevel: int = 0
        self.stdout_lines: list[str] = []

    def _expand(self, line: str, args: Sequence[str]) -> str:
        # 1. Positional parameters %1..%9
        out = line
        for idx in range(1, 10):
            val = args[idx - 1] if (idx - 1) < len(args) else ""
            out = out.replace(f"%{idx}", val)

        # 2. Function-key macros: <F1>.. <F10> and %F1%..%F10%
        def _sub_fkey(m: re.Match[str]) -> str:
            key = m.group(1).upper()
            return self.fn_macros.get(key, m.group(0))

        out = _FKEY_TAG_RE.sub(_sub_fkey, out)

        def _sub_var(m: re.Match[str]) -> str:
            key = m.group(1).upper()
            if key in self.fn_macros and self.fn_macros[key]:
                return self.fn_macros[key]
            return self.env.get(key, "")

        out = _VAR_RE.sub(_sub_var, out)

        # 3. Leading bare function-key token (e.g., `F1` or `F2 arg`)
        stripped = out.lstrip()
        if stripped:
            parts = stripped.split(None, 1)
            tok0 = parts[0].upper()
            if tok0 in self.fn_macros and self.fn_macros[tok0]:
                rest = f" {parts[1]}" if len(parts) > 1 else ""
                out = self.fn_macros[tok0] + rest
        return out

    def _write_file(self, path: str, content: str, *, append: bool) -> None:
        key = path.strip().lower()
        if append and key in self.files:
            self.files[key] += content
        else:
            self.files[key] = content

    def _parse_redirection_and_tee(self, cmd_line: str) -> tuple[str, list[tuple[str, bool]]]:
        """Parse `cmd > a.log | tee b.log` into (core_cmd, [(target_path, append), ...])."""
        stages = [s.strip() for s in cmd_line.split("|")]
        stage0 = stages[0]
        targets: list[tuple[str, bool]] = []

        # Parse > and >> redirections on stage 0
        tokens = re.split(r"(>>|>)", stage0)
        core_cmd = tokens[0].strip()
        i = 1
        while i + 1 < len(tokens):
            op = tokens[i]
            rhs = tokens[i + 1].strip()
            if rhs:
                tname = rhs.split()[0]
                targets.append((tname, op == ">>"))
            i += 2

        # Parse downstream `| tee [-a] file...` stages
        for st in stages[1:]:
            parts = st.split()
            if parts and parts[0].lower() == "tee":
                append = False
                idx = 1
                if idx < len(parts) and parts[idx] == "-a":
                    append = True
                    idx += 1
                for fname in parts[idx:]:
                    targets.append((fname, append))
        return core_cmd, targets

    def _execute_simple(self, stmt: str, labels: Mapping[str, int], ip: int) -> tuple[int, bool, str | None]:
        """Execute a single expanded statement. Returns (next_ip, should_exit, note)."""
        s = stmt.strip()
        if not s:
            return ip + 1, False, None
        if s.startswith("@"):
            s = s[1:].strip()
        upper = s.upper()
        if not s or upper.startswith("REM ") or upper == "REM" or s.startswith(":"):
            return ip + 1, False, None

        # Handle IF [NOT] <cond> <action>
        if upper.startswith("IF "):
            rest = s[3:].strip()
            negate = False
            if rest.upper().startswith("NOT "):
                negate = True
                rest = rest[4:].strip()
            ru = rest.upper()
            cond = False
            action = ""
            if ru.startswith("ERRORLEVEL "):
                parts = rest.split(None, 2)
                if len(parts) >= 3:
                    thresh = int(parts[1])
                    cond = self.last_errorlevel >= thresh
                    action = parts[2].strip()
            elif ru.startswith("EXIST "):
                parts = rest.split(None, 2)
                if len(parts) >= 3:
                    fname = parts[1].strip().strip('"').lower()
                    cond = fname in self.files
                    action = parts[2].strip()
            elif "==" in rest:
                # Split `lhs==rhs <action>` cleanly
                first_tok, _, remainder = rest.partition(" ")
                if "==" in first_tok:
                    lhs, rhs = first_tok.split("==", 1)
                    cond = lhs == rhs
                    action = remainder.strip()
            if negate:
                cond = not cond
            if cond and action:
                return self._execute_simple(action, labels, ip)
            return ip + 1, False, f"IF_EVAL:{cond}"

        if upper.startswith("GOTO "):
            target = s[5:].strip().lstrip(":").upper()
            if target not in labels:
                self.last_errorlevel = 1
                return ip + 1, True, f"GOTO_MISSING_LABEL:{target}"
            return labels[target], False, f"GOTO:{target}"

        if upper.startswith("EXIT"):
            parts = s.split()
            if len(parts) >= 2:
                try:
                    self.last_errorlevel = int(parts[1])
                except ValueError:
                    pass
            return ip + 1, True, "EXIT"

        if upper.startswith("KEY "):
            assign = s[4:].strip()
            if "=" in assign:
                k, v = assign.split("=", 1)
                ku = k.strip().upper()
                if ku in self.fn_macros:
                    self.fn_macros[ku] = v.strip()
            return ip + 1, False, "KEY_SET"

        # Parse multi-target redirection / tee
        core_cmd, targets = self._parse_redirection_and_tee(s)
        cu = core_cmd.upper()
        emitted: str | None = None

        if cu.startswith("SET "):
            assign = core_cmd[4:].strip()
            if "=" in assign:
                k, v = assign.split("=", 1)
                self.env[k.strip().upper()] = v
            self.last_errorlevel = 0
        elif cu == "SET":
            emitted = "\n".join(f"{k}={v}" for k, v in sorted(self.env.items()))
            self.last_errorlevel = 0
        elif cu.startswith("ECHO."):
            emitted = ""
            self.last_errorlevel = 0
        elif cu == "ECHO":
            emitted = ""
            self.last_errorlevel = 0
        elif cu.startswith("ECHO "):
            emitted = core_cmd[5:]
            self.last_errorlevel = 0
        elif cu.startswith("SETLEVEL "):
            self.last_errorlevel = int(core_cmd.split()[1])
        else:
            parts = core_cmd.split()
            cmd_name = parts[0] if parts else ""
            cmd_args = parts[1:] if len(parts) > 1 else []
            if self.command_runner is not None:
                rc, out_txt = self.command_runner(cmd_name, cmd_args, self.env)
                self.last_errorlevel = int(rc)
                if out_txt:
                    emitted = out_txt
            else:
                self.last_errorlevel = 0
                emitted = f"EXEC:{core_cmd}"

        if emitted is not None:
            payload = emitted if emitted.endswith("\n") else emitted + "\n"
            if targets:
                for tpath, is_append in targets:
                    self._write_file(tpath, payload, append=is_append)
                # Tee also emits to stdout stream
                if "| tee" in s.lower() or "|tee" in s.lower():
                    self.stdout_lines.append(emitted)
            else:
                self.stdout_lines.append(emitted)

        return ip + 1, False, core_cmd

    def run(self, script: str | Sequence[str], *, args: Sequence[str] = ()) -> dict[str, Any]:
        lines = script.splitlines() if isinstance(script, str) else list(script)
        labels: dict[str, int] = {}
        for idx, raw in enumerate(lines):
            st = raw.strip()
            if st.startswith(":") and len(st) > 1:
                lbl = st[1:].strip().split()[0].upper()
                labels[lbl] = idx

        ip = 0
        steps = 0
        trace: list[dict[str, Any]] = []
        halted_reason = "COMPLETED"

        while 0 <= ip < len(lines):
            if steps >= self.max_steps:
                halted_reason = "MAX_STEPS_EXCEEDED"
                break
            raw = lines[ip]
            expanded = self._expand(raw, args)
            next_ip, should_exit, note = self._execute_simple(expanded, labels, ip)
            steps += 1
            trace.append({"step": steps, "ip": ip, "line": expanded.strip(), "note": note, "errorlevel": self.last_errorlevel})
            if should_exit:
                halted_reason = note or "EXIT"
                break
            ip = next_ip

        return {
            "contract": CDOS_RUNTIME_CONTRACT,
            "ok": halted_reason in ("COMPLETED", "EXIT"),
            "steps_executed": steps,
            "max_steps": self.max_steps,
            "halted_reason": halted_reason,
            "last_errorlevel": self.last_errorlevel,
            "env": dict(self.env),
            "fn_macros": dict(self.fn_macros),
            "files": dict(self.files),
            "stdout_lines": list(self.stdout_lines),
            "trace": trace,
            "constitutional": constitutional_metadata(),
        }
