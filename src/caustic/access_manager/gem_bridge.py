"""GEM Session Ledger, Zoe Verifier, RTMKernel (MP/M II), and FlexOS Driver bridges for Pillar 11.

Provides:
  1. `SessionAccessManagerStore`: drop-in deterministic B+ tree and fixed-record storage engine
     matching `SessionSQLiteStore`'s interface (`insert_events`, `get_event`, `query_window`,
     `max_seq`, `count_events`, `sync_from_jsonl`, bookmarks, `integrity_check`, and rotating
     backups) with zero SQLite dependency and auto-generated `am_recreate.prm`.
  2. `verify_sqlite_access_manager_parity`: lockstep parity checker against `SessionSQLiteStore`.
  3. `AccessManagerKernelService`: mounts `AM80.PRL` + `AM80x.RSP` queues (`AM80_IN`, `AM80_OUT_*`,
     `MX_AM80_LOCK`) onto `ccpm_kernel.RTMKernel` under strict `LockLevel` hierarchy.
  4. `build_access_manager_driver`: mounts `am0:` onto Pillar 10 `flexos_drivers.DriverManager`
     with all 10 uniform `DriverHeader` verbs (`init`..`special`).
  5. `inspect_access_manager_path` and `run_access_manager_selftest` for CLI/diagnostics.
"""
from __future__ import annotations

import json
import os
import shutil
import struct
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from .btree import BTreeIndexFile, IndexHeader
from .constants import (
    ACCESS_MANAGER_CONTRACT,
    AMError,
    DELETED_RECORD_FLAG,
    DLockCode,
    KeyType,
    LokCod,
    RSP_QUEUE_BYTES,
    constitutional_metadata,
)
from .datafile import DataFile, DataHeader
from .engine import AccessManager, AccessManagerServer, CANONICAL_37_FUNCTIONS
from .keys import (
    KeyBuffer,
    decode_signed_int_key,
    encode_signed_int_key,
    encode_unsigned_int_key,
)
from .recreate import (
    DataFileSpec,
    IndexFileSpec,
    KeyPartSpec,
    RecreateEngine,
    RecreateSpec,
    format_recreate_param_text,
)
from .wal_buffer import AccessManagerWAL, WAL_SIGNATURE

# Fixed 192-byte event directory record in AM_EV.DAT:
#   [0]       delete_flag (0x00 active, 0xFF deleted)
#   [1]       payload_src (0 = events.jsonl, 1 = am_payloads.jsonl)
#   [2..9]    seq (uint64 LE; bytes 2..5 hold uint32/int32 seq for 4B keypart at 1-based byte 3)
#   [10..17]  payload_offset (uint64 LE)
#   [18..21]  payload_len (uint32 LE)
#   [22..29]  turn_id (int64 LE)
#   [30..61]  phase (32B ASCII space-padded)
#   [62..93]  model (32B ASCII space-padded)
#   [94..125] status (32B ASCII space-padded)
#   [126..157] metrics (32B ASCII space-padded)
#   [158..189] event_sha384 prefix (32B ASCII)
#   [190..191] reserved (2B)
EV_RECLEN: int = 192
_EV_REC_STRUCT = struct.Struct("<BBQQIq32s32s32s32s32s2x")
assert _EV_REC_STRUCT.size == EV_RECLEN

# Fixed 192-byte bookmark record in AM_BM.DAT:
#   [0]       delete_flag
#   [1..8]    seq (uint64 LE)
#   [9..36]   created_ts (28B ASCII)
#   [37..191] note (155B UTF-8 space-padded)
BM_RECLEN: int = 192
_BM_REC_STRUCT = struct.Struct("<BQ28s155s")
assert _BM_REC_STRUCT.size == BM_RECLEN

_TURN_BIAS: int = 1 << 31


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _pad_ascii(text: str, width: int) -> bytes:
    raw = str(text or "").encode("utf-8", errors="replace")[:width]
    return raw.ljust(width, b" ")


def _pack_turn_seq_key(turn_id: int, seq: int) -> bytes:
    biased_turn = max(0, min((1 << 32) - 1, int(turn_id) + _TURN_BIAS))
    return encode_unsigned_int_key(biased_turn, 4) + encode_unsigned_int_key(int(seq) & 0xFFFFFFFF, 4)


