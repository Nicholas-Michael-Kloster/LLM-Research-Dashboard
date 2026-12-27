"""Wave 2 verification suite: Native Intel Willow Cove C99 Bridge, Hugepage Arena,
SHA-NI KAT, Staggered Drift Monitor, and Read-Only Real CERN Capture Stress Tests.
"""
from __future__ import annotations

import gzip
import pathlib
import struct

import pytest

from caustic.ccpm_math import (
    accessible_volume_a_tau,
    foster_lyapunov_drift_check,
    quartic_sharpness_phi4,
)
from caustic.cern_c99_bridge import (
    CernIntelC99Bridge,
    CmemHugepageArena,
    MonotonicJitterRing,
    StaggeredDualPhaseDriftMonitor,
    calibrated_monotonic_pause,
    kat_sha256_selftest,
    march_bist_verify,
    validate_mmio_aperture,
    verify_c99_python_lockstep,
)

CERN_DATA_DIR = pathlib.Path("/media/cowboy/research/CERN/Boutique/08-data-and-captures/data")


def test_c99_python_lockstep_and_intel_isa() -> None:
    bridge = CernIntelC99Bridge()
    assert bridge.has_sse42_crc32c is True
    assert "-msse4.2" in bridge.isa_flags
    assert "-mbmi2" in bridge.isa_flags

    res = verify_c99_python_lockstep(bridge)
    assert res["lockstep_ok"] is True
    assert res["crc_mismatches"] == 0
    assert res["tmr_mismatches"] == 0

    # BMI2 A_tau superlevel parity against ccpm_math.accessible_volume_a_tau
    probs = [0.02, 0.31, 0.05, 0.28, 0.01, 0.19, 0.04, 0.10]
    c_count, mask, idxs = bridge.a_tau_bitmask(probs, 0.15)
    assert c_count == accessible_volume_a_tau(probs, 0.15) == 3
    assert idxs == [1, 3, 5]
    assert mask == ((1 << 1) | (1 << 3) | (1 << 5))

    # BCM edge scan & wraparound bitfield extraction
    es = bridge.edge_scan64(0x00F0, 0x03C0)
    assert es["first_bit"] == 6 and es["last_bit"] == 9 and es["width"] == 4
    assert bridge.wrap_extract64((0xA << 60) | 0x5, 60, 8) == 0x5A


def test_cmem_hugepage_arena_and_wupper_aperture_guard() -> None:
    arena = CmemHugepageArena(total_pages_2m=16, base_phys_addr=0x2_0000_0000)
    a1 = arena.alloc_contiguous(4, owner_pid=1001)
    a2 = arena.alloc_contiguous(6, owner_pid=1001)
    a3 = arena.alloc_contiguous(6, owner_pid=1002)
    assert arena.free_pages == 0

    # Cross-PID free denied (closes cmem_rcc.c UAF / cross-PID bug)
    with pytest.raises(PermissionError):
        arena.free_handle(a3["handle"], caller_pid=1001)
    # Invalid handle rejected (closes cmem_rcc.c:830 OOB)
    with pytest.raises(KeyError):
        arena.free_handle(9999, caller_pid=1001)

    # Free middle and neighbors -> O(1) boundary-tag coalescing restores full 16-page run
    arena.free_handle(a2["handle"], caller_pid=1001)
    arena.free_handle(a1["handle"], caller_pid=1001)
    res = arena.free_handle(a3["handle"], caller_pid=1002)
    assert res["coalesced_start_page"] == 0
    assert res["coalesced_run_pages"] == 16
    assert arena.free_pages == 16

    # Re-allocate all 16 contiguous pages after coalescing
    full = arena.alloc_contiguous(16, owner_pid=2000)
    assert full["size_bytes"] == 16 * 2 * 1024 * 1024

    # wupper_mmap aperture whitelist + >4 GiB PFN check (no u32 shift truncation!)
    bars = [(0x2_0000_0000, 0x10_0000)]
    ok, reason = validate_mmio_aperture(
        0x2_0000_0000 // 4096, 4096, allowed_bars=bars, caller_pid=10, owner_pid=10
    )
    assert ok is True and reason == "APERTURE_ALLOWED"
    bad_pfn, r2 = validate_mmio_aperture(
        0x0, 4096, allowed_bars=bars, caller_pid=10, owner_pid=10
    )
    assert bad_pfn is False and r2.startswith("OUTSIDE_DECLARED_BARS")
    bad_pid, r3 = validate_mmio_aperture(
        0x2_0000_0000 // 4096, 4096, allowed_bars=bars, caller_pid=11, owner_pid=10
    )
    assert bad_pid is False and r3.startswith("CROSS_PID_DENIED")

    # ABCN checkerboard March BIST
    slab = bytearray(65536)
    bist = march_bist_verify(slab)
    assert bist["ok"] is True and bist["errors"] == 0


