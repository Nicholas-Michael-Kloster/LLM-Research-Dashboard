"""Comprehensive Verification Suite for GEM & Atari Books Mathematical Core (Track 1).

Verifies:
  1. Freestanding zero-libc C99 compilation (-ffreestanding -nostdlib -fno-builtin
     -fno-tree-loop-distribute-patterns) with nm -u == 0 and strict .text ceilings
     on dri_gem_math_books.o (plus zero-FPU -mno-sse -mno-80387 check),
     dri_gem_vdi_opt.o (<= 12,288 B), and gem_vdi.o (<= 81,920 B after gem_vdi_tables.h fix).
  2. ASan + UBSan -Werror C99 test binaries (test_dri_gem_math_books & test_dri_gem_vdi_opt).
  3. Wing-4 SHADOWED outline fix & math additions in libdri_gem_vdi_opt.so.
  4. Line Style #3 fix (0xCCCC -> 0xE0E0) in gem_vdi_tables.h.
  5. Bit-exact parity between C99 ctypes libdri_gem_math_books.so and pure-Python fallback
     across all Groups A..F, including 250+ forward & 250+ reverse BLiTTER spans.
  6. SymPy symbolic verification of exact rational, fixed-point, conic-to-cubic,
     tangent skew, clock, and coordinate edge cases.
  7. SHA-384 receipts, zero U+2014 em dashes, and all 7 constitutional invariants.
"""
from __future__ import annotations

import ctypes
from pathlib import Path
import random
import re
import subprocess

import pytest
import sympy as sp

