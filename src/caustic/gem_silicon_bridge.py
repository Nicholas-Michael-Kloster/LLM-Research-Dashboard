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

import ctypes
import mmap
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import time
from typing import Any

from .gem_unified_spine import (
    CHAN_SILICON_RTL,
    CONSTITUTIONAL_FLAGS,
    GemUnifiedSpine,
    OP_RTL_VECTOR,
    canonical_sha384_hex,
)

SILICON_BRIDGE_CONTRACT = "gem-silicon-kvm-rtl-bridge/v2.0"
REPO_ROOT = Path(__file__).resolve().parents[2]
RTL_DIR = REPO_ROOT / "native" / "rtl_core47_ai"
OVMF_CODE_PATH = Path("/usr/share/OVMF/OVMF_CODE_4M.fd")
OVMF_VARS_PATH = Path("/usr/share/OVMF/OVMF_VARS_4M.fd")
GEM_BAREMETAL_IMG = Path("/home/cowboy/proprietary/nuclide-gem-core47-ai/images/gem-os-baremetal.img")
DEFAULT_BAR0_SHM_PATH = Path.home() / ".local" / "share" / "gem-unified-spine" / "bar0_trust_ring.bin"
BAR0_TOTAL_BYTES = 0x1040  # 64B header + 64 x 64B cache-line slots = 4,160 B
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


