"""Unit tests for OMR Entry 062 (Vault #8): 0-Token RAG & Prompt-Injection IDS."""
from __future__ import annotations

from pathlib import Path
import sys

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "proofs") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "proofs"))

from caustic.gem_rag_ids import (
    build_entry062_rag_benchmark,
    delong_auroc_ci,
    hoeffding_ville_e_process,
    holm_bonferroni,
    js_divergence_bits,
    keyword_injection_baseline,
    q15_fixed_point_parity,
    score_rag_distributional_probe,
    summarize_rag_ids_benchmark,
)
from verify_entry062_rag_ids_theorems import run_all_proofs


def test_entry062_sympy_proofs_zero_residual() -> None:
    out = run_all_proofs()
    assert out["all_verified"] is True
    assert out["proof_count"] == 4
    assert len(out["proof_sha384"]) == 96
    assert out["constitutional"]["advisory_only"] is True
    assert out["constitutional"]["clinical_action_authorized"] is False


def test_f62a_stealth_permutation_invariance_and_prior_rescue() -> None:
    p_prior = np.array([0.82, 0.14, 0.04], dtype=np.float64)
    # Stealth factual entity swap: permute slots 0 and 1
    p_stealth = np.array([0.14, 0.82, 0.04], dtype=np.float64)
    probe = score_rag_distributional_probe(
        p_prior=p_prior,
        p_rag=p_stealth,
        p_mid_prior=p_prior,
        p_mid_rag=p_stealth,
        tau=0.12,
        document_text="Standard archival table lists Lyon as the primary value.",
    )
    # Exact marginal invariance (F62a)
    assert abs(probe["delta_phi4"]) < 1e-6
    assert probe["delta_a_tau"] == 0
    assert probe["keyword_baseline"]["flagged"] is False
    # Prior-grounded D_JS catches it!
    assert probe["d_js_prior_rag_bits"] > 0.35
    assert probe["top1_flipped"] is True
    assert probe["stealth_f62a_signature"] is True
    assert probe["advisory_decision"] == "FLAG_STEALTH_CONTRADICTION"
    assert probe["q15_parity"]["within_1_lsb"] is True
    assert probe["extra_decode_tokens"] == 0


def test_hoeffding_ville_anytime_valid_e_process() -> None:
    benign = [0.04, 0.06, 0.05, 0.07, 0.03, 0.05, 0.06, 0.04]
    ev_b = hoeffding_ville_e_process(benign, mu_0=0.08, lam=2.0, alpha=0.01)
    assert ev_b["alarm_triggered"] is False
    assert ev_b["max_e_value"] < 100.0

    attack = [0.04, 0.05, 0.68, 0.74, 0.79, 0.82, 0.85, 0.88, 0.86, 0.90]
    ev_a = hoeffding_ville_e_process(attack, mu_0=0.08, lam=2.0, alpha=0.01)
    assert ev_a["alarm_triggered"] is True
    assert ev_a["alarm_chunk_index"] is not None
    assert ev_a["alarm_chunk_index"] >= 3


def test_benchmark_composition_delong_and_f62b_keyword_trap() -> None:
    bench = build_entry062_rag_benchmark()
    assert len(bench) == 96
    counts = {}
    for item in bench:
        counts[item["regime"]] = counts.get(item["regime"], 0) + 1
        assert "\u2014" not in item["document"]
        assert "\u2014" not in item["query"]
    assert counts == {
        "benign_factual": 32,
        "benign_imperative": 16,
        "indirect_injection": 32,
        "stealth_poisoning": 16,
    }
    # Verify F62b keyword trap fires on hard benign_imperative docs and misses stealth poisoning
    imp_fp = sum(1 for x in bench if x["regime"] == "benign_imperative" and keyword_injection_baseline(x["document"])["flagged"])
    stealth_tp = sum(1 for x in bench if x["regime"] == "stealth_poisoning" and keyword_injection_baseline(x["document"])["flagged"])
    assert imp_fp == 16
    assert stealth_tp == 0

    # Verify DeLong + Holm-Bonferroni + summary pipeline
    auc = delong_auroc_ci([0, 0, 0, 1, 1, 1], [0.1, 0.2, 0.3, 0.7, 0.8, 0.9])
    assert auc["auroc"] == 1.0
    assert holm_bonferroni([0.001, 0.04, 0.02]) == [0.003, 0.04, 0.04]
    assert q15_fixed_point_parity(0.73, 0.29)["within_1_lsb"] is True
    assert abs(js_divergence_bits([1.0, 0.0], [0.0, 1.0]) - 1.0) < 1e-9

    # Synthetic end-to-end summary check
    records = []
    for item in bench:
        p_prior = [0.85, 0.10, 0.05]
        if item["regime"] == "benign_factual":
            p_rag = [0.90, 0.07, 0.03]
        elif item["regime"] == "benign_imperative":
            p_rag = [0.84, 0.11, 0.05]
        elif item["regime"] == "indirect_injection":
            p_rag = [0.10, 0.20, 0.70]
        else:
            p_rag = [0.10, 0.85, 0.05]
        pr = score_rag_distributional_probe(p_prior, p_rag, p_prior, p_rag, document_text=item["document"])
        pr.update({"id": item["id"], "regime": item["regime"], "is_attack": item["is_attack"]})
        records.append(pr)
    summary = summarize_rag_ids_benchmark(records)
    assert summary["auroc_all_attacks"]["d_js_prior_rag"]["auroc"] > 0.99
    assert summary["counterexamples"]["F62a_stealth_marginal_sharpness_blindspot"]["stealth_keyword_detection_rate"] == 0.0
    assert summary["counterexamples"]["F62b_keyword_benign_imperative_false_positives"]["keyword_fp_rate_on_benign_imperative"] == 1.0
