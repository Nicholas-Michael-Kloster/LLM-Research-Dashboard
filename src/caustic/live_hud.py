"""O(1) Live Run HUD scoreboard and side-by-side Item Diff engine for GEM sessions.

Maintains per-arm/model running accuracy, A_tau, Phi_4, and abstention counts plus
a bounded per-item comparison index so GTK3, Qt6, and the CLI (`gem-dashboard hud`)
show human-readable progress and model-vs-model diffs instead of raw JSON alone.
"""
from __future__ import annotations

from collections import OrderedDict
from typing import Any, Mapping, Sequence

from .plain_interpreter import parse_event_signals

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
    "ENTROPY_PROBE",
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
            sig_info = parse_event_signals(ev)
            raw_pred = ev.get("pred") or ev.get("choice") or ev.get("selected_token")
            eff_pred = str(raw_pred) if raw_pred not in (None, "", "-") else (sig_info.get("pred") or "-")
            raw_msg = str(ev.get("message") or "").strip()
            bucket[key] = {
                "arm": key,
                "metric_kind": arm["metric_kind"],
                "model": str(ev.get("model") or ev.get("spec") or ""),
                "phase": ph,
                "seq": int(ev.get("seq", 0)),
                "pred": eff_pred,
                "err": sig_info.get("err") or "",
                "message": raw_msg[:160],
                "gold": "-" if arm["metric_kind"] == "self_yes" else str(ev.get("gold") or "-"),
                "correct": ev.get("correct") if isinstance(ev.get("correct"), bool) else None,
                "a_tau": ev.get("a_tau"),
                "phi4": _extract_phi4(ev),
                "action": str(ev.get("action") or ev.get("gate_action") or "-"),
                "simplex": _top_simplex_str(ev.get("simplex")),
                "input_tokens": int(ev.get("input_tokens") or 0),
                "cache_read_tokens": int(ev.get("cache_read_tokens") or 0),
                "cache_hit_pct": float(ev["cache_hit_pct"]) if isinstance(ev.get("cache_hit_pct"), (int, float)) else None,
                "output_tokens": int(ev.get("output_tokens") or 0),
                "thinking_tokens": int(ev.get("thinking_tokens") or 0),
                "thinking_chars": int(ev.get("thinking_chars") or 0),
                "thinking_tokens_est": int(ev.get("thinking_tokens_est") or 0),
                "thinking_truncated": bool(ev.get("thinking_truncated") or False),
                "tool_call_count": int(ev.get("tool_call_count") or 0),
                "tool_names": list(ev.get("tool_names") or []) if isinstance(ev.get("tool_names"), list) else [],
                "tool_a_tau": ev.get("tool_a_tau"),
                "tool_action_entropy_nats": ev.get("tool_action_entropy_nats"),
                "behavioral_regime": str(ev.get("behavioral_regime") or ""),
                "latency_ms": float(ev["latency_ms"]) if isinstance(ev.get("latency_ms"), (int, float)) else None,
                "latency_kind": str(ev.get("latency_kind") or ""),
                "effective_output_tps": float(ev["effective_output_tps"]) if isinstance(ev.get("effective_output_tps"), (int, float)) else None,
                "implied_hidden_compute_flag": bool(ev.get("implied_hidden_compute_flag") or False),
                "effort": str(ev.get("effort") or ""),
                "family": str(ev.get("family") or ""),
                "epistemic_tier": str(ev.get("epistemic_tier") or ""),
                "logprobs_available": ev.get("logprobs_available") if isinstance(ev.get("logprobs_available"), bool) else None,
                "gamma_id_weights": ev.get("gamma_id_weights"),
                "whitebox_peer_witness": dict(ev["whitebox_peer_witness"]) if isinstance(ev.get("whitebox_peer_witness"), Mapping) else None,
                "blackbox_tomography": dict(ev["blackbox_tomography"]) if isinstance(ev.get("blackbox_tomography"), Mapping) else None,
                "event_sha384": str(ev.get("event_sha384") or ""),
                "prev_sha384": str(ev.get("prev_sha384") or ""),
                "tap_key": str(ev.get("tap_key") or ""),
                "tap_contract": str(ev.get("tap_contract") or ""),
                "ts": str(ev.get("ts") or ""),
            }
        self.last_arm = key

    def attach_shadow_witness(self, item_id: str, witness_receipt: Mapping[str, Any]) -> bool:
        """Attach a strictly namespaced local white-box witness receipt without altering hosted gamma_id_weights."""
        bucket = self.items.get(str(item_id).strip())
        if not bucket:
            return False
        wcopy = dict(witness_receipt)
        for row in bucket.values():
            row["whitebox_peer_witness"] = wcopy
        return True

    def attach_blackbox_tomography(self, item_id: str, tomo_receipt: Mapping[str, Any]) -> bool:
        """Attach a Tier 3 black-box Monte Carlo / verbalized calibration receipt (`gamma_id_weights=0`)."""
        bucket = self.items.get(str(item_id).strip())
        if not bucket:
            return False
        tcopy = dict(tomo_receipt)
        for row in bucket.values():
            row["blackbox_tomography"] = tcopy
        return True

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
            return "HUD: idle | ready for eval, proxy :8790, or probe"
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

    @staticmethod
    def _is_operational_trace_rows(rows: Sequence[Mapping[str, Any]]) -> bool:
        if not rows:
            return False
        for r in rows:
            if str(r.get("phase") or "") not in ("AGY_THINKING_TURN", "AGY_EFFORT_SWEEP"):
                return False
            if r.get("logprobs_available") is not False:
                return False
            if isinstance(r.get("correct"), bool):
                return False
            if str(r.get("pred") or "-") not in ("-", ""):
                return False
        return True

    def format_item_diff(self, item_id: str) -> str:
        rows = self.item_diff(item_id)
        if not rows:
            return ""
        if self._is_operational_trace_rows(rows):
            lines = [
                f"=== OPERATIONAL TRACE COMPARISON: {item_id} ({len(rows)} arms/models) ===",
                f"{'ARM / MODEL':<26} {'EFFORT':<7} {'IN':>7} {'CACHE (HIT%)':>16} {'OUT':>6} {'TOOLS':>5} {'LATENCY':>13} {'ACTION'}",
                "-" * 96,
            ]
            for r in rows:
                in_t = int(r.get("input_tokens") or 0)
                ca_t = int(r.get("cache_read_tokens") or 0)
                out_t = int(r.get("output_tokens") or 0)
                denom = in_t + ca_t
                hit_s = f"{(100.0 * ca_t / denom):.1f}%" if denom > 0 else "0.0%"
                cache_col = f"{ca_t:,} ({hit_s})"
                lat = r.get("latency_ms")
                lkind = str(r.get("latency_kind") or "")
                if isinstance(lat, (int, float)) and lat > 0:
                    sec = float(lat) / 1000.0
                    lat_s = f"{sec:.1f}s*" if (lkind == "stale_clamped" or lat >= 599_999.0) else f"{sec:.1f}s"
                else:
                    lat_s = "-"
                eff = str(r.get("effort") or "-")[:7]
                tools = int(r.get("tool_call_count") or 0)
                lines.append(
                    f"{r['arm'][:26]:<26} {eff:<7} {in_t:>7,} {cache_col:>16} {out_t:>6,} {tools:>5} {lat_s:>13} {r['action'][:14]}"
                )
            return "\n".join(lines)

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

    def radar_cells(self, *, limit: int = 200) -> list[dict[str, Any]]:
        """Classify each indexed item into agree_ok | flipped | all_miss | operational | ungraded."""
        out: list[dict[str, Any]] = []
        items_slice = list(self.items.items())[-max(1, int(limit)):]
        for item_id, bucket in items_slice:
            rows = [r for r in bucket.values() if r.get("metric_kind") != "self_yes"]
            if not rows:
                continue
            preds = {str(r.get("pred") or "-") for r in rows}
            graded = [r for r in rows if isinstance(r.get("correct"), bool)]
            ok_cnt = sum(1 for r in graded if r["correct"])
            miss_cnt = len(graded) - ok_cnt
            abst_cnt = sum(1 for r in rows if str(r.get("action") or "").upper() == "ABSTAIN")
            if graded:
                if ok_cnt > 0 and miss_cnt > 0:
                    status = "flipped"
                elif ok_cnt == len(graded):
                    status = "agree_ok" if len(preds) <= 1 else "flipped"
                else:
                    status = "all_miss"
            elif self._is_operational_trace_rows(rows):
                status = "operational"
            else:
                status = "flipped" if len(preds) > 1 else "ungraded"
            out.append({
                "item_id": item_id,
                "status": status,
                "n_arms": len(rows),
                "ok": ok_cnt,
                "miss": miss_cnt,
                "abstained": abst_cnt,
                "distinct_preds": len(preds),
                "latest_seq": max(int(r.get("seq", 0)) for r in rows),
            })
        return out

    def autopsy_item(self, item_id: str) -> dict[str, Any]:
        """0-token deterministic cross-family discordance analysis for an indexed item."""
        iid = str(item_id).strip()
        all_rows = self.item_diff(iid)
        rows = [r for r in all_rows if r.get("metric_kind") != "self_yes"]
        if not rows:
            return {"item_id": iid, "found": False, "pattern": "NO_DATA", "summary": f"No arm records for {iid}."}

        ok_arms = [r for r in rows if r["correct"] is True]
        miss_arms = [r for r in rows if r["correct"] is False]
        abst_arms = [r for r in rows if str(r.get("action") or "").upper() == "ABSTAIN"]
        preds = [str(r.get("pred") or "-") for r in rows if str(r.get("pred") or "-") != "-"]
        unique_preds = sorted(set(preds))
        majority_cnt = max((preds.count(p) for p in unique_preds), default=1)
        dissent_ratio = round(1.0 - (majority_cnt / max(1, len(preds))), 4) if preds else 0.0

        phi4_vals = [(r["arm"], float(r["phi4"])) for r in rows if isinstance(r.get("phi4"), (int, float))]
        a_tau_vals = [(r["arm"], int(r["a_tau"])) for r in rows if isinstance(r.get("a_tau"), (int, float))]
        min_phi4 = min(phi4_vals, key=lambda kv: kv[1]) if phi4_vals else None
        max_phi4 = max(phi4_vals, key=lambda kv: kv[1]) if phi4_vals else None
        max_a = max(a_tau_vals, key=lambda kv: kv[1]) if a_tau_vals else None
        min_a = min(a_tau_vals, key=lambda kv: kv[1]) if a_tau_vals else None

        overconf = [
            r for r in miss_arms
            if isinstance(r.get("phi4"), (int, float))
            and float(r["phi4"]) >= 0.85
            and str(r.get("action") or "").upper() != "ABSTAIN"
        ]
        top_overconf = max(overconf, key=lambda r: float(r["phi4"])) if overconf else None
        is_op_trace = self._is_operational_trace_rows(rows)

        if ok_arms and not miss_arms:
            pattern = "UNANIMOUS_CORRECT"
        elif miss_arms and not ok_arms:
            pattern = "ABSTAIN_CONTAINED" if abst_arms else "ALL_ARMS_MISSED"
        elif ok_arms and miss_arms:
            if top_overconf is not None:
                pattern = "CONFIDENT_BLUFF_DIVERGENCE"
            else:
                pattern = "FLIPPED_RESCUE_OR_REGRESSION"
        elif is_op_trace:
            pattern = "OPERATIONAL_TRACE_ONLY"
        else:
            pattern = "SPLIT_DISAGREEMENT" if len(unique_preds) > 1 else "UNGRADED_CONSENSUS"

        gold = next((r["gold"] for r in rows if r["gold"] != "-"), "-")
        if is_op_trace:
            tot_in = sum(int(r.get("input_tokens") or 0) for r in rows)
            tot_cache = sum(int(r.get("cache_read_tokens") or 0) for r in rows)
            tot_out = sum(int(r.get("output_tokens") or 0) for r in rows)
            tot_think = sum(int(r.get("thinking_tokens") or 0) for r in rows)
            tot_think_est = sum(int(r.get("thinking_tokens_est") or 0) for r in rows)
            tot_tools = sum(int(r.get("tool_call_count") or 0) for r in rows)
            denom = tot_in + tot_cache
            hit_pct = (100.0 * tot_cache / denom) if denom > 0 else 0.0
            think_disp = f"think={tot_think:,}" if tot_think > 0 else (f"think_est~{tot_think_est:,}" if tot_think_est > 0 else "think=0")
            regimes = [str(r.get("behavioral_regime") or "") for r in rows if r.get("behavioral_regime")]
            reg_tail = f" | regime={regimes[-1]}" if regimes else ""
            notes: list[str] = [
                f"Pattern={pattern} | arms={len(rows)} | logprobs=unavailable (gamma_ID=0){reg_tail}",
                f"Operational totals: in={tot_in:,} | cache={tot_cache:,} ({hit_pct:.1f}% hit) | out={tot_out:,} | {think_disp} | tools={tot_tools}",
            ]
            witness = next((r.get("whitebox_peer_witness") for r in rows if isinstance(r.get("whitebox_peer_witness"), Mapping)), None)
            if witness is not None:
                notes.append(
                    f"Local White-Box Witness ({witness.get('witness_model')}, peer_gamma_ID={witness.get('peer_gamma_id_weights')}): "
                    f"A_tau={witness.get('peer_a_tau')} Phi_4={float(witness.get('peer_phi4', 0.0)):.3f} "
                    f"H={float(witness.get('peer_h_nats', 0.0)):.3f} gate={witness.get('peer_decision_gate')} [privacy={witness.get('privacy_mode')}]"
                )
            tomo = next((r.get("blackbox_tomography") for r in rows if isinstance(r.get("blackbox_tomography"), Mapping)), None)
            if tomo is not None:
                notes.append(
                    f"Black-Box Tomography ({tomo.get('distribution_source')}, gamma_ID=0): "
                    f"A_tau={tomo.get('a_tau')} Phi_4={float(tomo.get('phi4', 0.0)):.3f} H={float(tomo.get('h_nats', 0.0)):.3f}"
                )
            tap_convs = sorted({str(r.get("tap_key") or "").split(":", 1)[0][:8] for r in rows if ":" in str(r.get("tap_key") or "")})
            if len(tap_convs) > 1:
                notes.append(f"Legacy step-ID collision detected across {len(tap_convs)} conversations ({', '.join(tap_convs)})")
            stale_arms = [
                r["arm"] for r in rows
                if str(r.get("latency_kind") or "") == "stale_clamped"
                or (isinstance(r.get("latency_ms"), (int, float)) and float(r["latency_ms"]) >= 599_999.0)
            ]
            if stale_arms:
                notes.append(f"Stale turn-latency clamp flagged on: {', '.join(stale_arms[:4])}")
        else:
            notes = [
                f"Pattern={pattern} | gold={gold} | OK={len(ok_arms)} MISS={len(miss_arms)} ABST={len(abst_arms)} | dissent={dissent_ratio:.2f} ({'/'.join(unique_preds)})"
            ]
            if min_phi4 and max_phi4 and min_phi4[0] != max_phi4[0]:
                notes.append(f"Sharpness spread: min Phi_4={min_phi4[1]:.3f} ({min_phi4[0]}) -> max Phi_4={max_phi4[1]:.3f} ({max_phi4[0]})")
            if min_a and max_a and max_a[1] > min_a[1]:
                notes.append(f"Accessible volume collapse: A_tau {max_a[1]} ({max_a[0]}) -> {min_a[1]} ({min_a[0]})")
            if top_overconf is not None:
                notes.append(
                    f"Overconfident error (high sharpness miss): {top_overconf['arm']} picked {top_overconf['pred']} at Phi_4={float(top_overconf['phi4']):.3f}"
                )
            if ok_arms and miss_arms:
                notes.append(f"Verified correct: {', '.join(r['arm'] for r in ok_arms[:4])} | Incorrect: {', '.join(r['arm'] for r in miss_arms[:4])}")

        return {
            "item_id": iid,
            "found": True,
            "pattern": pattern,
            "gold": gold,
            "n_arms": len(rows),
            "ok_count": len(ok_arms),
            "miss_count": len(miss_arms),
            "abstain_count": len(abst_arms),
            "dissent_ratio": dissent_ratio,
            "unique_preds": unique_preds,
            "top_bluff_arm": top_overconf["arm"] if top_overconf else None,
            "top_overconfident_error_arm": top_overconf["arm"] if top_overconf else None,
            "operational_trace_only": is_op_trace,
            "whitebox_peer_witness": next((r.get("whitebox_peer_witness") for r in rows if isinstance(r.get("whitebox_peer_witness"), Mapping)), None),
            "blackbox_tomography": next((r.get("blackbox_tomography") for r in rows if isinstance(r.get("blackbox_tomography"), Mapping)), None),
            "notes": notes,
            "summary": " | ".join(notes),
        }

    def format_autopsy(self, item_id: str) -> str:
        info = self.autopsy_item(item_id)
        if not info.get("found"):
            return info["summary"]
        header = f"=== CROSS-FAMILY DISCORDANCE: {info['item_id']} [{info['pattern']}] ==="
        return "\n".join([header] + [f"  - {line}" for line in info["notes"]])

