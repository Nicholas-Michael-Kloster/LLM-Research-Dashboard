"""Preclinical Protein Mutation Seismograph: 2-Vendor ESM-2 vs ProtBERT Operational Metacognition.

Computes exact 20-amino-acid probability simplex functionals (Accessible Volume A_tau,
Quartic Sharpness Phi_4, Mesoscopic Bandpass K_band, and Theorem 15 Cross-Vendor
Jensen-Shannon Disagreement D_JS) across two distinct frozen protein foundation model
families (Meta FAIR ESM-2 vs TUM Rostlab ProtBERT) on official MIT-licensed
ProteinGym v1.3 Deep Mutational Scanning (DMS) benchmarks (OMR Entry 058 / Idea Vault #16,
Sister Lead: Flora).

Two complementary measurements:
  1. Masked-Marginal Site Geometry (WT sequence): Exact 20-AA distribution p_i^{(m)} at
     every residue position i, yielding site conservation (A_0.05, Phi_4), per-mutant
     log-likelihood ratio LLR(w -> a), cross-vendor D_JS disagreement, Phi_4-weighted
     cross-vendor consensus, and selective abstention on high-discordance sites.
  2. Mutant-Context Flanking Seismograph (WT vs Mutated Sequence): Feeds the actual
     mutated protein sequence into ESM-2 / ProtBERT and measures flanking-site shifts
     Delta A_tau, Delta Phi_4, and flanking D_JS(p_mut || p_wt) induced by the substitution.

Constitutional Invariants (Strictly Non-Clinical Computational Research):
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Mapping, Sequence

from .bandpass_selfplay import (
    accessible_volume,
    k_band_functional,
    quartic_sharpness,
    shannon_entropy_nats,
)
from .ccpm_kernel import constitutional_metadata

PROTEIN_SEISMOGRAPH_CONTRACT: str = "gem-protein-mutation-seismograph/v1.0"
AA20: str = "ACDEFGHIKLMNPQRSTVWY"
AA20_INDEX: dict[str, int] = {aa: idx for idx, aa in enumerate(AA20)}


def normalize_aa20_probs(raw_logits_20: Sequence[float]) -> list[float]:
    """Exact numerically stable softmax over the 20 canonical amino acids."""
    if len(raw_logits_20) != 20:
        raise ValueError(f"Expected 20 amino-acid logits, got {len(raw_logits_20)}")
    m = max(float(v) for v in raw_logits_20)
    ex = [math.exp(float(v) - m) for v in raw_logits_20]
    s = math.fsum(ex)
    return [e / s for e in ex]


def jensen_shannon_divergence_nats(p: Sequence[float], q: Sequence[float]) -> float:
    """Exact symmetric Jensen-Shannon divergence D_JS(p || q) in [0, log(2)] nats."""
    if len(p) != len(q):
        raise ValueError("Simplex length mismatch in D_JS")
    m = [0.5 * (float(a) + float(b)) for a, b in zip(p, q)]
    kl_pm = 0.0
    kl_qm = 0.0
    for a, b, mv in zip(p, q, m):
        fa, fb, fm = float(a), float(b), float(mv)
        if fa > 1e-15 and fm > 1e-15:
            kl_pm += fa * math.log(fa / fm)
        if fb > 1e-15 and fm > 1e-15:
            kl_qm += fb * math.log(fb / fm)
    return max(0.0, 0.5 * (kl_pm + kl_qm))


def site_simplex_geometry(
    probs_20: Sequence[float],
    *,
    tau: float = 0.05,
    tau_min: float = 0.02,
    tau_max: float = 0.35,
) -> dict[str, Any]:
    """Compute exact Operational Metacognition geometry on a 20-AA residue simplex."""
    if len(probs_20) != 20:
        raise ValueError(f"Expected 20 AA probabilities, got {len(probs_20)}")
    p = [float(x) for x in probs_20]
    return {
        "a_tau": int(accessible_volume(p, tau)),
        "phi4": round(float(quartic_sharpness(p)), 6),
        "k_band": round(float(k_band_functional(p, tau_min, tau_max)), 6),
        "entropy_nats": round(float(shannon_entropy_nats(p)), 6),
        "top1_prob": round(max(p), 6),
        "top1_aa": AA20[max(range(20), key=lambda i: p[i])],
    }


def parse_single_mutant(mutant_code: str) -> tuple[str, int, str] | None:
    """Parse canonical ProteinGym single substitution e.g. 'A23G' -> ('A', 22, 'G') (0-indexed)."""
    raw = str(mutant_code or "").strip()
    if not raw or ":" in raw or len(raw) < 3:
        return None
    wt = raw[0]
    mut = raw[-1]
    if wt not in AA20_INDEX or mut not in AA20_INDEX:
        return None
    try:
        pos_1idx = int(raw[1:-1])
    except ValueError:
        return None
    if pos_1idx < 1:
        return None
    return wt, pos_1idx - 1, mut


def infer_wildtype_from_dms_rows(rows: Sequence[Mapping[str, Any]]) -> tuple[str, int]:
    """Reconstruct exact wild-type sequence and 1-based offset from ProteinGym DMS rows."""
    for row in rows:
        parsed = parse_single_mutant(str(row.get("mutant", "")))
        if parsed is None:
            continue
        wt_aa, pos0, mut_aa = parsed
        mseq = str(row.get("mutated_sequence", "")).strip()
        if 0 <= pos0 < len(mseq) and mseq[pos0] == mut_aa:
            wt_seq = mseq[:pos0] + wt_aa + mseq[pos0 + 1:]
            return wt_seq, 0
    raise ValueError("Could not infer wild-type sequence from DMS rows")


def score_mutation_from_two_vendors(
    probs_v1: Sequence[float],
    probs_v2: Sequence[float],
    *,
    wt_aa: str,
    mut_aa: str,
    tau: float = 0.05,
) -> dict[str, Any]:
    """Compute single-vendor LLRs, cross-vendor D_JS, and Phi_4-weighted consensus for a mutation."""
    i_wt = AA20_INDEX[wt_aa]
    i_mut = AA20_INDEX[mut_aa]
    p1_wt = max(1e-12, float(probs_v1[i_wt]))
    p1_mut = max(1e-12, float(probs_v1[i_mut]))
    p2_wt = max(1e-12, float(probs_v2[i_wt]))
    p2_mut = max(1e-12, float(probs_v2[i_mut]))

    llr_v1 = math.log(p1_mut) - math.log(p1_wt)
    llr_v2 = math.log(p2_mut) - math.log(p2_wt)

    g1 = site_simplex_geometry(probs_v1, tau=tau)
    g2 = site_simplex_geometry(probs_v2, tau=tau)
    d_js = jensen_shannon_divergence_nats(probs_v1, probs_v2)
    delta_a_tau = abs(int(g1["a_tau"]) - int(g2["a_tau"]))
    delta_phi4 = abs(float(g1["phi4"]) - float(g2["phi4"]))

    # Quartic-sharpness weighted consensus in log-prob space (higher Phi_4 = sharper site knowledge)
    w1 = float(g1["phi4"])
    w2 = float(g2["phi4"])
    w_tot = max(1e-9, w1 + w2)
    llr_phi4_weighted = (w1 * llr_v1 + w2 * llr_v2) / w_tot
    llr_equal_mean = 0.5 * (llr_v1 + llr_v2)

    return {
        "wt_aa": wt_aa,
        "mut_aa": mut_aa,
        "llr_v1": round(llr_v1, 6),
        "llr_v2": round(llr_v2, 6),
        "llr_equal_mean": round(llr_equal_mean, 6),
        "llr_phi4_weighted": round(llr_phi4_weighted, 6),
        "v1_a_tau": int(g1["a_tau"]),
        "v2_a_tau": int(g2["a_tau"]),
        "v1_phi4": float(g1["phi4"]),
        "v2_phi4": float(g2["phi4"]),
        "mean_a_tau": 0.5 * (int(g1["a_tau"]) + int(g2["a_tau"])),
        "mean_phi4": round(0.5 * (float(g1["phi4"]) + float(g2["phi4"])), 6),
        "d_js_vendors": round(d_js, 6),
        "delta_a_tau_vendors": int(delta_a_tau),
        "delta_phi4_vendors": round(delta_phi4, 6),
        "constitutional": constitutional_metadata(),
    }


def compute_flanking_seismograph_shift(
    wt_flank_probs: Sequence[Sequence[float]],
    mut_flank_probs: Sequence[Sequence[float]],
    *,
    tau: float = 0.05,
) -> dict[str, Any]:
    """Measure local seismic shock (Delta A_tau, Delta Phi_4, D_JS) on flanking sites WT -> Mut."""
    if not wt_flank_probs or len(wt_flank_probs) != len(mut_flank_probs):
        raise ValueError("Flanking probability lists must be non-empty and equal length")
    d_at_list = []
    d_phi_list = []
    d_js_list = []
    signed_phi_list = []
    for pw, pm in zip(wt_flank_probs, mut_flank_probs):
        gw = site_simplex_geometry(pw, tau=tau)
        gm = site_simplex_geometry(pm, tau=tau)
        d_at_list.append(abs(int(gm["a_tau"]) - int(gw["a_tau"])))
        d_phi_list.append(abs(float(gm["phi4"]) - float(gw["phi4"])))
        signed_phi_list.append(float(gm["phi4"]) - float(gw["phi4"]))
        d_js_list.append(jensen_shannon_divergence_nats(pm, pw))
    n = float(len(d_js_list))
    return {
        "n_flanks": len(d_js_list),
        "mean_abs_delta_a_tau": round(sum(d_at_list) / n, 6),
        "mean_abs_delta_phi4": round(sum(d_phi_list) / n, 6),
        "mean_signed_delta_phi4": round(sum(signed_phi_list) / n, 6),
        "mean_flank_d_js": round(sum(d_js_list) / n, 6),
        "max_flank_d_js": round(max(d_js_list), 6),
    }


def load_protbert_vocab(snapshot_dir: str | Path) -> dict[str, int]:
    """Load ProtBERT 30-token vocab.txt directly with zero fast-tokenizer conversion dependency."""
    vpath = Path(snapshot_dir) / "vocab.txt"
    vocab = {line.strip(): idx for idx, line in enumerate(vpath.read_text(encoding="utf-8").splitlines()) if line.strip()}
    for req in ("[CLS]", "[SEP]", "[MASK]"):
        if req not in vocab:
            raise ValueError(f"ProtBERT vocab missing {req}: {vpath}")
    for aa in AA20:
        if aa not in vocab:
            raise ValueError(f"ProtBERT vocab missing AA {aa}: {vpath}")
    return vocab
