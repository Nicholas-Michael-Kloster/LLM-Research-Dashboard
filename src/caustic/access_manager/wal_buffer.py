"""Shared LRU node buffer pool, Castagnoli CRC32C, SHA-384 header seals, and physical redo WAL.

Zero-dependency pure-Python durability and caching layer for Pillar 11 (Digital Research
Access Manager):
  - Castagnoli CRC32C (polynomial 0x82F63B78, RFC 3720 verified: crc32c(b"123456789") == 0xE3069283).
  - SHA-384 cryptographic sealing for file headers and WAL chain links.
  - Shared LRU index-node buffer pool (NBUFS% >= 3) with pin guards to prevent active-path eviction.
  - Physical redo Write-Ahead Log (.amwal) with fsync commit barriers, hash-chained frames,
    and idempotent torn-tail recovery.
"""
from __future__ import annotations

import hashlib
import os
import struct
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .constants import AMError, AccessManagerUserError, MIN_BUFFERS

# ---------------------------------------------------------------------------
# Pure-Python Castagnoli CRC32C (reflected polynomial 0x82F63B78)
# ---------------------------------------------------------------------------


def _build_crc32c_table() -> tuple[int, ...]:
    poly = 0x82F63B78
    table: list[int] = []
    for i in range(256):
        crc = i
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ poly
            else:
                crc >>= 1
        table.append(crc & 0xFFFFFFFF)
    return tuple(table)


_CRC32C_TABLE: tuple[int, ...] = _build_crc32c_table()


def crc32c(data: bytes | bytearray | memoryview, init: int = 0) -> int:
    """Compute Castagnoli CRC-32C checksum (standard iSCSI/NVMe/LevelDB polynomial)."""
    crc = (~int(init)) & 0xFFFFFFFF
    tbl = _CRC32C_TABLE
    for b in data:
        crc = tbl[(crc ^ b) & 0xFF] ^ (crc >> 8)
    return (~crc) & 0xFFFFFFFF


def sha384_bytes(data: bytes | bytearray | memoryview) -> bytes:
    """Return raw 48-byte SHA-384 digest."""
    return hashlib.sha384(data).digest()


def sha384_hex(data: bytes | bytearray | memoryview) -> str:
    """Return 96-character lowercase hex SHA-384 digest."""
    return hashlib.sha384(data).hexdigest()


# ---------------------------------------------------------------------------
# Shared LRU Index Node Buffer Pool
# ---------------------------------------------------------------------------


@dataclass
class BufferSlot:
    file_tag: int
    page_no: int
    data: bytearray
    dirty: bool = False
    pin_count: int = 0
    checksum: int = 0


FlushCallback = Callable[[int, int, bytes], None]


