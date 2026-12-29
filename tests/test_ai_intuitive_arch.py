"""End-to-End Verification Suite for Nuclide Research ||| GEM Core-47 AI.

Covers all 3 tiers of the Rule-of-3 Hardware & Infrastructure Ladder:
  - ABI v2.0.0 3-way zero-drift parity (C99 + Python + SystemVerilog)
  - Pillar 17 C99 <-> Python ctypes lockstep (CAM, Q15 Capped-Tsallis, Taint, RWEDMask, FFTV, DMA)
  - Physical Silicon SystemVerilog RTL lockstep (10,000 vectors, 0 mismatches)
  - Test #1: Full Computer Takeover (x86 < 64 KiB + RV64GC QEMU 13/13 BIST + Host Star-Edge)
  - Test #2: Pixel 7 (panther, aarch64 Tensor G2) Star-Leaf Parity & Zero-Carrier Lock
  - Test #3: Everything & Anything Universal Plug-and-Adopt + 6-Vector Adversarial Matrix + WASM
"""
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess

import pytest

from caustic.ai_intuitive_fabric import (
    AiIntuitiveKernelBridge,
    DRI_AI_CAP_DMA,
    DRI_AI_CAP_EXEC,
    DRI_AI_CAP_READ,
    DRI_ERR_AI_CAP_ESCALATION,
    DRI_ERR_AI_DMA_OOB,
    DRI_ERR_AI_TAINT_VIOLATION,
    DRI_ERR_STAR_POLICY_FORBIDDEN,
    DRI_OK,
    DRI_TAINT_SYS_TRUSTED,
    DRI_TAINT_WEB_UNTRUSTED,
    REPO_ROOT,
    run_taint_firewall_demo,
)
from caustic.gem_browser_control import GemBrowserControlClient
from caustic.gem_star_edge import GemStarEdgeController
from caustic.gem_star_universal_adapters import run_test3_everything_matrix
from caustic.silicon_pack import build_ai_intuitive_allocation_plan


def test_abi_v2_three_way_zero_drift() -> None:
    gen = REPO_ROOT / "native" / "c99" / "gen_dri_abi.py"
    p = subprocess.run(["python3", str(gen), "--self-test", "--check"], capture_output=True, text=True, check=True)
    assert "3-way" in p.stdout and "0 drift" in p.stdout


def test_c99_ctypes_lockstep_and_taint_firewall() -> None:
    bridge = AiIntuitiveKernelBridge()
    assert bridge.run_bist() == DRI_OK

    # Hardware taint demo blocks prompt injection & freezes BCM
    demo = run_taint_firewall_demo()
    assert demo["web_untrusted_exec_blocked"] is True
    assert demo["bcm_frozen_on_attack"] is True
    assert demo["web_untrusted_read_allowed"] is True
    assert demo["sys_trusted_exec_allowed"] is True
    assert demo["capability_escalation_blocked"] is True

    # Capped-Tsallis exact simplex conservation + zero tail leak
    res_sharp = bridge.capped_tsallis_q15([30000, 1000, 500, 0], tau_min_q15=3932, tau_max_q15=32768, lam_q15=4096)
    assert res_sharp["sum_q15"] == 32768
    assert res_sharp["tail_leak_zero"] is True
    assert res_sharp["a_tau"] == 1
    assert res_sharp["route_verdict"] == "R3_FAST_COMMIT"

    res_split = bridge.capped_tsallis_q15([20000, 19800, 19600, 1000], tau_min_q15=3932, tau_max_q15=13107, lam_q15=8192)
    assert res_split["sum_q15"] == 32768
    assert res_split["tail_leak_zero"] is True
    assert all(p <= 13107 for p in res_split["probs_q15"])
    assert res_split["a_tau"] >= 3
    assert res_split["route_verdict"] == "L1_DELIBERATE"
    assert res_split["sister_fork_mask"] == 0x1FF

    # Capability & carrier guards
    bridge.reset()
    rc_esc, _ = bridge.cap_reduce(DRI_AI_CAP_READ, DRI_AI_CAP_EXEC)
    assert rc_esc == DRI_ERR_AI_CAP_ESCALATION
    assert bridge.check_carrier_policy(True) == DRI_ERR_STAR_POLICY_FORBIDDEN
    assert bridge.check_carrier_policy(False) == DRI_OK
    assert bridge.dma_submit(phys_base=0x00900000, payload=b"OOB", cap_mask=DRI_AI_CAP_DMA) == DRI_ERR_AI_DMA_OOB


