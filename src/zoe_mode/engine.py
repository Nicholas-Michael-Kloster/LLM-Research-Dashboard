"""Pure-Python Operational Metacognition & Multi-Book Scientific Engine for Zoe Mode.

Zero external runtime dependencies required for core math and decision gates.
Implements:
  - Exact Accessible Volume A_tau(p) and finite-top-k pigeonhole certification
  - Exact sorted-knot Lebesgue quadrature K_phi(p) (M_2, Phi_4 = M_4^(1/4), Shannon H)
  - Lipschitz-continuous bandpass functional K_band(p) / (tau_max - tau_min)
  - Exact shift-invariant Capped-Tsallis Variational Policy p*(x) via dual bisection
  - Zoe Mode self-observation gate (ANSWER / GATHER_MORE / ABSTAIN, open-boundary, boxing)
  - Giraud high-dimensional oracle threshold tau*(sigma, V, delta)
  - Huber bounding-chain CFTP coalescence halting diagnostic
  - Ibe Gambler's Ruin absorbing Markov hallucination escape probability
  - Cheung MASEM random-effects GLS pooling + Cochran Q, I^2, tau^2 & THM-15 D_K
  - Spiegelman Negative-Binomial dispersion & Metacognitive Buffer Index (MBI/PTI)
  - Vovk Split Conformal Risk Control (distribution-free finite-sample guarantee)

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import math
import random
from typing import Any, Callable, Mapping, Sequence

ENGINE_VERSION = "1.1.0"  # Frozen for zoe-mode/v1 SHA-384 receipt replay compatibility
CONTRACT = "zoe-mode/v1"

CONSTITUTIONAL_INVARIANTS: dict[str, Any] = {
    "axiom": "measurement != evidence != belief update != action",
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
    "external_actions": 0,
    "tokens_used": 0,
}

VALID_DOMAINS: frozenset[str] = frozenset({"action", "intent", "self"})
STRONG_SOURCE_KINDS: frozenset[str] = frozenset(
    {"sensor", "tool", "document", "validated_reflection"}
)
ALL_SOURCE_KINDS: frozenset[str] = STRONG_SOURCE_KINDS | frozenset(
    {"user", "prior", "system", "prompt", "override"}
)


def canonical_sha384(payload: Mapping[str, Any]) -> str:
    """Return deterministic SHA-384 hex digest over canonical sorted-key JSON."""
    raw = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")
    return hashlib.sha384(raw).hexdigest()


def _validate_finite(val: Any, label: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(float(val)):
        raise ValueError(f"{label} must be a finite real number, got {val!r}")
    return float(val)


def _validate_tau(tau: float) -> float:
    t = _validate_finite(tau, "tau")
    if not (0.0 < t < 1.0):
        raise ValueError(f"tau must lie strictly in (0, 1), got {t!r}")
    return t


def normalize_simplex(
    options: Mapping[str, float],
    *,
    already_probabilities: bool = False,
) -> tuple[dict[str, float], bool]:
    """Validate and normalize an option map onto the probability simplex."""
    if not isinstance(options, Mapping) or not (1 <= len(options) <= 4096):
        raise ValueError("options must be a non-empty mapping with at most 4096 entries")
    cleaned: dict[str, float] = {}
    for k, v in options.items():
        name = str(k).strip()
        if not name:
            raise ValueError("option identifiers must be non-empty strings")
        if name in cleaned:
            raise ValueError(f"duplicate normalized option identifier: {name!r}")
        fv = _validate_finite(v, f"options[{name!r}]")
        if fv < 0.0:
            raise ValueError(f"options[{name!r}] must be nonnegative, got {fv!r}")
        cleaned[name] = fv

    total = math.fsum(cleaned.values())
    if already_probabilities:
        if any(v > 1.0 for v in cleaned.values()):
            raise ValueError("probabilities must lie in [0, 1]")
        if not math.isclose(total, 1.0, rel_tol=0.0, abs_tol=1e-6):
            raise ValueError(f"probabilities must sum to 1.0 within 1e-6, got {total}")
        return ({k: v / total for k, v in cleaned.items()}, False)

    if total <= 0.0:
        raise ValueError("sum of option scores must be strictly positive")
    return ({k: v / total for k, v in cleaned.items()}, True)


def accessible_volume(probs: Sequence[float], tau: float) -> int:
    """Exact strict superlevel-set count A_tau(p) = sum_x 1[p(x) > tau]."""
    t = _validate_tau(tau)
    return sum(1 for p in probs if _validate_finite(p, "p") > t)


def pigeonhole_exact_a_tau(top_probs: Sequence[float], tau: float) -> dict[str, Any]:
    """Certify exact full-vocabulary A_tau(p) from finite top-k probabilities."""
    t = _validate_tau(tau)
    ordered = sorted((_validate_finite(v, "p") for v in top_probs), reverse=True)
    if not ordered:
        raise ValueError("top_probs must be non-empty")
    if any(v < 0.0 or v > 1.0 for v in ordered):
        raise ValueError("top_probs must lie in [0, 1]")
    used = math.fsum(ordered)
    if used > 1.0 + 1e-6:
        raise ValueError(f"top_probs sum exceeds 1.0: {used}")
    residual = max(0.0, 1.0 - used)
    p_k = ordered[-1]
    certified = (p_k <= t) or (residual <= t)
    count = sum(1 for v in ordered if v > t)
    max_possible_extra = int(math.floor(residual / t)) if (not certified and t > 0) else 0
    return {
        "a_tau_lower": count,
        "a_tau_upper": count if certified else count + max_possible_extra,
        "exact_certified": certified,
        "p_k": p_k,
        "residual_mass": residual,
        "markov_envelope_max": int(math.ceil(1.0 / t)) - 1,
    }


def kloster_knot_quadrature(probs: Sequence[float], phi: Callable[[float], float]) -> float:
    """Exact sorted-knot Lebesgue integral K_phi(p) = int_0^1 phi'(tau) A_tau(p) d(tau)."""
    ordered = sorted(_validate_finite(v, "p") for v in probs)
    n = len(ordered)
    if n == 0:
        return 0.0
    prev = 0.0
    phi_prev = float(phi(0.0))
    terms: list[float] = []
    for idx, knot in enumerate(ordered):
        if knot > prev:
            phi_curr = float(phi(knot))
            terms.append(float(n - idx) * (phi_curr - phi_prev))
            prev = knot
            phi_prev = phi_curr
    return math.fsum(terms)


