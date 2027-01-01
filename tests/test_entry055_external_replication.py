"""External replication verification suite for Entry 055 (Idea Vault #14, #18, #19, #9)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
SRC_DIR = REPO_ROOT / "src"
for p in (str(SCRIPTS_DIR), str(SRC_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from caustic.gem_graph_math import CONSTITUTIONAL_FLAGS  # noqa: E402
from replicate_entry055_suite import (  # noqa: E402
    ENTRY055_REPLICATION_CONTRACT,
    main as replicate_main,
    run_entry055_replication,
)

ARTIFACTS_DIR = REPO_ROOT / "examples" / "entry055_replication"


def _check_constitutional_and_hygiene(payload: dict) -> None:
    const = payload.get("constitutional")
    assert isinstance(const, dict)
    for key, val in CONSTITUTIONAL_FLAGS.items():
        assert const.get(key) is val
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    assert "\u2014" not in serialized
    assert "/home/cowboy" not in serialized


def test_sealed_artifacts_hygiene_and_sha384sums() -> None:
    """Committed Entry 055 artifacts exist, pass SHA-384 verification, and obey hygiene rules."""
    report_path = ARTIFACTS_DIR / "entry055_replication_report.json"
    summary_path = ARTIFACTS_DIR / "entry055_replication_summary.md"
    sums_path = ARTIFACTS_DIR / "SHA384SUMS.replication.txt"
    script_path = SCRIPTS_DIR / "replicate_entry055_suite.py"

    for f in (report_path, summary_path, sums_path, script_path):
        assert f.is_file(), f"Missing M3 artifact: {f}"

    summary_txt = summary_path.read_text(encoding="utf-8")
    assert "\u2014" not in summary_txt
    assert "/home/cowboy" not in summary_txt

    script_txt = script_path.read_text(encoding="utf-8")
    assert "\u2014" not in script_txt
    assert "/home/cowboy" not in script_txt

    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["contract"] == ENTRY055_REPLICATION_CONTRACT
    assert report["seed"] == 20261255
    _check_constitutional_and_hygiene(report)

    # Verify SHA384SUMS.replication.txt both programmatically and via sha384sum -c
    lines = [ln.strip() for ln in sums_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 2
    for ln in lines:
        digest, fname = ln.split(None, 1)
        actual = hashlib.sha384((ARTIFACTS_DIR / fname).read_bytes()).hexdigest()
        assert actual == digest

    proc = subprocess.run(
        ["sha384sum", "-c", "SHA384SUMS.replication.txt"],
        cwd=str(ARTIFACTS_DIR),
        capture_output=True,
        text=True,
        check=True,
    )
    assert "OK" in proc.stdout


def test_deterministic_replication_matches_sealed_report_and_all_four_bets(tmp_path: Path, capsys) -> None:
    """Two identical --seed 20261255 runs yield identical metrics_sha384 and satisfy all 4 Vault bets."""
    out_a = tmp_path / "run_a"
    out_b = tmp_path / "run_b"

    rc = replicate_main(["--seed", "20261255", "--out-dir", str(out_a), "--json"])
    assert rc == 0
    cli_summary = json.loads(capsys.readouterr().out)

    rep_a = json.loads((out_a / "entry055_replication_report.json").read_text(encoding="utf-8"))
    rep_b = run_entry055_replication(seed=20261255, out_dir=out_b)
    sealed = json.loads((ARTIFACTS_DIR / "entry055_replication_report.json").read_text(encoding="utf-8"))

    # Exact determinism across repeated runs and committed sealed baseline
    assert rep_a["metrics_sha384"] == rep_b["metrics_sha384"]
    assert rep_a["report_sha384"] == rep_b["report_sha384"]
    assert rep_a["metrics_sha384"] == sealed["metrics_sha384"]
    assert rep_a["report_sha384"] == sealed["report_sha384"]
    assert cli_summary["metrics_sha384"] == rep_a["metrics_sha384"]

    # Seal files in out_a pass sha384sum -c
    subprocess.run(
        ["sha384sum", "-c", "SHA384SUMS.replication.txt"],
        cwd=str(out_a),
        capture_output=True,
        text=True,
        check=True,
    )

    m = rep_a["metrics"]

    # --- Bet #14: Binary RE Obfuscation Seismograph ---
    v14 = m["vault_14_re_seismograph"]
    assert v14["probe_mode"] == "deterministic_offline_calibrated"
    assert "x86_64" in v14["arches"]
    assert v14["symbol_leaks"] == 0
    assert v14["structural_c99_parity_passed"] == v14["n_blocks"]
    for arch, man in v14["elf_manifests"].items():
        assert man["symtab_present"] is False, f"{arch} ELF leaked .symtab"
    assert v14["structural_summary"]["c99_parity_all_ok"] is True
    assert v14["structural_summary"]["max_fubini_error"] < 1e-12
    assert v14["cross_family_summary"]["max_theorem15_residual"] < 1e-12
    assert v14["hypotheses"]["H2_supported"] is True
    assert len(v14["mcnemar_tests"]) >= 2
    for ms in v14["per_model_summary"].values():
        assert ms["murphy_brier_binary_acc"]["murphy_binned_residual"] < 1e-12
    assert v14["empirical_bernstein_cs"]["n"] == v14["n_blocks"]
    assert v14["split_conformal"]["n_cal"] == v14["n_blocks"] // 2
    assert v14["hoeffding_ville_drift"]["n"] == v14["n_blocks"]

    # --- Bet #18: Six Applied A_tau + Phi_4 + VPIN Systems ---
    v18 = m["vault_18_applied_systems"]
    assert v18["pre_action_abs_brake"]["latch_persisted_before_reset"] is True
    assert v18["pre_action_abs_brake"]["destructive_tightening_verified"] is True
    assert v18["pre_action_abs_brake"]["c99_q15_parity_ok"] is True
    assert v18["pre_action_abs_brake"]["c99_a_tau_diff"] == 0
    assert v18["sharpness_weighted_jury"]["hb_mpro04"]["selected_answer"] == "G"
    assert v18["sharpness_weighted_jury"]["hb_mpro04"]["naive_majority_answer"] == "D"
    assert v18["sharpness_weighted_jury"]["hb_mpro04"]["override_majority"] is True
    assert v18["sharpness_weighted_jury"]["hb_mod08"]["decision"] == "ABSTAIN"
    assert v18["sharpness_weighted_jury"]["max_theorem15_residual"] < 1e-12
    assert v18["sharpness_weighted_jury"]["vpin_bpe_quotient"]["vpin_canon"] < 0.05
    assert v18["thinking_budget_thermostat"]["all_within_sla_200ms"] is True
    assert v18["thinking_budget_thermostat"]["tiers"] == ["LOCAL_ONLY", "LOW", "MEDIUM", "HIGH"]
    assert v18["nightly_drift_radar"]["monte_carlo_type1"]["type1_controlled"] is True
    assert v18["nightly_drift_radar"]["in_control_status"] == "IN_CONTROL"
    assert v18["nightly_drift_radar"]["drift_status"] == "DRIFT_ALERT"
    assert v18["nightly_drift_radar"]["distinct_checkpoint_hashes"] is True
    assert v18["active_curriculum_filter"]["k_band_separation_ok"] is True
    assert v18["active_curriculum_filter"]["c99_parity_ok"] is True
    assert v18["ai_flight_data_recorder"]["intact_chain_verified"] is True
    assert v18["ai_flight_data_recorder"]["tamper_detection_recall"] == 1.0
    assert v18["ai_flight_data_recorder"]["tamper_n_detected"] == 50

    # --- Bet #19: Sovereign GEM-N Recursive Tower + C99 ASan/UBSan + SymPy ---
    v19 = m["vault_19_gem_n_tower"]
    assert v19["c99_asan_ubsan"]["test_gem_n_tower_passed"] is True
    assert v19["c99_asan_ubsan"]["test_gem_n_cpm_passed"] is True
    assert v19["c99_asan_ubsan"]["compile_warnings_zero"] is True
    assert v19["sympy_theorems"]["passed"] == 4
    assert v19["sympy_theorems"]["total"] == 4
    assert v19["c99_capped_tsallis_q15"]["tail_leak"] == 0
    assert v19["exp1_calm_fixed_point"]["obs_never_causal_loop"] is True
    assert v19["exp2_hallucination_wakeup"]["trap_swellmark_clean"] is False
    assert 3 in v19["exp3_f16_echo_trap"]["f16_echo_depths"]
    assert v19["exp4_droste_n8_fepia"]["obs_never_causal_loop"] is True
    assert len(v19["exp4_droste_n8_fepia"]["fepia_portal_depths"]) >= 1
    assert v19["exp4_droste_n8_fepia"]["svg_ellipse_count"] == 0
    assert v19["exp5_cpm_universal_8080"]["com_bytes"] == 576

    # Ensure zero compiled test binaries or .o files were left inside native/c99/
    c99_dir = REPO_ROOT / "native" / "c99"
    assert not (c99_dir / "test_gem_n_tower").exists()
    assert not (c99_dir / "test_gem_n_cpm").exists()
    assert list(c99_dir.glob("*.o")) == []

    # --- Bet #9: Live K_band Creativity Bandpass Sampler ---
    v9 = m["vault_9_bandpass_sampler"]
    bs = v9["benchmark_summary"]
    assert bs["mean_tail_leak"]["k_band_capped_tsallis"] == 0.0
    assert bs["max_cliche_prob"]["k_band_capped_tsallis"] <= 0.250001
    assert bs["mean_k_band"]["k_band_capped_tsallis"] > bs["mean_k_band"]["top_p"]
    assert bs["mean_k_band"]["k_band_capped_tsallis"] > bs["mean_k_band"]["min_p"]
    assert v9["flat_noise_abstain"]["abstain"] is True
    assert v9["flat_noise_abstain"]["action"] == "ABSTAIN_AND_WIDEN"
    assert v9["seeded_sample"]["metrics"]["tail_leak"] == 0.0
    assert v9["seeded_sample"]["metrics"]["max_prob"] <= 0.250001
