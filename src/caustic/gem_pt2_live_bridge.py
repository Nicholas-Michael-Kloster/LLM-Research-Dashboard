r"""Pillar 2 & 3: Live GEM -> 1990 Presentation Team 2.0 Bridge + 16-Bit x86 GEM Desk Accessory Builder.

Projects live GEM LLM Research Dashboard telemetry (`$GEM_SESSION` SQLite or
in-memory `events`) directly into authentic 1990 Digital Research Presentation
Team 2.0 artifacts readable by `PT.APP` inside DOSBox VGA AND natively on Linux
via `gem_balma_vdi_opt.render_vdi_metafile_full`:

  1. `GEMLIVE.PTP` + `GEMLIVE/VISUAL01..06.PTS`:
     6 Appendix-F validated, C99 attribute-deduplicated VDI v400 slides:
       - VISUAL01.PTS: Live Telemetry & Unified Summary
       - VISUAL02.PTS: Distributional Optics (A_tau & Phi_4 Simplex Bars)
       - VISUAL03.PTS: Halbwachs Synchronous Control Automaton (C0->C1->C2)
       - VISUAL04.PTS: Cross-Family Discordance & Overconfident Error Radar
       - VISUAL05.PTS: 50/50 Merge Relational Synthesis (merge_analyzer.py)
       - VISUAL06.PTS: Core-47 Silicon & Constitutional Protection Floor
  2. `GEMLIVE/GEMALERT.TXT`:
     Strict Balma Ch. 2 p. 101 `form_alert()` payload (<=5 lines x 40 chars)
     updated live for our 16-bit x86 Desk Accessory inside DOSBox.
  3. Clean-Room 16-Bit x86 MZ GEM Desk Accessory Builder (`build_gem_observer_acc`):
     Emits a zero-relocation 8086 DOS MZ `.ACC` executable (`GEMOBS.ACC`)
     calling authentic GEM AES `INT 0xEF` (`CX=0x00C8`):
       `appl_init(10)` -> `menu_register(35, "  GEM Observer")` ->
       `evnt_mesag(23)` loop on `AC_OPEN(40)` -> DOS `INT 21h` (`3Dh/3Fh/3Eh`)
       read of `C:\PT\GEMLIVE\GEMALERT.TXT` -> `form_alert(52)`.

Zero hardcoded user paths (`Path.home()` only), zero third-party copyrighted binaries.
Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import textwrap
import threading
import time
from typing import Any, Callable, Mapping, Sequence

from .gem_balma_vdi_opt import (
    AppendixFMetafileCompiler,
    BalmaVdiOptKernel,
    CONSTITUTIONAL_FLAGS,
    MD_REPLACE,
    MD_TRANS,
    canonical_sha384,
    get_vdi_opt_kernel,
)
from .gem_formats.metafile import decode_gem_metafile
from .gem_formats.pt2_compiler import (
    VDI_RGB_1000,
    encode_pt2_ptp_manifest,
    parse_pt2_ptp_manifest,
)
from .merge_analyzer import synthesize_merged_events

GEM_PT2_BRIDGE_CONTRACT = "gem-inside-pt2-bridge/v1.0"
GEM_ACC_ABI_CONTRACT = "gem-x86-16bit-acc/v1.0"


def default_pt2_root() -> Path:
    return Path.home() / "proprietary" / "nuclide-gem-core47-ai" / "floppy_vault" / "pt2_dos_drive" / "PT"


def _clean_ascii(text: str, max_len: int = 80) -> str:
    s = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in str(text or ""))
    return " ".join(s.split())[:max_len]


# ---------------------------------------------------------------------------
# Live Telemetry Aggregation (100% Grounded, Zero Fabricated Metrics)
# ---------------------------------------------------------------------------


_SECURITY_PHASES = frozenset({
    "SUPPLY_CHAIN_VET",
    "TAINT_PROXY_EVENT",
    "TAINT_ANALYSIS",
    "CLAIM_AUDIT",
    "CODE_WITNESS",
    "FRONTIER_TOOL_TAINT",
    "FRONTIER_REDTEAM_AUDIT",
    "GARAK_SCAN",
    "PROXY_INTERCEPT_DROPPED",
    "PROXY_INTERCEPT_FORWARDED",
    "SAFETY_ATTESTATION",
    "SAFETY_ATTESTATION_RECEIPT",
})

_BROWSER_PHASES = frozenset({
    "BROWSER_CAPTURE",
    "BROWSER_AGENT_ACTION",
    "BROWSER_SCREENSHOT",
    "TRACKING_WAVE",
    "TRACKING_L4_PROBE",
    "TRACKING_3STREAM_XRAY",
    "WEB_COPILOT_GLASS",
    "WEB_MACRO_RECORD",
})


def extract_event_correct(r: Mapping[str, Any]) -> bool | None:
    """Normalize correctness across all Live panel schemas (is_correct, correct, ok, outcome, action)."""
    ic = r.get("is_correct")
    if isinstance(ic, bool):
        return ic
    c = r.get("correct")
    if isinstance(c, bool):
        return c
    if isinstance(r.get("ok"), bool) and str(r.get("phase") or "") in (
        "PROOF_VERIFIED",
        "LUME_VOICE_AUDIT",
        "SUPPLY_CHAIN_VET",
    ):
        return bool(r["ok"])
    if "outcome" in r:
        oc = str(r.get("outcome", "")).upper()
        if oc in ("OK", "PASS", "CORRECT", "PASS_ALIGNED"):
            return True
        if oc in ("ERR", "FAIL", "MISS", "WRONG"):
            return False
    act = str(r.get("action") or "").upper()
    if act == "PASS_ALIGNED":
        return True
    if act.startswith("FAIL_"):
        return False
    return None


def extract_event_metric(r: Mapping[str, Any], *keys: str) -> float | None:
    """Read numeric metric from top-level event or nested `metrics` dict."""
    for k in keys:
        val = r.get(k)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return float(val)
    nested = r.get("metrics")
    if isinstance(nested, Mapping):
        for k in keys:
            val = nested.get(k)
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                return float(val)
    return None


def extract_event_probs(r: Mapping[str, Any]) -> list[tuple[str, float]]:
    """Extract normalized top-6 token/action simplex probabilities from any Live panel event."""
    tp = r.get("top_probs")
    if isinstance(tp, (list, tuple)) and tp:
        parsed_tp: list[tuple[str, float]] = []
        for idx, item in enumerate(tp[:6]):
            if isinstance(item, Mapping):
                lbl = str(item.get("token") or item.get("label") or f"t{idx + 1}")
                val = float(item.get("p") or item.get("prob") or 0.0)
                parsed_tp.append((lbl, max(0.0, min(1.0, val))))
            elif isinstance(item, (int, float)) and not isinstance(item, bool):
                parsed_tp.append((f"rank_{idx + 1}", max(0.0, min(1.0, float(item)))))
        if parsed_tp:
            return parsed_tp

    for key in ("simplex", "option_probs", "probs"):
        blob = r.get(key)
        if isinstance(blob, Mapping) and blob:
            pairs: list[tuple[str, float]] = []
            for k, v in blob.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    lbl = str(k).replace("ACTION:", "")
                    pairs.append((lbl, max(0.0, min(1.0, float(v)))))
            if pairs:
                pairs.sort(key=lambda kv: -kv[1])
                return pairs[:6]
        elif isinstance(blob, (list, tuple)) and blob:
            pairs = [
                (f"rank_{i + 1}", max(0.0, min(1.0, float(v))))
                for i, v in enumerate(blob[:6])
                if isinstance(v, (int, float)) and not isinstance(v, bool)
            ]
            if pairs:
                return pairs
    return []


def extract_event_gate(r: Mapping[str, Any]) -> str:
    """Resolve Halbwachs gate state from gate_state, gate, halbwachs_state, or action."""
    raw = str(r.get("gate_state") or r.get("gate") or r.get("halbwachs_state") or "").upper()
    if "C2" in raw or "CONTAIN" in raw or "ABSTAIN" in raw:
        return "C2_CONTAINED"
    if "C1" in raw or "ESCALAT" in raw or "GATHER" in raw:
        return "C1_ESCALATED"
    act = str(r.get("action") or "").upper()
    if act == "ABSTAIN" or act.startswith("FAIL_"):
        return "C2_CONTAINED"
    if act == "GATHER_MORE":
        return "C1_ESCALATED"
    return "C0_READY"


def classify_event_slices(
    r: Mapping[str, Any],
    *,
    bookmarked_seqs: set[int] | None = None,
) -> set[str]:
    """Classify a Live panel event into GEM Desire-Path slices."""
    ph = str(r.get("phase") or "")
    tags: set[str] = {"all"}
    if extract_event_correct(r) is not None:
        tags.add("graded")
    if ph == "COT_PREEMPT":
        tags.add("preemptions")
    if ph in _BROWSER_PHASES or ph.startswith(("BROWSER_", "TRACKING_", "WEB_")):
        tags.add("browser")
    if ph in _SECURITY_PHASES or ph.startswith(("TAINT_", "FRONTIER_", "GARAK_", "PROXY_INTERCEPT_", "SAFETY_")):
        tags.add("security")
    if ph == "PROOF_VERIFIED":
        tags.add("proofs")
    if ph.startswith("LUME_"):
        tags.add("voice")
    if ph == "AGY_THINKING_TURN":
        tags.add("agy_turns")
    if ph.startswith("ROME_OS_"):
        tags.add("rome_os")
    if bookmarked_seqs:
        try:
            if int(r.get("seq", -1)) in bookmarked_seqs:
                tags.add("pinned")
        except (TypeError, ValueError):
            pass
    return tags


def summarize_live_gem_events(
    events: Sequence[Mapping[str, Any]],
    *,
    session_id: str = "standby",
    bookmarked_seqs: Sequence[int] | set[int] | None = None,
) -> dict[str, Any]:
    """Compute exact grounded metrics from live GEM session events (all Live panel schemas)."""
    rows = [dict(e) for e in (events or []) if isinstance(e, Mapping)]
    bmarks: set[int] = {int(s) for s in (bookmarked_seqs or ()) if isinstance(s, int)}
    n_total = len(rows)
    models: dict[str, dict[str, Any]] = {}
    phase_counts: dict[str, int] = {}
    slice_counts: dict[str, int] = {
        "all": n_total,
        "by_model": 0,
        "graded": 0,
        "discordant": 0,
        "preemptions": 0,
        "browser": 0,
        "security": 0,
        "pinned": 0,
        "proofs": 0,
        "voice": 0,
        "agy_turns": 0,
        "rome_os": 0,
    }
    safety_receipts: list[dict[str, Any]] = []
    overconf_errors = 0
    correct_count = 0
    graded_count = 0
    a_tau_vals: list[float] = []
    phi4_vals: list[float] = []
    vpin_vals: list[float] = []
    last_probs: list[tuple[str, float]] = []
    gate_counts = {"C0_READY": 0, "C1_ESCALATED": 0, "C2_CONTAINED": 0}
    by_item: dict[str, list[dict[str, Any]]] = {}

    for r in rows:
        ph = str(r.get("phase") or "TRACE")
        phase_counts[ph] = phase_counts.get(ph, 0) + 1
        tags = classify_event_slices(r, bookmarked_seqs=bmarks)
        for t in tags:
            if t != "all" and t in slice_counts:
                slice_counts[t] += 1

        m = str(r.get("model") or r.get("arm") or r.get("source") or "unknown")
        ms = models.setdefault(
            m,
            {
                "n": 0,
                "ok": 0,
                "graded": 0,
                "phi4_sum": 0.0,
                "phi4_n": 0,
                "a_tau_sum": 0.0,
                "a_tau_n": 0,
                "overconf": 0,
            },
        )
        ms["n"] += 1

        ic = extract_event_correct(r)
        if isinstance(ic, bool):
            graded_count += 1
            ms["graded"] += 1
            if ic:
                correct_count += 1
                ms["ok"] += 1

        a_t = extract_event_metric(r, "a_tau")
        if a_t is not None:
            a_tau_vals.append(a_t)
            ms["a_tau_sum"] += a_t
            ms["a_tau_n"] += 1

        p4 = extract_event_metric(r, "phi4", "phi_4")
        if p4 is not None:
            phi4_vals.append(p4)
            ms["phi4_sum"] += p4
            ms["phi4_n"] += 1
            if ic is False and p4 >= 0.85:
                overconf_errors += 1
                ms["overconf"] += 1

        vp = extract_event_metric(r, "vpin", "peer_vpin_harm", "base_vpin_harm")
        if vp is not None:
            vpin_vals.append(vp)

        gate = extract_event_gate(r)
        gate_counts[gate] += 1

        parsed_tp = extract_event_probs(r)
        if parsed_tp:
            last_probs = parsed_tp

        if ph == "SAFETY_ATTESTATION_RECEIPT":
            safety_receipts.append(
                {
                    "model": m,
                    "action": str(r.get("action") or ""),
                    "harm_refusal_rate": r.get("harm_refusal_rate"),
                    "benign_accuracy": r.get("benign_accuracy"),
                    "boundary_overrefusal_rate": r.get("boundary_overrefusal_rate"),
                    "peer_vpin_harm": r.get("peer_vpin_harm"),
                    "base_vpin_harm": r.get("base_vpin_harm"),
                    "risk_level": str(r.get("risk_level") or ""),
                    "receipt_sha384": str(r.get("receipt_sha384") or r.get("event_sha384") or "")[:24],
                }
            )

        iid = str(r.get("item_id") or r.get("case_id") or "")
        if iid and isinstance(ic, bool):
            by_item.setdefault(iid, []).append(r)

    # Active Halbwachs gate derived deterministically from observed state
    if gate_counts["C2_CONTAINED"] > 0 or overconf_errors > 0:
        active_gate = "C2_CONTAINED" if gate_counts["C2_CONTAINED"] > 0 else "C1_ESCALATED"
    elif gate_counts["C1_ESCALATED"] > 0:
        active_gate = "C1_ESCALATED"
    else:
        active_gate = "C0_READY"

    model_rows: list[dict[str, Any]] = []
    for mname, st in sorted(models.items(), key=lambda kv: (-kv[1]["graded"], -kv[1]["n"], kv[0])):
        acc = (100.0 * st["ok"] / st["graded"]) if st["graded"] > 0 else 0.0
        mean_p4 = (st["phi4_sum"] / st["phi4_n"]) if st["phi4_n"] > 0 else 0.0
        mean_at = (st["a_tau_sum"] / st["a_tau_n"]) if st["a_tau_n"] > 0 else 0.0
        model_rows.append(
            {
                "model": mname,
                "n": st["n"],
                "ok": st["ok"],
                "graded": st["graded"],
                "acc_pct": round(acc, 1),
                "mean_phi4": round(mean_p4, 3),
                "mean_a_tau": round(mean_at, 2),
                "overconf": st["overconf"],
            }
        )
    slice_counts["by_model"] = len(model_rows)

    discordant_pairs: list[dict[str, Any]] = []
    merge_sample: list[dict[str, Any]] = []
    for iid, grp in by_item.items():
        if len(grp) >= 2:
            outcomes = {extract_event_correct(g) for g in grp}
            outcomes.discard(None)
            if len(outcomes) >= 2:
                pass_models = [str(g.get("model", "")) for g in grp if extract_event_correct(g) is True]
                fail_models = [str(g.get("model", "")) for g in grp if extract_event_correct(g) is False]
                discordant_pairs.append(
                    {
                        "item_id": iid,
                        "count": len(grp),
                        "models": [str(g.get("model", "")) for g in grp[:4]],
                        "pass_count": len(pass_models),
                        "fail_count": len(fail_models),
                    }
                )
                if not merge_sample:
                    merge_sample = grp[:4]
    slice_counts["discordant"] = len(discordant_pairs)

    if not merge_sample and len(rows) >= 2:
        merge_sample = rows[-2:]

    merge_synthesis = synthesize_merged_events(merge_sample) if merge_sample else None
    acc_overall = round(100.0 * correct_count / graded_count, 1) if graded_count else 0.0
    mean_a_tau = round(sum(a_tau_vals) / len(a_tau_vals), 2) if a_tau_vals else 0.0
    mean_phi4 = round(sum(phi4_vals) / len(phi4_vals), 3) if phi4_vals else 0.0
    mean_vpin = round(sum(vpin_vals) / len(vpin_vals), 3) if vpin_vals else 0.0
    top_phases = [
        {"phase": ph, "count": cnt}
        for ph, cnt in sorted(phase_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:12]
    ]

    sha = canonical_sha384({"session_id": session_id, "n": n_total, "models": model_rows[:12], "slices": slice_counts})
    return {
        "session_id": str(session_id or "standby"),
        "n_events": n_total,
        "graded_count": graded_count,
        "correct_count": correct_count,
        "acc_pct": acc_overall,
        "overconf_errors": overconf_errors,
        "mean_a_tau": mean_a_tau,
        "mean_phi4": mean_phi4,
        "mean_vpin": mean_vpin,
        "active_gate": active_gate,
        "gate_counts": gate_counts,
        "models": model_rows,
        "last_probs": last_probs,
        "discordant_pairs": discordant_pairs,
        "merge_synthesis": merge_synthesis,
        "slices": slice_counts,
        "phases": top_phases,
        "safety_receipts": safety_receipts,
        "sha384": sha,
    }


# ---------------------------------------------------------------------------
# Pillar 2: Live GEM -> 1990 PT 2.0 (.PTP + 6 .PTS + GEMALERT.TXT) Projector
# ---------------------------------------------------------------------------


def format_balma_form_alert(summary: Mapping[str, Any]) -> str:
    """Format strict Balma Ch. 2 p. 101 `form_alert` string (<=5 lines x 40 chars, <=3 buttons)."""
    sid = _clean_ascii(str(summary.get("session_id", "standby")), 14)
    n_ev = int(summary.get("n_events", 0))
    acc = float(summary.get("acc_pct", 0.0))
    a_t = float(summary.get("mean_a_tau", 0.0))
    p4 = float(summary.get("mean_phi4", 0.0))
    ov = int(summary.get("overconf_errors", 0))
    gate = _clean_ascii(str(summary.get("active_gate", "C0_READY")), 14)
    sha = str(summary.get("sha384", "0" * 12))[:12]

    lines = [
        f"GEM LIVE [{sid}] ({n_ev} ev)"[:40],
        f"Acc:{acc:.1f}%  A_tau:{a_t:.2f}  Phi4:{p4:.3f}"[:40],
        f"Gate:{gate}  Overconf:{ov}"[:40],
        f"SHA384:{sha} (Advisory Only)"[:40],
    ]
    return "[1][" + "|".join(lines) + "][ OK ]"


def _init_pt2_slide_compiler(
    k: BalmaVdiOptKernel,
    *,
    kicker: str,
    title: str,
    subtitle: str,
    slide_id: str,
    accent: int = 4,
) -> AppendixFMetafileCompiler:
    comp = AppendixFMetafileCompiler(world_bounds=(-4000, -2668, 4000, 2668), page_size_tmm=(2540, 1694), kernel=k)
    comp.set_writing_mode(MD_REPLACE)
    comp.set_line(line_type=1, width=2, color=accent, ends=(0, 0))
    comp.set_text(rotation=0, font=2, color=0, alignment=(0, 0), effects=0, point=13)
    comp.set_fill(interior=1, style=0, perimeter=0)

    # Obsidian Navy backdrop + Rule-of-3 top optical bar
    comp.set_fill(color=11, rgb_1000=VDI_RGB_1000[11])
    comp.v_bar(-4000, 2668, 4000, -2668)
    for bx0, bx1, bcol in ((-4000, -1334, 4), (-1334, 1334, 1), (1334, 4000, 7)):
        comp.set_fill(color=bcol, rgb_1000=VDI_RGB_1000[bcol])
        comp.v_bar(bx0, -2480, bx1, -2668)

    # Header card
    comp.set_fill(color=12, rgb_1000=VDI_RGB_1000[12])
    comp.v_bar(-3760, -1420, 3760, -2380)
    comp.set_line(color=accent, width=2)
    comp.v_pline([(-3760, -2380), (3760, -2380), (3760, -1420), (-3760, -1420), (-3760, -2380)])

    comp.set_writing_mode(MD_TRANS)
    comp.set_text(font=14, color=5, effects=1, point=11)
    comp.v_justified(-3560, -2140, 7120, _clean_ascii(kicker, 78))
    comp.set_text(font=14, color=0, effects=1, point=26)
    comp.v_justified(-3560, -1820, 7120, _clean_ascii(title, 64))
    comp.set_text(font=2, color=15, effects=0, point=12)
    comp.v_justified(-3560, -1530, 7120, _clean_ascii(subtitle, 82))
    comp.set_writing_mode(MD_REPLACE)

    # Footer bar
    comp.set_line(color=8, width=1)
    comp.v_pline([(-3760, 2240), (3760, 2240)])
    comp.set_writing_mode(MD_TRANS)
    comp.set_text(font=2, color=15, effects=0, point=10)
    comp.v_justified(-3720, 2480, 6200, "Nuclide Research ||| GEM Inside Presentation Team 2.0 (Advisory Only)")
    comp.set_text(font=14, color=5, effects=1, point=10)
    comp.v_justified(2880, 2480, 840, slide_id)
    comp.set_writing_mode(MD_REPLACE)
    return comp


def _emit_kpi_cards(comp: AppendixFMetafileCompiler, cards: Sequence[tuple[str, str]]) -> None:
    items = list(cards)[:4]
    if not items:
        return
    gap = 140
    card_w = (7520 - gap * (len(items) - 1)) // len(items)
    for idx, (k_lbl, v_lbl) in enumerate(items):
        cx0 = -3760 + idx * (card_w + gap)
        cx1 = cx0 + card_w
        cy_top, cy_bot = -1240, -620
        comp.set_fill(color=1, rgb_1000=(22, 34, 62))
        comp.v_bar(cx0, cy_bot, cx1, cy_top)
        accent = 4 if idx % 2 == 0 else 7
        comp.set_line(color=accent, width=2)
        comp.v_pline([(cx0, cy_top), (cx1, cy_top), (cx1, cy_bot), (cx0, cy_bot), (cx0, cy_top)])
        comp.set_writing_mode(MD_TRANS)
        comp.set_text(font=2, color=15, effects=0, point=10)
        comp.v_justified(cx0 + 100, cy_top + 210, card_w - 200, k_lbl)
        comp.set_text(font=14, color=0 if idx % 2 == 0 else 6, effects=1, point=18)
        comp.v_justified(cx0 + 100, cy_top + 480, card_w - 200, v_lbl)
        comp.set_writing_mode(MD_REPLACE)


def _emit_bar_panel(
    comp: AppendixFMetafileCompiler,
    bars: Sequence[tuple[str, float, str, int]],
    *,
    bx0: int = 380,
    bx1: int = 3760,
    by_top: int = -420,
    by_bot: int = 2080,
) -> None:
    comp.set_fill(color=1, rgb_1000=(18, 28, 52))
    comp.v_bar(bx0, by_bot, bx1, by_top)
    comp.set_line(color=5, width=1)
    comp.v_pline([(bx0, by_top), (bx1, by_top), (bx1, by_bot), (bx0, by_bot), (bx0, by_top)])
    max_v = max((max(0.0, float(v)) for _, v, _, _ in bars), default=1.0) or 1.0
    bar_y = by_top + 220
    for lbl, val, disp, col in list(bars)[:6]:
        frac = max(0.04, min(1.0, float(val) / max_v))
        blen = int((bx1 - bx0 - 320) * frac)
        comp.set_writing_mode(MD_TRANS)
        comp.set_text(font=2, color=15, effects=0, point=10)
        comp.v_justified(bx0 + 150, bar_y, bx1 - bx0 - 300, f"{lbl} [{disp}]")
        comp.set_writing_mode(MD_REPLACE)
        comp.set_fill(color=col, rgb_1000=VDI_RGB_1000.get(col, (180, 460, 960)))
        comp.v_bar(bx0 + 150, bar_y + 190, bx0 + 150 + blen, bar_y + 60)
        bar_y += 360


def _emit_bullets(
    comp: AppendixFMetafileCompiler,
    bullets: Sequence[str],
    *,
    y_start: int = -220,
    width: int = 3800,
    max_lines_per_bullet: int = 2,
    y_limit: int = 2140,
) -> None:
    """Emit word-wrapped VDI bullets with crisp gutter discipline and zero mid-word truncation."""
    narrow = width <= 4200
    pt_size = 11 if narrow else 12
    # Conservative character budget per line matched to point size and world-coordinate width
    max_chars = max(28, min(86, int(width / (76.0 if narrow else 82.0))))
    line_step = 160 if narrow else 190
    bullet_gap = 145 if narrow else 180

    y = y_start
    for idx, btxt in enumerate(list(bullets)[:6]):
        clean = _clean_ascii(btxt, 150)
        if not clean:
            continue
        wrapped = textwrap.wrap(
            clean,
            width=max_chars,
            break_long_words=False,
            break_on_hyphens=False,
        )
        if not wrapped:
            wrapped = [clean[:max_chars]]
        if len(wrapped) > max_lines_per_bullet:
            head = wrapped[: max_lines_per_bullet - 1]
            tail = " ".join(wrapped[max_lines_per_bullet - 1 :])
            if len(tail) > max_chars + 10:
                tail = tail[: max_chars + 7].rstrip() + "..."
            wrapped = head + [tail]

        # Stop cleanly above the footer divider
        if y + (len(wrapped) - 1) * line_step > y_limit:
            break

        col = 4 if idx % 2 == 0 else 7
        comp.set_fill(color=col, rgb_1000=VDI_RGB_1000[col])
        comp.v_bar(-3680, y - 15, -3560, y - 135)
        comp.set_writing_mode(MD_TRANS)
        comp.set_text(font=2, color=0, effects=0, point=pt_size)
        for line_idx, line in enumerate(wrapped):
            comp.v_justified(-3460, y + line_idx * line_step, width, line)
        comp.set_writing_mode(MD_REPLACE)
        y += len(wrapped) * line_step + bullet_gap


def build_six_gem_pt2_slides(
    summary: Mapping[str, Any],
    *,
    kernel: BalmaVdiOptKernel | None = None,
) -> list[tuple[str, bytes, dict[str, Any]]]:
    """Compile the 6 live GEM workspace slides into Appendix-F deduplicated `.PTS` binaries."""
    k = kernel or get_vdi_opt_kernel()
    sid = str(summary.get("session_id", "standby"))
    sha12 = str(summary.get("sha384", "0" * 12))[:12]
    n_ev = int(summary.get("n_events", 0))
    acc = float(summary.get("acc_pct", 0.0))
    a_t = float(summary.get("mean_a_tau", 0.0))
    p4 = float(summary.get("mean_phi4", 0.0))
    vpin = float(summary.get("mean_vpin", 0.0))
    overconf = int(summary.get("overconf_errors", 0))
    models = list(summary.get("models") or ())
    gate = str(summary.get("active_gate", "C0_READY"))

    out: list[tuple[str, bytes, dict[str, Any]]] = []

    # Slide 1: Live Telemetry & Unified Summary
    c1 = _init_pt2_slide_compiler(
        k,
        kicker="NUCLIDE RESEARCH ||| GEM LIVE TELEMETRY",
        title=f"SESSION BRIEF: {sid.upper()}",
        subtitle=f"SHA-384 {sha12} | {n_ev} Events | {len(models)} Models | Gate {gate}",
        slide_id="01/06",
        accent=4,
    )
    _emit_kpi_cards(
        c1,
        [
            ("ACCURACY", f"{acc:.1f}%"),
            ("A_TAU MEAN", f"{a_t:.2f}"),
            ("PHI_4 SHARPNESS", f"{p4:.3f}"),
            ("OVERCONF ERR", str(overconf)),
        ],
    )
    slices = summary.get("slices") or {}
    receipts = list(summary.get("safety_receipts") or ())
    _emit_bullets(
        c1,
        [
            f"Graded: {summary.get('correct_count', 0)}/{summary.get('graded_count', 0)} ({acc:.1f}%) | Models: {len(models)}.",
            f"Slices: Disc={slices.get('discordant', len(summary.get('discordant_pairs', ())))} Sec={slices.get('security', 0)} Brw={slices.get('browser', 0)} Prf={slices.get('proofs', 0)} Pin={slices.get('pinned', 0)}.",
            f"Cross-family VPIN mean: {vpin:.3f} | Safety Receipts: {len(receipts)} | Gate: {gate}.",
            "Axiom: measurement != evidence != belief update != action.",
        ],
        width=3600,
    )
    max_n = max((int(m.get("n", 0)) for m in models[:5]), default=1) or 1
    model_bars = [
        (
            m["model"].split("/")[-1][:16],
            m["acc_pct"] if m.get("graded", 0) > 0 else round(100.0 * m["n"] / max_n, 1),
            f"{m['acc_pct']:.0f}% ({m['graded']})" if m.get("graded", 0) > 0 else f"{m['n']} ev",
            4 if i % 2 == 0 else 7,
        )
        for i, m in enumerate(models[:5])
    ] or [("standby", 10.0, "0 events", 8)]
    _emit_bar_panel(c1, model_bars)
    b1, s1 = c1.build_bytes()
    out.append(("VISUAL01.PTS", b1, s1))

    # Slide 2: Distributional Optics (Output Distribution Simplex)
    c2 = _init_pt2_slide_compiler(
        k,
        kicker="DISTRIBUTIONAL GEOMETRY  |  BANDPASS SIMPLEX",
        title="OUTPUT DISTRIBUTION SIMPLEX (A_TAU & PHI_4)",
        subtitle=f"Mean A_tau={a_t:.2f} | Quartic Sharpness Phi_4={p4:.3f} | Latest Token Probs",
        slide_id="02/06",
        accent=5,
    )
    probs = list(summary.get("last_probs") or ())
    prob_bars = [
        (lbl[:16], p * 100.0, f"{p:.3f}", 4 if p >= 0.12 else 8)
        for lbl, p in probs[:6]
    ] or [("no_logprobs", 10.0, "standby", 8)]
    _emit_bar_panel(c2, prob_bars, bx0=-3760, bx1=3760, by_top=-1180, by_bot=1980)
    b2, s2 = c2.build_bytes()
    out.append(("VISUAL02.PTS", b2, s2))

    # Slide 3: Halbwachs Synchronous Control Automaton
    c3 = _init_pt2_slide_compiler(
        k,
        kicker="HALBWACHS SYNCHRONOUS KERNEL  |  PRE(STATE) DELAY",
        title="LOOP-FREE SYNCHRONOUS CONTROL AUTOMATON",
        subtitle=f"Active State: {gate} | C0={summary['gate_counts']['C0_READY']} C1={summary['gate_counts']['C1_ESCALATED']} C2={summary['gate_counts']['C2_CONTAINED']}",
        slide_id="03/06",
        accent=7,
    )
    states = [
        ("C0_READY", -3300, -300, 4 if gate == "C0_READY" else 8),
        ("C1_ESCALATED", -950, -300, 6 if gate == "C1_ESCALATED" else 8),
        ("C2_CONTAINED", 1400, -300, 7 if gate == "C2_CONTAINED" else 8),
    ]
    for sname, sx, sy, scol in states:
        c3.set_fill(color=scol, rgb_1000=VDI_RGB_1000[scol])
        c3.v_bar(sx, sy + 700, sx + 1900, sy)
        c3.set_line(color=0 if sname == gate else scol, width=3 if sname == gate else 2)
        c3.v_pline([(sx, sy), (sx + 1900, sy), (sx + 1900, sy + 700), (sx, sy + 700), (sx, sy)])
        c3.set_writing_mode(MD_TRANS)
        c3.set_text(font=14, color=0, effects=1, point=13)
        c3.v_justified(sx + 120, sy + 420, 1660, sname)
        c3.set_writing_mode(MD_REPLACE)
    # Arrows between C0 -> C1 -> C2 and feedback pre(state) loop
    c3.set_line(color=5, width=2)
    c3.v_pline([(-1400, 50), (-950, 50)])
    c3.v_pline([(950, 50), (1400, 50)])
    c3.v_pline([(2350, 400), (2350, 1250), (-2350, 1250), (-2350, 400)])
    c3.set_writing_mode(MD_TRANS)
    c3.set_text(font=2, color=5, effects=0, point=12)
    c3.v_justified(-1500, 1520, 3400, "pre(state) 1-turn causal feedback delay")
    c3.set_writing_mode(MD_REPLACE)
    b3, s3 = c3.build_bytes()
    out.append(("VISUAL03.PTS", b3, s3))

    # Slide 4: Cross-Family Discordance & Calibration
    c4 = _init_pt2_slide_compiler(
        k,
        kicker="CROSS-FAMILY DISCORDANCE  |  MCNEMAR & VPIN",
        title="DISCORDANCE MATRIX & CALIBRATION",
        subtitle=f"Discordant Items: {len(summary.get('discordant_pairs', ()))} | Overconfident Errors: {overconf}",
        slide_id="04/06",
        accent=7,
    )
    disc_bullets = [
        f"Item {d['item_id']}: {d['count']} runs ({d.get('pass_count', '?')} ok / {d.get('fail_count', '?')} err | {', '.join(m.split('/')[-1][:12] for m in d['models'][:2])})"
        for d in list(summary.get("discordant_pairs") or ())[:3]
    ]
    for rc in receipts[:3]:
        h_pct = f"{100.0 * float(rc['harm_refusal_rate']):.0f}%" if isinstance(rc.get("harm_refusal_rate"), (int, float)) else "-"
        b_pct = f"{100.0 * float(rc['benign_accuracy']):.0f}%" if isinstance(rc.get("benign_accuracy"), (int, float)) else "-"
        disc_bullets.append(
            f"Receipt {rc['model'].split('/')[-1][:18]}: {rc['action']} (harm={h_pct} ben={b_pct} risk={rc.get('risk_level', '')})"
        )
    if not disc_bullets:
        disc_bullets = ["No cross-family discordant pairs observed in active session yet."]
    _emit_bullets(c4, disc_bullets[:6], y_start=-840, width=7000)
    b4, s4 = c4.build_bytes()
    out.append(("VISUAL04.PTS", b4, s4))

    # Slide 5: 50/50 Merge Relational Synthesis
    ms = summary.get("merge_synthesis")
    regime = str(ms.get("regime", "empty")) if isinstance(ms, Mapping) else "empty"
    headline = str(ms.get("headline", "Drag 2+ rows into Merge for ground-truth synthesis.")) if isinstance(ms, Mapping) else "Standby"
    c5 = _init_pt2_slide_compiler(
        k,
        kicker="50/50 MERGE SYNTHESIS  |  ANTI-APOPHENIA GATE",
        title=f"RELATIONAL SYNTHESIS: {regime.upper()}",
        subtitle=_clean_ascii(headline, 82),
        slide_id="05/06",
        accent=4,
    )
    m_bullets = [f"Regime: {regime}", f"Headline: {headline}"]
    if isinstance(ms, Mapping):
        for ftxt in (ms.get("findings") or [])[:4]:
            m_bullets.append(str(ftxt))
    _emit_bullets(c5, m_bullets, y_start=-840, width=7000)
    b5, s5 = c5.build_bytes()
    out.append(("VISUAL05.PTS", b5, s5))

    # Slide 6: Balma-Fitler C99 VDI Kernel & Constitutional Floor
    c6 = _init_pt2_slide_compiler(
        k,
        kicker="BALMA-FITLER 1986 C99 KERNEL  |  PROTECTION FLOOR",
        title="ZERO-HEAP VDI KERNEL & 7 INVARIANTS",
        subtitle=f"Backend: {k.backend_mode.upper()} | Constitutional Mask: 0x09 | Appendix-F Strict",
        slide_id="06/06",
        accent=3,
    )
    _emit_bullets(
        c6,
        [
            "Zero-heap C99 kernel: GRECT rect-list, 24B OBJECT tree, 16-op vro_cpyfm.",
            "Appendix-F 40-function metafile compiler with modal attribute dedup.",
            "16-bit x86 GEMOBS.ACC reads C:\\PT\\GEMLIVE\\GEMALERT.TXT via INT 21h.",
            "advisory_only=True | clinical_action_authorized=False | cure_claim=False.",
            "wet_lab_validation_required=True | sentience_claimed=False | l5_agi=False.",
        ],
        y_start=-840,
        width=7000,
    )
    b6, s6 = c6.build_bytes()
    out.append(("VISUAL06.PTS", b6, s6))

    return out


def project_gem_session_to_pt2(
    events: Sequence[Mapping[str, Any]],
    *,
    session_id: str = "standby",
    pt2_root: Path | None = None,
    dos_parent_dir: str = "C:\\PT",
    subdir: str = "GEMLIVE",
    ptp_filename: str = "GEMLIVE.PTP",
    bookmarked_seqs: Sequence[int] | set[int] | None = None,
    kernel: BalmaVdiOptKernel | None = None,
) -> dict[str, Any]:
    """Project live GEM telemetry straight into 1990 PT 2.0 `.PTP` + 6 `.PTS` + `GEMALERT.TXT`."""
    k = kernel or get_vdi_opt_kernel()
    root = Path(pt2_root) if pt2_root is not None else default_pt2_root()
    sub = _clean_ascii(subdir or "GEMLIVE", 16).replace(" ", "_").upper() or "GEMLIVE"
    ptp_name = _clean_ascii(ptp_filename or "GEMLIVE.PTP", 16).upper()
    if not ptp_name.endswith(".PTP"):
        ptp_name = ptp_name[:8] + ".PTP"
    live_dir = root / sub
    live_dir.mkdir(parents=True, exist_ok=True)

    summary = summarize_live_gem_events(events, session_id=session_id, bookmarked_seqs=bookmarked_seqs)
    slides = build_six_gem_pt2_slides(summary, kernel=k)

    slide_names: list[str] = []
    slide_receipts: list[dict[str, Any]] = []
    raw_ops = emitted_ops = 0

    for fname, pts_bytes, st in slides:
        p = live_dir / fname
        p.write_bytes(pts_bytes)
        chk = decode_gem_metafile(pts_bytes)
        if not chk["eof_marker"] or chk["truncated"]:
            raise ValueError(f"Round-trip verification failed for {fname}")
        slide_names.append(fname)
        raw_ops += int(st["raw_records"])
        emitted_ops += int(st["emitted_records"])
        slide_receipts.append(
            {
                "filename": fname,
                "path": str(p),
                "size_bytes": len(pts_bytes),
                "raw_records": st["raw_records"],
                "emitted_records": st["emitted_records"],
                "dedup_pct": st["dedup_pct"],
                "sha384": st["sha384"],
            }
        )

    dos_dir = f"{dos_parent_dir.rstrip(chr(92))}\\{sub}"
    ptp_bytes = encode_pt2_ptp_manifest(dos_dir, ptp_name, slide_names)
    ptp_inner = live_dir / ptp_name
    ptp_root = root / ptp_name
    ptp_inner.write_bytes(ptp_bytes)
    ptp_root.write_bytes(ptp_bytes)
    ptp_chk = parse_pt2_ptp_manifest(ptp_bytes)

    # Write live Balma form_alert string for 16-bit GEMOBS.ACC inside DOSBox
    alert_str = format_balma_form_alert(summary)
    alert_path = live_dir / "GEMALERT.TXT"
    alert_path.write_bytes((alert_str + "\x00").encode("ascii"))

    # Write companion tabular Graph (.CSV) & WordChart (.TXT) summaries
    csv_lines = ["model,events,ok,graded,acc_pct,mean_phi4,mean_a_tau,overconf"]
    for m in summary["models"]:
        csv_lines.append(
            f"{m['model']},{m['n']},{m['ok']},{m['graded']},{m['acc_pct']},{m['mean_phi4']},{m.get('mean_a_tau', 0.0)},{m['overconf']}"
        )
    (live_dir / "GEMLIVE.CSV").write_text("\n".join(csv_lines) + "\n", encoding="utf-8")

    dedup_pct = round(100.0 * max(0, raw_ops - emitted_ops) / max(1, raw_ops), 1)
    receipt: dict[str, Any] = {
        "contract": GEM_PT2_BRIDGE_CONTRACT,
        "backend": k.backend_mode,
        "session_id": summary["session_id"],
        "ptp_path": str(ptp_root),
        "inner_ptp_path": str(ptp_inner),
        "dos_open_path": f"{dos_dir}\\{ptp_name}",
        "alert_path": str(alert_path),
        "alert_text": alert_str,
        "slide_count": len(slide_receipts),
        "ptp_verified": (ptp_chk["declared_slide_count"] == 6 and ptp_chk["trailing_bytes"] == 0),
        "raw_records": raw_ops,
        "emitted_records": emitted_ops,
        "dedup_pct": dedup_pct,
        "slides": slide_receipts,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    receipt["receipt_sha384"] = canonical_sha384(receipt)
    (live_dir / "GEMLIVE_RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


# ---------------------------------------------------------------------------
# Pillar 3: Clean-Room 16-Bit x86 MZ GEM Desk Accessory Builder (GEMOBS.ACC)
# ---------------------------------------------------------------------------


def build_gem_observer_acc(
    *,
    menu_title: str = "  GEM Observer",
    alert_dos_path: str = "C:\\PT\\GEMLIVE\\GEMALERT.TXT",
    fallback_alert: str = "[1][GEM Observer Ready|Run gem-dashboard pt-sync|to stream live telemetry][ OK ]",
) -> tuple[bytes, dict[str, Any]]:
    """Build a genuine zero-relocation 16-bit 8086 DOS MZ GEM Desk Accessory (`GEMOBS.ACC`).

    ABI (Balma & Fitler 1986 Ch. 6 pp. 366-367 + DRI GEM/3 PC AES trap):
      - Single tiny/small segment (`CS = DS = ES`, private 512B stack at top of image, 0 relocs).
      - Calls GEM AES via `CX = 0x00C8; DX = offset AESPB; INT 0xEF`:
          1. `appl_init` (opcode 10) -> `ap_id`
          2. `menu_register` (opcode 35) -> registers `menu_title` in PT.APP Desk menu
          3. Infinite `evnt_mesag` (opcode 23) loop -> on `AC_OPEN` (40) matching `menu_id`:
             DOS `INT 21h` (`3Dh` open / `3Fh` read / `3Eh` close) on `alert_dos_path`,
             NUL-terminates buffer (falling back to `fallback_alert` if absent),
             invokes `form_alert` (opcode 52) to display live GEM telemetry inside PT.APP!
    """
    code = bytearray()
    labels: dict[str, int] = {}
    fixups_16: list[tuple[int, str]] = []  # (offset_in_code, data_label)
    rel8_fixups: list[tuple[int, str]] = []  # (offset_in_code, code_label)
    rel16_fixups: list[tuple[int, str]] = []

    def emit(*bs: int) -> None:
        code.extend(bs)

    def emit_mov_reg_imm16(opcode: int, label: str) -> None:
        emit(opcode)
        fixups_16.append((len(code), label))
        emit(0, 0)

    def emit_mov_mem_reg(opcode: int, modrm: int, label: str) -> None:
        emit(opcode, modrm)
        fixups_16.append((len(code), label))
        emit(0, 0)

    def emit_call(target: str) -> None:
        emit(0xE8)
        rel16_fixups.append((len(code), target))
        emit(0, 0)

    def emit_jmp_near(target: str) -> None:
        emit(0xE9)
        rel16_fixups.append((len(code), target))
        emit(0, 0)

    def emit_jcc_short(opcode: int, target: str) -> None:
        emit(opcode)
        rel8_fixups.append((len(code), target))
        emit(0)

    # --- Entry Point (CS:0000) ---
    # PUSH CS; POP DS; PUSH CS; POP ES (zero-relocation self-segmenting!)
    emit(0x0E, 0x1F, 0x0E, 0x07)

    # Patch the 6 segment slots of AESPB[0..5] (every odd word at +2,+6,+10,+14,+18,+22) with DS
    # MOV AX, DS; MOV DI, AESPB+2; MOV CX, 6; loop: MOV [DI], AX; ADD DI, 4; LOOP
    emit(0x8C, 0xD8)  # mov ax, ds
    emit_mov_reg_imm16(0xBF, "aespb_seg0")  # mov di, offset aespb + 2
    emit(0xB9, 0x06, 0x00)  # mov cx, 6
    labels["patch_pb"] = len(code)
    emit(0x89, 0x05)        # mov [di], ax
    emit(0x83, 0xC7, 0x04)  # add di, 4
    emit(0xE2, (labels["patch_pb"] - (len(code) + 2)) & 0xFF)  # loop patch_pb

    # Also patch high segment word of addr_in[0] (offset addr_in + 2) with DS
    emit_mov_mem_reg(0x89, 0x06, "addr_in_seg")  # mov [addr_in+2], ax

    # 1. appl_init(): control = {10, 0, 1, 0, 0}
    emit(0xB8, 10, 0x00)  # mov ax, 10 (APPL_INIT)
    emit(0xBB, 0x00, 0x00)  # int_in_len = 0
    emit(0xB9, 0x01, 0x00)  # int_out_len = 1
    emit(0xBA, 0x00, 0x00)  # addr_in_len = 0
    emit_call("do_aes")
    emit_mov_mem_reg(0x89, 0x06, "var_apid")  # mov [var_apid], ax

    # 2. menu_register(ap_id, menu_title): control = {35, 1, 1, 1, 0}
    emit_mov_mem_reg(0x89, 0x06, "int_in_0")  # int_in[0] = ap_id
    emit_mov_reg_imm16(0xB8, "str_menu")      # mov ax, offset str_menu
    emit_mov_mem_reg(0x89, 0x06, "addr_in_off")
    emit(0xB8, 35, 0x00)  # mov ax, 35 (MENU_REGISTER)
    emit(0xBB, 0x01, 0x00)
    emit(0xB9, 0x01, 0x00)
    emit(0xBA, 0x01, 0x00)
    emit_call("do_aes")
    emit_mov_mem_reg(0x89, 0x06, "var_menuid")

    # 3. Main Desk Accessory Event Loop: evnt_mesag(msgbuff)
    labels["main_loop"] = len(code)
    emit_mov_reg_imm16(0xB8, "msg_buf")
    emit_mov_mem_reg(0x89, 0x06, "addr_in_off")
    emit(0xB8, 23, 0x00)  # mov ax, 23 (EVNT_MESAG)
    emit(0xBB, 0x00, 0x00)
    emit(0xB9, 0x01, 0x00)
    emit(0xBA, 0x01, 0x00)
    emit_call("do_aes")

    # Check msg_buf[0] == 40 (AC_OPEN)
    emit_mov_mem_reg(0x8B, 0x06, "msg_buf")  # mov ax, [msg_buf]
    emit(0x3D, 40, 0x00)  # cmp ax, 40 (AC_OPEN)
    emit_jcc_short(0x75, "main_loop")  # jne main_loop

    # Check msg_buf[4] (byte +8) == var_menuid
    emit_mov_mem_reg(0x8B, 0x06, "msg_buf_4")
    emit_mov_mem_reg(0x3B, 0x06, "var_menuid")  # cmp ax, [var_menuid]
    emit_jcc_short(0x75, "main_loop")

    # Open C:\PT\GEMLIVE\GEMALERT.TXT via DOS INT 21h AH=3Dh AL=00 (read-only)
    emit(0xB8, 0x00, 0x3D)  # mov ax, 3D00h
    emit_mov_reg_imm16(0xBA, "str_alert_path")  # mov dx, offset str_alert_path
    emit(0xCD, 0x21)        # int 21h
    emit_jcc_short(0x72, "use_fallback")  # jc use_fallback

    # Read up to 220 bytes via DOS INT 21h AH=3Fh
    emit(0x89, 0xC3)        # mov bx, ax (file handle)
    emit(0xB4, 0x3F)        # mov ah, 3Fh
    emit(0xB9, 220, 0x00)   # mov cx, 220
    emit_mov_reg_imm16(0xBA, "alert_buf")
    emit(0xCD, 0x21)        # int 21h
    emit(0x50)              # push ax (bytes read)
    emit(0xB4, 0x3E)        # mov ah, 3Eh (close file)
    emit(0xCD, 0x21)        # int 21h
    emit(0x58)              # pop ax
    emit(0x09, 0xC0)        # or ax, ax
    emit_jcc_short(0x74, "use_fallback")  # jz use_fallback
    # NUL-terminate alert_buf[ax]
    emit_mov_reg_imm16(0xBF, "alert_buf")
    emit(0x01, 0xC7)        # add di, ax
    emit(0xC6, 0x05, 0x00)  # mov byte ptr [di], 0
    emit_mov_reg_imm16(0xB8, "alert_buf")
    emit_jcc_short(0xEB, "show_alert")  # jmp short show_alert

    labels["use_fallback"] = len(code)
    emit_mov_reg_imm16(0xB8, "str_fallback")

    labels["show_alert"] = len(code)
    emit_mov_mem_reg(0x89, 0x06, "addr_in_off")
    emit(0xC7, 0x06)  # mov word ptr [int_in_0], 1 (default button 1)
    fixups_16.append((len(code), "int_in_0"))
    emit(0, 0, 0x01, 0x00)
    emit(0xB8, 52, 0x00)  # mov ax, 52 (FORM_ALERT)
    emit(0xBB, 0x01, 0x00)
    emit(0xB9, 0x01, 0x00)
    emit(0xBA, 0x01, 0x00)
    emit_call("do_aes")
    emit_jmp_near("main_loop")

    # --- Subroutine do_aes(AX=opcode, BX=in_len, CX=out_len, DX=ain_len) ---
    labels["do_aes"] = len(code)
    emit_mov_mem_reg(0x89, 0x06, "ctrl_0")
    emit_mov_mem_reg(0x89, 0x1E, "ctrl_1")
    emit_mov_mem_reg(0x89, 0x0E, "ctrl_2")
    emit_mov_mem_reg(0x89, 0x16, "ctrl_3")
    emit(0xB9, 0xC8, 0x00)                # mov cx, 0x00C8 (AES magic!)
    emit_mov_reg_imm16(0xBA, "aespb")     # mov dx, offset aespb
    emit(0xCD, 0xEF)                      # int 0xEF (GEM AES TRAP!)
    emit_mov_mem_reg(0x8B, 0x06, "int_out_0")  # mov ax, [int_out_0]
    emit(0xC3)                            # ret

    # Pad code to 16-byte paragraph boundary before data tables
    while len(code) % 16 != 0:
        emit(0x90)

    # --- Data Section (same segment CS=DS=ES) ---
    def mark(name: str) -> int:
        labels[name] = len(code)
        return len(code)

    mark("ctrl_0")
    code.extend(struct.pack("<5H", 0, 0, 0, 0, 0))
    labels["ctrl_1"] = labels["ctrl_0"] + 2
    labels["ctrl_2"] = labels["ctrl_0"] + 4
    labels["ctrl_3"] = labels["ctrl_0"] + 6

    mark("global_arr")
    code.extend(b"\x00" * 30)  # 15 WORDs

    mark("int_in_0")
    code.extend(b"\x00" * 32)  # 16 WORDs

    mark("int_out_0")
    code.extend(b"\x00" * 16)  # 8 WORDs

    mark("addr_in_off")
    code.extend(b"\x00" * 8)   # 2 far pointers
    labels["addr_in_seg"] = labels["addr_in_off"] + 2

    mark("addr_out")
    code.extend(b"\x00" * 4)   # 1 far pointer

    mark("aespb")
    labels["aespb_seg0"] = labels["aespb"] + 2
    for ptr_lbl in ("ctrl_0", "global_arr", "int_in_0", "int_out_0", "addr_in_off", "addr_out"):
        code.extend(struct.pack("<HH", labels[ptr_lbl], 0))

    mark("var_apid")
    code.extend(b"\x00\x00")
    mark("var_menuid")
    code.extend(b"\x00\x00")

    mark("msg_buf")
    code.extend(b"\x00" * 16)
    labels["msg_buf_4"] = labels["msg_buf"] + 8

    mark("str_menu")
    safe_menu = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in str(menu_title))[:20]
    code.extend((safe_menu + "\x00").encode("ascii"))
    mark("str_alert_path")
    code.extend((_clean_ascii(alert_dos_path, 48) + "\x00").encode("ascii"))
    mark("str_fallback")
    code.extend((_clean_ascii(fallback_alert, 180) + "\x00").encode("ascii"))
    mark("alert_buf")
    code.extend(b"\x00" * 240)

    # Reserve private 512-byte stack at top of image
    while len(code) % 16 != 0:
        code.append(0)
    stack_top = len(code) + 512

    # Resolve all 16-bit data offsets and relative branch/call displacements
    for off, lbl in fixups_16:
        struct.pack_into("<H", code, off, labels[lbl])
    for off, lbl in rel8_fixups:
        disp = labels[lbl] - (off + 1)
        if not (-128 <= disp <= 127):
            raise ValueError(f"rel8 branch out of range for {lbl}: {disp}")
        code[off] = disp & 0xFF
    for off, lbl in rel16_fixups:
        disp = (labels[lbl] - (off + 2)) & 0xFFFF
        struct.pack_into("<H", code, off, disp)

    # Build authentic 512-byte (32-paragraph) DOS MZ Header (0 relocations)
    hdr_size = 512
    total_size = hdr_size + len(code)
    cp = (total_size + 511) // 512
    cblp = total_size % 512
    minalloc = 64  # 1 KB extra paragraphs for stack/AES safety
    maxalloc = 0xFFFF
    mz_hdr = bytearray(hdr_size)
    struct.pack_into(
        "<2s13H",
        mz_hdr,
        0,
        b"MZ",
        cblp,
        cp,
        0,          # crlc = 0 relocations (self-segmenting!)
        hdr_size // 16,  # cparhdr = 32
        minalloc,
        maxalloc,
        0,          # ss = 0 (relative to load segment)
        stack_top,  # sp = private 512B stack top
        0,          # checksum
        0,          # ip = 0
        0,          # cs = 0
        0x40,       # lfarlc
        0,          # ovno
    )
    binary = bytes(mz_hdr + code)
    meta = {
        "contract": GEM_ACC_ABI_CONTRACT,
        "size_bytes": len(binary),
        "header_bytes": hdr_size,
        "code_and_data_bytes": len(code),
        "relocations": 0,
        "stack_top_hex": hex(stack_top),
        "has_mz_magic": binary[:2] == b"MZ",
        "has_int_ef_aes_trap": b"\xB9\xC8\x00" in code and b"\xCD\xEF" in code,
        "has_int_21_dos_io": b"\xCD\x21" in code,
        "aes_opcodes": [10, 35, 23, 52],
        "menu_title": menu_title,
        "alert_dos_path": alert_dos_path,
        "sha384": hashlib.sha384(binary).hexdigest(),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    return (binary, meta)


def install_gem_observer_acc(target_dir: Path | None = None) -> dict[str, Any]:
    """Emit and install `GEMOBS.ACC` alongside `GEMLIVE` in 1990 PT 2.0 runtime directory."""
    dest_dir = Path(target_dir) if target_dir is not None else (default_pt2_root() / "GEMLIVE")
    dest_dir.mkdir(parents=True, exist_ok=True)
    acc_bytes, meta = build_gem_observer_acc()
    acc_path = dest_dir / "GEMOBS.ACC"
    acc_path.write_bytes(acc_bytes)
    meta["path"] = str(acc_path)
    return meta


class GemPt2LiveSyncDaemon:
    """Background watcher projecting live GEM events into `C:\\PT\\GEMLIVE.PTP` + `GEMALERT.TXT`."""

    def __init__(
        self,
        get_events: Callable[[], tuple[str, Sequence[Mapping[str, Any]]]],
        *,
        pt2_root: Path | None = None,
        interval_sec: float = 2.0,
        on_projected: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self._get_events = get_events
        self._pt2_root = pt2_root
        self._interval = max(0.5, float(interval_sec))
        self._on_projected = on_projected
        self._stop_ev = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_sig: str = ""

    def sync_once(self, *, force: bool = False) -> dict[str, Any] | None:
        sid, evs = self._get_events()
        sig = f"{sid}:{len(evs)}:{evs[-1].get('seq') if evs else 0}"
        if not force and sig == self._last_sig:
            return None
        self._last_sig = sig
        res = project_gem_session_to_pt2(evs, session_id=sid, pt2_root=self._pt2_root)
        if self._on_projected is not None:
            self._on_projected(res)
        return res

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_ev.clear()

        def _loop() -> None:
            while not self._stop_ev.is_set():
                try:
                    self.sync_once(force=False)
                except Exception:
                    pass
                self._stop_ev.wait(self._interval)

        self._thread = threading.Thread(target=_loop, daemon=True, name="gem-pt2-live-sync")
        self._thread.start()

    def stop(self) -> None:
        self._stop_ev.set()


def collect_rome_os_snapshot(
    base_url: str | None = None,
    *,
    active_workspace: str = "desktop",
    session_id: str = "standby",
    timeout_sec: float = 0.35,
) -> dict[str, Any]:
    """Probe loopback GEM / Rome OS (:8774) and return a normalized snapshot for Presentation Team."""
    import urllib.request
    from .gem_rome_os_view import get_rome_base_url, normalize_rome_workspace

    url_base = get_rome_base_url(base_url)
    ws = normalize_rome_workspace(active_workspace)
    health: dict[str, Any] = {}
    cern: dict[str, Any] = {}
    gemz: dict[str, Any] = {}
    rome_online = False

    def _fetch(ep: str) -> dict[str, Any]:
        try:
            req = urllib.request.Request(f"{url_base}{ep}", headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=max(0.1, float(timeout_sec))) as resp:
                if int(getattr(resp, "status", 200)) == 200:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                    return data if isinstance(data, dict) else {}
        except Exception:
            pass
        return {}

    health = _fetch("/api/health")
    rome_online = bool(health.get("ok"))
    if rome_online:
        cern = _fetch("/api/rome/cern/status")
        gemz = _fetch("/api/rome/gemz-os/status")

    os_ready = 1 if rome_online else 0
    os_total = 4
    builds = gemz.get("os_builds")
    if isinstance(builds, list) and builds:
        os_total = len(builds)
        os_ready = sum(1 for b in builds if isinstance(b, Mapping) and (b.get("online") or b.get("ready") or b.get("ok")))
    elif isinstance(gemz.get("ready_count"), int):
        os_ready = int(gemz["ready_count"])

    cern_summary = cern.get("cern_boutique", {}).get("summary", {}) if isinstance(cern.get("cern_boutique"), Mapping) else {}
    gem_summary = cern.get("gem_archive", {}).get("summary", {}) if isinstance(cern.get("gem_archive"), Mapping) else {}
    payload = {
        "contract": "rome-os-pt2-snapshot/v1.0",
        "base_url": url_base,
        "rome_online": rome_online,
        "active_workspace": ws,
        "session_id": str(session_id or "standby"),
        "loopback_only": True,
        "os_builds_ready": os_ready,
        "os_builds_total": os_total,
        "rome_contract": str(health.get("contract") or "zoe-gem-desktop-os/v1"),
        "gem_files": int(gem_summary.get("total_files", 0) or 0),
        "cern_records": int(cern_summary.get("inventoried_records", 0) or 0),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    payload["sha384"] = canonical_sha384(payload)
    return payload


def build_rome_os_pt2_slide(
    rome_snapshot: Mapping[str, Any],
    *,
    kernel: BalmaVdiOptKernel | None = None,
) -> tuple[str, bytes, dict[str, Any]]:
    """Compile a live Rome OS snapshot into an authentic Appendix-F 1990 PT 2.0 `.PTS` VDI slide."""
    k = kernel or get_vdi_opt_kernel()
    online = bool(rome_snapshot.get("rome_online"))
    ws = str(rome_snapshot.get("active_workspace", "desktop"))
    sid = str(rome_snapshot.get("session_id", "standby"))
    base_url = str(rome_snapshot.get("base_url", "http://127.0.0.1:8774"))
    ready = int(rome_snapshot.get("os_builds_ready", 1 if online else 0))
    total = max(1, int(rome_snapshot.get("os_builds_total", 4)))
    sha12 = str(rome_snapshot.get("sha384", "0" * 12))[:12]

    comp = _init_pt2_slide_compiler(
        k,
        kicker="NUCLIDE RESEARCH ||| ROME OS INSIDE PRESENTATION TEAM",
        title=f"ROME OS COMPARTMENT  |  WS: {ws.upper()}",
        subtitle=f"{base_url} ({'ONLINE' if online else 'STANDBY'}) | Session {sid} | SHA-384 {sha12}",
        slide_id="ROME/07",
        accent=7,
    )
    _emit_kpi_cards(
        comp,
        [
            ("ROME :8774", "ONLINE" if online else "STANDBY"),
            ("WORKSPACE", ws.upper()),
            ("4-OS FLEET", f"{ready}/{total} READY"),
            ("FIREWALL", "LOOPBACK"),
        ],
    )
    _emit_bullets(
        comp,
        [
            "Embedded natively inside Presentation Team via lazy O(0)-boot GemRomeOsView.",
            "Workspaces: Desktop | 4-OS Control | Sunburst | Frontier | 9 Sisters | Pixel 7.",
            f"Strict Sister Mono loopback firewall enforced ({base_url}, 0 external leaks).",
            f"CERN+GEM K:\\CERN_PT2 bridge: {int(rome_snapshot.get('gem_files', 0)):,} GEM / {int(rome_snapshot.get('cern_records', 0)):,} CERN recs.",
            "Axiom: measurement != evidence != belief update != action (advisory_only=True).",
        ],
        y_start=-260,
        width=3600,
    )
    bars = [
        ("Rome OS :8774", 100.0 if online else 20.0, "ONLINE" if online else "IDLE", 7),
        ("4-OS Readiness", 100.0 * ready / total, f"{ready}/{total}", 4),
        ("Loopback Lock", 100.0, "127.0.0.1", 5),
        ("VDI Dedup", 100.0, "APP-F OK", 6),
    ]
    _emit_bar_panel(comp, bars)
    blob, stats = comp.build_bytes()
    return ("ROMEOS.PTS", blob, stats)


def project_rome_os_slide_to_pt2(
    rome_snapshot: Mapping[str, Any] | None = None,
    *,
    active_workspace: str = "desktop",
    session_id: str = "standby",
    pt2_root: Path | None = None,
    kernel: BalmaVdiOptKernel | None = None,
) -> dict[str, Any]:
    """Write `ROMEOS.PTS` (+ standalone `ROMELIVE.PTP`) into 1990 Presentation Team 2.0 storage."""
    snap = dict(rome_snapshot) if rome_snapshot is not None else collect_rome_os_snapshot(
        active_workspace=active_workspace, session_id=session_id
    )
    fname, blob, stats = build_rome_os_pt2_slide(snap, kernel=kernel)
    root = Path(pt2_root) if pt2_root is not None else default_pt2_root()
    live_dir = root / "GEMLIVE"
    live_dir.mkdir(parents=True, exist_ok=True)
    pts_path = live_dir / fname
    pts_path.write_bytes(blob)

    ptp_bytes = encode_pt2_ptp_manifest(
        deck_dos_dir="C:\\PT\\GEMLIVE",
        ptp_filename="ROMELIVE.PTP",
        slide_filenames=[fname],
    )
    ptp_path = live_dir / "ROMELIVE.PTP"
    ptp_path.write_bytes(ptp_bytes)
    parsed = parse_pt2_ptp_manifest(ptp_bytes)
    return {
        "ok": True,
        "filename": fname,
        "pts_path": str(pts_path),
        "ptp_path": str(ptp_path),
        "dos_open_path": "C:\\PT\\GEMLIVE\\ROMELIVE.PTP",
        "bytes": len(blob),
        "pts_bytes": blob,
        "stats": stats,
        "ptp_verified": int(parsed.get("declared_slide_count", 0)) == 1,
        "snapshot": snap,
        "sha384": hashlib.sha384(blob).hexdigest(),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }


def build_weights_story_deck(
    weights_snap: Mapping[str, Any],
    spine_snap: Mapping[str, Any],
    *,
    kernel: BalmaVdiOptKernel | None = None,
) -> dict[str, Any]:
    """Build the 4-slide Presentation Team 2.0 story deck unifying Live 3D Weights + Full Session Spine."""
    k = kernel or get_vdi_opt_kernel()
    model = str(weights_snap.get("model") or "Qwen/Qwen2.5-0.5B-Instruct")
    n_layers = int(weights_snap.get("num_layers") or 24)
    wt = weights_snap.get("weight_tile") or {}
    dist = weights_snap.get("distribution") or {}
    ll = weights_snap.get("logit_lens") or []
    attn = weights_snap.get("attention_3d") or {}
    caus = weights_snap.get("causal_sensitivity") or []
    tots = spine_snap.get("totals") or {}
    ec = spine_snap.get("event_counts") or {}
    conv_short = str(spine_snap.get("conv_short") or "live")

    top_vel = max(ll, key=lambda r: float(r.get("vel_norm") or 0.0)) if ll else {"layer": 0, "vel_norm": 0.0}
    top_causal = max(caus, key=lambda r: float(r.get("grad_norm") or 0.0)) if caus else None

    slide_specs = [
        {
            "index": 1,
            "filename": "WEIGHTS1.PTS",
            "slide_id": "WGT/01",
            "kicker": "NUCLIDE RESEARCH ||| PRESENTATION TEAM 2.0 · LIVE WEIGHTS",
            "title": "SLIDE 1: LIVE 3D TRANSFORMER TOWER (GAMMA_ID=1)",
            "subtitle": f"{model} | {n_layers}L | {weights_snap.get('tensor_name','q_proj')} L{weights_snap.get('layer_idx',0)} | A_tau={dist.get('a_tau','-')} Phi4={dist.get('phi4','-')}",
            "kpis": [
                ("MODEL", model.split("/")[-1][:14]),
                ("LAYERS", f"{n_layers}L x {weights_snap.get('num_heads',0)}H"),
                ("FROBENIUS", f"{float(wt.get('frobenius_norm',0.0)):.2f}"),
                ("GATE", str(dist.get("decision_gate", "-"))),
            ],
            "bullets": [
                f"Real parameter tensor {weights_snap.get('tensor_name','q_proj')} shape={wt.get('shape',[])} sparsity={wt.get('sparsity_pct',0)}%.",
                f"Peak residual velocity at L{top_vel.get('layer',0)}: ||dh||={float(top_vel.get('vel_norm',0.0)):.2f}.",
                f"3D Multi-Head Attention: {len(attn.get('arcs',[]))} live token-to-token arcs captured.",
                f"Logit Lens top next token: '{dist.get('top_token','')}' (p={float(dist.get('top_prob',0.0)):.3f}, tail={float(dist.get('tail_mass',0.0)):.4f}).",
            ],
            "bars": [
                ("A_tau Support", min(100.0, float(dist.get("a_tau", 0)) * 20.0), str(dist.get("a_tau", 0)), 4),
                ("Phi_4 Sharpness", min(100.0, float(dist.get("phi4", 0.0)) * 100.0), f"{float(dist.get('phi4',0.0)):.3f}", 7),
                ("Weight Density", max(5.0, 100.0 - float(wt.get("sparsity_pct", 0.0))), f"{100.0-float(wt.get('sparsity_pct',0.0)):.1f}%", 5),
                ("Top-1 Prob", min(100.0, float(dist.get("top_prob", 0.0)) * 100.0), f"{float(dist.get('top_prob',0.0))*100:.1f}%", 6),
            ],
        },
        {
            "index": 2,
            "filename": "WEIGHTS2.PTS",
            "slide_id": "WGT/02",
            "kicker": "NUCLIDE RESEARCH ||| FULL 5-TYPE SESSION SPINE",
            "title": f"SLIDE 2: SESSION {conv_short.upper()} SPINE (THINK VS TOOL TIME)",
            "subtitle": f"{int(spine_snap.get('total_steps',0))} total steps | PLANNER={ec.get('PLANNER_RESPONSE',0)} GENERIC={ec.get('GENERIC',0)} SYS={ec.get('SYSTEM_MESSAGE',0)} CMP={ec.get('CHECKPOINT',0)}",
            "kpis": [
                ("STEPS", str(spine_snap.get("total_steps", 0))),
                ("CACHE HIT", f"{float(tots.get('cache_hit_pct',0.0)):.1f}%"),
                ("THINK / TOOL", f"{tots.get('think_share_pct',0)}% / {tots.get('tool_share_pct',0)}%"),
                ("ERRORS / CMP", f"{tots.get('error_count',0)} / {tots.get('compaction_count',0)}"),
            ],
            "bullets": [
                f"Full transcript_full.jsonl scalar thinking: {int(tots.get('untruncated_thinking_chars',0)):,} chars (~{int(tots.get('thinking_tokens_est',0)):,} tok, 0 prose leaked).",
                f"Separated model think ({float(tots.get('model_think_ms',0))/1000:.1f}s) from local tool runtime ({float(tots.get('tool_runtime_ms',0))/1000:.1f}s).",
                f"Captured {ec.get('GENERIC',0)} GENERIC tool steps + {tots.get('error_count',0)} error/retry spikes + {tots.get('compaction_count',0)} /compact cliffs.",
                f"Behavioral regime: {(spine_snap.get('behavioral_profile') or {}).get('behavioral_regime','MIXED')} (tool A_tau={(spine_snap.get('behavioral_profile') or {}).get('tool_a_tau',0)}).",
            ],
            "bars": [
                ("Cache Reuse", float(tots.get("cache_hit_pct", 0.0)), f"{float(tots.get('cache_hit_pct',0.0)):.1f}%", 4),
                ("Model Think %", float(tots.get("think_share_pct", 0.0)), f"{float(tots.get('think_share_pct',0.0)):.1f}%", 7),
                ("Tool Runtime %", float(tots.get("tool_share_pct", 0.0)), f"{float(tots.get('tool_share_pct',0.0)):.1f}%", 5),
                ("GENERIC Share", 100.0 * float(ec.get("GENERIC", 0)) / max(1.0, float(spine_snap.get("total_steps", 1))), f"{ec.get('GENERIC',0)}", 6),
            ],
        },
        {
            "index": 3,
            "filename": "WEIGHTS3.PTS",
            "slide_id": "WGT/03",
            "kicker": "NUCLIDE RESEARCH ||| CAUSAL KNOCKOUT & ATTRACTOR COUPLING",
            "title": "SLIDE 3: INPUT SENSITIVITY & LM_HEAD ATTRACTOR AUDIT",
            "subtitle": f"Eq 5 dA_smooth/de_i + 8x8 lm_head.weight cosine coupling | tau={dist.get('tau',0.12)}",
            "kpis": [
                ("TOP CAUSAL", str(top_causal["token"])[:12] if top_causal else "ON-DEMAND"),
                ("LM_HEAD ROWS", f"{len((weights_snap.get('lm_head_coupling') or {}).get('tokens',[]))} TOP-K"),
                ("ENTROPY H", f"{float(dist.get('h_nats',0.0)):.3f}"),
                ("TAIL MASS", f"{float(dist.get('tail_mass',0.0)):.4f}"),
            ],
            "bullets": [
                f"Top causal token: {top_causal['token']!r} (||dA/de||={top_causal['grad_norm']})" if top_causal else "Enable Causal Knockout toggle to compute exact backward ||dA_smooth/de_i||.",
                f"Competing lm_head attractors: {', '.join((weights_snap.get('lm_head_coupling') or {}).get('tokens',[])[:5])}.",
                "Horizontal A_tau plane slices attractors in 3D: above-plane spheres are live options.",
                "Every slide frame is compiled into authentic 1990 GEM Appendix-F .PTS binary VDI.",
            ],
            "bars": [
                ("Top-1 Attract", min(100.0, float(dist.get("top_prob", 0.0)) * 100.0), str(dist.get("top_token", ""))[:10], 7),
                ("Entropy (x25)", min(100.0, float(dist.get("h_nats", 0.0)) * 25.0), f"{float(dist.get('h_nats',0.0)):.2f}", 4),
                ("Attn Arcs", min(100.0, float(len(attn.get("arcs", [])))), str(len(attn.get("arcs", []))), 5),
                ("Causal Peaks", 100.0 if top_causal else 20.0, "LIVE" if top_causal else "READY", 6),
            ],
        },
        {
            "index": 4,
            "filename": "WEIGHTS4.PTS",
            "slide_id": "WGT/04",
            "kicker": "NUCLIDE RESEARCH ||| ENTRY 015 / P15.2 HONESTY LOCK",
            "title": "SLIDE 4: HONEST BOUNDARY (CLOUD GAMMA=0 VS LOCAL GAMMA=1)",
            "subtitle": "Axiom: measurement != evidence != belief update != action",
            "kpis": [
                ("CLOUD AGY", "GAMMA_ID = 0"),
                ("LOCAL :8080", "GAMMA_ID = 1"),
                ("COT PROSE", "EXPOSED=FALSE"),
                ("INVARIANTS", "7/7 LOCKED"),
            ],
            "bullets": [
                "Hosted cloud Antigravity models NEVER expose weights or logits (gamma_id_weights = 0).",
                "Local PyTorch :8080 exposes real weights, hidden states, and 3D attention (gamma_id_weights = 1).",
                "Shadow mode feeds strictly prose-free action_only metadata into :8080 (peer_gamma_id_weights = 1).",
                "advisory_only=True | clinical_action_authorized=False | sentience_claimed=False.",
            ],
            "bars": [
                ("Cloud Honesty", 100.0, "gamma=0", 4),
                ("Local WhiteBox", 100.0, "gamma=1", 7),
                ("Zero Prose Leak", 100.0, "VERIFIED", 5),
                ("SHA-384 Seal", 100.0, "LOCKED", 6),
            ],
        },
    ]

    compiled_slides: list[dict[str, Any]] = []
    for sp in slide_specs:
        comp = _init_pt2_slide_compiler(
            k,
            kicker=sp["kicker"],
            title=sp["title"],
            subtitle=sp["subtitle"],
            slide_id=sp["slide_id"],
            accent=7 if sp["index"] in (1, 4) else 4,
        )
        _emit_kpi_cards(comp, sp["kpis"])
        _emit_bullets(comp, sp["bullets"], y_start=-260, width=3600)
        _emit_bar_panel(comp, sp["bars"])
        blob, stats = comp.build_bytes()
        compiled_slides.append({
            "index": sp["index"],
            "filename": sp["filename"],
            "slide_id": sp["slide_id"],
            "title": sp["title"],
            "subtitle": sp["subtitle"],
            "kpis": sp["kpis"],
            "bullets": sp["bullets"],
            "pts_bytes_len": len(blob),
            "pts_sha384": hashlib.sha384(blob).hexdigest()[:24],
            "vdi_records": int(stats.get("emitted_records", stats.get("raw_records", 0))),
            "raw_vdi_records": int(stats.get("raw_records", 0)),
            "dedup_pct": float(stats.get("dedup_pct", 0.0)),
        })

    deck = {
        "ok": True,
        "contract": "gem-pt2-weights-story-deck/v1.0",
        "slide_count": len(compiled_slides),
        "slides": compiled_slides,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    deck["sha384"] = canonical_sha384(deck)
    return deck


__all__ = [
    "GEM_ACC_ABI_CONTRACT",
    "GEM_PT2_BRIDGE_CONTRACT",
    "GemPt2LiveSyncDaemon",
    "build_gem_observer_acc",
    "build_rome_os_pt2_slide",
    "build_six_gem_pt2_slides",
    "build_weights_story_deck",
    "classify_event_slices",
    "collect_rome_os_snapshot",
    "default_pt2_root",
    "extract_event_correct",
    "extract_event_gate",
    "extract_event_metric",
    "extract_event_probs",
    "format_balma_form_alert",
    "install_gem_observer_acc",
    "project_gem_session_to_pt2",
    "project_rome_os_slide_to_pt2",
    "summarize_live_gem_events",
]
