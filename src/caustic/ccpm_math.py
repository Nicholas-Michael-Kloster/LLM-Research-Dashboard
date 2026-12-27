"""12-Book Mathematical OS Oracle, Halbwachs Synchronous Verifier, & Bent Scatter.

Deterministic 0-token verification and stochastic analysis engine for Chamber I /
Chamber Interface of the Bicameral Operating System LLM architecture.

Grounded clean-room mathematical formulas (zero verbatim text copied):
  1. Markov & Stability (Graham 2014; Ibe 2013; Spong 2023; Modica-Poggiolini 2013):
     - Absorbing deadlock fundamental matrix N = (I - Q)^(-1), M = N*1, B = N*R
     - Non-reversible spectral mixing bound sqrt(1 - lambda_2(P * P_tilde)) & Dobrushin l1
     - Foster-Lyapunov drift gate Delta_phi <= -eps & return-time bound phi(x)/eps
     - Uniformized finite-horizon CTMC P(t) = sum e^(-vt) (vt)^n / n! P_hat^n
  2. Queueing & Contention (Ibe 2013; Cochard 2019):
     - M/G/1 Pollaczek-Khinchine delay for Ollama -np 1 & MXdisk
     - Non-preemptive priority residual E[R] & priority-inversion audit
     - M/M/1/K VOUT buffer overflow p_K = (1-rho) rho^K / (1 - rho^(K+1))
  3. Kloster A_tau(p) / Phi_4(p) + Sequential Bayesian / CVaR / Ruin Gate
     (Kloster 2026; Rios Insua 2012; Blitzstein-Hwang 2015; Alston et al. 2013; Olofsson 2015):
     - Conjugate row-Dirichlet DTMC filter with exponential forgetting & RACUSUM
     - Joint decision gate coupling A_tau, Phi_4, Bayes expected loss, Bayes Factor,
       coherent CVaR_alpha, and Cramer-Lundberg ruin bound psi(u) <= exp(-R*u)
  4. Halbwachs Synchronous Verification Wrapper (Halbwachs 1993) + ABLATION Taint:
     - Loop-free, pre-delayed past-time safety observer (< 1 ms)
     - Passive vs mutating SVC separation (executed=False default)
  5. Bent Functions & Statistical Bounds (Tokareva 2015; Gorroochurn 2012; Olofsson 2015):
     - Vectorial Maiorana-McFarland scatter F(x,y) = L(x * pi(y)) XOR g(y) (Nyberg m <= n/2)
     - Dual bent canary (involutive Walsh-Hadamard dual) & Kerdock min-distance cosets
     - Chernoff-Hoeffding CI, 1st Borel-Cantelli alpha-spending, Simpson collapsibility,
       and exact two-sided McNemar test.
"""
from __future__ import annotations

from fractions import Fraction
import hashlib
import json
import math
import struct
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

import numpy as np

from caustic.ccpm_kernel import canonical_sha384, constitutional_metadata

MATH_ORACLE_CONTRACT: str = "gem-bicameral-ccpm-math/v1.0"

PASSIVE_SVCS: frozenset[str] = frozenset({"SYSTAT_READ", "ABSTAIN", "GATHER_MORE"})
PRIVILEGED_SVCS: frozenset[str] = frozenset(
    {
        "RTM_ABORT",
        "BDOS_DSKRESET",
        "GENCCPM_APPLY",
        "MX_RELEASE",
        "VC_MODE",
        "SUBMIT_ABORT",
    }
)
CLOSED_ABI_SVCS: frozenset[str] = frozenset(
    {
        "SYSTAT_READ",
        "RTM_SPAWN",
        "RTM_ABORT",
        "MX_ACQUIRE",
        "MX_RELEASE",
        "VC_MODE",
        "VC_SWITCH",
        "VC_PURGE",
        "BDOS_OPEN",
        "BDOS_LOCK_REC",
        "BDOS_UNLOCK_REC",
        "BDOS_CAS_WRITE",
        "BDOS_DSKRESET",
        "SUBMIT_ENQUEUE",
        "SUBMIT_ABORT",
        "SPOOL_ENQUEUE",
        "AES_APPL_WRITE",
        "AES_WIND_UPDATE",
        "ABSTAIN",
        "GATHER_MORE",
    }
)


# ---------------------------------------------------------------------------
# 1. Kloster Accessible Volume A_tau(p) & Quartic Sharpness Phi_4(p)
# ---------------------------------------------------------------------------


def normalize_probs(probs: Sequence[float]) -> np.ndarray:
    arr = np.asarray(probs, dtype=np.float64)
    arr = np.clip(arr, 0.0, None)
    s = float(arr.sum())
    if s <= 0.0:
        return np.full(max(1, len(arr)), 1.0 / max(1, len(arr)), dtype=np.float64)
    return arr / s


def accessible_volume_a_tau(probs: Sequence[float], tau: float = 0.12) -> int:
    """Exact strict superlevel-set volume A_tau(p) = |{x : p(x) > tau}|."""
    p = normalize_probs(probs)
    return int(np.sum(p > float(tau)))


def quartic_sharpness_phi4(probs: Sequence[float]) -> float:
    """Exact quartic sharpness Phi_4(p) = M_4^(1/4) = (sum_x p(x)^4)^(1/4)."""
    p = normalize_probs(probs)
    return float(np.sum(p ** 4) ** 0.25)


# ---------------------------------------------------------------------------
# 2. Markov Chain & Stability Certificates
# ---------------------------------------------------------------------------