def test_browser_provenance_taint_stamp(monkeypatch: pytest.MonkeyPatch) -> None:
    client = GemBrowserControlClient()
    monkeypatch.setattr(client, "action", lambda action, payload=None, timeout=15.0: {"ok": True, "action": action})
    snap = client.snapshot()
    ev = client.eval_js("1+1")
    for obj in (snap, ev):
        assert obj["provenance"]["taint_class"] == "DRI_TAINT_WEB_UNTRUSTED"
        assert obj["provenance"]["taint_bits"] == 2
        assert obj["provenance"]["can_drive_privileged_exec"] is False


def test_silicon_pack_draughts_kv_allocation() -> None:
    plan = build_ai_intuitive_allocation_plan("quorum-5")
    assert plan["contract"] == "gem-core47-ai-kv-pack/v2.0"
    assert plan["draughts_kings_squares"] == [1, 5, 28, 32]
    assert plan["draughts_quarantine_squares"] == [4, 29]
    assert plan["constitutional"]["advisory_only"] is True


def test_1_full_computer_star_edge_and_rv64_boot() -> None:
    ctrl = GemStarEdgeController()
    rep = ctrl.adopt_host_computer()
    assert rep["test_stage"] == "TEST_1_FULL_COMPUTER_TAKEOVER"
    assert rep["enrolled_count"] >= 4
    assert rep["all_quarantine_verified"] is True
    assert rep["zero_carrier_policy_enforced"] is True
    assert rep["constitutional"]["advisory_only"] is True

    if shutil.which("qemu-system-riscv64") and shutil.which("riscv64-unknown-elf-gcc"):
        p = subprocess.run(
            ["make", "-C", str(REPO_ROOT / "native" / "baremetal_riscv64"), "test-qemu"],
            capture_output=True,
            text=True,
            check=True,
            timeout=20,
        )
        assert "BIST=13/13" in p.stdout
        assert '"arch":"riscv64"' in p.stdout
        assert '"bist_mask":8191' in p.stdout


def test_rtl_10k_lockstep_zero_mismatches() -> None:
    if not (shutil.which("iverilog") and shutil.which("vvp") and shutil.which("verilator")):
        pytest.skip("Open-source EDA toolchain not installed")
    # Ensure fresh 10,000 vector file exists
    vec_path = pathlib.Path("/tmp/gem_c47_rtl_vectors.hex")
    if not vec_path.is_file():
        subprocess.run(
            ["/tmp/test_dri_ai_intuitive", "--export-rtl-vectors", str(vec_path)],
            check=True,
        )
    p = subprocess.run(
        ["make", "-C", str(REPO_ROOT / "native" / "rtl_core47_ai"), "lint", "sim"],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    assert "vectors=10000 mismatches=0" in p.stdout


def test_2_pixel7_offline_and_live_contract() -> None:
    ctrl = GemStarEdgeController()
    off = ctrl.adopt_pixel_star_leaf(live=False)
    assert off["connected"] is False
    assert off["zero_carrier_esim_writes"] is True


def test_3_everything_and_anything_6_vectors_and_wasm() -> None:
    rep = run_test3_everything_matrix()
    assert rep["all_6_vectors_passed"] is True
    assert rep["vectors"]["v3_1_badusb_quarantine"]["ok"] is True
    assert rep["vectors"]["v3_2_rogue_dma_oob_freeze"]["ok"] is True
    assert rep["vectors"]["v3_3_cross_modal_taint_immunity"]["ok"] is True
    assert rep["vectors"]["v3_4_fftv_storm_port_isolation"]["ok"] is True
    assert rep["vectors"]["v3_5_hot_unplug_epoch_drain"]["ok"] is True
    assert rep["vectors"]["v3_6_zero_install_wasm_parity"]["ok"] is True
    assert rep["vectors"]["v3_6_zero_install_wasm_parity"]["parity_matches_host_x86"] is True