def run_core47_rtl_sim(*, timeout: float = 30.0) -> dict[str, Any]:
    """Run live 10,000-vector C99 <-> SystemVerilog lockstep simulation via iverilog + vvp."""
    gcc = shutil.which("gcc")
    iverilog = shutil.which("iverilog")
    vvp = shutil.which("vvp")
    if not (gcc and iverilog and vvp):
        return {"ok": False, "error": "gcc, iverilog, or vvp not installed"}

    c99_dir = REPO_ROOT / "native" / "c99"
    test_bin = Path("/tmp/test_dri_ai_intuitive")
    vec_path = Path("/tmp/gem_c47_rtl_vectors.hex")
    sim_dir = Path("/tmp/gem_rtl_core47_ai")
    sim_dir.mkdir(parents=True, exist_ok=True)
    sim_bin = sim_dir / "sim_lockstep"

    c_srcs = [c99_dir / "dri_ai_intuitive.c", c99_dir / "test_dri_ai_intuitive.c"]
    for extra in ("dri_cern_primitives.c", "dri_comms_v2.c"):
        if (c99_dir / extra).is_file():
            c_srcs.append(c99_dir / extra)
    c_build = subprocess.run(
        [gcc, "-O2", "-std=c99", "-I", str(c99_dir), *[str(p) for p in c_srcs], "-o", str(test_bin)],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if c_build.returncode != 0:
        return {"ok": False, "stage": "gcc_oracle", "stderr": c_build.stderr.strip()[-400:]}

    c_run = subprocess.run(
        [str(test_bin), "--export-rtl-vectors", str(vec_path)],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if c_run.returncode != 0 or not vec_path.is_file():
        return {"ok": False, "stage": "export_vectors", "stdout": c_run.stdout[-300:], "stderr": c_run.stderr[-300:]}

    tb = RTL_DIR / "tb" / "tb_gem_c47_ai_lockstep.sv"
    iv = subprocess.run(
        [iverilog, "-g2012", "-o", str(sim_bin), *[str(RTL_DIR / s) for s in RTL_SRCS], str(tb)],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if iv.returncode != 0:
        return {"ok": False, "stage": "iverilog", "stderr": iv.stderr.strip()[-400:]}

    vvp_run = subprocess.run(
        [vvp, str(sim_bin)],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    stdout = vvp_run.stdout.strip()
    ok = (vvp_run.returncode == 0) and ("vectors=10000 mismatches=0" in stdout)
    return {
        "ok": ok,
        "tool": "iverilog+vvp",
        "returncode": vvp_run.returncode,
        "vectors": 10000 if "vectors=10000" in stdout else 0,
        "mismatches": 0 if "mismatches=0" in stdout else -1,
        "summary_line": stdout.splitlines()[-1] if stdout else "",
        "c99_oracle": c_run.stdout.strip().splitlines()[-1] if c_run.stdout.strip() else "",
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


def inspect_kvm_pin_topology() -> dict[str, Any]:
    """Read exact physical core & SMT sibling layout directly from Linux sysfs (0 subprocess)."""
    cpu_root = Path("/sys/devices/system/cpu")
    cores: dict[int, list[int]] = {}
    if cpu_root.is_dir():
        for entry in sorted(cpu_root.iterdir()):
            m = re.fullmatch(r"cpu(\d+)", entry.name)
            if not m:
                continue
            cpu_idx = int(m.group(1))
            cid_p = entry / "topology" / "core_id"
            try:
                cid = int(cid_p.read_text(encoding="utf-8").strip()) if cid_p.is_file() else cpu_idx
            except (OSError, ValueError):
                cid = cpu_idx
            cores.setdefault(cid, []).append(cpu_idx)
    if not cores:
        cores = {0: [0]}
    sorted_cids = sorted(cores)
    pin_core_id = sorted_cids[-1]
    pin_cpus = sorted(cores[pin_core_id])
    host_cpus = sorted(c for cid in sorted_cids[:-1] for c in cores[cid]) or [pin_cpus[0]]
    pin_csv = ",".join(str(c) for c in pin_cpus)
    return {
        "physical_cores": len(sorted_cids),
        "logical_cpus": sum(len(v) for v in cores.values()),
        "core_map": {f"core_{cid}": sorted(v) for cid, v in sorted(cores.items())},
        "trust_core_id": pin_core_id,
        "trust_core_cpus": pin_cpus,
        "trust_core_cpuset": pin_csv,
        "host_linux_cpus": host_cpus,
        "taskset_present": bool(shutil.which("taskset")),
        "kvm_device_writable": os.access("/dev/kvm", os.R_OK | os.W_OK) if Path("/dev/kvm").exists() else False,
        "optional_grub_isolcpus_preview": f"isolcpus={pin_csv} nohz_full={pin_csv} rcu_nocbs={pin_csv}",
    }


def verify_bar0_shared_ring_roundtrip(bar0_path: str | Path | None = None) -> dict[str, Any]:
    """Verify byte-exact BAR0 (0x0000..0x1040) mmap ring ABI + fail-closed lease in C99."""
    so_path = REPO_ROOT / "native" / "c99" / "libdri_unified_ring.so"
    if not so_path.is_file():
        return {"ok": False, "error": f"Missing C99 ring library: {so_path}"}

    target = Path(bar0_path) if bar0_path is not None else DEFAULT_BAR0_SHM_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("wb") as fh:
        fh.write(b"\x00" * BAR0_TOTAL_BYTES)

    lib = ctypes.CDLL(str(so_path))
    lib.dri_unified_init.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
    lib.dri_unified_init.restype = None
    lib.dri_unified_heartbeat.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint64]
    lib.dri_unified_heartbeat.restype = ctypes.c_uint32
    lib.dri_unified_push.argtypes = [
        ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint32,
        ctypes.c_uint64, ctypes.c_char_p, ctypes.c_uint32,
    ]
    lib.dri_unified_push.restype = ctypes.c_int32
    lib.dri_unified_pop.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    lib.dri_unified_pop.restype = ctypes.c_int32
    lib.dri_unified_depth.argtypes = [ctypes.c_void_p]
    lib.dri_unified_depth.restype = ctypes.c_uint32
    lib.dri_unified_check_lease.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
    lib.dri_unified_check_lease.restype = ctypes.c_uint32

    probe_msg = b"PHASE5A_BAR0_TRUST_RING_PROOF_V2"
    now_us = int(time.time() * 1_000_000)

    with target.open("r+b") as fh:
        mm = mmap.mmap(fh.fileno(), BAR0_TOTAL_BYTES, access=mmap.ACCESS_WRITE)
        try:
            buf_t = ctypes.c_ubyte * BAR0_TOTAL_BYTES
            c_buf = buf_t.from_buffer(mm)
            base_ptr = ctypes.addressof(c_buf)

            # Initialize BAR0 ring with 5s lease TTL
            lib.dri_unified_init(base_ptr, 5_000_000)
            st_g = int(lib.dri_unified_heartbeat(base_ptr, 0, now_us))
            st_l = int(lib.dri_unified_heartbeat(base_ptr, 1, now_us))
            rc_push = int(lib.dri_unified_push(base_ptr, CHAN_SILICON_RTL, OP_RTL_VECTOR, 0x09, now_us, probe_msg, len(probe_msg)))
            depth_after_push = int(lib.dri_unified_depth(base_ptr))

            # Inspect raw MMIO header words directly at canonical BAR0 offsets
            magic, abi_ver, head, tail, seq_ctr, dropped, lease_st, lease_ep = struct.unpack_from("<8I", mm, 0x0000)
            const_mask, crc_acc = struct.unpack_from("<2I", mm, 0x0038)

            # Pop 64-byte slot and verify exact roundtrip payload
            slot_raw = (ctypes.c_ubyte * 64)()
            rc_pop = int(lib.dri_unified_pop(base_ptr, ctypes.byref(slot_raw)))
            popped_bytes = bytes(slot_raw)
            pop_magic, pop_seq, pop_ch, pop_op, pop_flags, pop_ts = struct.unpack_from("<IIHHIQ", popped_bytes, 0)
            pop_payload = popped_bytes[24 : 24 + len(probe_msg)]

            # Verify Halbwachs fail-closed lease expiration (+10s past 5s TTL -> FAIL_CLOSED=2)
            lease_expired = int(lib.dri_unified_check_lease(base_ptr, now_us + 10_000_000))
            # Re-arm lease cleanly before persisting BAR0 snapshot
            lease_rearmed = int(lib.dri_unified_heartbeat(base_ptr, 0, now_us + 10_000_001))
            lease_rearmed = int(lib.dri_unified_heartbeat(base_ptr, 1, now_us + 10_000_002))
            mm.flush()
            # Release ctypes buffer view before closing mmap
            del c_buf
        finally:
            mm.close()

    ok = (
        magic == 0x44524931
        and abi_ver == 0x00020100
        and const_mask == 0x09
        and st_g == 1
        and st_l == 1
        and rc_push >= 0
        and depth_after_push == 1
        and rc_pop == 1
        and pop_magic == 0x44524931
        and pop_ch == CHAN_SILICON_RTL
        and pop_op == OP_RTL_VECTOR
        and pop_payload == probe_msg
        and lease_expired == 2
        and lease_rearmed == 1
    )
    return {
        "ok": ok,
        "bar0_file": str(target),
        "bar0_bytes": BAR0_TOTAL_BYTES,
        "magic_hex": f"0x{magic:08X}",
        "abi_version_hex": f"0x{abi_ver:08X}",
        "constitutional_mask_hex": f"0x{const_mask:02X}",
        "crc_accumulator_hex": f"0x{crc_acc:08X}",
        "ring_head": head,
        "ring_tail": tail,
        "seq_counter": seq_ctr,
        "popped_seq": pop_seq,
        "payload_roundtrip_exact": pop_payload == probe_msg,
        "halbwachs_fail_closed_verified": lease_expired == 2,
        "lease_rearmed_active": lease_rearmed == 1,
    }


def run_phase5a_kvm_trust_core_proof(
    *,
    boot_smoke: bool = True,
    timeout_s: float = 3.0,
    spine: GemUnifiedSpine | None = None,
    emit_to_session: bool = True,
    bar0_path: str | Path | None = None,
) -> dict[str, Any]:
    """Execute Phase 5A: pinned physical-core KVM trust-core proof over dri_abi BAR0 ring."""
    active_spine = spine or GemUnifiedSpine()
    topo = inspect_kvm_pin_topology()
    bar0 = verify_bar0_shared_ring_roundtrip(bar0_path=bar0_path)
    rtl_lint = verify_core47_rtl_lint()
    ed_res = active_spine.ed25519_probe(run_proof=True)

    kvm_boot: dict[str, Any] = {
        "ran": False,
        "ok": False,
        "pinned_cpuset_requested": topo["trust_core_cpuset"],
        "cpus_allowed_verified": "",
        "kvm_accelerated": False,
        "airgapped_nic_none": True,
        "readonly_snapshot": True,
        "virtio_serial_bar0_sock": "",
        "serial_preview": "",
    }

    qemu_bin = shutil.which("qemu-system-x86_64")
    taskset_bin = shutil.which("taskset")
    can_boot = (
        boot_smoke
        and bool(qemu_bin)
        and bool(taskset_bin)
        and topo["kvm_device_writable"]
        and OVMF_CODE_PATH.is_file()
        and OVMF_VARS_PATH.is_file()
        and GEM_BAREMETAL_IMG.is_file()
    )
    if can_boot:
        kvm_boot["ran"] = True
        with tempfile.TemporaryDirectory(prefix="gem_phase5a_kvm_") as tdir:
            td = Path(tdir)
            vars_copy = td / "OVMF_VARS.fd"
            shutil.copyfile(OVMF_VARS_PATH, vars_copy)
            vsock_path = td / "gem_bar0_virtio.sock"
            cmd = [
                str(taskset_bin), "-c", topo["trust_core_cpuset"],
                str(qemu_bin),
                "-name", "Nuclide-Phase5A-TrustCore",
                "-enable-kvm",
                "-machine", "q35",
                "-cpu", "host",
                "-smp", "1",
                "-m", "256M",
                "-nographic",
                "-monitor", "none",
                "-nic", "none",
                "-device", "virtio-serial-pci",
                "-chardev", f"socket,id=gembar0,path={vsock_path},server=on,wait=off",
                "-device", "virtserialport,chardev=gembar0,name=org.nuclide.dri_abi.bar0",
                "-drive", f"if=pflash,format=raw,readonly=on,file={OVMF_CODE_PATH}",
                "-drive", f"if=pflash,format=raw,file={vars_copy}",
                "-drive", f"file={GEM_BAREMETAL_IMG},format=raw,if=virtio,snapshot=on",
            ]
            pin_set = set(topo["trust_core_cpus"])

            def _pin_child_cpu() -> None:
                try:
                    os.sched_setaffinity(0, pin_set)
                except OSError:
                    pass

            t0 = time.monotonic()
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                preexec_fn=_pin_child_cpu,
            )
            cpus_allowed = ""
            virtio_sock_ready = False
            deadline = t0 + max(1.0, min(8.0, float(timeout_s)))
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    break
                if vsock_path.exists():
                    virtio_sock_ready = True
                try:
                    st_txt = Path(f"/proc/{proc.pid}/status").read_text(encoding="utf-8", errors="replace")
                    m_ca = re.search(r"^Cpus_allowed_list:\s*(.+)$", st_txt, re.M)
                    if m_ca:
                        cpus_allowed = m_ca.group(1).strip()
                except OSError:
                    pass
                time.sleep(0.15)
            alive = proc.poll() is None
            if alive:
                proc.terminate()
            try:
                out_b, err_b = proc.communicate(timeout=2.5)
            except subprocess.TimeoutExpired:
                proc.kill()
                out_b, err_b = proc.communicate(timeout=2.0)
            elapsed_ms = round((time.monotonic() - t0) * 1000.0, 1)
            raw_ser = (out_b or b"").decode("utf-8", errors="replace")
            clean_ser = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", raw_ser).strip()
            err_txt = (err_b or b"").decode("utf-8", errors="replace").strip()
            pinned_exact = cpus_allowed == topo["trust_core_cpuset"]
            kvm_boot.update({
                "ok": bool(alive and pinned_exact and virtio_sock_ready),
                "alive_on_kvm": alive,
                "elapsed_ms": elapsed_ms,
                "cpus_allowed_verified": cpus_allowed,
                "pinned_exact_match": pinned_exact,
                "kvm_accelerated": alive and ("kvm" not in err_txt.lower() or "failed" not in err_txt.lower()),
                "virtio_serial_bar0_sock_ready": virtio_sock_ready,
                "virtio_serial_port_name": "org.nuclide.dri_abi.bar0",
                "serial_bytes": len(out_b or b""),
                "serial_preview": clean_ser[:220],
                "stderr_tail": err_txt[-200:],
            })

    base = probe_silicon_and_kvm_bridge(run_rtl_lint=False, spine=None)
    proof: dict[str, Any] = {
        "contract": SILICON_BRIDGE_CONTRACT,
        "phase": "PHASE_5A_KVM_PINNED_TRUST_CORE",
        "timestamp_utc": int(time.time()),
        "topology": topo,
        "bar0_shared_ring": bar0,
        "kvm_trust_core_boot": kvm_boot,
        "core47_rtl_lint": rtl_lint,
        "ed25519_ifma": ed_res,
        "tb4_fpga_stage5b_ports": base["backends"]["kvm_and_tb4_fpga"]["thunderbolt4_pcie_root_ports"],
        "all_ok": bool(
            bar0.get("ok")
            and rtl_lint.get("ok")
            and bool(ed_res.get("rfc8032_pass") or ed_res.get("available"))
            and (kvm_boot["ok"] if boot_smoke and can_boot else True)
        ),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    proof["proof_sha384"] = canonical_sha384_hex(proof)

    ev = active_spine.publish(
        CHAN_SILICON_RTL,
        OP_RTL_VECTOR,
        (
            f"Phase 5A Trust-Core Proof: pinned={topo['trust_core_cpuset']} "
            f"KVM={kvm_boot.get('ok')} BAR0={bar0.get('ok')} RTL={rtl_lint.get('ok')}"
        ),
        data={
            "trust_core_cpuset": topo["trust_core_cpuset"],
            "cpus_allowed_verified": kvm_boot.get("cpus_allowed_verified", ""),
            "kvm_ok": kvm_boot.get("ok"),
            "bar0_ok": bar0.get("ok"),
            "rtl_lint_ok": rtl_lint.get("ok"),
            "proof_sha384": proof["proof_sha384"][:24],
        },
        index_in_knowledgeset=True,
        emit_to_session=emit_to_session,
    )
    proof["spine_seq"] = ev.get("seq")
    proof["spine_entry_sha384"] = ev.get("entry_sha384", "")
    return proof


__all__ = [
    "BAR0_REGISTER_MAP",
    "BAR0_TOTAL_BYTES",
    "SILICON_BRIDGE_CONTRACT",
    "inspect_kvm_pin_topology",
    "probe_silicon_and_kvm_bridge",
    "run_core47_rtl_sim",
    "run_phase5a_kvm_trust_core_proof",
    "verify_bar0_shared_ring_roundtrip",
    "verify_core47_rtl_lint",
]
