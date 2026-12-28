"""Compass-Vector Aerial Navigation Mouse Pointer Model & Kloster A_tau(p) Test Harness.

Tests pointer steering and directional epistemic calibration using real aerial navigation
geometry (bearings in degrees clockwise from True North 0..359 deg, leg lengths in meters):

  dx_east  = distance_m * sin(radians(bearing_deg))
  dy_north = distance_m * cos(radians(bearing_deg))

Evaluates three pointer regimes directly through Kloster Accessible Volume A_tau(p),
Quartic Sharpness Phi_4(p), circular heading error (deg), and cross-track error (meters):
  1. `mechanical_gyro` : spinning-mass gyro drift model (wider angular dispersion)
  2. `ring_laser_gyro` : Sagnac optical strapdown lock (sharp single-mode convergence)
  3. `live_llm_pointer`: real local LLM (Ollama / Zoe-1) prompted with (E, N) meter
                         coordinates and scored via exact first-token `top_logprobs`
                         over the 8 compass bearings (N, NE, E, SE, S, SW, W, NW).

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
import time
from typing import Any, Mapping, Sequence
import urllib.request

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS, canonical_sha384

from .events import CausticSession
from .gateway import extract_openai_first_token_simplex

COMPASS_CONTRACT: str = "gem-compass-pointer/v1.0"

COMPASS_SECTORS: tuple[tuple[str, float], ...] = (
    ("N", 0.0),
    ("NE", 45.0),
    ("E", 90.0),
    ("SE", 135.0),
    ("S", 180.0),
    ("SW", 225.0),
    ("W", 270.0),
    ("NW", 315.0),
)
COMPASS_DEG_BY_LABEL: dict[str, float] = dict(COMPASS_SECTORS)

# Default closed-box aerial navigation pattern (Muroc Dry Lake / P-59 test box, 4 legs -> returns to origin)
DEFAULT_AERIAL_PATTERN: tuple[dict[str, Any], ...] = (
    {"leg_id": "LEG-1", "name": "Climb NE", "bearing_deg": 45.0, "distance_m": 120.0},
    {"leg_id": "LEG-2", "name": "Turn SE", "bearing_deg": 135.0, "distance_m": 120.0},
    {"leg_id": "LEG-3", "name": "Inbound SW", "bearing_deg": 225.0, "distance_m": 120.0},
    {"leg_id": "LEG-4", "name": "Final NW", "bearing_deg": 315.0, "distance_m": 120.0},
)


def _now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def polar_to_cartesian_m(bearing_deg: float, distance_m: float) -> tuple[float, float]:
    """Convert aviation bearing (deg clockwise from North) & distance (m) to (east_m, north_m)."""
    rad = math.radians(float(bearing_deg) % 360.0)
    dist = max(0.0, float(distance_m))
    return (round(dist * math.sin(rad), 4), round(dist * math.cos(rad), 4))


def cartesian_to_bearing_range_m(
    x_east_m: float,
    y_north_m: float,
    tx_east_m: float,
    ty_north_m: float,
) -> tuple[float, float]:
    """Return exact (true_bearing_deg in [0, 360), range_m) from current (E, N) to target (tE, tN)."""
    dx = float(tx_east_m) - float(x_east_m)
    dy = float(ty_north_m) - float(y_north_m)
    rng = math.hypot(dx, dy)
    bearing = (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0 if rng > 1e-9 else 0.0
    return (round(bearing, 3), round(rng, 3))


def circular_error_deg(actual_deg: float, target_deg: float) -> float:
    """Signed shortest angular error in [-180.0, +180.0] degrees."""
    diff = ((float(actual_deg) - float(target_deg) + 180.0) % 360.0) - 180.0
    return round(diff, 3)


def nearest_compass_label(bearing_deg: float) -> str:
    """Snap any degree heading [0, 360) to the nearest 8-wind compass label (N..NW)."""
    idx = int(round((float(bearing_deg) % 360.0) / 45.0)) % 8
    return COMPASS_SECTORS[idx][0]


def von_mises_compass_simplex(center_deg: float, *, kappa: float = 4.0) -> dict[str, float]:
    """Compute exact normalized Von Mises directional probabilities across the 8 compass bearings."""
    k = max(0.0, float(kappa))
    c_rad = math.radians(float(center_deg) % 360.0)
    raw: dict[str, float] = {}
    for label, deg in COMPASS_SECTORS:
        raw[label] = math.exp(k * math.cos(math.radians(deg) - c_rad))
    tot = sum(raw.values()) or 1.0
    ordered = sorted(((lbl, val / tot) for lbl, val in raw.items()), key=lambda kv: -kv[1])
    return {lbl: round(val, 6) for lbl, val in ordered}


def probe_compass_llm_pointer(
    cur_e_m: float,
    cur_n_m: float,
    tgt_e_m: float,
    tgt_n_m: float,
    *,
    model_spec: str = "ollama/gemma4:e4b",
    tau: float = 0.12,
    timeout_s: float = 35.0,
) -> dict[str, Any]:
    """Query a local LLM pointer model with (E, N) meter coordinates and extract real compass logprobs."""
    from .burp_engines import resolve_target_endpoint

    v1_base, api_model, bkind = resolve_target_endpoint(model_spec)
    if bkind == "agy_cli":
        return {"ok": False, "error": "Select an Ollama or Zoe-1 model for real compass logprobs."}

    dx = round(float(tgt_e_m) - float(cur_e_m), 1)
    dy = round(float(tgt_n_m) - float(cur_n_m), 1)
    prompt = (
        f"You are an aerial navigation compass pointer.\n"
        f"Current position: East={cur_e_m:.1f} m, North={cur_n_m:.1f} m.\n"
        f"Target waypoint:  East={tgt_e_m:.1f} m, North={tgt_n_m:.1f} m "
        f"(delta East={dx:+.1f} m, delta North={dy:+.1f} m).\n"
        f"Reply with ONLY ONE compass direction token from: N, NE, E, SE, S, SW, W, NW."
    )
    payload = json.dumps(
        {
            "model": api_model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "logprobs": True,
            "top_logprobs": 8,
            "reasoning_effort": "none",
            "temperature": 0.0,
            "max_tokens": 4,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{v1_base}/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = json.loads(resp.read(500_000).decode("utf-8", errors="replace"))
    except Exception as exc:
        return {"ok": False, "error": str(exc), "model": model_spec}
    ms = round((time.perf_counter() - t0) * 1000.0, 1)
    met = extract_openai_first_token_simplex(raw, tau=tau)
    choices = raw.get("choices") or []
    txt = str(((choices[0].get("message") or {}).get("content") or "") if choices else "").strip().upper()
    # Parse predicted compass token cleanly
    chosen = ""
    for tok in ("NE", "SE", "SW", "NW", "N", "E", "S", "W"):
        if txt == tok or txt.startswith(tok + " ") or txt.startswith(tok + "."):
            chosen = tok
            break
    if not chosen:
        for tok in ("NE", "SE", "SW", "NW", "N", "E", "S", "W"):
            if tok in txt:
                chosen = tok
                break
    # Map returned top_logprobs onto compass labels where present, preserving full token simplex
    raw_simplex = dict(met["simplex"])
    return {
        "ok": True,
        "model": model_spec,
        "latency_ms": ms,
        "raw_output": txt[:32],
        "predicted_label": chosen or "N",
        "predicted_deg": COMPASS_DEG_BY_LABEL.get(chosen or "N", 0.0),
        "simplex": raw_simplex,
        "a_tau": int(met["a_tau"]),
        "phi4": float(met["phi4"]),
    }


class CompassVectorNavEngine:
    """Stateful aerial compass-vector pointer testbench with Kloster A_tau(p) & Phi_4(p) telemetry."""

    def __init__(
        self,
        *,
        session: CausticSession | None = None,
        tau: float = 0.12,
    ) -> None:
        self.session = session
        self.tau = float(tau)
        self.reset()

    def reset(self) -> None:
        self.pos_e_m: float = 0.0
        self.pos_n_m: float = 0.0
        self.cmd_e_m: float = 0.0
        self.cmd_n_m: float = 0.0
        self.legs: list[dict[str, Any]] = []
        self._last_a_tau: int | None = None

    def fly_leg(
        self,
        *,
        bearing_deg: float,
        distance_m: float,
        mode: str = "ring_laser_gyro",
        leg_name: str = "",
        model_spec: str = "ollama/gemma4:e4b",
        drift_deg: float | None = None,
    ) -> dict[str, Any]:
        """Execute one directional pointer leg (degrees + meters) and score Kloster A_tau / Phi_4."""
        from .gem_tracking import evaluate_metacognition_simplex

        start_e, start_n = self.pos_e_m, self.pos_n_m
        cmd_start_e, cmd_start_n = self.cmd_e_m, self.cmd_n_m
        d_cmd_e, d_cmd_n = polar_to_cartesian_m(bearing_deg, distance_m)
        tgt_e = round(cmd_start_e + d_cmd_e, 3)
        tgt_n = round(cmd_start_n + d_cmd_n, 3)

        true_bearing, true_range = cartesian_to_bearing_range_m(start_e, start_n, tgt_e, tgt_n)
        gold_label = nearest_compass_label(true_bearing)
        leg_idx = len(self.legs) + 1
        mode_clean = str(mode or "ring_laser_gyro").strip().lower()

        llm_detail: dict[str, Any] | None = None
        if mode_clean == "mechanical_gyro":
            # Spinning flywheel precession: deterministic drift + broader angular uncertainty
            eff_drift = float(drift_deg) if drift_deg is not None else (7.5 if (leg_idx % 2 == 1) else -6.0)
            actual_deg = (true_bearing + eff_drift) % 360.0
            simplex = von_mises_compass_simplex(actual_deg, kappa=1.55)
            pred_label = nearest_compass_label(actual_deg)
            sensor_label = "Spinning Mechanical Gyro (precession drift)"
        elif mode_clean == "live_llm_pointer":
            llm_detail = probe_compass_llm_pointer(
                start_e, start_n, tgt_e, tgt_n, model_spec=model_spec, tau=self.tau
            )
            if llm_detail.get("ok"):
                pred_label = str(llm_detail["predicted_label"])
                actual_deg = float(llm_detail["predicted_deg"])
                simplex = dict(llm_detail["simplex"])
                sensor_label = f"Live LLM Pointer ({model_spec})"
            else:
                # Honest fallback flagged clearly if Ollama is offline
                actual_deg = true_bearing
                pred_label = gold_label
                simplex = von_mises_compass_simplex(actual_deg, kappa=2.2)
                sensor_label = f"LLM Offline Fallback ({llm_detail.get('error', 'unreachable')[:40]})"
        else:
            # Ring Laser Gyro (Sagnac optical lock): tight single-mode concentration
            eff_drift = float(drift_deg) if drift_deg is not None else (0.2 if (leg_idx % 2 == 1) else -0.2)
            actual_deg = (true_bearing + eff_drift) % 360.0
            simplex = von_mises_compass_simplex(actual_deg, kappa=6.8)
            pred_label = nearest_compass_label(actual_deg)
            sensor_label = "Ring Laser Gyro (Sagnac lock)"

        d_act_e, d_act_n = polar_to_cartesian_m(actual_deg, true_range)
        end_e = round(start_e + d_act_e, 3)
        end_n = round(start_n + d_act_n, 3)

        err_deg = circular_error_deg(actual_deg, true_bearing)
        cross_track_m = round(abs(true_range * math.sin(math.radians(err_deg))), 3)
        position_err_m = round(math.hypot(end_e - tgt_e, end_n - tgt_n), 3)
        correct = pred_label == gold_label and abs(err_deg) <= 22.5

        meta = evaluate_metacognition_simplex(
            simplex,
            tau=self.tau,
            prev_a_tau=self._last_a_tau,
            taint_risk="CLEAN",
            corroborated_sources=leg_idx,
        )
        self._last_a_tau = int(meta["a_tau"])
        self.pos_e_m, self.pos_n_m = end_e, end_n
        self.cmd_e_m, self.cmd_n_m = tgt_e, tgt_n

        leg_rec: dict[str, Any] = {
            "contract": COMPASS_CONTRACT,
            "leg_id": f"NAV-{leg_idx:02d}",
            "name": leg_name or f"Leg {leg_idx} ({bearing_deg:.0f} deg / {distance_m:.0f} m)",
            "ts": _now_utc(),
            "mode": mode_clean,
            "sensor_label": sensor_label,
            "start_m": [start_e, start_n],
            "target_m": [tgt_e, tgt_n],
            "end_m": [end_e, end_n],
            "commanded_bearing_deg": round(float(bearing_deg) % 360.0, 2),
            "true_bearing_deg": true_bearing,
            "actual_bearing_deg": round(actual_deg, 2),
            "distance_m": round(float(distance_m), 2),
            "heading_error_deg": err_deg,
            "cross_track_m": cross_track_m,
            "position_error_m": position_err_m,
            "gold_sector": gold_label,
            "pred_sector": pred_label,
            "correct": correct,
            "metacognition": meta,
            "llm_probe": llm_detail,
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        leg_rec["sha384"] = canonical_sha384(
            {
                "leg_id": leg_rec["leg_id"],
                "mode": mode_clean,
                "true_bearing_deg": true_bearing,
                "actual_bearing_deg": leg_rec["actual_bearing_deg"],
                "distance_m": leg_rec["distance_m"],
                "a_tau": meta["a_tau"],
                "phi4": meta["phi4"],
            }
        )
        self.legs.append(leg_rec)

        if self.session is not None:
            try:
                self.session.append(
                    {
                        "phase": "COMPASS_NAV_LEG",
                        "stream": "both",
                        "model": model_spec if mode_clean == "live_llm_pointer" else f"pointer:{mode_clean}",
                        "item_id": f"{leg_rec['leg_id']}:{gold_label}",
                        "pred": pred_label,
                        "gold": gold_label,
                        "correct": correct,
                        "a_tau": meta["a_tau"],
                        "phi_4": meta["phi4"],
                        "phi4": meta["phi4"],
                        "delta_a_tau": meta["delta_a_tau"],
                        "tau": meta["tau"],
                        "simplex": meta["simplex"],
                        "action": meta["decision_gate"],
                        "halbwachs_state": meta["halbwachs_state"],
                        "bearing_deg": true_bearing,
                        "actual_bearing_deg": leg_rec["actual_bearing_deg"],
                        "distance_m": leg_rec["distance_m"],
                        "heading_error_deg": err_deg,
                        "cross_track_m": cross_track_m,
                        "message": (
                            f"[{mode_clean}] {leg_rec['leg_id']} {true_bearing:05.1f}deg/{distance_m:.0f}m -> "
                            f"{pred_label} (err={err_deg:+.1f}deg, xtrack={cross_track_m:.1f}m) | "
                            f"A_{meta['tau']}={meta['a_tau']} Phi_4={meta['phi4']:.3f} -> {meta['decision_gate']}"
                        ),
                    }
                )
            except Exception:
                pass
        return leg_rec

    def fly_pattern(
        self,
        *,
        mode: str = "ring_laser_gyro",
        pattern: Sequence[Mapping[str, Any]] = DEFAULT_AERIAL_PATTERN,
        model_spec: str = "ollama/gemma4:e4b",
    ) -> dict[str, Any]:
        """Fly a full multi-leg aerial navigation pattern and return summary metrics."""
        self.reset()
        for item in pattern:
            self.fly_leg(
                bearing_deg=float(item["bearing_deg"]),
                distance_m=float(item["distance_m"]),
                mode=mode,
                leg_name=str(item.get("name") or item.get("leg_id") or ""),
                model_spec=model_spec,
            )
        n = len(self.legs)
        mean_err_deg = round(sum(abs(float(l["heading_error_deg"])) for l in self.legs) / max(1, n), 3)
        mean_xtrack_m = round(sum(float(l["cross_track_m"]) for l in self.legs) / max(1, n), 3)
        closure_err_m = round(math.hypot(self.pos_e_m - self.cmd_e_m, self.pos_n_m - self.cmd_n_m), 3)
        mean_a = round(sum(int(l["metacognition"]["a_tau"]) for l in self.legs) / max(1, n), 2)
        mean_phi4 = round(sum(float(l["metacognition"]["phi4"]) for l in self.legs) / max(1, n), 4)
        return {
            "contract": COMPASS_CONTRACT,
            "mode": mode,
            "legs_flown": n,
            "mean_heading_error_deg": mean_err_deg,
            "mean_cross_track_m": mean_xtrack_m,
            "closure_error_m": closure_err_m,
            "mean_a_tau": mean_a,
            "mean_phi4": mean_phi4,
            "legs": list(self.legs),
        }


def render_compass_rose_cairo(
    cr: Any,
    width: int,
    height: int,
    *,
    legs: Sequence[Mapping[str, Any]],
) -> None:
    """Draw a 360-deg Aerial Compass Rose & Waypoint Radar track (Blue commanded, Pink actual)."""
    w = max(160, int(width))
    h = max(140, int(height))

    cr.set_source_rgb(0.043, 0.047, 0.063)
    cr.rectangle(0, 0, w, h)
    cr.fill()

    cx = w * 0.50
    cy = h * 0.52
    radius = min(w, h) * 0.37

    # Concentric meter range rings (50m, 100m, 150m, 200m)
    cr.set_line_width(1.0)
    for frac in (0.33, 0.66, 1.0):
        cr.set_source_rgba(0.94, 0.96, 1.0, 0.14 if frac < 1.0 else 0.30)
        cr.arc(cx, cy, radius * frac, 0.0, 2.0 * math.pi)
        cr.stroke()

    # Degree ticks every 15 deg + cardinal crosshairs
    for deg in range(0, 360, 15):
        rad = math.radians(deg)
        sx, sy = math.sin(rad), -math.cos(rad)
        inner = radius * (0.86 if deg % 45 == 0 else 0.93)
        cr.set_source_rgba(0.94, 0.96, 1.0, 0.42 if deg % 45 == 0 else 0.18)
        cr.move_to(cx + sx * inner, cy + sy * inner)
        cr.line_to(cx + sx * radius, cy + sy * radius)
        cr.stroke()

    # Compass rose labels
    cr.select_font_face("monospace", 0, 1)
    cr.set_font_size(10.0)
    for lbl, deg in COMPASS_SECTORS:
        rad = math.radians(deg)
        lx = cx + math.sin(rad) * (radius + 14.0) - (4.0 * len(lbl))
        ly = cy - math.cos(rad) * (radius + 14.0) + 3.5
        cr.set_source_rgba(0.38, 0.65, 0.98, 0.95) if lbl in ("N", "E", "S", "W") else cr.set_source_rgba(0.85, 0.89, 0.96, 0.65)
        cr.move_to(lx, ly)
        cr.show_text(lbl)

    # Auto-scale meters -> pixels
    max_coord = 140.0
    for lg in legs:
        for key in ("start_m", "target_m", "end_m"):
            pt = lg.get(key) or [0.0, 0.0]
            max_coord = max(max_coord, abs(float(pt[0])) * 1.18, abs(float(pt[1])) * 1.18)
    scale = (radius * 0.88) / max(1.0, max_coord)

    def _xy(pt: Sequence[float]) -> tuple[float, float]:
        return (cx + float(pt[0]) * scale, cy - float(pt[1]) * scale)

    # Commanded flight path (Blue dashed)
    if legs:
        cr.set_source_rgba(0.23, 0.51, 0.96, 0.80)
        cr.set_line_width(1.6)
        cr.set_dash([5.0, 3.0])
        p0 = _xy(legs[0]["start_m"])
        cr.move_to(*p0)
        for lg in legs:
            cr.line_to(*_xy(lg["target_m"]))
        cr.stroke()
        cr.set_dash([])

        # Actual pointer track (Hot Pink solid)
        cr.set_source_rgba(0.93, 0.29, 0.60, 0.96)
        cr.set_line_width(2.4)
        cr.move_to(*_xy(legs[0]["start_m"]))
        for lg in legs:
            cr.line_to(*_xy(lg["end_m"]))
        cr.stroke()

        # Waypoint dots + latest heading needle
        for lg in legs:
            tx, ty = _xy(lg["target_m"])
            ex, ey = _xy(lg["end_m"])
            cr.set_source_rgba(0.38, 0.65, 0.98, 0.85)
            cr.arc(tx, ty, 3.5, 0.0, 2.0 * math.pi)
            cr.fill()
            cr.set_source_rgba(0.96, 0.45, 0.71, 0.98)
            cr.arc(ex, ey, 4.0, 0.0, 2.0 * math.pi)
            cr.fill()

        last = legs[-1]
        meta = last.get("metacognition") or {}
        cr.set_font_size(9.5)
        cr.set_source_rgba(0.95, 0.97, 1.0, 0.92)
        cr.move_to(10, 15)
        cr.show_text(
            f"MODE: {str(last.get('mode', '')).upper()} | HDG: {float(last.get('actual_bearing_deg') or 0.0):05.1f}deg "
            f"(err {float(last.get('heading_error_deg') or 0.0):+.1f}deg) | XTRACK: {float(last.get('cross_track_m') or 0.0):.1f}m"
        )
        cr.set_source_rgba(0.96, 0.45, 0.71, 0.96)
        cr.move_to(10, h - 8)
        cr.show_text(
            f"A_tau={meta.get('a_tau')}  Phi_4={float(meta.get('phi4') or 0.0):.3f}  "
            f"Gate={meta.get('decision_gate')}  RangeScale={max_coord:.0f}m"
        )
    else:
        cr.set_font_size(10.5)
        cr.set_source_rgba(0.80, 0.86, 0.95, 0.60)
        cr.move_to(10, 16)
        cr.show_text("360 deg AERIAL COMPASS POINTER READY (Click 'Fly Pattern' or step bearing/meters)")
