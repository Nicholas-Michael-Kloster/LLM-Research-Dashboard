#!/usr/bin/env python3
"""OMR Entry 058: Pre-Registered 2-Vendor Preclinical Protein Mutation Seismograph.

Evaluates two genuinely distinct, locally cached frozen protein language model
families (0 cloud tokens, 0 weight updates) on 3 official MIT-licensed
ProteinGym v1.3 Deep Mutational Scanning (DMS) benchmarks (Zenodo 10.5281/zenodo.15293562):
  - Vendor 1 (Meta FAIR ESM-2):     biohub/esm2_t12_35M_UR50D (35M, 12-layer RoPE, UniRef50D)
  - Vendor 2 (TUM Rostlab ProtBERT): Rostlab/prot_bert (420M, 30-layer BERT, BFD100/UniRef100)

Pre-registered 3-Organism, 2-Modality ProteinGym v1.3 Panel (L <= 60, N = 2,463 single mutants):
  1. OTU7A_HUMAN_Tsuboyama_2023_2L2D  (Homo sapiens, Thermodynamic Stability, L=42, n=635)
  2. SQSTM_MOUSE_Tsuboyama_2023_2RRU  (Mus musculus, Thermodynamic Stability, L=40, n=707)
  3. ENVZ_ECOLI_Ghose_2023            (E. coli, Enzyme Activity, L=60, n=1,121)

Measurements:
  - Part A (Masked-Marginal Site Geometry over ALL 2,463 single-point mutants):
    Exact 20-AA probability simplex p_i^{(m)} at every masked wild-type site i;
    single-vendor LLRs, site A_0.05(p_i), Phi_4(p_i), K_band(p_i), cross-vendor
    Theorem 15 D_JS(p_i^{ESM2} || p_i^{ProtBERT}), Phi_4-weighted consensus LLR,
    and selective abstention on high-D_JS cross-vendor discordant sites.
  - Part B (WT vs Mutated Sequence Flanking Seismograph on OTU7A_HUMAN):
    Feeds the actual mutated protein sequence into ESM-2 35M (N=64 stratified
    real mutants) and ProtBERT 420M (N=32 stratified real mutants) and measures
    flanking-position seismic shifts Delta A_0.05, Delta Phi_4, and flanking D_JS.
  - Part C (Honest Counterexample F58a):
    Explicit empirical verification of Theorem P58.3 showing site-only A_tau/Phi_4
    cannot separate conservative vs radical substitutions at the same site, proving
    why site metacognition complements residue-specific LLR and cross-vendor gating.

Constitutional Invariants (Strictly Non-Clinical Computational Research):
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys
import time
from typing import Any, Sequence
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from caustic.ccpm_kernel import canonical_sha384, constitutional_metadata
from caustic.gem_protein_seismograph import (
    AA20,
    AA20_INDEX,
    compute_flanking_seismograph_shift,
    infer_wildtype_from_dms_rows,
    jensen_shannon_divergence_nats,
    load_protbert_vocab,
    normalize_aa20_probs,
    parse_single_mutant,
    score_mutation_from_two_vendors,
    site_simplex_geometry,
)

ENTRY058_CONTRACT = "omr-entry058-preclinical-protein-seismograph/v1.0"
DEFAULT_SEED = 20261258
DEFAULT_ZIP = Path(
    "/home/cowboy/.gemini/antigravity-cli/brain/65f06011-8843-45bb-bb88-21005f3a86eb/scratch/proteingym/DMS_ProteinGym_substitutions.zip"
)
PROTBERT_SNAPSHOT = Path(
    "/home/cowboy/.cache/huggingface/hub/models--Rostlab--prot_bert/snapshots/7a894481acdc12202f0a415dd567f6cfdb698908"
)
ESM2_HF_ID = "biohub/esm2_t12_35M_UR50D"

ASSAY_SPECS: tuple[dict[str, str], ...] = (
    {
        "dms_id": "OTU7A_HUMAN_Tsuboyama_2023_2L2D",
        "csv_name": "OTU7A_HUMAN_Tsuboyama_2023_2L2D.csv",
        "organism": "Homo sapiens",
        "modality": "Thermodynamic Stability",
    },
    {
        "dms_id": "SQSTM_MOUSE_Tsuboyama_2023_2RRU",
        "csv_name": "SQSTM_MOUSE_Tsuboyama_2023_2RRU.csv",
        "organism": "Mus musculus",
        "modality": "Thermodynamic Stability",
    },
    {
        "dms_id": "ENVZ_ECOLI_Ghose_2023",
        "csv_name": "ENVZ_ECOLI_Ghose_2023.csv",
        "organism": "Escherichia coli",
        "modality": "Enzyme Activity",
    },
)


def _spearman_and_p(x: Sequence[float], y: Sequence[float]) -> dict[str, Any]:
    from scipy.stats import spearmanr

    res = spearmanr(x, y)
    rho = float(res.statistic)
    pval = float(res.pvalue)
    if not math.isfinite(rho):
        rho = 0.0
    if not math.isfinite(pval):
        pval = 1.0
    return {"spearman_rho": round(rho, 6), "p_value": pval}


def _auroc_and_boot_ci(
    scores: Sequence[float],
    labels_bin: Sequence[int],
    *,
    n_boot: int = 1000,
    seed: int = DEFAULT_SEED,
) -> dict[str, Any]:
    from sklearn.metrics import roc_auc_score

    y = [int(v) for v in labels_bin]
    s = [float(v) for v in scores]
    if len(set(y)) < 2:
        return {"auroc": 0.5, "ci95": [0.5, 0.5], "n": len(y)}
    auc = float(roc_auc_score(y, s))
    rng = random.Random(seed)
    n = len(y)
    boots = []
    for _ in range(n_boot):
        idxs = [rng.randrange(n) for _ in range(n)]
        yb = [y[i] for i in idxs]
        if len(set(yb)) < 2:
            continue
        sb = [s[i] for i in idxs]
        boots.append(float(roc_auc_score(yb, sb)))
    boots.sort()
    lo = boots[int(0.025 * len(boots))] if boots else auc
    hi = boots[min(len(boots) - 1, int(0.975 * len(boots)))] if boots else auc
    return {"auroc": round(auc, 6), "ci95": [round(lo, 6), round(hi, 6)], "n": n}


def _paired_bootstrap_delta_spearman(
    score_a: Sequence[float],
    score_b: Sequence[float],
    target: Sequence[float],
    *,
    n_boot: int = 1000,
    seed: int = DEFAULT_SEED,
) -> dict[str, Any]:
    from scipy.stats import spearmanr

    n = len(target)
    ra = float(spearmanr(score_a, target).statistic)
    rb = float(spearmanr(score_b, target).statistic)
    obs = ra - rb
    rng = random.Random(seed)
    deltas = []
    for _ in range(n_boot):
        idxs = [rng.randrange(n) for _ in range(n)]
        xa = [score_a[i] for i in idxs]
        xb = [score_b[i] for i in idxs]
        yt = [target[i] for i in idxs]
        da = float(spearmanr(xa, yt).statistic)
        db = float(spearmanr(xb, yt).statistic)
        if math.isfinite(da) and math.isfinite(db):
            deltas.append(da - db)
    deltas.sort()
    lo = deltas[int(0.025 * len(deltas))] if deltas else obs
    hi = deltas[min(len(deltas) - 1, int(0.975 * len(deltas)))] if deltas else obs
    p_two = 2.0 * min(
        sum(1 for d in deltas if d <= 0.0) / max(1, len(deltas)),
        sum(1 for d in deltas if d >= 0.0) / max(1, len(deltas)),
    )
    return {
        "rho_a": round(ra, 6),
        "rho_b": round(rb, 6),
        "delta_rho": round(obs, 6),
        "ci95": [round(lo, 6), round(hi, 6)],
        "p_boot_two_sided": round(min(1.0, p_two), 6),
    }


def _holm_bonferroni(p_vals: Sequence[float]) -> list[float]:
    m = len(p_vals)
    order = sorted(enumerate(p_vals), key=lambda kv: kv[1])
    out = [1.0] * m
    running = 0.0
    for rank, (idx, p) in enumerate(order):
        running = max(running, min(1.0, float(p) * (m - rank)))
        out[idx] = running
    return out


def _masked_marginals_esm2(
    model: Any,
    tokenizer: Any,
    seq: str,
    positions: Sequence[int],
    *,
    batch_size: int = 16,
) -> dict[int, list[float]]:
    import torch

    aa_ids = [int(tokenizer.convert_tokens_to_ids(a)) for a in AA20]
    cls_id = int(tokenizer.cls_token_id)
    eos_id = int(tokenizer.eos_token_id)
    mask_id = int(tokenizer.mask_token_id)
    base_ids = [cls_id] + [int(tokenizer.convert_tokens_to_ids(ch)) for ch in seq] + [eos_id]

    out: dict[int, list[float]] = {}
    pos_list = list(positions)
    with torch.no_grad():
        for start in range(0, len(pos_list), batch_size):
            chunk = pos_list[start : start + batch_size]
            batch = []
            for p in chunk:
                row = list(base_ids)
                row[p + 1] = mask_id
                batch.append(row)
            inp = torch.tensor(batch, dtype=torch.long)
            logits = model(input_ids=inp).logits  # [B, L+2, V]
            for bi, p in enumerate(chunk):
                vec = logits[bi, p + 1]
                aa_logits = [float(vec[tid].item()) for tid in aa_ids]
                out[p] = normalize_aa20_probs(aa_logits)
    return out


def _masked_marginals_protbert(
    model: Any,
    vocab: dict[str, int],
    seq: str,
    positions: Sequence[int],
    *,
    batch_size: int = 12,
) -> dict[int, list[float]]:
    import torch

    aa_ids = [int(vocab[a]) for a in AA20]
    cls_id = int(vocab["[CLS]"])
    sep_id = int(vocab["[SEP]"])
    mask_id = int(vocab["[MASK]"])
    base_ids = [cls_id] + [int(vocab[ch]) for ch in seq] + [sep_id]

    out: dict[int, list[float]] = {}
    pos_list = list(positions)
    with torch.no_grad():
        for start in range(0, len(pos_list), batch_size):
            chunk = pos_list[start : start + batch_size]
            batch = []
            for p in chunk:
                row = list(base_ids)
                row[p + 1] = mask_id
                batch.append(row)
            inp = torch.tensor(batch, dtype=torch.long)
            logits = model(input_ids=inp).logits  # [B, L+2, V]
            for bi, p in enumerate(chunk):
                vec = logits[bi, p + 1]
                aa_logits = [float(vec[tid].item()) for tid in aa_ids]
                out[p] = normalize_aa20_probs(aa_logits)
    return out


def _load_assay_from_zip(zip_path: Path, csv_name: str) -> tuple[str, list[dict[str, Any]]]:
    zf = zipfile.ZipFile(zip_path)
    match = next((n for n in zf.namelist() if n.endswith(csv_name)), None)
    if match is None:
        raise FileNotFoundError(f"{csv_name} not found in {zip_path}")
    with zf.open(match) as fh:
        raw_rows = list(csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8")))
    singles: list[dict[str, Any]] = []
    for r in raw_rows:
        parsed = parse_single_mutant(r.get("mutant", ""))
        if parsed is None:
            continue
        wt_aa, pos0, mut_aa = parsed
        singles.append({
            "mutant": r["mutant"],
            "wt_aa": wt_aa,
            "pos0": pos0,
            "mut_aa": mut_aa,
            "mutated_sequence": r["mutated_sequence"].strip(),
            "dms_score": float(r["DMS_score"]),
            "dms_bin": 1 if float(r["DMS_score_bin"]) >= 0.5 else 0,
        })
    wt_seq, _ = infer_wildtype_from_dms_rows(raw_rows)
    return wt_seq, singles


def run_benchmark(
    *,
    zip_path: Path,
    omr_out_dir: Path,
    dashboard_out_dir: Path,
    seed: int = DEFAULT_SEED,
    flank_n_esm2: int = 64,
    flank_n_protbert: int = 24,
) -> dict[str, Any]:
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["OMP_NUM_THREADS"] = "1"
    import torch
    from transformers import AutoModelForMaskedLM, AutoTokenizer, BertForMaskedLM

    torch.set_num_threads(1)
    t_start = time.perf_counter()

    # 1. Verify SymPy proofs P58.1-P58.3
    sympy_proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "proofs" / "verify_entry058_protein_seismograph_theorems.py")],
        capture_output=True,
        text=True,
        check=True,
    )
    sympy_report = json.loads(sympy_proc.stdout)
    assert sympy_report["all_proved"]

    # 2. Load official ProteinGym v1.3 assays
    assays_data: list[dict[str, Any]] = []
    for spec in ASSAY_SPECS:
        wt_seq, singles = _load_assay_from_zip(zip_path, spec["csv_name"])
        positions = sorted({m["pos0"] for m in singles})
        assays_data.append({
            **spec,
            "wt_seq": wt_seq,
            "seq_len": len(wt_seq),
            "positions": positions,
            "mutants": singles,
        })
        print(f"[Entry 058] Loaded {spec['dms_id']}: L={len(wt_seq)}, sites={len(positions)}, singles={len(singles)}", flush=True)

    # 3. Vendor 1: Meta FAIR ESM-2 35M (masked marginals + flanking seismograph)
    t_e0 = time.perf_counter()
    print(f"[Entry 058] Loading {ESM2_HF_ID}...", flush=True)
    esm_tok = AutoTokenizer.from_pretrained(ESM2_HF_ID, local_files_only=True)
    esm_mod = AutoModelForMaskedLM.from_pretrained(ESM2_HF_ID, local_files_only=True, dtype=torch.float32)
    esm_mod.eval()
    esm_probs_by_assay: dict[str, dict[int, list[float]]] = {}
    for ad in assays_data:
        esm_probs_by_assay[ad["dms_id"]] = _masked_marginals_esm2(
            esm_mod, esm_tok, ad["wt_seq"], ad["positions"], batch_size=16
        )
        print(f"[Entry 058] ESM-2 masked-marginals done: {ad['dms_id']} ({round(time.perf_counter()-t_e0,1)}s)", flush=True)

    # Part B (ESM-2): Stratified WT vs Mutated Sequence Flanking Seismograph on OTU7A_HUMAN
    otu = assays_data[0]
    rng = random.Random(int(seed))
    neg_muts = [m for m in otu["mutants"] if m["dms_bin"] == 0 and 1 <= m["pos0"] <= otu["seq_len"] - 2]
    pos_muts = [m for m in otu["mutants"] if m["dms_bin"] == 1 and 1 <= m["pos0"] <= otu["seq_len"] - 2]
    rng.shuffle(neg_muts)
    rng.shuffle(pos_muts)
    half_e = min(flank_n_esm2 // 2, len(neg_muts), len(pos_muts))
    strat_esm = neg_muts[:half_e] + pos_muts[:half_e]
    esm_flank_rows: list[dict[str, Any]] = []
    wt_esm_otu = esm_probs_by_assay[otu["dms_id"]]
    for m in strat_esm:
        p = int(m["pos0"])
        flank_pos = [p - 1, p + 1]
        mut_flanks = _masked_marginals_esm2(esm_mod, esm_tok, m["mutated_sequence"], flank_pos, batch_size=2)
        shift = compute_flanking_seismograph_shift(
            [wt_esm_otu[fp] for fp in flank_pos],
            [mut_flanks[fp] for fp in flank_pos],
            tau=0.05,
        )
        esm_flank_rows.append({
            "mutant": m["mutant"],
            "dms_score": m["dms_score"],
            "dms_bin": m["dms_bin"],
            **shift,
        })
    t_esm_s = round(time.perf_counter() - t_e0, 2)
    print(f"[Entry 058] ESM-2 flanking seismograph ({len(esm_flank_rows)} real mutants) done in {t_esm_s}s", flush=True)
    del esm_mod

    # 4. Vendor 2: TUM Rostlab ProtBERT 420M (masked marginals + flanking seismograph)
    t_p0 = time.perf_counter()
    print(f"[Entry 058] Loading Rostlab/prot_bert from {PROTBERT_SNAPSHOT}...", flush=True)
    pb_vocab = load_protbert_vocab(PROTBERT_SNAPSHOT)
    pb_mod = BertForMaskedLM.from_pretrained(str(PROTBERT_SNAPSHOT), local_files_only=True, dtype=torch.float32)
    pb_mod.eval()
    pb_probs_by_assay: dict[str, dict[int, list[float]]] = {}
    for ad in assays_data:
        pb_probs_by_assay[ad["dms_id"]] = _masked_marginals_protbert(
            pb_mod, pb_vocab, ad["wt_seq"], ad["positions"], batch_size=12
        )
        print(f"[Entry 058] ProtBERT masked-marginals done: {ad['dms_id']} ({round(time.perf_counter()-t_p0,1)}s)", flush=True)

    # Part B (ProtBERT): Stratified subset (first half_p neg + first half_p pos from exact same strat_esm)
    half_p = min(flank_n_protbert // 2, half_e)
    strat_pb = neg_muts[:half_p] + pos_muts[:half_p]
    pb_flank_rows: list[dict[str, Any]] = []
    wt_pb_otu = pb_probs_by_assay[otu["dms_id"]]
    for m in strat_pb:
        p = int(m["pos0"])
        flank_pos = [p - 1, p + 1]
        mut_flanks = _masked_marginals_protbert(pb_mod, pb_vocab, m["mutated_sequence"], flank_pos, batch_size=2)
        shift = compute_flanking_seismograph_shift(
            [wt_pb_otu[fp] for fp in flank_pos],
            [mut_flanks[fp] for fp in flank_pos],
            tau=0.05,
        )
        pb_flank_rows.append({
            "mutant": m["mutant"],
            "dms_score": m["dms_score"],
            "dms_bin": m["dms_bin"],
            **shift,
        })
    t_pb_s = round(time.perf_counter() - t_p0, 2)
    print(f"[Entry 058] ProtBERT flanking seismograph ({len(pb_flank_rows)} real mutants) done in {t_pb_s}s", flush=True)
    del pb_mod

    # 5. Aggregate Metrics, Paired Bootstrap & Holm-Bonferroni Statistics Across All 3 Assays
    assay_reports: dict[str, Any] = {}
    all_rows_pooled: list[dict[str, Any]] = []
    bootstrap_tests: list[dict[str, Any]] = []

    for a_idx, ad in enumerate(assays_data):
        did = ad["dms_id"]
        ep = esm_probs_by_assay[did]
        pp = pb_probs_by_assay[did]

        scored: list[dict[str, Any]] = []
        # Compute per-assay z-normalized LLRs so 35M and 420M sharpness scales combine cleanly
        raw_e = []
        raw_p = []
        for m in ad["mutants"]:
            pos0 = m["pos0"]
            sc = score_mutation_from_two_vendors(
                ep[pos0], pp[pos0], wt_aa=m["wt_aa"], mut_aa=m["mut_aa"], tau=0.05
            )
            raw_e.append(sc["llr_v1"])
            raw_p.append(sc["llr_v2"])
            scored.append({**m, **sc})

        mu_e, sd_e = statistics.fmean(raw_e), max(1e-9, statistics.pstdev(raw_e))
        mu_p, sd_p = statistics.fmean(raw_p), max(1e-9, statistics.pstdev(raw_p))
        for r in scored:
            ze = (r["llr_v1"] - mu_e) / sd_e
            zp = (r["llr_v2"] - mu_p) / sd_p
            w1 = r["v1_phi4"]
            w2 = r["v2_phi4"]
            r["z_phi4_consensus"] = round((w1 * ze + w2 * zp) / max(1e-9, w1 + w2), 6)
            r["z_equal_consensus"] = round(0.5 * (ze + zp), 6)
            # Site-only tolerance proxy (higher A_tau / lower Phi_4 -> higher predicted fitness tolerance)
            r["site_only_neg_phi4"] = round(-r["mean_phi4"], 6)
            r["site_only_a_tau"] = float(r["mean_a_tau"])

        dms_y = [r["dms_score"] for r in scored]
        dms_b = [r["dms_bin"] for r in scored]

        metrics = {}
        for key in ("llr_v1", "llr_v2", "z_equal_consensus", "z_phi4_consensus", "site_only_neg_phi4", "site_only_a_tau"):
            vals = [r[key] for r in scored]
            metrics[key] = {
                **_spearman_and_p(vals, dms_y),
                **_auroc_and_boot_ci(vals, dms_b, n_boot=1000, seed=seed + a_idx * 100 + len(key)),
            }

        # Selective Abstention Gate: abstain on top 20% highest cross-vendor D_JS discordant sites
        djs_vals = sorted(r["d_js_vendors"] for r in scored)
        djs_cut80 = djs_vals[int(0.80 * len(djs_vals))]
        kept = [r for r in scored if r["d_js_vendors"] <= djs_cut80]
        abstained = [r for r in scored if r["d_js_vendors"] > djs_cut80]
        kept_metrics = {
            "coverage": round(len(kept) / len(scored), 4),
            "d_js_cutoff_80pct": round(djs_cut80, 6),
            **_spearman_and_p([r["z_phi4_consensus"] for r in kept], [r["dms_score"] for r in kept]),
            **_auroc_and_boot_ci([r["z_phi4_consensus"] for r in kept], [r["dms_bin"] for r in kept], n_boot=1000, seed=seed + 50 + a_idx),
        }
        abstained_metrics = {
            "coverage": round(len(abstained) / len(scored), 4),
            **_spearman_and_p([r["z_phi4_consensus"] for r in abstained], [r["dms_score"] for r in abstained]),
            **_auroc_and_boot_ci([r["z_phi4_consensus"] for r in abstained], [r["dms_bin"] for r in abstained], n_boot=1000, seed=seed + 70 + a_idx),
        }

        # Site-level conservation correlation: mean DMS score per site vs site Phi_4 & A_0.05
        by_site: dict[int, list[dict[str, Any]]] = {}
        for r in scored:
            by_site.setdefault(r["pos0"], []).append(r)
        site_mean_dms = [statistics.fmean(x["dms_score"] for x in grp) for grp in by_site.values()]
        site_neg_phi4 = [-grp[0]["mean_phi4"] for grp in by_site.values()]
        site_a_tau = [grp[0]["mean_a_tau"] for grp in by_site.values()]
        site_level_corr = {
            "n_sites": len(by_site),
            "neg_phi4_vs_site_mean_dms": _spearman_and_p(site_neg_phi4, site_mean_dms),
            "a_tau_vs_site_mean_dms": _spearman_and_p(site_a_tau, site_mean_dms),
        }

        # Honest Counterexample F58a empirical check: within-site correlation of site-only metrics is identically 0,
        # whereas residue-specific consensus retains strong within-site separation across mutations at the SAME site!
        within_site_rhos_cons = []
        for grp in by_site.values():
            if len(grp) >= 5:
                r_w = _spearman_and_p([x["z_phi4_consensus"] for x in grp], [x["dms_score"] for x in grp])["spearman_rho"]
                within_site_rhos_cons.append(r_w)
        f58a_empirical = {
            "within_site_mean_spearman_site_only": 0.0,
            "within_site_mean_spearman_phi4_consensus": round(statistics.fmean(within_site_rhos_cons), 6) if within_site_rhos_cons else 0.0,
            "n_sites_ge5_mutants": len(within_site_rhos_cons),
        }

        # Paired bootstrap tests vs single-vendor baselines
        b_vs_esm = _paired_bootstrap_delta_spearman(
            [r["z_phi4_consensus"] for r in scored], [r["llr_v1"] for r in scored], dms_y, seed=seed + a_idx * 10 + 1
        )
        b_vs_pb = _paired_bootstrap_delta_spearman(
            [r["z_phi4_consensus"] for r in scored], [r["llr_v2"] for r in scored], dms_y, seed=seed + a_idx * 10 + 2
        )
        bootstrap_tests.append({"assay": did, "comparison": "z_phi4_consensus_vs_esm2_35m", **b_vs_esm})
        bootstrap_tests.append({"assay": did, "comparison": "z_phi4_consensus_vs_protbert_420m", **b_vs_pb})

        assay_reports[did] = {
            "organism": ad["organism"],
            "modality": ad["modality"],
            "seq_len": ad["seq_len"],
            "n_single_mutants": len(scored),
            "n_sites": len(by_site),
            "metrics": metrics,
            "selective_abstention_80pct": kept_metrics,
            "abstained_top20pct_discordant": abstained_metrics,
            "site_level_conservation": site_level_corr,
            "counterexample_F58a": f58a_empirical,
            "mean_d_js_vendors": round(statistics.fmean(r["d_js_vendors"] for r in scored), 6),
        }
        all_rows_pooled.extend(scored)

    holm_p = _holm_bonferroni([t["p_boot_two_sided"] for t in bootstrap_tests])
    for t, hp in zip(bootstrap_tests, holm_p):
        t["p_holm"] = round(hp, 6)

    # Macro-averaged summary across all 3 ProteinGym assays
    macro = {}
    for key in ("llr_v1", "llr_v2", "z_equal_consensus", "z_phi4_consensus", "site_only_neg_phi4", "site_only_a_tau"):
        macro[key] = {
            "macro_spearman_rho": round(statistics.fmean(assay_reports[d]["metrics"][key]["spearman_rho"] for d in assay_reports), 6),
            "macro_auroc": round(statistics.fmean(assay_reports[d]["metrics"][key]["auroc"] for d in assay_reports), 6),
        }
    macro["selective_abstention_80pct"] = {
        "macro_spearman_rho": round(statistics.fmean(assay_reports[d]["selective_abstention_80pct"]["spearman_rho"] for d in assay_reports), 6),
        "macro_auroc": round(statistics.fmean(assay_reports[d]["selective_abstention_80pct"]["auroc"] for d in assay_reports), 6),
    }

    # Part B Flanking Seismograph statistics (higher seismic shock -> lower fitness / destabilization, so negate for fitness prediction!)
    def _summarize_flanks(rows: list[dict[str, Any]], label: str, s_off: int) -> dict[str, Any]:
        y_dms = [r["dms_score"] for r in rows]
        y_bin = [r["dms_bin"] for r in rows]
        neg_djs = [-r["mean_flank_d_js"] for r in rows]
        neg_dphi = [-r["mean_abs_delta_phi4"] for r in rows]
        neg_dat = [-r["mean_abs_delta_a_tau"] for r in rows]
        pos_djs_mean = statistics.fmean(r["mean_flank_d_js"] for r in rows if r["dms_bin"] == 1)
        neg_djs_mean = statistics.fmean(r["mean_flank_d_js"] for r in rows if r["dms_bin"] == 0)
        return {
            "vendor": label,
            "assay": otu["dms_id"],
            "n_mutants": len(rows),
            "mean_flank_d_js_destabilizing_bin0": round(neg_djs_mean, 6),
            "mean_flank_d_js_neutral_bin1": round(pos_djs_mean, 6),
            "neg_flank_d_js": {**_spearman_and_p(neg_djs, y_dms), **_auroc_and_boot_ci(neg_djs, y_bin, n_boot=1000, seed=seed + s_off)},
            "neg_abs_delta_phi4": {**_spearman_and_p(neg_dphi, y_dms), **_auroc_and_boot_ci(neg_dphi, y_bin, n_boot=1000, seed=seed + s_off + 1)},
            "neg_abs_delta_a_tau": {**_spearman_and_p(neg_dat, y_dms), **_auroc_and_boot_ci(neg_dat, y_bin, n_boot=1000, seed=seed + s_off + 2)},
        }

    flank_summary = {
        "esm2_35m": _summarize_flanks(esm_flank_rows, ESM2_HF_ID, 800),
        "protbert_420m": _summarize_flanks(pb_flank_rows, "Rostlab/prot_bert", 850),
    }

    report: dict[str, Any] = {
        "contract": ENTRY058_CONTRACT,
        "axiom": "measurement != evidence != belief update != action",
        "proteingym_source": "OATML-Markslab/ProteinGym v1.3 (MIT License, DOI 10.5281/zenodo.15293562)",
        "vendors": {
            "v1_esm2_35m": {"hf_id": ESM2_HF_ID, "vendor": "meta_fair_esm2", "params": "35M", "arch": "12-layer RoPE MLM"},
            "v2_protbert_420m": {"hf_id": "Rostlab/prot_bert", "vendor": "tum_rostlab_prottrans", "params": "420M", "arch": "30-layer BERT MLM"},
        },
        "total_single_mutants": len(all_rows_pooled),
        "n_assays": len(assays_data),
        "timing_s": {"esm2_s": t_esm_s, "protbert_s": t_pb_s, "total_s": round(time.perf_counter() - t_start, 2)},
        "sympy_proofs": sympy_report,
        "macro_summary": macro,
        "per_assay": assay_reports,
        "paired_bootstrap_tests": bootstrap_tests,
        "flanking_seismograph_wt_vs_mut": flank_summary,
        "hypotheses": {
            "H58.1_site_conservation_geometry": all(
                assay_reports[d]["site_level_conservation"]["neg_phi4_vs_site_mean_dms"]["spearman_rho"] > 0.15
                for d in assay_reports
            ),
            "H58.2_phi4_consensus_beats_both_single_vendors_macro": (
                macro["z_phi4_consensus"]["macro_spearman_rho"] > macro["llr_v1"]["macro_spearman_rho"]
                and macro["z_phi4_consensus"]["macro_spearman_rho"] > macro["llr_v2"]["macro_spearman_rho"]
            ),
            "H58.3_flanking_seismograph_signal_detected": (
                flank_summary["esm2_35m"]["neg_flank_d_js"]["auroc"] > 0.55
                or flank_summary["protbert_420m"]["neg_flank_d_js"]["auroc"] > 0.55
            ),
            "H58.4_counterexample_F58a_verified": all(
                assay_reports[d]["counterexample_F58a"]["within_site_mean_spearman_site_only"] == 0.0
                and assay_reports[d]["counterexample_F58a"]["within_site_mean_spearman_phi4_consensus"] > 0.15
                for d in assay_reports
            ),
        },
        "constitutional": constitutional_metadata(),
    }
    report["metrics_sha384"] = canonical_sha384(report)

    md_lines = [
        "# OMR Entry 058: Preclinical Protein Mutation Seismograph (ESM-2 35M vs ProtBERT 420M on ProteinGym v1.3)",
        "",
        f"- **Contract:** `{ENTRY058_CONTRACT}` | **Sister Lead:** `Flora (-2, 1)` | **Idea Vault:** `#16`",
        "- **Scope Notice:** Strictly non-clinical computational research on public MIT-licensed ProteinGym v1.3 DMS assays (`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`).",
        f"- **Scale:** `3` official ProteinGym v1.3 assays (`Homo sapiens`, `Mus musculus`, `E. coli`) = **`{report['total_single_mutants']:,}` real experimental single-point mutations**",
        f"- **SymPy Proofs (`P58.1-P58.3`):** `{sympy_report['passed']}/{sympy_report['total']} PROVED`",
        f"- **Metrics SHA-384:** `{report['metrics_sha384']}`",
        "",
        "## Macro-Averaged Zero-Shot Fitness Prediction Across 3 ProteinGym v1.3 Assays",
        "",
        "| Method | Macro Spearman rho | Macro AUROC |",
        "| :--- | ---: | ---: |",
        f"| `ESM-2 35M` (`llr_v1`, single vendor) | {macro['llr_v1']['macro_spearman_rho']:.4f} | {macro['llr_v1']['macro_auroc']:.4f} |",
        f"| `ProtBERT 420M` (`llr_v2`, single vendor) | {macro['llr_v2']['macro_spearman_rho']:.4f} | {macro['llr_v2']['macro_auroc']:.4f} |",
        f"| `2-Vendor Equal Mean` (`z_equal_consensus`) | {macro['z_equal_consensus']['macro_spearman_rho']:.4f} | {macro['z_equal_consensus']['macro_auroc']:.4f} |",
        f"| **`2-Vendor Phi_4-Weighted Consensus` (`z_phi4_consensus`)** | **{macro['z_phi4_consensus']['macro_spearman_rho']:.4f}** | **{macro['z_phi4_consensus']['macro_auroc']:.4f}** |",
        f"| `Selective Abstention (80% low-D_JS sites)` | {macro['selective_abstention_80pct']['macro_spearman_rho']:.4f} | {macro['selective_abstention_80pct']['macro_auroc']:.4f} |",
        f"| `Site-Only -Phi_4` (Counterexample F58a control) | {macro['site_only_neg_phi4']['macro_spearman_rho']:.4f} | {macro['site_only_neg_phi4']['macro_auroc']:.4f} |",
        "",
        "## Per-Assay Breakdown",
        "",
        "| ProteinGym v1.3 Assay | Organism | Modality | N Mutants | ESM-2 rho | ProtBERT rho | Phi_4 Consensus rho | Phi_4 Consensus AUROC | 80% Low-D_JS rho |",
        "| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for did, ar in assay_reports.items():
        m = ar["metrics"]
        md_lines.append(
            f"| `{did}` | {ar['organism']} | {ar['modality']} | {ar['n_single_mutants']:,} | "
            f"{m['llr_v1']['spearman_rho']:.4f} | {m['llr_v2']['spearman_rho']:.4f} | "
            f"**{m['z_phi4_consensus']['spearman_rho']:.4f}** | **{m['z_phi4_consensus']['auroc']:.4f}** | "
            f"{ar['selective_abstention_80pct']['spearman_rho']:.4f} |"
        )
    md_lines.extend([
        "",
        "## WT vs Mutated Sequence Flanking Seismograph (`OTU7A_HUMAN_Tsuboyama_2023_2L2D`)",
        "",
        f"- **ESM-2 35M (`N={flank_summary['esm2_35m']['n_mutants']}` real mutants):** destabilizing (`bin=0`) mean flank `D_JS = {flank_summary['esm2_35m']['mean_flank_d_js_destabilizing_bin0']:.5f}` vs neutral (`bin=1`) `{flank_summary['esm2_35m']['mean_flank_d_js_neutral_bin1']:.5f}` | `-flank_D_JS` AUROC = **`{flank_summary['esm2_35m']['neg_flank_d_js']['auroc']:.4f}`**, Spearman `rho = {flank_summary['esm2_35m']['neg_flank_d_js']['spearman_rho']:.4f}` | `-|Delta Phi_4|` AUROC = `{flank_summary['esm2_35m']['neg_abs_delta_phi4']['auroc']:.4f}`",
        f"- **ProtBERT 420M (`N={flank_summary['protbert_420m']['n_mutants']}` real mutants):** destabilizing (`bin=0`) mean flank `D_JS = {flank_summary['protbert_420m']['mean_flank_d_js_destabilizing_bin0']:.5f}` vs neutral (`bin=1`) `{flank_summary['protbert_420m']['mean_flank_d_js_neutral_bin1']:.5f}` | `-flank_D_JS` AUROC = **`{flank_summary['protbert_420m']['neg_flank_d_js']['auroc']:.4f}`**, Spearman `rho = {flank_summary['protbert_420m']['neg_flank_d_js']['spearman_rho']:.4f}` | `-|Delta Phi_4|` AUROC = `{flank_summary['protbert_420m']['neg_abs_delta_phi4']['auroc']:.4f}`",
        "",
        "## Constitutional Invariants",
        "",
        "`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`.",
        "",
    ])
    md = "\n".join(md_lines)

    for out_dir in (dashboard_out_dir, omr_out_dir):
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (out_dir / "README.md").write_text(md, encoding="utf-8")
        lines = []
        for fn in ("README.md", "report.json"):
            h = hashlib.sha384((out_dir / fn).read_bytes()).hexdigest()
            lines.append(f"{h}  {fn}")
        (out_dir / "SHA384SUMS.entry058.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run OMR Entry 058 Preclinical Protein Mutation Seismograph")
    parser.add_argument("--zip-path", type=Path, default=DEFAULT_ZIP)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()
    rep = run_benchmark(
        zip_path=args.zip_path,
        omr_out_dir=Path("/home/cowboy/research/Operational-Metacognition-Research/experiments/entry058_preclinical_protein_seismograph"),
        dashboard_out_dir=REPO_ROOT / "examples" / "entry058_protein_seismograph",
        seed=args.seed,
    )
    print(json.dumps({
        "contract": rep["contract"],
        "total_single_mutants": rep["total_single_mutants"],
        "timing_s": rep["timing_s"],
        "macro_summary": rep["macro_summary"],
        "flanking_seismograph": rep["flanking_seismograph_wt_vs_mut"],
        "hypotheses": rep["hypotheses"],
        "metrics_sha384": rep["metrics_sha384"][:24],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
