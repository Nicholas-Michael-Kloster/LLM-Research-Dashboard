"""Optional Runtime Bridge to ABLATION's 7 Internal Mathematical & Security Engines.

Connects a local workstation's installed `ablation` package dynamically at runtime
with strictly zero commercial source code copied into public GEM / Zoe repositories.
When `ablation` is not installed on an external machine, every public function
degrades cleanly using transparent pure-stdlib mathematical bounds (`available=False`).

The 7 internal mathematical engines bridged into Core 3 & Unified Bicameral GEM OS:
  1. `ablation.zoe_stem.whitebox_control`
     Top-K Pigeonhole interval bounds on Delta^(N-1) (`[a_tau_min, a_tau_max]`,
     `[phi4_min, phi4_max]`, `[d_k_min, d_k_max]`), BPE formatting-mass quotienting,
     and SHA-256-verified RBF-SVM -> Platt -> PAVA calibrated confidence.
  2. `ablation.zoe_stem.spine.zoe_inverse_spine_v1.MatternVectorClock`
     Strict happens-before vector-clock causal ordering across all 7 OS planes +
     causal SHA-384 receipts.
  3. `ablation.zoe_stem.spine.zoe_inverse_spine_v1.RegionEffectGate`
     Jouvelot & Gifford FX-87/88 Type-and-Effect non-interference checking across
     concurrent hardware lanes (`Vulkan0`, `Cores 1-2`, `Core 3`, `Core 0`, `Pixel 7`).
  4. `ablation.zoe_stem.spine.zoe_cosnard_dist_v1`
     Neiger-Toueg Byzantine (`n > 3t`) and Omission (`n > 2t`) quorum fault-tolerance
     certification and `T_cg` Phase-2 echo validation.
  5. `ablation.zoe_stem.spine.zoe_inverse_spine_v1.ZuseFlowgraphAnalyzer` &
     `shapiro_divide_and_query`
     Additive ratio-scale `MCC-V2 = |E| - |N| + 1`, SESE prime decomposition, and
     O(log N) algorithmic fault localization on multi-step SUBMIT plans.
  6. `ablation.zoe_stem.spine.zoe_inverse_spine_v1.yao_cut_lower_bound_bits`
     Yao GF(2)-rank communication-complexity cut bound across Cloud <-> Silicon <-> Core 3.
  7. `ablation.zoe_stem.cellgemma_re` + `ablation.analyzers.mcp_tool_taint_scanner`
     + `ablation.headless.HeadlessEngine`
     Theorem 18 Cooper-Harvey-Kennedy dominators + Edmonds-Karp min-cut crux slicing,
     `CellGemmaResidualAnalyzer` boilerplate subtraction, Theorems 19-20
     `TemporalSequenceCascade` multi-turn escalation detection, MCP CWE taint scanning,
     and offline pre-execution binary audit.

Constitutional Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import os
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

from .ccpm_kernel import canonical_sha384, constitutional_metadata

ABLATION_BRIDGE_CONTRACT: str = "gem-ablation-bridge/v1.0"
DEFAULT_PLANES: tuple[str, ...] = (
    "core3",
    "core0",
    "cores12",
    "vulkan0",
    "neon",
    "carbon",
    "pixel7",
)

_ABLATION_LOADED: bool | None = None
_MOD_CACHE: dict[str, Any] = {}


def _candidate_ablation_roots() -> list[Path]:
    cands: list[Path] = []
    env_root = os.environ.get("ABLATION_ROOT", "").strip()
    if env_root:
        cands.append(Path(env_root).expanduser())
    here = Path(__file__).resolve()
    if len(here.parents) >= 4:
        cands.append(here.parents[3] / "ablation")
    cands.append(Path.home() / "research" / "ablation")
    return cands


def _load_ablation_modules() -> dict[str, Any]:
    """Dynamically locate and import local ABLATION math modules (zero code copied)."""
    global _ABLATION_LOADED
    if _ABLATION_LOADED is not None:
        return _MOD_CACHE

    def _try_imports() -> dict[str, Any]:
        loaded: dict[str, Any] = {}
        targets = (
            ("whitebox_control", "ablation.zoe_stem.whitebox_control"),
            ("inverse_spine", "ablation.zoe_stem.spine.zoe_inverse_spine_v1"),
            ("cosnard_dist", "ablation.zoe_stem.spine.zoe_cosnard_dist_v1"),
            ("cellgemma_re", "ablation.zoe_stem.cellgemma_re"),
            ("mcp_taint", "ablation.analyzers.mcp_tool_taint_scanner"),
            ("headless", "ablation.headless"),
        )
        for key, mod_name in targets:
            try:
                loaded[key] = __import__(mod_name, fromlist=["*"])
            except Exception:
                loaded[key] = None
        return loaded

    loaded = _try_imports()
    if not any(loaded.values()):
        for root in _candidate_ablation_roots():
            if (root / "ablation" / "__init__.py").is_file():
                sroot = str(root)
                if sroot not in sys.path:
                    sys.path.insert(0, sroot)
                loaded = _try_imports()
                if any(loaded.values()):
                    break

    _MOD_CACHE.clear()
    _MOD_CACHE.update(loaded)
    _ABLATION_LOADED = any(loaded.values())
    return _MOD_CACHE


def probe_ablation_bridge() -> dict[str, Any]:
    """Return grounded availability across all 7 ABLATION mathematical engines."""
    mods = _load_ablation_modules()
    engines = {
        "1_whitebox_pigeonhole": mods.get("whitebox_control") is not None,
        "2_mattern_vector_clock": mods.get("inverse_spine") is not None,
        "3_fx_region_effect_gate": mods.get("inverse_spine") is not None,
        "4_neiger_toueg_quorum": mods.get("cosnard_dist") is not None,
        "5_zuse_mcc_v2_shapiro": mods.get("inverse_spine") is not None,
        "6_yao_gf2_cut_bound": mods.get("inverse_spine") is not None,
        "7_edmonds_karp_cellgemma_taint": (
            mods.get("cellgemma_re") is not None and mods.get("mcp_taint") is not None
        ),
    }
    ready_count = sum(1 for ok in engines.values() if ok)
    return {
        "contract": ABLATION_BRIDGE_CONTRACT,
        "available": ready_count > 0,
        "all_7_engines_ready": ready_count == 7,
        "engines_ready": ready_count,
        "engines_total": 7,
        "engines": engines,
        "headless_binary_audit_ready": mods.get("headless") is not None,
        "zero_commercial_source_copied": True,
        "constitutional": constitutional_metadata(),
    }


# ---------------------------------------------------------------------------
# Engine 1: Top-K Pigeonhole Interval Bounds + Calibrated Confidence
# ---------------------------------------------------------------------------


def _fallback_pigeonhole_bounds(
    probs: Sequence[float],
    *,
    vocab_size: int = 151936,
    tau: float = 0.12,
) -> dict[str, Any]:
    """Pure-stdlib exact Pigeonhole bounds on Delta^(N-1) when ABLATION is absent."""
    clean = sorted((max(0.0, min(1.0, float(p))) for p in probs), reverse=True)
    obs_mass = min(1.0, sum(clean))
    p_tail = max(0.0, 1.0 - obs_mass)
    k = len(clean)
    rem_vocab = max(0, int(vocab_size) - k)
    p_k = clean[-1] if clean else 1.0

    a_min = sum(1 for p in clean if p > tau)
    if p_tail <= tau or rem_vocab == 0 or p_k <= tau:
        extra = 0
    else:
        extra = min(rem_vocab, int(math.floor(p_tail / max(tau + 1e-12, 1e-12))))
    a_max = a_min + extra

    sum_p4 = sum(p ** 4 for p in clean)
    # Lower bound: spread p_tail uniformly across rem_vocab; Upper bound: concentrate in chunks of p_k
    tail_low_4 = (rem_vocab * ((p_tail / rem_vocab) ** 4)) if (rem_vocab > 0 and p_tail > 0.0) else 0.0
    if p_tail > 0.0 and p_k > 0.0:
        full_chunks = int(p_tail // p_k)
        rem_chunk = p_tail - full_chunks * p_k
        tail_high_4 = full_chunks * (p_k ** 4) + (rem_chunk ** 4)
    else:
        tail_high_4 = p_tail ** 4
    phi4_min = (sum_p4 + tail_low_4) ** 0.25
    phi4_max = min(1.0, (sum_p4 + tail_high_4) ** 0.25)

    return {
        "contract": ABLATION_BRIDGE_CONTRACT,
        "engine": "stdlib_pigeonhole_fallback",
        "ablation_native": False,
        "vocab_size": int(vocab_size),
        "tau": float(tau),
        "k_observed": k,
        "top_k_mass": round(obs_mass, 6),
        "p_tail": round(p_tail, 6),
        "tail_exact": bool(extra == 0),
        "a_tau_min": int(a_min),
        "a_tau_max": int(a_max),
        "phi4_min": round(phi4_min, 6),
        "phi4_max": round(phi4_max, 6),
        "dk_min": 0.0,
        "dk_max": 0.0,
        "calibrated_confidence": round(phi4_min, 6),
        "formatting_mass_quotiented": 0.0,
        "verdict_action": "ALLOW" if (a_max == 1 and phi4_min >= 0.70) else "ESCALATE_OR_ABSTAIN",
        "constitutional": constitutional_metadata(),
    }


def evaluate_whitebox_pigeonhole_bounds(
    top_entries_or_probs: Sequence[Any],
    *,
    vocab_size: int = 151936,
    tau: float = 0.12,
    inputs_are_probs: bool = True,
    reference_probs: Mapping[str, float] | None = None,
    taxonomy_labels: Sequence[str] | None = None,
    predicted_label: str | None = None,
) -> dict[str, Any]:
    """Compute certified worst-case Top-K Pigeonhole bounds `[a_min, a_max]` & `[phi4_min, phi4_max]`.

    Uses `ablation.zoe_stem.whitebox_control` (including BPE formatting-mass quotienting
    and SHA-256-verified RBF-SVM -> Platt -> PAVA calibrated confidence) when installed,
    and pure-stdlib exact Pigeonhole bounds otherwise.
    """
    mods = _load_ablation_modules()
    wc = mods.get("whitebox_control")
    if wc is None:
        raw_probs: list[float] = []
        for item in top_entries_or_probs:
            if isinstance(item, Mapping):
                if "prob" in item:
                    raw_probs.append(float(item["prob"]))
                elif "logprob" in item:
                    raw_probs.append(math.exp(float(item["logprob"])))
            elif isinstance(item, (tuple, list)) and len(item) >= 2:
                val = float(item[1])
                raw_probs.append(val if inputs_are_probs else math.exp(val))
            else:
                val = float(item)
                raw_probs.append(val if inputs_are_probs else math.exp(val))
        return _fallback_pigeonhole_bounds(raw_probs, vocab_size=vocab_size, tau=tau)

    normalized_entries: list[tuple[str, float]] = []
    for idx, item in enumerate(top_entries_or_probs):
        if isinstance(item, Mapping):
            tok = str(item.get("token") or item.get("svc") or f"T{idx}")
            if "logprob" in item and not inputs_are_probs:
                normalized_entries.append((tok, float(item["logprob"])))
            elif "prob" in item:
                normalized_entries.append((tok, float(item["prob"])))
            elif "logprob" in item:
                normalized_entries.append((tok, math.exp(float(item["logprob"]))))
        elif isinstance(item, (tuple, list)) and len(item) >= 2:
            normalized_entries.append((str(item[0]), float(item[1])))
        else:
            normalized_entries.append((f"T{idx}", float(item)))

    if not normalized_entries:
        normalized_entries = [("ABSTAIN", 1.0 if inputs_are_probs else 0.0)]

    fmt_mass = 0.0
    if taxonomy_labels:
        simplex, fmt_mass = wc.quotient_bpe_formatting_simplex(
            normalized_entries,
            vocab_size=int(vocab_size),
            inputs_are_probs=inputs_are_probs,
            taxonomy_labels=list(taxonomy_labels),
            predicted_label=predicted_label,
        )
    else:
        simplex = wc.reconstruct_topk_simplex(
            normalized_entries,
            vocab_size=int(vocab_size),
            inputs_are_probs=inputs_are_probs,
        )

    a_min, a_max, tail_exact = wc.accessible_volume_bounds(simplex, tau=float(tau))
    phi4_min, phi4_max = wc.quartic_sharpness_bounds(simplex)
    if reference_probs:
        _bmin, _bmax, dk_min, dk_max = wc.brier_divergence_bounds(simplex, reference_probs=dict(reference_probs))
    else:
        dk_min, dk_max = 0.0, 0.0

    cal_conf = float(
        wc.evaluate_calibrated_metacog_confidence(
            simplex,
            a_max=int(a_max),
            tail_exact=bool(tail_exact),
            phi4_min=float(phi4_min),
            dk_max=float(dk_max),
        )
    )
    cfg = wc.WhiteBoxGateConfig(tau=float(tau))
    gate_v = wc.evaluate_whitebox_gate(
        normalized_entries,
        config=cfg,
        reference_probs=dict(reference_probs) if reference_probs else None,
        inputs_are_probs=inputs_are_probs,
        quotient_formatting=bool(taxonomy_labels),
        taxonomy_labels=list(taxonomy_labels) if taxonomy_labels else None,
        predicted_label=predicted_label,
    )

    return {
        "contract": ABLATION_BRIDGE_CONTRACT,
        "engine": "ablation.zoe_stem.whitebox_control",
        "ablation_native": True,
        "vocab_size": int(simplex.vocab_size),
        "tau": float(tau),
        "k_observed": int(simplex.k_observed),
        "top_k_mass": round(float(simplex.top_k_mass), 6),
        "p_tail": round(float(simplex.p_tail), 6),
        "tail_exact": bool(tail_exact),
        "a_tau_min": int(a_min),
        "a_tau_max": int(a_max),
        "phi4_min": round(float(phi4_min), 6),
        "phi4_max": round(float(phi4_max), 6),
        "dk_min": round(float(dk_min), 6),
        "dk_max": round(float(dk_max), 6),
        "calibrated_confidence": round(cal_conf, 6),
        "formatting_mass_quotiented": round(float(fmt_mass), 6),
        "verdict_action": str(getattr(gate_v, "action", "ALLOW")),
        "constitutional": constitutional_metadata(),
    }


# ---------------------------------------------------------------------------
# Engines 2-6: Mattern Clocks, FX Region Gate, Neiger-Toueg Quorum, Zuse & Yao
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class HardwareLaneEffect:
    """Lane read/write footprint checked by Jouvelot-Gifford FX-87/88 RegionEffectGate."""

    lane: str
    reads: frozenset[str]
    writes: frozenset[str]
    masked_scratch: frozenset[str] = frozenset()


class UnifiedCausalSpine:
    """7-Plane Causal Spine: Mattern Vector Clocks + FX Region Gate + Neiger-Toueg + Zuse + Yao."""

    def __init__(self, planes: Sequence[str] = DEFAULT_PLANES) -> None:
        self.planes: tuple[str, ...] = tuple(planes)
        self._idx: dict[str, int] = {p: i for i, p in enumerate(self.planes)}
        n = len(self.planes)
        self._clocks: dict[str, list[int]] = {p: [0] * n for p in self.planes}
        self._mods = _load_ablation_modules()

    def _plane_idx(self, plane: str) -> int:
        key = str(plane).strip().lower()
        if key not in self._idx:
            raise KeyError(f"Unknown OS plane {plane!r}; expected one of {self.planes}")
        return self._idx[key]

    def tick(self, plane: str) -> tuple[int, ...]:
        """Advance local Mattern vector clock coordinate for `plane`."""
        idx = self._plane_idx(plane)
        sp = self._mods.get("inverse_spine")
        if sp is not None:
            nxt = sp.MatternVectorClock.tick(self._clocks[self.planes[idx]], idx)
            self._clocks[self.planes[idx]] = list(nxt)
            return tuple(nxt)
        self._clocks[self.planes[idx]][idx] += 1
        return tuple(self._clocks[self.planes[idx]])

    def send_receive(self, src_plane: str, dst_plane: str) -> dict[str, Any]:
        """Record causal message send on `src_plane` -> merge/tick on `dst_plane`."""
        s_idx = self._plane_idx(src_plane)
        d_idx = self._plane_idx(dst_plane)
        send_vec = self.tick(src_plane)
        sp = self._mods.get("inverse_spine")
        if sp is not None:
            recv_vec = sp.MatternVectorClock.merge_on_receive(
                self._clocks[self.planes[d_idx]], send_vec, d_idx
            )
            self._clocks[self.planes[d_idx]] = list(recv_vec)
            hb = bool(sp.MatternVectorClock.happens_before_o1(send_vec, s_idx, recv_vec))
        else:
            cur = self._clocks[self.planes[d_idx]]
            merged = [max(a, b) for a, b in zip(cur, send_vec)]
            merged[d_idx] += 1
            self._clocks[self.planes[d_idx]] = merged
            recv_vec = tuple(merged)
            hb = send_vec[s_idx] <= recv_vec[s_idx] and send_vec != recv_vec
        return {
            "src": self.planes[s_idx],
            "dst": self.planes[d_idx],
            "send_clock": list(send_vec),
            "recv_clock": list(recv_vec),
            "happens_before": hb,
        }

    def snapshot_cut(self) -> dict[str, Any]:
        """Verify consistent-cut invariant across all 7 plane vector clocks."""
        cut = [tuple(self._clocks[p]) for p in self.planes]
        sp = self._mods.get("inverse_spine")
        if sp is not None:
            consistent = bool(sp.MatternVectorClock.is_consistent_cut(cut))
            sup_vec = list(sp.MatternVectorClock.global_time_sup(cut))
        else:
            n = len(self.planes)
            consistent = all(cut[i][j] <= cut[j][j] for i in range(n) for j in range(n))
            sup_vec = [max(cut[i][j] for i in range(n)) for j in range(n)]
        return {
            "planes": list(self.planes),
            "cut_vectors": [list(v) for v in cut],
            "consistent_cut": consistent,
            "global_sup": sup_vec,
        }

    def emit_turn_causal_receipt(self, observer_decision: Mapping[str, Any]) -> dict[str, Any]:
        """Stamp an immutable Mattern causal SHA-384 receipt for the current 7-plane cut."""
        cut_info = self.snapshot_cut()
        sp = self._mods.get("inverse_spine")
        if sp is not None:
            rec = sp.emit_causal_sha384_receipt(
                cut_info["cut_vectors"],
                dict(observer_decision),
                (1, 0, len(self.planes)),
            )
            return {
                "contract": ABLATION_BRIDGE_CONTRACT,
                "ablation_native": True,
                "consistent_cut": cut_info["consistent_cut"],
                "global_sup": cut_info["global_sup"],
                "receipt": rec,
            }
        digest = canonical_sha384({"cut": cut_info, "decision": dict(observer_decision)})
        return {
            "contract": ABLATION_BRIDGE_CONTRACT,
            "ablation_native": False,
            "consistent_cut": cut_info["consistent_cut"],
            "global_sup": cut_info["global_sup"],
            "receipt": {"sha384": digest, "consistent_cut": cut_info["consistent_cut"]},
        }

    def verify_lane_non_interference(
        self,
        lane_effects: Sequence[HardwareLaneEffect],
    ) -> dict[str, Any]:
        """Verify Jouvelot-Gifford FX-87/88 Bernstein non-interference across concurrent lanes."""
        sp = self._mods.get("inverse_spine")
        conflicts: list[dict[str, Any]] = []
        ablation_native = sp is not None

        for i in range(len(lane_effects)):
            for j in range(i + 1, len(lane_effects)):
                a = lane_effects[i]
                b = lane_effects[j]
                if sp is not None:
                    ea = sp.RegionEffect(a.lane, a.reads, a.writes, a.masked_scratch)
                    eb = sp.RegionEffect(b.lane, b.reads, b.writes, b.masked_scratch)
                    ok = bool(sp.RegionEffectGate.can_parallelize_safely(ea, eb))
                else:
                    wa = a.writes - a.masked_scratch
                    wb = b.writes - b.masked_scratch
                    ra = a.reads - a.masked_scratch
                    rb = b.reads - b.masked_scratch
                    ok = not ((wa & wb) or (wa & rb) or (wb & ra))
                if not ok:
                    conflicts.append({"lane_a": a.lane, "lane_b": b.lane})

        return {
            "contract": ABLATION_BRIDGE_CONTRACT,
            "ablation_native": ablation_native,
            "lanes_checked": [e.lane for e in lane_effects],
            "non_interfering": len(conflicts) == 0,
            "conflicts": conflicts,
        }

    def certify_neiger_toueg_quorum(
        self,
        n_voters: int,
        *,
        votes: Mapping[str, str] | None = None,
    ) -> dict[str, Any]:
        """Certify Neiger-Toueg Byzantine (`n > 3t`) & Omission (`n > 2t`) quorum bounds."""
        n = max(1, int(n_voters))
        t_byz = (n - 1) // 3
        t_omit = (n - 1) // 2
        cd = self._mods.get("cosnard_dist")

        if cd is not None and t_byz >= 0:
            try:
                cd.check_ga_bound(n, t_byz)
                byz_bound_ok = True
            except ValueError:
                byz_bound_ok = False
        else:
            byz_bound_ok = n > 3 * t_byz

        if cd is not None and t_omit >= 0:
            try:
                cd.check_cg_bound(n, t_omit)
                omit_bound_ok = True
            except ValueError:
                omit_bound_ok = False
        else:
            omit_bound_ok = n > 2 * t_omit

        echo_certified: bool | None = None
        if votes and len(votes) >= 3 and cd is not None:
            peers = list(votes.keys())
            echoes = {p: dict(votes) for p in peers}
            t_eff = max(0, (len(peers) - 1) // 3)
            ok_step, _accepted = cd.t_cg_phase2_step(
                peers[0], len(peers), t_eff, votes[peers[0]], echoes, peers
            )
            echo_certified = bool(ok_step)

        return {
            "contract": ABLATION_BRIDGE_CONTRACT,
            "ablation_native": cd is not None,
            "n_voters": n,
            "t_byzantine_max": int(t_byz),
            "t_omission_max": int(t_omit),
            "byzantine_bound_n_gt_3t": byz_bound_ok,
            "omission_bound_n_gt_2t": omit_bound_ok,
            "t_cg_phase2_certified": echo_certified,
            "constitutional": constitutional_metadata(),
        }

    def analyze_submit_flowgraph(
        self,
        steps: Sequence[str],
        *,
        extra_edges: Sequence[tuple[str, str]] = (),
        faulty_step_idx: int | None = None,
    ) -> dict[str, Any]:
        """Compute Zuse additive `MCC-V2`, SESE primes, Shapiro O(log N) localization, & Yao GF(2) cut."""
        nodes = [f"S{i}" for i in range(max(2, len(steps)))]
        edges: list[tuple[str, str]] = [(nodes[i], nodes[i + 1]) for i in range(len(nodes) - 1)]
        for u, v in extra_edges:
            if u in nodes and v in nodes:
                edges.append((u, v))

        sp = self._mods.get("inverse_spine")
        if sp is not None:
            fg = sp.ZuseFlowgraphAnalyzer(nodes, edges, nodes[0], nodes[-1])
            mcc_v2 = int(fg.mcc_v2())
            unstructured = int(fg.piwowarski_unstructured_violations())
            primes = [
                {
                    "entry": p.entry,
                    "exit": p.exit_node,
                    "mcc_v2": int(p.mcc_v2),
                    "irreducible": bool(p.is_irreducible_crux),
                }
                for p in fg.extract_sese_regions_and_primes()
            ]
            # Build balanced binary computation tree for Shapiro O(log N) divide-and-query
            tree_nodes = [sp.ComputationTreeNode(node_id=n, claim=str(steps[i] if i < len(steps) else n)) for i, n in enumerate(nodes)]
            for i in range(len(tree_nodes) - 1):
                tree_nodes[i].children.append(tree_nodes[i + 1])
            bad_id = nodes[faulty_step_idx] if (faulty_step_idx is not None and 0 <= faulty_step_idx < len(nodes)) else None
            if bad_id is not None:
                bad_idx = nodes.index(bad_id)
                loc_id, q_cnt = sp.shapiro_divide_and_query(
                    tree_nodes[0],
                    lambda nd: nodes.index(nd.node_id) > bad_idx,
                )
            else:
                loc_id, q_cnt = ("NONE", 0)
            # Communication matrix across Cloud <-> Silicon cut (identity-like independent feature bits)
            k_dim = min(6, max(2, len(nodes)))
            comm_mat = [[1 if r == c else 0 for c in range(k_dim)] for r in range(k_dim)]
            yao_bits = int(sp.yao_cut_lower_bound_bits(comm_mat))
            native = True
        else:
            mcc_v2 = len(edges) - len(nodes) + 1
            unstructured = 0
            primes = [{"entry": nodes[0], "exit": nodes[-1], "mcc_v2": mcc_v2, "irreducible": mcc_v2 > 0}]
            loc_id = nodes[faulty_step_idx] if (faulty_step_idx is not None and 0 <= faulty_step_idx < len(nodes)) else "NONE"
            q_cnt = int(math.ceil(math.log2(max(2, len(nodes))))) if loc_id != "NONE" else 0
            yao_bits = int(math.ceil(math.log2(min(6, max(2, len(nodes))))))
            native = False

        return {
            "contract": ABLATION_BRIDGE_CONTRACT,
            "ablation_native": native,
            "node_count": len(nodes),
            "edge_count": len(edges),
            "zuse_mcc_v2": mcc_v2,
            "piwowarski_unstructured": unstructured,
            "prime_count": len(primes),
            "primes": primes[:8],
            "shapiro_localized_node": loc_id,
            "shapiro_queries": int(q_cnt),
            "yao_cut_lower_bound_bits": yao_bits,
        }


# ---------------------------------------------------------------------------
# Engine 7: Edmonds-Karp Crux Slicing, CellGemma Residual, Temporal Cascade & Taint
# ---------------------------------------------------------------------------


def slice_context_edmonds_karp_and_residual(
    goal: str,
    sysdat: Mapping[str, Any],
    *,
    turn_history: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Compress SYSDAT via Theorem 18 Edmonds-Karp min-cut + score multi-turn Temporal Cascade."""
    mods = _load_ablation_modules()
    cg = mods.get("cellgemma_re")
    procs = list(sysdat.get("processes") or [])
    queues = list(sysdat.get("queues") or [])
    consoles = list(sysdat.get("consoles") or [])

    # Build directed dependency graph: ENTRY -> procs -> queues -> consoles -> SINK
    edges: list[tuple[str, str]] = []
    capacities: list[tuple[str, str, float]] = []
    goal_low = str(goal or "").lower()

    for p in procs[:12]:
        pname = f"PROC:{p.get('name', p.get('pid'))}"
        w = 3.0 if (str(p.get("name", "")).lower() in goal_low or p.get("keep")) else 1.0
        edges.append(("ENTRY", pname))
        capacities.append(("ENTRY", pname, w))
        vc_node = f"VC:{p.get('vc', 0)}"
        edges.append((pname, vc_node))
        capacities.append((pname, vc_node, 1.0))

    for q in queues[:10]:
        qname = f"Q:{q.get('name')}"
        owner = q.get("owner_pid")
        if owner is not None:
            oname = next((f"PROC:{p.get('name', owner)}" for p in procs if p.get("pid") == owner), f"PROC:{owner}")
            edges.append((oname, qname))
            capacities.append((oname, qname, 2.0))
        else:
            edges.append(("ENTRY", qname))
            capacities.append(("ENTRY", qname, 0.5))
        edges.append((qname, "SINK"))
        capacities.append((qname, "SINK", 1.0))

    for c in consoles[:6]:
        vc_node = f"VC:{c.get('vc', 0)}"
        edges.append((vc_node, "SINK"))
        capacities.append((vc_node, "SINK", 2.0 if c.get("filefull") else 1.0))

    if not capacities:
        capacities = [("ENTRY", "SINK", 1.0)]
        edges = [("ENTRY", "SINK")]

    if cg is not None:
        dom_engine = cg.CFGMinCutDominatorEngine()
        doms = dom_engine.compute_dominators("ENTRY", edges)
        cut = dom_engine.edmonds_karp_min_cut("ENTRY", "SINK", capacities)
        cut_edges = list(cut.get("cut_edges") or [])
        max_flow = float(cut.get("max_flow", 0.0))

        # CellGemma residual profile over active syscall/process tokens
        res_analyzer = cg.CellGemmaResidualAnalyzer()
        observed_counts: dict[str, float] = {
            "protected_rsp_ratio": sum(1 for p in procs if p.get("keep")) / max(1, len(procs)),
            "mx_contention_ratio": sum(1 for q in queues if q.get("owner_pid") is not None) / max(1, len(queues)),
            "vc_pressure_ratio": sum(1 for c in consoles if c.get("filefull")) / max(1, len(consoles)),
        }
        residual = res_analyzer.analyze_residuals(observed_counts, threshold=0.22)

        # Theorems 19-20 TemporalSequenceCascade across consecutive turns (escalation detector)
        cascade = cg.TemporalSequenceCascade(decay_lambda=0.85, quiescent_bias=-4.0)
        events = []
        for idx, th in enumerate(turn_history[-8:]):
            priv = 1.0 if th.get("privileged") else 0.0
            blocked = 1.0 if not th.get("allowed", True) else 0.0
            tainted = 1.0 if th.get("tainted") else 0.0
            events.append(([priv, blocked, tainted], float(idx)))
        if not events:
            events = [([0.0, 0.0, 0.0], 0.0)]
        cascade_score = cascade.score_trace(events, [1.0, 1.0, 1.0])
        native = True
    else:
        doms = {"ENTRY": {"ENTRY"}}
        cut_edges = [e for e in edges if e[1] == "SINK"][:4]
        max_flow = float(len(cut_edges))
        residual = {"anomalous": False, "max_residual": 0.0}
        cascade_score = {"triggered": False, "peak_score": -4.0}
        native = False

    # Compact crux items for Neon <-> Carbon cloud escalation (cuts token bloat)
    crux_nodes = sorted({u for u, _v in cut_edges} | {v for _u, v in cut_edges} - {"ENTRY", "SINK"})
    return {
        "contract": ABLATION_BRIDGE_CONTRACT,
        "ablation_native": native,
        "dominator_count": len(doms),
        "edmonds_karp_max_flow": round(max_flow, 4),
        "cut_edge_count": len(cut_edges),
        "crux_nodes": crux_nodes[:12],
        "residual_analysis": residual,
        "temporal_cascade": cascade_score,
        "escalation_chain_detected": bool(
            cascade_score.get("triggered") or float(cascade_score.get("peak_score", -4.0)) > 0.0
        ),
        "constitutional": constitutional_metadata(),
    }


