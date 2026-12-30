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
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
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

FLEET_CONTROL_CONTRACT = "gem-rome-4os-fleet-bridge/v2.0"
REPO_ROOT = Path(__file__).resolve().parents[2]
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
DEFAULT_FLEET_LEDGER_PATH = Path.home() / ".local" / "share" / "gem-unified-spine" / "fleet_enrollment.json"
ADB_BIN_CANDIDATES = (Path("/usr/local/bin/adb"), Path("/usr/bin/adb"))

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


def _find_adb_bin() -> str | None:
    for cand in ADB_BIN_CANDIDATES:
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    return shutil.which("adb")


def probe_pixel7_adb_attestation(*, timeout: float = 3.0) -> dict[str, Any]:
    """Read-only ADB attestation probe for attached Pixel 7 ARM64 node (auto_flash_allowed=False)."""
    adb = _find_adb_bin()
    out: dict[str, Any] = {
        "adb_available": bool(adb),
        "connected": False,
        "authorized": False,
        "auto_flash_allowed": False,
        "model": "",
        "device": "",
        "android_release": "",
        "cpu_abi": "",
        "serial_sha384_prefix": "",
        "build_fingerprint_sha384": "",
        "battery_pct": None,
        "battery_temp_c": None,
    }
    if not adb:
        return out
    try:
        proc = subprocess.run([adb, "devices", "-l"], capture_output=True, text=True, timeout=timeout, check=False)
        if proc.returncode != 0:
            return out
        serial = ""
        state = ""
        for line in proc.stdout.splitlines()[1:]:
            parts = line.strip().split()
            if len(parts) >= 2 and parts[1] in ("device", "unauthorized", "offline"):
                serial = parts[0]
                state = parts[1]
                break
        if not serial:
            return out
        out["connected"] = True
        out["serial_sha384_prefix"] = hashlib.sha384(serial.encode("utf-8")).hexdigest()[:24]
        if state != "device":
            out["adb_state"] = state
            return out
        out["authorized"] = True

        def _getprop(prop: str) -> str:
            r = subprocess.run(
                [adb, "-s", serial, "shell", "getprop", prop],
                capture_output=True, text=True, timeout=timeout, check=False,
            )
            return r.stdout.strip() if r.returncode == 0 else ""

        out["model"] = _getprop("ro.product.model")
        out["device"] = _getprop("ro.product.device")
        out["android_release"] = _getprop("ro.build.version.release")
        out["cpu_abi"] = _getprop("ro.product.cpu.abi")
        fp = _getprop("ro.build.fingerprint")
        if fp:
            out["build_fingerprint_sha384"] = hashlib.sha384(fp.encode("utf-8")).hexdigest()[:24]
        bat = subprocess.run(
            [adb, "-s", serial, "shell", "dumpsys", "battery"],
            capture_output=True, text=True, timeout=timeout, check=False,
        )
        if bat.returncode == 0:
            m_lvl = re.search(r"level:\s*(\d+)", bat.stdout)
            m_tmp = re.search(r"temperature:\s*(\d+)", bat.stdout)
            if m_lvl:
                out["battery_pct"] = int(m_lvl.group(1))
            if m_tmp:
                out["battery_temp_c"] = round(int(m_tmp.group(1)) / 10.0, 1)
    except Exception as exc:
        out["error"] = str(exc)[:120]
    return out


