"""Balma & Fitler (1986) VDI/AES Optimization Kernel & Presentation Team Fusion Engine.

Merges the core optimization architecture of Phillip Balma & William Fitler,
"Programmer's Guide to GEM" (SYBEX, 1986) with Digital Research Presentation
Team (Native GEM-N Decks + Wordchart + Graphs + Draw Plus + 1990 PT 2.0
`.PTP`/`.PTS`/`.GEM` VDI Metafiles):

  1. Zero-Heap C99 FFI Kernel (`native/c99/libdri_gem_vdi_opt.so`, 100% bit-exact
     pure-Python lockstep fallback):
     - GRECT algebra (`align_x` 16px word snap, `rc_intersect`, `rc_union`,
       minimal non-overlapping `WF_FIRSTXYWH`/`WF_NEXTXYWH` rectangle list,
       double-`rc_intersect` dirty-rect coalescer, `YSCALE` aspect scaling).
     - Flat 24-byte AES `OBJECT` tree (`objc_find`, `objc_offset`, `objc_dirty_bbox`
       with 3px outline margin).
     - MFDB 16-op `vro_cpyfm` BitBlt (overlap-safe scroll + Slide XOR X-Ray Diff),
       `vrt_cpyfm` 1-bit->ARGB32 expansion, `vr_trnfm` plane-to-packed pre-transform.
     - Virtual Workstation modal attribute deduplicator & World->RC batch transform.
  2. Appendix-F 40-Function Validated, Attribute-Deduplicating VDI Metafile Compiler
     and Optimizer (`AppendixFMetafileCompiler`, `optimize_gem_metafile_bytes`,
     `compile_deck_to_pt2_optimized`):
     - Enforces Balma Ch. 6 laws: `world_extent > page_size_tmm` (`OUTPUT.APP` guard),
       `vr_recfl` -> `v_bar`, `vst_height` -> `vst_point`, `v_circle` -> `v_ellipse`
       (cross-device tangency), strict 40-function Appendix-F whitelist.
  3. Full-Fidelity Native VDI Metafile (`.GEM`/`.PTS`) & `.PTP` Deck Interpreter
     (`render_vdi_metafile_full`, `load_ptp_deck_native`) supporting `v_setrgb` (138),
     `vs_color` (14), `vs_clip` (129), `vswr_mode` (32), GDPs, Cairo hatch/pattern
     fills, and Balma Ch. 3 monochrome pattern accessibility preview.
  4. "Slide Projector + Elastic Frame" 4-Plane MFDB Compositor (`SlideProjectorCompositor`):
     - Plane 0: `bg_mfdb` (cached Master Fountain backdrop)
     - Plane 1: `slide_mfdb` (cached base slide: Wordchart / Graph / 2x2 / `.PTS` VDI)
     - Plane 2: Interactive Draw vector annotations backed by C99 flat `OBJECT` tree
     - Plane 3: Balma Ch. 6 8-handle selection overlay + rubberband preview
     - Per-slide thumbnail MFDB cache (zero full-filmstrip rebuilds on click/edit)
     - N-level Undo/Redo snapshots + zero-polling `MU_M1` cursor form state machine.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from collections import OrderedDict
import ctypes
from dataclasses import asdict, dataclass, field
import hashlib
import json
import math
from pathlib import Path
import struct
import time
from typing import Any, Mapping, Sequence

import cairo

from .gem_formats.metafile import (
    PALETTE as VDI_HEX_PALETTE,
    decode_gem_metafile,
    meta_record,
    read_gem,
)
from .gem_formats.pt2_compiler import (
    PT2_DEFAULT_EXTENTS_16B,
    PT2_HEADER_SIGNATURE,
    VDI_RGB_1000,
    encode_pt2_ptp_manifest,
    parse_pt2_ptp_manifest,
)

BALMA_VDI_OPT_CONTRACT = "gem-balma-fitler-vdi-opt/v1.0"
DRI_CONSTITUTIONAL_VALID_MASK = 0x09

CONSTITUTIONAL_FLAGS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

# Exact 40 VDI Functions Available in Metafiles (Balma & Fitler 1986, Appendix F pp. 490-491)
APPENDIX_F_METAFILE_FUNCTIONS: frozenset[str] = frozenset(
    {
        "v_arc", "v_bar", "v_circle", "v_clrwk", "v_clswk", "v_ellarc",
        "v_ellipse", "v_ellpie", "v_fillarea", "v_gtext", "v_justified",
        "v_opnwk", "v_pieslice", "v_pline", "v_pmarker", "v_rbox", "v_rfbox",
        "vm_filename", "vr_recfl", "vs_clip", "vsf_color", "vsf_interior",
        "vsf_perimeter", "vsf_style", "vsl_color", "vsl_ends", "vsl_type",
        "vsl_width", "vsm_color", "vsm_height", "vsm_type", "vst_alignment",
        "vst_color", "vst_effects", "vst_font", "vst_height", "vst_load_fonts",
        "vst_point", "vst_unload_fonts", "vswr_mode",
    }
)

# Chapter 6 Metafile Escapes + PT 2.0 v400 RGB/Bezier extensions
CH6_METAFILE_EXTENSIONS: frozenset[str] = frozenset(
    {"vm_pagesize", "vm_coords", "v_setrgb", "vs_color", "v_bez_ctrl"}
)

# Explicitly excluded from Metafiles (Balma App. B/F & Ch. 6 p. 372)
FORBIDDEN_METAFILE_FUNCTIONS: frozenset[str] = frozenset(
    {
        "v_opnvwk", "v_clsvwk", "vq_extnd", "vqt_extent", "vqt_font_info",
        "vqt_width", "vro_cpyfm", "vrt_cpyfm", "vr_trnfm", "objc_draw",
    }
)

# AES Object flags & states (Balma Fig. 2.10, p. 73)
OF_SELECTABLE = 0x0001
OF_LASTOB = 0x0020
OF_HIDETREE = 0x0080
OS_NORMAL = 0x0000
OS_SELECTED = 0x0001
OS_OUTLINED = 0x0010
OS_SHADOWED = 0x0020

# VDI Writing Modes (Balma Table 3.5, p. 152)
MD_REPLACE = 1
MD_TRANS = 2
MD_XOR = 3
MD_ERASE = 4

# VDI 16 Raster Logic Modes (Balma Table 3.16, p. 231)
ROP_ALL_WHITE = 0
ROP_S_AND_D = 1
ROP_S_AND_NOTD = 2
ROP_S_ONLY = 3
ROP_NOTS_AND_D = 4
ROP_D_ONLY = 5
ROP_S_XOR_D = 6
ROP_S_OR_D = 7
ROP_NOT_SORD = 8
ROP_NOT_SXORD = 9
ROP_NOT_D = 10
ROP_S_OR_NOTD = 11
ROP_NOT_S = 12
ROP_NOTS_OR_D = 13
ROP_NOT_SANDD = 14
ROP_ALL_BLACK = 15

ROP_MODE_NAMES: dict[int, str] = {
    0: "ALL_WHITE", 1: "S_AND_D", 2: "S_AND_NOTD", 3: "S_ONLY",
    4: "NOTS_AND_D", 5: "D_ONLY", 6: "S_XOR_D", 7: "S_OR_D",
    8: "NOT_SORD", 9: "NOT_SXORD", 10: "NOT_D", 11: "S_OR_NOTD",
    12: "NOT_S", 13: "NOTS_OR_D", 14: "NOT_SANDD", 15: "ALL_BLACK",
}

# VDI Attribute Deduplicator Keys (mirrors dri_gem_vdi_opt.h)
ATTR_WR_MODE = 1
ATTR_LINE_TYPE = 2
ATTR_LINE_WIDTH = 3
ATTR_LINE_COLOR = 4
ATTR_LINE_ENDS = 5
ATTR_FILL_INTERIOR = 6
ATTR_FILL_STYLE = 7
ATTR_FILL_COLOR = 8
ATTR_FILL_PERIM = 9
ATTR_TEXT_FONT = 10
ATTR_TEXT_POINT = 11
ATTR_TEXT_COLOR = 12
ATTR_TEXT_EFFECTS = 13
ATTR_TEXT_ALIGN = 14
ATTR_TEXT_ROT = 15
ATTR_CLIP_STATE = 16
ATTR_RGB_OVERRIDE = 17

# Balma Table 6.1 (p. 352) Mouse Cursor Forms
MOUSE_ARROW = 0
MOUSE_TEXT_BAR = 1
MOUSE_HOURGLASS = 2
MOUSE_POINTING_HAND = 3
MOUSE_FLAT_HAND = 4
MOUSE_THIN_CROSSHAIR = 5
MOUSE_THICK_CROSSHAIR = 6
MOUSE_OUTLINE_CROSSHAIR = 7

MOUSE_FORM_TO_GDK: dict[int, str] = {
    MOUSE_ARROW: "default",
    MOUSE_TEXT_BAR: "text",
    MOUSE_HOURGLASS: "wait",
    MOUSE_POINTING_HAND: "pointer",
    MOUSE_FLAT_HAND: "grab",
    MOUSE_THIN_CROSSHAIR: "crosshair",
    MOUSE_THICK_CROSSHAIR: "cell",
    MOUSE_OUTLINE_CROSSHAIR: "crosshair",
}

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_VDI_OPT_SO = REPO_ROOT / "native" / "c99" / "libdri_gem_vdi_opt.so"

# Default VDI 16-color RGB palette (0..1 floats)
VDI_PALETTE_RGB: dict[int, tuple[float, float, float]] = {
    idx: (r / 1000.0, g / 1000.0, b / 1000.0)
    for idx, (r, g, b) in VDI_RGB_1000.items()
}


# ---------------------------------------------------------------------------
# ctypes Struct Mirrors (exact match to native/c99/dri_gem_vdi_opt.h)
# ---------------------------------------------------------------------------


class _DriGrect(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_int32),
        ("y", ctypes.c_int32),
        ("w", ctypes.c_int32),
        ("h", ctypes.c_int32),
    ]


class _DriObject(ctypes.Structure):
    _fields_ = [
        ("ob_next", ctypes.c_int16),
        ("ob_head", ctypes.c_int16),
        ("ob_tail", ctypes.c_int16),
        ("ob_type", ctypes.c_uint16),
        ("ob_flags", ctypes.c_uint16),
        ("ob_state", ctypes.c_uint16),
        ("ob_spec", ctypes.c_uint32),
        ("ob_x", ctypes.c_int16),
        ("ob_y", ctypes.c_int16),
        ("ob_w", ctypes.c_int16),
        ("ob_h", ctypes.c_int16),
    ]


class _DriVdiAttrState(ctypes.Structure):
    _fields_ = [
        ("magic", ctypes.c_uint32),
        ("valid_mask", ctypes.c_uint32),
        ("total_queries", ctypes.c_uint32),
        ("skipped_redundant", ctypes.c_uint32),
        ("wr_mode", ctypes.c_int32),
        ("line_type", ctypes.c_int32),
        ("line_width", ctypes.c_int32),
        ("line_color", ctypes.c_int32),
        ("line_ends_a", ctypes.c_int32),
        ("line_ends_b", ctypes.c_int32),
        ("fill_interior", ctypes.c_int32),
        ("fill_style", ctypes.c_int32),
        ("fill_color", ctypes.c_int32),
        ("fill_perim", ctypes.c_int32),
        ("text_font", ctypes.c_int32),
        ("text_point", ctypes.c_int32),
        ("text_color", ctypes.c_int32),
        ("text_effects", ctypes.c_int32),
        ("text_halign", ctypes.c_int32),
        ("text_valign", ctypes.c_int32),
        ("text_rot", ctypes.c_int32),
        ("clip_flag", ctypes.c_int32),
        ("clip_x0", ctypes.c_int32),
        ("clip_y0", ctypes.c_int32),
        ("clip_x1", ctypes.c_int32),
        ("clip_y1", ctypes.c_int32),
        ("rgb_r", ctypes.c_int32),
        ("rgb_g", ctypes.c_int32),
        ("rgb_b", ctypes.c_int32),
    ]


@dataclass(frozen=True)
class GRect:
    """AES GRECT (x, y, w, h) with upper-left origin."""

    x: int
    y: int
    w: int
    h: int

    @property
    def area(self) -> int:
        return max(0, self.w) * max(0, self.h)

    def to_vdi_xy(self) -> tuple[int, int, int, int]:
        """Balma Ch. 4 grect_to_array: inclusive (x1, y1, x2, y2)."""
        return (self.x, self.y, self.x + max(1, self.w) - 1, self.y + max(1, self.h) - 1)


def canonical_sha384(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha384(raw).hexdigest()


# ---------------------------------------------------------------------------
# Layer 1: C99 FFI Kernel + Bit-Exact Pure-Python Lockstep Fallback
# ---------------------------------------------------------------------------


class BalmaVdiOptKernel:
    """Zero-heap C99 Balma-Fitler VDI/AES optimization bridge with Python fallback."""

    def __init__(self, *, so_path: Path | None = None) -> None:
        self._so_path = Path(so_path) if so_path is not None else DEFAULT_VDI_OPT_SO
        self._lib: Any = None
        if self._so_path.is_file():
            try:
                lib = ctypes.CDLL(str(self._so_path))
                lib.dri_vdi_opt_constitutional_mask.argtypes = []
                lib.dri_vdi_opt_constitutional_mask.restype = ctypes.c_uint32
                lib.dri_vdi_opt_object_size.argtypes = []
                lib.dri_vdi_opt_object_size.restype = ctypes.c_uint32

                lib.dri_align_x.argtypes = [ctypes.c_int32]
                lib.dri_align_x.restype = ctypes.c_int32
                lib.dri_align_window_x.argtypes = [ctypes.c_int32]
                lib.dri_align_window_x.restype = ctypes.c_int32
                lib.dri_yscale.argtypes = [ctypes.c_int32, ctypes.c_int32, ctypes.c_int32]
                lib.dri_yscale.restype = ctypes.c_int32

                lib.dri_rc_intersect.argtypes = [
                    ctypes.POINTER(_DriGrect), ctypes.POINTER(_DriGrect), ctypes.POINTER(_DriGrect)
                ]
                lib.dri_rc_intersect.restype = ctypes.c_int32
                lib.dri_rc_union.argtypes = [
                    ctypes.POINTER(_DriGrect), ctypes.POINTER(_DriGrect), ctypes.POINTER(_DriGrect)
                ]
                lib.dri_rc_union.restype = None

                lib.dri_rectlist_subtract.argtypes = [
                    ctypes.POINTER(_DriGrect), ctypes.POINTER(_DriGrect), ctypes.c_int32,
                    ctypes.POINTER(_DriGrect), ctypes.c_int32,
                ]
                lib.dri_rectlist_subtract.restype = ctypes.c_int32

                lib.dri_dirty_clip_list.argtypes = [
                    ctypes.POINTER(_DriGrect), ctypes.c_int32,
                    ctypes.POINTER(_DriGrect), ctypes.c_int32,
                    ctypes.POINTER(_DriGrect),
                    ctypes.POINTER(_DriGrect), ctypes.c_int32,
                    ctypes.POINTER(ctypes.c_int64),
                ]
                lib.dri_dirty_clip_list.restype = ctypes.c_int32

                lib.dri_objc_find.argtypes = [
                    ctypes.POINTER(_DriObject), ctypes.c_int32, ctypes.c_int32,
                    ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
                ]
                lib.dri_objc_find.restype = ctypes.c_int32
                lib.dri_objc_dirty_bbox.argtypes = [
                    ctypes.POINTER(_DriObject), ctypes.c_int32, ctypes.c_int32, ctypes.POINTER(_DriGrect)
                ]
                lib.dri_objc_dirty_bbox.restype = ctypes.c_int32

                lib.dri_vro_cpyfm_argb32.argtypes = [
                    ctypes.c_int32,
                    ctypes.c_void_p, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
                    ctypes.c_void_p, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
                    ctypes.c_int32, ctypes.c_int32,
                ]
                lib.dri_vro_cpyfm_argb32.restype = ctypes.c_int64

                lib.dri_vrt_cpyfm_mono1_to_argb32.argtypes = [
                    ctypes.c_int32,
                    ctypes.c_void_p, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
                    ctypes.c_void_p, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
                    ctypes.c_int32, ctypes.c_int32, ctypes.c_uint32, ctypes.c_uint32,
                ]
                lib.dri_vrt_cpyfm_mono1_to_argb32.restype = ctypes.c_int64

                lib.dri_vr_trnfm_plane_to_packed.argtypes = [
                    ctypes.c_void_p, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_void_p,
                ]
                lib.dri_vr_trnfm_plane_to_packed.restype = ctypes.c_int32

                lib.dri_vdi_attr_init.argtypes = [ctypes.POINTER(_DriVdiAttrState)]
                lib.dri_vdi_attr_init.restype = None
                lib.dri_vdi_attr_should_emit.argtypes = [
                    ctypes.POINTER(_DriVdiAttrState),
                    ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
                ]
                lib.dri_vdi_attr_should_emit.restype = ctypes.c_int32

                lib.dri_world_to_rc_batch.argtypes = [
                    ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_int32), ctypes.c_int32,
                    ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
                    ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
                    ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
                ]
                lib.dri_world_to_rc_batch.restype = ctypes.c_int32

                if int(lib.dri_vdi_opt_constitutional_mask()) == DRI_CONSTITUTIONAL_VALID_MASK:
                    self._lib = lib
            except OSError:
                self._lib = None

    @property
    def backend_mode(self) -> str:
        return "c99_ffi" if self._lib is not None else "python_lockstep"

    def align_x(self, x: int) -> int:
        xi = int(x)
        if self._lib is not None:
            return int(self._lib.dri_align_x(xi))
        if xi < 0:
            return 0
        return (xi & ~15) + (16 if (xi & 12) else 0)

    def align_window_x(self, x: int) -> int:
        xi = int(x)
        if self._lib is not None:
            return int(self._lib.dri_align_window_x(xi))
        a = self.align_x(xi)
        return a - 1 if a > 0 else 0

    def yscale(self, step: int, x_micron: int, y_micron: int) -> int:
        if self._lib is not None:
            return int(self._lib.dri_yscale(int(step), int(x_micron), int(y_micron)))
        if x_micron <= 0 or y_micron <= 0:
            return int(step)
        num = int(step) * int(x_micron)
        return int((num + y_micron // 2) // y_micron) if num >= 0 else int(-((-num + y_micron // 2) // y_micron))

    def rc_intersect(self, a: GRect, b: GRect) -> GRect | None:
        if self._lib is not None:
            ga, gb, go = _DriGrect(a.x, a.y, a.w, a.h), _DriGrect(b.x, b.y, b.w, b.h), _DriGrect()
            if self._lib.dri_rc_intersect(ctypes.byref(ga), ctypes.byref(gb), ctypes.byref(go)):
                return GRect(int(go.x), int(go.y), int(go.w), int(go.h))
            return None
        if a.w <= 0 or a.h <= 0 or b.w <= 0 or b.h <= 0:
            return None
        tx, ty = max(a.x, b.x), max(a.y, b.y)
        tw, th = min(a.x + a.w, b.x + b.w), min(a.y + a.h, b.y + b.h)
        return GRect(tx, ty, tw - tx, th - ty) if (tw > tx and th > ty) else None

    def rc_union(self, a: GRect, b: GRect) -> GRect:
        if self._lib is not None:
            ga, gb, go = _DriGrect(a.x, a.y, a.w, a.h), _DriGrect(b.x, b.y, b.w, b.h), _DriGrect()
            self._lib.dri_rc_union(ctypes.byref(ga), ctypes.byref(gb), ctypes.byref(go))
            return GRect(int(go.x), int(go.y), int(go.w), int(go.h))
        if a.w <= 0 or a.h <= 0:
            return b if (b.w > 0 and b.h > 0) else GRect(0, 0, 0, 0)
        if b.w <= 0 or b.h <= 0:
            return a
        x0, y0 = min(a.x, b.x), min(a.y, b.y)
        x1, y1 = max(a.x + a.w, b.x + b.w), max(a.y + a.h, b.y + b.h)
        return GRect(x0, y0, x1 - x0, y1 - y0)

    def rectlist_subtract(self, work: GRect, occluders: Sequence[GRect]) -> list[GRect]:
        if work.w <= 0 or work.h <= 0:
            return []
        if self._lib is not None:
            gw = _DriGrect(work.x, work.y, work.w, work.h)
            n_occ = len(occluders)
            occ_arr = (_DriGrect * max(1, n_occ))(*(_DriGrect(r.x, r.y, r.w, r.h) for r in occluders)) if n_occ else None
            out_arr = (_DriGrect * 128)()
            n = int(self._lib.dri_rectlist_subtract(ctypes.byref(gw), occ_arr, n_occ, out_arr, 128))
            return [GRect(int(out_arr[i].x), int(out_arr[i].y), int(out_arr[i].w), int(out_arr[i].h)) for i in range(n)]
        cur = [work]
        for occ in occluders:
            if occ.w <= 0 or occ.h <= 0:
                continue
            nxt: list[GRect] = []
            for r in cur:
                cut = self.rc_intersect(r, occ)
                if cut is None:
                    nxt.append(r)
                    continue
                rx1, ry1 = r.x + r.w, r.y + r.h
                cx1, cy1 = cut.x + cut.w, cut.y + cut.h
                if cut.y > r.y:
                    nxt.append(GRect(r.x, r.y, r.w, cut.y - r.y))
                if cy1 < ry1:
                    nxt.append(GRect(r.x, cy1, r.w, ry1 - cy1))
                if cut.x > r.x:
                    nxt.append(GRect(r.x, cut.y, cut.x - r.x, cut.h))
                if cx1 < rx1:
                    nxt.append(GRect(cx1, cut.y, rx1 - cx1, cut.h))
            cur = nxt
        return cur

    def dirty_clip_list(
        self,
        dirty_rects: Sequence[GRect],
        work_area: GRect,
        visible_rects: Sequence[GRect] | None = None,
    ) -> tuple[list[GRect], int]:
        if not dirty_rects or work_area.w <= 0 or work_area.h <= 0:
            return ([], 0)
        vis = list(visible_rects) if visible_rects else [work_area]
        if self._lib is not None:
            d_arr = (_DriGrect * len(dirty_rects))(*(_DriGrect(r.x, r.y, r.w, r.h) for r in dirty_rects))
            v_arr = (_DriGrect * len(vis))(*(_DriGrect(r.x, r.y, r.w, r.h) for r in vis))
            gw = _DriGrect(work_area.x, work_area.y, work_area.w, work_area.h)
            out_arr = (_DriGrect * 128)()
            px_out = ctypes.c_int64(0)
            n = int(
                self._lib.dri_dirty_clip_list(
                    d_arr, len(dirty_rects), v_arr, len(vis), ctypes.byref(gw),
                    out_arr, 128, ctypes.byref(px_out),
                )
            )
            return ([GRect(int(out_arr[i].x), int(out_arr[i].y), int(out_arr[i].w), int(out_arr[i].h)) for i in range(n)], int(px_out.value))
        merged: list[GRect] = []
        for dr in dirty_rects:
            cd = self.rc_intersect(dr, work_area)
            if cd is None:
                continue
            absorbed = False
            for idx, existing in enumerate(merged):
                if self.rc_intersect(existing, cd) is not None:
                    merged[idx] = self.rc_union(existing, cd)
                    absorbed = True
                    break
            if not absorbed:
                merged.append(cd)
        blits: list[GRect] = []
        px_total = 0
        for dr in merged:
            for vr in vis:
                s1 = self.rc_intersect(vr, work_area)
                if s1 is None:
                    continue
                fb = self.rc_intersect(s1, dr)
                if fb is not None:
                    blits.append(fb)
                    px_total += fb.area
        return (blits, px_total)

    def objc_find_rects(
        self,
        work_area: GRect,
        rects: Sequence[tuple[GRect, int, int]],
        mx: int,
        my: int,
    ) -> int:
        """Hit-test flat AES OBJECT array built from `(grect, flags, state)` items.

        Returns 0-based index into `rects`, or `-1` if no child hit.
        """
        n_items = len(rects)
        if n_items == 0:
            return -1
        if self._lib is not None:
            total = n_items + 1
            arr = (_DriObject * total)()
            arr[0] = _DriObject(-1, 1, n_items, 20, 0, 0, 0, work_area.x, work_area.y, work_area.w, work_area.h)
            for idx, (r, flags, state) in enumerate(rects, start=1):
                nxt = (idx + 1) if idx < n_items else 0
                fl = int(flags) | (OF_LASTOB if idx == n_items else 0)
                arr[idx] = _DriObject(
                    nxt, -1, -1, 20, fl, int(state), idx,
                    int(r.x - work_area.x), int(r.y - work_area.y), int(r.w), int(r.h),
                )
            hit = int(self._lib.dri_objc_find(arr, total, 0, 4, int(mx), int(my)))
            return (hit - 1) if hit >= 1 else -1
        # Pure-Python lockstep: topmost (later) visible child wins
        hit_idx = -1
        for idx, (r, flags, _state) in enumerate(rects):
            if flags & OF_HIDETREE:
                continue
            if r.x <= mx < r.x + r.w and r.y <= my < r.y + r.h:
                hit_idx = idx
        return hit_idx

    def objc_dirty_bbox(self, rect: GRect, state: int = OS_OUTLINED) -> GRect:
        """Balma App D p. 476 redraw_do 3px outline inflation."""
        if self._lib is not None:
            arr = (_DriObject * 2)()
            arr[0] = _DriObject(-1, 1, 1, 20, 0, 0, 0, 0, 0, 32000, 32000)
            arr[1] = _DriObject(0, -1, -1, 20, OF_LASTOB, int(state), 1, rect.x, rect.y, rect.w, rect.h)
            out = _DriGrect()
            if self._lib.dri_objc_dirty_bbox(arr, 2, 1, ctypes.byref(out)):
                return GRect(int(out.x), int(out.y), int(out.w), int(out.h))
        pad = 3 if (state & (OS_OUTLINED | OS_SHADOWED)) else 0
        return GRect(rect.x - pad, rect.y - pad, rect.w + 2 * pad, rect.h + 2 * pad)

    def vro_cpyfm_surfaces(
        self,
        logic_op: int,
        src: cairo.ImageSurface,
        dst: cairo.ImageSurface,
        *,
        sx: int = 0,
        sy: int = 0,
        dx: int = 0,
        dy: int = 0,
        w: int | None = None,
        h: int | None = None,
    ) -> int:
        """Execute Balma Table 3.16 16-op vro_cpyfm directly on Cairo ARGB32 surfaces."""
        src.flush()
        dst.flush()
        sw, sh = src.get_width(), src.get_height()
        dw, dh = dst.get_width(), dst.get_height()
        cw = min(sw - sx, dw - dx) if w is None else int(w)
        ch = min(sh - sy, dh - dy) if h is None else int(h)
        if cw <= 0 or ch <= 0:
            return 0
        src_stride_px = src.get_stride() // 4
        dst_stride_px = dst.get_stride() // 4

        if self._lib is not None:
            sbuf = (ctypes.c_uint8 * len(src.get_data())).from_buffer(src.get_data())
            dbuf = (ctypes.c_uint8 * len(dst.get_data())).from_buffer(dst.get_data())
            changed = int(
                self._lib.dri_vro_cpyfm_argb32(
                    int(logic_op),
                    ctypes.addressof(sbuf), src_stride_px, sw, sh, int(sx), int(sy),
                    ctypes.addressof(dbuf), dst_stride_px, dw, dh, int(dx), int(dy),
                    cw, ch,
                )
            )
            dst.mark_dirty()
            return changed

        # Pure-Python lockstep fallback (identical 16-op RGB24 semantics)
        s_mv = memoryview(src.get_data()).cast("I")
        d_mv = memoryview(dst.get_data()).cast("I")
        op = int(logic_op) & 15
        same = s_mv is d_mv
        y_range = range(ch - 1, -1, -1) if (same and dy > sy) else range(ch)
        x_range = range(cw - 1, -1, -1) if (same and dy == sy and dx > sx) else range(cw)
        changed = 0
        for r in y_range:
            s_off = (sy + r) * src_stride_px + sx
            d_off = (dy + r) * dst_stride_px + dx
            for c in x_range:
                sv = s_mv[s_off + c] & 0x00FFFFFF
                dv = d_mv[d_off + c] & 0x00FFFFFF
                if op == 0:
                    nv = 0x00FFFFFF
                elif op == 1:
                    nv = sv & dv
                elif op == 2:
                    nv = sv & (~dv & 0x00FFFFFF)
                elif op == 3:
                    nv = sv
                elif op == 4:
                    nv = (~sv & 0x00FFFFFF) & dv
                elif op == 5:
                    nv = dv
                elif op == 6:
                    nv = sv ^ dv
                elif op == 7:
                    nv = sv | dv
                elif op == 8:
                    nv = ~(sv | dv) & 0x00FFFFFF
                elif op == 9:
                    nv = ~(sv ^ dv) & 0x00FFFFFF
                elif op == 10:
                    nv = ~dv & 0x00FFFFFF
                elif op == 11:
                    nv = sv | (~dv & 0x00FFFFFF)
                elif op == 12:
                    nv = ~sv & 0x00FFFFFF
                elif op == 13:
                    nv = (~sv & 0x00FFFFFF) | dv
                elif op == 14:
                    nv = ~(sv & dv) & 0x00FFFFFF
                else:
                    nv = 0
                out_px = 0xFF000000 | nv
                if op == 6:
                    if nv != 0:
                        changed += 1
                elif out_px != d_mv[d_off + c]:
                    changed += 1
                d_mv[d_off + c] = out_px
        dst.mark_dirty()
        return changed

    def vrt_cpyfm_mono1(
        self,
        wr_mode: int,
        mono_words: Sequence[int],
        wdwidth: int,
        height: int,
        dst: cairo.ImageSurface,
        dx: int,
        dy: int,
        fg_argb: int,
        bg_argb: int = 0xFFFFFFFF,
    ) -> int:
        dst.flush()
        dw, dh = dst.get_width(), dst.get_height()
        copy_w = wdwidth * 16
        dst_stride_px = dst.get_stride() // 4
        if self._lib is not None:
            w_arr = (ctypes.c_uint16 * len(mono_words))(*mono_words)
            dbuf = (ctypes.c_uint8 * len(dst.get_data())).from_buffer(dst.get_data())
            written = int(
                self._lib.dri_vrt_cpyfm_mono1_to_argb32(
                    int(wr_mode),
                    ctypes.addressof(w_arr), int(wdwidth), int(height), 0, 0,
                    ctypes.addressof(dbuf), dst_stride_px, dw, dh, int(dx), int(dy),
                    copy_w, int(height), int(fg_argb) & 0xFFFFFFFF, int(bg_argb) & 0xFFFFFFFF,
                )
            )
            dst.mark_dirty()
            return written
        d_mv = memoryview(dst.get_data()).cast("I")
        written = 0
        for row in range(min(height, dh - dy)):
            if dy + row < 0:
                continue
            for col in range(min(copy_w, dw - dx)):
                if dx + col < 0:
                    continue
                word = mono_words[row * wdwidth + (col >> 4)]
                bit = (word >> (15 - (col & 15))) & 1
                idx = (dy + row) * dst_stride_px + (dx + col)
                if wr_mode == MD_REPLACE:
                    d_mv[idx] = fg_argb if bit else bg_argb
                    written += 1
                elif wr_mode == MD_TRANS and bit:
                    d_mv[idx] = fg_argb
                    written += 1
                elif wr_mode == MD_XOR and bit:
                    d_mv[idx] = 0xFF000000 | ((d_mv[idx] ^ fg_argb) & 0x00FFFFFF)
                    written += 1
                elif wr_mode == MD_ERASE and not bit:
                    d_mv[idx] = fg_argb
                    written += 1
        dst.mark_dirty()
        return written

    def vr_trnfm_plane_to_packed(
        self, plane_words: Sequence[int], wdwidth: int, height: int, nplanes: int
    ) -> bytes:
        n_px = wdwidth * 16 * height
        if n_px <= 0:
            return b""
        if self._lib is not None:
            w_arr = (ctypes.c_uint16 * len(plane_words))(*plane_words)
            out_buf = (ctypes.c_uint8 * n_px)()
            self._lib.dri_vr_trnfm_plane_to_packed(
                ctypes.addressof(w_arr), int(wdwidth), int(height), int(nplanes), ctypes.addressof(out_buf)
            )
            return bytes(out_buf)
        plane_len = wdwidth * height
        out = bytearray(n_px)
        width = wdwidth * 16
        for y in range(height):
            for w in range(wdwidth):
                row_off = y * wdwidth + w
                for b in range(16):
                    shift = 15 - b
                    val = 0
                    for p in range(nplanes):
                        if (plane_words[p * plane_len + row_off] >> shift) & 1:
                            val |= 1 << p
                    out[y * width + w * 16 + b] = val
        return bytes(out)

    def world_to_rc_batch(
        self,
        points: Sequence[tuple[int, int]],
        world_bounds: tuple[int, int, int, int],
        rc_rect: GRect,
        *,
        y_down: bool = True,
        x_micron: int = 1,
        y_micron: int = 1,
    ) -> list[tuple[int, int]]:
        n = len(points)
        if n == 0:
            return []
        wx0, wy0, wx1, wy1 = world_bounds
        if self._lib is not None:
            flat_in = (ctypes.c_int32 * (2 * n))()
            for i, (px, py) in enumerate(points):
                flat_in[2 * i] = int(px)
                flat_in[2 * i + 1] = int(py)
            flat_out = (ctypes.c_int32 * (2 * n))()
            self._lib.dri_world_to_rc_batch(
                flat_in, flat_out, n,
                int(wx0), int(wy0), int(wx1), int(wy1),
                int(rc_rect.x), int(rc_rect.y), int(rc_rect.w), int(rc_rect.h),
                1 if y_down else 0, int(x_micron), int(y_micron),
            )
            return [(int(flat_out[2 * i]), int(flat_out[2 * i + 1])) for i in range(n)]
        abs_sx = max(1.0, abs(float(wx1 - wx0)))
        abs_sy = max(1.0, abs(float(wy1 - wy0)))
        px_w = float(x_micron) if x_micron > 0 else 1.0
        px_h = float(y_micron) if y_micron > 0 else 1.0
        scale_phys = min(rc_rect.w * px_w / abs_sx, rc_rect.h * px_h / abs_sy)
        scale_x, scale_y = scale_phys / px_w, scale_phys / px_h
        off_x = rc_rect.x + (rc_rect.w - abs_sx * scale_x) * 0.5
        off_y = rc_rect.y + (rc_rect.h - abs_sy * scale_y) * 0.5
        min_x, min_y = float(min(wx0, wx1)), float(min(wy0, wy1))
        out: list[tuple[int, int]] = []
        for px, py in points:
            ux = (px - min_x) * scale_x
            uy = (py - min_y) * scale_y
            rx = int(off_x + ux + 0.5)
            ry = int(off_y + uy + 0.5) if y_down else int(rc_rect.y + rc_rect.h - (off_y - rc_rect.y + uy) + 0.5)
            out.append((rx, ry))
        return out


class VdiAttrCache:
    """Virtual Workstation Modal Attribute Deduplicator (C99 FFI or Python lockstep)."""

    def __init__(self, kernel: BalmaVdiOptKernel | None = None) -> None:
        self._kernel = kernel or get_vdi_opt_kernel()
        self._c_state: _DriVdiAttrState | None = None
        self._py_state: dict[int, tuple[int, ...]] = {}
        self.total_queries = 0
        self.skipped_redundant = 0
        if self._kernel._lib is not None:
            st = _DriVdiAttrState()
            self._kernel._lib.dri_vdi_attr_init(ctypes.byref(st))
            self._c_state = st

    def should_emit(self, attr_key: int, *vals: int) -> bool:
        padded = [int(v) for v in vals[:5]]
        while len(padded) < 5:
            padded.append(0)
        if self._c_state is not None and self._kernel._lib is not None:
            res = int(
                self._kernel._lib.dri_vdi_attr_should_emit(
                    ctypes.byref(self._c_state),
                    int(attr_key), padded[0], padded[1], padded[2], padded[3], padded[4],
                )
            )
            self.total_queries = int(self._c_state.total_queries)
            self.skipped_redundant = int(self._c_state.skipped_redundant)
            return res != 0
        self.total_queries += 1
        key_tuple = tuple(padded)
        if self._py_state.get(attr_key) == key_tuple:
            self.skipped_redundant += 1
            return False
        self._py_state[attr_key] = key_tuple
        return True

    def stats(self) -> dict[str, Any]:
        q = max(1, self.total_queries)
        return {
            "backend": self._kernel.backend_mode,
            "total_attr_queries": self.total_queries,
            "skipped_redundant": self.skipped_redundant,
            "dedup_pct": round(100.0 * self.skipped_redundant / q, 1) if self.total_queries else 0.0,
        }


_KERNEL_SINGLETON: BalmaVdiOptKernel | None = None


def get_vdi_opt_kernel() -> BalmaVdiOptKernel:
    global _KERNEL_SINGLETON
    if _KERNEL_SINGLETON is None:
        _KERNEL_SINGLETON = BalmaVdiOptKernel()
    return _KERNEL_SINGLETON


# ---------------------------------------------------------------------------
# Layer 2: Appendix-F Validated, Deduplicating VDI Metafile Compiler & Optimizer
# ---------------------------------------------------------------------------


def validate_metafile_function(fn_name: str) -> tuple[bool, str]:
    """Check whether a VDI function is valid for GEM `.GEM`/`.PTS` metafiles (Balma App. F)."""
    clean = str(fn_name or "").strip().lower()
    if clean in FORBIDDEN_METAFILE_FUNCTIONS:
        return (False, f"{clean} is strictly excluded from GEM metafiles (Balma Appendix F / Ch. 6 p. 372)")
    if clean in APPENDIX_F_METAFILE_FUNCTIONS or clean in CH6_METAFILE_EXTENSIONS:
        return (True, "allowed")
    return (False, f"{clean} is not in Balma Appendix F 40-function whitelist")


class AppendixFMetafileCompiler:
    """Single-source World-Coordinate VDI Metafile Compiler enforcing Balma Ch. 6 + Appendix F.

    Enforces:
      - `world_extent > page_size_tmm` (`OUTPUT.APP` crash guard, Book p. 371)
      - Auto-lowers `vr_recfl` -> `v_bar`, `vst_height` -> `vst_point`, `v_circle` -> `v_ellipse`
      - Virtual Workstation modal attribute deduplication via C99 `dri_vdi_attr_should_emit`
      - Exact 24-word 0xFFFF v400 header compatible with 1990 Presentation Team 2.0 `.PTS`
    """

    def __init__(
        self,
        *,
        world_bounds: tuple[int, int, int, int] = (-4000, -2668, 4000, 2668),
        page_size_tmm: tuple[int, int] = (2540, 1694),
        kernel: BalmaVdiOptKernel | None = None,
    ) -> None:
        self._kernel = kernel or get_vdi_opt_kernel()
        self._attr = VdiAttrCache(self._kernel)
        self._page_w, self._page_h = int(page_size_tmm[0]), int(page_size_tmm[1])
        x0, y0, x1, y1 = (int(v) for v in world_bounds)
        # Balma Ch. 6 p. 371: world coordinate span MUST strictly exceed page_size_tmm
        self._world_scale = 1
        span_x = abs(x1 - x0)
        span_y = abs(y1 - y0)
        if span_x <= self._page_w or span_y <= self._page_h:
            self._world_scale = 10
            x0, y0, x1, y1 = x0 * 10, y0 * 10, x1 * 10, y1 * 10
        self.world_bounds = (x0, y0, x1, y1)
        self._records: list[bytes] = []
        self.raw_record_count = 0
        self.lowered_calls: list[str] = []

    def _sx(self, x: float) -> int:
        return int(round(x * self._world_scale))

    def _sy(self, y: float) -> int:
        return int(round(y * self._world_scale))

    def _emit_attr(self, attr_key: int, vals: tuple[int, ...], record_bytes: bytes) -> bool:
        self.raw_record_count += 1
        if self._attr.should_emit(attr_key, *vals):
            self._records.append(record_bytes)
            return True
        return False

    def _emit_prim(self, record_bytes: bytes) -> None:
        self.raw_record_count += 1
        self._records.append(record_bytes)

    def set_writing_mode(self, mode: int) -> None:
        m = max(1, min(4, int(mode)))
        self._emit_attr(ATTR_WR_MODE, (m,), meta_record(32, integers=(m,)))

    def set_line(
        self,
        *,
        color: int | None = None,
        width: int | None = None,
        line_type: int | None = None,
        ends: tuple[int, int] | None = None,
    ) -> None:
        if line_type is not None:
            self._emit_attr(ATTR_LINE_TYPE, (int(line_type),), meta_record(15, integers=(int(line_type),)))
        if width is not None:
            w = max(1, int(width))
            self._emit_attr(ATTR_LINE_WIDTH, (w,), meta_record(16, points=((w, 0),)))
        if color is not None:
            c = int(color) & 15
            self._emit_attr(ATTR_LINE_COLOR, (c,), meta_record(17, integers=(c,)))
        if ends is not None:
            a, b = int(ends[0]), int(ends[1])
            self._emit_attr(ATTR_LINE_ENDS, (a, b), meta_record(108, integers=(a, b)))

    def set_fill(
        self,
        *,
        interior: int | None = None,
        style: int | None = None,
        color: int | None = None,
        perimeter: int | None = None,
        rgb_1000: tuple[int, int, int] | None = None,
    ) -> None:
        if interior is not None:
            i = int(interior)
            self._emit_attr(ATTR_FILL_INTERIOR, (i,), meta_record(23, integers=(i,)))
        if style is not None:
            s = int(style)
            self._emit_attr(ATTR_FILL_STYLE, (s,), meta_record(24, integers=(s,)))
        if color is not None:
            c = int(color) & 15
            self._emit_attr(ATTR_FILL_COLOR, (c,), meta_record(25, integers=(c,)))
        if perimeter is not None:
            p = 1 if perimeter else 0
            self._emit_attr(ATTR_FILL_PERIM, (p,), meta_record(104, integers=(p,)))
        if rgb_1000 is not None:
            r, g, b = (max(0, min(1000, int(v))) for v in rgb_1000)
            self._emit_attr(ATTR_RGB_OVERRIDE, (r, g, b), meta_record(138, integers=(r, g, b), subcommand=1))

    def set_text(
        self,
        *,
        font: int | None = None,
        point: int | None = None,
        color: int | None = None,
        effects: int | None = None,
        alignment: tuple[int, int] | None = None,
        rotation: int | None = None,
    ) -> None:
        if rotation is not None:
            self._emit_attr(ATTR_TEXT_ROT, (int(rotation),), meta_record(13, integers=(int(rotation),)))
        if font is not None:
            self._emit_attr(ATTR_TEXT_FONT, (int(font),), meta_record(21, integers=(int(font),)))
        if color is not None:
            c = int(color) & 15
            self._emit_attr(ATTR_TEXT_COLOR, (c,), meta_record(22, integers=(c,)))
        if alignment is not None:
            h, v = int(alignment[0]), int(alignment[1])
            self._emit_attr(ATTR_TEXT_ALIGN, (h, v), meta_record(39, integers=(h, v)))
        if effects is not None:
            self._emit_attr(ATTR_TEXT_EFFECTS, (int(effects),), meta_record(106, integers=(int(effects),)))
        if point is not None:
            pt = max(6, min(72, int(point)))
            self._emit_attr(ATTR_TEXT_POINT, (pt,), meta_record(107, integers=(pt,)))

    def v_bar(self, x0: float, y0: float, x1: float, y1: float) -> None:
        """Portable filled rectangle GDP 11/1 (preferred over vr_recfl in metafiles, Ch. 6 p. 372)."""
        self._emit_prim(meta_record(11, points=((self._sx(x0), self._sy(y0)), (self._sx(x1), self._sy(y1))), subcommand=1))

    def vr_recfl(self, x0: float, y0: float, x1: float, y1: float) -> None:
        """Auto-lowers vr_recfl -> v_bar per Balma Ch. 6 p. 372 metafile safety rule."""
        self.lowered_calls.append("vr_recfl->v_bar")
        self.v_bar(x0, y0, x1, y1)

    def v_pline(self, points: Sequence[tuple[float, float]]) -> None:
        if len(points) < 2:
            return
        self._emit_prim(meta_record(6, points=[(self._sx(x), self._sy(y)) for x, y in points]))

    def v_fillarea(self, points: Sequence[tuple[float, float]]) -> None:
        if len(points) < 3:
            return
        self._emit_prim(meta_record(9, points=[(self._sx(x), self._sy(y)) for x, y in points]))

    def v_ellipse(self, cx: float, cy: float, rx: float, ry: float) -> None:
        """Aspect-preserving elliptical GDP 11/5 (GEM Draw tangency rule, Ch. 3 p. 214)."""
        self._emit_prim(meta_record(11, points=((self._sx(cx), self._sy(cy)), (abs(self._sx(rx)), abs(self._sy(ry)))), subcommand=5))

    def v_circle(self, cx: float, cy: float, r: float) -> None:
        """Auto-lowers v_circle -> v_ellipse for cross-device aspect/tangency preservation."""
        self.lowered_calls.append("v_circle->v_ellipse")
        self.v_ellipse(cx, cy, r, r)

    def v_rfbox(self, x0: float, y0: float, x1: float, y1: float) -> None:
        self._emit_prim(meta_record(11, points=((self._sx(x0), self._sy(y0)), (self._sx(x1), self._sy(y1))), subcommand=9))

    def v_rbox(self, x0: float, y0: float, x1: float, y1: float) -> None:
        self._emit_prim(meta_record(11, points=((self._sx(x0), self._sy(y0)), (self._sx(x1), self._sy(y1))), subcommand=8))

    def v_justified(self, x: float, y: float, width: float, text: str) -> None:
        clean = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in str(text))
        clean = " ".join(clean.split())[:88]
        if not clean:
            return
        ints = [0, 1] + [ord(ch) for ch in clean]
        self._emit_prim(
            meta_record(11, points=((self._sx(x), self._sy(y)), (abs(self._sx(width)), 0)), integers=ints, subcommand=10)
        )

    def build_bytes(self) -> tuple[bytes, dict[str, Any]]:
        x0, y0, x1, y1 = self.world_bounds
        header_words = [
            0xFFFF, 24, 400, 2,
            x0, y0, x1, y1,
            self._page_w, self._page_h,
            x0, y1, x1, y0,
            0,
        ]
        header = bytearray(struct.pack("<H", header_words[0]))
        header.extend(struct.pack("<14h", *header_words[1:]))
        header.extend(b"\x00" * (48 - len(header)))

        body = bytearray()
        for rec in self._records:
            body.extend(rec)
        body.extend(struct.pack("<H", 0xFFFF))
        blob = bytes(header + body)
        emitted = len(self._records)
        saved = max(0, self.raw_record_count - emitted)
        stats = {
            "contract": BALMA_VDI_OPT_CONTRACT,
            "backend": self._kernel.backend_mode,
            "world_bounds": list(self.world_bounds),
            "page_size_tmm": [self._page_w, self._page_h],
            "world_gt_page_guard": (abs(x1 - x0) > self._page_w and abs(y1 - y0) > self._page_h),
            "raw_records": self.raw_record_count,
            "emitted_records": emitted,
            "dedup_skipped": saved,
            "dedup_pct": round(100.0 * saved / max(1, self.raw_record_count), 1),
            "lowered_calls": list(self.lowered_calls),
            "size_bytes": len(blob),
            "sha384": hashlib.sha384(blob).hexdigest(),
        }
        return (blob, stats)


_ATTR_OP_TO_KEY: dict[int, int] = {
    32: ATTR_WR_MODE,
    15: ATTR_LINE_TYPE,
    16: ATTR_LINE_WIDTH,
    17: ATTR_LINE_COLOR,
    108: ATTR_LINE_ENDS,
    23: ATTR_FILL_INTERIOR,
    24: ATTR_FILL_STYLE,
    25: ATTR_FILL_COLOR,
    104: ATTR_FILL_PERIM,
    21: ATTR_TEXT_FONT,
    107: ATTR_TEXT_POINT,
    22: ATTR_TEXT_COLOR,
    106: ATTR_TEXT_EFFECTS,
    39: ATTR_TEXT_ALIGN,
    13: ATTR_TEXT_ROT,
    129: ATTR_CLIP_STATE,
    138: ATTR_RGB_OVERRIDE,
}


def optimize_gem_metafile_bytes(
    data: bytes, *, kernel: BalmaVdiOptKernel | None = None
) -> tuple[bytes, dict[str, Any]]:
    """Strip redundant modal VDI attribute records from any `.GEM`/`.PTS` binary via C99 cache."""
    parsed = read_gem(data)
    k = kernel or get_vdi_opt_kernel()
    attr_cache = VdiAttrCache(k)
    hdr_bytes = parsed["header_words"] * 2
    out = bytearray(data[:hdr_bytes])

    raw_n = len(parsed["records"])
    kept_n = 0
    for rec in parsed["records"]:
        op = int(rec["command"])
        pts = rec["points"]
        ints = rec["integers"]
        sub = int(rec["subcommand"])
        akey = _ATTR_OP_TO_KEY.get(op)
        if akey is not None:
            if op == 16 and pts:
                vals = (int(pts[0][0]),)
            elif op == 129 and ints and len(pts) >= 2:
                vals = (int(ints[0]), int(pts[0][0]), int(pts[0][1]), int(pts[1][0]), int(pts[1][1]))
            elif op == 138 and len(ints) >= 3:
                vals = (int(ints[0]), int(ints[1]), int(ints[2]))
            elif op in (108, 39) and len(ints) >= 2:
                vals = (int(ints[0]), int(ints[1]))
            elif ints:
                vals = (int(ints[0]),)
            else:
                vals = ()
            if vals and not attr_cache.should_emit(akey, *vals):
                continue
        out.extend(meta_record(op, points=pts, integers=ints, subcommand=sub))
        kept_n += 1

    out.extend(struct.pack("<H", 0xFFFF))
    opt_bytes = bytes(out)
    # Round-trip integrity verification
    chk = decode_gem_metafile(opt_bytes)
    if not chk["eof_marker"] or chk["truncated"]:
        raise ValueError("optimized metafile failed round-trip verification")
    saved_ops = raw_n - kept_n
    saved_b = len(data) - len(opt_bytes)
    return (
        opt_bytes,
        {
            "backend": k.backend_mode,
            "raw_records": raw_n,
            "optimized_records": kept_n,
            "opcodes_removed": saved_ops,
            "opcodes_saved_pct": round(100.0 * saved_ops / max(1, raw_n), 1),
            "raw_bytes": len(data),
            "optimized_bytes": len(opt_bytes),
            "bytes_saved": saved_b,
            "bytes_saved_pct": round(100.0 * saved_b / max(1, len(data)), 1),
            "sha384": hashlib.sha384(opt_bytes).hexdigest(),
        },
    )


# ---------------------------------------------------------------------------
# Layer 2B: Full-Fidelity Native VDI Metafile Renderer (.GEM & 1990 .PTS)
# ---------------------------------------------------------------------------


# Persistent Balma Ch. 3 hatch/stipple SurfacePattern cache (EXTEND_REPEAT + FILTER_NEAREST)
_BALMA_HATCH_PATTERN_CACHE: dict[tuple[int, int, int, int, int, int], cairo.SurfacePattern] = {}
_BALMA_HATCH_PATTERN_CACHE_MAX = 128

# Parsed VDI metafile LRU cache (keyed on (byte_len, blake2b_16) -> avoids reparsing raw bytes)
_PARSED_VDI_BYTES_CACHE: dict[tuple[int, bytes], tuple[dict[str, Any], tuple[float, float, float, float], str]] = {}
_PARSED_VDI_BYTES_CACHE_MAX = 32


def _get_balma_hatch_pattern(
    style_idx: int,
    rgba: tuple[float, float, float, float],
    spacing: float = 8.0,
) -> cairo.SurfacePattern:
    """Return a cached repeating tile SurfacePattern for Balma Ch. 3 p. 201 hatch/stipple fills."""
    kind = int(style_idx) % 6
    step = max(6, min(24, int(round(float(spacing)))))
    key = (
        kind,
        step,
        int(round(rgba[0] * 255.0)),
        int(round(rgba[1] * 255.0)),
        int(round(rgba[2] * 255.0)),
        int(round(rgba[3] * 255.0)),
    )
    cached = _BALMA_HATCH_PATTERN_CACHE.get(key)
    if cached is not None:
        return cached

    sz = step * 2 if kind == 5 else step
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, sz, sz)
    tc = cairo.Context(surf)
    tc.set_source_rgba(*rgba)
    tc.set_line_width(1.1)
    if kind in (0, 1):  # 45-deg forward diagonal
        tc.move_to(-sz, sz); tc.line_to(sz, -sz)
        tc.move_to(0, sz); tc.line_to(sz, 0)
        tc.move_to(0, sz * 2); tc.line_to(sz * 2, 0)
        tc.stroke()
    elif kind == 2:  # 135-deg backward diagonal
        tc.move_to(-sz, 0); tc.line_to(sz, sz * 2)
        tc.move_to(0, 0); tc.line_to(sz, sz)
        tc.move_to(0, -sz); tc.line_to(sz * 2, sz)
        tc.stroke()
    elif kind == 3:  # cross-hatch
        tc.move_to(0, sz); tc.line_to(sz, 0)
        tc.move_to(0, 0); tc.line_to(sz, sz)
        tc.stroke()
    elif kind == 4:  # horizontal rules
        tc.move_to(0, sz * 0.5); tc.line_to(sz, sz * 0.5)
        tc.stroke()
    else:  # stipple dots (staggered 2-row tile)
        tc.arc(step * 0.25, step * 0.5, 1.35, 0.0, math.tau)
        tc.fill()
        tc.arc(step * 1.25, step * 0.5, 1.35, 0.0, math.tau)
        tc.fill()
        tc.arc(step * 0.75, step * 1.5, 1.35, 0.0, math.tau)
        tc.fill()
        tc.arc(step * 1.75, step * 1.5, 1.35, 0.0, math.tau)
        tc.fill()

    pat = cairo.SurfacePattern(surf)
    pat.set_extend(cairo.EXTEND_REPEAT)
    pat.set_filter(cairo.FILTER_NEAREST)
    if len(_BALMA_HATCH_PATTERN_CACHE) >= _BALMA_HATCH_PATTERN_CACHE_MAX:
        _BALMA_HATCH_PATTERN_CACHE.pop(next(iter(_BALMA_HATCH_PATTERN_CACHE)))
    _BALMA_HATCH_PATTERN_CACHE[key] = pat
    return pat


def _draw_hatch_overlay(
    cr: cairo.Context,
    style_idx: int,
    rgba: tuple[float, float, float, float],
    spacing: float = 8.0,
) -> None:
    """Render crisp Balma Ch. 3 p. 201 hatch/pattern inside current Cairo path via cached tile."""
    pat = _get_balma_hatch_pattern(style_idx, rgba, spacing=spacing)
    cr.set_source(pat)
    cr.fill_preserve()


def _get_cached_vdi_metafile(data: bytes) -> tuple[dict[str, Any], tuple[float, float, float, float], str]:
    key = (len(data), hashlib.blake2b(data, digest_size=16).digest())
    cached = _PARSED_VDI_BYTES_CACHE.get(key)
    if cached is not None:
        return cached
    parsed = read_gem(data)
    records = parsed["records"]
    xmin, ymin, xmax, ymax = (
        float(parsed["xmin"]),
        float(parsed["ymin"]),
        float(parsed["xmax"]),
        float(parsed["ymax"]),
    )
    if xmax <= xmin or ymax <= ymin:
        min_x = float("inf")
        min_y = float("inf")
        max_x = float("-inf")
        max_y = float("-inf")
        for rec in records:
            if rec["command"] in (6, 7, 8, 9, 11, 114):
                for px, py in rec["points"]:
                    if px < min_x:
                        min_x = px
                    if px > max_x:
                        max_x = px
                    if py < min_y:
                        min_y = py
                    if py > max_y:
                        max_y = py
        if min_x <= max_x and min_y <= max_y:
            xmin, xmax, ymin, ymax = float(min_x), float(max_x), float(min_y), float(max_y)
        else:
            xmin, ymin, xmax, ymax = -4000.0, -2668.0, 4000.0, 2668.0
    sha = hashlib.sha384(data).hexdigest()
    entry = (parsed, (xmin, ymin, xmax, ymax), sha)
    if len(_PARSED_VDI_BYTES_CACHE) >= _PARSED_VDI_BYTES_CACHE_MAX:
        _PARSED_VDI_BYTES_CACHE.pop(next(iter(_PARSED_VDI_BYTES_CACHE)))
    _PARSED_VDI_BYTES_CACHE[key] = entry
    return entry


def render_vdi_metafile_full(
    cr: cairo.Context,
    data: bytes,
    width: float,
    height: float,
    *,
    padding: float = 16.0,
    mono_pattern_mode: bool = False,
    dark_bg: bool = True,
) -> dict[str, Any]:
    """Full-fidelity PyCairo renderer for 1990 PT 2.0 `.PTS` and `.GEM` VDI metafiles.

    Supports `v_setrgb` (138), `vs_color` (14), `vs_clip` (129), `vswr_mode` (32),
    `vst_font`/`vst_effects`/`vst_alignment`/`vst_point`, cached hatch/pattern fills,
    same-state polygon fill batching, and Balma Ch. 3 p. 201 monochrome pattern mode.
    """
    parsed, (xmin, ymin, xmax, ymax), data_sha384 = _get_cached_vdi_metafile(data)
    records = parsed["records"]

    span_x = max(1.0, xmax - xmin)
    span_y = max(1.0, ymax - ymin)
    uw = max(1.0, float(width) - 2.0 * padding)
    uh = max(1.0, float(height) - 2.0 * padding)
    scale = min(uw / span_x, uh / span_y)
    off_x = (width - span_x * scale) * 0.5
    off_y = (height - span_y * scale) * 0.5
    y_down = (parsed["coords"] == 2) or (parsed["yminc"] > parsed["ymaxc"])
    kx = scale
    bx = off_x - xmin * scale
    if y_down:
        ky = scale
        by = off_y - ymin * scale
    else:
        ky = -scale
        by = height - off_y + ymin * scale

    def tx(x: float) -> float:
        return x * kx + bx

    def ty(y: float) -> float:
        return y * ky + by

    cr.save()
    if mono_pattern_mode:
        cr.set_source_rgb(0.97, 0.97, 0.95)
    elif dark_bg:
        cr.set_source_rgb(0.055, 0.065, 0.105)
    else:
        cr.set_source_rgb(0.98, 0.98, 0.98)
    cr.rectangle(0.0, 0.0, width, height)
    cr.fill()

    palette = dict(VDI_PALETTE_RGB)
    active_rgb_override: tuple[float, float, float] | None = None
    line_color = 1
    line_width = 1.5
    line_type = 1
    fill_color = 4
    fill_interior = 1
    fill_style = 0
    fill_perim = 0
    text_color = 0
    text_font = 2
    text_pt = 14.0
    text_effects = 0
    text_halign = 0
    wr_mode = MD_REPLACE
    clip_pushed = False
    primitives = 0
    _last_font_key: tuple[str, int, int, float] | None = None

    def resolve_rgb(idx: int, use_override: bool = False) -> tuple[float, float, float]:
        if mono_pattern_mode:
            # High-contrast 1-bit monochrome simulation (Balma Ch. 3 p. 201)
            return (0.97, 0.97, 0.95) if (idx in (0, 15)) else (0.08, 0.09, 0.11)
        if use_override and active_rgb_override is not None:
            return active_rgb_override
        return palette.get(int(idx) & 15, (0.25, 0.55, 0.95))

    def set_line() -> None:
        r, g, b = resolve_rgb(line_color, use_override=False)
        cr.set_source_rgb(r, g, b)
        cr.set_line_width(max(1.0, min(8.0, line_width)))
        cr.set_line_cap(cairo.LINE_CAP_SQUARE)
        cr.set_line_join(cairo.LINE_JOIN_MITER)
        if line_type == 2:
            cr.set_dash([8.0, 4.0])
        elif line_type == 3:
            cr.set_dash([2.0, 4.0])
        elif line_type == 4:
            cr.set_dash([8.0, 3.0, 2.0, 3.0])
        elif line_type == 5:
            cr.set_dash([5.0, 5.0])
        else:
            cr.set_dash([])

    def paint_filled(force_fill: bool = False) -> None:
        nonlocal primitives
        if mono_pattern_mode:
            # Encode color index via distinct hatch pattern + ink outline for 1-bit legibility
            if fill_color in (11, 12, 1):
                cr.set_source_rgb(0.95, 0.95, 0.93)
                cr.fill_preserve()
            else:
                cr.set_source_rgb(0.98, 0.98, 0.97)
                cr.fill_preserve()
                _draw_hatch_overlay(cr, (fill_color + fill_style) % 6, (0.10, 0.11, 0.13, 0.85), spacing=7.0)
            cr.set_source_rgb(0.08, 0.09, 0.11)
            cr.set_line_width(1.2)
            cr.stroke()
            primitives += 1
            return
        if force_fill or fill_interior > 0:
            r, g, b = resolve_rgb(fill_color, use_override=True)
            if fill_interior in (2, 3):
                cr.set_source_rgba(r, g, b, 0.18)
                cr.fill_preserve()
                _draw_hatch_overlay(cr, fill_style, (r, g, b, 0.85))
                if fill_perim:
                    set_line()
                    cr.stroke()
                else:
                    cr.new_path()
            else:
                cr.set_source_rgb(r, g, b)
                if fill_perim:
                    cr.fill_preserve()
                    set_line()
                    cr.stroke()
                else:
                    cr.fill()
        else:
            set_line()
            cr.stroke()
        primitives += 1

    def draw_text(x: float, y: float, text: str, max_w: float | None = None) -> None:
        nonlocal primitives, _last_font_key
        if not text:
            return
        fam = "Monospace" if text_font == 1 else ("Serif" if text_font == 14 else "Sans")
        slant = cairo.FONT_SLANT_ITALIC if (text_effects & 0x04) else cairo.FONT_SLANT_NORMAL
        weight = cairo.FONT_WEIGHT_BOLD if (text_effects & 0x01) else cairo.FONT_WEIGHT_NORMAL
        # Scale point size relative to 10-inch slide width (720 pt)
        px_size = max(8.0, min(54.0, text_pt * (uw / 640.0)))
        fkey = (fam, int(slant), int(weight), px_size)
        if fkey != _last_font_key:
            cr.select_font_face(fam, slant, weight)
            cr.set_font_size(px_size)
            _last_font_key = fkey
        ext = cr.text_extents(text)
        if max_w is not None and max_w > 12.0 and ext.width > max_w:
            for _ in range(4):
                if ext.width <= max_w or px_size <= 7.0:
                    break
                px_size = max(7.0, px_size * (max_w / ext.width) * 0.985)
                cr.set_font_size(px_size)
                _last_font_key = (fam, int(slant), int(weight), px_size)
                ext = cr.text_extents(text)
        dx_pos = x * kx + bx
        dy_pos = y * ky + by
        if text_halign == 1:
            dx_pos -= ext.width * 0.5
        elif text_halign == 2:
            dx_pos -= ext.width
        if mono_pattern_mode:
            cr.set_source_rgb(0.06, 0.07, 0.09)
        else:
            r, g, b = resolve_rgb(text_color, use_override=False)
            alpha = 0.58 if (text_effects & 0x02) else 1.0
            cr.set_source_rgba(r, g, b, alpha)
        cr.move_to(dx_pos, dy_pos)
        cr.show_text(text)
        if text_effects & 0x08:
            cr.set_line_width(max(1.0, px_size * 0.07))
            cr.move_to(dx_pos, dy_pos + 2.5)
            cr.line_to(dx_pos + ext.width, dy_pos + 2.5)
            cr.stroke()
        primitives += 1

    _move_to = cr.move_to
    _line_to = cr.line_to
    _close_path = cr.close_path

    for rec in records:
        op = int(rec["command"])
        sub = int(rec["subcommand"])
        pts = rec["points"]
        ints = rec["integers"]

        if op == 14 and len(ints) >= 4:  # vs_color
            palette[int(ints[0]) & 15] = (
                max(0.0, min(1.0, ints[1] / 1000.0)),
                max(0.0, min(1.0, ints[2] / 1000.0)),
                max(0.0, min(1.0, ints[3] / 1000.0)),
            )
            active_rgb_override = None
        elif op == 138 and len(ints) >= 3:  # PT 2.0 v_setrgb (0..1000)
            active_rgb_override = (
                max(0.0, min(1.0, ints[0] / 1000.0)),
                max(0.0, min(1.0, ints[1] / 1000.0)),
                max(0.0, min(1.0, ints[2] / 1000.0)),
            )
        elif op == 32 and ints:
            wr_mode = int(ints[0])
            if wr_mode == MD_XOR:
                cr.set_operator(cairo.OPERATOR_DIFFERENCE)
            else:
                cr.set_operator(cairo.OPERATOR_OVER)
        elif op == 129 and ints:
            if clip_pushed:
                cr.restore()
                clip_pushed = False
            if ints[0] != 0 and len(pts) >= 2:
                cr.save()
                cx0, cx1 = sorted((pts[0][0] * kx + bx, pts[1][0] * kx + bx))
                cy0, cy1 = sorted((pts[0][1] * ky + by, pts[1][1] * ky + by))
                cr.rectangle(cx0, cy0, max(1.0, cx1 - cx0), max(1.0, cy1 - cy0))
                cr.clip()
                clip_pushed = True
        elif op == 15 and ints:
            line_type = int(ints[0])
        elif op == 16 and pts:
            line_width = max(1.0, abs(float(pts[0][0])) * max(0.35, scale * 6.0))
        elif op == 17 and ints:
            line_color = int(ints[0])
        elif op == 21 and ints:
            text_font = int(ints[0])
        elif op == 22 and ints:
            text_color = int(ints[0])
        elif op == 23 and ints:
            fill_interior = int(ints[0])
        elif op == 24 and ints:
            fill_style = int(ints[0])
        elif op == 25 and ints:
            fill_color = int(ints[0])
            active_rgb_override = None
        elif op == 39 and ints:
            text_halign = int(ints[0])
        elif op == 104 and ints:
            fill_perim = int(ints[0])
        elif op == 106 and ints:
            text_effects = int(ints[0])
        elif op == 107 and ints:
            text_pt = max(6.0, min(72.0, float(ints[0])))
        elif op == 12 and pts:
            text_pt = max(6.0, min(72.0, abs(float(pts[0][1])) * scale))
        elif op == 6 and len(pts) >= 2:  # v_pline
            set_line()
            _move_to(pts[0][0] * kx + bx, pts[0][1] * ky + by)
            for x, y in pts[1:]:
                _line_to(x * kx + bx, y * ky + by)
            cr.stroke()
            primitives += 1
        elif op == 7 and pts:  # v_pmarker
            r, g, b = resolve_rgb(line_color)
            cr.set_source_rgb(r, g, b)
            for x, y in pts:
                cr.arc(x * kx + bx, y * ky + by, 2.5, 0.0, math.tau)
                cr.fill()
            primitives += len(pts)
        elif op == 8 and pts and ints:  # v_gtext
            txt = "".join(chr(c & 0x7F) for c in ints if 32 <= (c & 0x7F) <= 126)
            draw_text(pts[0][0], pts[0][1], txt)
        elif op == 9 and len(pts) >= 3:  # v_fillarea (keep local bbox per polygon for fast Pixman fills)
            _move_to(pts[0][0] * kx + bx, pts[0][1] * ky + by)
            for x, y in pts[1:]:
                _line_to(x * kx + bx, y * ky + by)
            _close_path()
            paint_filled(force_fill=False)
        elif op == 114 and len(pts) >= 2:  # vr_recfl
            rx0, rx1 = sorted((tx(pts[0][0]), tx(pts[1][0])))
            ry0, ry1 = sorted((ty(pts[0][1]), ty(pts[1][1])))
            cr.rectangle(rx0, ry0, max(1.0, rx1 - rx0), max(1.0, ry1 - ry0))
            paint_filled(force_fill=True)
        elif op == 11 and pts:  # GDPs
            if sub == 1 and len(pts) >= 2:  # v_bar
                rx0, rx1 = sorted((tx(pts[0][0]), tx(pts[1][0])))
                ry0, ry1 = sorted((ty(pts[0][1]), ty(pts[1][1])))
                cr.rectangle(rx0, ry0, max(1.0, rx1 - rx0), max(1.0, ry1 - ry0))
                paint_filled(force_fill=True)
            elif sub in (2, 3, 4) and len(pts) >= 2:  # arc/pie/circle
                cx, cy = tx(pts[0][0]), ty(pts[0][1])
                rad = max(1.0, abs(float(pts[-1][0])) * scale)
                if sub == 4:
                    cr.new_sub_path()
                    cr.arc(cx, cy, rad, 0.0, math.tau)
                    paint_filled(force_fill=False)
                else:
                    a0 = math.radians(float(ints[0]) / 10.0) if len(ints) >= 1 else 0.0
                    a1 = math.radians(float(ints[1]) / 10.0) if len(ints) >= 2 else math.tau
                    if sub == 3:
                        cr.move_to(cx, cy)
                    cr.arc(cx, cy, rad, -a1, -a0)
                    if sub == 3:
                        cr.close_path()
                        paint_filled(force_fill=False)
                    else:
                        set_line()
                        cr.stroke()
                        primitives += 1
            elif sub in (5, 6, 7) and len(pts) >= 2:  # ellipse/ellarc/ellpie
                cx, cy = tx(pts[0][0]), ty(pts[0][1])
                rx = max(1.0, abs(float(pts[1][0])) * scale)
                ry = max(1.0, abs(float(pts[1][1])) * scale)
                cr.save()
                cr.translate(cx, cy)
                cr.scale(rx, ry)
                if sub == 5:
                    cr.new_sub_path()
                    cr.arc(0.0, 0.0, 1.0, 0.0, math.tau)
                    cr.close_path()
                    cr.restore()
                    paint_filled(force_fill=False)
                else:
                    a0 = math.radians(float(ints[0]) / 10.0) if len(ints) >= 1 else 0.0
                    a1 = math.radians(float(ints[1]) / 10.0) if len(ints) >= 2 else math.tau
                    if sub == 7:
                        cr.move_to(0.0, 0.0)
                    cr.arc(0.0, 0.0, 1.0, -a1, -a0)
                    if sub == 7:
                        cr.close_path()
                        cr.restore()
                        paint_filled(force_fill=False)
                    else:
                        cr.restore()
                        set_line()
                        cr.stroke()
                        primitives += 1
            elif sub in (8, 9) and len(pts) >= 2:  # v_rbox / v_rfbox
                rx0, rx1 = sorted((tx(pts[0][0]), tx(pts[1][0])))
                ry0, ry1 = sorted((ty(pts[0][1]), ty(pts[1][1])))
                wb, hb = max(2.0, rx1 - rx0), max(2.0, ry1 - ry0)
                rad = min(wb, hb) * 0.14
                cr.new_sub_path()
                cr.arc(rx1 - rad, ry0 + rad, rad, -math.pi * 0.5, 0.0)
                cr.arc(rx1 - rad, ry1 - rad, rad, 0.0, math.pi * 0.5)
                cr.arc(rx0 + rad, ry1 - rad, rad, math.pi * 0.5, math.pi)
                cr.arc(rx0 + rad, ry0 + rad, rad, math.pi, math.pi * 1.5)
                cr.close_path()
                if sub == 9:
                    paint_filled(force_fill=True)
                else:
                    set_line()
                    cr.stroke()
                    primitives += 1
            elif sub == 10 and pts and len(ints) > 2:  # v_justified
                txt = "".join(chr(c & 0x7F) for c in ints[2:] if 32 <= (c & 0x7F) <= 126).strip()
                max_w = abs(float(pts[1][0])) * scale if len(pts) >= 2 and pts[1][0] != 0 else None
                draw_text(pts[0][0], pts[0][1], txt, max_w=max_w)

    if clip_pushed:
        cr.restore()
    cr.restore()
    return {
        "record_count": len(records),
        "primitives_drawn": primitives,
        "mono_pattern_mode": mono_pattern_mode,
        "sha384": data_sha384,
    }


def load_ptp_deck_native(ptp_path: Path) -> dict[str, Any]:
    """Load an authentic 1990 PT 2.0 `.PTP` manifest and resolve its `.PTS` slide binaries."""
    p = Path(ptp_path)
    raw = p.read_bytes()
    parsed = parse_pt2_ptp_manifest(raw)
    base_dir = p.parent

    # Locate subdirectory matching deck stem (e.g. SAMPLE01.PTP -> SAMPLES/sample01.ptp/ or CERNDECK/)
    candidate_dirs = [base_dir]
    if (base_dir / p.name).is_dir():
        candidate_dirs.insert(0, base_dir / p.name)
    for sub_name in ("CERNDECK", "SAMPLES", p.stem):
        cand = base_dir / sub_name
        if cand.is_dir():
            candidate_dirs.append(cand)
            if (cand / p.name.lower()).is_dir():
                candidate_dirs.insert(0, cand / p.name.lower())
            if (cand / p.name).is_dir():
                candidate_dirs.insert(0, cand / p.name)

    # Also inspect DOS path directory leaf from manifest (e.g. C:\PT\CERNDECK\VISUAL01.PTS)
    for sl in parsed["slides"]:
        parts = [seg for seg in sl["dos_path"].split("\\") if seg]
        if len(parts) >= 2:
            leaf_dir = parts[-2]
            for root_cand in (base_dir, base_dir.parent):
                for variant in (leaf_dir, leaf_dir.lower(), leaf_dir.upper()):
                    d = root_cand / variant
                    if d.is_dir() and d not in candidate_dirs:
                        candidate_dirs.insert(0, d)

    resolved_slides: list[dict[str, Any]] = []
    for idx, sl in enumerate(parsed["slides"], start=1):
        fname = sl["filename"]
        found_path: Path | None = None
        for d in candidate_dirs:
            for variant in (fname, fname.lower(), fname.upper()):
                fp = d / variant
                if fp.is_file():
                    found_path = fp
                    break
            if found_path is not None:
                break
        if found_path is None:
            continue
        blob = found_path.read_bytes()
        summary = decode_gem_metafile(blob)
        title = summary["text_samples"][1] if len(summary["text_samples"]) > 1 else (
            summary["text_samples"][0] if summary["text_samples"] else found_path.stem
        )
        resolved_slides.append(
            {
                "index": idx,
                "name": found_path.stem.upper(),
                "title": title[:64],
                "path": str(found_path),
                "bytes": blob,
                "size_bytes": len(blob),
                "record_count": summary["record_count"],
                "sha384": hashlib.sha384(blob).hexdigest(),
            }
        )

    return {
        "contract": BALMA_VDI_OPT_CONTRACT,
        "ptp_path": str(p),
        "version": parsed["version"],
        "declared_slide_count": parsed["declared_slide_count"],
        "resolved_slide_count": len(resolved_slides),
        "slides": resolved_slides,
        "sha384": hashlib.sha384(raw).hexdigest(),
    }


# ---------------------------------------------------------------------------
# Layer 3: Interactive Vector Overlay + 4-Plane "Slide Projector" MFDB Compositor
# ---------------------------------------------------------------------------


VALID_OVERLAY_KINDS: tuple[str, ...] = ("rect", "ellipse", "arrow", "line", "text", "highlight")
OVERLAY_COLOR_SWATCHES: dict[str, tuple[float, float, float]] = {
    "blue": (0.23, 0.51, 0.96),
    "pink": (0.93, 0.28, 0.60),
    "cyan": (0.08, 0.78, 0.86),
    "amber": (0.95, 0.74, 0.14),
    "emerald": (0.14, 0.74, 0.44),
    "white": (0.96, 0.97, 0.99),
    "ink": (0.08, 0.09, 0.12),
}
OVERLAY_COLOR_TO_VDI: dict[str, int] = {
    "blue": 4, "pink": 7, "cyan": 5, "amber": 6, "emerald": 3, "white": 0, "ink": 1,
}


@dataclass
class SlideOverlayObject:
    """Interactive vector annotation living on Plane 2 of a Presentation Team slide.

    Coordinates are normalized [0.0..1.0] in World Space so annotations stay
    aspect-locked across 16:9 canvas, thumbnails, PDF export, and 1990 `.PTS` compile.
    """

    obj_id: str
    kind: str = "rect"  # rect | ellipse | arrow | line | text | highlight
    nx: float = 0.12
    ny: float = 0.20
    nw: float = 0.26
    nh: float = 0.16
    label: str = "Annotation"
    color: str = "blue"
    filled: bool = True
    hatch_style: int = 0  # 0=solid tint, 1..5=Balma Ch.3 hatch patterns
    stroke_width: float = 2.0
    hidden: bool = False

    def pixel_rect(self, cw: float, ch: float) -> GRect:
        x = int(round(self.nx * cw))
        y = int(round(self.ny * ch))
        w = max(14, int(round(self.nw * cw)))
        h = max(14, int(round(self.nh * ch)))
        return GRect(x, y, w, h)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "SlideOverlayObject":
        kind = str(raw.get("kind") or "rect").lower()
        if kind not in VALID_OVERLAY_KINDS:
            kind = "rect"
        color = str(raw.get("color") or "blue").lower()
        if color not in OVERLAY_COLOR_SWATCHES:
            color = "blue"
        return cls(
            obj_id=str(raw.get("obj_id") or "OBJ01"),
            kind=kind,
            nx=max(0.0, min(0.95, float(raw.get("nx", 0.12)))),
            ny=max(0.0, min(0.95, float(raw.get("ny", 0.20)))),
            nw=max(0.03, min(0.95, float(raw.get("nw", 0.26)))),
            nh=max(0.03, min(0.95, float(raw.get("nh", 0.16)))),
            label=str(raw.get("label") or ""),
            color=color,
            filled=bool(raw.get("filled", True)),
            hatch_style=int(raw.get("hatch_style", 0)) % 6,
            stroke_width=max(1.0, min(6.0, float(raw.get("stroke_width", 2.0)))),
            hidden=bool(raw.get("hidden", False)),
        )


def render_overlay_object(
    cr: cairo.Context,
    obj: SlideOverlayObject,
    cw: float,
    ch: float,
    *,
    mono_pattern_mode: bool = False,
) -> None:
    """Render one Plane-2 interactive vector annotation onto Cairo."""
    if obj.hidden:
        return
    r = obj.pixel_rect(cw, ch)
    rgb = (0.08, 0.09, 0.12) if mono_pattern_mode else OVERLAY_COLOR_SWATCHES.get(obj.color, (0.23, 0.51, 0.96))
    cr.save()
    cr.new_path()
    cr.set_line_width(obj.stroke_width)

    if obj.kind == "highlight":
        cr.rectangle(r.x, r.y, r.w, r.h)
        if mono_pattern_mode:
            _draw_hatch_overlay(cr, 1, (0.08, 0.09, 0.12, 0.55), spacing=6.0)
            cr.set_source_rgb(0.08, 0.09, 0.12)
            cr.set_dash([5.0, 3.0])
            cr.stroke()
        else:
            cr.set_source_rgba(rgb[0], rgb[1], rgb[2], 0.20)
            cr.fill_preserve()
            cr.set_source_rgba(rgb[0], rgb[1], rgb[2], 0.85)
            cr.set_dash([6.0, 3.0])
            cr.stroke()
    elif obj.kind == "rect":
        cr.rectangle(r.x, r.y, r.w, r.h)
        if obj.filled:
            if mono_pattern_mode or obj.hatch_style > 0:
                cr.set_source_rgba(rgb[0], rgb[1], rgb[2], 0.08 if not mono_pattern_mode else 0.0)
                cr.fill_preserve()
                _draw_hatch_overlay(cr, max(1, obj.hatch_style), (rgb[0], rgb[1], rgb[2], 0.65))
            else:
                cr.set_source_rgba(rgb[0], rgb[1], rgb[2], 0.18)
                cr.fill_preserve()
        cr.set_source_rgba(rgb[0], rgb[1], rgb[2], 0.95)
        cr.stroke()
    elif obj.kind == "ellipse":
        cx = r.x + r.w * 0.5
        cy = r.y + r.h * 0.5
        cr.save()
        cr.translate(cx, cy)
        cr.scale(max(1.0, r.w * 0.5), max(1.0, r.h * 0.5))
        cr.new_sub_path()
        cr.arc(0.0, 0.0, 1.0, 0.0, math.tau)
        cr.close_path()
        cr.restore()
        if obj.filled:
            if mono_pattern_mode or obj.hatch_style > 0:
                _draw_hatch_overlay(cr, max(1, obj.hatch_style), (rgb[0], rgb[1], rgb[2], 0.65))
            else:
                cr.set_source_rgba(rgb[0], rgb[1], rgb[2], 0.18)
                cr.fill_preserve()
        cr.set_source_rgba(rgb[0], rgb[1], rgb[2], 0.95)
        cr.stroke()
    elif obj.kind in ("line", "arrow"):
        x0, y0 = float(r.x), float(r.y + r.h)
        x1, y1 = float(r.x + r.w), float(r.y)
        cr.set_source_rgba(rgb[0], rgb[1], rgb[2], 0.96)
        cr.move_to(x0, y0)
        cr.line_to(x1, y1)
        cr.stroke()
        if obj.kind == "arrow":
            ang = math.atan2(y1 - y0, x1 - x0)
            head = max(9.0, min(18.0, math.hypot(r.w, r.h) * 0.14))
            cr.move_to(x1, y1)
            cr.line_to(x1 - head * math.cos(ang - 0.42), y1 - head * math.sin(ang - 0.42))
            cr.line_to(x1 - head * math.cos(ang + 0.42), y1 - head * math.sin(ang + 0.42))
            cr.close_path()
            cr.fill()
    elif obj.kind == "text":
        cr.rectangle(r.x, r.y, r.w, r.h)
        cr.set_source_rgba(0.06, 0.07, 0.10, 0.80) if not mono_pattern_mode else cr.set_source_rgb(0.98, 0.98, 0.96)
        cr.fill_preserve()
        cr.set_source_rgba(rgb[0], rgb[1], rgb[2], 0.92)
        cr.set_line_width(1.4)
        cr.stroke()

    if obj.label.strip():
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        fs = max(10.0, min(20.0, r.h * 0.28 if obj.kind != "text" else r.h * 0.46))
        cr.set_font_size(fs)
        ext = cr.text_extents(obj.label)
        if ext.width > max(20.0, r.w - 12.0):
            fs = max(8.5, fs * ((r.w - 12.0) / max(1.0, ext.width)))
            cr.set_font_size(fs)
            ext = cr.text_extents(obj.label)
        tx = r.x + (r.w - ext.width) * 0.5 - ext.x_bearing
        ty = r.y + (r.h + ext.height) * 0.5
        cr.set_source_rgb(0.06, 0.07, 0.09) if mono_pattern_mode else cr.set_source_rgb(0.96, 0.97, 0.99)
        cr.move_to(tx, ty)
        cr.show_text(obj.label)
    cr.restore()


def draw_balma_selection_handles(cr: cairo.Context, rect: GRect) -> dict[str, GRect]:
    """Draw Balma Ch. 6 pp. 355-356 8-handle selection box (corners=move, midpoints=scale)."""
    hs = 7
    half = hs // 2
    x0, y0, x1, y1 = rect.x, rect.y, rect.x + rect.w, rect.y + rect.h
    xm, ym = (x0 + x1) // 2, (y0 + y1) // 2
    handles = {
        "nw": GRect(x0 - half, y0 - half, hs, hs),
        "ne": GRect(x1 - half, y0 - half, hs, hs),
        "sw": GRect(x0 - half, y1 - half, hs, hs),
        "se": GRect(x1 - half, y1 - half, hs, hs),
        "n": GRect(xm - half, y0 - half, hs, hs),
        "s": GRect(xm - half, y1 - half, hs, hs),
        "w": GRect(x0 - half, ym - half, hs, hs),
        "e": GRect(x1 - half, ym - half, hs, hs),
    }
    cr.save()
    cr.set_source_rgba(0.95, 0.30, 0.62, 0.95)
    cr.set_line_width(1.3)
    cr.set_dash([4.0, 3.0])
    cr.rectangle(x0 - 1.5, y0 - 1.5, rect.w + 3.0, rect.h + 3.0)
    cr.stroke()
    cr.set_dash([])
    for key, hr in handles.items():
        # Corners = filled Pink (move/corner scale), Midpoints = filled Blue (edge scale)
        if key in ("nw", "ne", "sw", "se"):
            cr.set_source_rgb(0.95, 0.30, 0.62)
        else:
            cr.set_source_rgb(0.23, 0.51, 0.96)
        cr.rectangle(hr.x, hr.y, hr.w, hr.h)
        cr.fill_preserve()
        cr.set_source_rgb(1.0, 1.0, 1.0)
        cr.set_line_width(1.0)
        cr.stroke()
    cr.restore()
    return handles


def hit_test_selection_handle(rect: GRect, mx: int, my: int, tol: int = 6) -> str | None:
    x0, y0, x1, y1 = rect.x, rect.y, rect.x + rect.w, rect.y + rect.h
    xm, ym = (x0 + x1) // 2, (y0 + y1) // 2
    pts = {
        "nw": (x0, y0), "ne": (x1, y0), "sw": (x0, y1), "se": (x1, y1),
        "n": (xm, y0), "s": (xm, y1), "w": (x0, ym), "e": (x1, ym),
    }
    for name, (hx, hy) in pts.items():
        if abs(mx - hx) <= tol and abs(my - hy) <= tol:
            return name
    return None


@dataclass
class CompositorTelemetry:
    """Measured frame & cache performance telemetry for the Balma-Fitler HUD."""

    backend: str = "python_lockstep"
    bg_hits: int = 0
    bg_misses: int = 0
    slide_hits: int = 0
    slide_misses: int = 0
    thumb_hits: int = 0
    thumb_misses: int = 0
    last_frame_ms: float = 0.0
    last_frame_cache_status: str = "COLD"
    last_dirty_savings_pct: float = 0.0
    last_blit_rects: int = 0
    last_dedup_pct: float = 0.0
    last_diff_pixels: int = 0
    last_diff_pct: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class SlideProjectorCompositor:
    """Balma Ch. 5 "Slide Projector + Elastic Frame" 4-Plane MFDB Compositor.

    Caches:
      - Plane 0 (`_bg_cache`): Master Fountain Backdrop MFDBs (LRU 16)
      - Plane 1 (`_slide_cache`): Rendered Base Slide MFDBs (LRU 24)
      - Thumbnail Cache (`_thumb_cache`): Incremental Per-Slide Thumbnails (LRU 128)
      - Undo/Redo stacks per slide key (N-level snapshots, Balma Ch. 6 p. 343)
    """

    def __init__(self, *, kernel: BalmaVdiOptKernel | None = None) -> None:
        self.kernel = kernel or get_vdi_opt_kernel()
        self._bg_cache: OrderedDict[str, cairo.ImageSurface] = OrderedDict()
        self._slide_cache: OrderedDict[str, cairo.ImageSurface] = OrderedDict()
        self._thumb_cache: OrderedDict[str, cairo.ImageSurface] = OrderedDict()
        self._overlays: dict[str, list[SlideOverlayObject]] = {}
        self._undo_stacks: dict[str, list[list[dict[str, Any]]]] = {}
        self._redo_stacks: dict[str, list[list[dict[str, Any]]]] = {}
        self.telemetry = CompositorTelemetry(backend=self.kernel.backend_mode)

    @staticmethod
    def _lru_put(cache: OrderedDict[str, cairo.ImageSurface], key: str, surf: cairo.ImageSurface, max_items: int) -> None:
        cache[key] = surf
        cache.move_to_end(key)
        while len(cache) > max_items:
            cache.popitem(last=False)

    def get_overlays(self, slide_key: str) -> list[SlideOverlayObject]:
        return self._overlays.setdefault(slide_key, [])

    def push_undo_snapshot(self, slide_key: str) -> None:
        snap = [o.to_dict() for o in self.get_overlays(slide_key)]
        stack = self._undo_stacks.setdefault(slide_key, [])
        stack.append(snap)
        if len(stack) > 32:
            stack.pop(0)
        self._redo_stacks[slide_key] = []

    def undo(self, slide_key: str) -> bool:
        stack = self._undo_stacks.get(slide_key)
        if not stack:
            return False
        cur = [o.to_dict() for o in self.get_overlays(slide_key)]
        self._redo_stacks.setdefault(slide_key, []).append(cur)
        prev = stack.pop()
        self._overlays[slide_key] = [SlideOverlayObject.from_dict(d) for d in prev]
        return True

    def redo(self, slide_key: str) -> bool:
        stack = self._redo_stacks.get(slide_key)
        if not stack:
            return False
        cur = [o.to_dict() for o in self.get_overlays(slide_key)]
        self._undo_stacks.setdefault(slide_key, []).append(cur)
        nxt = stack.pop()
        self._overlays[slide_key] = [SlideOverlayObject.from_dict(d) for d in nxt]
        return True

    def overlay_digest(self, slide_key: str) -> str:
        objs = self._overlays.get(slide_key)
        if not objs:
            return "empty"
        return canonical_sha384([o.to_dict() for o in objs])[:16]

    def get_or_render_backdrop(
        self,
        cache_key: str,
        width: int,
        height: int,
        render_fn: Any,
    ) -> cairo.ImageSurface:
        w = max(16, int(width))
        h = max(16, int(height))
        full_key = f"{cache_key}:{w}x{h}"
        hit = self._bg_cache.get(full_key)
        if hit is not None:
            self._bg_cache.move_to_end(full_key)
            self.telemetry.bg_hits += 1
            return hit
        self.telemetry.bg_misses += 1
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        cr = cairo.Context(surf)
        render_fn(cr, float(w), float(h))
        self._lru_put(self._bg_cache, full_key, surf, 16)
        return surf

    def get_or_render_base_slide(
        self,
        cache_key: str,
        width: int,
        height: int,
        render_fn: Any,
    ) -> tuple[cairo.ImageSurface, bool]:
        w = max(16, int(width))
        h = max(16, int(height))
        full_key = f"{cache_key}:{w}x{h}"
        hit = self._slide_cache.get(full_key)
        if hit is not None:
            self._slide_cache.move_to_end(full_key)
            self.telemetry.slide_hits += 1
            return (hit, True)
        self.telemetry.slide_misses += 1
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        cr = cairo.Context(surf)
        render_fn(cr, float(w), float(h))
        self._lru_put(self._slide_cache, full_key, surf, 24)
        return (surf, False)

    def get_or_render_thumbnail(
        self,
        cache_key: str,
        width: int,
        height: int,
        render_fn: Any,
    ) -> tuple[cairo.ImageSurface, bool]:
        w = max(16, int(width))
        h = max(16, int(height))
        full_key = f"{cache_key}:{w}x{h}"
        hit = self._thumb_cache.get(full_key)
        if hit is not None:
            self._thumb_cache.move_to_end(full_key)
            self.telemetry.thumb_hits += 1
            return (hit, True)
        self.telemetry.thumb_misses += 1
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        cr = cairo.Context(surf)
        render_fn(cr, float(w), float(h))
        self._lru_put(self._thumb_cache, full_key, surf, 128)
        return (surf, False)

    def hit_test_overlay(self, slide_key: str, cw: float, ch: float, mx: int, my: int) -> int:
        """Use C99 flat 24-byte AES OBJECT tree (`dri_objc_find`) to pick topmost annotation."""
        objs = self.get_overlays(slide_key)
        work = GRect(0, 0, max(1, int(cw)), max(1, int(ch)))
        entries = [
            (o.pixel_rect(cw, ch), OF_HIDETREE if o.hidden else OF_SELECTABLE, OS_OUTLINED)
            for o in objs
        ]
        return self.kernel.objc_find_rects(work, entries, int(mx), int(my))

    def resolve_cursor_form(
        self,
        slide_key: str,
        cw: float,
        ch: float,
        mx: int,
        my: int,
        *,
        active_tool: str = "select",
        selected_idx: int = -1,
        busy: bool = False,
    ) -> int:
        """Zero-polling Balma Table 6.1 (p. 352) + Ch. 5 MU_M1 cursor form resolver."""
        if busy:
            return MOUSE_HOURGLASS
        if mx < 0 or my < 0 or mx >= int(cw) or my >= int(ch):
            return MOUSE_ARROW
        if active_tool == "text":
            return MOUSE_TEXT_BAR
        if active_tool in ("rect", "ellipse", "arrow", "line", "highlight"):
            return MOUSE_THIN_CROSSHAIR
        objs = self.get_overlays(slide_key)
        if 0 <= selected_idx < len(objs):
            srect = objs[selected_idx].pixel_rect(cw, ch)
            if hit_test_selection_handle(srect, mx, my) is not None:
                return MOUSE_POINTING_HAND
            if srect.x <= mx < srect.x + srect.w and srect.y <= my < srect.y + srect.h:
                return MOUSE_FLAT_HAND
        hit = self.hit_test_overlay(slide_key, cw, ch, mx, my)
        return MOUSE_FLAT_HAND if hit >= 0 else MOUSE_ARROW

    def composite_frame(
        self,
        cr: cairo.Context,
        base_surface: cairo.ImageSurface,
        slide_key: str,
        *,
        was_cache_hit: bool = True,
        selected_idx: int = -1,
        rubberband_rect: GRect | None = None,
        dirty_rects: Sequence[GRect] | None = None,
        occluders: Sequence[GRect] | None = None,
        mono_pattern_mode: bool = False,
    ) -> dict[str, Any]:
        """Composite Plane 1 MFDB + Plane 2 overlays + Plane 3 handles via double rc_intersect."""
        t0 = time.perf_counter()
        cw = base_surface.get_width()
        ch = base_surface.get_height()
        work = GRect(0, 0, cw, ch)
        total_px = max(1, cw * ch)

        if dirty_rects:
            vis = self.kernel.rectlist_subtract(work, occluders or ())
            blits, clipped_px = self.kernel.dirty_clip_list(dirty_rects, work, vis)
            savings_pct = round(100.0 * max(0, total_px - clipped_px) / total_px, 1)
        else:
            blits = [work]
            clipped_px = total_px
            savings_pct = 0.0

        objs = self.get_overlays(slide_key)
        for clip_box in blits:
            cr.save()
            cr.rectangle(clip_box.x, clip_box.y, clip_box.w, clip_box.h)
            cr.clip()
            # Plane 1: direct opaque S_ONLY RAM-to-screen MFDB blit (zero alpha blend, zero vector replay!)
            cr.set_operator(cairo.OPERATOR_SOURCE)
            cr.set_source_surface(base_surface, 0.0, 0.0)
            cr.paint()
            cr.set_operator(cairo.OPERATOR_OVER)
            # Plane 2: repaint ONLY overlays whose dirty bbox intersects clip_box
            for obj in objs:
                if obj.hidden:
                    continue
                ob_box = self.kernel.objc_dirty_bbox(obj.pixel_rect(cw, ch), OS_OUTLINED)
                if self.kernel.rc_intersect(clip_box, ob_box) is not None:
                    render_overlay_object(cr, obj, cw, ch, mono_pattern_mode=mono_pattern_mode)
            # Plane 3: selection handles & rubberband
            if 0 <= selected_idx < len(objs) and not objs[selected_idx].hidden:
                draw_balma_selection_handles(cr, objs[selected_idx].pixel_rect(cw, ch))
            if rubberband_rect is not None and rubberband_rect.w > 1 and rubberband_rect.h > 1:
                cr.save()
                cr.set_source_rgba(0.23, 0.51, 0.96, 0.95)
                cr.set_line_width(1.5)
                cr.set_dash([5.0, 3.0])
                cr.rectangle(rubberband_rect.x, rubberband_rect.y, rubberband_rect.w, rubberband_rect.h)
                cr.stroke()
                cr.restore()
            cr.restore()

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.telemetry.last_frame_ms = round(elapsed_ms, 3)
        self.telemetry.last_frame_cache_status = "MFDB HIT" if was_cache_hit else "MFDB BUILD"
        self.telemetry.last_dirty_savings_pct = savings_pct
        self.telemetry.last_blit_rects = len(blits)
        return {
            "elapsed_ms": elapsed_ms,
            "cache_hit": was_cache_hit,
            "blit_rects": len(blits),
            "clipped_pixels": clipped_px,
            "dirty_savings_pct": savings_pct,
        }

    def diff_surfaces_vro_cpyfm(
        self,
        surf_a: cairo.ImageSurface,
        surf_b: cairo.ImageSurface,
        *,
        logic_op: int = ROP_S_XOR_D,
    ) -> tuple[cairo.ImageSurface, dict[str, Any]]:
        """Run C99 `vro_cpyfm` 16-op pixel diff (`S_XOR_D` by default) between two slides."""
        t0 = time.perf_counter()
        w = min(surf_a.get_width(), surf_b.get_width())
        h = min(surf_a.get_height(), surf_b.get_height())
        out = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        # Copy B into out, then apply logic_op(A, out) -> out
        self.kernel.vro_cpyfm_surfaces(ROP_S_ONLY, surf_b, out, w=w, h=h)
        changed = self.kernel.vro_cpyfm_surfaces(logic_op, surf_a, out, w=w, h=h)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        total = max(1, w * h)
        diff_pct = round(100.0 * changed / total, 2)
        self.telemetry.last_diff_pixels = changed
        self.telemetry.last_diff_pct = diff_pct
        return (
            out,
            {
                "backend": self.kernel.backend_mode,
                "logic_op": int(logic_op),
                "logic_name": ROP_MODE_NAMES.get(int(logic_op) & 15, "S_XOR_D"),
                "width": w,
                "height": h,
                "changed_pixels": changed,
                "total_pixels": total,
                "diff_pct": diff_pct,
                "elapsed_ms": round(elapsed_ms, 3),
            },
        )


# ---------------------------------------------------------------------------
# Deck -> Optimized 1990 Presentation Team 2.0 (.PTP + .PTS) Compiler
# ---------------------------------------------------------------------------


def compile_deck_to_pt2_optimized(
    deck: Any,
    out_dir: Path,
    *,
    events: Sequence[Mapping[str, Any]] = (),
    overlays_by_slide: Mapping[str, Sequence[SlideOverlayObject]] | None = None,
    deck_name: str | None = None,
    dos_parent_dir: str = "C:\\PT",
    kernel: BalmaVdiOptKernel | None = None,
) -> dict[str, Any]:
    """Compile a native `GemPresentationDeck` + Plane-2 Draw annotations into 1990 PT 2.0 `.PTP`/`.PTS`.

    Uses `AppendixFMetafileCompiler` so every slide obeys Balma Ch. 6 metafile laws
    and deduplicates redundant modal VDI opcodes via the C99 virtual workstation cache.
    """
    k = kernel or get_vdi_opt_kernel()
    raw_name = deck_name or getattr(deck, "name", "GEMOPT") or "GEMOPT"
    safe_name = "".join(ch for ch in str(raw_name).upper() if ch.isalnum())[:8] or "GEMOPT"
    deck_dir = Path(out_dir) / safe_name
    deck_dir.mkdir(parents=True, exist_ok=True)
    dos_dir = f"{dos_parent_dir.rstrip(chr(92))}\\{safe_name}"
    ptp_filename = f"{safe_name}.PTP"

    slides = list(getattr(deck, "slides", ()) or ())
    if not slides:
        raise ValueError("deck contains zero slides")

    # Compute real grounded summary metrics from events (zero fabricated metrics)
    n_ev = len(events)
    n_ok = sum(1 for e in events if e.get("is_correct") is True or str(e.get("outcome", "")).upper() == "OK")
    models = sorted({str(e.get("model", "")) for e in events if e.get("model")})
    acc_str = f"{100.0 * n_ok / n_ev:.1f}% ({n_ok}/{n_ev})" if n_ev else "Standby (0 events)"

    slide_files: list[str] = []
    slide_receipts: list[dict[str, Any]] = []
    total_raw_ops = 0
    total_emitted_ops = 0

    for idx, sl in enumerate(slides, start=1):
        fname = f"VISUAL{idx:02d}.PTS"
        comp = AppendixFMetafileCompiler(world_bounds=(-4000, -2668, 4000, 2668), page_size_tmm=(2540, 1694), kernel=k)
        comp.set_writing_mode(MD_REPLACE)
        comp.set_line(line_type=1, width=2, color=4, ends=(0, 0))
        comp.set_text(rotation=0, font=2, color=0, alignment=(0, 0), effects=0, point=14)
        comp.set_fill(interior=1, style=0, perimeter=0)

        # Slide backdrop + Rule-of-3 top optical bar (Blue | Obsidian | Pink)
        comp.set_fill(color=11, rgb_1000=VDI_RGB_1000[11])
        comp.v_bar(-4000, 2668, 4000, -2668)
        for bx0, bx1, bcol in ((-4000, -1334, 4), (-1334, 1334, 1), (1334, 4000, 7)):
            comp.set_fill(color=bcol, rgb_1000=VDI_RGB_1000[bcol])
            comp.v_bar(bx0, -2480, bx1, -2668)

        # Header panel
        comp.set_fill(color=12, rgb_1000=VDI_RGB_1000[12])
        comp.v_bar(-3760, -1420, 3760, -2380)
        comp.set_line(color=4)
        comp.v_pline([(-3760, -2380), (3760, -2380), (3760, -1420), (-3760, -1420), (-3760, -2380)])

        comp.set_writing_mode(MD_TRANS)
        comp.set_text(font=14, color=5, effects=1, point=12)
        comp.v_justified(-3560, -2140, 7120, f"NUCLIDE RESEARCH |||  {str(sl.name).upper()} ({sl.kind.upper()})")
        comp.set_text(font=14, color=0, effects=1, point=26)
        comp.v_justified(-3560, -1820, 7120, str(sl.title or sl.name))
        comp.set_text(font=2, color=15, effects=0, point=13)
        comp.v_justified(-3560, -1530, 7120, f"Session: {getattr(deck, 'session_id', 'standby')} | Accuracy: {acc_str} | Models: {len(models)}")
        comp.set_writing_mode(MD_REPLACE)

        # Grounded slide body bullets
        bullets = [
            f"Slide Type: {sl.kind} | Template: {getattr(sl, 'wordchart_template', '-')}",
            f"Graph Lens: {getattr(sl, 'graph_type', '-')} on {getattr(sl, 'graph_dataset', '-')}",
            f"Telemetry Anchor: {n_ev} verified events across {len(models)} model(s)",
        ]
        if getattr(sl, "speaker_notes", ""):
            bullets.append(f"Note: {str(sl.speaker_notes)[:76]}")

        y_cur = -1020
        for bi, btxt in enumerate(bullets):
            mcol = 4 if bi % 2 == 0 else 7
            comp.set_fill(color=mcol, rgb_1000=VDI_RGB_1000[mcol])
            comp.v_bar(-3680, y_cur - 20, -3560, y_cur - 140)
            comp.set_writing_mode(MD_TRANS)
            comp.set_text(font=2, color=0, effects=0, point=13)
            comp.v_justified(-3460, y_cur, 7000, btxt)
            comp.set_writing_mode(MD_REPLACE)
            y_cur += 360

        # Emit Plane-2 Draw Plus vector overlay objects directly into World Space!
        slide_key = str(getattr(sl, "name", f"VISUAL{idx:02d}"))
        for ov in (overlays_by_slide or {}).get(slide_key, ()):
            if ov.hidden:
                continue
            wx0 = -4000.0 + ov.nx * 8000.0
            wy0 = -2668.0 + ov.ny * 5336.0
            wx1 = wx0 + ov.nw * 8000.0
            wy1 = wy0 + ov.nh * 5336.0
            cidx = OVERLAY_COLOR_TO_VDI.get(ov.color, 4)
            comp.set_line(color=cidx, width=2)
            comp.set_fill(interior=1 if ov.filled else 0, style=ov.hatch_style, color=cidx, rgb_1000=VDI_RGB_1000.get(cidx, (180, 460, 960)))
            if ov.kind in ("rect", "highlight", "text"):
                if ov.filled:
                    comp.v_bar(wx0, wy1, wx1, wy0)
                comp.v_pline([(wx0, wy0), (wx1, wy0), (wx1, wy1), (wx0, wy1), (wx0, wy0)])
            elif ov.kind == "ellipse":
                comp.v_ellipse((wx0 + wx1) * 0.5, (wy0 + wy1) * 0.5, abs(wx1 - wx0) * 0.5, abs(wy1 - wy0) * 0.5)
            elif ov.kind in ("line", "arrow"):
                comp.v_pline([(wx0, wy1), (wx1, wy0)])
            if ov.label.strip():
                comp.set_writing_mode(MD_TRANS)
                comp.set_text(font=14, color=0, effects=1, point=11)
                comp.v_justified(wx0 + 80, (wy0 + wy1) * 0.5, max(300.0, abs(wx1 - wx0) - 160), ov.label)
                comp.set_writing_mode(MD_REPLACE)

        # Footer rule + provenance
        comp.set_line(color=8, width=1)
        comp.v_pline([(-3760, 2240), (3760, 2240)])
        comp.set_writing_mode(MD_TRANS)
        comp.set_text(font=2, color=15, effects=0, point=10)
        comp.v_justified(-3720, 2480, 6200, "Nuclide Research ||| Balma-Fitler VDI Optimized PT 2.0 (Advisory Only)")
        comp.set_text(font=14, color=5, effects=1, point=10)
        comp.v_justified(2880, 2480, 840, slide_key)

        pts_bytes, cstats = comp.build_bytes()
        pts_path = deck_dir / fname
        pts_path.write_bytes(pts_bytes)
        chk = decode_gem_metafile(pts_bytes)
        if not chk["eof_marker"] or chk["truncated"]:
            raise ValueError(f"round-trip metafile verification failed for {fname}")

        total_raw_ops += cstats["raw_records"]
        total_emitted_ops += cstats["emitted_records"]
        slide_files.append(fname)
        slide_receipts.append(
            {
                "index": idx,
                "name": slide_key,
                "filename": fname,
                "path": str(pts_path),
                "size_bytes": len(pts_bytes),
                "raw_records": cstats["raw_records"],
                "emitted_records": cstats["emitted_records"],
                "dedup_pct": cstats["dedup_pct"],
                "sha384": cstats["sha384"],
            }
        )

    ptp_bytes = encode_pt2_ptp_manifest(dos_dir, ptp_filename, slide_files)
    ptp_path = deck_dir / ptp_filename
    ptp_path.write_bytes(ptp_bytes)
    ptp_parsed = parse_pt2_ptp_manifest(ptp_bytes)

    overall_dedup = round(100.0 * max(0, total_raw_ops - total_emitted_ops) / max(1, total_raw_ops), 1)
    manifest: dict[str, Any] = {
        "contract": BALMA_VDI_OPT_CONTRACT,
        "backend": k.backend_mode,
        "deck_name": safe_name,
        "deck_dir": str(deck_dir),
        "ptp_path": str(ptp_path),
        "dos_open_path": f"{dos_dir}\\{ptp_filename}",
        "slide_count": len(slide_receipts),
        "ptp_verified": (ptp_parsed["declared_slide_count"] == len(slide_receipts) and ptp_parsed["trailing_bytes"] == 0),
        "raw_records_total": total_raw_ops,
        "emitted_records_total": total_emitted_ops,
        "overall_dedup_pct": overall_dedup,
        "slides": slide_receipts,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    manifest["receipt_sha384"] = canonical_sha384(manifest)
    (deck_dir / "PT2_OPT_RECEIPT.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


__all__ = [
    "APPENDIX_F_METAFILE_FUNCTIONS",
    "ATTR_CLIP_STATE",
    "ATTR_FILL_COLOR",
    "ATTR_FILL_INTERIOR",
    "ATTR_FILL_PERIM",
    "ATTR_FILL_STYLE",
    "ATTR_LINE_COLOR",
    "ATTR_LINE_ENDS",
    "ATTR_LINE_TYPE",
    "ATTR_LINE_WIDTH",
    "ATTR_RGB_OVERRIDE",
    "ATTR_TEXT_ALIGN",
    "ATTR_TEXT_COLOR",
    "ATTR_TEXT_EFFECTS",
    "ATTR_TEXT_FONT",
    "ATTR_TEXT_POINT",
    "ATTR_TEXT_ROT",
    "ATTR_WR_MODE",
    "AppendixFMetafileCompiler",
    "BALMA_VDI_OPT_CONTRACT",
    "BalmaVdiOptKernel",
    "CONSTITUTIONAL_FLAGS",
    "CompositorTelemetry",
    "FORBIDDEN_METAFILE_FUNCTIONS",
    "GRect",
    "MD_ERASE",
    "MD_REPLACE",
    "MD_TRANS",
    "MD_XOR",
    "MOUSE_ARROW",
    "MOUSE_FLAT_HAND",
    "MOUSE_FORM_TO_GDK",
    "MOUSE_HOURGLASS",
    "MOUSE_POINTING_HAND",
    "MOUSE_TEXT_BAR",
    "MOUSE_THIN_CROSSHAIR",
    "OVERLAY_COLOR_SWATCHES",
    "ROP_ALL_BLACK",
    "ROP_ALL_WHITE",
    "ROP_MODE_NAMES",
    "ROP_S_AND_NOTD",
    "ROP_S_ONLY",
    "ROP_S_XOR_D",
    "SlideOverlayObject",
    "SlideProjectorCompositor",
    "VALID_OVERLAY_KINDS",
    "VdiAttrCache",
    "compile_deck_to_pt2_optimized",
    "draw_balma_selection_handles",
    "get_vdi_opt_kernel",
    "hit_test_selection_handle",
    "load_ptp_deck_native",
    "optimize_gem_metafile_bytes",
    "render_overlay_object",
    "render_vdi_metafile_full",
    "validate_metafile_function",
]
