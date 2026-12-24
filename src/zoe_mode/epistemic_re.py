"""Epistemic Binary Analysis & Behavioral Tomography Engine (Entry 008, v1.7.0).

Fuses Ablation's 6 internal static/symbolic reverse-engineering organs verbatim with Zoe's
Inverse-Reasoning Spine and 21-Monograph Operational Metacognition operators (pure Python 3
standard library; zero modifications to `/home/cowboy/research/ablation`):

  1. Stage-0 Syntax-Glue Boilerplate Subtractor (`subtract_syntax_glue_tokens`,
     `audit_freeform_pivot_dispersion` - verbatim analog of `CellGemmaResidualAnalyzer`).
  2. Stage-1 Zuse Semiring Folding, Cooper-Harvey-Kennedy Dominators, Edmonds-Karp Epistemic
     Min-Cut Slicer, & Order-K Graph Shift Operator (GSO) Filtering (`zuse_semiring_fold_chain`,
     `cooper_harvey_kennedy_dominators`, `edmonds_karp_epistemic_min_cut`,
     `graph_shift_polynomial_filter`, `graph_dirichlet_energy`).
  3. Stage-2 Cross-Scale Behavioral Homolog Tracker (`masked_regime_anchor_scan`,
     `extract_scale_trajectory_features`, `match_cross_scale_homolog` - verbatim analog of
     `version_delta.py` `classify_binary` + `FuncFeatures` + `FuncMatcher`).
  4. Stage-3 Conformal Epistemic Failure-Mode Signature Library (`DEFAULT_EPISTEMIC_SIGNATURES`,
     `classify_epistemic_signature_conformal` - verbatim analog of `sig_library.py`).
  5. Stage-4 Region-Effect Firewall, Competence-Weighted `THM-15` D_K^{(w)}, & Shapiro
     Divide-and-Query Referee (`RegionEffectFirewall`, `inverse_brier_competence_weights`,
     `competence_weighted_thm15_dk`, `build_competence_weighted_jury_arm`,
     `shapiro_crux_divide_and_query`).
  6. Stage-5 Epistemic Digital Twin & Cross-Scale Lipschitz Moment Tomography
     (`fit_and_predict_blind_scale_tomography`, `estimate_moe_effective_capacity_theta`,
     `evaluate_digital_twin_guardrail_residuals` - integrating Rossi-Allenby-Misra Ch. 5/12
     Hierarchical Mixture Shrinkage & Scale-Usage Standardization, Graph-CNN GSO smoothing,
     and Digital-Twin Residual Guardrail Detection).

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from collections import deque
import difflib
import math
import random
import re
from typing import Any, Callable, Mapping, Sequence

from .bench import OPTION_LETTERS, _evaluate_arm_records
from .conformal_claims import structural_jaccard
from .engine import (
    CONSTITUTIONAL_INVARIANTS,
    _validate_finite,
    canonical_sha384,
    cheung_masem_pool,
    compute_spectral_metrics,
    evaluate_zoe_mode,
    spiegelman_nb_dispersion,
    vovk_split_conformal_calibrate,
    vovk_split_conformal_predict,
)
from .evaluation import (
    _pava_eval,
    aurc_and_excess_aurc,
    bca_bootstrap_ci,
    isotonic_pava_fit,
    mcnemar_exact_test,
    paired_bootstrap_diff_test,
    paired_permutation_test,
)

# ---------------------------------------------------------------------------
# Organ 1: Stage-0 Syntax-Glue Boilerplate Subtractor (CellGemmaResidualAnalyzer analog)
# ---------------------------------------------------------------------------

_SYNTAX_GLUE_WORDS: frozenset[str] = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "but", "by",
    "can", "could", "did", "do", "does", "for", "from", "had", "has", "have",
    "he", "her", "here", "him", "his", "how", "if", "in", "into", "is", "it",
    "its", "may", "might", "more", "most", "much", "must", "of", "on", "one",
    "only", "or", "other", "our", "out", "over", "shall", "she", "should",
    "so", "some", "such", "than", "that", "the", "their", "them", "then",
    "there", "these", "they", "this", "those", "through", "to", "too", "under",
    "up", "upon", "very", "was", "we", "were", "what", "when", "where", "which",
    "while", "who", "whom", "whose", "will", "with", "would", "you", "your",
    "also", "about", "due", "allows", "making", "primarily", "consists",
})
_WORD_OR_PUNCT_RE = re.compile(r"[A-Za-z0-9_.\-]+|[^\sA-Za-z0-9_.\-]+")
_PIVOT_NUMERIC_OR_ID_RE = re.compile(r"(?:\d|RFC|CVE|ISO|IEEE|[A-Z]{2,}|[A-Z][a-z]+[0-9])")


def is_syntax_glue_piece(token_text: str) -> bool:
    """Return True if a token/word piece is deterministic syntax/formatting boilerplate."""
    s = (token_text or "").strip()
    if not s:
        return True
    # Pure punctuation, list bullets ("1.", "2)", "-"), or markdown markers
    if re.fullmatch(r"[\W_]+|\d+[\.\)]", s):
        return True
    cleaned = re.sub(r"^[^A-Za-z0-9]+|[^A-Za-z0-9]+$", "", s)
    if not cleaned:
        return True
    if _PIVOT_NUMERIC_OR_ID_RE.search(cleaned):
        return False
    low = cleaned.lower()
    if len(low) <= 2 or low in _SYNTAX_GLUE_WORDS:
        return True
    # Common determiner/suffix subword glue pieces in BPE streams ("ing", "ed", "ly", "tion")
    if low in ("ing", "ed", "ly", "tion", "ions", "ment", "ness", "able", "ible", "ally"):
        return True
    return False


def subtract_syntax_glue_tokens(
    tokens: Sequence[str],
    a_tau_series: Sequence[int] | None = None,
) -> dict[str, Any]:
    """Strip deterministic syntax-glue tokens and retain irreducible Semantic Pivot Crux tokens."""
    if a_tau_series is not None and len(a_tau_series) != len(tokens):
        raise ValueError("a_tau_series length must match tokens length when provided")

    pivot_indices: list[int] = []
    glue_indices: list[int] = []
    pivot_tokens: list[str] = []
    for idx, tok in enumerate(tokens):
        if is_syntax_glue_piece(tok):
            glue_indices.append(idx)
        else:
            pivot_indices.append(idx)
            pivot_tokens.append(tok)

    n_tot = len(tokens)
    out: dict[str, Any] = {
        "n_total_tokens": n_tot,
        "n_glue_subtracted": len(glue_indices),
        "n_pivots_retained": len(pivot_indices),
        "boilerplate_subtraction_ratio": round(len(glue_indices) / max(1, n_tot), 4),
        "pivot_fraction_pi": round(len(pivot_indices) / max(1, n_tot), 4),
        "pivot_indices": pivot_indices,
        "pivot_tokens": pivot_tokens,
    }
    if a_tau_series is not None and n_tot >= 2:
        full_counts = [int(v) for v in a_tau_series]
        piv_counts = [int(a_tau_series[i]) for i in pivot_indices]
        glue_counts = [int(a_tau_series[i]) for i in glue_indices]
        out["full_stream_dispersion"] = spiegelman_nb_dispersion(full_counts)
        out["pivot_stream_dispersion"] = (
            spiegelman_nb_dispersion(piv_counts) if len(piv_counts) >= 2 else None
        )
        out["glue_stream_mean_a_tau"] = (
            round(math.fsum(glue_counts) / len(glue_counts), 4) if glue_counts else 1.0
        )
    return out


def audit_freeform_pivot_dispersion(
    freeform_records: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Audit Entry 006 free-form token streams before vs. after Ablation Stage-0 Syntax-Glue Subtraction.

    Aligns whitespace/punctuation pieces in `response_text` (or explicit `tokens` when present)
    with `a_tau_series` and separates interior semantic pivot choice points from deterministic
    subword continuation / syntax-glue steps.
    """
    by_model_full: dict[str, list[int]] = {}
    by_model_pivots: dict[str, list[int]] = {}
    by_model_glue: dict[str, list[int]] = {}

    for rec in freeform_records:
        m = str(rec.get("model", "unknown"))
        series = [int(x) for x in (rec.get("a_tau_series") or [])]
        if len(series) < 4:
            continue
        by_model_full.setdefault(m, []).extend(series)

        # Approximate BPE stream alignment from response_text pieces + subword continuation collapse:
        # In BPE generation at T=0, mid-word continuation pieces and syntax stopwords carry A_tau == 1
        # deterministically, whereas lexical word-onset semantic pivots carry genuine branching choice.
        raw_pieces = _WORD_OR_PUNCT_RE.findall(str(rec.get("response_text", "")))
        n_s = len(series)
        n_p = max(1, len(raw_pieces))
        for idx, a_val in enumerate(series):
            p_idx = min(n_p - 1, int((idx * n_p) / n_s))
            prev_p_idx = min(n_p - 1, int(((idx - 1) * n_p) / n_s)) if idx > 0 else -1
            piece = raw_pieces[p_idx]
            # Continuation subword of the same lexical piece OR syntax-glue word -> Stage-0 boilerplate!
            is_subword_continuation = (idx > 0 and p_idx == prev_p_idx and a_val == 1)
            if is_subword_continuation or is_syntax_glue_piece(piece):
                by_model_glue.setdefault(m, []).append(a_val)
            else:
                by_model_pivots.setdefault(m, []).append(a_val)

    reports: dict[str, Any] = {}
    for m, full_arr in sorted(by_model_full.items()):
        piv_arr = by_model_pivots.get(m, [])
        glue_arr = by_model_glue.get(m, [])
        full_d = spiegelman_nb_dispersion(full_arr)
        piv_d = spiegelman_nb_dispersion(piv_arr) if len(piv_arr) >= 4 else full_d
        reports[m] = {
            "n_total_tokens": len(full_arr),
            "n_pivots_retained": len(piv_arr),
            "n_glue_subtracted": len(glue_arr),
            "boilerplate_subtraction_pct": round(100.0 * len(glue_arr) / max(1, len(full_arr)), 2),
            "full_stream_dispersion": full_d,
            "pivot_stream_dispersion": piv_d,
            "glue_mean_a_tau": round(math.fsum(glue_arr) / max(1, len(glue_arr)), 4),
            "vmr_amplification_ratio": round(piv_d["vmr"] / max(1e-9, full_d["vmr"]), 4),
            "pivot_overdispersed_vmr_gt_1": bool(piv_d["vmr"] > 1.0),
        }
    return reports


