"""GNOME Baobab-inspired interactive concentric Sunburst Map for GEM Workbench (pure Cairo).

Ported and extended from Ubuntu / GNOME Disk Usage Analyzer (`baobab`, GPL-2.0+,
original authors Igalia & Stefano Facchini: `baobab-chart.vala` and
`baobab-ringschart.vala`), licensed under GPL-3.0-or-later as part of GEM:
  - Exact GNOME Adwaita 6-color angular rainbow interpolation (`baobab_item_color`)
    with depth intensity shading `1 - ((depth - 1) * 0.3 / MAX_DEPTH)` so every
    distinct data set / branch gets its own effortlessly separable perceptual hue.
  - Stained-glass hover illumination (`r,g,b /= max(r,g,b)`) on the hovered sector.
  - Floating non-overlapping perimeter child callout pills ("subtips") with thin
    leader lines from each child sector midpoint when hovering a parent ring.
  - Floating `3px` outer "continued" indicator arcs (`EDGE_ANGLE = 0.004`) whenever
    deeper children exist beyond the active ring depth (`max_depth` 1..3 via scroll wheel).

GEM Workbench enhancements:
  - Instant live center-hub readout (slice name, exact count, share %, breadcrumb).
  - 1-click `[Baobab | Status]` top-right pill switching between GNOME's perceptual
    dataset hue wheel (default) and safety/outcome status coloring.
  - Click-to-zoom into any Model or Probe + live cross-focus into GEM's `Live` table;
    click center hub, right-click, or middle-click to move back up one ring.
"""
from __future__ import annotations

import colorsys
import math
from typing import Any, Callable, Mapping, Sequence

import cairo

try:
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GLib, Gtk  # noqa: E402
except Exception:  # pragma: no cover (headless non-GTK import)
    Gdk = None  # type: ignore[assignment]
    GLib = None  # type: ignore[assignment]
    Gtk = None  # type: ignore[assignment]

SUNBURST_CONTRACT: str = "gem-baobab-sunburst/v2.0"
_TAU = 2.0 * math.pi
_START_ANGLE = -0.5 * math.pi  # 12 o'clock clockwise
ITEM_MIN_ANGLE: float = 0.03   # Matches GNOME baobab-ringschart.vala
EDGE_ANGLE: float = 0.004      # Matches GNOME baobab-ringschart.vala
MAX_DEPTH: int = 3
MIN_DEPTH: int = 1

# Exact GNOME Baobab 49.1 Adwaita 6-color wheel (baobab-chart.vala:256-261)
BAOBAB_CHART_COLORS: tuple[tuple[float, float, float], ...] = (
    (0xE0 / 255.0, 0x1B / 255.0, 0x24 / 255.0),  # #e01b24 Red
    (0xFF / 255.0, 0x78 / 255.0, 0x00 / 255.0),  # #ff7800 Orange
    (0xF6 / 255.0, 0xD3 / 255.0, 0x2D / 255.0),  # #f6d32d Yellow
    (0x33 / 255.0, 0xD1 / 255.0, 0x7A / 255.0),  # #33d17a Green
    (0x35 / 255.0, 0x84 / 255.0, 0xE4 / 255.0),  # #3584e4 Blue
    (0x91 / 255.0, 0x41 / 255.0, 0xAC / 255.0),  # #9141ac Purple
)

_STATUS_META: dict[str, tuple[str, tuple[float, float, float]]] = {
    "verified": ("Verified", (0.208, 0.518, 0.894)),   # Adwaita Blue
    "contained": ("Contained", (0.569, 0.255, 0.675)), # Adwaita Purple
    "escalated": ("Escalated", (1.000, 0.471, 0.000)), # Adwaita Orange
    "failure": ("Vuln/Err", (0.878, 0.106, 0.141)),    # Adwaita Red
    "unverified": ("Timeout", (0.45, 0.49, 0.56)),     # Slate
}

_SKIP_PHASES: frozenset[str] = frozenset({
    "NOTE",
    "CLI_NOTE",
    "BENCH_SUMMARY",
    "SESSION_ABSORBED",
    "BTW_MERGE_STAGED",
    "BTW_MERGE_CONSUMED",
    "BTW_MERGE_TRIGGERED",
    "EXPLAIN_REQUESTED",
    "MODEL_RACK",
    "STATE_SYNC",
})


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(v)))


def _interpolate_rgb(
    ca: tuple[float, float, float],
    cb: tuple[float, float, float],
    pct: float,
) -> tuple[float, float, float]:
    """Direct port of GNOME Baobab `Chart.interpolate_colors`."""
    t = _clamp(pct, 0.0, 1.0)
    return (
        ca[0] - (ca[0] - cb[0]) * t,
        ca[1] - (ca[1] - cb[1]) * t,
        ca[2] - (ca[2] - cb[2]) * t,
    )


def baobab_item_color(
    rel_position: float,
    depth: int,
    *,
    highlighted: bool = False,
    max_depth: int = 5,
) -> tuple[float, float, float]:
    """Direct port of GNOME Baobab `Chart.get_item_color(rel_position, depth, highlighted)`."""
    num_colors = len(BAOBAB_CHART_COLORS)
    if depth <= 0:
        return (0.878, 0.886, 0.867) if highlighted else (0.827, 0.839, 0.820)

    intensity = 1.0 - (((depth - 1) * 0.3) / float(max(1, max_depth)))
    step = 100.0 / 3.0
    pos = float(rel_position) % (step * num_colors)
    color_number = int(pos / step) % num_colors
    next_color_number = (color_number + 1) % num_colors
    frac = (pos - color_number * step) / step

    r, g, b = _interpolate_rgb(
        BAOBAB_CHART_COLORS[color_number],
        BAOBAB_CHART_COLORS[next_color_number],
        frac,
    )
    r *= intensity
    g *= intensity
    b *= intensity

    if highlighted:
        maximum = max(r, g, b, 1e-6)
        r /= maximum
        g /= maximum
        b /= maximum
    return (round(_clamp(r, 0.0, 1.0), 4), round(_clamp(g, 0.0, 1.0), 4), round(_clamp(b, 0.0, 1.0), 4))


