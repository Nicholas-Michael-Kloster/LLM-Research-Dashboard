"""Vishkin PRAM-to-XMT Parallel Scheduling & Conflict-Free Scatter for GEM.

Pure Python stdlib module translating key algorithms from *Handbook of Parallel
Computing* (Chapter 5, Uzi Vishkin et al., pages 5-14 to 5-37) into deterministic
0-token primitives for GEM (`LLM-Research-Dashboard`):

  1. Conflict-Free Prefix-Sum Bucket Scatter (Sec. 5.11, Fig. 5.11):
     `pos[j] = global_ps[bucket[j]] + ps[i, bucket[j]] + serial[j]`
     Groups 50,000+ telemetry events deterministically with zero write contention.
  2. CSR Asymmetric Partitioner & Skewed-Degree Priority Scheduler (Sec. 5.9.4 & 5.12):
     Pre-computes CSR work prefix sums, schedules heaviest prompts/models first to
     avoid `work(small) + depth(deep)` stragglers, shrinks tail chunks (Sec. 5.6.2),
     and collapses safely to single-slot `GQD = 0` sequential batching when `workers == 1`
     (e.g., Ollama `-np 1`).
  3. XMT Regime & Crossover Evaluator (Eqs. 5.7-5.18, Fig. 5.4, 5.5, 5.7):
     Evaluates Subsaturated vs. Saturated regimes, optimal fan-in `k*`, LSRTM,
     gatekeeper queuing delay (`GQD`), and Flattened vs. `k`-Spawn frontier crossover.
"""
from __future__ import annotations

import math
import random
from typing import Any, Callable, Sequence, TypeVar

T = TypeVar("T")


