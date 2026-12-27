"""Complete 37-function Digital Research Access Manager engine (Single-user & MP/M II Multiuser).

Implements every Access Manager routine in Reference Manual Section 3 & Appendix A:
  System (4)       : INTUSR, SETUP, ERRCOD, LOKCOD
  Data Setup (9)   : OPNDAT, OPRDAT, CLSDAT, SAVDAT, ERADAT, GETDFS, GETDFU, DATVAL, SETDAT
  Data Update (4)  : NEWREC, READAT, WRTDAT, RETREC
  Index Setup (7)  : OPNIDX, OPRIDX, CLSIDX, SAVIDX, ERAIDX, NMNODS, NOKEYS
  Index Update (3) : ADDKEY, DELKEY, UPDPTR
  Index Search (8) : GETKEY, SERKEY, AFTKEY, BEFKEY, FRSKEY, LASKEY, NXTKEY, PRVKEY
  Data Locking (2) : SETLOK, FRELOK

Provides:
  - `AccessManager`: single-user instance (equivalent to AM80CB80.IRL + AM80BUF.IRL).
  - `AccessManagerServer`: thread-safe MP/M II shared background server (equivalent to AM80.PRL
    + AM80x.RSP) supporting concurrent clients (PROGID% 0..max_users-1), reference-counted shared
    file handles, non-blocking logical file/record locking, optional RTMKernel queue integration,
    and STOPAM80 orderly shutdown.
  - `AccessManagerClient`: per-user client handle (equivalent to AMQ8*.IRL) exposing the exact
    same 37-function interface as `AccessManager` so multiuser programs run unmodified in either
    mode (Reference Manual Section 1.5, p. 1-8).
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, TypeVar

from .btree import BTreeIndexFile
from .constants import (
    ACCESS_MANAGER_CONTRACT,
    AMError,
    AccessManagerUserError,
    AddKeyResult,
    DEFAULT_NNSEC,
    DLockCode,
    DelKeyResult,
    LokCod,
    MIN_BUFFERS,
    MPM_LIMITS,
    RSP_QUEUE_BYTES,
    SECTOR_BYTES,
    UpdPtrResult,
    compute_multiuser_buffer_bytes,
    compute_single_user_buffer_bytes,
    constitutional_metadata,
    parse_filename_and_password,
)
from .datafile import DataFile
from .keys import KeyBuffer, KeyInput, is_null_key, write_idxval_output
from .locking import LogicalLockManager
from .wal_buffer import AccessManagerWAL, LRUBufferPool, crc32c

T = TypeVar("T")

CANONICAL_37_FUNCTIONS: tuple[str, ...] = (
    "INTUSR", "SETUP", "ERRCOD", "LOKCOD",
    "OPNDAT", "OPRDAT", "CLSDAT", "SAVDAT", "ERADAT", "GETDFS", "GETDFU", "DATVAL", "SETDAT",
    "NEWREC", "READAT", "WRTDAT", "RETREC",
    "OPNIDX", "OPRIDX", "CLSIDX", "SAVIDX", "ERAIDX", "NMNODS", "NOKEYS",
    "ADDKEY", "DELKEY", "UPDPTR",
    "GETKEY", "SERKEY", "AFTKEY", "BEFKEY", "FRSKEY", "LASKEY", "NXTKEY", "PRVKEY",
    "SETLOK", "FRELOK",
)


@dataclass
class _UserState:
    progid: int = 0
    erropt: int = 1
    errcod: int = 0
    lokcod: int = 0
    setdat_hi: int = 0
    datval_hi: int = 0
    last_drn32: int = 0
    initialized: bool = False


class _AccessManagerCore:
    """Shared internal storage, buffer pool, WAL, file tables, and lock manager."""

    def __init__(
        self,
        base_dir: Path | str,
        *,
        multiuser: bool = False,
        max_users: int = 8,
        nbufs: int = 20,
        nkeys: int = 40,
        nnsec: int = DEFAULT_NNSEC,
        ndatf: int = 40,
        hardened: bool = True,
        wal_enabled: bool = True,
        max_buffer_bytes: int | None = None,
    ) -> None:
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.multiuser = bool(multiuser)
        self.max_users = int(max_users)
        self.hardened = bool(hardened)
        self.wal_enabled = bool(wal_enabled)
        self.max_buffer_bytes = max_buffer_bytes
        self._rlock = threading.RLock()
        self.running: bool = True

        self.nbufs = int(nbufs)
        self.nkeys = int(nkeys)
        self.nnsec = int(nnsec)
        self.ndatf = int(ndatf)
        self.setup_done: bool = False

        self.buffer_pool = LRUBufferPool(max(MIN_BUFFERS, self.nbufs), self.nnsec * SECTOR_BYTES)
        self.wal = AccessManagerWAL(self.base_dir / "access_manager.amwal", enabled=self.wal_enabled)
        self.locks = LogicalLockManager()

        # File slot tables
        self._idx_files: dict[int, BTreeIndexFile] = {}
        self._idx_names: dict[int, str] = {}
        self._idx_users: dict[int, set[int]] = {}

        self._dat_files: dict[int, DataFile] = {}
        self._dat_names: dict[int, str] = {}
        self._dat_users: dict[int, set[int]] = {}

        # Active user registry for multiuser PROGID% assignment
        self._active_progids: set[int] = set()
        if self.multiuser:
            self.setup_done = True

    def _file_tag(self, kind: str, disk_path: Path) -> int:
        return crc32c(f"{kind}:{disk_path.resolve()}".encode("utf-8"))

    def _combine_drn(self, ctx: _UserState, drn_low16: int) -> int:
        hi = ctx.setdat_hi & 0xFFFF
        ctx.setdat_hi = 0  # Consumed by this call (Manual p. 3-90)
        lo = int(drn_low16) & 0xFFFF
        return (hi << 16) | lo

    def _split_drn_out(self, ctx: _UserState, value32: int) -> int:
        v = int(value32) & 0xFFFFFFFF
        ctx.last_drn32 = v
        ctx.datval_hi = (v >> 16) & 0xFFFF
        return v & 0xFFFF

    def _require_init(self, ctx: _UserState, *, is_index: bool) -> None:
        if not ctx.initialized:
            raise AccessManagerUserError(
                AMError.IJ_NO_INTUSR_IDX if is_index else AMError.KH_NO_INTUSR_DAT,
                "INTUSR must be called before other Access Manager functions",
            )

    def _exec(self, ctx: _UserState, fn: Callable[[], T], *, default_err_return: Any = 0, return_err_code: bool = False) -> Any:
        with self._rlock:
            try:
                res = fn()
                ctx.errcod = 0
                return res
            except AccessManagerUserError as exc:
                ctx.errcod = int(exc.code)
                if ctx.erropt == 0:
                    raise
                if return_err_code:
                    return int(exc.code)
                return default_err_return

    # -----------------------------------------------------------------------
    # System Initialization & Maintenance (4)
    # -----------------------------------------------------------------------

    def op_intusr(self, ctx: _UserState, progid: int, erropt: int, timout: int) -> int:
        with self._rlock:
            ctx.erropt = int(erropt)
            if not self.multiuser:
                ctx.progid = 0
                ctx.initialized = True
                ctx.errcod = 0
                ctx.lokcod = 0
                return 0

            if not self.running:
                ctx.errcod = int(AMError.JB_INPUT_QUEUE_FAIL)
                if ctx.erropt == 0:
                    raise AccessManagerUserError(
                        AMError.JB_INPUT_QUEUE_FAIL,
                        "Access Manager background server is not running. Run MPMSTAT to see.",
                    )
                return -1

            pid = int(progid)
            if pid == -1:
                assigned = None
                for cand in range(self.max_users):
                    if cand not in self._active_progids:
                        assigned = cand
                        break
                if assigned is None:
                    ctx.errcod = int(AMError.JA_PROGID_OUT_OF_RANGE)
                    if ctx.erropt == 0:
                        raise AccessManagerUserError(AMError.JA_PROGID_OUT_OF_RANGE, "No free PROGID% slots")
                    return -1
                pid = assigned
            elif pid < 0 or pid >= self.max_users:
                ctx.errcod = int(AMError.JA_PROGID_OUT_OF_RANGE)
                if ctx.erropt == 0:
                    raise AccessManagerUserError(
                        AMError.JA_PROGID_OUT_OF_RANGE,
                        f"PROGID%={pid} outside [0, {self.max_users - 1}]",
                    )
                return -1

            # Subsequent INTUSR clears pending locks for this PROGID% (Manual p. 3-47)
            if ctx.initialized and ctx.progid == pid:
                self.locks.release_all_for_user(pid)
            self._active_progids.add(pid)
            ctx.progid = pid
            ctx.initialized = True
            ctx.errcod = 0
            ctx.lokcod = 0
            _ = int(timout)
            return pid

    def op_setup(self, ctx: _UserState, nbufs: int, nkeys: int, nnsec: int, ndatf: int) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=True)
            if self.multiuser:
                # Ignored in multiuser mode (Manual p. 3-94)
                return 0
            nb, nk, ns, nd = int(nbufs), int(nkeys), int(nnsec), int(ndatf)
            if nb < MIN_BUFFERS or nk < 1 or ns < 1 or nd < 0:
                raise AccessManagerUserError(AMError.MA_BAD_SETUP, f"Illegal SETUP({nb},{nk},{ns},{nd})")
            if self._idx_files or self._dat_files:
                raise AccessManagerUserError(
                    AMError.MA_BAD_SETUP,
                    "All index and data files must be closed before calling SETUP again",
                )
            if self.max_buffer_bytes is not None:
                needed = compute_single_user_buffer_bytes(nk, nd, nb, ns)
                if needed > self.max_buffer_bytes:
                    raise AccessManagerUserError(
                        AMError.MA_BAD_SETUP,
                        f"Buffer area too small: need {needed}B > allocated {self.max_buffer_bytes}B",
                    )
            self.nbufs, self.nkeys, self.nnsec, self.ndatf = nb, nk, ns, nd
            self.buffer_pool = LRUBufferPool(nb, ns * SECTOR_BYTES)
            self.setup_done = True
            return 0

        return self._exec(ctx, _run, return_err_code=True)

    # -----------------------------------------------------------------------
    # Data File Setup & Maintenance (9)
    # -----------------------------------------------------------------------

    def _get_dat(self, file_no: int, *, not_open_err: AMError = AMError.DL_DAT_NOT_OPEN) -> DataFile:
        fid = int(file_no)
        if fid < 0 or fid >= self.ndatf:
            raise AccessManagerUserError(AMError.CL_FILE_OUT_OF_RANGE, f"FILE%={fid} outside [0, {self.ndatf - 1}]")
        df = self._dat_files.get(fid)
        if df is None or not df.is_open:
            raise AccessManagerUserError(not_open_err, f"Data file {fid} is not open")
        return df

    def _validate_dlock_dat(self, dlock: int, allowed: tuple[int, ...]) -> int:
        c = int(dlock)
        if c not in allowed:
            raise AccessManagerUserError(AMError.KA_DAT_BAD_DLOCK, f"Illegal data DLOCK%={c}")
        return c

    def _validate_dlock_idx(self, dlock: int, allowed: tuple[int, ...]) -> int:
        c = int(dlock)
        if c not in allowed:
            raise AccessManagerUserError(AMError.IC_IDX_BAD_DLOCK, f"Illegal index DLOCK%={c}")
        return c

    def _open_dat_common(
        self,
        ctx: _UserState,
        file_no: int,
        dlock: int,
        filname: str,
        reclen: int,
        *,
        allow_corrupt: bool,
    ) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=False)
            if self.ndatf <= 0:
                raise AccessManagerUserError(AMError.CL_FILE_OUT_OF_RANGE, "NDATF% is 0")
            lock_code = self._validate_dlock_dat(dlock, (0, 3, 4))
            canonical, disk_path, password = parse_filename_and_password(filname, self.base_dir, is_index=False)

            fid = int(file_no)
            if fid == -1:
                # Match existing open file first
                for existing_id, cname in self._dat_names.items():
                    if cname == canonical:
                        fid = existing_id
                        break
                if fid == -1:
                    for cand in range(self.ndatf):
                        if cand not in self._dat_files:
                            fid = cand
                            break
                if fid == -1:
                    raise AccessManagerUserError(AMError.CL_FILE_OUT_OF_RANGE, "No free data file slots available")
            else:
                if fid < 0 or fid >= self.ndatf:
                    raise AccessManagerUserError(AMError.CL_FILE_OUT_OF_RANGE, f"FILE%={fid} out of range")
                if fid in self._dat_files:
                    raise AccessManagerUserError(AMError.CO_FILE_IN_USE, f"FILE%={fid} already in use")

            if fid in self._dat_files:
                # Shared multiuser re-open of already-open data file
                df = self._dat_files[fid]
                if not allow_corrupt and df.reclen != int(reclen):
                    raise AccessManagerUserError(AMError.KG_DAT_BAD_PARAM, "RECLEN% mismatch on shared open")
                if df.header.pw_flag:
                    from .datafile import _hash_password
                    if not password or _hash_password(password) != df.header.pw_hash:
                        raise AccessManagerUserError(AMError.GG_DAT_BAD_PASSWORD, "Incorrect password")
                if self.multiuser:
                    ctx.lokcod = int(self.locks.set_lock(ctx.progid, fid, lock_code, 0))
                else:
                    ctx.lokcod = 0
                self._dat_users.setdefault(fid, set()).add(ctx.progid)
                return fid

            # Open or create underlying DataFile
            df = DataFile(
                path=disk_path,
                file_tag=self._file_tag("DAT", disk_path),
                reclen=int(reclen),
                password=password,
                allow_corrupt=allow_corrupt,
                hardened=self.hardened,
                wal=self.wal if self.wal_enabled else None,
            )
            self._dat_files[fid] = df
            self._dat_names[fid] = canonical
            self._dat_users[fid] = {ctx.progid}
            if self.multiuser:
                ctx.lokcod = int(self.locks.set_lock(ctx.progid, fid, lock_code, 0))
            else:
                ctx.lokcod = 0
            return fid

        return self._exec(ctx, _run, default_err_return=-1)

    def op_opndat(self, ctx: _UserState, file_no: int, dlock: int, filname: str, reclen: int) -> int:
        return self._open_dat_common(ctx, file_no, dlock, filname, reclen, allow_corrupt=False)

    def op_oprdat(self, ctx: _UserState, file_no: int, dlock: int, filname: str, reclen: int) -> int:
        return self._open_dat_common(ctx, file_no, dlock, filname, reclen, allow_corrupt=True)

    def op_clsdat(self, ctx: _UserState, file_no: int) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=False)
            df = self._get_dat(file_no, not_open_err=AMError.DJ_DAT_INACTIVE)
            fid = int(file_no)
            if self.multiuser:
                users = self._dat_users.get(fid, set())
                users.discard(ctx.progid)
                if users:
                    # Other users still hold this file: flush updates without closing (Manual p. 3-23)
                    df.save()
                    return 0
            df.close()
            self._dat_files.pop(fid, None)
            self._dat_names.pop(fid, None)
            self._dat_users.pop(fid, None)
            return 0

        return self._exec(ctx, _run, return_err_code=True)

    def op_savdat(self, ctx: _UserState, file_no: int) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=False)
            df = self._get_dat(file_no)
            df.save()
            return 0

        return self._exec(ctx, _run, return_err_code=True)

    def op_eradat(self, ctx: _UserState, file_no: int, dlock: int) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=False)
            df = self._get_dat(file_no, not_open_err=AMError.JO_ERADAT_NOT_OPEN)
            lock_code = self._validate_dlock_dat(dlock, (0, 3, 4))
            fid = int(file_no)
            if self.multiuser and lock_code != 0:
                lc = self.locks.set_lock(ctx.progid, fid, lock_code, 0)
                ctx.lokcod = int(lc)
                if lc != LokCod.OK:
                    return 0
            else:
                ctx.lokcod = 0
            df.erase()
            self._dat_files.pop(fid, None)
            self._dat_names.pop(fid, None)
            self._dat_users.pop(fid, None)
            self.locks.clear_file(fid)
            return 0

        return self._exec(ctx, _run, return_err_code=True)

    def op_getdfs(self, ctx: _UserState, file_no: int) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=False)
            df = self._get_dat(file_no)
            return self._split_drn_out(ctx, df.get_dfs())

        return self._exec(ctx, _run, default_err_return=0)

    def op_getdfu(self, ctx: _UserState, file_no: int) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=False)
            df = self._get_dat(file_no)
            return self._split_drn_out(ctx, df.get_dfu())

        return self._exec(ctx, _run, default_err_return=0)

    # -----------------------------------------------------------------------
    # Data File Updates (4)
    # -----------------------------------------------------------------------

    def op_newrec(self, ctx: _UserState, file_no: int, dlock: int) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=False)
            df = self._get_dat(file_no)
            lock_code = self._validate_dlock_dat(dlock, (0, 1, 2))
            fid = int(file_no)
            if self.multiuser and lock_code != 0:
                if self.locks.has_other_excl_file_lock(ctx.progid, fid):
                    ctx.lokcod = int(LokCod.EXCL_FILE_CONFLICT)
                    return self._split_drn_out(ctx, 0)
            drn32 = df.new_rec()
            if self.multiuser and lock_code != 0:
                ctx.lokcod = int(self.locks.set_lock(ctx.progid, fid, lock_code, drn32))
            else:
                ctx.lokcod = 0
            return self._split_drn_out(ctx, drn32)

        return self._exec(ctx, _run, default_err_return=0)

    def op_readat(self, ctx: _UserState, file_no: int, drn: int, buf: bytearray) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=False)
            df = self._get_dat(file_no)
            drn32 = self._combine_drn(ctx, drn)
            if not isinstance(buf, bytearray):
                raise AccessManagerUserError(AMError.KG_DAT_BAD_PARAM, "READAT buffer must be a mutable bytearray")
            if len(buf) < df.reclen:
                raise AccessManagerUserError(
                    AMError.KG_DAT_BAD_PARAM,
                    f"READAT buffer length {len(buf)} < RECLEN% {df.reclen}",
                )
            data = df.read_dat(drn32)
            buf[: df.reclen] = data
            return 0

        return self._exec(ctx, _run, return_err_code=True)

    def op_wrtdat(self, ctx: _UserState, file_no: int, drn: int, buf: bytes | bytearray | memoryview) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=False)
            df = self._get_dat(file_no)
            drn32 = self._combine_drn(ctx, drn)
            df.wrt_dat(drn32, buf)
            return 0

        return self._exec(ctx, _run, return_err_code=True)

    def op_retrec(self, ctx: _UserState, file_no: int, dlock: int, drn: int) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=False)
            df = self._get_dat(file_no)
            lock_code = self._validate_dlock_dat(dlock, (0, 1, 2))
            drn32 = self._combine_drn(ctx, drn)
            fid = int(file_no)
            if self.multiuser and lock_code != 0:
                lc = self.locks.set_lock(ctx.progid, fid, lock_code, drn32)
                ctx.lokcod = int(lc)
                if lc != LokCod.OK:
                    return 0
            else:
                ctx.lokcod = 0
            df.ret_rec(drn32)
            # Atomic deletion + automatic record lock release (Manual p. 3-80)
            if self.multiuser:
                self.locks.release_record_if_held(ctx.progid, fid, drn32)
            return 0

        return self._exec(ctx, _run, return_err_code=True)

    # -----------------------------------------------------------------------
    # Index File Setup & Maintenance (7)
    # -----------------------------------------------------------------------

    def _get_idx(self, key_no: int, *, not_open_err: AMError = AMError.BN_IDX_NOT_OPEN) -> BTreeIndexFile:
        kid = int(key_no)
        if kid < 0 or kid >= self.nkeys:
            raise AccessManagerUserError(AMError.AN_KEY_OUT_OF_RANGE, f"KEY%={kid} outside [0, {self.nkeys - 1}]")
        idx = self._idx_files.get(kid)
        if idx is None or not idx.is_open:
            raise AccessManagerUserError(not_open_err, f"Index file {kid} is not open")
        return idx

    def _open_idx_common(
        self,
        ctx: _UserState,
        key_no: int,
        idxname: str,
        keylen: int,
        keytyp: int,
        dupkey: int,
        *,
        allow_corrupt: bool,
    ) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=True)
            canonical, disk_path, password = parse_filename_and_password(idxname, self.base_dir, is_index=True)

            kid = int(key_no)
            if kid == -1:
                for existing_id, cname in self._idx_names.items():
                    if cname == canonical:
                        kid = existing_id
                        break
                if kid == -1:
                    for cand in range(self.nkeys):
                        if cand not in self._idx_files:
                            kid = cand
                            break
                if kid == -1:
                    raise AccessManagerUserError(AMError.AN_KEY_OUT_OF_RANGE, "No free index file slots available")
            else:
                if kid < 0 or kid >= self.nkeys:
                    raise AccessManagerUserError(AMError.AN_KEY_OUT_OF_RANGE, f"KEY%={kid} out of range")
                if kid in self._idx_files:
                    raise AccessManagerUserError(AMError.BA_KEY_IN_USE, f"KEY%={kid} already in use")

            if kid in self._idx_files:
                idx = self._idx_files[kid]
                if not allow_corrupt and (idx.keylen != int(keylen) or idx.keytyp != int(keytyp)):
                    raise AccessManagerUserError(AMError.II_IDX_BAD_PARAM, "Shared index key spec mismatch")
                if idx.header.pw_flag:
                    from .btree import _hash_password
                    if not password or _hash_password(password) != idx.header.pw_hash:
                        raise AccessManagerUserError(AMError.EI_IDX_BAD_PASSWORD, "Incorrect index password")
                self._idx_users.setdefault(kid, set()).add(ctx.progid)
                return kid

            idx = BTreeIndexFile(
                path=disk_path,
                file_tag=self._file_tag("IDX", disk_path),
                nnsec=self.nnsec,
                keylen=int(keylen),
                keytyp=int(keytyp),
                dupkey=int(dupkey),
                buffer_pool=self.buffer_pool,
                password=password,
                allow_corrupt=allow_corrupt,
                hardened=self.hardened,
                wal=self.wal if self.wal_enabled else None,
            )
            self._idx_files[kid] = idx
            self._idx_names[kid] = canonical
            self._idx_users[kid] = {ctx.progid}
            return kid

        return self._exec(ctx, _run, default_err_return=-1)

    def op_opnidx(self, ctx: _UserState, key_no: int, idxname: str, keylen: int, keytyp: int, dupkey: int) -> int:
        return self._open_idx_common(ctx, key_no, idxname, keylen, keytyp, dupkey, allow_corrupt=False)

    def op_opridx(self, ctx: _UserState, key_no: int, idxname: str, keylen: int, keytyp: int, dupkey: int) -> int:
        return self._open_idx_common(ctx, key_no, idxname, keylen, keytyp, dupkey, allow_corrupt=True)

    def op_clsidx(self, ctx: _UserState, key_no: int) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=True)
            idx = self._get_idx(key_no, not_open_err=AMError.BL_IDX_INACTIVE)
            kid = int(key_no)
            if self.multiuser:
                users = self._idx_users.get(kid, set())
                users.discard(ctx.progid)
                if users:
                    idx.save()
                    return 0
            idx.close()
            self._idx_files.pop(kid, None)
            self._idx_names.pop(kid, None)
            self._idx_users.pop(kid, None)
            return 0

        return self._exec(ctx, _run, return_err_code=True)

    def op_savidx(self, ctx: _UserState, key_no: int) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=True)
            idx = self._get_idx(key_no)
            idx.save()
            return 0

        return self._exec(ctx, _run, return_err_code=True)

    def op_eraidx(self, ctx: _UserState, key_no: int) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=True)
            idx = self._get_idx(key_no, not_open_err=AMError.IA_ERAIDX_NOT_OPEN)
            kid = int(key_no)
            idx.erase()
            self._idx_files.pop(kid, None)
            self._idx_names.pop(kid, None)
            self._idx_users.pop(kid, None)
            return 0

        return self._exec(ctx, _run, return_err_code=True)

    def op_nmnods(self, ctx: _UserState, key_no: int) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=True)
            idx = self._get_idx(key_no)
            return int(idx.header.num_nodes) & 0xFFFF

        return self._exec(ctx, _run, default_err_return=0)

    def op_nokeys(self, ctx: _UserState, key_no: int) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=True)
            idx = self._get_idx(key_no)
            return self._split_drn_out(ctx, idx.header.num_keys)

        return self._exec(ctx, _run, default_err_return=0)

    # -----------------------------------------------------------------------
    # Index File Updates (3): ADDKEY, DELKEY, UPDPTR
    # -----------------------------------------------------------------------

    def op_addkey(self, ctx: _UserState, key_no: int, file_no: int, dlock: int, keyval: KeyInput, drn: int) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=True)
            idx = self._get_idx(key_no)
            lock_code = self._validate_dlock_idx(dlock, (0, 1, 2))
            drn32 = self._combine_drn(ctx, drn)
            if self.multiuser and lock_code != 0:
                lc = self.locks.set_lock(ctx.progid, int(file_no), lock_code, drn32)
                ctx.lokcod = int(lc)
                if lc != LokCod.OK:
                    return int(AddKeyResult.LOCK_DENIED)
            else:
                ctx.lokcod = 0
            if is_null_key(keyval):
                return int(AddKeyResult.OK)
            return int(idx.add_key(keyval, drn32))

        return self._exec(ctx, _run, default_err_return=0)

    def op_delkey(self, ctx: _UserState, key_no: int, file_no: int, dlock: int, keyval: KeyInput, drn: int) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=True)
            idx = self._get_idx(key_no)
            lock_code = self._validate_dlock_idx(dlock, (0, 1, 2))
            drn32 = self._combine_drn(ctx, drn)
            if self.multiuser and lock_code != 0:
                lc = self.locks.set_lock(ctx.progid, int(file_no), lock_code, drn32)
                ctx.lokcod = int(lc)
                if lc != LokCod.OK:
                    return int(DelKeyResult.LOCK_DENIED)
            else:
                ctx.lokcod = 0
            if is_null_key(keyval):
                return int(DelKeyResult.OK)
            return int(idx.del_key(keyval, drn32))

        return self._exec(ctx, _run, default_err_return=0)

    def op_updptr(self, ctx: _UserState, key_no: int, file_no: int, dlock: int, keyval: KeyInput, drn: int) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=True)
            idx = self._get_idx(key_no)
            lock_code = self._validate_dlock_idx(dlock, (0, 1, 2))
            drn32 = self._combine_drn(ctx, drn)
            if self.multiuser and lock_code != 0:
                lc = self.locks.set_lock(ctx.progid, int(file_no), lock_code, drn32)
                ctx.lokcod = int(lc)
                if lc != LokCod.OK:
                    # Manual Table 3-38: index is not searched if lock denied
                    return int(UpdPtrResult.LOCK_DENIED)
            else:
                ctx.lokcod = 0
            return int(idx.upd_ptr(keyval, drn32))

        return self._exec(ctx, _run, default_err_return=0)

    # -----------------------------------------------------------------------
    # Index File Searches (8): GETKEY, SERKEY, AFTKEY, BEFKEY, FRSKEY, LASKEY, NXTKEY, PRVKEY
    # -----------------------------------------------------------------------

    def _finish_search(
        self,
        ctx: _UserState,
        idx: BTreeIndexFile,
        file_no: int,
        lock_code: int,
        drn32: int,
        found_key: bytes | None,
        idxval: KeyBuffer | bytearray | None,
        *,
        keyval_obj: object | None = None,
    ) -> int:
        if idxval is not None:
            write_idxval_output(idxval, found_key, idx.keylen, keyval_obj=keyval_obj)
        if drn32 != 0 and self.multiuser and lock_code != 0:
            # Manual p. 1-12: even if lock denied, still return DRN% and populate IDXVAL$
            ctx.lokcod = int(self.locks.set_lock(ctx.progid, int(file_no), lock_code, drn32))
        else:
            ctx.lokcod = 0
        return self._split_drn_out(ctx, drn32)

    def op_getkey(self, ctx: _UserState, key_no: int, file_no: int, dlock: int, keyval: KeyInput) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=True)
            idx = self._get_idx(key_no)
            lock_code = self._validate_dlock_idx(dlock, (0, 1, 2))
            drn32, fk = idx.get_key(keyval)
            return self._finish_search(ctx, idx, file_no, lock_code, drn32, fk, None)

        return self._exec(ctx, _run, default_err_return=0)

    def op_serkey(
        self, ctx: _UserState, key_no: int, file_no: int, dlock: int, keyval: KeyInput, idxval: KeyBuffer | bytearray
    ) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=True)
            idx = self._get_idx(key_no)
            lock_code = self._validate_dlock_idx(dlock, (0, 1, 2))
            write_idxval_output(idxval, None, idx.keylen, keyval_obj=keyval)
            drn32, fk = idx.ser_key(keyval)
            return self._finish_search(ctx, idx, file_no, lock_code, drn32, fk, idxval, keyval_obj=keyval)

        return self._exec(ctx, _run, default_err_return=0)

    def op_aftkey(
        self, ctx: _UserState, key_no: int, file_no: int, dlock: int, keyval: KeyInput, idxval: KeyBuffer | bytearray
    ) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=True)
            idx = self._get_idx(key_no)
            lock_code = self._validate_dlock_idx(dlock, (0, 1, 2))
            write_idxval_output(idxval, None, idx.keylen, keyval_obj=keyval)
            drn32, fk = idx.aft_key(keyval)
            return self._finish_search(ctx, idx, file_no, lock_code, drn32, fk, idxval, keyval_obj=keyval)

        return self._exec(ctx, _run, default_err_return=0)

    def op_befkey(
        self, ctx: _UserState, key_no: int, file_no: int, dlock: int, keyval: KeyInput, idxval: KeyBuffer | bytearray
    ) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=True)
            idx = self._get_idx(key_no)
            lock_code = self._validate_dlock_idx(dlock, (0, 1, 2))
            write_idxval_output(idxval, None, idx.keylen, keyval_obj=keyval)
            drn32, fk = idx.bef_key(keyval)
            return self._finish_search(ctx, idx, file_no, lock_code, drn32, fk, idxval, keyval_obj=keyval)

        return self._exec(ctx, _run, default_err_return=0)

    def op_frskey(
        self, ctx: _UserState, key_no: int, file_no: int, dlock: int, idxval: KeyBuffer | bytearray
    ) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=True)
            idx = self._get_idx(key_no)
            lock_code = self._validate_dlock_idx(dlock, (0, 1, 2))
            write_idxval_output(idxval, None, idx.keylen)
            drn32, fk = idx.frs_key()
            return self._finish_search(ctx, idx, file_no, lock_code, drn32, fk, idxval)

        return self._exec(ctx, _run, default_err_return=0)

    def op_laskey(
        self, ctx: _UserState, key_no: int, file_no: int, dlock: int, idxval: KeyBuffer | bytearray
    ) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=True)
            idx = self._get_idx(key_no)
            lock_code = self._validate_dlock_idx(dlock, (0, 1, 2))
            write_idxval_output(idxval, None, idx.keylen)
            drn32, fk = idx.las_key()
            return self._finish_search(ctx, idx, file_no, lock_code, drn32, fk, idxval)

        return self._exec(ctx, _run, default_err_return=0)

    def op_nxtkey(
        self, ctx: _UserState, key_no: int, file_no: int, dlock: int, idxval: KeyBuffer | bytearray
    ) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=True)
            idx = self._get_idx(key_no)
            lock_code = self._validate_dlock_idx(dlock, (0, 1, 2))
            write_idxval_output(idxval, None, idx.keylen)
            drn32, fk = idx.nxt_key()
            return self._finish_search(ctx, idx, file_no, lock_code, drn32, fk, idxval)

        return self._exec(ctx, _run, default_err_return=0)

    def op_prvkey(
        self, ctx: _UserState, key_no: int, file_no: int, dlock: int, idxval: KeyBuffer | bytearray
    ) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=True)
            idx = self._get_idx(key_no)
            lock_code = self._validate_dlock_idx(dlock, (0, 1, 2))
            write_idxval_output(idxval, None, idx.keylen)
            drn32, fk = idx.prv_key()
            return self._finish_search(ctx, idx, file_no, lock_code, drn32, fk, idxval)

        return self._exec(ctx, _run, default_err_return=0)

    # -----------------------------------------------------------------------
    # Data Locking (2): SETLOK, FRELOK
    # -----------------------------------------------------------------------

    def op_setlok(self, ctx: _UserState, file_no: int, dlock: int, drn: int) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=False)
            fid = int(file_no)
            if fid < 0 or fid >= self.ndatf:
                raise AccessManagerUserError(AMError.CL_FILE_OUT_OF_RANGE, f"FILE%={fid} out of range")
            lock_code = self._validate_dlock_dat(dlock, (0, 1, 2, 3, 4))
            drn32 = self._combine_drn(ctx, drn)
            if lock_code in (DLockCode.SHARED_REC, DLockCode.EXCL_REC) and drn32 == 0:
                raise AccessManagerUserError(AMError.CD_DRN_ZERO_OR_EOF, "SETLOK record lock with DRN=0")
            if not self.multiuser:
                ctx.lokcod = 0
                return 0
            lc = self.locks.set_lock(ctx.progid, fid, lock_code, drn32)
            ctx.lokcod = int(lc)
            return int(lc)

        return self._exec(ctx, _run, default_err_return=1)

    def op_frelok(self, ctx: _UserState, file_no: int, dlock: int, drn: int) -> int:
        def _run() -> int:
            self._require_init(ctx, is_index=False)
            fid = int(file_no)
            if fid < 0 or fid >= self.ndatf:
                raise AccessManagerUserError(AMError.CL_FILE_OUT_OF_RANGE, f"FILE%={fid} out of range")
            lock_code = self._validate_dlock_dat(dlock, (0, 1, 2, 3, 4, 5, 6, 7))
            drn32 = self._combine_drn(ctx, drn)
            if lock_code in (DLockCode.SHARED_REC, DLockCode.EXCL_REC, DLockCode.FREE_ANY_REC) and drn32 == 0:
                raise AccessManagerUserError(AMError.CD_DRN_ZERO_OR_EOF, "FRELOK record unlock with DRN=0")
            if not self.multiuser:
                ctx.lokcod = 0
                return 0
            lc = self.locks.free_lock(ctx.progid, fid, lock_code, drn32)
            ctx.lokcod = int(lc)
            return int(lc)

        return self._exec(ctx, _run, default_err_return=1)

    # -----------------------------------------------------------------------
    # Orderly Shutdown (STOPAM80) & Diagnostics
    # -----------------------------------------------------------------------

    def close_all(self) -> dict[str, int]:
        with self._rlock:
            idx_closed = 0
            dat_closed = 0
            for kid in list(self._idx_files.keys()):
                try:
                    self._idx_files[kid].close()
                    idx_closed += 1
                except Exception:
                    pass
                self._idx_files.pop(kid, None)
                self._idx_names.pop(kid, None)
                self._idx_users.pop(kid, None)
            for fid in list(self._dat_files.keys()):
                try:
                    self._dat_files[fid].close()
                    dat_closed += 1
                except Exception:
                    pass
                self._dat_files.pop(fid, None)
                self._dat_names.pop(fid, None)
                self._dat_users.pop(fid, None)
            self._active_progids.clear()
            self.locks = LogicalLockManager()
            return {"indexes_closed": idx_closed, "data_files_closed": dat_closed}

    def telemetry(self) -> dict[str, Any]:
        with self._rlock:
            buf_bytes = (
                compute_multiuser_buffer_bytes(self.nbufs, self.nnsec)
                if self.multiuser
                else compute_single_user_buffer_bytes(self.nkeys, self.ndatf, self.nbufs, self.nnsec)
            )
            return {
                "contract": ACCESS_MANAGER_CONTRACT,
                "mode": "multiuser" if self.multiuser else "single_user",
                "running": self.running,
                "base_dir": str(self.base_dir),
                "nnsec": self.nnsec,
                "page_size": self.nnsec * SECTOR_BYTES,
                "nbufs": self.nbufs,
                "nkeys": self.nkeys,
                "ndatf": self.ndatf,
                "buffer_formula_bytes": buf_bytes,
                "rsp_queue_bytes": RSP_QUEUE_BYTES.get(self.max_users, self.max_users * 256) if self.multiuser else 0,
                "open_indexes": len(self._idx_files),
                "open_data_files": len(self._dat_files),
                "active_users": sorted(self._active_progids),
                "buffer_pool": self.buffer_pool.stats(),
                "wal_enabled": self.wal.enabled,
                "wal_lsn": self.wal.current_lsn,
                "locks": self.locks.snapshot(),
                "constitutional": constitutional_metadata(),
            }


# ---------------------------------------------------------------------------
# Public Mixin Exposing All 37 Canonical Functions (lower + UPPER aliases)
# ---------------------------------------------------------------------------


class _AccessManager37Mixin:
    _core: _AccessManagerCore
    _ctx: _UserState

    @property
    def last_drn32(self) -> int:
        return self._ctx.last_drn32

    @property
    def progid(self) -> int:
        return self._ctx.progid

    # System (4)
    def intusr(self, progid: int = -1, erropt: int = 1, timout: int = 3) -> int:
        return self._core.op_intusr(self._ctx, progid, erropt, timout)

    def setup(self, nbufs: int, nkeys: int, nnsec: int, ndatf: int) -> int:
        return self._core.op_setup(self._ctx, nbufs, nkeys, nnsec, ndatf)

    def errcod(self) -> int:
        return self._ctx.errcod

    def lokcod(self) -> int:
        return self._ctx.lokcod

    # Data Setup & Maintenance (9)
    def opndat(self, file_no: int, dlock: int, filname: str, reclen: int) -> int:
        return self._core.op_opndat(self._ctx, file_no, dlock, filname, reclen)

    def oprdat(self, file_no: int, dlock: int, filname: str, reclen: int) -> int:
        return self._core.op_oprdat(self._ctx, file_no, dlock, filname, reclen)

    def clsdat(self, file_no: int) -> int:
        return self._core.op_clsdat(self._ctx, file_no)

    def savdat(self, file_no: int) -> int:
        return self._core.op_savdat(self._ctx, file_no)

    def eradat(self, file_no: int, dlock: int = 0) -> int:
        return self._core.op_eradat(self._ctx, file_no, dlock)

    def getdfs(self, file_no: int) -> int:
        return self._core.op_getdfs(self._ctx, file_no)

    def getdfu(self, file_no: int) -> int:
        return self._core.op_getdfu(self._ctx, file_no)

    def datval(self) -> int:
        return self._ctx.datval_hi

    def setdat(self, high16: int) -> None:
        self._ctx.setdat_hi = int(high16) & 0xFFFF

    # Data Update (4)
    def newrec(self, file_no: int, dlock: int = 0) -> int:
        return self._core.op_newrec(self._ctx, file_no, dlock)

    def readat(self, file_no: int, drn: int, buf: bytearray) -> int:
        return self._core.op_readat(self._ctx, file_no, drn, buf)

    def wrtdat(self, file_no: int, drn: int, buf: bytes | bytearray | memoryview) -> int:
        return self._core.op_wrtdat(self._ctx, file_no, drn, buf)

    def retrec(self, file_no: int, dlock: int, drn: int) -> int:
        return self._core.op_retrec(self._ctx, file_no, dlock, drn)

    # Index Setup & Maintenance (7)
    def opnidx(self, key_no: int, idxname: str, keylen: int, keytyp: int, dupkey: int) -> int:
        return self._core.op_opnidx(self._ctx, key_no, idxname, keylen, keytyp, dupkey)

    def opridx(self, key_no: int, idxname: str, keylen: int, keytyp: int, dupkey: int) -> int:
        return self._core.op_opridx(self._ctx, key_no, idxname, keylen, keytyp, dupkey)

    def clsidx(self, key_no: int) -> int:
        return self._core.op_clsidx(self._ctx, key_no)

    def savidx(self, key_no: int) -> int:
        return self._core.op_savidx(self._ctx, key_no)

    def eraidx(self, key_no: int) -> int:
        return self._core.op_eraidx(self._ctx, key_no)

    def nmnods(self, key_no: int) -> int:
        return self._core.op_nmnods(self._ctx, key_no)

    def nokeys(self, key_no: int) -> int:
        return self._core.op_nokeys(self._ctx, key_no)

    # Index Updates (3)
    def addkey(self, key_no: int, file_no: int, dlock: int, keyval: KeyInput, drn: int) -> int:
        return self._core.op_addkey(self._ctx, key_no, file_no, dlock, keyval, drn)

    def delkey(self, key_no: int, file_no: int, dlock: int, keyval: KeyInput, drn: int) -> int:
        return self._core.op_delkey(self._ctx, key_no, file_no, dlock, keyval, drn)

    def updptr(self, key_no: int, file_no: int, dlock: int, keyval: KeyInput, drn: int) -> int:
        return self._core.op_updptr(self._ctx, key_no, file_no, dlock, keyval, drn)

    # Index Searches (8)
    def getkey(self, key_no: int, file_no: int, dlock: int, keyval: KeyInput) -> int:
        return self._core.op_getkey(self._ctx, key_no, file_no, dlock, keyval)

    def serkey(
        self, key_no: int, file_no: int, dlock: int, keyval: KeyInput, idxval: KeyBuffer | bytearray
    ) -> int:
        return self._core.op_serkey(self._ctx, key_no, file_no, dlock, keyval, idxval)

    def aftkey(
        self, key_no: int, file_no: int, dlock: int, keyval: KeyInput, idxval: KeyBuffer | bytearray
    ) -> int:
        return self._core.op_aftkey(self._ctx, key_no, file_no, dlock, keyval, idxval)

    def befkey(
        self, key_no: int, file_no: int, dlock: int, keyval: KeyInput, idxval: KeyBuffer | bytearray
    ) -> int:
        return self._core.op_befkey(self._ctx, key_no, file_no, dlock, keyval, idxval)

    def frskey(self, key_no: int, file_no: int, dlock: int, idxval: KeyBuffer | bytearray) -> int:
        return self._core.op_frskey(self._ctx, key_no, file_no, dlock, idxval)

    def laskey(self, key_no: int, file_no: int, dlock: int, idxval: KeyBuffer | bytearray) -> int:
        return self._core.op_laskey(self._ctx, key_no, file_no, dlock, idxval)

    def nxtkey(self, key_no: int, file_no: int, dlock: int, idxval: KeyBuffer | bytearray) -> int:
        return self._core.op_nxtkey(self._ctx, key_no, file_no, dlock, idxval)

    def prvkey(self, key_no: int, file_no: int, dlock: int, idxval: KeyBuffer | bytearray) -> int:
        return self._core.op_prvkey(self._ctx, key_no, file_no, dlock, idxval)

    # Data Locking (2)
    def setlok(self, file_no: int, dlock: int, drn: int = 0) -> int:
        return self._core.op_setlok(self._ctx, file_no, dlock, drn)

    def frelok(self, file_no: int, dlock: int, drn: int = 0) -> int:
        return self._core.op_frelok(self._ctx, file_no, dlock, drn)

    # Authentic uppercase aliases (INTUSR..WRTDAT)
    INTUSR = intusr
    SETUP = setup
    ERRCOD = errcod
    LOKCOD = lokcod
    OPNDAT = opndat
    OPRDAT = oprdat
    CLSDAT = clsdat
    SAVDAT = savdat
    ERADAT = eradat
    GETDFS = getdfs
    GETDFU = getdfu
    DATVAL = datval
    SETDAT = setdat
    NEWREC = newrec
    READAT = readat
    WRTDAT = wrtdat
    RETREC = retrec
    OPNIDX = opnidx
    OPRIDX = opridx
    CLSIDX = clsidx
    SAVIDX = savidx
    ERAIDX = eraidx
    NMNODS = nmnods
    NOKEYS = nokeys
    ADDKEY = addkey
    DELKEY = delkey
    UPDPTR = updptr
    GETKEY = getkey
    SERKEY = serkey
    AFTKEY = aftkey
    BEFKEY = befkey
    FRSKEY = frskey
    LASKEY = laskey
    NXTKEY = nxtkey
    PRVKEY = prvkey
    SETLOK = setlok
    FRELOK = frelok

    # Ergonomic Pythonic 32-bit helpers built strictly on top of the 37 canonical calls
    def drn32(self, low16: int) -> int:
        return ((self.datval() & 0xFFFF) << 16) | (int(low16) & 0xFFFF)

    def read_record_bytes(self, file_no: int, drn32: int) -> bytes | None:
        df = self._core._dat_files.get(int(file_no))
        if df is None:
            return None
        buf = bytearray(df.reclen)
        self.setdat((drn32 >> 16) & 0xFFFF)
        rc = self.readat(file_no, drn32 & 0xFFFF, buf)
        if rc != 0:
            return None
        return bytes(buf)

    def write_record_bytes(self, file_no: int, drn32: int, payload: bytes) -> int:
        self.setdat((drn32 >> 16) & 0xFFFF)
        return self.wrtdat(file_no, drn32 & 0xFFFF, payload)

    def get_index_handle(self, key_no: int) -> BTreeIndexFile | None:
        return self._core._idx_files.get(int(key_no))

    def get_data_handle(self, file_no: int) -> DataFile | None:
        return self._core._dat_files.get(int(file_no))


class AccessManager(_AccessManager37Mixin):
    """Single-user Access Manager instance (AM80CB80.IRL + AM80BUF.IRL)."""

    def __init__(
        self,
        base_dir: Path | str,
        *,
        hardened: bool = True,
        wal_enabled: bool = True,
        max_buffer_bytes: int | None = None,
    ) -> None:
        self._core = _AccessManagerCore(
            base_dir,
            multiuser=False,
            max_users=1,
            nbufs=6,
            nkeys=3,
            nnsec=DEFAULT_NNSEC,
            ndatf=1,
            hardened=hardened,
            wal_enabled=wal_enabled,
            max_buffer_bytes=max_buffer_bytes,
        )
        self._ctx = _UserState(progid=0, erropt=1, initialized=False)

    def close_all(self) -> dict[str, int]:
        return self._core.close_all()

    def telemetry(self) -> dict[str, Any]:
        return self._core.telemetry()

    def __enter__(self) -> "AccessManager":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close_all()


class AccessManagerClient(_AccessManager37Mixin):
    """Multiuser Access Manager client interface (AMQ8*.IRL) attached to an AccessManagerServer."""

    def __init__(self, server: "AccessManagerServer") -> None:
        self._server = server
        self._core = server._core
        self._ctx = _UserState(progid=-1, erropt=1, initialized=False)

    def disconnect(self) -> None:
        with self._core._rlock:
            if self._ctx.initialized:
                self._core.locks.release_all_for_user(self._ctx.progid)
                self._core._active_progids.discard(self._ctx.progid)
                self._ctx.initialized = False


class AccessManagerServer:
    """MP/M II shared background server (AM80.PRL + AM80x.RSP) serving concurrent clients."""

    def __init__(
        self,
        base_dir: Path | str,
        *,
        max_users: int = MPM_LIMITS["max_users"],
        nbufs: int = 20,
        nkeys: int = MPM_LIMITS["max_idx"],
        nnsec: int = DEFAULT_NNSEC,
        ndatf: int = MPM_LIMITS["max_dat"],
        hardened: bool = True,
        wal_enabled: bool = True,
    ) -> None:
        if max_users < 1:
            raise ValueError("max_users must be >= 1")
        if nbufs < MIN_BUFFERS:
            raise AccessManagerUserError(AMError.MA_BAD_SETUP, f"AM80.PRL NBUFS%={nbufs} < {MIN_BUFFERS}")
        self._core = _AccessManagerCore(
            base_dir,
            multiuser=True,
            max_users=int(max_users),
            nbufs=int(nbufs),
            nkeys=int(nkeys),
            nnsec=int(nnsec),
            ndatf=int(ndatf),
            hardened=hardened,
            wal_enabled=wal_enabled,
        )

    def connect(self) -> AccessManagerClient:
        return AccessManagerClient(self)

    def stop_am80(self) -> dict[str, Any]:
        """STOPAM80.PRL: close all open index/data files, release locks, and mark server stopped."""
        with self._core._rlock:
            closed = self._core.close_all()
            self._core.running = False
            return {"terminated": True, **closed, "constitutional": constitutional_metadata()}

    def telemetry(self) -> dict[str, Any]:
        return self._core.telemetry()

    def verify_lock_invariants(self) -> dict[str, Any]:
        with self._core._rlock:
            return self._core.locks.verify_invariants()

    def __enter__(self) -> "AccessManagerServer":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.stop_am80()
