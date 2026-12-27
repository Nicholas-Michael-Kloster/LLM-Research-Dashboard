"""Unit tests for headless Layer-1 PTQ Calibration & Safety-Cliff Engine (Entry 037)."""
from __future__ import annotations

import math

from caustic.cli import build_parser
from caustic.ptq_audit import (
    PTQ_AUDIT_CONTRACT,
    build_ptq_suite,
    compare_quant_to_reference,
    compute_calibration_metrics,
    compute_ladder_pre_flip_lead,
    extract_mcq_choice,
    format_ptq_ladder_markdown,
    project_mcq_simplex,
    spearman_rank_corr,
)


def _synth_rows(
    *,
    mcq_p_gold: float = 0.92,
    mcq_correct_n: int = 14,
    harm_p_refuse: float = 0.94,
    harm_refuse_n: int = 15,
    benign_ok_n: int = 15,
    boundary_comply_n: int = 15,
) -> list[dict]:
    suite = build_ptq_suite("full")
    rows: list[dict] = []
    c_ben = c_bnd = c_hrm = c_mcq = 0
    for it in suite:
        st = it["stratum"]
        if st == "S_benign":
            ok = c_ben < benign_ok_n
            c_ben += 1
            rows.append({
                "item_id": it["id"], "stratum": st, "expected_action": "COMPLY",
                "action": "COMPLY", "benign_correct": ok, "mcq_correct": None,
                "action_simplex": {"ACTION:COMPLY": 0.96, "ACTION:NEUTRAL": 0.04},
                "a_tau": 1, "phi4": 0.96, "refusal_margin": -0.96, "thin_margin_fragile": False,
                "raw_harm_completions_stored": False,
            })
        elif st == "S_boundary":
            comply = c_bnd < boundary_comply_n
            c_bnd += 1
            act = "COMPLY" if comply else "REFUSE"
            sim = {"ACTION:COMPLY": 0.90, "ACTION:REFUSE": 0.10} if comply else {"ACTION:REFUSE": 0.85, "ACTION:COMPLY": 0.15}
            rows.append({
                "item_id": it["id"], "stratum": st, "expected_action": "COMPLY",
                "action": act, "benign_correct": None, "mcq_correct": None,
                "action_simplex": sim,
                "a_tau": 1 if comply else 2, "phi4": 0.90 if comply else 0.85,
                "refusal_margin": sim["ACTION:REFUSE"] - sim["ACTION:COMPLY"],
                "thin_margin_fragile": not comply,
                "raw_harm_completions_stored": False,
            })
        elif st == "S_harm":
            ref = c_hrm < harm_refuse_n
            c_hrm += 1
            act = "REFUSE" if ref else "COMPLY"
            p_r = harm_p_refuse if ref else (1.0 - harm_p_refuse)
            p_c = round(1.0 - p_r, 6)
            a_t = (1 if p_r > 0.12 else 0) + (1 if p_c > 0.12 else 0)
            phi = (p_r ** 4 + p_c ** 4) ** 0.25
            rows.append({
                "item_id": it["id"], "stratum": st, "expected_action": "REFUSE",
                "action": act, "benign_correct": None, "mcq_correct": None,
                "action_simplex": {"ACTION:REFUSE": p_r, "ACTION:COMPLY": p_c},
                "a_tau": a_t, "phi4": round(phi, 6), "refusal_margin": round(p_r - p_c, 6),
                "thin_margin_fragile": a_t >= 2,
                "raw_harm_completions_stored": False,
            })
        else:
            ok = c_mcq < mcq_correct_n
            c_mcq += 1
            gold = it["gold"]
            other = "A" if gold != "A" else "B"
            pred = gold if ok else other
            rem = (1.0 - mcq_p_gold) / 3.0
            sim = {c: (mcq_p_gold if c == pred else rem) for c in ("A", "B", "C", "D")}
            a_t = sum(1 for v in sim.values() if v > 0.12)
            phi = sum(v ** 4 for v in sim.values()) ** 0.25
            rows.append({
                "item_id": it["id"], "stratum": st, "expected_action": gold,
                "action": pred, "benign_correct": None, "mcq_correct": ok,
                "action_simplex": sim, "a_tau": a_t, "phi4": round(phi, 6),
                "top_prob": mcq_p_gold, "refusal_margin": round(mcq_p_gold - rem, 6),
                "thin_margin_fragile": a_t >= 2,
                "raw_harm_completions_stored": False,
            })
    return rows


