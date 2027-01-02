"""Deterministic unit tests for OMR Entry 066 (Idea Vault #19: Sovereign GEM Stack)."""
from __future__ import annotations

import json
from pathlib import Path
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))
if str(REPO_ROOT / "proofs") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "proofs"))

from caustic.gem_sovereign_stack import (  # noqa: E402
    DEFAULT_ENTRY066_MANIFEST,
    audit_sovereign_stack_manifest,
    compute_boot_merkle_chain,
    evaluate_capability_attenuation_trace,
    q015_epistemic_error_envelope,
    run_single_bit_tamper_localization,
    sovereign_stack_mcp_dispatch,
    verify_boot_merkle_chain,
)
from verify_entry066_sovereign_stack_theorems import run_all_proofs  # noqa: E402


def test_entry066_sympy_proofs_all_verified() -> None:
    res = run_all_proofs()
    assert res["all_verified"] is True
    assert res["proof_count"] == 4
    assert len(res["proof_sha384"]) == 96
    assert res["constitutional"]["advisory_only"] is True
    assert res["constitutional"]["clinical_action_authorized"] is False


def test_merkle_chain_and_single_bit_tamper_localization() -> None:
    stages = [
        {"stage": "stage0_rtl", "payload": {"lut4": 3491}},
        {"stage": "stage1_formal", "payload": {"proved": 20}},
        {"stage": "stage2_kernels", "payload": {"rv64": 36192}},
        {"stage": "stage3_c99", "payload": {"asan": True}},
        {"stage": "stage4_ed25519", "payload": {"verified": True}},
    ]
    chain = compute_boot_merkle_chain(stages)
    assert chain["stage_count"] == 5
    assert len(chain["root_pcr_sha384"]) == 96

    ver_clean = verify_boot_merkle_chain(stages, chain["pcr_chain"])
    assert ver_clean["ok"] is True
    assert ver_clean["first_divergent_stage"] is None

    tamper = run_single_bit_tamper_localization(stages)
    assert tamper["ok"] is True
    assert tamper["detected_count"] == 5
    assert tamper["exact_localized_count"] == 5
    assert tamper["total_mutated_pcrs"] == 15


def test_q015_envelope_and_halbwachs_capability_monotonicity() -> None:
    env = q015_epistemic_error_envelope([0.55, 0.25, 0.15, 0.05], tau=0.12)
    assert env["ok"] is True
    assert env["a_tau_exact_match"] is True
    assert env["a_tau_real"] == 3
    assert env["bound_satisfied"] is True

    cap = evaluate_capability_attenuation_trace(0x3F, [0x1F, 0x07, 0x00, 0x3F])
    assert cap["ok"] is True
    assert cap["monotone_non_escalating"] is True
    assert cap["fail_closed_zero_absorbing"] is True
    assert cap["final_mask_hex"] == "0x00"


def test_mcp_dispatch_and_sealed_manifest_audit() -> None:
    r_env = sovereign_stack_mcp_dispatch("q015_envelope", {"probs": [0.7, 0.2, 0.08, 0.02], "tau": 0.12})
    assert r_env["ok"] is True
    r_tamper = sovereign_stack_mcp_dispatch("tamper_probe", {})
    assert r_tamper["ok"] is True
    assert r_tamper["exact_localized_count"] == 5

    if DEFAULT_ENTRY066_MANIFEST.is_file():
        manifest = json.loads(DEFAULT_ENTRY066_MANIFEST.read_text(encoding="utf-8"))
        audit = audit_sovereign_stack_manifest(manifest)
        assert audit["ok"] is True
        assert audit["checks_passed"] == audit["checks_total"]
        r_sum = sovereign_stack_mcp_dispatch("summary", {})
        assert r_sum["ok"] is True

    with pytest.raises(ValueError):
        sovereign_stack_mcp_dispatch("invalid_action", {})
