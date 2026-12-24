"""O(1) Live Run HUD scoreboard and side-by-side Item Diff engine for GEM sessions.

Maintains per-arm/model running accuracy, A_tau, Phi_4, and abstention counts plus
a bounded per-item comparison index so GTK3, Qt6, and the CLI (`gem-dashboard hud`)
show human-readable progress and model-vs-model diffs instead of raw JSON alone.
"""
from __future__ import annotations

from collections import OrderedDict
from typing import Any, Mapping, Sequence

MAX_INDEXED_ITEMS = 2000

_SKIP_HUD_PHASES = frozenset({
    "NOTE",
    "PROMPT_DISPATCHED",
    "PROPRIOCEPTION_FRAME",
    "SCOUT_START",
    "SCOUT_TOKEN",
    "BASELINE_TOKEN",
    "TARGET_TOKEN",
    "HALBWACHS_STEP",
    "TURN_SEALED",
    "RUN_CANCELLED",
    "RUN_ERROR",
    "SESSION_ABSORBED",
    "RESEARCH_FINDING",
})


def _extract_phi4(ev: Mapping[str, Any]) -> float | None:
    val = ev.get("phi4")
    if val is None:
        val = ev.get("phi_4")
    if isinstance(val, (int, float)):
        return float(val)
    return None


def _arm_key(ev: Mapping[str, Any]) -> str:
    domain = str(ev.get("domain") or "").strip()
    model = str(ev.get("model") or ev.get("spec") or "").strip()
    if model and ":" in model and not domain:
        return model
    if domain and model and not model.startswith(f"{domain}:"):
        return f"{domain}:{model}"
    return model or domain or str(ev.get("phase") or "run")


def _top_simplex_str(simplex: Any, limit: int = 3) -> str:
    if not isinstance(simplex, Mapping) or not simplex:
        return "-"
    pairs = []
    for k, v in simplex.items():
        try:
            pairs.append((str(k), float(v)))
        except (TypeError, ValueError):
            continue
    pairs.sort(key=lambda kv: -kv[1])
    return " ".join(f"{k}:{v:.2f}" for k, v in pairs[:limit]) or "-"


def _is_self_judgment(key: str, ev: Mapping[str, Any]) -> bool:
    if ev.get("is_self_judgment") or str(ev.get("metric_kind") or "").lower() == "self_judgment":
        return True
    kl = key.lower()
    return "p_true" in kl or "ptrue" in kl


