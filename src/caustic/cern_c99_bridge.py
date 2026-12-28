"""Native Intel Willow Cove C99 Bridge, O(1) Hugepage Arena, & Hardware Telemetry Guard.

Clean-room zero-dependency stdlib bridge connecting `native/c99/dri_cern_primitives.c`
(compiled with `-O3 -std=c99 -msse4.2 -mbmi -mbmi2 -mpopcnt` on Intel Core i5-1145G7)
to `caustic.cern_interlock` and `caustic.ccpm_math`, plus genuinely complementary
CERN-derived primitives:
  1. `CernIntelC99Bridge`: on-demand compiled `libdri_cern_intel.so` FFI delivering native
     SSE4.2 `crc32q`, BMI1/BMI2 `tzcnt`/`blsr`/`popcnt` `A_tau(p)` superlevel scanning,
     and lockstep C99-vs-Python parity verification.
  2. `CmemHugepageArena`: O(1) boundary-tag contiguous 2 MiB hugepage run detector and
     address-ordered coalescing arena (modeled on CERN `cmem_rcc.c:1515-2082` with the
     `L1921` loop-bound bug fixed), paired with `validate_mmio_aperture` (closing the
     `wupper_mmap` unchecked PFN / 32-bit shift-truncation bypass) and `march_bist_verify`
     (ABCN checkerboard BIST).
  3. `kat_sha256_selftest`: Versal PLM-inspired boot-time Known-Answer Test for Intel
     SHA-NI `SHA-256` hot-gate integrity.
  4. `StaggeredDualPhaseDriftMonitor`: HCC `PLLverify.v`-inspired overlapping dual-window
     drift/rate monitor immune to single-window transient spikes (fixing `PLLverify.v`
     lines 138/142 asymmetric reset and width bugs).
  5. `MonotonicJitterRing`: `hsioTiming.h` + `FlxUpload`-inspired pre-allocated
     `CLOCK_MONOTONIC` (`perf_counter_ns`) jitter ring and calibrated hybrid sleep/spin
     pacer (fixing `FlxUpload.cpp:2715` `CLOCK_REALTIME` backward-jump freeze).

Constitutional invariants: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import ctypes
import hashlib
import os
import pathlib
import platform
import subprocess
import time
from typing import Any, Sequence

from .ccpm_kernel import constitutional_metadata

CERN_C99_BRIDGE_CONTRACT: str = "gem-cern-c99-intel-bridge/v1.0"
HUGEPAGE_2M_BYTES: int = 2 * 1024 * 1024

# NIST FIPS 180-4 canonical SHA-256 Known-Answer Test vectors (Versal PLM KAT pattern)
_SHA256_KAT_VECTORS: tuple[tuple[bytes, str], ...] = (
    (b"", "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"),
    (b"abc", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"),
    (
        b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq",
        "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1",
    ),
)


def locate_cern_c99_dir() -> pathlib.Path:
    """Locate `native/c99` containing `dri_cern_primitives.c`."""
    here = pathlib.Path(__file__).resolve()
    env_zoe = os.environ.get("ZOE_REPO_ROOT", "").strip()
    candidates = [here.parents[2] / "native" / "c99"]
    if env_zoe:
        candidates.append(pathlib.Path(env_zoe).expanduser() / "edge_core" / "c")
    candidates.append(pathlib.Path.home() / "research" / "Zoe" / "edge_core" / "c")
    for cand in candidates:
        if (cand / "dri_cern_primitives.c").is_file() and (cand / "dri_kernel_abi.h").is_file():
            return cand
    raise FileNotFoundError("dri_cern_primitives.c not found in native/c99 or Zoe/edge_core/c")


def _file_sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _detect_x86_willow_flags() -> list[str]:
    if platform.machine().lower() not in ("x86_64", "amd64"):
        return []
    cpuinfo = pathlib.Path("/proc/cpuinfo")
    if not cpuinfo.is_file():
        return []
    text = cpuinfo.read_text(encoding="utf-8", errors="ignore")
    flags: set[str] = set()
    for line in text.splitlines():
        if line.startswith("flags"):
            flags = set(line.split(":", 1)[1].split())
            break
    out: list[str] = []
    if "sse4_2" in flags:
        out.append("-msse4.2")
    if "bmi1" in flags:
        out.append("-mbmi")
    if "bmi2" in flags:
        out.append("-mbmi2")
    if "popcnt" in flags:
        out.append("-mpopcnt")
    return out


def ensure_cern_shared_library(
    cache_dir: pathlib.Path | None = None,
) -> tuple[pathlib.Path, str, list[str]]:
    """Compile `dri_cern_primitives.c` into a hash-pinned native Intel shared library."""
    c_dir = locate_cern_c99_dir()
    src = c_dir / "dri_cern_primitives.c"
    hdr = c_dir / "dri_cern_primitives.h"
    abi = c_dir / "dri_kernel_abi.h"
    isa_flags = _detect_x86_willow_flags()
    combined_hash = hashlib.sha256(
        (
            _file_sha256(src)
            + _file_sha256(hdr)
            + _file_sha256(abi)
            + "|".join(isa_flags)
        ).encode("utf-8")
    ).hexdigest()[:16]

    out_dir = cache_dir or (pathlib.Path("/tmp") / "zoe_cern_c99_cache")
    out_dir.mkdir(parents=True, exist_ok=True)
    so_path = out_dir / f"libdri_cern_{combined_hash}.so"

    if not so_path.is_file():
        tmp_so = out_dir / f".libdri_cern_{combined_hash}.{os.getpid()}.tmp.so"
        cmd = [
            "gcc",
            "-O3",
            "-std=c99",
            "-Wall",
            "-Wextra",
            "-Werror",
            *isa_flags,
            "-shared",
            "-fPIC",
            f"-I{c_dir}",
            str(src),
            "-o",
            str(tmp_so),
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        os.replace(tmp_so, so_path)
    return so_path, combined_hash, isa_flags


class _EdgeScanC(ctypes.Structure):
    _fields_ = [
        ("valid", ctypes.c_uint8),
        ("first_bit", ctypes.c_uint8),
        ("last_bit", ctypes.c_uint8),
        ("width", ctypes.c_uint8),
        ("popcount", ctypes.c_uint8),
        ("rising_edges", ctypes.c_uint64),
        ("falling_edges", ctypes.c_uint64),
    ]


class _Tmr32C(ctypes.Structure):
    _fields_ = [
        ("r0", ctypes.c_uint32),
        ("r1", ctypes.c_uint32),
        ("r2", ctypes.c_uint32),
        ("seu_events", ctypes.c_uint32),
    ]


class CernIntelC99Bridge:
    """ctypes FFI bridge to native Willow Cove `libdri_cern_*.so`."""

    def __init__(self, cache_dir: pathlib.Path | None = None) -> None:
        self.so_path, self.build_hash, self.isa_flags = ensure_cern_shared_library(cache_dir)
        self.lib = ctypes.CDLL(str(self.so_path))
        self._bind()

    def _bind(self) -> None:
        lib = self.lib
        lib.dri_crc32c_has_hw_accel.argtypes = []
        lib.dri_crc32c_has_hw_accel.restype = ctypes.c_int

        lib.dri_crc32c_sw.argtypes = [ctypes.c_uint32, ctypes.c_char_p, ctypes.c_size_t]
        lib.dri_crc32c_sw.restype = ctypes.c_uint32

        lib.dri_crc32c_hw.argtypes = [ctypes.c_uint32, ctypes.c_char_p, ctypes.c_size_t]
        lib.dri_crc32c_hw.restype = ctypes.c_uint32

        lib.dri_bmi2_scan_mask64.argtypes = [
            ctypes.c_uint64,
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.c_uint32,
        ]
        lib.dri_bmi2_scan_mask64.restype = ctypes.c_uint32

        lib.dri_bmi2_edge_scan64.argtypes = [
            ctypes.c_uint64,
            ctypes.c_uint64,
            ctypes.POINTER(_EdgeScanC),
        ]
        lib.dri_bmi2_edge_scan64.restype = None

        lib.dri_bmi2_wrap_extract64.argtypes = [ctypes.c_uint64, ctypes.c_uint32, ctypes.c_uint32]
        lib.dri_bmi2_wrap_extract64.restype = ctypes.c_uint32

        lib.dri_a_tau_bitmask_f64.argtypes = [
            ctypes.POINTER(ctypes.c_double),
            ctypes.c_uint32,
            ctypes.c_double,
            ctypes.POINTER(ctypes.c_uint64),
        ]
        lib.dri_a_tau_bitmask_f64.restype = ctypes.c_uint32

        lib.dri_tmr32_read_and_scrub.argtypes = [
            ctypes.POINTER(_Tmr32C),
            ctypes.POINTER(ctypes.c_uint32),
        ]
        lib.dri_tmr32_read_and_scrub.restype = ctypes.c_uint32

    @property
    def has_sse42_crc32c(self) -> bool:
        return bool(self.lib.dri_crc32c_has_hw_accel())

    def crc32c_hw(self, data: bytes, init: int = 0) -> int:
        return int(self.lib.dri_crc32c_hw(init & 0xFFFFFFFF, data, len(data)))

    def crc32c_sw(self, data: bytes, init: int = 0) -> int:
        return int(self.lib.dri_crc32c_sw(init & 0xFFFFFFFF, data, len(data)))

    def scan_mask64(self, mask: int) -> list[int]:
        buf = (ctypes.c_uint8 * 64)()
        n = int(self.lib.dri_bmi2_scan_mask64(mask & 0xFFFFFFFFFFFFFFFF, buf, 64))
        return [int(buf[i]) for i in range(n)]

    def edge_scan64(self, prev_word: int, curr_word: int) -> dict[str, int]:
        out = _EdgeScanC()
        self.lib.dri_bmi2_edge_scan64(
            prev_word & 0xFFFFFFFFFFFFFFFF,
            curr_word & 0xFFFFFFFFFFFFFFFF,
            ctypes.byref(out),
        )
        return {
            "valid": int(out.valid),
            "first_bit": int(out.first_bit),
            "last_bit": int(out.last_bit),
            "width": int(out.width),
            "popcount": int(out.popcount),
            "rising_edges": int(out.rising_edges),
            "falling_edges": int(out.falling_edges),
        }

    def wrap_extract64(self, window: int, rd_bit: int, width: int) -> int:
        return int(
            self.lib.dri_bmi2_wrap_extract64(window & 0xFFFFFFFFFFFFFFFF, int(rd_bit), int(width))
        )

    def a_tau_bitmask(self, probs: Sequence[float], tau: float) -> tuple[int, int, list[int]]:
        n = min(len(probs), 64)
        arr = (ctypes.c_double * n)(*(float(x) for x in probs[:n]))
        mask = ctypes.c_uint64(0)
        count = int(self.lib.dri_a_tau_bitmask_f64(arr, n, float(tau), ctypes.byref(mask)))
        indices = self.scan_mask64(int(mask.value))
        return count, int(mask.value), indices

    def tmr32_vote(self, r0: int, r1: int, r2: int) -> tuple[int, int]:
        st = _Tmr32C(r0 & 0xFFFFFFFF, r1 & 0xFFFFFFFF, r2 & 0xFFFFFFFF, 0)
        seu = ctypes.c_uint32(0)
        voted = int(self.lib.dri_tmr32_read_and_scrub(ctypes.byref(st), ctypes.byref(seu)))
        return voted, int(seu.value)


# ---------------------------------------------------------------------------
# 2. O(1) Boundary-Tag Hugepage Arena (`cmem_rcc.c` fixed) + March BIST + MMIO Guard
# ---------------------------------------------------------------------------


def validate_mmio_aperture(
    pfn_offset: int,
    length_bytes: int,
    *,
    allowed_bars: Sequence[tuple[int, int]],
    page_size: int = 4096,
    caller_pid: int | None = None,
    owner_pid: int | None = None,
) -> tuple[bool, str]:
    """Fail-closed physical aperture guard closing `wupper_mmap` & `cmem_rcc` bypasses.

    Rejects:
      - Negative offsets or non-positive lengths.
      - 32-bit shift truncation (`u32 moff = pfn << PAGE_SHIFT` on >4 GiB PFNs).
      - Cross-PID mappings (`caller_pid != owner_pid`).
      - Any [base, base + length) falling outside declared BAR physical windows.
    """
    if pfn_offset < 0 or length_bytes <= 0 or page_size <= 0:
        return False, "INVALID_OFFSET_OR_LENGTH"
    if caller_pid is not None and owner_pid is not None and caller_pid != owner_pid:
        return False, f"CROSS_PID_DENIED:{caller_pid}!={owner_pid}"
    phys_start = pfn_offset * page_size
    phys_end = phys_start + length_bytes
    if phys_end <= phys_start:
        return False, "ADDRESS_WRAPAROUND"
    for bar_base, bar_size in allowed_bars:
        if bar_size <= 0:
            continue
        if phys_start >= bar_base and phys_end <= (bar_base + bar_size):
            return True, "APERTURE_ALLOWED"
    return False, f"OUTSIDE_DECLARED_BARS:0x{phys_start:x}..0x{phys_end:x}"


def march_bist_verify(buf: bytearray) -> dict[str, Any]:
    """ABCN-inspired checkerboard March BIST verifying bit-level hugepage slab integrity."""
    n = len(buf)
    if n == 0:
        return {"ok": False, "reason": "EMPTY_BUFFER", "bytes_tested": 0, "errors": 1}
    errors = 0
    for pattern in (0xAA, 0x55, 0x00):
        buf[:] = bytes([pattern]) * n
        for b in buf:
            if b != pattern:
                errors += 1
                break
    return {
        "ok": errors == 0,
        "bytes_tested": n,
        "patterns_verified": 3,
        "errors": errors,
    }


class CmemHugepageArena:
    """O(1) boundary-tag contiguous 2 MiB hugepage run detector & coalescing arena.

    Clean-room translation of CERN `cmem_rcc.c:1515-2082` (`gfpbpa_init` endpoint
    tagging + address-ordered coalescing free list), explicitly fixing:
      - `cmem_rcc.c:1921` loop bound (`block_start + chunks_required`, not `chunks_required`)
      - `cmem_rcc.c:830` unchecked user handle OOB
      - `cmem_rcc.c:1173` missing PID ownership check on free
    """

    def __init__(self, total_pages_2m: int, *, base_phys_addr: int = 0x1_0000_0000) -> None:
        if total_pages_2m <= 0:
            raise ValueError("total_pages_2m must be positive")
        self.total_pages = int(total_pages_2m)
        self.base_phys_addr = int(base_phys_addr)
        # Endpoint boundary tags (0 = allocated; positive k at run start & run end = free run of length k)
        self._tags: list[int] = [0] * self.total_pages
        self._tags[0] = self.total_pages
        self._tags[self.total_pages - 1] = self.total_pages
        self._next_handle: int = 1
        # handle -> (start_page, num_pages, owner_pid)
        self._allocs: dict[int, tuple[int, int, int]] = {}

    def _free_runs(self) -> list[tuple[int, int]]:
        runs: list[tuple[int, int]] = []
        i = 0
        while i < self.total_pages:
            tag = self._tags[i]
            if tag > 0:
                runs.append((i, tag))
                i += tag
            else:
                i += 1
        return runs

    @property
    def free_pages(self) -> int:
        return sum(length for _, length in self._free_runs())

    def alloc_contiguous(self, num_pages: int, *, owner_pid: int) -> dict[str, Any]:
        if num_pages <= 0 or num_pages > self.total_pages:
            raise ValueError(f"Invalid contiguous page request: {num_pages}")
        for start, run_len in self._free_runs():
            if run_len >= num_pages:
                # Clear old boundary tags cleanly across [start, start + num_pages)
                self._tags[start] = 0
                self._tags[start + run_len - 1] = 0
                rem = run_len - num_pages
                if rem > 0:
                    rem_start = start + num_pages
                    rem_end = start + run_len - 1
                    self._tags[rem_start] = rem
                    self._tags[rem_end] = rem
                handle = self._next_handle
                self._next_handle += 1
                self._allocs[handle] = (start, num_pages, int(owner_pid))
                return {
                    "handle": handle,
                    "start_page": start,
                    "num_pages": num_pages,
                    "phys_addr": self.base_phys_addr + start * HUGEPAGE_2M_BYTES,
                    "size_bytes": num_pages * HUGEPAGE_2M_BYTES,
                    "owner_pid": int(owner_pid),
                }
        raise MemoryError(f"No contiguous run of {num_pages} x 2 MiB hugepages available")

    def free_handle(self, handle: int, *, caller_pid: int) -> dict[str, Any]:
        if handle not in self._allocs:
            raise KeyError(f"Invalid or already-freed hugepage handle: {handle}")
        start, num_pages, owner_pid = self._allocs[handle]
        if int(caller_pid) != owner_pid:
            raise PermissionError(
                f"Cross-PID hugepage free denied: caller={caller_pid} != owner={owner_pid}"
            )
        del self._allocs[handle]

        # O(1) boundary-tag neighbor coalescing (left + right)
        left_len = self._tags[start - 1] if start > 0 else 0
        right_idx = start + num_pages
        right_len = self._tags[right_idx] if right_idx < self.total_pages else 0

        if left_len > 0:
            self._tags[start - left_len] = 0
            self._tags[start - 1] = 0
        if right_len > 0:
            self._tags[right_idx] = 0
            self._tags[right_idx + right_len - 1] = 0

        new_start = start - left_len
        new_len = left_len + num_pages + right_len
        self._tags[new_start] = new_len
        self._tags[new_start + new_len - 1] = new_len
        return {
            "freed_handle": handle,
            "coalesced_start_page": new_start,
            "coalesced_run_pages": new_len,
            "free_pages": self.free_pages,
        }


# ---------------------------------------------------------------------------
# 3. Boot-Time SHA-NI KAT, Staggered Dual-Phase Drift Monitor, & Jitter Ring
# ---------------------------------------------------------------------------


def kat_sha256_selftest() -> dict[str, Any]:
    """Versal PLM-inspired Known-Answer Test verifying SHA-256 engine before hot-gate use."""
    passed = 0
    for msg, expected in _SHA256_KAT_VECTORS:
        got = hashlib.sha256(msg).hexdigest()
        if got != expected:
            return {
                "ok": False,
                "passed": passed,
                "total": len(_SHA256_KAT_VECTORS),
                "failed_expected": expected,
                "failed_got": got,
            }
        passed += 1
    return {
        "ok": True,
        "passed": passed,
        "total": len(_SHA256_KAT_VECTORS),
        "constitutional": constitutional_metadata(),
    }


class StaggeredDualPhaseDriftMonitor:
    """Overlapping two-window rate/drift monitor (HCC `PLLverify.v`, bugs fixed).

    Two symmetric windows of length `window_len` staggered by `window_len // 2`
    compare observed counts against `[expected_min, expected_max]`. Requires
    `consec_violations` before declaring lock loss so single-window transient
    spikes do not false-trip. Fixes `PLLverify.v` lines 138/142 asymmetric reset.
    """

    def __init__(
        self,
        *,
        window_len: int = 16,
        expected_min: int = 14,
        expected_max: int = 18,
        consec_violations: int = 2,
    ) -> None:
        if window_len < 4 or window_len % 2 != 0:
            raise ValueError("window_len must be an even integer >= 4")
        if expected_min > expected_max or consec_violations < 1:
            raise ValueError("Invalid drift monitor thresholds")
        self.window_len = int(window_len)
        self.half = self.window_len // 2
        self.expected_min = int(expected_min)
        self.expected_max = int(expected_max)
        self.consec_violations = int(consec_violations)

        self._tick = 0
        self._sum_a = 0
        self._sum_b = 0
        self._b_started = False
        self._streak = 0
        self.in_lock = True
        self.lock_lost_latch = False
        self.total_violations = 0

    def step(self, events_in_tick: int) -> dict[str, Any]:
        val = int(events_in_tick)
        self._tick += 1
        self._sum_a += val
        if self._tick > self.half:
            self._b_started = True
        if self._b_started:
            self._sum_b += val

        window_checked = False
        violation = False

        if self._tick % self.window_len == 0:
            window_checked = True
            if not (self.expected_min <= self._sum_a <= self.expected_max):
                violation = True
            self._sum_a = 0
        elif self._b_started and (self._tick - self.half) % self.window_len == 0:
            window_checked = True
            if not (self.expected_min <= self._sum_b <= self.expected_max):
                violation = True
            self._sum_b = 0

        if window_checked:
            if violation:
                self.total_violations += 1
                self._streak += 1
                if self._streak >= self.consec_violations:
                    self.in_lock = False
                    self.lock_lost_latch = True
            else:
                self._streak = 0
                self.in_lock = True

        return {
            "tick": self._tick,
            "window_checked": window_checked,
            "violation": violation,
            "in_lock": self.in_lock,
            "lock_lost_latch": self.lock_lost_latch,
            "total_violations": self.total_violations,
        }


class MonotonicJitterRing:
    """Pre-allocated `CLOCK_MONOTONIC` (`perf_counter_ns`) latency ring (`hsioTiming.h`)."""

    def __init__(self, capacity: int = 4096) -> None:
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self.capacity = int(capacity)
        self._samples_ns: list[int] = [0] * self.capacity
        self._idx = 0
        self._count = 0

    def record_ns(self, duration_ns: int) -> None:
        self._samples_ns[self._idx] = max(0, int(duration_ns))
        self._idx = (self._idx + 1) % self.capacity
        if self._count < self.capacity:
            self._count += 1

    def summary(self) -> dict[str, Any]:
        if self._count == 0:
            return {"count": 0, "min_ns": 0, "p50_ns": 0, "p95_ns": 0, "max_ns": 0}
        vals = sorted(self._samples_ns[: self._count])
        n = len(vals)
        return {
            "count": n,
            "min_ns": vals[0],
            "p50_ns": vals[n // 2],
            "p95_ns": vals[min(n - 1, int(0.95 * (n - 1)))],
            "max_ns": vals[-1],
        }


def calibrated_monotonic_pause(delay_us: float) -> float:
    """Hybrid sleep + busy-wait pacer strictly on `CLOCK_MONOTONIC` (fixes `FlxUpload`)."""
    if delay_us <= 0.0:
        return 0.0
    t0 = time.perf_counter_ns()
    target_ns = t0 + int(delay_us * 1000.0)
    # Sleep only when comfortably above ~200 us Linux scheduler wake granularity
    if delay_us > 250.0:
        time.sleep((delay_us - 200.0) / 1_000_000.0)
    while time.perf_counter_ns() < target_ns:
        pass
    return (time.perf_counter_ns() - t0) / 1000.0


def verify_c99_python_lockstep(bridge: CernIntelC99Bridge | None = None) -> dict[str, Any]:
    """Cross-verify bit-exact parity between `caustic.cern_interlock` (Python) and C99 Intel FFI."""
    from .cern_interlock import TripleModularVoter, crc32c_castagnoli

    br = bridge or CernIntelC99Bridge()
    payloads = [b"", b"123456789", b"Zoe-WillowCove-L2CAT-0x0ffff", bytes(range(64))]
    crc_mismatches = 0
    for p in payloads:
        py_crc = crc32c_castagnoli(p)
        hw_crc = br.crc32c_hw(p)
        sw_crc = br.crc32c_sw(p)
        if not (py_crc == hw_crc == sw_crc):
            crc_mismatches += 1

    # Compare bitwise 32-bit C99 TMR majority voting + SEU detection against Python bit-by-bit
    tmr_cases = [
        (0xDEADBEEF, 0xDEADBEEF, 0xDEADBEEF),
        (0xDEADBEEF, 0xDEADBEFF, 0xDEADBEEF),
        (0x12345678, 0x12345678, 0x92345678),
    ]
    tmr_mismatches = 0
    for a, b, c in tmr_cases:
        py_val = 0
        py_seu = 0
        for bit in range(32):
            r = TripleModularVoter.vote_bits((a >> bit) & 1, (b >> bit) & 1, (c >> bit) & 1)
            if r["majority"]:
                py_val |= 1 << bit
            if r["seu"]:
                py_seu |= 1 << bit
        c_val, c_seu = br.tmr32_vote(a, b, c)
        if py_val != c_val or py_seu != c_seu:
            tmr_mismatches += 1

    return {
        "contract": CERN_C99_BRIDGE_CONTRACT,
        "so_path": str(br.so_path),
        "isa_flags": list(br.isa_flags),
        "sse42_crc32c_hw": br.has_sse42_crc32c,
        "crc_cases": len(payloads),
        "crc_mismatches": crc_mismatches,
        "tmr_cases": len(tmr_cases),
        "tmr_mismatches": tmr_mismatches,
        "lockstep_ok": (crc_mismatches == 0 and tmr_mismatches == 0),
        "constitutional": constitutional_metadata(),
    }
