"""GEM Magical Session Merger (`absorb`) and Single-Instance IPC Bridge.

Eliminates the friction of starting an AI CLI (`agy`, `claude`, `codex`, `gemini`,
`kimi`) or `tmux` session in a regular terminal and then wanting GEM's Blue/Pink
optical bench around it.

Architecture (Halbwachs synchronous discipline):
  - `CausticWindow` registers its live PID and active `$GEM_SESSION` atomically in
    `~/.local/share/caustic/live_window.json` and polls `~/.local/share/caustic/ipc.jsonl`
    inside its existing 50 ms GLib loop (zero extra threads, bounded non-blocking I/O).
  - Running `gem-dashboard absorb` from any external terminal sends an `OPEN_TAB` IPC
    command to the already-open GEM window (never spawning a duplicate second window),
    or launches GEM directly into the resumed CLI if no GEM window is open.
  - Inside GEM, `Absorb Running CLI...` in the terminal pane menu lists discovered
    `agy`, `claude`, and live zero-restart `tmux` sessions for one-click tab merge.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import sqlite3
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import unquote, urlparse

try:
    import fcntl
except ImportError:  # pragma: no cover (Windows)
    fcntl = None  # type: ignore[assignment]

from . import CAUSTIC_VERSION
from .events import get_caustic_data_dir as get_data_dir

ABSORB_CONTRACT: str = "gem-session-absorb/v1.0"
_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def _utc_iso(ts: float | None = None) -> str:
    dt = datetime.fromtimestamp(ts if ts is not None else time.time(), tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def get_live_window_path(data_dir: Path | None = None) -> Path:
    base = Path(data_dir) if data_dir is not None else get_data_dir()
    return base / "live_window.json"


def get_ipc_path(data_dir: Path | None = None) -> Path:
    base = Path(data_dir) if data_dir is not None else get_data_dir()
    return base / "ipc.jsonl"


def is_pid_alive(pid: int) -> bool:
    """Return True iff OS process `pid` exists."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def register_live_window(
    session_dir: Path | str,
    *,
    pid: int | None = None,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    """Atomically publish the active GEM window PID and IPC file path."""
    base = Path(data_dir) if data_dir is not None else get_data_dir()
    base.mkdir(parents=True, exist_ok=True)
    lw_path = get_live_window_path(base)
    ipc_path = get_ipc_path(base)
    ipc_path.touch(exist_ok=True)
    record: dict[str, Any] = {
        "contract": ABSORB_CONTRACT,
        "pid": int(pid if pid is not None else os.getpid()),
        "session_dir": str(Path(session_dir).resolve()),
        "ipc_path": str(ipc_path.resolve()),
        "started_utc": _utc_iso(),
        "version": CAUSTIC_VERSION,
    }
    tmp = lw_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(record, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    os.replace(tmp, lw_path)
    return record


def unregister_live_window(
    *,
    pid: int | None = None,
    data_dir: Path | None = None,
) -> bool:
    """Remove `live_window.json` only if it belongs to `pid` (never clobber another window)."""
    lw_path = get_live_window_path(data_dir)
    if not lw_path.is_file():
        return False
    target_pid = int(pid if pid is not None else os.getpid())
    try:
        data = json.loads(lw_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    if int(data.get("pid", -1)) != target_pid:
        return False
    try:
        lw_path.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def read_live_window(
    *,
    data_dir: Path | None = None,
    prune_stale: bool = True,
) -> dict[str, Any] | None:
    """Return the active live GEM window record if its PID is alive, else None."""
    lw_path = get_live_window_path(data_dir)
    if not lw_path.is_file():
        return None
    try:
        data = json.loads(lw_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    pid = int(data.get("pid", -1))
    if not is_pid_alive(pid):
        if prune_stale:
            try:
                lw_path.unlink(missing_ok=True)
            except OSError:
                pass
        return None
    return data


def send_ipc_command(
    action: str,
    payload: Mapping[str, Any],
    *,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    """Append one JSONL IPC command for the live GEM window to consume on its next 50 ms tick."""
    base = Path(data_dir) if data_dir is not None else get_data_dir()
    base.mkdir(parents=True, exist_ok=True)
    ipc_path = get_ipc_path(base)
    cmd = {
        "id": uuid.uuid4().hex[:12],
        "ts_utc": _utc_iso(),
        "action": str(action).upper(),
        "payload": dict(payload),
    }
    line = json.dumps(cmd, ensure_ascii=True) + "\n"
    with ipc_path.open("a", encoding="utf-8") as f:
        if fcntl is not None:
            try:
                fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            except OSError:
                pass
        try:
            f.write(line)
            f.flush()
        finally:
            if fcntl is not None:
                try:
                    fcntl.flock(f.fileno(), fcntl.LOCK_UN)
                except OSError:
                    pass
    return cmd


def get_ipc_eof_offset(data_dir: Path | None = None) -> int:
    """Return the current byte size of `ipc.jsonl` so a freshly started window ignores old commands."""
    ipc_path = get_ipc_path(data_dir)
    try:
        return ipc_path.stat().st_size if ipc_path.is_file() else 0
    except OSError:
        return 0


def poll_ipc_commands(
    offset: int,
    *,
    data_dir: Path | None = None,
    max_bytes: int = 32768,
) -> tuple[list[dict[str, Any]], int]:
    """Non-blocking O(1) tail of `ipc.jsonl` starting from `offset`."""
    ipc_path = get_ipc_path(data_dir)
    if not ipc_path.is_file():
        return [], offset
    try:
        size = ipc_path.stat().st_size
    except OSError:
        return [], offset
    if size < offset:
        offset = 0
    if size == offset:
        return [], offset
    cmds: list[dict[str, Any]] = []
    with ipc_path.open("rb") as f:
        f.seek(offset)
        chunk = f.read(max_bytes)
    nl = chunk.rfind(b"\n")
    if nl == -1:
        return [], offset
    usable = chunk[: nl + 1]
    new_offset = offset + len(usable)
    for raw in usable.splitlines():
        raw = raw.strip()
        if not raw:
            continue
        try:
            obj = json.loads(raw.decode("utf-8", errors="replace"))
            if isinstance(obj, dict) and obj.get("action"):
                cmds.append(obj)
        except json.JSONDecodeError:
            continue
    return cmds, new_offset


# ---------------------------------------------------------------------------
# Automatic Discovery of Active / Resumable CLI & tmux Sessions
# ---------------------------------------------------------------------------

def _workspace_uri_to_cwd(raw_uris: str) -> str:
    text = (raw_uris or "").strip()
    if not text:
        return str(Path.home())
    candidates: list[str] = []
    if text.startswith("["):
        try:
            arr = json.loads(text)
            if isinstance(arr, list):
                candidates = [str(x) for x in arr if x]
        except json.JSONDecodeError:
            pass
    if not candidates:
        candidates = [p.strip() for p in re.split(r"[\s,]+", text) if p.strip()]
    for c in candidates:
        if c.startswith("file://"):
            p = unquote(urlparse(c).path)
            if p and Path(p).is_dir():
                return p
        elif Path(c).is_dir():
            return c
    return str(Path.home())


def _parse_iso_ts(val: str) -> float:
    s = (val or "").strip()
    if not s:
        return 0.0
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        return datetime.fromisoformat(s).timestamp()
    except ValueError:
        return 0.0


def discover_agy_sessions(
    *,
    agy_home: Path | None = None,
    limit: int = 12,
) -> list[dict[str, Any]]:
    """Discover recent top-level Antigravity (`agy`) conversations ready for `agy --resume <id>`."""
    root = Path(agy_home) if agy_home is not None else (Path.home() / ".gemini" / "antigravity-cli")
    results: list[dict[str, Any]] = []
    seen: set[str] = set()

    db_path = root / "conversation_summaries.db"
    if db_path.is_file():
        conn: sqlite3.Connection | None = None
        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=0.5)
            cur = conn.execute(
                """
                SELECT conversation_id, title, preview, last_modified_time, workspace_uris
                FROM conversation_summaries
                WHERE COALESCE(non_top_level, 0) = 0
                  AND COALESCE(parent_conversation_id, '') = ''
                  AND COALESCE(killed, 0) = 0
                ORDER BY last_modified_time DESC
                LIMIT ?
                """,
                (max(1, int(limit)),),
            )
            for cid, title, preview, lmt, uris in cur.fetchall():
                cid_s = str(cid or "").strip()
                if not cid_s or cid_s in seen:
                    continue
                seen.add(cid_s)
                label = (str(title or "").strip() or str(preview or "").strip() or cid_s[:12])
                label = re.sub(r"\s+", " ", label)[:72]
                ts = _parse_iso_ts(str(lmt or ""))
                brain_dir = root / "brain" / cid_s
                if ts <= 0.0 and brain_dir.is_dir():
                    try:
                        ts = brain_dir.stat().st_mtime
                    except OSError:
                        ts = 0.0
                results.append({
                    "source": "agy",
                    "agent_key": "agy",
                    "id": cid_s,
                    "title": label,
                    "resume_command": f"agy --resume {shlex.quote(cid_s)}",
                    "cwd": _workspace_uri_to_cwd(str(uris or "")),
                    "mtime": ts,
                    "updated_utc": _utc_iso(ts) if ts > 0 else "",
                    "zero_restart": False,
                })
        except sqlite3.Error:
            pass
        finally:
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass

    # Fallback / supplement from brain/<uuid> directory mtimes
    brain_root = root / "brain"
    if len(results) < limit and brain_root.is_dir():
        dirs: list[tuple[float, Path]] = []
        try:
            for entry in brain_root.iterdir():
                if entry.is_dir() and _UUID_RE.match(entry.name) and entry.name not in seen:
                    try:
                        dirs.append((entry.stat().st_mtime, entry))
                    except OSError:
                        continue
        except OSError:
            pass
        dirs.sort(key=lambda pair: pair[0], reverse=True)
        for mtime, entry in dirs[: max(0, limit - len(results))]:
            cid_s = entry.name
            seen.add(cid_s)
            results.append({
                "source": "agy",
                "agent_key": "agy",
                "id": cid_s,
                "title": f"agy session {cid_s[:8]}",
                "resume_command": f"agy --resume {shlex.quote(cid_s)}",
                "cwd": str(Path.home()),
                "mtime": mtime,
                "updated_utc": _utc_iso(mtime),
                "zero_restart": False,
            })

    results.sort(key=lambda r: float(r.get("mtime", 0.0)), reverse=True)
    return results[:limit]


def _decode_claude_project_cwd(folder_name: str) -> str:
    """Best-effort decode of Claude Code project directory names like `-home-cowboy`."""
    if not folder_name.startswith("-"):
        return str(Path.home())
    candidate = Path("/" + folder_name.lstrip("-").replace("-", "/"))
    if candidate.is_dir():
        return str(candidate)
    return str(Path.home())


def _extract_claude_preview(jsonl_path: Path) -> tuple[str, str]:
    sid = jsonl_path.stem
    preview = ""
    try:
        with jsonl_path.open("r", encoding="utf-8", errors="replace") as f:
            for _ in range(12):
                line = f.readline()
                if not line:
                    break
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if obj.get("sessionId"):
                    sid = str(obj["sessionId"])
                if not preview:
                    content = obj.get("content")
                    if not content and isinstance(obj.get("message"), dict):
                        content = obj["message"].get("content")
                    if isinstance(content, str) and content.strip():
                        preview = re.sub(r"\s+", " ", content.strip())[:72]
                    elif isinstance(content, list):
                        for item in content:
                            if isinstance(item, dict) and item.get("type") == "text" and item.get("text"):
                                preview = re.sub(r"\s+", " ", str(item["text"]).strip())[:72]
                                break
                if preview and sid:
                    break
    except OSError:
        pass
    return sid, (preview or f"claude session {sid[:8]}")


def discover_claude_sessions(
    *,
    claude_home: Path | None = None,
    limit: int = 8,
) -> list[dict[str, Any]]:
    """Discover recent Claude Code (`claude`) JSONL conversations for `claude --resume <id>`."""
    root = Path(claude_home) if claude_home is not None else (Path.home() / ".claude")
    proj_root = root / "projects"
    if not proj_root.is_dir():
        return []
    candidates: list[tuple[float, Path]] = []
    try:
        for proj_dir in proj_root.iterdir():
            if not proj_dir.is_dir():
                continue
            try:
                for p in proj_dir.glob("*.jsonl"):
                    try:
                        candidates.append((p.stat().st_mtime, p))
                    except OSError:
                        continue
            except OSError:
                continue
    except OSError:
        return []
    candidates.sort(key=lambda pair: pair[0], reverse=True)
    out: list[dict[str, Any]] = []
    for mtime, path in candidates[:limit]:
        sid, preview = _extract_claude_preview(path)
        out.append({
            "source": "claude",
            "agent_key": "claude",
            "id": sid,
            "title": preview,
            "resume_command": f"claude --resume {shlex.quote(sid)}",
            "cwd": _decode_claude_project_cwd(path.parent.name),
            "mtime": mtime,
            "updated_utc": _utc_iso(mtime),
            "zero_restart": False,
        })
    return out


def parse_tmux_panes_output(raw_stdout: str) -> list[dict[str, Any]]:
    """Parse `tmux list-panes -a -F ...` TSV lines into zero-restart absorbable session entries."""
    out: list[dict[str, Any]] = []
    seen_sessions: set[str] = set()
    for line in (raw_stdout or "").splitlines():
        parts = line.split("\t")
        if len(parts) < 5:
            continue
        target, cmd, path, pid_s, act_s = parts[:5]
        sess_name = target.split(":", 1)[0].strip()
        if not sess_name or sess_name in seen_sessions:
            continue
        seen_sessions.add(sess_name)
        try:
            mtime = float(act_s)
        except ValueError:
            mtime = time.time()
        out.append({
            "source": "tmux",
            "agent_key": "shell",
            "id": sess_name,
            "title": f"tmux:{sess_name} ({cmd.strip() or 'shell'})",
            "resume_command": f"tmux attach-session -t {shlex.quote(sess_name)}",
            "cwd": path.strip() if path.strip() and Path(path.strip()).is_dir() else str(Path.home()),
            "pid": int(pid_s) if pid_s.isdigit() else None,
            "mtime": mtime,
            "updated_utc": _utc_iso(mtime),
            "zero_restart": True,
        })
    out.sort(key=lambda r: float(r.get("mtime", 0.0)), reverse=True)
    return out


def discover_tmux_sessions(*, limit: int = 8) -> list[dict[str, Any]]:
    """Discover live `tmux` sessions that can be attached inside GEM with zero process restart."""
    if not shutil.which("tmux"):
        return []
    fmt = "#{session_name}:#{window_index}.#{pane_index}\t#{pane_current_command}\t#{pane_current_path}\t#{pane_pid}\t#{session_activity}"
    try:
        proc = subprocess.run(
            ["tmux", "list-panes", "-a", "-F", fmt],
            capture_output=True,
            text=True,
            timeout=2.0,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if proc.returncode != 0:
        return []
    return parse_tmux_panes_output(proc.stdout)[:limit]


def discover_resumable_sessions(
    *,
    agent: str | None = None,
    limit: int = 15,
    agy_home: Path | None = None,
    claude_home: Path | None = None,
    include_tmux: bool = True,
) -> list[dict[str, Any]]:
    """Discover active/resumable CLI and live `tmux` sessions sorted newest first."""
    wanted = (agent or "").strip().lower()
    rows: list[dict[str, Any]] = []
    if wanted in ("", "all", "tmux") and include_tmux:
        rows.extend(discover_tmux_sessions(limit=limit))
    if wanted in ("", "all", "agy"):
        rows.extend(discover_agy_sessions(agy_home=agy_home, limit=limit))
    if wanted in ("", "all", "claude"):
        rows.extend(discover_claude_sessions(claude_home=claude_home, limit=limit))
    rows.sort(key=lambda r: float(r.get("mtime", 0.0)), reverse=True)
    return rows[:limit]


def absorb_session(
    *,
    session_id: str | None = None,
    agent: str | None = None,
    command: str | None = None,
    cwd: str | None = None,
    title: str | None = None,
    new_window: bool = False,
    data_dir: Path | None = None,
    agy_home: Path | None = None,
    claude_home: Path | None = None,
    include_tmux: bool = True,
) -> dict[str, Any]:
    """Resolve a running/resumable CLI session and either inject it into live GEM or prepare GUI launch."""
    selected: dict[str, Any] | None = None
    if command:
        selected = {
            "source": agent or "custom",
            "agent_key": agent or "shell",
            "id": session_id or "custom",
            "title": title or Path(shlex.split(command)[0]).name,
            "resume_command": command,
            "cwd": cwd or os.getcwd(),
            "mtime": time.time(),
            "updated_utc": _utc_iso(),
            "zero_restart": command.strip().startswith("tmux "),
        }
    else:
        candidates = discover_resumable_sessions(
            agent=agent,
            limit=30,
            agy_home=agy_home,
            claude_home=claude_home,
            include_tmux=include_tmux,
        )
        if session_id:
            sid_q = session_id.strip()
            for item in candidates:
                if item["id"] == sid_q or item["id"].startswith(sid_q):
                    selected = item
                    break
            if selected is None:
                # Allow explicit resume even if not in the top 30 cache
                src = (agent or "agy").strip().lower()
                if src == "claude":
                    rcmd = f"claude --resume {shlex.quote(sid_q)}"
                elif src == "tmux":
                    rcmd = f"tmux attach-session -t {shlex.quote(sid_q)}"
                else:
                    src = "agy"
                    rcmd = f"agy --resume {shlex.quote(sid_q)}"
                selected = {
                    "source": src,
                    "agent_key": "shell" if src == "tmux" else src,
                    "id": sid_q,
                    "title": title or f"{src}:{sid_q[:12]}",
                    "resume_command": rcmd,
                    "cwd": cwd or os.getcwd(),
                    "mtime": time.time(),
                    "updated_utc": _utc_iso(),
                    "zero_restart": src == "tmux",
                }
        elif candidates:
            selected = candidates[0]
        else:
            raise LookupError("No resumable agy, claude, or tmux sessions found. Pass --command or --id.")

    if cwd:
        selected = dict(selected, cwd=cwd)
    if title:
        selected = dict(selected, title=title)

    live = None if new_window else read_live_window(data_dir=data_dir, prune_stale=True)
    if live is not None:
        ipc_cmd = send_ipc_command(
            "OPEN_TAB",
            {
                "command": selected["resume_command"],
                "title": selected["title"],
                "cwd": selected["cwd"],
                "agent_key": selected.get("agent_key", "shell"),
                "source": selected.get("source", "custom"),
                "session_id": selected.get("id", ""),
            },
            data_dir=data_dir,
        )
        return {
            "contract": ABSORB_CONTRACT,
            "mode": "ipc_injected",
            "target_pid": live["pid"],
            "target_session_dir": live["session_dir"],
            "ipc_command": ipc_cmd,
            "session": selected,
        }

    return {
        "contract": ABSORB_CONTRACT,
        "mode": "launch_gui",
        "command": selected["resume_command"],
        "cwd": selected["cwd"],
        "session": selected,
    }