def absorbing_deadlock_risk(
    transition_matrix: Sequence[Sequence[float]],
    absorbing_indices: Sequence[int],
) -> dict[str, Any]:
    """Compute fundamental matrix N = (I - Q)^(-1), steps M = N*1, and absorption B = N*R."""
    P = np.asarray(transition_matrix, dtype=np.float64)
    n = P.shape[0]
    abs_idx = sorted(set(int(i) for i in absorbing_indices))
    trans_idx = [i for i in range(n) if i not in abs_idx]
    if not trans_idx or not abs_idx:
        return {"transient_count": len(trans_idx), "absorbing_count": len(abs_idx), "valid": False}

    Q = P[np.ix_(trans_idx, trans_idx)]
    R = P[np.ix_(trans_idx, abs_idx)]
    eigvals = np.linalg.eigvals(Q)
    spectral_radius = float(np.max(np.abs(eigvals)))
    if spectral_radius >= 1.0 - 1e-12:
        return {
            "valid": False,
            "schur_stable": False,
            "spectral_radius_q": spectral_radius,
            "transient_indices": trans_idx,
            "absorbing_indices": abs_idx,
        }

    I = np.eye(len(trans_idx), dtype=np.float64)
    N = np.linalg.inv(I - Q)
    M = N @ np.ones(len(trans_idx), dtype=np.float64)
    B = N @ R
    return {
        "valid": True,
        "schur_stable": True,
        "spectral_radius_q": round(spectral_radius, 8),
        "transient_indices": trans_idx,
        "absorbing_indices": abs_idx,
        "fundamental_N": np.round(N, 6).tolist(),
        "expected_steps_M": np.round(M, 6).tolist(),
        "absorption_probs_B": np.round(B, 6).tolist(),
    }


def nonreversible_mixing_bound(
    transition_matrix: Sequence[Sequence[float]],
    stationary_pi: Sequence[float] | None = None,
) -> dict[str, Any]:
    """Compute multiplicative reversibilization spectral gap & Dobrushin l1 contraction."""
    P = np.asarray(transition_matrix, dtype=np.float64)
    n = P.shape[0]
    if stationary_pi is None:
        # Left eigenvector for eigenvalue 1
        vals, vecs = np.linalg.eig(P.T)
        idx = int(np.argmin(np.abs(vals - 1.0)))
        pi = np.real(vecs[:, idx])
        pi = np.abs(pi)
        pi = pi / max(1e-15, float(pi.sum()))
    else:
        pi = normalize_probs(stationary_pi)

    # Time-reversal P_tilde(i, j) = pi(j) * P(j, i) / pi(i)
    pi_safe = np.clip(pi, 1e-15, None)
    P_tilde = (P.T * pi_safe[None, :]) / pi_safe[:, None]
    M_rev = P @ P_tilde
    # Symmetrize in L2(pi) via D^(1/2) M_rev D^(-1/2)
    sqrt_pi = np.sqrt(pi_safe)
    S = (sqrt_pi[:, None] * M_rev) / sqrt_pi[None, :]
    eigs = np.sort(np.real(np.linalg.eigvals(S)))[::-1]
    lambda_2 = float(np.clip(eigs[1] if len(eigs) > 1 else 0.0, 0.0, 1.0))
    spectral_gap = max(0.0, 1.0 - lambda_2)
    mixing_rate = math.sqrt(max(0.0, lambda_2))

    # Dobrushin l1 contraction coefficient C(P) = 0.5 * max_{i,j} ||P_i - P_j||_1
    dobrushin = 0.0
    for i in range(n):
        for j in range(i + 1, n):
            tv = 0.5 * float(np.sum(np.abs(P[i] - P[j])))
            if tv > dobrushin:
                dobrushin = tv

    return {
        "stationary_pi": np.round(pi, 6).tolist(),
        "lambda_2_reversibilized": round(lambda_2, 8),
        "spectral_gap": round(spectral_gap, 8),
        "mixing_rate_sqrt_lambda2": round(mixing_rate, 8),
        "dobrushin_l1_contraction": round(dobrushin, 8),
    }


def uniformize_ctmc_horizon(
    generator_q: Sequence[Sequence[float]],
    t_horizon: float,
    *,
    tol: float = 1e-10,
    max_terms: int = 200,
) -> dict[str, Any]:
    """Uniformized CTMC transition matrix P(t) = sum e^(-vt) (vt)^n / n! P_hat^n."""
    Q = np.asarray(generator_q, dtype=np.float64)
    n = Q.shape[0]
    t = max(0.0, float(t_horizon))
    v = float(np.max(-np.diag(Q)))
    if v <= 1e-15 or t == 0.0:
        return {"uniformization_rate_v": v, "terms": 1, "P_t": np.eye(n).tolist()}

    P_hat = np.eye(n, dtype=np.float64) + Q / v
    vt = v * t
    weight = math.exp(-vt)
    P_t = weight * np.eye(n, dtype=np.float64)
    P_pow = np.eye(n, dtype=np.float64)
    cum_w = weight
    terms = 1
    for k in range(1, max_terms + 1):
        P_pow = P_pow @ P_hat
        weight *= vt / k
        P_t = P_t + weight * P_pow
        cum_w += weight
        terms = k + 1
        if 1.0 - cum_w < tol:
            break
    return {
        "uniformization_rate_v": round(v, 6),
        "terms": terms,
        "truncation_tail": round(max(0.0, 1.0 - cum_w), 12),
        "P_t": np.round(P_t, 8).tolist(),
    }


