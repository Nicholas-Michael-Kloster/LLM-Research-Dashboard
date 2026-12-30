"""Crash-safe SQLite WAL index, lazy O(1) event lookup, persistent bookmarks, and rotating backups.

Design adapted from CherryTree's SQLite storage engine (`ct_storage_sqlite.cc` and
`ct_storage_control.cc`, GPL-3.0-or-later):
  - Keep GTK tree/list stores tiny by fetching full event JSON payloads lazily by `seq`.
  - Persist starred/pinned events in a dedicated `bookmarks` table.
  - Run crash-safe WAL checkpoints, `PRAGMA quick_check` integrity checks, and rotating
    online backups (`.bak1..bak3`) without blocking writers.
  - Heal truncated `events.jsonl` tail lines automatically after abrupt crashes.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

_TURN_DIGITS_RE = re.compile(r"-?\d+")


def _coerce_turn_id(raw: Any, default: int = 0) -> int:
    """Coerce integer or labelled turn IDs (e.g. 'T1', 'T12_SEED') into a SQLite INTEGER."""
    if raw is None or raw == "" or isinstance(raw, bool):
        return int(default)
    if isinstance(raw, int):
        return raw
    try:
        return int(raw)
    except (TypeError, ValueError):
        match = _TURN_DIGITS_RE.search(str(raw))
        if match:
            try:
                return int(match.group(0))
            except ValueError:
                return int(default)
        return int(default)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def recover_truncated_jsonl(events_path: Path) -> dict[str, Any]:
    """Check the tail of `events.jsonl`; if truncated by a hard crash, back up and heal cleanly.

    Fast O(1) path on healthy files: only inspects the final line.
    """
    if not events_path.exists() or events_path.stat().st_size == 0:
        return {"recovered": False, "dropped_lines": 0, "valid_lines": 0, "backup_path": None}

    size = events_path.stat().st_size
    window = min(size, 65536)
    with events_path.open("rb") as fh:
        fh.seek(size - window)
        tail = fh.read(window)
    raw_lines = [ln for ln in tail.split(b"\n") if ln.strip()]
    if raw_lines:
        try:
            json.loads(raw_lines[-1].decode("utf-8"))
            return {"recovered": False, "dropped_lines": 0, "valid_lines": -1, "backup_path": None}
        except Exception:
            pass

    # Slow recovery path: preserve corrupt copy, keep every valid JSON line, replace atomically.
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    bak_path = events_path.with_name(f"{events_path.name}.pre_recovery.{stamp}.bak")
    shutil.copy2(events_path, bak_path)

    valid_lines: list[bytes] = []
    dropped = 0
    with events_path.open("rb") as fh:
        for raw in fh:
            stripped = raw.strip()
            if not stripped:
                continue
            try:
                obj = json.loads(stripped.decode("utf-8"))
                if isinstance(obj, dict) and "seq" in obj and "event_sha384" in obj:
                    valid_lines.append(stripped + b"\n")
                else:
                    dropped += 1
            except Exception:
                dropped += 1

    tmp_path = events_path.with_suffix(".jsonl.recovered.tmp")
    with tmp_path.open("wb") as out_fh:
        for ln in valid_lines:
            out_fh.write(ln)
        out_fh.flush()
        os.fsync(out_fh.fileno())
    os.replace(tmp_path, events_path)
    return {
        "recovered": True,
        "dropped_lines": dropped,
        "valid_lines": len(valid_lines),
        "backup_path": str(bak_path),
    }


def _extract_index_fields(ev: Mapping[str, Any]) -> tuple[str, str, str]:
    ph = str(ev.get("phase", ""))
    model = str(ev.get("spec") or ev.get("model") or ev.get("target") or "")[:64]
    status = str(ev.get("trade_action") or ev.get("action") or ev.get("status") or ev.get("quotient_state") or "")[:48]
    metrics_parts: list[str] = []
    if ev.get("a_tau") is not None:
        metrics_parts.append(f"A_tau={ev['a_tau']}")
    if isinstance(ev.get("phi4"), (int, float)):
        metrics_parts.append(f"Phi_4={float(ev['phi4']):.3f}")
    if ev.get("vpin_toxicity_score") is not None:
        metrics_parts.append(f"VPIN={ev['vpin_toxicity_score']}")
    if ev.get("delta"):
        metrics_parts.append(str(ev["delta"])[:32])
    metrics = " ".join(metrics_parts)[:120]
    return model, metrics, status


class SessionSQLiteStore:
    """Thread-safe, multi-process-safe SQLite WAL store paired with a GEM session."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._fts5_enabled: bool = False
        self._conn = self._open_connection()
        self._init_schema()
        self._last_sync_path: str = ""
        self._last_sync_mtime_ns: int = -1
        self._last_sync_size: int = -1
        self._last_sync_offset: int = 0

    def _open_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=15.0,
            check_same_thread=False,
        )
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=15000;")
        conn.execute("PRAGMA temp_store=MEMORY;")
        conn.execute("PRAGMA cache_size=-16384;")
        conn.execute("PRAGMA mmap_size=67108864;")
        return conn

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS events (
                    seq INTEGER PRIMARY KEY,
                    ts TEXT NOT NULL,
                    phase TEXT NOT NULL,
                    turn_id INTEGER NOT NULL DEFAULT 0,
                    model TEXT NOT NULL DEFAULT '',
                    metrics TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT '',
                    prev_sha384 TEXT NOT NULL DEFAULT '',
                    event_sha384 TEXT NOT NULL DEFAULT '',
                    payload_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_events_phase_seq ON events(phase, seq);
                CREATE INDEX IF NOT EXISTS idx_events_turn_seq ON events(turn_id, seq);
                CREATE INDEX IF NOT EXISTS idx_events_model_seq ON events(model, seq);
                CREATE TABLE IF NOT EXISTS bookmarks (
                    seq INTEGER PRIMARY KEY,
                    note TEXT NOT NULL DEFAULT '',
                    created_ts TEXT NOT NULL
                );
                """
            )
            self._conn.commit()
            try:
                self._conn.executescript(
                    """
                    CREATE VIRTUAL TABLE IF NOT EXISTS events_fts USING fts5(
                        phase, model, metrics, status,
                        tokenize='trigram',
                        content='events',
                        content_rowid='seq'
                    );
                    CREATE TRIGGER IF NOT EXISTS events_ai AFTER INSERT ON events BEGIN
                        INSERT INTO events_fts(rowid, phase, model, metrics, status)
                        VALUES (new.seq, new.phase, new.model, new.metrics, new.status);
                    END;
                    CREATE TRIGGER IF NOT EXISTS events_ad AFTER DELETE ON events BEGIN
                        INSERT INTO events_fts(events_fts, rowid, phase, model, metrics, status)
                        VALUES ('delete', old.seq, old.phase, old.model, old.metrics, old.status);
                    END;
                    """
                )
                ev_n = int(self._conn.execute("SELECT COUNT(*) FROM events").fetchone()[0])
                if ev_n > 0:
                    fts_n = int(self._conn.execute("SELECT COUNT(*) FROM events_fts").fetchone()[0])
                    if fts_n != ev_n:
                        self._conn.execute("INSERT INTO events_fts(events_fts) VALUES('rebuild')")
                self._conn.commit()
                self._fts5_enabled = True
            except sqlite3.OperationalError:
                self._fts5_enabled = False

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

    def insert_events(
        self,
        events: Sequence[Mapping[str, Any]],
        *,
        default_turn_id: int = 0,
        pre_serialized: Sequence[str] | None = None,
    ) -> int:
        if not events:
            return 0
        rows = []
        has_pre = pre_serialized is not None and len(pre_serialized) == len(events)
        for idx, ev in enumerate(events):
            seq = int(ev.get("seq", 0))
            if seq <= 0:
                continue
            model, metrics, status = _extract_index_fields(ev)
            turn_id = _coerce_turn_id(ev.get("turn_id"), default=default_turn_id)
            payload = pre_serialized[idx] if has_pre else json.dumps(ev, ensure_ascii=True, sort_keys=True, default=str)
            rows.append((
                seq,
                str(ev.get("ts", "")),
                str(ev.get("phase", "")),
                turn_id,
                model,
                metrics,
                status,
                str(ev.get("prev_sha384", "")),
                str(ev.get("event_sha384", "")),
                payload,
            ))
        if not rows:
            return 0
        with self._lock:
            self._conn.executemany(
                """
                INSERT OR IGNORE INTO events
                (seq, ts, phase, turn_id, model, metrics, status, prev_sha384, event_sha384, payload_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            self._conn.commit()
        return len(rows)

    def max_seq(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COALESCE(MAX(seq), 0) FROM events").fetchone()
            return int(row[0]) if row else 0

    def count_events(self, phases: Sequence[str] | None = None) -> int:
        with self._lock:
            if not phases:
                row = self._conn.execute("SELECT COUNT(*) FROM events").fetchone()
            else:
                placeholders = ",".join("?" for _ in phases)
                row = self._conn.execute(
                    f"SELECT COUNT(*) FROM events WHERE phase IN ({placeholders})",
                    tuple(phases),
                ).fetchone()
            return int(row[0]) if row else 0

    def get_event(self, seq: int) -> dict[str, Any] | None:
        """Lazy O(1) payload fetch by primary key `seq`."""
        with self._lock:
            row = self._conn.execute(
                "SELECT payload_json FROM events WHERE seq = ?",
                (int(seq),),
            ).fetchone()
        if not row:
            return None
        return json.loads(row[0])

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
        """Return `(events_slice, total_matching)` without loading the entire session into RAM."""
        where: list[str] = []
        params: list[Any] = []
        if phases:
            placeholders = ",".join("?" for _ in phases)
            where.append(f"e.phase IN ({placeholders})")
            params.extend(phases)
        if pinned_only:
            where.append("EXISTS (SELECT 1 FROM bookmarks b WHERE b.seq = e.seq)")
        q = (search or "").strip()
        if q:
            if self._fts5_enabled and len(q) >= 3:
                fts_q = '"' + q.replace('"', '""') + '"'
                where.append("e.seq IN (SELECT rowid FROM events_fts WHERE events_fts MATCH ?)")
                params.append(fts_q)
            else:
                like = f"%{q}%"
                where.append("(e.phase LIKE ? OR e.model LIKE ? OR e.metrics LIKE ? OR e.status LIKE ?)")
                params.extend([like, like, like, like])
        clause = (" WHERE " + " AND ".join(where)) if where else ""
        order = "DESC" if newest_first else "ASC"
        lim = int(limit)
        off = int(offset)
        with self._lock:
            rows = self._conn.execute(
                f"SELECT e.payload_json FROM events e{clause} ORDER BY e.seq {order} LIMIT ? OFFSET ?",
                [*params, lim, off],
            ).fetchall()
            if off == 0 and len(rows) < lim:
                total = len(rows)
            else:
                total_row = self._conn.execute(f"SELECT COUNT(*) FROM events e{clause}", params).fetchone()
                total = int(total_row[0]) if total_row else 0
        if not rows:
            return [], total
        return json.loads("[" + ",".join(r[0] for r in rows) + "]"), total

    def sync_from_jsonl(self, events_path: Path) -> int:
        """Index any tail events present in `events.jsonl` that are not yet in SQLite (O(delta))."""
        try:
            st = os.stat(events_path)
        except OSError:
            return 0
        p_str = str(events_path)
        if st.st_size == 0:
            self._last_sync_path = p_str
            self._last_sync_mtime_ns = st.st_mtime_ns
            self._last_sync_size = 0
            self._last_sync_offset = 0
            return 0
        if (
            p_str == self._last_sync_path
            and st.st_mtime_ns == self._last_sync_mtime_ns
            and st.st_size == self._last_sync_size
        ):
            return 0

        start_offset = 0
        if p_str == self._last_sync_path and st.st_size >= self._last_sync_offset > 0:
            start_offset = self._last_sync_offset
        have = self.max_seq()
        batch: list[dict[str, Any]] = []
        raw_batch: list[str] = []
        inserted = 0
        new_offset = start_offset
        with events_path.open("rb") as fh:
            if start_offset > 0:
                fh.seek(start_offset)
            for raw in fh:
                if not raw.endswith(b"\n"):
                    break
                new_offset += len(raw)
                line = raw.strip()
                if not line:
                    continue
                try:
                    decoded = line.decode("utf-8")
                    ev = json.loads(decoded)
                except Exception:
                    continue
                if int(ev.get("seq", 0)) > have:
                    batch.append(ev)
                    raw_batch.append(decoded)
                    if len(batch) >= 1000:
                        inserted += self.insert_events(batch, pre_serialized=raw_batch)
                        batch.clear()
                        raw_batch.clear()
        if batch:
            inserted += self.insert_events(batch, pre_serialized=raw_batch)
        self._last_sync_path = p_str
        self._last_sync_mtime_ns = st.st_mtime_ns
        self._last_sync_size = st.st_size
        self._last_sync_offset = new_offset
        return inserted

    # --------------------------------------------------------------- bookmarks
    def toggle_bookmark(self, seq: int, note: str = "") -> bool:
        s = int(seq)
        with self._lock:
            exists = self._conn.execute("SELECT 1 FROM bookmarks WHERE seq = ?", (s,)).fetchone()
            if exists:
                self._conn.execute("DELETE FROM bookmarks WHERE seq = ?", (s,))
                self._conn.commit()
                return False
            self._conn.execute(
                "INSERT INTO bookmarks(seq, note, created_ts) VALUES (?, ?, ?)",
                (s, str(note), _utc_now()),
            )
            self._conn.commit()
            return True

    def is_bookmarked(self, seq: int) -> bool:
        with self._lock:
            row = self._conn.execute("SELECT 1 FROM bookmarks WHERE seq = ?", (int(seq),)).fetchone()
            return row is not None

    def bookmark_seqs(self) -> set[int]:
        with self._lock:
            rows = self._conn.execute("SELECT seq FROM bookmarks").fetchall()
            return {int(r[0]) for r in rows}

    def list_bookmarks(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT b.seq, b.note, b.created_ts, COALESCE(e.phase, ''), COALESCE(e.model, ''), COALESCE(e.status, '')
                FROM bookmarks b
                LEFT JOIN events e ON e.seq = b.seq
                ORDER BY b.seq ASC
                """
            ).fetchall()
        return [
            {
                "seq": int(r[0]),
                "note": str(r[1]),
                "created_ts": str(r[2]),
                "phase": str(r[3]),
                "model": str(r[4]),
                "status": str(r[5]),
            }
            for r in rows
        ]

    # ------------------------------------------------------- backup & integrity
    def integrity_check(self) -> bool:
        with self._lock:
            row = self._conn.execute("PRAGMA quick_check;").fetchone()
            return bool(row and str(row[0]).lower() == "ok")

    def checkpoint_and_rotate_backup(self, max_backups: int = 3) -> dict[str, Any]:
        """Run a WAL checkpoint, verify integrity, and rotate `.bak1..bakN` online backups."""
        max_b = max(1, int(max_backups))
        with self._lock:
            self._conn.execute("PRAGMA wal_checkpoint(PASSIVE);")
            ok_row = self._conn.execute("PRAGMA quick_check;").fetchone()
            ok = bool(ok_row and str(ok_row[0]).lower() == "ok")
            if not ok:
                return {"ok": False, "backup_path": None, "error": str(ok_row)}

            for idx in range(max_b, 1, -1):
                src = self.db_path.with_name(f"{self.db_path.name}.bak{idx - 1}")
                dst = self.db_path.with_name(f"{self.db_path.name}.bak{idx}")
                if src.exists():
                    os.replace(src, dst)

            bak1 = self.db_path.with_name(f"{self.db_path.name}.bak1")
            tmp_bak = self.db_path.with_name(f"{self.db_path.name}.bak.tmp")
            if tmp_bak.exists():
                tmp_bak.unlink()
            dst_conn = sqlite3.connect(str(tmp_bak))
            try:
                self._conn.backup(dst_conn)
                dst_conn.commit()
            finally:
                dst_conn.close()
            os.replace(tmp_bak, bak1)
        return {"ok": True, "backup_path": str(bak1), "max_backups": max_b}
