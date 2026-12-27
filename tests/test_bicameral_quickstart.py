#!/usr/bin/env python3
"""Offline verification tests for GEM v2.7.0 Bicameral OS Quickstart, Docker, and Intel setup helper."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_os_llm_quickstart_dry_run_json() -> None:
    res = subprocess.run(
        [sys.executable, "-m", "caustic.cli", "os-llm", "--quickstart", "--dry-run", "--json"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    doc = json.loads(res.stdout)
    assert doc["ok"] is True
    assert doc["contract"] == "gem-bicameral-quickstart/v2.7.0"
    assert doc["hf_lora"]["repo"] == "Frontal-Lobe/bicameral-os-qwen25-05b-lora"
    assert len(doc["hf_lora"]["expected_sha384"]) == 96
    assert doc["core3_gate_probe"]["allowed"] is True
    assert doc["core3_gate_probe"]["c99_lockstep_divergences"] == 0
    assert doc["constitutional"]["advisory_only"] is True
    assert doc["constitutional"]["clinical_action_authorized"] is False


def test_dockerfile_and_setup_intel_script_present_and_clean() -> None:
    df = REPO_ROOT / "Dockerfile.bicameral-repro"
    sh = REPO_ROOT / "scripts" / "setup_intel_silicon.sh"
    assert df.is_file()
    assert sh.is_file()
    assert "\u2014" not in df.read_text(encoding="utf-8")
    assert "\u2014" not in sh.read_text(encoding="utf-8")
    chk = subprocess.run(["bash", str(sh), "--check"], capture_output=True, text=True, check=True)
    assert "GEM v2.7.0 Intel Silicon" in chk.stdout
    assert "Never modifies UEFI/Boot Guard" in chk.stdout
