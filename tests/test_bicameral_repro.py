"""Tests for Bit-for-Bit Bicameral OS Reproducibility & Offline Replay Verifier."""
from __future__ import annotations

import pathlib
import tempfile

from caustic.bicameral_repro import (
    run_repro_bundle,
    verify_python_vs_c99_bisimulation,
    verify_repro_bundle,
)


def test_python_vs_c99_zero_heap_bisimulation() -> None:
    res = verify_python_vs_c99_bisimulation()
    assert res["c99_available"] is True
    assert res["ok"] is True
    assert res["divergences"] == 0
    assert res["python_vector"] == res["c99_vector"]
    assert all(v == 1 for v in res["python_vector"].values())


def test_double_run_bit_for_bit_scientific_reproducibility_and_tamper_detection() -> None:
    with tempfile.TemporaryDirectory(prefix="gem_repro_t1_") as td1, tempfile.TemporaryDirectory(
        prefix="gem_repro_t2_"
    ) as td2:
        m1 = run_repro_bundle(td1, profile="ci", episodes_per_stratum=30, boot_wait_s=1.0)
        m2 = run_repro_bundle(td2, profile="ci", episodes_per_stratum=30, boot_wait_s=1.0)

        assert m1["ok"] is True
        assert m2["ok"] is True
        # Cross-run bit-for-bit scientific equality (independent of timestamps or paths)
        assert m1["scientific_sha384"] == m2["scientific_sha384"]
        assert m1["scientific_core"]["corpus"]["double_run_identical"] is True
        assert m1["scientific_core"]["bisimulation"]["divergences"] == 0
        assert m1["scientific_core"]["math_and_f14"]["f14_f16_cos"] >= 0.999

        v1 = verify_repro_bundle(td1)
        assert v1["ok"] is True
        assert v1["scientific_sha384"] == m1["scientific_sha384"]

        # 1-byte tamper in sealed F16 GGUF proof must fail verification loudly
        gguf_p = pathlib.Path(td1) / "synthetic_f16_lora_proof.gguf"
        raw = bytearray(gguf_p.read_bytes())
        raw[-1] ^= 0xFF
        gguf_p.write_bytes(bytes(raw))
        v_bad = verify_repro_bundle(td1)
        assert v_bad["ok"] is False
        assert any("SHA-384 mismatch" in e for e in v_bad["errors"])