def sysdat_lyapunov_energy(
    sysdat: Mapping[str, Any],
    weights: Mapping[str, float] | None = None,
) -> float:
    """Compute weighted Foster-Lyapunov congestion energy phi(SYSDAT)."""
    w = {
        "mx_waiters": 4.0,
        "mx_cycle": 25.0,
        "filefull_vcs": 6.0,
        "vout_kb": 0.1,
        "wait_input_vcs": 1.5,
        "mem_pressure": 8.0,
    }
    if weights:
        w.update(weights)

    mx_waiters = sum(len(q.get("dq_wait") or []) for q in sysdat.get("queues") or [] if q.get("is_mx"))
    mx_cycle = 1.0 if (sysdat.get("mx_cycle") or []) else 0.0
    consoles = sysdat.get("consoles") or []
    filefull = sum(1 for c in consoles if c.get("filefull"))
    vout_kb = sum(float(c.get("vout_kb") or 0.0) for c in consoles)
    wait_in = sum(1 for c in consoles if c.get("wait_input"))
    mem = sysdat.get("memory") or {}
    total_kb = max(1.0, float(mem.get("total_kb") or 1.0))
    mem_ratio = float(mem.get("used_kb") or 0.0) / total_kb

    energy = (
        w["mx_waiters"] * mx_waiters
        + w["mx_cycle"] * mx_cycle
        + w["filefull_vcs"] * filefull
        + w["vout_kb"] * vout_kb
        + w["wait_input_vcs"] * wait_in
        + w["mem_pressure"] * max(0.0, mem_ratio - 0.75)
    )
    return round(float(energy), 6)