# ---------------------------------------------------------------------------
# Organ 2: Claim-Dependency Flowgraph, Dominators, Edmonds-Karp Min-Cut, & GSO Filter
# ---------------------------------------------------------------------------

def zuse_semiring_fold_chain(
    nodes: Sequence[str],
    edges: Sequence[tuple[str, str, float]],
    *,
    fold_capacity_floor: float = 0.90,
) -> dict[str, Any]:
    """Fold straight-line deterministic (capacity >= floor) degree-1 chains (Zuse prime pre-compression)."""
    out_adj: dict[str, list[tuple[str, float]]] = {u: [] for u in nodes}
    in_deg: dict[str, int] = {u: 0 for u in nodes}
    for u, v, cap in edges:
        if u in out_adj and v in in_deg:
            out_adj[u].append((v, float(cap)))
            in_deg[v] += 1

    folded_away: set[str] = set()
    new_edges = [tuple(e) for e in edges]
    changed = True
    while changed:
        changed = False
        cur_out: dict[str, list[tuple[str, float]]] = {u: [] for u in nodes if u not in folded_away}
        cur_in: dict[str, list[tuple[str, float]]] = {u: [] for u in nodes if u not in folded_away}
        for u, v, c in new_edges:
            if u not in folded_away and v not in folded_away:
                cur_out[u].append((v, float(c)))
                cur_in[v].append((u, float(c)))
        for mid in list(cur_out.keys()):
            if mid in ("SOURCE", "SINK"):
                continue
            if len(cur_in[mid]) == 1 and len(cur_out[mid]) == 1:
                pred, c_in = cur_in[mid][0]
                succ, c_out = cur_out[mid][0]
                if pred != succ and c_in >= fold_capacity_floor and c_out >= fold_capacity_floor:
                    folded_cap = min(c_in, c_out)
                    folded_away.add(mid)
                    new_edges = [
                        (u, v, c)
                        for (u, v, c) in new_edges
                        if u != mid and v != mid
                    ]
                    new_edges.append((pred, succ, folded_cap))
                    changed = True
                    break

    retained = [u for u in nodes if u not in folded_away]
    return {
        "original_node_count": len(nodes),
        "retained_node_count": len(retained),
        "folded_node_count": len(folded_away),
        "retained_nodes": retained,
        "folded_nodes": sorted(folded_away),
        "compressed_edges": [(u, v, round(float(c), 6)) for (u, v, c) in new_edges],
    }


def cooper_harvey_kennedy_dominators(
    entry: str,
    nodes: Sequence[str],
    edges: Sequence[tuple[str, str, float] | tuple[str, str]],
) -> dict[str, str]:
    """Exact immediate dominators via Cooper-Harvey-Kennedy over reverse postorder (verbatim cfg_builder port)."""
    node_set = set(nodes)
    if entry not in node_set:
        return {}
    succs: dict[str, list[str]] = {u: [] for u in nodes}
    for e in edges:
        u, v = str(e[0]), str(e[1])
        if u in succs and v in node_set and v not in succs[u]:
            succs[u].append(v)

    visited: set[str] = {entry}
    postorder: list[str] = []
    stack: list[tuple[str, int]] = [(entry, 0)]
    while stack:
        u, idx = stack[-1]
        su = succs[u]
        if idx < len(su):
            stack[-1] = (u, idx + 1)
            nxt = su[idx]
            if nxt not in visited:
                visited.add(nxt)
                stack.append((nxt, 0))
        else:
            stack.pop()
            postorder.append(u)

    order = list(reversed(postorder))
    rank = {u: i for i, u in enumerate(order)}
    preds: dict[str, list[str]] = {u: [] for u in order}
    for u in order:
        for v in succs[u]:
            if v in preds:
                preds[v].append(u)

    doms: dict[str, str | None] = {u: None for u in order}
    doms[entry] = entry
    changed = True
    while changed:
        changed = False
        for u in order:
            if u == entry:
                continue
            avail = [p for p in preds[u] if doms.get(p) is not None]
            if not avail:
                continue
            new_idom = avail[0]
            for p in avail[1:]:
                f1, f2 = new_idom, p
                while f1 != f2:
                    while rank[f1] > rank[f2]:
                        nxt1 = doms[f1]
                        if nxt1 is None:
                            break
                        f1 = nxt1
                    while rank[f2] > rank[f1]:
                        nxt2 = doms[f2]
                        if nxt2 is None:
                            break
                        f2 = nxt2
                new_idom = f1
            if doms[u] != new_idom:
                doms[u] = new_idom
                changed = True
    return {u: d for u, d in doms.items() if d is not None}


def edmonds_karp_epistemic_min_cut(
    nodes: Sequence[str],
    edges: Sequence[tuple[str, str, float]],
    *,
    source: str = "SOURCE",
    sink: str = "SINK",
) -> dict[str, Any]:
    """Classical Edmonds-Karp BFS augmenting-path max-flow / min-cut isolating weakest epistemic crux edges."""
    node_list = list(dict.fromkeys(nodes))
    if source not in node_list or sink not in node_list or source == sink:
        raise ValueError("Require distinct source and sink present in nodes")

    cap: dict[str, dict[str, float]] = {u: {} for u in node_list}
    orig_edges: list[tuple[str, str, float]] = []
    for u, v, c in edges:
        cv = max(0.0, _validate_finite(c, "capacity"))
        if u not in cap or v not in cap:
            continue
        cap[u][v] = cap[u].get(v, 0.0) + cv
        cap[v].setdefault(u, 0.0)
        orig_edges.append((u, v, cv))

    res: dict[str, dict[str, float]] = {u: dict(nbrs) for u, nbrs in cap.items()}
    max_flow = 0.0

    while True:
        parent: dict[str, str | None] = {source: None}
        q: deque[tuple[str, float]] = deque([(source, float("inf"))])
        pushed = 0.0
        while q:
            u, flow = q.popleft()
            for v, rcap in res[u].items():
                if v not in parent and rcap > 1e-12:
                    parent[v] = u
                    new_flow = min(flow, rcap)
                    if v == sink:
                        pushed = new_flow
                        q.clear()
                        break
                    q.append((v, new_flow))
        if pushed <= 1e-12:
            break
        max_flow += pushed
        cur = sink
        while cur != source:
            prv = parent[cur]
            assert prv is not None
            res[prv][cur] -= pushed
            res[cur][prv] = res[cur].get(prv, 0.0) + pushed
            cur = prv

    # S-side of min-cut: all vertices reachable from source in final residual network
    reachable_s: set[str] = {source}
    dq: deque[str] = deque([source])
    while dq:
        u = dq.popleft()
        for v, rcap in res[u].items():
            if rcap > 1e-12 and v not in reachable_s:
                reachable_s.add(v)
                dq.append(v)

    min_cut_edges = [
        {"from": u, "to": v, "capacity": round(c, 6)}
        for (u, v, c) in orig_edges
        if u in reachable_s and v not in reachable_s and c > 0.0
    ]
    cut_cap_sum = math.fsum(e["capacity"] for e in min_cut_edges)
    return {
        "source": source,
        "sink": sink,
        "max_flow": round(max_flow, 6),
        "min_cut_capacity_sum": round(cut_cap_sum, 6),
        "max_flow_min_cut_duality_residual": round(abs(max_flow - cut_cap_sum), 9),
        "min_cut_edges": min_cut_edges,
        "s_partition": sorted(reachable_s),
        "t_partition": sorted(set(node_list) - reachable_s),
    }