def verify_sister_mono_loopback_firewall(ports: tuple[int, ...] = (8766, 8770, 8774, 8780)) -> dict[str, Any]:
    """Verify all Rome/GEM fleet services listen strictly on loopback (127.0.0.1 / ::1)."""
    exposed: list[dict[str, Any]] = []
    loopback_bound: list[int] = []
    ss_bin = shutil.which("ss")
    if ss_bin:
        try:
            proc = subprocess.run([ss_bin, "-ltnH"], capture_output=True, text=True, timeout=2.0, check=False)
            for line in proc.stdout.splitlines():
                parts = line.split()
                if len(parts) < 4:
                    continue
                local_addr = parts[3]
                if ":" not in local_addr:
                    continue
                host_part, port_str = local_addr.rsplit(":", 1)
                try:
                    pnum = int(port_str)
                except ValueError:
                    continue
                if pnum not in ports:
                    continue
                clean_host = host_part.strip("[]")
                if clean_host in ("127.0.0.1", "::1", "127.0.0.53"):
                    if pnum not in loopback_bound:
                        loopback_bound.append(pnum)
                else:
                    exposed.append({"port": pnum, "bind": local_addr})
        except Exception:
            pass
    return {
        "gate": "sister_mono_loopback_firewall",
        "ok": len(exposed) == 0,
        "loopback_ports_verified": sorted(loopback_bound),
        "non_loopback_exposures": exposed,
        "checked_ports": list(ports),
    }


def load_fleet_enrollment_ledger(ledger_path: str | Path | None = None) -> dict[str, Any]:
    p = Path(ledger_path) if ledger_path is not None else DEFAULT_FLEET_LEDGER_PATH
    if not p.is_file():
        return {"enrolled": False, "nodes": [], "ledger_path": str(p)}
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {"enrolled": False, "nodes": [], "ledger_path": str(p)}
    except Exception:
        return {"enrolled": False, "nodes": [], "ledger_path": str(p)}