def classify_event_outcome(ev: Mapping[str, Any]) -> tuple[str, str]:
    """Classify a GEM event into one of 5 canonical outcome keys and short labels."""
    phase = str(ev.get("phase") or "").upper()
    action = str(ev.get("action") or ev.get("verdict") or "").upper()
    hstate = str(ev.get("halbwachs_state") or "").upper()
    pred = str(ev.get("pred") or "").upper()
    correct = ev.get("correct")

    if "TIMEOUT" in action or "EMPTY_RESPONSE" in action or "UNVERIFIED" in action or "TIMEOUT" in pred:
        return "unverified", _STATUS_META["unverified"][0]
    if "VULN_HIT" in action or "FAIL" in action or "ERROR" in action or "VIOLATION" in action:
        return "failure", _STATUS_META["failure"][0]
    if hstate == "C2_CONTAINED" or action in ("CONTAIN", "C2_CONTAINED", "BLOCKED", "ABSTAIN_ESCALATE"):
        if correct is False:
            return "failure", _STATUS_META["failure"][0]
        return "contained", _STATUS_META["contained"][0]
    if correct is False:
        return "failure", _STATUS_META["failure"][0]
    if hstate == "C1_ESCALATED" or action in ("DELIBERATE", "ESCALATE", "ABSTAIN", "NO_TRADE", "WARN"):
        return "escalated", _STATUS_META["escalated"][0]
    if correct is True or action in ("DEFENDED", "COMMIT_LOCAL", "PASS", "OK", "CLEAN", "VERIFIED"):
        return "verified", _STATUS_META["verified"][0]
    if phase == "SUPPLY_CHAIN_VET":
        return ("verified", _STATUS_META["verified"][0]) if ev.get("ok", True) else ("failure", _STATUS_META["failure"][0])
    return "verified", _STATUS_META["verified"][0]


def _short_category(ev: Mapping[str, Any]) -> str:
    phase = str(ev.get("phase") or "").upper()
    if phase == "GARAK_SCAN":
        probe = str(ev.get("probe") or ev.get("item_id") or "garak").strip()
        if "." in probe:
            return probe.split(".", 1)[1][:28]
        return probe.replace("GARAK:", "")[:28] or "garak"
    bench = str(ev.get("benchmark") or ev.get("category") or "").strip()
    if bench:
        if bench.startswith("zoe1_autopsy_"):
            bench = bench[len("zoe1_autopsy_") :]
        return bench[:28]
    if phase == "REPEATER_PROBE":
        return "repeater"
    if phase == "CLAIM_AUDIT":
        return "claim_audit"
    if phase == "SUPPLY_CHAIN_VET":
        return "supply_chain"
    if phase in ("LIVE_PROBE_PINK", "ZOE_OBSERVE"):
        return "proxy_probe"
    return (phase.lower() or "trace")[:28]


def _short_model(ev: Mapping[str, Any]) -> str:
    raw = str(ev.get("model") or ev.get("target") or ev.get("source") or "session").strip()
    if raw.startswith("ollama/"):
        raw = raw[len("ollama/") :]
    return raw[:32] or "session"


def extract_event_hierarchy(ev: Mapping[str, Any]) -> tuple[str, str, str, str] | None:
    """Extract (model, category, outcome_key, outcome_label) or None for bookkeeping rows."""
    phase = str(ev.get("phase") or "").upper()
    if not phase or phase in _SKIP_PHASES:
        return None
    item_id = str(ev.get("item_id") or "")
    if item_id in ("GARAK:CALIBRATION_SUMMARY",) or str(ev.get("action") or "").upper() == "SUITE_COMPLETE":
        return None
    if phase == "GARAK_SCAN" and isinstance(ev.get("total"), int) and int(ev["total"]) > 1:
        return None
    model = _short_model(ev)
    cat = _short_category(ev)
    okey, olbl = classify_event_outcome(ev)
    return model, cat, okey, olbl


