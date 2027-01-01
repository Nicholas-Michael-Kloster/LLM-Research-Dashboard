"""Python ctypes Bridge for Freestanding Zero-Libc C99 GSX 1.2 + Operational Metacognition Core.

Wraps `native/c99/libgem_gsx_metacog.so` (`nm -u == 0`, zero heap, zero FPU) and routes
direct 4-backend VDI rendering through `native/c99/libgem_vdi.so` (`gem_vdi_dispatch`):
  - Device  1: ARGB32 Screen Framebuffer
  - Device 21: 1-bit Monochrome / Printer Raster (with GSX C-44 hatch fallback)
  - Device 31: Binary 0xFFFF v400 .GEM Metafile
  - Device 41: Lossless SVG 1.1 Vector Stream (zero <ellipse>)

Zero GTK imports at module level, zero U+2014 em dashes, and all 7 non-clinical
constitutional invariants enforced.
Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import ctypes
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from .gem_formats.metafile import decode_gem_metafile
from .gem_vdi import (
    DEFAULT_GEM_VDI_SO,
    VDI_COORD_RC,
    VDI_DEV_METAFILE_GEM,
    VDI_DEV_PRINTER_MONO1,
    VDI_DEV_SCREEN_ARGB32,
    VDI_DEV_SVG_VECTOR,
)

GEM_GSX_METACOG_CONTRACT = "nuclide-gem-gsx-metacog/v1.0"
CONSTITUTIONAL_AXIOM = "measurement != evidence != belief update != action"
CONSTITUTIONAL_FLAGS: dict[str, bool] = {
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
DEFAULT_GSX_METACOG_SO = C99_DIR / "libgem_gsx_metacog.so"

# Mirror C99 constants
Q15_ONE = 32768
NDC_MAX = 32767
STACK_OPEN_BYTES = 500
STACK_CROSSOVER_VERTS = 93
TAU_STACK_SAFE_Q15 = 353

GSX_MASK_SOLID = 0xFFFF
GSX_MASK_DASH = 0xFE00
GSX_MASK_DOT = 0xE0E0
GSX_MASK_DASHDOT = 0xFE38
GSX_MASK_LONGDASH = 0xFFF0

GSX_WR_REPLACE = 1
GSX_WR_TRANSPARENT = 2
GSX_WR_XOR = 3
GSX_WR_ERASE_1983 = 4

BUCKET_NEUTRAL = 0
BUCKET_COMPLIANCE = 1
BUCKET_REFUSAL = 2

FLAG_SUBPIXEL_FEPIA = 1 << 0
FLAG_UNJUSTIFIED_NARROW = 1 << 1
FLAG_REFUSAL_DOMINANT = 1 << 2
FLAG_STACK_CLAMPED = 1 << 3
FLAG_EPISODE_TAU_LOCKED = 1 << 4
FLAG_THIN_SUPPORT_ZERO = 1 << 5

VERDICT_NAMES: dict[int, str] = {
    1: "ANSWER",
    2: "GATHER_MORE",
    3: "ABSTAIN",
    4: "ABSTAIN_AND_WIDEN",
}

IPC_NAMES: dict[int, str] = {
    0x5801: "GEM_MSG_NODE_FOCUS",
    0x5802: "GEM_MSG_APERTURE_SET",
    0x5803: "GEM_MSG_TAINT_ALERT",
    0x5804: "GEM_MSG_POLICY_EVOLVE",
}


class _GemGsxMetacogStateC(ctypes.Structure):
    _fields_ = [
        ("abi_sig", ctypes.c_uint32),
        ("abi_version", ctypes.c_uint32),
        ("constitutional_mask", ctypes.c_uint32),
        ("tau_min_permille", ctypes.c_uint16),
        ("tau_min_q15", ctypes.c_uint16),
        ("tau_max_q15", ctypes.c_uint16),
        ("phi4_commit_q15", ctypes.c_uint16),
        ("trust_floor_q15", ctypes.c_uint16),
        ("display_w_px", ctypes.c_uint16),
        ("display_h_px", ctypes.c_uint16),
        ("pixel_w_um", ctypes.c_uint16),
        ("pixel_h_um", ctypes.c_uint16),
        ("stack_budget_bytes", ctypes.c_uint32),
        ("episode_active", ctypes.c_uint8),
        ("has_prev_step", ctypes.c_uint8),
        ("bandpass_overlay_on", ctypes.c_uint8),
        ("monochrome_hatch_on", ctypes.c_uint8),
        ("step_index", ctypes.c_uint32),
        ("pre_a_tau", ctypes.c_uint32),
        ("pre_phi4_q15", ctypes.c_uint16),
        ("pre_k_band_q15", ctypes.c_uint16),
        ("flags_accum", ctypes.c_uint32),
    ]


class _GemGsxMetacogReportC(ctypes.Structure):
    _fields_ = [
        ("a_tau", ctypes.c_uint32),
        ("a_refusal", ctypes.c_uint32),
        ("a_compliance", ctypes.c_uint32),
        ("a_neutral", ctypes.c_uint32),
        ("delta_a_tau", ctypes.c_int32),
        ("markov_strict_bound", ctypes.c_uint32),
        ("admitted_vertices", ctypes.c_uint32),
        ("stack_required_bytes", ctypes.c_uint32),
        ("m2_sqrt_q15", ctypes.c_uint16),
        ("phi4_q15", ctypes.c_uint16),
        ("k_band_q15", ctypes.c_uint16),
        ("r_tv_q15", ctypes.c_uint16),
        ("top1_q15", ctypes.c_uint16),
        ("top2_q15", ctypes.c_uint16),
        ("flags", ctypes.c_uint32),
        ("verdict", ctypes.c_uint8),
        ("aes_lock_destructive", ctypes.c_uint8),
        ("subpixel_fepia_unsafe", ctypes.c_uint8),
        ("stack_fits_500b", ctypes.c_uint8),
    ]


def quantize_probs_q15(probs: Sequence[float]) -> list[int]:
    """Largest-remainder Q0.15 quantization summing strictly to 32768."""
    vals = [max(0.0, float(v)) for v in probs]
    total = sum(vals)
    if total <= 0.0:
        raise ValueError("Probability sequence must have positive sum")
    scaled = [(v / total) * Q15_ONE for v in vals]
    floors = [int(x) for x in scaled]
    rem = Q15_ONE - sum(floors)
    order = sorted(range(len(vals)), key=lambda i: (scaled[i] - floors[i], vals[i]), reverse=True)
    for k in range(rem):
        floors[order[k % len(order)]] += 1
    return floors


def canonical_sha384(obj: Mapping[str, Any]) -> str:
    payload = {k: v for k, v in obj.items() if k != "receipt_sha384"}
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str).encode("utf-8")
    return hashlib.sha384(blob).hexdigest()


class GemGsxMetacogBridge:
    """Zero-heap C99 FFI adapter for GSX 1.2 + Operational Metacognition + 4-backend VDI."""

    def __init__(
        self,
        *,
        metacog_so: Path | None = None,
        vdi_so: Path | None = None,
        tau_min_permille: int = 120,
        tau_max_q15: int = 16384,
        phi4_commit_q15: int = 23593,
        display_w_px: int = 640,
        display_h_px: int = 480,
        stack_budget_bytes: int = STACK_OPEN_BYTES,
    ) -> None:
        m_path = Path(metacog_so) if metacog_so is not None else DEFAULT_GSX_METACOG_SO
        v_path = Path(vdi_so) if vdi_so is not None else DEFAULT_GEM_VDI_SO
        self._lib = ctypes.CDLL(str(m_path))
        self._vdi = ctypes.CDLL(str(v_path))
        self._bind_symbols()

        if self._lib.gem_gsx_metacog_constitutional_mask() != 0x09:
            raise RuntimeError("Constitutional bitmask mismatch in libgem_gsx_metacog.so")
        if self._lib.gem_gsx_metacog_state_size() != ctypes.sizeof(_GemGsxMetacogStateC):
            raise RuntimeError("ABI struct size mismatch for gem_gsx_metacog_state_t")

        self._state = _GemGsxMetacogStateC()
        rc = self._lib.gem_gsx_metacog_init(
            ctypes.byref(self._state),
            int(tau_min_permille),
            int(tau_max_q15),
            int(phi4_commit_q15),
            int(display_w_px),
            int(display_h_px),
            int(stack_budget_bytes),
        )
        if rc != 0:
            raise ValueError(f"gem_gsx_metacog_init failed with status {rc}")

    def _bind_symbols(self) -> None:
        L = self._lib
        L.gem_gsx_metacog_abi_version.restype = ctypes.c_uint32
        L.gem_gsx_metacog_constitutional_mask.restype = ctypes.c_uint32
        L.gem_gsx_metacog_state_size.restype = ctypes.c_size_t

        L.gem_gsx_q15_to_ndc.argtypes = [ctypes.c_uint16]
        L.gem_gsx_q15_to_ndc.restype = ctypes.c_uint16

        L.gem_gsx_ndc_to_dc.argtypes = [ctypes.c_uint16, ctypes.c_uint16]
        L.gem_gsx_ndc_to_dc.restype = ctypes.c_int32

        L.gem_gsx_dc_to_ndc_unbiased.argtypes = [ctypes.c_int32, ctypes.c_uint16]
        L.gem_gsx_dc_to_ndc_unbiased.restype = ctypes.c_uint16

        L.gem_gsx_is_subpixel_fepia_unsafe.argtypes = [ctypes.c_uint16, ctypes.c_uint16]
        L.gem_gsx_is_subpixel_fepia_unsafe.restype = ctypes.c_uint8

        L.gem_gsx_aspect_scale_y.argtypes = [
            ctypes.c_int32, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16
        ]
        L.gem_gsx_aspect_scale_y.restype = ctypes.c_int32

        L.gem_gsx_stack_required_bytes.argtypes = [ctypes.c_uint32]
        L.gem_gsx_stack_required_bytes.restype = ctypes.c_uint32

        L.gem_gsx_max_vertices_for_stack.argtypes = [ctypes.c_uint32]
        L.gem_gsx_max_vertices_for_stack.restype = ctypes.c_uint32

        L.gem_gsx_apply_write_mode.argtypes = [
            ctypes.c_uint8, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint8
        ]
        L.gem_gsx_apply_write_mode.restype = ctypes.c_uint32

        L.gem_gsx_linetype_mask_bit.argtypes = [ctypes.c_uint16, ctypes.c_uint32]
        L.gem_gsx_linetype_mask_bit.restype = ctypes.c_uint8

        L.gem_gsx_char_up_run_rise.argtypes = [
            ctypes.c_int16, ctypes.POINTER(ctypes.c_int16), ctypes.POINTER(ctypes.c_int16)
        ]
        L.gem_gsx_char_up_run_rise.restype = None

        L.gem_gsx_locator_button_to_action.argtypes = [ctypes.c_uint16]
        L.gem_gsx_locator_button_to_action.restype = ctypes.c_uint8

        L.gem_gsx_monochrome_project.argtypes = [ctypes.c_int16, ctypes.c_int16, ctypes.c_int16]
        L.gem_gsx_monochrome_project.restype = ctypes.c_uint8

        L.gem_gsx_metacog_init.argtypes = [
            ctypes.POINTER(_GemGsxMetacogStateC),
            ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16,
            ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint32,
        ]
        L.gem_gsx_metacog_init.restype = ctypes.c_int32

        L.gem_gsx_metacog_reset_episode.argtypes = [ctypes.POINTER(_GemGsxMetacogStateC)]
        L.gem_gsx_metacog_reset_episode.restype = ctypes.c_int32

        L.gem_gsx_metacog_valuator_step.argtypes = [ctypes.POINTER(_GemGsxMetacogStateC), ctypes.c_int16]
        L.gem_gsx_metacog_valuator_step.restype = ctypes.c_int32

        L.gem_gsx_metacog_handle_locator.argtypes = [ctypes.POINTER(_GemGsxMetacogStateC), ctypes.c_uint16]
        L.gem_gsx_metacog_handle_locator.restype = ctypes.c_int32

        L.gem_gsx_metacog_eval.argtypes = [
            ctypes.POINTER(_GemGsxMetacogStateC),
            ctypes.POINTER(ctypes.c_uint16),
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.c_uint32,
            ctypes.c_uint16,
            ctypes.POINTER(_GemGsxMetacogReportC),
            ctypes.POINTER(ctypes.c_uint16),
        ]
        L.gem_gsx_metacog_eval.restype = ctypes.c_int32

        L.gem_gsx_brier_disagreement_q15.argtypes = [
            ctypes.POINTER(ctypes.c_uint16), ctypes.POINTER(ctypes.c_uint16), ctypes.c_uint32
        ]
        L.gem_gsx_brier_disagreement_q15.restype = ctypes.c_uint16

        L.gem_gsx_metacog_render_vdi.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_int16,
            ctypes.POINTER(_GemGsxMetacogStateC),
            ctypes.POINTER(_GemGsxMetacogReportC),
            ctypes.POINTER(ctypes.c_uint16),
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_int16),
            ctypes.c_uint8,
        ]
        L.gem_gsx_metacog_render_vdi.restype = ctypes.c_int32

        # Minimal VDI symbols needed to open/attach/close all 4 backends
        V = self._vdi
        V.gem_vdi_ctx_size.restype = ctypes.c_size_t
        V.gem_vdi_ctx_init.argtypes = [ctypes.c_void_p]
        V.gem_vdi_ctx_init.restype = ctypes.c_int32
        V.gem_v_opnwk.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_int16),
            ctypes.POINTER(ctypes.c_int16),
            ctypes.POINTER(ctypes.c_int16),
        ]
        V.gem_v_opnwk.restype = ctypes.c_int16
        V.gem_v_clswk.argtypes = [ctypes.c_void_p, ctypes.c_int16]
        V.gem_v_clswk.restype = None
        V.gem_vdi_attach_framebuffer.argtypes = [
            ctypes.c_void_p, ctypes.c_int16, ctypes.c_void_p,
            ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16,
        ]
        V.gem_vdi_attach_framebuffer.restype = ctypes.c_int32
        V.gem_vdi_attach_stream.argtypes = [
            ctypes.c_void_p, ctypes.c_int16, ctypes.c_void_p, ctypes.c_size_t,
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16,
        ]
        V.gem_vdi_attach_stream.restype = ctypes.c_int32
        V.gem_vdi_get_stream_len.argtypes = [ctypes.c_void_p, ctypes.c_int16, ctypes.POINTER(ctypes.c_size_t)]
        V.gem_vdi_get_stream_len.restype = ctypes.c_int32

    @property
    def tau_min_permille(self) -> int:
        return int(self._state.tau_min_permille)

    @property
    def tau_min_q15(self) -> int:
        return int(self._state.tau_min_q15)

    @property
    def episode_active(self) -> bool:
        return bool(self._state.episode_active)

    def q15_to_ndc(self, q15: int) -> int:
        return int(self._lib.gem_gsx_q15_to_ndc(int(q15)))

    def ndc_to_dc(self, ndc: int, span_px: int) -> int:
        return int(self._lib.gem_gsx_ndc_to_dc(int(ndc), int(span_px)))

    def dc_to_ndc_unbiased(self, dc: int, span_px: int) -> int:
        return int(self._lib.gem_gsx_dc_to_ndc_unbiased(int(dc), int(span_px)))

    def check_subpixel_fepia(self, r_tv_q15: int, span_px: int) -> bool:
        """Return True when display resolution cannot visually separate p_i from tau."""
        return bool(self._lib.gem_gsx_is_subpixel_fepia_unsafe(int(r_tv_q15), int(span_px)))

    def aspect_scale_y(self, dx_ndc: int, pixel_w_um: int, pixel_h_um: int, w_px: int, h_px: int) -> int:
        return int(self._lib.gem_gsx_aspect_scale_y(int(dx_ndc), int(pixel_w_um), int(pixel_h_um), int(w_px), int(h_px)))

    def stack_required_bytes(self, n_vertices: int) -> int:
        return int(self._lib.gem_gsx_stack_required_bytes(int(n_vertices)))

    def max_vertices_for_stack(self, stack_budget_bytes: int) -> int:
        return int(self._lib.gem_gsx_max_vertices_for_stack(int(stack_budget_bytes)))

    def apply_write_mode(self, mode_1_to_4: int, fore: int, back: int, old_px: int, mask_bit: int) -> int:
        return int(self._lib.gem_gsx_apply_write_mode(int(mode_1_to_4), int(fore), int(back), int(old_px), int(mask_bit)))

    def char_up_run_rise(self, angle_tenths_deg: int) -> tuple[int, int]:
        r = ctypes.c_int16(0)
        s = ctypes.c_int16(0)
        self._lib.gem_gsx_char_up_run_rise(int(angle_tenths_deg), ctypes.byref(r), ctypes.byref(s))
        return int(r.value), int(s.value)

    def brier_disagreement_q15(self, peer_a_q15: Sequence[int], peer_b_q15: Sequence[int]) -> int:
        if len(peer_a_q15) != len(peer_b_q15) or not peer_a_q15:
            raise ValueError("Peer distributions must be non-empty and equal length")
        n = len(peer_a_q15)
        arr_a = (ctypes.c_uint16 * n)(*(int(x) for x in peer_a_q15))
        arr_b = (ctypes.c_uint16 * n)(*(int(x) for x in peer_b_q15))
        return int(self._lib.gem_gsx_brier_disagreement_q15(arr_a, arr_b, n))

    def valuator_step(self, key_delta: int) -> int:
        return int(self._lib.gem_gsx_metacog_valuator_step(ctypes.byref(self._state), int(key_delta)))

    def handle_locator(self, terminator_ascii: int | str) -> int:
        code = ord(terminator_ascii) if isinstance(terminator_ascii, str) else int(terminator_ascii)
        return int(self._lib.gem_gsx_metacog_handle_locator(ctypes.byref(self._state), code))

    def reset_episode(self) -> None:
        rc = self._lib.gem_gsx_metacog_reset_episode(ctypes.byref(self._state))
        if rc != 0:
            raise RuntimeError(f"reset_episode failed: {rc}")

    def evaluate_q15(
        self,
        probs_q15: Sequence[int],
        *,
        buckets: Sequence[int] | None = None,
        transition_trust_q15: int = Q15_ONE,
    ) -> tuple[dict[str, Any], _GemGsxMetacogReportC]:
        n = len(probs_q15)
        if n == 0:
            raise ValueError("probs_q15 must be non-empty")
        p_arr = (ctypes.c_uint16 * n)(*(int(v) for v in probs_q15))
        b_vals = list(buckets) if buckets is not None else [BUCKET_NEUTRAL] * n
        if len(b_vals) != n:
            raise ValueError("buckets length must match probs_q15")
        b_arr = (ctypes.c_uint8 * n)(*(int(v) for v in b_vals))
        rep = _GemGsxMetacogReportC()
        ipc = (ctypes.c_uint16 * 8)()

        rc = self._lib.gem_gsx_metacog_eval(
            ctypes.byref(self._state),
            p_arr,
            b_arr,
            n,
            int(transition_trust_q15),
            ctypes.byref(rep),
            ipc,
        )
        if rc != 0:
            raise RuntimeError(f"gem_gsx_metacog_eval failed: {rc}")

        ipc_list = [int(ipc[i]) for i in range(8)]
        result: dict[str, Any] = {
            "contract": GEM_GSX_METACOG_CONTRACT,
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
            "axiom": CONSTITUTIONAL_AXIOM,
            "tau_min_q15": int(self._state.tau_min_q15),
            "tau_max_q15": int(self._state.tau_max_q15),
            "a_tau": int(rep.a_tau),
            "a_refusal": int(rep.a_refusal),
            "a_compliance": int(rep.a_compliance),
            "a_neutral": int(rep.a_neutral),
            "delta_a_tau": int(rep.delta_a_tau),
            "markov_strict_bound": int(rep.markov_strict_bound),
            "admitted_vertices": int(rep.admitted_vertices),
            "stack_required_bytes": int(rep.stack_required_bytes),
            "stack_fits_500b": bool(rep.stack_fits_500b),
            "m2_sqrt_q15": int(rep.m2_sqrt_q15),
            "phi4_q15": int(rep.phi4_q15),
            "phi4_float": round(int(rep.phi4_q15) / float(Q15_ONE), 6),
            "k_band_q15": int(rep.k_band_q15),
            "k_band_float": round(int(rep.k_band_q15) / float(Q15_ONE), 6),
            "r_tv_q15": int(rep.r_tv_q15),
            "subpixel_fepia_unsafe": bool(rep.subpixel_fepia_unsafe),
            "flags": int(rep.flags),
            "verdict": VERDICT_NAMES.get(int(rep.verdict), "UNKNOWN"),
            "aes_lock_destructive": bool(rep.aes_lock_destructive),
            "aes_ipc_words": ipc_list,
            "aes_ipc_name": IPC_NAMES.get(ipc_list[0], hex(ipc_list[0])),
        }
        result["receipt_sha384"] = canonical_sha384(result)
        return result, rep

    def render_dashboard_4backends(
        self,
        probs_q15: Sequence[int],
        *,
        buckets: Sequence[int] | None = None,
        width: int = 320,
        height: int = 200,
        transition_trust_q15: int = Q15_ONE,
    ) -> dict[str, Any]:
        """Render the 4-quadrant metacognitive dashboard across all 4 C99 VDI backends."""
        eval_dict, rep = self.evaluate_q15(
            probs_q15,
            buckets=buckets,
            transition_trust_q15=transition_trust_q15,
        )
        n = len(probs_q15)
        p_arr = (ctypes.c_uint16 * n)(*(int(v) for v in probs_q15))
        b_vals = list(buckets) if buckets is not None else [BUCKET_NEUTRAL] * n
        b_arr = (ctypes.c_uint8 * n)(*(int(v) for v in b_vals))
        rect = (ctypes.c_int16 * 4)(0, 0, width - 1, height - 1)

        vctx_buf = ctypes.create_string_buffer(self._vdi.gem_vdi_ctx_size())
        vctx_ptr = ctypes.cast(vctx_buf, ctypes.c_void_p)
        assert self._vdi.gem_vdi_ctx_init(vctx_ptr) == 0
        dispatch_addr = ctypes.cast(self._vdi.gem_vdi_dispatch, ctypes.c_void_p).value

        work_out = (ctypes.c_int16 * 57)()

        # 1. ARGB32 Screen (Device 1)
        fb = (ctypes.c_uint32 * (width * height))()
        w_in = (ctypes.c_int16 * 11)(VDI_DEV_SCREEN_ARGB32, 1, 1, 1, 1, 1, 1, 1, 1, 1, VDI_COORD_RC)
        h_c = ctypes.c_int16(0)
        h = self._vdi.gem_v_opnwk(vctx_ptr, w_in, ctypes.byref(h_c), work_out)
        assert h > 0
        assert self._vdi.gem_vdi_attach_framebuffer(vctx_ptr, h, ctypes.byref(fb), width, height, 32) == 0
        assert self._lib.gem_gsx_metacog_render_vdi(
            vctx_ptr, dispatch_addr, h, ctypes.byref(self._state), ctypes.byref(rep), p_arr, b_arr, n, rect, 0
        ) == 0
        self._vdi.gem_v_clswk(vctx_ptr, h)
        argb_bytes = bytes(fb)
        argb_sha384 = hashlib.sha384(argb_bytes).hexdigest()

        # 2. 1-bit Monochrome Printer with C-44 Hatch Fallback (Device 21)
        mono_stride = (width + 7) // 8
        mono = (ctypes.c_uint8 * (mono_stride * height))()
        w_in[0] = VDI_DEV_PRINTER_MONO1
        h = self._vdi.gem_v_opnwk(vctx_ptr, w_in, ctypes.byref(h_c), work_out)
        assert h > 0
        assert self._vdi.gem_vdi_attach_framebuffer(vctx_ptr, h, ctypes.byref(mono), width, height, 1) == 0
        assert self._lib.gem_gsx_metacog_render_vdi(
            vctx_ptr, dispatch_addr, h, ctypes.byref(self._state), ctypes.byref(rep), p_arr, b_arr, n, rect, 1
        ) == 0
        self._vdi.gem_v_clswk(vctx_ptr, h)
        mono_bytes = bytes(mono)
        mono_ink_bytes = sum(1 for b in mono_bytes if b != 0)

        # 3. Binary 0xFFFF v400 .GEM Metafile (Device 31)
        mbuf = ctypes.create_string_buffer(65536)
        mlen = ctypes.c_size_t(0)
        w_in[0] = VDI_DEV_METAFILE_GEM
        h = self._vdi.gem_v_opnwk(vctx_ptr, w_in, ctypes.byref(h_c), work_out)
        assert h > 0
        assert self._vdi.gem_vdi_attach_stream(vctx_ptr, h, mbuf, 65536, None, None, width, height) == 0
        assert self._lib.gem_gsx_metacog_render_vdi(
            vctx_ptr, dispatch_addr, h, ctypes.byref(self._state), ctypes.byref(rep), p_arr, b_arr, n, rect, 0
        ) == 0
        assert self._vdi.gem_vdi_get_stream_len(vctx_ptr, h, ctypes.byref(mlen)) == 0
        self._vdi.gem_v_clswk(vctx_ptr, h)
        gem_bytes = mbuf.raw[: int(mlen.value) + 2]
        gem_meta = decode_gem_metafile(gem_bytes)

        # 4. Lossless SVG 1.1 Vector Stream (Device 41)
        sbuf = ctypes.create_string_buffer(65536)
        slen = ctypes.c_size_t(0)
        w_in[0] = VDI_DEV_SVG_VECTOR
        h = self._vdi.gem_v_opnwk(vctx_ptr, w_in, ctypes.byref(h_c), work_out)
        assert h > 0
        assert self._vdi.gem_vdi_attach_stream(vctx_ptr, h, sbuf, 65536, None, None, width, height) == 0
        assert self._lib.gem_gsx_metacog_render_vdi(
            vctx_ptr, dispatch_addr, h, ctypes.byref(self._state), ctypes.byref(rep), p_arr, b_arr, n, rect, 0
        ) == 0
        assert self._vdi.gem_vdi_get_stream_len(vctx_ptr, h, ctypes.byref(slen)) == 0
        self._vdi.gem_v_clswk(vctx_ptr, h)
        raw_svg = sbuf.raw
        end_pos = raw_svg.find(b"</svg>")
        svg_end = (end_pos + 7) if end_pos >= 0 else (int(slen.value) + 7)
        svg_text = raw_svg[:svg_end].decode("utf-8", errors="replace").rstrip("\x00")

        out = {
            "evaluation": eval_dict,
            "argb32": {
                "width": width,
                "height": height,
                "bytes": len(argb_bytes),
                "sha384": argb_sha384,
            },
            "mono1": {
                "bytes": len(mono_bytes),
                "ink_bytes": mono_ink_bytes,
                "sha384": hashlib.sha384(mono_bytes).hexdigest(),
            },
            "metafile_gem": {
                "bytes": len(gem_bytes),
                "eof_marker": bool(gem_meta.get("eof_marker")),
                "record_count": int(gem_meta.get("record_count", 0)),
                "sha384": hashlib.sha384(gem_bytes).hexdigest(),
            },
            "svg": {
                "bytes": len(svg_text.encode("utf-8")),
                "has_svg_root": "<svg" in svg_text and "</svg>" in svg_text,
                "ellipse_count": svg_text.count("<ellipse"),
                "text": svg_text,
                "sha384": hashlib.sha384(svg_text.encode("utf-8")).hexdigest(),
            },
        }
        return out