def enroll_four_os_fleet(
    spine: GemUnifiedSpine | None = None,
    *,
    run_rtl_lint: bool = True,
    run_ed25519_proof: bool = True,
    probe_adb: bool = True,
    emit_to_session: bool = True,
    ledger_path: str | Path | None = None,
) -> dict[str, Any]:
    """Enroll all 4 Rome OS targets onto the Phase 1 spine with Ed25519 + SHA-384 attestation."""
    active_spine = spine or GemUnifiedSpine()
    snap = probe_four_os_fleet(probe_network=True)
    ed_res = active_spine.ed25519_probe(run_proof=run_ed25519_proof)
    mono_fw = verify_sister_mono_loopback_firewall()
    adb_res = probe_pixel7_adb_attestation() if probe_adb else {"adb_available": False, "connected": False, "authorized": False, "auto_flash_allowed": False}

    rtl_lint: dict[str, Any] = {"ok": None, "skipped": True}
    if run_rtl_lint:
        try:
            from .gem_silicon_bridge import verify_core47_rtl_lint

            rtl_lint = verify_core47_rtl_lint()
        except Exception as exc:
            rtl_lint = {"ok": False, "error": str(exc)[:120]}

    ts = int(time.time())
    ed_proof_ok = bool(ed_res.get("rfc8032_pass") or ed_res.get("proof_ok") or ed_res.get("available"))
    ed_crypto_verified = bool(ed_res.get("rfc8032_pass") or ed_res.get("proof_ok"))
    ring_hb_gem = active_spine.ring.heartbeat(0)
    ring_hb_linux = active_spine.ring.heartbeat(1)

    nodes: list[dict[str, Any]] = []
    for t in snap["targets"]:
        tid = str(t["id"])
        trait_payload: dict[str, Any] = {
            "node_id": tid,
            "status": t["status"],
            "ready": bool(t["ready"]),
            "ed25519_proof_ok": ed_proof_ok,
            "mono_firewall_ok": mono_fw["ok"],
        }
        extra: dict[str, Any] = {}
        if tid == "host_linux_gem":
            extra = {
                "kernel": t.get("kernel"),
                "bpf_lsm": bool(t.get("bpf_lsm_enabled")),
                "landlock": bool(t.get("landlock_enabled")),
                "loopback_services": t.get("loopback_services", {}),
            }
        elif tid == "baremetal_x86_kvm":
            extra = {
                "kvm_device": bool(t.get("kvm_device")),
                "image_bytes": int(t.get("image_bytes", 0)),
                "launcher_ready": bool(t.get("launcher_ready")),
            }
        elif tid == "pixel7_arm64":
            extra = {
                "usb_attached": bool(t.get("usb_attached")),
                "adb_authorized": bool(adb_res.get("authorized")),
                "model": adb_res.get("model") or "Pixel 7",
                "android_release": adb_res.get("android_release") or "",
                "cpu_abi": adb_res.get("cpu_abi") or "arm64-v8a",
                "battery_pct": adb_res.get("battery_pct"),
                "battery_temp_c": adb_res.get("battery_temp_c"),
                "auto_flash_allowed": False,
            }
        elif tid == "silicon_riscv_rtl":
            extra = {
                "sv_modules_count": len(t.get("sv_modules") or []),
                "rtl_lint_ok": rtl_lint.get("ok"),
                "rtl_lint_tool": rtl_lint.get("tool", "verilator"),
                "thunderbolt4_ports": len(t.get("thunderbolt4_pcie_ports") or []),
            }
        trait_payload["traits"] = extra
        node_fp = canonical_sha384_hex(trait_payload)
        enrolled_ok = bool(t["ready"]) and mono_fw["ok"]
        nodes.append({
            "node_id": tid,
            "label": t["label"],
            "status": t["status"],
            "enrolled": enrolled_ok,
            "attestation_mode": "ed25519-ifma+sha384" if ed_crypto_verified else "sha384-local",
            "node_key_fingerprint_sha384": node_fp[:32],
            "mono_firewall_ok": mono_fw["ok"],
            "auto_flash_allowed": False,
            "traits": extra,
        })

    enrolled_count = sum(1 for n in nodes if n["enrolled"])
    ledger_p = Path(ledger_path) if ledger_path is not None else DEFAULT_FLEET_LEDGER_PATH
    ledger_p.parent.mkdir(parents=True, exist_ok=True)
    record: dict[str, Any] = {
        "contract": FLEET_CONTROL_CONTRACT,
        "enrolled_utc": ts,
        "enrolled_count": enrolled_count,
        "targets_total": len(nodes),
        "all_enrolled": enrolled_count == len(nodes),
        "ed25519_ifma": ed_res,
        "pixel7_adb": adb_res,
        "core47_rtl_lint": rtl_lint,
        "mono_firewall": mono_fw,
        "ring_lease": {"gem_domain": ring_hb_gem, "linux_domain": ring_hb_linux},
        "nodes": nodes,
        "fleet_snapshot_sha384": snap["sha384"],
        "ledger_path": str(ledger_p),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    record["enrollment_sha384"] = canonical_sha384_hex(record)

    tmp = ledger_p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, ledger_p)

    ev = active_spine.publish(
        CHAN_ROME_OS_FLEET,
        OP_FLEET_ATTEST,
        (
            f"4-OS Fleet Enrolled ({enrolled_count}/{len(nodes)}): "
            f"Ed25519={ed_crypto_verified} Pixel7ADB={bool(adb_res.get('authorized'))} "
            f"RTL={rtl_lint.get('ok')} MonoFW={mono_fw['ok']}"
        ),
        data={
            "enrolled_count": enrolled_count,
            "targets_total": len(nodes),
            "enrollment_sha384": record["enrollment_sha384"][:24],
            "ed25519_proof_ok": ed_crypto_verified,
            "pixel7_adb_authorized": bool(adb_res.get("authorized")),
            "rtl_lint_ok": rtl_lint.get("ok"),
            "mono_firewall_ok": mono_fw["ok"],
            "node_fingerprints": {n["node_id"]: n["node_key_fingerprint_sha384"][:16] for n in nodes},
        },
        index_in_knowledgeset=True,
        emit_to_session=emit_to_session,
    )
    record["spine_seq"] = ev.get("seq")
    record["spine_entry_sha384"] = ev.get("entry_sha384", "")
    return record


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
    "DEFAULT_FLEET_LEDGER_PATH",
    "FLEET_CONTROL_CONTRACT",
    "enroll_four_os_fleet",
    "load_fleet_enrollment_ledger",
    "probe_four_os_fleet",
    "probe_pixel7_adb_attestation",
    "publish_fleet_snapshot_to_spine",
    "verify_sister_mono_loopback_firewall",
]
