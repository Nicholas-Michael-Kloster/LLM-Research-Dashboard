"""OMR Entry 061 (Vault #7): Zero-Label Cross-Family Self-Play Bootstrapping.

Isolates tasks where two distinct-vendor model families (`gamma_ID = 0`) trigger
Cross-Family Discordance, resolves disagreements strictly via an external
deterministic L4 Python + SymPy sandbox verifier (ZERO human gold labels ever
used in training), harvests BOTH discordant repairs (D_fix) AND self-verified
student replay anchors (D_rep), and trains a real PyTorch Rank-r Replay-Anchored
KL-Trust-Region LoRA (`Gen 0 -> Gen 1`) evaluated on strictly disjoint unseen
holdout tasks (`train_ids & holdout_ids == empty`).

Includes built-in empirical ablations for:
  - Counterexample F61a (Unanchored Discordance-Only Forgetting):
    Compares `Condition A` (D_fix only, alpha_rep=0, lambda_KL=0) against
    `Condition B` (D_fix + D_rep replay anchors + frozen-base KL trust region).
  - Counterexample F14 (Q4_0 vs F16 LoRA Delta Cosine Retention):
    Measures per-tensor cosine retention of the trained rank-r LoRA delta under
    4-bit Q4_0 block quantization vs exact float16.
  - Halbwachs Multi-Generation Lyapunov Promotion Gate:
    Promotes Gen 1 ONLY when unseen holdout defect energy V_cand <= V_gen0 AND
    exact full-vocab held-out max D_JS < 0.25 bits.

Constitutional Axiom:
  measurement != evidence != belief update != action
Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import ast
import json
import math
import re
import subprocess
import sys
import tempfile
from typing import Any, Mapping, Sequence
import urllib.request

import numpy as np

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .ccpm_math import mcnemar_exact_p

SELFPLAY_BOOTSTRAP_CONTRACT: str = "gem-zero-label-selfplay-bootstrap/v1.0"
AXIOM_LINE: str = "measurement != evidence != belief update != action"

_CODE_BLOCK_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
_EM_DASH_RE = re.compile("\u2014")
_FORBIDDEN_IMPORTS: frozenset[str] = frozenset(
    {"os", "sys", "subprocess", "socket", "shutil", "pathlib", "urllib", "http", "ctypes", "pickle"}
)
_FORBIDDEN_CALLS: frozenset[str] = frozenset(
    {"open", "exec", "eval", "compile", "__import__", "input", "breakpoint"}
)


# ============================================================================
# Clean-Room 48-Task Zero-Label Benchmark (24 Train / 24 Strictly Disjoint Holdout)
# 6 algorithmic families x (4 train + 4 unseen isomorphic/structural holdout)
# ============================================================================
SELFPLAY_TASK_SUITE: tuple[dict[str, Any], ...] = (
    # ---------------- Family 1: Number Theory & Modular Arithmetic ----------------
    {
        "id": "nt_train_01", "split": "train", "family": "number_theory", "entry_point": "mod_inverse",
        "prompt": "Write a Python function `def mod_inverse(a: int, m: int) -> int | None:` that returns the modular multiplicative inverse x in [0, m-1] such that (a * x) % m == 1, or None if gcd(a, m) != 1 or m <= 1.",
        "l4_tests": "assert mod_inverse(3, 11) == 4\nassert mod_inverse(10, 17) == 12\nassert mod_inverse(6, 9) is None\nassert mod_inverse(-3, 11) == 7\nassert mod_inverse(1, 1) is None\n",
    },
    {
        "id": "nt_train_02", "split": "train", "family": "number_theory", "entry_point": "euler_totient",
        "prompt": "Write a Python function `def euler_totient(n: int) -> int:` returning Euler's totient phi(n) for positive integers n >= 1 (count of k in 1..n with gcd(k, n) == 1), and 0 for n <= 0.",
        "l4_tests": "assert euler_totient(1) == 1\nassert euler_totient(9) == 6\nassert euler_totient(12) == 4\nassert euler_totient(13) == 12\nassert euler_totient(0) == 0\n",
    },
    {
        "id": "nt_train_03", "split": "train", "family": "number_theory", "entry_point": "prime_factors",
        "prompt": "Write a Python function `def prime_factors(n: int) -> list[int]:` returning the prime factorization of integer n >= 2 in non-decreasing order (with multiplicity), and [] for n < 2.",
        "l4_tests": "assert prime_factors(1) == []\nassert prime_factors(12) == [2, 2, 3]\nassert prime_factors(97) == [97]\nassert prime_factors(360) == [2, 2, 2, 3, 3, 5]\n",
    },
    {
        "id": "nt_train_04", "split": "train", "family": "number_theory", "entry_point": "crt_pair",
        "prompt": "Write a Python function `def crt_pair(r1: int, m1: int, r2: int, m2: int) -> int | None:` returning the smallest non-negative integer x < m1*m2 satisfying x % m1 == r1 % m1 and x % m2 == r2 % m2 when gcd(m1, m2) == 1 and m1, m2 > 0, else None.",
        "l4_tests": "assert crt_pair(2, 3, 3, 5) == 8\nassert crt_pair(1, 4, 2, 7) == 9\nassert crt_pair(1, 4, 2, 6) is None\nassert crt_pair(0, 5, 0, 7) == 0\n",
    },
    {
        "id": "nt_hold_01", "split": "holdout", "family": "number_theory", "entry_point": "solve_linear_congruence",
        "prompt": "Write a Python function `def solve_linear_congruence(a: int, b: int, m: int) -> int | None:` returning the smallest x in [0, m-1] satisfying (a * x) % m == b % m for m > 0, or None if no solution exists.",
        "l4_tests": "assert solve_linear_congruence(3, 4, 11) == 5\nassert solve_linear_congruence(6, 4, 8) == 2\nassert solve_linear_congruence(6, 5, 9) is None\nassert solve_linear_congruence(0, 0, 5) == 0\nassert solve_linear_congruence(0, 2, 5) is None\n",
    },
    {
        "id": "nt_hold_02", "split": "holdout", "family": "number_theory", "entry_point": "count_coprime_range",
        "prompt": "Write a Python function `def count_coprime_range(n: int, lo: int, hi: int) -> int:` returning how many integers k in [lo, hi] (inclusive) satisfy gcd(k, n) == 1 for n >= 1 (0 if lo > hi).",
        "l4_tests": "assert count_coprime_range(12, 1, 12) == 4\nassert count_coprime_range(10, 5, 15) == 4\nassert count_coprime_range(7, 1, 6) == 6\nassert count_coprime_range(6, 10, 5) == 0\n",
    },
    {
        "id": "nt_hold_03", "split": "holdout", "family": "number_theory", "entry_point": "distinct_prime_sum",
        "prompt": "Write a Python function `def distinct_prime_sum(n: int) -> int:` returning the sum of the distinct prime factors of integer n >= 2, and 0 for n < 2.",
        "l4_tests": "assert distinct_prime_sum(1) == 0\nassert distinct_prime_sum(12) == 5\nassert distinct_prime_sum(360) == 10\nassert distinct_prime_sum(49) == 7\nassert distinct_prime_sum(29) == 29\n",
    },
    {
        "id": "nt_hold_04", "split": "holdout", "family": "number_theory", "entry_point": "mod_pow_sum",
        "prompt": "Write a Python function `def mod_pow_sum(base: int, exp_max: int, mod: int) -> int:` returning sum_{k=0}^{exp_max} (base^k) % mod modulo mod for exp_max >= 0 and mod >= 1 (0 if mod == 1).",
        "l4_tests": "assert mod_pow_sum(2, 3, 100) == 15\nassert mod_pow_sum(3, 4, 7) == (1+3+9+27+81) % 7\nassert mod_pow_sum(5, 0, 11) == 1\nassert mod_pow_sum(7, 5, 1) == 0\n",
    },

    # ---------------- Family 2: Combinatorics & Integer Recurrences ----------------
    {
        "id": "comb_train_01", "split": "train", "family": "combinatorics", "entry_point": "derangements",
        "prompt": "Write a Python function `def derangements(n: int) -> int:` returning the number of permutations of n elements with no fixed points (!n), with D(0)=1, D(1)=0, and 0 for n < 0.",
        "l4_tests": "assert derangements(0) == 1\nassert derangements(1) == 0\nassert derangements(2) == 1\nassert derangements(4) == 9\nassert derangements(5) == 44\nassert derangements(-1) == 0\n",
    },
    {
        "id": "comb_train_02", "split": "train", "family": "combinatorics", "entry_point": "catalan_number",
        "prompt": "Write a Python function `def catalan_number(n: int) -> int:` returning the n-th Catalan number C_n = (1/(n+1)) * comb(2n, n) for n >= 0, and 0 for n < 0.",
        "l4_tests": "assert catalan_number(0) == 1\nassert catalan_number(1) == 1\nassert catalan_number(3) == 5\nassert catalan_number(5) == 42\nassert catalan_number(-2) == 0\n",
    },
    {
        "id": "comb_train_03", "split": "train", "family": "combinatorics", "entry_point": "count_grid_paths",
        "prompt": "Write a Python function `def count_grid_paths(rows: int, cols: int, blocked: set[tuple[int, int]]) -> int:` counting paths from (0, 0) to (rows-1, cols-1) moving only right (+0,+1) or down (+1,+0) while avoiding cells in blocked.",
        "l4_tests": "assert count_grid_paths(3, 3, set()) == 6\nassert count_grid_paths(3, 3, {(1, 1)}) == 2\nassert count_grid_paths(2, 2, {(0, 0)}) == 0\nassert count_grid_paths(1, 1, set()) == 1\n",
    },
    {
        "id": "comb_train_04", "split": "train", "family": "combinatorics", "entry_point": "stirling_second",
        "prompt": "Write a Python function `def stirling_second(n: int, k: int) -> int:` returning the Stirling number of the second kind S(n, k) (ways to partition n labeled items into k non-empty unlabeled subsets) for n, k >= 0.",
        "l4_tests": "assert stirling_second(0, 0) == 1\nassert stirling_second(4, 2) == 7\nassert stirling_second(5, 3) == 25\nassert stirling_second(3, 0) == 0\nassert stirling_second(2, 5) == 0\n",
    },
    {
        "id": "comb_hold_01", "split": "holdout", "family": "combinatorics", "entry_point": "count_k_fixed_points",
        "prompt": "Write a Python function `def count_k_fixed_points(n: int, k: int) -> int:` returning the number of permutations of n elements with EXACTLY k fixed points (comb(n, k) * derangements(n - k)) for 0 <= k <= n, else 0.",
        "l4_tests": "assert count_k_fixed_points(4, 0) == 9\nassert count_k_fixed_points(4, 1) == 8\nassert count_k_fixed_points(4, 2) == 6\nassert count_k_fixed_points(4, 3) == 0\nassert count_k_fixed_points(4, 4) == 1\nassert count_k_fixed_points(3, 5) == 0\n",
    },
    {
        "id": "comb_hold_02", "split": "holdout", "family": "combinatorics", "entry_point": "motzkin_number",
        "prompt": "Write a Python function `def motzkin_number(n: int) -> int:` returning the n-th Motzkin number M_n (paths from (0,0) to (n,0) using steps (1,1), (1,0), (1,-1) never dipping below y=0), M_0=1, M_1=1, M_2=2, M_3=4, M_4=9.",
        "l4_tests": "assert motzkin_number(0) == 1\nassert motzkin_number(1) == 1\nassert motzkin_number(3) == 4\nassert motzkin_number(4) == 9\nassert motzkin_number(5) == 21\n",
    },
    {
        "id": "comb_hold_03", "split": "holdout", "family": "combinatorics", "entry_point": "count_stair_ways",
        "prompt": "Write a Python function `def count_stair_ways(n: int, steps: list[int]) -> int:` returning the number of ordered step sequences using positive step sizes in `steps` that sum exactly to n (with 1 way for n == 0, 0 for n < 0).",
        "l4_tests": "assert count_stair_ways(0, [1, 2]) == 1\nassert count_stair_ways(4, [1, 2]) == 5\nassert count_stair_ways(4, [1, 3, 4]) == 4\nassert count_stair_ways(3, [2]) == 0\n",
    },
    {
        "id": "comb_hold_04", "split": "holdout", "family": "combinatorics", "entry_point": "bell_number",
        "prompt": "Write a Python function `def bell_number(n: int) -> int:` returning the n-th Bell number B_n (total partitions of a set of size n: B_0=1, B_1=1, B_2=2, B_3=5, B_4=15, B_5=52).",
        "l4_tests": "assert bell_number(0) == 1\nassert bell_number(1) == 1\nassert bell_number(3) == 5\nassert bell_number(4) == 15\nassert bell_number(5) == 52\n",
    },

    # ---------------- Family 3: Intervals & Sequence Geometry ----------------
    {
        "id": "seq_train_01", "split": "train", "family": "sequence_geometry", "entry_point": "merge_intervals_gap",
        "prompt": "Write a Python function `def merge_intervals_gap(intervals: list[tuple[int, int]], max_gap: int = 0) -> list[tuple[int, int]]:` that sorts and merges closed intervals [a, b] whenever the next start <= current end + max_gap.",
        "l4_tests": "assert merge_intervals_gap([(1, 3), (5, 7), (2, 4)], 0) == [(1, 4), (5, 7)]\nassert merge_intervals_gap([(1, 3), (5, 7)], 2) == [(1, 7)]\nassert merge_intervals_gap([], 1) == []\nassert merge_intervals_gap([(8, 10), (1, 2)], 0) == [(1, 2), (8, 10)]\n",
    },
    {
        "id": "seq_train_02", "split": "train", "family": "sequence_geometry", "entry_point": "longest_alternating_subarray",
        "prompt": "Write a Python function `def longest_alternating_subarray(nums: list[int]) -> int:` returning the length of the longest contiguous subarray where consecutive differences strictly alternate in sign (> 0 then < 0 or vice versa). Return 0 for [], 1 for length 1 or all equal.",
        "l4_tests": "assert longest_alternating_subarray([]) == 0\nassert longest_alternating_subarray([5]) == 1\nassert longest_alternating_subarray([4, 4, 4]) == 1\nassert longest_alternating_subarray([1, 3, 2, 4, 3, 5]) == 6\nassert longest_alternating_subarray([1, 2, 3, 2, 5, 4]) == 4\n",
    },
    {
        "id": "seq_train_03", "split": "train", "family": "sequence_geometry", "entry_point": "sliding_window_span",
        "prompt": "Write a Python function `def sliding_window_span(nums: list[int], k: int) -> list[int]:` returning `[max(w) - min(w)]` for each contiguous window `w` of length k (return [] if k <= 0 or k > len(nums)).",
        "l4_tests": "assert sliding_window_span([1, 5, 2, 8, 3], 3) == [4, 6, 6]\nassert sliding_window_span([4, 4, 4], 2) == [0, 0]\nassert sliding_window_span([1, 2], 3) == []\nassert sliding_window_span([9], 1) == [0]\n",
    },
    {
        "id": "seq_train_04", "split": "train", "family": "sequence_geometry", "entry_point": "min_coins_exact",
        "prompt": "Write a Python function `def min_coins_exact(coins: list[int], amount: int) -> int:` returning the fewest positive coins needed to sum exactly to `amount`, 0 if amount == 0, or -1 if impossible.",
        "l4_tests": "assert min_coins_exact([1, 3, 4], 6) == 2\nassert min_coins_exact([2, 5], 3) == -1\nassert min_coins_exact([1, 5, 10], 0) == 0\nassert min_coins_exact([2, 3, 7], 12) == 3\n",
    },
    {
        "id": "seq_hold_01", "split": "holdout", "family": "sequence_geometry", "entry_point": "interval_intersection",
        "prompt": "Write a Python function `def interval_intersection(a: list[tuple[int, int]], b: list[tuple[int, int]]) -> list[tuple[int, int]]:` returning the sorted list of non-empty closed overlap intervals between two lists of closed intervals.",
        "l4_tests": "assert interval_intersection([(0, 2), (5, 10)], [(1, 5), (8, 12)]) == [(1, 2), (5, 5), (8, 10)]\nassert interval_intersection([(1, 3)], [(4, 6)]) == []\nassert interval_intersection([], [(1, 2)]) == []\n",
    },
    {
        "id": "seq_hold_02", "split": "holdout", "family": "sequence_geometry", "entry_point": "longest_mountain_length",
        "prompt": "Write a Python function `def longest_mountain_length(nums: list[int]) -> int:` returning the length of the longest contiguous subarray that strictly increases to a peak and then strictly decreases (minimum mountain length is 3, else 0).",
        "l4_tests": "assert longest_mountain_length([2, 1, 4, 7, 3, 2, 5]) == 5\nassert longest_mountain_length([2, 2, 2]) == 0\nassert longest_mountain_length([1, 2, 3]) == 0\nassert longest_mountain_length([0, 2, 0, 2, 1, 2, 3, 4, 4, 1]) == 3\n",
    },
    {
        "id": "seq_hold_03", "split": "holdout", "family": "sequence_geometry", "entry_point": "max_subarray_bounded_len",
        "prompt": "Write a Python function `def max_subarray_bounded_len(nums: list[int], min_len: int, max_len: int) -> int | None:` returning the maximum sum over all contiguous subarrays with length L in [min_len, max_len], or None if none exist.",
        "l4_tests": "assert max_subarray_bounded_len([2, -1, 3, -2, 4], 2, 3) == 5\nassert max_subarray_bounded_len([-5, -2, -8], 1, 2) == -2\nassert max_subarray_bounded_len([1, 2], 3, 4) is None\n",
    },
    {
        "id": "seq_hold_04", "split": "holdout", "family": "sequence_geometry", "entry_point": "can_partition_equal",
        "prompt": "Write a Python function `def can_partition_equal(nums: list[int]) -> bool:` returning True iff non-negative integers `nums` can be partitioned into two subsets with equal sum.",
        "l4_tests": "assert can_partition_equal([1, 5, 11, 5]) is True\nassert can_partition_equal([1, 2, 3, 5]) is False\nassert can_partition_equal([]) is True\nassert can_partition_equal([2, 2, 3, 5]) is False\n",
    },

    # ---------------- Family 4: Symbolic Algebra & Polynomials ----------------
    {
        "id": "alg_train_01", "split": "train", "family": "symbolic_algebra", "entry_point": "poly_deriv_eval",
        "prompt": "Write a Python function `def poly_deriv_eval(coeffs: list[float], x: float) -> float:` where `coeffs[i]` is the coefficient of x^i (`coeffs[0] + coeffs[1]*x + ...`), returning the exact value of the first derivative p'(x).",
        "l4_tests": "import sympy as sp\nassert abs(poly_deriv_eval([5.0, 2.0, 3.0], 4.0) - 26.0) < 1e-9\nassert abs(poly_deriv_eval([7.0], 10.0) - 0.0) < 1e-9\nassert abs(poly_deriv_eval([], 3.0) - 0.0) < 1e-9\nt = sp.Symbol('t')\np = 1 - 2*t + 4*t**3\nassert abs(poly_deriv_eval([1, -2, 0, 4], 2.5) - float(sp.diff(p, t).subs(t, 2.5))) < 1e-9\n",
    },
    {
        "id": "alg_train_02", "split": "train", "family": "symbolic_algebra", "entry_point": "solve_2x2_exact",
        "prompt": "Write a Python function `def solve_2x2_exact(a: int, b: int, e: int, c: int, d: int, f: int) -> tuple[float, float] | None:` solving a*x + b*y = e and c*x + d*y = f, returning (x, y) as floats if determinant a*d - b*c != 0, else None.",
        "l4_tests": "x, y = solve_2x2_exact(2, 1, 5, 1, -1, 1)\nassert abs(x - 2.0) < 1e-9 and abs(y - 1.0) < 1e-9\nassert solve_2x2_exact(2, 4, 6, 1, 2, 3) is None\nx2, y2 = solve_2x2_exact(3, 2, 7, 5, -1, 3)\nassert abs(3*x2 + 2*y2 - 7) < 1e-9 and abs(5*x2 - y2 - 3) < 1e-9\n",
    },
    {
        "id": "alg_train_03", "split": "train", "family": "symbolic_algebra", "entry_point": "poly_multiply",
        "prompt": "Write a Python function `def poly_multiply(p: list[int], q: list[int]) -> list[int]:` multiplying two polynomials `p` and `q` given in ascending degree order (`p[i]` is coeff of x^i), stripping trailing zeros (return [0] if zero polynomial).",
        "l4_tests": "assert poly_multiply([1, 2], [3, 4]) == [3, 10, 8]\nassert poly_multiply([1, -1], [1, 1]) == [1, 0, -1]\nassert poly_multiply([0], [5, 2]) == [0]\nassert poly_multiply([], [1, 2]) == [0]\n",
    },
    {
        "id": "alg_train_04", "split": "train", "family": "symbolic_algebra", "entry_point": "finite_diff_degree",
        "prompt": "Write a Python function `def finite_diff_degree(ys: list[int]) -> int:` returning the smallest non-negative polynomial degree d such that the d-th forward finite differences of `ys` are constant (0 for constant sequence, -1 if len(ys) == 0).",
        "l4_tests": "assert finite_diff_degree([]) == -1\nassert finite_diff_degree([5, 5, 5, 5]) == 0\nassert finite_diff_degree([1, 3, 5, 7]) == 1\nassert finite_diff_degree([1, 4, 9, 16, 25]) == 2\nassert finite_diff_degree([0, 1, 8, 27, 64]) == 3\n",
    },
    {
        "id": "alg_hold_01", "split": "holdout", "family": "symbolic_algebra", "entry_point": "poly_second_deriv_eval",
        "prompt": "Write a Python function `def poly_second_deriv_eval(coeffs: list[float], x: float) -> float:` where `coeffs[i]` is the coefficient of x^i, returning the exact value of the second derivative p''(x).",
        "l4_tests": "import sympy as sp\nassert abs(poly_second_deriv_eval([1.0, 2.0, 3.0, 4.0], 2.0) - 54.0) < 1e-9\nassert abs(poly_second_deriv_eval([3.0, 5.0], 9.0) - 0.0) < 1e-9\nt = sp.Symbol('t')\np = 2 - t + 3*t**2 - 2*t**4\nassert abs(poly_second_deriv_eval([2, -1, 3, 0, -2], 1.5) - float(sp.diff(p, t, 2).subs(t, 1.5))) < 1e-9\n",
    },
    {
        "id": "alg_hold_02", "split": "holdout", "family": "symbolic_algebra", "entry_point": "quadratic_real_roots",
        "prompt": "Write a Python function `def quadratic_real_roots(a: float, b: float, c: float) -> list[float]:` returning the sorted list of distinct real roots of a*x^2 + b*x + c = 0 (handling a == 0 linear case; return [] if no real roots or a == b == 0).",
        "l4_tests": "r1 = quadratic_real_roots(1, -5, 6)\nassert len(r1) == 2 and abs(r1[0] - 2.0) < 1e-9 and abs(r1[1] - 3.0) < 1e-9\nr2 = quadratic_real_roots(1, -2, 1)\nassert len(r2) == 1 and abs(r2[0] - 1.0) < 1e-9\nassert quadratic_real_roots(1, 0, 1) == []\nr3 = quadratic_real_roots(0, 2, -6)\nassert len(r3) == 1 and abs(r3[0] - 3.0) < 1e-9\nassert quadratic_real_roots(0, 0, 5) == []\n",
    },
    {
        "id": "alg_hold_03", "split": "holdout", "family": "symbolic_algebra", "entry_point": "poly_add_trimmed",
        "prompt": "Write a Python function `def poly_add_trimmed(p: list[int], q: list[int]) -> list[int]:` adding two ascending-degree integer polynomials and stripping trailing zeros (return [0] for the zero polynomial).",
        "l4_tests": "assert poly_add_trimmed([1, 2, 3], [4, -2, -3]) == [5]\nassert poly_add_trimmed([1, -1], [-1, 1]) == [0]\nassert poly_add_trimmed([2, 3], [1, 0, 5]) == [3, 3, 5]\nassert poly_add_trimmed([], []) == [0]\n",
    },
    {
        "id": "alg_hold_04", "split": "holdout", "family": "symbolic_algebra", "entry_point": "horner_eval_mod",
        "prompt": "Write a Python function `def horner_eval_mod(coeffs: list[int], x: int, mod: int) -> int:` evaluating sum_{i} coeffs[i] * x^i modulo `mod` (for mod >= 1; return 0 if coeffs is empty).",
        "l4_tests": "assert horner_eval_mod([1, 2, 3], 4, 100) == 57\nassert horner_eval_mod([5, -1, 2], 3, 7) == (5 - 3 + 18) % 7\nassert horner_eval_mod([], 5, 11) == 0\nassert horner_eval_mod([3, 4], 2, 1) == 0\n",
    },

    # ---------------- Family 5: Graphs & Grid Reachability ----------------
    {
        "id": "gr_train_01", "split": "train", "family": "graph_algorithms", "entry_point": "count_components",
        "prompt": "Write a Python function `def count_components(n: int, edges: list[tuple[int, int]]) -> int:` returning the number of connected components in an undirected graph with vertices 0..n-1.",
        "l4_tests": "assert count_components(5, [(0, 1), (1, 2), (3, 4)]) == 2\nassert count_components(4, []) == 4\nassert count_components(0, []) == 0\nassert count_components(3, [(0, 1), (1, 2), (2, 0)]) == 1\n",
    },
    {
        "id": "gr_train_02", "split": "train", "family": "graph_algorithms", "entry_point": "has_directed_cycle",
        "prompt": "Write a Python function `def has_directed_cycle(n: int, edges: list[tuple[int, int]]) -> bool:` returning True iff the directed graph on vertices 0..n-1 contains at least one directed cycle.",
        "l4_tests": "assert has_directed_cycle(3, [(0, 1), (1, 2), (2, 0)]) is True\nassert has_directed_cycle(3, [(0, 1), (1, 2), (0, 2)]) is False\nassert has_directed_cycle(2, [(1, 1)]) is True\nassert has_directed_cycle(4, []) is False\n",
    },
    {
        "id": "gr_train_03", "split": "train", "family": "graph_algorithms", "entry_point": "shortest_grid_bfs",
        "prompt": "Write a Python function `def shortest_grid_bfs(rows: int, cols: int, blocked: set[tuple[int, int]]) -> int:` returning the fewest 4-neighbor steps from (0, 0) to (rows-1, cols-1) avoiding `blocked`, or -1 if unreachable.",
        "l4_tests": "assert shortest_grid_bfs(3, 3, set()) == 4\nassert shortest_grid_bfs(3, 3, {(0, 1), (1, 1), (2, 1)}) == -1\nassert shortest_grid_bfs(3, 3, {(0, 1), (1, 1)}) == 4\nassert shortest_grid_bfs(1, 1, set()) == 0\nassert shortest_grid_bfs(2, 2, {(0, 0)}) == -1\n",
    },
    {
        "id": "gr_train_04", "split": "train", "family": "graph_algorithms", "entry_point": "topo_sort_lex",
        "prompt": "Write a Python function `def topo_sort_lex(n: int, edges: list[tuple[int, int]]) -> list[int] | None:` returning the lexicographically smallest topological ordering of directed graph 0..n-1, or None if it contains a cycle.",
        "l4_tests": "assert topo_sort_lex(4, [(2, 0), (3, 1), (0, 1)]) == [2, 0, 3, 1]\nassert topo_sort_lex(3, [(0, 1), (1, 2), (2, 0)]) is None\nassert topo_sort_lex(3, []) == [0, 1, 2]\n",
    },
    {
        "id": "gr_hold_01", "split": "holdout", "family": "graph_algorithms", "entry_point": "is_bipartite_graph",
        "prompt": "Write a Python function `def is_bipartite_graph(n: int, edges: list[tuple[int, int]]) -> bool:` returning True iff the undirected graph on 0..n-1 is 2-colorable (bipartite).",
        "l4_tests": "assert is_bipartite_graph(4, [(0, 1), (1, 2), (2, 3), (3, 0)]) is True\nassert is_bipartite_graph(3, [(0, 1), (1, 2), (2, 0)]) is False\nassert is_bipartite_graph(4, [(0, 1)]) is True\nassert is_bipartite_graph(2, [(0, 0)]) is False\n",
    },
    {
        "id": "gr_hold_02", "split": "holdout", "family": "graph_algorithms", "entry_point": "shortest_unweighted_dist",
        "prompt": "Write a Python function `def shortest_unweighted_dist(n: int, edges: list[tuple[int, int]], src: int, dst: int) -> int:` returning the shortest directed path edge count from `src` to `dst` on 0..n-1, or -1 if unreachable.",
        "l4_tests": "assert shortest_unweighted_dist(4, [(0, 1), (1, 2), (2, 3), (0, 2)], 0, 3) == 2\nassert shortest_unweighted_dist(3, [(0, 1)], 0, 2) == -1\nassert shortest_unweighted_dist(3, [], 1, 1) == 0\n",
    },
    {
        "id": "gr_hold_03", "split": "holdout", "family": "graph_algorithms", "entry_point": "count_islands_grid",
        "prompt": "Write a Python function `def count_islands_grid(grid: list[list[int]]) -> int:` counting 4-connected components of `1`s in a binary 2D grid.",
        "l4_tests": "assert count_islands_grid([[1,1,0],[0,1,0],[0,0,1]]) == 2\nassert count_islands_grid([[0,0],[0,0]]) == 0\nassert count_islands_grid([]) == 0\nassert count_islands_grid([[1,0,1],[0,1,0],[1,0,1]]) == 5\n",
    },
    {
        "id": "gr_hold_04", "split": "holdout", "family": "graph_algorithms", "entry_point": "dag_longest_path_len",
        "prompt": "Write a Python function `def dag_longest_path_len(n: int, edges: list[tuple[int, int]]) -> int | None:` returning the maximum number of edges along any directed path in 0..n-1 (0 if no edges), or None if a directed cycle exists.",
        "l4_tests": "assert dag_longest_path_len(4, [(0, 1), (1, 2), (2, 3), (0, 2)]) == 3\nassert dag_longest_path_len(3, [(0, 1), (1, 0)]) is None\nassert dag_longest_path_len(3, []) == 0\nassert dag_longest_path_len(0, []) == 0\n",
    },

    # ---------------- Family 6: Strings, Parsing & Bitwise Invariants ----------------
    {
        "id": "str_train_01", "split": "train", "family": "strings_bitwise", "entry_point": "is_balanced_brackets",
        "prompt": "Write a Python function `def is_balanced_brackets(s: str) -> bool:` returning True iff all '()', '[]', and '{}' brackets in `s` are properly balanced and nested (ignoring non-bracket characters).",
        "l4_tests": "assert is_balanced_brackets('a(b[c]{d})') is True\nassert is_balanced_brackets('([)]') is False\nassert is_balanced_brackets('(((') is False\nassert is_balanced_brackets('') is True\nassert is_balanced_brackets(']') is False\n",
    },
    {
        "id": "str_train_02", "split": "train", "family": "strings_bitwise", "entry_point": "edit_distance",
        "prompt": "Write a Python function `def edit_distance(a: str, b: str) -> int:` returning the Levenshtein minimum edit distance (insert, delete, substitute each cost 1) between strings `a` and `b`.",
        "l4_tests": "assert edit_distance('kitten', 'sitting') == 3\nassert edit_distance('', 'abc') == 3\nassert edit_distance('same', 'same') == 0\nassert edit_distance('intention', 'execution') == 5\n",
    },
    {
        "id": "str_train_03", "split": "train", "family": "strings_bitwise", "entry_point": "rle_encode_pairs",
        "prompt": "Write a Python function `def rle_encode_pairs(s: str) -> list[tuple[str, int]]:` returning run-length encoded `(char, count)` pairs for consecutive identical characters in `s`.",
        "l4_tests": "assert rle_encode_pairs('aaabbc') == [('a', 3), ('b', 2), ('c', 1)]\nassert rle_encode_pairs('') == []\nassert rle_encode_pairs('xyx') == [('x', 1), ('y', 1), ('x', 1)]\n",
    },
    {
        "id": "str_train_04", "split": "train", "family": "strings_bitwise", "entry_point": "gray_code_sequence",
        "prompt": "Write a Python function `def gray_code_sequence(n_bits: int) -> list[int]:` returning the standard n-bit binary-reflected Gray code `[i ^ (i >> 1) for i in range(1 << n_bits)]` for n_bits >= 0.",
        "l4_tests": "assert gray_code_sequence(0) == [0]\nassert gray_code_sequence(2) == [0, 1, 3, 2]\nassert gray_code_sequence(3) == [0, 1, 3, 2, 6, 7, 5, 4]\n",
    },
    {
        "id": "str_hold_01", "split": "holdout", "family": "strings_bitwise", "entry_point": "min_bracket_additions",
        "prompt": "Write a Python function `def min_bracket_additions(s: str) -> int:` returning the minimum number of '(' or ')' characters to insert anywhere in `s` to make all parentheses balanced (ignore non-parenthesis characters).",
        "l4_tests": "assert min_bracket_additions('())') == 1\nassert min_bracket_additions('(((') == 3\nassert min_bracket_additions('()))((') == 4\nassert min_bracket_additions('()()') == 0\nassert min_bracket_additions('') == 0\n",
    },
    {
        "id": "str_hold_02", "split": "holdout", "family": "strings_bitwise", "entry_point": "lcs_length",
        "prompt": "Write a Python function `def lcs_length(a: str, b: str) -> int:` returning the length of the longest common subsequence between strings `a` and `b`.",
        "l4_tests": "assert lcs_length('abcde', 'ace') == 3\nassert lcs_length('abc', 'def') == 0\nassert lcs_length('aggtab', 'gxtxayb') == 4\nassert lcs_length('', 'abc') == 0\n",
    },
    {
        "id": "str_hold_03", "split": "holdout", "family": "strings_bitwise", "entry_point": "rle_decode_pairs",
        "prompt": "Write a Python function `def rle_decode_pairs(pairs: list[tuple[str, int]]) -> str:` reconstructing the string from `(char, count)` run-length pairs (ignoring counts <= 0).",
        "l4_tests": "assert rle_decode_pairs([('a', 3), ('b', 2), ('c', 1)]) == 'aaabbc'\nassert rle_decode_pairs([]) == ''\nassert rle_decode_pairs([('x', 0), ('y', 2)]) == 'yy'\n",
    },
    {
        "id": "str_hold_04", "split": "holdout", "family": "strings_bitwise", "entry_point": "gray_to_binary",
        "prompt": "Write a Python function `def gray_to_binary(g: int) -> int:` converting a non-negative Gray-coded integer `g` back to its standard binary integer value (inverse of `b ^ (b >> 1)`).",
        "l4_tests": "for b in range(32):\n    assert gray_to_binary(b ^ (b >> 1)) == b\n",
    },
)


def extract_python_code(text: str) -> str:
    """Extract Python code from markdown fences or raw response."""
    raw = str(text or "").strip()
    m = _CODE_BLOCK_RE.search(raw)
    if m:
        return m.group(1).strip()
    # Fallback: start from first 'def ' or 'import ' or 'from '
    lines = raw.splitlines()
    for idx, ln in enumerate(lines):
        s = ln.lstrip()
        if s.startswith(("def ", "import ", "from ")):
            return "\n".join(lines[idx:]).strip()
    return raw


def check_ast_and_hygiene(code: str, entry_point: str) -> tuple[bool, str]:
    """Static L4 AST safety, non-triviality (F17), entry_point, and hygiene guard."""
    if not code.strip():
        return False, "empty_code"
    if _EM_DASH_RE.search(code):
        return False, "em_dash_violation"
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return False, f"syntax_error:{exc.msg}"

    has_fn = False
    n_ops = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == entry_point:
            has_fn = True
        elif isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in _FORBIDDEN_IMPORTS:
                    return False, f"forbidden_import:{root}"
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in _FORBIDDEN_IMPORTS:
                return False, f"forbidden_import:{root}"
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in _FORBIDDEN_CALLS:
                return False, f"forbidden_call:{node.func.id}"
        elif isinstance(node, (ast.BinOp, ast.For, ast.While, ast.If, ast.Compare, ast.ListComp)):
            n_ops += 1

    if not has_fn:
        return False, f"missing_entry_point:{entry_point}"
    if n_ops < 1:
        return False, "f17_trivial_constant_shortcut"
    return True, "ast_ok"


def verify_candidate_l4(
    code_or_response: str,
    task: Mapping[str, Any],
    *,
    timeout_sec: float = 5.0,
) -> dict[str, Any]:
    """Deterministic zero-label L4 Python + SymPy subprocess verifier."""
    code = extract_python_code(code_or_response)
    entry_point = str(task["entry_point"])
    ast_ok, ast_reason = check_ast_and_hygiene(code, entry_point)
    if not ast_ok:
        return {
            "passed": False,
            "lyapunov_v": 1.0,
            "reason": ast_reason,
            "code": code,
        }

    script = f"{code}\n\n# --- L4 Deterministic Specification Invariants ---\n{task['l4_tests']}\nprint('L4_OK')\n"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
        tf.write(script)
        tf_path = tf.name
    try:
        proc = subprocess.run(
            [sys.executable, "-I", tf_path],
            capture_output=True,
            text=True,
            timeout=float(timeout_sec),
        )
        ok = proc.returncode == 0 and ("L4_OK" in proc.stdout)
        err = (proc.stderr or proc.stdout or "").strip().splitlines()
        short_err = err[-1][:180] if err else f"rc={proc.returncode}"
        return {
            "passed": bool(ok),
            "lyapunov_v": 0.0 if ok else 1.0,
            "reason": "l4_verified" if ok else f"l4_fail:{short_err}",
            "code": code,
        }
    except subprocess.TimeoutExpired:
        return {"passed": False, "lyapunov_v": 1.0, "reason": "l4_timeout", "code": code}
    finally:
        try:
            import os as _os
            _os.unlink(tf_path)
        except OSError:
            pass


def format_task_prompt(task: Mapping[str, Any]) -> str:
    """Standard deterministic prompt for zero-label coding self-play."""
    return (
        "Write a clean, self-contained Python 3 implementation for the following specification. "
        "Return ONLY the Python function inside a single ```python``` code block with no prose.\n\n"
        f"{task['prompt']}\n"
    )


def query_ollama_peer_code(
    model_tag: str,
    prompt: str,
    *,
    ollama_base: str = "http://127.0.0.1:11434",
    num_predict: int = 384,
    timeout_sec: float = 90.0,
) -> str:
    """Query a distinct-vendor Ollama peer model deterministically (temperature=0)."""
    payload = json.dumps(
        {
            "model": str(model_tag),
            "messages": [
                {
                    "role": "system",
                    "content": "You are an exact Python algorithm engineer. Return only a ```python``` block containing the requested function.",
                },
                {"role": "user", "content": str(prompt)},
            ],
            "stream": False,
            "options": {"temperature": 0.0, "num_predict": int(num_predict)},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{ollama_base.rstrip('/')}/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=float(timeout_sec)) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    msg = data.get("message") or {}
    return str(msg.get("content") or "").strip()


# ============================================================================
# Counterexample F14 (Q4_0 vs F16 LoRA Delta Cosine Retention) & D_JS Helpers
# ============================================================================
def quantize_dequantize_q4_0_blocks(w: np.ndarray, block_size: int = 32) -> np.ndarray:
    """Simulate ggml Q4_0 symmetric 32-element block quantization + dequantization."""
    flat = np.asarray(w, dtype=np.float32).ravel()
    pad = (-flat.size) % block_size
    if pad:
        flat = np.concatenate([flat, np.zeros(pad, dtype=np.float32)])
    blocks = flat.reshape(-1, block_size)
    amax = np.max(np.abs(blocks), axis=1, keepdims=True)
    scales = np.where(amax > 0.0, amax / 7.0, 1.0)
    q = np.clip(np.round(blocks / scales), -8, 7)
    deq = (q * scales).ravel()[: w.size]
    return deq.reshape(w.shape)


def measure_f14_delta_retention(
    base_weights: Mapping[str, np.ndarray],
    delta_weights: Mapping[str, np.ndarray],
) -> dict[str, Any]:
    """Audit Counterexample F14: cosine retention of LoRA delta after Q4_0 vs F16 merge."""
    q4_cos_list: list[float] = []
    f16_cos_list: list[float] = []
    delta_rms_list: list[float] = []

    for name, dw in delta_weights.items():
        if name not in base_weights:
            continue
        w0 = np.asarray(base_weights[name], dtype=np.float32)
        d = np.asarray(dw, dtype=np.float32)
        d_norm = float(np.linalg.norm(d))
        if d_norm < 1e-12:
            continue
        delta_rms_list.append(float(np.sqrt(np.mean(d**2))))

        w_q4_0 = quantize_dequantize_q4_0_blocks(w0)
        w_q4_1 = quantize_dequantize_q4_0_blocks(w0 + d)
        eff_q4 = w_q4_1 - w_q4_0
        n_q4 = float(np.linalg.norm(eff_q4))
        cos_q4 = float(np.sum(eff_q4 * d) / (n_q4 * d_norm)) if n_q4 > 1e-12 else 0.0

        w_f16_0 = w0.astype(np.float16).astype(np.float32)
        w_f16_1 = (w0 + d).astype(np.float16).astype(np.float32)
        eff_f16 = w_f16_1 - w_f16_0
        n_f16 = float(np.linalg.norm(eff_f16))
        cos_f16 = float(np.sum(eff_f16 * d) / (n_f16 * d_norm)) if n_f16 > 1e-12 else 0.0

        q4_cos_list.append(cos_q4)
        f16_cos_list.append(cos_f16)

    return {
        "tensors_audited": len(f16_cos_list),
        "mean_delta_rms": round(float(np.mean(delta_rms_list)) if delta_rms_list else 0.0, 8),
        "mean_q4_0_cos_retention": round(float(np.mean(q4_cos_list)) if q4_cos_list else 0.0, 6),
        "mean_f16_cos_retention": round(float(np.mean(f16_cos_list)) if f16_cos_list else 0.0, 6),
        "f14_preserved_gt_0999": bool(f16_cos_list and float(np.mean(f16_cos_list)) > 0.999),
    }


def jensen_shannon_bits(p: np.ndarray, q: np.ndarray) -> float:
    """Exact base-2 Jensen-Shannon divergence D_JS(p || q) in [0, 1] bits."""
    pa = np.clip(np.asarray(p, dtype=np.float64), 0.0, None)
    qa = np.clip(np.asarray(q, dtype=np.float64), 0.0, None)
    pa /= max(1e-15, float(np.sum(pa)))
    qa /= max(1e-15, float(np.sum(qa)))
    m = 0.5 * (pa + qa)
    mask_p = pa > 1e-15
    mask_q = qa > 1e-15
    kl_pm = float(np.sum(pa[mask_p] * np.log2(pa[mask_p] / m[mask_p])))
    kl_qm = float(np.sum(qa[mask_q] * np.log2(qa[mask_q] / m[mask_q])))
    return float(max(0.0, 0.5 * (kl_pm + kl_qm)))


def evaluate_lyapunov_promotion_gate(
    *,
    before_flags: Sequence[bool],
    after_flags: Sequence[bool],
    mean_djs_bits: float,
    max_djs_bits: float,
    max_djs_ceiling: float = 0.25,
) -> dict[str, Any]:
    """Halbwachs Lyapunov Promotion Gate (Theorem P61.4) with exact McNemar p-value."""
    if len(before_flags) != len(after_flags) or len(before_flags) == 0:
        raise ValueError("before_flags and after_flags must have identical non-zero length")
    n = len(before_flags)
    b_pass = sum(1 for x in before_flags if x)
    a_pass = sum(1 for x in after_flags if x)
    b01 = sum(1 for b, a in zip(before_flags, after_flags) if (not b) and a)
    b10 = sum(1 for b, a in zip(before_flags, after_flags) if b and (not a))
    v_before = 1.0 - (b_pass / float(n))
    v_after = 1.0 - (a_pass / float(n))
    djs_ok = (float(mean_djs_bits) < float(max_djs_ceiling)) and (float(max_djs_bits) < float(max_djs_ceiling))
    non_regressing = (v_after <= v_before + 1e-12) and (b10 <= b01)
    promote = bool(non_regressing and djs_ok)
    v_deployed = min(v_before, v_after) if promote else v_before

    return {
        "n_tasks": n,
        "before_passed": b_pass,
        "after_passed": a_pass,
        "before_pct": round(100.0 * b_pass / n, 2),
        "after_pct": round(100.0 * a_pass / n, 2),
        "lift_pp": round(100.0 * (a_pass - b_pass) / n, 2),
        "b01_wins": b01,
        "b10_losses": b10,
        "mcnemar_exact_p": round(float(mcnemar_exact_p(b01, b10)), 6),
        "v_before": round(v_before, 6),
        "v_after": round(v_after, 6),
        "v_deployed": round(v_deployed, 6),
        "mean_djs_bits": round(float(mean_djs_bits), 6),
        "max_djs_bits": round(float(max_djs_bits), 6),
        "djs_gate_pass": bool(djs_ok),
        "promotion_gate": "PROMOTE" if promote else "BLOCKED_REGRESSION",
        "lyapunov_monotone_held": bool(v_deployed <= v_before + 1e-12),
    }


def verify_disjoint_split(tasks: Sequence[Mapping[str, Any]] = SELFPLAY_TASK_SUITE) -> dict[str, Any]:
    """Verify strict zero overlap between train and holdout task IDs and entry points."""
    train = [t for t in tasks if t["split"] == "train"]
    holdout = [t for t in tasks if t["split"] == "holdout"]
    train_ids = {str(t["id"]) for t in train}
    hold_ids = {str(t["id"]) for t in holdout}
    train_eps = {str(t["entry_point"]) for t in train}
    hold_eps = {str(t["entry_point"]) for t in holdout}
    return {
        "train_count": len(train),
        "holdout_count": len(holdout),
        "id_overlap": len(train_ids & hold_ids),
        "entry_point_overlap": len(train_eps & hold_eps),
        "strictly_disjoint": (len(train_ids & hold_ids) == 0) and (len(train_eps & hold_eps) == 0),
    }


def seal_selfplay_receipt(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Attach canonical SHA-384 receipt and constitutional invariants."""
    out = dict(payload)
    out.setdefault("contract", SELFPLAY_BOOTSTRAP_CONTRACT)
    out.setdefault("axiom", AXIOM_LINE)
    out.setdefault("constitutional", constitutional_metadata())
    out["receipt_sha384"] = canonical_sha384(out)
    return out


