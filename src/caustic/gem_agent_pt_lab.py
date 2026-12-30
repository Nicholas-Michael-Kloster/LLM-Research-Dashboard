r"""Antigravity GEM+PT Lab Bench, Halbwachs VDI Diagram Compiler, Kloster Math & Persistent Desk.

Zero-GTK pure Python + C99 extension module powering v2.0 of Antigravity's
own GEM + Presentation Team Navigator:

  1. 0-Token Kloster Operational Metacognition Probe (`evaluate_kloster_probe`):
     Computes exact Accessible Volume `A_tau(p)`, Quartic Sharpness `Phi_4(p) = M_4^(1/4)`,
     Quadratic Sharpness `M_2^(1/2)`, Shannon Entropy `H(p)` (bits), Top-1 Margin,
     Bandpass Mass, and Advisory Decision Gate (`ANSWER` / `GATHER_MORE` / `ABSTAIN`).
  2. Halbwachs (1993) Synchronous Diagram & Side-by-Side Compare VDI Compilers:
     - `build_halbwachs_diagram_vdi_slide`: dashed `P'` verification wrapper,
       sharp rectangles/circles, labeled `INPUT? / OUTPUT!` edges, `pre(state)` feedback loop.
     - `build_compare_vdi_slide`: symmetric `(a)` vs `(b)` assert-C / cross-model comparison.
  3. Slide 09 Live Lab Bench Compiler (`build_lab_bench_vdi_slide`):
     Projects live Kloster simplex + `tau` floor alongside read-only Git Repo Radar.
  4. Read-Only Repo Radar (`inspect_repo_radar`) & GEM Session Loader (`load_session_events_from_path`).
  5. SHA-384 Sealed Persistent Desk State (`save_agent_desk_state` / `load_agent_desk_state`).

Zero hardcoded user home paths (`Path.home()` only), zero `U+2014` em dashes.
Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3
import subprocess
import time
from typing import Any, Mapping, Sequence

from .gem_balma_vdi_opt import (
    AppendixFMetafileCompiler,
    BalmaVdiOptKernel,
    CONSTITUTIONAL_FLAGS,
    MD_REPLACE,
    MD_TRANS,
    canonical_sha384,
    get_vdi_opt_kernel,
)
from .gem_formats.pt2_compiler import VDI_RGB_1000

AGENT_DESK_CONTRACT = "antigravity-gem-pt-desk/v2.0"


def _clean_ascii(text: Any, max_len: int = 120) -> str:
    raw = str(text if text is not None else "")
    raw = raw.replace("\u2014", " - ").replace("\u2013", "-")
    cleaned = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in raw)
    return " ".join(cleaned.split())[:max_len]


def _color_name_to_vdi_idx(name: str) -> int:
    mapping = {
        "blue": 4,
        "pink": 7,
        "cyan": 5,
        "gold": 6,
        "white": 0,
        "green": 3,
        "slate": 8,
    }
    return mapping.get(str(name or "").lower(), 4)


def default_workspace_dir() -> Path:
    """Return Antigravity's dedicated Presentation Team home workspace (`~/presentation-team`)."""
    d = Path.home() / "presentation-team"
    d.mkdir(parents=True, exist_ok=True)
    for sub in ("decks", "pdfs", "snapshots"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    return d


def default_desk_path() -> Path:
    primary = default_workspace_dir() / "desk_state.json"
    if primary.is_file():
        return primary
    legacy = Path.home() / ".local" / "share" / "gem-agent-pt" / "desk_state.json"
    if legacy.is_file():
        return legacy
    return primary


def default_export_dir() -> Path:
    return default_workspace_dir() / "pdfs"


# ---------------------------------------------------------------------------
# 1. Exact 0-Token Kloster Operational Metacognition Math Probe
# ---------------------------------------------------------------------------


def evaluate_kloster_probe(
    probs: Sequence[float | Mapping[str, Any]],
    *,
    tau: float = 0.12,
    tau_max: float = 0.85,
    label: str = "simplex_probe",
) -> dict[str, Any]:
    """Evaluate exact A_tau(p), Phi_4(p) = M_4^(1/4), M_2^(1/2), H(p), and advisory gate."""
    tau_f = max(0.001, min(0.99, float(tau)))
    tau_max_f = max(tau_f + 0.01, min(1.0, float(tau_max)))

    parsed: list[tuple[str, float]] = []
    for idx, item in enumerate(probs or []):
        if isinstance(item, Mapping):
            tok = _clean_ascii(item.get("token", f"opt_{idx + 1}"), 20)
            val = max(0.0, float(item.get("p", item.get("prob", 0.0))))
            parsed.append((tok, val))
        else:
            val = max(0.0, float(item))
            parsed.append((f"x_{idx + 1}", val))

    total = math.fsum(v for _, v in parsed)
    if total <= 0.0:
        parsed = [("x_1", 0.5), ("x_2", 0.5)]
        total = 1.0

    norm = [(tok, v / total) for tok, v in parsed]
    norm.sort(key=lambda kv: kv[1], reverse=True)
    ps = [v for _, v in norm]

    a_tau = sum(1 for v in ps if v > tau_f)
    m2 = math.sqrt(math.fsum(v * v for v in ps))
    m4 = math.fsum(v ** 4 for v in ps) ** 0.25
    shannon_h = -math.fsum(v * math.log2(v) for v in ps if v > 0.0)
    top1 = ps[0]
    top2 = ps[1] if len(ps) > 1 else 0.0
    margin = top1 - top2
    bandpass_mass = math.fsum(v for v in ps if tau_f < v <= tau_max_f)
    tail_mass = math.fsum(v for v in ps if v <= tau_f)
    overconf_risk = bool(a_tau == 1 and m4 >= 0.85)

    if a_tau == 0:
        gate = "ABSTAIN"
        gate_state = "C2_CONTAINED"
    elif a_tau >= 2 or m4 < 0.72:
        gate = "GATHER_MORE"
        gate_state = "C1_ESCALATED"
    else:
        gate = "ANSWER"
        gate_state = "C0_READY"

    res: dict[str, Any] = {
        "label": _clean_ascii(label or "simplex_probe", 44),
        "tau": round(tau_f, 4),
        "tau_max": round(tau_max_f, 4),
        "n_options": len(norm),
        "tokens": [{"token": t, "p": round(v, 5)} for t, v in norm[:8]],
        "a_tau": int(a_tau),
        "phi4": round(m4, 4),
        "m2_sqrt": round(m2, 4),
        "shannon_bits": round(shannon_h, 4),
        "top1_prob": round(top1, 4),
        "top1_margin": round(margin, 4),
        "bandpass_mass": round(bandpass_mass, 4),
        "tail_mass": round(tail_mass, 4),
        "decision_gate": gate,
        "gate_state": gate_state,
        "overconf_risk": overconf_risk,
        "ts_unix": round(time.time(), 3),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    res["sha384"] = canonical_sha384(res)
    return res


# ---------------------------------------------------------------------------
# 2. Read-Only Repo Radar & Real GEM Session Loader
# ---------------------------------------------------------------------------


def _default_repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / ".git").exists():
            return parent
    return Path.cwd()


def inspect_repo_radar(repo_path: Path | None = None) -> dict[str, Any]:
    """Read-only git & SHA384SUMS status inspection (zero writes, 3s bounded timeout)."""
    root = Path(repo_path).resolve() if repo_path is not None else _default_repo_root()
    out: dict[str, Any] = {
        "repo_name": root.name,
        "repo_path": str(root),
        "is_git": (root / ".git").exists(),
        "branch": "unknown",
        "head_short": "unknown",
        "modified_count": 0,
        "untracked_count": 0,
        "recent_commits": [],
        "sha384_entries": 0,
        "inspected_at": round(time.time(), 3),
    }
    if not out["is_git"]:
        return out

    def _run_git(args: list[str]) -> str:
        try:
            cp = subprocess.run(
                ["git", "-C", str(root), *args],
                capture_output=True,
                text=True,
                timeout=3.0,
                check=False,
            )
            return cp.stdout.strip() if cp.returncode == 0 else ""
        except Exception:
            return ""

    out["branch"] = _clean_ascii(_run_git(["rev-parse", "--abbrev-ref", "HEAD"]) or "detached", 32)
    out["head_short"] = _clean_ascii(_run_git(["rev-parse", "--short", "HEAD"]) or "unknown", 16)

    porc = _run_git(["status", "--porcelain"])
    mod_n = 0
    unt_n = 0
    for ln in porc.splitlines():
        if ln.startswith("??"):
            unt_n += 1
        elif ln.strip():
            mod_n += 1
    out["modified_count"] = mod_n
    out["untracked_count"] = unt_n

    log_txt = _run_git(["log", "-n", "5", "--oneline"])
    out["recent_commits"] = [_clean_ascii(ln, 68) for ln in log_txt.splitlines()[:5] if ln.strip()]

    sums_file = root / "SHA384SUMS.txt"
    if sums_file.is_file():
        try:
            out["sha384_entries"] = sum(1 for ln in sums_file.read_text(encoding="utf-8").splitlines() if ln.strip())
        except Exception:
            out["sha384_entries"] = 0
    return out


def _normalize_loaded_event(raw: Mapping[str, Any], fallback_seq: int) -> dict[str, Any]:
    ev = dict(raw)
    ev["seq"] = int(ev.get("seq", fallback_seq) or fallback_seq)
    ev["model"] = _clean_ascii(ev.get("model") or ev.get("arm") or ev.get("source") or "model", 36)
    ev["item_id"] = _clean_ascii(ev.get("item_id") or ev.get("case_id") or f"item_{ev['seq']}", 36)
    ev["benchmark"] = _clean_ascii(ev.get("benchmark") or ev.get("domain") or "session", 28)

    ic = ev.get("is_correct")
    if ic is None and isinstance(ev.get("correct"), bool):
        ic = bool(ev["correct"])
    if isinstance(ic, bool):
        ev["is_correct"] = ic
        ev["correct"] = ic
        ev.setdefault("outcome", "OK" if ic else "ERR")
    else:
        ev.setdefault("outcome", _clean_ascii(ev.get("outcome", "OBS"), 12))

    if "a_tau" not in ev or ev["a_tau"] is None:
        ev["a_tau"] = 1
    if "phi4" not in ev or ev["phi4"] is None:
        ev["phi4"] = float(ev.get("phi_4", 0.0) or 0.0)
    ev.setdefault("gate_state", "C0_READY")
    if "sha384" not in ev:
        ev["sha384"] = canonical_sha384(ev)[:32]
    return ev


def load_session_events_from_path(source_path: Path, *, limit: int = 120) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Load real GEM trace events from .jsonl, .json, .sqlite/.db, or a session directory."""
    p = Path(source_path).expanduser().resolve()
    if p.is_dir():
        for candidate in ("events.jsonl", "session.sqlite", "events.db", "session.db"):
            if (p / candidate).is_file():
                p = p / candidate
                break

    meta: dict[str, Any] = {"source": str(p), "format": "missing", "loaded": 0}
    if not p.is_file():
        return [], meta

    events: list[dict[str, Any]] = []
    suf = p.suffix.lower()
    if suf in (".sqlite", ".db"):
        meta["format"] = "sqlite"
        conn = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        try:
            cur = conn.cursor()
            cols = [r[1] for r in cur.execute("PRAGMA table_info(events)").fetchall()]
            if "payload_json" in cols:
                rows = cur.execute("SELECT seq, payload_json FROM events ORDER BY seq DESC LIMIT ?", (limit,)).fetchall()
                for seq_val, pj in reversed(rows):
                    try:
                        obj = json.loads(pj)
                        if isinstance(obj, Mapping):
                            events.append(_normalize_loaded_event(obj, int(seq_val or len(events) + 1)))
                    except Exception:
                        continue
            elif "raw_json" in cols:
                rows = cur.execute("SELECT seq, raw_json FROM events ORDER BY seq DESC LIMIT ?", (limit,)).fetchall()
                for seq_val, pj in reversed(rows):
                    try:
                        obj = json.loads(pj)
                        if isinstance(obj, Mapping):
                            events.append(_normalize_loaded_event(obj, int(seq_val or len(events) + 1)))
                    except Exception:
                        continue
        finally:
            conn.close()
    elif suf == ".jsonl":
        meta["format"] = "jsonl"
        lines = [ln for ln in p.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
        for idx, ln in enumerate(lines[-limit:], start=1):
            try:
                obj = json.loads(ln)
                if isinstance(obj, Mapping):
                    events.append(_normalize_loaded_event(obj, idx))
            except Exception:
                continue
    elif suf == ".json":
        meta["format"] = "json"
        raw = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        items = raw if isinstance(raw, list) else (raw.get("events", []) if isinstance(raw, dict) else [])
        for idx, obj in enumerate(items[-limit:], start=1):
            if isinstance(obj, Mapping):
                events.append(_normalize_loaded_event(obj, idx))

    meta["loaded"] = len(events)
    return events, meta


# ---------------------------------------------------------------------------
# 3. Halbwachs (1993) Synchronous Diagram & Compare Appendix-F VDI Compilers
# ---------------------------------------------------------------------------


def _vdi_slide_chrome(
    k: BalmaVdiOptKernel,
    *,
    kicker: str,
    title: str,
    subtitle: str,
    page_tag: str,
    accent: int = 4,
    footer: str = "Nuclide Research ||| Antigravity GEM+PT v2.0 (Advisory Only)",
) -> AppendixFMetafileCompiler:
    comp = AppendixFMetafileCompiler(world_bounds=(-4000, -2668, 4000, 2668), page_size_tmm=(2540, 1694), kernel=k)
    comp.set_writing_mode(MD_REPLACE)
    comp.set_line(line_type=1, width=2, color=accent, ends=(0, 0))
    comp.set_text(rotation=0, font=2, color=0, alignment=(0, 0), effects=0, point=13)
    comp.set_fill(interior=1, style=0, perimeter=0)

    comp.set_fill(color=11, rgb_1000=VDI_RGB_1000[11])
    comp.v_bar(-4000, 2668, 4000, -2668)
    for bx0, bx1, bcol in ((-4000, -1334, 4), (-1334, 1334, 1), (1334, 4000, 7)):
        comp.set_fill(color=bcol, rgb_1000=VDI_RGB_1000[bcol])
        comp.v_bar(bx0, -2480, bx1, -2668)

    comp.set_fill(color=12, rgb_1000=VDI_RGB_1000[12])
    comp.v_bar(-3760, -1420, 3760, -2380)
    comp.set_line(color=accent, width=2)
    comp.v_pline([(-3760, -2380), (3760, -2380), (3760, -1420), (-3760, -1420), (-3760, -2380)])

    comp.set_writing_mode(MD_TRANS)
    comp.set_text(font=14, color=5, effects=1, point=11)
    comp.v_justified(-3560, -2140, 7120, _clean_ascii(kicker, 78))
    comp.set_text(font=14, color=0, effects=1, point=23)
    comp.v_justified(-3560, -1820, 7120, _clean_ascii(title, 54))
    comp.set_text(font=2, color=15, effects=0, point=11)
    comp.v_justified(-3560, -1530, 7120, _clean_ascii(subtitle, 82))
    comp.set_writing_mode(MD_REPLACE)

    comp.set_line(color=8, width=1)
    comp.v_pline([(-3760, 2240), (3760, 2240)])
    comp.set_writing_mode(MD_TRANS)
    comp.set_text(font=2, color=15, effects=0, point=10)
    comp.v_justified(-3720, 2480, 6200, _clean_ascii(footer, 68))
    comp.set_text(font=14, color=5, effects=1, point=10)
    comp.v_justified(2880, 2480, 840, _clean_ascii(page_tag, 12))
    comp.set_writing_mode(MD_REPLACE)
    return comp


def build_halbwachs_diagram_vdi_slide(
    spec: Mapping[str, Any],
    *,
    page_tag: str = "06/09",
    kernel: BalmaVdiOptKernel | None = None,
) -> tuple[bytes, dict[str, Any]]:
    """Compile a Halbwachs (1993) synchronous architecture/automaton diagram into Appendix-F VDI."""
    k = kernel or get_vdi_opt_kernel()
    c = _vdi_slide_chrome(
        k,
        kicker=str(spec.get("kicker", "HALBWACHS SYNCHRONOUS ARCHITECTURE  |  VDI DIAGRAM")),
        title=str(spec.get("title", "SYNCHRONOUS VERIFICATION WRAPPER P'")),
        subtitle=str(spec.get("subtitle", "Loop-free kernel with explicit pre(state) causal delay")),
        page_tag=page_tag,
        accent=4,
        footer=str(spec.get("footer") or "Nuclide Research ||| Halbwachs VDI Diagram (Advisory Only)"),
    )

    # Stage coordinate box: x in [-3640, 3640], y in [-1240, 1780]
    x_min, x_max = -3640.0, 3640.0
    y_min, y_max = -1240.0, 1720.0
    sw = x_max - x_min
    sh = y_max - y_min

    # Optional dashed verification wrapper box P'
    wrapper = spec.get("wrapper")
    if isinstance(wrapper, Mapping):
        wx = x_min + max(0.0, min(0.9, float(wrapper.get("x", 0.04)))) * sw
        wy = y_min + max(0.0, min(0.9, float(wrapper.get("y", 0.06)))) * sh
        ww = max(0.15, min(0.96, float(wrapper.get("w", 0.92)))) * sw
        wh = max(0.15, min(0.92, float(wrapper.get("h", 0.78)))) * sh
        c.set_writing_mode(MD_REPLACE)
        c.set_line(line_type=2, width=2, color=5)
        c.v_pline([(wx, wy), (wx + ww, wy), (wx + ww, wy + wh), (wx, wy + wh), (wx, wy)])
        c.set_writing_mode(MD_TRANS)
        c.set_text(font=14, color=5, effects=1, point=10)
        c.v_justified(wx + 90, wy + 180, ww - 180, _clean_ascii(wrapper.get("label", "P' VERIFICATION WRAPPER"), 48))

    nodes = [dict(n) for n in (spec.get("nodes") or []) if isinstance(n, Mapping)][:10]
    edges = [dict(e) for e in (spec.get("edges") or []) if isinstance(e, Mapping)][:16]

    # Compute node centers and bounding boxes
    node_pos: dict[str, tuple[float, float, float, float]] = {}
    for idx, nd in enumerate(nodes):
        nid = str(nd.get("id", f"n{idx}"))
        nx = x_min + max(0.08, min(0.92, float(nd.get("x", (idx + 1) / (len(nodes) + 1))))) * sw
        ny = y_min + max(0.14, min(0.84, float(nd.get("y", 0.48)))) * sh
        shape = str(nd.get("shape", "rect")).lower()
        hw = 540.0 if shape == "circle" else 760.0
        hh = 320.0 if shape == "circle" else 310.0
        node_pos[nid] = (nx, ny, hw, hh)

    # Draw edges first so nodes sit crisply above arrowheads
    for ed in edges:
        src = str(ed.get("src", ""))
        dst = str(ed.get("dst", ""))
        if src not in node_pos or dst not in node_pos:
            continue
        sx, sy, shw, shh = node_pos[src]
        dx, dy, dhw, dhh = node_pos[dst]
        style = str(ed.get("style", "solid")).lower()
        elbl = _clean_ascii(ed.get("label", ""), 44)

        c.set_writing_mode(MD_REPLACE)
        if style == "feedback" or src == dst:
            # Halbwachs underneath pre(state) causal feedback loop
            loop_y = max(sy + shh, dy + dhh) + 380.0
            loop_y = min(1920.0, loop_y)
            c.set_line(line_type=2, width=2, color=7)
            c.v_pline([(sx, sy + shh), (sx, loop_y), (dx, loop_y), (dx, dy + dhh)])
            # Tip square at dst bottom
            c.set_fill(color=7, rgb_1000=VDI_RGB_1000[7])
            c.v_bar(dx - 55, dy + dhh + 95, dx + 55, dy + dhh)
            if elbl:
                c.set_writing_mode(MD_TRANS)
                c.set_text(font=14, color=7, effects=1, point=9)
                mid_x = 0.5 * (sx + dx) - 960.0
                c.v_justified(max(-3500, mid_x), min(2100, loop_y + 180), 2600, elbl)
        else:
            c.set_line(line_type=1, width=2, color=5)
            x0 = sx + shw if dx >= sx else sx - shw
            x1 = dx - dhw if dx >= sx else dx + dhw
            c.v_pline([(x0, sy), (x1, dy)])
            c.set_fill(color=5, rgb_1000=VDI_RGB_1000[5])
            c.v_bar(x1 - 50, dy + 50, x1 + 50, dy - 50)
            if elbl:
                c.set_writing_mode(MD_TRANS)
                c.set_text(font=2, color=5, effects=0, point=8)
                mx = min(x0, x1) + 55.0
                my = 0.5 * (sy + dy) - 115.0
                c.v_justified(mx, my, max(500.0, abs(x1 - x0) - 90.0), elbl)

    # Draw nodes
    for idx, nd in enumerate(nodes):
        nid = str(nd.get("id", f"n{idx}"))
        nx, ny, hw, hh = node_pos[nid]
        shape = str(nd.get("shape", "rect")).lower()
        acc = _color_name_to_vdi_idx(str(nd.get("accent", "blue")))
        lbl = _clean_ascii(nd.get("label", nid), 22)
        sub = _clean_ascii(nd.get("sublabel", ""), 26)

        c.set_writing_mode(MD_REPLACE)
        c.set_fill(color=12, rgb_1000=VDI_RGB_1000[12])
        c.set_line(line_type=1, width=2, color=acc)
        if shape == "circle":
            c.v_circle(nx, ny, min(hw, hh))
        else:
            c.v_bar(nx - hw, ny + hh, nx + hw, ny - hh)
            c.v_pline(
                [
                    (nx - hw, ny - hh),
                    (nx + hw, ny - hh),
                    (nx + hw, ny + hh),
                    (nx - hw, ny + hh),
                    (nx - hw, ny - hh),
                ]
            )
            # Top color accent cap
            c.set_fill(color=acc, rgb_1000=VDI_RGB_1000.get(acc, (230, 510, 960)))
            c.v_bar(nx - hw, ny - hh + 65, nx + hw, ny - hh)

        c.set_writing_mode(MD_TRANS)
        c.set_text(font=14, color=0, effects=1, point=11)
        c.v_justified(nx - hw + 80, ny + (15 if not sub else -30), (2 * hw) - 160, lbl)
        if sub:
            c.set_text(font=2, color=15, effects=0, point=9)
            c.v_justified(nx - hw + 80, ny + 185, (2 * hw) - 160, sub)

    # Bottom invariant banner if supplied
    inv = _clean_ascii(spec.get("invariant", ""), 82)
    if inv:
        c.set_writing_mode(MD_REPLACE)
        c.set_fill(color=12, rgb_1000=VDI_RGB_1000[12])
        c.v_bar(-3760, 2140, 3760, 1780)
        c.set_line(color=4, width=1)
        c.v_pline([(-3760, 1780), (3760, 1780), (3760, 2140), (-3760, 2140), (-3760, 1780)])
        c.set_writing_mode(MD_TRANS)
        c.set_text(font=14, color=5, effects=1, point=9)
        c.v_justified(-3600, 2010, 7200, f"INVARIANT: {inv}")

    return c.build_bytes()


def build_compare_vdi_slide(
    spec: Mapping[str, Any],
    *,
    page_tag: str = "06/09",
    kernel: BalmaVdiOptKernel | None = None,
) -> tuple[bytes, dict[str, Any]]:
    """Compile a Halbwachs side-by-side (a) vs (b) comparison slide into Appendix-F VDI."""
    k = kernel or get_vdi_opt_kernel()
    c = _vdi_slide_chrome(
        k,
        kicker=str(spec.get("kicker", "HALBWACHS SIDE-BY-SIDE COMPARISON  |  (a) VS (b)")),
        title=str(spec.get("title", "(a) BASELINE  VS  (b) VERIFIED KERNEL")),
        subtitle=str(spec.get("subtitle", "Assert-C structural comparison with ground-truth invariant")),
        page_tag=page_tag,
        accent=7,
        footer=str(spec.get("footer") or "Nuclide Research ||| Side-by-Side Comparison (Advisory Only)"),
    )

    panels = [
        (
            -3760.0,
            -90.0,
            _clean_ascii(spec.get("left_title", "(a) Unverified Path"), 40),
            _color_name_to_vdi_idx(str(spec.get("left_accent", "blue"))),
            [str(x) for x in (spec.get("left_lines") or [])][:6],
            _clean_ascii(spec.get("left_badge", "(a)"), 18),
        ),
        (
            90.0,
            3760.0,
            _clean_ascii(spec.get("right_title", "(b) Synchronous Kernel"), 40),
            _color_name_to_vdi_idx(str(spec.get("right_accent", "pink"))),
            [str(x) for x in (spec.get("right_lines") or [])][:6],
            _clean_ascii(spec.get("right_badge", "(b)"), 18),
        ),
    ]

    for x0, x1, ptitle, pcol, lines, badge in panels:
        c.set_writing_mode(MD_REPLACE)
        c.set_fill(color=12, rgb_1000=VDI_RGB_1000[12])
        c.v_bar(x0, 1660, x1, -1240)
        c.set_line(color=pcol, width=2)
        c.v_pline([(x0, -1240), (x1, -1240), (x1, 1660), (x0, 1660), (x0, -1240)])
        c.set_fill(color=pcol, rgb_1000=VDI_RGB_1000.get(pcol, (230, 510, 960)))
        c.v_bar(x0, -900, x1, -1240)
        c.set_writing_mode(MD_TRANS)
        c.set_text(font=14, color=0, effects=1, point=11)
        c.v_justified(x0 + 140, -1010, (x1 - x0) - 280, f"{badge}  {ptitle}")

        y = -580.0
        for ln in lines:
            c.set_writing_mode(MD_REPLACE)
            c.set_fill(color=pcol, rgb_1000=VDI_RGB_1000.get(pcol, (230, 510, 960)))
            c.v_bar(x0 + 140, y + 35, x0 + 240, y - 65)
            c.set_writing_mode(MD_TRANS)
            c.set_text(font=2, color=0, effects=0, point=9)
            clean_ln = _clean_ascii(ln, 76)
            if len(clean_ln) <= 38:
                c.v_justified(x0 + 320, y + 10, (x1 - x0) - 440, clean_ln)
                y += 350.0
            else:
                cut = clean_ln.rfind(" ", 0, 38)
                if cut < 14:
                    cut = 38
                c.v_justified(x0 + 320, y - 10, (x1 - x0) - 440, clean_ln[:cut].strip())
                c.v_justified(x0 + 320, y + 145, (x1 - x0) - 440, clean_ln[cut:].strip()[:38])
                y += 420.0

    inv = _clean_ascii(spec.get("invariant", "measurement != evidence != belief update != action"), 82)
    c.set_writing_mode(MD_REPLACE)
    c.set_fill(color=12, rgb_1000=VDI_RGB_1000[12])
    c.v_bar(-3760, 2140, 3760, 1780)
    c.set_line(color=5, width=1)
    c.v_pline([(-3760, 1780), (3760, 1780), (3760, 2140), (-3760, 2140), (-3760, 1780)])
    c.set_writing_mode(MD_TRANS)
    c.set_text(font=14, color=5, effects=1, point=9)
    c.v_justified(-3600, 2010, 7200, f"INVARIANT: {inv}")
    return c.build_bytes()


# ---------------------------------------------------------------------------
# 4. Slide 09: Live Lab Bench (Kloster Math + Read-Only Repo Radar)
# ---------------------------------------------------------------------------


def build_lab_bench_vdi_slide(
    kloster_probe: Mapping[str, Any] | None,
    kloster_history: Sequence[Mapping[str, Any]],
    repo_radar: Mapping[str, Any],
    *,
    page_tag: str = "09/09",
    kernel: BalmaVdiOptKernel | None = None,
) -> tuple[bytes, dict[str, Any]]:
    """Compile Slide 09 (Live Lab Bench: 0-Token Kloster Math + Repo Radar)."""
    k = kernel or get_vdi_opt_kernel()
    kp = dict(kloster_probe) if kloster_probe else evaluate_kloster_probe([0.62, 0.24, 0.10, 0.04], label="default_bandpass")
    c = _vdi_slide_chrome(
        k,
        kicker="LIVE LAB BENCH  |  0-TOKEN KLOSTER MATH + READ-ONLY REPO RADAR",
        title="OPERATIONAL METACOGNITION & CODEBASE INSTRUMENT",
        subtitle=(
            f"Gate={kp['decision_gate']} | A_tau={kp['a_tau']} Phi4={kp['phi4']:.3f} H={kp['shannon_bits']:.2f}b | "
            f"{repo_radar.get('repo_name', '?')}@{repo_radar.get('head_short', '?')}"
        ),
        page_tag=page_tag,
        accent=4,
    )

    # Left panel: Kloster Simplex + tau threshold line
    c.set_writing_mode(MD_REPLACE)
    c.set_fill(color=12, rgb_1000=VDI_RGB_1000[12])
    c.v_bar(-3760, 2100, 120, -1240)
    c.set_line(color=4, width=1)
    c.v_pline([(-3760, -1240), (120, -1240), (120, 2100), (-3760, 2100), (-3760, -1240)])

    c.set_writing_mode(MD_TRANS)
    c.set_text(font=14, color=5, effects=1, point=11)
    c.v_justified(-3560, -960, 3500, f"KLOSTER SIMPLEX: {kp['label']} (tau={kp['tau']})")

    bar_x0 = -3560.0
    bar_x1 = -120.0
    bar_w = bar_x1 - bar_x0
    by = -540.0
    tau_val = float(kp.get("tau", 0.12))
    for item in (kp.get("tokens") or [])[:5]:
        tok = _clean_ascii(item.get("token", "?"), 18)
        pv = max(0.0, min(1.0, float(item.get("p", 0.0))))
        above = pv > tau_val
        c.set_writing_mode(MD_TRANS)
        c.set_text(font=2, color=0 if above else 15, effects=0, point=9)
        c.v_justified(bar_x0, by, 3300, f"{tok}  p={pv:.4f}  {'[> tau]' if above else '[tail]'}")
        c.set_writing_mode(MD_REPLACE)
        c.set_fill(color=11, rgb_1000=VDI_RGB_1000[11])
        c.v_bar(bar_x0, by + 230, bar_x1, by + 70)
        bcol = 7 if (above and kp.get("overconf_risk")) else (4 if above else 8)
        c.set_fill(color=bcol, rgb_1000=VDI_RGB_1000[bcol])
        c.v_bar(bar_x0, by + 230, max(bar_x0 + 40.0, bar_x0 + bar_w * pv), by + 70)
        by += 410.0

    # Vertical dashed tau floor cutoff line
    tau_x = bar_x0 + bar_w * tau_val
    c.set_writing_mode(MD_REPLACE)
    c.set_line(line_type=2, width=2, color=7)
    c.v_pline([(tau_x, -680), (tau_x, min(1550, by - 40))])

    # Kloster numeric readout strip at bottom of left panel
    c.set_writing_mode(MD_TRANS)
    c.set_text(font=2, color=5, effects=0, point=9)
    c.v_justified(
        -3560,
        1750,
        3520,
        f"M2^1/2={kp['m2_sqrt']:.4f} | Margin={kp['top1_margin']:.4f} | Band={kp['bandpass_mass']:.3f}",
    )
    c.set_text(font=2, color=15, effects=0, point=8)
    c.v_justified(-3560, 1980, 3520, f"History: {len(kloster_history)} probes | SHA384: {kp['sha384'][:18]}..")

    # Right panel: Read-Only Git & Repository Radar
    c.set_writing_mode(MD_REPLACE)
    c.set_fill(color=12, rgb_1000=VDI_RGB_1000[12])
    c.v_bar(280, 2100, 3760, -1240)
    c.set_line(line_type=1, color=7, width=1)
    c.v_pline([(280, -1240), (3760, -1240), (3760, 2100), (280, 2100), (280, -1240)])

    c.set_writing_mode(MD_TRANS)
    c.set_text(font=14, color=7, effects=1, point=11)
    c.v_justified(460, -960, 3150, f"REPO RADAR: {repo_radar.get('repo_name', 'workspace')}")

    c.set_text(font=2, color=0, effects=0, point=10)
    c.v_justified(
        460,
        -560,
        3150,
        f"Branch: {repo_radar.get('branch', '?')}  |  HEAD: {repo_radar.get('head_short', '?')}",
    )
    c.v_justified(
        460,
        -260,
        3150,
        f"Modified: {repo_radar.get('modified_count', 0)}  |  Untracked: {repo_radar.get('untracked_count', 0)}  |  SHA384: {repo_radar.get('sha384_entries', 0)}",
    )

    c.set_text(font=14, color=5, effects=1, point=10)
    c.v_justified(460, 140, 3150, "RECENT COMMITS (READ-ONLY)")
    cy = 480.0
    for cm in (repo_radar.get("recent_commits") or [])[:5]:
        c.set_text(font=2, color=15, effects=0, point=8)
        c.v_justified(460, cy, 3150, _clean_ascii(cm, 44))
        cy += 300.0

    return c.build_bytes()


# ---------------------------------------------------------------------------
# 5. SHA-384 Sealed Persistent Desk State
# ---------------------------------------------------------------------------


def save_agent_desk_state(payload: Mapping[str, Any], desk_path: Path | None = None) -> dict[str, Any]:
    """Save Antigravity's desk state (storyboard deck, annotations, notes, probes) with SHA-384 seal."""
    path = Path(desk_path) if desk_path is not None else (default_workspace_dir() / "desk_state.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {
        "contract": AGENT_DESK_CONTRACT,
        "saved_at": round(time.time(), 3),
        "payload": dict(payload),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    seal = canonical_sha384(body)
    envelope = dict(body, desk_sha384=seal)
    path.write_text(json.dumps(envelope, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return {
        "ok": True,
        "path": str(path),
        "bytes": path.stat().st_size,
        "desk_sha384": seal,
    }


def load_agent_desk_state(desk_path: Path | None = None) -> dict[str, Any]:
    """Load and SHA-384 verify Antigravity's persistent desk state."""
    path = Path(desk_path) if desk_path is not None else default_desk_path()
    if not path.is_file():
        return {"ok": False, "error": f"Desk state not found: {path}", "integrity_verified": False}
    try:
        env = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"ok": False, "error": f"Invalid desk JSON: {exc}", "integrity_verified": False}

    claimed = str(env.get("desk_sha384", ""))
    body = {k: v for k, v in env.items() if k != "desk_sha384"}
    recomputed = canonical_sha384(body)
    if not claimed or claimed != recomputed:
        return {
            "ok": False,
            "error": "SHA-384 integrity mismatch on persistent desk state",
            "integrity_verified": False,
        }
    return {
        "ok": True,
        "path": str(path),
        "integrity_verified": True,
        "desk_sha384": recomputed,
        "payload": env.get("payload", {}),
    }


__all__ = [
    "AGENT_DESK_CONTRACT",
    "build_compare_vdi_slide",
    "build_halbwachs_diagram_vdi_slide",
    "build_lab_bench_vdi_slide",
    "default_desk_path",
    "default_export_dir",
    "default_workspace_dir",
    "evaluate_kloster_probe",
    "inspect_repo_radar",
    "load_agent_desk_state",
    "load_session_events_from_path",
    "save_agent_desk_state",
]
