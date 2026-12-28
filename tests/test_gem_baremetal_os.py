"""Tests for Pillar 16: Zero-Heap C99 `dri_comms_v2` & Bare-Metal 32-Bit x86 GEM-FlexOS Kernel."""
from __future__ import annotations

import pathlib
import tempfile

import pytest

from caustic.gem_baremetal_os import (
    BAREMETAL_OS_CONTRACT,
    COMMS_LOCKSTEP_CONTRACT,
    BareMetalCoprocessorBridge,
    build_gem_baremetal_arm64_images,
    build_gem_baremetal_images,
    run_baremetal_kvm_proof,
    verify_comms_v2_c99_lockstep,
)

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
C99_DIR = REPO_ROOT / "native" / "c99"
ZOE_C_DIR = pathlib.Path("/home/cowboy/research/Zoe/edge_core/c")


def test_comms_v2_c99_vs_python_500_ops_lockstep() -> None:
    res = verify_comms_v2_c99_lockstep(ops=500, seed=20261227)
    assert res["contract"] == COMMS_LOCKSTEP_CONTRACT
    assert res["ok"] is True
    assert res["divergences"] == 0
    assert res["ops_tested"] == 500
    assert res["max_phi4_q15_abs_err"] <= 0.002
    assert res["preempts_verified"] > 0
    assert res["loopback_denials"] == 1
    assert res["band14_crc_errors"] == 1
    assert res["constitutional"]["advisory_only"] is True
    assert res["constitutional"]["clinical_action_authorized"] is False


def test_c99_comms_v2_zero_drift_mirror_with_zoe() -> None:
    if not ZOE_C_DIR.is_dir():
        pytest.skip("Companion Zoe repo not present on this host")
    mirrored = (
        "dri_abi.yaml",
        "dri_kernel_abi.h",
        "dri_abi_generated.py",
        "dri_comms_v2.h",
        "dri_comms_v2.c",
        "test_dri_comms_v2.c",
    )
    for fname in mirrored:
        src = C99_DIR / fname
        dst = ZOE_C_DIR / fname
        assert src.is_file(), f"Missing {src}"
        assert dst.is_file(), f"Missing mirror {dst}"
        assert src.read_bytes() == dst.read_bytes(), f"Mirror drift detected in {fname}"


def test_baremetal_x86_all_3_boot_paths_and_coprocessor_bridge() -> None:
    with tempfile.TemporaryDirectory(prefix="gem_bm_pytest_") as td:
        build_info = build_gem_baremetal_images(td, build_iso=True)
        assert build_info["contract"] == BAREMETAL_OS_CONTRACT
        assert build_info["stage1_bytes"] == 512
        assert build_info["stage1_boot_sig_ok"] is True
        assert build_info["bios_img_bytes"] == 1474560
        assert build_info["iso_bytes"] > 1474560
        assert build_info["flat_bytes"] < 131072

        # 1. BIOS 16-bit Real Mode -> 32-bit Protected Mode Disk Image
        p_bios = run_baremetal_kvm_proof(
            build_info,
            mode="bios_img",
            commands=("VER", "PROCS", "COMMS MIC", "VPIN DEAD", "COMMS TRANSCRIPT", "PREEMPT", "AIJSON"),
        )
        assert p_bios["bist_12_of_12"] is True
        assert p_bios["host_boot_unchanged"] is True
        assert p_bios["boot_receipt"]["boot_path"] == "BIOS_16BIT_TO_32BIT_PM"
        assert p_bios["boot_receipt"]["protected_mode"] is True
        assert "rc=-71" in p_bios["com1_transcript"]
        assert p_bios["ai_receipt"]["advisory_only"] is True
        assert p_bios["ai_receipt"]["clinical_action_authorized"] is False

        # 2. Bootable El Torito Appliance ISO
        p_iso = run_baremetal_kvm_proof(build_info, mode="el_torito_iso", commands=("VER", "AIJSON"))
        assert p_iso["bist_12_of_12"] is True
        assert p_iso["host_boot_unchanged"] is True
        assert p_iso["boot_receipt"]["boot_path"] == "BIOS_16BIT_TO_32BIT_PM"

        # 3. Direct Multiboot1 ELF (-kernel)
        p_elf = run_baremetal_kvm_proof(build_info, mode="multiboot_elf", commands=("VER", "AIJSON"))
        assert p_elf["bist_12_of_12"] is True
        assert p_elf["host_boot_unchanged"] is True
        assert p_elf["boot_receipt"]["boot_path"] == "MULTIBOOT1_32BIT_PM"

        # 4. Live COM1 AI Coprocessor Bridge: Ring-0 dead-mic veto blocks peer, live mic passes
        calls: list[str] = []

        def fake_llm(prompt: str) -> str:
            calls.append(prompt)
            return "FIRSTNET_B14_ACK"

        with BareMetalCoprocessorBridge(build_info, mode="bios_img") as bridge:
            dead_res = bridge.execute_gated_voice_turn(
                "silent_hallucination_test", mic_live=False, coprocessor_fn=fake_llm
            )
            assert dead_res["authorized"] is False
            assert dead_res["reason"] == "DRI_ERR_COMMS_DEAD_MIC"
            assert dead_res["coprocessor_invoked"] is False
            assert len(calls) == 0

            live_res = bridge.execute_gated_voice_turn(
                "band14_status_check", mic_live=True, epistemic_profile="SHARP", coprocessor_fn=fake_llm
            )
            assert live_res["authorized"] is True
            assert live_res["coprocessor_invoked"] is True
            assert len(calls) == 1
            assert "TX->FLEXNET->RX OK" in live_res["band14_output"]
            assert live_res["ring0_state"]["comms_state"] == "S0_IDLE"
            assert live_res["ring0_state"]["band14_tx"] == 2


def test_arm64_baremetal_and_pixel7_tensor_g2_build() -> None:
    import shutil

    if not shutil.which("aarch64-linux-gnu-gcc"):
        pytest.skip("aarch64-linux-gnu-gcc not installed")
    with tempfile.TemporaryDirectory(prefix="gem_arm64_pytest_") as td:
        arm_info = build_gem_baremetal_arm64_images(td)
        assert arm_info["arch"] == "aarch64"
        assert arm_info["baremetal_elf_valid_aarch64"] is True
        assert arm_info["pixel7_static_valid_aarch64"] is True
        assert arm_info["shared_so_valid_aarch64"] is True
        assert arm_info["baremetal_bin_bytes"] > 16384
        assert arm_info["pixel7_static_bytes"] > 100000
        assert arm_info["constitutional"]["advisory_only"] is True
        assert arm_info["constitutional"]["clinical_action_authorized"] is False