def conflict_free_bucket_scatter(
    items: Sequence[T],
    bucket_fn: Callable[[T], int],
    num_buckets: int,
    *,
    num_blocks: int = 4,
    use_bent_scatter: bool = False,
    bent_whitening_mask: int = 0x5A,
) -> tuple[list[T], list[int]]:
    """Deterministic 2-pass conflict-free bucket scatter (Vishkin Ch. 5 Sec. 5.11, Fig. 5.11).

    Splits `items` into `p = num_blocks` blocks `B_0..B_{p-1}`, computes per-block
    bucket counts `c_{ij}` and intra-block ranks `serial[j]`, computes column prefix
    sums `ps[i, b]` and global bucket offsets `global_ps[b]`, and writes every element
    directly to `pos[j] = global_ps[b] + ps[i, b] + serial[j]`.

    When `use_bent_scatter=True` and `num_buckets` is a power of 2 in `{2, 4, 8, 16}`,
    maps `bucket_fn(item)` through a Vectorial Maiorana-McFarland bent function
    (Nyberg `m <= n/2`, exact `2^(n-m)` differential uniformity) for adversarial
    multi-lane contention avoidance.
    """
    n = len(items)
    b_cnt = max(1, int(num_buckets))
    if n == 0:
        return [], [0] * (b_cnt + 1)

    bent_m = 0
    if use_bent_scatter and b_cnt in (2, 4, 8, 16):
        from caustic.ccpm_math import vectorial_maiorana_mcfarland_bucket

        bent_m = int(round(math.log2(b_cnt)))

    p = max(1, min(int(num_blocks), n))
    block_edges = [(i * n) // p for i in range(p + 1)]

    # Pass 1: local counts c[i][b], bucket tags, and intra-block ranks serial[j]
    counts: list[list[int]] = [[0] * b_cnt for _ in range(p)]
    item_buckets: list[int] = [0] * n
    serial_ranks: list[int] = [0] * n

    for bi in range(p):
        lo, hi = block_edges[bi], block_edges[bi + 1]
        c_row = counts[bi]
        for j in range(lo, hi):
            raw_b = int(bucket_fn(items[j]))
            if bent_m > 0:
                b = vectorial_maiorana_mcfarland_bucket(
                    raw_b, n_bits=max(2 * bent_m, 8), m_bits=bent_m, whitening_mask=bent_whitening_mask
                )
            else:
                b = raw_b
            if b < 0 or b >= b_cnt:
                raise ValueError(f"Bucket index {b} out of range [0, {b_cnt})")
            item_buckets[j] = b
            serial_ranks[j] = c_row[b]
            c_row[b] += 1

    # Pass 2: column prefix sums ps[i][b] and global prefix sums global_ps[b]
    ps: list[list[int]] = [[0] * b_cnt for _ in range(p)]
    col_sums: list[int] = [0] * b_cnt
    for b in range(b_cnt):
        running = 0
        for bi in range(p):
            ps[bi][b] = running
            running += counts[bi][b]
        col_sums[b] = running

    global_ps: list[int] = [0] * (b_cnt + 1)
    for b in range(b_cnt):
        global_ps[b + 1] = global_ps[b] + col_sums[b]

    # Pass 3: conflict-free direct scatter pos[j] = global_ps[b] + ps[i, b] + serial[j]
    result: list[Any] = [None] * n
    for bi in range(p):
        lo, hi = block_edges[bi], block_edges[bi + 1]
        ps_row = ps[bi]
        for j in range(lo, hi):
            b = item_buckets[j]
            pos = global_ps[b] + ps_row[b] + serial_ranks[j]
            result[pos] = items[j]

    return result, global_ps


def csr_asymmetric_partition(
    work_weights: Sequence[float],
    workers: int,
    *,
    shrink_tail: bool = True,
) -> dict[str, Any]:
    """Asymmetric CSR work partitioning + skewed-degree heaviest-first priority schedule.

    Implements Vishkin Sec. 5.12 (CSR work prefix sums), Sec. 5.9.4 (heaviest-first LPT
    to prevent skewed-degree stragglers), Sec. 5.6.2 (shrinking tail chunks), and an
    explicit `p = 1` single-slot guard (`gqd = 0.0`, preventing Ollama `-np 1` deadlocks).
    """
    n = len(work_weights)
    p = max(1, int(workers))
    weights = [max(1e-6, float(w)) for w in work_weights]

    csr_prefix: list[float] = [0.0]
    for w in weights:
        csr_prefix.append(round(csr_prefix[-1] + w, 6))

    if n == 0:
        return {
            "workers": p,
            "single_slot_guard": p == 1,
            "gqd_expected": 0.0,
            "csr_work_prefix": [0.0],
            "worker_indices": [[] for _ in range(p)],
            "worker_loads": [0.0] * p,
            "lpt_makespan": 0.0,
            "fifo_makespan": 0.0,
            "tail_chunk_sizes": [],
        }

    # Single-slot guard (e.g., Ollama -np 1): strictly sequential, zero queuing deadlock
    if p == 1:
        total = sum(weights)
        return {
            "workers": 1,
            "single_slot_guard": True,
            "gqd_expected": 0.0,
            "csr_work_prefix": csr_prefix,
            "worker_indices": [list(range(n))],
            "worker_loads": [round(total, 6)],
            "lpt_makespan": round(total, 6),
            "fifo_makespan": round(total, 6),
            "tail_chunk_sizes": [n],
        }

    # Heaviest-first priority order (Sec. 5.9.4)
    ranked = sorted(range(n), key=lambda idx: (-weights[idx], idx))
    loads = [0.0] * p
    buckets: list[list[int]] = [[] for _ in range(p)]
    for idx in ranked:
        wid = min(range(p), key=lambda w: loads[w])
        loads[wid] += weights[idx]
        buckets[wid].append(idx)

    # Baseline FIFO makespan for comparison
    fifo_loads = [0.0] * p
    for idx in range(n):
        wid = min(range(p), key=lambda w: fifo_loads[w])
        fifo_loads[wid] += weights[idx]

    # Shrinking-tail chunk schedule (Sec. 5.6.2 [47])
    chunks: list[int] = []
    rem = n
    if shrink_tail:
        while rem > 0:
            c = 1 if rem <= p else max(1, math.ceil(rem / float(2 * p)))
            take = min(rem, c)
            chunks.append(take)
            rem -= take
    else:
        c = max(1, math.ceil(n / float(p)))
        while rem > 0:
            take = min(rem, c)
            chunks.append(take)
            rem -= take

    lpt_ms = max(loads)
    fifo_ms = max(fifo_loads)
    return {
        "workers": p,
        "single_slot_guard": False,
        "gqd_expected": 0.0,
        "csr_work_prefix": csr_prefix,
        "worker_indices": buckets,
        "worker_loads": [round(x, 6) for x in loads],
        "lpt_makespan": round(lpt_ms, 6),
        "fifo_makespan": round(fifo_ms, 6),
        "speedup_vs_fifo": round(fifo_ms / max(1e-9, lpt_ms), 4),
        "tail_chunk_sizes": chunks,
    }


def evaluate_xmt_regimes(
    n_items: int,
    workers: int,
    *,
    r_latency: float = 24.0,
    mode: str = "sync",
) -> dict[str, Any]:
    """Evaluate Vishkin XMT execution regime, optimal arity k*, LSRTM, and strategy."""
    n = max(1, int(n_items))
    p = max(1, int(workers))
    r = max(0.0, float(r_latency))

    if p == 1 or n <= 1:
        return {
            "n": n,
            "workers": p,
            "regime": "SERIAL_SINGLE_SLOT" if p == 1 else "TRIVIAL",
            "optimal_k": 2,
            "lsrtm": 1.0,
            "queuing_delay": 0.0,
            "recommended_strategy": "SERIAL_CLUSTER",
        }

    regime = "SATURATED" if n > p else "SUBSATURATED"
    c_par = min(n, p)
    best_k = 2
    best_total = float("inf")
    best_lsrtm = 0.0
    best_qd = 0.0

    for k in range(2, 17):
        log_k_n = math.log(max(2, c_par), k)
        log_k_p = math.log(max(1, min(p, c_par)), k)
        nodes_sat = max(0.0, (c_par - min(p, c_par - 1) - 1.0) / float(k - 1))
        if mode == "no_busy_wait":
            lsrtm = 4.0 * log_k_n + 6.0
            qd = (k - 1.0) * log_k_n
            depth = lsrtm * r + (11.0 + 9.0 * k) * log_k_n + 2.0 * k + 55.0
            c_node = 11.0 + 8.0 * k
            work = (6.0 + 18.0 * c_par + c_node * nodes_sat) / float(p) + c_node * log_k_p
        else:
            lsrtm = 4.0 * log_k_n + 3.0
            qd = 0.0
            depth = lsrtm * r + (7.0 * k + 18.0) * log_k_n + 2.0 * k + 39.0
            c_node = 7.0 * k + 4.0
            work = (3.0 * c_par + c_node * nodes_sat) / float(p) + c_node * log_k_p
        tot = depth + work
        if tot < best_total:
            best_total = tot
            best_k = k
            best_lsrtm = lsrtm
            best_qd = qd

    strategy = "FLATTENED_PREFIX_SUM" if n >= 4 * p else "K_SPAWN"
    return {
        "n": n,
        "workers": p,
        "r_latency": r,
        "mode": mode,
        "regime": regime,
        "cluster_crossover_c": c_par,
        "optimal_k": best_k,
        "lsrtm": round(best_lsrtm, 4),
        "queuing_delay": round(best_qd, 4),
        "estimated_cycles": round(best_total, 4),
        "recommended_strategy": strategy,
    }


def fepia_allocate_evals(
    prompt_costs: Sequence[float],
    workers: int,
    *,
    tau: float = 1.25,
) -> dict[str, Any]:
    """Allocate uncertain CoT eval prompts across backends maximizing FePIA robustness radius (Ch. 41 Eq. 41.4).

    Assigns prompts heaviest-first to whichever lane maximizes the post-assignment
    worst-case Euclidean robustness radius `min_j (tau * M_orig - F_j) / sqrt(n_j)`.
    """
    p = max(1, int(workers))
    tau_val = max(1.01, float(tau))
    costs = [max(1e-6, float(c)) for c in prompt_costs]
    if not costs:
        return {
            "workers": p,
            "tau": tau_val,
            "m_orig": 0.0,
            "min_robustness_radius": 0.0,
            "worker_radii": [0.0] * p,
            "worker_loads": [0.0] * p,
            "worker_indices": [[] for _ in range(p)],
        }

    ranked = sorted(range(len(costs)), key=lambda idx: (-costs[idx], idx))
    loads = [0.0] * p
    counts = [0] * p
    buckets: list[list[int]] = [[] for _ in range(p)]

    for idx in ranked:
        cost = costs[idx]
        best_w = 0
        best_score = (-float("inf"), -float("inf"))
        for w in range(p):
            cand_loads = list(loads)
            cand_counts = list(counts)
            cand_loads[w] += cost
            cand_counts[w] += 1
            m_cand = max(cand_loads)
            bound = tau_val * m_cand
            radii = [
                (bound - cand_loads[j]) / math.sqrt(float(max(1, cand_counts[j])))
                for j in range(p)
            ]
            # Primary: maximize worst-case FePIA radius; secondary: minimize makespan
            score = (min(radii), -m_cand)
            if score > best_score:
                best_score = score
                best_w = w
        loads[best_w] += cost
        counts[best_w] += 1
        buckets[best_w].append(idx)

    m_orig = max(loads)
    bound = tau_val * m_orig
    final_radii = [
        round((bound - loads[j]) / math.sqrt(float(max(1, counts[j]))), 6)
        for j in range(p)
    ]
    return {
        "workers": p,
        "tau": tau_val,
        "m_orig": round(m_orig, 6),
        "min_robustness_radius": min(final_radii),
        "worker_radii": final_radii,
        "worker_loads": [round(x, 6) for x in loads],
        "worker_counts": counts,
        "worker_indices": buckets,
    }


def pre_permute_and_stripe(
    items: Sequence[T],
    num_lanes: int,
    *,
    seed: int = 0,
) -> dict[str, Any]:
    """Deterministic seeded pre-permutation + cyclic i mod D striping (Ch. 6 Thm. 6.9, Fig. 6.2 & Ch. 8 Sec. 8.6.3).

    Eliminates adversarial or clustered heavy-prompt bursts across parallel workers and
    achieves the tight `(n + 1) / 2` expected immobile-hider discovery cost for GEM fuzzing.
    """
    n = len(items)
    d = max(1, int(num_lanes))
    order = list(range(n))
    rng = random.Random(int(seed))
    rng.shuffle(order)
    lanes: list[list[T]] = [[] for _ in range(d)]
    lane_indices: list[list[int]] = [[] for _ in range(d)]
    for pos, orig_idx in enumerate(order):
        lane = pos % d
        lanes[lane].append(items[orig_idx])
        lane_indices[lane].append(orig_idx)
    return {
        "count": n,
        "num_lanes": d,
        "seed": int(seed),
        "minimax_expected_discovery_steps": round((n + 1) / 2.0, 4) if n > 0 else 0.0,
        "permuted_indices": order,
        "lane_indices": lane_indices,
        "lanes": lanes,
    }


def starvation_and_pressure_guard(
    active_workers: int,
    max_safe_workers: int,
    utilization: float,
    a_tau: int,
    *,
    m4_root: float = 0.5,
) -> dict[str, Any]:
    """Correct-path starvation & KV/register spilling guard (Ch. 7 mpeg2 failure mode & Fig. 7.15)."""
    act = max(0, int(active_workers))
    cap = max(1, int(max_safe_workers))
    util = max(0.0, min(1.0, float(utilization)))
    a_val = max(0, int(a_tau))
    m4 = max(0.0, min(1.0, float(m4_root)))

    if act >= cap:
        action = "THROTTLE_PRESSURE_CLIFF"
        allow_spec = False
        reason = f"Active workers ({act}) reached spilling ceiling ({cap}); hold speculative fan-out to avoid Fig. 7.15 thrash."
    elif util >= 0.85 and (a_val >= 2 or m4 < 0.45):
        action = "THROTTLE_STARVATION_RISK"
        allow_spec = False
        reason = f"High utilization ({util:.2f}) with multi-modal uncertainty (A_tau={a_val}, M4={m4:.2f}); failed speculation risks starving correct path (Ch. 7 mpeg2)."
    else:
        action = "ALLOW_SPECULATIVE"
        allow_spec = True
        reason = "Compute headroom and predictability support speculative peer probing."

    return {
        "action": action,
        "allow_speculative": allow_spec,
        "active_workers": act,
        "max_safe_workers": cap,
        "utilization": round(util, 4),
        "a_tau": a_val,
        "m4_root": round(m4, 4),
        "reason": reason,
    }


def lsrtm_qd_accounting(
    stage_round_trips: Sequence[int],
    queue_waits_ms: Sequence[float],
) -> dict[str, Any]:
    """Orthogonal critical-path round trips (LSRTM) vs. queuing delay (QD) accounting (Ch. 5 pp. 5-41..47)."""
    rtms = [max(0, int(x)) for x in stage_round_trips]
    qds = [max(0.0, float(x)) for x in queue_waits_ms]
    total_lsrtm = sum(rtms)
    total_qd_ms = round(sum(qds), 4)
    max_qd_ms = round(max(qds), 4) if qds else 0.0
    dominant = "QUEUE_CONTENTION" if total_qd_ms > 50.0 * max(1, total_lsrtm) else "ROUND_TRIP_DEPTH"
    return {
        "stages": len(rtms),
        "lsrtm_total": total_lsrtm,
        "qd_total_ms": total_qd_ms,
        "qd_max_stage_ms": max_qd_ms,
        "dominant_bottleneck": dominant,
    }


def black_hole_canary_plan(endpoints: Sequence[str]) -> dict[str, Any]:
    """2-probe cautious-walk Black Hole Search canary schedule (Ch. 8 Sec. 8.7.2, 2n log n + O(n) bound)."""
    eps = [str(e) for e in endpoints]
    n = len(eps)
    if n == 0:
        return {
            "endpoint_count": 0,
            "required_probes": 0,
            "upper_bound_moves": 0,
            "probe_a_order": [],
            "probe_b_order": [],
        }
    probe_a = list(eps)
    probe_b = list(reversed(eps))
    upper_moves = int(math.ceil(2.0 * n * math.log2(max(2, n)) + 2.0 * n)) if n >= 2 else 1
    return {
        "endpoint_count": n,
        "required_probes": 2 if n >= 2 else 1,
        "whiteboard_bits_per_node": max(1, int(math.ceil(math.log2(max(2, n))))),
        "upper_bound_moves": upper_moves,
        "probe_a_order": probe_a,
        "probe_b_order": probe_b,
        "protocol": "cautious_walk_mark_before_enter",
    }


def expected_two_pass_verify(
    items: Sequence[T],
    key_fn: Callable[[T], Any] | None = None,
    *,
    chunk_size: int = 64,
) -> dict[str, Any]:
    """Optimistic chunked sort with O(1)-memory streaming monotonicity check & exact fallback (Ch. 6 Thm. 6.5)."""
    n = len(items)
    k_fn = key_fn if key_fn is not None else (lambda x: x)
    if n <= 1:
        return {
            "count": n,
            "passes": 1,
            "fallback_triggered": False,
            "monotonic_verified": True,
            "sorted_items": list(items),
        }

    c_sz = max(2, int(chunk_size))
    # Pass 1: form sorted chunks of length c_sz
    chunks = [sorted(items[i : i + c_sz], key=k_fn) for i in range(0, n, c_sz)]
    if len(chunks) == 1:
        return {
            "count": n,
            "passes": 1,
            "fallback_triggered": False,
            "monotonic_verified": True,
            "sorted_items": chunks[0],
        }

    # Pass 2: odd-even sliding-window merge across adjacent chunks + O(1) prev_max monotonicity check
    out: list[T] = []
    prev_max_key: Any = None
    inversion = False
    buf = list(chunks[0])
    for idx in range(1, len(chunks)):
        merged = sorted(buf + chunks[idx], key=k_fn)
        half = len(buf)
        flush = merged[:half]
        buf = merged[half:]
        if flush:
            first_k = k_fn(flush[0])
            if prev_max_key is not None and first_k < prev_max_key:
                inversion = True
                break
            prev_max_key = k_fn(flush[-1])
            out.extend(flush)

    if not inversion and buf:
        if prev_max_key is not None and k_fn(buf[0]) < prev_max_key:
            inversion = True
        else:
            out.extend(buf)

    if inversion:
        # Exact deterministic fallback guarantees 100% sorted output
        return {
            "count": n,
            "passes": 3,
            "fallback_triggered": True,
            "monotonic_verified": True,
            "sorted_items": sorted(items, key=k_fn),
        }

    return {
        "count": n,
        "passes": 2,
        "fallback_triggered": False,
        "monotonic_verified": True,
        "sorted_items": out,
    }