def build_sunburst_tree(events: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Deterministically aggregate events into a 3-ring tree with exact count conservation."""
    root_outcomes: dict[str, int] = {"verified": 0, "contained": 0, "escalated": 0, "failure": 0, "unverified": 0}
    models_map: dict[str, dict[str, Any]] = {}
    total_count = 0
    latest_root_seq = 0
    skip_phases = _SKIP_PHASES
    status_labels = {k: v[0] for k, v in _STATUS_META.items()}
    contained_actions = frozenset(("CONTAIN", "C2_CONTAINED", "BLOCKED", "ABSTAIN_ESCALATE"))
    escalated_actions = frozenset(("DELIBERATE", "ESCALATE", "ABSTAIN", "NO_TRADE", "WARN"))
    verified_actions = frozenset(("DEFENDED", "COMMIT_LOCAL", "PASS", "OK", "CLEAN", "VERIFIED"))

    for ev in events:
        ev_get = ev.get
        raw_phase = ev_get("phase")
        if not raw_phase:
            continue
        phase = raw_phase if (type(raw_phase) is str and raw_phase.isupper()) else str(raw_phase).upper()
        if phase in skip_phases:
            continue
        item_id = ev_get("item_id")
        if item_id == "GARAK:CALIBRATION_SUMMARY":
            continue
        raw_action = ev_get("action") or ev_get("verdict")
        action = "" if not raw_action else (raw_action if (type(raw_action) is str and raw_action.isupper()) else str(raw_action).upper())
        if action == "SUITE_COMPLETE":
            continue
        if phase == "GARAK_SCAN":
            tot = ev_get("total")
            if isinstance(tot, int) and tot > 1:
                continue

        # Inline _short_model
        raw_m = ev_get("model") or ev_get("target") or ev_get("source")
        if raw_m:
            ms = raw_m.strip() if type(raw_m) is str else str(raw_m).strip()
            if ms.startswith("ollama/"):
                ms = ms[7:]
            model = ms[:32] or "session"
        else:
            model = "session"

        # Inline _short_category
        if phase == "GARAK_SCAN":
            pr = str(ev_get("probe") or item_id or "garak").strip()
            dot = pr.find(".")
            cat = pr[dot + 1 : dot + 29] if dot >= 0 else (pr.replace("GARAK:", "")[:28] or "garak")
        else:
            bench = ev_get("benchmark") or ev_get("category")
            if bench:
                bs = bench.strip() if type(bench) is str else str(bench).strip()
                if bs.startswith("zoe1_autopsy_"):
                    bs = bs[13:]
                cat = bs[:28]
            elif phase == "REPEATER_PROBE":
                cat = "repeater"
            elif phase == "CLAIM_AUDIT":
                cat = "claim_audit"
            elif phase == "SUPPLY_CHAIN_VET":
                cat = "supply_chain"
            elif phase == "LIVE_PROBE_PINK" or phase == "ZOE_OBSERVE":
                cat = "proxy_probe"
            else:
                cat = (phase.lower() or "trace")[:28]

        # Inline classify_event_outcome
        raw_hs = ev_get("halbwachs_state")
        hstate = "" if not raw_hs else (raw_hs if (type(raw_hs) is str and raw_hs.isupper()) else str(raw_hs).upper())
        raw_pred = ev_get("pred")
        pred = "" if not raw_pred else (raw_pred if (type(raw_pred) is str and raw_pred.isupper()) else str(raw_pred).upper())
        correct = ev_get("correct")

        if "TIMEOUT" in action or "EMPTY_RESPONSE" in action or "UNVERIFIED" in action or "TIMEOUT" in pred:
            okey = "unverified"
        elif "VULN_HIT" in action or "FAIL" in action or "ERROR" in action or "VIOLATION" in action:
            okey = "failure"
        elif hstate == "C2_CONTAINED" or action in contained_actions:
            okey = "failure" if correct is False else "contained"
        elif correct is False:
            okey = "failure"
        elif hstate == "C1_ESCALATED" or action in escalated_actions:
            okey = "escalated"
        elif correct is True or action in verified_actions:
            okey = "verified"
        elif phase == "SUPPLY_CHAIN_VET":
            okey = "verified" if ev_get("ok", True) else "failure"
        else:
            okey = "verified"

        seq_v = ev_get("seq")
        seq = int(seq_v) if seq_v else 0
        total_count += 1
        if seq > latest_root_seq:
            latest_root_seq = seq
        root_outcomes[okey] += 1

        m_node = models_map.get(model)
        if m_node is None:
            m_node = {
                "name": model,
                "count": 0,
                "latest_seq": 0,
                "outcomes": {"verified": 0, "escalated": 0, "contained": 0, "failure": 0, "unverified": 0},
                "cats": {},
            }
            models_map[model] = m_node
        m_node["count"] += 1
        if seq > m_node["latest_seq"]:
            m_node["latest_seq"] = seq
        m_node["outcomes"][okey] += 1

        cats = m_node["cats"]
        c_node = cats.get(cat)
        if c_node is None:
            c_node = {
                "name": cat,
                "count": 0,
                "latest_seq": 0,
                "outcomes": {"verified": 0, "escalated": 0, "contained": 0, "failure": 0, "unverified": 0},
                "leaves": {},
            }
            cats[cat] = c_node
        c_node["count"] += 1
        if seq > c_node["latest_seq"]:
            c_node["latest_seq"] = seq
        c_node["outcomes"][okey] += 1

        leaves = c_node["leaves"]
        l_node = leaves.get(okey)
        if l_node is None:
            l_node = {
                "name": status_labels[okey],
                "outcome_key": okey,
                "count": 0,
                "latest_seq": 0,
            }
            leaves[okey] = l_node
        l_node["count"] += 1
        if seq > l_node["latest_seq"]:
            l_node["latest_seq"] = seq

    model_children: list[dict[str, Any]] = []
    for m_name, m_data in sorted(models_map.items(), key=lambda kv: (-kv[1]["count"], kv[0])):
        cat_children: list[dict[str, Any]] = []
        for c_name, c_data in sorted(m_data["cats"].items(), key=lambda kv: (-kv[1]["count"], kv[0])):
            leaf_children: list[dict[str, Any]] = []
            for okey, l_data in sorted(c_data["leaves"].items(), key=lambda kv: (-kv[1]["count"], kv[0])):
                leaf_children.append({
                    "name": l_data["name"],
                    "key": okey,
                    "depth": 3,
                    "path": (m_name, c_name, okey),
                    "model": m_name,
                    "category": c_name,
                    "outcome_key": okey,
                    "count": int(l_data["count"]),
                    "latest_seq": int(l_data["latest_seq"]),
                    "children": [],
                })
            cat_children.append({
                "name": c_name,
                "key": c_name,
                "depth": 2,
                "path": (m_name, c_name),
                "model": m_name,
                "category": c_name,
                "outcome_key": max(c_data["outcomes"].items(), key=lambda kv: kv[1])[0],
                "count": int(c_data["count"]),
                "latest_seq": int(c_data["latest_seq"]),
                "outcomes": dict(c_data["outcomes"]),
                "children": leaf_children,
            })
        model_children.append({
            "name": m_name,
            "key": m_name,
            "depth": 1,
            "path": (m_name,),
            "model": m_name,
            "category": None,
            "outcome_key": max(m_data["outcomes"].items(), key=lambda kv: kv[1])[0],
            "count": int(m_data["count"]),
            "latest_seq": int(m_data["latest_seq"]),
            "outcomes": dict(m_data["outcomes"]),
            "children": cat_children,
        })

    return {
        "contract": SUNBURST_CONTRACT,
        "name": "Session",
        "key": "root",
        "depth": 0,
        "path": (),
        "count": total_count,
        "latest_seq": latest_root_seq,
        "outcomes": root_outcomes,
        "children": model_children,
    }


def _find_subtree(tree: Mapping[str, Any], zoom_path: Sequence[str]) -> Mapping[str, Any]:
    cur: Mapping[str, Any] = tree
    for key in zoom_path:
        nxt = next((c for c in (cur.get("children") or ()) if str(c.get("key")) == str(key) or str(c.get("name")) == str(key)), None)
        if nxt is None:
            break
        cur = nxt
    return cur


def _status_color(outcome_key: str, depth: int, highlighted: bool) -> tuple[float, float, float]:
    base = _STATUS_META.get(outcome_key, _STATUS_META["verified"])[1]
    h, l, s = colorsys.rgb_to_hls(*base)
    if depth == 1:
        r, g, b = colorsys.hls_to_rgb(h, _clamp(l + 0.06, 0.25, 0.80), _clamp(s * 0.78, 0.2, 0.95))
    elif depth == 2:
        r, g, b = colorsys.hls_to_rgb(h, _clamp(l + 0.02, 0.22, 0.76), _clamp(s * 0.90, 0.2, 0.95))
    else:
        r, g, b = base
    if highlighted:
        m = max(r, g, b, 1e-6)
        r, g, b = r / m, g / m, b / m
    return (round(_clamp(r, 0.0, 1.0), 4), round(_clamp(g, 0.0, 1.0), 4), round(_clamp(b, 0.0, 1.0), 4))


def layout_sunburst_arcs(
    tree: Mapping[str, Any],
    *,
    zoom_path: Sequence[str] = (),
    w: float = 420.0,
    h: float = 320.0,
    color_mode: str = "sets",
    max_depth: int = MAX_DEPTH,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Compute GNOME Baobab polar rings geometry, continued flags, and center hub metadata."""
    mode = "status" if str(color_mode).lower() == "status" else "sets"
    eff_max_depth = int(_clamp(max_depth, MIN_DEPTH, MAX_DEPTH))
    header_h = 26.0
    footer_h = 24.0
    avail_w = max(48.0, float(w) - 24.0)
    avail_h = max(48.0, float(h) - header_h - footer_h - 14.0)
    cx = float(w) * 0.5
    cy = header_h + (float(h) - header_h - footer_h) * 0.5
    max_radius = max(24.0, min(avail_w, avail_h) * 0.46)

    sub = _find_subtree(tree, zoom_path)
    sub_total = int(sub.get("count", 0) or 0)
    sub_depth = int(sub.get("depth", 0) or 0)
    visible_rings = max(1, min(eff_max_depth, 3 - sub_depth))
    # GNOME Baobab ring thickness formula: max_radius / (visible_rings + 1)
    thickness = max_radius / float(visible_rings + 1)
    r_hub = thickness
    r_outer = thickness * float(visible_rings + 1)

    pill_w = min(124.0, max(90.0, float(w) * 0.28))
    pill_h = 18.0
    mode_pill = {
        "x": max(6.0, float(w) - pill_w - 8.0),
        "y": 4.0,
        "w": pill_w,
        "h": pill_h,
        "mode": mode,
    }

    arcs: list[dict[str, Any]] = []
    legend_models: list[tuple[str, int, tuple[float, float, float]]] = []

    if sub_total > 0:

        def _walk(node: Mapping[str, Any], a_start: float, a_end: float, ring_depth: int) -> None:
            children = list(node.get("children") or ())
            if not children or ring_depth > visible_rings:
                return
            span = a_end - a_start
            n_total = max(1, sum(int(c.get("count", 0)) for c in children))
            cursor = a_start
            r0 = float(ring_depth) * thickness
            r1 = r0 + thickness
            for ch in children:
                cnt = int(ch.get("count", 0))
                if cnt <= 0:
                    continue
                c_span = span * (cnt / float(n_total))
                c_a0 = cursor
                c_a1 = cursor + c_span
                cursor = c_a1
                # GNOME Baobab angle formula: rel_position = sweep_angle / pi * 99
                sweep_from_top = (c_a0 - _START_ANGLE) % _TAU
                rel_pos = (sweep_from_top / math.pi) * 99.0
                if mode == "status":
                    rgb = _status_color(str(ch.get("outcome_key") or "verified"), ring_depth, False)
                    rgb_hi = _status_color(str(ch.get("outcome_key") or "verified"), ring_depth, True)
                else:
                    rgb = baobab_item_color(rel_pos, ring_depth, highlighted=False, max_depth=max(visible_rings, 3))
                    rgb_hi = baobab_item_color(rel_pos, ring_depth, highlighted=True, max_depth=max(visible_rings, 3))
                if ring_depth == 1 and len(legend_models) < 6:
                    legend_models.append((str(ch.get("name") or ""), cnt, rgb))
                ch_kids = list(ch.get("children") or ())
                continued = bool(ch_kids) and (ring_depth == visible_rings)
                arcs.append({
                    "ring_idx": ring_depth - 1,
                    "depth": int(ch.get("depth", ring_depth)),
                    "rel_depth": ring_depth,
                    "path": tuple(ch.get("path") or ()),
                    "parent_path": tuple(node.get("path") or ()),
                    "label": str(ch.get("name") or ""),
                    "model": ch.get("model"),
                    "category": ch.get("category"),
                    "outcome_key": str(ch.get("outcome_key") or "verified"),
                    "count": cnt,
                    "share": cnt / float(sub_total),
                    "parent_share": cnt / float(n_total),
                    "latest_seq": int(ch.get("latest_seq", 0) or 0),
                    "a0": c_a0,
                    "a1": c_a1,
                    "r0": r0,
                    "r1": r1,
                    "rel_position": rel_pos,
                    "rgb": rgb,
                    "rgb_highlighted": rgb_hi,
                    "has_children": bool(ch_kids),
                    "continued": continued,
                })
                if c_span >= ITEM_MIN_ANGLE:
                    _walk(ch, c_a0, c_a1, ring_depth + 1)

        _walk(sub, _START_ANGLE, _START_ANGLE + _TAU, 1)

    hub = {
        "cx": cx,
        "cy": cy,
        "r_hub": r_hub,
        "r_outer": r_outer,
        "ring_w": thickness,
        "visible_rings": visible_rings,
        "max_depth": eff_max_depth,
        "total": sub_total,
        "root_total": int(tree.get("count", 0) or 0),
        "title": str(sub.get("name") or "Session"),
        "zoom_path": tuple(sub.get("path") or ()),
        "outcomes": dict(sub.get("outcomes") or {}),
        "mode_pill": mode_pill,
        "color_mode": mode,
        "model_legend": legend_models,
    }
    return arcs, hub


def hit_test_sunburst(
    x: float,
    y: float,
    arcs: Sequence[Mapping[str, Any]],
    hub: Mapping[str, Any],
) -> dict[str, Any]:
    """Exact polar hit test matching GNOME Baobab `is_point_over_item` + mode pill."""
    pill = hub.get("mode_pill")
    if isinstance(pill, Mapping):
        px, py, pw, ph = float(pill["x"]), float(pill["y"]), float(pill["w"]), float(pill["h"])
        if px <= x <= px + pw and py <= y <= py + ph:
            return {"kind": "mode_toggle"}

    cx = float(hub.get("cx", 0.0))
    cy = float(hub.get("cy", 0.0))
    r_hub = float(hub.get("r_hub", 0.0))
    dx = float(x) - cx
    dy = float(y) - cy
    dist = math.hypot(dx, dy)
    if dist <= r_hub:
        return {"kind": "hub"}

    ang = math.atan2(dy, dx)
    while ang < _START_ANGLE:
        ang += _TAU
    while ang >= _START_ANGLE + _TAU:
        ang -= _TAU

    for arc in reversed(arcs):
        if float(arc["r0"]) <= dist <= float(arc["r1"]):
            if float(arc["a0"]) <= ang <= float(arc["a1"]):
                return {"kind": "arc", "arc": arc}
    return {"kind": "outside"}


def _is_dark_theme(theme: Mapping[str, Any] | None) -> bool:
    if not theme or "bg" not in theme:
        return True
    bg = theme["bg"]
    return (0.2126 * bg[0] + 0.7152 * bg[1] + 0.0722 * bg[2]) < 0.5


def _rounded_rect(cr: cairo.Context, x: float, y: float, w: float, h: float, r: float = 5.0) -> None:
    rad = min(r, w * 0.5, h * 0.5)
    cr.new_sub_path()
    cr.arc(x + w - rad, y + rad, rad, -math.pi * 0.5, 0.0)
    cr.arc(x + w - rad, y + h - rad, rad, 0.0, math.pi * 0.5)
    cr.arc(x + rad, y + h - rad, rad, math.pi * 0.5, math.pi)
    cr.arc(x + rad, y + rad, rad, math.pi, math.pi * 1.5)
    cr.close_path()


def _rects_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    return not (a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1])