def foster_lyapunov_drift_check(
    pre_sysdat: Mapping[str, Any],
    post_sysdat: Mapping[str, Any],
    *,
    eps: float = 0.25,
    weights: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Verify negative Foster-Lyapunov drift Delta_phi <= -eps and return-time bound."""
    phi_pre = sysdat_lyapunov_energy(pre_sysdat, weights=weights)
    phi_post = sysdat_lyapunov_energy(post_sysdat, weights=weights)
    delta = round(phi_post - phi_pre, 6)
    strict_descent = bool(delta <= -float(eps) or (phi_pre == 0.0 and phi_post == 0.0))
    return_bound = round(phi_pre / max(1e-9, float(eps)), 4) if strict_descent else float("inf")
    return {
        "phi_pre": phi_pre,
        "phi_post": phi_post,
        "delta_phi": delta,
        "eps": float(eps),
        "drift_certified": strict_descent,
        "expected_return_time_bound": return_bound,
    }


# ---------------------------------------------------------------------------
# 3. Queueing & Contention Bounds (M/G/1 P-K, Priority Inversion, M/M/1/K)
# ---------------------------------------------------------------------------


def mg1_pollaczek_khinchine(lam: float, mean_x: float, var_x: float) -> dict[str, Any]:
    """Exact M/G/1 Pollaczek-Khinchine wait for single-slot servers (Ollama -np 1, MXdisk)."""
    lam_f = max(0.0, float(lam))
    ex = max(1e-9, float(mean_x))
    vx = max(0.0, float(var_x))
    rho = lam_f * ex
    cv2 = vx / (ex * ex)
    if rho >= 1.0:
        return {
            "stable": False,
            "rho": round(rho, 6),
            "cv2": round(cv2, 6),
            "expected_wait_q": float("inf"),
            "expected_len_q": float("inf"),
        }
    wq = (rho * ex * (1.0 + cv2)) / (2.0 * (1.0 - rho))
    lq = lam_f * wq
    return {
        "stable": True,
        "rho": round(rho, 6),
        "cv2": round(cv2, 6),
        "expected_wait_q": round(wq, 6),
        "expected_len_q": round(lq, 6),
        "expected_sojourn": round(wq + ex, 6),
    }


def mg1_priority_inversion_audit(classes: Sequence[Mapping[str, float]]) -> dict[str, Any]:
    """Non-preemptive priority M/G/1 wait exposing Class-1 residual blocking by heavy tasks."""
    # Each class: {"name": str, "lam": float, "mean_x": float, "var_x": float}
    rhos: list[float] = []
    residual = 0.0
    for c in classes:
        lam = max(0.0, float(c["lam"]))
        ex = max(1e-9, float(c["mean_x"]))
        vx = max(0.0, float(c.get("var_x", 0.0)))
        ex2 = vx + ex * ex
        rhos.append(lam * ex)
        residual += 0.5 * lam * ex2

    total_rho = sum(rhos)
    if total_rho >= 1.0:
        return {"stable": False, "total_rho": round(total_rho, 6), "residual_e_r": round(residual, 6)}

    per_class: list[dict[str, Any]] = []
    cum_prev = 0.0
    for idx, c in enumerate(classes):
        cum_curr = cum_prev + rhos[idx]
        wq = residual / ((1.0 - cum_prev) * (1.0 - cum_curr))
        per_class.append(
            {
                "priority_rank": idx + 1,
                "name": str(c.get("name", f"class_{idx + 1}")),
                "rho": round(rhos[idx], 6),
                "expected_wait_q": round(wq, 6),
            }
        )
        cum_prev = cum_curr

    # Priority-inversion warning if lower-priority residual exceeds Class-1 mean service time
    c0_mean = max(1e-9, float(classes[0]["mean_x"])) if classes else 1.0
    inversion_ratio = per_class[0]["expected_wait_q"] / c0_mean if per_class else 0.0
    return {
        "stable": True,
        "total_rho": round(total_rho, 6),
        "residual_e_r": round(residual, 6),
        "class1_inversion_ratio": round(inversion_ratio, 4),
        "priority_inversion_alert": bool(inversion_ratio > 2.0),
        "classes": per_class,
    }


def mm1k_vout_buffer_sizing(
    lam: float,
    mu: float,
    *,
    sla_drop: float = 1e-3,
    unit_kb: int = 1,
    max_k: int = 8191,
) -> dict[str, Any]:
    """Compute exact M/M/1/K overflow probability p_K and minimum VOUT buffer size."""
    lam_f = max(1e-9, float(lam))
    mu_f = max(1e-9, float(mu))
    rho = lam_f / mu_f

    def drop_prob(k: int) -> float:
        if abs(rho - 1.0) < 1e-9:
            return 1.0 / (k + 1)
        if rho < 1.0:
            num = (1.0 - rho) * (rho ** k)
            den = 1.0 - (rho ** (k + 1))
            return num / max(1e-15, den)
        # rho > 1: use stable reciprocal form
        inv = 1.0 / rho
        return (1.0 - inv) / max(1e-15, 1.0 - (inv ** (k + 1)))

    recommended_k = max_k
    p_rec = drop_prob(max_k)
    for k in range(1, max_k + 1):
        pk = drop_prob(k)
        if pk <= sla_drop:
            recommended_k = k
            p_rec = pk
            break

    return {
        "rho": round(rho, 6),
        "sla_drop": float(sla_drop),
        "recommended_k": recommended_k,
        "recommended_maxbufsiz_kb": min(8191, max(1, recommended_k * max(1, int(unit_kb)))),
        "achieved_drop_prob": round(p_rec, 8),
        "sla_met": bool(p_rec <= sla_drop),
    }


# ---------------------------------------------------------------------------
# 4. Conjugate Bayesian Filter, RACUSUM, & Joint Kloster/CVaR/Ruin Decision Gate
# ---------------------------------------------------------------------------


class ConjugateKernelFilter:
    """Sequential row-Dirichlet DTMC posterior with exponential forgetting + RACUSUM."""

    def __init__(
        self,
        num_states: int = 4,
        *,
        forgetting_gamma: float = 0.95,
        cusum_threshold: float = 4.0,
    ) -> None:
        self.num_states = max(2, int(num_states))
        self.gamma = max(0.5, min(1.0, float(forgetting_gamma)))
        self.cusum_threshold = float(cusum_threshold)
        self.alpha = np.ones((self.num_states, self.num_states), dtype=np.float64)
        self.racusum_stat: float = 0.0
        self.alarms: int = 0

    def update_transition(self, prev_state: int, next_state: int, *, expected_fault_p: float = 0.05, fault_state: int = -1) -> dict[str, Any]:
        self.alpha[prev_state] *= self.gamma
        self.alpha[prev_state, next_state] += 1.0
        row_post = self.alpha[prev_state] / float(self.alpha[prev_state].sum())

        # Risk-Adjusted CUSUM log-likelihood ratio for elevated fault odds (odds ratio 3x)
        f_idx = fault_state if fault_state >= 0 else (self.num_states - 1)
        is_fault = 1 if next_state == f_idx else 0
        p0 = max(1e-6, min(1.0 - 1e-6, float(expected_fault_p)))
        odds1 = 3.0 * (p0 / (1.0 - p0))
        p1 = odds1 / (1.0 + odds1)
        llr = math.log(p1 / p0) if is_fault else math.log((1.0 - p1) / (1.0 - p0))
        self.racusum_stat = max(0.0, self.racusum_stat + llr)
        alarm = self.racusum_stat >= self.cusum_threshold
        if alarm:
            self.alarms += 1
        return {
            "posterior_row": np.round(row_post, 6).tolist(),
            "racusum_stat": round(self.racusum_stat, 6),
            "alarm": alarm,
        }


def bicameral_decision_gate(
    action_probs: Sequence[float],
    state_posterior: Sequence[float],
    loss_matrix: Sequence[Sequence[float]],
    *,
    tau: float = 0.12,
    m4_commit: float = 0.72,
    cvar_alpha: float = 0.90,
    cvar_cap: float = 5.0,
    ruin_reserve_u: float = 10.0,
    adjustment_coeff_r: float = 0.35,
    max_ruin_prob: float = 0.10,
) -> dict[str, Any]:
    """Joint Chamber-Interface gate coupling Kloster A_tau/Phi_4 with Bayes loss, CVaR & Ruin."""
    p_act = normalize_probs(action_probs)
    post = normalize_probs(state_posterior)
    L = np.asarray(loss_matrix, dtype=np.float64)  # shape (n_actions, n_states)

    a_tau = accessible_volume_a_tau(p_act, tau=tau)
    phi4 = quartic_sharpness_phi4(p_act)

    # Expected Bayes loss per action rho(a | E) = sum_s L(a, s) * post(s)
    exp_losses = L @ post
    best_action = int(np.argmin(exp_losses))
    min_loss = float(exp_losses[best_action])

    # Coherent CVaR_alpha of best_action loss under posterior
    act_losses = L[best_action]
    order = np.argsort(act_losses)[::-1]
    tail_mass = max(1e-9, 1.0 - float(cvar_alpha))
    rem = tail_mass
    cvar_num = 0.0
    for idx in order:
        take = min(rem, float(post[idx]))
        cvar_num += take * float(act_losses[idx])
        rem -= take
        if rem <= 1e-12:
            break
    cvar_val = cvar_num / tail_mass

    # Bayes Factor of top hypothesis vs runner-up
    sorted_post = np.sort(post)[::-1]
    bf_top2 = float(sorted_post[0] / max(1e-9, sorted_post[1])) if len(sorted_post) > 1 else float("inf")

    # Cramer-Lundberg ruin bound psi(u) <= exp(-R * u)
    ruin_bound = math.exp(-max(0.0, float(adjustment_coeff_r)) * max(0.0, float(ruin_reserve_u)))

    if ruin_bound > max_ruin_prob or cvar_val > cvar_cap:
        decision = "PREEMPT"
    elif a_tau == 0:
        decision = "ABSTAIN"
    elif a_tau > 1 or phi4 < m4_commit or bf_top2 < 2.0:
        decision = "GATHER_MORE"
    else:
        decision = "COMMIT"

    return {
        "decision": decision,
        "best_action_idx": best_action,
        "a_tau": a_tau,
        "phi_4": round(phi4, 6),
        "tau": float(tau),
        "bayes_expected_loss": round(min_loss, 6),
        "cvar_alpha": round(cvar_val, 6),
        "bayes_factor_top2": round(min(bf_top2, 9999.0), 4),
        "cramer_lundberg_ruin_bound": round(ruin_bound, 8),
        "constitutional": constitutional_metadata(),
    }


# ---------------------------------------------------------------------------
# 4B. Tiny Zoe Q0.15 Witness (`INS 0x03`, 5+5+5 Short-Only Parity w/ ZoeCard.java)
# ---------------------------------------------------------------------------

TINY_ZOE_Q15_SCALE: int = 1 << 15
TINY_ZOE_APPLET_AID: str = "F24E75636C6964655A6F6501"
TINY_ZOE_MAX_PROBS: int = 64


def square_q15(value: int) -> int:
    """Exact Java Card Classic short-only Q0.15 squaring matching `ZoeCard.squareQ15` bit-for-bit."""
    if isinstance(value, bool) or not isinstance(value, int) or not (0 <= value <= TINY_ZOE_Q15_SCALE):
        raise ValueError(f"Q0.15 value must be integer in [0, {TINY_ZOE_Q15_SCALE}], got {value!r}")
    if value == TINY_ZOE_Q15_SCALE:
        return TINY_ZOE_Q15_SCALE
    a = value >> 10
    b = (value >> 5) & 0x1F
    c = value & 0x1F
    t0 = (c * c) >> 5
    t1 = (2 * b * c) + t0
    t2 = (b * b) + (2 * a * c) + (t1 >> 5)
    return ((a * a) << 5) + (2 * a * b) + (t2 >> 5)


def tiny_zoe_q15_witness(
    probabilities: Sequence[float],
    *,
    tau_min: float = 0.12,
    tau_max: float = 0.25,
) -> dict[str, Any]:
    """Pure-stdlib zero-heap Tiny Zoe Q0.15 `INS 0x03` witness matching `ZoeCard.java` byte-for-byte.

    Canonical vector (`[0.70, 0.20, 0.08, 0.02]`, `tau_min=0.05`, `tau_max=0.25`):
      - request  : `800300000C06662000599A199A0A3D028F`
      - response : `0003000130A544B49000` (`a_min=3, a_max=1, k_band_q15=12453, m2_q15=17588`)
    """
    raw = [max(0.0, float(x)) for x in probabilities if math.isfinite(float(x))]
    if not raw:
        raw = [1.0]
    raw = raw[:TINY_ZOE_MAX_PROBS]
    total = math.fsum(raw)
    if total <= 0.0:
        norm = [1.0 / len(raw)] * len(raw)
    elif abs(total - 1.0) <= 1e-8:
        norm = raw
    else:
        norm = [x / total for x in raw]

    scaled = [Fraction(str(v)) * TINY_ZOE_Q15_SCALE for v in norm]
    units = [v.numerator // v.denominator for v in scaled]
    rem = TINY_ZOE_Q15_SCALE - sum(units)
    order = sorted(range(len(norm)), key=lambda idx: (units[idx] - scaled[idx], idx))
    for idx in order[:rem]:
        units[idx] += 1

    q_min = round(Fraction(str(max(0.0, min(1.0, float(tau_min))))) * TINY_ZOE_Q15_SCALE)
    q_max = round(Fraction(str(max(0.0, min(1.0, float(tau_max))))) * TINY_ZOE_Q15_SCALE)
    if q_min > q_max:
        q_min, q_max = q_max, q_min

    a_min = 0
    a_max = 0
    k_band_q15 = 0
    m2_q15 = 0
    for u in units:
        if u > q_min:
            a_min += 1
            capped = q_max if u > q_max else u
            k_band_q15 += capped - q_min
        if u > q_max:
            a_max += 1
        m2_q15 += square_q15(u)

    cdata = (
        q_min.to_bytes(2, "big")
        + q_max.to_bytes(2, "big")
        + b"".join(u.to_bytes(2, "big") for u in units)
    )
    req_apdu = bytes((0x80, 0x03, 0x00, 0x00, len(cdata))) + cdata
    resp_apdu = struct.pack(">4H", a_min, a_max, k_band_q15, m2_q15) + b"\x90\x00"

    m2_float = sum(p * p for p in norm)
    m2_q15_float = m2_q15 / TINY_ZOE_Q15_SCALE
    k_band_float = sum(max(0.0, min(float(tau_max), p) - float(tau_min)) for p in norm)
    k_band_q15_float = k_band_q15 / TINY_ZOE_Q15_SCALE

    return {
        "aid": TINY_ZOE_APPLET_AID,
        "ins": "0x03",
        "tau_min_q15": q_min,
        "tau_max_q15": q_max,
        "a_min": a_min,
        "a_max": a_max,
        "k_band_q15": k_band_q15,
        "k_band": round(k_band_q15_float, 6),
        "m2_q15": m2_q15,
        "m2": round(m2_q15_float, 6),
        "m2_sqrt": round(math.sqrt(m2_q15_float), 6),
        "ieee754_m2_abs_err": round(abs(m2_float - m2_q15_float), 6),
        "ieee754_k_band_abs_err": round(abs(k_band_float - k_band_q15_float), 6),
        "parity_ok": abs(m2_float - m2_q15_float) <= 0.002 and abs(k_band_float - k_band_q15_float) <= 0.002,
        "witness_request_hex": req_apdu.hex().upper(),
        "witness_response_hex": resp_apdu.hex().upper(),
    }


# ---------------------------------------------------------------------------
# 5. Halbwachs Synchronous Verification Wrapper (< 1 ms, Loop-Free, Pre-Delayed)
# ---------------------------------------------------------------------------


_VERDICT_SEAL_EXCLUDE: frozenset[str] = frozenset(
    {"hot_gate_sha256", "receipt_sha384", "sha384_deferred"}
)


def _canonical_verdict_bytes(verdict: Mapping[str, Any]) -> bytes:
    core = {k: v for k, v in verdict.items() if k not in _VERDICT_SEAL_EXCLUDE}
    return json.dumps(core, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def seal_verdict_sha384(verdict: Mapping[str, Any]) -> str:
    """Compute canonical 96-hex SHA-384 digest off the < 1 ms Halbwachs hot gate."""
    return hashlib.sha384(_canonical_verdict_bytes(verdict)).hexdigest()


class BicameralVerifierWrapper:
    """Loop-free, pre-delayed Halbwachs synchronous observer P' wrapping Chamber II -> Chamber I."""

    def __init__(self) -> None:
        self._pre_sysdat: dict[str, Any] | None = None
        self.history: deque[dict[str, Any]] = deque(maxlen=256)

    def verify_proposal(
        self,
        proposal: Mapping[str, Any],
        sysdat: Mapping[str, Any],
        *,
        tainted_sources: Sequence[str] = (),
        action_probs: Sequence[float] | None = None,
        tau: float = 0.12,
        m4_commit: float = 0.70,
        cross_boundary_vpin: float | None = None,
        vpin_hurdle: float = 0.35,
        cloud_council_discordant: bool = False,
        cloud_council_label: str | None = None,
        quorum_dk_norm: float | None = None,
        quorum_dk_hurdle: float = 0.50,
        pigeonhole_a_tau_max: int | None = None,
        pigeonhole_phi4_min: float | None = None,
        cern_interlock_fault: str | None = None,
        include_tiny_zoe_q15: bool = False,
        human_approved: bool = False,
        include_sha384: bool = False,
    ) -> dict[str, Any]:
        """Verify a Chamber II syscall proposal against past-time safety & taint invariants."""
        t0 = time.perf_counter()
        svc = str(proposal.get("svc") or "").upper().strip()
        args = dict(proposal.get("args") or {})
        violations: list[str] = []

        # 1. Closed ABI & BNF membership
        if svc not in CLOSED_ABI_SVCS:
            violations.append(f"ABI_OUT_OF_RANGE:{svc}")

        # 2. Past-time invariants from SYSDAT
        if sysdat.get("mx_cycle") and svc not in ("RTM_ABORT", "MX_RELEASE", "SYSTAT_READ", "ABSTAIN", "GATHER_MORE"):
            violations.append("NEVER_IGNORE_CYCLIC_MX_WAIT")

        if (sysdat.get("lock_guard") or {}).get("violations_blocked", 0) > 0 and svc == "GENCCPM_APPLY":
            violations.append("NEVER_APPLY_PROFILE_AFTER_LOCK_VIOLATION")

        # 3. Protected system RSP check (pf_keep)
        if svc == "RTM_ABORT":
            target_pid = args.get("pid")
            for p in sysdat.get("processes") or []:
                if p.get("pid") == target_pid and p.get("keep") and not args.get("force_signed"):
                    violations.append(f"NEVER_CASUAL_ABORT_PROTECTED_RSP:{p.get('name')}")

        # 4. Unowned MX release check
        if svc == "MX_RELEASE":
            mx_name = str(args.get("mx") or "")
            caller_pid = args.get("pid")
            for q in sysdat.get("queues") or []:
                if q.get("name") == mx_name and q.get("owner_pid") != caller_pid:
                    violations.append(f"NEVER_UNOWNED_MX_RELEASE:{mx_name}")

        # 5. Balanced AES wind_update check
        if svc == "AES_WIND_UPDATE":
            depth = int((sysdat.get("aes") or {}).get("wind_update_depth", 0))
            if str(args.get("mode", "")).upper() == "END_UPDATE" and depth <= 0:
                violations.append("NEVER_UNBALANCED_WIND_UPDATE")

        # 6. ABLATION dominator-tree taint firewall
        taint_set = {str(t).lower() for t in tainted_sources}
        if svc in PRIVILEGED_SVCS and (
            "untrusted_console" in taint_set
            or "untrusted_file" in taint_set
            or "untrusted_ablation_finding" in taint_set
        ):
            violations.append(f"ABLATION_TAINT_DOMINATES_PRIVILEGED_SINK:{svc}")

        # 7. Kloster A_tau / Phi_4 distributional sharpness check (with optional Pigeonhole worst-case bounds)
        a_tau = None
        phi4 = None
        if action_probs is not None:
            a_tau = accessible_volume_a_tau(action_probs, tau=tau)
            phi4 = round(quartic_sharpness_phi4(action_probs), 6)
            eff_a_tau = max(a_tau, int(pigeonhole_a_tau_max)) if pigeonhole_a_tau_max is not None else a_tau
            eff_phi4 = min(phi4, float(pigeonhole_phi4_min)) if pigeonhole_phi4_min is not None else phi4
            if svc not in PASSIVE_SVCS and (eff_a_tau != 1 or eff_phi4 < m4_commit):
                violations.append(f"EPISTEMIC_SHARPNESS_GATE:A_tau={eff_a_tau},Phi_4={eff_phi4}")
        elif pigeonhole_a_tau_max is not None or pigeonhole_phi4_min is not None:
            eff_a_tau = int(pigeonhole_a_tau_max) if pigeonhole_a_tau_max is not None else 1
            eff_phi4 = float(pigeonhole_phi4_min) if pigeonhole_phi4_min is not None else 1.0
            if svc not in PASSIVE_SVCS and (eff_a_tau != 1 or eff_phi4 < m4_commit):
                violations.append(f"PIGEONHOLE_TAIL_SHARPNESS_GATE:A_max={eff_a_tau},Phi4_min={eff_phi4:.4f}")

        # 8. Cross-boundary VPIN_canon consensus hurdle (agy.real <-> Intel Cores 1-2 white-box peer)
        vpin_val: float | None = None
        if cross_boundary_vpin is not None:
            vpin_val = round(max(0.0, min(1.0, float(cross_boundary_vpin))), 6)
            if svc in PRIVILEGED_SVCS and vpin_val > float(vpin_hurdle):
                violations.append(
                    f"CROSS_BOUNDARY_VPIN_DISCORDANCE:{vpin_val:.4f}>{float(vpin_hurdle):.2f}"
                )

        # 9. Dual-cloud Neon <-> Carbon council discordance check
        if cloud_council_discordant and svc in PRIVILEGED_SVCS:
            lbl = str(cloud_council_label or "NEON_VS_CARBON")
            violations.append(f"CLOUD_COUNCIL_DISCORDANCE:{lbl}")

        # 10. Multi-family Silicon Quorum N-way Kloster-Jensen Disagreement D_K check
        dk_val: float | None = None
        if quorum_dk_norm is not None:
            dk_val = round(max(0.0, min(1.0, float(quorum_dk_norm))), 6)
            if svc in PRIVILEGED_SVCS and dk_val > float(quorum_dk_hurdle):
                violations.append(
                    f"SILICON_QUORUM_DISCORDANCE:D_K={dk_val:.4f}>{float(quorum_dk_hurdle):.2f}"
                )

        # 11. CERN hardware-interlock fault check (OneHot FSM / TIM LEA / TMR 3-way split)
        if cern_interlock_fault and svc not in PASSIVE_SVCS:
            violations.append(f"CERN_INTERLOCK_TRIP:{cern_interlock_fault}")

        tiny_zoe = (
            tiny_zoe_q15_witness(action_probs, tau_min=tau, tau_max=max(tau, 0.25))
            if (include_tiny_zoe_q15 and action_probs is not None)
            else None
        )

        is_passive = svc in PASSIVE_SVCS
        allowed = len(violations) == 0
        # Advisory-only default: privileged mutations require explicit human approval
        authorized_to_execute = bool(allowed and (is_passive or human_approved or svc not in PRIVILEGED_SVCS))
        if svc in PRIVILEGED_SVCS and not human_approved:
            authorized_to_execute = False

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 4)
        verdict: dict[str, Any] = {
            "contract": MATH_ORACLE_CONTRACT,
            "svc": svc,
            "allowed": allowed,
            "authorized_to_execute": authorized_to_execute,
            "executed": False,
            "passive": is_passive,
            "privileged": svc in PRIVILEGED_SVCS,
            "violations": violations,
            "a_tau": a_tau,
            "phi_4": phi4,
            "cross_boundary_vpin": vpin_val,
            "pre_tick": self._pre_sysdat.get("tick") if self._pre_sysdat else None,
            "curr_tick": sysdat.get("tick"),
            "elapsed_ms": elapsed_ms,
            "constitutional": constitutional_metadata(),
        }
        # Preserve exact legacy verdict schema & scientific_sha384 when new gates are inactive
        if dk_val is not None:
            verdict["quorum_dk_norm"] = dk_val
        if cloud_council_discordant:
            verdict["cloud_council_discordant"] = True
        if tiny_zoe is not None:
            verdict["tiny_zoe_q15"] = tiny_zoe
        payload_bytes = json.dumps(
            verdict, sort_keys=True, separators=(",", ":"), default=str
        ).encode("utf-8")
        verdict["hot_gate_sha256"] = hashlib.sha256(payload_bytes).hexdigest()
        verdict["receipt_sha384"] = (
            hashlib.sha384(payload_bytes).hexdigest()[:32] if include_sha384 else None
        )
        verdict["sha384_deferred"] = not include_sha384
        # pre() 1-tick delay memory update (strictly loop-free)
        self._pre_sysdat = {"tick": sysdat.get("tick"), "mx_cycle": list(sysdat.get("mx_cycle") or [])}
        self.history.append(verdict)
        return verdict


