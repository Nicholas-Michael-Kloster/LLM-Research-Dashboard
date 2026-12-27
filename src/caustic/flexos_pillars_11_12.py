"""Clean-room Digital Research FlexOS 286/386 Pillars 11-12 for Unified Bicameral GEM OS.

Provides:
  1. Pillar 11-12 Python twin (`FlexOSNetV86Engine`) + C99 `ctypes` lockstep verifier
     (`verify_flexos_net_v86_c99_lockstep`) against `native/c99/dri_flexos_net_v86.{h,c}`:
     - FlexNet `NET:` engine: write-once `LOCLNAME` (`E_LNAMESET`), well-known sockets
       (`DRIRQSTR`, `DRISRVR`, `DRINAMES`), `AWAIT_CONNECT`, `CONNECT`, `DISCONNECT`,
       `CANCEL`, `DG_SEND`, `DG_RECEIVE` (`E_MOREDATA`, `E_REQTMO`), and bounded
       `NOIP` pool (`128 B/op`, `DRI_NET_NOIP_MAX = 32`, `E_NO_OIP`).
     - `sm:` shared-memory manager (`CREATE`, `OPEN`, `GET`, `LOCK`, `UNLOCK`,
       `READ`, `WRITE`, `CLOSE`, `DELETE`) with hard `mid == 0` locality firewall
       (`DRI_ERR_SM_REMOTE_DENIED` whenever `mid != 0`).
     - Removable subdriver lifecycle (`INSTAT` 5-state machine, bit 5 removable vs
       permanent `DRI_ERR_SUBDRV_PERMANENT`, bit 10 `SUBDRIVE` uninstall gate).
     - 80386 V86/DAE trap-and-emulate engine (`EFLAGS.VM=1`, `CPL=3`, `IOPL<3`,
       `EXGATE` traps on `CLI`/`STI`/`IN`/`OUT`/`INT`/`PUSHF`/`POPF`, `MRANGE_V86`
       `[0, 0x10FFEF]`, and virtualized `DR0-DR3`/`DR6`/`DR7` watchpoints).
  2. `FlexWindowManager`: 6 concurrent windows over Pillar 10 3-plane `VFRAME`
     (`PCP_CHAR`/`PCP_ATTR`/`PCP_EXT`), cyclic `PREV`/`NEXT`, `StatusWindow`,
     and preemptive cross-window `MessageWindow` with defer-to-Status-Window.
  3. `FlexSpooler`: bounded SFE <-> Despooler message queue registered via
     Pillar 10 `DriverManager` (`DH`/`DLE`) with `A_NODESCT` queue peeking.
  4. `MultiportSerialDriver`: 8-port ARNET multiport UART driver registered via
     Pillar 10 `DriverManager` (`DH`/`DLE`, `nbrunits=8`, `DHF_USYNC`).

Constitutional invariants enforced: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import ctypes
import pathlib
import random
import shutil
import subprocess
import tempfile
from collections import deque
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any, Mapping

from .ccpm_kernel import (
    PCP_ATTR,
    PCP_CHAR,
    PCP_EXT,
    VirtualConsoleManager,
    constitutional_metadata,
)
from .flexos_drivers import (
    A_NODESCT,
    DHF_DSYNC,
    DHF_USYNC,
    DRI_ERR_FULL,
    DRI_ERR_INVALID,
    DRI_OK,
    DriverHeader,
    DriverManager,
    DriverRequestBlock,
    Rect,
    rc_intersect,
)

FLEXOS_PILLARS_11_12_CONTRACT = "gem-flexos-pillars-11-12/v1.0"

# Mirror of dri_abi.yaml -> dri_kernel_abi.h (Pillars 11-12 additive limits & errors)
DRI_MAX_PROCS = 32
DRI_ERR_UNOWNED_MX = -5
DRI_ERR_LOCK_CONFLICT = -8

DRI_NET_MAX_CONNS = 16
DRI_NET_NOIP_MAX = 32
DRI_NET_OIP_BYTES = 128
DRI_NET_MAX_DGRAM = 256
DRI_NET_MAX_SOCKETS = 16
DRI_NET_NAME_LEN = 16
DRI_SM_MAX_REGIONS = 16
DRI_SM_BUF_BYTES = 256
DRI_SUBDRV_MAX_SLOTS = 16
DRI_SUBDRV_REMOVABLE = 0x20
DRI_SUBDRV_UNINSTALL = 0x400
DRI_WM_MAX_WINDOWS = 6
DRI_V86_MAX_ADDR = 0x10FFEF
DRI_V86_DR_SLOTS = 4

DRI_ERR_SM_REMOTE_DENIED = -61
DRI_ERR_NET_LNAMESET = -62
DRI_ERR_NET_NO_OIP = -63
DRI_ERR_NET_CONFAIL = -64
DRI_ERR_NET_MOREDATA = -65
DRI_ERR_NET_REQTMO = -66
DRI_ERR_SUBDRV_PERMANENT = -67
DRI_ERR_V86_PRIV_TRAP = -68
DRI_ERR_V86_RANGE_FAULT = -69
DRI_ERR_WM_FULL = -70

DRI_NET_SOCK_DRIRQSTR = 0
DRI_NET_SOCK_DRISRVR = 1
DRI_NET_SOCK_DRINAMES = 2

DRI_EFLAGS_IF_BIT = 0x00000200
DRI_EFLAGS_IOPL_POS = 12
DRI_EFLAGS_VM_BIT = 0x00020000

DRI_DR_ACCESS_EXEC = 0
DRI_DR_ACCESS_WRITE = 1
DRI_DR_ACCESS_READ = 2

DRI_SUBDRV_FLAG_NEEDSD = 0x0001


class NetSvc(IntEnum):
    CONNECT = 0xC1
    AWAIT_CONNECT = 0xC2
    DISCONNECT = 0xC3
    CANCEL = 0xC4
    DG_SEND = 0xC6
    DG_RECEIVE = 0x87


class NetConnState(IntEnum):
    FREE = 0
    LISTENING = 1
    CONNECTED = 2
    DISCONNECTED = 3
    CANCELLED = 4


class SubdrvInstat(IntEnum):
    NOTINSTALLED = 0
    NEEDSD = 1
    RMOWNED = 2
    DVROWNED = 3
    OPT = 4


class V86Op(IntEnum):
    NOP = 0
    CLI = 1
    STI = 2
    IN = 3
    OUT = 4
    INT = 5
    PUSHF = 6
    POPF = 7


class DrKind(IntEnum):
    DB_EXE = 0
    DB_WRT = 1
    DB_RW = 3


class DrLen(IntEnum):
    DB_BYTE = 0
    DB_WORD = 1
    DB_LONG = 3


def _norm_name(name: str | None) -> str | None:
    if not name:
        return None
    s = str(name)[: DRI_NET_NAME_LEN - 1].upper()
    return s if s else None


# ---------------------------------------------------------------------------
# 1. Exact Python Twin of C99 `dri_flexos_net_v86.{h,c}`
# ---------------------------------------------------------------------------


@dataclass
class _PyNetSocket:
    active: bool = False
    well_known: bool = False
    owner_pid: int = 0
    name: str = ""


@dataclass
class _PyNetConn:
    active: bool = False
    state: int = int(NetConnState.FREE)
    oip_held: bool = False
    rx_oip_held: bool = False
    peer_conn_id: int = -1
    sock_id: int = 0
    owner_pid: int = 0
    local_mid: int = 0
    remote_mid: int = 0
    rx_buf: bytearray = field(default_factory=lambda: bytearray(DRI_NET_MAX_DGRAM))
    rx_len: int = 0
    rx_read_off: int = 0


@dataclass
class _PySmRegion:
    active: bool = False
    marked_delete: bool = False
    sem_locked: bool = False
    sem_owner_pid: int = -1
    key: int = 0
    size: int = 0
    security: int = 0
    user_id: int = 0
    group_id: int = 0
    open_count: int = 0
    open_pid_mask: int = 0
    ubuffer_va: int = 0
    sbuffer_pa: int = 0
    name: str = ""
    data: bytearray = field(default_factory=lambda: bytearray(DRI_SM_BUF_BYTES))


@dataclass
class _PySubdrvSlot:
    active: bool = False
    instat: int = int(SubdrvInstat.NOTINSTALLED)
    flags: int = 0
    parent_id: int = -1
    child_count: int = 0
    owner_pid: int = 0
    name: str = ""


@dataclass
class _PyV86Ctx:
    vm_active: bool = False
    cpl: int = 0
    iopl: int = 0
    vif: bool = False
    eflags: int = 0
    exgate_traps: int = 0
    range_faults: int = 0
    dr_hits: int = 0
    last_trap_op: int = 0
    last_trap_arg: int = 0
    dr_addr: list[int] = field(default_factory=lambda: [0, 0, 0, 0])
    dr6: int = 0
    dr7: int = 0


class FlexOSNetV86Engine:
    """Pure-Python deterministic twin of C99 `dri_flexos_net_v86.{h,c}`."""

    def __init__(self) -> None:
        self.loclname_set: bool = False
        self.loclname: str = ""
        self.noip_active: int = 0
        self.noip_peak: int = 0
        self.extra_oip_held: int = 0
        self.noip_rejections: int = 0
        self.lnameset_rejections: int = 0
        self.net_cancel_count: int = 0
        self.net_timeout_count: int = 0
        self.net_moredata_count: int = 0

        self.sockets: list[_PyNetSocket] = [_PyNetSocket() for _ in range(DRI_NET_MAX_SOCKETS)]
        self.sockets[DRI_NET_SOCK_DRIRQSTR] = _PyNetSocket(active=True, well_known=True, name="DRIRQSTR")
        self.sockets[DRI_NET_SOCK_DRISRVR] = _PyNetSocket(active=True, well_known=True, name="DRISRVR")
        self.sockets[DRI_NET_SOCK_DRINAMES] = _PyNetSocket(active=True, well_known=True, name="DRINAMES")

        self.conns: list[_PyNetConn] = [_PyNetConn() for _ in range(DRI_NET_MAX_CONNS)]

        self.sm_active_count: int = 0
        self.sm_remote_denials: int = 0
        self.sm_next_key: int = 1
        self.sm: list[_PySmRegion] = [_PySmRegion() for _ in range(DRI_SM_MAX_REGIONS)]

        self.subdrv_active_count: int = 0
        self.subdrv_perm_blocks: int = 0
        self.subdrv_uninstall_count: int = 0
        self.subdrvs: list[_PySubdrvSlot] = [_PySubdrvSlot() for _ in range(DRI_SUBDRV_MAX_SLOTS)]

        self.v86: _PyV86Ctx = _PyV86Ctx()

    def _oip_take(self) -> int:
        if self.noip_active >= DRI_NET_NOIP_MAX:
            self.noip_rejections += 1
            return DRI_ERR_NET_NO_OIP
        self.noip_active += 1
        if self.noip_active > self.noip_peak:
            self.noip_peak = self.noip_active
        return DRI_OK

    def _oip_give(self) -> None:
        if self.noip_active > 0:
            self.noip_active -= 1

    def ctl_reg(self) -> int:
        dr_mask = 0
        for i in range(DRI_V86_DR_SLOTS):
            if self.v86.dr7 & (1 << (2 * i)):
                dr_mask |= 1 << i
        sm_cnt = min(31, self.sm_active_count)
        noip_cnt = min(63, self.noip_active)
        sub_cnt = min(31, self.subdrv_active_count)
        trap_cnt = min(31, self.v86.exgate_traps)
        reg = 0
        reg |= (1 if self.loclname_set else 0) << 0
        reg |= (1 if self.v86.vm_active else 0) << 1
        reg |= (self.v86.cpl & 0x3) << 2
        reg |= (self.v86.iopl & 0x3) << 4
        reg |= (1 if self.v86.vif else 0) << 6
        reg |= (dr_mask & 0xF) << 7
        reg |= (sm_cnt & 0x1F) << 11
        reg |= (noip_cnt & 0x3F) << 16
        reg |= (sub_cnt & 0x1F) << 22
        reg |= (trap_cnt & 0x1F) << 27
        return reg & 0xFFFFFFFF

    # --- 1. FlexNet NET: ---

    def net_set_loclname(self, name: str) -> int:
        norm = _norm_name(name)
        if not norm:
            return DRI_ERR_INVALID
        if self.loclname_set:
            self.lnameset_rejections += 1
            return DRI_ERR_NET_LNAMESET
        self.loclname = norm
        self.loclname_set = True
        return DRI_OK

    def net_lookup_socket(self, name: str) -> int:
        norm = _norm_name(name)
        if not norm:
            return DRI_ERR_INVALID
        for i, s in enumerate(self.sockets):
            if s.active and s.name == norm:
                return i
        return DRI_ERR_INVALID

    def net_register_socket(self, name: str, owner_pid: int) -> tuple[int, int]:
        norm = _norm_name(name)
        if owner_pid < 0 or owner_pid >= DRI_MAX_PROCS or not norm:
            return DRI_ERR_INVALID, 0
        if self.net_lookup_socket(norm) >= 0:
            return DRI_ERR_INVALID, 0
        for i, s in enumerate(self.sockets):
            if not s.active:
                s.active = True
                s.well_known = False
                s.owner_pid = int(owner_pid)
                s.name = norm
                return DRI_OK, i
        return DRI_ERR_FULL, 0

    def net_oip_reserve(self) -> int:
        rc = self._oip_take()
        if rc == DRI_OK:
            self.extra_oip_held += 1
        return rc

    def net_oip_release(self) -> int:
        if self.extra_oip_held == 0:
            return DRI_ERR_INVALID
        self.extra_oip_held -= 1
        self._oip_give()
        return DRI_OK

    def net_oip_memory_bytes(self) -> int:
        return self.noip_active * DRI_NET_OIP_BYTES

    def _alloc_conn_slot(self) -> int:
        for i, c in enumerate(self.conns):
            if not c.active:
                return i
        return -1

    def net_await_connect(self, owner_pid: int, sock_name: str) -> tuple[int, int]:
        if owner_pid < 0 or owner_pid >= DRI_MAX_PROCS:
            return DRI_ERR_INVALID, 0
        sock_id = self.net_lookup_socket(sock_name)
        if sock_id < 0:
            return DRI_ERR_NET_CONFAIL, 0
        slot = self._alloc_conn_slot()
        if slot < 0:
            return DRI_ERR_FULL, 0
        rc = self._oip_take()
        if rc != DRI_OK:
            return rc, 0
        self.conns[slot] = _PyNetConn(
            active=True,
            state=int(NetConnState.LISTENING),
            oip_held=True,
            peer_conn_id=-1,
            sock_id=sock_id,
            owner_pid=int(owner_pid),
        )
        return DRI_OK, slot

    def net_connect(self, owner_pid: int, remote_mid: int, sock_name: str) -> tuple[int, int]:
        if owner_pid < 0 or owner_pid >= DRI_MAX_PROCS:
            return DRI_ERR_INVALID, 0
        sock_id = self.net_lookup_socket(sock_name)
        if sock_id < 0:
            return DRI_ERR_NET_CONFAIL, 0
        srv_idx = -1
        for i, c in enumerate(self.conns):
            if c.active and c.state == int(NetConnState.LISTENING) and c.sock_id == sock_id:
                srv_idx = i
                break
        if srv_idx < 0:
            return DRI_ERR_NET_CONFAIL, 0
        cli_idx = self._alloc_conn_slot()
        if cli_idx < 0:
            return DRI_ERR_FULL, 0
        rc = self._oip_take()
        if rc != DRI_OK:
            return rc, 0
        self.conns[cli_idx] = _PyNetConn(
            active=True,
            state=int(NetConnState.CONNECTED),
            oip_held=True,
            peer_conn_id=srv_idx,
            sock_id=sock_id,
            owner_pid=int(owner_pid),
            local_mid=0,
            remote_mid=int(remote_mid) & 0xFFFFFFFF,
        )
        srv = self.conns[srv_idx]
        srv.state = int(NetConnState.CONNECTED)
        srv.peer_conn_id = cli_idx
        srv.remote_mid = int(remote_mid) & 0xFFFFFFFF
        return DRI_OK, cli_idx

    def _teardown_conn(self, conn_id: int, final_state: int) -> int:
        if conn_id < 0 or conn_id >= DRI_NET_MAX_CONNS:
            return DRI_ERR_INVALID
        c = self.conns[conn_id]
        if not c.active:
            return DRI_ERR_INVALID
        if 0 <= c.peer_conn_id < DRI_NET_MAX_CONNS:
            peer = self.conns[c.peer_conn_id]
            if peer.active and peer.peer_conn_id == conn_id:
                peer.peer_conn_id = -1
                peer.state = int(NetConnState.DISCONNECTED)
        if c.oip_held:
            c.oip_held = False
            self._oip_give()
        if c.rx_oip_held:
            c.rx_oip_held = False
            self._oip_give()
        c.rx_len = 0
        c.rx_read_off = 0
        c.peer_conn_id = -1
        c.state = final_state
        c.active = False
        return DRI_OK

    def net_disconnect(self, conn_id: int) -> int:
        return self._teardown_conn(conn_id, int(NetConnState.DISCONNECTED))

    def net_cancel(self, conn_id: int) -> int:
        rc = self._teardown_conn(conn_id, int(NetConnState.CANCELLED))
        if rc == DRI_OK:
            self.net_cancel_count += 1
        return rc

    def net_dg_send(self, conn_id: int, payload: bytes) -> int:
        n = len(payload)
        if conn_id < 0 or conn_id >= DRI_NET_MAX_CONNS or n == 0 or n > DRI_NET_MAX_DGRAM:
            return DRI_ERR_INVALID
        src = self.conns[conn_id]
        if not src.active or src.state != int(NetConnState.CONNECTED) or not (0 <= src.peer_conn_id < DRI_NET_MAX_CONNS):
            return DRI_ERR_NET_CONFAIL
        dst = self.conns[src.peer_conn_id]
        if not dst.active or dst.state != int(NetConnState.CONNECTED):
            return DRI_ERR_NET_CONFAIL
        if dst.rx_len > dst.rx_read_off:
            return DRI_ERR_FULL
        rc = self._oip_take()
        if rc != DRI_OK:
            return rc
        dst.rx_buf[:n] = payload
        dst.rx_len = n
        dst.rx_read_off = 0
        dst.rx_oip_held = True
        return DRI_OK

    def net_dg_receive(self, conn_id: int, cap: int, timeout_if_empty: bool = False) -> tuple[int, bytes]:
        if conn_id < 0 or conn_id >= DRI_NET_MAX_CONNS or cap <= 0:
            return DRI_ERR_INVALID, b""
        c = self.conns[conn_id]
        if not c.active:
            return DRI_ERR_NET_CONFAIL, b""
        if c.rx_read_off >= c.rx_len:
            if timeout_if_empty:
                self.net_timeout_count += 1
                return DRI_ERR_NET_REQTMO, b""
            return DRI_OK, b""
        rem = c.rx_len - c.rx_read_off
        take = min(int(cap), rem)
        out = bytes(c.rx_buf[c.rx_read_off : c.rx_read_off + take])
        c.rx_read_off += take
        if c.rx_read_off < c.rx_len:
            self.net_moredata_count += 1
            return DRI_ERR_NET_MOREDATA, out
        c.rx_len = 0
        c.rx_read_off = 0
        if c.rx_oip_held:
            c.rx_oip_held = False
            self._oip_give()
        return DRI_OK, out

    # --- 2. sm: Local-Only Shared Memory Manager (mid == 0 Firewall) ---

    def _sm_check_local(self, mid: int) -> bool:
        if int(mid) != 0:
            self.sm_remote_denials += 1
            return False
        return True

    def sm_create(
        self,
        mid: int,
        pid: int,
        name: str,
        size: int,
        security: int = 0x088F,
        user_id: int = 0,
        group_id: int = 0,
    ) -> tuple[int, int]:
        if not self._sm_check_local(mid):
            return DRI_ERR_SM_REMOTE_DENIED, 0
        norm = _norm_name(name)
        if pid < 0 or pid >= DRI_MAX_PROCS or size <= 0 or size > DRI_SM_BUF_BYTES or not norm:
            return DRI_ERR_INVALID, 0
        free_idx = -1
        for i, r in enumerate(self.sm):
            if r.active:
                if not r.marked_delete and r.name == norm:
                    return DRI_ERR_INVALID, 0
            elif free_idx < 0:
                free_idx = i
        if free_idx < 0:
            return DRI_ERR_FULL, 0
        key = self.sm_next_key
        self.sm_next_key += 1
        self.sm[free_idx] = _PySmRegion(
            active=True,
            sem_owner_pid=-1,
            key=key,
            size=int(size),
            security=int(security) & 0xFFFF,
            user_id=int(user_id) & 0xFFFF,
            group_id=int(group_id) & 0xFFFF,
            open_count=1,
            open_pid_mask=1 << pid,
            ubuffer_va=0x200000 + free_idx * 0x1000,
            sbuffer_pa=0x800000 + free_idx * 0x1000,
            name=norm,
        )
        self.sm_active_count += 1
        return DRI_OK, free_idx

    def sm_open(self, mid: int, pid: int, name: str) -> tuple[int, int]:
        if not self._sm_check_local(mid):
            return DRI_ERR_SM_REMOTE_DENIED, 0
        norm = _norm_name(name)
        if pid < 0 or pid >= DRI_MAX_PROCS or not norm:
            return DRI_ERR_INVALID, 0
        for i, r in enumerate(self.sm):
            if r.active and not r.marked_delete and r.name == norm:
                bit = 1 << pid
                if (r.open_pid_mask & bit) == 0:
                    r.open_pid_mask |= bit
                    r.open_count += 1
                return DRI_OK, i
        return DRI_ERR_INVALID, 0

    def sm_get(self, mid: int, sm_id: int) -> tuple[int, int, int, int, int]:
        if not self._sm_check_local(mid):
            return DRI_ERR_SM_REMOTE_DENIED, 0, 0, 0, -1
        if sm_id < 0 or sm_id >= DRI_SM_MAX_REGIONS or not self.sm[sm_id].active:
            return DRI_ERR_INVALID, 0, 0, 0, -1
        r = self.sm[sm_id]
        return DRI_OK, r.size, r.security, r.open_count, r.sem_owner_pid

    def sm_lock(self, mid: int, pid: int, sm_id: int) -> int:
        if not self._sm_check_local(mid):
            return DRI_ERR_SM_REMOTE_DENIED
        if pid < 0 or pid >= DRI_MAX_PROCS or sm_id < 0 or sm_id >= DRI_SM_MAX_REGIONS or not self.sm[sm_id].active:
            return DRI_ERR_INVALID
        r = self.sm[sm_id]
        if (r.open_pid_mask & (1 << pid)) == 0:
            return DRI_ERR_INVALID
        if r.sem_locked and r.sem_owner_pid != pid:
            return DRI_ERR_LOCK_CONFLICT
        r.sem_locked = True
        r.sem_owner_pid = int(pid)
        return DRI_OK

    def sm_unlock(self, mid: int, pid: int, sm_id: int) -> int:
        if not self._sm_check_local(mid):
            return DRI_ERR_SM_REMOTE_DENIED
        if pid < 0 or pid >= DRI_MAX_PROCS or sm_id < 0 or sm_id >= DRI_SM_MAX_REGIONS or not self.sm[sm_id].active:
            return DRI_ERR_INVALID
        r = self.sm[sm_id]
        if not r.sem_locked or r.sem_owner_pid != pid:
            return DRI_ERR_UNOWNED_MX
        r.sem_locked = False
        r.sem_owner_pid = -1
        return DRI_OK

    def sm_write(self, mid: int, pid: int, sm_id: int, offset: int, data: bytes) -> int:
        if not self._sm_check_local(mid):
            return DRI_ERR_SM_REMOTE_DENIED
        if pid < 0 or pid >= DRI_MAX_PROCS or sm_id < 0 or sm_id >= DRI_SM_MAX_REGIONS or not self.sm[sm_id].active:
            return DRI_ERR_INVALID
        r = self.sm[sm_id]
        if (r.open_pid_mask & (1 << pid)) == 0:
            return DRI_ERR_INVALID
        if r.sem_locked and r.sem_owner_pid != pid:
            return DRI_ERR_LOCK_CONFLICT
        n = len(data)
        if offset < 0 or offset > r.size or n > r.size - offset:
            return DRI_ERR_INVALID
        if n > 0:
            r.data[offset : offset + n] = data
        return DRI_OK

    def sm_read(self, mid: int, pid: int, sm_id: int, offset: int, length: int) -> tuple[int, bytes]:
        if not self._sm_check_local(mid):
            return DRI_ERR_SM_REMOTE_DENIED, b""
        if pid < 0 or pid >= DRI_MAX_PROCS or sm_id < 0 or sm_id >= DRI_SM_MAX_REGIONS or not self.sm[sm_id].active:
            return DRI_ERR_INVALID, b""
        r = self.sm[sm_id]
        if (r.open_pid_mask & (1 << pid)) == 0:
            return DRI_ERR_INVALID, b""
        if r.sem_locked and r.sem_owner_pid != pid:
            return DRI_ERR_LOCK_CONFLICT, b""
        if offset < 0 or length < 0 or offset > r.size or length > r.size - offset:
            return DRI_ERR_INVALID, b""
        return DRI_OK, bytes(r.data[offset : offset + length])

    def _sm_reap(self, sm_id: int) -> None:
        r = self.sm[sm_id]
        if r.active and r.marked_delete and r.open_count == 0:
            self.sm[sm_id] = _PySmRegion()
            if self.sm_active_count > 0:
                self.sm_active_count -= 1

    def sm_close(self, mid: int, pid: int, sm_id: int) -> int:
        if not self._sm_check_local(mid):
            return DRI_ERR_SM_REMOTE_DENIED
        if pid < 0 or pid >= DRI_MAX_PROCS or sm_id < 0 or sm_id >= DRI_SM_MAX_REGIONS or not self.sm[sm_id].active:
            return DRI_ERR_INVALID
        r = self.sm[sm_id]
        bit = 1 << pid
        if (r.open_pid_mask & bit) == 0:
            return DRI_ERR_INVALID
        r.open_pid_mask &= ~bit
        if r.open_count > 0:
            r.open_count -= 1
        if r.sem_locked and r.sem_owner_pid == pid:
            r.sem_locked = False
            r.sem_owner_pid = -1
        self._sm_reap(sm_id)
        return DRI_OK

    def sm_delete(self, mid: int, sm_id: int) -> int:
        if not self._sm_check_local(mid):
            return DRI_ERR_SM_REMOTE_DENIED
        if sm_id < 0 or sm_id >= DRI_SM_MAX_REGIONS or not self.sm[sm_id].active:
            return DRI_ERR_INVALID
        self.sm[sm_id].marked_delete = True
        self._sm_reap(sm_id)
        return DRI_OK

    # --- 3. Removable Subdriver Lifecycle (INSTAT + DVRUNLK) ---

    def subdrv_install(
        self,
        name: str,
        parent_id: int = -1,
        flags: int = 0,
        owner_pid: int = 0,
    ) -> tuple[int, int]:
        norm = _norm_name(name)
        if owner_pid < 0 or owner_pid >= DRI_MAX_PROCS or not norm:
            return DRI_ERR_INVALID, 0
        if parent_id < -1 or parent_id >= DRI_SUBDRV_MAX_SLOTS:
            return DRI_ERR_INVALID, 0
        if parent_id >= 0 and not self.subdrvs[parent_id].active:
            return DRI_ERR_INVALID, 0
        free_idx = -1
        for i, s in enumerate(self.subdrvs):
            if s.active:
                if s.name == norm:
                    return DRI_ERR_INVALID, 0
            elif free_idx < 0:
                free_idx = i
        if free_idx < 0:
            return DRI_ERR_FULL, 0
        masked_flags = int(flags) & (DRI_SUBDRV_REMOVABLE | DRI_SUBDRV_FLAG_NEEDSD)
        if parent_id >= 0:
            instat = int(SubdrvInstat.DVROWNED)
            self.subdrvs[parent_id].child_count += 1
            if self.subdrvs[parent_id].instat == int(SubdrvInstat.NEEDSD):
                self.subdrvs[parent_id].instat = int(SubdrvInstat.RMOWNED)
        elif masked_flags & DRI_SUBDRV_FLAG_NEEDSD:
            instat = int(SubdrvInstat.NEEDSD)
        else:
            instat = int(SubdrvInstat.RMOWNED)
        self.subdrvs[free_idx] = _PySubdrvSlot(
            active=True,
            instat=instat,
            flags=masked_flags,
            parent_id=int(parent_id),
            owner_pid=int(owner_pid),
            name=norm,
        )
        self.subdrv_active_count += 1
        return DRI_OK, free_idx

    def subdrv_set_state(self, slot_id: int, new_instat: int) -> int:
        if slot_id < 0 or slot_id >= DRI_SUBDRV_MAX_SLOTS or not self.subdrvs[slot_id].active:
            return DRI_ERR_INVALID
        if new_instat <= int(SubdrvInstat.NOTINSTALLED) or new_instat > int(SubdrvInstat.OPT):
            return DRI_ERR_INVALID
        s = self.subdrvs[slot_id]
        if s.instat == new_instat:
            return DRI_OK
        if s.instat == int(SubdrvInstat.NEEDSD) and new_instat != int(SubdrvInstat.RMOWNED):
            return DRI_ERR_INVALID
        if s.parent_id >= 0 and new_instat == int(SubdrvInstat.NEEDSD):
            return DRI_ERR_INVALID
        s.instat = int(new_instat)
        return DRI_OK

    def subdrv_uninstall(self, slot_id: int, svc_flags: int) -> int:
        if slot_id < 0 or slot_id >= DRI_SUBDRV_MAX_SLOTS or not self.subdrvs[slot_id].active:
            return DRI_ERR_INVALID
        if (svc_flags & DRI_SUBDRV_UNINSTALL) == 0:
            return DRI_ERR_INVALID
        s = self.subdrvs[slot_id]
        if (s.flags & DRI_SUBDRV_REMOVABLE) == 0:
            self.subdrv_perm_blocks += 1
            return DRI_ERR_SUBDRV_PERMANENT
        if s.child_count > 0:
            return DRI_ERR_LOCK_CONFLICT
        if 0 <= s.parent_id < DRI_SUBDRV_MAX_SLOTS:
            p = self.subdrvs[s.parent_id]
            if p.child_count > 0:
                p.child_count -= 1
        s.instat = int(SubdrvInstat.NOTINSTALLED)
        s.active = False
        s.parent_id = -1
        if self.subdrv_active_count > 0:
            self.subdrv_active_count -= 1
        self.subdrv_uninstall_count += 1
        return DRI_OK

    # --- 4. 80386 V86/DAE Trap-and-Emulate + MRANGE_V86 + DR0-DR7 ---

    def v86_enter(self, cpl: int, iopl: int) -> int:
        if cpl != 3 or iopl >= 3 or iopl < 0:
            self.v86.exgate_traps += 1
            return DRI_ERR_V86_PRIV_TRAP
        self.v86.vm_active = True
        self.v86.cpl = 3
        self.v86.iopl = int(iopl)
        self.v86.vif = True
        self.v86.eflags = DRI_EFLAGS_VM_BIT | DRI_EFLAGS_IF_BIT | (int(iopl) << DRI_EFLAGS_IOPL_POS)
        return DRI_OK

    def v86_exit(self) -> int:
        self.v86.vm_active = False
        self.v86.eflags &= ~DRI_EFLAGS_VM_BIT
        return DRI_OK

    def v86_exec_op(self, op: int, arg: int = 0) -> tuple[int, int]:
        if not self.v86.vm_active:
            return DRI_ERR_INVALID, 0
        if op == int(V86Op.NOP):
            return DRI_OK, 0
        if op < 0 or op > int(V86Op.POPF):
            return DRI_ERR_INVALID, 0
        arg32 = int(arg) & 0xFFFFFFFF
        self.v86.exgate_traps += 1
        self.v86.last_trap_op = int(op)
        self.v86.last_trap_arg = arg32
        emu = 0
        if op == int(V86Op.CLI):
            self.v86.vif = False
            emu = 0
        elif op == int(V86Op.STI):
            self.v86.vif = True
            emu = 1
        elif op == int(V86Op.PUSHF):
            vflags = (self.v86.eflags & ~DRI_EFLAGS_IF_BIT) | (DRI_EFLAGS_IF_BIT if self.v86.vif else 0)
            emu = vflags & 0xFFFF
        elif op == int(V86Op.POPF):
            self.v86.vif = bool(arg32 & DRI_EFLAGS_IF_BIT)
            emu = 1 if self.v86.vif else 0
        elif op == int(V86Op.IN):
            emu = 0xFF
        elif op == int(V86Op.OUT):
            emu = arg32 & 0xFFFF
        elif op == int(V86Op.INT):
            emu = arg32 & 0xFF
        return DRI_ERR_V86_PRIV_TRAP, emu

    def v86_mrange(self, linear_addr: int, length: int) -> int:
        a = int(linear_addr) & 0xFFFFFFFF
        ln = int(length) & 0xFFFFFFFF
        if ln == 0 or a > DRI_V86_MAX_ADDR or (ln - 1) > (DRI_V86_MAX_ADDR - a):
            self.v86.range_faults += 1
            return DRI_ERR_V86_RANGE_FAULT
        return DRI_OK

    def v86_dr_set(self, slot: int, addr: int, kind: int, len_code: int, enable: bool) -> int:
        if slot < 0 or slot >= DRI_V86_DR_SLOTS:
            return DRI_ERR_INVALID
        if kind not in (int(DrKind.DB_EXE), int(DrKind.DB_WRT), int(DrKind.DB_RW)):
            return DRI_ERR_INVALID
        if len_code not in (int(DrLen.DB_BYTE), int(DrLen.DB_WORD), int(DrLen.DB_LONG)):
            return DRI_ERR_INVALID
        if kind == int(DrKind.DB_EXE) and len_code != int(DrLen.DB_BYTE):
            return DRI_ERR_INVALID
        self.v86.dr_addr[slot] = int(addr) & 0xFFFFFFFF
        en_bit = 1 << (2 * slot)
        rw_shift = 16 + 4 * slot
        len_shift = 18 + 4 * slot
        self.v86.dr7 &= ~(en_bit | (0x3 << rw_shift) | (0x3 << len_shift))
        if enable:
            self.v86.dr7 |= en_bit
        self.v86.dr7 |= (kind << rw_shift) | (len_code << len_shift)
        self.v86.dr7 &= 0xFFFFFFFF
        return DRI_OK

    def v86_dr_check(self, access_addr: int, access_len: int, access_kind: int) -> tuple[int, int]:
        if access_len <= 0 or access_kind < 0 or access_kind > DRI_DR_ACCESS_READ:
            return DRI_ERR_INVALID, 0
        a = int(access_addr) & 0xFFFFFFFF
        ln = int(access_len) & 0xFFFFFFFF
        acc_end = a + ln - 1 if a <= 0xFFFFFFFF - (ln - 1) else 0xFFFFFFFF
        hits = 0
        for i in range(DRI_V86_DR_SLOTS):
            if ((self.v86.dr7 >> (2 * i)) & 0x3) == 0:
                continue
            rw = (self.v86.dr7 >> (16 + 4 * i)) & 0x3
            lcode = (self.v86.dr7 >> (18 + 4 * i)) & 0x3
            kind_match = (
                (rw == int(DrKind.DB_EXE) and access_kind == DRI_DR_ACCESS_EXEC)
                or (rw == int(DrKind.DB_WRT) and access_kind == DRI_DR_ACCESS_WRITE)
                or (rw == int(DrKind.DB_RW) and access_kind in (DRI_DR_ACCESS_WRITE, DRI_DR_ACCESS_READ))
            )
            if not kind_match:
                continue
            wp_bytes = 2 if lcode == int(DrLen.DB_WORD) else (4 if lcode == int(DrLen.DB_LONG) else 1)
            wp_start = self.v86.dr_addr[i]
            wp_end = wp_start + wp_bytes - 1 if wp_start <= 0xFFFFFFFF - (wp_bytes - 1) else 0xFFFFFFFF
            if a <= wp_end and wp_start <= acc_end:
                hits |= 1 << i
        self.v86.dr6 = (self.v86.dr6 & ~0xF) | hits
        if hits:
            self.v86.dr_hits += 1
        return DRI_OK, hits


def _find_native_c99_dir() -> pathlib.Path:
    repo_root = pathlib.Path(__file__).resolve().parents[2]
    local_dir = repo_root / "native" / "c99"
    if (local_dir / "dri_flexos_net_v86.c").is_file():
        return local_dir
    zoe_dir = repo_root.parent / "Zoe" / "edge_core" / "c"
    if (zoe_dir / "dri_flexos_net_v86.c").is_file():
        return zoe_dir
    raise FileNotFoundError("dri_flexos_net_v86.c not found in native/c99 or Zoe/edge_core/c")


def verify_flexos_net_v86_c99_lockstep(*, ops: int = 1000, seed: int = 20261227) -> dict[str, Any]:
    """Compile C99 `dri_flexos_net_v86.c` and run 1,000-op lockstep against `FlexOSNetV86Engine`."""
    c99_dir = _find_native_c99_dir()
    cc = shutil.which("cc") or shutil.which("gcc")
    if not cc:
        return {"ok": False, "error": "C compiler not found", "divergences": 1}

    with tempfile.TemporaryDirectory(prefix="gem_flexos_net_v86_lockstep_") as td:
        so_path = pathlib.Path(td) / "libdri_flexos_net_v86.so"
        wrapper_c = pathlib.Path(td) / "wrap.c"
        wrapper_c.write_text(
            '#include "dri_flexos_net_v86.h"\n'
            "size_t w_sizeof(void) { return sizeof(dri_flexos_net_v86_ctx_t); }\n"
            "uint32_t w_noip_active(const dri_flexos_net_v86_ctx_t *c) { return c->noip_active; }\n"
            "uint32_t w_noip_rej(const dri_flexos_net_v86_ctx_t *c) { return c->noip_rejections; }\n"
            "uint32_t w_lname_rej(const dri_flexos_net_v86_ctx_t *c) { return c->lnameset_rejections; }\n"
            "uint32_t w_sm_cnt(const dri_flexos_net_v86_ctx_t *c) { return c->sm_active_count; }\n"
            "uint32_t w_sm_den(const dri_flexos_net_v86_ctx_t *c) { return c->sm_remote_denials; }\n"
            "uint32_t w_sub_cnt(const dri_flexos_net_v86_ctx_t *c) { return c->subdrv_active_count; }\n"
            "uint32_t w_sub_perm(const dri_flexos_net_v86_ctx_t *c) { return c->subdrv_perm_blocks; }\n"
            "uint32_t w_v86_traps(const dri_flexos_net_v86_ctx_t *c) { return c->v86.exgate_traps; }\n"
            "uint32_t w_v86_rf(const dri_flexos_net_v86_ctx_t *c) { return c->v86.range_faults; }\n"
            "uint32_t w_v86_dr6(const dri_flexos_net_v86_ctx_t *c) { return c->v86.dr6; }\n"
            "uint32_t w_v86_dr7(const dri_flexos_net_v86_ctx_t *c) { return c->v86.dr7; }\n"
            "uint32_t w_v86_drhits(const dri_flexos_net_v86_ctx_t *c) { return c->v86.dr_hits; }\n",
            encoding="utf-8",
        )
        cmd = [
            cc, "-O2", "-std=c99", "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared",
            f"-I{c99_dir}",
            str(wrapper_c),
            str(c99_dir / "dri_flexos_net_v86.c"),
            str(c99_dir / "dri_cern_primitives.c"),
            "-o", str(so_path),
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        lib = ctypes.CDLL(str(so_path))

        lib.w_sizeof.restype = ctypes.c_size_t
        ctx_sz = int(lib.w_sizeof())
        c_buf = ctypes.create_string_buffer(ctx_sz)
        c_ptr = ctypes.cast(c_buf, ctypes.c_void_p)

        # Bindings
        lib.dri_flexos_net_v86_init.argtypes = [ctypes.c_void_p]
        lib.dri_flexos_net_v86_ctl_reg.argtypes = [ctypes.c_void_p]
        lib.dri_flexos_net_v86_ctl_reg.restype = ctypes.c_uint32
        lib.dri_net_set_loclname.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        lib.dri_net_set_loclname.restype = ctypes.c_int32
        lib.dri_net_register_socket.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
        lib.dri_net_register_socket.restype = ctypes.c_int32
        lib.dri_net_oip_reserve.argtypes = [ctypes.c_void_p]
        lib.dri_net_oip_reserve.restype = ctypes.c_int32
        lib.dri_net_oip_release.argtypes = [ctypes.c_void_p]
        lib.dri_net_oip_release.restype = ctypes.c_int32
        lib.dri_net_await_connect.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.POINTER(ctypes.c_uint32)]
        lib.dri_net_await_connect.restype = ctypes.c_int32
        lib.dri_net_connect.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_char_p, ctypes.POINTER(ctypes.c_uint32)]
        lib.dri_net_connect.restype = ctypes.c_int32
        lib.dri_net_disconnect.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        lib.dri_net_disconnect.restype = ctypes.c_int32
        lib.dri_net_cancel.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        lib.dri_net_cancel.restype = ctypes.c_int32
        lib.dri_net_dg_send.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint16]
        lib.dri_net_dg_send.restype = ctypes.c_int32
        lib.dri_net_dg_receive.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint16,
            ctypes.POINTER(ctypes.c_uint16), ctypes.c_uint8,
        ]
        lib.dri_net_dg_receive.restype = ctypes.c_int32

        lib.dri_sm_create.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_char_p,
            ctypes.c_uint32, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        lib.dri_sm_create.restype = ctypes.c_int32
        lib.dri_sm_open.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_char_p, ctypes.POINTER(ctypes.c_uint32)]
        lib.dri_sm_open.restype = ctypes.c_int32
        lib.dri_sm_lock.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32]
        lib.dri_sm_lock.restype = ctypes.c_int32
        lib.dri_sm_unlock.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32]
        lib.dri_sm_unlock.restype = ctypes.c_int32
        lib.dri_sm_write.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32]
        lib.dri_sm_write.restype = ctypes.c_int32
        lib.dri_sm_read.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32]
        lib.dri_sm_read.restype = ctypes.c_int32
        lib.dri_sm_close.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32]
        lib.dri_sm_close.restype = ctypes.c_int32
        lib.dri_sm_delete.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
        lib.dri_sm_delete.restype = ctypes.c_int32

        lib.dri_subdrv_install.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int16, ctypes.c_uint16, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
        lib.dri_subdrv_install.restype = ctypes.c_int32
        lib.dri_subdrv_set_state.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint8]
        lib.dri_subdrv_set_state.restype = ctypes.c_int32
        lib.dri_subdrv_uninstall.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint16]
        lib.dri_subdrv_uninstall.restype = ctypes.c_int32

        lib.dri_v86_enter.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint8]
        lib.dri_v86_enter.restype = ctypes.c_int32
        lib.dri_v86_exit.argtypes = [ctypes.c_void_p]
        lib.dri_v86_exit.restype = ctypes.c_int32
        lib.dri_v86_exec_op.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
        lib.dri_v86_exec_op.restype = ctypes.c_int32
        lib.dri_v86_mrange.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
        lib.dri_v86_mrange.restype = ctypes.c_int32
        lib.dri_v86_dr_set.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint32, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8]
        lib.dri_v86_dr_set.restype = ctypes.c_int32
        lib.dri_v86_dr_check.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint8, ctypes.POINTER(ctypes.c_uint32)]
        lib.dri_v86_dr_check.restype = ctypes.c_int32

        for fn in (
            "w_noip_active", "w_noip_rej", "w_lname_rej", "w_sm_cnt", "w_sm_den",
            "w_sub_cnt", "w_sub_perm", "w_v86_traps", "w_v86_rf", "w_v86_dr6",
            "w_v86_dr7", "w_v86_drhits",
        ):
            getattr(lib, fn).argtypes = [ctypes.c_void_p]
            getattr(lib, fn).restype = ctypes.c_uint32

        lib.dri_flexos_net_v86_init(c_ptr)
        py = FlexOSNetV86Engine()
        rng = random.Random(seed)
        divergences = 0

        sock_names = ["DRIRQSTR", "DRISRVR", "DRINAMES", "SVC_A", "SVC_B", "UNKNOWN"]
        sm_names = ["SHM0", "SHM1", "SHM2", "SHM3"]
        drv_names = ["SER", "ARNET", "CONS", "DISK", "NETD", "SPL"]

        for step in range(ops):
            op = rng.randrange(18)
            pid = rng.randrange(6)

            if op == 0:
                nm = f"NODE_{rng.randrange(4)}"
                c_rc = int(lib.dri_net_set_loclname(c_ptr, nm.encode("ascii")))
                py_rc = py.net_set_loclname(nm)
                if c_rc != py_rc:
                    divergences += 1
            elif op == 1:
                nm = rng.choice(sock_names)
                out_id = ctypes.c_uint32(0)
                c_rc = int(lib.dri_net_register_socket(c_ptr, nm.encode("ascii"), pid, ctypes.byref(out_id)))
                py_rc, py_id = py.net_register_socket(nm, pid)
                if c_rc != py_rc or (c_rc == DRI_OK and out_id.value != py_id):
                    divergences += 1
            elif op == 2:
                nm = rng.choice(sock_names)
                out_cid = ctypes.c_uint32(0)
                c_rc = int(lib.dri_net_await_connect(c_ptr, pid, nm.encode("ascii"), ctypes.byref(out_cid)))
                py_rc, py_cid = py.net_await_connect(pid, nm)
                if c_rc != py_rc or (c_rc == DRI_OK and out_cid.value != py_cid):
                    divergences += 1
            elif op == 3:
                nm = rng.choice(sock_names)
                rmid = rng.randrange(1, 8)
                out_cid = ctypes.c_uint32(0)
                c_rc = int(lib.dri_net_connect(c_ptr, pid, rmid, nm.encode("ascii"), ctypes.byref(out_cid)))
                py_rc, py_cid = py.net_connect(pid, rmid, nm)
                if c_rc != py_rc or (c_rc == DRI_OK and out_cid.value != py_cid):
                    divergences += 1
            elif op == 4:
                cid = rng.randrange(DRI_NET_MAX_CONNS)
                payload = bytes(rng.randrange(256) for _ in range(rng.randint(1, 24)))
                c_rc = int(lib.dri_net_dg_send(c_ptr, cid, payload, len(payload)))
                py_rc = py.net_dg_send(cid, payload)
                if c_rc != py_rc:
                    divergences += 1
            elif op == 5:
                cid = rng.randrange(DRI_NET_MAX_CONNS)
                cap = rng.choice([4, 8, 16, 32])
                tmo = rng.choice([0, 1])
                c_out = ctypes.create_string_buffer(cap)
                c_got = ctypes.c_uint16(0)
                c_rc = int(lib.dri_net_dg_receive(c_ptr, cid, c_out, cap, ctypes.byref(c_got), tmo))
                py_rc, py_bytes = py.net_dg_receive(cid, cap, bool(tmo))
                if c_rc != py_rc or c_out.raw[: c_got.value] != py_bytes:
                    divergences += 1
            elif op == 6:
                cid = rng.randrange(DRI_NET_MAX_CONNS)
                if rng.random() < 0.5:
                    if int(lib.dri_net_disconnect(c_ptr, cid)) != py.net_disconnect(cid):
                        divergences += 1
                else:
                    if int(lib.dri_net_cancel(c_ptr, cid)) != py.net_cancel(cid):
                        divergences += 1
            elif op == 7:
                if rng.random() < 0.6:
                    if int(lib.dri_net_oip_reserve(c_ptr)) != py.net_oip_reserve():
                        divergences += 1
                else:
                    if int(lib.dri_net_oip_release(c_ptr)) != py.net_oip_release():
                        divergences += 1
            elif op == 8:
                mid = 0 if rng.random() < 0.7 else rng.randrange(1, 5)
                nm = rng.choice(sm_names)
                sz = rng.choice([16, 64, 128])
                out_sm = ctypes.c_uint32(0)
                c_rc = int(lib.dri_sm_create(c_ptr, mid, pid, nm.encode("ascii"), sz, 0x088F, pid, 1, ctypes.byref(out_sm)))
                py_rc, py_sm = py.sm_create(mid, pid, nm, sz, 0x088F, pid, 1)
                if c_rc != py_rc or (c_rc == DRI_OK and out_sm.value != py_sm):
                    divergences += 1
            elif op == 9:
                mid = 0 if rng.random() < 0.7 else rng.randrange(1, 5)
                nm = rng.choice(sm_names)
                out_sm = ctypes.c_uint32(0)
                c_rc = int(lib.dri_sm_open(c_ptr, mid, pid, nm.encode("ascii"), ctypes.byref(out_sm)))
                py_rc, py_sm = py.sm_open(mid, pid, nm)
                if c_rc != py_rc or (c_rc == DRI_OK and out_sm.value != py_sm):
                    divergences += 1
            elif op == 10:
                mid = 0 if rng.random() < 0.8 else 3
                sm_id = rng.randrange(4)
                subop = rng.randrange(4)
                if subop == 0:
                    c_rc = int(lib.dri_sm_lock(c_ptr, mid, pid, sm_id))
                    py_rc = py.sm_lock(mid, pid, sm_id)
                elif subop == 1:
                    c_rc = int(lib.dri_sm_unlock(c_ptr, mid, pid, sm_id))
                    py_rc = py.sm_unlock(mid, pid, sm_id)
                elif subop == 2:
                    data = bytes([step & 0xFF, pid, sm_id, 0xA5])
                    c_rc = int(lib.dri_sm_write(c_ptr, mid, pid, sm_id, 0, data, len(data)))
                    py_rc = py.sm_write(mid, pid, sm_id, 0, data)
                else:
                    c_buf_r = ctypes.create_string_buffer(4)
                    c_rc = int(lib.dri_sm_read(c_ptr, mid, pid, sm_id, 0, c_buf_r, 4))
                    py_rc, py_b = py.sm_read(mid, pid, sm_id, 0, 4)
                    if c_rc == DRI_OK and c_buf_r.raw != py_b:
                        divergences += 1
                if c_rc != py_rc:
                    divergences += 1
            elif op == 11:
                mid = 0 if rng.random() < 0.8 else 2
                sm_id = rng.randrange(4)
                if rng.random() < 0.5:
                    if int(lib.dri_sm_close(c_ptr, mid, pid, sm_id)) != py.sm_close(mid, pid, sm_id):
                        divergences += 1
                else:
                    if int(lib.dri_sm_delete(c_ptr, mid, sm_id)) != py.sm_delete(mid, sm_id):
                        divergences += 1
            elif op == 12:
                nm = f"{rng.choice(drv_names)}{rng.randrange(8)}"
                parent = -1 if rng.random() < 0.5 else rng.randrange(4)
                fl = (DRI_SUBDRV_REMOVABLE if rng.random() < 0.6 else 0) | (DRI_SUBDRV_FLAG_NEEDSD if rng.random() < 0.3 else 0)
                out_sl = ctypes.c_uint32(0)
                c_rc = int(lib.dri_subdrv_install(c_ptr, nm.encode("ascii"), parent, fl, pid, ctypes.byref(out_sl)))
                py_rc, py_sl = py.subdrv_install(nm, parent, fl, pid)
                if c_rc != py_rc or (c_rc == DRI_OK and out_sl.value != py_sl):
                    divergences += 1
            elif op == 13:
                sl = rng.randrange(8)
                if rng.random() < 0.5:
                    st = rng.randrange(5)
                    if int(lib.dri_subdrv_set_state(c_ptr, sl, st)) != py.subdrv_set_state(sl, st):
                        divergences += 1
                else:
                    sfl = DRI_SUBDRV_UNINSTALL if rng.random() < 0.8 else 0
                    if int(lib.dri_subdrv_uninstall(c_ptr, sl, sfl)) != py.subdrv_uninstall(sl, sfl):
                        divergences += 1
            elif op == 14:
                if rng.random() < 0.8:
                    cpl = rng.choice([3, 3, 3, 0])
                    iopl = rng.choice([0, 1, 2, 3])
                    if int(lib.dri_v86_enter(c_ptr, cpl, iopl)) != py.v86_enter(cpl, iopl):
                        divergences += 1
                else:
                    if int(lib.dri_v86_exit(c_ptr)) != py.v86_exit():
                        divergences += 1
            elif op == 15:
                vop = rng.randrange(8)
                varg = rng.choice([0, 0x200, 0x3200, 0x3F8, 0x21])
                c_emu = ctypes.c_uint32(0)
                c_rc = int(lib.dri_v86_exec_op(c_ptr, vop, varg, ctypes.byref(c_emu)))
                py_rc, py_emu = py.v86_exec_op(vop, varg)
                if c_rc != py_rc or c_emu.value != py_emu:
                    divergences += 1
            elif op == 16:
                addr = rng.choice([0x0, 0x7C00, 0xB8000, 0x10FFEF, 0x10FFF0, 0xFFFFFFF0])
                ln = rng.choice([0, 1, 2, 16, 4096])
                if int(lib.dri_v86_mrange(c_ptr, addr, ln)) != py.v86_mrange(addr, ln):
                    divergences += 1
            else:
                if rng.random() < 0.5:
                    slot = rng.randrange(4)
                    addr = rng.choice([0x0200, 0x2278, 0xA5A2, 0x7C00])
                    kind = rng.choice([int(DrKind.DB_EXE), int(DrKind.DB_WRT), int(DrKind.DB_RW)])
                    lcode = rng.choice([int(DrLen.DB_BYTE), int(DrLen.DB_WORD), int(DrLen.DB_LONG)])
                    en = rng.choice([0, 1])
                    if int(lib.dri_v86_dr_set(c_ptr, slot, addr, kind, lcode, en)) != py.v86_dr_set(slot, addr, kind, lcode, bool(en)):
                        divergences += 1
                else:
                    addr = rng.choice([0x0200, 0x2278, 0x2279, 0xA5A4, 0x7C00])
                    ln = rng.choice([1, 2, 4])
                    akind = rng.choice([DRI_DR_ACCESS_EXEC, DRI_DR_ACCESS_WRITE, DRI_DR_ACCESS_READ])
                    c_hits = ctypes.c_uint32(0)
                    c_rc = int(lib.dri_v86_dr_check(c_ptr, addr, ln, akind, ctypes.byref(c_hits)))
                    py_rc, py_hits = py.v86_dr_check(addr, ln, akind)
                    if c_rc != py_rc or c_hits.value != py_hits:
                        divergences += 1

            # Per-step invariant & packed control register lockstep check
            if (
                int(lib.w_noip_active(c_ptr)) != py.noip_active
                or int(lib.w_noip_rej(c_ptr)) != py.noip_rejections
                or int(lib.w_lname_rej(c_ptr)) != py.lnameset_rejections
                or int(lib.w_sm_cnt(c_ptr)) != py.sm_active_count
                or int(lib.w_sm_den(c_ptr)) != py.sm_remote_denials
                or int(lib.w_sub_cnt(c_ptr)) != py.subdrv_active_count
                or int(lib.w_sub_perm(c_ptr)) != py.subdrv_perm_blocks
                or int(lib.w_v86_traps(c_ptr)) != py.v86.exgate_traps
                or int(lib.w_v86_rf(c_ptr)) != py.v86.range_faults
                or int(lib.w_v86_dr6(c_ptr)) != py.v86.dr6
                or int(lib.w_v86_dr7(c_ptr)) != py.v86.dr7
                or int(lib.w_v86_drhits(c_ptr)) != py.v86.dr_hits
                or int(lib.dri_flexos_net_v86_ctl_reg(c_ptr)) != py.ctl_reg()
            ):
                divergences += 1

        return {
            "contract": FLEXOS_PILLARS_11_12_CONTRACT,
            "ok": divergences == 0,
            "ops_tested": ops,
            "seed": seed,
            "divergences": divergences,
            "c99_ctx_bytes": ctx_sz,
            "ctl_reg_hex": f"0x{py.ctl_reg():08x}",
            "sm_remote_denials": py.sm_remote_denials,
            "noip_peak": py.noip_peak,
            "noip_peak_bytes": py.noip_peak * DRI_NET_OIP_BYTES,
            "noip_rejections": py.noip_rejections,
            "lnameset_rejections": py.lnameset_rejections,
            "subdrv_perm_blocks": py.subdrv_perm_blocks,
            "v86_exgate_traps": py.v86.exgate_traps,
            "v86_range_faults": py.v86.range_faults,
            "v86_dr_hits": py.v86.dr_hits,
            "constitutional": constitutional_metadata(),
        }


# ---------------------------------------------------------------------------
# 2. FlexOS Window Manager (`WMEX`): 6 Windows over 3-Plane VFRAME + Preemptive MessageWindow
# ---------------------------------------------------------------------------


@dataclass
class FlexWindow:
    win_id: int
    vc_id: int
    title: str
    owner_pid: int
    bounds: Rect
    visible: bool = True


@dataclass
class MessageAlert:
    msg_id: int
    source_win_id: int
    title: str
    body: str
    severity: str = "ALERT"
    deferred: bool = False
    ext_meta: dict[str, Any] = field(default_factory=dict)


class StatusWindow:
    """Row-24 FlexOS Status Window displaying active window and deferred MessageWindow count."""

    def __init__(self, vc_mgr: VirtualConsoleManager, vc_id: int) -> None:
        self.vc_mgr = vc_mgr
        self.vc_id = vc_id
        self.deferred_messages: deque[MessageAlert] = deque()
        self.last_bar_text: str = ""

    def render(self, active_win: FlexWindow | None, total_windows: int, msg_active: bool) -> str:
        active_str = f"W{active_win.win_id}:{active_win.title[:16]}" if active_win else "NONE"
        badge = f"MSG:ACTIVE" if msg_active else f"DEFERRED:{len(self.deferred_messages)}"
        bar = f" FLEXOS WMEX | {active_str:<20} | WINS:{total_windows}/{DRI_WM_MAX_WINDOWS} | {badge:<14} "[:80]
        self.last_bar_text = bar
        self.vc_mgr.vframe_alter(
            self.vc_id,
            24,
            0,
            text=bar.ljust(80),
            attr=0x70,
            ext_meta={"surface": "status_window", "deferred_count": len(self.deferred_messages)},
            plane_mask=PCP_CHAR | PCP_ATTR | PCP_EXT,
        )
        return bar


class MessageWindow:
    """Preemptive cross-window FlexOS MessageWindow with defer-to-StatusWindow support."""

    def __init__(self, vc_mgr: VirtualConsoleManager, vc_id: int, bounds: Rect | None = None) -> None:
        self.vc_mgr = vc_mgr
        self.vc_id = vc_id
        self.bounds = bounds or Rect(x=12, y=7, w=56, h=7)
        self.active_alert: MessageAlert | None = None
        self.pending_queue: deque[MessageAlert] = deque()
        self.preempted_win_id: int | None = None

    def render_active(self) -> None:
        if self.active_alert is None:
            return
        a = self.active_alert
        header = f"[ {a.severity}: {a.title} (from W{a.source_win_id}) ]"[: self.bounds.w]
        body = a.body[: self.bounds.w]
        meta = dict(a.ext_meta)
        meta.update({"surface": "message_window", "msg_id": a.msg_id, "severity": a.severity})
        self.vc_mgr.vframe_alter(
            self.vc_id,
            self.bounds.y,
            self.bounds.x,
            text=header.ljust(self.bounds.w),
            attr=0x4F,
            ext_meta=meta,
            plane_mask=PCP_CHAR | PCP_ATTR | PCP_EXT,
        )
        self.vc_mgr.vframe_alter(
            self.vc_id,
            self.bounds.y + 1,
            self.bounds.x,
            text=body.ljust(self.bounds.w),
            attr=0x4E,
            ext_meta=meta,
            plane_mask=PCP_CHAR | PCP_ATTR | PCP_EXT,
        )


class FlexWindowManager:
    """Clean-room FlexOS `WMEX` supporting up to 6 concurrent windows over Pillar 10 3-plane VFRAME."""

    STATUS_VC_ID = DRI_WM_MAX_WINDOWS
    MESSAGE_VC_ID = DRI_WM_MAX_WINDOWS + 1
    COMPOSITE_VC_ID = DRI_WM_MAX_WINDOWS + 2

    def __init__(self) -> None:
        self.vc_mgr = VirtualConsoleManager(num_consoles=DRI_WM_MAX_WINDOWS + 3)
        self.windows: dict[int, FlexWindow] = {}
        self.order: list[int] = []
        self.active_win_id: int | None = None
        self._next_msg_id: int = 1
        self.status_window = StatusWindow(self.vc_mgr, self.STATUS_VC_ID)
        self.message_window = MessageWindow(self.vc_mgr, self.MESSAGE_VC_ID)
        self._refresh_status()

    def _refresh_status(self) -> None:
        active = self.windows.get(self.active_win_id) if self.active_win_id is not None else None
        self.status_window.render(active, len(self.windows), self.message_window.active_alert is not None)

    def create_window(
        self,
        title: str,
        owner_pid: int,
        *,
        bounds: Rect | None = None,
    ) -> dict[str, Any]:
        if len(self.windows) >= DRI_WM_MAX_WINDOWS:
            return {"ok": False, "code": DRI_ERR_WM_FULL, "error": "DRI_ERR_WM_FULL"}
        slot = next(i for i in range(DRI_WM_MAX_WINDOWS) if i not in self.windows)
        rect = bounds or Rect(x=0, y=0, w=80, h=24)
        win = FlexWindow(win_id=slot, vc_id=slot, title=str(title), owner_pid=int(owner_pid), bounds=rect)
        self.windows[slot] = win
        self.order.append(slot)
        self.active_win_id = slot
        self.vc_mgr.kctrl_give(slot, owner_pid)
        self._refresh_status()
        return {"ok": True, "code": DRI_OK, "win_id": slot, "title": win.title}

    def close_window(self, win_id: int) -> dict[str, Any]:
        if win_id not in self.windows:
            return {"ok": False, "code": DRI_ERR_INVALID, "error": "WINDOW_NOT_FOUND"}
        del self.windows[win_id]
        self.order.remove(win_id)
        if self.active_win_id == win_id:
            self.active_win_id = self.order[-1] if self.order else None
        self._refresh_status()
        return {"ok": True, "code": DRI_OK, "active_win_id": self.active_win_id}

    def next_window(self) -> int | None:
        if not self.order:
            return None
        if self.active_win_id not in self.order:
            self.active_win_id = self.order[0]
        else:
            idx = self.order.index(self.active_win_id)
            self.active_win_id = self.order[(idx + 1) % len(self.order)]
        self._refresh_status()
        return self.active_win_id

    def prev_window(self) -> int | None:
        if not self.order:
            return None
        if self.active_win_id not in self.order:
            self.active_win_id = self.order[-1]
        else:
            idx = self.order.index(self.active_win_id)
            self.active_win_id = self.order[(idx - 1) % len(self.order)]
        self._refresh_status()
        return self.active_win_id

    def write_window(
        self,
        win_id: int,
        row: int,
        col: int,
        text: str,
        *,
        attr: int = 0x07,
        ext_meta: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        if win_id not in self.windows:
            return {"ok": False, "code": DRI_ERR_INVALID, "error": "WINDOW_NOT_FOUND"}
        win = self.windows[win_id]
        meta = dict(ext_meta or {})
        meta.setdefault("win_id", win_id)
        return self.vc_mgr.vframe_alter(
            win.vc_id,
            row,
            col,
            text=text,
            attr=attr,
            ext_meta=meta,
            plane_mask=PCP_CHAR | PCP_ATTR | PCP_EXT,
        )

    def post_message(
        self,
        source_win_id: int,
        title: str,
        body: str,
        *,
        severity: str = "ALERT",
        ext_meta: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Preemptively raise a cross-window MessageWindow regardless of active focus."""
        alert = MessageAlert(
            msg_id=self._next_msg_id,
            source_win_id=int(source_win_id),
            title=str(title),
            body=str(body),
            severity=str(severity),
            ext_meta=dict(ext_meta or {}),
        )
        self._next_msg_id += 1
        if self.message_window.active_alert is None:
            self.message_window.preempted_win_id = self.active_win_id
            self.message_window.active_alert = alert
            self.message_window.render_active()
            self.vc_mgr.kctrl_give(self.MESSAGE_VC_ID, 0)
            preempted = True
        else:
            self.message_window.pending_queue.append(alert)
            preempted = False
        self._refresh_status()
        return {
            "ok": True,
            "msg_id": alert.msg_id,
            "preempted_focus": preempted,
            "preempted_win_id": self.message_window.preempted_win_id,
            "active_msg_id": self.message_window.active_alert.msg_id,
        }

    def defer_message(self) -> dict[str, Any]:
        """Defer the active preemptive MessageWindow onto StatusWindow and restore focus."""
        if self.message_window.active_alert is None:
            return {"ok": False, "error": "NO_ACTIVE_MESSAGE"}
        alert = self.message_window.active_alert
        alert.deferred = True
        self.status_window.deferred_messages.append(alert)
        if self.message_window.pending_queue:
            self.message_window.active_alert = self.message_window.pending_queue.popleft()
            self.message_window.render_active()
        else:
            self.message_window.active_alert = None
            restored = self.message_window.preempted_win_id
            if restored is not None and restored in self.windows:
                self.active_win_id = restored
                self.vc_mgr.kctrl_give(restored, self.windows[restored].owner_pid)
            self.message_window.preempted_win_id = None
        self._refresh_status()
        return {
            "ok": True,
            "deferred_msg_id": alert.msg_id,
            "deferred_count": len(self.status_window.deferred_messages),
            "restored_win_id": self.active_win_id,
        }

    def recall_deferred_message(self) -> dict[str, Any]:
        """Restore the oldest deferred alert from StatusWindow back to preemptive MessageWindow."""
        if not self.status_window.deferred_messages:
            return {"ok": False, "error": "NO_DEFERRED_MESSAGES"}
        alert = self.status_window.deferred_messages.popleft()
        alert.deferred = False
        if self.message_window.active_alert is None:
            self.message_window.preempted_win_id = self.active_win_id
            self.message_window.active_alert = alert
            self.message_window.render_active()
        else:
            self.message_window.pending_queue.appendleft(alert)
        self._refresh_status()
        return {"ok": True, "recalled_msg_id": alert.msg_id, "deferred_count": len(self.status_window.deferred_messages)}

    def acknowledge_message(self) -> dict[str, Any]:
        if self.message_window.active_alert is None:
            return {"ok": False, "error": "NO_ACTIVE_MESSAGE"}
        dismissed = self.message_window.active_alert.msg_id
        if self.message_window.pending_queue:
            self.message_window.active_alert = self.message_window.pending_queue.popleft()
            self.message_window.render_active()
        else:
            self.message_window.active_alert = None
            restored = self.message_window.preempted_win_id
            if restored is not None and restored in self.windows:
                self.active_win_id = restored
                self.vc_mgr.kctrl_give(restored, self.windows[restored].owner_pid)
            self.message_window.preempted_win_id = None
        self._refresh_status()
        return {"ok": True, "dismissed_msg_id": dismissed, "active_win_id": self.active_win_id}

    def compose_to_vframe(self) -> dict[str, Any]:
        """Composite active window, StatusWindow, and preemptive MessageWindow into 3-plane VFRAME."""
        dst_vc = self.COMPOSITE_VC_ID
        screen_rect = Rect(0, 0, 80, 24)
        copied_layers: list[str] = []
        if self.active_win_id is not None and self.active_win_id in self.windows:
            w = self.windows[self.active_win_id]
            clipped = rc_intersect(screen_rect, w.bounds)
            if clipped is not None:
                self.vc_mgr.vframe_copy(
                    w.vc_id, dst_vc,
                    src_row=clipped.y, src_col=clipped.x,
                    rows=clipped.h, cols=clipped.w,
                    dst_row=clipped.y, dst_col=clipped.x,
                    plane_mask=PCP_CHAR | PCP_ATTR | PCP_EXT,
                )
                copied_layers.append(f"win:{w.win_id}")
        self.vc_mgr.vframe_copy(
            self.STATUS_VC_ID, dst_vc,
            src_row=24, src_col=0, rows=1, cols=80,
            dst_row=24, dst_col=0,
            plane_mask=PCP_CHAR | PCP_ATTR | PCP_EXT,
        )
        copied_layers.append("status_window")
        if self.message_window.active_alert is not None:
            mb = self.message_window.bounds
            self.vc_mgr.vframe_copy(
                self.MESSAGE_VC_ID, dst_vc,
                src_row=mb.y, src_col=mb.x, rows=mb.h, cols=mb.w,
                dst_row=mb.y, dst_col=mb.x,
                plane_mask=PCP_CHAR | PCP_ATTR | PCP_EXT,
            )
            copied_layers.append(f"message_window:{self.message_window.active_alert.msg_id}")
        return {
            "ok": True,
            "composite_vc_id": dst_vc,
            "layers": copied_layers,
            "active_win_id": self.active_win_id,
            "deferred_count": len(self.status_window.deferred_messages),
        }


