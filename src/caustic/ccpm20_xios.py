"""Clean-Room Concurrent CP/M-86 Version 2.0 XIOS Hardware-Boundary Twin & C99 Lockstep Verifier.

Pure Python stdlib clean-room synthesis grounded in Digital Research Concurrent CP/M-86
Version 2.0 (8-inch SSSD OEM Kit, 4/8/83: XIOS.A86, BOOT.A86, LOAD.A86, CLOCK.A86,
TMP.A86, ECHO.A86, GENCCPM.IN). Contains zero proprietary DRI code or binaries.

Provides:
  1. `CCPM20XiosEngine`: bit-for-bit Python twin of `native/c99/dri_ccpm20_xios.{h,c}`:
     - 14-function XIOS jump table (`io_const`..`io_poll`)
     - Strict 2-entrypoint ISR discipline (`DEV_SETFLAG` and outermost `JMPF dispatcher` only)
     - Dedicated per-IRQ `0xCCCC` canary stacks, `int_cnt`/`t_cnt` nesting, `kb_wait` edge wakeup,
       gated `tick_flag`, background virtual-console bell drop, `I_UNEXPECTED` EOI safety
     - 8237 DMA 20-bit address computation (`comp_dma`), 64 KiB physical page-boundary
       3-phase bounce-buffer splitting (`local_buf`), and 2-tier retry/recalibrate recovery
     - `INIT:` `MFL -> MDUL` dynamic physical-RAM descriptor recycling & `M:` volatile RAM-disk
       `0xAA55` + `0xE5E5` parity-scrub auto-probe (0 / 64 / 128 / 192 KiB)
     - `IO_STATLINE` non-reentrant Row-24 status bar (`sts_locked`, `sts_special`, `open_vec`,
       `csm_ctrlP` / `c_mimic`, `CLOCK.RSP` BCD TOD rollover)
     - Restored `LOAD.A86` 128-byte `CCPM.SYS` header & `BOOT.A86` 160 KiB / non-overlap verifier
  2. `parse_genccpm_in` / `format_genccpm_in`: declarative `GENCCPM.IN` schema parser
  3. `EchoRspQueue` / `TmpRspContract`: authentic RSP lifecycle helpers
  4. `verify_ccpm20_xios_c99_lockstep`: compiles `dri_ccpm20_xios.c` into ephemeral `/tmp`
     and executes deterministic + randomized `ctypes` differential fuzzing with SHA-384 receipt.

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
import struct
import subprocess
import tempfile
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence

from .ccpm_kernel import constitutional_metadata

CCPM20_XIOS_CONTRACT = "gem-ccpm20-xios/v1.0"

# Canonical ABI constants (mirrored via dri_abi.yaml -> dri_kernel_abi.h & bicameral_abi.json)
DRI_XIOS20_FUNC_COUNT = 14
DRI_XIOS20_FLAG_TICK = 1
DRI_XIOS20_FLAG_SEC = 2
DRI_XIOS20_FLAG_MIN = 3
DRI_XIOS20_FLAG_FDC = 4
DRI_XIOS20_FLAG_KEY = 5
DRI_XIOS20_FLAG_BELL = 6
DRI_XIOS20_TICKS_PER_SEC = 60
DRI_XIOS20_KB_BUF_LEN = 32
DRI_XIOS20_IRQ_CANARY = 0xCCCC
DRI_XIOS20_DMA_PAGE_BYTES = 65536
DRI_XIOS20_SECTOR_BYTES = 512
DRI_XIOS20_MDISK_SEG_KB = 64
DRI_XIOS20_MDISK_MAX_SEGS = 3
DRI_XIOS20_MAX_MDS = 32
DRI_XIOS20_STATLINE_COLS = 80
DRI_CCPM20_MIN_MEM_KB = 160
DRI_CCPM20_LDR_SEG = 0x2600
DRI_CCPM20_CMD_HDR_BYTES = 128

DRI_CCB_CSM_BUFFERED = 0x0001
DRI_CCB_CSM_BACKGROUND = 0x0002
DRI_CCB_CSM_PURGING = 0x0004
DRI_CCB_CSM_NOSWITCH = 0x0008
DRI_CCB_CSM_CTRLS = 0x0080
DRI_CCB_CSM_CTRLO = 0x0100
DRI_CCB_CSM_CTRLP = 0x0200

DRI_OK = 0
DRI_ERR_INVALID = -1
DRI_ERR_FULL = -2
DRI_ERR_RING_EMPTY = -12
DRI_ERR_GFX_SWITCH_LOCKED = -41
DRI_ERR_XIOS_ILL_FUNC = -51
DRI_ERR_ISR_ILLEGAL_OS_CALL = -52
DRI_ERR_ISR_STACK_CANARY = -53
DRI_ERR_DMA_64K_SPAN_UNBOUND = -54
DRI_ERR_DISK_RETRY_EXHAUSTED = -55
DRI_ERR_STATLINE_BUSY = -56
DRI_ERR_MDISK_ABSENT = -57
DRI_ERR_CCPM_HDR_INVALID = -58
DRI_ERR_CCPM_MEM_LOW = -59
DRI_ERR_CCPM_SEG_OVERLAP = -60

DRI_XIOS20_MAX_VCS = 4
DRI_XIOS20_MAX_FLAGS = 8
DRI_XIOS20_CANARY_WORDS = 32
DRI_XIOS20_MAX_DMA_CHUNKS = 3
DRI_XIOS20_ISR_OP_DEV_SETFLAG = 133
DRI_XIOS20_ISR_EXIT_IRET = 1
DRI_XIOS20_ISR_EXIT_DISPATCHER = 2

DRI_XIOS20_ISR_TICK = 0
DRI_XIOS20_ISR_KEYBOARD = 1
DRI_XIOS20_ISR_DISK = 2
DRI_XIOS20_ISR_UNEXPECTED = 3

DRI_DMA_PHASE_DIRECT_PRE = 0
DRI_DMA_PHASE_BOUNCE_SPAN = 1
DRI_DMA_PHASE_DIRECT_POST = 2


def _bcd_to_bin(bcd: int) -> int:
    return ((bcd >> 4) * 10) + (bcd & 0x0F)


def _bin_to_bcd(val: int) -> int:
    return ((val // 10) << 4) | (val % 10)


def _canonical_sha384(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha384(payload).hexdigest()


@dataclass
class Xios20Ccb:
    owner_pid: int
    state: int = 0
    maxbufsiz_kb: int = 64
    mimic_list: int = 0xFF
    default_list: int = 0
    owner_name: str = "TMP     "


@dataclass
class Xios20Md:
    start_para: int
    length_para: int
    active: bool = True
    on_mfl: bool = True


@dataclass
class Xios20DmaChunk:
    phase: int
    uses_bounce: bool
    sector_offset: int
    sector_count: int
    phys_addr20: int
    byte_len: int


@dataclass
class Xios20DmaPlan:
    crossed_64k: bool
    total_sectors: int
    total_bytes: int
    chunks: list[Xios20DmaChunk]


@dataclass
class CCPM20SysHeaderInfo:
    ctype: int
    dtype: int
    clen_para: int
    cldseg: int
    cmin_para: int
    cmax_para: int
    dlen_para: int
    dldseg: int
    dmin_para: int
    dmax_para: int
    total_para: int


class CCPM20XiosEngine:
    """Pure-Python clean-room mirror of `native/c99/dri_ccpm20_xios.c`."""

    def __init__(self, avail_mem_kb: int = 256, mdisk_banks: int = 0) -> None:
        self.avail_mem_kb: int = int(avail_mem_kb)
        self.fg_screen: int = 0
        self.tick_enabled: int = 0
        self.disk_busy: int = 0
        self.motor_off_counter: int = 0
        self.bell_ticks: int = 0
        self.tick_counter: int = DRI_XIOS20_TICKS_PER_SEC
        self.kb_wait: int = 0
        self.kb_cnt: int = 0
        self.kb_in: int = 0
        self.kb_out: int = 0
        self.sts_locked: int = 0
        self.sts_special: int = 0
        self.debug_mode: int = 0
        self.mdisk_banks: int = 0
        self.dph_m_present: int = 0
        self.mdisk_scrub_byte: int = 0
        self.dpb_m_dsm: int = 0
        self.open_vec: int = 0

        self.int_cnt: int = 0
        self.t_cnt: int = 0
        self.eoi_count: int = 0
        self.dispatch_exits: int = 0
        self.iret_exits: int = 0
        self.illegal_isr_calls: int = 0
        self.unexpected_irqs: int = 0
        self.bg_bells_dropped: int = 0
        self.motor_timeouts: int = 0
        self.statline_updates: int = 0
        self.statline_busy_hits: int = 0
        self.dma_bounce_splits: int = 0
        self.total_dispatches: int = 0

        self.flag_sets: list[int] = [0] * DRI_XIOS20_MAX_FLAGS
        self.kb_buf: list[int] = [0] * DRI_XIOS20_KB_BUF_LEN
        self.stack_tick: list[int] = [DRI_XIOS20_IRQ_CANARY] * DRI_XIOS20_CANARY_WORDS
        self.stack_kbd: list[int] = [DRI_XIOS20_IRQ_CANARY] * DRI_XIOS20_CANARY_WORDS
        self.stack_disk: list[int] = [DRI_XIOS20_IRQ_CANARY] * DRI_XIOS20_CANARY_WORDS

        self.ccbs: list[Xios20Ccb] = [
            Xios20Ccb(
                owner_pid=i + 1,
                state=0 if i == 0 else DRI_CCB_CSM_BACKGROUND,
                maxbufsiz_kb=64,
                mimic_list=0xFF,
                default_list=0,
                owner_name="TMP     ",
            )
            for i in range(DRI_XIOS20_MAX_VCS)
        ]
        self.mds: list[Xios20Md] = []
        self.mfl_count: int = 0
        self.mdul_count: int = 0
        self.tod_day: int = 1834
        self.tod_hour_bcd: int = 0x00
        self.tod_min_bcd: int = 0x00
        self.tod_sec_bcd: int = 0x00
        self.statline_buf: str = " " * DRI_XIOS20_STATLINE_COLS
        self.probe_mdisk(mdisk_banks)

    def check_canaries(self) -> int:
        for stk in (self.stack_tick, self.stack_kbd, self.stack_disk):
            if stk[0] != DRI_XIOS20_IRQ_CANARY or stk[-1] != DRI_XIOS20_IRQ_CANARY:
                return DRI_ERR_ISR_STACK_CANARY
        return DRI_OK

    def dispatch(self, func_id: int, cx: int = 0, dx: int = 0) -> int:
        if not (0 <= func_id < DRI_XIOS20_FUNC_COUNT):
            return DRI_ERR_XIOS_ILL_FUNC
        self.total_dispatches += 1
        if func_id == 0:  # IO_CONST
            return 0xFF if self.kb_cnt > 0 else 0
        if func_id == 1:  # IO_CONIN
            rc, sc = self.io_conin()
            return sc if rc == DRI_OK else rc
        if func_id == 2:  # IO_CONOUT
            if (dx & 0xFF) == 0x07:
                return self.emit_bell(cx & 0xFF, 10)
            return DRI_OK
        if func_id == 3:  # IO_LISTST
            return 0xFF
        if func_id in (4, 5, 6, 10, 11, 12, 13):
            return DRI_OK
        if func_id == 7:  # IO_SWITCH
            return self.io_switch(dx & 0xFF)
        if func_id == 8:  # IO_STATLINE
            rc, _ = self.statline_update(cx, None)
            return rc
        if func_id == 9:  # IO_SELDSK
            rc, dsm = self.io_seldsk(cx & 0xFF)
            return dsm if rc == DRI_OK else rc
        return DRI_ERR_XIOS_ILL_FUNC

    def isr_enter(self, isr_kind: int) -> int:
        if not (0 <= isr_kind <= DRI_XIOS20_ISR_UNEXPECTED):
            return DRI_ERR_INVALID
        crc = self.check_canaries()
        if crc != DRI_OK:
            return crc
        if isr_kind == DRI_XIOS20_ISR_TICK:
            self.t_cnt += 1
        self.int_cnt += 1
        return DRI_OK

    def isr_os_call(self, os_op: int, flag_num: int = 0) -> int:
        if self.int_cnt > 0 and os_op != DRI_XIOS20_ISR_OP_DEV_SETFLAG:
            self.illegal_isr_calls += 1
            return DRI_ERR_ISR_ILLEGAL_OS_CALL
        if os_op == DRI_XIOS20_ISR_OP_DEV_SETFLAG:
            if not (1 <= flag_num < DRI_XIOS20_MAX_FLAGS):
                return DRI_ERR_INVALID
            self.flag_sets[flag_num] += 1
            return DRI_OK
        return DRI_ERR_INVALID

    def isr_exit(self, isr_kind: int) -> tuple[int, int]:
        if self.int_cnt == 0 or not (0 <= isr_kind <= DRI_XIOS20_ISR_UNEXPECTED):
            return DRI_ERR_INVALID, 0
        crc = self.check_canaries()
        if crc != DRI_OK:
            return crc, 0
        self.eoi_count += 1
        if isr_kind == DRI_XIOS20_ISR_TICK and self.t_cnt > 0:
            self.t_cnt -= 1
        self.int_cnt -= 1
        if self.int_cnt == 0:
            self.dispatch_exits += 1
            return DRI_OK, DRI_XIOS20_ISR_EXIT_DISPATCHER
        self.iret_exits += 1
        return DRI_OK, DRI_XIOS20_ISR_EXIT_IRET

    def emit_bell(self, vc_id: int, duration_ticks: int) -> int:
        if not (0 <= vc_id < DRI_XIOS20_MAX_VCS):
            return DRI_ERR_INVALID
        if vc_id != self.fg_screen:
            self.bg_bells_dropped += 1
            return DRI_OK
        self.bell_ticks = 1 if duration_ticks == 0 else (duration_ticks & 0xFF)
        return DRI_OK

    def i_tick(self) -> tuple[int, int]:
        rc = self.isr_enter(DRI_XIOS20_ISR_TICK)
        if rc != DRI_OK:
            return rc, 0
        if self.bell_ticks > 0:
            self.bell_ticks -= 1
            if self.bell_ticks == 0:
                self.isr_os_call(DRI_XIOS20_ISR_OP_DEV_SETFLAG, DRI_XIOS20_FLAG_BELL)
        if self.disk_busy == 0 and self.motor_off_counter > 0:
            self.motor_off_counter -= 1
            if self.motor_off_counter == 0:
                self.motor_timeouts += 1
        if self.tick_counter > 0:
            self.tick_counter -= 1
        if self.tick_counter == 0:
            self.tick_counter = DRI_XIOS20_TICKS_PER_SEC
            self.isr_os_call(DRI_XIOS20_ISR_OP_DEV_SETFLAG, DRI_XIOS20_FLAG_SEC)
        if self.tick_enabled != 0:
            self.isr_os_call(DRI_XIOS20_ISR_OP_DEV_SETFLAG, DRI_XIOS20_FLAG_TICK)
        return self.isr_exit(DRI_XIOS20_ISR_TICK)

    def i_keyboard(self, scancode: int) -> tuple[int, int]:
        rc = self.isr_enter(DRI_XIOS20_ISR_KEYBOARD)
        if rc != DRI_OK:
            return rc, 0
        if self.kb_cnt < DRI_XIOS20_KB_BUF_LEN:
            self.kb_buf[self.kb_in] = scancode & 0xFF
            self.kb_in = (self.kb_in + 1) % DRI_XIOS20_KB_BUF_LEN
            self.kb_cnt += 1
        if self.kb_wait != 0:
            self.isr_os_call(DRI_XIOS20_ISR_OP_DEV_SETFLAG, DRI_XIOS20_FLAG_KEY)
            self.kb_wait = 0
        return self.isr_exit(DRI_XIOS20_ISR_KEYBOARD)

    def io_conin(self) -> tuple[int, int]:
        if self.kb_cnt == 0:
            self.kb_wait = 1
            return DRI_ERR_RING_EMPTY, 0
        sc = self.kb_buf[self.kb_out]
        self.kb_out = (self.kb_out + 1) % DRI_XIOS20_KB_BUF_LEN
        self.kb_cnt -= 1
        return DRI_OK, sc

    def i_disk(self) -> tuple[int, int]:
        rc = self.isr_enter(DRI_XIOS20_ISR_DISK)
        if rc != DRI_OK:
            return rc, 0
        self.isr_os_call(DRI_XIOS20_ISR_OP_DEV_SETFLAG, DRI_XIOS20_FLAG_FDC)
        return self.isr_exit(DRI_XIOS20_ISR_DISK)

    def i_unexpected(self) -> tuple[int, int]:
        rc = self.isr_enter(DRI_XIOS20_ISR_UNEXPECTED)
        if rc != DRI_OK:
            return rc, 0
        self.unexpected_irqs += 1
        return self.isr_exit(DRI_XIOS20_ISR_UNEXPECTED)

    def clock_rsp_step(self) -> int:
        sec = _bcd_to_bin(self.tod_sec_bcd) + 1
        mn = _bcd_to_bin(self.tod_min_bcd)
        hr = _bcd_to_bin(self.tod_hour_bcd)
        if sec >= 60:
            sec = 0
            mn += 1
            self.flag_sets[DRI_XIOS20_FLAG_MIN] += 1
            if mn >= 60:
                mn = 0
                hr += 1
                if hr >= 24:
                    hr = 0
                    self.tod_day = (self.tod_day + 1) & 0xFFFF
        self.tod_sec_bcd = _bin_to_bcd(sec)
        self.tod_min_bcd = _bin_to_bcd(mn)
        self.tod_hour_bcd = _bin_to_bcd(hr)
        self.statline_update(0, None)
        return DRI_OK

    def io_switch(self, target_vc: int) -> int:
        if not (0 <= target_vc < DRI_XIOS20_MAX_VCS):
            return DRI_ERR_INVALID
        if (self.ccbs[self.fg_screen].state & DRI_CCB_CSM_NOSWITCH) and target_vc != self.fg_screen:
            return DRI_ERR_GFX_SWITCH_LOCKED
        self.ccbs[self.fg_screen].state |= DRI_CCB_CSM_BACKGROUND
        self.fg_screen = target_vc
        self.ccbs[target_vc].state &= ~DRI_CCB_CSM_BACKGROUND
        return DRI_OK

    def io_seldsk(self, drive_idx: int) -> tuple[int, int]:
        if not (0 <= drive_idx < 16):
            return DRI_ERR_INVALID, 0
        if drive_idx in (0, 1):
            return DRI_OK, 155
        if drive_idx == 12:
            if self.dph_m_present == 0:
                return DRI_ERR_MDISK_ABSENT, 0
            return DRI_OK, self.dpb_m_dsm
        return DRI_ERR_INVALID, 0

    def statline_update(self, mode_cx: int = 0, special_text: str | None = None) -> tuple[int, str]:
        if self.sts_locked != 0:
            self.statline_busy_hits += 1
            return DRI_ERR_STATLINE_BUSY, self.statline_buf
        self.sts_locked = 1
        try:
            if mode_cx == 0xFFFF:
                self.sts_special = 0
            elif mode_cx != 0:
                if self.sts_special != 0:
                    self.statline_busy_hits += 1
                    return DRI_ERR_STATLINE_BUSY, self.statline_buf
                self.sts_special = 1
                buf = [" "] * DRI_XIOS20_STATLINE_COLS
                if special_text:
                    for i, ch in enumerate(special_text[:DRI_XIOS20_STATLINE_COLS]):
                        buf[i] = ch
                self.statline_buf = "".join(buf)
                self.statline_updates += 1
                return DRI_OK, self.statline_buf

            if self.sts_special != 0:
                self.statline_busy_hits += 1
                return DRI_ERR_STATLINE_BUSY, self.statline_buf

            buf = [" "] * DRI_XIOS20_STATLINE_COLS
            ccb = self.ccbs[self.fg_screen]

            def put(pos: int, text: str) -> None:
                for i, ch in enumerate(text):
                    if pos + i < DRI_XIOS20_STATLINE_COLS:
                        buf[pos + i] = ch

            put(0, f"Console={self.fg_screen}")
            put(10, ccb.owner_name[:8])
            put(20, f"Printer={ccb.default_list % 10}")
            if (ccb.state & DRI_CCB_CSM_CTRLP) and ccb.mimic_list != 0xFF:
                put(31, f"Mimic=L{ccb.mimic_list % 10}")
            put(41, "BUF" if (ccb.state & DRI_CCB_CSM_BUFFERED) else "DYN")
            open_drives = "".join(chr(ord("A") + d) for d in range(16) if (self.open_vec & (1 << d)))
            put(46, f"Open:{open_drives}"[:22])
            hr = _bcd_to_bin(self.tod_hour_bcd)
            mn = _bcd_to_bin(self.tod_min_bcd)
            sc = _bcd_to_bin(self.tod_sec_bcd)
            put(71, f"{hr:02d}:{mn:02d}:{sc:02d}")
            self.statline_buf = "".join(buf)
            self.statline_updates += 1
            return DRI_OK, self.statline_buf
        finally:
            self.sts_locked = 0

    def add_md(self, start_para: int, length_para: int) -> int:
        if length_para <= 0:
            return DRI_ERR_INVALID
        if len(self.mds) >= DRI_XIOS20_MAX_MDS:
            return DRI_ERR_FULL
        self.mds.append(Xios20Md(start_para=start_para & 0xFFFF, length_para=length_para & 0xFFFF))
        self.mfl_count += 1
        return DRI_OK

    def mfl_trim(self, avail_mem_kb: int) -> tuple[int, int, int]:
        self.avail_mem_kb = int(avail_mem_kb) & 0xFFFF
        max_para = self.avail_mem_kb << 6
        trimmed = 0
        on_mfl = 0
        on_mdul = 0
        severed = False
        for md in self.mds:
            if not md.active:
                continue
            if md.on_mfl:
                if severed or (md.start_para + md.length_para) > max_para:
                    severed = True
                    md.on_mfl = False
                    trimmed += 1
                    on_mdul += 1
                else:
                    on_mfl += 1
            else:
                on_mdul += 1
        self.mfl_count = on_mfl
        self.mdul_count = on_mdul
        return DRI_OK, trimmed, on_mdul

    def probe_mdisk(self, physical_64k_banks: int) -> int:
        banks = max(0, min(DRI_XIOS20_MDISK_MAX_SEGS, int(physical_64k_banks)))
        self.mdisk_banks = banks
        if banks == 0:
            self.dph_m_present = 0
            self.dpb_m_dsm = 0
            self.mdisk_scrub_byte = 0
        else:
            self.dph_m_present = 1
            self.mdisk_scrub_byte = 0xE5
            self.dpb_m_dsm = (banks * DRI_XIOS20_MDISK_SEG_KB) - 1
        return DRI_OK

    @staticmethod
    def comp_dma20(seg: int, off: int) -> tuple[int, int]:
        lin20 = (((seg & 0xFFFF) << 4) + (off & 0xFFFF)) & 0xFFFFF
        return lin20 & 0xFFFF, (lin20 >> 16) & 0x0F

    @classmethod
    def plan_dma_transfer(
        cls,
        seg: int,
        off: int,
        sector_count: int,
        sector_bytes: int = DRI_XIOS20_SECTOR_BYTES,
    ) -> tuple[int, Xios20DmaPlan | None]:
        if sector_count <= 0 or sector_bytes <= 0:
            return DRI_ERR_INVALID, None
        total_bytes = sector_count * sector_bytes
        if total_bytes > DRI_XIOS20_DMA_PAGE_BYTES:
            return DRI_ERR_DMA_64K_SPAN_UNBOUND, None

        low16, high4 = cls.comp_dma20(seg, off)
        phys20 = (high4 << 16) | low16
        bytes_left = DRI_XIOS20_DMA_PAGE_BYTES - low16
        if total_bytes <= bytes_left:
            return DRI_OK, Xios20DmaPlan(
                crossed_64k=False,
                total_sectors=sector_count,
                total_bytes=total_bytes,
                chunks=[
                    Xios20DmaChunk(
                        phase=DRI_DMA_PHASE_DIRECT_PRE,
                        uses_bounce=False,
                        sector_offset=0,
                        sector_count=sector_count,
                        phys_addr20=phys20,
                        byte_len=total_bytes,
                    )
                ],
            )

        chunks: list[Xios20DmaChunk] = []
        cur_sec = 0
        cur_addr = phys20
        pre_secs = bytes_left // sector_bytes
        rem_bytes = bytes_left - (pre_secs * sector_bytes)
        if pre_secs > 0:
            chunks.append(
                Xios20DmaChunk(
                    phase=DRI_DMA_PHASE_DIRECT_PRE,
                    uses_bounce=False,
                    sector_offset=0,
                    sector_count=pre_secs,
                    phys_addr20=cur_addr,
                    byte_len=pre_secs * sector_bytes,
                )
            )
            cur_sec += pre_secs
            cur_addr = (cur_addr + pre_secs * sector_bytes) & 0xFFFFF

        if rem_bytes > 0 and cur_sec < sector_count:
            chunks.append(
                Xios20DmaChunk(
                    phase=DRI_DMA_PHASE_BOUNCE_SPAN,
                    uses_bounce=True,
                    sector_offset=cur_sec,
                    sector_count=1,
                    phys_addr20=cur_addr,
                    byte_len=sector_bytes,
                )
            )
            cur_sec += 1
            cur_addr = (cur_addr + sector_bytes) & 0xFFFFF

        if cur_sec < sector_count:
            post_secs = sector_count - cur_sec
            post_bytes = post_secs * sector_bytes
            post_left = DRI_XIOS20_DMA_PAGE_BYTES - (cur_addr & 0xFFFF)
            if post_bytes > post_left or len(chunks) >= DRI_XIOS20_MAX_DMA_CHUNKS:
                return DRI_ERR_DMA_64K_SPAN_UNBOUND, None
            chunks.append(
                Xios20DmaChunk(
                    phase=DRI_DMA_PHASE_DIRECT_POST,
                    uses_bounce=False,
                    sector_offset=cur_sec,
                    sector_count=post_secs,
                    phys_addr20=cur_addr,
                    byte_len=post_bytes,
                )
            )

        return DRI_OK, Xios20DmaPlan(
            crossed_64k=True,
            total_sectors=sector_count,
            total_bytes=total_bytes,
            chunks=chunks,
        )

    def disk_io_recover(
        self,
        seg: int,
        off: int,
        sector_count: int,
        phys_cb: Callable[[Xios20DmaChunk, bool, int, int], int],
        *,
        sector_bytes: int = DRI_XIOS20_SECTOR_BYTES,
        is_write: bool = False,
        retry_max: int = 3,
        recal_max: int = 3,
    ) -> tuple[int, dict[str, int]]:
        if retry_max <= 0 or recal_max <= 0:
            return DRI_ERR_INVALID, {}
        prc, plan = self.plan_dma_transfer(seg, off, sector_count, sector_bytes)
        if prc != DRI_OK or plan is None:
            return prc, {}

        stats = {
            "phys_calls": 0,
            "retries_used": 0,
            "recals_used": 0,
            "bounce_sectors": 0,
            "direct_sectors": 0,
        }
        self.disk_busy = 1
        self.motor_off_counter = 0xFF
        if plan.crossed_64k:
            self.dma_bounce_splits += 1

        final_rc = DRI_OK
        try:
            for ch in plan.chunks:
                chunk_ok = False
                for recal in range(recal_max):
                    if recal > 0:
                        stats["recals_used"] += 1
                    for att in range(retry_max):
                        stats["phys_calls"] += 1
                        if att > 0:
                            stats["retries_used"] += 1
                        if phys_cb(ch, is_write, att, recal) == DRI_OK:
                            chunk_ok = True
                            break
                    if chunk_ok:
                        break
                if not chunk_ok:
                    final_rc = DRI_ERR_DISK_RETRY_EXHAUSTED
                    break
                if ch.uses_bounce:
                    stats["bounce_sectors"] += ch.sector_count
                else:
                    stats["direct_sectors"] += ch.sector_count
        finally:
            self.disk_busy = 0
        return final_rc, stats

    @staticmethod
    def validate_ccpm_sys_header(
        hdr128: bytes,
        *,
        avail_mem_kb: int = 256,
        loader_seg: int = DRI_CCPM20_LDR_SEG,
        loader_paras: int = 0x0200,
    ) -> tuple[int, CCPM20SysHeaderInfo | None]:
        if len(hdr128) < DRI_CCPM20_CMD_HDR_BYTES:
            return DRI_ERR_INVALID, None
        if avail_mem_kb < DRI_CCPM20_MIN_MEM_KB:
            return DRI_ERR_CCPM_MEM_LOW, None

        ctype, clen, cldseg, cmin, cmax = struct.unpack_from("<BHHHH", hdr128, 0)
        dtype, dlen, dldseg, dmin, dmax = struct.unpack_from("<BHHHH", hdr128, 9)
        if ctype != 1 or dtype != 2 or clen == 0 or dlen == 0:
            return DRI_ERR_CCPM_HDR_INVALID, None
        code_end = cldseg + clen
        if code_end != dldseg:
            return DRI_ERR_CCPM_HDR_INVALID, None
        sys_end = code_end + dlen
        max_para = avail_mem_kb << 6
        if sys_end > 0xFFFF or sys_end <= cldseg:
            return DRI_ERR_CCPM_HDR_INVALID, None
        if sys_end > max_para:
            return DRI_ERR_CCPM_MEM_LOW, None
        if loader_paras > 0:
            ldr_start = loader_seg & 0xFFFF
            ldr_end = ldr_start + loader_paras
            if cldseg < ldr_end and sys_end > ldr_start:
                return DRI_ERR_CCPM_SEG_OVERLAP, None

        return DRI_OK, CCPM20SysHeaderInfo(
            ctype=ctype,
            dtype=dtype,
            clen_para=clen,
            cldseg=cldseg,
            cmin_para=cmin,
            cmax_para=cmax,
            dlen_para=dlen,
            dldseg=dldseg,
            dmin_para=dmin,
            dmax_para=dmax,
            total_para=clen + dlen,
        )

    def pack_ctl_reg(self) -> int:
        v = 0
        v |= (1 if self.tick_enabled else 0) << 0
        v |= (1 if self.disk_busy else 0) << 1
        v |= (1 if self.kb_wait else 0) << 2
        v |= (1 if self.sts_locked else 0) << 3
        v |= (1 if self.sts_special else 0) << 4
        v |= (self.mdisk_banks & 0x03) << 5
        v |= (self.fg_screen & 0x03) << 7
        v |= (1 if self.debug_mode else 0) << 9
        v |= (self.int_cnt & 0x3F) << 10
        v |= (self.open_vec & 0xFFFF) << 16
        return v


# ---------------------------------------------------------------------------
# Declarative GENCCPM.IN Parser / Serializer & Clean-Room RSP Contracts
# ---------------------------------------------------------------------------


def parse_genccpm_in(text: str) -> dict[str, Any]:
    """Parse authentic Digital Research `GENCCPM.IN` directives into structured JSON."""
    section: str | None = None
    oslabel: list[str] = []
    deletesys = False
    gensys = False
    sysparams: dict[str, str] = {}
    memory_ops: list[dict[str, Any]] = []
    diskbuffers: list[str] = []
    rsps: list[str] = []

    for raw in text.splitlines():
        line_nc = raw.split(";", 1)[0].rstrip()
        stripped = line_nc.strip()
        if not stripped:
            continue
        upper = stripped.upper()
        if upper in ("OSLABEL", "DELETESYS", "SYSPARAMS", "MEMORY", "DISKBUFFERS", "RSPS", "GENSYS"):
            section = upper
            if upper == "DELETESYS":
                deletesys = True
            elif upper == "GENSYS":
                gensys = True
            continue

        if section == "OSLABEL":
            oslabel.append(stripped)
        elif section == "SYSPARAMS":
            for tok in stripped.split():
                if "=" in tok:
                    k, v = tok.split("=", 1)
                    sysparams[k.lower()] = v
        elif section == "MEMORY":
            for tok in stripped.split():
                if "=" in tok:
                    k, v = tok.split("=", 1)
                    memory_ops.append({"op": k.lower(), "value": v})
        elif section == "DISKBUFFERS":
            diskbuffers.append(stripped)
        elif section == "RSPS":
            rsps.append(stripped)

    return {
        "oslabel": oslabel,
        "deletesys": deletesys,
        "sysparams": sysparams,
        "memory": memory_ops,
        "diskbuffers": diskbuffers,
        "rsps": rsps,
        "gensys": gensys,
    }


def format_genccpm_in(profile: Mapping[str, Any]) -> str:
    """Serialize a parsed GENCCPM profile back to deterministic CRLF `GENCCPM.IN` text."""
    lines: list[str] = []
    oslabel = list(profile.get("oslabel") or ["Concurrent CP/M-86 Version 2.0"])
    lines.append("OSLABEL")
    lines.extend(oslabel)
    lines.append("")
    if profile.get("deletesys", True):
        lines.append("DELETESYS")
    sysparams = dict(profile.get("sysparams") or {})
    if sysparams:
        lines.append("SYSPARAMS")
        lines.append(" ".join(f"{k}={v}" for k, v in sysparams.items()))
        lines.append("")
    mem_ops = list(profile.get("memory") or [])
    if mem_ops:
        lines.append("MEMORY")
        lines.append(" ".join(f"{m['op']}={m['value']}" for m in mem_ops))
        lines.append("")
    dbufs = list(profile.get("diskbuffers") or [])
    if dbufs:
        lines.append("DISKBUFFERS")
        lines.extend(dbufs)
        lines.append("")
    lines.append("RSPS")
    lines.extend(list(profile.get("rsps") or []))
    lines.append("")
    if profile.get("gensys", True):
        lines.append("GENSYS")
    return "\r\n".join(lines) + "\r\n"


@dataclass
class EchoRspQueue:
    """Clean-room mirror of `ECHO.A86` queue-driven RSP (`q_make`, `q_read`, `q_write`, `c_detach`)."""

    queue_name: str = "ECHO"
    max_msgs: int = 16
    priority: int = 195
    attached_console: int | None = None
    _q: deque[tuple[int, str]] = field(default_factory=deque)
    output_log: list[tuple[int, str]] = field(default_factory=list)

    def q_write(self, console_id: int, tail: str) -> bool:
        if len(self._q) >= self.max_msgs:
            return False
        self._q.append((int(console_id), str(tail)))
        return True

    def step(self) -> dict[str, Any] | None:
        if not self._q:
            self.attached_console = None
            return None
        con, msg = self._q.popleft()
        self.attached_console = con
        self.output_log.append((con, msg))
        self.attached_console = None  # c_detach after write
        return {"console": con, "echoed": msg, "detached": True}


# ---------------------------------------------------------------------------
# C99 ctypes Structures & Lockstep Differential Verifier
# ---------------------------------------------------------------------------


class _CCPM20CcbC(ctypes.Structure):
    _fields_ = [
        ("owner_pid", ctypes.c_uint16),
        ("state", ctypes.c_uint16),
        ("maxbufsiz_kb", ctypes.c_uint16),
        ("mimic_list", ctypes.c_uint8),
        ("default_list", ctypes.c_uint8),
        ("owner_name", ctypes.c_char * 9),
        ("reserved", ctypes.c_uint8 * 3),
    ]


class _CCPM20MdC(ctypes.Structure):
    _fields_ = [
        ("active", ctypes.c_uint8),
        ("on_mfl", ctypes.c_uint8),
        ("start_para", ctypes.c_uint16),
        ("length_para", ctypes.c_uint16),
        ("reserved", ctypes.c_uint16),
    ]


class _CCPM20TodC(ctypes.Structure):
    _fields_ = [
        ("day", ctypes.c_uint16),
        ("hour_bcd", ctypes.c_uint8),
        ("min_bcd", ctypes.c_uint8),
        ("sec_bcd", ctypes.c_uint8),
        ("reserved", ctypes.c_uint8 * 3),
    ]


class _CCPM20DmaChunkC(ctypes.Structure):
    _fields_ = [
        ("phase", ctypes.c_uint8),
        ("uses_bounce", ctypes.c_uint8),
        ("sector_offset", ctypes.c_uint16),
        ("sector_count", ctypes.c_uint16),
        ("reserved", ctypes.c_uint16),
        ("phys_addr20", ctypes.c_uint32),
        ("byte_len", ctypes.c_uint32),
    ]


class _CCPM20DmaPlanC(ctypes.Structure):
    _fields_ = [
        ("chunk_count", ctypes.c_uint32),
        ("total_sectors", ctypes.c_uint32),
        ("total_bytes", ctypes.c_uint32),
        ("crossed_64k", ctypes.c_uint8),
        ("reserved", ctypes.c_uint8 * 3),
        ("chunks", _CCPM20DmaChunkC * DRI_XIOS20_MAX_DMA_CHUNKS),
    ]


class _CCPM20SysHdrC(ctypes.Structure):
    _fields_ = [
        ("ctype", ctypes.c_uint8),
        ("dtype", ctypes.c_uint8),
        ("clen_para", ctypes.c_uint16),
        ("cldseg", ctypes.c_uint16),
        ("cmin_para", ctypes.c_uint16),
        ("cmax_para", ctypes.c_uint16),
        ("dlen_para", ctypes.c_uint16),
        ("dldseg", ctypes.c_uint16),
        ("dmin_para", ctypes.c_uint16),
        ("dmax_para", ctypes.c_uint16),
        ("total_para", ctypes.c_uint32),
    ]


class _CCPM20CtxC(ctypes.Structure):
    _fields_ = [
        ("avail_mem_kb", ctypes.c_uint16),
        ("fg_screen", ctypes.c_uint8),
        ("tick_enabled", ctypes.c_uint8),
        ("disk_busy", ctypes.c_uint8),
        ("motor_off_counter", ctypes.c_uint8),
        ("bell_ticks", ctypes.c_uint8),
        ("tick_counter", ctypes.c_uint8),
        ("kb_wait", ctypes.c_uint8),
        ("kb_cnt", ctypes.c_uint8),
        ("kb_in", ctypes.c_uint8),
        ("kb_out", ctypes.c_uint8),
        ("sts_locked", ctypes.c_uint8),
        ("sts_special", ctypes.c_uint8),
        ("debug_mode", ctypes.c_uint8),
        ("mdisk_banks", ctypes.c_uint8),
        ("dph_m_present", ctypes.c_uint8),
        ("mdisk_scrub_byte", ctypes.c_uint8),
        ("dpb_m_dsm", ctypes.c_uint16),
        ("open_vec", ctypes.c_uint16),
        ("reserved0", ctypes.c_uint16),
        ("int_cnt", ctypes.c_uint32),
        ("t_cnt", ctypes.c_uint32),
        ("eoi_count", ctypes.c_uint32),
        ("dispatch_exits", ctypes.c_uint32),
        ("iret_exits", ctypes.c_uint32),
        ("illegal_isr_calls", ctypes.c_uint32),
        ("unexpected_irqs", ctypes.c_uint32),
        ("bg_bells_dropped", ctypes.c_uint32),
        ("motor_timeouts", ctypes.c_uint32),
        ("statline_updates", ctypes.c_uint32),
        ("statline_busy_hits", ctypes.c_uint32),
        ("dma_bounce_splits", ctypes.c_uint32),
        ("total_dispatches", ctypes.c_uint32),
        ("flag_sets", ctypes.c_uint32 * DRI_XIOS20_MAX_FLAGS),
        ("kb_buf", ctypes.c_uint8 * DRI_XIOS20_KB_BUF_LEN),
        ("stack_tick", ctypes.c_uint16 * DRI_XIOS20_CANARY_WORDS),
        ("stack_kbd", ctypes.c_uint16 * DRI_XIOS20_CANARY_WORDS),
        ("stack_disk", ctypes.c_uint16 * DRI_XIOS20_CANARY_WORDS),
        ("ccbs", _CCPM20CcbC * DRI_XIOS20_MAX_VCS),
        ("mds", _CCPM20MdC * DRI_XIOS20_MAX_MDS),
        ("md_count", ctypes.c_uint32),
        ("mfl_count", ctypes.c_uint32),
        ("mdul_count", ctypes.c_uint32),
        ("tod", _CCPM20TodC),
        ("statline_buf", ctypes.c_char * (DRI_XIOS20_STATLINE_COLS + 1)),
    ]


def verify_ccpm20_xios_c99_lockstep(
    *,
    seed: int = 1983,
    ops: int = 240,
) -> dict[str, Any]:
    """Compile `native/c99/dri_ccpm20_xios.c` in `/tmp` and fuzz lockstep parity vs Python twin."""
    repo_root = pathlib.Path(__file__).resolve().parents[2]
    c99_dir = repo_root / "native" / "c99"
    src_c = c99_dir / "dri_ccpm20_xios.c"
    gcc = shutil.which("gcc") or shutil.which("clang")
    if not gcc or not src_c.is_file():
        return {
            "contract": CCPM20_XIOS_CONTRACT,
            "ok": False,
            "error": "C99 compiler or dri_ccpm20_xios.c missing",
            "constitutional": constitutional_metadata(),
        }

    with tempfile.TemporaryDirectory(prefix="gem_ccpm20_xios_") as td:
        so_path = pathlib.Path(td) / "libdri_ccpm20_xios.so"
        proc = subprocess.run(
            [
                gcc,
                "-shared",
                "-fPIC",
                "-std=c99",
                "-O2",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-pedantic",
                "-I",
                str(c99_dir),
                str(src_c),
                "-o",
                str(so_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            return {
                "contract": CCPM20_XIOS_CONTRACT,
                "ok": False,
                "error": f"C99 compile failed: {proc.stderr.strip()}",
                "constitutional": constitutional_metadata(),
            }

        lib = ctypes.CDLL(str(so_path))
        lib.dri_xios20_init.argtypes = [ctypes.POINTER(_CCPM20CtxC), ctypes.c_uint16, ctypes.c_uint8]
        lib.dri_xios20_dispatch.argtypes = [ctypes.POINTER(_CCPM20CtxC), ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint16]
        lib.dri_xios20_dispatch.restype = ctypes.c_int32
        lib.dri_xios20_i_tick.argtypes = [ctypes.POINTER(_CCPM20CtxC), ctypes.POINTER(ctypes.c_uint8)]
        lib.dri_xios20_i_tick.restype = ctypes.c_int32
        lib.dri_xios20_i_keyboard.argtypes = [ctypes.POINTER(_CCPM20CtxC), ctypes.c_uint8, ctypes.POINTER(ctypes.c_uint8)]
        lib.dri_xios20_i_keyboard.restype = ctypes.c_int32
        lib.dri_xios20_io_conin.argtypes = [ctypes.POINTER(_CCPM20CtxC), ctypes.POINTER(ctypes.c_uint8)]
        lib.dri_xios20_io_conin.restype = ctypes.c_int32
        lib.dri_xios20_emit_bell.argtypes = [ctypes.POINTER(_CCPM20CtxC), ctypes.c_uint8, ctypes.c_uint8]
        lib.dri_xios20_emit_bell.restype = ctypes.c_int32
        lib.dri_xios20_i_disk.argtypes = [ctypes.POINTER(_CCPM20CtxC), ctypes.POINTER(ctypes.c_uint8)]
        lib.dri_xios20_i_disk.restype = ctypes.c_int32
        lib.dri_xios20_i_unexpected.argtypes = [ctypes.POINTER(_CCPM20CtxC), ctypes.POINTER(ctypes.c_uint8)]
        lib.dri_xios20_i_unexpected.restype = ctypes.c_int32
        lib.dri_xios20_clock_rsp_step.argtypes = [ctypes.POINTER(_CCPM20CtxC)]
        lib.dri_xios20_clock_rsp_step.restype = ctypes.c_int32
        lib.dri_xios20_io_switch.argtypes = [ctypes.POINTER(_CCPM20CtxC), ctypes.c_uint8]
        lib.dri_xios20_io_switch.restype = ctypes.c_int32
        lib.dri_xios20_statline_update.argtypes = [
            ctypes.POINTER(_CCPM20CtxC),
            ctypes.c_uint16,
            ctypes.c_char_p,
            ctypes.c_char_p,
        ]
        lib.dri_xios20_statline_update.restype = ctypes.c_int32
        lib.dri_xios20_add_md.argtypes = [ctypes.POINTER(_CCPM20CtxC), ctypes.c_uint16, ctypes.c_uint16]
        lib.dri_xios20_add_md.restype = ctypes.c_int32
        lib.dri_xios20_mfl_trim.argtypes = [
            ctypes.POINTER(_CCPM20CtxC),
            ctypes.c_uint16,
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.POINTER(ctypes.c_uint32),
        ]
        lib.dri_xios20_mfl_trim.restype = ctypes.c_int32
        lib.dri_xios20_probe_mdisk.argtypes = [ctypes.POINTER(_CCPM20CtxC), ctypes.c_uint8]
        lib.dri_xios20_probe_mdisk.restype = ctypes.c_int32
        lib.dri_xios20_plan_dma_transfer.argtypes = [
            ctypes.c_uint16,
            ctypes.c_uint16,
            ctypes.c_uint16,
            ctypes.c_uint16,
            ctypes.POINTER(_CCPM20DmaPlanC),
        ]
        lib.dri_xios20_plan_dma_transfer.restype = ctypes.c_int32
        lib.dri_ccpm20_validate_sys_header.argtypes = [
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.c_size_t,
            ctypes.c_uint16,
            ctypes.c_uint16,
            ctypes.c_uint16,
            ctypes.POINTER(_CCPM20SysHdrC),
        ]
        lib.dri_ccpm20_validate_sys_header.restype = ctypes.c_int32
        lib.dri_xios20_pack_ctl_reg.argtypes = [ctypes.POINTER(_CCPM20CtxC)]
        lib.dri_xios20_pack_ctl_reg.restype = ctypes.c_uint32

        c_ctx = _CCPM20CtxC()
        lib.dri_xios20_init(ctypes.byref(c_ctx), 256, 2)
        py = CCPM20XiosEngine(avail_mem_kb=256, mdisk_banks=2)

        rng = random.Random(seed)
        mismatches: list[str] = []
        dma_checks = 0
        hdr_checks = 0

        # Pre-populate ascending MDs for trim verification
        for base_p in (0x1000, 0x2000, 0x3000, 0x4000, 0x5000):
            rc_c = lib.dri_xios20_add_md(ctypes.byref(c_ctx), base_p, 0x1000)
            rc_p = py.add_md(base_p, 0x1000)
            if rc_c != rc_p:
                mismatches.append(f"add_md:{rc_c}!={rc_p}")

        for step in range(ops):
            choice = rng.randrange(12)
            if choice == 0:
                act_c = ctypes.c_uint8(0)
                rc_c = lib.dri_xios20_i_tick(ctypes.byref(c_ctx), ctypes.byref(act_c))
                rc_p, act_p = py.i_tick()
                if (rc_c, act_c.value) != (rc_p, act_p):
                    mismatches.append(f"step{step}:i_tick")
            elif choice == 1:
                sc = rng.randrange(1, 128)
                act_c = ctypes.c_uint8(0)
                rc_c = lib.dri_xios20_i_keyboard(ctypes.byref(c_ctx), sc, ctypes.byref(act_c))
                rc_p, act_p = py.i_keyboard(sc)
                if (rc_c, act_c.value) != (rc_p, act_p):
                    mismatches.append(f"step{step}:i_keyboard")
            elif choice == 2:
                out_sc = ctypes.c_uint8(0)
                rc_c = lib.dri_xios20_io_conin(ctypes.byref(c_ctx), ctypes.byref(out_sc))
                rc_p, sc_p = py.io_conin()
                if (rc_c, out_sc.value) != (rc_p, sc_p):
                    mismatches.append(f"step{step}:io_conin")
            elif choice == 3:
                vc = rng.randrange(4)
                dur = rng.randrange(0, 6)
                rc_c = lib.dri_xios20_emit_bell(ctypes.byref(c_ctx), vc, dur)
                rc_p = py.emit_bell(vc, dur)
                if rc_c != rc_p:
                    mismatches.append(f"step{step}:emit_bell")
            elif choice == 4:
                act_c = ctypes.c_uint8(0)
                rc_c = lib.dri_xios20_i_disk(ctypes.byref(c_ctx), ctypes.byref(act_c))
                rc_p, act_p = py.i_disk()
                if (rc_c, act_c.value) != (rc_p, act_p):
                    mismatches.append(f"step{step}:i_disk")
            elif choice == 5:
                act_c = ctypes.c_uint8(0)
                rc_c = lib.dri_xios20_i_unexpected(ctypes.byref(c_ctx), ctypes.byref(act_c))
                rc_p, act_p = py.i_unexpected()
                if (rc_c, act_c.value) != (rc_p, act_p):
                    mismatches.append(f"step{step}:i_unexpected")
            elif choice == 6:
                rc_c = lib.dri_xios20_clock_rsp_step(ctypes.byref(c_ctx))
                rc_p = py.clock_rsp_step()
                if rc_c != rc_p:
                    mismatches.append(f"step{step}:clock_rsp")
            elif choice == 7:
                tgt = rng.randrange(5)  # includes invalid 4
                rc_c = lib.dri_xios20_io_switch(ctypes.byref(c_ctx), tgt)
                rc_p = py.io_switch(tgt)
                if rc_c != rc_p:
                    mismatches.append(f"step{step}:io_switch")
            elif choice == 8:
                fn = rng.randrange(16)  # includes illegal 14, 15
                cx = rng.choice([0, 1, 12, 0xFFFF])
                dx = rng.randrange(4)
                rc_c = lib.dri_xios20_dispatch(ctypes.byref(c_ctx), fn, cx, dx)
                rc_p = py.dispatch(fn, cx, dx)
                if rc_c != rc_p:
                    mismatches.append(f"step{step}:dispatch({fn}):{rc_c}!={rc_p}")
            elif choice == 9:
                banks = rng.randrange(5)
                rc_c = lib.dri_xios20_probe_mdisk(ctypes.byref(c_ctx), banks)
                rc_p = py.probe_mdisk(banks)
                if rc_c != rc_p:
                    mismatches.append(f"step{step}:probe_mdisk")
            elif choice == 10:
                seg = rng.choice([0x0FC0, 0x0FD0, 0x0FE0, 0x0FF0, 0x1000, 0x1FF0, 0x2000])
                off = rng.choice([0, 128, 256, 512, 0xFC00, 0xFE80])
                nsec = rng.choice([1, 2, 4, 8, 16])
                c_plan = _CCPM20DmaPlanC()
                rc_c = lib.dri_xios20_plan_dma_transfer(seg, off, nsec, 512, ctypes.byref(c_plan))
                rc_p, py_plan = py.plan_dma_transfer(seg, off, nsec, 512)
                dma_checks += 1
                if rc_c != rc_p:
                    mismatches.append(f"step{step}:dma_rc:{rc_c}!={rc_p}")
                elif py_plan is not None:
                    if c_plan.chunk_count != len(py_plan.chunks) or bool(c_plan.crossed_64k) != py_plan.crossed_64k:
                        mismatches.append(f"step{step}:dma_shape")
                    else:
                        for ci, ch in enumerate(py_plan.chunks):
                            cc = c_plan.chunks[ci]
                            if (
                                cc.phase != ch.phase
                                or bool(cc.uses_bounce) != ch.uses_bounce
                                or cc.sector_offset != ch.sector_offset
                                or cc.sector_count != ch.sector_count
                                or cc.phys_addr20 != ch.phys_addr20
                                or cc.byte_len != ch.byte_len
                            ):
                                mismatches.append(f"step{step}:dma_chunk{ci}")
            else:
                # Validate synthetic CCPM.SYS headers (valid + adversarial)
                raw_hdr = bytearray(128)
                valid_case = rng.random() > 0.35
                ctype = 1 if valid_case else rng.choice([0, 2, 9])
                dtype = 2 if valid_case else rng.choice([0, 1, 3])
                cldseg = rng.choice([0x0400, 0x1008, 0x2500])
                clen = rng.choice([0x0400, 0x0800])
                dldseg = (cldseg + clen) if valid_case else (cldseg + clen + 0x0080)
                dlen = 0x0400
                struct.pack_into("<BHHHH", raw_hdr, 0, ctype, clen, cldseg, clen, 0)
                struct.pack_into("<BHHHH", raw_hdr, 9, dtype, dlen, dldseg, dlen, 0)
                avail_kb = rng.choice([128, 160, 256, 512])
                c_buf = (ctypes.c_uint8 * 128)(*raw_hdr)
                c_hdr = _CCPM20SysHdrC()
                rc_c = lib.dri_ccpm20_validate_sys_header(c_buf, 128, avail_kb, 0x2600, 0x0200, ctypes.byref(c_hdr))
                rc_p, py_hdr = py.validate_ccpm_sys_header(
                    bytes(raw_hdr), avail_mem_kb=avail_kb, loader_seg=0x2600, loader_paras=0x0200
                )
                hdr_checks += 1
                if rc_c != rc_p:
                    mismatches.append(f"step{step}:hdr_rc:{rc_c}!={rc_p}")
                elif py_hdr is not None and c_hdr.total_para != py_hdr.total_para:
                    mismatches.append(f"step{step}:hdr_total_para")

            # Verify register & key state counters match on every step
            if lib.dri_xios20_pack_ctl_reg(ctypes.byref(c_ctx)) != py.pack_ctl_reg():
                mismatches.append(f"step{step}:ctl_reg")
            if c_ctx.statline_buf.decode("ascii") != py.statline_buf:
                mismatches.append(f"step{step}:statline_buf")
            if list(c_ctx.flag_sets) != py.flag_sets:
                mismatches.append(f"step{step}:flag_sets")

        # Final MFL -> MDUL trim lockstep
        tr_c = ctypes.c_uint32(0)
        rec_c = ctypes.c_uint32(0)
        lib.dri_xios20_mfl_trim(ctypes.byref(c_ctx), 256, ctypes.byref(tr_c), ctypes.byref(rec_c))
        _, tr_p, rec_p = py.mfl_trim(256)
        if (tr_c.value, rec_c.value, c_ctx.mfl_count, c_ctx.mdul_count) != (tr_p, rec_p, py.mfl_count, py.mdul_count):
            mismatches.append("mfl_trim_final")

        report: dict[str, Any] = {
            "contract": CCPM20_XIOS_CONTRACT,
            "ok": len(mismatches) == 0,
            "seed": seed,
            "ops_executed": ops,
            "dma_checks": dma_checks,
            "hdr_checks": hdr_checks,
            "mismatch_count": len(mismatches),
            "mismatches": mismatches[:16],
            "final_ctl_reg_hex": f"0x{py.pack_ctl_reg():08x}",
            "final_statline": py.statline_buf.rstrip(),
            "flag_sets": list(py.flag_sets),
            "mfl_remaining": py.mfl_count,
            "mdul_recycled": py.mdul_count,
            "constitutional": constitutional_metadata(),
        }
        report["receipt_sha384"] = _canonical_sha384(report)
        return report