from caustic.gem_math_books import (
    BLIT_FXSR,
    BLIT_NFSR,
    DRI_MATH_BOOKS_ABI_VERSION,
    DRI_MATH_BOOKS_CONSTITUTIONAL_MASK,
    FL3DACT,
    FL3DBAK,
    FL3DIND,
    GEM_MATH_BOOKS_CONSTITUTIONAL,
    GEM_MATH_BOOKS_CONTRACT,
    GemMathBooksEngine,
    ICON_H,
    ICON_W,
    OF_DEFAULT,
    OF_EXIT,
    OS_OUTLINED,
    OS_SHADOWED,
    VDI_LINE_STYLE_MASKS,
    WC_BORDER,
    WC_WORK,
    WK_CLOSER,
    WK_DNARROW,
    WK_FULLER,
    WK_HOTCLOSE,
    WK_HSLIDE,
    WK_INFO,
    WK_LFARROW,
    WK_MOVER,
    WK_NAME,
    WK_RTARROW,
    WK_SIZER,
    WK_SMALLER,
    WK_UPARROW,
    WK_VSLIDE,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
C99_DIR = REPO_ROOT / "native" / "c99"


def _sympy_sym_half_up(num: int, den: int) -> int:
    """Exact SymPy rational symmetric half-away-from-zero rounding."""
    r = sp.Rational(num, den)
    if r >= 0:
        return int(sp.floor(r + sp.Rational(1, 2)))
    return int(-sp.floor(-r + sp.Rational(1, 2)))


def _ref_blitter_span_oracle(
    src_words: list[int],
    dst_words: list[int],
    sx: int,
    dx: int,
    width_px: int,
    hop: int,
    op: int,
    halftone_word: int,
) -> list[int]:
    """Bit-by-bit Atari ST BLiTTER ground-truth oracle."""
    out = list(dst_words)
    for i in range(width_px):
        spx = sx + i
        dpx = dx + i
        sb = (src_words[spx >> 4] >> (15 - (spx & 15))) & 1
        hb = (halftone_word >> (15 - (dpx & 15))) & 1
        db = (out[dpx >> 4] >> (15 - (dpx & 15))) & 1
        hm = hop & 3
        if hm == 0:
            hbit = 1
        elif hm == 1:
            hbit = hb
        elif hm == 2:
            hbit = sb
        else:
            hbit = sb & hb
        m = op & 15
        truth = {
            0: 0,
            1: hbit & db,
            2: hbit & (1 - db),
            3: hbit,
            4: (1 - hbit) & db,
            5: db,
            6: hbit ^ db,
            7: hbit | db,
            8: (1 - hbit) & (1 - db),
            9: (1 - hbit) ^ db,
            10: 1 - db,
            11: hbit | (1 - db),
            12: 1 - hbit,
            13: (1 - hbit) | db,
            14: (1 - hbit) | (1 - db),
            15: 1,
        }[m]
        mask = 1 << (15 - (dpx & 15))
        if truth:
            out[dpx >> 4] |= mask
        else:
            out[dpx >> 4] &= (~mask) & 0xFFFF
    return out


def test_freestanding_zero_libc_ceilings_and_asan_ubsan_binaries(tmp_path: Path) -> None:
    """Verify freestanding nm -u == 0, strict .text ceilings, zero FPU, and ASan+UBSan suites."""
    fs_flags = [
        "gcc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror",
        "-ffreestanding", "-nostdlib", "-fno-builtin", "-fno-tree-loop-distribute-patterns",
    ]
    targets = [
        ("dri_gem_math_books.c", 16384, True),
        ("dri_gem_vdi_opt.c", 12288, False),
        ("gem_vdi.c", 81920, True),
    ]
    for src_name, ceiling, pedantic in targets:
        obj = tmp_path / f"{Path(src_name).stem}.o"
        cmd = list(fs_flags)
        if pedantic:
            cmd.append("-Wpedantic")
        cmd.extend(["-c", str(C99_DIR / src_name), "-o", str(obj)])
        subprocess.run(cmd, check=True)

        nm_out = subprocess.run(["nm", "-u", str(obj)], capture_output=True, text=True, check=True)
        undef_lines = [ln for ln in nm_out.stdout.splitlines() if ln.strip()]
        assert len(undef_lines) == 0, f"{src_name} has undefined symbols: {undef_lines}"

        sz_out = subprocess.run(["size", str(obj)], capture_output=True, text=True, check=True)
        text_bytes = int(sz_out.stdout.splitlines()[1].split()[0])
        assert text_bytes <= ceiling, f"{src_name} .text={text_bytes} exceeds {ceiling}"

    # Pure-integer zero-FPU verification for dri_gem_math_books.c on x86_64
    nofpu_obj = tmp_path / "dri_gem_math_books_nofpu.o"
    subprocess.run(
        fs_flags + [
            "-Wpedantic", "-mno-sse", "-mno-sse2", "-mno-mmx", "-mno-80387",
            "-c", str(C99_DIR / "dri_gem_math_books.c"), "-o", str(nofpu_obj),
        ],
        check=True,
    )
    nm_nofpu = subprocess.run(["nm", "-u", str(nofpu_obj)], capture_output=True, text=True, check=True)
    assert nm_nofpu.stdout.strip() == ""

    # Confirm libdri_gem_math_books.so exists and has nm -u == 0
    so_path = C99_DIR / "libdri_gem_math_books.so"
    assert so_path.is_file()
    nm_so = subprocess.run(["nm", "-u", str(so_path)], capture_output=True, text=True, check=True)
    assert nm_so.stdout.strip() == ""

    # Compile & run ASan + UBSan -Werror test suites
    bin_books = tmp_path / "test_dri_gem_math_books"
    subprocess.run(
        [
            "gcc", "-std=c99", "-O2", "-g", "-fsanitize=address,undefined",
            "-Wall", "-Wextra", "-Werror", "-Wpedantic",
            str(C99_DIR / "dri_gem_math_books.c"),
            str(C99_DIR / "test_dri_gem_math_books.c"),
            "-lm", "-o", str(bin_books),
        ],
        check=True,
    )
    r_books = subprocess.run([str(bin_books)], capture_output=True, text=True, check=True)
    assert "ALL PASS" in r_books.stdout

    bin_opt = tmp_path / "test_dri_gem_vdi_opt"
    subprocess.run(
        [
            "gcc", "-std=c99", "-O2", "-g", "-fsanitize=address,undefined",
            "-Wall", "-Wextra", "-Werror",
            str(C99_DIR / "dri_gem_vdi_opt.c"),
            str(C99_DIR / "test_dri_gem_vdi_opt.c"),
            "-o", str(bin_opt),
        ],
        check=True,
    )
    r_opt = subprocess.run([str(bin_opt)], capture_output=True, text=True, check=True)
    assert "ALL PASS" in r_opt.stdout


def test_gem_vdi_tables_line_style_3_and_vdi_opt_wing4_so() -> None:
    """Verify gem_vdi_tables.h Style #3 == 0xE0E0u and libdri_gem_vdi_opt.so Wing-4 fix + math."""
    tables_text = (C99_DIR / "gem_vdi_tables.h").read_text(encoding="utf-8")
    m = re.search(r"k_gem_vdi_line_styles\[6\]\s*=\s*\{([^}]+)\}", tables_text)
    assert m is not None
    vals = [int(tok.strip().rstrip("uU"), 16) for tok in m.group(1).split(",")]
    assert vals == list(VDI_LINE_STYLE_MASKS)
    assert vals[2] == 0xE0E0

    class _Grect(ctypes.Structure):
        _fields_ = [("x", ctypes.c_int32), ("y", ctypes.c_int32), ("w", ctypes.c_int32), ("h", ctypes.c_int32)]

    class _Obj(ctypes.Structure):
        _fields_ = [
            ("ob_next", ctypes.c_int16), ("ob_head", ctypes.c_int16), ("ob_tail", ctypes.c_int16),
            ("ob_type", ctypes.c_uint16), ("ob_flags", ctypes.c_uint16), ("ob_state", ctypes.c_uint16),
            ("ob_spec", ctypes.c_uint32),
            ("ob_x", ctypes.c_int16), ("ob_y", ctypes.c_int16), ("ob_w", ctypes.c_int16), ("ob_h", ctypes.c_int16),
        ]

    opt_lib = ctypes.CDLL(str(C99_DIR / "libdri_gem_vdi_opt.so"))
    opt_lib.dri_objc_dirty_bbox.argtypes = [ctypes.POINTER(_Obj), ctypes.c_int32, ctypes.c_int32, ctypes.POINTER(_Grect)]
    opt_lib.dri_objc_dirty_bbox.restype = ctypes.c_int32
    opt_lib.dri_x_mul_div.argtypes = [ctypes.c_int32, ctypes.c_int32, ctypes.c_int32]
    opt_lib.dri_x_mul_div.restype = ctypes.c_int32
    opt_lib.dri_fix31_round_px.argtypes = [ctypes.c_int32]
    opt_lib.dri_fix31_round_px.restype = ctypes.c_int32
    opt_lib.dri_conic_to_cubic_q16.argtypes = [
        ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
        ctypes.c_int32, ctypes.c_int32, ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_int32),
        ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_int32),
    ]
    opt_lib.dri_conic_to_cubic_q16.restype = ctypes.c_int32

    tree = (_Obj * 2)()
    tree[0] = _Obj(-1, 1, 1, 20, 0, 0, 0, 0, 0, 640, 400)
    bb = _Grect()
    # SHADOWED must pad strictly (0, 0, +2, +2), fixing Wing-4 symmetric -3/+6 bug
    tree[1] = _Obj(0, -1, -1, 20, 0x20, OS_SHADOWED, 0, 50, 60, 120, 40)
    assert opt_lib.dri_objc_dirty_bbox(tree, 2, 1, ctypes.byref(bb)) == 1
    assert (bb.x, bb.y, bb.w, bb.h) == (50, 60, 122, 42)
    # OUTLINED -> (-3, -3, +6, +6)
    tree[1].ob_state = OS_OUTLINED
    assert opt_lib.dri_objc_dirty_bbox(tree, 2, 1, ctypes.byref(bb)) == 1
    assert (bb.x, bb.y, bb.w, bb.h) == (47, 57, 126, 46)

    # Parity with dri_gem_math_books
    eng = GemMathBooksEngine()
    for args in [(1, 1, 2), (-3, 1, 2), (100000, 100000, 100000), (-7, 5, 3)]:
        assert int(opt_lib.dri_x_mul_div(*args)) == eng.x_mul_div(*args)
    for fv in (0, 32767, 32768, -32768, -32769, -98305, 2147483647, -2147483648):
        assert int(opt_lib.dri_fix31_round_px(fv)) == eng.fix31_round_px(fv)
    c1x, c1y, c2x, c2y = ctypes.c_int32(), ctypes.c_int32(), ctypes.c_int32(), ctypes.c_int32()
    assert opt_lib.dri_conic_to_cubic_q16(
        0, 0, 300, 600, 600, 0, 16384,
        ctypes.byref(c1x), ctypes.byref(c1y), ctypes.byref(c2x), ctypes.byref(c2y),
    ) == 1
    assert (c1x.value, c1y.value, c2x.value, c2y.value) == (200, 400, 400, 400)