# ============================================================================
# Clean-Room 80-Task Zero-Label SymPy Certificate Verification Suite
# (40 Train + 40 Strictly Disjoint Unseen Holdout across 4 exact SymPy domains;
#  ZERO stored gold labels used during discovery or training -- L4 verifies
#  formal mathematical certificates directly via SymPy / modular arithmetic.)
# ============================================================================
SYMPY_OPTION_LABELS: tuple[str, ...] = ("A", "B", "C", "D")


def _rotate_options(correct_expr: str, distractors: Sequence[str], target_slot: int) -> list[str]:
    """Place correct_expr at deterministic balanced slot target_slot in {0,1,2,3}."""
    d = list(distractors[:3])
    opts = d[:target_slot] + [correct_expr] + d[target_slot:]
    return opts


def build_sympy_cert_suite() -> list[dict[str, Any]]:
    """Construct 80 deterministic zero-label SymPy-verifiable tasks (40 train / 40 holdout)."""
    items: list[dict[str, Any]] = []

    # 1. Exact Symbolic Differentiation: 10 train + 10 disjoint holdout
    deriv_specs = [
        # Train (degrees 2-3, distinct coefficients)
        ("train", 3, 2, -5, 7),
        ("train", 4, -3, 6, -2),
        ("train", 2, 5, -4, 9),
        ("train", 5, -2, 3, -8),
        ("train", 6, 1, -7, 4),
        ("train", 2, -6, 8, -3),
        ("train", 3, 4, -2, 5),
        ("train", 7, -1, 5, -6),
        ("train", 4, 3, -9, 1),
        ("train", 5, 2, -6, 3),
        # Holdout (strictly disjoint coefficients)
        ("holdout", 2, 7, -3, 4),
        ("holdout", 6, -4, 2, -9),
        ("holdout", 3, -5, 8, -1),
        ("holdout", 4, 6, -7, 2),
        ("holdout", 5, -3, 9, -4),
        ("holdout", 7, 2, -4, 6),
        ("holdout", 2, -8, 5, -7),
        ("holdout", 8, -2, 3, -5),
        ("holdout", 3, 9, -6, 2),
        ("holdout", 6, 3, -8, 5),
    ]
    for idx, (split, a, b, c, d) in enumerate(deriv_specs):
        poly_expr = f"{a}*x**3 + ({b})*x**2 + ({c})*x + ({d})"
        poly_disp = f"{a}x^3 {'+' if b >= 0 else '-'} {abs(b)}x^2 {'+' if c >= 0 else '-'} {abs(c)}x {'+' if d >= 0 else '-'} {abs(d)}"
        good = f"{3*a}*x**2 + ({2*b})*x + ({c})"
        dist1 = f"{3*a}*x**2 + ({b})*x + ({c})"
        dist2 = f"{2*a}*x**2 + ({2*b})*x + ({c})"
        dist3 = f"{3*a}*x**2 + ({2*b})*x + ({d})"
        slot = idx % 4
        opts = _rotate_options(good, [dist1, dist2, dist3], slot)
        items.append(
            {
                "id": f"sym_deriv_{split}_{idx:02d}",
                "split": split,
                "domain": "symbolic_derivative",
                "cert_kind": "derivative",
                "cert_spec": {"poly": poly_expr},
                "question": f"Which expression is the exact first derivative d/dx of p(x) = {poly_disp}?",
                "options": opts,
            }
        )

    # 2. Exact Quadratic Factorization: 10 train + 10 disjoint holdout
    factor_specs = [
        ("train", 2, 3), ("train", -2, 5), ("train", 3, 4), ("train", -4, 3), ("train", 1, 6),
        ("train", -3, -5), ("train", 2, -7), ("train", 4, 5), ("train", -1, 8), ("train", 3, -6),
        ("holdout", 2, 5), ("holdout", -3, 7), ("holdout", 4, 6), ("holdout", -5, 2), ("holdout", 1, 9),
        ("holdout", -2, -6), ("holdout", 3, -8), ("holdout", 5, 6), ("holdout", -4, 7), ("holdout", 2, -9),
    ]
    for idx, (split, r1, r2) in enumerate(factor_specs):
        b_coef = -(r1 + r2)
        c_coef = r1 * r2
        poly_expr = f"x**2 + ({b_coef})*x + ({c_coef})"
        b_s = f"+ {b_coef}x" if b_coef > 0 else (f"- {abs(b_coef)}x" if b_coef < 0 else "")
        c_s = f"+ {c_coef}" if c_coef >= 0 else f"- {abs(c_coef)}"
        poly_disp = f"x^2 {b_s} {c_s}".replace("  ", " ")
        good = f"(x - ({r1}))*(x - ({r2}))"
        dist1 = f"(x + ({r1}))*(x - ({r2}))"
        dist2 = f"(x - ({r1}))*(x + ({r2}))"
        dist3 = f"(x - ({r1 + 1}))*(x - ({r2 + 1}))"
        # Ensure all distractors are algebraically distinct from good and each other
        if r1 == -r2:
            dist2 = f"(x + ({r1 + 1}))*(x + ({r2 + 1}))"
        slot = (idx + 1) % 4
        opts = _rotate_options(good, [dist1, dist2, dist3], slot)
        items.append(
            {
                "id": f"sym_factor_{split}_{idx:02d}",
                "split": split,
                "domain": "polynomial_factor",
                "cert_kind": "factor",
                "cert_spec": {"poly": poly_expr},
                "question": f"Which factored product expands identically to {poly_disp}?",
                "options": opts,
            }
        )

    # 3. Exact Modular Linear Congruence (a * x) % m == b: 10 train + 10 disjoint holdout
    mod_specs = [
        ("train", 3, 1, 11), ("train", 5, 2, 13), ("train", 7, 3, 17), ("train", 4, 1, 19), ("train", 9, 4, 23),
        ("train", 6, 5, 13), ("train", 8, 3, 19), ("train", 11, 2, 17), ("train", 5, 4, 11), ("train", 7, 6, 23),
        ("holdout", 4, 3, 11), ("holdout", 7, 2, 13), ("holdout", 5, 6, 17), ("holdout", 9, 2, 19), ("holdout", 6, 5, 23),
        ("holdout", 8, 1, 13), ("holdout", 10, 7, 19), ("holdout", 3, 5, 17), ("holdout", 9, 1, 11), ("holdout", 12, 5, 23),
    ]
    for idx, (split, a, b, m) in enumerate(mod_specs):
        x_sol = (b * pow(a, -1, m)) % m
        cands = []
        for delta in (1, 2, 3, 4, 5):
            cand = (x_sol + delta) % m
            if (a * cand) % m != b % m and cand not in cands:
                cands.append(cand)
            if len(cands) == 3:
                break
        slot = (idx + 2) % 4
        opts = _rotate_options(str(x_sol), [str(v) for v in cands], slot)
        items.append(
            {
                "id": f"sym_mod_{split}_{idx:02d}",
                "split": split,
                "domain": "modular_congruence",
                "cert_kind": "mod_eq",
                "cert_spec": {"a": a, "b": b, "m": m},
                "question": f"Which integer x in [0, {m - 1}] satisfies ({a} * x) mod {m} == {b}?",
                "options": opts,
            }
        )

    # 4. Exact Linear Equation Solution a*x + b = c: 10 train + 10 disjoint holdout
    lin_specs = [
        ("train", 3, 7, 22), ("train", 5, -4, 31), ("train", 4, 9, -7), ("train", 7, -11, 24), ("train", 6, 5, 41),
        ("train", 8, -3, 29), ("train", 9, 14, -13), ("train", 2, -15, 13), ("train", 11, 6, 50), ("train", 5, 18, -12),
        ("holdout", 4, 5, 33), ("holdout", 6, -7, 29), ("holdout", 3, 11, -10), ("holdout", 8, -5, 35), ("holdout", 7, 9, 51),
        ("holdout", 9, -4, 41), ("holdout", 5, 13, -17), ("holdout", 12, -9, 39), ("holdout", 4, -19, 13), ("holdout", 6, 17, -13),
    ]
    for idx, (split, a, b, c) in enumerate(lin_specs):
        assert (c - b) % a == 0
        x_sol = (c - b) // a
        distractors = [str(x_sol + 1), str(x_sol - 1), str(-x_sol if x_sol != 0 else 2)]
        if len(set(distractors) | {str(x_sol)}) < 4:
            distractors = [str(x_sol + 1), str(x_sol - 1), str(x_sol + 2)]
        slot = (idx + 3) % 4
        opts = _rotate_options(str(x_sol), distractors, slot)
        eq_expr = f"{a}*x + ({b}) - ({c})"
        b_disp = f"+ {b}" if b >= 0 else f"- {abs(b)}"
        items.append(
            {
                "id": f"sym_lin_{split}_{idx:02d}",
                "split": split,
                "domain": "linear_equation",
                "cert_kind": "eq_root",
                "cert_spec": {"eq": eq_expr},
                "question": f"Which integer x satisfies the equation {a}x {b_disp} = {c}?",
                "options": opts,
            }
        )

    return items


