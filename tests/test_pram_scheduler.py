"""Deterministic unit tests for Vishkin PRAM-to-XMT scheduler & conflict-free scatter."""
from __future__ import annotations

import unittest

from caustic.pram_scheduler import (
    black_hole_canary_plan,
    conflict_free_bucket_scatter,
    csr_asymmetric_partition,
    evaluate_xmt_regimes,
    expected_two_pass_verify,
    fepia_allocate_evals,
    lsrtm_qd_accounting,
    pre_permute_and_stripe,
    starvation_and_pressure_guard,
)


class TestPramScheduler(unittest.TestCase):
    def test_conflict_free_bucket_scatter_50k_exact_stable_parity(self) -> None:
        # 50,000 synthetic GEM telemetry rows across 7 buckets (models / states)
        n = 50_000
        num_buckets = 7
        rows = [{"seq": i, "bucket": (i * 37 + (i // 13)) % num_buckets} for i in range(n)]
        scattered, offsets = conflict_free_bucket_scatter(
            rows,
            lambda r: r["bucket"],
            num_buckets=num_buckets,
            num_blocks=8,
        )
        self.assertEqual(len(scattered), n)
        self.assertEqual(offsets[0], 0)
        self.assertEqual(offsets[-1], n)

        # Verify bit-for-bit stable grouping parity against naive bucket sort
        expected_buckets: list[list[int]] = [[] for _ in range(num_buckets)]
        for r in rows:
            expected_buckets[r["bucket"]].append(r["seq"])
        for b in range(num_buckets):
            slice_seqs = [r["seq"] for r in scattered[offsets[b] : offsets[b + 1]]]
            self.assertEqual(slice_seqs, expected_buckets[b])

    def test_csr_asymmetric_partition_single_slot_guard_and_skewed_lpt(self) -> None:
        # Single-slot Ollama -np 1 guard: workers=1 forces sequential GQD=0
        seq_plan = csr_asymmetric_partition([512, 32, 256, 64], workers=1)
        self.assertTrue(seq_plan["single_slot_guard"])
        self.assertEqual(seq_plan["gqd_expected"], 0.0)
        self.assertEqual(seq_plan["worker_indices"], [[0, 1, 2, 3]])

        # Skewed-degree hazard: 6 short prompts followed by 2 long <think> chains
        weights = [32.0] * 6 + [512.0, 512.0]
        plan = csr_asymmetric_partition(weights, workers=3, shrink_tail=True)
        self.assertFalse(plan["single_slot_guard"])
        self.assertLess(plan["lpt_makespan"], plan["fifo_makespan"])
        self.assertGreater(plan["speedup_vs_fifo"], 1.1)
        # Shrinking tail chunks are monotonically non-increasing
        chunks = plan["tail_chunk_sizes"]
        self.assertEqual(sum(chunks), len(weights))
        self.assertTrue(all(chunks[i] >= chunks[i + 1] for i in range(len(chunks) - 1)))

    def test_evaluate_xmt_regimes_fig55_optima(self) -> None:
        sync = evaluate_xmt_regimes(1024, 1024, r_latency=24.0, mode="sync")
        nbw = evaluate_xmt_regimes(1024, 1024, r_latency=24.0, mode="no_busy_wait")
        self.assertEqual(sync["regime"], "SUBSATURATED")
        self.assertIn(sync["optimal_k"], (6, 7, 8, 9))
        self.assertIn(nbw["optimal_k"], (5, 6, 7, 8))
        self.assertEqual(sync["queuing_delay"], 0.0)
        self.assertGreater(nbw["queuing_delay"], 0.0)
        self.assertLess(sync["estimated_cycles"], nbw["estimated_cycles"])

        sat = evaluate_xmt_regimes(10000, 8, r_latency=24.0, mode="sync")
        self.assertEqual(sat["regime"], "SATURATED")
        self.assertEqual(sat["recommended_strategy"], "FLATTENED_PREFIX_SUM")

    def test_fepia_pre_permute_starvation_canary_and_two_pass(self) -> None:
        # Ch. 41 FePIA allocator maximizes worst-case Euclidean robustness radius
        alloc = fepia_allocate_evals([100.0, 90.0, 40.0, 35.0, 20.0, 15.0], workers=3, tau=1.25)
        self.assertEqual(alloc["workers"], 3)
        self.assertGreater(alloc["min_robustness_radius"], 0.0)
        self.assertEqual(sum(alloc["worker_counts"]), 6)

        # Ch. 6 Thm. 6.9 + Ch. 8 Sec. 8.6.3 pre-permute and cyclic striping
        striped = pre_permute_and_stripe(list(range(12)), num_lanes=3, seed=42)
        self.assertEqual(striped["minimax_expected_discovery_steps"], 6.5)
        self.assertEqual(sorted(striped["permuted_indices"]), list(range(12)))
        self.assertEqual([len(l) for l in striped["lanes"]], [4, 4, 4])

        # Ch. 7 mpeg2 starvation & Fig. 7.15 pressure cliff guard
        cliff = starvation_and_pressure_guard(4, max_safe_workers=4, utilization=0.5, a_tau=1)
        self.assertEqual(cliff["action"], "THROTTLE_PRESSURE_CLIFF")
        starve = starvation_and_pressure_guard(2, max_safe_workers=4, utilization=0.92, a_tau=3, m4_root=0.35)
        self.assertEqual(starve["action"], "THROTTLE_STARVATION_RISK")
        ok = starvation_and_pressure_guard(2, max_safe_workers=4, utilization=0.45, a_tau=1, m4_root=0.80)
        self.assertEqual(ok["action"], "ALLOW_SPECULATIVE")

        # Ch. 5 LSRTM vs QD accounting & Ch. 8 Black Hole Search 2-probe canary
        acct = lsrtm_qd_accounting([2, 1, 3], [5.0, 12.0, 8.0])
        self.assertEqual(acct["lsrtm_total"], 6)
        self.assertEqual(acct["dominant_bottleneck"], "ROUND_TRIP_DEPTH")
        canary = black_hole_canary_plan([":8080", ":8088", ":11434"])
        self.assertEqual(canary["required_probes"], 2)
        self.assertEqual(canary["probe_b_order"], [":11434", ":8088", ":8080"])

        # Ch. 6 Thm. 6.5 expected two-pass with O(1) monotonicity check & exact fallback
        nearly_sorted = [1, 3, 2, 4, 6, 5, 8, 7, 10, 9, 12, 11]
        fast = expected_two_pass_verify(nearly_sorted, chunk_size=4)
        self.assertFalse(fast["fallback_triggered"])
        self.assertEqual(fast["passes"], 2)
        self.assertEqual(fast["sorted_items"], list(range(1, 13)))

        reversed_seq = list(range(30, 0, -1))
        fb = expected_two_pass_verify(reversed_seq, chunk_size=4)
        self.assertTrue(fb["fallback_triggered"])
        self.assertEqual(fb["passes"], 3)
        self.assertEqual(fb["sorted_items"], list(range(1, 31)))


if __name__ == "__main__":
    unittest.main()