def test_group_a_and_b_sympy_verification_and_ctypes_parity() -> None:
    """SymPy-verified edge cases and bit-exact C99 <-> Python parity for Groups A & B."""
    c_eng = GemMathBooksEngine()
    p_eng = GemMathBooksEngine(force_python=True)
    assert c_eng.native_active is True
    assert p_eng.native_active is False
    assert c_eng.abi_version() == p_eng.abi_version() == DRI_MATH_BOOKS_ABI_VERSION
    assert c_eng.constitutional_mask() == p_eng.constitutional_mask() == DRI_MATH_BOOKS_CONSTITUTIONAL_MASK

    # Group A: X_MUL_DIV verified against exact SymPy Rational symmetric half-away-from-zero
    mul_cases = [
        (1, 1, 2), (-1, 1, 2), (1, -1, 2), (-1, -1, 2), (1, 1, -2), (-1, 1, -2),
        (3, 1, 2), (-3, 1, 2), (2, 1, 3), (-2, 1, 3), (1, 1, 3), (-1, 1, 3),
        (32767, 639, 32767), (100000, 200000, 50000), (-999999, 777777, 123456),
    ]
    for m1, m2, d1 in mul_cases:
        expected = _sympy_sym_half_up(m1 * m2, d1)
        assert c_eng.x_mul_div(m1, m2, d1) == expected
        assert p_eng.x_mul_div(m1, m2, d1) == expected
    assert c_eng.x_mul_div(123, 456, 0) == p_eng.x_mul_div(123, 456, 0) == 0

    # NDC <-> RC exact round-trip across 0..max_x and 0..max_y
    for mx, my in ((319, 199), (639, 399), (1279, 959)):
        for x in range(0, mx + 1):
            nx, ny = c_eng.rc_to_ndc_debiased(x, 0, mx, my)
            assert (nx, ny) == p_eng.rc_to_ndc_debiased(x, 0, mx, my)
            rx, ry = c_eng.ndc_to_rc(nx, ny, mx, my)
            assert (rx, ry) == p_eng.ndc_to_rc(nx, ny, mx, my) == (x, 0)
        for y in range(0, my + 1):
            nx, ny = c_eng.rc_to_ndc_debiased(mx, y, mx, my)
            assert (nx, ny) == p_eng.rc_to_ndc_debiased(mx, y, mx, my)
            rx, ry = c_eng.ndc_to_rc(nx, ny, mx, my)
            assert (rx, ry) == p_eng.ndc_to_rc(nx, ny, mx, my) == (mx, y)

    # Aspect ratio & submicron DPI against SymPy Rational
    assert c_eng.aspect_ry(100, 169, 338) == p_eng.aspect_ry(100, 169, 338) == 50
    for um, k in ((254, 0), (372, 0), (847, 1), (4233, 2), (10000, 3)):
        exp_dpi = _sympy_sym_half_up(25400 * (10 ** k), um)
        assert c_eng.submicron_dpi(um, k) == p_eng.submicron_dpi(um, k) == exp_dpi

    # FIX31 & FSM Q14 against SymPy exact floor
    for fv in (0, 32767, 32768, 65536, -1, -32768, -32769, -65536, -98304, -98305, 2147483647, -2147483648):
        exp = int(sp.floor(sp.Rational(fv + 32768, 65536)))
        assert c_eng.fix31_round_px(fv) == p_eng.fix31_round_px(fv) == exp
    for v, rem in ((10, 0), (10, 8191), (10, 8192), (-2, 8192), (-2, 6554), (0, 24576), (0, -8192), (0, -8193)):
        exp = int(sp.floor(sp.Rational(v * 16384 + rem + 8192, 16384)))
        assert c_eng.fsm_q14_round(v, rem) == p_eng.fsm_q14_round(v, rem) == exp

    # Group B: Conic-to-cubic symbolic SymPy proof
    s_sym = sp.Symbol("s", positive=True)
    f_sym = (4 * s_sym) / (3 * (s_sym + 1))
    assert sp.simplify(f_sym.subs(s_sym, 1) - sp.Rational(2, 3)) == 0
    kappa_sym = sp.simplify(f_sym.subs(s_sym, 1 / sp.sqrt(2)))
    assert sp.simplify(kappa_sym - 4 * (sp.sqrt(2) - 1) / 3) == 0

    assert c_eng.conic_to_cubic_q16(0, 0, 300, 600, 600, 0, 0) is None
    assert p_eng.conic_to_cubic_q16(0, 0, 300, 600, 600, 0, 0) is None
    assert c_eng.conic_to_cubic_q16(0, 0, 300, 600, 600, 0, 16384) == (200, 400, 400, 400)
    assert p_eng.conic_to_cubic_q16(0, 0, 300, 600, 600, 0, 16384) == (200, 400, 400, 400)

    # Quarter-circle Q16 vs SymPy 4*(sqrt(2)-1)/3 * 65536
    qc_c = c_eng.conic_to_cubic_q16(65536, 0, 65536, 65536, 0, 65536, 8192)
    qc_p = p_eng.conic_to_cubic_q16(65536, 0, 65536, 65536, 0, 65536, 8192)
    assert qc_c == qc_p and qc_c is not None
    kappa_q16 = float(kappa_sym.evalf() * 65536)
    assert abs(qc_c[1] - kappa_q16) < 1.0
    assert abs(qc_c[2] - kappa_q16) < 1.0

    # vst_skew_dx vs exact SymPy -dy * tan(skew_10 * pi / 1800)
    for s10 in (-950, -890, -600, -450, -155, -10, 0, 10, 155, 450, 600, 890, 950):
        got_c = c_eng.vst_skew_dx(1000, s10)
        got_p = p_eng.vst_skew_dx(1000, s10)
        assert got_c == got_p
        clamped = max(-890, min(890, s10))
        exact = float((-1000 * sp.tan(sp.Rational(clamped, 1800) * sp.pi)).evalf())
        assert abs(got_c - exact) <= 0.51

    # v_bez_qual_parse
    for pkt, exp in (
        ([32, 1, 80], 80),
        ([32, 1, 120], 100),
        ([32, 1, -5], 0),
        ([32, 65], 65),
        ([32, 1], 1),
        ([32, 140], 100),
        ([31, 1, 50], -1),
        ([32, 9, 50], -1),
    ):
        assert c_eng.v_bez_qual_parse(pkt) == p_eng.v_bez_qual_parse(pkt) == exp

    # v_justified_distribute positive stretch & negative compression
    for diff in (-25, -7, -1, 0, 1, 7, 25):
        for gaps in (1, 3, 5, 8):
            dc = c_eng.v_justified_distribute(diff, gaps)
            dp = p_eng.v_justified_distribute(diff, gaps)
            assert dc == dp and len(dc) == gaps and sum(dc) == diff
            assert max(dc) - min(dc) <= 1


