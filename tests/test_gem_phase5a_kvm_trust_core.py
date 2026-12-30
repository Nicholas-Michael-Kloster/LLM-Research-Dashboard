"""Tests for Phase 5A (Pinned Physical-Core KVM Trust Core & BAR0 Shared Ring)
and Upgraded Nested Xephyr/labwc GEM Session Launcher.
"""
from __future__ import annotations

from pathlib import Path

from caustic.gem_linux_symbiote import launch_nested_gem_session
from caustic.gem_silicon_bridge import (
    BAR0_TOTAL_BYTES,
    SILICON_BRIDGE_CONTRACT,
    inspect_kvm_pin_topology,
    run_phase5a_kvm_trust_core_proof,
    verify_bar0_shared_ring_roundtrip,
)
from caustic.gem_unified_spine import GemUnifiedSpine


def test_phase5a_cpu_pin_topology_and_bar0_mmap_roundtrip(tmp_path: Path) -> None:
    topo = inspect_kvm_pin_topology()
    assert topo["physical_cores"] >= 1
    assert topo["logical_cpus"] >= topo["physical_cores"]
    assert topo["trust_core_cpus"]
    assert "isolcpus=" in topo["optional_grub_isolcpus_preview"]

    bar0_file = tmp_path / "bar0_test.bin"
    res = verify_bar0_shared_ring_roundtrip(bar0_path=bar0_file)
    assert res["ok"] is True
    assert res["bar0_bytes"] == BAR0_TOTAL_BYTES == 4160
    assert res["magic_hex"] == "0x44524931"
    assert res["abi_version_hex"] == "0x00020100"
    assert res["constitutional_mask_hex"] == "0x09"
    assert res["payload_roundtrip_exact"] is True
    assert res["halbwachs_fail_closed_verified"] is True
    assert res["lease_rearmed_active"] is True
    assert bar0_file.stat().st_size == BAR0_TOTAL_BYTES


def test_phase5a_live_pinned_kvm_trust_core_proof(tmp_path: Path) -> None:
    spine = GemUnifiedSpine(spine_dir=tmp_path / "p5a_spine")
    proof = run_phase5a_kvm_trust_core_proof(
        boot_smoke=True,
        timeout_s=2.5,
        spine=spine,
        emit_to_session=False,
        bar0_path=tmp_path / "p5a_bar0.bin",
    )
    assert proof["contract"] == SILICON_BRIDGE_CONTRACT
    assert proof["bar0_shared_ring"]["ok"] is True
    assert proof["core47_rtl_lint"]["ok"] is True
    assert len(proof["proof_sha384"]) == 96
    assert proof["all_ok"] is True
    if proof["kvm_trust_core_boot"]["ran"]:
        assert proof["kvm_trust_core_boot"]["ok"] is True
        assert proof["kvm_trust_core_boot"]["pinned_exact_match"] is True
        assert proof["kvm_trust_core_boot"]["virtio_serial_bar0_sock_ready"] is True
        assert proof["kvm_trust_core_boot"]["airgapped_nic_none"] is True
        assert proof["kvm_trust_core_boot"]["readonly_snapshot"] is True
    assert spine.verify_wal_chain()["ok"] is True


def test_nested_gem_session_dry_run_and_x_socket_smoke(tmp_path: Path) -> None:
    dry = launch_nested_gem_session(kit_dir=tmp_path / "kit", dry_run=True)
    assert dry["ok"] is True
    assert dry["ubuntu_fallback_preserved"] is True
    assert dry["backend"] in ("labwc", "Xephyr")

    smoke = launch_nested_gem_session(kit_dir=tmp_path / "kit_smoke", smoke_seconds=1.2, display_num=96)
    assert smoke["ok"] is True
    assert smoke["alive_during_smoke"] is True
    if smoke["backend"] == "Xephyr":
        assert smoke["x_socket_ready"] is True