def k_band_lipschitz(
    probs: Sequence[float],
    tau_min: float,
    tau_max: float,
    *,
    normalized: bool = True,
) -> float:
    """Lipschitz-continuous mesoscopic bandpass functional int_{tau_min}^{tau_max} A_tau(p) d(tau)."""
    tmin = _validate_finite(tau_min, "tau_min")
    tmax = _validate_finite(tau_max, "tau_max")
    if not (0.0 < tmin < tmax <= 1.0):
        raise ValueError(f"Require 0 < tau_min < tau_max <= 1, got ({tmin}, {tmax})")

    def phi_band(u: float) -> float:
        return max(0.0, min(u, tmax) - tmin)

    raw = kloster_knot_quadrature(probs, phi_band)
    return raw / (tmax - tmin) if normalized else raw


def _sigmoid(z: float) -> float:
    if z >= 0.0:
        return 1.0 / (1.0 + math.exp(-z))
    ez = math.exp(z)
    return ez / (1.0 + ez)


def compute_spectral_metrics(
    probs: Sequence[float],
    tau: float,
    temperature: float = 0.05,
) -> dict[str, Any]:
    """Compute exact A_tau, smooth surrogate A_tilde, M_2^(1/2), Phi_4 = M_4^(1/4), Shannon H, and knot parity."""
    t = _validate_tau(tau)
    temp = _validate_finite(temperature, "temperature")
    if temp <= 0.0:
        raise ValueError("temperature must be strictly positive")
    p = [_validate_finite(v, "p") for v in probs]
    if not p:
        raise ValueError("probs must be non-empty")

    a_tau = sum(1 for v in p if v > t)
    a_smooth = math.fsum(_sigmoid((v - t) / temp) for v in p)
    m2_direct = math.fsum(v * v for v in p)
    m4_direct = math.fsum(v**4 for v in p)
    shannon_direct = -math.fsum(v * math.log(v) for v in p if v > 0.0)

    m2_knot = kloster_knot_quadrature(p, lambda u: u * u)
    m4_knot = kloster_knot_quadrature(p, lambda u: u**4)
    shannon_knot = kloster_knot_quadrature(p, lambda u: -u * math.log(u) if u > 0.0 else 0.0)

    ranked = sorted(p, reverse=True)
    top1 = ranked[0]
    top2 = ranked[1] if len(ranked) > 1 else 0.0
    markov_cap = int(math.ceil(1.0 / t)) - 1

    tau_min = max(1e-4, 0.5 * t)
    tau_max = min(0.99, max(tau_min + 0.05, 2.5 * t))
    k_band_norm = k_band_lipschitz(p, tau_min, tau_max, normalized=True)

    return {
        "n_options": len(p),
        "tau": t,
        "temperature": temp,
        "a_tau": a_tau,
        "a_smooth": round(a_smooth, 8),
        "m2": round(m2_direct, 8),
        "m2_root": round(math.sqrt(max(0.0, m2_direct)), 8),
        "m4": round(m4_direct, 8),
        "m4_root": round(max(0.0, m4_direct) ** 0.25, 8),
        "phi4": round(max(0.0, m4_direct) ** 0.25, 8),
        "shannon_nats": round(shannon_direct, 8),
        "k_band_lipschitz_norm": round(k_band_norm, 8),
        "top1_prob": round(top1, 8),
        "top2_prob": round(top2, 8),
        "top1_margin": round(top1 - top2, 8),
        "markov_envelope_max": markov_cap,
        "markov_envelope_holds": (a_tau <= markov_cap),
        "knot_m2_abs_error": abs(m2_direct - m2_knot),
        "knot_m4_abs_error": abs(m4_direct - m4_knot),
        "knot_shannon_abs_error": abs(shannon_direct - shannon_knot),
    }


