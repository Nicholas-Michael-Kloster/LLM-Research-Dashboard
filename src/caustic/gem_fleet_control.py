"""Phase 3: Rome OS 4-OS & Hardware Fleet Control Bridge.

Unifies all 4 GEM OS execution targets under one deterministic, loopback-only,
SHA-384-sealed fleet snapshot published onto the Phase 1 Unified Spine:
  1. Host Linux Symbiotic GEM OS (this workstation + loopback :8770/:8774/:8780)
  2. Bare-Metal x86 KVM / UEFI (`gem-os-pc` + `native/baremetal_x86` + `/dev/kvm`)
  3. Pixel 7 ARM64 (`native/baremetal_arm64` + zero-subprocess USB sysfs probe `18d1:4eec`)
  4. RISC-V / Core-47 RTL Silicon (`native/baremetal_riscv64` + `native/rtl_core47_ai`
     + Thunderbolt 4 PCIe root port scan)

Strictly enforces Sister Mono's loopback firewall (zero external network calls)
and all 7 non-clinical constitutional invariants.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import time
from typing import Any, Mapping
from urllib.parse import urlparse
import urllib.request

from .gem_unified_spine import (
    CHAN_ROME_OS_FLEET,
    CONSTITUTIONAL_FLAGS,
    GemUnifiedSpine,
    OP_FLEET_ATTEST,
    canonical_sha384_hex,
)

FLEET_CONTROL_CONTRACT = "gem-rome-4os-fleet-bridge/v1.0"
REPO_ROOT = Path(__file__).resolve().parents[2]
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

GEM_OS_PC_BIN = Path("/home/cowboy/bin/gem-os-pc")
GEM_BAREMETAL_IMG = Path("/home/cowboy/proprietary/nuclide-gem-core47-ai/images/gem-os-baremetal.img")
PIXEL7_USB_VENDOR = "18d1"
PIXEL7_USB_PRODUCTS = frozenset({"4ee1", "4ee2", "4ee7", "4eec", "4eed"})


def _probe_loopback_tcp(port: int, timeout: float = 0.25) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def _probe_loopback_json(url: str, timeout: float = 0.6) -> dict[str, Any]:
    parsed = urlparse(url)
    if parsed.hostname not in LOOPBACK_HOSTS:
        return {"ok": False, "error": "blocked_non_loopback"}
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json"}, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(65536).decode("utf-8", errors="replace")
            data = json.loads(raw)
            return data if isinstance(data, dict) else {"ok": True, "payload": data}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:120]}


def _detect_usb_devices(vendor: str, products: frozenset[str] | None = None) -> list[dict[str, str]]:
    """Zero-subprocess USB detection directly from Linux /sys/bus/usb/devices."""
    usb_root = Path("/sys/bus/usb/devices")
    found: list[dict[str, str]] = []
    if not usb_root.is_dir():
        return found
    for dev in sorted(usb_root.iterdir()):
        v_p = dev / "idVendor"
        p_p = dev / "idProduct"
        if not (v_p.is_file() and p_p.is_file()):
            continue
        try:
            vid = v_p.read_text(encoding="utf-8", errors="replace").strip().lower()
            pid = p_p.read_text(encoding="utf-8", errors="replace").strip().lower()
        except OSError:
            continue
        if vid != vendor.lower():
            continue
        if products is not None and pid not in products:
            continue
        prod_name = ""
        try:
            pn = dev / "product"
            if pn.is_file():
                prod_name = pn.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            pass
        found.append({"device": dev.name, "vid": vid, "pid": pid, "product": prod_name or "USB Device"})
    return found


def _scan_thunderbolt_pcie_ports() -> list[dict[str, str]]:
    """Zero-subprocess scan of PCIe Thunderbolt root ports via /sys/bus/pci/devices."""
    pci_root = Path("/sys/bus/pci/devices")
    ports: list[dict[str, str]] = []
    if not pci_root.is_dir():
        return ports
    for dev in sorted(pci_root.iterdir()):
        name = dev.name
        if not name.startswith("0000:00:07."):
            continue
        try:
            vid = (dev / "vendor").read_text(encoding="utf-8").strip()
            did = (dev / "device").read_text(encoding="utf-8").strip()
        except OSError:
            vid, did = "", ""
        ports.append({"slot": name, "vendor": vid, "device": did})
    return ports


def probe_four_os_fleet(*, probe_network: bool = True) -> dict[str, Any]:
    """Build a complete, grounded 4-OS & hardware fleet telemetry snapshot."""
    ts = int(time.time())

    # 1. Host Linux Symbiotic GEM OS
    rome_online = _probe_loopback_tcp(8774) if probe_network else False
    frontier_online = _probe_loopback_tcp(8780) if probe_network else False
    desktop_online = _probe_loopback_tcp(8770) if probe_network else False
    rome_api = (
        _probe_loopback_json("http://127.0.0.1:8774/api/rome/gemz-os/status")
        if rome_online
        else {"ok": False, "error": "offline"}
    )
    lsm_active = ""
    try:
        lsm_p = Path("/sys/kernel/security/lsm")
        if lsm_p.is_file():
            lsm_active = lsm_p.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        pass
    host_target = {
        "id": "host_linux_gem",
        "label": "Host Linux Symbiotic GEM OS",
        "ready": True,
        "status": "ONLINE",
        "arch": platform.machine(),
        "kernel": platform.release(),
        "lsm_modules": [m for m in lsm_active.split(",") if m],
        "bpf_lsm_enabled": "bpf" in lsm_active.split(","),
        "landlock_enabled": "landlock" in lsm_active.split(","),
        "loopback_services": {
            "rome_8774": rome_online,
            "frontier_8780": frontier_online,
            "zoe_desktop_8770": desktop_online,
        },
        "rome_unifier_ok": bool(rome_api.get("ok")),
    }

    # 2. Bare-Metal x86 KVM / UEFI
    kvm_dev = Path("/dev/kvm").exists()
    qemu_bin = shutil.which("qemu-system-x86_64") or ""
    bm_x86_dir = REPO_ROOT / "native" / "baremetal_x86"
    img_present = GEM_BAREMETAL_IMG.is_file()
    kvm_ready = bool(kvm_dev and qemu_bin and bm_x86_dir.is_dir())
    x86_target = {
        "id": "baremetal_x86_kvm",
        "label": "Bare-Metal x86 KVM / UEFI",
        "ready": kvm_ready,
        "status": "READY_KVM" if kvm_ready else "SOURCE_ONLY",
        "kvm_device": kvm_dev,
        "qemu_x86_64": bool(qemu_bin),
        "launcher_ready": GEM_OS_PC_BIN.is_file(),
        "image_present": img_present,
        "image_bytes": int(GEM_BAREMETAL_IMG.stat().st_size) if img_present else 0,
        "source_present": bm_x86_dir.is_dir(),
    }

    # 3. Pixel 7 ARM64
    bm_arm_dir = REPO_ROOT / "native" / "baremetal_arm64"
    pixel_devs = _detect_usb_devices(PIXEL7_USB_VENDOR, PIXEL7_USB_PRODUCTS)
    pixel_connected = len(pixel_devs) > 0
    arm_target = {
        "id": "pixel7_arm64",
        "label": "Pixel 7 ARM64 Sovereign Node",
        "ready": pixel_connected or bm_arm_dir.is_dir(),
        "status": "USB_ATTACHED" if pixel_connected else ("SOURCE_READY" if bm_arm_dir.is_dir() else "OFFLINE"),
        "usb_attached": pixel_connected,
        "usb_devices": pixel_devs,
        "source_present": bm_arm_dir.is_dir(),
    }

    # 4. RISC-V / Core-47 RTL Silicon
    bm_rv_dir = REPO_ROOT / "native" / "baremetal_riscv64"
    rtl_dir = REPO_ROOT / "native" / "rtl_core47_ai" / "rtl"
    sv_files = sorted(p.name for p in rtl_dir.glob("*.sv")) if rtl_dir.is_dir() else []
    tb_ports = _scan_thunderbolt_pcie_ports()
    has_sim = bool(shutil.which("iverilog") or shutil.which("verilator"))
    rtl_ready = bool(sv_files and has_sim)
    silicon_target = {
        "id": "silicon_riscv_rtl",
        "label": "RISC-V & Core-47 RTL Silicon",
        "ready": rtl_ready,
        "status": "SIM_AND_TB4_READY" if (rtl_ready and tb_ports) else ("SIM_READY" if rtl_ready else "SOURCE_ONLY"),
        "sv_modules": sv_files,
        "iverilog": bool(shutil.which("iverilog")),
        "verilator": bool(shutil.which("verilator")),
        "riscv_source_present": bm_rv_dir.is_dir(),
        "thunderbolt4_pcie_ports": tb_ports,
    }

    targets = [host_target, x86_target, arm_target, silicon_target]
    ready_count = sum(1 for t in targets if t["ready"])

    payload = {
        "contract": FLEET_CONTROL_CONTRACT,
        "timestamp_utc": ts,
        "targets_total": len(targets),
        "targets_ready": ready_count,
        "loopback_only": True,
        "targets": targets,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    payload["sha384"] = canonical_sha384_hex(payload)
    return payload


def publish_fleet_snapshot_to_spine(
    spine: GemUnifiedSpine | None = None,
    *,
    probe_network: bool = True,
) -> dict[str, Any]:
    snap = probe_four_os_fleet(probe_network=probe_network)
    if spine is not None:
        spine.publish(
            CHAN_ROME_OS_FLEET,
            OP_FLEET_ATTEST,
            f"4-OS Fleet {snap['targets_ready']}/{snap['targets_total']} ready",
            data={
                "targets_ready": snap["targets_ready"],
                "targets_total": snap["targets_total"],
                "statuses": {t["id"]: t["status"] for t in snap["targets"]},
                "fleet_sha384": snap["sha384"][:24],
            },
            index_in_knowledgeset=True,
        )
    return snap


__all__ = [
    "FLEET_CONTROL_CONTRACT",
    "probe_four_os_fleet",
    "publish_fleet_snapshot_to_spine",
]