class LiveHudTracker:
    """Incremental O(1) live scoreboard and item-level side-by-side diff tracker."""

    def __init__(self, *, max_items: int = MAX_INDEXED_ITEMS) -> None:
        self.max_items = max(10, int(max_items))
        self.arms: "OrderedDict[str, dict[str, Any]]" = OrderedDict()
        self.items: "OrderedDict[str, OrderedDict[str, dict[str, Any]]]" = OrderedDict()
        self.total_probes: int = 0
        self.last_arm: str = ""
        self.last_item_id: str = ""

    def reset(self) -> None:
        self.arms.clear()
        self.items.clear()
        self.total_probes = 0
        self.last_arm = ""
        self.last_item_id = ""

    def update(self, ev: Mapping[str, Any]) -> None:
        ph = str(ev.get("phase") or "")
        if ph in _SKIP_HUD_PHASES:
            return
        # Avoid double-counting paired Pink + Blue emissions for the same probe item.
        if ph in ("MICRO_LADDER_PINK", "LIVE_PROBE_PINK") and ev.get("paired_blue"):
            return
        if ph == "MICRO_LADDER_PINK" and ev.get("cache_key"):
            # Paired ZOE_OBSERVE carries the same cache_key; keep counts 1:1 on Blue/probe events.
            return

        item_id = str(ev.get("item_id") or ev.get("case_id") or "").strip()
        has_metrics = (
            item_id
            or ev.get("a_tau") is not None
            or _extract_phi4(ev) is not None
            or ev.get("correct") is not None
        )
        if not has_metrics:
            return

        key = _arm_key(ev)
        arm = self.arms.get(key)
        if arm is None:
            arm = {
                "arm": key,
                "metric_kind": "self_yes" if _is_self_judgment(key, ev) else "acc",
                "n": 0,
                "graded": 0,
                "correct": 0,
                "abstained": 0,
                "sum_a_tau": 0.0,
                "n_a_tau": 0,
                "sum_phi4": 0.0,
                "n_phi4": 0,
                "last_item_id": "",
            }
            self.arms[key] = arm
        else:
            if _is_self_judgment(key, ev):
                arm["metric_kind"] = "self_yes"
            self.arms.move_to_end(key)

        # Deduplicate repeated cache_key updates for the same (arm, item_id)
        existing_slot = None
        if item_id:
            bucket = self.items.get(item_id)
            if bucket is not None:
                existing_slot = bucket.get(key)

        if existing_slot is None:
            arm["n"] += 1
            self.total_probes += 1
            if isinstance(ev.get("correct"), bool):
                arm["graded"] += 1
                if ev["correct"]:
                    arm["correct"] += 1
            act = str(ev.get("action") or "").upper()
            pred = str(ev.get("pred") or ev.get("choice") or "")
            if act == "ABSTAIN" or "[ABST" in pred.upper():
                arm["abstained"] += 1
            if isinstance(ev.get("a_tau"), (int, float)):
                arm["sum_a_tau"] += float(ev["a_tau"])
                arm["n_a_tau"] += 1
            p4 = _extract_phi4(ev)
            if p4 is not None:
                arm["sum_phi4"] += p4
                arm["n_phi4"] += 1

        if item_id:
            arm["last_item_id"] = item_id
            self.last_item_id = item_id
            bucket = self.items.get(item_id)
            if bucket is None:
                bucket = OrderedDict()
                self.items[item_id] = bucket
                while len(self.items) > self.max_items:
                    self.items.popitem(last=False)
            bucket[key] = {
                "arm": key,
                "metric_kind": arm["metric_kind"],
                "model": str(ev.get("model") or ev.get("spec") or ""),
                "phase": ph,
                "seq": int(ev.get("seq", 0)),
                "pred": str(ev.get("pred") or ev.get("choice") or ev.get("selected_token") or "-"),
                "gold": "-" if arm["metric_kind"] == "self_yes" else str(ev.get("gold") or "-"),
                "correct": ev.get("correct") if isinstance(ev.get("correct"), bool) else None,
                "a_tau": ev.get("a_tau"),
                "phi4": _extract_phi4(ev),
                "action": str(ev.get("action") or ev.get("gate_action") or "-"),
                "simplex": _top_simplex_str(ev.get("simplex")),
            }
        self.last_arm = key

    def ingest_many(self, events: Sequence[Mapping[str, Any]]) -> None:
        for ev in events:
            self.update(ev)

    def snapshot_arms(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for arm in self.arms.values():
            graded = arm["graded"]
            acc = round(100.0 * arm["correct"] / graded, 1) if graded > 0 else None
            mean_a = round(arm["sum_a_tau"] / arm["n_a_tau"], 2) if arm["n_a_tau"] > 0 else None
            mean_p4 = round(arm["sum_phi4"] / arm["n_phi4"], 3) if arm["n_phi4"] > 0 else None
            out.append({
                "arm": arm["arm"],
                "metric_kind": arm["metric_kind"],
                "n": arm["n"],
                "graded": graded,
                "correct": arm["correct"],
                "accuracy_pct": acc if arm["metric_kind"] == "acc" else None,
                "self_yes_pct": acc if arm["metric_kind"] == "self_yes" else None,
                "abstained": arm["abstained"],
                "mean_a_tau": mean_a,
                "mean_phi4": mean_p4,
                "last_item_id": arm["last_item_id"],
            })
        return out

    def one_line_hud(self, *, max_arms: int = 3) -> str:
        if not self.arms:
            return "HUD: idle (run a benchmark, gateway proxy, or `gem-dashboard probe` to stream live)"
        snaps = self.snapshot_arms()[-max_arms:]
        parts: list[str] = []
        for s in snaps:
            label = s["arm"]
            if len(label) > 22:
                label = label[:19] + "..."
            if s["graded"] > 0 and s["metric_kind"] == "self_yes":
                piece = f"{label} YES={s['correct']}/{s['graded']} ({s['self_yes_pct']:.0f}%)"
            elif s["graded"] > 0:
                piece = f"{label} {s['correct']}/{s['graded']} ({s['accuracy_pct']:.0f}%)"
            else:
                piece = f"{label} n={s['n']}"
            if s["abstained"] > 0:
                piece += f" abst={s['abstained']}"
            parts.append(piece)
        tail = f" | last={self.last_item_id}" if self.last_item_id else ""
        return "HUD: " + " | ".join(parts) + tail

    def format_scoreboard(self) -> str:
        snaps = self.snapshot_arms()
        if not snaps:
            return "No scored or probed runs recorded in this session yet."
        lines = [
            f"{'ARM / MODEL':<30} {'N':>4} {'SCORE':>18} {'ABST':>5} {'A_tau':>6} {'Phi_4':>6} {'LAST':<12}",
            "-" * 87,
        ]
        for s in snaps:
            if s["graded"] > 0 and s["metric_kind"] == "self_yes":
                acc_s = f"YES {s['correct']}/{s['graded']} ({s['self_yes_pct']:4.1f}%)"
            elif s["graded"] > 0:
                acc_s = f"ACC {s['correct']}/{s['graded']} ({s['accuracy_pct']:4.1f}%)"
            else:
                acc_s = "-"
            a_s = f"{s['mean_a_tau']:.2f}" if s["mean_a_tau"] is not None else "-"
            p_s = f"{s['mean_phi4']:.3f}" if s["mean_phi4"] is not None else "-"
            lines.append(
                f"{s['arm'][:30]:<30} {s['n']:>4} {acc_s:>18} {s['abstained']:>5} {a_s:>6} {p_s:>6} {s['last_item_id'][:12]:<12}"
            )
        return "\n".join(lines)

    def item_diff(self, item_id: str) -> list[dict[str, Any]]:
        bucket = self.items.get(str(item_id).strip())
        if not bucket:
            return []
        return list(bucket.values())

    def format_item_diff(self, item_id: str) -> str:
        rows = self.item_diff(item_id)
        if not rows:
            return ""
        lines = [
            f"=== SIDE-BY-SIDE ITEM DIFF: {item_id} ({len(rows)} arms/models) ===",
            f"{'ARM / MODEL':<26} {'PRED':<6} {'GOLD':<5} {'RES':<5} {'A':>2} {'Phi4':>6} {'ACTION':<14} {'TOP SIMPLEX'}",
            "-" * 92,
        ]
        for r in rows:
            if r.get("metric_kind") == "self_yes":
                res = "YES" if r["correct"] is True else ("NO" if r["correct"] is False else "-")
            else:
                res = "OK" if r["correct"] is True else ("MISS" if r["correct"] is False else "-")
            a_s = str(r["a_tau"]) if r["a_tau"] is not None else "-"
            p_s = f"{r['phi4']:.3f}" if isinstance(r["phi4"], (int, float)) else "-"
            lines.append(
                f"{r['arm'][:26]:<26} {r['pred'][:6]:<6} {r['gold'][:5]:<5} {res:<5} {a_s:>2} {p_s:>6} {r['action'][:14]:<14} {r['simplex']}"
            )
        return "\n".join(lines)