class SessionAccessManagerStore:
    """Thread-safe pure-Python Access Manager B+ tree session store matching `SessionSQLiteStore`."""

    def __init__(self, store_dir: Path, events_path: Path | None = None, *, hardened: bool = True) -> None:
        from ..storage import _coerce_turn_id, _extract_index_fields

        self._coerce_turn_id = _coerce_turn_id
        self._extract_index_fields = _extract_index_fields
        self.store_dir = Path(store_dir)
        self.store_dir.mkdir(parents=True, exist_ok=True)
        self.events_path = Path(events_path) if events_path is not None else (self.store_dir.parent / "events.jsonl")
        self.payloads_path = self.store_dir / "am_payloads.jsonl"
        self.recreate_prm_path = self.store_dir / "am_recreate.prm"
        self._lock = threading.RLock()
        self._closed = False

        self.am = AccessManager(self.store_dir, hardened=hardened, wal_enabled=True)
        self.am.intusr(0, 1, 0)
        rc = self.am.setup(12, 4, 4, 2)
        if rc != 0:
            raise RuntimeError(f"SessionAccessManagerStore SETUP failed: {rc}")

        self._f_ev = self.am.opndat(0, 0, "AM_EV.DAT", EV_RECLEN)
        self._f_bm = self.am.opndat(1, 0, "AM_BM.DAT", BM_RECLEN)
        self._k_seq = self.am.opnidx(0, "AM_SEQ.IDX", 4, KeyType.SIGNED_INT, 0)
        self._k_phase = self.am.opnidx(1, "AM_PHASE.IDX", 34, KeyType.ALPHANUMERIC, 1)
        self._k_turn = self.am.opnidx(2, "AM_TURN.IDX", 8, KeyType.ALPHANUMERIC, 0)
        self._k_bm = self.am.opnidx(3, "AM_BM.IDX", 4, KeyType.SIGNED_INT, 0)

        self._write_recreate_param_file()

    def _write_recreate_param_file(self) -> None:
        spec = RecreateSpec(
            nnsec=4,
            data_files=[
                DataFileSpec(
                    filname="AM_EV.DAT",
                    reclen=EV_RECLEN,
                    beg_rec=0,
                    indexes=[
                        IndexFileSpec(
                            idxname="AM_SEQ.IDX",
                            keylen=4,
                            keytyp=int(KeyType.SIGNED_INT),
                            dupkey=0,
                            blank_key_to_null=False,
                            key_parts=[KeyPartSpec(beg_byte=3, length=4)],
                        ),
                        IndexFileSpec(
                            idxname="AM_PHASE.IDX",
                            keylen=34,
                            keytyp=int(KeyType.ALPHANUMERIC),
                            dupkey=1,
                            blank_key_to_null=True,
                            key_parts=[KeyPartSpec(beg_byte=31, length=32)],
                        ),
                    ],
                ),
                DataFileSpec(
                    filname="AM_BM.DAT",
                    reclen=BM_RECLEN,
                    beg_rec=0,
                    indexes=[
                        IndexFileSpec(
                            idxname="AM_BM.IDX",
                            keylen=4,
                            keytyp=int(KeyType.SIGNED_INT),
                            dupkey=0,
                            blank_key_to_null=False,
                            key_parts=[KeyPartSpec(beg_byte=2, length=4)],
                        )
                    ],
                ),
            ],
        )
        self.recreate_prm_path.write_text(format_recreate_param_text(spec), encoding="utf-8")

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self.am.close_all()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass

    def _flush_all(self) -> None:
        self.am.savdat(self._f_ev)
        self.am.savdat(self._f_bm)
        self.am.savidx(self._k_seq)
        self.am.savidx(self._k_phase)
        self.am.savidx(self._k_turn)
        self.am.savidx(self._k_bm)

    def _append_sidecar_payload(self, ev: Mapping[str, Any]) -> tuple[int, int]:
        line = (json.dumps(ev, ensure_ascii=True, sort_keys=True, default=str) + "\n").encode("utf-8")
        with self.payloads_path.open("ab") as fh:
            offset = fh.tell()
            fh.write(line)
            fh.flush()
        return offset, len(line)

    def _read_ev_record(self, drn32: int) -> tuple[int, int, int, int, int, str, str, str, str, str] | None:
        raw = self.am.read_record_bytes(self._f_ev, drn32)
        if raw is None or raw[0] == DELETED_RECORD_FLAG:
            return None
        _df, src, seq, off, length, turn_id, phase_b, model_b, status_b, metrics_b, sha_b = _EV_REC_STRUCT.unpack(raw)
        return (
            src,
            seq,
            off,
            length,
            turn_id,
            phase_b.decode("utf-8", errors="replace").strip(),
            model_b.decode("utf-8", errors="replace").strip(),
            status_b.decode("utf-8", errors="replace").strip(),
            metrics_b.decode("utf-8", errors="replace").strip(),
            sha_b.decode("ascii", errors="replace").strip(),
        )

    def _load_payload_from_dir_record(self, src: int, off: int, length: int) -> dict[str, Any] | None:
        target_path = self.events_path if src == 0 else self.payloads_path
        if not target_path.exists():
            return None
        with target_path.open("rb") as fh:
            fh.seek(off)
            chunk = fh.read(length)
        if not chunk:
            return None
        return json.loads(chunk.decode("utf-8"))

    def _index_one(
        self,
        ev: Mapping[str, Any],
        *,
        payload_src: int,
        payload_offset: int,
        payload_len: int,
        default_turn_id: int = 0,
    ) -> bool:
        seq = int(ev.get("seq", 0))
        if seq <= 0:
            return False
        seq_key = encode_signed_int_key(seq, 4)
        existing_lo = self.am.getkey(self._k_seq, self._f_ev, 0, seq_key)
        if self.am.drn32(existing_lo) != 0:
            return False  # INSERT OR IGNORE parity

        model, metrics, status = self._extract_index_fields(ev)
        phase = str(ev.get("phase", ""))
        turn_id = self._coerce_turn_id(ev.get("turn_id"), default=default_turn_id)
        sha_prefix = str(ev.get("event_sha384", ""))[:32]

        drn_lo = self.am.newrec(self._f_ev, 0)
        drn32 = self.am.drn32(drn_lo)
        packed = _EV_REC_STRUCT.pack(
            0x00,
            payload_src,
            seq,
            payload_offset,
            payload_len,
            turn_id,
            _pad_ascii(phase, 32),
            _pad_ascii(model, 32),
            _pad_ascii(status, 32),
            _pad_ascii(metrics, 32),
            _pad_ascii(sha_prefix, 32),
        )
        self.am.write_record_bytes(self._f_ev, drn32, packed)
        hi, lo = (drn32 >> 16) & 0xFFFF, drn32 & 0xFFFF

        self.am.setdat(hi)
        self.am.addkey(self._k_seq, self._f_ev, 0, seq_key, lo)
        if phase:
            self.am.setdat(hi)
            self.am.addkey(self._k_phase, self._f_ev, 0, _pad_ascii(phase, 32), lo)
        self.am.setdat(hi)
        self.am.addkey(self._k_turn, self._f_ev, 0, _pack_turn_seq_key(turn_id, seq), lo)
        return True

    def insert_events(self, events: Sequence[Mapping[str, Any]], *, default_turn_id: int = 0) -> int:
        if not events:
            return 0
        with self._lock:
            inserted = 0
            for ev in events:
                seq = int(ev.get("seq", 0))
                if seq <= 0:
                    continue
                off, ln = self._append_sidecar_payload(ev)
                if self._index_one(
                    ev,
                    payload_src=1,
                    payload_offset=off,
                    payload_len=ln,
                    default_turn_id=default_turn_id,
                ):
                    inserted += 1
            if inserted:
                self._flush_all()
            return inserted

    def sync_from_jsonl(self, events_path: Path) -> int:
        path = Path(events_path)
        if not path.exists():
            return 0
        with self._lock:
            self.events_path = path
            have = self.max_seq()
            inserted = 0
            with path.open("rb") as fh:
                while True:
                    offset = fh.tell()
                    raw = fh.readline()
                    if not raw:
                        break
                    stripped = raw.strip()
                    if not stripped:
                        continue
                    try:
                        ev = json.loads(stripped.decode("utf-8"))
                    except Exception:
                        continue
                    if int(ev.get("seq", 0)) > have:
                        if self._index_one(
                            ev,
                            payload_src=0,
                            payload_offset=offset,
                            payload_len=len(raw),
                        ):
                            inserted += 1
            if inserted:
                self._flush_all()
            return inserted

    def max_seq(self) -> int:
        with self._lock:
            kb = KeyBuffer(4)
            lo = self.am.laskey(self._k_seq, self._f_ev, 0, kb)
            if self.am.drn32(lo) == 0:
                return 0
            return decode_signed_int_key(kb.as_bytes(4))

    def count_events(self, phases: Sequence[str] | None = None) -> int:
        with self._lock:
            if not phases:
                lo = self.am.nokeys(self._k_seq)
                return self.am.drn32(lo)
            wanted = set(str(p) for p in phases)
            total = 0
            kb = KeyBuffer(34)
            for ph in wanted:
                prefix = _pad_ascii(ph, 32)
                probe = prefix + b"\x00\x00"
                lo = self.am.serkey(self._k_phase, self._f_ev, 0, probe, kb)
                drn32 = self.am.drn32(lo)
                while drn32 != 0 and kb.as_bytes(32) == prefix:
                    total += 1
                    lo = self.am.nxtkey(self._k_phase, self._f_ev, 0, kb)
                    drn32 = self.am.drn32(lo)
            return total

    def get_event(self, seq: int) -> dict[str, Any] | None:
        with self._lock:
            key = encode_signed_int_key(int(seq), 4)
            lo = self.am.getkey(self._k_seq, self._f_ev, 0, key)
            drn32 = self.am.drn32(lo)
            if drn32 == 0:
                return None
            rec = self._read_ev_record(drn32)
            if rec is None:
                return None
            src, _seq, off, length, *_ = rec
            return self._load_payload_from_dir_record(src, off, length)

    def query_window(
        self,
        *,
        phases: Sequence[str] | None = None,
        search: str = "",
        limit: int = 2000,
        offset: int = 0,
        pinned_only: bool = False,
        newest_first: bool = False,
    ) -> tuple[list[dict[str, Any]], int]:
        with self._lock:
            wanted_phases = set(str(p) for p in phases) if phases else None
            pinned_set = self.bookmark_seqs() if pinned_only else None
            q = (search or "").strip().lower()

            matched_drns: list[int] = []
            kb = KeyBuffer(4)
            if newest_first:
                lo = self.am.laskey(self._k_seq, self._f_ev, 0, kb)
            else:
                lo = self.am.frskey(self._k_seq, self._f_ev, 0, kb)
            drn32 = self.am.drn32(lo)

            while drn32 != 0:
                rec = self._read_ev_record(drn32)
                if rec is not None:
                    src, seq, poff, plen, _tid, ph, model, status, metrics, _sha = rec
                    ok = True
                    if wanted_phases is not None and ph not in wanted_phases:
                        ok = False
                    if ok and pinned_set is not None and seq not in pinned_set:
                        ok = False
                    if ok and q:
                        hay = f"{ph} {model} {metrics} {status}".lower()
                        if q not in hay:
                            ok = False
                    if ok:
                        matched_drns.append(drn32)
                lo = self.am.prvkey(self._k_seq, self._f_ev, 0, kb) if newest_first else self.am.nxtkey(self._k_seq, self._f_ev, 0, kb)
                drn32 = self.am.drn32(lo)

            total = len(matched_drns)
            window_drns = matched_drns[int(offset) : int(offset) + int(limit)]
            results: list[dict[str, Any]] = []
            for d in window_drns:
                rec = self._read_ev_record(d)
                if rec is not None:
                    ev = self._load_payload_from_dir_record(rec[0], rec[2], rec[3])
                    if ev is not None:
                        results.append(ev)
            return results, total

    # --------------------------------------------------------------- bookmarks
    def toggle_bookmark(self, seq: int, note: str = "") -> bool:
        with self._lock:
            s = int(seq)
            key = encode_signed_int_key(s, 4)
            lo = self.am.getkey(self._k_bm, self._f_bm, 0, key)
            drn32 = self.am.drn32(lo)
            if drn32 != 0:
                hi, lo16 = (drn32 >> 16) & 0xFFFF, drn32 & 0xFFFF
                self.am.setdat(hi)
                self.am.delkey(self._k_bm, self._f_bm, 0, key, lo16)
                self.am.setdat(hi)
                self.am.retrec(self._f_bm, 0, lo16)
                self._flush_all()
                return False

            new_lo = self.am.newrec(self._f_bm, 0)
            new_drn32 = self.am.drn32(new_lo)
            packed = _BM_REC_STRUCT.pack(
                0x00,
                s,
                _pad_ascii(_utc_now(), 28),
                _pad_ascii(str(note), 155),
            )
            self.am.write_record_bytes(self._f_bm, new_drn32, packed)
            hi, lo16 = (new_drn32 >> 16) & 0xFFFF, new_drn32 & 0xFFFF
            self.am.setdat(hi)
            self.am.addkey(self._k_bm, self._f_bm, 0, key, lo16)
            self._flush_all()
            return True

    def is_bookmarked(self, seq: int) -> bool:
        with self._lock:
            key = encode_signed_int_key(int(seq), 4)
            lo = self.am.getkey(self._k_bm, self._f_bm, 0, key)
            return self.am.drn32(lo) != 0

    def bookmark_seqs(self) -> set[int]:
        with self._lock:
            out: set[int] = set()
            kb = KeyBuffer(4)
            lo = self.am.frskey(self._k_bm, self._f_bm, 0, kb)
            while self.am.drn32(lo) != 0:
                out.add(decode_signed_int_key(kb.as_bytes(4)))
                lo = self.am.nxtkey(self._k_bm, self._f_bm, 0, kb)
            return out

    def list_bookmarks(self) -> list[dict[str, Any]]:
        with self._lock:
            out: list[dict[str, Any]] = []
            kb = KeyBuffer(4)
            lo = self.am.frskey(self._k_bm, self._f_bm, 0, kb)
            drn32 = self.am.drn32(lo)
            while drn32 != 0:
                raw = self.am.read_record_bytes(self._f_bm, drn32)
                if raw is not None and raw[0] != DELETED_RECORD_FLAG:
                    _df, seq, ts_b, note_b = _BM_REC_STRUCT.unpack(raw)
                    phase, model, status = "", "", ""
                    ev_lo = self.am.getkey(self._k_seq, self._f_ev, 0, encode_signed_int_key(seq, 4))
                    ev_drn = self.am.drn32(ev_lo)
                    if ev_drn != 0:
                        ev_rec = self._read_ev_record(ev_drn)
                        if ev_rec is not None:
                            phase, model, status = ev_rec[5], ev_rec[6], ev_rec[7]
                    out.append(
                        {
                            "seq": int(seq),
                            "note": note_b.decode("utf-8", errors="replace").strip(),
                            "created_ts": ts_b.decode("ascii", errors="replace").strip(),
                            "phase": phase,
                            "model": model,
                            "status": status,
                        }
                    )
                lo = self.am.nxtkey(self._k_bm, self._f_bm, 0, kb)
                drn32 = self.am.drn32(lo)
            return out

    # ------------------------------------------------------- integrity & backup
    def integrity_check(self) -> bool:
        with self._lock:
            for kid in (self._k_seq, self._k_phase, self._k_turn, self._k_bm):
                idx = self.am.get_index_handle(kid)
                if idx is None or not idx.verify_invariants()["ok"]:
                    return False
            return True

    def checkpoint_and_rotate_backup(self, max_backups: int = 3) -> dict[str, Any]:
        max_b = max(1, int(max_backups))
        with self._lock:
            self._flush_all()
            ok = self.integrity_check()
            if not ok:
                return {"ok": False, "backup_path": None, "error": "B+ tree invariant failure"}
            for idx in range(max_b, 1, -1):
                src = self.store_dir.with_name(f"{self.store_dir.name}.bak{idx - 1}")
                dst = self.store_dir.with_name(f"{self.store_dir.name}.bak{idx}")
                if dst.exists():
                    shutil.rmtree(dst)
                if src.exists():
                    os.replace(src, dst)
            bak1 = self.store_dir.with_name(f"{self.store_dir.name}.bak1")
            tmp_bak = self.store_dir.with_name(f"{self.store_dir.name}.bak.tmp")
            if tmp_bak.exists():
                shutil.rmtree(tmp_bak)
            shutil.copytree(self.store_dir, tmp_bak)
            if bak1.exists():
                shutil.rmtree(bak1)
            os.replace(tmp_bak, bak1)
            return {"ok": True, "backup_path": str(bak1), "max_backups": max_b}

    def telemetry(self) -> dict[str, Any]:
        with self._lock:
            idx_seq = self.am.get_index_handle(self._k_seq)
            inv = idx_seq.verify_invariants() if idx_seq is not None else {"ok": False, "height": 0, "num_nodes": 0}
            base = self.am.telemetry()
            return {
                "backend": "access_manager",
                "contract": ACCESS_MANAGER_CONTRACT,
                "store_dir": str(self.store_dir),
                "total_keys": self.count_events(),
                "max_seq": self.max_seq(),
                "bookmarks_count": len(self.bookmark_seqs()),
                "b_tree_height": inv.get("height", 0),
                "b_tree_nodes": inv.get("num_nodes", 0),
                "lru_hit_rate": base["buffer_pool"]["hit_rate"],
                "wal_lsn": base["wal_lsn"],
                "integrity_ok": self.integrity_check(),
                "constitutional": constitutional_metadata(),
            }