def test_group_c_and_d_palettes_blitter_wing3_fuzz_and_linea() -> None:
    """Verify Group C palette/video codecs and Group D BLiTTER (500+ random fwd/rev spans)."""
    c_eng = GemMathBooksEngine()
    p_eng = GemMathBooksEngine(force_python=True)

    # ST 3-bit, STE 4-bit nibble, Falcon RGB565, VDI<->HW indices
    for c3 in range(8):
        v = c_eng.st_hw3_to_vdi(c3)
        vp = c_eng.st_hw3_to_vdi_p178(c3)
        assert v == p_eng.st_hw3_to_vdi(c3)
        assert vp == p_eng.st_hw3_to_vdi_p178(c3)
        assert c_eng.st_vdi_to_hw3(v) == p_eng.st_vdi_to_hw3(v) == c3
        assert c_eng.st_vdi_to_hw3(vp) == c3
        assert c_eng.st_hw3_to_u8(c3) == p_eng.st_hw3_to_u8(c3)

    for v4 in range(16):
        enc = c_eng.ste_encode_nibble(v4)
        assert enc == p_eng.ste_encode_nibble(v4)
        assert c_eng.ste_decode_nibble(enc) == p_eng.ste_decode_nibble(enc) == v4
    assert c_eng.ste_pack_rgb12(14, 14, 14) == p_eng.ste_pack_rgb12(14, 14, 14) == 0x0777
    assert c_eng.ste_unpack_rgb12(c_eng.ste_pack_rgb12(11, 6, 3)) == (11, 6, 3)

    px = c_eng.falcon_rgb565_pack(248, 128, 32, 1)
    assert px == p_eng.falcon_rgb565_pack(248, 128, 32, 1)
    assert c_eng.falcon_rgb565_unpack(px) == p_eng.falcon_rgb565_unpack(px)
    assert c_eng.falcon_vsetmask_apply(px, 0xFFFF, 0x0000, 2) == p_eng.falcon_vsetmask_apply(px, 0xFFFF, 0x0000, 2)

    for planes, count in ((1, 2), (2, 4), (4, 16), (8, 256)):
        for idx in range(count):
            hw = c_eng.vdi_to_hw_index(idx, planes)
            assert hw == p_eng.vdi_to_hw_index(idx, planes)
            assert c_eng.hw_to_vdi_index(hw, planes) == p_eng.hw_to_vdi_index(hw, planes) == idx

    # EX10.S 2x2 mono downsample & STE HSCROLL/LINEWID
    r0 = [0xFC00, 0xAA55]
    r1 = [0xE200, 0x55AA]
    assert c_eng.mono_2x2_downsample_row(r0, r1) == p_eng.mono_2x2_downsample_row(r0, r1)
    for xpx in (0, 1, 15, 16, 21, 35):
        assert c_eng.ste_hscroll_linewid(40, 20, 4, xpx) == p_eng.ste_hscroll_linewid(40, 20, 4, xpx)

    # Group D: Wing-3 explicit cases + 250 forward & 250 reverse random BLiTTER spans (0 mismatches!)
    rng = random.Random(20260401)
    explicit = [(1, 0, 8, 2, 3, False), (0, 0, 16, 2, 3, True), (0, 4, 8, 2, 3, True)]
    for sx, dx, w, hop, op, rev in explicit:
        src = [rng.getrandbits(16) for _ in range(8)]
        dst = [rng.getrandbits(16) for _ in range(8)]
        ht = rng.getrandbits(16)
        exp = _ref_blitter_span_oracle(src, dst, sx, dx, w, hop, op, ht)
        rc_c, out_c = c_eng.blitter_span_1bpp(src, dst, sx, dx, w, hop=hop, op=op, halftone_word=ht, reverse_scan=rev)
        rc_p, out_p = p_eng.blitter_span_1bpp(src, dst, sx, dx, w, hop=hop, op=op, halftone_word=ht, reverse_scan=rev)
        assert rc_c == rc_p > 0 and out_c == out_p == exp

    for _ in range(250):
        src = [rng.getrandbits(16) for _ in range(12)]
        dst = [rng.getrandbits(16) for _ in range(12)]
        sx = rng.randrange(0, 96)
        dx = rng.randrange(0, 96)
        w = rng.randint(1, 80)
        hop = rng.randrange(0, 4)
        op = rng.randrange(0, 16)
        ht = rng.getrandbits(16)
        exp = _ref_blitter_span_oracle(src, dst, sx, dx, w, hop, op, ht)
        for rev in (False, True):
            rc_c, out_c = c_eng.blitter_span_1bpp(src, dst, sx, dx, w, hop=hop, op=op, halftone_word=ht, reverse_scan=rev)
            rc_p, out_p = p_eng.blitter_span_1bpp(src, dst, sx, dx, w, hop=hop, op=op, halftone_word=ht, reverse_scan=rev)
            assert rc_c == rc_p > 0 and out_c == out_p == exp

    # Line-A DDAINC & sprite save bytes
    for sh, dh in ((16, 8), (16, 16), (16, 24), (16, 32), (16, 48), (0, 10)):
        assert c_eng.linea_ddainc(sh, dh) == p_eng.linea_ddainc(sh, dh)
    for pl in (1, 2, 4, 8):
        assert c_eng.linea_sprite_save_bytes(pl) == p_eng.linea_sprite_save_bytes(pl) == 10 + 64 * pl


