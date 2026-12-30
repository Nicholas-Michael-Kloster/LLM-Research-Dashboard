"""Unified Digital Research GEM VDI (Virtual Device Interface) Engine & Python Bridge.

Wraps the freestanding zero-libc C99 kernel (`native/c99/libgem_vdi.so`, `nm -u == 0`)
exposing:
  1. Complete canonical Digital Research VDI dispatcher (`vdi(&vdipb)`) + direct bindings
     across all standard opcodes (1..39, 100..132), all 11 GDPs, VDI 5 cubic Beziers,
     16-op `vro_cpyfm`, `vrt_cpyfm`, `vr_trnfm`, `v_contourfill`, and GDOS `.FNT`/`.VGA`
     bitmap fonts (both PC LE and Atari ST BE headers).
  2. Four built-in pluggable drivers inside freestanding C99:
       - Device  1 (ARGB32 Screen Framebuffer)
       - Device 21 (1-bit Monochrome / Printer Raster)
       - Device 31 (Binary 0xFFFF v400 .GEM Metafile + Replay Player)
       - Device 41 (Lossless SVG 1.1 Vector Stream with clipPath, patterns & Appendix-F arcs)
  3. Serializable, replayable `VdiCommandList` with multi-level Undo/Redo, step-by-step
     opcode debugging (`max_step`), presets, and bit-exact cross-backend parity verification.

Constitutional invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import ctypes
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import subprocess
from typing import Any, Mapping, Sequence

import cairo

GEM_VDI_CONTRACT = "nuclide-gem-vdi/v3.1"
GEM_VDI_CONSTITUTIONAL: dict[str, bool] = {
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
DEFAULT_GEM_VDI_SO = C99_DIR / "libgem_vdi.so"

# Device IDs (Digital Research ASSIGN.SYS convention)
VDI_DEV_SCREEN_ARGB32 = 1
VDI_DEV_PRINTER_MONO1 = 21
VDI_DEV_METAFILE_GEM = 31
VDI_DEV_SVG_VECTOR = 41
VDI_DEV_MEMORY_OFFSCREEN = 61
VDI_DEV_IMG_RASTER = 91

# Escape & v_write_meta sub-opcodes
VDI_ESC_CHCELLS = 1
VDI_ESC_EXIT_CUR = 2
VDI_ESC_ENTER_CUR = 3
VDI_ESC_CURUP = 4
VDI_ESC_CURDOWN = 5
VDI_ESC_CURRIGHT = 6
VDI_ESC_CURLEFT = 7
VDI_ESC_CURHOME = 8
VDI_ESC_EEOS = 9
VDI_ESC_EEOL = 10
VDI_ESC_CURADDRESS = 11
VDI_ESC_CURTEXT = 12
VDI_ESC_RVON = 13
VDI_ESC_RVOFF = 14
VDI_ESC_Q_CURADDRESS = 15
VDI_ESC_Q_TABSTATUS = 16
VDI_ESC_HARDCOPY = 17
VDI_ESC_DSPCUR = 18
VDI_ESC_RMCUR = 19
VDI_ESC_OUTPUT_WINDOW = 21
VDI_ESC_CLEAR_DISP_LIST = 22
VDI_ESC_BIT_IMAGE = 23
VDI_ESC_VQ_SCAN = 24
VDI_ESC_ORIENT = 27
VDI_ESC_COPIES = 28
VDI_ESC_TRAY = 29
VDI_ESC_PS_HALFTONE = 32
VDI_ESC_META_EXTENTS = 98
VDI_ESC_WRITE_META = 99
VDI_ESC_VM_FILENAME = 100
VDI_ESC_VS_BKCOLOR = 102
VDI_ESC_SETRGBI = 0x4844
VDI_ESC_TOPBOT = 0x4845

VDI_WM_PAGESIZE = 0
VDI_WM_COORDS = 1
VDI_WM_GROUP = 10
VDI_WM_BEZ_QUAL = 32
VDI_WM_NO_LINE = 49
VDI_WM_SHADOW_ON = 50
VDI_WM_SHADOW_OFF = 51
VDI_WM_COMPOUND_START = 80
VDI_WM_COMPOUND_END = 81

_GEM_VDI_HOOK_CFUNC = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_int16, ctypes.c_int16)

# Coordinate modes
VDI_COORD_NDC = 0
VDI_COORD_RC = 2

# FSMGDOS / NVDI / Operational Metacognition fixed-point constants
GEM_VDI_FSM_Q14_SCALE = 16384
GEM_VDI_FSM_Q14_HALF = 8192
GEM_VDI_METACOG_Q15_SCALE = 32768
GEM_VDI_DEFAULT_BEZ_PARAGRAPHS = 512

# Writing modes
VDI_MD_REPLACE = 1
VDI_MD_TRANS = 2
VDI_MD_XOR = 3
VDI_MD_ERASE = 4

# Fill interiors
VDI_FIS_HOLLOW = 0
VDI_FIS_SOLID = 1
VDI_FIS_PATTERN = 2
VDI_FIS_HATCH = 3
VDI_FIS_USER = 4

# Line ends
VDI_LE_SQUARED = 0
VDI_LE_ARROWED = 1
VDI_LE_ROUNDED = 2

# Text effects
VDI_TF_THICKENED = 0x0001
VDI_TF_LIGHT = 0x0002
VDI_TF_SKEWED = 0x0004
VDI_TF_UNDERLINED = 0x0008
VDI_TF_OUTLINED = 0x0010

# Text alignment
VDI_TA_LEFT = 0
VDI_TA_CENTER = 1
VDI_TA_RIGHT = 2
VDI_TA_BASE = 0
VDI_TA_HALF = 1
VDI_TA_ASCENT = 2
VDI_TA_BOTTOM = 3
VDI_TA_DESCENT = 4
VDI_TA_TOP = 5

# Canonical 16-color GEM VDI hex palette (matching k_gem_vdi_default_rgb1000)
GEM_VDI_PALETTE_HEX: tuple[str, ...] = (
    "#ffffff", "#000000", "#ff0000", "#00ff00",
    "#0000ff", "#00ffff", "#ffff00", "#ff00ff",
    "#adaaad", "#525552", "#ad0000", "#00aa00",
    "#0000ad", "#00aaad", "#adaa00", "#ad00ad",
)

GEM_VDI_PALETTE_NAMES: tuple[str, ...] = (
    "White", "Black", "Red", "Green",
    "Blue", "Cyan", "Yellow", "Magenta",
    "Light Grey", "Dark Grey", "Dark Red", "Dark Green",
    "Dark Blue", "Dark Cyan", "Dark Yellow", "Dark Magenta",
)

WRITING_MODE_NAMES: dict[int, str] = {
    VDI_MD_REPLACE: "REPLACE",
    VDI_MD_TRANS: "TRANS",
    VDI_MD_XOR: "XOR",
    VDI_MD_ERASE: "ERASE",
}

FILL_INTERIOR_NAMES: dict[int, str] = {
    VDI_FIS_HOLLOW: "HOLLOW",
    VDI_FIS_SOLID: "SOLID",
    VDI_FIS_PATTERN: "PATTERN",
    VDI_FIS_HATCH: "HATCH",
    VDI_FIS_USER: "USER",
}

DEFAULT_GDOS_FONT_DIRS: tuple[Path, ...] = (
    Path("/media/cowboy/research/GEM/analysis/artline-ablation-re/extracted/artline_2.0/disk3"),
    Path("/media/cowboy/research/GEM/Gem/Fonts"),
)


class _GemVdiPb(ctypes.Structure):
    _fields_ = [
        ("contrl", ctypes.POINTER(ctypes.c_int16)),
        ("intin", ctypes.POINTER(ctypes.c_int16)),
        ("ptsin", ctypes.POINTER(ctypes.c_int16)),
        ("intout", ctypes.POINTER(ctypes.c_int16)),
        ("ptsout", ctypes.POINTER(ctypes.c_int16)),
        ("ptr1", ctypes.c_void_p),
        ("ptr2", ctypes.c_void_p),
    ]


class _GemVdiMfdb(ctypes.Structure):
    _fields_ = [
        ("fd_addr", ctypes.c_void_p),
        ("fd_w", ctypes.c_uint16),
        ("fd_h", ctypes.c_uint16),
        ("fd_wdwidth", ctypes.c_uint16),
        ("fd_stand", ctypes.c_uint16),
        ("fd_nplanes", ctypes.c_uint16),
        ("fd_r1", ctypes.c_uint16),
        ("fd_r2", ctypes.c_uint16),
        ("fd_r3", ctypes.c_uint16),
    ]


class GemVdiFsmInt(ctypes.Structure):
    _fields_ = [
        ("value", ctypes.c_int16),
        ("remainder", ctypes.c_int16),
    ]


class GemVdiFsmCursor(ctypes.Structure):
    _fields_ = [
        ("x_q14", ctypes.c_int64),
        ("y_q14", ctypes.c_int64),
    ]


class GemVdiVec2d(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_double),
        ("y", ctypes.c_double),
    ]


class GemVdiCubicBezier(ctypes.Structure):
    _fields_ = [
        ("p0", GemVdiVec2d),
        ("c1", GemVdiVec2d),
        ("c2", GemVdiVec2d),
        ("p3", GemVdiVec2d),
        ("sharpness", ctypes.c_double),
        ("ratio_f", ctypes.c_double),
    ]


class GemVdiNvdiCacheCfg(ctypes.Structure):
    _fields_ = [
        ("attribut_bytes", ctypes.c_uint32),
        ("bitmap_bytes", ctypes.c_uint32),
        ("file_bytes", ctypes.c_uint32),
        ("kerning_bytes", ctypes.c_uint32),
        ("width_bytes", ctypes.c_uint32),
    ]


class GemVdiMetacogQResult(ctypes.Structure):
    _fields_ = [
        ("scale", ctypes.c_uint32),
        ("n", ctypes.c_uint32),
        ("a_lo", ctypes.c_uint32),
        ("a_hi", ctypes.c_uint32),
        ("edge_band_count", ctypes.c_uint32),
        ("k_id_sum_q", ctypes.c_uint64),
        ("k_band_sum_q", ctypes.c_uint64),
        ("m2_q", ctypes.c_uint64),
        ("m2_per_term_q", ctypes.c_uint64),
        ("m2_exact_num", ctypes.c_uint64),
        ("m4_scaled_q", ctypes.c_uint64),
        ("markov_strict_ok", ctypes.c_bool),
    ]


class GemVdiStencilAliasingAudit(ctypes.Structure):
    _fields_ = [
        ("n_pixels", ctypes.c_uint32),
        ("a_half", ctypes.c_uint32),
        ("a_eps", ctypes.c_uint32),
        ("a_one_minus_eps", ctypes.c_uint32),
        ("edge_band_pixels", ctypes.c_uint32),
        ("k_id_q14", ctypes.c_uint64),
        ("abs_area_err_q14", ctypes.c_uint64),
        ("bound_rhs_q14", ctypes.c_uint64),
        ("theorem6_holds", ctypes.c_bool),
    ]


def ensure_libgem_vdi(so_path: Path | None = None) -> Path:
    """Return path to compiled libgem_vdi.so, compiling on demand if absent."""
    target = Path(so_path) if so_path is not None else DEFAULT_GEM_VDI_SO
    if target.is_file():
        return target
    src_c = C99_DIR / "gem_vdi.c"
    if not src_c.is_file():
        raise FileNotFoundError(f"Missing freestanding C99 source: {src_c}")
    subprocess.run(
        [
            "gcc", "-std=c99", "-O3", "-fPIC", "-shared",
            "-ffreestanding", "-nostdlib", "-fno-stack-protector",
            "-fno-tree-loop-distribute-patterns", "-fno-semantic-interposition",
            "-Wl,-Bsymbolic-functions", "-Wall", "-Wextra", "-Werror",
            str(src_c), "-o", str(target),
        ],
        check=True,
        cwd=str(C99_DIR),
    )
    return target


def _bind_lib(lib: ctypes.CDLL) -> None:
    p_void = ctypes.c_void_p
    c_i16 = ctypes.c_int16
    c_u16 = ctypes.c_uint16
    c_i32 = ctypes.c_int32
    c_u32 = ctypes.c_uint32
    c_u64 = ctypes.c_uint64
    c_sz = ctypes.c_size_t
    p_i16 = ctypes.POINTER(c_i16)
    p_u8 = ctypes.POINTER(ctypes.c_uint8)
    p_u16 = ctypes.POINTER(c_u16)
    p_u32 = ctypes.POINTER(c_u32)
    p_u64 = ctypes.POINTER(c_u64)
    p_sz = ctypes.POINTER(c_sz)

    lib.gem_vdi_ctx_size.argtypes = []
    lib.gem_vdi_ctx_size.restype = c_sz
    lib.gem_vdi_constitutional_mask.argtypes = []
    lib.gem_vdi_constitutional_mask.restype = c_u32
    lib.gem_vdi_ctx_init.argtypes = [p_void]
    lib.gem_vdi_ctx_init.restype = c_i32

    lib.gem_vdi_attach_framebuffer.argtypes = [p_void, c_i16, p_void, c_u16, c_u16, c_u16]
    lib.gem_vdi_attach_framebuffer.restype = c_i32
    lib.gem_vdi_attach_stream.argtypes = [p_void, c_i16, p_u8, c_sz, p_void, p_void, c_u16, c_u16]
    lib.gem_vdi_attach_stream.restype = c_i32
    lib.gem_vdi_load_gdos_font.argtypes = [p_void, p_u8, c_sz, p_u16]
    lib.gem_vdi_load_gdos_font.restype = c_i32

    lib.gem_vdi_dispatch.argtypes = [p_void, ctypes.POINTER(_GemVdiPb)]
    lib.gem_vdi_dispatch.restype = c_i32
    lib.gem_vdi_replay_metafile.argtypes = [p_void, c_i16, p_u8, c_sz, p_u32]
    lib.gem_vdi_replay_metafile.restype = c_i32
    lib.gem_vdi_get_stream_len.argtypes = [p_void, c_i16, p_sz]
    lib.gem_vdi_get_stream_len.restype = c_i32
    lib.gem_vdi_get_stats.argtypes = [p_void, c_i16, p_u64, p_u64, p_u64, p_u64]
    lib.gem_vdi_get_stats.restype = c_i32
    lib.gem_vdi_set_input_state.argtypes = [p_void, c_i16, c_i16, c_i16, c_i16, c_i16]
    lib.gem_vdi_set_input_state.restype = c_i32

    lib.gem_v_opnwk.argtypes = [p_void, p_i16, p_i16, p_i16]
    lib.gem_v_opnwk.restype = c_i16
    lib.gem_v_clswk.argtypes = [p_void, c_i16]
    lib.gem_v_clswk.restype = None
    lib.gem_v_opnvwk.argtypes = [p_void, p_i16, p_i16, p_i16]
    lib.gem_v_opnvwk.restype = c_i16
    lib.gem_v_clsvwk.argtypes = [p_void, c_i16]
    lib.gem_v_clsvwk.restype = None
    lib.gem_v_clrwk.argtypes = [p_void, c_i16]
    lib.gem_v_clrwk.restype = None
    lib.gem_v_updwk.argtypes = [p_void, c_i16]
    lib.gem_v_updwk.restype = None
    lib.gem_vq_extnd.argtypes = [p_void, c_i16, c_i16, p_i16]
    lib.gem_vq_extnd.restype = None

    lib.gem_v_pline.argtypes = [p_void, c_i16, c_i16, p_i16]
    lib.gem_v_pline.restype = None
    lib.gem_v_pmarker.argtypes = [p_void, c_i16, c_i16, p_i16]
    lib.gem_v_pmarker.restype = None
    lib.gem_v_gtext.argtypes = [p_void, c_i16, c_i16, c_i16, ctypes.c_char_p]
    lib.gem_v_gtext.restype = None
    lib.gem_v_fillarea.argtypes = [p_void, c_i16, c_i16, p_i16]
    lib.gem_v_fillarea.restype = None
    lib.gem_vr_recfl.argtypes = [p_void, c_i16, p_i16]
    lib.gem_vr_recfl.restype = None
    lib.gem_v_bar.argtypes = [p_void, c_i16, p_i16]
    lib.gem_v_bar.restype = None
    lib.gem_v_arc.argtypes = [p_void, c_i16, c_i16, c_i16, c_i16, c_i16, c_i16]
    lib.gem_v_arc.restype = None
    lib.gem_v_pieslice.argtypes = [p_void, c_i16, c_i16, c_i16, c_i16, c_i16, c_i16]
    lib.gem_v_pieslice.restype = None
    lib.gem_v_circle.argtypes = [p_void, c_i16, c_i16, c_i16, c_i16]
    lib.gem_v_circle.restype = None
    lib.gem_v_ellipse.argtypes = [p_void, c_i16, c_i16, c_i16, c_i16, c_i16]
    lib.gem_v_ellipse.restype = None
    lib.gem_v_ellarc.argtypes = [p_void, c_i16, c_i16, c_i16, c_i16, c_i16, c_i16, c_i16]
    lib.gem_v_ellarc.restype = None
    lib.gem_v_ellpie.argtypes = [p_void, c_i16, c_i16, c_i16, c_i16, c_i16, c_i16, c_i16]
    lib.gem_v_ellpie.restype = None
    lib.gem_v_rbox.argtypes = [p_void, c_i16, p_i16]
    lib.gem_v_rbox.restype = None
    lib.gem_v_rfbox.argtypes = [p_void, c_i16, p_i16]
    lib.gem_v_rfbox.restype = None
    lib.gem_v_justified.argtypes = [p_void, c_i16, c_i16, c_i16, ctypes.c_char_p, c_i16, c_i16, c_i16]
    lib.gem_v_justified.restype = None
    lib.gem_v_contourfill.argtypes = [p_void, c_i16, c_i16, c_i16, c_i16]
    lib.gem_v_contourfill.restype = None
    lib.gem_v_bez.argtypes = [p_void, c_i16, c_i16, p_i16, p_u8, p_i16, p_i16, p_i16]
    lib.gem_v_bez.restype = None
    lib.gem_v_bez_fill.argtypes = [p_void, c_i16, c_i16, p_i16, p_u8, p_i16, p_i16, p_i16]
    lib.gem_v_bez_fill.restype = None
    lib.gem_v_bez_on.argtypes = [p_void, c_i16]
    lib.gem_v_bez_on.restype = c_i16
    lib.gem_v_bez_off.argtypes = [p_void, c_i16]
    lib.gem_v_bez_off.restype = None

    lib.gem_vs_clip.argtypes = [p_void, c_i16, c_i16, p_i16]
    lib.gem_vs_clip.restype = None
    lib.gem_vswr_mode.argtypes = [p_void, c_i16, c_i16]
    lib.gem_vswr_mode.restype = c_i16
    lib.gem_vs_color.argtypes = [p_void, c_i16, c_i16, p_i16]
    lib.gem_vs_color.restype = None
    lib.gem_vq_color.argtypes = [p_void, c_i16, c_i16, c_i16, p_i16]
    lib.gem_vq_color.restype = c_i16
    lib.gem_vsl_type.argtypes = [p_void, c_i16, c_i16]
    lib.gem_vsl_type.restype = c_i16
    lib.gem_vsl_udsty.argtypes = [p_void, c_i16, c_u16]
    lib.gem_vsl_udsty.restype = None
    lib.gem_vsl_width.argtypes = [p_void, c_i16, c_i16]
    lib.gem_vsl_width.restype = c_i16
    lib.gem_vsl_color.argtypes = [p_void, c_i16, c_i16]
    lib.gem_vsl_color.restype = c_i16
    lib.gem_vsl_ends.argtypes = [p_void, c_i16, c_i16, c_i16]
    lib.gem_vsl_ends.restype = None
    lib.gem_vsm_type.argtypes = [p_void, c_i16, c_i16]
    lib.gem_vsm_type.restype = c_i16
    lib.gem_vsm_height.argtypes = [p_void, c_i16, c_i16]
    lib.gem_vsm_height.restype = c_i16
    lib.gem_vsm_color.argtypes = [p_void, c_i16, c_i16]
    lib.gem_vsm_color.restype = c_i16
    lib.gem_vsf_interior.argtypes = [p_void, c_i16, c_i16]
    lib.gem_vsf_interior.restype = c_i16
    lib.gem_vsf_style.argtypes = [p_void, c_i16, c_i16]
    lib.gem_vsf_style.restype = c_i16
    lib.gem_vsf_color.argtypes = [p_void, c_i16, c_i16]
    lib.gem_vsf_color.restype = c_i16
    lib.gem_vsf_perimeter.argtypes = [p_void, c_i16, c_i16]
    lib.gem_vsf_perimeter.restype = c_i16
    lib.gem_vsf_udpat.argtypes = [p_void, c_i16, p_u16]
    lib.gem_vsf_udpat.restype = None
    lib.gem_vst_font.argtypes = [p_void, c_i16, c_i16]
    lib.gem_vst_font.restype = c_i16
    lib.gem_vst_color.argtypes = [p_void, c_i16, c_i16]
    lib.gem_vst_color.restype = c_i16
    lib.gem_vst_height.argtypes = [p_void, c_i16, c_i16, p_i16, p_i16, p_i16, p_i16]
    lib.gem_vst_height.restype = None
    lib.gem_vst_point.argtypes = [p_void, c_i16, c_i16, p_i16, p_i16, p_i16, p_i16]
    lib.gem_vst_point.restype = c_i16
    lib.gem_vst_rotation.argtypes = [p_void, c_i16, c_i16]
    lib.gem_vst_rotation.restype = c_i16
    lib.gem_vst_effects.argtypes = [p_void, c_i16, c_u16]
    lib.gem_vst_effects.restype = c_u16
    lib.gem_vst_alignment.argtypes = [p_void, c_i16, c_i16, c_i16, p_i16, p_i16]
    lib.gem_vst_alignment.restype = None

    lib.gem_vql_attributes.argtypes = [p_void, c_i16, p_i16]
    lib.gem_vql_attributes.restype = None
    lib.gem_vqm_attributes.argtypes = [p_void, c_i16, p_i16]
    lib.gem_vqm_attributes.restype = None
    lib.gem_vqf_attributes.argtypes = [p_void, c_i16, p_i16]
    lib.gem_vqf_attributes.restype = None
    lib.gem_vqt_attributes.argtypes = [p_void, c_i16, p_i16]
    lib.gem_vqt_attributes.restype = None
    lib.gem_vqt_extent.argtypes = [p_void, c_i16, ctypes.c_char_p, p_i16]
    lib.gem_vqt_extent.restype = None
    lib.gem_vqt_width.argtypes = [p_void, c_i16, ctypes.c_uint8, p_i16, p_i16, p_i16]
    lib.gem_vqt_width.restype = c_i16
    lib.gem_vqt_name.argtypes = [p_void, c_i16, c_i16, ctypes.c_char_p]
    lib.gem_vqt_name.restype = c_i16
    lib.gem_vqt_fontinfo.argtypes = [p_void, c_i16, p_i16, p_i16, p_i16, p_i16, p_i16]
    lib.gem_vqt_fontinfo.restype = c_i16
    lib.gem_v_get_pixel.argtypes = [p_void, c_i16, c_i16, c_i16, p_i16, p_i16]
    lib.gem_v_get_pixel.restype = c_i16
    lib.gem_vro_cpyfm.argtypes = [
        p_void, c_i16, c_i16, p_i16, ctypes.POINTER(_GemVdiMfdb), ctypes.POINTER(_GemVdiMfdb)
    ]
    lib.gem_vro_cpyfm.restype = None

    # Extended VDI 3.1 / GSX / Vector Hooks / FSM-GDOS / NVDI bindings
    lib.gem_vdi_set_gks_input.argtypes = [p_void, c_i16, c_i16, c_i16, c_i16, c_i16, ctypes.c_char_p, c_i16]
    lib.gem_vdi_set_gks_input.restype = c_i32
    lib.gem_vdi_fire_timer_tick.argtypes = [p_void, c_i16, c_i16]
    lib.gem_vdi_fire_timer_tick.restype = c_i32
    lib.gem_v_cellarray.argtypes = [p_void, c_i16, p_i16, c_i16, c_i16, c_i16, c_i16, p_i16]
    lib.gem_v_cellarray.restype = None
    lib.gem_vq_cellarray.argtypes = [p_void, c_i16, p_i16, c_i16, c_i16, p_i16, p_i16, p_i16, p_i16]
    lib.gem_vq_cellarray.restype = None
    lib.gem_vsin_mode.argtypes = [p_void, c_i16, c_i16, c_i16]
    lib.gem_vsin_mode.restype = c_i16
    lib.gem_vqin_mode.argtypes = [p_void, c_i16, c_i16]
    lib.gem_vqin_mode.restype = c_i16
    lib.gem_vqt_justified.argtypes = [p_void, c_i16, c_i16, c_i16, ctypes.c_char_p, c_i16, c_i16, c_i16, p_i16, c_i16]
    lib.gem_vqt_justified.restype = c_i16
    lib.gem_vex_timv.argtypes = [p_void, c_i16, p_void, p_void, ctypes.POINTER(p_void), ctypes.POINTER(p_void), p_i16]
    lib.gem_vex_timv.restype = c_i16
    lib.gem_vex_butv.argtypes = [p_void, c_i16, p_void, p_void, ctypes.POINTER(p_void), ctypes.POINTER(p_void)]
    lib.gem_vex_butv.restype = None
    lib.gem_vex_motv.argtypes = [p_void, c_i16, p_void, p_void, ctypes.POINTER(p_void), ctypes.POINTER(p_void)]
    lib.gem_vex_motv.restype = None
    lib.gem_vex_curv.argtypes = [p_void, c_i16, p_void, p_void, ctypes.POINTER(p_void), ctypes.POINTER(p_void)]
    lib.gem_vex_curv.restype = None
    lib.gem_v_bez_qual.argtypes = [p_void, c_i16, c_i16]
    lib.gem_v_bez_qual.restype = c_i16
    lib.gem_v_set_app_buff.argtypes = [p_void, c_i16, ctypes.POINTER(c_i32), c_u16]
    lib.gem_v_set_app_buff.restype = c_i16
    lib.gem_v_etext.argtypes = [p_void, c_i16, c_i16, c_i16, ctypes.c_char_p, p_i16]
    lib.gem_v_etext.restype = None
    lib.gem_vs_grayoverride.argtypes = [p_void, c_i16, c_i16]
    lib.gem_vs_grayoverride.restype = c_i16
    lib.gem_v_pat_rotate.argtypes = [p_void, c_i16, c_i16]
    lib.gem_v_pat_rotate.restype = c_i16
    lib.gem_vsf_xperimeter.argtypes = [p_void, c_i16, c_i16, c_i16]
    lib.gem_vsf_xperimeter.restype = c_i16
    lib.gem_vst_ex_load_fonts.argtypes = [p_void, c_i16, c_i16, c_i16, c_i16, p_i16]
    lib.gem_vst_ex_load_fonts.restype = c_i16
    lib.gem_vq_scan.argtypes = [p_void, c_i16, p_i16, p_i16, p_i16, p_i16, p_i16]
    lib.gem_vq_scan.restype = None
    lib.gem_vqt_f_extent.argtypes = [p_void, c_i16, ctypes.c_char_p, p_i16]
    lib.gem_vqt_f_extent.restype = None
    lib.gem_v_ftext.argtypes = [p_void, c_i16, c_i16, c_i16, ctypes.c_char_p]
    lib.gem_v_ftext.restype = None
    lib.gem_v_killoutline.argtypes = [p_void, c_i16]
    lib.gem_v_killoutline.restype = None
    lib.gem_v_getoutline.argtypes = [p_void, c_i16, ctypes.c_uint8, p_i16, p_u8, c_i16]
    lib.gem_v_getoutline.restype = c_i16
    lib.gem_vst_error.argtypes = [p_void, c_i16, c_i16, p_i16]
    lib.gem_vst_error.restype = c_i16
    lib.gem_vst_arbpt.argtypes = [p_void, c_i16, c_i16, p_i16, p_i16, p_i16, p_i16]
    lib.gem_vst_arbpt.restype = c_i16
    lib.gem_vqt_advance.argtypes = [p_void, c_i16, ctypes.c_uint8, p_i16, p_i16, p_i16, p_i16]
    lib.gem_vqt_advance.restype = None
    lib.gem_vqt_devinfo.argtypes = [p_void, c_i16, c_i16, p_i16, ctypes.c_char_p]
    lib.gem_vqt_devinfo.restype = c_i16
    lib.gem_v_savecache.argtypes = [p_void, c_i16, p_u8, c_i16, p_i16]
    lib.gem_v_savecache.restype = c_i16
    lib.gem_v_loadcache.argtypes = [p_void, c_i16, p_u8, c_i16, c_i16]
    lib.gem_v_loadcache.restype = c_i16
    lib.gem_v_flushcache.argtypes = [p_void, c_i16]
    lib.gem_v_flushcache.restype = c_i16
    lib.gem_vst_setsize.argtypes = [p_void, c_i16, c_i16, p_i16, p_i16, p_i16, p_i16]
    lib.gem_vst_setsize.restype = c_i16
    lib.gem_vst_skew.argtypes = [p_void, c_i16, c_i16]
    lib.gem_vst_skew.restype = c_i16
    lib.gem_vqt_cachesize.argtypes = [p_void, c_i16, c_i16]
    lib.gem_vqt_cachesize.restype = c_i32

    # Freestanding zero-FPU FSMGDOS / NVDI / Operational Metacognition kernels
    c_u8 = ctypes.c_uint8
    c_i64 = ctypes.c_int64
    c_f64 = ctypes.c_double
    c_b = ctypes.c_bool

    lib.gem_vdi_fsm_floor_div_i64.argtypes = [c_i64, c_i64]
    lib.gem_vdi_fsm_floor_div_i64.restype = c_i64
    lib.gem_vdi_fsm_q14_from_parts.argtypes = [GemVdiFsmInt]
    lib.gem_vdi_fsm_q14_from_parts.restype = c_i64
    lib.gem_vdi_fsm_q14_to_parts.argtypes = [c_i64]
    lib.gem_vdi_fsm_q14_to_parts.restype = GemVdiFsmInt
    lib.gem_vdi_fsm_q14_round_half_up.argtypes = [c_i64]
    lib.gem_vdi_fsm_q14_round_half_up.restype = c_i64
    lib.gem_vdi_fsm_cursor_init.argtypes = [ctypes.POINTER(GemVdiFsmCursor), c_i32, c_i32]
    lib.gem_vdi_fsm_cursor_init.restype = None
    lib.gem_vdi_fsm_cursor_advance.argtypes = [
        ctypes.POINTER(GemVdiFsmCursor), c_i16, c_i16, c_i16, c_i16
    ]
    lib.gem_vdi_fsm_cursor_advance.restype = None
    lib.gem_vdi_fsm_cursor_x_px.argtypes = [ctypes.POINTER(GemVdiFsmCursor)]
    lib.gem_vdi_fsm_cursor_x_px.restype = c_i32
    lib.gem_vdi_fsm_cursor_y_px.argtypes = [ctypes.POINTER(GemVdiFsmCursor)]
    lib.gem_vdi_fsm_cursor_y_px.restype = c_i32

    lib.gem_vdi_fsm_conic_to_cubic.argtypes = [
        GemVdiVec2d, GemVdiVec2d, GemVdiVec2d, c_f64, ctypes.POINTER(GemVdiCubicBezier)
    ]
    lib.gem_vdi_fsm_conic_to_cubic.restype = c_b
    lib.gem_vdi_fsm_bez_segment_count.argtypes = [c_u8]
    lib.gem_vdi_fsm_bez_segment_count.restype = c_u32
    lib.gem_vdi_fsm_bez_flag_words.argtypes = [c_u32]
    lib.gem_vdi_fsm_bez_flag_words.restype = c_u32
    lib.gem_vdi_fsm_app_buff_bytes.argtypes = [c_u32]
    lib.gem_vdi_fsm_app_buff_bytes.restype = c_u64
    lib.gem_vdi_fsm_vsl_width_snap.argtypes = [c_i32]
    lib.gem_vdi_fsm_vsl_width_snap.restype = c_i32
    lib.gem_vdi_fsm_bez_flatten_cubic.argtypes = [
        ctypes.POINTER(GemVdiCubicBezier), c_u8, ctypes.POINTER(GemVdiVec2d), c_sz
    ]
    lib.gem_vdi_fsm_bez_flatten_cubic.restype = c_sz
    lib.gem_vdi_fsm_bez_fits_buffer.argtypes = [c_u32, c_u8, c_u32, p_u64]
    lib.gem_vdi_fsm_bez_fits_buffer.restype = c_b
    lib.gem_vdi_fsm_misc_cache_bytes.argtypes = [c_u32, c_u32]
    lib.gem_vdi_fsm_misc_cache_bytes.restype = c_u64

    lib.gem_vdi_nvdi_mfdb_wdwidth.argtypes = [c_u32]
    lib.gem_vdi_nvdi_mfdb_wdwidth.restype = c_u32
    lib.gem_vdi_nvdi_rop2_u64.argtypes = [c_u8, c_u64, c_u64]
    lib.gem_vdi_nvdi_rop2_u64.restype = c_u64
    lib.gem_vdi_nvdi_rop2_buffer.argtypes = [c_u8, p_u64, p_u64, c_sz]
    lib.gem_vdi_nvdi_rop2_buffer.restype = None
    lib.gem_vdi_nvdi_vswr_pixel.argtypes = [c_u8, c_u32, c_u32, c_u32]
    lib.gem_vdi_nvdi_vswr_pixel.restype = c_u32
    lib.gem_vdi_nvdi_vr_trnfm_interleaved_to_standard.argtypes = [p_u16, p_u16, c_u32, c_u32, c_u32]
    lib.gem_vdi_nvdi_vr_trnfm_interleaved_to_standard.restype = c_b
    lib.gem_vdi_nvdi_vr_trnfm_standard_to_interleaved.argtypes = [p_u16, p_u16, c_u32, c_u32, c_u32]
    lib.gem_vdi_nvdi_vr_trnfm_standard_to_interleaved.restype = c_b
    lib.gem_vdi_nvdi_interleaved_to_packed8.argtypes = [p_u16, p_u8, c_u32, c_u32, c_u32]
    lib.gem_vdi_nvdi_interleaved_to_packed8.restype = c_b
    lib.gem_vdi_nvdi_packed8_to_interleaved.argtypes = [p_u8, p_u16, c_u32, c_u32, c_u32]
    lib.gem_vdi_nvdi_packed8_to_interleaved.restype = c_b
    lib.gem_vdi_nvdi_cache_total_bytes.argtypes = [ctypes.POINTER(GemVdiNvdiCacheCfg)]
    lib.gem_vdi_nvdi_cache_total_bytes.restype = c_u64
    lib.gem_vdi_nvdi_cache_meets_minimums.argtypes = [ctypes.POINTER(GemVdiNvdiCacheCfg)]
    lib.gem_vdi_nvdi_cache_meets_minimums.restype = c_b
    lib.gem_vdi_nvdi_print_data_scale_bytes.argtypes = [c_u64, c_u32, c_u32]
    lib.gem_vdi_nvdi_print_data_scale_bytes.restype = c_u64

    lib.gem_vdi_metacog_popcount_u64.argtypes = [c_u64]
    lib.gem_vdi_metacog_popcount_u64.restype = c_u32
    lib.gem_vdi_metacog_bitmask_a_tau_u16.argtypes = [p_u16, c_sz, c_u16, p_u64, c_sz]
    lib.gem_vdi_metacog_bitmask_a_tau_u16.restype = c_u32
    lib.gem_vdi_metacog_bandpass_eval_q.argtypes = [
        p_u16, c_sz, c_u32, c_u16, c_u16, ctypes.POINTER(GemVdiMetacogQResult)
    ]
    lib.gem_vdi_metacog_bandpass_eval_q.restype = c_b
    lib.gem_vdi_metacog_stencil_aliasing_audit_q14.argtypes = [
        p_u16, c_sz, c_u16, ctypes.POINTER(GemVdiStencilAliasingAudit)
    ]
    lib.gem_vdi_metacog_stencil_aliasing_audit_q14.restype = c_b

    lib.gem_vdi_charset_for_font_id.argtypes = [c_i16]
    lib.gem_vdi_charset_for_font_id.restype = c_u8
    lib.gem_vdi_code_to_unicode.argtypes = [c_u8, c_u8, c_u8]
    lib.gem_vdi_code_to_unicode.restype = c_u16
    lib.gem_vdi_unicode_to_code.argtypes = [c_u8, c_u16, c_u8]
    lib.gem_vdi_unicode_to_code.restype = c_i16
    lib.gem_vdi_set_text_dialect.argtypes = [p_void, c_i16, c_u8]
    lib.gem_vdi_set_text_dialect.restype = c_i32


@dataclass
class VdiWorkstationSlot:
    handle: int
    device_id: int
    width: int
    height: int
    nplanes: int
    coord_mode: int
    work_out: list[int] = field(default_factory=list)
    fb_buf: Any = None
    stream_buf: Any = None
    stream_cap: int = 0
    closed: bool = False
    final_stream_bytes: bytes = b""


_MONO_INK_BGRA: bytes = b"\x14\x14\x14\xff"    # Ink #141414 (BGRA LE)
_MONO_PAPER_BGRA: bytes = b"\xf4\xf7\xfa\xff"  # Paper #faf7f4 (BGRA LE)
# Precomputed 256-entry LUT mapping 1 byte (8 MSB-first mono bits) -> 32 bytes BGRA.
_MONO_BYTE_LUT: tuple[bytes, ...] = tuple(
    b"".join(_MONO_INK_BGRA if ((b >> (7 - bit)) & 1) else _MONO_PAPER_BGRA for bit in range(8))
    for b in range(256)
)
_GDOS_FONTS_CACHE: list[Path] | None = None
_BOUND_VDI_LIBS: dict[str, ctypes.CDLL] = {}
_CHARSET_FONTS_LIB: ctypes.CDLL | None = None
_CHARSET_FONTS_CHECKED: bool = False
_SCAN_RASTER_LIB: ctypes.CDLL | None = None
_SCAN_RASTER_CHECKED: bool = False


def _get_charset_fonts_lib() -> ctypes.CDLL | None:
    global _CHARSET_FONTS_LIB, _CHARSET_FONTS_CHECKED
    if _CHARSET_FONTS_CHECKED:
        return _CHARSET_FONTS_LIB
    _CHARSET_FONTS_CHECKED = True
    so_path = C99_DIR / "libgem_vdi_charset_fonts.so"
    if so_path.is_file():
        try:
            lib = ctypes.CDLL(str(so_path))
            lib.gem_vdi_builtin_gdos_font_count.argtypes = []
            lib.gem_vdi_builtin_gdos_font_count.restype = ctypes.c_uint16
            lib.gem_vdi_builtin_gdos_font_at.argtypes = [
                ctypes.c_uint16,
                ctypes.POINTER(ctypes.c_uint16),
                ctypes.POINTER(ctypes.c_uint16),
                ctypes.POINTER(ctypes.c_size_t),
            ]
            lib.gem_vdi_builtin_gdos_font_at.restype = ctypes.c_void_p
            lib.gem_vdi_builtin_gdos_font_blob.argtypes = [
                ctypes.c_uint16,
                ctypes.c_uint16,
                ctypes.POINTER(ctypes.c_size_t),
            ]
            lib.gem_vdi_builtin_gdos_font_blob.restype = ctypes.c_void_p
            _CHARSET_FONTS_LIB = lib
        except OSError:
            _CHARSET_FONTS_LIB = None
    return _CHARSET_FONTS_LIB


def _get_scan_raster_lib() -> ctypes.CDLL | None:
    global _SCAN_RASTER_LIB, _SCAN_RASTER_CHECKED
    if _SCAN_RASTER_CHECKED:
        return _SCAN_RASTER_LIB
    _SCAN_RASTER_CHECKED = True
    so_path = C99_DIR / "libdri_scan_raster.so"
    if so_path.is_file():
        try:
            lib = ctypes.CDLL(str(so_path))
            lib.dri_vdi_mono1_to_bgra32.argtypes = [
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.c_uint32,
                ctypes.c_uint32,
                ctypes.c_uint32,
                ctypes.c_uint32,
            ]
            lib.dri_vdi_mono1_to_bgra32.restype = None
            _SCAN_RASTER_LIB = lib
        except OSError:
            _SCAN_RASTER_LIB = None
    return _SCAN_RASTER_LIB


class GemVdiEngine:
    """Zero-heap C99 Digital Research GEM VDI runtime bound via ctypes."""

    def __init__(self, so_path: Path | None = None) -> None:
        self.so_path = ensure_libgem_vdi(so_path)
        key = str(self.so_path)
        lib = _BOUND_VDI_LIBS.get(key)
        if lib is None:
            lib = ctypes.CDLL(key)
            _bind_lib(lib)
            _BOUND_VDI_LIBS[key] = lib
        self._lib = lib
        ctx_sz = int(self._lib.gem_vdi_ctx_size())
        self._ctx_buf = ctypes.create_string_buffer(ctx_sz)
        self._ctx = ctypes.c_void_p(ctypes.addressof(self._ctx_buf))
        rc = int(self._lib.gem_vdi_ctx_init(self._ctx))
        if rc != 0:
            raise RuntimeError(f"gem_vdi_ctx_init failed with status {rc}")
        self._wks: dict[int, VdiWorkstationSlot] = {}
        self._handle_font_id: dict[int, int] = {}
        self._handle_dialect: dict[int, str] = {}
        self._font_buffers: list[Any] = []
        self._loaded_fonts: list[dict[str, Any]] = []
        self._charset_fonts_registered: bool = False
        self._keepalive_refs: list[Any] = []

    def register_charset_fonts(self) -> list[int]:
        """Register the zero-copy clean-room C99 Appendix A GDOS strikes (Intl, Symbol 128, Wombats 129)."""
        if self._charset_fonts_registered:
            return [int(f["font_id"]) for f in self._loaded_fonts if f.get("cleanroom_charset")]
        clib = _get_charset_fonts_lib()
        if clib is None:
            return []
        count = int(clib.gem_vdi_builtin_gdos_font_count())
        fids: list[int] = []
        for idx in range(count):
            fid = ctypes.c_uint16(0)
            pt = ctypes.c_uint16(0)
            nlen = ctypes.c_size_t(0)
            ptr = clib.gem_vdi_builtin_gdos_font_at(idx, ctypes.byref(fid), ctypes.byref(pt), ctypes.byref(nlen))
            if not ptr or nlen.value < 88:
                continue
            out_fid = ctypes.c_uint16(0)
            rc = int(
                self._lib.gem_vdi_load_gdos_font(
                    self._ctx,
                    ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint8)),
                    nlen.value,
                    ctypes.byref(out_fid),
                )
            )
            if rc == 0:
                fids.append(int(out_fid.value))
                self._loaded_fonts.append(
                    {
                        "font_id": int(out_fid.value),
                        "point_size": int(pt.value),
                        "bytes": int(nlen.value),
                        "cleanroom_charset": True,
                    }
                )
        self._charset_fonts_registered = True
        return fids

    @property
    def constitutional_mask(self) -> int:
        return int(self._lib.gem_vdi_constitutional_mask())

    @property
    def ctx_bytes(self) -> int:
        return int(self._lib.gem_vdi_ctx_size())

    def open_workstation(
        self,
        device_id: int = VDI_DEV_SCREEN_ARGB32,
        width: int = 640,
        height: int = 480,
        *,
        coord_mode: int = VDI_COORD_RC,
        stream_cap: int = 512 * 1024,
    ) -> VdiWorkstationSlot:
        wi = (ctypes.c_int16 * 11)(
            device_id, 1, 1, 3, 1, 1, 1, VDI_FIS_SOLID, 1, 1, coord_mode
        )
        h_out = ctypes.c_int16(0)
        wo = (ctypes.c_int16 * 57)()
        h = int(self._lib.gem_v_opnwk(self._ctx, wi, ctypes.byref(h_out), wo))
        if h <= 0:
            raise RuntimeError(f"v_opnwk failed for device_id={device_id}")

        nplanes = 1 if (21 <= device_id <= 29) else 32
        slot = VdiWorkstationSlot(
            handle=h,
            device_id=device_id,
            width=width,
            height=height,
            nplanes=nplanes,
            coord_mode=coord_mode,
        )
        if (1 <= device_id <= 9) or (61 <= device_id <= 69):
            fb = (ctypes.c_uint32 * (width * height))()
            rc = int(self._lib.gem_vdi_attach_framebuffer(self._ctx, h, fb, width, height, 32))
            if rc != 0:
                raise RuntimeError(f"attach_framebuffer(ARGB32) failed: {rc}")
            slot.fb_buf = fb
        elif 91 <= device_id <= 99:
            fb = (ctypes.c_uint32 * (width * height))()
            rc = int(self._lib.gem_vdi_attach_framebuffer(self._ctx, h, fb, width, height, 32))
            if rc != 0:
                raise RuntimeError(f"attach_framebuffer(IMG.SYS) failed: {rc}")
            sbuf = (ctypes.c_uint8 * stream_cap)()
            rc2 = int(self._lib.gem_vdi_attach_stream(self._ctx, h, sbuf, stream_cap, None, None, width, height))
            if rc2 != 0:
                raise RuntimeError(f"attach_stream(IMG.SYS) failed: {rc2}")
            slot.fb_buf = fb
            slot.stream_buf = sbuf
            slot.stream_cap = stream_cap
        elif 21 <= device_id <= 29:
            wd = (width + 15) >> 4
            fb1 = (ctypes.c_uint16 * (wd * height))()
            rc = int(self._lib.gem_vdi_attach_framebuffer(self._ctx, h, fb1, width, height, 1))
            if rc != 0:
                raise RuntimeError(f"attach_framebuffer(MONO1) failed: {rc}")
            slot.fb_buf = fb1
        else:
            sbuf = (ctypes.c_uint8 * stream_cap)()
            rc = int(self._lib.gem_vdi_attach_stream(self._ctx, h, sbuf, stream_cap, None, None, width, height))
            if rc != 0:
                raise RuntimeError(f"attach_stream failed: {rc}")
            slot.stream_buf = sbuf
            slot.stream_cap = stream_cap

        # Refresh work_out after attaching actual dimensions
        self._lib.gem_vq_extnd(self._ctx, h, 0, wo)
        slot.work_out = [int(wo[i]) for i in range(57)]
        self._wks[h] = slot
        return slot

    def open_virtual_workstation(
        self,
        parent_handle: int,
        *,
        coord_mode: int = VDI_COORD_RC,
    ) -> VdiWorkstationSlot:
        parent = self._wks[parent_handle]
        wi = (ctypes.c_int16 * 11)(
            parent.device_id, 1, 1, 3, 1, 1, 1, VDI_FIS_SOLID, 1, 1, coord_mode
        )
        h_io = ctypes.c_int16(parent_handle)
        wo = (ctypes.c_int16 * 57)()
        h = int(self._lib.gem_v_opnvwk(self._ctx, wi, ctypes.byref(h_io), wo))
        if h <= 0:
            raise RuntimeError(f"v_opnvwk failed for parent={parent_handle}")
        slot = VdiWorkstationSlot(
            handle=h,
            device_id=parent.device_id,
            width=parent.width,
            height=parent.height,
            nplanes=parent.nplanes,
            coord_mode=coord_mode,
            work_out=[int(wo[i]) for i in range(57)],
            fb_buf=parent.fb_buf,
            stream_buf=parent.stream_buf,
            stream_cap=parent.stream_cap,
        )
        self._wks[h] = slot
        return slot

    def close_workstation(self, handle: int) -> bytes:
        slot = self._wks.get(handle)
        if slot is None or slot.closed:
            return slot.final_stream_bytes if slot else b""
        pre_len = ctypes.c_size_t(0)
        if slot.stream_buf is not None:
            if 91 <= slot.device_id <= 99:
                self._lib.gem_v_updwk(self._ctx, handle)
            self._lib.gem_vdi_get_stream_len(self._ctx, handle, ctypes.byref(pre_len))
        self._lib.gem_v_clswk(self._ctx, handle)
        slot.closed = True
        if slot.stream_buf is not None:
            # Device 31 appends 2-byte 0xFFFF EOF; Device 41 appends "</svg>\n" (7 bytes); Device 91 writes .IMG on close
            raw = bytes(slot.stream_buf)
            if 41 <= slot.device_id <= 49:
                end = raw.find(b"</svg>\n")
                if end >= 0:
                    slot.final_stream_bytes = raw[: end + 7]
                else:
                    slot.final_stream_bytes = raw[: int(pre_len.value)]
            elif 31 <= slot.device_id <= 39:
                slot.final_stream_bytes = raw[: int(pre_len.value) + 2]
            elif 91 <= slot.device_id <= 99:
                # Re-read stream len updated by img_drv_flush() on close or last v_updwk
                # Note: slot.active is 0 after clswk, so call v_updwk before clswk or inspect pre_len
                slot.final_stream_bytes = raw[: int(pre_len.value)] if int(pre_len.value) > 0 else raw
            else:
                slot.final_stream_bytes = raw[: int(pre_len.value)]
        return slot.final_stream_bytes

    def close_virtual_workstation(self, handle: int) -> None:
        slot = self._wks.get(handle)
        if slot and not slot.closed:
            self._lib.gem_v_clsvwk(self._ctx, handle)
            slot.closed = True

    def v_clrwk(self, handle: int) -> None:
        self._lib.gem_v_clrwk(self._ctx, handle)

    def v_updwk(self, handle: int) -> None:
        self._lib.gem_v_updwk(self._ctx, handle)

    def vq_extnd(self, handle: int, owflag: int = 1) -> list[int]:
        wo = (ctypes.c_int16 * 57)()
        self._lib.gem_vq_extnd(self._ctx, handle, owflag, wo)
        return [int(wo[i]) for i in range(57)]

    # --- Drawing Primitives & GDPs ---

    def v_pline(self, handle: int, points: Sequence[tuple[int, int]]) -> None:
        n = len(points)
        if n < 2:
            return
        arr = (ctypes.c_int16 * (n * 2))()
        for i, (x, y) in enumerate(points):
            arr[i * 2] = int(x)
            arr[i * 2 + 1] = int(y)
        self._lib.gem_v_pline(self._ctx, handle, n, arr)

    def v_pmarker(self, handle: int, points: Sequence[tuple[int, int]]) -> None:
        n = len(points)
        if n < 1:
            return
        arr = (ctypes.c_int16 * (n * 2))()
        for i, (x, y) in enumerate(points):
            arr[i * 2] = int(x)
            arr[i * 2 + 1] = int(y)
        self._lib.gem_v_pmarker(self._ctx, handle, n, arr)

    def _encode_for_handle(self, handle: int, text: str | bytes | bytearray) -> bytes:
        if isinstance(text, (bytes, bytearray)):
            return bytes(text)
        from .gem_formats.artline_charsets import (
            ARTLINE_DIALECT_VENTURA_PT2,
            charset_for_font_id,
            encode_artline_text,
        )

        fid = self._handle_font_id.get(int(handle), 1)
        dialect = self._handle_dialect.get(int(handle), ARTLINE_DIALECT_VENTURA_PT2)
        return encode_artline_text(
            str(text),
            charset=charset_for_font_id(fid),
            dialect=dialect,
            allow_em_dash=True,
            errors="replace",
        )

    def charset_for_font_id(self, font_id: int) -> int:
        return int(self._lib.gem_vdi_charset_for_font_id(int(font_id)))

    def code_to_unicode(self, charset: int, code: int, dialect: int = 1) -> int:
        return int(self._lib.gem_vdi_code_to_unicode(int(charset), int(code), int(dialect)))

    def unicode_to_code(self, charset: int, codepoint: int, dialect: int = 1) -> int:
        return int(self._lib.gem_vdi_unicode_to_code(int(charset), int(codepoint), int(dialect)))

    def set_text_dialect(self, handle: int, dialect: str = "ventura_pt2") -> None:
        from .gem_formats.artline_charsets import (
            ARTLINE_DIALECT_ARTLINE,
            ARTLINE_DIALECT_VENTURA_PT2,
            _norm_dialect,
        )

        dname = _norm_dialect(dialect)
        dcode = 0 if dname == ARTLINE_DIALECT_ARTLINE else 1
        rc = int(self._lib.gem_vdi_set_text_dialect(self._ctx, int(handle), dcode))
        if rc != 0:
            raise ValueError(f"gem_vdi_set_text_dialect failed with status {rc}")
        self._handle_dialect[int(handle)] = dname

    def v_gtext(self, handle: int, x: int, y: int, text: str | bytes | bytearray) -> None:
        self._lib.gem_v_gtext(self._ctx, handle, int(x), int(y), self._encode_for_handle(handle, text))

    def v_gtext_unicode(
        self,
        handle: int,
        x: int,
        y: int,
        text: str,
        *,
        base_font_id: int | None = None,
        dialect: str | None = None,
        allow_em_dash: bool = False,
    ) -> int:
        """Render arbitrary Unicode text across International, Symbol (128) & Wombats (129) runs."""
        from .gem_formats.artline_charsets import (
            ARTLINE_DIALECT_VENTURA_PT2,
            split_unicode_to_vdi_runs,
        )

        h = int(handle)
        saved_fid = self._handle_font_id.get(h, 1)
        bfid = saved_fid if base_font_id is None else int(base_font_id)
        dname = self._handle_dialect.get(h, ARTLINE_DIALECT_VENTURA_PT2) if dialect is None else dialect
        runs = split_unicode_to_vdi_runs(
            str(text),
            base_font_id=bfid,
            dialect=dname,
            allow_em_dash=allow_em_dash,
            errors="replace",
        )
        cur_x = int(x)
        for run in runs:
            self.vst_font(h, run.font_id)
            self._lib.gem_v_gtext(self._ctx, h, cur_x, int(y), run.raw_bytes)
            ext = self.vqt_extent(h, run.raw_bytes)
            adv = max(0, int(ext[2]) - int(ext[0]))
            cur_x += adv if adv > 0 else len(run.raw_bytes) * 8
        self.vst_font(h, saved_fid)
        return cur_x - int(x)

    def v_fillarea(self, handle: int, points: Sequence[tuple[int, int]]) -> None:
        n = len(points)
        if n < 3:
            return
        arr = (ctypes.c_int16 * (n * 2))()
        for i, (x, y) in enumerate(points):
            arr[i * 2] = int(x)
            arr[i * 2 + 1] = int(y)
        self._lib.gem_v_fillarea(self._ctx, handle, n, arr)

    def vr_recfl(self, handle: int, x0: int, y0: int, x1: int, y1: int) -> None:
        arr = (ctypes.c_int16 * 4)(int(x0), int(y0), int(x1), int(y1))
        self._lib.gem_vr_recfl(self._ctx, handle, arr)

    def v_bar(self, handle: int, x0: int, y0: int, x1: int, y1: int) -> None:
        arr = (ctypes.c_int16 * 4)(int(x0), int(y0), int(x1), int(y1))
        self._lib.gem_v_bar(self._ctx, handle, arr)

    def v_arc(self, handle: int, xc: int, yc: int, r: int, sang: int, eang: int) -> None:
        self._lib.gem_v_arc(self._ctx, handle, int(xc), int(yc), int(r), int(sang), int(eang))

    def v_pieslice(self, handle: int, xc: int, yc: int, r: int, sang: int, eang: int) -> None:
        self._lib.gem_v_pieslice(self._ctx, handle, int(xc), int(yc), int(r), int(sang), int(eang))

    def v_circle(self, handle: int, xc: int, yc: int, r: int) -> None:
        self._lib.gem_v_circle(self._ctx, handle, int(xc), int(yc), int(r))

    def v_ellipse(self, handle: int, xc: int, yc: int, xrad: int, yrad: int) -> None:
        self._lib.gem_v_ellipse(self._ctx, handle, int(xc), int(yc), int(xrad), int(yrad))

    def v_ellarc(self, handle: int, xc: int, yc: int, xrad: int, yrad: int, sang: int, eang: int) -> None:
        self._lib.gem_v_ellarc(self._ctx, handle, int(xc), int(yc), int(xrad), int(yrad), int(sang), int(eang))

    def v_ellpie(self, handle: int, xc: int, yc: int, xrad: int, yrad: int, sang: int, eang: int) -> None:
        self._lib.gem_v_ellpie(self._ctx, handle, int(xc), int(yc), int(xrad), int(yrad), int(sang), int(eang))

    def v_rbox(self, handle: int, x0: int, y0: int, x1: int, y1: int) -> None:
        arr = (ctypes.c_int16 * 4)(int(x0), int(y0), int(x1), int(y1))
        self._lib.gem_v_rbox(self._ctx, handle, arr)

    def v_rfbox(self, handle: int, x0: int, y0: int, x1: int, y1: int) -> None:
        arr = (ctypes.c_int16 * 4)(int(x0), int(y0), int(x1), int(y1))
        self._lib.gem_v_rfbox(self._ctx, handle, arr)

    def v_justified(
        self, handle: int, x: int, y: int, text: str | bytes | bytearray, length: int, word_space: int = 1, char_space: int = 0
    ) -> None:
        self._lib.gem_v_justified(
            self._ctx, handle, int(x), int(y), self._encode_for_handle(handle, text),
            int(length), int(word_space), int(char_space)
        )

    def v_contourfill(self, handle: int, x: int, y: int, index: int = -1) -> None:
        self._lib.gem_v_contourfill(self._ctx, handle, int(x), int(y), int(index))

    def v_bez(
        self, handle: int, points: Sequence[tuple[int, int]], bezarr: Sequence[int], *, filled: bool = False
    ) -> dict[str, Any]:
        n = len(points)
        if n < 2:
            return {"extent": [0, 0, 0, 0], "totpts": 0, "totmoves": 0}
        pts = (ctypes.c_int16 * (n * 2))()
        for i, (x, y) in enumerate(points):
            pts[i * 2] = int(x)
            pts[i * 2 + 1] = int(y)
        ba = (ctypes.c_uint8 * n)(*[int(bezarr[i]) if i < len(bezarr) else 0 for i in range(n)])
        ext = (ctypes.c_int16 * 4)()
        tp = ctypes.c_int16(0)
        tm = ctypes.c_int16(0)
        fn = self._lib.gem_v_bez_fill if filled else self._lib.gem_v_bez
        fn(self._ctx, handle, n, pts, ba, ext, ctypes.byref(tp), ctypes.byref(tm))
        return {"extent": [int(ext[i]) for i in range(4)], "totpts": int(tp.value), "totmoves": int(tm.value)}

    # --- Attributes & Clipping ---

    def vs_clip(self, handle: int, enabled: bool, x0: int = 0, y0: int = 0, x1: int = 0, y1: int = 0) -> None:
        arr = (ctypes.c_int16 * 4)(int(x0), int(y0), int(x1), int(y1))
        self._lib.gem_vs_clip(self._ctx, handle, 1 if enabled else 0, arr)

    def vswr_mode(self, handle: int, mode: int) -> int:
        return int(self._lib.gem_vswr_mode(self._ctx, handle, int(mode)))

    def vs_color(self, handle: int, index: int, r1000: int, g1000: int, b1000: int) -> None:
        rgb = (ctypes.c_int16 * 3)(int(r1000), int(g1000), int(b1000))
        self._lib.gem_vs_color(self._ctx, handle, int(index), rgb)

    def vq_color(self, handle: int, index: int, set_flag: int = 0) -> tuple[int, int, int]:
        rgb = (ctypes.c_int16 * 3)()
        self._lib.gem_vq_color(self._ctx, handle, int(index), int(set_flag), rgb)
        return (int(rgb[0]), int(rgb[1]), int(rgb[2]))

    def vsl_type(self, handle: int, style: int) -> int:
        return int(self._lib.gem_vsl_type(self._ctx, handle, int(style)))

    def vsl_udsty(self, handle: int, pattern: int) -> None:
        self._lib.gem_vsl_udsty(self._ctx, handle, int(pattern) & 0xFFFF)

    def vsl_width(self, handle: int, width: int) -> int:
        return int(self._lib.gem_vsl_width(self._ctx, handle, int(width)))

    def vsl_color(self, handle: int, color: int) -> int:
        return int(self._lib.gem_vsl_color(self._ctx, handle, int(color)))

    def vsl_ends(self, handle: int, beg: int, end: int) -> None:
        self._lib.gem_vsl_ends(self._ctx, handle, int(beg), int(end))

    def vsm_type(self, handle: int, mtype: int) -> int:
        return int(self._lib.gem_vsm_type(self._ctx, handle, int(mtype)))

    def vsm_height(self, handle: int, height: int) -> int:
        return int(self._lib.gem_vsm_height(self._ctx, handle, int(height)))

    def vsm_color(self, handle: int, color: int) -> int:
        return int(self._lib.gem_vsm_color(self._ctx, handle, int(color)))

    def vsf_interior(self, handle: int, interior: int) -> int:
        return int(self._lib.gem_vsf_interior(self._ctx, handle, int(interior)))

    def vsf_style(self, handle: int, style: int) -> int:
        return int(self._lib.gem_vsf_style(self._ctx, handle, int(style)))

    def vsf_color(self, handle: int, color: int) -> int:
        return int(self._lib.gem_vsf_color(self._ctx, handle, int(color)))

    def vsf_perimeter(self, handle: int, vis: int) -> int:
        return int(self._lib.gem_vsf_perimeter(self._ctx, handle, int(vis)))

    def vsf_udpat(self, handle: int, rows16: Sequence[int]) -> None:
        arr = (ctypes.c_uint16 * 16)(*[int(rows16[i]) & 0xFFFF if i < len(rows16) else 0 for i in range(16)])
        self._lib.gem_vsf_udpat(self._ctx, handle, arr)

    def vst_font(self, handle: int, font_id: int) -> int:
        fid = int(font_id)
        self._handle_font_id[int(handle)] = fid if fid > 0 else 1
        return int(self._lib.gem_vst_font(self._ctx, handle, fid))

    def vst_color(self, handle: int, color: int) -> int:
        return int(self._lib.gem_vst_color(self._ctx, handle, int(color)))

    def vst_height(self, handle: int, height: int) -> tuple[int, int, int, int]:
        cw, ch, clw, clh = ctypes.c_int16(), ctypes.c_int16(), ctypes.c_int16(), ctypes.c_int16()
        self._lib.gem_vst_height(
            self._ctx, handle, int(height), ctypes.byref(cw), ctypes.byref(ch), ctypes.byref(clw), ctypes.byref(clh)
        )
        return (int(cw.value), int(ch.value), int(clw.value), int(clh.value))

    def vst_point(self, handle: int, point: int) -> tuple[int, int, int, int, int]:
        cw, ch, clw, clh = ctypes.c_int16(), ctypes.c_int16(), ctypes.c_int16(), ctypes.c_int16()
        sel = int(
            self._lib.gem_vst_point(
                self._ctx, handle, int(point), ctypes.byref(cw), ctypes.byref(ch), ctypes.byref(clw), ctypes.byref(clh)
            )
        )
        return (sel, int(cw.value), int(ch.value), int(clw.value), int(clh.value))

    def vst_rotation(self, handle: int, angle: int) -> int:
        return int(self._lib.gem_vst_rotation(self._ctx, handle, int(angle)))

    def vst_effects(self, handle: int, mask: int) -> int:
        return int(self._lib.gem_vst_effects(self._ctx, handle, int(mask) & 0xFFFF))

    def vst_alignment(self, handle: int, hor: int, vert: int) -> tuple[int, int]:
        ho, vo = ctypes.c_int16(), ctypes.c_int16()
        self._lib.gem_vst_alignment(self._ctx, handle, int(hor), int(vert), ctypes.byref(ho), ctypes.byref(vo))
        return (int(ho.value), int(vo.value))

    # --- Inquiries, Fonts, Replay & Surfaces ---

    def vqt_extent(self, handle: int, text: str | bytes | bytearray) -> list[int]:
        ext = (ctypes.c_int16 * 8)()
        self._lib.gem_vqt_extent(self._ctx, handle, self._encode_for_handle(handle, text), ext)
        return [int(ext[i]) for i in range(8)]

    def vqt_name(self, handle: int, index: int) -> tuple[int, str]:
        buf = ctypes.create_string_buffer(33)
        fid = int(self._lib.gem_vqt_name(self._ctx, handle, int(index), buf))
        return (fid, buf.value.decode("ascii", "replace"))

    def vqt_fontinfo(self, handle: int) -> dict[str, Any]:
        min_a, max_a, max_w = ctypes.c_int16(), ctypes.c_int16(), ctypes.c_int16()
        dist = (ctypes.c_int16 * 5)()
        eff = (ctypes.c_int16 * 3)()
        ok = int(self._lib.gem_vqt_fontinfo(self._ctx, handle, ctypes.byref(min_a), ctypes.byref(max_a), dist, ctypes.byref(max_w), eff))
        return {
            "ok": bool(ok),
            "min_ade": int(min_a.value),
            "max_ade": int(max_a.value),
            "max_width": int(max_w.value),
            "distances": {
                "bottom": int(dist[0]), "descent": int(dist[1]), "half": int(dist[2]),
                "ascent": int(dist[3]), "top": int(dist[4]),
            },
            "effects": {"thicken": int(eff[0]), "left_off": int(eff[1]), "right_off": int(eff[2])},
        }

    def v_get_pixel(self, handle: int, x: int, y: int) -> tuple[int, int]:
        pel, idx = ctypes.c_int16(0), ctypes.c_int16(0)
        ok = int(self._lib.gem_v_get_pixel(self._ctx, handle, int(x), int(y), ctypes.byref(pel), ctypes.byref(idx)))
        if not ok:
            raise IndexError(f"v_get_pixel out of bounds: ({x}, {y})")
        return (int(pel.value), int(idx.value))

    # --- VDI 3.1 Cellarray, GKS Input, Escapes, Interrupt Hooks & FSM-GDOS / NVDI ---

    def v_cellarray(
        self,
        handle: int,
        x0: int,
        y0: int,
        x1: int,
        y1: int,
        matrix: Sequence[Sequence[int]],
        *,
        wrt_mode: int = VDI_MD_REPLACE,
    ) -> None:
        nrows = len(matrix)
        if nrows == 0:
            return
        ncols = max((len(row) for row in matrix), default=0)
        if ncols == 0:
            return
        flat = (ctypes.c_int16 * (nrows * ncols))()
        for r, row in enumerate(matrix):
            for c in range(ncols):
                flat[r * ncols + c] = int(row[c]) if c < len(row) else 0
        xy = (ctypes.c_int16 * 4)(int(x0), int(y0), int(x1), int(y1))
        self._lib.gem_v_cellarray(self._ctx, handle, xy, ncols, ncols, nrows, int(wrt_mode), flat)

    def vq_cellarray(
        self, handle: int, x0: int, y0: int, x1: int, y1: int, ncols: int, nrows: int
    ) -> dict[str, Any]:
        xy = (ctypes.c_int16 * 4)(int(x0), int(y0), int(x1), int(y1))
        out = (ctypes.c_int16 * max(1, ncols * nrows))()
        eu, ru, st = ctypes.c_int16(0), ctypes.c_int16(0), ctypes.c_int16(0)
        self._lib.gem_vq_cellarray(
            self._ctx, handle, xy, int(ncols), int(nrows),
            ctypes.byref(eu), ctypes.byref(ru), ctypes.byref(st), out,
        )
        rows = [
            [int(out[r * int(ncols) + c]) for c in range(int(eu.value))]
            for r in range(int(ru.value))
        ]
        return {"el_used": int(eu.value), "rows_used": int(ru.value), "status": int(st.value), "matrix": rows}

    def vsin_mode(self, handle: int, dev_type: int, mode: int) -> int:
        return int(self._lib.gem_vsin_mode(self._ctx, handle, int(dev_type), int(mode)))

    def vqin_mode(self, handle: int, dev_type: int) -> int:
        return int(self._lib.gem_vqin_mode(self._ctx, handle, int(dev_type)))

    def set_input_state(self, handle: int, mx: int, my: int, buttons: int = 0, key_shift: int = 0) -> None:
        rc = int(self._lib.gem_vdi_set_input_state(self._ctx, handle, int(mx), int(my), int(buttons), int(key_shift)))
        if rc != 0:
            raise RuntimeError(f"gem_vdi_set_input_state failed: {rc}")

    def set_gks_input(
        self,
        handle: int,
        *,
        valuator_val: int = 50,
        valuator_status: int = 1,
        choice_key: int = 1,
        choice_status: int = 1,
        text: str = "",
        str_status: int = 1,
    ) -> None:
        rc = int(
            self._lib.gem_vdi_set_gks_input(
                self._ctx, handle, int(valuator_val), int(valuator_status),
                int(choice_key), int(choice_status), text.encode("ascii", "replace"), int(str_status),
            )
        )
        if rc != 0:
            raise RuntimeError(f"gem_vdi_set_gks_input failed: {rc}")

    def fire_timer_tick(self, handle: int, tick_count: int = 1) -> None:
        rc = int(self._lib.gem_vdi_fire_timer_tick(self._ctx, handle, int(tick_count)))
        if rc != 0:
            raise RuntimeError(f"gem_vdi_fire_timer_tick failed: {rc}")

    def v_locator(self, handle: int) -> dict[str, Any]:
        return self.dispatch_pb(28, handle)

    def v_valuator(self, handle: int, init_val: int = 50) -> dict[str, Any]:
        return self.dispatch_pb(29, handle, intin=(int(init_val),))

    def v_choice(self, handle: int, init_choice: int = 1) -> dict[str, Any]:
        return self.dispatch_pb(30, handle, intin=(int(init_choice),))

    def v_string(self, handle: int, max_len: int = 63) -> dict[str, Any]:
        res = self.dispatch_pb(31, handle, intin=(int(max_len),))
        res["text"] = "".join(chr(c & 0x7F) for c in res["intout"])
        return res

    def vqt_justified(
        self, handle: int, x: int, y: int, text: str, length: int, word_space: int = 1, char_space: int = 0
    ) -> list[tuple[int, int]]:
        raw = text.encode("ascii", "replace")
        max_c = max(1, len(raw))
        offs = (ctypes.c_int16 * (max_c * 2))()
        n = int(
            self._lib.gem_vqt_justified(
                self._ctx, handle, int(x), int(y), raw, int(length),
                int(word_space), int(char_space), offs, max_c,
            )
        )
        return [(int(offs[i * 2]), int(offs[i * 2 + 1])) for i in range(n)]

    def v_escape(
        self, handle: int, sub_id: int, *, ptsin: Sequence[int] = (), intin: Sequence[int] = ()
    ) -> dict[str, Any]:
        return self.dispatch_pb(5, handle, ptsin=ptsin, intin=intin, sub_id=int(sub_id))

    def vq_scan(self, handle: int) -> dict[str, int]:
        gs, gp, a_s, a_p, df = (ctypes.c_int16(0) for _ in range(5))
        self._lib.gem_vq_scan(
            self._ctx, handle, ctypes.byref(gs), ctypes.byref(gp),
            ctypes.byref(a_s), ctypes.byref(a_p), ctypes.byref(df),
        )
        return {
            "g_slice": int(gs.value), "g_page": int(gp.value),
            "a_slice": int(a_s.value), "a_page": int(a_p.value),
            "div_fac": int(df.value),
        }

    def v_orient(self, handle: int, orient: int = -1) -> int:
        res = self.v_escape(handle, VDI_ESC_ORIENT, intin=(int(orient),))
        return res["intout"][0] if res["intout"] else 0

    def v_copies(self, handle: int, count: int = -1) -> int:
        res = self.v_escape(handle, VDI_ESC_COPIES, intin=(int(count),))
        return res["intout"][0] if res["intout"] else 1

    def v_tray(self, handle: int, tray_in: int = -1, tray_out: int = -1) -> tuple[int, int]:
        res = self.v_escape(handle, VDI_ESC_TRAY, intin=(int(tray_in), int(tray_out)))
        io = res["intout"]
        return (io[0] if len(io) > 0 else 0, io[1] if len(io) > 1 else 0)

    def v_ps_halftone(self, handle: int, ht_type: int, angle_10: int, lpi: int) -> tuple[int, int, int]:
        res = self.v_escape(handle, VDI_ESC_PS_HALFTONE, intin=(int(ht_type), int(angle_10), int(lpi)))
        io = res["intout"]
        return (io[0], io[1], io[2]) if len(io) >= 3 else (0, 0, 0)

    def v_meta_extents(self, handle: int, xmin: int, ymin: int, xmax: int, ymax: int) -> None:
        self.v_escape(handle, VDI_ESC_META_EXTENTS, ptsin=(int(xmin), int(ymin), int(xmax), int(ymax)))

    def v_write_meta(self, handle: int, sub_op: int, *args: int) -> dict[str, Any]:
        return self.v_escape(handle, VDI_ESC_WRITE_META, intin=(int(sub_op), *[int(a) for a in args]))

    def vm_filename(self, handle: int, filename: str) -> None:
        self.v_escape(handle, VDI_ESC_VM_FILENAME, intin=[ord(c) for c in filename.encode("ascii", "replace").decode("ascii")])

    def vs_bkcolor(self, handle: int, color_idx: int) -> int:
        res = self.v_escape(handle, VDI_ESC_VS_BKCOLOR, intin=(int(color_idx),))
        return res["intout"][0] if res["intout"] else 0

    def v_setrgbi(self, handle: int, r1000: int, g1000: int, b1000: int, color_idx: int | None = None) -> None:
        vals = (int(r1000), int(g1000), int(b1000)) if color_idx is None else (int(r1000), int(g1000), int(b1000), int(color_idx))
        self.v_escape(handle, VDI_ESC_SETRGBI, intin=vals)

    def v_topbot(self, handle: int, top: int, bot: int) -> tuple[int, int]:
        res = self.v_escape(handle, VDI_ESC_TOPBOT, intin=(int(top), int(bot)))
        io = res["intout"]
        return (io[0], io[1]) if len(io) >= 2 else (0, 0)

    def _install_vex(self, which: str, handle: int, callback: Any | None) -> dict[str, Any]:
        cb_c = None
        cb_ptr = ctypes.c_void_p(0)
        if callback is not None:
            def _trampoline(_user: Any, a: int, b: int) -> None:
                callback(int(a), int(b))
            cb_c = _GEM_VDI_HOOK_CFUNC(_trampoline)
            self._keepalive_refs.append(cb_c)
            cb_ptr = ctypes.cast(cb_c, ctypes.c_void_p)
        old_fn = ctypes.c_void_p(0)
        old_u = ctypes.c_void_p(0)
        if which == "timv":
            tms = ctypes.c_int16(0)
            self._lib.gem_vex_timv(
                self._ctx, handle, cb_ptr, None, ctypes.byref(old_fn), ctypes.byref(old_u), ctypes.byref(tms)
            )
            return {"prev_ptr": int(old_fn.value or 0), "tick_ms": int(tms.value)}
        fn = getattr(self._lib, f"gem_vex_{which}")
        fn(self._ctx, handle, cb_ptr, None, ctypes.byref(old_fn), ctypes.byref(old_u))
        return {"prev_ptr": int(old_fn.value or 0)}

    def vex_timv(self, handle: int, callback: Any | None) -> dict[str, Any]:
        return self._install_vex("timv", handle, callback)

    def vex_butv(self, handle: int, callback: Any | None) -> dict[str, Any]:
        return self._install_vex("butv", handle, callback)

    def vex_motv(self, handle: int, callback: Any | None) -> dict[str, Any]:
        return self._install_vex("motv", handle, callback)

    def vex_curv(self, handle: int, callback: Any | None) -> dict[str, Any]:
        return self._install_vex("curv", handle, callback)

    def v_bez_qual(self, handle: int, prcnt: int) -> int:
        return int(self._lib.gem_v_bez_qual(self._ctx, handle, int(prcnt)))

    def v_set_app_buff(self, handle: int, cap_pts: int) -> Any:
        if cap_pts <= 0:
            self._lib.gem_v_set_app_buff(self._ctx, handle, None, 0)
            return None
        arena = (ctypes.c_int32 * (int(cap_pts) * 2))()
        self._keepalive_refs.append(arena)
        self._lib.gem_v_set_app_buff(self._ctx, handle, arena, int(cap_pts))
        return arena

    def v_etext(self, handle: int, x: int, y: int, text: str, offsets: Sequence[tuple[int, int]]) -> None:
        raw = text.encode("ascii", "replace")
        arr = (ctypes.c_int16 * max(2, len(raw) * 2))()
        for i in range(len(raw)):
            dx, dy = offsets[i] if i < len(offsets) else (8, 0)
            arr[i * 2] = int(dx)
            arr[i * 2 + 1] = int(dy)
        self._lib.gem_v_etext(self._ctx, handle, int(x), int(y), raw, arr)

    def vs_grayoverride(self, handle: int, gray_1000: int) -> int:
        return int(self._lib.gem_vs_grayoverride(self._ctx, handle, int(gray_1000)))

    def v_pat_rotate(self, handle: int, angle_deg: int) -> int:
        return int(self._lib.gem_v_pat_rotate(self._ctx, handle, int(angle_deg)))

    def vsf_xperimeter(self, handle: int, vis: int, style: int = 1) -> int:
        return int(self._lib.gem_vsf_xperimeter(self._ctx, handle, int(vis), int(style)))

    def vst_ex_load_fonts(self, handle: int, select: int = 0, font_max: int = 16, font_free: int = 0) -> tuple[int, int]:
        out_free = ctypes.c_int16(0)
        loaded = int(
            self._lib.gem_vst_ex_load_fonts(
                self._ctx, handle, int(select), int(font_max), int(font_free), ctypes.byref(out_free)
            )
        )
        return (loaded, int(out_free.value))

    def v_pline_jumps(self, handle: int, points: Sequence[tuple[int, int]], jump_indices: Sequence[int]) -> None:
        flat_pts = [int(v) for pt in points for v in pt]
        self.dispatch_pb(6, handle, ptsin=flat_pts, intin=[int(j) for j in jump_indices])

    def v_fillarea_jumps(self, handle: int, points: Sequence[tuple[int, int]], jump_indices: Sequence[int]) -> None:
        flat_pts = [int(v) for pt in points for v in pt]
        self.dispatch_pb(9, handle, ptsin=flat_pts, intin=[int(j) for j in jump_indices])

    def vqt_f_extent(self, handle: int, text: str) -> list[int]:
        ext = (ctypes.c_int16 * 8)()
        self._lib.gem_vqt_f_extent(self._ctx, handle, text.encode("ascii", "replace"), ext)
        return [int(ext[i]) for i in range(8)]

    def v_ftext(self, handle: int, x: int, y: int, text: str) -> None:
        self._lib.gem_v_ftext(self._ctx, handle, int(x), int(y), text.encode("ascii", "replace"))

    def v_killoutline(self, handle: int) -> None:
        self._lib.gem_v_killoutline(self._ctx, handle)

    def v_getoutline(self, handle: int, ch: str, max_pts: int = 32) -> dict[str, Any]:
        code = ord(ch[0]) & 0xFF if ch else 65
        xy = (ctypes.c_int16 * (max_pts * 2))()
        bez = (ctypes.c_uint8 * max_pts)()
        n = int(self._lib.gem_v_getoutline(self._ctx, handle, code, xy, bez, int(max_pts)))
        return {
            "count": n,
            "points": [(int(xy[i * 2]), int(xy[i * 2 + 1])) for i in range(n)],
            "bezarr": [int(bez[i]) for i in range(n)],
        }

    def vst_error(self, handle: int, mode: int) -> tuple[int, ctypes.c_int16]:
        err_var = ctypes.c_int16(0)
        self._keepalive_refs.append(err_var)
        prev = int(self._lib.gem_vst_error(self._ctx, handle, int(mode), ctypes.byref(err_var) if mode == 2 else None))
        return (prev, err_var)

    def vst_arbpt(self, handle: int, point: int) -> tuple[int, int, int, int, int]:
        cw, ch, clw, clh = (ctypes.c_int16(0) for _ in range(4))
        sel = int(
            self._lib.gem_vst_arbpt(
                self._ctx, handle, int(point), ctypes.byref(cw), ctypes.byref(ch), ctypes.byref(clw), ctypes.byref(clh)
            )
        )
        return (sel, int(cw.value), int(ch.value), int(clw.value), int(clh.value))

    def vqt_advance(self, handle: int, ch: str) -> dict[str, int]:
        code = ord(ch[0]) & 0xFF if ch else 32
        xa, ya, xr, yr = (ctypes.c_int16(0) for _ in range(4))
        self._lib.gem_vqt_advance(
            self._ctx, handle, code, ctypes.byref(xa), ctypes.byref(ya), ctypes.byref(xr), ctypes.byref(yr)
        )
        return {"x_adv": int(xa.value), "y_adv": int(ya.value), "x_rem": int(xr.value), "y_rem": int(yr.value)}

    def vqt_devinfo(self, handle: int, devnum: int) -> dict[str, Any]:
        dopen = ctypes.c_int16(0)
        buf = ctypes.create_string_buffer(64)
        n = int(self._lib.gem_vqt_devinfo(self._ctx, handle, int(devnum), ctypes.byref(dopen), buf))
        return {"device_id": int(devnum), "open": bool(dopen.value), "name": buf.value[:n].decode("ascii", "replace")}

    def v_savecache(self, handle: int, cap_bytes: int = 1024) -> tuple[int, bytes, int]:
        buf = (ctypes.c_uint8 * cap_bytes)()
        cnt = ctypes.c_int16(0)
        rc = int(self._lib.gem_v_savecache(self._ctx, handle, buf, int(cap_bytes), ctypes.byref(cnt)))
        used = 8 + int(cnt.value) * 12
        return (rc, bytes(buf[:used]) if rc == 0 else b"", int(cnt.value))

    def v_loadcache(self, handle: int, snapshot: bytes, *, append: bool = False) -> int:
        buf = (ctypes.c_uint8 * max(1, len(snapshot))).from_buffer_copy(snapshot)
        return int(self._lib.gem_v_loadcache(self._ctx, handle, buf, len(snapshot), 1 if append else 0))

    def v_flushcache(self, handle: int) -> int:
        return int(self._lib.gem_v_flushcache(self._ctx, handle))

    def vst_setsize(self, handle: int, point: int) -> tuple[int, int, int, int, int]:
        cw, ch, clw, clh = (ctypes.c_int16(0) for _ in range(4))
        sel = int(
            self._lib.gem_vst_setsize(
                self._ctx, handle, int(point), ctypes.byref(cw), ctypes.byref(ch), ctypes.byref(clw), ctypes.byref(clh)
            )
        )
        return (sel, int(cw.value), int(ch.value), int(clw.value), int(clh.value))

    def vst_skew(self, handle: int, skew_10: int) -> int:
        return int(self._lib.gem_vst_skew(self._ctx, handle, int(skew_10)))

    def vqt_cachesize(self, handle: int, which_cache: int = 0) -> int:
        return int(self._lib.gem_vqt_cachesize(self._ctx, handle, int(which_cache)))

    # --- Freestanding Zero-FPU FSMGDOS / NVDI / Operational Metacognition Kernels ---

    def fsm_floor_div_i64(self, num: int, den: int) -> int:
        return int(self._lib.gem_vdi_fsm_floor_div_i64(int(num), int(den)))

    def fsm_q14_from_parts(self, value: int, remainder: int) -> int:
        return int(self._lib.gem_vdi_fsm_q14_from_parts(GemVdiFsmInt(int(value), int(remainder))))

    def fsm_q14_to_parts(self, q14: int) -> tuple[int, int]:
        parts = self._lib.gem_vdi_fsm_q14_to_parts(int(q14))
        return (int(parts.value), int(parts.remainder))

    def fsm_q14_round_half_up(self, q14: int) -> int:
        return int(self._lib.gem_vdi_fsm_q14_round_half_up(int(q14)))

    def fsm_cursor_init(self, x_px: int = 0, y_px: int = 0) -> GemVdiFsmCursor:
        cur = GemVdiFsmCursor()
        self._lib.gem_vdi_fsm_cursor_init(ctypes.byref(cur), int(x_px), int(y_px))
        return cur

    def fsm_cursor_advance(
        self, cur: GemVdiFsmCursor, adv_x: int, adv_y: int, rem_x: int, rem_y: int
    ) -> tuple[int, int]:
        self._lib.gem_vdi_fsm_cursor_advance(
            ctypes.byref(cur), int(adv_x), int(adv_y), int(rem_x), int(rem_y)
        )
        return (
            int(self._lib.gem_vdi_fsm_cursor_x_px(ctypes.byref(cur))),
            int(self._lib.gem_vdi_fsm_cursor_y_px(ctypes.byref(cur))),
        )

    def fsm_cursor_px(self, cur: GemVdiFsmCursor) -> tuple[int, int]:
        return (
            int(self._lib.gem_vdi_fsm_cursor_x_px(ctypes.byref(cur))),
            int(self._lib.gem_vdi_fsm_cursor_y_px(ctypes.byref(cur))),
        )

    def fsm_conic_to_cubic(
        self,
        p0: tuple[float, float],
        pt: tuple[float, float],
        p2: tuple[float, float],
        sharp_sq: float,
    ) -> dict[str, Any] | None:
        out = GemVdiCubicBezier()
        ok = bool(
            self._lib.gem_vdi_fsm_conic_to_cubic(
                GemVdiVec2d(float(p0[0]), float(p0[1])),
                GemVdiVec2d(float(pt[0]), float(pt[1])),
                GemVdiVec2d(float(p2[0]), float(p2[1])),
                float(sharp_sq),
                ctypes.byref(out),
            )
        )
        if not ok:
            return None
        return {
            "p0": (float(out.p0.x), float(out.p0.y)),
            "c1": (float(out.c1.x), float(out.c1.y)),
            "c2": (float(out.c2.x), float(out.c2.y)),
            "p3": (float(out.p3.x), float(out.p3.y)),
            "sharpness": float(out.sharpness),
            "ratio_f": float(out.ratio_f),
            "struct": out,
        }

    def fsm_bez_segment_count(self, depth: int) -> int:
        return int(self._lib.gem_vdi_fsm_bez_segment_count(int(depth) & 0xFF))

    def fsm_bez_flag_words(self, n_vertices: int) -> int:
        return int(self._lib.gem_vdi_fsm_bez_flag_words(int(n_vertices)))

    def fsm_app_buff_bytes(self, nparagraphs: int) -> int:
        return int(self._lib.gem_vdi_fsm_app_buff_bytes(int(nparagraphs)))

    def fsm_vsl_width_snap(self, requested_width: int) -> int:
        return int(self._lib.gem_vdi_fsm_vsl_width_snap(int(requested_width)))

    def fsm_bez_flatten_cubic(
        self, curve: GemVdiCubicBezier | Mapping[str, Any], depth: int
    ) -> list[tuple[float, float]]:
        if isinstance(curve, GemVdiCubicBezier):
            cb = curve
        elif "struct" in curve and isinstance(curve["struct"], GemVdiCubicBezier):
            cb = curve["struct"]
        else:
            cb = GemVdiCubicBezier(
                p0=GemVdiVec2d(float(curve["p0"][0]), float(curve["p0"][1])),
                c1=GemVdiVec2d(float(curve["c1"][0]), float(curve["c1"][1])),
                c2=GemVdiVec2d(float(curve["c2"][0]), float(curve["c2"][1])),
                p3=GemVdiVec2d(float(curve["p3"][0]), float(curve["p3"][1])),
                sharpness=float(curve.get("sharpness", 0.0)),
                ratio_f=float(curve.get("ratio_f", 0.0)),
            )
        max_pts = self.fsm_bez_segment_count(depth) + 1
        pts = (GemVdiVec2d * max_pts)()
        n = int(self._lib.gem_vdi_fsm_bez_flatten_cubic(ctypes.byref(cb), int(depth) & 0xFF, pts, max_pts))
        return [(float(pts[i].x), float(pts[i].y)) for i in range(n)]

    def fsm_bez_fits_buffer(
        self, n_curves: int, depth: int, nparagraphs: int = GEM_VDI_DEFAULT_BEZ_PARAGRAPHS
    ) -> tuple[bool, int]:
        needed = ctypes.c_uint64(0)
        fits = bool(
            self._lib.gem_vdi_fsm_bez_fits_buffer(
                int(n_curves), int(depth) & 0xFF, int(nparagraphs), ctypes.byref(needed)
            )
        )
        return (fits, int(needed.value))

    def fsm_misc_cache_bytes(self, width: int, height: int) -> int:
        return int(self._lib.gem_vdi_fsm_misc_cache_bytes(int(width), int(height)))

    def nvdi_mfdb_wdwidth(self, fd_w: int) -> int:
        return int(self._lib.gem_vdi_nvdi_mfdb_wdwidth(int(fd_w)))

    def nvdi_rop2_u64(self, mode: int, src: int, dst: int) -> int:
        return int(self._lib.gem_vdi_nvdi_rop2_u64(int(mode) & 0xFF, int(src) & 0xFFFFFFFFFFFFFFFF, int(dst) & 0xFFFFFFFFFFFFFFFF))

    def nvdi_rop2_buffer(self, mode: int, src_words: Sequence[int], dst_words: Sequence[int]) -> list[int]:
        n = min(len(src_words), len(dst_words))
        if n == 0:
            return []
        s_arr = (ctypes.c_uint64 * n)(*[int(v) & 0xFFFFFFFFFFFFFFFF for v in src_words[:n]])
        d_arr = (ctypes.c_uint64 * n)(*[int(v) & 0xFFFFFFFFFFFFFFFF for v in dst_words[:n]])
        self._lib.gem_vdi_nvdi_rop2_buffer(int(mode) & 0xFF, s_arr, d_arr, n)
        return [int(d_arr[i]) for i in range(n)]

    def nvdi_vswr_pixel(self, mode: int, src: int, dst: int, fg: int) -> int:
        return int(self._lib.gem_vdi_nvdi_vswr_pixel(int(mode) & 0xFF, int(src), int(dst), int(fg)))

    def nvdi_vr_trnfm_interleaved_to_standard(
        self, src_words: Sequence[int], wdwidth: int, height: int, nplanes: int
    ) -> list[int]:
        n = int(wdwidth) * int(height) * int(nplanes)
        s_arr = (ctypes.c_uint16 * n)(*[int(v) & 0xFFFF for v in src_words[:n]])
        d_arr = (ctypes.c_uint16 * n)()
        if not self._lib.gem_vdi_nvdi_vr_trnfm_interleaved_to_standard(
            s_arr, d_arr, int(wdwidth), int(height), int(nplanes)
        ):
            raise ValueError("nvdi_vr_trnfm_interleaved_to_standard failed")
        return [int(d_arr[i]) for i in range(n)]

    def nvdi_vr_trnfm_standard_to_interleaved(
        self, src_words: Sequence[int], wdwidth: int, height: int, nplanes: int
    ) -> list[int]:
        n = int(wdwidth) * int(height) * int(nplanes)
        s_arr = (ctypes.c_uint16 * n)(*[int(v) & 0xFFFF for v in src_words[:n]])
        d_arr = (ctypes.c_uint16 * n)()
        if not self._lib.gem_vdi_nvdi_vr_trnfm_standard_to_interleaved(
            s_arr, d_arr, int(wdwidth), int(height), int(nplanes)
        ):
            raise ValueError("nvdi_vr_trnfm_standard_to_interleaved failed")
        return [int(d_arr[i]) for i in range(n)]

    def nvdi_interleaved_to_packed8(
        self, src_words: Sequence[int], width: int, height: int, nplanes: int
    ) -> bytes:
        wdwidth = self.nvdi_mfdb_wdwidth(width)
        n_src = wdwidth * int(height) * int(nplanes)
        n_dst = int(width) * int(height)
        s_arr = (ctypes.c_uint16 * n_src)(*[int(v) & 0xFFFF for v in src_words[:n_src]])
        d_arr = (ctypes.c_uint8 * n_dst)()
        if not self._lib.gem_vdi_nvdi_interleaved_to_packed8(
            s_arr, d_arr, int(width), int(height), int(nplanes)
        ):
            raise ValueError("nvdi_interleaved_to_packed8 failed")
        return bytes(d_arr)

    def nvdi_packed8_to_interleaved(
        self, src_bytes: bytes | Sequence[int], width: int, height: int, nplanes: int
    ) -> list[int]:
        wdwidth = self.nvdi_mfdb_wdwidth(width)
        n_src = int(width) * int(height)
        n_dst = wdwidth * int(height) * int(nplanes)
        s_arr = (ctypes.c_uint8 * n_src)(*[int(v) & 0xFF for v in src_bytes[:n_src]])
        d_arr = (ctypes.c_uint16 * n_dst)()
        if not self._lib.gem_vdi_nvdi_packed8_to_interleaved(
            s_arr, d_arr, int(width), int(height), int(nplanes)
        ):
            raise ValueError("nvdi_packed8_to_interleaved failed")
        return [int(d_arr[i]) for i in range(n_dst)]

    def nvdi_cache_total_bytes(
        self,
        attribut_bytes: int,
        bitmap_bytes: int,
        file_bytes: int,
        kerning_bytes: int,
        width_bytes: int,
    ) -> int:
        cfg = GemVdiNvdiCacheCfg(
            int(attribut_bytes), int(bitmap_bytes), int(file_bytes), int(kerning_bytes), int(width_bytes)
        )
        return int(self._lib.gem_vdi_nvdi_cache_total_bytes(ctypes.byref(cfg)))

    def nvdi_cache_meets_minimums(
        self,
        attribut_bytes: int,
        bitmap_bytes: int,
        file_bytes: int,
        kerning_bytes: int,
        width_bytes: int,
    ) -> bool:
        cfg = GemVdiNvdiCacheCfg(
            int(attribut_bytes), int(bitmap_bytes), int(file_bytes), int(kerning_bytes), int(width_bytes)
        )
        return bool(self._lib.gem_vdi_nvdi_cache_meets_minimums(ctypes.byref(cfg)))

    def nvdi_print_data_scale_bytes(self, base_bytes: int, base_dpi: int, target_dpi: int) -> int:
        return int(self._lib.gem_vdi_nvdi_print_data_scale_bytes(int(base_bytes), int(base_dpi), int(target_dpi)))

    def metacog_popcount_u64(self, x: int) -> int:
        return int(self._lib.gem_vdi_metacog_popcount_u64(int(x) & 0xFFFFFFFFFFFFFFFF))

    def metacog_bitmask_a_tau_u16(self, q_values: Sequence[int], tau_q: int) -> tuple[int, list[int]]:
        n = len(q_values)
        if n == 0:
            return (0, [])
        q_arr = (ctypes.c_uint16 * n)(*[int(v) & 0xFFFF for v in q_values])
        n_blocks = (n + 63) // 64
        m_arr = (ctypes.c_uint64 * n_blocks)()
        total = int(self._lib.gem_vdi_metacog_bitmask_a_tau_u16(q_arr, n, int(tau_q) & 0xFFFF, m_arr, n_blocks))
        return (total, [int(m_arr[i]) for i in range(n_blocks)])

    def metacog_bandpass_eval_q(
        self, q_values: Sequence[int], scale: int, tau_lo: int, tau_hi: int
    ) -> dict[str, Any]:
        n = len(q_values)
        q_arr = (ctypes.c_uint16 * max(1, n))(*[int(v) & 0xFFFF for v in q_values])
        res = GemVdiMetacogQResult()
        ok = bool(
            self._lib.gem_vdi_metacog_bandpass_eval_q(
                q_arr, n, int(scale), int(tau_lo) & 0xFFFF, int(tau_hi) & 0xFFFF, ctypes.byref(res)
            )
        )
        if not ok:
            raise ValueError("gem_vdi_metacog_bandpass_eval_q rejected inputs")
        return {
            "scale": int(res.scale),
            "n": int(res.n),
            "a_lo": int(res.a_lo),
            "a_hi": int(res.a_hi),
            "edge_band_count": int(res.edge_band_count),
            "k_id_sum_q": int(res.k_id_sum_q),
            "k_band_sum_q": int(res.k_band_sum_q),
            "m2_q": int(res.m2_q),
            "m2_per_term_q": int(res.m2_per_term_q),
            "m2_exact_num": int(res.m2_exact_num),
            "m4_scaled_q": int(res.m4_scaled_q),
            "markov_strict_ok": bool(res.markov_strict_ok),
            "constitutional": dict(GEM_VDI_CONSTITUTIONAL),
        }

    def metacog_stencil_aliasing_audit_q14(
        self, cov_q14: Sequence[int], eps_q14: int
    ) -> dict[str, Any]:
        n = len(cov_q14)
        c_arr = (ctypes.c_uint16 * max(1, n))(*[int(v) & 0xFFFF for v in cov_q14])
        audit = GemVdiStencilAliasingAudit()
        ok = bool(
            self._lib.gem_vdi_metacog_stencil_aliasing_audit_q14(
                c_arr, n, int(eps_q14) & 0xFFFF, ctypes.byref(audit)
            )
        )
        if not ok:
            raise ValueError("gem_vdi_metacog_stencil_aliasing_audit_q14 rejected inputs")
        return {
            "n_pixels": int(audit.n_pixels),
            "a_half": int(audit.a_half),
            "a_eps": int(audit.a_eps),
            "a_one_minus_eps": int(audit.a_one_minus_eps),
            "edge_band_pixels": int(audit.edge_band_pixels),
            "k_id_q14": int(audit.k_id_q14),
            "abs_area_err_q14": int(audit.abs_area_err_q14),
            "bound_rhs_q14": int(audit.bound_rhs_q14),
            "theorem6_holds": bool(audit.theorem6_holds),
            "constitutional": dict(GEM_VDI_CONSTITUTIONAL),
        }

    def load_gdos_font(self, source: Path | bytes) -> int:
        raw = source.read_bytes() if isinstance(source, Path) else bytes(source)
        buf = (ctypes.c_uint8 * len(raw)).from_buffer_copy(raw)
        fid = ctypes.c_uint16(0)
        rc = int(self._lib.gem_vdi_load_gdos_font(self._ctx, buf, len(raw), ctypes.byref(fid)))
        if rc != 0:
            raise ValueError(f"gem_vdi_load_gdos_font failed (rc={rc}; compressed flags=0x20 require pre-unpack)")
        self._font_buffers.append(buf)
        self._loaded_fonts.append({
            "font_id": int(fid.value),
            "size": len(raw),
            "source": str(source) if isinstance(source, Path) else "<memory>",
        })
        return int(fid.value)

    def list_fonts(self, handle: int) -> list[dict[str, Any]]:
        wo = self.vq_extnd(handle, 0)
        n = max(3, wo[10])
        out: list[dict[str, Any]] = []
        for idx in range(1, n + 1):
            fid, name = self.vqt_name(handle, idx)
            if fid > 0 and name:
                out.append({"index": idx, "font_id": fid, "name": name})
        return out

    def dispatch_pb(
        self,
        opcode: int,
        handle: int,
        *,
        ptsin: Sequence[int] = (),
        intin: Sequence[int] = (),
        sub_id: int = 0,
    ) -> dict[str, Any]:
        """Direct canonical Digital Research VDIPB dispatch."""
        contrl = (ctypes.c_int16 * 12)(
            int(opcode), len(ptsin) // 2, 0, len(intin), 0, int(sub_id), int(handle)
        )
        p_in = (ctypes.c_int16 * max(1, len(ptsin)))(*[int(v) for v in ptsin])
        i_in = (ctypes.c_int16 * max(1, len(intin)))(*[int(v) for v in intin])
        i_out = (ctypes.c_int16 * 64)()
        p_out = (ctypes.c_int16 * 64)()
        pb = _GemVdiPb(contrl=contrl, intin=i_in, ptsin=p_in, intout=i_out, ptsout=p_out, ptr1=None, ptr2=None)
        rc = int(self._lib.gem_vdi_dispatch(self._ctx, ctypes.byref(pb)))
        n_po = int(contrl[2])
        n_io = int(contrl[4])
        return {
            "status": rc,
            "handle": int(contrl[6]),
            "intout": [int(i_out[k]) for k in range(min(64, n_io))],
            "ptsout": [int(p_out[k]) for k in range(min(64, n_po * 2))],
        }

    def replay_metafile(self, handle: int, meta_bytes: bytes) -> int:
        buf = (ctypes.c_uint8 * len(meta_bytes)).from_buffer_copy(meta_bytes)
        recs = ctypes.c_uint32(0)
        rc = int(self._lib.gem_vdi_replay_metafile(self._ctx, handle, buf, len(meta_bytes), ctypes.byref(recs)))
        if rc != 0:
            raise ValueError(f"gem_vdi_replay_metafile failed with status {rc}")
        return int(recs.value)

    def blit_workstation(
        self,
        dst_handle: int,
        src_engine: "GemVdiEngine",
        src_handle: int,
        dst_x: int,
        dst_y: int,
        *,
        wr_mode: int = 3,
    ) -> None:
        """Blit another VDI raster workstation into dst_handle via C99 gem_vro_cpyfm (obeys active vs_clip)."""
        src_slot = src_engine._wks.get(src_handle)
        if src_slot is None or src_slot.fb_buf is None:
            return
        w, h = int(src_slot.width), int(src_slot.height)
        src_mfdb = _GemVdiMfdb(
            fd_addr=ctypes.addressof(src_slot.fb_buf),
            fd_w=w,
            fd_h=h,
            fd_wdwidth=(w + 15) >> 4,
            fd_stand=0,
            fd_nplanes=int(src_slot.nplanes),
            fd_r1=0,
            fd_r2=0,
            fd_r3=0,
        )
        dst_mfdb = _GemVdiMfdb(
            fd_addr=None,
            fd_w=0,
            fd_h=0,
            fd_wdwidth=0,
            fd_stand=0,
            fd_nplanes=0,
            fd_r1=0,
            fd_r2=0,
            fd_r3=0,
        )
        pxy = (ctypes.c_int16 * 8)(
            0, 0, w - 1, h - 1,
            int(dst_x), int(dst_y), int(dst_x) + w - 1, int(dst_y) + h - 1,
        )
        self._lib.gem_vro_cpyfm(
            self._ctx, int(dst_handle), int(wr_mode), pxy, ctypes.byref(src_mfdb), ctypes.byref(dst_mfdb)
        )

    def get_stats(self, handle: int) -> dict[str, int]:
        ops, spans, px, clips = ctypes.c_uint64(), ctypes.c_uint64(), ctypes.c_uint64(), ctypes.c_uint64()
        rc = int(
            self._lib.gem_vdi_get_stats(
                self._ctx, handle, ctypes.byref(ops), ctypes.byref(spans), ctypes.byref(px), ctypes.byref(clips)
            )
        )
        if rc != 0:
            raise RuntimeError(f"gem_vdi_get_stats failed: {rc}")
        return {
            "opcodes_executed": int(ops.value),
            "spans_drawn": int(spans.value),
            "pixels_drawn": int(px.value),
            "clipped_rejects": int(clips.value),
        }

    def framebuffer_bytes(self, handle: int) -> bytes:
        slot = self._wks[handle]
        if slot.fb_buf is None:
            return b""
        return ctypes.string_at(ctypes.addressof(slot.fb_buf), ctypes.sizeof(slot.fb_buf))

    def framebuffer_sha384(self, handle: int) -> str:
        return hashlib.sha384(self.framebuffer_bytes(handle)).hexdigest()

    def to_cairo_surface(self, handle: int) -> cairo.ImageSurface:
        """Convert ARGB32 or 1-bit Monochrome framebuffer into a Cairo ARGB32 surface."""
        slot = self._wks[handle]
        if slot.fb_buf is None:
            raise ValueError(f"Workstation {handle} has no raster framebuffer attached")
        if slot.nplanes == 32:
            raw = bytearray(slot.fb_buf)
            return cairo.ImageSurface.create_for_data(
                raw, cairo.FORMAT_ARGB32, slot.width, slot.height, slot.width * 4
            )
        # 1-bit Monochrome Printer preview: prefer zero-heap C99 kernel, fallback to 256-entry LUT.
        w = slot.width
        h = slot.height
        row_px_bytes = w * 4
        raster_lib = _get_scan_raster_lib()
        if raster_lib is not None:
            out = bytearray(h * row_px_bytes)
            dst_ptr = (ctypes.c_uint8 * len(out)).from_buffer(out)
            raster_lib.dri_vdi_mono1_to_bgra32(
                ctypes.byref(slot.fb_buf),
                dst_ptr,
                int(w),
                int(h),
                0xFF141414,  # _MONO_INK_BGRA (LE)
                0xFFFAF7F4,  # _MONO_PAPER_BGRA (LE)
            )
            return cairo.ImageSurface.create_for_data(
                out, cairo.FORMAT_ARGB32, w, h, row_px_bytes
            )
        wd = (w + 15) >> 4
        lut = _MONO_BYTE_LUT
        raw_words = bytes(slot.fb_buf)
        # Each C uint16_t in little-endian memory stores bits 7..0 in byte0 and bits 15..8 in byte1;
        # bit 15 is pixel 0 (MSB of high byte byte1), bit 8 is pixel 7, bit 7 is pixel 8 (MSB of byte0).
        full_words = w >> 4
        rem_px = w & 15
        out = bytearray(h * row_px_bytes)
        word_row_bytes = wd * 2
        for y in range(h):
            wbase = y * word_row_bytes
            obase = y * row_px_bytes
            chunks: list[bytes] = []
            for wx in range(full_words):
                off = wbase + wx * 2
                chunks.append(lut[raw_words[off + 1]])
                chunks.append(lut[raw_words[off]])
            if rem_px:
                off = wbase + full_words * 2
                tail = lut[raw_words[off + 1]] + lut[raw_words[off]]
                chunks.append(tail[: rem_px * 4])
            out[obase : obase + row_px_bytes] = b"".join(chunks)
        return cairo.ImageSurface.create_for_data(
            out, cairo.FORMAT_ARGB32, w, h, row_px_bytes
        )


# ===========================================================================
# Replayable Command-List Model (Multi-Level Undo/Redo + Cross-Backend Replay)
# ===========================================================================


def discover_uncompressed_gdos_fonts(*, force_rescan: bool = False) -> list[Path]:
    """Find available uncompressed GDOS .VGA/.EGA/.FNT fonts on local research mounts (cached)."""
    global _GDOS_FONTS_CACHE
    if _GDOS_FONTS_CACHE is not None and not force_rescan:
        return list(_GDOS_FONTS_CACHE)
    found: list[Path] = []
    for base in DEFAULT_GDOS_FONT_DIRS:
        if not base.is_dir():
            continue
        for p in sorted(base.glob("*")):
            if p.suffix.lower() not in (".vga", ".ega", ".fnt", ".cga") or not p.is_file():
                continue
            try:
                with p.open("rb") as fh:
                    raw = fh.read(88)
                if len(raw) >= 88:
                    flags = int.from_bytes(raw[66:68], "little")
                    f0 = int.from_bytes(raw[36:38], "little")
                    f1 = int.from_bytes(raw[38:40], "little")
                    if f0 <= f1 <= 512 and not (flags & 0x20):
                        found.append(p)
            except OSError:
                continue
    _GDOS_FONTS_CACHE = found
    return list(found)


class VdiCommandList:
    """Ordered, serializable GEM VDI command list with multi-level Undo/Redo."""

    def __init__(self, commands: Sequence[Mapping[str, Any]] | None = None) -> None:
        self._commands: list[dict[str, Any]] = [dict(c) for c in (commands or ())]
        self._undo_stack: list[list[dict[str, Any]]] = []
        self._redo_stack: list[list[dict[str, Any]]] = []

    @property
    def commands(self) -> list[dict[str, Any]]:
        return [dict(c) for c in self._commands]

    def __len__(self) -> int:
        return len(self._commands)

    def _snapshot(self) -> None:
        self._undo_stack.append([dict(c) for c in self._commands])
        if len(self._undo_stack) > 64:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def append(self, cmd: Mapping[str, Any]) -> None:
        self._snapshot()
        self._commands.append(dict(cmd))

    def replace_all(self, commands: Sequence[Mapping[str, Any]]) -> None:
        self._snapshot()
        self._commands = [dict(c) for c in commands]

    def delete_at(self, idx: int) -> None:
        if 0 <= idx < len(self._commands):
            self._snapshot()
            self._commands.pop(idx)

    def clear(self) -> None:
        if self._commands:
            self._snapshot()
            self._commands.clear()

    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    def can_redo(self) -> bool:
        return bool(self._redo_stack)

    def undo(self) -> bool:
        if not self._undo_stack:
            return False
        self._redo_stack.append([dict(c) for c in self._commands])
        self._commands = self._undo_stack.pop()
        return True

    def redo(self) -> bool:
        if not self._redo_stack:
            return False
        self._undo_stack.append([dict(c) for c in self._commands])
        self._commands = self._redo_stack.pop()
        return True

    def to_json(self) -> str:
        return json.dumps(
            {"contract": GEM_VDI_CONTRACT, "commands": self._commands},
            indent=2,
            sort_keys=False,
        )

    @classmethod
    def from_json(cls, text: str) -> "VdiCommandList":
        payload = json.loads(text)
        cmds = payload.get("commands", []) if isinstance(payload, dict) else payload
        return cls(cmds)

    def execute_on(
        self,
        engine: GemVdiEngine,
        handle: int,
        *,
        max_step: int | None = None,
    ) -> int:
        """Replay command list deterministically into any opened VDI workstation."""
        limit = len(self._commands) if max_step is None else max(0, min(max_step, len(self._commands)))
        executed = 0
        for cmd in self._commands[:limit]:
            op = str(cmd.get("op", ""))
            if op == "v_clrwk":
                engine.v_clrwk(handle)
            elif op == "vs_clip":
                engine.vs_clip(
                    handle,
                    bool(cmd.get("enabled", True)),
                    int(cmd.get("x0", 0)), int(cmd.get("y0", 0)),
                    int(cmd.get("x1", 0)), int(cmd.get("y1", 0)),
                )
            elif op == "vswr_mode":
                engine.vswr_mode(handle, int(cmd.get("mode", VDI_MD_REPLACE)))
            elif op == "vs_color":
                engine.vs_color(
                    handle, int(cmd["index"]), int(cmd["r"]), int(cmd["g"]), int(cmd["b"])
                )
            elif op == "vsl_type":
                engine.vsl_type(handle, int(cmd.get("style", 1)))
            elif op == "vsl_udsty":
                engine.vsl_udsty(handle, int(cmd.get("pattern", 0xFFFF)))
            elif op == "vsl_width":
                engine.vsl_width(handle, int(cmd.get("width", 1)))
            elif op == "vsl_color":
                engine.vsl_color(handle, int(cmd.get("color", 1)))
            elif op == "vsl_ends":
                engine.vsl_ends(handle, int(cmd.get("beg", 0)), int(cmd.get("end", 0)))
            elif op == "vsm_type":
                engine.vsm_type(handle, int(cmd.get("type", 3)))
            elif op == "vsm_height":
                engine.vsm_height(handle, int(cmd.get("height", 8)))
            elif op == "vsm_color":
                engine.vsm_color(handle, int(cmd.get("color", 1)))
            elif op == "vsf_interior":
                engine.vsf_interior(handle, int(cmd.get("interior", VDI_FIS_SOLID)))
            elif op == "vsf_style":
                engine.vsf_style(handle, int(cmd.get("style", 1)))
            elif op == "vsf_color":
                engine.vsf_color(handle, int(cmd.get("color", 1)))
            elif op == "vsf_perimeter":
                engine.vsf_perimeter(handle, int(cmd.get("vis", 1)))
            elif op == "vsf_udpat":
                engine.vsf_udpat(handle, cmd.get("rows", [0xAA55] * 16))
            elif op == "vst_font":
                engine.vst_font(handle, int(cmd.get("font", 1)))
            elif op == "vst_color":
                engine.vst_color(handle, int(cmd.get("color", 1)))
            elif op == "vst_height":
                engine.vst_height(handle, int(cmd.get("height", 8)))
            elif op == "vst_rotation":
                engine.vst_rotation(handle, int(cmd.get("angle", 0)))
            elif op == "vst_effects":
                engine.vst_effects(handle, int(cmd.get("effects", 0)))
            elif op == "vst_alignment":
                engine.vst_alignment(handle, int(cmd.get("hor", 0)), int(cmd.get("vert", 0)))
            elif op == "v_pline":
                engine.v_pline(handle, [(int(p[0]), int(p[1])) for p in cmd.get("points", [])])
            elif op == "v_pmarker":
                engine.v_pmarker(handle, [(int(p[0]), int(p[1])) for p in cmd.get("points", [])])
            elif op == "v_fillarea":
                engine.v_fillarea(handle, [(int(p[0]), int(p[1])) for p in cmd.get("points", [])])
            elif op == "vr_recfl":
                engine.vr_recfl(handle, int(cmd["x0"]), int(cmd["y0"]), int(cmd["x1"]), int(cmd["y1"]))
            elif op == "v_bar":
                engine.v_bar(handle, int(cmd["x0"]), int(cmd["y0"]), int(cmd["x1"]), int(cmd["y1"]))
            elif op == "v_rbox":
                engine.v_rbox(handle, int(cmd["x0"]), int(cmd["y0"]), int(cmd["x1"]), int(cmd["y1"]))
            elif op == "v_rfbox":
                engine.v_rfbox(handle, int(cmd["x0"]), int(cmd["y0"]), int(cmd["x1"]), int(cmd["y1"]))
            elif op == "v_circle":
                engine.v_circle(handle, int(cmd["xc"]), int(cmd["yc"]), int(cmd["r"]))
            elif op == "v_ellipse":
                engine.v_ellipse(handle, int(cmd["xc"]), int(cmd["yc"]), int(cmd["xrad"]), int(cmd["yrad"]))
            elif op == "v_arc":
                engine.v_arc(handle, int(cmd["xc"]), int(cmd["yc"]), int(cmd["r"]), int(cmd["sang"]), int(cmd["eang"]))
            elif op == "v_pieslice":
                engine.v_pieslice(handle, int(cmd["xc"]), int(cmd["yc"]), int(cmd["r"]), int(cmd["sang"]), int(cmd["eang"]))
            elif op == "v_ellarc":
                engine.v_ellarc(
                    handle, int(cmd["xc"]), int(cmd["yc"]), int(cmd["xrad"]), int(cmd["yrad"]),
                    int(cmd["sang"]), int(cmd["eang"])
                )
            elif op == "v_ellpie":
                engine.v_ellpie(
                    handle, int(cmd["xc"]), int(cmd["yc"]), int(cmd["xrad"]), int(cmd["yrad"]),
                    int(cmd["sang"]), int(cmd["eang"])
                )
            elif op == "v_gtext":
                raw_hex = cmd.get("raw_hex")
                payload: str | bytes = bytes.fromhex(str(raw_hex)) if raw_hex else str(cmd.get("text", ""))
                engine.v_gtext(handle, int(cmd["x"]), int(cmd["y"]), payload)
            elif op == "v_gtext_unicode":
                bfid = cmd.get("base_font_id")
                engine.v_gtext_unicode(
                    handle,
                    int(cmd["x"]),
                    int(cmd["y"]),
                    str(cmd.get("text", "")),
                    base_font_id=int(bfid) if bfid is not None else None,
                    dialect=str(cmd["dialect"]) if "dialect" in cmd else None,
                )
            elif op == "v_justified":
                raw_hex = cmd.get("raw_hex")
                payload_j: str | bytes = bytes.fromhex(str(raw_hex)) if raw_hex else str(cmd.get("text", ""))
                engine.v_justified(
                    handle, int(cmd["x"]), int(cmd["y"]), payload_j,
                    int(cmd.get("length", 120)), int(cmd.get("word_space", 1)), int(cmd.get("char_space", 0))
                )
            elif op == "v_contourfill":
                engine.v_contourfill(handle, int(cmd["x"]), int(cmd["y"]), int(cmd.get("index", -1)))
            elif op == "v_bez":
                engine.v_bez(
                    handle, [(int(p[0]), int(p[1])) for p in cmd.get("points", [])],
                    [int(b) for b in cmd.get("bezarr", [])], filled=False
                )
            elif op == "v_bez_fill":
                engine.v_bez(
                    handle, [(int(p[0]), int(p[1])) for p in cmd.get("points", [])],
                    [int(b) for b in cmd.get("bezarr", [])], filled=True
                )
            executed += 1
        return executed

    def render_all_backends(
        self,
        width: int = 640,
        height: int = 440,
        *,
        max_step: int | None = None,
        gdos_fonts: Sequence[Path] = (),
        enable_charset_fonts: bool = False,
    ) -> dict[str, Any]:
        """Execute command list across Screen ARGB32, 1-bit Printer, .GEM Metafile,
        Metafile-Replay Verification, and SVG 1.1 Vector drivers."""
        eng = GemVdiEngine()
        if enable_charset_fonts:
            eng.register_charset_fonts()
        loaded_font_ids: list[int] = []
        for fp in gdos_fonts:
            try:
                loaded_font_ids.append(eng.load_gdos_font(fp))
            except (OSError, ValueError):
                pass

        # 1. Screen ARGB32
        wk_fb = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, width, height)
        executed = self.execute_on(eng, wk_fb.handle, max_step=max_step)
        fb_surface = eng.to_cairo_surface(wk_fb.handle)
        fb_sha384 = eng.framebuffer_sha384(wk_fb.handle)
        fb_stats = eng.get_stats(wk_fb.handle)
        work_out_std = eng.vq_extnd(wk_fb.handle, 0)
        work_out_ext = eng.vq_extnd(wk_fb.handle, 1)
        fonts = eng.list_fonts(wk_fb.handle)
        eng.close_workstation(wk_fb.handle)

        # 2. 1-bit Monochrome Printer
        wk_prn = eng.open_workstation(VDI_DEV_PRINTER_MONO1, width, height)
        self.execute_on(eng, wk_prn.handle, max_step=max_step)
        prn_surface = eng.to_cairo_surface(wk_prn.handle)
        prn_sha384 = eng.framebuffer_sha384(wk_prn.handle)
        eng.close_workstation(wk_prn.handle)

        # 3. Binary 0xFFFF v400 .GEM Metafile
        wk_meta = eng.open_workstation(VDI_DEV_METAFILE_GEM, width, height)
        self.execute_on(eng, wk_meta.handle, max_step=max_step)
        meta_bytes = eng.close_workstation(wk_meta.handle)
        meta_sha384 = hashlib.sha384(meta_bytes).hexdigest()

        # 4. Metafile Replay Parity Check into fresh ARGB32 FB
        wk_rep = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, width, height)
        replayed_records = eng.replay_metafile(wk_rep.handle, meta_bytes)
        replay_sha384 = eng.framebuffer_sha384(wk_rep.handle)
        eng.close_workstation(wk_rep.handle)

        # 5. Lossless SVG 1.1 Vector Driver
        wk_svg = eng.open_workstation(VDI_DEV_SVG_VECTOR, width, height)
        self.execute_on(eng, wk_svg.handle, max_step=max_step)
        svg_bytes = eng.close_workstation(wk_svg.handle)
        svg_text = svg_bytes.decode("utf-8", "replace")
        svg_sha384 = hashlib.sha384(svg_bytes).hexdigest()

        return {
            "contract": GEM_VDI_CONTRACT,
            "constitutional": dict(GEM_VDI_CONSTITUTIONAL),
            "width": width,
            "height": height,
            "commands_executed": executed,
            "commands_total": len(self._commands),
            "fb_surface": fb_surface,
            "fb_sha384": fb_sha384,
            "fb_stats": fb_stats,
            "prn_surface": prn_surface,
            "prn_sha384": prn_sha384,
            "meta_bytes": meta_bytes,
            "meta_sha384": meta_sha384,
            "meta_replayed_records": replayed_records,
            "meta_replay_sha384": replay_sha384,
            "meta_replay_bit_exact": (fb_sha384 == replay_sha384),
            "svg_text": svg_text,
            "svg_sha384": svg_sha384,
            "work_out_std": work_out_std,
            "work_out_ext": work_out_ext,
            "fonts": fonts,
            "loaded_gdos_font_ids": loaded_font_ids,
        }


# ===========================================================================
# Curated Presets for GEM VDI Studio & CLI Proofs
# ===========================================================================


def build_preset_commands(name: str = "dri_showcase") -> list[dict[str, Any]]:
    """Return a clean-room GEM VDI command list preset (640x440 RC canvas)."""
    if name == "halbwachs_schematic":
        # Monochrome #111111 on #FFFFFF Halbwachs (1993) verification wrapper P'
        return [
            {"op": "vs_color", "index": 0, "r": 1000, "g": 1000, "b": 1000},
            {"op": "vs_color", "index": 1, "r": 67, "g": 67, "b": 67},
            {"op": "v_clrwk"},
            {"op": "vswr_mode", "mode": VDI_MD_REPLACE},
            {"op": "vst_color", "color": 1},
            {"op": "vst_height", "height": 16},
            {"op": "vst_effects", "effects": VDI_TF_THICKENED},
            {"op": "v_gtext", "x": 36, "y": 36, "text": "GEM VDI SYNCHRONOUS VERIFICATION WRAPPER P'"},
            {"op": "vst_effects", "effects": 0},
            {"op": "vst_height", "height": 8},
            # Dashed outer verification wrapper P'
            {"op": "vsl_color", "color": 1},
            {"op": "vsl_type", "style": 5},
            {"op": "vsl_width", "width": 1},
            {"op": "v_pline", "points": [[44, 68], [596, 68], [596, 368], [44, 368], [44, 68]]},
            {"op": "v_gtext", "x": 54, "y": 84, "text": "P' (BOUNDED ZERO-HEAP VDI KERNEL)"},
            # Solid P module box
            {"op": "vsl_type", "style": 1},
            {"op": "vsf_interior", "interior": VDI_FIS_HOLLOW},
            {"op": "vsf_color", "color": 1},
            {"op": "v_bar", "x0": 78, "y0": 130, "x1": 254, "y1": 230},
            {"op": "v_gtext", "x": 96, "y": 176, "text": "P: VDIPB DISPATCH"},
            {"op": "v_gtext", "x": 94, "y": 196, "text": "contrl/intin/ptsin"},
            # Solid B observer module box
            {"op": "v_bar", "x0": 374, "y0": 130, "x1": 566, "y1": 230},
            {"op": "v_gtext", "x": 402, "y": 176, "text": "B: CLIP + VTABLE"},
            {"op": "v_gtext", "x": 388, "y": 196, "text": "FB | MONO | GEM | SVG"},
            # State circles below
            {"op": "v_circle", "xc": 166, "yc": 304, "r": 28},
            {"op": "v_gtext", "x": 158, "y": 308, "text": "S0"},
            {"op": "v_circle", "xc": 470, "yc": 304, "r": 28},
            {"op": "v_gtext", "x": 462, "y": 308, "text": "S1"},
            # Directed signal arrows
            {"op": "vsl_width", "width": 1},
            {"op": "vsl_ends", "beg": VDI_LE_SQUARED, "end": VDI_LE_ARROWED},
            {"op": "v_pline", "points": [[254, 180], [372, 180]]},
            {"op": "v_gtext", "x": 270, "y": 168, "text": "OP? / SPAN!"},
            {"op": "v_pline", "points": [[194, 304], [440, 304]]},
            {"op": "v_gtext", "x": 262, "y": 294, "text": "vs_clip? / OK!"},
            {"op": "vsl_ends", "beg": VDI_LE_SQUARED, "end": VDI_LE_SQUARED},
            {"op": "v_gtext", "x": 44, "y": 404, "text": "INVARIANT: nm -u == 0 | 0 heap | 0 OOB writes | bit-exact metafile replay"},
        ]

    if name == "font_and_effects":
        return [
            {"op": "vs_color", "index": 0, "r": 960, "g": 968, "b": 980},
            {"op": "vs_color", "index": 1, "r": 65, "g": 75, "b": 98},
            {"op": "vs_color", "index": 4, "r": 149, "g": 420, "b": 922},
            {"op": "vs_color", "index": 7, "r": 859, "g": 220, "b": 620},
            {"op": "v_clrwk"},
            {"op": "vsf_interior", "interior": VDI_FIS_SOLID},
            {"op": "vsf_color", "color": 4},
            {"op": "vsf_perimeter", "vis": 0},
            {"op": "v_bar", "x0": 0, "y0": 0, "x1": 639, "y1": 44},
            {"op": "vswr_mode", "mode": VDI_MD_TRANS},
            {"op": "vst_color", "color": 0},
            {"op": "vst_height", "height": 16},
            {"op": "vst_effects", "effects": VDI_TF_THICKENED},
            {"op": "v_gtext", "x": 20, "y": 28, "text": "GDOS BITMAP FONT STRIKES & VST_EFFECTS"},
            {"op": "vst_effects", "effects": 0},
            {"op": "vst_color", "color": 1},
            {"op": "vst_height", "height": 6},
            {"op": "v_gtext", "x": 24, "y": 74, "text": "6x6 GEM MINI: ABCDEFGHIJKLMNOPQRSTUVWXYZ 0123456789 !@#$%^&*()"},
            {"op": "vst_height", "height": 8},
            {"op": "v_gtext", "x": 24, "y": 102, "text": "8x8 GEM SYSTEM: The quick brown fox jumps over 1985 VDI."},
            {"op": "vst_height", "height": 16},
            {"op": "v_gtext", "x": 24, "y": 138, "text": "8x16 GEM HIGH-RES: Nuclide Research |||"},
            {"op": "vst_effects", "effects": VDI_TF_THICKENED},
            {"op": "v_gtext", "x": 24, "y": 172, "text": "THICKENED (BOLD 0x01)"},
            {"op": "vst_effects", "effects": VDI_TF_LIGHT},
            {"op": "v_gtext", "x": 24, "y": 204, "text": "LIGHT 50% MASK (0x02)"},
            {"op": "vst_effects", "effects": VDI_TF_SKEWED},
            {"op": "v_gtext", "x": 24, "y": 236, "text": "SKEWED ITALIC (0x04)"},
            {"op": "vst_effects", "effects": VDI_TF_UNDERLINED},
            {"op": "v_gtext", "x": 24, "y": 268, "text": "UNDERLINED BASELINE (0x08)"},
            {"op": "vst_effects", "effects": VDI_TF_OUTLINED},
            {"op": "vst_color", "color": 7},
            {"op": "v_gtext", "x": 24, "y": 304, "text": "OUTLINED 4-NEIGHBOR (0x10)"},
            {"op": "vst_effects", "effects": 0},
            {"op": "vst_color", "color": 4},
            {"op": "vst_height", "height": 8},
            {"op": "v_justified", "x": 24, "y": 344, "text": "JUSTIFIED TEXT ACROSS 440 PIXELS VIA V_JUSTIFIED", "length": 440, "word_space": 1, "char_space": 0},
            {"op": "vst_rotation", "angle": 900},
            {"op": "vst_height", "height": 16},
            {"op": "vst_color", "color": 7},
            {"op": "v_gtext", "x": 598, "y": 334, "text": "ROTATED 90 DEG"},
            {"op": "vst_rotation", "angle": 0},
            # 4 Writing Modes demo strip at bottom
            {"op": "vswr_mode", "mode": VDI_MD_REPLACE},
            {"op": "vsf_interior", "interior": VDI_FIS_HATCH},
            {"op": "vsf_style", "style": 5},
            {"op": "vsf_color", "color": 4},
            {"op": "vsf_perimeter", "vis": 1},
            {"op": "v_bar", "x0": 24, "y0": 368, "x1": 154, "y1": 418},
            {"op": "vswr_mode", "mode": VDI_MD_TRANS},
            {"op": "v_bar", "x0": 170, "y0": 368, "x1": 300, "y1": 418},
            {"op": "vswr_mode", "mode": VDI_MD_XOR},
            {"op": "v_bar", "x0": 316, "y0": 368, "x1": 446, "y1": 418},
            {"op": "vswr_mode", "mode": VDI_MD_ERASE},
            {"op": "v_bar", "x0": 462, "y0": 368, "x1": 592, "y1": 418},
            {"op": "vswr_mode", "mode": VDI_MD_REPLACE},
        ]

    if name == "contour_and_bezier":
        return [
            {"op": "vs_color", "index": 0, "r": 55, "g": 62, "b": 82},
            {"op": "vs_color", "index": 1, "r": 940, "g": 955, "b": 980},
            {"op": "vs_color", "index": 4, "r": 180, "g": 520, "b": 1000},
            {"op": "vs_color", "index": 7, "r": 940, "g": 280, "b": 660},
            {"op": "v_clrwk"},
            {"op": "vswr_mode", "mode": VDI_MD_TRANS},
            {"op": "vst_color", "color": 1},
            {"op": "vst_height", "height": 16},
            {"op": "vst_effects", "effects": VDI_TF_THICKENED},
            {"op": "v_gtext", "x": 22, "y": 30, "text": "VDI 5 CUBIC BEZIERS, CLIPPING & CONTOUR FILL"},
            {"op": "vst_effects", "effects": 0},
            # Clipped viewport box
            {"op": "vsl_color", "color": 4},
            {"op": "vsl_type", "style": 5},
            {"op": "v_rbox", "x0": 24, "y0": 54, "x1": 310, "y1": 244},
            {"op": "vs_clip", "enabled": True, "x0": 28, "y0": 58, "x1": 306, "y1": 240},
            {"op": "vsf_interior", "interior": VDI_FIS_HATCH},
            {"op": "vsf_style", "style": 6},
            {"op": "vsf_color", "color": 7},
            {"op": "vsf_perimeter", "vis": 1},
            {"op": "v_circle", "xc": 168, "yc": 150, "r": 115},
            {"op": "vs_clip", "enabled": False, "x0": 0, "y0": 0, "x1": 639, "y1": 439},
            # Closed rounded box filled by v_contourfill
            {"op": "vsl_type", "style": 1},
            {"op": "vsl_color", "color": 1},
            {"op": "v_rbox", "x0": 340, "y0": 54, "x1": 612, "y1": 244},
            {"op": "vsf_interior", "interior": VDI_FIS_PATTERN},
            {"op": "vsf_style", "style": 10},
            {"op": "vsf_color", "color": 4},
            {"op": "v_contourfill", "x": 476, "y": 148, "index": 1},
            # VDI 5 Cubic Bezier ribbons across bottom
            {"op": "vsl_width", "width": 3},
            {"op": "vsl_color", "color": 7},
            {"op": "v_bez", "points": [[28, 350], [130, 266], [240, 392], [350, 316], [460, 266], [540, 390], [612, 308]], "bezarr": [1, 0, 0, 1, 0, 0, 0]},
            {"op": "vsl_width", "width": 1},
            {"op": "vsm_type", "type": 4},
            {"op": "vsm_height", "height": 8},
            {"op": "vsm_color", "color": 1},
            {"op": "v_pmarker", "points": [[28, 350], [130, 266], [240, 392], [350, 316], [460, 266], [540, 390], [612, 308]]},
            {"op": "vst_height", "height": 8},
            {"op": "v_gtext", "x": 28, "y": 424, "text": "Q24.8 DE CASTELJAU SUBDIVISION + ITERATIVE SPAN-STACK CONTOUR FILL"},
        ]

    # Default: "dri_showcase" - Full Nuclide Obsidian + Rule-of-3 Blue/Black/Pink VDI 3.1 Plate
    return [
        {"op": "vs_color", "index": 0, "r": 43, "g": 43, "b": 51},      # #0B0B0D Obsidian
        {"op": "vs_color", "index": 1, "r": 945, "g": 955, "b": 975},   # Crisp Ivory Ink
        {"op": "vs_color", "index": 4, "r": 149, "g": 470, "b": 960},   # Optical Blue
        {"op": "vs_color", "index": 7, "r": 925, "g": 240, "b": 605},   # Optical Pink
        {"op": "vs_color", "index": 8, "r": 120, "g": 130, "b": 160},   # Slate Frame
        {"op": "v_clrwk"},
        # Title bar strip
        {"op": "vsf_interior", "interior": VDI_FIS_SOLID},
        {"op": "vsf_color", "color": 8},
        {"op": "vsf_perimeter", "vis": 0},
        {"op": "v_bar", "x0": 0, "y0": 0, "x1": 639, "y1": 42},
        {"op": "vswr_mode", "mode": VDI_MD_TRANS},
        {"op": "vst_color", "color": 1},
        {"op": "vst_height", "height": 16},
        {"op": "vst_effects", "effects": VDI_TF_THICKENED},
        {"op": "v_gtext", "x": 18, "y": 28, "text": "NUCLIDE RESEARCH |||  GEM VDI 3.1 ENGINE"},
        {"op": "vst_effects", "effects": 0},
        # Three optical accent bars
        {"op": "vsf_color", "color": 4},
        {"op": "vr_recfl", "x0": 560, "y0": 10, "x1": 574, "y1": 32},
        {"op": "vsf_color", "color": 1},
        {"op": "vr_recfl", "x0": 582, "y0": 10, "x1": 596, "y1": 32},
        {"op": "vsf_color", "color": 7},
        {"op": "vr_recfl", "x0": 604, "y0": 10, "x1": 618, "y1": 32},
        # Card 1: Hatched Polygon (v_fillarea)
        {"op": "vsl_color", "color": 8},
        {"op": "v_rbox", "x0": 16, "y0": 56, "x1": 212, "y1": 220},
        {"op": "vsf_interior", "interior": VDI_FIS_HATCH},
        {"op": "vsf_style", "style": 5},
        {"op": "vsf_color", "color": 4},
        {"op": "vsf_perimeter", "vis": 1},
        {"op": "v_fillarea", "points": [[42, 86], [186, 94], [172, 186], [112, 150], [52, 194]]},
        {"op": "vst_height", "height": 8},
        {"op": "v_gtext", "x": 28, "y": 210, "text": "v_fillarea + HATCH 5"},
        # Card 2: Pie & Elliptical Arc GDPs
        {"op": "v_rbox", "x0": 224, "y0": 56, "x1": 418, "y1": 220},
        {"op": "vsf_interior", "interior": VDI_FIS_SOLID},
        {"op": "vsf_color", "color": 7},
        {"op": "v_pieslice", "xc": 320, "yc": 134, "r": 54, "sang": 250, "eang": 1550},
        {"op": "vsf_interior", "interior": VDI_FIS_PATTERN},
        {"op": "vsf_style", "style": 6},
        {"op": "vsf_color", "color": 4},
        {"op": "v_pieslice", "xc": 320, "yc": 134, "r": 54, "sang": 1650, "eang": 3500},
        {"op": "vsl_color", "color": 1},
        {"op": "v_arc", "xc": 320, "yc": 134, "r": 62, "sang": 200, "eang": 3400},
        {"op": "v_gtext", "x": 236, "y": 210, "text": "v_pieslice + v_arc"},
        # Card 3: Patterned Rounded Box + Ellipse
        {"op": "vsl_color", "color": 8},
        {"op": "v_rbox", "x0": 430, "y0": 56, "x1": 624, "y1": 220},
        {"op": "vsf_interior", "interior": VDI_FIS_PATTERN},
        {"op": "vsf_style", "style": 10},
        {"op": "vsf_color", "color": 4},
        {"op": "v_rfbox", "x0": 452, "y0": 76, "x1": 602, "y1": 132},
        {"op": "vsf_interior", "interior": VDI_FIS_HATCH},
        {"op": "vsf_style", "style": 1},
        {"op": "vsf_color", "color": 7},
        {"op": "v_ellipse", "xc": 527, "yc": 168, "xrad": 64, "yrad": 24},
        {"op": "v_gtext", "x": 442, "y": 210, "text": "v_rfbox + v_ellipse"},
        # Bottom Deck: VDI 5 Cubic Bezier + Polymarkers + Arrowed Polyline
        {"op": "vsl_color", "color": 8},
        {"op": "v_rbox", "x0": 16, "y0": 234, "x1": 624, "y1": 424},
        {"op": "vsl_color", "color": 7},
        {"op": "vsl_width", "width": 3},
        {"op": "v_bez", "points": [[40, 340], [150, 246], [270, 412], [380, 310], [490, 250], [560, 380], [600, 286]], "bezarr": [1, 0, 0, 1, 0, 0, 0]},
        {"op": "vsl_width", "width": 1},
        {"op": "vsl_color", "color": 4},
        {"op": "vsl_type", "style": 4},
        {"op": "vsl_ends", "beg": VDI_LE_SQUARED, "end": VDI_LE_ARROWED},
        {"op": "v_pline", "points": [[40, 384], [590, 384]]},
        {"op": "vsl_type", "style": 1},
        {"op": "vsl_ends", "beg": VDI_LE_SQUARED, "end": VDI_LE_SQUARED},
        {"op": "vsm_type", "type": 6},
        {"op": "vsm_height", "height": 10},
        {"op": "vsm_color", "color": 1},
        {"op": "v_pmarker", "points": [[40, 340], [380, 310], [600, 286]]},
        {"op": "vst_color", "color": 1},
        {"op": "v_gtext", "x": 36, "y": 412, "text": "DRIVERS: [1] ARGB32 FB | [21] 1-BIT MONO | [31] .GEM v400 | [41] SVG 1.1"},
    ]


VDI_STUDIO_PRESETS: dict[str, str] = {
    "dri_showcase": "GEM VDI 3.1 Showcase (All GDPs + Bezier)",
    "halbwachs_schematic": "Halbwachs Synchronous Verification Plate",
    "font_and_effects": "GDOS Bitmap Fonts & Writing Modes",
    "contour_and_bezier": "VDI 5 Beziers, Clipping & Contour Fill",
}


__all__ = [
    "FILL_INTERIOR_NAMES",
    "GEM_VDI_CONSTITUTIONAL",
    "GEM_VDI_CONTRACT",
    "GEM_VDI_DEFAULT_BEZ_PARAGRAPHS",
    "GEM_VDI_FSM_Q14_HALF",
    "GEM_VDI_FSM_Q14_SCALE",
    "GEM_VDI_METACOG_Q15_SCALE",
    "GEM_VDI_PALETTE_HEX",
    "GEM_VDI_PALETTE_NAMES",
    "GemVdiCubicBezier",
    "GemVdiEngine",
    "GemVdiFsmCursor",
    "GemVdiFsmInt",
    "GemVdiMetacogQResult",
    "GemVdiNvdiCacheCfg",
    "GemVdiStencilAliasingAudit",
    "GemVdiVec2d",
    "VDI_COORD_NDC",
    "VDI_COORD_RC",
    "VDI_DEV_IMG_RASTER",
    "VDI_DEV_MEMORY_OFFSCREEN",
    "VDI_DEV_METAFILE_GEM",
    "VDI_DEV_PRINTER_MONO1",
    "VDI_DEV_SCREEN_ARGB32",
    "VDI_DEV_SVG_VECTOR",
    "VDI_ESC_BIT_IMAGE",
    "VDI_ESC_CHCELLS",
    "VDI_ESC_CLEAR_DISP_LIST",
    "VDI_ESC_COPIES",
    "VDI_ESC_CURADDRESS",
    "VDI_ESC_CURDOWN",
    "VDI_ESC_CURHOME",
    "VDI_ESC_CURLEFT",
    "VDI_ESC_CURRIGHT",
    "VDI_ESC_CURTEXT",
    "VDI_ESC_CURUP",
    "VDI_ESC_DSPCUR",
    "VDI_ESC_EEOL",
    "VDI_ESC_EEOS",
    "VDI_ESC_ENTER_CUR",
    "VDI_ESC_EXIT_CUR",
    "VDI_ESC_HARDCOPY",
    "VDI_ESC_META_EXTENTS",
    "VDI_ESC_ORIENT",
    "VDI_ESC_OUTPUT_WINDOW",
    "VDI_ESC_PS_HALFTONE",
    "VDI_ESC_Q_CURADDRESS",
    "VDI_ESC_Q_TABSTATUS",
    "VDI_ESC_RMCUR",
    "VDI_ESC_RVOFF",
    "VDI_ESC_RVON",
    "VDI_ESC_SETRGBI",
    "VDI_ESC_TOPBOT",
    "VDI_ESC_TRAY",
    "VDI_ESC_VM_FILENAME",
    "VDI_ESC_VQ_SCAN",
    "VDI_ESC_VS_BKCOLOR",
    "VDI_ESC_WRITE_META",
    "VDI_WM_BEZ_QUAL",
    "VDI_WM_COMPOUND_END",
    "VDI_WM_COMPOUND_START",
    "VDI_WM_COORDS",
    "VDI_WM_GROUP",
    "VDI_WM_NO_LINE",
    "VDI_WM_PAGESIZE",
    "VDI_WM_SHADOW_OFF",
    "VDI_WM_SHADOW_ON",
    "VDI_FIS_HATCH",
    "VDI_FIS_HOLLOW",
    "VDI_FIS_PATTERN",
    "VDI_FIS_SOLID",
    "VDI_FIS_USER",
    "VDI_LE_ARROWED",
    "VDI_LE_ROUNDED",
    "VDI_LE_SQUARED",
    "VDI_MD_ERASE",
    "VDI_MD_REPLACE",
    "VDI_MD_TRANS",
    "VDI_MD_XOR",
    "VDI_STUDIO_PRESETS",
    "VDI_TA_ASCENT",
    "VDI_TA_BASE",
    "VDI_TA_BOTTOM",
    "VDI_TA_CENTER",
    "VDI_TA_DESCENT",
    "VDI_TA_HALF",
    "VDI_TA_LEFT",
    "VDI_TA_RIGHT",
    "VDI_TA_TOP",
    "VDI_TF_LIGHT",
    "VDI_TF_OUTLINED",
    "VDI_TF_SKEWED",
    "VDI_TF_THICKENED",
    "VDI_TF_UNDERLINED",
    "VdiCommandList",
    "VdiWorkstationSlot",
    "WRITING_MODE_NAMES",
    "build_preset_commands",
    "discover_uncompressed_gdos_fonts",
    "ensure_libgem_vdi",
]