def verify_sqlite_access_manager_parity(sqlite_store: Any, am_store: SessionAccessManagerStore) -> dict[str, Any]:
    """Verify exact lockstep query and bookmark parity between SQLite and Access Manager stores."""
    mismatches: list[str] = []
    sq_max = sqlite_store.max_seq()
    am_max = am_store.max_seq()
    if sq_max != am_max:
        mismatches.append(f"max_seq:{sq_max}!={am_max}")

    sq_cnt = sqlite_store.count_events()
    am_cnt = am_store.count_events()
    if sq_cnt != am_cnt:
        mismatches.append(f"count_events:{sq_cnt}!={am_cnt}")

    for newest in (False, True):
        sq_rows, sq_tot = sqlite_store.query_window(limit=5000, newest_first=newest)
        am_rows, am_tot = am_store.query_window(limit=5000, newest_first=newest)
        if sq_tot != am_tot:
            mismatches.append(f"query_total_newest={newest}:{sq_tot}!={am_tot}")
        elif [r.get("seq") for r in sq_rows] != [r.get("seq") for r in am_rows]:
            mismatches.append(f"query_order_newest={newest}")

    if sqlite_store.bookmark_seqs() != am_store.bookmark_seqs():
        mismatches.append("bookmark_seqs_mismatch")

    checked_seqs = 0
    for seq in range(1, min(sq_max, 500) + 1):
        ev_sq = sqlite_store.get_event(seq)
        ev_am = am_store.get_event(seq)
        if (ev_sq or {}).get("event_sha384") != (ev_am or {}).get("event_sha384"):
            mismatches.append(f"get_event_seq_{seq}")
        checked_seqs += 1

    return {
        "ok": len(mismatches) == 0 and am_store.integrity_check(),
        "mismatches": mismatches,
        "events_checked": checked_seqs,
        "total_events": am_cnt,
        "am_integrity_ok": am_store.integrity_check(),
        "constitutional": constitutional_metadata(),
    }


