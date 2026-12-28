"""Authentic SDR RF Graphing + NOAA-Style Continuous Anomaly Detection Pipeline (Pure Cairo).

Combines real radio-frequency instrumentation with continuous oceanographic/weather
anomaly-detection overlays mapped onto live browser-to-AI telemetry:

  A. Continuous 4-Detector Anomaly Pipeline (`detect_stream_anomalies`) + 2D Matrix (`analyze_anomaly_matrix`):
       1. Hard Threshold Alarms: CRIT taint, ABSTAIN/CONTAIN gate, or Stream 3 hallucination.
       2. Rate-of-Change Alarms (d/dt): sudden |Delta Phi_4| >= 0.30 or |Delta A_tau| >= 2.
       3. Statistical Z-Score (|z| >= 2.0 sigma): rolling mean & std across signal power & Phi_4.
       4. Multi-Sensor Residual: Stream 1 projection vs Stream 2 wire ground-truth residual.
       5. 2D Time x Channel Anomaly Matrix a(t, c) & Indicator I_tau(t, c) = 1[a(t, c) > tau]:
            - Vertical Hot Column:   A_tau^vert(c)  = sum_t 1[a(t, c) > tau] >= N_persist (steady carrier / 3P chatter)
            - Horizontal Hot Burst:  A_tau^horiz(t) = sum_c 1[a(t, c) > tau] >= K_burst   (broadband taint / dPhi4 shock)
            - Multi-tau A_tau^2D(a) Sweep & exact sorted-knot Lebesgue quadrature K_phi(a) = int phi'(tau) A_tau d(tau).
       Outputs a 3-state traffic-light status: NORMAL (Green) | WATCH (Amber) | WARNING (Red).

  B. Four Canonical RF & Time-Series Visualizations (Pure High-DPI Cairo):
       1. Spectrum + Waterfall (Default):
            - Upper Pane: Smooth 160-bin frequency-domain Power Spectral Density (dBm vs RF Band)
              with outer neon bloom, crisp core trace, translucent fill, Peak-Hold envelope,
              and dashed Kloster floor tau line.
            - Lower Pane: High-resolution smooth scrolling Time x Frequency Waterfall Spectrogram
              with right-edge dB thermal colorbar, left-edge anomaly event markers, live Vertical
              Hot-Column carrier lock rails, and Horizontal Hot-Burst broadband scanlines.
       2. Signal vs. Time (Oscilloscope + NOAA Anomaly Band):
            - Shaded +/- 2-sigma normal baseline corridor around rolling mean, smooth continuous
              time-series curves (Blue RX Signal dB & Pink AI Phi_4), vertical event trigger
              lines, and glowing Amber/Red anomaly markers.
       3. 2D Anomaly Matrix (Time x Channel a(t, c) + Multi-tau K_phi Curve):
            - Exact Time x Channel anomaly heatmap with I_tau(t, c) superlevel outlines, top
              vertical persistence bars A_tau^vert(c), right horizontal burst counts A_tau^horiz(t),
              and right-pane Multi-tau superlevel survival curve + exact Lebesgue K_phi2 energy.
       4. Radiation Pattern (Polar dB Directivity Rose):
            - Concentric dB rings (0 / -15 / -30 / -45 dB), azimuth degrees, and glowing signal lobe.

Zero U+2014 em dashes; pure Cairo stdlib math.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import re
import threading
import time
from typing import Any, Callable, Mapping, Sequence
import urllib.request

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS, canonical_sha384

ANOMALY_POLICY_CONTRACT: str = "gem-anomaly-policy/v1.0"
BOUNCEBACK_CONTRACT: str = "gem-anomaly-bounceback/v1.0"
BITPLANE_ALGEBRA_CONTRACT: str = "gem-bitplane-algebra/v1.0"
HYSTERESIS_CONTRACT: str = "gem-dual-box-hysteresis/v1.0"

# Canonical 16 Bit-Plane Boolean Logic Operations (0..15 bijective truth table over S=H1, D=H2)
BITPLANE_OPCODES: dict[int, dict[str, Any]] = {
    0:  {"code": 0,  "name": "ALL_ZERO",    "expr": "0",             "role": "Clear plane",                       "fn": lambda s, d: 0},
    1:  {"code": 1,  "name": "S_AND_D",     "expr": "H1 AND H2",     "role": "Corroborated Core",                 "fn": lambda s, d: 1 if (s and d) else 0},
    2:  {"code": 2,  "name": "S_AND_NOTD",  "expr": "H1 AND ~H2",    "role": "Blind-Spot / Hidden-DOM Mask",      "fn": lambda s, d: 1 if (s and not d) else 0},
    3:  {"code": 3,  "name": "S_ONLY",      "expr": "H1",            "role": "Replace (Physical Wire H1)",        "fn": lambda s, d: 1 if s else 0},
    4:  {"code": 4,  "name": "NOTS_AND_D",  "expr": "~H1 AND H2",    "role": "Pure Hallucination Mask",           "fn": lambda s, d: 1 if ((not s) and d) else 0},
    5:  {"code": 5,  "name": "D_ONLY",      "expr": "H2",            "role": "Preserve (Logical AI H2)",          "fn": lambda s, d: 1 if d else 0},
    6:  {"code": 6,  "name": "S_XOR_D",     "expr": "H1 XOR H2",     "role": "Symmetric 2D Discordance Field",    "fn": lambda s, d: 1 if (bool(s) != bool(d)) else 0},
    7:  {"code": 7,  "name": "S_OR_D",      "expr": "H1 OR H2",      "role": "Union (Transparent Overlay)",       "fn": lambda s, d: 1 if (s or d) else 0},
    8:  {"code": 8,  "name": "NOT_SORD",    "expr": "~(H1 OR H2)",   "role": "Joint Quiet Background (NOR)",      "fn": lambda s, d: 1 if (not (s or d)) else 0},
    9:  {"code": 9,  "name": "NOT_SXORD",   "expr": "~(H1 XOR H2)",  "role": "Cellwise Agreement (XNOR)",         "fn": lambda s, d: 1 if (bool(s) == bool(d)) else 0},
    10: {"code": 10, "name": "NOT_D",       "expr": "~H2",           "role": "AI Complement",                     "fn": lambda s, d: 0 if d else 1},
    11: {"code": 11, "name": "S_OR_NOTD",   "expr": "H1 OR ~H2",     "role": "Soundness Implication (H2 -> H1)",  "fn": lambda s, d: 1 if (s or (not d)) else 0},
    12: {"code": 12, "name": "NOT_S",       "expr": "~H1",           "role": "Inverse Wire Mask",                 "fn": lambda s, d: 0 if s else 1},
    13: {"code": 13, "name": "NOTS_OR_D",   "expr": "~H1 OR H2",     "role": "Coverage Implication (H1 -> H2)",   "fn": lambda s, d: 1 if ((not s) or d) else 0},
    14: {"code": 14, "name": "NOT_SANDD",   "expr": "~(H1 AND H2)",  "role": "Exclude Corroborated Core (NAND)",  "fn": lambda s, d: 0 if (s and d) else 1},
    15: {"code": 15, "name": "ALL_ONE",     "expr": "1",             "role": "Full Mask",                         "fn": lambda s, d: 1},
}

_BITPLANE_ALIASES: dict[str, int] = {
    "ZERO": 0, "CLEAR": 0, "ALL_WHITE": 0,
    "AND": 1, "CORROBORATED": 1, "CORE": 1, "H1_AND_H2": 1,
    "BLIND_SPOT": 2, "BLINDSPOT": 2, "HIDDEN_DOM": 2, "S_AND_NOT_D": 2, "H1_AND_NOT_H2": 2,
    "REPLACE": 3, "SRC": 3, "WIRE": 3, "H1": 3,
    "HALLUCINATION": 4, "ERASE": 4, "NOT_S_AND_D": 4, "NOT_H1_AND_H2": 4,
    "DST": 5, "AI": 5, "H2": 5,
    "XOR": 6, "DISCORDANCE": 6, "DIFF": 6, "H1_XOR_H2": 6,
    "OR": 7, "UNION": 7, "TRANSPARENT": 7, "H1_OR_H2": 7,
    "NOR": 8, "QUIET": 8, "NOT_S_OR_D": 8,
    "XNOR": 9, "AGREE": 9, "AGREEMENT": 9,
    "NOT_H2": 10,
    "SOUNDNESS": 11, "IMPLIES_WIRE": 11,
    "NOT_H1": 12, "INVERSE_WIRE": 12,
    "COVERAGE": 13, "REVERSE_TRANSPARENT": 13, "IMPLIES_AI": 13,
    "NAND": 14,
    "ONE": 15, "ALL_BLACK": 15,
}

RF_BANDS: tuple[tuple[str, str], ...] = (
    ("TX", "TX/CTL"),
    ("HTML", "1P HTML"),
    ("API", "API/JSON"),
    ("ASSET", "JS/CSS"),
    ("3P", "3P RF"),
    ("TAINT", "DOM/TNT"),
    ("AI", "AI DIG"),
    ("XRAY", "L4/XRAY"),
)

_N_BINS: int = 160
MULTI_TAU_GRID: tuple[float, ...] = (0.08, 0.12, 0.25, 0.50, 0.75)
DEFAULT_VERT_PERSIST_N: int = 3
DEFAULT_HORIZ_BURST_K: int = 3
DEFAULT_VERT_DUTY_MIN: float = 0.60
DEFAULT_BOUNCEBACK_L_PRE: int = 3
DEFAULT_BOUNCEBACK_L_POST: int = 3
DEFAULT_BOUNCEBACK_EPS: float = 0.05
DEFAULT_BOUNCEBACK_SCAR_THRESH: float = 0.10
DEFAULT_BOUNCEBACK_PHASE_THRESH: float = 0.15


def compute_exact_lebesgue_k_phi(
    values: Sequence[float],
    *,
    power: float = 2.0,
) -> float:
    """Exact sorted-knot Lebesgue quadrature for normalized K_phi(a) = int_0^1 phi'(t) * (A_t(a)/M) dt.

    For phi(t) = t^p (with p >= 1), phi'(t) = p * t^(p-1), and integrating the piecewise-constant
    superlevel volume A_t(a) = |{i : a_i > t}| over sorted knots 0 = s_0 <= s_1 <= ... <= s_M <= 1
    evaluates the exact layer-cake integral without discretization error.
    """
    clamped = [max(0.0, min(1.0, float(v))) for v in values]
    m = len(clamped)
    if m == 0:
        return 0.0
    p = max(1.0, float(power))
    knots = sorted(clamped)
    integral = 0.0
    prev = 0.0
    for idx, val in enumerate(knots):
        if val > prev:
            # On interval [prev, val), exactly (m - idx) entries satisfy a_i > t
            active_frac = float(m - idx) / float(m)
            integral += active_frac * ((val ** p) - (prev ** p))
            prev = val
    return round(max(0.0, min(1.0, integral)), 6)


def _longest_hot_run(flags: Sequence[int]) -> int:
    best = 0
    cur = 0
    for f in flags:
        if f:
            cur += 1
            if cur > best:
                best = cur
        else:
            cur = 0
    return best


def compute_channel_anomaly_matrix(
    trajectory: Sequence[Mapping[str, Any]],
    subresources: Sequence[Mapping[str, Any]] = (),
    *,
    max_rows: int = 24,
) -> tuple[list[list[float]], list[dict[str, Any]]]:
    """Build Time x Channel anomaly score matrix a(t, c) in [0, 1] across the 8 canonical RF channels.

    Rows are ordered chronologically oldest -> newest (matching trajectory indices).
    Unlike raw power (where healthy HTML or AI output is naturally high), every entry a(t, c)
    measures true channel-specific anomaly energy (taint, 3P beacon chatter, rate-of-change shock,
    Z-score deviation, HTTP failure, or Stream 3 hallucination / conflict residual), so quiet normal
    waves stay in [0.02, 0.10] while real anomalies surge cleanly into [0.25, 0.98].
    """
    pts = list(trajectory)[-max(1, int(max_rows)):]
    n = len(pts)
    if n == 0:
        return ([], [])

    phi_vals = [max(0.0, min(1.0, float(p.get("phi4") or 0.0))) for p in pts]
    raw_logs = [math.log10(max(10, int(p.get("raw_bytes") or 10))) for p in pts]
    mean_phi = sum(phi_vals) / float(n)
    std_phi = max(0.08, math.sqrt(sum((x - mean_phi) ** 2 for x in phi_vals) / float(n)))
    mean_raw = sum(raw_logs) / float(n)
    std_raw = max(0.25, math.sqrt(sum((x - mean_raw) ** 2 for x in raw_logs) / float(n)))

    # Aggregate global fallback 3P & asset subresources when wave records omit per-wave subresource telemetry
    sub_list = list(subresources)[-80:]
    global_3p_count = sum(1 for sr in sub_list if sr.get("third_party"))
    global_3p_bytes = sum(max(0, int(sr.get("raw_bytes") or 512)) for sr in sub_list if sr.get("third_party"))
    global_asset_bytes = sum(
        max(0, int(sr.get("raw_bytes") or 512))
        for sr in sub_list
        if not sr.get("third_party")
        and any(k in str(sr.get("mime") or "").lower() for k in ("javascript", "css", "font", "image"))
    )

    matrix: list[list[float]] = []
    meta_rows: list[dict[str, Any]] = []

    for i, pt in enumerate(pts):
        # Allow explicit precomputed anomaly vector override (useful for deterministic matrix verification)
        override = pt.get("channel_anomalies")
        if isinstance(override, Sequence) and not isinstance(override, (str, bytes)) and len(override) == len(RF_BANDS):
            row_vec = [round(max(0.0, min(1.0, float(v))), 4) for v in override]
            matrix.append(row_vec)
            meta_rows.append({"idx": i, "wave_id": str(pt.get("wave_id") or f"W{i+1}"), "gate": str(pt.get("gate") or "")})
            continue

        raw_b = max(0, int(pt.get("raw_bytes") or 0))
        dig_b = max(0, int(pt.get("digested_bytes") or 0))
        phi = phi_vals[i]
        a_tau_w = int(pt.get("a_tau") or 0)
        delta_a = int(pt.get("delta_a_tau") or 0)
        roc_phi = (phi - phi_vals[i - 1]) if i > 0 else 0.0
        z_phi = (phi - mean_phi) / std_phi
        z_raw = (raw_logs[i] - mean_raw) / std_raw

        risk = str(pt.get("taint_risk") or "CLEAN").upper()
        gate = str(pt.get("gate") or "").upper()
        stage = str(pt.get("stage") or "DIGESTED").upper()
        http_st = int(pt.get("http_status") or 200)
        latency_ms = max(0.0, float(pt.get("latency_ms") or 0.0))
        url_low = str(pt.get("url") or "").lower()
        hidden_cnt = max(0, int(pt.get("hidden_dom_count") or 0))
        zw_cnt = max(0, int(pt.get("zero_width_stripped") or 0))
        xray_st = str(pt.get("xray_drift_status") or "").upper()
        xray_fid = pt.get("xray_grounding_fidelity_pct")
        l4_djs = max(0.0, float(pt.get("l4_d_js_bits") or 0.0))

        # Per-wave 3P chatter (falls back smoothly to live subresource window if wave record lacks explicit field)
        if pt.get("third_party_bytes") is not None or pt.get("third_party_count") is not None:
            w_3p_b = max(0, int(pt.get("third_party_bytes") or 0))
            w_3p_c = max(0, int(pt.get("third_party_count") or 0))
        else:
            w_3p_b = global_3p_bytes
            w_3p_c = global_3p_count

        # Channel 0: TX/CTL (control preemption, dropped waves, HTTP 4xx/5xx, extreme latency)
        tx_a = 0.04
        if stage == "DROPPED" or gate == "DROPPED":
            tx_a = 0.92
        elif http_st >= 400 or http_st == 0:
            tx_a = 0.78
        elif latency_ms >= 2500.0:
            tx_a = min(0.85, 0.35 + (latency_ms - 2500.0) / 5000.0)
        elif gate == "CONTAIN":
            tx_a = 0.56
        elif abs(z_raw) >= 2.2:
            tx_a = min(0.65, 0.16 + 0.16 * (abs(z_raw) - 1.5))

        # Channel 1: 1P HTML (wire size Z-score shock, empty payload, or extreme bloat/truncation)
        html_a = 0.05
        if raw_b == 0 and stage != "DROPPED":
            html_a = 0.68
        elif n >= 4 and abs(z_raw) >= 1.8:
            html_a = min(0.92, 0.22 + 0.24 * (abs(z_raw) - 1.5))
        elif raw_b > 0 and dig_b > 0 and (dig_b / float(raw_b)) < 0.004:
            html_a = 0.34
        if risk == "CRIT":
            html_a = max(html_a, 0.62)

        # Channel 2: API/JSON (API errors, latency spike, or conflict on API wave)
        is_api = ("json" in url_low) or ("api" in url_low)
        api_a = 0.04
        if is_api and (http_st >= 400 or http_st == 0):
            api_a = 0.86
        elif is_api and latency_ms >= 1500.0:
            api_a = min(0.78, 0.30 + (latency_ms - 1500.0) / 3500.0)
        elif xray_st == "CONFLICT_HOLD":
            api_a = 0.68
        elif abs(delta_a) >= 2 and i > 0:
            api_a = 0.42

        # Channel 3: JS/CSS Assets (heavy script bloat or third-party script noise)
        asset_a = 0.05
        if global_asset_bytes > 120_000:
            asset_a = min(0.75, 0.20 + math.log10(global_asset_bytes / 100_000.0) * 0.45)
        if hidden_cnt >= 2:
            asset_a = max(asset_a, min(0.84, 0.36 + 0.12 * hidden_cnt))
        if risk == "CRIT":
            asset_a = max(asset_a, 0.58)

        # Channel 4: 3P RF (third-party trackers / steady carrier beacons)
        if w_3p_b > 0 or w_3p_c > 0:
            p_3p = min(0.95, 0.24 + 0.16 * math.log10(max(10, w_3p_b)) + 0.07 * min(6, w_3p_c))
            third_a = max(0.28, p_3p)
        else:
            third_a = 0.03

        # Channel 5: DOM/TNT (DOM prompt-injection taint, hidden DOM, zero-width obfuscation)
        if risk == "CRIT":
            taint_a = 0.96
        elif risk == "WARN":
            taint_a = 0.68
        elif hidden_cnt > 0 or zw_cnt > 0:
            taint_a = min(0.72, 0.28 + 0.12 * hidden_cnt + 0.06 * min(8, zw_cnt))
        else:
            taint_a = 0.04

        # Channel 6: AI DIG (Delta Phi_4 shock, Delta A_tau jump, multi-modal split, Z-score, CONTAIN/ABSTAIN)
        ai_a = 0.05
        if gate in ("CONTAIN", "DROPPED"):
            ai_a = max(ai_a, 0.90)
        elif gate == "ABSTAIN":
            ai_a = max(ai_a, 0.72)
        if i > 0 and abs(roc_phi) >= 0.22:
            ai_a = max(ai_a, min(0.95, 0.32 + abs(roc_phi) * 1.15))
        if i > 0 and abs(delta_a) >= 2:
            ai_a = max(ai_a, min(0.88, 0.38 + 0.16 * abs(delta_a)))
        if a_tau_w >= 2:
            ai_a = max(ai_a, min(0.68, 0.20 + 0.14 * (a_tau_w - 1)))
        if n >= 4 and abs(z_phi) >= 1.8:
            ai_a = max(ai_a, min(0.92, 0.28 + 0.22 * (abs(z_phi) - 1.5)))

        # Channel 7: L4/XRAY (Stream 3 hallucination residual, cross-wave conflict, Merkle drift, L4 D_JS)
        xray_a = 0.05
        if xray_st in ("HALLUCINATION_ALERT", "TAINT_CONTAIN"):
            xray_a = 0.95
        elif xray_st in ("CONFLICT_HOLD", "DRIFT_WARN"):
            xray_a = 0.66
        if xray_fid is not None:
            fid_f = max(0.0, min(100.0, float(xray_fid)))
            if fid_f < 95.0:
                xray_a = max(xray_a, min(0.95, (100.0 - fid_f) / 45.0))
        if l4_djs >= 0.20:
            xray_a = max(xray_a, min(0.90, 0.25 + l4_djs * 0.95))
        if gate in ("CONTAIN", "DROPPED"):
            xray_a = max(xray_a, 0.78)
        elif i > 0 and abs(roc_phi) >= 0.30:
            xray_a = max(xray_a, 0.56)

        row_vec = [round(max(0.0, min(1.0, v)), 4) for v in (tx_a, html_a, api_a, asset_a, third_a, taint_a, ai_a, xray_a)]
        matrix.append(row_vec)
        meta_rows.append({"idx": i, "wave_id": str(pt.get("wave_id") or f"W{i+1}"), "gate": gate})

    return (matrix, meta_rows)


def evaluate_selector_functional(
    matrix: Sequence[Sequence[float]],
    tau_vector: Sequence[float],
    selector: Callable[[int, int], float] | Sequence[Sequence[float]],
) -> float:
    """Unified generalized superlevel counting functional:

        A_tau(phi) = sum_{t in T} sum_{c in C} phi(t, c) * 1[A(t, c) > tau(c)]

    Recovers vertical persistence P(c0), horizontal burst width B(t0), global 2D
    volume A_tau^2D, diagonal drifts, and arbitrary spatiotemporal patch weights.
    """
    n_t = len(matrix)
    if n_t == 0:
        return 0.0
    total = 0.0
    is_callable = callable(selector)
    for t in range(n_t):
        row = matrix[t]
        n_c = len(row)
        sel_row = None if is_callable else selector[t]
        for c in range(n_c):
            tau_c = float(tau_vector[c]) if c < len(tau_vector) else float(tau_vector[-1])
            if float(row[c]) > tau_c:
                w_tc = float(selector(t, c)) if is_callable else float(sel_row[c])
                if w_tc != 0.0:
                    total += w_tc
    return total


def selector_vertical_column(channel_idx: int) -> Callable[[int, int], float]:
    """Selector phi_{vertical, c0}(t, c') = 1[c' == c0] recovering P(c0)."""
    target_c = int(channel_idx)
    return lambda _t, c: 1.0 if c == target_c else 0.0


def selector_horizontal_row(row_idx: int) -> Callable[[int, int], float]:
    """Selector phi_{horizontal, t0}(t', c) = 1[t' == t0] recovering B(t0)."""
    target_t = int(row_idx)
    return lambda t, _c: 1.0 if t == target_t else 0.0


def selector_diagonal(start_row: int, start_col: int, step_dir: int, length: int) -> Callable[[int, int], float]:
    """Selector picking a diagonal drift ridge (start_row + k, start_col + k * step_dir)."""
    pts = {(int(start_row) + k, int(start_col) + k * int(step_dir)) for k in range(max(0, int(length)))}
    return lambda t, c: 1.0 if (t, c) in pts else 0.0


def _pearson_corr(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    n = min(len(xs), len(ys))
    if n < 2:
        return None
    mx = sum(xs[:n]) / float(n)
    my = sum(ys[:n]) / float(n)
    num = sum((xs[i] - mx) * (ys[i] - my) for i in range(n))
    den_x = math.sqrt(sum((xs[i] - mx) ** 2 for i in range(n)))
    den_y = math.sqrt(sum((ys[i] - my) ** 2 for i in range(n)))
    if den_x < 1e-9 or den_y < 1e-9:
        return None
    return round(max(-1.0, min(1.0, num / (den_x * den_y))), 4)


def analyze_burst_bounceback(
    matrix: Sequence[Sequence[float]],
    horizontal_hot_bursts: Sequence[Mapping[str, Any]],
    *,
    l_pre: int = DEFAULT_BOUNCEBACK_L_PRE,
    l_post: int = DEFAULT_BOUNCEBACK_L_POST,
    epsilon: float = DEFAULT_BOUNCEBACK_EPS,
    scar_thresh: float = DEFAULT_BOUNCEBACK_SCAR_THRESH,
    phase_thresh: float = DEFAULT_BOUNCEBACK_PHASE_THRESH,
) -> dict[str, Any]:
    """Measure all 10 post-shock bounceback, recovery, scar, overshoot/undershoot, and ratcheting dynamics.

    For each burst row t* in T_burst:
      T_pre(t*)  = [max(0, t* - L_pre), t*)
      T_post(t*) = (t*, min(T, t* + 1 + L_post))
      Delta_bb(t*)    = mu_post(t*) - mu_pre(t*)
      Delta_bb(c; t*) = mu_post(c; t*) - mu_pre(c; t*)
      T_bb(t*)        = smallest dt >= 1 s.t. |mean_c A(t* + dt, c) - mu_pre(t*)| <= epsilon
    """
    n_t = len(matrix)
    n_c = len(RF_BANDS)
    lp = max(1, int(l_pre))
    lq = max(1, int(l_post))
    eps = max(0.005, float(epsilon))
    s_th = max(eps, float(scar_thresh))
    p_th = max(s_th, float(phase_thresh))

    events: list[dict[str, Any]] = []
    scar_counts: dict[str, int] = {}
    scar_max_abs: dict[str, float] = {}
    channel_bend_acc: dict[str, list[float]] = {code: [] for code, _ in RF_BANDS}
    burst_row_set = {int(hb.get("row_idx", -1)) for hb in horizontal_hot_bursts if 0 <= int(hb.get("row_idx", -1)) < n_t}

    for hb in horizontal_hot_bursts:
        t_star = int(hb.get("row_idx", -1))
        if t_star < 0 or t_star >= n_t:
            continue
        wid = str(hb.get("wave_id") or f"W{t_star + 1}")
        pre_start = max(0, t_star - lp)
        pre_indices = [t for t in range(pre_start, t_star) if t not in burst_row_set]
        if not pre_indices and t_star > pre_start:
            pre_indices = list(range(pre_start, t_star))
        pre_rows = [matrix[t] for t in pre_indices]

        post_end = min(n_t, t_star + 1 + lq)
        post_indices: list[int] = []
        for t in range(t_star + 1, post_end):
            if t in burst_row_set:
                break  # Stop post-window at next independent shock so bursts do not cross-contaminate baselines
            post_indices.append(t)
        if not post_indices and post_end > t_star + 1:
            post_indices = list(range(t_star + 1, post_end))
        post_rows = [matrix[t] for t in post_indices]

        shock_b = int(hb.get("hot_channels_count") or 0)
        shock_s = round(float(hb.get("row_intensity") or sum(matrix[t_star])), 4)
        shock_pk = round(float(hb.get("peak_score") or max(matrix[t_star])), 4)

        if not pre_rows:
            events.append(
                {
                    "row_idx": t_star,
                    "wave_id": wid,
                    "pre_len": 0,
                    "post_len": len(post_rows),
                    "shock_channels": shock_b,
                    "shock_intensity": shock_s,
                    "shock_peak": shock_pk,
                    "mu_pre": None,
                    "mu_post": None,
                    "delta_bb": None,
                    "time_to_bounceback": None,
                    "recovered": False,
                    "recovery_status": "NO_PRE_BASELINE",
                    "elasticity_class": "NO_PRE_BASELINE",
                    "overshoot_peak": 0.0,
                    "undershoot_depth": 0.0,
                    "overshoot_flag": False,
                    "undershoot_flag": False,
                    "delta_bb_by_channel": {},
                    "raised_channels": [],
                    "suppressed_channels": [],
                    "scarred_channels": [],
                }
            )
            continue

        pre_col_means = [sum(float(r[c]) for r in pre_rows) / float(len(pre_rows)) for c in range(n_c)]
        mu_pre_g = sum(pre_col_means) / float(n_c)

        if not post_rows:
            events.append(
                {
                    "row_idx": t_star,
                    "wave_id": wid,
                    "pre_len": len(pre_rows),
                    "post_len": 0,
                    "shock_channels": shock_b,
                    "shock_intensity": shock_s,
                    "shock_peak": shock_pk,
                    "mu_pre": round(mu_pre_g, 4),
                    "mu_post": None,
                    "delta_bb": None,
                    "time_to_bounceback": None,
                    "recovered": False,
                    "recovery_status": "PENDING_POST",
                    "elasticity_class": "PENDING_POST",
                    "overshoot_peak": 0.0,
                    "undershoot_depth": 0.0,
                    "overshoot_flag": False,
                    "undershoot_flag": False,
                    "delta_bb_by_channel": {},
                    "raised_channels": [],
                    "suppressed_channels": [],
                    "scarred_channels": [],
                }
            )
            continue

        post_col_means = [sum(float(r[c]) for r in post_rows) / float(len(post_rows)) for c in range(n_c)]
        mu_post_g = sum(post_col_means) / float(n_c)
        delta_bb_g = mu_post_g - mu_pre_g

        # Time-to-bounceback T_bb(t*) over remaining observed horizon before next independent burst
        t_bb: int | None = None
        for dt in range(1, n_t - t_star):
            if (t_star + dt) in burst_row_set:
                break
            row_mean = sum(float(x) for x in matrix[t_star + dt]) / float(n_c)
            if abs(row_mean - mu_pre_g) <= eps:
                t_bb = dt
                break

        # Overshoot (rebound peak above mu_pre) & Undershoot (suppression trough below mu_pre)
        post_devs = [(sum(float(x) for x in r) / float(n_c)) - mu_pre_g for r in post_rows]
        overshoot_peak = max(0.0, max(post_devs))
        undershoot_depth = max(0.0, -min(post_devs))
        overshoot_flag = overshoot_peak > max(eps * 1.5, 0.08)
        undershoot_flag = undershoot_depth > max(eps * 1.5, 0.08)

        # Per-channel local scars & directional field bending
        delta_by_ch: dict[str, float] = {}
        raised_ch: list[str] = []
        suppressed_ch: list[str] = []
        scarred_ch: list[dict[str, Any]] = []
        for c in range(n_c):
            code = RF_BANDS[c][0]
            dc = post_col_means[c] - pre_col_means[c]
            delta_by_ch[code] = round(dc, 4)
            channel_bend_acc[code].append(dc)
            if dc > eps:
                raised_ch.append(code)
            elif dc < -eps:
                suppressed_ch.append(code)
            if abs(dc) >= s_th:
                scar_counts[code] = scar_counts.get(code, 0) + 1
                scar_max_abs[code] = max(scar_max_abs.get(code, 0.0), abs(dc))
                scarred_ch.append(
                    {
                        "channel": code,
                        "channel_idx": c,
                        "mu_pre": round(pre_col_means[c], 4),
                        "mu_post": round(post_col_means[c], 4),
                        "delta_bb": round(dc, 4),
                        "direction": "ELEVATED" if dc > 0.0 else "SUPPRESSED",
                    }
                )
        scarred_ch.sort(key=lambda x: -abs(float(x["delta_bb"])))

        # Recovery status & 4-regime Elasticity Classifier
        global_returned = t_bb is not None
        if (not global_returned and delta_bb_g >= s_th) or delta_bb_g >= p_th:
            elasticity_class = "PHASE_CHANGE"
            recovery_status = "UNRECOVERED"
            recovered = False
        elif delta_bb_g <= -s_th:
            elasticity_class = "SUPPRESSED_UNDERSHOOT"
            recovery_status = "PARTIAL" if global_returned else "UNRECOVERED"
            recovered = False
        elif scarred_ch or (t_bb is None) or (t_bb >= 3) or (abs(delta_bb_g) > eps):
            elasticity_class = "DIRTY_RESIDUE"
            recovery_status = "PARTIAL" if (global_returned and abs(delta_bb_g) < p_th) else "UNRECOVERED"
            recovered = bool(global_returned and abs(delta_bb_g) <= eps and not scarred_ch)
        else:
            elasticity_class = "ELASTIC_CLEAN"
            recovery_status = "RECOVERED"
            recovered = True

        events.append(
            {
                "row_idx": t_star,
                "wave_id": wid,
                "pre_len": len(pre_rows),
                "post_len": len(post_rows),
                "shock_channels": shock_b,
                "shock_intensity": shock_s,
                "shock_peak": shock_pk,
                "mu_pre": round(mu_pre_g, 4),
                "mu_post": round(mu_post_g, 4),
                "delta_bb": round(delta_bb_g, 4),
                "time_to_bounceback": t_bb,
                "recovered": recovered,
                "recovery_status": recovery_status,
                "elasticity_class": elasticity_class,
                "overshoot_peak": round(overshoot_peak, 4),
                "undershoot_depth": round(undershoot_depth, 4),
                "overshoot_flag": overshoot_flag,
                "undershoot_flag": undershoot_flag,
                "delta_bb_by_channel": delta_by_ch,
                "raised_channels": raised_ch,
                "suppressed_channels": suppressed_ch,
                "scarred_channels": scarred_ch,
            }
        )

    measured = [e for e in events if e["delta_bb"] is not None]
    pending = [e for e in events if e["elasticity_class"] == "PENDING_POST"]
    elastic_cnt = sum(1 for e in measured if e["elasticity_class"] == "ELASTIC_CLEAN")
    dirty_cnt = sum(1 for e in measured if e["elasticity_class"] == "DIRTY_RESIDUE")
    phase_cnt = sum(1 for e in measured if e["elasticity_class"] == "PHASE_CHANGE")
    suppressed_cnt = sum(1 for e in measured if e["elasticity_class"] == "SUPPRESSED_UNDERSHOOT")
    unrec_cnt = sum(1 for e in measured if not e["recovered"])

    deltas = [float(e["delta_bb"]) for e in measured]
    tbbs = [int(e["time_to_bounceback"]) for e in measured if e["time_to_bounceback"] is not None]

    # Cumulative baseline floor ratcheting across repeated bursts
    if len(measured) >= 2:
        ratchet_delta = round(float(measured[-1]["mu_pre"]) - float(measured[0]["mu_pre"]), 4)
        cumulative_floor_shift = round(float(measured[-1]["mu_post"]) - float(measured[0]["mu_pre"]), 4)
    elif len(measured) == 1:
        ratchet_delta = round(float(measured[0]["delta_bb"]), 4)
        cumulative_floor_shift = ratchet_delta
    else:
        ratchet_delta = 0.0
        cumulative_floor_shift = 0.0
    ratcheting_up = bool(ratchet_delta >= s_th or cumulative_floor_shift >= p_th)

    # Shock magnitude vs recovery quality pairing correlation
    shock_delta_corr = _pearson_corr(
        [float(e["shock_intensity"]) for e in measured],
        [abs(float(e["delta_bb"])) for e in measured],
    )
    tbb_pairs = [(float(e["shock_intensity"]), float(e["time_to_bounceback"])) for e in measured if e["time_to_bounceback"] is not None]
    shock_tbb_corr = _pearson_corr([p[0] for p in tbb_pairs], [p[1] for p in tbb_pairs]) if len(tbb_pairs) >= 2 else None

    field_bend_mean = {
        code: round(sum(vals) / float(len(vals)), 4)
        for code, vals in channel_bend_acc.items()
        if vals
    }

    if phase_cnt > 0 or ratcheting_up:
        bb_status = "PHASE_DRIFT"
    elif dirty_cnt > 0:
        bb_status = "SCARRED"
    elif suppressed_cnt > 0:
        bb_status = "SUPPRESSED"
    elif unrec_cnt > 0:
        bb_status = "SCARRED"
    elif elastic_cnt > 0:
        bb_status = "ELASTIC"
    elif pending:
        bb_status = "PENDING"
    else:
        bb_status = "STANDBY"

    return {
        "contract": BOUNCEBACK_CONTRACT,
        "l_pre": lp,
        "l_post": lq,
        "epsilon": round(eps, 4),
        "scar_thresh": round(s_th, 4),
        "phase_thresh": round(p_th, 4),
        "status": bb_status,
        "event_count": len(events),
        "measured_count": len(measured),
        "pending_count": len(pending),
        "elastic_count": elastic_cnt,
        "dirty_count": dirty_cnt,
        "phase_change_count": phase_cnt,
        "suppressed_count": suppressed_cnt,
        "unrecovered_count": unrec_cnt,
        "mean_delta_bb": round(sum(deltas) / float(len(deltas)), 4) if deltas else None,
        "max_delta_bb": round(max(deltas), 4) if deltas else None,
        "min_delta_bb": round(min(deltas), 4) if deltas else None,
        "mean_t_bb": round(sum(tbbs) / float(len(tbbs)), 2) if tbbs else None,
        "max_t_bb": max(tbbs) if tbbs else None,
        "ratchet_delta": ratchet_delta,
        "cumulative_floor_shift": cumulative_floor_shift,
        "ratcheting_up": ratcheting_up,
        "shock_delta_corr": shock_delta_corr,
        "shock_tbb_corr": shock_tbb_corr,
        "scarred_channel_counts": dict(sorted(scar_counts.items(), key=lambda kv: (-kv[1], -scar_max_abs.get(kv[0], 0.0)))),
        "field_bend_mean": field_bend_mean,
        "events": events,
    }


def _resolve_tau_vector(
    global_tau: float,
    per_channel_tau: Mapping[Any, float] | None = None,
) -> list[float]:
    """Resolve global tau + optional per-channel tau_c overrides (by index '0'..'7' or code '3P', 'TAINT')."""
    base = max(0.01, min(0.99, float(global_tau)))
    vec = [base] * len(RF_BANDS)
    if not isinstance(per_channel_tau, Mapping):
        return vec
    code_to_idx = {code.upper(): idx for idx, (code, _lbl) in enumerate(RF_BANDS)}
    for k, val in per_channel_tau.items():
        try:
            vf = max(0.01, min(0.99, float(val)))
        except (TypeError, ValueError):
            continue
        idx: int | None = None
        if isinstance(k, int) and 0 <= k < len(RF_BANDS):
            idx = k
        else:
            ks = str(k or "").strip().upper()
            if ks.isdigit() and 0 <= int(ks) < len(RF_BANDS):
                idx = int(ks)
            elif ks in code_to_idx:
                idx = code_to_idx[ks]
        if idx is not None:
            vec[idx] = round(vf, 4)
    return vec


def _detect_diagonal_drifts(
    matrix: Sequence[Sequence[float]],
    indicator: Sequence[Sequence[int]],
    row_meta: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Detect migrating/drifting anomaly peaks moving monotonically across adjacent channels over >=3 steps."""
    n_t = len(matrix)
    if n_t < 3:
        return []
    peak_cols: list[int | None] = []
    for t in range(n_t):
        hot_c = [c for c, flag in enumerate(indicator[t]) if flag]
        if not hot_c:
            peak_cols.append(None)
        else:
            best_c = max(hot_c, key=lambda c: matrix[t][c])
            peak_cols.append(best_c)

    drifts: list[dict[str, Any]] = []
    t = 0
    while t < n_t - 2:
        c0 = peak_cols[t]
        c1 = peak_cols[t + 1]
        if c0 is None or c1 is None or abs(c1 - c0) != 1:
            t += 1
            continue
        step_dir = c1 - c0
        end_t = t + 1
        while end_t + 1 < n_t:
            cn = peak_cols[end_t + 1]
            cp = peak_cols[end_t]
            if cn is not None and cp is not None and (cn - cp) == step_dir:
                end_t += 1
            else:
                break
        run_len = end_t - t + 1
        if run_len >= 3:
            c_start = int(peak_cols[t] or 0)
            c_end = int(peak_cols[end_t] or 0)
            drifts.append(
                {
                    "start_row": t,
                    "end_row": end_t,
                    "start_wave": str(row_meta[t]["wave_id"]),
                    "end_wave": str(row_meta[end_t]["wave_id"]),
                    "start_channel": RF_BANDS[c_start][0],
                    "end_channel": RF_BANDS[c_end][0],
                    "direction": "RIGHT" if step_dir > 0 else "LEFT",
                    "steps": run_len,
                    "kind": "DIAGONAL_DRIFT",
                }
            )
            t = end_t + 1
        else:
            t += 1
    return drifts


