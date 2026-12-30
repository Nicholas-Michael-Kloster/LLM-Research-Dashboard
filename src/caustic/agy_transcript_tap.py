"""Passive, read-only, 0-token live telemetry tap for interactive `agy` sessions inside GEM.

When an interactive Antigravity (`agy.real`) conversation runs inside GEM Workbench's
center terminal, Antigravity writes turn-by-turn operational metadata (`model`,
`input_tokens`, `output_tokens`, `cache_read_tokens`, `tool_calls`, `created_at`) to
`<brain_root>/<conversation_id>/.system_generated/logs/transcript.jsonl`.

`AgyTranscriptTap` tails that transcript strictly read-only with bounded byte reads per
tick and emits SHA-384-sealed `AGY_THINKING_TURN` events into the active GEM session so
Blue History, Pink Telemetry, Optics, and Baobab Sunburst update live on every turn.

Strict Entry 015 / P15.2 Honesty & Privacy Boundary:
  - Always stamps `logprobs_available=False`, `hidden_cot_text_exposed=False`, and
    `gamma_id_weights=0`.
  - Never copies raw `thinking` prose, prompt bodies, or secret payloads into GEM events.
  - Never modifies any file under `<brain_root>` and never reads `zoe_docs` directories.

Constitutional Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import time
from typing import Any, Mapping, Sequence

from .whitebox_shadow_witness import classify_behavioral_regime

TAP_CONTRACT: str = "gem-agy-transcript-tap/v1.0"
_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
_EXCLUDED_CONV_IDS: frozenset[str] = frozenset({
    "db7253a0-be67-4b37-9657-d0490f0a4425",
})


def default_brain_root() -> Path:
    env_dir = os.environ.get("ANTIGRAVITY_APP_DATA_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser() / "brain"
    return Path.home() / ".gemini" / "antigravity-cli" / "brain"


def parse_model_family_effort(model_name: str) -> tuple[str, str]:
    raw = str(model_name or "").strip().lower()
    family = "unknown"
    for fam in ("neon", "carbon", "helium", "hydrogen", "claude", "gemini", "gpt", "qwen", "gemma"):
        if fam in raw:
            family = fam
            break
    effort = "default"
    for eff in ("xhigh", "high", "medium", "low"):
        if raw.endswith(f"-{eff}") or f"-{eff}-" in raw or f"({eff})" in raw:
            effort = eff
            break
    return family, effort


def _parse_iso_ts(raw: Any) -> float | None:
    s = str(raw or "").strip()
    if not s:
        return None
    try:
        iso = s[:-1] + "+00:00" if s.endswith("Z") else s
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return None


def _extract_tool_names(raw_tool_calls: Any, *, limit: int = 6) -> list[str]:
    if not isinstance(raw_tool_calls, list):
        return []
    names: list[str] = []
    for item in raw_tool_calls:
        if isinstance(item, Mapping):
            nm = str(item.get("name") or item.get("tool") or item.get("tool_name") or "").strip()
        elif isinstance(item, str):
            nm = item.strip()
        else:
            nm = ""
        if nm:
            names.append(nm[:40])
            if len(names) >= limit:
                break
    return names


def _fast_subtree_pids(root_pids: Sequence[int], proc_root: Path = Path("/proc"), max_depth: int = 4) -> list[int]:
    """Walk only /proc/<pid>/task/*/children for this window's VTE tabs (< 0.2 ms, O(tab_depth))."""
    seen: set[int] = set()
    frontier: list[int] = [int(p) for p in root_pids if isinstance(p, int) and p > 0]
    order: list[int] = []
    depth = 0
    while frontier and depth <= max_depth:
        nxt: list[int] = []
        for pid in frontier:
            if pid in seen:
                continue
            seen.add(pid)
            order.append(pid)
            task_dir = proc_root / str(pid) / "task"
            try:
                tids = list(task_dir.iterdir())
            except OSError:
                continue
            for td in tids:
                try:
                    raw = (td / "children").read_text(encoding="utf-8", errors="replace").strip()
                except OSError:
                    continue
                for tok in raw.split():
                    if tok.isdigit():
                        cpid = int(tok)
                        if cpid not in seen:
                            nxt.append(cpid)
        frontier = nxt
        depth += 1
    return order


def _has_live_agy_in_tabs(tabs: Sequence[Mapping[str, Any]], proc_root: Path = Path("/proc")) -> tuple[bool, list[str]]:
    """Return `(has_agy_child, extracted_conv_uuids)` strictly from this GEM window's VTE tabs."""
    root_pids: list[int] = []
    uuids: list[str] = []
    has_agy = False
    for tab in tabs:
        cmd_s = str(tab.get("command") or "")
        for m in re.findall(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", cmd_s):
            if m not in uuids:
                uuids.append(m)
        if "agy" in cmd_s.lower() or str(tab.get("agent_key") or "").lower() == "agy":
            has_agy = True
        pid = tab.get("pid")
        if isinstance(pid, int) and pid > 0:
            root_pids.append(pid)
    if not root_pids or not proc_root.is_dir():
        return has_agy, uuids
    for pid in _fast_subtree_pids(root_pids, proc_root=proc_root):
        try:
            raw_cmd = (proc_root / str(pid) / "cmdline").read_bytes().decode("utf-8", errors="replace")
        except OSError:
            continue
        low = raw_cmd.lower()
        is_agy = "agy.real" in low or "/agy\x00" in low or low.startswith("agy\x00") or " agy " in low
        if is_agy:
            has_agy = True
            fd_dir = proc_root / str(pid) / "fd"
            try:
                for fd_link in fd_dir.iterdir():
                    try:
                        tgt = os.readlink(fd_link)
                    except OSError:
                        continue
                    m_db = re.search(
                        r"/conversations/([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})\.db$",
                        tgt,
                    )
                    if m_db and m_db.group(1) not in uuids:
                        uuids.append(m_db.group(1))
            except OSError:
                pass
        for m in re.findall(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", raw_cmd):
            if m not in uuids:
                uuids.append(m)
    return has_agy, uuids


def find_most_recent_transcript(
    brain_root: Path,
    *,
    max_age_s: float = 180.0,
    now_s: float | None = None,
) -> tuple[str, Path] | None:
    """Return `(conv_id, transcript_path)` for the newest recently active brain transcript."""
    if not brain_root.is_dir():
        return None
    now = float(now_s if now_s is not None else time.time())
    best: tuple[int, str, Path] | None = None
    try:
        entries = list(brain_root.iterdir())
    except OSError:
        return None
    for child in entries:
        cid = child.name
        if cid in _EXCLUDED_CONV_IDS or not _UUID_RE.match(cid):
            continue
        tp = child / ".system_generated" / "logs" / "transcript.jsonl"
        try:
            st = tp.stat()
        except OSError:
            continue
        if max_age_s > 0 and (now - st.st_mtime) > max_age_s:
            continue
        if best is None or st.st_mtime_ns > best[0]:
            best = (st.st_mtime_ns, cid, tp)
    return (best[1], best[2]) if best is not None else None


def transcript_line_to_gem_event(
    obj: Mapping[str, Any],
    *,
    conv_id: str,
    last_user_ts: float | None = None,
    last_step_ts: float | None = None,
    recent_tools: Sequence[str] | None = None,
) -> dict[str, Any] | None:
    """Convert one `DONE` `PLANNER_RESPONSE` transcript JSON object into a safe GEM event."""
    if str(obj.get("type") or "") != "PLANNER_RESPONSE":
        return None
    if str(obj.get("status") or "").upper() not in ("DONE", ""):
        return None
    model_raw = str(obj.get("model") or "").strip()
    if not model_raw:
        return None
    step_idx = int(obj.get("step_index") or 0)
    in_tok = int(obj.get("input_tokens") or 0)
    out_tok = int(obj.get("output_tokens") or 0)
    cache_tok = int(obj.get("cache_read_tokens") or 0)
    think_tok = int(obj.get("thinking_tokens") or 0)
    # Non-text scalar reasoning telemetry: never copy a single byte of private `thinking` prose!
    raw_thinking = obj.get("thinking")
    thinking_chars = len(raw_thinking) if isinstance(raw_thinking, str) else 0
    trunc_fields = obj.get("truncated_fields") if isinstance(obj.get("truncated_fields"), list) else []
    thinking_truncated = "thinking" in trunc_fields
    thinking_tokens_est = (thinking_chars + 3) // 4 if (think_tok == 0 and thinking_chars > 0) else think_tok
    if in_tok == 0 and out_tok == 0 and cache_tok == 0 and think_tok == 0 and thinking_chars == 0:
        return None

    family, effort = parse_model_family_effort(model_raw)
    tool_names = _extract_tool_names(obj.get("tool_calls"))
    tool_count = len(obj.get("tool_calls") or []) if isinstance(obj.get("tool_calls"), list) else 0
    ts_s = _parse_iso_ts(obj.get("created_at"))
    latency_ms = 0.0
    latency_kind = "unavailable"
    latency_clamped = False
    if ts_s is not None:
        ref_ts: float | None = None
        ref_kind = "unavailable"
        if last_step_ts is not None and last_step_ts <= ts_s and (last_user_ts is None or last_step_ts >= last_user_ts):
            ref_ts = last_step_ts
            ref_kind = "step_delta"
        elif last_user_ts is not None and last_user_ts <= ts_s:
            ref_ts = last_user_ts
            ref_kind = "user_to_response"
        if ref_ts is not None:
            raw_ms = (ts_s - ref_ts) * 1000.0
            if raw_ms > 600_000.0:
                latency_ms = 600_000.0
                latency_kind = "stale_clamped"
                latency_clamped = True
            else:
                latency_ms = round(raw_ms, 1)
                latency_kind = ref_kind

    denom = in_tok + cache_tok
    cache_hit_pct = round(100.0 * cache_tok / max(1, denom), 2) if denom > 0 else 0.0
    effective_output_tps = round(out_tok / (latency_ms / 1000.0), 2) if (latency_ms > 0 and out_tok > 0) else 0.0
    implied_hidden_compute_flag = bool(latency_ms >= 10_000.0 and not latency_clamped and effective_output_tps < 15.0)
    tool_window = list(recent_tools or ()) + list(tool_names)
    behav = classify_behavioral_regime(tool_window[-24:] if tool_window else tool_names)

    tools_note = f", tools={tool_count}({','.join(tool_names[:3])})" if tool_count else ""
    if think_tok > 0:
        think_note = f", think={think_tok}"
    elif thinking_tokens_est > 0:
        think_note = f", think_est~{thinking_tokens_est}{'+' if thinking_truncated else ''}"
    else:
        think_note = ""
    conv_short = str(conv_id or "")[:8]
    msg = (
        f"Live agy step #{step_idx} ({model_raw}): "
        f"in={in_tok:,} cache={cache_tok:,} out={out_tok:,}{think_note}{tools_note}"
    )
    if latency_ms > 0:
        stale_tag = " [stale]" if latency_clamped else (" [step]" if latency_kind == "step_delta" else "")
        msg += f" ({latency_ms / 1000.0:.1f}s{stale_tag})"

    # Strictly metadata-only: never copy raw thinking prose, prompts, or response bodies.
    item_id = f"AGY-{conv_short}-STEP-{step_idx}" if conv_short else f"AGY-STEP-{step_idx}"
    return {
        "phase": "AGY_THINKING_TURN",
        "stream": "both",
        "source": "agy_live_tap",
        "tap_contract": TAP_CONTRACT,
        "tap_key": f"{conv_id}:{step_idx}",
        "conv_short": conv_short,
        "model": f"agy/{model_raw}",
        "agy_model": model_raw,
        "family": family,
        "effort": effort,
        "item_id": item_id,
        "turn_id": step_idx,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "cache_read_tokens": cache_tok,
        "cache_hit_pct": cache_hit_pct,
        "thinking_tokens": think_tok,
        "thinking_chars": thinking_chars,
        "thinking_tokens_est": thinking_tokens_est,
        "thinking_truncated": thinking_truncated,
        "tool_call_count": tool_count,
        "tool_names": tool_names,
        "tool_a_tau": behav["tool_a_tau"],
        "tool_action_entropy_nats": behav["tool_action_entropy_nats"],
        "behavioral_regime": behav["behavioral_regime"],
        "latency_ms": latency_ms,
        "latency_kind": latency_kind,
        "latency_clamped": latency_clamped,
        "effective_output_tps": effective_output_tps,
        "implied_hidden_compute_flag": implied_hidden_compute_flag,
        "epistemic_tier": "blackbox_cloud_operational",
        "weight_access_reason": "closed_cloud_api_no_weights_or_logits",
        "logprobs_available": False,
        "hidden_cot_text_exposed": False,
        "gamma_id_weights": 0,
        "action": "THINK_CAPTURED",
        "message": msg,
    }


class AgyTranscriptTap:
    """Bounded, incremental read-only watcher streaming active `agy` turns into GEM."""

    def __init__(
        self,
        *,
        brain_root: Path | None = None,
        proc_root: Path = Path("/proc"),
        initial_tail_steps: int = 3,
        max_bytes_per_tick: int = 131072,
    ) -> None:
        self.brain_root = Path(brain_root) if brain_root is not None else default_brain_root()
        self.proc_root = Path(proc_root)
        self.initial_tail_steps = max(0, int(initial_tail_steps))
        self.max_bytes_per_tick = max(4096, int(max_bytes_per_tick))
        self.active_conv_id: str | None = None
        self.active_path: Path | None = None
        self._offset: int = 0
        self._last_mtime_ns: int = 0
        self._last_size: int = 0
        self._last_user_ts: float | None = None
        self._last_step_ts: float | None = None
        self._last_resolve_s: float = 0.0
        self._resolve_interval_s: float = 10.0
        self._seen_keys: set[str] = set()
        self._recent_tools: list[str] = []

    def seed_seen_from_events(self, events: Sequence[Mapping[str, Any]]) -> None:
        """Prevent duplicate emits when attaching to a session that already recorded tap events."""
        for ev in events:
            tk = str(ev.get("tap_key") or "").strip()
            if tk:
                self._seen_keys.add(tk)

    def reset_for_session(self, events: Sequence[Mapping[str, Any]] = ()) -> None:
        self._seen_keys.clear()
        self.active_conv_id = None
        self.active_path = None
        self._offset = 0
        self._last_mtime_ns = 0
        self._last_size = 0
        self._last_user_ts = None
        self._last_step_ts = None
        self._last_resolve_s = 0.0
        self._recent_tools.clear()
        self.seed_seen_from_events(events)

    def resolve_target(
        self,
        tabs: Sequence[Mapping[str, Any]] = (),
        *,
        gem_pid: int | None = None,
        explicit_conv_id: str | None = None,
    ) -> tuple[str, Path] | None:
        if explicit_conv_id:
            cid = str(explicit_conv_id).strip()
            if cid not in _EXCLUDED_CONV_IDS and _UUID_RE.match(cid):
                tp = self.brain_root / cid / ".system_generated" / "logs" / "transcript.jsonl"
                if tp.is_file():
                    return cid, tp
            return None

        if tabs:
            ordered_tabs = sorted(tabs, key=lambda t: (0 if t.get("is_active") else 1))
            has_agy, tab_uuids = _has_live_agy_in_tabs(ordered_tabs, proc_root=self.proc_root)
            for cid in tab_uuids:
                if cid in _EXCLUDED_CONV_IDS or not _UUID_RE.match(cid):
                    continue
                tp = self.brain_root / cid / ".system_generated" / "logs" / "transcript.jsonl"
                if tp.is_file():
                    return cid, tp
            if has_agy:
                return find_most_recent_transcript(self.brain_root, max_age_s=180.0)
        return None

    def _attach_path(self, conv_id: str, path: Path) -> list[dict[str, Any]]:
        self.active_conv_id = conv_id
        self.active_path = path
        self._last_user_ts = None
        self._last_step_ts = None
        try:
            st = path.stat()
        except OSError:
            self._offset = 0
            self._last_mtime_ns = 0
            self._last_size = 0
            return []
        self._last_mtime_ns = st.st_mtime_ns
        self._last_size = st.st_size
        self._offset = st.st_size
        if self.initial_tail_steps <= 0 or st.st_size == 0:
            return []

        # Read only a bounded tail window on initial attach so large logs stay O(1).
        tail_window = min(st.st_size, self.max_bytes_per_tick)
        start = st.st_size - tail_window
        try:
            with path.open("rb") as fh:
                fh.seek(start)
                chunk = fh.read(tail_window)
        except OSError:
            return []
        lines = chunk.splitlines()
        if start > 0 and lines:
            lines = lines[1:]
        emitted: list[dict[str, Any]] = []
        for raw in lines:
            raw = raw.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw.decode("utf-8", errors="replace"))
            except json.JSONDecodeError:
                continue
            if not isinstance(obj, dict):
                continue
            if str(obj.get("type") or "") == "USER_INPUT":
                self._last_user_ts = _parse_iso_ts(obj.get("created_at"))
                self._last_step_ts = None
                continue
            ev = transcript_line_to_gem_event(
                obj,
                conv_id=conv_id,
                last_user_ts=self._last_user_ts,
                last_step_ts=self._last_step_ts,
                recent_tools=self._recent_tools,
            )
            step_ts = _parse_iso_ts(obj.get("created_at"))
            if step_ts is not None:
                self._last_step_ts = step_ts
            if ev is not None:
                self._recent_tools = (self._recent_tools + list(ev.get("tool_names") or []))[-24:]
                emitted.append(ev)
        recent = emitted[-self.initial_tail_steps :]
        fresh: list[dict[str, Any]] = []
        for ev in recent:
            tk = str(ev["tap_key"])
            if tk not in self._seen_keys:
                self._seen_keys.add(tk)
                fresh.append(ev)
        return fresh

    def poll(
        self,
        tabs: Sequence[Mapping[str, Any]] = (),
        *,
        gem_pid: int | None = None,
        explicit_conv_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Non-blocking incremental poll returning any newly completed `AGY_THINKING_TURN` events."""
        now_s = time.monotonic()
        if explicit_conv_id is not None:
            target = self.resolve_target(tabs, gem_pid=gem_pid, explicit_conv_id=explicit_conv_id)
        elif self.active_conv_id and self.active_path and self.active_path.is_file() and (now_s - self._last_resolve_s) < self._resolve_interval_s:
            target = (self.active_conv_id, self.active_path)
        else:
            if (now_s - self._last_resolve_s) < self._resolve_interval_s and self._last_resolve_s > 0.0:
                return []
            self._last_resolve_s = now_s
            target = self.resolve_target(tabs, gem_pid=gem_pid)
        if target is None:
            return []
        conv_id, path = target
        if conv_id != self.active_conv_id or path != self.active_path:
            return self._attach_path(conv_id, path)

        try:
            st = path.stat()
        except OSError:
            return []
        if st.st_mtime_ns == self._last_mtime_ns and st.st_size == self._last_size:
            return []
        if st.st_size < self._offset:
            self._offset = 0
        self._last_mtime_ns = st.st_mtime_ns
        self._last_size = st.st_size
        if st.st_size == self._offset:
            return []

        try:
            with path.open("rb") as fh:
                fh.seek(self._offset)
                chunk = fh.read(self.max_bytes_per_tick)
        except OSError:
            return []
        nl = chunk.rfind(b"\n")
        if nl == -1:
            return []
        usable = chunk[: nl + 1]
        self._offset += len(usable)

        out: list[dict[str, Any]] = []
        for raw in usable.splitlines():
            raw = raw.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw.decode("utf-8", errors="replace"))
            except json.JSONDecodeError:
                continue
            if not isinstance(obj, dict):
                continue
            if str(obj.get("type") or "") == "USER_INPUT":
                self._last_user_ts = _parse_iso_ts(obj.get("created_at"))
                self._last_step_ts = None
                continue
            ev = transcript_line_to_gem_event(
                obj,
                conv_id=conv_id,
                last_user_ts=self._last_user_ts,
                last_step_ts=self._last_step_ts,
                recent_tools=self._recent_tools,
            )
            step_ts = _parse_iso_ts(obj.get("created_at"))
            if step_ts is not None:
                self._last_step_ts = step_ts
            if ev is None:
                continue
            self._recent_tools = (self._recent_tools + list(ev.get("tool_names") or []))[-24:]
            tk = str(ev["tap_key"])
            if tk in self._seen_keys:
                continue
            self._seen_keys.add(tk)
            out.append(ev)
        return out