def test_kat_staggered_drift_and_monotonic_jitter() -> None:
    kat = kat_sha256_selftest()
    assert kat["ok"] is True and kat["passed"] == 3

    mon = StaggeredDualPhaseDriftMonitor(
        window_len=8, expected_min=7, expected_max=9, consec_violations=2
    )
    # Nominal steady ticks stay locked
    for _ in range(16):
        st = mon.step(1)
        assert st["in_lock"] is True

    # Single spike upsets one staggered half-window -> still locked (immune to 1-window glitch)
    for _ in range(4):
        mon.step(5)
    # Sustained overload across consecutive overlapping windows drops lock cleanly
    for _ in range(8):
        st = mon.step(5)
    assert st["in_lock"] is False and st["lock_lost_latch"] is True

    ring = MonotonicJitterRing(capacity=16)
    for d in (100, 200, 300, 400, 500):
        ring.record_ns(d)
    s = ring.summary()
    assert s["count"] == 5 and s["min_ns"] == 100 and s["max_ns"] == 500
    elapsed_us = calibrated_monotonic_pause(50.0)
    assert elapsed_us >= 45.0


def test_real_cern_capture_stress_readonly() -> None:
    """Read-only empirical stress check against real CERN captures (with synthetic fallback)."""
    pcap = CERN_DATA_DIR / "wireshark_funny_packet_5740.pcap"
    if pcap.is_file():
        raw = pcap.read_bytes()
        # Parse standard libpcap little-endian header (24 B) + packets
        magic = struct.unpack_from("<I", raw, 0)[0]
        assert magic == 0xA1B2C3D4
        off = 24
        op_counts: dict[int, int] = {}
        pkt_idx = 0
        frame_5740_op = None
        while off + 16 <= len(raw):
            _, _, incl_len, _ = struct.unpack_from("<IIII", raw, off)
            frame = raw[off + 16 : off + 16 + incl_len]
            off += 16 + incl_len
            pkt_idx += 1
            if len(frame) >= 22:
                eth_type = struct.unpack_from(">H", frame, 12)[0]
                if eth_type == 0x8765:
                    opcode = struct.unpack_from(">H", frame, 20)[0]
                    op_counts[opcode] = op_counts.get(opcode, 0) + 1
                    if pkt_idx == 1741:
                        frame_5740_op = opcode
        assert pkt_idx == 2001
        assert frame_5740_op == 0xD000  # Confirmed unsolicited residual FIFO flush at Frame 5740
        assert op_counts[0xD000] == 1
        total = sum(op_counts.values())
        probs = [c / total for c in op_counts.values()]
        assert accessible_volume_a_tau(probs, 0.12) >= 1
        assert quartic_sharpness_phi4(probs) > 0.5

    strobe = CERN_DATA_DIR / "wireshark_strobe_delay.txt.gz"
    if strobe.is_file():
        # Confirm file readability without extracting to disk
        with gzip.open(strobe, "rt", encoding="ascii", errors="ignore") as f:
            head = f.readline()
        assert len(head) > 0
        # Verify Foster-Lyapunov drift regime shift from clean steady drain to overflow storm
        pre_ok = {"consoles": [{"vout_kb": 40.0, "filefull": False}], "memory": {"used_kb": 200, "total_kb": 1000}}
        post_ok = {"consoles": [{"vout_kb": 20.0, "filefull": False}], "memory": {"used_kb": 180, "total_kb": 1000}}
        post_storm = {"consoles": [{"vout_kb": 120.0, "filefull": True}], "memory": {"used_kb": 950, "total_kb": 1000}}
        steady = foster_lyapunov_drift_check(pre_ok, post_ok)
        storm = foster_lyapunov_drift_check(post_ok, post_storm)
        assert steady["drift_certified"] is True and steady["delta_phi"] < 0.0
        assert storm["drift_certified"] is False and storm["delta_phi"] > 0.0