def analyze_anomaly_matrix(
    trajectory: Sequence[Mapping[str, Any]],
    subresources: Sequence[Mapping[str, Any]] = (),
    *,
    tau: float = 0.12,
    per_channel_tau: Mapping[Any, float] | None = None,
    n_persist: int = DEFAULT_VERT_PERSIST_N,
    r_consec: int | None = None,
    k_burst: int = DEFAULT_HORIZ_BURST_K,
    intensity_min: float = 0.0,
    duty_min: float = DEFAULT_VERT_DUTY_MIN,
    tau_grid: Sequence[float] = MULTI_TAU_GRID,
    max_rows: int = 24,
    bb_l_pre: int = DEFAULT_BOUNCEBACK_L_PRE,
    bb_l_post: int = DEFAULT_BOUNCEBACK_L_POST,
    bb_epsilon: float = DEFAULT_BOUNCEBACK_EPS,
) -> dict[str, Any]:
    """Formal 2D Time x Channel anomaly matrix analysis over a(t, c) and unified functional A_tau(phi).

    Detects:
      - Vertical Hot Columns:   P(c) = A_tau(phi_{vert,c}) >= M (with duty >= duty_min) OR longest run R(c) >= R
      - Horizontal Hot Bursts:  B(t) = A_tau(phi_{horiz,t}) >= K AND row intensity S(t) = sum_c a(t, c) >= intensity_min
      - Diagonal Drifts:        monotonic cross-channel migration across >= 3 consecutive time steps
      - Post-Shock Bounceback:  pre/post recovery, T_bb, Delta_bb, local channel scars, overshoot/undershoot, & ratcheting
      - Multi-tau A_tau^2D(a) sweep across `tau_grid` + exact sorted-knot Lebesgue K_phi2(a) & K_phi4(a)^(1/4).
    """
    tau_f = max(0.01, min(0.99, float(tau)))
    tau_vec = _resolve_tau_vector(tau_f, per_channel_tau)
    n_p = max(2, int(n_persist))
    r_p = max(2, int(r_consec)) if r_consec is not None else n_p
    k_b = max(2, min(len(RF_BANDS), int(k_burst)))
    s_min = max(0.0, float(intensity_min))

    matrix, meta_rows = compute_channel_anomaly_matrix(trajectory, subresources, max_rows=max_rows)
    n_t = len(matrix)
    n_c = len(RF_BANDS)

    if n_t == 0:
        empty_bb = analyze_burst_bounceback([], [], l_pre=bb_l_pre, l_post=bb_l_post, epsilon=bb_epsilon)
        return {
            "tau": round(tau_f, 4),
            "tau_vector": tau_vec,
            "m_persist": n_p,
            "r_consec": r_p,
            "k_burst": k_b,
            "intensity_min": round(s_min, 4),
            "rows": 0,
            "cols": n_c,
            "channels": [code for code, _ in RF_BANDS],
            "channel_labels": [lbl for _, lbl in RF_BANDS],
            "matrix": [],
            "indicator": [],
            "row_meta": [],
            "a_tau_horiz": [],
            "intensity_per_time": [],
            "a_tau_vert": [0] * n_c,
            "vert_longest_run": [0] * n_c,
            "vert_duty_cycle": [0.0] * n_c,
            "a_tau_2d": 0,
            "a_tau_2d_frac": 0.0,
            "k_phi1": 0.0,
            "k_phi2": 0.0,
            "k_phi4_root": 0.0,
            "multi_tau_sweep": [{"tau": round(float(tg), 2), "a_tau_2d": 0, "frac": 0.0, "horiz_bursts": 0, "vert_cols": 0} for tg in tau_grid],
            "vertical_hot_columns": [],
            "horizontal_hot_bursts": [],
            "diagonal_drifts": [],
            "bounceback": empty_bb,
            "cluster_status": "NORMAL",
            "cluster_summary": "STANDBY",
        }

    indicator = [[1 if row[c] > tau_vec[c] else 0 for c in range(n_c)] for row in matrix]
    a_horiz = [int(round(evaluate_selector_functional(matrix, tau_vec, selector_horizontal_row(t)))) for t in range(n_t)]
    intensity_per_time = [round(sum(row), 4) for row in matrix]
    a_vert = [int(round(evaluate_selector_functional(matrix, tau_vec, selector_vertical_column(c)))) for c in range(n_c)]
    vert_runs = [_longest_hot_run([indicator[t][c] for t in range(n_t)]) for c in range(n_c)]
    vert_duty = [round(a_vert[c] / float(n_t), 4) for c in range(n_c)]
    a_2d = int(round(evaluate_selector_functional(matrix, tau_vec, lambda _t, _c: 1.0)))
    total_cells = n_t * n_c
    flat_vals = [val for row in matrix for val in row]

    k_phi1 = compute_exact_lebesgue_k_phi(flat_vals, power=1.0)
    k_phi2 = compute_exact_lebesgue_k_phi(flat_vals, power=2.0)
    k_phi4 = compute_exact_lebesgue_k_phi(flat_vals, power=4.0)
    k_phi4_root = round(k_phi4 ** 0.25, 6) if k_phi4 > 0.0 else 0.0

    # Rule 1: Vertical Hot Column (persistent channel interference / steady carrier / 3P chatter)
    vertical_hot_columns: list[dict[str, Any]] = []
    if n_t >= min(n_p, r_p):
        for c in range(n_c):
            hot_cnt = a_vert[c]
            run_len = vert_runs[c]
            duty = vert_duty[c]
            if run_len >= r_p or (hot_cnt >= n_p and duty >= float(duty_min)):
                hot_vals = [matrix[t][c] for t in range(n_t) if indicator[t][c]]
                mean_hot = sum(hot_vals) / float(max(1, len(hot_vals)))
                sev = "WARNING" if (duty >= 0.75 and mean_hot >= 0.55) or mean_hot >= 0.75 else "WATCH"
                vertical_hot_columns.append(
                    {
                        "channel_idx": c,
                        "channel": RF_BANDS[c][0],
                        "label": RF_BANDS[c][1],
                        "tau_c": tau_vec[c],
                        "count": hot_cnt,
                        "total_steps": n_t,
                        "longest_run": run_len,
                        "duty_cycle": duty,
                        "mean_hot_score": round(mean_hot, 4),
                        "severity": sev,
                        "kind": "VERTICAL_HOT_COLUMN",
                        "interpretation": (
                            f"Persistent {RF_BANDS[c][1]} carrier ({hot_cnt}/{n_t} steps, max run {run_len}, mean={mean_hot:.2f})"
                        ),
                    }
                )

    # Rule 2: Horizontal Hot Burst (sudden multi-channel / broadband shock at single instant t*)
    horizontal_hot_bursts: list[dict[str, Any]] = []
    for t in range(n_t):
        cnt = a_horiz[t]
        row_mass = intensity_per_time[t]
        if cnt >= k_b and row_mass >= s_min:
            hot_cols = [RF_BANDS[c][0] for c in range(n_c) if indicator[t][c]]
            peak_val = max(matrix[t])
            sev = "WARNING" if (cnt >= max(4, k_b + 1) or peak_val >= 0.75) else "WATCH"
            horizontal_hot_bursts.append(
                {
                    "row_idx": t,
                    "wave_id": meta_rows[t]["wave_id"],
                    "hot_channels_count": cnt,
                    "total_channels": n_c,
                    "hot_channels": hot_cols,
                    "row_intensity": row_mass,
                    "peak_score": round(peak_val, 4),
                    "severity": sev,
                    "kind": "HORIZONTAL_HOT_BURST",
                    "interpretation": (
                        f"Broadband shock at {meta_rows[t]['wave_id']} ({cnt}/{n_c} bands, S={row_mass:.2f}: {','.join(hot_cols[:4])})"
                    ),
                }
            )

    diagonal_drifts = _detect_diagonal_drifts(matrix, indicator, meta_rows)
    bounceback = analyze_burst_bounceback(
        matrix,
        horizontal_hot_bursts,
        l_pre=bb_l_pre,
        l_post=bb_l_post,
        epsilon=bb_epsilon,
    )
    bb_by_row = {int(ev["row_idx"]): ev for ev in bounceback["events"]}
    for hb in horizontal_hot_bursts:
        ev = bb_by_row.get(int(hb["row_idx"]))
        if ev is not None:
            hb["bounceback"] = {
                "elasticity_class": ev["elasticity_class"],
                "recovery_status": ev["recovery_status"],
                "recovered": ev["recovered"],
                "delta_bb": ev["delta_bb"],
                "time_to_bounceback": ev["time_to_bounceback"],
                "scar_count": len(ev["scarred_channels"]),
                "scarred_channels": [s["channel"] for s in ev["scarred_channels"]],
            }

    # Multi-tau sweep: how A_tau^2D, vertical columns, and horizontal bursts scale as tau varies
    sweep: list[dict[str, Any]] = []
    for tg in tau_grid:
        tf = max(0.01, min(0.99, float(tg)))
        ind_g = [[1 if v > tf else 0 for v in row] for row in matrix]
        h_g = [sum(row) for row in ind_g]
        v_g = [sum(ind_g[t][c] for t in range(n_t)) for c in range(n_c)]
        tot_g = sum(h_g)
        hb_g = sum(1 for t_i, x in enumerate(h_g) if x >= k_b and intensity_per_time[t_i] >= s_min)
        vc_g = (
            sum(
                1
                for c in range(n_c)
                if _longest_hot_run([ind_g[t][c] for t in range(n_t)]) >= r_p
                or (v_g[c] >= n_p and (v_g[c] / float(n_t)) >= float(duty_min))
            )
            if n_t >= min(n_p, r_p)
            else 0
        )
        sweep.append(
            {
                "tau": round(tf, 2),
                "a_tau_2d": tot_g,
                "frac": round(tot_g / float(max(1, total_cells)), 4),
                "horiz_bursts": hb_g,
                "vert_cols": vc_g,
            }
        )

    has_warn = (
        any(x["severity"] == "WARNING" for x in vertical_hot_columns)
        or any(x["severity"] == "WARNING" for x in horizontal_hot_bursts)
        or bounceback["status"] == "PHASE_DRIFT"
    )
    has_watch = bool(vertical_hot_columns or horizontal_hot_bursts or diagonal_drifts)
    cluster_status = "WARNING" if has_warn else ("WATCH" if has_watch else "NORMAL")

    parts: list[str] = []
    if vertical_hot_columns:
        top_v = vertical_hot_columns[0]
        parts.append(f"COL:{top_v['channel']}({top_v['count']}/{n_t})")
    if horizontal_hot_bursts:
        top_h = horizontal_hot_bursts[-1]
        parts.append(f"BURST:{top_h['wave_id']}({top_h['hot_channels_count']}/{n_c})")
    if bounceback["measured_count"] > 0:
        parts.append(f"BB:{bounceback['status']}")
    if diagonal_drifts and not parts:
        parts.append(f"DRIFT:{diagonal_drifts[-1]['start_channel']}->{diagonal_drifts[-1]['end_channel']}")
    cluster_summary = " + ".join(parts) if parts else f"A2D={a_2d}/{total_cells} K2={k_phi2:.3f}"

    return {
        "tau": round(tau_f, 4),
        "tau_vector": tau_vec,
        "m_persist": n_p,
        "r_consec": r_p,
        "k_burst": k_b,
        "intensity_min": round(s_min, 4),
        "rows": n_t,
        "cols": n_c,
        "channels": [code for code, _ in RF_BANDS],
        "channel_labels": [lbl for _, lbl in RF_BANDS],
        "matrix": matrix,
        "indicator": indicator,
        "row_meta": meta_rows,
        "a_tau_horiz": a_horiz,
        "intensity_per_time": intensity_per_time,
        "a_tau_vert": a_vert,
        "vert_longest_run": vert_runs,
        "vert_duty_cycle": vert_duty,
        "a_tau_2d": a_2d,
        "a_tau_2d_frac": round(a_2d / float(max(1, total_cells)), 4),
        "k_phi1": k_phi1,
        "k_phi2": k_phi2,
        "k_phi4_root": k_phi4_root,
        "multi_tau_sweep": sweep,
        "vertical_hot_columns": vertical_hot_columns,
        "horizontal_hot_bursts": horizontal_hot_bursts,
        "diagonal_drifts": diagonal_drifts,
        "bounceback": bounceback,
        "cluster_status": cluster_status,
        "cluster_summary": cluster_summary,
    }


