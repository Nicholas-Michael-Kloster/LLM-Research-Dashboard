"""Append-only SHA-384 hash-chained event ledger, SQLite WAL index, and shared state file for GEM sessions.

Sessions live outside git under ~/.local/share/caustic/sessions/<id>/ with three files:
  events.jsonl     append-only SHA-384 ledger (seq, ts, prev_sha384, event_sha384)
  session.sqlite3  WAL-mode SQLite index for O(1) lazy event lookup, windowing, and bookmarks
  state.json       small shared state: selection, target, scouts, last proprioception

The GUI, the embedded terminal, and any native AI agent started in it (agy, claude, kimi, gemini)
all use the same files, so a command typed in the terminal shows up live in the window.
Several processes may append at once: appends take an exclusive file lock and re-read the chain tip.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from .platform_compat import exclusive_file_lock, get_os_config_dir, get_os_data_dir
from .storage import SessionSQLiteStore, recover_truncated_jsonl


def canonical_sha384(obj: Any) -> str:
    """Bit-identical canonical JSON SHA-384 without eager zoe_mode.engine import."""
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str).encode("utf-8")
    return hashlib.sha384(raw).hexdigest()

GENESIS_SHA384 = "0" * 96


BLUE_ROW_PHASES: tuple[str, ...] = (
    "NOTE",
    "PROMPT_DISPATCHED", "PROPRIOCEPTION_FRAME", "SCOUT_START", "SCOUT_DISTRIBUTION", "ROUTER_DECISION",
    "HALBWACHS_STEP", "F9_WAKEUP_TRIGGERED", "TURN_SEALED", "RUN_CANCELLED", "RUN_ERROR",
    "ZOE_OBSERVE", "BENCH_ITEM", "BENCH_SUMMARY", "TAINT_PROXY_EVENT",
    "CLAIM_AUDIT", "TAINT_ANALYSIS", "ENTROPY_PROBE", "CODE_WITNESS", "PROOF_VERIFIED",
    "PREREGISTRATION_LOCK", "SESSION_COMPARE", "TAU_SWEEP", "STRESS_SUMMARY",
    "ZOE_ASSIST", "SISTER_COUNCIL",
    "FRONTIER_CHECKPOINT_DIFF", "FRONTIER_REDTEAM_AUDIT", "FRONTIER_TOOL_TAINT",
    "FRONTIER_COT_AUDIT", "FRONTIER_WHITEBOX_INGEST",
    "SMALL_MODEL_TOOL_PROBE", "EMBEDDING_MRL_AUDIT", "MICRO_LADDER_AUDIT",
    "SESSION_ABSORBED", "COPROCESSOR_ZOE_ESCALATED", "COPROCESSOR_LIVE_FIXED",
    "RESEARCH_FINDING", "LIVE_PROBE_BLUE", "SUPPLY_CHAIN_VET", "COT_PREEMPT", "GARAK_SCAN",
    "AGY_THINKING_TURN", "AGY_EFFORT_SWEEP",
    "BROWSER_CAPTURE", "BROWSER_SCREENSHOT", "BROWSER_AGENT_ACTION",
    "BROWSER_SIDECAR_ASK", "BROWSER_XRAY_TAINT",
    "WEB_COMPILED", "WEB_WAVEFRONT", "WEB_MERKLE_DIFF", "WEB_PROOF_BUNDLE",
    "WEB_GATEWAY_PIPE", "WEB_PETAL_SWITCH", "WEB_ROUNDTABLE_DIFF",
    "WEB_COPILOT_GLASS", "WEB_MACRO_RECORD", "WEB_MACRO_REPLAY",
    "RTM_PROC_STATE", "RTM_MX_CONTENTION", "VC_VOUT_FLUSH",
    "SUBMIT_JOB_STEP", "OS_LLM_VERDICT",
    "AM_INDEX_OP", "AM_LOCK_CONFLICT", "AM_RECREATE_RECOVERY", "AM_WAL_CHECKPOINT",
)

PINK_ROW_PHASES: tuple[str, ...] = (
    "SCOUT_TOKEN", "BASELINE_TOKEN", "TARGET_TOKEN", "SCOUT_DISTRIBUTION", "PROPRIOCEPTION_FRAME",
    "SMALL_MODEL_PINK_LOGPROBS", "EMBEDDING_PINK_MRL", "MICRO_LADDER_PINK",
    "COPROCESSOR_TRAIN_STEP", "LIVE_PROBE_PINK",
)

_PINK_ONLY_PHASES: frozenset[str] = frozenset({
    "SCOUT_TOKEN", "BASELINE_TOKEN", "TARGET_TOKEN",
    "SMALL_MODEL_PINK_LOGPROBS", "EMBEDDING_PINK_MRL", "MICRO_LADDER_PINK",
    "COPROCESSOR_TRAIN_STEP", "LIVE_PROBE_PINK",
})


def should_show_in_blue(ev: Mapping[str, Any]) -> bool:
    """True when an event should render in the Blue tomography log (GTK3 and Qt6)."""
    ph = str(ev.get("phase", ""))
    st = str(ev.get("stream", "")).strip().lower()
    if st in ("blue", "both"):
        return True
    if st == "pink" or ph in _PINK_ONLY_PHASES:
        return False
    if ph in BLUE_ROW_PHASES or ph.startswith("FRONTIER_"):
        return True
    return bool(
        ev.get("message")
        or ev.get("a_tau") is not None
        or ev.get("phi4") is not None
        or ev.get("phi_4") is not None
        or ev.get("metrics")
    )


def should_show_in_pink(ev: Mapping[str, Any]) -> bool:
    """True when an event should render in the Pink raw stochastic stream (GTK3 and Qt6)."""
    ph = str(ev.get("phase", ""))
    st = str(ev.get("stream", "")).strip().lower()
    if st in ("pink", "both"):
        return True
    if ph in PINK_ROW_PHASES:
        return True
    if ev.get("top_logprobs"):
        return True
    return False


def get_caustic_data_dir() -> Path:
    override = os.environ.get("CAUSTIC_DATA_DIR")
    if override:
        return Path(override).expanduser()
    return get_os_data_dir("caustic")


def get_config_dir() -> Path:
    override = os.environ.get("CAUSTIC_CONFIG_DIR")
    if override:
        return Path(override).expanduser()
    return get_os_config_dir("caustic")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _tip_of(path: Path) -> tuple[int, str]:
    """Return (last seq, last event_sha384) of a ledger file by reading its final line."""
    if not path.exists() or path.stat().st_size == 0:
        return 0, GENESIS_SHA384
    size = path.stat().st_size
    window = 65536
    with path.open("rb") as fh:
        while True:
            start = max(0, size - window)
            fh.seek(start)
            chunk = fh.read(size - start)
            lines = [ln for ln in chunk.split(b"\n") if ln.strip()]
            if len(lines) >= 2 or start == 0:
                break
            window *= 4
    last = json.loads(lines[-1].decode("utf-8"))
    return int(last.get("seq", 0)), str(last.get("event_sha384", GENESIS_SHA384))


class CausticSession:
    """One recorded run history. Process-safe append, SQLite WAL index, crash recovery, chain verification."""

    def __init__(self, session_dir: Path | None = None, session_id: str | None = None) -> None:
        if session_dir is None:
            sid = session_id or (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6])
            session_dir = get_caustic_data_dir() / "sessions" / sid
        self.session_dir = Path(session_dir)
        self.session_id = self.session_dir.name
        self.session_dir.mkdir(parents=True, exist_ok=True)
        self.events_path = self.session_dir / "events.jsonl"
        self.db_path = self.session_dir / "session.sqlite3"
        self.state_path = self.session_dir / "state.json"
        self._lock = threading.Lock()
        self._listeners: list[Any] = []
        self._verified_offset = 0
        self._verified_seq = 0
        self._verified_sha384 = GENESIS_SHA384
        self._tip_seq: int = 0
        self._tip_sha384: str = GENESIS_SHA384
        self._tip_size: int = -1
        self.store_sync_errors: int = 0

        self.recovery_info = recover_truncated_jsonl(self.events_path)
        self.storage_backend = os.environ.get("CAUSTIC_STORAGE_BACKEND", "sqlite").strip().lower() or "sqlite"
        self.am_store: Any = None
        if self.storage_backend == "access_manager":
            from .access_manager.gem_bridge import SessionAccessManagerStore

            self.am_store = SessionAccessManagerStore(self.session_dir / "am_store", self.events_path)
            self.store: Any = self.am_store
        else:
            self.store = SessionSQLiteStore(self.db_path)
            if self.storage_backend == "dual":
                from .access_manager.gem_bridge import SessionAccessManagerStore

                self.am_store = SessionAccessManagerStore(self.session_dir / "am_store", self.events_path)
        if self.events_path.exists() and self.events_path.stat().st_size > 0:
            self.store.sync_from_jsonl(self.events_path)
            if self.am_store is not None and self.am_store is not self.store:
                self.am_store.sync_from_jsonl(self.events_path)

    def close(self) -> None:
        self.store.close()
        if self.am_store is not None and self.am_store is not self.store:
            self.am_store.close()

    def add_listener(self, fn: Any) -> None:
        self._listeners.append(fn)

    def remove_listener(self, fn: Any) -> None:
        if fn in self._listeners:
            self._listeners.remove(fn)

    def append(self, event: dict[str, Any]) -> dict[str, Any]:
        return self.append_many([event])[0]

    def append_many(self, events: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
        """Append one or more events under a cross-platform exclusive lock and SQLite WAL transaction."""
        if not events:
            return []
        stored: list[dict[str, Any]] = []
        json_strs: list[str] = []
        with self._lock:
            with exclusive_file_lock(self.session_dir / ".events.lock"):
                with self.events_path.open("ab+") as fh:
                    fh.seek(0, os.SEEK_END)
                    cur_size = fh.tell()
                    if self._tip_size == cur_size and cur_size >= 0:
                        seq, prev = self._tip_seq, self._tip_sha384
                    else:
                        seq, prev = _tip_of(self.events_path)
                    lines_out: list[bytes] = []
                    batch_ts = _now()
                    _dumps = json.dumps
                    _sha384 = hashlib.sha384
                    for ev in events:
                        seq += 1
                        body = dict(ev)
                        body.pop("event_sha384", None)
                        body["seq"] = seq
                        if "ts" not in body:
                            body["ts"] = batch_ts
                        body["prev_sha384"] = prev
                        canon = _dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str)
                        digest = _sha384(canon.encode("utf-8")).hexdigest()
                        body["event_sha384"] = digest
                        prev = digest
                        stored.append(body)
                        # Single-pass JSON serialization: splice top-level event_sha384 before closing brace.
                        encoded_str = canon[:-1] + ',"event_sha384":"' + digest + '"}'
                        json_strs.append(encoded_str)
                        lines_out.append((encoded_str + "\n").encode("utf-8"))
                    payload_bytes = b"".join(lines_out)
                    fh.seek(0, os.SEEK_END)
                    fh.write(payload_bytes)
                    fh.flush()
                    self._tip_seq = seq
                    self._tip_sha384 = prev
                    self._tip_size = cur_size + len(payload_bytes)
            try:
                if hasattr(self.store, "insert_events"):
                    try:
                        self.store.insert_events(stored, pre_serialized=json_strs)
                    except TypeError:
                        self.store.insert_events(stored)
                if self.am_store is not None and self.am_store is not self.store:
                    self.am_store.sync_from_jsonl(self.events_path)
            except Exception:
                self.store_sync_errors += 1
        for body in stored:
            for fn in list(self._listeners):
                try:
                    fn(body)
                except Exception:
                    pass
        return stored

    def load_events(self) -> list[dict[str, Any]]:
        if not self.events_path.exists():
            return []
        out: list[dict[str, Any]] = []
        for line in self.events_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                out.append(json.loads(line))
        return out

    def get_event(self, seq: int) -> dict[str, Any] | None:
        """Lazy O(1) lookup by seq from SQLite WAL (auto-syncing tail if written externally)."""
        ev = self.store.get_event(seq)
        if ev is not None:
            return ev
        self.store.sync_from_jsonl(self.events_path)
        return self.store.get_event(seq)

    def query_window(self, **kwargs: Any) -> tuple[list[dict[str, Any]], int]:
        self.store.sync_from_jsonl(self.events_path)
        return self.store.query_window(**kwargs)

    def toggle_bookmark(self, seq: int, note: str = "") -> bool:
        res = self.store.toggle_bookmark(seq, note=note)
        if self.am_store is not None and self.am_store is not self.store:
            self.am_store.toggle_bookmark(seq, note=note)
        return res

    def is_bookmarked(self, seq: int) -> bool:
        return self.store.is_bookmarked(seq)

    def bookmark_seqs(self) -> set[int]:
        return self.store.bookmark_seqs()

    def list_bookmarks(self) -> list[dict[str, Any]]:
        return self.store.list_bookmarks()

    def pin_finding(
        self,
        title: str,
        note: str = "",
        *,
        author: str = "agent",
        severity: str = "finding",
        linked_seq: int | None = None,
        tags: Sequence[str] = (),
    ) -> dict[str, Any]:
        """Append a SHA-384 shared collaborator finding (human, agent, or Zoe) and pin it in SQLite."""
        who = str(author or "agent").strip().lower()
        sev = str(severity or "finding").strip().lower()
        clean_title = str(title).strip()
        clean_note = str(note or "").strip()
        ev = self.append({
            "phase": "RESEARCH_FINDING",
            "stream": "blue",
            "author": who,
            "severity": sev,
            "title": clean_title,
            "note": clean_note,
            "linked_seq": int(linked_seq) if linked_seq is not None else None,
            "tags": [str(t).strip() for t in tags if str(t).strip()],
            "message": f"[{who}] {clean_title}" + (f" -- {clean_note}" if clean_note else ""),
        })
        seq = int(ev["seq"])
        if not self.is_bookmarked(seq):
            self.toggle_bookmark(seq, note=f"[{who}] {clean_title}")
        if linked_seq is not None and not self.is_bookmarked(int(linked_seq)):
            self.toggle_bookmark(int(linked_seq), note=f"Linked: {clean_title}")
        return ev

    def list_findings(self) -> list[dict[str, Any]]:
        """Return all pinned RESEARCH_FINDING events in this session."""
        return [ev for ev in self.load_events() if ev.get("phase") == "RESEARCH_FINDING"]

    def stream_probe(
        self,
        *,
        model: str,
        item_id: str,
        pred: str,
        simplex: Mapping[str, float] | None = None,
        a_tau: int | None = None,
        phi4: float | None = None,
        tau: float = 0.12,
        domain: str = "probe",
        action: str | None = None,
        gold: str | None = None,
        correct: bool | None = None,
        p1: float | None = None,
        latency_ms: float | None = None,
        message: str = "",
        extra: Mapping[str, Any] | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Emit one paired Pink (raw stochastic) + Blue (tomography/optics) probe into GEM live."""
        probs = {str(k): round(float(v), 6) for k, v in (simplex or {}).items()}
        vec = sorted((max(0.0, v) for v in probs.values()), reverse=True)
        if p1 is None and vec:
            p1 = round(vec[0], 6)
        if a_tau is None and vec:
            a_tau = sum(1 for v in vec if v > float(tau))
        if phi4 is None and vec:
            m4 = sum(v ** 4 for v in vec)
            phi4 = round((m4 ** 0.25) if m4 > 0 else 0.0, 6)
        act = str(action or ("GATHER_MORE" if (a_tau is not None and int(a_tau) >= 2) else "ANSWER"))
        pink_ev: dict[str, Any] = {
            "phase": "LIVE_PROBE_PINK",
            "stream": "pink",
            "paired_blue": True,
            "model": str(model),
            "item_id": str(item_id),
            "pred": str(pred),
            "a_tau": int(a_tau) if a_tau is not None else None,
            "phi_4": round(float(phi4), 4) if phi4 is not None else None,
            "phi4": round(float(phi4), 4) if phi4 is not None else None,
            "p1": round(float(p1), 4) if p1 is not None else None,
            "simplex": probs,
        }
        blue_ev: dict[str, Any] = {
            "phase": "ZOE_OBSERVE",
            "stream": "blue",
            "domain": str(domain),
            "model": str(model),
            "item_id": str(item_id),
            "pred": str(pred),
            "a_tau": int(a_tau) if a_tau is not None else None,
            "phi4": round(float(phi4), 4) if phi4 is not None else None,
            "phi_4": round(float(phi4), 4) if phi4 is not None else None,
            "tau": float(tau),
            "action": act,
            "simplex": probs,
        }
        if gold is not None:
            pink_ev["gold"] = str(gold)
            blue_ev["gold"] = str(gold)
        if correct is not None:
            pink_ev["correct"] = bool(correct)
            blue_ev["correct"] = bool(correct)
        if latency_ms is not None:
            pink_ev["latency_ms"] = round(float(latency_ms), 1)
        if message:
            blue_ev["message"] = str(message)
        if extra:
            for k, v in extra.items():
                pink_ev.setdefault(str(k), v)
                blue_ev.setdefault(str(k), v)
        stored = self.append_many([pink_ev, blue_ev])
        return stored[0], stored[1]

    def checkpoint_backup(self, max_backups: int = 3) -> dict[str, Any]:
        self.store.sync_from_jsonl(self.events_path)
        return self.store.checkpoint_and_rotate_backup(max_backups=max_backups)

    def read_events_from_offset(self, offset: int, *, max_bytes: int = 65536) -> tuple[list[dict[str, Any]], int]:
        """Return complete events written after byte `offset`, bounded to `max_bytes` per call.

        Fast O(1) idle path: uses a single `os.stat()` syscall and skips file open/seek/read
        whenever no new bytes have been appended.
        """
        try:
            st = os.stat(self.events_path)
        except OSError:
            return [], offset
        if st.st_size <= offset:
            return [], offset
        with self.events_path.open("rb") as fh:
            fh.seek(offset)
            data = fh.read(max_bytes) if max_bytes > 0 else fh.read()
            if not data:
                return [], offset
            cut = data.rfind(b"\n")
            if cut < 0:
                # Single event line larger than max_bytes: read until its terminating newline.
                rest = fh.readline()
                if not rest.endswith(b"\n"):
                    return [], offset
                data = data + rest
                cut = len(data) - 1
        events = [json.loads(ln.decode("utf-8")) for ln in data[: cut + 1].split(b"\n") if ln.strip()]
        if events:
            try:
                have = self.store.max_seq()
                missing = [e for e in events if int(e.get("seq", 0)) > have]
                if missing:
                    self.store.insert_events(missing)
            except Exception:
                self.store_sync_errors += 1
        return events, offset + cut + 1

    def verify_chain_incremental(self, *, max_bytes: int = 0) -> tuple[bool, int]:
        """Verify events appended since the last verified offset (optionally bounded to `max_bytes`)."""
        if not self.events_path.exists():
            return True, 0
        size = self.events_path.stat().st_size
        if size < self._verified_offset:
            # File truncated or replaced; reset incremental state and run full check.
            self._verified_offset = 0
            self._verified_seq = 0
            self._verified_sha384 = GENESIS_SHA384
        with self.events_path.open("rb") as fh:
            fh.seek(self._verified_offset)
            data = fh.read(max_bytes) if max_bytes > 0 else fh.read()
            if not data:
                return True, self._verified_seq
            cut = data.rfind(b"\n")
            if cut < 0:
                if max_bytes > 0:
                    rest = fh.readline()
                    if not rest.endswith(b"\n"):
                        return True, self._verified_seq
                    data = data + rest
                    cut = len(data) - 1
                else:
                    return True, self._verified_seq
        prev = self._verified_sha384
        n = self._verified_seq
        for raw in data[: cut + 1].split(b"\n"):
            line = raw.strip()
            if not line:
                continue
            ev = json.loads(line.decode("utf-8"))
            if int(ev.get("seq", -1)) != n + 1:
                return False, n
            if ev.get("prev_sha384") != prev:
                return False, n
            expect = canonical_sha384({k: v for k, v in ev.items() if k != "event_sha384"})
            if ev.get("event_sha384") != expect:
                return False, n
            prev = ev["event_sha384"]
            n += 1
        self._verified_offset += cut + 1
        self._verified_seq = n
        self._verified_sha384 = prev
        return True, n

    def verify_chain(self) -> tuple[bool, int]:
        """Full cold verification from genesis across every event in `events.jsonl`."""
        prev = GENESIS_SHA384
        n = 0
        for ev in self.load_events():
            if int(ev.get("seq", -1)) != n + 1:
                return False, n
            if ev.get("prev_sha384") != prev:
                return False, n
            expect = canonical_sha384({k: v for k, v in ev.items() if k != "event_sha384"})
            if ev.get("event_sha384") != expect:
                return False, n
            prev = ev["event_sha384"]
            n += 1
        return True, n

    # ------------------------------------------------------------ shared state
    def read_state(self) -> dict[str, Any]:
        base: dict[str, Any] = {
            "session_id": self.session_id,
            "session_dir": str(self.session_dir),
            "events_path": str(self.events_path),
            "db_path": str(self.db_path),
            "revision": 0,
        }
        try:
            doc = json.loads(self.state_path.read_text(encoding="utf-8"))
            if isinstance(doc, dict):
                base.update(doc)
        except (OSError, ValueError):
            pass
        base["event_count"] = _tip_of(self.events_path)[0]
        return base

    def write_state(self, updates: Mapping[str, Any]) -> dict[str, Any]:
        """Merge `updates` into state.json atomically (temp file plus os.replace) and bump the revision."""
        with self._lock:
            with exclusive_file_lock(self.session_dir / ".state.lock"):
                cur = self.read_state()
                cur.pop("event_count", None)
                cur.update(dict(updates))
                cur["revision"] = int(cur.get("revision", 0)) + 1
                tmp = self.state_path.with_suffix(".json.tmp")
                tmp.write_text(json.dumps(cur, indent=2, sort_keys=True, default=str), encoding="utf-8")
                os.replace(tmp, self.state_path)
        return self.read_state()