# ---------------------------------------------------------------------------
# 6. Bent Functions (Tokareva 2015) & Statistical Evaluation Bounds
# ---------------------------------------------------------------------------


def _gf_mul(a: int, b: int, poly: int, deg: int) -> int:
    res = 0
    mask = (1 << deg) - 1
    x, y = a & mask, b & mask
    for _ in range(deg):
        if y & 1:
            res ^= x
        carry = x & (1 << (deg - 1))
        x = (x << 1) & mask
        if carry:
            x ^= poly & mask
        y >>= 1
    return res


def _irreducible_poly(deg: int) -> int:
    # Standard primitive polynomials over GF(2) for deg 1..8
    polys = {
        1: 0x3,
        2: 0x7,
        3: 0xB,
        4: 0x13,
        5: 0x25,
        6: 0x43,
        7: 0x89,
        8: 0x11D,
    }
    if deg not in polys:
        raise ValueError(f"Unsupported GF(2^d) degree {deg}; supported 1..8")
    return polys[deg]


def vectorial_maiorana_mcfarland_bucket(
    key: int,
    *,
    n_bits: int = 8,
    m_bits: int = 4,
    whitening_mask: int = 0x5A,
) -> int:
    """Vectorial Maiorana-McFarland bent scatter F(x,y) = L(x * pi(y)) XOR g(y).

    Enforces Nyberg bound m <= n/2 (even n) guaranteeing exact 2^(n-m) differential
    uniformity across 2^m buckets + Grain-style linear whitening.
    """
    n = int(n_bits)
    m = int(m_bits)
    if n < 2 or n % 2 != 0:
        raise ValueError(f"n_bits must be even >= 2, got {n}")
    half = n // 2
    if not (1 <= m <= half):
        raise ValueError(f"Nyberg bound violated: require 1 <= m_bits ({m}) <= n_bits/2 ({half})")

    poly = _irreducible_poly(half)
    half_mask = (1 << half) - 1
    k_masked = int(key) & ((1 << n) - 1)
    x = (k_masked >> half) & half_mask
    y = k_masked & half_mask

    # Bijection pi(y) on GF(2^half): affine + cyclic rotate (bijective for all y)
    pi_y = (((y << 1) | (y >> (half - 1))) & half_mask) ^ (0x5 & half_mask)
    prod = _gf_mul(x, pi_y, poly, half)
    # Linear projection L onto m bits + g(y) + Grain linear whitening
    g_y = (y ^ (y >> 1)) & ((1 << m) - 1)
    grain_w = (int(whitening_mask) ^ (x ^ y)) & ((1 << m) - 1)
    # Note: keeping F purely bent on (x,y) via L(prod) ^ g(y); whitening_mask shifts affine offset cleanly
    out = ((prod & ((1 << m) - 1)) ^ g_y ^ (int(whitening_mask) & ((1 << m) - 1)))
    return int(out & ((1 << m) - 1))


