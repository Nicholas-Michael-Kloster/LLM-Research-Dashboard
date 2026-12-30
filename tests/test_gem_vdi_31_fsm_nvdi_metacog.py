"""Verification suite for freestanding zero-FPU C99 FSMGDOS / NVDI /
Operational Metacognition kernels integrated directly into Sovereign GEM VDI 3.1
(`native/c99/libgem_vdi.so`, `nm -u == 0`, `bss == 0`).

Constitutional invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import math
from pathlib import Path
import subprocess

import pytest

from caustic.gem_vdi import (
    DEFAULT_GEM_VDI_SO,
    GEM_VDI_CONSTITUTIONAL,
    GEM_VDI_DEFAULT_BEZ_PARAGRAPHS,
    GEM_VDI_FSM_Q14_HALF,
    GEM_VDI_FSM_Q14_SCALE,
    GEM_VDI_METACOG_Q15_SCALE,
    GemVdiEngine,
    VDI_DEV_SCREEN_ARGB32,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
C99_DIR = REPO_ROOT / "native" / "c99"


def test_libgem_vdi_so_freestanding_nm_u_zero_bss_zero_and_ubsan_asan(tmp_path: Path) -> None:
    """Hard freestanding binary invariants on libgem_vdi.so + standalone UBSan/ASan C99 harness."""
    assert DEFAULT_GEM_VDI_SO.is_file()

    # 1. Zero undefined symbols in libgem_vdi.so (no libc, no libm sqrt/isfinite)
    nm = subprocess.run(["nm", "-u", str(DEFAULT_GEM_VDI_SO)], capture_output=True, text=True, check=True)
    undef = [ln for ln in nm.stdout.splitlines() if ln.strip()]
    assert undef == [], f"libgem_vdi.so must have nm -u == 0, got: {undef}"

    # 2. Zero static writable .bss in libgem_vdi.so
    sz = subprocess.run(["size", str(DEFAULT_GEM_VDI_SO)], capture_output=True, text=True, check=True).stdout
    cols = sz.splitlines()[1].split()
    bss_bytes = int(cols[2])
    assert bss_bytes == 0, f"libgem_vdi.so must have bss == 0, got {bss_bytes}"

    # 3. Freestanding gem_vdi.o obeys nm -u == 0, bss == 0, and <= 81920 B .text ceiling
    obj = tmp_path / "gem_vdi.o"
    subprocess.run(
        [
            "gcc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror",
            "-ffreestanding", "-nostdlib", "-fno-tree-loop-distribute-patterns",
            "-Wpedantic", "-c", str(C99_DIR / "gem_vdi.c"), "-o", str(obj),
        ],
        check=True,
    )
    nm_o = subprocess.run(["nm", "-u", str(obj)], capture_output=True, text=True, check=True)
    assert [ln for ln in nm_o.stdout.splitlines() if ln.strip()] == []
    sz_o = subprocess.run(["size", str(obj)], capture_output=True, text=True, check=True).stdout
    o_cols = sz_o.splitlines()[1].split()
    assert int(o_cols[0]) <= 81920
    assert int(o_cols[2]) == 0

    # 4. Compile & run strict ISO C99 UBSan/ASan binary exercising integrated symbols
    bin_path = tmp_path / "test_gem_vdi_fsm_nvdi_metacog"
    subprocess.run(
        [
            "gcc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-pedantic",
            "-fsanitize=undefined,address",
            str(C99_DIR / "gem_vdi.c"),
            str(C99_DIR / "test_gem_vdi_fsm_nvdi_metacog.c"),
            "-lm",
            "-o", str(bin_path),
        ],
        check=True,
    )
    run = subprocess.run([str(bin_path)], capture_output=True, text=True, check=True)
    assert "PASS: libgem_vdi FSMGDOS/NVDI + Operational Metacognition C99 suite" in run.stdout


def test_fsmgdos_q14_rounding_parts_and_cursor_accumulator() -> None:
    eng = GemVdiEngine()
    assert GEM_VDI_FSM_Q14_SCALE == 16384
    assert GEM_VDI_FSM_Q14_HALF == 8192

    # FSMGDOS p. 15 negative-half rounding: floor(o + 0.5)
    assert eng.fsm_q14_round_half_up(-24576) == -1  # -1.5 -> -1
    assert eng.fsm_q14_round_half_up(-26214) == -2  # -1.6 -> -2
    assert eng.fsm_q14_round_half_up(-8192) == 0    # -0.5 ->  0
    assert eng.fsm_q14_round_half_up(8192) == 1     # +0.5 -> +1
    assert eng.fsm_q14_round_half_up(24576) == 2    # +1.5 -> +2
    assert eng.fsm_floor_div_i64(-1, 16384) == -1
    assert eng.fsm_floor_div_i64(16384, 0) == 0

    # Parts round-trip (mod 16384 remainder in [0, 16383])
    whole, rem = eng.fsm_q14_to_parts(-24576)
    assert (whole, rem) == (-2, 8192)
    assert eng.fsm_q14_from_parts(whole, rem) == -24576

    # Sub-pixel cursor drift elimination: 10 glyphs * (+1.5, -0.5) = (+15, -5)
    cur = eng.fsm_cursor_init(0, 0)
    for _ in range(10):
        px = eng.fsm_cursor_advance(cur, 1, -1, 8192, 8192)
    assert px == (15, -5)
    assert eng.fsm_cursor_px(cur) == (15, -5)


def test_fsmgdos_conic_to_cubic_bezier_buffering_and_vsl_width_snap() -> None:
    eng = GemVdiEngine()

    # Invalid sharpness rejected (0, negative, Inf, NaN)
    assert eng.fsm_conic_to_cubic((0.0, 0.0), (1.0, 2.0), (2.0, 0.0), 0.0) is None
    assert eng.fsm_conic_to_cubic((0.0, 0.0), (1.0, 2.0), (2.0, 0.0), -1.0) is None
    assert eng.fsm_conic_to_cubic((0.0, 0.0), (1.0, 2.0), (2.0, 0.0), float("inf")) is None
    assert eng.fsm_conic_to_cubic((0.0, 0.0), (1.0, 2.0), (2.0, 0.0), float("nan")) is None

    # Parabola (sharp_sq = 1.0 => s = 1, f = 2/3)
    parab = eng.fsm_conic_to_cubic((0.0, 0.0), (1.0, 2.0), (2.0, 0.0), 1.0)
    assert parab is not None
    assert parab["sharpness"] == pytest.approx(1.0, abs=1e-14)
    assert parab["ratio_f"] == pytest.approx(2.0 / 3.0, abs=1e-14)

    # Quarter circle (sharp_sq = 0.5 => s = sqrt(2)/2, f = (4/3)*(sqrt(2)-1))
    qcirc = eng.fsm_conic_to_cubic((1.0, 0.0), (1.0, 1.0), (0.0, 1.0), 0.5)
    assert qcirc is not None
    expected_kappa = (4.0 / 3.0) * (math.sqrt(2.0) - 1.0)
    assert qcirc["sharpness"] == pytest.approx(math.sqrt(0.5), abs=1e-14)
    assert qcirc["ratio_f"] == pytest.approx(expected_kappa, abs=1e-14)

    # Flattening at depth 7 -> 2^7 = 128 segments -> 129 vertices with radial err < 2.73e-4
    pts = eng.fsm_bez_flatten_cubic(qcirc, 7)
    assert len(pts) == 129
    max_r_err = max(abs(math.hypot(x, y) - 1.0) for x, y in pts)
    assert max_r_err < 0.000273

    # Segment count (2^d), flag word count (n+1)//2, 16*nparagraphs app buffer, fit check & odd width snap
    assert eng.fsm_bez_segment_count(0) == 1
    assert eng.fsm_bez_segment_count(5) == 32
    assert eng.fsm_bez_segment_count(7) == 128
    assert eng.fsm_bez_segment_count(12) == 128
    assert eng.fsm_bez_flag_words(1) == 1
    assert eng.fsm_bez_flag_words(4) == 2
    assert eng.fsm_bez_flag_words(5) == 3
    assert eng.fsm_app_buff_bytes(GEM_VDI_DEFAULT_BEZ_PARAGRAPHS) == 8192

    fits_15, req_15 = eng.fsm_bez_fits_buffer(15, 7, GEM_VDI_DEFAULT_BEZ_PARAGRAPHS)
    assert fits_15 is True and req_15 == 7684
    fits_17, req_17 = eng.fsm_bez_fits_buffer(17, 7, GEM_VDI_DEFAULT_BEZ_PARAGRAPHS)
    assert fits_17 is False and req_17 == 8708

    assert eng.fsm_vsl_width_snap(0) == 1
    assert eng.fsm_vsl_width_snap(1) == 1
    assert eng.fsm_vsl_width_snap(2) == 1
    assert eng.fsm_vsl_width_snap(4) == 3
    assert eng.fsm_vsl_width_snap(5) == 5


def test_nvdi_rop2_transforms_caches_and_dpi_scaling() -> None:
    eng = GemVdiEngine()

    # All 16 ROP2 truth tables form a bijection on 4-bit (src, dst) truth space
    seen_tt: set[int] = set()
    for mode in range(16):
        tt = 0
        for s in (0, 1):
            for d in (0, 1):
                bit = eng.nvdi_rop2_u64(mode, s, d) & 1
                tt |= bit << (s * 2 + d)
        seen_tt.add(tt)
    assert len(seen_tt) == 16

    # 64-bit buffer XOR blit & 4 writing modes
    out_xor = eng.nvdi_rop2_buffer(6, [0xAAAAAAAAAAAAAAAA, 0xF0F0F0F00F0F0F0F], [0x5555555555555555, 0xFFFFFFFFFFFFFFFF])
    assert out_xor == [0xFFFFFFFFFFFFFFFF, 0x0F0F0F0FF0F0F0F0]
    assert eng.nvdi_vswr_pixel(1, 0, 9, 7) == 0
    assert eng.nvdi_vswr_pixel(2, 0, 9, 7) == 9
    assert eng.nvdi_vswr_pixel(3, 5, 3, 7) == 6
    assert eng.nvdi_vswr_pixel(4, 0, 9, 7) == 7

    # Lossless Packed8 -> Interleaved -> Standard Planar -> Interleaved -> Packed8 round-trip
    w, h, nplanes = 20, 6, 4
    wdwidth = eng.nvdi_mfdb_wdwidth(w)
    assert wdwidth == 2
    orig = bytes((i * 7 + 3) & 0x0F for i in range(w * h))
    inter = eng.nvdi_packed8_to_interleaved(orig, w, h, nplanes)
    std_pl = eng.nvdi_vr_trnfm_interleaved_to_standard(inter, wdwidth, h, nplanes)
    inter2 = eng.nvdi_vr_trnfm_standard_to_interleaved(std_pl, wdwidth, h, nplanes)
    assert inter2 == inter
    rt = eng.nvdi_interleaved_to_packed8(inter2, w, h, nplanes)
    assert rt == orig

    # FSM 84*(w+h) misc cache, NVDI 5-cache minimums, and quadratic DPI print-data scaling
    assert eng.fsm_misc_cache_bytes(24, 36) == 5040
    assert eng.nvdi_cache_total_bytes(32000, 64000, 128000, 16000, 32000) == 272000
    assert eng.nvdi_cache_meets_minimums(32000, 64000, 128000, 16000, 32000) is True
    assert eng.nvdi_cache_meets_minimums(4096, 64000, 128000, 16000, 32000) is False
    assert eng.nvdi_print_data_scale_bytes(1_000_000, 300, 600) == 4_000_000


def test_zero_fpu_metacognition_zoecard_0lsb_parity_and_theorem6() -> None:
    eng = GemVdiEngine()
    assert GEM_VDI_METACOG_Q15_SCALE == 32768

    # 64-bit SWAR popcount + warp-ballot bitmask A_tau
    assert eng.metacog_popcount_u64(0) == 0
    assert eng.metacog_popcount_u64(0xFFFFFFFFFFFFFFFF) == 64
    assert eng.metacog_popcount_u64(0x0123456789ABCDEF) == 32

    # Exact ZoeCard INS 0x03 0-LSB parity vector: [0.70, 0.20, 0.08, 0.02] * 32768
    q15 = [22938, 6554, 2621, 655]
    a_lo, masks = eng.metacog_bitmask_a_tau_u16(q15, 1638)
    assert a_lo == 3 and masks == [0x7]

    res = eng.metacog_bandpass_eval_q(q15, GEM_VDI_METACOG_Q15_SCALE, 1638, 8192)
    assert res["scale"] == 32768
    assert res["n"] == 4
    assert res["a_lo"] == 3
    assert res["a_hi"] == 1
    assert res["edge_band_count"] == 2
    assert res["k_id_sum_q"] == 32768
    assert res["k_band_sum_q"] == 12453      # Exact 0-LSB match with ZoeCard INS 0x03
    assert res["m2_per_term_q"] == 17588     # Exact 0-LSB match with ZoeCard INS 0x03
    assert res["m2_q"] == 17590              # Exact 64-bit floor(sum(q^2)/32768)
    assert res["m2_exact_num"] == 576405426
    assert res["m4_scaled_q"] > 0
    assert res["markov_strict_ok"] is True
    assert res["constitutional"] == GEM_VDI_CONSTITUTIONAL

    # Theorem 6 Stencil-vs-AA Conservative-Rasterization Aliasing Envelope audit
    cov = [0, 16384, 16384, 0, 16384, 8192, 0, 16384, 16384, 4096, 12288, 0]
    audit = eng.metacog_stencil_aliasing_audit_q14(cov, 164)
    assert audit["n_pixels"] == 12
    assert audit["a_half"] == 6
    assert audit["edge_band_pixels"] == 3
    assert audit["theorem6_holds"] is True
    assert audit["abs_area_err_q14"] <= audit["bound_rhs_q14"]
    assert audit["constitutional"] == GEM_VDI_CONSTITUTIONAL


def test_fsmgdos_vdipb_opcodes_245_to_255_and_constitutional_invariants() -> None:
    """Confirm FSMGDOS opcodes 245, 246, 247, 251, 252, 253, 255 dispatch cleanly via VDIPB."""
    assert GEM_VDI_CONSTITUTIONAL == {
        "advisory_only": True,
        "clinical_action_authorized": False,
        "cure_claim": False,
        "wet_lab_validation_required": True,
        "sentience_claimed": False,
        "zoe_clone_claimed": False,
        "l5_agi_qualified": False,
    }
    eng = GemVdiEngine()
    wk = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, 160, 120)
    h = wk.handle

    assert eng.dispatch_pb(245, h, intin=(0,))["status"] == 0        # vst_error
    r_arb = eng.dispatch_pb(246, h, intin=(15,))                     # vst_arbpt
    assert r_arb["status"] == 0 and r_arb["intout"] == [15]
    r_set = eng.dispatch_pb(252, h, intin=(13,))                     # vst_setsize
    assert r_set["status"] == 0 and r_set["intout"] == [13]
    r_sk = eng.dispatch_pb(253, h, intin=(-180,))                    # vst_skew
    assert r_sk["status"] == 0 and r_sk["intout"] == [-180]
    r_adv = eng.dispatch_pb(247, h, intin=(ord("A"),))               # vqt_advance
    assert r_adv["status"] == 0 and len(r_adv["ptsout"]) == 4 and r_adv["ptsout"][0] > 0
    r_csz = eng.dispatch_pb(255, h, intin=(0,))                      # vqt_cachesize
    assert r_csz["status"] == 0 and len(r_csz["intout"]) == 2
    r_fl = eng.dispatch_pb(251, h)                                   # v_flushcache
    assert r_fl["status"] == 0 and r_fl["intout"] == [0]

    eng.close_workstation(h)
