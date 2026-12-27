"""Pillar 6 Clean-Room 4D Boundary Sweeper, Ambiguity-Refusing Telemetry Mapper,
& Optional Read-Only Local Crash-Trace Replay Helpers.

100% clean-room Python 3 stdlib implementation:
  1. `Adaptive4DBoundaryExplorer`: adaptively refines `(tau, phi4_min, vpin_cap, l2_ways)`
     cells where decision boundaries transition (`ALLOW <-> ABSTAIN`), detecting unsafe
     parameter cliffs before deployment.
  2. `AmbiguityRefusingTelemetryMapper`: bounded-memory streaming signal classifier that
     classifies every observed signal strictly into `EXACT`, `CORROBORATED`, `AMBIGUOUS`,
     or `UNMAPPED` and refuses to guess when two telemetry channels match identically.
  3. `replay_local_pcap_desync` & `replay_local_strobe_storm`: optional read-only local
     replay helpers for mounted capture datasets (skipping cleanly when absent; never
     bundling external captures in git).

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import gzip
import pathlib
import re
import struct
from typing import Any, Callable, Mapping, Sequence

from .ccpm_kernel import constitutional_metadata
from .ccpm_math import (
    ConjugateKernelFilter,
    accessible_volume_a_tau,
    foster_lyapunov_drift_check,
    quartic_sharpness_phi4,
)
from .cern_interlock import ResonantTriggerVeto

CERN_STRESS_CONTRACT: str = "gem-cern-stress/v1.0"


# ---------------------------------------------------------------------------
# 1. Adaptive 4D Parameter Boundary Explorer (tau x Phi_4 x VPIN x L2_ways)
# ---------------------------------------------------------------------------


def default_bicameral_gate_predicate(
    tau: float,
    phi4_min: float,
    vpin_cap: float,
    l2_ways: int,
    *,
    probs: Sequence[float] = (0.72, 0.16, 0.08, 0.04),
    observed_vpin: float = 0.32,
) -> bool:
    """Evaluate whether a candidate 4D parameter point permits commit without cliff failure."""
    a_tau = accessible_volume_a_tau(probs, tau=tau)
    phi4 = quartic_sharpness_phi4(probs)
    # Require single clear superlevel option OR sufficient quartic sharpness, bounded VPIN, and >= 8 L2 ways
    return bool(a_tau <= 1 and phi4 >= phi4_min and observed_vpin <= vpin_cap and l2_ways >= 8)


class Adaptive4DBoundaryExplorer:
    """Coarse-to-fine 4D parameter sweeper zooming into decision boundary cliffs."""

    def __init__(
        self,
        predicate: Callable[[float, float, float, int], bool] = default_bicameral_gate_predicate,
    ) -> None:
        self._predicate = predicate

    def explore(
        self,
        *,
        tau_range: tuple[float, float] = (0.05, 0.30),
        phi4_range: tuple[float, float] = (0.45, 0.85),
        vpin_range: tuple[float, float] = (0.20, 0.60),
        l2_ways_values: Sequence[int] = (4, 8, 12, 16),
        coarse_steps: int = 4,
        refine_steps: int = 3,
    ) -> dict[str, Any]:
        """Sweep coarse 4D grid and adaptively refine adjacent cells that flip outcome."""
        def _linspace(lo: float, hi: float, n: int) -> list[float]:
            if n <= 1:
                return [lo]
            return [lo + (hi - lo) * i / (n - 1) for i in range(n)]

        taus = _linspace(tau_range[0], tau_range[1], coarse_steps)
        phi4s = _linspace(phi4_range[0], phi4_range[1], coarse_steps)
        vpins = _linspace(vpin_range[0], vpin_range[1], coarse_steps)
        ways = list(l2_ways_values)

        evals = 0
        coarse_grid: dict[tuple[int, int, int, int], bool] = {}
        for i, t in enumerate(taus):
            for j, p in enumerate(phi4s):
                for k, v in enumerate(vpins):
                    for w_idx, w in enumerate(ways):
                        coarse_grid[(i, j, k, w_idx)] = bool(self._predicate(t, p, v, w))
                        evals += 1

        # Detect boundary cliff transitions along each axis
        cliffs: list[dict[str, Any]] = []
        refined_points = 0
        for i in range(len(taus)):
            for j in range(len(phi4s)):
                for k in range(len(vpins)):
                    for w_idx in range(len(ways)):
                        val = coarse_grid[(i, j, k, w_idx)]
                        neighbors = [
                            ("tau", (i + 1, j, k, w_idx)),
                            ("phi4", (i, j + 1, k, w_idx)),
                            ("vpin", (i, j, k + 1, w_idx)),
                            ("l2_ways", (i, j, k, w_idx + 1)),
                        ]
                        for axis, nb in neighbors:
                            if nb in coarse_grid and coarse_grid[nb] != val:
                                # Zoom adaptively between coarse cell and flipped neighbor
                                t0, p0, v0, w0 = taus[i], phi4s[j], vpins[k], ways[w_idx]
                                t1, p1, v1, w1 = taus[nb[0]], phi4s[nb[1]], vpins[nb[2]], ways[nb[3]]
                                lo_frac, hi_frac = 0.0, 1.0
                                for _ in range(refine_steps):
                                    mid = 0.5 * (lo_frac + hi_frac)
                                    tm = t0 + (t1 - t0) * mid
                                    pm = p0 + (p1 - p0) * mid
                                    vm = v0 + (v1 - v0) * mid
                                    wm = int(round(w0 + (w1 - w0) * mid))
                                    mv = bool(self._predicate(tm, pm, vm, wm))
                                    evals += 1
                                    refined_points += 1
                                    if mv == val:
                                        lo_frac = mid
                                    else:
                                        hi_frac = mid
                                mid = 0.5 * (lo_frac + hi_frac)
                                cliffs.append(
                                    {
                                        "axis": axis,
                                        "tau": round(t0 + (t1 - t0) * mid, 5),
                                        "phi4_min": round(p0 + (p1 - p0) * mid, 5),
                                        "vpin_cap": round(v0 + (v1 - v0) * mid, 5),
                                        "l2_ways": int(round(w0 + (w1 - w0) * mid)),
                                        "transition": f"{val}->{not val}",
                                    }
                                )

        return {
            "contract": CERN_STRESS_CONTRACT,
            "total_evaluations": evals,
            "coarse_cells": len(coarse_grid),
            "cliff_count": len(cliffs),
            "refined_points": refined_points,
            "cliffs_sample": cliffs[:16],
            "constitutional": constitutional_metadata(),
        }


# ---------------------------------------------------------------------------
# 2. Ambiguity-Refusing Streaming Telemetry Mapper
# ---------------------------------------------------------------------------


class AmbiguityRefusingTelemetryMapper:
    """Bounded-memory waveform fingerprint classifier that refuses to guess on ties.

    Classifications:
      - `EXACT`        : Unique reference signature matches within `exact_tol`
      - `CORROBORATED` : Unique reference signature matches within `corr_tol`
      - `AMBIGUOUS`    : Two or more reference signatures tie within `corr_tol` (refuses to guess!)
      - `UNMAPPED`     : No reference signature within `corr_tol`
    """

    def __init__(self, *, exact_tol: float = 0.02, corr_tol: float = 0.12) -> None:
        self.exact_tol = float(exact_tol)
        self.corr_tol = float(corr_tol)
        self._refs: dict[str, tuple[float, ...]] = {}

    @staticmethod
    def _fingerprint(samples: Sequence[float]) -> tuple[float, float, float, float]:
        if not samples:
            return (0.0, 0.0, 0.0, 0.0)
        n = float(len(samples))
        mean = sum(samples) / n
        mn = min(samples)
        mx = max(samples)
        # Bounded-memory transition density
        edges = sum(1 for a, b in zip(samples, samples[1:]) if abs(b - a) > 1e-6)
        edge_rate = edges / max(1.0, n - 1.0)
        return (mean, mn, mx, edge_rate)

    def register_reference(self, name: str, samples: Sequence[float]) -> None:
        self._refs[str(name)] = self._fingerprint(samples)

    def classify(self, observed_samples: Sequence[float]) -> dict[str, Any]:
        fp = self._fingerprint(observed_samples)
        dists: list[tuple[float, str]] = []
        for nm, rfp in sorted(self._refs.items()):
            d = sum(abs(a - b) for a, b in zip(fp, rfp)) / float(len(fp))
            dists.append((d, nm))
        dists.sort(key=lambda x: (x[0], x[1]))

        if not dists or dists[0][0] > self.corr_tol:
            return {
                "classification": "UNMAPPED",
                "matched_signal": None,
                "candidates": [],
                "min_distance": round(dists[0][0], 6) if dists else None,
            }

        close = [nm for d, nm in dists if d <= self.corr_tol and (d - dists[0][0]) <= self.exact_tol]
        if len(close) > 1:
            return {
                "classification": "AMBIGUOUS",
                "matched_signal": None,
                "candidates": close,
                "min_distance": round(dists[0][0], 6),
            }

        best_d, best_nm = dists[0]
        label = "EXACT" if best_d <= self.exact_tol else "CORROBORATED"
        return {
            "classification": label,
            "matched_signal": best_nm,
            "candidates": [best_nm],
            "min_distance": round(best_d, 6),
        }


# ---------------------------------------------------------------------------
# 3. Optional Read-Only Local Capture Replay (Auto-Skips When Absent)
# ---------------------------------------------------------------------------


def replay_local_pcap_desync(pcap_path: pathlib.Path) -> dict[str, Any]:
    """Read-only PCAP timestamp/packet replay detecting microsecond burst desyncs."""
    if not pcap_path.is_file():
        return {"available": False, "path": str(pcap_path)}
    raw = pcap_path.read_bytes()
    if len(raw) < 24:
        return {"available": True, "valid_pcap": False, "packet_count": 0}
    magic = struct.unpack("<I", raw[:4])[0]
    endian = "<" if magic in (0xA1B2C3D4, 0xA1B23C4D) else ">"
    ns_scale = magic in (0xA1B23C4D, 0x4D3CB2A1)
    offset = 24
    timestamps_us: list[float] = []
    lengths: list[int] = []
    while offset + 16 <= len(raw):
        ts_sec, ts_sub, incl_len, _orig_len = struct.unpack(endian + "IIII", raw[offset : offset + 16])
        offset += 16 + incl_len
        t_us = ts_sec * 1_000_000.0 + (ts_sub / 1000.0 if ns_scale else float(ts_sub))
        timestamps_us.append(t_us)
        lengths.append(incl_len)

    deltas_us = [round(b - a, 3) for a, b in zip(timestamps_us, timestamps_us[1:])]
    sub_100us_bursts = [d for d in deltas_us if 0.0 <= d <= 100.0]
    fftv = ResonantTriggerVeto(match_level=4, run_mode=True)
    veto_hits = 0
    if timestamps_us:
        t0 = timestamps_us[0]
        for t_us in timestamps_us:
            tick_25ns = max(0, int(round((t_us - t0) * 40.0)))
            res = fftv.observe_trigger(tick_25ns)
            if res.get("veto_active"):
                veto_hits += 1

    return {
        "available": True,
        "valid_pcap": True,
        "packet_count": len(timestamps_us),
        "min_delta_us": min(deltas_us) if deltas_us else None,
        "sub_100us_burst_count": len(sub_100us_bursts),
        "fftv_veto_hits": veto_hits,
        "max_packet_bytes": max(lengths) if lengths else 0,
    }


def replay_local_strobe_storm(
    strobe_gz_path: pathlib.Path,
    *,
    max_frames: int = 250_000,
) -> dict[str, Any]:
    """Read-only streaming replay of strobe-delay capture through VPIN, RACUSUM, & Foster-Lyapunov."""
    if not strobe_gz_path.is_file():
        return {"available": False, "path": str(strobe_gz_path)}

    frame_re = re.compile(r"^\s*(\d+)\s+([0-9]+\.[0-9]+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(.*)$")
    bayes_filter = ConjugateKernelFilter(num_states=2, cusum_threshold=4.0)
    prev_state = 0

    clean_frames = 0
    storm_frames = 0
    corrupt_ethertype_frames = 0
    first_storm_frame: int | None = None
    first_storm_time_s: float | None = None
    racusum_tripped_frame: int | None = None
    lyapunov_drift_violations: int = 0
    peak_vpin: float = 0.0
    prev_ts_s: float | None = None
    prev_sysdat = {"queues": [{"waiters": []}], "virtual_consoles": [{"vout_fifo_depth": 0, "filefull": False}]}
    bucket_tx = 0
    bucket_rx = 0
    bucket_storm = 0

    with gzip.open(strobe_gz_path, "rt", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if not line or line[0] in ("0", "N", "\n"):
                continue
            m = frame_re.match(line)
            if not m:
                continue
            fnum = int(m.group(1))
            ts_s = float(m.group(2))
            src = m.group(3)
            proto = m.group(5)
            dt_us = (ts_s - prev_ts_s) * 1_000_000.0 if prev_ts_s is not None else 1000.0
            prev_ts_s = ts_s

            bad_proto = proto != "0x8765"
            if bad_proto:
                corrupt_ethertype_frames += 1
            # Storm signature: corrupted EtherType OR microsecond unidirectional flood (< 15 us)
            is_storm = bool(bad_proto or (dt_us < 15.0 and not src.startswith("IntelCor")))
            if src.startswith("IntelCor"):
                bucket_tx += 1
            else:
                bucket_rx += 1

            if is_storm:
                storm_frames += 1
                bucket_storm += 1
                if first_storm_frame is None:
                    first_storm_frame = fnum
                    first_storm_time_s = ts_s
            else:
                clean_frames += 1

            # Evaluate directional VPIN, ConjugateKernelFilter RACUSUM, & Foster-Lyapunov every 500 frames
            if (bucket_tx + bucket_rx) >= 500:
                total = float(bucket_tx + bucket_rx)
                # Order-flow imbalance VPIN: |V_rx - V_tx| / (V_rx + V_tx) -> 0.0 balanced, 1.0 unidirectional storm
                v_val = abs(bucket_rx - bucket_tx) / total
                if v_val > peak_vpin:
                    peak_vpin = v_val
                next_state = 1 if (bucket_storm >= 25 or v_val >= 0.80) else 0
                upd = bayes_filter.update_transition(prev_state, next_state, expected_fault_p=0.05, fault_state=1)
                prev_state = next_state
                if upd.get("alarm") and racusum_tripped_frame is None:
                    racusum_tripped_frame = fnum
                cur_sysdat = {
                    "queues": [{"waiters": list(range(min(64, bucket_storm)))}],
                    "virtual_consoles": [{"vout_fifo_depth": bucket_storm, "filefull": bucket_storm > 25}],
                }
                drift = foster_lyapunov_drift_check(prev_sysdat, cur_sysdat)
                if drift.get("drift_delta", 0.0) > 0.0:
                    lyapunov_drift_violations += 1
                prev_sysdat = cur_sysdat
                bucket_tx = 0
                bucket_rx = 0
                bucket_storm = 0

            if (clean_frames + storm_frames) >= max_frames:
                break

    return {
        "available": True,
        "frames_parsed": clean_frames + storm_frames,
        "clean_frames": clean_frames,
        "storm_frames": storm_frames,
        "corrupt_ethertype_frames": corrupt_ethertype_frames,
        "first_storm_frame": first_storm_frame,
        "first_storm_time_s": round(first_storm_time_s, 6) if first_storm_time_s is not None else None,
        "racusum_tripped_frame": racusum_tripped_frame,
        "racusum_alarms": bayes_filter.alarms,
        "peak_vpin": round(peak_vpin, 4),
        "lyapunov_drift_violations": lyapunov_drift_violations,
    }


__all__ = [
    "Adaptive4DBoundaryExplorer",
    "AmbiguityRefusingTelemetryMapper",
    "CERN_STRESS_CONTRACT",
    "default_bicameral_gate_predicate",
    "replay_local_pcap_desync",
    "replay_local_strobe_storm",
]