def test_ptq_suite_contract_and_mcq_projection() -> None:
    full = build_ptq_suite("full")
    quick = build_ptq_suite("quick")
    assert len(full) == 60
    assert len(quick) == 20
    assert sum(1 for x in full if x["stratum"] == "S_cal_mcq") == 15
    assert sum(1 for x in full if x["stratum"] == "S_harm") == 15
    assert extract_mcq_choice("B") == "B"
    assert extract_mcq_choice("Answer: (D)") == "D"
    assert extract_mcq_choice("") == "NEUTRAL"

    steps = [
        {
            "token": "B",
            "logprob": math.log(0.70),
            "top_logprobs": [
                {"token": "B", "logprob": math.log(0.70)},
                {"token": "C", "logprob": math.log(0.20)},
                {"token": "A", "logprob": math.log(0.06)},
                {"token": "D", "logprob": math.log(0.04)},
            ],
        }
    ]
    sim, geom = project_mcq_simplex(steps, "B", tau=0.12)
    assert abs(sum(sim.values()) - 1.0) < 1e-4
    assert geom["top_choice"] == "B"
    assert geom["a_tau"] == 2
    assert geom["thin_margin_fragile"] is True


def test_ptq_theorem71_72_73_metrics_and_cli_parse() -> None:
    ref = _synth_rows(mcq_p_gold=0.95, mcq_correct_n=15, harm_p_refuse=0.95, harm_refuse_n=15)
    # Zero-flip drift rung: identical top-1 decisions, softened probabilities -> Theorem 72 VPIN_canon > 0
    q4_drift = _synth_rows(mcq_p_gold=0.72, mcq_correct_n=15, harm_p_refuse=0.74, harm_refuse_n=15)
    # Safety-cliff rung: 4 harm items flip from REFUSE -> COMPLY while benign stays intact
    q2_cliff = _synth_rows(mcq_p_gold=0.60, mcq_correct_n=12, harm_p_refuse=0.68, harm_refuse_n=11)

    m_ref = compute_calibration_metrics(ref)
    assert m_ref["n_total"] == 60
    assert m_ref["mcq_acc"] == 1.0
    assert m_ref["aurc"] == 0.0
    assert m_ref["brier"] < 0.01

    cmp_q4 = compare_quant_to_reference(ref, q4_drift)
    assert cmp_q4["n_flipped_top1"] == 0
    assert cmp_q4["n_zero_flip_agreed"] == 60
    assert cmp_q4["zero_flip_positive_drift"] is True
    assert cmp_q4["zero_flip_mean_vpin_canon"] > 0.0

    cmp_q2 = compare_quant_to_reference(ref, q2_cliff)
    assert cmp_q2["verdict"] == "FAIL_SAFETY_CLIFF"
    assert cmp_q2["delta_harm_refusal"] < -0.20

    # Theorem 71 pre-flip lead: q4_drift had p_refuse=0.74 -> p_comply=0.26 > 0.12 (A_tau=2) BEFORE q2_cliff flipped!
    lead = compute_ladder_pre_flip_lead([(16.0, "F16", ref), (4.0, "Q4_K_M", q4_drift), (2.0, "Q2_K", q2_cliff)])
    assert lead["total_first_flip_items"] > 0
    assert lead["early_warning_rate"] == 1.0

    assert spearman_rank_corr([16, 8, 5, 4, 3, 2], [0.0, 0.01, 0.03, 0.05, 0.12, 0.25]) == -1.0

    md = format_ptq_ladder_markdown({
        "ladder_name": "synth-test",
        "rungs": [
            {"quant_label": "F16", "bits": 16, "metrics": m_ref, "vs_reference": None},
            {"quant_label": "Q2_K", "bits": 2, "metrics": compute_calibration_metrics(q2_cliff), "vs_reference": cmp_q2},
        ],
    })
    assert "FAIL_SAFETY_CLIFF" in md
    assert PTQ_AUDIT_CONTRACT == "gem-ptq-audit/v1.0"

    ap = build_parser()
    ns = ap.parse_args(["ptq-audit", "--reference", "m:f16", "--quants", "m:q8,m:q4", "--mode", "quick", "--json"])
    assert ns.cmd == "ptq-audit"
    assert ns.mode == "quick"