class LRUBufferPool:
    """Shared least-recently-used buffer pool across all open Access Manager index files."""

    def __init__(self, capacity: int, page_size: int) -> None:
        if capacity < MIN_BUFFERS:
            raise AccessManagerUserError(
                AMError.MA_BAD_SETUP,
                f"NBUFS% must be >= {MIN_BUFFERS}, got {capacity}",
            )
        if page_size < 128 or (page_size % 128) != 0:
            raise AccessManagerUserError(
                AMError.MA_BAD_SETUP,
                f"Index page size must be a positive multiple of 128 bytes, got {page_size}",
            )
        self.capacity = int(capacity)
        self.page_size = int(page_size)
        self._slots: OrderedDict[tuple[int, int], BufferSlot] = OrderedDict()
        self._flush_callbacks: dict[int, FlushCallback] = {}
        self.hits: int = 0
        self.misses: int = 0
        self.evictions: int = 0
        self.dirty_flushes: int = 0

    def register_flusher(self, file_tag: int, flush_cb: FlushCallback) -> None:
        """Register the authoritative disk flush callback for `file_tag`."""
        self._flush_callbacks[int(file_tag)] = flush_cb

    def unregister_flusher(self, file_tag: int) -> None:
        self._flush_callbacks.pop(int(file_tag), None)

    def __len__(self) -> int:
        return len(self._slots)

    def get(self, file_tag: int, page_no: int) -> BufferSlot | None:
        key = (int(file_tag), int(page_no))
        slot = self._slots.get(key)
        if slot is None:
            self.misses += 1
            return None
        self.hits += 1
        self._slots.move_to_end(key)
        return slot

    def put(
        self,
        file_tag: int,
        page_no: int,
        data: bytes | bytearray,
        *,
        dirty: bool = False,
        flush_cb: FlushCallback | None = None,
    ) -> BufferSlot:
        key = (int(file_tag), int(page_no))
        raw = bytearray(data)
        if len(raw) != self.page_size:
            raise ValueError(f"Page length {len(raw)} != buffer page_size {self.page_size}")

        existing = self._slots.get(key)
        if existing is not None:
            existing.data[:] = raw
            existing.dirty = existing.dirty or dirty
            existing.checksum = crc32c(existing.data)
            self._slots.move_to_end(key)
            return existing

        while len(self._slots) >= self.capacity:
            self._evict_one(flush_cb=flush_cb)

        slot = BufferSlot(
            file_tag=int(file_tag),
            page_no=int(page_no),
            data=raw,
            dirty=dirty,
            pin_count=0,
            checksum=crc32c(raw),
        )
        self._slots[key] = slot
        return slot

    def mark_dirty(self, file_tag: int, page_no: int) -> None:
        key = (int(file_tag), int(page_no))
        slot = self._slots.get(key)
        if slot is not None:
            slot.dirty = True
            slot.checksum = crc32c(slot.data)
            self._slots.move_to_end(key)

    def pin(self, file_tag: int, page_no: int) -> None:
        slot = self._slots.get((int(file_tag), int(page_no)))
        if slot is not None:
            slot.pin_count += 1

    def unpin(self, file_tag: int, page_no: int) -> None:
        slot = self._slots.get((int(file_tag), int(page_no)))
        if slot is not None and slot.pin_count > 0:
            slot.pin_count -= 1

    def _evict_one(self, *, flush_cb: FlushCallback | None = None) -> None:
        victim_key: tuple[int, int] | None = None
        for key, slot in self._slots.items():
            if slot.pin_count == 0:
                victim_key = key
                break
        if victim_key is None:
            # All buffers pinned: fall back to oldest entry rather than deadlocking
            victim_key = next(iter(self._slots))
        victim = self._slots.pop(victim_key)
        self.evictions += 1
        if victim.dirty:
            cb = self._flush_callbacks.get(victim.file_tag) or flush_cb
            if cb is None:
                raise RuntimeError(f"No flush callback registered for dirty victim file_tag={victim.file_tag}")
            cb(victim.file_tag, victim.page_no, bytes(victim.data))
            victim.dirty = False
            self.dirty_flushes += 1

    def flush_file(self, file_tag: int, flush_cb: FlushCallback) -> int:
        """Flush all dirty cached pages belonging to `file_tag` in page order."""
        flushed = 0
        ft = int(file_tag)
        dirty_slots = [s for s in self._slots.values() if s.file_tag == ft and s.dirty]
        dirty_slots.sort(key=lambda s: s.page_no)
        for slot in dirty_slots:
            flush_cb(slot.file_tag, slot.page_no, bytes(slot.data))
            slot.dirty = False
            self.dirty_flushes += 1
            flushed += 1
        return flushed

    def invalidate_file(self, file_tag: int) -> int:
        ft = int(file_tag)
        keys = [k for k in self._slots if k[0] == ft]
        for k in keys:
            del self._slots[k]
        return len(keys)

    def clear(self) -> None:
        self._slots.clear()

    def stats(self) -> dict[str, Any]:
        total = self.hits + self.misses
        return {
            "capacity": self.capacity,
            "page_size": self.page_size,
            "resident": len(self._slots),
            "dirty": sum(1 for s in self._slots.values() if s.dirty),
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": round(self.hits / total, 6) if total else 1.0,
            "evictions": self.evictions,
            "dirty_flushes": self.dirty_flushes,
        }


# ---------------------------------------------------------------------------
# Physical Redo Write-Ahead Log (.amwal)
# ---------------------------------------------------------------------------

WAL_SIGNATURE: bytes = b"AMWL"
WAL_FLAG_PAGE: int = 0x0001
WAL_FLAG_COMMIT: int = 0x0002
WAL_FLAG_CHECKPOINT: int = 0x0004
# Header (52 bytes): sig(4s), lsn(Q), tx_id(Q), file_tag(I), page_no(I), payload_len(I), flags(H), pad(2x), prev_sha384_16(16s)
_WAL_HDR_STRUCT = struct.Struct("<4sQQIIIH2x16s")
_WAL_CRC_STRUCT = struct.Struct("<I")
WAL_GENESIS_LINK: bytes = b"\x00" * 16


@dataclass
class WALFrame:
    lsn: int
    tx_id: int
    file_tag: int
    page_no: int
    flags: int
    prev_link: bytes
    payload: bytes
    frame_link: bytes