# ---------------------------------------------------------------------------
# 3. FlexOS Spooler (`SPLDRV`): Bounded SFE <-> Despooler Message Queue
# ---------------------------------------------------------------------------


@dataclass
class SpoolJob:
    job_id: int
    owner_pid: int
    target_device: str
    payload: bytes
    state: str = "QUEUED"  # QUEUED | HELD | PRINTING | COMPLETED | CANCELLED


class FlexSpooler:
    """Bounded clean-room FlexOS Spooler (`SFE -> Queue -> Despooler`) via Pillar 10 `DriverManager`."""

    def __init__(self, *, max_jobs: int = 16, max_job_bytes: int = 4096) -> None:
        self.max_jobs = max(1, int(max_jobs))
        self.max_job_bytes = max(16, int(max_job_bytes))
        self._next_job_id: int = 1
        self.queue: deque[SpoolJob] = deque()
        self.completed: list[dict[str, Any]] = []
        self.paused: bool = False
        self.peak_depth: int = 0

    def submit_sfe(self, owner_pid: int, target_device: str, payload: bytes) -> dict[str, Any]:
        if len(self.queue) >= self.max_jobs:
            return {"ok": False, "code": DRI_ERR_FULL, "error": "SPOOL_QUEUE_FULL"}
        if not payload or len(payload) > self.max_job_bytes:
            return {"ok": False, "code": DRI_ERR_INVALID, "error": "INVALID_JOB_SIZE"}
        job = SpoolJob(
            job_id=self._next_job_id,
            owner_pid=int(owner_pid),
            target_device=str(target_device),
            payload=bytes(payload),
        )
        self._next_job_id += 1
        self.queue.append(job)
        if len(self.queue) > self.peak_depth:
            self.peak_depth = len(self.queue)
        return {"ok": True, "code": DRI_OK, "job_id": job.job_id, "depth": len(self.queue)}

    def peek_queue(self) -> list[dict[str, Any]]:
        """Non-destructive (`A_NODESCT`) inspection of pending spooler messages."""
        return [
            {
                "job_id": j.job_id,
                "owner_pid": j.owner_pid,
                "target": j.target_device,
                "bytes": len(j.payload),
                "state": j.state,
            }
            for j in self.queue
        ]

    def hold_job(self, job_id: int) -> bool:
        for j in self.queue:
            if j.job_id == job_id and j.state == "QUEUED":
                j.state = "HELD"
                return True
        return False

    def release_job(self, job_id: int) -> bool:
        for j in self.queue:
            if j.job_id == job_id and j.state == "HELD":
                j.state = "QUEUED"
                return True
        return False

    def cancel_job(self, job_id: int) -> bool:
        for idx, j in enumerate(self.queue):
            if j.job_id == job_id:
                j.state = "CANCELLED"
                del self.queue[idx]
                return True
        return False

    def despool_next(self) -> dict[str, Any]:
        if self.paused:
            return {"ok": True, "status": "PAUSED", "job_id": None}
        for idx, j in enumerate(self.queue):
            if j.state == "QUEUED":
                j.state = "PRINTING"
                del self.queue[idx]
                j.state = "COMPLETED"
                rec = {
                    "job_id": j.job_id,
                    "owner_pid": j.owner_pid,
                    "target": j.target_device,
                    "bytes": len(j.payload),
                    "payload": j.payload,
                }
                self.completed.append(rec)
                return {"ok": True, "status": "DESPOOLED", "job_id": j.job_id, "bytes": len(j.payload), "target": j.target_device}
        return {"ok": True, "status": "IDLE", "job_id": None}

    def register(self, driver_mgr: DriverManager, *, name: str = "spl:") -> dict[str, Any]:
        def _write(req: DriverRequestBlock) -> dict[str, Any]:
            raw = req.payload if isinstance(req.payload, (bytes, bytearray)) else str(req.payload or "").encode("utf-8")
            return self.submit_sfe(req.pid, f"prn{req.unitno}:", bytes(raw))

        def _read(req: DriverRequestBlock) -> dict[str, Any]:
            if req.flags & A_NODESCT:
                return {"ok": True, "non_destructive": True, "queue": self.peek_queue()}
            return self.despool_next()

        def _get(_req: DriverRequestBlock) -> dict[str, Any]:
            return {
                "ok": True,
                "depth": len(self.queue),
                "completed": len(self.completed),
                "peak_depth": self.peak_depth,
                "paused": self.paused,
            }

        def _flush(_req: DriverRequestBlock) -> dict[str, Any]:
            drained = 0
            while not self.paused:
                r = self.despool_next()
                if r.get("status") != "DESPOOLED":
                    break
                drained += 1
            return {"ok": True, "drained": drained}

        dh = DriverHeader(
            name=name,
            nbrunits=1,
            flags=DHF_DSYNC,
            write=_write,
            read=_read,
            get=_get,
            flush=_flush,
        )
        return driver_mgr.s_install(name, "SPOOLER", dh, endpoint="sfe://despooler")