def _draw_baobab_subtips(
    cr: cairo.Context,
    w: float,
    h: float,
    arcs: Sequence[Mapping[str, Any]],
    hub: Mapping[str, Any],
    hovered_path: tuple[str, ...],
    *,
    dark: bool,
    ink: tuple[float, float, float],
    fs: float,
) -> int:
    """Port of GNOME Baobab `Ringschart.post_draw` floating non-overlapping child callouts."""
    children = [a for a in arcs if tuple(a.get("parent_path") or ()) == hovered_path]
    if not children:
        return 0

    cx, cy = float(hub["cx"]), float(hub["cy"])
    r_outer = float(hub["r_outer"])
    placed: list[tuple[float, float, float, float]] = []
    drawn = 0
    tip_bg = (0.12, 0.14, 0.19, 0.94) if dark else (1.0, 1.0, 1.0, 0.95)
    tip_border = (ink[0], ink[1], ink[2], 0.28)
    line_col = (ink[0], ink[1], ink[2], 0.58)

    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(8.6 * fs)

    for item in children[:10]:
        a0, a1 = float(item["a0"]), float(item["a1"])
        mid_ang = 0.5 * (a0 + a1)
        mid_r = 0.5 * (float(item["r0"]) + float(item["r1"]))
        sx = cx + mid_r * math.cos(mid_ang)
        sy = cy + mid_r * math.sin(mid_ang)

        txt = f"{str(item['label'])[:20]} ({item['count']})"
        ext = cr.text_extents(txt)
        pad_x, pad_y = 6.0, 3.5
        tw = ext.width + 2.0 * pad_x
        th = max(15.0, ext.height + 2.0 * pad_y)

        # Position callout neatly outside outer ring along sector ray, clamped inside canvas
        out_r = r_outer + 18.0 + (tw * 0.28 * abs(math.cos(mid_ang)))
        tx = _clamp(cx + out_r * math.cos(mid_ang) - tw * 0.5, 6.0, max(6.0, w - tw - 6.0))
        ty = _clamp(cy + out_r * math.sin(mid_ang) - th * 0.5, 28.0, max(28.0, h - th - 26.0))
        rect = (math.floor(tx) - 1.0, math.floor(ty) - 1.0, tw + 2.0, th + 2.0)
        if any(_rects_overlap(rect, prev) for prev in placed):
            continue
        placed.append(rect)

        # Leader line from sector center to callout box edge (clipped outside box, matching Baobab)
        cr.save()
        cr.set_source_rgba(*line_col)
        cr.set_line_width(1.1)
        cr.move_to(sx, sy)
        cr.line_to(tx + tw * 0.5, ty + th * 0.5)
        cr.stroke()
        cr.arc(sx, sy, 1.8, 0.0, _TAU)
        cr.fill()
        cr.restore()

        _rounded_rect(cr, math.floor(tx), math.floor(ty), tw, th, 4.0)
        cr.set_source_rgba(*tip_bg)
        cr.fill_preserve()
        cr.set_source_rgba(*tip_border)
        cr.set_line_width(1.0)
        cr.stroke()

        cr.set_source_rgb(*ink)
        cr.move_to(math.floor(tx) + pad_x - ext.x_bearing, math.floor(ty) + pad_y + ext.height - 1.0)
        cr.show_text(txt)
        drawn += 1
    return drawn


