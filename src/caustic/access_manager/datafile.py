"""Fixed-length record data file engine (.DAT) with 128-byte header and 0xFF free-record stack.

Implements exact Digital Research Access Manager Reference Manual (March 1983) data file semantics:
  - Fixed record length RECLEN% >= 4 bytes.
  - First 128 bytes reserved for header/status metadata; first usable 1-based record is
    DRN_0 = INT((128 + RECLEN% - 1) / RECLEN%) + 1 (Reference Manual Fig. 3-2, p. 3-63).
  - GETDFS returns total_records (including reserved header records and deleted slots).
  - GETDFU returns active_records (in-use user records only).
  - RETREC writes 0xFF at byte 0 and the 3-byte next-free pointer at bytes 1..3 (Table 3-30,
    p. 3-81) to maintain an O(1) LIFO deleted-record stack.
  - NEWREC validates byte 0 == 0xFF before reclaiming a deleted slot (raising 69/DE if corrupt).
  - Dirty-open corruption check (70/DF), password verification (119/GG), CRC32C record checksums,
    SHA-384 header seal, and optional physical redo WAL.
"""
from __future__ import annotations

import os
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .constants import (
    AMError,
    AccessManagerUserError,
    DATA_HEADER_BYTES,
    DELETED_RECORD_FLAG,
    MIN_RECLEN,
    compute_first_usable_drn,
)
from .wal_buffer import AccessManagerWAL, crc32c, sha384_bytes

DAT_SIGNATURE: bytes = b"AMDAT11\x00"
DAT_VERSION: int = 1
# 128-byte data file header (bytes 0..127)
_DAT_HDR_STRUCT = struct.Struct("<8sHHIIIIIBBBB32sQI32s16x")
assert _DAT_HDR_STRUCT.size == DATA_HEADER_BYTES


def _hash_password(password: str) -> bytes:
    return sha384_bytes(b"AMDAT-PW:" + password.encode("utf-8"))[:32]


@dataclass
class DataHeader:
    reclen: int
    first_usable_drn: int
    total_records: int
    active_records: int = 0
    free_stack_head: int = 0
    dirty_flag: int = 0
    hardened_flag: int = 1
    pw_flag: int = 0
    pw_hash: bytes = b"\x00" * 32
    wal_lsn: int = 0

    def pack(self) -> bytes:
        prefix = struct.pack(
            "<8sHHIIIIIBBBB32sQ",
            DAT_SIGNATURE,
            DAT_VERSION,
            0,
            self.reclen,
            self.first_usable_drn,
            self.total_records,
            self.active_records,
            self.free_stack_head,
            self.dirty_flag,
            self.hardened_flag,
            self.pw_flag,
            0,
            self.pw_hash,
            self.wal_lsn,
        )
        chk = crc32c(prefix)
        with_crc = prefix + struct.pack("<I", chk)
        seal = sha384_bytes(with_crc)[:32]
        hdr128 = with_crc + seal + (b"\x00" * 16)
        assert len(hdr128) == DATA_HEADER_BYTES
        return hdr128

    @classmethod
    def unpack(cls, raw128: bytes, *, check_integrity: bool = True) -> "DataHeader":
        if len(raw128) < DATA_HEADER_BYTES:
            raise AccessManagerUserError(AMError.CE_DAT_READ_EOF_OR_NO_HDR, "Data file header shorter than 128 bytes")
        hdr = raw128[:DATA_HEADER_BYTES]
        (
            sig,
            version,
            _res0,
            reclen,
            first_usable_drn,
            total_records,
            active_records,
            free_stack_head,
            dirty_flag,
            hardened_flag,
            pw_flag,
            _res1,
            pw_hash,
            wal_lsn,
            stored_crc,
            stored_seal,
        ) = _DAT_HDR_STRUCT.unpack(hdr)
        if sig != DAT_SIGNATURE or version != DAT_VERSION:
            if check_integrity:
                raise AccessManagerUserError(AMError.CE_DAT_READ_EOF_OR_NO_HDR, "Invalid data file header signature")
        if check_integrity and hardened_flag:
            calc_crc = crc32c(hdr[:76])
            calc_seal = sha384_bytes(hdr[:80])[:32]
            if calc_crc != stored_crc or calc_seal != stored_seal:
                raise AccessManagerUserError(
                    AMError.DF_DAT_CORRUPT,
                    "Data file header CRC32C/SHA-384 seal mismatch",
                )
        return cls(
            reclen=reclen,
            first_usable_drn=first_usable_drn,
            total_records=total_records,
            active_records=active_records,
            free_stack_head=free_stack_head,
            dirty_flag=dirty_flag,
            hardened_flag=hardened_flag,
            pw_flag=pw_flag,
            pw_hash=pw_hash,
            wal_lsn=wal_lsn,
        )