@dataclass(frozen=True)
class CappedTsallisSolution:
    probs: list[float]
    mu: float
    kkt_max_residual: float
    sum_error: float
    support_size: int
    tail_leak_mass: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def solve_capped_tsallis(
    Q: Sequence[float],
    alpha: float = 1.75,
    lam: float = 0.35,
    tau_max: float = 0.35,
    tail_floor: float = 1e-3,
) -> CappedTsallisSolution:
    """Exact shift-invariant dual bisection solver for Bandpass Capped-Tsallis p*(x)."""
    q_vec = [_validate_finite(v, "Q") for v in Q]
    n = len(q_vec)
    if n == 0:
        raise ValueError("Q must be non-empty")
    a = _validate_finite(alpha, "alpha")
    l_val = _validate_finite(lam, "lam")
    tmax = _validate_finite(tau_max, "tau_max")
    if a <= 1.0:
        raise ValueError("alpha must be > 1.0")
    if l_val <= 0.0:
        raise ValueError("lam must be > 0.0")
    if not (0.0 < tmax <= 1.0) or tmax * n < 1.0 - 1e-12:
        raise ValueError(f"tau_max must satisfy 1/|X| <= tau_max <= 1, got {tmax}")

    if tmax * n <= 1.0 + 1e-12:
        probs = [1.0 / n] * n
        return CappedTsallisSolution(
            probs=probs,
            mu=min(q_vec),
            kkt_max_residual=0.0,
            sum_error=abs(math.fsum(probs) - 1.0),
            support_size=n,
            tail_leak_mass=math.fsum(v for v in probs if 0.0 < v < tail_floor),
        )

    q_max = max(q_vec)
    qs = [v - q_max for v in q_vec]
    am1 = a - 1.0
    c = am1 / (a * l_val)
    cap_rhs = tmax**am1

    def eval_mu_s(mu_s: float) -> list[float]:
        out = [0.0] * n
        for i, qv in enumerate(qs):
            val = c * (qv - mu_s)
            if val <= 0.0:
                out[i] = 0.0
            elif val >= cap_rhs:
                out[i] = tmax
            else:
                out[i] = min(tmax, val ** (1.0 / am1))
        return out

    lo = min(qs) - cap_rhs / c - 1.0
    hi = max(qs) + 1.0
    mu_s = 0.5 * (lo + hi)
    for _ in range(120):
        mid = 0.5 * (lo + hi)
        s = math.fsum(eval_mu_s(mid))
        if s > 1.0:
            lo = mid
        else:
            hi = mid
    mu_s = 0.5 * (lo + hi)
    probs = eval_mu_s(mu_s)

    # Compute exact KKT stationarity residual
    max_res = 0.0
    for qv, pv in zip(qs, probs):
        if pv <= 0.0:
            res = max(0.0, qv - mu_s)
        elif pv >= tmax - 1e-14 and tmax < 1.0:
            res = max(0.0, -(qv - mu_s - (a * l_val / am1) * (tmax**am1)))
        else:
            res = abs(qv - mu_s - (a * l_val / am1) * (pv**am1))
        if res > max_res:
            max_res = res

    return CappedTsallisSolution(
        probs=probs,
        mu=q_max + mu_s,
        kkt_max_residual=max_res,
        sum_error=abs(math.fsum(probs) - 1.0),
        support_size=sum(1 for v in probs if v > 0.0),
        tail_leak_mass=math.fsum(v for v in probs if 0.0 < v < tail_floor),
    )


