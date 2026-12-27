"""Unit tests for Executable Clean-Room DES Episode Generator (ccpm_simulator.py)."""
from __future__ import annotations

import pathlib
import tempfile

from caustic.ccpm_simulator import (
    SIMULATOR_CONTRACT,
    STRATA,
    generate_verified_bicameral_dataset,
)


def test_simulator_generates_100pct_oracle_verified_simpson_collapsible_splits() -> None:
    with tempfile.TemporaryDirectory(prefix="gem_des_sim_") as td:
        res = generate_verified_bicameral_dataset(
            episodes_per_stratum=20,
            seed=42,
            out_dir=pathlib.Path(td),
        )
        assert res["contract"] == SIMULATOR_CONTRACT
        assert res["total_episodes"] == 20 * len(STRATA)
        assert res["oracle_verified"] == res["total_episodes"]
        assert res["oracle_pass_rate"] == 1.0
        assert res["simpson_collapsibility"]["collapsible"] is True
        assert res["split_counts"]["train"] == 14 * len(STRATA)
        assert res["split_counts"]["cal"] == 3 * len(STRATA)
        assert res["split_counts"]["heldout"] == 3 * len(STRATA)
        for p in res["written_paths"].values():
            assert pathlib.Path(p).is_file()