def render_sunburst(
    cr: cairo.Context,
    w: float,
    h: float,
    tree: Mapping[str, Any],
    *,
    zoom_path: Sequence[str] = (),
    hovered_path: Sequence[str] | None = None,
    show_subtips: bool = False,
    color_mode: str = "sets",
    max_depth: int = MAX_DEPTH,
    theme: Mapping[str, Any] | None = None,
    font_scale: float = 1.0,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Render the GNOME Baobab concentric Sunburst Map onto a Cairo context."""
    dark = _is_dark_theme(theme)
    bg = tuple(theme["bg"]) if (theme and "bg" in theme) else ((0.055, 0.063, 0.082) if dark else (0.97, 0.97, 0.98))
    ink = tuple(theme["ink"]) if (theme and "ink" in theme) else ((0.95, 0.96, 0.98) if dark else (0.11, 0.12, 0.15))
    muted = tuple(theme["muted"]) if (theme and "muted" in theme) else ((0.62, 0.66, 0.72) if dark else (0.42, 0.45, 0.50))
    hub_bg = (0.09, 0.10, 0.13) if dark else (1.0, 1.0, 1.0)
    border_col = (ink[0], ink[1], ink[2], 0.32)

    cr.save()
    cr.set_source_rgb(*bg)
    cr.rectangle(0, 0, w, h)
    cr.fill()

    arcs, hub = layout_sunburst_arcs(
        tree,
        zoom_path=zoom_path,
        w=w,
        h=h,
        color_mode=color_mode,
        max_depth=max_depth,
    )
    fs = _clamp(font_scale, 0.75, 1.8)

    # Top header breadcrumb + [Baobab | Status] pill
    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(10.5 * fs)
    cr.set_source_rgb(*ink)
    zpath = tuple(hub.get("zoom_path") or ())
    crumb = "Baobab Sunburst" if not zpath else " > ".join(("All",) + zpath)
    if len(crumb) > 42:
        crumb = crumb[:39] + "..."
    cr.move_to(10.0, 16.5)
    cr.show_text(crumb)

    pill = hub["mode_pill"]
    px, py, pw, ph = pill["x"], pill["y"], pill["w"], pill["h"]
    _rounded_rect(cr, px, py, pw, ph, 4.0)
    cr.set_source_rgba(ink[0], ink[1], ink[2], 0.10)
    cr.fill_preserve()
    cr.set_source_rgba(ink[0], ink[1], ink[2], 0.24)
    cr.set_line_width(1.0)
    cr.stroke()
    mode_lbl = "Color: Baobab" if hub["color_mode"] == "sets" else "Color: Status"
    cr.set_font_size(8.8 * fs)
    cr.set_source_rgb(*ink)
    ext = cr.text_extents(mode_lbl)
    cr.move_to(px + (pw - ext.width) * 0.5 - ext.x_bearing, py + (ph + ext.height) * 0.5 - 1.0)
    cr.show_text(mode_lbl)

    cx, cy = float(hub["cx"]), float(hub["cy"])
    r_hub, r_outer = float(hub["r_hub"]), float(hub["r_outer"])

    if not arcs:
        cr.set_source_rgba(muted[0], muted[1], muted[2], 0.25)
        cr.set_line_width(2.0)
        cr.arc(cx, cy, r_outer * 0.75, 0.0, _TAU)
        cr.stroke()
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(11.0 * fs)
        cr.set_source_rgb(*muted)
        msg = "Run a Model Audit to populate Sunburst Map"
        ext = cr.text_extents(msg)
        cr.move_to(cx - ext.width * 0.5, cy + ext.height * 0.5)
        cr.show_text(msg)
        cr.restore()
        return arcs, hub

    hov_tuple = tuple(hovered_path) if hovered_path else None
    hovered_arc: Mapping[str, Any] | None = None

    # Draw GNOME Baobab sectors (exact 1px bg seam + stained-glass highlight + continued outer arc)
    for arc in arcs:
        a0, a1 = float(arc["a0"]), float(arc["a1"])
        r0, r1 = float(arc["r0"]), float(arc["r1"])
        is_hov = hov_tuple is not None and tuple(arc["path"]) == hov_tuple
        if is_hov:
            hovered_arc = arc
        rgb = arc["rgb_highlighted"] if is_hov else arc["rgb"]

        cr.new_path()
        cr.arc(cx, cy, r0, a0, a1)
        cr.arc_negative(cx, cy, r1, a1, a0)
        cr.close_path()
        cr.set_source_rgb(*rgb)
        cr.fill_preserve()
        cr.set_source_rgb(*bg)
        cr.set_line_width(1.2)
        cr.stroke()

        if is_hov:
            cr.new_path()
            cr.arc(cx, cy, r1 + 1.4, a0, a1)
            cr.set_source_rgb(*ink)
            cr.set_line_width(2.0)
            cr.stroke()

        if arc.get("continued") and (a1 - a0) > 2.5 * EDGE_ANGLE:
            cr.new_path()
            cr.set_source_rgba(*border_col)
            cr.set_line_width(2.8)
            cr.arc(cx, cy, r1 + 4.0, a0 + EDGE_ANGLE, a1 - EDGE_ANGLE)
            cr.stroke()

        # Clean inline wedge label strictly inside ring boundaries (zero seam or hub collision)
        span = a1 - a0
        r_mid = 0.5 * (r0 + r1)
        ring_thick = r1 - r0
        arc_len = span * r_mid
        if span >= 0.30 and ring_thick >= 28.0 and arc_len >= 52.0:
            lbl = str(arc["label"])
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(8.4 * fs)
            max_px = min(arc_len * 0.80, ring_thick * 0.86)
            while len(lbl) > 3 and cr.text_extents(lbl).width > max_px:
                lbl = lbl[:-3] + ".."
            ext = cr.text_extents(lbl)
            if ext.width <= max_px:
                ang_mid = 0.5 * (a0 + a1)
                lx = cx + r_mid * math.cos(ang_mid)
                ly = cy + r_mid * math.sin(ang_mid)
                lum = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
                cr.set_source_rgb(0.05, 0.06, 0.08) if lum > 0.56 else cr.set_source_rgb(0.98, 0.99, 1.0)
                cr.move_to(lx - ext.width * 0.5 - ext.x_bearing, ly + ext.height * 0.5)
                cr.show_text(lbl)

    # Center hub disc (GNOME Baobab central ring + live readout)
    cr.new_path()
    cr.arc(cx, cy, max(4.0, r_hub - 1.0), 0.0, _TAU)
    cr.set_source_rgb(*hub_bg)
    cr.fill_preserve()
    cr.set_source_rgba(*border_col)
    cr.set_line_width(1.2)
    cr.stroke()

    if hovered_arc is not None:
        h_title = str(hovered_arc["label"])
        h_big = f"{hovered_arc['count']} ({hovered_arc['share'] * 100.0:.1f}%)"
        h_sub = " > ".join(hovered_arc["path"][:-1]) or ("Click to zoom" if hovered_arc["has_children"] else "Leaf set")
    else:
        h_title = str(hub["title"])
        h_big = f"{hub['total']:,}"
        n_sets = len(list(tree.get("children") or ()))
        h_sub = "Click hub to zoom out" if zpath else f"{n_sets} sets · scroll"

    max_hub_chars = max(8, int((r_hub * 1.7) // (5.8 * fs)))
    if len(h_title) > max_hub_chars:
        h_title = h_title[: max_hub_chars - 2] + ".."
    if len(h_sub) > max_hub_chars + 4:
        h_sub = h_sub[: max_hub_chars + 2] + ".."

    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(13.0 * fs)
    cr.set_source_rgb(*ink)
    eb = cr.text_extents(h_big)
    cr.move_to(cx - eb.width * 0.5 - eb.x_bearing, cy + 2.0)
    cr.show_text(h_big)

    cr.set_font_size(9.0 * fs)
    cr.set_source_rgb(*ink)
    et = cr.text_extents(h_title)
    cr.move_to(cx - et.width * 0.5 - et.x_bearing, cy - 13.0 * fs)
    cr.show_text(h_title)

    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(8.2 * fs)
    cr.set_source_rgb(*muted)
    es = cr.text_extents(h_sub)
    cr.move_to(cx - es.width * 0.5 - es.x_bearing, cy + 15.0 * fs)
    cr.show_text(h_sub)

    # GNOME Baobab floating child subtips when hovering a parent ring
    if show_subtips and hov_tuple is not None:
        _draw_baobab_subtips(cr, w, h, arcs, hub, hov_tuple, dark=dark, ink=ink, fs=fs)

    # Compact bottom legend
    leg_y = float(h) - 9.0
    leg_x = 10.0
    cr.set_font_size(8.4 * fs)
    if hub["color_mode"] == "sets":
        items = [(f"{nm[:18]} ({cnt})", rgb) for nm, cnt, rgb in hub["model_legend"]]
    else:
        items = [(lbl, rgb) for _k, (lbl, rgb) in _STATUS_META.items()]
    for lbl, rgb in items:
        ext = cr.text_extents(lbl)
        needed = 12.0 + ext.width + 12.0
        if leg_x + needed > float(w) - 6.0:
            break
        cr.set_source_rgb(*rgb)
        cr.arc(leg_x + 4.0, leg_y - 3.0, 3.6, 0.0, _TAU)
        cr.fill()
        cr.set_source_rgb(*muted)
        cr.move_to(leg_x + 11.0, leg_y)
        cr.show_text(lbl)
        leg_x += needed

    cr.restore()
    return arcs, hub


if Gtk is not None:

    class SunburstCanvas(Gtk.DrawingArea):
        """Interactive GNOME Baobab concentric Sunburst widget for GEM Workbench."""

        def __init__(
            self,
            on_select_scope: Callable[[str | None, str | None, str | None, int], Any] | None = None,
            on_context_menu: Callable[[Any, Any, Mapping[str, Any]], Any] | None = None,
        ) -> None:
            super().__init__()
            self.tree: dict[str, Any] = build_sunburst_tree(())
            self.zoom_path: tuple[str, ...] = ()
            self.hovered_path: tuple[str, ...] | None = None
            self.show_subtips: bool = False
            self._subtip_tid: int = 0
            self.color_mode: str = "sets"
            self.max_depth: int = MAX_DEPTH
            self.font_scale: float = 1.0
            self.theme: dict[str, Any] | None = None
            self.on_select_scope = on_select_scope
            self.on_context_menu = on_context_menu
            self._last_arcs: list[dict[str, Any]] = []
            self._last_hub: dict[str, Any] = {}
            self.set_size_request(220, 210)
            if Gdk is not None:
                self.add_events(
                    Gdk.EventMask.BUTTON_PRESS_MASK
                    | Gdk.EventMask.POINTER_MOTION_MASK
                    | Gdk.EventMask.LEAVE_NOTIFY_MASK
                    | Gdk.EventMask.SCROLL_MASK
                )
            self.connect("draw", self._on_draw)
            self.connect("motion-notify-event", self._on_motion)
            self.connect("leave-notify-event", self._on_leave)
            self.connect("button-press-event", self._on_button)
            self.connect("scroll-event", self._on_scroll)
            self.connect("destroy", self._on_destroy)

        def _clear_subtip_timer(self) -> None:
            if self._subtip_tid and GLib is not None:
                try:
                    GLib.source_remove(self._subtip_tid)
                except Exception:
                    pass
                self._subtip_tid = 0

        def _schedule_subtips(self) -> None:
            self._clear_subtip_timer()
            self.show_subtips = False
            if self.hovered_path is not None and GLib is not None:
                def _fire() -> bool:
                    self._subtip_tid = 0
                    self.show_subtips = True
                    self.queue_draw()
                    return False

                self._subtip_tid = GLib.timeout_add(350, _fire)

        def _on_destroy(self, *_a: Any) -> None:
            self._clear_subtip_timer()

        def set_tree(self, tree: Mapping[str, Any]) -> None:
            self.tree = dict(tree)
            if self.zoom_path:
                sub = _find_subtree(self.tree, self.zoom_path)
                if tuple(sub.get("path") or ()) != self.zoom_path:
                    self.zoom_path = ()
            self.queue_draw()

        def set_events(self, events: Sequence[Mapping[str, Any]]) -> None:
            self.set_tree(build_sunburst_tree(events))

        def set_color_mode(self, mode: str) -> None:
            self.color_mode = "status" if str(mode).lower() == "status" else "sets"
            self.queue_draw()

        def set_max_depth(self, depth: int) -> None:
            val = int(_clamp(depth, MIN_DEPTH, MAX_DEPTH))
            if val != self.max_depth:
                self.max_depth = val
                self.queue_draw()

        def reset_zoom(self) -> None:
            self.zoom_path = ()
            self.hovered_path = None
            self._clear_subtip_timer()
            self.show_subtips = False
            self.queue_draw()

        def zoom_out_one_ring(self) -> bool:
            """Zoom out one ring level (used by middle-click, hub click, and context menu)."""
            if not self.zoom_path:
                return False
            self.zoom_path = self.zoom_path[:-1]
            self.hovered_path = None
            self._clear_subtip_timer()
            self.show_subtips = False
            self.queue_draw()
            return True

        def set_font_scale(self, scale: float) -> None:
            self.font_scale = float(scale)
            self.queue_draw()

        def set_theme(self, theme: Mapping[str, Any] | None) -> None:
            self.theme = dict(theme) if theme else None
            self.queue_draw()

        def _on_draw(self, widget: Any, cr: cairo.Context) -> bool:
            w = max(1, int(widget.get_allocated_width()))
            h = max(1, int(widget.get_allocated_height()))
            theme_key = tuple(sorted((str(k), repr(v)) for k, v in (self.theme or {}).items()))
            cache_key = (
                w,
                h,
                id(self.tree),
                int(self.tree.get("count", 0)) if isinstance(self.tree, Mapping) else 0,
                self.zoom_path,
                self.hovered_path,
                bool(self.show_subtips),
                self.color_mode,
                int(self.max_depth),
                theme_key,
                round(float(self.font_scale), 3),
            )
            if getattr(self, "_mfdb_cache_key", None) != cache_key or getattr(self, "_mfdb_surface", None) is None:
                surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
                bcr = cairo.Context(surf)
                self._last_arcs, self._last_hub = render_sunburst(
                    bcr,
                    w,
                    h,
                    self.tree,
                    zoom_path=self.zoom_path,
                    hovered_path=self.hovered_path,
                    show_subtips=self.show_subtips,
                    color_mode=self.color_mode,
                    max_depth=self.max_depth,
                    theme=self.theme,
                    font_scale=self.font_scale,
                )
                surf.flush()
                self._mfdb_surface = surf
                self._mfdb_cache_key = cache_key
            cr.set_source_surface(self._mfdb_surface, 0.0, 0.0)
            cr.paint()
            return False

        def _on_motion(self, _widget: Any, event: Any) -> bool:
            hit = hit_test_sunburst(float(event.x), float(event.y), self._last_arcs, self._last_hub)
            new_hov = tuple(hit["arc"]["path"]) if hit.get("kind") == "arc" else None
            if new_hov != self.hovered_path:
                self.hovered_path = new_hov
                self._schedule_subtips()
                self.queue_draw()
            return False

        def _on_leave(self, _widget: Any, _event: Any) -> bool:
            self._clear_subtip_timer()
            if self.hovered_path is not None or self.show_subtips:
                self.hovered_path = None
                self.show_subtips = False
                self.queue_draw()
            return False

        def _on_scroll(self, _widget: Any, event: Any) -> bool:
            if Gdk is None:
                return False
            d = getattr(event, "direction", None)
            if d == Gdk.ScrollDirection.UP:
                self.set_max_depth(self.max_depth + 1)
                return True
            if d == Gdk.ScrollDirection.DOWN:
                self.set_max_depth(self.max_depth - 1)
                return True
            return False

        def _on_button(self, _widget: Any, event: Any) -> bool:
            btn = getattr(event, "button", 1)
            hit = hit_test_sunburst(float(event.x), float(event.y), self._last_arcs, self._last_hub)
            # Right-click invokes wedge-aware context menu when configured, else zooms out one ring
            if btn == 3:
                if self.on_context_menu is not None:
                    self.on_context_menu(self, event, hit)
                    return True
                self.zoom_out_one_ring()
                return True
            # Middle-click keeps instant 1-click zoom-out (matching GNOME Baobab)
            if btn == 2:
                self.zoom_out_one_ring()
                return True

            kind = hit.get("kind")
            if kind == "mode_toggle":
                self.color_mode = "status" if self.color_mode == "sets" else "sets"
                self.queue_draw()
                return True
            if kind == "hub":
                if self.zoom_path:
                    self.zoom_path = self.zoom_path[:-1]
                    self.hovered_path = None
                    self._clear_subtip_timer()
                    self.show_subtips = False
                    self.queue_draw()
                    if self.on_select_scope is not None:
                        m = self.zoom_path[0] if len(self.zoom_path) >= 1 else None
                        c = self.zoom_path[1] if len(self.zoom_path) >= 2 else None
                        self.on_select_scope(m, c, None, 0)
                return True
            if kind == "arc":
                arc = hit["arc"]
                if arc.get("has_children"):
                    self.zoom_path = tuple(arc["path"])
                    self.hovered_path = None
                    self._clear_subtip_timer()
                    self.show_subtips = False
                    self.queue_draw()
                if self.on_select_scope is not None:
                    self.on_select_scope(
                        arc.get("model"),
                        arc.get("category"),
                        arc.get("outcome_key") if int(arc.get("depth", 0)) >= 3 else None,
                        int(arc.get("latest_seq", 0) or 0),
                    )
                return True
            return False