# ---------------------------------------------------------------------------
# Pillar 11 RTMKernel (MP/M II AM80.PRL / AM80x.RSP) & FlexOS Driver Bridges
# ---------------------------------------------------------------------------


class AccessManagerKernelService:
    """Mounts AM80.PRL background process and AM80x.RSP queues onto ccpm_kernel.RTMKernel."""

    def __init__(
        self,
        kernel: Any,
        server: AccessManagerServer,
        *,
        rsp_users: int = 4,
    ) -> None:
        from ..ccpm_kernel import LockLevel, PRIO_SYSTEM_HIGH

        self.kernel = kernel
        self.server = server
        self.rsp_users = int(rsp_users)
        self._lock_level_cli = LockLevel.CLI

        self.proc = kernel.spawn_process("AM80.PRL", priority=PRIO_SYSTEM_HIGH, console=0)
        self.input_queue = kernel.create_queue("AM80_IN", max_msgs=max(8, self.rsp_users * 2), msg_len=64, is_mx=False)
        self.mx_lock_queue = kernel.create_queue("MX_AM80_LOCK", max_msgs=1, msg_len=0, is_mx=True)
        self.output_queues: dict[int, Any] = {}
        for u in range(self.rsp_users):
            qname = f"AM80_OUT_{u}"
            self.output_queues[u] = kernel.create_queue(qname, max_msgs=4, msg_len=64, is_mx=False)

    def dispatch_queued_op(self, caller_pid: int, user_slot: int, op_name: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Route a multiuser Access Manager request through RTMKernel under strict CLI(1) -> QUEUE(2) order."""
        with self.kernel.lock_guard.scope(self._lock_level_cli):
            mx = self.kernel.acquire_mx("MX_AM80_LOCK", caller_pid, conditional=True)
            if not mx.get("ok"):
                return {"ok": False, "error": "MX_AM80_LOCK_CONTENDED", "detail": mx}
            try:
                self.kernel.queue_write("AM80_IN", caller_pid, {"user": user_slot, "op": op_name, "payload": dict(payload)}, conditional=True)
                req = self.kernel.queue_read("AM80_IN", self.proc.pid, conditional=True)
                resp = {
                    "ok": True,
                    "op": op_name,
                    "user_slot": user_slot,
                    "dequeued": bool(req.get("ok")),
                    "server_running": self.server._core.running,
                    "wal_lsn": self.server._core.wal.current_lsn,
                    "locks_ok": self.server.verify_lock_invariants()["ok"],
                }
                qout = f"AM80_OUT_{user_slot % self.rsp_users}"
                self.kernel.queue_write(qout, self.proc.pid, resp, conditional=True)
                out_msg = self.kernel.queue_read(qout, caller_pid, conditional=True)
                return dict(out_msg.get("msg") or resp)
            finally:
                self.kernel.release_mx("MX_AM80_LOCK", caller_pid)

    def snapshot(self) -> dict[str, Any]:
        return {
            "server_pid": self.proc.pid,
            "server_name": self.proc.name,
            "rsp_module": f"AM80{self.rsp_users}.RSP",
            "rsp_queue_bytes": RSP_QUEUE_BYTES.get(self.rsp_users, self.rsp_users * 256),
            "queues": ["AM80_IN", "MX_AM80_LOCK", *sorted(f"AM80_OUT_{u}" for u in self.output_queues)],
            "telemetry": self.server.telemetry(),
        }


def build_access_manager_driver(server: AccessManagerServer, *, name: str = "am0:") -> Any:
    """Create a Pillar 10 FlexOS DriverHeader (`DH`) with all 10 uniform verbs for `DriverManager`."""
    from ..flexos_drivers import A_NODESCT, DHF_DSYNC, DriverHeader, DriverRequestBlock

    def _init(req: DriverRequestBlock) -> dict[str, Any]:
        return {"ok": True, "driver": name, "unit": req.unitno, "contract": ACCESS_MANAGER_CONTRACT}

    def _subdrv(_req: DriverRequestBlock) -> dict[str, Any]:
        return {"ok": True, "subdrivers": ["idx", "dat", "wal", "locks", "recreate"]}

    def _uninit(_req: DriverRequestBlock) -> dict[str, Any]:
        return {"ok": True, **server.stop_am80()}

    def _select(_req: DriverRequestBlock) -> dict[str, Any]:
        t = server.telemetry()
        return {"ok": t["running"], "ready": t["running"], "open_indexes": t["open_indexes"], "open_data_files": t["open_data_files"]}

    def _flush(_req: DriverRequestBlock) -> dict[str, Any]:
        with server._core._rlock:
            for idx in server._core._idx_files.values():
                idx.save()
            for df in server._core._dat_files.values():
                df.save()
        return {"ok": True, "flushed": True, "wal_lsn": server._core.wal.current_lsn}

    def _read(req: DriverRequestBlock) -> dict[str, Any]:
        return {
            "ok": True,
            "peek": bool(req.flags & A_NODESCT),
            "telemetry": server.telemetry(),
        }

    def _write(req: DriverRequestBlock) -> dict[str, Any]:
        payload = req.payload if isinstance(req.payload, Mapping) else {}
        op = str(payload.get("op", "NOOP")).upper()
        if op == "SAVE_ALL":
            return _flush(req)
        return {"ok": True, "op": op, "wal_lsn": server._core.wal.current_lsn}

    def _get(_req: DriverRequestBlock) -> dict[str, Any]:
        return {"ok": True, "telemetry": server.telemetry(), "lock_invariants": server.verify_lock_invariants()}

    def _set(req: DriverRequestBlock) -> dict[str, Any]:
        return {"ok": True, "accepted": req.payload}

    def _special(req: DriverRequestBlock) -> dict[str, Any]:
        payload = req.payload if isinstance(req.payload, Mapping) else {}
        cmd = str(payload.get("cmd", "VERIFY")).upper()
        if cmd == "VERIFY":
            with server._core._rlock:
                idx_checks = {str(k): v.verify_invariants() for k, v in server._core._idx_files.items()}
                lock_check = server.verify_lock_invariants()
            return {"ok": lock_check["ok"] and all(c["ok"] for c in idx_checks.values()), "indexes": idx_checks, "locks": lock_check}
        if cmd == "RECREATE" and payload.get("param_file"):
            eng = RecreateEngine(server._core.base_dir, hardened=server._core.hardened)
            return eng.run(str(payload["param_file"]), force=bool(payload.get("force", False)))
        return {"ok": False, "error": f"UNKNOWN_SPECIAL_CMD:{cmd}"}

    return DriverHeader(
        name=name,
        nbrunits=1,
        flags=DHF_DSYNC,
        init=_init,
        subdrv=_subdrv,
        uninit=_uninit,
        select=_select,
        flush=_flush,
        read=_read,
        write=_write,
        get=_get,
        set=_set,
        special=_special,
    )


# ---------------------------------------------------------------------------
# CLI Inspect & Deterministic Self-Test
# ---------------------------------------------------------------------------


def inspect_access_manager_path(target: Path | str) -> dict[str, Any]:
    """Inspect a .DAT, .IDX, .amwal file, or directory containing Access Manager files."""
    p = Path(target)
    if not p.exists():
        return {"ok": False, "error": f"Path not found: {p}", "constitutional": constitutional_metadata()}

    if p.is_dir():
        files: list[dict[str, Any]] = []
        for child in sorted(p.iterdir()):
            if child.suffix.lower() in (".dat", ".idx", ".amwal"):
                files.append(inspect_access_manager_path(child))
        return {
            "ok": all(item.get("ok", False) for item in files),
            "kind": "directory",
            "path": str(p),
            "files": files,
            "constitutional": constitutional_metadata(),
        }

    raw = p.read_bytes()
    if raw[:8] == b"AMIDX11\x00":
        try:
            hdr = IndexHeader.unpack(raw, check_integrity=True)
            seal_ok = True
            err_msg = ""
        except Exception as exc:
            hdr = IndexHeader.unpack(raw, check_integrity=False)
            seal_ok = False
            err_msg = str(exc)
        return {
            "ok": seal_ok and hdr.dirty_flag == 0,
            "kind": "index",
            "path": str(p),
            "bytes": len(raw),
            "nnsec": hdr.nnsec,
            "page_size": hdr.nnsec * 128,
            "keylen": hdr.keylen,
            "keytyp": hdr.keytyp,
            "dupkey": hdr.dupkey,
            "maxkv": hdr.maxkv,
            "num_keys": hdr.num_keys,
            "num_nodes": hdr.num_nodes,
            "dirty_flag": hdr.dirty_flag,
            "seal_ok": seal_ok,
            "wal_lsn": hdr.wal_lsn,
            "error": err_msg,
            "constitutional": constitutional_metadata(),
        }

    if raw[:8] == b"AMDAT11\x00":
        try:
            hdr_d = DataHeader.unpack(raw, check_integrity=True)
            seal_ok = True
            err_msg = ""
        except Exception as exc:
            hdr_d = DataHeader.unpack(raw, check_integrity=False)
            seal_ok = False
            err_msg = str(exc)
        return {
            "ok": seal_ok and hdr_d.dirty_flag == 0,
            "kind": "data",
            "path": str(p),
            "bytes": len(raw),
            "reclen": hdr_d.reclen,
            "first_usable_drn": hdr_d.first_usable_drn,
            "total_records": hdr_d.total_records,
            "active_records": hdr_d.active_records,
            "free_stack_head": hdr_d.free_stack_head,
            "dirty_flag": hdr_d.dirty_flag,
            "seal_ok": seal_ok,
            "wal_lsn": hdr_d.wal_lsn,
            "error": err_msg,
            "constitutional": constitutional_metadata(),
        }

    if raw[:4] == WAL_SIGNATURE:
        wal = AccessManagerWAL(p, enabled=True)
        frames, valid_end, errs = wal._parse_frames()
        return {
            "ok": len(errs) == 0 and valid_end == len(raw),
            "kind": "wal",
            "path": str(p),
            "bytes": len(raw),
            "valid_bytes": valid_end,
            "frames": len(frames),
            "last_lsn": frames[-1].lsn if frames else 0,
            "errors": errs,
            "constitutional": constitutional_metadata(),
        }

    return {"ok": False, "kind": "unknown", "path": str(p), "bytes": len(raw), "constitutional": constitutional_metadata()}


def run_access_manager_selftest() -> dict[str, Any]:
    """Run a fast, deterministic end-to-end Pillar 11 verification across all subsystems."""
    from ..ccpm_kernel import RTMKernel
    from ..flexos_drivers import DriverManager

    with tempfile.TemporaryDirectory(prefix="gem_am_selftest_") as td:
        root = Path(td)
        # 1. Verify all 37 functions exist
        with AccessManager(root / "single") as am:
            missing_fns = [fn for fn in CANONICAL_37_FUNCTIONS if not hasattr(am, fn)]
            am.INTUSR(0, 1, 0)
            assert am.SETUP(6, 3, 4, 2) == 0
            f0 = am.OPNDAT(-1, 0, "CUST.DAT", 64)
            k0 = am.OPNIDX(-1, "CUST.IDX", 12, KeyType.ALPHANUMERIC, 1)
            for i in range(120):
                drn = am.NEWREC(f0, 0)
                rec = f" {i:04d} KEY{i % 20:02d}".encode("ascii").ljust(64, b" ")
                assert am.WRTDAT(f0, drn, rec) == 0
                assert am.ADDKEY(k0, f0, 0, f"KEY{i % 20:02d}", drn) == 1
            idx_h = am.get_index_handle(k0)
            assert idx_h is not None
            inv = idx_h.verify_invariants()
            assert inv["ok"] and inv["num_keys"] == 120
            am.CLSIDX(k0)
            am.CLSDAT(f0)

        # 2. Multiuser locking + RTMKernel + FlexOS am0: driver
        with AccessManagerServer(root / "multi", max_users=4) as srv:
            c0 = srv.connect()
            c1 = srv.connect()
            assert c0.INTUSR(-1, 1, 3) == 0
            assert c1.INTUSR(-1, 1, 3) == 1
            mf0 = c0.OPNDAT(-1, DLockCode.SHARED_FILE, "M.DAT", 32)
            mf1 = c1.OPNDAT(-1, DLockCode.SHARED_FILE, "M.DAT", 32)
            assert mf0 == mf1 and c0.LOKCOD() == 0 and c1.LOKCOD() == 0
            d = c0.NEWREC(mf0, DLockCode.EXCL_REC)
            assert c1.SETLOK(mf1, DLockCode.EXCL_REC, d) == int(LokCod.RECORD_CONFLICT)
            assert c0.RETREC(mf0, DLockCode.EXCL_REC, d) == 0
            # Atomic unlock on RETREC lets c1 lock immediately
            assert c1.SETLOK(mf1, DLockCode.EXCL_REC, d) == 0
            assert c1.FRELOK(mf1, DLockCode.FREE_ALL_FILE, 0) == 0
            lock_inv = srv.verify_lock_invariants()

            kernel = RTMKernel()
            ksvc = AccessManagerKernelService(kernel, srv, rsp_users=4)
            cli_proc = kernel.spawn_process("AM80_CLI0", console=0)
            qres = ksvc.dispatch_queued_op(caller_pid=cli_proc.pid, user_slot=0, op_name="PING", payload={})

            dm = DriverManager()
            dh = build_access_manager_driver(srv)
            ins = dm.s_install("am0:", "STORAGE_AM80", dh)
            spec_res = dm.dispatch("am0:", "special")

        # 3. Session store parity check
        from ..storage import SessionSQLiteStore

        sq = SessionSQLiteStore(root / "sess" / "session.sqlite3")
        ams = SessionAccessManagerStore(root / "sess" / "am_store", root / "sess" / "events.jsonl")
        sample = [
            {"seq": i, "ts": _utc_now(), "phase": "TURN_SEALED" if i % 2 else "ZOE_OBSERVE", "turn_id": i // 2, "model": "gemma4:e4b", "event_sha384": f"{i:096x}"}
            for i in range(1, 26)
        ]
        sq.insert_events(sample)
        ams.insert_events(sample)
        sq.toggle_bookmark(5, "pin-5")
        ams.toggle_bookmark(5, "pin-5")
        parity = verify_sqlite_access_manager_parity(sq, ams)
        sq.close()
        ams.close()

    return {
        "ok": (
            len(missing_fns) == 0
            and inv["ok"]
            and lock_inv["ok"]
            and bool(qres.get("ok"))
            and bool(ins.get("ok"))
            and bool(spec_res.get("ok"))
            and parity["ok"]
        ),
        "contract": ACCESS_MANAGER_CONTRACT,
        "functions_verified": len(CANONICAL_37_FUNCTIONS) - len(missing_fns),
        "btree_invariants": inv,
        "lock_invariants": lock_inv,
        "kernel_queue_ok": bool(qres.get("ok")),
        "flexos_driver_ok": bool(ins.get("ok")) and bool(spec_res.get("ok")),
        "session_parity": parity,
        "constitutional": constitutional_metadata(),
    }
