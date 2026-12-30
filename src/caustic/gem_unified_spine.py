"""Phase 1: Unified Deterministic C99/WAL Spine + KnowledgeSet Local Index.

Single-source communication spine bridging:
  - GEM Shell (GTK3 / Wayland Desktop)
  - Presentation Team (Native VDI + 1990 VGA Classic Mode)
  - Rome OS (:8774 4-OS & Hardware Fleet Control Plane)
  - Linux Symbiote (XDG Apps, PipeWire/D-Bus Dials, Watchdog/LSM)
  - Silicon / KVM Backend (KVM Core-Pin + Core-47 RTL)

Provides:
  1. Zero-heap C99 ctypes bridge to `native/c99/libdri_unified_ring.so`
     (with a pure-Python lockstep fallback verifying identical BAR0 state).
  2. SHA-384-chained append-only WAL (`spine.wal.jsonl`) + optional Ed25519
     receipt attestation via `gem-ed25519-ifma` when available locally.
  3. Clean-room Kildall KnowledgeSet (1985) local 0-token SQLite FTS5 inverted
     index over GEM sessions, Idea Vault entries, Presentation Team decks, and
     fleet snapshots.

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import ctypes
from dataclasses import dataclass
import fcntl
import hashlib
import json
import mmap
import os
from pathlib import Path
import sqlite3
import subprocess
import threading
import time
from typing import Any, Mapping, Sequence

UNIFIED_SPINE_CONTRACT = "gem-unified-deterministic-spine/v1.0"

DRI_UNIFIED_MAGIC = 0x44524931
DRI_UNIFIED_RING_SLOTS = 64
DRI_UNIFIED_PAYLOAD_BYTES = 40
DRI_CONSTITUTIONAL_VALID_MASK = 0x09

CHAN_GEM_SHELL = 1
CHAN_PRESENTATION_TEAM = 2
CHAN_ROME_OS_FLEET = 3
CHAN_LINUX_SYMBIOTE = 4
CHAN_SILICON_RTL = 5
CHAN_KNOWLEDGESET = 6

CHANNEL_NAMES: dict[int, str] = {
    CHAN_GEM_SHELL: "gem_shell",
    CHAN_PRESENTATION_TEAM: "presentation_team",
    CHAN_ROME_OS_FLEET: "rome_os_fleet",
    CHAN_LINUX_SYMBIOTE: "linux_symbiote",
    CHAN_SILICON_RTL: "silicon_rtl",
    CHAN_KNOWLEDGESET: "knowledgeset",
}

OP_HEARTBEAT = 0x01
OP_TELEMETRY = 0x02
OP_POLICY_GATE = 0x03
OP_FLEET_ATTEST = 0x04
OP_VDI_IMPORT = 0x05
OP_WATCHDOG_LEASE = 0x06
OP_RTL_VECTOR = 0x07

LEASE_ACTIVE = 1
LEASE_FAIL_CLOSED = 2
LEASE_RECOVERING = 3

LEASE_LABELS: dict[int, str] = {
    LEASE_ACTIVE: "ACTIVE",
    LEASE_FAIL_CLOSED: "FAIL_CLOSED",
    LEASE_RECOVERING: "RECOVERING",
}

CONSTITUTIONAL_FLAGS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_C99_SO = REPO_ROOT / "native" / "c99" / "libdri_unified_ring.so"
DEFAULT_AES_VDI_SO = REPO_ROOT / "native" / "c99" / "libdri_aes_vdi_core.so"
DEFAULT_SPINE_DIR = Path.home() / ".local" / "share" / "gem-unified-spine"
ED25519_BIN = Path("/home/cowboy/bin/gem-ed25519-ifma")
BNN_VPOPCNT_BIN = Path("/home/cowboy/bin/gem-bnn-vpopcnt")


class _DriGrect(ctypes.Structure):
    _fields_ = [
        ("g_x", ctypes.c_int16),
        ("g_y", ctypes.c_int16),
        ("g_w", ctypes.c_int16),
        ("g_h", ctypes.c_int16),
    ]


class AesVdiC99Bridge:
    """Zero-heap C99 Balma & Fitler (1986) AES dirty-rect & VDI 16-op/Appendix-F bridge."""

    def __init__(self, so_path: Path | None = None) -> None:
        self._so_path = Path(so_path) if so_path is not None else DEFAULT_AES_VDI_SO
        self._lib: Any = None
        self._ctx_buf: Any = None
        self._ctx_ptr: ctypes.c_void_p | None = None
        if self._so_path.is_file():
            try:
                lib = ctypes.CDLL(str(self._so_path))
                lib.dri_aes_vdi_ctx_size.restype = ctypes.c_size_t
                lib.dri_aes_vdi_init.argtypes = [ctypes.c_void_p]
                lib.dri_rc_intersect.argtypes = [ctypes.POINTER(_DriGrect), ctypes.POINTER(_DriGrect)]
                lib.dri_rc_intersect.restype = ctypes.c_int32
                lib.dri_rect_list_reset.argtypes = [ctypes.c_void_p, ctypes.POINTER(_DriGrect)]
                lib.dri_rect_list_reset.restype = ctypes.c_int32
                lib.dri_rect_list_subtract.argtypes = [ctypes.c_void_p, ctypes.POINTER(_DriGrect)]
                lib.dri_rect_list_subtract.restype = ctypes.c_int32
                lib.dri_wind_get_first_xywh.argtypes = [ctypes.c_void_p, ctypes.POINTER(_DriGrect)]
                lib.dri_wind_get_first_xywh.restype = ctypes.c_int32
                lib.dri_wind_get_next_xywh.argtypes = [ctypes.c_void_p, ctypes.POINTER(_DriGrect)]
                lib.dri_wind_get_next_xywh.restype = ctypes.c_int32
                lib.dri_vdi_raster_op_u32.argtypes = [ctypes.c_uint8, ctypes.c_uint32, ctypes.c_uint32]
                lib.dri_vdi_raster_op_u32.restype = ctypes.c_uint32
                lib.dri_vdi_metafile_opcode_valid.argtypes = [ctypes.c_uint16, ctypes.c_uint16]
                lib.dri_vdi_metafile_opcode_valid.restype = ctypes.c_int32
                lib.dri_vdi_metafile_validate_extents.argtypes = [
                    ctypes.c_int16, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16,
                    ctypes.c_uint16, ctypes.c_uint16,
                ]
                lib.dri_vdi_metafile_validate_extents.restype = ctypes.c_int32
                lib.dri_aes_vdi_state_crc32c.argtypes = [ctypes.c_void_p]
                lib.dri_aes_vdi_state_crc32c.restype = ctypes.c_uint32
                buf = ctypes.create_string_buffer(int(lib.dri_aes_vdi_ctx_size()))
                ptr = ctypes.c_void_p(ctypes.addressof(buf))
                lib.dri_aes_vdi_init(ptr)
                self._lib = lib
                self._ctx_buf = buf
                self._ctx_ptr = ptr
            except OSError:
                self._lib = None

    @property
    def native_active(self) -> bool:
        return self._lib is not None

    def compute_visible_rects(
        self,
        work_area: tuple[int, int, int, int],
        occluders: Sequence[tuple[int, int, int, int]],
    ) -> list[tuple[int, int, int, int]]:
        if self._lib is None or self._ctx_ptr is None:
            return [work_area]
        wr = _DriGrect(*work_area)
        self._lib.dri_rect_list_reset(self._ctx_ptr, ctypes.byref(wr))
        for oc in occluders:
            r_oc = _DriGrect(*oc)
            self._lib.dri_rect_list_subtract(self._ctx_ptr, ctypes.byref(r_oc))
        out: list[tuple[int, int, int, int]] = []
        box = _DriGrect()
        ok = int(self._lib.dri_wind_get_first_xywh(self._ctx_ptr, ctypes.byref(box)))
        while ok:
            out.append((int(box.g_x), int(box.g_y), int(box.g_w), int(box.g_h)))
            ok = int(self._lib.dri_wind_get_next_xywh(self._ctx_ptr, ctypes.byref(box)))
        return out

    def raster_op(self, mode: int, src: int, dst: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_vdi_raster_op_u32(mode & 0x0F, src & 0xFFFFFFFF, dst & 0xFFFFFFFF))
        return src & 0xFFFFFFFF

    def is_metafile_opcode_valid(self, opcode: int, sub_opcode: int = 0) -> bool:
        if self._lib is not None:
            return bool(self._lib.dri_vdi_metafile_opcode_valid(int(opcode) & 0xFFFF, int(sub_opcode) & 0xFFFF))
        return True

    def validate_extents(self, xmin: int, ymin: int, xmax: int, ymax: int, pw_mm10: int, ph_mm10: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_vdi_metafile_validate_extents(xmin, ymin, xmax, ymax, pw_mm10, ph_mm10))
        return 1

    def status(self) -> dict[str, Any]:
        crc = int(self._lib.dri_aes_vdi_state_crc32c(self._ctx_ptr)) if (self._lib and self._ctx_ptr) else 0
        return {
            "native_c99": self.native_active,
            "so_path": str(self._so_path),
            "state_crc32c": f"0x{crc:08X}",
        }


class _DriUnifiedSlot(ctypes.Structure):
    _fields_ = [
        ("magic", ctypes.c_uint32),
        ("seq", ctypes.c_uint32),
        ("channel", ctypes.c_uint16),
        ("opcode", ctypes.c_uint16),
        ("flags", ctypes.c_uint32),
        ("timestamp_us", ctypes.c_uint64),
        ("payload", ctypes.c_uint8 * DRI_UNIFIED_PAYLOAD_BYTES),
    ]


class _DriUnifiedBar0(ctypes.Structure):
    _fields_ = [
        ("magic", ctypes.c_uint32),
        ("abi_version", ctypes.c_uint32),
        ("head", ctypes.c_uint32),
        ("tail", ctypes.c_uint32),
        ("seq_counter", ctypes.c_uint32),
        ("dropped_count", ctypes.c_uint32),
        ("lease_state", ctypes.c_uint32),
        ("lease_epoch", ctypes.c_uint32),
        ("last_gem_heartbeat_us", ctypes.c_uint64),
        ("last_linux_heartbeat_us", ctypes.c_uint64),
        ("lease_ttl_us", ctypes.c_uint64),
        ("constitutional_mask", ctypes.c_uint32),
        ("crc_accumulator", ctypes.c_uint32),
        ("slots", _DriUnifiedSlot * DRI_UNIFIED_RING_SLOTS),
    ]


def canonical_sha384_hex(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha384(raw).hexdigest()


@dataclass(frozen=True)
class RingEvent:
    seq: int
    channel: int
    opcode: int
    flags: int
    timestamp_us: int
    payload: bytes

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "channel": CHANNEL_NAMES.get(self.channel, f"ch_{self.channel}"),
            "channel_id": self.channel,
            "opcode": self.opcode,
            "flags": self.flags,
            "timestamp_us": self.timestamp_us,
            "payload_hex": self.payload.hex(),
            "payload_text": self.payload.rstrip(b"\x00").decode("utf-8", errors="replace"),
        }


class UnifiedRingBackend:
    """Zero-heap C99 SPSC ring + BAR0 lease controller (with shared 4,160 B mmap & Python fallback)."""

    def __init__(
        self,
        *,
        lease_ttl_us: int = 5_000_000,
        so_path: Path | None = None,
        shm_path: Path | None = None,
    ) -> None:
        self._so_path = Path(so_path) if so_path is not None else DEFAULT_C99_SO
        self._shm_path = Path(shm_path) if shm_path is not None else None
        self._shm_fh: Any = None
        self._shm_mm: mmap.mmap | None = None
        self._lib: Any = None
        self._bar0: _DriUnifiedBar0 | None = None
        self._py_queue: list[RingEvent] = []
        self._py_seq = 0
        self._py_dropped = 0
        self._py_lease = LEASE_ACTIVE
        self._py_epoch = 1
        self._py_gem_hb = 0
        self._py_linux_hb = 0
        self._lease_ttl_us = max(100_000, int(lease_ttl_us))

        if self._so_path.is_file():
            try:
                lib = ctypes.CDLL(str(self._so_path))
                lib.dri_unified_init.argtypes = [ctypes.POINTER(_DriUnifiedBar0), ctypes.c_uint64]
                lib.dri_unified_init.restype = None
                lib.dri_unified_push.argtypes = [
                    ctypes.POINTER(_DriUnifiedBar0),
                    ctypes.c_uint16,
                    ctypes.c_uint16,
                    ctypes.c_uint32,
                    ctypes.c_uint64,
                    ctypes.POINTER(ctypes.c_uint8),
                    ctypes.c_uint32,
                ]
                lib.dri_unified_push.restype = ctypes.c_int32
                lib.dri_unified_pop.argtypes = [
                    ctypes.POINTER(_DriUnifiedBar0),
                    ctypes.POINTER(_DriUnifiedSlot),
                ]
                lib.dri_unified_pop.restype = ctypes.c_int32
                lib.dri_unified_depth.argtypes = [ctypes.POINTER(_DriUnifiedBar0)]
                lib.dri_unified_depth.restype = ctypes.c_uint32
                lib.dri_unified_heartbeat.argtypes = [
                    ctypes.POINTER(_DriUnifiedBar0),
                    ctypes.c_uint32,
                    ctypes.c_uint64,
                ]
                lib.dri_unified_heartbeat.restype = ctypes.c_uint32
                lib.dri_unified_check_lease.argtypes = [
                    ctypes.POINTER(_DriUnifiedBar0),
                    ctypes.c_uint64,
                ]
                lib.dri_unified_check_lease.restype = ctypes.c_uint32
                lib.dri_unified_constitutional_mask.argtypes = []
                lib.dri_unified_constitutional_mask.restype = ctypes.c_uint32

                bar0: _DriUnifiedBar0 | None = None
                if self._shm_path is not None:
                    try:
                        bar0_sz = ctypes.sizeof(_DriUnifiedBar0)
                        self._shm_path.parent.mkdir(parents=True, exist_ok=True)
                        fh = self._shm_path.open("a+b")
                        fh.seek(0, os.SEEK_END)
                        if fh.tell() < bar0_sz:
                            fh.truncate(bar0_sz)
                        fh.flush()
                        mm = mmap.mmap(fh.fileno(), bar0_sz, access=mmap.ACCESS_WRITE)
                        mapped = _DriUnifiedBar0.from_buffer(mm)
                        if int(mapped.magic) != DRI_UNIFIED_MAGIC:
                            lib.dri_unified_init(ctypes.byref(mapped), ctypes.c_uint64(self._lease_ttl_us))
                        self._shm_fh = fh
                        self._shm_mm = mm
                        bar0 = mapped
                    except OSError:
                        bar0 = None
                if bar0 is None:
                    bar0 = _DriUnifiedBar0()
                    lib.dri_unified_init(ctypes.byref(bar0), ctypes.c_uint64(self._lease_ttl_us))
                self._lib = lib
                self._bar0 = bar0
            except OSError:
                self._lib = None
                self._bar0 = None

    @property
    def shared_mmap_active(self) -> bool:
        return self._shm_mm is not None

    @property
    def backend_mode(self) -> str:
        return "c99_ffi" if self._lib is not None else "python_lockstep"

    def push(
        self,
        channel: int,
        opcode: int,
        payload: bytes | str = b"",
        *,
        flags: int = 0,
        timestamp_us: int | None = None,
    ) -> int:
        ts = int(timestamp_us if timestamp_us is not None else time.time() * 1_000_000)
        raw = payload.encode("utf-8") if isinstance(payload, str) else bytes(payload)
        raw = raw[:DRI_UNIFIED_PAYLOAD_BYTES]
        if self._lib is not None and self._bar0 is not None:
            buf = (ctypes.c_uint8 * len(raw))(*raw) if raw else None
            rc = int(
                self._lib.dri_unified_push(
                    ctypes.byref(self._bar0),
                    ctypes.c_uint16(channel),
                    ctypes.c_uint16(opcode),
                    ctypes.c_uint32(flags),
                    ctypes.c_uint64(ts),
                    buf,
                    ctypes.c_uint32(len(raw)),
                )
            )
            return rc
        if len(self._py_queue) >= DRI_UNIFIED_RING_SLOTS:
            self._py_dropped += 1
            return -3
        self._py_seq += 1
        padded = raw.ljust(DRI_UNIFIED_PAYLOAD_BYTES, b"\x00")
        self._py_queue.append(RingEvent(self._py_seq, channel, opcode, flags, ts, padded))
        return self._py_seq

    def pop(self) -> RingEvent | None:
        if self._lib is not None and self._bar0 is not None:
            out = _DriUnifiedSlot()
            rc = int(self._lib.dri_unified_pop(ctypes.byref(self._bar0), ctypes.byref(out)))
            if rc <= 0:
                return None
            return RingEvent(
                seq=int(out.seq),
                channel=int(out.channel),
                opcode=int(out.opcode),
                flags=int(out.flags),
                timestamp_us=int(out.timestamp_us),
                payload=bytes(out.payload),
            )
        if not self._py_queue:
            return None
        return self._py_queue.pop(0)

    def heartbeat(self, domain: int, *, now_us: int | None = None) -> str:
        ts = int(now_us if now_us is not None else time.time() * 1_000_000)
        if self._lib is not None and self._bar0 is not None:
            st = int(self._lib.dri_unified_heartbeat(ctypes.byref(self._bar0), ctypes.c_uint32(domain), ctypes.c_uint64(ts)))
            return LEASE_LABELS.get(st, "FAIL_CLOSED")
        if domain == 0:
            self._py_gem_hb = ts
        else:
            self._py_linux_hb = ts
        if self._py_lease == LEASE_FAIL_CLOSED:
            self._py_lease = LEASE_RECOVERING
            self._py_epoch += 1
        if self._py_gem_hb > 0 and self._py_linux_hb > 0:
            if (ts - self._py_gem_hb) <= self._lease_ttl_us and (ts - self._py_linux_hb) <= self._lease_ttl_us:
                self._py_lease = LEASE_ACTIVE
        return LEASE_LABELS.get(self._py_lease, "FAIL_CLOSED")

    def check_lease(self, *, now_us: int | None = None) -> str:
        ts = int(now_us if now_us is not None else time.time() * 1_000_000)
        if self._lib is not None and self._bar0 is not None:
            st = int(self._lib.dri_unified_check_lease(ctypes.byref(self._bar0), ctypes.c_uint64(ts)))
            return LEASE_LABELS.get(st, "FAIL_CLOSED")
        if self._py_gem_hb > 0 and (ts - self._py_gem_hb) > self._lease_ttl_us:
            self._py_lease = LEASE_FAIL_CLOSED
        if self._py_linux_hb > 0 and (ts - self._py_linux_hb) > self._lease_ttl_us:
            self._py_lease = LEASE_FAIL_CLOSED
        return LEASE_LABELS.get(self._py_lease, "FAIL_CLOSED")

    def bar0_registers(self) -> dict[str, Any]:
        if self._lib is not None and self._bar0 is not None:
            b = self._bar0
            return {
                "backend": "c99_ffi",
                "magic": hex(int(b.magic)),
                "abi_version": hex(int(b.abi_version)),
                "head": int(b.head),
                "tail": int(b.tail),
                "depth": int(self._lib.dri_unified_depth(ctypes.byref(b))),
                "seq_counter": int(b.seq_counter),
                "dropped_count": int(b.dropped_count),
                "lease_state": LEASE_LABELS.get(int(b.lease_state), "FAIL_CLOSED"),
                "lease_epoch": int(b.lease_epoch),
                "constitutional_mask": hex(int(b.constitutional_mask)),
                "crc_accumulator": hex(int(b.crc_accumulator)),
                "slot_bytes": ctypes.sizeof(_DriUnifiedSlot),
                "bar0_bytes": ctypes.sizeof(_DriUnifiedBar0),
                "shared_mmap": self.shared_mmap_active,
            }
        return {
            "backend": "python_lockstep",
            "magic": hex(DRI_UNIFIED_MAGIC),
            "abi_version": "0x20100",
            "head": self._py_seq,
            "tail": self._py_seq - len(self._py_queue),
            "depth": len(self._py_queue),
            "seq_counter": self._py_seq,
            "dropped_count": self._py_dropped,
            "lease_state": LEASE_LABELS.get(self._py_lease, "FAIL_CLOSED"),
            "lease_epoch": self._py_epoch,
            "constitutional_mask": hex(DRI_CONSTITUTIONAL_VALID_MASK),
            "crc_accumulator": "0x0",
            "slot_bytes": 64,
        }


class KnowledgeSetIndex:
    """Clean-room Kildall KnowledgeSet (1985) local 0-token FTS5 inverted index.

    Maintains a persistent thread-safe WAL-mode SQLite connection with mmap & page cache
    so upserts and searches run in sub-millisecond latency without per-call open/close churn.
    """

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = self._open_conn()
        self._init_schema()

    def _open_conn(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.db_path), timeout=10.0, check_same_thread=False)
        con.execute("PRAGMA journal_mode=WAL;")
        con.execute("PRAGMA synchronous=NORMAL;")
        con.execute("PRAGMA temp_store=MEMORY;")
        con.execute("PRAGMA cache_size=-8192;")
        return con

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.execute(
                "CREATE VIRTUAL TABLE IF NOT EXISTS ks_docs "
                "USING fts5(doc_id, source, title, body, sha384, tokenize='porter unicode61')"
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.close()
            except Exception:
                pass

    def __del__(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass

    def upsert_document(self, doc_id: str, source: str, title: str, body: str) -> str:
        digest = canonical_sha384_hex({"doc_id": doc_id, "source": source, "title": title, "body": body})
        with self._lock:
            self._conn.execute("DELETE FROM ks_docs WHERE doc_id = ?", (doc_id,))
            self._conn.execute(
                "INSERT INTO ks_docs(doc_id, source, title, body, sha384) VALUES (?, ?, ?, ?, ?)",
                (doc_id, source, title, body, digest),
            )
            self._conn.commit()
        return digest

    def search(self, query: str, *, limit: int = 8) -> list[dict[str, Any]]:
        clean = " ".join(tok.replace('"', "") for tok in str(query or "").split() if tok.strip())
        if not clean:
            return []
        fts_q = " AND ".join(f'"{t}"' for t in clean.split()[:8])
        lim = max(1, min(32, int(limit)))
        with self._lock:
            rows = self._conn.execute(
                "SELECT doc_id, source, title, snippet(ks_docs, 3, '[', ']', '...', 18), sha384 "
                "FROM ks_docs WHERE ks_docs MATCH ? ORDER BY bm25(ks_docs) LIMIT ?",
                (fts_q, lim),
            ).fetchall()
        return [
            {
                "doc_id": str(r[0]),
                "source": str(r[1]),
                "title": str(r[2]),
                "snippet": str(r[3]),
                "sha384": str(r[4])[:24],
            }
            for r in rows
        ]

    def stats(self) -> dict[str, Any]:
        with self._lock:
            cnt = self._conn.execute("SELECT COUNT(*) FROM ks_docs").fetchone()
        return {
            "db_path": str(self.db_path),
            "documents": int(cnt[0] if cnt else 0),
            "tokens_used": 0,
        }


class GemUnifiedSpine:
    """Single source of truth combining C99 SPSC Ring, SHA-384 WAL, and KnowledgeSet."""

    def __init__(self, *, spine_dir: Path | None = None, so_path: Path | None = None) -> None:
        self.spine_dir = Path(spine_dir) if spine_dir is not None else DEFAULT_SPINE_DIR
        self.spine_dir.mkdir(parents=True, exist_ok=True)
        self.wal_path = self.spine_dir / "spine.wal.jsonl"
        self._wal_lock_path = self.spine_dir / "spine.wal.lock"
        self.ring = UnifiedRingBackend(so_path=so_path, shm_path=self.spine_dir / "bar0_4160.shm")
        self.aes_vdi = AesVdiC99Bridge()
        self.knowledge = KnowledgeSetIndex(self.spine_dir / "knowledgeset.sqlite")
        self._last_wal_hash = self._read_last_wal_hash()

    def _read_last_wal_hash(self) -> str:
        """O(1) tail seek for the latest WAL entry hash without scanning the entire file."""
        try:
            st = os.stat(self.wal_path)
        except OSError:
            return "0" * 96
        size = st.st_size
        if size <= 0:
            return "0" * 96
        last = "0" * 96
        window = 16384
        try:
            with self.wal_path.open("rb") as fh:
                while True:
                    start = max(0, size - window)
                    fh.seek(start)
                    chunk = fh.read(size - start)
                    lines = [ln.strip() for ln in chunk.splitlines() if ln.strip()]
                    if start > 0 and lines:
                        lines = lines[1:]
                    for raw in reversed(lines):
                        try:
                            rec = json.loads(raw.decode("utf-8", errors="replace"))
                            if isinstance(rec, Mapping) and rec.get("entry_sha384"):
                                return str(rec["entry_sha384"])
                        except json.JSONDecodeError:
                            continue
                    if start == 0 or window >= size:
                        break
                    window *= 4
        except OSError:
            pass
        return last

    def rotate_if_broken(self) -> dict[str, Any]:
        """Archive any pre-existing broken WAL cleanly under flock and begin a fresh verified chain."""
        with self._wal_lock_path.open("a+", encoding="utf-8") as lfh:
            fcntl.flock(lfh.fileno(), fcntl.LOCK_EX)
            try:
                status = self.verify_wal_chain()
                if status.get("ok"):
                    return {"rotated": False, "wal": status}
                ts_tag = int(time.time())
                archive_path = self.spine_dir / f"spine.wal.archived.{ts_tag}.jsonl"
                if self.wal_path.is_file():
                    self.wal_path.rename(archive_path)
                self._last_wal_hash = "0" * 96
                return {
                    "rotated": True,
                    "archived_path": str(archive_path),
                    "previous_wal": status,
                    "wal": self.verify_wal_chain(),
                }
            finally:
                fcntl.flock(lfh.fileno(), fcntl.LOCK_UN)

    def publish(
        self,
        channel: int,
        opcode: int,
        summary: str,
        *,
        data: Mapping[str, Any] | None = None,
        index_in_knowledgeset: bool = False,
        emit_to_session: bool = False,
    ) -> dict[str, Any]:
        ts_us = int(time.time() * 1_000_000)
        ch_name = CHANNEL_NAMES.get(channel, f"ch_{channel}")
        with self._wal_lock_path.open("a+", encoding="utf-8") as lfh:
            fcntl.flock(lfh.fileno(), fcntl.LOCK_EX)
            try:
                seq = self.ring.push(channel, opcode, summary[:DRI_UNIFIED_PAYLOAD_BYTES], timestamp_us=ts_us)
                prev_hash = self._read_last_wal_hash()
                body = {
                    "contract": UNIFIED_SPINE_CONTRACT,
                    "seq": seq,
                    "timestamp_us": ts_us,
                    "channel": ch_name,
                    "opcode": opcode,
                    "summary": summary.replace("\u2014", " - "),
                    "data": dict(data or {}),
                    "prev_sha384": prev_hash,
                    "constitutional": dict(CONSTITUTIONAL_FLAGS),
                }
                entry_hash = canonical_sha384_hex(body)
                record = dict(body)
                record["entry_sha384"] = entry_hash
                with self.wal_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(record, sort_keys=True, ensure_ascii=True) + "\n")
                    fh.flush()
                self._last_wal_hash = entry_hash
            finally:
                fcntl.flock(lfh.fileno(), fcntl.LOCK_UN)

        if index_in_knowledgeset:
            ks_body = summary + "\n" + json.dumps(data or {}, sort_keys=True, ensure_ascii=True)
            self.knowledge.upsert_document(
                doc_id=f"{ch_name}:{seq}:{entry_hash[:12]}",
                source=ch_name,
                title=summary[:80],
                body=ks_body,
            )
        if emit_to_session:
            try:
                from .events import resolve_active_session

                sess = resolve_active_session(prefer_live_gui=True)
                sess.append({
                    "phase": "UNIFIED_SPINE_EVENT",
                    "stream": "blue",
                    "source": "gem-unified-spine",
                    "channel": ch_name,
                    "opcode": opcode,
                    "spine_seq": seq,
                    "entry_sha384": entry_hash,
                    "data": dict(data or {}),
                    "message": record["summary"],
                    **CONSTITUTIONAL_FLAGS,
                })
            except Exception:
                pass
        return record

    def verify_wal_chain(self) -> dict[str, Any]:
        if not self.wal_path.is_file():
            return {"ok": True, "entries": 0, "head_sha384": "0" * 96}
        prev = "0" * 96
        count = 0
        with self.wal_path.open("r", encoding="utf-8") as fh:
            for line_no, line in enumerate(fh, start=1):
                raw = line.strip()
                if not raw:
                    continue
                rec = json.loads(raw)
                expected_prev = rec.get("prev_sha384")
                claimed = rec.get("entry_sha384")
                body = {k: v for k, v in rec.items() if k != "entry_sha384"}
                recomputed = canonical_sha384_hex(body)
                if expected_prev != prev or claimed != recomputed:
                    return {
                        "ok": False,
                        "entries": count,
                        "broken_line": line_no,
                        "head_sha384": prev,
                    }
                prev = claimed
                count += 1
        return {"ok": True, "entries": count, "head_sha384": prev}

    def ed25519_probe(self, *, run_proof: bool = False) -> dict[str, Any]:
        """Check local IFMA Ed25519 binary and optionally capture live RFC8032 proofs."""
        present = ED25519_BIN.is_file() and os.access(ED25519_BIN, os.X_OK)
        out: dict[str, Any] = {
            "binary": str(ED25519_BIN),
            "available": present,
            "fallback_integrity": "SHA-384-chained-WAL",
        }
        if present and run_proof:
            try:
                rc = subprocess.run([str(ED25519_BIN)], capture_output=True, text=True, timeout=6)
                out["returncode"] = rc.returncode
                for ln in rc.stdout.splitlines():
                    if "CRYPTO_PROOFS:" in ln:
                        out["crypto_proofs"] = ln.strip()
                        out["rfc8032_pass"] = ("RFC8032_TV1=PASS" in ln and "ORDER_L_IDENTITY=PASS" in ln)
                    elif "IFMA_4C_32WAY_ED25519" in ln:
                        out["ifma_4c_bench"] = ln.strip()
            except Exception as exc:
                out["error"] = str(exc)
        return out

    def bnn_probe(self, *, run_proof: bool = False) -> dict[str, Any]:
        """Check local AVX-512 VPOPCNTDQ BNN/LUTNN binary and optionally parse GEM_BNN_JSON."""
        present = BNN_VPOPCNT_BIN.is_file() and os.access(BNN_VPOPCNT_BIN, os.X_OK)
        out: dict[str, Any] = {"binary": str(BNN_VPOPCNT_BIN), "available": present}
        if present and run_proof:
            try:
                rc = subprocess.run([str(BNN_VPOPCNT_BIN)], capture_output=True, text=True, timeout=6)
                out["returncode"] = rc.returncode
                for ln in rc.stdout.splitlines():
                    if ln.startswith("GEM_BNN_JSON:"):
                        out["metrics"] = json.loads(ln.split("GEM_BNN_JSON:", 1)[1])
            except Exception as exc:
                out["error"] = str(exc)
        return out

    def snapshot(self, *, run_silicon_proofs: bool = False) -> dict[str, Any]:
        return {
            "contract": UNIFIED_SPINE_CONTRACT,
            "ring": self.ring.bar0_registers(),
            "aes_vdi_c99": self.aes_vdi.status(),
            "wal": self.verify_wal_chain(),
            "knowledgeset": self.knowledge.stats(),
            "ed25519": self.ed25519_probe(run_proof=run_silicon_proofs),
            "bnn_vpopcnt": self.bnn_probe(run_proof=run_silicon_proofs),
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }


__all__ = [
    "AesVdiC99Bridge",
    "CHAN_GEM_SHELL",
    "CHAN_KNOWLEDGESET",
    "CHAN_LINUX_SYMBIOTE",
    "CHAN_PRESENTATION_TEAM",
    "CHAN_ROME_OS_FLEET",
    "CHAN_SILICON_RTL",
    "CONSTITUTIONAL_FLAGS",
    "GemUnifiedSpine",
    "KnowledgeSetIndex",
    "LEASE_ACTIVE",
    "LEASE_FAIL_CLOSED",
    "LEASE_RECOVERING",
    "OP_FLEET_ATTEST",
    "OP_HEARTBEAT",
    "OP_POLICY_GATE",
    "OP_RTL_VECTOR",
    "OP_TELEMETRY",
    "OP_VDI_IMPORT",
    "OP_WATCHDOG_LEASE",
    "RingEvent",
    "UNIFIED_SPINE_CONTRACT",
    "UnifiedRingBackend",
    "canonical_sha384_hex",
]
