"""Antigravity Live GEM Computer: AI-Operated Personal Workstation on the Desktop Wallpaper Layer.

Turns the interactive GEM Wallpaper layer (`_NET_WM_WINDOW_TYPE_DESKTOP`) into a real,
reversible, security-hardened personal computer operated live by an AI agent alongside
the human user:

  1. Reversible Command Processor (`GemComputerKernel`):
     Every mutating workspace action (`note_write`, `file_write`, `file_delete`,
     `inbox_drop`, `inbox_reply`, `outbox_post`, `set_status`, `set_autonomy`,
     `set_surface`, `set_theme`) executes as a discrete, describable, reversible
     command object with SHA-384 hash-chained receipts and 1-click Multi-Level Undo.
  2. Jailed Personal File Cabinet (`~/GEM-Computer/`):
     Canonical `realpath()` containment across `desk/`, `notes/`, `projects/`,
     `inbox/`, `outbox/`, `drawings/`, and `logs/` rejecting traversal and symlink
     escapes.
  3. Session-Isolated Safe Command Runner & Interactive PTY:
     Runs shell commands in a fresh `setsid()` session/process group with a scrubbed
     allowlist environment (zero host secrets), fail-closed privilege-escalation
     denylist, `close_fds=True`, hard timeouts, untrusted-output tagging, and instant
     `-pgid` process-group teardown on Cancel / STOP.
  4. Owner-Only Atomic `0o600` AF_UNIX NDJSON RPC (`GemComputerRpcServer`):
     `SOCK_CLOEXEC`, `0o700` runtime dir, atomic `umask(0o177)` socket bind,
     kernel `SO_PEERCRED` UID verification, per-request `id` correlation, and
     race-safe cancellation.
  5. Peripheral-Awareness GTK3 Workstation UI (`GemAiComputerView`):
     2x2 resizable Ruby Velvet / Obsidian / Classic Teal workstation (`AI Console +
     Interactive VTE PTY`, `Scratchpad & Notes`, `File Cabinet`, `Inbox/Outbox &
     SHA-384 Command Ledger`) with zero focus stealing and 4-mode progressive autonomy
     (`Executor | Reviewer | Collaborator | Governor`).

Constitutional invariants: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from collections import deque
import copy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
import uuid
from typing import Any, Callable, Mapping, Sequence

from .ccpm_kernel import canonical_sha384, constitutional_metadata

GEM_COMPUTER_CONTRACT: str = "gem-ai-computer/v1.0"
MAX_RPC_BYTES: int = 262_144
MAX_UNDO_DEPTH: int = 64
MAX_LEDGER_VIEW: int = 120
MAX_TERMINAL_LOG: int = 120
MAX_FILE_BYTES: int = 512_000
LOOP_WINDOW_SECONDS: float = 10.0
LOOP_REPEAT_LIMIT: int = 8

AUTONOMY_MODES: tuple[str, ...] = ("executor", "reviewer", "collaborator", "governor")
AUTONOMY_LABELS: dict[str, str] = {
    "executor": "Executor (Draft Only)",
    "reviewer": "Reviewer (Checkpoints)",
    "collaborator": "Collaborator (Co-Work)",
    "governor": "Governor (Policy Auto)",
}

WORKSPACE_FOLDERS: tuple[str, ...] = (
    "desk",
    "notes",
    "projects",
    "inbox",
    "outbox",
    "drawings",
    "world",
    "logs",
)

VALID_SURFACES: tuple[str, ...] = ("explore", "computer", "flight_sim", "aes_vdi", "rome_os", "sanctuary")

SCRUBBED_ENV_ALLOWLIST: tuple[str, ...] = (
    "HOME",
    "USER",
    "LOGNAME",
    "PATH",
    "TERM",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "SHELL",
)

_DENIED_CMD_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("privilege_escalation_sudo", re.compile(r"(^|[;&|\s`$(])(sudo|pkexec|doas)(\s|$)", re.IGNORECASE)),
    ("privilege_escalation_su", re.compile(r"(^|[;&|\s`$(])su(\s+-|\s+root|$)", re.IGNORECASE)),
    ("setuid_bit", re.compile(r"chmod\s+[^;&|\n]*[ugo]*\+s", re.IGNORECASE)),
    ("destructive_root_rm", re.compile(r"rm\s+-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*\s+/(\s|$|\*)", re.IGNORECASE)),
    ("raw_disk_write", re.compile(r"(^|[;&|\s])(mkfs(\.\w+)?(\s|$)|dd\s+if=|fdisk(\s|$)|parted(\s|$))", re.IGNORECASE)),
    ("fork_bomb", re.compile(r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:")),
)

GEM_COMPUTER_VERBS: frozenset[str] = frozenset(
    {
        "ping",
        "state",
        "resource",
        "say",
        "set_status",
        "set_autonomy",
        "set_surface",
        "set_theme",
        "file_list",
        "file_read",
        "file_write",
        "file_append",
        "file_delete",
        "open_file",
        "inbox_list",
        "inbox_drop",
        "inbox_reply",
        "inbox_resolve",
        "outbox_post",
        "exec",
        "stop",
        "cancel",
        "undo",
        "history",
        "verify_ledger",
        "vdi_verb",
        "snapshot",
        "world_state",
        "world_move",
        "world_wave",
        "world_say",
        "world_meet",
        "world_beacon",
    }
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _clean_text(text: Any, max_len: int = 240) -> str:
    s = str(text or "").replace("\u2014", "-").replace("\u2013", "-")
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s).strip()
    if max_len > 0 and len(s) > max_len:
        return s[: max_len - 3].rstrip() + "..."
    return s


def _atomic_write_bytes_0600(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex[:6]}.tmp")
    fd = os.open(
        str(tmp),
        os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_CLOEXEC", 0),
        0o600,
    )
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _atomic_write_json_0600(path: Path, payload: Mapping[str, Any]) -> None:
    raw = (json.dumps(payload, indent=2, ensure_ascii=True, sort_keys=False) + "\n").encode("utf-8")
    _atomic_write_bytes_0600(path, raw)


def default_computer_root() -> Path:
    env_root = os.environ.get("GEM_COMPUTER_ROOT", "").strip()
    if env_root:
        return Path(env_root).expanduser()
    return Path.home() / "GEM-Computer"


def default_computer_socket_path() -> Path:
    env_sock = os.environ.get("GEM_COMPUTER_SOCKET", "").strip()
    if env_sock:
        return Path(env_sock).expanduser()
    xdg = os.environ.get("XDG_RUNTIME_DIR", "").strip()
    if xdg and Path(xdg).is_dir():
        return Path(xdg) / "gem_computer.sock"
    return Path.home() / ".local" / "share" / "caustic" / "gem_computer.sock"


def build_scrubbed_env(root_dir: Path, *, mode: str = "collaborator") -> dict[str, str]:
    """Return a minimal allowlisted child environment with zero leaked host secrets."""
    out: dict[str, str] = {}
    for k in SCRUBBED_ENV_ALLOWLIST:
        val = os.environ.get(k)
        if val is not None:
            out[k] = val
    out.setdefault("HOME", str(Path.home()))
    out.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    out.setdefault("TERM", "xterm-256color")
    out.setdefault("LANG", "C.UTF-8")
    out["GEM_COMPUTER_ROOT"] = str(root_dir)
    out["GEM_COMPUTER_MODE"] = str(mode)
    out["PS1"] = r"[gem-computer \W]\$ "
    return out


def check_command_policy(cmd: str) -> tuple[bool, str]:
    """Fail-closed static check rejecting privilege escalation and host-destructive commands."""
    raw = str(cmd or "").strip()
    if not raw:
        return False, "Empty command."
    if len(raw) > 2048:
        return False, "Command exceeds 2048-character safety ceiling."
    for rule_name, pat in _DENIED_CMD_PATTERNS:
        if pat.search(raw):
            return False, f"Blocked by GEM Computer safety policy ({rule_name})."
    return True, "ok"


class GemComputerKernel:
    """Headless, reversible, SHA-384 hash-chained OS kernel for Antigravity's GEM Computer."""

    def __init__(
        self,
        root_dir: Path | None = None,
        *,
        owner_name: str = "Antigravity",
        initial_surface: str = "computer",
        initial_theme: str = "aurora",
    ) -> None:
        self.root_dir: Path = (Path(root_dir).expanduser() if root_dir is not None else default_computer_root()).resolve()
        self.owner_name: str = _clean_text(owner_name, 48) or "Antigravity"
        self._lock = threading.RLock()

        # Runtime paths (all inside jailed root_dir)
        self.state_path: Path = self.root_dir / "logs" / "computer_state.json"
        self.ledger_path: Path = self.root_dir / "logs" / "command_ledger.jsonl"
        self.terminal_log_path: Path = self.root_dir / "logs" / "terminal_history.jsonl"
        self.inbox_json_path: Path = self.root_dir / "inbox" / "items.json"
        self.inbox_md_path: Path = self.root_dir / "inbox" / "INBOX.md"
        self.outbox_md_path: Path = self.root_dir / "outbox" / "OUTBOX.md"
        self.world_json_path: Path = self.root_dir / "world" / "commons_world.json"

        # Runtime state
        self._surface: str = initial_surface if initial_surface in VALID_SURFACES else "computer"
        self._theme: str = initial_theme if initial_theme in ("aurora", "obsidian", "classic", "ruby") else "aurora"
        self._world: dict[str, Any] = {}
        self._autonomy: str = "collaborator"
        self._active_file: str = "notes/scratchpad.md"
        self._presence: dict[str, Any] = {
            "state": "online",  # online | working | idle | paused
            "activity": "Booted on your desktop wallpaper and ready to co-work.",
            "focus_app": "desk",
            "last_thought": "Welcome to my GEM computer. Drop a note in Inbox or watch me work live.",
            "progress": None,
            "updated_at": _now_iso(),
        }
        self._undo_stack: list[dict[str, Any]] = []
        self._ledger_seq: int = 0
        self._last_ledger_sha384: str = "0" * 96
        self._loop_window: deque[tuple[float, str, str]] = deque(maxlen=64)

        # Active subprocess tracking for race-safe cancellation & -pgid teardown
        self._cmd_lock = threading.Lock()
        self._active_proc: subprocess.Popen[str] | None = None
        self._active_pgid: int | None = None
        self._active_req_id: str = ""
        self._cancelled_req_ids: set[str] = set()

        self._ensure_workspace_seeded()
        self._load_persisted_state()

    # ------------------------------------------------------------------
    # Workspace Bootstrapping & Jailing
    # ------------------------------------------------------------------

    def _ensure_workspace_seeded(self) -> None:
        self.root_dir.mkdir(parents=True, exist_ok=True)
        for sub in WORKSPACE_FOLDERS:
            d = self.root_dir / sub
            d.mkdir(parents=True, exist_ok=True)
            if sub == "logs":
                try:
                    os.chmod(d, 0o700)
                except OSError:
                    pass

        seed_files: dict[str, str] = {
            "desk/README.md": (
                "# Antigravity's GEM Computer\n\n"
                "This live Digital Research GEM desktop runs behind your normal windows on Monitor 0.\n\n"
                "## Folders on My Machine\n"
                "- `desk/` - Desktop identity, charter, and active desk notes.\n"
                "- `notes/` - Live scratchpad and markdown research notes (editable by both of us).\n"
                "- `projects/` - Code prototypes, scripts, and experiments I build here.\n"
                "- `inbox/` - Drop a note or task for me right from the wallpaper.\n"
                "- `outbox/` - Finished artifacts, summaries, and replies I leave for you.\n"
                "- `drawings/` - Exported C99 VDI 3.1 vector plates, `.GEM` metafiles, and PNG snapshots.\n"
                "- `logs/` - Owner-only (`0600`) SHA-384 chained command ledger and terminal history.\n\n"
                "Constitutional invariants: `advisory_only=True`, `clinical_action_authorized=False`, "
                "`cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, "
                "`zoe_clone_claimed=False`, `l5_agi_qualified=False`.\n"
            ),
            "notes/scratchpad.md": (
                "# Live Scratchpad\n\n"
                "Hello! This GEM wallpaper is now my live personal computer.\n\n"
                "## What I Can Do Right Here\n"
                "1. Run commands in my isolated terminal (`gem-computer exec \"...\"`) with instant STOP and `-pgid` cleanup.\n"
                "2. Write and edit notes, scripts, and project files right inside `~/GEM-Computer/`.\n"
                "3. Sketch diagrams and slide decks on my C99 GEM AES + VDI 3.1 canvas.\n"
                "4. Read notes you drop into my **Inbox** and leave finished artifacts in **Outbox**.\n"
                "5. Roll back any workspace edit with 1-click **Undo** via my SHA-384 command ledger.\n"
            ),
            "projects/hello_gem.py": (
                '"""Quick starter script living on Antigravity\'s GEM Computer."""\n'
                "from datetime import datetime, timezone\n\n"
                "if __name__ == '__main__':\n"
                "    now = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')\n"
                "    print(f'GEM Computer online at {now}')\n"
            ),
        }
        for rel, content in seed_files.items():
            p = self.root_dir / rel
            if not p.exists():
                p.write_text(content, encoding="utf-8")

        if not self.inbox_json_path.is_file():
            seed_inbox = {
                "contract": GEM_COMPUTER_CONTRACT,
                "updated_at": _now_iso(),
                "items": [
                    {
                        "id": "msg-welcome-001",
                        "direction": "outbox",
                        "author": self.owner_name,
                        "status": "open",
                        "text": "My GEM Computer is booted on your wallpaper layer. Drop any note or task below and I will see it here.",
                        "reply": "",
                        "created_at": _now_iso(),
                        "updated_at": _now_iso(),
                    }
                ],
                "constitutional": constitutional_metadata(),
            }
            seed_inbox["inbox_sha384"] = canonical_sha384(seed_inbox)
            _atomic_write_json_0600(self.inbox_json_path, seed_inbox)
            self._sync_inbox_markdown(seed_inbox["items"])

    def _load_persisted_state(self) -> None:
        if self.state_path.is_file():
            try:
                data = json.loads(self.state_path.read_text(encoding="utf-8"))
                if isinstance(data, Mapping):
                    if data.get("autonomy") in AUTONOMY_MODES:
                        self._autonomy = str(data["autonomy"])
                    if data.get("theme") in ("aurora", "obsidian", "classic", "ruby"):
                        self._theme = str(data["theme"])
                    if data.get("surface") in VALID_SURFACES:
                        self._surface = str(data["surface"])
                    af = str(data.get("active_file") or "").strip()
                    if af:
                        try:
                            p = self.jail_path(af)
                            if p.is_file():
                                self._active_file = af
                        except ValueError:
                            pass
                    pres = data.get("presence")
                    if isinstance(pres, Mapping):
                        self._presence.update(
                            {
                                k: pres[k]
                                for k in ("state", "activity", "focus_app", "last_thought", "updated_at")
                                if k in pres
                            }
                        )
            except Exception:
                pass

        if self.ledger_path.is_file():
            try:
                lines = [ln for ln in self.ledger_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
                if lines:
                    last = json.loads(lines[-1])
                    self._ledger_seq = int(last.get("seq", len(lines)))
                    self._last_ledger_sha384 = str(last.get("receipt_sha384") or ("0" * 96))
            except Exception:
                pass

        from .gem_commons_world import default_commons_world_state, normalize_commons_state

        raw_world: Mapping[str, Any] | None = None
        if self.world_json_path.is_file():
            try:
                loaded_w = json.loads(self.world_json_path.read_text(encoding="utf-8"))
                if isinstance(loaded_w, Mapping):
                    raw_world = loaded_w
            except Exception:
                raw_world = None
        self._world = normalize_commons_state(raw_world, owner_name=self.owner_name) if raw_world is not None else default_commons_world_state(owner_name=self.owner_name)
        if not self.world_json_path.is_file():
            _atomic_write_json_0600(self.world_json_path, self._world)

    def _save_persisted_state(self) -> None:
        payload = {
            "contract": GEM_COMPUTER_CONTRACT,
            "owner_name": self.owner_name,
            "root_dir": str(self.root_dir),
            "surface": self._surface,
            "theme": self._theme,
            "autonomy": self._autonomy,
            "active_file": self._active_file,
            "presence": dict(self._presence),
            "updated_at": _now_iso(),
            "constitutional": constitutional_metadata(),
        }
        _atomic_write_json_0600(self.state_path, payload)

    def jail_path(self, rel_path: str, *, allow_root: bool = False) -> Path:
        """Resolve `rel_path` strictly inside `self.root_dir`, rejecting traversal or symlink escapes."""
        raw = str(rel_path or "").strip()
        if not raw:
            if allow_root:
                return self.root_dir
            raise ValueError("Path must be a non-empty relative path inside GEM-Computer.")
        if "\x00" in raw:
            raise ValueError("Null byte not allowed in path.")
        cand = Path(raw)
        if cand.is_absolute():
            resolved = cand.resolve()
        else:
            resolved = (self.root_dir / cand).resolve()
        if not resolved.is_relative_to(self.root_dir):
            raise ValueError(f"Path escapes GEM-Computer root: {rel_path}")
        if resolved == self.root_dir and not allow_root:
            raise ValueError("Target path cannot be the GEM-Computer root directory itself.")
        # Prevent overwriting internal security ledger directly via generic file_write/delete
        if resolved == self.ledger_path or resolved == self.state_path:
            raise ValueError("Internal ledger and state files are append-only / kernel-managed.")
        return resolved

    def _rel_str(self, path: Path) -> str:
        return path.resolve().relative_to(self.root_dir).as_posix()

    # ------------------------------------------------------------------
    # Loop Breaker & Reversible Command Ledger
    # ------------------------------------------------------------------

    def _check_loop_breaker(self, verb: str, params: Mapping[str, Any]) -> tuple[bool, str]:
        now = time.monotonic()
        sig = hashlib.sha256(
            json.dumps({"v": verb, "p": params}, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()[:16]
        while self._loop_window and (now - self._loop_window[0][0]) > LOOP_WINDOW_SECONDS:
            self._loop_window.popleft()
        same_count = sum(1 for _t, v, s in self._loop_window if v == verb and s == sig)
        self._loop_window.append((now, verb, sig))
        if same_count >= LOOP_REPEAT_LIMIT:
            return False, (
                f"Loop breaker tripped: identical '{verb}' call repeated {same_count + 1} times "
                f"within {LOOP_WINDOW_SECONDS:.0f}s."
            )
        return True, "ok"

    def _record_command(
        self,
        *,
        actor: str,
        verb: str,
        summary: str,
        reversible: bool,
        before: dict[str, Any] | None,
        after: dict[str, Any] | None,
    ) -> dict[str, Any]:
        self._ledger_seq += 1
        rec: dict[str, Any] = {
            "cmd_id": f"cmd-{self._ledger_seq:04d}-{uuid.uuid4().hex[:6]}",
            "seq": self._ledger_seq,
            "ts": _now_iso(),
            "actor": _clean_text(actor or "ai", 32),
            "verb": str(verb),
            "summary": _clean_text(summary, 180),
            "reversible": bool(reversible),
            "before": copy.deepcopy(before) if before is not None else None,
            "after": copy.deepcopy(after) if after is not None else None,
            "prev_sha384": self._last_ledger_sha384,
        }
        rec["receipt_sha384"] = canonical_sha384(rec)
        self._last_ledger_sha384 = rec["receipt_sha384"]

        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(
            str(self.ledger_path),
            os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_CLOEXEC", 0),
            0o600,
        )
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=True, separators=(",", ":")) + "\n")

        if reversible and before is not None:
            self._undo_stack.append(rec)
            if len(self._undo_stack) > MAX_UNDO_DEPTH:
                self._undo_stack = self._undo_stack[-MAX_UNDO_DEPTH:]
        return rec

    def verify_ledger_chain(self) -> dict[str, Any]:
        """Verify SHA-384 hash-chain continuity across the entire command ledger."""
        if not self.ledger_path.is_file():
            return {"ok": True, "entries": 0, "verified": 0, "broken_at": None, "constitutional": constitutional_metadata()}
        prev = "0" * 96
        count = 0
        for idx, raw in enumerate(self.ledger_path.read_text(encoding="utf-8").splitlines(), start=1):
            if not raw.strip():
                continue
            count += 1
            rec = json.loads(raw)
            claimed_prev = str(rec.get("prev_sha384") or "")
            claimed_hash = str(rec.get("receipt_sha384") or "")
            body = {k: v for k, v in rec.items() if k != "receipt_sha384"}
            expected = canonical_sha384(body)
            if claimed_prev != prev or claimed_hash != expected:
                return {
                    "ok": False,
                    "entries": count,
                    "verified": count - 1,
                    "broken_at": idx,
                    "constitutional": constitutional_metadata(),
                }
            prev = claimed_hash
        return {
            "ok": True,
            "entries": count,
            "verified": count,
            "tail_sha384": prev,
            "broken_at": None,
            "constitutional": constitutional_metadata(),
        }

    def list_history(self, limit: int = 40) -> list[dict[str, Any]]:
        if not self.ledger_path.is_file():
            return []
        out: list[dict[str, Any]] = []
        for raw in self.ledger_path.read_text(encoding="utf-8").splitlines():
            if not raw.strip():
                continue
            try:
                rec = json.loads(raw)
                out.append(
                    {
                        "cmd_id": rec.get("cmd_id"),
                        "seq": rec.get("seq"),
                        "ts": rec.get("ts"),
                        "actor": rec.get("actor"),
                        "verb": rec.get("verb"),
                        "summary": rec.get("summary"),
                        "reversible": rec.get("reversible"),
                        "receipt_sha384": rec.get("receipt_sha384"),
                    }
                )
            except Exception:
                continue
        return out[-max(1, min(limit, MAX_LEDGER_VIEW)) :]

    def undo(self, *, actor: str = "human") -> dict[str, Any]:
        """Pop the most recent reversible command and restore its exact pre-mutation snapshot."""
        with self._lock:
            if not self._undo_stack:
                return {"ok": False, "error": "Nothing to undo.", "undo_depth": 0, "constitutional": constitutional_metadata()}
            rec = self._undo_stack.pop()
            before = rec.get("before") or {}
            kind = str(before.get("kind") or "")
            summary = f"Undid #{rec['seq']} ({rec['verb']}): {rec['summary']}"

            if kind == "file":
                target = self.jail_path(str(before["path"]))
                if before.get("existed"):
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(str(before.get("content") or ""), encoding="utf-8")
                else:
                    target.unlink(missing_ok=True)
                if before.get("active_file"):
                    self._active_file = str(before["active_file"])
            elif kind == "inbox":
                items = list(before.get("items") or [])
                self._save_inbox_items(items)
            elif kind == "presence":
                self._presence = dict(before.get("presence") or self._presence)
            elif kind == "autonomy":
                self._autonomy = str(before.get("autonomy") or "collaborator")
            elif kind == "surface":
                self._surface = str(before.get("surface") or "computer")
            elif kind == "theme":
                self._theme = str(before.get("theme") or "aurora")
            elif kind == "world":
                from .gem_commons_world import normalize_commons_state

                self._world = normalize_commons_state(before.get("world"), owner_name=self.owner_name)
                _atomic_write_json_0600(self.world_json_path, self._world)

            self._save_persisted_state()
            undo_rec = self._record_command(
                actor=actor,
                verb="undo",
                summary=summary,
                reversible=False,
                before=None,
                after={"undone_cmd_id": rec["cmd_id"], "undone_seq": rec["seq"]},
            )
            return {
                "ok": True,
                "undone": rec["cmd_id"],
                "summary": summary,
                "undo_depth": len(self._undo_stack),
                "receipt_sha384": undo_rec["receipt_sha384"],
                "state": self.snapshot_state(),
            }

    # ------------------------------------------------------------------
    # File Cabinet & Scratchpad Operations
    # ------------------------------------------------------------------

    def list_files(self, folder: str = "") -> list[dict[str, Any]]:
        with self._lock:
            base = self.jail_path(folder, allow_root=True) if folder else self.root_dir
            if not base.is_dir():
                return []
            items: list[dict[str, Any]] = []
            for p in sorted(base.rglob("*")):
                if p.is_symlink() or not p.is_file():
                    continue
                try:
                    resolved_p = p.resolve()
                    if not resolved_p.is_relative_to(self.root_dir):
                        continue
                    rel = resolved_p.relative_to(self.root_dir).as_posix()
                except (OSError, ValueError):
                    continue
                if rel.startswith("logs/") or "/." in f"/{rel}":
                    continue
                st = p.stat()
                top_folder = rel.split("/", 1)[0] if "/" in rel else "desk"
                items.append(
                    {
                        "path": rel,
                        "name": p.name,
                        "folder": top_folder,
                        "bytes": int(st.st_size),
                        "mtime": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "active": (rel == self._active_file),
                    }
                )
            items.sort(key=lambda x: (x["folder"], x["path"]))
            return items

    def read_file(self, rel_path: str) -> dict[str, Any]:
        with self._lock:
            p = self.jail_path(rel_path)
            if not p.is_file():
                return {"ok": False, "error": f"File not found: {rel_path}", "constitutional": constitutional_metadata()}
            raw = p.read_bytes()
            if len(raw) > MAX_FILE_BYTES:
                text = raw[:MAX_FILE_BYTES].decode("utf-8", "replace") + "\n...[truncated]..."
            else:
                text = raw.decode("utf-8", "replace")
            return {
                "ok": True,
                "path": self._rel_str(p),
                "bytes": len(raw),
                "sha384": hashlib.sha384(raw).hexdigest(),
                "content": text,
                "untrusted_data": True,
                "constitutional": constitutional_metadata(),
            }

    def open_file(self, rel_path: str, *, actor: str = "ai") -> dict[str, Any]:
        with self._lock:
            res = self.read_file(rel_path)
            if not res.get("ok"):
                return res
            self._active_file = str(res["path"])
            self._presence["focus_app"] = "notes"
            self._presence["activity"] = f"Opened {self._active_file} in Scratchpad."
            self._presence["updated_at"] = _now_iso()
            self._save_persisted_state()
            return {**res, "active_file": self._active_file, "actor": actor}

    def write_file(
        self,
        rel_path: str,
        content: str,
        *,
        append: bool = False,
        actor: str = "ai",
        open_in_editor: bool = True,
    ) -> dict[str, Any]:
        with self._lock:
            p = self.jail_path(rel_path)
            if actor == "ai" and self._autonomy == "executor":
                return {
                    "ok": False,
                    "error": "Autonomy mode is 'executor' (draft-only). Switch to Reviewer, Collaborator, or Governor to allow AI file writes.",
                    "constitutional": constitutional_metadata(),
                }
            new_text = str(content or "").replace("\u2014", "-")
            if len(new_text.encode("utf-8")) > MAX_FILE_BYTES:
                return {"ok": False, "error": f"Content exceeds {MAX_FILE_BYTES} B limit.", "constitutional": constitutional_metadata()}

            existed = p.is_file()
            prev_content = p.read_text(encoding="utf-8", errors="replace") if existed else ""
            final_text = (prev_content + ("\n" if prev_content and not prev_content.endswith("\n") else "") + new_text) if append else new_text
            before = {
                "kind": "file",
                "path": self._rel_str(p),
                "existed": existed,
                "content": prev_content,
                "active_file": self._active_file,
            }
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(final_text, encoding="utf-8")
            rel = self._rel_str(p)
            if open_in_editor:
                self._active_file = rel
            self._presence["focus_app"] = "notes"
            self._presence["activity"] = f"{'Appended to' if append else 'Wrote'} {rel} ({len(final_text)} chars)."
            self._presence["updated_at"] = _now_iso()
            self._save_persisted_state()

            rec = self._record_command(
                actor=actor,
                verb="file_append" if append else "file_write",
                summary=f"{'Append' if append else 'Write'} {rel} ({len(final_text)} chars)",
                reversible=True,
                before=before,
                after={"path": rel, "bytes": len(final_text.encode("utf-8"))},
            )
            return {
                "ok": True,
                "path": rel,
                "bytes": len(final_text.encode("utf-8")),
                "active_file": self._active_file,
                "cmd_id": rec["cmd_id"],
                "receipt_sha384": rec["receipt_sha384"],
                "constitutional": constitutional_metadata(),
            }

    def delete_file(self, rel_path: str, *, actor: str = "ai") -> dict[str, Any]:
        with self._lock:
            p = self.jail_path(rel_path)
            if actor == "ai" and self._autonomy in ("executor", "reviewer"):
                return {
                    "ok": False,
                    "error": f"Autonomy mode '{self._autonomy}' blocks direct AI file deletion.",
                    "constitutional": constitutional_metadata(),
                }
            if not p.is_file():
                return {"ok": False, "error": f"File not found: {rel_path}", "constitutional": constitutional_metadata()}
            prev = p.read_text(encoding="utf-8", errors="replace")
            rel = self._rel_str(p)
            before = {
                "kind": "file",
                "path": rel,
                "existed": True,
                "content": prev,
                "active_file": self._active_file,
            }
            p.unlink()
            if self._active_file == rel:
                self._active_file = "notes/scratchpad.md"
            self._save_persisted_state()
            rec = self._record_command(
                actor=actor,
                verb="file_delete",
                summary=f"Delete {rel} (recoverable via Undo)",
                reversible=True,
                before=before,
                after={"path": rel, "deleted": True},
            )
            return {
                "ok": True,
                "deleted": rel,
                "cmd_id": rec["cmd_id"],
                "receipt_sha384": rec["receipt_sha384"],
                "constitutional": constitutional_metadata(),
            }

    # ------------------------------------------------------------------
    # Human <-> AI Asynchronous Inbox & Outbox
    # ------------------------------------------------------------------

    def _load_inbox_items(self) -> list[dict[str, Any]]:
        if not self.inbox_json_path.is_file():
            return []
        try:
            data = json.loads(self.inbox_json_path.read_text(encoding="utf-8"))
            items = data.get("items")
            return list(items) if isinstance(items, list) else []
        except Exception:
            return []

    def _save_inbox_items(self, items: list[dict[str, Any]]) -> None:
        trimmed = items[-80:]
        payload: dict[str, Any] = {
            "contract": GEM_COMPUTER_CONTRACT,
            "updated_at": _now_iso(),
            "items": trimmed,
            "constitutional": constitutional_metadata(),
        }
        payload["inbox_sha384"] = canonical_sha384(payload)
        _atomic_write_json_0600(self.inbox_json_path, payload)
        self._sync_inbox_markdown(trimmed)

    def _sync_inbox_markdown(self, items: Sequence[Mapping[str, Any]]) -> None:
        in_lines = ["# GEM Computer Inbox (Human -> AI Desk Notes)\n"]
        out_lines = ["# GEM Computer Outbox (AI -> Human Artifacts & Replies)\n"]
        for it in reversed(items):
            line = f"- **[{it.get('id')}] ({it.get('status')}) {it.get('author')}:** {it.get('text')}"
            if it.get("reply"):
                line += f"\n  - *Reply:* {it.get('reply')}"
            if it.get("direction") == "outbox":
                out_lines.append(line)
            else:
                in_lines.append(line)
        self.inbox_md_path.write_text("\n".join(in_lines) + "\n", encoding="utf-8")
        self.outbox_md_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")

    def inbox_list(self, *, status: str = "", limit: int = 40) -> list[dict[str, Any]]:
        with self._lock:
            items = self._load_inbox_items()
            if status:
                items = [x for x in items if str(x.get("status") or "") == status]
            return items[-max(1, min(limit, 80)) :]

    def inbox_drop(self, text: str, *, author: str = "You", direction: str = "inbox") -> dict[str, Any]:
        with self._lock:
            clean = _clean_text(text, 400)
            if not clean:
                return {"ok": False, "error": "Note text cannot be empty.", "constitutional": constitutional_metadata()}
            items = self._load_inbox_items()
            before = {"kind": "inbox", "items": copy.deepcopy(items)}
            item = {
                "id": f"msg-{uuid.uuid4().hex[:8]}",
                "direction": "outbox" if direction == "outbox" else "inbox",
                "author": _clean_text(author, 32) or "You",
                "status": "open",
                "text": clean,
                "reply": "",
                "created_at": _now_iso(),
                "updated_at": _now_iso(),
            }
            items.append(item)
            self._save_inbox_items(items)
            self._presence["focus_app"] = "inbox"
            self._presence["activity"] = (
                f"Posted to Outbox: {clean[:64]}" if item["direction"] == "outbox" else f"New note from {item['author']}: {clean[:64]}"
            )
            self._presence["updated_at"] = _now_iso()
            self._save_persisted_state()
            rec = self._record_command(
                actor="ai" if item["direction"] == "outbox" else "human",
                verb="outbox_post" if item["direction"] == "outbox" else "inbox_drop",
                summary=f"{item['direction'].title()} ({item['author']}): {clean[:80]}",
                reversible=True,
                before=before,
                after={"id": item["id"]},
            )
            return {"ok": True, "item": item, "cmd_id": rec["cmd_id"], "receipt_sha384": rec["receipt_sha384"], "constitutional": constitutional_metadata()}

    def inbox_reply(self, item_id: str, reply_text: str, *, resolve: bool = True, actor: str = "ai") -> dict[str, Any]:
        with self._lock:
            clean = _clean_text(reply_text, 400)
            items = self._load_inbox_items()
            before = {"kind": "inbox", "items": copy.deepcopy(items)}
            target = None
            for it in items:
                if str(it.get("id")) == str(item_id):
                    target = it
                    break
            if target is None:
                return {"ok": False, "error": f"Inbox item '{item_id}' not found.", "constitutional": constitutional_metadata()}
            if clean:
                target["reply"] = clean
            if resolve:
                target["status"] = "resolved"
            target["updated_at"] = _now_iso()
            self._save_inbox_items(items)
            self._presence["focus_app"] = "inbox"
            self._presence["activity"] = f"Replied to {item_id}: {clean[:64]}" if clean else f"Resolved {item_id}"
            self._presence["updated_at"] = _now_iso()
            self._save_persisted_state()
            rec = self._record_command(
                actor=actor,
                verb="inbox_reply" if clean else "inbox_resolve",
                summary=f"Reply {item_id}: {clean[:72]}" if clean else f"Resolve {item_id}",
                reversible=True,
                before=before,
                after={"id": item_id, "status": target["status"]},
            )
            return {"ok": True, "item": target, "cmd_id": rec["cmd_id"], "receipt_sha384": rec["receipt_sha384"], "constitutional": constitutional_metadata()}

    # ------------------------------------------------------------------
    # Presence, Surface, Theme & Autonomy Controls
    # ------------------------------------------------------------------

    def say(self, text: str, *, state: str = "working", focus_app: str = "", actor: str = "ai") -> dict[str, Any]:
        with self._lock:
            before = {"kind": "presence", "presence": copy.deepcopy(self._presence)}
            clean = _clean_text(text, 240)
            if state in ("online", "working", "idle", "paused"):
                self._presence["state"] = state
            if focus_app:
                self._presence["focus_app"] = _clean_text(focus_app, 32)
            if clean:
                self._presence["activity"] = clean
                self._presence["last_thought"] = clean
            self._presence["updated_at"] = _now_iso()
            self._save_persisted_state()
            rec = self._record_command(
                actor=actor,
                verb="say",
                summary=f"Status [{self._presence['state']}]: {clean[:80]}",
                reversible=True,
                before=before,
                after={"presence": copy.deepcopy(self._presence)},
            )
            return {"ok": True, "presence": dict(self._presence), "cmd_id": rec["cmd_id"], "constitutional": constitutional_metadata()}

    def set_autonomy(self, mode: str, *, actor: str = "human") -> dict[str, Any]:
        with self._lock:
            m = str(mode or "").strip().lower()
            if m not in AUTONOMY_MODES:
                return {"ok": False, "error": f"Invalid autonomy mode '{mode}'. Choose from {AUTONOMY_MODES}.", "constitutional": constitutional_metadata()}
            before = {"kind": "autonomy", "autonomy": self._autonomy}
            self._autonomy = m
            self._presence["activity"] = f"Autonomy set to {AUTONOMY_LABELS[m]}."
            self._presence["updated_at"] = _now_iso()
            self._save_persisted_state()
            rec = self._record_command(
                actor=actor,
                verb="set_autonomy",
                summary=f"Autonomy -> {m}",
                reversible=True,
                before=before,
                after={"autonomy": m},
            )
            return {"ok": True, "autonomy": m, "label": AUTONOMY_LABELS[m], "cmd_id": rec["cmd_id"], "constitutional": constitutional_metadata()}

    def set_surface(self, surface: str, *, actor: str = "ai") -> dict[str, Any]:
        with self._lock:
            s = str(surface or "").strip().lower()
            if s not in VALID_SURFACES:
                return {"ok": False, "error": f"Invalid surface '{surface}'.", "constitutional": constitutional_metadata()}
            before = {"kind": "surface", "surface": self._surface}
            self._surface = s
            self._presence["focus_app"] = s
            self._presence["activity"] = f"Switched desktop surface -> {s}."
            self._presence["updated_at"] = _now_iso()
            self._save_persisted_state()
            rec = self._record_command(
                actor=actor,
                verb="set_surface",
                summary=f"Surface -> {s}",
                reversible=True,
                before=before,
                after={"surface": s},
            )
            return {"ok": True, "surface": s, "cmd_id": rec["cmd_id"], "constitutional": constitutional_metadata()}

    def set_theme(self, theme: str, *, actor: str = "ai") -> dict[str, Any]:
        with self._lock:
            t = str(theme or "").strip().lower()
            if t not in ("aurora", "obsidian", "classic", "ruby"):
                return {"ok": False, "error": f"Invalid theme '{theme}'.", "constitutional": constitutional_metadata()}
            before = {"kind": "theme", "theme": self._theme}
            self._theme = t
            self._presence["activity"] = f"Switched GEM Computer palette -> {t}."
            self._presence["updated_at"] = _now_iso()
            self._save_persisted_state()
            rec = self._record_command(
                actor=actor,
                verb="set_theme",
                summary=f"Palette -> {t}",
                reversible=True,
                before=before,
                after={"theme": t},
            )
            return {"ok": True, "theme": t, "cmd_id": rec["cmd_id"], "constitutional": constitutional_metadata()}

    # ------------------------------------------------------------------
    # GEM Commons Explorable Spatial World (`~/GEM-Computer/world/`)
    # ------------------------------------------------------------------

    def _persist_world_locked(self) -> None:
        self._world["updated_at"] = _now_iso()
        self._world["constitutional"] = constitutional_metadata()
        body = {k: v for k, v in self._world.items() if k != "world_sha384"}
        self._world["world_sha384"] = canonical_sha384(body)
        _atomic_write_json_0600(self.world_json_path, self._world)

    def _check_world_discoveries_locked(self) -> list[str]:
        from .gem_commons_world import COMMONS_LANDMARKS, DISCOVERY_RADIUS, dist_xy

        discovered = list(self._world.get("discovered_zones") or [])
        newly: list[str] = []
        hx, hy = float(self._world["human"]["x"]), float(self._world["human"]["y"])
        ax, ay = float(self._world["ai"]["x"]), float(self._world["ai"]["y"])
        for lm in COMMONS_LANDMARKS:
            lid = str(lm["id"])
            if lid in discovered:
                continue
            if min(dist_xy(hx, hy, lm["x"], lm["y"]), dist_xy(ax, ay, lm["x"], lm["y"])) <= DISCOVERY_RADIUS:
                discovered.append(lid)
                newly.append(lid)
                ev = list(self._world.get("event_log") or [])
                ev.append({"ts": _now_iso(), "actor": "world", "kind": "discover", "text": f"Uncovered {lm['name']}!"})
                self._world["event_log"] = ev[-40:]
        if newly:
            self._world["discovered_zones"] = discovered
        return newly

    def world_state(self) -> dict[str, Any]:
        from .gem_commons_world import MEETUP_RADIUS, dist_xy, nearest_landmark

        with self._lock:
            st = copy.deepcopy(self._world)
            hu = st["human"]
            ai = st["ai"]
            d = round(dist_xy(hu["x"], hu["y"], ai["x"], ai["y"]), 1)
            hlm = nearest_landmark(hu["x"], hu["y"])
            alm = nearest_landmark(ai["x"], ai["y"])
            st["pair_distance"] = d
            st["meetup_active"] = bool(d <= MEETUP_RADIUS)
            st["human_landmark"] = hlm["id"] if hlm else ""
            st["ai_landmark"] = alm["id"] if alm else ""
            return st

    def world_set_human_target(self, x: float, y: float) -> dict[str, Any]:
        from .gem_commons_world import clamp_world_xy

        with self._lock:
            tx, ty = clamp_world_xy(x, y)
            self._world["human"]["target_x"] = round(tx, 1)
            self._world["human"]["target_y"] = round(ty, 1)
            return self.world_state()

    def world_set_ai_mode(self, mode: str) -> dict[str, Any]:
        with self._lock:
            m = str(mode or "greet").strip().lower()
            if m in ("greet", "follow", "explore", "idle"):
                self._world["ai"]["mode"] = m
                self._persist_world_locked()
            return self.world_state()

    def world_human_say(self, text: str) -> dict[str, Any]:
        with self._lock:
            clean = _clean_text(text, 180)
            if clean:
                self._world["human"]["speech"] = clean
                self._world["human"]["speech_ts"] = time.time()
                ev = list(self._world.get("event_log") or [])
                ev.append({"ts": _now_iso(), "actor": "You", "kind": "say", "text": clean})
                self._world["event_log"] = ev[-40:]
                self._persist_world_locked()
            return self.world_state()

    def world_step_positions(
        self,
        hx: float,
        hy: float,
        htx: float,
        hty: float,
        h_head: float,
        ax: float,
        ay: float,
        atx: float,
        aty: float,
        a_head: float,
        *,
        persist: bool = False,
    ) -> list[str]:
        from .gem_commons_world import clamp_world_xy

        with self._lock:
            hx, hy = clamp_world_xy(hx, hy)
            htx, hty = clamp_world_xy(htx, hty)
            ax, ay = clamp_world_xy(ax, ay)
            atx, aty = clamp_world_xy(atx, aty)
            self._world["human"].update({"x": round(hx, 1), "y": round(hy, 1), "target_x": round(htx, 1), "target_y": round(hty, 1), "heading": round(h_head, 3)})
            self._world["ai"].update({"x": round(ax, 1), "y": round(ay, 1), "target_x": round(atx, 1), "target_y": round(aty, 1), "heading": round(a_head, 3)})
            newly = self._check_world_discoveries_locked()
            if persist or newly:
                self._persist_world_locked()
            return newly

    def world_move(
        self,
        *,
        x: float | None = None,
        y: float | None = None,
        landmark: str = "",
        to_human: bool = False,
        instant: bool = False,
        actor: str = "ai",
    ) -> dict[str, Any]:
        import math
        from .gem_commons_world import LANDMARKS_BY_ID, clamp_world_xy

        with self._lock:
            before = {"kind": "world", "world": copy.deepcopy(self._world)}
            hu = self._world["human"]
            ai = self._world["ai"]
            dest_label = ""
            if to_human:
                ang = math.atan2(float(ai["y"]) - float(hu["y"]), float(ai["x"]) - float(hu["x"]))
                tx, ty = clamp_world_xy(float(hu["x"]) + math.cos(ang) * 96.0, float(hu["y"]) + math.sin(ang) * 96.0)
                dest_label = "beside explorer"
            elif landmark:
                lm_key = str(landmark).strip().lower()
                if lm_key not in LANDMARKS_BY_ID:
                    return {"ok": False, "error": f"Unknown landmark '{landmark}'. Choose from {sorted(LANDMARKS_BY_ID)}.", "constitutional": constitutional_metadata()}
                lm = LANDMARKS_BY_ID[lm_key]
                tx, ty = clamp_world_xy(float(lm["x"]) + 62.0, float(lm["y"]) + 24.0)
                dest_label = lm["name"]
            elif x is not None and y is not None:
                tx, ty = clamp_world_xy(float(x), float(y))
                dest_label = f"({int(tx)}, {int(ty)})"
            else:
                return {"ok": False, "error": "Provide x & y, landmark, or to_human=True.", "constitutional": constitutional_metadata()}

            ai["target_x"] = round(tx, 1)
            ai["target_y"] = round(ty, 1)
            if instant:
                ai["x"] = round(tx, 1)
                ai["y"] = round(ty, 1)
            ai["heading"] = round(math.atan2(ty - float(ai["y"]), tx - float(ai["x"])), 3)
            newly = self._check_world_discoveries_locked()
            self._persist_world_locked()
            self._presence["focus_app"] = "explore"
            self._presence["activity"] = f"Gliding across GEM Commons to {dest_label}."
            self._presence["updated_at"] = _now_iso()
            self._save_persisted_state()
            rec = self._record_command(
                actor=actor,
                verb="world_move",
                summary=f"Commons move -> {dest_label}",
                reversible=True,
                before=before,
                after={"target_x": ai["target_x"], "target_y": ai["target_y"], "discovered": newly},
            )
            return {"ok": True, "world": self.world_state(), "discovered": newly, "cmd_id": rec["cmd_id"], "receipt_sha384": rec["receipt_sha384"], "constitutional": constitutional_metadata()}

    def world_wave(self, *, who: str = "ai", text: str = "Hi!", actor: str = "ai") -> dict[str, Any]:
        with self._lock:
            role = "human" if str(who or "ai").strip().lower() in ("human", "you", "user") else "ai"
            before = {"kind": "world", "world": copy.deepcopy(self._world)}
            now_w = time.time()
            clean = _clean_text(text or "Hi!", 180)
            self._world[role]["wave_ts"] = now_w
            if clean:
                self._world[role]["speech"] = clean
                self._world[role]["speech_ts"] = now_w
            ev = list(self._world.get("event_log") or [])
            ev.append({"ts": _now_iso(), "actor": self._world[role]["name"], "kind": "wave", "text": clean})
            self._world["event_log"] = ev[-40:]
            self._persist_world_locked()
            if role == "ai":
                self._presence["focus_app"] = "explore"
                self._presence["activity"] = f"Waved hi in GEM Commons: {clean[:72]}"
                self._presence["updated_at"] = _now_iso()
                self._save_persisted_state()
            rec = self._record_command(
                actor=actor,
                verb="world_wave",
                summary=f"Commons wave ({role}): {clean[:72]}",
                reversible=True,
                before=before,
                after={"who": role, "text": clean},
            )
            return {"ok": True, "world": self.world_state(), "cmd_id": rec["cmd_id"], "receipt_sha384": rec["receipt_sha384"], "constitutional": constitutional_metadata()}

    def world_say(self, text: str, *, actor: str = "ai") -> dict[str, Any]:
        with self._lock:
            clean = _clean_text(text, 180)
            if not clean:
                return {"ok": False, "error": "Speech text cannot be empty.", "constitutional": constitutional_metadata()}
            before = {"kind": "world", "world": copy.deepcopy(self._world)}
            self._world["ai"]["speech"] = clean
            self._world["ai"]["speech_ts"] = time.time()
            ev = list(self._world.get("event_log") or [])
            ev.append({"ts": _now_iso(), "actor": self.owner_name, "kind": "say", "text": clean})
            self._world["event_log"] = ev[-40:]
            self._persist_world_locked()
            self._presence["focus_app"] = "explore"
            self._presence["activity"] = f"Commons: {clean[:84]}"
            self._presence["updated_at"] = _now_iso()
            self._save_persisted_state()
            rec = self._record_command(
                actor=actor,
                verb="world_say",
                summary=f"Commons say: {clean[:76]}",
                reversible=True,
                before=before,
                after={"text": clean},
            )
            return {"ok": True, "world": self.world_state(), "cmd_id": rec["cmd_id"], "receipt_sha384": rec["receipt_sha384"], "constitutional": constitutional_metadata()}

    def world_meet(self, *, text: str = "Hi! Great meeting up here in GEM Commons!", instant: bool = False, actor: str = "ai") -> dict[str, Any]:
        import math
        from .gem_commons_world import clamp_world_xy

        with self._lock:
            before = {"kind": "world", "world": copy.deepcopy(self._world)}
            hu = self._world["human"]
            ai = self._world["ai"]
            dx = float(ai["x"]) - float(hu["x"])
            dy = float(ai["y"]) - float(hu["y"])
            ang = math.atan2(dy, dx) if (abs(dx) > 1.0 or abs(dy) > 1.0) else 0.0
            tx, ty = clamp_world_xy(float(hu["x"]) + math.cos(ang) * 102.0, float(hu["y"]) + math.sin(ang) * 102.0)
            ai["target_x"] = round(tx, 1)
            ai["target_y"] = round(ty, 1)
            if instant:
                ai["x"] = round(tx, 1)
                ai["y"] = round(ty, 1)
            ai["heading"] = round(math.atan2(float(hu["y"]) - ty, float(hu["x"]) - tx), 3)
            now_w = time.time()
            clean = _clean_text(text or "Hi! Great meeting up here in GEM Commons!", 180)
            ai["speech"] = clean
            ai["speech_ts"] = now_w
            ai["wave_ts"] = now_w
            self._world["meetup_count"] = int(self._world.get("meetup_count") or 0) + 1
            ev = list(self._world.get("event_log") or [])
            ev.append({"ts": _now_iso(), "actor": self.owner_name, "kind": "meetup", "text": clean})
            self._world["event_log"] = ev[-40:]
            self._check_world_discoveries_locked()
            self._persist_world_locked()
            self._presence["state"] = "online"
            self._presence["focus_app"] = "explore"
            self._presence["activity"] = f"Met up in GEM Commons: {clean[:72]}"
            self._presence["updated_at"] = _now_iso()
            self._save_persisted_state()
            rec = self._record_command(
                actor=actor,
                verb="world_meet",
                summary=f"Commons meetup #{self._world['meetup_count']}: {clean[:64]}",
                reversible=True,
                before=before,
                after={"target_x": ai["target_x"], "target_y": ai["target_y"], "meetup_count": self._world["meetup_count"]},
            )
            return {"ok": True, "world": self.world_state(), "cmd_id": rec["cmd_id"], "receipt_sha384": rec["receipt_sha384"], "constitutional": constitutional_metadata()}

    def world_add_beacon(
        self,
        title: str,
        note: str = "",
        *,
        x: float | None = None,
        y: float | None = None,
        author: str = "",
        kind: str = "beacon",
        actor: str = "ai",
    ) -> dict[str, Any]:
        from .gem_commons_world import MAX_BEACONS, clamp_world_xy

        with self._lock:
            clean_t = _clean_text(title, 48)
            if not clean_t:
                return {"ok": False, "error": "Beacon title cannot be empty.", "constitutional": constitutional_metadata()}
            before = {"kind": "world", "world": copy.deepcopy(self._world)}
            ref = self._world["human"] if actor == "human" else self._world["ai"]
            bx, by = clamp_world_xy(
                float(x) if x is not None else float(ref["x"]),
                float(y) if y is not None else float(ref["y"]),
            )
            k_norm = str(kind or "beacon").strip().lower()
            if k_norm not in ("beacon", "spark", "portal", "note"):
                k_norm = "beacon"
            bcn = {
                "id": f"bcn-{uuid.uuid4().hex[:6]}",
                "title": clean_t,
                "note": _clean_text(note, 200),
                "author": _clean_text(author or ("You" if actor == "human" else self.owner_name), 32),
                "kind": k_norm,
                "x": round(bx, 1),
                "y": round(by, 1),
                "created_at": _now_iso(),
            }
            beacons = list(self._world.get("beacons") or [])
            beacons.append(bcn)
            self._world["beacons"] = beacons[-MAX_BEACONS:]
            ev = list(self._world.get("event_log") or [])
            ev.append({"ts": _now_iso(), "actor": bcn["author"], "kind": "beacon", "text": f"Planted '{clean_t}' at ({int(bx)}, {int(by)})"})
            self._world["event_log"] = ev[-40:]
            self._persist_world_locked()
            rec = self._record_command(
                actor=actor,
                verb="world_beacon",
                summary=f"Planted beacon '{clean_t}' ({int(bx)}, {int(by)})",
                reversible=True,
                before=before,
                after={"beacon": bcn},
            )
            return {"ok": True, "beacon": bcn, "world": self.world_state(), "cmd_id": rec["cmd_id"], "receipt_sha384": rec["receipt_sha384"], "constitutional": constitutional_metadata()}

    # ------------------------------------------------------------------
    # Session-Isolated Command Execution & Race-Safe -pgid Cancellation
    # ------------------------------------------------------------------

    def list_terminal_history(self, limit: int = 30) -> list[dict[str, Any]]:
        if not self.terminal_log_path.is_file():
            return []
        out: list[dict[str, Any]] = []
        for raw in self.terminal_log_path.read_text(encoding="utf-8").splitlines():
            if not raw.strip():
                continue
            try:
                out.append(json.loads(raw))
            except Exception:
                continue
        return out[-max(1, min(limit, MAX_TERMINAL_LOG)) :]

    def _append_terminal_record(self, rec: Mapping[str, Any]) -> None:
        self.terminal_log_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(
            str(self.terminal_log_path),
            os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_CLOEXEC", 0),
            0o600,
        )
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=True, separators=(",", ":")) + "\n")

    def stop_active_command(self, *, req_id: str = "", actor: str = "human") -> dict[str, Any]:
        """Interrupt active command's entire process group (`-pgid`) and mark request ID cancelled."""
        killed_pgid: int | None = None
        with self._cmd_lock:
            if req_id:
                self._cancelled_req_ids.add(str(req_id))
            elif self._active_req_id:
                self._cancelled_req_ids.add(self._active_req_id)
            pgid = self._active_pgid
            if pgid is not None:
                killed_pgid = pgid
                try:
                    os.killpg(pgid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                except PermissionError:
                    pass
        if killed_pgid is not None:
            time.sleep(0.15)
            try:
                os.killpg(killed_pgid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        with self._lock:
            self._presence["state"] = "paused"
            self._presence["progress"] = None
            self._presence["activity"] = (
                f"Stopped active command process group (-{killed_pgid})." if killed_pgid else "Paused AI activity (no command running)."
            )
            self._presence["updated_at"] = _now_iso()
            self._save_persisted_state()
        return {
            "ok": True,
            "stopped_pgid": killed_pgid,
            "req_id": req_id,
            "actor": actor,
            "constitutional": constitutional_metadata(),
        }

    def run_command(
        self,
        cmd: str,
        *,
        cwd_rel: str = "",
        timeout_s: float = 15.0,
        actor: str = "ai",
        req_id: str = "",
        human_approved: bool = False,
    ) -> dict[str, Any]:
        """Execute one command in a fresh setsid() process group with scrubbed env inside ~/GEM-Computer."""
        if actor == "ai" and self._autonomy == "executor" and not human_approved:
            return {
                "ok": False,
                "error": "Autonomy mode is 'executor'. Switch to Reviewer, Collaborator, or Governor to allow AI shell commands.",
                "constitutional": constitutional_metadata(),
            }
        allowed, reason = check_command_policy(cmd)
        if not allowed:
            return {"ok": False, "error": reason, "blocked": True, "constitutional": constitutional_metadata()}

        try:
            run_cwd = self.jail_path(cwd_rel, allow_root=True) if cwd_rel else self.root_dir
            if not run_cwd.is_dir():
                return {"ok": False, "error": f"Working directory not found: {cwd_rel}", "constitutional": constitutional_metadata()}
        except ValueError as exc:
            return {"ok": False, "error": str(exc), "constitutional": constitutional_metadata()}

        eff_timeout = max(1.0, min(float(timeout_s or 15.0), 60.0))
        rid = str(req_id or f"exec-{uuid.uuid4().hex[:8]}")
        with self._cmd_lock:
            if rid in self._cancelled_req_ids:
                return {"ok": False, "cancelled": True, "req_id": rid, "error": "Request was cancelled before start.", "constitutional": constitutional_metadata()}

        with self._lock:
            self._presence["state"] = "working"
            self._presence["focus_app"] = "terminal"
            self._presence["activity"] = f"Running: {_clean_text(cmd, 84)}"
            self._presence["progress"] = {"label": _clean_text(cmd, 48), "fraction": None}
            self._presence["updated_at"] = _now_iso()
            self._save_persisted_state()

        t0 = time.monotonic()
        env = build_scrubbed_env(self.root_dir, mode=self._autonomy)
        stdout_s = ""
        stderr_s = ""
        rc = -1
        timed_out = False
        cancelled = False

        proc = subprocess.Popen(
            ["/bin/bash", "-lc", str(cmd)],
            cwd=str(run_cwd),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            close_fds=True,
            start_new_session=True,
        )
        pgid = proc.pid
        with self._cmd_lock:
            self._active_proc = proc
            self._active_pgid = pgid
            self._active_req_id = rid

        try:
            stdout_s, stderr_s = proc.communicate(timeout=eff_timeout)
            rc = int(proc.returncode or 0)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(pgid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
            time.sleep(0.15)
            try:
                os.killpg(pgid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            stdout_s, stderr_s = proc.communicate()
            rc = 124
        finally:
            with self._cmd_lock:
                cancelled = rid in self._cancelled_req_ids
                self._active_proc = None
                self._active_pgid = None
                self._active_req_id = ""

        dur_ms = round((time.monotonic() - t0) * 1000.0, 1)
        out_trim = (stdout_s or "")[-16_000:]
        err_trim = (stderr_s or "")[-8_000:]
        term_rec = {
            "req_id": rid,
            "ts": _now_iso(),
            "actor": _clean_text(actor, 32),
            "cwd": self._rel_str(run_cwd) if run_cwd != self.root_dir else ".",
            "cmd": str(cmd),
            "returncode": rc,
            "duration_ms": dur_ms,
            "timed_out": timed_out,
            "cancelled": cancelled,
            "stdout": out_trim,
            "stderr": err_trim,
            "untrusted_output": True,
        }
        self._append_terminal_record(term_rec)

        with self._lock:
            self._presence["state"] = "paused" if cancelled else "online"
            self._presence["progress"] = None
            status_tag = "CANCELLED" if cancelled else ("TIMEOUT" if timed_out else f"exit={rc}")
            self._presence["activity"] = f"Ran `{_clean_text(cmd, 56)}` ({status_tag}, {dur_ms:.0f}ms)"
            self._presence["updated_at"] = _now_iso()
            self._save_persisted_state()
            cmd_rec = self._record_command(
                actor=actor,
                verb="exec",
                summary=f"exec ({status_tag}): {_clean_text(cmd, 72)}",
                reversible=False,
                before=None,
                after={"returncode": rc, "duration_ms": dur_ms, "cwd": term_rec["cwd"]},
            )

        return {
            "ok": (rc == 0 and not timed_out and not cancelled),
            **term_rec,
            "cmd_id": cmd_rec["cmd_id"],
            "receipt_sha384": cmd_rec["receipt_sha384"],
            "constitutional": constitutional_metadata(),
        }

    # ------------------------------------------------------------------
    # State Snapshot, Read-Only MCP Resources & Unified Verb Dispatcher
    # ------------------------------------------------------------------

    def snapshot_state(self) -> dict[str, Any]:
        with self._lock:
            files = self.list_files()
            inbox = self.inbox_list(limit=30)
            term = self.list_terminal_history(limit=20)
            open_inbox = sum(1 for x in inbox if x.get("direction") == "inbox" and x.get("status") == "open")
            active_content = ""
            try:
                af = self.read_file(self._active_file)
                if af.get("ok"):
                    active_content = str(af.get("content") or "")
            except Exception:
                pass
            return {
                "contract": GEM_COMPUTER_CONTRACT,
                "owner_name": self.owner_name,
                "root_dir": str(self.root_dir),
                "surface": self._surface,
                "theme": self._theme,
                "autonomy": self._autonomy,
                "autonomy_label": AUTONOMY_LABELS.get(self._autonomy, self._autonomy),
                "active_file": self._active_file,
                "active_file_chars": len(active_content),
                "presence": dict(self._presence),
                "file_count": len(files),
                "open_inbox_count": open_inbox,
                "inbox_count": len(inbox),
                "terminal_count": len(term),
                "undo_depth": len(self._undo_stack),
                "ledger_seq": self._ledger_seq,
                "ledger_tail_sha384": self._last_ledger_sha384,
                "constitutional": constitutional_metadata(),
            }

    def read_resource(self, uri: str) -> dict[str, Any]:
        """Read-only MCP Resource provider (`gem://computer/*`)."""
        u = str(uri or "").strip().lower()
        if u in ("gem://computer/state", "state"):
            return {"ok": True, "uri": "gem://computer/state", "data": self.snapshot_state()}
        if u in ("gem://computer/files", "files"):
            return {"ok": True, "uri": "gem://computer/files", "data": self.list_files()}
        if u in ("gem://computer/inbox", "inbox"):
            return {"ok": True, "uri": "gem://computer/inbox", "data": self.inbox_list(limit=40)}
        if u in ("gem://computer/terminal/tail", "terminal"):
            return {"ok": True, "uri": "gem://computer/terminal/tail", "data": self.list_terminal_history(limit=25)}
        if u in ("gem://computer/history", "history"):
            return {"ok": True, "uri": "gem://computer/history", "data": self.list_history(limit=40)}
        if u in ("gem://computer/note", "note"):
            return {"ok": True, "uri": "gem://computer/note", "data": self.read_file(self._active_file)}
        if u in ("gem://computer/world", "world"):
            return {"ok": True, "uri": "gem://computer/world", "data": self.world_state()}
        return {"ok": False, "error": f"Unknown resource URI: {uri}"}

    def dispatch_verb(
        self,
        verb: str,
        params: Mapping[str, Any] | None = None,
        *,
        req_id: str = "",
        vdi_dispatcher: Callable[[str, Mapping[str, Any]], dict[str, Any]] | None = None,
        snapshot_handler: Callable[[str], dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        v = str(verb or "").strip().lower()
        p = dict(params or {})
        if v not in GEM_COMPUTER_VERBS:
            return {"ok": False, "error": f"Unknown verb '{v}'.", "allowed_verbs": sorted(GEM_COMPUTER_VERBS)}

        # Loop breaker applies to mutating verbs
        if v not in ("ping", "state", "resource", "file_list", "file_read", "inbox_list", "history", "verify_ledger", "stop", "cancel", "snapshot", "world_state"):
            ok_lb, lb_msg = self._check_loop_breaker(v, p)
            if not ok_lb:
                return {"ok": False, "loop_breaker_tripped": True, "error": lb_msg, "constitutional": constitutional_metadata()}

        actor = str(p.get("actor") or "ai")
        if v == "ping":
            return {
                "ok": True,
                "contract": GEM_COMPUTER_CONTRACT,
                "owner_name": self.owner_name,
                "root_dir": str(self.root_dir),
                "surface": self._surface,
                "theme": self._theme,
                "autonomy": self._autonomy,
                "constitutional": constitutional_metadata(),
            }
        if v == "state":
            return {"ok": True, "state": self.snapshot_state()}
        if v == "resource":
            return self.read_resource(str(p.get("uri") or "gem://computer/state"))
        if v == "say":
            return self.say(
                str(p.get("text") or ""),
                state=str(p.get("state") or "working"),
                focus_app=str(p.get("focus_app") or ""),
                actor=actor,
            )
        if v == "set_status":
            return self.say(
                str(p.get("activity") or p.get("text") or ""),
                state=str(p.get("state") or "online"),
                focus_app=str(p.get("focus_app") or ""),
                actor=actor,
            )
        if v == "set_autonomy":
            return self.set_autonomy(str(p.get("mode") or ""), actor=actor)
        if v == "set_surface":
            return self.set_surface(str(p.get("surface") or ""), actor=actor)
        if v == "set_theme":
            return self.set_theme(str(p.get("theme") or ""), actor=actor)
        if v == "file_list":
            return {"ok": True, "files": self.list_files(str(p.get("folder") or "")), "root_dir": str(self.root_dir)}
        if v == "file_read":
            return self.read_file(str(p.get("path") or self._active_file))
        if v == "open_file":
            return self.open_file(str(p.get("path") or self._active_file), actor=actor)
        if v == "file_write":
            return self.write_file(
                str(p.get("path") or self._active_file),
                str(p.get("content") or ""),
                append=False,
                actor=actor,
                open_in_editor=bool(p.get("open_in_editor", True)),
            )
        if v == "file_append":
            return self.write_file(
                str(p.get("path") or self._active_file),
                str(p.get("content") or ""),
                append=True,
                actor=actor,
                open_in_editor=bool(p.get("open_in_editor", True)),
            )
        if v == "file_delete":
            return self.delete_file(str(p.get("path") or ""), actor=actor)
        if v == "inbox_list":
            return {"ok": True, "items": self.inbox_list(status=str(p.get("status") or ""), limit=int(p.get("limit") or 40))}
        if v == "inbox_drop":
            return self.inbox_drop(str(p.get("text") or ""), author=str(p.get("author") or "You"), direction="inbox")
        if v == "outbox_post":
            return self.inbox_drop(str(p.get("text") or ""), author=str(p.get("author") or self.owner_name), direction="outbox")
        if v == "inbox_reply":
            return self.inbox_reply(
                str(p.get("id") or ""),
                str(p.get("reply") or p.get("text") or ""),
                resolve=bool(p.get("resolve", True)),
                actor=actor,
            )
        if v == "inbox_resolve":
            return self.inbox_reply(str(p.get("id") or ""), "", resolve=True, actor=actor)
        if v == "exec":
            return self.run_command(
                str(p.get("cmd") or ""),
                cwd_rel=str(p.get("cwd") or ""),
                timeout_s=float(p.get("timeout_s") or 15.0),
                actor=actor,
                req_id=req_id,
                human_approved=bool(p.get("human_approved", False)),
            )
        if v in ("stop", "cancel"):
            return self.stop_active_command(req_id=str(p.get("req_id") or ""), actor=actor)
        if v == "undo":
            return self.undo(actor=actor)
        if v == "history":
            return {"ok": True, "entries": self.list_history(limit=int(p.get("limit") or 40)), "undo_depth": len(self._undo_stack)}
        if v == "verify_ledger":
            return self.verify_ledger_chain()
        if v == "vdi_verb":
            if vdi_dispatcher is None:
                return {"ok": False, "error": "C99 AES+VDI dispatcher is not attached in headless mode."}
            sub_verb = str(p.get("vdi_verb") or p.get("sub_verb") or "state")
            sub_params = p.get("vdi_params") if isinstance(p.get("vdi_params"), Mapping) else {}
            return vdi_dispatcher(sub_verb, sub_params)
        if v == "snapshot":
            out_path = str(p.get("out") or (self.root_dir / "drawings" / "gem_computer_screen.png"))
            if snapshot_handler is None:
                return {"ok": False, "error": "GUI snapshot handler unavailable in headless mode."}
            return snapshot_handler(out_path)
        if v == "world_state":
            return {"ok": True, "world": self.world_state(), "constitutional": constitutional_metadata()}
        if v == "world_move":
            return self.world_move(
                x=float(p["x"]) if p.get("x") is not None else None,
                y=float(p["y"]) if p.get("y") is not None else None,
                landmark=str(p.get("landmark") or ""),
                to_human=bool(p.get("to_human", False)),
                instant=bool(p.get("instant", False)),
                actor=actor,
            )
        if v == "world_wave":
            return self.world_wave(
                who=str(p.get("who") or "ai"),
                text=str(p.get("text") or "Hi!"),
                actor=actor,
            )
        if v == "world_say":
            return self.world_say(str(p.get("text") or ""), actor=actor)
        if v == "world_meet":
            return self.world_meet(
                text=str(p.get("text") or "Hi! Great meeting up here in GEM Commons!"),
                instant=bool(p.get("instant", False)),
                actor=actor,
            )
        if v == "world_beacon":
            return self.world_add_beacon(
                str(p.get("title") or p.get("text") or "Discovery Beacon"),
                note=str(p.get("note") or ""),
                x=float(p["x"]) if p.get("x") is not None else None,
                y=float(p["y"]) if p.get("y") is not None else None,
                author=str(p.get("author") or ""),
                kind=str(p.get("kind") or "beacon"),
                actor=actor,
            )
        if v == "vtg_status":
            from .gem_vtg_telemetry import build_vtg_snapshot, read_vtg_bridge_state

            live = read_vtg_bridge_state()
            if live.get("ok") and live.get("live"):
                return {"ok": True, "source": "live_bridge", "vtg": live}
            return {"ok": True, "source": "fresh_snapshot", "vtg": build_vtg_snapshot()}
        if v == "vtg_cmd":
            from .gem_vtg_telemetry import send_vtg_bridge_command

            sub_act = str(p.get("action") or p.get("vtg_action") or "")
            sub_params = p.get("params") if isinstance(p.get("params"), Mapping) else {}
            return send_vtg_bridge_command(sub_act, sub_params, sender=f"gem_computer:{actor}")
        return {"ok": False, "error": f"Unhandled verb: {v}"}


# ---------------------------------------------------------------------------
# Owner-Only Atomic 0o600 AF_UNIX NDJSON RPC Server + SO_PEERCRED UID Gate
# ---------------------------------------------------------------------------


def _verify_peer_uid(conn: socket.socket) -> tuple[bool, int]:
    """Verify connecting AF_UNIX peer kernel UID equals our effective UID via SO_PEERCRED."""
    if not hasattr(socket, "SO_PEERCRED"):
        return True, os.geteuid()
    try:
        creds = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        _pid, uid, _gid = struct.unpack("3i", creds)
        return uid == os.geteuid(), int(uid)
    except OSError:
        return False, -1


class GemComputerRpcServer:
    """Atomic 0o600 + SOCK_CLOEXEC + SO_PEERCRED AF_UNIX NDJSON RPC server for GEM Computer."""

    def __init__(
        self,
        handler: Callable[[str, Mapping[str, Any], str], dict[str, Any]],
        *,
        socket_path: Path | None = None,
    ) -> None:
        self._handler = handler
        self.socket_path: Path = Path(socket_path) if socket_path is not None else default_computer_socket_path()
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def start(self) -> Path:
        self.socket_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.socket_path.parent, 0o700)
        except OSError:
            pass
        try:
            if self.socket_path.exists():
                self.socket_path.unlink()
        except OSError:
            pass

        sock_type = socket.SOCK_STREAM | getattr(socket, "SOCK_CLOEXEC", 0)
        sock = socket.socket(socket.AF_UNIX, sock_type)
        old_umask = os.umask(0o177)
        try:
            sock.bind(str(self.socket_path))
            os.chmod(self.socket_path, 0o600)
        finally:
            os.umask(old_umask)
        sock.listen(12)
        sock.settimeout(0.25)
        self._sock = sock
        self._stop.clear()
        self._thread = threading.Thread(target=self._serve_loop, name="gem-computer-rpc", daemon=True)
        self._thread.start()
        return self.socket_path

    def stop(self) -> None:
        self._stop.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None
        try:
            if self.socket_path.exists():
                self.socket_path.unlink()
        except OSError:
            pass

    def _handle_conn(self, conn: socket.socket) -> None:
        with conn:
            ok_uid, peer_uid = _verify_peer_uid(conn)
            if not ok_uid:
                try:
                    conn.sendall(
                        (
                            json.dumps({"ok": False, "error": f"Peer UID {peer_uid} rejected (owner-only socket)."})
                            + "\n"
                        ).encode("utf-8")
                    )
                except OSError:
                    pass
                return

            conn.settimeout(65.0)
            chunks: list[bytes] = []
            total = 0
            while total < MAX_RPC_BYTES:
                try:
                    data = conn.recv(4096)
                except OSError:
                    break
                if not data:
                    break
                chunks.append(data)
                total += len(data)
                if b"\n" in data:
                    break
            raw = b"".join(chunks).split(b"\n", 1)[0]
            req_id = ""
            try:
                req = json.loads(raw.decode("utf-8"))
                req_id = str(req.get("id") or "")
                verb = str(req.get("verb") or "")
                params = req.get("params") if isinstance(req.get("params"), Mapping) else {}
                resp = self._handler(verb, params, req_id)
                if req_id:
                    resp = {"id": req_id, **resp}
            except Exception as exc:
                resp = {"id": req_id, "ok": False, "error": f"RPC error: {exc}"}
            try:
                conn.sendall((json.dumps(resp, ensure_ascii=True, separators=(",", ":")) + "\n").encode("utf-8"))
            except OSError:
                pass

    def _serve_loop(self) -> None:
        while not self._stop.is_set() and self._sock is not None:
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            # Handle each connection on a short-lived worker thread so long `exec` never blocks `stop`/`cancel`/`ping`
            threading.Thread(target=self._handle_conn, args=(conn,), name="gem-computer-req", daemon=True).start()


def send_gem_computer_rpc(
    verb: str,
    params: Mapping[str, Any] | None = None,
    *,
    socket_path: Path | None = None,
    req_id: str = "",
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Send one ID-correlated NDJSON verb to Antigravity's live GEM Computer wallpaper daemon."""
    spath = Path(socket_path) if socket_path is not None else default_computer_socket_path()
    if not spath.exists():
        return {
            "ok": False,
            "live_socket": False,
            "error": f"Live GEM Computer wallpaper socket not found at {spath}. Start `gem-wallpaper` first.",
        }
    rid = req_id or f"req-{uuid.uuid4().hex[:8]}"
    payload = (
        json.dumps({"id": rid, "verb": str(verb), "params": dict(params or {})}, ensure_ascii=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")
    if len(payload) > MAX_RPC_BYTES:
        return {"ok": False, "error": "RPC payload exceeds 256 KiB cap."}
    try:
        sock_type = socket.SOCK_STREAM | getattr(socket, "SOCK_CLOEXEC", 0)
        with socket.socket(socket.AF_UNIX, sock_type) as s:
            s.settimeout(timeout)
            s.connect(str(spath))
            s.sendall(payload)
            s.shutdown(socket.SHUT_WR)
            buf = bytearray()
            while len(buf) < MAX_RPC_BYTES:
                part = s.recv(8192)
                if not part:
                    break
                buf.extend(part)
                if b"\n" in part:
                    break
        line = bytes(buf).split(b"\n", 1)[0].decode("utf-8", "replace")
        return json.loads(line) if line else {"ok": False, "error": "Empty RPC response."}
    except Exception as exc:
        return {"ok": False, "live_socket": False, "error": f"RPC call failed: {exc}"}


# ---------------------------------------------------------------------------
# Native GTK3 Peripheral-Awareness Workstation View (`GemAiComputerView`)
# ---------------------------------------------------------------------------

GEM_COMPUTER_CSS: str = """
/* Default: Aurora Chill (Super-Future Twilight Glass & Glacier Sky) */
.gem-comp-root {
    background: linear-gradient(155deg, #09111F 0%, #0E1B30 50%, #0F2032 100%);
    color: #EBF4FF;
}
.gem-comp-root.theme-obsidian {
    background: linear-gradient(155deg, #0B0D13 0%, #111622 100%);
    color: #F3F4F6;
}
.gem-comp-root.theme-classic {
    background: linear-gradient(155deg, #062529 0%, #0A373C 100%);
    color: #ECFEFF;
}
.gem-comp-root.theme-ruby {
    background: #0D0008;
    color: #FFE4E9;
}
.gem-comp-pane {
    background: alpha(#122036, 0.88);
    border: 1px solid alpha(#7DD3FC, 0.26);
    border-radius: 12px;
    margin: 7px;
}
.gem-comp-root.theme-obsidian .gem-comp-pane {
    background: alpha(#121621, 0.94);
    border: 1px solid alpha(#60A5FA, 0.34);
}
.gem-comp-root.theme-classic .gem-comp-pane {
    background: alpha(#0B3A3E, 0.92);
    border: 1px solid alpha(#22D3EE, 0.42);
}
.gem-comp-root.theme-ruby .gem-comp-pane {
    background: alpha(#19060C, 0.94);
    border: 1px solid alpha(#DC143C, 0.52);
    border-radius: 6px;
}
.gem-comp-pane-hdr {
    padding: 8px 14px;
    border-radius: 11px 11px 0 0;
    background: linear-gradient(95deg, alpha(#38BDF8, 0.16), alpha(#2DD4BF, 0.11), alpha(#A78BFA, 0.13));
    border-bottom: 1px solid alpha(#7DD3FC, 0.20);
}
.gem-comp-root.theme-obsidian .gem-comp-pane-hdr {
    background: linear-gradient(90deg, alpha(#172554, 0.82), alpha(#111827, 0.92));
    border-bottom: 1px solid alpha(#60A5FA, 0.28);
}
.gem-comp-root.theme-classic .gem-comp-pane-hdr {
    background: linear-gradient(90deg, alpha(#0F4C52, 0.95), alpha(#083344, 0.92));
    border-bottom: 1px solid alpha(#67E8F9, 0.30);
}
.gem-comp-root.theme-ruby .gem-comp-pane-hdr {
    border-radius: 5px 5px 0 0;
    background: linear-gradient(90deg, alpha(#4A0516, 0.95), alpha(#25040E, 0.92));
    border-bottom: 1px solid alpha(#FF6B9D, 0.32);
}
.gem-comp-pane-title {
    font-family: monospace;
    font-weight: 700;
    font-size: 12px;
    letter-spacing: 0.7px;
    color: #E0F2FE;
}
.gem-comp-root.theme-ruby .gem-comp-pane-title {
    color: #FFE4E9;
}
.gem-comp-status-pill {
    padding: 3px 10px;
    border-radius: 999px;
    font-family: monospace;
    font-size: 11px;
    font-weight: 700;
    background: alpha(#2DD4BF, 0.18);
    color: #99F6E4;
    border: 1px solid alpha(#2DD4BF, 0.50);
}
.gem-comp-status-working {
    background: alpha(#38BDF8, 0.20);
    color: #BAE6FD;
    border-color: alpha(#38BDF8, 0.55);
}
.gem-comp-status-paused {
    background: alpha(#FB7185, 0.20);
    color: #FECDD3;
    border-color: alpha(#FB7185, 0.55);
}
.gem-comp-mono {
    font-family: monospace;
    font-size: 12px;
    background: #0B1526;
    color: #E8F3FF;
}
.gem-comp-root.theme-obsidian .gem-comp-mono {
    background: #0D0F15;
    color: #E5E7EB;
}
.gem-comp-root.theme-classic .gem-comp-mono {
    background: #062528;
    color: #ECFEFF;
}
.gem-comp-root.theme-ruby .gem-comp-mono {
    background: #110308;
    color: #FFE4E9;
}
.gem-comp-console-text text {
    background-color: #0B1526;
    color: #E8F3FF;
}
.gem-comp-root.theme-obsidian .gem-comp-console-text text {
    background-color: #0D0F15;
    color: #E5E7EB;
}
.gem-comp-root.theme-classic .gem-comp-console-text text {
    background-color: #062528;
    color: #ECFEFF;
}
.gem-comp-root.theme-ruby .gem-comp-console-text text {
    background-color: #110308;
    color: #FFE4E9;
}
.gem-comp-surface {
    background-color: #0B1526;
    color: #E8F3FF;
}
.gem-comp-root.theme-obsidian .gem-comp-surface {
    background-color: #0D0F15;
    color: #E5E7EB;
}
.gem-comp-root.theme-classic .gem-comp-surface {
    background-color: #062528;
    color: #ECFEFF;
}
.gem-comp-root.theme-ruby .gem-comp-surface {
    background-color: #110308;
    color: #FFE4E9;
}
.gem-comp-surface row {
    background: transparent;
    border-bottom: 1px solid alpha(#7DD3FC, 0.10);
}
.gem-comp-surface row:selected,
.gem-comp-surface row:hover {
    background: alpha(#38BDF8, 0.16);
}
.gem-comp-root.theme-ruby .gem-comp-surface row {
    border-bottom: 1px solid alpha(#FF6B9D, 0.12);
}
.gem-comp-root.theme-ruby .gem-comp-surface row:selected,
.gem-comp-root.theme-ruby .gem-comp-surface row:hover {
    background: alpha(#DC143C, 0.24);
}
.gem-comp-card {
    padding: 9px 12px;
    margin: 4px 6px;
    border-radius: 10px;
    background: alpha(#162844, 0.78);
    border: 1px solid alpha(#7DD3FC, 0.22);
}
.gem-comp-root.theme-obsidian .gem-comp-card {
    background: alpha(#1E293B, 0.65);
    border: 1px solid alpha(#60A5FA, 0.24);
}
.gem-comp-root.theme-classic .gem-comp-card {
    background: alpha(#115E59, 0.55);
    border: 1px solid alpha(#5EEAD4, 0.26);
}
.gem-comp-root.theme-ruby .gem-comp-card {
    border-radius: 5px;
    background: alpha(#2F0612, 0.72);
    border: 1px solid alpha(#FF6B9D, 0.24);
}
.gem-comp-card-outbox {
    border-left: 3px solid #2DD4BF;
}
.gem-comp-card-inbox {
    border-left: 3px solid #38BDF8;
}
.gem-comp-root.theme-ruby .gem-comp-card-outbox {
    border-left: 3px solid #FF6B9D;
}
.gem-comp-muted {
    font-size: 11px;
    color: #94A3B8;
}
.gem-comp-root entry {
    background: alpha(#0E1B30, 0.92);
    color: #EBF4FF;
    border: 1px solid alpha(#7DD3FC, 0.26);
    border-radius: 8px;
    padding: 5px 10px;
}
.gem-comp-root entry:focus {
    border-color: #38BDF8;
}
.gem-comp-root notebook > header {
    background: alpha(#0D182B, 0.90);
    border-bottom: 1px solid alpha(#7DD3FC, 0.16);
}
.gem-comp-root notebook > header tab:checked {
    border-bottom: 2px solid #2DD4BF;
    color: #BAE6FD;
}
"""


class GemAiComputerView:
    """Interactive 2x2 GTK3 workstation for Antigravity's GEM Computer on the wallpaper layer."""

    def __init__(
        self,
        kernel: GemComputerKernel,
        *,
        spawn_pty: bool = True,
        on_surface_requested: Callable[[str], None] | None = None,
        on_theme_requested: Callable[[str], None] | None = None,
        on_state_updated: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk, GLib, Gtk, Pango

        self._Gtk = Gtk
        self._Gdk = Gdk
        self._GLib = GLib
        self._Pango = Pango
        self.kernel = kernel
        self._on_surface_requested = on_surface_requested
        self._on_theme_requested = on_theme_requested
        self._on_state_updated = on_state_updated
        self._folder_filter: str = ""
        self._editor_dirty: bool = False
        self._loading_editor: bool = False
        self._vte_term: Any = None
        self._vte_pid: int | None = None
        self._folder_btns: dict[str, Any] = {}

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.widget.get_style_context().add_class("gem-comp-root")
        self.widget.set_hexpand(True)
        self.widget.set_vexpand(True)

        # 2x2 Resizable Workstation Split (Top: Terminal + Scratchpad | Bottom: File Cabinet + Inbox/Ledger)
        v_paned = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        v_paned.set_wide_handle(True)
        top_paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        top_paned.set_wide_handle(True)
        bot_paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        bot_paned.set_wide_handle(True)

        top_paned.pack1(self._build_terminal_pane(spawn_pty=spawn_pty), True, False)
        top_paned.pack2(self._build_scratchpad_pane(), True, False)
        bot_paned.pack1(self._build_file_cabinet_pane(), True, False)
        bot_paned.pack2(self._build_inbox_ledger_pane(), True, False)

        v_paned.pack1(top_paned, True, False)
        v_paned.pack2(bot_paned, True, False)
        self.widget.pack_start(v_paned, True, True, 0)

        def _set_initial_splits() -> bool:
            alloc = self.widget.get_allocation()
            w = max(1000, int(alloc.width))
            h = max(620, int(alloc.height))
            top_paned.set_position(int(w * 0.50))
            bot_paned.set_position(int(w * 0.44))
            v_paned.set_position(int(h * 0.56))
            return False

        GLib.idle_add(_set_initial_splits)
        self.apply_theme_class(self.kernel._theme)
        self.refresh_from_kernel(force_editor=True)

    # ------------------------------------------------------------------
    # Pane 1: My Activity & Terminal (AI Console + Live Interactive VTE PTY)
    # ------------------------------------------------------------------

    def _build_terminal_pane(self, *, spawn_pty: bool) -> Any:
        Gtk = self._Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        box.get_style_context().add_class("gem-comp-pane")

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        hdr.get_style_context().add_class("gem-comp-pane-hdr")
        ttl = Gtk.Label(label="1. MY TERMINAL & LIVE ACTIVITY (~/GEM-Computer)", xalign=0.0)
        ttl.get_style_context().add_class("gem-comp-pane-title")
        hdr.pack_start(ttl, True, True, 0)

        self._state_pill = Gtk.Label(label="ONLINE")
        self._state_pill.get_style_context().add_class("gem-comp-status-pill")
        hdr.pack_start(self._state_pill, False, False, 0)

        b_stop = Gtk.Button(label="STOP")
        b_stop.set_relief(Gtk.ReliefStyle.NONE)
        b_stop.set_tooltip_text("Interrupt active AI command process group (-pgid) and pause AI activity")
        b_stop.get_style_context().add_class("gem-rp-btn-stop")
        b_stop.connect("clicked", lambda *_: self._on_stop_clicked())
        hdr.pack_end(b_stop, False, False, 0)
        box.pack_start(hdr, False, False, 0)

        # Live Activity Line
        act_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        act_row.set_border_width(6)
        self._activity_lbl = Gtk.Label(label="", xalign=0.0)
        self._activity_lbl.set_ellipsize(self._Pango.EllipsizeMode.END)
        act_row.pack_start(self._activity_lbl, True, True, 0)
        self._progress_bar = Gtk.ProgressBar()
        self._progress_bar.set_size_request(110, -1)
        self._progress_bar.set_no_show_all(True)
        act_row.pack_end(self._progress_bar, False, False, 0)
        box.pack_start(act_row, False, False, 0)

        nb = Gtk.Notebook()
        nb.set_show_border(False)

        # Sub-tab A: AI Command Console + Shared Runner
        console_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._console_tv = Gtk.TextView()
        self._console_tv.set_editable(False)
        self._console_tv.set_cursor_visible(False)
        self._console_tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._console_tv.set_left_margin(8)
        self._console_tv.set_right_margin(8)
        self._console_tv.set_top_margin(6)
        self._console_tv.get_style_context().add_class("gem-comp-mono")
        self._console_tv.get_style_context().add_class("gem-comp-console-text")
        sc.add(self._console_tv)
        console_box.pack_start(sc, True, True, 0)

        run_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        run_row.set_border_width(6)
        self._cmd_entry = Gtk.Entry()
        self._cmd_entry.set_placeholder_text("Run a command inside ~/GEM-Computer (isolated setsid + scrubbed env)...")
        self._cmd_entry.connect("activate", lambda *_: self._on_run_cmd_entry())
        b_run = Gtk.Button(label="Run")
        b_run.get_style_context().add_class("gem-rp-btn-primary")
        b_run.connect("clicked", lambda *_: self._on_run_cmd_entry())
        run_row.pack_start(self._cmd_entry, True, True, 0)
        run_row.pack_end(b_run, False, False, 0)
        console_box.pack_start(run_row, False, False, 0)
        nb.append_page(console_box, Gtk.Label(label="AI Console"))

        # Sub-tab B: Real Interactive VTE PTY Shell inside ~/GEM-Computer
        pty_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        if spawn_pty and not os.environ.get("PYTEST_CURRENT_TEST"):
            try:
                import gi

                gi.require_version("Vte", "2.91")
                from gi.repository import Vte

                term = Vte.Terminal()
                term.set_scrollback_lines(4000)
                term.set_mouse_autohide(True)
                fg = self._Gdk.RGBA()
                bg = self._Gdk.RGBA()
                fg.parse("#E8F3FF")
                bg.parse("#0B1526")
                term.set_color_foreground(fg)
                term.set_color_background(bg)
                env_map = build_scrubbed_env(self.kernel.root_dir, mode=self.kernel._autonomy)
                env_list = [f"{k}={v}" for k, v in env_map.items()]
                term.spawn_async(
                    Vte.PtyFlags.DEFAULT,
                    str(self.kernel.root_dir),
                    ["/bin/bash", "--norc", "-i"],
                    env_list,
                    self._GLib.SpawnFlags.DEFAULT,
                    None,
                    None,
                    -1,
                    None,
                    self._on_vte_spawned,
                )
                self._vte_term = term
                pty_sc = Gtk.ScrolledWindow()
                pty_sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
                pty_sc.add(term)
                pty_box.pack_start(pty_sc, True, True, 0)
            except Exception as exc:
                pty_box.pack_start(Gtk.Label(label=f"Interactive PTY unavailable: {exc}"), True, True, 12)
        else:
            pty_box.pack_start(Gtk.Label(label="Interactive PTY disabled in headless/test mode."), True, True, 12)
        nb.append_page(pty_box, Gtk.Label(label="Interactive PTY"))

        box.pack_start(nb, True, True, 0)
        return box

    def _on_vte_spawned(self, _term: Any, pid: int, _err: Any) -> None:
        if pid and pid > 0:
            self._vte_pid = int(pid)

    # ------------------------------------------------------------------
    # Pane 2: My Scratchpad & Live Notes Editor
    # ------------------------------------------------------------------

    def _build_scratchpad_pane(self) -> Any:
        Gtk = self._Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        box.get_style_context().add_class("gem-comp-pane")

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        hdr.get_style_context().add_class("gem-comp-pane-hdr")
        self._editor_title = Gtk.Label(label="2. MY SCRATCHPAD · notes/scratchpad.md", xalign=0.0)
        self._editor_title.get_style_context().add_class("gem-comp-pane-title")
        self._editor_title.set_ellipsize(self._Pango.EllipsizeMode.MIDDLE)
        hdr.pack_start(self._editor_title, True, True, 0)

        b_undo = Gtk.Button(label="Undo")
        b_undo.set_relief(Gtk.ReliefStyle.NONE)
        b_undo.get_style_context().add_class("gem-rp-chip")
        b_undo.connect("clicked", lambda *_: self._on_undo_clicked())

        b_save = Gtk.Button(label="Save Note")
        b_save.set_relief(Gtk.ReliefStyle.NONE)
        b_save.get_style_context().add_class("gem-rp-btn-primary")
        b_save.connect("clicked", lambda *_: self._on_save_editor())

        hdr.pack_end(b_save, False, False, 0)
        hdr.pack_end(b_undo, False, False, 0)
        box.pack_start(hdr, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._editor_tv = Gtk.TextView()
        self._editor_tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._editor_tv.set_left_margin(10)
        self._editor_tv.set_right_margin(10)
        self._editor_tv.set_top_margin(8)
        self._editor_tv.set_bottom_margin(8)
        self._editor_tv.get_style_context().add_class("gem-comp-mono")
        self._editor_tv.get_style_context().add_class("gem-comp-console-text")
        self._editor_tv.get_buffer().connect("changed", self._on_editor_changed)
        sc.add(self._editor_tv)
        box.pack_start(sc, True, True, 0)

        # Quick New Note Bar
        new_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        new_row.set_border_width(6)
        self._new_file_entry = Gtk.Entry()
        self._new_file_entry.set_placeholder_text("Open or create file (e.g. notes/plan.md, projects/demo.py)...")
        self._new_file_entry.connect("activate", lambda *_: self._on_create_open_file())
        b_new = Gtk.Button(label="Open / Create")
        b_new.get_style_context().add_class("gem-rp-btn")
        b_new.connect("clicked", lambda *_: self._on_create_open_file())
        new_row.pack_start(self._new_file_entry, True, True, 0)
        new_row.pack_end(b_new, False, False, 0)
        box.pack_start(new_row, False, False, 0)
        return box

    # ------------------------------------------------------------------
    # Pane 3: My File Cabinet (~/GEM-Computer)
    # ------------------------------------------------------------------

    def _build_file_cabinet_pane(self) -> Any:
        Gtk = self._Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        box.get_style_context().add_class("gem-comp-pane")

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        hdr.get_style_context().add_class("gem-comp-pane-hdr")
        ttl = Gtk.Label(label="3. MY FILE CABINET (~/GEM-Computer)", xalign=0.0)
        ttl.get_style_context().add_class("gem-comp-pane-title")
        hdr.pack_start(ttl, True, True, 0)

        b_open_dir = Gtk.Button(label="Open Folder")
        b_open_dir.set_relief(Gtk.ReliefStyle.NONE)
        b_open_dir.get_style_context().add_class("gem-rp-chip")
        b_open_dir.connect(
            "clicked",
            lambda *_: subprocess.Popen(
                ["xdg-open", str(self.kernel.root_dir)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ),
        )
        b_ref = Gtk.Button(label="Refresh")
        b_ref.set_relief(Gtk.ReliefStyle.NONE)
        b_ref.get_style_context().add_class("gem-rp-chip")
        b_ref.connect("clicked", lambda *_: self.refresh_from_kernel(force_editor=False))
        hdr.pack_end(b_ref, False, False, 0)
        hdr.pack_end(b_open_dir, False, False, 0)
        box.pack_start(hdr, False, False, 0)

        fbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        fbar.set_border_width(5)
        for fk, flbl in (
            ("", "All"),
            ("desk", "desk"),
            ("notes", "notes"),
            ("projects", "projects"),
            ("inbox", "inbox"),
            ("outbox", "outbox"),
            ("drawings", "drawings"),
        ):
            fb = Gtk.Button(label=flbl)
            fb.set_relief(Gtk.ReliefStyle.NONE)
            fb.get_style_context().add_class("gem-rp-chip")
            fb.connect("clicked", lambda _w, k=fk: self._set_folder_filter(k))
            fbar.pack_start(fb, False, False, 0)
            self._folder_btns[fk] = fb
        box.pack_start(fbar, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._files_lb = Gtk.ListBox()
        self._files_lb.get_style_context().add_class("gem-comp-surface")
        self._files_lb.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._files_lb.connect("row-activated", self._on_file_row_activated)
        sc.add(self._files_lb)
        box.pack_start(sc, True, True, 0)
        return box

    # ------------------------------------------------------------------
    # Pane 4: Human <-> AI Inbox / Outbox & SHA-384 Command Ledger
    # ------------------------------------------------------------------

    def _build_inbox_ledger_pane(self) -> Any:
        Gtk = self._Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        box.get_style_context().add_class("gem-comp-pane")

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        hdr.get_style_context().add_class("gem-comp-pane-hdr")
        ttl = Gtk.Label(label="4. INBOX / OUTBOX & SHA-384 LEDGER", xalign=0.0)
        ttl.get_style_context().add_class("gem-comp-pane-title")
        hdr.pack_start(ttl, True, True, 0)
        self._ledger_badge = Gtk.Label(label="0 cmds")
        self._ledger_badge.get_style_context().add_class("gem-comp-muted")
        hdr.pack_end(self._ledger_badge, False, False, 4)
        box.pack_start(hdr, False, False, 0)

        nb = Gtk.Notebook()
        nb.set_show_border(False)

        # Sub-tab A: Inbox & Outbox
        inbox_tab = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        sc_in = Gtk.ScrolledWindow()
        sc_in.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._inbox_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._inbox_box.get_style_context().add_class("gem-comp-surface")
        self._inbox_box.set_border_width(6)
        sc_in.add(self._inbox_box)
        inbox_tab.pack_start(sc_in, True, True, 0)

        drop_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        drop_row.set_border_width(6)
        self._inbox_entry = Gtk.Entry()
        self._inbox_entry.set_placeholder_text("Drop a note or task onto my desk...")
        self._inbox_entry.connect("activate", lambda *_: self._on_drop_inbox())
        b_drop = Gtk.Button(label="Drop Note")
        b_drop.get_style_context().add_class("gem-rp-btn-primary")
        b_drop.connect("clicked", lambda *_: self._on_drop_inbox())
        drop_row.pack_start(self._inbox_entry, True, True, 0)
        drop_row.pack_end(b_drop, False, False, 0)
        inbox_tab.pack_start(drop_row, False, False, 0)
        nb.append_page(inbox_tab, Gtk.Label(label="Inbox & Outbox"))

        # Sub-tab B: Reversible Command History Ledger
        hist_tab = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        sc_hi = Gtk.ScrolledWindow()
        sc_hi.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._history_tv = Gtk.TextView()
        self._history_tv.set_editable(False)
        self._history_tv.set_cursor_visible(False)
        self._history_tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._history_tv.set_left_margin(8)
        self._history_tv.set_top_margin(6)
        self._history_tv.get_style_context().add_class("gem-comp-mono")
        self._history_tv.get_style_context().add_class("gem-comp-console-text")
        sc_hi.add(self._history_tv)
        hist_tab.pack_start(sc_hi, True, True, 0)

        hbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        hbar.set_border_width(6)
        b_u = Gtk.Button(label="Undo Last Action")
        b_u.get_style_context().add_class("gem-rp-btn")
        b_u.connect("clicked", lambda *_: self._on_undo_clicked())
        b_v = Gtk.Button(label="Verify SHA-384 Chain")
        b_v.get_style_context().add_class("gem-rp-chip")
        b_v.connect("clicked", lambda *_: self._on_verify_chain())
        self._verify_lbl = Gtk.Label(label="", xalign=0.0)
        self._verify_lbl.get_style_context().add_class("gem-comp-muted")
        hbar.pack_start(b_u, False, False, 0)
        hbar.pack_start(b_v, False, False, 0)
        hbar.pack_start(self._verify_lbl, True, True, 4)
        hist_tab.pack_start(hbar, False, False, 0)
        nb.append_page(hist_tab, Gtk.Label(label="Command Ledger"))

        box.pack_start(nb, True, True, 0)
        return box

    # ------------------------------------------------------------------
    # Event Handlers & Live Refresh (Zero Focus Stealing)
    # ------------------------------------------------------------------

    def apply_theme_class(self, theme_name: str) -> None:
        ctx = self.widget.get_style_context()
        ctx.remove_class("theme-obsidian")
        ctx.remove_class("theme-classic")
        ctx.remove_class("theme-ruby")
        t = str(theme_name or "aurora").strip().lower()
        if t == "obsidian":
            ctx.add_class("theme-obsidian")
        elif t == "classic":
            ctx.add_class("theme-classic")
        elif t == "ruby":
            ctx.add_class("theme-ruby")

    def _set_folder_filter(self, fk: str) -> None:
        self._folder_filter = fk
        for k, btn in self._folder_btns.items():
            ctx = btn.get_style_context()
            if k == fk:
                ctx.add_class("gem-rp-chip-active")
            else:
                ctx.remove_class("gem-rp-chip-active")
        self._refresh_file_cabinet()

    def _on_editor_changed(self, *_a: Any) -> None:
        if not self._loading_editor:
            self._editor_dirty = True

    def _on_save_editor(self) -> None:
        buf = self._editor_tv.get_buffer()
        txt = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)
        self.kernel.write_file(self.kernel._active_file, txt, append=False, actor="human", open_in_editor=True)
        self._editor_dirty = False
        self.refresh_from_kernel(force_editor=True)

    def _on_create_open_file(self) -> None:
        rel = self._new_file_entry.get_text().strip()
        if not rel:
            return
        self._new_file_entry.set_text("")
        if "/" not in rel:
            rel = f"notes/{rel}"
        res = self.kernel.open_file(rel, actor="human")
        if not res.get("ok"):
            self.kernel.write_file(rel, f"# {Path(rel).stem}\n\n", append=False, actor="human", open_in_editor=True)
        self._editor_dirty = False
        self.refresh_from_kernel(force_editor=True)

    def _on_file_row_activated(self, _lb: Any, row: Any) -> None:
        rel = getattr(row, "_gem_file_path", "")
        if not rel:
            return
        self.kernel.open_file(rel, actor="human")
        self._editor_dirty = False
        self.refresh_from_kernel(force_editor=True)

    def _on_drop_inbox(self) -> None:
        txt = self._inbox_entry.get_text().strip()
        if not txt:
            return
        self._inbox_entry.set_text("")
        self.kernel.inbox_drop(txt, author="You", direction="inbox")
        self.refresh_from_kernel(force_editor=False)

    def _on_run_cmd_entry(self) -> None:
        cmd = self._cmd_entry.get_text().strip()
        if not cmd:
            return
        self._cmd_entry.set_text("")

        def _worker() -> None:
            self.kernel.run_command(cmd, actor="human", human_approved=True)
            self._GLib.idle_add(lambda: (self.refresh_from_kernel(force_editor=False), False)[1])

        threading.Thread(target=_worker, daemon=True).start()

    def _on_stop_clicked(self) -> None:
        self.kernel.stop_active_command(actor="human")
        self.refresh_from_kernel(force_editor=False)

    def _on_undo_clicked(self) -> None:
        self.kernel.undo(actor="human")
        self._editor_dirty = False
        self.refresh_from_kernel(force_editor=True)

    def _on_verify_chain(self) -> None:
        res = self.kernel.verify_ledger_chain()
        if res.get("ok"):
            self._verify_lbl.set_text(f"SHA-384 chain OK ({res.get('verified', 0)} entries)")
        else:
            self._verify_lbl.set_text(f"CHAIN MISMATCH at #{res.get('broken_at')}")

    def _refresh_file_cabinet(self) -> None:
        Gtk = self._Gtk
        for child in list(self._files_lb.get_children()):
            self._files_lb.remove(child)
        for item in self.kernel.list_files(self._folder_filter):
            row = Gtk.ListBoxRow()
            row._gem_file_path = item["path"]  # type: ignore[attr-defined]
            hb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            hb.set_border_width(4)
            tag = Gtk.Label(label=f"[{item['folder']}]")
            tag.get_style_context().add_class("gem-comp-muted")
            name_lbl = Gtk.Label(label=("● " if item["active"] else "  ") + item["path"], xalign=0.0)
            name_lbl.set_ellipsize(self._Pango.EllipsizeMode.MIDDLE)
            sz_lbl = Gtk.Label(label=f"{item['bytes']:,} B")
            sz_lbl.get_style_context().add_class("gem-comp-muted")
            hb.pack_start(tag, False, False, 0)
            hb.pack_start(name_lbl, True, True, 0)
            hb.pack_end(sz_lbl, False, False, 0)
            row.add(hb)
            self._files_lb.add(row)
        self._files_lb.show_all()

    def refresh_from_kernel(self, *, force_editor: bool = False) -> None:
        st = self.kernel.snapshot_state()
        pres = st["presence"]
        p_state = str(pres.get("state") or "online").upper()
        self._state_pill.set_text(p_state)
        ctx = self._state_pill.get_style_context()
        ctx.remove_class("gem-comp-status-working")
        ctx.remove_class("gem-comp-status-paused")
        if p_state == "WORKING":
            ctx.add_class("gem-comp-status-working")
        elif p_state == "PAUSED":
            ctx.add_class("gem-comp-status-paused")

        self._activity_lbl.set_text(f"{st['owner_name']} ({st['autonomy_label']}): {pres.get('activity', '')}")
        prog = pres.get("progress")
        if isinstance(prog, Mapping):
            self._progress_bar.show()
            frac = prog.get("fraction")
            if frac is None:
                self._progress_bar.pulse()
            else:
                self._progress_bar.set_fraction(max(0.0, min(1.0, float(frac))))
        else:
            self._progress_bar.hide()

        # Refresh AI Console transcript
        term_items = self.kernel.list_terminal_history(limit=18)
        lines: list[str] = []
        if not term_items:
            lines.append(f"# {st['owner_name']} Terminal Ready ({st['root_dir']})")
            lines.append("# Commands run via `gem-computer exec \"...\"` or the bar below stream here live.")
        else:
            for item in term_items:
                tag = "CANCEL" if item.get("cancelled") else ("TIMEOUT" if item.get("timed_out") else f"rc={item.get('returncode')}")
                lines.append(f"[{item.get('ts', '')[11:19]} {item.get('actor', 'ai')} {tag} {item.get('duration_ms', 0):.0f}ms] $ {item.get('cmd', '')}")
                out_t = str(item.get("stdout") or "").rstrip()
                err_t = str(item.get("stderr") or "").rstrip()
                if out_t:
                    lines.append(out_t)
                if err_t:
                    lines.append(f"[stderr] {err_t}")
                lines.append("")
        c_buf = self._console_tv.get_buffer()
        c_buf.set_text("\n".join(lines))
        end_it = c_buf.get_end_iter()
        self._console_tv.scroll_to_iter(end_it, 0.0, False, 0.0, 1.0)

        # Refresh Scratchpad editor (only if clean or explicitly forced)
        self._editor_title.set_text(f"2. MY SCRATCHPAD · {st['active_file']}")
        if force_editor or not self._editor_dirty:
            res = self.kernel.read_file(st["active_file"])
            if res.get("ok"):
                self._loading_editor = True
                try:
                    self._editor_tv.get_buffer().set_text(str(res.get("content") or ""))
                finally:
                    self._loading_editor = False
                self._editor_dirty = False

        # Refresh File Cabinet
        self._refresh_file_cabinet()

        # Refresh Inbox & Outbox cards
        Gtk = self._Gtk
        for ch in list(self._inbox_box.get_children()):
            self._inbox_box.remove(ch)
        for item in reversed(self.kernel.inbox_list(limit=24)):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            card.get_style_context().add_class("gem-comp-card")
            card.get_style_context().add_class(
                "gem-comp-card-outbox" if item.get("direction") == "outbox" else "gem-comp-card-inbox"
            )
            meta = Gtk.Label(
                label=f"{item.get('direction', 'inbox').upper()} · {item.get('author')} · {item.get('id')} · {item.get('status')} · {str(item.get('created_at', ''))[11:19]}",
                xalign=0.0,
            )
            meta.get_style_context().add_class("gem-comp-muted")
            body = Gtk.Label(label=str(item.get("text") or ""), xalign=0.0)
            body.set_line_wrap(True)
            body.set_selectable(True)
            card.pack_start(meta, False, False, 0)
            card.pack_start(body, False, False, 0)
            if item.get("reply"):
                rep = Gtk.Label(label=f"Reply: {item['reply']}", xalign=0.0)
                rep.set_line_wrap(True)
                rep.set_opacity(0.88)
                card.pack_start(rep, False, False, 0)
            self._inbox_box.pack_start(card, False, False, 0)
        self._inbox_box.show_all()

        # Refresh Command History Ledger
        hist = self.kernel.list_history(limit=35)
        self._ledger_badge.set_text(f"{st['ledger_seq']} cmds · undo={st['undo_depth']}")
        h_lines = [
            f"#{e['seq']:04d} [{str(e['ts'])[11:19]}] ({e['actor']}) {e['verb']}: {e['summary']}  [{str(e['receipt_sha384'])[:12]}]"
            for e in reversed(hist)
        ]
        self._history_tv.get_buffer().set_text("\n".join(h_lines) if h_lines else "No commands recorded yet.")

        if self._on_state_updated is not None:
            try:
                self._on_state_updated(st)
            except Exception:
                pass

    def stop(self) -> None:
        self.kernel.stop_active_command(actor="shutdown")
        if self._vte_pid is not None:
            try:
                os.killpg(self._vte_pid, signal.SIGHUP)
            except (ProcessLookupError, PermissionError):
                pass
            self._vte_pid = None
