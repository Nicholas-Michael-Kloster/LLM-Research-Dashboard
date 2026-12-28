"""Tests for GEM Immutable Live Auto-Sync & Training-Data Isolation Guard."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from caustic.gem_sync_guard import (
    GEM_SYNC_GUARD_CONTRACT,
    assert_safe_sync_target,
    check_gui_code_drift,
    emit_live_sync_snapshot,
    install_git_sync_hooks,
    is_training_path_protected,
    snapshot_for_next_generation,
)


def test_training_data_isolation_firewall_blocks_protected_roots_and_artifacts(tmp_path: Path) -> None:
    protected_samples = (
        Path.home() / ".local" / "share" / "gem-bicameral-os" / "models" / "claire" / "isotopes",
        Path.home() / ".local" / "share" / "gem-bicameral-os" / "models" / "gem-engineer" / "gem_engineer_v1.json",
        Path.home() / ".local" / "share" / "caustic" / "models" / "gem-functiongemma-lora",
        Path("/media/cowboy/research/GEM/analysis/cpm-family/corpus_fts5.sqlite"),
        Path("/media/cowboy/research/CERN/Boutique/11-catalogue/inventory.jsonl"),
        Path("/media/cowboy/research/IBM-RE/research/STATUS.md"),
        tmp_path / "gem_engineer_evolution_ledger.jsonl",
        tmp_path / "gem_engineer_tournament_v1.json",
        tmp_path / "model.gguf",
        tmp_path / "SHA384SUMS.gem-engineer.txt",
        tmp_path / "events.jsonl",
    )
    for sample in protected_samples:
        chk = is_training_path_protected(sample)
        assert chk["protected"] is True, f"Expected protected: {sample}"
        with pytest.raises(PermissionError):
            assert_safe_sync_target(sample)

    safe_dir = tmp_path / "live_sync"
    assert is_training_path_protected(safe_dir)["protected"] is False
    assert assert_safe_sync_target(safe_dir) == safe_dir.resolve()


def test_immutable_live_sync_snapshot_and_generation_pinning(tmp_path: Path) -> None:
    sync_dir = tmp_path / "live_sync"
    r1 = emit_live_sync_snapshot(sync_dir=sync_dir)
    assert r1["ok"] is True
    assert r1["sync_guard_contract"] == GEM_SYNC_GUARD_CONTRACT
    assert r1["training_data_untouched"] is True
    assert r1["snapshot_created"] is True
    assert r1["ledger_appended"] is True
    assert Path(r1["snapshot_file"]).is_file()
    assert Path(r1["latest_file"]).is_file()
    assert Path(r1["ledger_file"]).is_file()

    # Second emit with identical contract does not duplicate immutable file or ledger entry
    r2 = emit_live_sync_snapshot(sync_dir=sync_dir)
    assert r2["ok"] is True
    assert r2["snapshot_created"] is False
    assert r2["ledger_appended"] is False
    assert r2["contract_sha384"] == r1["contract_sha384"]

    # Pinning a new training generation seals v1 once and refuses overwrite
    gen_dir = tmp_path / "gen_pins"
    pin1 = snapshot_for_next_generation(model_name="gem-engineer", generation=1, out_dir=gen_dir, sync_dir=sync_dir)
    assert pin1["ok"] is True
    assert pin1["pinned"]["immutable"] is True
    assert len(pin1["pinned"]["pin_sha384"]) == 96

    pin1_retry = snapshot_for_next_generation(model_name="gem-engineer", generation=1, out_dir=gen_dir, sync_dir=sync_dir)
    assert pin1_retry["ok"] is False
    assert pin1_retry["immutable_preserved"] is True

    pin2 = snapshot_for_next_generation(model_name="gem-engineer", generation=2, out_dir=gen_dir, sync_dir=sync_dir)
    assert pin2["ok"] is True
    assert pin2["pinned"]["generation"] == 2


def test_gui_code_drift_and_idempotent_git_hooks(tmp_path: Path) -> None:
    drift = check_gui_code_drift("0000000deadbeef", sync_dir=tmp_path)
    assert drift["training_data_sealed"] is True
    assert drift["editable_live_import"] is True
    assert drift["code_updated_on_disk"] is True
    assert drift["restart_recommended"] is True

    fake_repo = tmp_path / "repo"
    (fake_repo / ".git" / "hooks").mkdir(parents=True)
    h1 = install_git_sync_hooks(repo_root=fake_repo, dry_run=False)
    assert h1["ok"] is True
    assert "post-commit:installed" in h1["hooks"]
    assert "post-merge:installed" in h1["hooks"]

    # Second call is idempotent
    h2 = install_git_sync_hooks(repo_root=fake_repo, dry_run=False)
    assert "post-commit:already_present" in h2["hooks"]
    assert "post-merge:already_present" in h2["hooks"]
    assert "gem_sync_guard" in (fake_repo / ".git" / "hooks" / "post-commit").read_text(encoding="utf-8")