def resolve_active_session(
    session_arg: str | None = None,
    *,
    prefer_live_gui: bool = True,
) -> CausticSession:
    """Attach to explicit session_arg, else GEM_SESSION env, else live GEM GUI window, else a new session."""
    if session_arg:
        return CausticSession(session_dir=Path(session_arg).expanduser())
    env = os.environ.get("GEM_SESSION") or os.environ.get("CAUSTIC_SESSION")
    if env:
        return CausticSession(session_dir=Path(env).expanduser())
    if prefer_live_gui:
        try:
            from .session_absorb import read_live_window

            live = read_live_window(data_dir=get_caustic_data_dir(), prune_stale=True)
            sdir = str((live or {}).get("session_dir") or "").strip()
            if sdir:
                return CausticSession(session_dir=Path(sdir).expanduser())
        except Exception:
            pass
    return CausticSession()


_SESSION_LINE_COUNT_CACHE: dict[str, tuple[int, int, int]] = {}


def _fast_count_lines(ep: Path, mtime_ns: int, size: int) -> int:
    """Count JSONL records via binary C-level `bytes.count(b'\\n')` with mtime+size cache."""
    if size <= 0:
        return 0
    key = str(ep)
    cached = _SESSION_LINE_COUNT_CACHE.get(key)
    if cached is not None and cached[0] == mtime_ns and cached[1] == size:
        return cached[2]
    n = 0
    last_b = b""
    try:
        with ep.open("rb") as fh:
            while True:
                chunk = fh.read(262144)
                if not chunk:
                    break
                n += chunk.count(b"\n")
                last_b = chunk[-1:]
        if last_b and last_b != b"\n":
            n += 1
    except OSError:
        return 0
    if len(_SESSION_LINE_COUNT_CACHE) > 2048:
        _SESSION_LINE_COUNT_CACHE.clear()
    _SESSION_LINE_COUNT_CACHE[key] = (mtime_ns, size, n)
    return n


