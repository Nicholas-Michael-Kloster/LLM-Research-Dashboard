"""Online OLS linear regression, EWMA control charts, adaptive backpressure, and Excel/CSV export.

Zero third-party dependencies (pure Python stdlib). All streaming estimators run in
O(1) time per observation (or O(W) over a small bounded window W <= 64) with Welford/Chan
numerically stable covariance updates.
"""
from __future__ import annotations

import csv
import json
import math
from collections import deque
from pathlib import Path
from typing import Any, Mapping


class OnlineLinearRegression:
    """Numerically stable streaming OLS linear regression (`y = intercept + slope * x`).

    When `window` is an integer (e.g. 64), fits over the most recent `window` observations.
    When `window` is None, maintains exact Welford/Chan streaming sums over all points in O(1).
    """

    def __init__(self, window: int | None = 64) -> None:
        self.window = int(window) if window is not None else None
        self._buf: deque[tuple[float, float]] | None = deque(maxlen=self.window) if self.window else None
        self._n: int = 0
        self._mx: float = 0.0
        self._my: float = 0.0
        self._cxx: float = 0.0
        self._cyy: float = 0.0
        self._cxy: float = 0.0
        self._last_x: float = 0.0

    def update(self, x: float, y: float) -> dict[str, float]:
        fx, fy = float(x), float(y)
        self._last_x = fx
        if self._buf is not None:
            self._buf.append((fx, fy))
            return self.fit()
        self._n += 1
        dx = fx - self._mx
        dy = fy - self._my
        self._mx += dx / self._n
        self._my += dy / self._n
        dx2 = fx - self._mx
        dy2 = fy - self._my
        self._cxx += dx * dx2
        self._cyy += dy * dy2
        self._cxy += dx * dy2
        return self.fit()

    def _stats(self) -> tuple[int, float, float, float, float, float]:
        if self._buf is not None:
            pts = list(self._buf)
            n = len(pts)
            if n == 0:
                return 0, 0.0, 0.0, 0.0, 0.0, 0.0
            mx = math.fsum(p[0] for p in pts) / n
            my = math.fsum(p[1] for p in pts) / n
            cxx = math.fsum((p[0] - mx) ** 2 for p in pts)
            cyy = math.fsum((p[1] - my) ** 2 for p in pts)
            cxy = math.fsum((p[0] - mx) * (p[1] - my) for p in pts)
            return n, mx, my, cxx, cyy, cxy
        return self._n, self._mx, self._my, self._cxx, self._cyy, self._cxy

    def fit(self) -> dict[str, float]:
        n, mx, my, cxx, cyy, cxy = self._stats()
        if n < 2 or cxx <= 1e-15:
            return {"n": float(n), "slope": 0.0, "intercept": my, "r_squared": 0.0, "residual_std": 0.0}
        slope = cxy / cxx
        intercept = my - slope * mx
        if cyy <= 1e-15:
            r2 = 1.0 if abs(slope) <= 1e-12 else 0.0
            rss = 0.0
        else:
            r2 = max(0.0, min(1.0, (cxy * cxy) / (cxx * cyy)))
            rss = max(0.0, cyy - slope * cxy)
        dof = max(1, n - 2)
        res_std = math.sqrt(rss / dof)
        return {
            "n": float(n),
            "slope": slope,
            "intercept": intercept,
            "r_squared": r2,
            "residual_std": res_std,
        }

    def forecast(self, steps_ahead: float = 1.0) -> float:
        f = self.fit()
        return f["intercept"] + f["slope"] * (self._last_x + float(steps_ahead))


class EwmaControlChart:
    """Streaming Exponentially Weighted Moving Average with 3-sigma control bands."""

    def __init__(self, alpha: float = 0.20, sigma_mult: float = 3.0) -> None:
        self.alpha = max(0.01, min(1.0, float(alpha)))
        self.sigma_mult = max(1.0, float(sigma_mult))
        self.n: int = 0
        self.mean: float = 0.0
        self._m2: float = 0.0
        self.ewma: float = 0.0

    def update(self, value: float) -> dict[str, Any]:
        x = float(value)
        self.n += 1
        if self.n == 1:
            self.mean = x
            self.ewma = x
            self._m2 = 0.0
            return {"n": 1, "ewma": x, "mean": x, "std": 0.0, "ucl": x, "lcl": x, "out_of_control": False}
        prev_mean = self.mean
        prev_std = math.sqrt(max(0.0, self._m2 / (self.n - 1))) if self.n >= 2 else 0.0
        delta = x - self.mean
        self.mean += delta / self.n
        self._m2 += delta * (x - self.mean)
        std = math.sqrt(max(0.0, self._m2 / (self.n - 1)))
        self.ewma = self.alpha * x + (1.0 - self.alpha) * self.ewma
        factor = math.sqrt(self.alpha / (2.0 - self.alpha))
        # Evaluate against pre-update baseline limits so a sudden spike cannot mask itself.
        ref_mean = prev_mean if self.n >= 5 else self.mean
        ref_std = prev_std if self.n >= 5 else std
        band = self.sigma_mult * ref_std * factor
        ucl = ref_mean + band
        lcl = ref_mean - band
        if self.n >= 5:
            if ref_std > 1e-12:
                ooc = bool(self.ewma > ucl or self.ewma < lcl)
            else:
                ooc = bool(abs(x - ref_mean) > 1e-9)
        else:
            ooc = False
        return {
            "n": self.n,
            "ewma": self.ewma,
            "mean": self.mean,
            "std": std,
            "ucl": ucl,
            "lcl": lcl,
            "out_of_control": ooc,
        }


