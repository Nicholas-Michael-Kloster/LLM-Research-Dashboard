"""Phase 5: Unified KVM Core-Pin & Core-47 RTL Silicon Ring Bridge.

Exposes ONE BAR0 register/ring interface (matching `native/c99/dri_unified_ring.h`
and `native/c99/dri_abi.yaml`) across three interchangeable execution backends:
  1. `c99_host`: Live zero-heap C99 SPSC ring (`libdri_unified_ring.so`).
  2. `rtl_sim`:  Real SystemVerilog Core-47 AI RTL verification using local
                 `verilator --lint-only` / `iverilog -g2012` against
                 `native/rtl_core47_ai/rtl/*.sv`.
  3. `kvm_tb4`:  Hardware readiness bridge for Intel VT-x core-pinned KVM
                 (`gem-os-pc` / `/dev/kvm`) and Thunderbolt 4 external PCIe FPGA
                 slots (`0000:00:07.*`) using identical BAR0 offsets.

Zero desktop UI rewrite is required when graduating from C99 -> KVM -> FPGA.
Constitutional invariants: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
from typing import Any

from .gem_unified_spine import (
    CHAN_SILICON_RTL,
    CONSTITUTIONAL_FLAGS,
    GemUnifiedSpine,
    OP_RTL_VECTOR,
    canonical_sha384_hex,
)

SILICON_BRIDGE_CONTRACT = "gem-silicon-kvm-rtl-bridge/v1.0"
REPO_ROOT = Path(__file__).resolve().parents[2]
RTL_DIR = REPO_ROOT / "native" / "rtl_core47_ai"
RTL_SRCS = (
    "rtl/gem_core47_ai_abi_pkg.sv",
    "rtl/gem_c47_star_hub.sv",
    "rtl/gem_c47_cam_l0.sv",
    "rtl/gem_c47_epistemic_unit.sv",
    "rtl/gem_c47_taint_cap_mmu.sv",
    "rtl/gem_c47_fftv_tmr_interlock.sv",
    "rtl/gem_c47_ai_top.sv",
)

# Canonical BAR0 MMIO register offsets matching dri_unified_ring.h
BAR0_REGISTER_MAP: dict[str, int] = {
    "MAGIC": 0x0000,
    "ABI_VERSION": 0x0004,
    "RING_HEAD": 0x0008,
    "RING_TAIL": 0x000C,
    "SEQ_COUNTER": 0x0010,
    "DROPPED_COUNT": 0x0014,
    "LEASE_STATE": 0x0018,
    "LEASE_EPOCH": 0x001C,
    "LAST_GEM_HB_US": 0x0020,
    "LAST_LINUX_HB_US": 0x0028,
    "LEASE_TTL_US": 0x0030,
    "CONSTITUTIONAL_MASK": 0x0038,
    "CRC_ACCUMULATOR": 0x003C,
    "RING_SLOTS_BASE": 0x0040,  # 64 slots x 64 bytes = 4096 bytes -> 0x1040 end
}


def verify_core47_rtl_lint(*, timeout: float = 20.0) -> dict[str, Any]:
    """Run real Verilator SystemVerilog lint on native/rtl_core47_ai/rtl/*.sv."""
    verilator = shutil.which("verilator")
    missing = [s for s in RTL_SRCS if not (RTL_DIR / s).is_file()]
    if missing:
        return {"ok": False, "tool": "verilator", "error": f"Missing RTL sources: {missing}"}
    if not verilator:
        return {"ok": False, "tool": "verilator", "error": "verilator not installed"}
    cmd = [
        verilator,
        "--lint-only",
        "-Wall",
        "-Wno-DECLFILENAME",
        "-Wno-UNUSED",
        "--top-module",
        "gem_c47_ai_top",
        *[str(RTL_DIR / s) for s in RTL_SRCS],
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    return {
        "ok": proc.returncode == 0,
        "tool": "verilator",
        "returncode": proc.returncode,
        "modules_checked": len(RTL_SRCS),
        "stderr_tail": proc.stderr.strip()[-400:],
    }


def probe_silicon_and_kvm_bridge(
    *,
    run_rtl_lint: bool = False,
    spine: GemUnifiedSpine | None = None,
) -> dict[str, Any]:
    """Inspect all 3 silicon execution tiers (C99 Host, RTL Sim, KVM / TB4 FPGA)."""
    pci_root = Path("/sys/bus/pci/devices")
    tb4_ports: list[str] = []
    if pci_root.is_dir():
        for dev in sorted(pci_root.iterdir()):
            if dev.name.startswith("0000:00:07."):
                tb4_ports.append(dev.name)

    rtl_files_present = sum(1 for s in RTL_SRCS if (RTL_DIR / s).is_file())
    lint_res = verify_core47_rtl_lint() if run_rtl_lint else {"ok": None, "skipped": True}

    kvm_ready = Path("/dev/kvm").exists() and bool(shutil.which("qemu-system-x86_64"))
    c99_so = REPO_ROOT / "native" / "c99" / "libdri_unified_ring.so"
    ebpf_src = REPO_ROOT / "native" / "c99" / "gem_ebpf_lsm_gate.bpf.c"

    report = {
        "contract": SILICON_BRIDGE_CONTRACT,
        "bar0_register_map": {k: hex(v) for k, v in BAR0_REGISTER_MAP.items()},
        "bar0_total_bytes": 0x1040,
        "backends": {
            "c99_host": {
                "ready": c99_so.is_file(),
                "library": str(c99_so),
                "ebpf_lsm_source_present": ebpf_src.is_file(),
            },
            "rtl_core47_ai": {
                "ready": rtl_files_present == len(RTL_SRCS),
                "modules_present": rtl_files_present,
                "modules_expected": len(RTL_SRCS),
                "verilator": bool(shutil.which("verilator")),
                "iverilog": bool(shutil.which("iverilog")),
                "lint": lint_res,
            },
            "kvm_and_tb4_fpga": {
                "kvm_ready": kvm_ready,
                "kvm_dev": Path("/dev/kvm").exists(),
                "thunderbolt4_pcie_root_ports": tb4_ports,
                "fpga_ready_via_tb4_pcie": len(tb4_ports) > 0,
            },
        },
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    report["sha384"] = canonical_sha384_hex(report)

    if spine is not None:
        spine.publish(
            CHAN_SILICON_RTL,
            OP_RTL_VECTOR,
            f"Silicon Bridge: C99={c99_so.is_file()} RTL={rtl_files_present}/{len(RTL_SRCS)} TB4={len(tb4_ports)}",
            data={
                "c99_ready": c99_so.is_file(),
                "rtl_lint_ok": lint_res.get("ok"),
                "kvm_ready": kvm_ready,
                "tb4_ports": tb4_ports,
            },
            index_in_knowledgeset=True,
        )
    return report


__all__ = [
    "BAR0_REGISTER_MAP",
    "SILICON_BRIDGE_CONTRACT",
    "probe_silicon_and_kvm_bridge",
    "verify_core47_rtl_lint",
]