def list_sessions(base_dir: Path | None = None) -> list[dict[str, Any]]:
    base = Path(base_dir) if base_dir else get_caustic_data_dir() / "sessions"
    out: list[dict[str, Any]] = []
    if not base.is_dir():
        return out
    try:
        with os.scandir(base) as it:
            for entry in it:
                if not entry.is_dir():
                    continue
                ep = Path(entry.path) / "events.jsonl"
                try:
                    st = os.stat(ep)
                except OSError:
                    continue
                n = _fast_count_lines(ep, st.st_mtime_ns, st.st_size)
                out.append({"session_id": entry.name, "path": entry.path, "events": n, "mtime_ns": int(st.st_mtime_ns)})
    except OSError:
        return out
    out.sort(key=lambda item: (-int(item.get("mtime_ns", 0)), str(item.get("session_id", ""))))
    return out


def filter_events(
    events: list[dict[str, Any]],
    *,
    phase: str | None = None,
    model: str | None = None,
    text: str | None = None,
) -> list[dict[str, Any]]:
    out = []
    for ev in events:
        if phase and phase != "All" and not str(ev.get("phase", "")).startswith(phase.upper()):
            continue
        if model and model not in json.dumps(ev, default=str):
            continue
        if text and text.lower() not in json.dumps(ev, default=str).lower():
            continue
        out.append(ev)
    return out