def dual_bent_canary(bits: int) -> dict[str, Any]:
    """Evaluate 4-variable quadratic Maiorana-McFarland bent canary & its exact Walsh dual."""
    # f(x1,x2,y1,y2) = x1*y1 XOR x2*y2 is self-dual bent (f_tilde == f, f_tilde_tilde == f)
    v = int(bits) & 0xF
    x1, x2, y1, y2 = (v >> 3) & 1, (v >> 2) & 1, (v >> 1) & 1, v & 1
    f_val = (x1 & y1) ^ (x2 & y2)
    # Full Walsh-Hadamard spectrum verification on 2^4 = 16 inputs
    truth = [(((u >> 3) & 1) & ((u >> 1) & 1)) ^ (((u >> 2) & 1) & (u & 1)) for u in range(16)]
    walsh = []
    for a in range(16):
        s = 0
        for u in range(16):
            dot = bin(a & u).count("1") & 1
            s += -1 if (truth[u] ^ dot) else 1
        walsh.append(s)
    flat_spectrum = all(abs(w) == 4 for w in walsh)
    dual_truth = [0 if w > 0 else 1 for w in walsh]
    return {
        "input_nibble": v,
        "f_val": f_val,
        "flat_walsh_amplitude": 4 if flat_spectrum else -1,
        "is_bent": flat_spectrum,
        "involutive_self_dual": dual_truth == truth,
    }


