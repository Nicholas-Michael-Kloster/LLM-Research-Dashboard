"""MP/M II multiuser logical file/record lock manager (SETLOK/FRELOK/LOKCOD) for Access Manager.

Implements exact Digital Research Access Manager Reference Manual Tables 3-12 and 3-35:
  - Non-blocking logical locks: every lock request returns LOKCOD in {0, 1, 2} immediately
    (zero wait-for blocking edges => deadlock-free by construction).
  - Lock requests (SETLOK / piggybacked DLOCK%):
      0 = ignore locks (LOKCOD=0)
      1 = shared record lock on (FILE%, DRN32)
      2 = exclusive record lock on (FILE%, DRN32) (supports sole-holder upgrade from shared)
      3 = shared file lock on FILE%
      4 = exclusive file lock on FILE% (granted iff no other user holds any file/record lock)
  - Lock releases (FRELOK DLOCK%):
      0 = no-op (LOKCOD=0)
      1 = release shared record lock on DRN32
      2 = release exclusive record lock on DRN32
      3 = release shared file lock on FILE%
      4 = release exclusive file lock on FILE%
      5 = release either shared or exclusive record lock on DRN32
      6 = release all locks held by PROGID% on FILE%
      7 = release all locks held by PROGID% on all files >= FILE%
  - Atomic RETREC record deletion + automatic record-lock release.
  - Exhaustive mutual-exclusion invariant auditor (`verify_invariants`).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .constants import AMError, AccessManagerUserError, DLockCode, LokCod


@dataclass
class _FileLockTable:
    shared_file: set[int] = field(default_factory=set)
    excl_file: int | None = None
    rec_shared: dict[int, set[int]] = field(default_factory=dict)
    rec_excl: dict[int, int] = field(default_factory=dict)

    def is_empty(self) -> bool:
        return (
            not self.shared_file
            and self.excl_file is None
            and not self.rec_shared
            and not self.rec_excl
        )


class LogicalLockManager:
    """Thread-external (caller-synchronized) deterministic MP/M II logical lock table."""

    def __init__(self) -> None:
        self._files: dict[int, _FileLockTable] = {}
        self.requests_total: int = 0
        self.conflicts_total: int = 0
        self.releases_total: int = 0

    def _table(self, file_id: int) -> _FileLockTable:
        fid = int(file_id)
        tbl = self._files.get(fid)
        if tbl is None:
            tbl = _FileLockTable()
            self._files[fid] = tbl
        return tbl

    def _prune(self, file_id: int) -> None:
        fid = int(file_id)
        tbl = self._files.get(fid)
        if tbl is not None and tbl.is_empty():
            del self._files[fid]

    def set_lock(self, progid: int, file_id: int, dlock: int, drn32: int = 0) -> LokCod:
        """Evaluate and apply SETLOK (DLOCK% in 0..4), returning LOKCOD (0, 1, or 2)."""
        self.requests_total += 1
        uid = int(progid)
        fid = int(file_id)
        code = int(dlock)
        rec = int(drn32)

        if code == DLockCode.NONE:
            return LokCod.OK
        if code not in (
            DLockCode.SHARED_REC,
            DLockCode.EXCL_REC,
            DLockCode.SHARED_FILE,
            DLockCode.EXCL_FILE,
        ):
            raise AccessManagerUserError(AMError.KA_DAT_BAD_DLOCK, f"Illegal SETLOK DLOCK%={code}")

        tbl = self._table(fid)

        if code == DLockCode.SHARED_REC:
            if tbl.excl_file is not None and tbl.excl_file != uid:
                self.conflicts_total += 1
                return LokCod.EXCL_FILE_CONFLICT
            cur_excl = tbl.rec_excl.get(rec)
            if cur_excl is not None and cur_excl != uid:
                self.conflicts_total += 1
                return LokCod.RECORD_CONFLICT
            if cur_excl == uid:
                # Caller already owns exclusive record lock
                return LokCod.OK
            tbl.rec_shared.setdefault(rec, set()).add(uid)
            return LokCod.OK

        if code == DLockCode.EXCL_REC:
            if tbl.excl_file is not None and tbl.excl_file != uid:
                self.conflicts_total += 1
                return LokCod.EXCL_FILE_CONFLICT
            cur_excl = tbl.rec_excl.get(rec)
            if cur_excl is not None and cur_excl != uid:
                self.conflicts_total += 1
                return LokCod.RECORD_CONFLICT
            shared_others = tbl.rec_shared.get(rec, set()) - {uid}
            if shared_others:
                self.conflicts_total += 1
                return LokCod.RECORD_CONFLICT
            # Upgrade from shared if held by uid
            if rec in tbl.rec_shared:
                tbl.rec_shared[rec].discard(uid)
                if not tbl.rec_shared[rec]:
                    del tbl.rec_shared[rec]
            tbl.rec_excl[rec] = uid
            return LokCod.OK

        if code == DLockCode.SHARED_FILE:
            if tbl.excl_file is not None and tbl.excl_file != uid:
                self.conflicts_total += 1
                return LokCod.EXCL_FILE_CONFLICT
            if tbl.excl_file == uid:
                return LokCod.OK
            tbl.shared_file.add(uid)
            return LokCod.OK

        # DLockCode.EXCL_FILE (4)
        if tbl.excl_file is not None and tbl.excl_file != uid:
            self.conflicts_total += 1
            return LokCod.EXCL_FILE_CONFLICT
        other_shared_file = bool(tbl.shared_file - {uid})
        other_rec_excl = any(owner != uid for owner in tbl.rec_excl.values())
        other_rec_shared = any(bool(holders - {uid}) for holders in tbl.rec_shared.values())
        if other_shared_file or other_rec_excl or other_rec_shared:
            self.conflicts_total += 1
            return LokCod.RECORD_CONFLICT
        tbl.shared_file.discard(uid)
        tbl.excl_file = uid
        return LokCod.OK

    def free_lock(self, progid: int, file_id: int, dlock: int, drn32: int = 0) -> LokCod:
        """Evaluate and apply FRELOK (DLOCK% in 0..7), returning 0 (OK) or 1 (not held)."""
        uid = int(progid)
        fid = int(file_id)
        code = int(dlock)
        rec = int(drn32)

        if code == DLockCode.NONE:
            return LokCod.OK
        if code not in (1, 2, 3, 4, 5, 6, 7):
            raise AccessManagerUserError(AMError.KA_DAT_BAD_DLOCK, f"Illegal FRELOK DLOCK%={code}")

        if code == DLockCode.FREE_ALL_GE_FILE:
            released_any = False
            for f in sorted(list(self._files.keys())):
                if f >= fid:
                    if self._release_all_on_file(uid, f):
                        released_any = True
            if released_any:
                self.releases_total += 1
                return LokCod.OK
            return LokCod.RECORD_CONFLICT

        tbl = self._files.get(fid)
        if tbl is None:
            return LokCod.RECORD_CONFLICT

        released = False
        if code == DLockCode.SHARED_REC:
            holders = tbl.rec_shared.get(rec)
            if holders is not None and uid in holders:
                holders.discard(uid)
                if not holders:
                    del tbl.rec_shared[rec]
                released = True
        elif code == DLockCode.EXCL_REC:
            if tbl.rec_excl.get(rec) == uid:
                del tbl.rec_excl[rec]
                released = True
        elif code == DLockCode.SHARED_FILE:
            if uid in tbl.shared_file:
                tbl.shared_file.discard(uid)
                released = True
        elif code == DLockCode.EXCL_FILE:
            if tbl.excl_file == uid:
                tbl.excl_file = None
                released = True
        elif code == DLockCode.FREE_ANY_REC:
            if tbl.rec_excl.get(rec) == uid:
                del tbl.rec_excl[rec]
                released = True
            holders = tbl.rec_shared.get(rec)
            if holders is not None and uid in holders:
                holders.discard(uid)
                if not holders:
                    del tbl.rec_shared[rec]
                released = True
        elif code == DLockCode.FREE_ALL_FILE:
            released = self._release_all_on_file(uid, fid)

        self._prune(fid)
        if released:
            self.releases_total += 1
            return LokCod.OK
        return LokCod.RECORD_CONFLICT

    def _release_all_on_file(self, uid: int, fid: int) -> bool:
        tbl = self._files.get(fid)
        if tbl is None:
            return False
        released = False
        if tbl.excl_file == uid:
            tbl.excl_file = None
            released = True
        if uid in tbl.shared_file:
            tbl.shared_file.discard(uid)
            released = True
        for rec in list(tbl.rec_excl.keys()):
            if tbl.rec_excl[rec] == uid:
                del tbl.rec_excl[rec]
                released = True
        for rec in list(tbl.rec_shared.keys()):
            if uid in tbl.rec_shared[rec]:
                tbl.rec_shared[rec].discard(uid)
                if not tbl.rec_shared[rec]:
                    del tbl.rec_shared[rec]
                released = True
        self._prune(fid)
        return released

    def release_record_if_held(self, progid: int, file_id: int, drn32: int) -> bool:
        """Atomic helper used by RETREC to release caller's record lock upon deletion."""
        return self.free_lock(progid, file_id, DLockCode.FREE_ANY_REC, drn32) == LokCod.OK

    def release_all_for_user(self, progid: int) -> int:
        """Release every file and record lock held by `progid` (INTUSR reset or process abort)."""
        uid = int(progid)
        count = 0
        for fid in list(self._files.keys()):
            if self._release_all_on_file(uid, fid):
                count += 1
        return count

    def clear_file(self, file_id: int) -> None:
        """Drop all locks on a file after ERADAT erasure."""
        self._files.pop(int(file_id), None)

    def has_other_excl_file_lock(self, progid: int, file_id: int) -> bool:
        tbl = self._files.get(int(file_id))
        return bool(tbl is not None and tbl.excl_file is not None and tbl.excl_file != int(progid))

    def verify_invariants(self) -> dict[str, Any]:
        """Verify Halbwachs safety invariants across the entire live lock table."""
        violations: list[str] = []
        for fid, tbl in self._files.items():
            if tbl.excl_file is not None:
                owner = tbl.excl_file
                if tbl.shared_file - {owner}:
                    violations.append(f"file_{fid}_excl_and_other_shared_file")
                for rec, ro in tbl.rec_excl.items():
                    if ro != owner:
                        violations.append(f"file_{fid}_rec_{rec}_excl_conflicts_with_excl_file")
                for rec, holders in tbl.rec_shared.items():
                    if holders - {owner}:
                        violations.append(f"file_{fid}_rec_{rec}_shared_conflicts_with_excl_file")
            for rec, ro in tbl.rec_excl.items():
                if rec in tbl.rec_shared and (tbl.rec_shared[rec] - {ro}):
                    violations.append(f"file_{fid}_rec_{rec}_excl_and_shared_conflict")
        return {
            "ok": len(violations) == 0,
            "violations": violations,
            "locked_files": len(self._files),
            "requests_total": self.requests_total,
            "conflicts_total": self.conflicts_total,
            "releases_total": self.releases_total,
        }

    def snapshot(self) -> dict[str, Any]:
        files_out: dict[str, Any] = {}
        for fid, tbl in sorted(self._files.items()):
            files_out[str(fid)] = {
                "excl_file": tbl.excl_file,
                "shared_file": sorted(tbl.shared_file),
                "rec_excl": {str(r): u for r, u in sorted(tbl.rec_excl.items())},
                "rec_shared": {str(r): sorted(u) for r, u in sorted(tbl.rec_shared.items())},
            }
        return {
            "files": files_out,
            "requests_total": self.requests_total,
            "conflicts_total": self.conflicts_total,
            "releases_total": self.releases_total,
            "invariants_ok": self.verify_invariants()["ok"],
        }