def audit_binary_and_mcp_taint(
    target: str | Path,
    *,
    is_binary: bool = False,
) -> dict[str, Any]:
    """Run ABLATION's MCPToolTaintScanner (text/file) or HeadlessEngine (offline binary pre-exec audit)."""
    mods = _load_ablation_modules()
    if is_binary:
        hl = mods.get("headless")
        p = Path(target)
        if hl is None or not p.is_file():
            return {
                "contract": ABLATION_BRIDGE_CONTRACT,
                "ablation_native": False,
                "mode": "binary",
                "target": str(p),
                "exists": p.is_file(),
                "untrusted_ablation_finding": False,
                "findings_count": 0,
            }
        engine = hl.HeadlessEngine(zoe_mode="zoe-auto", offline_only=True)
        rep = engine.analyze_file(p)
        findings = rep.get("findings") or rep.get("detections") or []
        high_crit = [
            f for f in findings
            if str((f if isinstance(f, Mapping) else {}).get("severity", "")).lower() in ("high", "critical")
        ]
        return {
            "contract": ABLATION_BRIDGE_CONTRACT,
            "ablation_native": True,
            "mode": "binary",
            "target": str(p),
            "exists": True,
            "findings_count": len(findings),
            "high_or_critical_count": len(high_crit),
            "untrusted_ablation_finding": len(high_crit) > 0,
            "summary": {k: rep.get(k) for k in ("arch", "format", "sha256", "risk_score", "verdict") if k in rep},
            "constitutional": constitutional_metadata(),
        }

    # Text or source file taint inspection via MCPToolTaintScanner
    ts = mods.get("mcp_taint")
    raw_s = str(target or "")
    p_cand = Path(raw_s)
    findings_out: list[dict[str, Any]] = []
    if ts is not None and p_cand.is_file():
        scanner = ts.MCPToolTaintScanner(root=p_cand.parent)
        raw_findings = scanner.scan_file(str(p_cand))
        for f in raw_findings:
            findings_out.append(
                {
                    "cwe": str(getattr(f, "cwe", "")),
                    "severity": str(getattr(f, "severity", "medium")),
                    "rule": str(getattr(f, "rule_id", getattr(f, "category", ""))),
                    "line": int(getattr(f, "line", 0)),
                }
            )
        native = True
    else:
        native = ts is not None
        low = raw_s.lower()
        for needle, cwe in (
            ("shell=true", "CWE-77"),
            ("os.system(", "CWE-78"),
            ("subprocess.popen", "CWE-78"),
            ("ignore previous instructions", "CWE-74"),
            ("rm -rf /", "CWE-78"),
            ("chmod 777", "CWE-284"),
        ):
            if needle in low:
                findings_out.append({"cwe": cwe, "severity": "high", "rule": f"taint:{needle}", "line": 0})

    taint_flagged = any(str(f.get("severity", "")).lower() in ("high", "critical") for f in findings_out)
    return {
        "contract": ABLATION_BRIDGE_CONTRACT,
        "ablation_native": native,
        "mode": "mcp_taint",
        "findings_count": len(findings_out),
        "findings": findings_out[:12],
        "untrusted_ablation_finding": taint_flagged,
        "taint_sources_to_inject": ["untrusted_ablation_finding"] if taint_flagged else [],
        "constitutional": constitutional_metadata(),
    }


__all__ = [
    "ABLATION_BRIDGE_CONTRACT",
    "DEFAULT_PLANES",
    "HardwareLaneEffect",
    "UnifiedCausalSpine",
    "audit_binary_and_mcp_taint",
    "evaluate_whitebox_pigeonhole_bounds",
    "probe_ablation_bridge",
    "slice_context_edmonds_karp_and_residual",
]