def kerdock_adversarial_masks(n_bits: int = 4) -> dict[str, Any]:
    """Generate minimum-distance 2^(n-1) quadratic-coset masks (Kerdock family analog)."""
    if n_bits != 4:
        raise ValueError("Reference Kerdock coset table implemented for n_bits=4 (16-bit codewords)")
    # 16-bit codewords derived from linear functions + quadratic bent shifts on GF(2)^4
    codewords: list[int] = []
    for a in range(16):
        cw = 0
        for u in range(16):
            bit = (bin(a & u).count("1") & 1) ^ ((((u >> 3) & 1) & ((u >> 1) & 1)) ^ (((u >> 2) & 1) & (u & 1)))
            if bit:
                cw |= 1 << u
        codewords.append(cw)
    # Compute exact minimum pairwise Hamming distance
    min_dist = 16
    for i in range(len(codewords)):
        for j in range(i + 1, len(codewords)):
            d = bin(codewords[i] ^ codewords[j]).count("1")
            if d < min_dist:
                min_dist = d
    return {
        "n_bits": 4,
        "codeword_length": 16,
        "count": len(codewords),
        "min_hamming_distance": min_dist,
        "expected_min_distance": 1 << (4 - 1),
        "masks": codewords,
    }


def chernoff_hoeffding_ci(successes: int, n: int, *, delta: float = 0.05) -> dict[str, float]:
    """Exact finite-sample Hoeffding 1-delta confidence interval for Bernoulli rate."""
    if n <= 0:
        return {"p_hat": 0.0, "eps": 1.0, "low": 0.0, "high": 1.0}
    p_hat = float(successes) / float(n)
    eps = math.sqrt(math.log(2.0 / max(1e-12, float(delta))) / (2.0 * float(n)))
    return {
        "p_hat": round(p_hat, 6),
        "eps": round(eps, 6),
        "low": round(max(0.0, p_hat - eps), 6),
        "high": round(min(1.0, p_hat + eps), 6),
    }