class FlowBackpressureController:
    """Adaptive flow controller keeping GTK frame latency smooth while persisting 100% of data."""

    def __init__(self) -> None:
        self.frame_ewma = EwmaControlChart(alpha=0.25)
        self.rate_ewma = EwmaControlChart(alpha=0.25)
        self.frame_ols = OnlineLinearRegression(window=32)
        self._tick_idx = 0
        self.mode: str = "normal"  # normal | coalesced | shield
        self.last_events_per_sec: float = 0.0
        self.last_frame_ms: float = 0.0
        self.last_queue_depth: int = 0

    def observe_tick(self, *, events_in_tick: int, frame_ms: float, queue_depth: int, tick_seconds: float = 0.05) -> dict[str, Any]:
        self._tick_idx += 1
        ev_rate = float(events_in_tick) / max(1e-3, float(tick_seconds))
        self.last_events_per_sec = ev_rate
        self.last_frame_ms = float(frame_ms)
        self.last_queue_depth = int(queue_depth)

        f_stat = self.frame_ewma.update(frame_ms)
        r_stat = self.rate_ewma.update(ev_rate)
        f_trend = self.frame_ols.update(float(self._tick_idx), float(frame_ms))

        ewma_ms = float(f_stat["ewma"])
        ewma_rate = float(r_stat["ewma"])
        if ewma_ms > 30.0 or ewma_rate > 1200.0 or queue_depth > 3000:
            self.mode = "shield"
        elif ewma_ms >= 15.0 or ewma_rate > 400.0 or queue_depth > 600:
            self.mode = "coalesced"
        elif self.mode == "shield" and (ewma_ms > 12.0 or queue_depth > 400):
            # Hysteresis prevents oscillation between shield and normal.
            self.mode = "coalesced"
        else:
            self.mode = "normal"

        if self.mode == "shield":
            batch_limit, redraw_ms, pause_pink = 40, 200, True
        elif self.mode == "coalesced":
            batch_limit, redraw_ms, pause_pink = 60, 120, False
        else:
            batch_limit, redraw_ms, pause_pink = 150, 60, False

        return {
            "mode": self.mode,
            "batch_limit": batch_limit,
            "redraw_ms": redraw_ms,
            "pause_pink_dom": pause_pink,
            "frame_ewma_ms": round(ewma_ms, 2),
            "rate_ewma_eps": round(ewma_rate, 1),
            "frame_slope_ms": round(float(f_trend["slope"]), 4),
            "queue_depth": int(queue_depth),
        }

    def summary_badge(self) -> str:
        if self.mode == "normal":
            return f"Flow: normal ({self.last_events_per_sec:.0f} ev/s)"
        if self.mode == "coalesced":
            return f"Flow: coalesced ({self.last_events_per_sec:.0f} ev/s | 100% saved)"
        return f"Flow: shield ({self.last_events_per_sec:.0f} ev/s | 100% saved to disk)"


