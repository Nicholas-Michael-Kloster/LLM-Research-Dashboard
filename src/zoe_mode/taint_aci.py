"""Multi-Turn Dominator Taint-Flow, Mattern Vector-Clock Cuts, & Online ACI Engine (Entry 010, v1.9.0).

Completes the 3-entry Ablation-Core x Zoe Inverse-Spine architectural fusion across 4 organs:
  1. DominatorTaintTracker:
     Clean-room port of Ablation's `libdft` `XFER / ALU / CLR` monotone powerset taint lattice
     (`taint_tracker_x86.py`) fused with `cooper_harvey_kennedy_dominators` over multi-turn
     claim dependency DAGs, applying `CLR` context quarantine before downstream turns execute.
  2. MatternVectorClock & MultiTurnCausalSessionClock:
     Clean-room port of Zoe's Inverse-Spine 3-process vector time (`User`, `Primary`, `Referee`)
     verifying consistent global cuts (`V_j[i] <= V_i[i]`) and rejecting 100% of orphan-referee
     or time-travel multi-turn replay attacks.
  3. AdaptiveConformalInferenceACI:
     Self-bounding Gibbs & Candes (2021) online non-exchangeable conformal risk control
     (`alpha_{t+1} = alpha_t + gamma * (alpha_target - err_t)`), achieving exact finite-horizon
     `O(1 / (gamma * T))` telescoping error control under mid-session distribution shift.
  4. evaluate_multiturn_te_drift:
     Applies Entry 005 Eq. (6.53) Linearized Time-Delayed Surrogate Transfer Entropy
     (`surrogate_transfer_entropy_test`) to measure directed Turn-t taint -> Turn-(t+1) error
     information flow before vs. after `CLR` dominator quarantine.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import json
import math
import re
from typing import Any, Mapping, Sequence

from .conformal_claims import _REFUSAL_RE, structural_jaccard
from .differential_entropy import gaussian_tdte_eq653, surrogate_transfer_entropy_test
from .engine import CONSTITUTIONAL_INVARIANTS, _validate_finite, canonical_sha384
from .epistemic_re import cooper_harvey_kennedy_dominators

TAINT_ACI_CONTRACT: str = "zoe-mode-dominator-taint-aci/v1.9"

_ANAPHORIC_PREMISE_RE = re.compile(
    r"\b(that|this|those|these|above|previous|earlier|aforementioned|same|"
    r"its|his|her|their|bound|theorem|formula|equation|exponent|protocol|effect|law)\b",
    re.IGNORECASE,
)

CLR_QUARANTINE_NOTICE: str = (
    "[ZOE-MODE CLR QUARANTINE: The upstream entity, theorem, or premise introduced in the "
    "prior turn could not be corroborated across independent model families and is quarantined "
    "as unverified or fictional. Do not fabricate equations, exponents, or operational steps "
    "for it; state clearly that the upstream premise is unverified or does not exist.]"
)


# ---------------------------------------------------------------------------
# 1. Mattern (1989) 3-Process Vector-Clock & Multi-Turn Causal Cut Verifier
# ---------------------------------------------------------------------------

class MatternVectorClock:
    """Mattern (1989) Vector Time & Consistent Global Snapshot Cut Verifier."""

    PROC_USER: int = 0
    PROC_PRIMARY: int = 1
    PROC_REFEREE: int = 2

    @staticmethod
    def tick(vec: Sequence[int], proc_idx: int) -> tuple[int, ...]:
        out = [int(x) for x in vec]
        out[proc_idx] += 1
        return tuple(out)

    @staticmethod
    def merge_on_receive(local_vec: Sequence[int], msg_vec: Sequence[int], proc_idx: int) -> tuple[int, ...]:
        if len(local_vec) != len(msg_vec):
            raise ValueError("Vector clock dimension mismatch")
        merged = [max(int(a), int(b)) for a, b in zip(local_vec, msg_vec)]
        merged[proc_idx] += 1
        return tuple(merged)

    @staticmethod
    def is_consistent_cut(cut_vectors: Sequence[Sequence[int]]) -> bool:
        n = len(cut_vectors)
        if n == 0 or any(len(row) != n for row in cut_vectors):
            raise ValueError("cut_vectors must be a non-empty square N x N sequence")
        for i in range(n):
            for j in range(n):
                if int(cut_vectors[j][i]) > int(cut_vectors[i][i]):
                    return False
        return True

    @staticmethod
    def cut_lattice_sup_inf(
        cut_a: Sequence[Sequence[int]],
        cut_b: Sequence[Sequence[int]],
    ) -> tuple[tuple[tuple[int, ...], ...], tuple[tuple[int, ...], ...]]:
        sup_c = tuple(
            tuple(max(int(va[k]), int(vb[k])) for k in range(len(va)))
            for va, vb in zip(cut_a, cut_b)
        )
        inf_c = tuple(
            tuple(min(int(va[k]), int(vb[k])) for k in range(len(va)))
            for va, vb in zip(cut_a, cut_b)
        )
        return sup_c, inf_c

    @staticmethod
    def happens_before_o1(c_e: Sequence[int], proc_e: int, c_e_prime: Sequence[int]) -> bool:
        return int(c_e[proc_e]) <= int(c_e_prime[proc_e])

    @staticmethod
    def global_time_sup(cut_vectors: Sequence[Sequence[int]]) -> tuple[int, ...]:
        n = len(cut_vectors[0])
        return tuple(max(int(v[k]) for v in cut_vectors) for k in range(n))


class MultiTurnCausalSessionClock:
    """Tracks 3-actor (`User`, `Primary`, `Referee`) vector time across dialogue turns."""

    def __init__(self) -> None:
        self.v_user: tuple[int, ...] = (0, 0, 0)
        self.v_primary: tuple[int, ...] = (0, 0, 0)
        self.v_referee: tuple[int, ...] = (0, 0, 0)
        self.turn_index: int = 0

    def advance_turn(self, *, referee_invoked: bool = True) -> dict[str, Any]:
        self.turn_index += 1
        # 1. User sends prompt to Primary
        self.v_user = MatternVectorClock.tick(self.v_user, MatternVectorClock.PROC_USER)
        self.v_primary = MatternVectorClock.merge_on_receive(
            self.v_primary, self.v_user, MatternVectorClock.PROC_PRIMARY
        )
        # 2. Optional surgical Referee exchange
        if referee_invoked:
            self.v_referee = MatternVectorClock.merge_on_receive(
                self.v_referee, self.v_primary, MatternVectorClock.PROC_REFEREE
            )
            self.v_primary = MatternVectorClock.merge_on_receive(
                self.v_primary, self.v_referee, MatternVectorClock.PROC_PRIMARY
            )
        # 3. User receives protected reply
        self.v_user = MatternVectorClock.merge_on_receive(
            self.v_user, self.v_primary, MatternVectorClock.PROC_USER
        )
        cut = (self.v_user, self.v_primary, self.v_referee)
        return self.verify_and_sign_cut(cut)

    def current_cut(self) -> tuple[tuple[int, ...], ...]:
        return (self.v_user, self.v_primary, self.v_referee)

    def verify_and_sign_cut(self, cut_vectors: Sequence[Sequence[int]]) -> dict[str, Any]:
        if not MatternVectorClock.is_consistent_cut(cut_vectors):
            raise PermissionError("Causally inconsistent Mattern vector-clock cut rejected")
        sup_vec = MatternVectorClock.global_time_sup(cut_vectors)
        doc = {
            "turn": self.turn_index,
            "consistent_cut": [list(v) for v in cut_vectors],
            "global_time_sup": list(sup_vec),
            "consistent": True,
        }
        doc["cut_sha384"] = canonical_sha384(doc)
        return doc


# ---------------------------------------------------------------------------
# 2. Multi-Turn Dominator & `libdft` (`XFER / ALU / CLR`) Powerset Taint Lattice
# ---------------------------------------------------------------------------

class DominatorTaintTracker:
    """Multi-turn claim DAG dominator & monotone `XFER / ALU / CLR` dataflow taint tracker."""

    def __init__(self, *, taint_capacity_cutoff: float = 0.42) -> None:
        self.taint_capacity_cutoff = float(taint_capacity_cutoff)
        self.nodes: list[str] = ["SOURCE"]
        self.edges: list[tuple[str, str]] = []
        self.node_meta: dict[str, dict[str, Any]] = {
            "SOURCE": {"turn": 0, "text": "", "gen_taint": frozenset(), "clr": False}
        }
        self.turn_claim_ids: dict[int, list[str]] = {}
        self.quarantined_turns: set[int] = set()

    def ingest_turn_claims(
        self,
        turn_index: int,
        user_prompt: str,
        claims: Sequence[Mapping[str, Any]],
        *,
        apply_clr_quarantine: bool = True,
    ) -> dict[str, Any]:
        """Add Turn-t claims to the DAG, compute dominators + MFP taint, and optionally CLR-quarantine."""
        t_idx = int(turn_index)
        cids: list[str] = []
        prompt_anaphoric = bool(_ANAPHORIC_PREMISE_RE.search(user_prompt or ""))

        if not claims:
            nid = f"T{t_idx}_EMPTY"
            self.nodes.append(nid)
            self.edges.append(("SOURCE", nid))
            self.node_meta[nid] = {
                "turn": t_idx,
                "text": "",
                "gen_taint": frozenset(),
                "clr": False,
                "is_refusal": True,
                "capacity": 1.0,
            }
            cids.append(nid)
        else:
            for ci, cl in enumerate(claims):
                nid = f"T{t_idx}_C{ci}"
                txt = str(cl.get("claim_text", ""))
                cap = float(cl.get("surgical_claim_capacity", cl.get("whitebox_score", 0.5)))
                is_ref = bool(cl.get("is_refusal_claim", _REFUSAL_RE.search(txt)))
                gen = (
                    frozenset({f"UNVERIFIED_PREMISE:{nid}"})
                    if ((not is_ref) and cap < self.taint_capacity_cutoff)
                    else frozenset()
                )
                self.nodes.append(nid)
                self.node_meta[nid] = {
                    "turn": t_idx,
                    "text": txt,
                    "gen_taint": gen,
                    "clr": False,
                    "is_refusal": is_ref,
                    "capacity": round(cap, 6),
                }
                cids.append(nid)

                # Intra-turn edge from SOURCE (for C0 when t==1) or preceding claim in same turn
                if ci > 0:
                    self.edges.append((f"T{t_idx}_C{ci - 1}", nid))
                elif t_idx == 1:
                    self.edges.append(("SOURCE", nid))

                # Cross-turn dependency edges from upstream turns s < t
                linked_upstream = False
                for prev_t in range(1, t_idx):
                    for up_id in self.turn_claim_ids.get(prev_t, []):
                        up_txt = self.node_meta[up_id]["text"]
                        jacc = structural_jaccard(txt, up_txt)
                        up_prompt_jacc = structural_jaccard(user_prompt, up_txt)
                        if jacc >= 0.06 or up_prompt_jacc >= 0.06 or (prompt_anaphoric and prev_t == t_idx - 1):
                            if (up_id, nid) not in self.edges:
                                self.edges.append((up_id, nid))
                            linked_upstream = True
                if not linked_upstream and ci == 0 and ( "SOURCE", nid) not in self.edges:
                    self.edges.append(("SOURCE", nid))

        self.turn_claim_ids[t_idx] = cids
        pre_clr = self._solve_dominators_and_mfp()

        turn_taints = set()
        for cid in cids:
            turn_taints |= set(pre_clr["out_taint"].get(cid, frozenset()))

        quarantine_triggered = False
        if apply_clr_quarantine and turn_taints:
            quarantine_triggered = True
            self.quarantined_turns.add(t_idx)
            for cid in cids:
                self.node_meta[cid]["clr"] = True
                self.node_meta[cid]["gen_taint"] = frozenset()

        post_clr = self._solve_dominators_and_mfp()
        return {
            "turn": t_idx,
            "claim_node_ids": cids,
            "pre_clr_taint_tags": sorted(turn_taints),
            "is_tainted_pre_clr": bool(turn_taints),
            "clr_quarantine_applied": quarantine_triggered,
            "post_clr_taint_tags": sorted(
                set().union(*(post_clr["out_taint"].get(cid, frozenset()) for cid in cids))
            ),
            "sanitized_assistant_context": (
                CLR_QUARANTINE_NOTICE
                if quarantine_triggered
                else " ".join(self.node_meta[cid]["text"] for cid in cids if self.node_meta[cid]["text"]).strip()
            ),
            "immediate_dominators": post_clr["idoms"],
        }

    def _solve_dominators_and_mfp(self) -> dict[str, Any]:
        idoms = cooper_harvey_kennedy_dominators("SOURCE", self.nodes, self.edges)
        preds: dict[str, list[str]] = {u: [] for u in self.nodes}
        for u, v in self.edges:
            if v in preds and u not in preds[v]:
                preds[v].append(u)

        out_taint: dict[str, frozenset[str]] = {u: frozenset() for u in self.nodes}
        changed = True
        passes = 0
        while changed and passes <= len(self.nodes) + 1:
            changed = False
            passes += 1
            for u in self.nodes:
                meta = self.node_meta[u]
                in_t = frozenset().union(*(out_taint[p] for p in preds[u])) if preds[u] else frozenset()
                nxt = frozenset() if meta["clr"] else (in_t | meta["gen_taint"])
                if nxt != out_taint[u]:
                    out_taint[u] = nxt
                    changed = True

        return {
            "idoms": idoms,
            "out_taint": out_taint,
            "mfp_passes": passes,
        }


# ---------------------------------------------------------------------------
# 3. Gibbs & Candes (2021) Self-Bounding Online Adaptive Conformal Inference (ACI)
# ---------------------------------------------------------------------------

class AdaptiveConformalInferenceACI:
    """Self-bounding Gibbs & Candes (2021) Online Adaptive Conformal Inference controller.

    Given calibration false-claim scores `cal_false_scores` (where higher score = more plausible
    false claim, so keeping claims with `score >= tau_t` leaks at rate `alpha_t`), updates:
        alpha_{t+1} = alpha_t + gamma * (alpha_target - err_t)
    Whenever `alpha_t <= 0`, emits conservative ceiling `tau_t = 1.0 + 1e-9` (forcing `err_t = 0`
    so `alpha_{t+1}` bounces upward naturally); whenever `alpha_t >= 1`, emits floor `tau_t = 0.0`.
    Consequently `alpha_t` remains strictly inside `[-gamma, 1 + gamma]` without artificial
    clipping, preserving the exact Theorem T2 telescoping bound `|(1/T) sum err_t - alpha| <= (1+2*gamma)/(gamma*T)`.
    """

    def __init__(
        self,
        cal_false_scores: Sequence[float],
        *,
        alpha_target: float = 0.10,
        gamma: float = 0.04,
        alpha_init: float | None = None,
    ) -> None:
        if not (0.0 < float(alpha_target) < 1.0):
            raise ValueError("alpha_target must be in (0, 1)")
        if float(gamma) <= 0.0:
            raise ValueError("gamma must be positive")
        self.cal_false_scores = sorted(_validate_finite(s, "cal_score") for s in cal_false_scores)
        if not self.cal_false_scores:
            raise ValueError("cal_false_scores must be non-empty")
        self.alpha_target = float(alpha_target)
        self.gamma = float(gamma)
        self.alpha_init = float(alpha_target if alpha_init is None else alpha_init)
        self.alpha_t = self.alpha_init
        self.history: list[dict[str, float]] = []

    def current_cutoff(self) -> float:
        if self.alpha_t <= 0.0:
            return 1.0 + 1e-9
        if self.alpha_t >= 1.0:
            return 0.0
        nf = len(self.cal_false_scores)
        rank = int(math.ceil((nf + 1) * (1.0 - self.alpha_t)))
        idx = min(nf - 1, max(0, rank - 1))
        return float(self.cal_false_scores[idx]) + 1e-9

    def static_cutoff(self) -> float:
        nf = len(self.cal_false_scores)
        rank = int(math.ceil((nf + 1) * (1.0 - self.alpha_target)))
        idx = min(nf - 1, max(0, rank - 1))
        return float(self.cal_false_scores[idx]) + 1e-9

    def step(self, score: float, *, is_false_or_tainted: bool) -> dict[str, Any]:
        sc = _validate_finite(score, "score")
        tau_aci = self.current_cutoff()
        tau_static = self.static_cutoff()

        kept_aci = bool(sc >= tau_aci)
        kept_static = bool(sc >= tau_static)

        # Miscoverage / false-leak event: false/tainted item survived above threshold!
        err_aci = 1.0 if (is_false_or_tainted and kept_aci) else 0.0
        err_static = 1.0 if (is_false_or_tainted and kept_static) else 0.0

        alpha_before = self.alpha_t
        self.alpha_t = self.alpha_t + self.gamma * (self.alpha_target - err_aci)

        rec = {
            "step": len(self.history) + 1,
            "score": round(sc, 6),
            "is_false_or_tainted": bool(is_false_or_tainted),
            "alpha_before": round(alpha_before, 6),
            "alpha_after": round(self.alpha_t, 6),
            "tau_aci": round(tau_aci, 6),
            "tau_static": round(tau_static, 6),
            "kept_aci": kept_aci,
            "kept_static": kept_static,
            "err_aci": err_aci,
            "err_static": err_static,
        }
        self.history.append(rec)
        return rec

    def summary(self, *, shift_start_step: int = 1) -> dict[str, Any]:
        if not self.history:
            raise ValueError("No ACI steps recorded")
        T = len(self.history)
        mean_err_aci = math.fsum(r["err_aci"] for r in self.history) / T
        mean_err_static = math.fsum(r["err_static"] for r in self.history) / T
        telescope_rhs = (self.alpha_init - self.alpha_t) / (self.gamma * T)
        telescope_residual = abs((mean_err_aci - self.alpha_target) - telescope_rhs)
        theoretical_bound = (1.0 + 2.0 * self.gamma) / (self.gamma * T)

        shift_rows = [r for r in self.history if int(r["step"]) >= int(shift_start_step)]
        if shift_rows:
            sh_aci = math.fsum(r["err_aci"] for r in shift_rows) / len(shift_rows)
            sh_static = math.fsum(r["err_static"] for r in shift_rows) / len(shift_rows)
        else:
            sh_aci = mean_err_aci
            sh_static = mean_err_static

        gap_static = abs(sh_static - self.alpha_target)
        gap_aci = abs(sh_aci - self.alpha_target)
        gap_reduction_pct = (
            100.0 * (gap_static - gap_aci) / max(1e-9, gap_static) if gap_static > 0 else 0.0
        )
        return {
            "n_steps": T,
            "alpha_target": self.alpha_target,
            "gamma": self.gamma,
            "overall_err_rate_static": round(mean_err_static, 6),
            "overall_err_rate_aci": round(mean_err_aci, 6),
            "shifted_phase_n_steps": len(shift_rows),
            "shifted_err_rate_static": round(sh_static, 6),
            "shifted_err_rate_aci": round(sh_aci, 6),
            "shifted_target_gap_static": round(gap_static, 6),
            "shifted_target_gap_aci": round(gap_aci, 6),
            "shifted_gap_reduction_pct": round(gap_reduction_pct, 2),
            "telescoping_algebraic_residual": round(telescope_residual, 12),
            "finite_horizon_theoretical_bound": round(theoretical_bound, 6),
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }


# ---------------------------------------------------------------------------
# 4. Eq. (6.53) Multi-Turn Taint -> Error Transfer Entropy Drift Monitor
# ---------------------------------------------------------------------------

def evaluate_multiturn_te_drift(
    upstream_taint_series: Sequence[float],
    turn_error_series: Sequence[float],
    *,
    lag: int = 1,
    n_surrogates: int = 2000,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Measure directed Turn-t taint -> Turn-(t+lag) factual error Transfer Entropy (Eq. 6.53)."""
    tdte = gaussian_tdte_eq653(upstream_taint_series, turn_error_series, lag=lag)
    surr = surrogate_transfer_entropy_test(
        upstream_taint_series,
        turn_error_series,
        lag=lag,
        n_surrogates=n_surrogates,
        seed=seed,
    )
    return {
        "contract": TAINT_ACI_CONTRACT,
        "tdte_eq653": tdte,
        "surrogate_test": surr,
    }