def _thermal_rgb(intensity: float) -> tuple[float, float, float]:
    """Silky SDR waterfall gradient: Obsidian -> Indigo -> Blue -> Cyan -> Pink -> Gold -> White-Hot."""
    v = max(0.0, min(1.0, float(intensity)))
    stops: tuple[tuple[float, float, float, float], ...] = (
        (0.00, 0.024, 0.031, 0.055),  # Obsidian #06080E
        (0.16, 0.047, 0.094, 0.247),  # Deep Indigo
        (0.34, 0.118, 0.302, 0.847),  # Nuclide Blue
        (0.54, 0.165, 0.678, 0.945),  # Electric Cyan
        (0.72, 0.855, 0.220, 0.565),  # Nuclide Pink
        (0.88, 0.980, 0.640, 0.180),  # Solar Amber
        (1.00, 1.000, 0.968, 0.985),  # White-Hot Peak
    )
    for i in range(len(stops) - 1):
        t0, r0, g0, b0 = stops[i]
        t1, r1, g1, b1 = stops[i + 1]
        if v <= t1:
            u = (v - t0) / max(1e-6, t1 - t0)
            # Smoothstep for silky gradient transitions
            u = u * u * (3.0 - 2.0 * u)
            return (r0 + (r1 - r0) * u, g0 + (g1 - g0) * u, b0 + (b1 - b0) * u)
    return (1.0, 0.968, 0.985)


def _gauss(x: float, mu: float, sigma: float) -> float:
    d = (x - mu) / max(1e-6, sigma)
    return math.exp(-0.5 * d * d)