# ---------------------------------------------------------------------------
# 4. ARNET 8-Port Multiport Serial Driver (`rnet_src` clean-room via DH/DLE)
# ---------------------------------------------------------------------------


@dataclass
class ArnetUartPort:
    port_id: int
    baud: int = 9600
    data_bits: int = 8
    parity: str = "N"
    stop_bits: int = 1
    dtr: bool = True
    rts: bool = True
    cts: bool = True
    dcd: bool = True
    tx_cap: int = 256
    rx_cap: int = 256
    tx_buf: deque[int] = field(default_factory=deque)
    rx_buf: deque[int] = field(default_factory=deque)
    tx_bytes: int = 0
    rx_bytes: int = 0
    overruns: int = 0


class MultiportSerialDriver:
    """Clean-room 8-port ARNET multiport UART driver registered via Pillar 10 `DriverManager`."""

    NUM_PORTS = 8
    VALID_BAUDS = frozenset({300, 1200, 2400, 4800, 9600, 19200, 38400})

    def __init__(self) -> None:
        self.ports: list[ArnetUartPort] = [ArnetUartPort(port_id=i) for i in range(self.NUM_PORTS)]

    def _port(self, unitno: int) -> ArnetUartPort | None:
        if 0 <= unitno < self.NUM_PORTS:
            return self.ports[unitno]
        return None

    def inject_rx(self, unitno: int, data: bytes) -> dict[str, Any]:
        p = self._port(unitno)
        if p is None:
            return {"ok": False, "code": DRI_ERR_INVALID, "error": "INVALID_PORT"}
        accepted = 0
        for b in data:
            if len(p.rx_buf) >= p.rx_cap:
                p.overruns += 1
            else:
                p.rx_buf.append(b)
                p.rx_bytes += 1
                accepted += 1
        return {"ok": True, "port": unitno, "accepted": accepted, "overruns": p.overruns}

    def register(self, driver_mgr: DriverManager, *, name: str = "arnet:") -> dict[str, Any]:
        def _init(_req: DriverRequestBlock) -> dict[str, Any]:
            return {"ok": True, "driver": name, "ports": self.NUM_PORTS}

        def _write(req: DriverRequestBlock) -> dict[str, Any]:
            p = self._port(req.unitno)
            if p is None:
                return {"ok": False, "code": DRI_ERR_INVALID, "error": "INVALID_PORT"}
            raw = req.payload if isinstance(req.payload, (bytes, bytearray)) else str(req.payload or "").encode("ascii", errors="replace")
            written = 0
            for b in raw:
                if len(p.tx_buf) >= p.tx_cap:
                    break
                p.tx_buf.append(b)
                p.tx_bytes += 1
                written += 1
            return {"ok": True, "port": req.unitno, "written": written, "tx_queued": len(p.tx_buf)}

        def _read(req: DriverRequestBlock) -> dict[str, Any]:
            p = self._port(req.unitno)
            if p is None:
                return {"ok": False, "code": DRI_ERR_INVALID, "error": "INVALID_PORT"}
            limit = req.bufsiz if req.bufsiz > 0 else len(p.rx_buf)
            if req.flags & A_NODESCT:
                snap = bytes(list(p.rx_buf)[:limit])
                return {"ok": True, "port": req.unitno, "non_destructive": True, "data": snap, "remaining": len(p.rx_buf)}
            out = bytearray()
            while p.rx_buf and len(out) < limit:
                out.append(p.rx_buf.popleft())
            return {"ok": True, "port": req.unitno, "non_destructive": False, "data": bytes(out), "remaining": len(p.rx_buf)}

        def _get(req: DriverRequestBlock) -> dict[str, Any]:
            p = self._port(req.unitno)
            if p is None:
                return {"ok": False, "code": DRI_ERR_INVALID, "error": "INVALID_PORT"}
            return {
                "ok": True,
                "port": p.port_id,
                "baud": p.baud,
                "framing": f"{p.data_bits}{p.parity}{p.stop_bits}",
                "dtr": p.dtr,
                "rts": p.rts,
                "cts": p.cts,
                "dcd": p.dcd,
                "tx_queued": len(p.tx_buf),
                "rx_queued": len(p.rx_buf),
                "tx_bytes": p.tx_bytes,
                "rx_bytes": p.rx_bytes,
                "overruns": p.overruns,
            }

        def _set(req: DriverRequestBlock) -> dict[str, Any]:
            p = self._port(req.unitno)
            if p is None or not isinstance(req.payload, Mapping):
                return {"ok": False, "code": DRI_ERR_INVALID, "error": "INVALID_SET"}
            if "baud" in req.payload:
                b = int(req.payload["baud"])
                if b not in self.VALID_BAUDS:
                    return {"ok": False, "code": DRI_ERR_INVALID, "error": "UNSUPPORTED_BAUD"}
                p.baud = b
            if "parity" in req.payload and str(req.payload["parity"]).upper() in ("N", "E", "O"):
                p.parity = str(req.payload["parity"]).upper()
            if "dtr" in req.payload:
                p.dtr = bool(req.payload["dtr"])
            if "rts" in req.payload:
                p.rts = bool(req.payload["rts"])
            return {"ok": True, "port": p.port_id, "baud": p.baud, "parity": p.parity}

        def _flush(req: DriverRequestBlock) -> dict[str, Any]:
            p = self._port(req.unitno)
            if p is None:
                return {"ok": False, "code": DRI_ERR_INVALID, "error": "INVALID_PORT"}
            tx_n = len(p.tx_buf)
            rx_n = len(p.rx_buf)
            p.tx_buf.clear()
            p.rx_buf.clear()
            return {"ok": True, "port": p.port_id, "flushed_tx": tx_n, "flushed_rx": rx_n}

        def _special(req: DriverRequestBlock) -> dict[str, Any]:
            p = self._port(req.unitno)
            if p is None:
                return {"ok": False, "code": DRI_ERR_INVALID, "error": "INVALID_PORT"}
            # Loopback transfer TX -> RX for deterministic self-test
            moved = 0
            while p.tx_buf and len(p.rx_buf) < p.rx_cap:
                p.rx_buf.append(p.tx_buf.popleft())
                p.rx_bytes += 1
                moved += 1
            return {"ok": True, "port": p.port_id, "loopback_moved": moved}

        dh = DriverHeader(
            name=name,
            nbrunits=self.NUM_PORTS,
            flags=DHF_USYNC,
            init=_init,
            read=_read,
            write=_write,
            get=_get,
            set=_set,
            flush=_flush,
            special=_special,
        )
        return driver_mgr.s_install(name, "MULTIPORT_SERIAL", dh, unitno=0, endpoint="arnet://8port-uart")
