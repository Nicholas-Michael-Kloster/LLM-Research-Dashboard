"""Append-only SHA-384 hash-chained event ledger and shared state file for GEM sessions.

Sessions live outside git under ~/.local/share/caustic/sessions/<id>/ with two files:
  events.jsonl  append-only ledger (every line carries seq, ts, prev_sha384, event_sha384)
  state.json    small shared state: selection, target, scouts, last proprioception

The GUI, the embedded terminal, and any native AI agent started in it (agy, claude, kimi, gemini)
all use the same files, so a command typed in the terminal shows up live in the window.
Several processes may append at once: appends take an exclusive file lock and re-read the chain tip.
"""
from __future__ import annotations

import fcntl
import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from zoe_mode.engine import canonical_sha384

GENESIS_SHA384 = "0" * 96


def get_caustic_data_dir() -> Path:
    override = os.environ.get("CAUSTIC_DATA_DIR")
    if override:
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "share"
    return base / "caustic"


def get_config_dir() -> Path:
    override = os.environ.get("CAUSTIC_CONFIG_DIR")
    if override:
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return base / "caustic"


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
    """One recorded run history. Process-safe append, chain verification, replay, shared state."""

    def __init__(self, session_dir: Path | None = None, session_id: str | None = None) -> None:
        if session_dir is None:
            sid = session_id or (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6])
            session_dir = get_caustic_data_dir() / "sessions" / sid
        self.session_dir = Path(session_dir)
        self.session_id = self.session_dir.name
        self.session_dir.mkdir(parents=True, exist_ok=True)
        self.events_path = self.session_dir / "events.jsonl"
        self.state_path = self.session_dir / "state.json"
        self._lock = threading.Lock()
        self._listeners: list[Any] = []

    def add_listener(self, fn: Any) -> None:
        self._listeners.append(fn)

    def remove_listener(self, fn: Any) -> None:
        if fn in self._listeners:
            self._listeners.remove(fn)

    def append(self, event: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            with self.events_path.open("ab+") as fh:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
                try:
                    seq, prev = _tip_of(self.events_path)
                    body = dict(event)
                    body["seq"] = seq + 1
                    body.setdefault("ts", _now())
                    body["prev_sha384"] = prev
                    body["event_sha384"] = canonical_sha384({k: v for k, v in body.items() if k != "event_sha384"})
                    fh.seek(0, os.SEEK_END)
                    fh.write((json.dumps(body, ensure_ascii=True, sort_keys=True, default=str) + "\n").encode("utf-8"))
                    fh.flush()
                finally:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        for fn in list(self._listeners):
            try:
                fn(body)
            except Exception:
                pass
        return body

    def load_events(self) -> list[dict[str, Any]]:
        if not self.events_path.exists():
            return []
        out: list[dict[str, Any]] = []
        for line in self.events_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                out.append(json.loads(line))
        return out

    def read_events_from_offset(self, offset: int) -> tuple[list[dict[str, Any]], int]:
        """Return complete events written after byte `offset` and the new offset (tail the ledger)."""
        if not self.events_path.exists():
            return [], offset
        with self.events_path.open("rb") as fh:
            fh.seek(offset)
            data = fh.read()
        cut = data.rfind(b"\n")
        if cut < 0:
            return [], offset
        events = [json.loads(ln.decode("utf-8")) for ln in data[: cut + 1].split(b"\n") if ln.strip()]
        return events, offset + cut + 1

    def verify_chain(self) -> tuple[bool, int]:
        prev = GENESIS_SHA384
        n = 0
        for ev in self.load_events():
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
            with (self.session_dir / ".state.lock").open("a+") as lk:
                fcntl.flock(lk.fileno(), fcntl.LOCK_EX)
                try:
                    cur = self.read_state()
                    cur.pop("event_count", None)
                    cur.update(dict(updates))
                    cur["revision"] = int(cur.get("revision", 0)) + 1
                    tmp = self.state_path.with_suffix(".json.tmp")
                    tmp.write_text(json.dumps(cur, indent=2, sort_keys=True, default=str), encoding="utf-8")
                    os.replace(tmp, self.state_path)
                finally:
                    fcntl.flock(lk.fileno(), fcntl.LOCK_UN)
        return self.read_state()


def resolve_active_session(session_arg: str | None = None) -> CausticSession:
    """Attach to the session the embedded terminal exported (GEM_SESSION), else the given one, else a new one."""
    if session_arg:
        return CausticSession(session_dir=Path(session_arg).expanduser())
    env = os.environ.get("GEM_SESSION") or os.environ.get("CAUSTIC_SESSION")
    if env:
        return CausticSession(session_dir=Path(env).expanduser())
    return CausticSession()


def list_sessions(base_dir: Path | None = None) -> list[dict[str, Any]]:
    base = Path(base_dir) if base_dir else get_caustic_data_dir() / "sessions"
    out: list[dict[str, Any]] = []
    if not base.is_dir():
        return out
    for d in sorted(base.iterdir(), reverse=True):
        ep = d / "events.jsonl"
        if ep.is_file():
            with ep.open("r", encoding="utf-8") as fh:
                n = sum(1 for _ in fh)
            out.append({"session_id": d.name, "path": str(d), "events": n})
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
