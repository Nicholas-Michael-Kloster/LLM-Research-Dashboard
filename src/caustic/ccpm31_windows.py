"""Clean-room Digital Research Concurrent CP/M 3.1 + Windows Pillars (C1-C3).

Provides:
  1. Pure-Python deterministic twin (`CCPM31XiosEngine`) mirroring C99
     `native/c99/dri_ccpm31_xios.{h,c}` across all three pillars:
     - Pillar C1: Method-3 XIOS Window Compositor (`Fn 16-24, 7, 8`),
       `vs_mxsemaphore`, `ESC !` 10-byte allowlist firewall (9 documented
       window codes only), GSX `IO_SCREEN` (`Fn 30`) graphics switch lock,
       and Queue-Driven Serial Communications (`SerIn0/1`, `SerOut0/1`,
       `MXSer0/1`, 17-byte `[N, data]` frames, `0xFE`/`0xFF` DTR/RTS/XON).
     - Pillar C2: Asynchronous 8087 Coprocessor Ownership (`OWNER_8087`)
       fixing the authentic 1984 Digital Research `in_8087` status-word
       mask bug (`IE|ZE` checked before sticky `0x3A` bits) + Step-7
       `FLDENV`-before-`STI` ordering guard, Shared-Code LRU (`G_Type=0x09`),
       `DEV_POLL`/`IO_POLL` non-spinning list, and 60/50 Hz `TICK`/`CLOCK.RSP`.
     - Pillar C3: Separate `DIRBCB` (`WFLG == 0` write-through) vs `DATBCB`
       (`MBCBP` per-process LRU + `SEQ` sequential reuse) pools and
       `XIOS.DOOR` + `DPH.MF` + `CSV` removable-media integrity guard.
  2. `verify_ccpm31_c99_lockstep(ops=1000, seed=20261227)`: compiles C99
     `dri_ccpm31_xios.c` + `dri_cern_primitives.c` in an ephemeral tempdir
     and asserts 0 divergences across 1,000 randomized operations.
  3. Clean-room 128-byte `CMD` file header & `CHSET` encoder/decoder
     (`8 x 9B` Group Descriptors, byte `0x7F` 8087 flags, 8080/Small/Compact).

Constitutional invariants enforced: advisory_only=True,
clinical_action_authorized=False, cure_claim=False,
wet_lab_validation_required=True, sentience_claimed=False,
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
from typing import Any, Mapping, Sequence

from .ccpm_kernel import constitutional_metadata

CCPM31_CONTRACT = "gem-ccpm31-windows-pillars/v1.0"

# Canonical ABI constants (mirrored via dri_abi.yaml -> dri_kernel_abi.h & bicameral_abi.json)
DRI_CCPM31_MAX_VCS = 4
DRI_CCPM31_CRT_ROWS = 24
DRI_CCPM31_CRT_COLS = 80
DRI_CCPM31_MAX_DRIVES = 16
DRI_CCPM31_SER_HI_WATER = 48

DRI_SER_PORTS = 2
DRI_SER_MSG_BYTES = 17
DRI_SER_DATA_MAX = 16
DRI_SER_IN_Q_CAP = 4
DRI_SER_OUT_Q_CAP = 2
DRI_SER_RING_CAP = 64
DRI_SER_PROTO_DTR = 0x01
DRI_SER_PROTO_RTS = 0x02
DRI_SER_PROTO_XON = 0x04

DRI_NDP_SEVERE_MASK = 0x05
DRI_NDP_NONSEVERE_MASK = 0x3A
DRI_SHARED_CODE_SLOTS = 16
DRI_POLL_LIST_CAP = 16
DRI_DIRBCB_SLOTS = 8
DRI_DATBCB_SLOTS = 16

DRI_OK = 0
DRI_ERR_INVALID = -1
DRI_ERR_FULL = -2
DRI_ERR_UNOWNED_MX = -5
DRI_ERR_RING_FULL = -11
DRI_ERR_RING_EMPTY = -12
DRI_ERR_WIN_SEM_BUSY = -39
DRI_ERR_XIOS_ESC_DENIED = -40
DRI_ERR_GFX_SWITCH_LOCKED = -41
DRI_ERR_SER_PROTO_INVALID = -42
DRI_ERR_SER_MX_UNOWNED = -43
DRI_ERR_NDP_ABSENT = -44
DRI_ERR_NDP_ORDER_FAULT = -45
DRI_ERR_NDP_SEVERE_ABORT = -46
DRI_ERR_SHARE_8080_FORBIDDEN = -47
DRI_ERR_MEDIA_CHANGED = -48
DRI_ERR_BCB_DIRTY_DIR = -49
DRI_ERR_FCB_CHECKSUM = -50

DRI_WM_NOT_RESIDENT = 0
DRI_WM_RESIDENT_IDLE = 1
DRI_WM_RESIDENT_ACTIVE = 2

DRI_XIOS_FN_SWITCH = 7
DRI_XIOS_FN_STATLINE = 8
DRI_XIOS_FN_POINTER = 16
DRI_XIOS_FN_KEY = 17
DRI_XIOS_FN_NSTATLINE = 18
DRI_XIOS_FN_IM_HERE = 19
DRI_XIOS_FN_NEW_WINDOW = 20
DRI_XIOS_FN_CURSOR_VIEW = 21
DRI_XIOS_FN_WRAP_COL = 22
DRI_XIOS_FN_FULL = 23
DRI_XIOS_FN_DISPLAY = 24
DRI_XIOS_FN_SCREEN = 30

ALLOWED_ESC_XIOS_CODES: frozenset[int] = frozenset({7, 8, 18, 19, 20, 21, 22, 23, 24})

DRI_CMD_GTYPE_CODE = 0x01
DRI_CMD_GTYPE_DATA = 0x02
DRI_CMD_GTYPE_EXTRA = 0x03
DRI_CMD_GTYPE_STACK = 0x04
DRI_CMD_GTYPE_SHARED_CODE = 0x09
DRI_CMD_FLAG_8087_REQ = 0x20
DRI_CMD_FLAG_8087_OPT = 0x40


# ---------------------------------------------------------------------------
# 1. Clean-Room 128-Byte CMD File Header & CHSET (1034-2023 Sec. 3.2, 1034-2003)
# ---------------------------------------------------------------------------


@dataclass
class CmdGroupDescriptor:
    """9-byte Concurrent CP/M CMD Group Descriptor (paragraph units = 16B)."""

    g_type: int          # 0x01..0x09 (0x09 = shared code)
    g_length: int        # paragraphs in file
    l_base: int = 0      # non-relocatable base paragraph (0 = relocatable)
    g_min: int = 0       # min allocation paragraphs
    g_max: int = 0       # max allocation paragraphs

    def pack(self) -> bytes:
        return struct.pack(
            "<BHHHH",
            int(self.g_type) & 0xFF,
            int(self.g_length) & 0xFFFF,
            int(self.l_base) & 0xFFFF,
            int(self.g_min) & 0xFFFF,
            int(self.g_max) & 0xFFFF,
        )

    @classmethod
    def unpack(cls, raw9: bytes) -> "CmdGroupDescriptor":
        if len(raw9) != 9:
            raise ValueError(f"Group descriptor must be 9 bytes, got {len(raw9)}")
        gt, gl, lb, gmin, gmax = struct.unpack("<BHHHH", raw9)
        return cls(g_type=gt, g_length=gl, l_base=lb, g_min=gmin, g_max=gmax)


@dataclass
class CmdHeader:
    """128-byte Concurrent CP/M 3.1 CMD file header record."""

    groups: list[CmdGroupDescriptor] = field(default_factory=list)
    prog_flag_7f: int = 0  # byte 127 (0x7F): bit 5 = 8087 req, bit 6 = 8087 opt

    @property
    def memory_model(self) -> str:
        types = {g.g_type for g in self.groups if g.g_type != 0}
        if types.issubset({DRI_CMD_GTYPE_CODE, DRI_CMD_GTYPE_SHARED_CODE}):
            return "8080"
        if types.issubset({DRI_CMD_GTYPE_CODE, DRI_CMD_GTYPE_SHARED_CODE, DRI_CMD_GTYPE_DATA}):
            return "SMALL"
        return "COMPACT"

    @property
    def is_shared_code(self) -> bool:
        return any(g.g_type == DRI_CMD_GTYPE_SHARED_CODE for g in self.groups)

    @property
    def requires_8087(self) -> bool:
        return bool(self.prog_flag_7f & DRI_CMD_FLAG_8087_REQ)

    @property
    def optional_8087(self) -> bool:
        return bool(self.prog_flag_7f & DRI_CMD_FLAG_8087_OPT)

    def pack(self) -> bytes:
        if len(self.groups) > 8:
            raise ValueError("CMD header supports at most 8 group descriptors")
        buf = bytearray(128)
        for idx, gd in enumerate(self.groups):
            buf[idx * 9 : (idx + 1) * 9] = gd.pack()
        buf[127] = int(self.prog_flag_7f) & 0xFF
        return bytes(buf)

    @classmethod
    def unpack(cls, raw128: bytes) -> "CmdHeader":
        if len(raw128) < 128:
            raise ValueError(f"CMD header must be at least 128 bytes, got {len(raw128)}")
        groups: list[CmdGroupDescriptor] = []
        for idx in range(8):
            chunk = raw128[idx * 9 : (idx + 1) * 9]
            if chunk[0] != 0:
                groups.append(CmdGroupDescriptor.unpack(chunk))
        return cls(groups=groups, prog_flag_7f=raw128[127])


def chset_apply(
    header: CmdHeader,
    *,
    share: bool | None = None,
    ndp_mode: str | None = None,
) -> dict[str, Any]:
    """Clean-room Concurrent CP/M 3.1 CHSET utility modifying CMD header flags safely."""
    has_data = any(g.g_type == DRI_CMD_GTYPE_DATA for g in header.groups)
    if share is True:
        if not has_data:
            return {"ok": False, "code": DRI_ERR_SHARE_8080_FORBIDDEN, "error": "8080_MODEL_CANNOT_SHARE_CODE"}
        for g in header.groups:
            if g.g_type == DRI_CMD_GTYPE_CODE:
                g.g_type = DRI_CMD_GTYPE_SHARED_CODE
    elif share is False:
        for g in header.groups:
            if g.g_type == DRI_CMD_GTYPE_SHARED_CODE:
                g.g_type = DRI_CMD_GTYPE_CODE

    if ndp_mode is not None:
        m = ndp_mode.strip().upper()
        header.prog_flag_7f &= ~(DRI_CMD_FLAG_8087_REQ | DRI_CMD_FLAG_8087_OPT)
        if m == "REQUIRED":
            header.prog_flag_7f |= DRI_CMD_FLAG_8087_REQ
        elif m == "OPTIONAL":
            header.prog_flag_7f |= DRI_CMD_FLAG_8087_OPT
        elif m != "NONE":
            return {"ok": False, "code": DRI_ERR_INVALID, "error": f"INVALID_NDP_MODE:{ndp_mode}"}

    return {
        "ok": True,
        "code": DRI_OK,
        "memory_model": header.memory_model,
        "shared_code": header.is_shared_code,
        "requires_8087": header.requires_8087,
        "optional_8087": header.optional_8087,
        "prog_flag_7f": header.prog_flag_7f,
    }


# ---------------------------------------------------------------------------
# 2. Pure-Python Deterministic Twin of C99 `dri_ccpm31_xios.{h,c}`
# ---------------------------------------------------------------------------


@dataclass
class _PyVcWin:
    vc_num: int
    vc_bit: int
    top: int = 0
    left: int = 0
    bot: int = DRI_CCPM31_CRT_ROWS - 1
    right: int = DRI_CCPM31_CRT_COLS - 1
    old_top: int = 0
    old_left: int = 0
    old_bot: int = DRI_CCPM31_CRT_ROWS - 1
    old_right: int = DRI_CCPM31_CRT_COLS - 1
    is_full: int = 1
    view_row: int = 0
    view_col: int = 0
    cursor_row: int = 0
    cursor_col: int = 0
    track_mode: int = 0
    wrap_col: int = DRI_CCPM31_CRT_COLS - 1
    display_mode: int = 0
    attrib: int = 0x07
    gfx_mode: int = 0
    gfx_wait_fg: int = 0
    needs_sync: int = 0
    mx_locked: int = 0
    mx_owner_pid: int = -1
    redraw_count: int = 0
    sync_count: int = 0


@dataclass
class _PySerPort:
    io_base: int
    rx_proto: int = 0x00
    tx_proto: int = DRI_SER_PROTO_DTR | DRI_SER_PROTO_XON
    mx_owner_pid: int = -1
    dtr_out: int = 1
    rts_out: int = 1
    xoff_sent: int = 0
    dsr_in: int = 1
    cts_in: int = 1
    peer_xoff: int = 0
    rx_ring: deque[int] = field(default_factory=deque)
    ser_in: deque[tuple[int, bytes]] = field(default_factory=deque)
    ser_out: deque[tuple[int, bytes]] = field(default_factory=deque)
    rx_overruns: int = 0
    tx_bytes_sent: int = 0
    tx_stalls: int = 0
    xon_emitted: int = 0
    xoff_emitted: int = 0


@dataclass
class _PySharedCode:
    active: int = 0
    drive_id: int = 0
    g_type: int = 0
    prog_flag_7f: int = 0
    tag: int = 0
    size_kb: int = 0
    refcount: int = 0
    lru_seq: int = 0


@dataclass
class _PyPollEntry:
    active: int = 0
    dev_id: int = 0
    pid: int = -1


@dataclass
class _PyBcb:
    drv: int = 0xFF
    wflg: int = 0
    seq: int = 0
    is_dir: int = 0
    record: int = 0
    owner_pid: int = -1
    lru_seq: int = 0
    crc32c: int = 0


class CCPM31XiosEngine:
    """Bit-accurate pure-Python twin of C99 `native/c99/dri_ccpm31_xios.{h,c}`."""

    def __init__(self, ticks_per_sec: int = 60, npcns: int = 4, mbcbp: int = 4) -> None:
        self.im_here: int = DRI_WM_RESIDENT_IDLE
        self.nvc: int = DRI_CCPM31_MAX_VCS
        self.priority: list[int] = [DRI_CCPM31_MAX_VCS - 1 - i for i in range(DRI_CCPM31_MAX_VCS)]
        self.vcs: list[_PyVcWin] = [_PyVcWin(vc_num=i, vc_bit=(1 << i)) for i in range(DRI_CCPM31_MAX_VCS)]
        self.statline_updates: int = 0
        self.statline_suppressed_gfx: int = 0
        self.esc_allowed_count: int = 0
        self.esc_denied_count: int = 0
        self.statline_chars: bytearray = bytearray(b" " * DRI_CCPM31_CRT_COLS)
        self.statline_attrs: bytearray = bytearray([0x07] * DRI_CCPM31_CRT_COLS)

        self.serial: list[_PySerPort] = [_PySerPort(io_base=0x03F8), _PySerPort(io_base=0x02F8)]

        self.ndp_present: int = 1
        self.ndp_irq_masked: int = 0
        self.ndp_last_status_word: int = 0
        self.ndp_owner_pid: int = -1
        self.ndp_exceptions_total: int = 0
        self.ndp_severe_aborts: int = 0
        self.ndp_nonsevere_ignored: int = 0
        self.ndp_order_faults: int = 0
        self.ndp_legacy_bug_swallows: int = 0

        self.shared_seq: int = 0
        self.shared_budget_kb: int = 1024
        self.shared_used_kb: int = 0
        self.shared_evictions: int = 0
        self.shared_hits: int = 0
        self.shared_code: list[_PySharedCode] = [_PySharedCode() for _ in range(DRI_SHARED_CODE_SLOTS)]

        self.ticks_per_sec: int = 50 if ticks_per_sec == 50 else 60
        self.tick_accum: int = 0
        self.npcns: int = 1 if npcns == 0 else int(npcns)
        self.statline_pc_cursor: int = 0
        self.tick_flag1_sets: int = 0
        self.sec_flag2_sets: int = 0
        self.poll_list: list[_PyPollEntry] = [_PyPollEntry() for _ in range(DRI_POLL_LIST_CAP)]

        self.mbcbp: int = 4 if mbcbp == 0 else int(mbcbp)
        self.door_flag: int = 0
        self.bcb_seq: int = 0
        self.dirbcb_evictions: int = 0
        self.datbcb_evictions: int = 0
        self.datbcb_seq_reuses: int = 0
        self.media_changes_detected: int = 0
        self.dph_mf: list[int] = [0] * DRI_CCPM31_MAX_DRIVES
        self.drive_ro: list[int] = [0] * DRI_CCPM31_MAX_DRIVES
        self.drive_csv_crc: list[int] = [0] * DRI_CCPM31_MAX_DRIVES
        self.dir_bcbs: list[_PyBcb] = [_PyBcb(is_dir=1) for _ in range(DRI_DIRBCB_SLOTS)]
        self.dat_bcbs: list[_PyBcb] = [_PyBcb(is_dir=0) for _ in range(DRI_DATBCB_SLOTS)]

    def top_vc(self) -> int:
        return self.priority[self.nvc - 1]

    def _promote_vc(self, vc: int) -> None:
        self.priority.remove(vc)
        self.priority.append(vc)

    def pack_ctl_reg(self) -> int:
        top_vc = self.top_vc()
        reg = (self.im_here & 0x3) << 0
        if self.vcs[top_vc].gfx_mode:
            reg |= 1 << 2
        if self.door_flag:
            reg |= 1 << 4
        if self.ndp_present:
            reg |= 1 << 5
        if self.ndp_irq_masked:
            reg |= 1 << 6
        reg |= (self.serial[0].rx_proto & 0x7) << 7
        reg |= (self.serial[0].tx_proto & 0x7) << 10
        reg |= (self.serial[1].rx_proto & 0x7) << 13
        reg |= (self.serial[1].tx_proto & 0x7) << 16
        owner_field = 0xFF if self.ndp_owner_pid < 0 else (self.ndp_owner_pid & 0xFF)
        reg |= owner_field << 19
        return reg

    # --- Pillar C1: Method-3 Windowing ---
    def wm_lock_sem(self, vc: int, pid: int) -> int:
        if vc < 0 or vc >= self.nvc or pid < 0:
            return DRI_ERR_INVALID
        w = self.vcs[vc]
        if w.mx_locked and w.mx_owner_pid != pid:
            return DRI_ERR_WIN_SEM_BUSY
        w.mx_locked = 1
        w.mx_owner_pid = pid
        return DRI_OK

    def wm_unlock_sem(self, vc: int, pid: int) -> int:
        if vc < 0 or vc >= self.nvc or pid < 0:
            return DRI_ERR_INVALID
        w = self.vcs[vc]
        if not w.mx_locked or w.mx_owner_pid != pid:
            return DRI_ERR_UNOWNED_MX
        w.mx_locked = 0
        w.mx_owner_pid = -1
        return DRI_OK

    def wm_sync(self, vc: int, caller_pid: int) -> int:
        if vc < 0 or vc >= self.nvc:
            return DRI_ERR_INVALID
        w = self.vcs[vc]
        if w.mx_locked and w.mx_owner_pid != caller_pid:
            return DRI_ERR_WIN_SEM_BUSY
        w.needs_sync = 0
        w.sync_count += 1
        return DRI_OK

    def io_switch(self, vc: int) -> int:
        if vc < 0 or vc >= self.nvc:
            return DRI_ERR_INVALID
        top = self.top_vc()
        if vc == top:
            if self.vcs[vc].mx_locked:
                return DRI_ERR_WIN_SEM_BUSY
            self.vcs[vc].needs_sync = 0
            self.vcs[vc].sync_count += 1
            return DRI_OK
        if self.vcs[top].gfx_mode:
            return DRI_ERR_GFX_SWITCH_LOCKED
        if self.vcs[vc].mx_locked:
            return DRI_ERR_WIN_SEM_BUSY
        self._promote_vc(vc)
        if self.vcs[vc].gfx_wait_fg:
            self.vcs[vc].gfx_wait_fg = 0
            self.vcs[vc].gfx_mode = 1
        return DRI_OK

    def io_im_here(self, cl_state: int, dl_vc: int) -> int:
        if cl_state < 0 or cl_state > 3:
            return DRI_ERR_INVALID
        if dl_vc != 0xFF:
            sw = self.io_switch(dl_vc)
            if sw != DRI_OK:
                return sw
        if cl_state <= 2:
            self.im_here = cl_state
        return DRI_OK

    def io_new_window(self, vc: int, top: int, left: int, bot: int, right: int) -> int:
        if vc < 0 or vc >= self.nvc:
            return DRI_ERR_INVALID
        if top < 0 or left < 0 or top > bot or left > right or bot >= DRI_CCPM31_CRT_ROWS or right >= DRI_CCPM31_CRT_COLS:
            return DRI_ERR_INVALID
        w = self.vcs[vc]
        if w.mx_locked:
            return DRI_ERR_WIN_SEM_BUSY
        w.old_top, w.old_left, w.old_bot, w.old_right = w.top, w.left, w.bot, w.right
        w.top, w.left, w.bot, w.right = top, left, bot, right
        w.is_full = 1 if (top == 0 and left == 0 and bot == DRI_CCPM31_CRT_ROWS - 1 and right == DRI_CCPM31_CRT_COLS - 1) else 0
        w.needs_sync = 1 if (w.is_full and w.display_mode == 0 and self.top_vc() == vc) else 0
        w.redraw_count += 1
        return DRI_OK

    def io_cursor_view(self, vc: int, track_mode: int, view_row: int, view_col: int) -> int:
        if vc < 0 or vc >= self.nvc or track_mode not in (0, 1) or not (0 <= view_row < DRI_CCPM31_CRT_ROWS) or not (0 <= view_col < DRI_CCPM31_CRT_COLS):
            return DRI_ERR_INVALID
        w = self.vcs[vc]
        if w.mx_locked:
            return DRI_ERR_WIN_SEM_BUSY
        w.track_mode = track_mode
        w.view_row = view_row
        w.view_col = view_col
        return DRI_OK

    def io_wrap_column(self, vc: int, wrap_col: int) -> int:
        if vc < 0 or vc >= self.nvc or not (0 <= wrap_col < DRI_CCPM31_CRT_COLS):
            return DRI_ERR_INVALID
        w = self.vcs[vc]
        if w.mx_locked:
            return DRI_ERR_WIN_SEM_BUSY
        w.wrap_col = wrap_col
        return DRI_OK

    def io_full(self, vc: int) -> int:
        if vc < 0 or vc >= self.nvc:
            return DRI_ERR_INVALID
        w = self.vcs[vc]
        if w.mx_locked:
            return DRI_ERR_WIN_SEM_BUSY
        if w.is_full:
            nt, nl, nb, nr = w.old_top, w.old_left, w.old_bot, w.old_right
            if nt == 0 and nl == 0 and nb == DRI_CCPM31_CRT_ROWS - 1 and nr == DRI_CCPM31_CRT_COLS - 1:
                nt, nl, nb, nr = 2, 4, 21, 75
            w.old_top, w.old_left, w.old_bot, w.old_right = w.top, w.left, w.bot, w.right
            w.top, w.left, w.bot, w.right = nt, nl, nb, nr
            w.is_full = 0
        else:
            w.old_top, w.old_left, w.old_bot, w.old_right = w.top, w.left, w.bot, w.right
            w.top, w.left, w.bot, w.right = 0, 0, DRI_CCPM31_CRT_ROWS - 1, DRI_CCPM31_CRT_COLS - 1
            w.is_full = 1
        w.redraw_count += 1
        return DRI_OK

    def io_display(self, vc: int, display_mode: int) -> int:
        if vc < 0 or vc >= self.nvc or display_mode not in (0, 1):
            return DRI_ERR_INVALID
        w = self.vcs[vc]
        if w.mx_locked:
            return DRI_ERR_WIN_SEM_BUSY
        w.display_mode = display_mode
        return DRI_OK

    def io_nstatline(self, chars: bytes, attrs: bytes | None = None) -> int:
        top = self.top_vc()
        if self.vcs[top].gfx_mode:
            self.statline_suppressed_gfx += 1
            return DRI_OK
        n = min(len(chars), DRI_CCPM31_CRT_COLS)
        self.statline_chars = bytearray(b" " * DRI_CCPM31_CRT_COLS)
        self.statline_attrs = bytearray([0x07] * DRI_CCPM31_CRT_COLS)
        self.statline_chars[:n] = chars[:n]
        if attrs is not None:
            self.statline_attrs[:n] = attrs[:n]
        self.statline_updates += 1
        return DRI_OK

    def io_screen(self, vc: int, gfx_mode: int) -> int:
        if vc < 0 or vc >= self.nvc or gfx_mode not in (0, 1):
            return DRI_ERR_INVALID
        w = self.vcs[vc]
        if gfx_mode == 0:
            w.gfx_mode = 0
            w.gfx_wait_fg = 0
            return DRI_OK
        if self.top_vc() != vc:
            w.gfx_wait_fg = 1
            return 1
        w.gfx_mode = 1
        w.gfx_wait_fg = 0
        return DRI_OK

    def exec_escape(self, seq10: bytes) -> int:
        if len(seq10) != 10:
            return DRI_ERR_INVALID
        if seq10[0] != 0x1B or seq10[1] != ord("!"):
            self.esc_denied_count += 1
            return DRI_ERR_XIOS_ESC_DENIED
        al, _ah, bl, bh, cl, ch, dl, dh = seq10[2:10]
        if al not in ALLOWED_ESC_XIOS_CODES:
            self.esc_denied_count += 1
            return DRI_ERR_XIOS_ESC_DENIED
        self.esc_allowed_count += 1
        if al == DRI_XIOS_FN_SWITCH:
            return self.io_switch(dl)
        if al in (DRI_XIOS_FN_STATLINE, DRI_XIOS_FN_NSTATLINE):
            tag = (b"S" if al == DRI_XIOS_FN_STATLINE else b"N") * 16
            attr = bytes([0x07 if al == DRI_XIOS_FN_STATLINE else 0x70] * 16)
            return self.io_nstatline(tag, attr)
        if al == DRI_XIOS_FN_IM_HERE:
            return self.io_im_here(cl, dl)
        if al == DRI_XIOS_FN_NEW_WINDOW:
            return self.io_new_window(dl, ch, cl, bh, bl)
        if al == DRI_XIOS_FN_CURSOR_VIEW:
            return self.io_cursor_view(dl, dh, ch, cl)
        if al == DRI_XIOS_FN_WRAP_COL:
            return self.io_wrap_column(dl, cl)
        if al == DRI_XIOS_FN_FULL:
            return self.io_full(dl)
        if al == DRI_XIOS_FN_DISPLAY:
            return self.io_display(dl, cl)
        return DRI_ERR_XIOS_ESC_DENIED

    # --- Pillar C1: Queue-Driven Serial ---
    def _ser_update_rx_handshake(self, p: _PySerPort) -> None:
        if len(p.rx_ring) >= DRI_CCPM31_SER_HI_WATER:
            if p.rx_proto & DRI_SER_PROTO_DTR:
                p.dtr_out = 0
            if p.rx_proto & DRI_SER_PROTO_RTS:
                p.rts_out = 0
            if (p.rx_proto & DRI_SER_PROTO_XON) and not p.xoff_sent:
                p.xoff_sent = 1
                p.xoff_emitted += 1
        elif len(p.rx_ring) == 0:
            if p.rx_proto & DRI_SER_PROTO_DTR:
                p.dtr_out = 1
            if p.rx_proto & DRI_SER_PROTO_RTS:
                p.rts_out = 1
            if (p.rx_proto & DRI_SER_PROTO_XON) and p.xoff_sent:
                p.xoff_sent = 0
                p.xon_emitted += 1

    def ser_acquire_mx(self, port: int, pid: int) -> int:
        if port < 0 or port >= DRI_SER_PORTS or pid < 0:
            return DRI_ERR_INVALID
        p = self.serial[port]
        if p.mx_owner_pid >= 0 and p.mx_owner_pid != pid:
            return DRI_ERR_SER_MX_UNOWNED
        p.mx_owner_pid = pid
        return DRI_OK

    def ser_release_mx(self, port: int, pid: int) -> int:
        if port < 0 or port >= DRI_SER_PORTS or pid < 0:
            return DRI_ERR_INVALID
        p = self.serial[port]
        if p.mx_owner_pid != pid:
            return DRI_ERR_UNOWNED_MX
        p.mx_owner_pid = -1
        return DRI_OK

    def ser_isr_rx_byte(self, port: int, byte_val: int) -> int:
        if port < 0 or port >= DRI_SER_PORTS:
            return DRI_ERR_INVALID
        p = self.serial[port]
        if len(p.rx_ring) >= DRI_SER_RING_CAP:
            p.rx_overruns += 1
            return DRI_ERR_RING_FULL
        p.rx_ring.append(int(byte_val) & 0xFF)
        self._ser_update_rx_handshake(p)
        return DRI_OK

    def ser_input_rsp_step(self, port: int) -> int:
        if port < 0 or port >= DRI_SER_PORTS:
            return DRI_ERR_INVALID
        p = self.serial[port]
        if not p.rx_ring:
            self._ser_update_rx_handshake(p)
            return DRI_ERR_RING_EMPTY
        if len(p.ser_in) >= DRI_SER_IN_Q_CAP:
            return DRI_ERR_RING_FULL
        take = min(len(p.rx_ring), DRI_SER_DATA_MAX)
        buf = bytearray(DRI_SER_DATA_MAX)
        for i in range(take):
            buf[i] = p.rx_ring.popleft()
        p.ser_in.append((take, bytes(buf)))
        self._ser_update_rx_handshake(p)
        return take

    def ser_read_in_msg(self, port: int, pid: int) -> tuple[int, tuple[int, bytes] | None]:
        if port < 0 or port >= DRI_SER_PORTS:
            return DRI_ERR_INVALID, None
        p = self.serial[port]
        if p.mx_owner_pid != pid:
            return DRI_ERR_SER_MX_UNOWNED, None
        if not p.ser_in:
            return DRI_ERR_RING_EMPTY, None
        return DRI_OK, p.ser_in.popleft()

    def ser_write_out_msg(self, port: int, pid: int, raw17: bytes) -> int:
        if port < 0 or port >= DRI_SER_PORTS or len(raw17) != DRI_SER_MSG_BYTES:
            return DRI_ERR_INVALID
        p = self.serial[port]
        if p.mx_owner_pid != pid:
            return DRI_ERR_SER_MX_UNOWNED
        cmd = raw17[0]
        if cmd in (0xFE, 0xFF):
            proto = raw17[1]
            if proto > 0x07:
                return DRI_ERR_SER_PROTO_INVALID
            if cmd == 0xFE:
                p.rx_proto = proto
                self._ser_update_rx_handshake(p)
            else:
                p.tx_proto = proto
            return DRI_OK
        if cmd == 0 or cmd > DRI_SER_DATA_MAX:
            return DRI_ERR_INVALID
        if len(p.ser_out) >= DRI_SER_OUT_Q_CAP:
            return DRI_ERR_RING_FULL
        p.ser_out.append((cmd, bytes(raw17[1:])))
        return DRI_OK

    def ser_set_modem_lines(self, port: int, dsr_in: int, cts_in: int, peer_xoff: int) -> int:
        if port < 0 or port >= DRI_SER_PORTS:
            return DRI_ERR_INVALID
        p = self.serial[port]
        p.dsr_in = 1 if dsr_in else 0
        p.cts_in = 1 if cts_in else 0
        p.peer_xoff = 1 if peer_xoff else 0
        return DRI_OK

    def ser_output_rsp_step(self, port: int) -> int:
        if port < 0 or port >= DRI_SER_PORTS:
            return DRI_ERR_INVALID
        p = self.serial[port]
        if not p.ser_out:
            return DRI_ERR_RING_EMPTY
        if (
            ((p.tx_proto & DRI_SER_PROTO_DTR) and p.dsr_in == 0)
            or ((p.tx_proto & DRI_SER_PROTO_RTS) and p.cts_in == 0)
            or ((p.tx_proto & DRI_SER_PROTO_XON) and p.peer_xoff != 0)
        ):
            p.tx_stalls += 1
            return 0
        n, _ = p.ser_out.popleft()
        p.tx_bytes_sent += n
        return n

    # --- Pillar C2: 8087 Coprocessor, Shared-Code LRU, Poll & Tick ---
    def ndp_set_present(self, present: int) -> None:
        self.ndp_present = 1 if present else 0
        if not self.ndp_present:
            self.ndp_owner_pid = -1

    def ndp_assign_owner(self, pid: int) -> int:
        if not self.ndp_present:
            return DRI_ERR_NDP_ABSENT
        self.ndp_owner_pid = pid
        return DRI_OK

    def ndp_handle_exception(
        self,
        status_word: int,
        *,
        sti_before_fldenv: bool = False,
        legacy_dri_bug_mode: bool = False,
    ) -> tuple[int, int]:
        if not self.ndp_present:
            return DRI_ERR_NDP_ABSENT, -1
        if sti_before_fldenv:
            self.ndp_order_faults += 1
            return DRI_ERR_NDP_ORDER_FAULT, -1
        self.ndp_irq_masked = 1
        self.ndp_last_status_word = status_word & 0xFFFF
        self.ndp_exceptions_total += 1
        if self.ndp_owner_pid < 0:
            self.ndp_irq_masked = 0
            return DRI_OK, -1
        if legacy_dri_bug_mode:
            if status_word & DRI_NDP_NONSEVERE_MASK:
                if status_word & DRI_NDP_SEVERE_MASK:
                    self.ndp_legacy_bug_swallows += 1
                self.ndp_nonsevere_ignored += 1
                self.ndp_irq_masked = 0
                return DRI_OK, -1
            if status_word & DRI_NDP_SEVERE_MASK:
                aborted = self.ndp_owner_pid
                self.ndp_owner_pid = -1
                self.ndp_severe_aborts += 1
                self.ndp_irq_masked = 0
                return DRI_ERR_NDP_SEVERE_ABORT, aborted
            self.ndp_nonsevere_ignored += 1
            self.ndp_irq_masked = 0
            return DRI_OK, -1

        if status_word & DRI_NDP_SEVERE_MASK:
            aborted = self.ndp_owner_pid
            self.ndp_owner_pid = -1
            self.ndp_severe_aborts += 1
            self.ndp_irq_masked = 0
            return DRI_ERR_NDP_SEVERE_ABORT, aborted
        self.ndp_nonsevere_ignored += 1
        self.ndp_irq_masked = 0
        return DRI_OK, -1

    def shared_code_evict_lru(self) -> tuple[int, int]:
        best = -1
        best_seq = 0xFFFFFFFF
        for i, e in enumerate(self.shared_code):
            if e.active and e.refcount == 0 and e.lru_seq < best_seq:
                best_seq = e.lru_seq
                best = i
        if best < 0:
            return DRI_ERR_FULL, 0
        rec = self.shared_code[best].size_kb
        self.shared_used_kb = max(0, self.shared_used_kb - rec)
        self.shared_code[best] = _PySharedCode()
        self.shared_evictions += 1
        return DRI_OK, rec

    def shared_code_load(
        self,
        tag: int,
        drive_id: int,
        size_kb: int,
        g_type: int,
        has_data_group: int,
        prog_flag_7f: int,
    ) -> tuple[int, int]:
        if size_kb <= 0 or drive_id < 0 or drive_id >= DRI_CCPM31_MAX_DRIVES:
            return DRI_ERR_INVALID, -1
        if g_type == DRI_CMD_GTYPE_SHARED_CODE and has_data_group == 0:
            return DRI_ERR_SHARE_8080_FORBIDDEN, -1
        if (prog_flag_7f & DRI_CMD_FLAG_8087_REQ) and not self.ndp_present:
            return DRI_ERR_NDP_ABSENT, -1
        if g_type == DRI_CMD_GTYPE_SHARED_CODE:
            for i, e in enumerate(self.shared_code):
                if e.active and e.g_type == DRI_CMD_GTYPE_SHARED_CODE and e.tag == tag and e.drive_id == drive_id:
                    self.shared_seq += 1
                    e.refcount += 1
                    e.lru_seq = self.shared_seq
                    self.shared_hits += 1
                    return DRI_OK, i
        while self.shared_used_kb + size_kb > self.shared_budget_kb:
            rc, _ = self.shared_code_evict_lru()
            if rc != DRI_OK:
                return DRI_ERR_FULL, -1
        free_slot = next((i for i, e in enumerate(self.shared_code) if not e.active), -1)
        if free_slot < 0:
            rc, _ = self.shared_code_evict_lru()
            if rc != DRI_OK:
                return DRI_ERR_FULL, -1
            free_slot = next((i for i, e in enumerate(self.shared_code) if not e.active), -1)
        if free_slot < 0:
            return DRI_ERR_FULL, -1
        self.shared_seq += 1
        self.shared_code[free_slot] = _PySharedCode(
            active=1,
            drive_id=drive_id,
            g_type=g_type,
            prog_flag_7f=prog_flag_7f,
            tag=tag,
            size_kb=size_kb,
            refcount=1,
            lru_seq=self.shared_seq,
        )
        self.shared_used_kb += size_kb
        return DRI_OK, free_slot

    def shared_code_release(self, slot: int) -> int:
        if slot < 0 or slot >= DRI_SHARED_CODE_SLOTS:
            return DRI_ERR_INVALID
        e = self.shared_code[slot]
        if not e.active or e.refcount == 0:
            return DRI_ERR_INVALID
        e.refcount -= 1
        if e.refcount == 0 and e.g_type != DRI_CMD_GTYPE_SHARED_CODE:
            self.shared_used_kb = max(0, self.shared_used_kb - e.size_kb)
            self.shared_code[slot] = _PySharedCode()
        return DRI_OK

    def shared_code_purge_drive(self, drive_id: int) -> int:
        if drive_id < 0 or drive_id >= DRI_CCPM31_MAX_DRIVES:
            return 0
        purged = 0
        for i, e in enumerate(self.shared_code):
            if e.active and e.drive_id == drive_id and e.refcount == 0:
                self.shared_used_kb = max(0, self.shared_used_kb - e.size_kb)
                self.shared_code[i] = _PySharedCode()
                purged += 1
        return purged

    def poll_register(self, pid: int, dev_id: int) -> int:
        if pid < 0 or dev_id < 0 or dev_id >= 32:
            return DRI_ERR_INVALID
        for e in self.poll_list:
            if not e.active:
                e.active = 1
                e.dev_id = dev_id
                e.pid = pid
                return DRI_OK
        return DRI_ERR_FULL

    def poll_step(self, ready_dev_mask: int) -> list[int]:
        woken: list[int] = []
        for e in self.poll_list:
            if e.active and (ready_dev_mask & (1 << e.dev_id)):
                woken.append(e.pid)
                e.active = 0
                e.pid = -1
        return woken

    def tick_step(self, delay_list_nonempty: int) -> tuple[int, int, int]:
        f1 = 0
        f2 = 0
        pc = 0xFF
        if delay_list_nonempty:
            self.tick_flag1_sets += 1
            f1 = 1
        self.tick_accum += 1
        if self.tick_accum >= self.ticks_per_sec:
            self.tick_accum = 0
            self.sec_flag2_sets += 1
            f2 = 1
            pc = self.statline_pc_cursor
            self.statline_pc_cursor = (self.statline_pc_cursor + 1) % self.npcns
        return f1, f2, pc

    # --- Pillar C3: DIRBCB / DATBCB + XIOS.DOOR / DPH.MF / CSV ---
    def drive_set_csv(self, drv: int, dir_crc32c: int) -> None:
        if 0 <= drv < DRI_CCPM31_MAX_DRIVES:
            self.drive_csv_crc[drv] = dir_crc32c & 0xFFFFFFFF
            self.drive_ro[drv] = 0
            self.dph_mf[drv] = 0

    def door_open_irq(self, drv: int) -> int:
        if drv < 0 or drv >= DRI_CCPM31_MAX_DRIVES:
            return DRI_ERR_INVALID
        self.door_flag = 0xFF
        self.dph_mf[drv] = 0xFF
        return DRI_OK

    def door_verify_media(self, drv: int, observed_dir_crc32c: int) -> int:
        if drv < 0 or drv >= DRI_CCPM31_MAX_DRIVES:
            return DRI_ERR_INVALID
        for b in self.dir_bcbs:
            if b.drv == drv:
                b.drv = 0xFF
                b.wflg = 0
                b.owner_pid = -1
        self.dph_mf[drv] = 0
        if not any(self.dph_mf):
            self.door_flag = 0
        if (observed_dir_crc32c & 0xFFFFFFFF) != self.drive_csv_crc[drv]:
            self.drive_ro[drv] = 1
            self.media_changes_detected += 1
            return DRI_ERR_MEDIA_CHANGED
        return DRI_OK

    def bcb_access(
        self,
        is_dir: int,
        drv: int,
        record: int,
        pid: int,
        dirty_write: int,
        sequential: int,
        payload_crc32c: int,
    ) -> tuple[int, int]:
        if drv < 0 or drv >= DRI_CCPM31_MAX_DRIVES or pid < 0:
            return DRI_ERR_INVALID, -1
        if is_dir and dirty_write:
            return DRI_ERR_BCB_DIRTY_DIR, -1
        if self.door_flag and self.dph_mf[drv]:
            return DRI_ERR_MEDIA_CHANGED, -1

        pool = self.dir_bcbs if is_dir else self.dat_bcbs
        for i, b in enumerate(pool):
            if b.drv == drv and b.record == record:
                self.bcb_seq += 1
                b.lru_seq = self.bcb_seq
                b.owner_pid = pid
                b.crc32c = payload_crc32c & 0xFFFFFFFF
                if dirty_write:
                    b.wflg = 0xFF
                return DRI_OK, i

        if not is_dir and sequential and record > 0:
            for i, b in enumerate(pool):
                if b.drv == drv and b.owner_pid == pid and b.seq != 0 and b.record + 1 == record:
                    self.bcb_seq += 1
                    b.record = record
                    b.seq = min(255, b.seq + 1)
                    b.wflg = 0xFF if dirty_write else 0
                    b.lru_seq = self.bcb_seq
                    b.crc32c = payload_crc32c & 0xFFFFFFFF
                    self.datbcb_seq_reuses += 1
                    return DRI_OK, i

        owned = 0
        free_idx = -1
        proc_lru = -1
        proc_lru_seq = 0xFFFFFFFF
        glob_lru = -1
        glob_lru_seq = 0xFFFFFFFF
        for i, b in enumerate(pool):
            if b.drv == 0xFF:
                if free_idx < 0:
                    free_idx = i
                continue
            if b.owner_pid == pid:
                owned += 1
                if b.lru_seq < proc_lru_seq:
                    proc_lru_seq = b.lru_seq
                    proc_lru = i
            if b.lru_seq < glob_lru_seq:
                glob_lru_seq = b.lru_seq
                glob_lru = i

        if owned >= self.mbcbp and proc_lru >= 0:
            chosen = proc_lru
            if is_dir:
                self.dirbcb_evictions += 1
            else:
                self.datbcb_evictions += 1
        elif free_idx >= 0:
            chosen = free_idx
        elif glob_lru >= 0:
            chosen = glob_lru
            if is_dir:
                self.dirbcb_evictions += 1
            else:
                self.datbcb_evictions += 1
        else:
            return DRI_ERR_FULL, -1

        self.bcb_seq += 1
        b = pool[chosen]
        b.drv = drv
        b.record = record
        b.wflg = 0xFF if dirty_write else 0
        b.seq = 1 if sequential else 0
        b.owner_pid = pid
        b.lru_seq = self.bcb_seq
        b.crc32c = payload_crc32c & 0xFFFFFFFF
        return DRI_OK, chosen

    def snapshot(self) -> dict[str, Any]:
        return {
            "contract": CCPM31_CONTRACT,
            "top_vc": self.top_vc(),
            "z_order": list(self.priority),
            "wm_im_here": self.im_here,
            "esc_allowed": self.esc_allowed_count,
            "esc_denied": self.esc_denied_count,
            "statline_updates": self.statline_updates,
            "statline_suppressed_gfx": self.statline_suppressed_gfx,
            "serial": [
                {
                    "port": idx,
                    "io_base": hex(sp.io_base),
                    "mx_owner": sp.mx_owner_pid,
                    "rx_proto": sp.rx_proto,
                    "tx_proto": sp.tx_proto,
                    "dtr": sp.dtr_out,
                    "rts": sp.rts_out,
                    "xoff_sent": sp.xoff_sent,
                    "rx_depth": len(sp.rx_ring),
                    "ser_in_depth": len(sp.ser_in),
                    "ser_out_depth": len(sp.ser_out),
                    "tx_bytes": sp.tx_bytes_sent,
                    "tx_stalls": sp.tx_stalls,
                }
                for idx, sp in enumerate(self.serial)
            ],
            "ndp8087": {
                "present": bool(self.ndp_present),
                "owner_pid": self.ndp_owner_pid,
                "severe_aborts": self.ndp_severe_aborts,
                "order_faults": self.ndp_order_faults,
                "legacy_bug_swallows": self.ndp_legacy_bug_swallows,
            },
            "shared_code": {
                "used_kb": self.shared_used_kb,
                "budget_kb": self.shared_budget_kb,
                "hits": self.shared_hits,
                "evictions": self.shared_evictions,
            },
            "bcb_media": {
                "door_flag": self.door_flag,
                "dirbcb_evictions": self.dirbcb_evictions,
                "datbcb_evictions": self.datbcb_evictions,
                "datbcb_seq_reuses": self.datbcb_seq_reuses,
                "media_changes_detected": self.media_changes_detected,
            },
            "ctl_reg_hex": f"0x{self.pack_ctl_reg():08x}",
            "constitutional": constitutional_metadata(),
        }


# ---------------------------------------------------------------------------
# 3. 1,000-Op C99 vs Python Lockstep Verifier (`ctypes`)
# ---------------------------------------------------------------------------


class _CSerMsg(ctypes.Structure):
    _fields_ = [("count", ctypes.c_uint8), ("data", ctypes.c_uint8 * DRI_SER_DATA_MAX)]


def _c99_dir() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parents[2] / "native" / "c99"


def verify_ccpm31_c99_lockstep(ops: int = 1000, seed: int = 20261227) -> dict[str, Any]:
    """Compile `dri_ccpm31_xios.c` and verify bit-exact lockstep against `CCPM31XiosEngine`."""
    gcc = shutil.which("gcc") or shutil.which("cc")
    if not gcc:
        return {
            "contract": CCPM31_CONTRACT,
            "ok": False,
            "error": "C compiler not found",
            "constitutional": constitutional_metadata(),
        }

    cdir = _c99_dir()
    src_ccpm = cdir / "dri_ccpm31_xios.c"
    src_cern = cdir / "dri_cern_primitives.c"
    if not src_ccpm.is_file() or not src_cern.is_file():
        return {
            "contract": CCPM31_CONTRACT,
            "ok": False,
            "error": f"Missing C99 source in {cdir}",
            "constitutional": constitutional_metadata(),
        }

    rng = random.Random(int(seed))
    py = CCPM31XiosEngine(ticks_per_sec=60, npcns=4, mbcbp=4)
    divergences: list[str] = []

    with tempfile.TemporaryDirectory(prefix="gem_ccpm31_lockstep_") as td:
        so_path = pathlib.Path(td) / "libdri_ccpm31.so"
        cmd = [
            gcc,
            "-O2",
            "-std=c99",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-fPIC",
            "-shared",
            f"-I{cdir}",
            str(src_ccpm),
            str(src_cern),
            "-lm",
            "-o",
            str(so_path),
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        lib = ctypes.CDLL(str(so_path))

        # Bind signatures
        vp = ctypes.c_void_p
        u8 = ctypes.c_uint8
        u16 = ctypes.c_uint16
        u32 = ctypes.c_uint32
        i32 = ctypes.c_int32

        lib.dri_ccpm31_init.argtypes = [vp, u8, u8, u8]
        lib.dri_ccpm31_pack_ctl_reg.argtypes = [vp]
        lib.dri_ccpm31_pack_ctl_reg.restype = u32
        lib.dri_xios_top_vc.argtypes = [vp]
        lib.dri_xios_top_vc.restype = u8
        lib.dri_xios_wm_lock_sem.argtypes = [vp, u8, i32]
        lib.dri_xios_wm_lock_sem.restype = i32
        lib.dri_xios_wm_unlock_sem.argtypes = [vp, u8, i32]
        lib.dri_xios_wm_unlock_sem.restype = i32
        lib.dri_xios_io_switch.argtypes = [vp, u8]
        lib.dri_xios_io_switch.restype = i32
        lib.dri_xios_io_im_here.argtypes = [vp, u8, u8]
        lib.dri_xios_io_im_here.restype = i32
        lib.dri_xios_io_new_window.argtypes = [vp, u8, u8, u8, u8, u8]
        lib.dri_xios_io_new_window.restype = i32
        lib.dri_xios_io_full.argtypes = [vp, u8]
        lib.dri_xios_io_full.restype = i32
        lib.dri_xios_io_display.argtypes = [vp, u8, u8]
        lib.dri_xios_io_display.restype = i32
        lib.dri_xios_io_screen.argtypes = [vp, u8, u8]
        lib.dri_xios_io_screen.restype = i32
        lib.dri_xios_exec_escape.argtypes = [vp, ctypes.c_char_p]
        lib.dri_xios_exec_escape.restype = i32
        lib.dri_ser_acquire_mx.argtypes = [vp, u8, i32]
        lib.dri_ser_acquire_mx.restype = i32
        lib.dri_ser_release_mx.argtypes = [vp, u8, i32]
        lib.dri_ser_release_mx.restype = i32
        lib.dri_ser_isr_rx_byte.argtypes = [vp, u8, u8]
        lib.dri_ser_isr_rx_byte.restype = i32
        lib.dri_ser_input_rsp_step.argtypes = [vp, u8]
        lib.dri_ser_input_rsp_step.restype = i32
        lib.dri_ser_read_in_msg.argtypes = [vp, u8, i32, ctypes.POINTER(_CSerMsg)]
        lib.dri_ser_read_in_msg.restype = i32
        lib.dri_ser_write_out_msg.argtypes = [vp, u8, i32, ctypes.c_char_p]
        lib.dri_ser_write_out_msg.restype = i32
        lib.dri_ser_set_modem_lines.argtypes = [vp, u8, u8, u8, u8]
        lib.dri_ser_set_modem_lines.restype = i32
        lib.dri_ser_output_rsp_step.argtypes = [vp, u8]
        lib.dri_ser_output_rsp_step.restype = i32
        lib.dri_ndp_set_present.argtypes = [vp, u8]
        lib.dri_ndp_assign_owner.argtypes = [vp, i32]
        lib.dri_ndp_assign_owner.restype = i32
        lib.dri_ndp_handle_exception.argtypes = [vp, u16, u8, u8, ctypes.POINTER(i32)]
        lib.dri_ndp_handle_exception.restype = i32
        lib.dri_shared_code_load.argtypes = [vp, u32, u8, u32, u8, u8, u8, ctypes.POINTER(u32)]
        lib.dri_shared_code_load.restype = i32
        lib.dri_shared_code_release.argtypes = [vp, u32]
        lib.dri_shared_code_release.restype = i32
        lib.dri_shared_code_purge_drive.argtypes = [vp, u8]
        lib.dri_shared_code_purge_drive.restype = u32
        lib.dri_poll_register.argtypes = [vp, i32, u8]
        lib.dri_poll_register.restype = i32
        lib.dri_poll_step.argtypes = [vp, u32, ctypes.POINTER(i32), u32]
        lib.dri_poll_step.restype = u32
        lib.dri_tick_step.argtypes = [vp, u8, ctypes.POINTER(u8), ctypes.POINTER(u8), ctypes.POINTER(u8)]
        lib.dri_drive_set_csv.argtypes = [vp, u8, u32]
        lib.dri_door_open_irq.argtypes = [vp, u8]
        lib.dri_door_open_irq.restype = i32
        lib.dri_door_verify_media.argtypes = [vp, u8, u32]
        lib.dri_door_verify_media.restype = i32
        lib.dri_bcb_access.argtypes = [vp, u8, u8, u32, i32, u8, u8, u32, ctypes.POINTER(u32)]
        lib.dri_bcb_access.restype = i32

        # 8-byte aligned generous zero-heap context buffer (dri_ccpm31_ctx_t < 2 KiB)
        c_buf = (ctypes.c_uint64 * 1024)()
        c_ptr = ctypes.cast(c_buf, vp)
        lib.dri_ccpm31_init(c_ptr, 60, 4, 4)

        # Seed drive 0 & 1 CSV checksums
        for d, crc in ((0, 0x10203040), (1, 0x55667788)):
            py.drive_set_csv(d, crc)
            lib.dri_drive_set_csv(c_ptr, d, crc)

        op_counts: dict[str, int] = {}
        loaded_slots: list[int] = []
        last_seq_rec: dict[tuple[int, int], int] = {}

        for step in range(int(ops)):
            op = rng.choice(
                [
                    "wm_sem",
                    "wm_win",
                    "wm_esc",
                    "wm_gfx",
                    "ser_mx",
                    "ser_rx",
                    "ser_tx",
                    "ndp_exc",
                    "shared",
                    "poll_tick",
                    "bcb",
                    "door",
                ]
            )
            op_counts[op] = op_counts.get(op, 0) + 1

            if op == "wm_sem":
                vc = rng.randrange(DRI_CCPM31_MAX_VCS)
                pid = rng.randint(1, 3)
                if rng.random() < 0.5:
                    rc_py = py.wm_lock_sem(vc, pid)
                    rc_c = lib.dri_xios_wm_lock_sem(c_ptr, vc, pid)
                else:
                    rc_py = py.wm_unlock_sem(vc, pid)
                    rc_c = lib.dri_xios_wm_unlock_sem(c_ptr, vc, pid)
                if rc_py != rc_c:
                    divergences.append(f"step {step} wm_sem: py={rc_py} c={rc_c}")

            elif op == "wm_win":
                vc = rng.randrange(DRI_CCPM31_MAX_VCS)
                sub = rng.randrange(4)
                if sub == 0:
                    top = rng.randint(0, 10)
                    bot = rng.randint(top, 23)
                    left = rng.randint(0, 30)
                    right = rng.randint(left, 79)
                    rc_py = py.io_new_window(vc, top, left, bot, right)
                    rc_c = lib.dri_xios_io_new_window(c_ptr, vc, top, left, bot, right)
                elif sub == 1:
                    rc_py = py.io_full(vc)
                    rc_c = lib.dri_xios_io_full(c_ptr, vc)
                elif sub == 2:
                    rc_py = py.io_switch(vc)
                    rc_c = lib.dri_xios_io_switch(c_ptr, vc)
                else:
                    st = rng.randint(0, 3)
                    dl = vc if rng.random() < 0.7 else 0xFF
                    rc_py = py.io_im_here(st, dl)
                    rc_c = lib.dri_xios_io_im_here(c_ptr, st, dl)
                if rc_py != rc_c:
                    divergences.append(f"step {step} wm_win({sub}): py={rc_py} c={rc_c}")

            elif op == "wm_esc":
                al = rng.choice([7, 8, 11, 18, 19, 20, 21, 22, 23, 24, 36])
                vc = rng.randrange(DRI_CCPM31_MAX_VCS)
                seq = bytes([0x1B, ord("!"), al, 0, 60, 18, 1, 2, vc, 1])
                rc_py = py.exec_escape(seq)
                rc_c = lib.dri_xios_exec_escape(c_ptr, seq)
                if rc_py != rc_c:
                    divergences.append(f"step {step} wm_esc(al={al}): py={rc_py} c={rc_c}")

            elif op == "wm_gfx":
                vc = rng.randrange(DRI_CCPM31_MAX_VCS)
                mode = rng.randint(0, 1)
                rc_py = py.io_screen(vc, mode)
                rc_c = lib.dri_xios_io_screen(c_ptr, vc, mode)
                if rc_py != rc_c:
                    divergences.append(f"step {step} wm_gfx: py={rc_py} c={rc_c}")

            elif op == "ser_mx":
                port = rng.randrange(DRI_SER_PORTS)
                pid = rng.randint(1, 2)
                if rng.random() < 0.65:
                    rc_py = py.ser_acquire_mx(port, pid)
                    rc_c = lib.dri_ser_acquire_mx(c_ptr, port, pid)
                else:
                    rc_py = py.ser_release_mx(port, pid)
                    rc_c = lib.dri_ser_release_mx(c_ptr, port, pid)
                if rc_py != rc_c:
                    divergences.append(f"step {step} ser_mx: py={rc_py} c={rc_c}")

            elif op == "ser_rx":
                port = rng.randrange(DRI_SER_PORTS)
                sub = rng.randrange(3)
                if sub == 0:
                    bval = rng.randint(32, 126)
                    rc_py = py.ser_isr_rx_byte(port, bval)
                    rc_c = lib.dri_ser_isr_rx_byte(c_ptr, port, bval)
                    if rc_py != rc_c:
                        divergences.append(f"step {step} ser_rx_byte: py={rc_py} c={rc_c}")
                elif sub == 1:
                    rc_py = py.ser_input_rsp_step(port)
                    rc_c = lib.dri_ser_input_rsp_step(c_ptr, port)
                    if rc_py != rc_c:
                        divergences.append(f"step {step} ser_in_rsp: py={rc_py} c={rc_c}")
                else:
                    pid = rng.randint(1, 2)
                    c_msg = _CSerMsg()
                    rc_py, py_msg = py.ser_read_in_msg(port, pid)
                    rc_c = lib.dri_ser_read_in_msg(c_ptr, port, pid, ctypes.byref(c_msg))
                    if rc_py != rc_c or (rc_py == DRI_OK and py_msg is not None and py_msg[0] != c_msg.count):
                        divergences.append(f"step {step} ser_read: py={rc_py} c={rc_c}")

            elif op == "ser_tx":
                port = rng.randrange(DRI_SER_PORTS)
                sub = rng.randrange(3)
                if sub == 0:
                    pid = rng.randint(1, 2)
                    kind = rng.choice(["data", "rx_proto", "tx_proto", "bad_proto"])
                    raw17 = bytearray(17)
                    if kind == "data":
                        n = rng.randint(1, 16)
                        raw17[0] = n
                        for k in range(n):
                            raw17[1 + k] = 65 + k
                    elif kind == "rx_proto":
                        raw17[0] = 0xFE
                        raw17[1] = rng.randint(0, 7)
                    elif kind == "tx_proto":
                        raw17[0] = 0xFF
                        raw17[1] = rng.randint(0, 7)
                    else:
                        raw17[0] = 0xFE
                        raw17[1] = 0x09
                    b17 = bytes(raw17)
                    rc_py = py.ser_write_out_msg(port, pid, b17)
                    rc_c = lib.dri_ser_write_out_msg(c_ptr, port, pid, b17)
                    if rc_py != rc_c:
                        divergences.append(f"step {step} ser_write: py={rc_py} c={rc_c}")
                elif sub == 1:
                    dsr, cts, xoff = rng.randint(0, 1), rng.randint(0, 1), rng.randint(0, 1)
                    rc_py = py.ser_set_modem_lines(port, dsr, cts, xoff)
                    rc_c = lib.dri_ser_set_modem_lines(c_ptr, port, dsr, cts, xoff)
                    if rc_py != rc_c:
                        divergences.append(f"step {step} ser_modem: py={rc_py} c={rc_c}")
                else:
                    rc_py = py.ser_output_rsp_step(port)
                    rc_c = lib.dri_ser_output_rsp_step(c_ptr, port)
                    if rc_py != rc_c:
                        divergences.append(f"step {step} ser_out_rsp: py={rc_py} c={rc_c}")

            elif op == "ndp_exc":
                sub = rng.randrange(3)
                if sub == 0:
                    pid = rng.randint(1, 15)
                    rc_py = py.ndp_assign_owner(pid)
                    rc_c = lib.dri_ndp_assign_owner(c_ptr, pid)
                    if rc_py != rc_c:
                        divergences.append(f"step {step} ndp_assign: py={rc_py} c={rc_c}")
                elif sub == 1:
                    sw = rng.choice([0x0001, 0x0004, 0x0020, 0x0021, 0x0006, 0x003A, 0x003F])
                    sti = 1 if rng.random() < 0.2 else 0
                    leg = 1 if rng.random() < 0.25 else 0
                    c_ab = i32(-1)
                    rc_py, py_ab = py.ndp_handle_exception(sw, sti_before_fldenv=bool(sti), legacy_dri_bug_mode=bool(leg))
                    rc_c = lib.dri_ndp_handle_exception(c_ptr, sw, sti, leg, ctypes.byref(c_ab))
                    if rc_py != rc_c or py_ab != c_ab.value:
                        divergences.append(f"step {step} ndp_exc: py=({rc_py},{py_ab}) c=({rc_c},{c_ab.value})")
                else:
                    pres = rng.randint(0, 1)
                    py.ndp_set_present(pres)
                    lib.dri_ndp_set_present(c_ptr, pres)

            elif op == "shared":
                sub = rng.choices([0, 1, 2], weights=[5, 4, 1], k=1)[0]
                if sub == 0:
                    tag = rng.randint(1, 4)
                    drv = rng.randint(0, 1)
                    sz = rng.choice([256, 384, 512])
                    gt = rng.choice([DRI_CMD_GTYPE_SHARED_CODE, DRI_CMD_GTYPE_SHARED_CODE, DRI_CMD_GTYPE_CODE])
                    hd = 1 if rng.random() < 0.85 else 0
                    pf = rng.choice([0, DRI_CMD_FLAG_8087_REQ, DRI_CMD_FLAG_8087_OPT])
                    c_slot = u32(0)
                    rc_py, py_slot = py.shared_code_load(tag, drv, sz, gt, hd, pf)
                    rc_c = lib.dri_shared_code_load(c_ptr, tag, drv, sz, gt, hd, pf, ctypes.byref(c_slot))
                    if rc_py != rc_c or (rc_py == DRI_OK and py_slot != int(c_slot.value)):
                        divergences.append(f"step {step} shared_load: py=({rc_py},{py_slot}) c=({rc_c},{c_slot.value})")
                    elif rc_py == DRI_OK:
                        loaded_slots.append(py_slot)
                elif sub == 1 and loaded_slots:
                    sl = loaded_slots.pop(0)
                    rc_py = py.shared_code_release(sl)
                    rc_c = lib.dri_shared_code_release(c_ptr, sl)
                    if rc_py != rc_c:
                        divergences.append(f"step {step} shared_rel: py={rc_py} c={rc_c}")
                else:
                    drv = rng.randint(0, 1)
                    p_py = py.shared_code_purge_drive(drv)
                    p_c = int(lib.dri_shared_code_purge_drive(c_ptr, drv))
                    if p_py != p_c:
                        divergences.append(f"step {step} shared_purge: py={p_py} c={p_c}")

            elif op == "poll_tick":
                if rng.random() < 0.5:
                    if rng.random() < 0.5:
                        pid, dev = rng.randint(1, 20), rng.randint(0, 7)
                        rc_py = py.poll_register(pid, dev)
                        rc_c = lib.dri_poll_register(c_ptr, pid, dev)
                        if rc_py != rc_c:
                            divergences.append(f"step {step} poll_reg: py={rc_py} c={rc_c}")
                    else:
                        mask = rng.randint(0, 255)
                        c_out = (i32 * 16)()
                        w_py = py.poll_step(mask)
                        w_c = int(lib.dri_poll_step(c_ptr, mask, c_out, 16))
                        if len(w_py) != w_c or w_py != [c_out[i] for i in range(w_c)]:
                            divergences.append(f"step {step} poll_step: py={w_py} c={[c_out[i] for i in range(w_c)]}")
                else:
                    dn = rng.randint(0, 1)
                    cf1, cf2, cpc = u8(0), u8(0), u8(0)
                    pf1, pf2, ppc = py.tick_step(dn)
                    lib.dri_tick_step(c_ptr, dn, ctypes.byref(cf1), ctypes.byref(cf2), ctypes.byref(cpc))
                    if (pf1, pf2, ppc) != (cf1.value, cf2.value, cpc.value):
                        divergences.append(f"step {step} tick: py={(pf1,pf2,ppc)} c={(cf1.value,cf2.value,cpc.value)}")

            elif op == "bcb":
                is_dir = 0 if rng.random() < 0.75 else 1
                drv = rng.randint(0, 1)
                pid = rng.randint(1, 3)
                seq = 1 if (not is_dir and rng.random() < 0.65) else 0
                if seq and (drv, pid) in last_seq_rec:
                    rec = last_seq_rec[(drv, pid)] + 1
                else:
                    rec = rng.randint(1, 12)
                dirty = rng.randint(0, 1)
                crc = rng.randint(0, 0xFFFF)
                c_slot = u32(0)
                rc_py, py_slot = py.bcb_access(is_dir, drv, rec, pid, dirty, seq, crc)
                rc_c = lib.dri_bcb_access(c_ptr, is_dir, drv, rec, pid, dirty, seq, crc, ctypes.byref(c_slot))
                if rc_py != rc_c or (rc_py == DRI_OK and py_slot != int(c_slot.value)):
                    divergences.append(f"step {step} bcb: py=({rc_py},{py_slot}) c=({rc_c},{c_slot.value})")
                elif rc_py == DRI_OK and seq:
                    last_seq_rec[(drv, pid)] = rec

            elif op == "door":
                drv = rng.randint(0, 1)
                if rng.random() < 0.5:
                    rc_py = py.door_open_irq(drv)
                    rc_c = lib.dri_door_open_irq(c_ptr, drv)
                else:
                    obs = py.drive_csv_crc[drv] if rng.random() < 0.6 else 0xBADF00D
                    rc_py = py.door_verify_media(drv, obs)
                    rc_c = lib.dri_door_verify_media(c_ptr, drv, obs)
                if rc_py != rc_c:
                    divergences.append(f"step {step} door: py={rc_py} c={rc_c}")

            # Verify bit-exact control register and top VC on every single step
            if py.top_vc() != int(lib.dri_xios_top_vc(c_ptr)):
                divergences.append(f"step {step} top_vc mismatch")
            if py.pack_ctl_reg() != int(lib.dri_ccpm31_pack_ctl_reg(c_ptr)):
                divergences.append(
                    f"step {step} ctl_reg mismatch: py=0x{py.pack_ctl_reg():08x} c=0x{int(lib.dri_ccpm31_pack_ctl_reg(c_ptr)):08x}"
                )

    result: dict[str, Any] = {
        "contract": CCPM31_CONTRACT,
        "ok": len(divergences) == 0,
        "ops_tested": int(ops),
        "seed": int(seed),
        "divergences": len(divergences),
        "sample_divergences": divergences[:10],
        "op_counts": op_counts,
        "esc_allowed": py.esc_allowed_count,
        "esc_denied": py.esc_denied_count,
        "ndp_severe_aborts": py.ndp_severe_aborts,
        "ndp_order_faults": py.ndp_order_faults,
        "ndp_legacy_bug_swallows": py.ndp_legacy_bug_swallows,
        "shared_hits": py.shared_hits,
        "shared_evictions": py.shared_evictions,
        "datbcb_seq_reuses": py.datbcb_seq_reuses,
        "media_changes_detected": py.media_changes_detected,
        "ctl_reg_hex": f"0x{py.pack_ctl_reg():08x}",
        "constitutional": constitutional_metadata(),
    }
    payload = json.dumps(result, sort_keys=True, separators=(",", ":")).encode("utf-8")
    result["receipt_sha384"] = hashlib.sha384(payload).hexdigest()
    return result
