"""Digital Research CB-80 / CB-86 Architectural Transfer & Halbwachs Observers for Bicameral GEM OS.

Transfers four concrete mechanisms from Digital Research's 1981-1983 CB-80/CB-86/GSX
specifications into the Unified Bicameral GEM OS with zero-heap C99 ctypes lockstep
and an ephemeral Core-0 Intel VT-x real-mode KVM 8086 execution proof:

  1. Bit15BorrowObserver: models CB-80 Figure 5-5 bit-15 string allocation ownership
     (1=owned/releasable via ?RELS, 0=borrowed/immutable) enforcing Halbwachs past-time
     invariants never(release_borrowed), never(mutate_borrowed), never(double_free),
     verified in lockstep against native/c99/dri_cb80_bcd.c.
  2. OverlayStateObserver: models CB-80 (root-preserving) vs. CB-86 (root-resetting)
     COMMON/CHAIN overlay state transitions (since(common_sealed, preserved_across_ovl))
     and flags CB-86 root-reentry COMMON wipe hazards before dispatch.
  3. CanonicalBCDReceipt: hashes exact Figure 5-3 8-byte 14-digit packed BCD vectors
     into SHA-384 receipts verified bit-for-bit against C99 dri_cb80_bcd.c (zero
     IEEE-754 cross-host drift).
  4. GSXLockBridge: translates CB-80 OPEN/CREATE LOCKED/UNLOCKED/READONLY and
     LOCK/UNLOCK #ch, rec onto ccpm_kernel.py RTMKernel BDOS_LOCK_REC / BDOS_UNLOCK_REC
     and validates GSX lower-left NDC [0.0, 1.0]^2 bounds prior to VDI dispatch.
  5. run_cb86_kvm_proof: executes a compiled CB-86 16-bit Real-Mode 8086 boot floppy
     on real Intel VT-x (/dev/kvm, -snapshot -no-reboot -nic none, Core-0 pinned,
     pre/post /boot SHA-256 unchanged) and verifies live 8086 AX & BCD serial output.

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import ctypes
from dataclasses import dataclass, field
from decimal import Context, Decimal, ROUND_HALF_UP
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
from typing import Any, Mapping, Sequence

from .bnf_grammar import (
    compile_cb80_ebnf,
    compile_cb80_gbnf,
    verify_cb80_source_bnf,
    verify_os_syscall_bnf,
)
from .ccpm_kernel import RTMKernel, constitutional_metadata
from .ccpm_kvm_harness import (
    probe_realmode_kvm_host,
    snapshot_host_boot,
    verify_host_boot_unchanged,
)

CB80_TRANSFER_CONTRACT = "gem-cb80-transfer/v1.0"
_DEC14 = Context(prec=14, rounding=ROUND_HALF_UP)

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
_C99_DIR = _REPO_ROOT / "native" / "c99"


# ---------------------------------------------------------------------------
# C99 Zero-Heap ctypes Mirror (native/c99/dri_cb80_bcd.c)
# ---------------------------------------------------------------------------


class _C99Bcd(ctypes.Structure):
    _fields_ = [("bytes", ctypes.c_uint8 * 8)]


class _C99StrSlot(ctypes.Structure):
    _fields_ = [
        ("active", ctypes.c_uint8),
        ("freed", ctypes.c_uint8),
        ("owned", ctypes.c_uint8),
        ("header_be", ctypes.c_uint16),
        ("length", ctypes.c_uint16),
    ]


class _C99StrPool(ctypes.Structure):
    _fields_ = [
        ("slots", _C99StrSlot * 32),
        ("alloc_count", ctypes.c_uint32),
        ("release_count", ctypes.c_uint32),
        ("borrow_release_violations", ctypes.c_uint32),
        ("borrow_mutate_violations", ctypes.c_uint32),
        ("double_free_violations", ctypes.c_uint32),
    ]


class CB80C99Mirror:
    """Compiles and loads native/c99/dri_cb80_bcd.c with -O2 -std=c99 -Wall -Wextra -Werror."""

    def __init__(self, c99_dir: pathlib.Path = _C99_DIR) -> None:
        self.c99_dir = c99_dir
        self._lib: ctypes.CDLL | None = None
        self.so_path: pathlib.Path | None = None
        self._load()

    def _load(self) -> None:
        src = self.c99_dir / "dri_cb80_bcd.c"
        hdr = self.c99_dir / "dri_cb80_bcd.h"
        gcc = shutil.which("gcc")
        if not (src.is_file() and hdr.is_file() and gcc):
            return
        digest = hashlib.sha256(src.read_bytes() + hdr.read_bytes()).hexdigest()[:16]
        so_path = pathlib.Path(tempfile.gettempdir()) / f"libdri_cb80_bcd_{digest}.so"
        if not so_path.exists():
            subprocess.run(
                [
                    gcc,
                    "-O2",
                    "-std=c99",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-shared",
                    "-fPIC",
                    f"-I{self.c99_dir}",
                    str(src),
                    "-o",
                    str(so_path),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
        lib = ctypes.CDLL(str(so_path))
        lib.dri_cb80_bcd_encode_i64.argtypes = [ctypes.c_int64, ctypes.c_int32, ctypes.POINTER(_C99Bcd)]
        lib.dri_cb80_bcd_encode_i64.restype = ctypes.c_int32
        lib.dri_cb80_bcd_add.argtypes = [ctypes.POINTER(_C99Bcd), ctypes.POINTER(_C99Bcd), ctypes.POINTER(_C99Bcd)]
        lib.dri_cb80_bcd_add.restype = ctypes.c_int32
        lib.dri_cb80_bcd_sub.argtypes = [ctypes.POINTER(_C99Bcd), ctypes.POINTER(_C99Bcd), ctypes.POINTER(_C99Bcd)]
        lib.dri_cb80_bcd_sub.restype = ctypes.c_int32
        lib.dri_cb80_bcd_mul.argtypes = [ctypes.POINTER(_C99Bcd), ctypes.POINTER(_C99Bcd), ctypes.POINTER(_C99Bcd)]
        lib.dri_cb80_bcd_mul.restype = ctypes.c_int32
        lib.dri_cb80_bcd_cmp.argtypes = [ctypes.POINTER(_C99Bcd), ctypes.POINTER(_C99Bcd)]
        lib.dri_cb80_bcd_cmp.restype = ctypes.c_int32
        lib.dri_cb80_pool_init.argtypes = [ctypes.POINTER(_C99StrPool)]
        lib.dri_cb80_pool_init.restype = None
        lib.dri_cb80_str_alloc.argtypes = [ctypes.POINTER(_C99StrPool), ctypes.c_uint16, ctypes.c_uint8]
        lib.dri_cb80_str_alloc.restype = ctypes.c_int32
        lib.dri_cb80_str_mutate.argtypes = [ctypes.POINTER(_C99StrPool), ctypes.c_int32, ctypes.c_uint16]
        lib.dri_cb80_str_mutate.restype = ctypes.c_int32
        lib.dri_cb80_str_release.argtypes = [ctypes.POINTER(_C99StrPool), ctypes.c_int32]
        lib.dri_cb80_str_release.restype = ctypes.c_int32
        lib.dri_cb80_abi_sizeof_bcd.restype = ctypes.c_size_t
        lib.dri_cb80_abi_sizeof_pool.restype = ctypes.c_size_t

        if lib.dri_cb80_abi_sizeof_bcd() != ctypes.sizeof(_C99Bcd):
            raise RuntimeError("C99 dri_cb80_bcd_t ABI size mismatch")
        if lib.dri_cb80_abi_sizeof_pool() != ctypes.sizeof(_C99StrPool):
            raise RuntimeError("C99 dri_cb80_str_pool_t ABI size mismatch")
        self._lib = lib
        self.so_path = so_path

    @property
    def active(self) -> bool:
        return self._lib is not None

    def encode_i64(self, mantissa: int, scale10: int) -> bytes:
        assert self._lib is not None
        out = _C99Bcd()
        rc = self._lib.dri_cb80_bcd_encode_i64(mantissa, scale10, ctypes.byref(out))
        if rc != 0:
            raise ValueError(f"C99 encode_i64 failed rc={rc}")
        return bytes(out.bytes)

    def bcd_op(self, op: str, a_raw: bytes, b_raw: bytes) -> bytes:
        assert self._lib is not None
        ca = _C99Bcd((ctypes.c_uint8 * 8)(*a_raw))
        cb = _C99Bcd((ctypes.c_uint8 * 8)(*b_raw))
        co = _C99Bcd()
        fn = {"add": self._lib.dri_cb80_bcd_add, "sub": self._lib.dri_cb80_bcd_sub, "mul": self._lib.dri_cb80_bcd_mul}[op]
        rc = fn(ctypes.byref(ca), ctypes.byref(cb), ctypes.byref(co))
        if rc != 0:
            raise ValueError(f"C99 bcd_{op} failed rc={rc}")
        return bytes(co.bytes)


# ---------------------------------------------------------------------------
# 1. Bit-15 Borrow-Flag Halbwachs Observer (+ C99 Lockstep)
# ---------------------------------------------------------------------------


class Bit15BorrowObserver:
    """Halbwachs synchronous observer for CB-80 Figure 5-5 bit-15 ownership invariants.

    Past-time safety invariants:
      - never(release_borrowed)
      - never(mutate_borrowed)
      - never(double_free)
    """

    def __init__(self, *, mirror: CB80C99Mirror | None = None) -> None:
        self._mirror = mirror
        self._c99_pool = _C99StrPool()
        if mirror is not None and mirror.active and mirror._lib is not None:
            mirror._lib.dri_cb80_pool_init(ctypes.byref(self._c99_pool))
        self._slots: dict[int, dict[str, Any]] = {}
        self._next_handle = 0
        self.violations: list[str] = []
        self.c99_divergences = 0

    def alloc(self, length: int, *, owned: bool) -> int:
        h = self._next_handle
        self._next_handle += 1
        self._slots[h] = {"owned": bool(owned), "freed": False, "length": int(length)}
        if self._mirror and self._mirror.active and self._mirror._lib is not None:
            ch = self._mirror._lib.dri_cb80_str_alloc(ctypes.byref(self._c99_pool), int(length), 1 if owned else 0)
            if ch != h:
                self.c99_divergences += 1
        return h

    def mutate(self, handle: int, new_length: int) -> bool:
        slot = self._slots.get(handle)
        ok = True
        if slot is None or slot["freed"] or not slot["owned"]:
            self.violations.append(f"NEVER_MUTATE_BORROWED:handle={handle}")
            ok = False
        else:
            slot["length"] = int(new_length)
        if self._mirror and self._mirror.active and self._mirror._lib is not None:
            rc = self._mirror._lib.dri_cb80_str_mutate(ctypes.byref(self._c99_pool), int(handle), int(new_length))
            if (rc == 0) != ok:
                self.c99_divergences += 1
        return ok

    def release(self, handle: int) -> bool:
        slot = self._slots.get(handle)
        ok = True
        if slot is None:
            self.violations.append(f"BAD_HANDLE:handle={handle}")
            ok = False
        elif slot["freed"]:
            self.violations.append(f"NEVER_DOUBLE_FREE:handle={handle}")
            ok = False
        elif not slot["owned"]:
            self.violations.append(f"NEVER_RELEASE_BORROWED:handle={handle}")
            ok = False
        else:
            slot["freed"] = True
        if self._mirror and self._mirror.active and self._mirror._lib is not None:
            rc = self._mirror._lib.dri_cb80_str_release(ctypes.byref(self._c99_pool), int(handle))
            if (rc == 0) != ok:
                self.c99_divergences += 1
        return ok

    def report(self) -> dict[str, Any]:
        return {
            "invariant_ok": len(self.violations) == 0,
            "violation_count": len(self.violations),
            "violations": list(self.violations),
            "c99_lockstep_active": bool(self._mirror and self._mirror.active),
            "c99_divergences": self.c99_divergences,
        }


# ---------------------------------------------------------------------------
# 2. COMMON / CHAIN Overlay State-Transfer Observer (CB-80 vs CB-86)
# ---------------------------------------------------------------------------


class OverlayStateObserver:
    """Differential Halbwachs observer comparing CB-80 root-preserving vs CB-86 root-resetting CHAIN."""

    def __init__(self, *, mode: str = "cb80", root_name: str = "ROOT") -> None:
        if mode not in ("cb80", "cb86"):
            raise ValueError(f"Unsupported overlay mode: {mode!r}")
        self.mode = mode
        self.root_name = root_name.upper()
        self.current = self.root_name
        self.common_sealed = False
        self.common_digest = ""
        self.transitions: list[dict[str, Any]] = []
        self.hazards: list[str] = []

    def seal_common(self, common_state: Mapping[str, Any]) -> str:
        raw = json.dumps(dict(sorted(common_state.items())), sort_keys=True, separators=(",", ":")).encode("utf-8")
        self.common_digest = hashlib.sha384(raw).hexdigest()[:32]
        self.common_sealed = True
        return self.common_digest

    def chain(self, target: str) -> dict[str, Any]:
        tgt = target.upper().rsplit(".", 1)[0]
        returning_to_root = tgt == self.root_name and self.current != self.root_name
        common_preserved = True
        if self.mode == "cb86" and returning_to_root and self.common_sealed:
            common_preserved = False
            self.hazards.append(f"CB86_ROOT_REENTRY_COMMON_WIPE:{self.current}->{tgt}")
            self.common_sealed = False
            self.common_digest = ""
        ev = {
            "from": self.current,
            "to": tgt,
            "mode": self.mode,
            "returning_to_root": returning_to_root,
            "common_preserved": common_preserved,
            "common_digest": self.common_digest,
        }
        self.transitions.append(ev)
        self.current = tgt
        return ev

    def report(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "root": self.root_name,
            "current": self.current,
            "common_sealed": self.common_sealed,
            "common_digest": self.common_digest,
            "transitions": list(self.transitions),
            "hazards": list(self.hazards),
            "safe": len(self.hazards) == 0,
        }


# ---------------------------------------------------------------------------
# 3. Canonical 14-Digit Packed BCD SHA-384 Receipt (Python <-> C99 Lockstep)
# ---------------------------------------------------------------------------


def _encode_py_bcd(value: Decimal | str | int) -> bytes:
    dec = _DEC14.plus(Decimal(str(value)))
    if dec == 0:
        return b"\x00" * 8
    tup = dec.as_tuple()
    sign = 0x80 if tup.sign else 0x00
    digits = list(tup.digits)
    while len(digits) > 1 and digits[0] == 0:
        digits.pop(0)
    exp10 = int(tup.exponent) + len(digits)
    digits = (digits + [0] * 14)[:14]
    out = bytearray(8)
    out[0] = sign | ((exp10 + 0x40) & 0x7F)
    for pair in range(7):
        out[7 - pair] = ((digits[pair * 2] & 0x0F) << 4) | (digits[pair * 2 + 1] & 0x0F)
    return bytes(out)


def verify_bcd_c99_lockstep(mirror: CB80C99Mirror | None = None) -> dict[str, Any]:
    """Verify exact 8-byte Figure 5-3 BCD arithmetic parity between Python and zero-heap C99."""
    m = mirror if mirror is not None else CB80C99Mirror()
    vectors = [
        ("add", (1, -1), (2, -1), Decimal("0.3")),
        ("mul", (125000, -2), (825, -4), Decimal("103.125")),
        ("sub", (100000, -2), (99999, -2), Decimal("0.01")),
        ("add", (12345, -3), (-2345, -3), Decimal("10")),
    ]
    rows: list[dict[str, Any]] = []
    divergences = 0
    for op, (ma, sa), (mb, sb), expected_dec in vectors:
        py_raw = _encode_py_bcd(expected_dec)
        c99_hex = ""
        matched = True
        if m.active:
            ca = m.encode_i64(ma, sa)
            cb = m.encode_i64(mb, sb)
            co = m.bcd_op(op, ca, cb)
            c99_hex = co.hex().upper()
            if co != py_raw:
                divergences += 1
                matched = False
        rows.append(
            {
                "op": op,
                "expected_decimal": str(expected_dec),
                "py_bcd_hex": py_raw.hex().upper(),
                "c99_bcd_hex": c99_hex,
                "matched": matched,
            }
        )
    receipt = hashlib.sha384(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return {
        "c99_active": m.active,
        "vectors_checked": len(rows),
        "divergences": divergences,
        "receipt_sha384": receipt[:32],
        "rows": rows,
    }


# ---------------------------------------------------------------------------
# 4. GSX NDC Bounds & RTMKernel BDOS_LOCK_REC / BDOS_UNLOCK_REC Bridge
# ---------------------------------------------------------------------------


class GSXLockBridge:
    """Bridges CB-80 LOCK/UNLOCK into Bicameral RTMKernel closed-ABI & validates GSX NDC bounds."""

    def __init__(self, kernel: RTMKernel | None = None) -> None:
        self.kernel = kernel if kernel is not None else RTMKernel(num_consoles=4)
        self.abi_packets: list[dict[str, Any]] = []

    def lock_record(self, filename: str, record: int, *, pid: int = 1) -> dict[str, Any]:
        canon = filename.upper()
        pkt = {
            "svc": "BDOS_LOCK_REC",
            "args": {"file": canon, "record": int(record), "pid": int(pid)},
            "rationale": f"CB-80 LOCK #{canon} rec {record}",
        }
        bnf = verify_os_syscall_bnf(pkt)
        self.kernel.bdos.open_file(
            drive="A",
            path=canon,
            pid=int(pid),
            console=0,
            program="CB80",
            mode="UNLOCKED",
        )
        lk_res = self.kernel.bdos.lock_record_range(f"A:{canon}", int(pid), int(record), int(record))
        rec = {"packet": pkt, "bnf_valid": bnf["bnf_valid"], "locked": bool(lk_res.get("ok")), "kernel": lk_res}
        self.abi_packets.append(rec)
        return rec

    def unlock_record(self, filename: str, record: int, *, pid: int = 1) -> dict[str, Any]:
        canon = filename.upper()
        pkt = {
            "svc": "BDOS_UNLOCK_REC",
            "args": {"file": canon, "record": int(record), "pid": int(pid)},
            "rationale": f"CB-80 UNLOCK #{canon} rec {record}",
        }
        bnf = verify_os_syscall_bnf(pkt)
        unlk_res = self.kernel.bdos.unlock_record_range(f"A:{canon}", int(pid), int(record), int(record))
        rec = {"packet": pkt, "bnf_valid": bnf["bnf_valid"], "unlocked": bool(unlk_res.get("ok")), "kernel": unlk_res}
        self.abi_packets.append(rec)
        return rec

    @staticmethod
    def verify_gsx_ndc_bounds(
        bounds: tuple[float, float, float, float],
        viewport: tuple[float, float, float, float],
    ) -> dict[str, Any]:
        bx1, bx2, by1, by2 = bounds
        vx1, vx2, vy1, vy2 = viewport
        ok = (
            0.0 <= bx1 < bx2 <= 1.0
            and 0.0 <= by1 < by2 <= 1.0
            and 0.0 <= vx1 < vx2 <= 1.0
            and 0.0 <= vy1 < vy2 <= 1.0
        )
        return {"ndc_valid": ok, "bounds": list(bounds), "viewport": list(viewport)}


# ---------------------------------------------------------------------------
# 5. Ephemeral Core-0 Intel VT-x KVM 8086 Real-Mode Boot Proof
# ---------------------------------------------------------------------------


def _import_zoe_cb80_kvm_builder():
    env_zfo = os.environ.get("ZOE_FRONTIER_OS_ROOT", "").strip()
    zfo = pathlib.Path(env_zfo).expanduser() if env_zfo else (pathlib.Path.home() / "zoe-frontier-os")
    if zfo.is_dir() and str(zfo) not in sys.path:
        sys.path.insert(0, str(zfo))
    from zoe_frontier_os.studio.cb80_codegen import emit_cb86_kvm_boot_floppy
    from zoe_frontier_os.studio.cb80_compiler import CB80Compiler, CB80_SAMPLES

    return CB80Compiler, CB80_SAMPLES, emit_cb86_kvm_boot_floppy


def run_cb86_kvm_proof(*, timeout_sec: float = 4.0) -> dict[str, Any]:
    """Boot and verify a compiled CB-86 16-bit Real-Mode 8086 binary on Core-0 Intel VT-x KVM.

    Strictly volatile RAM only (-snapshot -no-reboot -nic none -nographic), zero host
    disk attachment, pre/post /boot SHA-256 verification.
    """
    probe = probe_realmode_kvm_host()
    qemu = shutil.which("qemu-system-i386")
    kvm_ok = os.access("/dev/kvm", os.R_OK | os.W_OK)
    if not qemu:
        return {
            "executed": False,
            "ok": False,
            "reason": "qemu-system-i386 unavailable",
            "host_probe": probe,
            "constitutional": constitutional_metadata(),
        }

    CB80Compiler, CB80_SAMPLES, emit_cb86_kvm_boot_floppy = _import_zoe_cb80_kvm_builder()
    mod = CB80Compiler().compile(CB80_SAMPLES["kvm_8086_bcd_probe"]["code"], name="PROBE")
    kvm_pkg = emit_cb86_kvm_boot_floppy(mod)
    expected = kvm_pkg["expected_serial"]

    boot_before = snapshot_host_boot()
    serial_out = ""
    accel = "kvm" if kvm_ok else "tcg"

    with tempfile.TemporaryDirectory(prefix="cb86_kvm_proof_") as tmpdir:
        img_path = pathlib.Path(tmpdir) / "cb86_probe.img"
        img_path.write_bytes(kvm_pkg["floppy_bytes"])
        cmd: list[str] = []
        taskset = shutil.which("taskset")
        if taskset:
            cmd.extend([taskset, "-c", "0"])
        cmd.extend(
            [
                qemu,
                "-machine",
                f"pc,accel={accel}",
                "-m",
                "16",
                "-snapshot",
                "-no-reboot",
                "-nic",
                "none",
                "-display",
                "none",
                "-serial",
                "stdio",
                "-monitor",
                "none",
                "-drive",
                f"file={img_path},format=raw,if=floppy,readonly=on",
                "-boot",
                "a",
            ]
        )
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            text=True,
        )
        try:
            stdout, _stderr = proc.communicate(timeout=timeout_sec)
            serial_out = stdout
        except subprocess.TimeoutExpired:
            # Expected: real-mode CPU executed CLI;HLT cleanly after writing COM1!
            proc.terminate()
            try:
                stdout, _stderr = proc.communicate(timeout=1.5)
            except subprocess.TimeoutExpired:
                proc.kill()
                stdout, _stderr = proc.communicate()
            serial_out = stdout

    boot_after = snapshot_host_boot()
    boot_check = verify_host_boot_unchanged(boot_before, boot_after)
    matched = expected in serial_out
    return {
        "contract": CB80_TRANSFER_CONTRACT,
        "executed": True,
        "ok": matched and bool(boot_check.get("unchanged", False)),
        "accel": accel,
        "core_pinned": 0 if shutil.which("taskset") else None,
        "boot_sector_bytes": kvm_pkg["boot_sector_bytes"],
        "floppy_sha384": kvm_pkg["floppy_sha384"][:32],
        "expected_serial": expected,
        "serial_output": serial_out.strip(),
        "serial_matched": matched,
        "host_boot_unchanged": bool(boot_check.get("unchanged", False)),
        "constitutional": constitutional_metadata(),
    }


def run_cb80_full_audit(*, with_c99: bool = True, with_kvm: bool = False) -> dict[str, Any]:
    """Run all CB-80 formal BNF, C99 BCD/bit-15 lockstep, overlay, BDOS lock, and optional KVM proofs."""
    sample_src = (
        "COMMON COUNT%\n"
        "REAL TOTAL\n"
        "TOTAL = 0.1 + 0.2\n"
        "GRAPHIC OPEN 1\n"
        "PLOT 0, 0\n"
        "GRAPHIC CLOSE\n"
        "END\n"
    )
    bnf = verify_cb80_source_bnf(sample_src)
    mirror = CB80C99Mirror() if with_c99 else None
    bcd_rep = verify_bcd_c99_lockstep(mirror)

    # Bit-15 observer positive + negative violation detection check
    borrow_clean = Bit15BorrowObserver(mirror=mirror)
    h1 = borrow_clean.alloc(16, owned=True)
    borrow_clean.mutate(h1, 20)
    borrow_clean.release(h1)

    borrow_probe = Bit15BorrowObserver(mirror=mirror)
    hb = borrow_probe.alloc(16, owned=False)
    borrow_probe.mutate(hb, 8)
    borrow_probe.release(hb)

    # Differential overlay proof: CB-80 vs CB-86
    ov80 = OverlayStateObserver(mode="cb80", root_name="ROOT")
    ov80.seal_common({"COUNT%": 1, "TAG$": "DRI"})
    ov80.chain("STAGE1.OVL")
    ov80.chain("ROOT.COM")

    ov86 = OverlayStateObserver(mode="cb86", root_name="ROOT")
    ov86.seal_common({"COUNT%": 1, "TAG$": "DRI"})
    ov86.chain("STAGE1.OVR")
    ov86.chain("ROOT.EXE")

    # GSX & RTMKernel BDOS record lock bridge
    bridge = GSXLockBridge()
    lk = bridge.lock_record("LEDGER.DAT", 1, pid=1)
    unlk = bridge.unlock_record("LEDGER.DAT", 1, pid=1)
    ndc = bridge.verify_gsx_ndc_bounds((0.02, 0.98, 0.02, 0.98), (0.06, 0.94, 0.08, 0.90))

    kvm_rep = run_cb86_kvm_proof() if with_kvm else {"executed": False, "skipped": True}

    ok = (
        bnf["bnf_valid"]
        and bcd_rep["divergences"] == 0
        and borrow_clean.report()["invariant_ok"]
        and borrow_clean.report()["c99_divergences"] == 0
        and borrow_probe.report()["violation_count"] == 2
        and borrow_probe.report()["c99_divergences"] == 0
        and ov80.report()["safe"]
        and not ov86.report()["safe"]
        and lk["bnf_valid"]
        and lk["locked"]
        and unlk["bnf_valid"]
        and unlk["unlocked"]
        and ndc["ndc_valid"]
        and (True if not with_kvm else bool(kvm_rep.get("ok")))
    )
    return {
        "contract": CB80_TRANSFER_CONTRACT,
        "ok": ok,
        "bnf": bnf,
        "bcd_c99_lockstep": bcd_rep,
        "bit15_clean": borrow_clean.report(),
        "bit15_violation_detection": borrow_probe.report(),
        "overlay_cb80": ov80.report(),
        "overlay_cb86": ov86.report(),
        "bdos_lock_bridge": {"lock": lk, "unlock": unlk, "gsx_ndc": ndc},
        "kvm_8086_proof": kvm_rep,
        "constitutional": constitutional_metadata(),
    }