def export_session_analytics_csv(events_path: Path, out_csv: Path) -> dict[str, Any]:
    """Stream `events.jsonl` into an Excel/Calc-ready CSV with online OLS trend columns."""
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    a_tau_ols = OnlineLinearRegression(window=32)
    phi4_ols = OnlineLinearRegression(window=32)
    rows_written = 0
    a_idx = 0
    p_idx = 0

    with out_csv.open("w", encoding="utf-8", newline="") as out_fh:
        writer = csv.writer(out_fh)
        writer.writerow([
            "seq", "ts", "phase", "model", "status",
            "a_tau", "phi4", "vpin", "latency_ms",
            "a_tau_ols_slope", "a_tau_ols_r2", "phi4_ols_slope", "phi4_ols_r2",
            "event_sha384",
        ])
        if events_path.exists():
            with events_path.open("rb") as in_fh:
                for raw in in_fh:
                    line = raw.strip()
                    if not line:
                        continue
                    try:
                        ev: Mapping[str, Any] = json.loads(line.decode("utf-8"))
                    except Exception:
                        continue
                    a_val = ev.get("a_tau")
                    p_val = ev.get("phi4")
                    a_slope = a_r2 = p_slope = p_r2 = ""
                    if isinstance(a_val, (int, float)):
                        a_idx += 1
                        af = a_tau_ols.update(float(a_idx), float(a_val))
                        a_slope = f"{af['slope']:.6f}"
                        a_r2 = f"{af['r_squared']:.6f}"
                    if isinstance(p_val, (int, float)):
                        p_idx += 1
                        pf = phi4_ols.update(float(p_idx), float(p_val))
                        p_slope = f"{pf['slope']:.6f}"
                        p_r2 = f"{pf['r_squared']:.6f}"
                    writer.writerow([
                        ev.get("seq", ""),
                        ev.get("ts", ""),
                        ev.get("phase", ""),
                        ev.get("spec") or ev.get("model") or ev.get("target") or "",
                        ev.get("trade_action") or ev.get("action") or ev.get("status") or ev.get("quotient_state") or "",
                        "" if a_val is None else a_val,
                        "" if p_val is None else p_val,
                        "" if ev.get("vpin_toxicity_score") is None else ev.get("vpin_toxicity_score"),
                        "" if ev.get("latency_ms") is None else ev.get("latency_ms"),
                        a_slope,
                        a_r2,
                        p_slope,
                        p_r2,
                        ev.get("event_sha384", ""),
                    ])
                    rows_written += 1

    return {
        "path": str(out_csv),
        "rows": rows_written,
        "a_tau_trend": a_tau_ols.fit(),
        "phi4_trend": phi4_ols.fit(),
    }


class OnlineTheilSenRegression:
    """Bounded-window outlier-resistant Theil-Sen median-slope streaming regressor."""

    def __init__(self, window: int = 64) -> None:
        self.window = max(3, int(window))
        self._buf: deque[tuple[float, float]] = deque(maxlen=self.window)

    def update(self, x: float, y: float) -> dict[str, float]:
        self._buf.append((float(x), float(y)))
        return self.fit()

    def fit(self) -> dict[str, float]:
        from .gem_graph_math import spearman_rank_correlation, theil_sen_regression

        xs = [p[0] for p in self._buf]
        ys = [p[1] for p in self._buf]
        res = theil_sen_regression(xs, ys)
        res["spearman_rho"] = spearman_rank_correlation(xs, ys)
        return res


class HoeffdingMartingaleMonitor:
    """Streaming anytime-valid Hoeffding-Ville test supermartingale drift monitor."""

    def __init__(
        self,
        *,
        mu0: float,
        lower: float = 0.0,
        upper: float = 6.0,
        alpha: float = 0.05,
        lam: float | None = None,
    ) -> None:
        self.mu0 = float(mu0)
        self.lower = float(lower)
        self.upper = max(self.lower + 1e-6, float(upper))
        self.alpha = max(1e-6, min(0.5, float(alpha)))
        self.lam = lam
        self._series: list[float] = []

    def update(self, value: float) -> dict[str, Any]:
        from .gem_graph_math import hoeffding_ville_drift_martingale

        self._series.append(float(value))
        res = hoeffding_ville_drift_martingale(
            self._series,
            mu0=self.mu0,
            lower=self.lower,
            upper=self.upper,
            alpha=self.alpha,
            lam=self.lam,
        )
        return {
            "n": res["n"],
            "e_value": res["final_e"],
            "max_e": res["max_e"],
            "threshold": res["threshold"],
            "anytime_p": res["anytime_p_values"][-1] if res["anytime_p_values"] else 1.0,
            "drift_detected": res["drift_detected"],
            "first_crossing_idx": res["first_crossing_idx"],
        }


class EmpiricalBernsteinConfidenceMonitor:
    """Streaming anytime-valid Empirical Bernstein confidence sequence monitor."""

    def __init__(
        self,
        *,
        lower: float = 0.0,
        upper: float = 1.0,
        alpha: float = 0.05,
        lam_cap: float = 0.5,
    ) -> None:
        self.lower = float(lower)
        self.upper = max(self.lower + 1e-6, float(upper))
        self.alpha = max(1e-6, min(0.5, float(alpha)))
        self.lam_cap = max(0.05, min(0.85, float(lam_cap)))
        self._series: list[float] = []

    def update(self, value: float) -> dict[str, Any]:
        from .gem_graph_math import empirical_bernstein_confidence_sequence

        self._series.append(float(value))
        res = empirical_bernstein_confidence_sequence(
            self._series,
            lower=self.lower,
            upper=self.upper,
            alpha=self.alpha,
            lam_cap=self.lam_cap,
        )
        return {
            "n": res["n"],
            "mean": res["final_mean"],
            "eb_low": res["final_eb_ci"][0],
            "eb_high": res["final_eb_ci"][1],
            "hoeffding_low": res["final_hoeffding_ci"][0],
            "hoeffding_high": res["final_hoeffding_ci"][1],
            "width_ratio_eb_vs_hoeffding": res["width_ratio_eb_vs_hoeffding"],
        }