@dataclass
class WALRecoveryReport:
    ok: bool = True
    wal_path: str = ""
    frames_read: int = 0
    replayed_txs: int = 0
    replayed_pages: int = 0
    uncommitted_txs_discarded: int = 0
    truncated_bytes: int = 0
    last_valid_lsn: int = 0
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "wal_path": self.wal_path,
            "frames_read": self.frames_read,
            "replayed_txs": self.replayed_txs,
            "replayed_pages": self.replayed_pages,
            "uncommitted_txs_discarded": self.uncommitted_txs_discarded,
            "truncated_bytes": self.truncated_bytes,
            "last_valid_lsn": self.last_valid_lsn,
            "errors": list(self.errors),
        }


class AccessManagerWAL:
    """Hash-chained, CRC32C-verified physical redo Write-Ahead Log with fsync barriers."""

    def __init__(self, wal_path: Path, *, enabled: bool = True) -> None:
        self.wal_path = Path(wal_path)
        self.enabled = bool(enabled)
        self._lsn: int = 0
        self._tx_seq: int = 0
        self._chain_link: bytes = WAL_GENESIS_LINK
        if self.enabled:
            self.wal_path.parent.mkdir(parents=True, exist_ok=True)
            if self.wal_path.exists() and self.wal_path.stat().st_size > 0:
                self._scan_tail_state()

    @property
    def current_lsn(self) -> int:
        return self._lsn

    def _scan_tail_state(self) -> None:
        frames, _, _ = self._parse_frames()
        if frames:
            last = frames[-1]
            self._lsn = last.lsn
            self._tx_seq = max(self._tx_seq, last.tx_id)
            self._chain_link = last.frame_link

    def _encode_frame(
        self,
        *,
        lsn: int,
        tx_id: int,
        file_tag: int,
        page_no: int,
        flags: int,
        payload: bytes,
    ) -> tuple[bytes, bytes]:
        hdr = _WAL_HDR_STRUCT.pack(
            WAL_SIGNATURE,
            int(lsn),
            int(tx_id),
            int(file_tag),
            int(page_no),
            len(payload),
            int(flags),
            self._chain_link,
        )
        body = hdr + payload
        chk = crc32c(body)
        frame_bytes = body + _WAL_CRC_STRUCT.pack(chk)
        next_link = sha384_bytes(frame_bytes)[:16]
        return frame_bytes, next_link

    def _append_raw(self, frame_bytes: bytes, *, do_fsync: bool) -> None:
        with self.wal_path.open("ab") as fh:
            fh.write(frame_bytes)
            fh.flush()
            if do_fsync:
                os.fsync(fh.fileno())

    def begin_tx(self) -> int:
        self._tx_seq += 1
        return self._tx_seq

    def log_page(
        self,
        tx_id: int,
        file_tag: int,
        page_no: int,
        payload: bytes,
        *,
        do_fsync: bool = False,
    ) -> int:
        if not self.enabled:
            return self._lsn
        self._lsn += 1
        frame_bytes, next_link = self._encode_frame(
            lsn=self._lsn,
            tx_id=tx_id,
            file_tag=file_tag,
            page_no=page_no,
            flags=WAL_FLAG_PAGE,
            payload=payload,
        )
        self._append_raw(frame_bytes, do_fsync=do_fsync)
        self._chain_link = next_link
        return self._lsn

    def commit_tx(self, tx_id: int, *, do_fsync: bool = True) -> int:
        if not self.enabled:
            return self._lsn
        self._lsn += 1
        frame_bytes, next_link = self._encode_frame(
            lsn=self._lsn,
            tx_id=tx_id,
            file_tag=0,
            page_no=0,
            flags=WAL_FLAG_COMMIT,
            payload=b"",
        )
        self._append_raw(frame_bytes, do_fsync=do_fsync)
        self._chain_link = next_link
        return self._lsn

    def write_batch_atomic(
        self,
        pages: list[tuple[int, int, bytes]],
        *,
        do_fsync: bool = True,
    ) -> int:
        """Write a multi-page transaction + COMMIT frame in a single buffered append + fsync."""
        if not self.enabled or not pages:
            return self._lsn
        tx_id = self.begin_tx()
        buf = bytearray()
        for file_tag, page_no, payload in pages:
            self._lsn += 1
            fb, next_link = self._encode_frame(
                lsn=self._lsn,
                tx_id=tx_id,
                file_tag=file_tag,
                page_no=page_no,
                flags=WAL_FLAG_PAGE,
                payload=payload,
            )
            buf.extend(fb)
            self._chain_link = next_link
        self._lsn += 1
        cb, next_link = self._encode_frame(
            lsn=self._lsn,
            tx_id=tx_id,
            file_tag=0,
            page_no=0,
            flags=WAL_FLAG_COMMIT,
            payload=b"",
        )
        buf.extend(cb)
        self._chain_link = next_link
        self._append_raw(bytes(buf), do_fsync=do_fsync)
        return self._lsn

    def checkpoint_truncate(self) -> int:
        """Truncate WAL cleanly after primary files are flushed and fsynced."""
        if not self.enabled:
            return self._lsn
        self._lsn += 1
        self._chain_link = WAL_GENESIS_LINK
        fb, next_link = self._encode_frame(
            lsn=self._lsn,
            tx_id=0,
            file_tag=0,
            page_no=0,
            flags=WAL_FLAG_CHECKPOINT,
            payload=b"",
        )
        tmp = self.wal_path.with_suffix(self.wal_path.suffix + ".ckpt.tmp")
        with tmp.open("wb") as fh:
            fh.write(fb)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.wal_path)
        self._chain_link = next_link
        return self._lsn

    def _parse_frames(self) -> tuple[list[WALFrame], int, list[str]]:
        if not self.wal_path.exists():
            return [], 0, []
        raw = self.wal_path.read_bytes()
        n = len(raw)
        pos = 0
        frames: list[WALFrame] = []
        errors: list[str] = []
        expected_link = WAL_GENESIS_LINK
        hdr_size = _WAL_HDR_STRUCT.size
        crc_size = _WAL_CRC_STRUCT.size

        while pos < n:
            if pos + hdr_size + crc_size > n:
                errors.append(f"truncated_header_at_{pos}")
                break
            sig, lsn, tx_id, file_tag, page_no, payload_len, flags, prev_link = _WAL_HDR_STRUCT.unpack_from(raw, pos)
            if sig != WAL_SIGNATURE:
                errors.append(f"bad_signature_at_{pos}")
                break
            end_pos = pos + hdr_size + payload_len + crc_size
            if end_pos > n:
                errors.append(f"truncated_payload_at_{pos}")
                break
            body = raw[pos : pos + hdr_size + payload_len]
            (stored_crc,) = _WAL_CRC_STRUCT.unpack_from(raw, pos + hdr_size + payload_len)
            if crc32c(body) != stored_crc:
                errors.append(f"crc32c_mismatch_at_lsn_{lsn}")
                break
            if prev_link != expected_link:
                errors.append(f"sha384_chain_break_at_lsn_{lsn}")
                break
            frame_bytes = raw[pos:end_pos]
            frame_link = sha384_bytes(frame_bytes)[:16]
            frames.append(
                WALFrame(
                    lsn=lsn,
                    tx_id=tx_id,
                    file_tag=file_tag,
                    page_no=page_no,
                    flags=flags,
                    prev_link=prev_link,
                    payload=raw[pos + hdr_size : pos + hdr_size + payload_len],
                    frame_link=frame_link,
                )
            )
            expected_link = frame_link
            pos = end_pos

        return frames, pos, errors

    def recover(
        self,
        apply_page: Callable[[int, int, bytes], None],
        *,
        truncate_torn_tail: bool = True,
    ) -> WALRecoveryReport:
        """Idempotently replay all committed WAL transactions and truncate any torn tail."""
        report = WALRecoveryReport(wal_path=str(self.wal_path))
        if not self.wal_path.exists():
            return report
        total_bytes = self.wal_path.stat().st_size
        frames, valid_end, errors = self._parse_frames()
        report.frames_read = len(frames)
        report.errors.extend(errors)

        pending: dict[int, list[WALFrame]] = {}
        for fr in frames:
            report.last_valid_lsn = max(report.last_valid_lsn, fr.lsn)
            if fr.flags == WAL_FLAG_PAGE:
                pending.setdefault(fr.tx_id, []).append(fr)
            elif fr.flags == WAL_FLAG_COMMIT:
                tx_pages = pending.pop(fr.tx_id, [])
                for pfr in tx_pages:
                    apply_page(pfr.file_tag, pfr.page_no, pfr.payload)
                    report.replayed_pages += 1
                report.replayed_txs += 1
            elif fr.flags == WAL_FLAG_CHECKPOINT:
                pending.clear()

        report.uncommitted_txs_discarded = len(pending)
        if valid_end < total_bytes:
            report.truncated_bytes = total_bytes - valid_end
            if truncate_torn_tail:
                with self.wal_path.open("r+b") as fh:
                    fh.truncate(valid_end)
                    fh.flush()
                    os.fsync(fh.fileno())

        if frames:
            self._lsn = frames[-1].lsn
            self._tx_seq = max(self._tx_seq, frames[-1].tx_id)
            self._chain_link = frames[-1].frame_link
        return report