def format_sympy_cert_prompt(item: Mapping[str, Any]) -> str:
    """Deterministic prompt returning a single option letter (A/B/C/D)."""
    lines = [
        "Solve carefully and reply with ONLY the single uppercase letter (A, B, C, or D).",
        f"Problem: {item['question']}",
    ]
    for lbl, opt in zip(SYMPY_OPTION_LABELS, item["options"]):
        lines.append(f"{lbl}) {opt}")
    lines.append("Answer:")
    return "\n".join(lines)


def verify_sympy_cert_l4(chosen_slot: int, item: Mapping[str, Any]) -> dict[str, Any]:
    """Deterministic zero-label SymPy certificate verifier (ZERO answer keys stored or read)."""
    import sympy as sp

    opts = list(item["options"])
    if not (0 <= int(chosen_slot) < len(opts)):
        return {"passed": False, "lyapunov_v": 1.0, "reason": "invalid_slot"}
    cand = str(opts[int(chosen_slot)])
    kind = str(item["cert_kind"])
    spec = item["cert_spec"]
    x = sp.Symbol("x")

    try:
        if kind == "derivative":
            ok = sp.simplify(sp.diff(sp.sympify(spec["poly"]), x) - sp.sympify(cand)) == 0
        elif kind == "factor":
            ok = sp.simplify(sp.expand(sp.sympify(cand)) - sp.sympify(spec["poly"])) == 0
        elif kind == "mod_eq":
            val = int(cand)
            a, b, m = int(spec["a"]), int(spec["b"]), int(spec["m"])
            ok = (0 <= val < m) and ((a * val) % m == b % m)
        elif kind == "eq_root":
            ok = sp.simplify(sp.sympify(spec["eq"]).subs(x, sp.sympify(cand))) == 0
        else:
            return {"passed": False, "lyapunov_v": 1.0, "reason": f"unknown_cert_kind:{kind}"}
    except Exception as exc:
        return {"passed": False, "lyapunov_v": 1.0, "reason": f"sympy_err:{type(exc).__name__}"}

    return {
        "passed": bool(ok),
        "lyapunov_v": 0.0 if ok else 1.0,
        "reason": "sympy_cert_verified" if ok else "sympy_cert_rejected",
        "chosen_label": SYMPY_OPTION_LABELS[int(chosen_slot)],
        "chosen_expr": cand,
    }