def evaluate_zoe_mode(
    options: Mapping[str, float],
    *,
    tau: float = 0.12,
    domain: str = "action",
    temperature: float = 0.05,
    already_probabilities: bool = False,
    represented_count: int | None = None,
    source_kind: str = "validated_reflection",
    source_id: str = "zoe-mode-self-observer",
    trust: float = 0.90,
    strength: float = 0.85,
    open_boundary: bool = False,
    m4_commit: float = 0.55,
    m4_abstain: float = 0.28,
    margin_commit: float = 0.25,
    var_identifiable: float | None = None,
    var_nonidentifiable: float | None = None,
) -> dict[str, Any]:
    """Run Zoe Mode 0-token self-observation and emit a SHA-384 signed advisory receipt."""
    dom = str(domain).strip().lower()
    if dom not in VALID_DOMAINS:
        raise ValueError(f"domain must be one of {sorted(VALID_DOMAINS)}, got {domain!r}")
    sk = str(source_kind).strip().lower()
    if sk not in ALL_SOURCE_KINDS:
        raise ValueError(f"source_kind must be one of {sorted(ALL_SOURCE_KINDS)}, got {source_kind!r}")
    tr = _validate_finite(trust, "trust")
    st = _validate_finite(strength, "strength")
    if not (0.0 <= tr <= 1.0 and 0.0 <= st <= 1.0):
        raise ValueError("trust and strength must lie in [0, 1]")

    probs_map, heuristic_norm = normalize_simplex(
        options, already_probabilities=already_probabilities
    )
    rep_count = len(probs_map) if represented_count is None else int(represented_count)
    if isinstance(represented_count, bool) or not (0 <= rep_count <= len(probs_map)):
        raise ValueError("represented_count must be an integer in [0, len(options)]")

    metrics = compute_spectral_metrics(list(probs_map.values()), tau, temperature=temperature)
    a_tau = int(metrics["a_tau"])
    phi4 = float(metrics["phi4"])
    margin = float(metrics["top1_margin"])
    boxed = rep_count < a_tau
    strong_evidence = (sk in STRONG_SOURCE_KINDS) and (tr >= 0.70) and (st >= 0.60)

    if open_boundary:
        if a_tau == 0 or phi4 < m4_abstain:
            action = "ABSTAIN"
            reason = "Open-boundary problem with sub-threshold or diffuse support; abstaining."
        else:
            action = "GATHER_MORE"
            reason = "Open-boundary problem forbids blind ANSWER regardless of provenance; gather external proof."
    elif boxed:
        action = "GATHER_MORE"
        reason = "represented_count < A_tau(p): accessible options are being boxed; widen representation."
    elif a_tau == 0:
        action = "ABSTAIN"
        reason = "A_tau(p) == 0: no candidate exceeds the pre-declared evidence threshold tau."
    elif a_tau == 1:
        if strong_evidence and phi4 >= m4_commit:
            action = "ANSWER"
            reason = "Single accessible winner (A_tau == 1) with Phi_4 above commit floor and strong provenance."
        elif not strong_evidence:
            action = "GATHER_MORE"
            reason = "Single option exceeds tau, but provenance is weak; gather strong evidence first."
        else:
            action = "GATHER_MORE"
            reason = "Single option exceeds tau, but Phi_4 concentration is below commit floor."
    elif strong_evidence and phi4 >= m4_commit and margin >= margin_commit:
        action = "ANSWER"
        reason = "Dominant option clears Phi_4 and top-1 margin with strong provenance; retain runner-ups."
    elif phi4 < m4_abstain:
        action = "ABSTAIN"
        reason = "Diffuse multi-hypothesis distribution (Phi_4 below abstain floor); avoid blind commitment."
    else:
        action = "GATHER_MORE"
        reason = "Multiple viable hypotheses (A_tau > 1) remain open; preserve breadth and gather evidence."

    gap_auth = action in ("GATHER_MORE", "ABSTAIN")
    directive = "AUTONOMOUS_GAP_CLOSURE_AUTHORIZED" if gap_auth else "CRYSTALLIZE_AND_EXECUTE"

    partial_id_audit: dict[str, Any] | None = None
    if var_identifiable is not None and var_nonidentifiable is not None:
        partial_id_audit = gustafson_partial_id_audit(var_identifiable, var_nonidentifiable)
        if action == "GATHER_MORE" and not partial_id_audit["sampling_effective"]:
            directive = "ESCALATE_NEW_MODALITY_OR_ABSTAIN"

    ranked = [
        {"id": k, "probability": round(v, 8), "above_tau": bool(v > tau)}
        for k, v in sorted(probs_map.items(), key=lambda kv: (-kv[1], kv[0]))
    ]

    doc: dict[str, Any] = {
        "contract": CONTRACT,
        "engine_version": ENGINE_VERSION,
        "mode": "zoe-mode",
        "directive": directive,
        "gap_closure_authorized": gap_auth,
        "boxed": boxed,
        "represented_count": rep_count,
        "heuristic_normalized": heuristic_norm,
        "threshold": {
            "domain": dom,
            "tau": tau,
            "fixed_during_episode": True,
            "post_hoc_retuning_allowed": False,
        },
        "provenance": {
            "source_kind": sk,
            "source_id": str(source_id),
            "trust": tr,
            "strength": st,
            "strong_evidence": strong_evidence,
        },
        "decision_gate": {
            "action": action,
            "reason": reason,
            "advisory_decision_only": True,
        },
        "partial_identification": partial_id_audit,
        "metrics": metrics,
        "ranked_options": ranked,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    doc["receipt_sha384"] = canonical_sha384(doc)
    return doc


# ---------------------------------------------------------------------------
# Cross-Book Mathematical Upgrades (Giraud, Huber, Ibe, Cheung, Spiegelman, Vovk)
# ---------------------------------------------------------------------------

def giraud_oracle_threshold(sigma: float, vocab_size: int, delta: float = 0.01) -> float:
    """Giraud Birge-Massart Gaussian max-noise oracle probability threshold tau*(sigma, V, delta)."""
    sig = _validate_finite(sigma, "sigma")
    d = _validate_finite(delta, "delta")
    if sig <= 0.0 or vocab_size < 2 or not (0.0 < d < 1.0):
        raise ValueError("Require sigma > 0, vocab_size >= 2, and 0 < delta < 1")
    t_crit = sig * math.sqrt(2.0 * math.log(float(vocab_size) / d))
    e_t = math.exp(t_crit)
    return e_t / (e_t + float(vocab_size - 1))


def huber_cftp_coalesce(
    transition_matrix: Sequence[Sequence[float]],
    budget: int = 16,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Huber Bounding-Chain CFTP coalescence check over a finite-state Markov matrix."""
    n = len(transition_matrix)
    if n < 2 or any(len(row) != n for row in transition_matrix):
        raise ValueError("transition_matrix must be an n x n matrix with n >= 2")
    P = [[_validate_finite(x, "P") for x in row] for row in transition_matrix]
    for i, row in enumerate(P):
        s = math.fsum(row)
        if s <= 0.0 or any(x < 0.0 for x in row):
            raise ValueError(f"Invalid probability row {i}")
        P[i] = [x / s for x in row]

    doeblin_delta = math.fsum(min(P[i][j] for i in range(n)) for j in range(n))
    cdfs = []
    for row in P:
        acc = 0.0
        c = []
        for x in row:
            acc += x
            c.append(acc)
        c[-1] = 1.0
        cdfs.append(c)

    rng = random.Random(seed)
    u_hist = [rng.random() for _ in range(budget)]
    for T in range(1, budget + 1):
        states = list(range(n))
        for step in range(T - 1, -1, -1):
            u = u_hist[step]
            nxt = []
            for s in states:
                chosen = n - 1
                for j, threshold in enumerate(cdfs[s]):
                    if u <= threshold:
                        chosen = j
                        break
                nxt.append(chosen)
            states = nxt
        if len(set(states)) == 1:
            return {
                "coalesced": True,
                "coalescence_time": T,
                "coalesced_state": states[0],
                "doeblin_delta": round(doeblin_delta, 6),
                "theoretical_E_T_upper": round(1.0 / doeblin_delta, 6) if doeblin_delta > 0 else None,
            }
    return {
        "coalesced": False,
        "coalescence_time": budget,
        "coalesced_state": None,
        "doeblin_delta": round(doeblin_delta, 6),
        "theoretical_E_T_upper": round(1.0 / doeblin_delta, 6) if doeblin_delta > 0 else None,
    }


def ibe_gamblers_ruin_escape(q_error: float, state_i: int = 2, barrier_n: int = 6) -> float:
    """Ibe exact absorbing Markov / Gambler's Ruin hallucination escape probability P_escape(i)."""
    q = _validate_finite(q_error, "q_error")
    if not (0.0 <= q <= 1.0):
        raise ValueError("q_error must lie in [0, 1]")
    if not (0 <= state_i <= barrier_n) or barrier_n < 1:
        raise ValueError("Require 0 <= state_i <= barrier_n and barrier_n >= 1")
    if state_i == 0:
        return 0.0
    if state_i == barrier_n:
        return 1.0
    if q == 0.0:
        return 0.0
    if q == 1.0:
        return 1.0
    if abs(q - 0.5) < 1e-12:
        return float(state_i) / float(barrier_n)
    ratio = (1.0 - q) / q
    return (1.0 - ratio**state_i) / (1.0 - ratio**barrier_n)


def thm15_kloster_jensen_dk(distributions: Sequence[Sequence[float]]) -> float:
    """Exact Theorem 15 Kloster-Jensen Brier Disagreement D_K = mean(M_2(p_m)) - M_2(mean_p)."""
    if not distributions:
        raise ValueError("distributions must be non-empty")
    k = len(distributions[0])
    if k == 0 or any(len(d) != k for d in distributions):
        raise ValueError("all distributions must share identical positive dimension")
    m = len(distributions)
    m2_mean = math.fsum(math.fsum(x * x for x in d) for d in distributions) / m
    p_bar = [math.fsum(d[j] for d in distributions) / m for j in range(k)]
    m2_bar = math.fsum(x * x for x in p_bar)
    return max(0.0, m2_mean - m2_bar)


def cheung_masem_pool(
    distributions: Sequence[Sequence[float]],
    within_variances: Sequence[float],
) -> dict[str, Any]:
    """Cheung Random-Effects MASEM / DerSimonian-Laird inverse-variance pooling across model families."""
    m = len(distributions)
    if m < 2 or len(within_variances) != m:
        raise ValueError("Require >= 2 distributions matching within_variances length")
    k = len(distributions[0])
    v = [max(1e-6, _validate_finite(x, "v")) for x in within_variances]
    inv_v = [1.0 / x for x in v]
    sum_inv_v = math.fsum(inv_v)
    w_fe = [x / sum_inv_v for x in inv_v]
    p_fe = [math.fsum(w_fe[i] * distributions[i][j] for i in range(m)) for j in range(k)]

    Q = math.fsum(
        inv_v[i] * math.fsum((distributions[i][j] - p_fe[j]) ** 2 for j in range(k))
        for i in range(m)
    )
    df = m - 1
    c_denom = sum_inv_v - math.fsum(x * x for x in inv_v) / sum_inv_v
    tau2 = max(0.0, (Q - df) / max(c_denom, 1e-12))
    i2 = max(0.0, (Q - df) / Q) if Q > 1e-12 else 0.0

    inv_re = [1.0 / (v[i] + tau2) for i in range(m)]
    sum_inv_re = math.fsum(inv_re)
    w_re = [x / sum_inv_re for x in inv_re]
    p_re = [math.fsum(w_re[i] * distributions[i][j] for i in range(m)) for j in range(k)]
    s_re = math.fsum(p_re)
    p_re = [x / s_re for x in p_re]

    return {
        "pooled_probs": p_re,
        "weights_re": w_re,
        "cochran_Q": round(Q, 8),
        "df": df,
        "tau2_dl": round(tau2, 8),
        "i_squared": round(i2, 8),
        "thm15_dk": round(thm15_kloster_jensen_dk(distributions), 8),
    }


def spiegelman_nb_dispersion(counts: Sequence[float]) -> dict[str, float]:
    """Spiegelman Negative-Binomial overdispersion estimator alpha_NB from discrete A_tau counts."""
    xs = [_validate_finite(c, "count") for c in counts]
    n = len(xs)
    if n < 2:
        raise ValueError("Require at least 2 count observations")
    mu = math.fsum(xs) / n
    var = math.fsum((x - mu) ** 2 for x in xs) / (n - 1)
    vmr = var / mu if mu > 0.0 else 0.0
    alpha_nb = max(0.0, (var - mu) / (mu * mu)) if mu > 0.0 else 0.0
    return {
        "mean": round(mu, 6),
        "variance": round(var, 6),
        "vmr": round(vmr, 6),
        "alpha_nb": round(alpha_nb, 6),
        "overdispersed": bool(var > mu),
    }


def spiegelman_buffer_index(latencies_ms: Sequence[float], free_flow_ms: float | None = None) -> dict[str, float]:
    """Spiegelman Metacognitive Buffer Index (MBI) and Planning Time Index (PTI)."""
    xs = sorted(_validate_finite(v, "latency_ms") for v in latencies_ms)
    if not xs:
        raise ValueError("latencies_ms must be non-empty")
    mean_l = math.fsum(xs) / len(xs)
    idx95 = min(len(xs) - 1, int(math.ceil(0.95 * len(xs))) - 1)
    p95_l = xs[idx95]
    ff = xs[0] if free_flow_ms is None else _validate_finite(free_flow_ms, "free_flow_ms")
    mbi = (p95_l - mean_l) / mean_l if mean_l > 0.0 else 0.0
    pti = p95_l / ff if ff > 0.0 else 0.0
    return {
        "mean_ms": round(mean_l, 4),
        "p95_ms": round(p95_l, 4),
        "mbi": round(mbi, 6),
        "pti": round(pti, 6),
    }


def vovk_split_conformal_calibrate(
    calibration_scores: Sequence[float],
    alpha: float = 0.10,
) -> float:
    """Vovk exact finite-sample split conformal quantile q_hat = Quantile_{ceil((n+1)(1-alpha))/n}."""
    a = _validate_finite(alpha, "alpha")
    if not (0.0 < a < 1.0):
        raise ValueError("alpha must lie strictly in (0, 1)")
    scores = sorted(_validate_finite(s, "score") for s in calibration_scores)
    n = len(scores)
    if n < 1:
        raise ValueError("calibration_scores must be non-empty")
    rank = int(math.ceil((n + 1) * (1.0 - a)))
    if rank > n:
        return float("inf")
    return scores[max(0, rank - 1)]


def vovk_split_conformal_predict(
    candidate_probs: Mapping[str, float],
    q_hat: float,
) -> dict[str, Any]:
    """Construct finite-sample distribution-free conformal prediction set C(x) = {y : 1 - p(y) <= q_hat}."""
    probs_map, _ = normalize_simplex(candidate_probs, already_probabilities=False)
    pred_set = sorted([k for k, p in probs_map.items() if (1.0 - p) <= q_hat + 1e-12])
    return {
        "prediction_set": pred_set,
        "set_size": len(pred_set),
        "singleton_certified": (len(pred_set) == 1),
        "empty_abstain": (len(pred_set) == 0),
        "q_hat": q_hat,
    }


# ---------------------------------------------------------------------------
# v1.1.0 4-Book Upgrades (Gustafson, Hastie-Tibshirani-Wainwright, Rubinstein SMC, Giraud EWA)
# ---------------------------------------------------------------------------

def gustafson_partial_id_audit(
    var_identifiable: float,
    var_nonidentifiable: float,
    *,
    gamma_threshold: float = 0.25,
) -> dict[str, Any]:
    """Gustafson (Ch. 2) transparent reparameterization variance decomposition.

    Separates O(1/n)-shrinkable identifiable variance V_id from non-shrinking
    partial-identification floor V_nonid. When gamma_ID = V_id / (V_id + V_nonid)
    falls below gamma_threshold, repeating samples of the same observable cannot
    collapse uncertainty; escalate to a new evidence modality or abstain.
    """
    v_id = _validate_finite(var_identifiable, "var_identifiable")
    v_non = _validate_finite(var_nonidentifiable, "var_nonidentifiable")
    g_thr = _validate_finite(gamma_threshold, "gamma_threshold")
    if v_id < 0.0 or v_non < 0.0 or not (0.0 < g_thr < 1.0):
        raise ValueError("Require v_id >= 0, v_non >= 0, and 0 < gamma_threshold < 1")
    total = v_id + v_non
    if total == 0.0:
        gamma_id = 1.0
    else:
        gamma_id = v_id / total
    sampling_effective = (v_non == 0.0) or (gamma_id >= g_thr)
    regime = (
        "FULLY_IDENTIFIED"
        if v_non == 0.0
        else ("PARTIALLY_IDENTIFIED_SAMPLEABLE" if sampling_effective else "PARTIALLY_IDENTIFIED_FLOOR_DOMINATED")
    )
    return {
        "var_identifiable": round(v_id, 8),
        "var_nonidentifiable": round(v_non, 8),
        "total_variance": round(total, 8),
        "gamma_id": round(gamma_id, 6),
        "gamma_threshold": g_thr,
        "sampling_effective": sampling_effective,
        "regime": regime,
        "recommendation": (
            "GATHER_MORE_SAMPLES" if sampling_effective else "ESCALATE_NEW_MODALITY_OR_ABSTAIN"
        ),
    }


def hastie_sparse_group_prox(
    group_scores: Sequence[float],
    lam: float,
    alpha: float = 0.5,
) -> dict[str, Any]:
    """Hastie, Tibshirani & Wainwright (Ch. 4, Eqs. 4.20-4.21) Sparse-Group Lasso proximal operator.

    Applies element-wise soft-thresholding S_{lam*alpha}(z) followed by exact group-L2
    shrinkage (1 - lam*(1-alpha) / ||S||_2)_+ * S, pruning weak clusters to exact zero.
    """
    z = [_validate_finite(v, "z") for v in group_scores]
    if not z:
        raise ValueError("group_scores must be non-empty")
    l_val = _validate_finite(lam, "lam")
    a_val = _validate_finite(alpha, "alpha")
    if l_val < 0.0 or not (0.0 <= a_val <= 1.0):
        raise ValueError("Require lam >= 0 and alpha in [0, 1]")

    lam1 = l_val * a_val
    lam_g = l_val * (1.0 - a_val)
    soft = [math.copysign(max(0.0, abs(v) - lam1), v) if abs(v) > lam1 else 0.0 for v in z]
    norm_s = math.sqrt(math.fsum(s * s for s in soft))
    if norm_s <= lam_g or norm_s == 0.0:
        theta = [0.0] * len(z)
        pruned = True
    else:
        scale = 1.0 - lam_g / norm_s
        theta = [scale * s for s in soft]
        pruned = False

    active_df = sum(1 for v in theta if abs(v) > 0.0)
    return {
        "theta": theta,
        "group_pruned_exact_zero": pruned,
        "active_degrees_of_freedom": active_df,
        "soft_l2_norm": round(norm_s, 8),
        "group_screen_threshold": round(lam_g, 8),
    }


def rubinstein_optimal_splitting_plan(target_ell: float, budget_samples: int = 10_000) -> dict[str, Any]:
    """Rubinstein, Ridder & Vaisman (Ch. 4) optimal multilevel splitting plan for rare-event ell.

    Uses the SymPy-verified optimal stage probability c* ~ 0.203188 (minimizing
    (1 - c) / (c * (ln c)^2)) to compute optimal level count T and variance reduction vs CMC.
    """
    ell = _validate_finite(target_ell, "target_ell")
    if not (0.0 < ell < 1.0) or budget_samples < 10:
        raise ValueError("Require 0 < target_ell < 1 and budget_samples >= 10")
    c_star = 0.20318786997997995
    t_opt = max(1, int(round(math.log(ell) / math.log(c_star))))
    c_stage = ell ** (1.0 / t_opt)
    n_per = max(1, budget_samples // t_opt)
    re2_cmc = (1.0 - ell) / (budget_samples * ell)
    re2_split = t_opt * (1.0 - c_stage) / (n_per * c_stage)
    return {
        "target_ell": ell,
        "budget_samples": budget_samples,
        "optimal_c_star": round(c_star, 6),
        "levels_T": t_opt,
        "stage_prob_c": round(c_stage, 6),
        "particles_per_level": n_per,
        "cmc_rel_error": round(math.sqrt(re2_cmc), 6),
        "splitting_rel_error": round(math.sqrt(re2_split), 6),
        "variance_reduction_factor": round(re2_cmc / max(re2_split, 1e-18), 2),
    }


def rubinstein_smc_splitting_escape(
    stage_probs: Sequence[float],
    *,
    particles_per_level: int = 500,
    seed: int = 404,
) -> dict[str, Any]:
    """Simulate Rubinstein multilevel splitting over nested conditional rare-event stages."""
    ps = [_validate_finite(p, "stage_prob") for p in stage_probs]
    if not ps or any(not (0.0 < p <= 1.0) for p in ps):
        raise ValueError("stage_probs must be non-empty with entries in (0, 1]")
    if particles_per_level < 10:
        raise ValueError("particles_per_level must be >= 10")
    rng = random.Random(seed)
    est = 1.0
    exact = 1.0
    stage_hats = []
    for p in ps:
        exact *= p
        hits = sum(1 for _ in range(particles_per_level) if rng.random() < p)
        c_hat = hits / particles_per_level
        stage_hats.append(round(c_hat, 6))
        est *= c_hat
    rel_err = abs(est - exact) / exact if exact > 0.0 else 0.0
    return {
        "levels_T": len(ps),
        "particles_per_level": particles_per_level,
        "total_draws": len(ps) * particles_per_level,
        "exact_ell": exact,
        "splitting_estimate_ell": est,
        "relative_error": round(rel_err, 6),
        "stage_estimates": stage_hats,
    }


def giraud_exponential_aggregation(
    empirical_risks: Sequence[float],
    *,
    beta: float = 0.25,
    prior_weights: Sequence[float] | None = None,
) -> dict[str, Any]:
    """Giraud (Ch. 3) Exponential Weights Aggregation (EWA) with exact Gibbs variational free energy."""
    risks = [_validate_finite(r, "risk") for r in empirical_risks]
    m = len(risks)
    if m < 1:
        raise ValueError("empirical_risks must be non-empty")
    b = _validate_finite(beta, "beta")
    if b <= 0.0:
        raise ValueError("beta must be strictly positive")
    if prior_weights is None:
        pi = [1.0 / m] * m
    else:
        if len(prior_weights) != m:
            raise ValueError("prior_weights length must match empirical_risks")
        raw_pi = [_validate_finite(x, "pi") for x in prior_weights]
        if any(x <= 0.0 for x in raw_pi):
            raise ValueError("prior_weights must be strictly positive")
        s_pi = math.fsum(raw_pi)
        pi = [x / s_pi for x in raw_pi]

    min_r = min(risks)
    unnorm = [pi[i] * math.exp(-(risks[i] - min_r) / b) for i in range(m)]
    z_shift = math.fsum(unnorm)
    weights = [u / z_shift for u in unnorm]
    exp_risk = math.fsum(w * r for w, r in zip(weights, risks))
    kl = math.fsum(w * math.log(w / p) for w, p in zip(weights, pi) if w > 0.0)
    free_energy_lhs = exp_risk + b * kl
    free_energy_rhs = min_r - b * math.log(z_shift)
    return {
        "weights": weights,
        "expected_risk": round(exp_risk, 8),
        "kl_from_prior": round(kl, 8),
        "gibbs_free_energy": round(free_energy_rhs, 8),
        "variational_gap_abs_error": abs(free_energy_lhs - free_energy_rhs),
    }


def giraud_birge_massart_select_k(
    sorted_magnitudes: Sequence[float],
    sigma: float,
    vocab_size: int,
    *,
    c_pen: float = 1.0,
) -> dict[str, Any]:
    """Giraud (Ch. 2) Birge-Massart penalized active-support cardinality selector k*."""
    mags = sorted((abs(_validate_finite(v, "mag")) for v in sorted_magnitudes), reverse=True)
    sig = _validate_finite(sigma, "sigma")
    cp = _validate_finite(c_pen, "c_pen")
    if not mags or sig <= 0.0 or vocab_size < len(mags) or cp <= 0.0:
        raise ValueError("Require non-empty magnitudes, sigma > 0, vocab_size >= len(mags), c_pen > 0")
    total_sq = math.fsum(v * v for v in mags)
    best_k = 0
    best_obj = total_sq
    curve = []
    prefix_sq = 0.0
    for k in range(1, len(mags) + 1):
        prefix_sq += mags[k - 1] ** 2
        rss_k = max(0.0, total_sq - prefix_sq)
        pen_k = cp * (sig**2) * k * ((1.0 + math.sqrt(2.0 * math.log(math.e * vocab_size / k))) ** 2)
        obj_k = rss_k + pen_k
        curve.append({"k": k, "rss": round(rss_k, 6), "penalty": round(pen_k, 6), "objective": round(obj_k, 6)})
        if obj_k < best_obj:
            best_obj = obj_k
            best_k = k
    return {
        "selected_k": best_k,
        "best_objective": round(best_obj, 6),
        "zero_model_rss": round(total_sq, 6),
        "curve": curve,
    }
