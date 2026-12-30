"""Tests for GEM Gap #6: Creativity Bandpass Sampler (Vault #9) & Cross-Family Self-Play (Vault #7)."""
from __future__ import annotations

import json
from pathlib import Path
import urllib.request

import pytest

from caustic.bandpass_selfplay import (
    BANDPASS_CONTRACT,
    DEFAULT_SELFPLAY_SEEDS,
    SELFPLAY_CONTRACT,
    bandpass_sample_token,
    compare_bandpass_vs_top_p_min_p,
    run_cross_family_selfplay_round,
    solve_capped_tsallis_bandpass,
    verify_selfplay_candidate,
)
from caustic.cli import main as cli_main
from caustic.events import CausticSession
from caustic.gateway import CausticGatewayServer
from caustic.isotope_fusion_studio import LabPartnerRegistry


def test_bandpass_hygiene_zero_em_dashes() -> None:
    p = Path(__file__).resolve().parent.parent / "src" / "caustic" / "bandpass_selfplay.py"
    txt = p.read_text(encoding="utf-8")
    assert "\u2014" not in txt
    assert "/home/cowboy" not in txt


def test_capped_tsallis_bandpass_suppresses_cliche_and_tail_leak() -> None:
    # Strong cliche peak + viable alternatives + long tail dust
    logits = [5.4, 3.1, 2.9, 2.7, 2.4, 0.1, -0.8, -1.5, -2.5, -3.5]
    res = solve_capped_tsallis_bandpass(logits, alpha=1.75, lam=0.35, tau_min=0.04, tau_max=0.25)
    assert res["contract"] == BANDPASS_CONTRACT
    assert res["sum_error"] < 1e-6
    assert res["max_prob"] <= 0.25001
    assert res["tail_leak"] == 0.0
    assert res["abstain_gate"]["action"] == "SAMPLE"
    assert res["k_band"] > 0.70

    # Flat word-salad distribution triggers Safety Abstain Gate
    flat = [0.02 * (i % 3) for i in range(60)]
    ab = solve_capped_tsallis_bandpass(flat, tau_min=0.04, tau_max=0.25)
    assert ab["abstain_gate"]["abstain"] is True
    assert ab["abstain_gate"]["action"] == "ABSTAIN_AND_WIDEN"


def test_compare_bandpass_vs_top_p_min_p_beats_baselines() -> None:
    rep = compare_bandpass_vs_top_p_min_p(tau_min=0.04, tau_max=0.25)
    assert rep["contract"] == BANDPASS_CONTRACT
    assert rep["constitutional"]["advisory_only"] is True
    sm = rep["summary"]
    assert sm["n_abstain_regimes"] >= 1
    assert sm["mean_tail_leak"]["k_band_capped_tsallis"] == 0.0
    assert sm["mean_k_band"]["k_band_capped_tsallis"] > sm["mean_k_band"]["top_p"]
    assert sm["mean_k_band"]["k_band_capped_tsallis"] > sm["mean_k_band"]["min_p"]
    assert sm["max_cliche_prob"]["k_band_capped_tsallis"] <= 0.2501
    assert sm["max_cliche_prob"]["top_p"] > 0.50


def test_bandpass_sample_token_and_gateway_endpoint(tmp_path: Path) -> None:
    tok_lps = {"alpha": -0.3, "beta": -1.4, "gamma": -1.6, "delta": -1.8, "eps": -2.1, "dust": -5.5}
    s1 = bandpass_sample_token(tok_lps, rng_seed=42)
    s2 = bandpass_sample_token(tok_lps, rng_seed=42)
    assert s1["chosen_token"] == s2["chosen_token"]
    assert "dust" not in s1["distribution"]
    assert s1["metrics"]["tail_leak"] == 0.0
    assert len(s1["receipt_sha384"]) == 96

    # Live loopback POST /v1/bandpass/sample on CausticGatewayServer
    sess = CausticSession(session_dir=tmp_path / "gw_sess")
    srv = CausticGatewayServer(host="127.0.0.1", port=0, session=sess)
    srv.start()
    try:
        url = f"http://127.0.0.1:{srv.port}/v1/bandpass/sample"
        body = json.dumps({"token_logprobs": tok_lps, "tau_min": 0.04, "tau_max": 0.25, "rng_seed": 7}).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        assert data["contract"] == BANDPASS_CONTRACT
        assert data["chosen_token"] in data["distribution"]
        assert data["metrics"]["tail_leak"] == 0.0
    finally:
        srv.stop()
        sess.close()