def encode_deleted_record_link(next_free: int, reclen: int) -> bytes:
    """Encode Table 3-30 deleted record marker: byte 0 = 0xFF, bytes 1..3 = 24-bit next_free link."""
    buf = bytearray(reclen)
    buf[0] = DELETED_RECORD_FLAG
    buf[1] = next_free & 0xFF
    buf[2] = (next_free >> 8) & 0xFF
    buf[3] = (next_free >> 16) & 0xFF
    if reclen >= 5:
        buf[4] = (next_free >> 24) & 0xFF
    return bytes(buf)


def decode_deleted_record_link(raw: bytes) -> tuple[bool, int]:
    """Check byte 0 == 0xFF and decode the next free DRN link."""
    if len(raw) < MIN_RECLEN or raw[0] != DELETED_RECORD_FLAG:
        return False, 0
    low24 = raw[1] | (raw[2] << 8) | (raw[3] << 16)
    hi8 = raw[4] if len(raw) >= 5 else 0
    return True, low24 | (hi8 << 24)


class DataFile:
    """One open Access Manager fixed-record data file (.DAT)."""

    def __init__(
        self,
        *,
        path: Path,
        file_tag: int,
        reclen: int,
        password: str | None = None,
        allow_corrupt: bool = False,
        hardened: bool = True,
        wal: AccessManagerWAL | None = None,
    ) -> None:
        if reclen < MIN_RECLEN:
            raise AccessManagerUserError(
                AMError.KG_DAT_BAD_PARAM,
                f"RECLEN% must be >= {MIN_RECLEN}, got {reclen}",
            )
        self.path = Path(path)
        self.crc_path = self.path.with_suffix(self.path.suffix + ".crc")
        self.file_tag = int(file_tag)
        self.hardened = bool(hardened)
        self.wal = wal
        self._modified: bool = False
        self._open: bool = False
        self._rec_crcs: dict[int, int] = {}
        self._fh: Any = None

        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            size = self.path.stat().st_size
            if size < DATA_HEADER_BYTES:
                if not allow_corrupt:
                    raise AccessManagerUserError(
                        AMError.CE_DAT_READ_EOF_OR_NO_HDR,
                        f"Data file {self.path.name} has no 128-byte header",
                    )
                self._create_new_file(reclen, password)
            else:
                self._open_existing_file(reclen, password, allow_corrupt=allow_corrupt)
        else:
            self._create_new_file(reclen, password)

    def _create_new_file(self, reclen: int, password: str | None) -> None:
        first_drn = compute_first_usable_drn(reclen)
        self.header = DataHeader(
            reclen=int(reclen),
            first_usable_drn=first_drn,
            total_records=first_drn - 1,
            active_records=0,
            free_stack_head=0,
            dirty_flag=0,
            hardened_flag=1 if self.hardened else 0,
            pw_flag=1 if password else 0,
            pw_hash=_hash_password(password) if password else (b"\x00" * 32),
        )
        self._fh = self.path.open("w+b")
        hdr_bytes = self.header.pack()
        # Pad reserved header region up to start of first_usable_drn
        reserved_end = (first_drn - 1) * int(reclen)
        self._fh.seek(0)
        self._fh.write(hdr_bytes)
        if reserved_end > DATA_HEADER_BYTES:
            self._fh.write(b"\x00" * (reserved_end - DATA_HEADER_BYTES))
        self._fh.flush()
        os.fsync(self._fh.fileno())
        self._rec_crcs = {0: crc32c(hdr_bytes)}
        if self.hardened:
            self._save_crc_sidecar()
        self._open = True

    def _open_existing_file(self, reclen: int, password: str | None, *, allow_corrupt: bool) -> None:
        self._fh = self.path.open("r+b")
        self._fh.seek(0)
        raw0 = self._fh.read(DATA_HEADER_BYTES)
        hdr = DataHeader.unpack(raw0, check_integrity=not allow_corrupt)

        # Replay WAL before checking dirty_flag
        if self.wal is not None and self.wal.enabled and self.wal.wal_path.exists():
            def _apply(ft: int, rec_no: int, payload: bytes) -> None:
                if ft != self.file_tag:
                    return
                if rec_no == 0 and len(payload) == DATA_HEADER_BYTES:
                    self._fh.seek(0)
                    self._fh.write(payload)
                    self._rec_crcs[0] = crc32c(payload)
                elif rec_no >= 1 and len(payload) == reclen:
                    self._fh.seek((rec_no - 1) * reclen)
                    self._fh.write(payload)
                    self._rec_crcs[rec_no] = crc32c(payload)
            rep = self.wal.recover(_apply)
            if rep.replayed_pages > 0:
                self._fh.flush()
                os.fsync(self._fh.fileno())
                self._fh.seek(0)
                raw0 = self._fh.read(DATA_HEADER_BYTES)
                hdr = DataHeader.unpack(raw0, check_integrity=not allow_corrupt)
                if hdr.dirty_flag:
                    hdr.dirty_flag = 0
                    self._write_header_direct(hdr)

        if allow_corrupt:
            # Allow RECREATE to inspect arbitrary raw records using caller's reclen
            first_drn = compute_first_usable_drn(reclen)
            phys_records = self.path.stat().st_size // reclen
            if hdr.reclen != reclen or hdr.first_usable_drn != first_drn:
                hdr.reclen = int(reclen)
                hdr.first_usable_drn = first_drn
            if hdr.total_records < phys_records:
                hdr.total_records = max(phys_records, first_drn - 1)
        else:
            if hdr.dirty_flag != 0:
                self._fh.close()
                raise AccessManagerUserError(
                    AMError.DF_DAT_CORRUPT,
                    f"Data file {self.path.name} was not closed cleanly (dirty_flag=1)",
                )
            if hdr.reclen != reclen:
                self._fh.close()
                raise AccessManagerUserError(
                    AMError.KG_DAT_BAD_PARAM,
                    f"RECLEN% mismatch: file has {hdr.reclen}, caller passed {reclen}",
                )
            if hdr.pw_flag:
                if not password or _hash_password(password) != hdr.pw_hash:
                    self._fh.close()
                    raise AccessManagerUserError(AMError.GG_DAT_BAD_PASSWORD, "Incorrect or missing data password")

        self.header = hdr
        if self.hardened and self.crc_path.exists() and not allow_corrupt:
            self._load_crc_sidecar()
        self._open = True

    @property
    def is_open(self) -> bool:
        return self._open

    @property
    def reclen(self) -> int:
        return self.header.reclen

    @property
    def first_usable_drn(self) -> int:
        return self.header.first_usable_drn

    def _load_crc_sidecar(self) -> None:
        raw = self.crc_path.read_bytes()
        count = len(raw) // 4
        self._rec_crcs = {i: struct.unpack_from("<I", raw, i * 4)[0] for i in range(count)}

    def _save_crc_sidecar(self) -> None:
        if not self.hardened:
            return
        max_rec = max(self._rec_crcs.keys(), default=0)
        buf = bytearray((max_rec + 1) * 4)
        for rno, cval in self._rec_crcs.items():
            struct.pack_into("<I", buf, rno * 4, cval & 0xFFFFFFFF)
        tmp = self.crc_path.with_suffix(self.crc_path.suffix + ".tmp")
        with tmp.open("wb") as fh:
            fh.write(buf)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.crc_path)

    def _write_header_direct(self, hdr: DataHeader | None = None) -> None:
        h = hdr or self.header
        raw0 = h.pack()
        self._fh.seek(0)
        self._fh.write(raw0)
        self._fh.flush()
        os.fsync(self._fh.fileno())
        self._rec_crcs[0] = crc32c(raw0)

    def _mark_mutated(self) -> None:
        if not self._modified:
            self._modified = True
            if self.header.dirty_flag == 0:
                self.header.dirty_flag = 1
                self._write_header_direct()

    def _record_offset(self, drn: int) -> int:
        return (int(drn) - 1) * self.reclen

    def _validate_drn(self, drn: int) -> None:
        if drn <= 0 or drn < self.header.first_usable_drn or drn > self.header.total_records:
            raise AccessManagerUserError(
                AMError.CD_DRN_ZERO_OR_EOF,
                f"DRN {drn} outside [{self.header.first_usable_drn}, {self.header.total_records}]",
            )

    def _read_raw(self, drn: int, *, verify_crc: bool = True) -> bytes:
        off = self._record_offset(drn)
        self._fh.seek(off)
        raw = self._fh.read(self.reclen)
        if len(raw) != self.reclen:
            raise AccessManagerUserError(
                AMError.CE_DAT_READ_EOF_OR_NO_HDR,
                f"Short read at DRN {drn} (offset {off}, got {len(raw)}/{self.reclen}B)",
            )
        if verify_crc and self.hardened and drn in self._rec_crcs:
            if crc32c(raw) != self._rec_crcs[drn]:
                raise AccessManagerUserError(
                    AMError.DF_DAT_CORRUPT,
                    f"CRC32C mismatch on data record {drn} of {self.path.name}",
                )
        return raw

    def _write_raw(self, drn: int, payload: bytes) -> None:
        if len(payload) != self.reclen:
            raise AccessManagerUserError(
                AMError.KG_DAT_BAD_PARAM,
                f"Write buffer length {len(payload)} != RECLEN% {self.reclen}",
            )
        if self.wal is not None and self.wal.enabled:
            self.header.wal_lsn = self.wal.write_batch_atomic([(self.file_tag, drn, payload)], do_fsync=True)
        off = self._record_offset(drn)
        self._fh.seek(off)
        self._fh.write(payload)
        self._rec_crcs[drn] = crc32c(payload)

    # -----------------------------------------------------------------------
    # Public Data Operations: NEWREC, READAT, WRTDAT, RETREC, GETDFS, GETDFU
    # -----------------------------------------------------------------------

    def new_rec(self) -> int:
        self._mark_mutated()
        if self.header.free_stack_head != 0:
            drn = self.header.free_stack_head
            raw = self._read_raw(drn, verify_crc=False)
            ok_ff, next_free = decode_deleted_record_link(raw)
            if not ok_ff:
                raise AccessManagerUserError(
                    AMError.DE_DELETED_REC_NOT_FF,
                    f"Deleted record {drn} first byte is 0x{raw[0]:02X}, expected 0xFF",
                )
            self.header.free_stack_head = next_free
            self.header.active_records += 1
            # Clear deleted marker so slot is active
            self._write_raw(drn, b"\x00" * self.reclen)
            return drn

        self.header.total_records += 1
        drn = self.header.total_records
        self.header.active_records += 1
        self._write_raw(drn, b"\x00" * self.reclen)
        return drn

    def read_dat(self, drn: int, *, verify_crc: bool = True) -> bytes:
        self._validate_drn(drn)
        return self._read_raw(drn, verify_crc=verify_crc)

    def wrt_dat(self, drn: int, payload: bytes | bytearray | memoryview) -> None:
        self._validate_drn(drn)
        raw = bytes(payload)
        if len(raw) < self.reclen:
            raise AccessManagerUserError(
                AMError.KG_DAT_BAD_PARAM,
                f"Write buffer shorter than RECLEN% ({len(raw)} < {self.reclen})",
            )
        self._mark_mutated()
        self._write_raw(drn, raw[: self.reclen])

    def ret_rec(self, drn: int) -> None:
        self._validate_drn(drn)
        self._mark_mutated()
        link_payload = encode_deleted_record_link(self.header.free_stack_head, self.reclen)
        self._write_raw(drn, link_payload)
        self.header.free_stack_head = int(drn)
        if self.header.active_records > 0:
            self.header.active_records -= 1

    def get_dfs(self) -> int:
        return self.header.total_records

    def get_dfu(self) -> int:
        return self.header.active_records

    def rebuild_free_stack_in_place(self, *, beg_rec: int = 0) -> dict[str, int]:
        """Section 5.2 RECREATE in-place data file reconstruction."""
        start_drn = int(beg_rec) if int(beg_rec) > 0 else self.header.first_usable_drn
        phys_size = self.path.stat().st_size
        phys_total = max(phys_size // self.reclen, self.header.first_usable_drn - 1)
        self.header.total_records = phys_total
        self.header.free_stack_head = 0
        active = 0
        deleted = 0
        self._rec_crcs = {}

        for drn in range(start_drn, phys_total + 1):
            raw = self._read_raw(drn, verify_crc=False)
            if raw[0] == DELETED_RECORD_FLAG:
                link = encode_deleted_record_link(self.header.free_stack_head, self.reclen)
                self._fh.seek(self._record_offset(drn))
                self._fh.write(link)
                self._rec_crcs[drn] = crc32c(link)
                self.header.free_stack_head = drn
                deleted += 1
            else:
                self._rec_crcs[drn] = crc32c(raw)
                active += 1

        self.header.active_records = active
        self.header.dirty_flag = 0
        self._fh.flush()
        os.fsync(self._fh.fileno())
        self._write_header_direct()
        if self.hardened:
            self._save_crc_sidecar()
        self._modified = False
        return {
            "start_drn": start_drn,
            "total_records": phys_total,
            "active_records": active,
            "deleted_records": deleted,
            "free_stack_head": self.header.free_stack_head,
        }

    def save(self) -> None:
        if not self._open:
            raise AccessManagerUserError(AMError.DL_DAT_NOT_OPEN, "Data file not open")
        if not self._modified and self.header.dirty_flag == 0:
            return
        self._fh.flush()
        os.fsync(self._fh.fileno())
        self.header.dirty_flag = 0
        self._write_header_direct()
        if self.hardened:
            self._save_crc_sidecar()
        if self.wal is not None and self.wal.enabled:
            self.header.wal_lsn = self.wal.checkpoint_truncate()
            self._write_header_direct()
        self._modified = False

    def close(self) -> None:
        if not self._open:
            raise AccessManagerUserError(AMError.DJ_DAT_INACTIVE, "Data file already closed")
        self.save()
        self._fh.close()
        self._open = False

    def abort_close_dirty(self) -> None:
        """Simulate abrupt crash without flushing header (for dirty-open 70/DF + RECREATE tests)."""
        if self._fh and not self._fh.closed:
            self._fh.close()
        self._open = False

    def erase(self) -> None:
        if not self._open:
            raise AccessManagerUserError(AMError.JO_ERADAT_NOT_OPEN, "Data file not open for ERADAT")
        if self._fh and not self._fh.closed:
            self._fh.close()
        self._open = False
        if not self.path.exists():
            raise AccessManagerUserError(AMError.K_AT_ERADAT_NOT_FOUND, f"Data file missing: {self.path}")
        self.path.unlink()
        if self.crc_path.exists():
            self.crc_path.unlink()

    def inspect(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "reclen": self.header.reclen,
            "first_usable_drn": self.header.first_usable_drn,
            "total_records": self.header.total_records,
            "active_records": self.header.active_records,
            "free_stack_head": self.header.free_stack_head,
            "dirty_flag": self.header.dirty_flag,
            "hardened": bool(self.header.hardened_flag),
            "password_protected": bool(self.header.pw_flag),
            "wal_lsn": self.header.wal_lsn,
        }