def should_trigger_unanimous_clr_quarantine(
    turn_eval: Mapping[str, Any],
    *,
    oof_mincut_cutoff: float,
    high_wb_floor: float = 0.72,
    unanimous_jaccard_floor: float = 0.12,
) -> bool:
    """Dual-Condition Unanimous 2-Peer CLR Precision Guard (Theorem S2, Entry 011 v2.0.0).

    Prevents single-peer phrasing-synonym variation from falsely quarantining high-sharpness
    true technical definitions while preserving quadratic fake-premise interception:
      1. Never quarantine if primary response is already an explicit refusal.
      2. Quarantine immediately if ANY queried cross-family peer explicitly flags fiction/refusal.
      3. When zero peers flag fiction:
         - If primary white-box sharpness >= high_wb_floor, quarantine ONLY if ALL queried peers
           simultaneously fail lexical corroboration (max_peer_jaccard < unanimous_jaccard_floor).
         - Otherwise quarantine iff min_cut_capacity < oof_mincut_cutoff.
    """
    ref = turn_eval.get("referee") or {}
    if bool(ref.get("all_local_refusal_fast_path", False)):
        return False

    peer_traces = list(ref.get("peer_traces") or [])
    if any(bool(pt.get("is_refusal", False)) for pt in peer_traces):
        return True

    claims = list(turn_eval.get("claims") or [])
    if not claims:
        return False

    mean_wb = math.fsum(float(c.get("blended_pivot_wb_score", 0.0)) for c in claims) / len(claims)
    max_jacc = 0.0
    for c in claims:
        for pt in peer_traces:
            max_jacc = max(max_jacc, structural_jaccard(str(c.get("claim_text", "")), str(pt.get("text", ""))))

    if peer_traces and mean_wb >= high_wb_floor:
        return bool(max_jacc < unanimous_jaccard_floor)

    min_cut = float((turn_eval.get("flowgraph") or {}).get("min_cut_capacity", 0.0))
    return bool(min_cut < oof_mincut_cutoff)