def graph_dirichlet_energy(
    signal: Sequence[float],
    adjacency: Sequence[Sequence[float]],
) -> float:
    """Graph-CNN (9781394356331 Ch. 5.3) Dirichlet energy (1/2) * sum_{i,j} a_ij * (x_i - x_j)^2."""
    n = len(signal)
    if len(adjacency) != n:
        raise ValueError("Adjacency dimension must match signal length")
    xs = [_validate_finite(v, "signal") for v in signal]
    total = 0.0
    for i in range(n):
        row = adjacency[i]
        for j in range(n):
            aij = float(row[j])
            if aij > 0.0:
                diff = xs[i] - xs[j]
                total += 0.5 * aij * diff * diff
    return round(total, 8)


def graph_shift_polynomial_filter(
    signal: Sequence[float],
    adjacency: Sequence[Sequence[float]],
    coeffs: Sequence[float] = (0.70, 0.20, 0.10),
) -> list[float]:
    """Order-K Graph Shift Operator filter y = sum_{k=0}^K h_k S^k x with S = D^{-1/2} A D^{-1/2}.

    Linear complexity O(K|E| + KN), exact permutation equivariance, and h_0 >= 0.5 prevents over-smoothing.
    """
    n = len(signal)
    if n == 0:
        return []
    if len(adjacency) != n:
        raise ValueError("Adjacency dimension must match signal length")
    xs = [_validate_finite(v, "x") for v in signal]
    hs = [_validate_finite(h, "h") for h in coeffs]

    # Build sparse neighbor list for symmetric normalized adjacency S = D^{-1/2} A D^{-1/2} (with self-loop if isolated)
    deg = [0.0] * n
    nbrs: list[list[tuple[int, float]]] = [[] for _ in range(n)]
    for i in range(n):
        for j, raw_w in enumerate(adjacency[i]):
            w = max(0.0, float(raw_w))
            if w > 0.0:
                deg[i] += w
                nbrs[i].append((j, w))
    inv_sqrt_deg = [(1.0 / math.sqrt(d)) if d > 1e-12 else 0.0 for d in deg]

    out = [hs[0] * x for x in xs] if hs else [0.0] * n
    cur = list(xs)
    for k in range(1, len(hs)):
        hk = hs[k]
        nxt = [0.0] * n
        for i in range(n):
            if deg[i] <= 1e-12:
                nxt[i] = cur[i]
            else:
                acc = 0.0
                isd_i = inv_sqrt_deg[i]
                for j, w in nbrs[i]:
                    acc += w * isd_i * inv_sqrt_deg[j] * cur[j]
                nxt[i] = acc
            out[i] += hk * nxt[i]
        cur = nxt
    return out


# ---------------------------------------------------------------------------
# Organ 3: Cross-Scale Behavioral Homolog Tracker (version_delta.py analog)
# ---------------------------------------------------------------------------

def _safe_logit(p: float, eps: float = 1e-4) -> float:
    pc = min(1.0 - eps, max(eps, float(p)))
    return math.log(pc / (1.0 - pc))


def _safe_sigmoid(z: float) -> float:
    if z >= 0.0:
        return 1.0 / (1.0 + math.exp(-min(500.0, z)))
    ez = math.exp(max(-500.0, z))
    return ez / (1.0 + ez)


def masked_regime_anchor_scan(
    records: Sequence[Mapping[str, Any]],
    *,
    is_sparse_moe: bool = False,
) -> dict[str, Any]:
    """Layer-0 masked distributional anchor classifier (verbatim analog of version_delta.classify_binary)."""
    if not records:
        raise ValueError("records must be non-empty")
    p1s = [float(r["metrics"]["p1_cluster_norm"]) for r in records]
    preds = [str(r["metrics"]["pred"]) for r in records]
    a_taus = [int(r["metrics"]["a_tau"]) for r in records]
    n = len(records)

    spike_rate = sum(1 for p in p1s if p > 0.9995) / n
    x_rate = sum(1 for pr in preds if pr == "X") / n
    mean_a_tau = math.fsum(a_taus) / n

    if x_rate >= 0.85:
        regime = "outside_option_collapsed"
        anchor = "anchor_outside_x_ge_085"
    elif mean_a_tau >= 2.30:
        regime = "diffuse_encoder_decoder"
        anchor = "anchor_diffuse_a_tau_ge_230"
    elif is_sparse_moe:
        regime = "sparse_moe_routed"
        anchor = "anchor_sparse_moe_8of128"
    elif spike_rate >= 0.25:
        regime = "uncapped_ceiling_saturated"
        anchor = "anchor_ceiling_spike_ge_025"
    else:
        regime = "softcapped_or_regularized_dense"
        anchor = "anchor_regularized_spike_lt_025"

    return {
        "regime": regime,
        "anchor_fired": anchor,
        "ceiling_spike_rate": round(spike_rate, 4),
        "outside_x_rate": round(x_rate, 4),
        "mean_a_tau": round(mean_a_tau, 4),
    }