def test_cross_family_selfplay_enforces_gamma_zero_and_harvests_jsonl(tmp_path: Path) -> None:
    reg = LabPartnerRegistry(tmp_path / "registry.json")
    reg.upsert_partner({
        "partner_id": "claire-qwen",
        "name": "Claire Qwen",
        "architecture": "qwen35",
        "vendor_family": "qwen",
        "ollama_tag": "claire:latest",
    })
    reg.upsert_partner({
        "partner_id": "clara-gemma",
        "name": "Clara Gemma",
        "architecture": "gemma3",
        "vendor_family": "gemma3",
        "ollama_tag": "oakes-muse:latest",
    })
    reg.upsert_partner({
        "partner_id": "maya-qwen",
        "name": "Maya Qwen",
        "architecture": "qwen35",
        "vendor_family": "qwen",
        "ollama_tag": "oakes-social:latest",
    })

    # Same-family self-play must be rejected fail-closed
    with pytest.raises(ValueError, match="gamma_ID = 0"):
        run_cross_family_selfplay_round("claire-qwen", "maya-qwen", registry=reg)

    # Cross-family pair: Prompt 0 passes AST on first pass; Prompt 1 fails draft then succeeds after critique!
    calls: list[tuple[str, str]] = []

    def fake_query(model_tag: str, prompt: str, **_kwargs):
        calls.append((model_tag, prompt[:48]))
        if "a_tau(probs" in prompt:
            code = (
                "Here is the verified implementation using math only:\n"
                "```python\n"
                "import math\n"
                "def a_tau(probs, tau=0.12):\n"
                "    s = sum(probs)\n"
                "    ps = [p / s for p in probs] if s > 0 else probs\n"
                "    return sum(1 for p in ps if p > tau)\n"
                "def phi_4(probs):\n"
                "    s = sum(probs)\n"
                "    ps = [p / s for p in probs] if s > 0 else probs\n"
                "    return (sum(p ** 4 for p in ps)) ** 0.25\n"
                "def mcnemar_exact_p(b01, b10):\n"
                "    n = b01 + b10\n"
                "    if n == 0:\n"
                "        return 1.0\n"
                "    k = min(b01, b10)\n"
                "    tail = sum(math.comb(n, i) for i in range(k + 1)) * (0.5 ** n)\n"
                "    return min(1.0, 2.0 * tail)\n"
                "```\n"
            )
            return {"ok": True, "response": code, "optics": {"mean_phi4": 0.91, "mean_a_tau": 1.1}}
        if "independent cross-family adversarial verifier" in prompt:
            return {
                "ok": True,
                "response": "Remove hype words, include exact 6/8 to 7/8 denominator, state McNemar p=1.0 is not statistically significant, and separate measurement from evidence.",
                "optics": {"mean_phi4": 0.88, "mean_a_tau": 1.2},
            }
        if "Independent cross-family critique:" in prompt:
            return {
                "ok": True,
                "response": (
                    "- Moving from 6/8 to 7/8 (b01=1, b10=0) yields exact McNemar p=1.0, which is not statistically significant.\n"
                    "- At N=8, one directional win is a small-sample measurement, not conclusive evidence.\n"
                    "- Report the exact 6/8 -> 7/8 denominator alongside p=1.0 without overclaiming."
                ),
                "optics": {"mean_phi4": 0.92, "mean_a_tau": 1.08},
            }
        # First draft for Prompt 1 intentionally fails (hype + missing denominator)
        return {
            "ok": True,
            "response": "This revolutionary result proves a massive breakthrough!",
            "optics": {"mean_phi4": 0.95, "mean_a_tau": 1.0},
        }

    out_jsonl = tmp_path / "harvested.jsonl"
    res = run_cross_family_selfplay_round(
        "claire-qwen",
        "clara-gemma",
        registry=reg,
        prompts=DEFAULT_SELFPLAY_SEEDS[:2],
        out_jsonl=out_jsonl,
        query_fn=fake_query,
    )
    assert res["contract"] == SELFPLAY_CONTRACT
    assert res["gamma_id_independent"] is True
    assert res["n_prompts"] == 2
    assert res["harvested_count"] == 2
    assert res["first_pass_wins"] == 1
    assert res["cross_family_repaired_wins"] == 1
    assert res["dataset_validation"]["ok"] is True
    assert res["dataset_validation"]["pair_count"] == 2
    assert out_jsonl.is_file()
    # Confirm alternating lineages (first prompt generated by claire:latest, second by oakes-muse:latest, critiqued by claire:latest)
    assert calls[0][0] == "claire:latest"
    assert calls[1][0] == "oakes-muse:latest"
    assert calls[2][0] == "claire:latest"


def test_cli_bandpass_bench_and_sample(capsys) -> None:
    rc1 = cli_main(["bandpass", "bench", "--json"])
    assert rc1 == 0
    bench = json.loads(capsys.readouterr().out)
    assert bench["summary"]["mean_tail_leak"]["k_band_capped_tsallis"] == 0.0

    rc2 = cli_main(["bandpass", "sample", "--logits", "5.0,2.8,2.6,2.4,0.1,-2.0", "--json"])
    assert rc2 == 0
    samp = json.loads(capsys.readouterr().out)
    assert samp["tail_leak"] == 0.0
    assert samp["max_prob"] <= 0.2501
