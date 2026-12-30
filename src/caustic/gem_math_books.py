"""Python ctypes Bridge + Pure-Python Reference Fallback for GEM & Atari Books Math Core.

Wraps `native/c99/libdri_gem_math_books.so` (freestanding zero-libc, zero-heap,
zero-FPU C99, `nm -u == 0`) and provides a bit-exact pure-Python fallback exposing
every formula across Groups A through F with deterministic SHA-384 receipts:
  - Group A: GEM/3.1 & GSX Coordinates / Fixed-Point (X_MUL_DIV, NDC<->RC debiased,
             aspect_ry, submicron DPI, FIX31 round, FSM Q14 round)
  - Group B: FSM-GDOS Conic-to-Cubic Q16, vst_skew_dx, v_bez_qual_parse,
             v_justified_distribute (positive stretch & negative compression)
  - Group C: Atari ST/STE/TT/Falcon Palette & VDI<->HW Index Codecs, EX10.S 2x2
             mono->3-plane downsample, STE HSCROLL/LINEWID
  - Group D: Atari ST BLiTTER Reference Engine (Wing-3 fixed forward & reverse),
             Line-A DDAINC & sprite save buffer bytes
  - Group E: Atari MFP 68901, YM2149, STE DMA & LMC1992, Falcon Devconnect,
             GEMDOS FAT12, boot sector 0x1234 checksum, DOS date/time, 68000 math
  - Group F: AES 4.0 / Tim Oren / Balma & Fitler wind_calc, sliders, rsrc_obfix
             80-col rule, form_center_margin, button borders, form_error, iconify

Zero GTK imports at module level, zero U+2014 em dashes, and all 7 non-clinical
constitutional invariants enforced.
Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

GEM_MATH_BOOKS_CONTRACT = "nuclide-gem-math-books/v1.0"
CONSTITUTIONAL_AXIOM = "measurement != evidence != belief update != action"
GEM_MATH_BOOKS_CONSTITUTIONAL: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

REPO_ROOT = Path(__file__).resolve().parents[2]
C99_DIR = REPO_ROOT / "native" / "c99"
DEFAULT_MATH_BOOKS_SO = C99_DIR / "libdri_gem_math_books.so"

# ABI & Constitutional constants
DRI_MATH_BOOKS_MAGIC = 0x474D4231
DRI_MATH_BOOKS_ABI_VERSION = 0x00010000
DRI_MATH_BOOKS_CONSTITUTIONAL_MASK = 0x09

# Canonical GEM VDI Line Style masks (Style #3 = 0xE0E0 verified Atari/GEM2/NVDI2.10)
VDI_LINE_STYLE_MASKS: tuple[int, ...] = (0xFFFF, 0xFFF0, 0xE0E0, 0xFE38, 0xFF00, 0xF198)

# Group F: Canonical AES 1.0..4.1 Window Kind Flags
WK_NAME = 0x0001
WK_CLOSER = 0x0002
WK_FULLER = 0x0004
WK_MOVER = 0x0008
WK_INFO = 0x0010
WK_SIZER = 0x0020
WK_UPARROW = 0x0040
WK_DNARROW = 0x0080
WK_VSLIDE = 0x0100
WK_LFARROW = 0x0200
WK_RTARROW = 0x0400
WK_HSLIDE = 0x0800
WK_HOTCLOSE = 0x1000
WK_BACKDROP = 0x2000
WK_SMALLER = 0x4000

# Group F: AES OB_FLAGS, 3D Flags & OB_STATE
OF_SELECTABLE = 0x0001
OF_DEFAULT = 0x0002
OF_EXIT = 0x0004
OF_EDITABLE = 0x0008
OF_RBUTTON = 0x0010
OF_LASTOB = 0x0020
OF_TOUCHEXIT = 0x0040
OF_HIDETREE = 0x0080
OF_INDIRECT = 0x0100
FL3DNONE = 0x0000
FL3DIND = 0x0200
FL3DBAK = 0x0400
FL3DACT = 0x0600
FL3DMASK = 0x0600

OS_NORMAL = 0x0000
OS_SELECTED = 0x0001
OS_CROSSED = 0x0002
OS_CHECKED = 0x0004
OS_DISABLED = 0x0008
OS_OUTLINED = 0x0010
OS_SHADOWED = 0x0020

WC_BORDER = 0
WC_WORK = 1
ICON_W = 72
ICON_H = 72

BLIT_FXSR = 0x80
BLIT_NFSR = 0x40

# Pure-Python reference LUTs mirroring dri_gem_math_books.c
_Q30 = 1 << 30
_SIN_DEG_Q30: tuple[int, ...] = tuple(
    int(round(math.sin(math.radians(d)) * _Q30)) for d in range(91)
)
_SIN_TENTH_Q30: tuple[int, ...] = tuple(
    int(round(math.sin(math.radians(t / 10.0)) * _Q30)) for t in range(10)
)
_COS_TENTH_Q30: tuple[int, ...] = tuple(
    int(round(math.cos(math.radians(t / 10.0)) * _Q30)) for t in range(10)
)
_VDI_TO_DEV_2: tuple[int, ...] = (0, 3, 1, 2)
_DEV_TO_VDI_2: tuple[int, ...] = (0, 2, 3, 1)
_VDI_TO_DEV_4: tuple[int, ...] = (0, 15, 1, 2, 4, 6, 3, 5, 7, 8, 9, 10, 12, 14, 11, 13)
_DEV_TO_VDI_4: tuple[int, ...] = (0, 2, 3, 6, 4, 7, 5, 8, 9, 10, 11, 14, 12, 15, 13, 1)
_STE_DMA_RATES: tuple[int, ...] = (6258, 12517, 25033, 50066)


def _clamp_i32(v: int) -> int:
    if v > 2147483647:
        return 2147483647
    if v < -2147483648:
        return -2147483648
    return int(v)


def _clamp_i16(v: int) -> int:
    if v > 32767:
        return 32767
    if v < -32768:
        return -32768
    return int(v)


def _c_trunc_div(a: int, b: int) -> int:
    if b == 0:
        return 0
    neg = (a < 0) ^ (b < 0)
    q = abs(a) // abs(b)
    return -q if neg else q


def _c_trunc_rem(a: int, b: int) -> int:
    return a - _c_trunc_div(a, b) * b


def _sym_mul_div_i64(a: int, b: int, d: int) -> int:
    if d == 0:
        return 0
    prod = a * b
    q0 = _c_trunc_div(prod, d)
    r0 = _c_trunc_rem(prod, d)
    return q0 + _c_trunc_div(2 * r0, d)


def _isqrt_round(n: int) -> int:
    if n <= 0:
        return 0
    r = math.isqrt(n)
    if (n - r * r) > r:
        r += 1
    return r


def _blt_eval_op16(op: int, s: int, d: int) -> int:
    m = op & 0x0F
    ns = (~s) & 0xFFFF
    nd = (~d) & 0xFFFF
    if m == 0x0:
        return 0x0000
    if m == 0x1:
        return s & d
    if m == 0x2:
        return s & nd
    if m == 0x3:
        return s
    if m == 0x4:
        return ns & d
    if m == 0x5:
        return d
    if m == 0x6:
        return s ^ d
    if m == 0x7:
        return s | d
    if m == 0x8:
        return ns & nd
    if m == 0x9:
        return (ns ^ d) & 0xFFFF
    if m == 0xA:
        return nd
    if m == 0xB:
        return s | nd
    if m == 0xC:
        return ns
    if m == 0xD:
        return ns | d
    if m == 0xE:
        return ns | nd
    return 0xFFFF


def _canonical_sha384(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha384(raw).hexdigest()


class GemMathBooksEngine:
    """ctypes wrapper over freestanding C99 `libdri_gem_math_books.so` with bit-exact Python fallback."""

    def __init__(self, so_path: str | Path | None = None, *, force_python: bool = False) -> None:
        self.so_path = Path(so_path) if so_path is not None else DEFAULT_MATH_BOOKS_SO
        self._lib: ctypes.CDLL | None = None
        if not force_python and self.so_path.is_file():
            self._lib = self._load_lib(self.so_path)

    @property
    def native_active(self) -> bool:
        return self._lib is not None

    @property
    def backend_name(self) -> str:
        return "c99" if self._lib is not None else "python"

    @staticmethod
    def _load_lib(path: Path) -> ctypes.CDLL:
        lib = ctypes.CDLL(str(path))
        i16p = ctypes.POINTER(ctypes.c_int16)
        i32p = ctypes.POINTER(ctypes.c_int32)
        u8p = ctypes.POINTER(ctypes.c_uint8)
        u16p = ctypes.POINTER(ctypes.c_uint16)
        u32p = ctypes.POINTER(ctypes.c_uint32)

        lib.dri_math_books_abi_version.argtypes = []
        lib.dri_math_books_abi_version.restype = ctypes.c_uint32
        lib.dri_math_books_constitutional_mask.argtypes = []
        lib.dri_math_books_constitutional_mask.restype = ctypes.c_uint32

        # Group A
        lib.dri_math_x_mul_div.argtypes = [ctypes.c_int32, ctypes.c_int32, ctypes.c_int32]
        lib.dri_math_x_mul_div.restype = ctypes.c_int32
        lib.dri_math_ndc_to_rc.argtypes = [
            ctypes.c_int16, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16, i16p, i16p
        ]
        lib.dri_math_ndc_to_rc.restype = None
        lib.dri_math_rc_to_ndc_debiased.argtypes = [
            ctypes.c_int16, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16, i16p, i16p
        ]
        lib.dri_math_rc_to_ndc_debiased.restype = None
        lib.dri_math_aspect_ry.argtypes = [ctypes.c_int32, ctypes.c_int32, ctypes.c_int32]
        lib.dri_math_aspect_ry.restype = ctypes.c_int32
        lib.dri_math_submicron_dpi.argtypes = [ctypes.c_int32, ctypes.c_int32]
        lib.dri_math_submicron_dpi.restype = ctypes.c_int32
        lib.dri_math_fix31_round_px.argtypes = [ctypes.c_int32]
        lib.dri_math_fix31_round_px.restype = ctypes.c_int32
        lib.dri_math_fsm_q14_round.argtypes = [ctypes.c_int32, ctypes.c_int32]
        lib.dri_math_fsm_q14_round.restype = ctypes.c_int32

        # Group B
        lib.dri_math_conic_to_cubic_q16.argtypes = [
            ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
            ctypes.c_int32, ctypes.c_int32, ctypes.c_uint32, i32p, i32p, i32p, i32p
        ]
        lib.dri_math_conic_to_cubic_q16.restype = ctypes.c_int32
        lib.dri_math_vst_skew_dx.argtypes = [ctypes.c_int32, ctypes.c_int16]
        lib.dri_math_vst_skew_dx.restype = ctypes.c_int32
        lib.dri_math_v_bez_qual_parse.argtypes = [i16p, ctypes.c_int32]
        lib.dri_math_v_bez_qual_parse.restype = ctypes.c_int32
        lib.dri_math_v_justified_distribute.argtypes = [
            ctypes.c_int32, ctypes.c_int32, i32p, ctypes.c_int32
        ]
        lib.dri_math_v_justified_distribute.restype = ctypes.c_int32

        # Group C
        lib.dri_math_st_vdi_to_hw3.argtypes = [ctypes.c_uint16]
        lib.dri_math_st_vdi_to_hw3.restype = ctypes.c_uint8
        lib.dri_math_st_hw3_to_vdi.argtypes = [ctypes.c_uint8]
        lib.dri_math_st_hw3_to_vdi.restype = ctypes.c_uint16
        lib.dri_math_st_hw3_to_vdi_p178.argtypes = [ctypes.c_uint8]
        lib.dri_math_st_hw3_to_vdi_p178.restype = ctypes.c_uint16
        lib.dri_math_st_hw3_to_u8.argtypes = [ctypes.c_uint8]
        lib.dri_math_st_hw3_to_u8.restype = ctypes.c_uint8
        lib.dri_math_ste_encode_nibble.argtypes = [ctypes.c_uint8]
        lib.dri_math_ste_encode_nibble.restype = ctypes.c_uint8
        lib.dri_math_ste_decode_nibble.argtypes = [ctypes.c_uint8]
        lib.dri_math_ste_decode_nibble.restype = ctypes.c_uint8
        lib.dri_math_ste_pack_rgb12.argtypes = [ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8]
        lib.dri_math_ste_pack_rgb12.restype = ctypes.c_uint16
        lib.dri_math_ste_unpack_rgb12.argtypes = [ctypes.c_uint16, u8p, u8p, u8p]
        lib.dri_math_ste_unpack_rgb12.restype = None
        lib.dri_math_falcon_rgb565_pack.argtypes = [
            ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8
        ]
        lib.dri_math_falcon_rgb565_pack.restype = ctypes.c_uint16
        lib.dri_math_falcon_rgb565_unpack.argtypes = [ctypes.c_uint16, u8p, u8p, u8p, u8p]
        lib.dri_math_falcon_rgb565_unpack.restype = None
        lib.dri_math_falcon_vsetmask_apply.argtypes = [
            ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint8
        ]
        lib.dri_math_falcon_vsetmask_apply.restype = ctypes.c_uint16
        lib.dri_math_vdi_to_hw_index.argtypes = [ctypes.c_uint8, ctypes.c_uint8]
        lib.dri_math_vdi_to_hw_index.restype = ctypes.c_uint8
        lib.dri_math_hw_to_vdi_index.argtypes = [ctypes.c_uint8, ctypes.c_uint8]
        lib.dri_math_hw_to_vdi_index.restype = ctypes.c_uint8
        lib.dri_math_mono_2x2_downsample_row.argtypes = [
            u16p, u16p, ctypes.c_uint32, u16p, u16p, u16p
        ]
        lib.dri_math_mono_2x2_downsample_row.restype = ctypes.c_int32
        lib.dri_math_ste_hscroll_linewid.argtypes = [
            ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint8, ctypes.c_uint16, u8p, u16p
        ]
        lib.dri_math_ste_hscroll_linewid.restype = ctypes.c_int32

        # Group D
        lib.dri_math_blitter_skew_flags.argtypes = [
            ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint8
        ]
        lib.dri_math_blitter_skew_flags.restype = ctypes.c_uint8
        lib.dri_math_blitter_span_1bpp.argtypes = [
            u16p, ctypes.c_uint32, u16p, ctypes.c_uint32,
            ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16,
            ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint8
        ]
        lib.dri_math_blitter_span_1bpp.restype = ctypes.c_int32
        lib.dri_math_linea_ddainc.argtypes = [ctypes.c_uint16, ctypes.c_uint16, u8p]
        lib.dri_math_linea_ddainc.restype = ctypes.c_uint16
        lib.dri_math_linea_sprite_save_bytes.argtypes = [ctypes.c_uint8]
        lib.dri_math_linea_sprite_save_bytes.restype = ctypes.c_uint32

        # Group E
        lib.dri_math_mfp_timer_hz_x100.argtypes = [ctypes.c_uint16, ctypes.c_uint8]
        lib.dri_math_mfp_timer_hz_x100.restype = ctypes.c_uint32
        lib.dri_math_ym2149_tone_hz_x100.argtypes = [ctypes.c_uint16]
        lib.dri_math_ym2149_tone_hz_x100.restype = ctypes.c_uint32
        lib.dri_math_ym2149_env_hz_x100.argtypes = [ctypes.c_uint16]
        lib.dri_math_ym2149_env_hz_x100.restype = ctypes.c_uint32
        lib.dri_math_ste_dma_rate_hz.argtypes = [ctypes.c_uint8]
        lib.dri_math_ste_dma_rate_hz.restype = ctypes.c_uint32
        lib.dri_math_lmc1992_word.argtypes = [ctypes.c_uint8, ctypes.c_uint8]
        lib.dri_math_lmc1992_word.restype = ctypes.c_uint16
        lib.dri_math_falcon_devconnect_hz.argtypes = [ctypes.c_uint8]
        lib.dri_math_falcon_devconnect_hz.restype = ctypes.c_uint32
        lib.dri_math_fat12_next_cluster.argtypes = [u8p, ctypes.c_uint32, ctypes.c_uint16]
        lib.dri_math_fat12_next_cluster.restype = ctypes.c_int32
        lib.dri_math_boot_checksum_calc.argtypes = [u8p]
        lib.dri_math_boot_checksum_calc.restype = ctypes.c_uint16
        lib.dri_math_boot_checksum_fix.argtypes = [u8p]
        lib.dri_math_boot_checksum_fix.restype = ctypes.c_uint16
        lib.dri_math_dos_datetime_pack.argtypes = [
            ctypes.c_uint16, ctypes.c_uint8, ctypes.c_uint8,
            ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, u16p, u16p
        ]
        lib.dri_math_dos_datetime_pack.restype = ctypes.c_uint32
        lib.dri_math_dos_datetime_unpack.argtypes = [
            ctypes.c_uint16, ctypes.c_uint16, u16p, u8p, u8p, u8p, u8p, u8p
        ]
        lib.dri_math_dos_datetime_unpack.restype = None
        lib.dri_math_m68k_divu_32_16.argtypes = [ctypes.c_uint32, ctypes.c_uint16, u32p, u16p]
        lib.dri_math_m68k_divu_32_16.restype = ctypes.c_int32
        lib.dri_math_m68k_mulu_32x32_mod32.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
        lib.dri_math_m68k_mulu_32x32_mod32.restype = ctypes.c_uint32

        # Group F
        lib.dri_math_wind_calc.argtypes = [
            ctypes.c_uint16, ctypes.c_uint8,
            ctypes.c_int16, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16,
            i16p, i16p, i16p, i16p
        ]
        lib.dri_math_wind_calc.restype = None
        lib.dri_math_slider_size.argtypes = [ctypes.c_int32, ctypes.c_int32]
        lib.dri_math_slider_size.restype = ctypes.c_int32
        lib.dri_math_slider_pos.argtypes = [ctypes.c_int32, ctypes.c_int32, ctypes.c_int32]
        lib.dri_math_slider_pos.restype = ctypes.c_int32
        lib.dri_math_slider_offset.argtypes = [ctypes.c_int32, ctypes.c_int32, ctypes.c_int32]
        lib.dri_math_slider_offset.restype = ctypes.c_int32
        lib.dri_math_rsrc_obfix_coord.argtypes = [
            ctypes.c_uint16, ctypes.c_int16, ctypes.c_int16, ctypes.c_uint8
        ]
        lib.dri_math_rsrc_obfix_coord.restype = ctypes.c_int16
        lib.dri_math_form_center_margin.argtypes = [ctypes.c_uint16, i16p, i16p, i16p, i16p]
        lib.dri_math_form_center_margin.restype = None
        lib.dri_math_button_border_px.argtypes = [ctypes.c_uint16]
        lib.dri_math_button_border_px.restype = ctypes.c_int32
        lib.dri_math_form_error.argtypes = [ctypes.c_int32]
        lib.dri_math_form_error.restype = ctypes.c_int32
        lib.dri_math_iconify_slot.argtypes = [
            ctypes.c_int32, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16,
            i16p, i16p
        ]
        lib.dri_math_iconify_slot.restype = ctypes.c_int32

        # Group G: Digital Research Artline 2.0 Math & Appendix A Charset LUTs
        lib.dri_math_artline_charset_to_unicode.argtypes = [ctypes.c_uint8, ctypes.c_uint8]
        lib.dri_math_artline_charset_to_unicode.restype = ctypes.c_uint32
        lib.dri_math_artline_unicode_to_code.argtypes = [ctypes.c_uint8, ctypes.c_uint32]
        lib.dri_math_artline_unicode_to_code.restype = ctypes.c_int32
        lib.dri_math_artline_element_points.argtypes = [
            ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16, u8p
        ]
        lib.dri_math_artline_element_points.restype = ctypes.c_uint16
        lib.dri_math_artline_metric_width_milli_in.argtypes = [ctypes.c_uint32]
        lib.dri_math_artline_metric_width_milli_in.restype = ctypes.c_uint16
        lib.dri_math_artline_halftone_grays.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
        lib.dri_math_artline_halftone_grays.restype = ctypes.c_uint32
        lib.dri_math_artline_halftone_lpi.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
        lib.dri_math_artline_halftone_lpi.restype = ctypes.c_uint32
        lib.dri_math_artline_cmyk_ucr_x10.argtypes = [
            ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, i32p, i32p
        ]
        lib.dri_math_artline_cmyk_ucr_x10.restype = None
        lib.dri_math_artline_cmyk_to_cmy_x10.argtypes = [
            ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, i32p, i32p, i32p
        ]
        lib.dri_math_artline_cmyk_to_cmy_x10.restype = None
        lib.dri_math_artline_auto_leading_pt.argtypes = [ctypes.c_uint16]
        lib.dri_math_artline_auto_leading_pt.restype = ctypes.c_uint16
        lib.dri_math_artline_cnf_margin_dev_units.argtypes = [ctypes.c_uint32]
        lib.dri_math_artline_cnf_margin_dev_units.restype = ctypes.c_uint32
        lib.dri_math_artline_font_weight_mask.argtypes = [ctypes.c_uint8, ctypes.c_uint8]
        lib.dri_math_artline_font_weight_mask.restype = ctypes.c_uint8
        lib.dri_math_artline_fallback_font_id.argtypes = [ctypes.c_uint8]
        lib.dri_math_artline_fallback_font_id.restype = ctypes.c_uint8
        lib.dri_math_artline_endcap_len_milli_in.argtypes = [
            ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint8
        ]
        lib.dri_math_artline_endcap_len_milli_in.restype = ctypes.c_uint32
        return lib

    # ------------------------------------------------------------------
    # ABI & Constitutional Probes
    # ------------------------------------------------------------------
    def abi_version(self) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_books_abi_version())
        return DRI_MATH_BOOKS_ABI_VERSION

    def constitutional_mask(self) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_books_constitutional_mask())
        return DRI_MATH_BOOKS_CONSTITUTIONAL_MASK

    # ------------------------------------------------------------------
    # Group A: GEM/3.1 & GSX Coordinates / Fixed-Point
    # ------------------------------------------------------------------
    def x_mul_div(self, m1: int, m2: int, d1: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_x_mul_div(int(m1), int(m2), int(d1)))
        return _clamp_i32(_sym_mul_div_i64(int(m1), int(m2), int(d1)))

    def ndc_to_rc(self, x_ndc: int, y_ndc: int, max_x: int, max_y: int) -> tuple[int, int]:
        if self._lib is not None:
            ox, oy = ctypes.c_int16(), ctypes.c_int16()
            self._lib.dri_math_ndc_to_rc(
                int(x_ndc), int(y_ndc), int(max_x), int(max_y), ctypes.byref(ox), ctypes.byref(oy)
            )
            return int(ox.value), int(oy.value)
        rx = self.x_mul_div(int(x_ndc), int(max_x), 32767)
        ry = int(max_y) - self.x_mul_div(int(y_ndc), int(max_y), 32767)
        return _clamp_i16(rx), _clamp_i16(ry)

    def rc_to_ndc_debiased(self, x_rc: int, y_rc: int, max_x: int, max_y: int) -> tuple[int, int]:
        if self._lib is not None:
            ox, oy = ctypes.c_int16(), ctypes.c_int16()
            self._lib.dri_math_rc_to_ndc_debiased(
                int(x_rc), int(y_rc), int(max_x), int(max_y), ctypes.byref(ox), ctypes.byref(oy)
            )
            return int(ox.value), int(oy.value)
        nx = 0
        ny = 0
        if int(max_x) > 0:
            mx = int(max_x)
            vx = int(x_rc) * 32767
            nx = _c_trunc_div(vx + (mx // 2) if vx >= 0 else vx - (mx // 2), mx)
        if int(max_y) > 0:
            my = int(max_y)
            vy = (my - int(y_rc)) * 32767
            ny = _c_trunc_div(vy + (my // 2) if vy >= 0 else vy - (my // 2), my)
        return _clamp_i16(nx), _clamp_i16(ny)

    def aspect_ry(self, rx: int, pixel_w_um: int, pixel_h_um: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_aspect_ry(int(rx), int(pixel_w_um), int(pixel_h_um)))
        return self.x_mul_div(rx, pixel_w_um, pixel_h_um)

    def submicron_dpi(self, um_val: int, unit_k: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_submicron_dpi(int(um_val), int(unit_k)))
        if int(um_val) <= 0 or int(unit_k) < 0 or int(unit_k) > 3:
            return 0
        return self.x_mul_div(25400, 10 ** int(unit_k), int(um_val))

    def fix31_round_px(self, fix31: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_fix31_round_px(int(fix31)))
        return (int(fix31) + 32768) // 65536

    def fsm_q14_round(self, v: int, rem: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_fsm_q14_round(int(v), int(rem)))
        return _clamp_i32((int(v) * 16384 + int(rem) + 8192) // 16384)

    # ------------------------------------------------------------------
    # Group B: FSM-GDOS Conic-to-Cubic, Bezier & Typography
    # ------------------------------------------------------------------
    def conic_to_cubic_q16(
        self,
        p0x: int, p0y: int,
        tx: int, ty: int,
        p2x: int, p2y: int,
        sharp_q14: int,
    ) -> tuple[int, int, int, int] | None:
        if self._lib is not None:
            c1x, c1y, c2x, c2y = ctypes.c_int32(), ctypes.c_int32(), ctypes.c_int32(), ctypes.c_int32()
            ok = int(self._lib.dri_math_conic_to_cubic_q16(
                int(p0x), int(p0y), int(tx), int(ty), int(p2x), int(p2y), int(sharp_q14),
                ctypes.byref(c1x), ctypes.byref(c1y), ctypes.byref(c2x), ctypes.byref(c2y),
            ))
            if not ok:
                return None
            return int(c1x.value), int(c1y.value), int(c2x.value), int(c2y.value)
        sq = int(sharp_q14) & 0xFFFFFFFF
        if sq == 0:
            return None
        s_q14 = _isqrt_round(sq << 14)
        f_num = 4 * s_q14
        f_den = 3 * (s_q14 + 16384)
        c1x = _clamp_i32(int(p0x) + _sym_mul_div_i64(int(tx) - int(p0x), f_num, f_den))
        c1y = _clamp_i32(int(p0y) + _sym_mul_div_i64(int(ty) - int(p0y), f_num, f_den))
        c2x = _clamp_i32(int(p2x) + _sym_mul_div_i64(int(tx) - int(p2x), f_num, f_den))
        c2y = _clamp_i32(int(p2y) + _sym_mul_div_i64(int(ty) - int(p2y), f_num, f_den))
        return c1x, c1y, c2x, c2y

    def vst_skew_dx(self, dy: int, skew_10: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_vst_skew_dx(int(dy), int(skew_10)))
        s10 = max(-890, min(890, int(skew_10)))
        if s10 == 0 or int(dy) == 0:
            return 0
        abs_s = abs(s10)
        deg = abs_s // 10
        tenth = abs_s % 10
        sa = _SIN_DEG_Q30[deg]
        ca = _SIN_DEG_Q30[90 - deg]
        sb = _SIN_TENTH_Q30[tenth]
        cb = _COS_TENTH_Q30[tenth]
        sv = (sa * cb + ca * sb + (1 << 29)) >> 30
        cv = (ca * cb - sa * sb + (1 << 29)) >> 30
        if cv <= 0:
            return 0
        signed_dy = -int(dy) if s10 > 0 else int(dy)
        return _clamp_i32(_sym_mul_div_i64(signed_dy, sv, cv))

    def v_bez_qual_parse(self, intin: Sequence[int]) -> int:
        n = len(intin)
        if self._lib is not None:
            arr = (ctypes.c_int16 * max(1, n))(*[int(v) for v in intin]) if n > 0 else None
            return int(self._lib.dri_math_v_bez_qual_parse(arr, n))
        if n < 2 or int(intin[0]) != 32:
            return -1
        if n >= 3 and int(intin[1]) == 1:
            prcnt = int(intin[2])
        elif n == 2:
            prcnt = int(intin[1])
        else:
            return -1
        return max(0, min(100, prcnt))

    def v_justified_distribute(self, diff_px: int, n_gaps: int) -> list[int]:
        ng = int(n_gaps)
        if ng <= 0:
            return []
        if self._lib is not None:
            out = (ctypes.c_int32 * ng)()
            rc = int(self._lib.dri_math_v_justified_distribute(int(diff_px), ng, out, ng))
            return [int(out[i]) for i in range(rc)] if rc > 0 else []
        base = _c_trunc_div(int(diff_px), ng)
        rem = _c_trunc_rem(int(diff_px), ng)
        abs_rem = abs(rem)
        step = -1 if rem < 0 else 1
        return [base + (step if i < abs_rem else 0) for i in range(ng)]

    # ------------------------------------------------------------------
    # Group C: Atari ST / STE / TT / Falcon Palette & VDI<->HW Codecs
    # ------------------------------------------------------------------
    def st_vdi_to_hw3(self, vdi_1000: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_st_vdi_to_hw3(int(vdi_1000) & 0xFFFF))
        return min(7, ((int(vdi_1000) & 0xFFFF) + 72) // 143)

    def st_hw3_to_vdi(self, c3: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_st_hw3_to_vdi(int(c3) & 0xFF))
        c = min(7, int(c3) & 0xFF)
        return (c * 1000) // 7

    def st_hw3_to_vdi_p178(self, c3: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_st_hw3_to_vdi_p178(int(c3) & 0xFF))
        c = min(7, int(c3) & 0xFF)
        return 125 * c + 62

    def st_hw3_to_u8(self, c3: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_st_hw3_to_u8(int(c3) & 0xFF))
        c = min(7, int(c3) & 0xFF)
        return (c * 255 + 3) // 7

    def ste_encode_nibble(self, v4: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_ste_encode_nibble(int(v4) & 0xFF))
        x = int(v4) & 0x0F
        return ((x & 1) << 3) | ((x >> 1) & 7)

    def ste_decode_nibble(self, nib: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_ste_decode_nibble(int(nib) & 0xFF))
        x = int(nib) & 0x0F
        return ((x & 7) << 1) | ((x >> 3) & 1)

    def ste_pack_rgb12(self, r4: int, g4: int, b4: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_ste_pack_rgb12(int(r4) & 0xFF, int(g4) & 0xFF, int(b4) & 0xFF))
        return (
            (self.ste_encode_nibble(r4) << 8)
            | (self.ste_encode_nibble(g4) << 4)
            | self.ste_encode_nibble(b4)
        )

    def ste_unpack_rgb12(self, reg12: int) -> tuple[int, int, int]:
        if self._lib is not None:
            r, g, b = ctypes.c_uint8(), ctypes.c_uint8(), ctypes.c_uint8()
            self._lib.dri_math_ste_unpack_rgb12(
                int(reg12) & 0xFFFF, ctypes.byref(r), ctypes.byref(g), ctypes.byref(b)
            )
            return int(r.value), int(g.value), int(b.value)
        v = int(reg12) & 0xFFFF
        return (
            self.ste_decode_nibble((v >> 8) & 0x0F),
            self.ste_decode_nibble((v >> 4) & 0x0F),
            self.ste_decode_nibble(v & 0x0F),
        )

    def falcon_rgb565_pack(self, r8: int, g8: int, b8: int, ovl: int = 0) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_falcon_rgb565_pack(
                int(r8) & 0xFF, int(g8) & 0xFF, int(b8) & 0xFF, int(ovl) & 0xFF
            ))
        r5 = ((int(r8) >> 3) & 0x1F) << 11
        g5 = ((int(g8) >> 3) & 0x1F) << 6
        o1 = (1 if int(ovl) else 0) << 5
        b5 = (int(b8) >> 3) & 0x1F
        return r5 | g5 | o1 | b5

    def falcon_rgb565_unpack(self, px: int) -> tuple[int, int, int, int]:
        if self._lib is not None:
            r, g, b, o = ctypes.c_uint8(), ctypes.c_uint8(), ctypes.c_uint8(), ctypes.c_uint8()
            self._lib.dri_math_falcon_rgb565_unpack(
                int(px) & 0xFFFF, ctypes.byref(r), ctypes.byref(g), ctypes.byref(b), ctypes.byref(o)
            )
            return int(r.value), int(g.value), int(b.value), int(o.value)
        v = int(px) & 0xFFFF
        r5 = (v >> 11) & 0x1F
        g5 = (v >> 6) & 0x1F
        b5 = v & 0x1F
        return ((r5 << 3) | (r5 >> 2)), ((g5 << 3) | (g5 >> 2)), ((b5 << 3) | (b5 >> 2)), ((v >> 5) & 1)

    def falcon_vsetmask_apply(
        self, pixel: int, andmask: int, ormask: int, overlay_force: int = 0
    ) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_falcon_vsetmask_apply(
                int(pixel) & 0xFFFF, int(andmask) & 0xFFFF, int(ormask) & 0xFFFF, int(overlay_force) & 0xFF
            ))
        res = ((int(pixel) & int(andmask)) | int(ormask)) & 0xFFFF
        if int(overlay_force) == 1:
            res |= 0x0020
        elif int(overlay_force) == 2:
            res &= ~0x0020 & 0xFFFF
        return res

    def vdi_to_hw_index(self, vdi_idx: int, planes: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_vdi_to_hw_index(int(vdi_idx) & 0xFF, int(planes) & 0xFF))
        vi = int(vdi_idx) & 0xFF
        p = int(planes) & 0xFF
        if p == 1:
            return vi & 1
        if p == 2:
            return _VDI_TO_DEV_2[vi & 3]
        if p == 4:
            return _VDI_TO_DEV_4[vi & 15]
        if p == 8:
            if vi == 0:
                return 0
            if vi == 1:
                return 255
            if vi == 255:
                return 15
            if vi < 16:
                return _VDI_TO_DEV_4[vi]
            return vi
        return vi

    def hw_to_vdi_index(self, hw_idx: int, planes: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_hw_to_vdi_index(int(hw_idx) & 0xFF, int(planes) & 0xFF))
        hi = int(hw_idx) & 0xFF
        p = int(planes) & 0xFF
        if p == 1:
            return hi & 1
        if p == 2:
            return _DEV_TO_VDI_2[hi & 3]
        if p == 4:
            return _DEV_TO_VDI_4[hi & 15]
        if p == 8:
            if hi == 0:
                return 0
            if hi == 255:
                return 1
            if hi == 15:
                return 255
            if hi < 16:
                return _DEV_TO_VDI_4[hi]
            return hi
        return hi

    def mono_2x2_downsample_row(
        self, row0: Sequence[int], row1: Sequence[int]
    ) -> tuple[list[int], list[int], list[int]]:
        out_words = min(len(row0), len(row1)) // 2
        if out_words <= 0:
            return [], [], []
        if self._lib is not None:
            in0 = (ctypes.c_uint16 * (2 * out_words))(*[int(w) & 0xFFFF for w in row0[: 2 * out_words]])
            in1 = (ctypes.c_uint16 * (2 * out_words))(*[int(w) & 0xFFFF for w in row1[: 2 * out_words]])
            p0 = (ctypes.c_uint16 * out_words)()
            p1 = (ctypes.c_uint16 * out_words)()
            p2 = (ctypes.c_uint16 * out_words)()
            self._lib.dri_math_mono_2x2_downsample_row(in0, in1, out_words, p0, p1, p2)
            return [int(p0[i]) for i in range(out_words)], [int(p1[i]) for i in range(out_words)], [int(p2[i]) for i in range(out_words)]
        res0, res1, res2 = [], [], []
        for w in range(out_words):
            o0 = o1 = o2 = 0
            for px in range(16):
                sw = (w << 1) + (px >> 3)
                sh = 14 - ((px & 7) << 1)
                a0 = (int(row0[sw]) >> sh) & 3
                a1 = (int(row1[sw]) >> sh) & 3
                cnt = (a0 & 1) + ((a0 >> 1) & 1) + (a1 & 1) + ((a1 >> 1) & 1)
                bit = 1 << (15 - px)
                if cnt & 1:
                    o0 |= bit
                if cnt & 2:
                    o1 |= bit
                if cnt & 4:
                    o2 |= bit
            res0.append(o0)
            res1.append(o1)
            res2.append(o2)
        return res0, res1, res2

    def ste_hscroll_linewid(
        self, virt_w_words: int, vis_w_words: int, planes: int, x_px: int
    ) -> dict[str, int]:
        if self._lib is not None:
            hs = ctypes.c_uint8()
            lw = ctypes.c_uint16()
            boff = int(self._lib.dri_math_ste_hscroll_linewid(
                int(virt_w_words) & 0xFFFF, int(vis_w_words) & 0xFFFF,
                int(planes) & 0xFF, int(x_px) & 0xFFFF,
                ctypes.byref(hs), ctypes.byref(lw),
            ))
            return {"byte_offset": boff, "hscroll": int(hs.value), "linewid": int(lw.value)}
        x = int(x_px) & 0xFFFF
        p = int(planes) & 0xFF
        hscroll = x & 0x0F
        extra_cols = max(0, (int(virt_w_words) & 0xFFFF) - (int(vis_w_words) & 0xFFFF))
        lw_val = extra_cols * p
        if hscroll != 0:
            lw_val = max(0, lw_val - p)
        return {"byte_offset": (x >> 4) * p * 2, "hscroll": hscroll, "linewid": lw_val & 0xFFFF}

    # ------------------------------------------------------------------
    # Group D: Atari ST BLiTTER Reference Engine & Line-A
    # ------------------------------------------------------------------
    def blitter_skew_flags(
        self,
        src_x_mod16: int,
        dst_x_mod16: int,
        src_span_words: int,
        dst_span_words: int,
        reverse_scan: bool = False,
    ) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_blitter_skew_flags(
                int(src_x_mod16) & 0x0F, int(dst_x_mod16) & 0x0F,
                int(src_span_words) & 0xFFFF, int(dst_span_words) & 0xFFFF,
                1 if reverse_scan else 0,
            ))
        sb = int(src_x_mod16) & 0x0F
        db = int(dst_x_mod16) & 0x0F
        ss = int(src_span_words) & 0xFFFF
        ds = int(dst_span_words) & 0xFFFF
        if not reverse_scan:
            fxsr = 1 if sb > db else 0
            nfsr = 1 if ss < ds + fxsr else 0
        else:
            nfsr = 1 if sb <= db else 0
            fxsr = 1 if ss > ds - nfsr else 0
        return (BLIT_FXSR if fxsr else 0) | (BLIT_NFSR if nfsr else 0)

    def blitter_span_1bpp(
        self,
        src_words: Sequence[int],
        dst_words: Sequence[int],
        sx: int,
        dx: int,
        width_px: int,
        *,
        hop: int = 2,
        op: int = 3,
        halftone_word: int = 0xFFFF,
        reverse_scan: bool = False,
    ) -> tuple[int, list[int]]:
        n_src = len(src_words)
        n_dst = len(dst_words)
        if self._lib is not None:
            s_arr = (ctypes.c_uint16 * max(1, n_src))(*[int(w) & 0xFFFF for w in src_words])
            d_arr = (ctypes.c_uint16 * max(1, n_dst))(*[int(w) & 0xFFFF for w in dst_words])
            rc = int(self._lib.dri_math_blitter_span_1bpp(
                s_arr, n_src, d_arr, n_dst,
                int(sx) & 0xFFFF, int(dx) & 0xFFFF, int(width_px) & 0xFFFF,
                int(hop) & 3, int(op) & 15, int(halftone_word) & 0xFFFF,
                1 if reverse_scan else 0,
            ))
            return rc, [int(d_arr[i]) for i in range(n_dst)]

        if width_px == 0:
            return 0, [int(w) & 0xFFFF for w in dst_words]
        need_src = (int(hop) & 3) >= 2
        s0 = sx >> 4
        s1 = (sx + width_px - 1) >> 4
        d0 = dx >> 4
        d1 = (dx + width_px - 1) >> 4
        src_span = s1 - s0 + 1
        dst_span = d1 - d0 + 1
        if d1 >= n_dst or (need_src and s1 >= n_src):
            return -1, [int(w) & 0xFFFF for w in dst_words]

        out = [int(w) & 0xFFFF for w in dst_words]
        src = [int(w) & 0xFFFF for w in src_words]
        lf = 0xFFFF >> (dx & 15)
        rt = (~(0x7FFF >> ((dx + width_px - 1) & 15))) & 0xFFFF
        if dst_span == 1:
            em1, em2, em3 = lf & rt, 0xFFFF, 0xFFFF
        elif not reverse_scan:
            em1, em2, em3 = lf, 0xFFFF, rt
        else:
            em1, em2, em3 = rt, 0xFFFF, lf

        skew_amt = ((dx & 15) - (sx & 15)) & 15
        flags = self.blitter_skew_flags(sx & 15, dx & 15, src_span, dst_span, reverse_scan)
        do_fxsr = bool(flags & BLIT_FXSR)
        do_nfsr = bool(flags & BLIT_NFSR)

        latch_hi = 0
        latch_lo = 0
        s_idx = s1 if reverse_scan else s0
        d_idx = d1 if reverse_scan else d0
        step_dir = -1 if reverse_scan else 1

        for step in range(dst_span):
            is_first = step == 0
            is_last = (step + 1) == dst_span
            if is_first and need_src and do_fxsr:
                w = src[s_idx]
                s_idx += step_dir
                if not reverse_scan:
                    latch_hi, latch_lo = latch_lo, w
                else:
                    latch_lo, latch_hi = latch_hi, w
            if need_src:
                if is_last and do_nfsr:
                    if not reverse_scan:
                        latch_hi = latch_lo
                    else:
                        latch_lo = latch_hi
                else:
                    w = src[s_idx]
                    s_idx += step_dir
                    if not reverse_scan:
                        latch_hi, latch_lo = latch_lo, w
                    else:
                        latch_lo, latch_hi = latch_hi, w
            shifted = (((latch_hi << 16) | latch_lo) >> skew_amt) & 0xFFFF
            hmode = int(hop) & 3
            if hmode == 0:
                hop_out = 0xFFFF
            elif hmode == 1:
                hop_out = int(halftone_word) & 0xFFFF
            elif hmode == 2:
                hop_out = shifted
            else:
                hop_out = shifted & (int(halftone_word) & 0xFFFF)
            mask = em1 if (dst_span == 1 or is_first) else (em3 if is_last else em2)
            dst_old = out[d_idx]
            op_out = _blt_eval_op16(int(op), hop_out, dst_old)
            out[d_idx] = ((op_out & mask) | (dst_old & (~mask & 0xFFFF))) & 0xFFFF
            d_idx += step_dir
        return dst_span, out

    def linea_ddainc(self, src_h: int, dst_h: int) -> tuple[int, bool]:
        if self._lib is not None:
            up = ctypes.c_uint8()
            val = int(self._lib.dri_math_linea_ddainc(int(src_h) & 0xFFFF, int(dst_h) & 0xFFFF, ctypes.byref(up)))
            return val, bool(up.value)
        sh = int(src_h) & 0xFFFF
        dh = int(dst_h) & 0xFFFF
        if sh == 0:
            return 0, False
        if dh < sh:
            return ((dh << 16) // sh) & 0xFFFF, False
        if dh == sh:
            return 0, True
        if dh >= 2 * sh:
            return 0xFFFF, True
        return (((dh - sh) << 16) // sh) & 0xFFFF, True

    def linea_sprite_save_bytes(self, planes: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_linea_sprite_save_bytes(int(planes) & 0xFF))
        return 10 + 64 * (int(planes) & 0xFF)

    # ------------------------------------------------------------------
    # Group E: Atari Clocks, GEMDOS FAT12/Boot/DOS Date-Time & 68000
    # ------------------------------------------------------------------
    def mfp_timer_hz_x100(self, prescaler: int, data_reg: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_mfp_timer_hz_x100(int(prescaler) & 0xFFFF, int(data_reg) & 0xFF))
        p = int(prescaler) & 0xFFFF
        if p == 0:
            return 0
        d_eff = 256 if (int(data_reg) & 0xFF) == 0 else (int(data_reg) & 0xFF)
        return 245760000 // (p * d_eff)

    def ym2149_tone_hz_x100(self, tp: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_ym2149_tone_hz_x100(int(tp) & 0xFFFF))
        t = int(tp) & 0xFFFF
        return 0 if t == 0 else (12500000 // t)

    def ym2149_env_hz_x100(self, ep: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_ym2149_env_hz_x100(int(ep) & 0xFFFF))
        e = int(ep) & 0xFFFF
        return 0 if e == 0 else (781250 // e)

    def ste_dma_rate_hz(self, rate_idx: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_ste_dma_rate_hz(int(rate_idx) & 0xFF))
        return _STE_DMA_RATES[int(rate_idx) & 3]

    def lmc1992_word(self, cmd3: int, data6: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_lmc1992_word(int(cmd3) & 0xFF, int(data6) & 0xFF))
        return 0x0400 | ((int(cmd3) & 7) << 6) | (int(data6) & 0x3F)

    def falcon_devconnect_hz(self, prescale: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_falcon_devconnect_hz(int(prescale) & 0xFF))
        base = 25175000 // 256
        div = (int(prescale) & 0xFF) + 1
        return (base + (div // 2)) // div

    def fat12_next_cluster(self, fat: bytes | bytearray, cl: int) -> int:
        raw_b = bytes(fat)
        if self._lib is not None:
            arr = (ctypes.c_uint8 * max(1, len(raw_b)))(*raw_b)
            return int(self._lib.dri_math_fat12_next_cluster(arr, len(raw_b), int(cl) & 0xFFFF))
        c = int(cl) & 0xFFFF
        off = (c * 3) >> 1
        if (off + 1) >= len(raw_b):
            return -1
        word = raw_b[off] | (raw_b[off + 1] << 8)
        return (word & 0x0FFF) if (c & 1) == 0 else ((word >> 4) & 0x0FFF)

    def boot_checksum_calc(self, sector: bytes | bytearray) -> int:
        if len(sector) != 512:
            raise ValueError("Boot sector must be exactly 512 bytes")
        if self._lib is not None:
            arr = (ctypes.c_uint8 * 512)(*sector)
            return int(self._lib.dri_math_boot_checksum_calc(arr))
        total = 0
        for i in range(0, 512, 2):
            total = (total + ((sector[i] << 8) | sector[i + 1])) & 0xFFFF
        return total

    def boot_checksum_fix(self, sector: bytes | bytearray) -> tuple[int, bytes]:
        if len(sector) != 512:
            raise ValueError("Boot sector must be exactly 512 bytes")
        if self._lib is not None:
            arr = (ctypes.c_uint8 * 512)(*sector)
            fix = int(self._lib.dri_math_boot_checksum_fix(arr))
            return fix, bytes(arr)
        buf = bytearray(sector)
        total = 0
        for i in range(0, 510, 2):
            total = (total + ((buf[i] << 8) | buf[i + 1])) & 0xFFFF
        fix = (0x1234 - total) & 0xFFFF
        buf[510] = (fix >> 8) & 0xFF
        buf[511] = fix & 0xFF
        return fix, bytes(buf)

    def dos_datetime_pack(
        self, year: int, month: int, day: int, hour: int, minute: int, second: int
    ) -> tuple[int, int, int]:
        if self._lib is not None:
            od, ot = ctypes.c_uint16(), ctypes.c_uint16()
            packed = int(self._lib.dri_math_dos_datetime_pack(
                int(year) & 0xFFFF, int(month) & 0xFF, int(day) & 0xFF,
                int(hour) & 0xFF, int(minute) & 0xFF, int(second) & 0xFF,
                ctypes.byref(od), ctypes.byref(ot),
            ))
            return packed, int(od.value), int(ot.value)
        y = max(0, min(127, int(year) - 1980))
        m = max(1, min(12, int(month)))
        d = max(1, min(31, int(day)))
        h = max(0, min(23, int(hour)))
        mi = max(0, min(59, int(minute)))
        s2 = min(29, max(0, int(second)) >> 1)
        dd = (y << 9) | (m << 5) | d
        dt = (h << 11) | (mi << 5) | s2
        return (dd << 16) | dt, dd, dt

    def dos_datetime_unpack(self, dos_date: int, dos_time: int) -> tuple[int, int, int, int, int, int]:
        if self._lib is not None:
            yr = ctypes.c_uint16()
            mo, dy, hr, mi, sc = (ctypes.c_uint8() for _ in range(5))
            self._lib.dri_math_dos_datetime_unpack(
                int(dos_date) & 0xFFFF, int(dos_time) & 0xFFFF,
                ctypes.byref(yr), ctypes.byref(mo), ctypes.byref(dy),
                ctypes.byref(hr), ctypes.byref(mi), ctypes.byref(sc),
            )
            return int(yr.value), int(mo.value), int(dy.value), int(hr.value), int(mi.value), int(sc.value)
        dd = int(dos_date) & 0xFFFF
        dt = int(dos_time) & 0xFFFF
        return (
            1980 + ((dd >> 9) & 0x7F),
            (dd >> 5) & 0x0F,
            dd & 0x1F,
            (dt >> 11) & 0x1F,
            (dt >> 5) & 0x3F,
            (dt & 0x1F) << 1,
        )

    def m68k_divu_32_16(self, n: int, d: int) -> tuple[int, int] | None:
        if self._lib is not None:
            q, r = ctypes.c_uint32(), ctypes.c_uint16()
            ok = int(self._lib.dri_math_m68k_divu_32_16(
                int(n) & 0xFFFFFFFF, int(d) & 0xFFFF, ctypes.byref(q), ctypes.byref(r)
            ))
            return (int(q.value), int(r.value)) if ok else None
        dv = int(d) & 0xFFFF
        if dv == 0:
            return None
        nv = int(n) & 0xFFFFFFFF
        n_hi = nv >> 16
        n_lo = nv & 0xFFFF
        q_hi, r_hi = divmod(n_hi, dv)
        q_lo, r_lo = divmod((r_hi << 16) | n_lo, dv)
        return ((q_hi << 16) | q_lo), r_lo

    def m68k_mulu_32x32_mod32(self, a: int, b: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_m68k_mulu_32x32_mod32(int(a) & 0xFFFFFFFF, int(b) & 0xFFFFFFFF))
        av = int(a) & 0xFFFFFFFF
        bv = int(b) & 0xFFFFFFFF
        a_lo, a_hi = av & 0xFFFF, av >> 16
        b_lo, b_hi = bv & 0xFFFF, bv >> 16
        return (a_lo * b_lo + ((a_hi * b_lo + a_lo * b_hi) << 16)) & 0xFFFFFFFF

    # ------------------------------------------------------------------
    # Group F: AES 4.0 / Tim Oren / Balma & Fitler Exact Helpers
    # ------------------------------------------------------------------
    def wind_calc(
        self, kind: int, req_work: bool | int, x: int, y: int, w: int, h: int
    ) -> tuple[int, int, int, int]:
        if self._lib is not None:
            ox, oy, ow, oh = ctypes.c_int16(), ctypes.c_int16(), ctypes.c_int16(), ctypes.c_int16()
            self._lib.dri_math_wind_calc(
                int(kind) & 0xFFFF, 1 if req_work else 0,
                int(x), int(y), int(w), int(h),
                ctypes.byref(ox), ctypes.byref(oy), ctypes.byref(ow), ctypes.byref(oh),
            )
            return int(ox.value), int(oy.value), int(ow.value), int(oh.value)
        k = int(kind) & 0xFFFF
        has_top = bool(k & (WK_NAME | WK_CLOSER | WK_FULLER | WK_MOVER | WK_HOTCLOSE | WK_SMALLER))
        has_info = bool(k & WK_INFO)
        has_right = bool(k & (WK_VSLIDE | WK_UPARROW | WK_DNARROW | WK_SIZER))
        has_bottom = bool(k & (WK_HSLIDE | WK_LFARROW | WK_RTARROW | WK_SIZER))
        left_w = 1
        top_h = (19 if has_top else 1) + (17 if has_info else 0)
        right_w = 19 if has_right else 1
        bot_h = 19 if has_bottom else 1
        if req_work:
            return (
                _clamp_i16(int(x) + left_w),
                _clamp_i16(int(y) + top_h),
                _clamp_i16(max(0, int(w) - left_w - right_w)),
                _clamp_i16(max(0, int(h) - top_h - bot_h)),
            )
        return (
            _clamp_i16(int(x) - left_w),
            _clamp_i16(int(y) - top_h),
            _clamp_i16(int(w) + left_w + right_w),
            _clamp_i16(int(h) + top_h + bot_h),
        )

    def slider_size(self, visible: int, total: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_slider_size(int(visible), int(total)))
        v, t = int(visible), int(total)
        if v < 0:
            return -1
        if t <= 0 or v >= t:
            return 1000
        if v == 0:
            return 1
        return max(1, min(1000, self.x_mul_div(v, 1000, t)))

    def slider_pos(self, offset: int, visible: int, total: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_slider_pos(int(offset), int(visible), int(total)))
        v = max(0, int(visible))
        max_off = int(total) - v
        if max_off <= 0 or int(offset) <= 0:
            return 0
        if int(offset) >= max_off:
            return 1000
        return max(0, min(1000, self.x_mul_div(int(offset), 1000, max_off)))

    def slider_offset(self, pos_1000: int, visible: int, total: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_slider_offset(int(pos_1000), int(visible), int(total)))
        v = max(0, int(visible))
        max_off = int(total) - v
        if max_off <= 0 or int(pos_1000) <= 0:
            return 0
        if int(pos_1000) >= 1000:
            return max_off
        return self.x_mul_div(int(pos_1000), max_off, 1000)

    def rsrc_obfix_coord(self, raw: int, cell_px: int, screen_w: int, is_width: bool = False) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_rsrc_obfix_coord(
                int(raw) & 0xFFFF, int(cell_px), int(screen_w), 1 if is_width else 0
            ))
        r = int(raw) & 0xFFFF
        cells = r & 0xFF
        fine = (r >> 8) & 0xFF
        if fine >= 128:
            fine -= 256
        if is_width and cells == 80 and int(screen_w) > 0:
            return _clamp_i16(int(screen_w) + fine)
        return _clamp_i16(cells * int(cell_px) + fine)

    def form_center_margin(self, ob_state: int) -> tuple[int, int, int, int]:
        if self._lib is not None:
            dx, dy, dw, dh = ctypes.c_int16(), ctypes.c_int16(), ctypes.c_int16(), ctypes.c_int16()
            self._lib.dri_math_form_center_margin(
                int(ob_state) & 0xFFFF, ctypes.byref(dx), ctypes.byref(dy), ctypes.byref(dw), ctypes.byref(dh)
            )
            return int(dx.value), int(dy.value), int(dw.value), int(dh.value)
        st = int(ob_state) & 0xFFFF
        dx = dy = dw = dh = 0
        if st & OS_OUTLINED:
            dx -= 3
            dy -= 3
            dw += 6
            dh += 6
        if st & OS_SHADOWED:
            dw += 2
            dh += 2
        return dx, dy, dw, dh

    def button_border_px(self, ob_flags: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_button_border_px(int(ob_flags) & 0xFFFF))
        fl = int(ob_flags) & 0xFFFF
        return 1 + (1 if (fl & OF_EXIT) else 0) + (1 if (fl & OF_DEFAULT) else 0)

    def form_error(self, tos_err: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_form_error(int(tos_err)))
        code = -(int(tos_err) + 31)
        return 0 if code <= 0 else _clamp_i32(code)

    def iconify_slot(
        self, slot: int, dx: int, dy: int, dw: int, dh: int
    ) -> tuple[int, int] | None:
        if self._lib is not None:
            ox, oy = ctypes.c_int16(), ctypes.c_int16()
            ok = int(self._lib.dri_math_iconify_slot(
                int(slot), int(dx), int(dy), int(dw), int(dh), ctypes.byref(ox), ctypes.byref(oy)
            ))
            return (int(ox.value), int(oy.value)) if ok else None
        s = int(slot)
        if s < 0 or int(dw) < ICON_W or int(dh) < ICON_H:
            return None
        cols = int(dw) // ICON_W
        rows = int(dh) // ICON_H
        if cols <= 0 or rows <= 0 or s >= cols * rows:
            return None
        col = s % cols
        row = s // cols
        return _clamp_i16(int(dx) + col * ICON_W), _clamp_i16(int(dy) + int(dh) - (row + 1) * ICON_H)

    # ------------------------------------------------------------------
    # SHA-384 Receipts & Snapshot
    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # Group G: Digital Research Artline 2.0 Math & Appendix A Charset LUTs
    # ------------------------------------------------------------------
    def artline_charset_to_unicode(self, charset_id: int, code: int) -> int:
        cid, c = int(charset_id), int(code)
        if self._lib is not None:
            return int(self._lib.dri_math_artline_charset_to_unicode(cid, c))
        if cid not in (0, 1, 2) or not (32 <= c <= 255):
            return 0
        from .gem_formats.artline_charsets import (
            ARTLINE_INTERNATIONAL_CODEPOINTS_32_255,
            ARTLINE_SYMBOL_CODEPOINTS_32_255,
            ARTLINE_WOMBATS_CODEPOINTS_32_255,
        )
        luts = (
            ARTLINE_INTERNATIONAL_CODEPOINTS_32_255,
            ARTLINE_SYMBOL_CODEPOINTS_32_255,
            ARTLINE_WOMBATS_CODEPOINTS_32_255,
        )
        return int(luts[cid][c - 32])

    def artline_unicode_to_code(self, charset_id: int, codepoint: int) -> int:
        cid, cp = int(charset_id), int(codepoint)
        if self._lib is not None:
            return int(self._lib.dri_math_artline_unicode_to_code(cid, cp))
        if cid not in (0, 1, 2) or cp <= 0:
            return -1
        for c in range(32, 256):
            if self.artline_charset_to_unicode(cid, c) == cp:
                return c
        if cid == 0 and cp == 0x00C2:
            return 200
        return -1

    def artline_element_points(
        self, n_t_int: int, n_t_end: int, n_j: int, n_c: int
    ) -> tuple[int, bool]:
        if self._lib is not None:
            within = ctypes.c_uint8()
            total = int(
                self._lib.dri_math_artline_element_points(
                    int(n_t_int), int(n_t_end), int(n_j), int(n_c), ctypes.byref(within)
                )
            )
            return total, bool(within.value)
        total = 3 * int(n_t_int) + 2 * int(n_t_end) + 2 * int(n_j) + int(n_c)
        return min(65535, total), (total <= 255)

    def artline_metric_width_milli_in(self, d_mm_x100: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_artline_metric_width_milli_in(int(d_mm_x100)))
        return min(65535, (int(d_mm_x100) * 100) // 254)

    def artline_halftone_grays(self, dpi: int, lpi: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_artline_halftone_grays(int(dpi), int(lpi)))
        if int(lpi) <= 0:
            return 0
        return (int(dpi) * int(dpi)) // (int(lpi) * int(lpi))

    def artline_halftone_lpi(self, dpi: int, grays: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_artline_halftone_lpi(int(dpi), int(grays)))
        if int(grays) <= 0:
            return 0
        root = math.isqrt(int(grays))
        return 0 if root <= 0 else (int(dpi) // root)

    def artline_cmyk_ucr_x10(self, c_x10: int, m_x10: int, y_x10: int) -> tuple[int, int]:
        if self._lib is not None:
            om, oy = ctypes.c_int32(), ctypes.c_int32()
            self._lib.dri_math_artline_cmyk_ucr_x10(
                int(c_x10), int(m_x10), int(y_x10), ctypes.byref(om), ctypes.byref(oy)
            )
            return int(om.value), int(oy.value)
        c = max(0, min(1000, int(c_x10)))
        m = max(0, min(1000, int(m_x10)))
        y = max(0, min(1000, int(y_x10)))
        return max(0, m - (c * 3) // 10), max(0, y - (m // 2))

    def artline_cmyk_to_cmy_x10(
        self, c_x10: int, m_x10: int, y_x10: int, k_x10: int
    ) -> tuple[int, int, int]:
        if self._lib is not None:
            oc, om, oy = ctypes.c_int32(), ctypes.c_int32(), ctypes.c_int32()
            self._lib.dri_math_artline_cmyk_to_cmy_x10(
                int(c_x10), int(m_x10), int(y_x10), int(k_x10),
                ctypes.byref(oc), ctypes.byref(om), ctypes.byref(oy),
            )
            return int(oc.value), int(om.value), int(oy.value)
        k = max(0, min(1000, int(k_x10)))
        return (
            max(0, min(1000, int(c_x10) + k)),
            max(0, min(1000, int(m_x10) + k)),
            max(0, min(1000, int(y_x10) + k)),
        )

    def artline_auto_leading_pt(self, pt_size: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_artline_auto_leading_pt(int(pt_size)))
        pt = int(pt_size)
        if pt <= 7:
            return pt + 1
        if pt <= 11:
            return pt + 2
        return (pt * 12 + 5) // 10

    def artline_cnf_margin_dev_units(self, milli_in: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_artline_cnf_margin_dev_units(int(milli_in)))
        return (int(milli_in) * 300 + 500) // 1000

    def artline_font_weight_mask(self, bold: bool, italic: bool) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_artline_font_weight_mask(int(bool(bold)), int(bool(italic))))
        return (1 if bold else 0) | (4 if italic else 0)

    def artline_fallback_font_id(self, k: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_math_artline_fallback_font_id(int(k)))
        kk = int(k)
        return 0 if kk > 123 or kk < 0 else (255 - kk)

    def artline_endcap_len_milli_in(
        self, len_milli_in: int, width_milli_in: int, n_ext: int
    ) -> int:
        if self._lib is not None:
            return int(
                self._lib.dri_math_artline_endcap_len_milli_in(
                    int(len_milli_in), int(width_milli_in), int(n_ext)
                )
            )
        caps = min(2, max(0, int(n_ext)))
        return int(len_milli_in) + (caps * int(width_milli_in)) // 2

    def build_receipt(self, formula: str, inputs: Mapping[str, Any], outputs: Any) -> dict[str, Any]:
        body = {
            "contract": GEM_MATH_BOOKS_CONTRACT,
            "axiom": CONSTITUTIONAL_AXIOM,
            "backend": self.backend_name,
            "abi_version": self.abi_version(),
            "constitutional_mask": self.constitutional_mask(),
            "formula": str(formula),
            "inputs": dict(inputs),
            "outputs": outputs,
            **GEM_MATH_BOOKS_CONSTITUTIONAL,
        }
        body["sha384"] = _canonical_sha384(body)
        return body

    def snapshot(self) -> dict[str, Any]:
        so_sha384 = (
            hashlib.sha384(self.so_path.read_bytes()).hexdigest()
            if self.so_path.is_file()
            else None
        )
        info = {
            "contract": GEM_MATH_BOOKS_CONTRACT,
            "axiom": CONSTITUTIONAL_AXIOM,
            "native_active": self.native_active,
            "backend": self.backend_name,
            "so_path": str(self.so_path),
            "so_sha384": so_sha384,
            "abi_version": self.abi_version(),
            "constitutional_mask": self.constitutional_mask(),
            "vdi_line_style_masks": list(VDI_LINE_STYLE_MASKS),
            **GEM_MATH_BOOKS_CONSTITUTIONAL,
        }
        info["sha384"] = _canonical_sha384(info)
        return info


_DEFAULT_ENGINE: GemMathBooksEngine | None = None


def get_default_engine() -> GemMathBooksEngine:
    global _DEFAULT_ENGINE
    if _DEFAULT_ENGINE is None:
        _DEFAULT_ENGINE = GemMathBooksEngine()
    return _DEFAULT_ENGINE