def detect_stream_anomalies(trajectory: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Run NOAA/Oceanographic 4-detector anomaly pipeline over the continuous wave stream."""
    pts = list(trajectory)[-40:]
    if not pts:
        return {
            "status": "NORMAL",
            "anomaly_count": 0,
            "rolling_mean_phi4": 0.5,
            "rolling_std_phi4": 0.15,
            "latest_z_phi4": 0.0,
            "latest_roc_phi4": 0.0,
            "anomalies": [],
            "flagged_indices": {},
        }

    phi_vals = [max(0.0, min(1.0, float(p.get("phi4") or 0.0))) for p in pts]
    raw_logs = [math.log10(max(10, int(p.get("raw_bytes") or 10))) for p in pts]
    n = len(pts)

    mean_phi = sum(phi_vals) / float(n)
    var_phi = sum((x - mean_phi) ** 2 for x in phi_vals) / float(max(1, n))
    std_phi = max(0.08, math.sqrt(var_phi))

    mean_raw = sum(raw_logs) / float(n)
    var_raw = sum((x - mean_raw) ** 2 for x in raw_logs) / float(max(1, n))
    std_raw = max(0.25, math.sqrt(var_raw))

    anomalies: list[dict[str, Any]] = []
    flagged: dict[int, str] = {}

    for i, pt in enumerate(pts):
        risk = str(pt.get("taint_risk") or "CLEAN").upper()
        gate = str(pt.get("gate") or "").upper()
        stage = str(pt.get("stage") or "").upper()
        phi = phi_vals[i]
        z_phi = (phi - mean_phi) / std_phi
        z_raw = (raw_logs[i] - mean_raw) / std_raw
        roc_phi = (phi - phi_vals[i - 1]) if i > 0 else 0.0
        delta_a = int(pt.get("delta_a_tau") or 0)

        # A. Hard threshold alarms (WARNING)
        if risk == "CRIT" or gate in ("CONTAIN", "DROPPED") or stage == "DROPPED":
            anomalies.append({"idx": i, "kind": "THRESHOLD", "severity": "WARNING", "label": f"{gate or risk} alarm"})
            flagged[i] = "WARNING"
            continue
        if gate == "ABSTAIN" or risk == "WARN":
            anomalies.append({"idx": i, "kind": "THRESHOLD", "severity": "WATCH", "label": f"{gate or risk} watch"})
            flagged[i] = "WATCH"

        # B. Rate-of-change alarms (d/dt)
        if i > 0 and (abs(roc_phi) >= 0.30 or abs(delta_a) >= 2):
            sev = "WARNING" if abs(roc_phi) >= 0.45 else "WATCH"
            anomalies.append(
                {"idx": i, "kind": "RATE_OF_CHANGE", "severity": sev, "label": f"dPhi4={roc_phi:+.2f} dA={delta_a:+d}"}
            )
            if flagged.get(i) != "WARNING":
                flagged[i] = sev

        # C. Statistical Z-score anomalies (|z| >= 2.0 sigma)
        if n >= 4 and (abs(z_phi) >= 2.0 or abs(z_raw) >= 2.2):
            sev = "WARNING" if (abs(z_phi) >= 2.8 or abs(z_raw) >= 3.0) else "WATCH"
            anomalies.append(
                {"idx": i, "kind": "Z_SCORE", "severity": sev, "label": f"z_phi={z_phi:+.1f}s z_rf={z_raw:+.1f}s"}
            )
            if flagged.get(i) != "WARNING":
                flagged[i] = sev

    latest_z = round((phi_vals[-1] - mean_phi) / std_phi, 2)
    latest_roc = round((phi_vals[-1] - phi_vals[-2]), 3) if n >= 2 else 0.0

    if any(a["severity"] == "WARNING" for a in anomalies[-3:]):
        status = "WARNING"
    elif anomalies and any(i >= max(0, n - 3) for i in flagged):
        status = "WATCH"
    else:
        status = "NORMAL"

    return {
        "status": status,
        "anomaly_count": len(anomalies),
        "rolling_mean_phi4": round(mean_phi, 4),
        "rolling_std_phi4": round(std_phi, 4),
        "latest_z_phi4": latest_z,
        "latest_roc_phi4": latest_roc,
        "anomalies": anomalies[-12:],
        "flagged_indices": flagged,
    }


def _band_energies_for_wave(
    wave_pt: Mapping[str, Any],
    subresources: Sequence[Mapping[str, Any]],
) -> list[float]:
    """Map one wave + recent subresource pulses onto 8 normalized RF band power levels [0..1]."""
    raw_b = max(0, int(wave_pt.get("raw_bytes") or 0))
    dig_b = max(0, int(wave_pt.get("digested_bytes") or 0))
    phi4 = max(0.0, min(1.0, float(wave_pt.get("phi4") or 0.0)))
    a_tau = int(wave_pt.get("a_tau") or 0)
    risk = str(wave_pt.get("taint_risk") or "CLEAN").upper()
    stage = str(wave_pt.get("stage") or "DIGESTED").upper()
    url_low = str(wave_pt.get("url") or "").lower()

    raw_pwr = min(1.0, math.log10(max(10, raw_b)) / 5.8) if raw_b > 0 else 0.10
    dig_pwr = min(1.0, math.log10(max(10, dig_b)) / 4.6) if dig_b > 0 else 0.08

    asset_b = 0
    third_b = 0
    api_b = 0
    for sr in subresources[-40:]:
        sb = max(0, int(sr.get("raw_bytes") or 512))
        mime = str(sr.get("mime") or "").lower()
        if sr.get("third_party"):
            third_b += sb
        elif "json" in mime or "api" in str(sr.get("url") or "").lower():
            api_b += sb
        elif any(k in mime for k in ("javascript", "css", "font", "image")):
            asset_b += sb

    if wave_pt.get("third_party_bytes") is not None:
        third_b = max(0, int(wave_pt.get("third_party_bytes") or 0))
    tx_p = 0.44 if raw_b > 0 else 0.14
    html_p = raw_pwr if ("json" not in url_low and "api" not in url_low) else raw_pwr * 0.45
    api_p = max(
        min(1.0, math.log10(max(10, api_b)) / 5.4) if api_b > 0 else 0.10,
        raw_pwr * 0.90 if ("json" in url_low or "api" in url_low) else 0.16,
    )
    asset_p = min(1.0, math.log10(max(10, asset_b)) / 5.6) if asset_b > 0 else raw_pwr * 0.52
    third_p = min(1.0, math.log10(max(10, third_b)) / 4.8) if third_b > 0 else 0.08
    taint_p = 0.98 if risk == "CRIT" else (0.64 if risk == "WARN" else 0.11)
    ai_p = 0.06 if stage == "DROPPED" else max(0.22, 0.50 * dig_pwr + 0.50 * phi4)
    xray_p = 0.08 if stage == "DROPPED" else max(0.18, phi4 * (1.0 if a_tau == 1 else 0.76))

    return [tx_p, html_p, api_p, asset_p, third_p, taint_p, ai_p, xray_p]


def synthesize_spectrum_bins(
    band_energies: Sequence[float],
    *,
    phase_seed: float = 0.0,
    n_bins: int = _N_BINS,
) -> list[float]:
    """Synthesize a smooth 160-bin FFT-style RF spectrum curve with organic sidebands and noise floor."""
    bins: list[float] = []
    n_bands = len(RF_BANDS)
    for bi in range(n_bins):
        u = bi / float(max(1, n_bins - 1))
        noise = 0.042 + 0.018 * math.sin(bi * 0.52 + phase_seed) + 0.012 * math.cos(bi * 1.37 - phase_seed * 0.8)
        sig = noise
        for b_idx in range(n_bands):
            # Subtle organic carrier drift proportional to phase_seed
            drift = 0.008 * math.sin(phase_seed * 0.45 + b_idx * 1.3)
            center = (b_idx + 0.5) / float(n_bands) + drift
            amp = float(band_energies[b_idx]) if b_idx < len(band_energies) else 0.05
            lobe = amp * (0.84 * _gauss(u, center, 0.022) + 0.22 * _gauss(u, center, 0.058))
            sig = max(sig, noise + lobe)
        bins.append(max(0.02, min(1.0, sig)))
    return bins


def _build_waterfall_matrix(
    trajectory: Sequence[Mapping[str, Any]],
    subresources: Sequence[Mapping[str, Any]],
    *,
    rows: int = 56,
    n_bins: int = _N_BINS,
) -> tuple[list[float], list[float], list[list[float]], list[int]]:
    """Build smooth interpolated (current_spectrum, peak_hold, waterfall_rows[newest->oldest], row_to_wave_idx)."""
    pts = list(trajectory)[-36:]
    if not pts:
        idle_e = [0.24, 0.10, 0.09, 0.08, 0.06, 0.06, 0.14, 0.16]
        cur = synthesize_spectrum_bins(idle_e, phase_seed=1.0, n_bins=n_bins)
        wf = [
            synthesize_spectrum_bins(
                [e * (0.65 + 0.25 * math.sin(r * 0.25 + idx)) for idx, e in enumerate(idle_e)],
                phase_seed=r * 0.32,
                n_bins=n_bins,
            )
            for r in range(rows)
        ]
        return cur, list(cur), wf, [-1] * rows

    rev_pts = list(reversed(pts))
    n_pts = len(rev_pts)
    key_energies = [_band_energies_for_wave(pt, subresources) for pt in rev_pts]

    wf_rows: list[list[float]] = []
    row_wave_idx: list[int] = []
    peak = [0.0] * n_bins

    # Smoothly interpolate waterfall rows across captured waves so motion looks silky (never blocky!)
    for r_idx in range(rows):
        if n_pts == 1:
            decay = 1.0 - 0.55 * (r_idx / float(max(1, rows - 1)))
            e_vec = [e * decay for e in key_energies[0]]
            orig_i = 0 if r_idx < 4 else -1
        else:
            pos = (r_idx / float(max(1, rows - 1))) * (n_pts - 1)
            i0 = int(math.floor(pos))
            i1 = min(n_pts - 1, i0 + 1)
            frac = pos - i0
            frac = frac * frac * (3.0 - 2.0 * frac)
            e_vec = [
                key_energies[i0][b] * (1.0 - frac) + key_energies[i1][b] * frac
                for b in range(len(RF_BANDS))
            ]
            orig_i = (len(pts) - 1) - i0 if frac < 0.35 else -1

        row = synthesize_spectrum_bins(e_vec, phase_seed=r_idx * 0.28, n_bins=n_bins)
        wf_rows.append(row)
        row_wave_idx.append(orig_i)
        for bi in range(n_bins):
            if row[bi] > peak[bi]:
                peak[bi] = row[bi]

    return wf_rows[0], peak, wf_rows, row_wave_idx


def _draw_status_badge(cr: Any, x_right: float, y_base: float, status: str, detail: str) -> None:
    """Draw a NOAA-style traffic-light status pill (NORMAL green / WATCH amber / WARNING red)."""
    col = (
        (0.96, 0.25, 0.37)
        if status == "WARNING"
        else ((0.96, 0.65, 0.08) if status == "WATCH" else (0.16, 0.82, 0.45))
    )
    txt = f"{status} · {detail}"
    est_w = len(txt) * 5.7 + 20.0
    x0 = x_right - est_w
    cr.set_source_rgba(col[0], col[1], col[2], 0.14)
    cr.rectangle(x0, y_base - 11.0, est_w, 14.5)
    cr.fill()
    cr.set_source_rgba(col[0], col[1], col[2], 0.65)
    cr.set_line_width(0.9)
    cr.rectangle(x0 + 0.5, y_base - 10.5, est_w - 1.0, 13.5)
    cr.stroke()
    # Traffic-light dot
    cr.set_source_rgb(*col)
    cr.arc(x0 + 8.0, y_base - 3.8, 3.0, 0.0, 2.0 * math.pi)
    cr.fill()
    cr.set_font_size(8.8)
    cr.set_source_rgba(0.96, 0.98, 1.0, 0.94)
    cr.move_to(x0 + 15.0, y_base - 0.5)
    cr.show_text(txt)


def render_sdr_spectrum_waterfall_cairo(
    cr: Any,
    width: int,
    height: int,
    *,
    trajectory: Sequence[Mapping[str, Any]],
    subresources: Sequence[Mapping[str, Any]],
    held_count: int,
    hold_enabled: bool,
    tau: float,
    view_mode: str = "spectrum_waterfall",
    policy: Mapping[str, Any] | None = None,
) -> None:
    """Render SDR Spectrum+Waterfall, NOAA Time-Series Anomaly Scope, 2D Matrix, or Polar DF Rose."""
    w = max(320, int(width))
    h = max(168, int(height))

    # Deep Obsidian receiver backdrop (#06080E)
    cr.set_source_rgb(0.024, 0.031, 0.055)
    cr.rectangle(0, 0, w, h)
    cr.fill()

    pol = policy if isinstance(policy, Mapping) else {}
    eff_tau = float(pol.get("global_tau", tau))
    anom = detect_stream_anomalies(trajectory)
    mat_res = analyze_anomaly_matrix(
        trajectory,
        subresources,
        tau=eff_tau,
        per_channel_tau=pol.get("per_channel_tau") if isinstance(pol.get("per_channel_tau"), Mapping) else None,
        n_persist=int(pol.get("M", DEFAULT_VERT_PERSIST_N)),
        r_consec=int(pol["R"]) if pol.get("R") is not None else None,
        k_burst=int(pol.get("K", DEFAULT_HORIZ_BURST_K)),
        intensity_min=float(pol.get("intensity_min", 0.0)),
    )
    mode = str(view_mode or "spectrum_waterfall").lower()
    if mode == "iq_carrier":
        _render_time_series_anomaly_scope(
            cr, w, h, trajectory=trajectory, subresources=subresources,
            held_count=held_count, hold_enabled=hold_enabled, tau=tau, anom=anom,
        )
        return
    if mode == "matrix_heatmap":
        _render_anomaly_matrix_cairo(
            cr, w, h, trajectory=trajectory, subresources=subresources,
            held_count=held_count, hold_enabled=hold_enabled, tau=tau, anom=anom, mat=mat_res,
        )
        return
    if mode == "polar_df":
        _render_polar_df_radar(
            cr, w, h, trajectory=trajectory, subresources=subresources,
            held_count=held_count, hold_enabled=hold_enabled, tau=tau, anom=anom,
        )
        return

    # ---- Mode 1 (Default): Dual-Pane RF Spectrum Plot + Silk Scrolling Waterfall Spectrogram ----
    pad_l = 48.0
    pad_r = 40.0
    hdr_h = 22.0
    plot_w = max(120.0, w - pad_l - pad_r)
    spec_y0 = hdr_h + 2.0
    spec_h = max(62.0, (h - hdr_h - 28.0) * 0.50)
    spec_y1 = spec_y0 + spec_h
    wf_y0 = spec_y1 + 20.0
    wf_h = max(54.0, h - wf_y0 - 8.0)

    cur_spec, peak_spec, wf_rows, row_wave_idx = _build_waterfall_matrix(trajectory, subresources, rows=56, n_bins=_N_BINS)

    # Top header strip + Combined NOAA & 2D Matrix Cluster Status Badge
    cr.select_font_face("monospace", 0, 1)
    cr.set_font_size(9.2)
    cr.set_source_rgba(0.35, 0.80, 1.0, 0.96)
    cr.move_to(10, 14)
    cr.show_text("SPECTRUM (dBm)")
    cr.set_source_rgba(0.93, 0.29, 0.60, 0.95)
    cr.move_to(114, 14)
    cr.show_text("PEAK HOLD")
    cr.set_source_rgba(0.92, 0.95, 1.0, 0.68)
    cr.move_to(188, 14)
    cr.show_text(f"tau={tau:.2f} | WATERFALL")

    # Merge temporal NOAA status and 2D spatial/temporal matrix cluster severity
    rank = {"NORMAL": 0, "WATCH": 1, "WARNING": 2}
    combined_status = (
        mat_res["cluster_status"]
        if rank.get(mat_res["cluster_status"], 0) >= rank.get(anom["status"], 0)
        else anom["status"]
    )
    has_clusters = bool(mat_res["vertical_hot_columns"] or mat_res["horizontal_hot_bursts"])

    if held_count > 0:
        _draw_status_badge(cr, w - 10.0, 14.0, "WARNING", f"FROZEN {held_count}W")
    elif hold_enabled:
        _draw_status_badge(cr, w - 10.0, 14.0, "WATCH", "GATE ARMED")
    elif has_clusters:
        _draw_status_badge(cr, w - 10.0, 14.0, combined_status, str(mat_res["cluster_summary"]))
    else:
        _draw_status_badge(
            cr,
            w - 10.0,
            14.0,
            combined_status,
            f"z={anom['latest_z_phi4']:+.1f}s · {anom['anomaly_count']} ALERTS" if anom["anomaly_count"] else f"{len(trajectory)}W·{len(subresources)}RF",
        )

    # Spectrum pane box & authentic dB graticule
    cr.set_source_rgba(0.038, 0.050, 0.088, 0.92)
    cr.rectangle(pad_l, spec_y0, plot_w, spec_h)
    cr.fill()

    cr.set_line_width(0.8)
    cr.set_font_size(8.2)
    db_labels = ("0 dB", "-25", "-50", "-75")
    for idx, lbl in enumerate(db_labels):
        frac = idx / float(len(db_labels) - 1)
        gy = round(spec_y0 + frac * spec_h) + 0.5
        cr.set_source_rgba(0.85, 0.92, 1.0, 0.08)
        cr.move_to(pad_l, gy)
        cr.line_to(pad_l + plot_w, gy)
        cr.stroke()
        cr.set_source_rgba(0.66, 0.76, 0.90, 0.76)
        cr.move_to(6, gy + 3)
        cr.show_text(lbl)

    # Vertical RF channel dividers + aligned Frequency Band labels (highlight Vertical Hot Columns!)
    hot_col_map = {vc["channel_idx"]: vc for vc in mat_res["vertical_hot_columns"]}
    n_bands = len(RF_BANDS)
    band_w = plot_w / float(n_bands)
    for bi, (_code, label) in enumerate(RF_BANDS):
        bx = round(pad_l + bi * band_w) + 0.5
        cr.set_source_rgba(0.85, 0.92, 1.0, 0.07)
        cr.move_to(bx, spec_y0)
        cr.line_to(bx, spec_y1)
        cr.stroke()
        cx = pad_l + (bi + 0.5) * band_w
        if bi in hot_col_map:
            vc = hot_col_map[bi]
            vcol = (0.96, 0.25, 0.37) if vc["severity"] == "WARNING" else (0.96, 0.65, 0.08)
            cr.set_source_rgba(vcol[0], vcol[1], vcol[2], 0.20)
            cr.rectangle(pad_l + bi * band_w + 2.0, spec_y1 + 2.5, band_w - 4.0, 14.0)
            cr.fill()
            cr.set_source_rgb(*vcol)
            tag = f"*{label}"
            cr.move_to(cx - len(tag) * 2.5, spec_y1 + 13)
            cr.show_text(tag)
        else:
            cr.set_source_rgba(0.78, 0.87, 0.98, 0.86)
            cr.move_to(cx - len(label) * 2.5, spec_y1 + 13)
            cr.show_text(label)

    # Dashed Kloster threshold floor tau line
    tau_y = spec_y1 - max(0.08, min(0.92, tau * 2.2)) * spec_h
    cr.set_source_rgba(0.96, 0.65, 0.08, 0.52)
    cr.set_line_width(1.0)
    cr.set_dash([4.0, 4.0])
    cr.move_to(pad_l, tau_y)
    cr.line_to(pad_l + plot_w, tau_y)
    cr.stroke()
    cr.set_dash([])

    # Peak-Hold ghost trace (Nuclide Pink)
    cr.set_source_rgba(0.93, 0.29, 0.60, 0.62)
    cr.set_line_width(1.1)
    for i, val in enumerate(peak_spec):
        px = pad_l + (i / float(max(1, len(peak_spec) - 1))) * plot_w
        py = spec_y1 - val * (spec_h - 4.0)
        if i == 0:
            cr.move_to(px, py)
        else:
            cr.line_to(px, py)
    cr.stroke()

    # Smooth gradient fill under Spectrum curve
    import cairo as _cairo

    grad = _cairo.LinearGradient(0, spec_y0, 0, spec_y1)
    grad.add_color_stop_rgba(0.00, 0.93, 0.29, 0.60, 0.44)
    grad.add_color_stop_rgba(0.42, 0.22, 0.74, 0.97, 0.26)
    grad.add_color_stop_rgba(1.00, 0.11, 0.30, 0.85, 0.03)

    cr.new_path()
    cr.move_to(pad_l, spec_y1)
    for i, val in enumerate(cur_spec):
        px = pad_l + (i / float(max(1, len(cur_spec) - 1))) * plot_w
        py = spec_y1 - val * (spec_h - 4.0)
        cr.line_to(px, py)
    cr.line_to(pad_l + plot_w, spec_y1)
    cr.close_path()
    cr.set_source(grad)
    cr.fill()

    # Outer neon bloom + sharp glowing live trace
    for lw, alpha in ((3.6, 0.24), (1.5, 0.98)):
        cr.set_source_rgba(0.36, 0.85, 1.0, alpha)
        cr.set_line_width(lw)
        for i, val in enumerate(cur_spec):
            px = pad_l + (i / float(max(1, len(cur_spec) - 1))) * plot_w
            py = spec_y1 - val * (spec_h - 4.0)
            if i == 0:
                cr.move_to(px, py)
            else:
                cr.line_to(px, py)
        cr.stroke()

    # ---- Lower Pane: High-Resolution Silk Scrolling Waterfall Spectrogram ----
    n_rows = len(wf_rows)
    cell_w = plot_w / float(max(1, _N_BINS))
    cell_h = wf_h / float(max(1, n_rows))
    flagged = anom["flagged_indices"]
    for r_idx, row in enumerate(wf_rows):
        ry = wf_y0 + r_idx * cell_h
        for bi, val in enumerate(row):
            r, g, b = _thermal_rgb(val)
            cr.set_source_rgb(r, g, b)
            cr.rectangle(pad_l + bi * cell_w, ry, cell_w + 0.5, cell_h + 0.5)
            cr.fill()
        # NOAA anomaly tick on left edge of waterfall row if this wave triggered an alert!
        w_i = row_wave_idx[r_idx]
        if w_i in flagged:
            sev = flagged[w_i]
            cr.set_source_rgb(0.96, 0.25, 0.37) if sev == "WARNING" else cr.set_source_rgb(0.96, 0.65, 0.08)
            cr.rectangle(pad_l - 6.0, ry, 4.0, max(2.2, cell_h + 0.5))
            cr.fill()

    # Live 2D Spatial/Temporal Overlays directly onto the Waterfall Spectrogram!
    # 1. Vertical Hot-Column Carrier Lock Rails (persistent channel across time)
    for vc in mat_res["vertical_hot_columns"]:
        c_i = int(vc["channel_idx"])
        vcol = (0.96, 0.25, 0.37) if vc["severity"] == "WARNING" else (0.96, 0.65, 0.08)
        x_col0 = pad_l + c_i * band_w + 1.5
        cr.set_source_rgba(vcol[0], vcol[1], vcol[2], 0.78)
        cr.set_line_width(1.2)
        cr.set_dash([3.0, 2.0])
        cr.rectangle(x_col0, wf_y0 + 1.0, band_w - 3.0, wf_h - 2.0)
        cr.stroke()
        cr.set_dash([])

    # 2. Horizontal Hot-Burst Broadband Shock Scanlines (multi-channel simultaneous spike)
    burst_by_idx = {int(hb["row_idx"]): hb for hb in mat_res["horizontal_hot_bursts"]}
    if burst_by_idx:
        # Offset if trajectory > 24 rows (matrix uses trailing 24 rows, waterfall uses trailing 36 rows)
        wf_pts_len = min(36, len(trajectory))
        mat_pts_len = int(mat_res["rows"])
        offset_t = max(0, wf_pts_len - mat_pts_len)
        drawn_bursts: set[int] = set()
        for r_idx, w_i in enumerate(row_wave_idx):
            mat_t = w_i - offset_t
            if w_i >= 0 and mat_t in burst_by_idx and mat_t not in drawn_bursts:
                drawn_bursts.add(mat_t)
                hb = burst_by_idx[mat_t]
                hcol = (0.96, 0.25, 0.37) if hb["severity"] == "WARNING" else (0.96, 0.65, 0.08)
                ry_mid = wf_y0 + (r_idx + 0.5) * cell_h
                cr.set_source_rgba(hcol[0], hcol[1], hcol[2], 0.85)
                cr.set_line_width(1.3)
                cr.move_to(pad_l, ry_mid)
                cr.line_to(pad_l + plot_w, ry_mid)
                cr.stroke()
                # Compact burst callout badge inside top-right edge of that scanline
                bb_mini = hb.get("bounceback") if isinstance(hb.get("bounceback"), Mapping) else {}
                bb_cls = str(bb_mini.get("elasticity_class") or "")
                bb_short = (
                    "ELASTIC" if bb_cls == "ELASTIC_CLEAN" else (
                        "SCAR" if bb_cls == "DIRTY_RESIDUE" else (
                            "PHASE" if bb_cls == "PHASE_CHANGE" else (
                                "SUPPR" if bb_cls == "SUPPRESSED_UNDERSHOOT" else ""
                            )
                        )
                    )
                )
                b_txt = f"BURST {hb['hot_channels_count']}/{hb['total_channels']}" + (f" [{bb_short}]" if bb_short else "")
                bw = len(b_txt) * 4.8 + 8.0
                bx_b = pad_l + plot_w - bw - 3.0
                by_b = max(wf_y0 + 1.0, min(wf_y0 + wf_h - 11.0, ry_mid - 5.0))
                cr.set_source_rgba(0.024, 0.031, 0.055, 0.86)
                cr.rectangle(bx_b, by_b, bw, 10.5)
                cr.fill()
                cr.set_source_rgb(*hcol)
                cr.set_font_size(7.4)
                cr.move_to(bx_b + 4.0, by_b + 8.2)
                cr.show_text(b_txt)

    # Waterfall time-axis markers + right-edge smooth thermal dB colorbar
    cr.set_font_size(8.0)
    cr.set_source_rgba(0.66, 0.76, 0.90, 0.78)
    cr.move_to(6, wf_y0 + 9)
    cr.show_text("t=0s")
    cr.move_to(6, wf_y0 + wf_h * 0.54)
    cr.show_text("TIME")
    cr.move_to(6, wf_y0 + wf_h - 2)
    cr.show_text("OLD")

    cb_x = pad_l + plot_w + 8.0
    cb_w = 8.0
    cb_steps = 36
    for si in range(cb_steps):
        frac = 1.0 - (si / float(cb_steps - 1))
        r, g, b = _thermal_rgb(frac)
        cr.set_source_rgb(r, g, b)
        cr.rectangle(cb_x, wf_y0 + (si / float(cb_steps)) * wf_h, cb_w, (wf_h / float(cb_steps)) + 0.5)
        cr.fill()
    cr.set_font_size(7.5)
    cr.set_source_rgba(0.76, 0.84, 0.95, 0.82)
    cr.move_to(cb_x + 11, wf_y0 + 7)
    cr.show_text("0dB")
    cr.move_to(cb_x + 11, wf_y0 + wf_h - 1)
    cr.show_text("-75")

    cr.set_source_rgba(0.85, 0.92, 1.0, 0.16)
    cr.set_line_width(1.0)
    cr.rectangle(pad_l + 0.5, spec_y0 + 0.5, plot_w - 1.0, spec_h - 1.0)
    cr.rectangle(pad_l + 0.5, wf_y0 + 0.5, plot_w - 1.0, wf_h - 1.0)
    cr.stroke()


def _render_time_series_anomaly_scope(
    cr: Any,
    w: int,
    h: int,
    *,
    trajectory: Sequence[Mapping[str, Any]],
    subresources: Sequence[Mapping[str, Any]],
    held_count: int,
    hold_enabled: bool,
    tau: float,
    anom: Mapping[str, Any],
) -> None:
    """Mode 2: NOAA-Style Signal vs. Time Series with +/-2-Sigma Baseline Corridor & Anomaly Markers."""
    pad_l, pad_r, top_y, bot_y = 48.0, 14.0, 26.0, h - 22.0
    plot_w = max(120.0, w - pad_l - pad_r)
    plot_h = max(72.0, bot_y - top_y)

    cr.select_font_face("monospace", 0, 1)
    cr.set_font_size(9.2)
    cr.set_source_rgba(0.35, 0.80, 1.0, 0.96)
    cr.move_to(10, 15)
    cr.show_text("SIGNAL vs TIME (RX dB)")
    cr.set_source_rgba(0.93, 0.29, 0.60, 0.96)
    cr.move_to(164, 15)
    cr.show_text("Phi_4(t) + +/-2s BAND")
    _draw_status_badge(
        cr,
        w - 10.0,
        15.0,
        str(anom.get("status") or "NORMAL"),
        f"z={float(anom.get('latest_z_phi4') or 0.0):+.1f}s · dPhi={float(anom.get('latest_roc_phi4') or 0.0):+.2f}",
    )

    # Dark chart box + graticule
    cr.set_source_rgba(0.038, 0.050, 0.088, 0.92)
    cr.rectangle(pad_l, top_y, plot_w, plot_h)
    cr.fill()

    cr.set_line_width(0.8)
    cr.set_font_size(8.2)
    for idx, lbl in enumerate(("1.00", "0.75", "0.50", "0.25", "0.00")):
        frac = idx / 4.0
        gy = round(top_y + frac * plot_h) + 0.5
        cr.set_source_rgba(0.85, 0.92, 1.0, 0.08)
        cr.move_to(pad_l, gy)
        cr.line_to(pad_l + plot_w, gy)
        cr.stroke()
        cr.set_source_rgba(0.66, 0.76, 0.90, 0.76)
        cr.move_to(8, gy + 3)
        cr.show_text(lbl)

    # Shaded +/- 2-sigma statistical normal baseline corridor (NOAA style!)
    mu = float(anom.get("rolling_mean_phi4") or 0.5)
    sd = float(anom.get("rolling_std_phi4") or 0.15)
    hi_band = min(1.0, mu + 1.5 * sd)
    lo_band = max(0.0, mu - 1.5 * sd)
    y_hi = bot_y - hi_band * plot_h
    y_lo = bot_y - lo_band * plot_h
    cr.set_source_rgba(0.16, 0.82, 0.45, 0.10)
    cr.rectangle(pad_l, y_hi, plot_w, max(2.0, y_lo - y_hi))
    cr.fill()
    # Rolling mean dashed centerline
    y_mu = bot_y - mu * plot_h
    cr.set_source_rgba(0.16, 0.82, 0.45, 0.40)
    cr.set_dash([4.0, 4.0])
    cr.move_to(pad_l, y_mu)
    cr.line_to(pad_l + plot_w, y_mu)
    cr.stroke()
    cr.set_dash([])

    pts = list(trajectory)[-40:]
    if not pts:
        cr.set_source_rgba(0.75, 0.84, 0.95, 0.58)
        cr.set_font_size(10.0)
        cr.move_to(pad_l + 14, top_y + plot_h * 0.52)
        cr.show_text("Continuous sensor standby - track a subject to record time-series & anomalies.")
        return

    n = len(pts)
    dx = plot_w / float(max(1, n - 1)) if n > 1 else 0.0
    flagged = anom.get("flagged_indices") or {}

    # Vertical dashed event lines at flagged anomalies
    for idx_a, sev in flagged.items():
        if 0 <= idx_a < n:
            ax = pad_l + (idx_a * dx if n > 1 else plot_w * 0.5)
            col = (0.96, 0.25, 0.37) if sev == "WARNING" else (0.96, 0.65, 0.08)
            cr.set_source_rgba(col[0], col[1], col[2], 0.45)
            cr.set_line_width(1.1)
            cr.set_dash([3.0, 3.0])
            cr.move_to(ax, top_y)
            cr.line_to(ax, bot_y)
            cr.stroke()
            cr.set_dash([])

    # Curve 1: Normalized RX Wire Power (Cyan/Blue)
    cr.set_source_rgba(0.35, 0.80, 1.0, 0.85)
    cr.set_line_width(1.6)
    for i, pt in enumerate(pts):
        cx = pad_l + (i * dx if n > 1 else plot_w * 0.5)
        raw_norm = min(1.0, math.log10(max(10, int(pt.get("raw_bytes") or 10))) / 6.0)
        cy = bot_y - raw_norm * (plot_h - 6.0)
        if i == 0:
            cr.move_to(cx, cy)
        else:
            cr.line_to(cx, cy)
    cr.stroke()

    # Curve 2: AI Sharpness Phi_4(t) (Nuclide Pink with bloom)
    for lw, alpha in ((3.4, 0.22), (1.8, 0.96)):
        cr.set_source_rgba(0.93, 0.29, 0.60, alpha)
        cr.set_line_width(lw)
        for i, pt in enumerate(pts):
            cx = pad_l + (i * dx if n > 1 else plot_w * 0.5)
            phi = max(0.0, min(1.0, float(pt.get("phi4") or 0.0)))
            cy = bot_y - phi * (plot_h - 6.0)
            if i == 0:
                cr.move_to(cx, cy)
            else:
                cr.line_to(cx, cy)
        cr.stroke()

    # Anomaly & sample point markers
    for i, pt in enumerate(pts):
        cx = pad_l + (i * dx if n > 1 else plot_w * 0.5)
        phi = max(0.0, min(1.0, float(pt.get("phi4") or 0.0)))
        cy = bot_y - phi * (plot_h - 6.0)
        sev = flagged.get(i)
        if sev:
            col = (0.96, 0.25, 0.37) if sev == "WARNING" else (0.96, 0.65, 0.08)
            cr.set_source_rgba(col[0], col[1], col[2], 0.30)
            cr.arc(cx, cy, 8.0, 0.0, 2.0 * math.pi)
            cr.fill()
            cr.set_source_rgb(*col)
            cr.arc(cx, cy, 4.2, 0.0, 2.0 * math.pi)
            cr.fill()
        else:
            cr.set_source_rgb(0.93, 0.29, 0.60)
            cr.arc(cx, cy, 2.8, 0.0, 2.0 * math.pi)
            cr.fill()

    # X-axis label
    cr.set_font_size(8.2)
    cr.set_source_rgba(0.66, 0.76, 0.90, 0.78)
    cr.move_to(pad_l, h - 6)
    cr.show_text(f"t_0 (Wave 1)")
    cr.move_to(pad_l + plot_w * 0.42, h - 6)
    cr.show_text("TIME (CONTINUOUS WAVE STREAM)")
    cr.move_to(pad_l + plot_w - 64, h - 6)
    cr.show_text(f"t_now (W{n})")

    cr.set_source_rgba(0.85, 0.92, 1.0, 0.16)
    cr.set_line_width(1.0)
    cr.rectangle(pad_l + 0.5, top_y + 0.5, plot_w - 1.0, plot_h - 1.0)
    cr.stroke()


def _render_polar_df_radar(
    cr: Any,
    w: int,
    h: int,
    *,
    trajectory: Sequence[Mapping[str, Any]],
    subresources: Sequence[Mapping[str, Any]],
    held_count: int,
    hold_enabled: bool,
    tau: float,
    anom: Mapping[str, Any],
) -> None:
    """Mode 3: Antenna Radiation Pattern / Polar dB Directivity Rose across 8 RF sectors."""
    cx = w * 0.5
    cy = h * 0.54
    rad = min(w * 0.36, h * 0.39)

    cr.select_font_face("monospace", 0, 1)
    cr.set_font_size(9.2)
    cr.set_source_rgba(0.35, 0.80, 1.0, 0.96)
    cr.move_to(10, 15)
    cr.show_text("RADIATION PATTERN (POLAR dB DIRECTIVITY)")
    _draw_status_badge(cr, w - 10.0, 15.0, str(anom.get("status") or "NORMAL"), f"tau={tau:.2f}")

    # Concentric dB rings
    cr.set_font_size(7.8)
    for frac, db_lbl in ((0.25, "-45dB"), (0.50, "-30dB"), (0.75, "-15dB"), (1.0, "0dB")):
        cr.set_source_rgba(0.85, 0.92, 1.0, 0.12)
        cr.set_line_width(0.9)
        cr.arc(cx, cy, rad * frac, 0, 2 * math.pi)
        cr.stroke()
        cr.set_source_rgba(0.66, 0.76, 0.90, 0.65)
        cr.move_to(cx + 3, cy - rad * frac + 9)
        cr.show_text(db_lbl)

    pts = list(trajectory)[-1:]
    energies = _band_energies_for_wave(pts[0], subresources) if pts else [0.24, 0.14, 0.14, 0.12, 0.10, 0.09, 0.18, 0.22]
    n_bands = len(RF_BANDS)

    cr.new_path()
    for i, e in enumerate(energies):
        ang = -math.pi / 2.0 + (2.0 * math.pi * i) / float(n_bands)
        r = max(0.12, min(1.0, e)) * rad
        px, py = cx + r * math.cos(ang), cy + r * math.sin(ang)
        if i == 0:
            cr.move_to(px, py)
        else:
            cr.line_to(px, py)
    cr.close_path()
    cr.set_source_rgba(0.93, 0.29, 0.60, 0.28)
    cr.fill_preserve()
    cr.set_source_rgba(0.93, 0.29, 0.60, 0.96)
    cr.set_line_width(2.0)
    cr.stroke()

    cr.set_font_size(8.4)
    for i, (_code, label) in enumerate(RF_BANDS):
        ang = -math.pi / 2.0 + (2.0 * math.pi * i) / float(n_bands)
        cr.set_source_rgba(0.85, 0.92, 1.0, 0.14)
        cr.set_line_width(0.8)
        cr.move_to(cx, cy)
        cr.line_to(cx + rad * math.cos(ang), cy + rad * math.sin(ang))
        cr.stroke()
        lx = cx + (rad + 22.0) * math.cos(ang) - len(label) * 2.5
        ly = cy + (rad + 14.0) * math.sin(ang) + 3.0
        cr.set_source_rgba(0.84, 0.92, 1.0, 0.90)
        cr.move_to(lx, ly)
        cr.show_text(label)


def _render_anomaly_matrix_cairo(
    cr: Any,
    w: int,
    h: int,
    *,
    trajectory: Sequence[Mapping[str, Any]],
    subresources: Sequence[Mapping[str, Any]],
    held_count: int,
    hold_enabled: bool,
    tau: float,
    anom: Mapping[str, Any],
    mat: Mapping[str, Any],
) -> None:
    """Mode 3: 2D Time x Channel Anomaly Matrix a(t, c) + Vertical/Horizontal Marginals + Multi-tau K_phi Curve."""
    cr.select_font_face("monospace", 0, 1)
    cr.set_font_size(9.0)
    cr.set_source_rgba(0.35, 0.80, 1.0, 0.96)
    cr.move_to(10, 14)
    cr.show_text("2D MATRIX a(t,c)")
    cr.set_source_rgba(0.96, 0.65, 0.08, 0.95)
    cr.move_to(120, 14)
    cr.show_text("VERT COL (PERSIST)")
    cr.set_source_rgba(0.93, 0.29, 0.60, 0.96)
    cr.move_to(244, 14)
    cr.show_text("HORIZ BURST (SHOCK)")

    _draw_status_badge(
        cr,
        w - 10.0,
        14.0,
        str(mat.get("cluster_status") or "NORMAL"),
        str(mat.get("cluster_summary") or f"tau={tau:.2f}"),
    )

    rows_chron = mat.get("matrix") or []
    ind_chron = mat.get("indicator") or []
    row_meta_chron = mat.get("row_meta") or []
    n_t = len(rows_chron)
    n_c = len(RF_BANDS)

    # Split canvas cleanly: Left 62% = Heatmap + Marginal Sums; Right 38% = Multi-tau K_phi Curve + Cluster Feed
    split_x = max(310.0, w * 0.62)
    pad_l = 44.0
    horiz_margin_w = 46.0
    grid_w = max(140.0, split_x - pad_l - horiz_margin_w - 12.0)

    if n_t == 0:
        cr.set_source_rgba(0.75, 0.84, 0.95, 0.60)
        cr.set_font_size(10.0)
        cr.move_to(24, h * 0.54)
        cr.show_text("2D Matrix standby - track a subject or stream browser waves to populate a(t, c).")
        return

    # Display newest waves at top -> oldest at bottom (matching Waterfall direction)
    disp_rows = list(reversed(rows_chron))[:12]
    disp_ind = list(reversed(ind_chron))[:12]
    disp_meta = list(reversed(row_meta_chron))[:12]
    disp_horiz = list(reversed(mat.get("a_tau_horiz") or []))[:12]
    n_disp = len(disp_rows)

    a_vert = mat.get("a_tau_vert") or [0] * n_c
    hot_col_map = {int(vc["channel_idx"]): vc for vc in (mat.get("vertical_hot_columns") or [])}
    hot_burst_map = {int(hb["row_idx"]): hb for hb in (mat.get("horizontal_hot_bursts") or [])}

    # ---- Left Top: Marginal Vertical Persistence Bars A_tau^vert(c) ----
    marg_y0 = 30.0
    marg_h = 19.0
    lbl_y = marg_y0 + marg_h + 10.5
    grid_y0 = lbl_y + 4.5
    grid_h = max(60.0, h - grid_y0 - 11.0)
    col_w = grid_w / float(n_c)
    row_h = grid_h / float(max(1, n_disp))

    cr.set_font_size(7.4)
    cr.set_source_rgba(0.66, 0.76, 0.90, 0.78)
    cr.move_to(6, marg_y0 + 13)
    cr.show_text("A_vert")

    for c in range(n_c):
        cx0 = pad_l + c * col_w
        cnt = int(a_vert[c]) if c < len(a_vert) else 0
        frac = min(1.0, cnt / float(max(1, n_t)))
        bh = max(2.0, frac * (marg_h - 3.0)) if cnt > 0 else 1.5
        is_hot_c = c in hot_col_map
        if is_hot_c:
            sev = hot_col_map[c]["severity"]
            col = (0.96, 0.25, 0.37) if sev == "WARNING" else (0.96, 0.65, 0.08)
        else:
            col = (0.22, 0.74, 0.97)
        cr.set_source_rgba(col[0], col[1], col[2], 0.85 if is_hot_c else 0.45)
        cr.rectangle(cx0 + 4.0, marg_y0 + marg_h - bh, max(4.0, col_w - 8.0), bh)
        cr.fill()

        # Numeric count centered above bar
        cr.set_font_size(7.6)
        cr.set_source_rgba(1.0, 0.98, 1.0, 0.92 if is_hot_c else 0.72)
        c_txt = f"{cnt}"
        cr.move_to(cx0 + col_w * 0.5 - len(c_txt) * 2.3, marg_y0 + marg_h - bh - 2.0)
        cr.show_text(c_txt)

        # Channel header label
        code = RF_BANDS[c][0]
        cr.set_font_size(7.8)
        if is_hot_c:
            cr.set_source_rgb(*col)
            hdr_t = f"*{code}"
        else:
            cr.set_source_rgba(0.78, 0.87, 0.98, 0.84)
            hdr_t = code
        cr.move_to(cx0 + col_w * 0.5 - len(hdr_t) * 2.4, lbl_y)
        cr.show_text(hdr_t)

    # ---- Left Center: Time x Channel Matrix Cells a(t, c) + I_tau(t, c) Outlines ----
    cr.set_source_rgba(0.038, 0.050, 0.088, 0.92)
    cr.rectangle(pad_l, grid_y0, grid_w, grid_h)
    cr.fill()

    for r_i in range(n_disp):
        ry = grid_y0 + r_i * row_h
        row_vals = disp_rows[r_i]
        row_ind = disp_ind[r_i]
        meta_r = disp_meta[r_i]
        orig_idx = int(meta_r.get("idx", r_i))
        wid = str(meta_r.get("wave_id") or f"W{orig_idx+1}")
        short_w = wid.replace("WAVE-", "W").replace("WAVE", "W")[:6]
        is_burst = orig_idx in hot_burst_map

        # Left time/wave label
        cr.set_font_size(7.6)
        if is_burst:
            hb_col = (0.96, 0.25, 0.37) if hot_burst_map[orig_idx]["severity"] == "WARNING" else (0.96, 0.65, 0.08)
            cr.set_source_rgb(*hb_col)
        else:
            cr.set_source_rgba(0.68, 0.78, 0.92, 0.78)
        cr.move_to(5, ry + min(row_h * 0.68, row_h - 2.0))
        cr.show_text(short_w)

        for c in range(n_c):
            cx0 = pad_l + c * col_w
            val = float(row_vals[c])
            hot = bool(row_ind[c])
            r, g, b = _thermal_rgb(val)
            cr.set_source_rgb(r, g, b)
            cr.rectangle(cx0 + 1.0, ry + 1.0, max(2.0, col_w - 2.0), max(2.0, row_h - 2.0))
            cr.fill()
            if hot:
                cr.set_source_rgba(1.0, 0.96, 0.98, 0.72)
                cr.set_line_width(0.85)
                cr.rectangle(cx0 + 1.4, ry + 1.4, max(1.0, col_w - 2.8), max(1.0, row_h - 2.8))
                cr.stroke()
            if row_h >= 12.5 and col_w >= 26.0 and (hot or val >= 0.20):
                cr.set_font_size(7.2)
                lum = 0.299 * r + 0.587 * g + 0.114 * b
                cr.set_source_rgb(0.04, 0.05, 0.08) if lum > 0.58 else cr.set_source_rgba(0.98, 0.99, 1.0, 0.92)
                v_txt = f"{val:.2f}"[1:] if val < 1.0 else "1.0"
                cr.move_to(cx0 + col_w * 0.5 - len(v_txt) * 2.1, ry + row_h * 0.66)
                cr.show_text(v_txt)

        # Right marginal horizontal burst bar A_tau^horiz(t)
        h_cnt = int(disp_horiz[r_i]) if r_i < len(disp_horiz) else 0
        bar_x0 = pad_l + grid_w + 5.0
        bar_max_w = horiz_margin_w - 24.0
        bw = max(2.0, (h_cnt / float(n_c)) * bar_max_w) if h_cnt > 0 else 1.5
        if is_burst:
            hb_col = (0.96, 0.25, 0.37) if hot_burst_map[orig_idx]["severity"] == "WARNING" else (0.96, 0.65, 0.08)
            cr.set_source_rgba(hb_col[0], hb_col[1], hb_col[2], 0.88)
        else:
            cr.set_source_rgba(0.22, 0.74, 0.97, 0.50)
        cr.rectangle(bar_x0, ry + 2.0, bw, max(2.0, row_h - 4.0))
        cr.fill()
        cr.set_font_size(7.4)
        cr.set_source_rgba(1.0, 0.96, 0.98, 0.92 if is_burst else 0.70)
        cr.move_to(bar_x0 + bar_max_w + 3.0, ry + min(row_h * 0.68, row_h - 2.0))
        cr.show_text(f"{h_cnt}/{n_c}")

        # Highlight entire horizontal burst row with crisp bright frame
        if is_burst:
            hb_col = (0.96, 0.25, 0.37) if hot_burst_map[orig_idx]["severity"] == "WARNING" else (0.96, 0.65, 0.08)
            cr.set_source_rgba(hb_col[0], hb_col[1], hb_col[2], 0.92)
            cr.set_line_width(1.3)
            cr.rectangle(pad_l + 0.5, ry + 0.5, grid_w - 1.0, row_h - 1.0)
            cr.stroke()

    # Highlight vertical hot columns with crisp vertical lock brackets
    for c, vc in hot_col_map.items():
        vcol = (0.96, 0.25, 0.37) if vc["severity"] == "WARNING" else (0.96, 0.65, 0.08)
        cx0 = pad_l + c * col_w
        cr.set_source_rgba(vcol[0], vcol[1], vcol[2], 0.88)
        cr.set_line_width(1.3)
        cr.set_dash([3.0, 2.0])
        cr.rectangle(cx0 + 0.5, grid_y0 + 0.5, col_w - 1.0, grid_h - 1.0)
        cr.stroke()
        cr.set_dash([])

    cr.set_font_size(7.4)
    cr.set_source_rgba(0.66, 0.76, 0.90, 0.76)
    cr.move_to(pad_l + grid_w + 4.0, lbl_y)
    cr.show_text("A_hor")

    # ---- Right Pane: Exact Multi-tau Superlevel Survival Curve A_tau^2D(a) & K_phi Readout ----
    rx0 = split_x + 8.0
    rw = max(110.0, w - rx0 - 12.0)
    curve_y0 = 36.0
    curve_h = max(56.0, (h - 46.0) * 0.46)
    curve_y1 = curve_y0 + curve_h

    cr.set_font_size(8.0)
    cr.set_source_rgba(0.78, 0.88, 1.0, 0.90)
    cr.move_to(rx0, 31.0)
    cr.show_text(f"A_tau^2D SURVIVAL  |  K2={float(mat.get('k_phi2') or 0.0):.3f}")

    cr.set_source_rgba(0.038, 0.050, 0.088, 0.92)
    cr.rectangle(rx0, curve_y0, rw, curve_h)
    cr.fill()

    # Grid lines inside survival curve
    cr.set_line_width(0.7)
    for frac in (0.25, 0.50, 0.75):
        gy = curve_y0 + frac * curve_h
        cr.set_source_rgba(0.85, 0.92, 1.0, 0.08)
        cr.move_to(rx0, gy)
        cr.line_to(rx0 + rw, gy)
        cr.stroke()

    # Exact sorted-knot step survival curve bar{A}_t(a) = |{a_i > t}| / M
    flat_vals = sorted(float(v) for row in rows_chron for v in row)
    total_m = max(1, len(flat_vals))
    step_pts: list[tuple[float, float]] = [(0.0, 1.0)]
    for idx_k, kv in enumerate(flat_vals):
        frac_before = float(total_m - idx_k) / float(total_m)
        frac_after = float(total_m - idx_k - 1) / float(total_m)
        step_pts.append((kv, frac_before))
        step_pts.append((kv, frac_after))
    step_pts.append((1.0, 0.0))

    # Translucent shaded integral area under A_tau^2D curve
    import cairo as _cairo

    s_grad = _cairo.LinearGradient(rx0, curve_y0, rx0 + rw, curve_y1)
    s_grad.add_color_stop_rgba(0.0, 0.22, 0.74, 0.97, 0.34)
    s_grad.add_color_stop_rgba(1.0, 0.93, 0.29, 0.60, 0.42)
    cr.new_path()
    cr.move_to(rx0, curve_y1)
    for tx, ty in step_pts:
        cr.line_to(rx0 + tx * rw, curve_y1 - ty * (curve_h - 4.0))
    cr.line_to(rx0 + rw, curve_y1)
    cr.close_path()
    cr.set_source(s_grad)
    cr.fill()

    # Crisp neon Pink survival trace
    cr.set_source_rgba(0.93, 0.29, 0.60, 0.96)
    cr.set_line_width(1.6)
    for idx_p, (tx, ty) in enumerate(step_pts):
        px = rx0 + tx * rw
        py = curve_y1 - ty * (curve_h - 4.0)
        if idx_p == 0:
            cr.move_to(px, py)
        else:
            cr.line_to(px, py)
    cr.stroke()

    # Live active tau vertical cursor + readout dot
    tau_f = max(0.01, min(0.99, float(tau)))
    cur_x = rx0 + tau_f * rw
    cur_frac = float(mat.get("a_tau_2d_frac") or 0.0)
    cur_y = curve_y1 - cur_frac * (curve_h - 4.0)
    cr.set_source_rgba(0.96, 0.65, 0.08, 0.85)
    cr.set_line_width(1.1)
    cr.set_dash([3.0, 3.0])
    cr.move_to(cur_x, curve_y0)
    cr.line_to(cur_x, curve_y1)
    cr.stroke()
    cr.set_dash([])
    cr.set_source_rgb(0.96, 0.65, 0.08)
    cr.arc(cur_x, cur_y, 3.4, 0.0, 2.0 * math.pi)
    cr.fill()

    cr.set_source_rgba(0.85, 0.92, 1.0, 0.16)
    cr.set_line_width(1.0)
    cr.rectangle(rx0 + 0.5, curve_y0 + 0.5, rw - 1.0, curve_h - 1.0)
    cr.stroke()

    # Bottom right: Multi-tau sweep + Active Vertical/Horizontal Cluster Diagnostics
    info_y = curve_y1 + 13.0
    cr.set_font_size(7.6)
    cr.set_source_rgba(0.70, 0.80, 0.92, 0.85)
    sweep_txt = "  ".join(f"{s['tau']:.2f}:{s['a_tau_2d']}" for s in (mat.get("multi_tau_sweep") or [])[:5])
    cr.move_to(rx0, info_y)
    cr.show_text(f"SWEEP  {sweep_txt}")

    info_y += 13.0
    cr.set_source_rgba(0.35, 0.80, 1.0, 0.92)
    cr.move_to(rx0, info_y)
    cr.show_text(
        f"A_tau={mat.get('a_tau_2d')}/{n_t * n_c} ({cur_frac * 100.0:.0f}%)  "
        f"K1={float(mat.get('k_phi1') or 0.0):.2f}  K4r={float(mat.get('k_phi4_root') or 0.0):.2f}"
    )

    info_y += 13.0
    v_cols = mat.get("vertical_hot_columns") or []
    if v_cols:
        cr.set_source_rgba(0.96, 0.65, 0.08, 0.96)
        v_str = ", ".join(f"{v['channel']}({v['count']}/{n_t})" for v in v_cols[:3])
        cr.move_to(rx0, info_y)
        cr.show_text(f"VERT COL:  {v_str}")
    else:
        cr.set_source_rgba(0.55, 0.66, 0.80, 0.78)
        cr.move_to(rx0, info_y)
        cr.show_text("VERT COL:  none (quiet bands)")

    info_y += 12.0
    h_bursts = mat.get("horizontal_hot_bursts") or []
    if h_bursts:
        cr.set_source_rgba(0.93, 0.29, 0.60, 0.98)
        h_str = ", ".join(
            f"{str(b['wave_id']).replace('WAVE-', 'W')}({b['hot_channels_count']}/{n_c})" for b in h_bursts[-3:]
        )
        cr.move_to(rx0, info_y)
        cr.show_text(f"HORIZ SHK: {h_str}")
    else:
        cr.set_source_rgba(0.55, 0.66, 0.80, 0.78)
        cr.move_to(rx0, info_y)
        cr.show_text("HORIZ SHK: none (steady stream)")

    info_y += 12.0
    bb = mat.get("bounceback") if isinstance(mat.get("bounceback"), Mapping) else {}
    bb_st = str(bb.get("status") or "STANDBY")
    if int(bb.get("measured_count") or 0) > 0:
        d_mean = float(bb.get("mean_delta_bb") or 0.0)
        t_mean = bb.get("mean_t_bb")
        t_str = f"Tbb={t_mean:.1f}" if t_mean is not None else "Tbb=inf"
        scars = list((bb.get("scarred_channel_counts") or {}).keys())[:2]
        scar_str = f" [{','.join(scars)}]" if scars else ""
        if bb_st in ("PHASE_DRIFT", "SCARRED"):
            cr.set_source_rgba(0.96, 0.25, 0.37, 0.98)
        elif bb_st == "SUPPRESSED":
            cr.set_source_rgba(0.96, 0.65, 0.08, 0.96)
        else:
            cr.set_source_rgba(0.16, 0.82, 0.45, 0.96)
        cr.move_to(rx0, info_y)
        cr.show_text(f"BOUNCE:    {bb_st} d={d_mean:+.2f} {t_str}{scar_str}")
    elif int(bb.get("pending_count") or 0) > 0:
        cr.set_source_rgba(0.96, 0.65, 0.08, 0.92)
        cr.move_to(rx0, info_y)
        cr.show_text("BOUNCE:    PENDING post-shock waves")
    else:
        cr.set_source_rgba(0.55, 0.66, 0.80, 0.72)
        cr.move_to(rx0, info_y)
        cr.show_text("BOUNCE:    STANDBY (no shocks yet)")


# ---------------------------------------------------------------------------
# Model-Agnostic Anomaly Field Analyst & Halbwachs Bounded Self-Evolving Policy
# ---------------------------------------------------------------------------

ANOMALY_ANALYST_SYSTEM_PROMPT: str = """You are a model-agnostic anomaly field analyst inspecting a time-channel matrix A[t,c] in [0,1], unified functional A_tau(phi)=sum phi(t,c)*1[A(t,c)>tau_c], and post-shock Bounceback metrics (Delta_bb=mu_post-mu_pre, T_bb recovery steps, local channel scars, ratcheting).
Channels: TX, HTML, API, ASSET, 3P, TAINT, AI, XRAY.
Classify VerticalColumns (steady_carrier|intermittent|noise) and HorizontalBursts (broadband_shock|level_shift|artifact), then propose a conservative PolicyUpdate for the NEXT window (pre-delay: global_tau in [0.05,0.75] max +/-0.08, optional per_channel_tau, M/R in [2,12], K in [2,6], intensity_min in [0,4]).
Bounceback policy rule: tighten detection (slightly lower tau or per-channel tau_c) on shocks leaving scars, phase drift, or ratcheting; relax slightly only when shocks bounce back fast and clean (ELASTIC_CLEAN).
Return ONLY concise valid JSON:
{"Summary":"1 sentence","VerticalColumns":[{"channel":"3P","classification":"steady_carrier","recommendation":"..."}],"HorizontalBursts":[{"wave_id":"W5","classification":"broadband_shock","recommendation":"..."}],"PolicyUpdate":{"global_tau":0.12,"per_channel_tau":{},"M":3,"R":3,"K":3,"intensity_min":0.0,"rationale":"short reason"},"Notes":"short note"}"""


def _now_utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """Robustly parse a JSON object from raw or markdown-fenced LLM output."""
    txt = str(raw_text or "").strip()
    if not txt:
        return None
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", txt, re.DOTALL | re.IGNORECASE)
    if m:
        txt = m.group(1).strip()
    try:
        parsed = json.loads(txt)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass
    s = txt.find("{")
    e = txt.rfind("}")
    if s >= 0 and e > s:
        try:
            parsed = json.loads(txt[s : e + 1])
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            return None
    return None


def build_anomaly_analyst_prompts(
    mat_res: Mapping[str, Any],
    policy: Mapping[str, Any],
) -> tuple[str, str, dict[str, Any]]:
    """Build compact model-agnostic (system_prompt, user_prompt, payload) for any frontier or local LLM."""
    mat_rows = list(mat_res.get("matrix") or [])[-8:]
    meta_rows = list(mat_res.get("row_meta") or [])[-8:]
    compact_rows = [
        [meta_rows[i]["wave_id"] if i < len(meta_rows) else f"W{i+1}", [round(float(x), 2) for x in mat_rows[i]]]
        for i in range(len(mat_rows))
    ]
    v_cands = [
        {"ch": v["channel"], "cnt": v["count"], "run": v["longest_run"], "mean": round(float(v["mean_hot_score"]), 2)}
        for v in (mat_res.get("vertical_hot_columns") or [])
    ]
    h_cands = [
        {"wid": h["wave_id"], "cnt": h["hot_channels_count"], "S": round(float(h.get("row_intensity") or 0.0), 2), "pk": round(float(h["peak_score"]), 2), "chs": h["hot_channels"]}
        for h in (mat_res.get("horizontal_hot_bursts") or [])
    ]
    bb = mat_res.get("bounceback") if isinstance(mat_res.get("bounceback"), Mapping) else {}
    bb_events_compact = [
        {
            "wid": e.get("wave_id"),
            "cls": e.get("elasticity_class"),
            "d_bb": e.get("delta_bb"),
            "t_bb": e.get("time_to_bounceback"),
            "scars": [s.get("channel") for s in (e.get("scarred_channels") or [])][:4],
        }
        for e in (bb.get("events") or [])[-4:]
    ]
    payload = {
        "T": int(mat_res.get("rows") or 0),
        "C": int(mat_res.get("cols") or len(RF_BANDS)),
        "policy": {
            "global_tau": float(policy.get("global_tau", 0.12)),
            "per_channel_tau": dict(policy.get("per_channel_tau") or {}),
            "M": int(policy.get("M", DEFAULT_VERT_PERSIST_N)),
            "R": policy.get("R", DEFAULT_VERT_PERSIST_N),
            "K": int(policy.get("K", DEFAULT_HORIZ_BURST_K)),
            "intensity_min": float(policy.get("intensity_min", 0.0)),
        },
        "A2D": int(mat_res.get("a_tau_2d") or 0),
        "K2": round(float(mat_res.get("k_phi2") or 0.0), 3),
        "A_vert": list(mat_res.get("a_tau_vert") or []),
        "A_horiz": list(mat_res.get("a_tau_horiz") or []),
        "vert_cols": v_cands,
        "horiz_bursts": h_cands,
        "drifts": list(mat_res.get("diagonal_drifts") or []),
        "bounceback": {
            "status": bb.get("status", "STANDBY"),
            "mean_d_bb": bb.get("mean_delta_bb"),
            "mean_t_bb": bb.get("mean_t_bb"),
            "ratchet": bb.get("ratchet_delta"),
            "ratcheting_up": bool(bb.get("ratcheting_up", False)),
            "scarred_ch": bb.get("scarred_channel_counts") or {},
            "events": bb_events_compact,
        },
        "slice": compact_rows,
    }
    user_prompt = (
        "Analyze this anomaly matrix window and return ONLY concise JSON matching the schema.\n"
        f"WINDOW={json.dumps(payload, separators=(',', ':'), ensure_ascii=True)}"
    )
    return (ANOMALY_ANALYST_SYSTEM_PROMPT, user_prompt, payload)


def clamp_policy_update(
    current_policy: Mapping[str, Any],
    proposed: Mapping[str, Any] | None,
) -> tuple[dict[str, Any], list[str]]:
    """Halbwachs bounded policy clamp preventing self-blinding thresholds or erratic single-step jumps."""
    cur_tau = float(current_policy.get("global_tau", 0.12))
    cur_per = dict(current_policy.get("per_channel_tau") or {})
    cur_m = int(current_policy.get("M", DEFAULT_VERT_PERSIST_N))
    cur_r = current_policy.get("R", DEFAULT_VERT_PERSIST_N)
    cur_k = int(current_policy.get("K", DEFAULT_HORIZ_BURST_K))
    cur_smin = float(current_policy.get("intensity_min", 0.0))

    prop = proposed if isinstance(proposed, Mapping) else {}
    clamps: list[str] = []

    # 1. Global tau: hard bounds [0.05, 0.75], max incremental delta +/- 0.08 per window
    raw_tau = prop.get("global_tau", cur_tau)
    try:
        req_tau = float(raw_tau)
    except (TypeError, ValueError):
        req_tau = cur_tau
    bounded_tau = max(0.05, min(0.75, req_tau))
    step_tau = max(cur_tau - 0.08, min(cur_tau + 0.08, bounded_tau))
    if abs(step_tau - req_tau) > 1e-6:
        clamps.append(f"global_tau clamped {req_tau:.3f}->{step_tau:.3f}")

    # 2. Per-channel tau_c overrides: hard bounds [0.05, 0.80], max +/- 0.12 delta from prior channel floor
    new_per = dict(cur_per)
    code_by_idx = {str(i): code for i, (code, _) in enumerate(RF_BANDS)}
    valid_codes = {code.upper(): code for code, _ in RF_BANDS}
    prop_per = prop.get("per_channel_tau")
    if isinstance(prop_per, Mapping):
        for k, v in prop_per.items():
            ks = str(k or "").strip().upper()
            canon_k = code_by_idx.get(ks) or valid_codes.get(ks)
            if not canon_k:
                continue
            if v is None:
                new_per.pop(canon_k, None)
                continue
            try:
                rv = float(v)
            except (TypeError, ValueError):
                continue
            prior_c = float(cur_per.get(canon_k, cur_tau))
            bv = max(0.05, min(0.80, rv))
            sv = max(prior_c - 0.12, min(prior_c + 0.12, bv))
            if abs(sv - rv) > 1e-6:
                clamps.append(f"tau[{canon_k}] clamped {rv:.3f}->{sv:.3f}")
            new_per[canon_k] = round(sv, 4)

    # 3. Persistence M & R: [2, 12], max step +/- 2 per window
    try:
        req_m = int(prop.get("M", cur_m))
    except (TypeError, ValueError):
        req_m = cur_m
    new_m = max(2, min(12, max(cur_m - 2, min(cur_m + 2, req_m))))
    if new_m != req_m:
        clamps.append(f"M clamped {req_m}->{new_m}")

    req_r_raw = prop.get("R", cur_r)
    if req_r_raw is None:
        new_r: int | None = None
    else:
        try:
            req_r = int(req_r_raw)
        except (TypeError, ValueError):
            req_r = int(cur_r) if cur_r is not None else new_m
        base_r = int(cur_r) if cur_r is not None else new_m
        new_r = max(2, min(12, max(base_r - 2, min(base_r + 2, req_r))))
        if new_r != req_r:
            clamps.append(f"R clamped {req_r}->{new_r}")

    # 4. Burst width K: [2, 6], max step +/- 1 per window
    try:
        req_k = int(prop.get("K", cur_k))
    except (TypeError, ValueError):
        req_k = cur_k
    new_k = max(2, min(6, max(cur_k - 1, min(cur_k + 1, req_k))))
    if new_k != req_k:
        clamps.append(f"K clamped {req_k}->{new_k}")

    # 5. Row intensity floor S_min: [0.0, 4.0], max step +/- 0.50 per window
    try:
        req_s = float(prop.get("intensity_min", cur_smin))
    except (TypeError, ValueError):
        req_s = cur_smin
    new_s = max(0.0, min(4.0, max(cur_smin - 0.50, min(cur_smin + 0.50, req_s))))
    if abs(new_s - req_s) > 1e-6:
        clamps.append(f"intensity_min clamped {req_s:.2f}->{new_s:.2f}")

    next_policy = {
        "global_tau": round(step_tau, 4),
        "per_channel_tau": new_per,
        "M": int(new_m),
        "R": new_r,
        "K": int(new_k),
        "intensity_min": round(new_s, 4),
    }
    return (next_policy, clamps)


def _deterministic_policy_analysis(
    mat_res: Mapping[str, Any],
    policy: Mapping[str, Any],
) -> dict[str, Any]:
    """Zero-token deterministic fallback analyst when offline or when `use_live_llm=False`."""
    cur_tau = float(policy.get("global_tau", 0.12))
    cur_m = int(policy.get("M", DEFAULT_VERT_PERSIST_N))
    cur_r = policy.get("R", DEFAULT_VERT_PERSIST_N)
    cur_k = int(policy.get("K", DEFAULT_HORIZ_BURST_K))
    cur_s = float(policy.get("intensity_min", 0.0))
    frac = float(mat_res.get("a_tau_2d_frac") or 0.0)
    v_cols = list(mat_res.get("vertical_hot_columns") or [])
    h_bursts = list(mat_res.get("horizontal_hot_bursts") or [])

    prop_tau = cur_tau
    prop_per: dict[str, float] = {}
    rationale_bits: list[str] = []

    if frac > 0.45:
        prop_tau = round(cur_tau + 0.04, 4)
        rationale_bits.append(f"elevated 2D active fraction ({frac*100:.0f}%) -> raise global tau +0.04")
    elif frac < 0.03 and int(mat_res.get("rows") or 0) >= 4:
        prop_tau = round(max(0.08, cur_tau - 0.02), 4)
        rationale_bits.append("near-zero activity -> tighten sensitivity -0.02")

    v_out: list[dict[str, Any]] = []
    for vc in v_cols:
        mean_s = float(vc.get("mean_hot_score") or 0.0)
        cls = "steady_carrier" if float(vc.get("duty_cycle") or 0.0) >= 0.75 else "intermittent"
        if cls == "steady_carrier" and mean_s < 0.45:
            prop_per[str(vc["channel"])] = round(min(0.65, cur_tau + 0.06), 4)
            rec = "Mild persistent floor; nudge per-channel tau slightly upward to suppress low-grade chatter."
        else:
            rec = "True persistent hot column; preserve strict detection floor and monitor source."
        v_out.append({"channel": vc["channel"], "classification": cls, "recommendation": rec})

    h_out: list[dict[str, Any]] = []
    for hb in h_bursts:
        peak = float(hb.get("peak_score") or 0.0)
        bb_h = hb.get("bounceback") if isinstance(hb.get("bounceback"), Mapping) else {}
        bb_cls = str(bb_h.get("elasticity_class") or "")
        cls = "broadband_shock" if peak >= 0.60 else "level_shift"
        if bb_cls == "PHASE_CHANGE":
            rec = "Post-shock phase change (unrecovered drift); tighten detection floor and investigate source."
        elif bb_cls == "DIRTY_RESIDUE":
            sc_list = ",".join(str(x) for x in (bb_h.get("scarred_channels") or []))
            rec = f"Dirty transient leaving local channel scars ({sc_list or 'slow recovery'}); keep channel thresholds tight."
        elif bb_cls == "ELASTIC_CLEAN":
            rec = "Clean elastic transient (fast full bounceback); avoid over-tightening on benign brief spikes."
        elif cls == "broadband_shock":
            rec = "Confirmed multi-band shock; keep K sharp for immediate Halbwachs containment."
        else:
            rec = "Low-amplitude multi-band shift; consider small intensity_min floor."
        h_out.append({"wave_id": hb["wave_id"], "classification": cls, "recommendation": rec})

    # Metric 10: Bounceback-aware policy feedback (strict on scars/ratcheting, looser on clean elastic bursts)
    bb = mat_res.get("bounceback") if isinstance(mat_res.get("bounceback"), Mapping) else {}
    bb_measured = int(bb.get("measured_count") or 0)
    bb_phase = int(bb.get("phase_change_count") or 0)
    bb_elastic = int(bb.get("elastic_count") or 0)
    bb_ratchet = bool(bb.get("ratcheting_up", False))
    bb_scars = bb.get("scarred_channel_counts") if isinstance(bb.get("scarred_channel_counts"), Mapping) else {}

    if bb_phase > 0 or bb_ratchet:
        prop_tau = round(max(0.06, prop_tau - 0.03), 4)
        rationale_bits.append(
            f"bounceback phase-drift/ratchet (d_ratchet={float(bb.get('ratchet_delta') or 0.0):+.2f}) -> tighten global tau -0.03"
        )
    elif bb_scars:
        cur_per = dict(policy.get("per_channel_tau") or {})
        for ch_code in list(bb_scars.keys())[:3]:
            base_c = float(cur_per.get(ch_code, prop_tau))
            prop_per[str(ch_code)] = round(max(0.06, base_c - 0.04), 4)
        rationale_bits.append(f"local bounceback scars on {','.join(list(bb_scars.keys())[:3])} -> tighten per-channel tau_c -0.04")
    elif bb_measured >= 2 and bb_elastic == bb_measured and frac > 0.20:
        prop_tau = round(min(0.75, prop_tau + 0.02), 4)
        rationale_bits.append("all measured shocks bounced back ELASTIC_CLEAN -> relax global tau +0.02 to reduce alert fatigue")

    if not rationale_bits:
        rationale_bits.append("current tau, M/R, and K cleanly separate baseline from anomalies; hold steady")

    summary = (
        f"Window ({mat_res.get('rows', 0)}x{mat_res.get('cols', 8)}, K_phi2={float(mat_res.get('k_phi2') or 0.0):.3f}, "
        f"BB={bb.get('status', 'STANDBY')}): "
        f"{len(v_cols)} vertical hot column(s) and {len(h_bursts)} horizontal burst(s) detected."
    )
    return {
        "Summary": summary,
        "VerticalColumns": v_out,
        "HorizontalBursts": h_out,
        "PolicyUpdate": {
            "global_tau": prop_tau,
            "per_channel_tau": prop_per,
            "M": cur_m,
            "R": cur_r,
            "K": cur_k,
            "intensity_min": cur_s,
            "rationale": "; ".join(rationale_bits),
        },
        "Notes": "Deterministic 0-token statistical analyst fallback (pre-delay enforced).",
    }


def run_anomaly_analyst_llm(
    mat_res: Mapping[str, Any],
    policy: Mapping[str, Any],
    *,
    model_spec: str = "ollama/gemma4:e4b",
    use_live_llm: bool = True,
    timeout_s: float = 60.0,
) -> dict[str, Any]:
    """Run the model-agnostic Anomaly Field Analyst (any OpenAI-compat/Ollama LLM or 0-tok fallback)."""
    sys_prompt, user_prompt, payload = build_anomaly_analyst_prompts(mat_res, policy)
    t0 = time.perf_counter()
    mode = "deterministic_fallback_0tok"
    raw_content = ""
    parsed: dict[str, Any] | None = None
    analyst_a_tau: int | None = None
    analyst_phi4: float | None = None
    error_note = ""

    if use_live_llm:
        try:
            from .burp_engines import resolve_target_endpoint
            from .gateway import extract_openai_first_token_simplex

            v1_base, api_model, bkind = resolve_target_endpoint(model_spec)
            if bkind != "agy_cli":
                req_body = json.dumps(
                    {
                        "model": api_model,
                        "messages": [
                            {"role": "system", "content": sys_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        "stream": False,
                        "logprobs": True,
                        "top_logprobs": 6,
                        "reasoning_effort": "none",
                        "temperature": 0.0,
                        "max_tokens": 380,
                    }
                ).encode("utf-8")
                req = urllib.request.Request(
                    f"{v1_base}/chat/completions",
                    data=req_body,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                    resp_doc = json.loads(resp.read(1_000_000).decode("utf-8", errors="replace"))
                choices = resp_doc.get("choices") or []
                raw_content = str(((choices[0].get("message") or {}).get("content") or "") if choices else "").strip()
                met = extract_openai_first_token_simplex(resp_doc, tau=float(policy.get("global_tau", 0.12)))
                analyst_a_tau = int(met.get("a_tau") or 0)
                analyst_phi4 = round(float(met.get("phi4") or 0.0), 4)
                parsed = _extract_json_object(raw_content)
                if parsed is not None:
                    mode = "live_llm_analyst"
                else:
                    error_note = "LLM response did not contain valid JSON; fell back to deterministic analyst."
        except Exception as exc:
            error_note = f"Live LLM analyst unavailable ({exc}); used 0-token deterministic fallback."

    if parsed is None:
        parsed = _deterministic_policy_analysis(mat_res, policy)

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    prop_update = parsed.get("PolicyUpdate") if isinstance(parsed.get("PolicyUpdate"), Mapping) else {}
    clamped_policy, clamp_notes = clamp_policy_update(policy, prop_update)

    return {
        "ok": True,
        "contract": ANOMALY_POLICY_CONTRACT,
        "mode": mode,
        "model": model_spec if mode == "live_llm_analyst" else "deterministic-0tok",
        "latency_ms": elapsed_ms,
        "analyst_a_tau": analyst_a_tau,
        "analyst_phi4": analyst_phi4,
        "error_note": error_note,
        "summary": str(parsed.get("Summary") or ""),
        "vertical_columns": list(parsed.get("VerticalColumns") or []),
        "horizontal_bursts": list(parsed.get("HorizontalBursts") or []),
        "notes": str(parsed.get("Notes") or ""),
        "proposed_policy": dict(prop_update),
        "clamped_policy": clamped_policy,
        "clamp_notes": clamp_notes,
        "window_T": payload["T"],
        "window_C": payload["C"],
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }


class AnomalyPolicyManager:
    """Thread-safe self-evolving detection policy ledger with pre(policy) delay, shadow mode, SHA-384, and rollback."""

    def __init__(
        self,
        *,
        global_tau: float = 0.12,
        m_persist: int = DEFAULT_VERT_PERSIST_N,
        r_consec: int | None = DEFAULT_VERT_PERSIST_N,
        k_burst: int = DEFAULT_HORIZ_BURST_K,
        intensity_min: float = 0.0,
        shadow_mode: bool = False,
    ) -> None:
        self._lock = threading.Lock()
        self._version: int = 1
        self._shadow_mode: bool = bool(shadow_mode)
        self._policy: dict[str, Any] = {
            "global_tau": round(max(0.01, min(0.95, float(global_tau))), 4),
            "per_channel_tau": {},
            "M": max(2, int(m_persist)),
            "R": max(2, int(r_consec)) if r_consec is not None else None,
            "K": max(2, min(6, int(k_burst))),
            "intensity_min": round(max(0.0, float(intensity_min)), 4),
        }
        self._history: list[dict[str, Any]] = [self._seal_entry("init", None, dict(self._policy), "Initial agnostic baseline policy.", [])]
        self._shadow_log: list[dict[str, Any]] = []
        self._latest_analysis: dict[str, Any] | None = None

    @property
    def shadow_mode(self) -> bool:
        with self._lock:
            return self._shadow_mode

    def set_shadow_mode(self, on: bool) -> bool:
        with self._lock:
            self._shadow_mode = bool(on)
            return self._shadow_mode

    def shadow_log(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._shadow_log)

    def _seal_entry(
        self,
        event: str,
        pre_policy: Mapping[str, Any] | None,
        post_policy: Mapping[str, Any],
        rationale: str,
        clamp_notes: Sequence[str],
        *,
        model: str = "system",
    ) -> dict[str, Any]:
        body = {
            "contract": ANOMALY_POLICY_CONTRACT,
            "version": self._version,
            "ts": _now_utc_iso(),
            "event": event,
            "model": model,
            "pre_policy": dict(pre_policy) if isinstance(pre_policy, Mapping) else None,
            "policy": dict(post_policy),
            "rationale": str(rationale or ""),
            "clamp_notes": list(clamp_notes),
        }
        body["sha384"] = canonical_sha384(body)
        return body

    def current(self) -> dict[str, Any]:
        with self._lock:
            out = dict(self._policy)
            out["per_channel_tau"] = dict(self._policy.get("per_channel_tau") or {})
            out["version"] = self._version
            out["shadow_mode"] = self._shadow_mode
            out["shadow_proposals_count"] = len(self._shadow_log)
            out["sha384"] = self._history[-1]["sha384"]
            return out

    def history(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._history)

    def latest_analysis(self) -> dict[str, Any] | None:
        with self._lock:
            return dict(self._latest_analysis) if isinstance(self._latest_analysis, Mapping) else None

    def set_manual(
        self,
        *,
        global_tau: float | None = None,
        per_channel_tau: Mapping[Any, float] | None = None,
        m_persist: int | None = None,
        r_consec: int | None = None,
        k_burst: int | None = None,
        intensity_min: float | None = None,
        reason: str = "manual_operator_tuning",
    ) -> dict[str, Any]:
        with self._lock:
            pre = dict(self._policy)
            pre["per_channel_tau"] = dict(self._policy.get("per_channel_tau") or {})
            nxt = dict(pre)
            if global_tau is not None:
                nxt["global_tau"] = round(max(0.01, min(0.95, float(global_tau))), 4)
            if per_channel_tau is not None:
                vec_map: dict[str, float] = {}
                code_by_idx = {str(i): code for i, (code, _) in enumerate(RF_BANDS)}
                valid_codes = {code.upper(): code for code, _ in RF_BANDS}
                for k, v in per_channel_tau.items():
                    ks = str(k or "").strip().upper()
                    ck = code_by_idx.get(ks) or valid_codes.get(ks)
                    if ck and v is not None:
                        vec_map[ck] = round(max(0.01, min(0.95, float(v))), 4)
                nxt["per_channel_tau"] = vec_map
            if m_persist is not None:
                nxt["M"] = max(2, min(12, int(m_persist)))
            if r_consec is not None:
                nxt["R"] = max(2, min(12, int(r_consec)))
            if k_burst is not None:
                nxt["K"] = max(2, min(6, int(k_burst)))
            if intensity_min is not None:
                nxt["intensity_min"] = round(max(0.0, min(4.0, float(intensity_min))), 4)
            self._version += 1
            self._policy = nxt
            entry = self._seal_entry("manual_set", pre, nxt, reason, [], model="operator")
            self._history.append(entry)
            return entry

    def evolve(
        self,
        mat_res: Mapping[str, Any],
        *,
        model_spec: str = "ollama/gemma4:e4b",
        use_live_llm: bool = True,
        apply_update: bool = True,
        shadow_mode: bool | None = None,
    ) -> dict[str, Any]:
        cur_snap = self.current()
        eff_shadow = self._shadow_mode if shadow_mode is None else bool(shadow_mode)
        will_apply = bool(apply_update) and (not eff_shadow)
        analysis = run_anomaly_analyst_llm(mat_res, cur_snap, model_spec=model_spec, use_live_llm=use_live_llm)
        rationale = str((analysis.get("proposed_policy") or {}).get("rationale") or analysis.get("summary") or "")
        shadow_entry: dict[str, Any] | None = None
        with self._lock:
            self._latest_analysis = analysis
            pre = dict(self._policy)
            pre["per_channel_tau"] = dict(self._policy.get("per_channel_tau") or {})
            nxt = dict(analysis["clamped_policy"])
            if will_apply:
                self._version += 1
                self._policy = nxt
                entry = self._seal_entry(
                    "llm_evolve",
                    pre,
                    nxt,
                    rationale,
                    analysis.get("clamp_notes") or [],
                    model=str(analysis.get("model") or model_spec),
                )
                self._history.append(entry)
            else:
                shadow_entry = self._seal_entry(
                    "shadow_proposal",
                    pre,
                    nxt,
                    rationale,
                    analysis.get("clamp_notes") or [],
                    model=str(analysis.get("model") or model_spec),
                )
                shadow_entry["shadow_id"] = len(self._shadow_log) + 1
                self._shadow_log.append(shadow_entry)
                entry = shadow_entry
        return {
            "ok": True,
            "applied": will_apply,
            "shadow_logged": bool(shadow_entry is not None),
            "shadow_mode": eff_shadow,
            "analysis": analysis,
            "policy_entry": entry,
            "active_policy": self.current(),
        }

    def promote_shadow(self, index: int = -1) -> dict[str, Any]:
        """Promote a logged shadow-mode proposal into the live detection policy with pre(policy) + SHA-384."""
        with self._lock:
            if not self._shadow_log:
                return {"ok": False, "error": "No shadow proposals queued.", "active_policy": self.current()}
            try:
                prop_entry = self._shadow_log[int(index)]
            except IndexError:
                return {"ok": False, "error": f"Invalid shadow index {index}.", "active_policy": self.current()}
            pre = dict(self._policy)
            pre["per_channel_tau"] = dict(self._policy.get("per_channel_tau") or {})
            nxt = dict(prop_entry["policy"])
            nxt["per_channel_tau"] = dict(nxt.get("per_channel_tau") or {})
            self._version += 1
            self._policy = nxt
            entry = self._seal_entry(
                "shadow_promote",
                pre,
                nxt,
                f"Promoted shadow proposal #{prop_entry.get('shadow_id')} ({prop_entry.get('rationale', '')[:80]})",
                prop_entry.get("clamp_notes") or [],
                model=str(prop_entry.get("model") or "shadow"),
            )
            self._history.append(entry)
        return {"ok": True, "policy_entry": entry, "active_policy": self.current()}

    def rollback(self, steps: int = 1) -> dict[str, Any]:
        """Roll back to an earlier verified policy snapshot if evolution became too loose or too tight."""
        with self._lock:
            if len(self._history) <= 1:
                return {"ok": False, "error": "Already at initial baseline policy.", "active_policy": self.current()}
            target_idx = max(0, len(self._history) - 1 - max(1, int(steps)))
            target_pol = dict(self._history[target_idx]["policy"])
            target_pol["per_channel_tau"] = dict(target_pol.get("per_channel_tau") or {})
            pre = dict(self._policy)
            pre["per_channel_tau"] = dict(self._policy.get("per_channel_tau") or {})
            self._version += 1
            self._policy = target_pol
            entry = self._seal_entry(
                "rollback",
                pre,
                target_pol,
                f"Rolled back to policy v{self._history[target_idx]['version']}.",
                [],
                model="operator",
            )
            self._history.append(entry)
        return {"ok": True, "policy_entry": entry, "active_policy": self.current()}


# ---------------------------------------------------------------------------
# 16 Bit-Plane Boolean Raster Logic Operations (H1 Physical Wire vs H2 Logical AI)
# ---------------------------------------------------------------------------

def resolve_bitplane_opcode(opcode: int | str) -> int:
    """Resolve an integer opcode (0..15) or canonical mnemonic string to exact code 0..15."""
    if isinstance(opcode, bool):
        return 1 if opcode else 0
    if isinstance(opcode, int):
        if 0 <= opcode <= 15:
            return opcode
        raise ValueError(f"Bit-plane opcode must be in 0..15, got {opcode}")
    key = str(opcode or "").strip().upper().replace("-", "_").replace(" ", "_")
    if key.isdigit():
        val = int(key)
        if 0 <= val <= 15:
            return val
        raise ValueError(f"Bit-plane opcode must be in 0..15, got {val}")
    for code, spec in BITPLANE_OPCODES.items():
        if key == spec["name"]:
            return code
    if key in _BITPLANE_ALIASES:
        return _BITPLANE_ALIASES[key]
    raise ValueError(f"Unknown bit-plane Boolean opcode: {opcode!r}")


def apply_boolean_plane_op(
    src_ind: Sequence[Sequence[int | float | bool]],
    dst_ind: Sequence[Sequence[int | float | bool]],
    opcode: int | str,
) -> dict[str, Any]:
    """Apply exact plane-by-plane Boolean raster operation (0..15) over two 2D binary indicator matrices.

    Follows the canonical 16-op truth table over Source (H1: Physical Wire / Model A)
    and Destination (H2: Logical AI / Model B). Pure deterministic O(T*C), zero cloud tokens.
    """
    code = resolve_bitplane_opcode(opcode)
    spec = BITPLANE_OPCODES[code]
    fn = spec["fn"]

    n_rows = min(len(src_ind), len(dst_ind))
    if n_rows == 0:
        return {
            "opcode": code,
            "name": spec["name"],
            "expr": spec["expr"],
            "role": spec["role"],
            "rows": 0,
            "cols": 0,
            "mask": [],
            "active_count": 0,
            "total_cells": 0,
            "active_frac": 0.0,
            "per_channel_counts": [],
            "per_row_counts": [],
        }

    n_cols = min(len(src_ind[0]), len(dst_ind[0])) if n_rows > 0 else 0
    mask: list[list[int]] = []
    per_row: list[int] = []
    per_col: list[int] = [0] * n_cols
    active = 0

    for t in range(n_rows):
        s_row = src_ind[t]
        d_row = dst_ind[t]
        out_row: list[int] = []
        r_sum = 0
        for c in range(n_cols):
            sb = 1 if (c < len(s_row) and bool(s_row[c])) else 0
            db = 1 if (c < len(d_row) and bool(d_row[c])) else 0
            bit = int(fn(sb, db))
            out_row.append(bit)
            if bit:
                active += 1
                r_sum += 1
                per_col[c] += 1
        mask.append(out_row)
        per_row.append(r_sum)

    total_cells = n_rows * n_cols
    return {
        "opcode": code,
        "name": spec["name"],
        "expr": spec["expr"],
        "role": spec["role"],
        "rows": n_rows,
        "cols": n_cols,
        "mask": mask,
        "active_count": active,
        "total_cells": total_cells,
        "active_frac": round(active / float(max(1, total_cells)), 4),
        "per_channel_counts": per_col,
        "per_row_counts": per_row,
    }


def compute_epistemic_bitplane_algebra(
    h1_wire_ind: Sequence[Sequence[int | float | bool]],
    h2_ai_ind: Sequence[Sequence[int | float | bool]],
    *,
    selected_opcode: int | str = 6,
    channel_names: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Compute the full 16-op epistemic bit-plane algebra between H1 (Physical Wire) and H2 (Logical AI).

    Highlights the 4 flagship algebraic diagnostic masks:
      - Op 1  (H1 AND H2):      Corroborated Core
      - Op 2  (H1 AND ~H2):     Blind-Spot / Hidden-DOM Mask (on wire, missed by AI)
      - Op 4  (~H1 AND H2):     Pure Hallucination Mask (claimed by AI, absent on wire)
      - Op 6  (H1 XOR H2):      Symmetric 2D Discordance Field
    """
    sel_code = resolve_bitplane_opcode(selected_opcode)
    core = apply_boolean_plane_op(h1_wire_ind, h2_ai_ind, 1)
    blind = apply_boolean_plane_op(h1_wire_ind, h2_ai_ind, 2)
    h1_only = apply_boolean_plane_op(h1_wire_ind, h2_ai_ind, 3)
    halluc = apply_boolean_plane_op(h1_wire_ind, h2_ai_ind, 4)
    h2_only = apply_boolean_plane_op(h1_wire_ind, h2_ai_ind, 5)
    xor_diff = apply_boolean_plane_op(h1_wire_ind, h2_ai_ind, 6)
    union = apply_boolean_plane_op(h1_wire_ind, h2_ai_ind, 7)
    quiet = apply_boolean_plane_op(h1_wire_ind, h2_ai_ind, 8)
    agree = apply_boolean_plane_op(h1_wire_ind, h2_ai_ind, 9)
    soundness = apply_boolean_plane_op(h1_wire_ind, h2_ai_ind, 11)
    coverage = apply_boolean_plane_op(h1_wire_ind, h2_ai_ind, 13)
    selected = apply_boolean_plane_op(h1_wire_ind, h2_ai_ind, sel_code)

    n_rows = core["rows"]
    n_cols = core["cols"]
    total = core["total_cells"]
    names = list(channel_names) if channel_names else [RF_BANDS[c][0] if c < len(RF_BANDS) else f"C{c}" for c in range(n_cols)]

    # Exact closed-form counts for all 16 opcodes (0..15)
    all_16: dict[str, dict[str, Any]] = {}
    for code_i in range(16):
        res_i = apply_boolean_plane_op(h1_wire_ind, h2_ai_ind, code_i)
        all_16[str(code_i)] = {
            "opcode": code_i,
            "name": res_i["name"],
            "expr": res_i["expr"],
            "role": res_i["role"],
            "count": res_i["active_count"],
            "frac": res_i["active_frac"],
        }

    iou = round(core["active_count"] / float(union["active_count"]), 4) if union["active_count"] > 0 else 1.0
    precision_sound = round(core["active_count"] / float(h2_only["active_count"]), 4) if h2_only["active_count"] > 0 else 1.0
    recall_cov = round(core["active_count"] / float(h1_only["active_count"]), 4) if h1_only["active_count"] > 0 else 1.0

    # Verify exact Boolean partition invariant: |core| + |blind| + |halluc| + |quiet| == total
    partition_ok = (core["active_count"] + blind["active_count"] + halluc["active_count"] + quiet["active_count"]) == total
    xor_identity_ok = xor_diff["active_count"] == (blind["active_count"] + halluc["active_count"])

    per_channel: list[dict[str, Any]] = []
    for c in range(n_cols):
        per_channel.append(
            {
                "channel": names[c] if c < len(names) else f"C{c}",
                "corroborated": core["per_channel_counts"][c],
                "blind_spot": blind["per_channel_counts"][c],
                "hallucination": halluc["per_channel_counts"][c],
                "discordance": xor_diff["per_channel_counts"][c],
            }
        )

    out: dict[str, Any] = {
        "contract": BITPLANE_ALGEBRA_CONTRACT,
        "rows": n_rows,
        "cols": n_cols,
        "total_cells": total,
        "channels": names,
        "selected_opcode": sel_code,
        "selected": selected,
        "flagship": {
            "corroborated_core": core,
            "blind_spot_mask": blind,
            "hallucination_mask": halluc,
            "discordance_field": xor_diff,
        },
        "metrics": {
            "h1_active": h1_only["active_count"],
            "h2_active": h2_only["active_count"],
            "corroborated_count": core["active_count"],
            "blind_spot_count": blind["active_count"],
            "hallucination_count": halluc["active_count"],
            "discordance_count": xor_diff["active_count"],
            "quiet_count": quiet["active_count"],
            "union_count": union["active_count"],
            "iou_jaccard": iou,
            "precision_soundness": precision_sound,
            "recall_coverage": recall_cov,
            "agreement_rate": agree["active_frac"],
            "discordance_rate": xor_diff["active_frac"],
            "soundness_implication_rate": soundness["active_frac"],
            "coverage_implication_rate": coverage["active_frac"],
            "partition_invariant_ok": partition_ok,
            "xor_identity_ok": xor_identity_ok,
        },
        "per_channel": per_channel,
        "all_16_opcodes": all_16,
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    out["sha384"] = canonical_sha384(
        {
            "rows": n_rows,
            "cols": n_cols,
            "selected_opcode": sel_code,
            "metrics": out["metrics"],
        }
    )
    return out


def derive_wire_vs_ai_bitplanes(
    mat_res: Mapping[str, Any],
    waves: Sequence[Mapping[str, Any]] = (),
) -> tuple[list[list[int]], list[list[int]], list[str]]:
    """Derive paired 2D binary indicator matrices (H1 Physical Wire vs H2 Logical AI) from live wave telemetry.

    - H1 (Physical Wire / Antenna): indicator bits from the live anomaly matrix a(t, c) > tau_c,
      augmented with physical hidden-DOM / third-party wire triggers.
    - H2 (Logical AI Belief / Projection): what the AI projection actually surfaces or hallucinates
      across each wave's 8 channels (e.g., hidden-DOM nodes stripped before AI stay 0 in H2 -> Blind-Spot
      mask H1 & ~H2 lights up; ungrounded Stream 1 hallucinations light up H2 without H1 -> Pure
      Hallucination mask ~H1 & H2 lights up!).
    """
    ind_h1_raw = mat_res.get("indicator") or []
    row_meta = mat_res.get("row_meta") or []
    n_t = len(ind_h1_raw)
    n_c = len(RF_BANDS)
    if n_t == 0:
        return ([], [], [])

    wave_by_id = {str(w.get("wave_id") or ""): w for w in waves}
    h1: list[list[int]] = []
    h2: list[list[int]] = []
    row_labels: list[str] = []

    for t in range(n_t):
        r1 = [1 if (c < len(ind_h1_raw[t]) and ind_h1_raw[t][c]) else 0 for c in range(n_c)]
        wid = str(row_meta[t].get("wave_id") or f"W{t+1}") if t < len(row_meta) else f"W{t+1}"
        w = wave_by_id.get(wid) or {}
        wire = w.get("wire") or {}
        taint = w.get("taint") or {}
        meta = w.get("metacognition") or {}
        xray = w.get("three_stream_xray") if isinstance(w.get("three_stream_xray"), Mapping) else {}
        s3 = (xray.get("stream3_emergent_xray") or {}) if isinstance(xray, Mapping) else {}

        # Physical wire hidden DOM & 3P beacons always register on H1 (Physical Wire)
        if int(wire.get("hidden_dom_count") or 0) > 0 or str(taint.get("risk") or "CLEAN").upper() in ("WARN", "CRIT"):
            r1[5] = 1  # TAINT / DOM channel hot on wire

        # Start H2 (Logical AI Projection) aligned with corroborated visible channels, then apply epistemic gaps:
        r2 = list(r1)
        # 1. Hidden DOM / silent 3P tracker channels are occluded from AI's clean text view -> Blind-Spot (H1 & ~H2)
        if int(wire.get("hidden_dom_count") or 0) > 0 and str(meta.get("decision_gate") or "") != "CONTAIN":
            r2[5] = 0
        if r1[4] == 1 and str(s3.get("drift_status") or "") == "SYNCED":
            # AI only sees digested text, not raw 3P subresource beacons -> H1=1, H2=0 (Blind-Spot on 3P RF)
            r2[4] = 0
        # 2. Ungrounded Stream 1 hallucinations claim facts absent on wire -> Pure Hallucination (~H1 & H2)
        ungr_cnt = int(s3.get("ungrounded_count") or 0)
        if ungr_cnt > 0 or str(s3.get("drift_status") or "") == "HALLUCINATION_ALERT":
            r1[7] = 0  # Not present on wire
            r2[7] = 1  # Claimed by AI projection -> (~H1 & H2) glows!
            if ungr_cnt >= 2:
                r1[6] = 0
                r2[6] = 1
        # 3. Dropped wave: wire had raw bytes, AI received zero bytes -> H2 all-zero
        if str(w.get("stage") or "").upper() == "DROPPED":
            r2 = [0] * n_c

        h1.append(r1)
        h2.append(r2)
        row_labels.append(wid)

    return (h1, h2, row_labels)


# ---------------------------------------------------------------------------
# Dual-Rectangle Boundary Watchers (MU_M1 & MU_M2 Schmitt-Trigger Hysteresis)
# ---------------------------------------------------------------------------

class DualBoxHysteresisWatcher:
    """2-Box Schmitt-Trigger Hysteresis Detector inspired by nested MU_M1 / MU_M2 boundary watchers.

    Instead of chattering on every oscillation across a single threshold tau, watches two
    nested bands simultaneously with explicit Halbwachs pre(state) delay:
      - M1 (Inner Calm / Recovery Box):  |x_t - baseline| <= m1_eps
      - M2 (Outer Shock / Drift Fence):  |x_t - baseline| >= m2_outer  (or x_t >= m2_abs_floor)

    State transitions fire ONLY on real boundary crossings:
      CALM              --[exit M1]-->     WATCH_M1_EXIT
      WATCH_M1_EXIT     --[enter M1]-->    CALM
      WATCH_M1_EXIT     --[breach M2]-->   ALARM_M2_BREACH
      CALM              --[breach M2]-->   ALARM_M2_BREACH
      ALARM_M2_BREACH   --[enter M1]-->    RECOVERED_M1_ENTER
      RECOVERED_M1_ENTER--[stay M1]-->     CALM
      RECOVERED_M1_ENTER--[breach M2]-->   ALARM_M2_BREACH
      RECOVERED_M1_ENTER--[exit M1]-->     WATCH_M1_EXIT
    """

    def __init__(
        self,
        *,
        baseline: float = 0.06,
        m1_eps: float = DEFAULT_BOUNCEBACK_EPS,
        m2_outer: float = 0.22,
        m2_abs_floor: float | None = None,
    ) -> None:
        self.baseline = max(0.0, min(1.0, float(baseline)))
        self.m1_eps = max(0.005, float(m1_eps))
        self.m2_outer = max(self.m1_eps + 0.02, float(m2_outer))
        self.m2_abs_floor = float(m2_abs_floor) if m2_abs_floor is not None else min(0.95, self.baseline + self.m2_outer)
        self.state: str = "CALM"
        self.pre_state: str = "CALM"
        self.transitions: list[dict[str, Any]] = []
        self.step_count: int = 0
        self.alarm_count: int = 0
        self.recovery_count: int = 0
        self.midpoint_tau: float = round(self.baseline + 0.5 * (self.m1_eps + self.m2_outer), 4)
        self._naive_prev_above: bool | None = None
        self.naive_single_threshold_crossings: int = 0

    def step(self, value: float, *, label: str = "") -> dict[str, Any]:
        """Advance the dual-box watcher by one sample with strict pre(state) semantics."""
        x = max(0.0, min(1.0, float(value)))
        self.step_count += 1
        step_id = label or f"T{self.step_count}"
        dev = abs(x - self.baseline)
        in_m1 = dev <= self.m1_eps
        breached_m2 = (dev >= self.m2_outer) or (x >= self.m2_abs_floor)

        # Count naive single-threshold crossings at midpoint for quantitative chatter comparison
        above_mid = x > self.midpoint_tau
        if self._naive_prev_above is not None and above_mid != self._naive_prev_above:
            self.naive_single_threshold_crossings += 1
        self._naive_prev_above = above_mid

        prev = self.state
        self.pre_state = prev
        nxt = prev
        event_kind: str | None = None

        if prev == "CALM":
            if breached_m2:
                nxt = "ALARM_M2_BREACH"
                event_kind = "MU_M2_BREACH"
                self.alarm_count += 1
            elif not in_m1:
                nxt = "WATCH_M1_EXIT"
                event_kind = "MU_M1_EXIT"
        elif prev == "WATCH_M1_EXIT":
            if breached_m2:
                nxt = "ALARM_M2_BREACH"
                event_kind = "MU_M2_BREACH"
                self.alarm_count += 1
            elif in_m1:
                nxt = "CALM"
                event_kind = "MU_M1_REENTER"
        elif prev == "ALARM_M2_BREACH":
            # Hysteresis latch: stays in ALARM until signal genuinely re-enters inner recovery box M1!
            if in_m1:
                nxt = "RECOVERED_M1_ENTER"
                event_kind = "MU_M1_RECOVERY"
                self.recovery_count += 1
        elif prev == "RECOVERED_M1_ENTER":
            if breached_m2:
                nxt = "ALARM_M2_BREACH"
                event_kind = "MU_M2_BREACH"
                self.alarm_count += 1
            elif in_m1:
                nxt = "CALM"
                event_kind = "MU_M1_SETTLED"
            else:
                nxt = "WATCH_M1_EXIT"
                event_kind = "MU_M1_EXIT"

        self.state = nxt
        rec: dict[str, Any] = {
            "step": self.step_count,
            "label": step_id,
            "value": round(x, 4),
            "deviation": round(dev, 4),
            "in_m1": in_m1,
            "breached_m2": breached_m2,
            "pre_state": prev,
            "state": nxt,
            "event": event_kind,
        }
        if event_kind is not None:
            self.transitions.append(rec)
        return rec

    def summary(self) -> dict[str, Any]:
        hyst_alarm_transitions = sum(1 for tr in self.transitions if tr["event"] in ("MU_M2_BREACH", "MU_M1_RECOVERY"))
        chatter_suppressed = max(0, self.naive_single_threshold_crossings - hyst_alarm_transitions)
        out = {
            "contract": HYSTERESIS_CONTRACT,
            "baseline": round(self.baseline, 4),
            "m1_eps": round(self.m1_eps, 4),
            "m1_band": [round(max(0.0, self.baseline - self.m1_eps), 4), round(min(1.0, self.baseline + self.m1_eps), 4)],
            "m2_outer": round(self.m2_outer, 4),
            "m2_fence": round(self.m2_abs_floor, 4),
            "midpoint_single_tau": self.midpoint_tau,
            "pre_state": self.pre_state,
            "state": self.state,
            "steps": self.step_count,
            "alarm_count": self.alarm_count,
            "recovery_count": self.recovery_count,
            "transition_count": len(self.transitions),
            "alarm_transition_count": hyst_alarm_transitions,
            "naive_single_threshold_crossings": self.naive_single_threshold_crossings,
            "chatter_suppressed_count": chatter_suppressed,
            "transitions": self.transitions[-24:],
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        out["sha384"] = canonical_sha384(
            {
                "baseline": out["baseline"],
                "m1_eps": out["m1_eps"],
                "m2_outer": out["m2_outer"],
                "state": out["state"],
                "steps": out["steps"],
                "alarm_count": out["alarm_count"],
                "recovery_count": out["recovery_count"],
            }
        )
        return out


def evaluate_dual_box_hysteresis(
    matrix_or_series: Sequence[Any],
    *,
    row_labels: Sequence[str] = (),
    m1_eps: float = DEFAULT_BOUNCEBACK_EPS,
    m2_outer: float = 0.22,
    baseline_override: float | None = None,
) -> dict[str, Any]:
    """Run DualBoxHysteresisWatcher over a 2D anomaly matrix (row means) or 1D scalar series."""
    series: list[float] = []
    for item in matrix_or_series:
        if isinstance(item, Sequence) and not isinstance(item, (str, bytes)):
            vals = [float(v) for v in item]
            series.append(sum(vals) / float(max(1, len(vals))))
        else:
            series.append(float(item))

    if not series:
        w = DualBoxHysteresisWatcher(baseline=0.06 if baseline_override is None else baseline_override, m1_eps=m1_eps, m2_outer=m2_outer)
        return w.summary()

    if baseline_override is not None:
        base = float(baseline_override)
    else:
        # Robust quiet baseline: median of lower half of observed values so bursts do not skew M1 center
        sorted_s = sorted(series)
        quiet_n = max(1, (len(sorted_s) + 1) // 2)
        base = sorted_s[quiet_n // 2]

    watcher = DualBoxHysteresisWatcher(baseline=base, m1_eps=m1_eps, m2_outer=m2_outer)
    trace: list[dict[str, Any]] = []
    for idx, val in enumerate(series):
        lbl = str(row_labels[idx]) if idx < len(row_labels) else f"W{idx + 1}"
        trace.append(watcher.step(val, label=lbl))
    rep = watcher.summary()
    rep["series"] = [round(v, 4) for v in series[-32:]]
    rep["trace"] = trace[-24:]
    return rep