def borel_cantelli_alpha_spend(step_k: int, *, alpha_total: float = 0.05) -> float:
    """1st Borel-Cantelli summable alpha-spending schedule: alpha_k = 6*alpha / (pi^2 * k^2)."""
    k = max(1, int(step_k))
    return float(alpha_total) * (6.0 / (math.pi * math.pi * k * k))


def simpson_collapsibility_check(strata_counts: Mapping[str, tuple[int, int]]) -> dict[str, Any]:
    """Check whether treatment/control allocation weights match across strata (s == t)."""
    totals = [int(a) + int(b) for a, b in strata_counts.values()]
    ratios = [int(a) / max(1, int(a) + int(b)) for a, b in strata_counts.values()]
    max_drift = max(ratios) - min(ratios) if ratios else 0.0
    return {
        "strata": len(strata_counts),
        "max_allocation_drift": round(max_drift, 6),
        "collapsible": bool(max_drift <= 0.05),
        "total_items": sum(totals),
    }


def mcnemar_exact_p(n01: int, n10: int) -> float:
    """Exact two-sided binomial McNemar p-value on discordant pairs (n01, n10)."""
    a, b = int(n01), int(n10)
    m = a + b
    if m == 0:
        return 1.0
    k = min(a, b)
    tail = sum(math.comb(m, i) for i in range(k + 1)) / (2.0 ** m)
    return float(min(1.0, 2.0 * tail))