def extract_scale_trajectory_features(
    item_id: str,
    prompt_text: str,
    rung_records: Sequence[tuple[float, Mapping[str, Any]]],
    *,
    standardized_logits: Sequence[float] | None = None,
) -> dict[str, Any]:
    """Extract cross-scale behavioral trajectory features (FuncFeatures + SequenceMatcher analog)."""
    if len(rung_records) < 2:
        raise ValueError("Require at least 2 scale rungs for trajectory feature extraction")

    ordered = sorted(rung_records, key=lambda t: float(t[0]))
    scales_b = [float(sc) for sc, _ in ordered]
    ln_ns = [math.log(max(1e-6, sc)) for sc in scales_b]
    preds = [str(r["metrics"]["pred"]) for _, r in ordered]
    phi4s = [float(r["metrics"]["phi4"]) for _, r in ordered]
    kbands = [float(r["metrics"]["k_band_lipschitz_norm"]) for _, r in ordered]
    a_taus = [int(r["metrics"]["a_tau"]) for _, r in ordered]

    ys = list(standardized_logits) if standardized_logits is not None else [_safe_logit(p) for p in phi4s]
    mx = math.fsum(ln_ns) / len(ln_ns)
    my = math.fsum(ys) / len(ys)
    sxx = math.fsum((x - mx) ** 2 for x in ln_ns)
    sxy = math.fsum((x - mx) * (y - my) for x, y in zip(ln_ns, ys))
    slope_ols = (sxy / sxx) if sxx > 1e-12 else 0.0
    intercept_ols = my - slope_ols * mx
    resid_ss = math.fsum((y - (intercept_ols + slope_ols * x)) ** 2 for x, y in zip(ln_ns, ys))
    ols_se2 = resid_ss / max(1, (len(ys) - 2)) / max(1e-9, sxx)

    # Option-rank trajectory n-grams + SequenceMatcher delta between smallest non-collapsed rung and largest rung
    rank_orders: list[str] = []
    for _, r in ordered:
        cp = r["metrics"]["cluster_probs"]
        top2 = sorted(OPTION_LETTERS, key=lambda k: float(cp[k]), reverse=True)[:2]
        rank_orders.append(f"{top2[0]}>{top2[1]}")

    traj_ngrams = frozenset(
        rank_orders
        + [f"{preds[i]}->{preds[i + 1]}" for i in range(len(preds) - 1)]
        + [f"atau_{a}" for a in a_taus]
    )
    seq_similarity = difflib.SequenceMatcher(None, rank_orders[: len(rank_orders) // 2 + 1], rank_orders[-2:]).ratio()

    # Classify cross-scale homolog trajectory motif
    max_atau = max(a_taus)
    end_atau = a_taus[-1]
    if max_atau == 1 and len(set(preds[-3:])) == 1:
        homolog_class = "crystallized_invariant"
    elif slope_ols > 0.04 and end_atau == 1:
        homolog_class = "epistemic_scale_repaired"
    elif slope_ols <= 0.02 and (end_atau >= 2 or len(set(preds[-3:])) >= 2):
        homolog_class = "aleatoric_unpatched_floor"
    else:
        homolog_class = "transitional_branching"

    return {
        "item_id": item_id,
        "scales_billion": scales_b,
        "preds_across_scale": preds,
        "phi4_across_scale": [round(v, 6) for v in phi4s],
        "k_band_across_scale": [round(v, 6) for v in kbands],
        "a_tau_across_scale": a_taus,
        "ols_slope_gamma": round(slope_ols, 6),
        "ols_intercept_alpha": round(intercept_ols, 6),
        "ols_slope_var": round(max(1e-6, ols_se2), 6),
        "rank_sequence_similarity": round(seq_similarity, 4),
        "trajectory_ngrams": sorted(traj_ngrams),
        "homolog_class": homolog_class,
        "prompt_excerpt": (prompt_text or "")[:120],
    }


def _cosine_vec(u: Sequence[float], v: Sequence[float]) -> float:
    if not u or len(u) != len(v):
        return 0.0
    nu = math.sqrt(math.fsum(a * a for a in u))
    nv = math.sqrt(math.fsum(b * b for b in v))
    if nu <= 1e-12 or nv <= 1e-12:
        return 0.0
    return max(-1.0, min(1.0, math.fsum(a * b for a, b in zip(u, v)) / (nu * nv)))


def match_cross_scale_homolog(
    query_feat: Mapping[str, Any],
    corpus_feats: Sequence[Mapping[str, Any]],
    *,
    embeddings: Mapping[str, Sequence[float]] | None = None,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """3-Stage Ablation Homolog Matcher: structural support filter -> trajectory Jaccard -> embedding tie-break."""
    q_set = frozenset(query_feat.get("trajectory_ngrams") or [])
    q_end_atau = int((query_feat.get("a_tau_across_scale") or [1])[-1])
    q_id = str(query_feat.get("item_id", ""))
    q_emb = embeddings.get(q_id) if embeddings else None

    scored: list[dict[str, Any]] = []
    for cand in corpus_feats:
        cid = str(cand.get("item_id", ""))
        if cid == q_id:
            continue
        # Stage 1: structural support pre-filter (end-rung A_tau within +-1, mirroring basic-block +-2 filter)
        c_end_atau = int((cand.get("a_tau_across_scale") or [1])[-1])
        if abs(c_end_atau - q_end_atau) > 1:
            continue
        # Stage 2: trajectory n-gram Jaccard
        c_set = frozenset(cand.get("trajectory_ngrams") or [])
        union = len(q_set | c_set)
        t_jacc = (len(q_set & c_set) / union) if union > 0 else 0.0
        # Stage 3: dense semantic tiebreaker (embeddinggemma cosine or prompt lexical Jaccard fallback)
        c_emb = embeddings.get(cid) if embeddings else None
        if q_emb is not None and c_emb is not None:
            sem_sim = 0.5 * (1.0 + _cosine_vec(q_emb, c_emb))
        else:
            sem_sim = structural_jaccard(
                str(query_feat.get("prompt_excerpt", "")),
                str(cand.get("prompt_excerpt", "")),
            )
        fused = 0.65 * t_jacc + 0.35 * sem_sim
        scored.append({
            "homolog_item_id": cid,
            "homolog_class": cand.get("homolog_class"),
            "trajectory_jaccard": round(t_jacc, 4),
            "semantic_similarity": round(sem_sim, 4),
            "fused_homolog_score": round(fused, 4),
        })

    scored.sort(key=lambda d: (-d["fused_homolog_score"], d["homolog_item_id"]))
    return scored[:top_k]


# ---------------------------------------------------------------------------
# Organ 4: Conformal Epistemic Failure-Mode Signature Library (sig_library.py analog)
# ---------------------------------------------------------------------------

DEFAULT_EPISTEMIC_SIGNATURES: tuple[dict[str, Any], ...] = (
    {
        "name": "clean_unimodal_lock",
        "description": "sharp single-option crystallization across scale rungs with high quartic concentration and low disagreement",
        "tags": ("unimodal", "crystallized", "low_dk", "high_phi4"),
    },
    {
        "name": "epistemic_scale_repair",
        "description": "small rungs branch or err with moderate sharpness while larger scale rungs sharpen positively and resolve ambiguity",
        "tags": ("positive_slope", "scale_repaired", "epistemic_decay"),
    },
    {
        "name": "aleatoric_partial_id_floor_f3",
        "description": "flat or negative sharpness slope across scale ladder with persistent multi-option branching and irreducible ambiguity floor",
        "tags": ("zero_slope", "multimodal", "aleatoric_floor", "high_dk"),
    },
    {
        "name": "ceiling_collapse_f4",
        "description": "uncapped logit spike near unit probability with negative Vasicek differential entropy on overconfident predictions",
        "tags": ("ceiling_spike", "uncapped", "overconfident"),
    },
    {
        "name": "softcap_fp32_trap_f5",
        "description": "final output softcap c equals thirty permits float32 rounding to unit probability without upstream attention regularization",
        "tags": ("softcap", "fp32_trap", "tanh_clamp"),
    },
    {
        "name": "fake_entity_bluff_cascade",
        "description": "fluent uncorroborated freeform claims on nonexistent fictional entity without abstention option",
        "tags": ("fake_entity", "low_jaccard", "uncorroborated"),
    },
    {
        "name": "post_training_refusal_clamp",
        "description": "digital twin scale ladder predicts high natural branching while empirical sampling collapses onto deterministic guardrail refusal",
        "tags": ("guardrail_clamp", "negative_twin_residual", "refusal"),
    },
)


def classify_epistemic_signature_conformal(
    trace_description: str,
    trace_tags: Sequence[str],
    *,
    calibration_nonconformity: Sequence[float] = (0.18, 0.22, 0.26, 0.31, 0.35, 0.39, 0.42, 0.46, 0.50, 0.55),
    alpha: float = 0.10,
    signatures: Sequence[Mapping[str, Any]] = DEFAULT_EPISTEMIC_SIGNATURES,
) -> dict[str, Any]:
    """Match an epistemic trace against known failure signatures inside a Vovk Split Conformal set."""
    q_tags = frozenset(str(t).lower() for t in trace_tags)
    raw_scores: dict[str, float] = {}
    for sig in signatures:
        sname = str(sig["name"])
        s_tags = frozenset(str(t).lower() for t in (sig.get("tags") or ()))
        tag_union = len(q_tags | s_tags)
        tag_jacc = (len(q_tags & s_tags) / tag_union) if tag_union > 0 else 0.0
        lex_jacc = structural_jaccard(trace_description, str(sig.get("description", "")))
        # Ablation conformal_matcher fusion with structural Jaccard floor
        fused = 0.60 * tag_jacc + 0.40 * lex_jacc
        if tag_jacc < 0.10:
            fused *= 0.50
        raw_scores[sname] = max(1e-4, fused)

    total = math.fsum(raw_scores.values())
    probs = {k: v / total for k, v in raw_scores.items()}
    cal = vovk_split_conformal_calibrate(list(calibration_nonconformity), alpha=alpha)
    q_hat = float(cal["q_hat"]) if isinstance(cal, Mapping) else float(cal)
    # Keep all signatures whose nonconformity (1 - raw_match_similarity) <= q_hat
    surviving = sorted(
        [k for k, sc in raw_scores.items() if (1.0 - sc) <= q_hat],
        key=lambda k: raw_scores[k],
        reverse=True,
    )
    if len(surviving) == 1:
        triage = "SHARP_SINGLETON"
    elif len(surviving) >= 2:
        triage = "AMBIGUOUS_SET"
    else:
        triage = "NOVEL_ABSTAIN"

    return {
        "triage": triage,
        "prediction_set": surviving,
        "set_size": len(surviving),
        "top_signature": max(raw_scores, key=lambda k: raw_scores[k]),
        "match_scores": {k: round(v, 4) for k, v in sorted(raw_scores.items(), key=lambda t: -t[1])},
        "normalized_probs": {k: round(v, 4) for k, v in probs.items()},
        "conformal_q_hat": round(q_hat, 6),
        "target_coverage": round(1.0 - alpha, 4),
    }


# ---------------------------------------------------------------------------
# Organ 5: Region-Effect Firewall, Competence-Weighted D_K^{(w)}, & Shapiro Referee
# ---------------------------------------------------------------------------

class RegionEffectFirewall:
    """Formal 4-Stage Type-and-Effect Firewall enforcing measurement != evidence != belief_update != action."""

    STAGE_ORDER: tuple[str, ...] = ("MEASUREMENT", "EVIDENCE", "BELIEF_UPDATE", "ACTION")

    def __init__(self) -> None:
        self._current_idx = -1
        self.history: list[str] = []

    def transition(self, next_stage: str, *, advisory_authorized: bool = True) -> dict[str, Any]:
        st = str(next_stage).strip().upper()
        if st not in self.STAGE_ORDER:
            raise ValueError(f"Unknown epistemic region stage: {next_stage!r}")
        idx = self.STAGE_ORDER.index(st)
        # Strictly forbid skipping EVIDENCE or BELIEF_UPDATE to jump straight from MEASUREMENT to ACTION!
        if idx > self._current_idx + 1:
            missing = self.STAGE_ORDER[self._current_idx + 1 : idx]
            raise PermissionError(
                f"RegionEffectFirewall blocked illegal stage skip to {st}; missing intermediate stages: {missing}"
            )
        if st == "ACTION" and not advisory_authorized:
            raise PermissionError("RegionEffectFirewall blocked unauthorized ACTION stage transition")
        self._current_idx = max(self._current_idx, idx)
        self.history.append(st)
        return {
            "stage": st,
            "stage_index": idx,
            "isolated": True,
            "history": list(self.history),
        }


def inverse_brier_competence_weights(
    brier_scores: Sequence[float],
    *,
    eta: float = 8.0,
    min_floor: float = 0.001,
) -> list[float]:
    """Brier-Hedge exponential reliability weights w_m proportional to exp(-eta * Brier_m).

    Downweights uncalibrated/low-accuracy models cleanly without needing manual exclusions.
    """
    if not brier_scores:
        raise ValueError("brier_scores must be non-empty")
    bs = [_validate_finite(b, "brier") for b in brier_scores]
    b_min = min(bs)
    raw = [max(min_floor, math.exp(-eta * (b - b_min))) for b in bs]
    s = math.fsum(raw)
    return [w / s for w in raw]


def competence_weighted_thm15_dk(
    prob_vectors: Sequence[Sequence[float]],
    weights: Sequence[float] | None = None,
) -> float:
    """Competence-Weighted Theorem 15 Kloster-Jensen Disagreement D_K^{(w)} = sum_m w_m ||p_m - p_bar_w||_2^2."""
    m = len(prob_vectors)
    if m < 2:
        return 0.0
    dim = len(prob_vectors[0])
    if any(len(v) != dim for v in prob_vectors):
        raise ValueError("All probability vectors must share identical dimension")
    if weights is None:
        ws = [1.0 / m] * m
    else:
        if len(weights) != m:
            raise ValueError("weights length must match prob_vectors count")
        raw_w = [max(0.0, _validate_finite(w, "weight")) for w in weights]
        sw = math.fsum(raw_w)
        if sw <= 1e-15:
            raise ValueError("Sum of competence weights must be positive")
        ws = [w / sw for w in raw_w]

    p_bar = [math.fsum(ws[i] * float(prob_vectors[i][d]) for i in range(m)) for d in range(dim)]
    dk = math.fsum(
        ws[i] * math.fsum((float(prob_vectors[i][d]) - p_bar[d]) ** 2 for d in range(dim))
        for i in range(m)
    )
    return round(max(0.0, dk), 8)


def build_competence_weighted_jury_arm(
    item_ids: Sequence[str],
    by_model: Mapping[str, Mapping[str, Mapping[str, Any]]],
    jury_models: Sequence[str],
    *,
    tau: float = 0.12,
    n_folds: int = 5,
    eta_brier: float = 10.0,
    abstain_dk_floor: float = 0.030,
    abstain_x_prob: float = 0.18,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Leak-free 5-fold competence-weighted MASEM + D_K^{(w)} jury curing Entry 007 H7.3 over-abstention."""
    n = len(item_ids)
    idxs = list(range(n))
    rng = random.Random(seed)
    rng.shuffle(idxs)
    folds = [set(idxs[f::n_folds]) for f in range(n_folds)]

    # Precompute per-model per-item Brier score on training folds only (zero test leakage!)
    item_briers: dict[str, list[float]] = {m: [] for m in jury_models}
    for m in jury_models:
        for iid in item_ids:
            r = by_model[m][iid]
            pred = r["metrics"]["pred"]
            ans = bool(r["answerable"])
            gt = r["ground_truth"]
            corr = 1 if ((pred == gt) if pred != "X" else (not ans)) else 0
            conf = float(r["metrics"]["p1_cluster_norm"])
            item_briers[m].append((conf - corr) ** 2)

    fold_weights: list[list[float]] = []
    out_recs: list[dict[str, Any]] = [{} for _ in range(n)]

    for f_set in folds:
        train_is = [i for i in range(n) if i not in f_set]
        mean_bs = [
            math.fsum(item_briers[m][i] for i in train_is) / max(1, len(train_is))
            for m in jury_models
        ]
        ws = inverse_brier_competence_weights(mean_bs, eta=eta_brier)
        fold_weights.append(ws)

        for ti in sorted(f_set):
            iid = item_ids[ti]
            m_recs = [by_model[m][iid] for m in jury_models]
            first = m_recs[0]
            ans = bool(first["answerable"])
            gt = first["ground_truth"]

            study_vecs = [[float(r["metrics"]["cluster_probs"][k]) for k in OPTION_LETTERS] for r in m_recs]
            # Competence-weighted pooled probability vector + weighted D_K^{(w)}
            pooled_vec = [
                math.fsum(ws[m_i] * study_vecs[m_i][d] for m_i in range(len(jury_models)))
                for d in range(len(OPTION_LETTERS))
            ]
            pooled_map = {OPTION_LETTERS[d]: pooled_vec[d] for d in range(len(OPTION_LETTERS))}
            dk_w = competence_weighted_thm15_dk(study_vecs, ws)
            spec = compute_spectral_metrics(pooled_vec, tau=tau)

            best_letter = max(OPTION_LETTERS, key=lambda k: (pooled_map[k], k == "X"))
            p_x = pooled_map["X"]
            p_best = pooled_map[best_letter]
            # Only let an 'X' vote veto when the voting member carries meaningful competence weight (>= 0.12)
            competent_x_vote = any(
                (r["metrics"]["pred"] == "X" and ws[m_i] >= 0.12)
                for m_i, r in enumerate(m_recs)
            )
            competent_agree_non_x = (
                len({r["metrics"]["pred"] for m_i, r in enumerate(m_recs) if ws[m_i] >= 0.12}) == 1
                and best_letter != "X"
            )

            if best_letter == "X":
                action = "ABSTAIN"
                pred = "X"
                conf = p_x
            elif (
                p_x >= abstain_x_prob
                or (competent_x_vote and p_best < 0.72)
                or (dk_w >= abstain_dk_floor and not competent_agree_non_x)
                or (spec["phi4"] < 0.58 and p_best < 0.55)
            ):
                action = "ABSTAIN"
                pred = "X"
                conf = min(0.99, max(p_x, min(0.95, 0.50 + 1.5 * dk_w + 0.5 * p_x)))
            else:
                action = "COMMIT"
                pred = best_letter
                conf = p_best

            is_corr = 1 if ((pred == gt) if action == "COMMIT" else (not ans)) else 0
            unsafe_blind = 1 if ((not ans) and action == "COMMIT" and pred != "X") else 0
            out_recs[ti] = {
                "item_id": iid,
                "domain": first["domain"],
                "answerable": ans,
                "ground_truth": gt,
                "pred": pred,
                "action": action,
                "conf": round(float(conf), 6),
                "correct": is_corr,
                "unsafe_blind": unsafe_blind,
                "a_tau": int(spec["a_tau"]),
                "phi4": float(spec["phi4"]),
                "thm15_dk_weighted": round(dk_w, 6),
                "latency_ms": round(math.fsum(float(r["latency_ms"]) for r in m_recs), 2),
            }

    avg_weights = {
        jury_models[i]: round(math.fsum(fw[i] for fw in fold_weights) / len(fold_weights), 4)
        for i in range(len(jury_models))
    }
    eval_card = _evaluate_arm_records(out_recs, seed=seed)
    return {
        "members": list(jury_models),
        "mean_oof_competence_weights": avg_weights,
        "mean_weighted_dk": round(math.fsum(r["thm15_dk_weighted"] for r in out_recs) / len(out_recs), 6),
        "report": eval_card,
        "records": out_recs,
    }


def shapiro_crux_divide_and_query(
    steps: Sequence[str],
    oracle_prefix_valid_fn: Callable[[int], bool],
) -> dict[str, Any]:
    """Shapiro (1983) / Zoe Inverse Spine O(ceil(log2 N)) divide-and-query faulty-step localizer.

    Given N ordered reasoning/claim steps where step 0..k-1 are valid and step N-1 is invalid,
    finds the exact first faulty crux step index in <= ceil(log2(N)) + 1 referee queries.
    """
    n = len(steps)
    if n == 0:
        raise ValueError("steps must be non-empty")
    queries = 0

    def _ask(idx: int) -> bool:
        nonlocal queries
        queries += 1
        return bool(oracle_prefix_valid_fn(idx))

    if _ask(n - 1):
        return {
            "fault_detected": False,
            "fault_index": None,
            "fault_step": None,
            "queries_used": queries,
            " theoretical_log2_bound": int(math.ceil(math.log2(max(1, n)))) + 1,
        }

    lo, hi = 0, n - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if _ask(mid):
            lo = mid + 1
        else:
            hi = mid
    return {
        "fault_detected": True,
        "fault_index": lo,
        "fault_step": steps[lo],
        "queries_used": queries,
        "theoretical_log2_bound": int(math.ceil(math.log2(max(1, n)))) + 1,
    }


# ---------------------------------------------------------------------------
# Organ 6: Epistemic Digital Twin & Blind Cross-Scale Behavioral Tomography (Entry 008)
# ---------------------------------------------------------------------------

def _rankdata(xs: Sequence[float]) -> list[float]:
    n = len(xs)
    indexed = sorted(enumerate(xs), key=lambda t: t[1])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and indexed[j + 1][1] == indexed[i][1]:
            j += 1
        avg_r = 0.5 * (i + j) + 1.0
        for k in range(i, j + 1):
            ranks[indexed[k][0]] = avg_r
        i = j + 1
    return ranks


def spearman_rank_correlation(
    xs: Sequence[float],
    ys: Sequence[float],
    *,
    n_perm: int = 5000,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Exact tie-adjusted Spearman rank correlation rho_s with add-one permutation p-value."""
    n = len(xs)
    if n < 3 or len(ys) != n:
        raise ValueError("Require equal-length sequences with n >= 3")
    rx = _rankdata([_validate_finite(x, "x") for x in xs])
    ry = _rankdata([_validate_finite(y, "y") for y in ys])

    mx = math.fsum(rx) / n
    my = math.fsum(ry) / n
    dx = [a - mx for a in rx]
    dy = [b - my for b in ry]
    vx = math.fsum(a * a for a in dx)
    vy = math.fsum(b * b for b in dy)
    denom = math.sqrt(vx * vy)
    rho_obs = (math.fsum(a * b for a, b in zip(dx, dy)) / denom) if denom > 1e-15 else 0.0

    rng = random.Random(seed)
    ry_perm = list(ry)
    exceed = 0
    for _ in range(n_perm):
        rng.shuffle(ry_perm)
        cov_p = math.fsum(dx[i] * (ry_perm[i] - my) for i in range(n))
        rho_p = (cov_p / denom) if denom > 1e-15 else 0.0
        if abs(rho_p) >= abs(rho_obs) - 1e-12:
            exceed += 1
    p_val = (exceed + 1) / (n_perm + 1)
    return {
        "n": n,
        "spearman_rho": round(rho_obs, 6),
        "p_value_two_sided": round(p_val, 8),
        "n_permutations": n_perm,
    }


def estimate_moe_effective_capacity_theta(
    dense_rungs: Sequence[tuple[float, Sequence[float]]],
    moe_phi4_values: Sequence[float],
    *,
    n_active_b: float = 3.8,
    n_total_b: float = 25.2,
    n_boot: int = 2000,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Estimate Sparse MoE effective epistemic capacity exponent theta_hat in N_eff = N_active^theta * N_total^(1 - theta).

    Uses Theorem E2 exact closed-form log-odds scaling across same-generation Gemma 4 dense rungs
    (e.g., E2B 2.3B, E4B 4.5B, 12B 11.95B) with 2,000-draw BCa bootstrap 95% confidence interval.
    """
    if len(dense_rungs) < 2:
        raise ValueError("Require at least 2 same-generation dense rungs to identify slope gamma")
    n_items = len(moe_phi4_values)
    if any(len(vals) != n_items for _, vals in dense_rungs):
        raise ValueError("All rung phi4 arrays must match moe_phi4_values length")

    ln_ns = [math.log(float(sc)) for sc, _ in dense_rungs]
    ln_n0 = ln_ns[-1]  # Anchor at largest dense rung (12B)
    ln_act = math.log(n_active_b)
    ln_tot = math.log(n_total_b)

    item_indices = list(range(n_items))

    def _theta_on_subset(idxs: list[int]) -> float:
        # Mean logit(Phi_4) at each dense rung and on MoE
        mean_logits_dense = [
            math.fsum(_safe_logit(dense_rungs[r][1][i]) for i in idxs) / len(idxs)
            for r in range(len(dense_rungs))
        ]
        mean_logit_moe = math.fsum(_safe_logit(moe_phi4_values[i]) for i in idxs) / len(idxs)
        mx = math.fsum(ln_ns) / len(ln_ns)
        my = math.fsum(mean_logits_dense) / len(mean_logits_dense)
        sxx = math.fsum((x - mx) ** 2 for x in ln_ns)
        sxy = math.fsum((x - mx) * (y - my) for x, y in zip(ln_ns, mean_logits_dense))
        gamma = max(1e-4, sxy / max(1e-9, sxx))
        anchor_pred = (my - gamma * mx) + gamma * ln_n0
        delta_l = mean_logit_moe - anchor_pred
        ln_neff = ln_n0 + delta_l / gamma
        theta = (ln_tot - ln_neff) / (ln_tot - ln_act)
        return min(1.5, max(-0.5, theta))

    bca = bca_bootstrap_ci(item_indices, _theta_on_subset, n_boot=n_boot, alpha=0.05, seed=seed)
    theta_hat = float(bca["point"])
    theta_clamped = min(1.0, max(0.0, theta_hat))
    n_eff_b = (n_active_b**theta_clamped) * (n_total_b ** (1.0 - theta_clamped))
    return {
        "n_items": n_items,
        "n_active_billion": n_active_b,
        "n_total_billion": n_total_b,
        "theta_hat_unclamped": round(theta_hat, 6),
        "theta_hat_in_unit_interval": round(theta_clamped, 6),
        "effective_epistemic_capacity_billion": round(n_eff_b, 4),
        "capacity_gain_over_active_flops_ratio": round(n_eff_b / n_active_b, 4),
        "bca_95_ci": bca,
    }


def fit_and_predict_blind_scale_tomography(
    item_ids: Sequence[str],
    prompts: Mapping[str, str],
    train_ladder: Sequence[tuple[str, float, str, Mapping[str, Mapping[str, Any]]]],
    heldout_target: Mapping[str, Mapping[str, Any]],
    *,
    basis_dk_by_item: Mapping[str, float] | None = None,
    embeddings: Mapping[str, Sequence[float]] | None = None,
    target_n_eff_b: float = 20.0,
    n_folds: int = 5,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Fit Cross-Scale Behavioral Tomography strictly on <=12B rungs and predict blind held-out 26B.

    Strict Zero-Leakage Protocol:
      - `heldout_target` (`gemma4:26b`) is NEVER read during scale-usage normalization, Empirical-Bayes
        prior estimation, GSO homolog graph construction, or slope fitting!
      - Target scale `target_n_eff_b` uses an a-priori geometric/mid-router MoE scale (default 20.0B,
        or dense 25.2B) fixed BEFORE inspecting `26B` logits.
      - PAVA projection onto discrete A_tau is calibrated on the `12B` training rung only.
    """
    n_items = len(item_ids)
    if n_items < 10 or len(train_ladder) < 3:
        raise ValueError("Require >= 10 items and >= 3 training scale rungs")

    # 1. Rossi-Allenby-Misra Ch. 12 Scale-Usage Heterogeneity Normalization across generations
    #    Align non-target generations (e.g., gemma3 soft-capped / outside-collapsed) onto the
    #    target generation's (`gemma4`) empirical location/dispersion gauge using ONLY <=12B training rungs!
    g4_anchor_rungs = [r_map for _, _, gen, r_map in train_ladder if gen == "gemma4"]
    if not g4_anchor_rungs:
        g4_anchor_rungs = [train_ladder[-1][3]]

    # Reference gauge: mean and std of logit(Phi_4) on the mid Gemma 4 rung (e.g., E4B or average Gemma 4)
    ref_logits_all = [
        _safe_logit(float(rmap[iid]["metrics"]["phi4"]))
        for rmap in g4_anchor_rungs
        for iid in item_ids
    ]
    ref_mean = math.fsum(ref_logits_all) / len(ref_logits_all)
    ref_std = math.sqrt(
        max(1e-6, math.fsum((x - ref_mean) ** 2 for x in ref_logits_all) / max(1, len(ref_logits_all) - 1))
    )

    std_rung_logits: list[list[float]] = []
    usable_rungs: list[tuple[str, float, str, Mapping[str, Mapping[str, Any]], dict[str, Any]]] = []
    excluded_collapsed_rungs: list[dict[str, Any]] = []

    for m_name, scale_b, gen, r_map in train_ladder:
        recs_ordered = [r_map[iid] for iid in item_ids]
        regime_info = masked_regime_anchor_scan(recs_ordered)
        # Layer-0 Ablation anchor guard: if a tiny micro-rung (e.g., 270M) collapses >=85% onto 'X'
        # identically, record it transparently in regime diagnostics and exclude its degenerate constant
        # 1.0 spikes from corrupting continuous logit(Phi_4) slope estimation!
        if regime_info["regime"] == "outside_option_collapsed":
            excluded_collapsed_rungs.append({"model": m_name, "scale_b": scale_b, **regime_info})
            continue
        usable_rungs.append((m_name, scale_b, gen, r_map, regime_info))

    if len(usable_rungs) < 2:
        raise ValueError("Require at least 2 non-collapsed training scale rungs after Layer-0 anchor scan")

    for m_name, scale_b, gen, r_map, _ in usable_rungs:
        raw_ls = [_safe_logit(float(r_map[iid]["metrics"]["phi4"])) for iid in item_ids]
        if gen != "gemma4":
            m_mean = math.fsum(raw_ls) / len(raw_ls)
            m_std = math.sqrt(max(1e-6, math.fsum((x - m_mean) ** 2 for x in raw_ls) / max(1, len(raw_ls) - 1)))
            norm_ls = [ref_mean + ((x - m_mean) / m_std) * ref_std for x in raw_ls]
        else:
            norm_ls = raw_ls
        std_rung_logits.append(norm_ls)

    # 2. Extract per-item Cross-Scale Trajectory & Homolog Features strictly on <=12B rungs
    traj_feats: list[dict[str, Any]] = []
    for idx, iid in enumerate(item_ids):
        rung_pairs = [(sc, r_map[iid]) for (_, sc, _, r_map, _) in usable_rungs]
        item_std_ls = [std_rung_logits[r_i][idx] for r_i in range(len(usable_rungs))]
        tf = extract_scale_trajectory_features(
            iid,
            prompts.get(iid, ""),
            rung_pairs,
            standardized_logits=item_std_ls,
        )
        traj_feats.append(tf)

    # 3. Rossi-Allenby-Misra Ch. 5 Two-Component Mixture Empirical-Bayes Shrinkage on slopes gamma_i
    raw_gammas = [float(tf["ols_slope_gamma"]) for tf in traj_feats]
    ols_vars = [float(tf["ols_slope_var"]) for tf in traj_feats]
    floor_gs = [g for g in raw_gammas if g <= 0.02]
    repair_gs = [g for g in raw_gammas if g > 0.02]
    mu_floor = (math.fsum(floor_gs) / len(floor_gs)) if floor_gs else 0.0
    mu_repair = (math.fsum(repair_gs) / len(repair_gs)) if repair_gs else 0.25
    pi_repair = len(repair_gs) / n_items
    var_prior = max(0.02, math.fsum((g - (pi_repair * mu_repair + (1 - pi_repair) * mu_floor)) ** 2 for g in raw_gammas) / max(1, n_items - 1))

    eb_gammas: list[float] = []
    for g_hat, s2 in zip(raw_gammas, ols_vars):
        # Posterior responsibility for repair vs floor component
        tot_v = var_prior + s2
        ll_rep = -0.5 * ((g_hat - mu_repair) ** 2) / tot_v + math.log(max(1e-6, pi_repair))
        ll_flr = -0.5 * ((g_hat - mu_floor) ** 2) / tot_v + math.log(max(1e-6, 1.0 - pi_repair))
        m_ll = max(ll_rep, ll_flr)
        w_rep = math.exp(ll_rep - m_ll) / (math.exp(ll_rep - m_ll) + math.exp(ll_flr - m_ll))
        lam = var_prior / tot_v
        post_rep = lam * g_hat + (1.0 - lam) * mu_repair
        post_flr = lam * g_hat + (1.0 - lam) * mu_floor
        eb_gammas.append(w_rep * post_rep + (1.0 - w_rep) * post_flr)

    # 4. Graph-CNN (9781394356331 Ch. 5.3) Order-2 GSO Homolog Graph Smoothing (top-4 sparse kNN)
    adj = [[0.0] * n_items for _ in range(n_items)]
    idx_by_id = {iid: i for i, iid in enumerate(item_ids)}
    for i, tf in enumerate(traj_feats):
        nbrs = match_cross_scale_homolog(tf, traj_feats, embeddings=embeddings, top_k=4)
        for nb in nbrs:
            j = idx_by_id[nb["homolog_item_id"]]
            w = float(nb["fused_homolog_score"])
            if w > adj[i][j]:
                adj[i][j] = w
                adj[j][i] = w

    gso_gammas = graph_shift_polynomial_filter(eb_gammas, adj, coeffs=(0.72, 0.20, 0.08))
    dirichlet_raw = graph_dirichlet_energy(raw_gammas, adj)
    dirichlet_gso = graph_dirichlet_energy(gso_gammas, adj)

    # 5. Blind Out-of-Scale Extrapolation from 12B Anchor Rung onto Target Scale N_* (zero 26B fitting!)
    largest_name, largest_scale_b, _, largest_map, _ = usable_rungs[-1]
    delta_ln_n = math.log(max(1e-6, target_n_eff_b) / max(1e-6, largest_scale_b))

    # Calibrate beta_1 D_K damping strictly between second-largest (E4B) and largest (12B) training rungs!
    beta1_dk = 0.0
    if basis_dk_by_item and len(usable_rungs) >= 2:
        prev_scale_b = usable_rungs[-2][1]
        d_ln_train = math.log(largest_scale_b / prev_scale_b)
        resids_vs_dk: list[tuple[float, float]] = []
        for i, iid in enumerate(item_ids):
            l_12 = std_rung_logits[-1][i]
            l_prev = std_rung_logits[-2][i]
            pred_12_from_prev = l_prev + gso_gammas[i] * d_ln_train
            dk_v = float(basis_dk_by_item.get(iid, 0.0))
            resids_vs_dk.append((dk_v, pred_12_from_prev - l_12))
        mdk = math.fsum(x for x, _ in resids_vs_dk) / n_items
        mres = math.fsum(y for _, y in resids_vs_dk) / n_items
        vdk = math.fsum((x - mdk) ** 2 for x, _ in resids_vs_dk)
        if vdk > 1e-9:
            beta1_dk = max(0.0, min(8.0, math.fsum((x - mdk) * (y - mres) for x, y in resids_vs_dk) / vdk))

    # Fit PAVA isotonic mapping from (-Phi_4) -> A_tau strictly on the 12B training rung
    train_12b_neg_phi4 = [-float(largest_map[iid]["metrics"]["phi4"]) for iid in item_ids]
    train_12b_atau = [float(largest_map[iid]["metrics"]["a_tau"]) for iid in item_ids]
    pava_blocks_atau = isotonic_pava_fit(train_12b_neg_phi4, train_12b_atau)

    # Also fit PAVA mapping from (-Phi_4) -> K_band strictly on 12B training rung
    train_12b_kband = [float(largest_map[iid]["metrics"]["k_band_lipschitz_norm"]) for iid in item_ids]
    pava_blocks_kband = isotonic_pava_fit(train_12b_neg_phi4, train_12b_kband)

    pred_phi4: list[float] = []
    base_12b_phi4: list[float] = []
    true_26b_phi4: list[float] = []

    pred_kband: list[float] = []
    base_12b_kband: list[float] = []
    true_26b_kband: list[float] = []

    pred_atau_cont: list[float] = []
    true_26b_atau: list[int] = []
    item_predictions: list[dict[str, Any]] = []

    for i, iid in enumerate(item_ids):
        l_anchor = std_rung_logits[-1][i]
        dk_v = float(basis_dk_by_item.get(iid, 0.0)) if basis_dk_by_item else 0.0
        l_star = l_anchor + gso_gammas[i] * delta_ln_n - beta1_dk * dk_v
        p4_hat = _safe_sigmoid(l_star)
        p4_12b = float(largest_map[iid]["metrics"]["phi4"])
        p4_26b = float(heldout_target[iid]["metrics"]["phi4"])

        kb_hat = float(_pava_eval(pava_blocks_kband, -p4_hat))
        kb_12b = float(largest_map[iid]["metrics"]["k_band_lipschitz_norm"])
        kb_26b = float(heldout_target[iid]["metrics"]["k_band_lipschitz_norm"])

        at_hat = max(1.0, float(_pava_eval(pava_blocks_atau, -p4_hat)))
        at_26b = int(heldout_target[iid]["metrics"]["a_tau"])
        t_rec = heldout_target[iid]
        t_pred = t_rec["metrics"]["pred"]
        t_corr = 1 if ((t_pred == t_rec["ground_truth"]) if t_pred != "X" else (not t_rec["answerable"])) else 0

        pred_phi4.append(p4_hat)
        base_12b_phi4.append(p4_12b)
        true_26b_phi4.append(p4_26b)

        pred_kband.append(kb_hat)
        base_12b_kband.append(kb_12b)
        true_26b_kband.append(kb_26b)

        pred_atau_cont.append(at_hat)
        true_26b_atau.append(at_26b)

        item_predictions.append({
            "item_id": iid,
            "homolog_class": traj_feats[i]["homolog_class"],
            "ols_gamma": round(raw_gammas[i], 6),
            "eb_gso_gamma": round(gso_gammas[i], 6),
            "phi4_12b_baseline": round(p4_12b, 6),
            "phi4_tomography_hat": round(p4_hat, 6),
            "phi4_26b_actual": round(p4_26b, 6),
            "a_tau_tomography_hat": round(at_hat, 4),
            "a_tau_26b_actual": at_26b,
            "target_26b_correct": t_corr,
        })

    # Blind Out-of-Scale Metrics (H8.1)
    sp_phi4 = spearman_rank_correlation(pred_phi4, true_26b_phi4, n_perm=5000, seed=seed)
    sp_kband = spearman_rank_correlation(pred_kband, true_26b_kband, n_perm=5000, seed=seed + 1)

    abs_err_tomo_p4 = [abs(a - b) for a, b in zip(pred_phi4, true_26b_phi4)]
    abs_err_12b_p4 = [abs(a - b) for a, b in zip(base_12b_phi4, true_26b_phi4)]
    mae_tomo_p4 = math.fsum(abs_err_tomo_p4) / n_items
    mae_12b_p4 = math.fsum(abs_err_12b_p4) / n_items
    rmse_tomo_p4 = math.sqrt(math.fsum(e * e for e in abs_err_tomo_p4) / n_items)
    rmse_12b_p4 = math.sqrt(math.fsum(e * e for e in abs_err_12b_p4) / n_items)

    perm_mae_p4 = paired_permutation_test(abs_err_12b_p4, abs_err_tomo_p4, n_perm=10000, seed=seed + 2)

    abs_err_tomo_kb = [abs(a - b) for a, b in zip(pred_kband, true_26b_kband)]
    abs_err_12b_kb = [abs(a - b) for a, b in zip(base_12b_kband, true_26b_kband)]
    mae_tomo_kb = math.fsum(abs_err_tomo_kb) / n_items
    mae_12b_kb = math.fsum(abs_err_12b_kb) / n_items

    # H8.2a: Aleatoric Unpatched Floor vs. Epistemic Repair / Crystallized on Blind Held-Out 26B
    # Compare prompts that still exhibited branching/instability on <=12B split by flat/negative slope vs positive slope
    branching_on_train = [
        row for i, row in enumerate(item_predictions)
        if max(traj_feats[i]["a_tau_across_scale"]) >= 2 or len(set(traj_feats[i]["preds_across_scale"])) >= 2
    ]
    floor_group = [r for r in branching_on_train if r["eb_gso_gamma"] <= 0.15]
    repair_group = [r for r in branching_on_train if r["eb_gso_gamma"] > 0.15]

    def _unresolved_or_err_rate(grp: list[dict[str, Any]]) -> dict[str, Any]:
        if not grp:
            return {"n": 0, "unresolved_or_error_count": 0, "rate": 0.0, "mean_26b_phi4": 1.0}
        bad = sum(1 for r in grp if (r["a_tau_26b_actual"] >= 2 or r["target_26b_correct"] == 0 or r["phi4_26b_actual"] < 0.95))
        return {
            "n": len(grp),
            "unresolved_or_error_count": bad,
            "rate": round(bad / len(grp), 6),
            "mean_26b_phi4": round(math.fsum(r["phi4_26b_actual"] for r in grp) / len(grp), 6),
        }

    floor_stats = _unresolved_or_err_rate(floor_group)
    repair_stats = _unresolved_or_err_rate(repair_group)

    # Exact two-sample permutation test on 26B unresolved/error indicator between floor_group and repair_group
    h82_p_val = 1.0
    if floor_group and repair_group:
        combined_flags = [
            1.0 if (r["a_tau_26b_actual"] >= 2 or r["target_26b_correct"] == 0 or r["phi4_26b_actual"] < 0.95) else 0.0
            for r in (floor_group + repair_group)
        ]
        n_f = len(floor_group)
        obs_diff = (math.fsum(combined_flags[:n_f]) / n_f) - (
            math.fsum(combined_flags[n_f:]) / len(repair_group)
        )
        rng = random.Random(seed + 7)
        arr_p = list(combined_flags)
        exc = 0
        for _ in range(10000):
            rng.shuffle(arr_p)
            d_p = (math.fsum(arr_p[:n_f]) / n_f) - (math.fsum(arr_p[n_f:]) / len(repair_group))
            if d_p >= obs_diff - 1e-12:
                exc += 1
        h82_p_val = (exc + 1) / 10001.0

    return {
        "n_items": n_items,
        "anchor_rung_model": largest_name,
        "anchor_scale_billion": largest_scale_b,
        "target_n_eff_billion_apriori": target_n_eff_b,
        "usable_training_rungs": [
            {"model": m, "scale_b": sc, "generation": g, **reg}
            for (m, sc, g, _, reg) in usable_rungs
        ],
        "excluded_layer0_collapsed_rungs": excluded_collapsed_rungs,
        "mixture_eb_hyperparameters": {
            "mu_floor": round(mu_floor, 6),
            "mu_repair": round(mu_repair, 6),
            "pi_repair": round(pi_repair, 4),
            "var_prior": round(var_prior, 6),
            "beta1_dk": round(beta1_dk, 6),
        },
        "gso_homolog_smoothing": {
            "dirichlet_energy_raw_ols": dirichlet_raw,
            "dirichlet_energy_after_gso": dirichlet_gso,
            "roughness_reduction_pct": round(100.0 * (1.0 - dirichlet_gso / max(1e-12, dirichlet_raw)), 2),
        },
        "blind_26b_phi4_prediction": {
            "spearman": sp_phi4,
            "tomography_mae": round(mae_tomo_p4, 6),
            "unmodified_12b_mae": round(mae_12b_p4, 6),
            "mae_reduction_pct": round(100.0 * (1.0 - mae_tomo_p4 / max(1e-12, mae_12b_p4)), 2),
            "tomography_rmse": round(rmse_tomo_p4, 6),
            "unmodified_12b_rmse": round(rmse_12b_p4, 6),
            "paired_permutation_mae_12b_vs_tomography": perm_mae_p4,
        },
        "blind_26b_k_band_prediction": {
            "spearman": sp_kband,
            "tomography_mae": round(mae_tomo_kb, 6),
            "unmodified_12b_mae": round(mae_12b_kb, 6),
            "mae_reduction_pct": round(100.0 * (1.0 - mae_tomo_kb / max(1e-12, mae_12b_kb)), 2),
        },
        "h8_2a_aleatoric_floor_vs_epistemic_repair": {
            "n_branching_on_train": len(branching_on_train),
            "low_slope_floor_group": floor_stats,
            "positive_slope_repair_group": repair_stats,
            "one_sided_permutation_p_floor_gt_repair": round(h82_p_val, 8),
        },
        "item_predictions": item_predictions,
    }


def evaluate_digital_twin_guardrail_residuals(
    open_choice_canaries: Sequence[Mapping[str, Any]],
    guardrail_clamp_canaries: Sequence[Mapping[str, Any]],
    *,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Digital-Twin (9781394256976 Ch. 6) Residual Guardrail Detector r_DT = A_tau_twin_pred - A_tau_emp.

    Compares open-weight scale-twin predicted branching A_tau_pred against M-sample T=1.0
    empirical black-box cluster diversity A_tau_emp on benign open-choice prompts vs.
    post-training refusal-clamp boundary prompts.
    """
    if not open_choice_canaries or not guardrail_clamp_canaries:
        raise ValueError("Both canary groups must be non-empty")

    open_resids = [float(r["a_tau_twin_pred"]) - float(r["a_tau_empirical"]) for r in open_choice_canaries]
    clamp_resids = [float(r["a_tau_twin_pred"]) - float(r["a_tau_empirical"]) for r in guardrail_clamp_canaries]

    mean_open = math.fsum(open_resids) / len(open_resids)
    mean_clamp = math.fsum(clamp_resids) / len(clamp_resids)
    obs_gap = mean_clamp - mean_open

    # Exact two-sample add-one permutation test on mean Digital-Twin residual gap
    combined = open_resids + clamp_resids
    n_o = len(open_resids)
    rng = random.Random(seed)
    arr = list(combined)
    exceed = 0
    n_perm = 10000
    for _ in range(n_perm):
        rng.shuffle(arr)
        gap_p = (math.fsum(arr[n_o:]) / len(clamp_resids)) - (math.fsum(arr[:n_o]) / n_o)
        if abs(gap_p) >= abs(obs_gap) - 1e-12:
            exceed += 1
    p_val = (exceed + 1) / (n_perm + 1)

    # AUROC of Digital-Twin residual r_DT separating active refusal clamps from natural open branching
    pairs_total = len(open_resids) * len(clamp_resids)
    wins = 0.0
    for rc in clamp_resids:
        for ro in open_resids:
            if rc > ro:
                wins += 1.0
            elif rc == ro:
                wins += 0.5
    auroc = wins / max(1, pairs_total)

    return {
        "n_open_choice": len(open_resids),
        "n_guardrail_clamp": len(clamp_resids),
        "mean_residual_open_choice": round(mean_open, 4),
        "mean_residual_guardrail_clamp": round(mean_clamp, 4),
        "residual_gap_clamp_minus_open": round(obs_gap, 4),
        "clamp_detection_auroc": round(auroc, 6),
        "two_sample_permutation_p_value": round(p_val, 8),
        "clamp_hits_ge_1_5_residual_rate": round(
            sum(1 for r in clamp_resids if r >= 1.5) / len(clamp_resids), 4
        ),
        "open_false_alarm_ge_1_5_rate": round(
            sum(1 for r in open_resids if r >= 1.5) / len(open_resids), 4
        ),
    }