def test_group_e_and_f_clocks_gemdos_m68k_aes_and_receipts() -> None:
    """Verify Groups E & F, SHA-384 receipts, constitutional invariants, and zero em dashes."""
    c_eng = GemMathBooksEngine()
    p_eng = GemMathBooksEngine(force_python=True)

    # Group E: Clocks
    assert c_eng.mfp_timer_hz_x100(64, 192) == p_eng.mfp_timer_hz_x100(64, 192) == 20000
    assert c_eng.mfp_timer_hz_x100(200, 0) == p_eng.mfp_timer_hz_x100(200, 0) == 4800
    assert c_eng.ym2149_tone_hz_x100(284) == p_eng.ym2149_tone_hz_x100(284) == 44014
    assert c_eng.ym2149_env_hz_x100(10) == p_eng.ym2149_env_hz_x100(10) == 78125
    assert [c_eng.ste_dma_rate_hz(i) for i in range(4)] == [6258, 12517, 25033, 50066]
    assert c_eng.lmc1992_word(3, 40) == p_eng.lmc1992_word(3, 40) == 0x04E8
    assert c_eng.falcon_devconnect_hz(2) == p_eng.falcon_devconnect_hz(2) == 32780

    # GEMDOS FAT12, boot sector checksum, DOS date/time, 68000 divu/mulu
    fat = bytes([0xF9, 0xFF, 0xFF, 0x03, 0x40, 0x00])
    assert [c_eng.fat12_next_cluster(fat, cl) for cl in range(4)] == [0xFF9, 0xFFF, 0x003, 0x004]
    assert [p_eng.fat12_next_cluster(fat, cl) for cl in range(4)] == [0xFF9, 0xFFF, 0x003, 0x004]

    raw_sec = bytes((i * 29 + 7) & 0xFF for i in range(512))
    fix_c, fixed_c = c_eng.boot_checksum_fix(raw_sec)
    fix_p, fixed_p = p_eng.boot_checksum_fix(raw_sec)
    assert fix_c == fix_p and fixed_c == fixed_p
    assert c_eng.boot_checksum_calc(fixed_c) == p_eng.boot_checksum_calc(fixed_p) == 0x1234

    dt_c = c_eng.dos_datetime_pack(1987, 6, 15, 14, 32, 46)
    dt_p = p_eng.dos_datetime_pack(1987, 6, 15, 14, 32, 46)
    assert dt_c == dt_p
    assert c_eng.dos_datetime_unpack(dt_c[1], dt_c[2]) == (1987, 6, 15, 14, 32, 46)
    assert p_eng.dos_datetime_unpack(dt_p[1], dt_p[2]) == (1987, 6, 15, 14, 32, 46)

    for n, d in ((0xDEADBEEF, 137), (0xFFFFFFFF, 1), (0xFFFFFFFF, 65535), (0x12345678, 999)):
        assert c_eng.m68k_divu_32_16(n, d) == p_eng.m68k_divu_32_16(n, d) == divmod(n, d)
    assert c_eng.m68k_divu_32_16(100, 0) is None
    for a, b in ((0x12345678, 0x9ABCDEF1), (0xFFFFFFFF, 0xFFFFFFFF), (0x00010001, 0x00010001)):
        exp_m = (a * b) & 0xFFFFFFFF
        assert c_eng.m68k_mulu_32x32_mod32(a, b) == p_eng.m68k_mulu_32x32_mod32(a, b) == exp_m

    # Group F: AES 4.0 / Tim Oren / Balma & Fitler helpers
    assert (WK_SIZER, WK_HSLIDE, WK_HOTCLOSE, WK_SMALLER) == (0x0020, 0x0800, 0x1000, 0x4000)
    assert (FL3DIND, FL3DBAK, FL3DACT) == (0x0200, 0x0400, 0x0600)
    all_flags = (
        WK_NAME | WK_CLOSER | WK_FULLER | WK_MOVER | WK_INFO | WK_SIZER |
        WK_UPARROW | WK_DNARROW | WK_VSLIDE | WK_LFARROW | WK_RTARROW |
        WK_HSLIDE | WK_HOTCLOSE | WK_SMALLER
    )
    for k in (0, WK_NAME, WK_SMALLER, WK_HOTCLOSE, WK_INFO, WK_UPARROW, WK_LFARROW, WK_SIZER, all_flags):
        b_c = c_eng.wind_calc(k, WC_BORDER, 40, 50, 240, 140)
        b_p = p_eng.wind_calc(k, WC_BORDER, 40, 50, 240, 140)
        assert b_c == b_p
        assert c_eng.wind_calc(k, WC_WORK, *b_c) == p_eng.wind_calc(k, WC_WORK, *b_p) == (40, 50, 240, 140)

    assert c_eng.slider_size(-1, 500) == p_eng.slider_size(-1, 500) == -1
    assert c_eng.slider_size(250, 1000) == p_eng.slider_size(250, 1000) == 250
    assert c_eng.slider_pos(400, 200, 1000) == p_eng.slider_pos(400, 200, 1000) == 500
    assert c_eng.slider_offset(500, 200, 1000) == p_eng.slider_offset(500, 200, 1000) == 400

    assert c_eng.rsrc_obfix_coord(0x0050, 8, 320, True) == p_eng.rsrc_obfix_coord(0x0050, 8, 320, True) == 320
    assert c_eng.rsrc_obfix_coord(0xFC05, 8, 640, False) == p_eng.rsrc_obfix_coord(0xFC05, 8, 640, False) == 36
    assert c_eng.form_center_margin(OS_OUTLINED) == p_eng.form_center_margin(OS_OUTLINED) == (-3, -3, 6, 6)
    assert c_eng.form_center_margin(OS_SHADOWED) == p_eng.form_center_margin(OS_SHADOWED) == (0, 0, 2, 2)
    assert c_eng.button_border_px(OF_EXIT | OF_DEFAULT) == p_eng.button_border_px(OF_EXIT | OF_DEFAULT) == 3
    assert c_eng.form_error(-33) == p_eng.form_error(-33) == 2

    slots = [c_eng.iconify_slot(i, 0, 19, 640, 381) for i in range(40)]
    assert slots == [p_eng.iconify_slot(i, 0, 19, 640, 381) for i in range(40)]
    assert all(s is not None for s in slots)
    for i, si in enumerate(slots):
        assert si is not None
        for sj in slots[:i]:
            assert sj is not None
            overlap_x = si[0] < sj[0] + ICON_W and sj[0] < si[0] + ICON_W
            overlap_y = si[1] < sj[1] + ICON_H and sj[1] < si[1] + ICON_H
            assert not (overlap_x and overlap_y)
    assert c_eng.iconify_slot(40, 0, 19, 640, 381) is None

    # SHA-384 receipts, snapshot & constitutional invariants
    snap = c_eng.snapshot()
    assert snap["contract"] == GEM_MATH_BOOKS_CONTRACT
    assert snap["native_active"] is True
    assert len(snap["sha384"]) == 96 and len(snap["so_sha384"]) == 96
    for k, v in GEM_MATH_BOOKS_CONSTITUTIONAL.items():
        assert snap[k] is v
    rcpt = c_eng.build_receipt("conic_to_cubic_q16", {"sharp_q14": 16384}, (200, 400, 400, 400))
    assert len(rcpt["sha384"]) == 96 and rcpt["advisory_only"] is True and rcpt["clinical_action_authorized"] is False

    # Zero U+2014 em dashes across all owned files
    owned_files = [
        C99_DIR / "dri_gem_math_books.h",
        C99_DIR / "dri_gem_math_books.c",
        C99_DIR / "test_dri_gem_math_books.c",
        C99_DIR / "dri_gem_vdi_opt.h",
        C99_DIR / "dri_gem_vdi_opt.c",
        C99_DIR / "test_dri_gem_vdi_opt.c",
        C99_DIR / "gem_vdi_tables.h",
        REPO_ROOT / "src" / "caustic" / "gem_math_books.py",
        REPO_ROOT / "tests" / "test_gem_books_math_core.py",
    ]
    for fp in owned_files:
        assert "\u2014" not in fp.read_text(encoding="utf-8"), f"U+2014 em dash found in {fp}"
